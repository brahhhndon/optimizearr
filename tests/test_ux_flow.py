"""Daily-flow pages (the UX review's B2 batch): Status links, the per-title upgrades table, Find beyond the audit,
To fix's resolved rows and New tab, Storage, Tasks history, the Activity log, Queue, Logs and Explain. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
import test_container as C  # noqa: E402
from test_ui import Server, wj  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "radarr-4k": {"app": "radarr", "mode": "protect"}}


def upgrades_report(at="2026-12-04T09:00:00", rows=None):
    return {"at": at, "days": 30, "instances": {"radarr": {"app": "radarr", "imports": 2, "counts": {"up": 1, "down": 1},
                                                           "recent": rows if rows is not None else [
        {"title": "Edge of Tomorrow", "item": 25, "date": "2026-12-04T08:00:00Z", "change": "down",
         "release": "Edge.of.Tomorrow.2014.1080p.BluRay.x264-GRP", "codec": "x264", "old_codec": "x265",
         "score": 900, "old_score": 2800, "tier": "x264 Tier 1", "old_tier": "x265 QxR", "size": 12e9,
         "old_size": 5e9},
        {"title": "Prisoners", "item": 27, "date": "2026-11-20T08:00:00Z", "change": "up",
         "release": "Prisoners.2013.1080p.BluRay.x265-QxR", "codec": "x265", "old_codec": "x264", "score": 2800,
         "old_score": 900, "size": 4e9, "old_size": 11e9}]}}}


class StatusLinks(unittest.TestCase):
    def test_recent_upgrades_link_titles_and_explain_downgrades(self):
        rows = S.recent_upgrades_feed(upgrades_report())
        self.assertEqual(rows[0]["item"], 25)
        h = S.render_recent_upgrades(rows, "2026-12-04T12:00:00", LIBS)
        self.assertIn("href='/title?lib=radarr&amp;id=25'>Edge of Tomorrow</a>", h)
        self.assertIn("href='/explain?title=Edge.of.Tomorrow.2014.1080p.BluRay.x264-GRP&amp;instance=radarr'", h)
        # an upgrade gets no Explain link; an unknown library gets no title link
        self.assertEqual(h.count("Explain</a>"), 1)
        self.assertNotIn("<a class=tl", S.render_recent_upgrades(rows, None, {}))

    def test_item_must_be_a_plain_positive_int(self):
        rep = upgrades_report(rows=[{"title": "X", "item": True, "date": "2026-12-04T08:00:00Z"},
                                    {"title": "Y", "item": "7", "date": "2026-12-04T08:00:00Z"}])
        self.assertEqual([r["item"] for r in S.recent_upgrades_feed(rep)], [None, None])

    def test_recent_searches_from_the_history_tail(self):
        d = os.path.join(C.tempfile.mkdtemp(), "s")
        os.makedirs(d)
        with open(os.path.join(d, "sweep-history.jsonl"), "w") as fh:
            fh.write("not json\n")
            fh.write(json.dumps({"at": "2026-12-04T10:00:00Z", "instance": "radarr", "id": 5, "title": "Heat <x>",
                                 "season": "", "result": "grabbed", "release": "Heat.1995.x265-QxR"}) + "\n")
            fh.write(json.dumps({"at": "2026-12-04T11:00:00Z", "guard": "queue", "result": "waiting"}) + "\n")
            fh.write(json.dumps({"at": "2026-12-04T11:30:00Z", "instance": "sonarr", "id": 9, "title": "Andor",
                                 "season": 2, "result": "searched"}) + "\n")
        rows = S.recent_searches(d)
        self.assertEqual([r["title"] for r in rows], ["Andor", "Heat <x>"])      # newest first, guards skipped
        h = S.render_recent_searches(rows, "2026-12-04T12:00:00", LIBS)
        self.assertIn("href='/title?lib=sonarr&amp;id=9'>Andor S02</a>", h)
        self.assertIn("Heat &lt;x&gt;", h)
        self.assertIn("grabbed a better copy <span class=mut>Heat.1995.x265-QxR</span>", h)
        self.assertEqual(S.recent_searches(os.path.join(d, "missing")), [])


class StatusPage(C.ServiceBase):
    def test_status_rows_link_to_their_pages(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "upgrades.json"), upgrades_report())
        srv = Server(svc)
        try:
            code, body = srv.req("GET", "/")
        finally:
            srv.close()
        self.assertEqual(code, 200)
        self.assertIn("href='/title?lib=radarr&amp;id=25'", body)

    def test_apps_tile_names_its_warning(self):
        st = {"jobs": {}, "fleet": {"rows": [{"instance": "radarr", "health_errors": [], "danger": 0, "warn": 1,
                                              "warn_msgs": ["Propers and Repacks is 'preferAndUpgrade'"]}],
                                    "unreachable": []}}
        h = S.status_tiles(st)
        self.assertIn("href='/apps?open=radarr#i-radarr'", h)
        self.assertIn("<b>1 to look at</b>", h)
        self.assertIn("radarr: Propers and Repacks", h)
        self.assertNotIn("all healthy", h)
        st["fleet"]["rows"][0].update(warn=0, warn_msgs=[])
        self.assertIn("all healthy", S.status_tiles(st))


class UpgradeTitles(unittest.TestCase):
    NOW = datetime.datetime(2026, 12, 4, 12, 0)

    def test_filters_sort_and_csv_columns(self):
        rep = upgrades_report()
        rows = S.upgrade_title_rows(rep, {}, self.NOW)[0]
        self.assertEqual([r["title"] for r in rows], ["Edge of Tomorrow", "Prisoners"])
        self.assertEqual([r["title"] for r in S.upgrade_title_rows(rep, {"within": "24h"}, self.NOW)[0]],
                         ["Edge of Tomorrow"])
        self.assertEqual([r["title"] for r in S.upgrade_title_rows(rep, {"show": "down"}, self.NOW)[0]],
                         ["Edge of Tomorrow"])
        self.assertEqual([r["title"] for r in S.upgrade_title_rows(rep, {"show": "grew"}, self.NOW)[0]],
                         ["Edge of Tomorrow"])
        self.assertEqual([r["title"] for r in S.upgrade_title_rows(rep, {"sort": "title", "dir": "asc"}, self.NOW)[0]],
                         ["Edge of Tomorrow", "Prisoners"])
        # unknown values fall back, never reach the page
        self.assertEqual(S.upgrade_title_rows(rep, {"within": "<x>", "show": "x", "sort": "x"}, self.NOW)[1:],
                         ("", "", "date", "desc"))
        body, ctype = S.export_body(rows, S.UPGRADE_EXPORT_COLS, "csv")
        self.assertTrue(body.startswith("library,title,imported_local,change,release"))
        self.assertIn("text/csv", ctype)

    def test_a_lost_lossless_sound_is_said(self):
        """1.3.0 (M3-2): the row named what went only when the rank stayed the same"""
        rep = upgrades_report(rows=[
            {"title": t, "item": i, "date": "2026-12-04T08:00:00Z", "change": "up", "score": 3700, "old_score": 1800,
             "tier": "x265 Tier 2", "old_tier": "x264 Tier 1", "lost": lost, "gained": gained}
            for i, (t, lost, gained) in enumerate((("Alpha", ["Audio lossless", "x264"], ["Audio surround"]), ("Bravo", ["x264"], []),
                                                   ("Charlie", ["Audio lossless"], ["Audio lossless"]), ("Delta", None, "x")), 1)])
        self.assertEqual([r["title"] for r in S.upgrade_title_rows(rep, {"show": "sound"}, self.NOW)[0]], ["Alpha"])
        h = S.render_upgrade_titles(rep, {}, LIBS, self.NOW)
        self.assertEqual(h.count("<div class=mut>was lossless sound</div>"), 1)
        self.assertIn("show=sound#titles'>Lost lossless sound</a>", h)
        self.assertIn("<a href='/styles/about'>Styles</a>", S.render_upgrade_titles(rep, {"show": "sound"}, LIBS, self.NOW))
        self.assertTrue(S.UPGRADES_BACK_RX.match("/upgrades?show=sound&sort=title"))

    def test_a_row_with_no_number_is_last_either_way(self):
        gb = {"Alpha": 3, "Bravo": -9, "Charlie": None, "Delta": 1}
        rep = upgrades_report(rows=[{"title": t, "item": i, "date": "2026-12-04T08:00:00Z", "change": "up",
                                     "size": 20e9 + (d or 0) * 1e9, "old_size": 20e9 if d is not None else None,
                                     "score": 100 + (d or 0), "old_score": 100 if d is not None else None}
                                    for i, (t, d) in enumerate(gb.items(), 1)])
        for key in ("size", "score"):
            for way, want in (("desc", ["Alpha", "Delta", "Bravo", "Charlie"]), ("asc", ["Bravo", "Delta", "Alpha", "Charlie"])):
                rows = S.upgrade_title_rows(rep, {"sort": key, "dir": way}, self.NOW)[0]
                self.assertEqual([r["title"] for r in rows], want, (key, way))

    def test_the_first_press_on_when_shows_the_newest(self):
        h = S.render_upgrade_titles(upgrades_report(), {"sort": "size", "dir": "desc"}, LIBS, self.NOW)
        self.assertIn("sort=date&amp;dir=desc#titles'", h)
        self.assertIn("sort=score&amp;dir=asc#titles'", h)

    def test_a_table_with_rows_missing_is_marked_so_its_sort_is_the_servers(self):
        def rows(n):
            return upgrades_report(rows=[{"title": f"T {i}", "item": i, "date": "2026-12-04T08:00:00Z", "change": "up"}
                                         for i in range(1, n + 1)])
        self.assertIn(" data-part>", S.render_upgrade_titles(rows(200), {}, LIBS, self.NOW))
        self.assertNotIn("data-part", S.render_upgrade_titles(rows(200), {"all": "1"}, LIBS, self.NOW))
        self.assertNotIn("data-part", S.render_upgrade_titles(rows(40), {}, LIBS, self.NOW))

    def test_render_has_links_pills_and_download(self):
        h = S.render_upgrade_titles(upgrades_report(), {"show": "down"}, LIBS, self.NOW)
        self.assertIn("<h2>Replaced with worse <span class=mut>(1)</span></h2>", h)                       # the heading follows the filter
        self.assertIn("href='/title?lib=radarr&amp;id=25'", h)
        self.assertIn("aria-current=page href='/upgrades?show=down#titles'>Replaced with worse", h)
        self.assertIn("/upgrades/export?show=down&amp;sort=date&amp;dir=desc&amp;fmt=csv", h)
        self.assertIn("No import matches", S.render_upgrade_titles(upgrades_report(rows=[]), {}, LIBS, self.NOW))
        page = S.render_upgrades(upgrades_report(), "", None, LIBS, "", "", {}, self.NOW)
        self.assertIn("id=titles", page)


class Find(C.ServiceBase):
    def test_release_names_go_to_explain(self):
        for t in ("Edge.of.Tomorrow.2014.1080p.BluRay.x264-GRP", "Show.S01E02.WEB-DL.h264-NTb",
                  "Some.Movie.2020-GROUP"):
            self.assertTrue(S.release_like(t), t)
        for t in ("Edge of Tomorrow", "Mr. Robot", "x265", "", "a.b"):
            self.assertFalse(S.release_like(t), t)
        svc = self.service(jobs={})
        srv = Server(svc)
        try:
            code, _ = srv.req("GET", "/find?q=Heat.1995.1080p.BluRay.x265-QxR")
            self.assertEqual(code, 303)
        finally:
            srv.close()

    def test_a_title_without_a_file_and_a_pasted_address(self):
        """M1-5: from the storage report and the whole Wanted lists; an address by its last part or its number"""
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "storage-audit.json"), {"at": "2026-12-28T03:00:00", "duplicates": [], "copies_4k": [
            {"app": "radarr", "id": 5, "title": "Quiet Orchard", "copies": [{"instance": "radarr", "item": 41, "title": "Quiet Orchard"}, "odd"]}]})
        svc._wanted_whole_cache = {("sonarr", "missing"): (0, {"instance": "sonarr", "list": "missing", "rows": [
            {"item": 9, "title": "Made Up Harbor S01E02"}]})}
        self.assertEqual([(t["title"], t["item"], t["where"]) for t in svc.find_other_titles("quiet")], [("Quiet Orchard", 41, ["Storage"])])
        self.assertEqual([(t["title"], t["item"], t["where"]) for t in svc.find_other_titles("harbor")], [("Made Up Harbor", 9, ["Wanted"])])
        with mock.patch.object(svc, "find_index", lambda: [{"lib": "radarr", "item": 3, "title": "Heat", "year": 1995, "app": "radarr", "tmdbId": 949}]):
            for typed, text in (("http://192.0.2.1:7878/movie/949", "Heat"), ("https://www.themoviedb.org/movie/949-heat?x=1", "Heat"),
                                ("http://arr.example/radarr/movie/heat-1995", "heat 1995"), ("arr.example:8989/series/24", "24"),
                                ("http://arr.example/series/made-up-harbor#top", "made up harbor"),
                                ("https://www.themoviedb.org/tv/77-made-up-harbor", "made up harbor"), ("http://arr.example/movie/1917", "1917"),
                                ("AC/DC", "AC/DC"), ("Heat", "Heat"), ("http://arr.example/movie/", "http://arr.example/movie/")):
                self.assertEqual(S.find_typed(svc, typed), text, typed)
        srv = Server(svc)
        try:
            code, h = srv.req("GET", "/find?q=http%3A%2F%2Farr.example%3A8989%2Fseries%2Fmade-up-harbor")
            self.assertEqual(code, 200)
            self.assertIn("Made Up Harbor", h if isinstance(h, str) else h.decode())
        finally:
            srv.close()

    def test_titles_beyond_the_audit(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "upgrades.json"), upgrades_report())
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"rows": [
            {"instance": "sonarr", "downloadId": "a", "title": "Severance", "seriesId": 4, "category": "stalled"}]})
        svc.wanted_cache[("radarr", 1, "newest")] = (1e18, {"instance": "radarr", "missing": {"rows": [
            {"item": 31, "title": "Edge of Darkness"}]}, "cutoff": {"rows": []}, "calendar": []})
        got = svc.find_other_titles("edge")
        self.assertEqual([(t["title"], t["where"]) for t in got],
                         [("Edge of Darkness", ["Wanted"]), ("Edge of Tomorrow", ["Upgrades"])])
        self.assertEqual(svc.find_other_titles("edge", {("radarr", 25)})[-1]["title"], "Edge of Darkness")
        self.assertEqual(svc.find_other_titles("severance")[0]["where"], ["Queue"])
        h = S.render_find("edge", [], [], svc.libs(), ([], 0), got, None)
        self.assertIn("There is no audit yet", h)
        self.assertIn("Titles not in the audit <span class=mut>(2)</span>", h)
        h = S.render_find("edge", [], [], svc.libs(), ([], 0), [], datetime.datetime(2026, 12, 3, 4, 7))
        self.assertIn("is not in the last audit (", h)


class FixResolvedAndNew(C.ServiceBase):
    def test_a_later_import_resolves_a_title_row(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "search-report.json"), {"at": "2026-12-01T04:00:00", "give_up": [
            {"key": "radarr:27:", "streak": 5}, {"key": "radarr:99:", "streak": 5}]})
        wj(os.path.join(svc.state_dir, "upgrades.json"), upgrades_report())     # Prisoners (27) imported 11-20
        items = [i for i in svc.fix_items() if i["area"] == "search"]
        self.assertEqual(len(items), 2)
        self.assertFalse(any(i.get("resolved") for i in items))                 # is before the report
        wj(os.path.join(svc.state_dir, "upgrades.json"), upgrades_report(rows=[
            {"title": "Prisoners", "item": 27, "date": "2026-12-03T08:00:00Z", "change": "up"}]))
        items = {i["id"]: i for i in svc.fix_items() if i["area"] == "search"}
        res = [i for i in items.values() if i.get("resolved")]
        self.assertEqual(len(res), 1)
        self.assertEqual(svc.fix_counts().get("search"), 1)                    # left out of the count
        h = S.render_fix(svc.fix_items(), tab="suggestions")
        self.assertIn("resolved since the scan", h)

    def test_new_tab(self):
        items = [{"id": "queue:radarr:a", "area": "queue", "library": "radarr", "what": "A", "detail": "", "fix": "f",
                  "ignored": False, "new": True},
                 {"id": "hdr:radarr:b", "area": "hdr", "library": "radarr", "what": "B", "detail": "", "fix": "g",
                  "ignored": False, "new": False}]
        h = S.render_fix(items, tab="new")
        self.assertIn("aria-current=page title='First seen in the last two days, in every tab'>New<span class=sr> </span><span class=c>1</span>", h)
        self.assertIn(">A<", h.replace("</a>", "<"))
        self.assertNotIn(">B<", h.replace("</a>", "<"))
        self.assertIn("/fix?tab=new", S.FIX_BACKS)
        self.assertIn("Nothing new in the last two days.", S.render_fix(items[1:], tab="new"))


FILES = [{"lib": "radarr", "app": "radarr", "item": 1, "title": "Interstellar", "year": 2014, "size": 17e9,
          "hours": 2.8, "codec": "x264", "quality": "Bluray-1080p"},
         {"lib": "radarr-4k", "app": "radarr", "item": 2, "title": "Top Gun", "year": 2022, "size": 70e9, "hours": 2.2,
          "codec": "x265", "quality": "Remux-2160p"},
         {"lib": "sonarr", "app": "sonarr", "item": 9, "title": "Andor", "season": 1, "size": 3e9, "hours": 0.7,
          "codec": "x265", "quality": "WEBDL-2160p"},
         {"lib": "sonarr", "app": "sonarr", "item": 9, "title": "Andor", "season": 1, "size": 4e9, "hours": 0.7,
          "codec": "x265", "quality": "WEBDL-2160p"},
         {"lib": "sonarr", "app": "sonarr", "item": 9, "title": "Andor", "season": 2, "size": 5e9, "hours": 0.7,
          "codec": "x264", "quality": "WEBDL-2160p"}]


class Storage(unittest.TestCase):
    def test_read_only_libraries_hidden_unless_asked(self):
        rows, *_, hidden = S.storage_hog_rows(FILES, {}, LIBS)
        self.assertNotIn("radarr-4k", {r["lib"] for r in rows})
        self.assertEqual(hidden, 1)
        self.assertIn("radarr-4k", {r["lib"] for r in S.storage_hog_rows(FILES, {"ro": "1"}, LIBS)[0]})
        self.assertIn("radarr-4k", {r["lib"] for r in S.storage_hog_rows(FILES, {"lib": "radarr-4k"}, LIBS)[0]})
        self.assertEqual(len(S.storage_hog_rows(FILES, {})[0]), 5)          # no config given: nothing hidden

    def test_rollups(self):
        by_season = S.storage_hog_rows(FILES, {"by": "season"}, LIBS)[0]
        andor = sorted((r["season"], r["files"], r["size"]) for r in by_season if r["title"] == "Andor")
        self.assertEqual(andor, [(1, 2, 7e9), (2, 1, 5e9)])
        by_title = S.storage_hog_rows(FILES, {"by": "title"}, LIBS)[0]
        self.assertEqual([(r["title"], r["files"]) for r in by_title], [("Interstellar", 1), ("Andor", 3)])
        self.assertEqual(by_title[1]["video"], "x265 ×2, x264")
        self.assertEqual(S.storage_hog_rows(FILES, {"by": "<x>"}, LIBS)[6], "file")

    def test_page_size_reasons_and_replaced(self):
        d = {"files": {"at": "2026-12-01T00:00:00", "files": FILES}, "libs": LIBS, "ov": {"sonarr": ["Efficient"]},
             "replaced": {"radarr|1": "2026-12-03T10:00:00"}}
        h = S._storage_hogs(d, {"per": "all"})
        self.assertIn("replaced since the audit", h)
        self.assertIn("had its files replaced since the storage report", h)          # a full sentence
        self.assertIn(">Stage: Efficient</button>", h)                                     # sonarr takes the list
        self.assertIn("1 file in Read only libraries hidden", h)
        self.assertIn("ro=1", h)
        self.assertEqual(S.hog_no_action(FILES[1], LIBS, {}), "Read only library")
        self.assertEqual(S.hog_no_action(dict(FILES[0], lib="x"), LIBS, {}), "not in this tool's config")
        self.assertEqual(S.hog_no_action(dict(FILES[0], item=None), LIBS, {}), "the audit has no app id for it")
        self.assertEqual(S.hog_no_action(FILES[0], LIBS, {}), "Efficient isn't turned on")
        many = [dict(FILES[0], item=i) for i in range(1, 121)]
        d2 = dict(d, files={"at": "x", "files": many}, replaced={})
        self.assertEqual(S._storage_hogs(d2, {"per": "50"}).count("<tr>") - 1, 50)
        self.assertEqual(S._storage_hogs(d2, {"per": "all"}).count("<tr>") - 1, 120)
        self.assertEqual(S._storage_hogs(d2, {"per": "9999"}).count("<tr>") - 1, 25)        # the default page
        self.assertEqual(S._storage_hogs(d2, {"per": "100"}).count("<tr>") - 1, 100)


class RememberedLibrary(C.ServiceBase):
    def test_cookie_set_read_and_cleared(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"at": "2026-12-04T11:00:00", "rows": [
            {"instance": "radarr", "downloadId": "a", "title": "Q", "category": "stalled"},
            {"instance": "sonarr", "downloadId": "b", "title": "R", "category": "stalled"}]})
        srv = Server(svc)
        try:
            c = None
            import http.client

            def get(path, cookie=None):
                conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
                conn.request("GET", path, headers={"Cookie": cookie} if cookie else {})
                r = conn.getresponse()
                body = r.read().decode()
                conn.close()
                return r, body
            r, _ = get("/queue?lib=sonarr")
            self.assertIn("oa_lib_queue=sonarr;", r.getheader("Set-Cookie") or "")
            self.assertIn("HttpOnly", r.getheader("Set-Cookie"))
            r, body = get("/queue", "oa_lib_queue=sonarr")
            self.assertIsNone(r.getheader("Set-Cookie"))
            self.assertIn("<option value='sonarr' selected>sonarr</option>", body)
            r, _ = get("/queue?lib=", "oa_lib_queue=sonarr")
            self.assertIn("oa_lib_queue=; ", r.getheader("Set-Cookie"))
            self.assertIn("Max-Age=0", r.getheader("Set-Cookie"))
            r, _ = get("/queue?lib=nope%27x")
            self.assertIn("Max-Age=0", r.getheader("Set-Cookie"))                # not a library: never stored
            r, body = get("/queue", "oa_lib_queue=nope")
            self.assertNotIn("<option selected>nope", body)
            r, body = get("/fix", "oa_lib_fix=sonarr")                          # To fix reads its own back too
            self.assertIn("<option value='sonarr' selected>", body)
            r, body = get("/fix")
            self.assertNotIn("<option value='sonarr' selected>", body)
            del c
        finally:
            srv.close()


class TasksAndLogs(unittest.TestCase):
    def test_run_dots_link_to_log_anchors(self):
        j = {"runs": [{"at": "2026-12-03T04:00:00", "rc": 0, "kind": "ok"},
                      {"at": "2026-12-04T04:00:00", "rc": 2, "kind": "failed"}, {"at": "junk"}]}
        h = S.run_dots("audit", j)
        self.assertEqual(h.count("class='rdot"), 2)
        self.assertIn("href='/system/logs?job=audit#run-20261204-0400'", h)
        self.assertIn("failed 4 Dec 04:00 (exit code 2)", h)
        self.assertIn("worked 3 Dec 04:00", h)
        self.assertEqual(S.run_dots("audit", {}), "")
        self.assertIn("#run-20261204-0400", S.render_jobs({"audit": dict(j, enabled=True, rc=2, last="x")}, None,
                                                         log_links=True))

    def test_every_run_dot_kind_but_ok_has_its_own_color(self):
        # a.rdot sets the OK green (0-1-1): each other kind's rule must be at least as specific, after it
        for k in S.RUN_DOT_WORDS:
            if k != "ok":
                self.assertIn(f"a.rdot.rd-{k}{{", S.CSS)
        h = S.run_dots("audit", {"runs": [{"at": "2026-12-04T04:00:00", "rc": 2, "kind": "failed"}]})
        self.assertIn("class='rdot rd-failed'", h)

    def test_job_count_counts_every_job_on(self):
        jobs = {"a": {"enabled": True, "rc": 0}, "b": {"enabled": True}, "c": {"enabled": True, "rc": 0,
                                                                              "summary": "HELD: x"}}
        h = S.render_jobs(jobs, None)
        self.assertIn("<p class=mut data-count-on='3'>3 jobs on</p>"
                      "<details class=tcounts><summary>How they went</summary><ul class='sc-facts mut'><li>1 OK</li><li>1 held: c</li>"
                      "<li>1 not run yet</li></ul>", sentence(h))

    def test_sweep_top_row(self):
        st = {"sweep": {"enabled": True, "state": "running", "reason": ""}, "sweep_day": {"searches": 12, "grabs": 2},
              "recent_searches": [{"at": "2026-12-04T11:00:00"}], "now": "2026-12-04T12:00:00", "sweep_quiet": "1-6"}
        h = S.render_sweep_task(st)
        self.assertIn("<td class=num>12</td><td class=num>2</td>", h)
        self.assertIn("except quiet hours 1-6", h)
        self.assertIn("off", S.render_sweep_task({"sweep": {"enabled": False}}))

    def test_log_view_anchors_and_filters(self):
        lines = ["===== 2026-12-04 04:00:01 arrtool audit", "04:00:02 reading radarr", "04:00:09 ERROR: <bad>",
                 "===== 2026-12-04 04:00:30 arrtool audit", "04:00:31 done"]
        h, n = S.log_view(lines)
        self.assertIn("id='run-20261204-0400'", h)
        self.assertIn("id='run-20261204-0400-2'", h)
        self.assertIn("class=lerr>04:00:09 ERROR: &lt;bad&gt;", h)
        h, n = S.log_view(lines, "error")
        self.assertEqual(n, 1)
        self.assertNotIn("run-20261204-0400-2", h)                       # a run with no kept line drops out
        self.assertEqual(S.log_view(lines, q="DONE")[1], 1)
        d = C.tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "logs"))
        with open(os.path.join(d, "logs", "audit.log"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        self.assertIn("No line matches", S.render_logs(d, "audit", q="zzz"))
        self.assertIn("reading radarr", S.render_logs(d, "audit", q="bad\x00"))   # a bad q= is dropped


class ActivityLog(unittest.TestCase):
    def test_words_links_and_overnight(self):
        rows = [{"journal": "apply-1.jsonl", "at": "2026-12-04T02:00:00", "instance": "radarr", "method": "PUT",
                 "path": "/api/v3/qualityprofile/4", "phase": "ok", "error": "", "what": "", "item": None},
                {"journal": "actions-1.jsonl", "at": "2026-12-03T15:00:00", "instance": "radarr", "method": "POST",
                 "path": "/command", "phase": "ok", "error": "", "what": "Search Heat", "item": 1}]
        hooks = [{"at": "2026-12-04T03:00:00", "source": "radarr", "event": "Download", "ids": {"movie": 25}}]
        ev = S.history_events(rows, [], hooks, [], LIBS)
        self.assertIsNone(ev[0]["item"])                     # two Radarr libraries: the webhook's can't be told
        one = {"radarr": LIBS["radarr"]}
        ev = S.history_events(rows, [], hooks, [], one)
        self.assertEqual(S.write_words("PUT", "/api/v3/qualityprofile/4"), "changed quality profile 4")
        self.assertEqual(S.write_words("POST", "/api/v3/command"), "ran a command")
        self.assertEqual(S.write_words("GET", "/odd/thing"), "GET /odd/thing")
        page = S.render_history(ev, libs=one)
        self.assertIn("radarr: changed quality profile 4", page)
        self.assertIn("href='/title?lib=radarr&amp;id=1'>Search Heat</a>", page)
        self.assertIn("imported a file", page)
        self.assertIn("href='/title?lib=radarr&amp;id=25'", page)
        jobs = {"audit": {"runs": [{"at": "2026-12-04T04:00:00", "rc": 0, "kind": "ok"},
                                   {"at": "2026-12-03T12:00:00", "rc": 0, "kind": "ok"}]}}
        # the import's time is local (no Z), so the order holds in any time zone (CI runs in UTC)
        imp = dict(upgrades_report()["instances"]["radarr"]["recent"][0], date="2026-12-04T02:30:00")
        night = S.overnight_events(ev, jobs, S.recent_upgrades_feed(upgrades_report(rows=[imp])),
                                   datetime.datetime(2026, 12, 4, 12, 0))
        self.assertEqual([e["kind"] for e in night[0]], ["job", "webhook", "import", "write"])
        page = S.render_history(ev, "overnight", libs=LIBS, overnight=night)
        self.assertIn("audit ran", page)
        self.assertIn("#run-20261204-0400", page)
        self.assertNotIn("Search Heat", page)


class QueueAndExplain(C.ServiceBase):
    def test_downloading_normally_folded(self):
        rep = {"at": "2026-12-04T11:00:00", "rows": [], "normal": [
            {"instance": "radarr", "title": "Heat", "movieId": 1, "release": "Heat.1995", "protocol": "torrent",
             "size": 10e9, "left": 2.5e9, "timeleft": "01:30:00"}]}
        h = S.render_queue(rep, "off", "cmd", libs=LIBS)
        self.assertIn("Downloading normally <span class=mut>(1)</span>", h)
        self.assertIn("<div class=v>75%<span class=pbar style='--p:75'", h)
        for v in ("10.0\xa0GB", "1.5 h"):
            self.assertIn(f"<div class=v>{v}</div>", h)
        self.assertNotIn("Downloading normally", S.render_queue(rep, "off", "cmd", libs=LIBS, q={"lib": "sonarr"}))
        h = S.render_queue(dict(rep, qbit={"configured": True}), "off", "cmd", libs=LIBS, setup="<pre>x</pre>")
        self.assertIn("still read one", h)

    def test_explain_falls_back_to_own_scoring(self):
        svc = self.service(jobs={})

        def boom(*a, **k):
            raise RuntimeError("radarr: connection refused")
        svc.explain = boom
        svc.explain_batch = lambda titles, inst, off, app=None: {"results": [{"title": titles[0], "instances": [
            {"instance": "radarr", "expected": {"tier": "x265 QxR", "score": 2800}}]}]} if off else None
        srv = Server(svc)
        try:
            code, body = srv.req("GET", "/explain?title=Heat.1995.1080p.x265-QxR")
        finally:
            srv.close()
        self.assertEqual(code, 200)
        self.assertIn("Radarr/Sonarr could not be asked", body)
        self.assertIn("x265 QxR", body)
        self.assertNotIn("as test fixtures", body)


if __name__ == "__main__":
    unittest.main()
