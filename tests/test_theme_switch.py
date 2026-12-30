"""1.1.0 decision 7: the header's theme switch. A cookie for this browser only (oa_theme: dark, light or auto), set by
a same-origin POST to /ui/theme (THEME_POST) shaped like /ui/width; it never writes the config. The cookie's theme
wins over the config's for that browser; without it the page uses Settings' theme. With script off the switch is a
plain form that comes back to its page; with script on it is in JS_POSTS and answers JSON.
The owner's answers of 2026-12-18: a fourth step, "Use Settings' theme", clears the cookie; the switch shows on
phones; a read-only viewer may use it and Full width (its own cookie only); and its way back never carries a query
the page refused."""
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

    def test_settings_clears_the_cookie(self):
        c = S.theme_cookie("settings")
        self.assertTrue(c.startswith("oa_theme=; Path=/;"), c)
        self.assertIn("Max-Age=0", c)
        self.assertIn("; Secure", S.theme_cookie("settings", https=True))
        self.assertIsNone(S.cookie_theme("oa_theme=settings"))           # never a value the page reads

    def test_the_cookie_is_this_browsers_only(self):
        c = S.theme_cookie("light")
        self.assertTrue(c.startswith("oa_theme=light; Path=/;"), c)
        for part in ("HttpOnly", "SameSite=Strict", "Max-Age=31536000"):
            self.assertIn(part, c)
        self.assertNotIn("Secure", c)
        self.assertIn("; Secure", S.theme_cookie("dark", https=True))

    def test_the_switch_goes_round_and_says_so_in_words(self):
        self.assertEqual(S.THEME_NEXT, {"dark": "light", "light": "auto", "auto": "settings", "settings": "dark"})
        h = S.theme_switch_html("dark", "/queue?lib=radarr")
        self.assertIn("name=theme value=light data-now=dark", h)
        self.assertIn("name=back value='/queue?lib=radarr'", h)
        self.assertIn("aria-label='Theme: dark. Switch to light (this browser only)'", h)
        self.assertIn("Switch to follow your browser", S.theme_switch_html("light"))
        auto = S.theme_switch_html("auto")
        self.assertIn("name=theme value=settings data-now=auto", auto)
        self.assertIn("Theme: follows your browser. Switch to Settings&#x27; theme (this browser only)", auto)
        st = S.theme_switch_html("settings")
        self.assertIn("name=theme value=dark data-now=settings", st)
        self.assertIn("aria-label='Theme: Settings&#x27; theme. Switch to dark (this browser only)'", st)
        # unknown counts as no choice (Settings' theme)
        self.assertIn("name=theme value=dark data-now=settings", S.theme_switch_html("nonsense"))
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

    def test_back_never_carries_a_refused_query(self):
        # a value with a step up, a slash or a control character: the path alone (the page refused it)
        for q in ("job=../../etc/passwd", "job=..", "job=a/b", "job=a%5Cb", "job=%00x", "lib=radarr&job=../x",
                  "x/y=1", "job=%2e%2e%2fetc"):
            self.assertEqual(S.theme_back("/system/logs", q), "/system/logs", q)
        # an error page or a refusal: Status, never the address it refused
        self.assertEqual(S.theme_back("/system/logs", "job=audit", ok=False), "/")
        self.assertEqual(S.theme_back("/title", "lib=radarr&id=9", False), "/")
        # ordinary ways back keep their query
        for path, q, want in (("/tiers/organize", "lib=radarr", "/tiers/organize?lib=radarr"),
                              ("/fix", "tab=storage", "/fix?tab=storage"),
                              ("/system/logs", "job=audit", "/system/logs?job=audit"),
                              ("/fix", "area=storage&sort=what&page=2", "/fix?area=storage&sort=what&page=2"),
                              ("/find", "q=The Matrix 1999", "/find?q=The+Matrix+1999"),
                              ("/settings", "tab=general&msg=0123", "/settings?tab=general")):
            self.assertEqual(S.theme_back(path, q), want, (path, q))
    def test_page_prefs_uses_the_cookie_over_the_config(self):
        page = S.page("Queue", "<p>x</p>")
        self.assertIn(S.THEME_SLOT, page)
        cfg_theme = html_theme(page)
        out = S.page_prefs_html(page, "oa_theme=light", back="/queue")
        self.assertEqual(html_theme(out), "light")
        self.assertIn(S.THEME_COLOR["light"], out)
        self.assertNotIn(S.THEME_SLOT, out)
        self.assertIn("name=theme value=auto data-now=light", switch(out))
        plain = S.page_prefs_html(page, "", back="/queue")
        self.assertEqual(html_theme(plain), cfg_theme)
        self.assertIn("name=theme value=light data-now=settings data-settings=dark", switch(plain))      # no cookie: Settings' theme
        # the config's own theme with the same cookie value still shows the cookie's choice on the switch
        self.assertIn("data-now=dark", switch(S.page_prefs_html(page, "oa_theme=dark")))
        self.assertEqual(html_theme(S.page_prefs_html(page, "oa_theme=purple")), cfg_theme)

    def test_route_shape(self):
        self.assertIn(S.THEME_POST, S.JS_POSTS)
        self.assertEqual(S.THEME_POST, "/ui/theme")
        for t in ("dark", "light", "auto", "settings"):
            self.assertEqual(S.script_form_refusal(S.THEME_POST, {"theme": t}), "")
        for bad in ({}, {"theme": "blue"}, {"theme": ""}, {"theme": "DARK"}, {"theme": "Settings"}):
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
        for t in ("dark", "light", "auto", "settings"):
            self.assertTrue(S.ui_icon_svg(f"theme-{t}"), t)
        # the icon is the switch's own state (data-now), not the page's theme: Settings' theme has its own
        self.assertIn("header.top .hl form.thm>button.thm{--ic:url(/ui/theme-settings.svg)}", S.CSS)      # the default
        for t in ("dark", "light", "auto"):
            self.assertIn(f"header.top .hl form.thm>button.thm[data-now={t}]{{--ic:url(/ui/theme-{t}.svg)}}", S.CSS)
        # shown on phones (the owner's answer of 2026-12-18): no rule hides it, and its tap target stays 40 px
        self.assertNotRegex(S.CSS, r"form\.thm\{display:none\}")
        self.assertNotRegex(S.CSS, r"button\.thm\{[^}]*display:none")
        self.assertIn("header.top .hl form.thm>button.thm{display:flex;width:40px;height:40px;", S.CSS)
        css = _testenv.read(os.path.join(ROOT, "ui", "css", "20-header-theme.css"))
        phone = re.findall(r"@media \(max-width:47.5em\)\{(.*)\}", css)
        self.assertTrue(phone)
        for rule in phone:
            self.assertNotIn("display:none", rule)
            self.assertNotRegex(rule, r"button\.thm\{[^}]*(width|height):(?:[0-3]?\d)px")


