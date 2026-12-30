"""Safety and Settings: the upgrade search's danger confirm says what doesn't run here and that the names aren't
fixed; the naming format is shown whole; an emptied Settings field puts its default back.
Offline: a real page server on 127.0.0.1 (tests/test_settings.py Page). Made-up names only."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402


class SweepDangerConfirm(unittest.TestCase):
    def test_the_notes_show_only_when_the_upgrade_search_goes_on(self):
        notes = ["This is a static connection: only the download-queue check pause the search."]
        on = S.schedule_danger_text([("sweep", "Upgrade search")], notes)
        self.assertIn("static connection", on)
        self.assertIn("banner warn", on)
        off = S.schedule_danger_text([("repair-imports", "Repair imports")], notes)
        self.assertNotIn("static connection", off)

    def test_sweep_on_notes_name_the_static_connection_and_unnamed_libraries(self):
        class Fake:
            cfg = {"connection": {"method": "static"}, "sweep": {"disk_guards": [{"path": "/x", "max_pct": 90}]},
                   "instances": {"cleantree": {"app": "radarr", "mode": "tiered"},
                                 "cleantree-4k": {"app": "radarr", "mode": "protect"}}}

            def report(self, name):
                return {"instances": {"cleantree": {"matrix": {"naming_codec": True, "naming_group": False}},
                                      "cleantree-4k": {"matrix": {}}}}
        notes = S.Service.sweep_on_notes(Fake())
        self.assertEqual(len(notes), 2)
        self.assertIn(S.arrtool.STATIC_GUARDS_WORDS, notes[0])
        self.assertIn("Your free-space floors (sweep.disk_guards) do too", notes[0])
        self.assertIn("File names in cleantree still lack", notes[1])
        self.assertNotIn("cleantree-4k", notes[1])                    # a protected library is never renamed
        self.assertIn("href='/naming'", S.schedule_danger_text([("sweep", "x")], notes))
        Fake.cfg = dict(Fake.cfg, connection={"method": "local"})
        self.assertEqual(len(S.Service.sweep_on_notes(Fake())), 1)


class NamingFormatWhole(unittest.TestCase):
    def test_a_long_format_is_never_cut(self):
        new = "{Movie CleanTitle} {(Release Year)} " + "{[Custom Formats]}" * 8 + "{[Mediainfo VideoCodec]}{-Release Group}"
        self.assertGreater(len(new), 160)
        html = S.naming_diff_html({"standardMovieFormat": ["{Movie CleanTitle}", new]})
        self.assertIn("{-Release Group}</ins>", html)
        self.assertIn("overflow-wrap:anywhere", S.CSS if hasattr(S, "CSS") else _testenv.service_source())


class Base(VR.Base):
    pass


class BlankFieldsPutTheDefaultBack(Base):
    """every Rules / Integrations card: a field emptied in the form leaves the config (its default applies)"""
    VALUES = {"url": "http://192.0.2.1:9", "env": "CLEANTREE_VAR", "int": None, "text": "CleanTree",
              "list": ["CleanTree"], "names": ["CleanTree"], "path_map": {"/cleantree": "/data/cleantree"}, "paths": ["/cleantree"],
              "rpc_url": "http://192.0.2.1:9/RPC2", "sections": ["CleanTree"]}

    def test_every_card_field_can_be_emptied(self):
        self.go()
        ck = self.set_password()
        done, refused = [], []
        for block, (_title, fields) in S.INTEGRATION_EDITORS.items():
            for key, kind, _label, lim in fields:
                if kind == "bool" or key == "url" or (block, key) in S.WRITER_SWITCH_KEYS:
                    continue
                val = lim[0] + 1 if kind == "int" else self.VALUES[kind]

                def put(c, block=block, key=key, val=val):
                    b = c.setdefault(block, {})
                    if any(k == "url" for k, *_ in fields):
                        b["url"] = "http://192.0.2.1:9"
                    S._edit_set(b, key, val)
                try:
                    self.svc.save_config(put, "test")
                except ValueError:
                    continue                                    # a pair the model refuses on its own
                form = {"section": "integration", "block": block, key: "", "confirmed": "1"}
                code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), form)
                self.assertEqual(code, 303, (block, key))
                if "error=" in h["Location"]:
                    err = self.svc.flash[h["Location"].split("error=")[1][:12]]
                    refused.append((block, key, str(err)))
                    continue
                with open(self.svc.config_path) as fh:
                    got = S._edit_get(json.load(fh).get(block) or {}, key)
                if block in S.DEFAULT_KEY_ENV and key == "api_key_env":
                    # a key the block can't do without gets its default name back (env_placeholder), never a
                    # save the model check refuses
                    self.assertEqual(got, S.env_placeholder(block, key), block)
                else:
                    self.assertIsNone(got, (block, key))
                done.append((block, key))
        self.assertEqual(refused, [])
        self.assertIn(("queue_clean", "strikes"), done)
        self.assertIn(("leaving_soon", "warn_days"), done)
        self.assertGreater(len(done), 20)

    def test_a_tick_from_seen_in_your_queues_with_an_empty_box(self):
        self.go()
        ck = self.set_password()
        self.svc.save_config(lambda c: c.setdefault("queue_clean", {}).update(strikes=3), "test")
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck),
                              {"section": "integration", "block": "queue_clean", "keep_in_client_indexers": "",
                               "keep_in_client_indexers~0": "CleanTreeHub", "confirmed": "1"})
        self.assertIn("msg=", h["Location"])
        with open(self.svc.config_path) as fh:
            self.assertEqual(json.load(fh)["queue_clean"]["keep_in_client_indexers"], ["CleanTreeHub"])


class StagedPaths(unittest.TestCase):
    """the keys a save and the staged edits change, and when they touch"""
    def test_config_paths_and_clash(self):
        a = {"service": {"jobs": {"audit": {"at": "04:00"}}}, "instances": {"cleantree": {"url": "http://a"}}}
        b = {"service": {"jobs": {"audit": {"at": "05:00"}}}, "instances": {"cleantree": {"url": "http://a",
                                                                                         "score_overrides": {"x": 1}}}}
        self.assertEqual(S.config_paths(a, b), ["instances.cleantree.score_overrides", "service.jobs.audit.at"])
        self.assertIsNone(S.paths_clash(["service.jobs"], ["instances.cleantree.score_overrides"]))
        self.assertEqual(S.paths_clash(["service.jobs"], ["service.jobs.audit.at"]), "service.jobs")
        self.assertEqual(S.paths_clash(["instances.*.url"], ["instances.cleantree.url"]), "instances.*.url")
        self.assertIsNotNone(S.paths_clash(["notify"], ["*"]))              # not worked out: everything clashes

    def test_only_an_overlapping_form_locks(self):
        sched = {"jobs": S.service_config({})["jobs"], "staged": True}
        locked = S.render_config_tab("schedule", dict(sched, staged_paths=["service.jobs.audit.at"]), True)
        self.assertIn("<fieldset disabled class=locked>", locked)
        self.assertIn("Some saves here are off for now", locked)
        free = S.render_config_tab("schedule", dict(sched, staged_paths=["instances.cleantree.score_overrides"]),
                                   True)
        self.assertNotIn("<fieldset disabled", free)
        self.assertNotIn("Some saves here are off", free)
        self.assertIn("Saving here is fine", free)
        # one next action: Review on Changes (Discard is on Changes, not a red button here)
        self.assertIn("href='/changes'>Review on Changes →</a>", locked)
        self.assertNotIn("Discard staged changes…", locked)


class StagedSaves(Base):
    """Over HTTP: a save next to a staged change goes ahead, one on the same key waits; a library mode
    change is staged on Changes; Discard on a Settings banner returns to the tab"""
    def test_a_save_beside_a_staged_change_goes_ahead_and_restages(self):
        self.go()
        self.set_password()
        self.svc.stage({"kind": "decision", "key": sorted(self.svc.change_choices()["decisions"])[0],
                        "enabled": "on"})
        self.svc.plan_result = {"at": "x", "rc": 0, "edits": self.svc.pending_edits()}
        self.assertTrue(self.svc.save_config(lambda c: c["service"]["jobs"].update(audit={"at": "05:17"}), "test"))
        with open(self.svc.config_path) as fh:
            self.assertEqual(json.load(fh)["service"]["jobs"]["audit"], {"at": "05:17"})
        # the staged copy is made again from the new config: it holds both
        with open(os.path.join(os.path.dirname(self.svc.config_path), "pending", "instances.json")) as fh:
            self.assertEqual(json.load(fh)["service"]["jobs"]["audit"], {"at": "05:17"})
        self.assertTrue(self.svc.changes_status()["plan"]["stale"])            # the old plan can't be applied
        # a save of the key the staged change sets waits for it
        key = self.svc.pending_edits()[0]["key"]
        with self.assertRaisesRegex(ValueError, "waiting on Changes sets the same thing"):
            self.svc.save_config(lambda c: c.setdefault("decisions", {}).update({key: False}), "test")

    def test_managed_to_read_only_saves_at_once(self):
        """managed → Read only is a normal Settings save (backup, model check), not staged"""
        self.go()
        ck = self.set_password()
        form = {"section": "general", "tab": "libraries", "mode_radarr": "protect", "mode_sonarr": "tiered:tv"}
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        page = body.decode()
        self.assertIn("radarr becomes Read only now: the upgrade search and other writers stop using it at their "
                      "next run. Its formats stay in Radarr as they are.", page)
        self.assertNotIn("radarr: mode:", page.split("<details")[0])          # said once, in the lead line
        self.assertNotIn("staged on Changes", page)
        before = set(os.listdir(os.path.join(self.svc.state_dir, "config-backups"))) \
            if os.path.isdir(os.path.join(self.svc.state_dir, "config-backups")) else set()
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertIn("msg=", h["Location"])
        flash = str(self.svc.flash[h["Location"].split("msg=")[1][:12]])
        self.assertIn("radarr is Read only now", flash)
        with open(self.svc.config_path) as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["mode"], "protect")   # written at once
        self.assertEqual(self.svc.pending_edits(), [])
        after = set(os.listdir(os.path.join(self.svc.state_dir, "config-backups")))
        self.assertTrue(any(n.startswith("instances-") for n in after - before))    # the old file kept

    def test_read_only_to_managed_is_staged_not_written(self):
        self.go()
        ck = self.set_password()
        self.svc.save_config(lambda c: S.set_library_mode(c, "radarr", "protect", None), "test")
        form = {"section": "general", "tab": "libraries", "mode_radarr": "tiered:standard", "mode_sonarr": "tiered:tv"}
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        page = body.decode()
        self.assertIn("radarr: Read only → Managed, staged on Changes", page)
        self.assertIn("A change of type is staged on Changes instead", page)
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        with open(self.svc.config_path) as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["mode"], "protect")   # live config untouched
        self.assertEqual([e for e in self.svc.pending_edits() if e["kind"] == "mode"],
                         [{"kind": "mode", "instance": "radarr", "mode": "tiered", "ladder": "standard"}])
        tab = self.req("GET", "/settings?tab=libraries", self.html(ck))[1].decode()
        self.assertIn("staged on Changes", tab)
        # picking the live mode again, on a form drawn with the staged pick on it, takes the staged change out
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, mode_radarr="protect", confirmed="1",
                                                            cfg_stamp=self.svc.drawn_stamp()))
        self.assertEqual(self.svc.pending_edits(), [])

    def test_read_only_now_takes_a_staged_pick_out(self):
        """an older staged Read only (or a ladder change) for the library is taken out as the save writes it"""
        self.go()
        ck = self.set_password()
        self.svc.stage({"kind": "mode", "instance": "radarr", "mode": "protect"})
        form = {"section": "general", "tab": "libraries", "mode_radarr": "protect", "mode_sonarr": "tiered:tv"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("The mode change staged on Changes for it is taken out.", page)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        with open(self.svc.config_path) as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["mode"], "protect")
        self.assertEqual(self.svc.pending_edits(), [])

    def test_adding_a_library_says_the_next_step(self):
        self.go()
        ck = self.set_password()
        form = {"section": "instance_add", "new_name": "cleantree", "new_app": "radarr",
                "new_url": "http://192.0.2.1:7878"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("paste it below, or later on Settings → Keys", page)          # R3: asked on this page
        self.assertIn("name='paste~api_key_env'", page)
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        flash = str(self.svc.flash[h["Location"].split("msg=")[1][:12]])
        self.assertIn("Added cleantree (Read only). Next: save its key", flash)
        page = self.req("GET", h["Location"].split("#")[0], self.html(ck))[1].decode()
        self.assertIn("href='/settings?tab=keys'", page)

    def test_discard_from_a_settings_banner_returns_to_the_tab(self):
        self.go()
        ck = self.set_password()
        self.svc.stage({"kind": "mode", "instance": "radarr", "mode": "protect"})
        code, body, _ = self.req("POST", "/changes/discard", self.html(ck), {"back": "/settings?tab=libraries"})
        self.assertIn("/settings?tab=libraries", body.decode())               # the confirm's Back
        code, _, h = self.req("POST", "/changes/discard", self.html(ck),
                              {"back": "/settings?tab=libraries", "confirmed": "1"})
        self.assertTrue(h["Location"].startswith("/settings?tab=libraries"), h["Location"])
        self.assertEqual(self.svc.pending_edits(), [])
        self.svc.stage({"kind": "mode", "instance": "radarr", "mode": "protect"})
        _, _, h = self.req("POST", "/changes/discard", self.html(ck), {"back": "//evil.example/", "confirmed": "1"})
        self.assertFalse(h["Location"].startswith("//"), h["Location"])        # any other back: Changes


class ConfirmWords(unittest.TestCase):
    """a value that only moves between written and default is no line; the lead in the page's words"""
    def path(self, cfg):
        import tempfile, shutil
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "instances.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        return p

    def test_no_op_lines_go(self):
        p = self.path({"instances": {}, "notify": {"digest_at": "08:00"}})
        audit = S.service_config({})["jobs"]["audit"]
        self.assertEqual(S.config_change_lines(p, lambda c: c.setdefault("service", {}).setdefault(
            "jobs", {}).update(audit=dict(audit))), [])
        self.assertEqual(S.config_change_lines(p, lambda c: c["notify"].update(base_url="")), [])
        self.assertEqual(len(S.config_change_lines(p, lambda c: c["notify"].update(base_url="http://x"))), 1)

    def test_lead_lines_name_the_setting(self):
        p = self.path({"instances": {"cleantree": {"app": "radarr", "url": "http://a"}},
                       "queue_clean": {"strikes": 3}})
        words = S.config_change_words(p, lambda c: (c["instances"]["cleantree"].update(url="http://b"),
                                                    c["queue_clean"].update(strikes=5)))
        self.assertIn("cleantree: address: http://a → http://b", words)
        self.assertTrue(any(w.startswith("Queue cleaning") and w.endswith("3 → 5") for w in words), words)
        self.assertFalse(any("instances." in w or "queue_clean." in w for w in words), words)


