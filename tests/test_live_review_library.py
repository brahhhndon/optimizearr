"""The 2026-12-21 live review, Library pages (findings library-1 … library-25): counts that add up, numbers that say
where they come from, tables that fit. Offline; made-up titles."""
import json, os, re, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from test_r2_e_fine import row  # noqa: E402


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


class BeforeNowAndTheChangeAddUp(unittest.TestCase):
    """library-5: the bold Before is the score the change is counted from"""

    def test_rescored_before_is_the_bold_number_and_the_arrs_score_is_the_note(self):
        it = row(old=1750, now=2450, old_now=1900)
        pick = S.loop_chain_pick(it)
        r = words(S.upgrade_need_row("radarr", {"app": "radarr"}, it, pick, it["flags"], "down", {"radarr": {}}, ""))
        self.assertIn("Before x265 QxR 1,900 (by this tool today) (Radarr/Sonarr scored it 1,750 at the time)", r)
        self.assertIn("+550", r)                     # 2,450 - 1,900: the bold numbers add up
        self.assertIn("lower by Radarr/Sonarr's score at the time", r)
        h = words(S.loop_pair_html(pick))
        self.assertIn("Before x265 QxR 1,900 by this tool today", h)
        it = row(old=2040, new=1910, now=1910, old_now=2050)
        r = words(S.upgrade_need_row("radarr", {"app": "radarr"}, it, S.loop_chain_pick(it), it["flags"], "down",
                                     {"radarr": {}}, ""))
        self.assertIn("2,050 (by this tool today)", r)
        self.assertIn("−140", r)

    def test_a_title_going_back_and_forth_shows_its_churn(self):
        it = row(old=2040, new=1910, now=1910, old_now=2050)
        it["flags"] = ["imported 3 times"]
        r = words(S.upgrade_need_row("sonarr", {"app": "sonarr"}, it, S.loop_chain_pick(it), it["flags"], "loop",
                                     {"sonarr": {}}, ""))
        self.assertIn("imported 3 times", r.split("Now", 1)[1])
        self.assertNotIn("−140", r)


class SearchCountsAgreeWithUpgrades(unittest.TestCase):
    """library-2: Upgrade search never says "no better copy found" while Upgrades traces imports to its searches"""
    UP = {"days": 30, "instances": {"sonarr": {"sweep": {"searches": 129, "upgrades": 112, "yield_days": 3}}}}

    def test_one_source_for_both_pages(self):
        imp = S.upgrade_search_imports(self.UP)
        self.assertEqual(imp, {"sonarr": {"upgrades": 112, "searches": 129, "yield_days": 3, "days": 33}})
        act = {"days": 30, "libraries": {"sonarr": {"searches": 402, "grabbed": 0, "remaining": 5}}, "imported": imp}
        h = words(S.render_sweep_activity(act))
        self.assertIn("better copies grabbed (search log)", h)
        self.assertIn("upgrades imported after a search (Upgrades)", h)
        self.assertIn("sonarr 402 0 0% 112 5", h)
        st = {"sweep": {"state": "running", "enabled": True}}
        s_ = words(S.search_summary_html(st, act))
        self.assertNotIn("no better copy found", s_)
        self.assertIn("112 upgrades imported within a few days of its searches (Upgrades' count)", s_)
        # with nothing traced either, the old words stay true
        act["imported"] = {}
        self.assertIn("no better copy found yet", S.search_summary_html(st, act))


def found(n_better, n_nothing, lane="x264", **more):
    """an upgrade report's stored counts (arrtool.search_results_by_library)"""
    return {"days": 90, "since": "2026-12-24T10:00:00Z", "kinds": {lane: dict(
        dict.fromkeys(T.RESULT_WORDS + ("x265",), 0), better=n_better, nothing=n_nothing, **more)}}


