"""1.1.0 PR 6, live updates: GET /ui/api/pulse (the page script's poll: its shape, ETag and 304, the login, nothing
secret), the log stream (Server-Sent Events: its caps, redaction, lifetime and heartbeat), and the meta refresh a page
keeps with script off. Offline: a real page server on 127.0.0.1.
Run: python3 -m unittest tests.test_live_updates -v"""
import http.client, json, os, re, sys, threading, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402

TOKEN = "live-updates-test-token-0123456789"
KEY = "apikey=" + "a" * 32
PULSE_KEYS = {"v", "gen", "state", "running", "nav", "foot", "queue", "batch", "checked"}


# ---------------------------------------------------------------- pulse
class Pulse(OX.Base):
    def pulse(self, headers=None, q=""):
        code, body, h = self.req("GET", S.PULSE_PATH + q, headers)
        return code, body, h

    def test_shape_etag_and_304(self):
        self.go()
        code, body, h = self.pulse()
        self.assertEqual(code, 200)
        self.assertTrue(h["Content-Type"].startswith("application/json"))
        p = json.loads(body)
        self.assertEqual(set(p), PULSE_KEYS)
        self.assertEqual(p["v"], 1)
        self.assertRegex(p["gen"], r"^[0-9a-f]{16}\Z")
        self.assertRegex(p["state"], r"^[0-9a-f]{16}\Z")
        self.assertEqual(set(p["nav"]), {"links", "groups", "mfix", "more"})
        self.assertEqual(len(p["nav"]["groups"]), len(S.NAV_MORE))
        self.assertIsInstance(p["foot"], list)
        self.assertIsInstance(p["queue"], list)
        self.assertLess(len(body), 8 * 1024)                       # small: polled every few seconds
        self.assertIn("ETag", h)
        self.assertIn("no-cache", h["Cache-Control"])
        code, body, h2 = self.pulse({"If-None-Match": h["ETag"]})
        self.assertEqual((code, body), (304, b""))
        self.assertEqual(h2["ETag"], h["ETag"])

    def test_staging_and_unstaging_move_the_state(self):
        """1.1.3 (U5-03): Changes kept "Plan current" and a green Apply after an Unstage, a second tab its old list"""
        self.go()
        seen = [self.svc.pulse_state()]
        lib = next(n for n, c in self.svc.cfg["instances"].items() if c.get("mode") == "tiered")
        for do in (lambda: self.svc.stage({"kind": "score", "instance": lib, "key": "prof", "value": 5150}),
                   lambda: self.svc.stage({"kind": "score", "instance": lib, "key": "sartre", "value": 4210}),
                   lambda: self.svc.unstage(0)):
            do()
            seen.append(self.svc.pulse_state())
        self.assertEqual(len(set(seen)), 4)
        self.svc.unstage(0)
        self.assertEqual(self.svc.pulse_state(), seen[0])          # nothing staged, as before: no reload for nothing
        self.assertEqual(json.loads(self.pulse()[1])["state"], seen[0])

    def test_a_queued_job_shows_and_moves_the_state(self):
        self.go()
        p0 = json.loads(self.pulse()[1])
        with self.svc.lock:
            self.svc.queue.append("audit")
        p1 = json.loads(self.pulse()[1])
        self.assertNotEqual(p1["state"], p0["state"])
        self.assertNotEqual(p1["gen"], p0["gen"])
        row = next(r for r in p1["queue"] if r["job"] == "audit")
        self.assertEqual(row["state"], "waiting")
        self.assertEqual(row["label"], S.job_label("audit")[0])
        # the same rows Tasks draws
        self.assertEqual(p1["queue"], S.run_queue_rows(self.svc.run_queue_view(), self.svc.run_batch_view()))

    def test_a_job_that_just_ended_well_is_named_for_a_minute(self):
        """X8-4: "Checked just now" beside the page's heading, never for a run that checked nothing"""
        self.go()
        now = self.svc.clock()

        def checked(ago, took=30.0, **job):
            at = S.iso(now - S.datetime.timedelta(seconds=ago + took))
            with self.svc.lock:
                self.svc.jobs["fleet"] = dict({"last": at, "rc": 0, "duration": took, "summary": "all fine"}, **job)
            return json.loads(self.pulse()[1])["checked"]
        with mock.patch.object(self.svc, "clock", lambda: now):
            self.assertEqual(checked(5), ["fleet"])
            self.assertEqual(checked(59), ["fleet"])
            self.assertEqual(checked(61), [])
            self.assertEqual(checked(5, rc=99, summary="could not start"), [])
            self.assertEqual(checked(5, rc=124, summary="TIMED OUT"), [])
            self.assertEqual(checked(5, summary="HELD: Plex is busy"), [])
            self.assertEqual(checked(5, not_read=True), [])
            with self.svc.lock:
                self.svc.jobs["fleet"].pop("not_read")
                self.svc.running = "fleet"                      # and it runs again: not done
            self.assertEqual(json.loads(self.pulse()[1])["checked"], [])
            with self.svc.lock:
                self.svc.running = None

    def test_running_job_and_pill(self):
        self.go()
        with self.svc.lock:
            self.svc.running, self.svc.running_at = "audit", self.svc.clock()
        p = json.loads(self.pulse()[1])
        self.assertEqual(p["running"]["h"], "/system/tasks#job-audit")
        self.assertTrue(p["running"]["bar"])
        row = p["queue"][0]
        self.assertEqual((row["job"], row["state"]), ("audit", "running"))
        self.assertRegex(row["since"], r"^\d\d:\d\d\Z")
        self.assertIsInstance(row["started"], int)
        # the seconds so far by the server's clock: the page counts up from it, never its clock against the server's
        self.assertIsInstance(row["age"], int)
        self.assertGreaterEqual(row["age"], 0)
        with self.svc.lock:
            self.svc.running = None

    def test_the_login_is_checked(self):
        self.go()
        ck = self.set_password()                               # a page password: every page needs the login
        self.assertEqual(self.pulse()[0], 401)
        self.assertEqual(self.pulse({"Accept": "text/html"})[0], 303)
        self.assertEqual(self.pulse({"Cookie": "oa_session=forged.x.y"})[0], 401)
        self.assertEqual(self.pulse(ck)[0], 200)

    def test_a_token(self):
        self.go(TOKEN)
        self.assertEqual(self.pulse()[0], 401)
        code, body, _ = self.pulse({"Authorization": f"Bearer {TOKEN}"})
        self.assertEqual(code, 200)
        self.assertNotIn(TOKEN, body.decode())

    def test_nothing_secret_or_private(self):
        self.go(TOKEN)
        with self.svc.lock:
            self.svc.queue.append("audit")
        body = self.pulse({"Authorization": f"Bearer {TOKEN}"})[1].decode()
        self.assertNotIn(TOKEN, body)
        self.assertEqual(S.SECRET_RX.sub("[redacted]", body), body)      # nothing key-shaped
        for private in (self.svc.config_path, self.svc.state_dir, self.svc.secrets_path, "secrets.json",
                        "api_key", "url"):
            self.assertNotIn(private, body)

    def test_only_get(self):
        self.go()
        self.assertEqual(self.req("POST", S.PULSE_PATH, self.origin, {})[0], 404)

    def test_act_token(self):
        self.go()
        ev = threading.Event()
        tok, done = self.svc.act_start({"do": "releases"}, "/fix", fn=lambda: ev.wait(10) and {"ok": True})
        self.assertFalse(done)
        p = json.loads(self.pulse(q=f"?t={tok}")[1])
        self.assertEqual(p["act"]["done"], False)
        self.assertIsInstance(p["act"]["started"], int)
        ev.set()
        for _ in range(100):
            if self.svc.act_peek(tok)["done"]:
                break
            time.sleep(0.05)
        self.assertTrue(json.loads(self.pulse(q=f"?t={tok}")[1])["act"]["done"])
        self.assertIsNone(json.loads(self.pulse(q="?t=" + "0" * 16)[1])["act"])     # gone (or never was)
        self.assertNotIn("act", json.loads(self.pulse(q="?t=../x")[1]))               # not a token: not asked
        self.assertNotIn("act", self.svc.pulse_view(tok, act=False))                   # a viewer: not theirs

    def test_act_only_for_the_owners_login(self):
        # token_for "post": the pages are open to a visitor with no login, but a slow button's result stays the
        # owner's
        self.go(token_for="post")
        ck = self.set_password()
        ev = threading.Event()
        self.addCleanup(ev.set)
        tok = self.svc.act_start({"do": "releases"}, "/fix", fn=lambda: ev.wait(10) and {"ok": True})[0]
        code, body, _ = self.pulse(q=f"?t={tok}")
        self.assertEqual(code, 200)
        self.assertNotIn("act", json.loads(body))
        self.assertEqual(json.loads(self.pulse(ck, q=f"?t={tok}")[1])["act"]["done"], False)


