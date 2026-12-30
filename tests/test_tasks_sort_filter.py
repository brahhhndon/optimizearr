"""1.0.8 (A1) Tasks: server-side sort by heading, Schedule-style groups, filter chips with counts, a quiet job line
with a Reads only / Changes things badge, a Schedule link per job, the Took column's alignment. Query values are
checked against fixed lists: anything else is the default view."""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402

NOW = datetime.datetime(2026, 12, 15, 12, 0)
JOBS = {
    "verify": {"enabled": True, "last": "2026-12-15T07:00:00", "rc": 0, "summary": "VERIFY PASSED", "duration": 90,
               "next": "2026-12-16T05:00:00"},
    "audit": {"enabled": True, "last": "2026-12-15T09:00:00", "rc": 0, "summary": "AUDIT: 4 mis-scored",
              "duration": 12, "next": "2026-12-15T20:00:00"},
    "fleet": {"enabled": True, "last": "2026-12-14T09:00:00", "rc": 2, "summary": "boom", "duration": 300,
              "next": "2026-12-15T18:00:00"},
    "queue-clean": {"enabled": True, "last": "2026-12-15T08:00:00", "rc": 0, "summary": "ok", "duration": 3},
    "backup": {"enabled": False},
    "sweep": {"enabled": False},
}


def view(**q):
    return S.tasks_view(q)


def html(**q):
    # 1.1.2 (F1-08): with no show= Tasks opens on Needs a look; these check every job's order: show=all
    q.setdefault("show", "all")
    return S.render_jobs(JOBS, NOW, log_links=True, view=view(**q))


def order(h, names):
    pos = {n: h.find(f"id='job-{n}'") for n in names}
    return [n for n, _ in sorted(pos.items(), key=lambda t: t[1]) if _ >= 0]


class Query(unittest.TestCase):
    def test_valid_and_invalid_values(self):
        self.assertEqual(view(sort="took", dir="desc", show="writers"), ("took", "desc", "writers"))
        self.assertEqual(view(sort="job"), ("job", "asc", ""))
        self.assertEqual(view(dir="desc"), ("", "", ""))                       # a direction alone means nothing
        for bad in ("TOOK", "took\n", "took ", "../x", "took;", "", "<script>", "last\x00", None, 5, ["took"]):
            self.assertEqual(view(sort=bad, dir="desc", show=bad), ("", "", ""), bad)
        self.assertEqual(view(sort="took", dir="sideways"), ("took", "asc", ""))
        self.assertEqual(S.tasks_view(None), ("", "", ""))

    def test_regexes_end_in_Z(self):
        for rx in (S.TASKS_SORT_RX, S.TASKS_SHOW_RX, S.TASKS_DIR_RX):
            self.assertTrue(rx.pattern.endswith(r"\Z"))
        self.assertIsNone(S.TASKS_SORT_RX.match("job\n"))


