"""1.0.4 UX, package P08: Undo an apply (Backups, Compare, Restore…) and Config backups.

- 3.7 / 4.F14 / 3.F42: one group per backup headed "Before the Apply …: N changes in M libraries", one library per
  line with a labeled Compare link (none on a library's newest copy) and a Restore… button with its own aria-label;
  a link to Config backups. No "Undo this whole Apply…" (not built: DECISIONS).
- 1.18 / 1.F14 / 3.F28: a backup is never compared with itself (the page says why, not a green "No difference"); the
  default "with" is the next newer backup; the heading says the compare is between two backups and points to
  Restore…'s own dry run; the library menu lists only libraries both backups hold and names the ones left out.
- 7.18 / 1.F62 / 1.F78: tables per area in plain words, "Show N more" instead of a silent cut at 40, a case-only
  rename is one "renamed" change, the command folded, Restore… hidden when nothing differs.
- 4.F15 / 4.F27: arrtool's restore dry run counts the titles that go back to their old profile, and the confirm and
  its tick sentence say it; the dry run is open; Config backups linked; "this Apply" only for pre-apply backups; the
  upgrade search's hold said truly.
- 3.F27: the Applied and checked card names its backup and links Undo an apply.
- 7.15: with staged edits, one line names the weekly Format and profile backup job and why there is no button.
- 6.10 (+ext) / 6.F15 / 1.F66: each config save keeps a one-line summary shown in the list (older copies still
  list), the Diff uses plain names and "not set", marks the open row, has Close and Roll back…, explains the check a
  roll back needs; no Roll back… is off warning when there is nothing to roll back; Changes linked once."""
import json
import os
import re
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_access_and_bundle as A  # noqa: E402
import test_adversarial as RV  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None


def bk(name, insts, summary=None):
    label, ts = re.match(r"(pre-apply|pre-restore|backup)-(\d{8}-\d{6})", name).groups()
    return {"name": name, "label": label, "ts": ts, "instances": list(insts), "summary": summary,
            "at": f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[9:11]}:{ts[11:13]}:{ts[13:15]}", "path": "/x/" + name}


def snap(inst="radarr", fmts=("x265 SEV",), scores=None, upgrade=True, pm=None):
    return {"instance": inst, "app": "radarr", "version": "6.4.4",
            "customformat": [{"id": k + 1, "name": f, "specifications": []} for k, f in enumerate(fmts)],
            "qualityprofile": [{"id": 1, "name": "HD", "cutoff": 7, "upgradeAllowed": upgrade, "minFormatScore": 0,
                                "formatItems": [{"name": n, "score": v} for n, v in (scores or {}).items()],
                                "items": []}],
            "qualitydefinition": [], "config/naming": {"id": 1}, "config/mediamanagement": {"id": 1},
            "profile_map": pm or {"1": 1}}


