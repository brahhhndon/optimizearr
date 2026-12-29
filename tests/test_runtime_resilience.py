"""The service and sweep survive clock jumps, signals, a second container, a full disk and killed writes.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import datetime, json, os, signal, socket, subprocess, sys, tempfile, threading, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402


class FakeSweepProc:
    """a sweep that keeps running until a test ends it"""
    def __init__(self):
        self.rc, self.lines = None, []

    def poll(self):
        return self.rc

    def snapshot(self):
        return list(self.lines)


class SideTasks(C.ServiceBase):
    def test_a_weekly_report_that_cant_be_written_stops_no_job(self):
        self.clock.t = datetime.datetime(2026, 12, 6, 9, 30)                  # a Sunday, past weekly_at
        svc = self.service({"drift": {"every_hours": 6}})
        svc.last_weekly = "2026-11-29T09:30:00"
        reports = os.path.join(self.cfg["state_dir"], "reports")
        with open(reports, "w") as fh:                                         # a file where the folder goes
            fh.write("x")
        svc.tick()
        self.assertEqual(self.runner.calls, ["drift"])                         # the job still ran
        self.assertIn("weekly report", svc.side_retry)
        tries = []
        svc.weekly_report = lambda now, due: tries.append(now)
        self.clock.advance(minutes=30)
        svc.tick()
        self.assertEqual(tries, [])                                            # waits out its retry time
        self.clock.advance(minutes=31)
        svc.tick()
        self.assertEqual(len(tries), 1)
        self.assertNotIn("weekly report", svc.side_retry)
        with open(os.path.join(self.cfg["state_dir"], "logs", "service.log")) as fh:
            self.assertIn("weekly report failed", fh.read())

    def test_a_failing_digest_or_promotion_is_logged_not_raised(self):
        svc = self.service({"drift": {"every_hours": 6}})

        def boom(*a):
            raise RuntimeError("bad")
        svc._maybe_digest = boom
        svc.pending_promoted = boom
        svc.tick()
        self.assertEqual(self.runner.calls, ["drift"])
        self.assertIn("digest", svc.side_retry)
        self.assertIn("pending_promoted", svc.side_retry)


class ClockJumps(C.ServiceBase):
    def test_clock_set_back_reschedules_every_job(self):
        self.clock.t = datetime.datetime(2027, 12, 4, 12, 0)                   # started with the clock a year ahead
        svc = self.service({"drift": {"every_hours": 6}, "verify": {"at": "03:30"}})
        svc.tick()
        self.assertEqual(self.runner.calls, ["drift"])
        svc.run_now_at["audit"] = self.clock.t
        self.clock.t = datetime.datetime(2026, 12, 4, 12, 0)                   # NTP corrects it
        svc.tick()
        self.assertLessEqual(svc.next["drift"], self.clock.t + datetime.timedelta(hours=6))
        self.assertLessEqual(svc.next["verify"], self.clock.t + datetime.timedelta(days=1))
        self.assertLessEqual(svc.run_now_at["audit"], self.clock.t)
        self.clock.advance(hours=6, minutes=1)
        svc.tick()
        self.assertEqual(self.runner.calls, ["drift", "drift"])                # runs again on the corrected clock
        with open(os.path.join(self.cfg["state_dir"], "logs", "service.log")) as fh:
            self.assertIn("the clock went back", fh.read())

    def test_a_button_waits_no_longer_than_its_own_limit(self):
        """1.3.0 (S9-2): pressed by the wrong clock, it was refused until that time came round"""
        svc = self.service({})
        svc.tick()
        f = {"do": "search", "instance": "radarr", "item": "7"}
        svc.act_runner = lambda args, limit, **kw: types.SimpleNamespace(returncode=0, stdout='{"ok": true, "message": "ok"}', stderr="")
        svc.act(dict(f))
        svc.act_times.extend([self.clock.t] * S.ACT_BURST[0])
        self.clock.advance(hours=-3)
        svc.tick()
        self.clock.advance(seconds=S.ACT_BURST[1] + S.ACT_EVERY + 1)
        svc.act(dict(f))                                                         # not refused

    def test_the_hour_that_comes_twice_runs_a_job_once(self):
        """1.3.0 (C12-4): clocks go back at 02:00 on 2026-11-01 in New York"""
        was = os.environ.get("TZ")

        def back():
            os.environ.pop("TZ", None) if was is None else os.environ.__setitem__("TZ", was)
            time.tzset()
        self.addCleanup(back)
        os.environ["TZ"] = "America/New_York"
        time.tzset()
        d = datetime.datetime
        self.clock.t = d(2026, 11, 1, 1, 20)
        svc = self.service({"drift": {"at": "01:30"}, "audit": {"cron": "35 1 * * *"}, "verify": {"at": "03:30"}, "fleet": {"every_hours": 1}})
        svc.jobs["fleet"]["last"] = S.iso(self.clock.t)
        svc.next["fleet"] = d(2026, 11, 1, 2, 20)
        svc.tick()
        self.clock.t = d(2026, 11, 1, 1, 58)
        svc.tick()
        svc.tick()
        self.assertEqual(sorted(self.runner.calls), ["audit", "drift"])
        self.clock.t = d(2026, 11, 1, 1, 3, fold=1)
        svc.tick()
        self.assertEqual((svc.next["drift"], svc.next["audit"]), (d(2026, 11, 2, 1, 30), d(2026, 11, 2, 1, 35)))
        self.assertEqual(svc.next["verify"], d(2026, 11, 1, 3, 30))
        self.assertLessEqual(svc.next["fleet"], d(2026, 11, 1, 2, 3))               # every hour: from now, not an hour longer
        self.clock.t = d(2026, 11, 1, 1, 50, fold=1)
        svc.tick()
        self.assertEqual(sorted(self.runner.calls), ["audit", "drift"])
        with open(os.path.join(self.cfg["state_dir"], "logs", "service.log")) as fh:
            self.assertNotIn("the clock went back", fh.read())
        self.assertFalse(S.clocks_changed_back(d(2026, 11, 1, 5, 0), d(2026, 11, 1, 1, 3, fold=1)))      # more than the change
        self.assertFalse(S.clocks_changed_back(d(2026, 11, 1, 1, 58), d(2026, 11, 1, 1, 3)))             # someone set it

    def housekeeping(self):
        """a service with old and new state files and a Hide that has 20 days left"""
        svc = self.service({})
        sd, t = svc.state_dir, self.clock.t
        os.makedirs(os.path.join(sd, "journals"), exist_ok=True)
        near = [f"journals/actions-{t:%Y%m%d}.jsonl", f"audit-{t:%Y%m%d}-040000.md", f"plan-{t:%Y%m%d}-040000.json"]
        old = "audit-20200101-040000.md"
        for f in [*near, old]:
            open(os.path.join(sd, f), "w").close()
        svc.ignored["area:lib:x"] = S.iso(t + datetime.timedelta(days=20))
        svc.ignored_for["area:lib:x"] = "file:1"
        there = lambda: [f for f in [*near, old] if os.path.exists(os.path.join(sd, f))]
        return svc, near, old, there

    def night(self, svc, **ahead):
        """one audit's cleanup and the save after it, `ahead` of the right time"""
        right = self.clock.t
        self.clock.t += datetime.timedelta(**ahead)
        svc.housekeep()
        svc.save()
        self.clock.t = right

    def test_a_clock_a_year_ahead_for_one_night_removes_nothing(self):
        """1.2.11 (C2-3): journals, audit, plan and Hide are all still there once the clock is right again"""
        svc, near, old, there = self.housekeeping()
        self.night(svc)
        self.assertEqual(there(), [*near, old])                                  # the first night after the update: not known yet
        self.clock.advance(days=1)
        self.night(svc)
        self.assertEqual(there(), near)
        open(os.path.join(svc.state_dir, old), "w").close()
        self.clock.advance(days=1)
        self.night(svc, days=365)
        self.assertNotIn("area:lib:x", svc.ignored)                              # by that clock its time is over
        self.night(svc, days=365, hours=2)                                       # a second audit that night: still nothing
        self.assertEqual(there(), [*near, old])
        with open(svc.state_path) as fh:
            self.assertIn("area:lib:x", json.load(fh)["hides_over"])
        self.clock.advance(days=1)
        svc2 = self.service({})            # a restart with the clock right again
        self.assertIn("area:lib:x", svc2.ignored)
        self.assertEqual(svc2.ignored_for, {"area:lib:x": "file:1"})
        self.night(svc2)
        self.assertEqual(there(), [*near, old])
        self.assertIn("area:lib:x", svc2.ignored)
        self.clock.advance(days=1)
        self.night(svc2)                                                         # the next normal night cleans
        self.assertEqual(there(), near)
        self.assertIn("area:lib:x", svc2.ignored)
        self.clock.advance(days=20)
        self.night(svc2)
        self.assertEqual((svc2.ignored, list(svc2.hides_over)), ({}, ["area:lib:x"]))
        self.clock.advance(days=1)
        self.night(svc2)
        self.assertEqual((svc2.hides_over, svc2.ignored_for), ({}, {}))          # and a Hide whose time is over goes then

    def test_which_nights_may_clean_up(self):
        t = datetime.datetime(2026, 12, 8, 4, 0)

        def nights(*days):
            last, out = None, []
            for d in days:
                why, last = S.cleanup_due(json.loads(json.dumps(last)), t + datetime.timedelta(days=d))
                out.append(not why)
            return out
        self.assertEqual(nights(0, 1, 2, 3), [False, True, True, True])
        self.assertEqual(nights(0, 1, 4, 7.1, 8), [False, True, True, False, True])      # 3 days are fine, more are not
        self.assertEqual(nights(0, 1, 40, 41), [False, True, False, True])              # off for a month: one night later
        self.assertEqual(nights(0, 1, 366, 366.5, 2, 3), [False, True, False, False, False, True])
        self.assertEqual(nights(0, 1, 41, 92), [False, True, False, False])             # a long gap makes the next no usual one
        self.assertEqual(nights(0, 1, 41, 48, 88), [False, True, False, False, False])  # nor do two of different lengths
        self.assertEqual(nights(0, 7, 14, 21, 21.1, 28), [False, False, False, True, True, True])    # an audit that runs weekly
        self.assertEqual(nights(0, 31, 59, 90, 120), [False, False, False, True, True])              # monthly
        self.assertEqual(nights(0, 7, 14, 21, 386, 28, 35, 42, 49), [False, False, False, True, *[False] * 4, True])
        for bad in ("x", [], {"at": 3}, {"at": "x"}, {"at": S.iso(t), "gaps": "x", "held": 5}, {"at": S.iso(t), "gaps": ["x", 7, None]}):
            S.cleanup_due(bad, t)

    def test_the_log_says_why_nothing_was_removed(self):
        svc, _near, _old, _there = self.housekeeping()

        def said(**ahead):
            p = os.path.join(svc.state_dir, "logs", "service.log")
            n = os.path.getsize(p) if os.path.exists(p) else 0
            self.night(svc, **ahead)
            with open(p) as fh:
                fh.seek(n)
                return fh.read()
        self.assertIn("isn't known yet", said())
        self.assertIn("it waits 20 hours from 1", said(hours=1))
        self.clock.advance(days=1)
        said()
        self.assertIn("the last audit was 365 days ago", said(days=365))
        self.assertIn("later than now", said())
        svc.svc["retention"] = None                                              # off: nothing would have been removed
        self.assertNotIn("nothing removed", said())

    def test_the_hides_are_cleaned_up_under_the_lock(self):
        svc = self.housekeeping()[0]
        self.night(svc)
        self.clock.advance(days=1)
        held, real = [], svc.lock

        class Hides(dict):
            def __setitem__(s, k, v):
                held.append(real._is_owned())
                dict.__setitem__(s, k, v)
        svc.folder_hides = Hides(before={}, whole=[])
        svc.housekeep()
        self.assertEqual(held, [True])

    def test_a_few_seconds_back_changes_nothing(self):
        svc = self.service({"drift": {"every_hours": 6}})
        svc.tick()
        nxt = dict(svc.next)
        self.clock.t -= datetime.timedelta(seconds=30)
        svc.tick()
        self.assertEqual(svc.next, nxt)

    def test_a_wall_clock_stepped_forward_is_not_a_timeout(self):
        svc = self.service({"queue-clean": {"every_hours": 0.5, "timeout_min": 30}})
        clock = self.clock
        svc.mono = lambda: 1000.0                                               # no real time passes

        def jump(name, args, log, should_abort=lambda: False):
            clock.advance(hours=2)                                              # NTP steps the wall clock
            return (-15, ["killed"]) if should_abort() else (0, ["QUEUE CLEAN: done"])
        svc.runner.run = jump
        self.assertEqual(svc.run_job("queue-clean"), 0)
        self.assertFalse(svc.jobs["queue-clean"]["summary"].startswith("TIMED OUT"))
        self.assertEqual(svc.jobs["queue-clean"]["duration"], 0)


