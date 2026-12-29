"""The page's login: the one-time setup code for the first password, every page behind the login by default
(token_for "all"), the per-source guessing gate, session cookies with an issue time, the Secure flag only from a
trusted proxy or secure_cookies, the connection cap and header deadline, and PBKDF2 hashes moved to the current
round count at the next login. Offline: a real page server on 127.0.0.1."""
import contextlib, hashlib, io, json, os, socket, stat, sys, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings as ST  # noqa: E402

PW = ST.PW


class Base(ST.D.HttpBase):
    """ST.Page's helpers without its tests (a subclass of Page would run them all again)"""
    html = ST.Page.html
    set_password = ST.Page.set_password

    def start(self, token=None, **service):
        super().start(token, **service)
        self.svc.cfg.update(ST.cfg())
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)


class SetupCode(Base):
    def test_first_password_needs_the_setup_code(self):
        self.start()
        body = self.req("GET", "/settings")[1].decode()
        self.assertIn("Setup code", body)
        self.assertIn("docker logs optimizearr", body)
        path = self.svc.setup_code_path()
        self.assertTrue(os.path.exists(path))
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        code = self.svc.setup_code()
        self.assertRegex(code, S.SETUP_CODE_RX)
        self.assertNotIn(code, body)                                # the page never shows the code itself
        for given in ("", "AAAA-BBBB-CCCC-DDDD"):
            c, _, h = self.req("POST", "/settings/password", self.html(), {"code": given, "new": PW, "again": PW})
            self.assertEqual(c, 303)
            self.assertIn("error=", h["Location"])
            self.assertNotIn("Set-Cookie", h)
        self.assertFalse(self.svc.password_set())
        # the code as typed: any case, spaces for dashes
        c, _, h = self.req("POST", "/settings/password", self.html(),
                           {"code": code.lower().replace("-", " "), "new": PW, "again": PW})
        self.assertIn("/settings?tab=login&msg=", h["Location"])
        self.assertTrue(self.svc.password_set())
        self.assertFalse(os.path.exists(path))                      # used once
        self.assertIsNone(self.svc.setup_code())

    def test_code_kept_across_restarts_and_announced_only_by_the_service(self):
        self.start()
        out = io.StringIO()
        with mock.patch.object(S, "ANNOUNCE_SETUP_CODE", False), contextlib.redirect_stdout(out):
            code = self.svc.setup_code()
            self.assertEqual(self.svc.setup_code(announce=True), code)     # read back, not made again
        self.assertEqual(out.getvalue(), "")                       # not the running service: nothing printed
        with mock.patch.object(S, "ANNOUNCE_SETUP_CODE", True), contextlib.redirect_stdout(out):
            self.svc.setup_code(announce=True)
        self.assertIn(code, out.getvalue())
        self.assertIn(self.svc.setup_code_path(), out.getvalue())

    def test_code_not_in_status_logs_or_bundle(self):
        self.start()
        code = self.svc.setup_code()
        self.assertNotIn(code, self.req("GET", "/api/status")[1].decode())
        for root, _, files in os.walk(os.path.join(self.svc.state_dir, "logs")):
            for f in files:
                with open(os.path.join(root, f), errors="replace") as fh:
                    self.assertNotIn(code, fh.read())
        import zipfile
        name, data = self.svc.support_bundle()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                self.assertNotIn(code.encode(), z.read(n), n)

    def test_token_page_has_no_setup_code(self):
        self.start(ST.D.TOKEN)
        self.assertIsNone(self.svc.setup_code())
        self.assertFalse(os.path.exists(self.svc.setup_code_path()))


class EveryPage(Base):
    def test_password_protects_reading(self):
        self.start()
        ck = self.set_password()
        for p in ("/", "/api/status", "/api/fix", "/activity", "/queue", "/metrics", "/storage/export?fmt=json",
                  "/system/logs?job=sweep"):
            self.assertIn(self.req("GET", p)[0], (401, 303), p)
        self.assertEqual(self.req("GET", "/healthz")[0], 200)
        for p in ("/login", "/logo.svg", "/favicon.svg", "/icon.png"):
            self.assertEqual(self.req("GET", p)[0], 200, p)
        self.assertEqual(self.req("GET", "/", ck)[0], 200)

    def test_post_mode_keeps_pages_open(self):
        self.start(token_for="post")
        ck = self.set_password()
        self.assertEqual(self.req("GET", "/")[0], 200)
        self.assertEqual(self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0], 401)
        self.assertNotEqual(self.req("POST", "/jobs/run", self.origin | ck, {"job": "audit"})[0], 401)