class BackupList(unittest.TestCase):
    BS = [bk("pre-apply-20261214-195100", ["radarr", "sonarr"], {"changes": 5, "libraries": 2}),
          bk("pre-restore-20261213-120000", ["radarr"]),
          bk("backup-20261210-030500", ["radarr", "sonarr", "radarr-4k"])]

    def test_one_group_per_backup_labeled_with_its_apply(self):
        h = S.render_backups(self.BS, protected={"radarr-4k"})
        t = text(h)
        self.assertIn("Before the Apply", t)
        self.assertIn(": 5 changes in 2 libraries", t)
        self.assertIn("Before a Restore", t)
        self.assertIn("Backup taken", t)
        self.assertEqual(h.count("class=bkgrp"), 3)
        self.assertIn("href='/settings?tab=general#config-backups'", h)        # Config backups linked
        self.assertNotIn("whole Apply", h)                                     # not built (DECISIONS)

    def test_restore_buttons_have_unique_labels_and_one_library_per_line(self):
        h = S.render_backups(self.BS, protected={"radarr-4k"})
        labels = re.findall(r"aria-label='(Restore [^']+)'", h)
        self.assertEqual(len(labels), 5)                                       # radarr-4k is read only
        self.assertEqual(len(set(labels)), len(labels))
        self.assertIn("Restore radarr from pre-apply-20261214-195100", labels)
        self.assertIn("<td data-label='Library' class=nw><div class=v>radarr</div></td>", h)

    def test_compare_link_is_labeled_and_never_on_the_newest_copy(self):
        h = S.render_backups(self.BS)
        links = re.findall(r"href='/backups\?a=([^&]+)&amp;b=next&amp;instance=([^#']+)#compare'", h)
        # radarr: the two older backups; sonarr: the oldest one; radarr-4k: only one copy
        self.assertEqual(sorted(links), sorted([("pre-restore-20261213-120000", "radarr"),
                                                ("backup-20261210-030500", "radarr"),
                                                ("backup-20261210-030500", "sonarr")]))
        self.assertIn(">Compare with the next backup</a>", h)
        self.assertNotIn("b=latest&amp;instance", h)
        self.assertIn("No Compare for a library's newest copy: nothing newer was saved. To see what the Apply after "
                      "it changed, press Restore…: its first page only shows a dry run and changes nothing.", h)
        self.assertIn("nothing newer was saved. To see what would change now, press Restore…", h)   # backup-…

    def test_older_backups_fold(self):
        many = [bk(f"backup-202612{d:02d}-030500", ["radarr"]) for d in range(20, 8, -1)]
        h = S.render_backups(many)
        self.assertIn(f"<summary>{len(many) - S.BACKUPS_OPEN} older backups</summary>", h)

    def test_compare_menu_lists_libraries_two_backups_hold(self):
        h = S.render_backups(self.BS)
        menu = re.search(r"<select name=instance>(.*?)</select>", h).group(1)
        self.assertNotIn("radarr-4k", menu)                                    # one backup only
        self.assertIn("sonarr", menu)

    def test_compare_menu_after_a_compare_names_the_backup_that_lacks_a_library(self):
        cmp = {"a": "backup-20261210-030500", "b": "pre-restore-20261213-120000", "instance": "radarr",
               "app": "radarr", "version_a": "6", "version_b": "6", "restore": "arrtool restore x --only radarr",
               "diff": S.backup_diff(snap(), snap(upgrade=False))}
        h = S.render_backups(self.BS, cmp)
        menu = re.search(r"<select name=instance>(.*?)</select>", h).group(1)
        self.assertEqual(re.findall(r"<option[^>]*>([^<]+)</option>", menu), ["radarr"])
        self.assertIn("radarr-4k, sonarr (not in pre-restore-20261213-120000)", text(h))

    def test_staged_note_said_once_naming_the_weekly_job(self):
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True), mock.patch.object(S, "STAGED_FN", lambda: True):
            bn_job = {"enabled": False}
            arr = S.render_backup_check(None, {"enabled": False})
            h = S.render_backups(self.BS, job=bn_job, arr_backups=arr)
        t = text(h)
        self.assertEqual(t.count("staged changes"), 1)            # A7: the reason once, beside the grayed button
        self.assertEqual(h.count("disabled>Turn on and run now…"), 1)
        self.assertIn("weekly Format and profile backup job", t)
        self.assertNotIn("No Take a backup now here", t)
        self.assertIn("The Radarr and Sonarr backup check opens", t)
        self.assertIn("each week", S.JOB_BLURB["backup"][1])                 # Round 26 J10 wording               # the job's own words agree


class Compare(A.PageBase):
    write = A.Backups.write

    def setUp(self):
        super().setUp()
        self.start()
        self.write("backup-20261201-010101", "radarr", snap())
        self.write("pre-apply-20261205-010101", "radarr", snap(upgrade=False))
        self.write("pre-apply-20261205-010101", "sonarr", snap(inst="sonarr"))
        self.write("pre-apply-20261209-010101", "radarr", snap(fmts=("x265 sev",)))

    def test_never_a_backup_with_itself(self):
        for b in ("next", "latest", "pre-apply-20261209-010101"):
            with self.assertRaises(S.CompareNote):
                self.svc.backup_compare("pre-apply-20261209-010101", b, "radarr")
        code, body, _ = self.req("GET", "/backups?a=pre-apply-20261209-010101&b=latest&instance=radarr", self.html())
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("there is no newer one to compare it with", body)
        self.assertNotIn("No difference", body)

    def test_next_is_the_next_newer_backup_holding_the_library(self):
        self.assertEqual(self.svc.backup_compare("backup-20261201-010101", "next", "radarr")["b"],
                         "pre-apply-20261205-010101")
        self.assertEqual(self.svc.backup_compare("backup-20261201-010101", "latest", "radarr")["b"],
                         "pre-apply-20261209-010101")

    def test_a_library_one_backup_lacks_is_named(self):
        with self.assertRaises(S.CompareNote) as e:
            self.svc.backup_compare("pre-apply-20261205-010101", "pre-apply-20261209-010101", "sonarr")
        self.assertIn("pre-apply-20261209-010101 has no copy of sonarr", str(e.exception))

    def test_heading_points_to_restores_dry_run_and_folds_the_command(self):
        code, body, _ = self.req("GET", "/backups?a=backup-20261201-010101&b=next&instance=radarr", self.html())
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Compare radarr: two backups", body)
        self.assertIn("Between these two backups, not against the library now", body)
        self.assertIn("its page shows a dry run first", body)
        self.assertIn("<details class=cmd><summary>Command line</summary>", body)
        self.assertIn("Upgrades allowed", body)                                 # plain label, not upgradeAllowed
        self.assertNotIn("upgradeAllowed True", body)

    def test_renamed_in_capital_letters_is_one_change(self):
        c = self.svc.backup_compare("pre-apply-20261205-010101", "next", "radarr")
        f = c["diff"]["formats"]
        self.assertEqual(f["renamed"], [["x265 SEV", "x265 sev"]])
        self.assertEqual((f["added"], f["removed"]), ([], []))
        code, body, _ = self.req("GET", "/backups?a=pre-apply-20261205-010101&b=next&instance=radarr", self.html())
        self.assertIn("renamed (capital letters only)", body.decode())
        self.assertIn("x265 SEV → x265 sev", body.decode())


