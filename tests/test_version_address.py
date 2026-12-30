"""GET /version: the version alone, with no login, and only for a direct request from the owner's own network. Offline.
Run: python3 -m unittest tests.test_version_address -v"""
import json, os, socket, sys, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_login_choice as LC  # noqa: E402
import test_safe_mode as SM  # noqa: E402

OUTSIDE = ("8.8.8.8", "203.0.113.5", "2001:4860:4860::8888", "::ffff:8.8.8.8", "100.64.0.1", "fd7a:115c:a1e0::5")
LOCAL = ("127.0.0.1", "192.168.1.20", "10.0.0.9", "172.17.0.1", "172.18.0.7", "::1", "fd00::5", "::ffff:192.168.1.20")
PROXY = ("X-Forwarded-For", "Forwarded", "Via", "CF-Ray", "Remote-User", "Tailscale-User-Login", "x_forwarded_for")
UNKNOWN = "/versiom"               # an address nothing answers, as long as /version


class Base(LC.Base):
    def body(self):
        return json.dumps({"version": T.VERSION}).encode()

    def answers(self, path="/version", headers=None):
        code, body, h = self.req("GET", path, headers)
        self.assertEqual((code, body, h["Content-Type"]), (200, self.body(), "application/json"))
        self.assertNotIn("Set-Cookie", h)
        return h

    def like_unknown(self, prefix="", headers=None, methods=("GET", "HEAD", "POST")):
        """/version and an unknown address: the same status, headers and body"""
        for method in methods:
            for accept in ("text/html,*/*", "application/json", ""):
                got = []
                for path in ("/version", UNKNOWN):
                    code, body, h = self.req(method, prefix + path, dict(headers or {}, Accept=accept),
                                             {} if method == "POST" else None)
                    h.pop("Date", None)
                    got.append((code, body.replace(path.encode(), b"/P"),
                                {k: v.replace(path[1:], "P") for k, v in h.items()}))
                with self.subTest(method=method, accept=accept, headers=headers, peer=self.peer):
                    self.assertEqual(got[0], got[1])
                    self.assertNotEqual(got[0][0], 200)
                    self.assertNotIn(self.body(), got[0][1])


