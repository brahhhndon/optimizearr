"""1.1.0 screenshot review, round 3 (review3-fix-1: A1, A3, A4, B3, B12 and C19). The Plex and Jellyfin / Emby date
fix card is an ordinary left-aligned card (no empty-state circle, no dangling colon); Activity's runs fold is its
card's heading; the rest is CSS in ui/css/27-review3-visual.css, whose rules are checked here and whose look was
measured in a browser (the report has the numbers)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "27-review3-visual.css"))


def card(h):
    return h.split("<section class=msempty>", 1)[1].split("</section>", 1)[0]


class DateFixCard(unittest.TestCase):
    """A1"""

    def test_plex_card_is_an_ordinary_card(self):
        h = S.render_plex({"configured": True, "jobs": {"plex-snapshot": {"enabled": False},
                                                        "plex-addedat": {"enabled": False}}})
        self.assertIn("<section class=msempty><h2>Plex date fix</h2>", h)
        self.assertNotIn("class='empty msempty'", h)
        c = card(h)
        self.assertNotIn("class=eic", c)                                   # no dashed circle (a stuck spinner)
        self.assertIn("so there is nothing to undo.</p>", c)               # a sentence, not a dangling colon
        self.assertNotIn("nothing to undo:", c)

    def test_jellyfin_and_emby_cards_too(self):
        for kind in ("jellyfin", "emby"):
            h = S.render_media({"configured": True, "server": kind, "label": T.MS_LABEL[kind],
                                "sections_set": False, "jobs": {"media-snapshot": {"enabled": True}}})
            c = card(h)
            self.assertTrue(c.startswith(f"<h2>{T.MS_LABEL[kind]} date fix</h2>"), kind)
            self.assertNotIn("class=eic", c)

    def test_its_off_button_is_left_aligned(self):
        self.assertIn("section.msempty div.pline.offbtn{display:flex;flex-direction:column;flex-wrap:nowrap;"
                      "align-items:flex-start;gap:6px}", CSS)
        # review 4 (B2): its off button has the one off look (dashed), not a solid dimmed one of its own
        self.assertNotIn("section.msempty div.pline.offbtn>button[disabled]", CSS)
        self.assertIn("27-review3-visual.css", S.css_files())


class ActivityRunsFold(unittest.TestCase):
    """C19: the runs fold is its card's heading"""
    FILES = [{"journal": "queue-20261214-100000.jsonl", "path": "/nowhere/queue-20261214-100000.jsonl",
              "rows": 2, "unknown": 0}]
    EV = [{"at": "2026-12-14T10:00:00", "kind": "write", "what": "plex: changed the Leaving Soon collection",
           "result": "ok", "call": "PUT /library/collections", "lib": "plex",
           "journal": "leaving-soon-20261214-100000.jsonl"}]

    def test_fold_inside_its_card(self):
        h = S.render_history(self.EV, "", files=self.FILES, cmd=lambda a: "x")
        self.assertIn(f"<section class='fold jruns' id=runs><details><summary><h2>{S.HISTORY_RUNS_ALL} "
                      "<span class=mut>(1)</span></h2></summary><table class='cards jtab'>", h)
        runs = h.split("id=runs>", 1)[1]
        self.assertLess(runs.index("</details></section>"), runs.index("<section class=hist>"))

    def test_undo_tab_keeps_its_plain_card(self):
        h = S.render_history(self.EV, "undo", files=self.FILES, cmd=lambda a: "x")
        self.assertNotIn("jruns", h)                                     # a table of its own there, no fold


class Rules(unittest.TestCase):
    def test_a3_clamp_on_whole_lines(self):
        self.assertIn(":is(p,div.fxone):has(+input.rmt:not(:checked)){overflow-clip-margin:content-box}", CSS)
        self.assertIn("@supports not (overflow-clip-margin:content-box)", CSS)

    def test_a4_title_head(self):
        self.assertIn("@media (min-width:761px){.toolbar>h1{padding-block:8px}", CSS)
        self.assertIn(".toolbar .tb form.tba>button .wt{display:none}}", CSS)
        # its wait stays in the hover text
        self.assertIn("can take a minute or two", S.ACT_HINT["releases"])

    def test_b3_organize_rows(self):
        self.assertIn("section.organize tr.own>td:first-child>div.v:has(>button.grip){display:flex;", CSS)
        self.assertIn("section.organize tr.own>td:first-child>div.v>button.grip{flex:none;margin:0}", CSS)
        self.assertIn("@media (min-width:761px){section.organize tr.own td.act div.btnrow{margin:-4px 0}}", CSS)

    def test_b12_small_alignment(self):
        for rule in ("div.v>label:has(>input.sw)~span.pill.p-rec{vertical-align:top}",
                     "form.ctl:has(>select+input[name=score]+button+span.hint)>span.hint{grid-column:2/span 2}",
                     "table:has(>colgroup.qcols) tr>th{background:transparent}",
                     "table.cards.setupt tr.cur{background:var(--wash)}",
                     ".toolbar>.live-upd:empty{position:absolute}.toolbar>.live-upd:empty+details.intro{margin-left:-4px}"):
            self.assertIn(rule, CSS)

    def test_c19_fold_gaps(self):
        for rule in ("details.hmore.cmpm{margin-bottom:0}", "ul.help+details.hmore>summary{padding-left:0}",
                     "form>label.tick:has(>input.sw):not(:has(>span,>div)){row-gap:0}"):
            self.assertIn(rule, CSS)

    def test_tokens_only(self):
        self.assertNotRegex(CSS, r"#[0-9a-fA-F]{3,8}\b|rgba?\(")
        self.assertNotIn("var(--violet)", CSS)


if __name__ == "__main__":
    unittest.main()
