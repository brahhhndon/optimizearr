"""1.0.8 package P0: numbers that disagree. Each test puts two pages that show the same quantity side by side and
checks they say the same number (or that the page says plainly what each number counts).

- B1: Mis-scored files' broken-file and audio-language lines name To fix's own counts (Status' too), and say what the
  import check's file count counts.
- B2 / B30: Setup's "Turn on the upgrade search" follows the search's real state (stopped by you is not done); an
  optional step answered No thanks reads skipped, not done; a finished checklist folds; two-digit step numbers fit.
- A7: a list from before the update is left out of every To fix tab number and Status' To decide, with its check's
  Check again; an area two checks fill follows the one that runs; a library filter says "N of M".
- A8: Looping titles: To fix's link, its section heading and Upgrades say one number.
- C16: the two indexer tables are named for what they count, with their counts.
- B18: the Last Apply line: pills for its states, no ".;" run-ons."""
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def row(area, i, lib="radarr", **kw):
    return dict({"id": f"{area}:{i}", "area": area, "what": f"T{i}", "library": lib, "detail": "d", "fix": "f",
                 "ignored": False}, **kw)


class DemoPagesAgree(unittest.TestCase):
    """the big demo's pages, side by side"""

    def test_mismatches_names_to_fix_counts(self):
        counts = DEMO.svc.fix_counts()
        _, h = get(DEMO.port, "/mismatches")
        sec = h[h.index("<section id=broken>"):]
        sec = sec[:sec.index("</section>")]
        for area in ("import", "language"):
            m = re.search(r"area=%s'>[^<]+</a>: <b>([\d,]+)</b> to look at" % area, sec)
            self.assertTrue(m, (area, sec))
            self.assertEqual(int(m.group(1).replace(",", "")), counts.get(area, 0), area)
        # the report's file count is still said, and what it counts
        self.assertIn("The import check's last report lists", sec)
        # Status says the same number for the broken files
        _, st = get(DEMO.port, "/")
        # 1.1.2 (decision 6): Status no longer lists the areas; To fix's chip says the number
        _, fx = get(DEMO.port, "/fix")
        m = re.search(r"at=import#import'>Files that look broken · import check <b class=c>(\d+)</b>", fx)
        self.assertTrue(m)
        self.assertEqual(int(m.group(1)), counts["import"])

    def test_loops_one_number_on_to_fix_status_and_upgrades(self):
        n = DEMO.svc.fix_counts().get("loops", 0)
        tally = DEMO.svc.fix_area_tally(("loops",))["loops"]
        self.assertEqual(tally["todo"], n)
        _, fx = get(DEMO.port, "/fix")
        # the link in the jump list and the section heading
        self.assertRegex(fx, r"at=loops#loops'>[^<]+ <b class=c>%d</b></a>" % n)
        head = re.search(r"<section[^>]* id='loops'><details[^>]*><summary><h2>[^<]+<span class=mut>\(([^)]*)\)", fx)
        self.assertTrue(head)
        self.assertTrue(head.group(1) == str(n) or head.group(1).startswith(f"{n} to do"), head.group(1))
        _, up = get(DEMO.port, "/upgrades")
        sec = up[up.index("id=needs>"):]  # a plain section now: the page folds it like the others
        # 1.1.2 (F4-05): To fix's number leads, then where the rest went, then the report's count
        self.assertIn(f"<p class=ulead><b>{n:,}</b> to do", sec)
        listed = int(re.search(r"([\d,]+) in the report</p>", sec).group(1).replace(",", ""))
        # the report's count is every row To fix has for these titles, in any state
        self.assertEqual(listed, tally["rows"])

    def test_status_problems_equal_the_badge_and_the_tab(self):
        split = DEMO.svc.problem_split_now()
        _, fx = get(DEMO.port, "/fix?tab=problems&lib=")
        m = re.search(r"tab=problems'[^>]*>Problems<span class=sr> </span><span class=c>(\d+)</span>", fx)
        self.assertTrue(m)
        self.assertEqual(int(m.group(1)), DEMO.svc.fix_problem_count())
        self.assertEqual(sum(split), DEMO.svc.fix_problem_count())

    def test_library_filter_says_n_of_m(self):
        _, fx = get(DEMO.port, "/fix?tab=problems&lib=radarr")
        total = DEMO.svc.fix_problem_count()
        m = re.search(r"tab=problems[^>]*>Problems<span class=sr> </span><span class=c>(\d+)</span>"
                      r"<span class=mut> of (\d+)</span>", fx)
        self.assertTrue(m, re.findall(r"<div class=tabs>.*?</div>", fx)[:1])
        self.assertEqual(int(m.group(2)), total)
        self.assertLess(int(m.group(1)), total)
        self.assertIn("Filtered to radarr: each tab says how many of all the rows it shows", fx)
        self.assertIn("Show every library</a>", fx)

    def test_indexer_tables_named_apart(self):
        _, h = get(DEMO.port, "/indexers")
        heads = re.findall(r"<h2>([^<]*)", h)
        self.assertNotIn("Indexers", [x.strip() for x in heads])
        self.assertIn(S.IX_RESULTS_HEAD + " ", heads)
        self.assertRegex(h, r"<h2>Prowlarr indexer health <span class=mut>\(\d+ indexers?, Prowlarr's own counts\)")
        self.assertRegex(h, r"<h2>Grab results by indexer <span class=mut>\(\d+ indexers?, from Radarr and Sonarr's grab history\)")


