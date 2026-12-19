"""1.0.8 package F1: the phone pass (To fix's first screen, row actions, sort pills, the Menu count, compact Recent
upgrades and Tasks), one empty-state line, long tables' sticky headers, Help's A-Z in view, and one hover and focus
rule set. The boxes themselves are checked by tools/layout_check.py; these check the markup and the rules.

About the CSS-string assertions in this file: they pin whole rules of the shipped stylesheet on purpose. They protect
against a rule being dropped or reworded by a merge or a later edit (the phone pass is only rules: no JavaScript),
and a failure here means "read the rule you changed", not "the layout is broken". The real guard of the layout is
tools/layout_check.py (Chrome, run before a release, and by test_layout_check where Chrome exists); when you
change a rule on purpose, update the string here after layout_check passes."""
import os, re, sys, unittest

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


def css():
    return S.css_bytes()[0].decode()


def nested_has(sheet):
    """selectors with a :has() inside another :has(): a browser drops the whole rule (the 1.0.8 sticky header did)"""
    found, i = [], 0
    while True:
        i = sheet.find(":has(", i)
        if i < 0:
            return found
        depth, j = 1, i + 5
        while j < len(sheet) and depth:
            if sheet.startswith(":has(", j):
                found.append(sheet[max(0, i - 40):j + 30])
            depth += {"(": 1, ")": -1}.get(sheet[j], 0)
            j += 1
        i = j


class MenuCount(unittest.TestCase):
    def test_count_link_beside_menu(self):
        h = S.menu_fix_count(87)
        self.assertIn("<a class='mfix bad' href='/fix'", h)
        self.assertIn(">87</span>", h)
        self.assertIn("87 problems to fix", h)
        self.assertEqual(S.menu_fix_count(0), "")
        self.assertEqual(S.menu_fix_count(None), "")

    def test_status_split_gives_the_color(self):
        h = S.menu_fix_count(None, {"fix_split": (0, 12)})
        self.assertIn("mfix warn", h)
        self.assertIn(">12</span>", h)
        self.assertIn("mfix bad", S.menu_fix_count(None, {"fix_split": (2, 3)}))

    def test_in_the_nav_before_the_menu_button(self):
        n = S.nav_html("/queue", 5)
        self.assertLess(n.index("class='mfix"), n.index("label for=navt class=mbtn"))
        self.assertNotIn("mfix", S.nav_html("/queue", 0))

    def test_shown_only_where_the_sidebar_folds(self):
        c = css()
        self.assertIn("nav a.mfix{display:none}", c)
        self.assertIn("@media (max-width:1023px){nav a.mfix{display:inline-flex", c)


class FixFirstScreen(unittest.TestCase):
    def test_tools_fold_wraps_filter_to_sort(self):
        st, h = get(DEMO.port, "/fix")
        self.assertEqual(st, 200)
        a, f = h.index("class=fxtt "), h.index("<div class=fxtools>")
        filt, sort_, sidx = h.index("<form class=filters"), h.index("fxsort"), h.index("class=sidx")
        self.assertLess(a, f)
        self.assertLess(f, filt)
        self.assertLess(filt, sort_)
        # the fold closes before the section pills: they stay on the first screen
        self.assertLess(h.index("</div>", sort_), sidx)
        self.assertNotIn("id=fxtt class=fxtt aria-label='Show the filter, sort and checks' checked", h)

    def test_open_while_filtered(self):
        st, h = get(DEMO.port, "/fix?tab=problems&q=zzz")
        self.assertEqual(st, 200)
        self.assertIn("aria-label='Show the filter, sort and checks' checked>", h)

    def test_label_only_on_a_phone(self):
        c = css()
        self.assertIn("label.fxttl{display:none}", c)
        # no tab stop on a wide screen, where its label is hidden
        self.assertIn("input.fxtt{display:none;", c)
        self.assertIn("@media (max-width:760px){input.fxtt{display:block}", c)
        self.assertIn("input.fxtt:not(:checked)~div.fxtools{display:none}", c)
        self.assertIn("input.fxtt:focus-visible+label.fxttl{outline", c)


