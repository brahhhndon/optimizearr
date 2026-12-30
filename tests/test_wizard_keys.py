"""The first-day owner: the wizard tests a key at the address typed beside it, the done page
lists every key still missing, a missing key is named as a Settings → Keys slot (never "export"), and fixing a key
lets the checks run again at once. Offline: every arrtool the page would start is stubbed.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, datetime, http.server, io, json, os, re, subprocess, sys, tempfile, threading, time, types, unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_page_routes as PR  # noqa: E402

SRC = _testenv.service_source()
TYPED = "http://10.0.0.5:7878"


class MissingKeyWords(unittest.TestCase):
    def model(self, store=None):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        if store is not None:
            with open(os.path.join(d, T.SECRETS_FILE), "w") as fh:
                json.dump(store, fh)
        c = {"connection": {"method": "static"},
             "instances": {"cleantree": {"app": "radarr", "url": "http://cleantree:7878", "api_key_env": "CT_KEY"}}}
        return types.SimpleNamespace(c=c, config_path=os.path.join(d, "instances.json"))

    def test_never_export_and_names_the_keys_slot(self):
        w = T.missing_keys_words(self.model(), [("cleantree", "CT_KEY")])
        self.assertNotIn("xport", w)
        self.assertIn("Settings → Keys", w)
        self.assertIn("cleantree (CT_KEY)", w)
        self.assertIn("No key is saved for cleantree", S.error_fix_html("STOP: " + w, lib="cleantree"))

    def test_a_key_saved_for_an_old_address_says_so(self):
        m = self.model({"keys": {"CT_KEY": {"value": "x" * 32, "urls": ["http://old:7878"]}}})
        w = T.missing_keys_words(m, [("cleantree", "CT_KEY")])
        self.assertIn("old address", w)
        self.assertIn("save it again", w)
        self.assertIn("Save it again on Settings → Keys", S.error_fix_html(w))

    def test_draft_urls_only_for_a_library_in_the_config(self):
        c = {"instances": {"cleantree": {"app": "radarr", "url": "http://cleantree:7878"}}}
        T.draft_urls(c, [f"cleantree={TYPED}/"])
        self.assertEqual(c["instances"]["cleantree"]["url"], TYPED)
        for bad in ("other=http://a:1", "cleantree=ftp://a", "cleantree=http://u:p@a:1", "cleantree"):
            with self.assertRaises(T.Abort):
                T.draft_urls(c, [bad])
        self.assertEqual(S.draft_url_args({"cleantree": TYPED, "x y": TYPED}), ["--url", f"cleantree={TYPED}"])


class KeysBase(PR.Base):
    def setUp(self):
        super().setUp()
        self.svc.cfg.setdefault("connection", {})["method"] = "static"
        self.tests = []
        self.rc = 0

        def keys(args, *a, **k):
            self.tests.append(args)
            ok = self.rc == 0
            return subprocess.CompletedProcess(args, self.rc, (
                "  OK     radarr API key: Radarr 5.14 answered\nTEST KEY: OK RADARR_API_KEY\n" if ok else
                f"  FAILED radarr API key: not reachable at {TYPED}\nTEST KEY: FAILED RADARR_API_KEY\n"), "")
        self.svc.key_runner = keys

    def go(self, **f):
        return self.post(S.WIZARD_POST, dict({"step": "2"}, **f))

    def store(self):
        with open(T.secrets_path(self.svc.config_path)) as fh:
            return json.load(fh)


class WizardKeys(KeysBase):
    def test_save_and_test_uses_the_typed_address_and_keeps_it(self):
        code, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/wizard?step=2&msg="), h["Location"])
        _, draft = self.svc.wizard_current()
        self.assertEqual(draft["libs"]["radarr"]["url"], TYPED)                 # the address is kept
        self.assertEqual(self.store()["keys"]["RADARR_API_KEY"]["urls"], [TYPED])   # the key saved for it
        args = self.tests[-1]
        self.assertIn("test-key", args)
        self.assertEqual(args[args.index("--url") + 1], f"radarr={TYPED}")     # tested there
        kt = self.svc.wizard_load()["keytest"]["radarr"]
        self.assertEqual({k: kt[k] for k in ("ok", "url")}, {"ok": True, "url": TYPED})
        self.assertIsNotNone(S.parse_iso(kt.get("at")))       # its time: a pass after the Apps check clears its note
        page = self.req("GET", "/wizard?step=2", self.ck)[1].decode()
        self.assertIn("saved, works", page)
        self.assertNotIn("k" * 32, page + json.dumps(self.svc.wizard_load()))

    def test_a_failed_test_is_red_and_the_row_says_so(self):
        self.rc = 1
        code, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        self.assertIn("&error=", h["Location"])
        page = self.req("GET", "/wizard?step=2", self.ck)[1].decode()
        # a typed key that fails its test isn't kept: the row still asks for one
        self.assertNotIn("saved, test failed", page)
        # Round 26 J4: the field and its button on one line, the key's state under them
        self.assertIn("<span class=wkf><input type=password name='key~radarr'", page)
        self.assertIn("<div class=wkpill><span class='pill p-warn'>needed</span></div>", page)

    def test_next_saves_and_tests_a_typed_key(self):
        code, _, h = self.go(go="next", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        self.assertTrue(h["Location"].startswith("/wizard?step=3&msg="), h["Location"])
        self.assertEqual(len(self.tests), 1)

    def test_empty_key_with_nothing_saved_asks_for_it(self):
        code, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED})
        self.assertIn("&error=", h["Location"])
        self.assertEqual(self.tests, [])

    def test_profiles_are_read_at_the_typed_address(self):
        self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        seen = []
        self.svc.profile_usage = lambda names, fresh=False, draft=None, host=None: (
            seen.append(draft) or {"libraries": {n: {"app": "radarr", "profiles": []} for n in names}})
        self.post(S.WIZARD_POST, {"step": "4", "go": "profiles"})
        self.assertEqual(seen[-1].get("radarr"), TYPED)

    def test_step_3_says_what_the_profiles_already_score(self):
        """UI-FIRSTRUN-4: the profiles are read as step 2 is left, so the warning is there when the type is picked"""
        usage = {"libraries": {"radarr-archive": {"app": "radarr", "error": None, "profiles": [
            {"name": "HD", "titles": 9, "formats": ["HD Bluray Tier 01", "Remux Tier 01"]}]}}}
        self.svc.explain_runner = lambda args: subprocess.CompletedProcess(args, 0, json.dumps(usage) + "\n", "")
        code, _, h = self.go(go="next", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        self.assertTrue(h["Location"].startswith("/wizard?step=3"), h["Location"])
        page = self.req("GET", "/wizard?step=3", self.ck)[1].decode()
        self.assertIn("already score 2 formats of their own (HD Bluray Tier 01, Remux Tier 01)", page)

    def test_a_failed_read_never_stops_step_2(self):
        def fails(args):
            raise subprocess.TimeoutExpired(args, 1)
        self.svc.explain_runner = fails
        code, _, h = self.go(go="next", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        self.assertTrue(h["Location"].startswith("/wizard?step=3&msg="), h["Location"])

    def test_step_bar_is_amber_while_a_key_is_missing(self):
        page = self.req("GET", "/wizard?step=3", self.ck)[1].decode()
        self.assertIn("class=warnst", page)


class PutRightInItsRow(KeysBase):
    """a key or an address step 2 refused is put right in its row: Settings → Keys would test the address the config
    still has, where the right key fails too"""
    ERRORS = (("HTTP 401 (wrong API key, or a proxy in front wants its own login)", "refused the key", "key"),
              ("<urlopen error [Errno 111] Connection refused>", "Nothing answered", "down"),
              ("timed out", "didn't answer in time", "timeout"),
              ("<urlopen error [Errno -2] Name or service not known>", "wasn't found", "dns"))

    def answer(self, err):
        words = T.conn_words("Radarr", err, TYPED, "radarr")
        self.svc.key_runner = lambda args, *a, **k: subprocess.CompletedProcess(
            args, 1, f"  FAILED Radarr API key (library: radarr): {words}\nTEST KEY: FAILED RADARR_API_KEY\n", "")

    def box(self, h):
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        return re.search(r"<section class=bad id=msg.*?</section>", page, re.S).group(0)

    def test_the_answer_names_the_row_and_links_nowhere(self):
        for err, said, kind in self.ERRORS:
            with self.subTest(kind=kind):
                self.answer(err)
                box = self.box(self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32})[2])
                self.assertIn(S._e("the typed key wasn't kept"), box)
                self.assertIn(S._e(said), box)
                self.assertIn(S._e(S.WIZ_ROW_FIX[kind]), box)
                self.assertNotIn("/settings", box)
                self.assertNotIn(S.KEYS_PAGE_WORDS, box)

    def test_two_refused_keys_keep_their_sentences_apart_from_the_exact_errors(self):
        plain, exact = S.split_said(S.said_join([S.said_with("radarr: no.", "HTTP 401"), "sonarr: paste it.",
                                                 S.said_with("r2: no.", "timed out")]))
        self.assertEqual((plain, exact), ("radarr: no. sonarr: paste it. r2: no.", "HTTP 401 · timed out"))

    def test_settings_keys_says_the_keys_name_whole(self):
        """the name's own brackets ("library: radarr") were read as the lead of the error"""
        self.answer(self.ERRORS[3][0])
        _, _, h = self.post("/settings/key", {"env": "RADARR_API_KEY", "value": "k" * 32})
        t = self.svc.flash[re.search(r"error=([0-9a-f]+)", h["Location"]).group(1)]
        plain, fix, exact = S.flash_err_parts(t)
        self.assertRegex(plain, r"\A[^:]*(?:\(library: radarr\))? saved, but it failed its test\. The host name")
        self.assertIn("tab=libraries", fix)                       # there the address is on another tab
        self.assertIn("Name or service not known", exact)

    def test_save_and_test_on_one_row_says_the_other_key_wasnt_saved(self):
        for rc, at in ((0, "msg="), (1, "error=")):
            self.rc = rc
            _, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32, "key~sonarr": "n" * 32})
            self.assertIn(at, h["Location"])
            self.assertIn(S._e("The key you typed for sonarr wasn't saved: paste it again."),
                          self.req("GET", h["Location"], self.ck)[1].decode())
            self.assertNotIn("SONARR_API_KEY", self.store()["keys"])

    def test_a_key_in_use_says_that_the_library_waits_for_the_save(self):
        self.svc.save_key("RADARR_API_KEY", "o" * 32)                                   # the one the jobs use now
        _, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        self.assertIn(S._e("radarr isn't read until you save this setup"), page)
        self.assertEqual(T.saved_key_state(self.svc.cfg, self.store(), "RADARR_API_KEY"), "moved")
        # the second time nothing new stops, and a first key never stopped anything
        _, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "n" * 32})
        self.assertNotIn("until you save this setup", self.req("GET", h["Location"], self.ck)[1].decode())

    def test_the_configs_own_address_says_nothing_of_waiting(self):
        self.svc.save_key("RADARR_API_KEY", "o" * 32)
        _, _, h = self.go(go="key~radarr", **{"url~radarr": self.svc.cfg["instances"]["radarr"]["url"],
                                              "key~radarr": "k" * 32})
        self.assertNotIn("until you save this setup", self.req("GET", h["Location"], self.ck)[1].decode())


