"""early-fakes on the page (1.3.0): what its job may do, the looks after a grab, its To fix row, Remove this fake…'s confirm, the
switch and the alerts. Made-up shows, a fake job runner. Offline. Run: python3 -m unittest tests.test_early_fakes_page -v"""
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

J = "early-fakes"
GRAB = {"eventType": "Grab", "series": {"id": 3}, "episodes": [{"id": 7}]}
ROW = {"instance": "sonarr", "item": 3, "episodeId": 7, "file": 70, "fname": "Quiet Pines - S02E05.mkv", "came_as": "x.mkv",
       "title": "Quiet Pines", "code": "S02E05", "size": 300_000_000, "said": 1_000_000_000, "days": 5.0, "verdict": "certain",
       "sign": "A", "why": "it is 300 MB, and the indexer said 1,000 MB", "release": "Quiet.Pines.S02E05.1080p-GRP",
       "media": "1280x720 x264, 36:05 long"}
SWITCH = "queue_clean.remove_imported_fakes"


class Base(C.ServiceBase):
    def svc(self, **jobs):
        svc = self.service(dict({J: {}}, **jobs))
        svc.queue.clear()
        for n in svc.next:
            svc.next[n] = None
        return svc

    def ready(self, svc, **qc):
        """queue cleaning may remove: ticked, and the config check passed"""
        svc.svc["jobs"]["queue-clean"].update(enabled=True, apply=True)
        svc.queue_apply_hold = lambda: None
        svc.cfg["queue_clean"] = qc


class Job(Base):
    def test_on_by_default_every_half_hour_and_never_by_run_now(self):
        self.assertEqual(S.DEFAULTS["jobs"][J], {"every_hours": 0.5})
        self.assertIn(J, S.CONFIG_HELD_WRITERS)
        self.assertNotIn(J, S.RUN_NOW)
        self.assertFalse(S.turn_on_ok(J))
        self.assertEqual(S.JOB_ARGS[J], [J])                          # no flag of its own

    def test_each_flag_needs_its_own_switch(self):
        svc = self.svc()
        svc.queue_apply_hold = lambda: "report only"
        self.assertEqual(svc.early_fakes_args(), ["--search"])
        self.ready(svc)
        self.assertEqual(svc.early_fakes_args(), ["--search", "--apply-queue"])
        for v, want in ((True, True), ("yes", False), (1, False), (False, False)):
            svc.cfg["queue_clean"] = {"remove_imported_fakes": v}
            self.assertEqual("--apply" in svc.early_fakes_args(), want, v)
        svc.svc["jobs"]["queue-clean"]["enabled"] = False
        self.assertNotIn("--apply-queue", svc.early_fakes_args())

    def test_the_job_runs_with_those_flags(self):
        svc, got = self.svc(), []
        self.ready(svc, remove_imported_fakes=True)
        svc.runner.run = lambda name, args, *a, **k: got.append(list(args)) or (0, ["EARLY FAKES: 0"])
        svc.run_job(J)
        self.assertEqual({x for x in got[0] if x.startswith("--")} & {"--search", "--apply", "--apply-queue"},
                         {"--search", "--apply", "--apply-queue"})

    def test_report_only_and_an_unreadable_config_pass_nothing(self):
        svc = self.svc()
        self.ready(svc, remove_imported_fakes=True)
        svc.config_error = "bad"
        self.assertEqual(svc.early_fakes_args(), [])
        svc.config_error = None
        svc.cfg["report_only"] = {"enabled": True}
        self.assertEqual(svc.early_fakes_args(), [])

    def test_one_alert_for_each_removal(self):
        svc, said = self.svc(), []
        svc.alert = lambda key, msg, *a, **k: said.append((key, msg))
        lines = ["FAKE REMOVED: Quiet Pines S02E05 in sonarr: a.", "FAKE REMOVED: Slow Hills S01E01 in sonarr: b.",
                 "FAKES HELD: 3 imported episodes look like fakes at once.", "EARLY FAKES: 0 new grab(s) removed"]
        svc.runner.run = lambda *a, **k: (0, lines)
        svc.run_job(J)
        self.assertEqual([k for k, _ in said], ["fake removed", "fake removed", "fakes held"])
        self.assertIn("Quiet Pines S02E05", said[0][1])
        self.assertIn("fake removed", S.EVERY_RUN_ALERTS)
        self.assertEqual(svc.jobs[J]["summary"], lines[-1])
        said.clear()
        svc.runner.run = lambda *a, **k: (1, [lines[0], "the report could not be saved"])      # it was deleted all the same
        svc.run_job(J)
        self.assertEqual([k for k, _ in said][:1], ["fake removed"])


    def test_the_footer_says_when_it_deletes_by_itself(self):
        svc = self.svc()
        with mock.patch.object(S, "WRITERS_ON_FN", svc.writers_on):
            self.assertIn("never deletes from your library on its own", S.footer_changes_html())
            svc.cfg["queue_clean"] = {"remove_imported_fakes": True}
            h = S.footer_changes_html()
            self.assertIn("deletes only imported fake episodes, as you turned on", h)
            self.assertNotIn("never deletes", h)
            svc.cfg["report_only"] = {"enabled": True}
            self.assertIn("never deletes from your library on its own", S.footer_changes_html())


