"""Second live check of 2026-12-21, phone and tablet (recheck-mobile): what was still open after the first fixes.

- To fix's ticked bar at 390 px: "30 selected:" left the first button "Hide 30 da…". The button and More keep their
  whole words; the count takes the rest (two lines at most); under 480 px the switch says "More".
- mobile-6: a section's What to do box and its steps sit behind one "What to do" line on a phone; a warning that the
  list is old stays on show.
- mobile-4: on a tablet the Ladder's rank is one row (name, score and Set, ▲▼ move to Move All…).
- mobile-20: the load report's per-library RSS calls have a comma too.
Run: python3 -m unittest tests.test_live_recheck_mobile"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as fh:
        return fh.read()


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Pick a release yourself. Or keep the copy you have. Or let the upgrade search skip it.",
                 "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class TickedBarOnAPhone(unittest.TestCase):
    def test_the_switch_says_more_with_actions_apart(self):
        h = S.bulk_bar("bx1", S.BULK_HIDE_POST, "/fix", ["<button class=bfirst>Hide 30 days</button>"], "note",
                       more=["<button>Other</button>"])
        self.assertIn("aria-hidden=true>More<span class=bmw> actions</span></label>", h)
        # its own name for a screen reader is unchanged
        self.assertIn("aria-label='More actions for the ticked rows'", h)

    def test_the_button_never_shrinks_and_the_count_takes_the_rest(self):
        css = read("ui", "css", "83-core-live2.css")
        tail = css[css.index("mobile (second live check)"):]
        self.assertIn("form.bulk.bmbar>button.bfirst{flex:0 0 auto;max-width:none;overflow:visible}", tail)
        self.assertIn("form.bulk.bmbar>span.qk-sel:not(:empty){flex:1 1 0;min-width:min-content;", tail)
        self.assertIn("-webkit-line-clamp:2", tail)
        self.assertIn("@media (max-width:30em){form.bulk.bmbar>label.bmtl span.bmw{display:none}}", tail)
        # the bar's no-wrap guard of the layout check stays (the first button starts from no width there)
        self.assertIn("@media (max-width:47.5em){form.bulk.bmbar>button.bfirst{flex:1 1 0;max-width:max-content}}", css)


class WhatToDoFold(unittest.TestCase):
    def test_the_fold_goes_before_the_box(self):
        h = S.fix_guide_fold("loops", "<div class=howto>box</div>", "<div class=stepsall>steps</div>")
        self.assertEqual(h, "<input type=checkbox class=wtdt id='wtd-loops' aria-label='Show what to do'>"
                            "<label class=wtdl for='wtd-loops' aria-hidden=true>What to do</label>"
                            "<div class=howto>box</div><div class=stepsall>steps</div>")
        self.assertEqual(S.fix_guide_fold("loops", "", ""), "")

    def test_a_section_with_shared_advice_gets_it(self):
        rows = [row("loops", f"T{n}") for n in range(3)]
        h = S.render_fix(rows, area="loops")
        self.assertIn("<div class=howto>", h)
        self.assertLess(h.index("class=wtdt id='wtd-loops'"), h.index("<div class=howto>"))
        self.assertEqual(h.count("class=wtdt"), 1)

    def test_the_css(self):
        css = read("ui", "css", "79-mobile-live.css")
        part = css[css.index("mobile-6 (second live check)"):]
        self.assertIn("input.wtdt,label.wtdl{display:none}", part)
        self.assertIn("input.wtdt:not(:checked)~div.stepsall,input.wtdt:not(:checked)~div.howto:not(:has(div.hold)),"
                      "\ninput.wtdt:not(:checked)~div.howto>div>:not(div.hold){display:none}", part)
        self.assertIn("min-height:2.75em", part)


class TabletLadder(unittest.TestCase):
    def test_one_row_up_to_720(self):
        """1.1.5's Ladder: a rank is one line (place, name, score, the fold's arrow) on a tablet too, its text
        may grow, and a finger gets 2.75rem (44px) for each control in the fold"""
        css = read("ui", "css", "95-ladder.css")
        part = css[css.index("@container lmain (max-width:45rem){"):]
        self.assertIn("grid-template-columns:1.15rem minmax(0,1fr) auto 1rem;", part)
        self.assertIn("details.lfold>summary{height:3.4rem;", part)
        touch = part[part.index("@media (pointer:coarse),(max-width:47.5em){"):]
        self.assertIn("input:not([type=checkbox])),details.lsd li button{min-height:2.75rem}", touch)


class LoadReportCommas(unittest.TestCase):
    def test_each_librarys_line_has_a_comma(self):
        src = read("arrtool_parts", "page_reads.py")
        self.assertIn("indexer(s) = ~{calls:,} calls/day", src)


if __name__ == "__main__":
    unittest.main()