class Version(Base):
    def test_before_setup(self):
        self.start()
        self.assertIsNone(self.svc.login_choice())
        for self.peer in LOCAL:
            with self.subTest(peer=self.peer):
                self.answers()
                self.answers(headers={"Accept": "text/html"})
        for self.peer in OUTSIDE:
            self.like_unknown()
        self.peer = None
        for n in PROXY:
            self.like_unknown(headers={n: "192.168.1.20"})
            self.like_unknown(headers={n: ""}, methods=("GET",))

    def test_with_a_login(self):
        self.start(LC.TOKEN)
        for self.peer in LOCAL:
            with self.subTest(peer=self.peer):
                self.answers()
        self.assertEqual(self.req("GET", "/api/status")[0], 401)          # nothing else opened
        self.assertEqual(self.req("GET", "/version/")[0], 401)
        for self.peer in OUTSIDE:
            self.like_unknown()
        self.peer = None
        for n in PROXY:
            self.like_unknown(headers={n: "192.168.1.20"})

    def test_with_no_login_on_this_network(self):
        self.start()
        self.svc.set_open()
        self.answers()
        self.peer = "8.8.8.8"
        self.like_unknown()

    def test_a_listed_proxy_is_not_local(self):
        self.start(LC.TOKEN)
        self.svc.svc["trusted_proxy"] = S.trusted_proxy_config({"cidrs": ["172.18.0.7/32"], "header": None})
        self.peer = "172.18.0.8"
        self.answers()
        self.peer = "172.18.0.7"
        self.like_unknown()

    def test_opened_at_a_public_address_or_a_wrong_name(self):
        self.start()
        self.peer = "172.17.0.1"
        for host, code in (("192.168.1.10:8484", 200), ("8.8.8.8:8484", 401), ("100.101.1.2:8484", 401)):
            c, body = self.raw(["GET /version HTTP/1.1", "Host: " + host])
            self.assertEqual((c, T.VERSION.encode() in body), (code, code == 200), host)
        self.svc.allowed_hosts = set(self.svc.allowed_hosts) | {"listed.lan"}
        self.answers(headers={"Host": "listed.lan"})
        for m in ("GET", "HEAD"):
            c, body, _ = self.req(m, "/version", {"Host": "evil.example"})
            self.assertEqual((c, T.VERSION.encode() in body), (421, False), m)

    def test_head_and_post(self):
        self.start(LC.TOKEN)
        code, body, h = self.req("HEAD", "/version")
        self.assertEqual((code, body, h["Content-Length"]), (200, b"", str(len(self.body()))))
        self.like_unknown(methods=("POST",))                              # a POST is nobody's, at home too

    def test_after_an_update_the_new_version_shows(self):
        self.start()
        h = self.answers()
        self.assertEqual(h["Cache-Control"], "private, no-store")
        same = {"If-None-Match": h["ETag"]}
        self.assertEqual(self.req("GET", "/version", same)[0], 304)
        with mock.patch.object(S.arrtool, "VERSION", "99.1.2"):
            code, body, _ = self.req("GET", "/version", same)
        self.assertEqual((code, json.loads(body)), (200, {"version": "99.1.2"}))

    def test_under_a_base_path(self):
        self.start(url_base="/oa")
        for path in ("/version", "/oa/version"):
            self.answers(path)
            self.assertEqual(self.req("HEAD", path)[0], 200, path)
        self.like_unknown(methods=("POST",))
        self.assertEqual(self.req("GET", "/other/version")[0], 404)
        for self.peer in OUTSIDE:
            self.like_unknown()
            self.like_unknown("/oa")
        self.peer = None
        self.like_unknown(headers={"X-Forwarded-For": "192.168.1.20"})
        self.like_unknown("/oa", headers={"X-Forwarded-For": "192.168.1.20"})

    def test_no_health_slot(self):
        """the slots kept for the health check answer only /healthz"""
        self.start()
        self.answers()
        self.srv.slots = threading.BoundedSemaphore(1)
        hold = socket.create_connection(("127.0.0.1", self.port))
        self.addCleanup(hold.close)
        time.sleep(0.2)
        self.assertEqual(self.raw(["GET /version HTTP/1.0", "Host: 127.0.0.1"])[0], 503)
        self.assertIn(self.raw(["GET /healthz HTTP/1.0", "Host: 127.0.0.1"])[0], (200, 503))

    def test_healthz_is_unchanged(self):
        self.start(url_base="/oa")
        want = {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "private, no-cache", "Content-Length": "3",
                "Vary": "Cookie, Authorization, Accept-Encoding"}
        for self.peer in (None, "8.8.8.8"):
            for path in ("/healthz", "/healthz?live=1", "/oa/healthz"):
                code, body, h = self.req("GET", path, {"X-Forwarded-For": "8.8.8.8"} if self.peer else None)
                self.assertEqual((code, body), (200, b"ok\n"), path)
                self.assertEqual({k: h.get(k) for k in want}, want)
        with mock.patch.object(self.svc, "healthz", return_value=(False, "stuck")):
            self.assertEqual(self.req("GET", "/healthz")[:2], (503, b"stuck\n"))


class VersionInSafeMode(SM.SafeModePage):
    """the config was refused at start: the version still shows, and nothing of the config"""
    def test_safe_mode(self):
        code, body, _ = self.req("GET", "/version")
        self.assertEqual((code, json.loads(body)), (200, {"version": T.VERSION}))
        self.assertEqual(self.req("GET", "/version", {"Via": "x"})[0], 401)
        self.assertEqual(self.req("GET", "/healthz")[0], 503)


# only this file's own test: the parent's run in test_safe_mode
for _n in [n for n in dir(SM.SafeModePage) if n.startswith("test_")]:
    setattr(VersionInSafeMode, _n, None)


if __name__ == "__main__":
    unittest.main()
