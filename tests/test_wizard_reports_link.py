"""The setup wizard's step 6: what a report needs besides its tick box is said with a working link, never the link's
markup printed as text. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402

LINK = "<a href='/settings?tab=general#folders'>Settings → General</a>"


class IntegrityScanNeeds(unittest.TestCase):
    def test_needs_is_a_built_fragment(self):
        self.assertIsInstance(S.WIZ_JOB_NEEDS["integrity-scan"], S.Html)

    def test_offered_and_off_shows_the_link(self):
        cfg = W.local()
        h = S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("name='job~integrity-scan'", h)
        self.assertIn(LINK, h)
        self.assertNotIn("&lt;a", h)

    def test_already_on_shows_the_link(self):
        cfg = W.local(service={"jobs": {"integrity-scan": {"enabled": True}}})
        h = S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertNotIn("name='job~integrity-scan'", h)
        self.assertIn(LINK, h)
        self.assertNotIn("&lt;a", h)


if __name__ == "__main__":
    unittest.main()
