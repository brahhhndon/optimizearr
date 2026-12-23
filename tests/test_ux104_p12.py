"""1.0.4 UX, package P12: Tasks and Status: old results, findings, one number.

- 1.1: rc 1 with a report job's own headline is Findings whatever "fails" holds (1.0.1 stored some as failures); on
  the first start of a new version the failure count goes back to 0 and the "job failed" problem closes, quietly,
  once. A real failure (rc 1 without the headline) stays failed. New results carry "ver".
- 1.2: a result an older version made is "from before the update · Check again" (Tasks, the To fix area head, Status)
  and stays out of Status' problem total; import rows fold per season; Problems sorted by importance with "N of these
  come from one check".
- 1.3 (+ext) / 3.14: Tasks says Edits in Radarr or Sonarr is from before the last Apply (drift_stale); the empty area explains
  itself; a Findings link opens an area that has rows, the scorecard's flagged indexers Indexers.
- 1.4: the Apps check's and Upgrade report's counts are Findings with their links. 7.3: "difference(s)" in words.
- 1.11 rows on To fix beside a report's count; 4K copies as inventory. 1.13 digest says alerts. 1.14 bytes. 1.36 "just
  now". 1.28 / 1.F63 Recent downloads and upgrades, no rank linked, a 0 explained, the real "N more". 1.F56 probably
  fixed after Folders are saved. 1.F57 waiting for an app (gray). 1.37 Find at word starts."""
import datetime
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
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


HYG = {"rc": 1, "fails": 3, "summary": "HYGIENE AUDIT: 11 findings", "last": "2026-12-03T02:00:00"}


class FindingsNotFailures(unittest.TestCase):
    """1.1 / 1.4 / 7.3"""

    def test_headline_with_old_fails_is_findings(self):
        kind, pill = S.job_pill("hygiene-audit", dict(HYG))
        self.assertEqual(kind, "findings")
        self.assertNotIn("exit code", pill)
        self.assertFalse(S.job_failing("hygiene-audit", dict(HYG)))
        self.assertTrue(S.job_found_something("hygiene-audit", HYG))

    def test_real_failure_stays_failed(self):
        j = {"rc": 1, "fails": 3, "summary": "Traceback: boom"}
        self.assertEqual(S.job_pill("hygiene-audit", j)[0], "failed")
        self.assertTrue(S.job_failing("hygiene-audit", j))
        self.assertFalse(S.job_found_something("hygiene-audit", j))

    def test_fleet_and_upgrade_report_counts_are_findings(self):
        k, p = S.job_pill("fleet", {"rc": 0, "summary": "FLEET: 0 danger, 22 warning(s), 1 health error(s) on 14 "
                                                        "instance(s), 0 new"})
        self.assertEqual(k, "findings")
        self.assertIn("href='/apps'", p)
        k, p = S.job_pill("upgrade-report", {"rc": 0, "summary": "UPGRADE REPORT: 18 title(s) looping or downgraded, "
                                                                 "0 new"})
        self.assertEqual(k, "findings")
        self.assertIn("href='/fix?area=loops'", p)
        self.assertEqual(S.job_pill("fleet", {"rc": 0, "summary": "FLEET: 0 danger, 0 warning(s), 0 health error(s) "
                                                                  "on 3 instance(s), 0 new"})[0], "ok")
        self.assertEqual(S.job_pill("upgrade-report", {"rc": 0, "summary": "UPGRADE REPORT: no loops or downgrades"})[0],
                         "ok")

    def test_difference_s_in_words(self):
        t = S.summary_text("DRIFT: radarr: 48 difference(s) from desired state; sonarr: 1 difference(s) from desired "
                           "state")
        self.assertIn("radarr: 48 formats or scores differ from what Optimizearr set", t)
        self.assertIn("sonarr: 1 format or score differs from what Optimizearr set", t)
        self.assertNotIn("desired", t)

    def test_status_leaves_out_a_job_failed_problem_for_findings(self):
        st = {"jobs": {"hygiene-audit": dict(HYG, enabled=True)},
              "problems": [{"key": "job failed: hygiene-audit", "since": "2026-12-01T00:00:00", "msg": "exit 1"}]}
        broken = S.status_lists(st)[0]
        self.assertEqual(broken, [])
        st["jobs"]["hygiene-audit"]["summary"] = "boom"
        self.assertTrue(S.status_lists(st)[0])                  # a real failure is still broken now


