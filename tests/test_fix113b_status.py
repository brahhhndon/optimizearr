"""1.1.3, second live review: Status, Last night, Weekly report, To fix's to decide line, Tasks and Apps' Prowlarr notes.
Offline.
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
import test_recheck as R  # noqa: E402
from test_trends_alerts import hist_line  # noqa: E402


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))


class RerunAfterARulesChange(R.Base):
    """STATUS-1"""

    def write_state(self, tool, ver, jobs, **kw):
        """a server whose state a build named `tool` wrote, its results made by `ver`"""
        st = dict({"tool_version": tool, "ver_changed_at": "2026-12-01T04:00:00",
                   "jobs": {n: {"last": "2026-12-01T03:00:00", "rc": 0, "summary": "x", "ver": ver,
                                **({"rev": S.RESULTS_REV} if ver == T.VERSION else {})} for n in jobs}}, **kw)
        with open(os.path.join(self.cfg["state_dir"], "service.json"), "w") as fh:
            json.dump(st, fh)

    def start(self):
        return S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)

    def drop_due(self):
        with open(os.path.join(self.cfg["state_dir"], S.RECHECK_FILE), "w") as fh:
            json.dump({"due": {}}, fh)

    def test_a_build_with_the_same_version_name_queues_them_once(self):
        self.write_state(T.VERSION, "1.1.2", ("fleet", "audit", "scorecard", "queue-clean"))
        svc = self.start()
        due = sorted(svc.recheck_due.items(), key=lambda x: x[1])
        self.assertEqual([n for n, _ in due], ["fleet", "audit", "scorecard"])       # never a writer
        self.assertEqual([(t - self.clock()).total_seconds() for _, t in due], [60, 120, 180])
        # a restart keeps what is still due, at its time, and queues nothing anew
        again = self.start()
        self.assertEqual({n: S.iso(t) for n, t in again.recheck_due.items()}, {n: S.iso(t) for n, t in due})
        # a restart after they were handed on (the results still old) never queues them again
        self.drop_due()
        self.assertEqual(self.start().recheck_due, {})
        self.assertEqual(self.start().recheck_due, {})

    def test_the_next_rules_change_queues_them_again(self):
        self.write_state(T.VERSION, "1.1.2", ("audit",), rerun_for={"rules": "1.0.8", "jobs": ["audit"]})
        self.assertEqual(list(self.start().recheck_due), ["audit"])

    def test_current_results_off_jobs_and_safe_mode_queue_nothing(self):
        self.write_state(T.VERSION, T.VERSION, ("audit", "fleet"))
        self.assertEqual(self.start().recheck_due, {})
        cfg = json.loads(json.dumps(self.cfg))
        cfg.setdefault("service", {}).setdefault("jobs", {})["audit"] = {"enabled": False}
        C.I.wjson(self.cpath, cfg)
        self.write_state(T.VERSION, "1.1.2", ("audit", "fleet"))
        self.assertEqual(list(self.start().recheck_due), ["fleet"])

    def test_an_odd_record_is_no_crash(self):
        for odd in (7, [], {"rules": S.RESULTS_REV, "jobs": "audit"}, {"jobs": [1, "nope"]}):
            self.write_state(T.VERSION, "1.1.2", ("audit",), rerun_for=odd)
            self.drop_due()
            self.assertEqual(list(self.start().recheck_due), ["audit"], odd)

    def test_by_themselves_only_while_queued(self):
        self.write_state(T.VERSION, "1.1.2", ("fleet", "audit"))
        svc = self.start()
        au = svc.after_update()
        self.assertEqual(sorted(au["due"]), ["audit", "fleet"])
        self.assertTrue(svc.status()["jobs"]["audit"]["due_again"])
        svc.recheck_due.clear()
        au = svc.after_update()
        self.assertEqual(au["due"], [])
        h = text(S.after_update_html(au))
        self.assertNotIn("themselves", h)
        self.assertIn("at its next time on Tasks", h)

    def test_the_words(self):
        au = {"version": "1.1.3", "old": 3, "old_jobs": [[n, "update"] for n in ("audit", "fleet", "scorecard")]}
        self.assertIn("They run again by themselves, a minute apart. Or now, one after another:",
                      text(S.after_update_html(dict(au, due=["audit", "fleet", "scorecard"]))))
        self.assertIn("1 of the 3 runs again by itself in the next minutes, the others at their next time on Tasks.",
                      text(S.after_update_html(dict(au, due=["audit"]))))
        self.assertNotIn("themselves", text(S.after_update_html(au)))
        self.assertIn("It runs again by itself. Or now:", text(S.after_update_html(
            {"version": "1.1.3", "old": 1, "old_jobs": [["audit", "update"]], "due": ["audit"]})))

    def test_the_older_lists_line(self):
        names = ("import-check", "audit", "upgrade-report", "hdr-audit", "group-audit")
        tf = {"import": 5, "misscored": 5, "loops": 18, "hdr": 3, "norms": 4}

        def line(**kw):
            jobs = {n: dict({"rc": 0, "old": True, "summary": "x", "enabled": True, "run_now": True}, **kw) for n in names}
            return text(S.needs_you_html({"jobs": jobs, "to_fix": tf}))
        self.assertNotIn("themselves", line())
        self.assertIn("counted once their checks run again", line())
        self.assertIn("checked again by themselves, then counted", line(due_again=True))
        self.assertIn("checked again by themselves, then counted", line(queued=True))


class LastNight(C.ServiceBase):
    """STATUS-2"""
    NOON = datetime.datetime(2026, 12, 22, 13, 0)

    def runs(self, every, hours, bad=(), kind="ok"):
        """a job's (night, dots) after running every `every` minutes for `hours` hours from 20:00"""
        night, dots, t0 = None, [], datetime.datetime(2026, 12, 21, 20, 0)
        for i in range(int(hours * 60 / every)):
            t = t0 + datetime.timedelta(minutes=every * i)
            run = {"at": t.isoformat(timespec="seconds"), "rc": 2 if i in bad else 0, "kind": "failed" if i in bad else kind}
            night = S.night_add(night, run, dots)
            dots = (dots + [run])[-S.JOB_RUNS_KEPT:]
        return {"night": night, "runs": dots, "last": dots[-1]["at"], "summary": "ok"}

    def test_a_failed_hourly_run_is_still_there_at_lunch(self):
        rows, _a, _b = S.fold_night_runs(S.overnight_events([], {"plex-addedat": self.runs(60, 17, bad=(9,))}, [], self.NOON))
        self.assertEqual([(r["bad"], r["at"]) for r in rows if r["bad"]], [(True, "2026-12-22T05:00:00")])
        ok = [r for r in rows if not r["bad"]]
        self.assertEqual(len(ok), 1)
        self.assertIn(": 12 runs worked", ok[0]["what"])                     # 20:00 to 08:00 is 13, one failed
        self.assertEqual(ok[0]["result"], "last 08:00")
        h = S.render_history([], "overnight", overnight=(rows, _a, _b))
        self.assertIn("failed (exit 2)", h)

    def test_a_job_every_15_minutes_is_listed_the_next_evening(self):
        rows, _a, _b = S.overnight_events([], {"mover-pause": self.runs(15, 26)}, [],
                                          datetime.datetime(2026, 12, 22, 22, 0))
        self.assertEqual([r["what"].split(": ")[1] for r in rows], ["49 runs, all worked"])

    def test_bounded(self):
        n = 5 * 24 * 12
        j = self.runs(5, 24 * 5, bad=range(n))
        self.assertEqual(len(j["night"]), S.NIGHTS_KEPT)
        for rec in j["night"].values():
            self.assertLessEqual(len(rec["failed"]), S.NIGHT_FAILED_KEPT)
        self.assertLess(len(json.dumps(j["night"])), 4000)
        rows, _a, _b = S.overnight_events([], {"audit": j}, [], datetime.datetime(2026, 12, 26, 13, 0))
        self.assertEqual(len(rows), S.NIGHT_FAILED_KEPT)
        self.assertIn(f"and {145 - S.NIGHT_FAILED_KEPT} earlier runs failed too", rows[-1]["what"])

    def test_day_runs_and_odd_state(self):
        self.assertEqual(S.night_add(None, {"at": "2026-12-22T12:00:00", "kind": "ok"}), {})
        self.assertIsNone(S.night_of("2026-12-22T08:01:00"))
        self.assertEqual(S.night_of("2026-12-22T08:00:00"), "2026-12-21")
        self.assertEqual(S.night_of("2026-12-22T20:00:00"), "2026-12-22")
        for odd in (5, {"2026-12-21": 3}, {"2026-12-21": {"n": {"ok": 4}, "failed": []}}):
            self.assertEqual(S.night_add(odd, {"at": "2026-12-21T23:00:00", "kind": "ok"}),
                             {"2026-12-21": {"n": {"ok": [1, "2026-12-21T23:00:00"]}, "failed": []}})
            S.overnight_events([], {"audit": {"night": odd}}, [], self.NOON)

    def test_the_runs_before_the_first_record_count(self):
        dots = [{"at": f"2026-12-21T2{h}:00:00", "rc": 0, "kind": "ok"} for h in (0, 1, 2)]
        n = S.night_add(None, {"at": "2026-12-21T23:00:00", "rc": 0, "kind": "ok"}, dots)
        self.assertEqual(n["2026-12-21"]["n"]["ok"][0], 4)

    def test_a_run_keeps_it_and_the_job_view_leaves_it_out(self):
        svc = self.service(jobs={})
        svc.clock = lambda: datetime.datetime(2026, 12, 21, 23, 30)
        svc.run_job("audit")
        self.assertIn("2026-12-21", svc.jobs["audit"]["night"])
        self.assertNotIn("night", svc.status()["jobs"]["audit"])


