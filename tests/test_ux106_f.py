"""1.0.6 package F (R3): no invented variable names for keys. A save that names a key, token, password or URL asks for
the secret on its own confirm page, so it is pasted in the same step; the name is made for the owner, and a name of
their own sits in a closed Advanced fold. Every old guarantee stays: the secret is saved only through the Keys gate's
save_key (secrets.json, 0600), never drawn back on a page, never in a hidden field, a redirect, a flash, a log, the
config or a config backup; a container variable still wins; an existing custom name keeps working.
Offline: a real page server on 127.0.0.1, temp folders, made-up names and values only.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import json
import os
import stat
import subprocess
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402

PW_VALUE = "made-up-qbit-password-0001"
USER_VALUE = "admin"
KEY_VALUE = "madeupprowlarrkey0123456789abcd"
HOOK = "https://discord.example/api/webhooks/1/made-up-hook-value"


def static_cfg():
    return {"connection": {"method": "static"},
            "instances": {"radarr": {"app": "radarr", "mode": "protect", "url": "http://10.0.0.5:7878",
                                     "api_key_env": "RADARR_API_KEY"}}}


class Pure(unittest.TestCase):
    """the slots a save asks for, and the mutations that make the names"""

    def slots(self, f, cfg=None, store=None, environ=None):
        return [(o["field"], o["env"], o["optional"], o["saved"])
                for o in S.paste_slots(f, cfg or static_cfg(), store or {}, environ={} if environ is None else environ)]

    def test_a_card_asks_for_its_key_by_the_name_made_for_it(self):
        self.assertEqual(self.slots({"section": "integration", "block": "prowlarr", "url": "http://p:9696",
                                     "api_key_env": ""}),
                         [("api_key_env", "PROWLARR_API_KEY", False, False)])
        self.assertEqual(self.slots({"section": "integration", "block": "plex", "url": "http://plex:32400"}),
                         [("token_env", "PLEX_TOKEN", False, False)])

    def test_an_optional_login_is_offered_but_not_named_until_pasted(self):
        f = {"section": "integration", "block": "qbit", "url": "http://qb:8080", "user_env": "", "pass_env": "",
             "api_key_env": ""}
        self.assertEqual(self.slots(f), [("user_env", "QBIT_USER", True, False), ("pass_env", "QBIT_PASSWORD", True, False)])
        m, _w = S.config_mutation(f, static_cfg())
        c = static_cfg()
        m(c)
        self.assertNotIn("user_env", c["qbit"])                    # a blank login never reaches the config
        # an scgi:// rTorrent takes no login: nothing offered
        self.assertEqual(self.slots({"section": "integration", "block": "rtorrent", "url": "scgi://10.0.0.5:5000"}), [])

    def test_a_container_variable_wins_and_gets_no_field(self):
        self.assertEqual(self.slots({"section": "integration", "block": "prowlarr", "url": "http://p:9696"},
                                    environ={"PROWLARR_API_KEY": "x"}), [])

    def test_a_saved_key_for_this_block_is_not_asked_again(self):
        c = static_cfg()
        c["prowlarr"] = {"url": "http://p:9696", "api_key_env": "PROWLARR_API_KEY"}
        store = {"keys": {"PROWLARR_API_KEY": {"value": KEY_VALUE, "urls": ["http://p:9696"]}}}
        self.assertEqual(self.slots({"section": "integration", "block": "prowlarr", "url": "http://p:9696",
                                     "timeout": "30"}, c, store), [])
        # its address changed: the saved one was for the old address, so it is asked for again
        self.assertEqual(self.slots({"section": "integration", "block": "prowlarr", "url": "http://p2:9696"}, c, store),
                         [("api_key_env", "PROWLARR_API_KEY", False, False)])

    def test_a_default_name_another_setting_uses_is_replaced_by_a_free_one(self):
        c = static_cfg()
        c["instances"]["kids"] = {"app": "radarr", "mode": "protect", "url": "http://k:7878",
                                  "api_key_env": "SAB_API_KEY"}
        m, _w = S.config_mutation({"section": "integration", "block": "sab", "url": "http://sab:8080"}, c)
        m(c)
        self.assertEqual(c["sab"]["api_key_env"], "SAB_2_API_KEY")
        self.assertEqual(c["instances"]["kids"]["api_key_env"], "SAB_API_KEY")

    def test_an_existing_custom_name_keeps_working(self):
        c = static_cfg()
        c["sab"] = {"url": "http://sab:8080", "api_key_env": "MY_SAB_KEY"}
        m, _w = S.config_mutation({"section": "integration", "block": "sab", "url": "http://sab:8080",
                                   "days": "9"}, c)
        m(c)
        self.assertEqual(c["sab"]["api_key_env"], "MY_SAB_KEY")
        self.assertEqual(self.slots({"section": "integration", "block": "sab", "url": "http://sab:8080", "days": "9"}, c),
                         [("api_key_env", "MY_SAB_KEY", False, False)])

    def test_notify_targets_get_their_names_made(self):
        c = static_cfg()
        for kind, want in (("discord", {"url_env": "DISCORD_URL"}),
                           ("gotify", {"url_env": "GOTIFY_URL", "token_env": "GOTIFY_TOKEN"}),
                           ("pushover", {"token_env": "PUSHOVER_TOKEN", "user_env": "PUSHOVER_USER"})):
            with self.subTest(kind=kind):
                m, _w = S.config_mutation({"section": "notify_add", "type": kind, "min_level": "low"}, c)
                cc = json.loads(json.dumps(c))
                m(cc)
                t = cc["notify"]["targets"][-1]
                self.assertEqual({k: t[k] for k in want}, want)
        # a second Discord: the next free name, never the first one's
        c["notify"] = {"targets": [{"type": "discord", "url_env": "DISCORD_URL"}]}
        m, _w = S.config_mutation({"section": "notify_add", "type": "discord", "min_level": "low"}, c)
        m(c)
        self.assertEqual(c["notify"]["targets"][-1]["url_env"], "DISCORD_2_URL")
        # ntfy's token is optional: offered, not named
        self.assertIn(("token_env", "NTFY_TOKEN", True, False),
                      self.slots({"section": "notify_add", "type": "ntfy", "min_level": "low"}))

    def test_paste_take_checks_like_the_keys_gate_and_never_says_the_value(self):
        off = S.paste_slots({"section": "integration", "block": "qbit", "url": "http://qb:8080"}, static_cfg(), {},
                            environ={})
        got = S.paste_take(off, {"user_env": USER_VALUE, "pass_env": PW_VALUE})
        self.assertEqual([(o["env"], v) for o, v in got], [("QBIT_USER", USER_VALUE), ("QBIT_PASSWORD", PW_VALUE)])
        for bad, words in (({"pass_env": "x7Qz1"}, "too short for a password"),
                           ({"api_key_env": KEY_VALUE}, "isn't one this save asks for"),
                           ({"pass_env": "tab\there-and-long"}, "printable")):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as e:
                    S.paste_take(off, bad)
                self.assertIn(words, str(e.exception))
                for v in bad.values():
                    self.assertNotIn(v, str(e.exception))

    def test_the_fields_are_drawn_empty(self):
        h = S.paste_fields_html(S.paste_slots({"section": "notify_add", "type": "discord", "min_level": "low"},
                                              static_cfg(), {}, environ={}))
        self.assertIn("name='paste~url_env'", h)
        self.assertIn("type=password", h)
        self.assertIn("Discord webhook URL", h)
        self.assertNotIn("value=", h)


class Forms(unittest.TestCase):
    """R3 on the page: no name to pick in the open form; a name of the owner's own in a closed Advanced fold"""

    def test_integration_card_names_are_folded_and_the_lead_says_paste_on_save(self):
        v = {"blocks": {"qbit": None, "sab": {"url": "http://sab:8080", "api_key_env": "SAB_API_KEY"}}}
        h = S.render_integration_forms(v)
        self.assertNotIn("A <b>Name for its …</b> field", h)
        self.assertIn("paste it on the next page", h)
        card = h[h.index("id='int-qbit'"):h.index("id='int-transmission'")]
        adv = card.index("<summary>Advanced: a name of your own for its secrets</summary>")
        self.assertGreater(card.index("name='pass_env'"), adv)                  # inside the fold
        self.assertNotIn("id='int-qbit-names' open", card)                       # closed
        self.assertNotIn("the next page asks for its login", card)       # S12: said once, in the intro
        self.assertIn("a login only if the app asks for one", h)

    def test_notification_add_form_asks_no_name(self):
        h = S.render_config_tab("notifications", {}, "password")
        add = h[h.index("<h3>Add a notification target</h3>"):]
        adv = add.index("<summary>Advanced: a name of your own for its secrets</summary>")
        self.assertGreater(add.index("name=url_env"), adv)
        self.assertNotIn("Token variable", add)
        self.assertIn("asked for on the next page", add)