class PulseView(unittest.TestCase):
    """the sidebar's badges as data are the ones the sidebar draws (one source: nav_badge_spec)"""
    BADGES = {"/changes": (2, "warn"), "/apps": (3, "bad", "3 things to look at on Apps: a, b, c", "/apps#look"),
              "/indexers": (1, "warn", "1 indexer to look at: X"), "/system/tasks": (1, "bad", "1 job failing: Audit"),
              "fix_split": (4, 7), "setup": (3, 9), "foot": {"sweep": "running", "report_only": True}}

    def test_specs_draw_the_sidebar(self):
        nav = S.nav_html("/queue", 11, self.BADGES)
        for u, _ in S.NAV_MAIN + tuple(x for _, xs in S.NAV_MORE for x in xs):
            spec = S.nav_badge_spec(u, 11, self.BADGES)
            if spec:
                self.assertIn(S.nav_badge_html(spec), nav, u)
        for g, xs in S.NAV_MORE:
            spec = S.nav_group_spec(g, [u for u, _ in xs], self.BADGES)
            if spec:
                self.assertIn(S.nav_badge_html(spec), nav, g)
        self.assertEqual(S.nav_badge_spec("/fix", 11, self.BADGES), {"split": [4, 7], "w": "4 broken now, 7 more problems"})
        self.assertEqual(S.nav_badge_spec("/setup", 11, self.BADGES), {"ring": [3, 9]})
        # review 6 (F1-3): the phone's count is the red broken-now number alone, its words still both
        self.assertEqual(S.menu_fix_spec(11, self.BADGES), {"n": 4, "c": "bad", "w": "4 broken now, 7 more problems"})
        self.assertIsNone(S.menu_fix_spec(0, {}))
        rows = S.nav_foot_rows(self.BADGES["foot"])
        self.assertEqual([r["h"] for r in rows], ["/search#sweep", "/settings?tab=general#report-only"])
        self.assertIn(S.nav_foot(self.BADGES["foot"]), nav)
        self.assertTrue(rows[1]["ron"])

    def test_running_spec_draws_the_pill(self):
        self.assertIsNone(S.running_spec(None))
        self.assertEqual(S.running_html(None), "")
        sp = S.running_spec("audit")
        self.assertEqual(sp["h"], "/system/tasks#job-audit")
        self.assertIn(f"href='{sp['h']}'", S.running_html("audit"))
        self.assertFalse(S.running_spec("upgrade search")["bar"])
        self.assertNotIn("runbar", S.running_html("upgrade search"))

    def test_links_are_fixed_paths(self):
        # the page script sets an href only from these (live-nav.mjs HREF_RX)
        rx = re.compile(r"^/(?![/\\])[A-Za-z0-9/?=&#._-]{0,120}\Z")
        for r in S.nav_foot_rows({"sweep": "error", "report_only": False, "disk": {"free": 1e12, "days": 3}}):
            self.assertRegex(r["h"], rx)
        for n in list(S.JOB_ORDER) + ["upgrade search", "x"]:
            self.assertRegex(S.running_spec(n)["h"], rx)


