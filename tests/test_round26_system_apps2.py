"""Round 26 check, system-apps: the items the screenshot check found still open. Sync now's confirm says it syncs (no
"it tests:"), the demo's Delete… confirm names the row's own indexer, a job that ran never says "run it from Tasks",
"· exit code 2" and "· log ●●●" stay whole, Tasks' last column, the short unread pill, the Indexers lead naming every
suggested priority, Set priority to 50 (lowest)… plain on both pages, relative times on Changed and About, the weekly tile and minus
signs, the setup-code list inside step 5, one Backups card, the coverage pair on one line, the phone rules for links in
running text and a lone Filter button, and a library that couldn't be read marked "not compared" on Prowlarr sync."""
import datetime
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import make as M  # noqa: E402
import service as S  # noqa: E402

CSS = S.CSS
NOW = datetime.datetime(2026, 12, 15, 12, 0)


class Auth(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth


class SyncAndDeleteConfirms(unittest.TestCase):
    def test_sync_confirm_does_not_say_tests(self):
        p = M.demo_preview("prowlarr-sync", [])
        self.assertEqual(p["rows"], [])
        self.assertEqual(p["title"], "Sync Prowlarr's indexers to its apps now?")
        h = S.fix_confirm_text({"do": "prowlarr-sync"}, p)
        self.assertNotIn("it tests", h)
        self.assertIn("In Prowlarr: Sync App Indexers.", h)
        # even with rows (an older preview), Sync never lists indexers as tested
        h2 = S.fix_confirm_text({"do": "prowlarr-sync"}, {"rows": [{"name": "TorrentHub"}]})
        self.assertNotIn("it tests", h2)
        self.assertNotIn("<li>TorrentHub</li>", h2)

    def test_retest_confirm_still_lists_what_it_tests(self):
        h = S.fix_confirm_text({"do": "prowlarr-retest"}, M.demo_preview("prowlarr-retest", []))
        self.assertIn("it tests:", h)
        self.assertIn("<li>TorrentHub</li>", h)

    def test_demo_delete_names_the_rows_indexer(self):
        k = next(i + 1 for i, x in enumerate(M.BIG_INDEXERS) if x[0] == "DriftNZB")
        p = M.demo_preview("indexer-delete", [f"--target={k}"])
        self.assertEqual(p["title"], "Delete DriftNZB from Prowlarr?")
        self.assertTrue(p["danger"])
        self.assertEqual(p["rows"], [{"name": "DriftNZB", "setting": "indexer", "after": "deleted",
                                      "before": "Newznab, disabled, no definition"}])
        self.assertNotIn("Orbit NZB", str(p))
        k2 = next(i + 1 for i, x in enumerate(M.BIG_INDEXERS) if x[0] == "SignalBay")
        self.assertEqual(M.demo_preview("indexer-delete", [f"--target={k2}"])["rows"][0]["before"],
                         "Torznab, disabled, no definition")


class DemoTexts(unittest.TestCase):
    SRC = open(os.path.join(os.path.dirname(HERE), "docs", "screenshots", "make.py"), encoding="utf-8").read()

    def test_fix_texts_are_arrtools(self):
        for old in ("Settings → Tags: delete it", "the indexer's settings in the arr (Prowlarr keeps it on later syncs)",
                    "is 10000 MB"):
            self.assertNotIn(old, self.SRC)
        self.assertIn('"Delete it: Settings → Tags"', self.SRC)
        self.assertIn("Give each app its own folder: Settings → Media", self.SRC)
        self.assertIn("T.mb_words(10000)", self.SRC)
        self.assertEqual(T.mb_words(10000), "10 GB")

    def test_every_job_that_ran_has_a_log(self):
        with tempfile.TemporaryDirectory() as d:
            class Svc:
                state_dir = d
                jobs = {"audit": {"last": "2026-12-15T07:03:00", "summary": "AUDIT: 3 mis-scored files"},
                        "never": {}}
            M.fill_job_logs(Svc)
            with open(os.path.join(d, "logs", "audit.log")) as fh:
                self.assertIn("AUDIT: 3 mis-scored files", fh.read())
            self.assertFalse(os.path.exists(os.path.join(d, "logs", "never.log")))


class JobLogEmpty(unittest.TestCase):
    def test_a_job_that_ran_says_its_log_was_cleared(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "logs"))
            h = S.render_logs(d, "audit", now=NOW, jobs={"audit": {"last": "2026-12-15T07:03:00"}})
            self.assertIn("left no lines here: the log was cleared or rotated.", h)
            self.assertNotIn("run it from Tasks", h)
            h2 = S.render_logs(d, "audit", now=NOW, jobs={})
            self.assertIn("run it from Tasks", h2)


