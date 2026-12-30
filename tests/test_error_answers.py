"""An error answer to a visitor who isn't logged in is words only; with a login it is the page it always was. Offline.
Run: python3 -m unittest tests.test_error_answers -v"""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_login_choice as LC  # noqa: E402
import test_safe_mode as SM  # noqa: E402

HTML = {"Accept": "text/html,*/*"}
WRITER = "A made-up writer"
OWNER = {"Authorization": f"Bearer {LC.TOKEN}"}
STRANGERS = {"no login": {}, "a wrong token": {"Authorization": "Bearer nope"}, "an old cookie": {"Cookie": f"{S.SESSION_COOKIE}=x"}}
# (method, path, more headers, form, the status): every error answer that can come before the login is checked
EARLY = (("GET", "/ui/js/old/app.mjs", {}, None, 404), ("GET", "/ui/site.0.css", {}, None, 404), ("GET", "/ui/none.svg", {}, None, 404),
         ("HEAD", "/title?id=1", {}, None, 405), ("PUT", "/", {}, None, 405), ("DELETE", "/no-such-page", {}, None, 405),
         ("OPTIONS", "/queue", {}, None, 405), ("PATCH", "/settings", {}, None, 405),
         ("POST", "/act", {"Origin": "http://other.example"}, {}, 403), ("POST", "/login", {"Origin": "http://other.example"}, {}, 403),
         ("POST", "/act", {"Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-origin"}, {}, 403),
         ("POST", "/login", {"Transfer-Encoding": "chunked"}, None, 400))


class Base(LC.Base):
    def start(self, *a, **kw):
        super().start(*a, **kw)
        for p in (mock.patch.object(S, "WRITERS_ON_FN", lambda: [WRITER]),
                  mock.patch.object(self.svc, "report_only_on", lambda: True)):
            p.start()
            self.addCleanup(p.stop)

    def plain(self, got, code=None, method="GET"):
        status, body, h = got
        if code:
            self.assertEqual(status, code)
        self.assertTrue(h["Content-Type"].startswith("text/plain"), h["Content-Type"])
        self.assertEqual(body == b"", method == "HEAD")
        for w in (b"<", T.VERSION.encode(), WRITER.encode(), b"token (", b"Report only", b"changes are paused"):
            self.assertNotIn(w, body)

    def ask(self, method, path, headers, form):
        h = dict(self.origin, **HTML)
        h.update(headers)
        return self.req(method, path, h, form)


class NoLogin(Base):
    def test_every_early_answer_is_words(self):
        self.start(LC.TOKEN)
        for who, cred in STRANGERS.items():
            for method, path, more, form, code in EARLY:
                with self.subTest(who=who, method=method, path=path, more=more):
                    self.plain(self.ask(method, path, dict(more, **cred), form), code, method)

    def test_the_locked_page(self):
        self.start()
        for self.peer in (None, "8.8.8.8"):
            for method, path, more, form, _ in EARLY:
                if method != "POST":                     # a POST gets the choice page: tests/test_login_choice.py
                    with self.subTest(method=method, path=path, peer=self.peer):
                        self.plain(self.ask(method, path, more, form), None, method)

    def test_a_home_reader_gets_words_too(self):
        self.start(LC.TOKEN)
        with mock.patch.object(S.Handler, "_home_no", lambda s: ""), mock.patch.object(self.svc, "home_look", lambda: True):
            for method, path, more, form, code in EARLY:
                with self.subTest(method=method, path=path, more=more):
                    self.plain(self.ask(method, path, more, form), code, method)
            c, body, _ = self.ask("GET", "/no-such-page", {}, None)       # let in to look: a page, as before
            self.assertEqual((c, b"<h1>Not found</h1>" in body), (404, True))

    def test_a_made_up_button_answers_as_a_real_one(self):
        self.start(LC.TOKEN)
        for cred in STRANGERS.values():
            for more in ({}, {"Accept": "application/json"}, {"Origin": "http://other.example"}, {"Sec-Fetch-Mode": "cors"}):
                got = []
                for path in ("/act", "/no-such-page"):
                    code, body, h = self.ask("POST", path, dict(more, **cred), {})
                    h.pop("Date", None)
                    got.append((code, body, h))
                with self.subTest(cred=cred, more=more):
                    self.assertEqual(got[0], got[1])
                    self.assertIn(got[0][0], (303, 401, 403))

    def test_outside_the_base_path(self):
        self.start(LC.TOKEN, url_base="/oa")
        for method in ("GET", "HEAD", "POST"):
            for path in ("/queue", "/no-such-page"):
                self.plain(self.ask(method, path, {}, {} if method == "POST" else None), 404, method)

    def test_a_failure_is_words(self):
        self.start(LC.TOKEN)
        with mock.patch.object(S.Handler, "_lock", side_effect=RuntimeError("made up")):
            self.plain(self.ask("GET", "/", {}, None), 500)
            self.plain(self.ask("POST", "/act", {}, {}), 500)
        with mock.patch.object(self.svc, "note_wrong_login", side_effect=RuntimeError("made up")):
            self.plain(self.ask("POST", "/login", {}, {"token": "nope"}), 500)

    def test_a_doubt_is_a_no(self):
        self.start(LC.TOKEN)
        with mock.patch.object(S.Handler, "_login_role_read", side_effect=RuntimeError("made up")):
            self.plain(self.ask("PUT", "/", OWNER, None), 405)
        with mock.patch.object(S.Handler, "_let_in", lambda s: False):         # and a made-up button never does anything
            self.assertEqual(self.ask("POST", "/no-such-page", OWNER, {})[:2], (404, b"not found"))

    def test_a_wrong_token_costs_once(self):
        self.start(LC.TOKEN)
        for method, path, form in (("POST", "/no-such-page", {}), ("PUT", "/", None), ("GET", "/ui/none.svg", None)):
            self.slow.clear()
            self.ask(method, path, STRANGERS["a wrong token"], form)
            self.assertEqual(len(self.slow), 1, path)

    def test_a_kept_open_connection_asks_each_time(self):
        """two requests on one connection: the second has no login, whatever the first one had"""
        self.start(LC.TOKEN)
        host = f"Host: 127.0.0.1:{self.port}"
        with mock.patch.object(self.handler(), "protocol_version", "HTTP/1.1"):
            for first in ("GET /no-such-page", "PUT /"):
                code, rest = self.raw([first + " HTTP/1.1", host, "Accept: text/html", f"Authorization: Bearer {LC.TOKEN}", "",
                                       "GET /api/status HTTP/1.1", host, "",
                                       "PUT / HTTP/1.1", host, "Accept: text/html", "Connection: close"])
                self.assertEqual(code, 404 if first.startswith("GET") else 405)
                got = [x.partition(b"\r\n\r\n") for x in rest.split(b"HTTP/1.1 ")[1:]]
                self.assertEqual([h[:3] for h, _, _ in got], [b"401", b"405"], first)
                self.assertNotIn(b"<", got[1][2])

    def test_the_login_page_says_nothing_of_the_settings(self):
        self.start(LC.TOKEN)
        info = {"why": "instances.json: radarr-secret-name", "path": "/config/secret-path.json"}
        for safe in (None, info):
            with mock.patch.object(S, "SAFE_MODE_FN", lambda safe=safe: safe):
                for got in (self.ask("GET", "/login?r=1", {}, None), self.ask("POST", "/login", {}, {"token": "nope"})):
                    self.assertIn(b"name=token", got[1])
                    for w in (T.VERSION.encode(), WRITER.encode(), b"report-only-on", b"radarr-secret-name", b"secret-path"):
                        self.assertNotIn(w, got[1])
                    self.assertEqual(b"Safe mode: the settings file can't be read. Once you have logged in" in got[1], bool(safe))


