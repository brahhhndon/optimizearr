"""1.1.3, the fixes after the code review: reports another build made, and pages that say one thing. Offline.
Run: python3 -m unittest discover -s tests -v"""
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
import test_fix_rows as PROB  # noqa: E402
import test_r113_b_offers as OFF  # noqa: E402
import test_recheck as R  # noqa: E402
from test_fixhub import wj  # noqa: E402


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h)).strip()


class ReportsOfAnotherBuild(R.Base):
    """TRUTH-1: a report other check code made is old and runs again by itself, whatever the version number says"""
    RAN = ("fleet", "audit", "scorecard", "queue-clean")

    def write_state(self, tool, ver, rev=None, state_rev=None, **kw):
        st = dict({"tool_version": tool, "jobs": {n: dict({"last": "2026-12-01T03:00:00", "rc": 0, "summary": "x",
                                                           "ver": ver}, **({"rev": rev} if rev else {}))
                                                  for n in self.RAN}}, **kw)
        if state_rev:
            st["results_rev"] = state_rev
        with open(os.path.join(self.cfg["state_dir"], "service.json"), "w") as fh:
            json.dump(st, fh)

    def start(self):
        return S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)

    def check_all_rerun(self, svc):
        due = sorted(svc.recheck_due.items(), key=lambda x: x[1])
        self.assertEqual([n for n, _ in due], ["fleet", "audit", "scorecard"], "only the checks that read")
        self.assertEqual([(t - self.clock()).total_seconds() for _, t in due], [60, 120, 180], "a minute apart")
        au = svc.after_update()                                     # the page names what waits
        self.assertEqual(sorted(au["due"]), ["audit", "fleet", "scorecard"])
        self.assertIn("run again by themselves", text(S.after_update_html(au)))
        self.assertTrue(svc.status()["jobs"]["audit"]["old"])
        with open(svc.state_path) as fh:
            self.assertEqual(json.load(fh)["results_rev"], S.RESULTS_REV)
        # the next start: the same times, nothing anew; and none once they were handed on
        self.assertEqual({n: S.iso(t) for n, t in self.start().recheck_due.items()}, {n: S.iso(t) for n, t in due})
        with open(os.path.join(self.cfg["state_dir"], S.RECHECK_FILE), "w") as fh:
            json.dump({"due": {}}, fh)
        self.assertEqual(self.start().recheck_due, {})

    def test_from_1_1_2(self):
        self.write_state("1.1.2", "1.1.2")
        self.check_all_rerun(self.start())

    def test_from_an_earlier_build_of_this_version_that_stamped_nothing(self):
        # what the first 1.1.3 builds saved: the same version number everywhere, and "already queued for 1.1.3"
        self.write_state(T.VERSION, T.VERSION, ver_changed_at="2026-12-01T01:00:00",
                         rerun_for={"rules": "1.1.3", "jobs": list(self.RAN)})
        self.check_all_rerun(self.start())

    def test_from_an_earlier_build_with_its_own_stamp(self):
        rev = T.VERSION + "+0123456789ab"
        self.write_state(T.VERSION, T.VERSION, rev=rev, state_rev=rev, rerun_for={"rules": rev, "jobs": list(self.RAN)})
        self.check_all_rerun(self.start())

    def test_this_build_to_itself_reruns_nothing(self):
        self.write_state(T.VERSION, T.VERSION, rev=S.RESULTS_REV, state_rev=S.RESULTS_REV)
        svc = self.start()
        self.assertEqual(svc.recheck_due, {})
        self.assertIsNone(svc.ver_changed_at)
        self.assertEqual(svc.out_of_date_jobs(), [])

    def test_a_downgrade(self):
        self.write_state("9.0.0", "9.0.0", rev="9.0.0+0123456789ab", state_rev="9.0.0+0123456789ab")
        self.check_all_rerun(self.start())

    def test_a_run_is_stamped_and_current(self):
        self.write_state(T.VERSION, T.VERSION)
        svc = self.start()
        self.assertTrue(svc.result_is_old("fleet"))
        svc.run_job("fleet")
        self.assertEqual(svc.jobs["fleet"]["rev"], S.RESULTS_REV)
        self.assertFalse(svc.result_is_old("fleet"))

    def test_the_revision_moves_with_the_code_and_the_rank_data(self):
        self.assertEqual(S.results_revision(), S.RESULTS_REV)
        with mock.patch.object(T, "PARTS_SHA", "0" * 64):
            self.assertNotEqual(S.results_revision(), S.RESULTS_REV)
        other = os.path.join(self.cfg["state_dir"], "tiers-other.json")
        with open(other, "w") as fh:
            fh.write("{}")
        with mock.patch.object(S, "IMAGE_TIERS", other):
            self.assertNotEqual(S.results_revision(), S.RESULTS_REV)

    def test_a_later_version_with_the_same_rules_keeps_stamped_reports(self):
        at = "2026-12-22T11:24:00"
        with mock.patch.object(T, "VERSION", "1.1.9"), mock.patch.object(S, "RESULTS_CHANGED_IN", "1.1.3"):
            self.assertFalse(S.result_is_old({"rc": 0, "ver": "1.1.3", "rev": "1.1.3+0123456789ab"}, at))
            self.assertTrue(S.result_is_old({"rc": 0, "ver": "1.1.3"}, at))     # an early 1.1.3 build: no stamp


