"""1.1.2 live review (core area, second pass): the findings the first pass left (core-5's fold, core-6's one Stage
style, core-7's Suggestions head, core-10's one primary per Queue row, core-11's Queue columns, core-14's To fix row
width, core-15's tabs and counts, core-16's Often-watched list, core-17's arrow, core-19's Undo filter, core-20's
one select bar, core-21's banner). Offline, made-up names.
Run: python3 -m unittest tests.test_live_review_core2"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


def src(name):
    with open(os.path.join(ROOT, "service_parts", name), encoding="utf-8") as f:
        return f.read()


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class BeforeNowOneNumberASide(unittest.TestCase):
    """core-5: both sides by this tool today; Radarr/Sonarr's score at the time is in the fold"""

    def test_the_arr_score_at_the_time_is_in_the_fold(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 1940,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        h = S.loop_pair_html(pick)
        pair, fold = h.split("<details", 1)
        self.assertIn("<b class=wnsc>2,000</b>", pair)
        self.assertNotIn("1,940 Radarr", pair)
        self.assertNotIn("at the time", pair)
        self.assertIn("Radarr/Sonarr scored the replaced copy 1,940 at the time", fold)

    def test_one_scorer_says_nothing_more(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 2000,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        self.assertNotIn("the replaced copy", S.loop_pair_html(pick))


class OneStageStyle(unittest.TestCase):
    """core-6: the Ladder link is outlined like every other Stage; the words name where each is staged"""

    def test_ladder_link_is_never_the_green_button(self):
        it = row("dict", "Fakers", None, stage={"action": "/changes/move", "fields": {"group": "Fakers", "tier": "lq"},
                                                "label": "Stage: block this group"})
        html = S.fix_actions(it)
        self.assertIn("class='btn' href='/ladder?group=Fakers&amp;tier=lq#lmove'", html)
        self.assertNotIn("pri", html.split("</a>", 1)[0])

    def test_what_to_do_names_the_ladder_and_why_trash_goes_elsewhere(self):
        s = src("02_service.py")
        self.assertNotIn("on the Dictionarry tab (then", s)
        self.assertIn("Decide: stage the move on the Ladder", s)
        self.assertIn("it shows TRaSH's tier beside yours", s)


if __name__ == "__main__":
    unittest.main()