class WithLogin(Base):
    def test_the_pages_stay(self):
        self.start(LC.TOKEN)
        with mock.patch.object(self.svc, "viewer_token_match", lambda t: t == "viewer"), \
                mock.patch.object(self.svc, "viewer_state", return_value=dict(self.svc.viewer_state(), token={"at": "x"})):
            for who, cred in (("owner", OWNER), ("viewer", {"Authorization": "Bearer viewer"})):
                for method, path, more, form, code in EARLY + (("GET", "/no-such-page", {}, None, 404), ("POST", "/no-such-page", {}, {}, 404)):
                    if path == "/act" and "Origin" in more:
                        continue                                   # a bearer token's own rules, not an error page's
                    with self.subTest(who=who, method=method, path=path, more=more):
                        c, body, h = self.ask(method, path, dict(more, **cred), form)
                        self.assertEqual(c, code)
                        self.assertTrue(h["Content-Type"].startswith("text/html"))
                        if method != "HEAD":
                            self.assertIn(T.VERSION.encode(), body)
                            self.assertIn(b"id=report-only-on", body)

    def test_no_login_on_this_network(self):
        self.start()
        self.svc.set_open()
        for method, path in (("GET", "/no-such-page"), ("POST", "/no-such-page"), ("PUT", "/")):
            self.assertIn(b"<nav", self.ask(method, path, {}, {} if method == "POST" else None)[1], method)


class SafeMode(SM.SafeModePage):
    """the config was refused at start: its path and what is wrong in it show only with the login"""
    def test_safe_mode(self):
        why = self.svc.safe_mode.encode()
        ck = self.login()
        for method, path in (("GET", "/login?r=1"), ("GET", "/ui/none.svg"), ("POST", "/no-such-page"), ("PUT", "/")):
            body = self.req(method, path, self.html(), {} if method == "POST" else None)[1]
            for w in (why, self.cpath.encode(), b"id=safe-mode"):
                self.assertNotIn(w, body, path)
        self.assertIn(b"id=safe-mode", self.req("GET", "/no-such-page", self.html(ck))[1])

    def test_the_addresses_without_a_page_say_it_in_fixed_words(self):
        said = b"safe mode: the config was refused at start"
        self.assertEqual(self.req("GET", "/healthz")[:2], (503, said + b"\n"))
        self.assertEqual(self.req("POST", S.WEBHOOK_PREFIX + "radarr", {}, {})[:2], (503, said + b", so webhooks are off\n"))
        self.assertTrue(self.req("GET", "/healthz?live=1")[0] == 200)


# only this file's own test: the parent's run in test_safe_mode
for _n in [n for n in dir(SM.SafeModePage) if n.startswith("test_")]:
    setattr(SafeMode, _n, None)


if __name__ == "__main__":
    unittest.main()
