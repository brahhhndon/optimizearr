"""Setup: a step done out of turn keeps its number, so the list never reads 6 then 8 with no 7."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class Numbers(unittest.TestCase):
    def test_a_done_step_keeps_its_number(self):
        keys = list(S.SETUP_STEPS)[:8]
        cl = [(k, i != 5, "") for i, k in enumerate(keys)]          # 6 is next, 7 and 8 are done already
        h = S.render_setup({"checklist": cl, "setup_na": {}, "jobs": {}})
        for n in (1, 2, 3, 4, 5, 7, 8):
            self.assertIn(f"<span class=stn aria-hidden=true>{n}</span>", h)
        # review 4 (A4): the next step (6) wears the "next" dot, never a number beside "N of M steps done"
        self.assertNotIn("<span class=stn aria-hidden=true>6</span>", h)
        self.assertIn("<span class='stn stnext' aria-hidden=true>•</span>", h)
        self.assertNotIn("<span class=stn aria-hidden=true>✓</span>", h)


if __name__ == "__main__":
    unittest.main()