class DailyNews(C.ServiceBase):
    def test_a_daily_check_that_ends_earlier_still_pushes(self):
        """1.3.0 (C12-5): the same news went to the digest on days the check was quicker"""
        svc = self.service({})
        self.assertTrue(svc.alert("new groups", "one"))
        self.clock.advance(hours=6)
        self.assertFalse(svc.alert("new groups", "two"))
        self.clock.advance(hours=17, minutes=55)
        self.assertTrue(svc.alert("new groups", "three"))


class Signals(C.ServiceBase):
    def test_the_handler_only_sets_a_flag_and_the_loop_shuts_down(self):
        svc = self.service({"drift": {"every_hours": 6}})
        svc.signaled = True                                                    # what the handler does
        self.assertIsNone(svc.shutdown_at)
        svc.tick()
        self.assertIsNotNone(svc.shutdown_at)
        self.assertEqual(self.runner.calls, [])                                 # no job starts after it

    def test_a_running_job_sees_the_signal(self):
        svc = self.service({"queue-clean": {"every_hours": 0.5}})
        seen = []

        def run(name, args, log, should_abort=lambda: False):
            svc.signaled = True
            should_abort()
            seen.append(svc.shutdown_at)
            return 0, ["QUEUE CLEAN: done"]
        svc.runner.run = run
        svc.run_job("queue-clean")
        self.assertIsNotNone(seen[0])

    def test_main_installs_flag_only_handlers(self):
        src = _testenv.service_source()
        body = src[src.index("\ndef main(argv=None):"):]
        self.assertLess(body.index("signal.signal(signal.SIGTERM, stop)"), body.index("ap = argparse"))   # first of all
        stop, svc = S.StopFlag(), mock.Mock(signaled=False)
        stop.watch(svc)
        self.assertFalse(svc.signaled)
        stop(signal.SIGTERM, None)
        self.assertTrue(svc.signaled)
        self.assertEqual(svc.mock_calls, [])                                   # a flag only: no lock, no call
        late = mock.Mock(signaled=False)
        stop.watch(late)                                                       # it came while the Service was built
        self.assertTrue(late.signaled)


