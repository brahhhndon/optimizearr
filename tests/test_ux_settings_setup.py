"""Settings and setup: the stylesheet as one cached file (CSP style-src 'self', still no script source),
gzip, Keys and Login as two tabs (the support bundle on About), Start the jobs on a first-start config, the
Connection section on General, key fields beside each integration and in the wizard (the Keys gate itself), the
wizard's Read only start, and the login's way back to the page asked for. Offline; made-up names only.
Run: python3 -m unittest tests.test_ux_settings_setup -v"""
import gzip, io, json, os, re, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_page_auth as PA  # noqa: E402
import test_settings_config as SC  # noqa: E402

CSS_LINK = re.compile(r"<link rel=stylesheet href='(/ui/site\.[0-9a-f]{12}\.css)'>")


class Stylesheet(PA.Base):
    def test_one_cached_file_and_a_policy_with_no_script(self):
        self.start()
        ck = self.set_password()
        code, body, h = self.req("GET", "/settings", self.html(ck))
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertNotIn("<style>", page.split("</head>")[0])            # the sheet is not inlined any more
        href = CSS_LINK.search(page).group(1)
        csp = h["Content-Security-Policy"]
        self.assertIn("style-src 'self' 'unsafe-inline'", csp)
        self.assertIn("default-src 'none'", csp)
        # 1.1.0: script-src only where the head loads the page script, and then 'self' alone (tests/test_page_script.py)
        self.assertEqual(csp, S.CSP_SCRIPT if S.script_html() in page else S.CSP)
        code, sheet, sh = self.req("GET", href)                            # before any login: it is public
        self.assertEqual((code, sh["Content-Type"]), (200, "text/css; charset=utf-8"))
        self.assertIn("immutable", sh["Cache-Control"])
        self.assertIn("max-age=31536000", sh["Cache-Control"])
        self.assertEqual(sheet, S.css_bytes()[0])
        self.assertEqual(self.req("GET", href, {"If-None-Match": sh["ETag"]})[0], 304)
        for bad in ("/ui/site.000000000000.css", "/ui/site.css", "/ui/site.../x.css", href[:-4] + "0.css"):
            self.assertEqual(self.req("GET", bad)[0], 404, bad)

    def test_gzip_only_when_asked(self):
        self.start()
        href = S.css_href()
        plain = self.req("GET", href)
        self.assertNotIn("Content-Encoding", plain[2])
        code, body, h = self.req("GET", href, {"Accept-Encoding": "br, gzip;q=0.8"})
        self.assertEqual((code, h["Content-Encoding"]), (200, "gzip"))
        self.assertEqual(gzip.decompress(body), plain[1])
        self.assertLess(len(body), len(plain[1]) // 3)
        self.assertIn("Accept-Encoding", h["Vary"])
        self.assertNotEqual(h["ETag"], plain[2]["ETag"])                   # the two bodies have their own tags
        self.assertEqual(self.req("GET", href, {"Accept-Encoding": "gzip", "If-None-Match": h["ETag"]})[0], 304)
        small = self.req("GET", "/healthz", {"Accept-Encoding": "gzip"})  # a few bytes: sent as they are
        self.assertNotIn("Content-Encoding", small[2])


class KeysAndLogin(SC.Base):
    def test_two_tabs_and_the_bundle_on_about(self):
        keys = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()
        login = self.req("GET", "/settings?tab=login", self.html(self.ck))[1].decode()
        self.assertIn("<title>Keys · Settings · Optimizearr</title>", keys)
        self.assertNotIn("Change password", keys)
        self.assertNotIn("Download support bundle", keys)
        self.assertIn("Change password", login)
        self.assertIn("action='/logout'", login)
        self.assertIn("Viewer login", login)
        self.assertNotIn("action='/settings/key'", login)
        about = self.req("GET", "/system/about", self.html(self.ck))[1].decode()
        self.assertIn("id=support", about)
        self.assertIn(f"action='{S.BUNDLE_POST}'", about)
        self.assertIn("<a href='#support'>", about)
        old = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()   # an old ?tab=keys link: Keys
        self.assertIn("<title>Keys · Settings · Optimizearr</title>", old)
        self.assertIn("href='/settings?tab=login'", old)                         # with the way to what moved

    def test_no_password_yet_opens_on_login(self):
        out = S.render_settings([], None)
        self.assertIn("<title>Login · Settings · Optimizearr</title>", out)
        self.assertIn("Setup code", out)
        self.assertIn("href='/settings?tab=login'", S.render_settings([], None, tab="keys"))
        self.assertIn("Offered once the page has a login", S.support_bundle_html(False))

    def test_a_key_lands_on_its_row(self):
        rows = [{"env": "CLEANTREE_KEY", "kind": "seerr", "labels": ["Seerr API key"], "urls": ["http://s"],
                 "state": "unset"}]
        out = S.render_settings(rows, "password", tab="keys")
        self.assertIn("<tr id='key-CLEANTREE_KEY'>", out)
        with mock.patch.object(S.Service, "save_key"), \
                mock.patch.object(S.Service, "test_key", return_value=(True, ["ok"])):
            code, _, h = self.req("POST", "/settings/key", self.html(self.ck),
                                  {"env": "CLEANTREE_KEY", "value": "x" * 12})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/settings?tab=keys&msg="))   # 1.0.5: Settings opens on Libraries
        self.assertTrue(h["Location"].endswith("#key-CLEANTREE_KEY"))


class InlineKeys(unittest.TestCase):
    ROWS = [{"env": "CLEANTREE_SEERR", "kind": "seerr", "labels": ["Seerr API key"], "urls": ["http://s"],
             "state": "unset"}]

    def test_card_field_posts_to_the_keys_gate_with_only_env_and_value(self):
        card = S._integration_card("seerr", {"url": "http://s", "api_key_env": "CLEANTREE_SEERR"}, None, None,
                                   keys=self.ROWS)
        forms = re.findall(r"<form class='inline keyform'.*?</form>", card)
        self.assertEqual(len(forms), 1)
        self.assertIn("action='/settings/key'", forms[0])
        self.assertEqual(sorted(re.findall(r"name=(\w+)", forms[0])), ["card", "env", "value"])
        self.assertIn("name=card value='seerr'", forms[0])          # only where the answer goes back (3.F8)
        self.assertIn("type=password name=value autocomplete=off", forms[0])
        self.assertNotIn("value='x", forms[0])                              # never a saved value
        self.assertNotIn("keyform", S._integration_card("seerr", None, None, None))

    def test_view_carries_the_rows_and_the_wizard_lists_them(self):
        v = {"blocks": {"seerr": {"url": "http://s"}}, "key_rows": self.ROWS}
        self.assertIn("name=env value='CLEANTREE_SEERR'", S.render_integration_forms(v))
        step = S.render_wizard(5, {}, {"auth": True, "cfg": {"connection": {"method": "local"},
                                                             "seerr": {"url": "http://s"}},
                                       "key_rows": self.ROWS})
        # an app in the config: its key field is in its own row, in the step's form (one form, nothing nested)
        row = step[step.index("<tr id='app-seerr'>"):]
        row = row[:row.index("</tr>")]
        # Round 26 J3: its address as text; Connected only once its key is saved (here it isn't)
        self.assertIn("<span class=kl>Address</span> <input name='appurl~seerr' value='http://s'", row)   # 1.0.5
        self.assertNotIn("Connected", row)
        self.assertIn("name='cfgkey~CLEANTREE_SEERR'", row)
        self.assertLess(step.index("cfgkey~CLEANTREE_SEERR"), step.index("</form>", step.index("name=step value=5")))
        self.assertNotIn("keyform", step)


class StartTheJobs(SC.Base):
    def test_banner_and_no_pre_ticked_box(self):
        c = self.file()
        c["_seeded_by"] = "first start"
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.tick()
        body = self.req("GET", "/settings?tab=libraries", self.html(self.ck))[1].decode()
        self.assertIn("id=start-jobs", body)
        self.assertIn("name=section value=start_jobs", body)
        self.assertNotIn("seeded_done", body)
        self.assertLess(body.index("id=start-jobs"), body.index("<h2>Libraries</h2>"))
        self.save({"section": "start_jobs"})
        self.assertNotIn("_seeded_by", self.file())
        self.svc.tick()
        self.assertNotIn("id=start-jobs", self.req("GET", "/settings?tab=libraries", self.html(self.ck))[1].decode())

    def test_setup_points_to_it(self):
        # no Start the jobs on the page (not seeded): Setup names the wizard's steps instead
        self.assertNotIn("press Start the jobs", json.dumps(self.svc.status().get("checklist")))
        self.assertIn("setup wizard steps 3 and 4", json.dumps(self.svc.status().get("checklist")))
        c = self.file()
        c["_seeded_by"] = "first start"
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.tick()
        self.assertIn("press Start the jobs", json.dumps(self.svc.status().get("checklist")))


class Connection(SC.Base):
    def test_save_local_then_static(self):
        body = self.req("GET", "/settings?tab=general", self.html(self.ck))[1].decode()
        self.assertIn("<section id=connection>", body)
        appdata = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, appdata, True)
        os.makedirs(os.path.join(appdata, "radarr"))
        open(os.path.join(appdata, "radarr", "config.xml"), "w").close()
        # a local connection needs its server address and a folder that holds an app's config.xml
        for bad in ({"conn_appdata": appdata, "conn_host": ""}, {"conn_appdata": "/no/such/appdata",
                                                                 "conn_host": "10.0.0.5"}):
            h = self.save(dict(bad, section="connection", conn_method="local"))[2]
            self.assertIn("error=", h.get("Location", ""), bad)
        code, _, h = self.save({"section": "connection", "conn_method": "local", "conn_appdata": appdata,
                                "conn_host": "10.0.0.5"})
        self.assertNotIn("error=", h.get("Location", ""))
        con = self.file()["connection"]
        self.assertEqual((con["method"], con["appdata"], con["host"]), ("local", appdata, "10.0.0.5"))
        self.assertTrue(os.listdir(os.path.join(self.svc.state_dir, "config-backups")))   # the old file is kept
        # back to Static stops the cache, mover and parity checks: refused without the danger confirm's tick
        h = self.save({"section": "connection", "conn_method": "static"})[2]
        self.assertIn("error=", h.get("Location", ""))
        self.assertEqual(self.file()["connection"]["method"], "local")
        self.save({"section": "connection", "conn_method": "static", "understood": "1"})
        self.assertEqual(self.file()["connection"]["method"], "static")
        self.assertEqual(self.file()["connection"]["appdata"], appdata)                 # the rest of it stays
        for bad in ({"conn_method": "ssh"}, {"conn_method": "local"},
                    {"conn_method": "local", "conn_appdata": "appdata"},
                    {"conn_method": "local", "conn_appdata": "/a/../etc"},
                    {"conn_method": "local", "conn_appdata": "/a", "conn_host": "bad host!"}):
            h = self.save(dict(bad, section="connection"))[2]
            self.assertIn("error=", h.get("Location", ""), bad)
        self.assertEqual(self.file()["connection"]["method"], "static")

    def test_the_static_notes_link_to_it(self):
        self.assertIn("href='/settings?tab=general#connection'", S.conn_static_html("apps", "x", unraid=True))
        # no appdata share mounted (a Compose install): no link to a setting that doesn't apply, Unraid last
        self.assertNotIn("#connection'", S.conn_static_html("apps", "Type the address", unraid=False))
        self.assertTrue(S.conn_static_html("apps", "type the address", unraid=False).startswith("Type the address"))
        self.assertNotIn("README", S.CONN_STATIC_WHY)
        with mock.patch.object(S.os.path, "isdir", return_value=True):         # Unraid's appdata share mounted
            self.assertIn("#connection", S.render_detect_bar({"static": True}))


