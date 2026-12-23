"""Config forms that check before the confirm page and keep what was typed, Remove… for an integration, and errors
that name their real cause: a Read-only library that doesn't answer (down, a refused key, the wrong app on its port)
is said by connect, doctor, verify, drift, plan, fleet and the title buttons; a failed config check carries its
reason; a missing server address points at General → Connection. Offline.
Run: python3 -m unittest discover -s tests"""
import io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_settings_config as SC  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")
HTTP401 = "GET /system/status: HTTP 401 Unauthorized"
HTTP404 = "GET /system/status: HTTP 404 <html><head><title>qBittorrent</title></head></html>"


def example():
    with open(EXAMPLE) as fh:
        return json.load(fh)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def model(self, cfg):
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        return T.Model(config_path=p, overlay_path=os.path.join(self.tmp, "no-overlay.json"), need_overlay=False)

    def read_only(self):
        cfg = example()
        for i in cfg["instances"].values():
            i["mode"] = "protect"          # a fresh install: every library Read only
        return self.model(cfg)


def fake_client(answers):
    """Client(base, ...) whose GET /system/status answers per base: an exception text or a dict"""
    def make(base, *a, **k):
        cli = mock.Mock()
        ans = answers[base]
        if isinstance(ans, str):
            cli.get.side_effect = RuntimeError(ans)
        else:
            cli.get.return_value = ans
        return cli
    return make


DISC = {"radarr": ("http://h:7878/api/v3", "k"), "sonarr": ("http://h:8989/api/v3", "k")}