class DiffWords(unittest.TestCase):
    def test_case_rename_in_scores_is_paired(self):
        d = S.backup_diff(snap(scores={"x265 SARTRE": 4200}), snap(scores={"x265 Sartre": 4200}))
        self.assertEqual(d["profiles"]["changed"], [])
        d = S.backup_diff(snap(scores={"x265 SARTRE": 4200}), snap(scores={"x265 Sartre": 4300}))
        s = d["profiles"]["changed"][0]["scores"]
        self.assertEqual(s, [{"format": "x265 Sartre", "renamed_from": "x265 SARTRE", "old": 4200, "new": 4300}])

    def test_more_than_40_scores_say_how_many_more(self):
        a = snap(scores={f"F{k:02d}": k for k in range(50)})
        b = snap(scores={f"F{k:02d}": k + 1 for k in range(50)})
        cmp = {"a": "backup-20261201-010101", "b": "backup-20261202-010101", "instance": "radarr", "app": "radarr",
               "version_a": "6", "version_b": "6", "restore": "x", "diff": S.backup_diff(a, b)}
        h = S.backup_compare_html(cmp, [])
        self.assertIn("Show 10 more", h)            # the page's own fold, not a silent cut
        self.assertEqual(h.count("Score: F"), 50)                                # nothing cut silently

    def test_no_restore_when_nothing_differs(self):
        cmp = {"a": "backup-20261201-010101", "b": "backup-20261202-010101", "instance": "radarr", "app": "radarr",
               "version_a": "6", "version_b": "6", "restore": "x", "diff": S.backup_diff(snap(), snap())}
        h = S.backup_compare_html(cmp, [])
        self.assertNotIn("Restore…</button>", h)
        self.assertIn("nothing to restore between them", h)

    def test_values_in_words(self):
        self.assertEqual([S._v(x) for x in (None, True, False, "", "a")], ["not set", "on", "off", "(empty)", "a"])
        self.assertEqual(S.camel_words("copyUsingHardlinks"), "Copy using hardlinks")


class FakeArr:
    def __init__(self, profiles, items):
        self.profiles, self.items = profiles, items

    def get(self, path):
        return {"/qualityprofile": self.profiles, "/movie": self.items}[path]


class RestoreDryRun(unittest.TestCase):
    def test_arrtool_counts_titles_that_go_back(self):
        s = {"qualityprofile": [{"id": 1, "name": "HD"}, {"id": 2, "name": "Old"}],
             "profile_map": {"1": 1, "2": 2, "3": 2, "4": 1, "99": 2}}
        cli = FakeArr([{"id": 5, "name": "HD"}, {"id": 6, "name": "New"}],
                      [{"id": 1, "qualityProfileId": 5}, {"id": 2, "qualityProfileId": 6},
                       {"id": 3, "qualityProfileId": 6}, {"id": 4, "qualityProfileId": 6}, {"id": 7,
                                                                                            "qualityProfileId": 6}])
        self.assertEqual(T.restore_title_moves(cli, "radarr", s), 3)           # 2, 3 and 4; 99 is gone, 7 unknown
        self.assertEqual(T.restore_titles_line(cli, "radarr", s), "3 titles go back to the profile they had then")
        self.assertEqual(S.restore_titles(T.restore_titles_line(cli, "radarr", s)), 3)

    def test_count_failure_is_said_not_fatal(self):
        class Down:
            def get(self, path):
                raise RuntimeError("GET /qualityprofile: HTTP 503")
        line = T.restore_titles_line(Down(), "radarr", {"profile_map": {"1": 1}})
        self.assertIn("could not count", line)
        self.assertIsNone(S.restore_titles(line))

    def test_confirm_says_the_count_and_keeps_the_dry_run_open(self):
        out = ("===== radarr: 2 custom-format change(s) to restore; profiles, size floors, naming, settings\n"
               "  12 titles go back to the profile they had then\n\ndry run (add --apply).")
        h = S.restore_dry_run_html(out, "radarr")
        self.assertIn("12 titles go back to the profile they had then", h)
        self.assertIn("<details open><summary>What the restore would change", h)
        self.assertEqual(S.restore_understood(out), S.RESTORE_UNDERSTOOD + ", and 12 titles go back to the profile "
                                                                           "they had then")
        self.assertEqual(S.restore_understood("old arrtool output"), S.RESTORE_UNDERSTOOD)

    def test_config_note_links_config_backups_and_says_this_apply_only_after_one(self):
        a = S.restore_config_note(["instances-20261201-010203.json"])
        self.assertIn("<a href='/settings?tab=general#config-backups'>", a)
        self.assertIn("this Apply's changes", a)
        b = S.restore_config_note(None, after_apply=False)
        self.assertNotIn("this Apply", b)
        self.assertIn("upgrade search waits", b)


