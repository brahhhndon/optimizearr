"""Extras: the page under a URL base, CSV/JSON exports, the Apprise pointer and the opt-in
new-release check. Offline.
Run: python3 -m unittest tests.test_url_base_exports -v"""
import re, datetime, io, json, os, sys, unittest, urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402


# ---------------------------------------------------------------- service.url_base
class UrlBaseConfig(unittest.TestCase):
    def test_values(self):
        self.assertEqual(S.service_config({})["url_base"], "")
        self.assertEqual(S.service_config({"service": {"url_base": "/optimizearr"}})["url_base"], "/optimizearr")
        self.assertEqual(S.service_config({"service": {"url_base": "/a/b"}})["url_base"], "/a/b")
        for bad in ("optimizearr", "/optimizearr/", "/a b", "//evil.example", "/a?x", "/<x>", 5, "/" + "a" * 65):
            with self.assertRaises(ValueError, msg=bad):
                S.service_config({"service": {"url_base": bad}})

    def test_rebase(self):
        html = ("<a href='/fix'>x</a><form action='/act'><a href=\"/q?a=1\">q</a><a href='https://x/y'>e</a>"
                "<a href='//evil'>e</a><i style='--ic:url(/ui/x.svg)'></i><style>.a{mask:url(/ui/y.svg)}</style>"
                "<code>/settings</code><input name=back value='/storage'><style>a[href='/fix']{x:1}</style>")
        out = S.rebase_html(html, "/oa")
        for want in ("href='/oa/fix'", "action='/oa/act'", 'href="/oa/q?a=1"', "url(/oa/ui/x.svg)",
                     "url(/oa/ui/y.svg)", "href='https://x/y'", "href='//evil'", "<code>/settings</code>",
                     "value='/storage'", "a[href='/oa/fix']"):
            self.assertIn(want, out)
        self.assertEqual(S.rebase_html(html, ""), html)
        self.assertEqual(S.rebase_location("/fix?tab=x", "/oa"), "/oa/fix?tab=x")
        self.assertEqual(S.rebase_location("//evil/x", "/oa"), "//evil/x")
        self.assertEqual(S.rebase_location("https://x/", "/oa"), "https://x/")


class UrlBasePage(OX.Base):
    def setUp(self):
        super().setUp()
        self.go(url_base="/oa")

    def test_pages_links_and_redirects_under_the_base(self):
        code, body, _ = self.req("GET", "/oa/", self.html())
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn("href='/oa/fix'", page)
        self.assertNotIn("href='/fix'", page)
        css = re.search(r"<link rel=stylesheet href='(/oa/ui/site\.[0-9a-f]{12}\.css)'>", page)
        self.assertTrue(css)                                                    # the stylesheet under the base
        code, sheet, h = self.req("GET", css.group(1), self.html())
        self.assertEqual((code, h["Content-Type"]), (200, "text/css; charset=utf-8"))
        self.assertIn("a[href='/oa/fix']", sheet.decode())                     # the nav icons' CSS selectors too
        self.assertIn("url(/oa/ui/", sheet.decode())
        code, _, h = self.req("GET", "/", self.html())
        self.assertEqual((code, h["Location"]), (303, "/oa/"))
        self.assertEqual(self.req("GET", "/fix", self.html())[0], 404)          # only under the base
        self.assertEqual(self.req("GET", "/oa-other/fix", self.html())[0], 404)
        self.assertEqual(self.req("GET", "/healthz")[0] in (200, 503), True)   # the health check stays at the root
        self.assertEqual(self.req("GET", "/oa/fix", self.html())[0], 200)
        self.assertEqual(self.req("HEAD", "/oa/fix", self.html())[0], 200)

    def test_login_cookie_and_redirect_paths(self):
        ck = self.set_password_base()
        self.assertTrue(ck)

    def test_the_old_organize_link_lands_on_the_ladder(self):
        code, _, h = self.req("GET", "/oa/tiers/organize?lib=radarr", self.html())
        self.assertEqual((code, h["Location"]), (303, "/oa/ladder?lib=radarr"))

    def set_password_base(self):
        # the session cookie and the redirect after a save carry the base
        code, _, h = self.req("POST", "/oa/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": "correct horse battery",
                               "again": "correct horse battery"})
        self.assertEqual(code, 303)
        loc = h.get("Location", "")
        self.assertTrue(loc.startswith("/oa/"), loc)
        cookie = h.get("Set-Cookie", "")
        self.assertIn("Path=/oa;", cookie)
        return cookie

    def test_wrong_host_is_refused_before_the_base_shows(self):
        for m, path in (("GET", "/"), ("GET", "/fix"), ("HEAD", "/"), ("POST", "/act")):
            code, body, h = self.req(m, path, dict(self.html(), Host="evil.example"))
            self.assertEqual(code, 421, (m, path))
            self.assertNotIn("/oa", (body or b"").decode() + h.get("Location", ""))
            if m == "GET":                                                  # a browser gets the one thing to do
                self.assertIn("Open this page by the server's IP address", body.decode())

    def test_post_outside_the_base_is_refused(self):
        self.assertEqual(self.req("POST", "/act", self.html(), {"do": "x"})[0], 404)


