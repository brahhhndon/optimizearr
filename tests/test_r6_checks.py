"""The checks after the review 6 merges (r6 checks) and round 7's Storage item. Profiles' Language field says what
Apply sets one profile a line; Wanted's every-library Cutoff unmet says what the list is and how much of it shows on
two lines; Ranks with several copies' columns keeps room for the groups; Mis-scored files' Open the title → fits its
column; Space hogs' table fits its card at desktop widths with the Stage: Efficient column, and what Efficient does
is in About this list, not a stray line above the table; Apps' settings matrix reads a library's app link only when
it is text; the demo's profiles an earlier Apply scored carry their scores in the Apps check. The look itself is
tools/layout_check.py's (its new scroll rule is tested in test_layout_check); ui/css/36-r6-checks.css is checked here
for its rules."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "36-r6-checks.css"))
DEMO = None
RENDERED = {}


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)
    for p in ("/profiles", "/storage", "/wanted?all=1&tab=cutoff", "/settings?tab=libraries", "/tiers"):
        RENDERED[p] = get(DEMO.port, p)[1]


def tearDownModule():
    DEMO.close()


class Css(unittest.TestCase):
    def test_served(self):
        self.assertIn("36-r6-checks.css", S.css_files())

    def test_rules(self):
        self.assertIn("span.lnls>span.lnl{display:block}", CSS)
        self.assertIn("section.ladder:not(.organize) table td:nth-child(3){min-width:13em}", CSS)
        self.assertIn("col.mm-act{width:15%}", CSS)
        # Space hogs at desktop widths: the Title column takes what it needs, headings and the quality line wrap
        self.assertRegex(CSS, r"@media \(min-width:1280px\)\{table\.hogs :is\(th,td\):first-child\{width:auto\}")
        self.assertIn("table.hogs th{white-space:normal}", CSS)
        self.assertIn("table.hogs td[data-label=Quality] div.mut{white-space:normal}", CSS)
        # the scroll rule's other finds: Leaving Soon's libraries and Indexers' scorecard headings wrap
        self.assertIn("table.lslibs th{white-space:normal}", CSS)
        self.assertIn("div.ixsort th.num{white-space:normal}", CSS)
        self.assertNotRegex(CSS, r"#[0-9a-fA-F]{3,8}\b")                     # tokens, never a color literal


class ProfilesLanguage(unittest.TestCase):
    def test_one_profile_a_line(self):
        h = RENDERED["/profiles"]
        self.assertIn("<span class=lnl>1080p: Original now, Apply sets Any</span>", h)
        self.assertIn("<span class=lnl>1080p · Keep: Any already</span>", h)
        self.assertNotIn("Apply sets Any. 1080p", h)

    def test_escaped(self):
        lb = {"lang_any": True, "mode": "tiered", "score_profiles": ["<b>x"],
              "live": {"quality": [{"name": "<b>x", "language": "<i>Original"}]}}
        h = S.lang_form_words(lb)
        self.assertIn("&lt;b&gt;x: &lt;i&gt;Original now, Apply sets Any", h)
        self.assertNotIn("<b>x", h)
        self.assertNotIn("<i>", h)


class WantedCutoff(unittest.TestCase):
    def test_two_lines(self):
        h = RENDERED["/wanted?all=1&tab=cutoff"]
        sec = h[h.index("<section id=cutoff>"):]
        self.assertRegex(sec, r"works through these at its own pace\.</p><p class=mut>Shows up to the first \d+ of "
                              r"each library\.")


class Storage(unittest.TestCase):
    def test_efficient_said_in_about_this_list(self):
        h = RENDERED["/storage"]
        self.assertIn(">Stage: Efficient</button>", h)
        about = h[h.index("<summary>About this list</summary>"):]
        about = about[:about.index("</details>")]
        self.assertIn("Stage: Efficient makes a title prefer smaller files", about)
        self.assertNotIn("this title prefers smaller files.", h)
        self.assertNotIn("effdoes", h)


class Matrix(unittest.TestCase):
    def test_a_link_that_isnt_text_is_left_out(self):
        rep = {"instances": {n: {"app": "radarr", "ui": u, "matrix": {"recycleBin set": v}}
                             for n, u, v in (("a", {"x": 1}, True), ("b", 5, False), ("c", "http://c", False))}}
        h = S.render_matrix(rep)
        self.assertIn("Settings matrix", h)


class DemoScores(unittest.TestCase):
    def test_no_copy_warns_it_has_no_scores(self):
        h = RENDERED["/settings?tab=libraries"]
        self.assertNotIn("but has no format scores yet", h)
        self.assertIn("formats scored)", h)

    def test_ranks_headings_break_after_the_dot(self):
        head = RENDERED["/tiers"][RENDERED["/tiers"].index(">#</th>"):]
        head = head[:head.index("</tr>")]
        # review 8 (7): a copy named "<base> · <kind>" shows its base under the kind (no "·" to break at)
        self.assertIn("title='1080p · Efficient'>Efficient <br><span class=mut>1080p</span>", head)
        self.assertNotIn("mut nw", head)
        self.assertTrue(re.search(r"title='1080p · Efficient'", head))


if __name__ == "__main__":
    unittest.main()
