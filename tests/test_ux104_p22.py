"""1.0.4 UX, package P22: Logs and job rows.

- 1.F17: the service log (and the page's writes, the cookie cache) gets no "What to do" box and no "Open it on Tasks"
  button; a RESOLVED line is never an error; plan and apply point to Changes.
- 1.F58: "652 parser checks, 0 failures" is not an error line (not red, not kept by Errors only).
- 1.F18: verify, plan and apply show their newest run whole when it is longer than 400 lines; "N earlier lines not
  shown" when the top is cut; a run longer than the page reads says its top is not shown. Fixture lines carry the
  "HH:MM:SS " stamp the service's pump writes (only a run's own ===== line has none).
- 3.23: "Last result" on a log reads as its Tasks row (plain words, the fix links).
- 3.24: a run dot links only to a run the log page shows; otherwise "not in the lines the log page shows".
- 7.26: the config check's and the plan's markers are explained only on the logs that print them; ===== and ## on
  all logs with runs.
- 7.F27: the service, plan and apply logs have names; Apply's log says "custom format", not "CF".
- 2.F6: the current filter is marked (aria-current) and said in words.
- 3.F16: Problems alerts' "What to do" names only buttons the row shows: a link under More says so, Apply failed
  has the Run plan again button, a full disk links Storage.
- 3.F25: a timed-out job says the limit is in the config file (folded key, an example above the limit it hit) and
  links its log; its log page's What to do says so, with the log line itself as the last error.
- 3.17+ext: a failed job's own sentence on Tasks links the places it names (Status, Settings places, its log).
- 7.F28: a disabled Run now says "Run now (ready in 2 min)" with the reason beside it."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def logs_dir(lines_by_name):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "logs"))
    for n, lines in lines_by_name.items():
        with open(os.path.join(d, "logs", f"{n}.log"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
    return d


class ServiceLogNotARun(unittest.TestCase):
    """1.F17"""
    SERVICE = ["12-14 09:00 ALERT apply from the page failed: radarr: HTTP 500",
               "12-14 11:00 RESOLVED apply from the page failed: resolved after 2 h", "12-14 11:00 config reloaded"]

    def test_no_what_to_do_on_the_service_log(self):
        self.assertEqual(S.log_what_to_do("service", self.SERVICE), "")
        for n in ("page-write", "cfcache"):
            self.assertEqual(S.log_what_to_do(n, ["x failed: boom"]), "")

    def test_resolved_is_not_an_error(self):
        self.assertFalse(S.log_line_is_error(self.SERVICE[1]))
        self.assertTrue(S.log_line_is_error(self.SERVICE[0]))
        h = S.log_what_to_do("audit", ["===== 2026-12-14 09:00:00 arrtool audit", self.SERVICE[1]])
        self.assertNotIn("What to do", h)

    def test_service_log_page(self):
        d = logs_dir({"service": self.SERVICE})
        h = S.render_logs(d, "service")
        self.assertNotIn("Open it on Tasks", h)
        self.assertNotIn("#job-service", h)
        self.assertNotIn("What to do", h)
        self.assertIn("Service (the scheduler and the page)", h)
        self.assertNotIn("<b>=====</b>", h)                        # no runs in it: its legend says so
        # Errors only keeps the alert, not the line that says it cleared
        h = S.render_logs(d, "service", level="error")
        self.assertIn("ALERT apply", h)
        self.assertNotIn("RESOLVED apply", h)

    def test_apply_log_points_to_changes(self):
        h = S.log_what_to_do("apply", ["===== 2026-12-14 09:00:00 arrtool apply", "POST-APPLY CHECKS FAILED"])
        self.assertIn("What to do", h)
        self.assertIn("href='/changes#plan'>Open Changes →</a>", h)
        self.assertNotIn("Tasks", text(h))

    def test_job_log_keeps_its_tasks_button(self):
        h = S.log_what_to_do("audit", ["===== 2026-12-14 09:00:00 arrtool audit", "CRASHED: Traceback boom"])
        self.assertIn("href='/system/tasks#job-audit'>Open it on Tasks →</a>", h)

    def test_big_demo_service_log(self):
        st, page = get(DEMO.port, "/system/logs?job=service")
        self.assertEqual(st, 200)
        self.assertIn("RESOLVED apply from the page failed", page)
        self.assertNotIn("What to do", text(page))
        self.assertNotIn("Open it on Tasks", page)


class ZeroFailures(unittest.TestCase):
    """1.F58"""

    def test_zero_failures_line(self):
        ln = "652 parser checks, 0 failures, 0 inconclusive"
        self.assertFalse(S.log_line_is_error(ln))
        self.assertTrue(S.log_line_is_error("652 parser checks, 2 failures, 0 inconclusive"))
        h, kept = S.log_view(["===== 2026-12-14 09:00:00 arrtool verify", ln, "VERIFY PASSED"], "error")
        self.assertEqual(kept, 0)
        h, _ = S.log_view([ln], "")
        self.assertNotIn("lerr", h)

    # 1.3.0 (F16-1, F16-2): lines as arrtool prints them (made-up names), and whether each is a failure
    LINES = (
        (False, "  radarr: Radarr 5.14, health 0 error(s), 0 warning(s)"),
        (False, "FLEET: 0 serious, 0 warnings, 0 health errors on 2 apps"),
        (False, "652 parser checks, 0 failures, 0 inconclusive"), (False, "0 health error(s), 0 not reachable"),
        (False, "  LEAVING SOON: The Terror (2018) S01, 24 days left"), (False, "  Terrorvision (1986): kept"),
        (False, "===== radarr (test title: x)"), (False, "  [ok  ] a release that scores 3700"), (False, "VERIFY PASSED"),
        (False, "  read 1500 titles"), (False, "restore STOP point: none"),
        (True, "FLEET: 10 health errors on 2 apps"), (True, "  radarr: health 1 error(s), 0 warning(s)"),
        (True, "STOP: not found / not reachable: radarr (name not found)"), (True, "STOP: nothing to do here"),
        (True, "not reachable: sonarr-4k (HTTP 401 Unauthorized)"), (True, "STOP: permission denied: /config/x"),
        (True, "  sonarr: HTTP 503"), (True, "  sonarr: HTTP Error 500: Internal"), (True, "Killed"),
        (True, "WARNING: could not write fleet.json"), (True, "couldn't read it"), (True, "KeyError: 'qualityProfileId'"),
        (True, "Traceback (most recent call last):"), (True, "  [FAIL] radarr: x"), (True, "VERIFY FAILED - locked"),
        (True, "         formats: ['a']  missing: ['b']  unexpected: ['a']"), (True, "SAFETY STOP: 40 titles"),
        (True, "TIMED OUT: audit ran past its limit"), (True, "ABORT: radarr: connection refused"))

    def test_a_table_of_real_lines(self):
        for want, ln in self.LINES:
            for stamp in ("", "03:30:01 ", "12-14 09:00 "):
                self.assertEqual(S.log_line_is_error(stamp + ln), want, stamp + ln)

    def test_what_to_do_goes_by_the_jobs_result(self):
        """a run that ended well gets no What to do box, whatever its log says; a failed one does"""
        d = logs_dir({"fleet": ["===== 2026-12-14 09:00:00 arrtool fleet"] + stamped(
            ["  sonarr: HTTP 503", "FLEET: 1 health error on 2 apps"])})
        now = "2026-12-14T09:01:00"
        for j, box in (({"rc": 0, "last": now, "summary": "FLEET: 1 health error on 2 apps"}, False),
                       ({"rc": 2, "fails": 1, "last": now, "summary": "ABORT: sonarr: HTTP 503"}, True),
                       ({"rc": 2, "fails": 1, "last": now, "summary": "ABORT: sonarr: HTTP 503", "running": True}, False), ({}, True)):
            self.assertEqual("What to do:" in S.render_logs(d, "fleet", jobs={"fleet": j}), box, j)

    def test_a_search_reads_the_whole_log_and_its_older_copies(self):
        """1.3.0 (F16-4): before, only the lines shown were searched"""
        run = lambda day, *x: [f"===== 2026-12-{day} 03:30:00 arrtool audit"] + stamped(x)  # noqa: E731
        d = logs_dir({"audit": run("13", "  a needle in the hay", "x failed: far up") + run("14", *[f"line {i}" for i in range(900)]),
                      "audit.log.1x": ["needle"], "service": ["12-14 09:00 ALERT nothing like it"]})
        with open(os.path.join(d, "logs", "audit.log.1"), "w") as fh:
            fh.write("\n".join(run("01", "old NEEDLE", "apikey=SECRETSECRETSECRET1234") + [""]))
        h = S.render_logs(d, "audit", q="needle")
        self.assertIn("2 lines in the whole log and its older copies", h)
        self.assertLess(h.index("old NEEDLE"), h.index("a needle in the hay"))
        self.assertIn("id='run-20261213-0330'", h)
        self.assertIn("x failed: far up", S.render_logs(d, "audit", level="error"))
        self.assertIn("No line matches", S.render_logs(d, "audit", q="nowhere"))
        # a key in a log is blanked, and a search for it says nothing
        self.assertIn("[redacted]", S.render_logs(d, "audit", q="apikey"))
        self.assertIn("No line matches", S.render_logs(d, "audit", q="SECRETSECRET"))
        self.assertIn("No line matches", S.render_logs(d, q="SECRETSECRET"))
        with mock.patch.object(S, "LOG_LINES", 5):
            h = S.render_logs(d, "audit", q="line")
            self.assertIn("The newest 5 lines in the whole log and its older copies; older ones are left out.", h)
            self.assertIn("line 899", h)
            self.assertNotIn("line 894<", h)

    def test_one_box_searches_every_log_and_a_hit_opens_its_run(self):
        d = logs_dir({"audit": ["===== 2026-12-13 03:30:00 arrtool audit", "03:30:01 one needle", "===== 2026-12-14 03:30:00 arrtool audit",
                                "03:30:01 two"], "service": ["12-14 09:00 a needle too"]})
        self.assertIn("placeholder='find in all logs'", S.render_logs(d))
        h = S.render_logs(d, q="needle")
        self.assertIn("2 lines in all logs", h)
        self.assertIn("href='/system/logs?job=audit&amp;run=run-20261213-0330'", h)
        self.assertIn("href='/system/logs?job=service&amp;q=needle'", h)
        one = S.render_logs(d, "audit", run="run-20261213-0330")
        self.assertIn("one needle", one)
        self.assertNotIn("03:30:01 two", one)
        self.assertIn("03:30:01 two", S.render_logs(d, "audit", run="run-20261213-0331"))       # not there: the newest lines
        with mock.patch.object(S, "LOG_FIND_BYTES", 40):
            self.assertIn("not everything was read", S.render_logs(d, q="needle"))

    def test_big_demo_errors_only(self):
        st, page = get(DEMO.port, "/system/logs?job=verify&level=error")
        self.assertEqual(st, 200)
        self.assertNotIn("0 failures", page)
        self.assertIn("No line matches", page)


def stamped(lines, hh="03:30"):
    """printed lines as the service's pump writes them: each with its time"""
    return [f"{hh}:{i % 60:02d} {x}" for i, x in enumerate(lines)]