EARLY = """
import os, signal, sys
sys.path.insert(0, {root!r})
import service as S
at, real = {at!r}, {{}}
def stop_at(owner, name):
    fn = getattr(owner, name)
    def hit(*a, **k):
        os.kill(os.getpid(), signal.SIGTERM)
        return fn(*a, **k)
    setattr(owner, name, hit)
owner, _, name = at.rpartition(".")
stop_at(getattr(S, owner) if owner else S, name)
S.Service.tick = lambda self: print("A JOB LOOP RAN", flush=True)
sys.exit(S.main(["--config", {config!r}, "--port", "0"]))
"""


class StopWhileStarting(C.ServiceBase):
    """1.1.6 (S4-1): a stop at any moment of the start ends the service cleanly, and nothing it would do later runs"""

    def start(self, args):
        with socket.socket() as free:          # --port 0 means the config's port: a free one, never 8484 (it may be in use)
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        self.cfg["service"] = {"bind": "127.0.0.1", "port": port, "jobs": {}}
        I.wjson(self.cpath, self.cfg)
        p = subprocess.Popen([sys.executable] + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, env=dict(os.environ, OPTIMIZEARR_TOKEN=""))
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def test_at_each_step_of_the_start(self):
        for at in ("config_state_dir", "take_service_lock", "Service.queue_after_update", "Service._recheck_init",
                   "statedb.drop_old_snapshots", "make_server", "Service.login_choice", "start_cfcache"):
            with self.subTest(at=at):
                out, _ = self.start(["-c", EARLY.format(root=os.path.dirname(HERE), at=at, config=self.cpath)]).communicate(timeout=60)
                self.assertEqual(out.strip().splitlines()[-1:], ["stopped"], out)
                self.assertNotIn("A JOB LOOP RAN", out)

    def test_the_program_itself_while_it_still_loads(self):
        """python3 service.py, stopped before main() has run: the signal waits for the handlers"""
        code = ("import os, runpy, signal, sys\n"
                "import importlib.machinery as m\n"
                "real, n = m.SourceFileLoader.get_code, []\n"
                "def get_code(self, name):\n"
                "    if name == 'service_parts.02_service':\n"
                "        os.kill(os.getpid(), signal.SIGTERM)\n"
                "    return real(self, name)\n"
                "m.SourceFileLoader.get_code = get_code\n"
                f"sys.argv = ['service.py', '--config', {self.cpath!r}, '--port', '0']\n"
                f"runpy.run_path({os.path.join(os.path.dirname(HERE), 'service.py')!r}, run_name='__main__')\n")
        p = self.start(["-c", code])
        out, _ = p.communicate(timeout=60)
        self.assertEqual((p.returncode, out.strip().splitlines()[-1:]), (0, ["stopped"]), out)

    def test_a_running_service_still_stops(self):
        p = self.start([os.path.join(os.path.dirname(HERE), "service.py"), "--config", self.cpath, "--port", "0"])
        for line in p.stdout:
            if "status page on port" in line:
                break
        p.send_signal(signal.SIGTERM)
        out = p.stdout.read()
        self.assertEqual((p.wait(60), out.strip().splitlines()[-1:]), (0, ["stopped"]), out)

    def test_a_restart_never_starts_over_after_a_stop(self):
        calls = []
        with mock.patch("sys.stdout"):
            rc = S.restart_service(mock.Mock(signaled=True), mock.Mock(), mock.Mock(), [],
                                   execv=lambda *a: calls.append(a), sleep=lambda s: None)
        self.assertEqual((rc, calls), (0, []))

    def test_a_stop_in_the_last_instant_before_a_restart_is_not_lost(self):
        """1.1.6: the signals are held before the look at the flag, so one that lands in between is seen or waits"""
        svc, execs = mock.Mock(signaled=False), []

        def hold(on):
            svc.signaled = True                         # it landed right before the hold
        with mock.patch("sys.stdout"), mock.patch.object(S, "hold_stop_signals", hold), \
                mock.patch.object(S.os, "execv", lambda *a: execs.append(a)):
            rc = S.restart_service(svc, mock.Mock(), mock.Mock(), [], execv=S.os.execv, sleep=lambda s: None)
        self.assertEqual((rc, execs), (0, []))


