"""1.1.0 screenshot review, review-fix-1 (private list: A1-A4, C15, C17, C18, C24, D27): the Status Tasks tile tells
the truth about findings, the upgrade search's kinds say what they count, the Problems tiles fill their last row,
Wanted's Check again is boxed, and the stylesheet rules behind the layout fixes (script off keeps the bulk bar)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

PART = S._css_file("21-review-fix.css")      # without the reader's notes


def tasks_tile(tiles):
    return re.search(r"<a class='tile [^']*' href='/system/tasks[^']*'[^>]*><span>Tasks</span>.*?</a>", tiles).group(0)


class TasksTile(unittest.TestCase):
    FOUND = {"enabled": True, "rc": 1, "fails": 0, "summary": "DRIFT: 2 libraries out of step"}

    def test_findings_are_said_not_all_ok(self):
        self.assertEqual(S.job_pill("drift", self.FOUND)[0], "findings")       # what Tasks counts
        jobs = {"verify": {"enabled": True, "rc": 0, "summary": "ok"}, "drift": self.FOUND}
        t = tasks_tile(S.status_tiles({"jobs": jobs, "strip": {}}))
        self.assertIn("<b>1 with findings</b>", t)
        self.assertNotIn("all OK", t)
        self.assertIn("href='/system/tasks?show=findings'", t)
        self.assertIn("<a class='tile warn' ", t)          # review 2 (5): amber like Apps' "to look at", not red
        self.assertIn(S.job_label("drift")[0], t)

    def test_failing_and_setup_still_come_first(self):
        jobs = {"verify": {"enabled": True, "rc": 0, "summary": "ok"}, "drift": self.FOUND,
                "audit": {"enabled": True, "rc": 2, "summary": "boom", "fails": 1}}
        t = tasks_tile(S.status_tiles({"jobs": jobs, "strip": {}}))
        self.assertIn("1 failing", t)
        self.assertNotIn("with findings", t)

    def test_nothing_found_is_still_all_ok(self):
        t = tasks_tile(S.status_tiles({"jobs": {"verify": {"enabled": True, "rc": 0, "summary": "ok"}}}))
        self.assertIn("all OK", t)

    def test_an_off_job_with_findings_is_not_counted(self):
        jobs = {"verify": {"enabled": True, "rc": 0, "summary": "ok"}, "drift": dict(self.FOUND, enabled=False)}
        self.assertIn("all OK", tasks_tile(S.status_tiles({"jobs": jobs, "strip": {}})))


class SearchKinds(unittest.TestCase):
    REP = {"at": "2026-12-18T06:00:00", "lanes": {"x264": {"per_day": 20, "today": 14},
                                                  "missing": {"per_day": 5, "today": 3}}}

    def test_the_table_says_what_it_counts(self):
        page = S.render_search(self.REP)
        self.assertIn(">titles searched</th>", page)
        self.assertIn("These count titles searched in the 24 h before the search report (", page)
        self.assertNotIn("Status says", page)
        self.assertNotIn("&lt;time", page)                                      # the report's time is markup, not text

    def test_a_different_status_count_is_explained(self):
        line = S.lanes_count_note(self.REP, self.REP["lanes"], {"sweep_day": {"searches": 22}})
        self.assertIn("Status says 22 searches: it counts searches in the 24 h before now, so the two can differ.", line)
        self.assertNotIn("; ", line)
        same = S.lanes_count_note(self.REP, self.REP["lanes"], {"sweep_day": {"searches": 17}})
        self.assertNotIn("Status says", same)


class ProblemTiles(unittest.TestCase):
    def rows(self, n):
        return S.todo_row_widths([f"<li class='dec prob'><span>{i}</span></li>" for i in range(n)])

    def classes(self, n):
        return [re.match(r"<li class='([^']*)'>", r).group(1) for r in self.rows(n)]

    def test_the_last_row_fills(self):
        self.assertEqual(self.classes(3), ["dec prob", "dec prob", "dec prob w2"])
        self.assertEqual(self.classes(6), ["dec prob"] * 6)
        # review 3 (C16): a last row of two keeps the first tile's edge; the last one takes the rest (w4)
        self.assertEqual(self.classes(5), ["dec prob"] * 4 + ["dec prob w4 w2"])
        self.assertEqual(self.classes(4), ["dec prob"] * 3 + ["dec prob w6"])
        self.assertEqual(self.classes(1), ["dec prob w6 w2"])
        self.assertEqual(self.classes(2), ["dec prob w3", "dec prob w3"])
        self.assertEqual(self.classes(0), [])

    def test_css_spans(self):
        self.assertIn("ol.todo>li.dec.w2{grid-column:1/-1}", S.CSS)
        self.assertIn("ol.todo>li.dec.w3{grid-column:span 3}", S.CSS)
        self.assertIn("ol.todo>li.dec.w6{grid-column:1/-1}", S.CSS)


class WantedCheckAgain(unittest.TestCase):
    def test_boxed_like_the_other_toolbars(self):
        self.assertIn("<a class=tbact href='/wanted?fresh=1'", S.wanted_check_again("/wanted?fresh=1"))
        self.assertNotIn("tbact", S.tb_link("/x", "X", "refresh"))
        self.assertIn(".toolbar .tb a.tbact{", S.CSS)


class Stylesheet(unittest.TestCase):
    def test_part_is_served(self):
        self.assertIn("21-review-fix.css", S.css_files())

    def test_stage_select_never_runs_over_the_row(self):
        self.assertIn("td.act.fx .acts:has(>form.stagepick){flex-wrap:wrap}", S.CSS)
        self.assertIn("td.act.fx .acts>form.stagepick select{max-width:20em}", S.CSS)

    def test_bulk_bar_waits_for_a_tick_only_with_script(self):
        hide = [r for r in re.findall(r"[^{}]*form\.bulk\.stick[^{}]*\{[^}]*\}", PART) if "display:none" in r]
        self.assertTrue(hide)
        for r in hide:
            self.assertTrue(r.lstrip().startswith("html.js "), r)               # script off: the bar as before
            self.assertIn(":not(:has(input.bsel:checked))", r)
        self.assertIn("button:not(.whole)", PART)                                 # Set all N stays pressable
        self.assertIn("form.bulk.stick{border-top:1px solid var(--line2);", S.CSS)

    def test_tiles_at_most_four_and_details_wrap(self):
        self.assertIn(".tiles{grid-template-columns:repeat(auto-fit,minmax(max(190px,calc((100% - 42px) / 4)),1fr))}",
                      S.CSS)
        self.assertIn("a.tile>span:last-child{display:block;-webkit-line-clamp:none;overflow:visible;", S.CSS)

    def test_wide_screen_folds_filter_sort_and_checks(self):
        self.assertIn("input.fxtt:not(:checked)~div.fxtools>:is(form.filters,div.fxall,div.fxsort){display:none}",
                      S.CSS)

    def test_quiet_buttons_have_an_outline(self):
        self.assertIn(":is(button,a.btn).q:not([disabled]){background:var(--btn);border-color:var(--btnb);", S.CSS)

    def test_phone_targets(self):
        m = re.search(r"@media \(max-width:760px\)\{table\.cards td\.pk label\.pick\{[^@]*", PART)
        self.assertTrue(m)
        for sel in ("label.pick{min-width:44px;min-height:44px", "div.pager :is(a,span.off,span.pn){min-width:40px",
                    "html.js .organize .grip{min-width:40px;min-height:40px}", ".q:not(.ib){min-height:40px}"):
            self.assertIn(sel, m.group(0))

    def test_phone_status_card_left_aligned(self):
        self.assertIn("@media (max-width:760px){section.needs.hero{text-align:left}", S.CSS)


if __name__ == "__main__":
    unittest.main()


class TasksTileKeepsTheCount(unittest.TestCase):
    """with findings only, the Tasks tile still shows how many jobs are on (the number Tasks shows), then names them"""

    def test_findings_line_leads_with_the_scheduled_count(self):
        src = _testenv.service_source()
        self.assertIn('f"{plural(n_on, word)} scheduled · with findings: "', src)
        jobs = {"verify": {"enabled": True, "rc": 0, "summary": "ok"}, "drift": TasksTile.FOUND}
        self.assertIn("2 reports scheduled · with findings: ", tasks_tile(S.status_tiles({"jobs": jobs, "strip": {}})))
