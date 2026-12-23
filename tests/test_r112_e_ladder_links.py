"""1.1.2 batch E (F1-05, F3-14, F6-2, F3-16, R05-02, R05-03, R05-06, R05-08, R05-09, R05-10, R02-8, R13-F3): one
ladder by links. Ranks folds its score matrix and its legacy labels to one line each (the labels open only when a press
came back to them); every rank row on Ranks, Organize, Preferences and the legacy labels links to its row on the Ladder;
Place lists one entry per score in plain words; a press without script lands back at its row with words that say what
was staged; "your own score…" goes to the rank's score box on the Ladder; Preferences says where upgrades stop today and
after the next Apply; Run plan sits where the change was staged. Offline, the test config (made-up names).
Run: python3 -m unittest tests.test_r112_e_ladder_links -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402

HTML = {"Accept": "text/html"}


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def get(self, path):
        code, body, _ = self.req("GET", path)
        self.assertEqual(code, 200, path)
        return body.decode()

    def test_ranks_folds_the_matrix_and_the_legacy_labels(self):
        h = self.get("/tiers?lib=sonarr")
        self.assertIn("<section class='ladder fold'><details open><summary><h2>Ranks and scores <span class=mut>· ", h)  # ranks-16: open
        self.assertIn("<section id=legacy class='legacy fold'><details><summary><h2>Legacy labels", h)
        self.assertIn("placed on the Ladder", h)
        # every rank row links to its own row on the Ladder
        self.assertIn("href='/ladder?lib=sonarr#lr-megusta'>Edit on Ladder →</a>", h)
        self.assertIn("place it or type its score on the <a href='/ladder?lib=sonarr'>Ladder</a>", h)
        # a filter opens the matrix
        self.assertIn("<section class='ladder fold'><details open>", self.get("/tiers?lib=sonarr&q=MeGusta"))

    def test_legacy_labels_open_only_after_a_press_there(self):
        code, _, r = self.req("POST", S.LEGACY_POST, {"key": "legacy264", "instance": "sonarr", "place": "above:mid"},
                              dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        h = self.get(loc.split("#")[0])
        self.assertIn("<section id=legacy class='legacy fold'><details open>", h)
        self.assertIn("Staged: ", h)
        self.assertIn("Planning now (only reads Radarr and Sonarr)", h)          # round 2: the plan queued itself

    def test_organize_rows_link_to_the_ladder_and_carry_an_anchor(self):
        # 1.1.2 (the owner's decision 1 of 2026-12-21): Organize is the Ladder; its rows and chips live there
        code, _, r = self.req("GET", "/tiers/organize?lib=sonarr")
        self.assertEqual((code, r.getheader("Location")), (303, "/ladder?lib=sonarr"))
        L = Ladder(self.get("/ladder?lib=sonarr"))
        r = L.row("megusta")
        self.assertEqual(r.id, "lr-megusta")
        # the group count, a chip on the name line: it opens the rank's groups under Move a release group (1.1.2)
        # ranks-10 (1.1.2): it opens the rank's groups right under its name, each filling in Move a release group
        self.assertEqual([h for h in r.hrefs if h.endswith("#lmove")], ["/ladder?lib=sonarr&group=MeGusta#lmove"])
        self.assertEqual(lacks(r.text, "1 group", "MeGusta"), [])
        retired = ["as shipped", "this version's place"]
        self.assertEqual(lacks(L.main.spoken, *retired), retired)

    def test_place_lists_one_entry_per_score_in_words(self):
        f = Ladder(self.get("/ladder?lib=sonarr")).row("megusta").move("place")
        # 1.1.2: one entry a place (just above, just below and same level as a rank may share a score)
        self.assertTrue(f.offers())
        self.assertEqual(len(f.offers()), len(set(f.offers())), f.offers())
        self.assertTrue(all(f.offers()), f.offers())                      # each a place, never blank
        self.assertEqual([w for _, w, _ in f.places["place"] if "as shipped" in w], [])
        self.assertFalse(f.picked["place"])                               # none picked until the owner picks
        self.assertEqual(lacks(f.labels["place"].get("aria-label"), "MeGusta"), [])

    def test_a_press_without_script_lands_at_its_row_with_plain_words(self):
        code, _, r = self.req("POST", S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta",
                                                          "place": "top"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertTrue(loc.endswith("#lr-megusta"), loc)
        L = Ladder(self.get(loc.split("#")[0]))
        # round 2 (S02-R2-03): the plan queues itself, said instead of "Nothing changes until you plan"
        self.assertEqual(lacks(L.said[0], "Staged", "x265 MeGusta", 650, 5700, "at the top", "sonarr only", "Planning now",
                               "instances.json"), ["instances.json"])
        self.assertEqual((L.row("megusta").now, L.row("megusta").score), (650, 5700))
        # from Preferences: back at the Preferences row
        code, _, r = self.req("POST", S.RANK_PLACE_POST, {"do": "down", "instance": "sonarr", "key": "megusta",
                                                          "from": "preferences"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        self.assertIn("#pr-megusta", r.getheader("Location"))

    def test_your_own_score_goes_to_the_ladder_score_box(self):
        code, _, r = self.req("POST", S.RANK_PLACE_POST, {"do": "place", "instance": "sonarr", "key": "megusta",
                                                          "place": "own"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertRegex(loc, r"^/ladder\?lib=sonarr&msg=[0-9a-f]{12}#lr-megusta\Z")

    def test_one_cause_when_nothing_can_be_placed(self):
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "900"})
        with self.assertRaises(ValueError) as cm:
            self.svc.stage_rank_place("megusta", "sonarr", "up")
        msg = str(cm.exception)
        self.assertIn("Your own score (900), so it has no place to move.", msg)
        self.assertNotIn(" or ", msg.split("Nothing was staged")[0])

    def test_run_plan_where_the_change_was_staged(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        f = Ladder(self.get("/ladder?lib=sonarr")).section("staged").form("/changes/plan")
        self.assertEqual((f.method, f.sends(), [b.text for b in f.buttons]), ("post", {}, ["Run plan"]))
        self.assertEqual([n for n in f.node.over() if n.tag == "p"], [])      # never a form inside a <p>
        h = S.organize_staged_html("sonarr", 1, ["x"], counting=True)
        self.assertIn("Counting the files after the staged changes (a few seconds). This page updates by itself.", h)
        self.assertIn("action='/changes/plan'", h)

    def test_preferences_says_where_upgrades_stop_and_links_rows(self):
        h = self.get("/preferences?lib=sonarr")
        self.assertIn("staged on the <a href='/ladder?lib=sonarr&amp;th=1#lband'>Ladder</a>, next to its cutoff line", h)  # ranks-15
        self.assertNotIn("as shipped", h)
        self.assertIn("href='/ladder?lib=sonarr#lr-megusta'>Edit on Ladder →</a>", h)
        self.assertRegex(h, r"<tr (?:role=row )?id='pr-megusta'>")

    def test_prefs_until_today_and_after_apply(self):
        v = {"until": 3700, "gap": 300, "cutoffs": [
            {"arr": 5600, "apply": 3700, "read": True, "differs": True, "profiles": ["HD"]},
            {"arr": 2200, "apply": 2200, "read": True, "profiles": ["SD"]}]}
        h = S.prefs_until_html(v)
        self.assertIn("Upgrades stop at <b>5,600</b> today, <b>3,700</b> after the next Apply", h)
        self.assertIn("Upgrades stop at <b>2,200</b>", h)
        self.assertIn("staged on the <a href='/ladder?th=1#lband'>Ladder</a>, next to its cutoff line", h)    # ranks-15
        self.assertIn("Upgrades stop at <b>3,700</b> points", S.prefs_until_html({"until": 3700, "gap": 300}))


class Words(unittest.TestCase):
    def test_staged_words(self):
        w = S.rank_place_staged_words("qxr", "radarr", 3700, 4200, "with:sartre")
        self.assertTrue(w.startswith("Staged: x265 QxR goes from 3,700 to 4,200 (level with "), w)
        self.assertIn("), radarr only. Nothing changes until you plan and Apply on Changes.", w)
        self.assertNotIn("instances.json", w)
        self.assertIn("(its default place)", S.rank_place_staged_words("qxr", "radarr", 1, 2, "default"))

    def test_row_ids(self):
        self.assertEqual(S.pref_row_id("MeGusta"), "pr-megusta")
        self.assertEqual(S.organizer_row_id("x<y"), "or-x-y")


if __name__ == "__main__":
    unittest.main()
