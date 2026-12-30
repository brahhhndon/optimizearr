"""1.1.0 PR 4, the JavaScript foundation: the two CSPs, the script route, which pages load script, JS_POSTS and its
gate, the vendored files' hashes and the scan of the first-party modules. Offline.
Run: python3 -m unittest tests.test_page_script -v"""
import base64, hashlib, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402
from _scripts import assert_no_script, assert_scripts_ok, needs_no_script, script_tags  # noqa: E402

JS_DIR = os.path.join(ROOT, "ui", "js")
MANIFEST = os.path.join(JS_DIR, "vendor", "MANIFEST.json")


def read(rel, mode="r"):
    with open(os.path.join(ROOT, rel), mode) as fh:
        return fh.read()


def js_on_disk():
    out = set()
    for d, _, names in os.walk(JS_DIR):
        for n in names:
            if n.endswith((".js", ".mjs", ".cjs")):
                out.add(os.path.relpath(os.path.join(d, n), JS_DIR).replace(os.sep, "/"))
    return out


def first_party():
    return sorted(n for n in S.JS_FILES if not n.startswith("vendor/"))


def csp_parts(csp):
    return {p.split()[0]: p.split()[1:] for p in (x.strip() for x in csp.split(";")) if p}


# ---------------------------------------------------------------- the two CSPs
class Csp(unittest.TestCase):
    def test_the_script_free_csp_is_unchanged(self):
        self.assertEqual(S.CSP, "default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
                                "font-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.assertNotIn("script-src", S.CSP)
        self.assertNotIn("connect-src", S.CSP)

    def test_the_script_csp(self):
        self.assertEqual(S.CSP_SCRIPT, "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self' "
                                       "'unsafe-inline'; img-src 'self'; font-src 'self'; form-action 'self'; "
                                       "base-uri 'none'; frame-ancestors 'none'; object-src 'none'; "
                                       "require-trusted-types-for 'script'; trusted-types 'none'")
        p = csp_parts(S.CSP_SCRIPT)
        self.assertEqual(p["script-src"], ["'self'"])            # no unsafe-inline, unsafe-eval, nonce, hash, host
        self.assertEqual(p["connect-src"], ["'self'"])
        self.assertEqual(p["default-src"], ["'none'"])
        self.assertEqual(p["object-src"], ["'none'"])
        self.assertEqual(p["frame-ancestors"], ["'none'"])
        self.assertEqual(p["require-trusted-types-for"], ["'script'"])
        self.assertEqual(p["trusted-types"], ["'none'"])
        for bad in ("unsafe-eval", "wasm-unsafe-eval", "strict-dynamic", "nonce-", "sha256-", "http", "*", "data:"):
            self.assertNotIn(bad, " ".join(p["script-src"] + p["connect-src"]), bad)
        # everything the script-free CSP allows, and only script and connect added
        base = csp_parts(S.CSP)
        for k, v in base.items():
            self.assertEqual(p[k], v, k)


# ---------------------------------------------------------------- the files: list, vendoring, scan
class Files(unittest.TestCase):
    def test_the_served_list_is_what_is_on_disk(self):
        self.assertEqual(set(S.JS_FILES), js_on_disk())
        self.assertIn(S.JS_ENTRY, S.JS_FILES)
        for n in S.JS_FILES:
            self.assertRegex("/ui/js/0123456789ab/" + n, S.JS_PATH_RX)

    def test_vendored_files_match_the_manifest(self):
        with open(MANIFEST) as fh:
            m = json.load(fh)
        listed = {}
        for pkg in m["packages"]:
            self.assertIn(pkg["license"], ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC"), pkg["name"])
            self.assertRegex(pkg["version"], r"^\d+\.\d+\.\d+\Z")
            self.assertRegex(pkg["integrity"], r"^sha512-[A-Za-z0-9+/]{86}==\Z")
            self.assertEqual(pkg["source"], f"https://registry.npmjs.org/{pkg['name']}/-/{pkg['name']}-"
                                            f"{pkg['version']}.tgz")
            lic = read(pkg["license_file"], "rb")
            self.assertEqual(hashlib.sha256(lic).hexdigest(), pkg["license_sha256"], pkg["license_file"])
            self.assertIn(pkg["license_file"], read("NOTICE"))
            self.assertIn(f"{pkg['name']} {pkg['version']}", read("NOTICE"))
            for f in pkg["files"]:
                listed[f["path"]] = f
                data = read(os.path.join("ui", "js", f["path"]), "rb")
                self.assertEqual(hashlib.sha256(data).hexdigest(), f["sha256"], f["path"])
                self.assertEqual(bool(f["changes"]), f["sha256"] != f["sha256_upstream"], f["path"])
        self.assertEqual(set(listed), {n for n in js_on_disk() if n.startswith("vendor/")})
        # tools/vendor_js.py pins the same versions and integrity it wrote
        src = read("tools/vendor_js.py")
        for pkg in m["packages"]:
            self.assertIn(pkg["integrity"], src)
            self.assertIn(f'"version": "{pkg["version"]}"', src)

    def test_vendored_files_have_no_eval_and_only_relative_imports(self):
        for n in S.JS_FILES:
            if not n.startswith("vendor/"):
                continue
            src = read(os.path.join("ui", "js", n))
            self.assertNotRegex(src, r"\beval\s*\(|new\s+Function\b|\bFunction\s*\(", n)
            self.assertNotIn("sourceMappingURL", src, n)
            for spec in re.findall(r"""(?:\bfrom|\bimport)\s*["']([^"']+)["']""", src):
                self.assertTrue(spec.startswith("./"), (n, spec))

    def test_the_image_has_no_node(self):
        docker = read("Dockerfile")
        self.assertNotRegex(docker, r"(?i)\b(node|npm|npx|yarn|pnpm)\b")
        self.assertIn("COPY ui/ ./ui/", docker)
        ignore = read(".dockerignore")
        self.assertIn("dev/", ignore.split())
        self.assertIn("**/node_modules/", ignore.split())


# the scan of every first-party module (CONTRIBUTING.md, "Page script"). The vendored files are pinned by hash instead
BANNED = (
    (r"\beval\s*\(", "eval"),
    (r"\bnew\s+Function\b|\bFunction\s*\(", "new Function"),
    (r"\.innerHTML\b|\.outerHTML\b|\binsertAdjacentHTML\b|\bdangerouslySetInnerHTML\b", "HTML from a string"),
    (r"\bdocument\.write(?:ln)?\b", "document.write"),
    (r"\bDOMParser\b|\bcreateContextualFragment\b|\bsrcdoc\b", "HTML parsing"),
    (r"\bset(?:Timeout|Interval)\s*\(\s*[\"'`]", "a string timer"),
    (r"\bimport\s*\(", "a dynamic import"),
    (r"(?i)javascript:", "a javascript: URL"),
    (r"(?i)\bon[a-z]+\s*=\s*[\"'`]|setAttribute\(\s*[\"'`]on", "an inline handler"),
    (r"\blocalStorage\b|\bsessionStorage\b|\bdocument\.cookie\b|\bindexedDB\b", "storage or cookies"),
    (r"\.submit\s*\(|\.requestSubmit\s*\(|\.click\s*\(\s*\)|\bdispatchEvent\s*\(\s*new\s+MouseEvent", "pressing for "
                                                                                                          "the owner"),
    (r"\bpostMessage\b|\bwindow\.name\b|\bWebSocket\b|\bnavigator\.sendBeacon\b|\bXMLHttpRequest\b", "another channel"),
    (r"\bconfirmed\b|\bunderstood\b|confirm_deletes", "a confirm field"),
    (r"(?i)\bhttps?:|[\"'`]//|\bws:|\bwss:", "another origin"),
    (r"\bwith\s*\(", "with"),
)
IMPORT_RX = re.compile(r"""^\s*(?:import|export)\b[^;]*?\bfrom\s*["']([^"']+)["']|^\s*import\s*["']([^"']+)["']""",
                       re.M | re.S)


class Scan(unittest.TestCase):
    def test_first_party_modules_pass_the_scan(self):
        self.assertTrue(first_party())
        for n in first_party():
            src = read(os.path.join("ui", "js", n))
            self.assertTrue(src.startswith("// @ts-check\n"), n)          # tsc --checkJs reads every one (CI)
            for rx, what in BANNED:
                m = re.search(rx, src)
                self.assertIsNone(m, f"{n}: {what}: {m and m.group(0)!r}")

    def test_imports_are_relative_and_listed(self):
        for n in first_party():
            src = read(os.path.join("ui", "js", n))
            for a, b in IMPORT_RX.findall(src):
                spec = a or b
                self.assertRegex(spec, r"^\.\.?/", (n, spec))
                self.assertTrue(spec.endswith(".mjs"), (n, spec))
                target = os.path.normpath(os.path.join(os.path.dirname(n), spec)).replace(os.sep, "/")
                self.assertIn(target, S.JS_FILES, (n, spec))

    def test_only_net_fetches(self):
        for n in first_party():
            src = read(os.path.join("ui", "js", n))
            if n == "lib/net.mjs":
                self.assertEqual(len(re.findall(r"\bfetch\s*\(", src)), 2)       # getJSON and postForm
            else:
                self.assertNotRegex(src, r"\bfetch\s*\(|\bEventSource\b", n)

    def test_net_repeats_js_posts_and_the_header(self):
        src = read("ui/js/lib/net.mjs")
        m = re.search(r"export const JS_POSTS = Object\.freeze\(\[([^\]]*)\]\)", src)
        self.assertTrue(m)
        self.assertEqual(set(re.findall(r'"([^"]+)"', m.group(1))), set(S.JS_POSTS))
        self.assertIn(f'export const SCRIPT_HEADER = "{S.SCRIPT_HEADER}";', src)
        self.assertIn('"1"', src)                                           # the value _script_gate wants

    def test_the_js_mark_is_the_first_import(self):
        # imports run before app.mjs's own code: the <html class=js> mark is its first import, so it is made before
        # any module wires itself up (code review 1.1.0, script 17)
        app = read("ui/js/app.mjs")
        imports = re.findall(r'^import "([^"]+)";', app, re.M)
        self.assertEqual(imports[0], "./lib/mark-js.mjs")
        self.assertNotIn("classList", app)
        self.assertIn('classList.add("js")', read("ui/js/lib/mark-js.mjs"))

    def test_in_place_presses_send_every_field_and_the_pressed_button(self):
        # code review 1.1.0, script 1 and 3: a bulk bar's ticked rows share one name and all go (pairs, never a
        # record keyed by name); the pressed button's name and value are added by the script, not left to
        # FormData's second argument; a browser without SubmitEvent.submitter posts the form as a page
        src = read("ui/js/lib/dialog-inplace.mjs")
        self.assertIn("formPairs(new FormData(form), by)", src)
        self.assertNotRegex(src, r"new FormData\(form,")
        self.assertNotRegex(src, r"Record<string, string>} \*/\s*const out = \{\};\s*const data")
        self.assertIn('"submitter" in SubmitEvent.prototype', src)
        self.assertIn("untickHidden(form)", src)
        self.assertIn("[string, string][]", read("ui/js/lib/net.mjs"))

    def test_dom_marks_the_same_bidi_controls(self):
        src = read("ui/js/lib/dom.mjs")
        m = re.search(r"export const BIDI_CODES = Object\.freeze\(\[([^\]]*)\]\)", src)
        self.assertEqual({int(x, 16) for x in re.findall(r"0x([0-9a-f]+)", m.group(1))}, set(S.BIDI_MARKS))


# ---------------------------------------------------------------- JS_POSTS
class JsPosts(unittest.TestCase):
    def test_never_a_write_a_confirm_or_a_switch(self):
        never = (set(S.REPORT_ONLY_POSTS) | set(S.SETTINGS_POSTS) | set(S.OPS_POSTS) | set(S.IMPORT_POSTS) |
                 set(S.BULK_SETUP_POSTS) | set(S.SAFE_MODE_POSTS) |
                 {S.APPLY_POST, S.ACT_POST, S.WIZARD_POST, S.WEBHOOK_POST, S.BUNDLE_POST, S.LS_DELETE_POST,
                  S.BULK_RENAME_POST, S.RESTORE_POST, S.NAMING_POST, S.QUEUE_BULK_POST, S.UNDO_POST, S.RELABEL_POST,
                  S.RESLABEL_POST, S.REPLABEL_POST, S.REMUX_POST, S.REALLOW_POST, S.LEGACYGROUP_POST, S.FIX_BULK_ACT_POST, S.CONFIG_POST,
                  S.REC_POST, "/login", "/logout"})
        self.assertEqual(S.JS_POSTS & never, set())
        self.assertIsInstance(S.JS_POSTS, frozenset)

    def test_this_release_lists_only_decision_4(self):
        # PR 4: page width. PR 7 (fewer page loads), from decision 4: Hide / Show again, Run now, Stop upgrade search,
        # Ranks → Organize's Up and Down, Changes staging. Part 2 (the owner's answers of 2026-12-18): Search now's own
        # route, bulk Hide, Setup's banner Hide, Score override, Decision and Keep/Efficient in bulk. Decision 7: the
        # header's theme switch, a cookie like width
        self.assertEqual(S.JS_POSTS, frozenset({S.WIDTH_POST, S.THEME_POST, "/fix/ignore", "/jobs/run",
                                                "/api/stop-sweep",
                                                S.CTIER_POST, S.LEGACY_POST, "/changes/move", S.FMTKEEP_POST,
                                                "/changes/overlay", S.SEARCH_NOW_POST, S.BULK_HIDE_POST,
                                                S.SETUP_HIDE_POST, "/changes/score", "/changes/decision",
                                                S.BULK_POST, S.LEGACY_STEP_POST,
                                                # 1.1.2 preview: the Ladder's Up, Down and Place of an x265 rank
                                                S.RANK_PLACE_POST,
                                                # 1.1.2 (decision 5 of 2026-12-21): Unstage of one change, in place
                                                S.UNSTAGE_POST}))
        # none of them deletes, applies, discards, plans or saves the config; staging never reaches an arr
        for p in ("/changes/discard", "/changes/plan", S.APPLY_POST, S.CONVERT_POST, S.TEMPLATE_POST,
                  "/changes/profile", S.ACT_POST):
            self.assertNotIn(p, S.JS_POSTS, p)

    def test_search_now_is_the_one_app_write(self):
        # the owner approved one exception on 2026-12-18 (decision 8): Search now's own route. Every other JS_POSTS
        # route writes only this tool's state or a staged change: its re-check entry is () (a page write that
        # reaches an app is "act", "section" or "page-write", or names the checks it re-runs)
        self.assertEqual(S.JS_APP_WRITES, frozenset({S.SEARCH_NOW_POST}))
        self.assertEqual({p for p in S.JS_POSTS if S.RECHECK_POSTS[p][0] != ()}, {S.SEARCH_NOW_POST})
        self.assertNotEqual(S.SEARCH_NOW_POST, S.ACT_POST)
        self.assertNotIn(S.ACT_POST, S.JS_POSTS)
        # and it is only a search: one title, one season (Search season N) or one episode (the owner's answers of
        # 2026-12-18), never a command that asks first, deletes, grabs or lists releases
        self.assertEqual(S.SEARCH_NOW_EXTRA, {"search": "season", "episode-search": "episode"})
        for do in S.SEARCH_NOW_EXTRA:
            self.assertNotIn(do, S.CONFIRM_ACTS)
            self.assertNotIn(do, S.arrtool.DANGER_ACTIONS)
        for do in ("releases", "episode-releases", "grab", "delete-file", "queue-remove", "rename", "refresh"):
            self.assertTrue(S.search_now_refusal({"do": do, "instance": "radarr", "item": "1"}), do)

    def test_no_js_route_starts_a_job_that_writes(self):
        # write-gates.md: no JS_POSTS route but Search now reaches an app. /jobs/run is in JS_POSTS for Run now, Run all
        # and Check again of read-only checks only: script may never start detect-deletions (it sends Refresh to the
        # arrs) or any writer, and a form script takes over in place always fits the same test
        self.assertIn("/jobs/run", S.JS_POSTS)
        writers = set(S.RECHECK_NOT_CHECKS) | set(S.CONFIG_HELD_WRITERS) | {"detect-deletions"}
        writers |= {n for n in S.JOB_ARGS if n not in S.RUN_NOW}
        for j in sorted(writers | set(S.RUN_NOW)):
            ok = S.script_form_refusal("/jobs/run", {"job": j}) == ""
            form = S.post_form("/jobs/run", {"job": j}, "Run now")
            self.assertEqual("data-inplace" in S.inplace_forms(form), ok, j)
            if ok:
                self.assertTrue(S.recheck_ok_job(j), j)
                self.assertNotIn(j, writers, j)
        self.assertFalse(S.recheck_ok_job("detect-deletions"))

    def test_script_sent(self):
        self.assertEqual(S.script_sent({}), "")
        self.assertEqual(S.script_sent({"Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1"}), "")
        self.assertEqual(S.script_sent({"Sec-Fetch-Mode": "cors"}), "Sec-Fetch-Mode cors")
        self.assertEqual(S.script_sent({"Sec-Fetch-Mode": "no-cors"}), "Sec-Fetch-Mode no-cors")
        self.assertEqual(S.script_sent({S.SCRIPT_HEADER: "1"}), S.SCRIPT_HEADER)
        got = S.script_sent({S.SCRIPT_HEADER: "1", "Sec-Fetch-Mode": "same-origin\r\n<x>"})
        self.assertNotIn("\n", got)
        self.assertNotIn("<", got)


class Gate(OX.Base):
    """the page has no login in these tests, so every request is the owner's"""
    FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
    PRESS = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1",
             "Sec-Fetch-Dest": "document"}

    def setUp(self):
        super().setUp()
        self.go()

    def post(self, path, form, **h):
        return self.req("POST", path, self.html(h), form)

    def log(self):
        p = os.path.join(self.cfg["state_dir"], "logs", "service.log")
        return _testenv.read(p) if os.path.exists(p) else ""

    def test_script_may_post_to_js_posts(self):
        js = dict(self.FETCH, **{S.SCRIPT_HEADER: "1"})
        code, _, h = self.post(S.WIDTH_POST, {"width": "full"}, **js)
        self.assertEqual(code, 200)                                          # script gets JSON, not Settings
        self.assertIn("oa_wide=1", h["Set-Cookie"])
        # plain HTTP: no Fetch Metadata, only the header
        self.assertEqual(self.post(S.WIDTH_POST, {"width": "full"}, **{S.SCRIPT_HEADER: "1"})[0], 200)
        # a person's form, as before
        self.assertEqual(self.post(S.WIDTH_POST, {"width": "full"}, **self.PRESS)[0], 303)
        self.assertEqual(self.post(S.WIDTH_POST, {"width": "full"})[0], 303)

    def test_script_without_the_header_is_refused(self):
        # a fetch that didn't say it is the page's script (another site's no-cors form of the request, say)
        for fm in (self.FETCH, dict(self.FETCH, **{"Sec-Fetch-Mode": "no-cors"}),
                   dict(self.FETCH, **{"Sec-Fetch-Mode": "cors", S.SCRIPT_HEADER: "yes"})):
            self.assertEqual(self.post(S.WIDTH_POST, {"width": "full"}, **fm)[0], 403, fm)

    def test_script_is_refused_everywhere_else(self):
        js = dict(self.FETCH, **{S.SCRIPT_HEADER: "1"})
        for path, form in (("/logout", {"confirmed": "1"}), ("/logout", {}), (S.APPLY_POST, {}),
                           (S.ACT_POST, {"do": "search"}), (S.ACT_POST, {"do": "search", "instance": "radarr",
                                                                        "item": "1"}),
                           (S.FIX_BULK_ACT_POST, {"id": "x", "kind": "search"}),
                           ("/changes/remove", {"index": "0"}), ("/changes/discard", {}), ("/changes/plan", {}),
                           ("/settings/test", {}), ("/login", {"token": "x"})):
            for h in (js, {S.SCRIPT_HEADER: "1"}, self.FETCH, dict(self.FETCH, **{"Sec-Fetch-Mode": "cors"})):
                code, body, _ = self.post(path, form, **h)
                self.assertEqual(code, 403, (path, h))
        self.assertIn("page script: a POST to /logout was refused", self.log())
        self.assertIn("script may post only to JS_POSTS", self.log())

    def test_script_never_confirms_even_on_js_posts(self):
        js = dict(self.FETCH, **{S.SCRIPT_HEADER: "1"})
        for form in ({"width": "full", "confirmed": "1"}, {"width": "full", "understood": "1"}):
            for h in (js, {S.SCRIPT_HEADER: "1"}):
                code, body, hd = self.post(S.WIDTH_POST, form, **h)
                self.assertEqual(code, 403, (form, h))
                self.assertNotIn("Set-Cookie", hd)
                self.assertIn("A script sent it", body.decode())
        self.assertIn("page script: a confirmed POST to /ui/width was refused", self.log())

    def test_people_are_untouched(self):
        # no Fetch Metadata and no header (plain HTTP on the LAN, curl): exactly as before
        self.assertEqual(self.post("/logout", {})[0], 200)                   # the confirm page
        self.assertEqual(self.post("/logout", {}, **self.PRESS)[0], 200)
        self.assertNotIn("page script", self.log())


# ---------------------------------------------------------------- which pages load script
class Pages(unittest.TestCase):
    def test_tag_shape(self):
        tag = S.script_html()
        b = S.js_bundle()
        self.assertRegex(tag, r"^<script type=module src='/ui/js/[0-9a-f]{12}/app\.mjs' "
                              r"integrity='sha384-[A-Za-z0-9+/]{64}'></script>\Z")
        want = "sha384-" + base64.b64encode(hashlib.sha384(b["files"]["app.mjs"]).digest()).decode()
        self.assertEqual(b["sri"], want)                 # of the one file that holds every module

    def test_an_ordinary_page_loads_it(self):
        h = S.page("Queue", "<section><p>x</p></section>")
        self.assertIn(S.URL_BASE_META + S.script_html() + "</head>", h)
        self.assertEqual(len(script_tags(h)), 1)
        assert_scripts_ok(self, h)

    def test_pages_that_load_none(self):
        for h in (S.page("Confirm", "<p>x</p>"),
                  S.page("Queue", "<p>x</p>", bare=True),
                  S.page("Queue", "<p>x</p>", script=False),
                  S.page("Queue", "<form><input type=hidden name=confirmed value=1></form>"),
                  S.page("Queue", "<form><input type=checkbox name=understood value=1></form>"),
                  S.page("Settings", "<form><input name=code></form>"),
                  S.page("Settings", "<form><input type=password name=new></form>"),
                  S.page("Settings", "<form><input type='password' name=new></form>"),
                  S.render_confirm("Confirm", "<h2>Sure?</h2>", "/logout", {}, "Log out", "/settings"),
                  S.logout_confirm_page(),
                  S.render_viewer_token("t0k3n"),
                  S.render_webhook_created("radarr", "http://h/webhook/x")):
            assert_no_script(self, h)

    def test_a_page_without_the_files_loads_none(self):
        saved = dict(S._JS_CACHE)
        try:
            S._JS_CACHE.clear()
            S._JS_CACHE.update(files={}, hash="0" * 12, sri="")
            self.assertEqual(S.script_html(), "")
            assert_no_script(self, S.page("Queue", "<p>x</p>"))
        finally:
            S._JS_CACHE.clear()
            S._JS_CACHE.update(saved)

    def test_helper_catches_inline_script(self):
        for bad in ("<script>x()</script>", "<p onclick='x()'>", "<a href='javascript:x'>",
                    "<script src='/other.js'></script>", "<SCRIPT type=module src=/x.mjs></SCRIPT>"):
            with self.assertRaises(AssertionError, msg=bad):
                assert_scripts_ok(self, S.page("Queue", "<p>a</p>") + bad)


class Served(OX.Base):
    def setUp(self):
        super().setUp()
        self.go()

    def test_pages_get_the_csp_their_head_asks_for(self):
        code, body, h = self.req("GET", "/", self.html())
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn(S.script_html(), page)
        self.assertIn(S.URL_BASE_META, page)                       # at the root: empty
        self.assertEqual(h["Content-Security-Policy"], S.CSP_SCRIPT)
        assert_scripts_ok(self, page)
        for k, v in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY")):
            self.assertEqual(h[k], v)
        self.assertNotIn("Access-Control-Allow-Origin", h)
        # the logout confirm, JSON and a 404: no script, the script-free CSP
        code, body, h = self.req("POST", "/logout", self.html(), {})
        self.assertEqual(code, 200)
        assert_no_script(self, body)
        self.assertEqual(h["Content-Security-Policy"], S.CSP)
        for path in ("/api/status", "/healthz", "/ui/font-latin.woff2", "/favicon.svg"):
            self.assertEqual(self.req("GET", path, self.html())[2]["Content-Security-Policy"], S.CSP, path)
        # an error page is a page like any other: its CSP follows its head
        _, body, h = self.req("GET", "/nope", self.html())
        self.assertEqual(h["Content-Security-Policy"], S.CSP_SCRIPT if S.script_html() in body.decode() else S.CSP)

    def test_the_modules_are_served(self):
        b = S.js_bundle()
        for n in S.JS_FILES:
            code, body, h = self.req("GET", f"/ui/js/{b['hash']}/{n}")
            self.assertEqual(code, 200, n)
            self.assertEqual(body, b["files"][n] if n == S.JS_ENTRY else read(os.path.join("ui", "js", n), "rb"), n)
            self.assertEqual(h["Content-Type"], "text/javascript; charset=utf-8")
            self.assertEqual(h["Cache-Control"], "public, max-age=31536000, immutable")
            self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        code, _, h = self.req("GET", f"/ui/js/{b['hash']}/app.mjs", {"If-None-Match": self.req(
            "GET", f"/ui/js/{b['hash']}/app.mjs")[2]["ETag"]})
        self.assertEqual(code, 304)

    def test_nothing_else_is_served_as_script(self):
        h = S.js_bundle()["hash"]
        other = "0" * 12 if h != "0" * 12 else "1" * 12
        for path in (f"/ui/js/{other}/app.mjs", f"/ui/js/{h}/nope.mjs", f"/ui/js/{h}/vendor/MANIFEST.json",
                     f"/ui/js/{h}/../app.mjs", f"/ui/js/{h}/lib/../app.mjs", f"/ui/js/{h}//app.mjs",
                     f"/ui/js/{h}/app.mjs/", f"/ui/js/{h}/APP.mjs", "/ui/js/app.mjs", f"/ui/js/{h}/",
                     f"/ui/js/{h}/vendor/preact.mjs.map", f"/ui/js/{h}/app.js"):
            code, _, hd = self.req("GET", path)
            self.assertEqual(code, 404, path)
            self.assertNotIn("javascript", hd.get("Content-Type", ""), path)

    def test_the_secret_page_has_none(self):
        ck = self.set_password()
        tok = _testenv.ctok(self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "token-create"})[1])
        code, body, h = self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "token-create", "confirmed": "1",
                                                                        "ctok": tok})
        self.assertEqual(code, 200)
        tok_page = body.decode()
        self.assertIn("it is not shown again", tok_page)
        assert_no_script(self, tok_page)
        self.assertEqual(h["Content-Security-Policy"], S.CSP)
        code, body, h = self.req("GET", "/login", self.html())
        assert_no_script(self, body)
        self.assertEqual(h["Content-Security-Policy"], S.CSP)


