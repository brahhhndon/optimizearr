"""1.0.4 UX, package P18, 7.16: a stale plan's Apply refusal is one sentence, with no guess at why, and its box
carries the Run plan again button (through the real Apply POST; a module of its own: the big demo of
test_ux104_p18 lets no other server's port be dialled while it runs)."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_apply_page as AP  # noqa: E402


class StaleRefusal(AP.ApplyPage):
    """7.16: the refusal's one sentence and its Run plan again button, through the real Apply POST"""

    def test_stale_refusal_one_sentence_and_a_button(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        with mock.patch.object(self.svc, "_promote_stale", lambda pr: "instances.json"):
            h = self.apply(ck, pid)[2]
        msg = self.error_of(h)
        self.assertIn("a settings file changed after this plan was made: run plan again, then Apply.", msg)
        self.assertNotIn("edited by hand", msg)
        k = h["Location"].split("error=")[1]
        self.assertEqual(self.svc.flash[k].fix, "replan")
        box = S.flash_html("", self.svc.flash[k])
        self.assertIn("action='/changes/plan'", box)
        self.assertIn("Run plan again", box)


for _n in dir(AP.ApplyPage):            # only this module's own tests run in the subclass
    if _n.startswith("test") and _n not in vars(StaleRefusal):
        setattr(StaleRefusal, _n, None)


if __name__ == "__main__":
    unittest.main()
