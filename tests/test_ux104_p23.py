"""1.0.4 UX, package P23: Settings says what is true, and a save comes back where it was made.

- 3.3: a form drawn before something else changed the settings is refused on its own tab (and card), in plain words,
  with a "Reload this tab" link; the stamp check itself is unchanged.
- 3.F7: a save comes back with its card (or Schedule fold) open, says "Saved. Next: …" and links Config backups; a
  confirm page's Cancel goes back to the open card. 3.F1: a passing Test the connection shows on its card, by the
  card's name. 3.F9: a Rules card's confirm names Settings → Rules.
- 3.8: Read only for a library Leaving Soon lists (while it is on) is grayed with the reason and a link; a refused
  save says the rule once. 3.13: Remove… for a library another setting names shows those places as links; a refusal
  comes back to its row, the fold open.
- 3.F10: a locked form shows "Off: …" beside its button; the banner names what is locked. 1.F65: Queue cleaning with
  no block reads "Defaults, removals off" and says one saved rule turns bulk Remove on.
- 1.F25: the Rules lead and the jobs it links. 1.35 / 1.F22: the Writers and Needs an app first fold summaries.
  1.F20: every 4K row says "none on a 4K library". 1.F23: the Preview with no target says nothing is sent yet.
  1.F24: Look for apps counts only apps that answered and lists silent folders apart, under its heading. 1.F26: a
  staged import says so and links Changes instead of a second Stage these. 1.F67: "not set" for a field with no
  default.
Offline: a real page server on 127.0.0.1 and the big demo, temp folders, made-up names only."""
import json
import os
import re
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SCF  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


class Served(SCF.Base):
    def query(self, h):
        return urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)

    def flash(self, h):
        q = self.query(h)
        return self.svc.flash.get((q.get("error") or q.get("msg") or [""])[0], "")

    def raw(self):
        with open(self.svc.config_path, "rb") as fh:
            return fh.read()

    def write(self, c):
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh, indent=2)
        self.svc.reload_if_changed()


class StaleFormsComeBackToTheirTab(Served):
    """3.3"""
    FORMS = [({"section": "schedule"}, "/settings?tab=schedule&error="),
             ({"section": "notify"}, "/settings?tab=notifications&error="),
             ({"section": "general"}, "/settings?tab=general&error="),
             ({"section": "general", "tab": "libraries"}, "/settings?tab=libraries&error="),
             ({"section": "connection"}, "/settings?tab=general&error="),
             ({"section": "integration", "block": "transmission"}, "/settings?tab=integrations&open=transmission&error="),
             ({"section": "integration", "block": "queue_clean"}, "/settings?tab=rules&open=queue_clean&error="),
             ({"section": "ls_libraries"}, "/settings?tab=rules&open=leaving_soon&error="),
             ({"section": "writer_switch", "switch": "qbit_writes.enabled", "enabled": "on"},
              "/settings?tab=integrations&open=qbit&error="),
             ({"section": "instance_remove", "instance": "sonarr-kids"},
              "/settings?tab=libraries&remove=sonarr-kids&error=")]

    def test_each_tab_and_card(self):
        before = self.raw()
        for form, where in self.FORMS:
            with self.subTest(form=form):
                code, _, h = self.save(dict(form, cfg_stamp="drawn-before"))
                self.assertEqual(code, 303)
                self.assertTrue(h["Location"].startswith(where), h["Location"])
                t = self.flash(h)
                self.assertEqual(str(t), S.STALE_SETTINGS)
                self.assertTrue(t.fix.startswith("reload_"), t.fix)
                href, label = S.FLASH_FIXES[t.fix]
                self.assertEqual(label, "Reload this tab")
                self.assertIn(where.split("&")[0].split("?")[1], href)          # the same tab
                self.assertEqual(self.raw(), before)   # nothing written
        self.assertIn("Your changes weren't saved: make them again.", S.STALE_SETTINGS)
        self.assertNotIn("drawn", S.STALE_SETTINGS)

    def test_the_reload_link_is_drawn_with_the_error(self):
        code, _, h = self.save({"section": "schedule", "cfg_stamp": "drawn-before"})
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        self.assertIn("href='/settings?tab=schedule'>Reload this tab →</a>", page)
        self.assertIn("Something else changed these settings since you opened this page.", page)

    def test_a_card_that_keeps_what_was_typed_says_so(self):
        before = self.raw()
        code, _, h = self.save({"section": "integration", "block": "transmission", "url": "http://10.0.0.9:9091",
                                "cfg_stamp": "drawn-before"})
        self.assertEqual(code, 303)
        self.assertIn("&typed=", h["Location"])
        t = self.flash(h)
        self.assertEqual(str(t), S.STALE_SETTINGS_KEPT)
        self.assertIn("They are still in the fields below: check them and press Save… again.", str(t))
        self.assertNotIn("make them again", str(t))
        self.assertEqual(t.fix, "")                        # no Reload link: it would drop the typed values
        self.assertEqual(self.raw(), before)
        page = self.req("GET", h["Location"].partition("#")[0], self.ck)[1].decode()
        self.assertIn("value='http://10.0.0.9:9091'", page)
        self.assertNotIn(">Reload this tab</a>", page)

    def test_a_fresh_form_still_saves(self):
        body = self.req("GET", "/settings?tab=schedule", self.ck)[1].decode()
        stamp = re.search(r"name=cfg_stamp value='([^']+)'", body).group(1)
        code, _, h = self.save(dict(self.schedule_form(at_verify="02:20"), cfg_stamp=stamp))
        self.assertIn("msg=", h["Location"])
        self.assertEqual(self.file()["service"]["jobs"]["verify"]["at"], "02:20")


