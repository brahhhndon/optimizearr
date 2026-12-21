"""1.1.2 (owner's live use of 1.1.1): Changes' "What the choices do" names every button the format rows show (47);
Organize lines Up, Down and Place up in fixed columns, gives every Place one shape and says why a row has no buttons
(48); Organize lists the owner's formats that add to the ladder (49); Profiles says what Optimizearr manages in a
Managed library (57). Offline, the test config (made-up names).
Run: python3 -m unittest tests.test_1_1_2_organize_pages -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


class ChoicesFold(unittest.TestCase):
    """47: the fold explains exactly the buttons the rows show, in the same words"""
    PD = {"foreign": [{"instance": "radarr", "name": "MP4", "profiles": [["HD", -500]]},
                      {"instance": "radarr", "name": "IMAX", "profiles": [["HD", 100]], "kept": True}]}

    def test_every_button_is_explained(self):
        for staged in ({}, {("radarr", "IMAX"): "keep"}):
            h = S.fmt_block(self.PD, staged)[0]
            fold = h[h.index("<summary>What the choices do</summary>"):]
            fold = text(fold[:fold.index("</details>")])
            table = h[h.index("<table class=fmttab"):]
            labels = {re.sub(r" \(recommended\)\Z", "", b) for b in
                      re.findall(r"<button[^>]*>([^<]+)</button>", table)}
            labels |= set(re.findall(r"<summary>([^<]+)</summary>", table)) - {"Details"}
            self.assertTrue({"Keep it scored as it is", "Stop scoring it"} <= labels, labels)
            for w in labels:
                self.assertIn(w, fold, w)
        self.assertNotIn("two choices", S.fmt_block(self.PD, {})[0])
        for w in ("Decide later", "Change…", "Unstage"):
            self.assertIn(w, S.FMTKEEP_EXPLAIN)


class Organize(CH.Base):
    def live(self, **kw):
        c = self.live_cfg()
        c["instances"]["sonarr"].update(kw)
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)

    def test_buttons_in_fixed_columns_and_one_place_shape(self):
        h = S.render_organizer(self.svc.organizer_view("sonarr"))
        rows = re.findall(r"<div class=btnrow>(.*?)</div></td>", h, re.S)
        self.assertTrue(rows)
        for r in rows:
            # every button row starts with an Up slot and a Down slot, empty where that step doesn't exist
            self.assertTrue(r.startswith("<span class='bslot bs-up'>"), r[:80])
            self.assertIn("<span class='bslot bs-down'>", r)
        self.assertIn("<span class='bslot bs-up'></span>", h)           # the top rank's Up slot stays, empty
        forms = re.findall(r"<form class='([^']*)' method=post action='" + re.escape(S.RANK_PLACE_POST) + "'", h)
        self.assertTrue(forms)
        self.assertTrue(all("lgpick" in f.split() for f in forms), forms)
        css = S._css_file("41-organize-1-1-2.css")
        self.assertIn("vertical-align:top", css)
        self.assertIn(".bs-down{min-width", css)
        with open(os.path.join(ROOT, "ui", "js", "lib", "power-rank.mjs")) as fh:
            js = fh.read()
        self.assertIn('all.filter((tr) => tr.querySelector("form.lgpick select[name=place]"))', js)
        self.assertLess(js.index("placeRows.forEach"), js.index("if (!movable.length)"))

    def test_rows_without_buttons_say_why(self):
        self.live(rank_places={"megusta": "with:qxr"})
        v = self.svc.organizer_view("sonarr")
        self.assertIn("x265 MeGusta is placed with it, so it keeps its place", v["rank_why"]["qxr"])
        h = S.render_organizer(v)
        qxr = next(x for x in h.split("<tr") if ">x265 QxR<" in x)
        self.assertIn("<span class='mut nobtn'>x265 MeGusta is placed with it", qxr)
        self.assertNotIn("bslot", qxr)
        x264 = next(x for x in h.split("<tr") if ">x264 Tier 1<" in x)
        self.assertIn("x264 ranks keep their default order", x264)          # 1.1.2 (R05-08)
        self.assertIn("A group no list knows scores 0", h)
        self.live(rank_places={}, score_overrides={"megusta": 900})
        v = self.svc.organizer_view("sonarr")
        self.assertIn("Your own score (900), so it has no place to move", v["rank_why"]["megusta"])   # 1.1.2 (R05-10)

    def test_your_formats_that_add_to_the_ladder(self):
        self.assertEqual(self.svc.organizer_view("sonarr")["own_add"], [])
        self.assertNotIn("id=own-add", S.render_organizer(self.svc.organizer_view("sonarr")))
        self.svc.plan_details = lambda: {"foreign": [
            {"instance": "sonarr", "name": "1080", "profiles": [["HD-1080p", 300], ["HD-720p", 300]], "kept": True},
            {"instance": "sonarr", "name": "Odd", "profiles": [["HD-1080p", 50], ["HD-720p", -20]]},
            {"instance": "sonarr", "name": "Gone", "profiles": [["HD-1080p", 0]], "zeroed": True},
            {"instance": "radarr", "name": "Theirs", "profiles": [["HD", 400]]}]}
        v = self.svc.organizer_view("sonarr")
        self.assertEqual([r["name"] for r in v["own_add"]], ["1080", "Odd"])
        h = S.render_organizer(v)
        sec = h[h.index("<section class=ownadd id=own-add>"):]
        sec = sec[:sec.index("</section>")]
        t = text(sec)
        self.assertIn("Your formats that change a release&#x27;s score".replace("&#x27;", "'"), t)     # 1.1.2 (F6-9)
        self.assertIn("1080 +300 in HD-1080p, HD-720p your own format (Changes → your own formats)", t)
        self.assertIn("Odd +50 in HD-1080p -20 in HD-720p yours, not decided yet on Changes", t)
        self.assertNotIn("Theirs", sec)

    def test_config_formats_count_too(self):
        R = {"user_cfs": ["My bonus"], "scores": {"My bonus": 250}}
        orig = T.Builder.build
        T.Builder.build = lambda self_: dict(orig(self_), **R) if self_.name == "sonarr" else orig(self_)
        try:
            rows = self.svc._organizer_own_add(self.svc.load_model(), "sonarr")
        finally:
            T.Builder.build = orig
        self.assertEqual(rows[0]["name"], "My bonus")
        self.assertEqual(rows[0]["from"], "config")
        self.assertTrue(all(p[1] == 250 for p in rows[0]["profiles"]))


class ManagedHere(CH.Base):
    """57: each Managed library's card on Profiles says what the plan owns and what is the owner's"""
    def test_card_says_what_is_managed(self):
        d = self.svc.profiles_page()
        lb = next(x for x in d["libraries"] if x["instance"] == "sonarr")
        m = lb["manages"]
        self.assertEqual(m["profiles"], lb["score_profiles"])
        self.assertIn("Keep", m["copies"])
        h = S.managed_here_html(lb)
        t = text(h)
        self.assertIn("What Optimizearr manages here", t)
        self.assertIn("Its custom formats (the ranks, blocks and bonuses it builds) and their scores in", t)
        self.assertIn("per-title copies (Keep, Efficient", t)
        self.assertIn("the upgrade until score, the minimum upgrade step, the minimum score, and Upgrades Allowed", t)
        self.assertIn("File names, only when you rename on the Naming fix page.", t)
        self.assertIn("Everything else is yours to change in Sonarr", t)
        self.assertIn("put back by the next Apply", t)
        self.assertIn("What Optimizearr manages here", S.render_profiles(d))
        ro = next(x for x in d["libraries"] if x["mode"] == "protect")
        self.assertEqual(S.managed_here_html(ro), "")

    def test_escaped(self):
        lb = {"mode": "tiered", "app": "radarr", "manages": {"profiles": ["<b>x</b>"], "copies": [], "qualities": [],
                                                              "own_settings": []}}
        h = S.managed_here_html(lb)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", h)
        self.assertNotIn("<b>x</b>", h)


if __name__ == "__main__":
    unittest.main()