MARKED = "LEGACYREPLACE"
DRIFT = ("drift", "its file scored 2,450 when it was grabbed and scores 100 now: the scores moved, not the file")
HAND = ("handpicked", "its file was picked by hand (Interactive Search)")
NOT_IT = ("drift", "its file is SDTV-480p, but its release was named Bluray-1080p: it scored 2,000 at the grab and scores 0 now")
COMPACT = ("compact", "100% of its files are one compact group: that looks intentional")
BLOCK = ("blocked", "its file carries 'Not original language' (-10,000)")


def preview(at, *rows):
    """sweep-preview.json: rows of (movie id, [holds])"""
    return {"at": at, "rows": [{"instance": "radarr", "app": "radarr", "id": k, "title": f"Film {k}", "season": "", "files_fp": "f",
                                "files_n": 1, "files_names": ["a.mkv"], "guard": hs[0][0], "why": hs[0][1],
                                "holds": [list(h) for h in hs]} for k, hs in rows]}


class MarkedRows(C.ServiceBase):
    """TRUTH-2, TRUTH-3"""

    def rows(self, *held, on=True, updated=None, plan_at="2026-12-20T10:00:00Z"):
        wj(self.cfg["state_dir"], "import-check.json", {"instances": {"radarr": {"app": "radarr", "rows": [
            OFF.lrow(20 + k, k, f"Film {k}", MARKED) for k in (1, 2, 3)] + [OFF.lrow(30, 4, "Film 4", "FLUX")]}}})
        wj(self.cfg["state_dir"], T.SWEEP_PREVIEW_FILE, preview(plan_at, *held))
        svc = self.service(jobs={})
        svc.ver_changed_at = updated
        with mock.patch.object(type(svc), "sweep_job_on", lambda s: on):
            items = [i for i in svc._fix_items_build() if i["area"] == "language"]
        return {i["id"].split(":")[-2]: i for i in items if ":first-tip:" not in i["id"]}, \
            next(i for i in items if ":first-tip:" in i["id"])

    def test_the_tip_says_which_are_held(self):
        by, tip = self.rows((1, [HAND]))
        self.assertIn("won't replace it yet", by["1"]["fix"])
        self.assertEqual(tip["detail"], "3 of them already marked for replacement: 2 wait for the upgrade search, 1 is held "
                                        "(its row says why)")
        self.assertEqual(self.rows()[1]["detail"], "3 of them already marked for replacement: 3 wait for the upgrade search")
        self.assertIn("3 wait until the upgrade search is turned on", self.rows(on=False)[1]["detail"])

    def test_a_drift_hold_of_a_plan_from_before_the_update_is_not_believed(self):
        by, tip = self.rows((1, [DRIFT]), (2, [DRIFT, HAND]), updated="2026-12-21T10:00:00")
        self.assertIn("the next upgrade-search plan decides", by["1"]["fix"])
        self.assertNotIn("Allow an upgrade", by["1"]["fix"])
        self.assertFalse([a for a in by["1"].get("acts") or [] if a["do"] == "sweep-allow"])
        self.assertIn("won't replace it yet", by["2"]["fix"])                       # another guard holds that one
        self.assertIn("1 is held", tip["detail"])

    def test_a_drift_hold_of_a_plan_since_the_update_counts(self):
        for up in (None, "2026-12-19T10:00:00"):
            by, tip = self.rows((1, [DRIFT]), updated=up)
            self.assertIn("won't replace it yet", by["1"]["fix"], up)
            self.assertIn("1 is held", tip["detail"])

    def press(self, at, fid=21, group=MARKED):
        """the journal a press (or its undo) leaves"""
        os.makedirs(os.path.join(self.cfg["state_dir"], "journals"), exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], "journals", f"replace-real-{re.sub('[-:]', '', at)[:15].replace('T', '-')}.jsonl"),
                  "w") as fh:
            fh.write(json.dumps({"at": at, "instance": "radarr", "phase": "ok", "path": f"/moviefile/{fid}",
                                 "body": {"releaseGroup": group}}) + "\n")

    def test_a_compact_hold_from_before_the_press_is_over(self):
        self.press("2026-12-20T11:00:00Z")
        by, tip = self.rows((1, [COMPACT]), (2, [COMPACT]))
        self.assertIn("The last one is from before this press", by["1"]["fix"])
        self.assertNotIn("Allow an upgrade", by["1"]["fix"])
        self.assertFalse([a for a in by["1"].get("acts") or [] if a["do"] == "sweep-allow"])
        self.assertIn("won't replace it yet", by["2"]["fix"])                       # marked before the plan: it holds
        self.assertIn("2 wait for the upgrade search, 1 is held", tip["detail"])

    def test_what_a_press_does_not_lift_still_holds(self):
        self.press("2026-12-20T11:00:00Z")
        for held in (HAND, DRIFT, BLOCK):
            by, _t = self.rows((1, [COMPACT, held]))
            self.assertIn("won't replace it yet", by["1"]["fix"], held)
            self.assertNotIn("compact", by["1"]["fix"])
        self.press("2026-12-20T09:00:00Z", fid=22)                                  # the plan is newer than this press
        self.assertIn("won't replace it yet", self.rows((2, [COMPACT]))[0]["2"]["fix"])

    def test_a_file_the_import_check_does_not_list(self):
        self.press("2026-12-20T11:00:00Z", fid=77)
        svc = self.service(jobs={})
        wj(svc.state_dir, T.SWEEP_PREVIEW_FILE, preview("2026-12-20T10:00:00Z", (9, [COMPACT])))
        for season, key in ((None, "radarr:9:"), (3, "radarr:9:3")):
            with mock.patch.object(type(svc), "storage_files", lambda s: {"files": [
                    {"lib": "radarr", "file": 77, "item": 9, "season": season}, {"lib": "radarr", "file": 78, "item": 8}]}):
                self.assertEqual(svc.marked_since_plan(), {key})


