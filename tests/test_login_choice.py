"""The login choice (1.1.5): until the owner sets a password or OPTIMIZEARR_TOKEN, or chooses No login on this network,
every page is the choice page and every other request is refused. The routes are walked from the handler's own code (every
path `_get` and `_post` compare with, and the lists they name), so a new route is covered the day it is written.

The secrets files here are made up, in temporary folders. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import ast
import contextlib
import email.message
import hashlib
import http.client
import json
import os
import re
import socket
import sys
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings as ST  # noqa: E402
from test_page_auth import not_permitted  # noqa: E402

PW = "correct horse battery"
TOKEN = ST.D.TOKEN
CHOICE = S.LOGIN_CHOICE_PATH
OPEN = {"choice": "open", "understood": "1"}
# what a locked page may read of the service: nothing else, whatever the route
LOCK_READS = {"login_choice", "auth_on", "allowed_hosts", "svc", "setup_code", "setup_code_path", "token", "log", "clock",
              "report_only_on", "proxy_warning", "proxy_seen", "proxy_last", "save", "healthz", "config_error",
              "store_problem", "busy_now", "_setup_progress_at",
              "page_changed"}           # do_POST drops the page cache before it knows the route; it reads nothing


def handler_paths(*methods):
    """every path the named Handler methods compare `path` with: literals, and the constants and lists they name"""
    tree = ast.parse(_testenv.read(os.path.join(_testenv.SERVICE_PARTS_DIR, "20_handler.py")))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Handler")
    got = set()

    def add(v):
        if isinstance(v, str):
            if v.startswith("/"):
                got.add(v)
        elif isinstance(v, (tuple, list, set, frozenset, dict)):
            for x in v:
                add(x)

    for fn in cls.body:
        if not (isinstance(fn, ast.FunctionDef) and fn.name in methods):
            continue
        for n in ast.walk(fn):
            hit = isinstance(n, ast.Compare) and isinstance(n.left, ast.Name) and n.left.id == "path"
            starts = isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "startswith" and \
                isinstance(n.func.value, ast.Name) and n.func.value.id == "path"
            for c in (n.comparators if hit else n.args if starts else ()):
                for x in ast.walk(c):
                    if isinstance(x, ast.Constant):
                        add(x.value)
                    elif isinstance(x, ast.Name):
                        add(getattr(S, x.id, None))
    return got


def get_paths():
    more = {"/img/radarr/1.jpg", "/ui/js/abc/app.mjs", "/title?lib=radarr&id=1", "/ladder?lib=radarr", "/system/logs?job=service",
            S.LOG_STREAM_PATH + "?job=service", S.PULSE_PATH, S.JUMP_PATH, S.JUMP_FIELDS_PATH, "/wizard?step=5", "/no-such-page", "//api/status",
            "/api/status/", "/%61pi/status", "/API/status", "/settings?tab=login", "/ui/site.css/../../api/status",
            "/api/status?x=/logo.svg", "/api/status#/logo.svg", "/api/status;/logo.svg", "/ui/../api/x.svg",
            "http://127.0.0.1/api/status", "/api/webhooks/radarr/x"}
    return sorted(handler_paths("_get") | set(S.NAV_PAGES) | set(S.PAGE_ALIASES) | set(S.PAGE_ETAG_PATHS)
                  | set(S.LIB_MEMORY) | more)


def post_paths():
    lists = {p for k, v in vars(S).items() if re.search(r"_POSTS?\Z|\AJS_POSTS\Z", k)
             for p in ([v] if isinstance(v, str) else v if isinstance(v, (tuple, frozenset, set, list)) else [])
             if isinstance(p, str) and p.startswith("/")}
    return sorted((handler_paths("_post") | lists | {"/no-such-page", "/", "/api/status"})
                  - {"/settings/password", CHOICE, S.WEBHOOK_PREFIX})


class Seen:
    """the service, noting every attribute the handler asks it for"""

    def __init__(self, svc):
        object.__setattr__(self, "_svc", svc)
        object.__setattr__(self, "names", set())

    def __getattr__(self, k):
        self.names.add(k)
        return getattr(self._svc, k)

    def __setattr__(self, k, v):
        self.names.add(k)
        setattr(self._svc, k, v)


class Base(ST.D.HttpBase):
    html = ST.Page.html
    peer = None                     # the TCP peer the handler sees; None: the real one (127.0.0.1)

    def start(self, token=None, first=True, **service):
        if first:
            _testenv.first_run(self)
        super().start(token, **service)
        self.svc.cfg.update(ST.cfg())
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        for p in (mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: self.slow.append(1))),):
            p.start()
            self.addCleanup(p.stop)
        self.slow = []
        cls = self.srv.RequestHandlerClass
        case, real = self, cls.setup

        def setup(h):
            real(h)
            if case.peer:
                h.client_address = (case.peer, 40000)
        cls.setup = setup

    def handler(self):
        return self.srv.RequestHandlerClass

    def choose_open(self, **over):
        return self.req("POST", CHOICE, self.html(), dict(OPEN, code=self.svc.setup_code() or "", **over))

    def store(self):
        try:
            with open(self.svc.secrets_path) as fh:
                return json.load(fh)
        except FileNotFoundError:
            return {}

    def write_store(self, text):
        with open(self.svc.secrets_path, "w") as fh:
            fh.write(text)

    def raw(self, lines):
        """one request, sent exactly as written -> (status, body)"""
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
            s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
            data = b""
            while True:
                got = s.recv(65536)
                if not got:
                    break
                data += got
        head, _, body = data.partition(b"\r\n\r\n")
        return int(head.split(b" ")[1]), body


class Locked(Base):
    """no login choice"""

    def test_the_walk_finds_the_routes(self):
        gets, posts = get_paths(), post_paths()
        for p in ("/", "/api/status", "/metrics", "/ladder", "/title", "/queue", "/upgrades", "/settings", "/wizard",
                  "/ui/api/pulse", "/ui/api/log-stream", "/storage/export", "/system/logs", "/undo", "/api/summary"):
            self.assertIn(p, gets)
        for p in ("/act", "/jobs/run", "/changes/apply", "/settings/config", "/settings/key", "/wizard", "/logout",
                  "/api/stop-sweep", "/fix/ignore", "/ui/theme", "/settings/bundle", "/changes/move", "/act/search-now"):
            self.assertIn(p, posts)
        self.assertGreater(len(gets), 80)
        self.assertGreater(len(posts), 60)

    def test_no_get_shows_anything(self):
        self.start()
        seen = self.handler().service = Seen(self.svc)
        words = (S.LOCKED_WORDS + "\n").encode()
        for path in get_paths():
            bare = path.partition("?")[0]
            if bare in S.LOCKED_FILES or bare in ("/healthz", "/version"):      # /version: tests/test_version_address.py
                continue
            for method in ("GET", "HEAD"):
                for accept in ("text/html,*/*", "application/json", "text/event-stream", ""):
                    with self.subTest(path=path, method=method, accept=accept):
                        c, body, h = self.req(method, path, {"Accept": accept} if accept else {})
                        if method == "HEAD" and c == 405:
                            self.assertEqual(body, b"")
                            continue
                        if bare == CHOICE:
                            self.assertEqual(c, 200)
                            continue
                        self.assertIn(c, (303, 401))
                        if c == 303:
                            self.assertEqual(h["Location"], CHOICE)
                            self.assertIn(body, (b"", b"choose how this page is protected"))
                        else:
                            self.assertIn(body, (b"", words))
                        self.assertNotIn("ETag", h)
                        self.assertNotIn("Set-Cookie", h)
        self.assertEqual(seen.names - LOCK_READS, set())

    def test_api_gets_are_401_even_for_a_browser(self):
        self.start()
        for path in ("/api/status", "/api/summary", "/metrics", S.PULSE_PATH, S.LOG_STREAM_PATH + "?job=service",
                     "/img/radarr/1.jpg", S.JUMP_PATH, S.JUMP_FIELDS_PATH):
            self.assertEqual(self.req("GET", path, {"Accept": "text/html"})[0], 401, path)

    def test_no_post_is_taken(self):
        self.start()
        self.svc.setup_code()
        seen = self.handler().service = Seen(self.svc)

        def files():
            out = {}
            for root, _d, names in os.walk(os.path.dirname(self.svc.config_path)):
                for n in names:
                    p = os.path.join(root, n)
                    if os.sep + "logs" + os.sep not in p:
                        with open(p, "rb") as fh:
                            out[p] = hashlib.sha256(fh.read()).hexdigest()
            return out
        before = files()
        form = {"confirmed": "1", "understood": "1", "job": "audit", "id": "x", "days": "30", "code": self.svc.setup_code()}
        with mock.patch.object(self.svc, "run_now", side_effect=AssertionError), \
                mock.patch.object(self.svc, "request_stop", side_effect=AssertionError):
            for path in post_paths():
                for accept in ("text/html", "application/json"):
                    for extra in ({}, {"Authorization": "Bearer x"}, {"X-Optimizearr-Fetch": "1"}):
                        with self.subTest(path=path, accept=accept, extra=extra):
                            c, body, h = self.req("POST", path, dict(self.origin, Accept=accept, **extra), form)
                            self.assertEqual(c, 401)
                            self.assertNotIn("Set-Cookie", h)
                            if accept == "text/html":
                                self.assertIn(b"<h2>Choose how this page is protected</h2>", body)
                                self.assertIn(b"Nothing was done: ", body)
                            else:
                                self.assertEqual(body.decode(), S.LOCKED_WORDS + "\n")
        self.assertEqual(files(), before)
        self.assertEqual(seen.names - LOCK_READS, set())

    def test_other_methods(self):
        self.start()
        for m in ("PUT", "DELETE", "PATCH", "OPTIONS", "TRACE"):
            self.assertEqual(self.req(m, "/api/status")[0], 405, m)

    def test_a_refusal_before_the_lock_is_words_only(self):
        """CODE-2: another method, a HEAD that must be a GET and an address outside url_base answered with the menu, and in
        safe mode with the config's exact error"""
        self.start(url_base="/opt")
        with mock.patch.object(S, "SAFE_MODE_FN", lambda: {"why": "instances.json: radarr-secret-name", "path": "/config/x"}):
            for m, path, code in (("PUT", "/opt/", 405), ("DELETE", "/opt/queue", 405), ("GET", "/queue", 404), ("POST", "/queue", 404)):
                c, body, h = self.req(m, path, self.html(), {} if m == "POST" else None)
                self.assertEqual(c, code, m)
                self.assertTrue(h["Content-Type"].startswith("text/plain"), m)
                self.assertNotIn(b"<", body, m)
                self.assertNotIn(b"radarr-secret-name", body, m)
            c, _, h = self.req("HEAD", "/opt/title?id=1", self.html())
            self.assertEqual(c, 405)
            self.assertTrue(h["Content-Type"].startswith("text/plain"))
        with mock.patch.object(self.svc, "healthz", return_value=(False, "stuck")):
            c, body, _ = self.req("GET", "/healthz", self.html())
            self.assertEqual((c, body), (503, b"stuck\n"))

    def test_what_stays_open(self):
        self.start()
        for name in S.UI_ICONS:
            self.assertEqual(self.req("GET", f"/ui/{name}.svg")[0], 200, name)
        for path in ("/healthz", "/healthz?live=1", S.css_href(), "/ui/font.woff2", "/favicon.svg", "/icon.svg",
                     "/logo.svg", "/icon.png", "/apple-touch-icon.png", "/favicon.ico"):
            self.assertEqual(self.req("GET", path)[0], 200, path)

    def test_webhooks_keep_their_own_secret(self):
        self.start()
        self.assertEqual(self.req("POST", S.WEBHOOK_PREFIX + "radarr/" + "a" * 32, {}, {})[0], 404)
        with mock.patch.object(self.svc, "webhook_match", return_value=True), \
                mock.patch.object(self.svc, "webhook_event", return_value={"event": "Test", "queued": []}):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
            c.request("POST", S.WEBHOOK_PREFIX + "radarr/" + "a" * 32, body=b'{"eventType": "Test"}')
            self.assertEqual(c.getresponse().status, 200)
            c.close()

    def test_jobs_do_not_ask_for_the_choice(self):
        self.start()
        with mock.patch.object(S.Service, "login_choice", side_effect=AssertionError("the scheduler asked")):
            self.svc.tick()

    def test_the_choice_page(self):
        self.start()
        c, body, h = self.req("GET", CHOICE, self.html())
        body = body.decode()
        self.assertEqual(c, 200)
        self.assertEqual(h["Content-Security-Policy"], S.CSP)
        self.assertNotIn("<script", body)
        self.assertNotIn("<nav", body)
        self.assertEqual(body.count("type=password"), 2)
        self.assertIn("<input type=hidden name=next value=choice>", body)
        self.assertIn("<form method=post action='/settings/password'>", body)
        self.assertIn(f"<form method=post action='{CHOICE}'>", body)
        self.assertIn("docker logs optimizearr", body)
        self.assertNotIn(self.svc.setup_code(), body)
        self.assertIn(S.TOKEN_ENV, body)
        self.assertIn(S.CHOICE_TICK, body)
        for n in ("radarr", "seerr", self.svc.config_path):
            self.assertNotIn(n, body.replace(self.svc.state_dir, ""))
        # 1.1.6: what a reader with no login may press, and what the page can't see, said where it is chosen
        for w in ("stage and discard changes", "hide rows on To fix", "stop the upgrade search", S._e(S.NOT_SEEN_WORDS)):
            self.assertIn(w, body)
        self.assertIn("Every page then asks for it", body)

    def test_token_for_post_says_the_pages_stay_readable(self):
        self.start(token_for="post")
        body = self.req("GET", CHOICE, self.html())[1].decode()
        self.assertNotIn("Every page then asks for it", body)
        self.assertIn("Every button then asks for it. " + S._e(S.TOKEN_POST_WORDS), body)
        self.svc.set_open()
        body = self.req("GET", "/settings?tab=login", self.html())[1].decode()
        self.assertIn(S._e(S.TOKEN_POST_WORDS), body)
        self.assertNotIn("every page and action will then need it", body)
        self.assertIn(S._e(S.NOT_SEEN_WORDS), body)

    def test_safe_mode_says_nothing_of_the_config(self):
        self.start()
        with mock.patch.object(S, "SAFE_MODE_FN", lambda: {"why": "instances.json: radarr-secret-name", "path": "/config/x"}):
            body = self.req("GET", CHOICE, self.html())[1].decode()
        self.assertIn("Safe mode: the settings file can't be read.", body)
        self.assertNotIn("radarr-secret-name", body)
        self.assertNotIn("/config/x", body)

    def test_login_goes_to_the_choice_page(self):
        self.start()
        c, _, h = self.req("GET", "/login", self.html())
        self.assertEqual((c, h["Location"]), (303, CHOICE))
        self.assertEqual(self.req("GET", h["Location"], self.html())[0], 200)      # no loop

    def test_under_a_path(self):
        self.start(url_base="/opt")
        self.assertEqual(self.req("GET", "/opt/queue", self.html())[2]["Location"], "/opt" + CHOICE)
        self.assertIn(b"action='/opt/settings/login-choice'", self.req("GET", "/opt" + CHOICE, self.html())[1])
        self.assertEqual(self.req("GET", "/healthz")[0], 200)