class RealPagesLoadNone(OX.Base):
    """the real pages AGENTS.md says load no script, each through the handler: no script tag at all (not even the
    page script's) and the script-free CSP. NO_SCRIPT_RX is one way the service gets there; these hold the result
    whatever a future confirm's fields are named"""

    def none(self, res, what, want=None, marked=True):
        code, body, h = res
        text = body.decode("utf-8", "replace")
        self.assertEqual(code, 200, what)
        if want:
            self.assertIn(want, text, what)               # the page meant, not an error or a redirect target
        assert_no_script(self, text, what)
        self.assertEqual(h["Content-Security-Policy"], S.CSP, what)
        if marked:                                        # a secret shown once has no field to read it by
            self.assertTrue(needs_no_script(text), what)  # the test helper's own reading agrees

    def test_each_real_page(self):
        self.go()
        # the setup code box (no password yet)
        self.none(self.req("GET", "/settings?tab=login", self.html()), "setup code", "name=code")
        ck = self.set_password()
        self.none(self.req("GET", "/login?r=1", self.html()), "login", "type=password")
        self.none(self.req("GET", "/settings?tab=login", self.html(ck)), "password change", "type=password")
        # confirms: the viewer's token and password (typed on the confirm itself), a webhook's rotate, Log out
        for form, want in (({"action": "token-create"}, "name=confirmed value=1"),
                           ({"action": "password-set"}, "type=password name=new")):
            self.none(self.req("POST", S.VIEWER_POST, self.html(ck), form), form["action"], want)
        self.none(self.req("POST", S.WEBHOOK_POST, self.html(ck), {"source": "radarr", "action": "rotate"}),
                  "webhook rotate", "name=confirmed value=1")
        self.none(self.req("POST", "/logout", self.html(ck), {}), "logout", "name=confirmed value=1")
        # a Settings danger save: Report only off (its red tick box)
        self.req("POST", S.CONFIG_POST, dict(self.origin, **ck), {"section": "report_only", "enabled": "on",
                                                                  "confirmed": "1"})
        self.none(self.req("POST", S.CONFIG_POST, self.html(ck), {"section": "report_only", "enabled": "off"}),
                  "report only off", "name=understood value=1 required")
        # the secret shown once: a viewer token
        res = self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "token-create"})
        self.none(self.req("POST", S.VIEWER_POST, self.html(ck), {"action": "token-create", "confirmed": "1",
                                                                  "ctok": _testenv.ctok(res[1])}),
                  "viewer token", "it is not shown again", marked=False)

    def test_render_confirm_loads_none_whatever_its_fields(self):
        # render_confirm (every confirm page) under any caller title: no script
        for title in ("Confirm", "Queue", "Settings"):
            h = S.render_confirm(title, "<h2>Sure?</h2>", "/x", {"op": "go"}, "Go", "/queue")
            assert_no_script(self, h, title)

    def test_the_helper_holds_confirms_to_no_script(self):
        # assert_scripts_ok, which most page tests call, refuses the page script on a confirm
        bad = S.page("Queue", "<section><p>x</p></section>").replace(
            "</main>", "<section class='dlg dlg-bad'><form><input type=hidden name=confirmed value=1></form>"
                       "</section></main>")
        self.assertIn(S.script_html(), bad)
        with self.assertRaises(AssertionError):
            assert_scripts_ok(self, bad)


class UrlBase(OX.Base):
    def test_under_a_url_base(self):
        self.go(url_base="/oa")
        code, body, h = self.req("GET", "/oa/", self.html())
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn("<meta name=url-base content='/oa'>", page)
        self.assertNotIn(S.URL_BASE_META, page)
        m = re.search(r"<script type=module src='(/oa/ui/js/[0-9a-f]{12}/app\.mjs)' integrity='[^']+'></script>",
                      page)
        self.assertTrue(m)
        self.assertEqual(h["Content-Security-Policy"], S.CSP_SCRIPT)
        code, data, h = self.req("GET", m.group(1))
        self.assertEqual((code, h["Content-Type"]), (200, S.JS_TYPE))
        self.assertEqual(data, S.js_bundle()["files"]["app.mjs"])


if __name__ == "__main__":
    unittest.main()