class HeldList(C.ServiceBase):
    """TRUTH-5, PAGE-6"""

    def test_every_one_is_counted_past_the_real_cap(self):
        r = self.rows(*[(k, [DRIFT]) for k in range(1, S.HELD_FIX_MAX + 245)])
        self.assertEqual(len(r), S.HELD_FIX_MAX)
        self.assertIn("544 titles are held because the scores changed", text(S.held_moved_line(r)))

    def rows(self, *held):
        svc = self.service(jobs={})
        wj(svc.state_dir, T.SWEEP_PREVIEW_FILE, preview("2026-12-20T10:00:00Z", *held))
        return [i for i in svc.fix_items() if i["area"] == "held"]

    def test_the_ones_worth_a_look_are_never_cut_first(self):
        with mock.patch.object(S, "HELD_FIX_MAX", 4):
            r = self.rows((1, [DRIFT]), (2, [DRIFT]), (3, [DRIFT]), (4, [HAND]), (5, [NOT_IT]), (6, [BLOCK]))
            self.assertEqual([i["what"] for i in r], ["Film 6", "Film 5", "Film 4", "Film 1"])
            h = text(S.render_fix(r, area="held"))
        self.assertIn("3 titles are held because the scores changed", h)             # the cut ones counted
        self.assertIn("1 of them is in this list.", h)
        self.assertIn("Showing the first 4 of 6 held titles", h)

    def test_nothing_cut_says_no_more(self):
        h = text(S.render_fix(self.rows((1, [DRIFT]), (2, [HAND])), area="held"))
        self.assertIn("1 title is held because the scores changed", h)
        self.assertNotIn("in this list", h)


