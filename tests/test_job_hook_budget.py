"""1.1.2 (63): no CPU-heavy work in the page's process. The job thread runs a few hooks in the service's own process
after a job (fix_scan after a report, disk_check and housekeep after the audit) and on its tick (the weekly report,
the digest, promoted plans). Every page request waits on the GIL while one runs, so each must stay cheap: anything
heavier runs as an arrtool subprocess, as the Estimate does (compute_simulate -> simulate --out).

Measured on the big demo (make.py --unraid --big: twelve libraries, about 12,000 files), 2026-12-20, cold:
fix_items 0.17 s, fix_scan 0.15-0.25 s, weekly_report 0.21 s, housekeep, disk_check, send_digest and
pending_promoted under 0.01 s. The budget below is this thread's CPU time (time.thread_time, so a busy test machine
waiting on other processes doesn't count), 0.5 s per hook as the backlog asks, doubled for slower CI machines."""
import os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import big_demo  # noqa: E402

HOOK_BUDGET_CPU = 1.0              # seconds of this thread's CPU per hook (0.5 s target, x2 for CI)
DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


class JobThreadHooks(unittest.TestCase):
    def cpu(self, fn):
        DEMO.svc.__dict__.pop("_page_memo", None)        # cold: no page value kept from an earlier build
        t = time.thread_time()
        fn()
        return time.thread_time() - t

    def test_every_hook_stays_under_its_budget(self):
        svc = DEMO.svc
        now = svc.clock()
        hooks = {"fix_scan(audit)": lambda: svc.fix_scan("audit"),
                 "fix_scan(upgrade-report)": lambda: svc.fix_scan("upgrade-report"),
                 "fix_scan(import-check)": lambda: svc.fix_scan("import-check"),
                 "disk_check": svc.disk_check, "housekeep": svc.housekeep,
                 "weekly_report": lambda: svc.weekly_report(now), "send_digest": lambda: svc.send_digest(now),
                 "pending_promoted": svc.pending_promoted}
        over = {}
        for name, fn in hooks.items():
            took = self.cpu(fn)
            if took > HOOK_BUDGET_CPU:
                over[name] = round(took, 2)
        self.assertEqual(over, {}, "a job-thread hook got heavy: move it into an arrtool run (subprocess), as the "
                                   "Estimate is, or make it cheap")

    def test_the_estimate_is_never_computed_in_the_page_process(self):
        # with the real Runner, compute_simulate hands the work to arrtool (simulate --out); only a test's or the
        # demo's fake runner computes it in this process
        src = _testenv.getsource(type(DEMO.svc).compute_simulate)
        self.assertRegex(src, r"if type\(self\.runner\) is Runner:\s+(#[^\n]*\s+)*est = self\._simulate_by_arrtool\(")


if __name__ == "__main__":
    unittest.main()
