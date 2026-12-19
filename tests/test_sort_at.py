"""1.1.0 code review 2 (N1, M9, H10): a time cell in a table carries data-sort with its epoch seconds, so a sort in
the page (ui/js/lib/quick-table.mjs) orders "12 min ago" and "5 days ago" by the time, not by the leading number."""
import datetime
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_library_pages import LIBS, NOW, upgrades  # noqa: E402


class SortAt(unittest.TestCase):
    def test_epoch_seconds_or_nothing(self):
        d = datetime.datetime(2026, 12, 4, 11, 48, 0)
        self.assertEqual(S.sort_at(d), f" data-sort={int(d.timestamp())}")
        self.assertEqual(S.sort_at("2026-12-04T11:48:00"), f" data-sort={int(d.timestamp())}")
        for bad in (None, "", "soon", [], {}):
            self.assertEqual(S.sort_at(bad), "")

    def test_upgrades_when_cells_sort_by_the_time(self):
        h = S.render_upgrade_titles(upgrades(), {}, LIBS, NOW)
        cells = re.findall(r"<td data-sort=(\d+)>([^<]*)</td>", h)
        self.assertTrue(cells, h[:2000])
        for epoch, words in cells:
            self.assertRegex(words, r"ago|just now|\d")
            self.assertLessEqual(int(epoch), int(NOW.timestamp()) + 60)

    def test_recent_searches_and_jobs_carry_it(self):
        h = S.render_recent_searches([{"title": "Dune", "instance": "radarr", "result": "searched",
                                       "at": "2026-12-04T10:00:00"}], NOW, LIBS)
        self.assertIn(f"<td data-sort={int(datetime.datetime(2026, 12, 4, 10).timestamp())}>", h)
        jobs = {"audit": {"enabled": True, "last": "2026-12-04T09:00:00", "next": "2026-12-04T13:00:00",
                          "rc": 0, "summary": "AUDIT: 0 mis-scored"}}
        h = S.render_jobs(jobs, NOW)
        self.assertIn(f"<td data-sort={int(datetime.datetime(2026, 12, 4, 9).timestamp())}>", h)
        self.assertIn(f"<td data-sort={int(datetime.datetime(2026, 12, 4, 13).timestamp())}>", h)

    def test_no_script_reads_html_from_the_attribute(self):
        # the value is digits only: nothing a page could take as markup
        self.assertRegex(S.sort_at(NOW), r"\A data-sort=\d+\Z")


if __name__ == "__main__":
    unittest.main()