class Weekly(C.ServiceBase):
    """STATUS-3, STATUS-4"""

    def test_since_last_week_is_against_the_number_its_page_shows(self):
        svc = self.service(jobs={})
        now = datetime.datetime(2026, 12, 22, 14, 0)                       # a Tuesday
        d = os.path.join(self.cfg["state_dir"], "history")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "2026-12.jsonl"), "w") as fh:
            for day, cut in ((14, 730), (15, 721), (18, 790), (20, 823), (22, 807)):
                fh.write(json.dumps(hist_line("radarr", f"2026-12-{day}T03:00:00", 60, 40, 3, cut, 5e12)) + "\n")
        v = svc.weekly_data(now)["libraries"]["radarr"]
        before = svc.weekly_past(1, now)["libraries"]["radarr"]
        self.assertEqual((v["cutoff_now"], v["cutoff_7d"], before["cutoff_now"]), (807, 823, 823))
        self.assertIsNone(v["cutoff_eta_days"])                            # up over 7 days: no pace to clear at
        self.assertIn("\u221216 since last week", text(S.render_weekly(svc.weekly_data(now))))

    def test_old_problem_lists_say_so_everywhere(self):
        svc = self.service(jobs={})
        fixc = {"loops": 10, "language": 3, "hdr": 2}
        old = ("upgrade-report", S.fix_check_job("language", lambda n: {}))
        with mock.patch.object(type(svc), "fix_counts", lambda self_, items=None: dict(fixc)), \
                mock.patch.object(type(svc), "problem_split_now", lambda self_: None), \
                mock.patch.object(type(svc), "result_is_old", lambda self_, n: n in old):
            w = svc.weekly_data()
        for a in ("loops", "language"):
            self.assertIn(f"{S.FIX_AREAS[a]}: {fixc[a]} (from before the update, not counted)", w["needs_you"])
        self.assertEqual(w["needs_split"]["problems"], 0)
        self.assertIn("0 problems", text(S.render_weekly(dict(
            w, needs_split=None, libraries={"radarr": {"x265_now": 50.0, "cutoff_now": 3, "files": 9}}))))
        self.assertNotIn("Problems 13", svc.weekly_message(w)[1])


