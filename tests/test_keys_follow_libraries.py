"""Saved keys and the connection's safety checks:
- removing a library (Settings → Libraries → Remove…, or Apps → Stop checking) takes its saved key out of
  secrets.json, as Integrations' Remove… does, unless another library or app still names it;
- a key no setting names (one saved on the setup wizard's step 5 whose Save never ran, or left from before) is listed
  on Settings → Keys with Remove…, never left where the page can't see it;
- switching Settings → General → Connection from Local to Static stops the cache, mover and parity checks, so it is
  the same red confirm and server-checked tick box as Safety checks;
- the Settings lock finds a library whose name has a dot.
Offline: a real page server on 127.0.0.1, temp folders, made-up names and values only."""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402

SECRET = "made-up-key-for-a-test-0001"


class Keys(SCF.Base):
    def put_key(self, env, url="http://x:1"):
        with self.svc.secrets_lock:
            d = self.svc._store()
            d.setdefault("keys", {})[env] = {"value": SECRET, "urls": [url], "saved": "2026-12-01T10:00:00"}
            self.svc._save_store(d)

    def write(self, cfg):
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        self.svc._maybe_reload(self.svc.clock(), force=True)

    def flash(self, h):
        fid = h["Location"].split("msg=")[1].split("#")[0].split("&")[0]
        return self.svc.flash.get(fid, "")

    def log(self):
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            return fh.read()

    def test_removing_a_library_takes_its_saved_key(self):
        env = self.file()["instances"]["radarr-archive"]["api_key_env"]
        self.put_key(env, "http://radarr-archive:7878")
        form = {"section": "instance_remove", "instance": "radarr-archive"}
        page = self.req("POST", S.CONFIG_POST, self.html(self.ck), form)[1].decode()
        self.assertIn(f"removed from Settings → Keys too: {env}", page)       # the confirm names it
        self.assertIn("save it again on Settings → Keys", page)                 # and says the backup lacks it
        self.assertIn(env, self.svc._store()["keys"])                           # nothing removed before the confirm
        code, _, h = self.save(form)
        self.assertEqual(code, 303)
        self.assertNotIn("radarr-archive", self.file()["instances"])
        self.assertNotIn(env, self.svc._store().get("keys") or {})
        self.assertIn(env, self.flash(h))                                       # the flash says it
        log = self.log()
        self.assertIn(f"{env} was removed: its library was removed on Settings → Libraries (radarr-archive)", log)
        self.assertNotIn(SECRET, log)

    def test_a_key_another_library_names_stays(self):
        cfg = self.file()
        shared = cfg["instances"]["radarr"]["api_key_env"]
        cfg["instances"]["radarr-archive"]["api_key_env"] = shared
        self.write(cfg)
        self.put_key(shared, "http://radarr:7878")
        page = self.req("POST", S.CONFIG_POST, self.html(self.ck),
                        {"section": "instance_remove", "instance": "radarr-archive"})[1].decode()
        self.assertNotIn("removed from Settings → Keys too", page)
        self.save({"section": "instance_remove", "instance": "radarr-archive"})
        self.assertIn(shared, self.svc._store()["keys"])

    def test_remove_confirm_says_the_library_goes_not_a_reset_to_defaults(self):
        page = self.req("POST", S.CONFIG_POST, self.html(self.ck),
                        {"section": "instance_remove", "instance": "radarr-archive"})[1].decode()
        lead = page.split("<p>What changes:</p>")[1].split("</ul>")[0]
        self.assertIn("<bdi class=libn>radarr-archive</bdi>: taken out of Optimizearr&#x27;s config", lead)
        self.assertNotIn("not set (default)", lead)
        self.assertIn("instances.radarr-archive", page)                         # the keys stay in Details

    def test_stop_checking_takes_its_saved_key(self):
        cfg = self.file()
        cfg["instances"]["_archive-radarr"] = {"app": "radarr", "mode": "protect", "url": "http://old:7878",
                                               "api_key_env": "OLD_RADARR_API_KEY"}
        self.write(cfg)
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": "x", "instances": {}, "unreachable": ["_archive-radarr"]}, fh)
        self.put_key("OLD_RADARR_API_KEY", "http://old:7878")
        form = {"section": "stop_checking", "instance": "_archive-radarr"}
        page = self.req("POST", S.CONFIG_POST, self.html(self.ck), form)[1].decode()
        self.assertIn("removed from Settings → Keys too: OLD_RADARR_API_KEY", page)
        code, _, h = self.save(dict(form, understood="1"))
        self.assertEqual(code, 303)
        self.assertIn("OLD_RADARR_API_KEY", self.flash(h))
        self.assertNotIn("OLD_RADARR_API_KEY", self.svc._store().get("keys") or {})
        self.assertIn("OLD_RADARR_API_KEY was removed: its library was taken out by Stop checking", self.log())

    def test_a_key_nothing_names_is_listed_with_remove(self):
        self.put_key("LEFT_BEHIND_API_KEY")
        self.put_key("QBIT_PASSWORD_WIZ")
        self.svc.wizard_store({"step": 5, "draft": {"started": True}, "appkeys": ["QBIT_PASSWORD_WIZ"]})
        body = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()
        sec = body.split("<section id=unused-keys>")[1].split("</section>")[0]
        self.assertIn("<code>LEFT_<wbr>BEHIND_<wbr>API_<wbr>KEY</code>", sec)
        self.assertIn("<code>QBIT_<wbr>PASSWORD_<wbr>WIZ</code>", sec)
        self.assertIn("saved in the setup wizard, not saved into the config yet", sec)
        self.assertIn("name='env' value='LEFT_BEHIND_API_KEY'", sec)
        self.assertNotIn("RADARR_API_KEY<", sec.replace("<wbr>", ""))   # a key the config names isn't here
        self.assertNotIn(SECRET, body)
        self.req("POST", "/settings/remove", self.html(self.ck), _testenv.with_ctok(
            self.req, "/settings/remove", self.html(self.ck), {"env": "LEFT_BEHIND_API_KEY", "confirmed": "1"}))
        self.assertNotIn("LEFT_BEHIND_API_KEY", self.svc._store()["keys"])
        body = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()
        self.assertNotIn("LEFT_BEHIND_API_KEY", body.replace("<wbr>", ""))

    def test_no_list_when_every_saved_key_is_used(self):
        body = self.req("GET", "/settings?tab=keys", self.html(self.ck))[1].decode()
        self.assertNotIn("id=unused-keys", body)


