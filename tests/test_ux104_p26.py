"""1.0.4 UX, package P26: Status, Setup and navigation.

- 5.1: while Setup has steps left, the hero's first line is "Next step: <step> →".
- 5.9: About this page leads with "Finish Setup first".
- 2.3: the Apps tile names the row that made it red and links to it; amber when only warnings are left; a read-only
  Lidarr ranks last.
- 2.8: the Problems header and rows share one color of their own; the Prowlarr reason is text, one Open Apps button.
- 3.F39: To decide sub-rows and "N more" are links.
- 2.14: counts never split from their words; on phones the Hide buttons are in a More menu.
- 5.20: the toolbar renames Check for edits and has no second To fix link.
- 3.11: the "search is on before naming" warning has Pause it and Start the naming fix; naming is allowed any time.
- 3.12: "Connect to every library" leads with Fix addresses, Check again second.
- 3.F41: done Setup steps keep their description and one link.
- 2.F9: no "Step" label on phones.
- 7.F29: the private-trackers hint names the real button.
- 3.21: the To fix Problems lead doesn't promise a fixing first button everywhere.
- 3.27: the header gear and the sidebar's Settings open the same tab."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def st(**kw):
    base = {"jobs": {}, "to_fix": {}, "pending_changes": 0, "problems": [], "fleet": None, "sweep": {}, "strip": {}}
    base.update(kw)
    return base


CL = [["page password", True, ""], ["config edited", True, ""], ["fleet job ran", True, ""],
      ["every library reachable", True, ""], ["first audit done", True, ""], ["VERIFY PASSED", True, ""],
      ["naming fixed", False, ""], ["x264 text required", False, ""], ["guards working", False, "the mover check"],
      ["private trackers", False, ""], ["sweep enabled", True, ""]]


class HeroNextStep(unittest.TestCase):
    def test_next_step_leads_the_hero_even_with_problems(self):
        h = S.needs_you_html(st(checklist=CL, to_fix={"misscored": 3, "queue": 1}))
        body = h.split("<div class=hmain>", 1)[1]
        self.assertTrue(body.startswith("<p class=nextstep>"), body[:80])
        self.assertIn("<b>Next step:</b> <a href='/naming'>Fix the file names →</a>", h)
        self.assertIn("4 steps left", h)
        later = [x if x[0] != "sweep enabled" else ["sweep enabled", False, ""] for x in CL]
        self.assertIn("left before the upgrade search turns on",
                      S.needs_you_html(st(checklist=later, to_fix={"queue": 1})))
        last = [[k, k != "sweep enabled", h_] for k, _ok, h_ in CL]
        self.assertIn("this one turns the upgrade search on", S.needs_you_html(st(checklist=last, to_fix={"queue": 1})))
        self.assertLess(h.index("nextstep"), h.index("class=verdict"))

    def test_nothing_to_say_when_setup_is_done_or_hidden(self):
        done = [[k, True, h] for k, _ok, h in CL]
        self.assertNotIn("nextstep", S.needs_you_html(st(checklist=done, to_fix={"queue": 1})))
        self.assertNotIn("nextstep", S.needs_you_html(st(checklist=CL, to_fix={"queue": 1}, setup_hidden=True)))

    def test_hidden_banner_keeps_the_next_step_in_the_verdicts(self):
        jobs = {"audit": {"enabled": True, "rc": 0, "last": "x"}}
        h = S.needs_you_html(st(checklist=CL, jobs=jobs, setup_hidden=True))
        self.assertNotIn("nextstep", h)
        self.assertNotIn("line above", h)
        self.assertIn("Next: <a href='/naming'>Fix the file names →</a>", h)
        nc = S.needs_you_html(st(checklist=CL, jobs={"audit": {"enabled": True}}, setup_hidden=True))
        if "Not checked yet" in nc:
            self.assertIn("Next: <a href=", nc)

    def test_the_setting_up_verdict_does_not_say_it_twice(self):
        h = S.needs_you_html(st(checklist=CL, jobs={"audit": {"enabled": True, "rc": 0, "last": "x"}}))
        self.assertEqual(h.count("Fix the file names"), 1)

    def test_big_demo_status_leads_with_the_next_step(self):
        s, page = get(DEMO.port, "/")
        self.assertEqual(s, 200)
        self.assertRegex(page, r"<div class=hmain>(?:<div class=nsrow>)?<p class=nextstep><b>Next step:</b> <a href='[^']+'>")

    def test_about_leads_with_finish_setup(self):
        about, how = S.PAGE_INTRO["Status"]
        self.assertTrue(how.startswith("Finish Setup first"))
        self.assertNotIn("owner's job", how)


def fl_rows(*rows, **kw):
    f = {"at": "2026-12-10T09:00:00", "rows": list(rows), "unreachable": [], "connect_errors": {}, "clients_down": [],
         "prowlarr": None, "cloudflare": None}
    f.update(kw)
    return f


def arow(name, app="radarr", **kw):
    r = {"instance": name, "app": app, "version": "5", "health_errors": [], "health_warnings": 0, "danger": 0,
         "warn": 0, "warn_msgs": [], "warn_checks": []}
    r.update(kw)
    return r


class AppsTile(unittest.TestCase):
    def tile(self, fl, probs, bad):
        return S.status_tiles({"fleet": fl, "apps_look": (probs, bad, 0), "jobs": {}, "strip": {}})

    def test_the_prowlarr_error_is_named_not_lidarrs_warning(self):
        fl = fl_rows(arow("music", "lidarr", health_warnings=1),
                     prowlarr={"health_errors": ["IndexerStatusCheck"], "warn": 0, "indexers": 0, "error": None})
        h = self.tile(fl, [("i-music", "music: 1 warning")], True).replace("\xa0", " ")  # no-break spaces in a tile line (review 3, A2) read as spaces
        tile = re.search(r"<a class='tile bad' href='([^']*)'.*?</a>", h, re.S)
        self.assertIsNotNone(tile, h)
        self.assertEqual(tile.group(1), "/apps#prowlarr")
        self.assertIn("Prowlarr: 1 problem", tile.group(0))
        self.assertNotIn("music: 1 warning", tile.group(0).split("title=")[0])

    def test_read_only_lidarr_ranks_after_a_library(self):
        fl = fl_rows(arow("music", "lidarr", health_errors=["X"]), arow("films", health_errors=["Y"]))
        probs = [("i-films", "films: 1 problem"), ("i-music", "music: 1 problem")]
        self.assertEqual(S.apps_worst(list(reversed(probs)), fl, True)[0], "i-films")
        self.assertEqual(S.apps_worst([probs[1]], fl, True)[0], "i-music")

    def test_only_warnings_is_amber(self):
        fl = fl_rows(arow("films", health_warnings=2))
        h = self.tile(fl, [("i-films", "films: 2 warnings")], False)
        self.assertIn("<a class='tile warn' href='/apps?open=films#i-films'", h)

    def test_summary_only_status_sees_prowlarr_errors(self):
        probs, bad, ix = S.summary_look(fl_rows(prowlarr={"health_errors": ["E"], "warn": 0, "indexers": 0,
                                                          "error": None}))
        self.assertTrue(bad)
        self.assertEqual(probs[0][0], "prowlarr")


class ProblemsAndDecide(unittest.TestCase):
    TF = {"misscored": 3, "queue": 1, "duplicates": 2}

    def lists(self, **kw):
        return S.needs_you_html(st(to_fix=dict(self.TF, **kw)))

    def test_problems_has_its_own_color_header_and_rows_match(self):
        # 1.1.2 (decision 6): Status shows no Problems tiles; status_lists still builds them in To fix's order
        h = self.lists()
        self.assertNotIn("<li class='th prob'>Problems", h)
        probs = S.status_lists(st(to_fix=dict(self.TF)))[1]
        self.assertRegex(probs[0], r"<li class='dec prob(?: w\d)*'><span class=tdw><span class=dhd><a href='/fix\?area=queue'>")
        self.assertIn("ol.todo>li.prob{border-left-color:var(--violet)}", S.CSS)
        self.assertIn("ol.todo>li.th.prob{color:var(--violet)}", S.CSS)

    def test_prowlarr_reason_is_text_with_one_open_apps_button(self):
        fleet = {"at": "x", "rows": [], "unreachable": [], "connect_errors": {}, "clients_down": [],
                 "prowlarr": {"health_errors": ["IndexerStatusCheck"], "warn": 0, "indexers": 0, "error": None},
                 "cloudflare": None}
        broken, *_ = S.status_lists(st(fleet=fleet))
        row = next(r for r in broken if "Prowlarr health" in r)
        self.assertEqual(row.count("<a "), 1)
        # 1.1.2 (batch G): Prowlarr's indexer health is Indexers' to show, so its one button goes there
        self.assertIn("<a class='btn small' href='/indexers#ix-health'>Indexers →</a>", row)

    def test_to_decide_sub_rows_and_more_are_links(self):
        areas = [a for a in S.FIX_AREAS if S.FIX_TAB_OF.get(a, "suggestions") == "suggestions"]
        self.assertGreater(len(areas), 4, areas)
        h = "".join(S.status_lists(st(to_fix={a: 1 for a in areas}))[2])      # 1.1.2: built, not on Status
        self.assertRegex(h, r"<span class=dl><a href='/fix\?area=[\w-]+'>[^<]+</a></span> <span class=dn>1</span>")
        self.assertRegex(h, r"<span class=dl><a href='/fix\?tab=suggestions'>\d+ more lists?</a></span>")  # R2 S05-12

    def test_counts_stay_with_their_words(self):
        h = self.lists()
        self.assertIn("<span class=nw><em>", h)
        self.assertRegex(h, r"<b><a class=vlk [^>]+><span class=nw><em>\d+</em> problems?</span></a></b>")
        self.assertRegex(h, r"<span class=vsub><span class=nw><span class=vdot>· </span><a class=vlk [^>]+>(?:1 list|(?:[02-9]|\d\d+) lists) to "
                            r"decide</a></span></span>")   # owner, 2026-12-21: "N lists to decide"

    def test_phone_hide_buttons_move_into_more(self):
        html = S.fix_actions({"id": "x1", "area": "misscored", "what": "A title", "acts": [
            {"label": "Search now", "do": "refresh", "instance": "a", "item": "1"}]}, back="/fix",
            hide=S.fix_hide_row("x1", "/fix", "A title"))
        # round 26, D1: Hide is under More on every width now, so there is no phone-only copy
        self.assertNotIn("class='mrow inl'", html)
        self.assertEqual(html.count("class=rmenu"), 1)


class Toolbar(unittest.TestCase):
    def test_status_toolbar(self):
        tb = S.toolbar_links("Status")
        self.assertIn(">Check for edits<span class=tbl> in Radarr or Sonarr</span></span>", tb)   # phone: the short label
        self.assertNotIn("href='/fix'", tb)
        self.assertIn("<i></i>", tb)                       # jobs, then a divider, then links
        self.assertLess(tb.index("<i></i>"), tb.index("Last night"))
        self.assertLess(tb.index("Check config"), tb.index("<i></i>"))


class SetupPage(unittest.TestCase):
    def test_the_naming_step_is_allowed_any_time(self):
        cl = [["page password", False, ""], ["naming fixed", False, ""], ["sweep enabled", True, ""]]
        h = S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}})
        row = h.split("Fix the file names", 1)[1].split("</tr>", 1)[0]
        self.assertIn("Naming fix →", row)
        self.assertNotIn("after step", row)

    def test_the_search_before_naming_warning_has_two_ways_out(self):
        cl = [["naming fixed", False, ""], ["sweep enabled", True, ""]]
        h = S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}})
        warn = h.split("<section class=warn>", 1)[1].split("</section>", 1)[0]
        self.assertIn("The upgrade search is on before the naming step is done", warn)
        self.assertIn(">Pause the upgrade search →<", warn)                   # Round 26 J6: says what it does
        self.assertIn("Settings → Schedule pauses it", warn)
        self.assertIn(">Start the naming fix →<", warn)
        self.assertIn(S._e(S.schedule_url("sweep")), warn)
        self.assertIn("href='/naming'", warn)

    def test_only_naming_warning_names_naming_link_when_naming_is_open(self):
        cl = [["x264 text required", False, ""], ["sweep enabled", True, ""]]
        w = S.setup_sweep_warning_html(cl)
        self.assertIn("Pause the upgrade search", w)
        self.assertNotIn("Start the naming fix", w)
        self.assertEqual(S.setup_sweep_warning_html([["naming fixed", True, ""], ["sweep enabled", True, ""]]), "")

    def test_connect_every_library_leads_with_fixing_addresses(self):
        cl = [["every library reachable", False, ""], ["sweep enabled", False, ""]]
        h = S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {"fleet": {"enabled": True}}})
        act = h.split("class=cur", 1)[1].split("</tr>", 1)[0]   # the step's row (the next step wears no number, review 4)
        self.assertIn(">Fix addresses →</a>", act)                           # Round 26 J6: the place is in the link
        self.assertIn("Wrong key? <a href='/settings?tab=keys'>Settings → Keys</a>", act)
        self.assertIn("href='/settings?tab=libraries'", act)
        if ">Check again<" in act:
            self.assertLess(act.index("Fix addresses"), act.index(">Check again<"))
        self.assertNotIn(">Run now<", act)

    def test_done_steps_keep_their_description_and_one_link(self):
        cl = [["page password", True, ""], ["config edited", False, ""]]
        h = S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}})
        row = h.split("st-done", 1)[1].split("</tr>", 1)[0]
        self.assertIn("It takes the one-time setup code", row)
        self.assertEqual(row.count("<a "), 1)
        self.assertNotIn("Open →", row)

    def test_no_step_label_column_on_phones(self):
        cl = [["page password", False, ""], ["sweep enabled", False, ""]]
        h = S.page("Setup", S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}}) and
                   "<section><table><tr><th>State</th><th>Step</th></tr><tr><td>a</td><td class=stc>b</td></tr></table>"
                   "</section>")
        self.assertIn("<td data-label='Step' class=stc>", h)
        self.assertIn("table.cards td.stc::before{display:none}", S.CSS)
        self.assertIn("class=stc>", S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}}))

    def test_private_trackers_hint_names_the_real_button(self):
        src = _testenv.service_source()
        self.assertIn("or press No private trackers", src)
        self.assertNotIn("No private trackers on Setup", src)               # Round 26 J17: it is on Setup
        self.assertNotIn("or answer No\"", src)
        self.assertIn(">No private trackers<", S.setup_action("private trackers", {}))


class FixLeadAndGear(unittest.TestCase):
    def test_problems_lead_does_not_promise_a_fixing_first_button(self):
        lead = S.fix_tab_lead("problems", {"queue": 2}, ["queue"])
        self.assertNotIn("first button fixes it", lead)
        self.assertIn("Start at the top.", lead)          # 1.1.2 (F1-11): the count only, then where to start
        self.assertIn("for some areas", S.PAGE_INTRO["To fix"][1])

    def test_gear_and_sidebar_settings_open_the_same_tab(self):
        page = S.nav_fill(S.page("Status", ""), "/", 0, {})
        gear = re.search(r"<a href='([^']+)' title='Settings[^']*' aria-label='Settings[^']*'>", page).group(1)
        # 1.0.7: the sidebar's Settings group: its first link is the landing tab
        side = re.search(r"gi-settings'>Settings</summary><div class=sub><a href='(/settings[^']*)'", page).group(1)
        self.assertEqual(gear, side)
        self.assertEqual(gear, "/settings?tab=libraries")
        s, served = get(DEMO.port, "/")
        self.assertIn("<a href='/settings?tab=libraries' title='Settings'", served)
        self.assertRegex(served, r"Settings</summary><div class=sub><a href='/settings\?tab=libraries'")


class SetupTableWidths(unittest.TestCase):
    """1.0.4: the step cell (class stc) kept 1.0.3's 44px width, so the Step column was squeezed to a sliver"""

    def test_step_cell_has_no_fixed_width(self):
        self.assertNotRegex(S.CSS, r"td\.stc\{[^}]*width")
        self.assertIn("table.setupt td:first-child{width:1%;white-space:nowrap}", S.CSS)

    def test_setup_tables_are_still_phone_cards(self):
        cl = [["page password", True, ""], ["sweep enabled", False, ""]]
        h = S.page("Setup", S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}}))
        self.assertEqual(h.count("<table class='cards setupt'"), 2)
        self.assertIn("<td data-label='Step' data-stk class=stc>", h)


