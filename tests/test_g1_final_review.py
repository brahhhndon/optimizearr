"""1.0.8 package G1: the findings of the final visual review of the release candidate.

- B1: a long table's sticky header never applies inside a card that keeps its own scroll (an actions column).
- B2: a confirm page never prints a Python list: a list of reasons reads as one sentence.
- S1: Tasks' badge follows what a job does now (a writer whose switch is off reads "Reads only (…)", gray).
- S2-S4: numbers two pages show agree (x265 share and Cutoff unmet on Status, Trends and Wanted; the broken-file rows
  add up; Profiles and Changes say which read is newer).
- S5-S14 and the small ones: the Suggestions count, the rank picker, Unblock…, Check again in the heading row, one
  kind of group guidance, the format choices' order, one writer-switch style, Status' Broken now buttons, the To fix
  badge and its Review button, the off jobs' fold, one-file wording, the too-soon banner."""
import datetime
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


class StickyHeader(unittest.TestCase):
    def test_not_inside_a_card_with_an_actions_column(self):
        c = S.CSS
        self.assertIn("section:has(tbody>tr:nth-child(16)):not(:has(th.act)){overflow:visible}", c)
        for lead in ("main table:has(>tbody>tr:nth-child(16)):not(section:has(th.act) table)",
                     "main:has(div.sidx) table:has(>tbody>tr:nth-child(16)):not(section:has(th.act) table)"):
            self.assertIn(lead, c)
        # no sticky rule left that would reach a table in a scrolling card
        self.assertNotIn("main table:has(>tbody>tr:nth-child(16))>tbody", c)


class NoPythonListOnAConfirm(unittest.TestCase):
    def test_e_joins_a_list(self):
        self.assertEqual(S._e(["a <b>", "c"]), "a &lt;b&gt;; c")
        self.assertEqual(S._e(("x",)), "x")

    def test_remux_label_reasons_are_a_sentence(self):
        h = S.render_remuxlabel_confirm({"rows": [{"title": "T (2000)", "name": "T.mkv", "library": "radarr",
                                                   "quality": "Remux-1080p", "to": "Bluray-1080p",
                                                   "why": ["the video was encoded with x265 (a Remux is never "
                                                           "re-encoded)", "TAoE is an x265 encoder (x265 Tier 5)"]}],
                                         "ids": ["mislabeled-remux:radarr:1"]})
        self.assertIn("Why: The video was encoded with x265 (a Remux is never re-encoded). TAoE is an x265 encoder "
                      "(x265 Tier 5).", h)
        self.assertNotIn("[&#x27;", h)
        self.assertNotIn("['", h)
        # one file: "this file … and rename it"
        self.assertIn("set the quality label of this file and rename it", h)

    def test_every_confirm_renderer_with_list_values(self):
        lst = ["first reason", "second reason"]
        row = {k: lst for k in ("why", "reason", "problem", "detail", "change")}
        row.update(title="T", name="n.mkv", file="n.mkv", library="radarr", quality="q", to="q2", id=1)
        p = {"rows": [row], "refused": [dict(row)], "ids": ["x:1"], "summary": [lst], "journal": "labels-1.jsonl",
             "label": "L", "library": "radarr", "stored": "A", "found": "B", "row": "group:radarr:1"}
        done = 0
        for fn in (S.render_remuxlabel_confirm, S.render_reslabel_confirm, S.render_relabel_confirm,
                   S.render_undo_confirm, S.render_queue_bulk_confirm, S.render_replabel_confirm,
                   S.render_realow_confirm):
            with self.subTest(fn.__name__):
                try:
                    h = fn(p)
                except (KeyError, TypeError, AttributeError, ValueError):
                    continue                          # a shape this renderer never gets
                done += 1
                self.assertNotIn("[&#x27;", h)
        self.assertGreaterEqual(done, 4)

    def test_why_sentence(self):
        self.assertEqual(S.why_sentence(["a", "b."]), "Why: A. B.")
        self.assertEqual(S.why_sentence("one."), "Why: One.")
        self.assertEqual(S.why_sentence([]), "")