class StaticConnection(SCF.Base):
    def local(self, skip=None):
        cfg = self.file()
        cfg["connection"] = {"method": "local", "appdata": "/host/appdata", "host": "192.0.2.1"}
        if skip is not None:
            cfg.setdefault("sweep", {})["skip_guards"] = skip
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        self.svc._maybe_reload(self.svc.clock(), force=True)

    def test_local_to_static_is_a_danger_confirm_with_its_tick_box(self):
        self.local(skip=["parity"])
        form = {"section": "connection", "conn_method": "static", "conn_host": "", "conn_appdata": ""}
        page = self.req("POST", S.CONFIG_POST, self.html(self.ck), form)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("Switch to Static and stop these checks?", page)
        self.assertIn("how full the download cache pool is", page)
        self.assertIn("whether Unraid&#x27;s mover is running", page)
        self.assertNotIn("whether a parity check, parity sync or disk clear is running", page)               # skipped already: not named
        _, _, h = self.save(form)                                                  # confirmed, no tick: refused
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.file()["connection"]["method"], "local")
        self.save(dict(form, understood="1"))
        self.assertEqual(self.file()["connection"]["method"], "static")

    def test_no_danger_when_nothing_more_stops(self):
        self.local(skip=["cache", "mover", "parity"])
        form = {"section": "connection", "conn_method": "static"}
        page = self.req("POST", S.CONFIG_POST, self.html(self.ck), form)[1].decode()
        self.assertNotIn("name=understood", page)
        self.save(form)
        self.assertEqual(self.file()["connection"]["method"], "static")

    def test_static_to_static_and_to_local_are_plain_saves(self):
        self.assertEqual(S.conn_static_guards_off({"section": "connection", "conn_method": "static"},
                                                  {"connection": {"method": "static"}}), [])
        self.assertEqual(S.conn_static_guards_off({"section": "connection", "conn_method": "static"}, {}), [])
        self.assertEqual(S.conn_static_guards_off({"section": "connection", "conn_method": "local"},
                                                  {"connection": {"method": "local"}}), [])
        self.assertEqual(S.conn_static_guards_off({"section": "connection", "conn_method": "static"},
                                                  {"connection": {"method": "ssh"}}), ["cache", "mover", "parity"])


class DottedLibraryLock(unittest.TestCase):
    FORM = ("<form method=post action='/settings/config'><input type=hidden name=section value=general>"
            "<input name='url_radarr' value='http://a:1'><input type=hidden name='spshown~radarr' value=1>"
            "<input name='url_radarr.4k' value='http://b:2'><input type=hidden name='spshown~radarr.4k' value=1>"
            "<div class=saverow><button>Save…</button></div></form>")

    def test_the_lock_takes_the_dotted_library_not_its_prefix(self):
        view = {"staged": True, "staged_paths": ["instances.radarr.4k.score_profiles"]}
        with mock.patch.object(S, "_render_config_tab", lambda tab, v, auth: self.FORM):
            out = S.render_config_tab("libraries", view, "password")
        self.assertIn("<input disabled title=", out.split("url_radarr.4k")[0][-120:])
        self.assertNotIn("disabled", out.split("name='url_radarr'")[0][-60:])
        self.assertIn("staged edit of radarr.4k", out)

    def test_row_path_library(self):
        self.assertEqual(S._row_path_library("instances.radarr.4k.url"), "radarr.4k")
        self.assertEqual(S._row_path_library("instances.radarr.discovery_url"), "radarr")
        self.assertEqual(S._row_path_library("instances.a.b.features.language_guards"), "a.b")


if __name__ == "__main__":
    unittest.main()
