"""External audit, arrtool.py functional items 1-16: each test fails without its fix. Offline.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, io, json, os, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

LDR = "Love, Death & Robots (2019) S01E18 The Secret War (1080p NF Webrip x265 10bit EAC3 5.1 - Ainz)[TAoE]"


# 1 -------------------------------------------------------------- import verdicts
class ImportVerdictSample(unittest.TestCase):
    def test_import_as_reasons_need_you_even_next_to_a_sample(self):
        V = T.import_verdict
        for reason in ("MatchedToMovieById", "MatchedToSeriesById", "NotInGrabHistory", "Unknown Movie",
                       "Found matching movie via grab history, but release was matched to movie by ID. Manual "
                       "Import required."):
            self.assertEqual(V([{"rejections": [{"reason": reason, "type": "permanent"}]},
                                {"rejections": [{"reason": "Sample", "type": "permanent"}]}])[0], "needs_you", reason)

    def test_unmapped_reason_next_to_a_sample_is_not_junk(self):
        self.assertEqual(T.import_verdict([{"rejections": [{"reason": "Some text no arr sends"}]},
                                           {"rejections": [{"reason": "Sample"}]}])[0], "needs_you")
        self.assertEqual(T.import_verdict([{"rejections": [{"reason": "Sample"}]},
                                           {"rejections": [{"reason": "No audio tracks detected"}]}])[0],
                         "failed_import")


# 2 -------------------------------------------------------------- repair-imports
class RepairImportsSafety(RV.Base):
    def run_repair(self):
        j = T.Journal(os.path.join(self.tmp, "j.jsonl"))
        return T.repair_recent_imports(self.model, {"sonarr": self.clients["sonarr"]}, "2026-11-30T00:00:00Z", True,
                                       j, lambda s: None)

    def add(self, fid, eid, codec, path=None, imported=None):
        sid = self.sonarr.items[0]["id"]
        self.sonarr.files.append({"id": fid, "seriesId": sid, "seasonNumber": 1, "releaseGroup": "",
                                  "mediaInfo": I.mi(codec, "EAC3"), "path": path,
                                  "relativePath": f"Season 1/Show - S01E{fid} - X [WEBRip-1080p].mkv"})
        self.sonarr.episodes = getattr(self.sonarr, "episodes", []) + [{"id": eid, "seriesId": sid,
                                                                        "episodeFileId": fid}]
        self.sonarr.history.append({"eventType": "downloadFolderImported", "episodeId": eid, "seriesId": sid,
                                    "date": "2026-12-01T16:51:39Z", "sourceTitle": LDR,
                                    "data": {"importedPath": imported} if imported else {}})

    def group(self, fid):
        return next(f for f in self.sonarr.files if f["id"] == fid)["releaseGroup"]

    def test_deleted_episode_skips_that_import_only(self):
        self.add(71, 181, "x265")
        sid = self.sonarr.items[0]["id"]
        self.sonarr.history.append({"eventType": "downloadFolderImported", "episodeId": 999, "seriesId": sid,
                                    "date": "2026-12-01T17:00:00Z", "sourceTitle": LDR})
        orig = self.sonarr.get

        def get(path):
            if path == "/episode/999":
                raise RuntimeError("GET /episode/999: HTTP 404 NotFound")
            return orig(path)
        self.sonarr.get = get
        self.assertEqual(self.run_repair(), 1)
        self.assertIn(self.group(71), {"TAoE", "Ainz"})

    def test_x264_file_is_not_given_an_x265_tier_group(self):
        self.add(72, 182, "x264")
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.group(72), "")

    def test_file_replaced_since_the_import_is_left_alone(self):
        self.add(73, 183, "x265", path="/tv/Show/Season 1/new.mkv", imported="/tv/Show/Season 1/old.mkv")
        self.assertEqual(self.run_repair(), 0)
        self.assertEqual(self.group(73), "")


# 3 -------------------------------------------------------------- repair-names scene titles
class SceneTitleEpisodes(unittest.TestCase):
    def test_episode_numbers_come_from_the_episodes(self):
        f = {"id": 5, "seasonNumber": 2, "releaseGroup": "Prof"}
        eps = [{"episodeFileId": 5, "episodeNumber": 7}, {"episodeFileId": 5, "episodeNumber": 8},
               {"episodeFileId": 6, "episodeNumber": 1}]
        self.assertEqual(T.scene_title_for("sonarr", {"title": "Show"}, f, eps), "Show.S02E07E08.1080p.WEB-DL.x265-Prof")

    def test_no_episode_no_title(self):
        self.assertIsNone(T.scene_title_for("sonarr", {"title": "Show"}, {"id": 5, "seasonNumber": 2,
                                                                          "releaseGroup": "Prof"}, []))


# 4 -------------------------------------------------------------- undo-labels: "" written, null read back
class UndoClearedGroup(RV.Base):
    def test_cleared_group_read_back_as_null_is_restored(self):
        path = os.path.join(self.tmp, "labels.jsonl")
        T.Journal(path).write("sonarr", "PUT", "/episodefile/21", {"releaseGroup": ""}, old={"releaseGroup": "Stabilized"})
        next(f for f in self.sonarr.files if f["id"] == 21)["releaseGroup"] = None
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=path, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("1 record(s) restored", out)
        self.assertEqual(next(f for f in self.sonarr.files if f["id"] == 21)["releaseGroup"], "Stabilized")


class CutOffJournal(RV.Base):
    """a journal a crash cut off in its last line is still undone, by every undo; damage elsewhere stops it plainly"""

    def journal(self):
        path = os.path.join(self.model.state_dir, "journals", "labels-20261206-120000.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        j = T.Journal(path)
        j.write("sonarr", "PUT", "/episodefile/21", {"releaseGroup": ""}, old={"releaseGroup": "Stabilized"}, phase="ok")
        j.write("sonarr", "PUT", "/episodefile/22", {"releaseGroup": ""}, old={"releaseGroup": "X"}, phase="attempt")
        return path

    def test_the_last_line_is_left_out_and_said(self):
        path = self.journal()
        with open(path, "a") as fh:
            fh.write('{"at": "2026-12-06T12:00:01", "instance": "son')
        next(f for f in self.sonarr.files if f["id"] == 21)["releaseGroup"] = None
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=path, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(next(f for f in self.sonarr.files if f["id"] == 21)["releaseGroup"], "Stabilized")
        self.assertIn("last line (line 3) is cut off", out)
        self.assertIn("may have been applied: sonarr PUT /episodefile/22", out)

    def test_a_damaged_line_in_the_middle_stops_it(self):
        path = self.journal()
        with open(path) as fh:
            lines = fh.read().splitlines()
        with open(path, "w") as fh:
            fh.write("\n".join([lines[0], lines[1][20:], lines[0]]) + "\n")
        with self.assertRaisesRegex(T.Abort, "line 2 is damaged, so nothing was undone"):
            T.undo_journal(path)

    def test_a_cut_line_with_rows_after_it_is_left_out_and_said(self):
        """1.3.0 (S9-5): cut at any place, the rest is undone; damage of another kind still stops it"""
        path = self.journal()
        with open(path) as fh:
            first, second = fh.read().splitlines()
        row = json.dumps(dict(json.loads(second), old={"t": "caf\u00e9", "on": True, "off": False, "none": None, "n": -4.5}))

        def lines(mid):
            with open(path, "w") as fh:
                fh.write("\n".join([first, mid, first]) + "\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rows = T.undo_journal(path)
            return rows, buf.getvalue()
        for at in range(9, len(row)):
            if row[at - 1] != "}":
                try:
                    rows, out = lines(row[:at])
                except T.Abort:
                    self.fail(f"cut here: {row[:at]}")
                self.assertEqual(rows, [json.loads(first)] * 2, row[:at])
                self.assertIn("the journal's line 2 is cut off", out)
        self.assertIn("line 2 is cut off (sonarr PUT /episodefile/22): left out. If that write was made, this undo "
                      "doesn't put it back", out)
        for bad in ("[1]", "\0" * 40, row[:30] + "\0" * 9 + row[45:], row.replace(": ", " ", 3), row + "}", row + row, row[5:]):
            with self.assertRaisesRegex(T.Abort, "line 2 is damaged, so nothing was undone", msg=bad):
                lines(bad)
        lines(row[:60])
        next(f for f in self.sonarr.files if f["id"] == 21)["releaseGroup"] = None
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=path, apply=True)
        self.assertEqual((rc, next(f for f in self.sonarr.files if f["id"] == 21)["releaseGroup"]), (0, "Stabilized"), out)

    def test_the_pages_undo_says_what_the_journal_does_not_tell(self):
        """its summary is the last lines: these come first in the output and were lost there"""
        def run():
            print("  the journal's line 2 is cut off: left out.")
            print("  may have been applied: tv PUT /x was started and the journal has no outcome for it.")
            print("  a\n  b\n  c\n  d\n  e")
            return 0
        buf = io.StringIO()
        with redirect_stdout(buf):
            T.undo_page(type("A", (), {"page": True, "apply": False})(), run)
        got = json.loads(buf.getvalue().splitlines()[-1])["summary"]
        self.assertEqual([x[:12] for x in got], ["the journal'", "may have bee", "b", "c", "d", "e"])


# 5 -------------------------------------------------------------- overlay-pin
class OverlayPinFixes(RV.Base):
    def test_same_title_remakes_and_radarr_entries(self):
        for s in self.sonarr.items:
            s["tvdbId"] = 1000 + s["id"]
        self.sonarr.items.append({"id": 4, "title": "Example Keep Show", "year": 2020, "qualityProfileId": 1,
                                  "monitored": True, "tvdbId": 2004, "seasons": []})
        self.radarr.items[0]["tmdbId"] = 51497
        self.model.o = {"schema": 1, "instances": {
            "sonarr": {"variants": {"Keep": [{"title": "Example Keep Show", "year": 2002},
                                             {"title": "Example Keep Show", "year": 2020}]}},
            "radarr": {"variants": {"Keep": [{"title": "Fast Five", "year": 2011}]}}}}
        rc, out = self.run_cmd(T.cmd_overlay_pin, apply=True)
        self.assertEqual(rc, 0, out)
        with open(self.overlay) as fh:
            o = json.load(fh)
        self.assertEqual([e.get("tvdbId") for e in o["instances"]["sonarr"]["variants"]["Keep"]], [1001, 2004])
        self.assertEqual(o["instances"]["radarr"]["variants"]["Keep"][0].get("tmdbId"), 51497)
        self.assertEqual([f for f in os.listdir(self.tmp) if ".tmp" in f], [])


# 6 -------------------------------------------------------------- plan_moves
class PlanMovesFixes(RV.Base):
    def profile(self, pid, name, score):
        return {"id": pid, "name": name, "formatItems": [{"format": 1, "name": "x", "score": score}]}

    def test_score_profiles_titles_move_on_the_first_plan(self):
        R = T.Builder(self.model, "sonarr").build()
        items = [{"id": 1, "title": "Example Keep Show", "year": 2002, "qualityProfileId": 1},
                 {"id": 2, "title": "Example Sitcom", "year": 1999, "qualityProfileId": 1}]
        profiles = [self.profile(1, "1080p", 0)]
        self.assertEqual(T.plan_moves(self.model, "sonarr", "sonarr", R, profiles, items, None, {"notes": []}), [])
        self.model.c["instances"]["sonarr"]["score_profiles"] = ["1080p"]
        moves = T.plan_moves(self.model, "sonarr", "sonarr", R, profiles, items, None, {"notes": []})
        self.assertEqual({m["title"]: m["to"] for m in moves}, {"Example Keep Show (2002)": RV.KEEP, "Example Sitcom (1999)": RV.EFF})

    def test_a_title_that_ends_in_its_year_says_it_once(self):
        R = T.Builder(self.model, "sonarr").build()
        self.model.c["instances"]["sonarr"]["score_profiles"] = ["1080p"]
        self.model.o["instances"]["sonarr"]["variants"]["Keep"].append({"title": "Example Remake (2004)", "year": 2004})
        moves = T.plan_moves(self.model, "sonarr", "sonarr", R, [self.profile(1, "1080p", 0)],
                             [{"id": 1, "title": "Example Remake (2004)", "year": 2004, "qualityProfileId": 1}], None,
                             {"notes": []})
        self.assertEqual([m["title"] for m in moves], ["Example Remake (2004)"])

    def test_nothing_leaves_keep_while_suppressed(self):
        R = T.Builder(self.model, "sonarr").build()
        self.model.o["instances"]["sonarr"]["variants"]["Keep"].append({"title": "Renamed Show", "year": 2001})
        items = [{"id": 1, "title": "Example Keep Show", "year": 2002, "qualityProfileId": 3},   # Efficient -> Keep
                 {"id": 2, "title": "Example Sitcom", "year": 1999, "qualityProfileId": 2}]      # Keep -> Efficient
        profiles = [self.profile(1, "1080p", 10), self.profile(2, RV.KEEP, 10), self.profile(3, RV.EFF, 10)]
        ops = {"notes": []}
        moves = T.plan_moves(self.model, "sonarr", "sonarr", R, profiles, items, None, ops)
        self.assertTrue(any("OUTBOUND MOVES SUPPRESSED" in n for n in ops["notes"]))
        self.assertEqual([(m["title"], m["to"]) for m in moves], [("Example Keep Show (2002)", RV.KEEP)])


# 7 -------------------------------------------------------------- plan: an unreachable library
class UnreadLibraryDeletes(unittest.TestCase):
    def test_every_delete_needs_confirming(self):
        plan = {"instances": {"radarr": {"ops": {"cf_delete": [{"id": 7, "name": "Old", "why": "unused"}]}}}}
        self.assertEqual(T.scored_deletes(plan, {"radarr": []}), [])
        d = T.scored_deletes(plan, {"radarr": []}, ["sonarr-4k"])
        self.assertEqual([(x["instance"], x["id"]) for x in d], [("radarr", 7)])
        self.assertIn("sonarr-4k", d[0]["scored"][0])


# 8 -------------------------------------------------------------- restore: a title deleted since the backup
class RestoreDeletedTitle(RV.Base):
    def test_other_titles_in_the_batch_are_restored(self):
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        was = {m["id"]: m["qualityProfileId"] for m in self.radarr.items}
        self.radarr.items = [m for m in self.radarr.items if m["id"] != 3]
        for m in self.radarr.items:
            m["qualityProfileId"] = 2 if was[m["id"]] == 1 else 1
        orig = self.radarr.put

        def put(path, body):
            if path == "/movie/editor" and set(body["movieIds"]) - {m["id"] for m in self.radarr.items}:
                raise RuntimeError("PUT /movie/editor: HTTP 404 Movie with ID 3 does not exist")
            return orig(path, body)
        self.radarr.put = put
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual({m["id"]: m["qualityProfileId"] for m in self.radarr.items}, {1: was[1], 2: was[2]})
        self.assertIn("no longer exist", out)


# 9 -------------------------------------------------------------- rename-apply --pilot
class PilotOnly(RV.Base):
    def setUp(self):
        super().setUp()
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        self.radarr.naming = dict({"id": 1}, **T.naming_target(self.model, "radarr", {}))
        T.write_json_atomic(T.state_path(self.model, "rename-plan.json"), {"order": [
            {"instance": "radarr", "id": 1, "title": "Same Name", "monitored": True},
            {"instance": "sonarr", "id": 1, "title": "Same Name", "monitored": True}]})

    def pilot(self, apply):
        return self.run_cmd(T.cmd_rename_apply, set_format=False, pilot="Same Name", affected=False,
                            every_title=False, limit=0, pause=0, apply=apply, all_instances=False, only=["sonarr"])

    def test_only_picks_the_library(self):
        rc, out = self.pilot(False)
        self.assertEqual(rc, 0, out)
        self.assertIn("Same Name (sonarr)", out)
        self.assertNotIn("(radarr)", out)

    def test_no_empty_rename_command(self):
        orig, calls = self.sonarr.get, []

        def get(path):
            if path.startswith("/rename"):
                calls.append(path)
                return [{"episodeFileId": 21, "existingPath": "/a.mkv", "newPath": "/b.mkv"}] if len(calls) == 1 else []
            return orig(path)
        self.sonarr.get = get
        rc, out = self.pilot(True)
        self.assertEqual(rc, 0, out)
        self.assertFalse([c for c in self.sonarr.commands if c["name"] == "RenameFiles"], self.sonarr.commands)


# 10 ------------------------------------------------------------- config validation
class ValidateConfig(unittest.TestCase):
    def model(self, edit):
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        edit(c)
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, need_overlay=False)

    def test_lidarr_version_override_is_accepted(self):
        self.model(lambda c: c.setdefault("decisions", {}).update(allow_untested_arr_versions=["lidarr 4"]))

    def test_ladder_without_tiers_stops_at_load(self):
        with self.assertRaisesRegex(T.Abort, "tiers"):
            self.model(lambda c: c["instances"]["sonarr-cartoons"].pop("tiers"))

    def test_addon_without_ladders_stops_at_load(self):
        def edit(c):
            c["ladders"] = {}
            for i in c["instances"].values():
                if i.get("mode") == "tiered":
                    i["mode"] = "protect"
        with self.assertRaisesRegex(T.Abort, "addon"):
            self.model(edit)


# 11 ------------------------------------------------------------- queue-review: unmatched downloads
class QueueReviewUnmatched(RV.Base):
    def test_no_series_or_movie_id(self):
        rec = {"id": 5, "downloadId": "X", "title": "Unknown.S01E01.1080p.WEB.x265-GRP", "size": 1e9,
               "protocol": "torrent"}
        self.sonarr.queue = [dict(rec)]
        self.radarr.queue = [dict(rec, title="Unknown.2020.1080p.WEB.x265-GRP")]
        # read (the includeUnknown flags), but not judged: it has no profile, runtime or language to judge it by
        self.assertEqual(T.queue_review(self.model, "sonarr", self.sonarr, "sonarr"), [])
        self.assertEqual(T.queue_review(self.model, "radarr", self.radarr, "radarr"), [])
        matched = dict(rec, seriesId=1, series={"title": "S", "runtime": 45})
        self.sonarr.queue = [matched]
        self.assertEqual(len(T.queue_review(self.model, "sonarr", self.sonarr, "sonarr")), 1)


# 12 ------------------------------------------------------------- import-check language codes
class LanguageCodes(unittest.TestCase):
    def test_two_letter_and_regional_codes(self):
        eng = {"originalLanguage": {"name": "English"}}
        for tag in ("en", "en-GB", "eng"):
            self.assertIsNone(T.language_problem({"mediaInfo": {"audioLanguages": tag}}, eng), tag)
        self.assertIsNone(T.language_problem({"mediaInfo": {"audioLanguages": "ja/en"}},
                                             {"originalLanguage": {"name": "Japanese"}}))
        self.assertIn("audio is fre", T.language_problem({"mediaInfo": {"audioLanguages": "fre"}}, eng))
        self.assertIn("first audio track", T.language_problem({"mediaInfo": {"audioLanguages": "fr/en"}}, eng))


# 13 ------------------------------------------------------------- sweep: pool guard at 0, spent lanes
class SweepFixes(RV.Base):
    def test_pool_guard_runs_at_zero_free(self):
        sw = {"max_queue": 25, "batch": 5, "prowlarr_budget": False}
        with mock.patch.object(T, "host_guards", lambda m, s: [{"guard": "cache", "state": "ok", "free_bytes": 0,
                                                                "detail": "x"}]):
            self.assertIn("download pool", T.sweep_guards(self.model, {}, sw) or "")

    def test_all_lanes_spent_ends_the_run(self):
        from test_sweep_and_apply import SweepLock
        self.model.c["sweep"]["lanes"] = {"x264": 1, "cf_score": 1, "cutoff": 1, "missing": 1}
        SweepLock.applied(self)
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        meta = T.load_meta(self.model)
        meta.update({f"spent-{L}": {"lane": L, "last": time.time()} for L in T.LANE_ORDER})
        T.save_meta(self.model, meta)
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=0, preview=None,
                               probe=None, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("every lane left has spent its share for today", out)
        self.assertNotIn("MoviesSearch", {c["name"] for c in self.radarr.commands})

    verified = property(lambda self: os.path.join(self.model.state_dir, "verified.json"))


# 14 ------------------------------------------------------------- queue-clean: loop threshold, failed deletes
class QueueCleanFixes(F.QueueClean):
    def test_grab_loop_threshold_follows_config(self):
        now = F.utc()
        self.radarr.history = [{"eventType": "grabbed", "date": now, "downloadId": f"L{k}", "movieId": 2,
                                "movie": {"title": "Hacksaw Ridge"}} for k in range(2)]
        self.assertEqual(T.grab_loops(self.radarr, "radarr", 7), {})
        self.assertEqual(list(T.grab_loops(self.radarr, "radarr", 7, min_count=2)), ["2"])

    def test_refused_delete_is_not_a_removal(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'")]
        orig = self.radarr.delete

        def delete(path):
            if path.startswith("/queue/"):
                raise RuntimeError(f"DELETE {path}: HTTP 500")
            return orig(path)
        self.radarr.delete = delete
        rc, out = self.run_clean(apply=True)
        self.assertIn("could not remove", out)
        self.assertEqual(T.queue_clean_removals(self.model), [])


# 15 ------------------------------------------------------------- torrent-audit
class TorrentAuditRaces(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d, True)

    def test_usenet_folder_any_case_is_skipped(self):
        root = os.path.join(self.d, "Usenet", "complete")
        os.makedirs(root)
        rep = T.torrent_audit({"torrents": {}, "arr_clients": {}}, {}, roots=[root], check_links=False)
        self.assertEqual(rep["roots"], [])

    def test_file_gone_mid_walk_is_skipped(self):
        os.makedirs(os.path.join(self.d, "a"))
        snap = {"arr_clients": {"x": {"category": "radarr", "name": "qb"}},
                "torrents": {"h": {"category": "radarr", "progress": 1, "content_path": "/data/a", "save_path": "/data",
                                   "name": "a"}}}
        with mock.patch.object(T, "_largest_file", lambda p, limit=2000: os.path.join(self.d, "gone.mkv")):
            rep = T.torrent_audit(snap, {"/data": self.d}, roots=[self.d])
        self.assertEqual(rep["not_linked"], [])


# 16 ------------------------------------------------------------- fleet: which Prowlarr app is which arr
class ProwlarrAppPairing(unittest.TestCase):
    def rows(self, *urls):
        return [{"name": u, "impl": "Radarr", "port": T._port_of(u), "host": T._host_of(u)} for u in urls]

    def test_same_port_different_hosts(self):
        rows = self.rows("http://radarr:7878", "http://radarr-4k:7878")
        self.assertEqual(T._prowlarr_app_for("radarr", "http://radarr-4k:7878/api/v3", rows)["name"],
                         "http://radarr-4k:7878")
        self.assertEqual(T._prowlarr_app_for("radarr", "http://radarr:7878/api/v3", rows)["name"], "http://radarr:7878")
        # the arr is reached by IP, Prowlarr uses container names: two candidates, no guess
        self.assertEqual(T._prowlarr_app_for("radarr", "http://10.0.0.5:7878/api/v3", rows), "ambiguous")
        self.assertEqual(T._prowlarr_app_for("radarr", "http://10.0.0.5:7878/api/v3", rows[:1])["name"],
                         "http://radarr:7878")
        self.assertIsNone(T._prowlarr_app_for("sonarr", "http://radarr:7878/api/v3", rows))


if __name__ == "__main__":
    unittest.main()
