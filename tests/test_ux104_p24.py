"""1.0.4 UX, package P24: the setup wizard.

- 1.F15: step 2 marks a library the last Apps check couldn't reach (amber, with the reason) and the step bar turns
  step 2 amber.
- 1.F59: step 5's Prowlarr row says Connected when the Apps check already reads it.
- 1.F60 / 5.8: step 6 says the upgrade search is on and stays on when it is; the wizard, Setup and Settings →
  Schedule name the same gate.
- 1.29: Review lists notes that aren't changes under "Stays as it is"; a Lossless copy Save adds or starts is a
  change, never a note.
- 5.5: the staged-changes notice shows on Setup beside the wizard's button and on every step.
- 5.21: Run the setup wizard lands on step 1, as the Setup wizard tab does.
- 5.22: step 3 gives one answer to "not sure".
- 5.6: step 5's key field is in every row from the start.
- 5.7 / 6.F17: step 4's words before the profiles are read, its plain error, and a wide names field.
- 5.F5: step 6's rows line up: a report already on has a ticked, grayed box; the boxes are read-only reports only.
- 5.F6: on a static connection "Add one by hand" sits above Back and Next.
- 3.F40: Review with nothing to change offers "Done: back to Setup"."""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def static_cfg():
    c = W.fixture()
    c["connection"] = {"method": "static"}
    return c