# ---------------------------------------------------------------- the meta refresh
class MetaRefresh(unittest.TestCase):
    def test_with_the_script_it_is_in_noscript(self):
        h = S.page("Apps", "<p>x</p>", refresh=15)
        self.assertIn("<noscript><meta http-equiv=refresh content=15></noscript><meta name=live-every content=15>", h)
        self.assertEqual(h.count("http-equiv=refresh"), 1)
        self.assertIn(S.script_html(), h)

    def test_without_the_script_it_is_as_before(self):
        for h in (S.page("Apps", "<p>x</p>", refresh=15, script=False),
                  S.page("Confirm", "<p>x</p>", refresh=15),
                  S.page("Queue", "<input type=hidden name=confirmed value=1>", refresh=15)):
            self.assertIn("initial-scale=1'><meta http-equiv=refresh content=15><link", h)
            self.assertNotIn("noscript", h)
            self.assertNotIn("live-every", h)
        saved = dict(S._JS_CACHE)
        try:
            S._JS_CACHE.clear()
            S._JS_CACHE.update(files={}, hash="0" * 12, sri="")
            h = S.page("Apps", "<p>x</p>", refresh=15)
            self.assertIn("<meta http-equiv=refresh content=15><link", h)
            self.assertNotIn("noscript", h)
        finally:
            S._JS_CACHE.clear()
            S._JS_CACHE.update(saved)

    def test_no_refresh_no_marker(self):
        h = S.page("Apps", "<p>x</p>")
        self.assertNotIn("http-equiv=refresh", h)
        self.assertNotIn("live-every", h)

    def test_stop_auto_refresh_takes_both_out(self):
        h = S.page("Apps", "<h1>x</h1>", refresh=15)
        on = S.refresh_control(h, "/apps", "")
        self.assertIn("Stop auto-refresh", on)
        off = S.refresh_control(h, "/apps", "norefresh=1")
        self.assertNotIn("http-equiv=refresh", off)
        self.assertNotIn("live-every", off)
        self.assertNotIn("<noscript>", off)
        plain = S.page("Apps", "<h1>x</h1>", refresh=15, script=False)
        self.assertNotIn("http-equiv=refresh", S.refresh_control(plain, "/apps", "norefresh=1"))


