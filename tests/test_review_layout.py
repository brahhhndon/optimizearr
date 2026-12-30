"""1.1.0 screenshot review, layout (A7, C16, C19 to C23, C25). A7: the header's Full width is a form the server puts
on every page (beside the theme switch), so About (which loads no script: its Support bundle form) and a page with
script off show it too; it comes back to its page, and script sends it in place. The rest is CSS in
ui/css/23-review-layout.css and the Copy row in quick-copy.mjs: the rules are checked here, the look in a browser."""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "23-review-layout.css"))


def width_form(page):
    m = re.search(r"<form class=wdt method=post action='/ui/width'>.*?</form>", page)
    return m.group(0) if m else ""


class Unit(unittest.TestCase):
    def test_the_form_asks_for_the_other_width(self):
        h = S.width_switch_html(False, "/queue")
        self.assertIn("name=width value=full aria-pressed=false", h)
        self.assertIn("name=back value='/queue'", h)
        self.assertIn(">Full width</button>", h)
        self.assertIn("name=width value=normal aria-pressed=true", S.width_switch_html(True, "/queue"))
        # a way back login_next refuses is Status
        self.assertIn("name=back value='/'", S.width_switch_html(False, "//evil.example/x"))

    def test_every_page_gets_it_beside_the_theme_switch(self):
        page = S.page("Queue", "<p>x</p>")
        out = S.page_prefs_html(page, "", back="/queue")
        hl = re.search(r"<div class=hl>(.*?)</div>", out).group(1)
        self.assertTrue(hl.startswith("<form class=wdt "), hl)
        self.assertIn("<form class=thm ", hl)
        self.assertIn("aria-pressed=true", width_form(S.page_prefs_html(page, "oa_wide=1", back="/queue")))

    def test_a_page_without_script_shows_it_too(self):
        # About carries the Support bundle form, so it loads no script (NO_SCRIPT_RX): Full width is still there
        body = S.page("About", f"<form method=post action='{S.BUNDLE_POST}'><button>Download</button></form>")
        self.assertEqual(S.page_script("About", body), "")
        self.assertNotIn("app.mjs", body)
        self.assertIn(">Full width</button>", S.page_prefs_html(body, "", back="/system/about"))

    def test_the_viewer_keeps_it(self):
        out = S.viewer_html(S.page_prefs_html(S.page("Queue", "<p>x</p>"), "", back="/queue"))
        self.assertTrue(width_form(out))

    def test_script_takes_the_form_over_not_a_new_button(self):
        js = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "quick-header.mjs"))
        self.assertIn('document.querySelector("header.top form.wdt")', js)
        self.assertIn("ev.preventDefault()", js)
        self.assertNotIn('createElement("button")', js)
        # not marked for the generic in-place sender: the module sends it itself
        page = S.page_prefs_html(S.page("Queue", "<p>x</p>"), "", back="/queue")
        self.assertNotIn("data-inplace", width_form(S.inplace_forms(page)))


class Css(unittest.TestCase):
    def test_header_height_and_full_width(self):
        self.assertIn("@media (min-width:47.5625em){.toolbar{min-height:61px}}", CSS)
        self.assertIn("@media (max-width:47.5em){header.top .hl form.wdt{display:none}}", CSS)
        self.assertIn("23-review-layout.css", S.css_files())

    def test_phone_header_one_row(self):
        self.assertIn("header.top a.pill.runpill{order:2;", CSS)
        self.assertIn("font-size:0;", CSS)               # the words stay as its name, out of sight
        self.assertIn("header.top .hl{order:3}", CSS)
        self.assertRegex(CSS, r"\.toolbar \.tb[^{]*\{flex-wrap:nowrap;overflow-x:auto")

    def test_scrolling_strips_say_there_is_more(self):
        self.assertIn("div.hub[aria-label='Settings pages']:has(>a){flex-wrap:nowrap;overflow-x:auto", CSS)
        self.assertIn("@keyframes oa-edge", CSS)
        self.assertIn("animation-timeline:scroll(self inline)", CSS)
        self.assertIn("@supports (animation-timeline:scroll())", CSS)

    def test_copy_on_the_path_line(self):
        self.assertIn("div.qk-pathrow{display:flex;", CSS)
        js = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "quick-copy.mjs"))
        self.assertIn('row.className = "qk-pathrow";', js)
        self.assertIn("row.append(el, btn);", js)

    def test_queue_rows(self):
        self.assertIn("table:has(>colgroup.qcols) td.act a.ib::after{content:attr(data-l);font-size:12px}", CSS)
        self.assertIn("vertical-align:top", CSS)
        self.assertIn("col.qc-st{width:13em}", CSS)
        # the Explain link keeps its word as its name and its data-l for the visible label
        q = S.queue_explain({"release": "Film.1.1080p.x265-GRP", "instance": "radarr"})
        self.assertIn("data-l='Explain'", q)
        self.assertIn("aria-label='Explain: Film.1.1080p.x265-GRP'", q)

    def test_label_columns_and_folds_and_keys(self):
        for rule in ("section#lanes table td:first-child{min-width:11em}", "table.pft td:last-child{min-width:13em}",
                     "table.eps td.ept{min-width:11em}", "table.keyst .ktest{display:block;margin:6px 0 0}",
                     "section.empty.msempty{text-align:left;"):
            self.assertIn(rule, CSS)
        # a fold's heading is never blue or underlined like a link
        self.assertRegex(CSS, r"details\.hmore[^{]*>summary:not\(:has\(h2,h3\)\)\{color:var\(--text\);font-weight:500;"
                              r"text-decoration:none\}")


class Route(VR.Base):
    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()

    def test_js_off_comes_back_to_the_page(self):
        code, _, h = self.req("POST", S.WIDTH_POST, self.html(self.ck), {"width": "full", "back": "/queue"})
        self.assertEqual(code, 303)
        self.assertEqual(h["Location"], "/queue")
        self.assertIn("oa_wide=1", h["Set-Cookie"])
        for bad in ("//evil.example/x", "https://evil.example/", "/login"):
            code, _, h = self.req("POST", S.WIDTH_POST, self.html(self.ck), {"width": "full", "back": bad})
            self.assertEqual((code, h["Location"]), (303, "/"), bad)
        # Settings → General's own Save (no back) still lands on its field
        code, _, h = self.req("POST", S.WIDTH_POST, self.html(self.ck), {"width": "normal"})
        self.assertEqual(h["Location"], "/settings?tab=general#page-width")

    def test_script_still_gets_json(self):
        js = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty",
              S.SCRIPT_HEADER: "1", "Accept": "application/json"}
        code, body, _ = self.req("POST", S.WIDTH_POST, dict(self.html(self.ck), **js), {"width": "full"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["width"], "full")

    def test_about_and_wizard_map_show_it(self):
        for path in ("/system/about", "/wizard?map=1", "/queue"):
            page = self.req("GET", path, self.html(self.ck))[1].decode()
            self.assertIn(">Full width</button>", page, path)
            self.assertIn(f"name=back value='{path.partition('?')[0]}'", width_form(page), path)


if __name__ == "__main__":
    unittest.main()