class UrlBaseLeftOut(KeysBase):
    """an address without the app's URL Base: Radarr sends a read on to it (307) and it would pass, while every write
    fails. The test names the address and never follows it with the key"""
    BASE = "/radarr"

    def setUp(self):
        super().setUp()
        self.asked = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.asked.append((self.path, self.headers.get("X-Api-Key")))
                if self.path.startswith("/radarr/"):
                    body = json.dumps({"appName": "Radarr", "version": "5.14.0.1"}).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return self.wfile.write(body)
                self.send_response(307)
                self.send_header("Location", outer.BASE + self.path)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.at = f"http://127.0.0.1:{srv.server_port}"

    def key_test(self, url):
        m = types.SimpleNamespace(c={"connection": {"method": "static"}, "decisions": {}, "instances": {
            "radarr": {"url": url, "api_key_env": "RADARR_API_KEY", "app": "radarr"}}})
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"RADARR_API_KEY": "k" * 32}), contextlib.redirect_stdout(out):
            rc = T.cmd_test_key(m, types.SimpleNamespace(env="RADARR_API_KEY"))
        return rc, out.getvalue()

    def test_the_test_names_the_address_and_sends_the_key_nowhere_else(self):
        rc, out = self.key_test(self.at)
        self.assertEqual(rc, 1)
        self.assertIn(f"Radarr answers at {self.at}/radarr, not at {self.at}: its URL Base is missing", out)
        self.assertIn(f"\n  ADDRESS {self.at}/radarr\n", out)
        self.assertNotIn("k" * 32, out)
        self.assertEqual([p for p, _k in self.asked], ["/api/v3/system/status"])         # the redirect isn't followed
        rc, out = self.key_test(self.at + "/radarr")
        self.assertEqual((rc, "ADDRESS" in out), (0, False), out)

    def test_only_the_same_path_under_a_base_counts(self):
        tail = "/api/v3/system/status"
        for new, want in ((f"http://h:1/radarr{tail}", "http://h:1/radarr"), (f"http://h:1/a/b{tail}", "http://h:1/a/b"),
                          (f"http://h:1{tail}", ""), ("http://h:1/login", ""), (f"http://other:1/radarr{tail}", ""),
                          (f"http://h:2/radarr{tail}", ""), (f"https://h:1/radarr{tail}", ""),
                          (f"http://u:p@h:1/radarr{tail}", ""), (f"http://h:1/radarr{tail}?x=1", ""),
                          (f"http://h:1/../x{tail}", ""), (f"http://h:1/a b{tail}", ""), (f"http://h:1//x{tail}", "")):
            with self.subTest(new=new):
                self.assertEqual(T.redirected_base(f"http://h:1{tail}", new, tail), want)
        self.assertEqual(T.redirected_base(f"http://h:1/old{tail}", f"http://h:1/radarr/old{tail}", tail),
                         "http://h:1/radarr")                       # Radarr puts its base before the whole path

    def test_ping_names_it_too_and_the_first_start_counts_it_as_an_answer(self):
        self.assertEqual(S._ping_status(self.at + "/ping"), 307)
        self.assertEqual(S._ping_status(self.at + "/ping", base=True), self.at + "/radarr")
        self.assertEqual(S._ping_status(self.at + "/radarr/ping", base=True), "")
        port = int(self.at.rsplit(":", 1)[1])
        self.assertEqual(S.probe_arr_host([port], route=os.devnull), "127.0.0.1")
        self.BASE = "/login?next="                                 # a login page isn't one
        self.assertIsNone(S.probe_arr_host([port], route=os.devnull))

    def step2(self):
        return self.req("GET", "/wizard?step=2", self.ck)[1].decode()

    def test_the_row_offers_it_and_only_a_press_uses_it(self):
        self.svc.key_runner = lambda args, *a, **k: subprocess.CompletedProcess(
            args, 1, f"  FAILED Radarr API key (library: radarr): Radarr answers at {TYPED}/radarr, not at {TYPED}: its URL "
            f"Base is missing from the address. (HTTP 307, redirected to its URL Base)\n  ADDRESS {TYPED}/radarr\n"
            "TEST KEY: FAILED RADARR_API_KEY\n", "")
        _, _, h = self.go(go="key~radarr", **{"url~radarr": TYPED, "key~radarr": "k" * 32})
        self.assertIn("Press the button under its address", self.req("GET", h["Location"], self.ck)[1].decode())
        self.assertIn(f"value='base~radarr'>Use {TYPED}/radarr<", self.step2())
        self.assertEqual(self.svc.wizard_current()[1]["libs"]["radarr"]["url"], TYPED)          # not by itself
        self.go(go="base~radarr", **{"url~radarr": TYPED})
        self.assertEqual(self.svc.wizard_current()[1]["libs"]["radarr"]["url"], TYPED + "/radarr")
        self.assertNotIn("base~radarr", self.step2())                                       # used: the button goes
        _, _, h = self.go(go="base~nobody", **{"url~radarr": TYPED})
        self.assertIn("error=", h["Location"])

    def test_next_names_it(self):
        self.svc.url_ping = lambda u: 307
        self.svc.url_base = lambda u: u + "/radarr" if u == TYPED else ""
        _, _, h = self.go(go="next", **{"url~radarr": TYPED})
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        self.assertIn(f"radarr answers at {TYPED}/radarr, not at {TYPED}", page)
        self.assertIn(f"value='base~radarr'>Use {TYPED}/radarr<", page)

    def test_next_again_goes_on_from_an_old_address_with_a_question_mark(self):
        """the state keeps such an address without its ? part: it is the one said, so the second Next goes on"""
        self.svc.cfg["instances"]["radarr"]["url"] = TYPED + "/?x=1"
        self.svc.url_ping = lambda u: 200 if "x=1" not in u else None
        self.svc.url_base = lambda u: ""
        _, _, h = self.go(go="next")
        self.assertIn("step=2&error=", h["Location"])
        _, _, h = self.go(go="next")
        self.assertIn("step=3", h["Location"])

    def test_a_saved_state_offers_only_the_same_server(self):
        for to, kept in ((TYPED + "/radarr", True), ("http://10.0.0.6:7878/radarr", False), ("javascript:x", False),
                         ("http://u:p@10.0.0.5:7878/radarr", True)):
            b = S.wizard_clean({"bases": {"radarr": {"from": TYPED, "to": to}}}).get("bases")
            self.assertEqual(b, {"radarr": {"from": TYPED, "to": TYPED + "/radarr"}} if kept else None, to)


