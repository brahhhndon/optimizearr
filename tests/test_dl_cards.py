"""Transmission, Deluge and rTorrent on the page: their Settings → Integrations cards (the fields arrtool's
DL_CLIENT_KEYS allows; Deluge has only a password; an scgi:// rTorrent needs a port and takes no login), their Keys
slots and Save and test, the read-only Test the connection (arrtool test-client, a fixed argument list), Look for
apps, the setup wizard's apps step (offered when an arr's own download clients use one), Status and To fix links,
the Decluttarr import note and the config schema. Offline; made-up names only.
Run: python3 -m unittest tests.test_dl_cards -v"""
import copy, json, os, re, subprocess, sys, unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_settings_config as SC  # noqa: E402
import test_setup_wizard as W  # noqa: E402

KINDS = ("transmission", "deluge", "rtorrent")


def apply(f, c=None):
    c = copy.deepcopy(c or {})
    mutate, what = S.config_mutation(dict(f, section="integration"), c)
    mutate(c)
    return c, what


class Cards(unittest.TestCase):
    def test_fields_are_what_arrtool_takes(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                keys = {k for k, *_ in S.INTEGRATION_EDITORS[kind][1]}
                self.assertLessEqual(keys, T.DL_CLIENT_KEYS[kind])
                # every key has its field but the writer switch, which is the card's own danger confirm
                self.assertEqual(keys, T.DL_CLIENT_KEYS[kind] - {"writes"})
                self.assertNotIn("writes", keys)
                self.assertIn(f"{kind}.writes", S.PAGE_SWITCHES)
                self.assertEqual(S.PAGE_SWITCHES[f"{kind}.writes"][0], kind)
                self.assertIn(kind, S.INTEGRATION_ORDER)
                self.assertIn(kind, dict(S.INTEGRATION_GROUPS)["Download clients"])
                self.assertIn(kind, S.WIZARD_APP_BLOCKS)
                self.assertEqual(S.ERROR_APP_CARD[kind], kind)
                self.assertIn(kind, S.SETUP_NAMES)
        self.assertNotIn("user_env", {k for k, *_ in S.INTEGRATION_EDITORS["deluge"][1]})   # a password only

    def test_round_trip_each(self):
        c, what = apply({"block": "transmission", "url": "http://transmission:9091/", "user_env": "TR_USER",
                         "pass_env": "TR_PASS", "path_map": "/downloads = /host/torrents",
                         "torrent_roots": "/host/torrents/\n\n/host/cross", "timeout": "30"})
        self.assertEqual(c["transmission"], {"url": "http://transmission:9091", "user_env": "TR_USER",
                                             "pass_env": "TR_PASS", "path_map": {"/downloads": "/host/torrents"},
                                             "torrent_roots": ["/host/torrents", "/host/cross"], "timeout": 30})
        self.assertIn("Transmission", what)
        self.assertEqual(T.dl_client_conf_errors(c), [])
        c, _ = apply({"block": "deluge", "url": "http://deluge:8112", "pass_env": "DELUGE_PASS",
                      "user_env": "IGNORED_NAME"})
        self.assertEqual(c["deluge"], {"url": "http://deluge:8112", "pass_env": "DELUGE_PASS"})   # no user field
        c, _ = apply({"block": "rtorrent", "url": "scgi://rtorrent:5000", "path_map": "/downloads = /host/t"})
        self.assertEqual(c["rtorrent"], {"url": "scgi://rtorrent:5000", "path_map": {"/downloads": "/host/t"}})
        c, _ = apply({"block": "rtorrent", "url": "http://rutorrent:80/RPC2", "user_env": "RU_USER",
                      "pass_env": "RU_PASS"})
        self.assertEqual(T.dl_client_conf_errors(c), [])
        # a key the card doesn't show stays; an empty field takes its key out
        c2, _ = apply({"block": "transmission", "timeout": "", "torrent_roots": ""},
                      {"transmission": {"url": "http://t:9091", "timeout": 9, "torrent_roots": ["/x"],
                                        "_note": "mine"}})
        self.assertEqual(c2["transmission"], {"url": "http://t:9091", "_note": "mine"})

    def test_refusals(self):
        bad = [({"block": "rtorrent", "url": "scgi://rtorrent"}, "needs a port"),
               ({"block": "rtorrent", "url": "scgi://rtorrent:5000", "pass_env": "RU_PASS"}, "has no login"),
               ({"block": "rtorrent", "url": "scgi://user:pw@rtorrent:5000"}, "no user name or password"),
               ({"block": "rtorrent", "url": "scgi://rtorrent:5000/RPC2"}, r"scgi://host:port"),
               ({"block": "rtorrent", "url": "ftp://rtorrent:21"}, r"http\(s\) address"),
               ({"block": "transmission", "url": "scgi://t:5000"}, r"http\(s\) address"),
               ({"block": "deluge", "url": "http://user:pw@deluge:8112"}, "no user name or password"),
               ({"block": "deluge", "url": "http://deluge:8112", "pass_env": "hunter2-not-a-name"}, "variable name"),
               ({"block": "deluge", "pass_env": "DELUGE_PASS"}, "an address first"),
               ({"block": "transmission", "url": "http://t:9091", "torrent_roots": "relative/path"}, "starting with /"),
               ({"block": "transmission", "url": "http://t:9091", "torrent_roots": "/a/../b"}, "no .."),
               ({"block": "transmission", "url": "http://t:9091", "torrent_roots": "\n".join(
                   f"/t{i}" for i in range(21))}, "at most 20"),
               ({"block": "transmission", "url": "http://t:9091", "timeout": "0"}, "from 1 to 600")]
        for f, why in bad:
            with self.subTest(f=f):
                with self.assertRaisesRegex(ValueError, why):
                    S.config_mutation(dict(f, section="integration"), {})
        # an scgi:// rTorrent that already has a login can't keep it
        with self.assertRaisesRegex(ValueError, "has no login"):
            S.config_mutation({"section": "integration", "block": "rtorrent", "url": "scgi://r:5000"},
                              {"rtorrent": {"url": "http://r/RPC2", "user_env": "RU_USER"}})
        # a password typed in a Variable field never comes back in the error
        try:
            S.config_mutation({"section": "integration", "block": "deluge", "url": "http://d:8112",
                               "pass_env": "s3cret pass"}, {})
        except ValueError as e:
            self.assertNotIn("s3cret", str(e))

    def test_card_render(self):
        rows = [{"env": "DELUGE_PASS", "kind": "deluge", "labels": ["Deluge password"], "urls": ["http://d:8112"],
                 "state": "unset"}]
        card = S._integration_card("deluge", {"url": "http://d:8112", "pass_env": "DELUGE_PASS",
                                              "torrent_roots": ["/host/x"]}, None, None, keys=rows)
        self.assertIn("id='int-deluge'", card)
        self.assertIn("value='http://d:8112'", card)
        self.assertIn(">/host/x</textarea>", card)
        self.assertIn("e.g. http://192.168.1.10:8112", card)
        self.assertIn("action='/settings/key'", card)                       # Save and test, the Keys gate
        self.assertIn("Save and test", card)
        tests = re.findall(r"<form class=inline method=post action='/settings/test'>.*?</form>", card)
        self.assertEqual(len(tests), 1)
        self.assertEqual(re.findall(r"name='(\w+)'", tests[0]), ["client"])
        self.assertIn("value='deluge'", tests[0])
        self.assertIn("Test the connection", tests[0])
        assert_scripts_ok(self, card)
        self.assertNotIn("/settings/test", S._integration_card("deluge", None, None, None))   # not set up: no Test
        self.assertNotIn("/settings/test", S._integration_card("qbit", {"url": "http://q"}, None, None))
        rt = S._integration_card("rtorrent", {"url": "scgi://r:5000"}, None, None)
        self.assertIn("value='scgi://r:5000'", rt)
        self.assertIn("e.g. http://192.168.1.10:80/RPC2", rt)
        self.assertIn("takes no login", rt)
        # no field that turns a writer on, on any of the three: their one switch is its own danger confirm
        for kind in KINDS:
            for key, *_ in S.INTEGRATION_EDITORS[kind][1]:
                self.assertNotIn((kind, key), S.WRITER_SWITCH_KEYS)
            self.assertEqual([sw for sw, (card, *_r) in S.PAGE_SWITCHES.items() if card == kind], [f"{kind}.writes"])

    def test_the_page_lists_them_in_download_clients(self):
        html = S.render_integration_forms({"blocks": {"transmission": {"url": "http://t:9091"}}})
        grp = html.split("<h3 class=igrp>Download clients</h3>")[1].split("<h3 class=igrp>")[0]
        for kind in KINDS:
            self.assertIn(f"id='int-{kind}'", grp)
        self.assertIn("Configured", grp.split("id='int-transmission'")[1].split("</summary>")[0])

    def test_keys_slots_and_setup_snippets(self):
        c = {"transmission": {"url": "http://t:9091", "user_env": "TR_USER", "pass_env": "TR_PASS"},
             "deluge": {"url": "http://d:8112", "pass_env": "DELUGE_PASS"}, "rtorrent": {"url": "scgi://r:5000"}}
        slots = {(s["kind"], s["env"]) for s in T.secret_slots(c)}
        self.assertLessEqual({("transmission", "TR_USER"), ("transmission", "TR_PASS"), ("deluge", "DELUGE_PASS")},
                             slots)
        self.assertFalse([s for s in slots if s[0] == "rtorrent"])          # scgi: no login, no slot
        for kind in KINDS:
            snip = S.setup_snippet(kind)
            self.assertIn(f"open={kind}#int-{kind}", snip)
            self.assertIn(f"&quot;{kind}&quot;", snip)
            self.assertNotIn("Rename to", snip)

    def test_status_links_and_jobs(self):
        for name, card in (("Transmission", "transmission"), ("Deluge", "deluge"), ("rTorrent", "rtorrent"),
                           ("qBittorrent", "qbit"), ("NZBGet", "nzbget")):
            self.assertEqual(S.client_card(name), card)
        html = S.error_fix_html("Connection refused", "deluge")
        self.assertIn("open=deluge#int-deluge", html)
        # torrent-audit reads any torrent client
        self.assertIsNone(S.job_missing_app("torrent-audit", ["rtorrent"]))
        self.assertEqual(S.job_missing_app("torrent-audit", []), "qbit")
        self.assertIn("a torrent client", S.needs_app_html("qbit", True))
        self.assertIn("qBittorrent", S.needs_app_html("qbit"))
        self.assertIsNone(S.job_missing_app("mover-pause", ["rtorrent"]))          # any torrent client's writes
        self.assertEqual(S.job_missing_app("qbit-tag", ["rtorrent"]), "qbit")      # rTorrent has no tags


class TestClient(SC.Base):
    def setUp(self):
        super().setUp()
        self.calls = []

        def fake(args):
            self.calls.append(args)
            return subprocess.CompletedProcess(args, 0, "  OK     Deluge connection: Deluge 2.1.1 answered\n"
                                                        "TEST KEY: OK deluge\n", "")
        self.svc.key_runner = fake
        self.svc.cfg["deluge"] = {"url": "http://deluge:8112", "pass_env": "DELUGE_PASS"}

    def post(self, form):
        return self.req("POST", "/settings/test", self.html(self.ck), form)

    def test_runs_test_client_with_a_fixed_argument_list(self):
        code, _, h = self.post({"client": "deluge"})
        self.assertEqual(code, 303)
        self.assertIn("/settings?tab=integrations&open=deluge&msg=", h["Location"])
        self.assertTrue(h["Location"].endswith("#int-deluge"))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][-2:], ["test-client", "deluge"])
        self.assertNotIn("http://deluge:8112", " ".join(self.calls[0]))       # never an address from anywhere

    def test_refusals(self):
        for form in ({"client": "qbit"}, {"client": "../x"}, {"client": "rtorrent"}, {"client": "transmission"}):
            with self.subTest(form=form):
                code, _, h = self.post(form)
                self.assertEqual(code, 303)
                self.assertIn("error=", h["Location"])
        self.assertEqual(self.calls, [])                                     # nothing ran
        code, _, h = self.req("POST", "/settings/test", self.html(), {"client": "deluge"})   # not logged in
        self.assertNotIn("msg=", h.get("Location", ""))
        self.assertEqual(self.calls, [])

    def test_failed_test_comes_back_to_the_card(self):
        self.svc.key_runner = lambda args: subprocess.CompletedProcess(
            args, 1, "  FAILED Deluge connection: Deluge auth.login: refused\nTEST KEY: FAILED deluge\n", "")
        code, _, h = self.post({"client": "deluge"})
        self.assertEqual(code, 303)
        self.assertIn("open=deluge&error=", h["Location"])