class StopMidway(C.ServiceBase):
    def test_a_plan_ended_by_the_stop_keeps_the_last_one_and_runs_again(self):
        """1.1.6 (C1-2)"""
        svc = self.service({})
        svc.plan_result = good = {"at": "2026-12-04T11:00:00", "rc": 0, "file": "/x/plan.json"}
        self.runner.rcs["plan"] = -15
        svc.begin_shutdown()
        svc.run_plan()
        self.assertEqual(svc.plan_result, good)
        again = self.service({})
        self.assertEqual(again.queue, ["plan"])
        self.assertEqual(again.plan_result, good)
        again.run_plan()
        again.save()
        self.assertEqual(self.service({}).queue, [])                           # once
        svc = self.service({})                                                 # its own failure is still one
        self.runner.rcs["plan"] = -15
        svc.run_plan()
        self.assertEqual(svc.plan_result["rc"], -15)

    def test_turning_the_check_off_while_the_search_ends_for_it(self):
        """1.1.6 (C1-4): the search isn't left paused for a check that will never run"""
        svc = self.service({"sweep": {"enabled": True}, "verify": {"at": "03:30"}})
        svc.queue.append("verify")
        svc.sweep["stopping_for_verify"] = True
        svc._unqueue("verify")
        self.clock.advance(hours=1)
        svc._sweep_maybe_start(self.clock())
        self.assertEqual(svc.sweep["state"], "running")

    def test_stopped_with_the_check_off_promises_nothing(self):
        """1.1.6 (C1-5)"""
        for off in (True, False):
            svc = self.service({"sweep": {"enabled": True}, "verify": {"enabled": not off, "at": "03:30"}})
            svc.request_stop(by_user=True)
            svc._sweep_maybe_start(self.clock())
            said = S.sweep_reason_words(svc.sweep["state"], svc.sweep["reason"])
            self.assertEqual(said[0], "stopped by you")
            self.assertEqual("nothing starts it again" in said[1], off, said)
            self.assertEqual("next nightly config check" in said[1], not off, said)
            svc.sweep["user_stopped"] = False
            svc.save()

    def test_a_stop_by_signal_on_a_full_disk_is_no_error(self):
        """1.1.6 (C1-7): sweep.stop can't be written, so the service ends the search itself"""
        for asked in (True, False):
            svc = self.service({"sweep": {"enabled": True}, "verify": {"at": "03:30"}})
            svc.problems, svc.sweep["blocked"] = {}, None
            p = svc.sweep["proc"] = C.FakeProc()
            p.lines = ["checking radarr"]
            if asked:
                gone = os.path.join(self.tmp, "no-such-folder", "sweep.stop")
                with mock.patch.object(S.Service, "stop_file", gone):
                    svc.request_stop()
            p.rc = -15
            svc._sweep_poll(self.clock())
            self.assertEqual(svc.sweep["blocked"] is None, asked)
            self.assertEqual("sweep stopped on an error" not in svc.problems, asked)


