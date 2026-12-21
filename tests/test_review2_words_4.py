"""Round 2 screenshot review, words (items 20-26): one pair of names for formats of yours, "(recommended)" in words,
Setup counts one way, units on Profiles, what Storage and Trends each count. Offline, made-up names."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


class Names(unittest.TestCase):
    OWN = [{"name": "Mine", "to": "x265 SEV", "how": "renamed", "same": "differs", "diff": ["only yours: a"]}]

    def test_one_pair_of_names_in_buttons_prose_and_recommendation(self):
        h = S.own_replaced_html({"libraries": [{"instance": "lib-a", "own": self.OWN}]})
        self.assertIn(S.OWN_TAKE_OVER, h)
        self.assertIn(S.OWN_KEEP, h)
        self.assertIn(f">{S.OWN_KEEP}</button>", h)
        self.assertIn(f"Recommended: {S.OWN_TAKE_OVER}", h)
        self.assertNotIn("✓", h)
        staged = S.own_replaced_html({"libraries": [{"instance": "lib-a", "own": self.OWN}]}, {("lib-a", "Mine"): "keep"})
        self.assertIn(f">{S.OWN_TAKE_OVER}</button><span class=fkrecb>(recommended)</span>", staged)

    def test_the_recommended_button_says_so_in_words(self):
        h = S.fmtkeep_buttons("radarr", "X", "later", ["keep", "zero"], first="zero")
        self.assertIn(">Stop scoring it</button><span class=fkrecb>(recommended)</span>", h)
        self.assertIn(">Keep it scored as it is</button>", h)
        self.assertNotIn("✓", h)

    def test_the_formats_map_uses_the_same_words(self):
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "08_setup_wizard.py")) as f:
            src = f.read()
        # review 3 (B6): the rows say "Choose on Changes →"; the choices' names are said under the tables
        self.assertIn(f"{S.OWN_TAKE_OVER}, or {S.OWN_KEEP}, on <a href='/changes#own-formats'>", src)


class Counts(unittest.TestCase):
    def test_setup_names_the_next_step_by_its_own_number(self):
        st = {"checklist": [["page password", True, ""], ["config edited", False, "x"],
                            ["sweep enabled", False, "y"]], "setup_na": {"sweep enabled": "not here"}, "jobs": {}}
        h = S.render_setup(st)
        self.assertIn("1 of 2 steps done.</span> <span class=ln>Next: ", h)
        self.assertNotIn(" to go.", h)

    def test_profiles_room_has_points(self):
        h = S.own_room_html({"room": 20, "used": 3850, "left": -3830, "plan": True,
                             "formats": [{"name": "A", "score": 3850, "from": "arr"}]})
        self.assertIn("Used: 3,850 points, by 1 format.", h)
        self.assertIn("3,830 points over", h)
        self.assertIn("Left: none.", h)

    def test_storage_says_which_files_trends_leaves_out(self):
        files = [{"size": 1e9, "codec": "x265", "lib": "a"}, {"size": 1e9, "codec": "x265", "lib": "b"}]
        h = S.storage_hogs_summary(files, {"a": {"mode": "tiered"}, "b": {"mode": "protect"}})
        self.assertIn("2 files", h)
        self.assertIn("1 file in Read only libraries", h)
        self.assertNotIn("Read only libraries, which",
                         S.storage_hogs_summary(files, {"a": {"mode": "tiered"}, "b": {"mode": "tiered"}}))


if __name__ == "__main__":
    unittest.main()