class SideBySide(KeysBase):
    """1.3.0 (F14-7): one app that hangs doesn't hold up the others, and never more than four at once"""
    def test_keys_and_pings(self):
        for i in range(6):
            self.go(go="addhand", new_name=f"lib-{i}", new_app="radarr", new_url=f"http://10.0.0.9:{7900 + i}")
        now_, most, lock, four = [0], [0], threading.Lock(), threading.Barrier(4)

        def busy():
            with lock:
                now_[0] += 1
                most[0] = max(most[0], now_[0])
            if sum(calls) < 4:
                calls.append(1)
                four.wait(20)                                   # passes only when four are out at the same time
            time.sleep(.02)
            with lock:
                now_[0] -= 1
        calls = []

        def key(args, *a, **k):
            busy()
            bad = "LIB_3_API_KEY" in args
            return subprocess.CompletedProcess(args, int(bad), "FAILED Radarr: refused\n" if bad else "OK Radarr\n", "")
        self.svc.key_runner = key
        _, _, h = self.go(go="next", **{f"key~lib-{i}": f"{i}" * 32 for i in range(6)})
        self.assertIn("step=2&error=", h["Location"])
        self.assertEqual(most[0], 4)
        self.assertEqual({n: v["ok"] for n, v in self.svc.wizard_current()[0]["keytest"].items()},
                         {f"lib-{i}": i != 3 for i in range(6) if i != 3})
        kept = self.store()["keys"]                             # each key under its own library, the refused one not kept
        self.assertEqual({e: v["value"][:1] for e, v in kept.items()}, {f"LIB_{i}_API_KEY": str(i) for i in range(6) if i != 3})
        self.assertFalse(self.svc.key_test_lock.locked())
        calls.clear()
        most[0] = 0

        def ping(u):
            busy()
            return 200
        self.svc.url_ping = ping
        _, _, h = self.go(go="next")
        self.assertIn("step=3", h["Location"])
        self.assertEqual(most[0], 4)