class Sorting(unittest.TestCase):
    def test_default_order_is_failing_first(self):
        h = html()
        self.assertLess(h.find("id='job-fleet'"), h.find("id='job-verify'"))      # failing first, inside its group
        self.assertNotIn("aria-sort", h)

    def test_took_sorts_by_seconds_not_text(self):
        # core checks group: audit 12 s, verify 90 s, fleet 300 s ("1m 30s" would sort before "12s" as text)
        h = html(sort="took", dir="asc")
        self.assertLess(h.find("id='job-audit'"), h.find("id='job-verify'"))
        self.assertLess(h.find("id='job-verify'"), h.find("id='job-fleet'"))
        h = html(sort="took", dir="desc")
        self.assertLess(h.find("id='job-fleet'"), h.find("id='job-verify'"))
        self.assertLess(h.find("id='job-verify'"), h.find("id='job-audit'"))

    def test_job_and_last_and_next(self):
        self.assertEqual(S.job_label("verify")[0], "Config check")
        h = html(sort="job")                                   # by the name on the page: Config check, Library audit
        self.assertLess(h.find("id='job-verify'"), h.find("id='job-audit'"))
        h = html(sort="job", dir="desc")
        self.assertLess(h.find("id='job-audit'"), h.find("id='job-verify'"))
        h = html(sort="last", dir="desc")
        self.assertLess(h.find("id='job-audit'"), h.find("id='job-verify'"))
        self.assertLess(h.find("id='job-verify'"), h.find("id='job-fleet'"))
        h = html(sort="next", dir="asc")
        self.assertLess(h.find("id='job-fleet'"), h.find("id='job-audit'"))
        self.assertLess(h.find("id='job-audit'"), h.find("id='job-verify'"))

    def test_missing_values_go_last_either_way(self):
        rows = [(4, i, n, j, "ok", "") for i, (n, j) in enumerate(
            {"a": {"duration": 5}, "b": {}, "c": {"duration": 9}}.items())]
        for d in ("asc", "desc"):
            self.assertEqual(S.tasks_sort_rows(rows, "took", d)[-1][2], "b")

    def test_heading_links_arrow_and_aria(self):
        h = html(sort="took", dir="asc", show="findings")
        self.assertIn("<th class=num aria-sort=ascending><a class='srt asc' href='/system/tasks?show=findings&amp;"
                      "sort=took&amp;dir=desc'", h)
        self.assertEqual(h.count("aria-sort"), 1)
        self.assertIn("href='/system/tasks?show=findings&amp;sort=job&amp;dir=asc'", h)
        assert_scripts_ok(self, h)

    def test_off_fold_is_sorted_too(self):
        jobs = {"backup": {"enabled": False}, "backup-check": {"enabled": False}}
        h = S.render_jobs(jobs, NOW, log_links=True, view=view(sort="job", dir="desc"))
        self.assertEqual(S.job_label("backup")[0] > S.job_label("backup-check")[0],
                         h.find("id='job-backup'") < h.find("id='job-backup-check'"))


class Filters(unittest.TestCase):
    def test_chips_and_counts(self):
        h = html()
        self.assertIn("<div class=qf>", h)
        self.assertIn(">All 6</a>", h)
        self.assertIn(">Findings 1</a>", h)               # audit
        self.assertIn(">Failed or needs a setting 1</a>", h)
        self.assertIn(">Writers: they change things 2</a>", h)                # queue-clean, and the off sweep
        self.assertIn(">Off 2</a>", h)
        self.assertIn("href='/system/tasks?show=writers'", h)

    def test_findings_keeps_only_findings(self):
        h = html(show="findings")
        self.assertIn("id='job-audit'", h)
        for n in ("verify", "fleet", "queue-clean", "backup"):
            self.assertNotIn(f"id='job-{n}'", h)
        self.assertIn("aria-current=page>Findings 1", h)

    def test_failed_writers_off(self):
        self.assertEqual(order(html(show="failed"), JOBS), ["fleet"])
        w = order(html(show="writers"), JOBS)
        self.assertIn("queue-clean", w)
        self.assertIn("sweep", w)
        self.assertNotIn("verify", w)
        off = html(show="off")
        self.assertEqual(sorted(order(off, JOBS)), ["backup", "sweep"])
        self.assertIn("<details class=toffs open>", off)
        self.assertNotIn("id='job-verify'", off)

    def test_empty_filter_says_so(self):
        h = S.render_jobs({"verify": {"enabled": True}}, NOW, log_links=True, view=view(show="findings"))
        self.assertIn("No job here matches that filter.", h)

    def test_sort_kept_in_chip_links(self):
        self.assertIn("href='/system/tasks?show=off&amp;sort=took&amp;dir=desc'", html(sort="took", dir="desc", show=""))

    def test_invalid_values_are_the_default_view(self):
        self.assertEqual(html(sort="x", show="y"), html(show=""))
        self.assertEqual(html(sort="took\n", dir="desc", show="writers\n"), html(show=""))


class Groups(unittest.TestCase):
    def test_groups_as_schedule_with_counts(self):
        h = html()
        self.assertIn("<tr class=grp><td colspan=6><b>Core checks</b> <span class=mut>· 3 jobs on · 1 more off below</span>", h)
        self.assertIn("<b>Writers: they change things</b> <span class=mut>· 1 job on · 1 more off below<span class=nw>", h)
        self.assertLess(h.find("<b>Core checks</b>"), h.find("<b>Writers: they change things</b>"))

    def test_no_job_lost_or_doubled(self):
        h = html()
        for n in JOBS:
            self.assertEqual(h.count(f"id='job-{n}'"), 1, n)