class VersionChange(C.ServiceBase):
    """1.1: the first start of a new version settles old findings once, without a push"""

    def write_state(self, ver=None):
        st = {"jobs": {"hygiene-audit": dict(HYG, runs=[{"at": HYG["last"], "rc": 1, "kind": "failed"}]),
                       "fleet": {"rc": 0, "summary": "FLEET: 0 danger, 0 warning(s), 0 health error(s) on 2 "
                                                     "instance(s), 0 new", "last": "2026-12-03T02:00:00"},
                       "audit": {"rc": 1, "fails": 2, "summary": "boom", "last": "2026-12-03T02:00:00"}},
              "problems": {"job failed: hygiene-audit": {"since": "2026-11-20T00:00:00", "reminders": 2, "msg": "x"},
                           "job failed: audit": {"since": "2026-11-20T00:00:00", "reminders": 0, "msg": "y"}}}
        if ver:
            st["tool_version"] = ver
        if ver == T.VERSION:
            st["results_rev"] = S.RESULTS_REV
        sd = self.cfg["state_dir"]
        os.makedirs(sd, exist_ok=True)
        with open(os.path.join(sd, "service.json"), "w") as fh:
            json.dump(st, fh)

    def test_resets_once_quietly(self):
        self.write_state()                                      # a state from before 1.0.4: no tool_version
        svc = self.service()
        self.assertEqual(svc.jobs["hygiene-audit"]["fails"], 0)
        self.assertEqual(svc.jobs["hygiene-audit"]["runs"][-1]["kind"], "findings")
        self.assertNotIn("job failed: hygiene-audit", svc.problems)
        self.assertIn("job failed: audit", svc.problems)        # a real failure stays
        self.assertEqual(svc.jobs["audit"]["fails"], 2)
        self.assertEqual(self.sent, [])                         # no "fixed" push for a problem that never was
        with open(svc.state_path) as fh:
            saved = json.load(fh)
        self.assertEqual(saved["tool_version"], T.VERSION)
        self.assertEqual(saved["ver_changed_at"], S.iso(self.clock()))
        # old results until they run again
        self.assertTrue(svc.result_is_old("fleet"))
        with svc.lock:
            self.assertTrue(svc._job_view("fleet")["old"])
        # the second start of the same version changes nothing
        svc.problems["job failed: hygiene-audit"] = {"since": "2026-11-20T00:00:00", "reminders": 0, "msg": "x"}
        svc.save()
        self.clock.advance(hours=1)
        again = self.service()
        self.assertIn("job failed: hygiene-audit", again.problems)
        self.assertEqual(again.ver_changed_at, saved["ver_changed_at"])

    def test_same_version_and_fresh_state_mark_nothing_old(self):
        self.write_state(T.VERSION)
        svc = self.service()
        self.assertIsNone(svc.ver_changed_at)
        self.assertFalse(svc.result_is_old("fleet"))
        self.assertIn("job failed: hygiene-audit", svc.problems)  # no change of version: no settling

    def test_new_results_are_stamped_and_current(self):
        self.write_state("1.0.1")
        svc = self.service()
        self.assertTrue(svc.result_is_old("fleet"))
        svc.run_job("fleet")
        self.assertEqual(svc.jobs["fleet"]["ver"], T.VERSION)
        self.assertFalse(svc.result_is_old("fleet"))

    def test_state_without_ver_loads(self):
        self.assertFalse(S.result_is_old({"rc": 0}, None))
        self.assertTrue(S.result_is_old({"rc": 0}, "2026-12-01T00:00:00"))
        self.assertTrue(S.result_is_old({"rc": 0, "ver": "0.9.0"}, "2026-12-01T00:00:00"))
        self.assertFalse(S.result_is_old({"rc": 0, "ver": T.VERSION, "rev": S.RESULTS_REV}, "2026-12-01T00:00:00"))
        self.assertFalse(S.result_is_old({"rc": None}, "2026-12-01T00:00:00"))