class Webhook(Base):
    def test_two_looks_after_a_grab_and_a_burst_adds_none(self):
        svc = self.svc()
        for _ in range(5):
            rec = svc.webhook_event("sonarr", GRAB)
        self.assertIn(J, rec["queued"])
        self.assertEqual(len(svc.webhook_looks), 2)
        svc.tick()
        self.assertEqual(self.runner.calls, [])
        self.clock.advance(seconds=41)
        svc.tick()
        self.assertEqual(self.runner.calls, [J])
        svc.tick()
        self.assertEqual(self.runner.calls, [J])
        self.clock.advance(seconds=60)                                # not held to one run in 5 minutes
        svc.tick()
        self.assertEqual(self.runner.calls, [J, J])
        self.assertEqual(svc.webhook_looks, [])

    def test_never_more_than_the_cap(self):
        svc = self.svc()
        for _ in range(60):
            svc.webhook_event("sonarr", GRAB)
            self.clock.advance(seconds=1)
        self.assertLessEqual(len(svc.webhook_looks), S.WEBHOOK_LOOKS_MAX)
        self.assertLess(len(svc.webhook_looks), 12)

    def test_off_or_a_radarr_grab_looks_at_nothing(self):
        svc = self.svc()
        svc.webhook_event("radarr", GRAB)
        self.assertEqual(svc.webhook_looks, [])
        svc = self.svc(**{J: {"enabled": False}})
        self.assertIn(J, svc.webhook_event("sonarr", GRAB)["skipped"])
        self.assertEqual(svc.webhook_looks, [])


