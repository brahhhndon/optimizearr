"""One key variable, one consumer, and Settings saves that can't undo each other:
- a variable a key, token or password is read from is named by one library, one app block or one notification target
  (Integrations cards, the setup wizard, Add a notification target, the Keys gate), with the same words and a hint
  that is always a variable the owner can use; a config that already has two libraries on one variable keeps them;
- a notification target's saved value is bound to that target (a 1.0.2 value bound to "" keeps working);
- Stop checking… and Add a library follow Remove…'s rule for a name another setting still holds;
- a Settings form says which config and staged edits it was drawn from: a stale one is refused, never undoing another
  tab's save or a staged change; the checks run again on the file under the lock (no HTTP 500);
- Read only → Managed is staged whatever tab or next the request names;
- Folders: blank keeps "_" notes, the block is edited in place, bad lines are refused, 50 lines as typed;
- the config file is read as bytes, backed up as those bytes, and refused when it isn't UTF-8;
- a title page's way back keeps a 100-character search in any script.
Offline: a real page server on 127.0.0.1, temp folders, made-up names and values only.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import copy
import html.parser
import json
import os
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

TYPED = "http://10.0.0.5:7879"
SEERR = "http://10.0.0.5:5055"
VALUE = "made-up-value-for-a-test-0001"


def static_cfg():
    return {"connection": {"method": "static"},
            "instances": {"radarr": {"app": "radarr", "mode": "tiered", "url": "http://10.0.0.5:7878",
                                     "api_key_env": "RADARR_API_KEY"}},
            "prowlarr": {"url": "http://10.0.0.5:9696", "api_key_env": "PROWLARR_API_KEY"},
            "sab": {"url": "http://10.0.0.5:8080", "api_key_env": "SAB_API_KEY"}}


class FormFields(html.parser.HTMLParser):
    """every form's (name, value) pairs, as a browser would send them (no button)"""
    def __init__(self):
        super().__init__()
        self.forms, self.cur, self.sel, self.ta = [], None, None, None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "form":
            self.cur = []
            self.forms.append(self.cur)
        if self.cur is None:
            return
        if tag == "input" and a.get("name"):
            t = (a.get("type") or "text").lower()
            if t in ("checkbox", "radio"):
                if "checked" in a:
                    self.cur.append((a["name"], a.get("value", "on")))
            elif t not in ("submit", "button"):
                self.cur.append((a["name"], a.get("value") or ""))
        if tag == "select":
            self.sel = [a.get("name"), None, None]
        if tag == "option" and self.sel:
            if self.sel[2] is None:
                self.sel[2] = a.get("value")
            if "selected" in a:
                self.sel[1] = a.get("value")
        if tag == "textarea":
            self.ta = [a.get("name"), ""]

    def handle_data(self, d):
        if self.ta:
            self.ta[1] += d

    def handle_endtag(self, tag):
        if tag == "select" and self.sel and self.cur is not None:
            self.cur.append((self.sel[0], self.sel[1] if self.sel[1] is not None else self.sel[2]))
            self.sel = None
        if tag == "textarea" and self.ta and self.cur is not None:
            self.cur.append((self.ta[0], self.ta[1]))
            self.ta = None
        if tag == "form":
            self.cur = None


def refused(test, fn, *words):
    with test.assertRaises(ValueError) as e:
        fn()
    for w in words:
        test.assertIn(w, str(e.exception))
    return str(e.exception)


