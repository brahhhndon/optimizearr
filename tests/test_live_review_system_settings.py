"""Live review 2026-12-21, system area (Settings tabs and Media servers): system-16 to system-23, on the big demo.

Each test names its finding. Offline: the demo answers every lookup from memory; made-up names only."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402

DEMOS = {}


def setUpModule():
    DEMOS["big"] = big_demo()


def tearDownModule():
    for d in DEMOS.values():
        d.close()


def page(path):
    st, h = get(DEMOS["big"].port, path)
    assert st == 200, (path, st)
    return h


class Schedule(unittest.TestCase):
    def test_summaries_say_the_recommended_jobs_state(self):
        """system-22: "N of them recommended" said how many, never whether they are on"""
        h = page("/settings?tab=schedule")
        self.assertNotIn("of them recommended", h)
        self.assertRegex(h, r"its recommended job is on|all \d+ recommended jobs are on|recommended jobs? off")


class Integrations(unittest.TestCase):
    def test_header_box_says_the_same_with_script_off(self):
        """system-20: Integrations loads no script (it has password boxes): its header box said "Find a title" while
        every page with script said "Jump to a page or title". Find still offers a page typed by its name"""
        h = page("/settings?tab=integrations")
        self.assertNotIn("/ui/js/", h)                                    # still no script on this page
        self.assertIn("placeholder='Jump to a page or title'", h)
        self.assertIn("placeholder='Jump to a page or title'", page("/settings?tab=rules"))
        self.assertIn("Did you mean: <a href='/queue'>", page("/find?q=queue"))


if __name__ == "__main__":
    unittest.main()
