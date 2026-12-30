"""The daily pages say one thing: Apps' counts agree, a hint names a button the row has, Indexers says what its
button sets, a title's verdict follows the upgrade search's state, /upgrades fits a phone, and a few words that
described a button or a plural that wasn't there. Offline; made-up names only.
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
from _bigdemo import text  # noqa: E402
from tools import layout_check  # noqa: E402


def fleet_rep(**kw):
    rep = {"at": "2026-12-10T03:00:00", "instances": {}, "unreachable": ["radarr-4k", "sonarr-4k", "sonarr-anime"],
           "connect_errors": {"radarr-4k": "connection refused", "sonarr-4k": "HTTP 401 Unauthorized",
                              "sonarr-anime": "GET /api/v3/system/status: HTTP 500 Internal Server Error"},
           "prowlarr": {"health": [], "findings": [], "indexer_health": {"days": 7, "rows": [
               {"name": "OrbitIdx", "id": 7, "enable": True, "priority": 20, "flags": ["SLOW"], "queries": 40}]}}}
    rep.update(kw)
    return rep


class AppsCounts(unittest.TestCase):
    def test_every_surface_counts_the_table_rows(self):
        rep = fleet_rep()
        probs, bad, ix = S.apps_look(rep, {})
        # 1.0.6 M28: the 3 libraries; the flagged indexer is said apart (Indexers' own badge, an amber link)
        self.assertEqual(S.look_count(probs, rep["unreachable"]), 3)
        self.assertEqual(ix, 1)
        h = S.render_fleet(rep)
        self.assertIn("3 things to look at", h)
        self.assertIn("<a class='warn nw' href='/indexers#health'>1 indexer to look at</a>", h)
        self.assertEqual(len(re.findall(r"<tr><td><a href='[^']+'>[^<]+</a></td><td class=", h)), 3)
        st = {"fleet": S.fleet_summary(rep), "apps_look": (probs, bad, ix), "jobs": {}, "strip": {}}
        # 1.1.2 (R04-10): the tile's number is Apps' own (3), the flagged indexer stays on its line
        self.assertIn("<b>3 to look at</b>", S.status_tiles(st))
        self.assertIn("1 indexer to look at", S.status_tiles(st))

    def test_an_answered_error_is_not_called_unreachable(self):
        h = S.fleet_summary_table(S.apps_look(fleet_rep(), {})[0], fleet_rep())
        self.assertIn("<td class=bad>answered with an error</td>", h)       # 401 and 500 answered
        self.assertIn("<td class=bad>not answering</td>", h)               # connection refused did not

    def test_system_badge_is_the_sum_of_the_badges_under_it(self):
        # owner, 2026-12-19: the red number adds up the red badges only; the amber one is named after "Also:"
        nav = S.nav_html("/", 0, {"/apps": (3, "bad"), "/indexers": (1, "warn"), "/system/tasks": (5, "bad")})
        self.assertIn("title='8 in System to look at: 3 things to look at on Apps. 5 jobs failing. Also: 1 indexer to "
                      "look at'", nav)
        self.assertIn("System <span class='n bad' title='8 in", nav)
        amber = S.nav_html("/", 0, {"/apps": (2, "warn"), "/indexers": (1, "warn")})
        self.assertIn("System <span class='n warn' title='3 in System to look at: ", amber)
        self.assertIn("title='1 indexer to look at'", nav)  # 1.0.6 M28: Indexers' own amber badge
        self.assertIn("title='3 things to look at on Apps'", nav)


class FixHints(C.ServiceBase):
    def test_hint_names_the_button_the_row_has(self):
        svc = self.service(jobs={})
        svc.problems["verify failed"] = {"since": "2026-12-01T00:00:00", "msg": "two formats differ"}
        svc.problems["fleet problems"] = {"since": "2026-12-01T00:00:00", "msg": "FLEET: 1 danger"}
        by = {i["id"]: i for i in svc.fix_items() if i["area"] == "problem"}
        for k, word in (("verify failed", "press Check config again"), ("fleet problems", "press Check apps again")):
            it = next(i for i in by.values() if k in i["id"])
            self.assertIn(word, it["fix"])
            self.assertNotIn("press Run again", it["fix"])

    def test_a_row_whose_button_is_not_a_log_says_which_button(self):
        svc = self.service(jobs={})
        svc.problems["queue clean safety stop"] = {"since": "2026-12-01T00:00:00", "msg": "SAFETY STOP: radarr: 14"}
        it = next(i for i in svc.fix_items() if i["area"] == "problem")
        self.assertNotIn("Open its log", it["fix"])
        self.assertIn(f"Press {it['go']} on the row", it["fix"])

    def test_disk_words_say_which_disk(self):
        ew = S.error_words("OSError: [Errno 28] No space left on device: '/config/state/x.json'", None)
        self.assertNotIn("space on it", ew.fix_text if hasattr(ew, "fix_text") else "")
        self.assertIn("Free some space on that disk", str(ew.fix_text))


class IndexersWords(unittest.TestCase):
    ROWS = [{"name": "OrbitIdx", "id": 7, "enable": True, "priority": 20, "flags": ["SLOW"], "queries": 40}]
    SC = {"at": "2026-12-10 03:00", "days": 30, "grabs": 30, "indexers": [
        {"indexer": "OrbitIdx", "grabs": 30, "success": 61, "priority": 20, "suggest": 30}]}

    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth

    def test_lead_is_one_plain_line_with_the_suggestion(self):
        fl = {"prowlarr": {"indexer_health": {"rows": self.ROWS}}}
        h = S.indexers_lead(self.SC, fl)
        self.assertIn("Suggested: priority 20 → 30.", h)
        # the lead is one plain line; what the row's button sets is on its confirm and under the scorecard
        self.assertNotIn("<p class=pans>", h)
        self.assertIn("<p class=ixlead>", h)

    def test_footnote_follows_the_button_the_page_shows(self):
        fl = {"prowlarr": {"indexer_health": {"rows": self.ROWS}}}
        h = S.render_scorecard(self.SC, fleet=fl)
        self.assertNotIn("Nothing changes until you set them yourself", h)
        self.assertIn("Its button sets 50, the lowest", h)
        self.assertIn("Nothing changes until you set them yourself", S.render_scorecard(self.SC, fleet=None))


class TitleVerdict(unittest.TestCase):
    RES = {"app": "radarr", "cutoff_score": 5600, "files": [{"score": 5200}], "upgrades": True}

    def test_a_title_whose_searches_found_nothing_says_so(self):
        """1.2.7: the report's give_up list is advice; the search goes on after its rest"""
        row = {"lane": "x264", "season": "", "skip": "", "streak": 6, "next": None}
        h = S.title_verdict_html(dict(self.RES, search={"rows": [row], "left": []}),
                                 {"search": [{"list": "give_up", "key": "radarr:1"}]})
        self.assertIn("still looks for a better release", h)
        self.assertIn("last 6 searches for it found nothing", h)
        self.assertNotIn("stopped trying", h)

    def test_a_skipped_title_says_so(self):
        h = S.title_verdict_html(self.RES, {"search": [{"list": "snoozed", "key": "radarr:1"}]})
        self.assertNotIn("still looks", h)
        self.assertIn("skipped in the upgrade search", h)

    def test_the_verdict_is_no_wall_of_text(self):
        """an upgrade, a held search and stuck downloads at once: still under tools/layout_check.py's wall"""
        now = S.datetime.datetime.now()
        hist = [{"event": "downloadFolderImported", "date": (now - S.datetime.timedelta(hours=h)).isoformat(),
                 "release": f"Made.Up.2020.1080p.BluRay.{c}-GRP", "score": sc}
                for h, c, sc in ((23, "x265", 1960), (300, "x264", 1895))]
        ctx = {"search_idle": S.search_idle_words({"enabled": True, "state": "error", "reason": "verify failed (x)"}),
               "queue": [{"category": "stalled"}] * 12}
        t = text(S.title_verdict_html(dict(self.RES, history=hist), ctx))
        for w in ("from x264 to x265 (score", "The upgrade search is held", "12 downloads stuck"):
            self.assertIn(w, t)
        self.assertLessEqual(len(t), layout_check.WALL_MAX_CHARS, t)

    def test_a_search_that_is_off_is_not_looking(self):
        """IMP-TITLE-4: off is a new setup's state, and the page said the search still looks"""
        for sw, word in (({"enabled": False, "state": "off"}, "is off"),
                         ({"enabled": True, "state": "stopped", "reason": "stopped from the status page"}, "is stopped"),
                         ({"enabled": True, "state": "error", "reason": "verify failed (VERIFY FAILED - 1)"}, "is held")):
            ctx = {"search_idle": S.search_idle_words(sw)}
            for res in (self.RES, dict(self.RES, files=[]), dict(self.RES, cutoff_score=9000, profile_top=7000),
                        {"app": "sonarr", "cutoff_score": 5600, "episodes": [
                            {"season": 1, "episode": 1, "has_file": True, "monitored": True, "score": 100}]},
                        {"app": "sonarr", "episodes": [{"season": 1, "episode": 1, "has_file": False, "monitored": True,
                                                        "air": "2020-01-01"}]}):
                with self.subTest(word=word, res=res):
                    h = S.title_verdict_html(res, ctx)
                    for wrong in ("still looks", "upgrade search look", "works on the rest", "keeps looking"):
                        self.assertNotIn(wrong, h)
            self.assertIn(f"The upgrade search {word}", S.title_verdict_html(self.RES, ctx))
            t = {"targets": [{"lane": "x264", "lane_per_day": 10, "last_search": "2026-12-20T10:00:00",
                              "plan": {"position": 25, "eligible": 90, "at": "2026-12-21T10:00:00"}}]}
            self.assertIn("so the next try is", S.why_not_sentence(t))
            h = S.why_not_sentence(t, idle=ctx["search_idle"])
            self.assertNotIn("next try", h)
            self.assertNotIn("25th", h)
            self.assertIn(f"The upgrade search {word}", h)
            h = S.why_not_sentence({"targets": [dict(t["targets"][0], skip="searched in the last 30 days")]},
                                   idle=ctx["search_idle"])
            self.assertNotIn("Its next turn", h)
        # a wait on a check that isn't set up never clears by itself
        why = "cannot check the mover (connection.mover_log is not set)"
        self.assertEqual(S.sweep_wait_unset(why), "mover")
        self.assertEqual(S.search_idle_words({"enabled": True, "state": "waiting", "reason": why}),
                         S.search_idle_words({"enabled": True, "state": "error", "reason": "verify failed (x)"}))
        # its ordinary waits are the search working
        for sw in ({"enabled": True, "state": "running"}, {"enabled": True, "state": "waiting", "reason": "mover running"},
                   {"enabled": True, "state": "stopped", "reason": "ended cleanly"}):
            self.assertEqual(S.search_idle_words(sw), "")

    def test_a_held_search_never_ends_in_nothing_to_do(self):
        """1.1.10: "The upgrade search is held, so it isn't looking. Nothing to do.", when only the owner can release it"""
        why = "cannot check the mover (connection.mover_log is not set)"
        for sw, stuck in (({"enabled": True, "state": "waiting", "reason": why}, True),
                          ({"enabled": True, "state": "error", "reason": "exit 3"}, True),
                          ({"enabled": False, "state": "off"}, False),
                          ({"enabled": True, "state": "stopped", "reason": "stopped from the status page"}, False)):
            t = S.title_verdict_html(self.RES, {"search_idle": S.search_idle_words(sw)})
            self.assertEqual("Nothing to do." in t, not stuck, (sw, t))
            self.assertEqual("on <a href='/search'>Upgrade search</a>" in t, stuck, sw)
            if stuck:               # with the sentences before it, it stays under the layout check's 220 characters
                self.assertLess(len(t.split("The upgrade search is")[1].split("<a ")[0]), 60)

    def test_at_the_best_rank_only_bonus_formats_are_left(self):
        """IMP-TITLE-4b: the search itself says there is nothing to upgrade to there"""
        res = dict(self.RES, files=[{"score": 5360, "codec": "x265"}], profile_best=5200, profile_top=6000)
        h = S.title_verdict_html(res, {})
        self.assertNotIn("still looks", h)
        self.assertIn("bonus formats", h)
        # an x264 file has a search of its own, and a file under the best rank is still looked for
        self.assertIn("still looks", S.title_verdict_html(dict(res, files=[{"score": 5360, "codec": "x264"}]), {}))
        self.assertIn("still looks", S.title_verdict_html(dict(res, files=[{"score": 5100, "codec": "x265"}]), {}))

    def test_nothing_stopped_keeps_the_old_sentence(self):
        self.assertIn("still looks for a better release", S.title_verdict_html(self.RES, {}))