class Item43Words(unittest.TestCase):
    """1.1.1 (item 43): the words a page says about reloading are true with script on and off"""

    def test_changes_says_it_reloads_when_done(self):
        h = S.job_running_html("Planning", S.PLAN_STEPS, queued=True)
        self.assertIn(S.RELOADS_WHEN_DONE, h)
        self.assertNotIn("refreshes every", h)
        self.assertNotIn("refreshes every", S.job_running_html("Planning", S.PLAN_STEPS, started=None))

    def test_a_running_backup_and_a_running_check_reload_the_page(self):
        h = S.backup_now_html({"running": True})
        self.assertIn(S.REFRESH_MARK, h)
        self.assertNotIn("refresh in a minute", h)
        p = S.page("Backups", "<section>" + h + "</section>")
        self.assertIn("<meta name=live-every content=15>", p)       # the meta refresh with script off

    def test_stop_auto_refresh_shows_with_script_too(self):
        css = S.load_css()
        self.assertNotIn("a.norefresh{display:none}", css)
        with open(os.path.join(ROOT, "ui", "css", "17-js-live.css")) as fh:
            self.assertNotIn("a.norefresh{display:none}", fh.read())

    def test_the_script_reloads_only_where_it_may(self):
        with open(os.path.join(ROOT, "ui", "js", "lib", "live-pulse.mjs")) as fh:
            js = fh.read()
        # a page that answered a POST, a page with ?norefresh=1 and the Working… page never reload on a change
        self.assertIn('meta("live-reload") === "1"', js)
        self.assertIn("!stopped(location.search)", js)
        self.assertIn("const mayReload = !wait && asGet", js)
        # the fallback asks for a POST's page again by GET, never by reload (that would send the form again)
        self.assertIn("location.replace(location.pathname + location.search)", js)
        self.assertNotIn("setTimeout(() => location.reload()", js)
        self.assertEqual(S.LIVE_RELOAD_META, "<meta name=live-reload content=1>")