class SecondContainer(C.ServiceBase):
    def test_a_second_service_leaves_the_first_ones_sweep_stop(self):
        svc = self.service({})
        stop = svc.stop_file
        held = S.take_service_lock(svc.state_dir)
        self.addCleanup(held.close)
        with open(stop, "w") as fh:
            fh.write("service\n")
        with mock.patch("sys.stderr"):
            rc = S.main(["--config", self.cpath, "--port", "0"])
        self.assertEqual(rc, 2)
        self.assertTrue(os.path.exists(stop))

    def test_tick_asks_again_when_sweep_stop_was_removed(self):
        self.clock.t = datetime.datetime(2026, 12, 4, 3, 31)
        svc = self.service({"verify": {"at": "03:30"}, "drift": {"enabled": False}})
        svc.sweep["proc"] = FakeSweepProc()
        svc.queue.append("verify")
        svc.tick()
        self.assertTrue(os.path.exists(svc.stop_file))
        os.remove(svc.stop_file)                                    # a second container starting removed it
        svc.tick()
        self.assertTrue(os.path.exists(svc.stop_file))

    def test_config_state_dir(self):
        self.assertIsNone(S.config_state_dir(os.path.join(self.tmp, "missing.json")))
        p = os.path.join(self.tmp, "c.json")
        with open(p, "w") as fh:
            json.dump({"state_dir": "/x/state"}, fh)
        self.assertEqual(S.config_state_dir(p), "/x/state")