class RestoreConfirm(A.PageBase):
    write = A.Backups.write

    def test_confirm_page_carries_the_count_in_the_tick(self):
        self.start()
        self.svc.sweep_alive = lambda: False
        self.write("backup-20261201-010101", "radarr", A.snap())
        self.svc.act_runner = lambda argv, timeout: types.SimpleNamespace(
            returncode=0, stderr="", stdout="===== radarr: 1 custom-format change(s) to restore\n"
                                            "  4 titles go back to the profile they had then\n")
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": A.PW, "again": A.PW})
        hd = self.html({"Cookie": h["Set-Cookie"].split(";")[0]})
        code, body, _ = self.req("POST", S.RESTORE_POST, hd, {"backup": "backup-20261201-010101",
                                                              "instance": "radarr"})
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertIn("and 4 titles go back to the profile they had then", body)
        self.assertNotIn("this Apply", body)                                   # not a pre-apply backup
        self.assertIn("held until the config check passes again", body)


class AppliedCard(unittest.TestCase):
    def test_card_links_the_undo(self):
        ap = {"at": "2026-12-14T19:51:00", "by": "admin", "rc": 0, "verify_rc": 0,
              "backup": "pre-apply-20261214-195100"}
        h = S.apply_card(ap, ())
        self.assertIn("Undo: Restore… on <a href='/backups?show=pre-apply-20261214-195100#b-pre-apply-20261214-195100'>"
                      "Undo an apply</a>", h)
        self.assertNotIn("Undo:", S.apply_card(dict(ap, backup=None), ()))

    def test_backup_name_from_the_apply_run(self):
        self.assertEqual(S.apply_backup_from(["x", "backup written to /state/pre-apply-20261214-195100", "y"]),
                         "pre-apply-20261214-195100")
        self.assertIsNone(S.apply_backup_from(["backup written to /state/backup-20261214-195100"]))
        self.assertIsNone(S.apply_backup_from(["backup written to /state/../etc"]))


class ConfigBackups(A.PageBase):
    write = A.Backups.write

    def test_save_keeps_a_summary_and_the_list_shows_it(self):
        self.start()

        def mutate(c):
            c.setdefault("service", {}).setdefault("jobs", {}).setdefault("audit", {})["at"] = "05:17"
        name = self.svc.save_config(mutate, "schedule")
        self.assertTrue(name)
        notes = self.svc.config_backup_notes()
        self.assertEqual(notes[name], "Before a save: Schedule, 1 change")
        self.assertNotIn("05:17", json.dumps(notes))                           # names and counts, never values
        # an older copy without a note still lists
        d = os.path.join(self.svc.state_dir, "config-backups")
        with open(os.path.join(d, "instances-20200101-010101.json"), "w") as fh:
            fh.write("{}")
        rows = self.svc.config_backup_rows()
        self.assertEqual({r["name"]: r["summary"] for r in rows},
                         {name: "Before a save: Schedule, 1 change", "instances-20200101-010101.json": None})
        h = S.render_config_backups(rows)
        self.assertIn("Before a save: Schedule, 1 change", h)
        self.assertIn("not recorded", h)

    def test_summary_words(self):
        self.assertEqual(S.config_save_summary({"notify": {"a": 1}}, {"notify": {"a": 2}, "sweep": {"b": 1}}),
                         "Notifications, Upgrade search, 2 changes")


