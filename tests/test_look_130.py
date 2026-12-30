"""1.3.0, the look of the pages: phones, high contrast, paper, sizes and weights, the Trends chart's scale."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402
from _csscheck import _rules, _strip_comments, css_has_rule, specificity  # noqa: E402

PHONE = "(max-width:47.5em)"
CSS = _strip_comments(S.CSS)


def value(selector, prop, media=None):
    """the last value a rule with exactly this selector gives prop"""
    got = [d[prop][0] for sels, d, _o in _rules(S.CSS, media) if selector in sels and prop in d]
    return got[-1] if got else None


def media_block(prelude):
    """every block of that @media, joined"""
    out, at = [], 0
    while (i := CSS.find("@media " + prelude + "{", at)) >= 0:
        k = j = CSS.index("{", i) + 1
        depth = 1
        while depth:
            depth += {"{": 1, "}": -1}.get(CSS[k], 0)
            k += 1
        out.append(CSS[j:k - 1])
        at = k
    return "\n".join(out)


class LargeText(unittest.TestCase):
    """X12-2: a browser with larger text switches to the narrower layout earlier, as it does when zoomed in"""

    def test_no_condition_counts_in_px(self):
        conds = re.findall(r"@(?:media|container)[^{]*", CSS)
        self.assertGreater(len(conds), 400)
        self.assertEqual([c for c in conds if re.search(r"\dpx", c)], [])
        # em in a container's condition would follow that container's own font
        self.assertEqual([c for c in conds if c.startswith("@container") and re.search(r"\d(?<!r)em", c)], [])

    def test_the_script_switches_with_the_stylesheet(self):
        root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "js")
        seen = 0
        for d, _dirs, files in os.walk(root):
            for f in (x for x in files if x.endswith(".mjs") and "vendor" not in d):
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    for q in re.findall(r"matchMedia\(\"([^\"]*)\"", fh.read()):
                        seen += 1
                        self.assertNotRegex(q, r"\dpx", f)
        self.assertGreaterEqual(seen, 2)

    def test_the_phones_menu_grows_with_its_words(self):
        self.assertEqual(value("nav .pbar", "height", "(max-width:47.9375em)"), "calc(4rem + env(safe-area-inset-bottom,0px))")
        self.assertNotIn("calc(64px + env(", CSS)

    def test_a_title_pages_tools_and_the_closed_bar_have_room_for_their_words(self):
        self.assertIn(".toolbar .tb.tb :is(a,form.tba>button){height:auto;min-height:44px}", media_block("(max-width:19em)"))
        self.assertIn("form.bulk.stick.bmbar.bmbar:has(input.bmt:not(:checked)){max-height:9rem}", media_block("(max-width:47.5em)"))

    def test_large_words_fit_in_their_button(self):
        """1.4em + 6px is under every button's and field's own height at the normal size, so nothing changes there"""
        self.assertIn(":where(main select,main input:not([type=checkbox],[type=radio]),main button,main a.btn){min-height:calc(1.4em + 6px)}", CSS)
        for prop, want in (("max-width", "100%"), ("height", "auto"), ("white-space", "normal")):
            self.assertEqual(value("main :is(button,a.btn):not(.ib)", prop, "(max-width:19em)"), want)


class Phones(unittest.TestCase):
    def test_a_menu_with_its_button_takes_the_width(self):
        self.assertEqual(value("div.pline>form.inline>select", "max-width", PHONE), "100%")
        self.assertEqual(value("div.pline>form.inline>select", "flex", PHONE), "1 1 100%")

    def test_a_confirm_pages_names_break(self):
        self.assertEqual(value(".dlg .dlg-b table td", "overflow-wrap", PHONE), "anywhere")

    def test_setups_format_map_is_cards(self):
        h = S.cardify("<table class=wmap><tr><th>Format</th><th>What the plan does</th></tr><tr><td>A</td><td>stays</td></tr></table>"
                      "<table class='wmap wmap1'><tr><th>Format</th><th>Score</th></tr><tr><td>A</td><td>5</td></tr></table>")
        self.assertIn("<table class='cards wmap'>", h)
        self.assertIn("data-label='What the plan does'", h)
        self.assertIn("<table class='wmap wmap1'>", h)          # two short columns fit as they are

    def test_a_row_with_a_tick_box_has_room_for_its_edge(self):
        self.assertEqual(value("table.cards tr:has(input.bsel)", "padding-left", PHONE), "8px")

    def test_the_header_leaves_out_the_gear(self):
        self.assertEqual(value("header.top .hl a[href^='/settings']", "display", "(max-width:47.9375em)"), "none")
        self.assertIn("/settings", S.nav_html("/", 0).split("<div class=links>", 1)[1])         # still in the menu

    def test_indexers_folded_rows_stay_folded(self):
        rules = re.findall(r"([^{}]*td\.ixact\) tbody[^{}]*)\{display:block;width:auto\}", CSS)
        self.assertEqual(len(rules), 2)
        self.assertIn("td.ixact) tbody:not(.more)", rules[0])            # it opened the folded rows
        self.assertIn(">input.moret:checked", rules[1])                  # Show more opens them, and a link to a row in them
        self.assertIn(":has(tr:target)", rules[1])

    def test_what_is_staged_goes_on_in_the_next_line(self):
        self.assertEqual(value("table.lsin td.act:has(.lsstaged) a", "white-space", "(min-width:47.5625em)"), "normal")


class Contrast(unittest.TestCase):
    forced = media_block("(forced-colors:active)")

    def test_every_masked_icon_has_a_color_of_the_system(self):
        n = 0
        for sels, body in re.findall(r"([^{}]+)\{([^{}]*[;{]mask:[^{}]*|mask:[^{}]*)\}", CSS):
            if "radial-gradient" in body:       # a ring keeps its own two colors
                continue
            for sel in re.split(r",(?![^(]*\))", sels.strip()):
                n += 1
                self.assertIn(sel.strip(), re.sub(r"\n", "", self.forced), sel)
        self.assertGreater(n, 10)
        self.assertIn("forced-color-adjust:none;background:CanvasText!important", self.forced)

    def test_the_current_page_and_tab_are_marked(self):
        for sel in ("nav .links a[aria-current=page]", "div.tabs a[aria-current=page]", "div.hub a[aria-current=page]"):
            self.assertRegex(self.forced, re.escape(sel) + r"[^{}]*\{border-color:Highlight\}")
        self.assertIn("nav .links a,nav .grp,div.tabs a,div.hub a{border-color:Canvas}", self.forced)
        rule = re.search(r"([^{}]*)\{forced-color-adjust:none\}", self.forced)[1]
        for sel in (".bar", ".dbar", ".lbar", ".vbar", ".sbar", ".rdot", ".adot"):
            self.assertIn(sel, rule.strip().split(","))

    def test_a_runs_dot_has_a_shape_of_its_own(self):
        for sel in ("a.rdot", "span.rdot.gone"):
            self.assertEqual(value(f"{sel}.rd-failed", "border-radius"), "1px")
            self.assertEqual(value(f"{sel}:is(.rd-findings,.rd-setup)", "background"), "transparent")
            self.assertIn("inset", value(f"{sel}:is(.rd-findings,.rd-setup)", "box-shadow"))

    def test_gray_words_on_amber_take_the_texts_color(self):
        self.assertEqual(value("table.cmp td.chg .pill.p-mut", "--c"), "var(--text)")

    def test_the_search_box_has_an_edge(self):
        self.assertEqual(value("header.top form.find input", "border-color"), "var(--btnb)")

        def lum(c):
            v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
            return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
        light = S._css_file("light/base.css")
        for text in (S._css_file("01-base.css"), light):
            tok = lambda k: re.search(rf"--{k}:(#[0-9a-f]{{6}})", text)[1]                 # noqa: E731, B023
            a, b = lum(tok("btnb")), lum(tok("side"))
            self.assertGreaterEqual((a + .05) / (b + .05), 3)

    def test_the_mark_on_more_is_solid(self):
        self.assertEqual(value("nav .pbar label.pmore>.n", "background", "(max-width:63.9375em)"), "var(--c)")


class Paper(unittest.TestCase):
    def test_paper_is_white_with_dark_words_and_marks(self):
        p = media_block("print")
        self.assertIn("nav,header.top,.toolbar>:not(h1),.toasts,form.bulk,form.filters,form.findbig,label.fxttl,body>footer{display:none!important}", p)
        own = dict(re.findall(r"(--[a-z0-9]+):([^;}]+)", p))
        pale = {"white", "silver", "darkgray", "transparent", "gray"}
        for k in ("--accent", "--sky", "--amber", "--x264", "--ok", "--warn", "--bad", "--link", "--other", "--mut", "--violet"):
            self.assertNotIn(own[k], pale, k)                       # words and marks that read on white
        self.assertEqual((own["--bg"], own["--surf"], own["--text"]), ("white", "white", "black"))
        self.assertRegex(p, r"html\[data-theme\]\[data-theme\]\{color-scheme:light;")       # a tick box prints white


class Sizes(unittest.TestCase):
    # the text sizes of the pages, and the small marks that aren't text to read: a sort arrow, a gauge's label, the
    # episode map's numbers and the count on the phone's bar, and a phone's words under a tool's icon
    TEXT = {"12", "13", "14", "16", "18", "20", "22", "24", "26", "28", "30", "40"}
    MARKS = {"8", "8.5", "9", "10", "10.5", "17", "19"}

    def test_no_text_size_between_the_steps(self):
        got = {}
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
            for v in re.findall(r"(?<![\w-])(?:font-size|font|--fs-\w+):([^;]*)", body):
                for x in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)px", v.split("/")[0]):
                    got.setdefault(x, sel.strip()[-70:])
        self.assertEqual({k: v for k, v in got.items() if k not in self.TEXT | self.MARKS}, {})
        self.assertIn("--fs-label:12px;--fs-meta:13px;--fs-body:14px", S.CSS)

    def test_a_tiles_name_is_not_spread(self):
        self.assertEqual(value("a.tile>span:first-child", "letter-spacing"), ".02em")

    def test_three_weights(self):
        got = set(re.findall(r"font-weight:([^;}!]+)", CSS)) | set(re.findall(r"(?<![\w-])font:(\d{3}) ", CSS))
        self.assertEqual({x for x in got if x.isdigit()} - {"400", "500", "600", "100"}, set())
        self.assertIn("b,strong,h3,h4,th,dt,legend{font-weight:600}", S.CSS)

    def test_a_button_is_600(self):
        for sels, d, _o in _rules(S.CSS):
            for sel in sels:
                if re.search(r"button(\.(pri|danger|amber|nav|sec|del|q|small|qk-width))?$|a\.btn(\.\w+)?$", sel):
                    self.assertNotEqual(d.get("font-weight", ("",))[0], "500", sel)

    def test_the_picked_filter_has_one_ring(self):
        for sel in ("div.qf>a[aria-current=page]", "div.qf>span.sdef"):
            self.assertEqual(value(sel, "box-shadow"), "0 0 0 1px var(--accent)")

    def test_a_cards_own_button_is_a_size_up(self):
        m = re.search(r"main section :is\(\.btnrow,[^{}]*\{\s*height:32px;padding:0 14px;font-size:13px\}", CSS)
        self.assertTrue(m)
        self.assertIn(":not(td *,li *)", m[0])                  # a row's button stays small
        # it wins over the small buttons' own rule
        small = [s for sels, d, _o in _rules(S.CSS) for s in sels if "height" in d and "button.small" in s]
        self.assertTrue(small)
        sel = m[0].split("{")[0]
        self.assertGreater(specificity(sel), max(specificity(s) for s in small))

    def test_above_the_first_card(self):
        self.assertEqual(value(".content p.pans:not(.zz):not(.zz)", "max-width"), "46em")
        self.assertEqual(value("table.usum", "background", "(min-width:47.5625em)"), "var(--surf)")


class Lists(unittest.TestCase):
    def test_storages_headings_stay(self):
        sel = "main table.hogs:has(>tbody>tr:nth-child(16))>tbody>tr:first-child:has(>th)>th"
        self.assertEqual(value("div.bx:has(>table.hogs>tbody>tr:nth-child(16))", "overflow", "(min-width:68.75em) and (min-height:37.5625em)"),
                         "visible")
        self.assertEqual(value(sel, "position", "(min-width:68.75em) and (min-height:37.5625em)"), "sticky")

    def test_the_update_card_has_a_heading_under_the_pages(self):
        h = S.after_update_html({"plan": True, "version": "9.9.9", "old": 0})
        self.assertIn("<h2>Updated to 9.9.9</h2>", h)

    def test_wanteds_fold_has_the_texts_color(self):
        self.assertEqual(value("details.wgm>summary", "color"), "var(--text)")
        self.assertTrue(css_has_rule("tr.grp:has(+tr.wgx)>td", "background"))


class Charts(unittest.TestCase):
    def ys(self, svg):
        return [float(p.split(",")[1]) for x in re.findall(r"<polyline[^>]*points='([^']*)'", svg) for p in x.split()]

    def test_a_small_change_looks_small(self):
        few = self.ys(S.spark_svg([1412, 1400], "x", key="cutoff"))
        all_ = self.ys(S.spark_svg([1412, 0], "x", key="cutoff"))
        self.assertLess(few[1] - few[0], 1)
        self.assertEqual(all_[1] - all_[0], 22)
        self.assertLess(self.ys(S.spark_svg([7.90e12, 7.88e12], "x", key="free"))[1] - 13, 1)
        self.assertEqual(self.ys(S.spark_svg([8e12, 1e12], "x", key="free")), [2, 24])      # a real move keeps its height

    def test_twelve_lines_twelve_pairs_of_color_and_dash(self):
        def win(classes, prop):
            best = None
            for sels, d, o in _rules(S.CSS):
                for s in sels:
                    m = re.fullmatch(r"(?:html\.js )?(?:\.tchart )?((?:\.[a-z0-9]+)+)", s)
                    if prop in d and m and set(m[1][1:].split(".")) <= classes and "tcl" in m[1]:
                        best = max(best or ((0,), 0, ""), (specificity(s), o, d[prop][0]))
            return best[2] if best else None
        pairs = [(win({"tcl", f"c{i % 6}"} | ({"d1"} if i > 5 else set()), "stroke"),
                  win({"tcl", f"c{i % 6}"} | ({"d1"} if i > 5 else set()), "stroke-dasharray")) for i in range(12)]
        self.assertEqual(len(set(pairs)), 12, pairs)
        self.assertEqual(pairs[6][0], "var(--x3)")             # its own color, not the first library's again


if __name__ == "__main__":
    unittest.main()
