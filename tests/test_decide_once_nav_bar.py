"""1.1.2, the owner's decisions of 2026-12-21:

6. "to decide" counts each Suggestions or Storage list once (never its rows), and Status' Problems section is one
   line ("2 broken now · 124 more problems · 20 lists to decide"), each part a link to its place on To fix. The sidebar
   badge, Status and To fix say the same numbers on the big demo (make.py --unraid --big).
14. Below 1024 px the main pages sit in a bar of their own: a bottom bar on a phone, an icon rail on a tablet, with
   icons, short words and the sidebar's badges; More opens the whole menu (the menu's own tick box, no script)."""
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


def _count(html, marker, key):
    m = re.search(marker + r"[^>]*", html)
    v = re.search(r"\bdata-count-" + key + r"='(\d+)'", m.group(0)) if m else None
    return int(v.group(1)) if v else None


def _sidebar_fix_words(html):
    """the sidebar To fix badge's words (its screen-reader sentence) inside nav .links"""
    links = re.search(r"<div class=links>(.*?)</div><div class=nfoot|<div class=links>(.*)</nav>", html, re.S)
    body = links.group(1) or links.group(2)
    m = re.search(r"<a href='/fix'[^>]*>To fix(.*?)</a>", body, re.S)
    sr = re.search(r"<span class=sr>([^<]*)</span>", m.group(1)) if m else None
    return sr.group(1) if sr else ""


def _bar_badge(html, path):
    m = re.search(r"<a class='pb [^']*' href='" + re.escape(path) + r"'[^>]*>(.*?)</a>", html, re.S)
    n = re.search(r"aria-hidden=true>([\d,]+)</span>", m.group(1)) if m else None
    return int(n.group(1).replace(",", "")) if n else None


class TestDecideCount(unittest.TestCase):
    def test_each_list_counts_once(self):
        counts = {"newgroups": 4, "hdr": 5, "unmonitored": 400, "storage": 7, "torrents": 3, "loops": 17,
                  "tags": 2, "plex": 0}
        old = {"tags"}
        self.assertEqual(S.decide_areas(counts, old), ["hdr", "newgroups", "storage", "torrents", "unmonitored"])
        self.assertEqual(S.decide_count(counts, old), 5)
        self.assertEqual(S.decide_count(counts), 6)                 # the list from before the update, when not old
        self.assertEqual(S.decide_by_tab(counts, old), {"suggestions": 3, "storage": 2})
        self.assertEqual(S.decide_href({"storage": 3}), "/fix?tab=storage#to-decide")
        self.assertEqual(S.decide_href(counts), "/fix?tab=suggestions#to-decide")
        self.assertEqual(S.decide_count({}), 0)

    def test_fix_decide_line(self):
        h = S.fix_decide_line({"hdr": 5, "unmonitored": 400, "storage": 7})
        self.assertIn("id=to-decide data-count-decide='3'><b>3 lists to decide</b>", h)
        self.assertRegex(h, r"2 lists on Suggestions \(.*\) and 1 list on Storage ideas \(")
        self.assertEqual(S.fix_decide_line({"loops": 3}), "")
        self.assertIn("in what this filter shows", S.fix_decide_line({"hdr": 1}, filtered=True))


class TestStatusOneLine(unittest.TestCase):
    def test_verdict_links_and_no_lists(self):
        st = {"to_fix": {"loops": 17, "import": 93, "hdr": 5, "unmonitored": 400, "storage": 7}, "jobs": {},
              "pending_changes": 2}
        h = S.needs_you_html(st)
        self.assertIn("data-count-problems='110' data-count-decide='3'", h)
        self.assertIn("<a class=vlk href='/fix?tab=problems'><span class=nw><em>110</em> problems</span></a>", h)
        self.assertIn("<a class=vlk href='/fix?tab=suggestions#to-decide'>3 lists to decide</a>", h)
        self.assertIn("<a class=vlk href='/changes#plan'>2 changes staged</a>", h)
        # the per-area tiles and the To decide tiles are To fix's own now (Round 6's "Status keeps Problems" reversed)
        for gone in ("li class='th prob'>Problems", "dec prob", "dec tdc", "To decide <b>", "class=hgo"):
            self.assertNotIn(gone, h)


