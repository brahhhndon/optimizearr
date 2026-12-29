"""1.0.7: mover pause from the page (Settings → Rules → Torrent jobs). Its settings are a config save that sets only
qbit_writes.mover_pause's cache_map, lead_minutes, max_per_run, max_pause_hours and schedule (never enabled); the
three torrent jobs' switches (mover pause, space pause, category moves) are writer switches, each on only behind a
red danger confirm with its tick box, mover pause's showing its dry run. Offline; made-up paths only."""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402


def run(f, cfg):
    mutate, what = S.config_mutation(dict(f, section="mover_pause"), cfg)
    c = json.loads(json.dumps(cfg))
    mutate(c)
    return c, what


class Form(unittest.TestCase):
    BASE = {"qbit": {"url": "http://192.0.2.5:8080"},
            "qbit_writes": {"enabled": True, "max_per_confirm": 10, "mover_pause": {"enabled": False, "_": "note"}}}

    def test_sets_only_its_keys_and_never_enabled(self):
        c, what = run({"mp_cache_map": "/data = /host/cache/data", "mp_lead_minutes": "30", "mp_max_per_run": "",
                       "mp_max_pause_hours": "6", "mp_schedule": "40 3 * * *"}, self.BASE)
        mp = c["qbit_writes"]["mover_pause"]
        self.assertEqual(mp, {"enabled": False, "_": "note", "cache_map": {"/data": "/host/cache/data"},
                              "lead_minutes": 30, "max_pause_hours": 6, "schedule": "40 3 * * *"})
        self.assertEqual(c["qbit_writes"]["max_per_confirm"], 10)
        self.assertIn("it stays off", what)
        self.assertEqual(T.mover_pause_conf_errors(mp), [])

    def test_refuses_any_other_field_and_bad_values(self):
        for bad in ({"mp_enabled": "on"}, {"enabled": "true"}, {"qbit_writes.mover_pause.enabled": "1"},
                    {"switch": "qbit_writes.mover_pause.enabled"}, {"mp_lead_minutes": "0"},
                    {"mp_lead_minutes": "121"}, {"mp_max_per_run": "1001"}, {"mp_max_pause_hours": "x"},
                    {"mp_schedule": "every night"}, {"mp_schedule": "99 3 * * *"},
                    {"mp_cache_map": "data = /host/cache"}, {"mp_cache_map": "/a = /b/../c"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                S.config_mutation(dict(bad, section="mover_pause"), self.BASE)

    def test_blank_takes_a_key_out(self):
        c, _ = run({"mp_cache_map": "", "mp_lead_minutes": ""},
                   {"qbit_writes": {"mover_pause": {"cache_map": {"/d": "/c"}, "lead_minutes": 5}}})
        self.assertNotIn("qbit_writes", c)
        with self.assertRaises(S.NothingToSave):
            S.config_mutation({"section": "mover_pause", "mp_lead_minutes": ""}, {})

    def test_the_lock_rule_knows_its_key(self):
        form = "<form method=post action='/settings/config'><input type=hidden name=section value=mover_pause></form>"
        self.assertEqual(S.form_config_paths(form), ["qbit_writes.mover_pause"])
        self.assertEqual(S.SETTINGS_SECTION_TAB["mover_pause"], "rules")


class Switches(unittest.TestCase):
    def test_each_is_a_writer_switch_agents_md_names(self):
        for sw in S.TORRENT_JOB_SWITCHES:
            blk, key = sw.split(".", 1)
            self.assertIn((blk, key), S.WRITER_SWITCH_KEYS)
            self.assertIn(sw, S.PAGE_SWITCHES)
            self.assertNotIn(sw, S.RUN_NOW)

    def test_on_sets_only_that_key(self):
        c = {"qbit": {"url": "u"}, "qbit_writes": {"enabled": True, "mover_pause": {"cache_map": {"/d": "/c"}}}}
        m, what = S.writer_switch_mutation({"switch": "qbit_writes.mover_pause.enabled", "enabled": "on"}, c)
        m(c)
        self.assertEqual(c["qbit_writes"], {"enabled": True, "mover_pause": {"cache_map": {"/d": "/c"}, "enabled": True}})
        self.assertTrue(S.page_switch_on(c, "qbit_writes.mover_pause.enabled"))
        m, _ = S.writer_switch_mutation({"switch": "qbit_writes.space_pause.enabled", "enabled": "on"}, c)
        m(c)
        self.assertEqual(c["qbit_writes"]["space_pause"], {"enabled": True})
        with self.assertRaises(ValueError):
            S.writer_switch_mutation({"switch": "qbit_writes.mover_pause.enabled", "enabled": "on"},
                                     {"qbit_writes": {"mover_pause": "yes"}})

    def test_rules_in_a_circle_cant_be_turned_on(self):
        """1.2.6; saved already, Settings still opens and Schedule says why nothing moves"""
        sw = {"switch": "qbit_writes.category_moves.enabled", "enabled": "on"}
        rules = [{"from": "radarr", "to": "seed"}, {"from": "seed", "to": "radarr"}]
        c = {"qbit": {"url": "u"}, "qbit_writes": {"enabled": True, "category_moves": {"rules": rules}}}
        with self.assertRaises(ValueError) as e:
            S.writer_switch_mutation(sw, c)
        self.assertIn("category moves stay off: the rules go in a circle (radarr → seed → radarr)", str(e.exception))
        S.writer_switch_mutation(dict(sw, enabled="off"), c)                          # off always works
        c["qbit_writes"]["category_moves"]["enabled"] = True
        self.assertFalse(S.writer_setup_state(c)["qbit-category"])
        parts = S.writer_setup_parts(c)["qbit-category"]
        self.assertEqual([ok for ok, _ in parts], [True, True, False])
        self.assertIn("It moves nothing: the rules go in a circle (radarr → seed → radarr)", parts[2][1])
        rules.pop()
        S.writer_switch_mutation(sw, c)
        self.assertTrue(S.writer_setup_state(c)["qbit-category"])
        self.assertEqual([ok for ok, _ in S.writer_setup_parts(c)["qbit-category"]], [True, True])

    def test_category_moves_dont_count_transmission(self):
        """1.3.0 (F19-6): it has no categories, so a config with it alone isn't ready"""
        c = {"transmission": {"url": "http://t:9091", "writes": True},
             "qbit_writes": {"category_moves": {"enabled": True, "rules": [{"from": "a", "to": "b"}]}}}
        sw = "qbit_writes.category_moves.enabled"
        self.assertFalse(S.writer_setup_state(c)["qbit-category"])
        ok, words = S.writer_setup_parts(c)["qbit-category"][0]
        self.assertFalse(ok)
        self.assertIn("with categories (qBittorrent, Deluge or rTorrent) and its buttons on: none yet", words)
        self.assertTrue(S.writer_setup_parts(c)["space-pause"][0][0])               # it can be stopped and started
        h = S.torrent_job_switch_confirm_text(sw, "on", c)
        self.assertIn("No torrent client with categories has its buttons on yet", h)
        self.assertIn("Transmission has no categories.", h)
        c["deluge"] = {"url": "http://d:8112", "writes": True}
        self.assertTrue(S.writer_setup_state(c)["qbit-category"])
        self.assertIn("its buttons on: Deluge.", S.writer_setup_parts(c)["qbit-category"][0][1])
        self.assertNotIn("has its buttons on yet", S.torrent_job_switch_confirm_text(sw, "on", c))

    def test_confirm_words_and_dry_run(self):
        c = {"qbit_writes": {"mover_pause": {}}}
        on = S.writer_switch_confirm_text("qbit_writes.mover_pause.enabled", "on", c,
                                          preview={"lines": ["would stop 2 torrents <b>"]})
        self.assertIn("Its cache map is empty, so nothing will be stopped", on)
        self.assertIn("a dry run, just read", on)
        self.assertIn("Would stop 2 torrents &lt;b&gt;", on)
        self.assertIn("mover.py", on)                         # a mover user script may be running the mover
        self.assertIn("No torrent client has its buttons on yet", on)
        self.assertIn("Its job is off on Settings → Schedule", on)
        err = S.writer_switch_confirm_text("qbit_writes.mover_pause.enabled", "on", c, preview={"error": "x"})
        self.assertIn("The dry run couldn't run", err)
        off = S.writer_switch_confirm_text("qbit_writes.mover_pause.enabled", "off", c)
        self.assertIn("Turn mover pause off?", off)
        for sw in ("qbit_writes.space_pause.enabled", "qbit_writes.category_moves.enabled"):
            self.assertIn("?</h2>", S.writer_switch_confirm_text(sw, "on", c))
        self.assertIn("No rules yet", S.writer_switch_confirm_text("qbit_writes.category_moves.enabled", "on", c))


class Page(VR.Base):
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_rules_tab_shows_the_section_and_on_is_a_danger_confirm(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=rules", self.html(ck))[1].decode()
        self.assertIn("id=mover-pause", tab)
        self.assertIn("name=section value=mover_pause", tab)
        self.assertIn("No cache map yet", tab)
        self.assertIn("placeholder='20 (default)'", tab)
        self.assertIn("Turn mover pause on…", tab)
        self.assertIn("Turn space pause on…", tab)
        self.assertIn("Turn category moves on…", tab)
        self.assertNotIn("name=mp_enabled", tab)
        form = {"section": "writer_switch", "switch": "qbit_writes.mover_pause.enabled", "enabled": "on"}
        with mock.patch.object(S.Service, "mover_pause_preview", return_value={"lines": ["mover-pause: off; x"]}):
            page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("<p class=mut>Off; x</p>", page)      # V9: in words, not a raw <pre>
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])                                 # no tick: refused
        self.assertIsNot(((self.live().get("qbit_writes") or {}).get("mover_pause") or {}).get("enabled"), True)
        self.req("POST", S.CONFIG_POST, self.html(ck), _testenv.with_ctok(
            self.req, S.CONFIG_POST, self.html(ck), dict(form, confirmed="1", understood="1")))
        self.assertIs(self.live()["qbit_writes"]["mover_pause"]["enabled"], True)
        # the settings save is a plain confirm and keeps the switch as it is
        save = {"section": "mover_pause", "mp_cache_map": "/data = /host/cache/data", "mp_lead_minutes": "25"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), save)[1].decode()
        self.assertNotIn("name=understood", page)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(save, confirmed="1"))
        mp = self.live()["qbit_writes"]["mover_pause"]
        self.assertEqual((mp["enabled"], mp["lead_minutes"], mp["cache_map"]), (True, 25, {"/data": "/host/cache/data"}))
        tab = self.req("GET", "/settings?tab=rules", self.html(ck))[1].decode()
        self.assertIn("this container can't see /host/cache/data: nothing under it will be stopped", tab)

    def test_preview_runs_mover_pause_without_apply(self):
        self.go()
        calls = []

        def runner(argv, timeout):
            calls.append(argv)
            return mock.Mock(stdout="mover-pause: off; mover idle; schedule 40 3 * * *, next Tue 03:40\n"
                                    "would stop 3 torrents\n", stderr="", returncode=0)
        with mock.patch.object(self.svc, "act_runner", runner):
            got = self.svc.mover_pause_preview()
        self.assertEqual(got["lines"][1], "would stop 3 torrents")
        self.assertEqual(calls[0][-1], "mover-pause")
        self.assertNotIn("--apply", calls[0])


