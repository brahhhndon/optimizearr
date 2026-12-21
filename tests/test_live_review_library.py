"""The 2026-12-21 live review, Library pages (findings library-1 … library-25): counts that add up, numbers that say
where they come from, tables that fit. Offline; made-up titles."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_r2_e_fine import row  # noqa: E402


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


class BeforeNowAndTheChangeAddUp(unittest.TestCase):
    """library-5: the bold Before is the score the change is counted from"""

    def test_rescored_before_is_the_bold_number_and_the_arrs_score_is_the_note(self):
        it = row(old=1750, now=2450, old_now=1900)
        pick = S.loop_chain_pick(it)
        r = words(S.upgrade_need_row("radarr", {"app": "radarr"}, it, pick, it["flags"], "down", {"radarr": {}}, ""))
        self.assertIn("Before x265 QxR 1,900 (by this tool today) (Radarr/Sonarr scored it 1,750 at the time)", r)
        self.assertIn("+550", r)                     # 2,450 - 1,900: the bold numbers add up
        self.assertIn("lower by Radarr/Sonarr's score at the time", r)
        h = words(S.loop_pair_html(pick))
        self.assertIn("Before x265 QxR 1,900 by this tool today", h)
        it = row(old=2040, new=1910, now=1910, old_now=2050)
        r = words(S.upgrade_need_row("radarr", {"app": "radarr"}, it, S.loop_chain_pick(it), it["flags"], "down",
                                     {"radarr": {}}, ""))
        self.assertIn("2,050 (by this tool today)", r)
        self.assertIn("−140", r)

    def test_a_title_going_back_and_forth_shows_its_churn(self):
        it = row(old=2040, new=1910, now=1910, old_now=2050)
        it["flags"] = ["imported 3 times"]
        r = words(S.upgrade_need_row("sonarr", {"app": "sonarr"}, it, S.loop_chain_pick(it), it["flags"], "loop",
                                     {"sonarr": {}}, ""))
        self.assertIn("imported 3 times", r.split("Now", 1)[1])
        self.assertNotIn("−140", r)


if __name__ == "__main__":
    unittest.main()
