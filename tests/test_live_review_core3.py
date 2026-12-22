"""1.1.2 live review (third pass): the items the second pass left. To fix's Audio language section counts one number
(core-4), every Stage: Keep this copy button is outlined (core-6), a tab's chips are a short jump row with "+N more"
and its lead names no list again (core-7), Changes says "out of date" once with one Run plan again and folds an
applied plan (core-8), "Still found after the fix" is one short line (core-14), Apps has one Change history and a
jump row of the sections with something to look at (system-4, system-2), and /mismatches' Actions column fits its
button. Offline, made-up names.
Run: python3 -m unittest tests.test_live_review_core3"""
import datetime, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
from test_ux106_c import row  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES, PLAN_LIB  # noqa: E402

CSS3 = _testenv.read(os.path.join(os.path.dirname(HERE), "ui", "css", "84-core-live3.css"))


def section(h, area):
    s = h[h.index(f"id='{area}'"):]
    return s[:s.index("</section>")]


def ago(minutes):
    return (datetime.datetime.now() - datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")


class AudioLanguageCounts(unittest.TestCase):
    """core-4: 3 season rows, one 25-title row and one more: the heading, the bar and the group say one number"""
    ROWS = ([row("language", f"Season {i}", fix="Season advice.") for i in range(3)]
            + [row("language", "25 titles", fix="Whole-library advice."), row("language", "Other", fix="Other.")])

    def test_a_tab_never_cuts_one_row(self):
        s = section(S.render_fix(self.ROWS, tab="problems"), "language")
        self.assertIn("<span class=mut>(5)</span>", s)
        self.assertEqual(s.count("<tr id='r-fix"), 5)
        self.assertNotIn("Showing 4 of 5", s)
        self.assertIn(">Select all 5 in this section</a>", s)
        self.assertIn(">Select these 3 of 5</a>", s)
        self.assertNotIn("on this page", s)

    def test_a_longer_section_still_cuts(self):
        rows = self.ROWS + [row("language", "Sixth", fix="Other.")]
        s = section(S.render_fix(rows, tab="problems"), "language")
        self.assertEqual(s.count("<tr id='r-fix"), S.FIX_PREVIEW)
        self.assertIn(f"Showing {S.FIX_PREVIEW} of 6 to do", s)

    def test_an_area_page_keeps_its_group_words(self):
        s = section(S.render_fix(self.ROWS, area="language"), "language")
        self.assertIn(">Select these 3</a>", s)


class OneStageStyle(unittest.TestCase):
    """core-6"""

    def test_every_overlay_stage_button_is_outlined(self):
        self.assertIn("84-core-live3.css", S.css_files())
        self.assertIn("div.ovb button:not([disabled]):not(.pri):not(.del):not(.danger){background:transparent;"
                      "color:var(--link);", CSS3)
        h = S.overlay_buttons({"radarr": ["Keep"]}, "radarr", 7, "Harbor Lights", 1999, only="Keep") \
            if hasattr(S, "overlay_buttons") else ""
        if h:
            self.assertIn("<div class=ovb>", h)


class ToFixJumpRow(unittest.TestCase):
    """core-7: the chips past FIX_CHIPS_SHOWN fold behind "+N more"; the Suggestions lead names no list"""
    AREAS = ("newgroups", "hdr", "search", "lqcand", "size", "tags", "subs")

    def test_more_chips_fold(self):
        h = S.render_fix([row(a, f"T{a}", None) for a in self.AREAS], tab="suggestions")
        box = re.search(r"<div class=sidx.*?</div>", h, re.S).group(0)
        shown, _, folded = box.partition("<details class=spm>")
        self.assertEqual(len(re.findall(r"<a class='sp'", shown)), S.FIX_CHIPS_SHOWN)
        self.assertEqual(len(re.findall(r"<a class='sp'", folded)), len(self.AREAS) - S.FIX_CHIPS_SHOWN)
        self.assertIn(f"+{len(self.AREAS) - S.FIX_CHIPS_SHOWN} more</span>", folded)
        self.assertTrue(box.endswith("<a class='sp top' href='#top'>Top ↑</a></div>"))

    def test_one_chip_is_never_folded_alone(self):
        items = [(f"#a{i}", f"A{i}", i, False, False) for i in range(5)]
        self.assertNotIn("details", S.section_index(items[:4], more=items[4:]))
        self.assertIn("<details class=spm>", S.section_index(items[:3], more=items[3:]))

    def test_the_lead_says_the_count_only(self):
        lead = S.fix_tab_lead("suggestions", {"hdr": 5, "newgroups": 4}, S.FIX_TABS["suggestions"][1])
        self.assertIn("<b>9 suggestions</b>, none of them urgent.</span>", lead)
        self.assertNotIn("4K HDR", lead)

    def test_the_css(self):
        self.assertIn("div.sidx details.spm{display:contents}", CSS3)


class ChangesSaysItOnce(unittest.TestCase):
    """core-8, mobile-10: out of date in the stepper card with one Run plan again; the plan's line "(now out of
    date)"; the Apply's line without a second pill; an applied plan folded for reference"""

    def stale(self, applied=True):
        at = ago(120)
        pl = {"at": at, "rc": 0, "edits": [], "tool_moved": "Optimizearr was updated (1.1.1 → 1.1.2)", "stale": True}
        ap = {"at": ago(110), "rc": 0, "verify_rc": 0, "plan": at if applied else ago(300), "summary": "Done."}
        return changes_cs(plan=pl, apply=ap, plan_details={"libraries": [PLAN_LIB], "deletes": [], "foreign": []},
                          apply_command=None)          # a plan another version made: never applied as it is

    def test_one_run_plan_again(self):
        h = S.render_changes(self.stale(), CHOICES)
        self.assertEqual(h.count(">Run plan again</button>"), 1)
        self.assertIn("<div class=stepact>", h.split(">Run plan again</button>")[0])
        self.assertIn("(now out of date)</span>", h)
        self.assertNotIn("<span class='pill p-warn'>out of date</span>", h)
        self.assertNotIn("<b>Out of date:</b>", h)

    def test_the_applied_plan_folds(self):
        h = S.render_changes(self.stale(), CHOICES)
        self.assertIn("<details class='old prevplan refplan'><summary class=mut>The applied plan, for reference", h)
        fold = h.split("refplan'>", 1)[1]
        self.assertLess(fold.index("planlib"), fold.index("</section>"))
        self.assertNotIn("refplan", S.render_changes(self.stale(applied=False), CHOICES))

    def test_plan_line(self):
        pill = "<span class='pill p-warn'>out of date</span>"
        h = S.plan_result_html({"at": "2026-12-20T07:00:00", "rc": 0}, "", pill)
        self.assertRegex(h, r"Last plan <time[^>]*>[^<]*</time> <span class=warn>\(now out of date\)</span></li>")
        self.assertNotIn(">ok<", h)

    def test_plan_and_apply_ages_share_one_clock(self):
        # an Apply time in UTC ("Z") reads as the same age as the page's other times (local_dt first)
        at = (datetime.datetime.utcnow() - datetime.timedelta(hours=17, minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        w = S.plan_applied_words({"libraries": [PLAN_LIB]}, {"at": at})
        self.assertIn("17 h ago", w)
        self.assertIn(S.rel_time(S.local_dt(at), datetime.datetime.now()), S.when_text(at))


class StillFoundLine(unittest.TestCase):
    """core-14"""

    def test_one_short_line_the_detail_on_hover(self):
        st = {"state": "after", "job": "import-check", "ran": "2026-12-21T05:15:00"}
        h = S.recheck_fix_line(st, "language")
        vis = re.sub(r"<[^>]+>", "", re.sub(r"title='[^']*'", "", h))
        self.assertEqual(vis, "Still found after the fix · rechecked 05:15")
        self.assertIn("title='The audio language check, part of the Broken file check, ran again at 05:15 and found "
                      "it again.'", h)


class AppsOneHistory(unittest.TestCase):
    """system-4, system-2"""

    def rep(self):
        import test_live_review_system_apps as A
        return A.rep()

    def test_one_change_history(self):
        sets_ = S.render_settings_changes({"at": "2026-12-21T04:50:00", "recent_days": 7, "instances": {
            "radarr": {"app": "radarr", "recent": [], "changes": []}}})
        self.assertTrue(sets_.startswith(S.APPS_SETTINGS_HEAD))
        h = S.render_fleet(self.rep(), None, {}, recent=[], extra=[sets_])
        self.assertEqual(h.count("id='changed'"), 1)
        self.assertNotIn("<section id=arr-settings>", h)
        hist = h.split("id='changed'", 1)[1].split("</section>", 1)[0]
        self.assertIn("<h2>Change history", hist)
        self.assertIn("<h3>Changed from this page", hist)
        self.assertIn("<h3 id=arr-settings>Changed in the apps", hist)

    def test_jump_row(self):
        h = S.render_fleet(self.rep(), None, {})
        box = re.search(r"<div class=sidx.*?</div>", h, re.S).group(0)
        self.assertIn(">Radarr and Sonarr <span class=c>3 libraries</span></a>", box)
        self.assertIn("Prowlarr <span class=c>1 warning</span>", box)
        self.assertIn(">Change history</a>", box)          # one reference section: never folded alone
        self.assertNotIn("details", box)
        self.assertEqual(h.count("class=sidx"), 1)
        body = "".join(S.fold_section(i, t, "", c) for i, t, c in (
            ("arrs", "Radarr and Sonarr libraries", 12), ("matrix", "Settings matrix", None),
            ("coverage", "4K and 1080p coverage", None), ("changed", "Change history", None)))
        box = S.apps_section_index(body, set(), {"libs": 10})
        shown, _, folded = box.partition("<details class=spm>")
        self.assertIn("<span class=c>12 libraries</span>", shown)
        self.assertEqual(re.findall(r"href=.#([a-z]+).", folded.split("</details>")[0]),
                         ["matrix", "coverage", "changed"])


class MismatchesActions(unittest.TestCase):
    def test_the_actions_column_fits_its_button(self):
        self.assertIn("@media (min-width:761px) and (max-width:1279px){table:has(>colgroup.mmcols) col.mm-act{width:132px}}", CSS3)



class MergeFollowUps(unittest.TestCase):
    """after the 1.1.2 merges: the Queue quotes an arr's own words in 12px at 1280 and up, so they fit Why's three
    lines; To fix's old-list warning on Edits in Radarr or Sonarr is short (it sits in div.hold, out of the shared
    advice's allowance); Undo this search run's flash lists its skips and failures with " · ", not "; " """

    def test_queue_arr_quote_fits_three_lines_at_1280(self):
        self.assertIn("@media (min-width:1280px){table:has(>colgroup.qcols) td div.qsaid{font-size:12px}}", CSS3)

    def test_old_drift_list_warning_is_two_short_sentences(self):
        why = S.OLD_RESULT_WHY["apply"]
        self.assertEqual(why.count(". "), 1)
        p = f"{S.OLD_RESULT_WORDS['apply']}: {why} Check again makes it anew."
        self.assertLessEqual(len(p), 200, p)            # the layout check's wall is 220 characters
        self.assertIn("It ran before the last Apply", why)

    def test_search_undo_flash_has_no_semicolon_list(self):
        import inspect
        src = inspect.getsource(S.Service.search_undo)
        self.assertNotIn('"; ".join', src)
        self.assertEqual(src.count('" · ".join'), 2)


if __name__ == "__main__":
    unittest.main()
