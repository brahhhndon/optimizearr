"""1.1.0 decision 7: the header's theme switch. A cookie for this browser only (oa_theme: dark, light or auto), set by
a same-origin POST to /ui/theme (THEME_POST) shaped like /ui/width; it never writes the config. The cookie's theme
wins over the config's for that browser; without it the page uses Settings' theme. With script off the switch is a
plain form that comes back to its page; with script on it is in JS_POSTS and answers JSON."""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

ROOT = os.path.dirname(HERE)


def html_theme(page):
    m = re.search(r"<html lang=en data-theme=(\w+)>", page)
    return m.group(1) if m else None


def switch(page):
    m = re.search(r"<form class=thm method=post action='/ui/theme'>.*?</form>", page)
    return m.group(0) if m else ""


class Unit(unittest.TestCase):
    def test_cookie_values_allowed_are_the_three(self):
        for t in ("dark", "light", "auto"):
            self.assertEqual(S.cookie_theme(f"a=b; oa_theme={t}; c=d"), t)
            self.assertEqual(S.cookie_theme(f"oa_theme={t}"), t)
        for bad in ("", None, "oa_theme=", "oa_theme=Dark", "oa_theme=blue", "oa_theme=dark2", "xoa_theme=dark",
                    "oa_theme=dark<script>", "oa_theme=lightx; a=b"):
            self.assertIsNone(S.cookie_theme(bad), bad)

    def test_the_cookie_is_this_browsers_only(self):
        c = S.theme_cookie("light")
        self.assertTrue(c.startswith("oa_theme=light; Path=/;"), c)
        for part in ("HttpOnly", "SameSite=Strict", "Max-Age=31536000"):
            self.assertIn(part, c)
        self.assertNotIn("Secure", c)
        self.assertIn("; Secure", S.theme_cookie("dark", https=True))

    def test_the_switch_goes_round_and_says_so_in_words(self):
        self.assertEqual(S.THEME_NEXT, {"dark": "light", "light": "auto", "auto": "dark"})
        h = S.theme_switch_html("dark", "/queue?lib=radarr")
        self.assertIn("name=theme value=light", h)
        self.assertIn("name=back value='/queue?lib=radarr'", h)
        self.assertIn("aria-label='Theme: dark. Switch to light (this browser only)'", h)
        self.assertIn("Switch to follow your browser", S.theme_switch_html("light"))
        self.assertIn("Theme: follows your browser. Switch to dark", S.theme_switch_html("auto"))
        self.assertIn("name=theme value=light", S.theme_switch_html("nonsense"))      # unknown counts as dark
        self.assertNotIn("<script", h)
        self.assertNotRegex(h, r"\son[a-z]+=")                                        # no inline handler

    def test_back_is_this_page_without_a_result(self):
        self.assertEqual(S.theme_back("/queue", "lib=radarr&msg=abc"), "/queue?lib=radarr")
        self.assertEqual(S.theme_back("/fix", "error=x&note=y"), "/fix")
        self.assertEqual(S.theme_back("/", ""), "/")
        for bad in ("//evil.example", "/login", "/\\evil", "https://evil.example/x"):
            self.assertEqual(S.theme_back(bad, ""), "/", bad)
        h = S.theme_switch_html("dark", "//evil.example")
        self.assertIn("name=back value='/'", h)

    def test_page_prefs_uses_the_cookie_over_the_config(self):
        page = S.page("Queue", "<p>x</p>")
        self.assertIn(S.THEME_SLOT, page)
        cfg_theme = html_theme(page)
        out = S.page_prefs_html(page, "oa_theme=light", back="/queue")
        self.assertEqual(html_theme(out), "light")
        self.assertIn(S.THEME_COLOR["light"], out)
        self.assertNotIn(S.THEME_SLOT, out)
        self.assertIn("name=theme value=auto", switch(out))
        plain = S.page_prefs_html(page, "", back="/queue")
        self.assertEqual(html_theme(plain), cfg_theme)
        self.assertEqual(html_theme(S.page_prefs_html(page, "oa_theme=purple")), cfg_theme)

    def test_route_shape(self):
        self.assertIn(S.THEME_POST, S.JS_POSTS)
        self.assertEqual(S.THEME_POST, "/ui/theme")
        for t in ("dark", "light", "auto"):
            self.assertEqual(S.script_form_refusal(S.THEME_POST, {"theme": t}), "")
        for bad in ({}, {"theme": "blue"}, {"theme": ""}, {"theme": "DARK"}):
            self.assertTrue(S.script_form_refusal(S.THEME_POST, bad), bad)
        # its own module sends it, not the generic in-place handler
        body = S.theme_switch_html("dark", "/")
        self.assertNotIn("data-inplace", S.inplace_forms(body))
        self.assertEqual(S.RECHECK_POSTS[S.THEME_POST][0], ())

    def test_both_lists_and_the_module(self):
        net = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "net.mjs"))
        self.assertIn('"/ui/theme",', net)
        mod = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "quick-theme.mjs"))
        self.assertIn(f'export const THEME_PATH = "{S.THEME_POST}";', mod)
        self.assertIn("lib/quick-theme.mjs", S.JS_FILES)
        self.assertIn('import "./lib/quick-theme.mjs";', _testenv.read(os.path.join(ROOT, "ui", "js", "app.mjs")))

    def test_the_icons_and_the_phone_rule(self):
        for t in ("dark", "light", "auto"):
            self.assertTrue(S.ui_icon_svg(f"theme-{t}"), t)
        self.assertIn("header.top .hl form.thm>button.thm{--ic:url(/ui/theme-dark.svg)}", S.CSS)          # the default
        for t in ("light", "auto"):
            self.assertIn(f"html[data-theme={t}] header.top .hl form.thm>button.thm{{--ic:url(/ui/theme-{t}.svg)}}", S.CSS)
        self.assertIn("@media (max-width:760px){header.top .hl form.thm{display:none}}", S.CSS)


