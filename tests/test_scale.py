"""Large libraries: batched arr reads, slim records, bounded caches and pages, and the faster helpers behind them.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import contextlib, gzip, io, json, os, re, sys, tempfile, shutil, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_rename_plan_scoring as RPS  # noqa: E402
import test_leaving_soon as LS  # noqa: E402
import test_title_page as P3  # noqa: E402


def counting(cli):
    """wrap cli.get so the test sees every path it read"""
    seen, real = [], cli.get

    def get(path, *a, **k):
        seen.append(path)
        return real(path, *a, **k)
    cli.get = get
    return seen


# --------------------------------------------------------------------------------------------- batched reads
class MisscoredBatches(RPS.RadarrMisscoredUsesScoredFile):
    def test_scored_files_read_200_movies_a_call_not_one_call_a_file(self):
        for i in range(5, 450):                       # 445 more ranked x265 movies, correctly named
            self.radarr.items.append({"id": i, "title": f"M{i}", "year": 2000, "qualityProfileId": 1,
                                      "monitored": True, "runtime": 100})
            self.radarr.files.append({"id": 1000 + i, "movieId": i, "size": 9e9, "releaseGroup": "Silence",
                                      "sceneName": f"M{i}.2000.1080p.BluRay.x265-Silence",
                                      "mediaInfo": I.mi("x265", "EAC3")})
        seen = counting(self.radarr)
        rows = T.misscored_files(self.model, RPS.RADARR, self.radarr, "radarr")
        self.assertEqual([r["title"] for r in rows], ["Dune"])     # the same answer as one read per file
        self.assertFalse([p for p in seen if p.startswith("/moviefile/")])
        batches = [p for p in seen if p.startswith("/moviefile?")]
        self.assertEqual(len(batches), 3)                              # 447 movies: 200 + 200 + 47
        self.assertTrue(all(p.count("movieId=") <= 200 for p in batches))

    def test_nothing_ranked_reads_nothing(self):
        for f in self.radarr.files:
            f["releaseGroup"] = "NOGRP"
        seen = counting(self.radarr)
        T.misscored_files(self.model, RPS.RADARR, self.radarr, "radarr")
        self.assertFalse([p for p in seen if p.startswith("/moviefile")])


class StubArr:
    """just enough of an arr for queue_review: a queue, no history, files by series or by movie"""

    def __init__(self, app, recs, files):
        self.app, self.recs, self.files, self.seen = app, recs, files, []

    def get(self, path):
        self.seen.append(path)
        if path == "/qualityprofile":
            return [{"id": 1, "name": "HD"}]
        if path.startswith("/queue?"):
            return {"totalRecords": len(self.recs), "records": self.recs}
        if path.startswith("/history?"):
            return {"records": []}
        if path.startswith("/episodefile?seriesId="):
            sid = int(path.split("=")[1])
            return [f for f in self.files if f.get("seriesId") == sid]
        if path.startswith("/moviefile?"):
            ids = {int(x.split("=")[1]) for x in path.split("?")[1].split("&")}
            return [f for f in self.files if f.get("movieId") in ids]
        raise AssertionError(path)


class QueueReviewReuse(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=os.path.join(HERE, "fixtures", "instances.test.json"))

    def test_episode_files_already_read_are_not_read_again(self):
        recs = [{"id": 1, "downloadId": "A", "seriesId": 7, "series": {"title": "S", "qualityProfileId": 1},
                 "title": "S.S01E01.1080p.WEB.x264-GRP", "size": 1e9,
                 "episode": {"id": 70, "hasFile": True, "episodeFileId": 700}}]
        files = [{"id": 700, "seriesId": 7, "size": 2e9, "releaseGroup": "GRP",
                  "mediaInfo": {"videoCodec": "x264"}}]
        cli = StubArr("sonarr", recs, files)
        T.queue_review(self.model, "sonarr", cli, "sonarr", episode_files={7: files})
        self.assertFalse([p for p in cli.seen if p.startswith("/episodefile")])
        cli = StubArr("sonarr", recs, files)
        T.queue_review(self.model, "sonarr", cli, "sonarr")              # without them: read as before
        self.assertEqual([p for p in cli.seen if p.startswith("/episodefile")], ["/episodefile?seriesId=7"])

    def test_movie_files_one_call_for_many_downloads(self):
        recs = [{"id": i, "downloadId": f"D{i}", "movieId": i, "movie": {"title": f"M{i}", "qualityProfileId": 1},
                 "title": f"M{i}.2000.1080p.WEB.x264-GRP", "size": 1e9} for i in range(1, 31)]
        files = [{"id": 100 + i, "movieId": i, "size": 3e9, "releaseGroup": "GRP", "mediaInfo": {"videoCodec": "x264"}}
                 for i in range(1, 31)]
        cli = StubArr("radarr", recs, files)
        rows = T.queue_review(self.model, "radarr", cli, "radarr")
        self.assertEqual(len([p for p in cli.seen if p.startswith("/moviefile")]), 1)
        self.assertEqual(len(rows), 30)
        # a same-size x264 replacing an x264 file is still flagged: the file was found for each download
        self.assertTrue(all("same-size or smaller x264" in r["why"] for r in rows), rows[:2])

    def test_slim_episode_files_hold_only_what_queue_review_reads(self):
        model = self.model
        got = {}
        cli = StubArr("sonarr", [], [{"id": 1, "seriesId": 3, "size": 5, "releaseGroup": "G", "path": "/x",
                                       "mediaInfo": {"videoCodec": "x265", "subtitles": "English/French"},
                                       "customFormats": [{"name": "x"}], "languages": [{"name": "English"}]}])
        T.misscored_files(model, "sonarr", cli, "sonarr", items=[{"id": 3, "title": "S"}], episode_files=got)
        self.assertEqual(got, {3: [{"id": 1, "size": 5, "releaseGroup": "G", "mediaInfo": {"videoCodec": "x265"}}]})


class ImportCheckDedupe(unittest.TestCase):
    def test_one_line_per_title_and_season(self):
        mis = [{"item_id": 1, "title": "Show", "season": 1, "file_id": 10 + k, "dateAdded": f"2026-01-0{k + 1}",
                "monitored": True}
               for k in range(8)] + [{"item_id": 2, "title": "Other", "season": 1, "file_id": 50,
                                      "dateAdded": "2025-06-01", "monitored": True}]
        eps = {1: [{"id": 100 + k, "episodeFileId": 10 + k} for k in range(8)], 2: [{"id": 200, "episodeFileId": 50}]}

        class Cli:
            seen = []

            def get(self, path):
                self.seen.append(path)
                if path.startswith("/episode?seriesId="):
                    return eps[int(path.split("=")[1])]
                return []
        cli = Cli()
        rep = []
        with mock.patch.object(T, "connect", lambda *a, **k: {"sonarr": (cli, "sonarr", "4.0.0")}), \
                mock.patch.object(T, "read_live", lambda *a: {"items": [], "profiles": [], "cfs": []}), \
                mock.patch.object(T, "plan_instance", lambda *a: ({}, {})), \
                mock.patch.object(T, "invariants", lambda *a: []), \
                mock.patch.object(T, "count_ops", lambda *a: 0), \
                mock.patch.object(T, "misscored_files", lambda *a, **k: mis), \
                mock.patch.object(T, "history_rollup", lambda *a: None), \
                mock.patch.object(T, "queue_review", lambda *a, **k: []), \
                mock.patch.object(T, "write_snapshot", lambda *a: None), \
                mock.patch.object(T, "write_json_atomic", lambda *a, **k: None), \
                mock.patch.object(T, "write_text_atomic", lambda p, t: rep.append(t)), \
                mock.patch.object(T, "mismatch_report", lambda *a: {}), \
                contextlib.redirect_stdout(io.StringIO()):
            m = T.Model(config_path=os.path.join(HERE, "fixtures", "instances.test.json"))
            T.cmd_audit(m, type("A", (), {"only": None})())
        text = rep[0]
        self.assertEqual(text.count("Show S1:"), 1, text)
        self.assertEqual(text.count("Other S1:"), 1, text)
        self.assertEqual(sorted(p for p in cli.seen if p.startswith("/episode?")),
                         ["/episode?seriesId=1", "/episode?seriesId=2"])          # each series read once


# --------------------------------------------------------------------------------------------- helpers
class TierRankMap(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=os.path.join(HERE, "fixtures", "instances.test.json"))

    @staticmethod
    def slow(d, g):
        g, best = (g or "").strip(), None
        for k, t in d["x265_tiers"].items():
            for n in t["names"]:
                if (n == g) if n == "Kira" else (n.lower() == g.lower()):
                    if best is None or t["rank"] > best[1]:
                        best = (k, t["rank"])
        return best

    def test_same_answers_as_the_scan(self):
        names = [n for t in self.model.d["x265_tiers"].values() for n in t["names"]]
        for g in names + [n.upper() for n in names] + [n.lower() for n in names] + \
                [" " + n + " " for n in names[:5]] + ["Kira", "KIRA", "kira", "", None, "NoSuchGroup"]:
            self.assertEqual(T.tier_rank_of_group(self.model, g), self.slow(self.model.d, g), g)

    def test_new_tier_data_is_seen(self):
        self.assertIsNone(T.tier_rank_of_group(self.model, "BrandNewGrp"))
        top = next(iter(self.model.d["x265_tiers"]))
        self.model.d = T.apply_moves(self.model.d, [("BrandNewGrp", top)])
        self.assertEqual(T.tier_rank_of_group(self.model, "brandnewgrp")[0], top)


class UsenetCheck(unittest.TestCase):
    def test_one_check_refuses_what_both_did(self):
        self.assertFalse(hasattr(T, "_usenet_path"))
        for p in ("/data/usenet/complete/x.mkv", "/data/Usenet/x", "/data/usenet/../media/x.mkv"):
            self.assertTrue(T.usenet_forbidden(p), p)
        self.assertTrue(T.usenet_forbidden("/data/sab/x", ["/data/SAB"]))
        self.assertFalse(T.usenet_forbidden("/data/media/usenetish/x"))


class GzipWrites(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = type("M", (), {"state_dir": self.tmp})()

    def test_snapshot_and_storage_files_round_trip(self):
        with mock.patch.object(T, "state_path", lambda m, f: os.path.join(self.tmp, f)):
            T.write_snapshot(self.model, "snap.json.gz", {"radarr": {"app": "radarr", "files": [{"title": "Ä"}]}})
            T.write_storage_files(self.model, [{"lib": "radarr", "title": "Heat", "size": 1}])
        self.assertEqual(T.read_snapshot(self.tmp, "snap.json.gz")["instances"]["radarr"]["files"][0]["title"], "Ä")
        self.assertEqual(T.read_storage_files(self.tmp)["files"], [{"lib": "radarr", "title": "Heat", "size": 1}])
        with gzip.open(os.path.join(self.tmp, "snap.json.gz"), "rb") as fh:
            self.assertIn("instances", json.loads(fh.read().decode("utf-8")))
        self.assertFalse([f for f in os.listdir(self.tmp) if f.endswith(".tmp")])


class StorageReadSlim(unittest.TestCase):
    def test_records_lose_what_no_reader_uses(self):
        items = [{"id": 1, "title": "Heat", "year": 1995, "tmdbId": 9, "path": "/m/Heat", "hasFile": False,
                  "movieFile": {"id": 5}, "images": [{"url": "x"}] * 3, "alternateTitles": [{"title": "y"}],
                  "overview": "long", "qualityProfileId": 1},
                 {"id": 2, "title": "Clue", "hasFile": False}]
        files = [{"id": 5, "movieId": 1, "size": 7, "relativePath": "Heat.mkv", "customFormats": [{"name": "a"}],
                  "languages": [{"name": "English"}], "customFormatScore": 50,
                  "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080}},
                  "mediaInfo": {"videoCodec": "x265", "audioCodec": "EAC3", "subtitles": "English/French/German",
                                "audioLanguages": "English", "runTime": "1:40:00"}}]
        stub = StubArr("radarr", [], files)
        real = stub.get

        def get(path):
            if path == "/movie":
                return items
            if path == "/rootfolder":
                return [{"path": "/m"}]
            if path == "/config/mediamanagement":
                return {"recycleBin": ""}
            return real(path)
        stub.get = get
        its, fl, profs, roots, rb = T.storage_read(stub, "radarr")
        self.assertEqual(len(fl), 1)                                   # found through movieFile, then dropped
        it, f = fl[0]
        for k in ("images", "alternateTitles", "overview", "movieFile"):
            self.assertNotIn(k, it)
        for k in ("id", "title", "year", "tmdbId", "path", "qualityProfileId"):
            self.assertIn(k, it)
        self.assertNotIn("customFormats", f)
        self.assertNotIn("languages", f)
        self.assertEqual(f["customFormatScore"], 50)
        self.assertEqual(f["mediaInfo"], {"videoCodec": "x265", "audioCodec": "EAC3", "runTime": "1:40:00"})
        self.assertIn("movieFile", items[0])                           # the arr's answer itself is not changed
        row = T.storage_file_row("radarr", "radarr", it, f)
        self.assertEqual((row["codec"], row["score"], row["quality"]), ("x265", 50, "Bluray-1080p"))


# --------------------------------------------------------------------------------------------- service caches
class ServiceCaches(P3.Base):
    def test_storage_list_is_dropped_when_idle_and_names_are_shared(self):
        rows = [{"lib": "radarr", "app": "radarr", "codec": "x265", "title": f"T{i}", "quality": "Bluray-1080p"}
                for i in range(3)]
        with mock.patch.object(T, "state_path", lambda m, f: os.path.join(self.sd, f)):
            T.write_storage_files(type("M", (), {})(), rows)
        d = self.svc.storage_files()
        self.assertEqual(len(d["files"]), 3)
        self.assertIs(d["files"][0]["codec"], d["files"][2]["codec"])
        self.assertIs(self.svc.storage_files(), d)                   # cached while in use
        self.svc.drop_idle_caches(idle=3600)
        self.assertIsNotNone(self.svc._storage_files_cache)
        self.svc._storage_files_used = time.monotonic() - 10
        self.svc.drop_idle_caches(idle=5)
        self.assertIsNone(self.svc._storage_files_cache)
        self.assertEqual(self.svc.storage_files()["files"], d["files"])   # read again on the next page

    def test_tick_drops_idle_caches(self):
        with mock.patch.object(S.Service, "drop_idle_caches") as m:
            self.svc.tick()
        m.assert_called_once_with()

    def test_staging_resolves_ids_from_the_per_title_index(self):
        P3.snap(self.sd, {"sonarr": [{"item": 42, "title": "Bluey", "year": 2018, "tvdbId": 353}] +
                          [{"item": 42, "title": "Bluey", "year": 2018, "tvdbId": 353, "season": s} for s in range(5)]})
        idx = self.svc.find_index()
        self.assertEqual(len(idx), 1)
        self.assertEqual((idx[0]["files"], idx[0]["tvdbId"]), (6, 353))
        with mock.patch.object(self.svc, "_files_snapshot", side_effect=AssertionError("full snapshot read")):
            ent = self.svc.resolve_overlay_title("sonarr", "sonarr", 42, None, None)
        self.assertEqual(ent["tvdbId"], 353)

    def test_find_index_is_reread_when_the_snapshot_changes_within_a_second(self):
        P3.snap(self.sd, {"radarr": [{"item": 5, "title": "Heat", "year": 1995}]})
        self.assertEqual(len(self.svc.find_index()), 1)
        P3.snap(self.sd, {"radarr": [{"item": 5, "title": "Heat", "year": 1995},
                                     {"item": 6, "title": "Heathers", "year": 1988}]})
        self.assertEqual(len(self.svc.find_index()), 2)


# --------------------------------------------------------------------------------------------- Leaving Soon
class LeavingSoonBounds(LS.Base):
    def test_default_max_per_run_and_a_count_of_the_rest(self):
        with mock.patch.object(T, "LS_MAX_PER_RUN", 1):
            rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11"})
        lib = self.report()["libraries"][0]
        self.assertEqual(lib["waiting"], 1)                              # a number, not the titles
        self.assertIn("1 more match", out)

    def test_page_caps_long_tables(self):
        n = S.LS_PAGE_ROWS + 37
        row = {"title": "T", "year": 2001, "entered": LS.NOW, "deadline": LS.NOW, "reason": "r", "due": False}
        rep = {"at": "2026-12-07T02:45:00", "mode": "apply", "libraries": [
            {"instance": "radarr", "section": "Movies", "added": [dict(row, title=f"A{i}") for i in range(n)],
             "removed": [], "in": [dict(row, title=f"I{i}") for i in range(n)], "waiting": 1234, "failed": []}]}
        last = S.clean_ls_report(rep)
        self.assertEqual(last["libraries"][0]["waiting"], 1234)
        old = S.clean_ls_report(dict(rep, libraries=[dict(rep["libraries"][0], waiting=["a", "b"])]))
        self.assertEqual(old["libraries"][0]["waiting"], 2)            # a report from before: the list's length
        html = S.render_leaving_soon({"now": "2026-12-07T09:00:00", "enabled": True, "collection": "Leaving Soon",
                                      "grace_days": 14, "unmonitor": True, "job": {"enabled": False},
                                      "last_run": last, "undo": None, "dry_run": "x"})
        self.assertEqual(len(set(re.findall(r"\bI(\d+)\b", html))), S.LS_PAGE_ROWS)
        self.assertEqual(len(set(re.findall(r"\bA(\d+)\b", html))), S.LS_PAGE_ROWS)
        self.assertEqual(html.count("37 more not shown"), 2)
        self.assertIn("1234 more match", html)


if __name__ == "__main__":
    unittest.main()
