"""1.1.1 (plan item A9): the audit's monitor review and its two To fix lists, Unmonitored but upgradable and At your
quality, still monitored, with Monitor the ticked… (the capped bulk form of Monitor…, behind a red confirm).

The review only reads; the rows offer the single Monitor… / Unmonitor…; the bulk press is capped in the service and in
arrtool (BULK_ACT_MAX). Offline; made-up titles only.
Run: python3 -m unittest tests.test_monitor_review -v"""
import inspect, json, os, re, sys, tempfile, shutil, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

SEP = T.SEP
# Bluray-1080p (id 7) is the cutoff; WEBDL-720p (id 5) below it; HDTV-720p (4) not allowed
PROFILE = {"id": 1, "name": "1080p", "upgradeAllowed": True, "cutoff": 7, "cutoffFormatScore": 5600,
           "items": [{"quality": {"id": 4, "name": "HDTV-720p"}, "allowed": False},  # profile items: one level
                     {"quality": {"id": 5, "name": "WEBDL-720p"}, "allowed": True},
                     {"id": 1001, "name": "WEB 1080p", "allowed": True,
                      "items": [{"quality": {"id": 3, "name": "WEBDL-1080p"}},
                                {"quality": {"id": 15, "name": "WEBRip-1080p"}}]},
                     {"quality": {"id": 7, "name": "Bluray-1080p"}, "allowed": True}]}
KEEP = dict(PROFILE, id=2, name="1080p" + SEP + "Keep", upgradeAllowed=False)
EFF = dict(PROFILE, id=3, name="1080p" + SEP + "Efficient", cutoffFormatScore=2200)


def q(qid, name):
    """a file's quality as the arr stores it: {"quality": {"quality": {...}, "revision": ...}}"""
    return {"quality": {"quality": {"id": qid, "name": name}, "revision": {"version": 1}}}


class FakeModel:
    def __init__(self, overlay=None, protect=False):
        self.d = {"x265_tiers": {"qxr": {"names": ["QxR"]}, "compact": {"names": ["Edge2020"]},
                                 "megusta": {"names": ["MeGusta"]}}}
        self.o = {"instances": overlay or {}}
        self._protect = protect

    def protected(self, n):
        return self._protect


class FakeArr:
    """GET only; any write fails the test"""

    def __init__(self, app, items, files, history=None, profiles=(PROFILE, KEEP, EFF)):
        self.app, self.items, self.files, self.history = app, items, files, history or {}
        self.profiles = list(profiles)
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        u = urllib.parse.urlparse(path)
        p, qs = u.path, urllib.parse.parse_qs(u.query)
        if p in ("/movie", "/series"):
            return self.items
        if p == "/qualityprofile":
            return self.profiles
        if p == "/moviefile":
            ids = {int(x) for x in qs.get("movieId", [])}
            return [f for f in self.files if f["movieId"] in ids]
        if p == "/episodefile":
            sid = int(qs["seriesId"][0])
            return [f for f in self.files if f["seriesId"] == sid]
        if p == "/history/movie":
            return self.history.get(int(qs["movieId"][0]), [])
        if p == "/history/series":
            return self.history.get((int(qs["seriesId"][0]), int(qs["seasonNumber"][0])), [])
        raise AssertionError(f"unexpected read {path}")

    def put(self, *a, **k):
        raise AssertionError("the monitor review only reads")

    post = delete = put


def grab(src):
    return {"eventType": "grabbed", "data": {"releaseSource": src}}


def movie(i, title, monitored, profile=1, has=True):
    return {"id": i, "title": title, "year": 2000 + i, "monitored": monitored, "qualityProfileId": profile,
            "hasFile": has, "tmdbId": 100 + i}


def mfile(mid, score, group="QxR", quality=(7, "Bluray-1080p")):
    return dict({"id": 900 + mid, "movieId": mid, "customFormatScore": score, "releaseGroup": group},
                **q(*quality))


