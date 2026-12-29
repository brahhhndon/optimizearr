"""cfcache.py, the optional Cloudflare cookie cache, against a fake solver and a fake Cloudflare-protected site.
Offline: everything listens on 127.0.0.1. Run: python3 -m unittest discover -s tests -v"""
import contextlib
import email.message, gzip, http.server, io, json, os, shutil, socket, struct, sys, tempfile, threading, time, unittest
import urllib.error, urllib.request, zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import cfcache as CF  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402


class Fake:
    """a solver (/v1) and a site that wants cf_clearance=good, on two ports"""

    def __init__(self):
        self.calls, self.mode, self.delay = 0, "ok", 0.0
        fake = self

        class Solver(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                fake.calls += 1
                fake.last = body
                time.sleep(fake.delay)
                if fake.mode == "fail":
                    out, code = {"status": "error", "message": "challenge not solved"}, 500
                else:
                    val = "bad" if fake.mode == "bad" else "good"
                    out, code = {"status": "ok", "message": "", "solution": {
                        "url": body.get("url"), "status": 200, "userAgent": "UA/1", "response": "page",
                        "cookies": [{"name": "cf_clearance", "value": val, "domain": "127.0.0.1"},
                                    {"name": "ad", "value": "x", "domain": "ads.example"}]}}, 200
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        class Site(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                ok = "cf_clearance=good" in (self.headers.get("Cookie") or "")
                data = b"<html>results</html>" if ok else b"<html><title>Just a moment...</title></html>"
                self.send_response(200 if ok else 403)
                self.send_header("Server", "cloudflare")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.solver = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Solver)
        self.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        for s in (self.solver, self.site):
            _testenv.serve(s)
        self.solver_url = f"http://127.0.0.1:{self.solver.server_address[1]}"
        self.page = f"http://127.0.0.1:{self.site.server_address[1]}/cat/1"

    def close(self):
        for s in (self.solver, self.site):
            s.shutdown()
            s.server_close()


class CacheBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.fake = Fake()

    def tearDown(self):
        self.fake.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def svc(self, **kw):
        # the fake site is on 127.0.0.1, which the cache refuses unless allow_private_targets is on
        cfg = CF.Config.from_dict(dict({"solver_url": self.fake.solver_url, "port": 0, "allow_private_targets": True},
                                       **kw), self.tmp)
        return CF.Service(cfg)

    def ask(self, svc, cmd="request.get"):
        return svc.handle_v1({"cmd": cmd, "url": self.fake.page, "maxTimeout": 20000})


class CallersThatMisbehave(CacheBase):
    """1.2.4 (S8-2, S8-4): anyone who reaches a port can hang up halfway or send rubbish; the container log stays short"""

    def serve(self):
        cfg = CF.Config.from_dict({"solver_url": self.fake.solver_url, "port": 0}, self.tmp)
        srv = CF.serve(cfg, "127.0.0.1")
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def test_nested_json_is_a_400_and_no_traceback(self):
        srv, err = self.serve(), io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/v1", data=b"[" * 200000,
                                         headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as c:
                urllib.request.urlopen(req, timeout=20)
        self.assertEqual(c.exception.code, 400)
        c.exception.close()
        self.assertNotIn("Traceback", err.getvalue())

    def test_the_python_version_is_not_named(self):
        srv = self.serve()
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/health", timeout=20) as r:
            self.assertEqual(r.headers["Server"].strip(), f"cf-cache/{CF.VERSION}")

    def ended(self, srv, exc):
        """what the server writes when a request ends in exc -> (stderr, the log's lines)"""
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err), mock.patch.object(CF.log, "warning") as w:
            try:
                raise exc
            except Exception:                    # noqa: BLE001
                srv.handle_error(None, ("127.0.0.1", 1))
        return err.getvalue(), [c.args[0] % c.args[1:] for c in w.call_args_list]

    def test_a_caller_that_left_is_not_logged_and_the_rest_is_one_line(self):
        page = S.PageServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        self.addCleanup(page.server_close)
        cache = self.serve()
        for e in (BrokenPipeError("x"), ConnectionResetError("x"), TimeoutError("x")):
            with self.subTest(e=type(e).__name__):
                self.assertEqual(self.ended(cache, e), ("", []))
                self.assertEqual(self.ended(page, e), ("", []))
        self.assertEqual(self.ended(cache, RuntimeError("a-made-up-secret")), ("", [mock.ANY]))
        self.assertRegex(self.ended(cache, RuntimeError("a-made-up-secret"))[1][0],
                         r"\Aa request failed: RuntimeError at test_cfcache\.py:\d+\Z")
        said, _ = self.ended(page, RuntimeError("a-made-up-secret"))
        self.assertRegex(said, r"\Aa request failed: RuntimeError at test_cfcache\.py:\d+\n\Z")

    def test_a_failure_inside_a_request_names_no_text_in_the_log_or_the_answer(self):
        """review of 1.2.4: do_POST wrote the traceback and sent the error's text back"""
        srv, key = self.serve(), "a-made-up-secret"
        for how, body in (("made up", {"cmd": "request.get", "url": "http://10.0.0.5/"}),
                          ("a broken address", {"cmd": "request.get", "url": f"http://[{key}"})):
            boom = mock.patch.object(CF.Service, "handle_v1", side_effect=RuntimeError(key)) if how == "made up" \
                else contextlib.nullcontext()
            with self.subTest(how=how), boom, self.assertLogs(CF.log, "DEBUG") as got:
                req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/v1", data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"})
                with self.assertRaises(urllib.error.HTTPError) as c:
                    urllib.request.urlopen(req, timeout=20)
                with c.exception as e:
                    self.assertEqual((e.code, json.loads(e.read())["message"]), (500, "cf-cache: the cache failed"))
                warn = [r for r in got.records if r.levelname == "WARNING"]
                self.assertEqual(len(warn), 1)
                self.assertRegex(warn[0].getMessage(), r"\Aa request failed: \w+ at \w+\.py:\d+\Z")
                self.assertFalse([r for r in got.records if r.exc_info or key in r.getMessage()])

    def test_a_sites_key_never_reaches_the_log(self):
        key, svc = "a-made-up-secret", CF.Service(CF.Config.from_dict(
            {"solver_url": self.fake.solver_url, "port": 0, "allow_private_targets": True}, self.tmp))
        entry = CF.CacheEntry(cookies=[], user_agent="x", created=CF.now(), expires=CF.now() + 999)
        svc.state.put_entry("127.0.0.1", entry)
        with self.assertLogs(CF.log, "DEBUG") as got:
            self.assertIsNone(svc._try_cache("127.0.0.1", f"http://127.0.0.1:9/a b?apikey={key}", "request.get", CF.now()))
        self.assertIn("cache check failed (", "".join(got.output))
        self.assertNotIn(key, "".join(got.output))
        for text in (f"net::ERR_FAILED at http://x.example/?apikey={key}", f"can't contain control characters. '/a b?apikey={key}'",
                     f"first line\n{key}"):
            with mock.patch.object(CF, "call_solver", return_value=(500, {"status": "error", "message": text})), \
                    self.assertLogs(CF.log, "DEBUG") as got:
                svc._solve("x.example", {}, CF.now(), CF.now() + 60)
            self.assertIn("solve failed", "".join(got.output))
            self.assertNotIn(key, "".join(got.output))

    def test_a_hung_up_visitor_leaves_nothing_on_the_page_servers_stderr(self):
        class H(S.Handler):
            service = mock.MagicMock()
        done, real = [], S.PageServer.process_request_thread

        def seen(srv, *a):
            real(srv, *a)
            done.append(1)
        page = S.PageServer(("127.0.0.1", 0), H)
        _testenv.serve(page)
        self.addCleanup(page.server_close)
        self.addCleanup(page.shutdown)
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err), mock.patch.object(S.PageServer, "process_request_thread", seen):
            for _ in range(5):
                c = socket.create_connection(page.server_address, timeout=10)
                c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                c.sendall(b"GET / HT")
                c.close()
            end = time.time() + 20
            while len(done) < 5 and time.time() < end:
                time.sleep(0.02)
        self.assertEqual((len(done), err.getvalue()), (5, ""))