class ArrtoolTestClient(unittest.TestCase):
    def run_cmd(self, conf, answer):
        out = []
        m = SimpleNamespace(c={"rtorrent": conf})
        with mock.patch.object(T, "dl_client_answer", answer), \
                mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(map(str, a)))):
            rc = T.cmd_test_client(m, SimpleNamespace(kind="rtorrent"))
        return rc, "\n".join(out)

    def test_ok_and_failed_lines(self):
        rc, out = self.run_cmd({"url": "scgi://r:5000"}, lambda m, k: "rTorrent 0.9.8 answered")
        self.assertEqual(rc, 0)
        self.assertIn("OK     rTorrent connection: rTorrent 0.9.8 answered", out)
        self.assertEqual(S.key_test_words(out.splitlines()), "rTorrent connection works: rTorrent 0.9.8 answered.")

        def boom(m, k):
            raise RuntimeError("login refused for made-up-pw-123")
        with mock.patch.dict(os.environ, {"RU_PASS": "made-up-pw-123"}):
            rc, out = self.run_cmd({"url": "http://r/RPC2", "pass_env": "RU_PASS"}, boom)
        self.assertEqual(rc, 1)
        self.assertIn("FAILED rTorrent connection", out)
        self.assertNotIn("made-up-pw-123", out)

    def test_only_the_read_only_classes(self):
        self.assertEqual(sorted(T.DL_CLASSES), ["deluge", "nzbget", "rtorrent", "transmission"])
        # qBittorrent's Test (a row of several qBittorrents) is one GET of app/version through QbitClient, whose
        # allowlist refuses every write path before a request goes out
        self.assertIn("app/version", T.QB_GET_PATHS)
        for p in ("torrents/delete", "app/setPreferences"):
            with self.assertRaises(PermissionError):
                T.QbitClient("http://127.0.0.1:9", api_key="K").get(p)
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            T.main(["test-client", "flood"])