class TasksBadge(unittest.TestCase):
    def test_write_state(self):
        off = {"service": {"jobs": {"queue-clean": {"enabled": True}}}}
        on = {"service": {"jobs": {"queue-clean": {"enabled": True, "apply": True}}}}
        self.assertEqual(S.job_write_state("audit", on), (None, ""))
        self.assertEqual(S.job_write_state("queue-clean", off), (False, "its switch for changes is off"))
        self.assertEqual(S.job_write_state("queue-clean", on), (True, ""))
        self.assertEqual(S.job_write_state("queue-clean", dict(on, report_only={"enabled": True})),
                         (False, "all changes are paused"))
        self.assertEqual(S.job_write_state("keep-fixed", {})[0], False)
        self.assertEqual(S.job_write_state("sweep", {}), (True, ""))
        self.assertEqual(S.job_write_state("mover-pause", {}), (False, "not set up yet"))

    def test_badge(self):
        self.assertIn("p-warn jbadge'>Changes things<", S.job_badge_html("sweep", {"writes": True}))
        b = S.job_badge_html("queue-clean", {"writes": False, "writes_off": "its switch for changes is off"})
        # review 4 (B8): the pill is short; why is its hover text (and More's first line, and on a phone the pill)
        # review 5 (A2): a writer in report mode never wears "Only reads"
        self.assertIn("p-off jbadge' title='Reports only for now: its switch for changes is off.' "
                      "data-why='its switch for changes is off'>Reports only for now<", b)
        self.assertIn("p-mut jbadge'>Only reads<", S.job_badge_html("audit", {}))

    def test_tasks_page(self):
        _, h = get(DEMO.port, "/system/tasks")
        row = h[h.index("id='job-queue-clean'"):]
        row = row[:row.index("</tr>")]
        self.assertIn(">Reports only for now</span>", row)
        self.assertNotIn(">Only reads</span>", row)
        self.assertIn("<div class=mut>Reports only for now: its switch for changes is off.</div>", row)
        self.assertNotIn(">Changes things<", row)
        # a job's own "Changes things:" lead-in is gone where the badge says it
        self.assertNotRegex(h, r"jdesc'>Changes things:")

    def test_off_jobs_fold_has_its_label(self):
        _, h = get(DEMO.port, "/system/tasks")
        # the on jobs' table, then the off ones in their fold with its label (never a bare second table)
        # 1.1.2 (batch G): Tasks opens on Needs a look; the jobs that worked fold to one labeled line before the off
        # jobs' fold. Every table after the first sits in its own labeled fold.
        tables = [m.start() for m in re.finditer(r"<table class='cards tasks'", h)]
        self.assertEqual(len(tables), 3)
        self.assertRegex(sentence(h[tables[0]:tables[1]]), r"<details[^>]*><summary>\d+ more jobs? on, nothing to look at")
        self.assertRegex(sentence(h[tables[1]:tables[2]]), r"<details[^>]*><summary>\d+ jobs? off")