class WhatTheSearchesBrought(unittest.TestCase):
    """1.1.9: a rate only from 50 searches with a known result, "nothing grabbed" and never "nothing better exists" """

    def report(self, results):
        return {"at": "2026-12-24T10:00:00", "days": 30, "instances": {"radarr": {
            "app": "radarr", "imports": 3, "counts": {"up": 3}, "results": results,
            "sweep": {"searches": 60, "upgrades": 20, "yield_days": 3, "lanes": {"x264": {
                "searches": 60, "earned": 20, "worked": 20, "rate": 0.33, "suggest": "x"}}}}}}

    def test_upgrades(self):
        early = words(S.render_upgrades(self.report(found(1, 48, coming=2, unknown=1))))
        self.assertIn("Too early to say how often searches bring a better copy or a first one: 49 have a known result so "
                      "far. The rate shows from 50.", early)
        self.assertIn("48 nothing grabbed", early)
        self.assertIn("1 with no known result", early)
        self.assertIn("led to an import", early)                        # the older count stays until there is a rate
        full = words(S.render_upgrades(self.report(found(5, 45, coming=2, unknown=1))))
        self.assertIn("5 of 50 searches with a known result brought a better copy or a first one (10%).", full)
        self.assertIn("Not counted: 2 grabbed, not known yet if it came in, 1 with no known result", full)
        self.assertNotIn("led to an import", full)                      # one table, one rate
        self.assertNotIn("(33%)", early.split("upgrades imported")[1][:9] + full)      # no rate beside "too early"
        for h in (early, full):
            self.assertNotIn("better exists", h)
        self.assertNotIn("What the searches brought", S.render_upgrades(self.report(None)))    # a report before 1.1.9

    def test_a_kind_shows_its_own_share_only_from_50(self):
        r = found(5, 45)
        r["kinds"]["missing"] = dict(r["kinds"]["x264"], better=2, nothing=2)
        h = words(S.found_html({"results": r}))
        self.assertIn("7 of 54", h)
        self.assertIn("5 (10%)", h)
        self.assertNotIn("(50%)", h)

    def test_upgrade_search(self):
        st = {"sweep": {"state": "running", "enabled": True}}
        act = {"days": 30, "libraries": {"radarr": {"searches": 60, "grabbed": None}}, "imported": {}}
        for a, b, want in ((2, 3, "5 have a known result so far"), (1, 0, "1 has a known result so far"),
                           (0, 0, "none has a known result yet"), (5, 45, "5 of 50 searches with a known result brought")):
            act["found"] = S.found_total(self.report(found(a, b)))
            self.assertIn(want, words(S.search_summary_html(st, act)))
        act["found"] = S.found_total(self.report(None))
        self.assertNotIn("Too early", S.search_summary_html(st, act))
        act["libraries"]["radarr"] = {"searches": 4, "grabbed": 1}               # its log's grabs: no rate from 4 either
        h = S.search_summary_html(st, act)
        self.assertNotIn("1 in", h)
        self.assertIn("1 of 4 searches grabbed a better copy so far", h)

    def test_the_report_beside_the_estimate_is_read_once(self):
        """1.1.9 (R3-4): Changes and the Ladder worked the whole report out again on every view"""
        with tempfile.TemporaryDirectory() as td:
            svc, path = types.SimpleNamespace(state_dir=td), os.path.join(td, S.REPORTS["upgrades"])
            self.assertEqual(S.Service.estimate_beside(svc), {})
            for n in (1, 22):
                with open(path, "w") as fh:
                    json.dump({"instances": {"radarr": {"x265_swaps": {"files": n}, "rows": []}}}, fh)
                with mock.patch.object(S.json, "load", side_effect=json.load) as load:
                    for _ in range(3):
                        self.assertEqual(S.Service.estimate_beside(svc)["radarr"]["x265_swaps"], {"files": n})
                self.assertEqual(load.call_count, 1)

    def test_the_estimate(self):
        lanes = {"x264": {"files": 40, "size_gb": 400.0, "est_saved_gb": 148.0}}
        sim = {"instances": {"radarr": {"mix": [], "lanes": lanes}}}

        def beside(results, n, old, new):
            up = {"instances": {"radarr": {"results": results, "x265_swaps": {
                "days": 30, "files": n, "old_bytes": old, "new_bytes": new}}}}
            return words(S.render_simulate(sim, beside=S.estimate_beside(up)))
        h = beside(found(2, 3), 19, 190e9, 100e9)
        self.assertIn("Too early to say how often searches here bring a better copy: 5 have a known result", h)
        self.assertIn("Too early to check the sizes: x265 replaced 19 x264 files in the last 30 days, and it takes 20.", h)
        self.assertNotIn("190 GB", h)                                   # no size under 20 pairs
        h = beside(found(5, 45), 20, 200e9, 210e9)
        self.assertIn("5 of 50 searches here with a known result brought a better copy (10%)", h)
        self.assertIn("x265 replaced 20 x264 files in the last 30 days: 200 GB before, 210 GB after (5% larger). The "
                      "estimate below goes by 37% smaller.", h)
        up = {"instances": {"radarr": {"x265_swaps": {"days": 30, "files": 20, "old_bytes": 200e9, "new_bytes": 100e9}}}}
        few = {"instances": {"radarr": {"x265_swaps": {"days": 30, "files": 19, "old_bytes": 200e9, "new_bytes": 100e9}}}}
        for u, first in ((up, True), (few, False)):            # 1.3.0 (M5-4): real swaps lead once there are 20
            h = S.render_simulate(sim, beside=S.estimate_beside(u))
            self.assertEqual(h.index("What really happened here") < h.index("Would upgrade"), first)
            self.assertEqual(h.count("What really happened here"), 1)
        part = {"instances": {"radarr": {"mix": [], "lanes": {"x264": dict(lanes["x264"], est_files=30, est_size_gb=296.0)}}}}
        h = words(S.render_simulate(part, beside=S.estimate_beside(up)))
        self.assertIn("about 148 GB smaller for 30 of them", h)
        self.assertIn("The estimate below goes by 50% smaller.", h)
        up = {"instances": {"radarr": {"x265_swaps": {"days": 30, "files": 21, "unsized": 39, "old_bytes": 200e9, "new_bytes": 100e9}}}}
        self.assertIn("x265 replaced 60 x264 files in the last 30 days. Both sizes are known for 21 of them: 200 GB before",
                      words(S.render_simulate(sim, beside=S.estimate_beside(up))))
        up["instances"]["radarr"]["x265_swaps"]["files"] = 5
        self.assertIn("44 x264 files in the last 30 days (5 with both sizes known, 39 without), and it takes 20 with both sizes.",
                      words(S.render_simulate(sim, beside=S.estimate_beside(up))))
        # a first copy of a missing title is no upgrade: those searches aren't counted beside the estimate
        self.assertIn("none has a known result yet", beside(found(5, 45, "missing"), 0, 0, 0))
        self.assertNotIn("really happened", S.render_simulate(sim))

    def test_why_not_never_says_more_than_is_known(self):
        x = {"lane": "x264", "season": "", "last_search": "2026-12-20T10:00:00"}
        say = lambda k: words(S.why_not_sentence({"title": "A", "instance": "radarr", "targets": [dict(x, streak=k)]}))   # noqa: E731
        self.assertNotIn("better", say(0).split("last searched")[1][:60])
        self.assertIn("Nothing better came in from the last search with a known result.", say(1))
        self.assertIn("Nothing better came in from the last 3 searches with a known result.", say(3))


