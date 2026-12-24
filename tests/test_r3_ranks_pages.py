"""1.1.2 live review (ranks-3, 9, 12, 15, 16, 17, 19): the pages around the Ladder. What if repeats its Stage link in
the verdict line, folds each library's tables with their counts, names the rank short in its heading and says what a
file's score adds up; Ranks opens its table, has one Edit on the Ladder link, a one-line Suggested ranks pointer and
an intro that doesn't call itself the ladder; its copies line says the setting; Preferences drops an all-default
choice column, draws its cutoff in the Ladder's amber and sends thresholds to the Ladder; Profiles opens ?lib='s
library, drops a pill that repeats the mode and draws the picked library as the Ladder's outlined chip. Offline.
Run: python3 -m unittest tests.test_r3_ranks_pages -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_ux104_p06 import whatif_result  # noqa: E402
from test_ux104_p19 import ladder  # noqa: E402

CSS = os.path.join(os.path.dirname(HERE), "ui", "css")


def css(name):
    with open(os.path.join(CSS, name), encoding="utf-8") as fh:
        return fh.read()


class WhatIf(unittest.TestCase):
    def test_stage_link_tops_the_page_and_stays_at_the_bottom(self):
        h = S.render_whatif(whatif_result(3), ["qxr", "t1"], "Zed", "qxr")
        lead = h[h.index("<p class=pans>"):]
        lead = lead[:lead.index("</p>")]
        self.assertIn("<span class=wistop>· <a href='/ladder?group=Zed&amp;tier=qxr#lmove'>Stage this move on the "
                      "Ladder →</a></span>", lead)
        self.assertEqual(h.count("Stage this move on the Ladder →"), 2)    # the top link and the bottom button
        self.assertGreater(h.rindex("Stage this move"), h.index("Files on disk"))

    def test_no_top_link_without_something_to_stage(self):
        same = S.render_whatif(whatif_result(3), ["qxr", "t1"], "Zed", "qxr", now="qxr")
        self.assertNotIn("wistop", same)                                   # the rank it has: nothing to stage
        none = {"moves": [], "notes": [], "instances": {}, "files_at": None, "grabs_at": None}
        self.assertNotIn("wistop", S.render_whatif(none, ["qxr", "t1"], "Zed", "qxr"))

    def test_tables_fold_with_their_counts(self):
        h = S.render_whatif(whatif_result(3), ["qxr", "t1"], "Zed", "qxr")
        self.assertIn("<details class=wifold><summary>Files on disk <span class=mut>(<b class=ok>3 up</b>, "
                      "<b>0 down</b>, 3 listed)</span></summary><table", h)
        self.assertIn("<details class=wifold><summary>Recent grabs <span class=mut>(<b class=ok>1 up</b>, "
                      "<b>0 down</b>, 1 listed)</span></summary>", h)
        self.assertNotIn("<details class=wifold open", h)                  # closed until opened
        self.assertIn("<details open><summary><h2>radarr</h2>", h)         # the library's own fold stays open

    def test_heading_names_the_rank_short_and_the_score_note(self):
        h = S.render_whatif(whatif_result(3), ["taoe", "t1"], "QxR", "taoe")
        self.assertIn("<h1>What if QxR moved to x265 Tier 5</h1>", h)
        self.assertIn(f"<title>What if QxR moved to {S._e(S.tier_word('taoe'))}", h)   # the tab's title whole
        self.assertIn("its rank's score plus your other formats", h)
        self.assertEqual(S.tier_short("t1"), "x264 Tier 1")
        self.assertEqual(S.tier_short("lq"), S.tier_word("lq"))             # brackets of a non-x265 name stay
        self.assertEqual(S.tier_short("qxr"), "x265 QxR")

    def test_a_group_name_is_escaped_in_the_top_link(self):
        h = S.render_whatif(whatif_result(3), ["qxr", "t1"], "Z'ed", "qxr")
        self.assertNotIn("Z'ed&", h)
        self.assertIn("Z%27ed", h)


def prefs_view(rows, until=3000):
    return {"library": "radarr", "libraries": ["radarr"], "until": until, "gap": 300, "rows": rows, "copies": [],
            "guards": [], "others": []}


ROW_A = {"name": "x265 SEV", "kind": "x265", "key": "sev", "cf": "x265 SEV", "score": 4700}
ROW_B = {"name": "x264 Tier 1", "kind": "x264", "key": "t1", "cf": "x264 Tier 1", "score": 1800}


class Styles(unittest.TestCase):
    def test_points_to_the_ladder(self):
        h = S.render_preferences(prefs_view([dict(ROW_A), dict(ROW_B)]))
        self.assertIn("href='/ladder?lib=radarr&amp;th=1#lband'", h)          # where upgrades stop is staged there
        self.assertNotIn("Score thresholds on <a href='/profiles'>", h)
        self.assertIn("href='/ladder?lib=radarr'", h)
        self.assertNotIn("class=prefcut", h)                                # 1.1.5: no rank table here


def prof_view(lib=None):
    live = {"quality": [], "delay": [], "release": []}
    return {"libraries": [
        {"instance": "radarr", "app": "radarr", "mode": "tiered", "live": live, "want": {}},
        {"instance": "kids", "app": "sonarr", "mode": "protect", "protected": True, "live": live, "want": {}}],
        "lib": lib, "at": "2026-12-21T00:00:00"}


class Profiles(unittest.TestCase):
    def test_lib_opens_its_fold(self):
        h = S.render_profiles(prof_view("radarr"))
        self.assertRegex(h, r"<section id='lib-radarr' class=fold[^>]*><details open>")
        h = S.render_profiles(prof_view("kids"))
        self.assertRegex(h, r"<section id='lib-kids' class=fold[^>]*><details open>")

    def test_no_pill_that_repeats_the_mode(self):
        h = S.render_profiles(prof_view("radarr"))
        other = h[h.index("<ul class=pfother>"):]
        other = other[:other.index("</ul>")]
        self.assertIn("Sonarr · Read only</span></li>", other)
        self.assertNotIn("pill", other)

    def test_picked_chip_is_the_ladders_outlined_pill(self):
        c = css("47-r112-e.css")
        self.assertIn("div.chips[role=navigation][aria-label=Libraries]>a.chip.on{background:var(--wash);"
                      "color:var(--text);border-color:var(--accent)}", c)
        self.assertIn(".lchips .lchip.on{border-color:var(--accent);background:var(--wash)", css("95-ladder.css"))
        h = S.render_profiles(prof_view("radarr"))
        self.assertIn("<div class=chips role=navigation aria-label='Libraries'><a class='chip on'", h)


if __name__ == "__main__":
    unittest.main()