class ReadOnlyLibrariesAreSaid(Tmp):
    def connect(self, m, answers, **kw):
        with mock.patch.object(T, "discover", lambda model: {n: v for n, v in DISC.items()
                                                             if not model.discover_only or n in model.discover_only}), \
                mock.patch.object(T, "Client", side_effect=fake_client(answers)), redirect_stdout(io.StringIO()):
            return T.connect(m, **kw)

    def test_connect_records_read_only_libraries_that_did_not_answer(self):
        m = self.read_only()
        got = self.connect(m, {"http://h:7878/api/v3": HTTP401, "http://h:8989/api/v3": HTTP404})
        self.assertEqual(got, {})
        self.assertEqual(m.unreachable, [])                     # nothing Managed is down...
        self.assertEqual(sorted(m.unreachable_ro), ["radarr", "sonarr"])   # ...but neither library was read
        self.assertIn("refused the key", T.connect_error_words(m.connect_errors["radarr"]))
        self.assertIn("something else answers on that port (its page title: qBittorrent)",
                      T.connect_error_words(m.connect_errors["sonarr"]))
        self.assertIn("radarr: configured but not read at", T.unreachable_hint(m, "radarr"))
        self.assertNotIn("is running", T.unreachable_hint(m, "radarr"))

    def test_a_non_arr_answer_is_an_error_not_a_silent_skip(self):
        m = self.read_only()
        self.connect(m, {"http://h:7878/api/v3": {"appName": "Prowlarr", "version": "1.0"},
                         "http://h:8989/api/v3": {"appName": "Sonarr", "version": "4.0.15"}})
        self.assertIn("answers as Prowlarr, not Radarr/Sonarr", m.connect_errors["radarr"])
        self.assertEqual(m.unreachable_ro, ["radarr"])

    def test_a_title_button_names_the_real_cause(self):
        m = self.read_only()
        with self.assertRaises(T.Abort) as cm:
            self.connect(m, {"http://h:7878/api/v3": HTTP401}, only=["radarr"])
        self.assertIn("refused the key", str(cm.exception))
        words = S.act_error_words({"do": "search", "instance": "radarr", "title": "CleanTree"}, cm.exception)
        # code review 2 (new 3): the library's own app, and where to copy the key from in it
        self.assertIn("radarr: Radarr refused the key (HTTP 401): copy it again from Radarr (", words)
        self.assertNotIn("Radarr/Sonarr", words)
        self.assertNotIn("couldn't reach", words)
        down = S.act_error_words({"do": "search", "instance": "radarr", "title": "CleanTree"},
                                 T.Abort("not found / not reachable: radarr (connection refused)"))
        self.assertIn("couldn't reach radarr", down)
        two = S.act_error_words({"do": "search", "instance": "radarr", "title": "CleanTree"}, T.Abort(
            "not found / not reachable: radarr (Radarr/Sonarr refused the key (HTTP 401): save it again on Settings → Keys); "
            "sonarr (connection refused)"))
        self.assertEqual(two, "Search now of CleanTree: radarr: Radarr/Sonarr refused the key (HTTP 401): save it again on "
                              "Settings → Keys. Couldn't reach sonarr (connection refused). Check Apps.")

    def run_cmd(self, fn, m, answers, **kw):
        args = SimpleNamespace(**dict({"only": None, "exclude": None, "app": None}, **kw))
        out = io.StringIO()
        with mock.patch.object(T, "discover", lambda model: dict(DISC)), \
                mock.patch.object(T, "Client", side_effect=fake_client(answers)), redirect_stdout(out):
            try:
                rc = fn(m, args)
            except T.Abort as e:
                return 2, out.getvalue() + str(e)
        return rc, out.getvalue()

    def test_verify_drift_and_plan_say_nothing_was_read(self):
        bad = {"http://h:7878/api/v3": HTTP401, "http://h:8989/api/v3": "connection refused"}
        rc, out = self.run_cmd(T.cmd_verify, self.read_only(), bad)
        self.assertEqual(rc, 1)
        self.assertIn("VERIFY FAILED - the sweep is locked. Why: no library answered", out)
        self.assertIn("radarr (Read only) was not read: Radarr refused the key", out)
        rc, out = self.run_cmd(T.cmd_drift, self.read_only(), bad)
        self.assertNotEqual(rc, 0)
        self.assertIn("no library could be read", out)
        self.assertNotIn("no drift", out)
        # only Read only libraries: drift checked none, so the service holds "not an upgrade" in every library
        self.assertIsNone(S.drift_libraries(rc, out.splitlines()), out)
        rc, out = self.run_cmd(T.cmd_drift, self.model(example()), {"http://h:7878/api/v3": "connection refused",
                                               "http://h:8989/api/v3": "connection refused"})
        self.assertEqual(rc, 1, out)
        self.assertIn("radarr: configured but not reachable", out)      # Managed libraries: drift's fixed words
        # each one held by its own result (owner, 2026-12-19: per library)
        self.assertEqual(S.drift_libraries(rc, out.splitlines()), {"radarr": "down", "sonarr": "down"}, out)
        rc, out = self.run_cmd(T.cmd_drift, self.model(example()), {"http://h:7878/api/v3": HTTP401,
                                               "http://h:8989/api/v3": "connection refused"})
        self.assertEqual(rc, 1, out)
        self.assertIn("radarr: configured, but its key was refused (not reachable)", out)   # a refused key, said apart
        self.assertEqual(S.drift_libraries(rc, out.splitlines()), {"radarr": "key", "sonarr": "down"}, out)
        rc, out = self.run_cmd(T.cmd_plan, self.read_only(), bad)
        self.assertEqual(rc, 2)
        self.assertIn("plan: no library could be read", out)
        self.assertIn("refused the key", out)

    def test_verify_with_every_library_read_only_has_nothing_to_check(self):
        ok = {"http://h:7878/api/v3": {"appName": "Radarr", "version": "5.2.0"},
              "http://h:8989/api/v3": {"appName": "Sonarr", "version": "4.0.15"}}
        rc, out = self.run_cmd(T.cmd_verify, self.read_only(), ok)
        self.assertEqual(rc, 1)                              # never a pass: the sweep stays locked
        self.assertIn("VERIFY NOT NEEDED - the sweep stays locked: no library is Managed", out)
        self.assertNotIn("VERIFY FAILED", out)
        self.assertFalse(os.path.exists(os.path.join(self.read_only().state_dir, "verified.json")))
        # one that couldn't be read at all is still a failure
        rc, out = self.run_cmd(T.cmd_verify, self.read_only(), {})
        self.assertEqual(rc, 1)
        self.assertIn("Why: no library answered", out)

    def test_wrong_app_in_a_key_test(self):
        slot = {"kind": "arr", "label": "radarr API key", "url": "http://h:7878", "app": "radarr"}
        sonarr = mock.Mock()
        sonarr.get.return_value = {"appName": "Sonarr", "version": "4.0.15"}
        with mock.patch.object(T, "Client", return_value=sonarr):
            with self.assertRaisesRegex(RuntimeError, "is Sonarr 4.0.15, not Radarr. Fix this library's address"):
                T._test_arr_key(slot, "k" * 32)
        qb = mock.Mock()
        qb.get.side_effect = RuntimeError(HTTP404)
        with mock.patch.object(T, "Client", return_value=qb):
            with self.assertRaises(RuntimeError) as cm:
                T._test_arr_key(slot, "k" * 32)
        said = T.conn_words("Radarr", str(cm.exception), slot["url"], "radarr")     # what test-key prints
        self.assertIn("Something else answers at http://h:7878: its page is titled \"qBittorrent\"", said)
        self.assertNotIn("Nothing answered", said)
        self.assertEqual(next(s for s in T.secret_slots({"instances": {"radarr": {
            "app": "radarr", "url": "http://h:7878", "api_key_env": "RADARR_API_KEY"}}}) if s["kind"] == "arr")["app"],
                         "radarr")

    def test_words_sweep_leftovers(self):
        """code review 2 (new 3): a slot with no app yet names Radarr or Sonarr, never "an app"; a refused key names
        the library's app when it is known; the path_map possessive; the help texts say what they mean"""
        slot = {"kind": "arr", "label": "radarr API key", "url": "http://h:7878", "app": ""}
        blank = mock.Mock()
        blank.get.return_value = {"version": "5.0"}
        with mock.patch.object(T, "Client", return_value=blank):
            with self.assertRaises(RuntimeError) as cm:
                T._test_arr_key(slot, "k" * 32)
        self.assertIn("but not as Radarr or Sonarr", str(cm.exception))
        self.assertIn("Use Radarr or Sonarr's own address", str(cm.exception))
        self.assertNotIn("an app", str(cm.exception))
        e = "HTTP 401 Unauthorized"
        self.assertTrue(T.connect_error_words(e).startswith("Radarr/Sonarr refused the key (HTTP 401)"))
        self.assertTrue(T.connect_error_words(e, "Sonarr").startswith(
            "Sonarr refused the key (HTTP 401): copy it again from Sonarr ("))
        m = SimpleNamespace(c={"instances": {"tv": {"app": "sonarr"}, "odd": {"app": "lidarr"}}})
        self.assertEqual(T.lib_app_name(m, "tv"), "Sonarr")
        self.assertIsNone(T.lib_app_name(m, "odd"))
        self.assertIsNone(T.lib_app_name(m, "gone"))
        src = "".join(_testenv.source_text(os.path.join(T.PARTS_DIR, f + ".py")) for f in ("model", "storage", "cli"))
        self.assertNotIn("Radarr and Sonarr\\' paths", src)
        self.assertIn("Radarr\\'s and Sonarr\\'s paths", src)
        for old in ("read every app, Lidarr", "(no app write)", "an app has no recycle bin"):
            self.assertNotIn(old, src)

    def test_model_messages_mark_optional_keys(self):
        for blk in ("bazarr", "jellyfin", "emby"):
            m = None
            try:
                m = self.model(dict(example(), **{blk: {"oops": 1}}))
            except T.Abort as e:
                self.assertIn("optional", str(e), blk)
            self.assertIsNone(m, blk)