class WrongPasswords(Base):
    def lines(self):
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            return [x.split(" ", 2)[2].strip() for x in fh if "wrong password" in x]

    def test_the_log_counts_them_by_address_once_an_hour(self):
        """S6-4: and never holds what was typed"""
        self.start()
        self.set_password()
        for i in range(5):
            self.assertEqual(self.req("POST", "/login", self.html(), {"token": f"guess-number-{i}"})[0], 401)
        self.assertEqual(self.lines(), ["1 wrong password from 127.0.0.1"])
        self.svc._wrong_logins_tick(self.clock())
        self.clock.advance(hours=1)
        self.svc._wrong_logins_tick(self.clock())
        self.assertEqual(self.lines()[1:], ["4 wrong passwords from 127.0.0.1"])
        self.clock.advance(hours=1)
        self.svc._wrong_logins_tick(self.clock())
        self.assertEqual((len(self.lines()), self.svc.login_wrong), (2, {}))
        self.assertEqual(self.req("POST", "/login", self.html(), {"token": PW})[0], 303)
        self.assertEqual(len(self.lines()), 2)
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            self.assertNotIn("guess-number", fh.read())

    def test_a_crowd_of_addresses_is_one_line(self):
        self.start()
        for i in range(S.LOGIN_WRONG_MAX + 20):
            self.svc.note_wrong_login(f"10.0.0.{i}")
        self.svc.note_wrong_login("not an address\nforged line")
        self.assertEqual(len(self.svc.login_wrong), S.LOGIN_WRONG_MAX + 1)
        self.assertNotIn("forged", "".join(self.lines()))


class SourceGate(Base):
    def test_a_flood_from_one_source_never_blocks_another(self):
        self.start()
        self.set_password()
        with mock.patch.dict(S._SRC_BUSY, {"10.9.9.9": S.SOURCE_INFLIGHT}):
            code, _, h = self.req("POST", "/login", self.html(), {"token": PW})
            self.assertEqual(code, 303)                             # 127.0.0.1 isn't the flooding source
            self.assertIn("Set-Cookie", h)
        with mock.patch.dict(S._SRC_BUSY, {"127.0.0.1": S.SOURCE_INFLIGHT}):
            self.assertEqual(self.req("POST", "/login", self.html(), {"token": PW})[0], 429)
        self.assertEqual(S._SRC_BUSY, {})

    def test_concurrent_wrong_guesses_from_one_source_are_capped(self):
        self.start()
        self.set_password()
        gate, inside = threading.Event(), []

        def slow_check(given):
            inside.append(1)
            gate.wait(5)
            return False
        codes = []
        with mock.patch.object(self.svc, "check_password", side_effect=slow_check), \
                mock.patch.object(self.svc, "check_viewer_password", return_value=False):
            ts = [threading.Thread(target=lambda: codes.append(
                self.req("POST", "/login", self.html(), {"token": "wrong one!"})[0])) for _ in range(6)]
            for t in ts:
                t.start()
            deadline = time.time() + 5
            while len(codes) < 6 - S.SOURCE_INFLIGHT and time.time() < deadline:
                time.sleep(0.02)
            gate.set()
            for t in ts:
                t.join(10)
        self.assertEqual(len(inside), S.SOURCE_INFLIGHT)            # only that many were checked at all
        self.assertEqual(codes.count(429), 6 - S.SOURCE_INFLIGHT)

    def test_peer_behind_a_trusted_proxy_is_the_forwarded_client(self):
        h = S.Handler.__new__(S.Handler)
        h.client_address = ("172.18.0.5", 1)
        h.service = mock.Mock(svc={"trusted_proxy": S.trusted_proxy_config({"cidrs": ["172.18.0.5/32"],
                                                                           "header": "Remote-User"})})
        h.headers = mock.Mock(get_all=lambda k: ["203.0.113.1, 10.0.0.44"] if k == "X-Forwarded-For" else None)
        self.assertEqual(h._peer(), "10.0.0.44")
        h.client_address = ("10.0.0.9", 1)                      # not the proxy: its header is ignored
        self.assertEqual(h._peer(), "10.0.0.9")