class ImportsPerSearchIsARatio(unittest.TestCase):
    """library-7: a season search imports many episodes: never "550.0%" """

    def test_ratio_words(self):
        self.assertEqual(S.per_search_words(112, 129), "87%")
        self.assertEqual(S.per_search_words(11, 2), "5.5 per search")
        self.assertEqual(S.per_search_words(8, 1), "8 per search")
        rep = {"days": 30, "instances": {"sonarr": {"app": "sonarr", "imports": 20, "counts": {"up": 19}, "sweep": {
            "searches": 3, "upgrades": 19, "yield_days": 3, "lanes": {
                "cf_score": {"searches": 2, "earned": 11, "worked": 1, "rate": 0.5},
                "missing": {"searches": 1, "earned": 8, "worked": 1, "rate": 1.0}}}}}}
        h = S.render_upgrades(rep)
        self.assertNotIn("550.0%", h)
        self.assertNotIn("800.0%", h)
        self.assertIn("led to an import", h)                     # 1.1.4: the searches that worked, never over 100%
        self.assertIn("1 (50%)", h)
        self.assertIn("<div class=v>11</div>", h)
        self.assertIn("One season search can import a whole season", h)
        self.assertIn("(6.3 per search)", h)


class WantedAddsUp(unittest.TestCase):
    """library-9, library-10, library-11: rows that say what they hold, one name for below cutoff"""

    def test_episode_gaps_and_years(self):
        rows = [{"season": 3, "episode": 1, "date": "2025-07-30"}, {"season": 3, "episode": 6, "date": "2026-06-24"}]
        self.assertEqual(S._wanted_ep_span(rows), " · S03E01, E06")
        many = [{"season": 1, "episode": e} for e in (1, 2, 4, 7, 9)]
        self.assertEqual(S._wanted_ep_span(many), " · S01E01–E09, with gaps")
        self.assertEqual(S._wanted_ep_span([{"season": 1, "episode": e} for e in (1, 2, 3)]), " · S01E01–E03")
        self.assertEqual(re.sub(r"<[^>]+>", "", S._wanted_day_span(rows)), "Jul 30 2025–Jun 24 2026")

    def test_headline_one_name_and_its_source(self):
        h = S.wanted_lead(400, 908, 12, split=(813, 95))
        t = words(h)
        self.assertIn("400 missing and 908 below cutoff across 12 libraries, as Radarr and Sonarr say.", t)
        # 1.3.0 (F5-8): two lines stay, the rest is folded
        self.assertEqual(h.split("<details")[0].count("<span class=ln>"), 2)
        self.assertIn("<details class=hmore><summary>What is counted here</summary>", h)
        self.assertIn("Below cutoff: 813 in scored libraries (Trends counts these", t)
        self.assertNotIn(") (", t)
        self.assertEqual(S.RELEASE_KIND_WORDS["in cinemas"], "In cinemas")
        self.assertEqual(S.WANTED_ALL_TABS["cutoff"], "Below cutoff")