class Decision4(Base):
    """the upgrade search's quiet hours and pace on Schedule; Turn quarantine on… is a danger confirm"""
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_sweep_pace_saves_with_the_schedule(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        self.assertIn("name=sw_quiet", tab)
        self.assertIn("Quiet hours for notifications", self.req("GET", "/settings?tab=notifications", self.html(ck))[1]
                      .decode())
        before = self.live()["sweep"]
        mut, _ = S.config_mutation({"section": "schedule", "en_sweep": "on" if S.service_config(self.live())["jobs"]
                                    ["sweep"].get("enabled") else "", "sw_shown": "1", "sw_quiet": "23:00-07:00",
                                    "sw_batch": "3", "sw_pause_min": S._minutes(before.get("pause")),
                                    "sw_max_searches_per_day": "40"}, self.live())
        self.svc.save_config(mut, "test")
        sw = self.live()["sweep"]
        self.assertEqual((sw["quiet_hours"], sw["batch"], sw["max_searches_per_day"]), ("23:00-07:00", 3, 40))
        self.assertEqual(sw.get("pause"), before.get("pause"))                  # unchanged minutes: untouched
        self.assertEqual(S.sweep_pace_form({"sw_shown": "1", "sw_quiet": "", "sw_batch": "3",
                                            "sw_max_searches_per_day": "40",
                                            "sw_pause_min": S._minutes(sw.get("pause"))}, self.live()),
                         {"quiet_hours": None})                                # blank: back to none
        for bad in ({"sw_quiet": "25:00-07:00"}, {"sw_batch": "0"}, {"sw_pause_min": "0"},
                    {"sw_max_searches_per_day": "-1"}):
            with self.assertRaises(ValueError):
                S.sweep_pace_form(dict({"sw_shown": "1"}, **bad), self.live())
        self.assertEqual(S.sweep_pace_form({}, self.live()), {})                # an older form: nothing

    def test_turn_quarantine_on_needs_the_danger_confirm(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=rules", self.html(ck))[1].decode()
        card = tab[tab.index("id='int-quarantine'"):]
        self.assertIn("Turn quarantine on…", card[:card.index("id='int-integrity_scan'")])     # 1.3.0 (F17-8): with its limits
        self.assertNotIn("Turn quarantine on…", self.req("GET", "/settings?tab=general", self.html(ck))[1].decode())
        form = {"section": "quarantine_on", "enabled": "on"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("Empty expired… (the one delete, for folders older than", page)        # off, said truthfully
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])                                 # no tick: refused
        self.assertIsNot((self.live().get("quarantine") or {}).get("enabled"), True)
        self.req("POST", S.CONFIG_POST, self.html(ck), _testenv.with_ctok(
            self.req, S.CONFIG_POST, self.html(ck), dict(form, confirmed="1", understood="1")))
        self.assertIs(self.live()["quarantine"]["enabled"], True)
        self.assertIsNot(self.live()["quarantine"].get("cleanup_enabled"), True)  # its own switch, untouched
        off = {"section": "quarantine_on", "enabled": "off"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), off)[1].decode()
        self.assertNotIn("class='dlg dlg-bad'", page)                         # off is plain
        self.assertNotIn("name=understood", page)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(off, confirmed="1"))
        self.assertIs(self.live()["quarantine"]["enabled"], False)


if __name__ == "__main__":
    unittest.main()