class Weekly(C.ServiceBase):
    """TRUTH-4, SAME-3, SAME-8, SAME-10"""

    def test_new_is_part_of_the_count(self):
        svc = self.service(jobs={})
        row = {"area": "loops", "library": "radarr", "what": "x", "ignored": False, "new_week": True, "detail": "", "fix": ""}
        items = [dict(row, id=f"loops:radarr:{k}", **({"info": True, "filed": "fine"} if k > 2 else {})) for k in range(1, 7)]
        with mock.patch.object(type(svc), "fix_items", lambda s: [dict(i) for i in items]):
            needs = svc.weekly_data()["needs_you"]
        self.assertIn(f"{S.FIX_AREAS['loops']}: 2 (2 new this week)", needs)

    def test_requests_say_one_number_and_where_the_rest_are(self):
        svc = self.service(jobs={})
        wj(svc.state_dir, "requests-audit.json", {"requests": [
            {"id": 1, "title": "Made Up One", "instances": ["radarr"], "blocker": "no indexer has it"},
            {"id": 2, "title": "Made Up Two", "instances": ["radarr"], "blocker": "x", "note": "airing"}]})
        d = svc.weekly_data()
        self.assertIn(f"{S.FIX_AREAS['requests']}: 1", d["needs_you"])
        self.assertIn("open Seerr requests not in your media server yet: 2. 1 to look at on To fix. The rest aren't released "
                      "yet, are up to date, or were hidden", d["robots"])

    def test_storage_and_watch_say_whose_number_it_is(self):
        svc = self.service(jobs={})
        wj(svc.state_dir, "watch-audit.json", {"totals": {"efficient": 0, "keep": 7, "gb_reclaimable": 0}, "rows": [
            {"kind": "keep", "instance": "sonarr", "id": 9, "title": "Made Up Show", "plays": 5, "last_watched": "2026-11-01"}]})
        wj(svc.state_dir, "storage-audit.json", {"duplicates": [], "fs": {"untracked": [
            {"path": "/movies/x/old.mkv", "instances": ["radarr"], "gb": 3.2}], "untracked_count": 9, "not_linked": [],
            "not_linked_count": 0}})
        d = svc.weekly_data()
        said = " | ".join(d["robots"])
        self.assertRegex(said, r"9 untracked files, 0 not hardlinked, in the report\. On To fix: 1 row\b")
        self.assertRegex(said, r"keeping 7 titles and shrinking none, in the report\.")

    def test_a_lower_score_has_one_word(self):
        self.assertEqual(dict(S.UPGRADE_KIND_WORDS)["down"], "scored lower")


