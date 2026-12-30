"""Tasks: a job stopped by a missing setting says "needs setup" with where to set it, not "failed"; the hygiene
audit's findings are Findings. Indexers: a Disable… or priority change shows at once, not after the next Apps check.
Config check: an unapplied plan is said as one, not as a format edited in the arr."""
import datetime, json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
import test_container as C  # noqa: E402


class Jobs(unittest.TestCase):
    def test_missing_path_map_is_needs_setup(self):
        for name, summ, where in (
                ("torrent-audit", 'torrent-audit needs qbit.path_map: {"<path>": "<x>"}', "open=qbit#int-qbit"),
                ("integrity-scan", "INTEGRITY SCAN: needs storage.path_map (the arrs' paths); nothing scanned",
                 "href='/settings?tab=general#folders'")):
            j = {"rc": 2, "summary": summ, "fails": 0}
            self.assertEqual(S.job_pill(name, j)[0], "setup", name)
            self.assertIn(where, S.job_failed_html(name, j))
        self.assertEqual(S.job_pill("torrent-audit", {"rc": 2, "summary": "boom", "fails": 1})[0], "failed")

    def test_tally_adds_up_and_status_says_needs_setup(self):
        setup = {"enabled": True, "rc": 2, "summary": "INTEGRITY SCAN: needs storage.path_map (the arrs' paths); "
                                                      "nothing scanned"}
        jobs = {"audit": {"enabled": True, "rc": 0, "summary": "AUDIT: ok"},
                "fleet": {"enabled": True, "rc": 0, "summary": "ok"},
                "integrity-scan": setup, "queue-clean": {"enabled": True, "rc": 0, "summary": "ok"},
                "posters": {"enabled": True}}
        h = sentence(S.render_jobs(jobs, datetime.datetime(2026, 12, 13, 12, 0)))
        m = re.search(r"<p class=mut data-count-on='\d+'>(\d+) jobs on</p>"
                      r"<details class=tcounts><summary>How they went</summary><ul class='sc-facts mut'>(.*?)</ul>", h)   # 1.3.0: a fold
        lines = re.findall(r"<li>(\d+) ", m.group(2))
        self.assertEqual(sum(int(x) for x in lines), int(m.group(1)))
        self.assertIn("<li>1 needs setup: File integrity scan. <a href='/system/tasks?show=failed'>Show it</a></li>",
                      m.group(2))
        # no run dots here (no runs), so no dots legend; with runs it explains the colors
        self.assertNotIn("blue found something", h)
        tile = S.status_tiles({"jobs": jobs, "strip": {}})
        self.assertIn("1 needs setup", tile)
        self.assertNotIn("all OK", tile)
        self.assertIn("/system/tasks#job-integrity-scan", tile)

    def test_every_on_row_has_run_now_or_says_why_not(self):
        jobs = {n: {"enabled": True, "rc": 0, "summary": "ok", "run_now": n in S.RUN_NOW}
                for n in ("audit", "queue-clean", "leaving-soon")}
        h = S.render_jobs(jobs, datetime.datetime(2026, 12, 13, 12, 0))
        for n in jobs:
            row = re.search(rf"<tr id='job-{n}'.*?</tr>", h, re.S).group(0)
            self.assertTrue("/jobs/run" in row or "schedule only" in row, n)
        self.assertNotIn("queue-clean", S.RUN_NOW)

    def test_both_path_map_messages_are_pinned(self):
        # the exact words arrtool stops with, read from its source: a reworded message must not turn the job back
        # into "failed"
        src = _testenv.arrtool_source()
        for rx in (r'print\("(torrent-audit needs qbit\.path_map[^"]*)', r'print\("(INTEGRITY SCAN: needs storage\.path_map[^"]*)"'):
            m = re.search(rx, src)
            self.assertTrue(m, rx)
            summ = m.group(1).replace('\\"', '"')
            self.assertTrue(S.needs_setup({"rc": 2, "summary": summ}), summ)

    def test_hygiene_findings_are_findings(self):
        j = {"rc": 1, "summary": "HYGIENE AUDIT: 11 finding(s). It only reads: no tag, list or title was changed.",
             "fails": 0}
        self.assertEqual(S.job_pill("hygiene-audit", j)[0], "findings")

    def test_unapplied_plan_is_said_as_one(self):
        msg = "Config check failed: " + S.verify_reason(
            [], "VERIFY FAILED - the sweep is locked. Why: binhex-radarr: live differs from desired (48 change(s)); "
                "run plan + apply first (and 71 more)") + "."
        w = S.problem_words("verify failed", msg)
        self.assertIn("binhex-radarr doesn't match the plan yet (48 changes not applied", w.head)
        self.assertNotIn(") (", w.head)                                   # review 6 (F2 12): one bracket
        self.assertIn("Run plan on <a href='/changes#plan'>", w.fix)      # 1.1.6 (S3-1): no plan Apply would take
        with mock.patch.object(S, "PLAN_READY_FN", lambda: True):
            self.assertIn("/changes#summary", S.problem_words("verify failed", msg).fix)
        self.assertNotIn("edited in the arr", w.fix)


