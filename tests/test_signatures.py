"""Ink & Arc part 2: the data signatures (Arc gauge, mini ring, tier chips, release names, bars, sparklines) and the
one-primary rule on To fix"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # also for `python3 -m unittest tests.test_signatures`
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class Signatures(unittest.TestCase):
    def test_gauge_draws_its_share_and_ids_never_repeat(self):
        a, b = S.arc_gauge(75, "x265 share"), S.arc_gauge(40, "x265 share")
        self.assertIn("stroke-dasharray='75 100'", a)
        self.assertIn("aria-label='75% x265 share'", a)
        ids = re.findall(r"id=(arcg\d+)", a + b)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(S.arc_gauge(None, "x"), "")                          # no number: no gauge

    def test_gauge_clamps(self):
        self.assertIn("stroke-dasharray='100 100'", S.arc_gauge(140, "x"))
        # 1.0.6: at 0 there is no value arc (its round cap drew a dot), only the track
        self.assertNotIn("class=gv", S.arc_gauge(-5, "x"))
        self.assertIn("class=gt", S.arc_gauge(-5, "x"))

    def test_release_name_colours_the_group_by_its_tier(self):
        h = S.release_name("Movie.2014.1080p.BluRay.x265-Prof.mkv")
        self.assertIn("<span class='grp lt-t1'>-Prof</span>.mkv", h)
        self.assertNotIn("<span", S.release_name("no group here"))
        self.assertIn("&lt;b&gt;", S.release_name("<b>-X"))                  # escaped

    def test_tier_chip_and_move(self):
        self.assertEqual(S.tier_chip("x265 Prof"), "<span class='tier lt-t1'>x265 Prof</span>")
        self.assertIn("lt-tunk", S.tier_chip("something else"))
        self.assertEqual(S.tier_move("", ""), "")

    def test_bars_hold_only_a_number(self):
        for h in (S.size_bar(-6), S.size_bar(3), S.value_bar(5, 10), S.mini_ring(90)):
            for st in re.findall(r"style='([^']*)'", h):
                self.assertRegex(st, r"\A--[a-z]+:-?[0-9.]+\Z")
        self.assertIn("sbar dn", S.size_bar(-6))
        self.assertIn("sbar up", S.size_bar(2))

    def test_sparkline_has_a_baseline_an_area_and_an_end_dot(self):
        h = S.spark_svg([1, 3, 2], "x")
        for part in ("class=spark", "<polygon class=area", "<line class=base", "<circle class=end", "<polyline"):
            self.assertIn(part, h)

    def test_library_share_is_weighted_by_files(self):
        self.assertEqual(S.libs_x265_share({"a": {"x265_now": 50, "files": 100},
                                            "b": {"x265_now": 100, "files": 300}}), 87.5)
        self.assertEqual(S.libs_x265_share({"a": {"x265_now": 50}, "b": {"x265_now": 100}}), 75.0)
        self.assertIsNone(S.libs_x265_share({"a": {"x265_now": None}}))

    def test_title_gauge_needs_a_cutoff_score(self):
        self.assertIn("Score 5,200 (target 5,600)", S.title_verdict_html({"cutoff_score": 5600, "upgrades": True,
                                                                          "files": [{"score": 5200}]}))
        self.assertNotIn("target", S.title_verdict_html({"files": [{"score": 5200}], "upgrades": True}))

    def test_one_emerald_button_on_to_fix(self):
        one = "<table class=fixt><tr><td><button class='pri' title='x'>Import…</button></td></tr></table>"
        self.assertEqual(S.one_primary(one), one)
        two = one + one
        out = S.one_primary(two)
        self.assertEqual(out.count("<button class='pri rowpri'"), 2)
        self.assertNotIn("<button class='pri' ", out)


if __name__ == "__main__":
    unittest.main()
