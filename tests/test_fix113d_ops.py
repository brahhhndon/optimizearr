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
import test_recheck as R  # noqa: E402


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
        with mock.patch.object(T, "PARTS_SHA256", "0" * 64):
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


if __name__ == "__main__":
    unittest.main()
