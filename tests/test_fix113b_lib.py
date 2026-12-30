"""1.1.3, the second live review, builder "lib" (LIB-1 to LIB-10): the title page, Upgrades, Upgrade search and Wanted
say what is true of the files there now. Offline; made-up titles."""
import datetime
import os
import sys
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY, ev  # noqa: E402
from test_ux104_p11 import ago, ep, movie, series  # noqa: E402

IMP, DEL = "downloadFolderImported", "movieFileDeleted"
REL = "Oak Tree (2020) (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]"
FILE = "/movies/Oak Tree (2020)/Oak Tree (2020) [Bluray-1080p][x265]-QxR.mkv"
NEW = "Oak Tree 2020 1080p BluRay x265-YAWNTiC"
LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def sized(e, n):
    e.setdefault("data", {})["size"] = str(n)
    return e


class ReplacedScore(unittest.TestCase):
    """LIB-1: the title page scores a replaced file by the release it came from"""

    def info(self, new=3360, origin=2870, size=5_000, extra=()):
        hist = [sized(ev(IMP, 10, NEW, new), 7_000), sized(ev(DEL, 10, FILE, 3860, "Upgrade"), 5_000),
                sized(ev(IMP, -60 * 24 * 40, REL, origin), size), *extra]
        cli = mock.MagicMock()
        cli.get = lambda p: ({"id": 1, "title": "Oak Tree", "year": 2020, "qualityProfileId": 4, "monitored": True}
                             if p == "/movie/1" else hist if p.startswith("/history/movie") else
                             [{"id": 9, "path": NEW + ".mkv", "customFormatScore": new,
                               "dateAdded": "2026-12-01T00:00:00Z"}] if p.startswith("/moviefile") else
                             [{"id": 4, "name": "1080p", "cutoffFormatScore": 5600, "upgradeAllowed": True}])
        return T.title_info(T.Model(config_path=CONFIG, overlay_path=OVERLAY), "radarr", cli, "radarr", 1)

    def ctx(self, res):
        d = next(h for h in res["history"] if h["event"] == IMP)
        row = {"area": "loops", "id": "loops:radarr:1", "library": "radarr", "what": "Oak Tree",
               "detail": "score went down", "fix": "Pick a release", "chain": {
                   "change": "down", "date": d["date"], "release": NEW, "score": d["score"], "old_score": 3860}}
        return {"fix": [row]}

    def test_a_real_upgrade_is_said_as_one_and_asks_nothing(self):
        res = self.info()
        w = S.title_event_words(res)
        self.assertIn("Upgraded", w)
        self.assertIn("(score 2,870 → 3,360)", w)
        self.assertFalse(S.title_state(res, self.ctx(res))["needs"])
        h = S.render_title(res, self.ctx(res), [], LIBS, {})
        self.assertNotIn("Needs you", h)
        self.assertIn("came from a release that scored 2,870", h)
        self.assertEqual(res["files"][0]["added"], "2026-12-01T00:00:00Z")

    def test_a_real_drop_stays_one(self):
        res = self.info(new=1895)
        self.assertIn("Replaced by a lower-scoring copy", S.title_event_words(res))
        self.assertIn("(score 2,870 → 1,895)", S.title_event_words(res))
        self.assertTrue(S.title_state(res, self.ctx(res))["needs"])

    def test_it_never_makes_a_drop_up_and_keeps_the_match_rules(self):
        self.assertIn("(score 3,860 → 3,360)", S.title_event_words(self.info(origin=4860)))
        self.assertIn("(score 3,860 → 3,360)", S.title_event_words(self.info(size=9_000)))
        other = ev(DEL, -60 * 24 * 39, "Oak Tree.mkv", None, "Manual")
        self.assertIn("(score 3,860 → 3,360)", S.title_event_words(self.info(extra=[other])))
        self.assertEqual(S.replaced_score(None, {"score": 3000, "from": {"score": 2000}}, 3500), 3000)


