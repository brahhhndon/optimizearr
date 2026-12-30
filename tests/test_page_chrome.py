"""Servarr polish: toolbar actions, sidebar badges and the running pill, the theme switch, sortable
headings and quick filters, the confirm dialog, the Disk Space panel and the page footer. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, re, sys, time, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_ui import Server, nav_of, wj  # noqa: E402


def forms(html):
    """[(action, {field: value})] for every POST form in the page"""
    out = []
    for m in re.finditer(r"<form[^>]*method=post action='([^']+)'>(.*?)</form>", html, re.S):
        out.append((m.group(1), dict(re.findall(r"name='([^']+)' value='([^']*)'", m.group(2)))))
    return out


def toolbar(html):
    m = re.search(r"<div class=toolbar>.*?</div></div>", html, re.S)
    return m.group(0) if m else ""


class Toolbar(unittest.TestCase):
    def tearDown(self):
        S.TOOLBAR_STATE_FN = lambda: {}
        S.THEME_FN = lambda: "dark"

    def test_each_page_posts_only_to_allowed_endpoints(self):
        allowed = {"/jobs/run", "/api/stop-sweep", "/changes/plan"}            # Discard stays on Changes
        S.TOOLBAR_STATE_FN = lambda: {"sweep_running": True, "staged": 2}
        for title in S.PAGE_ACTIONS:
            tb = toolbar(S.page(title, "<p>x</p>"))
            fs = forms(tb)
            self.assertTrue(fs, title)
            for action, f in fs:
                self.assertIn(action, allowed, title)
                if action == "/jobs/run":
                    self.assertIn(f["job"], S.RUN_NOW, title)              # only read-only jobs
                    self.assertEqual(f["via"], "toolbar")
                    self.assertEqual(f["back"], S.PAGE_PATH[title])
                    self.assertIn(f["back"], S.NAV_PAGES)                  # /jobs/run's back list takes it
            self.assertNotIn("apply", tb.split("<div class=tb>", 1)[-1].lower(), title)   # its buttons and links
            self.assertNotIn("action='/act", tb, title)
        self.assertTrue(S.TOOLBAR_JOBS <= set(S.RUN_NOW))
        for j in ("queue-clean", "leaving-soon", "plex-addedat", "repair-imports"):
            self.assertNotIn(j, S.TOOLBAR_JOBS)

    def test_pages_and_their_jobs(self):
        # each button is named by what it runs
        want = {"Apps": ("fleet", "Check again"), "Plex": ("plex-check", "Check again"),
                "Upgrades": ("upgrade-report", "Check again"), "Indexers": ("scorecard", "Check again"),
                "Mismatches": ("audit", "Check again"), "Search": ("search-report", "Check again")}
        for title, (job, label) in want.items():
            fs = forms(toolbar(S.page(title, "")))
            self.assertEqual([f["job"] for a, f in fs if a == "/jobs/run"], [job], title)
            self.assertIn(f">{label}</button>", toolbar(S.page(title, "")), title)
        st = [f["job"] for a, f in forms(toolbar(S.page("Status", ""))) if a == "/jobs/run"]
        self.assertEqual(st, ["verify", "drift"])
        # links stay after a divider, and a page without actions keeps only its links
        tb = toolbar(S.page("Apps", ""))
        self.assertLess(tb.index("</form><i></i><a href='/settings?tab=libraries#find'"), len(tb))
        self.assertIn("href='/settings?tab=keys'", tb)
        self.assertIn("--ic:url(/ui/key.svg)", tb)                         # Keys has the key icon, not the gear
        self.assertEqual(forms(toolbar(S.page("Tasks", ""))), [])
        self.assertIn("href='/settings?tab=schedule'", toolbar(S.page("Tasks", "")))
        # a link the tab row right under the toolbar shows isn't repeated in it
        self.assertNotIn("href='/system/logs'", toolbar(S.page("Tasks", "")))
        self.assertNotIn("href='/search'", toolbar(S.page("Upgrades", "")))

    def test_conditional_buttons(self):
        S.TOOLBAR_STATE_FN = lambda: {"sweep_running": False, "staged": 0}
        self.assertNotIn("/api/stop-sweep", toolbar(S.page("Status", "")))
        ch = toolbar(S.page("Changes", ""))
        self.assertNotIn("action='/changes/plan'", ch)       # step 2 of the page has the one Run plan
        self.assertNotIn("/changes/discard", ch)
        S.TOOLBAR_STATE_FN = lambda: {"sweep_running": True, "staged": 3}
        # one Stop control: "Stop upgrade search" in Status's upgrade-search section, not a second one up here
        self.assertNotIn("action='/api/stop-sweep'", toolbar(S.page("Status", "")))
        # Discard throws every staged change away: never one click from the toolbar, only behind its confirm page
        self.assertNotIn("/changes/discard", toolbar(S.page("Changes", "")))
        S.TOOLBAR_STATE_FN = lambda: 1 / 0                       # a broken state reader hides the extras only
        self.assertNotIn("/api/stop-sweep", toolbar(S.page("Status", "")))
        self.assertIn("value='verify'", toolbar(S.page("Status", "")))

    def test_buttons_look_like_the_links(self):
        b = toolbar(S.page("Apps", ""))
        self.assertIn("<form class='inline tba' method=post action='/jobs/run'>", b)
        self.assertIn("style='--ic:url(/ui/refresh.svg)'", b)
        self.assertIn("aria-label='Check again: run the Apps check now'", b)   # visible words first
        self.assertIn(".toolbar .tb form.tba>button{", S.CSS)
        for ic in ("refresh", "verify", "drift", "stop", "plan", "discard", "remove", "block", "open", "monitored",
                   "unmonitored"):
            self.assertIsNotNone(S.ui_icon_svg(ic), ic)


class RefreshLimit(C.ServiceBase):
    def test_toolbar_refresh_and_run_now_are_one_rule(self):                 # one limit, 2 minutes
        svc = self.service(jobs={"fleet": {"every_hours": 6}})
        self.assertEqual(S.TOOLBAR_REFRESH_EVERY, 120)
        self.assertEqual(S.RUN_NOW_EVERY, S.TOOLBAR_REFRESH_EVERY)
        self.assertEqual(svc.run_now("fleet", S.TOOLBAR_REFRESH_EVERY), "fleet queued")
        svc.queue.clear()
        self.clock.advance(seconds=60)
        with self.assertRaisesRegex(ValueError, "once every 2 minutes"):
            svc.run_now("fleet", S.TOOLBAR_REFRESH_EVERY)
        with self.assertRaisesRegex(ValueError, "once every 2 minutes"):       # Run now: the same words, same wait
            svc.run_now("fleet")
        self.clock.advance(seconds=61)
        self.assertEqual(svc.run_now("fleet"), "fleet queued")

    def test_through_the_page(self):
        svc = self.service(jobs={"fleet": {"every_hours": 6}, "scorecard": {"at": "06:30"}})
        srv = Server(svc)
        try:
            code, _ = srv.post("/jobs/run", {"job": "fleet", "back": "/apps", "via": "toolbar"})
            self.assertEqual(code, 303)
            svc.queue.clear()
            self.clock.advance(seconds=150)
            code, _ = srv.post("/jobs/run", {"job": "fleet", "back": "/apps", "via": "toolbar"})
            self.assertEqual(code, 303)                                    # 2.5 min later: allowed again
            svc.queue.clear()
            self.clock.advance(seconds=60)
            code, _ = srv.post("/jobs/run", {"job": "fleet", "back": "/apps"}, accept="text/plain")
            self.assertEqual(code, 429)                                    # Run now: the same 2 minutes
            code, _ = srv.post("/jobs/run", {"job": "groups-report", "back": "/", "via": "toolbar"})
            self.assertEqual(code, 303)
            svc.queue.clear()
            self.clock.advance(seconds=60)
            code, _ = srv.post("/jobs/run", {"job": "groups-report", "back": "/", "via": "toolbar"}, accept="text/plain")
            self.assertEqual(code, 429)
            code, _ = srv.post("/jobs/run", {"job": "groups-report", "back": "/", "via": "toolbar"})
            self.assertEqual(code, 303)                    # a browser: back to the page, the refusal in its banner
            # a writer is never runnable, toolbar or not
            code, _ = srv.post("/jobs/run", {"job": "queue-clean", "back": "/queue", "via": "toolbar"},
                               accept="text/plain")
            self.assertEqual(code, 400)
            # the way back is the toolbar's page
            self.clock.advance(seconds=900)
            c = __import__("http.client").client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
            c.request("POST", "/jobs/run", urllib.parse.urlencode({"job": "scorecard", "back": "/indexers",
                                                                    "via": "toolbar"}),
                      {"Content-Type": "application/x-www-form-urlencoded", "Host": srv.host,
                       "Origin": f"http://{srv.host}", "Accept": "text/html"})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 303)
            self.assertRegex(r.getheader("Location"), r"^/indexers\?msg=[0-9a-f]{12}#msg\Z")   # and what was queued
            self.assertIn("queued", svc.flash[r.getheader("Location").split("=")[1][:12]])
            c.close()
        finally:
            srv.close()


class Badges(C.ServiceBase):
    def test_nav_badges_and_running_pill(self):
        nav = S.nav_html("/", 2, {"/queue": (3, "info"), "/changes": (1, "warn"), "/apps": (2, "bad"),
                                  "/fix": (9, "info"), "/plex": (0, "bad"), "/trends": (1, "evil'")})
        self.assertIn("Queue <span class='n info' title='3 downloads to look at'><span aria-hidden=true>3</span>", nav)
        # a top-level link: its own badge; every badge says what it counts (hover and screen reader)
        self.assertIn("Changes to apply <span class='n warn' title='1 change staged, not applied yet'><span "
                      "aria-hidden=true>1</span><span class=sr>1 change staged, not applied yet</span>", nav)
        # 1.0.9 (16): the sum's words list each page's part
        self.assertIn("System <span class='n bad' title='2 in System to look at: ", nav)
        open_ = S.nav_html("/apps", 0, {"/changes": (1, "warn"), "/apps": (2, "bad")})
        self.assertIn("Apps <span class='n bad' title='2 things to look at on Apps'><span aria-hidden=true>2</span>",
                      open_)                                                # an open one shows them on the page
        self.assertIn("<details class='grp g3 cur' open>", open_)
        self.assertIn("To fix <span class='n bad' title='2 problems to fix'><span aria-hidden=true>2</span>", nav)   # its own count
        self.assertNotIn("evil", nav)
        # To fix, Queue, Changes to apply; System's total + Apps (1.1.2: the phone's bar has its own, decision 14)
        self.assertEqual(re.sub(r"<div class=pbar.*?</div>", "", nav).count("class='n "), 5)
        html = S.nav_fill(S.page("Status", ""), "/", 0, None, "verify")
        # a scheduled job's pill opens its own row on Tasks
        self.assertIn("<a class='pill p-run runpill rp-job' href='/system/tasks#job-verify' title='Running now: Config check' "
                      "aria-label='Running: Config check'>Running: Config check</a><div class=hl>", html)
        self.assertIn("<span class=runbar aria-hidden=true></span>", html)
        self.assertNotIn("Running:", S.nav_fill(S.page("Status", ""), "/", 0))
        self.assertIn("@keyframes runbar", S.CSS)
        self.assertIn("prefers-reduced-motion:reduce", S.CSS)
        self.assertIn("&lt;x&gt;", S.running_html("<x>"))

    def test_setup_count_is_never_stale(self):
        """1.0.5: the sidebar said 9/11 on every page until Setup or Status was opened again"""
        svc = self.service(jobs={})
        live = svc.nav_state()["badges"].get("setup")           # never counted yet: counted now, on any page
        self.assertTrue(live and live[0] < live[1])
        svc._setup_progress = (0, live[1])                     # an old count, from before a step was answered
        svc._setup_progress_at = None                           # what a POST leaves
        self.assertEqual(svc.nav_state()["badges"].get("setup"), live)
        svc._setup_progress = (0, live[1])
        svc._setup_progress_at = time.monotonic() - S.SETUP_BADGE_MAX_AGE - 1   # a job may have finished a step
        self.assertEqual(svc.nav_state()["badges"].get("setup"), live)
        svc._setup_progress = (0, live[1])
        svc._setup_progress_at = time.monotonic()               # fresh: no recount on every page
        self.assertEqual(svc.nav_state()["badges"].get("setup"), (0, live[1]))

    def test_service_counts(self):
        svc = self.service(jobs={})
        svc._setup_progress, svc._setup_progress_at = (9, 9), time.monotonic()   # Setup done: its own test below
        # (the sidebar's foot is always there, B2: the upgrade search's state and Report only)
        self.assertEqual(svc.nav_state(), {"badges": {"foot": {"sweep": "off", "report_only": False}},
                                           "running": None})
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"rows": [
            {"instance": "radarr", "downloadId": "a", "title": "Q", "category": "needs_you"},
            {"instance": "radarr", "downloadId": "b", "title": "R", "category": "needs_you"},
            {"instance": "radarr", "downloadId": "c", "title": "S", "category": "stalled"}]})
        wj(os.path.join(svc.state_dir, "fleet.json"), {"at": "x", "unreachable": ["sonarr"], "instances": {
            "radarr": {"app": "radarr", "health": [{"type": "error", "source": "IndexerStatusCheck"}]}}})
        os.makedirs(svc.pending_dir, exist_ok=True)
        wj(os.path.join(svc.pending_dir, "pending.json"), {"edits": [{"kind": "move", "group": "X", "tier": "t1"}]})
        svc.running = "drift"
        ns = svc.nav_state()
        # the queue's waiting downloads are To fix problems: counted there, not again on Queue
        # staged: amber, like To fix's warn count (1.0.7), with its own words
        self.assertEqual({k: v for k, v in ns["badges"].items() if k != "foot"},
                         {"/changes": (1, "warn", "1 change staged, not applied yet: move X to x264 Tier 1",
                                       "/changes"),
                          "/apps": (2, "bad", "2 things to look at on Apps: sonarr, radarr", "/apps#look"),
                          # 1.1.2 (F5-3): the arr's own indexer health is counted on Indexers too
                          "/indexers": ns["badges"]["/indexers"]})
        self.assertEqual(ns["badges"]["/indexers"][:2], (1, "bad"))
        self.assertEqual(ns["running"], "drift")
        svc.running = None
        svc.sweep["state"] = "running"
        # 1.1.1: a run winding down after the search was turned off says so; on, it is searching
        self.assertEqual(svc.nav_state()["running"], S.UPGRADE_SEARCH_STOPPING)
        svc.sweep["enabled"] = True
        self.assertEqual(svc.nav_state()["running"], "upgrade search")
        wj(os.path.join(svc.state_dir, "fleet.json"), {"at": "x", "instances": {
            "radarr": {"app": "radarr", "findings": [{"sev": "danger", "check": "x", "msg": "y"}]}}})
        self.assertEqual(svc.nav_state()["badges"]["/apps"][:2], (1, "bad"))      # a danger: red, as on the Status tile
        srv = Server(svc)
        try:
            code, body = srv.req("GET", "/apps")
            self.assertEqual(code, 200)
            self.assertIn("<a href='/queue'>Queue</a>", nav_of(body))
            self.assertIn("To fix <span class='n bad'", nav_of(body))
            # the upgrade search runs all day: a still pill that opens its section, no moving bar
            self.assertIn("href='/search#sweep' title='The upgrade search is running", body)
            self.assertNotIn("class=runbar", body)
        finally:
            srv.close()

    def test_toolbar_state(self):
        svc = self.service(jobs={"sweep": {"enabled": True}})
        ts = svc.toolbar_state()
        self.assertEqual({k: ts[k] for k in ("sweep_running", "staged")}, {"sweep_running": False, "staged": 0})
        self.assertIsInstance(ts["jobs_off"], list)             # Check again is left out for a job that is off
        svc.sweep["state"] = "running"
        self.assertTrue(svc.toolbar_state()["sweep_running"])
        os.makedirs(svc.state_dir, exist_ok=True)
        open(svc.stop_file, "w").close()
        self.assertFalse(svc.toolbar_state()["sweep_running"])          # stop already asked for


class Theme(C.ServiceBase):
    def tearDown(self):
        S.THEME_FN = lambda: "dark"
        super().tearDown()

    def test_config_key(self):
        self.assertEqual(S.service_config({})["ui_theme"], "dark")
        for t in ("dark", "light", "auto"):
            self.assertEqual(S.service_config({"service": {"ui_theme": t}})["ui_theme"], t)
        with self.assertRaisesRegex(ValueError, "ui_theme"):
            S.service_config({"service": {"ui_theme": "neon"}})

    def test_html_attribute_and_css(self):
        self.assertIn("<html lang=en data-theme=dark>", S.page("Status", ""))
        S.THEME_FN = lambda: "light"
        self.assertIn("<html lang=en data-theme=light>", S.page("Status", ""))
        S.THEME_FN = lambda: "x' onload='y"
        self.assertIn("<html lang=en data-theme=dark>", S.page("Status", ""))
        css = S.CSS
        # auto: the browser decides; light: always; dark: never gets the light rules
        self.assertIn("@media (prefers-color-scheme:light){html[data-theme=auto]{color-scheme:light;", css)
        self.assertIn("html[data-theme=light]{color-scheme:light;", css)
        self.assertNotIn("data-theme=dark]", css)
        self.assertNotIn("@media (prefers-color-scheme:light){:root", css)
        self.assertIn(":where(html[data-theme=light]) section:not(.empty),", css)

    def test_service_and_settings(self):
        self.cfg["service"] = {"ui_theme": "auto"}
        svc = self.service()
        self.assertEqual(svc.ui_theme(), "auto")
        self.assertIn("data-theme=auto", S.page("Help", ""))
        v = S.settings_view(svc)
        self.assertEqual(v["ui_theme"], "auto")
        html = S.render_config_tab("general", v, "password")
        self.assertIn("<select name=ui_theme>", html)
        self.assertIn("<option value=auto selected>", html)
        mutate, what = S.config_mutation({"section": "general", "allowed_hosts": "", "ui_theme": "light"}, svc.cfg)
        c = json.loads(json.dumps(svc.cfg))
        mutate(c)
        self.assertEqual(c["service"]["ui_theme"], "light")
        S.service_config(c)
        mutate, _ = S.config_mutation({"section": "general", "allowed_hosts": "", "ui_theme": "dark"}, c)
        mutate(c)
        self.assertNotIn("ui_theme", c.get("service") or {})                 # the default isn't written
        with self.assertRaisesRegex(ValueError, "theme"):
            S.config_mutation({"section": "general", "ui_theme": "neon"}, c)


class Tables(unittest.TestCase):
    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def test_sort_heading(self):
        th = S.sort_th("grabs", "grabs", "grabs", "asc", lambda k, d: S.page_url("/indexers", sort=k, dir=d), "num")
        self.assertEqual(th, "<th class=num aria-sort=ascending><a class='srt asc' href='/indexers?sort=grabs&amp;"
                             "dir=desc' title='Sort by Grabs'>Grabs</a></th>")
        th = S.sort_th("ok", "ok", "grabs", "asc", lambda k, d: S.page_url("/indexers", sort=k, dir=d))
        self.assertIn("href='/indexers?sort=ok&amp;dir=asc'", th)
        # 1.3.0: a size, a count or a date starts with its big or new end; the second press turns it around
        for cur, d, want in (("grabs", "asc", "desc"), ("size", "desc", "asc"), ("size", "asc", "desc"), ("size", "", "desc")):
            t2 = S.sort_th("size", "size", cur, d, lambda k, x: S.page_url("/storage", sort=k, dir=x), "num", "desc")
            self.assertIn(f"href='/storage?sort=size&amp;dir={want}'", t2, (cur, d))
        self.assertNotIn("aria-sort", th)
        self.assertEqual(S.page_url("/q", a="", b="x y&z", c=None), "/q?b=x%20y%26z")

    def test_scorecard_sorts(self):
        rep = {"indexers": [{"indexer": "B", "grabs": 5, "success": 90}, {"indexer": "A", "grabs": 9, "success": 10}],
               "grabs": 14, "days": 30}
        html = S.render_scorecard(rep, "grabs", "desc")
        self.assertLess(html.index("v>A</div>"), html.index("v>B</div>"))
        html = S.render_scorecard(rep, "indexer", "asc")
        self.assertLess(html.index("v>A</div>"), html.index("v>B</div>"))
        html = S.render_scorecard(rep, "ok", "desc")
        self.assertLess(html.index("v>B</div>"), html.index("v>A</div>"))
        self.assertIn("class=num><div class=v>9</div></td>", html)
        self.assertIn("class='srt desc'", html)
        S.render_scorecard(rep, "<x>", "sideways")                             # unknown: report order

    def test_queue_pills_proto_and_sort(self):
        rep = {"rows": [{"instance": "radarr", "title": "Zed", "category": "stalled", "protocol": "torrent"},
                        {"instance": "sonarr", "title": "Abe", "category": "stalled", "protocol": "usenet"},
                        {"instance": "radarr", "title": "Moe", "category": "needs_you", "protocol": "usenet"}]}
        r, bar = S.filter_queue(rep, {"proto": "usenet"})
        self.assertEqual([x["title"] for x in r["rows"]], ["Abe", "Moe"])
        self.assertIn("<a href='/queue?proto=usenet' aria-current=page>Usenet</a>", bar)
        for lbl in ("All", "Usenet", "Torrent"):
            self.assertIn(f">{lbl}</a>", bar)
        for lbl in ("Needs you", "Failed import", "Stalled"):              # the category drop-down has these
            self.assertNotIn(f">{lbl}</a>", bar)
        self.assertIn("<input type=hidden name='proto' value='usenet'>", bar)  # Filter keeps the protocol
        _, bar = S.filter_queue(rep, {})
        self.assertIn("<a href='/queue' aria-current=page>All</a>", bar)
        _, bar = S.filter_queue(rep, {"kind": "needs_you", "lib": "radarr", "q": "x y"})
        self.assertIn("<a href='/queue?q=x%20y&amp;lib=radarr&amp;kind=needs_you' aria-current=page>All</a>", bar)
        self.assertIn("<a href='/queue?q=x%20y&amp;lib=radarr&amp;kind=needs_you&amp;proto=torrent'>Torrent</a>",
                      bar)                                                    # the pills keep lib, q and category
        html = S.render_queue(rep, "report only", "cmd", q={"sort": "download", "dir": "asc", "lib": "radarr"})
        self.assertLess(html.index("Abe"), html.index("Zed"))
        self.assertIn("href='/queue?lib=radarr&amp;sort=download&amp;dir=desc&amp;open=stalled#q-stalled'", html)
        html = S.render_queue(rep, "report only", "cmd", q={"sort": "download", "dir": "desc"})
        self.assertLess(html.index("Zed"), html.index("Abe"))
        self.assertIn("<span class='pill p-torrent'>Torrent</span>", html)

    def test_a_queue_heading_opens_its_own_group(self):
        """1.2.10 (X3-1): each group's headings hold that group, not the last one's, and the filters stay"""
        cats = ("needs_you", "stalled", "malware")
        rep = {"rows": [{"instance": "radarr", "title": f"x {c}", "category": c, "protocol": "torrent"} for c in cats]}
        q = {"q": "x", "lib": "radarr", "kind": "k", "proto": "torrent"}
        h = S.render_queue(rep, "report only", "cmd", q=q)
        for c in cats:
            i = h.index(f"id='q-{c}'")
            links = re.findall(r"class='srt[^']*' href='([^']*)'", h[i:h.index("</table>", i)])
            self.assertEqual(len(links), 2, c)
            for x in links:
                self.assertRegex(x, rf"^/queue\?q=x&amp;lib=radarr&amp;kind=k&amp;proto=torrent&amp;sort=\w+&amp;dir=\w+&amp;open={c}#q-{c}\Z")
            got = dict(urllib.parse.parse_qsl(links[0].replace("&amp;", "&").split("?")[1].split("#")[0]))
            self.assertRegex(S.queue_back_base(got), S.QUEUE_BACK_RX)

    def test_queue_removes_keep_their_words(self):
        S.PAGE_AUTH_FN = lambda: "password"
        rep = {"rows": [{"instance": "radarr", "title": "Q", "category": "needs_you", "protocol": "torrent",
                         "downloadId": "abc", "movieId": 4, "queue_id": 7}]}
        html = S.render_queue(rep, "report only", "cmd", libs={"radarr": {"mode": "tiered"}})
        self.assertIn(">Import…</button>", html)                               # the primary keeps its words
        # the removes are words with a red outline, each named after its download for a screen reader
        self.assertIn("<button class='del' title='Asks first' aria-label='Remove Q from the queue…'>"
                      "Remove…</button>", html)
        self.assertIn("aria-label='Remove Q from the queue and blocklist it…'>Remove and blocklist…</button>", html)
        self.assertNotIn("class=ib", html)

    def test_mismatches_and_history_sort(self):
        mm = {"at": "x", "instances": {"radarr": {"counts": {"naming": 2}, "rows": [
            {"title": "B", "cause": "naming", "name": "b.mkv", "group": "ZZ", "tier": "t1"},
            {"title": "A", "cause": "naming", "name": "a.mkv", "group": "AA", "tier": "t2"}]}}}
        html = S.render_mismatches(mm, lambda *a: [], q={"sort": "group", "dir": "desc", "q": "x"})
        self.assertLess(html.index(">ZZ<"), html.index(">AA<"))
        self.assertIn("href='/mismatches?q=x&amp;sort=group&amp;dir=asc&amp;open=radarr#s-mm-radarr", html)
        ev = [{"at": f"2026-12-0{i}T10:00:00", "kind": k, "what": f"w{i}", "result": "ok", "bad": False}
              for i, k in ((3, "write"), (2, "backup"), (1, "write"))]
        html = S.render_history(ev)
        main = html[html.index("<main"):]                  # the head's script integrity value is base64: any letters
        self.assertLess(main.index("w3"), main.index("w1"))                     # newest first by default
        self.assertIn("<th aria-sort=descending><a class='srt desc' href='/activity?sort=when&amp;dir=asc'", html)
        html = S.render_history(ev, sort="when", d="asc")
        self.assertLess(html.index("w1"), html.index("w3"))
        html = S.render_history(ev, sort="type", d="asc")
        self.assertLess(html.index("w2"), html.index("w3"))
        self.assertIn("<div class='qf kinds' aria-label='Activity kinds'>", html)

    def test_fix_sort_direction(self):
        items = [{"id": f"storage:{i}", "area": "storage", "what": f"T{i}", "library": "", "detail": "",
                  "fix": "f", "ignored": False, "cmd": None, "link": None} for i in range(3)]
        html = S.render_fix(items, area="storage", sort="what", d="desc")
        self.assertLess(html.index(">T2<"), html.index(">T0<"))
        self.assertIn("href='/fix?area=storage&amp;sort=what'", html)            # back to ascending
        self.assertNotIn("Sort: ", html)

    def test_pager(self):
        self.assertEqual(S.pager(lambda n: f"/x?page={n}", 1, 1), "")
        p = S.pager(lambda n: f"/x?page={n}", 2, 5)
        self.assertIn("<span class=at>Page 2 of 5</span>", p)
        for sym, n in (("«", 1), ("‹", 1), ("›", 3), ("»", 5)):
            self.assertIn(f"page={n}' title=", p)
            self.assertIn(f">{sym}</a>", p)
        p = S.pager(lambda n: f"/x?page={n}", 1, 3)
        self.assertIn("<span class=off aria-hidden=true>«</span>", p)

    def test_releases_columns_pills_and_explain(self):
        S.PAGE_AUTH_FN = lambda: "password"
        res = {"total": 2, "releases": [
            {"guid": "g1", "indexerId": 2, "title": "Movie.2019.1080p.BluRay.x265-GRP", "languages": ["English"],
             "size": 8e9, "age": 4, "score": 4700, "rejected": False, "protocol": "torrent", "seeders": 31,
             "quality": "Bluray-1080p", "indexer": "IdxA"},
            {"guid": "g2", "indexerId": 2, "title": "Movie.WEB", "rejected": True, "score": -10000,
             "rejections": ["Not an upgrade", "Size <x>"], "protocol": "usenet", "quality": "WEBDL-1080p"}]}
        html = S.render_releases(res, {"instance": "radarr", "item": "5", "title": "Movie"}, "/fix?area=dubbed")
        heads = re.findall(r"<th[^>]*>([^<]*)</th>", html)
        self.assertEqual(heads, ["source", "age", "title", "indexer", "size", "peers", "language", "quality",
                                 "score"])
        self.assertIn("<th class=act><span class=sr>Actions</span></th>", html)     # the action column has a name
        self.assertIn("<span class='pill p-torrent'>Torrent</span>", html)
        self.assertIn("<span class='pill p-usenet'>Usenet</span>", html)
        self.assertIn("<span class='pill q-bluray'>Bluray-1080p</span>", html)
        self.assertIn("<span class='pill q-web'>WEBDL-1080p</span>", html)
        self.assertIn("<span class='pill lab spos'>4,700</span>", html)
        self.assertIn("<span class='pill lab sneg'>-10,000</span>", html)
        self.assertIn("<details class=pop><summary title='Rejected'", html)
        self.assertIn("<li>Size &lt;x&gt;</li>", html)
        self.assertIn("href='/explain?title=Movie.2019.1080p.BluRay.x265-GRP&amp;instance=radarr'", html)
        self.assertIn("class=num><div class=v><span title='31 seeders. Leechers not reported'>31</span></div></td>", html)
        self.assertIn(">Grab</button>", html)
        self.assertIn(">Grab anyway</button>", html)

    def test_monitored_icon(self):
        self.assertIn("monitored.svg", S.mon_icon(True))
        self.assertIn("unmonitored.svg", S.mon_icon(False))
        self.assertEqual(S.mon_icon(None), "")


class Confirm(unittest.TestCase):
    def test_dialog(self):
        html = S.render_confirm("Confirm", "<h2>Delete this file of X?</h2><p>body</p>", "/act",
                                {"do": "delete-file", "confirmed": "0", "x": "a'b"}, "Delete the file", "/fix",
                                danger=True)
        self.assertIn("<section class='dlg dlg-bad dlg-del' aria-labelledby=dlg-h><h2 class=dlg-h id=dlg-h>Delete "
                      "this file of X?</h2><div class=dlg-b><p>body</p>", html)   # the body's heading shows once
        self.assertNotIn("role=dialog", html)
        f = html.index("<div class=dlg-f>")
        self.assertLess(html.index(">Cancel, back to To fix</a>", f), html.index("<button class='danger'>Delete the file</button>", f))
        self.assertEqual(html.count("name=confirmed"), 1)
        self.assertIn("<input type=hidden name=confirmed value=1>", html)
        self.assertIn("value='a&#x27;b'", html)
        self.assertIn("<section class='dlg dlg-pri'", S.render_confirm("Confirm", "<h2>Apply the plan?</h2>",
                                                                   S.APPLY_POST, {}, "Apply", "/changes"))
        info = S.render_confirm("Confirm", "<p>no heading</p>", "/act", {"do": "monitor"}, "Confirm", "/fix")
        self.assertIn("<section class='dlg dlg-info'", info)
        self.assertIn("<h2 class=dlg-h id=dlg-h>Confirm</h2>", info)
        self.assertIn("<button class='pri'>Confirm</button>", info)


class DiskSpace(C.ServiceBase):
    def test_rows_and_bars(self):
        guards = [{"guard": "cache", "state": "ok", "detail": "/mnt/cache 63% full, 370 GB free",
                   "free_bytes": 370e9},
                  {"guard": "disk", "state": "wait", "detail": "disk /mnt/user is 93% full (limit 90%)"},
                  {"guard": "cache", "state": "ok", "detail": "cache is 85% full, 150 GB free", "free_bytes": 150e9},
                  {"guard": "mover", "state": "ok", "detail": "idle"},
                  {"guard": "cache", "state": "wait", "detail": "cannot read cache pool x: 5% full"}]
        rows = S.disk_rows(guards, {"radarr": 4e12, "sonarr": 4e12, "kids": 1e12, "lidarr": None})
        self.assertEqual([r["location"] for r in rows], ["cache pool /mnt/cache", "/mnt/user", "cache pool",
                                                         "kids root folder", "radarr, sonarr root folders"])
        self.assertAlmostEqual(rows[0]["total"], 370e9 / 0.37)
        self.assertIsNone(rows[1]["free"])
        html = S.render_disk(rows)
        self.assertIn("<span class=d-ok style='--w:63'>", html)
        self.assertIn("<span class=d-bad style='--w:93'>", html)
        self.assertIn("<span class=d-warn style='--w:85'>", html)
        self.assertIn("<td class=num>4.0 TB</td>", html)
        self.assertEqual(S.render_disk([]), "")

    def test_a_librarys_disk_gets_its_bar_from_the_audits_size(self):
        """1.3.0 (X7-4): amber by "nearly full", never red for its percentage alone"""
        free = {"radarr": 4e12, "sonarr": 4e12, "kids": 1e11}
        rows = S.disk_rows([], free, "", {"radarr": (100e12, False), "sonarr": (100e12, False), "kids": (None, True)})
        kids, big = sorted(rows, key=lambda r: r["free"])
        self.assertEqual((big["total"], big["pct"], big["low"]), (100e12, 96, False))
        self.assertEqual((kids["total"], kids["pct"]), (None, None))
        html = S.render_disk(rows)
        self.assertIn("<span class=d-ok style='--w:96'>", html)
        self.assertIn("<td class=num>100.0 TB</td>", html.replace("\xa0", " "))
        self.assertEqual(html.count("total unknown"), 1)
        self.assertNotIn("red above 90%", html)
        self.assertIn("diskstrip' id=disk><summary>", S.storage_disk_strip([big]))
        rows = S.disk_rows([], {"kids": 1e11}, "", {"kids": (10e12, True)})
        self.assertIn("<span class=d-warn style='--w:99'></span></span>99% <span class=warn>nearly full</span>", S.render_disk(rows))
        self.assertIn("diskstrip' id=disk open>", S.storage_disk_strip(rows))
        # a size smaller than the free space is no size
        self.assertIsNone(S.disk_rows([], {"kids": 2e12}, "", {"kids": (1e12, False)})[0]["total"])

    def test_the_service_hands_the_size_over(self):
        svc = self.service(jobs={})
        os.makedirs(os.path.join(svc.state_dir, "history"), exist_ok=True)
        at = datetime.datetime.now() - datetime.timedelta(days=1)
        with open(os.path.join(svc.state_dir, "history", f"{at:%Y-%m}.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": at.isoformat(timespec="seconds"), "instance": "radarr", "files": 1,
                                 "free_bytes": 2e12, "total_bytes": 8e12}) + "\n")
        row = next(r for r in svc.disk_space() if r["location"] == "radarr root folder")
        self.assertEqual((row["total"], row["pct"], row["low"]), (8e12, 75, False))

    def test_on_status_and_apps(self):
        svc = self.service(jobs={})
        os.makedirs(os.path.join(svc.state_dir, "history"), exist_ok=True)
        at = datetime.datetime.now() - datetime.timedelta(days=1)      # history is read against the real clock
        with open(os.path.join(svc.state_dir, "history", f"{at:%Y-%m}.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": at.isoformat(timespec="seconds"), "instance": "radarr", "files": 1,
                                 "free_bytes": 2e12}) + "\n")
        st = svc.status()
        self.assertTrue(any(r["location"] == "radarr root folder" for r in st["disk"]))
        self.assertNotIn("<section id=disk>", S.render(st))                       # Status: a summary
        self.assertIn("id=disk><b>Disk space:</b>", S.render_storage({}, {}, disk=st["disk"]))  # no total: one line
        svc._guards_cache = (0, ([{"guard": "cache", "detail": "cache is 50% full, 9 GB free", "free_bytes": 9e9}],
                                 None))
        rows = svc.disk_space()
        self.assertTrue(rows[0]["location"].startswith("cache pool"))      # named when the config names it
        self.assertIn("Disk space", S.render_fleet({"at": "x", "instances": {}}, rows))
        self.assertIn("Disk space", S.render_fleet(None, rows))


if __name__ == "__main__":
    unittest.main()