class OneConsumer(unittest.TestCase):
    def card(self, cfg, **f):
        return S.config_mutation(dict(f, section="integration"), cfg)

    def test_a_card_refuses_another_apps_or_a_librarys_variable(self):
        for env, who in (("PROWLARR_API_KEY", "the variable of the Prowlarr API key"),
                         ("RADARR_API_KEY", "radarr's key variable"), ("SAB_API_KEY", "SABnzbd API key")):
            with self.subTest(env=env):
                refused(self, lambda: self.card(static_cfg(), block="seerr", url=SEERR, api_key_env=env),
                        f"Seerr (Overseerr, Jellyseerr): {env} is already", who,
                        "leave the field blank for SEERR_API_KEY")
        c = static_cfg()
        m, _ = self.card(c, block="seerr", url=SEERR, api_key_env="SEERR_API_KEY")
        m(c)
        self.assertEqual(c["seerr"]["api_key_env"], "SEERR_API_KEY")

    def test_a_blank_field_whose_default_is_used_gets_a_free_name(self):
        # 1.0.6 R3: the name is made for the owner, so a default another setting uses gives way to the next free one
        # (one variable, one consumer still holds: kids keeps SAB_API_KEY alone)
        c = static_cfg()
        del c["sab"]
        c["instances"]["kids"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "SAB_API_KEY"}
        m, _ = self.card(c, block="sab", url="http://10.0.0.5:8080")
        m(c)
        self.assertEqual(c["sab"]["api_key_env"], "SAB_2_API_KEY")
        self.assertEqual(c["instances"]["kids"]["api_key_env"], "SAB_API_KEY")
        # a name typed by hand that another setting uses is still refused in words
        del c["sab"]
        refused(self, lambda: self.card(c, block="sab", url="http://10.0.0.5:8080", api_key_env="SAB_API_KEY"),
                "SAB_API_KEY is already", "already kids's key variable")

    def test_a_new_block_counts_its_default_variable_too(self):
        c = static_cfg()
        c["instances"]["kids"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "PLEX_TOKEN"}
        refused(self, lambda: self.card(c, block="plex", url="http://10.0.0.5:32400"), "PLEX_TOKEN is already")

    def test_the_blocks_own_fields_and_unchanged_fields_dont_count(self):
        c = static_cfg()
        c["qbit"] = {"url": "http://10.0.0.5:8081", "api_key_env": "QBIT_KEY"}
        m, _ = self.card(c, block="qbit", user_env="QBIT_USER")        # qBittorrent's own trio: one block (its
        m(c)                                                           # key variable unchanged doesn't count)
        # an existing config whose two libraries already share a variable: other saves still go ahead
        c["instances"]["kids"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "RADARR_API_KEY"}
        m, _ = self.card(c, block="sab", days="5")
        m(c)
        m, _ = S.config_mutation({"section": "general", "url_kids": "http://10.0.0.5:7880"}, c)
        m(c)
        self.assertEqual(c["instances"]["kids"]["url"], "http://10.0.0.5:7880")

    def test_a_user_name_and_a_key_of_two_consumers_never_share_a_variable(self):
        c = static_cfg()
        for block, f in (("transmission", {"url": "http://10.0.0.5:9091", "user_env": "PROWLARR_API_KEY"}),
                         ("qbit", {"url": "http://10.0.0.5:8081", "user_env": "SAB_API_KEY"}),
                         ("nzbget", {"url": "http://10.0.0.5:6789", "pass_env": "RADARR_API_KEY"})):
            with self.subTest(block=block):
                refused(self, lambda: self.card(c, block=block, **f), "is already")
        # so no row on Keys holds a user name and a key of different services
        for s_ in T.secret_slots(c):
            others = [x for x in T.secret_slots(c) if x["env"] == s_["env"] and x["kind"] != s_["kind"]]
            self.assertEqual(others, [])

    def test_the_wizards_several_servers_refuse_a_used_variable(self):
        c = static_cfg()
        c["instances"]["kids"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "BAZARR2_API_KEY"}
        refused(self, lambda: S.config_mutation({"section": "integration_many", "block": "bazarr",
                                                 "url~0": "http://10.0.0.5:6767", "url~1": "http://10.0.0.5:6768"}, c),
                "its key goes in BAZARR2_API_KEY", "kids's key variable")

    def test_the_hint_is_always_a_variable_that_can_be_used(self):
        c = static_cfg()
        c["instances"]["4k"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "RADARR_API_KEY"}
        msg = S.key_env_taken(c, "RADARR_API_KEY", "4k2")
        pick = msg.rsplit("such as ", 1)[1].rstrip(")")
        self.assertTrue(S.env_name_ok(pick), pick)
        self.assertIsNone(T.key_env_user(c, pick))
        c["instances"]["kids"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "KIDS_API_KEY"}
        c["instances"]["kids2"] = {"app": "radarr", "mode": "protect", "url": TYPED, "api_key_env": "KIDS_2_API_KEY"}
        self.assertIn("such as KIDS_3_API_KEY", S.key_env_taken(c, "KIDS_API_KEY", "kids"))
        long_ = S.key_env_taken(c, "RADARR_API_KEY", "a" * 70)
        self.assertTrue(S.env_name_ok(long_.rsplit("such as ", 1)[1].rstrip(")")))
        self.assertIn("leave the field blank for KIDS9_API_KEY", S.key_env_taken(c, "KIDS_API_KEY", "kids9"))


