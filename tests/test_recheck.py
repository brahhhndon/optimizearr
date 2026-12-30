"""Re-check by itself after a fix or a save, after an Apply and after an update; the "Fixed just now" line; the
after-update notice and the Changes badge; the Run all buttons (1.0.7). Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime
import inspect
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
import test_container as C  # noqa: E402

SENTINELS = ("act", "section", "page-write")


def page_posts():
    """every POST path the page knows: the *_POST constants, the *_POSTS lists and the literal paths in _post"""
    posts = {v for k, v in vars(S).items() if k.endswith("_POST") and isinstance(v, str) and v.startswith("/")}
    for k, v in vars(S).items():
        if k.endswith("_POSTS") and isinstance(v, (tuple, list, set, frozenset)):
            posts |= {x for x in v if isinstance(x, str)}
    src = inspect.getsource(S.Handler._post)
    head = src[src.index("unknown = path not in ("):src.index("return self._send(404")]
    posts |= set(re.findall(r'"(/[a-z][a-z/-]*)"', head))
    return posts


def bg_kinds():
    """the slow buttons' kinds act_start runs (job_f = {"do": ...})"""
    return set(re.findall(r'job_f(?:, fn)? = \{"do": "([a-z-]+)"[,}]', _testenv.getsource(S.Handler)))


def sections():
    found = set(re.findall(r'sec == "([a-z_]+)"', inspect.getsource(S.config_mutation)))
    return set(S.SETTINGS_SECTION_TAB) | found | {"stop_checking", "stop_checking_undo"}


class Table(unittest.TestCase):
    """every page write gate and every Settings save names its re-check (or says why it has none)"""

    def check_entry(self, where, key, val, sentinels=()):
        self.assertIsInstance(val, tuple, f"{where} {key}")
        jobs, why = val
        if jobs in sentinels:
            return
        if jobs == S._BLOCK:
            return
        self.assertIsInstance(jobs, tuple, f"{where} {key}")
        for n in jobs:
            self.assertTrue(S.recheck_ok_job(n), f"{where} {key}: {n} is not a check that only reads Run now allows")
        if not jobs:
            self.assertTrue(isinstance(why, str) and len(why) > 8, f"{where} {key}: no re-check needs a reason")

    def test_every_post_has_an_entry(self):
        posts = page_posts()
        self.assertGreater(len(posts), 40)
        missing = sorted(p for p in posts if p not in S.RECHECK_POSTS)
        self.assertEqual(missing, [], "a page POST with no re-check entry: add it to RECHECK_POSTS")
        for p, v in S.RECHECK_POSTS.items():
            self.check_entry("post", p, v, SENTINELS)

    def test_every_button_has_an_entry(self):
        kinds = set(S.PAGE_ACTS) | bg_kinds()
        self.assertIn("relabel", kinds)
        self.assertIn("queue-bulk", kinds)
        self.assertEqual(sorted(k for k in kinds if k not in S.RECHECK_ACTS), [])
        for k, v in S.RECHECK_ACTS.items():
            self.check_entry("act", k, v)

    def test_every_save_and_card_has_an_entry(self):
        self.assertEqual(sorted(s for s in sections() if s not in S.RECHECK_SECTIONS), [])
        for k, v in S.RECHECK_SECTIONS.items():
            self.check_entry("section", k, v)
        self.assertEqual(sorted(b for b in S.INTEGRATION_EDITORS if b not in S.RECHECK_BLOCKS), [])
        for b, jobs in S.RECHECK_BLOCKS.items():
            self.assertTrue(all(S.recheck_ok_job(n) for n in jobs), b)
        for k, v in S.RECHECK_PAGE_WRITES.items():
            self.check_entry("page-write", k, v)

    def test_page_write_kinds_covered(self):
        kinds = set(re.findall(r'kind (?:==|in) \(?"(rename-[a-z]+|restore)"', _testenv.getsource(S.Service)))
        kinds |= set(re.findall(r'"(rename-[a-z]+)"', inspect.getsource(S.Service.page_write_refusal)))
        self.assertTrue(kinds)
        self.assertEqual(sorted(k for k in kinds if k not in S.RECHECK_PAGE_WRITES), [])

    def test_writers_never(self):
        writers = [n for n in S.JOB_ORDER if n not in S.RUN_NOW] + ["detect-deletions"]
        for kind, table in (("act", S.RECHECK_ACTS), ("section", S.RECHECK_SECTIONS), ("post", S.RECHECK_POSTS),
                            ("page-write", S.RECHECK_PAGE_WRITES)):
            for key in table:
                for block in [None] + list(S.RECHECK_BLOCKS):
                    for back in (None, "/fix?area=hdr", "/fix?area=torrents#x", "/fix?area=queue"):
                        got = S.recheck_jobs(kind, key, block=block, back=back)
                        self.assertFalse(set(got) & set(writers), (kind, key, got))

    def test_jobs_for_a_to_fix_button_add_its_area(self):
        self.assertEqual(S.recheck_jobs("act", "delete-file", back="/fix?area=hdr"),
                         ("audit", "storage-audit", "hdr-audit"))
        self.assertEqual(S.recheck_jobs("act", "delete-file", back="/fix?tab=problems"), ("audit", "storage-audit"))
        # a button with no re-check of its own gains none from where it was pressed
        self.assertEqual(S.recheck_jobs("act", "search", back="/fix?area=hdr"), ())
        self.assertEqual(S.recheck_jobs("section", "integration", block="qbit"), ("torrent-audit",))
        self.assertEqual(S.recheck_jobs("section", "integration", block="nope"), ())
        self.assertEqual(S.recheck_jobs("act", "not-a-button"), ())


