"""1.1.3 (O-01): the main loop starts a waiting job about a second after it can, an idle service keeps its 20 s, and a
tick that fails or waits never spins. Offline, a fake runner. Run from the tool folder:
    python3 -m unittest discover -s tests -v"""
import datetime, os, sys, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402


class LoopWait(C.ServiceBase):
    """service.main's wait between two ticks (loop_wait)"""

    def setUp(self):
        super().setUp()
        self.clock.t = datetime.datetime(2026, 12, 4, 12, 0)
        self.svc = self.service({"verify": {"enabled": False}, "drift": {"enabled": False},
                                 "audit": {"enabled": False}})
        self.svc.next = {n: None for n in S.JOB_ORDER}
        self.slept = []

    def wait(self, errors=0, during=None):
        self.slept = []

        def sleep(s):
            self.slept.append(s)
            if during:
                during(len(self.slept))
        S.loop_wait(self.svc, errors, sleep)
        return sum(self.slept)

    def test_an_idle_service_keeps_its_20_seconds(self):
        self.assertEqual(self.wait(), 20)

    def test_two_queued_jobs_start_a_second_apart(self):
        self.svc.queue += ["drift", "audit"]
        self.svc.tick()
        self.assertEqual(self.runner.calls, ["drift"])
        self.assertEqual(self.wait(), 1)
        self.svc.tick()
        self.assertEqual(self.runner.calls, ["drift", "audit"])
        self.assertEqual(self.wait(), 20)                          # nothing left: idle again

    def test_a_press_starts_within_a_second(self):
        self.assertEqual(self.wait(during=lambda n: n == 7 and self.svc.queue_plan()), 7)

    def test_a_failing_tick_never_spins(self):
        self.svc.queue += ["drift", "audit"]
        self.assertEqual(self.wait(errors=1), 20)

    def test_a_job_that_waits_for_the_upgrade_search_never_spins(self):
        proc = self.svc.sweep["proc"] = C.FakeProc()
        for job in ("verify", "apply"):
            self.svc.queue[:] = [job]
            self.svc.tick()                                        # asks the search to end; the job stays queued
            self.assertEqual(self.svc.queue, [job])
            self.assertEqual(self.wait(), 20)
        self.assertEqual(self.wait(during=lambda n: n == 4 and setattr(proc, "rc", 0)), 4)     # it ended: go on

    def test_a_stop_ends_the_wait(self):
        self.assertEqual(self.wait(during=lambda n: n == 2 and setattr(self.svc, "signaled", True)), 2)

    def test_the_real_loop_runs_two_jobs_within_a_few_seconds(self):
        ran, done = [], threading.Event()

        def run(name, args, log, should_abort=lambda: False):
            ran.append((name, time.monotonic()))
            if len(ran) == 2:
                done.set()
            return 0, ["done"]
        self.runner.run = run

        def loop():
            while not self.svc.signaled:
                self.svc.tick()
                S.loop_wait(self.svc, 0)
        self.svc.queue += ["drift", "audit"]
        t = threading.Thread(target=loop, daemon=True)
        t.start()
        got = done.wait(15)
        self.svc.signaled = True
        t.join(10)
        self.assertTrue(got, ran)
        self.assertLess(ran[1][1] - ran[0][1], 5)

    def test_main_waits_with_loop_wait(self):
        self.assertIn("loop_wait(svc, errors)", _testenv.service_source())


if __name__ == "__main__":
    unittest.main()
