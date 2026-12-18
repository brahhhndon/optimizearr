"""1.0.6 UI round, package B: global CSS, phone layout, light theme, type and charts (the review of 1.0.5), and the
owner's close control on result banners (OWNER-1). Made-up names only. Run: python3 -m unittest discover -s tests -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402
import test_ink_arc as INK  # noqa: E402
from test_layout_responsive import media  # noqa: E402

CSS = S.css_bytes()[0].decode()
PHONE = media(CSS, "max-width:760px")


class Owner1FlashClose(unittest.TestCase):
    """OWNER-1: every result banner can be closed without a script; the flash id and its Undo are untouched"""

    def test_flash_banners_get_a_close_control(self):
        h = S.flash_closable(S.flash_html("Hidden for good.", "it failed"))
        self.assertEqual(h.count(S.FLASH_CLOSE), 2)
        self.assertIn("<section class=ok id=msg role=status tabindex=-1>" + S.FLASH_CLOSE + "<p>Hidden for good.", h)
        self.assertIn("<section class=bad role=alert tabindex=-1>" + S.FLASH_CLOSE, h)
        # a banner with a heading keeps its title bar: the control goes after the heading
        h2 = S.flash_closable("<section class=ok id=msg role=status><h2>Saved</h2><p>x</p></section>")
        self.assertIn("<h2>Saved</h2>" + S.FLASH_CLOSE, h2)
        # nothing else gets one
        self.assertNotIn("label class=fx", S.flash_closable("<section class=warn><p>x</p></section>"))
        self.assertNotIn("label class=fx", S.flash_closable("<section class='dlg dlg-info' id=msg role=status>"))

    def test_page_adds_it_to_its_own_and_to_a_pages_banners(self):
        p = S.page("To fix", S.flash_html("Hidden for good. Undo below."))
        self.assertEqual(p.count("<label class=fx"), 1)
        S.PAGE_FLASH.v, S.PAGE_FLASH.info = ("Done.", ""), ""
        try:
            p = S.page("Queue", "<p>rows</p>")
        finally:
            S.PAGE_FLASH.v = None
        self.assertIn("<section class=ok id=msg role=status tabindex=-1>" + S.FLASH_CLOSE + "<p>Done.", p)

    def test_the_control_is_css_only_focusable_and_hides_the_banner(self):
        self.assertIn("<input type=checkbox class=fxc aria-label='Close this message'>", S.FLASH_CLOSE)
        assert_scripts_ok(self, S.FLASH_CLOSE)
        self.assertIn("section:has(>label.fx>input.fxc:checked){display:none}", CSS)
        self.assertIn("label.fx:has(>input.fxc:focus-visible){outline:2px solid var(--focus)", CSS)
        self.assertIn("label.fx{top:4px;right:4px;width:40px;height:40px}", PHONE)       # a phone's tap target
        self.assertIn("section:has(>label.fx){position:relative;padding-right:44px}", CSS)  # never over the words


class PhoneLayout(unittest.TestCase):
    def test_m1_find_placeholder_fits_a_phone(self):
        self.assertIn("placeholder='Find a title or release name'", S.page("Status", ""))

    def test_m2_select_arrow_has_room(self):
        # 1.0.9: the arrow is drawn 12px in, with 34px kept for it (test_select_arrow.py has the rest)
        self.assertIn("select:not([multiple]):not([size]){-webkit-appearance:none;appearance:none;padding-right:34px!important;", CSS)

    def test_m3_queue_chips_wrap_and_m4_area_chips_stay_whole(self):
        self.assertIn("div.qjump{flex-wrap:wrap}", PHONE)
        self.assertNotIn("div.qjump{flex-wrap:nowrap", CSS)
        self.assertIn("ul.arealinks>li{display:flex;align-items:center;white-space:nowrap;flex-shrink:0}", PHONE)
        self.assertIn("table.cards tr.grp td{padding:8px 12px}", PHONE)

    def test_m5_r6_tabs_are_one_rail_and_what_if_keeps_to(self):
        self.assertIn(":is(div.tabs,div.hub){display:flex;flex-wrap:nowrap;gap:0 2px;overflow-x:auto;", PHONE)
        self.assertIn("box-shadow:inset 0 -1px 0 var(--line2)}", PHONE)               # one rule under the row
        self.assertIn(":is(div.tabs,div.hub)>a[aria-current]:nth-child(n+4){order:-1}", PHONE)
        self.assertIn("form.whatif>span.wto{display:block", PHONE)

    def test_m6_setup_and_wizard_rows(self):
        self.assertIn("table.cards.setupt tr.cur{padding-left:10px;padding-right:10px}", PHONE)
        self.assertIn("table.wlibs.cards td:is([data-label=Address],.wkey){grid-template-columns:minmax(0,1fr)", PHONE)

    def test_m7_pills_together_and_short_connection_options(self):
        self.assertIn("details.icard>summary .pill~.pill{margin-left:0}", PHONE)
        self.assertTrue(all(len(w) <= 34 for _k, w in S.CONN_METHODS))

    def test_r6_long_cells_stack_label_over_value(self):
        h = S.cardify("<table><tr><th>name</th><th>why</th><th>n</th></tr><tr><td>Alpha</td><td>" + "word " * 20
                      + "</td><td>3</td></tr></table>")
        self.assertIn("<td data-label='Why' data-stk>", h)
        self.assertIn("<td data-label='N'>", h)                         # a short value keeps its label beside it
        self.assertIn("<td data-label='Name'>", h)                      # the card's title cell is never marked
        self.assertIn(" data-stk", S.cardify("<table><tr><th>a</th><th>b</th></tr><tr><td>x</td><td><select "
                                             "name=m></select></td></tr></table>"))
        self.assertIn("table.cards td[data-stk]{grid-template-columns:minmax(0,1fr)", PHONE)
        self.assertIn("table.cards td{grid-template-columns:30% 1fr}", PHONE)

    def test_m8_m9_status_hero_count_and_axis(self):
        self.assertIn("section.needs.hero p.verdict>b em{font-style:normal}", CSS)
        self.assertIn("section.needs.hero.haslist>.gauge{align-self:center}", PHONE)

    def test_l1_about_chip_is_a_circle_on_a_phone(self):
        self.assertIn("height:40px;padding:0;border-radius:50%}", PHONE)

    def test_p2_2_about_opens_in_the_flow(self):
        self.assertIn(".toolbar>details.intro[open]{display:contents}", CSS)
        self.assertIn(".toolbar>details.intro[open]::details-content{order:9;flex:1 1 100%", CSS)
        self.assertIn(".toolbar details.intro>.aboutp,.toolbar details.intro[open]>.aboutp{position:static", CSS)

    def test_p2_3_sticky_bars_and_p2_6_help_rows(self):
        self.assertIn("form .saverow,.wizcol .wnav.saverow{background:var(--surf);box-shadow:0 -6px 12px", CSS)
        self.assertIn("dl.where>:is(dt,dd){padding:7px 0;border-top:1px solid var(--line)}", CSS)

    def test_m27_tasks_gap_and_dot_targets(self):
        self.assertIn("table.tasks td:last-child{padding-left:16px}", CSS)
        self.assertIn("a.rdot::after{content:'';position:absolute;inset:-6px -4px}", CSS)


class ZeroJsAndType(unittest.TestCase):
    def test_zero_js_1_ticked_rows_are_tinted(self):
        self.assertIn("tr:has(input.bsel:checked)>td{background:color-mix(in srgb,var(--accent) 8%", CSS)
        self.assertIn("section:has(#lsdel) tr:has(input.bsel:checked)>td{background:color-mix(in srgb,var(--bad)", CSS)

    def test_zero_js_2_3_4(self):
        self.assertIn(":is(input,select,textarea):user-invalid{border-color:var(--bad)", CSS)
        self.assertIn("details.icard[open]:focus-within{", CSS)
        self.assertIn("html{scrollbar-gutter:stable}nav{overscroll-behavior:contain}", CSS)
        self.assertNotIn("dl.gloss>dt{scroll-margin-top:70px}", CSS)
        self.assertNotIn("@starting-style", CSS)                     # never a fade on page load

    def test_typography(self):
        self.assertIn("font-feature-settings:'cv02','cv03','cv04','cv05'", CSS)
        # a link button is a button's size; the compact size only in rows of actions or as .small
        self.assertRegex(CSS, r"\na\.btn\{display:inline-flex;align-items:center;justify-content:center;gap:4px;"
                              r"font-size:14px;line-height:1\.3;padding:6px 14px;")
        self.assertIn("a.btn:where(.small),details.hide>summary):not(.ib){display:inline-flex", CSS)
        self.assertNotIn("td.act button,.ovb button,a.btn,details.hide>summary):not(.ib){display:inline-flex", CSS)
        self.assertNotIn("h1{font-size:17px}", CSS)                    # dead: the Ink h1 rule always won
        self.assertEqual(CSS.count("p.pans{font-size:16px"), 1)
        self.assertIn(".toolbar{background:color-mix(in srgb,var(--tool) 88%,transparent)", CSS)
        self.assertIn("div.saverow:not(.wnav)>button:not([disabled]):not(.del){background:var(--pri);border-color:"
                      "var(--accent);\ncolor:var(--onfill);font-weight:600}", CSS)


class LightTheme(unittest.TestCase):
    def test_light_rules_are_scoped_to_both_light_themes(self):
        for th in ("light", "auto"):
            self.assertIn(f":where(html[data-theme={th}]) .content a.pill:not(.zz):hover{{", CSS)
            self.assertIn(f":where(html[data-theme={th}]) .bar,:where(html[data-theme={th}]) .dbar", CSS)
        self.assertIn(":where(html[data-theme=light]) section:not(.empty),", CSS)

    def test_light_hover_tints_keep_aa(self):
        L = INK.tokens("light")
        for c in ("ok", "warn", "bad", "sky", "link", "mut"):
            self.assertGreaterEqual(INK.ratio(INK.mix(L[c], L["hi"], .85), INK.mix(L[c], L["surf"], .17)), 4.5, c)
        a = L["accent"]
        self.assertGreaterEqual(INK.ratio(INK.mix(a, L["hi"], .85), INK.mix(a, L["surf"], .22)), 4.5)


class Charts(unittest.TestCase):
    def test_gauge_no_dot_at_zero_and_a_title(self):
        self.assertNotIn("class=gv", S.arc_gauge(0, "x265 share"))
        self.assertIn("<title>40% x265 share</title>", S.arc_gauge(40, "x265 share"))

    def test_m22_share_gauges_are_solid(self):
        self.assertIn(".gauge.share .gv{stroke:var(--accent)}", CSS)
        self.assertIn("class='gauge share'", S.arc_gauge(50.0, "x265 share", cls="share"))

    def test_sparkline(self):
        flat = S.spark_svg([3, 3, 3], "x")
        self.assertNotIn("class=base", flat)
        self.assertIn("stroke-linecap=round", flat)
        self.assertRegex(S.spark_svg([1, 3], "x"), r"<linearGradient id=spk\d+ ")
        self.assertIn("svg.spark .end{stroke:var(--surf);stroke-width:1.5}", CSS)

    def test_size_bar_m23_and_color(self):
        self.assertIn("title='2.0 GB bigger;", S.size_bar(2))
        self.assertIn(".sbar.dn>span{border-radius:4px 0 0 4px}.sbar.up>span{border-radius:0 4px 4px 0}", CSS)
        self.assertIn(".sgrow{color:var(--x264)}", CSS)
        h = S.render_recent_upgrades([{"title": "A", "instance": "radarr", "date": "2026-12-06T10:00:00Z",
                                       "size_gb": 9.0, "size_delta_gb": 2.0}], "2026-12-07T12:00:00")
        self.assertIn("<span class=sgrow>", h)

    def test_codec_bar_dots_disk_notches_and_medallion(self):
        h = S.codec_bar({"x265": 3, "x264": 1})
        self.assertIn("<i class='cdot c-x265' aria-hidden=true></i>x265 75%", h)
        self.assertIn("#disk .dbar::after{", CSS)
        self.assertIn(".allclear>svg.ac circle{opacity:1;stroke-opacity:.35;fill:", CSS)

    def test_no_color_literal_in_the_new_block(self):
        # the block and every CSS after it: ui/css from its note to the last file, and the light rules it added
        def read(*p):
            return _testenv.read(os.path.join(S.CSS_DIR, *p))
        names = S.css_files()
        first = names.index("13-settings-1.0.6.css")
        blk = read(names[first])
        blk = blk[blk.index("/** ---- 1.0.6 UI round, package B"):]
        blk += "".join(read(n) for n in names[first + 1:]) + read("light", "b106.css") + read("light", "fix1.css")
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", blk))


if __name__ == "__main__":
    unittest.main()