class WholeRun(unittest.TestCase):
    """1.F18"""

    def test_long_verify_run_shown_whole(self):
        old = ["===== 2026-12-13 03:30:00 arrtool verify"] + stamped([f"  [ok  ] old {i}" for i in range(50)])
        new = ["===== 2026-12-14 03:30:00 arrtool verify"] + stamped(
            ["===== libone (test title: x)", "  [FAIL] first library"] + [f"  [ok  ] libtwo {i}" for i in range(600)]
            + ["602 parser checks, 1 failures, 0 inconclusive"])
        d = logs_dir({"verify": old + new, "audit": old + new})
        lines, earlier = S.log_lines_shown(os.path.join(d, "logs", "verify.log"), "verify")
        self.assertEqual(lines[0], new[0])
        self.assertEqual(len(lines), len(new))
        self.assertEqual(earlier, len(old))
        h = S.render_logs(d, "verify")
        self.assertIn("[FAIL] first library", h)
        self.assertIn("its newest run, whole (604 lines)", h)
        self.assertIn("51 earlier lines not shown", h)
        # the run's failure is found, red, on stamped lines
        self.assertIn("What to do", S.log_what_to_do("verify", lines))
        self.assertIn("<span class=lerr>03:30:01   [FAIL] first library</span>", h)
        self.assertNotIn("lerr>03:30:42   [ok", h)
        # another job's log keeps the last 400 lines
        lines, earlier = S.log_lines_shown(os.path.join(d, "logs", "audit.log"), "audit")
        self.assertEqual(len(lines), S.LOG_LINES)
        self.assertEqual(earlier, len(old) + len(new) - S.LOG_LINES)

    def test_run_longer_than_the_cap_says_its_top_is_cut(self):
        n = S.LOG_RUN_CAP + 1001
        d = logs_dir({"plan": ["===== 2026-12-14 03:30:00 arrtool plan"] + stamped([f"  CREATE CF x{i}" for i in range(n)])})
        lines, earlier = S.log_lines_shown(os.path.join(d, "logs", "plan.log"), "plan")
        self.assertEqual(len(lines), S.LOG_RUN_CAP)
        self.assertEqual(earlier, 1002)
        h = text(S.render_logs(d, "plan"))
        self.assertNotIn("whole", h)
        self.assertIn("the last 2,000 lines of its newest run (its top is not shown)", h)
        self.assertIn("1,002 earlier lines not shown", h)

    def test_run_longer_than_the_bytes_drops_the_cut_line(self):
        long_ = "x" * 900
        d = logs_dir({"verify": ["===== 2026-12-14 03:30:00 arrtool verify"]
                      + stamped([f"  [ok  ] {i:04d} {long_}" for i in range(900)])})
        path = os.path.join(d, "logs", "verify.log")
        self.assertGreater(os.path.getsize(path), S.LOG_RUN_BYTES)
        lines, _ = S.log_lines_shown(path, "verify")
        self.assertRegex(lines[0], r"^03:30:\d\d   \[ok  \] \d{4} x+\Z")       # whole, not cut mid-line
        self.assertIn("of its newest run (its top is not shown)", text(S.render_logs(d, "verify")))

    def test_whole_run_uses_thousands_separator(self):
        d = logs_dir({"apply": ["===== 2026-12-14 03:30:00 arrtool apply"] + stamped([f"  line {i}" for i in range(1200)])})
        self.assertIn("its newest run, whole (1,201 lines)", text(S.render_logs(d, "apply")))

    def test_short_log_has_no_cut_note(self):
        d = logs_dir({"verify": ["===== 2026-12-14 03:30:00 arrtool verify", "VERIFY PASSED"]})
        h = S.render_logs(d, "verify")
        self.assertNotIn("earlier line", h)
        self.assertIn("the last 2 lines", h)

    def test_big_demo_verify_whole(self):
        st, page = get(DEMO.port, "/system/logs?job=verify")
        self.assertIn("its newest run, whole", text(page))
        self.assertIn("earlier lines not shown", text(page))
        pre = page.split("<pre class=full>", 1)[1]
        self.assertTrue(pre.startswith("<span class=lrun id='run-"))
        self.assertIn("===== radarr (test title: demo)", pre)


