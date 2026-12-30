"""Review round 6, section F3 (layout). Status' hero sentence is a line of its own on a phone; Changes' Apply steps are
numbered and sit right under the Apply… they are about; the formats Apply takes over show open; Setup's lines go in
the folds' order; the search box's script-off words fit a phone; To fix has no double rule over a group's box, its
4K HDR Set all… sits apart from Select these N, and a Broken now row whose detail is only the exact error lays it out
as the others do; Profiles keeps "3 settings" whole; Status' Problems tiles are one cell each. The look itself is
tools/layout_check.py's; ui/css/35-review6.css is checked here for its rules."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "35-review6.css"))
DEMO = None
RENDERED = {}


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)
    for p in ("/changes", "/setup", "/profiles"):
        RENDERED[p] = get(DEMO.port, p)[1]


def tearDownModule():
    DEMO.close()


class Css(unittest.TestCase):
    def test_served(self):
        self.assertIn("35-review6.css", S.css_files())

    def test_rules(self):
        # F3 1: the hero's gray sentence is a block of its own on a phone (not the broken state's flex row of counts)
        self.assertIn("@media (max-width:47.5em){section.needs.hero p.verdict>.vsub:not(:has(>.nw>.vdot)){display:block",
                      CSS)
        # F3 2: numbered steps; the box's lines use its whole width
        self.assertIn("ol.alist{margin:6px 0 0;padding-left:22px}", CSS)
        self.assertIn("div.applygo p,div.applygo li{text-wrap:wrap}", CSS)
        # F3 6: no second rule over a group's box after a card row on a phone
        self.assertIn("@media (max-width:47.5em){table.fixt.cards tr:not(.grp)+tr.grp>td{border-top:0}}", CSS)
        # F3 8: Set all… under the steps, Select these N at the top right
        self.assertIn("div.bgrp:has(>span.bwhole)>span.bwhole{grid-area:2/1/3/3", CSS)
        self.assertIn("div.bgrp:has(>span.bwhole)>a.bsel-g{grid-area:1/2}", CSS)


class Changes(unittest.TestCase):
    def test_steps_numbered_and_under_the_strip(self):
        h = RENDERED["/changes"]
        self.assertRegex(h, r"Apply the plan:</p><ol class=alist><li>Backups first")
        self.assertNotIn("Apply the plan:</p><ul", h)
        # the box comes right after the strip's Apply…, before the table and the takeover formats
        i_strip, i_box = h.index("<div class=applystrip>"), h.index("<div class='applygo near' id=applygo>")
        self.assertLess(i_strip, i_box)
        self.assertLess(i_box, h.index("What Apply changes"))
        self.assertLess(i_box, h.index("id=whose"))                  # 1.1.10: whose formats, in the takeovers' old place
        self.assertEqual(h.count("id=applygo"), 1)

    def test_takeover_folds_open(self):
        # 1.1.10: only a format the config hands over is taken over, so the demo's plan has none: a row made here
        h = S.own_replaced_html({"libraries": [{"instance": "radarr", "own": [
            {"name": "x265 Mine", "to": "x265 SEV", "how": "renamed", "same": "differs", "diff": ["only yours: a"]}]}]}, {})
        own = h[h.index("<h3 id=own-formats>"):]
        self.assertIn("<details class=ownfmt open><summary>", own)
        self.assertNotIn("<details class=ownfmt><summary>", h)

    def test_long_form_numbered_too(self):
        cs = {"plan": {"at": "x"}, "edits": []}
        form = S.render_apply_form(cs, {"at": "x"})
        if "Apply the plan:" in form:
            self.assertIn("<ol class=alist>", form)


class Setup(unittest.TestCase):
    def test_lines_in_the_folds_order(self):
        h = S.render_setup({"checklist": [["page password", True, ""], ["fleet job ran", False, "x"],
                                          ["private trackers", False, ""], ["phone alerts", False, ""]],
                            "setup_na": {"private trackers": "no torrent client is set up"}, "jobs": {}})
        self.assertLess(h.index("optional (not in the"), h.index("not needed here (not in the"))
        self.assertLess(h.index("<h2>Optional ("), h.index("<h2>Not needed here ("))

    def test_map_link_says_what_it_is(self):
        h = RENDERED["/setup"]
        if "class=st-map" in h:
            self.assertIn("<p class=st-map><span class=mut>What the plan does with the formats you already have:</span> "
                          f"<a href='{S.WIZARD_MAP_PATH}'>", h)


class Header(unittest.TestCase):
    def test_script_off_placeholder_fits_a_phone(self):
        p = S.page("Status", "")
        self.assertIn("placeholder='Jump to a page or title' ", p)
        self.assertIn("aria-label='Jump to a page or a title, or find a release name'", p)


class Profiles(unittest.TestCase):
    def test_setting_count_stays_whole(self):
        h = RENDERED["/profiles"]
        # review 7 (16): the "·" stays with the count too, never alone at a line's end
        self.assertRegex(h, r" <span class=lchg><span class=nw><span class=ldot>· </span>\d+ settings?</span> changes? on the next Apply")
        self.assertNotRegex(h, r"· <span class=nw>\d+ settings?</span>")


class FixRows(unittest.TestCase):
    def row(self, detail):
        it = {"id": "problem:sonarr-anime:x", "area": "problem", "library": "sonarr-anime",
              "what": "sonarr-anime answered with an error of its own", "detail": detail, "fix": "Look at its log.",
              "cmd": None, "link": None, "overlay": None, "ignored": False}
        h = S.render_fix([it], area="problem")
        return h[h.index("<span class=t>sonarr-anime answered"):]

    def test_only_the_exact_error_gets_its_own_line(self):
        r = self.row("The exact error: GET /api/v3/system/status: HTTP 500")
        self.assertIn("<div class=mut>sonarr-anime</div><div><small class=errd>The exact error: <code>", r)
        self.assertNotIn("sonarr-anime · The exact error", r)

    def test_words_then_exact_error_as_before(self):
        r = self.row("Or a proxy wants its own login. The exact error: HTTP 401 Unauthorized")
        self.assertIn("<div class=mut>sonarr-anime · Or a proxy wants its own login.</div><div><small class=errd>", r)


class StatusTiles(unittest.TestCase):
    def classes(self, n):
        rows = S.todo_row_widths([f"<li class='dec prob'><span>{i}</span></li>" for i in range(n)])
        return [re.match(r"<li class='([^']*)'>", r).group(1) for r in rows]

    def test_no_tile_spans_two_cells_beside_another(self):
        for n in (3, 4, 5, 7, 8):
            self.assertEqual(self.classes(n), ["dec prob"] * n, n)


class FixEmpty(unittest.TestCase):
    def test_no_row_help_without_rows(self):
        h = S.render_fix([], tab="suggestions")
        self.assertNotIn("Hide only hides a row here", h)
        self.assertNotIn("/fix/export", h)


if __name__ == "__main__":
    unittest.main()