class OldResultsShown(unittest.TestCase):
    """1.2 / 1.3 on Tasks and Status"""

    def test_old_findings_are_gray_with_check_again(self):
        j = dict(HYG, fails=0, old=True, run_now=True, enabled=True)
        kind, pill = S.job_pill("hygiene-audit", j)
        self.assertEqual(kind, "old")
        self.assertIn("from before the update", pill)
        self.assertIn("p-warn", pill)                                # V15: short and amber
        self.assertIn(">out of date<", pill)
        h = S.render_jobs({"hygiene-audit": j}, "2026-12-04T12:00:00", log_links=True)
        self.assertIn("Another version or build of Optimizearr made it", h)
        self.assertIn(">Check again<", h)

    def test_drift_stale_on_tasks(self):
        j = {"rc": 1, "fails": 0, "summary": "DRIFT: radarr: 48 difference(s) from desired state", "stale": True,
             "run_now": True, "enabled": True}
        kind, pill = S.job_pill("drift", j)
        self.assertEqual(kind, "old")
        self.assertIn("from before the last Apply", pill)
        h = S.render_jobs({"drift": j}, "2026-12-04T12:00:00", log_links=True)
        self.assertIn(">Check for edits again<", h)
        self.assertNotIn("p-find", h)

    def test_status_total_leaves_old_checks_out(self):
        st = {"jobs": {"import-check": {"rc": 0, "old": True, "summary": "IMPORT CHECK: 507 suspect file(s)",
                                        "enabled": True, "run_now": True},
                       "audit": {"rc": 0, "summary": "AUDIT: 0 mis-scored"}},
              "to_fix": {"import": 507, "misscored": 5, "loops": 18}}
        broken, probs, decide, counts, _ = S.status_lists(st)
        self.assertEqual(counts["problems"], 23)
        self.assertEqual(len(probs), 2)
        self.assertTrue(counts["old"])
        self.assertIn("from before the update", counts["old"][0])
        h = S.needs_you_html(st)
        self.assertIn("From before the update", h)
        self.assertIn("<em>23</em> problems", h)
        self.assertIn("Replaced with worse", probs[0])                       # loops before mis-scored: importance order

    def test_one_check_said_when_it_holds_most(self):
        st = {"jobs": {}, "to_fix": {"import": 507, "misscored": 5, "loops": 18}}
        _, probs, _, counts, _ = S.status_lists(st)
        self.assertEqual(counts["one_check"], ("import", 507))
        # 1.1.2 (decision 6): Status is one line of counts; the areas (and the one big check) are To fix's
        self.assertNotIn("come from one check", S.needs_you_html(st))
        self.assertEqual([re.search(r"area=([\w-]+)", p).group(1) for p in probs], ["loops", "misscored", "import"])
        st["to_fix"] = {"import": 5, "misscored": 5}
        self.assertIsNone(S.status_lists(st)[3]["one_check"])


class ImportFold(unittest.TestCase):
    """1.2: a season of short episodes is one row"""

    def test_fold(self):
        rows = [("sonarr", {"title": "Show", "season": 1, "item_id": 7, "file": f"e{i}.mkv", "file_id": i},
                 [f"runs {24 + i % 2} min, expected about 120 (cut short, or a sample)"], i) for i in range(9)]
        rows.append(("sonarr", {"title": "Show", "season": 2, "item_id": 7, "file": "x.mkv", "file_id": 99},
                     ["runs 20 min, expected about 120 (cut short, or a sample)"], 99))
        left, folded = S.fold_short_seasons(rows)
        self.assertEqual(len(left), 1)
        self.assertEqual(len(folded), 1)
        self.assertEqual(len(folded[0][3]), 9)

    def test_big_demo_short_season_is_one_row(self):
        t = text(get(DEMO.port, "/fix?area=import")[1])
        self.assertIn("All 9 episodes of this season run about 25 min", t)    # V13: the reason, once
        self.assertNotIn("S02E01 runs 25 min", t)