class ThePageItself(unittest.TestCase):
    """the same for the page's own answers"""

    def serve(self):
        class H(S.Handler):
            service = mock.MagicMock()
        srv = S.PageServer(("127.0.0.1", 0), H)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def said(self, sent):
        with socket.create_connection(self.serve().server_address, timeout=20) as c:
            c.sendall(sent)
            c.shutdown(socket.SHUT_WR)
            out = b""
            while True:
                x = c.recv(65536)
                if not x:
                    return out
                out += x

    def test_a_request_line_cut_off_gets_no_answer_and_a_bad_one_does(self):
        self.assertEqual(self.said(b"GET / HT"), b"")
        got = self.said(b"rubbish\r\n\r\n")
        self.assertIn(b"400 ", got)
        self.assertNotIn(b"Python", got)
        self.assertIn(b"Server: optimizearr", got)


class Cache(CacheBase):
    def test_second_request_is_served_from_cache(self):
        svc = self.svc()
        code, r = self.ask(svc)
        self.assertEqual((code, self.fake.calls), (200, 1))
        self.assertEqual([c["name"] for c in r["solution"]["cookies"]], ["cf_clearance"])   # third-party dropped
        code, r = self.ask(svc)
        self.assertEqual((code, self.fake.calls), (200, 1))
        self.assertIn("cf-cache", r["message"])
        self.assertIn("results", r["solution"]["response"])
        st = svc.state.snapshot()
        self.assertEqual(st["counters"]["cache_hits"], 1)
        self.assertEqual(st["cache_hit_rate"], 0.5)
        self.assertEqual(st["solver_url"], self.fake.solver_url)

    def test_backoff_after_repeated_failures(self):
        self.fake.mode = "fail"
        svc = self.svc(failure_threshold=2, backoff_minutes=10)
        self.assertEqual(self.ask(svc)[0], 500)
        self.assertEqual(self.ask(svc)[0], 500)
        code, r = self.ask(svc)
        self.assertEqual((code, self.fake.calls), (503, 2))                  # cooling down: no third solve
        self.assertIn("cooling down", r["message"])
        host = svc.state.snapshot()["hosts"]["127.0.0.1"]
        self.assertGreater(host["cooldown_minutes_left"], 9)

    def test_rejected_fresh_cookies_turn_caching_off_for_the_site(self):
        self.fake.mode = "bad"
        svc = self.svc(fresh_reject_threshold=2, bypass_hours=6)
        for _ in range(3):
            self.ask(svc)
        self.assertTrue(svc.state.bypassed("127.0.0.1"))
        n = self.fake.calls
        self.ask(svc)
        self.assertEqual(self.fake.calls, n + 1)                             # straight to the solver

    def test_concurrent_requests_share_one_solve(self):
        self.fake.delay = 0.5
        svc = self.svc()
        out = []
        ts = [threading.Thread(target=lambda: out.append(self.ask(svc)[0])) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(out, [200] * 4)
        self.assertEqual(self.fake.calls, 1)
        self.assertGreaterEqual(svc.state.snapshot()["counters"]["coalesced"], 1)

    def test_other_commands_pass_through(self):
        svc = self.svc()
        code, _ = svc.handle_v1({"cmd": "sessions.list"})
        self.assertEqual((code, self.fake.calls, self.fake.last["cmd"]), (200, 1, "sessions.list"))

    def test_solver_down_is_502_and_counted(self):
        svc = self.svc()
        svc.cfg.solver_url = "http://127.0.0.1:9"
        code, r = self.ask(svc)
        self.assertEqual(code, 502)
        self.assertEqual(svc.state.snapshot()["counters"]["solver_unreachable"], 1)

    def test_cache_survives_a_restart(self):
        self.ask(self.svc())
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "cfcache.json")))
        again = self.svc()
        self.ask(again)
        self.assertEqual(self.fake.calls, 1)

    def test_config_from_dict(self):
        c = CF.Config.from_dict({"solver_url": "http://x:8191/", "max_concurrent_solves": 0, "validate_cached": False,
                                 "cache_ttl_minutes": 30}, "/d")
        self.assertEqual((c.solver_url, c.max_concurrent_solves, c.validate_cached, c.cache_ttl_minutes, c.data_dir),
                         ("http://x:8191", 1, False, 30, "/d"))