class SavesComeBackWhereTheyWere(Served):
    """3.F7, 3.F1, 3.F9, 1.F67"""
    def test_a_card_save_opens_its_card_and_says_next(self):
        before = self.file()
        code, _, h = self.save({"section": "integration", "block": "transmission", "url": "http://10.0.0.9:9091"})
        self.assertEqual(code, 303)
        loc = h["Location"]
        self.assertTrue(loc.startswith("/settings?tab=integrations&msg="), loc)
        self.assertTrue(loc.endswith("&open=transmission#int-transmission"), loc)
        t = self.flash(h)
        self.assertEqual(str(t), "Saved. Next: press Test the connection on the Transmission card. The old settings "
                                 "are kept under Config backups.")
        self.assertEqual(t.fix, "config_backups")
        self.assertNotIn("state/config-backups", str(t))
        # what the save writes is unchanged: only the card's block
        after = self.file()
        self.assertEqual(after.pop("transmission"), {"url": "http://10.0.0.9:9091"})
        self.assertEqual(after, before)
        page = self.req("GET", loc.partition("#")[0], self.ck)[1].decode()
        card = page[page.index("id='int-transmission'"):]
        card = card[:card.index("</details>")]
        self.assertIn("id='int-transmission' open>", card)
        self.assertIn("<p class=ok role=status>Saved. Next: press Test the connection", card)
        self.assertIn("href='/settings?tab=general#config-backups'>Config backups →</a>", page)

    def test_the_confirm_cancel_goes_back_to_the_card(self):
        code, body, _ = self.save({"section": "integration", "block": "transmission", "url": "http://10.0.0.9:9091"},
                                  confirmed=False)
        self.assertEqual(code, 200)
        self.assertIn("href='/settings?tab=integrations&amp;open=transmission#int-transmission'>Cancel, back to "
                      "Settings → Integrations", body.decode())

    def test_a_writer_switch_save_has_no_unrelated_next_step(self):
        code, _, h = self.save({"section": "integration", "block": "qbit", "url": "http://10.0.0.9:8080"})
        self.assertIn("Saved. Next: ", str(self.flash(h)))         # a card save still says its next step
        code, _, h = self.save({"section": "writer_switch", "switch": "qbit_writes.enabled", "enabled": "on",
                                "understood": "1"})                # a test server: its own danger tick
        self.assertEqual(code, 303)
        t = str(self.flash(h))
        self.assertTrue(t.startswith("Saved."), t)
        self.assertNotIn("Next:", t)
        self.assertNotIn("Test the connection", t)

    def test_a_schedule_save_opens_the_fold_it_changed(self):
        code, _, h = self.save(self.schedule_form(at_verify="02:15"))
        self.assertTrue(h["Location"].endswith("&open=verify#job-verify"), h["Location"])
        # P27 5.F3: the message says what changed, then where the old settings are
        self.assertTrue(str(self.flash(h)).startswith("Saved: Config check: daily at 02:15. The old settings are kept "
                                                      "under Config backups."), str(self.flash(h)))

    def test_a_passing_test_shows_on_its_card_by_name(self):
        c = self.file()
        c["transmission"] = {"url": "http://10.0.0.9:9091"}
        self.write(c)
        with mock.patch.object(S.Service, "test_client",
                               lambda s, k: (True, ["OK transmission: Transmission 4.0.6 answered"])):
            code, _, h = self.req("POST", "/settings/test", self.html(self.ck), {"client": "transmission"})
        self.assertEqual(code, 303)
        self.assertIn("open=transmission", h["Location"])
        self.assertTrue(str(self.flash(h)).startswith("Transmission works: Transmission 4.0.6 answered"),
                        str(self.flash(h)))
        page = self.req("GET", h["Location"].partition("#")[0], self.ck)[1].decode()
        card = page[page.index("id='int-transmission'"):]
        self.assertIn("<p class=ok role=status>Transmission works:", card[:card.index("</details>")])

    def test_client_test_words(self):
        self.assertEqual(S.client_test_words("deluge", "deluge failed the test: refused."),
                         "Deluge failed the test: refused.")
        self.assertEqual(S.client_test_words("rtorrent", "It answered."), "rTorrent: It answered.")

    def test_a_rules_card_confirm_names_rules(self):
        body, slots = S.save_confirm_page({"section": "integration", "block": "queue_clean"}, "x", "", [], [], [])
        self.assertIn("card of Settings → Rules", slots["does"])
        body, slots = S.save_confirm_page({"section": "integration", "block": "plex"}, "x", "", [], [], [])
        self.assertIn("card of Settings → Integrations", slots["does"])

    def test_not_set_without_a_default(self):
        self.assertTrue(S.no_default("transmission.url"))
        self.assertTrue(S.no_default("instances.radarr.url"))
        self.assertFalse(S.no_default("transmission.timeout"))        # 20 when left out
        self.assertFalse(S.no_default("qbit.password_env"))           # a blank takes the name shown
        self.assertFalse(S.no_default("service.jobs.audit.at"))
        before = self.file()
        path = self.svc.config_path

        def mut(c):
            c["transmission"] = {"url": "http://10.0.0.9:9091"}
        ws = S.config_change_words(path, mut)
        self.assertTrue(any(w.endswith("not set → http://10.0.0.9:9091") for w in ws), ws)
        self.assertEqual(self.file(), before)


