"""Several servers of one app (Bazarr, SABnzbd, NZBGet): the one list reader (arrtool.block_confs), the Usenet safety
rules over every server (never-touch folders, the sweep's guard, usenet-audit, Resume naming its server), the key
slots, and Settings → Integrations' Add another…, server rows and Remove this server… (config saves behind a
confirm page). Offline. Run: python3 -m unittest discover -s tests"""
import argparse, collections, contextlib, http.server, io, json, os, re, shutil, sys, tempfile, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("OPTIMIZEARR_ROOT") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")


def two_sabs(a="/dl/sab1", b="/dl/sab2"):
    return [{"name": "sab", "url": "http://sab1:8080", "api_key_env": "SAB_API_KEY", "path_map": {"/downloads": a}},
            {"name": "sab2", "url": "http://sab2:8080", "api_key_env": "SAB2_API_KEY", "path_map": {"/downloads": b}}]


class ListBlocks(unittest.TestCase):
    def test_which_blocks_may_be_several(self):
        # a new app that may be several servers has to be added here on purpose: only apps where two servers can't
        # read or write the same thing twice (not Plex, Jellyfin, Emby, Tautulli, Prowlarr, Seerr, Cloudflare,
        # cross-seed, Unpackerr or a torrent client)
        # qBittorrent: several servers, each torrent written only in the server it is in (tests/test_many_qbit.py)
        self.assertEqual(T.LIST_OK_SECTIONS, {"bazarr", "sab", "nzbget", "qbit"})
        self.assertEqual(set(S.MANY_BLOCKS), T.LIST_OK_SECTIONS)
        self.assertEqual(set(S.SERVER_FIELDS), T.LIST_OK_SECTIONS)
        self.assertEqual(S.WIZARD_MANY, ("bazarr",))

    def test_names_and_the_bazarr_wrapper(self):
        c = {"sab": [{"url": "http://a"}, {"url": "http://b"}, {"name": "spare", "url": "http://c"}],
             "nzbget": {"url": "http://n:6789"}, "bazarr": [{"url": "http://z"}, {"url": "http://y"}]}
        self.assertEqual([x["name"] for x in T.block_confs(c, "sab")], ["sab", "sab2", "spare"])
        self.assertEqual([x["name"] for x in T.block_confs(c, "nzbget")], ["nzbget"])
        self.assertEqual(T.block_confs({}, "sab"), [])
        m = type("M", (), {"c": c})()
        self.assertEqual(T.bazarr_confs(m), T.block_confs(c, "bazarr"))
        self.assertEqual([x["name"] for x in T.bazarr_confs(m)], ["bazarr", "bazarr2"])
        self.assertIsNone(T.block_conf(c, "sab"))                 # several: a command must name one
        self.assertEqual(T.block_conf(c, "sab", "sab2")["url"], "http://b")
        self.assertEqual(T.block_conf(c, "nzbget")["name"], "nzbget")
        self.assertNotIn("name", c["nzbget"])                    # a copy: the config is never changed
        self.assertEqual(T.server_label("sab", {"name": "sab2"}, True), "SABnzbd (sab2)")
        self.assertEqual(T.server_label("sab", {"name": "sab"}, False), "SABnzbd")

    def test_no_reader_outside_the_helper(self):
        # every read of the sab and nzbget blocks (and of the config's bazarr block) goes through block_confs /
        # block_conf / block_raw: a direct c["sab"] or c.get("nzbget") would meet a list one day and break
        any_rx = re.compile(r"""(\.get\(|\[)\s*["'](sab|nzbget)["']\s*[\],)]""")
        cfg_rx = re.compile(r"""\b(c|cfg|self\.cfg|model\.c|\(self\.cfg or \{\}\)|\(cfg or \{\}\))\s*(\.get\(|\[)\s*["']bazarr["']""")
        loop_rx = re.compile(r"""for \w+ in \(["']sab["'], ["']nzbget["']\)""")
        # qbit: the config's block (snap["clients"].get("qbit") and the like are client ids, not the block)
        qb_rx = re.compile(r"""\b(c|cfg|self\.cfg|model\.c|self\.model\.c|m\.c|\(self\.cfg or \{\}\)|\(cfg or \{\}\))"""
                           r"""\s*(\.get\(|\[)\s*["']qbit["']""")
        for path in (T.__file__, S.__file__):
            src = _testenv.source_text(path)
            for fn in ("block_confs", "block_raw"):
                m = re.search(rf"\ndef {fn}\(.*?\n(?=\S)", src, re.S)
                if m:
                    src = src.replace(m.group(0), "\n")
            bad = [ln.strip() for ln in src.splitlines()
                   if any_rx.search(ln) or cfg_rx.search(ln) or loop_rx.search(ln) or qb_rx.search(ln)]
            self.assertEqual(bad, [], f"{os.path.basename(path)}: read these blocks with arrtool.block_confs")

    def test_config_check(self):
        ok = {"sab": two_sabs()}
        self.assertEqual(T.many_conf_errors(ok), [])
        self.assertEqual(T.side_conf_errors(ok), [])
        self.assertTrue(T.many_conf_errors({"sab": []}))
        self.assertTrue(T.many_conf_errors({"sab": [{"name": "x", "url": "http://a"}, {"name": "x", "url": "http://b"}]}))
        self.assertTrue(T.many_conf_errors({"nzbget": [{"name": "Bad Name", "url": "http://a"}]}))
        # a Bazarr's name from before (free words) stays good; a Usenet server's is one plain word
        self.assertEqual(T.many_conf_errors({"bazarr": [{"name": "Bazarr 1", "url": "http://a"}]}), [])
        self.assertTrue(T.many_conf_errors({"bazarr": [{"name": "x\ny", "url": "http://a"}]}))
        self.assertTrue(T.side_conf_errors({"sab": [{"name": "sab", "url": "nope", "api_key_env": "K"}]}))
        self.assertTrue(T.dl_client_conf_errors({"nzbget": [{"url": "http://a:6789"}, {"url": "ftp://b"}]}))
        self.assertEqual(T.dl_client_conf_errors({"nzbget": [{"url": "http://a:6789", "name": "nzbget"},
                                                             {"url": "http://b:6789", "name": "nzbget2"}]}), [])