class UpgradesCountsExplainThemselves(unittest.TestCase):
    """library-6: the funnel from "scored lower" to "to do", and the net saved figure named as net"""

    def test_funnel_line(self):
        h = words(S.upgrade_funnel_html(41, 17, 5, {"todo": 2, "filed": 15}))
        self.assertEqual(h, "17 files in the report (12 scored lower or went back and forth, 5 replaced a legacy label): 2 to do, "
                            "15 filed as fine. The libraries count 41 scored lower in all.")
        self.assertEqual(words(S.upgrade_funnel_html(18, 18, 0, {"todo": 17, "resolved": 1}, split={"worse": 17, "rest": 1})),
                         "18 titles scored lower or went back and forth: 17 to do, 1 resolved since the scan.")      # one sum, once (1.3.0, U6-6)
        self.assertEqual(S.upgrade_funnel_html(41, 17, 5, None, searching=True), "")
        # one number all the way through explains nothing
        self.assertEqual(S.upgrade_funnel_html(1, 1, 0, {"todo": 1}, split={"worse": 1}), "")
        self.assertIn("1 to do", words(S.upgrade_funnel_html(2, 1, 0, {"todo": 1}, split={"worse": 1})))

    def test_net_saved(self):
        gb = 10 ** 9
        rep = {"days": 30, "at": "2026-12-21T08:00:00", "instances": {"sonarr": {
            "imports": 1300, "counts": {"up": 1231, "down": 41}, "space": {"30": {
                "sized": 1272, "saved": int(604.5 * gb), "up": {"sized": 1231, "saved": int(612.4 * gb)},
                "other": {"sized": 41, "saved": -int(7.9 * gb)}}}}}}
        h = words(S.upgrades_summary_html(rep, rep["instances"], 0))
        self.assertIn("Replacements saved 604.5 GB net: 612.4 GB by upgrades, minus 7.9 GB grown by other "
                      "replacements.", h)


    def test_the_rest_is_folded(self):
        """1.3.0 (F5-8): the headline, the space saved, what to do and the date; the disks' own numbers are folded"""
        rep = {"days": 30, "at": "2026-12-21T08:00:00", "instances": {"sonarr": {
            "imports": 5, "counts": {"up": 5}, "space": {"30": {"sized": 5, "saved": 10 ** 9}}}}}
        with unittest.mock.patch.object(S, "space_beside_words", lambda sb, days=None: ["The Recycle Bin holds 3 GB."]):
            h = S.upgrades_summary_html(rep, rep["instances"], 0, beside={"x": 1})
        top, fold = h.split("<details class=hmore>", 1)
        self.assertEqual(top.count("<span class=ln>") + top.count("<span class='ln mut'>"), 4)
        self.assertNotIn("Recycle Bin", top)
        self.assertIn("The Recycle Bin holds 3 GB.", fold)


class OneLibraryNotice(unittest.TestCase):
    """library-13, library-14: one notice for a library filter; chips in a row"""

    def test_same_words_everywhere(self):
        a = S.remembered_lib_html("/upgrades", "sonarr")
        b = S.remembered_lib_html("/mismatches", "sonarr")
        self.assertEqual(a.replace("/upgrades", "/mismatches"), b)
        self.assertIn("(your last pick)", b)
        self.assertNotIn("your last pick", S.lib_filter_note("/mismatches", "sonarr"))
        css = S.CSS
        self.assertIn("ul.sc-chips{display:flex;flex-wrap:wrap", css)
        self.assertIn("p.remlib{max-width:none}", css)