class NumbersAgree(unittest.TestCase):
    def test_x265_share_on_status_and_trends(self):
        _, st = get(DEMO.port, "/")
        _, tr = get(DEMO.port, "/trends")
        s_ = re.search(r"x265 share (\d+(?:\.\d)?)% of your files", text(st))
        t_ = re.search(r"(\d+(?:\.\d)?)% x265 share", text(tr))
        self.assertTrue(s_ and t_)
        self.assertEqual(round(float(s_.group(1))), round(float(t_.group(1))))
        self.assertEqual(DEMO.svc.summary()["x265_pct"],
                         S.libs_x265_share({n: v for n, v in S.trends(DEMO.svc.state_dir)[0].items()
                                            if n not in S.read_only_libs(DEMO.svc.cfg)[0]}))

    def test_cutoff_unmet_on_trends_and_wanted(self):
        _, tr = get(DEMO.port, "/trends")
        _, wa = get(DEMO.port, "/wanted")
        t_ = re.search(r"Below your quality ([\d,]+) (?:below the quality cutoff|titles to upgrade|[+\u2212-]\d+ since last week)", text(tr))
        w_ = re.search(r"and ([\d,]+) below cutoff", text(wa))
        self.assertTrue(t_ and w_)
        self.assertEqual(t_.group(1), w_.group(1))

    def test_broken_rows_add_up(self):
        tally = DEMO.svc.fix_area_tally(("import",))["import"]
        _, h = get(DEMO.port, "/mismatches")
        sec = h[h.index("<section id=broken>"):]
        m = re.search(r"To fix has them as ([\d,]+) rows: ([\d,]+) to look at((?:, [\d,]+ [a-z ]+)*)", sec)
        self.assertTrue(m, sec[:600])
        parts = [int(m.group(2).replace(",", ""))] + [int(x.replace(",", "")) for x in
                                                       re.findall(r", ([\d,]+) ", m.group(3))]
        self.assertEqual(sum(parts), int(m.group(1).replace(",", "")))
        self.assertEqual(int(m.group(1).replace(",", "")), tally["rows"])

    def test_tasks_names_each_area(self):
        h = S.job_findings_link("import-check", "findings", {"import": 93, "language": 14})
        self.assertIn("107 rows on To fix →</a> <span class=mut>(93 broken files, 14 audio language)</span>", h)
        self.assertNotIn("(", S.job_findings_link("audit", "findings", {"misscored": 4}))

    def test_profiles_and_changes_say_which_read_is_newer(self):
        now = datetime.datetime(2026, 12, 16, 12, 0)           # fixed: the note compares two readings only
        old, new = (now - datetime.timedelta(hours=2)).isoformat(), (now - datetime.timedelta(hours=1)).isoformat()
        self.assertEqual(S.profiles_plan_note(0, 0, old, {"at": new, "nothing": True}), "")
        self.assertEqual(S.profiles_plan_note(5, 2, old, {"at": new, "nothing": False}), "")
        a = S.profiles_plan_note(5, 2, new, {"at": old, "nothing": True})
        self.assertIn("run the plan again", a)
        b = S.profiles_plan_note(5, 2, old, {"at": new, "nothing": True})
        self.assertIn("Check again on <a href='/profiles'>Profiles</a>", b)
        # the demo: Profiles lists differences, the plan found nothing; both pages say the same note
        _, pr = get(DEMO.port, "/profiles")
        _, ch = get(DEMO.port, "/changes")
        self.assertIn("id=profiles-vs-plan", ch)
        n = len(S.profile_diffs(DEMO.svc.profiles_page()["libraries"]))
        self.assertIn("Profiles match your config (checked by the plan", text(ch))     # R2-D (S10-13): one sentence
        # 1.1.2 (F1-01): Profiles read before the last Apply says it in one line, with what the later plan found
        if "id=profiles-before-apply" in pr:
            self.assertIn("found them matching", text(pr))
            self.assertIn(f"What differed when they were read ({n})", text(pr))
        else:
            self.assertIn("id=profiles-vs-plan", pr)
            self.assertIn(f"{n} settings in", text(pr))