class Wizard(unittest.TestCase):
    def test_add_by_hand_refuses_an_app_the_draft_sets_up(self):
        c = static_cfg()
        del c["sab"]
        refused(self, lambda: S.wizard_add_hand({"new_name": "kids", "new_app": "radarr", "new_url": TYPED,
                                                 "new_key_env": "SAB_API_KEY"}, {"apps": {"sab": "http://10.0.0.5:8080"}},
                                                c), "SAB_API_KEY is already the variable of the SABnzbd API key")
        d = S.wizard_add_hand({"new_name": "kids", "new_app": "radarr", "new_url": TYPED, "new_key_env": "SAB_API_KEY"},
                              {}, c)                                  # no SABnzbd anywhere yet: fine
        self.assertEqual(d["manual"][0]["env"], "SAB_API_KEY")

    def test_preview_refuses_a_hand_added_library_and_an_app_on_one_variable(self):
        c = static_cfg()
        del c["sab"]
        d = S.wizard_add_hand({"new_name": "kids", "new_app": "radarr", "new_url": TYPED, "new_key_env": "SAB_API_KEY"},
                              {}, c)
        d["apps"] = {"sab": "http://10.0.0.5:8080"}                  # step 5, later: SABnzbd, its variable by default
        _new, _forms, err = S.wizard_preview(d, c)
        self.assertIsNotNone(err)
        self.assertEqual(err.step, 2)
        self.assertIn("kids: SAB_API_KEY is already the variable of the SABnzbd API key", err)
        d["apps"] = {"seerr": SEERR}
        self.assertIsNone(S.wizard_preview(d, c)[2])

    def test_wizard_clean_drops_a_stale_hand_added_library(self):
        c = static_cfg()
        raw = {"draft": {"manual": [{"name": "a", "app": "radarr", "url": TYPED, "env": "A_API_KEY"},
                                    {"name": "b", "app": "radarr", "url": TYPED, "env": "A_API_KEY"},
                                    {"name": "p", "app": "radarr", "url": TYPED, "env": "PROWLARR_API_KEY"}]}}
        self.assertEqual([m["name"] for m in S.wizard_clean(raw)["draft"]["manual"]], ["a", "p"])
        self.assertEqual([m["name"] for m in S.wizard_clean(raw, c)["draft"]["manual"]], ["a"])


