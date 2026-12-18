"""Settings: the page password and the keys saved in secrets.json. Offline: a real page server on 127.0.0.1 with the
container fixture's config; the key test is a fake runner. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import json, os, shutil, stat, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

KEY = "seerr-secret-key-0123456789"
PW = "correct horse battery"


def cfg(**extra):
    c = {"seerr": {"url": "http://seerr:5055", "api_key_env": "SEERR_API_KEY"},
         "bazarr": [{"name": "bazarr", "url": "http://bazarr:6767", "api_key_env": "BAZARR_API_KEY"},
                    {"name": "kr", "url": "http://bazarr:6768", "api_key_env": "BAZARR_KR_KEY"}],
         "plex": {"url": "http://plex:32400"}, "tautulli": {"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY"},
         "connection": {"method": "local"}, "instances": {"radarr": {"url": "http://r", "api_key_env": "RADARR_KEY"}}}
    c.update(extra)
    return c


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cpath = os.path.join(self.tmp, "instances.json")

    def write(self, keys):
        with open(os.path.join(self.tmp, "secrets.json"), "w") as fh:
            json.dump({"schema": 1, "keys": keys}, fh)

    def test_slots(self):
        envs = [s["env"] for s in T.secret_slots(cfg())]
        self.assertEqual(envs, ["PLEX_TOKEN", "TAUTULLI_API_KEY", "SEERR_API_KEY", "BAZARR_API_KEY", "BAZARR_KR_KEY"])
        static = T.secret_slots(cfg(connection={"method": "static"}, prowlarr={"url": "http://p", "api_key_env": "PK"}))
        self.assertIn("RADARR_KEY", [s["env"] for s in static])        # arr keys only with a static connection
        self.assertIn("PK", [s["env"] for s in static])
        self.assertEqual(T.secret_slots(cfg(seerr={"url": "http://s", "api_key_env": "lower; rm"}))[2]["env"],
                         "BAZARR_API_KEY")                              # not a variable name: no slot

    def test_saved_keys_load_env_wins_and_moved_address_is_not_used(self):
        c = cfg()
        self.write({"SEERR_API_KEY": {"value": KEY, "urls": ["http://seerr:5055"]},
                    "TAUTULLI_API_KEY": {"value": "saved-t", "urls": ["http://t:8181"]},
                    "BAZARR_API_KEY": {"value": "bz", "urls": ["http://elsewhere:6767"]},
                    "PATH": {"value": "/evil", "urls": [""]}})
        env = {"TAUTULLI_API_KEY": "from-container"}
        err = []
        with mock.patch.object(sys, "stderr", mock.Mock(write=err.append)):
            done = T.apply_saved_keys(c, self.cpath, env)
        self.assertEqual(done, ["SEERR_API_KEY"])
        self.assertEqual(env["SEERR_API_KEY"], KEY)
        self.assertEqual(env["TAUTULLI_API_KEY"], "from-container")       # the container's variable wins
        self.assertNotIn("BAZARR_API_KEY", env)                           # saved for another address
        self.assertNotIn("PATH", env)                                     # not a key this config uses
        self.assertIn("BAZARR_API_KEY is not used: its address changed", "".join(err))
        self.assertEqual(T.redact(f"x {KEY} y"), "x [redacted] y")

    def test_unsafe_names_and_qbit_without_url_get_no_slot(self):
        c = cfg(seerr={"url": "http://s", "api_key_env": "PYTHONPATH"}, sab={"url": "http://sab", "api_key_env": "LD_PRELOAD"},
                qbit={"api_key_env": "QBIT_KEY"})
        envs = [s["env"] for s in T.secret_slots(c)]
        self.assertNotIn("PYTHONPATH", envs)
        self.assertNotIn("LD_PRELOAD", envs)
        self.assertNotIn("QBIT_KEY", envs)                          # its host would come from the arrs
        self.assertIn("QBIT_KEY", [s["env"] for s in T.secret_slots(cfg(qbit={"url": "http://qb", "api_key_env": "QBIT_KEY"}))])

    def test_no_or_bad_file(self):
        self.assertEqual(T.apply_saved_keys(cfg(), self.cpath, {}), [])
        with open(os.path.join(self.tmp, "secrets.json"), "w") as fh:
            fh.write("{not json")
        with mock.patch.object(sys, "stderr", mock.Mock()):
            self.assertEqual(T.apply_saved_keys(cfg(), self.cpath, {}), [])

    def test_test_key_refuses_other_names(self):
        m = mock.Mock(c=cfg())
        out = []
        with mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(map(str, a)))):
            self.assertEqual(T.cmd_test_key(m, mock.Mock(env="PATH")), 2)
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("SEERR_API_KEY", None)
                self.assertEqual(T.cmd_test_key(m, mock.Mock(env="SEERR_API_KEY")), 1)
        self.assertIn("SEERR_API_KEY is not set", "\n".join(out))


class Page(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.svc.cfg.update(cfg())
        self.tests = []

        def fake(args):
            self.tests.append(args[-1])
            return subprocess.CompletedProcess(args, 0, "  OK     Seerr API key: Seerr answered\nTEST KEY: OK x\n", "")
        self.svc.key_runner = fake
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def set_password(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        self.assertIn("/settings?tab=login&msg=", h["Location"])
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def test_keys_need_a_password_first(self):
        self.start()
        body = self.req("GET", "/settings")[1].decode()
        self.assertIn("Set a password first", body)
        self.assertNotIn("action='/settings/key'", body)
        code, _, h = self.req("POST", "/settings/key", self.html(), {"env": "SEERR_API_KEY", "value": KEY})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertFalse(os.path.exists(self.svc.secrets_path))

    def test_password_rules(self):
        self.start()
        for new, again in (("short", "short"), (PW, PW + "x")):
            code, _, h = self.req("POST", "/settings/password", self.html(),
                                  {"code": self.svc.setup_code(), "new": new, "again": again})
            self.assertIn("error=", h["Location"])
        self.assertEqual(self.req("POST", "/settings/password", {}, {"new": PW, "again": PW})[0], 403)  # cross-site
        self.assertFalse(self.svc.password_set())

    def test_password_then_save_test_remove(self):
        self.start()
        ck = self.set_password()
        self.assertTrue(self.svc.auth_on())
        self.assertIn("You are logged in with the page password.", S.page("x", ""))
        # every page and action now needs the login (token_for "all", the default); /healthz stays open
        self.assertEqual(self.req("GET", "/")[0], 401)
        self.assertEqual(self.req("GET", "/", {"Accept": "text/html"})[0], 303)
        self.assertEqual(self.req("GET", "/api/status")[0], 401)
        self.assertEqual(self.req("GET", "/healthz")[0], 200)
        self.assertEqual(self.req("GET", "/", ck)[0], 200)
        self.assertEqual(self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0], 401)
        self.assertEqual(self.req("GET", "/settings", {"Accept": "text/html"})[0], 303)
        self.assertEqual(self.req("POST", "/settings/key", self.origin, {"env": "SEERR_API_KEY", "value": KEY})[0], 401)
        # save: tested at once, file 0600, the value never shown or logged
        code, body, h = self.req("POST", "/settings/key", self.origin | ck, {"env": "SEERR_API_KEY", "value": KEY})
        self.assertEqual(code, 200, body)
        self.assertIn("Seerr answered", json.loads(body)["message"])
        self.assertEqual(self.tests, ["SEERR_API_KEY"])
        self.assertEqual(stat.S_IMODE(os.stat(self.svc.secrets_path).st_mode), 0o600)
        with open(self.svc.secrets_path) as fh:
            saved = json.load(fh)["keys"]["SEERR_API_KEY"]
        self.assertEqual((saved["value"], saved["urls"]), (KEY, ["http://seerr:5055"]))
        page = self.req("GET", "/settings?tab=keys", ck)[1].decode()
        self.assertIn(">saved", page)
        self.assertNotIn(KEY, page)
        logs = ""
        for f in os.listdir(os.path.join(self.svc.state_dir, "logs")):
            with open(os.path.join(self.svc.state_dir, "logs", f)) as fh:
                logs += fh.read()
        self.assertNotIn(KEY, logs)
        self.assertIn("SEERR_API_KEY was saved", logs)
        # only names the config uses; only printable values
        self.assertEqual(self.req("POST", "/settings/key", self.origin | ck, {"env": "PATH", "value": "x"})[0], 400)
        self.assertEqual(self.req("POST", "/settings/key", self.origin | ck,
                                  {"env": "TAUTULLI_API_KEY", "value": "a\nb"})[0], 400)
        self.assertEqual(self.req("POST", "/settings/test", self.origin | ck, {"env": "SEERR_API_KEY"})[0], 200)
        self.assertEqual(self.req("POST", "/settings/remove", self.origin | ck, {"env": "SEERR_API_KEY"})[0], 400)
        self.assertIn("SEERR_API_KEY", T.read_secrets(self.svc.secrets_path).get("keys"))   # not without confirmed=1
        self.assertEqual(self.req("POST", "/settings/remove", self.origin | ck,
                                  {"env": "SEERR_API_KEY", "confirmed": "1"})[0], 403)     # 1.1.0: the page first
        self.assertEqual(self.req("POST", "/settings/remove", self.origin | ck, _testenv.with_ctok(
            self.req, "/settings/remove", self.origin | ck, {"env": "SEERR_API_KEY", "confirmed": "1"}))[0], 200)
        self.assertNotIn("SEERR_API_KEY", T.read_secrets(self.svc.secrets_path).get("keys"))

    def test_login_change_and_logout(self):
        self.start()
        ck = self.set_password()
        self.assertEqual(self.req("POST", "/login", self.html(), {"token": "wrong password!"})[0], 401)
        code, _, h = self.req("POST", "/login", self.html(), {"token": PW})
        self.assertEqual(code, 303)
        again = {"Cookie": h["Set-Cookie"].split(";")[0]}
        self.assertNotEqual(again, ck)                              # a new value at every login; both work
        self.assertEqual(self.req("GET", "/settings", again)[0], 200)
        self.assertEqual(self.req("GET", "/settings", ck)[0], 200)
        # a change needs the current password and logs other browsers out
        code, _, h = self.req("POST", "/settings/password", self.html(ck), {"current": "nope", "new": PW + "2",
                                                                              "again": PW + "2"})
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.req("POST", "/settings/password", self.origin, {"current": PW, "new": "x" * 12,
                                                                               "again": "x" * 12})[0], 401)
        code, _, h = self.req("POST", "/settings/password", self.html(ck), {"current": PW, "new": PW + "2",
                                                                              "again": PW + "2"})
        self.assertIn("msg=", h["Location"])
        new = {"Cookie": h["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.req("POST", "/jobs/run", self.origin | ck, {"job": "audit"})[0], 401)   # old session
        self.assertEqual(self.req("POST", "/jobs/run", self.origin | new, {"job": "audit"})[0], 200)
        code, _, h = self.req("POST", "/logout", self.origin | new)
        self.assertIn("Max-Age=0", h["Set-Cookie"])

    def test_with_the_token_no_password_but_keys_work(self):
        self.start(D.TOKEN)
        code, body, _ = self.req("POST", "/settings/password", self.origin | {"Authorization": f"Bearer {D.TOKEN}"},
                                 {"new": PW, "again": PW})
        self.assertEqual(code, 400)
        # the token alone, from another origin (a script), never saves a key
        self.assertEqual(self.req("POST", "/settings/key", {"Authorization": f"Bearer {D.TOKEN}"},
                                  {"env": "SEERR_API_KEY", "value": KEY})[0], 403)
        code, body, _ = self.req("POST", "/settings/key", self.origin | {"Authorization": f"Bearer {D.TOKEN}"},
                                 {"env": "SEERR_API_KEY", "value": KEY})
        self.assertEqual(code, 200, body)
        self.assertFalse(self.svc.password_set())

    def test_page_models_leave_the_environment_alone(self):
        self.start()
        ck = self.set_password()
        self.req("POST", "/settings/key", self.origin | ck, {"env": "SEERR_API_KEY", "value": KEY})
        os.environ.pop("SEERR_API_KEY", None)
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        c["seerr"] = cfg()["seerr"]
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.addCleanup(os.environ.pop, "SEERR_API_KEY", None)
        self.svc.load_model()                                         # the guards, what-if, changes all do this
        self.assertFalse("SEERR_API_KEY" in os.environ, "a saved key reached the page's own environment")
        rows = {r["env"]: r["state"] for r in self.svc.key_rows()}
        self.assertEqual(rows["SEERR_API_KEY"], "saved")              # not "from the container's variable"

    def test_unreadable_store_keeps_the_page_locked(self):
        self.start()
        self.set_password()
        with open(self.svc.secrets_path, "w") as fh:
            fh.write("{trunc")
        self.assertTrue(self.svc.auth_on())
        self.assertEqual(self.req("POST", "/settings/password", self.origin, {"new": "y" * 12, "again": "y" * 12})[0],
                         401)
        self.assertEqual(self.req("POST", "/login", self.html(), {"token": PW})[0], 401)
        self.assertIn("can't be read", self.req("GET", "/settings", {"Accept": "text/html"})[1].decode() or "x") \
            if self.req("GET", "/settings", {"Accept": "text/html"})[0] == 200 else None
        with open(self.svc.secrets_path) as fh:
            self.assertEqual(fh.read(), "{trunc")                     # nothing rewrote it

    def test_two_first_passwords_at_once(self):
        self.start()
        self.svc.set_password(PW, PW, first=True)
        with self.assertRaisesRegex(ValueError, "already set"):
            self.svc.set_password("other password", "other password", first=True)
        self.assertTrue(self.svc.check_password(PW))

    def test_short_secrets_refused(self):
        self.start()
        ck = self.set_password()
        self.assertEqual(self.req("POST", "/settings/key", self.origin | ck, {"env": "SEERR_API_KEY", "value": "abc"})[0],
                         400)

    def test_first_password_can_only_be_set_once_without_login(self):
        self.start()
        self.set_password()
        code, _, _ = self.req("POST", "/settings/password", self.origin, {"new": "y" * 12, "again": "y" * 12})
        self.assertEqual(code, 401)                                   # someone else can't replace it
        self.assertTrue(self.svc.check_password(PW))


if __name__ == "__main__":
    unittest.main()


class SettingsEdges(D.HttpBase):
    """settings edge cases"""

    def test_password_deleted_from_the_file_shows_setup_at_once(self):
        self.start()
        self.svc.set_password(PW, PW, first=True)
        d = T.read_secrets(self.svc.secrets_path)
        del d["page"]
        self.svc._save_store(d)                     # the documented "forgot it" step, container still running
        body = self.req("GET", "/settings")[1].decode()
        self.assertIn("Set a password first", body)
        self.assertNotIn("Change password", body)
        self.assertIn("No login", S.page("x", ""))

    def test_a_guessing_flood_is_refused_unchecked(self):
        self.start()
        self.svc.set_password(PW, PW, first=True)
        with mock.patch.dict(S._SRC_BUSY, {"127.0.0.1": S.SOURCE_INFLIGHT}), \
                mock.patch.object(self.svc, "check_password", side_effect=AssertionError("checked")):
            code, _, h = self.req("POST", "/login", dict(self.origin, Accept="text/html"), {"token": PW})
        self.assertEqual(code, 429)

    def test_sweep_not_restarted_on_a_config_that_wont_read(self):
        self.start()
        self.svc.config_error = "config changed but can't be read"
        self.svc.sweep["proc"] = None
        self.svc.sweep["restart_at"] = self.svc.clock()
        self.svc._sweep_maybe_start(self.svc.clock())
        self.assertIsNone(self.svc.sweep["proc"])
        self.assertEqual(self.svc.sweep["state"], "paused")


class PlexTest(unittest.TestCase):
    def test_plex_key_test_needs_the_token(self):
        seen = []
        m = mock.Mock(c={"plex": {"url": "http://plex:32400"}})
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": "plex-token-abcdef"}), \
                mock.patch.object(T.PlexClient, "get", lambda self, path, **k: seen.append(path) or {}):
            res = T.test_key(m, "PLEX_TOKEN")
        self.assertEqual(seen, ["/library/sections"])        # /identity answers without a token
        self.assertTrue(res[0][1])

    def test_gitignore_has_secrets(self):
        with open(os.path.join(os.path.dirname(HERE), ".gitignore")) as fh:
            self.assertIn("secrets.json", fh.read().split())