class ConfigBackupsPage(unittest.TestCase):
    ROWS = [{"name": "instances-20261214-101010.json", "at": "2026-12-14T10:10:10", "size": 900,
             "summary": "Before a save: Schedule, 2 changes"},
            {"name": "instances-20261213-101010.json", "at": "2026-12-13T10:10:10", "size": 900, "summary": None}]

    def test_what_you_changed_from_the_defaults(self):
        """1.3.0 (X4-3): counted first, listed on Show in Diff's table; never an address, a key or a library"""
        self.assertEqual(S.changed_from_defaults({}), [])
        cfg = {"service": {"allowed_hosts": ["secret.example"], "jobs": {"audit": {"at": "02:00"}, "verify": {"at": "03:30"},
                                                                         "queue-clean": {"apply": True}, "sweep": {"enabled": True}}},
               "queue_clean": {"strikes": 9, "min_hours": S.arrtool.QUEUE_CLEAN_DEFAULTS["min_hours"]},
               "plex": {"url": "http://secret.example:32400", "api_key_env": "SECRET_ENV", "timeout": 60},
               "sweep": {"pause": 900, "batch": 7}, "instances": {"radarr": {"mode": "tiered"}},
               "notify": {"targets": [{"ntfy": "secret"}]}, "report_only": {"enabled": True}}
        rows = S.changed_from_defaults(cfg)
        self.assertEqual({r["key"]: (r["live"], r["backup"]) for r in rows}, {
            "service.jobs.audit.at": ("daily at 02:00", "daily at 04:00"), "service.jobs.queue-clean.apply": (True, None),
            "service.jobs.sweep.enabled": (True, False), "queue_clean.strikes": (9, S.arrtool.QUEUE_CLEAN_DEFAULTS["strikes"]),
            "sweep.batch": (7, 5), "report_only.enabled": (True, False)})
        self.assertIsNone(S.changed_from_defaults({"service": {"nope": 1}}))
        h = S.render_config_backups(self.ROWS, defaults=rows)
        self.assertIn("Changed from the defaults: <b>6</b> · <a href='/settings?tab=general&amp;diff=defaults#diff'>Show</a>", h)
        self.assertLess(h.index("Changed from the defaults"), h.index("<table"))
        self.assertNotIn("id=diff", h)
        for have in (self.ROWS, []):
            h = S.render_config_backups(have, {"name": "defaults"}, defaults=rows)
            sec = h[h.index("<section id=diff>"):]
            self.assertIn("<th>now</th><th>default</th>", sec)
            self.assertIn("<td>daily at 02:00</td><td>daily at 04:00</td>", sec)
            self.assertNotIn("Roll back", sec)
        self.assertNotIn("Changed from", S.render_config_backups(self.ROWS))                # not known: not said

    def test_no_warning_without_backups_and_changes_linked_once(self):
        h = S.render_config_backups([], staged=True)
        self.assertNotIn("Roll back… is off", h)
        h = S.render_config_backups(self.ROWS, staged=True)
        self.assertIn("Roll back… is off", h)
        self.assertEqual(h.count("href='/changes'"), 1)
        self.assertNotIn("Review them on Changes", h)

    def test_check_explained(self):
        h = S.render_config_backups(self.ROWS)
        self.assertIn("has to pass the same check a save does", h)
        self.assertNotIn("It must load first", h)

    def test_diff_plain_names_not_set_open_row_close_and_roll_back(self):
        diff = {"name": "instances-20261214-101010.json",
                "rows": [{"key": "service.jobs.audit.at", "live": "05:00", "backup": None},
                         {"key": "sweep.batch", "live": 5, "backup": ""}]}
        h = S.render_config_backups(self.ROWS, diff)
        self.assertIn("Library audit: time", h)
        self.assertIn("title='service.jobs.audit.at'", h)
        self.assertIn("<td>not set</td>", h)
        self.assertIn("<td>(empty)</td>", h)
        self.assertNotIn("<td>-</td>", h)
        # C30 (1.0.8): what replaced it leads, the file name small under it
        self.assertRegex(h, r"<tr class=cur aria-current=true><td>[^<]*(<span[^>]*>[^<]*</span>)? <span class='pill "
                            r"p-mut'>open below</span><div class='mut bkname'><code>instances-20261214-101010.json"
                            r"</code>")
        sec = h[h.index("<section id=diff>"):]
        self.assertIn(">Close</a>", sec)
        self.assertIn("Roll back…", sec)
        staged = S.render_config_backups(self.ROWS, diff, staged=True)
        self.assertNotIn("Roll back…</button></form>", staged[staged.index("<section id=diff>"):])

    def test_key_names(self):
        self.assertEqual(S.config_key_name("instances.radarr.url"), "radarr: address")
        self.assertEqual(S.config_key_name("service.jobs.audit.at"), "Library audit: time")
        self.assertEqual(S.config_area("service.jobs.audit.at"), "Schedule")