class Route(VR.Base):
    FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}

    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()

    def post(self, form, **h):
        return self.req("POST", S.THEME_POST, dict(self.html(self.ck), **h), form)

    def test_only_the_four_values_set_the_cookie(self):
        for t in ("dark", "light", "auto", "settings"):
            code, _, h = self.post({"theme": t, "back": "/queue"})
            self.assertEqual(code, 303, t)
            self.assertEqual(h["Set-Cookie"], S.theme_cookie(t))
        self.assertIn("Max-Age=0", self.post({"theme": "settings"})[2]["Set-Cookie"])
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
        self.assertEqual(json.loads(body)["now"], "auto")
        # Settings' theme: the cookie cleared, and the page told which theme Settings has
        code, body, h = self.post({"theme": "settings"}, **js)
        self.assertEqual(code, 200)
        a = json.loads(body)
        self.assertEqual((a["theme"], a["now"]), (self.svc.ui_theme(), "settings"))
        self.assertIn("Max-Age=0", h["Set-Cookie"])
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
        self.assertIn("name=theme value=light data-now=settings data-settings=dark", switch(page))
        self.assertIn("name=back value='/queue'", switch(page))
        ck = {"Cookie": self.ck["Cookie"] + "; oa_theme=light"}
        page = self.req("GET", "/queue?lib=radarr&msg=0123456789ab", self.html(ck))[1].decode()
        self.assertEqual(html_theme(page), "light")
        self.assertIn(S.THEME_COLOR["light"], page)
        self.assertIn("name=theme value=auto", switch(page))
        # the form carries the path only: nothing from the request's query is written into the page
        self.assertIn("name=back value='/queue'", switch(page))
        self.assertNotIn("lib=radarr", switch(page))
        bad = {"Cookie": self.ck["Cookie"] + "; oa_theme=neon"}
        self.assertEqual(html_theme(self.req("GET", "/queue", self.html(bad))[1].decode()), "dark")


