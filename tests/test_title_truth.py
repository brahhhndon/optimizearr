"""1.2.7: a title's page promises no search that won't happen, and says what Why not says; Why not finds titles with
accents and in other alphabets; Review one by one skips no card. Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
from test_ux104_p11 import day, ep, movie, series  # noqa: E402

DAY = 86400
PROMISES = ("still looks", "upgrade search look for", "works on the rest", "keeps looking")


def words(res, ctx=None):
    return " ".join(S.title_state(res, ctx or {})["words"])


def skip(key="radarr:7:", days=30, **kw):
    return {"search": [dict({"list": "snoozed", "key": key, "next": int(time.time() + days * DAY)}, **kw)]}


class Names(unittest.TestCase):
    """F9-4"""
    ITEMS = [{"title": t, "year": y} for t, y in (
        ("Forêt", 2001), ("Straße", 1994), ("Сосна", 1997), ("Ёлка", 1999), ("森の家", 2001), ("Oak Five", 2011), ("Oak Five", 2020),
        ("Elm 2049", 2017), ("2012", 2009), ("!!!", 2020))]

    def find(self, q):
        return [(x["title"], x["year"]) for x in T.match_titles(self.ITEMS, q)]

    def test_accents_and_alphabets(self):
        for q, want in (("Foret", "Forêt"), ("FORÊT", "Forêt"), ("Fore\u0302t (2001)", "Forêt"), ("strasse", "Straße"),
                        ("Сосна", "Сосна"), ("сосна (1997)", "Сосна"), ("елка", "Ёлка"), ("森の家", "森の家"), ("森", "森の家")):
            self.assertEqual([t for t, _y in self.find(q)], [want], q)
        self.assertEqual(self.find("???"), [])

    def test_a_year_without_brackets(self):
        self.assertEqual(self.find("Oak Five 2011"), [("Oak Five", 2011)])
        self.assertEqual(self.find("Oak Five, 2020"), [("Oak Five", 2020)])
        self.assertEqual(self.find("Oak Five 1999"), [])
        self.assertEqual(self.find("Elm 2049"), [("Elm 2049", 2017)])      # the number is its name
        self.assertEqual(self.find("2012"), [("2012", 2009)])
        self.assertEqual(self.find("Сосна 1997"), [("Сосна", 1997)])

    def test_no_match_links_find(self):
        h = S.render_why_not({"query": "Oak & Ash", "titles": []}, "Oak & Ash")
        self.assertIn("No movie or series matches", h)
        self.assertRegex(h, r"href='/find\?q=Oak(\+|%20)%26(\+|%20)Ash'>Find it →</a>")


if __name__ == "__main__":
    unittest.main()
