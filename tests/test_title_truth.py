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


def rows(n):
    return [{"id": f"hdr:T{k}", "area": "hdr", "what": f"T{k}", "library": "radarr", "detail": "", "fix": "x", "ignored": None,
             "link": None, "cmd": None, "new": False} for k in range(n)]


class Review(unittest.TestCase):
    """F2-2: Next goes on from the card it is on, though the list got shorter"""

    def link(self, h, word):
        m = [x for x in h.split("<a class=") if word in x.split("</a>")[0]]
        q = m[0].split("href='")[1].split("'")[0].replace("&amp;", "&").split("?")[1]
        return dict(p.split("=") for p in q.split("&"))

    def card(self, items, q):
        h = S.render_fix_review(items, "hdr", int(q.get("i", 0)), done=q.get("done") == "1", after=q.get("after", ""),
                                before=q.get("before", ""))
        return h.split("<h3>")[1].split("</h3>")[0].strip() if "<h3>" in h else "end"

    def test_hide_then_next(self):
        items = rows(4)
        for at, stay, hid in ((0, "T1", "T1"), (1, "T2", "T2"), (3, "end", "end")):
            nxt = self.link(S.render_fix_review(items, "hdr", at), "Done" if at == 3 else "Next")
            self.assertIn(stay, self.card(items, nxt))                         # nothing hidden: one on
            self.assertIn(hid, self.card(items[:at] + items[at + 1:], nxt))    # it left the list: still the next one
        nxt = self.link(S.render_fix_review(items, "hdr", 2), "Next")
        self.assertIn("T3", self.card(items[1:], nxt))                         # a card before it left

    def test_previous(self):
        items = rows(4)
        prev = self.link(S.render_fix_review(items, "hdr", 2), "Previous")
        self.assertIn("T1", self.card(items, prev))
        self.assertIn("T1", self.card(items[1:], prev))

    def test_no_title_in_the_address(self):
        self.assertNotIn("T1", str(self.link(S.render_fix_review(rows(3), "hdr", 1), "Next")))


class SmallFiles(unittest.TestCase):
    """C7-3"""
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered", "small_files": True}}
    OV = {"radarr": ["Keep", "Efficient"]}

    def test_no_efficient_there(self):
        skip_ = S.small_files_skip("radarr", self.LIBS)
        back = "/title?lib=radarr&id=7"
        for kw in ({}, {"back": back}):
            h = S.overlay_buttons(self.OV, "radarr", 7, "Oak Tree", 2020, skip=skip_, **kw)
            self.assertIn("Keep this copy", h)
            self.assertNotIn("Efficient", h)
            self.assertIn("Efficient", S.overlay_buttons(self.OV, "radarr", 7, "Oak Tree", 2020, **kw))
        h = S.overlay_buttons(self.OV, "radarr", 7, back=back, current=["Efficient"], skip=skip_)
        self.assertIn("Stage: Standard", h)                                    # the way back stays
        h = S.overlay_buttons(self.OV, "radarr", 7, back=back, staged=["Efficient"], skip=skip_)
        self.assertIn("waiting on Changes", h)
        self.assertEqual(S.small_files_skip("radarr", {"radarr": {"mode": "tiered"}}), ())

    def test_the_pages(self):
        h = S.render_title(movie(), {}, libs=self.LIBS, ov=self.OV)
        self.assertIn("Stage: Keep this copy", h)
        self.assertNotIn("Stage: Efficient", h)
        self.assertIn("Stage: Efficient", S.render_title(movie(), {}, libs={"radarr": {"app": "radarr"}}, ov=self.OV))
        t = {"instance": "radarr", "id": 7, "app": "radarr", "title": "Oak Tree", "year": 2020, "monitored": True, "notes": [],
             "targets": []}
        self.assertNotIn("Efficient", S.why_not_card(t, self.LIBS, self.OV, "/x"))
        self.assertIn("Efficient", S.why_not_card(t, {"radarr": {"app": "radarr"}}, self.OV, "/x"))
        self.assertEqual(S.variant_unavailable("radarr", "Efficient", self.LIBS, self.OV)[3], "Smallest files already goes further")
        self.assertIsNone(S.variant_unavailable("radarr", "Keep", self.LIBS, self.OV))


if __name__ == "__main__":
    unittest.main()
