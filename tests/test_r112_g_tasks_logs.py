"""1.1.2 batch G, item 4: Tasks opens on what needs a look (the rest folded, All a chip); Logs' list shows each log's
last result, failed ones first; a log has a Newest line link to its end. Offline, made-up jobs.
Run: python3 -m unittest tests.test_r112_g_tasks_logs"""
import datetime, os, re, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

NOW = datetime.datetime(2026, 12, 21, 12, 0, 0)
JOBS = {
    "verify": {"enabled": True, "last": "2026-12-21T05:00:00", "rc": 0, "summary": "VERIFY PASSED", "duration": 9},
    "fleet": {"enabled": True, "last": "2026-12-21T05:00:00", "rc": 1, "summary": "error: boom", "duration": 3},
    "audit": {"enabled": True, "last": "2026-12-21T05:00:00", "rc": 0, "summary": "ok", "duration": 12},
    "backup": {"enabled": False},
}


def tasks(**q):
    return S.render_jobs(JOBS, NOW, log_links=True, view=S.tasks_view(q))


class TasksDefault(unittest.TestCase):
    def test_needs_a_look_first_rest_folded(self):
        h = tasks()
        fold = h.index("id=tasks-rest")
        self.assertLess(h.index("id='job-fleet'"), fold)                 # failed: listed
        self.assertGreater(h.index("id='job-audit'"), fold)               # worked: in the fold
        self.assertIn("more jobs on, nothing to look at here</summary>", h)
        self.assertNotRegex(h, r"<details class=trest id=tasks-rest open>")
        self.assertIn("aria-current", h[:fold])                           # the Needs a look chip is marked
        self.assertIn(">Needs a look 1<", re.sub(r"<[^>]*class=sr[^>]*>[^<]*</span>", "", h))

    def test_all_is_every_job_flat(self):
        h = tasks(show="all")
        self.assertNotIn("id=tasks-rest", h)
        self.assertEqual(S.tasks_view({"show": "all"})[2], "all")

    def test_nothing_to_look_at_says_so(self):
        jobs = {k: v for k, v in JOBS.items() if k != "fleet"}
        h = S.render_jobs(jobs, NOW, log_links=True, view=S.tasks_view({}))
        self.assertIn("Nothing needs a look", h)
        self.assertIn("<details class=trest id=tasks-rest open>", h)

    def test_no_job_lost(self):
        h = tasks()
        for n in JOBS:
            self.assertEqual(h.count(f"id='job-{n}'"), 1, n)


class DueNow(unittest.TestCase):
    def test_a_due_job_says_due_now_not_just_now(self):
        h = S.next_due_cell("2026-12-21T11:59:50", NOW, "ok")
        self.assertIn("due now", h)
        self.assertNotIn("just now", h)
        self.assertNotIn("due now", S.next_due_cell("2026-12-21T13:00:00", NOW, "ok"))
        self.assertNotIn("due now", S.next_due_cell("2026-12-21T11:59:50", NOW, "running"))


class LogsList(unittest.TestCase):
    def test_result_column_and_failed_first(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "logs"))
            for n in ("audit", "fleet"):
                with open(os.path.join(d, "logs", f"{n}.log"), "w") as fh:
                    fh.write("line\n")
            h = S.render_logs(d, now=NOW, jobs=JOBS)
            self.assertIn("<th>last result</th>", h)
            self.assertLess(h.index("?job=fleet'"), h.index("?job=audit'"))

    def test_newest_line_link(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "logs"))
            with open(os.path.join(d, "logs", "audit.log"), "w") as fh:
                fh.write("".join(f"line {i}\n" for i in range(40)))
            h = S.render_logs(d, job="audit", now=NOW, jobs=JOBS)
            self.assertIn("href='#log-end'>Newest line ↓</a>", h)
            self.assertIn("<span id=log-end></span>", h)


class FoldOpener(unittest.TestCase):
    def test_script_opens_a_rows_fold_and_sends_nothing(self):
        with open(os.path.join(os.path.dirname(HERE), "ui", "js", "lib", "live-tasks.mjs"), encoding="utf-8") as fh:
            src = fh.read()
        body = src[src.index("export function openRowFold"):src.index('if (typeof document !== "undefined")')]
        self.assertIn("fold.open = true", body)
        self.assertNotRegex(body, r"fetch|innerHTML|insertAdjacentHTML|submit")


if __name__ == "__main__":
    unittest.main()