class FindingsLinks(unittest.TestCase):
    """1.3+ext / 3.14 / 1.11"""

    def test_link_goes_to_an_area_with_rows(self):
        h = S.job_findings_link("hygiene-audit", "findings", {"seasons": 4, "setup": 2})
        self.assertIn("href='/fix?area=seasons'", h)
        self.assertIn("6 rows on To fix", h)
        self.assertEqual(S.job_findings_link("hygiene-audit", "findings", {}), "")
        self.assertIn("/fix?area=seasons", S.job_pill("hygiene-audit", dict(HYG, fails=0), {"seasons": 4})[1])

    def test_scorecard_links_indexers_when_to_fix_is_empty(self):
        h = S.job_findings_link("scorecard", "findings", {})
        self.assertIn("href='/indexers'", h)
        self.assertIn("See them on Indexers", h)
        self.assertNotIn("To fix", h)

    def test_rows_on_to_fix_beside_the_files(self):
        h = S.job_findings_link("import-check", "findings", {"import": 119, "language": 24})
        self.assertIn("143 rows on To fix", h)

    def test_4k_copies_are_inventory(self):
        t = S.summary_text("STORAGE AUDIT: 2 duplicate(s), 867 4K copies, file-system checks not run. It only reads.")
        self.assertIn("867 titles also kept in 4K (expected)", t)

    def test_empty_drift_area_explains_itself(self):
        t = text(get(DEMO.port, "/fix?area=drift")[1])
        self.assertIn("Nothing here now", t)
        self.assertIn("From before the last Apply", t)

    def test_big_demo_tasks(self):
        t = text(get(DEMO.port, "/system/tasks")[1])
        self.assertIn("It ran before the last Apply", t)          # 1.3: Edits in Radarr or Sonarr
        self.assertIn("from before the update", t)                # 1.2: hygiene-audit, made by 1.0.1
        self.assertNotIn("exit code 1", t)
        self.assertNotIn('needs a sab block: {', t)               # 1.F57: no config example under a green OK


class StatusWords(unittest.TestCase):
    """1.13 / 1.14 / 1.36 / 1.28 / 1.F63"""

    def test_digest_says_alerts(self):
        title, _ = S.digest_message([], {"verify failed": {}})
        self.assertEqual(title, "Optimizearr daily digest: 0 updates, 1 alert still open")
        self.assertIn("1 alert still open", S.public_body(title, "", "low", "digest"))

    def test_bytes_and_just_now(self):
        self.assertEqual(S.saved_words(7162.2), "7.16 TB")
        self.assertEqual(S.hours_ago_words(0), "just now")
        st = {"strip": {"saved_gb_30d": 7162.2, "verify_age_h": 0.0}, "jobs": {"verify": {"rc": 0}}}
        h = S.status_tiles(st)
        self.assertIn("7.16 TB", h)
        self.assertNotIn("7162.2 GB", h)
        self.assertIn("just now", h)
        self.assertNotIn("0 h ago", h)

    def test_recent_downloads_and_upgrades(self):
        rows = [{"instance": "radarr", "title": "A", "date": "2026-12-04T10:00:00", "change": "new", "score": 0,
                 "codec": "x265"},
                {"instance": "radarr", "title": "B", "date": "2026-12-04T09:00:00", "change": "up", "score": 100,
                 "score_delta": 100, "old_tier": "(no rank)", "tier": "x265 Tier 1", "codec": "x265"}]
        h = S.render_recent_upgrades(rows, "2026-12-04T12:00:00", limit=3, total=40)
        self.assertIn("<h2>Latest imports</h2>", h)          # review 7 (15): Upgrades' name for the same list
        self.assertIn("38 more", h)                               # from the whole report, not the capped feed
        self.assertIn("href='/help#release-group-rank'", h)
        self.assertIn("no release-group rank and no other format matched", h)
        h = S.render_recent_upgrades(rows[1:], "2026-12-04T12:00:00", limit=3)
        self.assertIn("<h2>Latest imports</h2>", h)
        self.assertNotIn("more ·", h)

    def test_big_demo_status(self):
        t = text(get(DEMO.port, "/")[1])
        self.assertNotIn("Tags, import lists and new seasons failed", t)   # 1.1: no red broken now for findings
        self.assertIn("211 more", t)                                       # 1.0.8 B27: five shown, not three
        self.assertIn("7.16 TB", t)


