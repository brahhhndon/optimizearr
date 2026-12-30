"""1.1.2, the Apply flow from the owner's live use of 1.1.1 (backlog 54, 58, 59, 61, 62, 65, 66): staging in place
refreshes the Changes count, the Apply confirm lists each profile line and says when nothing is staged, the audit
after an Apply reads only the libraries it changed, Changes says what still runs after it, a config check that
couldn't reach a library is amber with Check config again, and the update's step clears once a plan found nothing and
a check passed. Offline. Run: python3 -m unittest tests.test_1_1_2_apply_flow"""
import datetime
import gzip
import json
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
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402

ROOT = os.path.dirname(HERE)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class Base(C.ServiceBase):
    JOBS = {"verify": {"enabled": True}, "drift": {"enabled": True}, "fleet": {"enabled": True},
            "audit": {"enabled": True}, "scorecard": {"enabled": False}, "groups-report": {"enabled": False}}

    def setUp(self):
        super().setUp()
        self.svc = self.service(dict(self.JOBS))
        self.svc.svc["exec_prefix"] = ""
        self.args = {}
        run = self.runner.run

        def spy(name, args, log, should_abort=lambda: False):
            self.args[name] = list(args)
            return run(name, args, log, should_abort)
        self.runner.run = spy
        for n in list(self.svc.next):
            self.svc.next[n] = None            # nothing scheduled: only what a test queues runs
        self.runner.calls.clear()

    def tick_until(self, seconds, step=10):
        for _ in range(int(seconds // step)):
            self.clock.advance(seconds=step)
            self.svc.tick()


# ---------------------------------------------------------------- 61: the audit after an Apply, scoped
class ScopedAudit(Base):
    def test_only_the_libraries_the_apply_changed(self):
        jobs = self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        self.assertEqual(sorted(jobs), ["audit", "drift", "fleet"])
        self.tick_until(60)
        self.assertEqual(sorted(self.runner.calls), ["audit", "drift", "fleet"])
        a = self.args["audit"]
        self.assertEqual(a[a.index("audit"):], ["audit", "--only", "radarr", "--merge"])
        # drift and the Apps check still read every library
        self.assertNotIn("--only", self.args["drift"])
        self.assertNotIn("--only", self.args["fleet"])
        self.assertEqual(self.svc.run_scope, {})

    def test_unknown_changes_read_every_library(self):
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=None)
        self.tick_until(60)
        self.assertNotIn("--only", self.args["audit"])

    def test_a_full_check_already_due_stays_full(self):
        self.svc.recheck_after("post", S.APPLY_POST, delay=5)                    # every library
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        self.tick_until(60)
        self.assertNotIn("--only", self.args["audit"])

    def test_two_applies_join_their_libraries(self):
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["sonarr"])
        self.tick_until(60)
        a = self.args["audit"]
        self.assertEqual(a[a.index("audit"):], ["audit", "--only", "radarr", "sonarr", "--merge"])

    def test_a_full_request_after_a_scoped_one_wins(self):
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        self.svc.recheck_after("post", S.APPLY_POST, delay=5)
        self.tick_until(60)
        self.assertNotIn("--only", self.args["audit"])

    def test_the_scheduled_run_and_run_now_read_every_library(self):
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        self.clock.advance(seconds=10)
        self.svc._recheck_tick(self.clock())                 # queued with its scope, not run yet
        self.assertEqual(self.svc.run_scope.get("audit"), ["radarr"])
        self.svc.next["audit"] = self.clock()                # its schedule comes due meanwhile
        self.svc.tick()
        self.tick_until(60)
        self.assertNotIn("--only", self.args["audit"])
        # Run now on a queued scoped re-check reads every library too
        self.args.clear()
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        self.clock.advance(seconds=10)
        self.svc._recheck_tick(self.clock())
        self.svc.run_now("audit")
        self.tick_until(60)
        self.assertNotIn("--only", self.args["audit"])

    def test_run_apply_passes_the_plans_libraries(self):
        src = _testenv.getsource(S.Service.run_apply)
        self.assertIn("changed = plan_changed_libraries(self.plan_details())", src)
        self.assertIn('self.recheck_after("post", APPLY_POST, delay=5, only=changed)', src)
        # a staged config that adds, drops or re-modes a library reads every library
        self.assertIn("library_kinds(", src)
        # the config check right after Apply is not scoped: it runs as before
        self.assertIn('self._run_limited("verify", self.flags(self.config_path) + ["verify"])', src)

    def test_plan_changed_libraries(self):
        pd = {"libraries": [{"instance": "radarr", "changes": 3}, {"instance": "sonarr", "changes": 0}]}
        self.assertEqual(S.plan_changed_libraries(pd), ["radarr"])
        for bad in (None, {}, {"error": "x", "libraries": pd["libraries"]}, {"libraries": []},
                    {"libraries": [{"changes": 2}]}, {"libraries": ["radarr"]}):
            self.assertIsNone(S.plan_changed_libraries(bad), bad)
        # 1.1.2 (R02-5): a readable plan that changes none: [] (the scoped audit after Apply is skipped)
        self.assertEqual(S.plan_changed_libraries({"libraries": [{"instance": "sonarr", "changes": 0}]}), [])

    def test_library_kinds(self):
        p = os.path.join(self.tmp, "k.json")
        C.I.wjson(p, {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}})
        a = S.library_kinds(p)
        C.I.wjson(p, {"instances": {"radarr": {"app": "radarr", "mode": "protect"}}})
        self.assertNotEqual(a, S.library_kinds(p))
        C.I.wjson(p, {"instances": {"radarr": {"app": "radarr", "mode": "tiered", "score_overrides": {"x": 1}}}})
        self.assertEqual(a, S.library_kinds(p))               # a score override doesn't widen the audit
        self.assertIsNone(S.library_kinds(os.path.join(self.tmp, "missing.json")))


