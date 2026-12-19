"""Code review 2, Fable 6 (1.1.0): the slow buttons' result store (ACT_WAIT_MAX) makes room by dropping the oldest
finished result first and never a running one. In-place Search now can be pressed down a list without leaving it;
before, twenty unread results evicted an open Interactive Search list or a running Delete this copy's Working… page.
With every kept job still running, the new press is refused and nothing starts. Offline.
Run: python3 -m unittest tests.test_act_wait_store -v"""
import os, sys, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402


class Store(OX.Base):
    def setUp(self):
        super().setUp()
        self.go()
        p = mock.patch.object(S, "ACT_WAIT_FIRST", 0.05)
        p.start()
        self.addCleanup(p.stop)
        self.ev = threading.Event()
        self.addCleanup(self.ev.set)

    def running(self):
        tok, done = self.svc.act_start({"do": "releases"}, "/fix", fn=lambda: self.ev.wait(10) and {"ok": True})
        self.assertFalse(done)
        return tok

    def finished(self):
        tok, done = self.svc.act_start({"do": "releases"}, "/fix", fn=lambda: {"ok": True})
        self.assertTrue(done)
        return tok

    def test_finished_go_first_running_never(self):
        run = [self.running()]
        done = [self.finished() for _ in range(S.ACT_WAIT_MAX - 2)]
        run.append(self.running())
        self.assertEqual(len(self.svc.act_jobs), S.ACT_WAIT_MAX)
        # full: each new press drops the oldest finished result, never a running one
        for i in range(3):
            self.running()
            self.assertIsNone(self.svc.act_peek(done[i]))
            self.assertIsNotNone(self.svc.act_peek(done[i + 1]))
        for tok in run:
            self.assertIsNotNone(self.svc.act_peek(tok), "a running job is never dropped")
        self.assertEqual(len(self.svc.act_jobs), S.ACT_WAIT_MAX)

    def test_all_running_refuses_and_starts_nothing(self):
        toks = [self.running() for _ in range(S.ACT_WAIT_MAX)]
        started = []
        with self.assertRaises(BlockingIOError) as e:
            self.svc.act_start({"do": "search"}, "/fix", fn=lambda: started.append(1) or {"ok": True})
        self.assertIn("Nothing was sent", str(e.exception))
        self.assertEqual(started, [])
        for tok in toks:
            self.assertIsNotNone(self.svc.act_peek(tok))
        # one finishes: there is room again
        self.ev.set()
        for t in threading.enumerate():
            if t.name.startswith("act-") and t is not threading.current_thread():
                t.join(5)
        self.finished()


if __name__ == "__main__":
    unittest.main()