class TrendsChartAndTiles(unittest.TestCase):
    """library-20, library-21"""

    def test_chart_opens_on_the_series_that_moves_and_lines_differ(self):
        with open(os.path.join(os.path.dirname(HERE), "ui", "js", "lib", "power-trends.mjs")) as fh:
            js = fh.read()
        self.assertIn('if (kind === "misscored" && !latest("misscored") && kinds.includes("cutoff")', js)
        css = S.CSS
        self.assertIn(".tcl.d1.c1{stroke:var(--tlq)}", css)
        self.assertIn(".wtop .wtiles:has(>div:nth-child(4):last-child){grid-template-columns:repeat(2,minmax(0,1fr))}",
                      css)


class ExplainHeadlineAndWayBack(unittest.TestCase):
    """library-15, library-16"""

    def test_expected_score_leads_when_the_arr_says_0(self):
        r = {"instance": "radarr", "live": {"score": 0, "formats": ["x265 QxR"]},
             "expected": {"score": 3700, "tier": "x265 QxR", "formats": ["x265 QxR"], "scores": {"x265 QxR": 3700}},
             "unscored": True}
        h = S.explain_verdict(r)
        self.assertIn("Expected score", h)
        self.assertTrue(words(h).startswith("Expected score +3,700 · x265 QxR"), h)
        self.assertIn("says 0: the title isn't in this library", h)

    def test_back_to_the_library_page(self):
        b = S.explain_back("http://h:1/upgrades?lib=sonarr", "h:1")
        self.assertEqual(b, ("/upgrades?lib=sonarr", "Upgrades"))
        self.assertIn("← Back to Upgrades", S.explain_back_html(b))
        self.assertIsNone(S.explain_back("http://evil/upgrades", "h:1"))
        self.assertIsNone(S.explain_back("http://h:1/settings", "h:1"))
        self.assertEqual(S.explain_back_html(None), "")

    def test_back_holds_with_no_referer(self):
        """recheck: a new tab, a copied link or a reload sends no Library Referer: &from= (a fixed key) still says
        where it came from; an unknown key, or an address in it, is no way back"""
        self.assertEqual(S.explain_back(None, "h:1", "upgrades"), ("/upgrades", "Upgrades"))
        self.assertEqual(S.explain_back("http://h:1/explain", "h:1", "mismatches"), ("/mismatches", "Mis-scored files"))
        self.assertEqual(S.explain_back("http://h:1/upgrades?lib=sonarr", "h:1", "mismatches"),
                         ("/upgrades?lib=sonarr", "Upgrades"))
        self.assertIsNone(S.explain_back(None, "h:1", "/settings"))
        self.assertIsNone(S.explain_back(None, "h:1", "http://evil/"))
        body = "<a href='/explain?title=A.B&amp;instance=radarr'>x</a><a href='/explain'>y</a>"
        self.assertEqual(S.explain_links_from(body, "upgrades"),
                         "<a href='/explain?from=upgrades&amp;title=A.B&amp;instance=radarr'>x</a>"
                         "<a href='/explain?from=upgrades'>y</a>")
        self.assertEqual(S.explain_links_from(body, "nope"), body)
        h = S.render_explain(None, "", None, ["radarr"], back=("/upgrades", "Upgrades"))
        self.assertIn("← Back to Upgrades", h)
        self.assertEqual(h.count("<input type=hidden name=from value='upgrades'>"), 2)
        self.assertNotIn("name=from", S.render_explain(None, "", None, ["radarr"]))


