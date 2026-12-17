"""1.0.8 test review W1: the login page's label, focus and lost-password fold, checked on the page the server sends
(GET /login over HTTP), not on the service.py source text. Offline."""
import html.parser
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import test_settings_config as SCF  # noqa: E402


class Tags(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, d):
        self.text.append(d)


class LoginPage(SCF.Base):
    def page(self, path="/login"):
        code, body, _ = self.req("GET", path, {})
        p = Tags()
        p.feed(body.decode())
        return code, p

    def test_the_password_field_has_a_label_and_focus(self):
        code, p = self.page()
        self.assertEqual(code, 200)
        fields = [a for t, a in p.tags if t == "input" and a.get("type") == "password"]
        self.assertEqual(len(fields), 1)
        pw = fields[0]
        self.assertEqual(pw.get("name"), "token")
        self.assertIn("autofocus", pw)
        self.assertEqual(pw.get("autocomplete"), "current-password")
        labels = [a for t, a in p.tags if t == "label"]
        self.assertTrue(any(a.get("for") == pw.get("id") for a in labels), "no <label for> names the password field")

    def test_a_user_name_field_is_there_for_password_managers_and_hidden(self):
        _, p = self.page()
        users = [a for t, a in p.tags if t == "input" and a.get("name") == "username"]
        self.assertEqual(len(users), 1)
        self.assertIn("hidden", users[0])
        self.assertEqual(users[0].get("autocomplete"), "username")
        self.assertEqual(users[0].get("tabindex"), "-1")

    def test_the_lost_password_help_is_folded_under_the_field(self):
        _, p = self.page()
        self.assertTrue(any(t == "details" and a.get("class") == "lost" for t, a in p.tags))
        self.assertIn("Lost your password?", "".join(p.text))
        self.assertTrue(any(t == "section" and a.get("class") == "login" for t, a in p.tags))

    def test_the_form_posts_to_login_and_the_next_page_is_kept_only_when_safe(self):
        _, p = self.page("/login?next=/fix")
        forms = [a for t, a in p.tags if t == "form"]
        self.assertEqual([(f.get("method"), f.get("action")) for f in forms], [("post", "/login")])
        nxt = [a for t, a in p.tags if t == "input" and a.get("name") == "next"]
        self.assertEqual([a.get("value") for a in nxt], ["/fix"])
        for bad in ("//evil.example/x", "http://evil.example/", "/\\evil", "javascript:alert(1)"):
            _, p = self.page("/login?next=" + bad.replace("\\", "%5C"))
            vals = [a.get("value") for t, a in p.tags if t == "input" and a.get("name") == "next"]
            self.assertEqual(vals, [], bad)


if __name__ == "__main__":
    unittest.main()