class Radarr(unittest.TestCase):
    def run_it(self, items, files, history=None, overlay=None):
        cli = FakeArr("radarr", items, files, history)
        return T.monitor_review(FakeModel(overlay), "radarr", cli, "radarr"), cli

    def test_a_title_that_any_keep_entry_names_is_not_offered(self):
        """1.2.10: Standard first in a hand-edited file, Keep second"""
        both = {"Standard": [{"title": "Low One", "tmdbId": 101}], "Keep": [{"title": "Low One"}]}
        for overlay, n in ((None, 1), ({"radarr": {"variants": both}}, 0)):
            res, _ = self.run_it([movie(1, "Low One", False)], [mfile(1, 3700)], overlay=overlay)
            self.assertEqual(len(res["low"]), n)

    def test_unmonitored_well_under_until_is_listed_with_why(self):
        items = [movie(1, "Low One", False), movie(2, "Near One", False), movie(3, "Kept One", False, profile=2),
                 movie(4, "Monitored Low", True), movie(5, "No File", False, has=False),
                 movie(6, "Hand Compact", False), movie(7, "Auto Compact", False), movie(8, "Staged Keep", False)]
        files = [mfile(1, 3700), mfile(2, 5300), mfile(3, 600), mfile(4, 3700), mfile(6, 600, "Edge2020"),
                 mfile(7, 600, "Edge2020"), mfile(8, 3700)]
        history = {1: [grab("InteractiveSearch"), grab("Rss")], 6: [grab("InteractiveSearch")], 7: [grab("Search")]}
        res, cli = self.run_it(items, files, history,
                               overlay={"radarr": {"variants": {"Keep": [{"title": "Staged Keep", "tmdbId": 108}]}}})
        low = {r["title"]: r for r in res["low"]}
        self.assertEqual(sorted(low), ["Auto Compact", "Low One"])
        r = low["Low One"]
        self.assertEqual((r["score"], r["until"], r["group"], r["tier"], r["hand"], r["auto"]),
                         (3700, 5600, "QxR", "qxr", 1, 1))
        self.assertEqual(low["Auto Compact"]["tier"], "compact")
        self.assertEqual(res["left_out"], {"low_handpicked_compact": 1, "low_keep": 1, "low_overlay": 1})
        self.assertEqual(res["low_count"], 2)
        self.assertTrue(all(c.startswith(("/movie", "/qualityprofile", "/moviefile", "/history/movie"))
                            for c in cli.calls))

    def test_at_quality_needs_until_and_the_quality_cutoff(self):
        items = [movie(1, "Done One", True), movie(2, "Low Quality", True), movie(3, "Low Score", True),
                 movie(4, "Off One", False), movie(5, "Keep One", True, profile=2), movie(6, "Group Cutoff", True)]
        files = [mfile(1, 5600), mfile(2, 5600, quality=(5, "WEBDL-720p")), mfile(3, 5500), mfile(4, 5600),
                 mfile(5, 5600), mfile(6, 5800, quality=(3, "WEBDL-1080p"))]
        res, _ = self.run_it(items, files)
        done = {r["title"]: r for r in res["done"]}
        self.assertEqual(sorted(done), ["Done One"])
        self.assertEqual((done["Done One"]["quality"], done["Done One"]["cutoff_quality"]),
                         ("Bluray-1080p", "Bluray-1080p"))
        # a group can be the cutoff: a quality in it meets it
        p = dict(PROFILE, cutoff=1001)
        cli = FakeArr("radarr", [movie(6, "Group Cutoff", True)], [mfile(6, 5800, quality=(3, "WEBDL-1080p"))],
                      profiles=[p])
        res = T.monitor_review(FakeModel(), "radarr", cli, "radarr")
        self.assertEqual([r["title"] for r in res["done"]], ["Group Cutoff"])
        self.assertEqual(res["done"][0]["cutoff_quality"], "WEB 1080p")

    def test_quality_ranks(self):
        ranks, cut = T.profile_quality_ranks(PROFILE)
        self.assertEqual(ranks, {5: 1, 3: 2, 15: 2, 7: 3})       # HDTV-720p isn't allowed
        self.assertEqual(cut, 3)
        self.assertEqual(T.profile_quality_ranks({}), ({}, None))

    def test_an_unscored_file_is_never_listed(self):
        f = mfile(1, 0)
        f.pop("customFormatScore")
        res, _ = self.run_it([movie(1, "Unscored", False), movie(2, "Unscored2", True)], [f, dict(f, movieId=2)])
        self.assertEqual((res["low"], res["done"]), ([], []))

    def test_history_reads_are_capped(self):
        items = [movie(i, f"T{i}", False) for i in range(1, 6)]
        files = [mfile(i, 100) for i in range(1, 6)]
        old = T.MONITOR_REVIEW_HISTORY_MAX
        T.MONITOR_REVIEW_HISTORY_MAX = 2
        self.addCleanup(setattr, T, "MONITOR_REVIEW_HISTORY_MAX", old)
        res, cli = self.run_it(items, files)
        self.assertEqual(sum(1 for c in cli.calls if c.startswith("/history")), 2)
        self.assertEqual(sum(1 for r in res["low"] if r.get("history") is False), 3)
        self.assertTrue(res["history_capped"])

    def test_the_upgrade_search_cache_answers_first(self):
        items = [movie(i, f"T{i}", False) for i in range(1, 4)]
        files = [mfile(i, 100) for i in range(1, 4)]
        cache = {"radarr": {"app": "radarr", "imports": {"10": [1, 1.0, 3760, "InteractiveSearch"],
                                                          "11": [2, 1.0, 3760, "Rss"], "12": [2, 2.0, 650, "manual"]}}}
        with mock.patch.object(T, "load_provenance", return_value=cache):
            res, cli = self.run_it(items, files)
        low = {r["title"]: r for r in res["low"]}
        self.assertEqual((low["T1"]["hand"], low["T1"]["auto"]), (1, 0))
        self.assertEqual((low["T2"]["hand"], low["T2"]["auto"]), (1, 1))
        self.assertEqual([c for c in cli.calls if c.startswith("/history")], ["/history/movie?movieId=3&eventType=1"])


