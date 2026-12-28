"""Which settings hold a library's name, and what the page does about it:
- config_refs reads only the fields that name libraries (protected lists, Leaving Soon's libraries, Bazarr's,
  sub-audit's, the deleted file check's, the app check's skip list and 4K pairs, a media server's sections object,
  watch-audit's rules): a qBittorrent category, a Plex section or fleet.baseline's app key that happens to equal a
  library's name no longer blocks Remove…, Stop checking… or Add a library;
- Apps offers Stop checking… only when its press passes: a library another setting names gets that setting, linked;
- qBittorrent's user name or password may not be read from its own API key's variable;
- the setup wizard's step 2 says which hand-added library it took out for a key-variable clash, and why;
- Settings and the wizard read a hand edit of the config at once, so their forms aren't refused for a tick, and a
  tab drawn before the edit still is.
Offline: a real page server on 127.0.0.1, temp folders, made-up names only.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402
import test_key_variables_and_saves as KV  # noqa: E402


def two_libs():
    return {"connection": {"method": "static"},
            "instances": {"radarr": {"app": "radarr", "mode": "tiered", "url": "http://10.0.0.5:7878",
                                     "api_key_env": "RADARR_API_KEY"},
                          "radarr-old": {"app": "radarr", "mode": "protect", "url": "http://10.0.0.6:7878",
                                         "api_key_env": "RADARR_OLD_API_KEY", "archived": True}}}


# every field that names a library, each set to name "radarr-old"
NAMING = (
    ("sweep.protected_libraries", lambda c: c.update(sweep={"protected_libraries": ["radarr-old"]})),
    ("sweep.own_score_under.radarr-old", lambda c: c.update(sweep={"own_score_under": {"radarr-old": 1600}})),
    ("import_check.library_language.radarr-old",
     lambda c: c.update(import_check={"library_language": {"radarr-old": "German"}})),
    ("queue_clean.protected_libraries", lambda c: c.update(queue_clean={"protected_libraries": ["radarr-old"]})),
    ("quality_repair.rename_only_libraries",
     lambda c: c.update(quality_repair={"rename_only_libraries": ["radarr-old"]})),
    ("leaving_soon.libraries.radarr-old",
     lambda c: c.update(leaving_soon={"libraries": {"radarr-old": {"section": "Movies"}}})),
    ("watch_audit.variant_rules[0].libraries",
     lambda c: c.update(watch_audit={"variant_rules": [{"libraries": ["radarr-old"]}]})),
    ("bazarr.instances", lambda c: c.update(bazarr={"url": "http://b:6767", "instances": ["radarr-old"]})),
    ("bazarr[1].instances", lambda c: c.update(bazarr=[{"name": "a", "instances": ["radarr"]},
                                                       {"name": "b", "instances": ["radarr-old"]}])),
    ("sub_audit.instances.radarr-old", lambda c: c.update(sub_audit={"instances": {"radarr-old": ["English"]}})),
    ("sub_audit.skip_instances", lambda c: c.update(sub_audit={"skip_instances": ["radarr-old"]})),
    ("detect_deletions.instances", lambda c: c.update(detect_deletions={"instances": ["radarr-old"]})),
    ("fleet.skip", lambda c: c.update(fleet={"skip": ["radarr-old"]})),
    ("fleet.pairs.radarr-old", lambda c: c.update(fleet={"pairs": {"radarr-old": "radarr"}})),
    ("fleet.pairs.radarr-4k", lambda c: c.update(fleet={"pairs": {"radarr-4k": "radarr-old"}})),
    ("plex.sections.Movies", lambda c: c.update(plex={"url": "http://p:32400", "sections": {"Movies": ["radarr-old"]}})),
    ("jellyfin.sections.Films", lambda c: c.update(jellyfin={"url": "http://j:8096",
                                                             "sections": {"Films": ["radarr-old"]}})),
    ("emby.sections.Films", lambda c: c.update(emby={"url": "http://e:8096", "sections": {"Films": ["radarr-old"]}})),
)

# strings and keys equal to the name that aren't library references
NOT_NAMING = {
    "qbit_writes": {"category_moves": {"rules": [{"from": "radarr-old", "to": "radarr-seeding"},
                                                 {"from": "x", "to": "radarr-old"}]}},
    "plex": {"url": "http://p:32400", "sections": ["radarr-old"]},          # a Plex library of that name
    "jellyfin": {"url": "http://j:8096", "sections": {"radarr-old": None}},  # a section called the same
    "fleet": {"baseline": {"radarr-old": {"rssSyncInterval": 30}}},
    "sweep": {"library_path_map": {"radarr-old": "/x"}, "lanes": ["radarr-old"]},
    "notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL", "only": ["radarr-old"]}]},
    "queue_clean": {"_protected_libraries": ["radarr-old"], "keep_in_client_indexers": ["radarr-old"]},
}


class ConfigRefs(unittest.TestCase):
    def test_each_library_field_is_a_reference(self):
        for path, set_ in NAMING:
            with self.subTest(path=path):
                c = two_libs()
                set_(c)
                self.assertEqual(S.config_refs(c, "radarr-old"), [path])
                why = S.config_refs_refusal(c, "radarr-old")
                self.assertIn("radarr-old is still named in", why)
                words, link = S.config_refs_where(c, "radarr-old")[0]
                self.assertIn(words, why)

    def test_free_strings_equal_to_the_name_are_not(self):
        c = dict(two_libs(), **NOT_NAMING)
        self.assertEqual(S.config_refs(c, "radarr-old"), [])
        self.assertEqual(S.config_refs_refusal(c, "radarr-old"), "")

    def test_a_qbit_category_named_like_the_library_no_longer_blocks(self):
        c = two_libs()
        c["qbit_writes"] = {"category_moves": {"rules": [{"from": "radarr", "to": "radarr-seeding"}]}}
        m, _ = S.instance_remove_mutation({"instance": "radarr-old"}, c)      # radarr-old: not named; goes
        m(c)
        self.assertNotIn("radarr-old", c["instances"])
        c = two_libs()
        c["qbit_writes"] = {"category_moves": {"rules": [{"from": "radarr", "to": "radarr-new"}]}}
        S.instance_add_mutation({"new_name": "radarr-new", "new_app": "radarr", "new_url": "http://n:7878"}, c)
        c["instances"]["radarr-old"]["mode"] = "protect"
        c["qbit_writes"]["category_moves"]["rules"][0]["from"] = "radarr-old"
        m, _ = S.instance_remove_mutation({"instance": "radarr-old"}, c)
        m(c)

    def test_a_real_protected_list_entry_still_blocks(self):
        c = two_libs()
        c["sweep"] = {"protected_libraries": ["radarr-old"]}
        KV.refused(self, lambda: S.instance_remove_mutation({"instance": "radarr-old"}, c),
                   "radarr-old is still named in the upgrade search's Read only libraries",
                   "Settings → Libraries → Read only libraries", "nothing was changed")
        del c["instances"]["radarr-old"]
        KV.refused(self, lambda: S.instance_add_mutation({"new_name": "radarr-old", "new_app": "radarr",
                                                          "new_url": "http://n:7878"}, c), "then add it here")


class AppsStopChecking(unittest.TestCase):
    def rep(self):
        return {"at": "2026-12-13T10:00:00", "instances": {}, "archived": {
            "radarr-old": {"down": True, "why": "connection refused"},
            "_archive-x": {"down": True, "why": "connection refused"}}}

    def libs(self, cfg):
        return {n: {"app": c["app"], "mode": c["mode"], "archived": c.get("archived") is True}
                for n, c in cfg["instances"].items()}

    def test_a_named_library_gets_the_setting_not_the_button(self):
        cfg = two_libs()
        cfg["instances"]["_archive-x"] = {"app": "sonarr", "mode": "protect"}
        cfg["queue_clean"] = {"protected_libraries": ["radarr-old"]}
        cfg["qbit_writes"] = {"category_moves": {"rules": [{"from": "_archive-x", "to": "y"}]}}   # not a reference
        libs = self.libs(cfg)
        h = S.render_fleet(self.rep(), None, libs, cfg=cfg)
        forms = re.findall(r"<form[^>]*>(?:(?!</form>).)*Stop checking…(?:(?!</form>).)*</form>", h, re.S)
        names = [S.html.unescape(re.search(r"name=['\"]?instance['\"]? value=['\"]?([^'\" >]+)", f).group(1))
                 for f in forms]
        self.assertEqual(names, ["_archive-x"])
        item = h[h.index("<li>radarr-old"):]
        item = item[:item.index("</li>")]
        self.assertNotIn("<form", item)
        self.assertIn("still named in <a href='/settings?tab=rules&amp;open=queue_clean#int-queue_clean'>Queue "
                      "cleaning&#x27;s protected libraries (Settings → Rules)</a>: take it out there first", item)
        # every button shown passes the press's own check; the named one is refused there too
        svc = S.Service.__new__(S.Service)
        svc.cfg = cfg
        svc.report = lambda kind: self.rep()
        svc.libs = lambda: libs
        for n in names:
            svc.stop_checking_check(n)
        with self.assertRaises(ValueError):
            svc.stop_checking_check("radarr-old")

    def test_the_quality_label_fix_list_links_to_its_field(self):
        # 1.0.5 (D105): quality_repair.rename_only_libraries has tick boxes on Settings → Libraries now
        cfg = two_libs()
        cfg["quality_repair"] = {"rename_only_libraries": ["radarr-old"]}
        h = S.render_fleet(self.rep(), None, self.libs(cfg), cfg=cfg)
        item = h[h.index("<li>radarr-old"):]
        item = item[:item.index("</li>")]
        self.assertIn("the quality label fix&#x27;s Read only libraries (Settings → Libraries → Read only "
                      "libraries)", item)
        self.assertIn("href='/settings?tab=libraries#ro-exceptions'", item)
        self.assertNotIn("in the config file", item)


class QbitOwnVariables(unittest.TestCase):
    def card(self, cfg, **f):
        return S.config_mutation(dict(f, section="integration", block="qbit"), cfg)

    def test_user_name_or_password_on_its_own_key_variable_is_refused(self):
        for f, word in (({"user_env": "QBIT_KEY"}, "its user name"), ({"pass_env": "QBIT_KEY"}, "its password")):
            with self.subTest(f=f):
                c = KV.static_cfg()
                c["qbit"] = {"url": "http://10.0.0.5:8081", "api_key_env": "QBIT_KEY"}
                KV.refused(self, lambda: self.card(c, **f), "qBittorrent: variable with " + word,
                           "and variable with its API key are both QBIT_KEY", "give each its own",
                           "nothing was changed")
        c = KV.static_cfg()
        KV.refused(self, lambda: self.card(c, url="http://10.0.0.5:8081", api_key_env="QB_ONE", user_env="QB_ONE"),
                   "are both QB_ONE")
        c["qbit"] = {"url": "http://10.0.0.5:8081", "user_env": "QB_USER"}
        KV.refused(self, lambda: self.card(c, api_key_env="QB_USER"), "are both QB_USER")
        m, _ = self.card(c, api_key_env="QB_KEY", pass_env="QB_PASS")
        m(c)
        self.assertEqual((c["qbit"]["api_key_env"], c["qbit"]["user_env"], c["qbit"]["pass_env"]),
                         ("QB_KEY", "QB_USER", "QB_PASS"))

    def test_the_rule_reads_every_block_with_a_key_and_a_login(self):
        for name, (_title, fields) in S.INTEGRATION_EDITORS.items():
            keys = {k for k, kind, _l, _m in fields if kind == "env"}
            both = keys & set(S.KEY_SLOT_FIELDS) and keys & set(S.LOGIN_SLOT_FIELDS)
            blk = {k: "SAME_VAR" for k in keys}
            self.assertEqual(bool(S.own_key_env_clash(name, blk)), bool(both), name)
        self.assertEqual(S.own_key_env_clash("qbit", {"user_env": "A", "pass_env": "A"}), "")


class WizardDropped(unittest.TestCase):
    def raw(self, step=2):
        return {"step": step, "draft": {"manual": [
            {"name": "r4k", "app": "radarr", "url": "http://10.0.0.7:7878", "env": "RADARR_API_KEY"},
            {"name": "s1", "app": "sonarr", "url": "http://10.0.0.7:8989", "env": "S1_API_KEY"},
            {"name": "s2", "app": "sonarr", "url": "http://10.0.0.7:8990", "env": "S1_API_KEY"}]}}

    def test_step_2_names_each_dropped_row_and_why(self):
        cfg = KV.static_cfg()
        st = S.wizard_clean(self.raw(), cfg)
        self.assertEqual([m["name"] for m in st["draft"]["manual"]], ["s1"])
        self.assertEqual(st["draft"]["dropped"], [{"name": "r4k", "env": "RADARR_API_KEY", "by": None},
                                                  {"name": "s2", "env": "S1_API_KEY", "by": "s1"}])
        h = S._wiz_libraries(st["draft"], {"cfg": cfg, "auth": True})
        note = h[h.index("Taken out of the libraries added here"):]
        note = note[:note.index("</div>")]
        self.assertIn("r4k: its key row <code>RADARR_API_KEY</code> is already read by radarr.",
                      note)
        self.assertIn("s2: its key row <code>S1_API_KEY</code> is already the row of s1, added here above it", note)
        self.assertIn("One variable holds one key", note)
        self.assertIn("Add it again below with another name for its key row", note)
        # kept while on step 2 (stored, loaded again), gone past it or once the name is added again
        again = S.wizard_clean(json.loads(json.dumps(st)), cfg)
        self.assertEqual(again["draft"]["dropped"], st["draft"]["dropped"])
        self.assertNotIn("dropped", S.wizard_clean(dict(st, step=3), cfg)["draft"])
        st["draft"]["manual"].append({"name": "r4k", "app": "radarr", "url": "http://10.0.0.7:7878",
                                      "env": "R4K_API_KEY"})
        self.assertEqual([x["name"] for x in S.wizard_clean(st, cfg)["draft"]["dropped"]], ["s2"])
        self.assertNotIn("Taken out", S._wiz_libraries({"manual": []}, {"cfg": cfg, "auth": True}))

    def test_only_names_and_variables_are_kept(self):
        raw = {"step": 2, "draft": {"dropped": [{"name": "ok", "env": "OK_KEY", "by": None, "key": "secret-x"},
                                                {"name": "../x", "env": "A_KEY"}, {"name": "b", "env": "lower"},
                                                "junk"]}}
        self.assertEqual(S.wizard_clean(raw)["draft"]["dropped"], [{"name": "ok", "env": "OK_KEY", "by": None}])


class ReloadOnDraw(SCF.Base):
    def hand_edit(self, url):
        c = self.file()
        c["instances"]["sonarr"]["url"] = url
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh, indent=1)
        os.utime(self.svc.config_path, ns=(1, 1))      # a new stamp whatever the file system's time resolution

    def test_a_hand_edit_shows_at_once_and_its_forms_save(self):
        old, _ = KV.SettingsSaves.form_fields(self)
        self.hand_edit("http://sonarr-hand:8989")
        fresh, body = KV.SettingsSaves.form_fields(self)      # no tick in between
        self.assertIn("http://sonarr-hand:8989", body)
        self.assertEqual(fresh["cfg_stamp"], S.settings_stamp(self.svc.file_stamp(), self.svc.pending_edits()))
        code, _, h = self.save(dict(fresh, **{"url_radarr": "http://radarr2:7878"}))
        self.assertEqual(code, 303)
        self.assertNotIn(S.STALE_SETTINGS, KV.SettingsSaves.flash(self, h))
        self.assertEqual(self.file()["instances"]["radarr"]["url"], "http://radarr2:7878")
        self.assertEqual(self.file()["instances"]["sonarr"]["url"], "http://sonarr-hand:8989")
        # the tab drawn before the edit is still refused, and undoes neither
        code, _, h = self.save(dict(old, **{"url_radarr": "http://radarr3:7878"}))
        self.assertIn(S.STALE_SETTINGS, KV.SettingsSaves.flash(self, h))
        self.assertEqual(self.file()["instances"]["radarr"]["url"], "http://radarr2:7878")
        self.assertEqual(self.file()["instances"]["sonarr"]["url"], "http://sonarr-hand:8989")

    def test_the_wizard_reads_the_file_as_it_is(self):
        self.hand_edit("http://sonarr-hand:8989")
        self.req("GET", "/wizard", self.ck)
        self.assertEqual(self.svc.cfg["instances"]["sonarr"]["url"], "http://sonarr-hand:8989")


if __name__ == "__main__":
    unittest.main()