class PhoneRules(unittest.TestCase):
    def test_more_keeps_its_line(self):
        self.assertIn("td.act .acts:has(>span.rmenu)>:not(span.rmenu){max-width:calc(100% - 92px);min-width:0}", css())

    def test_pills_wrap_not_clip(self):
        self.assertIn("@media (max-width:760px){div.qf,div.qf.sortp{flex-wrap:wrap;overflow-x:visible;", css())

    def test_toolbar_actions_readable(self):
        c = css()
        self.assertRegex(c, r"\.toolbar \.tb a,\.toolbar \.tb form\.tba>button\{flex-direction:row;[^}]*height:40px;"
                            r"[^}]*font-size:13px")

    def test_recent_and_tasks_compact(self):
        c = css()
        self.assertIn("#recent table.cards tr{display:flex", c)
        self.assertIn("#titles table.cards tr{display:flex", c)
        self.assertIn("table.tasks.cards tr:not(.grp)>td[data-label='Last run']{grid-column:1}", c)
        self.assertIn("table.tasks.cards tr:not(.grp)>td.took{display:none}", c)

    def test_wanted_zero_line_follows_the_phone_picker(self):
        st, h = get(DEMO.port, "/wanted")
        self.assertEqual(st, 200)
        self.assertLess(h.index("<form class=wsel"), h.index("class='mut wzero'"))
        self.assertLess(h.index(" id=missing"), h.index("class='mut wzero'"))   # review 3: under the list
        self.assertIn("form.wsel+p.wzero", css())
        # E36: the empty libraries said plainly, and the date column says which dates it holds
        self.assertIn("<p class='mut wzero'>No missing titles in ", h)
        self.assertNotIn("Nothing on this list in", h)
        self.assertIn(">release or air date</th>", h)


class EmptyStates(unittest.TestCase):
    def test_helper(self):
        self.assertEqual(S.empty_line("Nothing here."), "<p class='mut emptyl'>Nothing here.</p>")
        self.assertIn("emptyl ok", S.empty_line("All fine.", ok=True))
        c = css()
        self.assertIn(":is(p,div).emptyl{margin:8px 0;padding:10px 14px;border:1px dashed var(--line2)", c)

    def test_lists_use_it(self):
        self.assertIn("class='mut nomatch emptyl'", S.nothing_matches("x", "/fix"))
        h = S.render_notify_log([], {})
        self.assertIn("<p class='mut emptyl'>No notifications sent yet.", h)
        self.assertIn("<p class='mut emptyl'>None. Alerts that are always sent", h)

    def test_audit_lists_only_libraries_with_findings(self):
        a = {"file": "audit.json", "at": "2026-12-16T10:00:00", "libraries": {
            "radarr": {"protected": False, "misscored": 3}, "sonarr": {"protected": False, "misscored": 0},
            "radarr-kids": {"protected": False, "misscored": 0}, "radarr-4k": {"protected": True, "misscored": 0}}}
        h = S.render_status_audit(a)
        top, _, fold = h.partition("<details")
        self.assertIn("radarr: <a", top)
        self.assertNotIn("none mis-scored", top)
        self.assertIn("3 more libraries: sonarr and radarr-kids with none mis-scored, radarr-4k not checked", fold)
        self.assertIn("radarr-4k", fold)


class StickyAndIndex(unittest.TestCase):
    def test_long_tables_sticky_on_wide_screens(self):
        c = css()
        self.assertIn("section:has(tbody>tr:nth-child(16)):not(:has(th.act)){overflow:visible}", c)
        self.assertIn("main table:has(>tbody>tr:nth-child(16)):not(section:has(th.act) table):not(div.bx table)"
                      ">tbody>tr:first-child:has(>th)>th{position:sticky;", c)

    def test_help_letters_stay_in_view(self):
        c = css()
        self.assertIn("section#words>div.gaz{position:sticky;", c)
        st, h = get(DEMO.port, "/help")
        self.assertEqual(st, 200)
        self.assertIn("<div class='chips gaz'", h)

    def test_no_selector_nests_has(self):
        self.assertEqual(nested_has(css()), [])


class HoverFocus(unittest.TestCase):
    def test_one_focus_rule_set(self):
        c = css()
        self.assertIn(":where(a[href],button,summary,select,textarea,input:not([type=hidden]),label[for],"
                      "[tabindex]:not([tabindex='-1'])):focus-visible{outline:2px solid var(--focus);"
                      "outline-offset:2px}", c)

    def test_controls_have_a_hover(self):
        c = css()
        self.assertIn("select:not([disabled]):hover", c)
        self.assertIn("details>summary:hover,details>summary:hover :is(h2,h3,b){color:var(--hi)}", c)
        self.assertIn("nav a.brand:hover{", c)

    def test_focus_color_contrast_on_dark(self):
        # --focus on the page and on a card, at least 3:1 (WCAG 1.4.11)
        def lum(hx):
            r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5))
            f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4  # noqa: E731
            return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
        root = css()[css().index(":root{"):]
        root = root[:root.index("}")]
        val = lambda k: re.search(r"--" + k + r":(#[0-9a-f]{6})", root).group(1)  # noqa: E731
        for bg in ("bg", "surf", "surf2"):
            a, b = sorted((lum(val("focus")), lum(val(bg))), reverse=True)
            self.assertGreaterEqual((a + 0.05) / (b + 0.05), 3.0, bg)


if __name__ == "__main__":
    unittest.main()
