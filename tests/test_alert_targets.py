"""Resolved messages follow the problem's targets, space-pause's alert when the job is turned off, grouped job
failures on Status, Findings on Tasks and /api/summary's not_checked. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402


class AddressesInAlerts(C.ServiceBase):
    def test_an_alert_names_the_host_and_never_the_rest(self):
        """1.2.8: an address in an app's error can hold a key anywhere behind its host. This page's own links stay whole"""
        self.cfg["notify"] = {"base_url": "http://opt.invalid:8099/"}
        C.I.wjson(self.cpath, self.cfg)
        svc, got = S.Service(self.cpath, runner=C.FakeRunner(None), clock=self.clock), []
        svc.notifier = lambda title, msg: got.append((title, msg))
        own = "http://opt.invalid:8099/report/weekly?week=1"
        svc._deliver("Down: https://idx.invalid/k3y/rss", f"udp://trk.invalid:1/k3y/announce or http://opt.invalid:80991/k3y and {own}",
                     "low", "job failed: audit")
        self.assertEqual(got, [("Down: https://idx.invalid/[address hidden]",
                                "udp://trk.invalid:1/[address hidden] or http://opt.invalid:80991/[address hidden] and " + own)])
        self.assertEqual(S.alert_words("see http://a.invalid/x"), "see http://a.invalid/[address hidden]")


class ResolvedFollowsTheProblem(C.ServiceBase):
    KEY = "apply from the page failed"

    def setUp(self):
        super().setUp()
        for v in ("D9_HIGH", "D9_LOW", "D9_LATE", "D9_HOME"):
            self.addCleanup(os.environ.pop, v, None)
            os.environ[v] = f"http://{v.lower()}.invalid/x"
        self.cfg["notify"] = {"targets": [
            {"type": "webhook", "url_env": "D9_HIGH", "min_level": "high"},
            {"type": "webhook", "url_env": "D9_LOW"},
            {"type": "webhook", "url_env": "D9_HOME", "only": ["leaving soon"]}]}

    def svc(self):
        C.I.wjson(self.cpath, self.cfg)
        svc = S.Service(self.cpath, runner=C.FakeRunner(None), clock=self.clock)
        self.posts = []
        svc._post_target = lambda t, url, title, msg, level, key: self.posts.append((t["url_env"], level))
        return svc

    def test_resolved_goes_to_every_target_that_got_the_problem(self):
        svc = self.svc()
        svc.alert(self.KEY, "1 of 5 changes failed")
        self.assertEqual(sorted(self.posts), [("D9_HIGH", "high"), ("D9_LOW", "high")])
        self.assertEqual(len(svc.problems[self.KEY]["sent_to"]), 2)
        # a target added while the problem is open never got it, so it gets no resolved message
        svc.cfg["notify"]["targets"].append({"type": "webhook", "url_env": "D9_LATE"})
        self.posts.clear()
        svc.resolve(self.KEY, "the next Apply passed")
        self.assertEqual(sorted(self.posts), [("D9_HIGH", "resolved"), ("D9_LOW", "resolved")])
        self.assertFalse(getattr(svc, "_resolved_to", {}))

    def test_a_reminder_adds_the_targets_it_reached(self):
        svc = self.svc()
        svc.alert(self.KEY, "x")
        svc.cfg["notify"]["targets"].append({"type": "webhook", "url_env": "D9_LATE"})
        self.clock.t += datetime.timedelta(hours=25)
        svc.alert(self.KEY, "x")
        self.posts.clear()
        svc.resolve(self.KEY)
        self.assertIn(("D9_LATE", "resolved"), self.posts)

    def test_a_problem_from_before_falls_back_to_high(self):
        svc = self.svc()
        svc.problems[self.KEY] = {"since": S.iso(self.clock()), "reminders": 0, "msg": "x"}
        svc.resolve(self.KEY)
        self.assertEqual(sorted(self.posts), [("D9_HIGH", "resolved"), ("D9_LOW", "resolved")])

    def test_target_id_holds_no_url(self):
        tid = S.target_id({"type": "webhook", "url_env": "D9_HIGH"})
        self.assertEqual(len(tid), 12)
        self.assertNotIn("invalid", tid)


class SpacePauseAlert(C.ServiceBase):
    KEY = "space pause: torrents still stopped"
    H1, H2 = "a" * 40, "b" * 40

    def svc(self, on=True):
        svc = self.service(jobs={"space-pause": {"enabled": on, "every_hours": 0.25}})
        svc.runner.lines = {}
        return svc

    def go(self, svc, rc, lines):
        svc.runner.rcs["space-pause"], svc.runner.lines["space-pause"] = rc, lines
        svc.run_job("space-pause")

    def held(self, svc, paused):
        os.makedirs(svc.state_dir, exist_ok=True)
        with open(os.path.join(svc.state_dir, S.arrtool.SPACE_PAUSE_STATE), "w") as fh:
            json.dump({"paused": paused}, fh)

    def test_raised_and_resolved_through_the_job(self):
        svc = self.svc()
        self.go(svc, 1, ["space-pause: on; 120 GB free; 2 torrents held",
                          "SPACE PAUSE RESUME HELD: qbit_writes.enabled is off, so 2 torrents stay stopped"])
        self.assertIn(self.KEY, svc.problems)
        self.assertNotIn("job failed: space-pause", svc.problems)
        self.go(svc, 0, ["space-pause: on; 120 GB free; 2 torrents held", "SPACE PAUSE: started 2 torrents again (x)"])
        self.assertNotIn(self.KEY, svc.problems)
        self.go(svc, 1, ["space-pause: on", "SPACE PAUSE RESUME FAILED: qBittorrent refused to start 2 torrents"])
        self.assertIn(self.KEY, svc.problems)
        self.go(svc, 0, ["space-pause: on; 120 GB free; 0 torrents held"])
        self.assertNotIn(self.KEY, svc.problems)

    def test_turned_off_resolves_only_when_nothing_is_held(self):
        svc = self.svc()
        self.go(svc, 1, ["space-pause: on", "SPACE PAUSE RESUME FAILED: qBittorrent refused to start 2 torrents"])
        self.held(svc, {self.H1: {"name": "Alpha.2026", "at": "x"}, self.H2: {"name": "Beta.2025", "at": "x"}})
        svc.svc["jobs"]["space-pause"]["enabled"] = False
        svc._settle_problems()
        self.assertIn(self.KEY, svc.problems)                             # still held: stays up, names them
        self.assertIn("Alpha.2026, Beta.2025", svc.problems[self.KEY]["msg"])
        self.assertIn("turned off", svc.problems[self.KEY]["msg"])
        self.held(svc, {})
        svc._settle_problems()
        self.assertNotIn(self.KEY, svc.problems)
        self.assertTrue(any(": fixed: " in x for x in self.sent), self.sent)

    def test_turned_off_with_no_state_file_resolves_and_unreadable_keeps(self):
        svc = self.svc()
        self.go(svc, 1, ["space-pause: on", "SPACE PAUSE RESUME FAILED: x"])
        svc.svc["jobs"]["space-pause"]["enabled"] = False
        os.makedirs(svc.state_dir, exist_ok=True)
        with open(os.path.join(svc.state_dir, S.arrtool.SPACE_PAUSE_STATE), "w") as fh:
            fh.write("{not json")
        svc._settle_problems()
        self.assertIn(self.KEY, svc.problems)
        os.remove(os.path.join(svc.state_dir, S.arrtool.SPACE_PAUSE_STATE))
        svc._settle_problems()
        self.assertNotIn(self.KEY, svc.problems)

    def test_left_alone_while_the_job_is_on(self):
        svc = self.svc()
        self.go(svc, 1, ["space-pause: on", "SPACE PAUSE RESUME FAILED: x"])
        svc._settle_problems()
        self.assertIn(self.KEY, svc.problems)


class SameCauseOneCard(unittest.TestCase):
    ERR = "ERROR: radarr: connection refused (http://radarr:7878)"

    def st(self, jobs, problems=()):
        return {"to_fix": {}, "pending_changes": 0, "jobs": jobs, "problems": list(problems)}

    def test_one_arr_down_is_one_card(self):
        jobs = {n: {"enabled": True, "rc": 2, "fails": 1, "summary": self.ERR}
                for n in ("audit", "fleet", "drift", "upgrade-report")}
        jobs["groups-report"] = {"enabled": True, "rc": 2, "fails": 1, "summary": "ERROR: sonarr answered HTTP 503"}
        probs = [{"key": "job failed: audit", "since": "2026-12-10T00:00:00", "msg": "audit exited with code 2: " + self.ERR}]
        broken, *_ = S.status_lists(self.st(jobs, probs))
        self.assertEqual(len(broken), 2, broken)                          # the radarr card, and the lone sonarr one
        card = broken[0]
        self.assertIn("radarr isn&#x27;t answering · 4 jobs failed", card)
        self.assertIn("Library audit", card)
        self.assertIn("href='/apps'", card)
        self.assertIn("href='/system/tasks'", card)
        self.assertNotIn("/jobs/run", card)                               # Run again stays on Tasks
        self.assertIn("New release groups failed", broken[1])             # a job alone keeps its own card
        h = S.needs_you_html(self.st(jobs, probs))
        self.assertIn("<em>2</em> broken now", h)

    def test_key_refused_and_bugs(self):
        err = "ERROR: radarr: HTTP 401 unauthorized"
        jobs = {n: {"enabled": True, "rc": 2, "fails": 1, "summary": err} for n in ("audit", "fleet")}
        broken, *_ = S.status_lists(self.st(jobs))
        self.assertEqual(len(broken), 1)
        self.assertIn("radarr refused its key · 2 jobs failed", broken[0])
        bug = "Traceback (most recent call last): KeyError: 'x'"
        jobs = {n: {"enabled": True, "rc": 2, "fails": 1, "summary": bug} for n in ("audit", "fleet")}
        self.assertEqual(S._same_cause({"audit": bug, "fleet": bug}), [])


class FindingsByCount(unittest.TestCase):
    def test_a_count_to_look_at_is_findings(self):
        for n, summ in (("audit", "AUDIT: 3 mis-scored file(s) in 3 title(s)"),
                        ("import-check", "IMPORT CHECK: 3 suspect file(s)"),
                        ("queue-clean", "QUEUE CLEAN: 7 flagged, 1 would be removed (reporting only)"),
                        ("queue-clean", "QUEUE CLEAN: 0 download(s) would be removed (add --apply), 0 waiting on "
                                        "strikes, 2 need you"),
                        ("hdr-audit", "HDR AUDIT: 2 2160p file(s) to look at"),
                        ("group-audit", "GROUP AUDIT: 4 file(s) with a known group the arr didn't store"),
                        ("search-report", "SEARCH REPORT: 3 snoozed, 2 to give up on"),
                        ("scorecard", "SCORECARD: 4 indexer(s), 9 group(s), 1 LQ candidate(s)")):
            self.assertEqual(S.job_pill(n, {"rc": 0, "summary": summ})[0], "findings", (n, summ))
        for n, summ in (("audit", "AUDIT: 0 mis-scored file(s) in 0 title(s)"),
                        ("import-check", "IMPORT CHECK: 0 suspect file(s)"),
                        ("queue-clean", "QUEUE CLEAN: 0 download(s) would be removed (add --apply), 4 waiting on "
                                        "strikes, 0 need you"),
                        ("search-report", "SEARCH REPORT: 3 snoozed, 0 to give up on"),
                        ("audit", "report: /state/audit.md"), ("verify", "VERIFY PASSED")):
            self.assertEqual(S.job_pill(n, {"rc": 0, "summary": summ})[0], "ok", (n, summ))
        self.assertIn("href='/mismatches'", S.job_pill("audit", {"rc": 0, "summary": "AUDIT: 3 mis-scored"})[1])

    def test_audit_summary_line_is_picked(self):
        self.assertEqual(S.summary_of(["## radarr", "report: /s/audit.md", "AUDIT: 3 mis-scored file(s) in 2 title(s)"]),
                         "AUDIT: 3 mis-scored file(s) in 2 title(s)")


class SummaryNotChecked(C.ServiceBase):
    def test_read_only_libraries_are_listed(self):
        svc = self.service(jobs={})
        s = svc.summary()
        self.assertEqual(s["not_checked"], ["radarr-4k", "radarr-archive"])
        self.assertEqual(s["not_checked"], [n for n in S.read_only_libs(svc.cfg)[0]])
        self.assertNotIn("radarr-4k", [x["name"] for x in s["libraries"]])


class StatusTidyTest(unittest.TestCase):
    """Status' Broken now and tiles read as one row each"""

    def test_verify_failed_lists_each_library(self):
        import service as S
        body, _ = S.problem_html("verify failed", "Config check failed: a-radarr: 10 test releases didn't score as "
                                 "expected; a-sonarr: 5 test releases didn't score as expected. The upgrade search "
                                 "waits until it passes.")
        # 1.0.10: one library a line, the library as a chip
        self.assertIn("<span class=vlist><span class=vrow><span class=chip>a-radarr</span> <span>10 test releases "
                      "scored wrong</span>", body)
        self.assertIn("<span class=chip>a-sonarr</span> <span>5 test releases scored wrong</span>", body)
        self.assertIn("<span class=vlast>The upgrade search waits until it passes.</span>", body)

    def test_verify_failed_one_library_stays_one_line(self):
        import service as S
        body, _ = S.problem_html("verify failed", "Config check failed: sonarr: 1 test release didn't score as "
                                 "expected. The upgrade search waits until it passes.")
        self.assertNotIn("vlist", body)

    def test_tiles_put_title_and_count_on_one_row(self):
        import service as S
        st = {"to_fix": {"import": 222, "language": 109, "dict": 11, "trash": 7}}
        _, probs, decide, _, _ = S.status_lists(st)
        html = "".join(probs + decide)
        self.assertIn("<span class=dhd><a href='/fix?area=import'>", html)
        self.assertIn("<span class=dn>", html)


if __name__ == "__main__":
    unittest.main()