class TestNavBar(unittest.TestCase):
    def test_markup(self):
        n = S.nav_html("/queue", 7, {"/changes": (3, "warn"), "/apps": (2, "bad")})
        bar = re.search(r"<div class=pbar role=group aria-label='Main pages'>(.*?)</div>", n, re.S).group(1)
        self.assertEqual(re.findall(r"<span class=pl>([^<]+)</span>", bar), ["Status", "To fix", "Queue", "Changes",
                                                                           "More"])
        self.assertIn("<a class='pb pi-queue' href='/queue' aria-current=page>", bar)
        self.assertIn("title='Changes to apply'", bar)                  # the short word's full name on hover
        self.assertIn("<label for=navt class='pb pmore pi-more'>", bar)
        self.assertEqual(_bar_badge(n, "/fix"), 7)
        self.assertEqual(_bar_badge(n, "/changes"), 3)
        self.assertIn("2 in the menu to look at", bar)                  # More: the menu's sections added up
        # a bar item holds no hidden sentence (narrow by design): its name says the badge's words
        self.assertNotIn("class=sr", bar)
        self.assertIn("aria-label='Changes: 3 changes staged, not applied yet'", bar)
        # focus order: the bar's links, then More (the tick box), then the menu it opens
        self.assertLess(n.index("class=pbar"), n.index("<input type=checkbox id=navt"))
        self.assertLess(n.index("<input type=checkbox id=navt"), n.index("<div class=links>"))
        self.assertIn("aria-label='More: show the whole menu'", n)
        # CSP: no style or on… attribute in the nav
        self.assertNotRegex(n, r"\sstyle=|\son[a-z]+=")

    def test_bar_badge_follows_status_split(self):
        n = S.nav_html("/", None, {"fix_split": (2, 124)})
        self.assertEqual(_bar_badge(n, "/fix"), 2)                      # broken now, red, as the menu's count
        self.assertIn("2 broken now, 124 more problems", n)

    def test_css(self):
        css = S.CSS
        self.assertIn("nav .pbar{display:none}", css)
        self.assertIn("@media (max-width:47.9375em){", css)
        self.assertIn("@media (min-width:48em) and (max-width:63.9375em){", css)
        self.assertIn("nav:has(input.mtog:focus-visible) .pbar label.pmore{outline:2px solid var(--sidefocus)", css)
        for icon in ("status", "fix", "queue", "changes", "more"):
            self.assertIn(f"nav .pbar .pi-{icon}{{--ic:url(/ui/{icon}.svg)}}", css)
            self.assertTrue(S.ui_icon_svg(icon))
        # the tick box stays focusable below 1024 px (opacity 0, never display:none there)
        with open(os.path.join(ROOT, "ui", "css", "66-nav-bar.css")) as fh:
            self.assertNotRegex(fh.read(), r"input\.mtog\{[^}]*display:none")

    def test_live_redraw(self):
        with open(os.path.join(ROOT, "ui", "js", "lib", "live-nav.mjs")) as fh:
            js = fh.read()
        self.assertIn('nav.querySelectorAll(".pbar > a.pb")', js)
        self.assertIn('setBarBadge(more, p.nav.more ?? null)', js)


class TestBigDemoAgrees(unittest.TestCase):
    """the sidebar badge, the bottom bar, Status and To fix: one set of numbers on make.py --unraid --big"""

    @classmethod
    def setUpClass(cls):
        cls.pages = {}
        with big_demo(state=None) as d:
            for p in ("/", "/fix", "/fix?tab=suggestions", "/fix?tab=storage"):
                st, h = get(d.port, p)
                assert st == 200, (p, st)
                cls.pages[p] = h

    def test_counts_agree(self):
        home, fix = self.pages["/"], self.pages["/fix"]
        b = _count(home, r"<p class=verdict", "broken") or 0
        m = _count(home, r"<p class=verdict", "problems") or 0
        dec = _count(home, r"<p class=verdict", "decide")
        self.assertTrue(m and dec, (b, m, dec))
        words = S.split_words((b, m))
        # the sidebar's To fix badge, on Status and on To fix
        self.assertEqual(_sidebar_fix_words(home), words)
        self.assertEqual(_sidebar_fix_words(fix), words)
        # the bottom bar's To fix: broken now while there is one, else the problems
        self.assertEqual(_bar_badge(home, "/fix"), b or m)
        # To fix: its Problems tab counts Broken now's rows and the more problems
        tab = re.search(r"<a href='/fix\?tab=problems'[^>]*>Problems<span class=sr> </span><span class=c>(\d+)</span>",
                        fix)
        self.assertEqual(int(tab.group(1)), b + m)
        # To decide: Status' number is the line on To fix's Suggestions and Storage tabs
        for p in ("/fix?tab=suggestions", "/fix?tab=storage"):
            self.assertEqual(_count(self.pages[p], r"<p class='mut fxdec'", "decide"), dec, p)
        self.assertIn(f"{S.decide_words(dec)}</a>", home)

    def test_decide_is_one_per_list(self):
        # every Suggestions and Storage section chip that counts (not the lists from before the update) is one
        chips = 0
        for p in ("/fix?tab=suggestions", "/fix?tab=storage"):
            idx = re.search(r"<div class=sidx role=navigation[^>]*>(.*?)</div>", self.pages[p], re.S)
            # a chip with a count (<b class=c>): not the notes-only lists, not the ones from before the update
            chips += len(re.findall(r"<a class='sp[^']*'[^>]*>[^<]*<b class=c>\d+</b></a>", idx.group(1)))
        self.assertEqual(_count(self.pages["/"], r"<p class=verdict", "decide"), chips)

    def test_status_is_one_line(self):
        home = self.pages["/"]
        hero = re.search(r"<section class='needs hero.*?</section>", home, re.S).group(0)
        self.assertNotIn("dec prob", hero)
        self.assertNotIn("dec tdc", hero)
        self.assertRegex(hero, r"<a class=vlk href='/fix\?tab=problems[^#']*'>")
        self.assertRegex(hero, r"<a class=vlk href='/fix\?tab=suggestions[^#']*#to-decide'>")


if __name__ == "__main__":
    unittest.main()