class Pages(OX.Base):
    def test_page_carries_the_state_it_was_made_at(self):
        self.go()
        page = self.req("GET", "/system/tasks", {"Accept": "text/html"})[1].decode()
        m = re.search(r"<meta name=live-state content='([0-9a-f]{16})'>", page)
        self.assertTrue(m)
        self.assertEqual(m.group(1), json.loads(self.req("GET", S.PULSE_PATH)[1])["state"])
        self.assertIn("id=run-queue", page)

    def test_item43_a_gets_page_may_reload_itself_a_posts_page_may_not(self):
        # the script reloads a page once pulse's state moves, but only a page a GET answered: reloading a page a POST
        # answered would send its form again, so that one only says "Updated"
        self.go()
        page = self.req("GET", "/changes", {"Accept": "text/html"})[1].decode()
        self.assertIn("<meta name=live-state content='", page)
        self.assertEqual(page.count(S.LIVE_RELOAD_META), 1)
        code, body, _ = self.req("POST", S.BULK_HIDE_POST, dict(self.origin, Accept="text/html"), {"days": "x"})
        page = body.decode()
        self.assertGreaterEqual(code, 400)
        self.assertIn(S.script_html(), page)
        self.assertIn("<meta name=live-state content='", page)
        self.assertNotIn("live-reload", page)

    def test_a_confirm_carries_none(self):
        self.go()
        page = self.req("POST", "/logout", dict(self.origin, Accept="text/html"), {})[1].decode()
        self.assertIn("name=confirmed", page)
        self.assertNotIn("live-state", page)
        self.assertNotIn("live-reload", page)

    def test_working_page(self):
        self.go()
        ev = threading.Event()
        self.addCleanup(ev.set)
        tok, _ = self.svc.act_start({"do": "releases", "title": "T"}, "/fix", fn=lambda: ev.wait(10) and {"ok": True})
        page = self.req("GET", f"{S.ACT_WAIT_PATH}?t={tok}", {"Accept": "text/html"})[1].decode()
        self.assertIn(f"<span hidden id=act-wait data-t='{tok}' data-age=", page)
        self.assertIn("<noscript><meta http-equiv=refresh content=3></noscript>", page)

    def test_logs_page_marks_the_live_tail(self):
        self.go()
        p = os.path.join(self.svc.state_dir, "logs", "audit.log")
        with open(p, "w") as fh:
            fh.write("===== 2026-12-17 10:00:00 audit\nline one\n")
        page = self.req("GET", "/system/logs?job=audit", {"Accept": "text/html"})[1].decode()
        st = os.stat(p)
        self.assertIn(f"<span hidden id=live-log data-job='audit' data-at='{st.st_ino}.{st.st_size}'></span>", page)
        # a filtered view stays as it was read: no live tail
        page = self.req("GET", "/system/logs?job=audit&level=error", {"Accept": "text/html"})[1].decode()
        self.assertNotIn("id=live-log", page)