class HandAddedKey(KeysBase):
    """step 2's Add one by hand: the new library's row is in the table above at once, with the same key field, and
    its key goes through the same Save and test (saved for its own address, tested there in a run-only config)"""
    HAND = "http://10.0.0.9:7878"
    KEY = "h" * 32

    def add(self):
        code, _, h = self.go(go="addhand", new_name="radarr_4k", new_app="radarr", new_url=self.HAND)
        self.assertEqual(code, 303, h)

    def test_the_eleventh_stays_and_one_too_many_is_refused(self):
        """1.3.0 (F14-4): the 11th was dropped while the page said it was in the draft"""
        n = 30 - len(self.svc.cfg["instances"])
        self.assertGreater(n, 10)
        for i in range(n):
            _, _, h = self.go(go="addhand", new_name=f"lib-{i}", new_app="radarr", new_url=f"http://10.0.0.9:{7900 + i}")
            self.assertIn("msg=", h["Location"], i)
        names = [m["name"] for m in self.svc.wizard_current()[1]["manual"]]
        self.assertEqual(names, [f"lib-{i}" for i in range(n)])
        _, _, h = self.go(go="addhand", new_name="one-more", new_app="radarr", new_url="http://10.0.0.9:7999")
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        self.assertIn("at most 30 libraries", page)
        self.assertEqual(len(self.svc.wizard_current()[1]["manual"]), n)

    def test_its_row_has_a_key_field_at_once(self):
        self.add()
        page = self.req("GET", "/wizard?step=2", self.ck)[1].decode()
        table = page[page.index("<table class='wlibs cards'>"):]
        table = table[:table.index("</table>")]
        self.assertIn("<input type=password name='key~radarr_4k'", table)
        self.assertIn("<button name=go value='key~radarr_4k'>Save and test</button>", table)
        self.assertIn(self.HAND, table)
        self.assertIn("its row appears in the table above with a field for its API key", page)

    def test_save_and_test_stores_it_the_same_way(self):
        self.add()
        code, _, h = self.go(go="key~radarr_4k", **{"key~radarr_4k": self.KEY})
        self.assertTrue(h["Location"].startswith("/wizard?step=2&msg="), h["Location"])
        saved = self.store()["keys"]["RADARR_4K_API_KEY"]
        self.assertEqual(saved["value"], self.KEY)                         # secrets.json, through save_key
        self.assertEqual(saved["urls"], [self.HAND])                       # for the address it was added with
        args = self.tests[-1]
        self.assertEqual(args[args.index("test-key") + 1], "RADARR_4K_API_KEY")
        self.assertEqual(args[args.index("--draft-lib") + 1], f"radarr_4k=radarr=RADARR_4K_API_KEY={self.HAND}")
        self.assertNotIn("radarr_4k", (self.svc.cfg.get("instances") or {}))     # the config waits for Save
        page = self.req("GET", "/wizard?step=2", self.ck)[1].decode()
        self.assertIn("saved, works", page)
        logs = ""
        for root, _d, files in os.walk(self.svc.state_dir):
            for fn in files:
                if fn != T.SECRETS_FILE:
                    with open(os.path.join(root, fn), errors="replace") as fh:
                        logs += fh.read()
        self.assertNotIn(self.KEY, page + h["Location"] + json.dumps(self.svc.wizard_load()) + logs)

    def test_next_saves_a_key_typed_in_its_row(self):
        self.add()
        self.go(go="next", **{"key~radarr_4k": self.KEY})
        self.assertIn("RADARR_4K_API_KEY", self.store()["keys"])

    def test_a_name_not_on_the_step_is_refused(self):
        code, _, h = self.go(go="key~radarr_4k", **{"key~radarr_4k": self.KEY})
        self.assertIn("&error=", h["Location"])
        self.assertEqual(self.tests, [])


