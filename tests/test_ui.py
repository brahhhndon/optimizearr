"""The page's layout: one frame for every page, the grouped nav, the Status page's Jobs panel, the
read-only /plex page and header rows that let tables turn into cards on a phone. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, http.client, json, os, re, subprocess, sys, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

TOKEN = "plex-test-token-9f8e7d6c5b4a"


def wj(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(data, fh)


def nav_of(html):
    return re.search(r"<nav aria-label=Main>.*?</nav>", html, re.S).group(0)


class Server:
    """the real handler on 127.0.0.1"""
    def __init__(self, svc):
        self.srv = S.make_server(svc, 0, "127.0.0.1")
        _testenv.serve(self.srv)
        self.port = self.srv.server_address[1]
        self.host = f"127.0.0.1:{self.port}"

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        data = r.read().decode()
        c.close()
        return r.status, data

    def post(self, path, fields, accept="text/html"):
        return self.req("POST", path, urllib.parse.urlencode(fields), {
            "Content-Type": "application/x-www-form-urlencoded", "Host": self.host,
            "Origin": f"http://{self.host}", "Accept": accept})

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class Layout(unittest.TestCase):
    def test_nav_groups_main_links_and_a_menu(self):
        nav = S.nav_html("/", 3)
        links = nav.split("<div class=links>", 1)[1]
        main, menu = links.split("<details", 1)
        self.assertEqual(re.findall(r"href='([^']+)'", main), ["/find", "/", "/fix", "/queue", "/changes"])
        self.assertNotIn(" open>", menu)                                     # on Status every section starts closed
        # Settings: a folding group at the end, one link a tab (1.0.7; the tabs stay on the page too)
        self.assertTrue(menu.endswith("<a href='/settings?tab=import'>Import settings</a></div></details>"
                                      "<div class=mtools><a class=mhelp href='/help'>Help</a></div></div></nav>"))
        self.assertIn("<summary class='gp gi-settings'>Settings</summary>", menu)
        self.assertLessEqual(len(S.NAV), 20)                                # the site map: about 20 links
        for g in ("Library", "Ranks and profiles", "Media server", "System"):
            self.assertIn(f"'>{g}</summary>", menu)
            self.assertIsNotNone(S.ui_icon_svg(S.NAV_GROUP_ICON[g]), g)
        menu = S.nav_html()                                                  # no page known: every section open
        for u in ("/upgrades", "/indexers", "/trends", "/media", "/ladder", "/styles/about", "/changes", "/apps", "/mismatches",
                  "/setup", "/settings", "/wanted", "/profiles", "/system/tasks", "/activity", "/storage",
                  "/leaving-soon"):
            self.assertIn(f"href='{S.SETTINGS_LANDING_HREF if u == '/settings' else u}'", menu)
            self.assertIsNotNone(S.ui_icon_svg(S.nav_icon(u)), u)          # every sidebar link has an icon
        for u in ("/search", "/naming", "/templates", "/what-if", "/explain", "/trash", "/report/weekly",
                  "/system/logs", "/backups", "/system/about", "/wizard", "/profiles/lidarr"):
            self.assertNotIn(f"href='{u}'", menu)                           # a hub tab, not a sidebar link
            self.assertIn(u, S.NAV_HUB)
            self.assertIn(u, S.NAV_PAGES)
        self.assertEqual(menu.count("href='/help'"), 1)                     # Help: the phone's More sheet (1.1.10)
        self.assertNotIn("/help", S.NAV_HUB)
        self.assertIn("<a href='/' aria-current=page>Status</a>", nav)
        # 1.1.2 (decision 14): the phone's bar marks it too; the sidebar's links mark it once
        self.assertEqual(re.sub(r"<div class=pbar.*?</div>", "", nav).count("aria-current"), 1)
        self.assertIn("<a class='pb pi-status' href='/' aria-current=page>", nav)
        self.assertIn("To fix <span class='n bad' title='3 problems to fix'><span aria-hidden=true>3</span>", nav)
        self.assertNotIn("class=n", S.nav_html("/", 0))
        self.assertNotIn("class=n", S.nav_html("/", None))
        # a page further down the sidebar is marked there; a Media servers tab marks Media servers
        nav = S.nav_html("/media?server=plex")
        self.assertIn("<a href='/media' aria-current=page>Media servers</a>", nav)
        self.assertEqual(nav.count("aria-current"), 1)
        self.assertEqual(len(S.NAV), len({u for u, _ in S.NAV}))

    def test_sections_fold_to_the_current_page(self):
        nav = S.nav_html("/trash")                                           # a hub tab lights its hub's link
        self.assertEqual(nav.count(" open>"), 1)
        self.assertIn("<details class='grp g1 cur' open><summary class='gp gi-g-profiles'>Ranks and profiles"
                      "</summary><div class=sub><a href='/ladder' aria-current=page>Ladder</a><a href='/styles/about'>"
                      "Styles</a><a href='/profiles'>Profiles</a>", nav)
        self.assertEqual(nav.count("aria-current"), 1)
        tabs = S.hub_tabs("Other guides")
        self.assertIn("<a href='/trash' aria-current=page>TRaSH and Dictionarry</a>", tabs)
        self.assertIn("<a href='/explain'>Explain a release</a>", tabs)
        self.assertIn("<a href='/templates'>Templates</a>", tabs)
        self.assertIn("<a href='/ladder' aria-current=page>Ladder</a>", S.nav_html("/what-if"))
        self.assertIn("<a href='/ladder' aria-current=page>Ladder</a>", S.nav_html("/explain"))
        self.assertIn("<a href='/ladder' aria-current=page>Ladder</a>", S.nav_html("/templates"))
        self.assertIn("<a href='/mismatches' aria-current=page>Mis-scored files</a>", S.nav_html("/naming"))
        self.assertIn("<a href='/system/tasks' aria-current=page>Tasks and logs</a>", S.nav_html("/system/about"))
        self.assertIn("<a href='/activity' aria-current=page>Activity log</a>", S.nav_html("/activity"))
        self.assertIn("<a href='/changes' aria-current=page>Changes", S.nav_html("/backups"))
        # a page under a sidebar page lights it: Review one by one is To fix, the wizard is Setup
        self.assertIn("<a href='/fix' aria-current=page>To fix", S.nav_html("/fix/review"))
        self.assertIn("<a href='/setup' aria-current=page>Setup", S.nav_html("/wizard"))
        # a title page lights the page it was opened from, or opens Library with nothing marked
        self.assertIn("<a href='/wanted' aria-current=page>Wanted", S.nav_html("/title?lib=radarr&id=5&from=wanted"))
        self.assertIn("<a href='/upgrades' aria-current=page>Upgrades",
                      S.nav_html("/title?lib=radarr&id=5&from=search"))
        bare = S.nav_html("/title?lib=radarr&id=5")
        self.assertNotIn("aria-current", bare)
        self.assertIn("<details class='grp g0 cur' open>", bare)
        self.assertNotIn("aria-current", S.nav_html("/help"))                # Help sits in the header
        self.assertEqual(S.hub_tabs("Settings"), "")
        self.assertIn("<details class='grp g0'><summary class='gp gi-g-library'>Library</summary>", nav)
        self.assertIn("href='/upgrades'>Upgrades", nav)                     # closed, but there to open (no JS)
        self.assertNotIn("nav .grp.g0{--gc:", S.CSS)                         # Ink & Arc: no group colors
        self.assertEqual(S.nav_section("/fix/review"), None)
        self.assertEqual(S.nav_section("/settings?tab=keys"), None)          # Settings: a link of its own
        self.assertEqual(S.nav_section("/report/weekly"), "Library")         # the Trends hub
        self.assertEqual(S.nav_section("/title"), "Library")                 # a title page: Library, open
        self.assertEqual(S.nav_html("/title").count(" open>"), 1)
        self.assertEqual(S.nav_section("/find"), None)
        self.assertNotIn(" open>", S.nav_html("/find"))                    # a page outside the sidebar: all closed
        warn_bad = S.nav_html("/", 0, {"/apps": (1, "warn"), "/system/tasks": (2, "bad")})
        self.assertIn("System <span class='n bad' title='2 in System to look at: ", warn_bad)   # worst color, its sum

    def test_settings_is_a_sidebar_group(self):
        """1.0.7: Settings folds like System, one link a tab, open on a Settings page with its tab marked"""
        for cur, tab in (("/settings", "libraries"), ("/settings?tab=notifications", "notifications"),
                         ("/settings?tab=nope", "libraries"), ("/settings?tab=rules", "rules")):
            nav = S.nav_html(cur)
            self.assertIn(f"<a href='/settings?tab={tab}' aria-current=page>", nav, cur)
            self.assertEqual(nav.count("aria-current"), 1)
            self.assertEqual(nav.count(" open>"), 1)
            self.assertIn("<details class='grp g4 cur' open><summary class='gp gi-settings'>Settings</summary>", nav)
        self.assertNotIn(" open>", S.nav_html("/queue"))
        self.assertEqual(sorted(set(re.findall(r"/settings\?tab=\w+", S.nav_html()))),
                         sorted(f"/settings?tab={k}" for k, _ in S.SETTINGS_TABS))
        self.assertEqual([k for k, _ in S.SETTINGS_TABS],
                         ["libraries", "integrations", "keys", "rules", "schedule", "notifications", "login",
                          "general", "import"])
        self.assertIn("/settings", S.NAV_PAGES)                             # back paths stay fixed paths
        self.assertNotIn("/settings?tab=keys", S.NAV_PAGES)
        self.assertIn("<input type=checkbox id=navt class=mtog", S.nav_html("/"))   # the phone Menu fold

    def test_nav_fill_replaces_only_the_nav(self):
        html = S.page("Queue", "<p><a href='/fix'>body link</a></p>")
        out = S.nav_fill(html, "/queue", 7)
        self.assertIn("<a href='/queue' aria-current=page>Queue</a>", out)
        self.assertIn("<a href='/fix'>body link</a>", out)            # the body is untouched
        self.assertEqual(out.count("<nav"), 1)

    def test_page_refresh_and_heading(self):
        self.assertIn("content=60>", S.page("X", "", refresh=True))
        self.assertIn("content=30>", S.page("X", "", refresh=30))
        self.assertNotIn("http-equiv=refresh", S.page("X", ""))
        p = S.page("Status", "", h1="Optimizearr")
        self.assertIn("<title>Status · Optimizearr</title>", p)
        self.assertIn("<h1>Optimizearr</h1>", p)

    def test_durations_and_relative_times(self):
        self.assertEqual(S.fmt_secs(None), "")
        self.assertEqual(S.fmt_secs(4.4), "4s")
        self.assertEqual(S.fmt_secs(134), "2m 14s")
        self.assertEqual(S.fmt_secs(3725), "1h 2m")
        self.assertEqual(S.fmt_secs("junk"), "")
        now = "2026-12-06T12:00:00"
        self.assertEqual(S.rel_time("2026-12-06T09:00:00", now), "3 h ago")
        self.assertEqual(S.rel_time("2026-12-06T12:42:00", now, future=True), "in 42 min")
        # a past time (a run, a check) is never "in …": just now a little ahead, else the time itself
        self.assertEqual(S.rel_time("2026-12-06T12:42:00", now), "today 12:42")
        self.assertEqual(S.rel_time("2026-12-06T12:03:00", now), "just now")
        self.assertEqual(S.rel_time("2026-12-06T11:59:30", now), "just now")
        self.assertEqual(S.rel_time("2026-12-01T12:00:00", now), "5 days ago")
        self.assertEqual(S.rel_time(None, now), "")
        self.assertEqual(S.rel_time("not a time", now), "")
        utc = datetime.datetime(2026, 12, 6, 12, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(S.local_dt("2026-12-06T12:00:00Z"), utc.astimezone().replace(tzinfo=None))


class Pills(unittest.TestCase):
    def kind(self, name, **j):
        return S.job_pill(name, j)[0]

    def test_three_results(self):
        self.assertEqual(self.kind("audit", rc=0), "ok")
        k, pill = S.job_pill("plex-check", {"rc": 1, "fails": 0, "summary": "PLEX CHECK: 2 titles missing"})
        self.assertEqual(k, "findings")
        self.assertIn("href='/fix?area=plex'", pill)          # the check's rows are on To fix
        for n in ("drift", "groups-report", "trash-watch"):
            self.assertEqual(self.kind(n, rc=1, fails=0, summary=S.REPORT_HEADS[n] + " 2 found"), "findings", n)
            # code review 2 (H2): rc 1 without the job's own headline (a tool that can't start) is a failure
            self.assertEqual(self.kind(n, rc=1, fails=0, summary="STOP: Optimizearr can't start: x"), "failed", n)
        self.assertEqual(self.kind("audit", rc=1, fails=1), "failed")        # not a report job
        self.assertEqual(self.kind("drift", rc=2, fails=1), "failed")
        k, pill = S.job_pill("fleet", {"rc": 124, "fails": 3})
        self.assertEqual(k, "failed")
        self.assertIn("timed out 3 times in a row", pill)
        self.assertIn("(exit code 2); its log has the details'>failed<", S.job_pill("audit", {"rc": 2, "fails": 1})[1])
        self.assertEqual(self.kind("audit", running=True, rc=1), "running")
        self.assertEqual(self.kind("audit", queued=True), "queued")
        self.assertEqual(self.kind("audit"), "never")
        self.assertEqual(self.kind("plex-addedat", rc=0, summary="HELD: not run"), "held")


class StatusPage(C.ServiceBase):
    def svc(self):
        svc = self.service(jobs={"drift": {"at": "04:00"}, "audit": {"at": "04:30"}, "verify": {"at": "03:00"},
                                 "plex-check": {"enabled": True, "at": "05:00"}})
        svc.runner.lines = {"plex-check": ["PLEX CHECK: missing 2"], "drift": ["boom"]}
        svc.runner.rcs = {"plex-check": 1, "drift": 2}
        for n in ("verify", "audit", "plex-check", "drift"):
            svc.run_job(n)
        return svc

    def test_status_uses_the_shared_frame(self):
        html = S.render(self.svc().status())
        self.assertEqual(html.count("<html"), 1)
        self.assertIn("<nav aria-label=Main>", html)
        self.assertIn("<title>Status · Optimizearr</title>", html)
        self.assertIn("Jobs that change things are off until you turn them on. <a href='/help#buttons'>A button ending in … asks first</a>", html)   # footer
        self.assertNotIn("Read only towards", html)                             # outdated since Apply (audit #3)
        self.assertEqual(html.count(S.access_note()), 1)
        assert_scripts_ok(self, html)

    def test_jobs_panel(self):
        svc = self.svc()
        st = svc.status()
        html = S.render_jobs(st["jobs"], st["now"])
        self.assertNotIn("<section id=jobs>", S.render(st))                   # on System → Tasks now
        self.assertIn("href='/system/logs?job=drift'", S.render_tasks(st))
        jobs = html[html.index("<section id=jobs>"):]
        jobs = jobs[:jobs.index("</section>")]
        order = re.findall(r"<tr id='job-([a-z-]+)'", jobs)
        self.assertEqual(order[0], "drift")                                      # failing first
        self.assertLess(order.index("plex-check"), order.index("verify"))          # findings before OK
        self.assertIn("(exit code 2); its log has the details'>failed", jobs)
        self.assertIn("<a class='pill p-warn' href='/fix?area=plex'>Findings</a>", jobs)
        self.assertIn("<span class='pill p-ok'>OK</span>", jobs)
        # the log is in its own row
        row = re.search(r"<tr id='job-drift'.*?</tr>", jobs, re.S).group(0)
        self.assertIn("<details><summary>log</summary><pre>", row)
        # off jobs are folded away, with no Run now
        self.assertRegex(jobs, r"<details class=toffs><summary><b class=tcn>\d+</b> jobs? off</summary>")
        folded = jobs[jobs.index(" off</summary>"):]
        self.assertIn("id='job-plex-addedat'", folded)
        self.assertIn("id='job-queue-clean'", folded)
        self.assertNotIn("id='job-plex-addedat'", jobs[:jobs.index(" off</summary>")])
        # relative times
        self.assertRegex(jobs, r"just now|min ago")
        self.assertRegex(jobs, r"in \d+ (min|h)")

    def test_never_a_run_now_for_writers(self):
        svc = self.service(jobs={"repair-imports": {"enabled": True}, "plex-addedat": {"enabled": True},
                                 "queue-clean": {"enabled": True}})
        html = S.render_tasks(svc.status())
        for n in ("repair-imports", "plex-addedat", "queue-clean"):
            row = re.search(rf"<tr id='job-{n}'.*?</tr>", html, re.S).group(0)
            self.assertNotIn("Run now", row, n)
        self.assertIn("value='verify'", html)

    def test_run_now_cooldown_shows_minutes_left(self):
        svc = self.service(jobs={"verify": {"at": "03:00"}})
        svc.run_now("verify")
        svc.queue.remove("verify")                     # as if it ran
        svc.manual.discard("verify")
        self.clock.advance(seconds=30)
        st = svc.status()
        self.assertEqual(st["jobs"]["verify"]["run_now_wait"], 90)
        row = re.search(r"<tr id='job-verify'.*?</tr>", S.render_tasks(st), re.S).group(0)
        self.assertIn("<button disabled", row)
        self.assertIn("Run now</button><span class='mut rnwait'>Ready in 2 min.</span>", row)
        self.clock.advance(minutes=2)
        st = svc.status()
        self.assertEqual(st["jobs"]["verify"]["run_now_wait"], 0)
        self.assertIn("value='verify'><button class='q' aria-label='Run now: Config check'>Run now</button>", S.render_tasks(st))

    def test_cooldown_post_from_a_browser_gets_a_page(self):
        svc = self.service(jobs={"verify": {"at": "03:00"}})
        srv = Server(svc)
        try:
            code, _ = srv.post("/jobs/run", {"job": "verify"})
            self.assertEqual(code, 303)
            svc.queue.remove("verify")
            code, body = srv.post("/jobs/run", {"job": "verify"})
            self.assertEqual(code, 303)                 # back to Tasks, the refusal in its banner
            self.assertTrue(any("once every 2 minutes" in m for m in svc.flash.values()))
            code, body = srv.post("/jobs/run", {"job": "verify"}, accept="application/json")
            self.assertEqual(code, 429)
            self.assertNotIn("<html", body)
        finally:
            srv.close()


class Pages(C.ServiceBase):
    def test_every_nav_page_is_served_with_its_link_marked(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"rows": [
            {"instance": "radarr", "downloadId": "abc", "title": "Q", "category": "needs_you", "detail": "no match"}]})
        real, wanted = svc.explain_runner, []

        def run(args):                  # /wanted would start one arrtool per library: none here, no network
            if "wanted" in args:
                wanted.append(args)
                return subprocess.CompletedProcess(args, 2, "", "STOP: no arr in this test\n")
            return real(args)
        svc.explain_runner = run
        srv = Server(svc)
        try:
            for u, label in S.NAV:
                code, body = srv.req("GET", u)
                self.assertEqual(code, 200, u)
                self.assertEqual(body.count("<html"), 1, u)
                nav = nav_of(body)
                # the Ladder's own link names the library it shows (?lib=)
                self.assertRegex(nav, rf"<a href='{re.escape(S.SETTINGS_LANDING_HREF if u == '/settings' else u)}(\?lib=[\w-]+)?'"
                                      " aria-current=page>", u)
                # 1.1.2 (decision 14): the phone's bar marks its own pages too
                self.assertEqual(re.sub(r"<div class=pbar.*?</div>", "", nav).count("aria-current"), 1, u)
                # the queue row: one problem, nothing broken now, as Status counts it (1.0.5: the split badge; one pill alone has only the badge title)
                self.assertIn("To fix <span class=nsp title='1 problem'><span class=nspi aria-hidden=true>"
                              "<span class='n warn'>1</span></span><span class=sr>1 problem</span></span>", nav, u)
                assert_scripts_ok(self, body, u)
        finally:
            srv.close()

    def test_no_count_for_a_reader_who_must_log_in(self):
        self.cfg["service"] = {"token_for": "all"}
        svc = self.service()
        svc.token = "page-token-xyz"
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"rows": [
            {"instance": "radarr", "downloadId": "abc", "title": "Q", "category": "needs_you", "detail": "no match"}]})
        srv = Server(svc)
        try:
            code, body = srv.req("GET", "/login")
            self.assertEqual(code, 200)
            self.assertNotIn("<nav aria-label=Main>", body)          # the login is bare: no sidebar, so no count
            self.assertNotIn("class=n", body)
            code, body = srv.req("GET", "/fix", headers={"Authorization": "Bearer page-token-xyz"})
            self.assertEqual(code, 200)
            self.assertIn("class='n ", nav_of(body))
        finally:
            srv.close()

    def test_header_rows_make_cards(self):
        svc = self.service(jobs={})
        st = svc.state_dir
        wj(os.path.join(st, "queue-clean.json"), {"rows": [
            {"instance": "radarr", "downloadId": "abc", "title": "Q", "category": "needs_you", "detail": "no match"}],
            "tracker_errors": [{"name": "T", "kind": "x", "message": "m"}]})
        wj(os.path.join(st, "trash-watch.json"), {"rows": [{"group": "SoLaR", "kind": "tier_mismatch",
                                                            "note": "TRaSH tier 2", "trash": ["tier-02"]}]})
        wj(os.path.join(st, "mismatches.json"), {"at": "x", "instances": {"radarr": {
            "rows": [{"title": "F", "cause": "naming", "name": "f.mkv", "group": "G", "tier": "t1"}],
            "reencode": [{"title": "R", "name": "r.mkv", "group": "G"}]}}})
        pages = {"fix": S.render_fix(svc.fix_items()),
                 "queue": S.render_queue(svc.report("queue"), "report only", "cmd"),
                 "trash": S.render_guides(svc.report("trash"), None),
                 "mismatches": S.render_mismatches(svc.mismatches(), lambda *a: [])}
        for name, html in pages.items():
            tables = re.findall(r"<table[^>]*>", html)
            self.assertTrue(tables, name)
            self.assertEqual({t.replace("'cards fixt'", "cards") for t in tables}, {"<table class=cards>"}, name)
            self.assertIn("data-label=", html, name)


class PlexPage(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.cfg["plex"] = {"url": "http://plex.invalid:32400", "token_env": "PLEX_TOKEN", "sections": ["Movies"]}
        self.svc = self.service(jobs={"plex-snapshot": {"enabled": True}, "plex-check": {"enabled": True}})
        sd = self.svc.state_dir
        self.sd = sd
        now = self.clock()
        wj(os.path.join(sd, S.arrtool.ADDEDAT_SNAPSHOT), {"at": "2026-12-04T06:30:00Z", "sections": {
            "1": {"title": "Movies", "type": "movie", "seen": 3, "items": {"tmdb:1": 1, "tmdb:2": 2, "tmdb:3": 3},
                  "last_seen": {}}}})
        wj(os.path.join(sd, S.arrtool.ADDEDAT_STATE), {"last_ok": int(now.timestamp()) - 7200,
                                                      "undone": {"11": 1, "12": 2}})
        self.journal = "plex-addedat-20261204-100000.jsonl"
        wj(os.path.join(sd, "journals", self.journal), {})
        wj(os.path.join(sd, "journals", "plex-addedat-undo-20261204-110000.jsonl"), {})
        wj(os.path.join(sd, S.arrtool.ADDEDAT_REPORT), {
            "at": "2026-12-04T10:00:00", "mode": "apply", "days": 2, "error": None,
            "sections": [{"key": "1", "title": "Movies", "type": "movie", "instances": ["radarr"]}],
            "rows": [{"section": "Movies", "instance": "radarr", "title": "Alpha <1999>", "upgraded": 1764800000,
                      "old": 1764800100, "new": 1700000000, "source": "snapshot", "result": "put back"},
                     {"section": "Movies", "instance": "radarr", "title": "Beta", "upgraded": 1764800000,
                      "old": 1764800100, "new": 1700000000, "source": "history", "result": "FAILED (see the journal)"}],
            "skipped": {"not in Plex (yet)": 4, "no earlier date known": 0},
            "journal": "/etc/passwd"})                              # a path in the report is never used
        wj(os.path.join(sd, "plex-check.json"), {"at": "2026-12-04T05:00:00", "counts": {"missing": 2, "stale": 0},
                                                 "instances": {"radarr": {"files": 10, "missing": 2,
                                                                          "in_plex_roots": True}}})

    def test_page_data(self):
        d = self.svc.plex_page()
        self.assertEqual(d["snapshot"]["items"], 3)
        self.assertEqual(d["snapshot"]["sections"][0]["seen"], 3)
        self.assertIsNotNone(d["snapshot"]["age_h"])
        self.assertEqual(d["state"]["undo_held"], 2)
        self.assertIsNotNone(d["state"]["last_ok"])
        self.assertFalse(d["jobs"]["plex-addedat"]["enabled"])
        self.assertTrue(d["jobs"]["plex-snapshot"]["enabled"])
        self.assertEqual(d["last_run"]["mode"], "apply")
        self.assertEqual(d["last_run"]["skipped"], {"not in Plex (yet)": 4})
        self.assertEqual(d["last_run"]["journal"], "passwd")
        self.assertEqual(d["undo"]["journal"], self.journal)                     # found in our own folder
        self.assertEqual(d["undo"]["path"], os.path.join(self.sd, "journals", self.journal))
        self.assertIn(f"plex-addedat --undo {os.path.join(self.sd, 'journals', self.journal)}", d["undo"]["command"])
        self.assertNotIn("--apply", d["undo"]["command"])
        self.assertEqual(d["plex_check"]["counts"]["missing"], 2)
        text = json.dumps(d)
        self.assertNotIn("plex.invalid", text)                                   # no URL, no token
        self.assertNotIn("PLEX_TOKEN", text)
        self.assertNotIn("/etc/passwd", text)

    def test_render(self):
        html = S.render_plex(self.svc.plex_page(), self.svc.cli_line)
        self.assertIn("Alpha &lt;1999&gt;", html)
        self.assertIn("put back", html)
        self.assertIn("class=bad><div class=v>FAILED", html)
        self.assertIn("not in Plex (yet)", html)
        self.assertNotIn("no earlier date known", html)
        self.assertIn("titles held by an undo: <b>2</b>", html)
        self.assertIn("2</b> not in Plex", html)
        self.assertIn("href='/fix?area=plex'", html)
        self.assertNotIn("Run now", html)
        # nothing to press but the toolbar's Refresh (plex-check, read-only) and Undo this run… (a confirm page first)
        self.assertEqual(html.count("method=post"), 2)
        self.assertEqual(html.count(f"action='{S.UNDO_POST}'"), 1)
        self.assertIn("name='job' value='plex-check'", html)
        assert_scripts_ok(self, html)
        cmds = re.findall(r"<code class=cmd>(.*?)</code>", html)
        self.assertEqual(len(cmds), 2)                                           # a dry run and the undo dry run
        self.assertFalse([c for c in cmds if "--apply" in c])
        self.assertIn("<a href='/media' aria-current=page>", html)               # Media servers, its Plex tab
        self.assertIn("<a href='/media?server=plex' aria-current=page>Plex</a>", html)

    def test_empty_state(self):
        for f in os.listdir(self.sd):
            p = os.path.join(self.sd, f)
            if os.path.isfile(p):
                os.remove(p)
        os.remove(os.path.join(self.sd, "journals", self.journal))
        d = self.svc.plex_page()
        self.assertIsNone(d["snapshot"])
        self.assertIsNone(d["last_run"])
        self.assertIsNone(d["undo"])
        html = S.render_plex(d, self.svc.cli_line)
        self.assertIn("No snapshot yet", html)
        self.assertIn("No run recorded yet", html)
        self.assertIn("Nothing has been changed in Plex yet, so there is nothing to undo", html)
        wj(os.path.join(self.sd, S.arrtool.ADDEDAT_REPORT), ["not", "a", "report"])
        wj(os.path.join(self.sd, S.arrtool.ADDEDAT_SNAPSHOT), {"sections": "junk"})
        self.assertIsNone(self.svc.plex_page()["last_run"])
        self.assertIsNone(self.svc.plex_page()["snapshot"])

    def test_http_no_plex_call(self):
        srv = Server(self.svc)
        try:
            self.assertEqual(srv.req("GET", "/plex")[0], 301)                     # the old address
            code, body = srv.req("GET", "/media?server=plex")
            self.assertEqual(code, 200)
            self.assertIn("Last Plex date fix run", body)
            code, body = srv.req("GET", "/api/plex")
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(body)["undo"]["journal"], self.journal)
            code, _ = srv.post("/plex", {})
            self.assertEqual(code, 404)                                          # nothing to post to
        finally:
            srv.close()
        self.assertEqual(self.svc.runner.calls, [])                              # no job was started


EVIL = "<script>alert(1)</script> & \"Heat\" 'x'"
WHY = {"query": EVIL, "season": None, "errors": ["radarr-4k: <b>401</b>"], "unreachable": ["sonarr<i>"],
       "sweep_waiting": "parity <check>", "sweep_waiting_at": "2026-12-06T03:00:00",
       "titles": [{"instance": "radarr", "app": "radarr", "id": 7, "title": EVIL, "year": 1995, "monitored": True,
                   "mode": "tier", "profile": "<HD>", "policy": "x265", "file": "Heat.1995.<x264>-GRP.mkv",
                   "profile_best": 2500, "notes": ["note <u>one</u>"],
                   "targets": [{"lane": "upgrade", "season": "", "reason": "x264 <file>", "skip": "searched <2 d> ago",
                                "queued": True, "streak": 3, "last_search": "2026-12-05T02:00:00",
                                "history": [{"at": "2026-12-05T02:00:00", "result": "nothing <found>",
                                             "release": "R<1>"}],
                                "near_miss": {"at": "2026-12-05T02:05:00", "reasons": [["size", 2]],
                                              "top": [{"title": "Heat.<2160p>", "score": 900,
                                                       "rejections": ["too <big>"]}]},
                                "min_tier": "t<1>", "plan": {"at": "2026-12-06T01:00:00", "position": 41,
                                                             "eligible": 300},
                                "lane_today": 4, "lane_per_day": 20}],
                   "verdict": "held: <searched> recently"},
                  {"instance": "sonarr", "app": "sonarr", "id": 9, "title": "Show", "year": 2001, "monitored": False,
                   "mode": "tier", "file": ["S01: x264 <a>", "S02: x265"], "notes": [], "targets": [],
                   "verdict": "not monitored"}]}


class WhyNot(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={})
        self.seen = []

    def fake(self, rc=0, out=None, err=""):
        def run(a):
            self.seen.append(a)
            return subprocess.CompletedProcess(a, rc, json.dumps(WHY, indent=1) + "\n" if out is None else out, err)
        self.svc.explain_runner = run

    def test_subprocess_args(self):
        self.fake()
        self.svc.why_not("  -Heat (1995) ", " 2 ")
        a = self.seen[0]
        self.assertEqual(a[:2], [sys.executable, S.ARRTOOL])
        self.assertEqual(a[2:2 + len(self.svc.flags())], self.svc.flags())
        self.assertEqual(a[2 + len(self.svc.flags()):], ["why-not", "--title=-Heat (1995)", "--json", "--season", "2"])
        self.svc.why_not("Heat")
        self.assertNotIn("--season", self.seen[1])
        for bad, season in (("", None), ("x" * 201, None), ("a\nb", None), ("Heat", "two"), ("Heat", "-1")):
            with self.assertRaises(ValueError):
                self.svc.why_not(bad, season)
        self.svc.why_not("x" * 200)                                              # the cap itself is fine
        self.assertEqual(len(self.seen), 3)

    def test_busy_lock(self):
        self.fake()
        self.svc.explain_lock.acquire()
        try:
            with self.assertRaises(BlockingIOError):
                self.svc.why_not("Heat")
        finally:
            self.svc.explain_lock.release()
        self.assertEqual(self.seen, [])
        self.svc.why_not("Heat")                                                 # released again after a run
        self.assertTrue(self.svc.explain_lock.acquire(blocking=False))
        self.svc.explain_lock.release()

    def test_stop_message(self):
        self.fake(rc=2, out="", err="STOP: why-not: 14 titles match 'the'; name one (add the year)\n")
        with self.assertRaises(RuntimeError) as cm:
            self.svc.why_not("the")
        # the CLI's "STOP:" prefix is the tool's own word: the page shows only the reason
        self.assertEqual(str(cm.exception), "why-not: 14 titles match 'the'; name one (add the year)")
        self.fake(rc=2, out="", err="STOP: radarr: 401 apikey=0123456789abcdef0123456789abcdef\n")
        with self.assertRaises(RuntimeError) as cm:
            self.svc.why_not("Heat")
        self.assertNotIn("0123456789abcdef", str(cm.exception))
        self.fake(rc=3, out="", err="Traceback\n")
        with self.assertRaises(RuntimeError) as cm:
            self.svc.why_not("Heat")
        self.assertIn("exit code 3", str(cm.exception))      # the exit code, as the exact error

    def test_no_match(self):
        none = dict(WHY, query="Nothing Here", titles=[], errors=[], unreachable=[], sweep_waiting=None)
        self.fake(rc=1, out="some note first\n" + json.dumps(none, indent=1))
        self.assertEqual(self.svc.why_not("Nothing Here")["titles"], [])
        html = S.render_why_not(none, "Nothing Here (2001)")
        self.assertIn("No movie or series matches “Nothing Here”", html)
        html = S.render_why_not(dict(none, query="X (2001)"), "X (2001)")
        self.assertIn("(with that year)", html)

    def test_page_escapes_everything(self):
        html = S.render_why_not(WHY, EVIL, "2")
        assert_scripts_ok(self, html)
        for raw in ("<b>401</b>", "<i>", "<check>", "<HD>", "<x264>", "<u>one</u>", "<file>", "<2 d>", "<found>",
                    "R<1>", "<2160p>", "<big>", "t<1>", "<searched>", "<a>"):
            self.assertNotIn(raw, html, raw)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;Heat&quot; &#x27;x&#x27;", html)
        self.assertNotIn("(held: &lt;searched&gt; recently)", html)      # no bracketed verdict: the answer says it
        self.assertIn("41st in line of 300", html)
        self.assertIn("in the queue now", html)
        self.assertIn("not monitored", html)
        self.assertIn("files (2)", html)
        self.assertIn("<a href='/search' aria-current=page>", html)             # an answer sits on Upgrade search
        self.assertNotIn("<form method=post", html)

    def test_search_has_the_form_and_http(self):
        self.assertIn("action='/why-not'", S.render_search(None))
        self.assertIn("Why hasn't this title upgraded?", S.render_search({"at": "x"}))
        self.assertNotIn("/why-not", S.NAV_HUB)                       # the form is a section of Upgrade search
        self.assertIn("<a href='/search' aria-current=page>", S.hub_tabs("Why not"))
        self.fake()
        srv = Server(self.svc)
        try:
            code, body = srv.req("GET", "/why-not")
            self.assertEqual(code, 301)                                          # no title: the form on /search
            self.assertEqual(self.seen, [])
            code, body = srv.req("GET", "/why-not?" + urllib.parse.urlencode({"title": EVIL, "season": "1"}))
            self.assertEqual(code, 200)
            assert_scripts_ok(self, body)
            self.assertIn("--season", self.seen[-1])
            code, body = srv.req("GET", "/api/why-not?title=Heat")
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(body)["titles"][0]["id"], 7)
            code, body = srv.req("GET", "/why-not?title=Heat&season=x")
            self.assertEqual(code, 400)
            self.assertIn("season: a number", body)
            code, _ = srv.req("GET", "/api/why-not")
            self.assertEqual(code, 400)
            self.fake(rc=2, out="", err="STOP: why-not: 12 titles match 'a'\n")
            code, body = srv.req("GET", "/why-not?title=a")
            self.assertEqual(code, 502)                  # R2 S08-04: a failure is a 502 on the page too
            self.assertIn("why-not: 12 titles match &#x27;a&#x27;", body)
            self.assertNotIn("STOP:", body)
            code, body = srv.req("GET", "/api/why-not?title=a")
            self.assertEqual(code, 502)
            self.svc.explain_lock.acquire()
            wait, S.LOOKUP_WAIT = S.LOOKUP_WAIT, 0.2     # R2 S08-04: it waits for another lookup a while first
            try:
                code, body = srv.req("GET", "/why-not?title=a")
                self.assertEqual(code, 429)
                self.assertIn("Another title lookup is running", body)
                self.assertIn(">Try again</a>", body)
            finally:
                S.LOOKUP_WAIT = wait
                self.svc.explain_lock.release()
            code, _ = srv.req("HEAD", "/why-not?title=a")
            self.assertEqual(code, 405)                                          # a HEAD never runs it
        finally:
            srv.close()


class AuditFindingsAreNotFailures(C.ServiceBase):
    def test_rc1_with_headline_is_findings(self):
        jobs = {j: {"enabled": True, "at": "05:00"} for j in S.AUDIT_HEADLINES}
        svc = self.service(jobs=jobs)
        svc.runner.lines = {j: [h + " 3 finding(s)"] for j, h in S.AUDIT_HEADLINES.items()}
        svc.runner.rcs = {j: 1 for j in S.AUDIT_HEADLINES}
        for j in S.AUDIT_HEADLINES:
            svc.run_job(j)
            self.assertEqual(svc.jobs[j]["fails"], 0, j)
            self.assertNotIn(f"job failed: {j}", svc.problems)
            self.assertIn(j, S.FINDINGS_LINK)
        svc.runner.lines = {"usenet-audit": ["Traceback ...", "CRASHED: see the traceback above"]}
        svc.runner.rcs = {"usenet-audit": 1}
        svc.run_job("usenet-audit")
        self.assertEqual(svc.jobs["usenet-audit"]["fails"], 1)       # rc 1 without the headline is still a failure


if __name__ == "__main__":
    unittest.main()
