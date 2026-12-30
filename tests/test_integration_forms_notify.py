"""Settings → Integrations (one form per integration or policy block) and the built-in Gotify, Pushover, Telegram and
Slack notification targets. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, unittest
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


def cfg():
    return RV.load(I.CONFIG)


def apply(f, c):
    mutate, what = S.config_mutation(dict(f, section="integration"), c)
    c2 = copy.deepcopy(c)
    mutate(c2)
    return c2, what


class Editors(unittest.TestCase):
    def test_new_block_round_trip(self):
        c = cfg()
        c.pop("sab", None)
        c2, what = apply({"block": "sab", "url": "http://sabnzbd:8080/", "api_key_env": "SAB_API_KEY",
                          "path_map": "/downloads = /data/usenet\n\n/incomplete = /data/usenet/incomplete",
                          "days": "14", "timeout": ""}, c)
        self.assertEqual(c2["sab"], {"url": "http://sabnzbd:8080", "api_key_env": "SAB_API_KEY", "days": 14,
                                     "path_map": {"/downloads": "/data/usenet",
                                                  "/incomplete": "/data/usenet/incomplete"}})
        self.assertIn("SABnzbd", what)
        # the rendered form shows what was saved, and never a key value
        html = S.render_integration_forms({"blocks": {"sab": c2["sab"]}})
        self.assertIn("value='http://sabnzbd:8080'", html)
        self.assertIn("/downloads = /data/usenet", html)
        self.assertIn("value='SAB_API_KEY'", html)

    def test_unknown_keys_kept_and_empty_field_removes(self):
        c = cfg()
        c["plex"] = {"url": "http://plex:32400", "sections": ["Movies"], "min_age_hours": 6, "_comment": "mine"}
        c2, _ = apply({"block": "plex", "url": "http://plex:32400", "min_age_hours": "", "token_env": "PLEX_TOKEN"},
                      c)
        self.assertEqual(c2["plex"], {"url": "http://plex:32400", "sections": ["Movies"], "_comment": "mine",
                                      "token_env": "PLEX_TOKEN"})

    def test_fields_not_sent_stay(self):
        c = cfg()
        c["tautulli"] = {"url": "http://tautulli:8181", "api_key_env": "TAUTULLI_API_KEY", "days": 90}
        c2, what = apply({"block": "tautulli", "recent_days": "30"}, c)
        self.assertEqual(c2["tautulli"]["days"], 90)
        self.assertEqual(c2["tautulli"]["recent_days"], 30)
        self.assertEqual(what, "Tautulli: recent_days")

    def test_nested_policy_fields(self):
        c = cfg()
        c["queue_clean"] = {"strikes": 3, "slow_days": 3, "categories": {"slow": False}, "protected_libraries": ["x"]}
        c2, _ = apply({"block": "queue_clean", "categories.slow": "on", "categories.stalled": "default",
                       "strikes": "4"}, c)
        self.assertEqual(c2["queue_clean"]["categories"], {"slow": True})
        self.assertEqual(c2["queue_clean"]["protected_libraries"], ["x"])
        self.assertEqual(c2["queue_clean"]["strikes"], 4)
        c3, _ = apply({"block": "queue_clean", "categories.slow": "default"}, c2)
        self.assertNotIn("categories", c3["queue_clean"])          # an emptied parent goes too
        c4, _ = apply({"block": "leaving_soon", "efficient_first.enabled": "on",
                       "efficient_first.second_grace_days": "45", "grace_days": "21"}, {"leaving_soon": {}})
        self.assertEqual(c4["leaving_soon"], {"efficient_first": {"enabled": True, "second_grace_days": 45},
                                              "grace_days": 21})
        self.assertNotIn("enabled", c4["leaving_soon"])

    def test_refusals(self):
        c = cfg()
        c.pop("seerr", None)
        bad = [({"block": "nope"}, "no such block"),
               ({"block": "seerr", "api_key_env": "SEERR_API_KEY"}, "an address first"),
               ({"block": "seerr", "url": "ftp://x"}, r"http\(s\) address"),
               ({"block": "seerr", "url": "http://user:pw@seerr:5055"}, "no user name or password"),
               ({"block": "seerr", "url": "http://seerr:5055", "api_key_env": "abc-def"}, "variable name"),
               ({"block": "seerr", "url": "http://seerr:5055", "days": "0"}, "from 1 to 3650"),
               ({"block": "seerr", "url": "http://seerr:5055", "days": "1e3"}, "whole number"),
               ({"block": "qbit", "url": "http://qb:8080", "path_map": "relative = /data"}, "starting with /"),
               ({"block": "qbit", "url": "http://qb:8080", "path_map": "/a/../b = /data"}, "no .."),
               ({"block": "qbit", "url": "http://qb:8080", "path_map": "/a /data"}, "path = path"),
               ({"block": "jellyfin", "url": "http://jf:8096", "watch_history": "yes"}, "on, off or default"),
               ({"block": "leaving_soon", "collection": "x\ny"}, "one line")]
        for f, why in bad:
            with self.subTest(f=f):
                with self.assertRaisesRegex(ValueError, why):
                    S.config_mutation(dict(f, section="integration"), c)
        c["bazarr"] = [{"url": "http://a"}, {"url": "http://b"}]
        with self.assertRaisesRegex(ValueError, "several servers: change each one in its own row"):
            S.config_mutation({"section": "integration", "block": "bazarr", "min_score": "80"}, c)
        c["tautulli"] = {"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY", "days": 30}
        with self.assertRaisesRegex(S.NothingToSave, "Nothing to save"):
            S.config_mutation({"section": "integration", "block": "tautulli", "days": "30"}, c)

    def test_writer_switches_never_editable(self):
        """no field of any form turns a writer on, and a posted switch is ignored (only listed fields are read)"""
        for name, (_, fields) in S.INTEGRATION_EDITORS.items():
            for key, *_ in fields:
                self.assertNotIn((name, key), S.WRITER_SWITCH_KEYS)
                self.assertFalse(key in ("enabled", "apply", "allow_protected") or key.startswith(
                    ("delete", "plex_promote", "mover_pause")), (name, key))
        c = {"leaving_soon": {"grace_days": 14}, "queue_clean": {}}
        c2, _ = apply({"block": "leaving_soon", "grace_days": "20", "enabled": "on", "delete.enabled": "on",
                       "plex_promote.home": "on"}, c)
        self.assertEqual(c2["leaving_soon"], {"grace_days": 20})
        c3, _ = apply({"block": "queue_clean", "strikes": "5", "apply": "on", "allow_protected": "on"}, c)
        self.assertEqual(c3["queue_clean"], {"strikes": 5})
        self.assertEqual(S.SETTINGS_SECTION_TAB["integration"], "integrations")

    def test_render_needs_login_and_lists_every_block(self):
        self.assertIn("Set a password first", S.render_config_tab("integrations", {}, None))
        html = S.render_config_tab("integrations", {"blocks": {"bazarr": [{"url": "x"}]}}, "password") + \
            S.render_config_tab("rules", {}, "password")                     # Queue cleaning, Leaving Soon: Rules
        for name in S.INTEGRATION_ORDER:
            self.assertIn(S.INTEGRATION_EDITORS[name][0].split(" (")[0].replace("'", "&#x27;"), html)
        self.assertIn("Several Bazarr servers: each row is one", html)
        assert_scripts_ok(self, html)


class EditorsSave(C.ServiceBase):
    def test_save_through_the_model_check(self):
        svc = self.service()
        mutate, what = S.config_mutation({"section": "integration", "block": "seerr", "url": "http://seerr:5055",
                                          "api_key_env": "SEERR_API_KEY", "days": "60"}, svc.cfg)
        self.assertTrue(svc.save_config(mutate, what))
        with open(self.cpath) as fh:
            saved = json.load(fh)
        self.assertEqual(saved["seerr"]["days"], 60)
        self.assertTrue(os.listdir(os.path.join(svc.state_dir, "config-backups")))


class NativeTargets(unittest.TestCase):
    def setUp(self):
        # made-up values in the shapes the page checks; none is a real token (secret scanning flagged the old
        # Telegram example token copied from its docs)
        self.env = mock.patch.dict(os.environ, {"GOTIFY_URL": "http://gotify.invalid:80/",
                                                "GOTIFY_TOKEN": "fake-gotify-token", "PO_TOKEN": "fakepushoverapptoken0000000000",
                                                "PO_USER": "fakepushoveruserkey00000000000",
                                                "TG_TOKEN": "1:" + "FAKE_TEST_TOKEN_" * 2,
                                                "SLACK_URL": "https://hooks.slack.invalid/services/T/B/x"})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def body(self, req):
        return json.loads(req.data.decode())

    def test_gotify(self):
        t = {"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "GOTIFY_TOKEN"}
        u = S.target_url(t)
        r = S.target_request(t, u, "Optimizearr: x", "body", "high", "k", "http://page:8484")
        self.assertEqual(r.full_url, "http://gotify.invalid:80/message")
        self.assertEqual(r.get_header("X-gotify-key"), "fake-gotify-token")
        self.assertNotIn("fake-gotify-token", r.full_url)
        b = self.body(r)
        self.assertEqual((b["title"], b["message"], b["priority"]), ("Optimizearr: x", "body", 8))
        self.assertEqual(b["extras"]["client::notification"]["click"]["url"], "http://page:8484/")

    def test_pushover(self):
        t = {"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_USER"}
        self.assertEqual(S.target_url(t), S.PUSHOVER_URL)
        b = self.body(S.target_request(t, S.target_url(t), "T", "m" * 2000, "low"))
        self.assertEqual((b["token"], b["user"], b["priority"]), (os.environ["PO_TOKEN"], os.environ["PO_USER"], -1))
        self.assertEqual(len(b["message"]), 1024)
        self.assertIsNone(S.target_url({"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_UNSET"}))

    def test_telegram(self):
        t = {"type": "telegram", "token_env": "TG_TOKEN", "chat_id": "-100123"}
        u = S.target_url(t)
        self.assertEqual(u, "https://api.telegram.org/bot" + os.environ["TG_TOKEN"] + "/sendMessage")
        self.assertNotIn(os.environ["TG_TOKEN"], T.redact(f"failed: {u}"))       # the URL is a secret
        b = self.body(S.target_request(t, u, "T", "[x](http://e) *b*", "low"))
        self.assertEqual(b["chat_id"], "-100123")
        self.assertNotIn("parse_mode", b)
        self.assertEqual(b["link_preview_options"], {"is_disabled": True})   # Bot API 7.0 renamed it (1.1.6)
        self.assertNotIn("disable_web_page_preview", b)
        self.assertIsNone(S.target_url(dict(t, chat_id="bad id")))
        with mock.patch.dict(os.environ, {"TG_TOKEN": "not-a-token"}):
            self.assertIsNone(S.target_url(t))

    def test_only_a_high_alert_makes_a_sound(self):
        """1.1.6: a low alert, the digest and "fixed" rang on Gotify's app, Telegram and Discord"""
        os.environ["DC_URL"] = "https://discord.invalid/api/webhooks/x"
        self.addCleanup(os.environ.pop, "DC_URL", None)
        os.environ["NT_URL"] = "https://ntfy.invalid/x"
        self.addCleanup(os.environ.pop, "NT_URL", None)

        def req(t, level):
            return S.target_request(t, S.target_url(t), "T", "b", level)
        tg = {"type": "telegram", "token_env": "TG_TOKEN", "chat_id": "1"}
        go = {"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "GOTIFY_TOKEN"}
        po = {"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_USER"}
        dc = {"type": "discord", "url_env": "DC_URL"}
        for level, quiet in (("high", False), ("low", True), ("resolved", True), ("digest", True)):
            with self.subTest(level=level):
                self.assertEqual(self.body(req(tg, level)).get("disable_notification", False), quiet)
                self.assertEqual(self.body(req(go, level))["priority"] < 4, quiet)
                self.assertEqual(self.body(req(po, level))["priority"] < 0, quiet)
                self.assertEqual(bool(self.body(req(dc, level))["flags"] & 4096), quiet)
                self.assertEqual(self.body(req(dc, level))["flags"] & 4, 4)               # links never unfurl
                self.assertEqual(bool(self.body(req(dict(dc, embeds=True), level)).get("flags", 0) & 4096), quiet)
                self.assertEqual(req({"type": "ntfy", "url_env": "NT_URL"}, level).get_header("Priority") in ("1", "2"), quiet)

    def test_slack_escapes(self):
        t = {"type": "slack", "url_env": "SLACK_URL"}
        b = self.body(S.target_request(t, S.target_url(t), "New <!channel>", "a & <@U1> <http://x|y>", "low"))
        self.assertNotIn("<", b["text"])
        self.assertIn("&lt;!channel&gt;", b["text"])
        self.assertIn("&amp;", b["text"])
        self.assertFalse(b["unfurl_links"])

    def test_add_form(self):
        ok = [({"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "GOTIFY_TOKEN"},
               {"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "GOTIFY_TOKEN"}),
              ({"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_USER"},
               {"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_USER"}),
              ({"type": "telegram", "token_env": "TG_TOKEN", "chat_id": "@my_channel"},
               {"type": "telegram", "token_env": "TG_TOKEN", "chat_id": "@my_channel"}),
              ({"type": "slack", "url_env": "SLACK_URL"}, {"type": "slack", "url_env": "SLACK_URL"}),
              # 1.0.6 R3: a name the type can't do without is made, not asked for
              ({"type": "pushover", "token_env": "PO_TOKEN"},
               {"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PUSHOVER_USER"}),
              ({"type": "gotify", "url_env": "GOTIFY_URL"},
               {"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "GOTIFY_TOKEN"}),
              ({"type": "slack"}, {"type": "slack", "url_env": "SLACK_URL"})]
        for f, want in ok:
            with self.subTest(f=f):
                mutate, _ = S.config_mutation(dict(f, section="notify_add", min_level="low"), {})
                c = {}
                mutate(c)
                self.assertEqual(c["notify"]["targets"], [dict(want, min_level="low")])
        bad = [({"type": "pushover", "url_env": "X_URL", "token_env": "A", "user_env": "B"}, "has none"),
               ({"type": "telegram", "token_env": "TG_TOKEN", "chat_id": "x y"}, "chat id"),
               ({"type": "telegram", "token_env": "TG_TOKEN"}, "chat id"),
               ({"type": "slack", "url_env": "SLACK_URL", "token_env": "T"}, "Token variable: for a"),
               ({"type": "slack", "url_env": "SLACK_URL", "chat_id": "1"}, "telegram target only"),
               ({"type": "ntfy", "url_env": "NTFY_URL", "user_env": "U"}, "Pushover target only"),
               ({"type": "pushover", "token_env": "SAME", "user_env": "SAME"}, "already uses")]
        for f, why in bad:
            with self.subTest(f=f):
                with self.assertRaisesRegex(ValueError, why):
                    S.config_mutation(dict(f, section="notify_add", min_level="low"), {})

    def test_user_key_is_a_slot_and_a_secret(self):
        c = {"notify": {"targets": [{"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_USER"}]}}
        envs = {s["env"] for s in T.secret_slots(c)}
        self.assertEqual(envs, {"PO_TOKEN", "PO_USER"})
        S.register_targets(c)
        self.assertNotIn(os.environ["PO_USER"], T.redact("x " + os.environ["PO_USER"]))

    def test_settings_rows(self):
        html = S.render_config_tab("notifications", {"notify": {"targets": [
            {"type": "telegram", "token_env": "TG_TOKEN", "chat_id": "1"}]}, "target_saved": [{"token_env": True}]},
            "password")
        self.assertIn("telegram&#x27;s own address", html)
        self.assertIn("<div title='TG_TOKEN'>Token: ", html)      # 1.0.6 R3: the name on hover only
        for k in ("gotify", "pushover", "telegram", "slack"):
            self.assertIn(f"<option value={k}>", html)


class TestSendNative(C.ServiceBase):
    def test_send_test_says_what_is_missing(self):
        self.cfg["notify"] = {"targets": [{"type": "pushover", "token_env": "PO_T_MISSING",
                                           "user_env": "PO_U_MISSING"}]}
        svc = self.service()
        with self.assertRaisesRegex(ValueError, "PO_T_MISSING, PO_U_MISSING"):
            svc.test_notify(0)


if __name__ == "__main__":
    unittest.main()
