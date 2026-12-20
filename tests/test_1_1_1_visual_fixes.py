"""1.1.1 overnight visual fixes. (1) The long lists' toolbar (power-virt.mjs: the row count and Show every row) has its
own class, not .vbar, the 4px size bar whose span is --w% wide: under .vbar the count squeezed to one letter a line
and the toolbar sat over the first row, and Show every row showed though hidden. (2) Preferences' ladder and lists take
the phone card layout, so a rank's Place select and button stay on a phone's screen. Offline.
Run: python3 -m unittest tests.test_1_1_1_visual_fixes -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class LongListToolbar(unittest.TestCase):
    def test_toolbar_is_not_the_size_bar(self):
        js = read("ui", "js", "lib", "power-virt.mjs")
        names = re.findall(r'bar\.className = "([^"]+)"', js)
        self.assertEqual(names, ["vlbar"])
        # the size bar keeps its own class and size, and nothing else in the page script takes .vbar
        self.assertIn(".vbar{display:block;height:4px", S.CSS)
        for root, _, files in os.walk(os.path.join(ROOT, "ui", "js", "lib")):
            for n in files:
                if n.endswith(".mjs"):
                    self.assertNotRegex(read("ui", "js", "lib", n), r'["\s]vbar["\s]', n)

    def test_toolbar_rules(self):
        css = read("ui", "css", "19-js-power.css")
        self.assertIn("html.js .vlbar{display:flex", css)
        self.assertNotRegex(css, r"html\.js \.vbar\b")
        # button.small's display (01-base.css) would beat the browser's own [hidden]
        self.assertIn("html.js .vlbar [hidden]{display:none}", css)


class PreferencesOnAPhone(unittest.TestCase):
    def test_ladder_and_lists_are_cards(self):
        for cls in ("prefl", "prefc"):
            h = S.cardify(f"<table class={cls}><tr><th>rank, best first</th><th>your choice</th>"
                          "<th class=act><span class=sr>Actions</span></th></tr>"
                          "<tr><td><b>SEV</b></td><td>as shipped</td><td class=act><form class='inline rkplace'>"
                          "<select name=place></select><button class=small>Place</button></form></td></tr>"
                          "<tr class=prefcut><td colspan=3><b>Upgrades stop here.</b></td></tr></table>")
            self.assertIn(f"<table class='cards {cls}'>", h)
            self.assertIn("data-label='Your choice'", h)
            self.assertIn("<td data-span colspan=3>", h)          # the until line: full width, no label
            self.assertNotIn("Sort:", h)                          # nothing on the ladder sorts

    def test_place_form_full_width_on_a_phone(self):
        css = read("ui", "css", "40-preferences.css")
        self.assertIn("table.prefl td.act form.rkplace select{max-width:none}", css)
        self.assertIn("table.prefl td.act form.rkplace{display:flex", css)


if __name__ == "__main__":
    unittest.main()