# ---------------------------------------------------------------- the log stream
class StreamRead(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "audit.log")

    def write(self, text, mode="a"):
        with open(self.p, mode) as fh:
            fh.write(text)

    def test_redacted_flagged_whole_lines(self):
        self.write("old\n", "w")
        at = S.log_stream_at(self.p)
        self.write(f"===== 2026-12-17 10:00:00 audit\nfetch failed: {KEY}\nfine\nhalf")
        lines, at2, skipped = S.log_stream_read(self.p, at)
        self.assertFalse(skipped)
        self.assertEqual([x[0] for x in lines], ["===== 2026-12-17 10:00:00 audit", "fetch failed: apikey=[redacted]", "fine"])
        self.assertEqual([x[1] for x in lines], [2, 1, 0])
        self.assertNotIn("a" * 32, json.dumps(lines))
        self.assertEqual(S.log_stream_read(self.p, at2)[0], [])               # "half" waits for its end
        self.write(" done\n")
        self.assertEqual(S.log_stream_read(self.p, at2)[0], [["half done", 0]])

    def test_the_same_redaction_as_the_log_page(self):
        line = f"x {KEY} Authorization: Bearer abcdefabcdefabcdefabcdef"
        self.write("", "w")
        at = S.log_stream_at(self.p)
        self.write(line + "\n")
        self.assertEqual(S.log_stream_read(self.p, at)[0][0][0], S.tail(self.p, 1)[0])

    def test_rotated_log_starts_over(self):
        self.write("a\nb\n", "w")
        at = S.log_stream_at(self.p)
        os.rename(self.p, self.p + ".1")
        self.write("new\n", "w")
        lines, _, _ = S.log_stream_read(self.p, at)
        self.assertEqual(lines, [["new", 0]])
        ino = os.stat(self.p).st_ino
        self.assertEqual(S.log_stream_read(self.p, f"{ino}.999999")[0], [["new", 0]])   # shorter: from its start

    def test_far_behind_skips_ahead(self):
        self.write("", "w")
        at = S.log_stream_at(self.p)
        self.write("".join(f"line {i:06d}\n" for i in range(20000)))
        lines, at2, skipped = S.log_stream_read(self.p, at)
        self.assertTrue(skipped)
        self.assertLessEqual(len(lines), S.SSE_LINES_MAX)
        self.assertEqual(lines[-1][0], "line 019999")
        self.assertEqual(at2, S.log_stream_at(self.p))

    def test_bad_or_missing(self):
        self.assertEqual(S.log_stream_read(os.path.join(self.d, "none.log"), "1.2"), ([], "0.0", False))
        self.write("x\n", "w")
        self.assertEqual(S.log_stream_read(self.p, "junk")[0], [["x", 0]])      # not a position: from the start
        for bad in ("", "1", "1.2.3", "a.b", "-1.0", "1.0\n"):
            self.assertIsNone(S.SSE_AT_RX.match(bad), bad)


SHIPPED = S.SSE_LIFETIME, S.SSE_HEARTBEAT