class SmallerFindings(unittest.TestCase):
    def test_suggestions_count_matches_the_tab(self):
        _, h = get(DEMO.port, "/fix?tab=suggestions")
        tab = int(re.search(r"href='/fix\?tab=suggestions'[^>]*>Suggestions<span class=sr> </span><span class=c>(\d+)",
                            h).group(1))
        m = re.search(r"<b>(\d+) suggestions?</b>( \(and (\d+) from before the update\))?", h)
        self.assertEqual(int(m.group(1)), tab)

    def test_rank_picker_keeps_its_width(self):
        self.assertIn("td.act.fx .acts>form.stagepick>select{flex:none;min-width:min(240px,100%)}", S.CSS)
        self.assertIn("td.act.fx .acts:has(>form.stagepick>span.stagehint){flex-wrap:wrap}", S.CSS)

    def test_unblock_button_or_honest_words(self):
        _, h = get(DEMO.port, "/queue")
        sec = h[h.index("id='q-blocklisted'") if "id='q-blocklisted'" in h else h.index("id=q-blocklisted"):]
        sec = sec[:sec.index("</section>")]
        self.assertIn("Unblock… shows the entry and asks", sec)
        self.assertIn(">Unblock…</button>", sec)

    def test_check_again_in_the_heading_row(self):
        summ, body = S.fix_check_in_summary(
            "storage", "<span class=mut>checked 1 h ago</span> ",
            "<form class=inline method=post action='/jobs/run'><input type=hidden name='job' value='storage-audit'>"
            "<input type=hidden name='back' value='/fix?tab=storage'><button class='small q' aria-label='Check "
            "again: Storage check'>Check again</button></form>")
        self.assertIn("<button form=fxchk-storage class='small q'", summ)
        self.assertNotIn("<form", summ)                      # a summary holds phrasing content only
        self.assertIn("<form id=fxchk-storage class=fxchkf method=post action='/jobs/run'>", body)
        _, h = get(DEMO.port, "/fix?tab=storage")
        self.assertNotIn("fxsolo", h)

    def test_one_band_kind_per_section(self):
        _, h = get(DEMO.port, "/fix?tab=storage")
        self.assertNotRegex(h, r"Select these 1<")
        self.assertNotRegex(h, r"Select all 1 in this group")      # code review 2 (10): the old shape stays guarded
        sec = h[h.index("id='storage'"):]
        sec = sec[:sec.index("</section>")]
        self.assertNotIn("class=fxone", sec)               # a row alone gets the band too, not its own box

    def test_writer_switch_buttons_one_style(self):
        self.assertEqual(S.WRITER_ON_BTN, "small amber")
        q = S.render_quarantine_switch({"quarantine": {"enabled": False}}, True)
        self.assertIn(f"<button class='{S.WRITER_ON_BTN}'>Turn quarantine on…", q)
        r = S.render_report_only_switch({"report_only": True}, True)
        self.assertIn(f"<button class='{S.WRITER_ON_BTN}'>Turn writers back on…", r)
        self.assertNotIn("red confirm page", S.CSS)

    def test_badge_and_review_button(self):
        h = S.fix_split_html((11, 11))
        self.assertIn("title='11 more problems'>+11 more<", h)       # "more" in words (owner, 2026-12-19)
        st = {"jobs": {}, "to_fix": {}}
        self.assertNotIn("Review 0", S.needs_you_html(st))

    def test_status_broken_row_buttons(self):
        self.assertIn("li>span.tda a.btn:not(.pri)", S.CSS)
        self.assertIn("li>span.tda :is(button,a.btn).q:not([disabled])", S.CSS)

    def test_one_file_words(self):
        self.assertEqual(S.one_file_fix(S.MISMATCH_CAUSE_FIX["scores_as_x264"]),
                         "Rename this file so its name carries x265: Rename… on the row, or the Naming fix.")
        self.assertIn("give this file the low score, so the upgrade search replaces it",
                      S.one_file_words(S.arrtool.REPLABEL_UNDERSTOOD, 1))
        self.assertIn("these files", S.one_file_words(S.arrtool.REPLABEL_UNDERSTOOD, 2))

    def test_too_soon_is_amber(self):
        h = S.flash_html(err=S.too_soon_words("Search now", datetime.datetime(2026, 1, 1, 0, 34)))
        self.assertIn("<section class=warn id=msg", h)
        self.assertIn("<section class=bad id=msg", S.flash_html(err="radarr refused its key"))

    def test_indexer_failing_share_rounds_from_the_counts(self):
        F = S.arrtool.indexer_health_findings({"days": 30, "rows": [
            {"name": "Orbit NZB", "id": 4, "enable": True, "flags": ["FAILING"], "queries": 7230,
             "rss_queries": 2410, "failed_queries": 2650, "fail_share": 0.275}]})
        msg = next(f for f in F if f.get("check") == "indexer-failing")
        self.assertIn("Orbit NZB: 27% of 9,640", str(msg))


if __name__ == "__main__":
    unittest.main()