class UsenetFolders(unittest.TestCase):
    """the second SABnzbd's folders are never touched, exactly like the first's"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.root = os.path.join(self.d, "media")
        self.folders = {k: os.path.join(self.root, k) for k in ("one", "two", "lib")}
        for p in self.folders.values():
            os.makedirs(os.path.join(p, "complete"))
            with open(os.path.join(p, "complete", "x.mkv"), "wb") as fh:
                fh.write(b"x" * 10)

    def test_every_server_counts(self):
        c = {"sab": two_sabs(self.folders["one"], self.folders["two"]),
             "nzbget": [{"name": "nzbget", "url": "http://n:6789", "path_map": {"/d": "/ng1"}},
                        {"name": "nzbget2", "url": "http://n2:6789", "path_map": {"/d": "/ng2", "_note": "x"}}]}
        self.assertEqual(sorted(T.usenet_client_dirs(c)),
                         sorted([self.folders["one"], self.folders["two"], "/ng1", "/ng2"]))
        m = type("M", (), {"c": c})()
        self.assertIn(os.path.normpath(self.folders["two"]), T._sab_forbid(m))
        forbid = T.quarantine_forbid(c)
        whys = {}
        for k in ("one", "two", "lib"):
            p = os.path.join(self.folders[k], "complete", "x.mkv")
            whys[k] = T.quarantine_refusal(p, [self.root], frozenset(), forbid)[3]
            self.assertEqual(T.usenet_forbidden(p, forbid), k != "lib", k)
            self.assertEqual(bool(T.quarantine_expire_refusal(p, [self.root], forbid)), True, k)
        self.assertTrue(whys["one"])
        self.assertEqual(whys["two"], whys["one"].replace(self.folders["one"], self.folders["two"]))
        self.assertNotEqual(whys["lib"], whys["one"])


class FakeSide:
    def __init__(self, paused=False, boom=False):
        self.paused, self.boom = paused, boom

    def get(self, path, **params):
        if self.boom:
            raise RuntimeError("down")
        return {"queue": {"paused": self.paused}}


class SweepGuard(unittest.TestCase):
    def test_any_server_paused_or_unreadable_holds_the_batch(self):
        m = type("M", (), {"c": {"sab": two_sabs()}})()
        state = {"sab": FakeSide(), "sab2": FakeSide()}
        mk = lambda conf: state[conf["name"]]                      # noqa: E731
        self.assertIsNone(T.sab_guard(m, {}, mk))
        state["sab2"] = FakeSide(paused=True)
        self.assertEqual(T.sab_guard(m, {}, mk), "SABnzbd (sab2) is paused")
        state["sab2"] = FakeSide(boom=True)
        self.assertIn("SABnzbd (sab2) can't be read", T.sab_guard(m, {}, mk))
        self.assertIsNone(T.sab_guard(m, {"sab_guard": False}, mk))

    def test_a_refused_host_name_is_said_with_the_name_to_add(self):
        """1.1.6: Bazarr's Allowed hosts and SABnzbd's host_whitelist answered as a bare HTTP 403 on /api"""
        answers = {"/api": (403, b"Access denied - Hostname verification failed: https://sabnzbd.org/hostname-check"),
                   "/api/system/status": (400, b"host not allowed"), "/plain": (403, b"API Key Incorrect")}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(h):
                code, body = answers[h.path.partition("?")[0]]
                h.send_response(code)
                h.send_header("Content-Length", str(len(body)))
                h.end_headers()
                h.wfile.write(body)

            def log_message(h, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        conf = {"url": f"http://localhost:{srv.server_port}", "api_key_env": "HOST_T_KEY"}
        with mock.patch.dict(os.environ, {"HOST_T_KEY": "made-up-host-key"}):
            why = T.sab_guard(type("M", (), {"c": {"sab": conf}})(), {})
            self.assertIn("the app refused this host name: add localhost to the app's allowed hosts; in SABnzbd, to "
                          "host_whitelist", why)
            c = T.SideClient("Bazarr", conf, header="X-API-KEY")
            with self.assertRaisesRegex(RuntimeError, r"HTTP 400 on /api/system/status \(the app refused this host name: add localhost"):
                c.get("/api/system/status")
            with self.assertRaisesRegex(RuntimeError, r"HTTP 403 on /plain\Z"):
                c.get("/plain")

    def test_sabnzbd_refuses_a_proxy(self):
        """1.3.0 (S12-3): SABnzbd 5.2's own words for a call through a proxy it doesn't trust, and what to do about it"""
        lead = "External internet access denied - https://sabnzbd.org/access-denied - X-Forwarded-For received "
        one = T.host_refused_hint(403, lead + "from 172.20.0.9, which is not in xff_trusted_hosts", "http://sab.example/")
        self.assertIn("add 172.20.0.9 to xff_trusted_hosts in SABnzbd", one)
        two = T.host_refused_hint(403, lead + "while verify_xff_header is off, turn it on and list 172.20.0.9 in xff_trusted_hosts", "")
        self.assertIn("add the address of your proxy to xff_trusted_hosts", two)
        self.assertEqual(T.host_refused_hint(403, "External internet access denied", "http://sab.example/"), "")
        ew = S.error_words("SABnzbd: HTTP 403 on /api" + one)
        self.assertIn("doesn't trust", ew.head)
        self.assertNotIn("Settings → Keys", ew.head + ew.fix)

    def test_nzbget_servers(self):
        m = type("M", (), {"c": {"nzbget": [{"name": "nzbget", "url": "http://a:6789"},
                                            {"name": "nzbget2", "url": "http://b:6789"}]}})()
        st = {"nzbget": {"DownloadPaused": False}, "nzbget2": {"DownloadPaused": True}}

        class NG:
            def __init__(self, conf): self.conf = conf
            def call(self, method): return st[self.conf["name"]]
        self.assertEqual(T.sab_guard(m, {}, make_nzbget=NG), "NZBGet (nzbget2) is paused")
        st["nzbget2"] = None
        self.assertIn("can't be read", T.sab_guard(m, {}, make_nzbget=NG))


class UsenetAudit(unittest.TestCase):
    def test_one_reader_per_server(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        m = type("M", (), {"c": {"sab": two_sabs(), "instances": {}}, "state_dir": d})()
        read = []

        def snap(sab, days):
            read.append(sab.conf["name"])
            paused = sab.conf["name"] == "sab2"
            return {"ok": True, "version": "4.5", "queue": {"paused": paused, "status": "Paused" if paused else "Idle",
                                                            "slots": []},
                    "history": [], "settings": {}, "warnings": []}

        class Side:
            def __init__(self, label, conf, **k): self.conf = conf
        with mock.patch.object(T, "SideClient", Side), mock.patch.object(T, "sab_snapshot", snap), \
                mock.patch.object(T, "connect", lambda model, only=None: {}), \
                mock.patch.object(T, "state_path", lambda model, *p: os.path.join(d, *p)), \
                mock.patch.object(T, "banner", lambda *a: None), contextlib.redirect_stdout(io.StringIO()) as out:
            T.cmd_usenet_audit(m, argparse.Namespace(days=None, only=None))
        self.assertEqual(read, ["sab", "sab2"])
        with open(os.path.join(d, "usenet-audit.json"), encoding="utf-8") as fh:
            rep = json.load(fh)
        self.assertEqual([c["client"] for c in rep["clients"]], ["SABnzbd (sab)", "SABnzbd (sab2)"])
        paused = [f for f in rep["findings"] if f["kind"] == "paused"]
        self.assertEqual([(f["client"], f["text"].split(" is ")[0]) for f in paused], [("sab2", "SABnzbd (sab2)")])
        self.assertIn("SABnzbd (sab2)", out.getvalue())
        # the page's Resume button names that server
        acts = S.usenet_resume_acts({"sab": two_sabs()}, "sab", "sab2")
        self.assertEqual(acts[0]["client"], "sab2")
        self.assertIn("sab2", acts[0]["label"])
        self.assertIsNone(S.usenet_resume_acts({"sab": two_sabs()}, "sab", None))       # several: must name one
        self.assertIsNone(S.usenet_resume_acts({"sab": two_sabs()}, "sab", "gone"))
        one = {"sab": {"url": "http://s:8080", "api_key_env": "SAB_API_KEY"}}
        self.assertEqual(S.usenet_resume_acts(one, "sab", "sab"), [{"do": "sab-resume", "label": "Resume SABnzbd",
                                                                    "pri": True}])

    def test_a_library_that_is_down_calls_nothing_not_imported(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        m = type("M", (), {"c": {"sab": {"url": "http://s:8080", "api_key_env": "SAB_API_KEY"},
                                 "instances": {"sonarr": {"app": "sonarr", "mode": "tiered"}}}, "state_dir": d})()
        done = {"status": "Completed", "nzo_id": "SABnzbd_nzo_a", "name": "A", "category": "tv", "completed": 1}
        snap = {"ok": True, "version": "4.5", "queue": {"slots": []}, "history": [done], "settings": {}, "warnings": []}

        def kinds(history):
            with mock.patch.object(T, "SideClient", lambda *a, **k: None), \
                    mock.patch.object(T, "sab_snapshot", lambda sab, days: snap), \
                    mock.patch.object(T, "connect", lambda model, only=None: {"sonarr": (None, "sonarr", "4")}), \
                    mock.patch.object(T, "queue_read", lambda cli, app: {"records": []}), \
                    mock.patch.object(T, "history_since", history), \
                    mock.patch.object(T, "state_path", lambda model, *p: os.path.join(d, *p)), \
                    mock.patch.object(T, "banner", lambda *a: None), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                T.cmd_usenet_audit(m, argparse.Namespace(days=None, only=None))
            with open(os.path.join(d, "usenet-audit.json"), encoding="utf-8") as fh:
                return [f["kind"] for f in json.load(fh)["findings"]], out.getvalue()
        self.assertIn("not_imported", kinds(lambda *a, **k: [])[0])                  # sonarr answers: it never came in
        found, said = kinds(mock.Mock(side_effect=RuntimeError("down")))
        self.assertNotIn("not_imported", found)                                      # it may have
        self.assertIn("sonarr not read (down)", said)


class Resume(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def run_act(self, c, **kw):
        m = type("M", (), {"c": c, "state_dir": self.d, "inst": lambda self, n: None})()
        a = dict(do="sab-resume", instance=None, item=None, client=None, preview=False)
        a.update(kw)
        seen = []

        class R:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return b'{"status": true}'

        def opener(req, timeout=None):
            seen.append(req.full_url)
            return R()
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"SAB_API_KEY": "sab-secret-111111", "SAB2_API_KEY": "sab-secret-222222"}), \
                mock.patch.object(T._SIDE_OPENER, "open", opener), \
                mock.patch.object(T, "state_path", lambda model, *p: os.path.join(self.d, *p)), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act_send(m, type("A", (), a)())
        return seen, json.loads(out.getvalue().strip().splitlines()[-1])

    def test_client_names_the_server(self):
        seen, res = self.run_act({"sab": two_sabs()}, client="sab2")
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].startswith("http://sab2:8080/api?mode=resume"), seen)
        self.assertIn("sab2", res["message"])
        with self.assertRaises(T.Abort):
            self.run_act({"sab": two_sabs()})                     # several: the old shape is refused
        for bad in ("nope", "SAB2", "sab2; x", "../sab"):
            with self.assertRaises(T.Abort):
                self.run_act({"sab": two_sabs()}, client=bad)

    def test_old_shape_with_one_server(self):
        one = {"sab": {"url": "http://s:8080", "api_key_env": "SAB_API_KEY"}}
        seen, res = self.run_act(one)
        self.assertEqual(res["message"], "SABnzbd resumed")
        seen, res = self.run_act(one, client="sab")
        self.assertTrue(seen[0].startswith("http://s:8080/"))

    def test_page_args(self):
        svc = type("Svc", (), {"cfg": {"sab": two_sabs(), "nzbget": {"url": "http://n:6789"}}})()
        args = lambda f: S.Service.act_args(svc, f)               # noqa: E731
        self.assertEqual(args({"do": "sab-resume", "client": "sab2"})[0], ["act", "--do=sab-resume", "--client=sab2"])
        for f in ({"do": "sab-resume"}, {"do": "sab-resume", "client": "sab3"},
                  {"do": "sab-resume", "client": "sab2 --x"}, {"do": "nzbget-resume", "client": "other"}):
            with self.assertRaises(ValueError):
                args(f)
        self.assertEqual(args({"do": "nzbget-resume"})[0], ["act", "--do=nzbget-resume"])
        self.assertIn("client", S.ACT_FIELDS)


class Slots(unittest.TestCase):
    def test_a_slot_per_server(self):
        c = {"sab": two_sabs(),
             "nzbget": [{"name": "nzbget", "url": "http://a:6789", "user_env": "NZBGET_USER", "pass_env": "NZBGET_PASSWORD"},
                        {"name": "nzbget2", "url": "http://b:6789", "user_env": "NZBGET2_USER",
                         "pass_env": "NZBGET2_PASSWORD"}]}
        sl = {s["env"]: s for s in T.secret_slots(c)}
        self.assertEqual(sl["SAB2_API_KEY"]["label"], "SABnzbd API key (server: sab2)")
        self.assertEqual(sl["SAB2_API_KEY"]["url"], "http://sab2:8080")
        self.assertEqual(sl["NZBGET2_PASSWORD"]["label"], "NZBGet password (server: nzbget2)")
        self.assertEqual(T.key_env_user(c, "SAB2_API_KEY"), "SABnzbd API key (server: sab2)")
        one = T.secret_slots({"sab": {"url": "http://s", "api_key_env": "SAB_API_KEY"}})
        self.assertEqual(one[0]["label"], "SABnzbd API key")

    def test_test_key_reads_the_server_the_key_belongs_to(self):
        c = {"sab": two_sabs()}
        m = type("M", (), {"c": c})()
        seen = []

        class Side:
            def __init__(self, label, conf, **k): self.conf = conf
            def get(self, path, **p):
                seen.append(self.conf["url"])
                return {"queue": {}}
        with mock.patch.dict(os.environ, {"SAB2_API_KEY": "k2-123456789"}), mock.patch.object(T, "SideClient", Side):
            res = T.test_key(m, "SAB2_API_KEY")
        self.assertEqual(seen, ["http://sab2:8080"])
        self.assertTrue(res[0][1], res)

    def test_download_clients_status_a_row_each(self):
        m = type("M", (), {"c": {"sab": two_sabs()}})()

        class Side:
            def __init__(self, label, conf, **k): self.conf = conf
        snap = lambda sab, days: {"ok": True, "version": "4", "queue": {"paused": sab.conf["name"] == "sab2",    # noqa
                                                                       "slots": []}, "history": []}
        with mock.patch.object(T, "SideClient", Side), mock.patch.object(T, "sab_snapshot", snap):
            rows = T.download_clients_status(m, {})
        self.assertEqual([(r["client"], r["server"], r["connection"]) for r in rows],
                         [("SABnzbd (sab)", "sab", "idle" if False else "ok"), ("SABnzbd (sab2)", "sab2", "paused")])
        checks = S.client_checks(type("Svc", (), {"report": lambda self, n: {"download_clients": rows, "at": None}})())
        self.assertIn("sab~sab2", checks)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def base(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            c = json.load(fh, object_pairs_hook=collections.OrderedDict)
        c["state_dir"] = os.path.join(self.d, "state")
        return c

    def loads(self, cfg):
        S.service_config(cfg)
        p = os.path.join(self.d, "c.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        return T.Model(config_path=p, overlay_path=os.path.join(self.d, "o.json"), need_overlay=False,
                       moves_path=os.path.join(self.d, "m.json"))

    def save(self, f, cfg):
        mutate, what = S.config_mutation(f, cfg)
        mutate(cfg)
        self.loads(cfg)
        return what


class AddAnother(Base):
    def cfg_with(self, block, conf):
        c = self.base()
        for b in T.LIST_OK_SECTIONS:
            c.pop(b, None)
        c[block] = conf
        return c

    def test_single_block_becomes_a_list_and_keeps_its_key(self):
        c = self.cfg_with("sab", {"url": "http://sab:8080", "api_key_env": "SAB_API_KEY", "days": 3})
        before = T.secret_slots(c)
        what = self.save({"section": "integration_add", "block": "sab", "url": "http://sab2:8080/"}, c)
        self.assertEqual(c["sab"][0], {"name": "sab", "url": "http://sab:8080", "api_key_env": "SAB_API_KEY", "days": 3})
        self.assertEqual(c["sab"][1], {"name": "sab2", "url": "http://sab2:8080", "api_key_env": "SAB2_API_KEY"})
        self.assertIn("SAB2_API_KEY", what)
        # the saved key's binding (variable + address) of the first server is the same as before
        old = {(s["env"], s["url"]) for s in before}
        self.assertTrue(old <= {(s["env"], s["url"]) for s in T.secret_slots(c)})
        # and once more: appended to the list
        self.save({"section": "integration_add", "block": "sab", "url": "http://sab3:8080"}, c)
        self.assertEqual([x["name"] for x in c["sab"]], ["sab", "sab2", "sab3"])

    def test_nzbget_and_bazarr(self):
        c = self.cfg_with("nzbget", {"url": "http://ng:6789", "user_env": "NZBGET_USER", "pass_env": "NZBGET_PASSWORD"})
        self.save({"section": "integration_add", "block": "nzbget", "url": "http://ng2:6789"}, c)
        self.assertEqual(c["nzbget"][1], {"name": "nzbget2", "url": "http://ng2:6789", "user_env": "NZBGET2_USER",
                                          "pass_env": "NZBGET2_PASSWORD"})
        c = self.cfg_with("bazarr", {"url": "http://bz:6767", "api_key_env": "BAZARR_API_KEY"})
        libs = sorted(n for n, i in c["instances"].items() if i.get("app") in ("radarr", "sonarr"))
        self.save({"section": "integration_add", "block": "bazarr", "url": "http://bz2:6767", "lib~0": libs[0]}, c)
        self.assertEqual(c["bazarr"][1]["instances"], [libs[0]])
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "integration_add", "block": "bazarr", "url": "http://bz3:6767",
                               "lib~0": "not-a-library"}, c)

    def test_refusals(self):
        c = self.cfg_with("sab", {"url": "http://sab:8080", "api_key_env": "SAB_API_KEY"})
        for f in ({"block": "sab", "url": ""}, {"block": "sab", "url": "http://sab:8080"},
                  {"block": "sab", "url": "http://u:p@x:8080"}, {"block": "sab", "url": "http://x", "api_key_env": "lower"},
                  {"block": "sab", "url": "http://x", "api_key_env": "SAB_API_KEY"},        # the first server's
                  {"block": "plex", "url": "http://x"}, {"block": "prowlarr", "url": "http://x"},
                  {"block": "qbit", "url": "http://x"}, {"block": "tautulli", "url": "http://x"},
                  {"block": "nzbget", "url": "http://x"}):                                  # none set up yet
            with self.subTest(f), self.assertRaises(ValueError):
                S.config_mutation(dict(f, section="integration_add"), c)
        # a variable something else reads is never shared (one variable, one consumer): typed, it is refused...
        c["instances"][next(iter(c["instances"]))]["api_key_env"] = "SAB2_API_KEY"
        with self.assertRaisesRegex(ValueError, "SAB2_API_KEY"):
            S.config_mutation({"section": "integration_add", "block": "sab", "url": "http://x:1",
                               "api_key_env": "SAB2_API_KEY"}, c)
        # ...left blank, a free name is made instead (R3)
        cc = json.loads(json.dumps(c))
        self.save({"section": "integration_add", "block": "sab", "url": "http://x:1"}, cc)
        self.assertNotIn(cc["sab"][1]["api_key_env"], ("SAB2_API_KEY", "SAB_API_KEY"))
        # ...and a free one typed instead goes through
        self.save({"section": "integration_add", "block": "sab", "url": "http://x:1", "api_key_env": "SAB_TWO_KEY"}, c)
        self.assertEqual(c["sab"][1]["api_key_env"], "SAB_TWO_KEY")

    def test_cap(self):
        c = self.cfg_with("sab", [{"name": f"sab{i if i > 1 else ''}", "url": f"http://s{i}:8080",
                                   "api_key_env": f"SAB{i if i > 1 else ''}_API_KEY"}
                                  for i in range(1, S.INTEGRATION_MANY_MAX + 1)])
        self.loads(c)
        with self.assertRaisesRegex(ValueError, "at most"):
            S.config_mutation({"section": "integration_add", "block": "sab", "url": "http://new:1"}, c)

    def test_server_row_and_remove(self):
        c = self.cfg_with("sab", two_sabs())
        self.save({"section": "integration_server", "block": "sab", "server": "sab2", "url": "http://new2:8080",
                   "path_map": "/downloads = /mnt/x"}, c)
        self.assertEqual(c["sab"][1], {"name": "sab2", "url": "http://new2:8080", "api_key_env": "SAB2_API_KEY",
                                       "path_map": {"/downloads": "/mnt/x"}})
        self.assertEqual(c["sab"][0], two_sabs()[0])               # the other server is kept as it was
        for f in ({"server": "sab2", "url": ""}, {"server": "sab2", "url": "http://sab1:8080"},
                  {"server": "gone", "url": "http://z"}, {"server": "../x", "url": "http://z"},
                  {"server": "sab2", "url": "http://new2:8080", "path_map": "/downloads = /mnt/x"}):   # nothing changed
            with self.subTest(f), self.assertRaises(ValueError):
                S.config_mutation(dict(f, section="integration_server", block="sab"), c)
        self.save({"section": "integration_server_remove", "block": "sab", "server": "sab"}, c)
        self.assertEqual([x["name"] for x in c["sab"]], ["sab2"])  # a list of one is fine
        with self.assertRaises(ValueError):                         # the last one goes with Remove SABnzbd…
            S.config_mutation({"section": "integration_server_remove", "block": "sab", "server": "sab2"}, c)
        # a single block has no server rows
        c = self.cfg_with("sab", {"url": "http://sab:8080", "api_key_env": "SAB_API_KEY"})
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "integration_server", "block": "sab", "server": "sab", "url": "http://q"}, c)

    def test_bazarr_libraries_and_score(self):
        c = self.cfg_with("bazarr", [{"name": "bazarr", "url": "http://a:6767", "api_key_env": "BAZARR_API_KEY"},
                                     {"name": "bazarr2", "url": "http://b:6767", "api_key_env": "BAZARR2_API_KEY"}])
        libs = sorted(n for n, i in c["instances"].items() if i.get("app") in ("radarr", "sonarr"))
        self.save({"section": "integration_server", "block": "bazarr", "server": "bazarr2", "url": "http://b:6767",
                   "min_score": "80", "libshown": "1", "lib~0": libs[0]}, c)
        self.assertEqual((c["bazarr"][1]["min_score"], c["bazarr"][1]["instances"]), (80, [libs[0]]))
        self.save({"section": "integration_server", "block": "bazarr", "server": "bazarr2", "url": "http://b:6767",
                   "min_score": "80", "libshown": "1"}, c)
        self.assertNotIn("instances", c["bazarr"][1])               # every box unticked: none

    def test_card_integration_save_refuses_a_list(self):
        c = self.cfg_with("sab", two_sabs())
        with self.assertRaisesRegex(ValueError, "its own row"):
            S.config_mutation({"section": "integration", "block": "sab", "url": "http://x"}, c)


class Cards(unittest.TestCase):
    def test_single_card_offers_add_another_only_for_these_apps(self):
        for b in S.INTEGRATION_ORDER:
            if b in S.RULE_CARDS:
                continue
            html = S._integration_card(b, {"url": "http://x:1", "api_key_env": "X_API_KEY"}, None, None)
            with self.subTest(b):
                self.assertEqual("integration_add" in html, b in ("bazarr", "sab", "nzbget", "qbit"))
        html = S._integration_card("sab", None, None, None)        # not set up: nothing to add to
        self.assertNotIn("integration_add", html)
        html = S._integration_card("sab", {"url": "http://x:1", "api_key_env": "SAB_API_KEY"}, None, None)
        self.assertIn("Add another SABnzbd…", html)
        self.assertIn("Blank: SAB2_API_KEY", html)

    def test_list_card_rows(self):
        cur = [{"name": "bazarr", "url": "http://b1:6767", "instances": ["radarr"], "api_key_env": "BAZARR_API_KEY"},
               {"name": "bazarr2", "url": "http://b2:6767", "api_key_env": "BAZARR2_API_KEY", "min_score": 70}]
        keys = [{"env": "BAZARR2_API_KEY", "kind": "bazarr", "labels": ["Bazarr API key (server: bazarr2)"],
                 "state": "unset"}]
        html = S._integration_card("bazarr", cur, None, None, keys=keys, arr_libs=["radarr", "sonarr"],
                                   checks={"bazarr~bazarr2": {"ok": False, "why": "down", "at": None}})
        self.assertIn("2 servers", html)
        self.assertEqual(html.count("value=integration_server>"), 2)
        self.assertEqual(html.count("Remove this server…"), 2)
        self.assertIn("id='int-bazarr-bazarr2'", html)
        self.assertIn("name='lib~0' value='radarr' checked", html)
        self.assertIn("name='lib~1' value='sonarr'>", html)
        self.assertIn("value='70'", html)
        self.assertIn("name=env value='BAZARR2_API_KEY'", html)      # its key field, in its own row
        self.assertIn("Last check failed", html)
        self.assertIn("Add another Bazarr", html)
        self.assertIn("Blank: BAZARR3_API_KEY", html)
        self.assertIn("integration_remove", html)
        assert_scripts_ok(self, html)
        html = S._integration_card("nzbget", [{"name": "nzbget", "url": "http://a:6789"},
                                              {"name": "nzbget2", "url": "http://b:6789"}], None, None)
        self.assertIn("name='server' value='nzbget2'", html)       # Test the connection names the server
        self.assertIn("path_map", html)

    def test_escaping(self):
        cur = [{"name": "sab", "url": "http://a'><b>x", "api_key_env": "SAB_API_KEY"},
               {"name": "sab2", "url": "http://b", "api_key_env": "SAB2_API_KEY", "path_map": {"/d": "/x</textarea>"}}]
        html = S._integration_card("sab", cur, None, None)
        self.assertNotIn("'><b>x", html)
        self.assertNotIn("/x</textarea>", html)

    def test_confirm_words(self):
        f = {"section": "integration_add", "block": "sab"}
        self.assertEqual(S.save_confirm_words(f, "x"), ("Add another SABnzbd?", "Add another SABnzbd"))
        f = {"section": "integration_server_remove", "block": "nzbget", "server": "nzbget2"}
        self.assertEqual(S.save_confirm_words(f, "x")[0], "Remove the NZBGet server nzbget2 from Optimizearr?")
        f = {"section": "integration_server", "block": "sab", "server": "<b>"}
        self.assertEqual(S.save_confirm_words(f, "x")[0], "Save the SABnzbd server ?")
        self.assertEqual(S.settings_form_back({"section": "integration_server", "block": "sab", "server": "sab2"},
                                              "integrations"), "/settings?tab=integrations&open=sab#int-sab-sab2")
        self.assertEqual(S.SETTINGS_SECTION_TAB["integration_add"], "integrations")


if __name__ == "__main__":
    unittest.main()