class Indexers(unittest.TestCase):
    def rep(self, at):
        return {"at": at, "prowlarr": {"indexer_health": {"days": 30, "rows": [
            {"id": 7, "name": "Internet Archive", "enable": True, "flags": ["SLOW"], "disabled_till": "x"}]}}}

    def test_a_press_after_the_check_shows_at_once(self):
        now = datetime.datetime(2026, 12, 13, 18, 0)
        r = S.ix_acted_over(self.rep("2026-12-13T07:00:00"), {7: (now, "indexer-disable", "off")})
        row = r["prowlarr"]["indexer_health"]["rows"][0]
        self.assertEqual((row["enable"], row["flags"], row["acted"]), (False, [], "turned off just now"))
        h = S.render_fleet_indexers(r)
        self.assertIn("turned off just now", h)
        self.assertNotIn("value='indexer-disable'", h)

    def test_a_newer_check_wins(self):
        then = datetime.datetime(2026, 12, 13, 6, 0)
        r = S.ix_acted_over(self.rep("2026-12-13T07:00:00"), {7: (then, "indexer-disable", "off")})
        self.assertTrue(r["prowlarr"]["indexer_health"]["rows"][0]["enable"])


class ScorecardAfterPresses(C.ServiceBase):
    """Set the suggested priorities…, Set priority to 50 (lowest)…, Set priority to 50 (lowest)… and an Undo all land in one record by Prowlarr
    id, laid over the scorecard and the Apps check alike"""
    AT = "2026-12-01T07:20:05"

    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={})
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, S.REPORTS["scorecard"]), "w") as fh:
            json.dump({"at": self.AT, "indexers": [
                {"indexer": "Orbit, NZB", "priority": 20, "suggest": 30},
                {"indexer": "Fast", "priority": 25, "suggest": 10}],
                "indexer_health": {"rows": [{"id": 7, "name": "Orbit, NZB"}, {"id": 8, "name": "Fast"}]}}, fh)
        self.out = None

        def run(args, timeout, **kw):
            return subprocess.CompletedProcess(args, 0, json.dumps(self.out) + "\n", "")
        self.svc.act_runner = run

    def rows(self):
        return {r["indexer"]: r for r in self.svc.report("scorecard")["indexers"]}

    def test_suggested_then_undo_then_lowest(self):
        stamp = S.arrtool.scorecard_stamp(self.AT)
        self.out = {"ok": True, "message": "Prowlarr: Priority is now set for Orbit, NZB 30, Fast 10 (read back)",
                    "done": [{"id": 7, "name": "Orbit, NZB", "after": 30}, {"id": 8, "name": "Fast", "after": 10}]}
        res = self.svc.act({"do": "indexer-suggested", "target": stamp})
        self.assertEqual(res["message"], self.out["message"])                    # the flash's words stay
        r = self.rows()
        self.assertEqual((r["Orbit, NZB"]["priority"], r["Orbit, NZB"].get("set_now")), (30, True))  # ", " survives
        h = S.render_scorecard(self.svc.report("scorecard"))
        self.assertNotIn("→ 30", h)
        self.assertNotIn("id=suggested", h)                                       # nothing left to set
        # Undo (Apps → Changed from this page) goes through indexer-priority: the old number and its arrow again
        self.out = {"ok": True, "message": "Prowlarr: Priority is now 20 for Orbit, NZB (read back)"}
        self.svc.act({"do": "indexer-priority", "target": "7", "value": "20"})
        r = self.rows()
        self.assertEqual(r["Orbit, NZB"]["priority"], 20)
        h = S.render_scorecard(self.svc.report("scorecard"))
        self.assertIn("20 <b class=sugp>→ 30</b>", h)
        self.assertIn("Set the suggested priorities (1)…", h)

    def test_set_it_to_50_drops_it_from_the_count(self):
        self.assertIn("Set the suggested priorities (2)…", S.render_scorecard(self.svc.report("scorecard")))
        self.out = {"ok": True, "message": "Prowlarr: Priority is now 50 for Orbit, NZB (read back)"}
        self.svc.act({"do": "indexer-priority", "target": "7"})
        r = self.rows()
        self.assertEqual((r["Orbit, NZB"]["priority"], r["Orbit, NZB"].get("set_now")), (50, True))
        h = S.render_scorecard(self.svc.report("scorecard"))
        self.assertIn("Set the suggested priorities (1)…", h)
        self.assertIn("50 <span class='ok small'>set just now</span>", h)


class Plex(unittest.TestCase):
    def test_where_line_is_its_own_paragraph(self):
        h = S.plex_lead({}, {})
        self.assertIn("</p><p class=mut>Plex's address and token are on", h)


class ManyLibraries(unittest.TestCase):
    def test_a_config_check_on_six_libraries_fits_and_lists_one_per_line(self):
        names = ["binhex-radarr", "binhex-radarr-disney", "binhex-radarr-documentaries", "binhex-radarr-music",
                 "binhex-radarr-snowskate", "binhex-sonarr"]
        lines = [f"  FAIL {n}: Some.Release.2020.1080p scored 0, expected 5600" for n in names]
        r = S.verify_reason(lines, "VERIFY FAILED - the sweep is locked.")
        msg = f"Config check failed: {r}. The upgrade search waits until it passes."
        self.assertLess(len(msg), 400)                        # the alert keeps 400 characters
        body, _ = S.problem_html("verify failed", msg)
        for n in names:
            self.assertIn(f"<span class=chip>{n}</span> <span>1 test release scored wrong</span>", body)
        self.assertIn("<span class=vlast>The upgrade search waits until it passes.</span>", body)


if __name__ == "__main__":
    unittest.main()