class VerifyReason(unittest.TestCase):
    def test_reason_from_the_fail_lines_or_the_summary(self):
        lines = ["  FAIL  no library is Managed yet, so there is nothing to check: make one Managed on Settings → "
                 "Libraries (plan and Apply), then check again", "VERIFY FAILED - the sweep is locked. Why: x"]
        self.assertIn("no library is Managed yet", S.verify_reason(lines, lines[-1]))
        self.assertEqual(S.verify_reason(["  FAIL  radarr: configured but not reachable"], "VERIFY FAILED - x"),
                         "radarr: not reachable")
        self.assertEqual(S.verify_reason([], "VERIFY FAILED - the sweep is locked. Why: no library answered, so "
                                             "nothing was checked"), "no library answered, so nothing was checked")
        self.assertIn("didn't score", S.verify_reason([], "VERIFY FAILED - the sweep is locked. Why: radarr: "
                                                          "Some.Title.2020"))
        # nothing to go on: never "a test release didn't score as expected"
        self.assertNotIn("score", S.verify_reason([], "VERIFY FAILED - the sweep is locked."))

    def test_no_edited_in_the_arr_line_without_a_scoring_failure(self):
        body, _ = S.problem_html("verify failed", "Config check failed: no library is Managed yet, so there is "
                                                  "nothing to check. The upgrade search waits until it passes.")
        self.assertNotIn("edited in Radarr/Sonarr", body)
        body, _ = S.problem_html("verify failed", "Config check failed: radarr: 1 test release didn't score as "
                                                  "expected. The upgrade search waits until it passes.")
        self.assertIn("edited in Radarr/Sonarr", body)