class Choose(Base):
    def test_password(self):
        self.start()
        code = self.svc.setup_code()
        c, body, h = self.req("POST", "/settings/password", self.html(), {"code": "AAAA-BBBB-CCCC-DDDD", "new": PW, "again": PW})
        self.assertEqual(c, 400)
        self.assertIn(b"Wrong setup code: it is in the container", body)
        self.assertNotIn("Set-Cookie", h)
        self.assertEqual(len(self.slow), 1)
        c, body, _ = self.req("POST", "/settings/password", self.html(), {"code": code, "new": PW, "again": PW + "x"})
        self.assertEqual(c, 400)
        self.assertIn(b"The two passwords differ.", body)
        self.assertNotIn(PW.encode(), body)
        c, _, h = self.req("POST", "/settings/password", self.html(), {"code": code, "new": PW, "again": PW,
                                                                                "next": "choice"})
        self.assertEqual(c, 303)
        self.assertTrue(h["Location"].startswith("/?msg="))
        ck = {"Cookie": h["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.svc.login_choice(), "password")
        self.assertEqual(self.req("GET", "/queue", ck)[0], 200)
        self.assertEqual(self.req("GET", "/queue", self.html())[2]["Location"], "/login?next=/queue")
        self.assertEqual(self.req("GET", CHOICE, ck)[0], 404)            # as any unknown page there
        self.assertEqual(self.req("POST", CHOICE, dict(self.origin, **ck), OPEN)[0], 404)

    def test_open_needs_the_code_the_tick_and_the_exact_form(self):
        self.start()
        code = self.svc.setup_code()
        for form, words in (({"code": code, "choice": "open"}, b"Tick the box first"),
                            ({"code": code, "choice": "password", "understood": "1"}, b"This page is out of date"),
                            (dict(OPEN, code=code, extra="1"), b"This page is out of date"),
                            (OPEN, b"Wrong setup code"),
                            (dict(OPEN, code="AAAA-BBBB-CCCC-DDDD"), b"Wrong setup code")):
            c, body, h = self.req("POST", CHOICE, self.html(), form)
            self.assertEqual(c, 400, form)
            self.assertIn(words, body)
            self.assertNotIn("Set-Cookie", h)
        self.assertEqual(len(self.slow), 2)                  # each wrong code cost its second, nothing else did
        self.assertIsNone(self.svc.login_choice())
        good = dict(OPEN, code=code)
        self.assertEqual(self.req("POST", CHOICE, {}, good)[0], 403)                      # not from the page's own origin
        self.assertEqual(self.req("POST", CHOICE, {"Origin": "http://evil"}, good)[0], 403)
        self.assertEqual(self.req("POST", CHOICE, dict(self.html(), **{"X-Optimizearr-Fetch": "1"}), good)[0], 403)
        self.assertEqual(self.req("POST", CHOICE, dict(self.html(), **{"X-Forwarded-For": "192.168.1.2"}), good)[0], 400)
        self.assertIsNone(self.svc.login_choice())

    def test_wrong_codes_are_limited_per_address(self):
        self.start()
        with mock.patch.object(S, "_source_check", return_value=S.FLOODED):
            c, body, _ = self.choose_open()
        self.assertEqual(c, 400)
        self.assertIn(b"Too many wrong codes; wait a few seconds.", body)
        self.assertIsNone(self.svc.login_choice())

    def test_open(self):
        self.start()
        self.svc._save_store({"schema": 1, "keys": {"X_KEY": {"value": "made-up", "urls": [""]}}})
        code = self.svc.setup_code()
        c, _, h = self.choose_open()
        self.assertEqual(c, 303)
        self.assertTrue(h["Location"].startswith("/?msg="))
        self.assertNotIn("Set-Cookie", h)
        st = self.store()
        self.assertEqual(st["login"]["choice"], "open")
        self.assertEqual(st["keys"], {"X_KEY": {"value": "made-up", "urls": [""]}})
        self.assertEqual(os.stat(self.svc.secrets_path).st_mode & 0o777, 0o600)
        self.assertFalse(os.path.exists(self.svc.setup_code_path()))
        log = _testenv.read(os.path.join(self.svc.state_dir, "logs", "service.log"))
        self.assertIn("no login on this network was chosen", log)
        self.assertNotIn(code, log)
        self.assertEqual(self.req("GET", CHOICE, self.html())[2]["Location"], "/settings?tab=login")
        self.assertEqual(self.req("GET", "/login", self.html())[2]["Location"], "/")
        # the used code is good for nothing, and a password (with a new one) ends it
        self.req("POST", "/settings/password", self.html(), {"code": code, "new": PW, "again": PW})
        self.assertEqual(self.svc.login_choice(), "open")
        body = self.req("GET", "/settings?tab=login", self.html())[1].decode()
        self.assertIn("No login on this network", body)
        c, _, h = self.req("POST", "/settings/password", self.html(), {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertIn("/settings?tab=login&msg=", h["Location"])
        self.assertEqual(self.svc.login_choice(), "password")
        self.assertNotIn("login", self.store())

    def test_a_save_that_fails_is_said_and_leaves_it_locked(self):
        self.start()
        with mock.patch.object(self.svc, "_save_store", side_effect=PermissionError(13, "Permission denied")):
            c, body, _ = self.choose_open()
        self.assertEqual(c, 400)
        self.assertIn(b"Not saved", body)
        self.assertIsNone(self.svc.login_choice())

    def test_two_first_posts_at_once(self):
        """both carry the right code: whichever saves first, a password is never replaced and never opened up"""
        for first in ("password", "open"):
            with self.subTest(first=first):
                self.start()
                code, real, other = self.svc.setup_code(), self.svc.setup_code_ok, []

                def ok_then_other_wins(given, first=first, real=real, other=other):
                    ok = real(given)
                    if not other:
                        other.append(1)
                        self.svc.set_password(PW, PW, first=True) if first == "password" else self.svc.set_open()
                    return ok
                with mock.patch.object(self.svc, "setup_code_ok", side_effect=ok_then_other_wins):
                    if first == "password":
                        c, _, h = self.req("POST", CHOICE, self.html(), dict(OPEN, code=code))
                        self.assertEqual((c, h["Location"]), (303, "/login"))
                    else:
                        self.req("POST", "/settings/password", self.html(), {"code": code, "new": PW, "again": PW})
                self.assertEqual(self.svc.login_choice(), "password")     # the stricter one stands either way
                self.assertTrue(self.svc.check_password(PW))
                self.assertNotIn("login", self.store())
                os.unlink(self.svc.secrets_path)

    def test_many_at_once(self):
        self.start()
        code, got = self.svc.setup_code(), []
        run = [threading.Thread(target=lambda i=i: got.append(self.req(
            "POST", *((CHOICE, self.html(), dict(OPEN, code=code)) if i % 2 else
                      ("/settings/password", self.html(), {"code": code, "new": PW + str(i), "again": PW + str(i)})))[0]))
            for i in range(6)]
        for t in run:
            t.start()
        for t in run:
            t.join(60)
        self.assertEqual(len(got), 6)
        st = self.store()
        self.assertFalse("login" in st and "page" in st)
        if "page" in st:
            self.assertEqual(sum(self.svc.check_password(PW + str(i)) for i in range(0, 6, 2)), 1)


class Kept(Base):
    """a password, the token, and a secrets.json that can't be read"""

    def test_password_and_token_never_reach_the_lock(self):
        for kw in ({}, {"token": TOKEN}):
            with self.subTest(**kw):
                self.start(**kw)
                if not kw:
                    self.svc.set_password(PW, PW, first=True)
                self.svc._save_store(dict(self.store(), login={"choice": "open"}))     # a leftover entry opens nothing
                with mock.patch.object(S.Handler, "_choice_page", side_effect=AssertionError), \
                        mock.patch.object(S.Handler, "_direct", side_effect=AssertionError):
                    for hdr in ({}, {"X-Forwarded-For": "8.8.8.8"}):
                        c, _, h = self.req("GET", "/queue", dict(self.html(), **hdr))
                        self.assertEqual((c, h["Location"]), (303, "/login?next=/queue"))
                        self.assertEqual(self.req("GET", "/api/status", hdr)[0], 401)
                        self.assertEqual(self.req("POST", "/jobs/run", dict(self.origin, **hdr), {"job": "audit"})[0], 401)
                        self.assertEqual(self.req("POST", CHOICE, dict(self.origin, **hdr), OPEN)[0], 401)
                        self.assertEqual(self.req("GET", "/login", hdr)[0], 200)
                        self.assertEqual(self.req("GET", "/ui/js/x/app.mjs", hdr)[0], 404)

    def test_an_unreadable_store_stays_locked(self):
        for text in ("{not json", "[]", '"open"', "", '{"login": {"choice": "open"}'):
            with self.subTest(text=text):
                self.start()
                self.write_store(text)
                self.assertEqual(self.svc.login_choice(), "password")
                self.assertEqual(self.req("GET", "/queue", self.html())[2]["Location"], "/login?next=/queue")
                self.assertEqual(self.req("GET", "/api/status")[0], 401)
                self.assertIn(b"No password can be checked now", self.req("GET", "/login?r=1", self.html())[1])
                for p, f in ((CHOICE, OPEN), ("/settings/password", {"new": PW, "again": PW}), ("/jobs/run", {"job": "audit"})):
                    self.assertNotIn(self.req("POST", p, self.origin, f)[0], (200, 303), p)
                self.assertRaises(ValueError, self.svc.set_open)
                self.assertEqual(_testenv.read(self.svc.secrets_path), text)
                os.unlink(self.svc.secrets_path)

    def test_a_file_the_container_may_not_read(self):
        self.start()
        self.write_store('{"login": {"choice": "open"}}')
        self.assertEqual(self.svc.login_choice(), "open")
        with not_permitted(self.svc.secrets_path):
            self.assertEqual(self.svc.login_choice(), "password")
            self.assertEqual(self.req("GET", "/api/status")[0], 401)

    def test_an_odd_choice_is_none(self):
        self.start()
        for v in (None, "open", True, [], {}, {"choice": "Open"}, {"choice": True}, {"choice": "none"}):
            self.write_store(json.dumps({"login": v}))
            self.assertIsNone(self.svc.login_choice(), v)

    def test_token_for_post_keeps_its_meaning(self):
        self.start(TOKEN, token_for="post")
        self.assertEqual(self.req("GET", "/queue")[0], 200)
        self.assertEqual(self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0], 401)

    def test_token_for_post_with_no_choice_is_locked(self):
        self.start(token_for="post")
        self.assertEqual(self.req("GET", "/queue")[0], 401)

    def test_a_trusted_proxy_alone_is_no_choice(self):
        tp = {"nets": S.OPEN_NETS, "header": "Remote-User"}
        self.start(trusted_proxy=tp)
        self.assertEqual(self.req("GET", "/queue", {"Remote-User": "me"})[0], 401)
        self.svc.set_open()
        self.assertEqual(self.req("GET", "/queue", {"Remote-User": "me"})[0], 401)
        self.assertEqual(self.req("GET", "/queue")[0], 401)              # its own address is a proxy's


class Open(Base):
    """No login on this network"""

    def start(self, **service):
        super().start(**service)
        self.svc.set_open()

    def test_reads_pages_and_writes_what_a_page_without_a_password_may(self):
        self.start()
        for p in ("/queue", "/api/status", "/changes", "/settings", "/wizard", S.PULSE_PATH):
            self.assertEqual(self.req("GET", p)[0], 200, p)
        self.assertEqual(self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0], 200)

    def test_a_backup_and_a_refresh_need_a_login(self):
        """1.1.6: twenty presses of Take a backup now pushed out the last Apply's backup; the deleted file check sends a
        Refresh to Radarr and Sonarr"""
        self.start()
        self.assertEqual(S.RUN_NOW_LOGIN, ("backup", "detect-deletions"))
        on = {"run_now": True, "enabled": True}
        with mock.patch.object(S.Service, "job_spec", lambda s, n: {"enabled": True}):
            for n in S.RUN_NOW_LOGIN:
                c, body, _ = self.req("POST", "/jobs/run", self.origin, {"job": n})
                self.assertEqual((c, body.decode()), (400, S.NOPASS_RUN[n] + "\n"))
                self.assertNotIn(n, self.svc.queue)
                self.assertNotIn("<form", S.run_now_cell(n, on))
                self.assertIn(S.NOPASS_LINE, S.page("Tasks", S.run_now_cell(n, on)))
            ck = ST.Page.set_password(self)
            for n in S.RUN_NOW_LOGIN:
                self.assertIn("<form", S.run_now_cell(n, on))
                self.assertEqual(self.req("POST", "/jobs/run", dict(self.origin, **ck), {"job": n})[0], 200)
                self.assertIn(n, self.svc.queue)

    def test_every_write_an_open_page_refuses_is_refused(self):
        self.start()
        before = _testenv.read(self.svc.config_path)
        for path, form, words in (
                ("/changes/apply", {"confirmed": "1"}, "password"),
                ("/act", {"action": "search-movie", "instance": "radarr", "id": "1", "confirmed": "1"}, "password"),
                ("/settings/config", {"section": "general", "confirmed": "1"}, "set a password first"),
                ("/settings/key", {"env": "SEERR_API_KEY", "value": "made-up-value"}, "set a password first"),
                ("/settings/remove", {"env": "SEERR_API_KEY", "confirmed": "1"}, "set a password first"),
                ("/settings/bundle", {}, "password"), ("/settings/viewer", {"action": "token-create"}, "password")):
            c, body, _ = self.req("POST", path, self.origin, form)
            self.assertEqual(c, 400, path)
            self.assertIn(words, body.decode().lower(), path)
        self.assertEqual(_testenv.read(self.svc.config_path), before)
        self.assertEqual(set(self.store()), {"schema", "login"})

    def test_only_from_the_network_itself(self):
        self.start()
        good = ("127.0.0.1", "10.0.0.9", "172.17.0.1", "192.168.1.20", "169.254.3.4", "::1", "fd00::5", "fe80::1%en0",
                "fd7a:115c:a1e1::5", "::ffff:192.168.1.20")
        bad = ("8.8.8.8", "172.32.0.1", "192.169.0.1", "100.64.0.1", "fd7a:115c:a1e0::5", "203.0.113.5", "2001:4860:4860::8888",
               "::ffff:8.8.8.8", "::ffff:808:808", "64:ff9b::a00:1", "2002:c0a8:101::1", "::192.168.1.1", "0.0.0.0",
               "224.0.0.1", "nonsense")
        for ok, peers in ((True, good), (False, bad)):
            for self.peer in peers:
                with self.subTest(peer=self.peer):
                    c, body, _ = self.req("GET", "/api/status")
                    self.assertEqual(c, 200 if ok else 401)
                    c2 = self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0]
                    if not ok:
                        self.assertEqual(body.decode(), S.ADDRESS_WORDS + "\n")
                        self.assertEqual(c2, 401)

    def test_never_through_a_proxy(self):
        self.start()
        names = S.PROXY_HEADERS + ("x-forwarded-for", "X_Forwarded_For", "X-Forwarded-Server", "X-Forwarded-Port",
                                   "X-Original-Forwarded-For", "X-Client-IP", "True-Client-IP", "X-Cluster-Client-IP",
                                   "Via", "CF-Ray", "CDN-Loop", "Remote-User", "Tailscale-User-Login", "X-Forwarded")
        for n in names:
            for v in ("8.8.8.8", "192.168.1.20", ""):
                with self.subTest(header=n, value=v):
                    c, body, _ = self.req("GET", "/api/status", {n: v})
                    self.assertEqual((c, body.decode()), (401, S.ADDRESS_WORDS + "\n"))
        for n in S.PROXY_HEADERS:
            self.assertEqual(self.req("HEAD", "/", {n: "1"})[0], 401)
            self.assertEqual(self.req("GET", S.LOG_STREAM_PATH + "?job=service", {n: "1"})[0], 401)

    def test_a_header_python_cannot_read_hides_nothing(self):
        """Python's parser stops at a header line with no name before its colon: a proxy's X-Forwarded-For below it was
        never seen"""
        self.start()
        host = f"Host: 127.0.0.1:{self.port}"
        self.assertEqual(self.raw(["GET /api/status HTTP/1.1", host])[0], 200)
        for bad in ("Foo : bar", "X-Forwarded-For : 8.8.8.8", "nonsense", "F\xe9: 1", ": 1"):
            c, _ = self.raw(["GET /api/status HTTP/1.1", host, bad, "X-Forwarded-For: 8.8.8.8"])
            self.assertEqual(c, 401, bad)
        self.assertEqual(self.raw(["GET /api/status HTTP/1.1", host, "X-Forwarded-For:", "X-Forwarded-For: 8.8.8.8"])[0], 401)
        # url forms name the same page
        self.assertEqual(self.raw([f"GET http://127.0.0.1:{self.port}/api/status HTTP/1.1", host, "Via: x"])[0], 401)

    def test_opened_at_a_public_address(self):
        """a forwarded port: the router's or Docker's own address may be all the page sees of the client. The client
        writes Host, so a home address there counts as home whoever sent it: the limit the pages and docs say"""
        self.start()
        self.peer = "172.17.0.1"
        for host, code in (("192.168.1.10:8484", 200), ("[fd00::1]:8484", 200), ("127.0.0.1", 200), ("8.8.8.8:8484", 401),
                           ("100.101.1.2:8484", 401), ("[fd7a:115c:a1e0:ab12::1]:8484", 401),
                           ("[2001:4860:4860::8888]:8484", 401), ("[::ffff:8.8.8.8]", 401)):
            self.assertEqual(self.raw(["GET /api/status HTTP/1.1", "Host: " + host])[0], code, host)

    def test_a_refused_address_gets_the_password_form_only(self):
        self.start()
        self.peer = "8.8.8.8"
        self.assertEqual(self.req("GET", "/queue", self.html())[2]["Location"], CHOICE)
        body = self.req("GET", CHOICE, self.html())[1].decode()
        self.assertIn("<h2>This address needs a password</h2>", body)
        self.assertIn("This one came from an address outside your home network (a Tailscale address counts as one), or "
                      "through a proxy or a tunnel. Open the page", body)          # CODE-6: true of every peer refused
        self.assertIn("action='/settings/password'", body)
        self.assertNotIn(f"action='{CHOICE}'", body)
        c, body, _ = self.req("POST", CHOICE, self.html(), dict(OPEN, code=self.svc.setup_code()))
        self.assertEqual(c, 400)
        self.assertIn(S.ADDRESS_WORDS[1:], body.decode())

    def test_a_refused_address_reads_nothing(self):
        self.start()
        self.peer = "8.8.8.8"
        self.handler().service = seen = Seen(self.svc)
        for p in get_paths():
            if p.partition("?")[0] not in S.LOCKED_FILES | {"/healthz", CHOICE}:
                self.assertIn(self.req("GET", p)[0], (401,), p)
        for p in post_paths():
            self.assertEqual(self.req("POST", p, self.origin, {"confirmed": "1"})[0], 401, p)
        self.assertEqual(seen.names - LOCK_READS, set())


class Direct(unittest.TestCase):
    def test_no_peer_is_not_direct(self):
        h = object.__new__(S.Handler)
        h.service = mock.Mock(svc={})
        h.headers = email.message.Message()
        for ca in (None, "", (), b"", "/tmp/socket"):
            h.client_address = ca
            self.assertFalse(h._direct(), ca)


class Main(Base):
    def test_the_code_is_printed_until_a_choice(self):
        src = _testenv.read(os.path.join(_testenv.SERVICE_PARTS_DIR, "23_main.py"))
        self.assertIn("if svc.login_choice() is None:\n        try:\n            svc.setup_code(announce=True)", src)


# every function that calls Service.save_config, and what reaches it: the page's forms, by the name the test below gives
# them, or None for a job. A function missing here fails the test: add it with a form that saves
CONFIG_SAVERS = {
    "_settings_post": ("a Settings card",), "stop_checking": ("Stop checking",),
    "stop_checking_undo": ("Stop checking's undo",), "config_rollback": ("Roll back",),
    "wizard_save": ("the setup wizard",), "recommend_apply": ("Recommended setup",),
    "search_first_save": ("Searched first",), "naming_join_save": ("the Naming fix's libraries",),
    "keep_fixed_date_fix": None}                       # the Keep it fixed job: only after its own switch is on
# the Handler methods that call one of them
CONFIG_SAVE_HANDLERS = {"_settings_post", "_stop_checking_post", "_ops_post", "_wizard_post", "_bulk_setup_post",
                        "_search_first_post", "_naming_post"}


class ConfigSaves(ST.D.HttpBase):
    """a page with No login never saves the config, whatever button sends it"""
    html = ST.Page.html

    def setUp(self):
        super().setUp()
        self.start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_every_function_that_saves_the_config_is_listed(self):
        fns = []
        for f in sorted(os.listdir(_testenv.SERVICE_PARTS_DIR)):
            if f.endswith(".py"):
                tree = ast.parse(_testenv.read(os.path.join(_testenv.SERVICE_PARTS_DIR, f)))
                fns += [("", n) for n in tree.body if isinstance(n, ast.FunctionDef)]
                fns += [(c.name, n) for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body
                        if isinstance(n, ast.FunctionDef)]

        def calling(names):
            return {(c, n.name) for c, n in fns for x in ast.walk(n) if isinstance(x, (ast.Attribute, ast.Name))
                    and (x.attr if isinstance(x, ast.Attribute) else x.id) in names}
        savers = {n for _, n in calling({"save_config"})}
        self.assertEqual(savers, set(CONFIG_SAVERS))
        self.assertEqual({n for c, n in calling(savers | {"save_config"}) if c == "Handler"} - {"do_POST", "_post"},
                         CONFIG_SAVE_HANDLERS)

    def saves(self):
        """{name: (path, form, what to stand in for so the form is one that saves)}"""
        svc = self.svc
        lib = S.sweep_first_libraries(svc.cfg)[0]
        backup = "instances-20261201-120000.json"
        d = os.path.join(svc.state_dir, "config-backups")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, backup), "w") as fh:
            json.dump(dict(json.loads(_testenv.read(svc.config_path)), notify={"digest_at": "06:30"}), fh)
        old = {"instances": {lib: {}}}
        svc.wizard_store({"step": 7, "draft": {"started": True}})
        rec = {"id": "lane:hdr", "kind": "lane", "lane": "hdr", "value": 1, "fp": "x", "title": "HDR", "what": "HDR",
               "writer": True}
        notify = {"section": "notify", "base_url": "http://10.0.0.5:8484", "digest_at": "07:30", "quiet_hours": ""}
        sv, no_check = S.Service, mock.Mock(return_value=None)
        return {
            "a Settings card": (S.CONFIG_POST, notify, ()),
            "Stop checking": (S.CONFIG_POST, {"section": "stop_checking", "instance": lib},
                              ((sv, "stop_checking_check", no_check),)),
            "Stop checking's undo": (S.CONFIG_POST, {"section": "stop_checking_undo", "instance": lib, "backup": backup},
                                     ((sv, "_stop_backup", mock.Mock(return_value=old)),)),
            "Roll back": (S.ROLLBACK_POST, {"backup": backup}, ()),
            "the setup wizard": (S.WIZARD_POST, {"step": "7", "go": "save"},
                                 ((S, "wizard_preview", lambda *a: ({}, [notify], "")),
                                  (S, "wizard_forms", lambda *a: [notify]))),
            "Recommended setup": (S.RECOMMEND_POST, {"op": "apply", "picks": rec["id"], "understood": "1"},
                                  ((S, "recommend_pick", lambda *a: ([rec], [], [])),)),
            "the Naming fix's libraries": (S.NAMING_POST, {"do": "join", f"lib_{lib}": "1"}, ()),
            "Searched first": (S.SEARCH_FIRST_POST, {"lib": lib, "do": "first", "seen": S.search_first_seen(svc.cfg)}, ()),
        }

    def press(self, name, headers):
        """send name's confirmed form as a script (no HTML) would -> (whether save_config ran, the answer)"""
        path, form, stand_ins = self.saves()[name]
        saved = []
        with contextlib.ExitStack() as st:
            for obj, attr, new in stand_ins:
                st.enter_context(mock.patch.object(obj, attr, new))
            st.enter_context(mock.patch.object(S.Service, "save_config", lambda *a, **k: saved.append(1) or False))
            code, body, _ = self.req("POST", path, headers, dict(form, confirmed="1"))
        return bool(saved), (code, body.decode()[:200])

    def test_with_a_login_each_form_saves(self):
        # else the test below would pass on a form that never saves
        names = set(self.saves())
        self.assertEqual({n for v in CONFIG_SAVERS.values() for n in v or ()}, names)
        ck = ST.Page.set_password(self)
        for name in sorted(names):
            with self.subTest(name):
                ran, said = self.press(name, dict(self.origin, **ck))
                self.assertTrue(ran, said)

    def test_without_a_login_none_does(self):
        self.svc.set_open()
        self.assertFalse(self.svc.auth_on())
        ran = {}
        for name in sorted(self.saves()):
            with self.subTest(name):
                ran[name], (code, words) = self.press(name, self.origin)
                self.assertFalse(ran[name], words)
                self.assertIn(code, (400, 401, 403), words)
        self.assertEqual({n for n, r in ran.items() if r}, set())

    def test_searched_first_is_grayed_and_refused_before_its_confirm(self):
        self.svc.set_open()
        form = {"lib": S.sweep_first_libraries(self.svc.cfg)[0], "do": "first", "seen": S.search_first_seen(self.svc.cfg)}
        before = _testenv.read(self.svc.config_path)
        for more in ({}, {"confirmed": "1"}):
            c, body, _ = self.req("POST", S.SEARCH_FIRST_POST, self.origin, dict(form, **more))
            self.assertEqual((c, body.decode()), (400, S.NOPASS_TIP_CONFIG + "\n"))
        self.assertEqual(_testenv.read(self.svc.config_path), before)
        with self.assertRaisesRegex(ValueError, "Set a page password"):
            self.svc.search_first_save(form["lib"], "first", form["seen"])
        h = S.page("Upgrade search", S.search_first_html(self.svc.cfg))
        self.assertNotIn(f"action='{S.SEARCH_FIRST_POST}'", h)
        self.assertIn(f"disabled title='{S._e(S.NOPASS_TIP_CONFIG)}'>Search this library first…</button>", h)
        self.assertIn(S.NOPASS_LINE, h)


if __name__ == "__main__":
    unittest.main()