class PageKeys(SCF.Base):
    def static(self):
        def m(c):
            c.setdefault("connection", {})["method"] = "static"
            c["prowlarr"] = {"url": "http://prowlarr:9696", "api_key_env": "PROWLARR_API_KEY"}
            for n, i in (c.get("instances") or {}).items():
                if isinstance(i, dict):
                    i.setdefault("url", f"http://{n}:7878")
                    i.setdefault("api_key_env", n.upper().replace("-", "_") + "_API_KEY")
        self.svc.save_config(m, "test setup")

    def store(self):
        return self.svc._store()

    def location_words(self, h):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        return str(self.svc.flash.get((q.get("error") or q.get("msg") or [""])[0], ""))

    def test_seerr_card_over_http_is_refused_and_prowlarrs_key_stays(self):
        self.static()
        self.svc.save_key("PROWLARR_API_KEY", VALUE)
        code, _, h = self.save({"section": "integration", "block": "seerr", "url": SEERR,
                                "api_key_env": "PROWLARR_API_KEY"})
        self.assertEqual(code, 303)
        self.assertIn("PROWLARR_API_KEY is already the variable of the Prowlarr API key", self.location_words(h))
        self.assertNotIn("seerr", self.file())
        self.assertEqual(T.saved_key_state(self.svc.cfg, self.store(), "PROWLARR_API_KEY"), "saved")

    def test_the_wizards_step_5_never_takes_a_hand_added_librarys_variable(self):
        self.static()
        d = {"manual": [{"name": "rh", "app": "radarr", "url": TYPED, "env": "SEERR_API_KEY"}], "started": True,
             "apps": {"seerr": SEERR}}
        self.assertEqual([r for r in self.svc.wizard_app_slots(d) if r["env"] == "SEERR_API_KEY"], [])
        refused(self, lambda: self.svc.wizard_app_key("SEERR_API_KEY", VALUE, d), "added by hand on step 2")
        self.assertNotIn("SEERR_API_KEY", self.store().get("keys") or {})

    def test_save_key_refuses_a_hand_added_librarys_variable_the_config_uses(self):
        self.static()
        self.svc.save_key("PROWLARR_API_KEY", VALUE)
        man = {"name": "rh", "app": "radarr", "url": TYPED, "env": "PROWLARR_API_KEY"}     # a draft from before
        refused(self, lambda: self.svc.save_key("PROWLARR_API_KEY", "another-made-up-value-02", manual=man),
                "PROWLARR_API_KEY is already the variable of the Prowlarr API key")
        e = self.store()["keys"]["PROWLARR_API_KEY"]
        self.assertEqual(e["value"], VALUE)
        self.assertEqual(T.saved_key_state(self.svc.cfg, self.store(), "PROWLARR_API_KEY"), "saved")
        # wizard_load drops that row from a stale draft
        self.svc.wizard_store({"draft": {"manual": [man], "started": True}, "step": 2})
        self.assertNotIn("manual", self.svc.wizard_load()["draft"])

    def test_notify_targets_one_variable_each_and_bound_to_their_target(self):
        self.static()
        code, _, h = self.save({"section": "notify_add", "type": "ntfy", "url_env": "NTFY_URL",
                                "token_env": "NTFY_TOKEN"})
        self.assertEqual(code, 303)
        self.svc.save_key("NTFY_URL", "https://ntfy.example/made-up-topic")
        self.svc.save_key("NTFY_TOKEN", "tk_" + "n" * 29)
        self.assertEqual(self.store()["keys"]["NTFY_TOKEN"]["urls"], ["notify:ntfy:NTFY_URL"])
        for form, words in (({"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "NTFY_TOKEN"},
                             "NTFY_TOKEN is already the token variable of a notification target (ntfy)"),
                            ({"type": "ntfy", "url_env": "NTFY2_URL", "token_env": "PROWLARR_API_KEY"},
                             "PROWLARR_API_KEY is already the variable of the Prowlarr API key"),
                            ({"type": "discord", "url_env": "RADARR_API_KEY"}, "radarr's key variable")):
            with self.subTest(form=form):
                before = self.file().get("notify")
                code, _, h = self.save(dict(form, section="notify_add"))
                self.assertIn(words, self.location_words(h))
                self.assertEqual(self.file().get("notify"), before)
        # a second target naming the variable by hand: the saved token is not sent there
        c = self.file()
        c["notify"]["targets"].append({"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "NTFY_TOKEN"})
        self.assertEqual(T.saved_key_state(c, self.store(), "NTFY_TOKEN"), "moved")
        # the Keys table shows the target, not a made-up address
        self.assertNotIn("notify:ntfy", self.req("GET", "/settings", self.ck)[1].decode())

    def test_a_notify_value_saved_by_1_0_2_keeps_working(self):
        c = {"notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL", "token_env": "NTFY_TOKEN"}]}}
        store = {"keys": {"NTFY_TOKEN": {"value": VALUE, "urls": [""]}, "NTFY_URL": {"value": VALUE, "urls": [""]}}}
        for env in ("NTFY_TOKEN", "NTFY_URL"):
            self.assertEqual(T.saved_key_state(c, store, env, environ={}), "saved")
        c["notify"]["targets"].append({"type": "gotify", "url_env": "GOTIFY_URL", "token_env": "NTFY_TOKEN"})
        self.assertEqual(T.saved_key_state(c, store, "NTFY_TOKEN", environ={}), "moved")
        self.assertEqual(T.saved_key_state(c, store, "NTFY_URL", environ={}), "saved")
        # an arr's key bound to "" is not taken for its address
        self.assertEqual(T.saved_key_state({"connection": {"method": "static"}, "instances": {"r": {
            "app": "radarr", "url": "http://r:1", "api_key_env": "R_API_KEY"}}},
            {"keys": {"R_API_KEY": {"value": VALUE, "urls": [""]}}}, "R_API_KEY", environ={}), "moved")


