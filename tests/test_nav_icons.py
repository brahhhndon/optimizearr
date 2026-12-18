"""1.0.10: a sidebar link whose badge points into part of its page (/changes#staged, /system/tasks?show=failed) keeps
its icon (it lost it once: the icon rule matched only the bare path). Offline."""
import os, re, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402


def icon_rule_for(href):
    for sel in re.findall(r"nav \.links a\[href(\^?)='([^']*)'\]", S.CSS):
        pre, val = sel
        if (pre and href.startswith(val)) or (not pre and href == val):
            return True
    return False


class NavIcons(unittest.TestCase):
    def test_every_sidebar_link_shape_has_an_icon(self):
        for u, _ in S.NAV:
            for href in (u, u + "#staged", u + "?show=failed"):
                self.assertTrue(icon_rule_for(href), href)

    def test_a_staged_changes_badge_keeps_the_changes_icon(self):
        self.assertTrue(icon_rule_for("/changes#staged"))
        self.assertIn("nav .links a[href^='/changes#']", S.CSS)


if __name__ == "__main__":
    unittest.main()