class UrlBaseOffIsUnchanged(OX.Base):
    def test_root_paths(self):
        self.go()
        code, body, _ = self.req("GET", "/", self.html())
        self.assertEqual(code, 200)
        self.assertIn("href='/fix'", body.decode())


# ---------------------------------------------------------------- exports
class Exports(unittest.TestCase):
    def test_csv_cells_cannot_be_formulas(self):
        self.assertEqual(S._csv_cell("=HYPERLINK(1)"), "'=HYPERLINK(1)")
        self.assertEqual(S._csv_cell("+1"), "+1".replace("+", "'+"))
        self.assertEqual(S._csv_cell("@x"), "'@x")
        self.assertEqual(S._csv_cell("-12.5"), "-12.5")                       # a plain negative number stays
        self.assertEqual(S._csv_cell("-x"), "'-x")
        self.assertEqual(S._csv_cell(None), "")
        self.assertEqual(S._csv_cell(["a"]), '["a"]')

    def test_csv_and_json(self):
        rows = [{"a": "x,y", "b": 1}, {"a": "=1+1", "b": None}]
        cols = (("first", "a"), ("second", "b"))
        text, ctype = S.export_body(rows, cols, "csv")
        self.assertTrue(ctype.startswith("text/csv"))
        self.assertEqual(text, 'first,second\r\n"x,y",1\r\n\'=1+1,\r\n')
        text, ctype = S.export_body(rows, cols, "json")
        self.assertEqual(ctype, "application/json")
        self.assertEqual(json.loads(text), [{"first": "x,y", "second": 1}, {"first": "=1+1", "second": None}])

    def test_hog_rows_follow_the_filters(self):
        files = [{"lib": "radarr", "title": "A", "size": 5e9, "hours": 2, "codec": "x264"},
                 {"lib": "radarr", "title": "B", "size": 9e9, "hours": 2, "codec": "x265"},
                 {"lib": "sonarr", "title": "C", "size": 7e9, "hours": 0, "codec": "x264"}]
        rows = S.storage_hog_rows(files, {"show": "holdouts"})[0]
        self.assertEqual([r["title"] for r in rows], ["C", "A"])              # biggest first, x265 left out
        rows = S.storage_hog_rows(files, {"lib": "radarr", "sort": "title", "dir": "asc"})[0]
        self.assertEqual([r["title"] for r in rows], ["A", "B"])
        text, _ = S.export_body(rows, S.HOG_EXPORT_COLS, "csv")
        self.assertTrue(text.startswith("library,title,year,season,path,codec"))

    def test_mismatch_and_fix_rows(self):
        mm = {"instances": {"radarr": {"rows": [{"cause": "no_codec", "title": "A", "name": "a.mkv", "group": "G",
                                                 "tier": "x"}]}}}
        rows = S.mismatch_export_rows(mm)
        self.assertEqual((rows[0]["library"], rows[0]["title"]), ("radarr", "A"))
        self.assertTrue(rows[0]["cause_text"])
        items = [{"id": "queue:r:1", "area": "queue", "what": "A", "ignored": False},
                 {"id": "x:r:2", "area": next(a for a, t in S.FIX_TAB_OF.items() if t == "suggestions"),
                  "what": "B", "ignored": True}]
        self.assertEqual([r["what"] for r in S.fix_export_rows(items)], ["A", "B"])
        self.assertEqual([r["what"] for r in S.fix_export_rows(items, "suggestions")], ["B"])
        self.assertEqual(S.export_links("/fix/export", tab="problems").count("fmt="), 2)


