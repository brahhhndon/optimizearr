"""1.1.0 screenshot review, round 2, layout (items 2, 6, 11, 12, 14, 15, 16, 17, 19). The markup changes are checked
here as behavior; the rest is CSS in ui/css/25-review2-layout.css, whose rules are checked here and whose look needs a
browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "25-review2-layout.css"))


class Markup(unittest.TestCase):

    def test_a_run_has_its_result_in_the_result_column(self):
        es = [{"at": "2026-12-18T09:36:00", "journal": "quality-20261218-093600.jsonl", "result": "ok", "lib": "radarr",
               "kind": "write", "what": f"radarr: thing {i}"} for i in range(3)]
        h = S.history_unit_html(("run", es), S.local_dt("2026-12-18T12:00:00"), {})
        self.assertNotIn("colspan", h)
        self.assertEqual(h.count("<td"), 4)
        summ = re.search(r"<summary>(.*?)</summary>", h).group(1)
        self.assertNotIn("all of them", summ)
        self.assertRegex(h, r"<td class=hres>.*all of them</span></td></tr>\Z")

    def test_sort_row_marks_default_when_nothing_is_sorted(self):
        href = lambda k, d: f"/q?sort={k}&dir={d}"  # noqa: E731
        head = S.sort_th("download", "download", "", "", href) + S.sort_th("library", "library", "", "", href)
        p = S.sort_pills(head)
        self.assertIn("<span class=mut>Sort:</span><span class=sdef aria-current=true>Default</span><a ", p)
        head = S.sort_th("download", "download", "download", "asc", href) + S.sort_th("library", "library",
                                                                                      "download", "asc", href)
        p = S.sort_pills(head)
        self.assertNotIn("sdef", p)
        self.assertIn("aria-current=page", p)

    def test_keep_this_fixed_on_indexers_has_the_link_class(self):
        src = _testenv.source_text("service_parts/18_settings_libraries.py")
        self.assertIn("<a class=kfl href='{_e(keep_fixed_href('indexer_priorities'))}'>Keep it fixed</a>", src)


class Css(unittest.TestCase):
    def test_file_is_loaded(self):
        self.assertIn("25-review2-layout.css", S.css_files())
        self.assertIn("oa-edge2", S.CSS)

    def test_times_never_break(self):
        self.assertIn("time{white-space:nowrap}", CSS)

    def test_head_buttons_fit_the_band(self):
        self.assertRegex(CSS, r"\.toolbar \.tb form\.tba>button,\.toolbar \.tb a\.tbact\{align-self:center;height:46px")

    def test_phone_fade_has_a_still_fallback(self):
        # a still fade on every phone strip; the moving one only when motion is welcome (reduced motion stops it)
        self.assertIn("transparent calc(100% - 16px)", CSS)
        self.assertIn("@media (max-width:47.5em) and (prefers-reduced-motion:no-preference)", CSS)
        self.assertIn("animation:oa-edge2 auto linear both;animation-timeline:scroll(self inline)", CSS)

    def test_phone_items(self):
        self.assertIn("div.pager :is(a,span).pn{display:none}", CSS)
        self.assertIn("section>details>summary>.fxsum{flex:0 0 100%", CSS)
        self.assertIn("html.js .tchart .tcbar{flex-wrap:nowrap;overflow-x:auto", CSS)
        self.assertIn(":is(div.ropara,p)>details.fq:not(.fqb)>summary::after{content:'';position:absolute;inset:-8px}",
                      CSS)

    def test_one_sort_heading_look(self):
        self.assertIn("th a.srt,:is(div.ixsort,div.applibs) th a.srt,table.tasks th a.srt{color:inherit;"
                      "text-decoration:none}", CSS)
        self.assertIn("th a.gl{color:inherit;", CSS)
        self.assertIn("div.qf>span.sdef{", CSS)

    def test_queue_and_changes_buttons_at_the_top(self):
        self.assertIn("table:has(>colgroup.qcols) td.act.fx{vertical-align:top}", CSS)
        self.assertIn("table.fmttab td.act.fx{vertical-align:top}", CSS)
        self.assertIn("col.qc-act{width:344px}", CSS)

    def test_no_script_only_rule_without_html_js(self):
        # the chart's toggles exist only with script: their rules name html.js
        for line in CSS.splitlines():
            if ".tchart" in line or ".jumpl" in line:
                self.assertIn("html.js", line)


if __name__ == "__main__":
    unittest.main()