class Page(Base):
    def items(self, svc, rows, removed=(), queue=None):
        for name, d in ((T.EARLY_FAKES_REPORT, {"rows": rows, "removed": list(removed)}),
                        ("queue-clean.json", dict({"at": "2026-12-27T10:00:00", "rows": []}, **(queue or {})))):
            with open(os.path.join(svc.state_dir, name), "w") as fh:
                json.dump(d, fh)
        return [i for i in svc.fix_items() if i["area"] == "queue"]

    def test_the_row_says_why_and_has_the_button(self):
        old = {"early_imports": [{"title": "Quiet Pines", "seriesId": 3, "episodeId": 7, "season": 2, "episode": 5, "file": "x.mkv",
                                  "release": "r", "days": 5, "instance": "sonarr"}]}
        got = self.items(self.svc(), [ROW], queue=old)
        self.assertEqual(len(got), 1)                                 # not a second time from queue cleaning's report
        self.assertIn("A fake: imported 5 days before it airs, and it is 300 MB, and the indexer said 1,000 MB", got[0]["detail"])
        self.assertIn("1280x720 x264, 36:05 long", got[0]["detail"])
        a = got[0]["acts"][0]
        self.assertEqual((a["do"], a["file"], a["fname"], a["item"]), ("remove-fake", "70", ROW["fname"], "3"))

    def test_a_suspected_one_is_not_called_a_fake(self):
        got = self.items(self.svc(), [dict(ROW, verdict="suspected", sign="", why="")])[0]
        self.assertIn("It may be a fake", got["detail"])
        self.assertIn("300 MB (the indexer said 1,000 MB)", got["detail"])
        self.assertIn("Play it before you trust it", got["fix"])

    def test_a_removed_one_is_not_listed_again_from_the_older_report(self):
        old = {"early_imports": [{"title": "Quiet Pines", "seriesId": 3, "episodeId": 7, "file": "x.mkv", "days": 5,
                                  "instance": "sonarr"}]}
        self.assertEqual(self.items(self.svc(), [], [{"library": "sonarr", "episode": 7}], old), [])
        self.assertEqual(len(self.items(self.svc(), [], [], old)), 1)

    def test_a_garbled_report_is_no_row(self):
        for bad in (None, "x", [None, 3, {}]):
            self.assertEqual(self.items(self.svc(), bad), [])

    def confirm(self, **kw):
        return S.confirm_flat(S.act_confirm_text({"do": "remove-fake", "instance": "sonarr", "item": "3", "file": "70", "fname": ROW["fname"],
                                   "title": "Quiet Pines S02E05"},
                                  dict(ROW, recycle="/tv/.bin", recycle_days=3, blocks=True, not_blocked="", redownload=True, **kw)))

    def test_the_confirm(self):
        h = self.confirm()
        for w in ("Remove this fake of Quiet Pines S02E05?", "300 MB (the indexer said 1,000 MB)", "Sonarr empties it after 3 days",
                  "searches for the episode again at once", "blocklists its release"):
            self.assertIn(w, h)
        self.assertEqual(S.danger_check("remove-fake"), T.REMOVE_FAKE_UNDERSTOOD)
        self.assertIn("remove-fake", T.DANGER_ACTIONS)

    def test_the_confirm_without_a_recycle_bin_a_block_or_a_proof(self):
        h = self.confirm()
        self.assertNotIn("gone for good", h)
        f = {"do": "remove-fake", "instance": "sonarr"}
        h = S.confirm_flat(S.act_confirm_text(f, dict(ROW, recycle="", blocks=False, not_blocked="its <grab> is gone",
                                                      verdict="suspected", why="")))
        for w in ("gone for good", "It may be a fake, but that isn't certain", "its &lt;grab&gt; is gone", "Remove this file of"):
            self.assertIn(w, h)

    def test_the_forms_fields_are_checked(self):
        svc = self.svc()
        ok = {"do": "remove-fake", "instance": "sonarr", "item": "3", "file": "70", "fname": ROW["fname"], "title": "Quiet Pines"}
        self.assertIn(f"--fname={ROW['fname']}", svc.act_args(ok)[0])
        for bad in ({"file": "7;8"}, {"file": ""}, {"fname": ""}, {"instance": "radarr"}):
            with self.assertRaises(ValueError, msg=bad):
                svc.act_args(dict(ok, **bad))
        svc.cfg["instances"]["sonarr"]["mode"] = "protect"
        with self.assertRaises(ValueError):
            svc.act_args(ok)


class Switch(unittest.TestCase):
    def test_off_unless_set_and_a_danger_confirm(self):
        self.assertFalse(S.page_switch_on({}, SWITCH))
        self.assertIn(("queue_clean", "remove_imported_fakes"), S.WRITER_SWITCH_KEYS)
        self.assertNotIn(("queue_clean", "remove_imported_fakes"), S.WRITER_SWITCH_DEFAULT_ON)
        self.assertIn("remove_imported_fakes", T.IMPORT_NEVER)
        h = S.writer_switch_confirm_text(SWITCH, "on", {})
        for w in ("without asking", "At most 2 files a day", "no Recycle Bin", "Movies", "may grab another fake"):
            self.assertIn(w, h)
        self.assertIn("only listed on To fix", S.writer_switch_confirm_text(SWITCH, "off", {}))
        self.assertTrue(re.search(r"at most 2 a day", S.PAGE_SWITCHES[SWITCH][3]))

    def test_a_backup_or_the_schedule_that_turns_it_on_asks(self):
        on = {"queue_clean": {"remove_imported_fakes": True}}
        self.assertIn(SWITCH, [k for k, *_ in S.writers_turned_on({}, on)])
        off_job = dict(on, service={"jobs": {J: {"enabled": False}}})
        self.assertIn(J, [k for k, *_ in S.writers_turned_on(off_job, on)])
        self.assertIn(J, [k for k, _ in S.schedule_turning_on({f"en_{J}": "on"}, off_job)])
        self.assertNotIn(J, [k for k, _ in S.schedule_turning_on({f"en_{J}": "on"}, {"service": {"jobs": {J: {"enabled": False}}}})])

    def test_the_badge_says_what_it_does_now(self):
        self.assertEqual(S.job_write_state(J, {})[0], False)
        self.assertEqual(S.job_write_state(J, {"queue_clean": {"remove_imported_fakes": True}})[0], True)
        self.assertEqual(S.job_write_state(J, {"queue_clean": "x"})[0], False)


if __name__ == "__main__":
    unittest.main()