class StopCheckingAndAdd(SCF.Base):
    def setup_ref(self, ref, in_memory_too=True):
        c = self.file()
        c["instances"]["radarr-archive"]["archived"] = True
        ref(c)
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh, indent=2)
        if in_memory_too:
            self.svc._maybe_reload(self.svc.clock(), force=True)
        orig = self.svc.report
        self.svc.report = lambda k, *a, **kw: {"archived": {"radarr-archive": {"down": True}}} if k == "fleet" \
            else orig(k, *a, **kw)

    def test_stop_checking_is_refused_like_remove_while_a_setting_names_the_library(self):
        def ref(c):
            c.setdefault("sweep", {})["protected_libraries"] = ["radarr-archive"]
        self.setup_ref(ref)
        want = refused(self, lambda: S.instance_remove_mutation({"instance": "radarr-archive"}, self.svc.cfg),
                       "radarr-archive is still named in the upgrade search's Read only libraries")
        got = refused(self, lambda: self.svc.stop_checking("radarr-archive"))
        self.assertEqual(got, want)
        self.assertIn("radarr-archive", self.file()["instances"])

    def test_stop_checking_checks_the_file_under_the_lock(self):
        self.setup_ref(lambda c: None)
        c = self.file()                                       # a hand edit the service hasn't read yet
        c["queue_clean"] = {"protected_libraries": ["radarr-archive"]}
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh, indent=2)
        refused(self, lambda: self.svc.stop_checking("radarr-archive"), "Queue cleaning's protected libraries")
        self.assertIn("radarr-archive", self.file()["instances"])

    def test_add_a_library_refuses_a_name_a_setting_still_holds(self):
        c = self.file()
        c["leaving_soon"] = {"libraries": {"radarr-new": {"section": "Movies"}}}
        refused(self, lambda: S.instance_add_mutation({"new_name": "radarr-new", "new_app": "radarr",
                                                       "new_url": "http://new-box:7878"}, c),
                "radarr-new is still named in Leaving Soon's libraries", "then add it here")


