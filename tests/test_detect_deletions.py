"""detect-deletions: a scheduled job, off by default, that compares each arr's file
counts with its last run (and reads MissingFromDisk from the arr's history) and sends only the arr's own
RefreshMovie / RefreshSeries, at most max_per_run a run, journaled. It never deletes anything. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import ls_fakes as F  # noqa: E402
import test_container as C  # noqa: E402

ONLY = ["radarr", "sonarr"]


class Detect(F.LsBase):
    def run_dd(self, refresh=True):
        return self.run_cmd(T.cmd_detect_deletions, only=ONLY, refresh=refresh)

    def report(self):
        with open(os.path.join(self.cfg["state_dir"], T.DETECT_DELETIONS_REPORT)) as fh:
            return json.load(fh)

    def writes(self):
        return [c for f in (self.radarr, self.sonarr) for c in f.calls if c[0] != "GET"]

    def test_first_run_only_records(self):
        rc, _, out = self.run_dd()
        self.assertEqual(rc, 0)
        self.assertEqual(self.writes(), [])
        self.assertIn("first run: file counts recorded", out)
        self.assertTrue(os.path.exists(os.path.join(self.cfg["state_dir"], T.DETECT_DELETIONS_STATE)))

    def test_a_drop_sends_only_refresh_and_journals(self):
        self.run_dd()
        self.radarr.items[1]["hasFile"] = False                                  # Bravo's file went missing
        self.sonarr.items[0]["statistics"]["episodeFileCount"] = 2               # Show One lost one
        rc, _, out = self.run_dd()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.commands, [{"name": "RefreshMovie", "movieIds": [2]}])
        self.assertEqual(self.sonarr.commands, [{"name": "RefreshSeries", "seriesId": 1}])
        self.assertEqual(self.writes(), [("POST", "/command"), ("POST", "/command")])
        self.assertIn("Nothing is deleted", out)
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok", "attempt", "ok"])
        self.assertNotIn(F.ARR_KEY, json.dumps(rows))
        rep = self.report()
        self.assertEqual([x["title"] for x in rep["instances"]["radarr"]["refreshed"]], ["Bravo"])
        # the new count is the snapshot now: nothing again next run
        self.run_dd()
        self.assertEqual(len(self.radarr.commands), 1)

    def test_dry_run_sends_nothing_and_keeps_no_snapshot(self):
        self.run_dd()
        self.radarr.items[1]["hasFile"] = False
        rc, _, out = self.run_dd(refresh=False)
        self.assertIn("would refresh Bravo", out)
        self.assertEqual(self.writes(), [])
        rc, _, out = self.run_dd()                                               # the real run still sees it
        self.assertEqual(self.radarr.commands, [{"name": "RefreshMovie", "movieIds": [2]}])

    def test_missing_from_disk_history(self):
        self.run_dd()
        self.radarr.history = [{"id": 1, "eventType": "movieFileDeleted", "movieId": 3,
                                "data": {"reason": "MissingFromDisk"}},
                               {"id": 2, "eventType": "movieFileDeleted", "movieId": 4, "data": {"reason": "Upgrade"}}]
        self.run_dd()
        self.assertEqual(self.radarr.commands, [{"name": "RefreshMovie", "movieIds": [3]}])

    def test_missing_from_disk_over_the_cap_or_failed_is_refreshed_later(self):
        # the history window moves on after a run, and the file count never dropped: the titles that waited (cap)
        # or whose Refresh failed are carried over, not lost
        self.cfg["detect_deletions"] = {"max_per_run": 1}
        self.write_cfg()
        self.run_dd()
        self.radarr.history = [{"id": i, "eventType": "movieFileDeleted", "movieId": i,
                                "data": {"reason": "MissingFromDisk"}} for i in (3, 4)]
        self.run_dd()
        self.assertEqual(len(self.radarr.commands), 1)
        self.radarr.history = []                                                 # out of the next window
        self.run_dd()
        self.assertEqual(sorted(c["movieIds"][0] for c in self.radarr.commands), [3, 4])
        self.run_dd()
        self.assertEqual(len(self.radarr.commands), 2)                           # and only once

    def test_cap_and_the_rest_wait(self):
        self.cfg["detect_deletions"] = {"max_per_run": 2}
        self.write_cfg()
        self.run_dd()
        for it in self.radarr.items:
            it["hasFile"] = False
        rc, _, out = self.run_dd()
        self.assertEqual(len(self.radarr.commands), 2)
        self.assertIn("2 more wait for the next run", out)
        self.run_dd()
        self.assertEqual(len(self.radarr.commands), 4)
        self.run_dd()
        self.assertEqual(len(self.radarr.commands), 4)
        self.assertEqual(T.detect_deletions_conf(self.model())["max_per_run"], 2)
        self.cfg["detect_deletions"] = {}
        self.write_cfg()
        self.assertEqual(T.detect_deletions_conf(self.model())["max_per_run"], 20)

    def test_a_read_only_library_gets_no_refresh(self):
        """1.2.11 (J1-3): said, never sent, also when the job's own list names it; and nothing piles up for later"""
        self.cfg["instances"]["radarr"]["mode"] = "protect"
        del self.cfg["leaving_soon"]
        self.cfg["detect_deletions"] = {"max_per_run": 1, "instances": ["radarr", "sonarr"]}
        self.write_cfg()
        self.run_dd()
        for it in self.radarr.items[:2]:
            it["hasFile"] = False
        self.sonarr.items[0]["statistics"]["episodeFileCount"] = 2
        rc, _, out = self.run_dd()
        self.assertEqual((rc, self.radarr.commands), (0, []), out)
        self.assertEqual(self.sonarr.commands, [{"name": "RefreshSeries", "seriesId": 1}])     # its cap of 1 is still whole
        self.assertIn("radarr: Bravo (1 → 0 file(s)): Read only library, nothing sent", out)
        rep = self.report()
        self.assertEqual((len(rep["instances"]["radarr"]["left"]), rep["instances"]["radarr"]["refreshed"]), (2, []))
        self.assertEqual(S.render_detect_deletions(rep).count("nothing: Read only library"), 2)
        self.cfg["instances"]["radarr"]["mode"] = "tiered"
        self.write_cfg()
        self.run_dd()
        self.assertEqual(self.radarr.commands, [])

    def test_a_read_only_library_that_lost_many(self):
        """named up to a limit, the rest counted, and the last line counts them all"""
        self.cfg["instances"]["radarr"]["mode"] = "protect"
        del self.cfg["leaving_soon"]
        self.write_cfg()
        self.run_dd()
        for it in self.radarr.items[:3]:
            it["hasFile"] = False
        with mock.patch.object(T, "DETECT_LEFT_SHOWN", 1):
            _, _, out = self.run_dd()
        lost = self.report()["instances"]["radarr"]
        more = lost["left_more"]
        self.assertEqual((len(lost["left"]), more > 0), (1, True))
        self.assertIn(f"radarr: and {more} more in this Read only library, nothing sent", out)
        self.assertIn(f"0 title(s) refreshed, {more + 1} in Read only libraries only listed", out)
        self.assertIn(f"and {more} more, nothing sent: Read only library", S.render_detect_deletions(self.report()))

    def test_one_empty_list_keeps_the_counts(self):
        """1.2.10 (S10-6)"""
        self.run_dd()
        had, self.radarr.items = self.radarr.items, []
        _, _, out = self.run_dd()
        self.assertIn(f"radarr: not read: it lists no titles, and had {len(had)}", out)
        self.radarr.items = had
        had[1]["hasFile"] = False                                                # Bravo's file went meanwhile
        self.run_dd()
        self.assertEqual(self.radarr.commands, [{"name": "RefreshMovie", "movieIds": [2]}])

    def test_a_library_that_stays_empty_is_empty(self):
        self.run_dd()
        self.radarr.items = []
        outs = [self.run_dd()[2] for _ in range(4)]
        self.assertEqual(["it lists no titles" in o for o in outs], [True, True, False, False])
        with open(os.path.join(self.cfg["state_dir"], T.DETECT_DELETIONS_STATE)) as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["files"], {})
        self.assertEqual(self.writes(), [])

    def test_unmonitored_titles_are_left_alone(self):
        self.run_dd()
        self.radarr.items[0].update(hasFile=False, monitored=False)
        self.run_dd()
        self.assertEqual(self.radarr.commands, [])