class LastResult(unittest.TestCase):
    """3.23"""

    def test_failed_reads_as_tasks(self):
        j = {"rc": 1, "fails": 1, "last": "2026-12-14T09:00:00",
             "summary": "STOP: safe mode: not run while the config is refused (bad key)"}
        h = S.log_last_result("audit", j)
        self.assertIn("Last result:", h)
        self.assertIn("Not run: the settings file has an error", h)
        self.assertIn("<a href='/'>Status</a>", h)
        self.assertNotIn("safe mode", text(h.split("The exact error")[0]))

    def test_no_link_to_the_page_it_is_on(self):
        j = {"rc": 124, "fails": 1, "last": "2026-12-14T09:00:00",
             "summary": "TIMED OUT: audit ran past its 180-minute limit and was stopped."}
        h = S.log_last_result("audit", j)
        self.assertIn("Its log", h)
        self.assertNotIn("href='/system/logs?job=audit", h)
        self.assertIn("href='/system/logs?job=audit'", S.job_failed_html("audit", j))     # Tasks keeps the link

    def test_long_summary_not_cut(self):
        long_ = "; ".join(f"lib{i}: {i} differences from desired state" for i in range(12))
        h = S.log_last_result("drift", {"rc": 0, "summary": long_})
        self.assertIn("lib11: 11 formats or scores differ", h)        # the fold holds every part, in words


