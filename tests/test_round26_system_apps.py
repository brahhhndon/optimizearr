"""Round 26, Batch I: System and apps (Apps, Indexers, Tasks and logs, About and support, Help, Undo an apply, the
weekly report). The phone matrix cards, the Retest and Lower its priority confirms, the findings' fix lines, the state
pills, the lone-library matrix, coverage for a library that couldn't be read, Lidarr's settings in words, download
client versions and activity, the Tasks words, the Logs list and the backups headings."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

CSS = S.CSS


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


class AppsCss(unittest.TestCase):
    def test_phone_matrix_cards_show(self):
        # the hiding rule comes before the phone rule, so the phone rule wins (I1)
        hide = CSS.index("div.mxphone{display:none}")
        show = CSS.index("section#matrix div.mxphone{display:block}")
        self.assertLess(hide, show)
        self.assertIn("section#matrix div:has(>table.matrix),section#matrix details.hmore,section#matrix p.mxwide"
                      "{display:none}", CSS)

    def test_fix_column_open_link_on_its_own_line(self):
        self.assertIn(".ftab .acts>a.opn{flex-basis:100%", CSS)

    def test_tasks_widths_leave_room_for_run_now(self):
        self.assertIn("table.tasks th:nth-child(6){width:150px}", CSS)       # round 26 check (I5): wider


class FixConfirms(unittest.TestCase):
    def test_retest_heading_names_the_indexer(self):
        rows = [{"name": "Orbit NZB"}]
        head, _ = S.fix_parts({"do": "prowlarr-retest"}, {"rows": rows})
        self.assertEqual(head, "Test Orbit NZB in Prowlarr again?")
        head, _ = S.fix_parts({"do": "prowlarr-retest"}, {"rows": rows * 3})
        self.assertEqual(head, "Test 3 indexers in Prowlarr again?")

    def test_retest_lists_what_it_tests_and_says_all(self):
        h = S.fix_confirm_text({"do": "prowlarr-retest"}, {"rows": [{"name": "A"}, {"name": "B"}]})
        self.assertIn("In Prowlarr, it tests:", h)
        self.assertIn("<li>A</li><li>B</li>", h)
        self.assertIn("not only the one that failed", h)

    def test_priority_words(self):
        self.assertEqual(S.FIX_CONFIRM_LABEL["indexer-priority"], "Lower its priority")
        self.assertEqual(S.FIX_HEADINGS["indexer-priority"][0].format(name="X"),
                         "Try X last in Prowlarr (priority 50, the lowest)?")

    def _rep(self):
        return {"at": "2026-12-14T20:00:00", "indexer_health": {"rows": [{"id": 4, "name": "Orbit NZB"}]},
                "indexers": [{"indexer": "Orbit NZB", "priority": 20}]}

    def test_shown_priority_from_the_scorecard(self):
        self.assertEqual(S.scorecard_shown_priority(self._rep(), "4"),
                         {"priority": 20, "at": "2026-12-14T20:00:00", "name": "Orbit NZB"})
        self.assertIsNone(S.scorecard_shown_priority(self._rep(), "5"))
        self.assertIsNone(S.scorecard_shown_priority(self._rep(), "4; x"))
        self.assertIsNone(S.scorecard_shown_priority(None, "4"))

    def test_confirm_says_when_prowlarr_differs_from_the_page(self):
        p = {"rows": [{"name": "Orbit NZB", "setting": "Priority", "before": 25, "after": 50}],
             "shown": S.scorecard_shown_priority(self._rep(), "4")}
        h = S.fix_confirm_text({"do": "indexer-priority", "target": "4"}, p)
        self.assertIn("Prowlarr has 25 now (the Indexers page showed 20", h)
        # another indexer's number (an id that moved) is never quoted
        p["rows"][0]["name"] = "TorrentHub"
        self.assertNotIn("the Indexers page showed", S.fix_confirm_text({"do": "indexer-priority"}, p))
        # the same number: nothing to say
        p["rows"][0].update(name="Orbit NZB", before=20)
        self.assertNotIn("the Indexers page showed", S.fix_confirm_text({"do": "indexer-priority"}, p))


class FindingFixes(unittest.TestCase):
    def test_fix_line_starts_with_a_capital(self):
        h = S._findings_table([{"severity": "warning", "check": "x", "msg": "m", "fix": "settings → tags: delete it"}])
        self.assertIn("Settings → tags: delete it", h)

    def test_arrtool_fix_texts(self):
        self.assertTrue(T.MEDIAINFO_FIX.startswith("Turn on Analyse video files"))


class AppsPieces(unittest.TestCase):
    def test_state_pill(self):
        self.assertEqual(S.state_pill("bad", "x<"), "<span class='pill p-bad'>x&lt;</span>")
        self.assertEqual(S.state_pill("warn", "y"), "<span class='pill p-warn'>y</span>")

    def test_other_setting_words(self):
        self.assertIn(">Rename tracks</span>: yes", S.other_setting_html("renameTracks", True))
        self.assertIn("not set", S.other_setting_html("standardTrackFormat", ""))
        self.assertIn("<code>{Artist Name}</code>", S.other_setting_html("artistFolderFormat", "{Artist Name}"))

    def test_lone_libraries_have_nothing_to_compare(self):
        m = {"upgradeAllowed": True}
        rep = {"instances": {"radarr": {"app": "radarr", "matrix": m}, "sonarr": {"app": "sonarr", "matrix": m}}}
        h = S.render_matrix(rep)
        self.assertIn("Nothing to compare", h)
        self.assertNotIn("class=warn", h)

    def test_coverage_of_a_library_that_couldnt_be_read(self):
        rep = {"unreachable": ["radarr-4k"],
               "coverage": [{"uhd": "radarr-4k", "hd": "radarr", "only_4k": 9, "only_hd": 9}]}
        h = S.render_coverage(rep)
        self.assertIn("radarr-4k ↔ radarr: not compared, radarr-4k couldn't be read.", h)
        self.assertNotIn("<table", h)

    def test_client_version_and_activity(self):
        rep = {"download_clients": [{"client": "qBittorrent", "ok": True, "connection": "ok", "version": "v5.1.2",
                                     "queue": 0, "downloading": 0, "stalled": 0}]}
        h = S.render_fleet_clients(rep)
        self.assertIn("<span class=mut>5.1.2</span>", h)
        self.assertIn(">idle<", h)

    def test_summary_shows_every_row_up_to_twelve(self):
        self.assertEqual(S.FLEET_SUMMARY_ALL, 12)


class TasksWords(unittest.TestCase):
    def test_box_is_on_schedule_and_no_guide_link(self):
        t = S.tasks_words("Only reads unless you tick the box below. [[g:x|Guide ↗]]")
        self.assertIn("tick its box on Settings → Schedule", t)
        self.assertNotIn("Guide", t)

    def test_no_double_period_after_undo(self):
        for n, (_, line) in S.JOB_BLURB.items():
            self.assertNotIn("….", line, n)
            self.assertNotIn("..", line.replace("…", ""), n)

    def test_broken_apps_jobs_link_to_apps(self):
        self.assertRegex("their rows on Apps", S._APPS_ROWS_RX)
        self.assertEqual(S.RUN_DOT_WORDS["ok"], "worked")


class Pages(unittest.TestCase):
    def test_about_and_support(self):
        st, page = get(DEMO.port, "/system/about")
        self.assertEqual(st, 200)
        self.assertIn("<h1>About and support</h1>", page)
        self.assertIn("<table class=facts>", page)

    def test_logs_list_names_every_job(self):
        st, page = get(DEMO.port, "/system/logs")
        self.assertEqual(st, 200)
        self.assertIn("nothing yet", text(page))

    def test_backups(self):
        st, page = get(DEMO.port, "/backups")
        self.assertEqual(st, 200)
        w = text(page)
        self.assertIn("Radarr's and Sonarr's own backups", w)
        self.assertIn("Read only libraries are never restored.", w)

    def test_help_starts_in_a_section(self):
        st, page = get(DEMO.port, "/help")
        self.assertIn("<section id=start>", page)
        self.assertIn("About and support → Get help", text(page))

    def test_indexers_lead_is_plain_text(self):
        st, page = get(DEMO.port, "/indexers")
        self.assertEqual(st, 200)
        self.assertNotRegex(page, r"<p class=pans>[^<]*\d+ indexers? needs?")

    def test_apps_read_only_tag(self):
        st, page = get(DEMO.port, "/apps")
        self.assertEqual(st, 200)
        self.assertIn("Read only", text(page))
        self.assertIn("Open each app's Settings → General ↗", text(page))


if __name__ == "__main__":
    unittest.main()