class Stream(OX.Base):
    auth = {}
    life = 0.3                   # seconds a stream stays open: what a test reads is there at its first look

    def setUp(self):
        super().setUp()
        for k, v in (("SSE_LIFETIME", self.life), ("SSE_POLL", 0.05), ("SSE_HEARTBEAT", 0.3)):
            p = mock.patch.object(S, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(S._SSE_OPEN.clear)
        self.addCleanup(S._SSE_PEER.clear)

    def lives(self, secs):
        p = mock.patch.object(S, "SSE_LIFETIME", secs)
        p.start()
        self.addCleanup(p.stop)

    def log_path(self):
        return os.path.join(self.svc.state_dir, "logs", "audit.log")

    def login(self):
        """a login: without one, a request through a proxy is refused before the stream's caps (1.1.5)"""
        self.svc.token = "tok-0123456789"
        self.auth = {"Authorization": "Bearer tok-0123456789"}

    def stream(self, q="?job=audit", headers=None, during=None):
        """the whole response (the server ends it after SSE_LIFETIME); during(): run once it is open"""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", S.LOG_STREAM_PATH + q, headers=dict(self.auth, **(headers or {})))
        r = c.getresponse()
        if during and r.status == 200:
            time.sleep(0.15)
            during()
        t0 = time.monotonic()
        body = r.read().decode()
        took = time.monotonic() - t0
        c.close()
        return r.status, body, dict(r.getheaders()), took

    def test_new_lines_redacted_heartbeat_and_lifetime(self):
        self.lives(1.2)                                              # long enough for new lines and a heartbeat
        self.go()
        with open(self.log_path(), "w") as fh:
            fh.write("before\n")

        def more():
            with open(self.log_path(), "a") as fh:
                fh.write(f"failed with {KEY}\nnext line\n")
        code, body, h, took = self.stream(during=more)
        self.assertEqual(code, 200)
        self.assertEqual(h["Content-Type"], "text/event-stream; charset=utf-8")
        self.assertEqual(h["Cache-Control"], "no-store")
        self.assertEqual(h["X-Accel-Buffering"], "no")
        self.assertEqual(h["Content-Security-Policy"], S.CSP)
        self.assertNotIn("Content-Encoding", h)
        self.assertTrue(body.startswith(f"retry: {S.SSE_RETRY_MS}\n\n"))
        self.assertIn(": still here\n\n", body)                      # the heartbeat
        self.assertNotIn("a" * 32, body)
        self.assertNotIn("before", body)                             # from where the page's lines end
        ev = re.search(r"id: (\d+\.\d+)\nevent: lines\ndata: (.*)\n\n", body)
        data = json.loads(ev.group(2))
        self.assertEqual(data["lines"], [["failed with apikey=[redacted]", 1], ["next line", 0]])
        self.assertEqual(ev.group(1), S.log_stream_at(self.log_path()))
        self.assertLess(took, 5)                                     # ended by its lifetime
        self.assertEqual(S._SSE_OPEN, {})                            # its place given back

    def test_resumes_from_last_event_id(self):
        self.go()
        with open(self.log_path(), "w") as fh:
            fh.write("one\n")
        at = S.log_stream_at(self.log_path())
        with open(self.log_path(), "a") as fh:
            fh.write("two\n")
        body = self.stream(headers={"Last-Event-ID": at})[1]
        self.assertIn('["two",0]', body)
        self.assertNotIn('["one",0]', body)
        body = self.stream(q=f"?job=audit&at={at}")[1]
        self.assertIn('["two",0]', body)

    def test_caps(self):
        self.go()
        S._SSE_OPEN["127.0.0.1"] = S.SSE_PER_ADDRESS
        code, body, h, _ = self.stream()
        self.assertEqual(code, 503)
        self.assertIn("reload the page", body)
        self.assertEqual(h["Retry-After"], "30")
        S._SSE_OPEN.clear()
        S._SSE_OPEN.update({f"10.0.0.{i}": 1 for i in range(S.SSE_MAX)})       # every place taken, elsewhere
        self.assertEqual(self.stream()[0], 503)
        S._SSE_OPEN.clear()
        self.assertEqual(self.stream()[0], 200)

    def test_per_address_cap_counts_the_browser_behind_a_trusted_proxy(self):
        self.go(trusted_proxy=S.trusted_proxy_config({"cidrs": ["127.0.0.1/32"], "header": None}))
        self.login()
        S._SSE_OPEN["127.0.0.1"] = S.SSE_PER_ADDRESS               # the proxy's own address: not who is counted
        self.assertEqual(self.stream(headers={"X-Forwarded-For": "192.168.1.20"})[0], 200)
        S._SSE_OPEN["192.168.1.20"] = S.SSE_PER_ADDRESS            # that browser's places taken
        self.assertEqual(self.stream(headers={"X-Forwarded-For": "192.168.1.20"})[0], 503)
        self.assertEqual(self.stream(headers={"X-Forwarded-For": "192.168.1.21"})[0], 200)

    def test_a_forwarded_for_from_an_unlisted_peer_is_ignored(self):
        self.go()
        self.login()
        S._SSE_OPEN["127.0.0.1"] = S.SSE_PER_ADDRESS
        self.assertEqual(self.stream(headers={"X-Forwarded-For": "192.168.1.20"})[0], 503)

    def test_caps_stay_inside_the_page_servers(self):
        self.assertLessEqual(S.SSE_PER_ADDRESS * 4, S.PER_ADDRESS)          # most of one address's slots stay for pages
        self.assertLessEqual(S.SSE_MAX * 4, S.MAX_CONNECTIONS)
        life, beat = SHIPPED                                         # not this class's short ones
        self.assertLessEqual(life, 60)
        self.assertLess(beat, life)
        self.assertTrue(S.sse_enter("x"))
        self.assertTrue(S.sse_enter("x"))
        self.assertFalse(S.sse_enter("x"))
        S.sse_leave("x")
        S.sse_leave("x")
        self.assertEqual(S._SSE_OPEN, {})

    def test_an_admitted_stream_leaves_the_page_servers_caps(self):
        # code review round 2, item 2: a stream counts in its own pool, so behind one proxy (one TCP peer) open
        # streams never take the per-address places pages, pulse polls and in-place POSTs need
        self.go()
        self.lives(1.2)                                              # open while the counts are read
        seen = {}

        def during():
            with self.srv.addr_lock:
                seen["per_addr"] = dict(self.srv.per_addr)
                seen["detached"] = len(self.srv.detached)
                seen["slots"] = self.srv.slots._value
            seen["page"] = self.req("GET", "/healthz", {})[0]
        code = self.stream(during=during)[0]
        self.assertEqual(code, 200)
        self.assertEqual(seen["detached"], 1)
        self.assertEqual(seen["per_addr"], {})                       # the stream holds no per-address place
        self.assertEqual(seen["slots"], S.MAX_CONNECTIONS)           # nor a slot
        self.assertEqual(seen["page"], 200)
        with self.srv.addr_lock:
            self.assertEqual(self.srv.per_addr, {})
            self.assertEqual(self.srv.detached, set())                # forgotten when it ended
        time.sleep(0.2)                                              # the last request's thread gives its slot back
        self.assertEqual(self.srv.slots._value, S.MAX_CONNECTIONS)   # never released twice (BoundedSemaphore)
        self.assertEqual(S._SSE_OPEN, {})
        self.assertEqual(S._SSE_PEER, {})

    def test_one_proxy_can_take_only_sse_per_peer_streams(self):
        self.go(trusted_proxy=S.trusted_proxy_config({"cidrs": ["127.0.0.1/32"], "header": None}))
        self.login()
        S._SSE_PEER["127.0.0.1"] = S.SSE_PER_PEER                  # four browsers behind the proxy already stream
        self.assertEqual(self.stream(headers={"X-Forwarded-For": "192.168.1.30"})[0], 503)
        S._SSE_PEER["127.0.0.1"] = S.SSE_PER_PEER - 1
        self.assertEqual(self.stream(headers={"X-Forwarded-For": "192.168.1.30"})[0], 200)

    def test_sse_pool_counts(self):
        self.assertLess(S.SSE_PER_ADDRESS, S.SSE_PER_PEER)
        self.assertLess(S.SSE_PER_PEER, S.SSE_MAX)
        for i in range(S.SSE_PER_PEER):                              # four browsers through one proxy
            self.assertTrue(S.sse_enter(f"b{i}", "proxy"))
        self.assertFalse(S.sse_enter("b9", "proxy"))                 # the proxy's cap
        self.assertTrue(S.sse_enter("b9", "other"))
        for i in range(S.SSE_PER_PEER):
            S.sse_leave(f"b{i}", "proxy")
        S.sse_leave("b9", "other")
        self.assertEqual((S._SSE_OPEN, S._SSE_PEER), ({}, {}))
        for i in range(S.SSE_MAX):                                   # SSE_MAX still bounds them all
            self.assertTrue(S.sse_enter(f"c{i}", f"p{i}"))
        self.assertFalse(S.sse_enter("c99", "p99"))

    def test_a_reserve_connection_is_never_detached(self):
        req = object()
        srv = types.SimpleNamespace(reserved={id(req)}, detached=set(), per_addr={"a": 1},
                                    addr_lock=threading.Lock(), slots=mock.Mock())
        self.assertFalse(S.PageServer.sse_detach(srv, req, "a"))
        srv.slots.release.assert_not_called()
        self.assertEqual(srv.per_addr, {"a": 1})

    def test_only_a_known_log(self):
        self.go()
        for q in ("", "?job=", "?job=../secrets", "?job=nope", "?job=AUDIT", "?job=audit%0A"):
            self.assertEqual(self.stream(q=q)[0], 404, q)
        self.assertEqual(S._SSE_OPEN, {})

    def test_the_login_is_checked(self):
        self.go()
        ck = self.set_password()
        self.assertEqual(self.stream()[0], 401)
        self.assertEqual(self.stream(headers=ck)[0], 200)


if __name__ == "__main__":
    unittest.main()