class BigDemo(unittest.TestCase):
    """the big demo is built here only: while it serves, no other test server may be dialed"""
    @classmethod
    def setUpClass(cls):
        global DEMO
        DEMO = big_demo()

    @classmethod
    def tearDownClass(cls):
        DEMO.close()

    def test_backups_page(self):
        st, page = get(DEMO.port, "/backups")
        self.assertEqual(st, 200)
        t = text(page)
        self.assertIn("Before the Apply", t)
        self.assertIn("1 change in 1 library", t)
        labels = re.findall(r"aria-label='(Restore [^']+)'", page)
        self.assertTrue(labels)
        self.assertEqual(len(set(labels)), len(labels))

    def test_demo_compare_shows_the_rename_and_the_fold(self):
        bs = DEMO.svc.backups()
        older = bs[-1]
        lib = sorted(set(older["instances"]) & set(bs[0]["instances"]))[0]              # radarr
        st, page = get(DEMO.port, f"/backups?a={older['name']}&b=next&instance={lib}")
        self.assertEqual(st, 200)
        # the demo's first library: a format renamed in capital letters only, 45 scores moved and one setting
        self.assertIn("renamed (capital letters only)", page)
        self.assertIn("Show 6 more", page)
        self.assertEqual(page.count("class=morel"), 1)                         # one fold control, no second cut

    def test_applied_card_links_its_backup(self):
        st, page = get(DEMO.port, "/changes")
        self.assertEqual(st, 200)
        self.assertIn("Undo: Restore… on <a href='/backups?show=pre-apply-", page)