class ExportPages(OX.Base):
    def test_download_headers(self):
        self.go()
        for path, name in (("/storage/export?fmt=csv", "space-hogs.csv"), ("/mismatches/export?fmt=json",
                                                                          "mismatches.json"),
                           ("/fix/export?tab=problems", "to-fix.csv"), ("/fix/export?fmt=xml", "to-fix.csv")):
            code, body, h = self.req("GET", path, self.html())
            self.assertEqual(code, 200, path)
            self.assertIn(f'filename="optimizearr-{name}"', h["Content-Disposition"])
            if name.endswith(".json"):
                json.loads(body.decode())


# ---------------------------------------------------------------- the Apprise pointer
class ApprisePointer(unittest.TestCase):
    def test_settings_and_docs_say_it(self):
        src = _testenv.service_source()
        self.assertIn("Gotify, Pushover, Telegram, Slack and plain webhooks are built in", src)     # the rest through Apprise
        self.assertIn("Apprise API", src)
        doc = _testenv.read(os.path.join(os.path.dirname(HERE), "docs", "notifications.md"))
        self.assertIn("- **apprise:** the way to reach Matrix, email", doc)


# ---------------------------------------------------------------- the opt-in update check
class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class UpdateCheck(OX.Base):
    def setUp(self):
        super().setUp()
        self.go()

    def fetch(self, payload=None, error=None):
        seen = []

        def f(req, timeout):
            seen.append((req.full_url, dict(req.header_items()), timeout))
            if error:
                raise error
            return Resp(json.dumps(payload).encode())
        return seen, mock.patch.object(S, "UPDATE_FETCH", f)

    def test_off_by_default_and_never_called(self):
        self.assertFalse(S.service_config({})["update_check"])
        with self.assertRaises(ValueError):
            S.service_config({"service": {"update_check": "yes"}})
        seen, p = self.fetch({"tag_name": "v9.0.0"})
        with p:
            self.svc._maybe_update_check(self.clock())
        self.assertEqual(seen, [])
        self.assertIn("Not checked", S.update_html(False, None))

    def test_newer_release_up_to_date_and_errors(self):
        now = self.clock()
        seen, p = self.fetch({"tag_name": "v99.0.0",
                              "html_url": "https://github.com/brahhhndon/optimizearr/releases/tag/v99.0.0"})
        with p:
            info = self.svc.update_check(now)
        url, headers, timeout = seen[0]
        self.assertEqual(url, S.UPDATE_URL)
        self.assertEqual(set(k.lower() for k in headers), {"accept", "user-agent"})   # nothing about the server
        self.assertEqual(info["latest"], "99.0.0")
        html = S.update_html(True, info)
        self.assertIn("v99.0.0 is out", html)
        self.assertIn("releases/tag/v99.0.0", html)
        _, p = self.fetch({"tag_name": "v" + T.VERSION, "html_url": "https://evil.example/x"})
        with p:
            info = self.svc.update_check(now)
        self.assertEqual(info["url"], S.RELEASES_PAGE)                          # only this project's own pages
        self.assertIn("Up to date", S.update_html(True, info))
        _, p = self.fetch(error=urllib.error.HTTPError(S.UPDATE_URL, 404, "nf", {}, None))
        with p:
            info = self.svc.update_check(now)
        self.assertEqual(info["error"], "no release published yet")
        _, p = self.fetch({"tag_name": "<script>"})
        with p:
            info = self.svc.update_check(now)
        self.assertIn("no version tag", info["error"])
        self.assertNotIn("<script>", S.update_html(True, info))
        with open(self.svc.state_path) as fh:
            self.assertEqual(json.load(fh)["update_check"]["error"], info["error"])   # kept across restarts

    def test_once_a_day_when_on(self):
        self.svc.svc["update_check"] = True
        seen, p = self.fetch({"tag_name": "v1.0.0"})
        with p, mock.patch.object(S.threading, "Thread") as th:
            th.side_effect = lambda target, args, **kw: mock.Mock(start=lambda: target(*args))
            self.svc._maybe_update_check(self.clock())
            self.svc._maybe_update_check(self.clock())                         # within the day: no second call
            self.assertEqual(len(seen), 1)
            self.clock.advance(hours=25)
            self.svc._maybe_update_check(self.clock())
            self.assertEqual(len(seen), 2)

    def test_about_shows_it(self):
        ck = self.set_password()
        body = self.req("GET", "/system/about", self.html(ck))[1].decode()
        self.assertIn("<th>Updates</th>", body)
        self.assertIn("Look for a new release once a day", body)


