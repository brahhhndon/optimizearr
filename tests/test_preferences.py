"""1.1.1 (backlog 44): Preferences, the owner's taste in one place: a Managed library's ladder best first (rank
places and own scores marked, the until line), its lists (Standard, Keep, Efficient, Lossless, the owner's styles)
with what each does and how many titles each holds, and the upgrade search's guards, shown and never switched. Its only
buttons are existing staging (a rank's Place). Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_overlay_stage as OS_  # noqa: E402


class View(OS_.Base):
    def setUp(self):
        super().setUp()
        self.cfg["instances"]["sonarr"]["styles"] = {"Cartoons": {"from": "Efficient", "places": {"megusta": "top"}},
                                                     "Best Only": {"from": "Standard", "until": 5600}}
        self.cfg["instances"]["sonarr"]["rank_places"] = {"sev": "top"}
        self.cfg["sweep"] = dict(self.cfg.get("sweep") or {}, respect_compact_collections=False)
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        OS_.snap(self.sd, {"sonarr": [dict(OS_.SHOW, profile="1080p · Cartoons"),
                                      dict(OS_.SHOW, season=2, name="y.mkv", profile="1080p · Cartoons"),
                                      {"item": 7, "title": "Twin", "year": 2001, "tvdbId": 1, "profile": "1080p · Keep"},
                                      {"item": 8, "title": "Other", "year": 2001, "tvdbId": 2, "profile": "1080p"}]})

    def test_the_view(self):
        v = self.svc.preferences_view("sonarr")
        self.assertEqual(v["library"], "sonarr")
        names = [c["name"] for c in v["copies"]]
        self.assertEqual(names[0], "Standard")
        self.assertIn("Cartoons", names)
        self.assertIn("Best Only", names)
        by = {c["name"]: c for c in v["copies"]}
        self.assertEqual((by["Cartoons"]["titles"], by["Keep"]["titles"], by["Standard"]["titles"]), (1, 1, 1))
        self.assertEqual(by["Best Only"]["until"], 5600)
        self.assertIsNone(by["Keep"]["until"])
        self.assertTrue(any("at the top" in w for w in by["Cartoons"]["changes"]))
        placed = [r for r in v["rows"] if r.get("place")]
        self.assertEqual([r["key"] for r in placed], ["sev"])
        self.assertTrue(any(r.get("opts") for r in v["rows"] if r["kind"] == "rank"))
        g = {x[0]: x[3] for x in v["guards"]}
        self.assertFalse(g["compact"])
        self.assertTrue(g["handpicked"])

    def test_the_page(self):
        h = S.render_preferences(self.svc.preferences_view("sonarr"))
        self.assertIn("<title>", h)
        self.assertIn("Upgrades stop here.", h)
        self.assertIn("Style Cartoons", h)
        self.assertIn("placed at the top: over every rank", h)
        # 1.1.2 (the owner's decision 1 of 2026-12-21): Preferences only reads; ranks move on the Ladder. The guards
        # are shown, never a switch: no form posts at all (the library picker is a GET)
        self.assertNotIn(f"action='{S.RANK_PLACE_POST}'", h)
        self.assertIn("Edit on Ladder →", h)
        posts = set(re.findall(r"<form[^>]*method=post[^>]*action='([^']+)'", h))
        self.assertEqual(posts, set())
        self.assertNotIn("respect_compact_collections=", h)
        self.assertIn("(sweep.respect_compact_collections)", h)
        # a phone gets one card per rank, the Place form under it (it sat off the right edge as a wide table)
        self.assertIn("<table class='cards prefl'>", h)
        self.assertIn("<table class='cards prefc'>", h)
        self.assertNotIn("<script>", h)
        self.assertNotIn(" onclick", h)

    def test_escaped(self):
        v = self.svc.preferences_view("sonarr")
        v = dict(v, library="<b>x</b>", libraries=["<b>x</b>", "y"], others=[("<i>z</i>", "Read only")])
        h = S.render_preferences(v)
        self.assertNotIn("<b>x</b>", h)
        self.assertNotIn("<i>z</i>", h)

    def test_no_managed_library(self):
        h = S.render_preferences({"library": None, "libraries": [], "others": [("radarr", "Read only")],
                                  "guards": []})
        self.assertIn("No Managed library yet", h)

    def test_sidebar_and_help(self):
        self.assertIn(("/preferences", "Preferences"), S.NAV)
        self.assertIn("preferences", S.UI_ICONS)
        self.assertIn("/preferences", S.HELP_PAGE_WORDS)


if __name__ == "__main__":
    unittest.main()