class IntegrationCards(unittest.TestCase):
    def test_one_default_name_for_cards_and_wizard(self):
        for blk, env in S.DEFAULT_KEY_ENV.items():
            self.assertEqual(S.env_placeholder(blk, "api_key_env"), env)

    def test_blank_address_on_a_configured_card_points_at_remove(self):
        cfg = {"qbit": {"url": "http://q:8080"}}
        with self.assertRaisesRegex(ValueError, "Remove qBittorrent…") as cm:
            S.integration_mutation({"block": "qbit", "url": "", "api_key_env": "QBIT_API_KEY"}, cfg)
        self.assertNotIn("{", str(cm.exception))

    def test_remove_takes_the_block_out(self):
        cfg = {"plex": {"url": "http://p:32400"}, "queue_clean": {"strikes": 3}}
        mutate, what = S.config_mutation({"section": "integration_remove", "block": "plex"}, cfg)
        c = json.loads(json.dumps(cfg))
        mutate(c)
        self.assertNotIn("plex", c)
        self.assertIn("removed", what)
        for bad in ({"block": "queue_clean"}, {"block": "seerr"}, {"block": "nope"}):
            with self.assertRaises(ValueError):
                S.config_mutation(dict(bad, section="integration_remove"), cfg)
        self.assertEqual(S.SETTINGS_SECTION_TAB["integration_remove"], "integrations")
        card = S._integration_card("plex", cfg["plex"], None, None)
        self.assertIn("value='integration_remove'", card)
        self.assertIn("Remove Plex…", card)
        self.assertNotIn("integration_remove", S._integration_card("plex", None, None, None))

    def test_a_block_without_an_address_is_not_configured(self):
        card = S._integration_card("qbit", {"api_key_env": "QBIT_API_KEY"}, None, None)
        self.assertNotIn("Configured", card)
        self.assertIn("No address", card)

    def test_typed_values_keep_no_secret(self):
        f = {"url": "http://10.0.0.5:5055", "api_key_env": "my secret pass", "days": "30", "timeout": "x"}
        self.assertEqual(S.typed_card_values("seerr", f), {"url": "http://10.0.0.5:5055", "days": "30"})
        self.assertEqual(S.typed_card_values("seerr", {"url": "http://u:p@h:1"}), {})
        self.assertEqual(S.typed_card_values("seerr", {"url": "http://h:1/?apikey=x"}), {})
        card = S._integration_card("seerr", None, None, None, typed={"url": "http://10.0.0.5:5055"})
        self.assertIn("value='http://10.0.0.5:5055'", card)

    def test_detect_bar_without_a_server_address(self):
        v = {"method": "local", "detected": {"available": False, "apps": [], "at": None}}
        bar = S.render_detect_bar(v)
        self.assertIn("server address isn't set", bar)
        self.assertIn("/settings?tab=general#connection", bar)
        self.assertNotIn("Nothing new found", bar)
        bar = S.render_detect_bar(dict(v, detect_host="192.168.1.10"))
        self.assertIn("Looked at 192.168.1.10", bar)

    def test_more_folders_than_addresses_is_said(self):
        hit = {"block": "bazarr", "folders": ["bazarr", "bazarr-4k"],
               "found": [{"address": "http://h:6767", "version": "1.4", "via": None}]}
        card = S._integration_card("bazarr", None, hit, None)
        self.assertIn("2 folders named like it", card)
        self.assertIn("1 answered", card)

    def test_detect_apps_runs_the_folder_half_without_a_host(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(d, "appdata", "qbittorrent"))
        m = SimpleNamespace(c={"connection": {"method": "local", "appdata": os.path.join(d, "appdata"), "host": ""}})
        out = io.StringIO()
        with redirect_stdout(out):
            T.cmd_detect_apps(m, SimpleNamespace())
        res = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertFalse(res["available"])
        self.assertIn("qbit", [a["block"] for a in res["apps"]])