class SettingsSaves(SCF.Base):
    def form_fields(self, tab="libraries"):
        """the Libraries form's fields as a browser sends them (drawn now)"""
        body = self.req("GET", f"/settings?tab={tab}", self.ck)[1].decode()
        p = FormFields()
        p.feed(body)
        f = next(x for x in p.forms if ("section", "general") in x and ("tab", "libraries") in x)
        return dict(f), body

    def flash(self, h):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        return str(self.svc.flash.get((q.get("error") or q.get("msg") or [""])[0], ""))

    def raw(self):
        with open(self.svc.config_path, "rb") as fh:
            return fh.read()

    def test_every_settings_form_carries_the_stamp(self):
        for tab in ("libraries", "general", "integrations", "rules", "schedule", "notifications"):
            body = self.req("GET", f"/settings?tab={tab}", self.ck)[1].decode()
            forms = S._CONFIG_FORM_RX.findall(body)
            self.assertTrue(forms, tab)
            for f in forms:
                self.assertIn(f"name=cfg_stamp value='{self.svc.drawn_stamp()}'", f)

    def test_a_stale_tab_is_refused_and_undoes_nothing(self):
        a, _ = self.form_fields()
        b, _ = self.form_fields()
        self.assertEqual(a["cfg_stamp"], b["cfg_stamp"])
        code, _, h = self.save(dict(b, **{"url_sonarr": "http://sonarr2:8989"}))
        self.assertEqual(self.file()["instances"]["sonarr"]["url"], "http://sonarr2:8989")
        before = self.raw()
        code, _, h = self.save(dict(a, **{"url_radarr": "http://radarr2:7878"}))
        self.assertEqual(code, 303)
        self.assertIn(S.STALE_SETTINGS, self.flash(h))
        self.assertEqual(self.raw(), before)
        fresh, _ = self.form_fields()                     # drawn again: saves
        code, _, h = self.save(dict(fresh, **{"url_radarr": "http://radarr2:7878"}))
        self.assertEqual(self.file()["instances"]["radarr"]["url"], "http://radarr2:7878")
        self.assertEqual(self.file()["instances"]["sonarr"]["url"], "http://sonarr2:8989")

    def test_a_form_drawn_before_a_staged_change_never_takes_it_out(self):
        a, _ = self.form_fields()
        self.save({"section": "general", "tab": "libraries", "mode_radarr-archive": "tiered:standard"})
        staged = self.svc.pending_edits()
        self.assertTrue(staged)
        code, _, h = self.save(dict(a, **{"url_radarr": "http://radarr9:7878"}))
        self.assertIn(S.STALE_SETTINGS, self.flash(h))
        self.assertEqual(self.svc.pending_edits(), staged)
        # a post with no stamp (a script) saves the address but never unstages the pick it didn't draw
        code, _, h = self.save({"section": "general", "tab": "libraries", "mode_radarr-archive": "protect",
                                "url_radarr": "http://radarr9:7878"})
        self.assertEqual(self.file()["instances"]["radarr"]["url"], "http://radarr9:7878")
        self.assertEqual(self.svc.pending_edits(), staged)
        # a form drawn with the pick on it may take it out
        f, _ = self.form_fields()
        code, _, h = self.save(dict(f, **{"mode_radarr-archive": "protect"}))
        self.assertEqual(self.svc.pending_edits(), [])

    def test_a_managed_pick_is_staged_whatever_the_request_names(self):
        for extra in ({}, {"tab": "general"}, {"tab": "libraries", "next": "wizard"}):
            with self.subTest(extra=extra):
                code, _, h = self.save(dict({"section": "general", "mode_radarr-archive": "tiered:standard"}, **extra))
                self.assertEqual(self.file()["instances"]["radarr-archive"]["mode"], "protect")
                self.assertEqual([e["instance"] for e in self.svc.pending_edits()], ["radarr-archive"])
                self.svc.stage({"kind": "mode", "instance": "radarr-archive", "mode": None, "ladder": None})

    def test_a_library_taken_out_by_hand_is_refused_in_words(self):
        c = self.file()
        c["instances"].pop("sonarr-kids")
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh, indent=2)
        before = self.raw()
        for form in ({"vkshown~sonarr-kids": "1", "vk~sonarr-kids~0": "Keep"}, {"url_sonarr-kids": "http://x:1"}):
            with self.subTest(form=form):
                code, _, h = self.save(dict(form, section="general", tab="libraries"))
                self.assertEqual(code, 303)
                self.assertIn("sonarr-kids is not in the config any more", self.flash(h))
                self.assertEqual(self.raw(), before)

    def test_checks_run_on_the_file_under_the_lock(self):
        c = self.file()                                   # made Read only by hand, not read by the service yet
        c["instances"]["sonarr-kids"]["mode"] = "protect"
        c["instances"]["sonarr-kids"].pop("ladder", None)
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh, indent=2)
        code, _, h = self.save({"section": "general", "tab": "libraries", "vkshown~sonarr-kids": "1",
                                "vk~sonarr-kids~0": "Keep", "vk~sonarr-kids~1": "Efficient"})
        self.assertIn("for a Managed library only", self.flash(h))
        self.assertNotIn("variants", self.file()["instances"]["sonarr-kids"].get("features") or {})

    def test_save_config_refuses_a_changed_file_and_a_shape_it_cant_apply(self):
        st = self.svc.file_stamp()
        with open(self.svc.config_path, "a") as fh:
            fh.write("\n")
        refused(self, lambda: self.svc.save_config(lambda c: c.__setitem__("_x", 1), "t", expect_stamp=st),
                S.STALE_SETTINGS)
        refused(self, lambda: self.svc.save_config(lambda c: c["instances"]["nosuch"].__setitem__("url", "x"), "t"),
                S.STALE_SETTINGS)

    def test_a_linked_config_stays_a_link(self):
        """a config kept in a Git folder: a save and Apply's copy write the file behind the link, or refuse in words"""
        p = self.svc.config_path
        repo = os.path.join(os.path.dirname(p), "repo")
        os.makedirs(repo)
        real = os.path.join(repo, "instances.json")
        os.rename(p, real)
        os.symlink(real, p)
        self.svc.save_config(lambda c: c["instances"]["radarr"].__setitem__("url", "http://r2:7878"), "t")
        self.assertTrue(os.path.islink(p))
        with open(real, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(json.loads(text)["instances"]["radarr"]["url"], "http://r2:7878")
        # Apply's copy: a staged file, written in the same layout, so a Git diff shows the change only
        staged = os.path.join(repo, "staged.json")
        self.svc._write_json(staged, json.loads(text))
        self.svc._replace_file(staged, p)
        self.assertTrue(os.path.islink(p))
        with open(real, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), text)
        with mock.patch.object(S.os, "geteuid", return_value=os.getuid() + 1):          # another user's file
            refused(self, lambda: self.svc.save_config(lambda c: c.__setitem__("_x", 1), "t"), "is a link to")
            with self.assertRaises(OSError):
                self.svc._replace_file(staged, p)
        with open(real, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), text)

    def test_applys_copy_is_on_the_disk_before_it_takes_the_old_ones_place(self):
        """1.3.0 (S9-7)"""
        p, did = self.svc.config_path, []
        staged = os.path.join(os.path.dirname(p), "staged.json")
        self.svc._write_json(staged, {"a": 1})
        fsync, replace = os.fsync, os.replace
        with mock.patch.object(S.os, "fsync", lambda fd: (did.append(("flush", os.fstat(fd).st_ino)), fsync(fd))[1]), \
                mock.patch.object(S.os, "replace", lambda a, b: (did.append(("rename", os.stat(a).st_ino)), replace(a, b))[1]):
            self.svc._replace_file(staged, p)
        ino = os.stat(p).st_ino
        self.assertEqual(did, [("flush", ino), ("rename", ino)])

    def test_the_file_is_read_as_bytes_and_must_be_utf8(self):
        good = self.raw().replace(b'"schema":', b'"_c": "caf\xc3\xa9",   "schema":', 1)
        with open(self.svc.config_path, "wb") as fh:
            fh.write(good)
        b = self.svc.save_config(lambda c: c["instances"]["radarr"].__setitem__("url", "http://r2:7878"), "t")
        with open(os.path.join(self.svc.state_dir, "config-backups", b), "rb") as fh:
            self.assertEqual(fh.read(), good)                 # the backup is the old file's exact bytes
        bad = self.raw().replace(b'"schema":', b'"_c": "caf\xff", "schema":', 1)
        with open(self.svc.config_path, "wb") as fh:
            fh.write(bad)
        n = len(self.svc.config_backups())
        refused(self, lambda: self.svc.save_config(lambda c: c.__setitem__("_y", 1), "t"), "fix the file by hand")
        self.assertEqual(self.raw(), bad)
        self.assertEqual(len(self.svc.config_backups()), n)


