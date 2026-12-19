"""The owner's decision (2026-12-18): Setup's steps that don't count toward done have two names. "Optional" is a step
any server may skip (phone alerts); "Not needed here" is a step this server doesn't need (no torrent client, a static
connection, no Managed library). Each has its own pill, its own line under the count and its own fold; "N of M steps
done" counts neither, and a step of one kind never wears the other's name. Checked on render_setup and on the
rendered /setup of the demos (normal, --unraid --big, --empty)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402

OPT = "<span class='pill p-mut'>optional</span>"
NA = "<span class='pill p-mut'>not needed here</span>"
CL = [["page password", True, ""], ["config edited", True, ""], ["fleet job ran", False, "x"],
      ["guards working", False, ""], ["private trackers", False, ""], ["phone alerts", False, ""],
      ["sweep enabled", False, ""]]
NA_ = {"guards working": "a static connection", "private trackers": "no torrent client is set up"}


def fold(h, name):
    """the <section> of the fold whose heading starts with name ('' when the page has none)"""
    i = h.find(f"<h2>{name} (")
    if i < 0:
        return ""
    return h[h.rindex("<section", 0, i):h.index("</section>", i)]


def rows(h):
    """the step rows (not the header row)"""
    return [r for r in re.findall(r"<tr[ >].*?</tr>", h, re.S) if "<th" not in r]


class Render(unittest.TestCase):
    def setup(self, cl=CL, na=NA_, **kw):
        return S.render_setup(dict({"checklist": cl, "setup_na": na, "jobs": {}}, **kw))

    def test_each_kind_has_its_pill_its_line_and_its_fold(self):
        h = self.setup()
        self.assertIn("2 of 4 steps done.", h)                     # neither kind in the count
        self.assertIn("<span class=ln>2 more steps are not needed here (not in the 4).</span>", h)
        self.assertIn("<span class=ln>1 more step is optional (not in the 4).</span>", h)
        na, opt = fold(h, "Not needed here"), fold(h, "Optional")
        self.assertIn("<h2>Not needed here (2)</h2>", na)
        self.assertIn("<h2>Optional (1)</h2>", opt)
        self.assertEqual(na.count(NA), 2)
        self.assertEqual(opt.count(OPT), 1)
        self.assertIn("Private trackers?", na)
        self.assertIn("Get alerts on your phone", opt)
        self.assertIn("<h2>Done (2)</h2>", h)                      # the counted steps done, nothing else
        self.assertNotIn("Get alerts on your phone", fold(h, "Done"))
        self.assertNotIn("Private trackers?", fold(h, "Done"))

    def test_a_not_needed_step_never_says_optional_and_the_reverse(self):
        h = self.setup()
        for r in rows(fold(h, "Not needed here")):
            self.assertIn(NA, r)
            self.assertNotIn("optional", r.lower())
        for r in rows(fold(h, "Optional")):
            self.assertNotIn("not needed", r.lower())
        # and outside the two folds neither pill appears
        rest = h.replace(fold(h, "Not needed here"), "").replace(fold(h, "Optional"), "")
        self.assertNotIn(NA, rest)
        self.assertNotIn(OPT, rest)

    def test_the_optional_fold_is_open_while_unanswered(self):
        self.assertIn("<details open><summary><h2>Optional (1)", self.setup())
        self.assertIn(S.PHONE_ALERTS_ID, fold(self.setup(), "Optional"))           # No thanks is still there
        cl = [x if x[0] != "phone alerts" else ["phone alerts", True, ""] for x in CL]
        h = self.setup(cl)
        self.assertIn("<details><summary><h2>Optional (1)", h)                     # answered: folded
        self.assertIn("<span class='pill p-mut'>skipped</span>", fold(h, "Optional"))
        self.assertIn("<span class='pill p-ok'>done</span>", fold(self.setup(cl, notify_on=True), "Optional"))
        self.assertIn("<details><summary><h2>Not needed here (2)", h)              # never open on its own

    def test_a_step_needed_here_that_is_also_optional_is_not_needed(self):
        h = self.setup(na=dict(NA_, **{"phone alerts": "not here"}))
        self.assertEqual(fold(h, "Optional"), "")
        self.assertIn("<h2>Not needed here (3)</h2>", h)
        self.assertNotIn("optional (not in the", h)

    def test_no_kind_no_line_no_fold(self):
        cl = [x for x in CL if x[0] != "phone alerts"]
        h = self.setup(cl, {})
        self.assertNotIn("not needed here", h)
        self.assertNotIn("optional", h)
        self.assertEqual(fold(h, "Optional") + fold(h, "Not needed here"), "")

    def test_all_done_keeps_both_folds(self):
        cl = [[k, True, ""] for k, _, _ in CL if k not in NA_ and k != "phone alerts"] + [["phone alerts", False, ""]]
        h = self.setup(cl + [["guards working", False, ""]], {"guards working": "static"})
        self.assertIn("Set up: all 4 steps done", h)
        self.assertIn("<h2>Done (4) ✓</h2>", h)
        self.assertIn("<h2>Optional (1)</h2>", h)
        self.assertIn("<h2>Not needed here (1)</h2>", h)


class Demos(unittest.TestCase):
    """every demo renders /setup, and every row there wears the name of its own kind"""
    def check(self, **kw):
        demo = big_demo(**kw)
        try:
            st, h = get(demo.port, "/setup")
            self.assertEqual(st, 200)
            s = demo.svc.status()
            na = s.get("setup_na") or {}
            opt = [k for k, _ok, _h in s.get("checklist") or [] if k in S.SETUP_OPTIONAL and k not in na]
            counted = S.setup_counted(s.get("checklist"), na)
            self.assertRegex(h, rf"\b{len(counted)} steps done|\d+ of {len(counted)} steps done")
            if na:
                self.assertIn(f"<h2>Not needed here ({len(na)})</h2>", h)
                for r in rows(fold(h, "Not needed here")):
                    self.assertIn(NA, r)
                    self.assertNotIn("optional", r.lower())
            else:
                self.assertNotIn(NA, h)
            if opt:
                self.assertIn(f"<h2>Optional ({len(opt)})</h2>", h)
                for r in rows(fold(h, "Optional")):
                    self.assertNotIn("not needed", r.lower())
            else:
                self.assertNotIn(OPT, h)
            return na, opt
        finally:
            demo.close()

    def test_normal_demo(self):
        na, _ = self.check(state=None, unraid=False, big=False)
        self.assertIn("guards working", na)                  # a static connection: the safety checks aren't needed

    def test_big_demo(self):
        self.check()

    def test_empty_demo(self):
        self.check(state=None, unraid=False, big=False, empty=True)


if __name__ == "__main__":
    unittest.main()
