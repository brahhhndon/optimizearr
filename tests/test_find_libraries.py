"""Settings → General → Find libraries: `arrtool.py discover` (read-only, never a key), the page's table of what it
found, and Add ticked… (one config write, each library read only). Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import io, json, os, sys, unittest
from contextlib import redirect_stdout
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
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

KEY = "k" * 32
DISC = {
    "binhex-radarr": ("http://10.0.0.2:7878/api/v3", KEY),
    "binhex-radarr4k": ("http://10.0.0.2:7879/api/v3", KEY),
    "binhex-sonarr-kids": ("http://10.0.0.2:8990/api/v3", KEY),
    "_archive-20250101_sonarr-1": ("http://10.0.0.2:8989/api/v3", "old" * 10),
    "binhex-sonarr": ("http://10.0.0.2:8989/api/v3", KEY),
    "binhex-sonarr-bravo": ("http://10.0.0.2:8991/api/v3", KEY),
    "binhex-lidarr": ("http://10.0.0.2:8686/api/v3", KEY),
    "binhex-prowlarr": ("http://10.0.0.2:9696/api/v3", KEY),
}
STATUS = {7878: ("Radarr", "7.0.3"), 7879: ("Radarr", "7.0.3"), 8990: ("Sonarr", "4.0.20"),
          8989: ("Sonarr", "4.0.20"), 8686: ("Lidarr", "3.1.6"), 9696: ("Prowlarr", "2.1.0")}


def probe(base, key, n):
    if n.startswith("_archive"):
        raise RuntimeError(f"HTTP 401 Unauthorized apikey={key}")
    if n == "binhex-sonarr-bravo":
        raise RuntimeError("connection refused")
    port = int(base.split(":")[2].split("/")[0])
    app, ver = STATUS[port]
    return base, {"appName": app, "version": ver}


def model(method="local"):
    c = RV.load(I.CONFIG)
    c["connection"] = {"method": method, "appdata": "/host/appdata", "host": "10.0.0.2"}
    c["instances"] = {"binhex-radarr": dict(c["instances"]["radarr"]),
                      "binhex-sonarr": dict(c["instances"]["sonarr"])}
    return SimpleNamespace(c=c)


class Discover(unittest.TestCase):
    def rows(self):
        return {r["name"]: r for r in T.discover_rows(model(), DISC, probe)}

    def test_rows_have_no_key_and_say_what_answered(self):
        rows = self.rows()
        self.assertNotIn(KEY, json.dumps(rows))
        self.assertNotIn("old" * 10, json.dumps(rows))
        r = rows["binhex-radarr4k"]
        self.assertEqual((r["app"], r["version"], r["address"], r["answering"], r["configured"]),
                         ("radarr", "7.0.3", "http://10.0.0.2:7879", True, False))
        self.assertTrue(rows["binhex-radarr"]["configured"])
        self.assertEqual(rows["binhex-lidarr"]["app"], "lidarr")
        self.assertEqual(rows["binhex-prowlarr"]["app"], "prowlarr")
        b = rows["binhex-sonarr-bravo"]
        self.assertFalse(b["answering"])
        self.assertEqual(b["app"], "sonarr")                       # from its name
        self.assertIn("refused", b["error"])

    def test_archive_and_same_address(self):
        rows = self.rows()
        a = rows["_archive-20250101_sonarr-1"]
        self.assertTrue(a["archived"])
        self.assertEqual(a["duplicate_of"], "binhex-sonarr")       # the configured one stands for the address
        self.assertIsNone(rows["binhex-sonarr"]["duplicate_of"])
        self.assertEqual(rows["binhex-sonarr"]["same_address"], ["_archive-20250101_sonarr-1"])
        self.assertNotIn(KEY, a["error"] or "")

    def test_command_json_and_static(self):
        m = model()
        with mock.patch.object(T, "discover", return_value=DISC), mock.patch.object(T, "_status_v3_or_v1", probe):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(T.cmd_discover(m, None), 0)
        out = json.loads(buf.getvalue())
        self.assertTrue(out["available"])
        self.assertEqual(len(out["found"]), len(DISC))
        self.assertNotIn(KEY, buf.getvalue())
        buf = io.StringIO()
        with redirect_stdout(buf):
            T.cmd_discover(model("static"), None)
        out = json.loads(buf.getvalue())
        self.assertEqual((out["available"], out["found"]), (False, []))
        self.assertIn("discover", T.UI_EXTRA_CMDS)
        self.assertNotIn("discover", S.RUN_NOW)

    def test_discovery_failure_is_said(self):
        with mock.patch.object(T, "discover", side_effect=T.Abort("appdata folder is missing")):
            buf = io.StringIO()
            with redirect_stdout(buf):
                T.cmd_discover(model(), None)
        self.assertIn("appdata folder is missing", json.loads(buf.getvalue())["error"])


def view(static=False):
    found = {"at": "2026-12-09T16:00:00", "found": T.discover_rows(model(), DISC, probe)}
    return {"static": static, "found": found,
            "modes": {"binhex-radarr": {"app": "radarr", "mode": "tiered"},
                      "binhex-sonarr": {"app": "sonarr", "mode": "tiered"}}}


class Page(unittest.TestCase):
    def test_table_ticks_the_addable_and_disables_the_rest(self):
        html = S.render_instance_forms(view())
        self.assertIn("name='add~binhex-radarr4k' checked", html)
        self.assertIn("name='add_app~binhex-radarr4k' value='radarr'", html)
        self.assertIn("name='add~binhex-sonarr-kids' checked", html)
        self.assertNotIn("name='add~binhex-sonarr-bravo'", html)            # doesn't answer
        self.assertIn("doesn&#x27;t answer: connection refused", html)
        self.assertNotIn("name='add~_archive", html)
        self.assertIn("an archived folder", html)
        self.assertNotIn("name='add~binhex-radarr'", html)                  # already a library
        self.assertIn("Already libraries: binhex-radarr, binhex-sonarr", html)
        self.assertIn("value=instance_add_many", html)
        self.assertIn("Add ticked…", html)
        self.assertIn("binhex-lidarr", html)
        self.assertIn("never a library here", html)
        self.assertNotIn("name='add~binhex-lidarr'", html)
        self.assertIn("Its indexers show on Indexers", html)               # 3.F30: linked, apart from the arrs
        self.assertIn("<a href='/indexers'>Indexers</a>", html)
        self.assertIn("Add one by hand", html)                               # the manual form stays
        self.assertIn("value=instance_add>", html)
        assert_scripts_ok(self, html)
        self.assertNotIn(KEY, html)

    def test_button_and_static(self):
        v = view()
        v.pop("found")
        html = S.render_instance_forms(v)
        self.assertIn("href='/settings?tab=libraries&amp;find=1#find'", html)
        self.assertNotIn("instance_add_many", html)
        html = S.render_instance_forms(view(static=True))
        # Round 26 K27: one linked line, the same shape as Integrations' (conn_static_line)
        self.assertIn("Method is Static: add each one by its address under Add one by hand (change it on "
                      "<a href='/settings?tab=general#connection'>General → Connection</a>)", html)
        self.assertNotIn("find=1", html)
        v = view()
        v.pop("found")
        v["found_error"] = "another read is running; try again in a moment"
        self.assertIn("another read is running", S.render_instance_forms(v))

    def test_html_is_escaped(self):
        v = view()
        v["found"]["found"].append({"name": "x<b>", "app": "radarr", "answering": True, "address": "http://a'b"})
        html = S.render_instance_forms(v)
        self.assertNotIn("x<b>", html)
        self.assertNotIn("http://a'b", html)


class AddMany(unittest.TestCase):
    def cfg(self):
        return model().c

    def test_adds_each_ticked_read_only(self):
        c = self.cfg()
        f = {"section": "instance_add_many", "add~binhex-radarr4k": "on", "add_app~binhex-radarr4k": "radarr",
             "add~binhex-sonarr-kids": "on", "add_app~binhex-sonarr-kids": "sonarr",
             "add_app~binhex-sonarr-bravo": "sonarr"}                       # not ticked: not added
        mutate, what = S.config_mutation(f, c)
        self.assertIn("binhex-radarr4k (radarr)", what)
        self.assertIn("Read only", what)
        mutate(c)
        for n, app in (("binhex-radarr4k", "radarr"), ("binhex-sonarr-kids", "sonarr")):
            i = c["instances"][n]
            self.assertEqual((i["app"], i["mode"]), (app, "protect"))
            self.assertNotIn("url", i)
            self.assertNotIn("api_key_env", i)
        self.assertNotIn("binhex-sonarr-bravo", c["instances"])
        self.assertEqual(S.SETTINGS_SECTION_TAB["instance_add_many"], "libraries")

    def test_refusals(self):
        c = self.cfg()
        bad = ({"add~x": "on", "add_app~x": "lidarr"},
               {"add~binhex-radarr": "on", "add_app~binhex-radarr": "radarr"},      # already there
               {"add~_archive-1": "on", "add_app~_archive-1": "sonarr"},
               {"add~../x": "on", "add_app~../x": "radarr"},
               {})
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                S.config_mutation(dict(f, section="instance_add_many"), c)
        many = {"section": "instance_add_many"}
        for i in range(S.FIND_ADD_MAX + 1):
            many[f"add~r{i}"], many[f"add_app~r{i}"] = "on", "radarr"
        with self.assertRaises(ValueError) as e:
            S.config_mutation(many, c)
        self.assertIn(f"at most {S.FIND_ADD_MAX}", str(e.exception))
        s = model("static").c
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "instance_add_many", "add~r": "on", "add_app~r": "radarr"}, s)

    def test_one_bad_pick_adds_none(self):
        c = self.cfg()
        f = {"section": "instance_add_many", "add~binhex-radarr4k": "on", "add_app~binhex-radarr4k": "radarr",
             "add~zz": "on", "add_app~zz": "readarr"}
        with self.assertRaises(ValueError):
            S.config_mutation(f, c)
        self.assertNotIn("binhex-radarr4k", c["instances"])


class Saved(C.ServiceBase):
    def test_save_keeps_a_backup_and_contacts_no_arr(self):
        appdata = os.path.join(self.tmp, "appdata")
        os.makedirs(appdata)
        self.cfg["connection"] = {"method": "local", "appdata": appdata, "host": "10.0.0.2"}
        svc = self.service()
        self.assertEqual(svc.cfg["connection"]["method"], "local")
        first = next(n for n, i in svc.cfg["instances"].items() if isinstance(i, dict))
        f = {"section": "instance_add_many", "add~radarr-extra": "on", "add_app~radarr-extra": "radarr"}
        before = len(svc.config_backups())
        with mock.patch.object(T.Client, "get", side_effect=AssertionError("no arr is read")), \
                mock.patch.object(T.Client, "send", side_effect=AssertionError("no arr is written"), create=True):
            mutate, what = S.config_mutation(f, svc.cfg)
            self.assertTrue(svc.save_config(mutate, what))
        self.assertEqual(svc.cfg["instances"]["radarr-extra"]["mode"], "protect")
        self.assertIn(first, svc.cfg["instances"])
        self.assertGreater(len(svc.config_backups()), before)


class Service(C.ServiceBase):
    def test_discover_runs_once_and_is_reused(self):
        svc = self.service()
        calls = []

        def run(args):
            calls.append(args)
            return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(
                {"available": True, "found": [{"name": "binhex-radarr4k", "app": "radarr"}], "at": "x"}) + "\n")
        svc.explain_runner = run
        a = svc.discover_arrs()
        b = svc.discover_arrs()
        self.assertEqual(len(calls), 1)
        self.assertIs(a, b)
        self.assertEqual(calls[0][-1], "discover")
        svc.discover_arrs(fresh=True)
        self.assertEqual(len(calls), 2)

    def test_discover_failure_and_garbage(self):
        svc = self.service()
        svc.explain_runner = lambda a: SimpleNamespace(returncode=1, stdout="STOP: apikey=" + KEY, stderr="")
        with self.assertRaises(RuntimeError) as e:
            svc.discover_arrs()
        self.assertNotIn(KEY, str(e.exception))
        svc.explain_runner = lambda a: SimpleNamespace(returncode=0, stdout="[]\n", stderr="")
        with self.assertRaises(RuntimeError):
            svc.discover_arrs()


if __name__ == "__main__":
    unittest.main()
