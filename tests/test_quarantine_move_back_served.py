"""Storage → Quarantine's Move back… form posted to /act as the page serves it (the same form as To fix → Storage
ideas'): the confirm page comes back with its three lines, and its Cancel and the form after it go back to Storage →
Quarantine, not to To fix.
Offline. Run: python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_confirm_served as CS  # noqa: E402


class MoveBackServed(CS.PR.Base):
    # Served's helpers, not its tests (those run in test_confirm_served)
    served, assert_three_lines = CS.Served.served, CS.Served.assert_three_lines

    def setUp(self):
        super().setUp()
        self.svc.cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered", "ladder": "standard"}}
        self.svc.act_preview = lambda f, force_preview=False: (self.preview, 0)
        self.preview = None
        self.svc.cfg["quarantine"] = {"enabled": True}

    def test_move_back_from_storage_comes_back_to_storage(self):
        self.preview = dict(CS.ROWS, batch="qr20261210101010abcd")
        form = {"do": "quarantine-undo", "target": "qr20261210101010abcd", "back": "/storage?view=quarantine"}
        h = self.served(S.ACT_POST, form)
        self.assert_three_lines(h, "quarantine-undo")
        self.assertIn("<a class=btn href='/storage?view=quarantine'>Cancel, back to Storage", h)
        self.assertIn("<input type=hidden name='back' value='/storage?view=quarantine'>", h)
        self.assertIn("name='do' value='quarantine-undo'", h)
        self.assertIn("name='target' value='qr20261210101010abcd'", h)

    def test_a_back_url_the_page_does_not_know_is_not_linked(self):
        self.preview = dict(CS.ROWS, batch="qr20261210101010abcd")
        form = {"do": "quarantine-undo", "target": "qr20261210101010abcd", "back": "/storage?view=quarantine&x=1"}
        h = self.served(S.ACT_POST, form)
        self.assertIn("<a class=btn href='/fix'>Cancel, back to To fix", h)
        self.assertNotIn("href='/storage?view=quarantine&amp;x=1'", h)


if __name__ == "__main__":
    unittest.main()
