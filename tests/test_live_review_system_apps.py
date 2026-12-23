"""Live review 2026-12-21, system area: Apps and Tasks.

- system-2: Apps' "N things to look at" says what it holds in warnings (libraries, Prowlarr); the libraries' heading
  and chip say they count libraries; Tasks' Apps check line says how its count differs from Apps'.
- system-4: the library folds are one fold under the table, not a second list of the same names.
- system-5: the version is said once when every library of an app runs the same one; a column only when they differ.
- system-6: a row whose findings are all in a Same fix group still names its first finding.
- system-7: no "back back"; no two colons in the episode-title fix's line.
- system-8: what it means folds under the check's name, no column of its own."""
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


def rep(versions=("6.0.4", "6.0.4")):
    inst = {}
    for i, v in enumerate(versions):
        inst[f"radarr{i}"] = {"app": "radarr", "version": v, "ui": f"http://r{i}:7878", "health": [], "findings": [
            T.finding("warn", "propers", "Propers on"), T.finding("warn", "free-space", "61 GB free")]}
    inst["sonarr"] = {"app": "sonarr", "version": "4.0.17", "ui": "http://s:8989", "health": [], "findings": []}
    return S.clean_report("fleet", {"at": "2026-12-21T10:00:00", "instances": inst, "prowlarr": {
        "name": "prowlarr", "health": [], "findings": [T.finding("warn", "x-check", "something in Prowlarr")]}})


class AppsCounts(unittest.TestCase):
    def test_summary_says_what_it_holds(self):
        h = S.render_fleet(rep(), None, {})
        self.assertIn("3 things to look at ↓", h)
        self.assertIn("(each app counts once · inside them: 4 warnings in 2 libraries, 1 warning in Prowlarr)", h)
        t = S.apps_tally(rep(), {})
        self.assertEqual((t["libs"], t["lib_warn"], t["pr_warn"]), (2, 4, 1))

    def test_heading_counts_libraries(self):
        h = S.render_fleet(rep(), None, {})
        self.assertIn("<h2>Radarr and Sonarr libraries <span class=mut>(3)</span></h2>", h)

    def test_tasks_line_explains_the_difference(self):
        h = S.fleet_tasks_note(rep(), {})
        self.assertIn("On Apps: <a href='/apps#look'>3 things to look at</a>", h)
        self.assertIn("4 warnings in 2 libraries, 1 warning in Prowlarr", h)
        self.assertIn("title='{raw}Apps counts each app once", h)
        self.assertEqual(S.fleet_tasks_note({}, {}), "")
        # live re-check system-2: Tasks' row says Apps' count only; the check's own count line is in its title
        jobs = {"fleet": {"enabled": True, "rc": 0, "summary": "FLEET: 0 danger, 19 warning(s), 0 health error(s) "
                                                               "on 13 instance(s), 0 new", "at": "2026-12-21T05:00:00"}}
        t = S.render_jobs(jobs, None, notes={"fleet": h})
        vis = re.sub(r"title='[^']*'", "", t)
        self.assertIn("On Apps: <a href='/apps#look'>3 things to look at</a>", vis)
        self.assertNotIn("19 warnings", vis)
        self.assertIn("title='The check&#x27;s own line: 19 warnings across 13 apps read", t)
        self.assertNotIn("{raw}", t)
        self.assertIn("across 14 apps read", S.summary_text(
            "FLEET: 0 danger, 22 warning(s), 1 health error(s) on 14 instance(s), 0 new"))


