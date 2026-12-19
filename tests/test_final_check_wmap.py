"""final check (2026-12-19): the formats map's one-profile score line may wrap before its profile's name"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402


class WizMapLine(unittest.TestCase):
    def test_profile_name_may_wrap(self):
        self.assertEqual(S.wiz_map_line_html("2,150 in 1 of 4 profiles (1080p)"),
                         "<span class=wsl>2,150 in 1 of 4 profiles</span> (1080p)")

    def test_other_lines_stay_whole_and_escaped(self):
        self.assertEqual(S.wiz_map_line_html("HD-1080p: 100 → 0"), "<span class=wsl>HD-1080p: 100 → 0</span>")
        self.assertEqual(S.wiz_map_line_html("<b> (x)"), "<span class=wsl>&lt;b&gt; (x)</span>")

    def test_css_lets_the_column_wrap_only_between_parts(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "ui", "css", "38-review8.css")) as fh:
            css = fh.read()
        self.assertIn("table.wmap span.wsl{white-space:nowrap}", css)


if __name__ == "__main__":
    unittest.main()
