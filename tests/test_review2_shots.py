"""1.1.0 screenshot review, round 2 (B1, B3, B4, B7, B8). B1: the Trends chart's key names only lines it draws (a
library with no data is said once, never drawn as 0), its toggles show on and off apart, its middle grid line has a
value and no two lines are green. B4: the sticky page head is opaque. B7/B8: the README shots are taken with the page
script started, without a scroll bar's gutter, with what they show clear of the sticky head. The arithmetic is tested
in dev/js/test/power-calc.test.mjs; the rules are checked here, the look in a browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS_NAME = "24-review2-shots.css"
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", CSS_NAME))
TRENDS = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "power-trends.mjs"))
CALC = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "power-calc.mjs"))
MAKE = _testenv.read(os.path.join(ROOT, "docs", "screenshots", "make.py"))


class Stylesheet(unittest.TestCase):
    def test_the_file_is_in_the_stylesheet(self):
        self.assertIn(CSS_NAME, S.css_files())
        # after the frosted strip's and the chart's own rules, so its rules win
        files = S.css_files()
        self.assertGreater(files.index(CSS_NAME), files.index("22-review-features.css"))

    def test_the_page_head_is_opaque(self):
        self.assertIn(".toolbar{background:var(--tool);-webkit-backdrop-filter:none;backdrop-filter:none}", CSS)
        # --tool is a solid color in both themes
        base = _testenv.read(os.path.join(ROOT, "ui", "css", "01-base.css"))
        light = _testenv.read(os.path.join(ROOT, "ui", "css", "light", "base.css"))
        for text in (base, light):
            self.assertRegex(text, r"--tool:#[0-9a-fA-F]{6}\b")

    def test_sidebar_group_names_stay_on_one_line(self):
        self.assertIn("nav summary.gp{white-space:nowrap}", CSS)

    def test_trends_toggles_on_and_off_differ(self):
        self.assertIn("html.js .tchart .tcbar>button[aria-pressed=true]{opacity:1;background:", CSS)
        self.assertRegex(CSS, r"html\.js \.tchart \.tcbar>button\[aria-pressed=false\]\{[^}]*border-style:dashed")
        self.assertIn("html.js .tchart .tcbar>button.tcleg[aria-pressed=false] svg.tcsw{opacity:.3}", CSS)

    def test_no_second_green_line(self):
        # c0 is the accent green; c3 was --ok, a second green: now the link blue with its own dashes (violet stays
        # out of the page since B2), defined in both themes
        self.assertIn("html.js .tcl.c3,html.js .tcleg.c3{stroke:var(--link);border-left-color:var(--link)}"
                      "html.js .tcl.c3{stroke-dasharray:12 3 2 3}", CSS)
        self.assertIn("--link:", _testenv.read(os.path.join(ROOT, "ui", "css", "light", "base.css")))

    def test_space_hogs_fits_its_card(self):
        self.assertIn("@media (min-width:1280px){table.hogs td:first-child .mut.hp:not([open]){max-width:34ch}}", CSS)

    def test_the_dragged_row_is_lifted_not_dimmed(self):
        self.assertRegex(CSS, r"html\.js \.organize tr\.dragging\{opacity:1;[^}]*outline:2px solid var\(--accent\)")


class TrendsKey(unittest.TestCase):
    def test_the_key_follows_the_series_shown(self):
        self.assertIn("const key = chartKey(lines, kind, pageLibs);", TRENDS)
        self.assertIn("b.hidden = !key.drawn.includes(lib);", TRENDS)
        self.assertIn("No data yet: ${andList(key.none)}.", TRENDS)
        # the table's libraries, so one with no line for a series is named
        self.assertIn('table.querySelectorAll("tr[data-lib]")', TRENDS)

    def test_the_middle_grid_line_has_a_value(self):
        self.assertIn("yAxis.append(yHi, yMid, yLo);", TRENDS)
        self.assertIn("valueText(midValue(lo, hi), kind)", TRENDS)

    def test_every_library_is_the_one_share_line(self):
        self.assertIn('export const EVERY_LIBRARY = "every library";', CALC)
        self.assertIn("|| EVERY_LIBRARY,", TRENDS)


class Screenshots(unittest.TestCase):
    def test_every_shot_waits_for_the_page_script(self):
        # review 4 (A5): the phone shot too, emulated as a phone, not a 390 px iframe with a scroll bar strip
        self.assertIn("sizes = shoot_driven(port, out, path, h, w, steps, tries)", MAKE)
        self.assertNotIn("__phone", MAKE)
        self.assertNotIn("--screenshot=", MAKE)
        self.assertIn('raise RuntimeError(f"{path}: the page script did not start")', MAKE)

    def test_no_scroll_bar_gutter_in_a_shot(self):
        self.assertIn("document.documentElement.style.scrollbarGutter = 'auto'", MAKE)

    def test_the_capture_is_a_clip_of_the_window(self):
        # a plain capture moved the pointer: the hover's readout and the drag ended before the picture
        self.assertRegex(MAKE, r'clip = \{"x": sx, "y": sy, "width": w, "height": h, "scale": 1\}')
        self.assertIn('{"format": "png", "clip": clip}', MAKE)

    def test_a_scrolled_shot_starts_below_the_sticky_head(self):
        self.assertIn("main>.toolbar", MAKE)
        self.assertIn("if (gap < 0) window.scrollBy(0, gap);", MAKE)

    def test_storage_shot_shows_its_buttons(self):
        m = re.search(r'\("storage\.png", "([^"]+)"', MAKE)
        self.assertEqual(m.group(1), "/storage?show=holdouts&lib=sonarr&sort=gbh&dir=desc")


if __name__ == "__main__":
    unittest.main()
