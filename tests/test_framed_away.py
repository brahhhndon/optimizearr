"""Code review 2, M1 (1.1.0; the owner's answer of 2026-12-18, "Show it in the dialog"): with the confirm dialog on,
a press in the dialog's frame whose answer is not a confirm page (the login has ended, Report only, safe mode, too
many presses, a refusal) gets a small fixed page the frame may show: no script, no form, framed by this page only,
"Nothing was done" and one link that opens in the whole tab. /login itself is never framed. Offline.
Run: python3 -m unittest tests.test_framed_away -v"""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402
from test_fewer_page_loads import FRAME, PRESS, csp_parts  # noqa: E402

DIALOG = {"confirm_dialog": True, "fetch_metadata_gate": "enforce"}


class Page(unittest.TestCase):
    def test_each_status(self):
        for code, loc, head in ((303, "/login", "Your login has ended"), (409, None, "All changes are paused"),
                                (503, None, "Safe mode is on"), (429, None, "Too many presses"),
                                (403, None, "This press was refused"), (400, None, "Not done")):
            got, html = S.framed_away_html(code, loc, "/fix")
            self.assertEqual(got, 200 if code < 400 else code, code)
            self.assertIn(f"<h2>{head}</h2>", html, code)
            self.assertIn("Nothing was done.", html, code)
            self.assertNotIn("<script", html)
            self.assertNotIn("<form", html)
            self.assertNotRegex(html, r"(?i)password|name=confirmed|understood")
            links = re.findall(r"<a\b[^>]*>", html)
            self.assertEqual(len(links), 1, code)
            self.assertIn("target=_top", links[0])
        self.assertIn("href='/login?next=/fix'", S.framed_away_html(303, "/login", "/fix")[1])
        self.assertIn("href='/fix'", S.framed_away_html(409, None, "/fix")[1])
        self.assertIn("HTTP 400", S.framed_away_html(400, None, "/fix")[1])

    def test_links_stay_on_this_page(self):
        for back in ("//evil.example/x", "https://evil.example/", "/login", "\\\\x", "", None):
            html = S.framed_away_html(409, None, back)[1]
            self.assertIn("href='/'", html, back)
            self.assertIn("href='/login'", S.framed_away_html(303, "/login", back)[1], back)
        # a redirect elsewhere: its own same-origin path, never a host; and no claim that nothing was done
        html = S.framed_away_html(303, "/fix?msg=x", "/queue")[1]
        self.assertIn("href='/fix?msg=x'", html)
        self.assertNotIn("Nothing was done", html)
        self.assertIn("href='/queue'", S.framed_away_html(303, "https://evil.example/", "/queue")[1])


class Served(OX.Base):
    def act(self, headers, form=None):
        conf = sorted(S.CONFIRM_ACTS)[0]
        h = dict(self.origin, Accept="text/html", Referer=f"http://127.0.0.1:{self.port}/fix", **headers)
        return self.req("POST", S.ACT_POST, h, form or {"do": conf, "instance": "radarr", "back": "/fix"})

    def framed(self, code, body, hd, want):
        self.assertEqual(code, want)
        page = body.decode()
        self.assertEqual(hd["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(hd["Content-Security-Policy"], S.CSP_FRAMED)
        self.assertNotIn("script-src", csp_parts(hd["Content-Security-Policy"]))
        self.assertNotIn("Location", hd)
        self.assertNotIn("<script", page)
        self.assertNotIn("<form", page)
        self.assertNotRegex(page, r"(?i)type=['\"]?password")
        self.assertIn("<html data-in-dialog", page)
        self.assertIn("Nothing was done.", page)
        self.assertNotRegex(page, r"<a\b(?![^>]*target=_top)")
        return page

    def test_login_ended(self):
        self.go(**DIALOG)
        self.set_password()
        page = self.framed(*self.act(dict(FRAME)), 200)          # no cookie: the login has ended
        self.assertIn("Your login has ended", page)
        self.assertIn("href='/login?next=/fix'", page)
        # the same press as a page: the redirect to the login, as before
        code, _, hd = self.act(dict(PRESS))
        self.assertEqual(code, 303)
        self.assertTrue(hd["Location"].startswith("/login"))
        # /login itself, even asked for by the frame: never framed (it has a password box)
        code, body, hd = self.req("GET", "/login", dict(FRAME, Accept="text/html"))
        self.assertEqual(hd["X-Frame-Options"], "DENY")
        self.assertIn("frame-ancestors 'none'", hd["Content-Security-Policy"])

    def test_report_only(self):
        self.go(**DIALOG)
        ck = self.set_password()
        with mock.patch.object(type(self.svc), "report_only_on", lambda s: True):
            page = self.framed(*self.act(dict(FRAME, **ck)), 409)
            self.assertIn("All changes are paused", page)
            code, body, hd = self.act(dict(PRESS, **ck))
            self.assertEqual((code, hd["X-Frame-Options"]), (409, "DENY"))

    def test_safe_mode(self):
        self.go(**DIALOG)
        ck = self.set_password()
        self.svc.safe_mode = "the config was refused"
        try:
            page = self.framed(*self.act(dict(FRAME, **ck)), 503)
        finally:
            self.svc.safe_mode = None
        self.assertIn("Safe mode is on", page)

    def test_refused_press(self):
        self.go(**DIALOG)
        ck = self.set_password()
        # a framed confirm no person pressed: 403, said in the frame
        conf = sorted(S.CONFIRM_ACTS)[0]
        page = self.framed(*self.act(dict(FRAME, **ck, **{"Sec-Fetch-User": "?0"}),
                                     {"do": conf, "instance": "radarr", "confirmed": "1"}), 403)
        self.assertIn("This press was refused", page)

    def test_bad_request_and_too_many(self):
        self.go(**DIALOG)
        ck = self.set_password()
        for exc, want in ((ValueError("the form is too large"), 400), (None, 429)):
            if exc is None:
                p = mock.patch.object(S.Handler, "_press_gate", lambda s, path: s._send(429, "too many\n") or True)
            else:
                p = mock.patch.object(S.Handler, "_form", mock.Mock(side_effect=exc))
            with p:
                page = self.framed(*self.act(dict(FRAME, **ck)), want)
            self.assertIn("Too many presses" if want == 429 else "HTTP 400", page)

    def test_a_confirm_is_still_the_confirm(self):
        self.go(**DIALOG)
        ck = self.set_password()
        code, body, hd = self.act(dict(FRAME, **ck))
        self.assertEqual((code, hd["X-Frame-Options"]), (200, "SAMEORIGIN"))
        self.assertTrue(S.CONFIRM_PAGE_RX.search(body.decode()))
        self.assertNotIn("framed-away", body.decode())

    def test_off_nothing_changes(self):
        self.go()
        self.set_password()
        code, _, hd = self.act(dict(FRAME))
        self.assertEqual((code, hd["X-Frame-Options"]), (303, "DENY"))


if __name__ == "__main__":
    unittest.main()