class StaleBySize(unittest.TestCase):
    """LIB-2: each area's rows are as old as its own check, and a file added since puts its row out of date"""

    def res(self, added):
        return series([dict(ep(1, score=900), file=81)], files_total=1, seasons=[
            {"season": 1, "monitored": True, "files": 1, "episodes": 1}], files=[
            {"id": 81, "name": "Elm.Row.S01E01.mkv", "season": 1, "added": added}])

    def ctx(self, **ats):
        return {"report_at": {"upgrades": ago(hours=1), "areas": ats}, "fix": [
            {"area": "size", "id": "size:sonarr:1", "library": "sonarr", "what": "Elm Row S01E01",
             "detail": "far smaller", "fix": "If it looks bad, Replace file"}]}

    def test_a_new_file_puts_the_size_row_out_of_date(self):
        ctx = self.ctx(size=ago(hours=39))
        # 1.1.3 (SUGG-7): a Suggestions row is "a suggestion below", never "Needs you"
        self.assertFalse(S.title_state(self.res(ago(hours=24)), ctx)["suggests"])
        self.assertEqual(len(S.title_fix_split(self.res(ago(hours=24)), ctx)[1]), 1)
        self.assertTrue(S.title_state(self.res(ago(hours=50)), ctx)["suggests"])
        h = S.render_title(self.res(ago(hours=50)), ctx, [], LIBS, {})
        self.assertIn("from a report 39 h old", h)

    def test_rows_of_two_areas_say_each_age(self):
        ctx = self.ctx(size=ago(hours=39))
        ctx["fix"].append({"area": "loops", "id": "loops:x", "what": "Elm Row S01E01", "detail": "d", "fix": "f"})
        h = S.render_title(self.res(ago(hours=50)), ctx, [], LIBS, {})
        self.assertIn("checked 39 h ago", h)
        self.assertIn("checked 1 h ago", h)

    def test_a_row_that_is_not_about_the_file_stays(self):
        res = movie(files=[{"id": 1, "score": 1, "added": ago(hours=1)}])
        ctx = {"report_at": {"areas": {"plex": ago(hours=9)}}, "fix": [{"area": "plex", "what": "Oak Tree", "id": "p"}]}
        self.assertTrue(S.title_state(res, ctx)["suggests"])


class Context(C.ServiceBase):
    """title_context: the reads behind LIB-2, LIB-3 and LIB-5"""
    state = property(lambda self: self.cfg["state_dir"])

    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={})

    def test_loop_rest_counts_as_skipped_and_other_rests_do_not(self):
        nxt = int(time.time()) + 40 * 86400
        wj(self.state, "sweep-meta.json", {
            "radarr:7:": {"next": nxt, "loop_rest": "2 downgrades or swaps", "lane": "x264"},
            "radarr:8:": {"next": nxt, "streak": 3}, "radarr:9:": {"next": 5, "loop_rest": "2 downgrades or swaps"}})
        got = [self.svc.title_context("radarr", n, "T")["search"] for n in (7, 8, 9)]
        self.assertEqual([len(x) for x in got], [1, 0, 0])
        self.assertTrue(got[0][0]["loop_rest"])

    def test_an_area_has_its_own_checks_time(self):
        rep = {"at": "2026-12-20T04:00:00", "instances": {}}
        wj(self.state, "group-audit.json", rep)
        with mock.patch.object(self.svc, "fix_items", lambda: [
                {"area": "size", "ignored": False, "id": "size:radarr:x", "library": "radarr", "what": "T"}]), \
                mock.patch.object(S, "fix_ref", lambda i: ("radarr", 7)):
            at = self.svc.title_context("radarr", 7, "T")["report_at"]
        self.assertEqual(S.title_fix_at(at)["size"], "2026-12-20T04:00:00")


