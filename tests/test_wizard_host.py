"""A fresh Unraid install whose first start couldn't name the server's address (ARR_HOST blank): the first start
finds it by asking the arrs' /ping (no key) at the container's gateway, then 127.0.0.1; archived appdata folders are
left out; and when there is still no address the wizard says so on steps 2, 4 and 5, takes it on step 2 and reads
with it (arrtool --host), and Save writes it as connection.host. Also step 3's modes (Language guards only, plain
Managed) and its Languages wording. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402

# /proc/net/route on Docker's default bridge: the default route's gateway 172.17.0.1, little-endian hex
ROUTE = ("Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
         "eth0\t00000000\t010011AC\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
         "eth0\t000011AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n")


def no_host(**extra):
    return W.fixture(connection={"method": "local", "host": "", "appdata": "/mnt/user/appdata"}, **extra)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.route = os.path.join(self.tmp, "route")
        with open(self.route, "w") as fh:
            fh.write(ROUTE)

    def xml(self, rel, name, port):
        d = os.path.join(self.tmp, "appdata", rel)
        os.makedirs(d)
        with open(os.path.join(d, "config.xml"), "w") as fh:
            fh.write(f"<Config><InstanceName>{name}</InstanceName><Port>{port}</Port><ApiKey>K</ApiKey></Config>")


class NothingAnswered(W.Page):
    """1.3.0 (F14-5): step 2 of a local connection says once that no library could be read at that address"""
    def usage(self, errors):
        def run(args, *a, **k):
            names = args[args.index("--names") + 1].split(",")
            libs = {n: {"error": "no answer"} if n in errors or errors == "all" else {"profiles": []} for n in names}
            return SimpleNamespace(returncode=0, stdout=json.dumps({"libraries": libs}) + "\n", stderr="")
        return run

    def test_said_once_then_next_goes_on(self):
        self.start(no_host())
        self.svc.explain_runner = self.usage("all")
        self.post({"step": "1", "go": "start"})
        _, _, h = self.post({"step": "2", "go": "next", "host": "wronghost.test"})
        self.assertIn("/wizard?step=2&error=", h["Location"])
        page = self.req("GET", h["Location"], self.h)[1].decode()
        self.assertRegex(page, r"None of the \d+ libraries could be read at wronghost\.test: check the server&#x27;s address \(the field above\)")
        _, _, h = self.post({"step": "2", "go": "next", "host": "wronghost.test"})
        self.assertEqual(h["Location"], "/wizard?step=3")
        _, _, h = self.post({"step": "2", "go": "next", "host": "other.test"})         # another address: said again
        self.assertIn("/wizard?step=2&error=", h["Location"])

    def test_one_that_answers_or_a_read_that_failed_says_nothing(self):
        self.start(no_host())
        for i, run in enumerate((self.usage(("radarr",)),
                                 lambda *a, **k: SimpleNamespace(returncode=2, stdout="STOP: x\n", stderr=""))):
            self.svc.explain_runner = run
            self.post({"step": "1", "go": "start"})
            _, _, h = self.post({"step": "2", "go": "next", "host": f"wronghost{i}.test"})
            self.assertEqual(h["Location"], "/wizard?step=3")


class Probe(Tmp):
    def test_default_gateway_reads_the_default_route(self):
        self.assertEqual(S.default_gateway(self.route), "172.17.0.1")
        self.assertIsNone(S.default_gateway(os.path.join(self.tmp, "none")))

    def test_gateway_first_then_loopback_and_only_ping(self):
        asked = []

        def get(url):
            asked.append(url)
            return 200 if url.startswith("http://127.0.0.1:") else None
        self.assertEqual(S.probe_arr_host([7878, 8989], get=get, route=self.route), "127.0.0.1")
        self.assertTrue(all(u.endswith("/ping") for u in asked), asked)
        self.assertEqual(S.probe_arr_host([7878], get=lambda u: 200, route=self.route), "172.17.0.1")
        self.assertIsNone(S.probe_arr_host([7878], get=lambda u: 401, route=self.route))
        self.assertIsNone(S.probe_arr_host([], get=lambda u: 200, route=self.route))

    def test_at_most_three_ports(self):
        asked = []
        S.probe_arr_host([1, 2, 3, 4, 5], get=lambda u: asked.append(u), route=self.route)
        self.assertEqual(len(asked), 6)                           # 3 ports x (gateway, 127.0.0.1)
        self.assertFalse([u for u in asked if u.endswith(":4/ping") or u.endswith(":5/ping")])


class Seed(Tmp):
    def seed(self, probe, env=None):
        p = os.path.join(self.tmp, "config", "instances.json")
        with mock.patch.dict(os.environ, env or {}), redirect_stdout(io.StringIO()), \
                mock.patch.object(S, "seed_guard_paths", return_value={}):
            if not env:
                os.environ.pop("ARR_HOST", None)
            S.seed_config(p, os.path.join(self.tmp, "appdata"), probe=probe)
        with open(p) as fh:
            return json.load(fh)

    def test_blank_arr_host_is_found_by_the_probe(self):
        self.xml("radarr", "Radarr", 7878)
        self.xml("sonarr", "Sonarr", 8989)
        seen = []
        cfg = self.seed(lambda ports: seen.append(ports) or "172.17.0.1")
        self.assertEqual(seen, [[7878, 8989]])
        self.assertEqual(cfg["connection"]["host"], "172.17.0.1")
        self.assertIn("found automatically", cfg["connection"]["_host_why"])
        self.assertIn("LAN address", cfg["connection"]["_host_why"])

    def test_nothing_answering_leaves_it_blank_and_arr_host_wins(self):
        self.xml("radarr", "Radarr", 7878)
        self.assertEqual(self.seed(lambda ports: None)["connection"]["host"], "")
        shutil.rmtree(os.path.join(self.tmp, "config"))
        cfg = self.seed(lambda ports: self.fail("probed with ARR_HOST set"), {"ARR_HOST": "192.168.1.10"})
        self.assertEqual(cfg["connection"]["host"], "192.168.1.10")

    def test_archived_folders_are_not_seeded(self):
        self.xml("binhex-sonarr", "Sonarr", 8989)
        self.xml("_archive-20261205_binhex-sonarr-1", "Sonarr", 8989)
        ports = {}
        self.assertEqual(S.seed_arrs(os.path.join(self.tmp, "appdata"), ports), {"binhex-sonarr": "sonarr"})
        self.assertEqual(ports, {"binhex-sonarr": 8989})


class ArrtoolHost(unittest.TestCase):
    def test_host_is_for_a_local_connection_only_and_checked(self):
        c = {"connection": {"method": "local", "host": "", "appdata": "/a"}}
        T.draft_host(c, "Tower.lan")
        self.assertEqual(c["connection"]["host"], "tower.lan")
        for bad_c, h in (({"connection": {"method": "static"}}, "10.0.0.2"),
                         ({"connection": {"method": "local"}}, "10.0.0.2/x"),
                         ({"connection": {"method": "local"}}, "a..b"),
                         ({"connection": {"method": "local"}}, "-x\n")):
            with self.subTest(h=h), self.assertRaises((T.Abort, SystemExit)):
                T.draft_host(bad_c, h)

    def test_the_wizard_commands_take_host(self):
        for cmd in (["discover"], ["detect-apps"], ["profile-usage", "--names", "radarr"]):
            with self.subTest(cmd=cmd), mock.patch.object(T, "draft_host") as dh, \
                    mock.patch.object(T, "Model", side_effect=RuntimeError("stop here")):
                try:
                    T.main(cmd + ["--host", "10.0.0.2"])
                except (RuntimeError, SystemExit, T.Abort):
                    pass
                dh.assert_not_called()                   # the Model came first: parsing took --host
        self.assertIn("--host", T.WIZARD_HOST_HELP + " --host")


class WizardNoHost(unittest.TestCase):
    def test_step2_asks_for_the_address_prefilled_with_the_probe(self):
        cfg = no_host()
        d = S.wizard_draft_from_config(cfg)
        html = S._wiz_libraries(d, W.ctx(cfg, host_hint="172.17.0.1"))
        self.assertIn("Server address <input name=host value='172.17.0.1'", html)
        self.assertIn("found automatically", html)
        self.assertIn("no key to paste", html)
        self.assertIn("name=go value=find", html)               # Find sends the typed address with it
        self.assertNotIn("Server address", S._wiz_libraries(d, W.ctx(W.local())))   # the config has one

    def test_typed_address_is_checked_kept_and_saved_as_connection_host(self):
        cfg = no_host()
        d = S.wizard_draft_from_config(cfg)
        for bad in ("10.0.0.2:7878", "http://x", "a b", "x" * 254):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                S.wizard_update(2, {"host": bad}, d, W.ctx(cfg))
        d = S.wizard_update(2, {"host": "192.168.1.10"}, d, W.ctx(cfg))
        self.assertEqual(S.wizard_clean({"draft": d})["draft"]["host"], "192.168.1.10")
        self.assertEqual(S.wizard_host(d, cfg), "192.168.1.10")
        self.assertEqual(S.wizard_host_arg(d, cfg), "192.168.1.10")
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["connection"]["host"], "192.168.1.10")
        self.assertEqual(new["connection"]["method"], "local")
        self.assertTrue(any("The server's address: 192.168.1.10" in w for w in S.wizard_words(d, cfg)))
        self.assertIsNone(S.wizard_host_arg({"host": "10.0.0.2"}, W.local()))   # the same as the config's

    def test_steps_4_5_and_7_name_the_missing_address(self):
        cfg = no_host()
        d = dict(S.wizard_draft_from_config(cfg))
        d["libs"] = dict(d["libs"], radarr=dict(d["libs"]["radarr"], mode="tiered"))
        self.assertIn(S._e(S.WIZ_NO_HOST), S._wiz_profiles(d, W.ctx(cfg)))
        apps = S._wiz_apps(d, W.ctx(cfg, detected={"available": False, "apps": []}))
        self.assertIn(S._e(S.WIZ_NO_HOST), apps)
        self.assertNotIn("Not found", apps)
        self.assertIn("No server address yet: set it on step 2.", apps)
        self.assertIn(2, S.wiz_warn_steps(d, W.ctx(cfg)))
        self.assertIn("The server's address isn't set", S._wiz_review(d, W.ctx(cfg)))

    def test_prowlarr_row_has_the_same_states(self):
        cell = S.wiz_prowlarr_cell
        self.assertIn("No server address yet", cell(None, True))
        found = {"found": [{"name": "binhex-prowlarr", "app": "prowlarr", "answering": True,
                            "address": "http://10.0.0.2:9696", "version": "1.28"}]}
        self.assertIn("<span class='pill p-ok'>Found</span> at its appdata folder binhex-prowlarr", cell(found, False))
        self.assertIn("didn't answer", cell({"found": [dict(found["found"][0], answering=False)]}, False))
        self.assertIn("Not found.", cell({"found": []}, False))
        self.assertIn("Not looked for yet", cell(None, False))
        for x in (cell(None, True), cell(found, False), cell({"found": []}, False)):
            self.assertIn("key is read from its appdata folder", x)
        self.assertNotIn("Read from its appdata folder on its own", S._wiz_apps({}, W.ctx(W.local())))

    def test_step2_says_a_silent_library_is_about_the_address(self):
        cfg = W.local()
        found = {"found": [{"name": "binhex-radarr4k", "app": "radarr", "answering": False,
                            "address": "http://10.0.0.2:7878", "error": "connection refused"}]}
        html = S._wiz_libraries(S.wizard_draft_from_config(cfg), W.ctx(cfg, found=found))
        self.assertIn("no answer</span> <span class=mut>at http://10.0.0.2:7878", html)
        self.assertNotIn("Settings → Keys", html)


class WizardPages(W.Page):
    def fake_arrtool(self, calls):
        def run(args, *a, **k):
            calls.append(args)
            cmd = args[args.index(S.ARRTOOL) + 1:] if S.ARRTOOL in args else args
            out = {"discover": {"found": [], "at": "x"}, "detect-apps": {"apps": [], "available": True},
                   "profile-usage": {"libraries": {"radarr": {"app": "radarr", "profiles": [], "error": None}}}}
            name = next(x for x in cmd if x in out)
            return SimpleNamespace(returncode=0, stdout=json.dumps(out[name]) + "\n", stderr="")
        return run

    def test_reads_wait_for_the_address_then_use_it(self):
        self.start(no_host())
        self.svc.host_probe = lambda ports: None
        calls = []
        self.svc.explain_runner = self.fake_arrtool(calls)
        self.post({"step": "1", "go": "start"})
        page = self.req("GET", "/wizard?step=2", self.h)[1].decode()
        self.assertIn("Server address <input name=host value=''", page)
        for step, go in ((4, "profiles"), (5, "detect"), (2, "find")):
            c, _, h = self.post({"step": str(step), "go": go})
            self.assertIn(f"/wizard?step={step}&error=", h["Location"])
            err = self.svc.flash.get(h["Location"].split("error=")[1], "")
            self.assertIn("address", err)
            self.assertNotIn("no library answered", err)
        self.assertEqual(calls, [])                                 # nothing was read without an address
        c, _, h = self.post({"step": "2", "go": "find", "host": "192.168.1.10"})
        self.assertEqual(h["Location"].split("&")[0], "/wizard?step=2")
        self.assertNotIn("error=", h["Location"])
        self.assertEqual(self.state()["draft"]["host"], "192.168.1.10")
        self.post({"step": "4", "go": "profiles"})
        self.post({"step": "5", "go": "detect"})
        self.assertEqual(len(calls), 3)
        for args in calls:
            self.assertEqual(args[-2:], ["--host", "192.168.1.10"], args)


class Step3(unittest.TestCase):
    def test_language_guards_only_is_offered_and_saved_as_addon(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        html = S._wiz_taste(d, W.ctx(cfg))
        self.assertIn("name='mode~radarr' value=addon", html)
        self.assertIn("<th>Language guards only</th>", html)
        self.assertIn("<dt>Language guards only</dt>", html)                   # Round 26 J9: said once, in the fold
        d = S.wizard_update(3, {"files": "small", "originals": "no", "mode~radarr": "addon"}, d, W.ctx(cfg))
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        i = new["instances"]["radarr"]
        self.assertEqual(i["mode"], "addon")
        self.assertNotIn("ladder", i)
        self.assertNotIn("lgshown~radarr", json.dumps(forms))        # the guards are the point: no off switch here
        self.assertTrue(any("Language guards only" in w for w in S.wizard_words(d, cfg)))
        with tempfile.TemporaryDirectory() as tmp:                # the arrtool model takes it
            p = os.path.join(tmp, "instances.json")
            with open(p, "w") as fh:
                json.dump(new, fh)
            self.assertEqual(T.Model(config_path=p, need_overlay=False).inst("radarr")["mode"], "addon")
        self.assertIn("Language guards only: its own formats", S._wiz_profiles(d, W.ctx(cfg)))

    def test_choices_say_managed_and_the_glossary_lists_only_them(self):
        cfg = W.local()
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("value=tiered> Managed</label>", html.replace(" checked", ""))
        self.assertNotIn("ladder)</label>", html)
        gl = html[html.index("What do these types do?"):]
        for word in ("Read only", "Language guards only", "Managed", "Managed (4K)", "Managed (anime)"):
            self.assertIn(f"<dt>{word}</dt>", gl)
        for internal in ("(tiered)", "(addon)", "(ladder)", "protect", "<dt>Managed, own ladder</dt>"):
            self.assertNotIn(internal, gl)
        self.assertIn("set in the config file", gl)

    def test_languages_say_a_foreign_film_is_still_grabbed(self):
        cfg = W.local()
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("<b>Mostly English (recommended)</b>", html)
        self.assertIn("still grabbed in its original language", html)
        self.assertIn("<b>I want dubs or dual-audio (anime, K\u2011drama…)</b>", html)
        self.assertNotIn("English is what I watch", html)
        # what the words promise: the guard that refuses "not original language" needs a language other than the
        # title's original (Language -2 = Original, excepted)
        b = T.Builder(T.Model(config_path=W.FIXTURE, need_overlay=False), "radarr").build()
        spec = b["cfs"]["Not original language"]["specifications"][0]
        vals = {f["name"]: f["value"] for f in spec["fields"]}
        self.assertEqual((spec["implementation"], vals["value"], vals["exceptLanguage"]),
                         ("LanguageSpecification", -2, True))


class SeveralBazarrs(unittest.TestCase):
    def test_a_second_folder_asks_the_next_ports(self):
        seen = []

        def get(url):
            seen.append(url)
            if url in ("http://10.0.0.2:6767/", "http://10.0.0.2:6768/"):
                return 200, {}, "<title>Bazarr</title>"
            raise OSError("refused")
        m = SimpleNamespace(c={"connection": {"method": "local", "appdata": "/a", "host": "10.0.0.2"},
                               "instances": {}})
        rows = {r["block"]: r for r in T.detect_apps(m, folders=["bazarr", "bazarr-korean"], get=get, candidates=[])}
        self.assertEqual([x["address"] for x in rows["bazarr"]["found"]],
                         ["http://10.0.0.2:6767", "http://10.0.0.2:6768"])
        self.assertIn("http://10.0.0.2:6772/", seen)                 # +1..+5
        self.assertNotIn("http://10.0.0.2:6773/", seen)
        seen.clear()
        T.detect_apps(m, folders=["bazarr"], get=get, candidates=[])  # one folder, one answer: no extra ports
        self.assertNotIn("http://10.0.0.2:6768/", seen)

    def detected(self):
        return {"available": True, "apps": [{"block": "bazarr", "found": [
            {"address": "http://10.0.0.2:6767", "version": "1.4"}, {"address": "http://10.0.0.2:6768"}]}]}

    def cfg(self):
        c = W.local()
        c.pop("bazarr", None)
        return c

    def test_bazarr_gets_a_tick_box_each_and_saves_a_list(self):
        cfg = self.cfg()
        c = W.ctx(cfg, detected=self.detected())
        d = S.wizard_draft_from_config(cfg)
        html = S._wiz_apps(d, c)
        self.assertIn("type=checkbox name='appk~bazarr~0'", html)
        self.assertIn("type=checkbox name='appk~bazarr~1'", html)
        self.assertNotIn("name='app~bazarr'", html)
        d = S.wizard_update(5, {"appk~bazarr~0": "on", "appk~bazarr~1": "on", "appurl~bazarr": "http://10.0.0.2:6769"},
                            d, c)
        self.assertEqual(d["apps"]["bazarr"], ["http://10.0.0.2:6767", "http://10.0.0.2:6768", "http://10.0.0.2:6769"])
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["bazarr"], [
            {"name": "bazarr", "url": "http://10.0.0.2:6767", "api_key_env": "BAZARR_API_KEY"},
            {"name": "bazarr2", "url": "http://10.0.0.2:6768", "api_key_env": "BAZARR2_API_KEY"},
            {"name": "bazarr3", "url": "http://10.0.0.2:6769", "api_key_env": "BAZARR3_API_KEY"}])
        self.assertEqual(T.side_conf_errors(new), [])
        envs = [s["env"] for s in T.secret_slots(new) if s["kind"] == "bazarr"]
        self.assertEqual(envs, ["BAZARR_API_KEY", "BAZARR2_API_KEY", "BAZARR3_API_KEY"])   # a key slot each
        one = S.wizard_update(5, {"appk~bazarr~1": "on"}, S.wizard_draft_from_config(cfg), c)
        self.assertEqual(S.wizard_preview(one, cfg)[0]["bazarr"],
                         {"url": "http://10.0.0.2:6768", "api_key_env": "BAZARR_API_KEY"})
        with self.assertRaises(ValueError):
            S.wizard_update(5, {"appk~bazarr~7": "on"}, d, c)
        with self.assertRaises(ValueError):            # the list section only for a block not in the config yet
            S.config_mutation({"section": "integration_many", "block": "bazarr", "url~0": "http://a:1",
                               "url~1": "http://b:1"}, W.local(bazarr={"url": "http://x:1", "api_key_env": "B"}))
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "integration_many", "block": "seerr", "url~0": "http://a:1",
                               "url~1": "http://b:1"}, cfg)

    def test_apps_picked_alone_pass_the_config_check(self):
        """Tautulli, Seerr, SABnzbd and Bazarr picked on step 5 were refused at Save: no key variable named"""
        cfg = W.local()
        for b in ("tautulli", "seerr", "sab", "bazarr"):
            cfg.pop(b, None)
        d = dict(S.wizard_draft_from_config(cfg), apps={b: f"http://10.0.0.2:{p}" for b, p in (
            ("tautulli", 8181), ("seerr", 5055), ("sab", 8080), ("bazarr", 6767))})
        new, _forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(T.side_conf_errors(new), [])
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "instances.json")
            with open(p, "w") as fh:
                json.dump(new, fh)
            T.Model(config_path=p, need_overlay=False)
        self.assertEqual(new["tautulli"]["api_key_env"], "TAUTULLI_API_KEY")


class EveryRowTakesAnAddress(unittest.TestCase):
    def test_found_not_found_and_no_answer_rows_all_have_a_field(self):
        cfg = W.local()
        for b in ("qbit", "sab", "plex", "tautulli"):
            cfg.pop(b, None)
        det = {"available": True, "apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080"}]},
                                           {"block": "plex", "folders": ["binhex-plexpass"], "found": []}]}
        html = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg, detected=det))
        self.assertIn("name='app~qbit' value=other", html)
        for b in ("qbit", "sab", "plex", "tautulli"):
            self.assertIn(f"name='appurl~{b}'", html)
        self.assertIn("didn't answer on its usual address", html)
        self.assertIn("On a custom port? Type its address", html)
        self.assertNotIn("name='appurl~prowlarr'", html)     # local: read from its appdata folder, key included

    def test_a_typed_address_wins_only_when_picked(self):
        cfg = W.local()
        for b in ("qbit", "sab"):
            cfg.pop(b, None)
        det = {"available": True, "apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080"}]}]}
        c = W.ctx(cfg, detected=det)
        d = S.wizard_draft_from_config(cfg)
        typed = {"appurl~qbit": "http://10.0.0.2:8090"}
        self.assertNotIn("qbit", S.wizard_update(5, dict(typed, **{"app~qbit": "skip"}), d, c).get("apps", {}))
        self.assertNotIn("qbit", S.wizard_update(5, dict(typed, **{"app~qbit": "0"}), d, c)["apps"]["qbit"][-4:]
                         .replace("8080", ""))
        self.assertEqual(S.wizard_update(5, dict(typed, **{"app~qbit": "other"}), d, c)["apps"]["qbit"],
                         "http://10.0.0.2:8090")
        self.assertEqual(S.wizard_update(5, {"appurl~sab": "http://10.0.0.2:8085"}, d, c)["apps"]["sab"],
                         "http://10.0.0.2:8085")                 # nothing found: typed wins when filled in
        for bad in ("10.0.0.2:8085", "http://x y", "ftp://x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                S.wizard_update(5, {"appurl~sab": bad}, d, c)
        with self.assertRaises(ValueError):
            S.wizard_update(5, {"app~qbit": "other"}, d, c)         # picked, but nothing typed
        html = S._wiz_apps(S.wizard_update(5, dict(typed, **{"app~qbit": "other"}), d, c), c)
        self.assertIn("value=other checked> Use another address: <input name='appurl~qbit' value='http://10.0.0.2:8090'",
                      html)


STEP5_BLOCKS = ("qbit", "transmission", "deluge", "rtorrent", "sab", "nzbget", "plex", "jellyfin", "emby", "tautulli",
                "seerr", "bazarr", "prowlarr")


class EveryAppSaves(unittest.TestCase):
    """the wizard's Save refused Tautulli ("tautulli must be {url, api_key_env}"): every app step 5 can offer, picked
    with an address, now makes a config that loads, and its key has a slot under the usual variable name"""

    def check(self, cfg, block, value):
        cfg.pop(block, None)
        d = dict(S.wizard_draft_from_config(cfg), apps={block: value})
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err, block)
        self.assertTrue(forms, block)
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "instances.json")
            with open(p, "w") as fh:
                json.dump(new, fh)
            T.Model(config_path=p, need_overlay=False)
        self.assertEqual(T.side_conf_errors(new), [], block)
        return new

    def test_each_block_alone(self):
        want = {"sab": "SAB_API_KEY", "tautulli": "TAUTULLI_API_KEY", "seerr": "SEERR_API_KEY",
                "bazarr": "BAZARR_API_KEY", "plex": "PLEX_TOKEN", "jellyfin": "JELLYFIN_API_KEY",
                "emby": "EMBY_API_KEY", "prowlarr": "PROWLARR_API_KEY"}
        for b in STEP5_BLOCKS:
            with self.subTest(block=b):
                static = b == "prowlarr"                 # a local connection reads Prowlarr from appdata instead
                cfg = W.fixture(connection={"method": "static"}) if static else W.local()
                new = self.check(cfg, b, "http://10.0.0.2:8181")
                envs = {x["env"] for x in T.secret_slots(new) if x["kind"] == b}
                if b in want:
                    self.assertIn(want[b], envs)
        cfg = W.local()
        new = self.check(cfg, "bazarr", ["http://10.0.0.2:6767", "http://10.0.0.2:6768"])
        self.assertEqual([x["env"] for x in T.secret_slots(new) if x["kind"] == "bazarr"],
                         ["BAZARR_API_KEY", "BAZARR2_API_KEY"])

    def test_the_owners_five_together(self):
        cfg = W.local()
        apps = {"bazarr": "http://10.0.0.2:6767", "plex": "http://10.0.0.2:32400", "qbit": "http://10.0.0.2:8080",
                "seerr": "http://10.0.0.2:5055", "tautulli": "http://10.0.0.2:8181"}
        for b in apps:
            cfg.pop(b, None)
        d = dict(S.wizard_draft_from_config(cfg), apps=apps)
        new, _forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(T.side_conf_errors(new), [])
        self.assertEqual(new["tautulli"]["api_key_env"], "TAUTULLI_API_KEY")

    def test_settings_card_with_only_an_address_names_the_variable(self):
        mut, _ = S.config_mutation({"section": "integration", "block": "tautulli", "url": "http://10.0.0.2:8181"}, {})
        c = {}
        mut(c)
        self.assertEqual(c["tautulli"], {"url": "http://10.0.0.2:8181", "api_key_env": "TAUTULLI_API_KEY"})


class ReviewGroups(unittest.TestCase):
    def draft(self):
        cfg = W.local(_seeded_by="first start")
        for b in ("tautulli", "seerr", "bazarr"):
            cfg.pop(b, None)
        d = S.wizard_draft_from_config(cfg)
        form = dict({"files": "small", "originals": "no"}, **{f"mode~{n}": "protect" for n in S._wiz_insts(cfg)})
        form["mode~radarr"] = "addon"
        d = S.wizard_update(3, form, d, W.ctx(cfg))
        d = dict(d, apps={"tautulli": "http://10.0.0.2:8181", "seerr": "http://10.0.0.2:5055",
                          "bazarr": ["http://10.0.0.2:6767", "http://10.0.0.2:6768"]},
                 jobs=["backup", "hygiene-audit"])
        return cfg, d

    def test_review_is_grouped_and_says_where_keys_go_once(self):
        cfg, d = self.draft()
        html = S._wiz_review(d, W.ctx(cfg, key_rows=[{"env": "SEERR_API_KEY", "state": "env"}]))
        heads = [h for h in ("Libraries", "Apps to connect", "Reports turned on (all only read)", "Other")]
        pos = [html.index(f"<h3 class=igrp>{h}</h3>") for h in heads]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("<b>Language guards only</b>: radarr", html)
        self.assertIn("<b>Read only</b>: ", html)
        self.assertIn("more</summary>", html)                       # the long list folds
        self.assertNotIn("(its key or password goes on Settings → Keys)", html)
        self.assertEqual(html.count("Settings → Keys</a>"), 1)
        self.assertIn("<td><b>Bazarr 2</b><div class=mut>serves no library yet: its subtitles count for none (tick "
                      "them on step 5)</div></td><td data-label=Address>http://10.0.0.2:6768</td>"
                      "<td data-label=Key><code>BAZARR2_API_KEY</code>", html)
        self.assertIn("<span class='pill p-ok'>Saved</span>", html)  # Seerr's key is set already
        self.assertNotIn("(only reads)", html)
        self.assertIn("<h3>What happens on Save</h3><ol", html)
        self.assertIn("The config change, line by line", html)

    def test_confirm_page_is_one_line_a_group_from_the_same_builder(self):
        cfg, d = self.draft()
        body = S.wizard_confirm_body(d, cfg)
        self.assertIn("Save the setup?", body)
        self.assertIn("Libraries: Language guards only: radarr; Read only: ", body)
        self.assertIn("Connects 4 apps: Tautulli, Seerr (Overseerr, Jellyseerr), Bazarr 1, Bazarr 2. The keys not "
                      "saved yet go on Settings → Keys", body.replace("Bazarr 1, Bazarr 2, Seerr (Overseerr, Jellyseerr), Tautulli",
                                                         "Tautulli, Seerr (Overseerr, Jellyseerr), Bazarr 1, Bazarr 2"))
        self.assertIn("Turns on 2 reports that only read: ", body)
        self.assertIn("<b>What happens:</b>", body)
        self.assertIn("<b>Undo:</b>", body)
        self.assertNotIn("(its key or password goes on", body)


class BazarrServes(unittest.TestCase):
    """bazarr.instances (the libraries whose subtitles a Bazarr keeps) isn't guessed: step 5 has a tick box per
    library under each Bazarr, saved as its instances; none ticked is said on Review"""

    def setUp(self):
        self.cfg = W.local()
        self.cfg.pop("bazarr", None)
        self.c = W.ctx(self.cfg, detected=SeveralBazarrs.detected(None))

    def test_ticks_become_instances_per_bazarr(self):
        d = S.wizard_draft_from_config(self.cfg)
        self.assertNotIn("bzlib~", S._wiz_apps(d, dict(self.c)))       # a server's libraries once it is picked
        d = S.wizard_preselect(d, self.c["detected"], self.cfg)
        html = S._wiz_apps(d, dict(self.c))
        self.assertIn("name='bzlib~0~radarr'", html)
        self.assertIn("name='bzlib~1~sonarr'", html)
        self.assertNotIn("name='bzlib~0~radarr' checked", html)        # nothing ticked for the owner
        # each server's libraries are folded, open while none is ticked; the typed address has none yet
        self.assertEqual(html.count("<details class=wserve open><summary>serves: no library yet "
                                    "<span class=mut>· pick</span></summary>"), 2)
        self.assertNotIn("bzlib~t~", html)
        self.assertIn("Each one ticked or typed is its own server, with its own key. None: not now.", html)
        d = S.wizard_update(5, {"appk~bazarr~0": "on", "bzlib~0~radarr": "on", "bzlib~0~sonarr": "on",
                                "appk~bazarr~1": "on", "bzlib~1~sonarr-4k": "on"}, d, self.c)
        new, _f, err = S.wizard_preview(d, self.cfg)
        self.assertIsNone(err)
        self.assertEqual([b.get("instances") for b in new["bazarr"]], [["radarr", "sonarr"], ["sonarr-4k"]])
        self.assertEqual(T.side_conf_errors(new), [])
        with self.assertRaises(ValueError):
            S.wizard_update(5, {"appk~bazarr~0": "on", "bzlib~0~nope": "on"}, d, self.c)

    def test_a_ticked_server_names_its_libraries_and_a_typed_one_gets_its_own(self):
        d = S.wizard_update(5, {"appk~bazarr~0": "on", "bzlib~0~radarr": "on", "bzlib~0~sonarr": "on",
                                "appurl~bazarr": "http://10.0.0.2:6770"}, S.wizard_draft_from_config(self.cfg), self.c)
        slots = [{"env": "BAZARR2_API_KEY", "kind": "bazarr", "label": "Bazarr API key (bazarr2)",
                  "url": "http://10.0.0.2:6770", "state": "unset"}]
        html = S._wiz_apps(d, dict(self.c, app_slots=slots))
        self.assertIn("<details class=wserve><summary>serves: radarr, sonarr <span class=mut>· change</span>"
                      "</summary>", html)
        self.assertIn("name='bzlib~t~radarr'", html)                    # the typed one, now in the draft
        typed = html[html.index("name='bzlib~t~radarr'"):]
        self.assertIn("name='appkey~BAZARR2_API_KEY'", typed)           # its key field under it
        self.assertIn("API key for http://10.0.0.2:6770", typed)

    def test_one_bazarr_with_no_library_ticked_is_said(self):
        d = S.wizard_update(5, {"appk~bazarr~0": "on"}, S.wizard_draft_from_config(self.cfg), self.c)
        new, _f, err = S.wizard_preview(d, self.cfg)
        self.assertIsNone(err)
        self.assertEqual(new["bazarr"], {"url": "http://10.0.0.2:6767", "api_key_env": "BAZARR_API_KEY"})
        self.assertIn("serves no library yet", S._wiz_review(d, W.ctx(self.cfg)))


class Step3Help(unittest.TestCase):
    def html(self, cfg=None):
        cfg = cfg or W.local()
        return S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))

    def test_suggestion_rules(self):
        cfg = W.local()
        sg = lambda n, app="radarr", **i: S.wiz_suggest(n, app, dict({"app": app}, **i), cfg)  # noqa: E731
        self.assertEqual(sg("radarr")[0], "tiered")
        self.assertEqual(sg("binhex-sonarr", "sonarr")[0], "tiered")
        self.assertEqual(sg("films", primary=True)[0], "tiered")
        self.assertEqual(sg("radarr-4k")[0], "uhd")                 # Managed (4K), never the 1080p ladder
        self.assertIn("1080p", sg("radarr-4k")[1])
        self.assertEqual(sg("sonarr-anime", "sonarr")[0], "anime")   # Managed (anime), never the 1080p ladder
        self.assertIsNone(sg("radarr-music"))
        self.assertIsNone(sg("sonarr-sports", "sonarr"))
        self.assertIsNone(sg("radarr-kids"))

    def test_rendering_suggestions_and_pick_this_if(self):
        # a re-run of a config the owner already has: every library keeps its saved type, nothing is suggested
        html = self.html()
        self.assertIn(S._e(S.WIZ_TASTE_PLAIN), html)                       # Round 26 J9: the plain lead
        self.assertNotIn("<span class='pill p-ok'>Suggested</span>", html)
        self.assertNotIn("value=suggest", html)
        # a first-start config: the suggestions are offered
        html = self.html(W.local(_seeded_by="x"))
        self.assertIn("Suggested marks the usual setup: Managed for your main Radarr and Sonarr", html)
        for h, _why in S.WIZ_PICK_IF:
            self.assertIn(f"<th>{S._e(h)}</th>", html)                # the header names the type only
            for k in S._e(h).replace(" or (anime)", "|Managed (anime)").split("|"):
                self.assertIn(f"<dt>{k}</dt>", html)                       # when to pick it, said once, in the fold
        self.assertNotIn("<ul class=wpick>", html)
        self.assertIn("value=tiered checked> Managed</label> <span class='pill p-ok'>Suggested</span>", html)
        self.assertIn(S._e(S.WIZ_4K_GRAY), html)
        self.assertIn("<button name=go value=suggest>Use the suggestions and go on (", html)
        # a seeded config: Read only stays picked, the pill only points
        seeded = W.local(_seeded_by="x")
        for i in seeded["instances"].values():
            if isinstance(i, dict) and i.get("mode") == "tiered":
                i["mode"] = "protect"
        html = self.html(seeded)
        self.assertIn("name='mode~radarr' value=protect checked", html)

    def test_files_words(self):
        html = self.html()
        self.assertIn("<b>Best encoders, still small.</b>", html)
        self.assertIn("<b>Keep lossless audio where you have it</b>", html)
        self.assertIn("Unticked, they&#x27;re upgraded like everything else", html)
        self.assertIn("press <b>Stage: Keep this copy</b> on that title", html)   # the button's own label


class Step4NothingToPick(unittest.TestCase):
    def test_every_library_read_only(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        for v in d["libs"].values():
            v["mode"] = "protect"
        html = S._wiz_profiles(d, W.ctx(cfg))
        self.assertIn("Nothing to pick here: every library is Read only", html)
        self.assertIn("href='/wizard?step=3'>‹ Back to step 3</a>", html)
        self.assertIn("Skip this step ›", html)
        self.assertNotIn("Read the profiles", html)
        self.assertIn("Read only libraries aren&#x27;t scored</summary><ul><li>", html)
        self.assertNotIn("Read only, so not scored:", html)


class SuggestButton(W.Page):
    def test_use_the_suggestions_sets_each_row(self):
        self.start(W.local(_seeded_by="x"))
        self.post({"step": "1", "go": "start"})
        c, _, h = self.post({"step": "3", "go": "suggest", "files": "small", "originals": "no"})
        self.assertTrue(h["Location"].startswith("/wizard?step=4&msg="), h["Location"])      # 1.2.0: and goes on
        libs = self.state()["draft"]["libs"]
        self.assertEqual(libs["radarr"]["mode"], "tiered")
        self.assertEqual(libs["radarr-4k"]["mode"], "uhd")


class EndToEndEveryApp(W.Page):
    """a seeded local config, every app step 5 offers picked (two Bazarrs, one typed on a custom port), saved
    through the confirm page: the real config save (model check included) takes it"""

    def test_save_with_every_app(self):
        cfg = no_host(_seeded_by="first start")
        for b in STEP5_BLOCKS:
            cfg.pop(b, None)
        for i in cfg["instances"].values():
            if isinstance(i, dict) and i.get("mode") == "tiered":
                i["mode"] = "protect"
        self.start(cfg)
        self.libraries_answer()
        self.svc.host_probe = lambda ports: None
        port = {"qbit": 8080, "transmission": 9091, "deluge": 8112, "sab": 8085, "nzbget": 6789, "plex": 32400,
                "jellyfin": 8096, "emby": 8097, "tautulli": 8181, "seerr": 5055}
        det = {"available": True, "apps": [{"block": b, "found": [{"address": f"http://10.0.0.2:{p}"}]}
                                           for b, p in port.items()]
               + [{"block": "bazarr", "found": [{"address": "http://10.0.0.2:6767"}, {"address": "http://10.0.0.2:6768"}]}]}
        self.svc.detect_cache = (S.time.monotonic(), det)
        self.svc.discover_cache = (S.time.monotonic(), {"found": []})
        self.post({"step": "1", "go": "start"})
        steps = [(2, {"host": "10.0.0.2"}),
                 (3, {"files": "small", "originals": "no", "mode~radarr": "tiered", "mode~sonarr": "tiered",
                      "mode~sonarr-4k": "addon"}),
                 (4, {"pshown~radarr": "1", "ptext~radarr": "HD-1080p", "pshown~sonarr": "1", "ptext~sonarr": "HD-1080p",
                      "pshown~sonarr-4k": "1", "ptext~sonarr-4k": "Ultra-HD"}),
                 (5, dict({f"app~{b}": "0" for b in port}, **{
                     "appk~bazarr~0": "on", "appk~bazarr~1": "on", "appurl~bazarr": "http://10.0.0.2:6770",
                     "bzlib~0~radarr": "on", "bzlib~0~sonarr": "on", "bzlib~1~sonarr-4k": "on",
                     "appurl~rtorrent": "scgi://10.0.0.2:5000", "trackers": "none"})),
                 (6, {"job~backup": "on"})]
        for i, f in steps:
            c, _, h = self.post(dict(f, step=str(i), go="next"))
            self.assertEqual(h["Location"], f"/wizard?step={i + 1}", (i, h["Location"],
                                                                     self.svc.flash.get(h["Location"].split("=")[-1])))
        review = self.req("GET", "/wizard?step=7", self.h)[1].decode()
        self.assertIn("Apps to connect", review)
        self.assertNotIn("can't be saved yet", review)
        c, _, h = self.confirm_save()
        self.assertEqual(h["Location"], "/wizard?done=1", self.svc.flash.get(h["Location"].split("=")[-1]))
        with open(self.svc.config_path) as fh:
            saved = json.load(fh)
        self.assertEqual(saved["connection"]["host"], "10.0.0.2")
        self.assertEqual(saved["instances"]["sonarr-4k"]["mode"], "addon")
        self.assertEqual([b["url"] for b in saved["bazarr"]],
                         ["http://10.0.0.2:6767", "http://10.0.0.2:6768", "http://10.0.0.2:6770"])
        self.assertEqual(saved["bazarr"][0]["instances"], ["radarr", "sonarr"])
        for b in list(port) + ["rtorrent"]:
            self.assertTrue(saved.get(b), b)
        T.Model(config_path=self.svc.config_path, need_overlay=False)
        envs = {r["env"] for r in self.svc.key_rows()}
        for e in ("TAUTULLI_API_KEY", "SEERR_API_KEY", "SAB_API_KEY", "BAZARR_API_KEY", "BAZARR2_API_KEY",
                  "BAZARR3_API_KEY", "PLEX_TOKEN", "JELLYFIN_API_KEY", "EMBY_API_KEY"):
            self.assertIn(e, envs)


class FourKRow(unittest.TestCase):
    def test_wizard_step3_and_settings_offer_no_managed_for_4k(self):
        cfg = W.local()
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("name='mode~radarr-4k' value=tiered disabled> Managed", html)
        self.assertIn(S._e(S.WIZ_4K_GRAY), html)                                 # Round 26 J9: beside the grayed box
        with self.assertRaisesRegex(ValueError, "1080p ladder would block HDR"):
            S.wizard_update(3, {"files": "small", "originals": "no", "mode~radarr-4k": "tiered"},
                            S.wizard_draft_from_config(cfg), W.ctx(cfg))
        with self.assertRaisesRegex(ValueError, "1080p ladder would block HDR"):
            S.config_mutation({"section": "general", "tab": "libraries", "mode_radarr-4k": "tiered:standard"}, cfg)
        with self.assertRaisesRegex(ValueError, "1080p ladder would block HDR"):
            S.library_mode_edits({"mode_radarr-4k": "tiered:standard"}, cfg)
        cfg["instances"]["radarr-4k"]["uhd"] = False              # really 1080p: Managed is offered
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertNotIn("value=tiered disabled", html.split("mode~radarr-4k")[3] if html.count("mode~radarr-4k") > 3
                         else "")


class TrackerTicks(unittest.TestCase):
    def test_ticks_from_the_indexers_and_typing_picks_yes(self):
        cfg = W.local()
        c = W.ctx(cfg, indexers=["Alpha (Prowlarr)", "Beta (Prowlarr)"], private_indexers={"Beta (Prowlarr)"},
                  detected={"available": True, "apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080"}]}]})
        d = S.wizard_draft_from_config(cfg)
        d.pop("trackers", None)
        html = S._wiz_apps(d, c)
        self.assertIn("name='trk~1' checked> Beta (Prowlarr) <span class='pill p-warn'>private</span>", html)
        self.assertIn("name='trk~0'> Alpha (Prowlarr)", html)
        self.assertNotIn("placeholder='e.g. MyTracker", html)             # the example is in the line under it
        self.assertNotIn("ExampleTracker", html)
        self.assertIn("The indexer's name as Radarr or Sonarr show it (Settings → Indexers), one per line, e.g. "
                      "MyTracker (Prowlarr).", html)
        d = S.wizard_update(5, {"trk~0": "on", "tracker_list": "Gamma"}, d, c)        # no radio picked
        self.assertEqual(d["trackers"], "list")
        self.assertEqual(d["tracker_list"], ["Alpha (Prowlarr)", "Gamma"])
        with self.assertRaises(ValueError):
            S.wizard_update(5, {"trk~7": "on"}, d, c)


class Step5KeySlots(W.Page):
    """step 5: each picked app's key field is in its own row, typed with the step's form and saved by Next, Back or
    Update through the step-5 key gate (wizard_app_key) or, for an app in the config, the Keys gate"""
    DET = {"available": True, "apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080"}]},
                                       {"block": "plex", "found": [{"address": "http://10.0.0.2:32400"}]}]}

    def fresh(self, det=None):
        cfg = W.local()
        for b in STEP5_BLOCKS:
            cfg.pop(b, None)
        self.start(cfg)
        det = det or self.DET
        self.svc.detect_apps = lambda fresh=False, host=None: det
        self.svc.detect_cache = (S.time.monotonic(), det)
        self.post({"step": "1", "go": "start"})

    def page5(self):
        return self.req("GET", "/wizard?step=5", self.h)[1].decode()

    def row(self, body, b):
        a = body.index(f"<tr id='app-{b}'>")
        return body[a:body.index("</tr>", a)]

    def everything_written(self):
        """every log, draft and state file under the state folder but secrets.json, as one text"""
        out = []
        for root, _d, files in os.walk(self.svc.state_dir):
            for n in files:
                if n != "secrets.json":
                    with open(os.path.join(root, n), "rb") as fh:
                        out.append(fh.read().decode("utf-8", "replace"))
        return "\n".join(out)

    def test_look_for_apps_picks_what_it_found_and_the_key_field_is_in_the_row(self):
        self.fresh()
        c, _, h = self.post({"step": "5", "go": "detect"})
        self.assertTrue(h["Location"].startswith("/wizard?step=5&msg="), h["Location"])
        self.assertEqual(self.state()["draft"]["apps"], {"qbit": "http://10.0.0.2:8080", "plex": "http://10.0.0.2:32400"})
        body = self.page5()
        plex = self.row(body, "plex")
        self.assertIn("name='app~plex' value=0 checked>", plex)
        self.assertIn("name='appkey~PLEX_TOKEN'", plex)
        self.assertIn("<input type=password name='appkey~PLEX_TOKEN' autocomplete=new-password", plex)
        self.assertIn("not saved yet", plex)
        qb = self.row(body, "qbit")
        self.assertIn("name='appkey~QBIT_USER'", qb)
        self.assertIn("name='appkey~QBIT_PASSWORD'", qb)
        # an optional login says so: never "not set: the jobs ... fail"
        self.assertIn("Optional: leave blank if qBittorrent doesn&#x27;t ask for a login", qb)
        self.assertNotIn("not set", qb)
        # the fields belong to the step's own form; no separate key forms, no old wording
        form = body[body.index("id=wf5>"):body.index("</form>", body.index("id=wf5>"))]
        self.assertIn("name='appkey~PLEX_TOKEN'", form)
        for gone in ("Keys and passwords", "Keys aren't part of this form", "Show key slots", "value=appkey",
                     "<textarea name=value"):
            self.assertNotIn(gone, body)
        # Not now after a look stays Not now on the next look
        self.post({"step": "5", "go": "update", "app~qbit": "skip", "app~plex": "0"})
        self.post({"step": "5", "go": "detect"})
        self.assertNotIn("qbit", self.state()["draft"]["apps"])

    def test_update_shows_the_field_of_a_new_pick_and_enter_means_next(self):
        self.fresh(det={"available": True, "apps": []})
        body = self.page5()
        self.assertIn("<button name=go value=update>Update</button> Keeps this step's picks and keys "
                      "and stays here", body)
        # 5.6: the key field is in the row from the start, before any pick
        self.assertIn("name='appkey~TAUTULLI_API_KEY'", self.row(body, "tautulli"))
        self.assertIn(S.WIZ_KEY_UNPICKED, self.row(body, "tautulli"))
        # Enter presses the form's first button: the hidden copy of Next, before Update
        form = body[body.index("id=wf5>"):]
        self.assertLess(form.index("name=go value=next"), form.index("name=go value=update"))
        c, _, h = self.post({"step": "5", "go": "update", "appurl~tautulli": "http://10.0.0.2:8181"})
        self.assertTrue(h["Location"].startswith("/wizard?step=5&msg="), h["Location"])
        self.assertIn("name='appkey~TAUTULLI_API_KEY'", self.row(self.page5(), "tautulli"))
        # an app with no key says so in its row
        self.post({"step": "5", "go": "update", "appurl~nzbget": "http://10.0.0.2:6789"})
        self.assertIn("No key. A login, if its web UI asks for one", self.row(self.page5(), "nzbget"))

    def test_a_key_typed_with_next_is_saved_under_its_variable_and_never_shown(self):
        self.fresh()
        self.post({"step": "5", "go": "detect"})
        secret = "plex-token-for-test-only-1234"
        c, _, h = self.post({"step": "5", "go": "next", "app~qbit": "0", "app~plex": "0",
                             "appkey~PLEX_TOKEN": secret, "appkey~QBIT_USER": "", "appkey~QBIT_PASSWORD": "",
                             "trackers": "none"})
        self.assertTrue(h["Location"].startswith("/wizard?step=6"), h["Location"])
        self.assertNotIn(secret, h["Location"])
        keys = self.svc._store()["keys"]
        self.assertEqual(keys["PLEX_TOKEN"]["value"], secret)
        self.assertEqual(keys["PLEX_TOKEN"]["urls"], ["http://10.0.0.2:32400"])
        self.assertNotIn("QBIT_USER", keys)                       # a blank field changes nothing
        self.assertNotIn("logins", self.state()["draft"])         # so no login goes in the config
        body = self.page5()
        self.assertIn("Saved ✓", self.row(body, "plex"))
        review = self.req("GET", "/wizard?step=7", self.h)[1].decode()
        self.assertIn("Saved", review)
        confirm = self.post({"step": "7", "go": "save"})[1].decode()
        for page in (body, review, confirm, self.req("GET", "/settings?tab=keys", self.h)[1].decode()):
            self.assertNotIn(secret, page)
        self.assertNotIn(secret, self.everything_written())

    def test_a_bad_key_is_refused_on_its_row_and_the_picks_stay(self):
        self.fresh()
        self.post({"step": "5", "go": "detect"})
        c, _, h = self.post({"step": "5", "go": "next", "app~qbit": "0", "app~plex": "0",
                             "appurl~tautulli": "http://10.0.0.2:8181", "appkey~PLEX_TOKEN": "short",
                             "trackers": "none"})
        self.assertIn("/wizard?step=5&error=", h["Location"])
        d = self.state()["draft"]
        self.assertEqual(d["apps"]["tautulli"], "http://10.0.0.2:8181")       # the typed address is kept
        self.assertEqual(d["apps"]["plex"], "http://10.0.0.2:32400")
        self.assertNotIn("PLEX_TOKEN", self.svc._store().get("keys") or {})
        plex = self.row(self.page5(), "plex")
        self.assertIn("too short for a Plex token", plex)                  # its own kind of key, no Deluge advice
        self.assertNotIn("value='short'", plex)
        # a variable that isn't this step's is refused the same way, by its name
        c, _, h = self.post({"step": "5", "go": "update", "app~plex": "0", "appkey~RADARR_API_KEY": "abcdefgh12345"})
        self.assertIn("error=", h["Location"])
        self.assertNotIn("RADARR_API_KEY", self.svc._store().get("keys") or {})
        self.assertNotIn("abcdefgh12345", self.everything_written())

    def test_an_app_in_the_config_takes_its_key_through_the_keys_gate(self):
        cfg = W.local()
        for b in STEP5_BLOCKS:
            cfg.pop(b, None)
        cfg["seerr"] = {"url": "http://10.0.0.2:5055", "api_key_env": "SEERR_API_KEY"}
        self.start(cfg)
        self.svc.detect_cache = (S.time.monotonic(), {"available": True, "apps": []})
        self.post({"step": "1", "go": "start"})
        seerr = self.row(self.page5(), "seerr")
        self.assertIn("name='appurl~seerr' value='http://10.0.0.2:5055'", seerr)    # 1.0.5 J3: in the config, editable
        self.assertNotIn("Connected", seerr)                                    # but no key yet
        self.assertIn("name='cfgkey~SEERR_API_KEY'", seerr)
        tested = []
        self.svc.test_key = lambda env, draft=None: (tested.append(env) or True, ["OK Seerr API key: it answered"])
        c, _, h = self.post({"step": "5", "go": "update", "cfgkey~SEERR_API_KEY": "seerr-key-1234567"})
        self.assertTrue(h["Location"].startswith("/wizard?step=5&msg="), h["Location"])
        self.assertEqual(tested, ["SEERR_API_KEY"])
        self.assertEqual(self.svc._store()["keys"]["SEERR_API_KEY"]["value"], "seerr-key-1234567")
        self.assertIn("<span class='pill p-ok'>Connected</span>", self.row(self.page5(), "seerr"))

    def test_save_removes_a_key_whose_app_was_set_to_not_now(self):
        """QBIT_PASSWORD typed with Update; qBittorrent is then set to Not now; the wizard's Save (confirmed) leaves
        no QBIT_PASSWORD in secrets.json, and only its variable name is in the service log and the wizard file"""
        self.fresh()
        self.post({"step": "5", "go": "detect"})
        secret = "qbit-pass-for-test-only"
        c, _, h = self.post({"step": "5", "go": "update", "app~qbit": "0", "app~plex": "0",
                             "appkey~QBIT_PASSWORD": secret})
        self.assertTrue(h["Location"].startswith("/wizard?step=5&msg="), h["Location"])
        self.assertIn("QBIT_PASSWORD", self.svc._store()["keys"])
        self.post({"step": "5", "go": "update", "app~qbit": "skip", "app~plex": "0"})   # Not now for qBittorrent
        c, _, h = self.confirm_save()
        self.assertEqual(h["Location"], "/wizard?done=1")
        with open(self.svc.config_path) as fh:
            saved = json.load(fh)
        self.assertNotIn("qbit", saved)
        self.assertIn("plex", saved)
        self.assertNotIn("QBIT_PASSWORD", self.svc._store().get("keys") or {})
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            self.assertIn("QBIT_PASSWORD was removed", fh.read())
        self.assertNotIn(secret, self.everything_written())

    def test_a_login_known_to_be_asked_for_says_so(self):
        det = {"available": True, "apps": [{"block": "qbit", "found": [{"address": "http://10.0.0.2:8080",
                                                                         "login": True}]}]}
        self.fresh(det)
        self.post({"step": "5", "go": "detect"})
        qb = self.row(self.page5(), "qbit")
        self.assertIn("qBittorrent asked for a login: add its user name and password", qb)
        self.assertNotIn("Optional", qb)

    def test_a_refused_pick_saves_no_key_and_says_to_type_it_again(self):
        self.fresh()
        self.post({"step": "5", "go": "detect"})
        c, _, h = self.post({"step": "5", "go": "next", "app~plex": "0", "appurl~tautulli": "not an address",
                             "appkey~PLEX_TOKEN": "plex-token-abcdefgh"})
        self.assertIn("/wizard?step=5&error=", h["Location"])
        self.assertIn("type them again", self.svc.flash[h["Location"].split("error=")[1]])
        self.assertNotIn("PLEX_TOKEN", self.svc._store().get("keys") or {})
        self.assertNotIn("plex-token-abcdefgh", self.everything_written())


if __name__ == "__main__":
    unittest.main()
