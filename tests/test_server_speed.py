"""1.1.0 server speed: the page cache (To fix's list, its count and the sidebar once per change of what they read),
the ETag checked before a page is built, the arrtool launcher that lets a job load arrtool's .pyc, and the ruff check
in CI. Offline.
Run: python3 -m unittest tests.test_server_speed -v"""
import http.client, io, os, re, subprocess, sys, threading, unittest, unittest.mock, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

PW = "a-long-test-password-1234"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


class Counted:
    """a build function that counts its calls"""
    def __init__(self, value):
        self.value, self.n = value, 0

    def __call__(self):
        self.n += 1
        return self.value() if callable(self.value) else self.value


# ---------------------------------------------------------------- the page cache
class PageMemo(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service()
        self.sd = self.cfg["state_dir"]
        self.build = Counted(lambda: [{"id": "problem:-:x", "area": "problem", "what": "x", "acts": [1, 2],
                                        "ignored": False}])
        self.svc._fix_items_build = self.build

    def test_off_unless_the_running_service_turns_it_on(self):
        self.assertFalse(S.Service.page_cache)
        self.assertFalse(self.svc.page_cache)
        self.svc.fix_items()
        self.svc.fix_items()
        self.assertEqual(self.build.n, 2)                  # a test's Service works it out every time
        src = _testenv.service_source()
        main = src[src.index("def main(argv=None):"):]
        self.assertIn("svc.page_cache = True", main)        # the real service: on (not in safe mode)
        self.assertLess(main.index("isinstance(svc.safe_mode, str)"), main.index("svc.page_cache = True"))

    def test_built_once_until_a_file_it_reads_changes(self):
        self.svc.page_cache = True
        self.svc.fix_items()
        self.svc.fix_items()
        self.assertEqual(self.build.n, 1)
        write(os.path.join(self.sd, "fleet.json"), '{"at": "2026-12-04T11:00:00"}')     # a report a job wrote
        self.svc.fix_items()
        self.assertEqual(self.build.n, 2)
        write(os.path.join(self.sd, "fleet.json"), '{"at": "2026-12-04T11:30:00", "x": 1}')
        self.svc.fix_items()
        self.assertEqual(self.build.n, 3)
        write(os.path.join(self.sd, "journals", "j.jsonl"), "{}\n")                     # one folder down
        self.svc.fix_items()
        self.assertEqual(self.build.n, 4)
        with open(self.cpath, "a") as fh:                                                # the config
            fh.write("\n")
        self.svc.fix_items()
        self.assertEqual(self.build.n, 5)
        os.makedirs(os.path.join(self.sd, "other"))
        self.svc.fix_items()
        self.assertEqual(self.build.n, 6)                   # a new folder in the state folder
        os.makedirs(os.path.join(self.sd, "posters", "radarr"))     # 1.2.9: but not the poster cache's own
        self.svc.fix_items()
        self.assertEqual(self.build.n, 6)
        write(os.path.join(self.sd, "posters", "radarr", "1.jpg"), "x")                 # the poster cache: not read
        self.svc.fix_items()
        self.assertEqual(self.build.n, 6)

    def test_the_state_database_counts_its_shared_memory_file_does_not(self):
        """optimizearr.db (statedb) holds journals and state: a write changes it or its -wal; the -shm file changes
        when a reader only reads, so it is left out"""
        self.svc.page_cache = True
        db = os.path.join(self.sd, "optimizearr.db")
        write(db + "-shm", "x")
        self.svc.fix_items()
        n = self.build.n
        write(db + "-shm", "xy")
        self.svc.fix_items()
        self.assertEqual(self.build.n, n)
        write(db + "-wal", "a write")
        self.svc.fix_items()
        self.assertEqual(self.build.n, n + 1)
        write(db, "checkpointed")
        self.svc.fix_items()
        self.assertEqual(self.build.n, n + 2)

    def test_an_atomic_rewrite_of_the_same_size_is_seen(self):
        """a job writes a temp file and renames it over the old one: a new inode even when the size and the
        coarse clock agree"""
        self.svc.page_cache = True
        p = os.path.join(self.sd, "fleet.json")
        write(p, '{"a": 1}')
        self.svc.fix_items()
        st = os.stat(p)
        write(p + ".tmp", '{"a": 2}')
        os.replace(p + ".tmp", p)
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))    # the same time, the same size
        self.svc.fix_items()
        self.assertEqual(self.build.n, 2)

    def test_the_service_state_a_post_and_the_minute(self):
        self.svc.page_cache = True
        self.svc.fix_items()
        with self.svc.lock:
            self.svc.jobs["verify"] = {"rc": 1, "summary": "VERIFY FAILED"}             # a job's result, in memory
        self.svc.fix_items()
        self.assertEqual(self.build.n, 2)
        self.svc.ignored["problem:-:x"] = "forever"                                     # a Hide
        self.svc.fix_items()
        self.assertEqual(self.build.n, 3)
        with self.svc.lock:
            self.svc.running = "fleet"
        self.svc.fix_items()
        self.assertEqual(self.build.n, 4)
        self.svc.page_changed()                                                          # a POST
        self.svc.fix_items()
        self.assertEqual(self.build.n, 5)
        self.clock.advance(minutes=1)        # 1.1.2 (F2-6): not the minute; PAGE_CACHE_MAX_AGE bounds "5 min ago"
        self.svc.fix_items()
        self.assertEqual(self.build.n, 5)
        self.svc.cfg = dict(self.svc.cfg)                                                # a reload
        self.svc.fix_items()
        self.assertEqual(self.build.n, 6)
        self.svc.fix_items()
        self.assertEqual(self.build.n, 6)

    def test_trusted_for_at_most_max_age(self):
        self.svc.page_cache = True
        self.svc.fix_items()
        key, at, val = self.svc._page_memo["fix_items"]
        self.svc._page_memo["fix_items"] = (key, at - S.PAGE_CACHE_MAX_AGE - 1, val)
        self.svc.fix_items()
        self.assertEqual(self.build.n, 2)

    def test_each_caller_gets_its_own_copy(self):
        self.svc.page_cache = True
        a = self.svc.fix_items()
        a[0]["acts"].append(3)
        a[0]["ignored"] = True
        a.append({"id": "more"})
        b = self.svc.fix_items()
        self.assertEqual(self.build.n, 1)
        self.assertEqual(b, [{"id": "problem:-:x", "area": "problem", "what": "x", "acts": [1, 2], "ignored": False}])
        self.assertIsNot(a, b)
        n = self.svc.nav_state()
        n["badges"]["/x"] = 1
        self.assertNotIn("/x", self.svc.nav_state()["badges"])
        self.assertIsInstance(S._page_copy(S.Html("<b>x</b>")), S.Html)

    def test_the_count_and_the_sidebar_are_cached_too(self):
        self.svc.page_cache = True
        nav = Counted(lambda: {"badges": {}, "running": None})
        self.svc._nav_state_build = nav
        for _ in range(3):
            self.svc.nav_state()
            self.svc.fix_problem_count()
        self.assertEqual(nav.n, 1)
        self.assertEqual(self.build.n, 1)
        self.assertEqual(self.svc.fix_problem_count(), S.Service.fix_problem_count(self.svc, self.svc.fix_counts()))

    def test_the_same_answers_as_without_it(self):
        """the real builders (no stand-in): cached or not, the same list, count and sidebar"""
        del self.svc._fix_items_build
        self.svc.problems["job failed: fleet"] = {"msg": "fleet failed (exit 2)", "at": "2026-12-04T11:00:00"}
        plain = (self.svc.fix_items(), self.svc.fix_problem_count(), self.svc.nav_state())
        self.svc.page_cache = True
        for _ in range(2):
            self.assertEqual((self.svc.fix_items(), self.svc.fix_problem_count(), self.svc.nav_state()), plain)

    def test_threads_at_once(self):
        """the page's server is threaded: many requests at once, while a job rewrites a report, never fail and
        never mix one state's value with another's"""
        del self.svc._fix_items_build
        self.svc.page_cache = True
        errors, stop = [], threading.Event()

        def reader():
            try:
                for _ in range(15):
                    self.assertIsInstance(self.svc.fix_items(), list)
                    self.assertIn("badges", self.svc.nav_state())
                    self.svc.fix_problem_count()
            except Exception as e:                       # noqa: BLE001  collected, then failed below
                errors.append(e)

        def writer():
            i = 0
            while not stop.is_set():
                i += 1
                write(os.path.join(self.sd, "fleet.json"), '{"n": %d}' % i)

        w = threading.Thread(target=writer, daemon=True)
        w.start()
        ts = [threading.Thread(target=reader) for _ in range(6)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(60)
        stop.set()
        w.join(10)
        self.assertEqual(errors, [])
        self.svc.page_cache = False
        plain = self.svc.fix_items()
        self.svc.page_cache = True
        self.assertEqual(self.svc.fix_items(), plain)


# ---------------------------------------------------------------- the ETag before the page is built
class EarlyEtag(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service()
        self.svc.page_cache = True
        self.sd = self.cfg["state_dir"]
        # as the service's start does (service_parts/23_main.py, drop_old_snapshots on the main thread): the state
        # database opened from a thread that lives as long as the page. Without it every connection is a request
        # thread's, and on Linux SQLite folds its -wal into the file and deletes it when the last one closes, which
        # the ETag key (a state-folder listing) sees as a change between two asks (macOS's SQLite keeps the -wal)
        st_ = S.statedb.get(self.sd)
        if st_ is not None:
            self.addCleanup(st_.close)
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        self.host = f"127.0.0.1:{self.port}"
        _testenv.serve(self.srv)
        self.req("GET", "/")                # a new service's first page settles what it keeps (the Setup count)
        self.built = []
        real = S.render_fix
        p = unittest.mock.patch.object(S, "render_fix", side_effect=lambda *a, **kw: (self.built.append(1),
                                                                                     real(*a, **kw))[1])
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, headers=None, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=body, headers=dict({"Host": self.host}, **(headers or {})))
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data, {k: v for k, v in r.getheaders()}

    def test_asked_again_unchanged_is_304_without_building(self):
        code, page, h = self.req("GET", "/fix")
        self.assertEqual((code, len(self.built)), (200, 1))
        et = h["ETag"]
        code, body, h2 = self.req("GET", "/fix", {"If-None-Match": et})
        self.assertEqual((code, body, len(self.built)), (304, b"", 1))                  # not built again
        self.assertEqual(h2["ETag"], et)
        self.assertEqual(h2["Cache-Control"], "private, no-cache")
        self.assertEqual(h2["Vary"], "Cookie, Authorization, Accept-Encoding")
        self.assertIn("Content-Security-Policy", h2)                                    # the security headers too
        # 1.1.0: the same CSP the page itself was sent with (the page script's, when its head loads it)
        self.assertEqual(h2["Content-Security-Policy"], h["Content-Security-Policy"])
        self.assertEqual(h["Content-Security-Policy"], S.CSP_SCRIPT if S.script_html() in page.decode() else S.CSP)
        self.assertEqual(self.req("HEAD", "/fix", {"If-None-Match": et})[0], 304)
        self.assertEqual(len(self.built), 1)
        # a stale ETag: the page, built
        code, body, _ = self.req("GET", "/fix", {"If-None-Match": '"0000"'})
        self.assertEqual((code, len(self.built)), (200, 2))
        self.assertIn(b"<html", body)

    def test_a_change_builds_the_page_again(self):
        et = self.req("GET", "/fix")[2]["ETag"]
        write(os.path.join(self.sd, "fleet.json"), '{"at": "2026-12-04T11:00:00"}')
        code = self.req("GET", "/fix", {"If-None-Match": et})[0]
        self.assertEqual(len(self.built), 2)                                             # built: maybe the same page
        self.assertIn(code, (200, 304))
        et = self.req("GET", "/fix")[2]["ETag"]
        n = len(self.built)
        # a POST (even one refused) may change what a page shows: the next page is built
        self.assertEqual(self.req("POST", "/api/stop-sweep")[0], 403)
        self.req("GET", "/fix", {"If-None-Match": et})
        self.assertEqual(len(self.built), n + 1)

    def test_another_request_shape_is_not_answered_from_another(self):
        et = self.req("GET", "/fix")[2]["ETag"]
        for hdrs, path in (({"Cookie": "oa_wide=1"}, "/fix"), ({}, "/fix?tab=notes"),
                           ({"Accept-Encoding": "gzip"}, "/fix")):
            n = len(self.built)
            self.req("GET", path, dict(hdrs, **{"If-None-Match": et}))
            self.assertEqual(len(self.built), n + 1, (hdrs, path))
        # a flash message or a library choice: built every time
        for path in ("/fix?msg=abc", "/fix?lib=radarr", "/fix?error=abc"):
            et = self.req("GET", path)[2].get("ETag")
            n = len(self.built)
            self.req("GET", path, {"If-None-Match": et or '""'})
            self.assertEqual(len(self.built), n + 1, path)

    def test_without_the_cache_the_page_is_built_then_compared(self):
        self.svc.page_cache = False
        et = self.req("GET", "/fix")[2]["ETag"]
        self.assertEqual(self.req("GET", "/fix", {"If-None-Match": et})[0], 304)       # as before 1.1.0
        self.assertEqual(len(self.built), 2)

    def test_status_and_its_json_too(self):
        for path in ("/?stay=1", "/api/status", "/changes"):
            et = self.req("GET", path)[2]["ETag"]
            code, body, _ = self.req("GET", path, {"If-None-Match": et})
            self.assertEqual((code, body), (304, b""), path)

    def test_the_login_is_checked_first(self):
        code, _, h = self.req("POST", "/settings/password", {
            "Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://{self.host}",
            "Accept": "text/html"}, urllib.parse.urlencode({"code": self.svc.setup_code(), "new": PW, "again": PW}))
        self.assertEqual(code, 303)
        ck = {"Cookie": h["Set-Cookie"].split(";")[0]}
        code, _, h = self.req("GET", "/fix", ck)
        self.assertEqual(code, 200)
        et = h["ETag"]
        self.assertEqual(self.req("GET", "/fix", dict(ck, **{"If-None-Match": et}))[0], 304)
        # no cookie: the login, never the 304
        self.assertNotEqual(self.req("GET", "/fix", {"If-None-Match": et})[0], 304)
        # logged out: the old cookie ends with every session, and gets the login, not the 304
        self.req("POST", "/logout", dict(ck, **{"Origin": f"http://{self.host}",
                                                "Content-Type": "application/x-www-form-urlencoded"}), "")
        self.assertNotEqual(self.req("GET", "/fix", dict(ck, **{"If-None-Match": et}))[0], 304)

    def test_request_key_skips_only_cache_headers(self):
        self.assertEqual(S.PAGE_ETAG_SKIP_HEADERS, {"if-none-match", "if-modified-since", "cache-control", "pragma",
                                                    "connection", "keep-alive"})
        for q in ("lib=x", "a=1&msg=y", "error=z", "note=n", "info=i"):
            self.assertTrue(S.PAGE_ETAG_SKIP_Q_RX.search(q), q)
        for q in ("", "tab=notes", "library=x", "stay=1"):
            self.assertFalse(S.PAGE_ETAG_SKIP_Q_RX.search(q), q)
        # only read-only pages, none with a confirm or a form that carries a one-time value
        self.assertEqual(S.PAGE_ETAG_PATHS, {"/", "/fix", "/changes", "/api/status", "/api/summary", "/api/changes",
                                             "/api/fix"})

    def test_the_early_304_repeats_its_own_pages_csp_however_many_pages_were_sent(self):
        # the CSP is kept with the ETag (no side map that a clear can wipe): a page sent with the page script's CSP
        # gets the same CSP on its early 304 after many other pages were answered
        code, _, h = self.req("GET", "/fix")
        self.assertEqual(code, 200)
        self.assertEqual(h["Content-Security-Policy"], S.CSP_SCRIPT)
        for i in range(S.PAGE_ETAG_KEEP - 10):
            self.svc.page_etag_store(f"other{i}", "k", f'"o{i}"', S.CSP)
        code, body, h2 = self.req("GET", "/fix", {"If-None-Match": h["ETag"]})
        self.assertEqual((code, body, len(self.built)), (304, b"", 1))
        self.assertEqual(h2["Content-Security-Policy"], S.CSP_SCRIPT)
        self.assertFalse(hasattr(S, "_ETAG_CSP"))
        # what a lookup gives back: the ETag and its own CSP; a request it doesn't know: neither
        self.svc.page_etag_store("r", self.svc.page_state_key(), '"x"', S.CSP_SCRIPT_DIALOG)
        self.assertEqual(self.svc.page_etag_lookup("r")[1:], ('"x"', S.CSP_SCRIPT_DIALOG))
        self.assertEqual(self.svc.page_etag_lookup("nope")[1:], (None, None))
        # stored without one: the script-free CSP (fails safe)
        self.svc.page_etag_store("r2", self.svc.page_state_key(), '"y"')
        self.assertEqual(self.svc.page_etag_lookup("r2")[2], S.CSP)

    def test_remembers_a_bounded_number_of_requests(self):
        for i in range(S.PAGE_ETAG_KEEP + 20):
            self.svc.page_etag_store(f"r{i}", "k", f'"{i}"')
        self.assertEqual(len(self.svc._page_etags), S.PAGE_ETAG_KEEP)
        self.assertNotIn("r0", self.svc._page_etags)


# ---------------------------------------------------------------- the arrtool launcher
class Launcher(unittest.TestCase):
    def test_argv_swaps_only_arrtool(self):
        self.assertEqual(S.launch_argv([sys.executable, S.ARRTOOL, "doctor"]), [sys.executable, S.ARRTOOL_MAIN, "doctor"])
        self.assertEqual(S.launch_argv(["python3", S.ARRTOOL]), ["python3", S.ARRTOOL_MAIN])
        for other in ([sys.executable, "-I", "-S", "-c", "x"], ["cp", "a", "b"], [sys.executable], []):
            self.assertEqual(S.launch_argv(other), other)
        args = [sys.executable, S.ARRTOOL, "fleet"]
        S.launch_argv(args)
        self.assertEqual(args[1], S.ARRTOOL)                       # the caller's list (its log line) is unchanged
        with unittest.mock.patch.object(S, "ARRTOOL_MAIN", os.path.join(ROOT, "no-such-launcher.py")):
            self.assertEqual(S.launch_argv([sys.executable, S.ARRTOOL, "x"]), [sys.executable, S.ARRTOOL, "x"])

    def test_every_child_start_goes_through_it(self):
        src = _testenv.service_source()
        self.assertEqual(len(re.findall(r"subprocess\.(?:run|Popen)\(", src)), 7)   # six arrtool starts, a regex child
        self.assertEqual(len(re.findall(r"subprocess\.(?:run|Popen)\(launch_argv\(args\)", src)), 6)
        seen = []
        fake = lambda args, **kw: seen.append(args) or subprocess.CompletedProcess(args, 0, "", "")  # noqa: E731
        with unittest.mock.patch.object(S.subprocess, "run", side_effect=fake):
            S.Service._run_explain([sys.executable, S.ARRTOOL, "explain"])
            S.Service._run_np([sys.executable, S.ARRTOOL, "now-playing"])
            S.Service._run_key_test([sys.executable, S.ARRTOOL, "test-key"])
            S.Service._run_import([sys.executable, S.ARRTOOL, "import"], b"")
        self.assertEqual([a[1] for a in seen], [S.ARRTOOL_MAIN] * 4)
        act = unittest.mock.MagicMock()
        act.return_value.communicate.return_value = ("", "")
        with unittest.mock.patch.object(S.subprocess, "Popen", act):
            S.Service._run_act([sys.executable, S.ARRTOOL, "act"], 5)
        self.assertEqual(act.call_args[0][0], [sys.executable, S.ARRTOOL_MAIN, "act"])
        pop = unittest.mock.MagicMock()
        pop.return_value.stdout = io.StringIO("")
        log = unittest.mock.MagicMock()
        with unittest.mock.patch.object(S.subprocess, "Popen", pop):
            S.Runner([sys.executable, S.ARRTOOL]).spawn(["doctor"], log, None).t.join(5)
        self.assertEqual(pop.call_args[0][0], [sys.executable, S.ARRTOOL_MAIN, "doctor"])
        self.assertIn("arrtool doctor", log.write.call_args_list[0][0][0])     # the log line names arrtool, as before

    def test_it_runs_arrtool_exactly_as_the_script_does(self):
        for args in (["--help"], ["no-such-command"]):
            a = subprocess.run([sys.executable, S.ARRTOOL] + args, capture_output=True, text=True, timeout=60, cwd=ROOT)
            b = subprocess.run([sys.executable, S.ARRTOOL_MAIN] + args, capture_output=True, text=True, timeout=60,
                               cwd=ROOT)
            self.assertEqual((a.returncode, a.stdout, a.stderr), (b.returncode, b.stdout, b.stderr), args)
        self.assertEqual(b.returncode, 2)
        self.assertIn("usage: arrtool.py", b.stderr)                    # the owner's command in the usage line

    def test_the_script_and_the_launcher_share_one_entry(self):
        import arrtool
        src = _testenv.read(arrtool.__file__)
        self.assertTrue(src.rstrip().endswith('if __name__ == "__main__":\n    run_script()'))
        body = src[src.index("def run_script():"):]
        self.assertIn("signal.signal(signal.SIGTERM, _on_sigterm)", body)    # SIGTERM ends a run cleanly
        self.assertIn("sys.exit(3)", body)                                    # a crash is not "found something"
        main = _testenv.read(S.ARRTOOL_MAIN)
        self.assertIn("import arrtool", main)
        self.assertIn("arrtool.run_script()", main)

    def test_the_image_ships_and_compiles_it(self):
        df = _testenv.read(os.path.join(ROOT, "Dockerfile"))
        copy_line = next(ln for ln in df.splitlines() if ln.startswith("COPY arrtool.py"))
        self.assertIn("arrtool_main.py", copy_line.split())
        comp = next(ln for ln in df.splitlines() if "py_compile" in ln)
        self.assertIn("/app/arrtool.py", comp)                        # the .pyc the launcher's import loads
        self.assertIn("/app/arrtool_main.py", comp)
        self.assertIn("/app/service_parts/*.py", comp)                # service.py's parts load from their .pyc too


# ---------------------------------------------------------------- ruff in CI
class Ruff(unittest.TestCase):
    def test_ruff_is_pinned_and_narrow(self):
        wf = _testenv.read(os.path.join(ROOT, ".github", "workflows", "image.yml"))
        test_job = wf.split("\n  test:\n")[1].split("\n  image-check:\n")[0]
        self.assertRegex(test_job, r"ruff==\d+\.\d+\.\d+ --hash=sha256:[0-9a-f]{64}")
        self.assertIn("--require-hashes", test_job)
        self.assertIn("ruff check .", test_job)
        self.assertNotIn("ruff format", wf)
        conf = _testenv.read(os.path.join(ROOT, "ruff.toml"))
        self.assertIn('select = ["E9", "F"]', conf)
        self.assertIn('target-version = "py314"', conf)
        self.assertNotIn("ruff", _testenv.read(os.path.join(ROOT, "Dockerfile")))   # never in the image


if __name__ == "__main__":
    unittest.main()