class DecideLine(unittest.TestCase):
    """STATUS-5"""
    COUNTS = {"newgroups": 2, "hdr": 1, "held": 1, "storage": 3}

    def test_the_lists_are_named_and_linked(self):
        h = S.fix_decide_line(self.COUNTS, old=("newgroups",))
        self.assertIn("<b>3 lists to decide</b>", h)
        for a, t in (("hdr", "suggestions"), ("held", "suggestions"), ("storage", "storage")):
            self.assertIn(f"<a href='/fix?tab={t}&amp;at={a}#{a}'>{S._e(S.FIX_AREAS[a])}</a>", h)
        self.assertNotIn("at=newgroups", h)

    def test_old_lists_come_after_the_counted_ones(self):
        for tab, areas in (("suggestions", ("newgroups", "hdr", "held")), ("problems", ("queue", "loops", "language")),
                           ("storage", S.FIX_TABS["storage"][1])):
            counts = {a: 5 for a in areas}
            first = sorted(areas, key=lambda a: S.fix_area_rank(tab, a, counts))[0]
            self.assertEqual(sorted(areas, key=lambda a: S.fix_area_rank(tab, a, counts, (first,)))[-1], first, tab)

    def test_old_lists_start_closed(self):
        def row(area, i):
            return {"id": f"{area}:{i}", "area": area, "what": f"Made Up {i}", "detail": "d", "fix": "f", "library": "radarr",
                    "ignored": False}
        job = S.fix_check_job("newgroups", lambda n: {})
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"old": n == job, "rc": 0}):
            h = S.render_fix([row("newgroups", 1), row("hdr", 2)], tab="suggestions")
        self.assertRegex(h, r"id='hdr'><details open>")
        self.assertRegex(h, r"id='newgroups'><details><summary>")
        self.assertLess(h.index("id='hdr'"), h.index("id='newgroups'"))