class DraftLib(unittest.TestCase):
    def test_adds_a_run_only_library_and_refuses_the_rest(self):
        c = {"instances": {"radarr": {"app": "radarr"}}}
        T.draft_lib(c, f"radarr_4k=radarr=R4K_KEY={TYPED}/")
        self.assertEqual(c["instances"]["radarr_4k"], {"app": "radarr", "mode": "protect", "url": TYPED,
                                                       "api_key_env": "R4K_KEY"})
        for bad in (f"radarr=radarr=R_KEY={TYPED}", f"x=lidarr=X_KEY={TYPED}", f"x=radarr=PATH={TYPED}",
                    f"x=radarr=lower={TYPED}", "x=radarr=X_KEY=ftp://a", "x=radarr=X_KEY", "../x=radarr=X_KEY=http://a:1"):
            with self.assertRaises(T.Abort):
                T.draft_lib(dict(c), bad)
        self.assertEqual(S.draft_lib_args({"name": "a b", "app": "radarr", "env": "X_KEY", "url": TYPED}), [])

    def test_refuses_another_librarys_key_variable(self):
        c = {"instances": {"radarr": {"app": "radarr", "api_key_env": "RADARR_API_KEY"}}}
        with self.assertRaises(T.Abort) as e:
            T.draft_lib(c, f"radarr_4k=radarr=RADARR_API_KEY={TYPED}")
        self.assertIn("already another library's key variable", str(e.exception))
        self.assertNotIn("radarr_4k", c["instances"])