class Sessions(Base):
    def test_each_login_differs_and_old_or_forged_cookies_fail(self):
        self.start()
        ck = self.set_password()
        _, _, h = self.req("POST", "/login", self.html(), {"token": PW})
        ck2 = {"Cookie": h["Set-Cookie"].split(";")[0]}
        self.assertNotEqual(ck, ck2)
        self.assertIn(f"Max-Age={S.SESSION_DAYS * 86400}", h["Set-Cookie"])
        self.assertEqual(self.req("GET", "/settings", ck2)[0], 200)
        val = ck2["Cookie"].split("=", 1)[1]
        iat, rid, mac = val.split(".")
        for bad in (f"{int(iat) - 1}.{rid}.{mac}", f"{iat}.{'0' * 16}.{mac}", mac, val + "0", ""):
            self.assertEqual(self.req("GET", "/settings", {"Cookie": f"{S.SESSION_COOKIE}={bad}"})[0], 401, bad)
        # past SESSION_DAYS on the server, whatever the browser kept
        with mock.patch.object(S.time, "time", return_value=time.time() + S.SESSION_DAYS * 86400 + 60):
            self.assertEqual(self.req("GET", "/settings", ck2)[0], 401)
        # Log out ends every session
        self.assertEqual(self.req("POST", "/logout", self.origin | ck)[0], 303)
        self.assertEqual(self.req("GET", "/settings", ck2)[0], 401)

    def test_secure_flag_only_from_trusted_proxy_or_setting(self):
        self.start()
        _, _, h = self.req("POST", "/settings/password", self.html({"X-Forwarded-Proto": "https"}),
                           {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertNotIn("Secure", h["Set-Cookie"])


class Rehash(Base):
    def test_old_round_count_verifies_and_is_raised_at_login(self):
        self.start()
        self.set_password()
        with open(self.svc.secrets_path) as fh:
            d = json.load(fh)
        salt = os.urandom(16)
        d["page"] = {"salt": salt.hex(), "hash": hashlib.pbkdf2_hmac("sha256", PW.encode(), salt, 240000).hex(),
                     "rounds": 240000}
        with open(self.svc.secrets_path, "w") as fh:
            json.dump(d, fh)
        self.assertEqual(self.req("POST", "/login", self.html(), {"token": PW})[0], 303)
        with open(self.svc.secrets_path) as fh:
            d = json.load(fh)
        self.assertEqual(d["page"]["rounds"], S.PASSWORD_ROUNDS)
        self.assertNotEqual(d["page"]["salt"], salt.hex())
        self.assertTrue(self.svc.check_password(PW))
        self.assertFalse(self.svc.check_password("wrong"))
        self.assertGreaterEqual(S.PASSWORD_ROUNDS, 600000)


class Connections(unittest.TestCase):
    def serve(self):
        svc = mock.Mock()
        srv = S.make_server(svc, 0, "127.0.0.1")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_connection_cap_answers_503(self):
        with mock.patch.object(S, "MAX_CONNECTIONS", 1), mock.patch.object(S, "HEADER_DEADLINE", 30), \
                mock.patch.object(S, "HEALTH_RESERVE", 0):
            port = self.serve()
            hold = socket.create_connection(("127.0.0.1", port))
            self.addCleanup(hold.close)
            time.sleep(0.2)
            s2 = socket.create_connection(("127.0.0.1", port), timeout=5)
            self.addCleanup(s2.close)
            self.assertTrue(s2.recv(100).startswith(b"HTTP/1.0 503"))

    def test_slow_headers_are_cut_off(self):
        with mock.patch.object(S, "HEADER_DEADLINE", 0.5):
            port = self.serve()
            s = socket.create_connection(("127.0.0.1", port), timeout=5)
            self.addCleanup(s.close)
            s.sendall(b"GET /healthz HTTP/1.0\r\nX-A: 1\r\n")
            t0 = time.time()
            self.assertEqual(s.recv(100), b"")                     # closed, not waiting on the 30 s read timeout
            self.assertLess(time.time() - t0, 5)


class GuessBursts(Base):
    """the source's slot is taken before any credential is compared, on every path (header token, setup code,
    webhook secret, login): a burst from one address gets SOURCE_INFLIGHT checks, the rest are refused at once"""

    def burst(self, send, n=6):
        gate, inside, codes = threading.Event(), [], []

        def held(src=""):
            inside.append(src)
            gate.wait(5)
        with mock.patch.object(S.Handler, "_slow_wrong", staticmethod(held)):
            ts = [threading.Thread(target=lambda: codes.append(send())) for _ in range(n)]
            for t in ts:
                t.start()
            deadline = time.time() + 5
            while len(codes) < n - S.SOURCE_INFLIGHT and time.time() < deadline:
                time.sleep(0.02)
            refused_fast = len(codes)
            gate.set()
            for t in ts:
                t.join(10)
        self.assertEqual(len(inside), S.SOURCE_INFLIGHT)        # only that many wrong answers were checked
        self.assertEqual(refused_fast, n - S.SOURCE_INFLIGHT)   # the rest came back before the held ones ended
        self.assertEqual(S._SRC_BUSY, {})
        return codes

    def test_header_tokens(self):
        self.start(ST.D.TOKEN, token_for="all")
        codes = self.burst(lambda: self.req("GET", "/api/status", {"Authorization": "Bearer wrong"})[0])
        self.assertEqual(set(codes), {401})

    def test_setup_codes(self):
        self.start()
        codes = self.burst(lambda: self.req("POST", "/settings/password", self.html(),
                                            {"code": "AAAA-BBBB-CCCC-DDDD", "new": PW, "again": PW})[0])
        self.assertEqual(set(codes), {303})                     # each an error page; none set the password
        self.assertFalse(self.svc.password_set())

    def test_webhook_secrets(self):
        self.start()
        codes = self.burst(lambda: self.req("POST", "/api/webhooks/radarr/" + "x" * 32, {})[0])
        self.assertEqual(sorted(set(codes)), [404, 429])

    def test_a_right_answer_costs_nothing(self):
        self.start(ST.D.TOKEN, token_for="all")
        with mock.patch.object(S.Handler, "_slow_wrong", side_effect=AssertionError("slowed a right answer")):
            self.assertEqual(self.req("GET", "/api/status", {"Authorization": f"Bearer {ST.D.TOKEN}"})[0], 200)
        self.assertEqual(S._SRC_BUSY, {})


class FirstPasswordRace(Base):
    def test_the_second_of_two_first_passwords_is_refused(self):
        """two posts with the right code at once: the other one saves while this one is between the code check and
        its own save. This one was decided as a first password, so it is refused instead of becoming a change."""
        self.start()
        real_ok = self.svc.setup_code_ok
        other = "the other one's pw"

        def code_ok_then_other_wins(given):
            ok = real_ok(given)
            self.svc.set_password(other, other, first=True)
            return ok
        with mock.patch.object(self.svc, "setup_code_ok", side_effect=code_ok_then_other_wins):
            c, _, h = self.req("POST", "/settings/password", self.html(),
                               {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertIn("error=", h.get("Location", ""))
        self.assertNotIn("Set-Cookie", h)
        self.assertTrue(self.svc.check_password(other))
        self.assertFalse(self.svc.check_password(PW))


@contextlib.contextmanager
def not_permitted(path):
    """this file can't be read, as another user's can't: a chmod says nothing to root, which CI's container runs as"""
    real_open, real_access = open, os.access

    def refused(name, *a, **k):
        if name == path:
            raise PermissionError(13, "Permission denied", path)
        return real_open(name, *a, **k)
    with mock.patch("builtins.open", refused), \
            mock.patch.object(os, "access", lambda name, *a, **k: name != path and real_access(name, *a, **k)):
        yield


class SavedLoginUnreadable(Base):
    """secrets.json damaged by an edit, or owned by someone else: locked, and said as that, never "wrong password" """

    def locked_and_said(self, word):
        for code, body, h in (self.req("GET", "/login"), self.req("POST", "/login", self.html(), {"token": PW})):
            self.assertIn(word, body.decode())
            self.assertNotIn("Set-Cookie", h)
            self.assertNotIn("password isn't right", body.decode())
        self.assertEqual(self.req("GET", "/")[0], 401)                 # still locked
        code, body, _ = self.req("GET", "/healthz")
        self.assertEqual(code, 200)
        self.assertIn("secrets.json", body.decode())
        for _ in range(2):
            self.svc._note_store(self.svc.clock())

    def test_the_right_password_is_never_called_wrong(self):
        self.start()
        self.set_password()
        with open(self.svc.secrets_path) as fh:
            good = fh.read()

        with open(self.svc.secrets_path, "w") as fh:
            fh.write(good[:-1] + ",}")
        with mock.patch.object(S.Handler, "_login_check") as check:
            self.locked_and_said("valid JSON")
        check.assert_not_called()                                      # no answer is checked, so none counts as wrong
        with open(self.svc.secrets_path, "w") as fh:
            fh.write(good)
        self.svc._note_store(self.svc.clock())
        with not_permitted(self.svc.secrets_path):
            self.locked_and_said("PUID")
        self.svc._note_store(self.svc.clock())
        with open(self.svc.log("service").path) as fh:
            self.assertEqual(fh.read().count("secrets.json can't be read:"), 2)      # once for each
        self.assertEqual(self.req("POST", "/login", self.html(), {"token": PW})[0], 303)


class OtherSites(Base):
    """what another web site, a proxy or a browser that left does to a logged-in owner"""

    def test_a_link_on_another_site_gets_one_refresh_that_sends_the_cookie(self):
        self.start()
        ck = self.set_password()
        h = {"Accept": "text/html"}
        to = self.req("GET", "/fix?area=queue", h)[2]["Location"]
        code, body, hd = self.req("GET", to, h)                            # the browser held the cookie back
        self.assertEqual((code, hd["Refresh"]), (200, "0; url=/login?r=1&next=/fix%3Farea%3Dqueue"))
        again = hd["Refresh"].split("url=")[1]
        code, _, hd = self.req("GET", again, dict(h, **ck))
        self.assertEqual((code, hd["Location"]), (303, "/fix?area=queue"))
        code, body, hd = self.req("GET", again, h)                         # not logged in: the login, no second refresh
        self.assertEqual(code, 200)
        self.assertNotIn("Refresh", hd)
        self.assertIn("name=token", body.decode())

    def test_a_proxys_own_bearer_header_costs_a_logged_in_owner_nothing(self):
        self.start()
        ck = self.set_password()
        with mock.patch.object(self.svc, "viewer_state", lambda: {"token": True}), \
                mock.patch.object(S.Handler, "_slow_wrong", side_effect=AssertionError("a wrong answer's second")):
            self.assertEqual(self.req("GET", "/system/about", dict(ck, Authorization="Bearer proxy-a"))[0], 200)

    def test_a_confirm_belongs_to_the_login_not_to_a_proxys_header(self):
        self.start()
        ck = self.set_password()
        who = []
        real = S.Handler._confirm_session
        with mock.patch.object(S.Handler, "_role", lambda h: who.append(real(h)) or "admin"):
            for auth in ("Bearer proxy-a", "Bearer proxy-b"):
                self.req("GET", "/system/about", dict(ck, Authorization=auth))
            self.req("GET", "/system/about", {"Cookie": ck["Cookie"][:-3] + "abc", "Authorization": "Bearer x"})
        self.assertEqual(who[0], who[1])
        self.assertNotEqual(who[0], who[2])                                # a forged cookie is not that login

    def test_the_address_without_its_port_is_the_source(self):
        self.start(trusted_proxy=S.trusted_proxy_config({"cidrs": ["127.0.0.0/8"], "header": "Remote-User"}))
        self.set_password()
        seen = []
        real = S.Handler._peer
        with mock.patch.object(S.Handler, "_peer", lambda h: seen.append(real(h)) or seen[-1]):
            for fwd in ("10.1.2.3:4567", "10.1.2.3", "9.9.9.9, 10.1.2.3:1", "[2001:db8::1]:55", "2001:db8::1", "a:b"):
                self.req("POST", "/login", dict(self.html(), **{"X-Forwarded-For": fwd}), {"token": "wrong one!"})
        self.assertEqual(list(dict.fromkeys(seen)), ["10.1.2.3", "2001:db8::1", "127.0.0.1"])

    def test_a_browser_that_left_is_no_failed_action(self):
        self.start()
        ck = self.set_password()
        import socketserver
        body = b"job=audit"

        def post():
            with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
                s.sendall((f"POST /jobs/run HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nOrigin: {self.origin['Origin']}\r\n"
                           f"Cookie: {ck['Cookie']}\r\nContent-Type: application/x-www-form-urlencoded\r\n"
                           f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode() + body)
                while s.recv(4096):
                    pass
            with open(self.svc.log("service").path) as fh:
                return [x for x in fh if " failed: BrokenPipeError" in x]
        self.svc.log("service").write("start\n")
        with mock.patch.object(socketserver._SocketWriter, "write", side_effect=BrokenPipeError):
            self.assertEqual(post(), [])
        with mock.patch.object(S.Handler, "_post", side_effect=BrokenPipeError):       # a child process's, not the browser's
            (line,) = post()
        self.assertRegex(line, r"^\d\d-\d\d \d\d:\d\d action /jobs/run failed")
        # a page load: the same

        def load():
            with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
                s.sendall((f"GET /help HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {ck['Cookie']}\r\n"
                           "Accept: text/html\r\nConnection: close\r\n\r\n").encode())
                while s.recv(4096):
                    pass
            with open(self.svc.log("service").path) as fh:
                return [x for x in fh if "page /help failed" in x]
        with mock.patch.object(socketserver._SocketWriter, "write", side_effect=BrokenPipeError):
            self.assertEqual(load(), [])
        with mock.patch.object(S.Handler, "_get", side_effect=BrokenPipeError):
            self.assertEqual(len(load()), 1)


if __name__ == "__main__":
    unittest.main()