class DiskPace(R.Base):
    """SAME-2"""

    def said(self, **libs):
        with mock.patch.object(S, "trends", return_value=({n: dict({"days_left": d}, **({"pace": p} if p else {}))
                                                           for n, (d, p) in libs.items()}, [])), \
                mock.patch.object(self.svc, "alert") as al:
            self.svc.disk_check()
        return al.call_args[0][1]

    def test_each_library_says_its_own_pace(self):
        msg = self.said(films=(9.0, "before"), shows=(11.0, None), kids=(12.0, "after"))
        h = text(S.problem_html("disk running out", msg)[0])
        self.assertNotIn("Running out at the last 30 days", h)
        self.assertIn("about 9 days left at the pace before free space jumped", h)
        self.assertIn("about 11 days left at the last 30 days&#x27; rate", h)
        self.assertIn("about 12 days left at the pace since free space jumped", h)
        self.assertIn("films: free space jumped lately, so this is the pace from before that", h)
        self.assertIn("Free some space", h)

    def test_one_library(self):
        h = text(S.problem_html("disk running out", self.said(films=(9.0, "after")))[0])
        self.assertIn("films: about 9 days left at the pace since free space jumped", h)
        self.assertNotIn("30 days", h)

    def test_an_alert_opened_by_the_older_version(self):
        old = ("films: about 9 days left; shows: about 11 days left at the last 30 days' rate (linear; a share's free space is "
               "the sum across its disks). films: free space jumped up lately, so this is the pace from before that, with "
               "today's free space. Free some space, or let the upgrade search shrink files (Storage).")
        lead, lines = S.problem_lines("disk running out", None, old)
        self.assertEqual(lead, "Running out of space:")
        self.assertEqual(lines[:2], [("films", "about 9 days left"), ("shows", "about 11 days left")])
        self.assertIn("jumped up lately", lines[2][1])
        plain = S.problem_lines("disk running out", None, re.sub(r"films: free space.*? space\. ", "", old))
        self.assertEqual((plain[0], len(plain[1])), ("Running out at the last 30 days' rate:", 2))


class TasksWords(unittest.TestCase):
    """SAME-4, SAME-5, SAME-6, SAME-11"""

    def test_why_to_fix_says_fewer(self):
        link = S.job_findings_link
        h = text(link("hdr-audit", "counted", {"hdr": 23}, "HDR AUDIT: 158 file(s)", {"notes": 47}))
        self.assertIn("Not 158: a row can hold several, and 47 notes aren't counted", h.replace("&#x27;", "'"))
        h = text(link("hdr-audit", "counted", {"hdr": 2}, "HDR AUDIT: 5 file(s)", {"notes": 1, "filed": 2}))
        self.assertIn("Not 5: 1 note and 2 filed as fine aren't counted", h.replace("&#x27;", "'"))
        self.assertEqual(S.fix_left_out({"hdr": {"todo": 2, "notes": 3, "rows": 5}, "x": {"filed": 1}}, ("hdr",)), {"notes": 3})

    def test_queue_cleaning_is_counted_only_when_to_fix_holds_it_all(self):
        f = S.findings_counted
        for summ in ("QUEUE CLEAN: 4 flagged, 1 would be removed (reporting only)",
                     "QUEUE CLEAN: 1 download(s) would be removed (add --apply), 9 waiting on strikes, 3 need you"):
            self.assertEqual(S.queue_found_n(summ), 4)
            self.assertEqual(f("queue-clean", {"summary": summ}, {"queue": {"todo": 4, "rows": 4}}), "fix")
            self.assertIsNone(f("queue-clean", {"summary": summ}, {"queue": {"todo": 3, "rows": 3}}))
            self.assertIsNone(f("queue-clean", {"summary": summ}, {}))
        h = text(S.job_findings_link("queue-clean", "findings", {"queue": 4}, "QUEUE CLEAN: 7 flagged, 1 would be removed", {}))
        self.assertIn("4 rows on To fix", h)
        self.assertIn("The other 3 are on Queue alone", h)
        self.assertNotIn("can hold several", h)

    def test_no_area_shows_its_code_name(self):
        for n, areas in S.FIX_SOURCES.items():
            if len(areas) > 1:
                self.assertEqual([a for a in areas if a not in S.FIX_AREA_SHORT], [], n)
        h = text(S.job_findings_link("audit", "counted", {"misscored": 4, "effrefuse": 2}, "349 mis-scored files", {}))
        self.assertIn("(4 mis-scored, 2 Efficient would refuse)", h)

    def test_the_checks_say_what_they_do(self):
        self.assertIn("can't tell whether an HDR release exists", S.JOB_WORDS["hdr-audit"])
        self.assertNotIn("probably exists", S.JOB_WORDS["hdr-audit"])
        for w in (S.JOB_WORDS["group-audit"], S.FIX_AREAS["size"]):
            self.assertNotIn("norm", w)
            self.assertNotIn("group's usual size", w)
        self.assertIn("their own show", S.JOB_WORDS["group-audit"])


