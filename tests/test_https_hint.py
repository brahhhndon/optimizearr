"""1.1.0 decision 10: Settings → General says in one quiet line when the page is open over plain HTTP on a LAN
address (browsers send Fetch Metadata and allow the in-page confirm only on HTTPS and localhost). Not on localhost,
not over HTTPS from a trusted proxy or secure_cookies, and never from a client's own X-Forwarded-Proto.
Offline: a real page server on 127.0.0.1."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_page_auth as PA  # noqa: E402

HINT = "id=https-hint"


class Helpers(unittest.TestCase):
    def test_secure_context_hosts(self):
        for h in ("localhost", "localhost:8484", "LOCALHOST.", "opt.localhost:8484", "127.0.0.1", "127.0.0.1:8484",
                  "127.1.2.3:80", "[::1]:8484", "[::1]"):
            self.assertTrue(S.secure_context_host(h), h)
        for h in ("192.168.1.10:8484", "10.0.0.2", "tower.local:8484", "[fd00::1]:8484", "localhost.example.com",
                  "notlocalhost", "", None, "[bad"):
            self.assertFalse(S.secure_context_host(h), h)

    def test_hint_only_on_plain_http_to_a_lan_address(self):
        self.assertTrue(S.plain_http_hint("192.168.1.10:8484", False))
        self.assertTrue(S.plain_http_hint("tower.local:8484", False))
        self.assertFalse(S.plain_http_hint("192.168.1.10:8484", True))
        self.assertFalse(S.plain_http_hint("localhost:8484", False))
        self.assertFalse(S.plain_http_hint("127.0.0.1:8484", False))

    def test_hint_is_quiet_and_links_the_guide(self):
        h = S.https_hint_html()
        self.assertIn("class=mut", h)
        self.assertNotIn("warn", h)
        self.assertNotIn("bad", h)
        self.assertIn(S.REPO_URL + "/blob/main/docs/https.md", h)
        self.assertTrue(os.path.exists(os.path.join(os.path.dirname(HERE), "docs", "https.md")))


class OnThePage(PA.Base):
    def general(self, ck, host, extra=None):
        h = dict(ck, Host=host, **(extra or {}))
        code, body, _ = self.req("GET", "/settings?tab=general", h)
        self.assertEqual(code, 200)
        return body.decode()

    def test_lan_ip_over_plain_http_shows_it_once(self):
        self.start()
        ck = self.set_password()
        body = self.general(ck, "192.168.1.10:8484")
        self.assertEqual(body.count(HINT), 1)
        # inside the General card, not a banner of its own
        self.assertLess(body.index("id=general-card"), body.index(HINT))

    def test_localhost_hides_it(self):
        self.start()
        ck = self.set_password()
        self.assertNotIn(HINT, self.general(ck, "localhost:8484"))
        self.assertNotIn(HINT, self.general(ck, f"127.0.0.1:{self.port}"))

    def test_a_clients_own_forwarded_proto_is_ignored(self):
        self.start()
        ck = self.set_password()
        self.assertIn(HINT, self.general(ck, "192.168.1.10:8484", {"X-Forwarded-Proto": "https"}))

    def test_https_from_a_trusted_proxy_hides_it(self):
        self.start(trusted_proxy=S.trusted_proxy_config({"cidrs": ["127.0.0.1/32"], "header": None}))
        ck = self.set_password()
        self.svc.svc["allowed_hosts"] = ["optimizearr.example.com"]
        self.svc.allowed_hosts = {"localhost", "optimizearr.example.com"}
        self.assertNotIn(HINT, self.general(ck, "optimizearr.example.com", {"X-Forwarded-Proto": "https"}))
        self.assertIn(HINT, self.general(ck, "optimizearr.example.com", {"X-Forwarded-Proto": "http"}))

    def test_secure_cookies_hides_it(self):
        self.start(secure_cookies=True)
        # a Secure cookie isn't sent back over http by a browser; http.client sends what it is given
        ck = self.set_password()
        self.assertNotIn(HINT, self.general(ck, "192.168.1.10:8484"))

    def test_other_tabs_never_show_it(self):
        self.start()
        ck = self.set_password()
        code, body, _ = self.req("GET", "/settings?tab=schedule", dict(ck, Host="192.168.1.10:8484"))
        self.assertEqual(code, 200)
        self.assertNotIn(HINT, body.decode())


    def test_confirm_dialog_note(self):
        # service.confirm_dialog (only with fetch_metadata_gate enforce): General says so, quietly, one fact a line
        self.start(confirm_dialog=True, fetch_metadata_gate="enforce")
        ck = self.set_password()
        body = self.general(ck, "localhost:8484")
        self.assertEqual(body.count("id=dialog-note"), 1)
        self.assertIn("It needs service.fetch_metadata_gate set to enforce.", body)
        self.assertLess(body.index("id=general-card"), body.index("id=dialog-note"))
        self.assertNotIn("warn", S.confirm_dialog_note_html())

    def test_no_confirm_dialog_note_while_it_is_off(self):
        self.start()
        ck = self.set_password()
        self.assertNotIn("id=dialog-note", self.general(ck, "localhost:8484"))

if __name__ == "__main__":
    unittest.main()