class RunDots(unittest.TestCase):
    """3.24"""
    J = {"runs": [{"at": "2026-12-12T04:00:00", "rc": 0, "kind": "ok"},
                  {"at": "2026-12-13T04:00:00", "rc": 0, "kind": "ok"}]}

    def test_dot_without_its_run_is_not_a_link(self):
        h = S.run_dots("audit", self.J, shown={"run-20261213-0400"})
        self.assertEqual(h.count("<a class='rdot"), 1)
        self.assertIn("rdot gone", h)
        self.assertIn("not in the lines the log page shows", h)
        self.assertNotIn("no longer in the log", h)
        self.assertNotIn("#run-20261212-0400", h)
        self.assertEqual(S.run_dots("audit", self.J).count("<a class='rdot"), 2)     # unknown: every dot links

    def test_header_in_the_next_minute_still_links(self):
        j = {"runs": [{"at": "2026-12-13T04:00:59", "rc": 0, "kind": "ok"}]}
        h = S.run_dots("audit", j, shown={"run-20261213-0401"})
        self.assertIn("href='/system/logs?job=audit#run-20261213-0401'", h)
        self.assertNotIn("rdot gone", h)

    def test_activity_links_only_a_run_its_log_shows(self):
        """1.1.9 (S5-4)"""
        e = {"kind": "job", "what": "Audit ran", "log": "audit", "run_at": "2026-12-12T04:00:00"}
        h = S.history_what(dict(e, log_shown={"run-20261213-0400"}), {})
        self.assertIn("href='/system/logs?job=audit'", h)
        self.assertNotIn("#run-", h)
        self.assertIn("state/logs/audit.log", h)
        h = S.history_what(dict(e, log_shown={"run-20261212-0401"}), {})
        self.assertIn("job=audit#run-20261212-0401'>log</a>", h)
        self.assertNotIn("further back", h)

    def test_no_dead_run_link_on_the_activity_log(self):
        links = r"/system/logs\?job=([a-z-]+)#(run-[0-9-]+)"
        found = re.findall(links, get(DEMO.port, "/activity?kind=overnight")[1])
        self.assertTrue(found)
        for job, a in found:
            self.assertIn(f"id='{a}'", get(DEMO.port, f"/system/logs?job={job}")[1])
        # its log was cleared since: the row says so, and links to no run
        path = os.path.join(DEMO.svc.state_dir, "logs", f"{found[0][0]}.log")
        with open(path) as fh:
            was = fh.read()
        try:
            open(path, "w").close()
            page = get(DEMO.port, "/activity?kind=overnight")[1]
        finally:
            with open(path, "w") as fh:
                fh.write(was)
        self.assertNotIn(found[0][0], {j for j, _a in re.findall(links, page)})
        self.assertIn("further back", page)

    def test_shown_anchors(self):
        d = logs_dir({"audit": ["===== 2026-12-13 04:00:00 arrtool audit", "AUDIT: 0 failures"]})
        self.assertEqual(S.log_shown_anchors(d, ["audit", "verify"]),
                         {"audit": {"run-20261213-0400"}, "verify": set()})

    def test_big_demo_tasks(self):
        st, page = get(DEMO.port, "/system/tasks")
        row = re.search(r"<tr[^>]*id='job-audit'.*?</tr>", page, re.S).group(0)
        self.assertIn("rdot gone", row)
        for a in re.findall(r"href='/system/logs\?job=audit#(run-[\d-]+)'", row):
            self.assertIn(f"id='{a}'", get(DEMO.port, "/system/logs?job=audit")[1])