class Detect(unittest.TestCase):
    def test_probes(self):
        self.assertTrue(T._id_transmission(409, {"X-Transmission-Session-Id": "abc"}, "")[0])
        self.assertTrue(T._id_transmission(401, {"WWW-Authenticate": 'Basic realm="Transmission"'}, "")[0])
        self.assertFalse(T._id_transmission(200, {}, "<title>qBittorrent</title>")[0])
        self.assertTrue(T._id_rtorrent(401, {"WWW-Authenticate": 'Basic realm="ruTorrent"'}, "")[0])
        self.assertTrue(T._id_rtorrent(200, {}, "<?xml version='1.0'?><methodResponse><fault/></methodResponse>")[0])
        self.assertFalse(T._id_rtorrent(200, {}, "<title>Sonarr</title>")[0])
        self.assertTrue(T.DETECT_PROBES["deluge"][0][1](200, {}, "<title>Deluge: Web UI 2.1.1</title>")[0])

    def test_arr_candidates(self):
        def conn(impl, host, port, url_base=None):
            f = [{"name": "host", "value": host}, {"name": "port", "value": port},
                 {"name": "password", "value": "made-up-secret"}]
            if url_base is not None:
                f.append({"name": "urlBase", "value": url_base})
            return {"implementation": impl, "fields": f}
        rows = {"/downloadclient": [conn("Transmission", "10.0.0.5", 9091, "/transmission/"),
                                    conn("Deluge", "10.0.0.5", 8112), conn("RTorrent", "10.0.0.6", 80, "RPC2")]}
        m = SimpleNamespace(c={"connection": {"method": "local", "host": "10.0.0.2"},
                               "instances": {"radarr": {"app": "radarr"}}})
        c = T.detect_arr_candidates(m, read=lambda n, p: rows.get(p, []))
        self.assertEqual([(b, u) for b, u, *_ in c], [("transmission", "http://10.0.0.5:9091"),
                                                     ("deluge", "http://10.0.0.5:8112"),
                                                     ("rtorrent", "http://10.0.0.6:80/RPC2")])
        self.assertNotIn("made-up-secret", json.dumps(c))
        answers = {"http://10.0.0.5:9091/transmission/rpc": (409, {"X-Transmission-Session-Id": "x"}, ""),
                   "http://10.0.0.6:80/RPC2": (401, {"WWW-Authenticate": 'Basic realm="rutorrent"'}, "")}

        def get(u):
            if u not in answers:
                raise OSError("refused")
            return answers[u]
        found = {r["block"]: r for r in T.detect_apps(m, folders=[], get=get, candidates=c)}
        self.assertEqual(found["transmission"]["address"], "http://10.0.0.5:9091")
        self.assertEqual(found["rtorrent"]["address"], "http://10.0.0.6:80/RPC2")
        self.assertNotIn("deluge", found)                    # named, but didn't answer as Deluge