class Base(C.ServiceBase):
    JOBS = {"verify": {"enabled": True}, "drift": {"enabled": True}, "fleet": {"enabled": True},
            "audit": {"enabled": True}, "scorecard": {"enabled": True}, "groups-report": {"enabled": False}}

    def setUp(self):
        super().setUp()
        self.svc = self.service(dict(self.JOBS))
        self.svc.svc["exec_prefix"] = ""
        self.quiet()

    def quiet(self):
        for n in list(self.svc.next):
            self.svc.next[n] = None            # nothing scheduled: only what a test queues runs
        self.runner.calls.clear()

    def tick_until(self, seconds, step=10):
        for _ in range(int(seconds // step)):
            self.clock.advance(seconds=step)
            self.svc.tick()


class AfterAFix(Base):
    def test_fix_queues_its_check_once_a_minute_later(self):
        got = self.svc.recheck_after("act", "delay-protocol", scope="radarr", item="7")
        self.assertEqual(got, ("fleet",))
        self.svc.recheck_after("act", "mm-propers", scope="radarr")        # a second press joins the first
        self.svc.tick()
        self.assertEqual(self.runner.calls, [])
        st = self.svc.fix_state("fleet", "radarr", "delay-protocol", "7")
        self.assertEqual(st["state"], "checking")
        self.assertIsNone(self.svc.fix_state("fleet", "radarr", "delay-protocol", "8"))   # another record
        self.assertIsNone(self.svc.fix_state("fleet", "sonarr", "delay-protocol", "7"))   # another library
        self.tick_until(70)
        self.assertEqual(self.runner.calls, ["fleet"])
        self.assertIn("fleet", self.svc.manual | {"fleet"})
        st = self.svc.fix_state("fleet", "radarr", "delay-protocol", "7")
        self.assertEqual(st["state"], "after")
        self.tick_until(200)
        self.assertEqual(self.runner.calls, ["fleet"])                      # once
        self.clock.advance(seconds=S.RECHECK_KEEP + 1)
        self.assertIsNone(self.svc.fix_state("fleet", "radarr", "delay-protocol", "7"))

    def test_already_queued_is_not_queued_twice(self):
        self.svc.queue.append("fleet")
        self.svc.recheck_after("act", "arr-retest", scope="radarr")
        self.clock.advance(seconds=61)
        self.svc.tick()                       # runs the queued one
        self.svc.tick()
        self.assertEqual(self.runner.calls, ["fleet"])

    def test_job_off_is_never_queued(self):
        self.svc.svc["jobs"]["fleet"] = {"enabled": False}
        self.assertEqual(self.svc.recheck_after("act", "mm-propers", scope="radarr"), ())
        self.tick_until(90)
        self.assertEqual(self.runner.calls, [])

    def test_state_file_survives_a_restart(self):
        self.svc.recheck_after("act", "indexer-priority", scope="prowlarr", item="12")
        with open(os.path.join(self.cfg["state_dir"], S.RECHECK_FILE)) as fh:
            d = json.load(fh)
        self.assertEqual(sorted(d["due"]), ["fleet", "scorecard"])
        self.assertEqual({e["item"] for e in d["fixes"]}, {"12"})
        self.assertNotIn("key", json.dumps(d).lower().replace("keep", ""))
        svc2 = S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)
        self.assertEqual(sorted(svc2.recheck_due), ["fleet", "scorecard"])
        self.assertEqual(svc2.fix_state("scorecard", "prowlarr", "indexer-priority", "12")["state"], "checking")

    def test_act_hooks_the_recheck(self):
        class R:
            returncode, stdout, stderr = 0, json.dumps({"ok": True, "message": "done"}) + "\n", ""
        self.svc.act_runner = lambda *a, **k: R()
        self.svc.act_args = lambda f: (["act", f["do"]], ("k", f["do"]))
        self.svc.act({"do": "mm-propers", "instance": "radarr", "back": "/apps"})
        self.assertIn("fleet", self.svc.recheck_due)
        self.svc.act({"do": "delete-file", "instance": "radarr", "item": "5", "back": "/fix?area=hdr",
                      "understood": "1"})
        self.assertIn("audit", self.svc.recheck_due)
        self.assertEqual(self.svc.fix_state("audit", "radarr", item="5")["state"], "checking")

    def test_a_bulk_press_marks_each_row_it_changed(self):
        # Apply to all's result names each library and button it changed: each Apps row says "Fixed just now"
        res = {"ok": False, "refs": [{"scope": "radarr", "do": "mm-propers", "item": None}]}
        self.svc.slow_recheck({"do": "apps-bulk"}, res)
        self.assertEqual(sorted(self.svc.recheck_due), ["fleet"])
        self.assertEqual(self.svc.fix_state("fleet", "radarr", "mm-propers")["state"], "checking")
        self.assertIsNone(self.svc.fix_state("fleet", "sonarr", "mm-propers"))
        # nothing changed and an error: nothing queued
        self.svc.recheck_due.clear()
        self.svc.slow_recheck({"do": "apps-bulk"}, {"ok": False, "refs": []})
        self.assertEqual(self.svc.recheck_due, {})

    def test_remux_label_rows_say_fixed_just_now(self):
        rid = "mislabeled-remux:radarr:41"
        refs = S.fix_row_refs([rid, "mislabeled-remux:radarr:99"],
                              {rid: {"library": "radarr", "files": [(41, "Bluray-1080p")], "ok": True},
                               "mislabeled-remux:radarr:99": {"library": "radarr", "files": [], "ok": False}})
        self.assertEqual(refs, [{"scope": "radarr", "row": rid}])
        self.svc.slow_recheck({"do": "remuxlabel", "refs": refs}, {"ok": True, "message": "done"})
        self.assertIn("audit", self.svc.recheck_due)
        self.assertEqual(S.RECHECK_FIX_JOBS["mislabeled-remux"], "audit")
        self.assertEqual(S.recheck_state("audit", row=rid)["state"], "checking")
        self.assertIsNone(S.recheck_state("audit", row="mislabeled-remux:radarr:42"))
        self.assertIsNone(S.recheck_state("audit", "radarr", item="41"))      # a row id, not an arr id
        self.assertIsNone(S.recheck_state("audit", row="misscored:radarr:41"))

    def test_a_failed_button_queues_nothing(self):
        class R:
            returncode, stdout, stderr = 1, "STOP: refused\n", ""
        self.svc.act_runner = lambda *a, **k: R()
        self.svc.act_args = lambda f: (["act", f["do"]], ("k", f["do"]))
        with self.assertRaises(RuntimeError):
            self.svc.act({"do": "mm-propers", "instance": "radarr"})
        self.assertEqual(self.svc.recheck_due, {})


class AfterASave(Base):
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.cfg["state_dir"], "verified.json"), "w") as fh:
            json.dump({"at": "2026-12-01T03:30:00"}, fh)           # a config check passed before

    def test_first_setup_runs_no_check(self):
        os.remove(os.path.join(self.cfg["state_dir"], "verified.json"))
        self.assertTrue(self.save())
        self.quiet()
        self.tick_until(120)
        self.assertEqual(self.runner.calls, [])

    def save(self):
        def mutate(c):
            c.setdefault("notify", {})["digest_at"] = "07:15"
        return self.svc.save_config(mutate, "test save")

    def test_save_runs_the_config_check_once_nothing_is_staged(self):
        self.assertTrue(self.save())
        self.quiet()
        self.tick_until(50)
        self.assertEqual(self.runner.calls, [])
        self.tick_until(30)
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertEqual(self.svc.jobs["verify"]["rc"], 0)          # the real check ran; its result decides

    def test_staged_changes_hold_the_check(self):
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        self.assertTrue(self.save())
        self.quiet()
        self.tick_until(200)
        self.assertNotIn("verify", self.runner.calls)
        self.svc.discard()
        self.tick_until(20)
        self.assertIn("verify", self.runner.calls)

    def test_a_failing_check_is_never_marked_passed(self):
        self.runner.rcs["verify"] = 1
        self.assertTrue(self.save())
        self.quiet()
        self.tick_until(80)
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertNotEqual(self.svc.jobs["verify"].get("rc"), 0)
        self.assertFalse(self.svc.jobs["verify"].get("passed") and
                         self.svc.jobs["verify"]["passed"] == self.svc.jobs["verify"]["last"])

    def test_nothing_changed_runs_nothing(self):
        self.assertFalse(self.svc.save_config(lambda c: None, "nothing"))
        self.tick_until(100)
        self.assertEqual(self.runner.calls, [])