class Rests(unittest.TestCase):
    """LIB-3: a loop rest is said at the top and in Why no upgrade?, and the search is never said to go on"""
    NEXT = int(time.time()) + 60 * 86400

    def rest(self, key):
        return {"search": [{"key": key, "list": "snoozed", "next": self.NEXT, "loop_rest": "2 downgrades or swaps"}]}

    def test_a_movie(self):
        ctx = self.rest("radarr:7:")
        st = S.title_state(movie(), ctx)
        self.assertEqual(st["key"], "held")
        self.assertIn(f"rests it until {S._date(self.NEXT)}, because it went back and forth", " ".join(st["words"]))
        self.assertNotIn("still looks", " ".join(st["words"]))
        self.assertNotIn("Nothing to do", S.title_verdict_html(movie(), ctx))
        h = S.render_title(movie(), ctx, [], LIBS, {})
        hero = h.split("<section class='hero", 1)[1].split("</section>", 1)[0]
        self.assertIn(f"resting until {S._date(self.NEXT)}: went back and forth", hero)
        self.assertIn("Stop skipping", hero)

    def test_a_series_whose_only_low_season_rests(self):
        res = series([ep(1, score=2500), ep(2, score=0, season=2)])
        w = " ".join(S.title_state(res, self.rest("sonarr:9:2"))["words"])
        self.assertIn("1 of 2 episodes are at their target; the upgrade search rests season 2 until", w)
        self.assertNotIn("works on", w)
        res["episodes"].append(ep(3, score=0, season=3))
        w = " ".join(S.title_state(res, self.rest("sonarr:9:2"))["words"])
        self.assertIn("It works on the other seasons.", w)

    def test_the_why_card(self):
        t = {"instance": "radarr", "app": "radarr", "id": 7, "title": "Oak", "monitored": True, "targets": [
            {"lane": "x264", "season": "", "last_search": ago(9), "snoozed": "sweep",
             "skip": "rested until Mar 16: it looped (2 downgrades or swaps); pick a release yourself if you care"}]}
        h = S.why_not_sentence(t)
        self.assertIn("The upgrade search rests it until Mar 16: it went back and forth", h)
        self.assertNotIn("Nothing to do", h)


class WhyCard(unittest.TestCase):
    def target(self, **kw):
        return dict({"lane": "x264", "season": "", "reason": "r", "skip": "searched in the last 30 days",
                     "last_search": ago(hours=0.2), "plan": {"at": ago(hours=12)[:16].replace("T", " "), "position": 1,
                                                             "eligible": 1027}}, **kw)

    def card(self, **kw):
        t = dict({"instance": "radarr", "app": "radarr", "id": 7, "title": "Oak", "year": 2020, "monitored": True,
                  "notes": [], "targets": [self.target()]}, **kw)
        return S.why_not_card(t, LIBS, {}, "/x")

    def test_a_title_just_searched_has_no_place_in_line(self):
        """LIB-4"""
        h = self.card()
        self.assertIn("12 min ago", h)
        self.assertNotIn("1st in line", h)
        self.assertIn("searched since the last plan", h)
        self.assertIn("Its next turn comes 30 days after that search", h)
        self.assertIn("1st in line", self.card(targets=[self.target(last_search=ago(40), skip="")]))

    def test_one_line_per_reason(self):
        """LIB-9"""
        rus = "the language lane won't search it: the file says so"
        h = self.card(notes=[f"season {n}: not monitored in Sonarr" for n in range(1, 19)]
                      + [f"season 24: {rus}"] * 7 + ["season 0 (specials): sweep.skip_specials is on"])
        self.assertIn("seasons 1–18: not monitored in Sonarr", h)
        self.assertEqual(h.count("not monitored in Sonarr"), 1)
        self.assertIn("season 24 (7 files): ", h)
        self.assertIn("specials are skipped", h)
        self.assertNotIn("a setting in the config file is on", h)