class Wizard(unittest.TestCase):
    def test_keep_is_a_note_not_a_choice(self):
        out = S._wiz_taste({}, {"cfg": {}})
        self.assertNotRegex(out, r"name=(?!preset\b)\w+ value=keep")   # 1.1.1: the Keep big x264 preset is a preset
        self.assertIn("press <b>Stage: Keep this copy</b> on that title", out)
        self.assertNotIn("Stage: Keep this copy or Lossless", out)             # no Lossless stage exists
        self.assertIn("href='/upgrades'", out)

    def test_seeded_config_starts_read_only(self):
        cfg = {"_seeded_by": "first start", "connection": {"method": "local"}, "ladders": {"standard": {}},
               "instances": {"cleantree": {"app": "radarr", "mode": "tiered", "ladder": "standard"}}}
        out = S._wiz_taste({}, {"cfg": cfg})
        self.assertRegex(out, r"name='mode~cleantree' value=protect checked")
        self.assertNotRegex(out, r"value=tiered checked")

    def test_generic_seed_is_read_only(self):
        tmp = tempfile.mkdtemp()
        p = os.path.join(tmp, "config", "instances.json")
        with redirect_stdout(io.StringIO()):
            S.seed_config(p, os.path.join(tmp, "no-appdata"))
        with open(p) as fh:
            c = json.load(fh)
        self.assertTrue(c["instances"])
        self.assertEqual({i["mode"] for i in c["instances"].values()}, {"protect"})