class BackRoute(VR.Base):
    def test_a_refused_query_never_comes_back_in_the_page(self):
        self.go()
        ck = self.set_password()
        page = self.req("GET", "/system/logs?job=../../etc/passwd", self.html(ck))[1].decode()
        self.assertIn("name=back value='/system/logs'", switch(page))
        self.assertNotIn("passwd", page.split("<footer>")[0].split("</nav>")[1])
        page = self.req("GET", "/system/logs?job=audit", self.html(ck))[1].decode()
        self.assertIn("name=back value='/system/logs'", switch(page))
        # the query comes back from the same-origin Referer, with a result's msg dropped
        me = f"http://127.0.0.1:{self.port}"
        same = dict(self.html(ck), Referer=f"{me}/system/logs?job=audit&msg=0123456789ab")
        code, _, h = self.req("POST", S.THEME_POST, same, {"theme": "light", "back": "/system/logs"})
        self.assertEqual((code, h["Location"]), (303, "/system/logs?job=audit"))
        # another host's Referer, another path's, or a bad value: the path alone
        for ref in ("http://elsewhere.example.net/system/logs?job=audit", f"{me}/queue?lib=radarr",
                    f"{me}/system/logs?job=../../etc/passwd"):
            code, _, h = self.req("POST", S.THEME_POST, dict(self.html(ck), Referer=ref),
                                  {"theme": "light", "back": "/system/logs"})
            self.assertEqual((code, h["Location"]), (303, "/system/logs"), ref)
        # a page that isn't there: back to Status, never its own address
        code, body, _ = self.req("GET", "/no-such-page?x=1", self.html(ck))
        self.assertEqual(code, 404)
        if "class=thm" in body.decode():
            self.assertIn("name=back value='/'", switch(body.decode()))


