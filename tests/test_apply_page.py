"""Apply from the page (docs/write-gates.md, "Formats and profiles"): the one write the page may start. It applies only the plan
the Changes page showed, shows a confirm page every time (login once), never passes --confirm-deletes, never runs beside the
upgrade search, and runs apply and verify as subprocesses (a fake runner here). Run from the tool folder:
    python3 -m unittest discover -s tests -v"""
import datetime, json, os, re, shutil, sys, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402


class ApplyPage(D.HttpBase):
    html = ST.Page.html
    set_password = ST.Page.set_password

    def start(self, token=None, **service):
        super().start(token, **service)
        self.svc.cfg.update(ST.cfg())
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.svc.sweep["enabled"] = False
        for p in self.runner_procs():
            p.rc = 0
        self.svc.sweep["proc"] = None
        self.calls = []
        self.rcs = {}
        self.plan_lines = None

        def run(name, args, log, should_abort=lambda: False):
            self.calls.append((name, args))
            if name == "plan":
                lines = self.plan_lines
            elif name == "verify":
                lines = ["VERIFY PASSED" if self.rcs.get("verify", 0) == 0 else "VERIFY FAILED"]
            else:
                lines = [f"{name} ran", "APPLIED: 3 change(s)" if self.rcs.get(name, 0) == 0 else "STOP: changed"]
            log.write("\n".join(lines) + "\n")
            return self.rcs.get(name, 0), lines
        self.svc.runner.run = run

    @staticmethod
    def read(path):
        with open(path) as fh:
            return fh.read()

    def runner_procs(self):
        return list(getattr(self.svc.runner, "spawned", []))

    def make_plan(self, stage=True, deletes=False, demotions=None):
        if stage:
            self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        pf = os.path.join(self.svc.state_dir, "plan-1.json")
        with open(pf, "w") as fh:
            json.dump(dict({"instances": {}}, **({"demotions": demotions} if demotions else {})), fh)
        self.plan_lines = ["3 change(s) planned", f"plan file: {pf}",
                           f"apply with: arrtool.py apply {pf}" + (" --confirm-deletes" if deletes else "")
                           + (" --confirm-demotions" if demotions and demotions.get("needed") else "")]
        self.svc.run_plan()
        self.calls.clear()
        return self.svc.plan_result["at"]

    def apply(self, ck, plan_id, confirmed=True, **extra):
        form = dict({"plan": plan_id}, **extra)
        if confirmed:
            # as a person does: the confirm page first, then its own form (with its single-use token, 1.1.0)
            tok = _testenv.ctok(self.req("POST", "/changes/apply", self.html(ck), form)[1])
            form = dict(form, confirmed="1", **({"ctok": tok} if tok else {}))
        return self.req("POST", "/changes/apply", self.html(ck), form)

    def error_of(self, h):
        self.assertIn("error=", h.get("Location", ""), h)
        # the flash's plain words and its exact error (the CLI words, a file name and the lock are in the second)
        f = self.svc.flash[h["Location"].split("error=")[1]]
        return f"{f}\n{getattr(f, 'detail', '')}"

    def test_apply_keeps_the_config_it_replaces(self):
        # the same rule as a Settings save: the old instances.json goes to state/config-backups first
        self.start()
        ck = self.set_password()
        before = self.read(self.svc.config_path)
        self.svc.stage({"kind": "decision", "key": "hevc_webdl_untouched", "enabled": True})
        pf = os.path.join(self.svc.state_dir, "plan-1.json")
        with open(pf, "w") as fh:
            json.dump({"instances": {}}, fh)
        self.plan_lines = ["1 change(s) planned", f"plan file: {pf}", f"apply with: arrtool.py apply {pf}"]
        self.svc.run_plan()
        self.assertIn("instances.json", self.svc.plan_result.get("promote") or [])
        self.apply(ck, self.svc.plan_result["at"])
        self.svc.tick()
        ap = self.svc.apply_result
        self.assertIn("instances.json", ap["promoted"])
        bdir = os.path.join(self.svc.state_dir, "config-backups")
        kept = [f for f in os.listdir(bdir) if f.startswith("instances-")]
        self.assertEqual(len(kept), 1)
        self.assertEqual(self.read(os.path.join(bdir, kept[0])), before)
        self.assertNotEqual(self.read(self.svc.config_path), before)
        # Config backups says which save replaced it, as it does for a Settings save
        note = self.svc.config_backup_notes()[kept[0]]
        self.assertTrue(note.startswith("Before an Apply: "), note)
        self.assertIn("1 change", note)
        self.assertIn(note, S.render_config_backups(self.svc.config_backup_rows()))

    def test_an_out_of_date_plan_has_no_apply_and_no_confirm_page(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        code, _, h = self.apply(ck, "2020-01-01T00:00:00", confirmed=False)    # a plan the page never showed
        self.assertIn("not the plan the page showed", self.error_of(h))          # refused before its confirm page
        self.svc.stage({"kind": "decision", "key": "hevc_webdl_untouched", "enabled": True})   # staged after the plan
        body = self.req("GET", "/changes", ck)[1].decode()
        self.assertNotIn("action='/changes/apply'", body)
        self.assertIn("Run plan again", body)
        code, _, h = self.apply(ck, pid, confirmed=False)                  # the confirm page itself refuses
        self.assertIn("plan again", self.error_of(h))
        self.assertNotIn("apply", self.svc.queue)

    def test_needs_a_page_password(self):
        self.start()
        pid = self.make_plan()
        body = self.req("GET", "/changes")[1].decode()
        self.assertNotIn("action='/changes/apply'", body)
        self.assertIn("Apply needs a login", body)
        code, _, h = self.apply({}, pid)
        self.assertIn("needs a login", self.error_of(h))
        self.assertNotIn("apply", self.svc.queue)

    def test_apply_promotes_and_verifies(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        pend = dict(self.svc.pending_files())
        planned = self.read(self.svc.plan_result["moves"])
        body = self.req("GET", "/changes", ck)[1].decode()
        self.assertIn("action='/changes/apply'", body)
        self.assertIn(f"name=plan value='{pid}'", body)
        self.assertNotIn("type=password", body)                          # login once: no password again
        self.assertIn("Or run it on the server", body)                   # the command is still there
        # the first press shows a confirm page; nothing is queued until Confirm
        code, page, _ = self.apply(ck, pid, confirmed=False)
        self.assertEqual(code, 200)
        self.assertIn("Apply the plan?", page.decode())
        self.assertIn("name=confirmed value=1", page.decode())
        self.assertNotIn("apply", self.svc.queue)
        self.assertEqual(self.req("POST", "/changes/apply", self.origin | ck, {"plan": pid})[0], 400)   # API: no confirm
        code, _, h = self.apply(ck, pid)
        self.assertEqual((code, h["Location"]), (303, "/changes#apply"))
        self.assertIn("apply", self.svc.queue)
        self.assertIn("already waiting", self.error_of(self.apply(ck, pid)[2]))
        self.assertIn("Applying the plan", self.req("GET", "/changes", ck)[1].decode())
        self.svc.tick()
        names = [n for n, _ in self.calls]
        self.assertEqual(names, ["apply", "verify"])
        args = self.calls[0][1]
        self.assertEqual(args[-2:], ["apply", self.svc.plan_result["file"]])
        self.assertNotIn("--confirm-deletes", args)
        self.assertIn(self.svc.plan_result["moves"], args)                # the planned copy, not the live files
        self.assertEqual(self.read(self.svc.moves_path), planned)       # promoted
        self.assertEqual(self.svc.pending_files(), {})                    # and the staged change is done
        self.assertTrue(pend)
        ap = self.svc.apply_result
        self.assertEqual((ap["rc"], ap["verify_rc"], ap["plan"]), (0, 0, pid))
        self.assertIn("password", ap["by"])
        body = self.req("GET", "/changes", ck)[1].decode()
        self.assertIn("applied", body)
        self.assertIn("Applied and checked", body)                       # in words
        # the card leads the page and names Setup's first open step by its title and page
        self.assertLess(body.index("Applied and checked"), body.index("<section id=staged"))
        nxt = S.setup_next_step(self.svc.status())
        if nxt:
            self.assertIn(f"<a class='btn small nav' href='{S._e(nxt[1])}'>Next: {S._e(nxt[0])} →</a>", body)
        else:
            self.assertIn("Setup is done", body)
        self.assertIsNone(re.search(r"(?<![=/])\bverify\b", body, re.I), "the page says the config check")
        self.assertIn("Apply of the plan from", self.read(os.path.join(self.svc.state_dir, "logs", "service.log")))
        # the state survives a restart
        self.svc.save()
        self.assertEqual(json.loads(self.read(self.svc.state_path))["apply"]["rc"], 0)

    def test_an_applied_plan_is_not_applied_twice(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan(stage=False)                                 # live files: the command outlives it
        self.apply(ck, pid)
        self.svc.tick()
        self.assertEqual(self.svc.apply_result["rc"], 0)
        self.assertIn("applied already", self.error_of(self.apply(ck, pid)[2]))
        self.assertIn("applied already", self.req("GET", "/changes", ck)[1].decode())

    def test_only_the_plan_the_page_showed(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.assertIn("not the plan the page showed", self.error_of(self.apply(ck, "2020-01-01T00:00:00")[2]))
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "sev"})   # staged change moved on since the plan
        self.assertIn("no current plan", self.error_of(self.apply(ck, pid)[2]))
        self.assertNotIn("apply", self.svc.queue)

    def test_never_confirm_deletes(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan(deletes=True)
        body = self.req("GET", "/changes", ck)[1].decode()
        self.assertNotIn("action='/changes/apply'", body)
        self.assertIn("never passes --confirm-deletes", body)
        self.assertIn("--confirm-deletes", body)                          # the command, for the server
        self.assertIn("--confirm-deletes", self.error_of(self.apply(ck, pid)[2]))
        self.assertEqual(self.calls, [])

    DEMOTED = {"needed": True, "checked": True, "total": 1, "digest": "d1", "snapshot_at": "2026-12-19T03:00:00",
               "unchecked": [], "instances": {"radarr": {"demoted": 1, "files_checked": 40, "causes": {
                   "format changed": {"count": 1, "examples": [
                       {"title": "Heat", "year": 1995, "season": None, "group": "UTR", "profile": "1080p",
                        "until": 5600, "from": "x265 Tier 6 (Tigole)", "to": "x265 fallback", "score_from": 3760,
                        "score_to": 650, "files": 1}]}}}}}

    def test_files_demoted_need_the_red_confirm_and_its_tick(self):
        # 1.1.1 A1: the list on Changes, a red confirm with its own tick box (checked here and by arrtool's
        # --confirm-demotions), bound to the list's digest
        self.start()
        ck = self.set_password()
        pid = self.make_plan(demotions=dict(self.DEMOTED))
        body = self.req("GET", "/changes", ck)[1].decode()
        self.assertIn("FILES DEMOTED: 1", body)
        for w in ("Heat (1995): 3,760 → 650", "x265 Tier 6 → x265 fallback", "1080p, until 5,600",
                  "a format matches it differently"):
            self.assertIn(w, body)
        self.assertIn("--confirm-demotions", body)                        # the server command carries it
        code, page, _ = self.apply(ck, pid, confirmed=False)
        page = page.decode()
        self.assertIn("dlg-bad", page)                                    # red
        self.assertIn("name=understood value=1 required", page)
        self.assertIn(S._e(S.DEMOTIONS_TICK), page)
        self.assertIn("name='demotions' value='d1'", page)
        self.assertIn("FILES DEMOTED: 1", page)
        # confirmed without the tick: refused, nothing queued
        self.assertIn("tick that you read the files demoted", self.error_of(self.apply(ck, pid, demotions="d1")[2]))
        self.assertNotIn("apply", self.svc.queue)
        # a digest that isn't the confirm page's: the token doesn't fit, a browser gets the confirm page again
        code, page, _ = self.apply(ck, pid, demotions="other", understood="1")
        self.assertEqual(code, 200)
        self.assertIn("name='demotions' value='d1'", page.decode())
        self.assertNotIn("apply", self.svc.queue)
        # the confirm page's own form, ticked: queued, and apply runs with --confirm-demotions
        code, page, _ = self.apply(ck, pid, demotions="d1", understood="1")
        self.assertEqual(code, 303)
        self.assertIn("apply", self.svc.queue)
        self.svc.tick()
        args = self.calls[0][1]
        self.assertEqual(args[-3:], ["apply", self.svc.plan_result["file"], "--confirm-demotions"])

    def test_a_newer_plan_with_other_files_demoted_is_refused_when_apply_runs(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan(demotions=dict(self.DEMOTED))
        self.apply(ck, pid, demotions="d1", understood="1")
        self.assertIn("apply", self.svc.queue)
        with open(self.svc.plan_result["file"], "w") as fh:          # the list now differs from the one ticked
            json.dump({"instances": {}, "demotions": dict(self.DEMOTED, digest="d2")}, fh)
        self.svc.tick()
        self.assertEqual([n for n, _ in self.calls if n == "apply"], [])
        self.assertIn("not the ones you confirmed", self.svc.apply_result["summary"])

    def test_a_queued_apply_without_the_tick_never_passes_the_flag(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan(demotions=dict(self.DEMOTED))
        with self.assertRaises(ValueError) as cm:
            self.svc.queue_apply(pid, "test")
        self.assertIn("FILES DEMOTED", str(cm.exception))
        self.assertNotIn("apply", self.svc.queue)

    def test_no_demotions_no_flag_and_the_green_confirm(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan(demotions={"needed": False, "checked": True, "total": 0, "digest": "z",
                                        "unchecked": [], "instances": {}})
        code, page, _ = self.apply(ck, pid, confirmed=False)
        self.assertNotIn("dlg-bad", page.decode())
        self.assertNotIn("name=understood", page.decode())
        self.apply(ck, pid)
        self.svc.tick()
        self.assertNotIn("--confirm-demotions", self.calls[0][1])

    def test_unscored_deletes_need_the_tick(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        dels = {"deletes": [{"instance": "radarr", "name": "Old", "why": "gone", "scored": []}], "libraries": []}
        with mock.patch.object(self.svc, "plan_details", return_value=dels):
            body = self.req("GET", "/changes", ck)[1].decode()
            self.assertIn("name=ack required", body)
            self.assertIn("format deletes", self.error_of(self.apply(ck, pid)[2]))
            self.assertEqual(self.apply(ck, pid, ack="on")[0], 303)
        self.assertIn("apply", self.svc.queue)

    def test_the_config_check_after_an_apply_keeps_its_own_seconds(self):
        self.start()
        self.set_password()
        pid = self.make_plan()
        self.svc.jobs["verify"] = {"last": "2026-12-01T03:30:00", "rc": 0, "duration": 15.2}
        t, run = [100.0], self.svc.runner.run
        self.svc.mono = lambda: t[0]

        def slow(name, *a, **k):
            t[0] += {"apply": 9.0, "verify": 34.0}.get(name, 0)
            return run(name, *a, **k)
        self.svc.runner.run = slow
        self.svc.queue_apply(pid, "test")
        self.svc.tick()
        self.assertEqual(self.svc.apply_result["verify_rc"], 0)
        self.assertEqual(self.svc.jobs["verify"]["duration"], 34.0)

    # -- 1.1.3 (U5-02): a double click on the confirm's button
    def confirm_form(self, ck, pid):
        return {"plan": pid, "confirmed": "1",
                "ctok": _testenv.ctok(self.req("POST", "/changes/apply", self.html(ck), {"plan": pid})[1])}

    def test_a_second_press_shows_the_first_ones_result_never_nothing_was_applied(self):
        self.start()
        ck = self.set_password()
        form = self.confirm_form(ck, self.make_plan())
        one = self.req("POST", "/changes/apply", self.html(ck), form)
        self.assertEqual((one[0], one[2]["Location"]), (303, "/changes#apply"))
        for when in ("queued", "running", "applied"):
            if when == "running":
                self.svc.running = "apply"
            elif when == "applied":
                self.svc.running = None
                self.svc.tick()
                self.assertEqual(self.svc.apply_result["rc"], 0)
            two = self.req("POST", "/changes/apply", self.html(ck), form)
            self.assertEqual((two[0], two[2]["Location"]), (303, "/changes#apply"), when)
        self.svc.tick()
        self.assertEqual([n for n, _ in self.calls], ["apply", "verify"])          # once
        # a script that sends the used form again is still told no: nothing runs
        code, body, _ = self.req("POST", "/changes/apply", {k: v for k, v in self.html(ck).items() if k != "Accept"},
                                 form)
        self.assertEqual(code, 400, body)
        self.assertIn(b"Nothing was applied", body)
        self.assertEqual(self.svc.queue, [])

    def test_a_second_press_while_the_first_is_still_being_answered(self):
        self.start()
        ck = self.set_password()
        form = self.confirm_form(ck, self.make_plan())
        real, entered, go, got = self.svc.queue_apply, threading.Event(), threading.Event(), {}

        def slow(*a, **k):
            entered.set()
            go.wait(10)
            return real(*a, **k)

        def press(n):
            got[n] = self.req("POST", "/changes/apply", self.html(ck), form)
        with mock.patch.object(self.svc, "queue_apply", side_effect=slow) as qa:
            a = threading.Thread(target=press, args=(1,))
            a.start()
            self.assertTrue(entered.wait(10))
            b = threading.Thread(target=press, args=(2,))
            b.start()
            time.sleep(0.3)
            self.assertNotIn(2, got)                                       # it waits for the first one's answer
            go.set()
            a.join(10)
            b.join(10)
            self.assertEqual(qa.call_count, 1)
        self.assertEqual([got[n][2].get("Location") for n in (1, 2)], ["/changes#apply"] * 2)
        self.assertEqual(self.svc.queue, ["apply"])

    def test_a_refused_press_can_be_made_again(self):
        """an error is the first press's result only for the double click: later the same form is tried anew"""
        self.start()
        ck = self.set_password()
        form = self.confirm_form(ck, self.make_plan())
        self.svc.running = "plan"
        self.assertIn("error=", self.req("POST", "/changes/apply", self.html(ck), form)[2]["Location"])
        self.svc.running = None
        clock = self.svc.first_press.clock
        with mock.patch.object(self.svc.first_press, "clock", lambda: clock() + S.PRESS_AGAIN + 1):
            self.assertEqual(self.req("POST", "/changes/apply", self.html(ck), form)[2]["Location"], "/changes#apply")
        self.assertEqual(self.svc.queue, ["apply"])

    def test_a_confirm_without_a_token_is_a_press_of_its_own_each_time(self):
        """only a single-use token says two sends are one press: a second Discard, a minute's second fix, still runs"""
        self.start()
        ck = self.set_password()
        with mock.patch.object(self.svc, "discard") as d, \
                mock.patch.object(self.svc, "pending_files", return_value={"instances.json": "x"}):
            for _ in range(2):
                self.assertEqual(self.req("POST", "/changes/discard", self.html(ck), {"confirmed": "1"})[0], 303)
        self.assertEqual(d.call_count, 2)

    # -- 1.1.3: Apply asks the service's own upgrade search to pause
    def waiting_apply(self):
        """an Apply pressed while the upgrade search runs -> (cookie, the search's process)"""
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.t = [1000.0]
        self.svc.mono = lambda: self.t[0]
        proc = self.svc.sweep["proc"] = C.FakeProc()
        self.svc.sweep["enabled"] = True
        with open(os.path.join(self.svc.state_dir, "sweep.lock"), "w") as fh:
            fh.write(str(os.getpid()))                                     # its own lock is no other sweep's
        self.assertNotIn("Apply from the page is off", self.req("GET", "/changes", ck)[1].decode())
        page = self.apply(ck, pid, confirmed=False)[1].decode()
        self.assertIn("The upgrade search pauses first", page)
        self.assertEqual(self.apply(ck, pid)[0], 303)
        self.svc.tick()
        return ck, proc

    def end_search(self, proc):
        os.remove(os.path.join(self.svc.state_dir, "sweep.lock"))
        proc.rc = 0

    def test_apply_waits_for_the_search_then_runs_and_the_search_goes_on(self):
        ck, proc = self.waiting_apply()
        self.assertEqual(self.calls, [])                                   # nothing written beside it
        self.assertTrue(os.path.exists(self.svc.stop_file))
        self.assertFalse(self.svc.sweep["user_stopped"])
        self.assertFalse(self.svc.job_ready())
        h = self.req("GET", "/changes", ck)[1].decode()
        self.assertIn("Waiting for the upgrade search to pause", h)
        self.assertIn("waits for the upgrade search", h)
        self.assertNotIn("Apply is running", h)
        os.remove(self.svc.stop_file)                                      # lost under it: asked again
        self.svc.tick()
        self.assertTrue(os.path.exists(self.svc.stop_file))
        self.end_search(proc)
        self.assertTrue(self.svc.job_ready())
        self.svc.tick()
        self.assertEqual([n for n, _ in self.calls], ["apply", "verify"])
        self.assertEqual(self.svc.apply_result["rc"], 0)
        self.assertFalse(os.path.exists(self.svc.stop_file))
        sw = self.svc.sweep
        self.assertIsNone(sw["proc"])                                      # its pause first
        self.assertIsNone(sw["stopping_for_apply"])
        with mock.patch.object(self.svc, "_sweep_stale_hold", return_value=()), self.svc.lock:
            self.svc._sweep_maybe_start(sw["restart_at"])
        self.assertIsNotNone(sw["proc"])                                   # and it starts again by itself

    def test_a_search_that_never_pauses_applies_nothing(self):
        ck, proc = self.waiting_apply()
        self.t[0] += S.APPLY_SWEEP_WAIT
        self.svc.tick()
        self.assertIn("apply", self.svc.queue)
        self.t[0] += 1
        self.svc.tick()
        self.assertEqual(self.calls, [])
        self.assertNotIn("apply", self.svc.queue)
        self.assertIn("didn't pause within 5 minutes", self.svc.apply_result["summary"])
        self.assertTrue(self.svc.pending_files())
        self.assertIn("apply from the page failed", self.svc.problems)
        self.assertIn("Nothing was applied", self.req("GET", "/changes", ck)[1].decode())

    # -- the staged list and the config while Apply runs
    def staged_plan(self):
        """a score of -750 staged for radarr and planned; the confirmed Apply is queued -> the login's cookie"""
        self.start()
        ck = self.set_password()
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        self.apply(ck, self.make_plan(stage=False))
        self.assertEqual(self.svc.queue, ["apply"])
        return ck

    def during_apply(self, do):
        """run the queued Apply and call do() while arrtool applies -> what do() returned"""
        run, out = self.svc.runner.run, []

        def wrapped(name, args, log, should_abort=lambda: False):
            if name == "apply":
                out.append(do())
            return run(name, args, log, should_abort)
        self.svc.runner.run = wrapped
        self.svc.tick()
        return out[0]

    @staticmethod
    def backup_off(c):
        c.setdefault("service", {}).setdefault("jobs", {}).setdefault("backup", {})["enabled"] = False

    def live_score(self):
        return json.loads(self.read(self.svc.config_path))["instances"]["radarr"].get("score_overrides", {}).get("av1")

    def refused_during_apply(self, path, form):
        ck = self.staged_plan()
        _, _, h = self.during_apply(lambda: self.req("POST", path, self.html(ck), form))
        self.assertIn(S.APPLY_HOLDS_STAGED, self.error_of({"Location": h["Location"].partition("#")[0]}))
        self.assertEqual(self.live_score(), -750)
        self.assertEqual(self.svc.pending_edits(), [])                  # live now, so nothing is staged any more

    def test_discard_is_refused_while_apply_runs(self):
        self.refused_during_apply("/changes/discard", {"confirmed": "1"})

    def test_unstage_is_refused_while_apply_runs(self):
        self.refused_during_apply("/changes/remove", {"index": "0"})

    def test_a_change_staged_while_apply_runs_can_be_taken_back(self):
        self.staged_plan()

        def more():
            self.svc.stage({"kind": "decision", "key": "hevc_webdl_untouched", "enabled": True})
            self.svc.unstage(1)
            return len(self.svc.pending_edits())
        self.assertEqual(self.during_apply(more), 1)
        self.assertEqual(self.live_score(), -750)

    def test_what_was_applied_leaves_the_list_when_something_was_staged_meanwhile(self):
        """1.1.8 (C10-2, G5-2): only the change staged while Apply ran is left, and its Unstage empties the list"""
        self.staged_plan()
        new = {"kind": "score", "instance": "sonarr", "key": "av1", "value": -800}
        self.during_apply(lambda: self.svc.stage(new))
        self.assertEqual((self.live_score(), self.svc.apply_result["verify_rc"]), (-750, 0))
        self.assertEqual(self.svc.pending_edits(), [new])
        self.svc.unstage(0)
        self.assertEqual((self.svc.pending_edits(), self.live_score()), ([], -750))

    def test_a_stop_during_the_config_check_leaves_only_what_was_staged_since(self):
        """1.1.8 (R3-6): the list is cleaned before the check, and what is staged during the check can be taken back"""
        self.staged_plan()
        new = {"kind": "score", "instance": "sonarr", "key": "av1", "value": -800}
        run, seen = self.svc.runner.run, []

        def wrapped(name, args, log, should_abort=lambda: False):
            if name == "apply":
                self.svc.stage(new)
            if name == "verify":
                seen.append(self.svc.pending_edits())
                self.svc.unstage(0)
                seen.append(self.svc.pending_edits())
                self.svc.stage(new)
                self.svc.discard()
                self.svc.stage(new)
                seen.append("free")
                self.svc.shutdown_at = S.time.monotonic()
                return -15, []
            return run(name, args, log, should_abort)
        self.svc.runner.run = wrapped
        with mock.patch.object(S, "STOPPED_RCS", (-15,)):
            self.svc.run_apply()
        self.assertEqual((seen, self.live_score(), self.svc.pending_edits()), ([[new], [], "free"], -750, [new]))
        self.assertFalse(self.svc.apply_live)

    def test_the_printed_command_takes_its_changes_off_the_list_too(self):
        """1.1.8 (R3-6): its copy is live, and something else was staged meanwhile"""
        self.start()
        self.set_password()
        old = {"kind": "score", "instance": "radarr", "key": "av1", "value": -750}
        self.svc.stage(old)
        self.make_plan(stage=False)
        new = {"kind": "score", "instance": "sonarr", "key": "av1", "value": -800}
        self.svc.stage(new)
        self.svc.pending_promoted()
        self.assertEqual(self.svc.pending_edits(), [old, new])               # not live yet: both stay
        pr = self.svc.plan_result
        for n in pr["promote"]:                                              # the command's cp
            shutil.copyfile(self.svc.plan_sources(pr)[n], self.svc.live_files()[n])
        self.svc.pending_promoted()
        self.assertEqual((self.svc.pending_edits(), self.live_score()), ([new], -750))

    def test_a_change_given_another_value_while_apply_ran_stays(self):
        self.staged_plan()
        new = {"kind": "score", "instance": "radarr", "key": "av1", "value": -900}
        self.during_apply(lambda: self.svc.stage(new))
        self.assertEqual((self.live_score(), self.svc.pending_edits()), (-750, [new]))

    def test_an_apply_that_failed_takes_nothing_off(self):
        self.staged_plan()
        self.rcs["apply"] = 1
        self.during_apply(lambda: self.svc.stage({"kind": "score", "instance": "sonarr", "key": "av1", "value": -800}))
        self.assertIsNone(self.live_score())
        self.assertEqual(len(self.svc.pending_edits()), 2)

    def test_discard_still_cancels_an_apply_that_waits(self):
        ck = self.staged_plan()
        self.req("POST", "/changes/discard", self.html(ck), {"confirmed": "1"})
        self.assertEqual(self.svc.pending_edits(), [])
        self.svc.tick()
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.live_score())

    def test_a_config_save_waits_for_a_running_apply(self):
        self.staged_plan()

        def save():
            with self.assertRaises(ValueError) as e:
                self.svc.save_config(self.backup_off, "a test")
            return str(e.exception)
        self.assertEqual(self.during_apply(save), S.APPLY_HOLDS_CONFIG)
        self.assertEqual(self.svc.apply_result["promoted"], ["instances.json"])
        self.assertNotIn("promote_error", self.svc.apply_result)
        self.assertTrue(self.svc.save_config(self.backup_off, "a test"))

    def test_report_only_can_be_turned_on_while_apply_runs(self):
        self.staged_plan()
        self.assertTrue(self.during_apply(
            lambda: self.svc.save_config(lambda c: c.update(report_only={"enabled": True}), "Report only on")))
        self.assertIs(json.loads(self.read(self.svc.config_path))["report_only"]["enabled"], True)

    def test_a_search_the_owner_stopped_stays_stopped(self):
        _ck, proc = self.waiting_apply()
        self.svc.request_stop(by_user=True)
        self.assertIn("stays stopped", self.svc.apply_search_note())
        self.end_search(proc)
        self.svc.tick()
        self.assertEqual(self.svc.apply_result["rc"], 0)
        with self.svc.lock:
            self.svc._sweep_maybe_start(self.svc.clock())
        self.assertIsNone(self.svc.sweep["proc"])
        self.assertTrue(self.svc.sweep["user_stopped"])

    def test_every_check_runs_again_after_the_wait(self):
        _ck, proc = self.waiting_apply()
        proc.rc = 0                                                        # ended, but another sweep has the lock
        self.svc.tick()
        self.assertEqual(self.calls, [])
        self.assertIn("sweep.lock", self.svc.apply_result["summary"])

    def test_a_running_search_refuses_an_apply_that_comes_to_run(self):
        self.start()
        self.set_password()
        pid = self.make_plan()
        self.svc.sweep["proc"] = C.FakeProc()
        self.svc.apply_req = (pid, "test", None)
        self.svc.run_apply()
        self.assertEqual(self.calls, [])
        self.assertIn("refused", self.svc.apply_result["summary"])

    def test_restore_still_refuses_while_the_search_runs(self):
        self.start()
        self.set_password()
        self.svc.sweep["proc"] = C.FakeProc()
        self.assertIn("upgrade search is running", self.svc.page_write_refusal("restore", {}))

    def test_queued_apply_holds_the_sweep(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.apply(ck, pid)
        self.svc.sweep["enabled"] = True
        with self.svc.lock:
            self.svc._sweep_maybe_start(self.svc.clock())
        self.assertIsNone(self.svc.sweep["proc"])
        self.assertIn("being applied", self.svc.sweep["reason"])

    def test_failed_apply_promotes_nothing(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        live = self.read(self.svc.moves_path) if os.path.exists(self.svc.moves_path) else None
        self.rcs["apply"] = 1
        self.apply(ck, pid)
        self.svc.tick()
        self.assertEqual([n for n, _ in self.calls], ["apply"])           # no verify, no copy
        self.assertEqual(self.read(self.svc.moves_path) if os.path.exists(self.svc.moves_path) else None, live)
        self.assertTrue(self.svc.pending_files())
        self.assertEqual(self.svc.apply_result["rc"], 1)
        self.assertIn("failed", self.req("GET", "/changes", ck)[1].decode())

    # -- a restart between the press and the end (C1-3), and the older backup (C1-8)
    def restarted(self, before_tick=None):
        """the service as a new process finds it: only what is on disk"""
        self.sent = []
        self.svc = S.Service(self.cpath, runner=self.runner, clock=self.svc.clock,
                             notifier=lambda t, m: self.sent.append(f"{t}: {m}"))
        self.assertEqual(self.svc.queue, [])                       # never run again by itself
        self.svc.tick()
        return self.svc

    def test_a_restart_before_a_queued_apply_runs_says_so(self):
        ck, pid = (self.start(), self.set_password())[1], None
        pid = self.make_plan()
        self.apply(ck, pid)
        self.assertIn("apply", self.svc.queue)
        svc = self.restarted()
        self.assertIsNone(svc.apply_result["rc"])
        self.assertIn("Nothing was applied: Optimizearr restarted", S.apply_words(svc.apply_result["summary"]))
        self.assertIn("apply from the page failed", svc.problems)
        self.assertEqual(len(self.sent), 1, self.sent)
        self.assertEqual(self.calls, [])
        self.restarted()                                           # said once
        self.assertEqual(self.sent, [])

    def cut_at(self, step):
        """the process dies while the Apply is at this step (its saved state is what a power cut leaves)"""
        self.start()
        self.set_password()
        pid = self.make_plan()
        self.svc.queue_apply(pid, "me")
        self.svc.queue.clear()
        run = self.svc.runner.run

        def dies(name, args, log, should_abort=lambda: False):
            if name == "apply":
                os.makedirs(os.path.join(self.svc.state_dir, f"pre-apply-{self.svc.clock():%Y%m%d-%H%M%S}"))
                with open(os.path.join(self.svc.state_dir, f"pre-apply-{self.svc.clock():%Y%m%d-%H%M%S}",
                                       "radarr.json"), "w") as fh:
                    fh.write("{}")
                with open(os.path.join(self.svc.state_dir, f"pre-apply-{self.svc.clock():%Y%m%d-%H%M%S}",
                                       "apply.log"), "w") as fh:
                    fh.write("--- applying radarr (3 changes)\n")
            if name == step:
                raise KeyboardInterrupt
            return run(name, args, log, should_abort)
        self.svc.runner.run = dies
        with self.assertRaises(KeyboardInterrupt):
            self.svc.run_apply()
        self.svc.runner.run = run
        with open(self.svc.state_path) as fh:
            rec = json.load(fh)["open_writes"]["apply"]
        svc = self.restarted()
        self.assertEqual(svc.open_writes, {})
        with open(svc.state_path) as fh:
            self.assertEqual(json.load(fh)["open_writes"], {})
        return rec, svc

    def test_a_restart_while_apply_writes_is_a_failed_apply_with_its_next_step(self):
        rec, svc = self.cut_at("apply")
        self.assertEqual(rec["phase"], "writing")
        self.assertEqual(S.apply_outcome(svc.apply_result), "write")
        plain, raw, _ = S.apply_failed_words(svc.apply_result)
        self.assertIn("stopped before it was done", plain)
        self.assertIn("Run plan again", plain)
        self.assertIn("Restore…", plain)
        self.assertTrue(svc.apply_failed())                        # Status' and To fix's row
        self.assertIn("apply from the page failed", svc.problems)
        self.assertEqual(len(self.sent), 1, self.sent)
        self.assertTrue(svc.apply_result["backup"].startswith("pre-apply-"))
        self.assertEqual(svc.unfinished["radarr"]["backup"], svc.apply_result["backup"])
        # 1.2.3: the push, and the card, say how far it got
        self.assertEqual(svc.apply_result["summary"], S.CUT_APPLY)
        self.assertIn(f"{S.CUT_APPLY}. {S.cut_apply_words(svc.apply_result['where'])}.", self.sent[0])
        self.assertNotIn("..", self.sent[0])
        # 1.1.9, from a run on real apps: Changes still said "Apply ready" for the plan that Apply now refuses
        cs = svc.changes_status()
        self.assertEqual(S.plan_freshness(cs, cs["plan"])[0], "stale")
        self.assertEqual(S.changes_plan_state(cs)["step"], "plan")
        self.assertNotIn("ready: review", S.step_strip_html(cs, cs['plan'], 'stale', 0, True, False))

    def where_cut(self, log, changed=("a", "b", "c", "d")):
        """_writes_cut_off's own way: the backup's apply.log as the stop left it (None: none) -> its result's "where",
        in words"""
        self.start()
        name = "pre-apply-20260101-000000"
        d = os.path.join(self.svc.state_dir, name)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "apply.log")
        if log is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            with open(path, "w") as fh:
                fh.write(log)
        res = {"backup": name, "at": "2026-01-01T00:00:00", "rc": S.CUT_RC, "summary": S.CUT_APPLY}
        self.svc._note_apply_ended(res, None, None if changed is None else list(changed))
        return res["where"], S.cut_apply_words(res["where"])

    def test_an_apply_that_was_cut_off_says_which_libraries_it_did(self):
        def on(*libs):
            return "".join(f"--- applying {n} ({k} changes)\n  wrote something\n" for n, k in libs)
        nothing = "It can't be told which libraries it did"
        for case, log, words in (
                ("before the first", "", "Not touched: a, b, c, d"),
                ("in the first", on(("a", 2)), "Part way: a. Not touched: b, c, d"),
                ("in the second", on(("a", 2), ("b", 1)), "Done: a. Part way: b. Not touched: c, d"),
                ("in the last", on(("a", 2), ("b", 1), ("c", 3), ("d", 1)), "Done: a, b, c. Part way: d"),
                ("in one the plan doesn't change", on(("a", 2), ("x", 0)), "Done: a. Not touched: b, c, d"),
                ("after one the plan doesn't change", on(("x", 0), ("a", 2)), "Part way: a. Not touched: b, c, d"),
                ("a last line cut in its start", on(("a", 2)) + "--- appl", nothing),
                ("a last line cut in the name", on(("a", 2)) + "--- applying b", nothing),
                ("a last line cut elsewhere", on(("a", 2)) + "  wro", "Part way: a. Not touched: b, c, d"),
                ("zeros after a power cut", on(("a", 2)) + "\0" * 40, nothing),
                ("no log", None, nothing),
                ("a stop it could still say", on(("a", 2), ("b", 1)) + f"{S.arrtool.APPLY_STOPPED_AT} done: a; sent, not "
                 "checked: b; not touched: c, d\n", "Done: a. Sent, not checked: b. Not touched: c, d")):
            with self.subTest(case):
                self.assertEqual(self.where_cut(log)[1], words)
        self.assertEqual(self.where_cut(on(("a", 2)), None)[1], nothing)       # the plan's libraries aren't known
        for log, words in ((None, nothing + "."), ("", "Not touched: a, b, c, d."), (on(("a", 2), ("x", 0)),
                           "Done: a. Not touched: b, c, d.")):                  # the card says these too
            ap = {"at": "2026-01-01T00:00:00", "rc": S.CUT_RC, "summary": S.CUT_APPLY, "where": self.where_cut(log)[0]}
            self.assertIn(S._e(words), S.render_apply_state(ap))
        self.assertEqual((S.apply_where_words({}), S.apply_where_words({"where": {}})), ("", ""))
        w = self.where_cut(on(("a", 2), ("b", 1)))[0]
        self.assertEqual(S.apply_where_words({"where": w}), "It stopped at b (part way). Done and checked: a. "
                         "Not touched: c, d.")                                  # the Apply card's sentence of it

    def test_an_apply_ended_by_the_time_limit_says_it_from_what_it_printed(self):
        self.start()
        res = {"backup": "pre-apply-20260101-000000", "at": "2026-01-01T00:00:00", "rc": 143}      # its folder has no log
        self.svc._note_apply_ended(res, ["--- applying a (2 changes)", "--- applying b (1 changes)"], ["a", "b", "c"])
        self.assertEqual(S.cut_apply_words(res["where"]), "Done: a. Part way: b. Not touched: c")

    def test_a_restart_during_the_config_check_only_checks_again(self):
        rec, svc = self.cut_at("verify")
        self.assertEqual(rec["phase"], "checking")
        self.assertEqual((svc.apply_result["rc"], svc.apply_result["verify_rc"]), (0, None))
        self.assertEqual([n for n, _ in self.calls], ["apply", "verify"])      # the check ran again, the Apply didn't
        self.assertEqual(self.sent, [])

    def test_the_apply_after_one_that_did_not_finish_names_the_older_backup(self):
        _, svc = self.cut_at("apply")
        old = svc.apply_result["backup"]
        newer = "pre-apply-20991231-000000"
        os.makedirs(os.path.join(svc.state_dir, newer))
        with open(os.path.join(svc.state_dir, newer, "radarr.json"), "w") as fh:
            fh.write("{}")
        res = {"backup": newer, "at": "2099-12-31T00:00:00", "rc": 0}
        svc._note_unfinished("Apply", res, done=["radarr"])
        self.assertEqual(res["older"]["radarr"]["backup"], old)
        self.assertEqual(svc.unfinished, {})                       # finished now: the run after this names none
        h = S.apply_undo_line(res, ["radarr"])
        self.assertIn(f"name=backup value='{old}'", h)
        self.assertIn(f"name=backup value='{newer}'", h)
        again = {"backup": newer, "at": "2099-12-31T01:00:00", "rc": 0}
        svc._note_unfinished("Apply", again, done=["radarr"])
        self.assertNotIn("older", again)

    def unfinished(self, *libs):
        self.start()
        self.svc.unfinished = {n: {"backup": "pre-apply-20260101-000000", "at": "2026-01-01T00:00:00", "what": "Apply"}
                               for n in libs}

    def verified(self, *libs, **more):
        with open(os.path.join(self.svc.state_dir, "verified.json"), "w") as fh:
            json.dump(dict({"instances": list(libs)}, **more), fh)

    def test_a_config_check_that_read_the_library_ends_unfinished(self):
        self.unfinished("radarr", "sonarr", "lib-c")
        self.verified("radarr", empty=["lib-c"])
        self.rcs["verify"] = 1
        self.svc.run_job("verify", manual=True)
        self.assertEqual(set(self.svc.unfinished), {"radarr", "sonarr", "lib-c"})       # it failed: nothing is known
        self.rcs["verify"] = 0
        self.svc.run_job("verify", manual=True)
        self.assertEqual(set(self.svc.unfinished), {"sonarr"})                 # the check didn't cover this one
        os.remove(os.path.join(self.svc.state_dir, "verified.json"))
        self.svc.run_job("verify", manual=True)
        self.assertEqual(set(self.svc.unfinished), {"sonarr"})
        self.verified("sonarr")
        self.svc._record_verify(self.svc.clock(), 0, ["VERIFY PASSED"])        # the check after an Apply counts too
        self.assertEqual(self.svc.unfinished, {})

    def folder(self, name, *libs):
        os.makedirs(os.path.join(self.svc.state_dir, name))
        for n in libs:
            with open(os.path.join(self.svc.state_dir, name, n + ".json"), "w") as fh:
                fh.write("{}")

    def test_an_apply_that_finds_the_library_right_ends_unfinished(self):
        """the library it changes gets the older backup named (its check runs after); one it read and had nothing to
        change in is just right; one the plan didn't read stays"""
        self.unfinished("radarr", "sonarr", "lib-c")
        self.set_password()
        self.folder("pre-apply-20260101-000000", "radarr", "sonarr", "lib-c")
        pid = self.make_plan()
        run = self.svc.runner.run

        def wrote(name, args, log, should_abort=lambda: False):
            if name == "verify":
                self.verified("radarr")              # the plan alone settles the one with nothing to change
            return run(name, args, log, should_abort)
        self.svc.runner.run = wrote
        libs = [{"instance": "radarr", "changes": 2}, {"instance": "sonarr", "changes": 0}]
        self.svc.queue_apply(pid, "me")
        with mock.patch.object(self.svc, "plan_details", return_value={"libraries": libs}):
            self.svc.run_apply()
        self.assertEqual(self.svc.apply_result["rc"], 0)
        self.assertEqual(set(self.svc.apply_result["older"]), {"radarr"})
        self.assertEqual(set(self.svc.unfinished), {"lib-c"})

    def test_only_the_library_an_apply_was_on_is_unfinished(self):
        self.start()
        name = "pre-apply-20260102-000000"
        self.folder(name, "lib-a", "lib-b", "lib-c")
        said = ["--- applying lib-a (3 changes)", "  updated x", "--- applying lib-b (2 changes)", "  updated y"]
        res = {"at": "2026-01-02T00:00:00", "rc": 137, "backup": name}
        self.svc._note_apply_ended(dict(res), said, ["lib-a", "lib-b", "lib-c"])
        self.assertEqual(set(self.svc.unfinished), {"lib-b"})
        self.svc.unfinished = {}
        with open(os.path.join(self.svc.state_dir, name, "apply.log"), "w") as fh:
            fh.write("\n".join(said) + "\n")
        self.svc._note_apply_ended(dict(res), None, ["lib-a", "lib-b", "lib-c"])        # a restart: from its apply.log
        self.assertEqual(set(self.svc.unfinished), {"lib-b"})

    def test_a_stopped_apply_shows_which_libraries_it_did(self):
        h = S.render_apply_state({"at": "2026-12-09T10:00:00", "rc": 1, "summary": "POST-APPLY CHECKS FAILED: - lib-b: x",
                                  "where": {"done": ["lib-a"], "how": "failed its check", "at": "lib-b",
                                            "left": ["lib-c"]}})
        self.assertIn("It stopped at lib-b (its check failed). Done and checked: lib-a. Not touched: lib-c.", h)

    def test_token_page_and_no_cross_origin_bearer(self):
        self.start(token=C.TOKEN if hasattr(C, "TOKEN") else "tok-0123456789abcdef")
        tok = self.svc.token
        pid = self.make_plan()
        # a bearer token works cross-origin for other actions, never for Apply
        code = self.req("POST", "/changes/apply", {"Authorization": f"Bearer {tok}"},
                        {"plan": pid, "confirmed": "1"})[0]
        self.assertEqual(code, 403)
        ck = {"Authorization": f"Bearer {tok}"}
        self.assertEqual(self.apply(ck, pid, confirmed=False)[0], 200)        # the confirm page
        self.assertNotIn("apply", self.svc.queue)
        self.assertEqual(self.apply(ck, pid)[0], 303)
        self.svc.tick()
        self.assertEqual(self.svc.apply_result["rc"], 0)
        self.assertIn("token", self.svc.apply_result["by"])

    def test_apply_is_not_a_run_now_job(self):
        self.assertNotIn("apply", S.RUN_NOW)

    # -- external audit (#3)
    def test_cli_sweep_lock_refuses_now_and_when_the_job_runs(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        lock = os.path.join(self.svc.state_dir, "sweep.lock")
        with open(lock, "w") as fh:
            fh.write(str(os.getpid()))                                     # a live process: a CLI sweep
        self.assertIn("sweep.lock", self.error_of(self.apply(ck, pid)[2]))
        with open(lock, "w") as fh:
            fh.write("4194000")                                            # no such process: a stale lock
        self.assertEqual(self.apply(ck, pid)[0], 303)
        with open(lock, "w") as fh:
            fh.write(str(os.getpid()))                                     # a CLI sweep started while it waited
        self.svc.tick()
        self.assertEqual(self.calls, [])
        self.assertIn("sweep.lock", self.svc.apply_result["summary"])

    def test_failed_promotion_is_recorded_not_a_crash(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        before = self.read(self.svc.moves_path) if os.path.exists(self.svc.moves_path) else None
        self.apply(ck, pid)
        real = S.shutil.copyfile

        def full(src, dst, *a, **k):
            if dst.endswith(".tmp-apply"):
                with open(dst, "w") as fh:
                    fh.write("{half")                                      # a partial write, then the disk is full
                raise OSError(28, "No space left on device")
            return real(src, dst, *a, **k)
        with mock.patch.object(S.shutil, "copyfile", full):
            self.svc.tick()                                                # must not raise out of tick()
        ap = self.svc.apply_result
        self.assertEqual(ap["rc"], 0)
        self.assertIn("No space", ap["promote_error"])
        self.assertEqual([n for n, _ in self.calls], ["apply", "verify"])
        live = self.read(self.svc.moves_path) if os.path.exists(self.svc.moves_path) else None
        self.assertEqual(live, before)                                    # the live file is whole
        self.assertFalse(os.path.exists(self.svc.moves_path + ".tmp-apply"))
        self.assertIn("No space", self.req("GET", "/changes", ck)[1].decode())

    def test_promotion_takes_pending_then_config_write_lock(self):
        """Apply's promotion holds pending_lock, then config_write_lock (save_config's order), so a Settings save
        can't write instances.json while the plan's copy replaces it, and the two can't deadlock"""
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.apply(ck, pid)
        order = []

        class Rec:
            def __init__(self, name, lk):
                self.name, self.lk = name, lk

            def acquire(self, *a, **k):
                got = self.lk.acquire(*a, **k)
                if got:
                    order.append(("take", self.name))
                return got

            def release(self):
                order.append(("give", self.name))
                self.lk.release()

            def __enter__(self):
                self.acquire()
                return self

            def __exit__(self, *exc):
                self.release()

            def __getattr__(self, n):
                return getattr(self.lk, n)
        held = {}
        real_stale = self.svc._promote_stale

        def stale(pr):
            held["at_promote"] = list(order)
            return real_stale(pr)
        self.svc.pending_lock = Rec("pending", self.svc.pending_lock)
        self.svc.config_write_lock = Rec("config", self.svc.config_write_lock)
        with mock.patch.object(self.svc, "_promote_stale", stale):
            self.svc.tick()
        self.assertIn("promoted", self.svc.apply_result)
        self.assertTrue(self.svc.apply_result["promoted"])
        seen = held["at_promote"]
        # both held when the copies start, pending first
        taken = [n for a, n in seen if a == "take"]
        given = [n for a, n in seen if a == "give"]
        for n in ("pending", "config"):
            self.assertGreater(taken.count(n), given.count(n), (n, seen))
        last_pending = max(i for i, x in enumerate(seen) if x == ("take", "pending"))
        last_config = max(i for i, x in enumerate(seen) if x == ("take", "config"))
        self.assertLess(last_pending, last_config, seen)

    def test_promotion_renames_into_place(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.apply(ck, pid)
        seen = []
        real = S.os.replace
        with mock.patch.object(S.os, "replace", lambda a, b: seen.append((a, b)) or real(a, b)):
            self.svc.tick()
        self.assertIn((self.svc.moves_path + ".tmp-apply", self.svc.moves_path), seen)

    def test_hand_edit_after_the_plan_is_not_overwritten(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        d = {"schema": 1, "moves": {"HANDMADE": {"to": "t2", "shipped": []}}, "_note": "edited by hand after the plan"}
        with open(self.svc.moves_path, "w") as fh:
            json.dump(d, fh)
        self.assertIn("rank-moves.json changed since the plan", self.error_of(self.apply(ck, pid)[2]))
        self.assertNotIn("apply", self.svc.queue)
        self.assertIn("_note", self.read(self.svc.moves_path))

    def test_a_move_staged_by_an_older_version_applies(self):
        # 1.1.3: "written_by" in the staged rank-moves.json read as a hand edit after an update: Apply was refused, and
        # a new plan copied the same file, so it could never go through
        self.start()
        ck = self.set_password()
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        path = self.svc.pending_files()["rank-moves.json"]
        doc = json.loads(self.read(path))
        doc["written_by"] = "1.1.2"
        with open(path, "w") as fh:
            json.dump(doc, fh)
        pid = self.make_plan(stage=False)
        self.assertEqual(json.loads(self.read(self.svc.plan_result["moves"]))["written_by"], "1.1.2")
        self.assertIsNone(self.svc.apply_refusal())
        self.apply(ck, pid)
        self.assertIn("apply", self.svc.queue)
        self.svc.tick()
        self.assertIn("rank-moves.json", self.svc.apply_result["promoted"])

    def cut_stage(self, text=None):
        """a change staged while the disk fills up between its file and the list"""
        real = S.Service._write_json

        def cut(path, data):
            if path.endswith("pending.json"):
                raise OSError(28, "No space left on device", path)
            return real(path, data)
        with mock.patch.object(S.Service, "_write_json", staticmethod(cut)), self.assertRaises(OSError):
            self.svc.stage({"kind": "decision", "key": "hevc_webdl_untouched", "enabled": True})
        self.assertEqual((list(self.svc.pending_files()), self.svc.pending_edits()), (["instances.json"], []))
        if text is not None:
            with open(os.path.join(self.svc.pending_dir, "pending.json"), "w") as fh:
                fh.write(text)

    def test_a_staged_file_that_was_never_listed_goes_at_the_next_plan(self):
        """1.3.0 (S9-1): every plan carried it, Apply was refused and Changes showed nothing to discard"""
        self.start()
        self.set_password()
        for text in (None, '{"edits": ['):
            with self.subTest(text):
                self.cut_stage(text)
                self.make_plan(stage=False)
                self.assertEqual((self.svc.plan_result["promote"], self.svc.pending_files()), ([], {}))
                self.assertIsNone(self.svc.apply_refusal())
                self.assertIn("never listed: instances.json", self.read(self.svc.log("service").path))
        at = self.svc.state_dir
        bad = sorted(f for f in os.listdir(at) if f.startswith("pending.bad-"))
        self.assertEqual(len(bad), 2)
        self.assertIn("hevc_webdl_untouched", self.read(os.path.join(at, bad[0], "instances.json")))      # what was staged
        self.assertEqual(self.read(os.path.join(at, bad[1], "pending.json")), '{"edits": [')
        self.assertIn(f"Kept in the state folder as {bad[1]}", self.read(self.svc.log("service").path))

    def test_changes_says_what_was_set_aside(self):
        """1.3.1 (W8): only the log said that a staged change was left out"""
        self.start()
        self.set_password()
        note = lambda: S.set_aside_html(self.svc.changes_status()["set_aside"])                     # noqa: E731
        self.assertEqual(note(), "")
        self.cut_stage()
        self.make_plan(stage=False)
        name = next(f for f in os.listdir(self.svc.state_dir) if f.startswith("pending.bad-"))
        self.assertIn("A staged change was left out on ", note())
        self.assertIn(name, note())
        self.assertIn("id=set-aside", S.render_changes(self.svc.changes_status(), self.svc.change_choices()))
        at = self.svc.clock()
        with mock.patch.object(self.svc, "clock", lambda: at + datetime.timedelta(days=S.UNLISTED_SAID, minutes=5)):
            self.assertEqual(note(), "")                                      # a week later
        with mock.patch.object(self.svc, "apply_result", {"at": S.iso(at + datetime.timedelta(minutes=1))}):
            self.assertEqual(note(), "")                                      # an Apply since
        self.svc.stage({"kind": "decision", "key": "hevc_webdl_untouched", "enabled": True})
        self.assertEqual(note(), "")                                          # staged again

    def test_only_the_newest_set_aside_are_kept_and_none_is_lost_when_it_cant_move(self):
        self.start()
        at = self.svc.state_dir
        for i in range(1, 7):
            os.makedirs(os.path.join(at, f"pending.bad-2026010{i}-000000"))
        os.makedirs(os.path.join(at, "pending.bad-mine"))                    # not its own name: never touched
        self.cut_stage()
        with mock.patch.object(S.shutil, "move", side_effect=PermissionError(13, "Permission denied")):
            self.svc._refresh_pending([])
        self.assertEqual(list(self.svc.pending_files()), ["instances.json"])
        self.svc._refresh_pending([])
        self.assertEqual(self.svc.pending_files(), {})
        bad = sorted(f for f in os.listdir(at) if f.startswith("pending.bad-"))
        self.assertEqual((len(bad), bad[0], bad[-1]), (S.UNLISTED_KEEP + 1, "pending.bad-20260103-000000", "pending.bad-mine"))

    def test_a_change_being_staged_right_now_is_not_set_aside(self):
        """its files are written before its list: a plan that starts in between waits for the list"""
        self.start()
        real, plan = self.svc._write_json, []

        def slow(path, doc, *a, **k):
            if path.endswith("pending.json"):
                plan.append(threading.Thread(target=self.svc._refresh_pending, args=([],)))
                plan[0].start()
                plan[0].join(0.5)                       # it must still wait here
            return real(path, doc, *a, **k)
        with mock.patch.object(self.svc, "_write_json", slow):
            self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        plan[0].join(10)
        self.assertEqual([e["group"] for e in self.svc.pending_edits()], ["ZZNEW"])
        self.assertIn("rank-moves.json", self.svc.pending_files())

    def test_a_list_that_cant_be_read_now_drops_nothing(self):
        self.start()
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        real = S.Service._read_json

        def broken(p):
            if p.endswith("pending.json"):
                raise PermissionError(13, "Permission denied", p)
            return real(p)
        with mock.patch.object(S.Service, "_read_json", staticmethod(broken)):
            self.svc._refresh_pending(self.svc.pending_edits())
        self.assertEqual([e["group"] for e in self.svc.pending_edits()], ["ZZNEW"])
        self.assertIn("rank-moves.json", self.svc.pending_files())

    def test_no_command_that_puts_an_old_file_back(self):
        """1.3.0 (S9-1): with or without a login, the printed command isn't shown once a live file changed"""
        self.start()
        self.make_plan()
        self.assertIn("Or run it on the server", self.req("GET", "/changes")[1].decode())       # no login: only the command
        with open(self.svc.moves_path, "w") as fh:
            json.dump({"schema": 1, "moves": {}, "_note": "edited by hand after the plan"}, fh)
        self.assertIn("needs a login", self.svc.apply_refusal())
        for login in (lambda: {}, self.set_password):
            ck = login()
            body = self.req("GET", "/changes", ck)[1].decode()
            self.assertNotIn("Or run it on the server", body)
            self.assertIn("The command for the server waits for a new plan too", body)

    def test_running_the_plan_again_clears_a_changed_file(self):
        self.start()
        self.set_password()
        self.make_plan()
        with open(self.svc.moves_path, "w") as fh:
            json.dump({"schema": 1, "moves": {}, "_note": "edited by hand after the plan"}, fh)
        self.assertIn("rank-moves.json changed since the plan", self.svc.apply_refusal())
        cs = self.svc.changes_status()
        self.assertEqual(S.plan_freshness(cs, cs["plan"])[0], "stale")      # never "current", "ready" beside a refusal
        self.assertEqual(S.changes_plan_state(cs)["step"], "plan")
        self.make_plan(stage=False)
        self.assertIsNone(self.svc.apply_refusal())
        planned = json.loads(self.read(self.svc.plan_result["moves"]))
        self.assertEqual(planned["_note"], "edited by hand after the plan")  # the hand edit is kept, not overwritten
        self.assertIn("ZZNEW", planned["moves"])

    def test_apply_has_a_time_limit(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.apply(ck, pid)

        def slow(name, args, log, should_abort=lambda: False):
            self.calls.append((name, args))
            self.svc.clock.advance(minutes=121)
            return (-15, ["apply ran"]) if should_abort() else (0, ["APPLIED"])
        self.svc.runner.run = slow
        self.svc.tick()
        ap = self.svc.apply_result
        self.assertEqual(ap["rc"], 124)
        self.assertIn("TIMED OUT", ap["summary"])
        self.assertEqual([n for n, _ in self.calls], ["apply"])
        self.assertTrue(self.svc.pending_files())                         # nothing promoted

    def test_healthz_while_apply_and_plan_run(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.apply(ck, pid)
        real, seen = self.svc.runner.run, []

        def run(name, args, log, should_abort=lambda: False):
            self.svc.last_tick = S.time.monotonic() - 1000                # busy in this job, not stuck
            seen.append((name, self.svc.healthz()))
            return real(name, args, log, should_abort)
        self.svc.runner.run = run
        self.svc.job_started = S.time.monotonic() - 10 ** 6               # left from a job long ago
        self.svc.tick()
        self.svc.job_started = S.time.monotonic() - 10 ** 6
        self.svc.run_plan()
        self.assertEqual([n for n, _ in seen], ["apply", "verify", "plan"])
        for name, (ok, why) in seen:
            self.assertTrue(ok, (name, why))

    def test_verify_after_apply_counts_as_verify(self):
        self.start()
        ck = self.set_password()
        self.svc.jobs["verify"] = {"rc": 1, "summary": "VERIFY FAILED"}       # an older verify failed
        self.svc.sweep["blocked"] = "verify failed (old)"
        pid = self.make_plan()
        self.apply(ck, pid)
        self.svc.tick()
        self.assertEqual(self.svc.jobs["verify"]["rc"], 0)
        self.assertTrue(self.svc.jobs["verify"]["passed"])
        self.assertIsNone(self.svc.sweep["blocked"])
        self.assertNotIn("no passing config check", self.svc.queue_apply_hold() or "")
        # and a failing one blocks the sweep and opens the problem
        self.svc.clock.advance(minutes=5)
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "sev"})
        pid = self.make_plan(stage=False)
        self.rcs["verify"] = 1
        self.apply(ck, pid)
        self.svc.tick()
        self.assertEqual(self.svc.jobs["verify"]["rc"], 1)
        self.assertIn("verify failed", self.svc.sweep["blocked"])
        self.assertIn("verify failed", self.svc.problems)

    def test_a_stop_during_the_check_after_apply_is_no_failure(self):
        """1.1.6 (C1-2): the container stops while the config check after Apply runs: nothing failed. The search and the
        removals stay held, and the check runs again after the start"""
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.rcs["verify"] = -15
        self.apply(ck, pid)
        self.svc.begin_shutdown()
        self.svc.run_apply()
        res = self.svc.apply_result
        self.assertEqual((res["rc"], res["verify_rc"]), (0, None))
        self.assertNotIn("verify failed", self.svc.problems)
        self.assertNotIn("apply from the page failed", self.svc.problems)
        self.assertEqual(self.svc.sweep["blocked"], S.CHECK_STALE_BLOCK)
        with open(self.svc.recheck_path) as fh:
            self.assertIn("verify", json.load(fh)["due"])

    def test_tick_claims_apply_under_the_lock(self):
        self.start()
        ck = self.set_password()
        pid = self.make_plan()
        self.apply(ck, pid)
        seen = []

        def run_apply():
            seen.append(self.svc.running)
            with self.assertRaises(ValueError):                           # a second Apply in the gap
                self.svc.queue_apply(pid, "second")
        self.svc.run_apply = run_apply
        self.svc.tick()
        self.assertEqual(seen, ["apply"])


if __name__ == "__main__":
    unittest.main()