class LoginNext(PA.Base):
    def test_the_validator(self):
        for good in ("/fix", "/queue?lib=cleantree&page=2", "/settings?tab=login"):
            self.assertEqual(S.login_next(good), good)
        for bad in ("//evil.example", "/\\evil", "https://evil.example/", "evil", "/login", "/logout?x=1",
                    "/a//b", "/%2fevil", "/%5cevil", "/x\n", "/x#y", "", None, "/" + "a" * 600):
            self.assertIsNone(S.login_next(bad), bad)

    def test_back_to_the_page_asked_for(self):
        self.start()
        self.set_password()
        code, _, h = self.req("GET", "/queue?lib=cleantree", {"Accept": "text/html"})
        self.assertEqual((code, h["Location"]), (303, "/login?next=/queue%3Flib%3Dcleantree"))
        login = self.req("GET", h["Location"] + "&r=1", {"Accept": "text/html"})[1].decode()
        self.assertIn("<input type=hidden name=next value='/queue?lib=cleantree'>", login)
        code, _, h = self.req("POST", "/login", self.html(), {"token": PA.PW, "next": "/queue?lib=cleantree"})
        self.assertEqual((code, h["Location"]), (303, "/queue?lib=cleantree"))
        code, _, h = self.req("POST", "/login", self.html(), {"token": PA.PW, "next": "//evil.example/"})
        self.assertEqual((code, h["Location"]), (303, "/"))
        self.assertEqual(self.req("GET", "/", {"Accept": "text/html"})[2]["Location"], "/login")

    def test_wrong_password_and_too_many(self):
        self.start()
        self.set_password()
        code, body, _ = self.req("POST", "/login", self.html(), {"token": "not-it-at-all", "next": "/fix"})
        page = body.decode()
        self.assertEqual(code, 401)
        self.assertIn("That password isn&#x27;t right", page)
        self.assertIn("<details class=lost open>", page)
        self.assertIn("name=next value='/fix'", page)
        with mock.patch.object(S.Handler, "_login_check", return_value=None):
            code, body, h = self.req("POST", "/login", self.html(), {"token": "x"})
            self.assertEqual((code, h["Retry-After"]), (429, "5"))
            self.assertIn("Too many login attempts", body.decode())
            self.assertIn("<form method=post action='/login'>", body.decode())       # framed, with the form
            code, body, _ = self.req("POST", "/login", self.origin, {"token": "x"})   # a script: plain text
            self.assertEqual(code, 429)
            self.assertIn(b"too many login attempts", body)


class SettingsTabOrder(unittest.TestCase):
    """1.0.5: the tabs in setting-up order; Settings opens on Libraries"""

    def test_order_and_landing(self):
        self.assertEqual([t for t, _ in S.SETTINGS_TABS], ["libraries", "integrations", "keys", "rules", "schedule",
                                                         "notifications", "login", "general", "import"])
        self.assertEqual(S.settings_form_back({}, None), "/settings?tab=libraries")
        self.assertEqual(S.settings_form_back({}, "keys"), "/settings?tab=keys")


if __name__ == "__main__":
    unittest.main()