class AppsTable(unittest.TestCase):
    def test_one_version_said_once(self):
        h = S.render_fleet(rep(), None, {})
        self.assertIn("Radarr 6.0.4 on all 2 · Sonarr 4.0.17 on its one library", h)
        self.assertNotIn("title='Sort by Version'", h)
        self.assertNotIn("<span class=mut>radarr 6.0.4</span>", h)

    def test_differing_versions_keep_a_column(self):
        h = S.render_fleet(rep(("6.0.4", "6.0.4", "5.2.0")), None, {})
        self.assertIn("title='Sort by Version'", h)
        self.assertIn("Radarr 6.0.4 on 2 of 3 (the others in the version column)", h)
        self.assertIn("<span class=mut>radarr 5.2.0</span>", h)
        self.assertNotIn("<span class=mut>radarr 6.0.4</span>", h)

    def test_read_only_tag_never_wraps(self):
        h = S.render_fleet(rep(), None, {"radarr0": {"app": "radarr", "mode": "protect"}})
        self.assertIn("<span class='mut nw'>Read only</span>", h)

    def test_library_folds_are_one_fold(self):
        h = S.render_fleet(rep(), None, {})
        self.assertEqual(h.count("<details class='hmore libfolds'>"), 1)
        self.assertIn("Each library's findings and fixes (2)", h)
        h = S.render_fleet(rep(), None, {}, open_lib="radarr1")
        self.assertIn("<details class='hmore libfolds' open>", h)
        self.assertIn("<details class=fleetlib id='i-radarr1' open>", h)

    def test_same_fix_row_names_its_finding(self):
        frows = [{"sev": "warn", "check": "indexer-blocklist", "key": "indexer-blocklist", "msg": "off"}]
        w = S.apps_look_words(frows, "/apps?open=x#i-x", {"indexer-blocklist": "bulk-a"})
        self.assertTrue(w.startswith(S._e(S.check_words("indexer-blocklist"))), w)
        self.assertIn("same fix ↑", w)
        self.assertIn("details ↓", w)

    def test_one_shape_and_two_fixes_read_apart(self):
        # live re-check system-6: a row whose finding has no Same fix group reads like the others (title, then
        # details ↓); two groups are two different links, each named by its check
        w = S.apps_look_words([{"sev": "warn", "check": "propers", "key": "propers"}], "#i-a")
        self.assertEqual(w, f"{S._e(S.check_words('propers'))}<span class=dsep> · </span><a class=nw href='#i-a'>details ↓</a>")
        frows = [{"sev": "warn", "check": "indexer-failing", "key": "indexer-failing"},
                 {"sev": "warn", "check": "indexer-blocklist", "key": "indexer-blocklist"}]
        w = S.apps_look_words(frows, "#i-x", {"indexer-failing": "bulk-arr-retest",
                                              "indexer-blocklist": "bulk-indexer-reject-blocklisted"})
        self.assertEqual(w.count("same fix"), 2)
        self.assertNotIn("same fix ↑", w)
        self.assertIn("href='#bulk-arr-retest'>same fix: ", w)
        self.assertIn("href='#bulk-indexer-reject-blocklisted'>same fix: ", w)


class AppsWords(unittest.TestCase):
    def test_no_doubled_words(self):
        r = [{"at": "2026-12-21T10:00:00", "do": "mm-propers", "what": "x: a → b", "instance": "radarr",
              "undo": {"do": "mm-propers", "label": "Undo…"}}]
        h = S.render_fix_recent(r)
        self.assertNotIn("back back", h)
        self.assertIn("puts the old value back the same way", h)
        self.assertEqual(S.APPS_BULK_WHY["mm-episode-title"].count(":"), 0)

    def test_what_it_means_under_the_check(self):
        h = S._findings_table([{"sev": "warn", "check": "indexer-blocklist", "msg": "m"}])
        self.assertNotIn("what it means</th>", h)
        self.assertRegex(h, r"<td><span title='indexer-blocklist'>[^<]*</span><details class=fmean><summary>What it means</summary>")


class TasksPage(unittest.TestCase):
    def test_sweep_reason_has_its_own_row(self):
        r = S.sweep_why_row({"shown": "waiting on a safety check"},
                            "Waiting on a safety check: binhex-radarr-disney: 3 of 5 indexers unavailable")
        self.assertEqual(r, "<tr class=swwhy><td colspan=6 class=mut>binhex-radarr-disney: 3 of 5 indexers "
                            "unavailable</td></tr>")
        self.assertEqual(S.sweep_why_row({"shown": "running"}, ""), "")

    def test_the_config_check_link_works_from_a_filtered_list(self):
        # a filter may leave the Config check's row out, so the link names the page with every job
        self.assertIn("href='/system/tasks#job-verify'", S.sweep_why_row({"shown": "held"}, "why", True))

    def test_empty_queue_is_one_line(self):
        h = S.run_queue_html([], None)
        self.assertIn("class='runqueue rqe' id=run-queue><h2>Running and queued</h2>", h)
        self.assertNotIn("whatever started it", h)

    def test_run_all_small_print_is_one_line(self):
        row = S.run_all_row({"old": 1, "checks": 27, "minutes": 25})
        self.assertEqual(row.count("<p class=mut>"), 1)
        self.assertIn("(about 25 minutes). The jobs that change things", row)

    def test_result_lines(self):
        self.assertEqual(S.plural_fix("158 2160p file(s)"), "158 2160p files")
        self.assertIn("500+ stale (the list stops at 500)", S.summary_text("Missing in plex 12, stale 500"))
        h = S.job_findings_link("import-check", "findings", {"import": 2, "language": 5}, "225 suspect file(s)")
        self.assertIn("Not 225: a row can hold several</div>", h)
        self.assertIn("title='To fix counts the rows to do: one row can hold several files", h)
        self.assertNotIn("Not 2:", S.job_findings_link("import-check", "findings", {"import": 2}, "2 broken"))

    def test_dots_have_a_label(self):
        j = {"runs": [{"at": "2026-12-20T10:00:00", "kind": "ok"}, {"at": "2026-12-21T10:00:00", "kind": "findings"}]}
        h = S.run_dots("fleet", j)
        self.assertRegex(h, r"<span class=rdots role=group title='Last 2 runs, oldest first: [^']+'")