class AfterApplyAndUpdate(Base):
    def test_apply_that_passed_reruns_drift_and_audit(self):
        self.svc.recheck_after("post", S.APPLY_POST, delay=5)
        # 1.1.1: the Apps check too, so Organize and Profiles read the cutoff the Apply set
        self.assertEqual(sorted(self.svc.recheck_due), ["audit", "drift", "fleet"])
        src = inspect.getsource(S.Service.run_apply)
        self.assertIn('self.recheck_after("post", APPLY_POST', src)
        # only on the branch where the Apply passed
        self.assertLess(src.index('self.resolve("apply from the page failed"'), src.index("self.recheck_after("))

    def test_out_of_date_counts_before_apply(self):
        for n in ("drift", "audit", "fleet"):
            self.svc.jobs[n] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok", "ver": T.VERSION}
        self.assertEqual(self.svc.out_of_date_jobs(), [])
        self.clock.advance(minutes=5)
        self.svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.assertEqual(sorted(self.svc.out_of_date_jobs()), ["audit", "drift", "fleet"])

    def update_state(self):
        st = {"tool_version": "1.0.0", "jobs": {n: {"last": "2026-12-01T03:00:00", "rc": 0, "summary": "x",
                                                    "ver": "1.0.0"} for n in ("fleet", "audit", "scorecard")}}
        with open(os.path.join(self.cfg["state_dir"], "service.json"), "w") as fh:
            json.dump(st, fh)
        return S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)

    def test_1_1_3_marks_the_older_checks_results_old(self):
        """the release test for RESULTS_CHANGED_IN: 1.1.3 changed what the checks find (the audit's file list with its
        read time, files that are gone), so an older version's results are from before the update"""
        self.assertGreaterEqual(S.version_tuple(S.RESULTS_CHANGED_IN), (1, 1, 4))      # 1.1.4 changed them too (C8-1)
        self.assertLessEqual(S.version_tuple(S.RESULTS_CHANGED_IN), S.version_tuple(T.VERSION))
        at = "2026-12-22T11:24:00"
        for v in ("1.0.9", "1.1.2"):
            self.assertTrue(S.result_is_old({"rc": 0, "ver": v}, at), v)
        self.assertFalse(S.result_is_old({"rc": 0, "ver": T.VERSION, "rev": S.RESULTS_REV}, at))

    def write_old_state(self, ver="1.1.2", jobs=(), due=None):
        with open(os.path.join(self.cfg["state_dir"], "service.json"), "w") as fh:
            rev = {"rev": S.RESULTS_REV} if ver == T.VERSION else {}
            json.dump({"tool_version": ver, "results_rev": rev.get("rev"),
                       "jobs": {n: dict({"last": "2026-12-01T03:00:00", "rc": 0, "summary": "x", "ver": ver}, **rev)
                                for n in jobs}}, fh)
        if due:
            with open(os.path.join(self.cfg["state_dir"], S.RECHECK_FILE), "w") as fh:
                json.dump({"due": due}, fh)
        return S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)

    def test_update_from_1_1_2_runs_the_audit_before_the_upgrade_report_once_and_no_writer(self):
        # a re-check of the upgrade report that was already due must not get in front of the audit
        cfg = json.loads(json.dumps(self.cfg))
        cfg.setdefault("service", {}).setdefault("jobs", {})["upgrade-report"] = {"enabled": True}
        C.I.wjson(self.cpath, cfg)
        svc = self.write_old_state(jobs=S.JOB_ORDER, due={"upgrade-report": S.iso(self.clock())})
        self.assertIn("audit", svc.recheck_due)
        self.assertTrue(set(svc.recheck_due) <= set(S.RUN_NOW), "only read-only checks")
        for w in ("sweep", "queue-clean", "keep-fixed", "leaving-soon", "plex-addedat"):
            self.assertNotIn(w, svc.recheck_due)
        self.clock.advance(minutes=len(svc.recheck_due) + 2)             # all due in one tick: still that order
        with svc.lock:
            svc._recheck_tick(self.clock())
        q = [n for n in svc.queue if n in S.RUN_NOW]
        self.assertLess(q.index("audit"), q.index("upgrade-report"))
        self.assertEqual(len(q), len(set(q)))
        self.assertEqual(svc.recheck_due, {})
        for n in S.RUN_NOW:                                              # each ran with the new version: nothing left
            svc.jobs[n] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok", "ver": T.VERSION,
                           "rev": S.RESULTS_REV}
        svc.queue[:] = []
        svc.save()
        self.assertEqual(svc.queue_after_update(), [])
        again = S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)
        self.assertEqual(again.recheck_due, {}, "the next start doesn't run them again")

    def test_a_fresh_install_and_a_plain_restart_queue_nothing(self):
        self.assertEqual(self.svc.recheck_due, {})
        self.assertIsNone(self.svc.ver_changed_at)
        svc = self.write_old_state(ver=T.VERSION, jobs=("audit", "upgrade-report"))
        self.assertEqual(svc.recheck_due, {})
        self.assertEqual(svc.out_of_date_jobs(), [])

    def test_update_reruns_old_reports_a_minute_apart(self):
        svc = self.update_state()
        due = sorted(svc.recheck_due.items(), key=lambda x: x[1])
        self.assertEqual([n for n, _ in due], ["fleet", "audit", "scorecard"])
        gaps = [(due[i + 1][1] - due[i][1]).total_seconds() for i in range(len(due) - 1)]
        self.assertEqual(gaps, [S.UPDATE_STAGGER] * 2)
        self.assertEqual((due[0][1] - self.clock()).total_seconds(), S.UPDATE_STAGGER)
        au = svc.after_update()
        self.assertTrue(au["plan"])
        self.assertEqual(au["version"], T.VERSION)
        self.assertEqual(svc.changes_badge()[1], "warn")
        # 1.2.3: the update's own plan comes by itself first; without one, the step is Run plan and Apply
        self.assertIn(f"<b>Updated to {T.VERSION}</b> ", S.after_update_html(au))
        self.assertIn("<p>A plan runs by itself after these checks.", S.after_update_html(au))
        svc.update_plan = None
        au = svc.after_update()
        html = S.after_update_html(au)
        self.assertIn(f"<h3>Updated to {T.VERSION}</h3><p>Run plan and Apply", html)
        self.assertIn("href='/changes'", html)
        self.assertIn(f"value='{S.RUN_ALL_UPDATE}'", html)
        # an Apply that passed after the update ends the plan line
        self.clock.advance(minutes=1)
        svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.assertFalse((svc.after_update() or {}).get("plan"))

    def test_notice_title_names_its_cause(self):
        # review 6 (F2 2): "Updated to" only while the update is a cause; after an Apply it is checks to run again
        up = S.after_update_html({"version": "1.1.0", "plan": False, "old": 1, "new": [],
                                  "old_jobs": [["audit", "update"]], "writers": []})
        self.assertIn("<b>Updated to 1.1.0</b>", up)
        ap = S.after_update_html({"version": "1.1.0", "plan": False, "old": 2, "new": [],
                                  "old_jobs": [["audit", "apply"], ["fleet", "settings"]], "writers": []})
        self.assertIn(f"<b>{S.AFTER_UPDATE_RERUN_TITLE}</b>", ap)
        self.assertNotIn("Updated to", ap)
        self.assertIn("<p class=mut>These checks only read.</p>", ap)
        self.assertNotIn("that only read are new", ap)