class TitlePagePlainAndFits(unittest.TestCase):
    """library-17, library-18"""

    def movie(self, **kw):
        r = {"instance": "radarr", "id": 7, "app": "radarr", "title": "Oak Tree", "year": 2020,
             "cutoff": "Bluray-1080p", "cutoff_score": 3700, "upgrades": True, "monitored": True,
             "files": [{"id": 1, "name": "Oak.Tree.2020.1080p.x265-LEGACY265.mkv", "score": 5600,
                        "group": "LEGACY265", "audio": "EAC3 5.1", "audio_langs": ["English"], "subs": ["English"]}],
             "files_total": 1, "status": "released", "history": []}
        r.update(kw)
        return r

    def test_unmonitored_says_it_plainly_and_searches_come_after_monitor(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        res = self.movie(monitored=False)
        st = S.title_state(res)
        self.assertEqual(st["label"], "Not monitored: not searched")
        self.assertNotEqual(S.TITLE_STATES["held"], "Held")
        h = S.render_title(res, {})
        tb = h[h.index("aria-label='Monitor…'"):]
        self.assertIn("aria-label='Search now'", tb)
        self.assertIn("<form class='inline tba tbquiet'", tb[:tb.index("aria-label='Search now'")])
        # recheck: the quiet rule is as specific as the toolbar's boxed button rule, so it really is quieter
        css = S.load_css()
        self.assertIn(".toolbar .tb form.tba.tbquiet>button{color:var(--mut);background:transparent;"
                      "border-color:transparent}", css)
        self.assertLess(css.index(".toolbar .tb form.tba>button{color:var(--hi);border:1px solid var(--btnb)"),
                        css.index(".toolbar .tb form.tba.tbquiet>button{"))
        # the verdict says "Score 5,600 (target 3,700)": the goal line doesn't repeat the score target
        self.assertNotIn("until score 3,700", h[h.index("class=pills"):h.index("Files")])

    def test_a_missing_title_wants_its_quality(self):
        res = self.movie(files=[], files_total=0)
        self.assertTrue(S.title_goal_words(res).startswith("wants Bluray-1080p · until score 3,700"))

    def test_files_table_folds_audio_and_keeps_group_apart(self):
        h = S.title_files_table(self.movie(), self.movie()["files"], "/title?lib=radarr&id=7", {"radarr": {}})
        self.assertIn("<td class=tgrp>", h)
        self.assertIn("Audio: EAC3 5.1 English · Subtitles: English", words(h))
        css = S.load_css()
        self.assertIn("table.tfiles td.tgrp{white-space:normal;overflow-wrap:anywhere;min-width:0}",
                      css)
        self.assertIn("table.tfiles :is(th,td).tfa{display:none}", css)

    def test_a_legacy_pill_wraps_under_its_group(self):
        """recheck: the legacy import pill was nowrap and ran under the Score pill at 1024"""
        f = dict(self.movie()["files"][0], group="LEGACY265")
        h = S.title_files_table(self.movie(), [f], "/title?lib=radarr&id=7", {"radarr": {}})
        self.assertIn("<td class=tgrp>LEGACY265 <a class='pill p-mut lgtag'", h)
        css = S.load_css()
        self.assertIn("table.tfiles td.tgrp .lgtag{display:inline-block;margin-top:3px;white-space:nowrap;"
                      "overflow-wrap:normal}", css)
        # between a phone and 1100 px the group column has room for the pill (7.5em at least)
        self.assertIn("minmax(0,.9fr) minmax(7.5em,1.3fr) minmax(0,.9fr)}}", css)


class SearchPageSaysWhatItCounts(unittest.TestCase):
    """library-22"""

    def test_read_only_libraries_are_named_under_searched_first(self):
        cfg = {"instances": {"radarr": {"app": "radarr"}, "radarr-4k": {"app": "radarr", "mode": "protect"},
                             "sonarr": {"app": "sonarr"}}}
        h = S.search_first_html(cfg)
        self.assertIn("Read only libraries aren't searched by the upgrade search, so they aren't listed: radarr-4k.",
                      h)
        self.assertNotIn("Read only libraries", S.search_first_html({"instances": {"radarr": {"app": "radarr"}}}))

    def test_the_kinds_fold_never_calls_past_searches_the_plan(self):
        # 1.1.3 (C-03): it said "today's plan … 0 titles queued" for the searches already made
        h = S.render_search({"at": "2026-12-20T10:00:00", "lanes": {"x264": {"per_day": 5, "today": 3}}})
        self.assertIn("3 titles searched in the 24 h before the search report", h)
        self.assertNotIn("titles queued", h)


class SpaceHogsFitAt1024(unittest.TestCase):
    """library-4 (re-check)"""

    def test_quality_detail_wraps_between_its_parts(self):
        css = S.load_css()
        i = css.index("@media (min-width:47.5625em) and (max-width:75em){table.hogs td.lib{white-space:normal")
        self.assertIn("table.hogs td.q div.mut{white-space:normal}}", css[i:i + 500])


if __name__ == "__main__":
    unittest.main()