class JobCell(unittest.TestCase):
    def test_badges_and_one_line(self):
        h = html()
        self.assertEqual(h.count("Changes things</span>"), 2)             # queue-clean, and sweep (off)
        self.assertIn(">Only reads</span>", h)
        self.assertNotIn("Only reads. ", h)
        self.assertNotIn("<div class=mut>Only reads. ", h)

    def test_first_line_is_short_and_full_text_kept(self):
        short, cut = S.tasks_first_line("Only reads. " + "word " * 40)
        self.assertTrue(short.endswith("…") and len(short) <= 92 and cut)
        self.assertEqual(S.tasks_first_line("Only reads. Counts every title that was seen again. Then more.")[0], "Counts every title that was seen again.")
        h = S.task_name_html("verify", "")
        self.assertIn("<details class=jmore>", h)

    def test_schedule_link_per_job_and_log_and_dots_kept(self):
        jobs = {"audit": dict(JOBS["audit"], run_now=True, runs=[{"at": "2026-12-15T09:00:00", "rc": 0, "kind": "ok"}])}
        h = S.render_jobs(jobs, NOW, log_links=True, view=view())
        self.assertIn("href='/settings?tab=schedule&amp;open=audit#job-audit'", h)
        self.assertIn("<a href='/system/logs?job=audit'", h)
        self.assertIn("rdots", h)
        self.assertIn("Run now", h)

    def test_job_name_is_escaped(self):
        with_name = S.task_name_html("<img src=x>", "")
        self.assertNotIn("<img", with_name)

    def test_status_page_keeps_the_old_table(self):
        h = S.render_jobs(JOBS, NOW)
        self.assertNotIn("tr class=grp", h)
        self.assertNotIn("class=qf", h)
        self.assertIn("<th>job</th>", h)


class Css(unittest.TestCase):
    def test_took_is_right_aligned_with_room_before_next(self):
        self.assertIn("table.tasks th.num,table.tasks td.took{text-align:right;padding-right:20px}", S.CSS)
        self.assertIn("table.tasks th.num a.srt.asc::before", S.CSS)

    def test_phone_card_is_short_and_stable(self):
        self.assertIn("table.cards.tasks .jdesc{display:none}", S.CSS)
        self.assertIn("grid-template-columns:5.5rem 1fr", S.CSS)
        body = S.cardify("<table class=tasks><tr><th>job</th><th>result</th></tr><tr id='job-a'><td>a</td>"
                         "<td>" + "a very long result sentence " * 6 + "</td></tr></table>")
        self.assertNotIn("data-stk", body)


class Phone(unittest.TestCase):
    """1.3.0 (F16-7): on a phone Tasks starts with the jobs that need a look, and its count lines fold"""

    def test_needs_a_look_is_first_only_when_there_is_one(self):
        self.assertIn("<section id=jobs class=tfirst>", S.render_jobs(JOBS, NOW, log_links=True, view=view()))
        self.assertNotIn("class=tfirst", html())                                      # another filter keeps the order
        ok = {"verify": JOBS["verify"]}
        self.assertNotIn("class=tfirst", S.render_jobs(ok, NOW, log_links=True, view=view()))

    def test_the_counts_fold_on_a_phone_only(self):
        self.assertIn("<details class=tcounts><summary>How they went</summary>", html())
        self.assertIn("details.tcounts::details-content{content-visibility:visible", S.CSS)   # a wide screen shows them


class Page(unittest.TestCase):
    def test_render_tasks_takes_the_query(self):
        st = {"jobs": JOBS, "now": NOW, "configured": None}
        h = S.render_tasks(st, None, {"sort": "took", "dir": "desc", "show": "bogus"})
        self.assertIn("aria-sort=descending", h)
        self.assertNotIn("show=bogus", h)
        self.assertIn("<table class='cards tasks'>", h)


if __name__ == "__main__":
    unittest.main()