def series(i, title, monitored, seasons, status="ended", profile=1):
    return {"id": i, "title": title, "year": 1990 + i, "monitored": monitored, "qualityProfileId": profile,
            "status": status, "tvdbId": 500 + i,
            "seasons": [{"seasonNumber": sn, "monitored": on,
                         "statistics": dict({"episodeFileCount": have, "totalEpisodeCount": total}, **extra)}
                        for sn, on, have, total, extra in seasons]}


def efile(sid, sn, k, score, group="QxR", quality=(7, "Bluray-1080p")):
    return dict({"id": sid * 1000 + sn * 100 + k, "seriesId": sid, "seasonNumber": sn, "customFormatScore": score,
                 "releaseGroup": group}, **q(*quality))


class Sonarr(unittest.TestCase):
    def test_lists(self):
        items = [
            # unmonitored series: season 1 low (season flag on), season 2 at until; season 0 never listed
            series(1, "Off Show", False, [(0, False, 1, 1, {}), (1, True, 2, 2, {}), (2, True, 1, 1, {})]),
            # monitored series, season 2 off and low
            series(2, "Half Show", True, [(1, True, 1, 1, {}), (2, False, 1, 1, {})]),
            # continuing: seasons 1 and 2 done; season 3 airing (an episode still to come) stays
            series(3, "Running Show", True, [(1, True, 2, 2, {}), (2, True, 1, 1, {}),
                                             (3, True, 1, 1, {"nextAiring": "2027-01-01"})], status="continuing"),
            # continuing, its last season complete: it may still get episodes, so it stays
            series(6, "Fresh Show", True, [(1, True, 1, 1, {})], status="continuing"),
            # ended and every season done: one whole-series row
            series(4, "Ended Show", True, [(1, True, 1, 1, {}), (2, True, 1, 1, {})]),
            # ended but one season incomplete: only the complete season
            series(5, "Gappy Show", True, [(1, True, 1, 1, {}), (2, True, 1, 2, {})]),
        ]
        files = [efile(1, 0, 1, 100), efile(1, 1, 1, 3700), efile(1, 1, 2, 4200), efile(1, 2, 1, 5600),
                 efile(2, 1, 1, 5600), efile(2, 2, 1, 600, "MeGusta"),
                 efile(3, 1, 1, 5600), efile(3, 1, 2, 5700), efile(3, 2, 1, 5600), efile(3, 3, 1, 5600),
                 efile(4, 1, 1, 5600), efile(4, 2, 1, 5600),
                 efile(5, 1, 1, 5600), efile(5, 2, 1, 5600), efile(6, 1, 1, 5600)]
        cli = FakeArr("sonarr", items, files, {(2, 2): [grab("Search")]})
        res = T.monitor_review(FakeModel(), "sonarr", cli, "sonarr")
        low = {(r["title"], r["season"]): r for r in res["low"]}
        self.assertEqual(sorted(low), [("Half Show", 2), ("Off Show", 1)])
        off = low[("Off Show", 1)]
        self.assertEqual((off["series_on"], off["season_on"], off["also_on"], off["score"], off["files"]),
                         (False, True, [2], 3700, 2))
        half = low[("Half Show", 2)]
        self.assertEqual((half["series_on"], half["season_on"], half["tier"], half["auto"]),
                         (True, False, "megusta", 1))
        done = {(r["title"], r["season"]): r for r in res["done"]}
        self.assertEqual(sorted(done, key=str), sorted([("Ended Show", None), ("Gappy Show", 1), ("Half Show", 1),
                                                        ("Running Show", 1), ("Running Show", 2)], key=str))
        self.assertTrue(done[("Ended Show", None)]["whole"])
        self.assertEqual(done[("Running Show", 1)]["status"], "continuing")
        self.assertEqual(res["left_out"].get("done_last_season"), 1)
        # never a continuing series as a whole
        self.assertFalse(any(r.get("whole") and r["title"] == "Running Show" for r in res["done"]))

    def test_audit_file_lists_are_reused(self):
        items = [series(1, "Off Show", False, [(1, True, 1, 1, {})])]
        cli = FakeArr("sonarr", items, [])
        res = T.monitor_review(FakeModel(), "sonarr", cli, "sonarr", items=items, profiles=[PROFILE],
                               file_lists={1: [efile(1, 1, 1, 100)]})
        self.assertEqual(len(res["low"]), 1)
        self.assertFalse(any(c.startswith(("/episodefile", "/series", "/qualityprofile")) for c in cli.calls))