class Folders(unittest.TestCase):
    def run_(self, text, cfg):
        m, what = S.storage_folders_mutation({"storage_path_map": text}, cfg)
        c = copy.deepcopy(cfg)
        m(c)
        return c

    def test_bad_lines_are_refused(self):
        for text in ("/a\x7f = /b", "/a/./b = /c", "/a = /b/.", "/a = /b = /c", "/a = /b\n/a = /c",
                     "\n".join(f"/a{i} = /b" for i in range(51)), "\n".join("/a = /b" for _ in range(60))):
            with self.subTest(text=text[:20]):
                self.assertRaises(ValueError, S.storage_folders_mutation, {"storage_path_map": text}, {})
        self.assertEqual(self.run_("/a = /b\n\n/c = /d", {})["storage"]["path_map"], {"/a": "/b", "/c": "/d"})

    def test_blank_keeps_the_notes_and_takes_only_the_folders(self):
        c = self.run_("", {"storage": {"_note": "keep me", "path_map": {"/a": "/b"}}})
        self.assertEqual(c["storage"], {"_note": "keep me"})
        self.assertEqual(T.storage_conf_errors(c), [])
        self.assertIsNone(T._storage_conf(type("M", (), {"c": c})()))
        self.assertNotIn("storage", self.run_("", {"storage": {"path_map": {"_n": "x", "/a": "/b"}}}))
        self.assertRaises(ValueError, S.storage_folders_mutation, {"storage_path_map": ""},
                          {"storage": {"path_map": {"/a": "/b"}, "max_files": 5}})

    def test_the_block_is_edited_in_place_in_its_order(self):
        cfg = {"storage": {"max_files": 5, "path_map": {"/z": "/1", "_c": "n", "/a": "/2"}, "video_ext": [".mkv"]}}
        m, _ = S.storage_folders_mutation({"storage_path_map": "/z = /1\n/a = /3"}, cfg)
        live = copy.deepcopy(cfg)
        live["storage"]["_added_by_hand"] = 1               # the file as it is under the lock
        m(live)
        self.assertEqual(list(live["storage"]), ["max_files", "path_map", "video_ext", "_added_by_hand"])
        self.assertEqual(list(live["storage"]["path_map"].items()), [("_c", "n"), ("/z", "/1"), ("/a", "/3")])


