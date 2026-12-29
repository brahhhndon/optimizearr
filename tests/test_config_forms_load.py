"""Every page form that writes the config, driven with minimal and typical input: the saved config must pass the
same check a Settings save runs (service_config + arrtool.Model), so no form can lead to "that would make the config
fail to load". A new INTEGRATION_EDITORS block or a new config_mutation section fails here until it has a case.
Offline. Run: python3 -m unittest discover -s tests"""
import collections, inspect, json, os, re, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("OPTIMIZEARR_ROOT") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")
# every section config_mutation takes, with typical input; a new section fails test_every_section_has_a_case
SECTION_CASES = {
    "schedule": None,                  # built from the live defaults below (what the page posts unchanged)
    "notify": {"base_url": "http://192.168.1.10:8484", "digest_at": "08:00", "quiet_hours": "22:00-07:00"},
    "notify_add": {"type": "discord", "url_env": "DISCORD_WEBHOOK"},
    "notify_remove": "skip",           # needs a target: covered after notify_add
    "integration": "skip",             # test_integration_cards
    "integration_many": {"block": "bazarr", "url~0": "http://192.168.1.10:6767", "url~1": "http://192.168.1.10:6768"},
    "integration_remove": {"block": "prowlarr"},
    # several servers of one app: need the app set up first (tests/test_many_servers.py)
    "integration_add": "skip", "integration_server": "skip", "integration_server_remove": "skip",
    "instance_add": {"new_name": "radarr-4k", "new_app": "radarr", "new_url": "http://192.168.1.10:7879"},
    "instance_add_many": "skip",       # local connection only: test_find_libraries
    "instance_remove": {"instance": "sonarr"},
    "general": {"conn_host": "192.168.1.10", "ui_theme": "light"},
    "job_on": {"job": "fleet"},
    "connection": {"conn_method": "local", "conn_host": "192.168.1.10", "conn_appdata": "/host/appdata"},
    "start_jobs": "skip",              # seeded configs only: test_seeds
    "sweep_on": {},
    "ls_delete": "skip", "quarantine_on": "skip", "writer_switch": "skip",   # writer switches: their own tests
    "report_only": {"enabled": "on"},
    "ignored_downloads": {"ignored": "tag: keep\ntracker: tracker.example.org\nclient: qbit\nhash: abc123\n"
                                     "category: seed-only"},
    "library_language": {"mylang~radarr": "German"},
    "ro_exceptions": "skip",           # read-only libraries only: tests/test_d105_config_fields.py
    "storage_folders": {"storage_path_map": "/data = /host/media"},
    "cloudflare": {"cf_action": "on", "cf_solver_url": "http://byparr:8191"},
    "mover_pause": {"mp_cache_map": "/data = /host/cache/data", "mp_lead_minutes": "30", "mp_schedule": "40 3 * * *"},
    "space_pause": {"sps_below": "80", "sps_above": "200", "sps_path": "/host/media/downloads"},
    "category_moves": {"cm_n": "0", "cm_from_0": "radarr", "cm_to_0": "radarr-seeding", "cm_hours_0": "6"},
    "host_guards": {"g_mover": "none", "g_parity": "read"},   # test_host_guards_field has the paths and the confirm
    # Leaving Soon's libraries: a server, library and rule each (test_jellyfin_emby_parity has the media servers)
    "ls_libraries": {"srv~radarr": "plex", "sec~radarr": "Movies", "wm~radarr": "365"},
}


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def base(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            c = json.load(fh, object_pairs_hook=collections.OrderedDict)
        c["state_dir"] = os.path.join(self.d, "state")
        return c

    def loads(self, cfg, what):
        """the checks Service.config_model_check runs"""
        try:
            S.service_config(cfg)
            p = os.path.join(self.d, "c.json")
            with open(p, "w") as fh:
                json.dump(cfg, fh)
            T.Model(config_path=p, overlay_path=os.path.join(self.d, "o.json"), need_overlay=False,
                    moves_path=os.path.join(self.d, "m.json"))
        except (T.Abort, ValueError) as e:
            self.fail(f"{what}: the saved config doesn't load: {e}")

    def save(self, f, cfg, what):
        """a form either refuses in its own words (ValueError, before any confirm page) or saves a config that loads"""
        try:
            mutate, _ = S.config_mutation(f, cfg)
        except ValueError as e:
            self.assertNotIn("_env", str(e), f"{what}: the refusal names a config key, not the form's label: {e}")
            return None
        mutate(cfg)
        self.loads(cfg, what)
        return cfg


class Sections(Base):
    def test_every_section_has_a_case(self):
        src = inspect.getsource(S.config_mutation)
        secs = set(re.findall(r'sec == "([a-z_]+)"', src))
        self.assertEqual(secs - set(SECTION_CASES), set(), "a new config_mutation section: add a case here")

    def test_typical_input_saves_a_config_that_loads(self):
        for sec, f in SECTION_CASES.items():
            if f == "skip":
                continue
            with self.subTest(sec):
                if f is None:
                    f = {}
                    for n, d in S.service_config(self.base())["jobs"].items():
                        if d.get("enabled") is not False:
                            f[f"en_{n}"] = "on"
                        if "every_hours" in d:
                            f[f"kind_{n}"], f[f"every_{n}"] = "every", str(d["every_hours"])
                        elif "at" in d:
                            f[f"kind_{n}"], f[f"at_{n}"] = "at", d["at"]
                self.save(dict(f, section=sec), self.base(), sec)

    def test_notify_targets_each_type(self):
        for t in S.NOTIFY_TYPES:
            with self.subTest(t):
                f = {"section": "notify_add", "type": t}
                if t not in S.TARGET_NO_URL:
                    f["url_env"] = f"{t.upper()}_URL"
                for k in S.TARGET_NEEDS.get(t, ()):
                    f[k] = f"{t.upper()}_{k[:-4].upper()}"
                if t == "telegram":
                    f["chat_id"] = "-1001234567890"
                cfg = self.save(f, self.base(), t)
                self.assertIsNotNone(cfg, t)
                self.save({"section": "notify_remove", "index": "0"}, cfg, f"{t} removed")

    def test_local_connection_needs_a_host_and_a_folder_that_exists(self):
        for f in ({"conn_method": "local", "conn_host": "", "conn_appdata": "/host/appdata"},
                  {"conn_method": "local", "conn_host": "192.168.1.10", "conn_appdata": "/no/such/folder"}):
            with self.subTest(f):
                with self.assertRaises(ValueError):
                    S.config_mutation(dict(f, section="connection"), self.base())


class IntegrationCards(Base):
    def card_post(self, blk, **vals):
        """what the card's form posts: every field, blank unless given (bools: default)"""
        f = {"section": "integration", "block": blk}
        for key, kind, _l, _lim in S.INTEGRATION_EDITORS[blk][1]:
            f[key] = vals.get(key, "default" if kind == "bool" else "")
        return f

    def test_every_block_is_covered(self):
        self.assertEqual(set(S.INTEGRATION_EDITORS), set(S.INTEGRATION_ORDER))

    def test_address_only_saves_a_config_that_loads(self):
        # the Variable field shows a suggested name as its placeholder: left blank, that name is what the block needs
        for blk, (_t, fields) in S.INTEGRATION_EDITORS.items():
            if not any(k == "url" for k, *_ in fields):
                continue
            with self.subTest(blk):
                url = f"http://192.168.1.10:{S.URL_EXAMPLE_PORT.get(blk, 80)}"
                cfg = self.base()
                cfg.pop(blk, None)
                mutate, _ = S.integration_mutation(self.card_post(blk, url=url), cfg)
                mutate(cfg)
                self.loads(cfg, f"{blk} with only its address")

    def test_clearing_the_address_takes_the_block_out_or_loads(self):
        for blk, (_t, fields) in S.INTEGRATION_EDITORS.items():
            if not any(k == "url" for k, *_ in fields):
                continue
            with self.subTest(blk):
                cfg = self.base()
                cfg[blk] = {"url": "http://192.168.1.10:1234"}
                for k, kind, *_x in fields:
                    if kind == "env":
                        cfg[blk][k] = S.env_placeholder(blk, k)
                shown = {k: str(S._edit_get(cfg[blk], k) or "") for k, *_x in fields}
                try:
                    mutate, _ = S.integration_mutation(self.card_post(blk, **dict(shown, url="")), cfg)
                except ValueError as e:      # a refusal in the form's words is fine; a config-file shape is not
                    self.assertNotIn("{", str(e), f"{blk}: the refusal shows the config file's JSON: {e}")
                    continue
                mutate(cfg)
                self.loads(cfg, f"{blk} with its address cleared")

    def test_remove_takes_the_block_out_and_loads(self):
        for blk, (_t, fields) in S.INTEGRATION_EDITORS.items():
            if blk in S.INTEGRATION_RULES:
                continue
            with self.subTest(blk):
                cfg = self.base()
                cfg[blk] = {"url": "http://192.168.1.10:1234"}
                for k, kind, *_x in fields:
                    if kind == "env":
                        cfg[blk][k] = S.env_placeholder(blk, k)
                mutate, _ = S.config_mutation({"section": "integration_remove", "block": blk}, cfg)
                mutate(cfg)
                self.assertNotIn(blk, cfg)
                self.loads(cfg, f"{blk} removed")

    def test_rule_fields_at_both_limits(self):
        for blk in S.INTEGRATION_RULES:
            for key, kind, _l, lim in S.INTEGRATION_EDITORS[blk][1]:
                vals = ([str(lim[0]), str(lim[1])] if kind == "int" else ["on", "off"] if kind == "bool" else
                        ["X"] if kind == "text" else ["Spanish"] if key == "languages" else
                        ["Tracker A"] if kind in ("list", "names") else [])
                for v in vals:
                    with self.subTest(f"{blk}.{key}={v}"):
                        cfg = self.base()
                        try:
                            mutate, _ = S.integration_mutation(dict(
                                {"slow_days": "3"} if (key, v) == ("categories.slow", "on") else {}, **{"block": blk, key: v}), cfg)
                        except ValueError as e:
                            self.assertIsInstance(e, S.NothingToSave)
                            self.assertEqual(str(e), S.NOTHING_TO_SAVE_WORDS)
                            continue
                        mutate(cfg)
                        self.loads(cfg, f"{blk}.{key}={v}")

    def test_paste_the_secret_here_has_a_field_after_an_address_only_save(self):
        for blk, (_t, fields) in S.INTEGRATION_EDITORS.items():
            if blk in S.INTEGRATION_RULES or not any(kind == "env" for _k, kind, *_x in fields):
                continue
            with self.subTest(blk):
                cur = {"url": "http://192.168.1.10:1234"}
                cfg = dict(self.base(), **{blk: cur})
                # right after an address-only save there is no key slot yet: the card says Save…'s confirm page
                # asks for the secret (1.0.6 R3: no name to pick first)
                before = S._integration_card(blk, cur, None, None, keys=[])
                self.assertNotIn("class='inline keyform'", before, f"{blk}: a key field before any variable is named")
                # S12 (1.0.6 fix pass 2): that Save…'s next page asks for it is said once, in the tab's intro
                self.assertNotIn("Press Save…: the next page asks for its", before, f"{blk}: the card repeats the intro")
                # once the variable is named the field is there, and the card says to use it
                named = dict(cur, **{k: S.env_placeholder(blk, k) for k, kind, *_x in fields if kind == "env"})
                cfg = dict(self.base(), **{blk: named})
                keys = [dict(r, labels=[r["label"]], state="missing") for r in T.secret_slots(cfg)
                        if r.get("kind") == blk]
                self.assertTrue(keys, f"{blk}: no key slot once its variable is named")
                after = S._integration_card(blk, named, None, None, keys=keys)
                self.assertIn("class='inline keyform'", after, f"{blk}: says a key field appears, none does")
                # a media server card names its secret (1.0.5: under How does it log in?)
                self.assertIn("Paste the secret itself in the field below." if blk not in S.MS_SECTION_CARDS else
                              "below, then press Save and test.", after)


class TypedAddresses(Base):
    """1.2.4: a key inside an address was saved in plain text and shown again; an impossible address was saved too"""
    BAD = {"http://10.0.0.5:5055/?apikey=0123456789abcdef": "leave out the part from the ? or # on",
           "http://10.0.0.5:5055/#/requests": "leave out the part from the ? or # on",
           "http://10.0.0.5 :5055": "there is a space", "http://10.0.0.5\u200b:5055": "doesn't show in it", "http://10.0.0.5:abc": "number from 1 to 65535",
           "http://10.0.0.5:99999": "number from 1 to 65535", "http://10.0.0.5:0": "number from 1 to 65535",
           "http://[::1": "the host or the port isn't valid"}
    GOOD = ("http://10.0.0.5:5055", "https://seerr.example", "http://10.0.0.5/seerr", "http://[fd00::5]:5055")

    def forms(self):
        """every form that takes an address -> what saves it"""
        cfg = self.base()
        lib = next(iter(cfg["instances"]))
        return {
            "a card": lambda u: S._edit_value("url", u, "Seerr: Address", None),
            "rTorrent's card": lambda u: S._edit_value("rpc_url", u, "rTorrent: Address", None),
            "several Bazarrs": lambda u: S.integration_many_mutation({"block": "bazarr", "url~0": u}, {k: v for k, v in cfg.items() if k != "bazarr"}),
            "a new library": lambda u: S.instance_add_mutation({"new_name": "radarr_x", "new_app": "radarr", "new_url": u,
                                                               "new_key_env": "RADARR_X_API_KEY"}, cfg),
            "the status page's address": lambda u: S.config_mutation({"section": "notify", "base_url": u}, cfg),
            "a library's address": lambda u: S.config_mutation({"section": "general", f"url_{lib}": u}, cfg),
            "the wizard's app": lambda u: S.wiz_app_url_check("seerr", u),
            "the wizard's library": lambda u: S.wizard_update(2, {f"url~{lib}": u}, {}, W.ctx(cfg))}

    def test_each_form_says_what_is_wrong_and_never_repeats_it(self):
        for name, save in self.forms().items():
            for u, say in self.BAD.items():
                with self.subTest(form=name, u=u):
                    with self.assertRaises(ValueError) as e:
                        save(u)
                    self.assertIn(say, str(e.exception))
                    self.assertNotIn("0123456789abcdef", str(e.exception))
            for u in self.GOOD:
                with self.subTest(form=name, u=u):
                    save(u)

    def test_an_old_address_nobody_touched_never_blocks_the_rest_of_the_form(self):
        """review of 1.2.4: Settings → Libraries sends every library's address each time"""
        for old in ("http://10.0.0.5:7878/?apikey=0123456789abcdef", "http://10.0.0.5:7878/#/x", "http://10.0.0.5:7878/a b",
                    "http://10.0.0.5:abc"):
            new = old.replace("10.0.0.5", "10.0.0.6")
            cfg = self.base()
            lib, other = list(cfg["instances"])[:2]
            cfg["instances"][lib]["url"] = old
            cfg["notify"] = {"base_url": old}
            for b in ("seerr", "prowlarr", "sab", "qbit", "plex"):
                cfg[b] = dict(cfg[b] if isinstance(cfg.get(b), dict) else {}, url=old)
            good = "http://10.0.0.7:8989"
            with self.subTest(old=old, form="libraries"):
                c = json.loads(json.dumps(cfg))
                S.config_mutation({"section": "general", f"url_{lib}": old, f"url_{other}": good}, cfg)[0](c)
                self.assertEqual((c["instances"][lib]["url"], c["instances"][other]["url"]), (old, good))
                with self.assertRaises(ValueError) as e:
                    S.config_mutation({"section": "general", f"url_{lib}": new}, cfg)
                self.assertTrue(str(e.exception).startswith(f"{lib}'s address: "), e.exception)
            with self.subTest(old=old, form="status page"):
                c = json.loads(json.dumps(cfg))
                S.config_mutation({"section": "notify", "base_url": old, "digest_at": "09:00"}, cfg)[0](c)
                self.assertEqual((c["notify"]["base_url"], c["notify"]["digest_at"]), (old, "09:00"))
                self.assertRaises(ValueError, S.config_mutation, {"section": "notify", "base_url": new}, cfg)
            for b in ("seerr", "prowlarr", "sab", "qbit", "plex"):
                with self.subTest(old=old, form=b):
                    f = {"section": "integration", "block": b, "url": old, "timeout": "77"}
                    if "timeout" not in [x[0] for x in S.INTEGRATION_EDITORS[b][1]]:
                        f.pop("timeout")
                        self.assertRaises(S.NothingToSave, S.config_mutation, f, dict(cfg, **{b: dict(
                            cfg[b], **{k: "MADE_UP_KEY" for k in ("api_key_env", "token_env") if k in cfg[b] or
                                       k in [x[0] for x in S.INTEGRATION_EDITORS[b][1]]})}))
                    else:
                        c = json.loads(json.dumps(cfg))
                        S.config_mutation(f, cfg)[0](c)
                        self.assertEqual((c[b]["url"], c[b]["timeout"]), (old, 77))
                    with self.assertRaises(ValueError) as e:
                        S.config_mutation(dict(f, url=new), cfg)
                    self.assertIn("ddress: ", str(e.exception))


class Seeds(Base):
    def appdata(self, names):
        a = os.path.join(self.d, "appdata")
        for n, inst in names:
            os.makedirs(os.path.join(a, n), exist_ok=True)
            with open(os.path.join(a, n, "config.xml"), "w") as fh:
                fh.write(f"<Config><InstanceName>{inst}</InstanceName><ApiKey>k</ApiKey><Port>1</Port></Config>")
        return a

    def seed(self, appdata):
        p = os.path.join(self.d, "cfg", "instances.json")
        S.seed_config(p, appdata=appdata)
        with open(p) as fh:
            return json.load(fh)

    def test_generic_seed_loads(self):
        self.loads(self.seed("/no/such/appdata"), "generic first start")

    def test_appdata_seed_loads_whatever_the_folder_names(self):
        for names in ([("radarr", "Radarr"), ("sonarr", "Sonarr")],
                      [("binhex-radarr", "Radarr"), ("Sonarr 4K", "Sonarr"), ("radarr (copy)", "Radarr")]):
            with self.subTest(names):
                shutil.rmtree(os.path.join(self.d, "cfg"), True)
                shutil.rmtree(os.path.join(self.d, "appdata"), True)
                self.loads(self.seed(self.appdata(names)), f"appdata first start {names}")