class StrandedTokens(Auth):
    def test_exit_code_stays_whole(self):
        h = S.error_detail_html("not reachable: radarr-4k (connection refused) · exit code 2")
        self.assertIn("refused)<span class=nw>&nbsp;· exit code 2</span></code>", h)

    def test_tasks_rows(self):
        jobs = {"audit": {"enabled": True, "last": "2026-12-15T07:03:00", "rc": 0, "summary": "AUDIT: ok",
                          "runs": [{"at": "2026-12-15T07:03:00", "rc": 0, "kind": "ok"}]},
                "queue-clean": {"enabled": True, "last": "2026-12-15T07:03:00", "rc": 0, "summary": "ok"},
                "backup": {"enabled": False}}
        h = S.render_jobs(jobs, NOW, log_links=True)
        self.assertIn("&nbsp;<span class=nw>· <a href='/system/logs?job=audit'", h)
        self.assertIn(">schedule only</span>", h)
        self.assertNotIn("runs on its schedule only (it can write)", h)
        # the off table: no off job has run, so no Last run and Took columns
        off = h.split("<details class=toffs>", 1)[1]
        self.assertIn("<table class='tasks toff'><tr><th>job</th><th>result</th><th>next</th>", off)
        self.assertNotIn("<th>last run</th>", off)
        self.assertIn("table.tasks.toff th:nth-child(4){width:150px}", CSS)
        self.assertIn("table.tasks th:nth-child(6){width:150px}", CSS)

    def test_off_table_keeps_columns_when_one_ran(self):
        jobs = {"backup": {"enabled": False, "last": "2026-12-14T07:03:00", "rc": 0, "summary": "ok", "duration": 4}}
        h = S.render_jobs(jobs, NOW, log_links=True)
        self.assertNotIn("toff", h.split("<details class=toffs>", 1)[1])

    def test_schedule_links_stay_whole(self):
        src = _testenv.service_source()
        self.assertNotRegex(src, r"<a href='\{schedule_href\([^)]*\)\}'>Settings → ")

    def test_changed_table(self):
        h = S.render_fix_recent([{"at": "2026-12-15T12:41:00", "what": "Prowlarr: Harborline: Enabled on → off",
                                  "why": "no undo"}])
        self.assertIn("<span class=nw>on → off</span>", h)
        self.assertIn("<time title='2026-12-15 12:41'>", h)
        self.assertNotIn(">2026-12-15 12:41<", h)


class AppsPieces(Auth):
    def test_unread_pill_short(self):
        rep = {"instances": {}, "unreachable": ["sonarr-4k"],
               "errors": {"sonarr-4k": "sonarr-4k: HTTP 500 from /api/v3/system/status"}}
        h = S.render_fleet(rep)
        # 1.0.8 C3: the pill in State, its why in the to look at column
        self.assertRegex(h, r"<span class='pill p-bad'>couldn&#x27;t be read</span></div></td><td[^>]*><div class=v>"
                            r"<a href='#unreachable'>why ↑</a>")

    def test_coverage_pair_on_one_line(self):
        h = S.render_coverage({"coverage": [{"uhd": "radarr-4k", "hd": "radarr", "only_4k": 1, "only_hd": 0,
                                             "only_4k_titles": ["Heat (1995)"]}]})
        self.assertIn("<td class=nw>radarr-4k ↔ radarr</td>", h)

    def test_phone_rules(self):
        self.assertIn(":is(p,#coverage td div.mut) a.tl{display:inline;padding:0;margin:0}", CSS)
        self.assertIn(":is(p,li) a.opn{display:inline;min-height:0}", CSS)
        self.assertIn("form.filters:not(:has(>select))>input[type=search]{flex:1 1 0;min-width:0}", CSS)

    def test_try_it_last_plain_on_indexers(self):
        rep = {"prowlarr": {"indexer_health": {"rows": [
            {"id": 3, "name": "Orbit NZB", "enable": True, "priority": 20, "flags": ["SLOW"], "queries": 40}]}}}
        h = S.render_fleet_indexers(rep)
        self.assertIn("Set priority to 50 (lowest)…", h)
        self.assertNotIn("rowpri", h)


class IndexersSync(Auth):
    def test_unread_library_not_compared(self):
        fl = {"unreachable": ["sonarr-anime"], "prowlarr": {"sync": [
            {"arr": "sonarr-anime", "state": "no app", "missing": [], "extra": [], "local": [], "priority": []},
            {"arr": "radarr", "state": "drift", "missing": ["NZBVault"], "extra": [], "local": [], "priority": []}]}}
        h = S.render_prowlarr_sync(fl)
        self.assertIn("<b class=mut>sonarr-anime</b>: couldn&#x27;t be read on the last Apps check: not compared.", h)
        self.assertNotIn("Prowlarr has no app for this library", h)


class AboutWeeklyBackups(Auth):
    def test_setup_code_list_inside_step_5(self):
        h = S.lost_password_html("/config/state/setup-code.txt", "/config/secrets.json")
        self.assertRegex(h, r"The code is in [^<]*:<ul class=help>")
        self.assertTrue(h.endswith("</ul></li></ol>") or "</ul></li></ol><p" in h)

    def test_weekly_delta_minus(self):
        self.assertEqual(S._weekly_count_delta(5, 7), "−2")
        self.assertEqual(S._weekly_count_delta(7, 5), "+2")

    def test_one_backups_card_when_empty(self):
        h = S.render_backups([])
        self.assertNotIn("<h2>Backups</h2>", h)
        self.assertIn("<h2>Backups before Apply</h2><p class=mut id=backup-list>No backups yet: the first apply takes "
                      "one.", h)


if __name__ == "__main__":
    unittest.main()