class Wizard(unittest.TestCase):
    def test_offered_when_an_arr_uses_one(self):
        cfg = W.fixture()
        for k in KINDS:
            cfg.pop(k, None)
        d = S.wizard_draft_from_config(cfg)
        html = S._wiz_apps(d, W.ctx(cfg))
        for k in KINDS:
            self.assertNotIn(f"name='appurl~{k}'", html)
        self.assertIn("It shows here once Radarr or Sonarr lists it as a download client", html)
        html = S._wiz_apps(d, W.ctx(cfg, arr_dl_kinds=["deluge", "qbit"], arr_dl_read=True))
        self.assertIn("name='appurl~deluge'", html)
        self.assertIn("e.g. http://192.168.1.10:8112", html)
        self.assertNotIn("name='appurl~transmission'", html)

    def test_static_address_saved_and_checked(self):
        cfg = W.fixture()
        d = S.wizard_update(5, {"appurl~rtorrent": "scgi://10.0.0.6:5000"}, S.wizard_draft_from_config(cfg),
                            W.ctx(cfg, arr_dl_kinds=["rtorrent"]))
        self.assertEqual(d["apps"]["rtorrent"], "scgi://10.0.0.6:5000")
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["rtorrent"], {"url": "scgi://10.0.0.6:5000"})
        self.assertEqual(S.wizard_clean({"draft": {"apps": {"rtorrent": "scgi://10.0.0.6:5000",
                                                            "deluge": "scgi://x:1"}}})["draft"].get("apps"),
                         {"rtorrent": "scgi://10.0.0.6:5000"})
        for bad, why in (("scgi://10.0.0.6", "needs a port"), ("ftp://x", "http"),
                         ("http://u:p@10.0.0.6/RPC2", "http")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, why):
                S.wizard_update(5, {"appurl~rtorrent": bad}, S.wizard_draft_from_config(cfg), W.ctx(cfg))
        with self.assertRaisesRegex(ValueError, "http"):
            S.wizard_update(5, {"appurl~transmission": "scgi://t:5000"}, S.wizard_draft_from_config(cfg),
                            W.ctx(cfg))

    def test_arr_dl_kinds_from_the_apps_check(self):
        svc = S.Service.__new__(S.Service)
        svc.report = lambda name: {"instances": {"radarr": {"dl_kinds": ["transmission", "qbit", "bogus"]},
                                                 "sonarr": {"dl_kinds": ["nzbget"]}, "lidarr": {}}}
        self.assertEqual(svc.arr_dl_kinds(), {"arr_dl_kinds": ["nzbget", "qbit", "transmission"], "arr_dl_read": True})
        svc.report = lambda name: None
        self.assertEqual(svc.arr_dl_kinds(), {"arr_dl_kinds": [], "arr_dl_read": False})