class CacheMapSuggestion(unittest.TestCase):
    def test_from_the_client_folders_and_a_pool(self):
        import shutil, tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        pool = os.path.join(tmp, "cache")
        os.makedirs(os.path.join(pool, "library", "torrents"))
        os.makedirs(os.path.join(tmp, "state"))
        with open(os.path.join(tmp, "state", T.FOLDER_DETECT_REPORT), "w") as fh:
            json.dump({"clients": {"qbit": {"save_paths": ["/data/movies"], "set": {},
                                            "proposal": {"/data": "/host/media/torrents"}}}}, fh)
        got = S.cache_map_suggestion(os.path.join(tmp, "state"), {}, [{"path": pool}])
        self.assertEqual(dict(got), {"/data": os.path.join(pool, "library", "torrents")})
        self.assertEqual(dict(S.cache_map_suggestion(os.path.join(tmp, "state"), {}, [])), {})

    def test_shown_prefilled_and_escaped(self):
        short = "5 minutes is shorter than the 15 minutes between two looks"       # 1.3.0 (F19-5)
        qw = {"mover_pause": {"lead_minutes": 5}}
        self.assertIn(short, S.render_torrent_jobs({"qbit_writes": qw, "switches": {}}))
        self.assertNotIn("between two looks", S.render_torrent_jobs({"qbit_writes": {}, "switches": {}}))
        self.assertIn("20 minutes is shorter than the 60", S.render_torrent_jobs(
            {"qbit_writes": {}, "switches": {}, "jobs": {"mover-pause": {"every_hours": 1}}}))
        f = {"section": "mover_pause", "mp_lead_minutes": "5"}
        self.assertIn(short, S.mover_pause_mutation(f, {})[1])
        self.assertNotIn("between two looks", S.mover_pause_mutation(dict(f, mp_lead_minutes="15"), {})[1])
        h = S.render_torrent_jobs({"qbit_writes": {}, "switches": {}, "cache_map_sug": {"/d<x>": "/c"}})
        self.assertIn("filled in below: press Save mover pause… to keep it", h)
        self.assertNotIn("<x>", h)
        self.assertRegex(h, r"<textarea name=mp_cache_map[^>]*>/d&lt;x&gt; = /c</textarea>")


if __name__ == "__main__":
    unittest.main()
