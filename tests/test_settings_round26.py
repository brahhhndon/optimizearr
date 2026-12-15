"""Round 26, Settings (Batch K): a save with no edits is a note, keys show a job's recent read, the Libraries rows'
config-file rules and Leaving Soon note, the Add form, Save rows, the card's Remove last, the card's Edit/Set up
label, the mute and roll back confirms, the digest time, import lines without the group's name, and the CSS that
lays the card's key row, the tick-box groups and the steps still to do. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, os, re, sys, unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def fake(jobs=None, fleet=None):
    return SimpleNamespace(jobs=jobs or {}, report=lambda name: fleet if name == "fleet" else None)


class KeysShowARecentRead(unittest.TestCase):
    """K3: a key a job read since it was saved says it works, named by the job"""

    def test_a_job_that_needs_the_app_and_finished_ok_counts(self):
        r = {"env": "SAB_API_KEY", "kind": "sab", "state": "saved", "saved": "2026-12-01T10:00:00"}
        svc = fake(jobs={"usenet-audit": {"last": "2026-12-14T06:00:00", "rc": 0}})
        rd = S.Service.key_last_read(svc, r)
        self.assertEqual(rd["at"], "2026-12-14T06:00:00")
        self.assertEqual(rd["by"], S.job_label("usenet-audit")[0])
        cls, words = S.key_pill(dict(r, read=rd), now=datetime.datetime(2026, 12, 14, 10, 0))
        self.assertEqual(cls, "ok")
        self.assertIn("works (" + rd["by"] + " read it <span class=nw>4 h ago)</span>", words)

    def test_a_failed_run_or_one_before_the_save_does_not(self):
        r = {"env": "SAB_API_KEY", "kind": "sab", "state": "saved", "saved": "2026-12-14T08:00:00"}
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"usenet-audit": {"last": "2026-12-14T09:00:00",
                                                                              "rc": 1}}), r))
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"usenet-audit": {"last": "2026-12-14T06:00:00",
                                                                              "rc": 0}}), r))

    def test_a_library_key_counts_only_when_the_apps_check_reached_it(self):
        r = {"env": "RADARR_API_KEY", "kind": "arr", "state": "saved", "saved": "2026-12-01T10:00:00",
             "labels": ["Radarr API key (library: radarr)"]}
        ok = {"at": "2026-12-14T07:00:00", "instances": {"radarr": {"version": "5.20"}}, "unreachable": []}
        self.assertEqual(S.Service.key_last_read(fake(jobs={"fleet": {"rc": 0}}, fleet=ok), r)["at"],
                         "2026-12-14T07:00:00")
        down = dict(ok, unreachable=["radarr"])
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"fleet": {"rc": 0}}, fleet=down), r))
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"fleet": {"rc": 2}}, fleet=ok), r))

    def test_a_notify_secret_or_a_failed_test_since_is_left_alone(self):
        r = {"env": "NTFY_URL", "kind": "notify", "state": "saved", "saved": "2026-12-01T10:00:00"}
        self.assertIsNone(S.Service.key_last_read(fake(jobs={"usenet-audit": {"last": "2026-12-14", "rc": 0}}), r))
        bad = {"env": "SAB_API_KEY", "kind": "sab", "state": "saved", "saved": "2026-12-01T10:00:00",
               "test": {"ok": False, "at": "2026-12-14T09:00:00"},
               "read": {"by": "Usenet check", "at": "2026-12-14T06:00:00"}}
        cls, words = S.key_pill(bad, now=datetime.datetime(2026, 12, 14, 10, 0))
        self.assertNotEqual(cls, "ok")
        self.assertNotIn("read it", words)


class ConfirmWords(unittest.TestCase):
    def test_k22_mute_names_the_alert_not_its_key(self):
        h = S.mute_confirm("weekly", "1")
        self.assertIn("<h2>Mute the weekly report for 1 day?</h2>", h)
        self.assertIn("Its alert key: <code>weekly</code>", h)
        self.assertIn("<h2>Mute the daily digest for 7 days?</h2>", S.mute_confirm("digest", "7"))

    def test_k25_a_backup_is_named_by_its_date(self):
        now = datetime.datetime(2026, 12, 15, 12, 0)
        self.assertEqual(S.backup_when_words("instances-20261215-003300.json", now), "Dec 15 00:33")
        self.assertEqual(S.backup_when_words("instances-20251102-040000.json", now), "Nov 2, 2025 04:00")
        self.assertEqual(S.backup_when_words("odd.json", now), "odd.json")
        h = S.rollback_confirm("instances-20261215-003300.json", 2, ["Schedule: on → off"])
        self.assertRegex(h, r"<h2>Roll the config back to Dec 15(, \d{4})? 00:33\?</h2>")
        self.assertLess(h.index("go back to how they were"), h.index("What changes (now → after roll back):"))
        self.assertIn("The backup: <code>instances-20261215-003300.json</code>", h)


class LibrariesAndCards(unittest.TestCase):
    def test_k10_the_leaving_soon_note_is_its_own_line(self):
        m = {"ls_listed": True, "mode": "manage", "kind": "x265"}
        h = S.libraries_ls_note("radarr", m)
        self.assertIn("Can't switch to Read only while Leaving Soon uses radarr", h)
        self.assertIn("class='mut fhelp'", h)
        self.assertEqual(S.libraries_ls_note("radarr", dict(m, ls_listed=False)), "")

    def test_k27_static_method_is_one_linked_line(self):
        h = S.conn_static_line("add each one by its address")
        self.assertTrue(h.startswith("Method is Static: add each one by its address (change it on "))
        self.assertIn("href='/settings?tab=general#connection'", h)

    def test_k17_a_step_still_to_do_is_an_amber_circle(self):
        h = S.datefix_parts_html([(True, "a"), (None, "b"), (False, "c")])
        self.assertIn("<li class=wok><span aria-hidden=true>✓</span>", h)
        self.assertIn("<li class=wtodo><span aria-hidden=true>○</span> <span class=sr>not yet: </span>b", h)
        self.assertIn("<li class=wno><span aria-hidden=true>✗</span> <span class=sr>failed: </span>c", h)
        self.assertIn("ul.wneeds>li.wtodo>span[aria-hidden]{color:var(--warn)}", S.CSS)

    def test_k13_k19_k20_card_save_row_remove_last_and_edit(self):
        h = S._integration_card("qbit", {"url": "http://q:8080", "api_key_env": "QBIT_API_KEY"}, None, None)
        self.assertIn("<span class='btn small iact'>Edit</span>", h)
        self.assertIn("<div class=saverow><button>Save…</button></div></form>", h)
        rm = h.index("<div class='keyforms irm'>")
        self.assertGreater(rm, h.index("<div class=saverow>"))
        self.assertNotIn("<form", h[h.index("</form>", rm) + 7:])        # nothing to press after Remove…
        self.assertIn("<span class='btn small iact'>Set up</span>", S._integration_card("qbit", None, None, None))

    def test_k23_k24_notifications_tab(self):
        h = S.render_config_tab("notifications", {"notify": {}, "notify_log": [
            {"at": "2026-12-14T10:00:00", "key": "weekly", "sent": True}]}, True)
        self.assertIn("lists what was sent to a target that has since been removed", h)
        self.assertNotIn("has since been removed", S.render_config_tab("notifications", {"notify": {}}, True))
        self.assertRegex(h, r"<input name=digest_at value='08:00' size=5 maxlength=5 class='w5 hhmm' "
                            r"inputmode=numeric pattern='\(\[01\]\?")
        self.assertNotIn("type=time", h)


class CssRules(unittest.TestCase):
    def test_round26_settings_rules_are_in_the_sheet(self):
        for rule in ("table.libs select[name^='mode_']{width:22em;max-width:100%}",
                     "details.icard fieldset.picks{border:1px solid var(--line)",
                     ">select,>textarea)>input[type=number]{width:8.5em;justify-self:start}",
                     "div.keyforms .keyrow.kgrid{display:grid;grid-template-columns:var(--lw,220px) minmax(0,440px)",
                     "div.keyforms.irm{border-top:1px solid var(--line)",
                     "input[type=file]::file-selector-button{",
                     "table.cards.libs td:not(:first-child)::before{display:block",
                     "p.help.warn{color:var(--warn)}"):
            self.assertIn(rule, S.CSS, rule)


class QcHints(unittest.TestCase):
    def test_k16_every_category_hint_starts_with_a_capital(self):
        for k, v in S.QC_CATEGORY_HINT.items():
            self.assertTrue(v[:1].isupper(), k)


class ImportLines(unittest.TestCase):
    def test_k26_a_line_leaves_out_the_group_name_its_heading_says(self):
        h = S.import_part_words("queue_clean", [{"to": "queue_clean.ignore_clients", "from": "x.y", "value": ["a"]}])
        self.assertIn("<li>Ignore clients: <b>a</b>", h)
        self.assertNotIn("Queue cleaning: Ignore clients", h)


class NothingToSave(unittest.TestCase):
    def test_k1_words(self):
        e = S.NothingToSave()
        self.assertIsInstance(e, ValueError)
        self.assertEqual(e.words, S.NOTHING_TO_SAVE_WORDS)
        self.assertIn("<h2>Nothing to save</h2>", S.NOTHING_TO_SAVE_BODY)


if __name__ == "__main__":
    unittest.main()