class Step2Reach(unittest.TestCase):
    """1.F15"""

    def test_static_row_says_not_reachable_with_the_reason(self):
        cfg = static_cfg()
        d = S.wizard_draft_from_config(cfg)
        c = W.ctx(cfg, reach={"radarr": "connection refused"})
        h = S._wiz_libraries(d, c)
        row = h[h.index("name='url~radarr'"):h.index("</tr>", h.index("name='url~radarr'"))]
        self.assertIn("<span class='pill p-bad'>not reachable</span>", row)
        self.assertIn("isn&#x27;t answering", row)
        other = h[h.index("name='url~sonarr'"):h.index("</tr>", h.index("name='url~sonarr'"))]
        self.assertNotIn("not reachable", other)
        self.assertIn(2, S.wiz_warn_steps(d, c))
        # the step bar on a later step: step 2 amber
        page = S.render_wizard(3, d, c)
        self.assertIn("<li class=warnst title='not finished yet'><a href='/wizard?step=2'>", page)

    def test_a_new_address_is_not_judged_by_the_old_check(self):
        cfg = static_cfg()
        d = S.wizard_draft_from_config(cfg)
        d["libs"]["radarr"] = dict(d["libs"].get("radarr") or {"app": "radarr"}, url="http://192.168.1.50:7878")
        c = W.ctx(cfg, reach={"radarr": "connection refused"})
        self.assertEqual(S.wiz_unreached(d, c), {})
        self.assertNotIn("not reachable", S._wiz_libraries(d, c))

    def test_local_connection_table_has_the_note_and_a_summary(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        h = S._wiz_libraries(d, W.ctx(cfg, reach={"sonarr": "", "radarr-4k": "connection refused"}))
        self.assertIn("The last Apps check couldn't read 2 libraries: the reason is on each row. Once they are fixed, "
                      "Check apps again on <a href='/apps'>Apps</a> reads them again.", h)
        self.assertNotIn("Save and test on each row", h)          # a local connection's rows have no key test
        self.assertEqual(h.count("<span class='pill p-bad'>not reachable</span>"), 1)
        self.assertEqual(h.count("<span class='pill p-bad'>couldn&#x27;t be read</span>"), 1)
        # a library no longer in the config isn't listed
        self.assertEqual(S.wiz_unreached(d, W.ctx(cfg, reach={"gone-lib": "x"})), {})
        # nothing unreachable: step 2 not amber for it
        self.assertNotIn(2, S.wiz_warn_steps(d, W.ctx(cfg, reach={})))

    def test_context_reads_the_fleet_report_only(self):
        class Svc:
            cfg = W.local()

            def report(self, n):
                return {"unreachable": ["sonarr", "elsewhere"], "connect_errors": {"sonarr": "timed out"},
                        "prowlarr": {"error": None, "indexers": 3}} if n == "fleet" else None
        r = S.Service.wizard_reach(Svc())
        self.assertEqual(r, {"reach": {"sonarr": "timed out"}, "reach_at": None, "prowlarr_read": True})

    def test_odd_report_data_marks_nothing(self):
        for bad in (5, "sonarr", {"sonarr": 1}, [["sonarr"], {"x": 1}, 3, None]):
            class Svc:
                cfg = W.local()

                def report(self, n, bad=bad):
                    return {"unreachable": bad, "connect_errors": {"sonarr": "x"}, "at": 7}
            r = S.Service.wizard_reach(Svc())
            self.assertEqual(r["reach"], {}, bad)
            self.assertIsNone(r["reach_at"])

    def test_static_rows_say_it_is_the_last_apps_check_and_how_to_clear_it(self):
        cfg = static_cfg()
        d = S.wizard_draft_from_config(cfg)
        h = S._wiz_libraries(d, W.ctx(cfg, reach={"radarr": "connection refused"}))
        self.assertIn("The last Apps check couldn't read 1 library: the reason is on its row. Once it is fixed, Save "
                      "and test on its row, or Check apps again on <a href='/apps'>Apps</a>, reads it again.", h)

    def test_a_key_test_passed_after_the_check_clears_the_note(self):
        cfg = static_cfg()
        d = S.wizard_draft_from_config(cfg)
        reach = {"radarr": "HTTP 401 Unauthorized"}

        def c(test, at):
            return W.ctx(cfg, reach=reach, reach_at="2026-12-10T10:00:00",
                         lib_keys={"radarr": {"env": "RADARR_API_KEY", "state": "saved", "test": test, "test_at": at}})
        self.assertEqual(S.wiz_unreached(d, c(True, "2026-12-10T11:00:00")), {})
        self.assertNotIn("key refused", S._wiz_libraries(d, c(True, "2026-12-10T11:00:00")))
        self.assertIn("radarr", S.wiz_unreached(d, c(True, "2026-12-10T09:00:00")))    # older than the check
        self.assertIn("radarr", S.wiz_unreached(d, c(False, "2026-12-10T11:00:00")))   # failed
        self.assertIn("radarr", S.wiz_unreached(d, c(True, None)))                    # time unknown

    def test_key_test_time_is_kept_in_the_state(self):
        st = S.wizard_clean({"keytest": {"radarr": {"ok": True, "url": "http://192.168.1.10:7878",
                                                     "at": "2026-12-10T11:00:00"},
                                         "sonarr": {"ok": False, "url": "http://192.168.1.10:8989", "at": 5}}})
        self.assertEqual(st["keytest"]["radarr"]["at"], "2026-12-10T11:00:00")
        self.assertNotIn("at", st["keytest"]["sonarr"])

    def test_pill_names_the_kind_of_error(self):
        self.assertIn(">not reachable<", S.wiz_reach_html("sonarr", "connection refused"))
        self.assertIn(">key refused<", S.wiz_reach_html("sonarr", "HTTP 401 Unauthorized"))
        h = S.wiz_reach_html("sonarr", "HTTP 500 Internal Server Error")
        self.assertIn(">answered with an error<", h)
        self.assertNotIn("not reachable", h)
        self.assertIn(">couldn&#x27;t be read<", S.wiz_reach_html("sonarr", ""))


class Step5Prowlarr(unittest.TestCase):
    """1.F59"""

    def test_connected_when_the_apps_check_reads_it(self):
        self.assertIn("<span class='pill p-ok'>Connected</span>", S.wiz_prowlarr_cell(None, False, True))
        self.assertIn("Not looked for yet", S.wiz_prowlarr_cell(None, False, False))
        self.assertIn("No server address yet", S.wiz_prowlarr_cell(None, True, True))


class Step6(unittest.TestCase):
    """1.F60, 5.8, 5.F5"""

    def test_search_on_says_save_leaves_it(self):
        cfg = W.local(service={"jobs": {"sweep": {"enabled": True}}})
        h = text(S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg)))
        self.assertIn("The upgrade search is on; Save leaves it as it is", h)
        self.assertIn("This wizard doesn't turn on anything that changes your library", h)   # J10: one lead
        self.assertNotIn("turn it on later", h)

    def test_search_off_names_setups_gate(self):
        cfg = W.local()
        h = text(S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg)))
        self.assertIn("The upgrade search stays off for now: Setup's last step turns it on, once the plan is applied "
                      "and the safety checks work.", h)
        self.assertNotIn("Check config passes", h)

    def test_rows_line_up_and_only_reports_get_boxes(self):
        cfg = W.local(service={"jobs": {"backup": {"enabled": True}}})
        h = S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("<label class=wchoice><input type=checkbox checked disabled aria-label='Format and profile "
                      "backup: on'>", h)
        self.assertNotIn("name='job~backup'", h)                     # a disabled box posts nothing
        self.assertIn("<label class=wchoice><input type=checkbox name='job~backup-check'>", h)
        self.assertNotIn("<td colspan=2>", h)
        for n, _need in S.WIZARD_JOBS:
            self.assertNotIn(n, S.SCHEDULE_WRITERS)
            self.assertTrue(S.turn_on_ok(n) or n not in h, n)
        boxes = [x.split("'")[0] for x in h.split("name='job~")[1:]]
        for n in boxes:
            self.assertIn(n, dict(S.WIZARD_JOBS))
            self.assertNotIn(n, S.SCHEDULE_WRITERS)