class DonePage(unittest.TestCase):
    def test_moved_keys_are_still_needed(self):
        rows = [{"env": "CT_KEY", "labels": ["cleantree API key"], "state": "moved"},
                {"env": "OK_KEY", "labels": ["ok"], "state": "saved"}]
        h = S.render_wizard_done({"jobs": {}}, {}, None, rows, ["cleantree"])
        self.assertIn("Keys still needed", h)
        self.assertIn("CT_KEY", h)
        self.assertIn("saved for the old address", h)
        self.assertNotIn("OK_KEY", h)


class AfterKey(C.ServiceBase):
    def test_a_good_key_reruns_what_stopped_on_it_and_clears_the_stale_failure(self):
        svc = self.service(jobs={"fleet": {"every_hours": 6}, "audit": {"at": "05:00"}})
        unset = "STOP: no key for radarr (RADARR_API_KEY): save it on the page's Settings → Keys"
        for n in ("fleet", "audit", "queue-clean"):
            svc.jobs[n] = dict(svc.jobs.get(n) or {}, rc=2, summary=unset, last=S.iso(self.clock()))
        svc.run_now_at["fleet"] = self.clock()                    # just pressed: would wait
        self.clock.advance(seconds=30)
        q = svc.after_key_ok()
        self.assertIn("fleet", q)
        self.assertIn("audit", q)
        self.assertNotIn("queue-clean", q)                         # a writer is never queued
        st = svc.status()
        self.assertTrue(st["jobs"]["queue-clean"]["key_fixed"])
        self.assertNotIn("jobs failing", S.needs_you_html(st))
        again = S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)
        self.assertTrue(again.status()["jobs"]["queue-clean"]["key_fixed"])     # kept across a restart

    def test_one_limit_for_run_now(self):
        self.assertEqual(S.RUN_NOW_EVERY, S.TOOLBAR_REFRESH_EVERY)