class SweepConfigChange(C.ServiceBase):
    def test_a_changed_sweep_block_restarts_a_running_sweep(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.sweep["proc"] = FakeSweepProc()
        self.cfg["sweep"] = dict(self.cfg.get("sweep") or {}, max_searches_per_day=3)
        I.wjson(self.cpath, self.cfg)
        os.utime(self.cpath, (1, 1))
        svc._maybe_reload(self.clock())
        self.assertTrue(os.path.exists(svc.stop_file))


class IgnoredRace(C.ServiceBase):
    def test_expired_ignores_are_pruned_and_writes_take_the_lock(self):
        svc = self.service({})
        now = self.clock()
        svc.ignored = {"a": "forever", "b": S.iso(now - datetime.timedelta(days=1)),
                       "c": S.iso(now + datetime.timedelta(days=1)), "d": "junk"}
        svc.save()
        self.assertEqual(set(svc.ignored), {"a", "c"})
        held = []
        real = svc.lock

        class Rec:
            def __enter__(s):
                held.append(True)
                return real.__enter__()

            def __exit__(s, *a):
                return real.__exit__(*a)
        svc.lock = Rec()
        svc.ignore_fix("area:lib:x", "7")
        self.assertTrue(held)
        self.assertIn("area:lib:x", svc.ignored)


class Retention(unittest.TestCase):
    def test_a_row_of_quick_saves_keeps_the_config_from_before_it(self):
        t0 = datetime.datetime(2026, 12, 1, 9, 0)
        name = lambda t: f"instances-{t:%Y%m%d-%H%M%S}.json"
        old = [name(t0 + datetime.timedelta(days=i)) for i in range(5)]
        t1 = t0 + datetime.timedelta(days=6)
        row = [name(t1 + datetime.timedelta(seconds=i)) for i in range(60)]
        names = list(old)
        for n in row:                                                # as saves do: one more, then the pruning
            names = [x for x in names + [n] if x not in S.config_copies_gone(names + [n])]
        self.assertEqual(names, old + row[:1] + row[-20:])
        # spread out, the newest 20 are kept as before, and never more than 30 in all
        day = [name(t0 + datetime.timedelta(days=i)) for i in range(40)]
        self.assertEqual(S.config_copies_gone(day), day[:20])

    def test_hours_of_saves_are_one_run(self):
        """R3-2: the gaps the pruning leaves in a long run never read as new runs, which pushed out its first copy"""
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        svc = types.SimpleNamespace(state_dir=d)
        t = datetime.datetime(2026, 12, 1, 9, 0)
        keep = lambda when: S.Service._keep_config_copy(svc, "{}", "instances", when)
        day_before = keep(t)
        for step, n in ((60, 180), (300, 60)):
            with self.subTest(every=step):
                t += datetime.timedelta(days=1)
                first = keep(t)
                for i in range(1, n):
                    keep(t + datetime.timedelta(seconds=step * i))
                left = sorted(os.listdir(os.path.join(d, "config-backups")))
                self.assertIn(first, left)
                self.assertIn(day_before, left)
                self.assertLessEqual(len(left), S.CONFIG_BACKUPS_KEEP + S.CONFIG_RUNS_KEEP)

    def test_day_stamped_journals_are_pruned_and_30_days_always_kept(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        jd = os.path.join(d, "journals")
        os.makedirs(jd)
        for f in ("actions-20250101.jsonl", "sweep-repairs-20250101.jsonl", "actions-20261201.jsonl",
                  "labels-20250101-120000.jsonl", "sweep-repairs.jsonl", "notes.jsonl"):
            open(os.path.join(jd, f), "w").close()
        now = datetime.datetime(2026, 12, 8, 12, 0)
        ret = dict(S.RETENTION_DEFAULT, journals_days=30)
        gone = {os.path.basename(p) for p in S.retention_plan(d, ret, now)}
        self.assertEqual(gone, {"actions-20250101.jsonl", "sweep-repairs-20250101.jsonl",
                                "labels-20250101-120000.jsonl"})
        ret["journals_days"] = 1                                     # a lower setting never goes under 30 days
        gone = {os.path.basename(p) for p in S.retention_plan(d, ret, now)}
        self.assertNotIn("actions-20261201.jsonl", gone)

    def test_journal_tail_is_read_without_the_whole_file(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, "big.jsonl")
        with open(p, "w") as fh:
            for i in range(5000):
                fh.write(json.dumps({"i": i}) + "\n")
        lines = S.tail_lines(p, 3, max_bytes=200)
        self.assertEqual([json.loads(x)["i"] for x in lines], [4997, 4998, 4999])
        self.assertTrue(all(x.endswith("\n") for x in lines))

    def journals(self, n, rows, size):
        """a state folder with n journals of so many rows of about size bytes"""
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        os.makedirs(os.path.join(d, "journals"))
        text = "".join(json.dumps({"at": f"2026-12-05T{i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d}", "phase": "ok", "pad": "x" * size})
                       + "\n" for i in range(rows))
        for i in range(n):
            with open(os.path.join(d, "journals", f"res-label-202612{i // 24 + 1:02d}-{i % 24:02d}0000.jsonl"), "w") as fh:
                fh.write(text)
        return d

    def test_long_rows_dont_hide_the_newest_thousand(self):
        """1.3.0: only the last 1 MB was read, about 165 of these rows"""
        rows, files = S.journal_rows(self.journals(1, 1270, 6000), 1000)
        self.assertEqual((len(rows), files[0]["writes"], files[0]["more"], files[0]["from"]), (1000, 1000, True, "2026-12-05T00:04:30"))
        rows, files = S.journal_rows(self.journals(1, 1000, 100), 1000)
        self.assertEqual((len(rows), files[0]["more"], files[0]["from"]), (1000, False, "2026-12-05T00:00:00"))

    def test_a_page_reads_so_much_and_no_more(self):
        d, mb, real, used = self.journals(12, 260, 40000), 1 << 20, S.tail_read, []

        def count(*a):
            got = real(*a)
            used.append(got[2])
            return got
        with mock.patch.object(S, "tail_read", count):
            _rows, files = S.journal_rows(d, 1000)
        self.assertEqual(used, [8 * mb] * 4 + [mb] * 8)              # the newest get the room, each of the others 1 MB
        self.assertTrue(all(f["more"] and f["writes"] for f in files))

    def test_tail_read_at_its_edges(self):
        p = os.path.join(self.journals(0, 0, 0), "x.jsonl")
        for data, limit, want, more in ((b"", 3, [], False), (b"a\nb\nc\n", 3, ["a\n", "b\n", "c\n"], False),
                                        (b"a\nb\nc\n", 2, ["b\n", "c\n"], True), (b"a\nb\nc", 2, ["b\n", "c"], True),
                                        (b"a" * 9 + b"\nb\n", 2, ["a" * 9 + "\n", "b\n"], False), (b"a" * 99, 2, [], True),
                                        ("a\u2028b\nc\n".encode(), 2, ["a\u2028b\n", "c\n"], False)):
            with open(p, "wb") as fh:
                fh.write(data)
            for step in (1, 4, 100):
                got = S.tail_read(p, limit, 40, step)
                self.assertEqual(got[:2], (want, more), (data, step))
                self.assertLessEqual(got[2], 40)

    def test_a_damaged_last_line_hides_none_before_it(self):
        d = self.journals(1, 3, 10)
        p = os.path.join(d, "journals", os.listdir(os.path.join(d, "journals"))[0])
        for bad in (b'{"at": "2026-12-05T01:0', b"\x00" * 5000, b"\xff\xfe{"):
            with open(p, "rb") as fh:
                good = b"".join(fh.readlines()[:3])
            with open(p, "wb") as fh:
                fh.write(good + bad)
            self.assertEqual(len(S.journal_rows(d, 1000)[0]), 3, bad[:9])


class WritesThatSurviveKills(C.ServiceBase):
    def test_tmp_leftovers_of_dead_writers_are_removed_at_start(self):
        sd = self.cfg["state_dir"]
        os.makedirs(os.path.join(sd, "journals"), exist_ok=True)
        dead = os.path.join(sd, "sweep-state.json.tmp999999999")
        dead2 = os.path.join(sd, "journals", "x.json.tmp999999998")
        live = os.path.join(sd, f"meta.json.tmp{os.getpid()}")
        other = os.path.join(sd, "notes.tmp")
        for p in (dead, dead2, live, other):
            open(p, "w").close()
        self.service({})
        self.assertFalse(os.path.exists(dead))
        self.assertFalse(os.path.exists(dead2))
        self.assertTrue(os.path.exists(live))                                  # its writer is alive
        self.assertTrue(os.path.exists(other))                                 # not that name shape

    def test_secrets_are_flushed_before_the_rename(self):
        svc = self.service({})
        calls = []
        real = os.fsync
        with mock.patch.object(S.os, "fsync", side_effect=lambda fd: (calls.append(fd), real(fd))):
            svc._save_store({"page": None})
        self.assertGreaterEqual(len(calls), 1)

    def test_quick_saves_do_not_push_out_older_config_backups(self):
        svc = self.service({})
        first = svc._keep_config_copy('{"n": 0}', "instances", self.clock() - datetime.timedelta(days=2))
        row = [svc._keep_config_copy('{"n": 1}', "instances", self.clock() + datetime.timedelta(seconds=i)) for i in range(30)]
        kept = sorted(os.listdir(os.path.join(self.cfg["state_dir"], "config-backups")))
        self.assertEqual(kept, [first, row[0]] + row[-20:])

    def test_a_failed_config_backup_leaves_no_file(self):
        svc = self.service({})
        bdir = os.path.join(self.cfg["state_dir"], "config-backups")
        with mock.patch.object(S.os, "fsync", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(OSError):
                svc._keep_config_copy('{"a": 1}', "instances", self.clock())
        self.assertEqual([f for f in os.listdir(bdir) if f.startswith("instances-")], [])


class SweepState(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "sweep-state.json")

    def write(self, text):
        with open(self.path, "w") as fh:
            fh.write(text)

    def test_an_unreadable_file_stops_the_sweep_and_stays(self):
        for text in ("{broken", '{"radarr:1:": "x"}', '"a string"'):
            self.write(text)
            with self.assertRaises(T.Abort):
                T.load_sweep_state(self.path)
            self.assertTrue(os.path.exists(self.path))

    def test_a_dry_run_moves_nothing(self):
        self.write(json.dumps([{"id": 5}]))
        self.assertEqual(_testenv.quiet(T.load_sweep_state, self.path, dry_run=True), {})
        self.assertTrue(os.path.exists(self.path))


class GrabLoopsSeen(unittest.TestCase):
    def test_current_loops_are_never_dropped_by_the_cap(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, "grab-loops-seen.json")
        t = 1_800_000_000.0
        T.write_json_atomic(p, {f"sonarr|{i:05d}": t - i for i in range(T.GRAB_LOOP_KEEP + 50)})
        cur = {"radarr|1"}                                       # sorts before every sonarr key
        old = T.update_grab_loops_seen(p, cur, t_now=t)
        self.assertNotIn("radarr|1", old)                        # new this run: alerted once
        old = T.update_grab_loops_seen(p, cur, t_now=t + 60)
        self.assertIn("radarr|1", old)                           # still going: not new again
        with open(p) as fh:
            kept = json.load(fh)
        self.assertLessEqual(len(kept), T.GRAB_LOOP_KEEP)
        self.assertIn("sonarr|00000", kept)                      # the newest others kept

    def test_old_ones_expire_and_the_old_list_is_read(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        p = os.path.join(d, "g.json")
        t = 1_800_000_000.0
        T.write_json_atomic(p, {"a|1": t - 100 * 86400, "a|2": t - 86400})
        T.update_grab_loops_seen(p, set(), t_now=t)
        with open(p) as fh:
            self.assertEqual(set(json.load(fh)), {"a|2"})
        T.write_json_atomic(p, ["b|1"])
        self.assertIn("b|1", T.update_grab_loops_seen(p, set(), t_now=t))


class ArrtoolSigterm(unittest.TestCase):
    def test_the_handler_raises_and_main_returns_143(self):
        with self.assertRaises(T.Terminated):
            T._on_sigterm(signal.SIGTERM, None)
        self.assertTrue(issubclass(T.Terminated, T.StopRequested))

        def term(model, a):
            raise T.Terminated("SIGTERM")
        with mock.patch.object(T, "cmd_drift", term), mock.patch("sys.stderr"):
            self.assertEqual(T.main(["--config", I.CONFIG, "drift"]), 143)

    def test_the_handler_is_installed_for_the_process_only(self):
        with open(T.__file__, encoding="utf-8") as fh:
            src = fh.read()
        # the script's entry (run_script, 1.1.0: arrtool_main.py calls it too) installs it; importing arrtool doesn't
        i = src.rindex('\nif __name__ == "__main__":')         # the module's own entry (the loader has one inside)
        self.assertIn("run_script()", src[i:i + 100])
        j = src.index("def run_script():")
        self.assertIn("signal.signal(signal.SIGTERM, _on_sigterm)", src[j:j + 600])


class SweepBatch(RV.Base):
    def ready(self):
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        for i, mid in enumerate((1, 2, 3)):
            self.radarr.files.append({"id": 40 + i, "movieId": mid, "size": 0.9e9, "releaseGroup": "NTb",
                                      "mediaInfo": I.mi("x264", "AAC")})

    def test_a_stop_between_searches_and_each_search_saved(self):
        self.ready()
        stop = os.path.join(self.model.state_dir, "sweep.stop")
        st_path = os.path.join(self.model.state_dir, "sweep-state.json")
        calls, on_disk = [], []
        real_log = T.log_sweep

        def search(model, cli, app, r, near):
            calls.append(T.target_key(r))
            if len(calls) == 1:
                open(stop, "w").close()                    # the service asks it to stop mid-batch
            return "searched", False, True

        def log(model, row):
            real_log(model, row)
        with mock.patch.object(T, "search_target", search), mock.patch.object(T, "log_sweep", log):
            orig = T.write_json_atomic

            def wj(path, data):
                orig(path, data)
                if path == st_path and calls:                  # the save before any search holds none
                    on_disk.append(dict(data))
            with mock.patch.object(T, "write_json_atomic", wj):
                rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)
        self.assertTrue(calls, "the fixture must give the sweep a target")
        self.assertEqual(len(calls), 1, out)                       # no second search after the stop
        self.assertIn(calls[0], on_disk[0])                        # saved right after the search, before the end
        self.assertIn("stop", out)


if __name__ == "__main__":
    unittest.main()