class Review(unittest.TestCase):
    """1.29, 3.F40"""

    def test_non_changes_go_under_stays_as_it_is(self):
        g = {"modes": [], "libs": ["radarr: at http://192.168.1.10:7878."], "caveats": [], "apps": [],
             "trackers": [], "reports": [], "other": [],
             "stay": ["radarr: titles with lossless audio move to a Lossless copy of their profile."]}
        h = S.wizard_groups_html(g)
        self.assertLess(h.index("<h3 class=igrp>Libraries</h3>"), h.index("<h3 class=igrp>Stays as it is</h3>"))
        self.assertGreater(h.index("Lossless copy"), h.index("Stays as it is"))

    def test_lossless_copy_already_there_is_a_note_not_a_change(self):
        cfg = static_cfg()                      # radarr is Managed with the Lossless copy already
        self.assertIn("Lossless", cfg["instances"]["radarr"]["features"]["variants"])
        d = S.wizard_draft_from_config(cfg)
        d["libs"]["radarr"] = dict(d["libs"].get("radarr") or {"app": "radarr"}, url="http://192.168.1.10:7878")
        items = S.wizard_word_items(d, cfg)
        ll = [(g, t) for g, t, _d in items if "lossless audio move" in t]
        self.assertTrue(ll)
        self.assertEqual({g for g, _t in ll}, {"stay"})
        g = S.wizard_groups(d, cfg)
        self.assertTrue(any("lossless audio move" in t for t in g["stay"]))
        self.assertFalse(any("lossless audio move" in t for t in g["libs"]))

    def lossless_groups(self, cfg, d):
        items = S.wizard_word_items(d, cfg)
        new, _f, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        return {g for g, t, _d in items if "lossless audio move" in t and t.startswith(self.lib + ":")}, \
            S.wizard_diff(cfg, new)

    def check_change(self, cfg, d, variants_line):
        groups, diff = self.lossless_groups(cfg, d)
        self.assertEqual(groups, {"lib"})
        keys = {r["key"] for r in diff}
        self.assertIn(f"instances.{self.lib}.mode", keys)
        self.assertEqual(f"instances.{self.lib}.features.variants" in keys, variants_line)
        g = S.wizard_groups(d, cfg)
        self.assertFalse(any(t.startswith(self.lib + ":") and "lossless" in t for t in g["stay"]))
        self.assertTrue(any(t.startswith(self.lib + ":") and "lossless" in t for t in g["libs"]))

    def test_read_only_to_managed_with_no_features_block_is_a_change(self):
        self.lib = "radarr-archive"
        cfg = W.local()
        self.assertNotIn("features", cfg["instances"][self.lib])
        d = S.wizard_draft_from_config(cfg)
        d["libs"][self.lib]["mode"] = "tiered"
        self.check_change(cfg, d, True)

    def test_read_only_to_managed_with_lossless_in_the_file_is_a_change(self):
        self.lib = "radarr-archive"
        cfg = W.local()
        cfg["instances"][self.lib]["features"] = {"variants": ["Lossless"]}
        d = S.wizard_draft_from_config(cfg)
        d["libs"][self.lib]["mode"] = "tiered"
        self.check_change(cfg, d, False)        # titles start to move because Save makes it Managed

    def test_a_library_added_on_step_2_is_a_change(self):
        self.lib = "radarr-new"
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        d["libs"][self.lib] = {"app": "radarr", "add": True, "mode": "tiered", "profiles": ["HD-1080p"],
                               "profiles_set": True}
        self.check_change(cfg, d, True)

    def test_nothing_to_change_offers_done(self):
        cfg = W.local()
        h = S.render_wizard(7, S.wizard_draft_from_config(cfg), W.ctx(cfg, staged=False))
        self.assertIn("Nothing to change", h)
        self.assertIn("Done: back to Setup", h)
        self.assertNotIn("value=save", h)