class ReadOnly(unittest.TestCase):
    """LIB-5: a Read only library's title never says the upgrade search works on it"""

    def test_words(self):
        for res in (movie(protected=True), movie(protected=True, files=[], files_total=0),
                    series([ep(1, score=2500), ep(2, score=0)], protected=True),
                    series([ep(1, has=False)], protected=True)):
            w = " ".join(S.title_state(res, {})["words"])
            self.assertIn("this tool does not search here", w)
            self.assertNotIn("the upgrade search", w)
        w = " ".join(S.title_state(movie(protected=True), {"sweep_protected": True})["words"])
        self.assertIn("looks here only for missing titles and ones under the quality cutoff", w)


class BestLost(unittest.TestCase):
    """LIB-6: a clearly better copy that was there in the last 30 days is said"""
    HIST = [{"date": ago(1), "event": IMP, "release": "Oak.Tree.1080p.x264-PRT", "score": 50},
            {"date": ago(1), "event": DEL, "release": "Oak.Tree.x264-TML.mkv", "score": 75, "reason": "Upgrade"},
            {"date": ago(7), "event": IMP, "release": "Oak.Tree.1080p.x264-TML", "score": -2915},
            {"date": ago(7), "event": DEL, "release": "Oak.Tree-QxR.mkv", "score": 3870, "reason": "Upgrade"},
            {"date": ago(90), "event": IMP, "release": "Oak.Tree.1080p.x265-QxR", "score": 3870}]

    def res(self, now=50, hist=None):
        return movie(files=[{"id": 1, "score": now}], history=hist or self.HIST)

    def test_the_title_page(self):
        h = S.title_verdict_html(self.res(), {})
        self.assertIn("A better copy was here until ", h)
        self.assertIn("x265 QxR, score 3,870. Now x264 PRT, score 50.", h)
        self.assertNotIn("Nothing to do", h)
        self.assertNotIn("A better copy", S.title_verdict_html(self.res(now=3860), {}))
        old = [dict(x, date=ago(45)) if x["score"] in (-2915, 3870) else x for x in self.HIST]
        self.assertNotIn("A better copy", S.title_verdict_html(self.res(hist=old), {}))

    def test_its_score_is_the_releases_when_the_name_scored_too_high(self):
        hist = [dict(x) for x in self.HIST]
        hist[3]["from"] = {"score": 2870, "release": REL}
        self.assertIn("score 2,870", S.title_verdict_html(self.res(hist=hist), {}))
        hist[3]["from"]["score"] = 200           # nothing clearly better was lost
        self.assertNotIn("A better copy", S.title_verdict_html(self.res(hist=hist), {}))

    def test_the_upgrades_row_says_it_and_comes_first(self):
        def c(d, rel, sc, old, osc, **kw):
            return dict({"date": ago(d), "release": rel, "score": sc, "old": old, "old_score": osc, "by": "arr",
                         "change": "down"}, **kw)
        lost = {"title": "Oak Tree", "item": 7, "key": 7, "flags": ["score went down"], "imports": 2, "chain": [
            c(7, "Oak.Tree.x264-TML", -2915, "Oak.Tree.x265-QxR.mkv", 3870),
            c(1, "Oak.Tree.x264-PRT", 50, "Oak.Tree.x264-TML.mkv", 75)]}
        plain = {"title": "Elm Row", "item": 8, "key": 8, "flags": ["score went down"], "imports": 1, "chain": [
            c(1, "Elm.x264-A", 0, "Elm.x265-B.mkv", 5000)]}
        pick = S.loop_chain_pick(lost)
        self.assertEqual((pick["lost"]["score"], pick["lost"]["now"]), (3870, 50))
        self.assertNotIn("lost", S.loop_chain_pick(plain))
        self.assertNotIn("lost", S.loop_chain_pick(dict(lost, now_score=3800)))
        h = S.render_upgrades({"at": ago(0), "days": 30, "instances": {"radarr": {
            "app": "radarr", "imports": 3, "flagged": [plain, lost], "moves": [], "rows": []}}}, libs=LIBS)
        self.assertIn("A better copy was here until", h)
        rows = h.split("class='uneeds'", 1)[1]
        self.assertLess(rows.index("Oak Tree"), rows.index("Elm Row"))


