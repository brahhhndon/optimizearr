"""Settings → General → Connection: the cache, mover and parity rows (section host_guards). The save has one fixed
shape: it sets only connection.cache_pool / mover_pid / mdstat and adds or takes out only "cache", "mover" and
"parity" in sweep.skip_guards. Every other guard (queue, disk, indexer, arr health) and every other key is refused;
adding a skip is a red danger confirm whose tick box the service checks. Offline: a real page server on 127.0.0.1.
Made-up names only."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

LOCAL = {"connection": {"method": "local", "appdata": "/host/appdata", "host": "192.0.2.1"},
         "sweep": {"batch": 3}}


def run(form, cfg):
    mutate, what = S.host_guards_mutation(form, cfg)
    c = json.loads(json.dumps(cfg))
    mutate(c)
    return c, what


class Shape(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_a_path_typed_beside_the_other_button_is_refused(self):
        """1.2.10 (F17-1): it was dropped without a word"""
        with self.assertRaises(ValueError) as cm:
            S.host_guards_mutation({"g_mover": "none", "p_mover": "/host/other/mover.pid"}, LOCAL)
        self.assertIn("you typed the path /host/other/mover.pid", str(cm.exception))
        for path in ("", S.HOST_GUARD_ROWS["mover"][4]):                       # as drawn: nothing typed
            self.assertEqual(run({"g_mover": "none", "p_mover": path}, LOCAL)[0]["sweep"]["skip_guards"], ["mover"])

    def test_refuses_every_other_guard_and_key(self):
        for bad in ({"g_queue": "none"}, {"g_disk": "none"}, {"g_indexer": "none"}, {"g_health": "none"},
                    {"g_cloudflare": "none"}, {"p_queue": "/x"}, {"skip_guards": "queue"},
                    {"sweep.skip_guards": "queue"}, {"conn_method": "static"}, {"max_cache_pct": "99"},
                    {"g_mover": "none", "g_queue": "none"}):
            with self.assertRaises(ValueError, msg=bad):
                S.host_guards_mutation(dict({"section": "host_guards"}, **bad), LOCAL)
        for bad in ({"g_mover": "skip"}, {"g_mover": "queue"}, {"g_mover": ""}, {}, {"p_mover": "/x"}):
            with self.assertRaises(ValueError, msg=bad):
                S.host_guards_mutation(dict({"section": "host_guards"}, **bad), LOCAL)
        # the page's own fields pass
        S.host_guards_mutation({"section": "host_guards", "g_mover": "none", "confirmed": "1", "understood": "1"},
                               LOCAL)

    def test_none_adds_only_that_name_and_keeps_the_rest(self):
        cfg = dict(LOCAL, sweep={"batch": 3, "skip_guards": ["parity"]})
        c, what = run({"g_mover": "none"}, cfg)
        self.assertEqual(c["sweep"]["skip_guards"], ["parity", "mover"])
        self.assertEqual(c["sweep"]["batch"], 3)
        self.assertEqual(c["connection"], cfg["connection"])
        self.assertEqual(what, "the upgrade search's safety checks: mover check off (this server has none)")
        self.assertEqual(S.host_guards_adding({"g_mover": "none"}, cfg), ["mover"])
        self.assertEqual(S.host_guards_adding({"g_parity": "none"}, cfg), [])     # already skipped: nothing new
        # read takes the name out again; an empty list goes
        c, _ = run({"g_mover": "read", "g_parity": "read"}, c)
        self.assertNotIn("skip_guards", c["sweep"])
        self.assertEqual(set(c) - {"connection", "sweep"}, set())

    def test_a_path_sets_only_its_connection_key(self):
        run_dir = os.path.join(self.d, "run")
        os.makedirs(run_dir)
        open(os.path.join(run_dir, "something.pid"), "w").close()
        pool = os.path.join(self.d, "cache")
        os.makedirs(pool)
        with mock.patch.object(S.arrtool, "pool_problem", return_value=None):      # the temp folder stands in
            c, what = run({"g_mover": "read", "p_mover": os.path.join(run_dir, "mover.pid"),
                           "g_cache": "read", "p_cache": pool}, LOCAL)
        self.assertEqual(c["connection"]["mover_pid"], os.path.join(run_dir, "mover.pid"))
        self.assertEqual(c["connection"]["cache_pool"], pool)
        self.assertEqual((c["connection"]["method"], c["connection"]["host"]), ("local", "192.0.2.1"))
        self.assertEqual(c["sweep"], LOCAL["sweep"])
        self.assertIn("read from", what)

    def test_a_path_that_cant_be_read_is_refused(self):
        empty = os.path.join(self.d, "run")
        os.makedirs(empty)
        for form in ({"g_mover": "read", "p_mover": os.path.join(empty, "mover.pid")},          # empty /var/run
                     {"g_mover": "read", "p_mover": "/nowhere-cleantree/mover.pid"},
                     {"g_cache": "read", "p_cache": "/nowhere-cleantree"},
                     {"g_cache": "read", "p_cache": "relative/path"},
                     {"g_cache": "read", "p_cache": "/a/../etc"}):
            with self.assertRaises(ValueError, msg=form):
                S.host_guards_mutation(form, LOCAL)
        with self.assertRaisesRegex(ValueError, "Host /var/run"):
            S.host_guards_mutation({"g_mover": "read", "p_mover": os.path.join(empty, "mover.pid")}, LOCAL)
        # a path is a local connection's: refused with the static one (skipping still works there)
        with self.assertRaisesRegex(ValueError, "local connection"):
            S.host_guards_mutation({"g_cache": "read", "p_cache": self.d}, {"connection": {"method": "static"}})
        # a path sent back unchanged is not checked again (another row can still be saved)
        cfg = dict(LOCAL, connection=dict(LOCAL["connection"], mover_pid="/nowhere-cleantree/mover.pid"))
        c, _ = run({"g_mover": "read", "p_mover": "/nowhere-cleantree/mover.pid", "g_parity": "none"}, cfg)
        self.assertEqual(c["sweep"]["skip_guards"], ["parity"])

    def test_a_cache_path_that_isnt_a_pool_is_refused(self):
        """1.0.7: an empty folder, or one on the container's own file system, would only make the guard wait"""
        pool = os.path.join(self.d, "cache")
        os.makedirs(pool)
        with mock.patch.object(S.arrtool, "pool_problem", return_value="the folder is empty (…)"):
            with self.assertRaisesRegex(ValueError, "this path isn't a pool: the folder is empty"):
                S.host_guards_mutation({"g_cache": "read", "p_cache": pool}, LOCAL)

    def test_the_lock_rule_knows_its_keys(self):
        form = "<form method=post action='/settings/config'><input type=hidden name=section value=host_guards></form>"
        self.assertEqual(S.form_config_paths(form), ["connection.cache_pool", "connection.mover_pid",
                                                     "connection.mdstat", "sweep.skip_guards"])
        self.assertEqual(S.SETTINGS_SECTION_TAB["host_guards"], "general")