class Legend(unittest.TestCase):
    """7.26, 7.F27"""

    def test_markers_by_log(self):
        self.assertIn("[FAIL]", S.log_legend("verify"))
        self.assertNotIn("CREATE CF", S.log_legend("verify"))
        self.assertIn("CREATE CF", S.log_legend("plan"))
        for w in ("UPDATE CF", "DELETE CF"):
            self.assertIn(w, S.log_legend("apply"))
        a = S.log_legend("audit")
        self.assertNotIn("[FAIL]", a)
        self.assertNotIn("CREATE CF", a)
        self.assertIn("<b>=====</b>", a)
        self.assertIn("<b>##</b>", a)

    def test_log_names(self):
        self.assertEqual(S.log_label("apply"), "Apply")
        self.assertEqual(S.log_label("plan"), "Plan")
        self.assertEqual(S.log_label("audit"), S.job_label("audit")[0])
        st, page = get(DEMO.port, "/system/logs")
        for nm in ("Service (the scheduler and the page)", ">Plan<", ">Apply<"):
            self.assertIn(nm, page)

    def test_apply_log_says_custom_format(self):
        src = _testenv.arrtool_source()
        for w in ("created CF", "updated CF", "deleted CF"):
            self.assertNotIn(w, src)
        self.assertIn("created custom format", src)