class InService(CacheBase):
    def test_http_endpoints_and_service_start(self):
        self.assertIsNone(S.start_cfcache({}, self.tmp))
        os.makedirs(os.path.join(self.tmp, "logs"), exist_ok=True)
        srv = S.start_cfcache({"cloudflare": {"proxy": True, "solver_url": self.fake.solver_url, "port": 0,
                                              "allow_private_targets": True}}, self.tmp, "127.0.0.1")
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with urllib.request.urlopen(base + "/health", timeout=5) as r:
                self.assertEqual(json.loads(r.read())["status"], "ok")
            req = urllib.request.Request(base + "/v1", method="POST", headers={"Content-Type": "application/json"},
                                         data=json.dumps({"cmd": "request.get", "url": self.fake.page}).encode())
            for _ in range(2):
                with urllib.request.urlopen(req, timeout=30) as r:
                    self.assertEqual(json.loads(r.read())["status"], "ok")
            with urllib.request.urlopen(base + "/stats", timeout=5) as r:
                self.assertEqual(json.loads(r.read())["counters"]["cache_hits"], 1)
            self.assertEqual(self.fake.calls, 1)
        finally:
            srv.shutdown()
            srv.server_close()
        with open(os.path.join(self.tmp, "logs", "cfcache.log")) as fh:
            self.assertIn("cache hit", fh.read())

    def test_a_second_start_logs_into_its_own_state_dir(self):
        import logging
        lg = logging.getLogger("cfcache")

        def drop():
            for h in list(lg.handlers):
                lg.removeHandler(h)
                h.close()
        self.addCleanup(drop)
        for _ in range(2):              # the same process, two state dirs (a run of the suite twice did this)
            tmp = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, tmp, True)
            os.makedirs(os.path.join(tmp, "logs"))
            srv = S.start_cfcache({"cloudflare": {"proxy": True, "solver_url": self.fake.solver_url, "port": 0,
                                                  "allow_private_targets": True}}, tmp, "127.0.0.1")
            srv.shutdown()
            srv.server_close()
            for h in lg.handlers:
                h.flush()
            self.assertTrue(os.path.exists(os.path.join(tmp, "logs", "cfcache.log")))


class Config(C.ServiceBase):
    def test_proxy_reads_its_own_stats_and_needs_a_solver(self):
        import arrtool as A
        m = type("M", (), {"c": {"cloudflare": {"proxy": True, "solver_url": "http://byparr:8191", "port": 8199}}})()
        self.assertEqual(A.cloudflare_conf(m)["url"], "http://127.0.0.1:8199")
        m.c = {"cloudflare": {"url": "http://byparr-cache:8191"}}
        self.assertEqual(A.cloudflare_conf(m)["url"], "http://byparr-cache:8191")
        m.c = {"cloudflare": {}}
        self.assertIsNone(A.cloudflare_conf(m))
        for bad in ({"proxy": True}, {"proxy": True, "solver_url": "byparr"}, {"port": "x", "proxy": False},
                    {"cache": 1}, {"allow_private_targets": "yes"}, {"allowed_hosts": "a.lan"},
                    {"allowed_hosts": ["a b"]}, {"allowed_hosts": [1]}):
            self.cfg["cloudflare"] = bad
            C.I.wjson(self.cpath, self.cfg)
            with self.assertRaises(A.Abort, msg=bad):
                A.Model(config_path=self.cpath, need_overlay=False)
        self.cfg["cloudflare"] = {"proxy": True, "solver_url": "http://byparr:8191", "cache_ttl_minutes": 60,
                                  "allow_private_targets": True, "allowed_hosts": ["cache.example.com"]}
        C.I.wjson(self.cpath, self.cfg)
        A.Model(config_path=self.cpath, need_overlay=False)


def _cf_page():
    return CF.FetchResult(403, "x", {"Server": "cloudflare"}, "<html><title>Just a moment...</title></html>")