class TasksAndTiles(unittest.TestCase):
    """STATUS-6, PHONE-8, STATUS-7, STATUS-9"""

    def test_a_long_list_is_one_closed_fold_after_the_buttons(self):
        olds = [(n, "update") for n in S.JOB_ORDER[:9]]
        h = S.run_all_row({"old": 9, "checks": 12, "old_jobs": olds})
        self.assertLess(h.index("Run all out of date (9)"), h.index("<details>"))
        self.assertEqual(h.count("from before the update"), 1)
        self.assertIn("The 9 checks <span class=mut>out of date: from before the update</span></summary>", h)
        mixed = S.run_all_row({"old": 9, "checks": 12, "old_jobs": olds[:8] + [(olds[8][0], "apply")]})
        self.assertIn("<summary>The 9 checks</summary>", mixed)
        self.assertIn("out of date: from before the last Apply", mixed)

    def test_the_jobs_card_links_a_long_list(self):
        jobs = {n: {"rc": 0, "enabled": True, "old": True, "ood": "update", "summary": "ok", "last": "2026-12-22T03:00:00"}
                for n in S.RUN_NOW[:8]}
        h = S.render_jobs(jobs, "2026-12-22T12:00:00", log_links=True, old_n=8, view=("", "", ""))
        self.assertIn("8 out of date: <a href='/system/tasks?show=ood#jobs'>show them</a>.", h)

    def test_apps_tile_goes_where_its_number_is(self):
        def href(probs):
            fl = {"rows": [{"instance": a[2:], "app": "radarr", "version": "5", "health_errors": [], "health_warnings": 1,
                            "danger": 0, "warn": 0, "warn_msgs": [], "warn_checks": []} for a, _ in probs],
                  "unreachable": [], "prowlarr": None, "cloudflare": None}
            h = S.status_tiles({"fleet": fl, "apps_look": (probs, False, 0), "jobs": {}, "strip": {}})
            return re.search(r"<a class='tile warn' href='(/apps[^']*)'", h).group(1)
        self.assertEqual(href([("i-films", "films: 1 warning")]), "/apps?open=films#i-films")
        self.assertEqual(href([("i-films", "films: 1 warning"), ("i-shows", "shows: 1 warning")]), "/apps#look")


class LogsAgreeWithTasks(R.Base):
    """STATUS-9"""

    def test_out_of_date_not_findings(self):
        d = os.path.join(self.cfg["state_dir"], "logs")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "media-check.log"), "w") as fh:
            fh.write("x\n")
        self.svc.jobs["media-check"] = {"last": "2026-12-01T03:00:00", "rc": 1, "ver": "1.1.2",
                                      "summary": S.REPORT_HEADS["media-check"] + " 3 files"}
        self.svc.ver_changed_at = "2026-12-02T03:00:00"
        view = self.svc.job_runs()
        self.assertEqual(S.job_pill("media-check", view["media-check"])[0], "old")
        self.assertIn("out of date</span>", S.render_logs(self.cfg["state_dir"], jobs=view))
        self.assertIn("jobs=self.service.mark_counted(self.service.job_runs())", _testenv.getsource(S.Handler))


class ProwlarrNotes(unittest.TestCase):
    """STATUS-8, STATUS-10, APPS-7"""

    def rep(self, *health):
        return {"at": "2026-12-22T12:00:00", "instances": {}, "prowlarr": {"health": list(health), "findings": []}}

    def test_an_update_that_is_out_is_a_note(self):
        h = {"source": "UpdateCheck", "type": "warning", "message": "New update is available: v9.9.9"}
        rep = self.rep(h)
        row = S.prowlarr_display_rows(rep["prowlarr"])[0]
        self.assertEqual((row["sev"], row["check"]), ("info", "an update is available"))
        self.assertNotIn("can't", row["means"])
        self.assertEqual(S._fleet_problems(rep, {}), [])
        bad = S.prowlarr_display_rows(self.rep(dict(h, type="error", message="Cannot install update"))["prowlarr"])[0]
        self.assertEqual((bad["sev"], bad["check"]), ("error", "an update can't be installed"))

    def test_the_filter_it_opens_on_says_what_it_hides(self):
        rep = self.rep({"source": "UpdateCheck", "type": "warning", "message": "New update is available: v9.9.9"},
                       {"source": "ProxyCheck", "type": "warning", "message": "no proxy"})
        h = S.render_fleet(rep)
        self.assertIn("1 note hidden: <a href='/apps?psev=all#prowlarr'>show it</a>", h)
        self.assertNotIn("v9.9.9", h)
        h = S.render_fleet(rep, view={"psev": "info"})
        self.assertIn("v9.9.9", h)
        self.assertNotIn("note hidden", h)

    def test_indexers_links_to_the_notes(self):
        c = {"off": 3, "nodef": 2, "low": []}
        for off_said in (False, True):
            self.assertIn("<a href='/apps?psev=info#prowlarr'>Apps</a>", S.indexers_lead_tail(c, off_said=off_said))


if __name__ == "__main__":
    unittest.main()