class Filter(unittest.TestCase):
    """2.F6"""

    def test_current_filter_marked_and_said(self):
        # a log long enough for the filter (a short one shows none until a filter is asked for)
        d = logs_dir({"audit": ["===== 2026-12-14 04:00:00 arrtool audit", "boom: error"] +
                     [f"line {i}" for i in range(S.LOG_FIND_MIN)]})
        h = S.render_logs(d, "audit", level="error")
        self.assertRegex(h, r"<a href='[^']*level=error'[^>]* aria-current=page>Errors only</a>")
        self.assertIn("Showing errors only.", h)
        h = S.render_logs(d, "audit")
        self.assertRegex(h, r"aria-current=page>Every line</a>")
        self.assertIn("Showing every line.", h)
        self.assertIn("div.qf a[aria-current=page]", S.CSS)


class TimedOut(unittest.TestCase):
    """3.F25"""

    def test_words_and_fold(self):
        # 1.0.5 (D105): a Schedule job's limit is a field on its row: the line links there, no JSON to paste
        j = {"rc": 124, "fails": 1, "summary": "TIMED OUT: audit ran past its 30-minute limit and was stopped."}
        h = S.job_failed_html("audit", j)
        self.assertIn("Settings → Schedule", h)
        self.assertNotIn("no Settings page has a field", h)
        self.assertIn("<a href='/system/logs?job=audit'>Its log</a>", h)
        self.assertIn("href='/settings?tab=schedule&amp;open=audit#limit-audit'", h)
        self.assertNotIn("timeout_min", h)
        self.assertEqual(S.job_timeout_fold("audit", {"rc": 0, "summary": "AUDIT: 0 failures"}), "")

    def test_fold_example_raises_the_limit(self):
        for j, limit in (({"rc": 124, "summary": "TIMED OUT: audit ran past its 180-minute limit and was stopped."},
                          180),
                         ({"rc": 124}, S.JOB_TIMEOUT_DEFAULT),
                         ({"rc": 124, "summary": "Library audit took longer than 240 minutes and was stopped."}, 240)):
            h = S.job_timeout_fold("audit", j)
            n = int(re.search(r"for example (\d+)", h).group(1))
            self.assertGreater(n, limit)
            self.assertIn(f"The time limit for this job is {limit} minutes now", h)
        # a run with no Schedule row (Apply) keeps the config file fold
        h = S.job_timeout_fold("apply", {"rc": 124})
        self.assertIn("It is 120 minutes now", h)
        self.assertGreater(int(re.search(r"timeout_min&quot;: (\d+)", h).group(1)), 120)

    def test_log_page_what_to_do(self):
        lines = ["===== 2026-12-14 09:00:00 arrtool trash-watch", "09:00:01 reading formats",
                 "TIMED OUT: trash-watch ran past its 30-minute limit and was stopped"]
        h = S.log_what_to_do("trash-watch", lines)
        self.assertIn("its time limit", h)
        self.assertIn("<a href='/settings?tab=schedule&amp;open=trash-watch#limit-trash-watch'>Settings → Schedule</a>", h)
        self.assertNotIn("config file", h)
        self.assertIn("in the config file (service.jobs.apply.timeout_min)", S.log_what_to_do("apply", [
            "TIMED OUT: apply ran past its 30-minute limit and was stopped"]))      # no Schedule row
        self.assertNotIn("Read the last red lines", h)
        self.assertIn("<code>TIMED OUT: trash-watch ran past its 30-minute limit and was stopped</code>", h)
        self.assertIn("Open it on Tasks", h)