class UpgradesPhone(unittest.TestCase):
    def test_summary_table_becomes_cards(self):
        h = S.cardify("<table class=usum><tr><th>library</th><th class=num>saved</th></tr>"
                      "<tr><td>radarr</td><td class=num>1 GB</td></tr></table>")
        self.assertIn("<table class='cards usum'>", h)
        self.assertIn("data-label='Saved'", h)


class SmallWords(unittest.TestCase):
    def test_remove_refusal_names_the_page_not_a_config_key(self):
        cfg = {"instances": {"radarr": {"app": "radarr", "url": "http://x"}, "sonarr": {"app": "sonarr", "url": "http://y"}},
               "leaving_soon": {"enabled": True, "libraries": {"radarr": {}}}}
        with self.assertRaises(ValueError) as cm:
            S.instance_remove_mutation({"instance": "radarr"}, cfg)
        msg = str(cm.exception)
        self.assertIn("Leaving Soon's libraries (Settings → Rules)", msg)
        self.assertNotIn("leaving_soon.libraries", msg)
        self.assertNotIn("edit the file", msg)

    def test_turn_on_while_staged_does_not_name_a_missing_button(self):
        old, oa = S.STAGED_FN, S.PAGE_AUTH_FN
        S.STAGED_FN, S.PAGE_AUTH_FN = (lambda: True), (lambda: "pw")
        try:
            h = S.turn_on_form("backup", "/backups")
        finally:
            S.STAGED_FN, S.PAGE_AUTH_FN = old, oa
        if h:
            self.assertNotIn("Use this button", h)          # 1.0.6 M25: "Only this button waits" is meant
            self.assertNotIn("Turn on and run now… waits", h)
            # A7: the button is shown grayed, with why beside it; it sends nothing (no form)
            self.assertIn("<button type=button disabled>Turn on and run now…</button>", h)
            self.assertIn("Only this button waits, until the staged changes on <a href='/changes'>Changes to apply</a> "
                          "are applied or discarded. Settings → Schedule works as usual.", h)    # M25 (1.0.6)
            self.assertNotIn("<form", h)

    def test_empty_state_with_staged_edits_says_where_once(self):
        o_info, o_staged, o_auth = S.JOB_INFO_FN, S.STAGED_FN, S.PAGE_AUTH_FN
        S.JOB_INFO_FN = lambda j: {"enabled": False}
        S.STAGED_FN, S.PAGE_AUTH_FN = (lambda: True), (lambda: "pw")
        try:
            h = S.empty_state("No integrity scan yet", "x", "integrity-scan", "/storage?view=integrity")
            S.STAGED_FN = lambda: False
            h2 = S.empty_state("No integrity scan yet", "x", "integrity-scan", "/storage?view=integrity")
        finally:
            S.JOB_INFO_FN, S.STAGED_FN, S.PAGE_AUTH_FN = o_info, o_staged, o_auth
        self.assertEqual(h.count("/settings?tab=schedule&amp;open=integrity-scan#job-integrity-scan"), 1)
        self.assertNotIn("has to wait", h)
        self.assertIn("is off. Turn it on under", h)
        self.assertNotIn("one-press button", h)
        self.assertIn("disabled>Turn on and run now…</button> <span class=mut>Only this button waits, until the "
                      "staged changes on <a href='/changes'>Changes to apply</a> are applied or discarded.", h)
        self.assertEqual(h2.count("/settings?tab=schedule&amp;open=integrity-scan#job-integrity-scan"), 1)
        self.assertIn("Turn on and run now…", h2)

    def test_plex_empty_card_and_jobs_fold(self):
        src = _testenv.service_source()
        self.assertIn("<section class=fold id=jobs><details><summary><h2>Jobs", src)
        self.assertNotIn("Nothing has run yet:", src)

    def test_title_page_keep_button_does_not_claim_it_already_staged(self):
        h = S.overlay_buttons({"radarr": ["Keep"]}, "radarr", 5, "Arrival", 2016, back="/title?lib=radarr&id=5")
        self.assertIn("Stage: Keep this copy", h)
        self.assertNotIn("added to Changes", h)

    def test_leaving_soon_keep_is_labeled_as_staging(self):
        x = {"key": "tmdb:7", "id": 7, "title": "Arrival", "year": 2016}
        h = S.ls_keep_btn("radarr", x, {"radarr": {}}, {"radarr": ["Keep"]})
        self.assertIn(">Stage: Keep this copy</button>", h)

    def test_estimate_words_never_say_nan_or_inf(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            self.assertEqual(S.est_saved_words(bad, 100.0), "unknown")
        self.assertEqual(S.est_saved_words(50.0, float("nan")), S.est_saved_words(50.0, None))
        self.assertIn("smaller", S.est_saved_words(5000.0, 9000.0))


class HogsPlural(unittest.TestCase):
    def test_several_libraries_have_no_efficient_profile(self):
        def hog(i, lib):
            return {"lib": lib, "app": "radarr", "item": i, "title": f"Quiet Orchard {i}", "year": 2020, "size": 9e9,
                    "hours": 2.0, "codec": "x264", "quality": "Bluray-1080p", "path": f"/m/{i}.mkv"}
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-b": {"app": "radarr", "mode": "tiered"}}
        d = {"files": {"at": "x", "files": [hog(1, "radarr"), hog(2, "radarr-b")]}, "libs": libs, "ov": {}}
        h = S._storage_hogs(d, {})
        # each library its own sentence (folded under one muted line), with its own Settings → Libraries row
        self.assertIn("<li><b>radarr</b>: Tick Efficient for radarr on Settings", h)
        self.assertIn("<a href='/settings?tab=libraries#lib-radarr-b'>Tick Efficient on Settings →</a>", h)
        self.assertNotIn("libraries has", h)


class JargonExplained(unittest.TestCase):
    def test_word_lists_and_the_apply_table(self):
        for pg in ("Changes", "Storage"):
            ids = [g for _w, g in S.PAGE_GLOSS[pg]]
            # Changes never says "ladder" (it names the tool's rank formats instead); Storage keeps the word
            self.assertEqual("ladder" in ids, pg == "Storage", pg)
            self.assertIn("min-score", ids, pg)
            for g in ids:
                self.assertIn(g, S.GLOSSARY_IDS, (pg, g))
        self.assertIn("keep-this-copy-and-efficient", [g for _w, g in S.PAGE_GLOSS["Storage"]])
        cells = S.apply_lib_cells({"changes": 3, "summary": {"updated": 3}}, {"lanes": {"cf_score": {"files": 142}}})
        self.assertIn("142 files below their profile's upgrade until score", cells[3])
        self.assertNotIn("upgrade-until", " ".join(str(c) for c in cells))
        self.assertNotIn("upgrade-until", S.SIM_LANE_WORDS["cf_score"])


class EstimateShapes(D.HttpBase):
    def test_estimate_of_another_shape_does_not_take_changes_down(self):
        self.start()
        for est in ({"instances": "x"}, {"instances": {"radarr": {"mix": 5, "lanes": 5}}}, {"notes": 3},
                    {"instances": {"radarr": "x"}, "notes": [1, None]}):
            key = self.svc._simulate_key()
            self.svc.simulate_cache = (key, est)
            code, body, _ = self.req("GET", "/changes")
            self.assertEqual(code, 200, est)
        out = S.clean_estimate({"instances": {"radarr": {"mix": 5, "lanes": {"x264": 1, "cf_score": {}}}}})
        self.assertEqual(out["instances"]["radarr"]["mix"], [])
        self.assertEqual(out["instances"]["radarr"]["lanes"], {"cf_score": {}})

    def test_keep_all_with_nothing_to_keep_stages_nothing(self):
        self.start()
        code, body, _ = self.req("POST", S.FMTKEEP_POST, self.origin,
                                 {"instance": "nowhere", "all": "1", "choice": "keep"})
        self.assertNotIn(b"Staged: 0 format", body)
        self.assertFalse([e for e in self.svc.pending_edits() if e.get("kind") == "fmtkeep"])


if __name__ == "__main__":
    unittest.main()