class Audit(unittest.TestCase):
    def test_the_audit_writes_it_and_a_failure_never_stops_it(self):
        src = inspect.getsource(T.cmd_audit)
        self.assertEqual(src.count("audit_monitor_review("), 2)        # Managed and protected libraries alike
        self.assertIn("MONITOR_REVIEW_FILE", src)

        class Boom:
            def get(self, path):
                raise RuntimeError("down")
        keep = {}
        lines = T.audit_monitor_review(FakeModel(), "radarr", Boom(), "radarr", keep)
        self.assertIn("not checked", lines[0])
        self.assertIn("error", keep["radarr"])
        self.assertEqual(T.audit_monitor_review(FakeModel(), "lidarr", Boom(), "lidarr", {}), [])


class BulkCap(unittest.TestCase):
    def test_arrtool_and_service_caps(self):
        self.assertEqual(T.BULK_ACT_MAX["monitor"], 25)
        self.assertIsNone(T.bulk_act_refusal("monitor", 25))
        self.assertIn("at most 25", T.bulk_act_refusal("monitor", 26))
        self.assertEqual(S.FIX_BULK_ACTS["monitor"]["max"], 25)
        self.assertLessEqual(S.FIX_BULK_ACTS["monitor"]["max"], S.ACT_BURST[0])
        self.assertTrue(S.FIX_BULK_ACTS["monitor"]["danger"])
        self.assertNotIn("monitor", S.FIX_BULK_REPORT_ONLY_KINDS)
        self.assertNotIn("monitor", T.BULK_REPORT_ONLY_OK)
        self.assertNotIn(S.FIX_BULK_ACT_POST, S.JS_POSTS)
        # unmonitor's cap stays the 1.0.9 one
        self.assertEqual(T.BULK_ACT_MAX["unmonitor"], 10)


def wj(state, name, obj):
    os.makedirs(state, exist_ok=True)
    with open(os.path.join(state, name), "w") as fh:
        json.dump(obj, fh)