class StagedBack(unittest.TestCase):
    """SAME-7"""

    def test_a_move_back_is_said_as_one(self):
        self.assertIn("Staged: back to this version's rank, waits", text(S.guide_staged_html({"staged": "shipped"})).replace(
            "&#x27;", "'"))
        it = {}
        S.guide_mark(it, {"words": [], "staged": "shipped", "note": False})
        row = dict({"id": "trash:-:x", "area": "trash", "library": None, "what": "GRP", "detail": "", "fix": "", "cmd": None,
                    "link": None, "overlay": None, "ignored": False}, **it)
        self.assertIn("Staged: move back to this version's rank", text(S.render_fix([row], area="trash")).replace("&#x27;", "'"))
        self.assertIn("Staged: move to x264 Tier 1", text(S.render_fix([dict(row, staged="x264 Tier 1")], area="trash")))


class UpgradesSaysWhatToFixSays(PROB.Base):
    """SAME-1"""
    REL, rows = PROB.LoopRows.REL, PROB.LoopRows.rows
    BAD = PROB.title(PROB.link(5, PROB.LoopRows.REL, 0, 1800), now_score=0)

    def page(self, *items, **kw):
        svc, _r = self.rows(*items, **kw)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.render_upgrades(svc.report("upgrades"), libs=svc.libs(), loops=S.upgrades_loops_tally(svc, {}))
        return h[h.index("id=needs"):].split("</table>")[0]

    def test_a_grab_loop(self):
        h = self.page(self.BAD, queue=[{"instance": "radarr", "key": "7", "grabs": 23, "imported": 0, "hint": "Look first."}])
        self.assertIn("23 grabs in the last 7 days, none imported", text(h))
        self.assertIn("Another search would likely end the same way", text(h))
        self.assertIn("value='releases'", h)
        self.assertNotIn("value='search'", h)
        self.assertNotIn("rowpri", h)

    def test_no_loop_keeps_its_search(self):
        h = self.page(self.BAD, queue=[{"instance": "radarr", "key": "8", "grabs": 23, "imported": 0}])
        self.assertNotIn("none imported", h)
        self.assertRegex(h, r"value='search'.*rowpri")


class OwnFormats(unittest.TestCase):
    """SAME-12"""
    PD = {"foreign": [{"instance": "films", "name": n, "profiles": [["HD", 1900]], "conds": []} for n in ("Mine A", "Mine B")],
          "libraries": []}

    def test_over_the_room_is_never_called_safe(self):
        pd = dict(self.PD, own_over={"films": 3780})
        for h in (S.fmt_block(pd)[0], S.render_plan_summary(pd), S.fmt_optional_line(2, 2, pd, {}), S.fmt_pointer(pd)):
            self.assertNotRegex(h, r"(?i)leaving them is safe")
            self.assertIn("3,780 points too many in films", text(h))
        for h in (S.fmt_block(self.PD)[0], S.render_plan_summary(self.PD), S.fmt_optional_line(2, 2, self.PD, {})):
            self.assertRegex(h, r"(?i)leaving them is safe")

    def test_the_verdict_is_profiles_own(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"films": {}, "shows": {}}}
        f = [{"name": "Mine A", "from": "arr", "score": 1900}]
        rooms = {"films": {"room": 20, "used": 1900, "left": -1880, "formats": f},
                 "shows": {"room": 20, "used": 1900, "left": -1880, "formats": [dict(f[0], kept=True)]}}
        svc.own_format_rooms = lambda names: {n: rooms[n] for n in names}
        pd = {"foreign": [{"instance": n, "name": "Mine A"} for n in ("films", "shows", "gone")]}
        self.assertEqual(svc.own_rooms_over(pd), {"films": 1880})
        self.assertEqual(svc.own_rooms_over({}), {})


if __name__ == "__main__":
    unittest.main()