class Sidebar(unittest.TestCase):
    def test_closed_section_names_its_one_page(self):
        spec = S.nav_group_spec("System", ["/setup", "/apps", "/indexers"], {"/apps": (11, "warn")})
        self.assertEqual(spec["pg"], "Apps")
        self.assertIn("<span class=gpn aria-hidden=true>Apps </span><span aria-hidden=true>11</span>",
                      S.nav_badge_html(spec))
        both = S.nav_group_spec("System", ["/apps", "/indexers"], {"/apps": (2, "warn"), "/indexers": (1, "warn")})
        self.assertEqual(both["pg"], "")
        self.assertEqual(S.nav_group_spec("the menu", ["/apps"], {"/apps": (2, "warn")})["pg"], "")


class Indexers(unittest.TestCase):
    def test_rss_grabs_say_why_they_differ(self):
        h = S.render_load_report({"at": "2026-12-21T10:00:00", "instances": {
            "sonarr": {"rss_interval": 15, "grabs_30d": 5, "monitored": 3, "rss_indexers": 2}}})
        self.assertIn("Sonarr records a season pack once for each episode in it", h)


    def test_left_out_suggestions_are_gray(self):
        rep = {"at": "2026-12-18T10:00:00", "indexers": [
            {"indexer": "A", "priority": 25, "suggest": 10, "grabs": 9},
            {"indexer": "B", "priority": 25, "suggest": 40, "grabs": 9}],
            "indexer_health": {"rows": [{"name": "A", "id": 1}, {"name": "B", "id": 2, "enable": False}]}}
        h = S.render_scorecard(rep)
        self.assertIn("<b class=sugp>→ 10</b>", h)
        self.assertIn("<span class='mut sugoff' title='off in Prowlarr'>→ 40 <span class=nw>(left out)</span></span>", h)
        self.assertNotIn("<b class=sugp>→ 40</b>", h)


class Schedule(unittest.TestCase):
    def test_run_these_now_names_what_it_leaves_out(self):
        src = _testenv.service_source()
        self.assertIn('rows.setdefault(grp + "#raout", [])', src)
        self.assertIn("left out: ", src)


class TasksTop(unittest.TestCase):
    def test_empty_queue_is_hidden_and_run_all_is_one_paragraph(self):
        # live re-check system-10: an empty Running and queued shows nothing (script fills it when a job starts)
        self.assertIn("section.runqueue.rqe:not(:has(table,.rbhead)){display:none}", S.CSS)
        self.assertIn("class='runqueue rqe'", S.run_queue_html([], None))
        h = S.run_all_row({"checks": 3, "minutes": 25, "not_checks": ["posters"]})
        self.assertEqual(h.count("<p class=mut>"), 1)
        self.assertIn("(about 25 minutes).", h)


class ActivityRows(unittest.TestCase):
    NOW = "2026-12-21T09:00:00"

    def test_a_run_says_its_span(self):
        # live re-check system-14: named by its start, listed by its last change: both said
        es = [{"at": "2026-12-21T14:00:10", "journal": "sweep-20261221-115300.jsonl"},
              {"at": "2026-12-21T12:10:00", "journal": "sweep-20261221-115300.jsonl"}]
        self.assertTrue(S.run_span_words("sweep-20261221-115300.jsonl", es).endswith("Dec 21 11:53 to 14:00"))
        one = [{"at": "2026-12-21T11:53:20"}]
        self.assertTrue(S.run_span_words("sweep-20261221-115300.jsonl", one).endswith("Dec 21 11:53"))
        self.assertEqual(S.run_span_words("odd-name", es), "odd-name")

    def test_overnight_rows_put_the_release_under_the_title_and_pill_results(self):
        # live re-check system-14/15
        ups = [{"date": "2026-12-21T02:00:00", "instance": "sonarr", "title": "The Hawk S01E02", "change": "up",
                "release": "The.Hawk.S01E02.1080p.WEB-DL-GRP"}]
        jobs = {"groups-report": {"summary": "GROUPS REPORT: 2 new group(s): A, B", "last": "2026-12-21T03:00:00",
                                  "runs": [{"at": "2026-12-21T03:00:00", "kind": "findings", "rc": 1}]}}
        rows, _a, _b = S.overnight_events([], jobs, ups, self.NOW)
        imp = next(r for r in rows if r["kind"] == "import")
        self.assertEqual(imp["result"], "upgraded")
        self.assertEqual(imp["change"], "The.Hawk.S01E02.1080p.WEB-DL-GRP")
        h = S.history_row_html(imp, self.NOW, {})
        self.assertIn("<div class='mut hchg'>The.<wbr>Hawk.<wbr>S01E02.<wbr>1080p.<wbr>WEB-<wbr>DL-<wbr>GRP</div>", h)
        self.assertIn("<span class='pill p-ok'>upgraded</span></td>", h)
        job = next(r for r in rows if r["kind"] == "job")
        hj = S.history_row_html(job, self.NOW, {})
        self.assertIn("<span class='pill p-run'>found something</span>", hj)
        self.assertIn("2 new groups", hj)                       # its own result, not only "found something"


if __name__ == "__main__":
    unittest.main()