class CausesAndLinks(unittest.TestCase):
    def test_connection_errors_link_to_general_connection(self):
        h = S.error_fix_html("local connection: connection.host (the server's address) is not set")
        self.assertIn("/settings?tab=general#connection", h)
        self.assertIn("Open Connection", S._same_cause_btn("local connection: connection.host is not set"))

    def test_an_empty_page_says_its_job_failed(self):
        info = {"enabled": True, "rc": 2, "summary": "local connection: connection.host is not set", "next": None,
                "now": None, "run_now": False}
        with mock.patch.object(S, "JOB_INFO_FN", lambda job: info):
            h = S.empty_state("No queue check yet", "…", job="queue-clean")
        self.assertIn("The last run failed", h)
        self.assertIn("#connection", h)

    def test_guard_not_set_up_is_not_a_full_disk(self):
        self.assertTrue(S.guard_not_set_up({"guard": "cache", "state": "wait",
                                            "detail": "cannot read cache pool None: connection.cache_pool is not set"}))
        self.assertFalse(S.guard_not_set_up({"guard": "cache", "state": "wait", "detail": "cache 91% used"}))

    def test_start_jobs_warns_about_an_empty_host(self):
        cfg = {"connection": {"method": "local", "host": ""}, "instances": {"radarr": {"app": "radarr"}}}
        self.assertTrue(any("server address isn't set" in x for x in S.start_jobs_warnings(cfg, {})))
        self.assertTrue(any("no library answered" in x for x in S.start_jobs_warnings(
            dict(cfg, connection={"method": "local", "host": "h"}), {"unreachable": ["radarr"]})))
        self.assertEqual(S.start_jobs_warnings(dict(cfg, connection={"method": "static"}), {}), [])
        self.assertIn("run but don't alert", S.START_JOBS_BANNER)

    def test_check_again_only_where_it_does_something(self):
        with mock.patch.object(S, "TOOLBAR_STATE_FN", lambda: {"jobs_off": ["profile-templates"], "configured": []}):
            self.assertNotIn("/jobs/run", S.toolbar_actions("Templates"))
            self.assertNotIn("/jobs/run", S.toolbar_actions("Plex"))
            self.assertIn("/jobs/run", S.toolbar_actions("Apps"))
        with mock.patch.object(S, "TOOLBAR_STATE_FN", lambda: {"jobs_off": [], "configured": ["plex"]}):
            self.assertIn("/jobs/run", S.toolbar_actions("Plex"))

    def test_keys_row_words(self):
        self.assertIn("fail until it is saved", S.KEY_STATE["unset"][1])

    def test_naming_preview_of_no_library_is_not_done(self):
        st = {"plan": {"made": "2026-12-11T10:00:00", "naming": {}, "order": [], "libraries": [],
                       "unread": {"radarr": "Radarr/Sonarr refused the key (HTTP 401): save it again on Settings → Keys"}},
              "auth_on": True, "order": []}
        h = S.render_naming(st)
        self.assertNotIn("Every library already has the naming format", h)
        self.assertIn("No library was looked at", h)
        self.assertIn("radarr was not read", h)

    def test_naming_pilot_waits_for_the_format(self):
        diff = {"movieFormat": ["{Movie Title}", "{Movie CleanTitle} {Quality Full}"]}
        order = [{"title": "Heat", "instance": "radarr"}]
        base = {"plan": {"made": "2026-12-11T10:00:00", "order": order, "libraries": ["radarr"]},
                "auth_on": True, "order": order, "pending_format": {"radarr": diff}}
        h = S.render_naming(base)
        self.assertNotIn("name=do value='pilot'", h)
        self.assertIn("After step 2: the pilot uses the new format.", h)
        done = dict(base, run={"kind": "rename-format", "rc": 0, "at": "2026-12-11T10:05:00"})
        self.assertIn("name=do value='pilot'", S.render_naming(done))
        self.assertIn("name=do value='pilot'", S.render_naming(dict(base, pending_format={})))

    def test_no_first_run_page_names_a_job_by_its_id(self):
        info = {"enabled": True, "rc": None, "next": None, "now": None, "run_now": False}
        for job in S.JOB_BLURB:
            with mock.patch.object(S, "JOB_INFO_FN", lambda j: info):
                h = S.empty_state("Nothing yet", "x", job)
            if S.job_label(job)[0] != job:
                self.assertNotIn(f"the {job} job", h)
                self.assertIn(S._e(S.job_label(job)[0]), h)

    def test_the_pages_use_the_glossary_words(self):
        h = S.render_backups([], None, "", "", "", "", None, None, ())
        self.assertNotIn("pre-apply", h)
        self.assertNotIn("Snapshots", h)
        self.assertNotIn("Backups</a>", S.render_backups([], None, "", "", "", "", None, None, ()))