class BackRegexes(unittest.TestCase):
    def test_the_worst_search_keeps_every_way_back(self):
        q = S.filter_q("\U0001F600" * 100)
        self.assertEqual(len(urllib.parse.quote(q)), 1200)
        backs = [S.queue_back_base({"q": q, "lib": "radarr_4k", "kind": "needs_you", "proto": "torrent"}),
                 S.page_url("/mismatches", q=q, lib="radarr_4k", kind="name_lacks_group"),
                 S.page_url("/mismatches", q=q, lib="radarr_4k", kind="name_lacks_group", sort="title", dir="desc",
                            open="radarr_4k") + "#s-mm-radarr_4k-abcdef"]
        with S.url_keep(("/fix",), lib="radarr_4k_hdr_long_name", q=q):
            backs.append(S.page_url("/fix", tab="problems"))
            hide = S.page_url("/fix", area="drift", ignored=1, sort="library", dir="desc", page=9999)
        for b in backs:
            with self.subTest(b=b[:30]):
                self.assertNotIn(b, ("/queue", "/mismatches", "/fix"))
                self.assertEqual(S.act_back(b), b)
        self.assertEqual(S.hide_back(hide), hide)
        # a title page opened from the filtered Queue comes back to it
        self.assertEqual(S.title_back(referer="http://h:8080" + backs[0], host="h:8080"), (backs[0], "Queue"))
        self.assertTrue(S._BACK_QUERY_RX.pattern.endswith("\\Z"))
        self.assertEqual(S.title_back(referer="http://h:8080/queue?q=" + "a" * 1500, host="h:8080"), ("/queue", "Queue"))


if __name__ == "__main__":
    unittest.main()
