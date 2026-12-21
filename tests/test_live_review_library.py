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


class SearchCountsAgreeWithUpgrades(unittest.TestCase):
    """library-2: Upgrade search never says "no better copy found" while Upgrades traces imports to its searches"""
    UP = {"days": 30, "instances": {"sonarr": {"sweep": {"searches": 129, "upgrades": 112, "yield_days": 3}}}}

    def test_one_source_for_both_pages(self):
        imp = S.upgrade_search_imports(self.UP)
        self.assertEqual(imp, {"sonarr": {"upgrades": 112, "searches": 129, "yield_days": 3, "days": 33}})
        act = {"days": 30, "libraries": {"sonarr": {"searches": 402, "grabbed": 0, "remaining": 5}}, "imported": imp}
        h = words(S.render_sweep_activity(act))
        self.assertIn("better copies grabbed (search log)", h)
        self.assertIn("upgrades imported after a search (Upgrades)", h)
        self.assertIn("sonarr 402 0 0% 112 5", h)
        st = {"sweep": {"state": "running", "enabled": True}}
        s_ = words(S.search_summary_html(st, act))
        self.assertNotIn("no better copy found", s_)
        self.assertIn("112 upgrades imported within a few days of its searches (Upgrades' count)", s_)
        # with nothing traced either, the old words stay true
        act["imported"] = {}
        self.assertIn("no better copy found yet", S.search_summary_html(st, act))


class ImportsPerSearchIsARatio(unittest.TestCase):
    """library-7: a season search imports many episodes: never "550.0%" """

    def test_ratio_words(self):
        self.assertEqual(S.per_search_words(112, 129), "87%")
        self.assertEqual(S.per_search_words(11, 2), "5.5 per search")
        self.assertEqual(S.per_search_words(8, 1), "8 per search")
        rep = {"days": 30, "instances": {"sonarr": {"app": "sonarr", "imports": 20, "counts": {"up": 19}, "sweep": {
            "searches": 3, "upgrades": 19, "yield_days": 3, "lanes": {
                "cf_score": {"searches": 2, "earned": 11, "rate": 5.5},
                "missing": {"searches": 1, "earned": 8, "rate": 8.0}}}}}}
        h = S.render_upgrades(rep)
        self.assertNotIn("550.0%", h)
        self.assertNotIn("800.0%", h)
        self.assertIn("imports per search", h)
        self.assertIn("<div class=v>5.5</div>", h)
        self.assertIn("One season search can import a whole season", h)
        self.assertIn("(6.3 per search)", h)


class WantedAddsUp(unittest.TestCase):
    """library-9, library-10, library-11: rows that say what they hold, one name for below cutoff"""

    def test_episode_gaps_and_years(self):
        rows = [{"season": 3, "episode": 1, "date": "2025-07-30"}, {"season": 3, "episode": 6, "date": "2026-06-24"}]
        self.assertEqual(S._wanted_ep_span(rows), " · S03E01, E06")
        many = [{"season": 1, "episode": e} for e in (1, 2, 4, 7, 9)]
        self.assertEqual(S._wanted_ep_span(many), " · S01E01–E09, with gaps")
        self.assertEqual(S._wanted_ep_span([{"season": 1, "episode": e} for e in (1, 2, 3)]), " · S01E01–E03")
        self.assertEqual(re.sub(r"<[^>]+>", "", S._wanted_day_span(rows)), "Jul 30 2025–Jun 24 2026")

    def test_headline_one_name_and_its_source(self):
        h = S.wanted_lead(400, 908, 12, split=(813, 95))
        t = words(h)
        self.assertIn("400 missing and 908 below cutoff across 12 libraries, as Radarr and Sonarr say now.", t)
        self.assertIn("Below cutoff: 813 in scored libraries (Trends counts these", t)
        self.assertNotIn(") (", t)
        self.assertEqual(S.RELEASE_KIND_WORDS["in cinemas"], "In cinemas")
        self.assertEqual(S.WANTED_ALL_TABS["cutoff"], "Below cutoff")


if __name__ == "__main__":
    unittest.main()
