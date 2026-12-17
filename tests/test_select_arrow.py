"""1.0.9: a dropdown's arrow is drawn by the page, 12px in from the right edge (the browser's own sat against it).

Two gradient halves of a small triangle in currentColor, so it follows the theme's text color, with no image: the CSP
stays img-src 'self'. The rule is !important on the padding and the background longhands, so compact action rows and
:user-invalid (which reset padding and background) keep it. A list box (multiple, size) and forced colors keep the
browser's own look. Offline."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _csscheck import _norm, _rules  # noqa: E402

SEL = "select:not([multiple]):not([size])"
LONGHANDS = ("padding-right", "background-image", "background-position", "background-size", "background-repeat")


def decls(sel, media=None):
    """the declarations of the last rule written for exactly sel ({} when none)"""
    hit = {}
    for sels, d, _ in _rules(S.CSS, media):
        if _norm(sel) in sels:
            hit = d
    return hit


class SelectArrow(unittest.TestCase):
    def test_the_arrow_is_drawn_twelve_px_in(self):
        d = decls(SEL)
        self.assertEqual(d["appearance"], ("none", False))
        self.assertEqual(d["-webkit-appearance"], ("none", False))
        self.assertEqual(d["padding-right"], ("34px", True))
        self.assertEqual(d["background-position"], ("calc(100% - 17px) 50%,calc(100% - 12px) 50%", True))
        self.assertEqual(d["background-size"], ("5px 5px,5px 5px", True))
        self.assertEqual(d["background-repeat"], ("no-repeat", True))
        img = d["background-image"][0]
        self.assertEqual(img.count("linear-gradient("), 2)
        self.assertEqual(img.count("currentColor"), 2)              # the text's color, in both themes
        self.assertNotIn("url(", img)

    def test_every_longhand_is_important(self):
        # compact rows (padding:2px 8px), form.inline.small (2px 6px) and :user-invalid (background:...) come later
        # or are more specific; !important is what keeps the arrow and its room there
        d = decls(SEL)
        for p in LONGHANDS:
            self.assertTrue(d[p][1], p)

    def test_no_other_rule_overrides_it(self):
        for sels, d, _ in _rules(S.CSS):
            if _norm(SEL) in sels:
                continue
            for p in LONGHANDS + ("background",):
                if p in d and d[p][1]:
                    self.assertFalse(any("select" in s for s in sels), (sels, p))

    def test_the_compact_row_padding_loses(self):
        compact = (":is(.acts,.ssn-acts,.revnav,form.bulk,td.act) :is(input:not([type=checkbox]):not([type=radio])"
                   ":not([type=hidden]),select)")
        self.assertEqual(decls(compact)["padding"], ("2px 8px", False))      # a shorthand, not important ...
        self.assertTrue(decls(SEL)["padding-right"][1])                       # ... so padding-right:34px!important wins

    def test_list_boxes_and_forced_colors_keep_the_browsers_look(self):
        self.assertNotIn("select{padding-right:24px}", S.CSS)                 # the old rule is gone
        self.assertNotRegex(S.CSS, r"(?:^|[},\n])select\{")                    # no rule for every select, list boxes too
        f = decls(SEL, "(forced-colors:active)")
        self.assertEqual(f["appearance"], ("auto", False))
        self.assertEqual(f["background-image"], ("none", True))

    def test_the_csp_needs_no_data_images(self):
        self.assertIn("img-src 'self';", S.CSP)
        self.assertNotIn("data:", S.CSP)


if __name__ == "__main__":
    unittest.main()