class Staged(unittest.TestCase):
    """5.5"""

    def test_every_step_and_setup_say_it(self):
        cfg = W.local()
        d = S.wizard_draft_from_config(cfg)
        # Round 26 J7: one note, on step 1 and Review (Save is where it bites), not on every step
        for i in (1,):
            self.assertIn("waiting on Changes", S.render_wizard(i, d, W.ctx(cfg, staged=True)), i)
            self.assertNotIn("waiting on Changes", S.render_wizard(i, d, W.ctx(cfg, staged=False)), i)
        st = {"checklist": [["page password", True, ""], ["config edited", False, ""]], "pending_changes": 2}
        h = S.render_setup(st)
        self.assertIn("Run the setup wizard", h)
        # review 4 (A4): on Steps one quiet line; the amber note stays on the wizard
        self.assertLess(h.index("Run the setup wizard"), h.index("until your 2 staged changes are applied"))
        self.assertNotIn("staged changes are applied", S.render_setup(dict(st, pending_changes=0)))


class Step3(unittest.TestCase):
    """5.22"""

    def test_one_answer_to_not_sure(self):
        for n_sg, any_sg in ((2, True), (0, False)):
            lead = S.wiz_taste_lead(n_sg, any_sg)
            self.assertIn("Suggested is the usual choice: Managed for your main Radarr and Sonarr, Managed (4K) or (anime) where "
                          "the name says so. Pick Read only if you only want to look around: it changes nothing" if any_sg
                          else "Not sure? Read only changes nothing.", lead)  # Round 26 J9: the plain lead
            self.assertNotIn("Leave it Read only", lead)        # wrong for a library already Managed (a re-run)
            self.assertNotIn("Take the Suggested picks", lead)