class RunAll(Base):
    def test_run_all_checks_skips_busy_and_writers(self):
        self.svc.queue.append("audit")
        msg = self.svc.run_all(S.RUN_ALL_CHECKS)
        self.assertIn("Queued", msg)
        self.assertNotIn("drift", [n for n in self.svc.queue if self.svc.queue.count(n) > 1])
        self.assertEqual(self.svc.queue.count("audit"), 1)
        for n in self.svc.queue:
            self.assertTrue(S.recheck_ok_job(n), n)
        self.assertIn(S.job_label("audit")[0], msg.split("Left out")[1])
        again = self.svc.run_all(S.RUN_ALL_CHECKS)
        self.assertTrue(again.startswith("Nothing new to run."), again)

    def test_unknown_kind_refused(self):
        for bad in ("run-all-queue-clean", "queue-clean", "run-all-fold-x", ""):
            with self.assertRaises(ValueError):
                self.svc.run_all(bad)

    def test_fold_and_fix_kinds(self):
        core = self.svc.run_all_jobs(S.RUN_ALL_FOLD + "0")
        self.assertTrue(set(core) <= set(S.SCHEDULE_CORE), core)
        self.assertIn("verify", core)
        self.assertEqual(self.svc.run_all_jobs(S.RUN_ALL_FOLD + "1"), [])      # the writers' fold: never
        self.assertEqual(self.svc.run_all_jobs(S.RUN_ALL_FOLD + "9"), [])
        fix = self.svc.run_all_jobs(S.RUN_ALL_FIX)
        self.assertIn("audit", fix)
        self.assertNotIn("queue-clean", fix)

    def test_jobs_run_post_takes_run_all(self):
        src = inspect.getsource(S.Handler._post)
        self.assertIn("RUN_ALL_RX.match", src)
        self.assertTrue(S.RUN_ALL_BACKS <= S.RUN_ALL_BACKS)

    def test_counts_and_tasks_row(self):
        c = self.svc.run_all_counts()
        self.assertGreater(c["checks"], 0)
        row = S.run_all_row(dict(c, old=2, minutes=6, new=[]))
        self.assertIn("Run all out of date (2)", row)
        self.assertIn(f"Run all checks ({c['checks']})", row)
        # E34: the time is an estimate, and the button's number is said in words
        self.assertIn("(about 6 minutes)", row)
        self.assertIn(f"runs the {c['checks']} jobs that are on and only read", row)
        # checks that never ran (an update added them): the update bar's button, set and words, as on Status
        self.assertEqual(c["new"], self.svc.new_jobs())
        row = S.run_all_row(dict(c, minutes=6, old_jobs=[("audit", "apply")], new=["arr-settings"]))
        self.assertIn(f"value='{S.RUN_ALL_UPDATE}'", row)
        self.assertIn("Run new and out of date checks (2)", row)
        self.assertNotIn("Run all out of date", row)
        self.assertIn("new: it has not run yet", row)
        self.assertIn("out of date: from before the last Apply", row)
        self.assertIn("<h2>Run checks now</h2>", row)
        self.assertIn("<b>Radarr and Sonarr settings snapshot</b>", row)

    def test_update_bar_quiet_beside_other_warnings(self):
        src = inspect.getsource(S.render)
        self.assertIn("<section class='note afterup'", src)
        self.assertEqual(S.run_all_row({"old": 0, "checks": 0}), "")
        self.assertEqual(S.run_all_row(None), "")


