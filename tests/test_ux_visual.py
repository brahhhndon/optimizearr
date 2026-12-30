"""The UX review's visual and accessibility pass: the keyboard Menu on a phone, phone wrapping, pill contrast,
outline labels for categories, the button hierarchy, row actions, landmarks, confirm cards, table roles, the
auto-refresh control. Offline.
Run: python3 -m unittest tests.test_ux_visual -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


BASE = S.CSS.split("@media (prefers-color-scheme:light){", 1)[0]


class Css(unittest.TestCase):
    def test_pill_fills_pass_aa_with_white(self):
        # Ink & Arc: status pills are tinted (test_ink_arc checks their ratio); a solid fill takes --onfill text
        self.assertIn("color:var(--onfill)", BASE)
        self.assertIn("--onfill:#04130b", BASE)

    def test_field_and_button_outlines_3_to_1(self):
        self.assertIn("--inb:#66778a", BASE)                  # 1.1.10: lighter, 3 to 1 in an open Ladder row too
        self.assertIn("--btnb:#5b6b7c", BASE)
        self.assertGreaterEqual(contrast("#66778a", "#151c24"), 3)
        self.assertGreaterEqual(contrast("#5b6b7c", "#151c24"), 3)
        self.assertGreaterEqual(contrast("#7b8794", "#ffffff"), 3)

    def test_menu_toggle_reachable_by_keyboard_on_a_phone(self):
        # the sidebar folds into the Menu below 1024 px (phones and tablets)
        phone = BASE.split("@media (max-width:63.9375em){body{padding-left:0}", 1)[1]
        self.assertIn("nav input.mtog{display:block;position:absolute;opacity:0", phone)
        self.assertIn("nav input.mtog:focus-visible+label.mbtn{outline:2px solid var(--sidefocus)", BASE)

    def test_phone_wrapping_keeps_columns(self):
        self.assertIn("main{overflow-wrap:break-word}", BASE)
        self.assertNotIn("main{overflow-wrap:anywhere}", BASE)
        self.assertIn("th{word-break:keep-all;overflow-wrap:normal}", BASE)

    def test_hidden_text_cannot_widen_the_page(self):
        # an absolutely placed hidden label inside a scrolling table escaped it and widened a phone's page
        self.assertIn(".sr{position:absolute;left:0;", BASE)

    def test_filters_and_frow_buttons_are_secondary(self):
        self.assertIn("form:not(.inline):not(.find):not(.filters):not(.frow)>button,section.empty button{background:"
                      "var(--pri)", BASE)

    def test_focus_rings(self):
        self.assertIn("input:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid var(--link)",
                      BASE)
        self.assertIn("nav a:focus-visible,nav summary:focus-visible{outline-offset:-2px}", BASE)
        self.assertNotIn("outline:2px solid var(--accent)", BASE)

    def test_one_tab_style(self):
        self.assertIn("div.hub a[aria-current=page]{color:var(--hi);border-bottom-color:var(--accent)}", BASE)

    def test_light_sidebar_matches_header(self):
        light = S.CSS.split("html[data-theme=light]{", 1)[1]
        self.assertIn("--head:#10171f;--side:#10171f", light)         # the ink band in both themes


class Markup(unittest.TestCase):
    def setUp(self):
        self.auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = self.auth

    def test_landmarks_and_skip_target(self):
        h = S.page("Queue", "<p>x</p>")
        self.assertLess(h.index("<header class=top>"), h.index("<main id=main tabindex=-1>"))
        self.assertIn("<main id=main tabindex=-1><div class=toolbar><h1>Queue</h1>", h)
        self.assertLess(h.index("</main>"), h.index("<footer>"))

    def test_fix_library_picker_is_a_filter_form(self):
        f = S.fix_lib_picker({"radarr": {}, "sonarr": {}}, "", "", "problems")
        self.assertIn("<form class=filters method=get action='/fix'>", f)
        self.assertIn("<label class=sr for=flib>Library</label><select id=flib name=lib>", f)
        self.assertIn("<input type=search id=fq name=q", f)

    def test_category_labels_are_outlines_and_counts_color_only_when_not_zero(self):
        self.assertEqual(S.codec_pill("x265"), "<span class='pill lab c265'>x265</span>")
        self.assertEqual(S.codec_pill("x264"), "<span class='pill lab c264'>x264</span>")
        self.assertEqual(S.score_pill(-50), "<span class='pill lab sneg'>-50</span>")
        self.assertEqual(S.tone_n(0, "down", "bad"), "<b>0 down</b>")
        self.assertEqual(S.tone_n(3, "down", "bad"), "<b class=bad>3 down</b>")

    def test_queue_state_pill(self):
        self.assertEqual(S.queue_state_html("would go", {"act": True}), "<span class='pill p-bad'>would go</span>")
        self.assertEqual(S.queue_state_html("kept; kept in the client: x", {}),
                         "<span class='pill p-mut'>kept</span><div class=mut>kept in the client: x</div>")
        self.assertIn("p-bad", S.queue_state_html("could not remove: x", {"error": "x"}))
        self.assertIn("<colgroup class=qcols>", S.render_queue(
            {"rows": [{"instance": "radarr", "title": "Q", "category": "stalled"}]}, "report only", "cmd"))

    def test_fix_row_actions_past_two_fold_under_more(self):
        i = {"area": "broken", "what": "Heat", "acts": [{"do": "search", "label": "Search"},
                                                         {"do": "refresh", "label": "Refresh"}],
             "link": "/mismatches", "ext": [("Docs", "https://example.invalid/x")]}
        out = S.fix_actions(i, back="/fix")
        self.assertIn("class=rmb aria-hidden=true>More</label>", out)
        self.assertLess(out.index(">Search</button>"), out.index("rmenu"))
        one = S.fix_actions(dict(i, acts=i["acts"][:1], link=None, ext=[]), back="/fix")
        self.assertNotIn("rmenu", one)                                     # a lone action: no menu

    def test_tick_boxes_named_after_their_row(self):
        self.assertIn("aria-label='Select Heat for Hide selected'", S.hide_cb("x", title="Heat"))
        self.assertIn("aria-label='Select Heat for staging'",
                      S.bulk_cb("bulk", {"radarr": {}}, "radarr", 5, title="Heat"))

    def test_icon_buttons_named_per_row_with_a_word_for_phones(self):
        h = S.icon_btn_html("Open in Radarr ↗", "open", "", "Heat")
        self.assertIn("aria-label='Open in Radarr ↗: Heat' data-l='Open in Radarr ↗'", h)
        self.assertIn("button.ib::after,a.ib::after{content:attr(data-l)", BASE)

    def test_color_is_not_the_only_sign_in_the_matrix(self):
        rep = {"instances": {
            n: {"app": "radarr", "ui": "", "matrix": {"downloadPropersAndRepacks": v}}
            for n, v in (("a", "doNotPrefer"), ("b", "doNotPrefer"), ("c", "preferAndUpgrade"))}}
        h = S.render_matrix(rep)
        self.assertIn("<span aria-hidden=true>≠ </span><span class=sr>differs: </span>", h)

    def test_empty_action_heading_has_a_name(self):
        h = S.render_queue({"rows": [{"instance": "radarr", "title": "Q", "category": "stalled"}]}, "r", "c")
        self.assertIn("<th class=act><span class=sr>Actions</span></th>", h)
        self.assertNotIn("<th class=act></th>", h)

    def test_wbr_path(self):
        # review5-crowding: one break helper (wrap_path): after "/" and a name's dots, the -GROUP suffix whole
        self.assertEqual(S.wbr_path("/a/b.c-d<"), "/<wbr>a/<wbr>b.<wbr>c-d&lt;")
        self.assertEqual(S.wbr_path("m/F.2009.x264-NTb.mkv"), "m/<wbr>F.<wbr>2009.<wbr>x264<span class=nwg>-NTb.mkv</span>")


class Response(unittest.TestCase):
    def test_table_roles(self):
        h = S.table_roles("<table class=cards><tr class=x><th>a</th><th class=num>b</th></tr>"
                          "<tr id=r><td data-label='a'>1</td><td>2</td></tr></table><table><tr><td>z</td></tr></table>")
        self.assertIn("<table class=cards role=table><tr role=row class=x><th role=columnheader scope=col>a</th>"
                      "<th role=columnheader scope=col class=num>b</th></tr><tr role=row id=r><td role=cell "
                      "data-label='a'>1</td><td role=cell>2</td></tr></table><table><tr><td>z</td></tr></table>", h)

    def test_table_roles_for_a_cards_table_with_more_classes(self):
        h = S.table_roles("<table class='cards hogs'><tr><th>a</th></tr><tr><td>1</td></tr></table>")
        self.assertEqual(h, "<table class='cards hogs' role=table><tr role=row><th role=columnheader scope=col>a</th>"
                            "</tr><tr role=row><td role=cell>1</td></tr></table>")
        # a table holding a nested table is left as it is
        nested = "<table class='cards fmttab'><tr><td><table><tr><td>x</td></tr></table></td></tr></table>"
        self.assertEqual(S.table_roles(nested), nested)

    def test_refresh_control(self):
        body = "<head><meta http-equiv=refresh content=15></head><h1>Tasks</h1>"
        h = S.refresh_control(body, "/system/tasks", "job=sweep")
        self.assertIn("<h1>Tasks</h1><a class=norefresh href='/system/tasks?job=sweep&amp;norefresh=1'>"
                      "Stop auto-refresh</a>", h)
        off = S.refresh_control(body, "/system/tasks", "job=sweep&norefresh=1")
        self.assertNotIn("http-equiv=refresh", off)
        self.assertEqual(S.refresh_control(body, "/system/tasks", "norefresh=yes").count("Stop auto-refresh"), 1)
        self.assertEqual(S.refresh_control(body, "/x'><script>", ""), body)        # not a plain path: left alone
        self.assertEqual(S.refresh_control("<h1>x</h1>", "/", ""), "<h1>x</h1>")   # no reload, no link


class Confirm(unittest.TestCase):
    def test_section_with_one_heading(self):
        h = S.render_confirm("Confirm", "<h2>Remove X?</h2><p>b</p>", "/act", {"do": "queue-remove"}, "Remove it",
                             "/queue", danger=True)
        self.assertIn("<section class='dlg dlg-bad' aria-labelledby=dlg-h><h2 class=dlg-h id=dlg-h>Remove X?</h2>", h)
        # shown once in the page: the card heading, not the body again (and once more as the browser tab's title)
        self.assertEqual(h.split("</head>", 1)[1].count("Remove X?"), 1)
        self.assertNotIn("role=dialog", h)


if __name__ == "__main__":
    unittest.main()