class ReportOnly(C.ServiceBase):
    def test_it_runs_as_a_report(self):
        """1.2.10 (W1-1): its --refresh stayed, so the first title to refresh ended the run as a failure"""
        for on in (False, True):
            self.cfg["report_only"] = {"enabled": on}
            svc, args = self.service({"detect-deletions": {"enabled": True}}), []

            def run(name, a, log, should_abort=lambda: False):
                args.extend(a)
                return 0, []
            with mock.patch.object(self.runner, "run", run):
                svc.run_job("detect-deletions")
            self.assertIn("detect-deletions", args)
            self.assertEqual("--refresh" in args, not on)


class Service(unittest.TestCase):
    def test_off_by_default_run_now_allowed_and_refresh_only(self):
        self.assertFalse(S.DEFAULTS["jobs"]["detect-deletions"]["enabled"])
        self.assertIn("detect-deletions", S.RUN_NOW)
        self.assertEqual(S.JOB_ARGS["detect-deletions"], ["detect-deletions", "--refresh"])
        self.assertNotIn("--apply", S.JOB_ARGS["detect-deletions"])

    def test_page_section(self):
        rep = {"at": "2026-12-08T03:00:00", "mode": "refresh", "max_per_run": 20, "instances": {
            "radarr": {"refreshed": [{"id": 2, "title": "<Bravo>", "why": "1 → 0 file(s)"}], "pending": 3,
                       "first": False, "error": None}}}
        html = S.render_detect_deletions(rep)
        self.assertIn("id=detect-deletions", html)
        self.assertIn("&lt;Bravo&gt;", html)
        self.assertNotIn("<Bravo>", html)
        assert_scripts_ok(self, html)


if __name__ == "__main__":
    unittest.main()