class MismatchesLine(unittest.TestCase):
    """B1 without the demo: the line says To fix's number, and where the other rows went"""
    IC = {"at": "2026-12-16T01:00:00", "instances": {"radarr": {"checked": 900, "rows": [
        {"title": f"T{i}", "problems": ["runs 5 min, expected about 100 (cut short, or a sample)"]} for i in range(85)]
        + [{"title": f"L{i}", "problems": ["audio is French"]} for i in range(4)]}}}

    def test_tally_wins_over_the_report(self):
        tally = {"import": {"rows": 30, "todo": 10, "hidden": 15, "filed": 5}, "language": {"rows": 4, "todo": 3,
                                                                                           "hidden": 1}}
        h = S.render_import_check(self.IC, None, tally)
        self.assertIn("</a>: <b>10</b> to look at", h)
        self.assertIn("lists 85 files that look broken", h)
        # G1 S3: the parts add up to the rows (10 to look at + 15 hidden + 5 filed as fine = 30)
        self.assertIn("To fix has them as 30 rows: 10 to look at, 15 hidden, 5 filed as fine.", h)
        self.assertIn("</a>: <b>3</b> to look at", h)
        # the same number Status shows from fix_counts
        st = {"jobs": {}, "to_fix": {"import": 10, "language": 3}}
        probs = S.status_lists(st)[1]
        self.assertTrue(any("<b class=tn>10</b>" in p and "area=import" in p for p in probs))
        # without a tally (an older caller) the line stays as it was
        self.assertIn("85 files look broken", S.render_import_check(self.IC))


