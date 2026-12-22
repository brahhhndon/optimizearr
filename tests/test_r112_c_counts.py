"""1.1.2 fix batch C, items 1 to 3: To fix's length and its one Broken now count, on three demo states (the default,
--broken and a fresh one with nothing found). Status' split (broken now, more problems) is To fix's: the red Broken
now rows are Status' own, the amber one (stopped itself) is counted with the problems, and each tab's number is the
sum of its section chips. Offline; the demo's made-up library only."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

PAGES = {}


def pages(mode):
    if mode not in PAGES:
        kw = {"broken": mode == "broken", "empty": mode == "empty"}
        with big_demo(state=None, unraid=False, big=False, **kw) as d:
            got = {p: get(d.port, p)[1] for p in ("/", "/fix", "/fix?area=import", "/fix?area=problem")}
            got["split"] = d.svc.broken_now()["split"] if hasattr(d, "svc") else None
        PAGES[mode] = got
    return PAGES[mode]


def chips(h):
    """the section index's chips on a To fix tab: {href: n}"""
    box = re.search(r"<div class=sidx.*?</div>", h, re.S)
    return [int(n.replace(",", "")) for n in re.findall(r"<b class=c>([\d,]+)</b>", box.group(0))] if box else []


def tab_n(h, tab):
    m = re.search(r"<a [^>]*href='/fix\?tab=" + tab + r"'[^>]*>[^<]*(?:<span class=sr> </span>)?<span class=(?:c|'c zero')>([\d,]+)</span>", h)   # core-15: 0 is gray
    return int(m.group(1).replace(",", "")) if m else None


class Length(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(S.FIX_PREVIEW, 4)
        self.assertEqual(S.FIX_PAGE, 25)
        self.assertEqual(S.FIX_BAND_SHOWN, 10)

    def test_tab_preview_rows(self):
        h = pages("default")["/fix"]
        for sec in re.findall(r"<section class='fold[^']*' id=([a-z]+)>(.*?)</section>", h, re.S):
            if sec[0] == "problem":
                continue
            # live review core-4: a section of FIX_PREVIEW + 1 rows shows them all (never "Showing 4 of 5")
            self.assertLessEqual(len(re.findall(r"<tr id='r-fix-", sec[1])), S.FIX_PREVIEW + 1, sec[0])

    def test_area_page_at_most_a_page(self):
        h = pages("default")["/fix?area=import"]
        self.assertLessEqual(len(re.findall(r"<tr id='r-fix-", h)), S.FIX_PAGE)

    def test_footer_in_the_headings_unit(self):
        rows = [{"area": "import", "ignored": False}] * 3 + [{"area": "import", "ignored": False, "resolved": True}]
        w = S.fix_more_todo(rows[:1], rows, "/fix?area=import")
        self.assertIn("Showing 1 of 3 to do", w)
        self.assertIn("+1 resolved", w)


class OneBrokenNow(unittest.TestCase):
    def check(self, mode):
        p = pages(mode)
        h = p["/fix"]
        n_tab = tab_n(h, "problems")
        self.assertIsNotNone(n_tab, mode)
        self.assertEqual(sum(chips(h)), n_tab, mode)          # the tab's number is its chips added up
        red = re.search(r"<section class='fold bad' id=problem>.*?<span class=mut>\((\d+)\)</span>", h, re.S)
        split = p["split"]
        if split is not None:
            self.assertEqual(int(red.group(1)) if red else 0, split[0], mode)
            self.assertEqual(n_tab, split[0] + split[1], mode)

    def test_default(self):
        self.check("default")

    def test_broken(self):
        self.check("broken")
        t = text(pages("broken")["/fix"])
        self.assertIn("Stopped itself, nothing removed (1)", t)
        st = text(pages("broken")["/"])
        m = re.search(r"(\d+) broken now, (\d+) more problems", st)
        self.assertIn(f"{m.group(1)} broken now · {m.group(2)} more problems", t)

    def test_empty(self):
        self.check("empty")
        self.assertNotIn("finish Setup first", pages("empty")["/fix"])

    def test_pre_wizard_words(self):
        w = S.fix_pre_wizard_html({"setup": ["page password"], "setup_done": (0, 10)})
        self.assertIn("Nothing to fix yet: finish Setup first", w)
        self.assertIn("Step 1 of 10", w)
        self.assertEqual(S.fix_pre_wizard_html({"setup": [], "setup_done": (10, 10)}), "")


class StaleCheck(unittest.TestCase):
    """R04-4: a check whose last run failed is named as one (its rows are from an older run), never an all-clear"""

    def test_failed_check_is_named(self):
        old = S.JOB_INFO_FN
        try:
            S.JOB_INFO_FN = lambda n: {"last": "2026-12-19T01:00:00", "enabled": True,
                                       "rc": 2 if n == "import-check" else 0, "summary": "made up"}
            when_, stale = S.fix_checked_state()
        finally:
            S.JOB_INFO_FN = old
        self.assertEqual(stale, ["Broken file check (its last run failed)"])
        self.assertTrue(when_.startswith("The other checks last ran"))


if __name__ == "__main__":
    unittest.main()