class BrandName(unittest.TestCase):
    def test_nav_shows_arr_in_italics(self):
        src = _testenv.service_source()
        self.assertIn("<span class=bname>Optimize<em>arr</em></span>", src)
        self.assertIn("nav .bname em{font-style:italic", S.CSS)


# ---------------------------------------------------------------- the Optimizearr rename keeps old installs working
class RenameCompat(unittest.TestCase):
    def test_hash_inputs_keep_the_old_name(self):
        import hashlib
        # saved webhook URLs and viewer tokens are stored as these hashes: a new input would orphan every one
        self.assertEqual(S.Service._hook_hash("s"), hashlib.sha256(b"optimize-arr webhook:s").hexdigest())
        self.assertEqual(S.Service._viewer_hash("s"), hashlib.sha256(b"optimize-arr viewer:s").hexdigest())
        # session cookies are per login with an issue time since 1.0: one login after the update, then 30 days

    def test_old_token_variable_still_read(self):
        self.assertEqual(S.TOKEN_ENV, "OPTIMIZEARR_TOKEN")
        self.assertEqual(S.TOKEN_ENV_OLD, "OPTIMIZE_ARR_TOKEN")
        src = _testenv.service_source()
        self.assertIn("os.environ.get(TOKEN_ENV) or os.environ.get(TOKEN_ENV_OLD)", src)
        for name in ("OPTIMIZEARR_TOKEN", "OPTIMIZE_ARR_TOKEN"):
            self.assertTrue(T._ENV_DENY.match(name), name)                    # neither is passed to a child process

    def test_old_quarantine_folder_is_still_managed(self):
        import tempfile, shutil, datetime as dt
        tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        root = os.path.join(tmp, "media")
        self.assertEqual(T.QUARANTINE_DIRS, (".optimizearr-quarantine", ".optimize-arr-quarantine"))
        old = os.path.join(root, ".optimize-arr-quarantine", "20261101", "movies", "a.mkv")
        new = os.path.join(root, ".optimizearr-quarantine", "20261205", "tv", "b.mkv")
        for p in (old, new):
            os.makedirs(os.path.dirname(p))
            with open(p, "w") as fh:
                fh.write("x")
        today = dt.date(2026, 12, 8)
        inv = T.quarantine_inventory([root], (), today, 30)
        self.assertEqual([(f["dir"], f["day"], f["files"]) for f in inv],
                         [(".optimize-arr-quarantine", "20261101", 1), (".optimizearr-quarantine", "20261205", 1)])
        day, st, why = T.quarantine_expire_refusal(old, [root], (), today, 30)
        self.assertEqual((day, why), ("20261101", ""))                         # the old folder expires as before
        self.assertIn("not past", T.quarantine_expire_refusal(new, [root], (), today, 30)[2])
        self.assertEqual(T._in_quarantine_dir(old, root), ".optimize-arr-quarantine")
        self.assertEqual(T.quarantine_dest(root, os.path.join(root, "movies", "c.mkv"), "20261208"),
                         os.path.join(root, ".optimizearr-quarantine", "20261208", "movies", "c.mkv"))


if __name__ == "__main__":
    unittest.main()
