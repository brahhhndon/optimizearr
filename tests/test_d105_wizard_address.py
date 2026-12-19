"""1.0.5 (round 26, J3): the setup wizard may change the address of an app already in the config (step 5), as it
already could a library's (step 2, static connection). The new address is kept in the wizard's draft (appaddr),
checked as a new app's address is (http/https, a host, no user name or password, no ? part), written by the
wizard's one Save through the Settings card's own form (its address only: every other field and the key's name
stay), and said on Review and the confirm page as "address: old -> new". A key is never changed, moved or shown:
one saved for the old address isn't sent to the new one until it is saved for it. Run from the tool folder:
python3 -m unittest tests.test_d105_wizard_address -v"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402

OLD, NEW = "http://10.0.0.2:5055", "http://10.0.0.9:5055"


def cfg_with_seerr(**extra):
    c = W.local(seerr={"url": OLD, "api_key_env": "SEERR_API_KEY"}, **extra)
    return c


def row_of(h, b):
    a = h.index(f"<tr id='app-{b}'>")
    return h[a:h.index("</tr>", a)]


class Draft(unittest.TestCase):
    def setUp(self):
        self.cfg = cfg_with_seerr()
        self.d = S.wizard_draft_from_config(self.cfg)

    def update(self, **f):
        return S.wizard_update(5, f, self.d, W.ctx(self.cfg, detected={"apps": []}))

    def test_a_new_address_goes_in_the_draft_and_save_writes_only_it(self):
        d = self.update(**{"appurl~seerr": NEW + "/"})
        self.assertEqual(d["appaddr"], {"seerr": NEW})
        self.assertNotIn("seerr", d.get("apps") or {})          # not a new app: an address change
        new, forms, err = S.wizard_preview(d, self.cfg)
        self.assertIsNone(err)
        f = [x for x in forms if x.get("block") == "seerr"]
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["section"], "integration")
        # the card's form with its address only (each on/off as the config has it): never a key or its variable
        self.assertEqual({k for k in f[0] if k not in ("section", "block", "url")
                          and f[0][k] not in ("on", "off", "default")}, set())
        self.assertNotIn("api_key_env", f[0])
        self.assertEqual(new["seerr"], {"url": NEW, "api_key_env": "SEERR_API_KEY"})
        self.assertEqual(S.wizard_form_step(f[0]), 5)

    def test_blank_or_the_same_address_changes_nothing(self):
        for v in ("", OLD, OLD + "/", "  "):
            d = self.update(**{"appurl~seerr": v})
            self.assertNotIn("appaddr", d, v)
            self.assertEqual(S.wizard_forms(d, self.cfg), [], v)
        self.assertEqual(S.wizard_forms(S.wizard_update(5, {}, self.d, W.ctx(self.cfg)), self.cfg), [])

    def test_bad_addresses_are_refused_as_a_new_apps_are(self):
        for v in ("ftp://10.0.0.9:5055", "http://user:pw@10.0.0.9:5055", "http://:pw@10.0.0.9", "10.0.0.9:5055",
                  "http://10.0.0.9:5055/?apikey=x", "javascript:alert(1)", "http://" + "a" * 200,
                  "http://10.0.0.9/x'y"):
            with self.assertRaises(ValueError, msg=v) as e:
                self.update(**{"appurl~seerr": v})
            self.assertIn("Seerr", str(e.exception))
            self.assertNotIn("pw", str(e.exception))

    def test_the_draft_file_keeps_only_a_good_address_of_a_known_app(self):
        raw = {"draft": {"appaddr": {"seerr": NEW, "plex": "http://u:p@h:1", "nope": NEW, "tautulli": 5,
                                     "qbit": "ftp://h"}, "api_key": "SECRETSECRET"}}
        d = S.wizard_clean(raw)["draft"]
        self.assertEqual(d["appaddr"], {"seerr": NEW})
        self.assertNotIn("SECRETSECRET", json.dumps(d))

    def test_an_app_the_config_no_longer_has_writes_nothing(self):
        d = self.update(**{"appurl~seerr": NEW})
        cfg = W.local()
        self.assertEqual([f for f in S.wizard_forms(d, cfg) if f.get("block") == "seerr"], [])

    def test_several_servers_stay_on_their_card(self):
        cfg = W.local(bazarr=[{"url": "http://10.0.0.2:6767", "api_key_env": "BAZARR_API_KEY"},
                              {"url": "http://10.0.0.3:6767", "api_key_env": "BAZARR2_API_KEY"}])
        self.assertFalse(S.wiz_addr_editable("bazarr", cfg))
        h = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg, detected={"apps": []}))
        r = row_of(h, "bazarr")
        self.assertNotIn("name='appurl~bazarr'", r)
        self.assertIn("<span class=wurl>http://10.0.0.2:6767, http://10.0.0.3:6767</span>", r)
        self.assertIn("change each on", r)


class Words(unittest.TestCase):
    def setUp(self):
        self.cfg = cfg_with_seerr()
        self.d = S.wizard_update(5, {"appurl~seerr": NEW}, S.wizard_draft_from_config(self.cfg),
                                 W.ctx(self.cfg, detected={"apps": []}))

    def test_review_and_confirm_say_old_to_new(self):
        self.assertIn(f"Seerr (Overseerr, Jellyseerr) address: {OLD} → {NEW}.", S.wizard_words(self.d, self.cfg))
        g = S.wizard_groups(self.d, self.cfg)
        self.assertEqual(len(g["addrs"]), 1)
        self.assertEqual(g["apps"], [])                           # not under Apps to connect
        h = S.wizard_groups_html(g)
        self.assertIn("<h3 class=igrp>Addresses</h3>", h)
        self.assertIn(f"address: {OLD} → {NEW}", h)
        self.assertIn(S._e(S.WIZ_ADDR_AFFECTS), h)
        self.assertIn("<code>SEERR_API_KEY</code> not saved for the new address yet", h)
        body = S.wizard_confirm_body(self.d, self.cfg)
        self.assertIn(f"address: {OLD} → {NEW} (the next checks use the new address, and nothing else changes. Its "
                      "key isn&#x27;t sent there until it is saved for it)", body)
        # a key saved for the new address: no key note
        g = S.wizard_groups(self.d, self.cfg, saved_envs={"SEERR_API_KEY"})
        self.assertNotIn("not saved for the new address", S.wizard_groups_html(g))

    def test_a_librarys_new_address_on_step_two_is_said_the_same_way(self):
        cfg = W.fixture(connection={"method": "static"})
        n = sorted(S._wiz_insts(cfg))[0]
        old = str(cfg["instances"][n].get("url") or "").rstrip("/")
        d = S.wizard_update(2, {f"url~{n}": "http://192.168.7.20:7878"}, {}, W.ctx(cfg))
        self.assertIn(f"{n} address: {old} → http://192.168.7.20:7878.", S.wizard_words(d, cfg))
        lines = S.wizard_groups_summary(S.wizard_groups(d, cfg))
        self.assertIn(f"{n} address: {old} → http://192.168.7.20:7878 (the next checks use the new address, and "
                      "nothing else changes)", lines)
        self.assertNotIn("Libraries: no change", lines)

    def test_saved_envs_use_the_new_addresses_state(self):
        rows = [{"env": "SEERR_API_KEY", "state": "saved"}]
        self.assertEqual(S.wiz_saved_envs(rows, []), {"SEERR_API_KEY"})
        self.assertEqual(S.wiz_saved_envs(rows, [{"env": "SEERR_API_KEY", "state": "moved"}]), set())
        self.assertEqual(S.wiz_saved_envs(rows, [{"env": "SEERR_API_KEY", "state": "env"}]), {"SEERR_API_KEY"})


class Step5Row(unittest.TestCase):
    def setUp(self):
        self.cfg = cfg_with_seerr()
        self.d = S.wizard_draft_from_config(self.cfg)

    def test_the_address_is_a_field_with_what_it_changes(self):
        r = row_of(S._wiz_apps(self.d, W.ctx(self.cfg, detected={"apps": []})), "seerr")
        self.assertIn(f"<input name='appurl~seerr' value='{OLD}' maxlength=200", r)
        self.assertIn("Moved? Type its new address here. Save keeps it.", r)
        self.assertNotIn("change it on", r)
        d = dict(self.d, appaddr={"seerr": NEW})
        slots = [{"env": "SEERR_API_KEY", "kind": "seerr", "label": "Seerr API key", "url": NEW, "state": "moved"}]
        r = row_of(S._wiz_apps(d, W.ctx(self.cfg, detected={"apps": []}, app_slots=slots)), "seerr")
        self.assertIn(f"value='{NEW}'", r)
        self.assertIn(f"<span class='pill p-find'>changed</span> was {OLD}", r)
        self.assertIn("the next checks use it and nothing else changes", r)
        # its key field saves for the new address (the step-5 key gate), and says a key saved for the old one moved
        self.assertIn("name='appkey~SEERR_API_KEY'", r)
        self.assertNotIn("cfgkey~", r)
        self.assertIn("saved for another address: type it again", r)
        self.assertNotIn("Connected", r)

    def test_a_refused_typed_value_is_shown_escaped(self):
        bad = "http://x'><b>y"
        r = row_of(S._wiz_apps(self.d, W.ctx(self.cfg, detected={"apps": []}, typed={"appurl~seerr": bad})), "seerr")
        self.assertNotIn("<b>y", r)
        self.assertIn("http://x&#x27;&gt;&lt;b&gt;y", r)


class Page(W.Page):
    def go5(self, cfg):
        self.start(cfg)
        self.svc.detect_cache = (S.time.monotonic(), {"available": True, "apps": []})
        self.post({"step": "1", "go": "start"})

    def page5(self):
        return self.req("GET", "/wizard?step=5", self.h)[1].decode()

    def test_change_save_and_keys_untouched(self):
        self.go5(cfg_with_seerr())
        # a key saved for the old address on Settings → Keys
        self.svc.test_key = lambda env, draft=None: (True, ["OK"])
        self.svc.save_key("SEERR_API_KEY", "seerr-key-old-12345")
        self.assertEqual(self.svc._store()["keys"]["SEERR_API_KEY"]["urls"], [OLD])
        c, _, h = self.post({"step": "5", "go": "update", "appurl~seerr": NEW})
        self.assertTrue(h["Location"].startswith("/wizard?step=5"), h["Location"])
        self.assertEqual(self.state()["draft"]["appaddr"], {"seerr": NEW})
        r = row_of(self.page5(), "seerr")
        self.assertIn("saved for another address: type it again", r)
        self.assertNotIn("seerr-key-old-12345", r)
        # nothing written yet: the config and the key as they were
        self.assertEqual(json.loads(_testenv.read(self.svc.config_path))["seerr"]["url"], OLD)
        self.assertEqual(self.svc._store()["keys"]["SEERR_API_KEY"]["urls"], [OLD])
        review = self.req("GET", "/wizard?step=7", self.h)[1].decode()
        self.assertIn(f"address: {OLD} → {NEW}", review)
        c, body, _ = self.post({"step": "7", "go": "save"})           # the confirm page
        self.assertEqual(c, 200)
        self.assertIn(f"address: {OLD} → {NEW}", body.decode())
        self.assertNotIn("seerr-key-old-12345", body.decode())
        self.assertEqual(json.loads(_testenv.read(self.svc.config_path))["seerr"]["url"], OLD)
        c, _, h = self.post({"step": "7", "go": "save", "confirmed": "1"})
        self.assertEqual(h["Location"], "/wizard?done=1")
        saved = json.loads(_testenv.read(self.svc.config_path))
        self.assertEqual(saved["seerr"], {"url": NEW, "api_key_env": "SEERR_API_KEY"})
        self.assertTrue(os.listdir(os.path.join(self.svc.state_dir, "config-backups")))
        # the key was neither changed nor carried to the new address
        k = self.svc._store()["keys"]["SEERR_API_KEY"]
        self.assertEqual((k["value"], k["urls"]), ("seerr-key-old-12345", [OLD]))
        done = self.req("GET", "/wizard?done=1", self.h)[1].decode()
        self.assertIn("saved for the old address: save it again", done)

    def test_a_key_typed_in_the_moved_row_is_saved_for_the_new_address(self):
        self.go5(cfg_with_seerr())
        self.post({"step": "5", "go": "update", "appurl~seerr": NEW})
        c, _, h = self.post({"step": "5", "go": "update", "appurl~seerr": NEW,
                             "appkey~SEERR_API_KEY": "seerr-key-new-12345"})
        self.assertTrue(h["Location"].startswith("/wizard?step=5"), h["Location"])
        self.assertEqual(self.svc._store()["keys"]["SEERR_API_KEY"]["urls"], [NEW])
        self.assertNotIn("seerr-key-new-12345", json.dumps(self.state()))
        r = row_of(self.page5(), "seerr")
        self.assertNotIn("seerr-key-new-12345", r)
        self.assertIn("Saved ✓", r)

    def test_a_bad_address_is_refused_and_the_config_unchanged(self):
        self.go5(cfg_with_seerr())
        before = _testenv.read(self.svc.config_path)
        c, _, h = self.post({"step": "5", "go": "next", "appurl~seerr": "http://u:p@10.0.0.9:5055"})
        self.assertIn("error=", h["Location"])
        self.assertNotIn("appaddr", self.state()["draft"])
        self.assertEqual(_testenv.read(self.svc.config_path), before)


if __name__ == "__main__":
    unittest.main()
