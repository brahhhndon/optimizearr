"""Wanted: the arr-side order, a show's episodes under one heading, every library's lists, the calendar's date"""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


class Cli:
    def __init__(self):
        self.paths = []

    def get(self, path):
        self.paths.append(path)
        return {"totalRecords": 0, "records": []}


def ep(item, season, episode, title="Drunk History", date="2026-10-07", ep_id=None):
    return {"item": item, "title": title, "year": 2013, "season": season, "episode": episode,
            "ep_id": ep_id or item * 1000 + season * 100 + episode, "ep_title": f"E{episode}", "date": date}


LIBS = {"sonarr": {"app": "sonarr", "mode": "tiered"}, "radarr": {"app": "radarr", "mode": "tiered"}}


class Sort(unittest.TestCase):
    def test_the_arrs_own_sort_keys(self):
        for app, which, sort, key, d in (("sonarr", "missing", "newest", "episodes.airDateUtc", "descending"),
                                         ("sonarr", "cutoff", "oldest", "episodes.airDateUtc", "ascending"),
                                         ("sonarr", "missing", "title", "series.sortTitle", "ascending"),
                                         ("radarr", "missing", "newest", "movieMetadata.inCinemas", "descending"),
                                         ("radarr", "cutoff", "title", "movieMetadata.sortTitle", "ascending")):
            c = Cli()
            T._wanted_list(c, app, which, 2, sort)
            self.assertIn(f"sortKey={key}&sortDirection={d}", c.paths[0], (app, sort))
            self.assertTrue(c.paths[0].startswith(f"/wanted/{which}?page=2&"))
        c = Cli()
        T._wanted_list(c, "sonarr", "missing", 1, "../x")           # an unknown order falls back, never passes through
        self.assertIn("sortKey=episodes.airDateUtc&sortDirection=descending", c.paths[0])
        self.assertNotIn("..", c.paths[0])

    def test_service_validates_sort_and_caches_per_sort(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"sonarr": {"app": "sonarr"}}}
        with self.assertRaises(ValueError):
            svc.wanted("sonarr", 1, "random")
        with self.assertRaises(ValueError):
            svc.wanted("sonarr", 1, "title;rm")

    def test_back_urls(self):
        for ok in ("/wanted?lib=sonarr&sort=title", "/wanted?lib=sonarr&tab=cutoff&sort=oldest&page=3",
                   "/wanted?all=1", "/wanted?all=1&tab=cutoff&sort=title", "/wanted?all=1&tab=calendar"):
            self.assertEqual(S.act_back(ok), ok)
        for bad in ("/wanted?lib=sonarr&sort=newest", "/wanted?lib=sonarr&sort=x", "/wanted?all=1&tab=gaps",
                    "/wanted?all=1&sort=title&tab=cutoff", "/wanted?lib=sonarr&sort=title\n"):
            self.assertEqual(S.act_back(bad), "/fix", bad)
        self.assertEqual(S.wanted_href("sonarr", 2, "cutoff", "oldest"), "/wanted?lib=sonarr&tab=cutoff&sort=oldest&page=2")
        self.assertEqual(S.wanted_href("sonarr", None, "calendar", "title"), "/wanted?lib=sonarr&tab=calendar")
        self.assertEqual(S.wanted_all_href("cutoff", "newest"), "/wanted?all=1&tab=cutoff")