class Route(VR.Base):
    FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}

    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()

    def post(self, form, **h):
        return self.req("POST", S.THEME_POST, dict(self.html(self.ck), **h), form)

    def test_only_the_three_values_set_the_cookie(self):
        for t in ("dark", "light", "auto"):
            code, _, h = self.post({"theme": t, "back": "/queue"})
            self.assertEqual(code, 303, t)
            self.assertEqual(h["Set-Cookie"], S.theme_cookie(t))
        for bad in ("blue", "", "DARK", "dark\r\nSet-Cookie: a=b", "%0d%0a", "light; x=y"):
            code, _, h = self.post({"theme": bad})
            self.assertEqual(code, 400, repr(bad))
            self.assertNotIn("Set-Cookie", h, repr(bad))
        self.assertEqual(self.post({})[0], 400)

    def test_js_off_comes_back_to_the_same_page(self):
        code, _, h = self.post({"theme": "light", "back": "/queue?lib=radarr"})
        self.assertEqual(code, 303)
        self.assertEqual(h["Location"], "/queue?lib=radarr")
        for bad in ("//evil.example/x", "https://evil.example/", "/login", "", "\\\\evil"):
            code, _, h = self.post({"theme": "light", "back": bad})
            self.assertEqual(code, 303, bad)
            self.assertEqual(h["Location"], "/", bad)

    def test_script_gets_json(self):
        js = dict(self.FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})
        code, body, h = self.post({"theme": "auto"}, **js)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["theme"], "auto")
        self.assertEqual(h["Set-Cookie"], S.theme_cookie("auto"))
        code, _, h = self.post({"theme": "blue"}, **js)
        self.assertEqual(code, 403)                                          # the in-place shape is refused
        self.assertNotIn("Set-Cookie", h)
        code, _, h = self.post({"theme": "dark", "confirmed": "1"}, **js)
        self.assertEqual(code, 403)                                          # script never confirms
        self.assertNotIn("Set-Cookie", h)

    def test_never_writes_the_config(self):
        before = _testenv.read(self.cpath)
        self.post({"theme": "light"})
        self.assertEqual(_testenv.read(self.cpath), before)
        self.assertNotEqual(self.svc.ui_theme(), "light")

    def test_needs_the_same_origin_and_a_login(self):
        code, _, h = self.req("POST", S.THEME_POST, {}, {"theme": "light"})
        self.assertIn(code, (302, 303, 401, 403))
        self.assertNotIn("oa_theme=light", h.get("Set-Cookie", ""))
        code, _, h = self.req("POST", S.THEME_POST, dict(self.html(self.ck), Origin="http://evil.example"),
                              {"theme": "light"})
        self.assertEqual(code, 403)
        self.assertNotIn("oa_theme", h.get("Set-Cookie", ""))

    def test_page_uses_the_cookie_theme(self):
        page = self.req("GET", "/queue", self.html(self.ck))[1].decode()
        self.assertEqual(html_theme(page), "dark")                          # the config's (the default)
        self.assertIn("name=theme value=light", switch(page))
        self.assertIn("name=back value='/queue'", switch(page))
        ck = {"Cookie": self.ck["Cookie"] + "; oa_theme=light"}
        page = self.req("GET", "/queue?lib=radarr&msg=0123456789ab", self.html(ck))[1].decode()
        self.assertEqual(html_theme(page), "light")
        self.assertIn(S.THEME_COLOR["light"], page)
        self.assertIn("name=theme value=auto", switch(page))
        self.assertIn("name=back value='/queue?lib=radarr'", switch(page))
        bad = {"Cookie": self.ck["Cookie"] + "; oa_theme=neon"}
        self.assertEqual(html_theme(self.req("GET", "/queue", self.html(bad))[1].decode()), "dark")


class ConfigTheme(VR.Base):
    def test_config_theme_is_used_without_the_cookie(self):
        self.go(ui_theme="light")
        ck = self.set_password()
        page = self.req("GET", "/fix", self.html(ck))[1].decode()
        self.assertEqual(html_theme(page), "light")
        self.assertIn("name=theme value=auto", switch(page))
        dark = {"Cookie": ck["Cookie"] + "; oa_theme=dark"}
        self.assertEqual(html_theme(self.req("GET", "/fix", self.html(dark))[1].decode()), "dark")
        # a confirm page (no script) still has the switch and the cookie's theme
        code, body, _ = self.req("POST", "/logout", self.html(dark), {})
        self.assertEqual(code, 200)
        self.assertEqual(html_theme(body.decode()), "dark")
        # it comes back to the page the confirm stands for, never to the POST route itself
        self.assertIn("name=back value='/settings'", switch(body.decode()))
        self.assertNotIn("value='/logout'", switch(body.decode()))

    def test_login_page_follows_the_cookie(self):
        self.go(ui_theme="light")
        self.set_password()
        page = self.req("GET", "/login", {"Cookie": "oa_theme=auto", "Accept": "text/html"})[1].decode()
        self.assertEqual(html_theme(page), "auto")
        self.assertNotIn("class=thm", page)                                 # a bare page has no header


if __name__ == "__main__":
    unittest.main()