class Rows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def svc(self, rep):
        wj(self.tmp, T.MONITOR_REVIEW_FILE, rep)
        svc = S.Service.__new__(S.Service)
        svc.state_dir = self.tmp
        svc.cfg = {"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr", "mode": "protect"}}}
        rows = []

        def add(area, lib, ident, what, **kw):
            rows.append(dict(kw, id=f"{area}:{lib or '-'}:{ident}", area=area, library=lib, what=what))
        svc.monitor_review_fix_rows(add)
        return rows

    REP = {"at": "x", "instances": {
        "radarr": {"app": "radarr", "low": [
            {"item": 4, "title": "Harbor <Lights>", "year": 2001, "season": None, "profile": "1080p", "until": 5600,
             "score": 3700, "files": 1, "group": "QxR", "tier": "qxr", "share": 1.0, "hand": 2, "auto": 0}],
            "done": [{"item": 5, "title": "Done Film", "year": 1999, "season": None, "profile": "1080p", "until": 5600,
                      "score": 5600, "files": 1, "quality": "Bluray-1080p", "cutoff_quality": "Bluray-1080p"}]},
        "sonarr": {"app": "sonarr", "low": [
            {"item": 7, "title": "Off Show", "year": 1991, "season": 1, "profile": "1080p", "until": 5600,
             "score": 3700, "files": 2, "group": "QxR", "tier": "qxr", "share": 1.0, "hand": 0, "auto": 0,
             "series_on": False, "season_on": False, "also_on": [2, 3]}],
            "done": [{"item": 8, "title": "Ended Show", "season": None, "whole": True, "seasons": 2, "profile": "1080p",
                      "until": 5600, "score": 5600, "files": 2, "quality": "Bluray-1080p",
                      "cutoff_quality": "Bluray-1080p"},
                     {"item": 9, "title": "Running", "season": 1, "status": "continuing", "profile": "1080p",
                      "until": 5600, "score": 5700, "files": 3, "quality": "Bluray-1080p",
                      "cutoff_quality": "Bluray-1080p"}]},
        "gone-lib": {"app": "radarr", "low": [{"item": 1, "title": "X", "until": 5600, "score": 1}]},
        "broken": {"app": "radarr", "error": "down"}}}

    def test_rows_and_their_commands(self):
        rows = self.svc(self.REP)
        by = {r["id"]: r for r in rows}
        self.assertEqual(sorted(by), ["at-quality:radarr:5:0", "at-quality:sonarr:8:0", "at-quality:sonarr:9:1",
                                      "unmonitored:radarr:4:0", "unmonitored:sonarr:7:1"])
        r = by["unmonitored:radarr:4:0"]
        self.assertEqual(r["what"], "Harbor <Lights> (2001)")
        self.assertIn("3,700", r["detail"])
        self.assertIn("1,900 under", r["detail"])
        self.assertEqual([a["do"] for a in r["acts"]], ["monitor"])
        self.assertIn("Grabbed 2 times by hand", " ".join(r["why"]))
        s = by["unmonitored:sonarr:7:1"]
        self.assertEqual([(a["do"], a.get("season")) for a in s["acts"]], [("monitor", None), ("monitor", "1")])
        self.assertIn("seasons 2, 3", " ".join(s["why"]))
        self.assertIn("The series and this season are unmonitored", s["detail"])
        e = by["at-quality:sonarr:8:0"]
        self.assertEqual([(a["do"], a.get("season"), a["label"]) for a in e["acts"]],
                         [("unmonitor", None, "Unmonitor the series…")])
        self.assertIn("has ended", e["detail"])
        self.assertIn("Score: the lowest of 2 files 5,600, at least the until score 5,600.", e["why"])
        self.assertIn("Quality: Bluray-1080p, at least the cutoff Bluray-1080p.", by["at-quality:radarr:5:0"]["why"])
        for x in rows:
            self.assertLess(len(x["detail"]), 200, x["detail"])            # no wall of text (layout check)
        self.assertEqual(by["at-quality:sonarr:9:1"]["acts"][0]["season"], "1")
        self.assertIn("still running", " ".join(by["at-quality:sonarr:9:1"]["why"]))
        # the bulk forms read the rows' own commands
        self.assertEqual(len(S.fix_row_bulk_fs(dict(s, ignored=False), "monitor")), 2)
        self.assertEqual(S.fix_row_bulk_fs(dict(e, ignored=False), "monitor"), [])
        self.assertEqual(S.fix_row_bulk_fs(dict(e, ignored=False), "unmonitor")[0]["do"], "unmonitor")
        self.assertEqual(S.FIX_TAB_OF["unmonitored"], "suggestions")
        self.assertEqual(S.FIX_TAB_OF["at-quality"], "suggestions")
        self.assertIn("unmonitored", S.FIX_SOURCES["audit"])

    def test_page_escapes_and_has_the_buttons(self):
        rows = [dict(r, ignored=False) for r in self.svc(self.REP)]
        S.PAGE_AUTH_FN = lambda: True
        html = S.render_fix(rows, tab="suggestions")
        self.assertIn("Harbor &lt;Lights&gt;", html)
        self.assertNotIn("<Lights>", html)
        self.assertIn("Unmonitored but upgradable", html)
        self.assertIn("At your quality and still monitored", html)
        self.assertIn(f"formaction='{S.FIX_BULK_ACT_POST}' name=kind value='monitor'", html)
        self.assertIn("Monitor the ticked…", html)
        self.assertIn("Unmonitor the ticked…", html)
        self.assertIn("25 to monitor", html)

    def test_no_file_no_rows(self):
        svc = S.Service.__new__(S.Service)
        svc.state_dir = self.tmp
        svc.cfg = {"instances": {}}
        rows = []
        svc.monitor_review_fix_rows(lambda *a, **k: rows.append(a))
        self.assertEqual(rows, [])