class SetupAndWaiting(unittest.TestCase):
    """1.F56 / 1.F57"""

    def test_probably_fixed_after_folders(self):
        j = {"rc": 2, "summary": "integrity-scan needs storage.path_map (where the arrs' folders are); nothing scanned",
             "setup_fixed": True, "enabled": True, "next": "2026-12-05T04:00:00"}
        self.assertTrue(S.needs_setup(j))
        kind, pill = S.job_pill("integrity-scan", j)
        self.assertEqual(kind, "fixed")
        h = S.render_jobs({"integrity-scan": j}, "2026-12-04T12:00:00", log_links=True)
        # 1.0.7: the plain words come first, the old error folded under them
        self.assertIn("Folders saved since that run:</b> it runs again", h)
        self.assertIn("<summary class=mut>What that run said</summary>", h)
        self.assertLess(h.index("Folders saved since"), h.index("What that run said"))

    def test_libraries_picked_since_the_plex_date_fix_ran(self):
        """1.0.7: "No Plex library is picked" stayed on Tasks after libraries were picked; now the row says so"""
        j = {"rc": 0, "summary": "plex.sections lists no library: pick them on the Plex card", "setup_fixed": True,
             "enabled": True, "next": "2026-12-05T04:00:00"}
        self.assertTrue(S.needs_setup(j))
        h = S.render_jobs({"plex-addedat": j}, "2026-12-04T12:00:00", log_links=True)
        lead = h.split("What that run said")[0]
        self.assertIn("Libraries picked since that run:</b> it runs again", lead)
        self.assertNotIn("No Plex library", lead)
        self.assertEqual(S.job_pill("integrity-scan", dict(j, setup_fixed=False))[0], "setup")

    def test_waiting_for_an_app_is_gray(self):
        j = {"rc": 0, "summary": 'usenet-audit needs a sab block: {"url": "http://sabnzbd:8080"}', "enabled": True}
        kind, pill = S.job_pill("usenet-audit", j)
        self.assertEqual(kind, "waiting")
        # review5-crowding: the pill says the short words (it never wraps), the app on hover and in the row
        self.assertIn(">waiting for its app</span>", pill)
        self.assertIn("title='Waiting for SABnzbd or NZBGet: set it up", pill)
        self.assertNotIn("p-ok", pill)
        h = S.render_jobs({"usenet-audit": j}, "2026-12-04T12:00:00", log_links=True, configured=[])
        self.assertIn(">waiting for its app</span>", h)
        self.assertIn("needs SABnzbd or NZBGet", h)
        self.assertNotIn("{", re.sub(r"<style.*?</style>", "", h))
        self.assertIn("Waiting for SABnzbd or NZBGet: set it up", S.summary_text(j["summary"]))


class FindMatch(unittest.TestCase):
    """1.37"""

    def test_table(self):
        for q, t, want in (("the", "Brotherhood", None), ("the", "The Thing", "The"),
                           ("butthead", "Beavis and Butt-Head", "Butt-Head"), ("amelie", "Amélie (2001)", "Amélie"),
                           ("spider-man", "Spider-Man", "Spider-Man"), ("dont look", "Don't Look Up", "Don't"),
                           ("rother", "Brotherhood", None), ("2001", "Amélie 2001", "2001")):
            self.assertEqual(S.find_match(q, t), want, (q, t))

    def test_detail_match_is_quoted(self):
        items = [{"what": "Some Film", "detail": "grabbed from PixelForge", "library": "radarr", "ignored": False,
                  "area": "group", "id": "x"}]
        h = S.render_find("pixel", items, [])
        self.assertIn("matched “PixelForge” in its details", h)