class Page(SCF.Base):
    """end to end over HTTP: the confirm page asks, the confirmed save keeps the secret only in secrets.json"""

    def setUp(self):
        super().setUp()
        self.runs = []

        def fake(args):
            self.runs.append(args[-1])
            return subprocess.CompletedProcess(args, 0, "  OK     it answered\nTEST KEY: OK x\n", "")
        self.svc.key_runner = fake

        def m(c):
            c.setdefault("connection", {})["method"] = "static"
            for n, i in (c.get("instances") or {}).items():
                if isinstance(i, dict):
                    i.setdefault("url", f"http://{n}:7878")
                    i.setdefault("api_key_env", n.upper().replace("-", "_") + "_API_KEY")
        self.svc.save_config(m, "test setup")
        os.environ.pop("PROWLARR_API_KEY", None)

    def flash(self, h):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        return str(self.svc.flash.get((q.get("error") or q.get("msg") or [""])[0], ""))

    def everything_but_secrets(self):
        """every file the page writes beside secrets.json: config, backups, logs, state"""
        out = []
        for root in (os.path.dirname(self.svc.config_path), self.svc.state_dir):
            for d, _s, fs in os.walk(root):
                for n in fs:
                    p = os.path.join(d, n)
                    if os.path.abspath(p) == os.path.abspath(self.svc.secrets_path):
                        continue
                    try:
                        with open(p, "rb") as fh:
                            out.append(fh.read().decode("utf-8", "replace"))
                    except OSError:
                        pass
        return "\n".join(out)

    def keys(self):
        return self.svc._store().get("keys") or {}

    def test_qbit_login_pasted_on_the_confirm_page(self):
        form = {"section": "integration", "block": "qbit", "url": "http://qb:8080", "api_key_env": "",
                "user_env": "", "pass_env": ""}
        code, body, _ = self.save(form, confirmed=False)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("name='paste~user_env'", page)
        self.assertIn("name='paste~pass_env'", page)
        self.assertNotIn("type=hidden name='paste~", page)
        code, body, h = self.save(dict(form, **{"paste~user_env": USER_VALUE, "paste~pass_env": PW_VALUE}))
        self.assertEqual(code, 303, body)
        self.assertEqual(self.file()["qbit"]["user_env"], "QBIT_USER")
        self.assertEqual(self.file()["qbit"]["pass_env"], "QBIT_PASSWORD")
        self.assertEqual(self.keys()["QBIT_PASSWORD"]["value"], PW_VALUE)
        self.assertEqual(self.keys()["QBIT_USER"]["value"], USER_VALUE)
        self.assertEqual(stat.S_IMODE(os.stat(self.svc.secrets_path).st_mode), 0o600)
        self.assertEqual(self.runs, ["QBIT_PASSWORD"])                       # tested once
        said = self.flash(h)
        self.assertIn("qBittorrent user name and qBittorrent password saved and tested", said)
        for where in (said, h.get("Location") or "", self.everything_but_secrets()):
            self.assertNotIn(PW_VALUE, where)
        # the card draws no value back
        self.assertNotIn(PW_VALUE, self.req("GET", "/settings?tab=integrations", self.ck)[1].decode())

    def test_an_unconfirmed_post_never_draws_a_pasted_value(self):
        form = {"section": "integration", "block": "prowlarr", "url": "http://p:9696", "paste~api_key_env": KEY_VALUE}
        code, body, _ = self.save(form, confirmed=False)
        self.assertEqual(code, 200)
        self.assertNotIn(KEY_VALUE, body.decode())
        self.assertNotIn("PROWLARR_API_KEY", self.keys())
        self.assertNotIn("prowlarr", self.file())

    def test_prowlarr_key_in_one_step_and_a_bad_paste_writes_nothing(self):
        form = {"section": "integration", "block": "prowlarr", "url": "http://p:9696", "api_key_env": ""}
        before = self.file()
        for bad in ({"paste~api_key_env": "x7Qz1"}, {"paste~pass_env": KEY_VALUE}):
            with self.subTest(bad=bad):
                code, _, h = self.save(dict(form, **bad))
                self.assertIn("error=", h["Location"])
                self.assertEqual(self.file(), before)
                self.assertEqual(self.keys(), {})
                self.assertNotIn(KEY_VALUE, self.flash(h))
        # another key test running: refused before anything is written, as the Keys gate is
        self.assertTrue(self.svc.key_test_lock.acquire(blocking=False))
        try:
            code, _, h = self.save(dict(form, **{"paste~api_key_env": KEY_VALUE}))
        finally:
            self.svc.key_test_lock.release()
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.file(), before)
        code, _, h = self.save(dict(form, **{"paste~api_key_env": KEY_VALUE}))
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.file()["prowlarr"]["api_key_env"], "PROWLARR_API_KEY")
        self.assertEqual(T.saved_key_state(self.svc.cfg, self.svc._store(), "PROWLARR_API_KEY"), "saved")
        self.assertIn("Prowlarr API key saved and tested", self.flash(h))
        self.assertNotIn(KEY_VALUE, self.everything_but_secrets())

    def test_a_container_variable_still_wins(self):
        with mock.patch.dict(os.environ, {"PROWLARR_API_KEY": "from-the-container-0001"}):
            code, body, _ = self.save({"section": "integration", "block": "prowlarr", "url": "http://p:9696"},
                                      confirmed=False)
            self.assertNotIn("paste~api_key_env", body.decode())
            code, _, h = self.save({"section": "integration", "block": "prowlarr", "url": "http://p:9696",
                                    "paste~api_key_env": KEY_VALUE})
            self.assertIn("error=", h["Location"])
        self.assertNotIn("PROWLARR_API_KEY", self.keys())

    def test_a_configured_client_with_no_login_can_add_one(self):
        self.svc.save_config(lambda c: c.__setitem__("qbit", {"url": "http://qb:8080"}), "test setup")
        form = {"section": "integration", "block": "qbit", "url": "http://qb:8080", "api_key_env": "",
                "user_env": "", "pass_env": ""}
        code, body, _ = self.save(form, confirmed=False)
        page = body.decode()
        self.assertIn("Add a login to the qBittorrent card?", page)
        self.assertIn("name='paste~pass_env'", page)
        code, _, h = self.save(form)                                         # nothing pasted: nothing saved
        self.assertIn("note=", h["Location"])
        code, _, h = self.save(dict(form, **{"paste~user_env": USER_VALUE, "paste~pass_env": PW_VALUE}))
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.file()["qbit"]["pass_env"], "QBIT_PASSWORD")
        self.assertEqual(self.keys()["QBIT_PASSWORD"]["value"], PW_VALUE)

    def test_notification_target_url_in_one_step(self):
        form = {"section": "notify_add", "type": "discord", "min_level": "low", "url_env": ""}
        code, body, _ = self.save(form, confirmed=False)
        self.assertIn("name='paste~url_env'", body.decode())
        code, _, h = self.save(dict(form, **{"paste~url_env": HOOK}))
        self.assertEqual(self.file()["notify"]["targets"][-1]["url_env"], "DISCORD_URL")
        self.assertEqual(self.keys()["DISCORD_URL"]["urls"], ["notify:discord:DISCORD_URL"])
        said = self.flash(h)
        self.assertIn("Discord webhook URL saved", said)
        self.assertNotIn(HOOK, said + self.everything_but_secrets())
        self.assertEqual(self.runs, [])                                      # never tested here: Send test does
        # removed and added again: its saved URL is used again, said, no field
        self.save({"section": "notify_remove", "index": "0"})
        code, body, _ = self.save(form, confirmed=False)
        self.assertIn("the one saved before is used again", body.decode())
        self.assertNotIn("name='paste~url_env'", body.decode())

    def test_a_library_added_by_hand_asks_for_its_key(self):
        form = {"section": "instance_add", "new_name": "radarr-uhd2", "new_app": "radarr", "new_url": "http://r4:7878"}
        code, body, h = self.save(form, confirmed=False)
        self.assertIn("name='paste~api_key_env'", body.decode(), self.flash(h))
        code, _, h = self.save(dict(form, **{"paste~api_key_env": KEY_VALUE}))
        self.assertEqual(self.file()["instances"]["radarr-uhd2"]["api_key_env"], "RADARR_UHD2_API_KEY")
        self.assertEqual(self.keys()["RADARR_UHD2_API_KEY"]["value"], KEY_VALUE)
        self.assertIn("Radarr API key (library: radarr-uhd2) saved and tested", self.flash(h))

    # ---- security review of R3 (1.0.6): saved logins and tokens are never dropped, re-asked or overwritten
    def save_qbit_login(self):
        self.svc.save_config(lambda c: c.__setitem__("qbit", {"url": "http://qb:8080"}), "test setup")
        form = {"section": "integration", "block": "qbit", "url": "http://qb:8080", "api_key_env": "",
                "user_env": "", "pass_env": ""}
        self.save(dict(form, **{"paste~user_env": USER_VALUE, "paste~pass_env": PW_VALUE}))
        self.assertEqual(self.keys()["QBIT_PASSWORD"]["value"], PW_VALUE)
        return form

    def test_a_saved_login_with_its_names_blanked_is_kept(self):
        form = self.save_qbit_login()
        store = json.dumps(self.keys(), sort_keys=True)
        # the owner blanks the Advanced names (the help says a blank one is made): no field, nothing asked
        code, body, _ = self.save(dict(form, timeout="30"), confirmed=False)
        page = body.decode()
        self.assertNotIn("paste~user_env", page)
        self.assertNotIn("paste~pass_env", page)
        self.assertNotIn("QBIT_PASSWORD → not set", page)
        # a forged paste for it is refused, and the confirmed save keeps both names
        code, _, h = self.save(dict(form, timeout="30", **{"paste~pass_env": "a-typo-password-0002"}))
        self.assertIn("error=", h["Location"])
        code, _, h = self.save(dict(form, timeout="30"))
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.file()["qbit"]["user_env"], "QBIT_USER")
        self.assertEqual(self.file()["qbit"]["pass_env"], "QBIT_PASSWORD")
        self.assertEqual(self.file()["qbit"]["timeout"], 30)
        self.assertEqual(json.dumps(self.keys(), sort_keys=True), store)            # the store unchanged
        self.assertEqual(T.saved_key_state(self.svc.cfg, self.svc._store(), "QBIT_PASSWORD"), "saved")

    def test_a_readded_ntfy_target_uses_its_kept_token(self):
        form = {"section": "notify_add", "type": "ntfy", "min_level": "low", "url_env": "", "token_env": ""}
        tok = "made-up-ntfy-token-0001"
        self.save(dict(form, **{"paste~url_env": "https://ntfy.example/topic", "paste~token_env": tok}))
        t = self.file()["notify"]["targets"][-1]
        self.assertEqual((t["url_env"], t["token_env"]), ("NTFY_URL", "NTFY_TOKEN"))
        self.save({"section": "notify_remove", "index": "0"})
        code, body, _ = self.save(form, confirmed=False)
        page = body.decode()
        self.assertNotIn("paste~token_env", page)
        self.assertNotIn("paste~url_env", page)
        self.assertIn("it sends to the", page)
        self.assertIn("href='/settings?tab=keys'", page)
        code, _, h = self.save(dict(form, **{"paste~token_env": "another-token-0002"}))     # no overwrite path
        self.assertIn("error=", h["Location"])
        self.save(form)
        t = self.file()["notify"]["targets"][-1]
        self.assertEqual((t["url_env"], t.get("token_env")), ("NTFY_URL", "NTFY_TOKEN"))
        self.assertEqual(self.keys()["NTFY_TOKEN"]["value"], tok)

    def test_a_store_that_cant_be_written_after_the_save_is_said_not_refused(self):
        form = {"section": "integration", "block": "prowlarr", "url": "http://p:9696", "api_key_env": ""}
        with mock.patch.object(type(self.svc), "_save_store", side_effect=OSError(28, "No space left on device")):
            code, _, h = self.save(dict(form, **{"paste~api_key_env": KEY_VALUE}))
        self.assertIn("msg=", h["Location"])                                       # the config was saved
        said = self.flash(h)
        self.assertIn("Saved.", said)
        self.assertIn("Prowlarr API key not saved: ", said)
        self.assertNotIn(KEY_VALUE, said)
        self.assertEqual(self.file()["prowlarr"]["api_key_env"], "PROWLARR_API_KEY")
        self.assertNotIn("PROWLARR_API_KEY", self.keys())
        # a test runner that can't start: saved, said not tested
        with mock.patch.object(type(self.svc), "test_key", side_effect=FileNotFoundError("arrtool.py")):
            code, _, h = self.save({"section": "integration", "block": "prowlarr", "url": "http://p2:9696",
                                    "paste~api_key_env": KEY_VALUE})
        self.assertIn("not tested yet", self.flash(h))
        self.assertEqual(self.keys()["PROWLARR_API_KEY"]["value"], KEY_VALUE)

    def test_a_paste_with_nothing_else_changed_is_said(self):
        self.svc.save_config(lambda c: c.__setitem__("prowlarr", {"url": "http://p:9696",
                                                                  "api_key_env": "PROWLARR_API_KEY"}), "test setup")
        items = [({"field": "api_key_env", "env": "PROWLARR_API_KEY", "label": "Prowlarr API key", "kind": "prowlarr",
                   "app": None, "optional": False, "saved": False, "reuse": False, "quiet": False}, KEY_VALUE)]
        with mock.patch.object(S, "paste_take", return_value=items), \
                mock.patch.object(type(self.svc), "save_config", return_value=False):
            code, body, h = self.save({"section": "integration", "block": "prowlarr", "url": "http://p2:9696",
                                       "paste~api_key_env": KEY_VALUE})
        self.assertEqual(code, 303, body[-1500:])
        said = self.flash(h)
        self.assertIn("Nothing changed.", said)
        self.assertIn("Prowlarr API key not saved", said)
        self.assertNotIn(KEY_VALUE, said)

    def test_a_made_name_is_said_in_words(self):
        code, body, _ = self.save({"section": "integration", "block": "prowlarr", "url": "http://p:9696",
                                   "api_key_env": ""}, confirmed=False)
        page = body.decode()
        self.assertIn("Prowlarr: API key: <span title='PROWLARR_API_KEY'>will be kept under a name made for it</span>", page)
        code, body, _ = self.save({"section": "integration", "block": "prowlarr", "url": "http://p:9696",
                                   "api_key_env": "MY_PROWLARR_KEY"}, confirmed=False)
        self.assertIn("MY_PROWLARR_KEY", body.decode().split("What changes:")[1].split("</ul>")[0])


if __name__ == "__main__":
    unittest.main()