class Confirm(unittest.TestCase):
    def test_the_monitor_confirm_is_red_and_says_downloads(self):
        cmds = [("unmonitored:radarr:4:0", "Harbor <Lights> (2001)", "radarr",
                 {"do": "monitor", "instance": "radarr", "item": "4", "title": "Harbor <Lights> (2001)"}),
                ("unmonitored:sonarr:7:1", "Off Show", "sonarr",
                 {"do": "monitor", "instance": "sonarr", "item": "7", "season": "1", "title": "Off Show"})]
        p = {"kind": "monitor", "ids": ["unmonitored:radarr:4:0", "unmonitored:sonarr:7:1"], "cmds": cmds,
             "left": [], "over": 3}
        h = S.render_fix_bulk_confirm(p, "/fix?area=unmonitored")
        self.assertIn("dlg-bad", h)
        self.assertNotIn("dlg-info", h)
        self.assertIn("<div class='banner bad' role=alert><b>Monitoring turns searching on.</b>", h)
        self.assertIn("Up to 2 titles or seasons listed here may download a new copy", h)
        self.assertIn("required> I checked the list: monitor these 2 titles or seasons; each may download a new "
                      "copy</label>", h)
        self.assertIn("At most 25 a press.", h)
        on = "turns on every episode of the season, also ones you turned off by hand"                 # 1.2.8 (H2-4)
        self.assertIn(on, h)
        self.assertIn(on, S.FIX_BULK_ACTS["unmonitor"]["undo"])
        for do in ("monitor", "unmonitor"):
            f = {"do": do, "instance": "sonarr", "title": "Harbor", "item": "7"}
            self.assertIn(on, S.confirm_flat(S.act_confirm_text(dict(f, season="1"))))
            self.assertNotIn(on, S.confirm_flat(S.act_confirm_text(f)))              # a whole series changes only its own flag
        self.assertIn("give it a keep tag in Radarr/Sonarr, or press Stage: Keep this copy on its row", h)          # 1.2.7 (H4-2)
        self.assertIn("3 more are not in this press", h)
        self.assertIn("Unmonitor the ticked…", h)                  # the undo
        self.assertIn("What can't be undone:", h)
        self.assertIn("Harbor &lt;Lights&gt;", h)
        self.assertIn("Monitor season 1", h)
        self.assertNotIn("<script", h)                             # a confirm loads no page script
        self.assertEqual(re.findall(r"name=cmd value='([^']+)'", h), ["monitor|radarr|4||||", "monitor|sonarr|7|1|||"])
        # the other kinds stay blue
        p2 = dict(p, kind="unmonitor", cmds=[(a, b, c, dict(d, do="unmonitor")) for a, b, c, d in cmds])
        self.assertIn("dlg-info", S.render_fix_bulk_confirm(p2, "/fix"))


if __name__ == "__main__":
    unittest.main()