class ViewerOwn(VR.Base):
    """the owner's answer of 2026-12-18: a read-only viewer may set its own browser's theme and Full width"""
    def setUp(self):
        super().setUp()
        self.go()
        self.vck = self.viewer_login(self.set_password())

    def test_viewer_pages_keep_the_switch(self):
        page = self.req("GET", "/queue", self.html(self.vck))[1].decode()
        self.assertIn("Viewer login", page)
        self.assertIn("name=back value='/queue'", switch(page))
        posts = re.findall(r"<form\b[^>]*method=post[^>]*action='([^']*)'", page)
        self.assertEqual(set(posts), {"/logout", S.THEME_POST, S.WIDTH_POST})      # its own cookies only (A7)

    def test_viewer_sets_its_own_theme_and_width(self):
        before = _testenv.read(self.cpath)
        code, _, h = self.req("POST", S.THEME_POST, self.html(self.vck), {"theme": "light", "back": "/queue"})
        self.assertEqual(code, 303)
        self.assertEqual(h["Location"], "/queue")
        self.assertEqual(h["Set-Cookie"], S.theme_cookie("light"))
        js = dict(Route.FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})
        code, body, h = self.req("POST", S.WIDTH_POST, dict(self.html(self.vck), **js), {"width": "full"})
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(body)["width"], "full")
        self.assertIn("oa_wide=1", h["Set-Cookie"])
        code, body, h = self.req("POST", S.THEME_POST, dict(self.html(self.vck), **js), {"theme": "settings"})
        self.assertEqual(code, 200)
        self.assertIn("Max-Age=0", h["Set-Cookie"])
        self.assertEqual(_testenv.read(self.cpath), before)

    def test_viewer_keeps_every_other_check(self):
        # a bad value, another site, a script's confirm or wrong shape: refused, no cookie
        code, _, h = self.req("POST", S.THEME_POST, self.html(self.vck), {"theme": "neon"})
        self.assertEqual(code, 400)
        self.assertNotIn("Set-Cookie", h)
        code, _, h = self.req("POST", S.THEME_POST, dict(self.html(self.vck), Origin="http://evil.example"),
                              {"theme": "light"})
        self.assertEqual(code, 403)
        self.assertNotIn("oa_theme", h.get("Set-Cookie", ""))
        js = dict(Route.FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})
        for form in ({"theme": "light", "confirmed": "1"}, {"theme": "blue"}):
            code, _, h = self.req("POST", S.THEME_POST, dict(self.html(self.vck), **js), form)
            self.assertEqual(code, 403, form)
            self.assertNotIn("oa_theme", h.get("Set-Cookie", ""))
        # nothing else opens up for a viewer
        for p, f in (("/jobs/run", {"job": "audit"}), (S.CONFIG_POST, {"section": "general"}),
                     ("/fix/ignore", {"id": "x", "days": "30"})):
            self.assertEqual(self.req("POST", p, self.html(self.vck), f)[0], 403, p)

    def test_safe_mode_refuses_it_as_for_the_owner(self):
        self.svc.safe_mode = "test"
        code, _, h = self.req("POST", S.THEME_POST, self.html(self.vck), {"theme": "light"})
        self.assertEqual(code, 503)
        self.assertNotIn("oa_theme", h.get("Set-Cookie", ""))


class ConfigTheme(VR.Base):
    def test_config_theme_is_used_without_the_cookie(self):
        self.go(ui_theme="light")
        ck = self.set_password()
        page = self.req("GET", "/fix", self.html(ck))[1].decode()
        self.assertEqual(html_theme(page), "light")
        self.assertIn("name=theme value=dark data-now=settings data-settings=light", switch(page))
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
        page = self.req("GET", "/login?r=1", {"Cookie": "oa_theme=auto", "Accept": "text/html"})[1].decode()
        self.assertEqual(html_theme(page), "auto")
        self.assertNotIn("class=thm", page)                                 # a bare page has no header


class SkipSameLook(unittest.TestCase):
    """the owner's answer of 2026-12-18: every press changes the page, so a step showing the same theme is skipped"""

    def test_next_skips_a_step_that_looks_the_same(self):
        self.assertEqual(S.theme_next("settings", "dark"), "light")
        self.assertEqual(S.theme_next("settings", "light"), "dark")
        self.assertEqual(S.theme_next("auto", "auto"), "dark")
        self.assertEqual(S.theme_next("dark", "dark"), "light")
        self.assertEqual(S.theme_next("light", "dark"), "auto")
        self.assertEqual(S.theme_next("settings"), "dark")      # Settings' theme unknown: the plain cycle

    def test_the_button_carries_the_skip_and_settings_theme(self):
        h = S.theme_switch_html("settings", "/", "dark")
        self.assertIn("value=light", h)
        self.assertIn("data-settings=dark", h)
        self.assertIn("Switch to light", h)


if __name__ == "__main__":
    unittest.main()