class StatusWords(unittest.TestCase):
    def test_missing_key_problem_has_the_keys_button(self):
        h = S.alert_fix_html("job fleet", "no key for radarr (RADARR_API_KEY): save it on the page's Settings → Keys")
        self.assertIn("href='/settings?tab=keys'", h)
        self.assertNotIn("tab=keys", S.alert_fix_html("job fleet", "timed out"))

    def test_failing_jobs_said_once_with_a_link(self):
        st = {"jobs": {"drift": {"enabled": True, "rc": 2, "last": "2026-12-10T10:00:00", "summary": "STOP: x"}},
              "to_fix": {}, "strip": {}}
        h = S.needs_you_html(st)
        # said once, as its Broken now row, with a link to its log
        self.assertEqual(h.count(" failed</b>"), 1)
        self.assertIn("href='/system/logs?job=drift'>Its log", h)

    def test_apps_tile_says_the_check_failed(self):
        st = {"jobs": {"fleet": {"enabled": True, "rc": 2, "summary": "STOP: no key for radarr (X)"}}, "strip": {}}
        h = S.status_tiles(st)
        self.assertIn("check failed", h)
        self.assertNotIn("not checked yet", h)

    def test_apps_tile_names_the_check(self):
        fl = S.fleet_summary({"instances": {"radarr": {"findings": [{"sev": "warn", "check": "backup-age",
                                                                     "msg": "no backups"}]}}})
        h = S.status_tiles({"jobs": {}, "strip": {}, "fleet": fl})
        self.assertIn("radarr: old or missing backups", h)

    def test_not_pushed_without_a_target(self):
        st = {"jobs": {}, "to_fix": {}, "strip": {}, "sweep": {}, "problems": [{"key": "job fleet", "since": None, "msg": "x"}]}
        # the note sits under Status → Broken now (the open problems are its rows)
        self.assertIn("No notifications are set up", S.render(dict(st, notify_on=False)))
        self.assertIn("Each open problem was pushed once", S.render(dict(st, notify_on=True)))

    def test_setup_banner_links_the_steps_page(self):
        st = {"jobs": {}, "to_fix": {}, "strip": {}, "sweep": {}, "checklist": [("config edited", False, "")]}
        self.assertIn(f"href='{S.SETUP_STEP_PAGE['config edited']}'>", S.render(st))