class FiledAsFine(unittest.TestCase):
    """LIB-7: the title page files what To fix files"""

    def test_it_asks_nothing_and_links_into_the_open_fold(self):
        row = {"area": "loops", "id": "loops:radarr:7", "library": "radarr", "what": "Oak Tree", "info": True,
               "detail": "score went down", "fix": "Pick a release", "filed": "Probably fine: it scores more now."}
        self.assertFalse(S.title_state(movie(), {"fix": [row]})["needs"])
        h = S.render_title(movie(), {"fix": [row]}, [], LIBS, {})
        self.assertNotIn("Needs you", h)
        self.assertNotIn("<h3>To fix", h)
        fold = h.split("<summary>Filed as fine (1)", 1)[1].split("</details>", 1)[0]
        self.assertIn("Probably fine: it scores more now.", fold)
        self.assertIn("#filed-loops", fold)
        self.assertIn("id='filed-loops'", S.filed_fold([row], LIBS, "loops"))
        # a row its season's group row counts on To fix still counts here
        grouped = dict(row, grouped="g")
        grouped.pop("filed")
        self.assertTrue(S.title_state(movie(), {"fix": [grouped]})["needs"])


class Drift(unittest.TestCase):
    """LIB-8: a file is judged by its own import, and the hold names the episode"""
    ADDED = "2026-11-14T10:00:00Z"
    prof = {"id": 1, "name": "1080p", "cutoffFormatScore": 5600, "formatItems": []}

    def file(self, fid, n, score, added=None, **kw):
        return dict({"id": fid, "seasonNumber": 1, "relativePath": f"Season 01/Show.S01E{n:02d}.720p.x265-KGX.mkv",
                     "customFormatScore": score, "customFormats": [], "dateAdded": added or self.ADDED, "size": 10 ** 9,
                     "releaseGroup": "KGX", "mediaInfo": {"videoCodec": "x265", "resolution": "1280x720"}}, **kw)

    def imp(self, hid, fid, score, sec=0, rel="Show.S01E06.720p.x265-KGX"):
        return {"id": hid, "eventType": IMP, "seriesId": 7, "date": f"2026-11-14T10:00:{sec:02d}Z", "sourceTitle": rel,
                "downloadId": f"dl{hid}", "data": {"fileId": str(fid), "customFormatScore": str(score)}}

    def index(self, *recs):
        return T.provenance_index(T.provenance_update({}, list(recs), "sonarr", time.time()))

    def hold(self, files, *recs):
        ctx = {"sw": {}, "prov": self.index(*recs), "compact_names": set()}
        return dict(T.hold_reasons({}, files, files, files, self.prof, "1080p", ctx, "sonarr", 7))

    def test_another_episodes_import_seconds_away_is_not_this_files(self):
        idx = self.index(self.imp(1, 55, 1800), self.imp(2, 66, 0, sec=30))
        self.assertEqual(T.file_provenance(idx, 7, self.file(66, 6, 0))[1], 0)
        self.assertEqual(self.hold([self.file(66, 6, 0), self.file(55, 5, 1800)], self.imp(1, 55, 1800),
                                   self.imp(2, 66, 0, sec=30)), {})

    def test_its_own_drop_is_still_held_and_names_the_episode(self):
        w = self.hold([self.file(66, 6, 0), self.file(55, 5, 1800)], self.imp(1, 66, 1800), self.imp(2, 55, 1800))
        self.assertIn("S01E06's file (Show.S01E06.720p.x265-KGX.mkv) scored 1,800 when it was grabbed and scores 0 "
                      "now: the scores moved, not the file", w["drift"])
        # an arr that gives no file id: matched by time, as before
        r = self.imp(1, 66, 1800)
        del r["data"]["fileId"]
        self.assertIn("drift", self.hold([self.file(66, 6, 0)], r))

    def test_a_file_unlike_its_release_name_is_said(self):
        w = self.hold([self.file(66, 6, 0)], self.imp(1, 66, 1800, rel="Show.S01E06.1080p.WEB.h264-ETX"))["drift"]
        self.assertIn("is 720p x265, but its release was named 1080p x264", w)
        self.assertNotIn("the scores moved", w)
        self.assertLessEqual(len(S.held_words(w)), 400)
        self.assertTrue(S.held_words(w).endswith("replaces it"))

    def test_an_old_cache_is_read_again_from_the_start(self):
        asked = []
        model = types.SimpleNamespace(protected=lambda n: False, inst=lambda n: {"mode": "tiered"}, c={},
                                      state_dir=os.environ.get("TMPDIR", "/tmp"))
        old = {"sonarr": {"app": "sonarr", "read_to": "2026-12-01T00:00:00Z", "imports": {"1": [7, 1.0, 1800, "Rss"]}}}
        with mock.patch.object(T, "load_provenance", lambda m: old), \
                mock.patch.object(T, "write_json_atomic", lambda *a, **k: None), \
                mock.patch.object(T, "history_since", lambda cli, since, kinds, **kw: asked.append(since) or []):
            T.read_provenance(model, {"sonarr": (None, "sonarr", "4")}, {})
            T.read_provenance(model, {"sonarr": (None, "sonarr", "4")}, {})
        self.assertTrue(asked[0].startswith("1970"))
        self.assertFalse(asked[1].startswith("1970"))

    def test_the_history_shows_the_score_from_the_time(self):
        h = S.title_history_row({"date": ago(1), "event": "grabbed", "release": "Show", "score": 0, "then": 1800}, "sonarr")
        self.assertIn("1,800", h)
        self.assertIn("today 0", h)