# ------------------------------------------------------------------------------------------------ review fixes
def write_backup(state, name, insts=("radarr",), apply_log=None, journal=None):
    p = os.path.join(state, name)
    os.makedirs(p, exist_ok=True)
    for i in insts:
        with open(os.path.join(p, i + ".json"), "w") as fh:
            json.dump(snap(inst=i), fh)
    if apply_log is not None:
        with open(os.path.join(p, "apply.log"), "w") as fh:
            fh.write(apply_log)
    if journal is not None:
        with open(os.path.join(p, "journal.jsonl"), "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in journal))
    return p


class RunSummary(unittest.TestCase):
    def setUp(self):
        self.tmp = __import__("tempfile").mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def heading(self, name):
        x = bk(name, ["radarr"], S.backup_run_summary(os.path.join(self.tmp, name)))
        return text(S.backup_title(x))

    def test_apply_log_counts_only_libraries_with_changes(self):
        write_backup(self.tmp, "pre-apply-20261214-195100", apply_log=(
            "backup written to /x\n--- applying radarr (3 changes)\n  PUT /customformat/1\n"
            "--- applying sonarr (2 changes)\n--- applying radarr-4k (0 changes)\n--- applying anime (0 changes)\n"
            "APPLY OK\n"))
        self.assertEqual(S.backup_run_summary(os.path.join(self.tmp, "pre-apply-20261214-195100")),
                         {"changes": 5, "libraries": 2})
        self.assertTrue(self.heading("pre-apply-20261214-195100").endswith(": 5 changes in 2 libraries"))

    def test_a_run_that_changed_nothing_says_so(self):
        write_backup(self.tmp, "pre-apply-20261214-195100", apply_log="--- applying radarr (0 changes)\n")
        self.assertTrue(self.heading("pre-apply-20261214-195100").endswith(": no changes"))

    def test_journal_counts_written_rows_when_there_is_no_apply_log(self):
        write_backup(self.tmp, "pre-restore-20261214-195100", journal=[
            {"phase": "attempt", "method": "PUT", "instance": "radarr", "path": "/customformat/1"},
            {"phase": "ok", "method": "PUT", "instance": "radarr", "path": "/customformat/1"},
            {"phase": "attempt", "method": "POST", "instance": "sonarr", "path": "/customformat"},
            {"phase": "error", "method": "POST", "instance": "sonarr", "path": "/customformat"},
            {"phase": "unknown", "method": "DELETE", "instance": "radarr", "path": "/customformat/2"},
            {"phase": "ok", "method": "GET", "instance": "radarr", "path": "/movie"},
            {"method": "PUT", "instance": "radarr-4k", "path": "/qualityprofile/1"}])
        self.assertEqual(S.backup_run_summary(os.path.join(self.tmp, "pre-restore-20261214-195100")),
                         {"changes": 3, "libraries": 2})
        self.assertTrue(self.heading("pre-restore-20261214-195100").endswith(": 3 changes in 2 libraries"))

    def test_neither_file_no_count(self):
        write_backup(self.tmp, "backup-20261214-195100", journal=[{}])
        self.assertIsNone(S.backup_run_summary(os.path.join(self.tmp, "backup-20261214-195100")))
        self.assertNotIn("change", self.heading("backup-20261214-195100"))


class SummariesOnlyOnTheList(A.PageBase):
    def test_backups_reads_no_log_and_the_list_reads_each_once(self):
        self.start()
        for d in range(10, 13):
            write_backup(self.svc.state_dir, f"pre-apply-202612{d}-010101",
                         apply_log=f"--- applying radarr ({d} changes)\n")
        calls = []
        real = S.backup_run_summary
        with mock.patch.object(S, "backup_run_summary", lambda p: calls.append(p) or real(p)):
            bs = self.svc.backups()
            self.assertTrue(all("summary" not in x for x in bs))
            self.svc.apply_result = {"at": "2026-12-12T01:01:00", "rc": 0}
            self.svc.apply_backup_name()
            self.assertEqual(calls, [])                                        # Changes and Status read no log
            for _ in range(3):
                code, body, _ = self.req("GET", "/backups", self.html())
                self.assertEqual(code, 200)
            self.assertEqual(len(calls), 3)                                    # once per backup, then kept
            self.assertIn("12 changes in 1 library", text(body.decode()))
            with open(os.path.join(self.svc.state_dir, "pre-apply-20261212-010101", "apply.log"), "a") as fh:
                fh.write("--- applying sonarr (1 change)\n")
            body = self.req("GET", "/backups", self.html())[1].decode()
            self.assertEqual(len(calls), 4)                                    # a log written since is read again
            self.assertIn("13 changes in 2 libraries", text(body))
            api = json.loads(self.req("GET", "/api/backups", self.html())[1].decode())
            self.assertEqual(api["backups"][0]["summary"], {"changes": 13, "libraries": 2})


class ApplyBackupName(A.PageBase):
    def setUp(self):
        super().setUp()
        self.start()
        write_backup(self.svc.state_dir, "pre-restore-20261212-100000")
        write_backup(self.svc.state_dir, "pre-apply-20261212-100030")
        write_backup(self.svc.state_dir, "pre-apply-20261212-150000")

    def test_the_name_the_run_printed_wins(self):
        self.svc.apply_result = {"at": "2026-12-12T15:00:00", "rc": 0, "backup": "pre-apply-20261212-100030"}
        self.assertEqual(self.svc.apply_backup_name(), "pre-apply-20261212-100030")

    def test_an_older_result_finds_the_first_pre_apply_after_it_and_keeps_it(self):
        self.svc.apply_result = {"at": "2026-12-12T10:00:00", "rc": 0}
        with mock.patch.object(type(self.svc), "backups", wraps=self.svc.backups) as b:
            self.assertEqual(self.svc.apply_backup_name(), "pre-apply-20261212-100030")    # not the pre-restore
            self.assertEqual(self.svc.apply_backup_name(), "pre-apply-20261212-100030")
        self.assertEqual(b.call_count, 1)                                      # looked up once, then stored
        self.assertEqual(self.svc.apply_result["backup"], "pre-apply-20261212-100030")

    def test_outside_the_window_is_none_and_not_looked_up_again(self):
        self.svc.apply_result = {"at": "2026-12-12T07:00:00", "rc": 0}         # the nearest is 3 h later
        self.assertIsNone(self.svc.apply_backup_name())
        write_backup(self.svc.state_dir, "pre-apply-20261212-070010")
        self.assertIsNone(self.svc.apply_backup_name())                        # stored as none found
        self.svc.apply_result = {"at": "2026-12-12T15:05:00", "rc": 0}
        self.assertIsNone(self.svc.apply_backup_name())

    def test_a_backup_from_just_before_is_another_runs(self):
        """1.1.9, from a run on real apps: of two restores in one minute, the second named the first one's backup"""
        for t in ("235853", "235945"):
            write_backup(self.svc.state_dir, f"pre-restore-20261224-{t}")
        bs = self.svc.backups()
        self.assertEqual(S.backup_taken(bs, "pre-restore", "2026-12-24T23:59:44"), "pre-restore-20261224-235945")
        self.assertEqual(S.backup_taken(bs, "pre-restore", "2026-12-24T23:59:45.900000"), "pre-restore-20261224-235945")
        self.assertIsNone(S.backup_taken(bs, "pre-restore", "2026-12-24T23:59:50"))

    def test_a_refused_apply_has_no_backup(self):
        self.svc.apply_result = {"at": "2026-12-12T10:00:00", "rc": None}
        self.assertIsNone(self.svc.apply_backup_name())


class RestoreDryRunCommand(RV.Base):
    def setUp(self):
        super().setUp()
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "pre-apply")
        self.bdir = bdir
        # one title moved to another profile since the backup
        other = next(p["id"] for p in self.radarr.profiles if p["id"] != self.radarr.items[0]["qualityProfileId"])
        self.radarr.items[0]["qualityProfileId"] = other

    def test_dry_run_prints_the_count_and_sends_nothing(self):
        before = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_restore, dir=self.bdir, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("  1 title goes back to the profile it had then", out)
        self.assertIn("dry run (add --apply)", out)
        self.assertEqual(len(self.radarr.writes), before)

    def test_not_with_apply_nor_for_a_read_only_library(self):
        def put_back(cli, app, s, acts, ver=None):          # the read-back after it finds every title in its place
            for it in self.radarr.items:
                it["qualityProfileId"] = s["profile_map"][str(it["id"])]
        with mock.patch.object(T, "restore_instance", put_back), \
                mock.patch.object(T, "sweep_lock_holder", lambda model: None):
            rc, out = self.run_cmd(T.cmd_restore, dir=self.bdir, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("go back to the profile", out)
        self.assertNotIn("goes back to the profile", out)
        self.model.c["instances"]["radarr"]["mode"] = "protect"
        rc, out = self.run_cmd(T.cmd_restore, dir=self.bdir, apply=False)
        self.assertIn("radarr: protected, skipped", out)
        self.assertNotIn("back to the profile", out)


class StatusAfterRestore(unittest.TestCase):
    def svc(self, backup):
        sv = types.SimpleNamespace(
            page_write={"kind": "restore", "rc": 0, "at": "2026-12-12T12:00:00",
                        "meta": {"instance": "radarr", "backup": backup}},
            apply_result={"at": "2026-12-12T10:00:00", "rc": 0, "kept": ["instances-20261212-100000.json"]},
            jobs={})
        return S.Service.restored_after_apply(sv)

    def test_this_apply_only_after_a_pre_apply_backup(self):
        ra = self.svc("pre-apply-20261212-100000")
        self.assertTrue(ra["after_apply"])
        self.assertEqual(ra["kept"], ["instances-20261212-100000.json"])
        broken = S.status_lists({"restored_after_apply": ra})[0]
        self.assertIn("this Apply's changes", json.dumps(broken))
        for name in ("backup-20261212-110000", "pre-restore-20261212-110000"):
            ra = self.svc(name)
            self.assertFalse(ra["after_apply"])
            self.assertEqual(ra["kept"], [])
            h = json.dumps(S.status_lists({"restored_after_apply": ra})[0])
            self.assertNotIn("this Apply", h)
            self.assertNotIn("instances-20261212-100000.json", h)
            self.assertIn("doesn't change", h)


class BackupsPageNits(unittest.TestCase):
    MANY = [bk(f"backup-202612{d:02d}-030500", ["radarr"]) for d in range(20, 8, -1)]

    def test_show_opens_the_fold_that_holds_the_backup(self):
        h = S.render_backups(self.MANY)
        self.assertIn("<details class=more><summary>", h)
        h = S.render_backups(self.MANY, show=self.MANY[-1]["name"])
        self.assertIn("<details class=more open><summary>", h)
        h = S.render_backups(self.MANY, show=self.MANY[0]["name"])            # already open: the fold stays shut
        self.assertIn("<details class=more><summary>", h)
        h = S.render_backups(self.MANY, show="x' onclick='y")
        self.assertNotIn("onclick", h)

    def test_compare_note_lands_on_compare_with_one_id_msg(self):
        h = S.render_backups(BackupList.BS, err="Something failed", compare_note="nothing newer to compare with")
        self.assertEqual(h.count("id=msg"), 1)
        self.assertIn("<section class=warn id=compare role=status", h)
        self.assertEqual(h.count("id=compare"), 1)

    def test_menu_options_say_seconds_and_the_count(self):
        bs = [bk("pre-apply-20261214-195130", ["radarr"], {"changes": 5, "libraries": 2}),
              bk("pre-restore-20261214-195100", ["radarr"]),
              bk("pre-apply-20261214-190000", ["radarr"], {"changes": 0, "libraries": 0})]
        h = S.render_backups(bs)
        opts = re.findall(r"<option value='pre-[^']+'[^>]*>([^<]+)</option>", re.search(
            r"<select name=a>(.*?)</select>", h).group(1))
        self.assertEqual(opts, ["2026-12-14 19:51:30 · before an Apply · 5 changes",
                                "2026-12-14 19:51:00 · before a Restore",
                                "2026-12-14 19:00:00 · before an Apply · no changes"])

    def test_config_summary_with_no_setting_changed(self):
        self.assertEqual(S.config_save_summary({"a": 1}, {"a": 1}), "no setting changed")


class ConfigBackupNotes(A.PageBase):
    def test_a_failed_save_leaves_no_note(self):
        self.start()

        def mutate(c):
            c.setdefault("service", {}).setdefault("jobs", {}).setdefault("audit", {})["at"] = "05:17"
        with mock.patch.object(S.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.svc.save_config(mutate, "schedule")
        self.assertEqual(self.svc.config_backup_notes(), {})

    def test_an_old_copy_says_not_recorded_only(self):
        h = S.render_config_backups([{"name": "instances-20200101-010101.json", "at": "2020-01-01T01:01:01",
                                      "size": 2, "summary": None}])
        self.assertIn("<span class=mut>not recorded</span>", h)
        self.assertNotIn("before this version", h)


if __name__ == "__main__":
    unittest.main()