class Group(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def page(self, rows, **kw):
        d = {"instance": "sonarr", "app": "sonarr", "page": 1, "page_size": 50, "at": "2026-12-09T10:00:00",
             "errors": [], "missing": {"total": len(rows), "rows": rows}, "cutoff": {"total": 0, "rows": []},
             "calendar": []}
        return S.render_wanted(d, "sonarr", ["sonarr", "radarr"], LIBS, **kw)

    def test_a_shows_episodes_share_one_heading(self):
        rows = [ep(5, 4, 50, "30 for 30", "2026-11-23"), ep(7, 7, 3, date="2026-10-07"),
                ep(7, 7, 2, date="2026-09-30"), ep(7, 7, 1, date="2026-09-16"), ep(5, 4, 49, "30 for 30", "2026-09-16")]
        h = self.page(rows, sort="newest")
        # 1.0.8 A18: a series is one group under newest first, its episodes together under its newest
        self.assertEqual(h.count("class=grp"), 2)
        self.assertIn("Drunk History (2013)</a> <span class=mut>· 3 episodes", h)
        self.assertIn("30 for 30 (2013)</a> <span class=mut>· 2 episodes", h)
        self.assertLess(h.index("30 for 30"), h.index("Drunk History"))
        self.assertEqual(h.count("class=wsub"), 5)
        self.assertIn(">Search season 7</button>", h)                  # all one season: the season search
        self.assertIn("name='season' value='7'", h)
        self.assertEqual(h.count(">30 for 30 (2013)</a>"), 1)                       # one heading, not two rows
        self.assertIn("aria-current=page>Newest first", h)
        self.assertIn("href='/wanted?lib=sonarr&amp;sort=title'>Title A–Z", h)
        assert_scripts_ok(self, h)

    def test_one_season_search_per_season(self):
        # two seasons on the page: one Search season button each (QW47; the existing one-season search)
        h = self.page([ep(7, 7, 1), ep(7, 6, 9)])
        self.assertEqual(h.count("class=grp"), 1)
        self.assertIn(">Search season 6</button>", h)
        self.assertIn(">Search season 7</button>", h)

    def test_sort_kept_in_tabs_pager_and_back(self):
        h = self.page([ep(7, 7, i) for i in range(1, 3)], sort="oldest")
        self.assertIn("href='/wanted?lib=sonarr&amp;tab=cutoff&amp;sort=oldest'", h)
        self.assertIn("name=back value='/wanted?lib=sonarr&amp;sort=oldest#r-w-sonarr-7-", h)


class AllLibraries(unittest.TestCase):
    def reads(self):
        today = datetime.date.today().isoformat()
        son = {"app": "sonarr", "errors": ["cutoff: boom"],
               "missing": {"total": 174, "rows": [ep(7, 7, 3, date="2026-10-07"), ep(7, 7, 2, date="2026-09-30")]},
               "cutoff": {"total": 664, "rows": [ep(9, 1, 1, "Bluey", "2020-01-01")]},
               "calendar": [{"item": 3, "title": "Stick", "season": 2, "episode": 7, "ep_id": 1, "date": today}]}
        rad = {"app": "radarr", "errors": [],
               "missing": {"total": 12, "rows": [{"item": 2, "title": "Hacksaw Ridge", "year": 2016,
                                                  "date": "2026-10-01", "kind": "digital"},
                                                 {"item": 4, "title": "Undated"}]},
               "cutoff": {"total": 0, "rows": []}, "calendar": []}
        return [("sonarr", son), ("radarr", rad), ("kids", "timed out")]

    def test_missing_merged_in_order_with_totals(self):
        h = S.render_wanted(None, None, ["radarr", "sonarr", "kids"], LIBS, every=self.reads())
        self.assertIn("aria-current=page>Missing<span class=sr> </span><span class=c>186</span>", h)   # 174 + 12
        self.assertIn("Missing, every library", h)
        self.assertIn("<a href='/wanted?lib=sonarr'>sonarr<span class=sr> </span><span class=c>174</span>"
                      "<span class=cw> missing</span></a>", h)
        self.assertIn("Shows up to the first 50 of each library", h)
        self.assertLess(h.index("Drunk History"), h.index("Hacksaw Ridge"))    # 2026-10-07 before 2026-10-01
        self.assertLess(h.index("Hacksaw Ridge"), h.index("Undated"))          # no date: last
        self.assertIn("kids took too long to answer", h)       # the library named, in words
        self.assertIn("The exact error: <code>timed out</code>", h)
        self.assertNotIn("cutoff: boom", h)                                   # the other list's error stays there
        h = S.render_wanted(None, None, ["radarr", "sonarr"], LIBS, every=self.reads(), sort="title")
        self.assertLess(h.index("Drunk History"), h.index("Hacksaw Ridge"))
        h = S.render_wanted(None, None, ["radarr", "sonarr"], LIBS, every=self.reads(), sort="oldest")
        self.assertLess(h.index("S07E02"), h.index("Hacksaw Ridge"))          # 09-30, 10-01, 10-07
        # 1.0.8 A18: the series' later episode stays with it, under its first place
        self.assertLess(h.index("S07E03"), h.index("Hacksaw Ridge"))

    def test_cutoff_and_calendar_tabs(self):
        h = S.render_wanted(None, None, ["radarr", "sonarr"], LIBS, every=self.reads(), tab="cutoff")
        self.assertIn("Below cutoff, every library", h)
        self.assertIn("Bluey", h)
        self.assertIn("sonarr: cutoff: boom", h)
        h = S.render_wanted(None, None, ["radarr", "sonarr"], LIBS, every=self.reads(), tab="calendar")
        self.assertIn("<tr class='day today'>", h)
        self.assertIn("Stick", h)
        self.assertNotIn("Order", h)

    def test_unlisted_note(self):
        h = S.render_wanted(None, None, ["radarr", "sonarr"], LIBS, every=self.reads(), unlisted=9)
        self.assertIn("9 more Radarr/Sonarr found on this server aren't in the config", h)
        self.assertNotIn("found on this server", S.render_wanted(None, None, ["radarr", "sonarr"], LIBS,
                                                                  every=self.reads()))
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"binhex-radarr": {"app": "radarr"}}}
        svc.report = lambda kind: {"instances": {"binhex-radarr": {"app": "radarr"}, "binhex-radarr4k": {"app": "radarr"},
                                                 "binhex-sonarr-kids": {"app": "sonarr"},
                                                 "binhex-lidarr": {"app": "lidarr"}}}
        self.assertEqual(svc.wanted_unlisted(), 2)


class CalendarDate(unittest.TestCase):
    def test_the_date_inside_the_window(self):
        r = {"id": 1, "title": "Sense and Sensibility", "digitalRelease": "2026-10-25T00:00:00Z",
             "physicalRelease": "2026-12-15T00:00:00Z", "inCinemas": "2026-09-01T00:00:00Z"}
        row = T._wanted_row("radarr", r, ("2026-12-09", "2026-12-23"))
        self.assertEqual((row["date"][:10], row["kind"]), ("2026-12-15", "physical"))
        row = T._wanted_row("radarr", r)                                     # Missing keeps digital first
        self.assertEqual((row["date"][:10], row["kind"]), ("2026-10-25", "digital"))
        both = dict(r, inCinemas="2026-12-10T00:00:00Z")
        self.assertEqual(T._wanted_row("radarr", both, ("2026-12-09", "2026-12-23"))["kind"], "in cinemas")
        none_in = T._wanted_row("radarr", r, ("2027-01-01", "2027-01-14"))
        self.assertEqual(none_in["kind"], "digital")                         # none inside: as before


if __name__ == "__main__":
    unittest.main()