class SetupFollowsTheSearch(unittest.TestCase):
    """B2 / B30"""
    STOPPED = {"enabled": True, "state": "stopped",
               "reason": "stopped from the status page; resumes after the next nightly config check passes"}

    def st(self, sweep, alerts=True, notify_on=False, sweep_ok=None):
        cl = [[k, True, ""] for k in ("page password", "config edited", "fleet job ran", "every library reachable",
                                      "first audit done", "VERIFY PASSED", "naming fixed", "x264 text required",
                                      "guards working", "private trackers")]
        cl.append(["phone alerts", alerts, ""])
        ok = bool(sweep.get("enabled")) and not S.sweep_stopped_word(sweep) if sweep_ok is None else sweep_ok
        cl.append(["sweep enabled", ok, S.sweep_stopped_hint(sweep)])
        return {"jobs": {}, "sweep": sweep, "checklist": cl, "setup_na": {}, "notify_on": notify_on,
                "verify_passed": True}

    def test_stopped_by_you_is_not_done_on_either_page(self):
        st = self.st(self.STOPPED)
        word = S.sweep_reason_words(self.STOPPED["state"], self.STOPPED["reason"])[0]
        self.assertEqual(word, "stopped by you")                     # Status' Upgrade search tile
        self.assertEqual(S.sweep_stopped_word(self.STOPPED), word)
        h = S.render_setup(st)
        self.assertIn("<span class='pill p-warn'>stopped by you</span>", h)
        self.assertNotIn("Everything runs on its own now", h)
        self.assertIn("10/11", h)
        self.assertIn("href='/search'>Upgrade search →</a>", h)
        self.assertEqual(S.setup_left(st), ["sweep enabled"])
        self.assertIn("the upgrade search is on but stopped by you", S.setup_next_line(st))
        # searching: done on both
        run = dict(self.STOPPED, state="running", reason="")
        self.assertEqual(S.sweep_stopped_word(run), "")
        self.assertIn("Set up: all 11 steps done", S.render_setup(self.st(run, notify_on=True)))

    def test_checklist_on_a_real_service(self):
        class Svc(C.ServiceBase):
            def runTest(self):
                pass
        b = Svc()
        b.setUp()
        try:
            svc = b.service()
            svc.sweep.update(enabled=True, state="stopped", reason=self.STOPPED["reason"], user_stopped=True)
            st = svc.status()
            got = {k: ok for k, ok, _ in st["checklist"]}
            self.assertFalse(got["sweep enabled"])
            svc.sweep.update(state="running", reason="", user_stopped=False)
            st = svc.status()
            self.assertTrue({k: ok for k, ok, _ in st["checklist"]}["sweep enabled"])
        finally:
            b.tearDown()

    def test_no_thanks_is_skipped_not_done(self):
        run = dict(self.STOPPED, state="running", reason="")

        def alerts_row(h):
            i = h.index(">Get alerts on your phone")
            return h[h.rindex("<tr", 0, i):i]
        h = S.render_setup(self.st(run, alerts=True, notify_on=False))
        self.assertIn("<span class='pill p-mut'>skipped</span>", alerts_row(h))
        self.assertNotIn("p-ok", alerts_row(h))
        h = S.render_setup(self.st(run, alerts=True, notify_on=True))
        self.assertIn("<span class='pill p-ok'>done</span>", alerts_row(h))

    def test_finished_checklist_folds_and_numbers_fit(self):
        run = dict(self.STOPPED, state="running", reason="")
        h = S.render_setup(self.st(run, notify_on=True))
        self.assertIn("<section class=fold><details><summary><h2>Done (11)", h)
        self.assertIn("<span class=stn aria-hidden=true>11</span>", h)
        rule = re.search(r"td \.stn\{[^}]*\}", S.CSS).group(0)
        self.assertIn("min-width:1.5em", rule)
        self.assertIn("width:auto", rule)
        self.assertNotIn("border-radius:50%", rule)


class OldListsLeftOut(unittest.TestCase):
    """A7: a Suggestions list from before the update, and the area two checks fill"""

    def items(self):
        return [row("plex", i, lib="radarr") for i in range(5)] + [row("hdr", 9)] + \
            [row("import", 20 + i, lib="sonarr") for i in range(2)]

    def jobs(self, plex_old=True, plex_on=True, media_on=False):
        views = {"plex-check": {"rc": 0, "old": plex_old, "enabled": plex_on, "run_now": plex_on,
                                "last": "2026-12-13T02:00:00"},
                 "media-check": {"rc": 0, "old": True, "enabled": media_on, "run_now": media_on,
                                 "last": "2026-12-01T02:00:00"},
                 "hdr-audit": {"rc": 0, "enabled": True, "run_now": True, "last": "2026-12-16T02:00:00"},
                 "import-check": {"rc": 0, "enabled": True, "run_now": True, "last": "2026-12-16T02:00:00"}}
        return views

    def test_area_two_checks_fill_follows_the_one_on(self):
        v = self.jobs()
        self.assertEqual(S.fix_check_job("plex", v.get), "plex-check")
        self.assertEqual(S.fix_check_job("plex", dict(v, **{"plex-check": dict(v["plex-check"], enabled=False),
                                                            "media-check": dict(v["media-check"], enabled=True)}).get),
                         "media-check")
        self.assertEqual(S.fix_check_job("hdr", v.get), "hdr-audit")
        self.assertEqual(S.FIX_CHECK_ALL, {"plex": ("plex-check", "media-check"),
                                           "unmanaged": ("plex-check", "media-check")})

    def test_tab_and_status_leave_the_old_list_out(self):
        v = self.jobs()
        with mock.patch.object(S, "JOB_INFO_FN", v.get):
            h = S.render_fix(self.items(), tab="suggestions")
            counts = S.fix_tab_numbers(self.items())
        self.assertIn("Suggestions<span class=sr> </span><span class=c>1</span><span class=mut> · 5 from before the "
                      "update</span>", h)
        # the old area's box says so, with its own check's Check again
        self.assertIn("From before the update:</b>", h)
        self.assertIn("value='plex-check'", h)
        st = {"jobs": v, "to_fix": {"plex": 5, "hdr": 1, "import": 2}}
        broken, probs, decide, cnt, _ = S.status_lists(st)
        self.assertEqual(cnt["decide"], counts[4]["suggestions"] + counts[4]["storage"])
        self.assertEqual(cnt["problems"], counts[4]["problems"])
        self.assertTrue(any("area=plex" in o and "value='plex-check'" in o for o in cnt["old"]))
        self.assertFalse(any("area=plex" in d for d in decide))

    def test_check_off_says_where_to_turn_it_on(self):
        v = self.jobs(plex_on=False)
        v["media-check"]["last"] = None
        v["media-check"]["rc"] = None
        with mock.patch.object(S, "JOB_INFO_FN", v.get):
            h = S.render_fix(self.items(), area="plex")
        self.assertIn("href='/system/tasks#job-plex-check'>turn it on on Tasks</a>", h)
        cnt = S.status_lists({"jobs": v, "to_fix": {"plex": 5}})[3]
        self.assertIn("Turn its check on →", cnt["old"][0])

    def test_lists_made_by_this_version_count(self):
        v = self.jobs(plex_old=False)
        with mock.patch.object(S, "JOB_INFO_FN", v.get):
            h = S.render_fix(self.items(), tab="suggestions")
        self.assertIn("Suggestions<span class=sr> </span><span class=c>6</span></a>", h)
        # 1.1.2 (decision 6): two lists, each counted once (their 6 rows are the tab's count)
        self.assertEqual(S.status_lists({"jobs": v, "to_fix": {"plex": 5, "hdr": 1}})[3]["decide"], 2)