class SchemaAndImport(unittest.TestCase):
    def test_schema_closes_the_blocks(self):
        with open(os.path.join(ROOT, "config", "schema", "instances.schema.json")) as fh:
            sch = json.load(fh)["properties"]
        # NZBGet may be several servers: one block, or a list of the same block (oneOf)
        one, many = sch["nzbget"]["oneOf"]
        self.assertEqual((many["type"], many["items"]), ("array", one))
        for kind in KINDS + ("nzbget",):
            blk = one if kind == "nzbget" else sch[kind]
            self.assertFalse(blk["additionalProperties"])
            self.assertEqual(set(blk["properties"]), T.DL_CLIENT_KEYS[kind])
        self.assertTrue(re.match(sch["rtorrent"]["properties"]["url"]["pattern"], "scgi://r:5000"))
        self.assertFalse(re.match(sch["deluge"]["properties"]["url"]["pattern"], "scgi://r:5000"))

    def test_decluttarr_note_names_the_cards(self):
        res = T.ImportResult("decluttarr", SimpleNamespace(c={"instances": {}}))
        T.import_decluttarr(res, {"general": {}, "download_clients": {"qbittorrent": [{}], "transmission": [{}]}}, {})
        row = next(r for r in res.mapped if r["from"] == "download_clients")
        self.assertIn("cards: Transmission, qBittorrent", row["note"])


class SaveThroughTheModelCheck(C.ServiceBase):
    def test_each_card_saves(self):
        svc = self.service()
        for f in ({"block": "transmission", "url": "http://t:9091", "pass_env": "TR_PASS", "user_env": "TR_USER"},
                  {"block": "deluge", "url": "http://d:8112", "pass_env": "DELUGE_PASS"},
                  {"block": "rtorrent", "url": "scgi://r:5000", "torrent_roots": "/host/t"}):
            mutate, what = S.config_mutation(dict(f, section="integration"), svc.cfg)
            self.assertTrue(svc.save_config(mutate, what))
        with open(self.cpath) as fh:
            saved = json.load(fh)
        self.assertEqual(saved["rtorrent"], {"url": "scgi://r:5000", "torrent_roots": ["/host/t"]})
        self.assertEqual(saved["deluge"]["pass_env"], "DELUGE_PASS")
        self.assertEqual(len(os.listdir(os.path.join(svc.state_dir, "config-backups"))), 3)


if __name__ == "__main__":
    unittest.main()