class SearchPage(unittest.TestCase):
    """LIB-9: Upgrade search's own lines"""

    def test_a_loop_rest_is_not_called_empty_searches(self):
        nxt = int(time.time()) + 86400
        h = S.render_search({"at": ago(0), "lanes": {}, "snoozed": [
            {"key": "radarr:7:", "next": nxt, "streak": 0, "loop_rest": "2 downgrades or swaps"},
            {"key": "radarr:8:", "next": nxt, "streak": 4}]}, libs=LIBS)
        self.assertIn(">it went back and forth</div></td>", h)
        self.assertNotIn("0 empty searches", h)
        self.assertIn("4 empty searches", h)

    def test_one_line_per_pausing_check(self):
        h = S.render_sweep_activity({"days": 30, "libraries": {}, "held": {
            "2026-12-01": ["25 downloads queued (limit 20)"], "2026-12-02": ["31 downloads queued (limit 20)", "mover"]}})
        self.assertEqual(h.count("Paused by"), 2)
        self.assertIn("Paused by the 25–31 downloads queued (limit 20) check on 2 days", h)


class Calendar(unittest.TestCase):
    """LIB-10: an episode on disk has no Search now"""

    def test_have_it(self):
        today = datetime.date.today()

        def row(n, d, has):
            return ("sonarr", "sonarr", {"item": 9, "title": "Elm Row", "season": 6, "episode": n, "ep_id": n,
                                         "monitored": True, "has_file": has, "date": f"{d.isoformat()}"})
        h = S._calendar_html([row(5, today, True), row(6, today, False)], "/wanted", LIBS)
        a, b = h.split("S06E05", 1)[1].split("S06E06", 1)
        self.assertIn("have it", a)
        self.assertNotIn("Search now", a)
        self.assertIn("Search now", b)
        soon = today + datetime.timedelta(days=1)
        h = S._calendar_html([row(5, soon, True), row(6, soon, False)], "/wanted", LIBS)
        self.assertEqual(h.count("have it"), 1)
        self.assertEqual(h.count("not out yet"), 1)


if __name__ == "__main__":
    unittest.main()