class Pages(Base):
    def test_fixed_row_on_apps(self):
        self.svc.recheck_after("act", "delay-protocol", scope="radarr", item="4")
        rows = S.fleet_rows("arr", "radarr", [{"sev": "warning", "check": "delay-profile", "key": "delay-profile",
                                               "msg": "Prefers Usenet <b>", "ref": {"delay": 4, "to": "torrent"}}],
                            "", "radarr", self.svc.libs())
        self.assertEqual([a.get("target") for a in rows[0]["acts"]], ["4"])
        self.assertEqual(rows[0]["fixed"]["state"], "checking")               # fleet_rows asked fix_state itself
        html = S._findings_table(rows, back="/apps")
        self.assertIn("Fixed just now", html)
        self.assertIn("checking again", html)
        self.assertIn("Prefers Usenet &lt;b&gt;", html)
        self.assertNotIn("<form", html)                                  # its buttons wait for the check
        self.tick_until(70)
        rows = S.fleet_rows("arr", "radarr", [dict(rows[0], acts=None, fixed=None)], "", "radarr", self.svc.libs())
        self.assertIn("Still found after the fix", S._findings_table(rows, back="/apps"))

    def test_fix_line_words(self):
        self.assertEqual(S.recheck_fix_line(None), "")
        self.assertIn("Fixed just now", S.recheck_fix_line({"state": "checking", "job": "audit"}))
        self.assertIn("at 14:02", S.recheck_fix_line({"state": "after", "job": "audit", "ran": "2026-12-04T14:02:00"}))

    def test_nav_badge_amber_with_words(self):
        self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        b = self.svc.nav_state()["badges"]["/changes"]
        self.assertEqual(b[:2], (1, "warn"))
        nav = S.nav_html("/", badges={"/changes": b})
        # 1.0.10 (16): it names the change it counts, and opens the staged list
        self.assertIn("class='n warn' title='1 change staged, not applied yet: Turn on: Require x264 in the name'", nav)
        self.assertIn("<a href='/changes'>Changes to apply", nav)

    def test_status_notice_is_escaped_and_placed(self):
        st = self.svc.status()
        st["after_update"] = {"version": "<x>", "plan": True, "old": 3}
        html = S.render(st, self.svc.libs())
        self.assertIn("Updated to &lt;x&gt;", html)
        self.assertIn("Run new and out of date checks (3)", html)
        self.assertNotIn("Updated to <x>", html)

    def test_schedule_fold_button_is_its_own_form(self):
        view = {"jobs": {"fleet": {}, "verify": {}, "audit": {}, "mover-pause": {}},
                "instances": {}, "modes": {}, "ladders": []}
        html = S.render_settings([], True, tab="schedule", view=view)
        self.assertIn("Run these now (", html)
        forms = re.findall(r"<form id='ra-(\d)'[^>]*action='/jobs/run'>", html)
        self.assertTrue(forms)
        for i in forms:
            self.assertIn(f"form='ra-{i}'", html)
            self.assertIn(f"value='{S.RUN_ALL_FOLD}{i}'", html)
        # never inside the Save form
        save = re.search(r"<form method=post action='/settings/config'><input type=hidden name=section "
                         r"value=schedule>.*?</form>", html, re.S).group(0)
        self.assertNotIn("action='/jobs/run'", save)