class ReviewFixes(unittest.TestCase):
    """the review of P12: old results said once, folds only for equal runtimes, a neutral verdict, 0 with a rank,
    pills where the link goes, Find for CJK and across fields, one number on the badge and To fix"""

    def test_old_fleet_never_moves_health_rows(self):
        st = {"jobs": {"fleet": {"rc": 0, "old": True, "summary": "FLEET: 0 danger, 1 warning(s), 5 health error(s)",
                                 "enabled": True, "run_now": True}},
              "to_fix": {"health": 5, "import": 2}}
        broken, probs, _, counts, _ = S.status_lists(st)
        self.assertEqual(counts["old"], [])                     # health is said under Broken now, not twice
        self.assertEqual(counts["problems"], 7)
        self.assertEqual(counts["said_above"], 5)
        h = S.needs_you_html(st)
        self.assertNotIn("From before the update", h)
        # each item counted once (round 26 C3): the 5 health rows are under Broken now, Problems counts the other 2
        self.assertNotIn("of them under Broken now", h)
        self.assertIn("2 more problems", h)
        self.assertEqual(S.old_problem_areas({"health": 5, "problem": 2, "import": 3},
                                             lambda n: {"old": True}), {"import"})

    def test_only_old_lists_is_not_all_good(self):
        st = {"jobs": {"import-check": {"rc": 0, "old": True, "summary": "IMPORT CHECK: 30 suspect file(s)",
                                        "enabled": True, "run_now": True},
                       "audit": {"rc": 0, "summary": "AUDIT: 0 mis-scored"}},
              "to_fix": {"import": 30}}
        h = S.needs_you_html(st)
        self.assertNotIn("All good", h)
        self.assertIn("Nothing new.", h)
        self.assertIn("1 list on To fix is from before the update", h)
        self.assertNotIn("allclear", h)
        # the old row's own button: a read-only Check again of the check that made it
        old = S.status_lists(st)[3]["old"][0]
        self.assertIn(">Check again<", old)
        self.assertIn("value='import-check'", old)

    def test_old_but_ok_result_is_left_alone(self):
        j = {"rc": 0, "old": True, "summary": "HYGIENE AUDIT: nothing to report", "enabled": True, "run_now": True}
        self.assertEqual(S.job_pill("hygiene-audit", j)[0], "ok")
        h = S.render_jobs({"hygiene-audit": j}, "2026-12-04T12:00:00", log_links=True)
        self.assertNotIn("from before the update", h)
        self.assertNotIn("An older version", h)
        self.assertEqual(S.status_lists({"jobs": {"import-check": j}, "to_fix": {}})[3]["old"], [])

    def test_mixed_runtimes_stay_rows(self):
        def row(i, mins):
            return ("sonarr", {"title": "Show", "season": 1, "item_id": 7, "file": f"e{i}.mkv", "file_id": i},
                    [f"runs {mins} min, expected about 45 (cut short, or a sample)"], i)
        left, folded = S.fold_short_seasons([row(1, 5), row(2, 22), row(3, 40)])
        self.assertEqual(folded, [])
        self.assertEqual(len(left), 3)
        # nine of about 25 fold; one of 5 among them stays a row of its own (it keeps Replace file…)
        rows = [row(i, 24 + i % 3) for i in range(9)] + [row(50, 5)]
        left, folded = S.fold_short_seasons(rows)
        self.assertEqual(len(folded), 1)
        self.assertEqual(len(folded[0][3]), 9)
        self.assertEqual([x[3] for x in left], [50])

    def test_folded_row_words(self):
        rows = [("sonarr", {"title": "Show", "season": 1, "item_id": 7, "file": f"e{i}.mkv", "file_id": i},
                 ["runs 25 min, expected about 120 (cut short, or a sample)"], i) for i in range(3)]
        svc = S.Service.__new__(S.Service)
        svc._act_ok = lambda n: True
        out = S.Service._import_fix_rows(svc, rows)
        row = out[0]
        self.assertEqual(row["detail"], "all 3 run about 25 min; Sonarr lists the series at 120 min per episode")
        self.assertIn("These 3 episodes of this season all run about 25 min", row["fix"])
        self.assertNotIn("Every episode", row["fix"])

    def test_zero_score_with_a_rank(self):
        rows = [{"instance": "radarr", "title": "A", "date": "2026-12-04T10:00:00", "change": "new", "score": 0,
                 "tier": "Tier 01", "codec": "x265"}]
        h = S.render_recent_upgrades(rows, "2026-12-04T12:00:00")
        self.assertNotIn("no rank matched", h)
        self.assertNotIn("no release-group rank", h)
        self.assertIn("the formats that matched this release add up to 0", h)
        self.assertIn("Tier 01 · the formats that matched add up to 0", h)
        rows[0]["score"] = False                                 # not a number: no 0 explained
        h = S.render_recent_upgrades([dict(rows[0], tier=None)], "2026-12-04T12:00:00")
        self.assertNotIn("no rank matched", h)

    def test_results_old_only_when_rules_changed(self):
        at = "2026-12-01T00:00:00"
        with mock.patch.object(S, "RESULTS_CHANGED_IN", "0.9.0"), mock.patch.object(T, "VERSION", "1.2.0"):
            self.assertFalse(S.result_is_old({"rc": 0, "ver": "1.1.0"}, at))    # a plain update: not old
            self.assertTrue(S.result_is_old({"rc": 0, "ver": "0.8.0"}, at))
            self.assertTrue(S.result_is_old({"rc": 0}, at))
        with mock.patch.object(S, "RESULTS_CHANGED_IN", "1.2.0"), mock.patch.object(T, "VERSION", "1.1.0"):
            self.assertFalse(S.result_is_old({"rc": 0, "ver": "1.1.0", "rev": S.RESULTS_REV}, at))    # made by this build

    def test_findings_pill_goes_where_the_link_goes(self):
        summ = "IMPORT CHECK: 30 suspect file(s)"
        self.assertEqual(S.findings_href("import-check", summ, {"language": 4}), "/fix?area=language")
        self.assertEqual(S.findings_href("import-check", summ, {"import": 2, "language": 4}), "/fix?area=import")
        self.assertEqual(S.findings_href("import-check", summ, {}), S.report_findings("import-check", summ))

    def test_find_cjk_sharp_s_and_across_fields(self):
        self.assertEqual(S.find_match("物語", "東京物語"), "物語")
        self.assertIsNotNone(S.find_match("ß", "Strasse"))
        self.assertIsNone(S.find_match("rother", "Brotherhood"))        # ASCII still at word starts
        items = [{"what": "Dune", "detail": "grabbed from PixelForge", "library": "radarr", "ignored": False,
                  "area": "group", "id": "x"}]
        self.assertIn("Open on To fix", S.render_find("dune pixel", items, []))

    def test_drift_words_name_settings_too(self):
        j = {"rc": 1, "summary": "DRIFT: radarr: 2 difference(s) from desired state", "stale": True}
        self.assertIn("from before the last Apply or settings change", S.job_pill("drift", j)[1])

    def test_to_fix_tab_leaves_old_lists_out(self):
        items = [{"id": f"import:{i}", "area": "import", "what": f"T{i}", "library": "sonarr", "detail": "d",
                  "fix": "f", "ignored": False} for i in range(3)] + \
                [{"id": "loops:1", "area": "loops", "what": "L", "library": "radarr", "detail": "d", "fix": "f",
                  "ignored": False}]
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"old": n == "import-check"}):
            h = S.render_fix(items, tab="problems")
        self.assertIn("<span class=c>1</span><span class=mut> · 3 from before the update</span>", h)
        self.assertIn("<span class=c>3 · from before the update</span>", h)
        h = S.render_fix(items, tab="problems")
        self.assertIn("<span class=c>4</span>", h)