class LibraryRefusals(Served):
    """3.8, 3.13"""
    def test_remove_shows_where_it_is_named_and_comes_back_to_its_row(self):
        c = self.file()
        c.setdefault("queue_clean", {})["protected_libraries"] = ["sonarr-kids"]
        self.write(c)
        page = self.req("GET", "/settings?tab=libraries", self.ck)[1].decode()
        row = page[page.index("id='rmlib-sonarr-kids'"):]
        row = row[:row.index("</tr>")]
        self.assertNotIn("Remove…", row)
        self.assertIn("Off: still named in <a href='/settings?tab=rules&amp;open=queue_clean#int-queue_clean'>"
                      "Queue cleaning&#x27;s protected libraries (Settings → Rules)</a>", row)
        # a scripted post is still refused, and comes back to the row with its fold open
        code, _, h = self.save({"section": "instance_remove", "instance": "sonarr-kids"}, confirmed=False)
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/settings?tab=libraries&remove=sonarr-kids&error="), h["Location"])
        self.assertTrue(h["Location"].endswith("#rmlib-sonarr-kids"))
        page = self.req("GET", h["Location"].partition("#")[0], self.ck)[1].decode()
        self.assertIn("<details class=hfold open><summary>Remove a library", page)
        row = page[page.index("id='rmlib-sonarr-kids'"):]
        self.assertIn("<p class=bad><bdi class=libn>sonarr-kids</bdi> is still named in", row[:row.index("</tr>")])
        self.assertIn("sonarr-kids", self.file()["instances"])

    def test_the_remove_confirm_cancel_goes_back_to_the_row(self):
        code, body, _ = self.save({"section": "instance_remove", "instance": "sonarr-kids"}, confirmed=False)
        self.assertEqual(code, 200)
        self.assertIn("href='/settings?tab=libraries&amp;remove=sonarr-kids#rmlib-sonarr-kids'>Cancel", body.decode())

    def test_read_only_grayed_for_a_leaving_soon_library(self):
        m = {"mode": "tiered", "ladder": "standard", "app": "radarr", "kind": "tiered", "ls_listed": True,
             "offered": [("protect", ""), ("addon", ""), ("tiered", ""), ("anime", "")]}
        h = S.libraries_mode_select("radarr", m, ["standard"])
        self.assertIn("<option value=protect disabled>Read only (not while Leaving Soon lists it)</option>", h)
        # K10: the reason is its own muted line, under the row's per-title copies (libraries_ls_note)
        self.assertNotIn("Leaving Soon uses", h)
        self.assertEqual("<div class='mut fhelp'>Can't switch to Read only while Leaving Soon uses radarr: take "
                         "it out on <a class=nw href='/settings?tab=rules&amp;open=leaving_soon#ls-libraries'>Settings → "
                         "Rules</a> first.</div>", S.libraries_ls_note("radarr", m))
        m["ls_listed"] = False
        self.assertEqual("", S.libraries_ls_note("radarr", m))
        self.assertIn("<option value=protect>Read only</option>", S.libraries_mode_select("radarr", m, ["standard"]))
        cfg = {"leaving_soon": {"enabled": True, "libraries": {"radarr": {}}}}
        self.assertTrue(S.ls_blocks_read_only(cfg, "radarr"))
        self.assertFalse(S.ls_blocks_read_only(cfg, "sonarr"))
        cfg["leaving_soon"]["enabled"] = False
        self.assertFalse(S.ls_blocks_read_only(cfg, "radarr"))

    def test_the_refusal_says_the_rule_once_with_its_link(self):
        t = S.flash_text(S.config_refusal_words("config: leaving_soon.libraries names 'radarr', a protected "
                                                "library: it is never changed, so a title could never leave it"))
        self.assertEqual(str(t), "Not saved: radarr is Read only and is in Leaving Soon's libraries (Settings → "
                                 "Rules): a library can't be both. Take it out there first. Your other changes weren't "
                                 "saved either: make them again.")
        self.assertIn("leaving_soon.libraries names", t.detail)       # the exact line kept, under it
        self.assertEqual(t.fix, "ls_libraries")
        self.assertNotIn("Leaving_soon", str(t))
        self.assertNotIn("then make it Read only", str(t))     # fits a save that didn't change the type too
        self.assertIn("a library can't be both", S.config_refusal_words(
            "config: leaving_soon.libraries names 'radarr', a protected library", mode="file"))

    def test_served_read_only_grayed_and_a_scripted_pick_refused_on_libraries(self):
        c = self.file()
        lib = next(n for n, i in c["instances"].items() if i.get("mode") != "protect")
        c["leaving_soon"] = {"enabled": True, "libraries": {lib: {}}}
        c["plex"] = {"url": "http://127.0.0.1:9"}                # Leaving Soon needs a media server block
        self.write(c)
        page = self.req("GET", "/settings?tab=libraries", self.ck)[1].decode()
        sel = page[page.index(f"<select name='mode_{lib}'"):]
        sel = sel[:sel.index("</select>")]
        self.assertIn("<option value=protect disabled>Read only (not while Leaving Soon lists it)</option>", sel)
        before = self.raw()
        code, _, h = self.save({"section": "general", "tab": "libraries", f"mode_{lib}": "protect"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/settings?tab=libraries&error="), h["Location"])
        t = self.flash(h)
        self.assertEqual(t.fix, "ls_libraries")
        self.assertIn(f"Not saved: {lib} is Read only and is in Leaving Soon's libraries", str(t))
        self.assertEqual(self.raw(), before)

    def test_ranks_of_your_own_say_remove_them_on_organize_first(self):
        # final review 1.0.9 L4: a Managed library with ranks of its own (custom_tiers) made Read only or Language
        # guards only stays refused (fail closed), and the refusal says what to do, with a link to Organize
        c = self.file()
        lib = next(n for n, i in c["instances"].items() if i.get("mode") == "tiered")
        c["instances"][lib]["custom_tiers"] = [{"name": "Favorites", "groups": ["ZZTOP"], "score": 3450}]
        self.write(c)
        before = self.raw()
        for mode in ("protect", "addon"):
            with self.subTest(mode=mode):
                code, _, h = self.save({"section": "general", "tab": "libraries", f"mode_{lib}": mode})
                self.assertEqual(code, 303)
                self.assertTrue(h["Location"].startswith("/settings?tab=libraries&error="), h["Location"])
                t = self.flash(h)
                self.assertEqual(str(t), f"Not saved: {lib} has ranks of your own, and only a Managed library can "
                                         "have them. To make it Read only or Language guards only, first remove its "
                                         "ranks on the Ladder (Your own ranks: Remove… on each) and apply that on Changes to "
                                         "apply, then change its type here. Your other changes weren't saved either: "
                                         "make them again.")
                self.assertEqual(t.fix, "organize")
                self.assertEqual(S.FLASH_FIXES[t.fix][0], "/ladder")            # 1.1.2: Organize is the Ladder
                self.assertNotIn("custom_tiers", str(t))                  # the config word only in the exact line
                self.assertIn("custom_tiers", t.detail)
                self.assertEqual(self.raw(), before)
        # a hand edit to Read only: the file's words say to set it back, then remove the ranks
        w = S.config_refusal_words(f"config: instance {lib} has ranks of your own (custom_tiers), which only a "
                                   "Managed (tiered) library can have, not a protect one", mode="file")
        self.assertIn(f"Library {lib} has ranks of your own", w)
        self.assertIn("Set it back to Managed, remove its ranks on the Ladder", w)


class LockedForms(unittest.TestCase):
    """3.F10, 1.F65"""
    def test_off_words_beside_a_card_button_and_the_banner_names_it(self):
        v = {"staged": True, "staged_n": 1, "staged_paths": ["transmission"], "blocks": {}}
        h = S.render_config_tab("integrations", v, True)
        card = h[h.index("id='int-transmission'"):]
        card = card[:card.index("</form>")]
        self.assertIn("<fieldset disabled class=locked>", card)
        self.assertIn("<span class='mut why'>Off: Changes holds a staged edit of the same setting (see above)</span>",
                      card)
        self.assertIn("The forms marked “Off” below (Transmission) set what", h)
        other = h[h.index("id='int-deluge'"):]
        self.assertNotIn("Off: Changes holds", other[:other.index("</form>")])

    def test_a_locked_remove_opens_its_fold_and_says_off(self):
        modes = {"radarr": {"mode": "tiered", "app": "radarr", "ladder": "standard"},
                 "sonarr-kids": {"mode": "protect", "app": "sonarr"}}
        v = {"staged": True, "staged_n": 1, "staged_paths": ["instances.sonarr-kids"], "modes": modes}
        h = S.render_config_tab("libraries", v, True)
        self.assertIn("<details class=hfold open><summary>Remove a library", h)
        row = h[h.index("id='rmlib-sonarr-kids'"):]
        self.assertIn("Off: Changes holds a staged edit of the same setting", row[:row.index("</tr>")])
        self.assertIn("The forms marked “Off” below (Remove sonarr-kids) set what", h)
        v["staged_paths"] = ["notify"]
        self.assertIn("<details class=hfold><summary>Remove a library", S.render_config_tab("libraries", v, True))

    def test_queue_cleaning_without_a_block(self):
        h = S._integration_card("queue_clean", None, None, None)
        self.assertIn("pill p-mut'>Removals off · default rules<", h)
        self.assertIn("Saving any one rule here (Save…) turns the Queue page&#x27;s bulk Remove on", h)
        self.assertNotIn("'>Off<", h)
        self.assertIn("pill p-mut'>Off<", S._integration_card("leaving_soon", None, None, None))
        # 1.0.6 §9.3: "removals stay off" is said once, in the card's lead, not again in this line
        off = S._integration_card("queue_clean", None, None, None, rule_on=False)
        self.assertNotIn("removals by the job stay off", off)
        self.assertEqual(off.count("Removals stay off until you turn them on"), 1)

    def test_queue_cleaning_without_a_block_while_the_job_removes(self):
        # the Schedule job's remove tick on: it removes by the defaults, and the card says so
        h = S._integration_card("queue_clean", None, None, None, rule_on=True)
        self.assertIn("pill p-ok'>Removals on · default rules<", h)
        self.assertNotIn("removals off", h)
        self.assertNotIn("stay off", h)
        self.assertIn("The Queue cleaning job removes by these defaults now (Settings → Schedule).", h)

    def test_the_banner_names_add_forms_and_library_types(self):
        self.assertEqual(S.locked_form_name({"section": "notify_add"}), "Add a target")
        self.assertEqual(S.locked_form_name({"section": "notify_remove"}), "Remove a target")
        self.assertEqual(S.locked_form_name({"section": "instance_add"}), "Add a library")
        self.assertEqual(S.locked_form_name({"section": "general"}, "libraries"), "Library types")
        self.assertEqual(S.locked_form_name({"section": "general"}, "general"), "General")
        v = {"staged": True, "staged_n": 1, "staged_paths": ["notify"], "notify": {"targets": []}}
        h = S.render_config_tab("notifications", v, True)
        if "<fieldset disabled class=locked>" in h:
            self.assertNotIn("below () set", h)
            self.assertIn("Add a target", h[h.index("The forms marked"):h.index("set what")])

    def test_the_banner_without_a_name_keeps_its_words(self):
        v = {"staged": True, "staged_n": 1, "staged_paths": ["transmission"], "blocks": {}}
        with mock.patch.object(S, "locked_form_name", lambda got, tab="": ""):
            h = S.render_config_tab("integrations", v, True)
        self.assertIn("The forms marked “Off” below set what", h)
        self.assertNotIn("below () set", h)


class QueueBulkOff(Served):
    def test_bulk_remove_says_one_rule_saved_turns_it_on(self):
        why = self.svc.queue_bulk_off()
        self.assertIn("saving any one rule on Settings → Rules → Queue cleaning rules turns it on", why)
        self.assertNotIn("queue_clean", why)
        self.assertIs(why, S.QUEUE_RULES_UNSAVED)
        self.assertIn(S.PRIVATE_TRACKERS_HREF, S.bulk_off_link(why))


class Words(unittest.TestCase):
    """1.F25, 1.35, 1.F22, 1.F20, 1.F23, 1.F26"""
    def test_rules_lead_and_its_jobs(self):
        lead = S.settings_tab_lead("rules")
        self.assertIn("Saving here changes nothing in Radarr, Sonarr or any other app. Queue rules "
                      "sort the Queue page right away. Removals and Leaving Soon act once their job "
                      "is on.", lead)
        self.assertNotIn("Saving changes nothing", lead)
        for tab in S.SETTINGS_TAB_LEAD:                          # opt-1026: one paragraph, no line for each sentence
            got = S.settings_tab_lead(tab)
            self.assertEqual((got.count("<p"), got.count("<span"), got.count("<br"), got.count("\n")), (1, 0, 0, 0), tab)

    def test_a_result_box_has_even_room_around_its_button(self):
        """opt-1026: div.pline's margin came later and won over .flashfix alone, so the button sat 6 px from the words"""
        self.assertIn("<div class='pline flashfix'>", S.flash_html(S.flash_text("Saved. " + S.BACKUP_KEPT_WORDS)))
        self.assertRegex(S.css_bytes()[0].decode(), r"div\.pline\.flashfix\{margin:12px 0 10px\}")
        h = S.render_integration_forms({"blocks": {}}, rules=True)
        self.assertIn(f"<a href='{S.schedule_href('queue-clean')}'>Queue cleaning</a>", h)
        self.assertIn(f"<a href='{S.schedule_href('leaving-soon')}'>Leaving Soon</a>", h)

    def schedule(self, jobs, blocks):
        cfg = {"service": {"jobs": jobs}}
        v = {"jobs": S.service_config(cfg)["jobs"], "blocks": blocks, "sweep": {}}
        h = S.render_config_tab("schedule", v, True)
        return dict(re.findall(r"<summary><b>([^<]*)</b> <span class='mut scnt'[^>]*>([^<]*)</span>", h))

    def test_writers_count_what_changes_things(self):
        blocks = {k: {"url": "http://x:1"} for k in ("qbit", "sab", "plex", "bazarr", "tautulli", "seerr")}
        got = self.schedule({"queue-clean": {"enabled": True}}, blocks)
        w = got[S.SCHEDULE_WRITERS_GROUP]
        self.assertRegex(w, r"^\d+ of \d+ on · \d+ can change your apps")
        on, changing = map(int, re.match(r"^(\d+) of \d+ on · (\d+)", w).groups())
        got2 = self.schedule({"queue-clean": {"enabled": True, "apply": True}}, blocks)
        on2, changing2 = map(int, re.match(r"^(\d+) of \d+ on · (\d+)", got2[S.SCHEDULE_WRITERS_GROUP]).groups())
        self.assertEqual(on, on2)
        self.assertEqual(changing2, changing + 1)       # the remove tick is what makes it change things

    def test_needs_an_app_counts_every_job(self):
        got = self.schedule({}, {})
        w = got["Needs an app first"]
        self.assertRegex(w, r"^\d+ of \d+ jobs are ticked but wait for an app you haven(?:'|&#x27;)t set up|^0 of \d+ ticked. Each needs an app first")
        self.assertNotRegex(w, r"\d+ running")         # never claims a job in it runs

    def test_4k_rows_say_none_on_a_4k_library(self):
        for mode in ("protect", "addon", "tiered"):
            self.assertEqual(S.variants_settable("radarr-4k", {"mode": mode, "is_4k": True}),
                             "Styles (Keep, Efficient): none on a 4K library.")
        self.assertIn("for a Managed library only", S.variants_settable("radarr", {"mode": "protect",
                                                                                   "is_4k": False}))

    def test_preview_without_a_target(self):
        pv = {"digest": {"title": "t", "body": "b"}}
        self.assertIn("Nothing is sent yet: add a target above.", S.render_notify_preview(pv, 0))
        self.assertNotIn("Nothing is sent yet", S.render_notify_preview(pv, 1))
        self.assertIn("What would be sent now", S.render_notify_preview(pv, 1))

    def test_a_staged_import_links_changes(self):
        rec = {"id": "0123456789abcdef", "source": "decluttarr", "at": "2026-12-09T10:00:00",
               "result": {"proposal": {"blocks": {"queue_clean": {"stalled_strikes": 3}}}, "mapped": []}}
        fresh = S.render_import_tab({"import": rec}, True)
        self.assertIn("Nothing has changed yet.", fresh)
        self.assertIn("<button class=pri>Stage these</button>", fresh)
        staged = S.render_import_tab({"import": rec, "import_staged": True}, True)
        self.assertIn("<a class=btn href='/changes'>Staged on Changes →</a>", staged)
        self.assertNotIn("Stage these</button>", staged)
        self.assertNotIn("name=part", staged)
        self.assertNotIn("Nothing has changed yet.", staged)


class BigDemo(unittest.TestCase):
    """[demo hides it] 1.F23, 1.F24; the Rules and Schedule words on a real-sized install. The demo is live only
    for this class: while it is, no connection but its own is allowed, and the classes above serve their own page"""
    @classmethod
    def setUpClass(cls):
        global DEMO
        DEMO = big_demo()

    @classmethod
    def tearDownClass(cls):
        DEMO.close()

    def test_preview_with_no_target(self):
        st, page = get(DEMO.port, "/settings?tab=notifications")
        self.assertEqual(st, 200)
        self.assertIn("No notification targets yet", page)
        pv = text(page[page.index("id=notify-preview"):])
        self.assertIn("Nothing is sent yet: add a target above.", pv)

    def test_look_for_apps_keeps_its_heading_when_it_fails(self):
        for v in ({"detect_error": "timed out"}, {"detected": {"error": "the appdata share can't be read"}}):
            with self.subTest(v=v):
                h = S.render_detect_bar(dict(v, method="local"))
                self.assertIn("<h3>Look for apps on this server</h3><p class=warn>Looking for apps failed: ", h)

    def test_look_for_apps_counts_only_answers(self):
        st, page = get(DEMO.port, "/settings?tab=integrations&detect=1")
        self.assertEqual(st, 200)
        panel = page[page.index("<div class=findpanel"):]
        panel = panel[:panel.index("</div>")]
        self.assertIn("<h3>Look for apps on this server</h3>", panel)
        self.assertIn("1 app found, not set up yet", panel)
        self.assertIn("1 folder found that didn&#x27;t answer on its usual port: <a href='/settings?tab=integrations"
                      "&amp;open=emby#int-emby'>emby</a>", panel)
        emby = page[page.index("id='int-emby'"):]
        self.assertIn("pill p-mut'>Folder found, no answer<", emby[:emby.index("</summary>")])
        bz = page[page.index("id='int-bazarr'"):]
        self.assertIn("pill p-find'>Found on this server<", bz[:bz.index("</summary>")])

    def test_rules_and_schedule(self):
        st, page = get(DEMO.port, "/settings?tab=rules")
        self.assertIn("Removals off · default rules", page)
        self.assertIn("Saving here changes nothing in Radarr, Sonarr or any other app.", page)
        st, page = get(DEMO.port, "/settings?tab=schedule")
        summ = dict(re.findall(r"<summary><b>([^<]*)</b> <span class='mut scnt'[^>]*>([^<]*)</span>", page))
        self.assertRegex(summ[S.SCHEDULE_WRITERS_GROUP], r"^\d+ of \d+ on · \d+ can change your apps")
        self.assertRegex(summ["Needs an app first"], r"^\d+ of \d+ jobs are ticked but wait for an app you haven(?:'|&#x27;)t set up")


if __name__ == "__main__":
    unittest.main()