class QueueView(Base):
    """1.0.9 items 6, 11, 13, 14: out of date marking, the Running and queued section, the update bar's button"""

    def test_reasons_and_filter(self):
        for n in ("drift", "audit"):
            self.svc.jobs[n] = {"last": S.iso(self.clock()), "rc": 0, "summary": "ok", "ver": T.VERSION}
        self.clock.advance(minutes=5)
        self.svc.apply_result = {"at": S.iso(self.clock()), "rc": 0, "verify_rc": 0}
        self.assertEqual(self.svc.out_of_date_reasons().get("audit"), "apply")
        j = self.svc.status()["jobs"]
        html = S.render_jobs(j, S.iso(self.clock()), log_links=True, view=("", "", "ood"))
        self.assertIn("out of date", html)
        self.assertIn("From before the last Apply.", html)
        self.assertIn("Out of date", html)
        self.assertNotIn("id='job-sweep'", html)
        self.assertEqual(S.tasks_view({"show": "ood"})[2], "ood")

    def test_run_all_row_names_jobs(self):
        row = S.run_all_row({"old": 1, "checks": 3, "minutes": 0, "old_jobs": [("audit", "apply")]})
        self.assertIn("Run all out of date (1)", row)
        self.assertIn(S.job_label("audit")[0], row)
        self.assertIn("out of date: from before the last Apply", row)

    def test_queue_section_always_there(self):
        self.assertIn("Nothing running or queued", S.run_queue_html([], None))
        self.assertEqual(self.svc.run_queue_view(), [])

    def test_batch_and_queue(self):
        self.svc.queue.append("plan")
        self.svc.run_all(S.RUN_ALL_CHECKS)
        live = self.svc.run_queue_view()
        self.assertEqual(live[0]["job"], "plan")
        self.assertEqual(live[0]["pos"], 1)
        self.assertEqual(live[1]["src"], "Run all checks")
        rb = self.svc.run_batch_view()
        self.assertTrue(rb["pending"])
        self.assertTrue(all(r["state"] == "waiting" for r in rb["jobs"]))
        html = S.run_queue_html(live, rb)
        self.assertIn("Running and queued", html)
        self.assertIn("Last Run all", html)
        self.assertIn("waiting", html)
        # each job once: the Run all's checks are the queue's rows, marked, with their time left
        for r in rb["jobs"]:
            self.assertEqual(html.count(f"href='#job-{r['job']}'"), 1, r["job"])
        self.assertIn("from Run all", html)
        self.assertNotIn("<th>running</th>", html)                     # nothing runs: no Running column
        # one runs, one is done
        first = rb["jobs"][0]["job"]
        self.svc.queue.remove(first)
        self.svc.running = first
        self.svc.running_at = self.clock()
        self.svc.running_src = "Run all checks"
        self.assertEqual(self.svc.run_queue_view()[0]["state"], "running")
        self.svc.running = None
        self.svc.jobs[first] = {"last": S.iso(self.clock()), "rc": 1, "summary": "boom", "duration": 3}
        states = {r["job"]: r["state"] for r in self.svc.run_batch_view()["jobs"]}
        self.assertEqual(states[first], "failed")

    def test_update_button_runs_new_and_old_never_writers(self):
        self.svc.jobs.pop("fleet", None)
        new = self.svc.new_jobs()
        self.assertIn("fleet", new)
        for n in self.svc.update_jobs():
            self.assertTrue(S.recheck_ok_job(n), n)
        au = {"version": "1.0.9", "plan": False, "old": 0, "new": ["fleet"], "old_jobs": [],
              "writers": ["queue-clean"]}
        html = S.after_update_html(au)
        self.assertIn("Run new and out of date checks (1)", html)
        self.assertIn("run-all-update", html)
        self.assertIn("Not run by this button, because they change things: ", html)
        self.assertIn("Nothing here needs you to run them.", html)
        self.assertNotIn("Run by you", html)                       # review 6 (F2 2): never reads as a to-do
        self.assertNotIn("name=job value=queue-clean", html)
        msg = self.svc.run_all(S.RUN_ALL_UPDATE)
        self.assertIn("Queued", msg)
        for n in self.svc.queue:
            self.assertTrue(S.recheck_ok_job(n), n)


if __name__ == "__main__":
    unittest.main()
