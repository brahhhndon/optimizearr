"""Group 2 page wins: the x264 step's link, the score_profiles picker and language guards on Settings → General,
adding and removing a library, the plan summary and double-scoring warning on Changes, Take a backup now, the
notification target variables and their badges, /fix?lib=, the setup snippets on empty integration pages, the
Jellyfin/Emby jobs on an arr's webhook, and the new /metrics lines. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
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


class X264Link(unittest.TestCase):
    def test_decision_preselected_and_anchored(self):
        cs = {"edits": [], "describe": [], "files": [], "plan": {}, "apply": {}, "apply_command": None,
              "tiers_source": "image", "tiers_diff": None, "sweep_running": False}
        ch = {"decisions": ["hevc_webdl_untouched", "require_x264_text"], "libraries": {}, "tiers": []}
        html = S.render_changes(cs, ch, "", "require_x264_text")
        self.assertIn("id=decision", html)
        self.assertIn("<option value='require_x264_text' selected>", html)
        self.assertNotIn("<option value='hevc_webdl_untouched' selected>", html)
        self.assertIn("/changes?decision=require_x264_text#decision", S.setup_action("x264 text required", {}))


class ProfilesPicker(C.ServiceBase):
    def fleet(self, svc, rows):
        os.makedirs(svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(svc.state_dir, S.REPORTS["fleet"]),
                {"at": "2026-12-09T08:00:00", "instances": {"radarr": {"profiles": {"quality": rows}}}})

    def test_profiles_view_counts_scored_formats(self):
        cli = mock.Mock()
        cli.get.side_effect = lambda p: [{"id": 1, "name": "HD-1080p", "items": [], "formatItems": [
            {"name": "a", "score": 5}, {"name": "b", "score": 0}]}] if p == "/qualityprofile" else []
        v = T.profiles_view("radarr", cli)
        self.assertEqual(v["quality"][0]["scored"], 1)

    def test_tick_boxes_from_the_last_apps_check(self):
        svc = self.service()
        self.fleet(svc, [{"name": "HD-1080p", "scored": 3}, {"name": "Any", "scored": 0}])
        v = S.settings_view(svc)
        self.assertEqual(v["live_profiles"]["radarr"][0], {"name": "HD-1080p", "scored": 3})
        html = S.render_config_tab("libraries", v, "password")
        self.assertIn("name='spk~radarr~0' value='HD-1080p'", html)
        self.assertIn("(3 formats scored)", html)
        self.assertIn("name='spshown~radarr'", html)
        # a library the check didn't read keeps the text field
        self.assertIn("name='sp_sonarr' size=34", html)                     # wider: the names fit (6.F9)

    def test_save_takes_ticked_and_typed_names(self):
        c = cfg()
        f = {"section": "general", "spshown~radarr": "1", "spk~radarr~0": "HD-1080p", "spk~radarr~1": "Ultra",
             "spk~radarr-4k~0": "Elsewhere", "sp_radarr": "Extra, HD-1080p"}
        mutate, _ = S.config_mutation(f, c)
        c2 = copy.deepcopy(c)
        mutate(c2)
        self.assertEqual(c2["instances"]["radarr"]["score_profiles"], ["HD-1080p", "Ultra", "Extra"])
        self.assertEqual(c2["instances"]["radarr-4k"].get("score_profiles"), c["instances"]["radarr-4k"].get(
            "score_profiles"))                    # a box of another library (prefix match) is not taken

    def test_language_guards_toggle(self):
        c = cfg()
        mutate, _ = S.config_mutation({"section": "general", "lgshown~radarr": "1"}, c)     # unticked
        c2 = copy.deepcopy(c)
        mutate(c2)
        self.assertIs(c2["instances"]["radarr"]["features"]["language_guards"], False)
        mutate, _ = S.config_mutation({"section": "general", "lgshown~radarr": "1", "lg~radarr": "on"}, c2)
        c3 = copy.deepcopy(c2)
        mutate(c3)
        self.assertNotIn("language_guards", c3["instances"]["radarr"]["features"])        # on is the default
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "general", "lgshown~radarr-4k": "1"}, c)        # protect: refused


class Instances(unittest.TestCase):
    def test_add_static(self):
        c = cfg()
        mutate, what = S.config_mutation({"section": "instance_add", "new_name": "radarr_uhd", "new_app": "radarr",
                                          "new_url": "http://10.0.0.5:7879/"}, c)
        mutate(c)
        i = c["instances"]["radarr_uhd"]
        self.assertEqual((i["app"], i["mode"], i["url"], i["api_key_env"]),
                         ("radarr", "protect", "http://10.0.0.5:7879", "RADARR_UHD_API_KEY"))
        self.assertIn("Read only", what)
        self.assertIn("features", i)

    def test_add_refusals(self):
        c = cfg()
        for f in ({"new_name": "../x", "new_app": "radarr", "new_url": "http://a:1"},
                  {"new_name": "radarr", "new_app": "radarr", "new_url": "http://a:1"},
                  {"new_name": "lidarr", "new_app": "lidarr", "new_url": "http://a:1"},
                  {"new_name": "r2", "new_app": "radarr", "new_url": ""},
                  {"new_name": "r2", "new_app": "radarr", "new_url": "ftp://a"},
                  {"new_name": "_hidden", "new_app": "radarr", "new_url": "http://a:1"},
                  {"new_name": "r2", "new_app": "radarr", "new_url": "http://a:1", "new_key_env": "PATH"}):
            with self.assertRaises(ValueError, msg=f):
                S.config_mutation(dict(f, section="instance_add"), c)

    def test_add_with_discovery_needs_no_address(self):
        c = cfg()
        c["connection"] = {"method": "local", "appdata": "/host/appdata"}
        mutate, _ = S.config_mutation({"section": "instance_add", "new_name": "sonarr-anime", "new_app": "sonarr",
                                       "new_url": ""}, c)
        mutate(c)
        self.assertNotIn("url", c["instances"]["sonarr-anime"])
        self.assertNotIn("api_key_env", c["instances"]["sonarr-anime"])

    def test_remove(self):
        c = cfg()
        mutate, what = S.config_mutation({"section": "instance_remove", "instance": "radarr-archive"}, c)
        self.assertIn("stops reading it", what)
        mutate(c)
        self.assertNotIn("radarr-archive", c["instances"])

    def test_remove_refused_while_named_elsewhere_and_for_the_last(self):
        c = cfg()
        c["queue_clean"] = {"protected_libraries": ["radarr-4k"]}
        with self.assertRaises(ValueError) as e:
            S.config_mutation({"section": "instance_remove", "instance": "radarr-4k"}, c)
        self.assertIn("Queue cleaning's protected libraries (Settings → Rules)", str(e.exception))   # words, not the config key
        one = {"instances": {"radarr": c["instances"]["radarr"]}}
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "instance_remove", "instance": "radarr"}, one)
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "instance_remove", "instance": "nope"}, c)

    def test_forms_on_general(self):
        v = {"modes": {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "protect"}},
             "static": True}
        html = S.render_instance_forms(v)
        self.assertIn("value=instance_add", html)
        self.assertIn("name='instance' value='sonarr'", html)
        assert_scripts_ok(self, html)

    def test_sections_land_on_libraries(self):
        self.assertEqual(S.SETTINGS_SECTION_TAB["instance_add"], "libraries")
        self.assertEqual(S.SETTINGS_SECTION_TAB["instance_remove"], "libraries")


class PlanSummary(RV.Base):
    def test_foreign_scored_formats_are_reported_not_changed(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        live = T.read_live(self.radarr, "radarr")
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertEqual(ops["foreign_scored"], [])               # the tool's own formats never count
        live["cfs"].append({"id": 9999, "name": "Some TRaSH Format", "specifications": []})
        scored = [p for p in live["profiles"] if any(fi["score"] for fi in p["formatItems"])]
        for p in scored:
            p["formatItems"].append({"format": 9999, "name": "Some TRaSH Format", "score": 1500})
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertEqual([f["name"] for f in ops["foreign_scored"]], ["Some TRaSH Format"])
        self.assertEqual(ops["foreign_scored"][0]["profiles"][0][1], 1500)
        self.assertNotIn("Some TRaSH Format", {c["name"] for c in ops["cf_delete"]})
        changes = [ch for p in ops["profile_update"] for ch in p["changes"]]
        self.assertFalse([ch for ch in changes if ch.startswith("Some TRaSH Format")])

    def test_summary_counts_and_warning(self):
        ops = {"cf_create": [{}], "cf_update": [{"old_name": "a", "body": {"name": "b"}},
                                                {"old_name": "c", "body": {"name": "c"}}],
               "cf_delete": [{}], "profile_create": [], "profile_update": [{}], "profile_delete": [],
               "qdef_update": None, "mm_update": None, "moves": [{}, {}], "notes": []}
        sm = S.plan_summary(ops)
        self.assertEqual(sm, {"created": 1, "adopted": 1, "updated": 1, "deleted": 1, "profiles": 1, "moves": 2,
                              "other": 0})
        html = S.render_plan_summary({"libraries": [{"instance": "radarr", "summary": sm}],
                                      "foreign": [{"instance": "radarr", "name": "<x>", "profiles": [["HD", 1500]]}]},
                                     words=True)
        # the counts in words, only the ones that aren't 0 (the confirm page; Changes puts them on each fold)
        self.assertIn("<b>radarr</b>: 1 format added, 1 format renamed, 1 format updated, 1 format deleted, "
                      "1 profile changed, 2 titles moved", html)
        self.assertNotIn("other change", html)
        # the confirm page doesn't repeat the formats this tool didn't build: one muted line (Changes has the table)
        self.assertNotIn("&lt;x&gt;", html)
        self.assertIn("1 format you didn't build stays as it is (you can decide them on Changes).", html)
        h2 = S.render_plan_summary({"libraries": [], "foreign": [{"instance": "radarr", "name": "<x>",
                                                                  "profiles": [["HD", 1500]]}]})
        self.assertIn("&lt;x&gt;", h2)
        self.assertIn("HD +1500", h2)


class BackupNow(C.ServiceBase):
    def test_backup_is_a_read_only_run_now_job(self):
        self.assertIn("backup", S.RUN_NOW)
        self.assertEqual(S.JOB_ARGS["backup"], ["backup"])
        self.assertIs(S.DEFAULTS["jobs"]["backup"]["enabled"], False)
        self.assertTrue(S.turn_on_ok("backup"))

    def test_backups_page_button(self):
        self.assertEqual(S.backup_now_html({"enabled": False}), "")     # no login: no Turn on button
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            off = S.backup_now_html({"enabled": False})
        self.assertIn("Turn on and run now", off)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            on = S.backup_now_html({"enabled": True, "run_now": True})
        off = S.backup_now_html({"enabled": True, "run_now": True})     # no login: grayed (1.1.6)
        self.assertIn("disabled", off)
        self.assertNotIn("<form", off)
        self.assertIn("Take a backup now", on)
        self.assertIn("value='backup'", on)
        self.assertIn("running", S.backup_now_html({"enabled": True, "running": True}))

    def test_backups_page_staged_note_stands_alone(self):
        note = S.turn_on_off_html(2)               # round 26: the grayed button and its reason
        with mock.patch.object(S, "turn_on_form", lambda n, back: note):
            out = S.backup_now_html({"enabled": False})
        # one note that names the weekly job and why there is no button (7.15), no dangling "turns the … on"
        self.assertIn("Format and profile backup", out)
        self.assertIn("staged changes", out)
        self.assertNotIn("turns the weekly format", out)


class NotifyTargets(unittest.TestCase):
    def test_token_and_urls_variables(self):
        c = {"notify": {"targets": []}}
        mutate, _ = S.config_mutation({"section": "notify_add", "type": "ntfy", "url_env": "NTFY_URL",
                                       "token_env": "NTFY_TOKEN"}, c)
        mutate(c)
        self.assertEqual(c["notify"]["targets"][0]["token_env"], "NTFY_TOKEN")
        mutate, _ = S.config_mutation({"section": "notify_add", "type": "apprise", "url_env": "APPRISE_API",
                                       "urls_env": "APPRISE_URLS"}, c)
        mutate(c)
        self.assertEqual(c["notify"]["targets"][1]["urls_env"], "APPRISE_URLS")
        for f in ({"type": "discord", "url_env": "D_URL", "token_env": "X_TOKEN"},
                  {"type": "ntfy", "url_env": "N_URL", "urls_env": "X_URLS"},
                  {"type": "ntfy", "url_env": "N_URL", "token_env": "N_URL"},
                  {"type": "ntfy", "url_env": "N_URL", "token_env": "PATH"}):
            with self.assertRaises(ValueError, msg=f):
                S.config_mutation(dict(f, section="notify_add"), c)

    def test_saved_badges(self):
        v = {"notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL", "token_env": "NTFY_TOKEN"}]},
             "target_saved": [{"url_env": True, "token_env": False}]}
        html = S.render_config_tab("notifications", v, "password")
        # 1.0.6 R3: each secret by what it is, its variable's name on hover
        self.assertIn("<div title='NTFY_URL'>URL: <span class='pill p-ok'>saved</span>", html)
        self.assertIn("<div title='NTFY_TOKEN'>Token: <span class='pill p-find'>not saved yet</span>", html)
        self.assertNotIn("http", html.split("Notification targets")[1].split("Add a notification target")[0].replace("https://github",
                                                                                                    ""))


class FixLibrary(unittest.TestCase):
    ITEMS = [{"id": "a", "area": "group", "what": "Alpha", "library": "radarr", "detail": "", "fix": "f",
              "ignored": False, "cmd": None},
             {"id": "b", "area": "group", "what": "Beta", "library": "sonarr", "detail": "", "fix": "f",
              "ignored": False, "cmd": None}]

    def test_filter_and_links_keep_it(self):
        libs = {"radarr": {}, "sonarr": {}}
        html = S.render_fix(self.ITEMS, "group", libs=libs, lib="radarr")
        self.assertIn("Alpha", html)
        self.assertNotIn("Beta", html)
        self.assertIn("href='/fix?lib=radarr&amp;", html)
        self.assertIn("<option value='radarr' selected>radarr</option>", html)
        allh = S.render_fix(self.ITEMS, "group", libs=libs)
        self.assertIn("Beta", allh)

    def test_name_rule_ends_in_z(self):
        self.assertTrue(S.FIX_LIB_RX.pattern.endswith("\\Z"))
        self.assertIsNone(S.FIX_LIB_RX.match("radarr\n"))


class SetupSnippets(unittest.TestCase):
    def test_blocks_from_the_examples(self):
        for k in S.SETUP_SNIPPETS:
            html = S.setup_snippet(k)
            self.assertIn(f"&quot;{k}&quot;", html, k)
            self.assertNotIn("_about", html.split("<pre>")[1], k)
            self.assertIn("/settings?tab=keys", html)
        self.assertEqual(S.setup_snippet("nope"), "")

    def test_plex_and_media_pages_show_them(self):
        self.assertIn("Set up Plex on <a href='/settings?tab=integrations&amp;open=plex#int-plex'>", S.render_plex({"configured": False}))
        self.assertIn("Set up Jellyfin on <a href='/settings?tab=integrations&amp;open=jellyfin#int-jellyfin'>", S.render_media({"configured": False, "server": "jellyfin",
                                                         "servers": {"jellyfin": False, "emby": False}}))


class MediaOnArrHooks(C.ServiceBase):
    def test_import_queues_media_date_fix_only_when_set_up_and_on(self):
        self.cfg["jellyfin"] = {"url": "http://jf:8096", "api_key_env": "JF_KEY"}
        svc = self.service({"media-addedat": {"enabled": True}})
        rec = svc.webhook_event("radarr", {"eventType": "Download", "movie": {"id": 3}})
        self.assertIn("media-addedat", rec["queued"])

    def test_not_set_up_is_skipped(self):
        svc = self.service({"media-addedat": {"enabled": True}})
        rec = svc.webhook_event("sonarr", {"eventType": "Rename", "series": {"id": 3}})
        self.assertNotIn("media-check", rec["queued"])
        self.assertIn("not set up", rec["skipped"]["media-check"])

    def test_writer_off_stays_off(self):
        self.cfg["emby"] = {"url": "http://emby:8096", "api_key_env": "EMBY_KEY"}
        svc = self.service()
        rec = svc.webhook_event("radarr", {"eventType": "Download", "movie": {"id": 3}})
        self.assertNotIn("media-addedat", rec["queued"])


class Metrics(C.ServiceBase):
    def test_new_lines(self):
        svc = self.service()
        text = svc.metrics()
        self.assertIn(f'optimizearr_info{{version="{T.VERSION}"}} 1', text)
        self.assertIn("# TYPE optimizearr_job_fails gauge", text)
        self.assertIn("# TYPE optimizearr_disk_days_left gauge", text)

    def test_grafana_dashboard_parses(self):
        with open(os.path.join(ROOT, "deploy", "grafana", "optimizearr-dashboard.json")) as fh:
            d = json.load(fh)
        exprs = " ".join(t.get("expr", "") for p in d["panels"] for t in p.get("targets") or [])
        for m in ("optimizearr_up", "optimizearr_disk_days_left", "optimizearr_job_fails", "optimizearr_free_bytes"):
            self.assertIn(m, exprs)


if __name__ == "__main__":
    unittest.main()
