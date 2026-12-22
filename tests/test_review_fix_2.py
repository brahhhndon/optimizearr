"""1.1.0 screenshot review, second fix group (B8-B13, D26, D28): the theme switch's own icon and word, Trends' chart
key and axes, Settings naming this browser's own theme, Jump to's words, What if's one name and folded notes,
Organize's rank links and cutoff lines, the recommended tick on Changes, and the light theme's edges.
The script's arithmetic is in dev/js/test (power-calc.test.mjs, theme.test.mjs).
Run: python3 -m unittest tests.test_review_fix_2 -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_power_features as PF  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402
from _scripts import assert_scripts_ok  # noqa: E402


def js(name):
    return _testenv.read(os.path.join(ROOT, "ui", "js", "lib", name))


def css(name):
    return _testenv.read(os.path.join(ROOT, "ui", "css", name))


class ThemeSwitch(unittest.TestCase):
    """B8: a distinct theme icon for each state (never Changes' sliders) and a short word beside it on a wide screen"""

    def test_each_state_has_its_own_icon_and_settings_is_not_the_sliders(self):
        icons = {t: S.ui_icon_svg(f"theme-{t}") for t in ("dark", "light", "auto", "settings")}
        self.assertEqual(len(set(icons.values())), 4)
        self.assertNotEqual(icons["settings"], S.ui_icon_svg("changes"))
        self.assertNotIn(b"M4 7h9M17 7h3", icons["settings"])          # the old sliders glyph

    def test_the_short_word_is_the_state_now(self):
        # review 2 (9): the words name a theme, never a bare "Settings" two icons from the Settings gear
        for now, word in (("dark", "Theme: Dark"), ("light", "Theme: Light"), ("auto", "Theme: Auto"),
                          ("settings", "Theme: from Settings")):
            self.assertIn(f"<span class=thw>{word}</span></button></form>", S.theme_switch_html(now))
        self.assertIn("<span class=thw>Theme: Dark (Settings)</span>", S.theme_switch_html("settings", "/", "dark"))
        self.assertIn("<span class=thw>Theme: Light</span>", S.theme_switch_html("light", "/", "dark"))
        self.assertEqual(S.THEME_SHORT, {"dark": "Theme: Dark", "light": "Theme: Light", "auto": "Theme: Auto",
                                         "settings": "Theme: from Settings"})
        mod = js("quick-theme.mjs")
        for k, v in S.THEME_SHORT.items():
            self.assertIn(f'  {k}: "{v}",', mod)                                # the same words both sides
        self.assertIn("return `${THEME_SHORT[settingsTheme]} (Settings)`;", mod)
        self.assertIn("setText(short, themeShort(want, settings));", mod)

    def test_the_switch_is_an_icon_at_every_width(self):
        # live review core-18 (the owner's call 2026-12-21): an icon button with a hover label at every width
        c = css("22-review-features.css")
        self.assertIn("header.top .hl form.thm>button.thm>span.thw{display:none}", c)
        self.assertNotRegex(S.CSS, r"span\.thw\{[^}]*display:inline")
        self.assertNotRegex(S.CSS, r"button\.thm\{[^}]*width:auto")
        h = S.theme_switch_html("settings", "/", "dark")
        self.assertIn("title='Theme: Settings&#x27; theme. Switch to light (this browser only)'", h)
        self.assertIn("aria-label='Theme: Settings&#x27; theme. Switch to light (this browser only)'", h)
        self.assertIn("<form class=thm method=post", h)                    # still a form: works with script off
        # the phone keeps its 40 px icon (the owner's answer): the 760 px rules of 20-header-theme.css still apply
        self.assertIn("header.top .hl form.thm>button.thm{display:flex;width:40px;height:40px;", S.CSS)


class SettingsTheme(VR.Base):
    """B10: Settings → General names this browser's own theme (its cookie) under the Theme field"""

    def test_the_note(self):
        self.assertEqual(S.theme_cookie_note(None), "")
        self.assertEqual(S.theme_cookie_note("neon"), "")
        n = S.theme_cookie_note("light")
        self.assertIn("This browser uses its own theme: <b>Light</b>, from the switch in the header.", n)
        self.assertIn("press that switch until it shows (Settings)", n)
        self.assertIn("<b>Auto (follow the browser)</b>", S.theme_cookie_note("auto"))

    def test_the_general_tab_says_it_only_with_the_cookie(self):
        self.go()
        ck = self.set_password()
        page = self.req("GET", "/settings?tab=general", self.html(ck))[1].decode()
        self.assertIn("<select name=ui_theme>", page)
        self.assertNotIn("This browser uses its own theme", page)
        light = {"Cookie": ck["Cookie"] + "; oa_theme=light"}
        page = self.req("GET", "/settings?tab=general", self.html(light))[1].decode()
        field = page[page.index("<select name=ui_theme>"):]
        field = field[:field.index("</label>")]
        self.assertIn("This browser uses its own theme: <b>Light</b>", field)


class JumpTo(unittest.TestCase):
    """B11: with script the box says it jumps, with a "/" hint; script off keeps the words for what it does then"""

    def test_script_off_words_stay(self):
        self.assertIn("placeholder='Jump to a page or title'", S.page("Status", ""))

    def test_script_words_and_the_key_hint(self):
        mod = js("power-jump.mjs")
        self.assertIn('const JUMP_WORDS = "Jump to a page or title";', mod)
        self.assertIn('const JUMP_WORDS_SHORT = "Jump to";', mod)
        self.assertIn('hint.className = "jumpk";', mod)
        c = css("22-review-features.css")
        self.assertIn("html.js header.top form.find kbd.jumpk{display:none}", c)
        self.assertIn("input:is(:focus,:not(:placeholder-shown))+kbd.jumpk{display:none}", c)

    def test_help_points_to_the_keys(self):
        h = S.render_help()
        start = h[h.index("<section id=start>"):]
        start = start[:start.index("</section>")]
        self.assertIn("<b>Keys:</b> press <kbd>?</kbd> on any page for the list of keys", start)
        self.assertIn("<kbd>/</kbd> goes to the box at the top", start)


class TrendsChart(unittest.TestCase):
    """B9: the chart's key, axes and caption, all drawn by script (the table without script is unchanged)"""

    def test_the_chart_parts(self):
        mod = js("power-trends.mjs")
        self.assertIn('preserveAspectRatio: "none"', mod)       # the card's full width, no inset
        for part in ('"tcplot"', '"tcy mut"', '"tcx mut"', '"tccap"', '"tcsw"', "sameLines(shown)", "chartRange("):
            self.assertIn(part, mod)
        self.assertNotIn("Range ${", mod)                          # the old caption
        c = css("22-review-features.css")
        for i in range(1, 6):
            self.assertRegex(c, rf"html\.js \.tchart \.tcl\.c{i}\{{stroke-dasharray:[0-9 ]+\}}")
        self.assertIn("html.js .tchart .tcsvg{grid-column:2;grid-row:1;width:100%;height:200px;max-height:none}", c)


class WhatIf(unittest.TestCase):
    """B12: one name (What if, Show) on both tabs, the notes folded, the studio note once, an example answer"""

    def test_the_tab_folds_its_notes(self):
        h = S.whatif_form(["t1"], "", "", "", by_lib=[("radarr", ["t1"])], libs=["radarr", "sonarr"])
        self.assertIn("<button>Show</button>", h)
        self.assertIn(S.WHATIF_EXAMPLE, h)
        lead, fold = h.split("<details class=hmore><summary>More about this</summary>", 1)
        self.assertIn("It only reads: nothing is changed.", lead)
        for note in ("A library here is one whole Radarr or Sonarr", "To move the group in one library only",
                     "can't be picked here", "New groups the jobs found"):
            self.assertNotIn(note, lead)
            self.assertIn(note, fold)
        self.assertEqual(h.count("A library here is one whole Radarr or Sonarr"), 1)

    def test_an_answer_page_has_no_example(self):
        self.assertNotIn(S.WHATIF_EXAMPLE, S.whatif_form(["t1"], "G", "t1", example=False))

    def test_the_ranks_card_has_the_same_name(self):
        h = S.whatif_preview_html(["t1"], None, "radarr", ["radarr"])
        self.assertIn("<h2>What if</h2>", h)
        self.assertIn("<button>Show</button>", h)
        self.assertNotIn("Preview", h)
        self.assertIn("the server's example answer", js("power-whatif.mjs"))


class Organize(unittest.TestCase):
    """B13: a rank's name is the link to its groups (no link on every row), the Place fold is script's, and each
    cutoff line is drawn once across the row"""

    view = PF.Marks.view

    def test_rank_name_is_the_link(self):
        h = S.render_organizer(self.view())
        self.assertNotIn("Its groups on Ranks →", h)
        self.assertIn("<a class=rkn href='/tiers?lib=radarr&amp;q=x265%20Prof' title='Its groups on Ranks'><b>Prof</b></a>",
                      h)
        self.assertIn("A rank&#x27;s name opens its groups on Ranks.", h)
        # without script every movable row keeps its list and its Place button as drawn
        self.assertEqual(h.count("<button class=small aria-label='Stage the place of"), 2)
        assert_scripts_ok(self, S.page("Organize ranks", h))

    def test_place_folds_with_script_only(self):
        mod = js("power-rank.mjs")
        self.assertIn('setText(t, "Place ▾");', mod)
        self.assertIn("openPlace(d.row);", mod)               # a drop opens the list with the place it picked
        c = css("22-review-features.css")
        self.assertIn("html.js section.organize form.lgpick.folded{display:none}", c)
        self.assertIn("section.organize tr.cutrow>td{border-top-color:transparent;", c)


class RecommendedTick(unittest.TestCase):
    """D26 (round 2): the recommended choice says "(recommended)" in its words, never a ✓ (it reads as already picked)"""

    def test_tick(self):
        h = S.fmtkeep_buttons("radarr", "X", "decide", ["keep", "zero"], first="keep")
        self.assertIn(">Keep it scored as it is</button><span class=fkrecb>(recommended)</span>", h)
        self.assertIn(">Stop scoring it</button>", h)
        self.assertEqual(h.count("<span class=fkrecb>(recommended)</span>"), 1)
        self.assertNotIn("✓", h)
        self.assertNotIn("fkrecb", S.fmtkeep_buttons("radarr", "X", "decide", ["keep", "zero"]))


class LightTheme(unittest.TestCase):
    """D28: card edges about 1.5:1 in light, off bulk buttons readable, the selected segment marked"""

    def test_rules(self):
        self.assertIn("html[data-theme=light]{--edge:#c3cbd4}", S.CSS)
        self.assertIn(":where(html[data-theme=light]) section,:where(html[data-theme=light]) a.tile,"
                      ":where(html[data-theme=light]) .wtiles>div{border-color:var(--edge)}", S.CSS)
        c = css("22-review-features.css")
        self.assertIn("form.bulk.stick button:not(.whole):not(.zz)", c)
        self.assertIn("div.qf>a[aria-current=page]{box-shadow:0 0 0 1px var(--btnb),inset 0 -3px 0 var(--accent)", c)

    def test_edge_contrast(self):
        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        page = re.search(r"html\[data-theme=light\]\{color-scheme:light;.*?--bg:(#[0-9a-f]{6})", S.CSS, re.S).group(1)
        a, b = lum("#c3cbd4"), lum(page)
        self.assertGreaterEqual((max(a, b) + 0.05) / (min(a, b) + 0.05), 1.5)


if __name__ == "__main__":
    unittest.main()