class LoopsOneNumber(unittest.TestCase):
    """A8 without the demo"""

    def test_heading_says_the_resolved_row_apart(self):
        rows = [row("loops", i) for i in range(3)] + [row("loops", 9, resolved="2026-12-16T01:00:00")]
        self.assertEqual(S.head_n(rows), "3 to do, 1 resolved since the scan")
        h = S.render_fix(rows, tab="problems")
        self.assertIn("<b class=c>3</b>", h)
        self.assertIn("(3 to do, 1 resolved since the scan)", h)

    def test_upgrades_lists_what_to_fix_lists(self):
        climb = {"title": "Climb", "item": 2, "flags": ["imported 3 times"],
                 "chain": [{"change": "up"}, {"change": "up"}, {"change": "up"}]}
        loop = {"title": "Loop", "item": 1, "flags": ["score went down"], "chain": [{"change": "down"}]}
        r = {"app": "radarr", "flagged": [loop, climb]}
        self.assertEqual([x["title"] for x in S.upgrade_flagged(r)],
                         [x["title"] for x in r["flagged"] if not (x.get("flags") and not S.upgrade_flags(x))])
        rep = {"at": "2026-12-16T01:00:00", "days": 30, "instances": {"radarr": dict(r, imports=3, counts={})}}
        n = len(S.upgrade_flagged(r))
        h = S.render_upgrades(rep, loops={"rows": n, "todo": n - 1, "resolved": 1})
        # 1.1.2 (F4-05): To fix's number first, where the rest went, the report's count last
        self.assertIn(f"<p class=ulead><b>{n - 1}</b> to do · 1 resolved since the scan · {n} in the report</p>", h)
        h = S.render_upgrades(rep, loops={"rows": n, "todo": n})
        self.assertIn(f"<p class=ulead><b>{n}</b> to do · {n} in the report</p>", h)


class ApplyLine(unittest.TestCase):
    """B18"""

    def test_pills_and_whole_sentences(self):
        ap = {"at": "2026-12-16T01:00:00", "by": "page", "rc": 0, "verify_rc": 0,
              "summary": "APPLIED: every change written and read back; a fresh plan finds nothing left to change.",
              "promoted": ["overlay.json"]}
        h = S.render_apply_state(ap, lead=True)
        line = h[:h.index("</ul>")]
        self.assertNotIn(".;", line)
        self.assertNotIn(". ;", line)
        self.assertIn("<span class='pill p-ok'>applied</span>", line)
        self.assertIn("The config check <span class='pill p-ok'>passed</span>.", line)
        self.assertNotIn("<b class=ok>", line)
        h = S.render_apply_state(dict(ap, verify_rc=1, verify_summary="VERIFY FAILED - x. Why: 2 formats differ"),
                                 lead=True)
        self.assertIn("<span class='pill p-bad'>failed</span>: 2 formats differ.", h)


if __name__ == "__main__":
    unittest.main()