class AuditFixes(CacheBase):
    """external audit: each test fails on the code before the fix"""

    def served(self, **kw):
        cfg = CF.Config.from_dict(dict({"solver_url": self.fake.solver_url, "port": 0, "allow_private_targets": True},
                                       **kw), self.tmp)
        srv = CF.serve(cfg, "127.0.0.1")
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.cache_srv = srv
        return srv.server_address[1]

    def raw(self, port, data):
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            s.sendall(data)
            return s.recv(4096)
        finally:
            s.close()

    def entry(self, **kw):
        return CF.CacheEntry(**dict({"cookies": [{"name": "cf_clearance", "value": "good"}], "user_agent": "UA/1",
                                     "created": CF.now(), "expires": CF.now() + 600}, **kw))

    # Part 1.1 #6 and #11 ------------------------------------------------------
    def test_redirect_drops_cookie_on_https_to_http_downgrade(self):
        h = CF._CookieSafeRedirect("a.example", True)
        req = urllib.request.Request("https://a.example/x", headers={"Cookie": "cf_clearance=1"})
        self.assertFalse(h.redirect_request(req, None, 302, "Found", {}, "http://a.example/y").has_header("Cookie"))
        self.assertTrue(h.redirect_request(req, None, 302, "Found", {}, "https://a.example/y").has_header("Cookie"))
        self.assertFalse(h.redirect_request(req, None, 302, "Found", {}, "https://b.example/y").has_header("Cookie"))

    def test_redirect_refuses_private_and_non_http_targets(self):
        h = CF._CookieSafeRedirect("a.example")
        req = urllib.request.Request("https://a.example/x")
        for bad in ("http://127.0.0.1/admin", "http://169.254.169.254/latest/meta-data/", "ftp://93.184.216.34/f",
                    "file:///etc/passwd"):
            with self.assertRaises(CF.BlockedTarget, msg=bad):
                h.redirect_request(req, None, 302, "Found", {}, bad)

    def test_private_targets_are_refused_by_default(self):
        self.assertFalse(CF.Config().allow_private_targets)
        for bad in ("http://127.0.0.1/", "http://localhost:8989/", "http://169.254.169.254/", "http://10.0.0.5/",
                    "http://192.168.1.1/", "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0/",
                    "ftp://93.184.216.34/", "http:///x"):
            with self.assertRaises(CF.BlockedTarget, msg=bad):
                CF.check_target(bad, False)
        CF.check_target("https://93.184.216.34/cat/1", False)   # public: fine
        CF.check_target("http://127.0.0.1:1/", True)            # the switch
        svc = self.svc(allow_private_targets=False)
        code, r = self.ask(svc)
        self.assertEqual((code, self.fake.calls), (400, 0))
        self.assertIn("private", r["message"])
        self.assertEqual(svc.handle_v1({"cmd": "sessions.list"})[0], 200)   # the solver itself is still reachable

    def test_dns_rebinding_is_refused_at_connect(self):
        """the name answers public to check_target, then 127.0.0.1 when urllib connects: refused, no page"""
        port = self.fake.site.server_address[1]
        real, n = socket.getaddrinfo, {"c": 0}

        def flip(host, *a, **k):
            if host == "rebind.example":
                n["c"] += 1
                ip = "93.184.216.34" if n["c"] == 1 else "127.0.0.1"
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
            return real(host, *a, **k)
        url = f"http://rebind.example:{port}/cat/1"
        with mock.patch.object(socket, "getaddrinfo", flip):
            CF.check_target(url, False)                         # the first answer passes the check
            with self.assertRaises(CF.BlockedTarget):
                CF.fetch_with_session(url, self.entry(), 5, False)
            svc = self.svc(allow_private_targets=False)
            svc.state.put_entry("rebind.example", self.entry())
            n["c"] = 0                                          # /v1's own check sees the public answer again
            with mock.patch.object(CF, "call_solver", return_value=(500, {"status": "error", "message": "x"})):
                code, r = svc.handle_v1({"cmd": "request.get", "url": url, "maxTimeout": 20000})
            self.assertNotIn("results", json.dumps(r))
            self.assertNotEqual(code, 200)
        # allow_private_targets still reaches it
        self.assertEqual(CF.fetch_with_session(self.fake.page, self.entry(), 5, True).status, 200)

    def test_secure_cookies_stay_off_plain_http(self):
        e = self.entry(cookies=[{"name": "cf_clearance", "value": "s", "secure": True}, {"name": "a", "value": "1"}])
        self.assertEqual(CF.session_cookie_header("http://x.example/", e), "a=1")
        self.assertEqual(CF.session_cookie_header("HTTPS://x.example/", e), "cf_clearance=s; a=1")

    def test_uppercase_cmd_and_scheme_go_through_the_cache(self):
        svc = self.svc()
        url = self.fake.page.replace("http://", "HTTP://")
        for _ in range(2):
            code, r = svc.handle_v1({"cmd": "REQUEST.GET", "url": url, "maxTimeout": 20000})
            self.assertEqual(code, 200)
        self.assertEqual((self.fake.calls, self.fake.last["cmd"]), (1, "request.get"))
        self.assertIn("cf-cache", r["message"])

    def test_empty_host_is_refused(self):
        code, _ = self.svc().handle_v1({"cmd": "request.get", "url": "http://"})
        self.assertEqual((code, self.fake.calls), (400, 0))

    def test_timeout_seconds_is_finite_and_clamped(self):
        for v in (float("nan"), float("inf"), float("-inf"), True, "60000", -5, 0):
            self.assertEqual(CF.timeout_seconds({"maxTimeout": v}, 60), 60, v)
        self.assertEqual(CF.timeout_seconds({"maxTimeout": 1e15}, 60), CF.MAX_TIMEOUT_SECONDS)
        self.assertEqual(CF.timeout_seconds({"maxTimeout": 86400000}, 60), CF.MAX_TIMEOUT_SECONDS)
        self.assertEqual(CF.timeout_seconds({"maxTimeout": 60000}, 1), 60)
        self.assertEqual(CF.timeout_seconds({"maxTimeout": 30}, 1), 30)

    def test_v1_body_length_is_checked(self):
        port = self.served()
        head = b"POST /v1 HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: "
        for length, code in ((b"-1", b" 400 "), (b"abc", b" 400 "), (b"999999999", b" 413 ")):
            self.assertIn(code, self.raw(port, head + length + b"\r\n\r\n").split(b"\r\n")[0])

    def test_connections_are_capped_and_a_solve_is_not(self):
        """S8-1: idle connections on this port used every open file and thread the page needs"""
        with mock.patch.object(CF, "PER_ADDRESS", 3), mock.patch.object(CF, "HEADER_DEADLINE", 30):
            port = self.served()

            def comes(n):
                end = time.time() + 5
                while sum(self.cache_srv.open_by.values()) != n and time.time() < end:
                    time.sleep(0.02)
                self.assertEqual(sum(self.cache_srv.open_by.values()), n)
            idle = [socket.create_connection(("127.0.0.1", port), timeout=5) for _ in range(3)]
            try:
                comes(3)
                self.assertIn(b" 503 ", self.raw(port, b""))
            finally:
                for s in idle:
                    s.close()
            comes(0)                                     # each place comes back
            self.assertIn(b" 200 ", self.raw(port, b"GET /health HTTP/1.0\r\n\r\n"))
        self.assertGreaterEqual(CF.PER_ADDRESS, 100)                  # Prowlarr: one address, every indexer at once
        self.assertLess(CF.MAX_CONNECTIONS, 512)
        body = CF._BUSY_REPLY.partition(b"\r\n\r\n")[2]
        self.assertIn(b"Content-Length: %d\r\n" % len(body), CF._BUSY_REPLY)

    def test_a_dripped_request_is_cut_off_and_a_long_solve_is_not(self):
        def drip(port, head, part):
            t0 = time.time()
            with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
                s.sendall(head)
                try:
                    while time.time() - t0 < 4:
                        s.sendall(part)
                        time.sleep(0.05)
                except OSError:
                    pass
            return time.time() - t0
        with mock.patch.object(CF, "HEADER_DEADLINE", 0.4), mock.patch.object(CF, "BODY_DEADLINE", 0.4):
            port = self.served()
            self.assertLess(drip(port, b"GET /health HTTP/1.0\r\n", b"X: y\r\n"), 2)
            self.assertLess(drip(port, b"POST /v1 HTTP/1.0\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                                       b"Content-Length: 9000\r\n\r\n", b" "), 2)
            with mock.patch.object(CF.Service, "handle_v1", lambda s, b: (time.sleep(1), (200, {"status": "ok"}))[1]):
                got = self.raw(port, b"POST /v1 HTTP/1.0\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                                     b"Content-Length: 2\r\n\r\n{}")
            self.assertIn(b" 200 ", got.split(b"\r\n")[0])

    def test_idle_client_is_disconnected(self):
        old = CF.CLIENT_TIMEOUT
        CF.CLIENT_TIMEOUT = 0.5
        try:
            port = self.served()
        finally:
            CF.CLIENT_TIMEOUT = old
        t0 = time.time()
        self.assertEqual(self.raw(port, b"POST /v1 HTTP/1.0\r\n"), b"")   # server hung up, didn't wait forever
        self.assertLess(time.time() - t0, 4)

    def test_reads_and_decompression_are_capped(self):
        with self.assertRaises(CF.ResponseTooLarge):
            CF.read_capped(io.BytesIO(b"x" * 101), 100)
        self.assertEqual(CF.read_capped(io.BytesIO(b"x" * 100), 100), b"x" * 100)
        bomb = gzip.compress(b"\0" * 100_000)
        with self.assertRaises(CF.ResponseTooLarge):
            CF.decode_body(bomb, "gzip", 50_000)
        self.assertEqual(CF.decode_body(gzip.compress(b"ab") + gzip.compress(b"cd"), "gzip"), "abcd")
        self.assertEqual(CF.decode_body(zlib.compress(b"page"), "deflate"), "page")
        self.assertEqual(CF.decode_body(b"not gzip", "gzip"), "not gzip")
        svc = self.svc()
        old = CF.MAX_RESPONSE_BYTES
        CF.MAX_RESPONSE_BYTES = 100      # the fake solver's answer is bigger than this
        try:
            code, r = self.ask(svc)
        finally:
            CF.MAX_RESPONSE_BYTES = old
        self.assertEqual(code, 502)
        self.assertIn("larger than", r["message"])

    # Part 1.2 cfcache.py ------------------------------------------------------
    def test_late_rejection_of_old_cookies_keeps_the_newer_entry(self):
        svc = self.svc()
        host = "127.0.0.1"
        svc.state.put_entry(host, self.entry())
        newer = self.entry()

        def replaced_meanwhile(*a, **k):   # another request solved and stored fresh cookies during our check
            svc.state.put_entry(host, newer)
            return _cf_page()
        with mock.patch.object(CF, "fetch_with_session", replaced_meanwhile):
            self.assertIsNone(svc._try_cache(host, self.fake.page, "request.get", CF.now()))
        self.assertIs(svc.state.cache.get(host), newer)
        self.assertEqual(svc.state.counters["fresh_rejects"], 0)

    def test_solve_stored_while_waiting_is_reused_and_checked_outside_the_lock(self):
        svc = self.svc()
        host = "127.0.0.1"
        real_try, real_fetch, calls, locked = svc._try_cache, CF.fetch_with_session, [], []

        def first_misses(*a):   # a solve lands between our cache check and taking the host lock
            calls.append(1)
            if len(calls) == 1:
                svc.state.put_entry(host, self.entry())
                return None
            return real_try(*a)

        def spy(*a, **k):
            locked.append(svc.state.host_lock(host).locked())
            return real_fetch(*a, **k)
        svc._try_cache = first_misses
        with mock.patch.object(CF, "fetch_with_session", spy):
            code, r = self.ask(svc)
        self.assertEqual((code, self.fake.calls), (200, 0))
        self.assertIn("cf-cache", r["message"])
        self.assertEqual(locked, [False])

    def test_spent_deadline_is_408_without_a_solve(self):
        svc = self.svc()

        def slow_check(*a):
            time.sleep(1.1)
            return None
        svc._try_cache = slow_check
        with self.assertLogs(CF.log, "WARNING") as logs:
            code, _ = svc.handle_v1({"cmd": "request.get", "url": self.fake.page, "maxTimeout": 1})
        self.assertEqual((code, self.fake.calls), (408, 0))
        self.assertEqual((svc.state.counters["wait_timeouts"], len(logs.output)), (1, 1))
        self.assertIn("127.0.0.1 timed out waiting", logs.output[0])

    def test_no_free_browser_in_time_is_logged_and_counted(self):
        svc = self.svc()
        while svc.state.solve_slots.acquire(blocking=False):
            pass
        with self.assertLogs(CF.log, "WARNING"):
            code, _ = svc.handle_v1({"cmd": "request.get", "url": self.fake.page, "maxTimeout": 1})
        self.assertEqual((code, self.fake.calls, svc.state.counters["wait_timeouts"]), (408, 0, 1))

    def test_post_check_keeps_the_port_and_returns_no_homepage(self):
        svc = self.svc()
        self.assertEqual(self.ask(svc, "request.post")[0], 200)
        code, r = self.ask(svc, "request.post")
        self.assertEqual((code, self.fake.calls), (200, 1))      # validated on http://127.0.0.1:<port>/
        self.assertIn("cf-cache", r["message"])
        self.assertEqual(r["solution"]["response"], "")

    def test_caller_proxy_session_or_cookies_skip_the_cache(self):
        svc = self.svc()
        for extra in ({"proxy": {"url": "http://proxy.example:3128"}}, {"session": "s1"},
                      {"cookies": [{"name": "login", "value": "x"}]}):
            n = self.fake.calls
            for _ in range(2):
                code, _ = svc.handle_v1(dict({"cmd": "request.get", "url": self.fake.page, "maxTimeout": 20000}, **extra))
                self.assertEqual(code, 200)
            self.assertEqual(self.fake.calls, n + 2, extra)
        self.assertNotIn("127.0.0.1", svc.state.cache)

    def test_http_errors_are_closed(self):
        fp = io.BytesIO(b'{"status": "error", "message": "x"}')
        err = urllib.error.HTTPError("http://s/v1", 500, "x", email.message.Message(), fp)
        with mock.patch.object(CF.urllib.request, "urlopen", side_effect=err):
            self.assertEqual(CF.call_solver(self.svc().cfg, {}, 5)[0], 500)
        self.assertTrue(fp.closed)
        fp2 = io.BytesIO(b"<html>gone</html>")
        err2 = urllib.error.HTTPError(self.fake.page, 404, "x", email.message.Message(), fp2)
        opener = mock.Mock()
        opener.open.side_effect = err2
        with mock.patch.object(CF.urllib.request, "build_opener", return_value=opener):
            self.assertEqual(CF.fetch_with_session(self.fake.page, self.entry(), 5, True).status, 404)
        self.assertTrue(fp2.closed)

    def test_non_dict_cookies_are_ignored(self):
        good = {"name": "cf_clearance", "value": "good", "domain": "127.0.0.1"}
        answer = (200, {"status": "ok", "solution": {"url": self.fake.page, "userAgent": "UA/1",
                                                      "cookies": ["junk", 7, good]}})
        svc = self.svc()
        with mock.patch.object(CF, "call_solver", return_value=answer):
            code, r = self.ask(svc)
        self.assertEqual((code, r["solution"]["cookies"]), (200, [good]))
        self.assertEqual(CF.filter_cookies(["junk"], ["a.example"]), [])

    def test_per_site_state_is_pruned(self):
        st = self.svc().state
        for i in range(CF.MAX_TRACKED_HOSTS + 50):
            st.host_lock(f"h{i}.example")
            st.host_done(f"h{i}.example")
        self.assertLessEqual(len(st.host_locks), CF.MAX_TRACKED_HOSTS + 1)
        st.record_failure("kept.example")      # a site still failing keeps its state
        for i in range(CF.MAX_TRACKED_HOSTS + 50):
            st.host_lock(f"g{i}.example")
            st.host_done(f"g{i}.example")
        self.assertIn("kept.example", st.health)

    def test_a_lock_someone_waits_on_is_never_pruned(self):
        st = self.svc().state
        held = st.host_lock("busy.example")    # taken by one request, not yet acquired
        for i in range(CF.MAX_TRACKED_HOSTS + 50):
            st.host_lock(f"h{i}.example")
            st.host_done(f"h{i}.example")
        self.assertIs(st.host_lock("busy.example"), held)     # a second request gets the same lock
        st.host_done("busy.example")
        st.host_done("busy.example")
        self.assertEqual(st.host_users, {})

    def test_cookies_and_health_stay_bounded(self):
        st = self.svc().state
        with mock.patch.object(st, "_save"):
            for i in range(CF.MAX_TRACKED_HOSTS + 40):
                st.put_entry(f"c{i}.example", CF.CacheEntry(cookies=[{"name": "x"}], user_agent="UA",
                                                            created=CF.now(), expires=CF.now() + 3600))
            for i in range(CF.MAX_TRACKED_HOSTS + 40):
                st.record_fresh_reject(f"f{i}.example")
        self.assertLessEqual(len(st.cache) + len(st.health), CF.MAX_TRACKED_HOSTS + 1)

    def test_the_solver_gets_the_url_that_was_checked(self):
        seen = []

        def solver(cfg, body, timeout):
            seen.append(body["url"])
            return 500, {"status": "error", "message": "no"}
        svc = self.svc()
        with mock.patch.object(CF, "call_solver", solver):
            svc.handle_v1({"cmd": "request.get", "url": f' "{self.fake.page}" ', "maxTimeout": 5000})
        self.assertEqual(seen, [self.fake.page])

    def test_cookie_file_is_owner_only(self):
        old = os.umask(0o022)
        try:
            self.ask(self.svc())
        finally:
            os.umask(old)
        self.assertEqual(os.stat(os.path.join(self.tmp, "cfcache.json")).st_mode & 0o777, 0o600)

    # Part 1.3 -------------------------------------------------------------------
    def test_config_strings_and_thresholds(self):
        c = CF.Config.from_dict({"validate_cached": "false", "allow_private_targets": "no",
                                 "fresh_reject_threshold": 0}, "/d")
        self.assertEqual((c.validate_cached, c.allow_private_targets, c.fresh_reject_threshold), (False, False, 1))
        self.assertTrue(CF.Config.from_dict({"validate_cached": "true"}, "/d").validate_cached)

    def test_cache_clear_log_has_no_line_breaks(self):
        port = self.served()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/cache/clear?host=a%0d%0aFAKE%20LINE", method="POST",
                                     data=b"", headers={"Content-Type": "application/json"})
        with self.assertLogs("cfcache", "INFO") as cm:
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(r.status, 200)
        self.assertTrue(cm.output)
        for line in cm.output:
            self.assertNotIn("\n", line)
            self.assertNotIn("\r", line)


class RequestGuards(CacheBase):
    """A cmd the solver ignores must not carry an unchecked url; a rebinding Host or a cross-site form
    post never reaches /v1, /stats or /cache/clear"""

    def strict(self, **kw):
        cfg = CF.Config.from_dict(dict({"solver_url": self.fake.solver_url, "port": 0}, **kw), self.tmp)
        return CF.Service(cfg)

    def test_an_unknown_cmd_is_refused_and_never_reaches_the_solver(self):
        svc = self.strict()
        for cmd in ("sessions.lst", "x.get", "get", "Request .get", "request.put"):
            code, r = svc.handle_v1({"cmd": cmd, "url": "http://10.0.0.1/admin"})
            self.assertEqual(code, 400, cmd)
            self.assertIn("unknown cmd", r["message"])
        self.assertEqual(self.fake.calls, 0)

    def test_sessions_commands_go_on_without_a_url(self):
        svc = self.strict()
        code, _ = svc.handle_v1({"cmd": "sessions.list", "url": "http://10.0.0.1/admin", "postData": "a=1"})
        self.assertEqual((code, self.fake.calls), (200, 1))
        self.assertNotIn("url", self.fake.last)
        self.assertNotIn("postData", self.fake.last)
        self.assertEqual(self.fake.last["cmd"], "sessions.list")

    def test_a_private_target_is_still_refused_for_request_get(self):
        code, r = self.strict().handle_v1({"cmd": "request.get", "url": "http://127.0.0.1:1/x"})
        self.assertEqual((code, self.fake.calls), (400, 0))

    def test_a_proxy_must_be_http_or_socks(self):
        svc = self.strict()
        for proxy in ({"url": "file:///etc/passwd"}, {"url": "gopher://h:70"}, "http://h:1", {"url": "http://"}):
            code, _ = svc.handle_v1({"cmd": "request.get", "url": "https://example.com/", "proxy": proxy})
            self.assertEqual(code, 400, proxy)
        self.assertEqual(self.fake.calls, 0)
        CF.check_proxy({"url": "socks5://gluetun:1080"}, True)   # a VPN container on the LAN, with allow_private
        CF.check_proxy({})                                    # Prowlarr sends an empty proxy

    def test_a_lan_proxy_needs_allow_private_targets(self):
        """a request's own proxy on a LAN, loopback or link-local host is refused like a private target"""
        svc = self.strict()
        for u in ("http://192.168.1.77:80", "http://127.0.0.1:8080", "socks5://10.0.0.2:1080", "http://[::1]:3128",
                  "http://169.254.169.254/", "https://localhost:8443", "socks5h://[::ffff:192.168.1.5]:1080"):
            code, r = svc.handle_v1({"cmd": "request.get", "url": "https://example.com/", "proxy": {"url": u}})
            self.assertEqual(code, 400, u)
            self.assertIn("needs allow_private_targets on", r["message"], u)
            self.assertIn("proxy host", r["message"], u)
            code, _ = svc.handle_v1({"cmd": "sessions.create", "proxy": {"url": u}})
            self.assertEqual(code, 400, u)
        self.assertEqual(self.fake.calls, 0)
        # a container name that resolves to a LAN address (Gluetun on the Docker network) is refused too
        lan = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("172.18.0.7", 1080))]
        with mock.patch.object(CF.socket, "getaddrinfo", return_value=lan):
            with self.assertRaisesRegex(CF.BlockedTarget, "Gluetun"):
                CF.check_proxy({"url": "socks5://gluetun:1080"})
        # an unresolvable proxy host is refused (the solver may resolve it to a LAN one)
        with mock.patch.object(CF.socket, "getaddrinfo", side_effect=socket.gaierror("no such host")):
            with self.assertRaisesRegex(CF.BlockedTarget, "cannot resolve the proxy host"):
                CF.check_proxy({"url": "http://nowhere.invalid:3128"})
        with self.assertRaisesRegex(CF.BlockedTarget, "invalid port"):
            CF.check_proxy({"url": "http://1.1.1.1:99999"})

    def test_a_public_proxy_or_allow_private_passes(self):
        pub = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 3128)),
               (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 3128))]
        with mock.patch.object(CF.socket, "getaddrinfo", return_value=pub) as gai:
            CF.check_proxy({"url": "http://proxy.example:3128"})
            CF.check_proxy({"url": "socks5://proxy.example"})
        self.assertEqual(gai.call_args_list[1][0][1], 1080)        # socks with no port: 1080
        mixed = pub + [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.1.1.1", 3128))]
        with mock.patch.object(CF.socket, "getaddrinfo", return_value=mixed):
            with self.assertRaises(CF.BlockedTarget):                # one private answer is enough to refuse
                CF.check_proxy({"url": "http://proxy.example:3128"})
        # allow_private_targets on: a LAN proxy goes on to the solver
        svc = self.strict(allow_private_targets=True)
        code, _ = svc.handle_v1({"cmd": "sessions.create", "proxy": {"url": "socks5://192.168.1.78:1080"}})
        self.assertEqual((code, self.fake.calls), (200, 1))
        self.assertEqual(self.fake.last["proxy"], {"url": "socks5://192.168.1.78:1080"})

    def test_host_names(self):
        ok = ("10.0.0.5:8191", "[::1]:8191", "optimizearr:8191", "optimizearr", "localhost", "tower.local",
              "cache.lan", "optimizearr-cfcache.media.svc.cluster.local", None)
        bad = ("evil.example.com", "evil.example.com:8191", "rebind.attacker.io", "a b", "x@127.0.0.1", "",
               "127.0.0.1/x")
        for h in ok:
            self.assertTrue(CF.host_allowed(h), h)
        for h in bad:
            self.assertFalse(CF.host_allowed(h), h)
        self.assertTrue(CF.host_allowed("cache.example.com", ["cache.example.com"]))
        cfg = CF.Config.from_dict({"allowed_hosts": ["Cache.Example.com."]}, "/d")
        self.assertEqual(cfg.allowed_hosts, ["cache.example.com"])

    def served(self, **kw):
        cfg = CF.Config.from_dict(dict({"solver_url": self.fake.solver_url, "port": 0, "allow_private_targets": True},
                                       **kw), self.tmp)
        srv = CF.serve(cfg, "127.0.0.1")
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def call(self, port, method, path, host=None, ctype="application/json", body=b"{}"):
        h = {"Content-Type": ctype} if ctype else {}
        if host:
            h["Host"] = host
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, headers=h,
                                     data=body if method == "POST" else None)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_a_rebinding_host_gets_421_everywhere_but_health(self):
        port = self.served()
        for method, path in (("GET", "/stats"), ("GET", "/"), ("POST", "/v1"), ("POST", "/cache/clear")):
            self.assertEqual(self.call(port, method, path, host="evil.example.com"), 421, path)
        self.assertEqual(self.call(port, "GET", "/health", host="evil.example.com"), 200)
        self.assertEqual(self.call(port, "GET", "/stats", host="optimizearr:8191"), 200)
        self.assertEqual(self.fake.calls, 0)

    def test_posts_need_json(self):
        port = self.served()
        for ctype in (None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data"):
            self.assertEqual(self.call(port, "POST", "/cache/clear", ctype=ctype), 415, ctype)
            self.assertEqual(self.call(port, "POST", "/v1", ctype=ctype), 415, ctype)
        self.assertEqual(self.call(port, "POST", "/cache/clear", ctype="application/json; charset=utf-8"), 200)
        self.assertEqual(self.fake.calls, 0)


class CookieExpiry(unittest.TestCase):
    def test_selenium_expiry_counts_too(self):
        t = CF.now() + 600
        for key in ("expires", "expiry"):
            got = CF.cookie_expiry([{"name": "cf_clearance", "value": "v", key: t}], 7200)
            self.assertAlmostEqual(got, t, delta=1, msg=key)
        self.assertGreater(CF.cookie_expiry([{"name": "cf_clearance", "expires": -1}], 7200), CF.now() + 7000)