class Seeds(Tmp):
    def test_a_seed_that_would_not_load_is_never_written(self):
        a = os.path.join(self.tmp, "appdata")
        os.makedirs(os.path.join(a, "radarr"))
        with open(os.path.join(a, "radarr", "config.xml"), "w") as fh:
            fh.write("<Config><InstanceName>Radarr</InstanceName><ApiKey>k</ApiKey><Port>7878</Port></Config>")
        p = os.path.join(self.tmp, "cfg", "instances.json")
        with mock.patch.object(S, "seed_load_error", return_value="it is broken"), redirect_stdout(io.StringIO()) as o:
            S.seed_config(p, appdata=a, probe=lambda ports: "")
        with open(p) as fh:
            c = json.load(fh)
        self.assertNotEqual((c.get("connection") or {}).get("method"), "local")   # the generic example instead
        self.assertIn("would not load", o.getvalue())

    def test_add_many_names_the_folder(self):
        with self.assertRaisesRegex(ValueError, "the folder Sonarr 4K can't be a library name"):
            S.config_mutation({"section": "instance_add_many", "add~Sonarr 4K": "on", "add_app~Sonarr 4K": "sonarr"},
                              {"connection": {"method": "local"}, "instances": {}})


class PageForms(SC.Base):
    def test_a_refused_card_comes_back_filled_in(self):
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(self.ck),
                              {"section": "integration", "block": "seerr", "url": "http://10.0.0.5:5055",
                               "api_key_env": "not a name", "days": "30"})
        self.assertEqual(code, 303)
        loc = h["Location"]
        self.assertIn("error=", loc)
        self.assertIn("typed=", loc)
        body = self.req("GET", loc.split("#")[0], self.html(self.ck))[1].decode()
        self.assertIn("value='http://10.0.0.5:5055'", body)
        self.assertNotIn("not a name", body.split("<p class=bad>")[0][-2000:] if "<p class=bad>" in body else "")
        self.assertNotIn("value='not a name'", body)

    def test_a_refused_bad_path_map_comes_back_as_typed(self):
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(self.ck),
                              {"section": "integration", "block": "qbit", "url": "http://qbit:8080",
                               "path_map": "not a mapping"})
        self.assertEqual(code, 303)
        loc = h["Location"]
        self.assertIn("typed=", loc)
        code, body, _ = self.req("GET", loc.split("#")[0], self.html(self.ck))
        self.assertEqual(code, 200)                       # never re-parsed in the render (it was a 500)
        self.assertIn(">not a mapping</textarea>", body.decode())

    def test_typed_sections_and_paths_are_shown_as_typed(self):
        # 1.0.5: in the date fix's own fold, once the card has an address
        card = S._integration_card("plex", {"url": "http://p:32400"}, None, None,
                                   typed={"sections": "Movies\nShows"})
        self.assertIn(">Movies\nShows</textarea>", card)
        card = S._integration_card("transmission", None, None, None,
                                   typed={"path_map": "a = ", "torrent_roots": "/x\n/y"})
        self.assertIn(">a = </textarea>", card)
        self.assertIn(">/x\n/y</textarea>", card)

    def test_remove_takes_the_blocks_saved_keys_too(self):
        code, _, _ = self.req("POST", S.CONFIG_POST, self.html(self.ck),
                              {"section": "integration", "block": "seerr", "url": "http://10.0.0.5:5055",
                               "confirmed": "1"})
        self.assertEqual(code, 303)
        env = self.svc.cfg["seerr"]["api_key_env"]
        secret = "seerr-key-for-test-only"
        with self.svc.secrets_lock:
            d = self.svc._store()
            d.setdefault("keys", {})[env] = {"value": secret, "urls": ["http://10.0.0.5:5055"]}
            self.svc._save_store(d)
        form = {"section": "integration_remove", "block": "seerr"}
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(self.ck), form)
        self.assertEqual(code, 200)                       # the confirm page names the key that goes
        self.assertIn(f"removed from Settings → Keys too: {env}", body.decode())
        self.assertIn(env, self.svc._store()["keys"])     # nothing removed before the confirm
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(self.ck), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertNotIn("seerr", self.svc.cfg)
        self.assertNotIn(env, self.svc._store().get("keys") or {})
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            log = fh.read()
        self.assertIn(f"{env} was removed: its block was removed on Settings → Integrations (seerr)", log)
        self.assertNotIn(secret, log)

    def test_the_model_check_runs_before_the_confirm_page(self):
        with self.assertRaisesRegex(ValueError, "This wasn.t saved"):
            self.svc.precheck_config(lambda c: c.update(seerr={"url": "http://10.0.0.5:5055"}))
        # an address alone now saves with the default variable: the confirm page, not a refusal after it
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(self.ck),
                                 {"section": "integration", "block": "seerr", "url": "http://10.0.0.5:5055",
                                  "api_key_env": "", "days": "", "timeout": ""})
        self.assertEqual(code, 200)
        self.assertIn("Save the Seerr (Overseerr, Jellyseerr) settings?", body.decode())

    def test_a_failed_key_test_stays_on_the_row(self):
        env = self.svc.key_rows()[0]["env"]
        self.svc.note_key_test(env, False, "Radarr/Sonarr refused <this> key")
        self.assertEqual(self.svc.key_test_result(env)["ok"], False)
        self.assertFalse(self.svc.key_rows()[0]["test"]["ok"])
        with mock.patch.dict(os.environ, {env: "k" * 32}):         # a key the container sets: tested, refused
            body = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()
        self.assertIn("last test failed<div class=errbox><span class=errp>Radarr/Sonarr refused &lt;this&gt; key</span>",
                      body)
        # conn_words' sentence: the plain words first, the exact error (its closing brackets) after, small and gray
        self.svc.note_key_test(env, False, "radarr API key failed the test: Nothing answered at http://radarr:7878. "
                                           "Is Radarr running, and is the port right? ([Errno 111] Connection refused)")
        with mock.patch.dict(os.environ, {env: "k" * 32}):
            body = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()
        row = body[body.index("last test failed"):]
        self.assertLess(row.index("Is Radarr running"), row.index("class=errd"))
        self.assertIn("<small class=errd>The exact error: <code>[Errno 111] Connection refused</code></small>", row)


if __name__ == "__main__":
    unittest.main()