class SetupHintAndLineBreaks(unittest.TestCase):
    def test_two_ways_out_are_a_list(self):
        h = S.setup_hint_html(S.guard_choices_words("mover"))
        self.assertIn("The mover check can&#x27;t be read. Two ways to fix it:", h)
        self.assertEqual(h.count("<li>"), 2)
        self.assertIn("<li>or pick This server has none", h)
        self.assertNotIn("; or:", h)

    def test_plain_hint_stays_one_line(self):
        self.assertEqual(S.setup_hint_html("list them on Settings → Rules").count("<li>"), 0)

    def test_footer_link_is_inline_text_on_a_phone(self):
        self.assertNotIn("footer a,", S.CSS)
        self.assertIn("p.zone{max-width:none}", S.CSS)


class SweepDayCeilingWords(unittest.TestCase):
    def test_ceiling_from_the_pace(self):
        self.assertEqual(S.sweep_day_ceiling({}), 480)
        self.assertEqual(S.sweep_day_ceiling({"quiet_hours": "23:00-07:00"}), 320)
        self.assertEqual(S.sweep_day_ceiling({"batch": 5, "pause": 900, "max_searches_per_hour": 10}), 240)
        self.assertEqual(S.sweep_day_ceiling({"batch": 2, "pause": 1800, "quiet_hours": "01:00-03:00"}), 88)

    def test_the_help_says_what_searches_a_day_is(self):
        h = S.sweep_pace_cell({"quiet_hours": "23:00-07:00"})
        self.assertIn("the pace above allows up to 320 searches a day", h)
        self.assertIn("daily API limit", h)


class QueueCleanTickWords(unittest.TestCase):
    def test_the_tick_says_what_it_does(self):
        w = S.QC_APPLY_WORDS
        for part in ("Unticked, it only lists", "href='/queue'", "Never Usenet files", "cross-seed",
                     "Queue cleaning rules</a>"):
            self.assertIn(part, w)
        self.assertNotIn("remove downloads its rules allow", _testenv.service_source())


if __name__ == "__main__":
    unittest.main()