class AuditMerge(RV.Base):
    def snap(self):
        with gzip.open(os.path.join(self.model.state_dir, "snapshot-files.json.gz"), "rt") as fh:
            return json.load(fh)["instances"]

    def mism(self):
        with open(os.path.join(self.model.state_dir, "mismatches.json")) as fh:
            return json.load(fh)["instances"]

    def test_merge_keeps_the_libraries_it_leaves_out(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        full = re.search(r"AUDIT: (\d+) mis-scored file\(s\) in (\d+) title\(s\)", out).groups()
        self.assertIn("sonarr", self.snap())
        self.assertIsInstance(self.mism()["sonarr"]["misscored"], int)
        before = self.snap()["sonarr"]
        rc, out = self.run_cmd(T.cmd_audit, only=["radarr"], merge=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.snap()["sonarr"], before)
        self.assertIn("radarr", self.snap())
        self.assertIn("sonarr", self.mism())
        self.assertRegex(out, r"kept from the last audit: [^)]*\bsonarr\b")
        # the count says every library, as the full audit did
        self.assertEqual(re.search(r"AUDIT: (\d+) mis-scored file\(s\) in (\d+) title\(s\)", out).groups(), full)

    def test_without_merge_only_is_as_before(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_audit, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("sonarr", self.snap())

    def test_the_cli_has_the_flag(self):
        self.assertIn('"--merge"', read("arrtool_parts/cli.py"))


class LibraryDown(RV.Base):
    """a library that doesn't answer a report's run: its last results stay, dated, and the last line names it"""
    REPORTS = (("cmd_audit", "mismatches.json", {}), ("cmd_import_check", "import-check.json", {"days": 0}),
               ("cmd_group_audit", "group-audit.json", {}), ("cmd_hdr_audit", "hdr-audit.json", {}),
               ("cmd_upgrade_report", "upgrades.json", {"days": 30, "loop_min": 3}),
               ("cmd_blocklist_report", "blocklist-report.json", {"days": 30}))

    def rep(self, fname):
        with open(os.path.join(self.model.state_dir, fname)) as fh:
            return json.load(fh)

    def down(self, *names):
        """the arr stops answering: connect() leaves it out and names it, as the real one does"""
        real = T.connect
        for n in names:
            self.clients.pop(n)

        def connect(model, only=None, **kw):
            out = real(model, only, **kw)
            model.unreachable = [n for n in names if not only or n in only]
            return out
        T.connect = connect

    def test_the_last_results_stay_with_their_own_time(self):
        for cmd, fname, kw in self.REPORTS:
            self.run_cmd(getattr(T, cmd), **kw)
        was = {f: self.rep(f) for _, f, _ in self.REPORTS}
        self.down("radarr")
        for again in (1, 2):                     # a second night down keeps the first time
            for cmd, fname, kw in self.REPORTS:
                with self.subTest(cmd=cmd, again=again):
                    _, out = self.run_cmd(getattr(T, cmd), **kw)
                    self.assertIn("1 library not read (radarr)", out.strip().splitlines()[-1])
                    got = self.rep(fname)["instances"]
                    if cmd == "cmd_hdr_audit":           # no 2160p file in these libraries: nothing to keep
                        self.assertEqual((got, was[fname]["instances"]), ({}, {}))
                        continue
                    self.assertEqual({k: v for k, v in got["radarr"].items() if k not in ("kept_at", "not_read")},
                                     was[fname]["instances"]["radarr"])
                    self.assertEqual(got["radarr"]["kept_at"], was[fname]["at"])
                    self.assertTrue(got["radarr"]["not_read"])
                    self.assertNotIn("not_read", got["sonarr"])

    def test_the_audits_file_list_stays_too(self):
        self.run_cmd(T.cmd_audit)
        with gzip.open(os.path.join(self.model.state_dir, "snapshot-files.json.gz"), "rt") as fh:
            was = json.load(fh)["instances"]["radarr"]["files"]
        self.assertTrue(was)
        self.down("radarr")
        self.run_cmd(T.cmd_audit)
        with gzip.open(os.path.join(self.model.state_dir, "snapshot-files.json.gz"), "rt") as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["files"], was)

    def test_groups_report_keeps_the_grabs_and_the_groups(self):
        t = T.datetime.datetime.utcnow() - T.datetime.timedelta(days=1)
        self.radarr.history = [{"eventType": "grabbed", "movieId": 1, "date": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                "sourceTitle": "Fast.Five.2011.1080p.BluRay.x265-MADEUPGRP",
                                "data": {"releaseGroup": "MADEUPGRP"}, "movie": {"title": "Fast Five"}}]
        self.run_cmd(T.cmd_groups_report, days=30)
        was = self.rep("groups-report.json")["groups"]
        self.assertEqual([g["group"] for g in was], ["MADEUPGRP"])
        self.down("radarr")
        _, out = self.run_cmd(T.cmd_groups_report, days=30)
        self.assertIn("1 library not read (radarr)", out.strip().splitlines()[-1])
        self.assertEqual([g["group"] for g in self.rep("groups-report.json")["groups"]], ["MADEUPGRP"])
        with gzip.open(os.path.join(self.model.state_dir, "snapshot-grabs.json.gz"), "rt") as fh:
            self.assertTrue(json.load(fh)["instances"]["radarr"]["grabs"])

    def test_no_library_answers(self):
        for cmd, fname, kw in self.REPORTS:
            self.run_cmd(getattr(T, cmd), **kw)
        was = {f: self.rep(f) for _, f, _ in self.REPORTS}
        self.down("radarr", "sonarr", "radarr-archive")
        for cmd, fname, kw in self.REPORTS:
            with self.subTest(cmd=cmd):
                with self.assertRaisesRegex(T.Abort, "no library answered"):
                    self.run_cmd(getattr(T, cmd), **kw)
                self.assertEqual(self.rep(fname), was[fname])

    def test_titles_already_reported_are_not_new_when_it_is_back(self):
        h = []
        for i, sc in enumerate((900, 500)):
            t = T.datetime.datetime.utcnow() - T.datetime.timedelta(days=3 - i)
            h.append({"eventType": "movieFileDeleted", "movieId": 1, "sourceTitle": f"/m/a{i}.mkv", "movie": {"title": "A"},
                      "date": (t - T.datetime.timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "customFormatScore": sc + 300, "data": {"reason": "Upgrade"}})
            h.append({"eventType": "downloadFolderImported", "movieId": 1, "sourceTitle": f"A.2011.1080p.x265-G{i}",
                      "date": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "customFormatScore": sc, "movie": {"title": "A"}})
        self.radarr.history = h
        kw = {"days": 30, "loop_min": 3}
        self.run_cmd(T.cmd_upgrade_report, **kw)
        self.assertGreater(self.rep("upgrades.json")["new_flags"], 0)
        keep = dict(self.clients)
        self.down("radarr")
        self.run_cmd(T.cmd_upgrade_report, **kw)
        self.clients.update(keep)
        self.down()
        self.run_cmd(T.cmd_upgrade_report, **kw)
        self.assertEqual(self.rep("upgrades.json")["new_flags"], 0)


# ---------------------------------------------------------------- 65: a check that couldn't reach a library
DOWN = ["  [ok  ] Some.Title.2020.1080p.BluRay.x265-QxR", "", "12 parser checks, 1 failures, 0 inconclusive",
        "  FAIL  radarr: configured but not reachable",
        "VERIFY FAILED - the sweep is locked. Why: radarr: configured but not reachable"]


class VerifyDown(unittest.TestCase):
    def test_only_unreachable(self):
        self.assertEqual(S.verify_unreachable_only(1, DOWN), ["radarr"])
        self.assertEqual(S.verify_unreachable_only(0, DOWN), [])
        other = DOWN[:4] + ["  FAIL  sonarr: Some.Title.2020.1080p.WEB-DL.x265-X"] + DOWN[4:]
        self.assertEqual(S.verify_unreachable_only(1, other), [])
        self.assertEqual(S.verify_unreachable_only(1, DOWN[:4] + ["  ??    radarr: inconclusive"] + DOWN[4:]), [])
        self.assertEqual(S.verify_unreachable_only(1, DOWN[3:4]), [])           # no summary: can't be told
        self.assertEqual(S.verify_unreachable_only(124, ["TIMED OUT: verify ran past its limit"]), [])

    def ap(self, **kw):
        return dict({"at": "2026-12-20T21:54:00", "rc": 0, "summary": "APPLY OK", "verify_rc": 1,
                     "verify_summary": "VERIFY FAILED - the sweep is locked. Why: radarr: configured but not reachable",
                     "verify_down": ["radarr"],
                     "verify_job": {"run_now": True, "passed": "2026-12-20T03:00:00"}}, **kw)

    def test_amber_applied_with_check_again(self):
        h = S.render_apply_state(self.ap())
        self.assertIn("<span class='pill p-ok'>applied</span>", h)
        self.assertNotIn("p-bad", h)
        self.assertNotIn(">failed<", h)
        self.assertIn("Applied; the config check couldn't reach radarr (not responding).", h)
        self.assertIn("class=sc-warn", h)
        self.assertIn("Check config again", h)
        self.assertIn("name='job' value='verify'", h.replace('"', "'"))

    def test_other_check_failure_is_still_failed_but_applied(self):
        h = S.render_apply_state(self.ap(verify_down=[], verify_summary="VERIFY FAILED - the sweep is locked. Why: "
                                                                       "sonarr: 1 test release"))
        self.assertIn("<span class='pill p-ok'>applied</span>", h)
        self.assertIn("The config check <span class='pill p-bad'>failed</span>", h)
        self.assertIn("Check config again", h)

    def test_checked_again_since(self):
        h = S.render_apply_state(self.ap(verify_job={"run_now": True, "passed": "2026-12-20T22:10:00"}))
        self.assertIn("The config check <span class='pill p-ok'>passed</span> when it ran again", h)
        self.assertNotIn("couldn't reach", h)
        self.assertNotIn("Check config again", h)

    KEPT = ("APPLY OK: invariants hold, and a re-plan only deletes 'Old one' (radarr), which the app kept. Next: take it off the "
            "library's delete_profiles")

    def test_a_kept_profile_is_not_nothing_left_to_change(self):
        """1.2.8: Changes has its own table for the Apply's last line, and the plain APPLY OK matched this one"""
        plain = "APPLY OK: invariants hold and a re-plan is empty. Next: python3 arrtool.py verify"
        self.assertIn("a fresh plan finds nothing left to change", S.apply_words(plain))
        self.assertIn("has two parts", S.apply_words("APPLY OK (part 1 of 2: radarr): invariants hold."))
        said = S.apply_words(self.KEPT)
        self.assertIn("the app didn't delete 'Old one' (radarr). Until you take it off the library's delete_profiles in the config file", said)
        self.assertNotIn("nothing left to change", said)
        for summary, words, never in ((plain, "Every change was made and read back.", "nothing left to change"),
                                      (self.KEPT, "didn&#x27;t delete", "nothing left to change")):
            h = S.render_apply_state(self.ap(summary=summary, verify_rc=0, verify_down=None), updated="Optimizearr was updated since.")
            self.assertIn(words, h)
            self.assertNotIn(never, h)

    def test_a_failed_write_is_still_red(self):
        h = S.render_apply_state(self.ap(rc=1, summary="APPLY FAILED: radarr: PUT /customformat/3 HTTP 500",
                                         verify_rc=None, verify_down=None))
        self.assertIn("p-bad", h)

    def test_run_apply_keeps_the_libraries_down(self):
        src = _testenv.getsource(S.Service.run_apply)
        self.assertIn("verify_unreachable_only(vrc, vlines)", src)
        self.assertIn('res["verify_down"] = down', src)


# ---------------------------------------------------------------- 58/59: the Apply confirm
class ApplyConfirm(unittest.TestCase):
    OPS = {"profile_update": [{"id": 1, "name": "1080p", "changes": ["x265 MeGusta: 650 -> 3400",
                                                                    "minUpgradeFormatScore: 1 -> 100"]}]}

    def pd(self, n=1):
        lines = S.plan_profile_lines(self.OPS) * n
        return {"libraries": [{"instance": "sonarr-bravo", "changes": len(lines), "profile_lines": lines,
                               "summary": {"profiles": 1}}]}

    def test_each_profile_line(self):
        self.assertEqual(S.plan_profile_lines(self.OPS), [["1080p", "x265 MeGusta: 650 -> 3400"],
                                                         ["1080p", "minUpgradeFormatScore: 1 -> 100"]])
        h = S.apply_confirm_text({"plan": ""}, self.pd(), {}, staged=[{"kind": "decision", "key": "x"}])
        self.assertIn("<b>sonarr-bravo</b>", h)
        self.assertIn("<li>1080p: x265 MeGusta: 650 → 3400</li>", h)

    def test_a_delay_profile_is_named(self):
        """1.1.10: the confirm said "1 other change" where the plan's table said "1 delay profile\""""
        pd = {"libraries": [{"instance": "a", "changes": 3, "summary": {"profiles": 2, "other": 1}, "other_words": ["1 delay profile"]}]}
        h = S.apply_confirm_text({"plan": ""}, pd, {})
        self.assertIn("2 profiles changed, also changed: 1 delay profile", h)
        self.assertNotIn("other change", h)

    def test_capped_rest_in_details(self):
        h = S.apply_confirm_profile_lines(self.pd(10)["libraries"])
        self.assertEqual(h.count("<li>"), 20)
        self.assertIn(f"Details: {20 - S.APPLY_PROFILE_LINES_CAP} more profile lines", h)
        self.assertLess(h.index("<li>"), h.index("<details"))
        self.assertEqual(S.apply_confirm_profile_lines([{"instance": "x", "profile_lines": []}]), "")

    def test_escaped(self):
        h = S.apply_confirm_profile_lines([{"instance": "<x>", "profile_lines": [["<p>", "<b> -> 1"]]}])
        self.assertNotIn("<x>", h)
        self.assertIn("&lt;p&gt;", h)

    def test_nothing_staged(self):
        h = S.apply_confirm_text({"plan": ""}, self.pd(), {})
        self.assertIn("No staged changes: this plan makes the libraries match your saved config.", h)
        self.assertNotIn("holds every staged change", h)
        h = S.apply_confirm_text({"plan": ""}, {"libraries": [{"instance": "a", "changes": 0}]}, {})
        self.assertIn("No staged changes, and the plan finds nothing to change", h)
        h = S.apply_confirm_text({"plan": ""}, self.pd(), {}, staged=[{"kind": "decision", "key": "x"}])
        self.assertIn("holds every staged change", h)

    def test_plan_details_carry_the_lines(self):
        self.assertIn('"profile_lines": plan_profile_lines(inst["ops"])', _testenv.getsource(S.Service.plan_details))


# ---------------------------------------------------------------- 62: what still runs after an Apply
class StillRunning(Base):
    def test_named_in_order_with_the_libraries(self):
        self.svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        rows = self.svc.after_activity()
        self.assertEqual([r["job"] for r in rows], ["drift", "audit", "fleet"])
        self.assertEqual({r["state"] for r in rows}, {"due"})
        self.assertEqual(next(r for r in rows if r["job"] == "audit")["only"], ["radarr"])
        self.svc.queue[:] = ["audit"]
        self.svc.running = "drift"
        self.svc.running_at = self.clock()
        rows = self.svc.after_activity()
        self.assertEqual([(r["job"], r["state"]) for r in rows][:2], [("drift", "running"), ("audit", "queued")])
        self.svc.simulate_running, self.svc.simulate_started = True, self.clock()
        self.assertEqual(self.svc.after_activity()[-1]["label"], "the Estimate")
        h = S.after_activity_html(self.svc.after_activity())
        self.assertIn("Still running after the Apply", h)
        self.assertIn("Edits in Radarr or Sonarr", h)
        self.assertIn("(running, started", h)
        self.assertIn("the Estimate", h)
        self.assertEqual(S.after_activity_html([]), "")
        self.svc.simulate_running = False

    def test_only_soon_after(self):
        self.svc.apply_result = {"at": S.iso(self.clock() - datetime.timedelta(hours=3)), "rc": 0, "verify_rc": 0}
        self.svc.queue[:] = ["audit"]
        self.assertEqual(self.svc.after_activity(), [])

    def test_on_changes(self):
        self.svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.svc.recheck_after("post", S.APPLY_POST, delay=5, only=["radarr"])
        cs = self.svc.changes_status()
        self.assertTrue(cs["after"])
        h = S.render_changes(cs, {})
        self.assertIn("Still running after the Apply", h)
        self.assertIn("Library audit of radarr", h)
        # the Estimate's end shows: the pulse's state moves with it
        a = self.svc.pulse_state()
        self.svc.simulate_running = True
        self.assertNotEqual(a, self.svc.pulse_state())
        self.svc.simulate_running = False


# ---------------------------------------------------------------- 66: the update's step clears
class UpdateStep(Base):
    def test_a_plan_with_nothing_and_a_passing_check_clear_it(self):
        svc = self.svc
        svc.ver_changed_at = S.iso(self.clock())
        self.assertTrue(svc.after_update()["plan"])
        self.assertIn("so run plan, then Apply if it finds changes", svc.changes_badge()[2])
        self.clock.advance(minutes=5)
        svc.plan_result = {"at": S.iso(self.clock()), "rc": 0, "file": "p.json", "edits": []}
        svc.plan_nothing_left = lambda: True
        self.assertTrue(svc.after_update()["plan"])                 # no check passed since the update yet
        svc.jobs["verify"] = {"last": S.iso(self.clock()), "rc": 0, "passed": S.iso(self.clock())}
        self.assertFalse((svc.after_update() or {}).get("plan"))
        cb = svc.changes_badge()
        self.assertFalse(cb and "updated to" in cb[2])

    def test_a_plan_with_changes_keeps_it(self):
        svc = self.svc
        svc.ver_changed_at = S.iso(self.clock())
        self.clock.advance(minutes=5)
        svc.plan_result = {"at": S.iso(self.clock()), "rc": 0, "file": "p.json", "edits": []}
        svc.jobs["verify"] = {"last": S.iso(self.clock()), "rc": 0, "passed": S.iso(self.clock())}
        svc.plan_nothing_left = lambda: False
        self.assertTrue(svc.after_update()["plan"])

    def test_a_check_before_the_update_does_not_count(self):
        svc = self.svc
        svc.jobs["verify"] = {"last": S.iso(self.clock()), "rc": 0, "passed": S.iso(self.clock())}
        self.clock.advance(minutes=5)
        svc.ver_changed_at = S.iso(self.clock())
        self.clock.advance(minutes=5)
        svc.plan_result = {"at": S.iso(self.clock()), "rc": 0, "file": "p.json", "edits": []}
        svc.plan_nothing_left = lambda: True
        self.assertTrue(svc.after_update()["plan"])


class Killed(BaseException):
    """the process ended there"""


class ThatPlanOnlyReads(RV.Base):
    def test_no_write_in_the_request_log(self):
        self.plan()
        self.assertEqual([m.writes for m in (self.radarr, self.sonarr, self.disney)], [[], [], []])


class TheUpdatesOwnPlan(C.ServiceBase):
    """1.2.3: after an update the service makes one plan by itself, once, after the update's own checks. It only reads"""
    JOBS = {n: {"enabled": n in ("verify", "drift")} for n in S.RUN_NOW}

    def updated(self, edits=(), lines=("0 change(s) planned",), rcs=None, sweep=False, **cfg):
        """a first start of this version over an older one's state"""
        self.cfg.update(cfg)
        self.service(dict(self.JOBS, sweep={"enabled": sweep}), rcs)             # writes the config, makes the folder
        self.runner.lines = {"plan": list(lines)}
        self.args, run = {}, self.runner.run

        def spy(name, args, log, should_abort=lambda: False):
            self.args.setdefault(name, []).append(list(args))
            return run(name, args, log, should_abort)
        self.runner.run = spy
        old = {"last": "2026-12-01T03:00:00", "rc": 0, "summary": "x", "ver": "1.0.0"}
        with open(os.path.join(self.cfg["state_dir"], "service.json"), "w") as fh:
            json.dump({"tool_version": "1.0.0", "jobs": {"verify": old, "drift": old}}, fh)
        return self.start(edits)

    def start(self, edits=()):
        self.svc = S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)
        for n in self.svc.next:
            self.svc.next[n] = None                    # nothing by schedule: only what the update queues
        self.svc.pending_edits = lambda: list(edits)
        self.svc.compute_simulate_later = lambda: None
        return self.svc

    def run_for(self, minutes, svc=None):
        for _ in range(int(minutes * 6)):
            self.clock.advance(seconds=10)
            (svc or self.svc).tick()

    def plans(self):
        return self.runner.calls.count("plan")

    def test_one_plan_after_the_updates_checks_and_nothing_writes(self):
        svc = self.updated()
        svc.plan_nothing_left = lambda: True
        self.assertIn("a plan runs by itself soon. It only reads. Nothing to press yet", svc.changes_badge()[2])
        h = S.after_update_html(svc.after_update())                              # S15-5: the notice doesn't ask for it too
        self.assertIn("A plan runs by itself after these checks. It only reads. Nothing to press yet.", h)
        self.assertNotIn("Run plan and Apply", h)
        self.run_for(30)
        self.assertEqual(sorted(self.runner.calls[:-1]), ["drift", "verify"])
        self.assertEqual(self.runner.calls[-1], "plan")                          # once, and last
        self.assertEqual(self.args["plan"][0][-1], "plan")                       # no --apply, no other word
        self.assertFalse([a for lst in self.args.values() for a in lst if "--apply" in a or "apply" in a])
        self.assertFalse((svc.after_update() or {}).get("plan"))                 # nothing to change: the step is gone
        self.assertIsNone(svc.changes_badge())
        self.start().plan_nothing_left = lambda: True                            # a restart, later: not again
        self.run_for(10)
        self.assertEqual(self.plans(), 1)

    def test_changes_are_counted_in_the_badge_and_the_notice(self):
        svc = self.updated(lines=["12 change(s) planned"])
        self.run_for(10)
        n, tone, words, href = svc.changes_badge()
        self.assertEqual((n, tone, href), (12, "warn", "/changes"))
        self.assertEqual(words, f"12 changes in the plan made since the update to {T.VERSION}: read the plan, then Apply")
        h = S.after_update_html(svc.after_update())
        self.assertIn("The plan made since this update holds 12 changes. Read the plan, then Apply.", h)
        self.assertNotIn("Run plan and Apply", h)
        self.assertNotIn("apply", self.runner.calls)
        svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}  # applied since: the old words again
        self.clock.advance(minutes=5)
        svc.plan_result = dict(svc.plan_result, at=S.iso(self.clock()))
        self.assertIn("planned, not applied yet", svc.changes_badge()[2])

    def test_staged_changes_are_in_that_plan(self):
        edits = [{"kind": "decision", "key": "x", "enabled": True}]
        svc = self.updated(edits, ["3 change(s) planned"])
        svc._refresh_pending = lambda e: None
        self.run_for(10)
        self.assertEqual((self.plans(), svc.plan_result["edits"]), (1, edits))
        self.assertIn("holds 3 changes, with the ones you staged. Read", S.after_update_html(svc.after_update()))

    def test_a_save_that_waits_for_apply_does_not_hold_the_plan(self):
        """S2-1: with something staged, a save's config check waits until the Apply, so the plan can't wait for it. What
        is staged stays staged, as it was"""
        edits = [{"kind": "decision", "key": "x", "enabled": True}]
        svc = self.updated(edits, ["3 change(s) planned"])
        svc._refresh_pending = lambda e: None
        svc.verify_wanted = self.clock()
        with open(self.cpath, encoding="utf-8") as fh:
            before = fh.read()
        self.run_for(30)
        self.assertEqual((self.plans(), svc.plan_result["edits"], svc.pending_edits()), (1, edits, edits))
        self.assertNotIn("apply", self.runner.calls)
        with open(self.cpath, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)

    def test_only_a_check_due_soon_holds_the_plan(self):
        """S15-3: a check that is due much later doesn't hold it; one due within minutes goes first"""
        for ahead, plans in ((40, 1), (4, 0)):
            with self.subTest(ahead=ahead):
                svc = self.updated()
                svc.plan_nothing_left = lambda: True
                self.clock.advance(seconds=S.UPDATE_STAGGER)
                svc.recheck_due = {"audit": self.clock() + datetime.timedelta(minutes=ahead)}
                self.runner.calls.clear()
                svc.queue.clear()
                svc._update_plan_tick(self.clock())
                self.assertEqual(svc.queue.count("plan"), plans)

    def test_no_plan_is_promised_while_the_upgrade_search_runs(self):
        svc = self.updated()
        self.assertIn("a plan runs by itself soon", svc.changes_badge()[2])
        svc.sweep_alive = lambda: True                                           # the plan waits for it, maybe for days
        self.assertIn("so run plan, then Apply if it finds changes", svc.changes_badge()[2])
        self.assertIn("Run plan and Apply so", S.after_update_html(svc.after_update()))
        svc.sweep_alive = lambda: False
        self.assertIn("a plan runs by itself soon", svc.changes_badge()[2])

    def test_a_plan_that_fails_leaves_todays_step(self):
        svc = self.updated(lines=["STOP: radarr doesn't answer"], rcs={"plan": 1})
        self.run_for(30)
        self.assertEqual(self.plans(), 1)                                        # not tried again and again
        self.assertIn("so run plan, then Apply if it finds changes", svc.changes_badge()[2])
        self.assertIn("Run plan and Apply so", S.after_update_html(svc.after_update()))

    def test_your_own_plan_counts(self):
        svc = self.updated()
        svc.queue_plan()
        self.run_for(20)
        self.assertEqual(self.plans(), 1)

    def test_a_restart_before_it(self):
        self.updated()
        self.svc.tick()
        self.svc.save()
        self.assertEqual(self.plans(), 0)
        self.start()
        self.run_for(20)
        self.assertEqual(self.plans(), 1)

    def test_a_kill_during_it_gives_it_one_more_try_and_no_more(self):
        self.updated()
        run = self.runner.run

        def dies(name, *a, **k):
            if name == "plan":
                self.runner.calls.append("plan")
                raise Killed
            return run(name, *a, **k)
        self.runner.run = dies
        for begun in (1, 2):
            with self.assertRaises(Killed):
                self.run_for(20)
            self.assertEqual(self.plans(), begun)
            self.start()
        self.run_for(20)
        self.assertEqual(self.plans(), 2)
        self.assertIn("so run plan", self.svc.changes_badge()[2])                # today's step stays

    def test_never_in_safe_mode_nor_without_a_managed_library(self):
        svc = self.updated()
        svc.safe_mode = "a config that can't be read"
        svc.recheck_due.clear()                                                  # nothing else holds it
        with svc.lock:
            for _ in range(30):
                self.clock.advance(minutes=1)
                svc._update_plan_tick(self.clock())
        self.assertEqual((svc.queue, svc.update_plan), ([], {"tries": 0}))       # kept for a start that can read it
        self.runner.calls.clear()
        self.updated(instances={n: dict(i, mode="protect") for n, i in self.cfg["instances"].items()})
        self.run_for(20)
        self.assertEqual(self.plans(), 0)

    def test_not_beside_an_apply_a_restore_a_job_or_the_search(self):
        svc = self.updated()
        svc.recheck_due.clear()
        self.clock.advance(minutes=5)
        idle = lambda: (setattr(svc, "running", None), svc.queue.clear())        # noqa: E731
        for busy in ("apply", "page-write", "audit"):
            for put in (lambda: setattr(svc, "running", busy), lambda: svc.queue.append(busy)):
                idle()
                put()
                svc._update_plan_tick(self.clock())
                self.assertNotIn("plan", svc.queue, busy)
        idle()
        svc.sweep["proc"] = C.FakeProc()                                         # a search that runs
        svc._update_plan_tick(self.clock())
        self.assertEqual(svc.queue, [])
        svc.sweep["proc"] = None
        svc._update_plan_tick(self.clock())
        self.assertEqual(svc.queue, ["plan"])

    def test_the_search_starts_after_it_or_an_hour_after_the_update(self):
        svc = self.updated(sweep=True)
        svc._sweep_stale_hold = lambda now: ()
        self.run_for(10)
        self.assertEqual((self.plans(), len(self.runner.spawned)), (1, 1))
        self.assertEqual([alive for n, alive in self.runner.during if n == "plan"], [False])
        self.runner.calls.clear()
        self.runner.spawned.clear()
        svc = self.updated(sweep=True)
        svc._sweep_stale_hold = lambda now: ()
        svc._update_plan_tick = lambda now: None                                 # something keeps it waiting
        self.run_for(55)
        self.assertEqual(self.runner.spawned, [])
        self.assertIn("the plan after the update runs first", svc.sweep["reason"])
        self.run_for(10)
        self.assertEqual(len(self.runner.spawned), 1)

    def clock_back(self, off, minutes, plan=0):
        """an update with the clock 30 days ahead; `minutes` later it is right again (off: the service was off then)"""
        self.clock.advance(days=30)
        svc = self.updated(sweep=True)
        for k, t in (("plan_result", plan), ("apply_result", plan + 5)):                 # from before the update, ahead too
            setattr(svc, k, {"at": S.iso(self.clock() - datetime.timedelta(minutes=60 - t)), "rc": 0, "verify_rc": 0,
                             "plan": S.iso(self.clock() - datetime.timedelta(minutes=60 - plan))})
        svc._sweep_stale_hold = lambda now: ()
        svc.queue_after_update()
        self.run_for(minutes)
        self.assertEqual((self.plans(), self.runner.spawned), (0, []))
        if off:
            svc.save()
            svc._recheck_save()
            svc = self.start()
            svc._sweep_stale_hold = lambda now: ()
        self.clock.advance(days=-30)
        return svc

    def test_a_clock_that_was_ahead_at_the_update(self):
        """1.2.3 review: the checks, the plan and the search don't wait for it to come round again"""
        for off in (False, True):
            with self.subTest(off=off):
                svc = self.clock_back(off, 0.5)
                self.run_for(1)
                vc, now = S.parse_iso(svc.ver_changed_at), self.clock()
                self.assertTrue(now - datetime.timedelta(minutes=3) <= vc <= now, vc)
                pl, ap = S.parse_iso(svc.plan_result["at"]), S.parse_iso(svc.apply_result["at"])
                self.assertTrue(pl < ap < vc)                                        # their order is kept
                self.assertEqual(svc.apply_result["plan"], svc.plan_result["at"])
                self.assertTrue(svc.after_update()["plan"])                          # and no Apply since the update
                self.run_for(20)
                self.assertEqual(sorted(set(self.runner.calls)), ["drift", "plan", "verify"])
                self.assertEqual((self.plans(), len(self.runner.spawned)), (1, 1))

    def test_a_plan_by_hand_frees_the_search_after_the_clock_went_back(self):
        svc = self.clock_back(False, 0.5)
        svc._update_plan_tick = lambda now: None                                     # the service's own never comes
        self.run_for(5)
        self.assertEqual(self.runner.spawned, [])
        svc.queue_plan()
        self.run_for(2)
        self.assertEqual((self.plans(), len(self.runner.spawned)), (1, 1))

    def test_the_wait_for_the_plan_is_no_safety_check(self):
        svc = self.updated(sweep=True)
        svc._sweep_stale_hold = lambda now: ()
        self.run_for(0.5)
        self.assertEqual(svc.sweep["reason"], S.SWEEP_PLAN_FIRST)
        word, said, _d = S.sweep_reason_words("waiting", svc.sweep["reason"])
        self.assertIn(word, S.SWEEP_NORMAL_WAITS)
        self.assertIn(word, S.SWEEP_STATE_WORDS)
        self.assertNotIn("safety check", said)

    def test_a_clock_back_never_puts_what_is_older_after_the_update(self):
        """1.2.3 recheck: the hour when summer time ends. An Apply, a plan and a config check from before the update stay
        before it, wherever each one stands, and what came after it stays after it"""
        t0, mins = self.clock(), lambda m: datetime.timedelta(minutes=m)
        for off in (False, True):
            for before, after in (((-55, -50, -45), ()), ((-40, -35, -30), ()), ((-90, -40, -5), ()), ((-2, -90, -30), ()),
                                  ((-40, -50, 6), (2,)), ((3, 5, -20), (0, 1))):
                with self.subTest(off=off, before=before):
                    self.clock.t = t0
                    svc = self.updated()
                    svc.recheck_due.clear()
                    at = [S.iso(t0 + mins(m)) for m in before]
                    svc.plan_result, svc.apply_result = {"at": at[0], "rc": 0}, {"at": at[1], "rc": 0, "verify_rc": 0, "plan": at[0]}
                    svc.jobs["verify"] = {"last": at[2], "passed": at[2], "rc": 0}
                    svc.last_wall = None if off else t0 + mins(28)
                    self.clock.t = t0 + mins(28 - 60)
                    svc.jobs_wait_setup = lambda: True                              # nothing else runs in this tick
                    svc.tick()
                    vc = svc.ver_changed_at
                    got = [svc.plan_result["at"], svc.apply_result["at"], svc.jobs["verify"]["passed"]]
                    self.assertEqual([i for i, x in enumerate(got) if x >= vc], list(after), (got, vc))
                    self.assertEqual(sorted(range(3), key=got.__getitem__), sorted(range(3), key=at.__getitem__))
                    self.assertEqual((svc.apply_result["plan"], svc.jobs["verify"]["last"]), (got[0], got[2]))
                    self.assertLessEqual(max(got + [vc]), S.iso(self.clock() + datetime.timedelta(seconds=4)))
                    self.assertEqual(bool((svc.after_update() or {}).get("plan")), 1 not in after)

    def test_a_long_wait_for_room_or_a_limit_is_no_safety_check(self):
        svc = self.updated(sweep=True)
        svc._sweep_stale_hold = lambda now: ()
        self.run_for(10)
        said = []
        svc.alert = lambda key, msg, **k: said.append((key, msg))
        for why, word in (("room for 40 searches at once, 90 searches in the last 24 h (limit 100), for sonarr Made Up S01",
                           "making room"), ("100 searches in the last 24 h (limit 100)", "limit reached"), ("mover is running", None)):
            svc.on_sweep_line(f"  12-27 01:00 waiting: {why}")
            for hours, n in ((13, 0 if word else 1), (34, 0 if word else 1), (2, 1)):       # 13, 47 and 49 hours
                said.clear()
                self.clock.advance(hours=hours)
                svc._sweep_poll(self.clock())
                self.assertEqual(len(said), n, (why, hours))
            self.assertEqual(said[0][0], f"sweep waiting: {word or 'mover'}")
            self.assertEqual("safety check" in said[0][1], word is None, said)
            self.assertEqual("Status → Check config ends it after 15 minutes." in said[0][1], word is not None, said)
            self.assertEqual(S.alert_fix(said[0][0])[1], "/system/logs?job=sweep" if word else "/search#safety")
            self.assertNotIn("Stop upgrade search", said[0][1])                          # a hung one never reads that file
        svc.on_sweep_line("  12-27 03:00 searched [x264]: radarr Made Up 7")             # a search starts that clock again
        svc.on_sweep_line("  12-27 03:01 waiting: 100 searches in the last 24 h (limit 100)")
        self.clock.advance(hours=47)
        said.clear()
        svc._sweep_poll(self.clock())
        self.assertEqual(said, [])

    def test_a_search_that_makes_room_is_started_once(self):
        """the wait for the update's plan and the search's own wait for a costly title: one start, no second plan
        beside it, and a clean end starts it again"""
        svc = self.updated(sweep=True)
        svc._sweep_stale_hold = lambda now: ()
        self.run_for(10)
        self.assertEqual((self.plans(), len(self.runner.spawned)), (1, 1))
        proc = svc.sweep["proc"]
        why = "room for 13 searches at once, 19 searches in the last hour (limit 20), for sonarr The Plan Cache S01"
        svc.on_sweep_line(f"  12-27 01:00 waiting: {why}")
        self.run_for(120)
        self.assertIs(svc.sweep["proc"], proc)
        self.assertEqual((self.plans(), len(self.runner.spawned)), (1, 1))
        self.assertEqual((svc.sweep["state"], svc.sweep["reason"], svc.sweep["wait_guard"]),
                         ("waiting", why, T.SWEEP_HOLD_GUARD))
        svc.on_sweep_line("  12-27 03:00 searched [x264]: radarr Made Up 7")
        self.assertEqual((svc.sweep["state"], svc.sweep["wait_guard"]), ("running", None))
        proc.rc = 0                                                              # it ends cleanly
        self.run_for(120)
        self.assertEqual((self.plans(), len(self.runner.spawned)), (1, 2))

    def test_no_update_no_plan(self):
        self.svc = self.service(dict(self.JOBS))
        self.runner.calls.clear()
        self.assertIsNone(self.svc.update_plan)
        self.run_for(20)
        self.assertEqual(self.plans(), 0)


# ---------------------------------------------------------------- 54: staging in place refreshes the count
class StagingInPlace(unittest.TestCase):
    def test_a_stage_asks_for_a_pulse_and_reloads_changes(self):
        src = read("ui/js/lib/dialog-inplace.mjs")
        self.assertIn("stagesChange(route)", src)
        self.assertIn('document.getElementById("staged") !== null', src)
        self.assertIn("pollNow(onChanges)", src)
        # before any early return of the answer's own handling (rank moves, bulk bars, Undo toasts)
        self.assertLess(src.index("pollNow(onChanges)"), src.index("!afterBulk(form, sent"))
        pulse = read("ui/js/lib/live-pulse.mjs")
        self.assertIn("export function pollNow(", pulse)
        self.assertIn("kick = (reload) =>", pulse)
        self.assertIn("export function stagesChange(", read("ui/js/lib/dialog-rules.mjs"))

    def test_the_staged_list_has_its_id(self):
        # the Changes page's staged list is what the script looks for
        self.assertIn('opening("staged", 1, st1', _testenv.getsource(S.render_changes))


if __name__ == "__main__":
    unittest.main()