class Words(unittest.TestCase):
    def test_plan_moves_name_the_titles(self):
        rows = S.plan_rows({"moves": [{"title": f"CleanTree {i}", "from": "HD-1080p", "to": "HD-1080p · Lossless"}
                                      for i in range(12)]})             # 10 are named (1.3.0)
        line = [r for r in rows if "move from" in r[1]][0][1]
        self.assertIn("CleanTree 0", line)
        self.assertIn("and 2 more", line)

    def test_language_any_in_words(self):
        src = _testenv.arrtool_source()
        self.assertNotIn("(features.profile_language_any, so", src)

    def test_apply_ok_without_the_command_line(self):
        h = S.render_apply_state({"at": "2026-12-10T10:00:00", "by": "page", "rc": 0, "verify_rc": 0,
                                  "summary": "APPLY OK: … Next: python3 arrtool.py verify",
                                  "verify_summary": "VERIFY PASSED - sweep unlocked"})
        self.assertIn("Applied and checked", h)
        self.assertNotIn("python3", h)
        self.assertNotIn("sweep unlocked", h)

    def test_naming_next_in_page_words(self):
        w = S.page_next_words('next: rename-apply --set-format, then rename-apply --pilot "<series>"')
        self.assertIn("step 2, Set the naming format", w)
        self.assertNotIn("rename-apply", w)

    def test_theme_save_names_the_theme(self):
        _m, what = S.config_mutation({"section": "general", "ui_theme": "light"}, {"instances": {}})
        self.assertEqual(what, "the theme (dark (default) → light)")      # 6.9: what changed, said
        _m, what = S.config_mutation({"section": "general", "ui_theme": "auto", "update_check_shown": "1"},
                                     {"instances": {}})
        self.assertEqual(what, "the theme (dark (default) → auto (follows the browser))")   # the unchanged update check isn't named

    def test_step3_has_no_lone_radio(self):
        h = S._wiz_taste({"libs": {}}, {"cfg": {"instances": {}}})
        self.assertNotIn("type=radio name=files", h)
        self.assertIn("type=hidden name=files value=small", h)

    def test_review_says_the_lossless_variant(self):
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json")) as fh:
            cfg = json.load(fh)
        draft = S.wizard_draft_from_config(cfg)
        draft["libs"]["radarr"].update(mode="tiered", profiles=["HD-1080p"])
        words = S.wizard_words(draft, cfg)
        self.assertTrue(any("'HD-1080p · Lossless' copy" in w for w in words), words)
        self.assertFalse(any("Keep' copy" in w for w in words))               # Keep moves only listed titles

    def test_prowlarr_not_set_up_is_muted(self):
        self.assertIn('startswith("no Prowlarr found")', SRC)
        self.assertIn("Prowlarr: not set up (optional)", SRC)


class Css(unittest.TestCase):
    def test_no_mid_word_breaks(self):
        self.assertIn("table.ndiff td.mut{white-space:nowrap", S.CSS)
        self.assertIn("table.keyst .kmore code,table.keyst td.kaddr code{white-space:nowrap", S.CSS)
        self.assertIn("table.wapps{table-layout:fixed", S.CSS)
        self.assertIn("form.wform table:not(.cards) td{display:block}", S.CSS)   # step 2 is cards on a phone
        self.assertIn("table.wlibs input{max-width:100%", S.CSS)
        self.assertIn("table.wlibs.cards td{grid-template-columns:34% minmax(0,1fr)}", S.CSS)
        self.assertIn("<table class='wlibs cards'>", SRC)
        self.assertNotIn("rows.sort(key=lambda r: r.get(\"state\") in", SRC)       # config order kept


class ChangesFirstUse(unittest.TestCase):
    def test_plan_leads_and_forms_fold(self):
        cs = {"edits": [], "describe": [], "files": [], "plan": {"rc": 2, "at": "2026-12-10T10:00:00",
              "summary": "STOP: no key for radarr (X)"}, "apply": {}, "apply_command": None}
        h = S.render_changes(cs, {})
        self.assertIn("<details class=hfold><summary>Add a change</summary>", h)
        self.assertIn("stopped on a missing key", h)
        self.assertLess(h.index("Run plan again"), h.index("<summary>Add a change"))


if __name__ == "__main__":
    unittest.main()