class NextStepsNewestRun(unittest.TestCase):
    """1.F17: What to do reads the newest run only"""

    def test_passed_after_failed_has_no_what_to_do(self):
        lines = (["===== 2026-12-13 03:30:00 arrtool verify"]
                 + stamped(["  [FAIL] radarr: test release 1", "not reachable: sonarr", "VERIFY FAILED"])
                 + ["===== 2026-12-14 03:30:00 arrtool verify"]
                 + stamped(["  [ok  ] radarr: test release 1", "652 parser checks, 0 failures", "VERIFY PASSED"]))
        self.assertEqual(S.log_what_to_do("verify", lines), "")
        # the failed run alone still says what to do
        self.assertIn("What to do", S.log_what_to_do("verify", lines[:4]))


class JobWordsLinked(unittest.TestCase):
    """3.17+ext"""

    def test_places_linked(self):
        h = S.job_failed_html("audit", {"rc": 1, "fails": 1,
                                        "summary": "STOP: safe mode: not run while the config is refused (x)"})
        self.assertIn("Fix it on <a href='/'>Status</a>", h)
        h = S.job_failed_html("audit", {"rc": 2, "fails": 1, "summary": ""})
        self.assertIn("<a href='/system/logs?job=audit'>its log</a>", h)
        h = S.job_failed_html("audit", {"rc": 3, "fails": 1, "summary": "CRASHED: Traceback KeyError: 'x'"})
        self.assertIn("<a href='/system/logs?job=audit'>Its log</a>", h)
        self.assertIn("support bundle</a>", h)
        h = str(S.job_words_html("raise it on Settings → Rules; Look at Queue first", "queue-clean"))
        self.assertIn("<a href='/settings?tab=rules'>Settings → Rules</a>", h)
        self.assertIn("<a href='/queue'>Look at Queue</a>", h)

    def test_escaped(self):
        h = str(S.job_words_html("<b>x</b> its log", "audit"))
        self.assertIn("&lt;b&gt;", h)


class RunNowWait(unittest.TestCase):
    """7.F28"""

    def test_wait_words(self):
        h = S.run_now_cell("audit", {"run_now": True, "run_now_wait": 70})
        self.assertIn("<button disabled", h)
        self.assertIn("Run now</button><span class='mut rnwait'>Ready in 2 min.</span>", h)
        self.assertIn("Once every 2 minutes per job.", text(h))
        self.assertIn("rnwait", h)
        self.assertIn(".rnwait{display:block", S.CSS)
        self.assertNotIn("Run now in", h)


class ProblemsWhatToDo(unittest.TestCase):
    """3.F16, on the broken demo's Problems"""

    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo(unraid=False, big=False, broken=True)

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def item(self, key):
        return next(i for i in self.demo.svc.fix_items() if i["area"] == "problem" and i["id"].split(":", 2)[2] == key)

    def test_link_on_the_row_said(self):
        # round 26, D6: the words name only what the row shows, never "the button on the row". Review 7 (11): the
        # demo's trash-watch stopped at its time limit, so its fix is the limit (on Settings → Schedule), not its log
        i = self.item("job failed: trash-watch")
        self.assertNotIn("the button on the row", i["fix"])
        self.assertIn("Raise its time limit in the job's Change fold on Settings → Schedule", i["fix"])
        for x in self.demo.svc.fix_items():
            if x["area"] == "problem":
                self.assertNotIn("the button on the row", x["fix"], x["id"])

    def test_apply_failed_has_run_plan_button(self):
        i = self.item("apply from the page failed")
        self.assertEqual(i["stage"]["action"], "/changes/plan")
        h = S.fix_actions(i)
        self.assertIn("action='/changes/plan'", h)
        self.assertIn(">Run plan again</button>", h)
        st, page = get(self.demo.port, "/fix?area=problem")
        self.assertIn("action='/changes/plan'", page)

    def test_full_disk_links_storage(self):
        # review 7 (3): the disk is /config's, which Storage doesn't show: the row goes to About (it names the State
        # folder), the same place as Status (alert_place), and says which disk it means
        i = self.item("state not writable")
        self.assertEqual(i["link"], "/system/about")
        self.assertEqual(i["go"], "About")
        self.assertIn("This is the disk your /config folder is on, not your media disk.", i["fix"])


if __name__ == "__main__":
    unittest.main()