class Page(VR.Base):
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def local(self):
        def m(c):
            c["connection"] = {"method": "local", "appdata": "/host/appdata", "host": "192.0.2.1"}
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        m(c)
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc._maybe_reload(self.svc.clock(), force=True)

    def test_turning_a_check_off_is_a_danger_confirm_with_its_tick_box(self):
        self.go()
        ck = self.set_password()
        self.local()
        tab = self.req("GET", "/settings?tab=general", self.html(ck))[1].decode()
        self.assertIn("name=section value=host_guards", tab)
        self.assertIn("name=g_mover value=none", tab)
        self.assertIn("This server has none (the search won't wait for it)", tab)
        self.assertNotIn("name=g_queue", tab)
        form = {"section": "host_guards", "g_mover": "none"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("whether Unraid&#x27;s mover is running", page)             # what stops being checked
        self.assertIn("download queue, disk, indexer and Radarr/Sonarr health checks stay on", page)
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])                                 # no tick: refused
        self.assertNotIn("skip_guards", self.live().get("sweep") or {})
        self.req("POST", S.CONFIG_POST, self.html(ck), _testenv.with_ctok(
            self.req, S.CONFIG_POST, self.html(ck), dict(form, confirmed="1", understood="1")))
        self.assertEqual(self.live()["sweep"]["skip_guards"], ["mover"])
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            self.assertIn("config saved from Settings: the upgrade search's safety checks", fh.read())
        self.assertTrue(any(n.startswith("instances-") for n in os.listdir(
            os.path.join(self.svc.state_dir, "config-backups"))))                 # the old file kept
        # turning it back on is a plain save
        back = {"section": "host_guards", "g_mover": "read"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), back)[1].decode()
        self.assertNotIn("class='dlg dlg-bad'", page)
        self.assertNotIn("name=understood", page)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(back, confirmed="1"))
        self.assertNotIn("skip_guards", self.live().get("sweep") or {})

    def test_another_guard_is_refused_on_the_page_too(self):
        self.go()
        ck = self.set_password()
        self.local()
        before = self.live()
        for bad in ({"g_queue": "none"}, {"g_disk": "none"}, {"g_mover": "none", "g_indexer": "none"}):
            _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(
                {"section": "host_guards", "confirmed": "1", "understood": "1"}, **bad))
            self.assertIn("error=", h["Location"], bad)
        self.assertEqual(self.live(), before)


if __name__ == "__main__":
    unittest.main()