class Step4(unittest.TestCase):
    """5.7, 6.F17"""

    def draft(self, cfg):
        d = S.wizard_draft_from_config(cfg)
        for v in d["libs"].values():
            v["mode"] = "tiered"
        return d

    def test_words_before_and_after_reading(self):
        cfg = W.local()
        d = self.draft(cfg)
        before = text(S._wiz_profiles(d, W.ctx(cfg)))
        self.assertIn("The profiles named here are the ones a plan scores.", before)
        self.assertNotIn("tick", before.lower().split("read the profiles")[0])
        err = S._wiz_profiles(d, W.ctx(cfg, usage={"libraries": {"radarr": {"error": "connection refused"}}}))
        self.assertIn("Couldn't read the profiles; type their names below.", err)

    def test_profile_field_is_wide(self):
        self.assertIn("form.wform input[name^='ptext~']{width:60ch;max-width:100%", S.CSS)


class Step2Static(unittest.TestCase):
    """5.F6"""

    def test_add_by_hand_above_back_and_next(self):
        cfg = static_cfg()
        h = S._wiz_libraries(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertLess(h.index("<h3>Add one by hand</h3>"), h.index("value=back>‹ Back"))
        self.assertLess(h.index("<h3>Add one by hand</h3>"), h.index("class=pri name=go value=next>Next"))
        # Back and Next still belong to the step's form
        self.assertIn("<button form=wf2 name=go value=back>", h)
        self.assertIn("<button form=wf2 class=pri name=go value=next>", h)


class Step5Keys(unittest.TestCase):
    """5.6"""

    def test_rows_with_no_key_field_say_where_the_login_goes(self):
        cfg = W.local()
        for b in S.WIZ_LOGIN_CARD:
            cfg.pop(b, None)
            for picked in (False, True):
                h = S.wiz_row_keys(b, W.ctx(cfg, app_slots=[], app_slots_unpicked=[]), False, picked)
                self.assertIn("Settings → Integrations</a> after Save", h, (b, picked))
        h = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("Each row that takes a key has its field from the start", h)
        self.assertNotIn("Each row's key field is there from the start", h)

    def test_unpicked_row_with_the_containers_variable_has_no_field(self):
        r = {"env": "PLEX_TOKEN", "kind": "plex", "label": "Plex token", "labels": ["Plex token"], "state": "env",
             "url": None}
        h = S.wiz_key_field(r, S.WIZ_ROW_KEY_PREFIX["pick"])
        self.assertIn("from the container&#x27;s variable", h)
        self.assertNotIn("<input", h)

    def test_unpicked_row_shows_the_field(self):
        cfg = W.local()
        cfg.pop("plex", None)
        r = [{"env": "PLEX_TOKEN", "kind": "plex", "label": "Plex token", "state": "unpicked", "url": None}]
        h = S.wiz_row_keys("plex", W.ctx(cfg, app_slots_unpicked=r), False, False)
        self.assertIn("name='appkey~PLEX_TOKEN'", h)
        self.assertIn("placeholder='paste its key'", h)                    # Round 26 J3: one placeholder
        self.assertIn(S.WIZ_KEY_UNPICKED, h)
        self.assertEqual(S.wiz_row_keys("plex", W.ctx(cfg), False, False), "")


class Step5KeysServed(W.Page):
    """5.6 through the page: the field is there before a pick; a key typed with an address is saved for it, one
    typed with no address is refused on its row"""

    def fresh(self):
        cfg = W.local()
        for b in ("qbit", "plex", "tautulli", "seerr", "bazarr", "sab", "nzbget", "jellyfin", "emby"):
            cfg.pop(b, None)
        self.start(cfg)
        det = {"available": True, "apps": []}
        self.svc.detect_apps = lambda fresh=False, host=None: det
        self.svc.detect_cache = (S.time.monotonic(), det)

    def test_key_from_the_start(self):
        self.fresh()
        body = self.req("GET", "/wizard?step=5", self.h)[1].decode()
        a = body.index("<tr id='app-tautulli'>")
        self.assertIn("name='appkey~TAUTULLI_API_KEY'", body[a:body.index("</tr>", a)])
        c, _, h = self.post({"step": "5", "go": "update", "appkey~TAUTULLI_API_KEY": "tautulli-key-for-test-1"})
        self.assertIn("/wizard?step=5&error=", h["Location"])
        self.assertIn("pick an address in this row first", self.svc.wizard_key_errs.get("TAUTULLI_API_KEY", ""))
        self.assertNotIn("TAUTULLI_API_KEY", self.svc._store().get("keys") or {})
        c, _, h = self.post({"step": "5", "go": "update", "appurl~tautulli": "http://10.0.0.2:8181",
                             "appkey~TAUTULLI_API_KEY": "tautulli-key-for-test-1"})
        self.assertNotIn("error=", h["Location"])
        keys = self.svc._store()["keys"]
        self.assertEqual(keys["TAUTULLI_API_KEY"]["urls"], ["http://10.0.0.2:8181"])


class StartLanding(W.Page):
    """5.21"""

    def test_start_lands_where_a_first_visit_does(self):
        # 1.2.0: with a login, Welcome has nothing to answer: step 2, with Welcome's sentence and a link to it
        self.start()
        c, _, h = self.post({"step": "1", "go": "start"})
        self.assertEqual(h["Location"], "/wizard")
        body = self.req("GET", "/wizard", self.h)[1].decode()
        self.assertIn("Step 2 of 7", body)
        self.assertIn("only Apply on Changes does", body)
        self.assertIn("href='/wizard?step=1'", body)

    def test_done_lands_on_setup(self):
        self.start()
        self.post({"step": "1", "go": "start"})
        c, _, h = self.post({"step": "7", "go": "dismiss", "to": "setup"})
        self.assertEqual(h["Location"], "/setup")
        self.assertTrue(self.state()["dismissed"])
        c, _, h = self.post({"step": "7", "go": "dismiss", "to": "elsewhere"})
        self.assertEqual(h["Location"], "/?stay=1")


class BigDemo(unittest.TestCase):
    """the big demo's wizard pages (1.F59, 5.8, 3.F40, 5.7): built for this class only, since the demo allows no
    other connection while it is live"""

    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo()

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def test_step5_says_prowlarr_connected(self):
        st, page = get(self.demo.port, "/wizard?step=5")
        self.assertEqual(st, 200)
        row = page[page.index("<tr id='app-prowlarr'>"):]
        row = row[:row.index("</tr>")]
        self.assertIn("Connected", row)
        self.assertNotIn("Not looked for yet", row)

    def test_setup_and_schedule_say_the_same_gate(self):
        st, page = get(self.demo.port, "/setup")
        self.assertNotIn("once Check config passes", text(page))
        src = _testenv.service_source()
        self.assertNotIn("Turns on after Check config passes", src)
        self.assertNotIn("Check config passes", src)              # the config save's refusal too (5.8)
        self.assertIn('f"the upgrade search waits: {SWEEP_GATE_WORDS}; nothing was changed"', src)
        self.assertIn("once the plan is applied and the safety checks work: turn it on here", src)

    def test_review_with_nothing_to_change_offers_done(self):
        st, page = get(self.demo.port, "/wizard?step=7")
        self.assertEqual(st, 200)
        self.assertIn("Nothing to change", page)
        self.assertIn("Done: back to Setup", page)

    def test_step4_reads_the_profiles(self):
        st, page = get(self.demo.port, "/wizard?step=4")
        self.assertEqual(st, 200)
        self.assertIn("name='ptext~", page)
        # press Read the profiles: the demo answers with tick boxes and title counts
        st, _ = get(self.demo.port, S.WIZARD_POST, {"step": "4", "go": "profiles"})
        self.assertEqual(st, 303)
        st, page = get(self.demo.port, "/wizard?step=4")
        self.assertEqual(st, 200)
        self.assertNotIn("Couldn&#x27;t read the profiles", page)
        self.assertIn("name='pk~", page)
        self.assertIn("titles", text(page))


if __name__ == "__main__":
    unittest.main()
