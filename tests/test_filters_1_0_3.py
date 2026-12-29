"""Search, sort and filter, built once (filter_bar, row_filter, sort_rows, page_url's url_keep): To fix, the Activity
log, Leaving Soon, Storage (Space hogs and Copies side by side) and Indexers. Every value is escaped, every q / lib /
sort is checked (a rule ending in \\Z or a fixed list), an empty result says "Nothing matches" with Show all, and
pagers, sort headings, export links and a button's way back keep the filters. Made-up names only.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_page_routes as PR  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}
NOW = 1796000000
DAY = 86400


class Helpers(unittest.TestCase):
    def test_q_rule_ends_in_z_and_refuses_control_characters(self):
        self.assertTrue(S.FILTER_Q_RX.pattern.endswith("\\Z"))
        self.assertEqual(S.filter_q("  quiet orchard "), "quiet orchard")
        for bad in ("a\nb", "a\x00", "x" * 101, None, 5):
            self.assertEqual(S.filter_q(bad), "")
        self.assertEqual(S.filter_lib("radarr", LIBS), "radarr")
        for bad in ("lidarr", "radarr\n", "../x", None):
            self.assertEqual(S.filter_lib(bad, LIBS), "")

    def test_row_filter_and_sort_rows(self):
        rows = [{"t": "Bravo", "n": 2}, {"t": "alpha", "n": 3}, {"t": "Charlie", "n": 1}]
        self.assertEqual(S.row_filter(rows, "ALP", ("t",)), [rows[1]])
        self.assertEqual(S.row_filter(rows, "", ("t",)), rows)
        self.assertEqual(S.row_filter(rows, "3", (lambda r: r["n"],)), [rows[1]])
        keys = {"n": lambda r: r["n"]}
        self.assertEqual([r["n"] for r in S.sort_rows(rows, "n", "asc", keys)], [1, 2, 3])
        self.assertEqual([r["n"] for r in S.sort_rows(rows, "n", "desc", keys)], [3, 2, 1])
        self.assertEqual(S.sort_rows(rows, "nope", "asc", keys), rows)            # not in the fixed list: as is

    def test_page_url_carries_the_filters_while_a_page_renders(self):
        with S.url_keep(("/fix",), lib="radarr", q="quiet orchard", junk="x"):
            self.assertEqual(S.page_url("/fix", area="group"), "/fix?lib=radarr&q=quiet%20orchard&area=group")
            self.assertEqual(S.page_url("/fix", area="group", q=""), "/fix?lib=radarr&area=group")   # Show all
            self.assertEqual(S.page_url("/queue", lib="x"), "/queue?lib=x")          # another page: nothing carried
        self.assertEqual(S.page_url("/fix", area="group"), "/fix?area=group")      # and nothing after

    def test_nothing_matches_escapes_and_links_show_all(self):
        h = S.nothing_matches("<b>x</b>", "/fix?tab=problems")
        self.assertIn("Nothing matches “&lt;b&gt;x&lt;/b&gt;”", h)
        self.assertIn("<a href='/fix?tab=problems'>Show all</a>", h)


def fix_item(i, what, library="radarr", area="group", **kw):
    return dict({"id": f"g{i}", "area": area, "what": what, "library": library, "detail": "", "fix": "f",
                 "ignored": False, "cmd": None}, **kw)


class Fix(unittest.TestCase):
    ITEMS = [fix_item(1, "Quiet Orchard"), fix_item(2, "Long Harbor", "sonarr", detail="Long.Harbor.x264-GRP.mkv"),
             fix_item(3, "Pale River", path="/media/movies/Pale River (2020)/pale.mkv")]

    def test_every_tab_stays_while_searching(self):
        # a search that finds nothing in one tab must still let the owner look in the others
        h = S.render_fix(self.ITEMS, "group", libs=LIBS, q="no such words anywhere")
        bar = h[h.index("<div class=tabs>"):]
        bar = bar[:bar.index("</div>")]
        for t, (lbl, _) in S.FIX_TABS.items():
            self.assertIn(S._e(lbl), bar)

    def test_q_matches_what_detail_path_and_library(self):
        h = S.render_fix(self.ITEMS, "group", libs=LIBS, q="orchard")
        self.assertIn("Quiet Orchard", h)
        self.assertNotIn("Long Harbor", h)
        self.assertIn("Long Harbor", S.render_fix(self.ITEMS, "group", libs=LIBS, q="x264-grp"))
        self.assertIn("Pale River", S.render_fix(self.ITEMS, "group", libs=LIBS, q="pale river (2020)"))
        h = S.render_fix(self.ITEMS, "group", libs=LIBS, q="sonarr")
        self.assertIn("Long Harbor", h)
        self.assertNotIn("Quiet Orchard", h)

    def test_links_buttons_and_export_keep_q_and_lib(self):
        h = S.render_fix(self.ITEMS, "group", libs=LIBS, lib="radarr", q="orchard")
        self.assertIn("href='/fix?lib=radarr&amp;q=orchard&amp;tab=problems'", h)
        self.assertIn("href='/fix/export?lib=radarr&amp;q=orchard&amp;area=group&amp;fmt=csv'", h)
        # 1.1.2 (R18-05): a Hide's back names its row after them (&row=)
        self.assertIn("name='back' value='/fix?lib=radarr&amp;q=orchard&amp;area=group", h)
        self.assertIn("value='orchard'", h)                                       # the box shows it
        self.assertEqual(S.act_back("/fix?lib=radarr&q=orchard&area=group"), "/fix?lib=radarr&q=orchard&area=group")
        self.assertEqual(S.act_back("/fix?q=quiet%20orchard&tab=problems#r-fix-ab12"),
                         "/fix?q=quiet%20orchard&tab=problems#r-fix-ab12")
        self.assertEqual(S.act_back("/fix?q=<x>&tab=problems"), "/fix")
        self.assertEqual(S.act_back("/fix?lib=radarr&q=a&area=nope"), "/fix")
        self.assertEqual(S.hide_back("/fix?q=orchard&area=group&sort=what"), "/fix?q=orchard&area=group&sort=what")

    def test_nothing_matches_with_show_all_keeping_the_library(self):
        h = S.render_fix(self.ITEMS, "group", libs=LIBS, lib="radarr", q="nowhere")
        self.assertIn("Nothing matches “nowhere” in radarr", h)
        self.assertIn("<a href='/fix?lib=radarr&amp;area=group'>Show all</a>", h)

    def test_an_empty_tab_with_a_library_picked_names_it(self):
        h = S.render_fix([i for i in self.ITEMS if i["library"] != "sonarr"], tab="problems", libs=LIBS, lib="sonarr")
        self.assertIn("No problems in sonarr right now.", h)
        self.assertNotIn("No problems right now.", h)
        self.assertEqual(S.fix_empty_words(S.FIX_NEW_TAB, "sonarr"), "Nothing new in sonarr in the last two days.")
        self.assertEqual(S.fix_empty_words("problems"), S.FIX_EMPTY["problems"])
        self.assertNotIn("Nothing here now", h)

    def test_a_hostile_q_is_escaped_or_dropped(self):
        h = S.render_fix(self.ITEMS, "group", libs=LIBS, q="<script>'")
        self.assertNotIn("<script>'", h)
        self.assertIn("&lt;script&gt;&#x27;", h)
        self.assertIn("Quiet Orchard", S.render_fix(self.ITEMS, "group", libs=LIBS, q="a\r\nb"))   # refused: all rows

    def test_no_lib_rewrite_left(self):
        src = _testenv.service_source()
        self.assertNotIn('.replace("href=\'/fix?"', src)


class Activity(unittest.TestCase):
    EV = [{"at": "2026-12-12T10:00:00", "kind": "command", "what": "radarr: Search now", "result": "ok", "bad": False,
           "lib": "radarr", "item": None},
          {"at": "2026-12-12T09:00:00", "kind": "write", "what": "sonarr: rename", "result": "ok", "bad": False,
           "lib": "sonarr", "item": None},
          {"at": "2026-12-12T08:00:00", "kind": "config", "what": "config saved from Settings", "result": "ok",
           "bad": False}]

    def test_q_and_lib_filter_and_links_keep_them(self):
        h = S.render_history(self.EV, libs=LIBS, q="search")
        self.assertIn("radarr: Search now", h)
        self.assertNotIn("sonarr: rename", h)
        self.assertIn("href='/activity?q=search&amp;kind=write'", h)                 # the type pills keep it
        h = S.render_history(self.EV, libs=LIBS, lib="sonarr")
        self.assertIn("sonarr: rename", h)
        self.assertNotIn("config saved", h)
        self.assertIn("<option value='sonarr' selected>sonarr</option>", h)
        self.assertIn("href='/activity?lib=sonarr&amp;sort=when&amp;dir=asc'", h)      # the sort heading keeps it

    def test_empty_kinds_fold_into_one_line(self):
        # E36: a kind at zero is a link in one quiet line, not a tab; All entries and the open tab always show
        h = S.render_history(self.EV, libs=LIBS)
        bar = h[h.index("<div class='qf kinds'"):h.index("</div>", h.index("<div class='qf kinds'"))]
        self.assertIn(">All entries<", bar)
        self.assertIn(">Done by jobs<", bar)
        self.assertNotIn(">Webhooks<", bar)
        self.assertIn("<p class='mut kzero'>Empty so far: ", h)
        self.assertIn("href='/activity?kind=webhook'>Webhooks</a>", h)
        self.assertIn(">Webhooks<", S.render_history(self.EV, "webhook", libs=LIBS).split("kzero")[0])

    def test_pager_keeps_the_filter(self):
        ev = [dict(self.EV[0], at=f"2026-12-12T10:{i % 60:02d}:00") for i in range(S.HISTORY_PAGE + 5)]
        h = S.render_history(ev, libs=LIBS, q="search")
        self.assertIn("href='/activity?q=search&amp;page=2'", h)

    def test_nothing_matches(self):
        h = S.render_history(self.EV, libs=LIBS, q="nowhere")
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertIn("<a href='/activity'>Show all</a>", h)
        self.assertNotIn("Nothing yet", h)
        self.assertIn("Nothing yet", S.render_history([], libs=LIBS))
        h = S.render_history(self.EV, libs=LIBS, lib="lidarr")                        # not a library: no filter
        self.assertIn("config saved", h)

    def test_the_journals_and_undo_count_follow_the_search(self):
        files = [{"journal": "leaving-soon-20261213-073700.jsonl", "path": "/nonexistent/j", "rows": 2, "unknown": 0}]
        h = S.render_history(self.EV, libs=LIBS, files=files, cmd=lambda a: "x", q="nowhere")
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertNotIn(S.HISTORY_RUNS_ALL, h)
        h = S.render_history(self.EV, libs=LIBS, files=files, cmd=lambda a: "x", q="leaving soon")
        self.assertIn(S.HISTORY_RUNS_ALL, h)                               # found by its name in words


def ls_page(q=None, delete=False, past=True):
    rep = {"at": "2026-12-08T02:45:00", "mode": "apply", "libraries": [
        {"instance": "radarr", "section": "Movies", "added": [], "removed": [], "waiting": [], "failed": [],
         "skipped": {}, "in": [{"title": "Quiet Orchard", "id": 1, "reason": "not played in 400 days",
                                "entered": NOW - 3 * DAY, "deadline": NOW + 9 * DAY},
                               {"title": "Amber Field", "id": 2, "reason": "not played in 500 days",
                                "entered": NOW - 3 * DAY, "deadline": NOW + 2 * DAY}],
         "past_grace": [{"key": "tmdb:101", "id": 3, "title": "Pale River", "status": "in", "deadline": NOW - DAY,
                         "size": 4e9, "path": "/movies/Pale River", "reason": "last played 800 d ago", "ok": True,
                         "why": ""},
                        {"key": "tmdb:102", "id": 4, "title": "Long Harbor", "status": "in", "deadline": NOW - DAY,
                         "size": 9e9, "path": "/movies/Long Harbor", "reason": "never played", "ok": True,
                         "why": ""}]},
        {"instance": "sonarr", "section": "TV", "added": [], "removed": [], "waiting": [], "failed": [],
         "skipped": {}, "past_grace": [],
         "in": [{"title": "Slow Tide", "id": 7, "reason": "not played in 300 days", "entered": NOW - DAY,
                 "deadline": NOW + 20 * DAY}]}]}
    if not past:
        rep["libraries"][0]["past_grace"] = []
    d = {"now": "2026-12-08T09:00:00", "enabled": True, "collection": "Leaving Soon", "grace_days": 14,
         "unmonitor": True, "job": {"enabled": True}, "last_run": S.clean_ls_report(rep), "undo": None,
         "delete": {"enabled": delete, "max_per_batch": 10}, "seerr": False, "auth": True}
    return S.render_leaving_soon(d, LIBS, q=q)


class LeavingSoon(unittest.TestCase):
    def test_q_filters_last_run_and_past_grace(self):
        h = ls_page({"q": "orchard"})
        self.assertIn("Quiet Orchard", h)
        self.assertNotIn("Amber Field", h)
        self.assertNotIn("Slow Tide", h)
        self.assertIn("Nothing matches “orchard”", h)                         # past the grace period: none match
        self.assertIn("href='/leaving-soon#past-grace'>Show all", h)
        h = ls_page({"q": "/movies/long"})
        self.assertIn("Long Harbor", h)
        self.assertNotIn("Pale River", h)

    def test_lib_keeps_one_library(self):
        h = ls_page({"lib": "sonarr"})
        self.assertIn("Slow Tide", h)
        self.assertNotIn("Quiet Orchard", h)
        self.assertIn("Quiet Orchard", ls_page({"lib": "sonarr", "why": "Quiet Orchard"}))   # why's lib: no filter
        self.assertIn("Quiet Orchard", ls_page({"lib": "nope"}))

    def test_sort_title_deadline_and_size(self):
        def ls_page_(q):                 # the tables only (the summary above names the next deadline)
            h = ls_page(q)
            return h[h.index("<h2>Last run"):]
        h = ls_page_({"sort": "title"})
        self.assertLess(h.index("Amber Field"), h.index("Quiet Orchard"))
        h = ls_page_({"sort": "deadline"})
        self.assertLess(h.index("Amber Field"), h.index("Quiet Orchard"))           # soonest first
        h = ls_page_({"sort": "deadline", "dir": "desc"})
        self.assertLess(h.index("Quiet Orchard"), h.index("Amber Field"))
        h = ls_page_({"sort": "size"})
        self.assertLess(h.index("Long Harbor"), h.index("Pale River"))            # biggest first
        self.assertIn("<option value='size' selected>Order: size</option>", h)
        h = ls_page_({"sort": "<x>"})
        self.assertLess(h.index("Quiet Orchard"), h.index("Amber Field"))           # unknown: as the sync left them

    def test_nothing_matches_anywhere(self):
        h = ls_page({"q": "nowhere"})
        self.assertIn("Nothing matches “nowhere”. <a href='/leaving-soon'>Show all</a>", h)
        self.assertNotIn("Deleting is <b>off</b>. ", h)                           # not the "no title past grace" line

    def test_an_empty_past_grace_list_says_none_while_filtering(self):
        for q in ({"q": "orchard"}, {"lib": "radarr"}, {"sort": "title"}):
            h = ls_page(q, past=False)
            h = h[h.index("<section id=past-grace>"):]
            self.assertIn("No title is past its grace period. Deleting is <b>off</b>", h, q)
            self.assertNotIn("Nothing matches", h[:h.index("</section>")], q)
        h = ls_page({"q": "orchard"}, delete=True, past=False)                   # delete on: the same
        h = h[h.index("<section id=past-grace>"):]
        self.assertIn("No title is past its grace period right now.", h[:h.index("</section>")])


def hog(i, title, lib="radarr", size=9e9, score=10, codec="x264"):
    return {"lib": lib, "app": "radarr", "item": i, "file": i, "title": title, "year": 2020, "size": size,
            "hours": 2.0, "codec": codec, "quality": "Bluray-1080p", "score": score, "tmdb": 100 + i,
            "path": f"/media/movies/{title}/{title}.mkv"}


class Storage(unittest.TestCase):
    FILES = [hog(1, "Quiet Orchard", score=50), hog(2, "Long Harbor", score=-20, size=5e9),
             hog(3, "Pale River", "sonarr", score=200, codec="x265")]

    def hogs(self, q):
        return S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": self.FILES}, "libs": LIBS, "ov": {}}, q)

    def test_hogs_q_and_export_keep_it(self):
        h = self.hogs({"q": "harbor"})
        self.assertIn("Long Harbor", h)
        self.assertNotIn("Quiet Orchard", h)
        self.assertIn("/storage/export?view=hogs&amp;q=harbor", h)
        self.assertIn("Pale River", self.hogs({"q": "x265"}))
        h = self.hogs({"q": "nowhere"})
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertIn("<a href='/storage?view=hogs&amp;lib='>Show all</a>", h)      # clears a remembered library too
        self.assertIn("<a href='/storage?view=hogs&amp;lib='>Clear</a></form>", h)
        h = self.hogs({"q": "nowhere", "lib": "radarr"})
        self.assertIn("Nothing matches “nowhere” in radarr", h)
        self.assertNotIn(">Clear</a>", self.hogs({}))

    def test_hogs_sort_by_score(self):
        h = self.hogs({"sort": "score", "dir": "desc"})
        self.assertLess(h.index("Pale River"), h.index("Quiet Orchard"))
        self.assertLess(h.index("Quiet Orchard"), h.index("Long Harbor"))
        self.assertIn("aria-sort=descending><a class='srt desc' href='/storage?view=hogs&amp;show=largest&amp;"
                      "sort=score&amp;dir=asc#files'", h)
        rows = S.storage_hog_rows(self.FILES + [dict(hog(4, "No Score"), score=None)], {"sort": "score", "dir": "asc"})[0]
        self.assertEqual(rows[0]["title"], "No Score")                             # no score sorts lowest

    def test_the_first_press_shows_the_useful_end(self):
        h = self.hogs({"sort": "score", "dir": "desc"})
        for k, d in (("size", "desc"), ("gbh", "desc"), ("title", "asc")):
            self.assertIn(f"sort={k}&amp;dir={d}#files'", h, k)
        self.assertIn("sort=size&amp;dir=asc#files'", self.hogs({"sort": "size", "dir": "desc"}))
        ix = {"at": "2026-12-01T00:00:00", "days": 30, "grabs": 9, "indexers": [{"indexer": n, "grabs": 9, "success": 80, "x265": 5} for n in "ab"],
              "groups": [{"group": "GRP", "grabs": 9, "success": 80, "x265": 5}]}
        h = S.render_scorecard(ix)
        for k, d in (("grabs", "desc"), ("x265", "desc"), ("ggrabs", "desc"), ("gx265", "desc"), ("ok", "asc"), ("gok", "asc"), ("priority", "asc")):
            self.assertIn(f"href='/indexers?sort={k}&amp;dir={d}", h, k)

    def test_sorting_and_paging_open_at_the_table(self):
        """1.2.10 (X3-1)"""
        files = [hog(i, f"Film {i:03}", size=9e9 - i) for i in range(1, 250)] + [hog(900, "Theirs", "docs")]
        libs = dict(LIBS, docs={"mode": "protected"})
        h = S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": files}, "libs": libs, "ov": {}}, {"q": "film", "page": "2"})
        links = re.findall(r"<a [^>]*?href='(/storage\?[^']*)'", h)
        here = [x for x in links if x.endswith("#files")]
        self.assertTrue(any("sort=" in x for x in here) and any("page=" in x for x in here) and any("per=" in x for x in here), links)
        self.assertEqual([x for x in links if x not in here and re.search(r"[?;](?:sort|page|per)=", x)], [])
        self.assertTrue(all("q=film" in x for x in here))
        self.assertEqual(h.count("id=files"), 1)
        self.assertNotIn("#files", "".join(re.findall(r"href='(/storage/export[^']*)'", h)))

    def copies(self, q):
        files = [hog(1, "Quiet Orchard", size=9e9), dict(hog(5, "Quiet Orchard", "sonarr", size=4e9), tmdb=101,
                                                         app="radarr"),
                 dict(hog(2, "Amber Field", size=30e9)), dict(hog(6, "Amber Field", "sonarr", size=29e9), tmdb=102,
                                                              app="radarr")]
        return S._storage_copies({"files": {"files": files, "at": "x"}, "libs": LIBS, "arrs": {}}, q)

    def test_copies_q_and_sort(self):
        h = self.copies({})
        self.assertLess(h.index("Amber Field"), h.index("Quiet Orchard"))           # most back first
        h = self.copies({"sort": "title"})
        self.assertLess(h.index("Amber Field"), h.index("Quiet Orchard"))
        h = self.copies({"sort": "back", "dir": "asc"})
        cpsum = h[h.index("<table class=cpsum>"):]
        self.assertLess(cpsum.index("Quiet Orchard"), cpsum.index("Amber Field"))   # 4 GB back before 29 GB
        self.assertIn("href='/storage?view=copies&amp;sort=title&amp;dir=asc'", h)
        h = self.copies({"q": "orchard"})
        self.assertIn("Quiet Orchard", h)
        self.assertNotIn("Amber Field", h)
        self.assertIn("1 title kept twice at the same resolution", h)
        h = self.copies({"q": "nowhere"})
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertIn("<a href='/storage?view=copies&amp;lib='>Show all</a>", h)       # clears a remembered library too
        self.assertIn("<a href='/storage?view=copies&amp;lib='>Clear</a></form>", h)


class Indexers(unittest.TestCase):
    REP = {"at": "2026-12-08T03:00:00", "grabs": 30, "days": 30,
           "indexers": [{"indexer": "Harbor Index", "grabs": 10, "success": 90, "x265": 50, "priority": 25},
                        {"indexer": "Orchard Feed", "grabs": 20, "success": 40, "x265": 10, "priority": 25}],
           "groups": [{"group": "GRPA", "grabs": 3, "success": 100, "x265": 100},
                      {"group": "ZEBRA", "grabs": 9, "success": 50, "x265": 0}]}

    def test_q_filters_both_tables(self):
        h = S.render_scorecard(self.REP, q="orchard")
        self.assertIn("Orchard Feed", h)
        self.assertNotIn("Harbor Index", h)
        self.assertIn("Nothing matches “orchard” among the groups", h)
        self.assertIn("href='/indexers?q=orchard&amp;sort=indexer&amp;dir=asc'", h)
        h = S.render_scorecard(self.REP, q="zebra")
        self.assertIn("<div class=v>ZEBRA</div>", h)
        self.assertNotIn("<div class=v>GRPA</div>", h)

    def test_nothing_matches_has_no_header_only_table(self):
        h = S.render_scorecard(self.REP, q="nowhere")
        self.assertIn("Nothing matches “nowhere” in the scorecard table", h)
        self.assertIn("Nothing matches “nowhere” among the groups", h)
        self.assertNotIn("<table", h)                                             # nor its phone Sort: pills
        self.assertNotIn("class='qf sortp'", h)

    FLEET = {"prowlarr": {"indexer_health": {"days": 7, "rows": [
        {"id": 1, "name": "Harbor Index", "enable": True}, {"id": 2, "name": "Open Tracker", "enable": True}]},
        "sync": [{"arr": "radarr", "state": "drift", "missing": ["Open Tracker"], "extra": [], "local": []},
                 {"arr": "sonarr", "state": "ok", "missing": [], "extra": [], "local": []}]}}

    def test_q_filters_every_section(self):
        rep = dict(self.REP, indexer_health={"rows": [{"id": 1, "name": "Harbor Index"},
                                                      {"id": 2, "name": "Open Tracker"}]})
        h = S.render_scorecard(rep, fleet=self.FLEET, q="open tracker")
        health = h[h.index("<section id=health>"):h.index("<section id=sync>")]
        self.assertIn("Open Tracker", health)
        self.assertNotIn("Harbor Index", health)
        sync = h[h.index("<section id=sync>"):]
        sync = sync[:sync.index("</section>")]
        self.assertIn("radarr", sync)
        self.assertNotIn("sonarr", sync)                                          # the row that names it stays
        self.assertIn("Nothing matches “open tracker” in the scorecard table", h)
        self.assertIn("Nothing matches “open tracker” among the groups", h)
        self.assertLess(h.index("name=q"), h.index("<section id=health>"))          # the box is above them all
        h = S.render_scorecard(rep, fleet=self.FLEET, q="nowhere")
        for where in ("among Prowlarr&#x27;s indexers", "in the sync table", "in the scorecard table", "among all indexers",
                      "among the groups"):
            self.assertIn(f"Nothing matches “nowhere” {where}", h)
        self.assertNotIn("<table", h)
        # the All indexers fold sits in the health section, not in the sync section after it
        self.assertLess(h.index("All indexers: speed"), h.index("<section id=sync>"))
        h = S.render_scorecard(rep, fleet=self.FLEET, q="sonarr")                  # a library finds its sync row
        self.assertIn("sonarr", h[h.index("<section id=sync>"):])

    def test_release_groups_sort(self):
        h = S.render_scorecard(self.REP, "gx265", "desc")
        self.assertLess(h.index("<div class=v>GRPA</div>"), h.index("<div class=v>ZEBRA</div>"))
        self.assertIn("<section id=groups><details open>", h)
        h = S.render_scorecard(self.REP, "ggrabs", "desc")
        self.assertLess(h.index("<div class=v>ZEBRA</div>"), h.index("<div class=v>GRPA</div>"))
        self.assertIn("href='/indexers?sort=group&amp;dir=asc#groups'", h)
        h = S.render_scorecard(self.REP, "grabs", "desc")                          # the indexers' own column
        self.assertLess(h.index("Orchard Feed"), h.index("Harbor Index"))
        self.assertIn("<section id=groups><details>", h)


class QueueFiltered(unittest.TestCase):
    def test_a_filter_with_no_match_is_not_an_empty_queue(self):
        rep = {"at": "2026-12-08T03:00:00", "rows": [{"instance": "radarr", "downloadId": "a", "title": "Quiet Orchard",
                                                      "category": "stalled"}], "normal": [], "delayed": []}
        q = {"q": "nowhere"}
        h = S.render_queue(S.filter_queue(S.clean_report("queue", rep), q)[0], "report only", "cmd", libs=LIBS, q=q)
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertNotIn("The queue is empty", h)
        self.assertNotIn("The queue is clean", h)
        self.assertIn("Nothing is downloading.", S.queue_summary_html({}, {}, None, False, []))      # no filter: as before


class MismatchesFiltered(unittest.TestCase):
    MM = {"at": "2026-12-08T03:00:00", "instances": {
        "radarr": {"counts": {"naming": 1}, "rows": [{"title": "Heat", "item": 5, "cause": "naming", "name": "Heat.mkv",
                                                       "group": "G", "tier": "t1"}]},
        "sonarr": {"counts": {}, "rows": []}}}

    def page(self, q):
        mm, bar = S.filter_mismatches(self.MM, q)
        return S.render_mismatches(mm, lambda *a: [], bar=bar, q=q, libs=LIBS)

    def test_a_search_with_no_match_is_no_all_clear(self):
        h = self.page({"q": "nowhere"})
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertNotIn("No mis-scored files", h)
        h = self.page({"lib": "sonarr"})                                           # one clean library: said as such
        self.assertIn("<b>No mis-scored files in sonarr</b>", h)
        self.assertEqual(h.count("No mis-scored files"), 1)                       # said once, in the lead
        self.assertIn("<b>No mis-scored files</b>: every file", S.mismatches_lead({"instances": {}}))  # no filter
        # 1.1.10: every library is Read only: none was checked, so nothing is called right
        h = S.mismatches_lead({"instances": {}}, {"radarr": {"app": "radarr", "mode": "protect"}})
        self.assertNotIn("every file", h)
        self.assertIn("No library was checked", h)
        self.assertIn("ot checked: radarr", h)


class UpgradesFiltered(unittest.TestCase):
    REP = {"at": "2026-12-09T00:00:00", "days": 30, "instances": {
        "radarr": {"app": "radarr", "imports": 2, "counts": {"up": 1},
                   "recent": [{"title": "Quiet Orchard", "date": "2026-12-05T10:00:00", "release": "Q.x265-G",
                               "change": "up"}],
                   "flagged": [{"title": "Long Harbor", "flags": ["score went down"], "item": 4, "chain": []}]},
        "sonarr": {"app": "sonarr", "imports": 0, "counts": {}}}}

    def page(self, q):
        rep, bar = S.filter_upgrades(S.clean_report("upgrades", self.REP), q)
        return S.render_upgrades(rep, bar, libs=LIBS, q=q)

    def test_a_search_that_finds_nothing_says_so(self):
        h = self.page({"q": "nowhere"})
        self.assertIn("Nothing matches “nowhere”", h)
        self.assertIn("<a href='/upgrades?lib='>Show all</a>", h)
        self.assertNotIn("Nothing for you to do", h)
        h = self.page({"q": "nowhere", "lib": "radarr"})
        self.assertIn("Nothing matches “nowhere” in radarr", h)
        h = self.page({"q": "orchard"})                                     # an import matches, no looping title
        self.assertIn("No title under Replaced with worse, or back and forth matches", h)
        self.assertNotIn("Nothing for you to do", h)

    def test_a_library_filter_names_the_library(self):
        h = self.page({"lib": "sonarr"})
        self.assertIn("<b>Last 30 days in sonarr: 0 upgrades.</b></span> <span class=ln>Nothing for you to do.", h)
        self.assertNotIn("Last 30 days in", self.page({}))


class Routes(PR.Base):
    def test_each_page_takes_its_filters(self):
        for path in ("/fix?q=orchard&lib=radarr", "/fix/export?q=orchard&fmt=json", "/activity?q=orchard&lib=radarr",
                     "/leaving-soon?q=orchard&sort=size", "/storage?view=hogs&q=orchard&sort=score",
                     "/storage?view=copies&q=orchard&sort=title", "/indexers?q=orchard&sort=gok",
                     "/activity?q=%3Cscript%3E", "/fix?q=a%0Ab"):
            code, body = self.req("GET", path, self.ck)[0], self.req("GET", path, self.ck)[1].decode()
            self.assertEqual(code, 200, path)
            self.assertNotIn("<script>", body, path)


if __name__ == "__main__":
    unittest.main()