class ServiceReview(C.ServiceBase):
    """the badge's number and probably fixed, on a real Service"""

    def test_badge_leaves_old_lists_out(self):
        svc = self.service()
        svc.ver_changed_at = "2026-12-01T00:00:00"
        svc.jobs["import-check"] = {"rc": 0, "summary": "IMPORT CHECK: 30 suspect file(s)"}      # no ver: old
        svc.jobs["upgrade-report"] = {"rc": 0, "summary": "x", "ver": T.VERSION, "rev": S.RESULTS_REV}
        svc.jobs["fleet"] = {"rc": 0, "summary": "FLEET: 1 health error(s)"}                     # old, but health
        self.assertEqual(svc.fix_problem_count({"import": 30, "loops": 2, "health": 1, "group": 9}), 3)
        svc.ver_changed_at = None
        self.assertEqual(svc.fix_problem_count({"import": 30, "loops": 2, "health": 1}), 33)

    def test_setup_saved_since(self):
        svc = self.service()
        j = {"rc": 2, "summary": "torrent-audit needs qbit.path_map: {\"<path>\": \"<here>\"}"}
        svc.cfg.pop("qbit", None)
        svc.cfg.pop("transmission", None)
        self.assertFalse(svc.setup_saved_since(j))
        svc.cfg["transmission"] = {"url": "http://transmission:9091", "path_map": {"/downloads": "/data"}}
        self.assertTrue(svc.setup_saved_since(j))               # any torrent client's folders count for it
        j2 = {"rc": 2, "summary": "integrity-scan needs storage.path_map (where the arrs' folders are); nothing scanned"}
        svc.cfg.pop("storage", None)
        self.assertFalse(svc.setup_saved_since(j2))
        svc.cfg["storage"] = {"path_map": {"/movies": "/data/movies"}}
        self.assertTrue(svc.setup_saved_since(j2))
        self.assertFalse(svc.setup_saved_since({"rc": 0, "summary": "ok"}))


if __name__ == "__main__":
    unittest.main()
