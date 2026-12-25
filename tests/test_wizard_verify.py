"""1.0.7: the setup wizard, once done, queues the config check by itself (read-only, through the queue, never marked
passed without running). A pass lets the upgrade search start by its own rules; the first check failing before any
check has passed is said on the done page, not pushed. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402

OFF = {"drift": {"enabled": False}, "audit": {"enabled": False}, "groups-report": {"enabled": False}}


class WizardQueuesTheCheck(C.ServiceBase):
    def finish(self, svc):
        stored = {}
        with mock.patch.object(S, "wizard_forms", lambda d, c: [{"section": "x"}]), \
                mock.patch.object(S, "config_mutation", lambda f, c: (lambda c_: None, "x")), \
                mock.patch.object(svc, "save_config", lambda m, w: True), \
                mock.patch.object(svc, "queue_plan", lambda: None), \
                mock.patch.object(svc, "wizard_load", lambda: {"draft": {"x": 1}}), \
                mock.patch.object(svc, "wizard_store", lambda d: stored.update(d)):
            svc.wizard_save()
        return stored

    def test_a_pass_starts_the_upgrade_search(self):
        svc = self.service(dict(OFF, sweep={"enabled": True}))
        svc._block("STOP: no passing config check yet")      # the search waits for a check, as on a first setup
        stored = self.finish(svc)
        self.assertIn("verify", svc.queue)
        self.assertIn("verify", stored["started"])
        self.assertIn("verify", S.wizard_clean(stored)["started"])           # kept when the state is read again
        self.assertFalse(svc.read_verified().get("at"))                      # queued, never marked passed
        self.assertEqual(self.runner.spawned, [])
        svc.tick()
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertEqual(len(self.runner.spawned), 1)                        # the search starts after the pass
        self.assertTrue(self.runner.spawned[0] is svc.sweep["proc"])

    def test_off_search_stays_off(self):
        svc = self.service(dict(OFF, sweep={"enabled": False}))
        self.finish(svc)
        svc.tick()
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertEqual(self.runner.spawned, [])                            # no writer queued or started

    def test_report_only_holds_the_search(self):
        self.cfg["report_only"] = {"enabled": True}
        svc = self.service(dict(OFF, sweep={"enabled": True}))
        self.assertTrue(svc.report_only_on())
        self.finish(svc)
        svc.tick()
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertEqual(self.runner.spawned, [])

    def test_first_failure_is_not_pushed_the_next_is(self):
        svc = self.service(dict(OFF, sweep={"enabled": True}), rcs={"verify": 1})
        self.finish(svc)
        svc.tick()
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertNotIn("Optimizearr: Config check failed", self.sent)
        self.assertEqual(self.runner.spawned, [])
        svc.tick()                                                           # 1.2.0: the storage check Save queued last
        self.assertEqual(self.runner.calls, ["verify", "storage-audit"])
        self.clock.advance(minutes=5)
        svc.run_now("verify", every=0)
        svc.tick()
        self.assertIn("Optimizearr: Config check failed", self.sent)

    def test_a_disabled_check_is_not_queued(self):
        svc = self.service(dict(OFF, verify={"enabled": False}))
        stored = self.finish(svc)
        self.assertNotIn("verify", svc.queue)
        self.assertNotIn("verify", stored["started"])


class DonePage(unittest.TestCase):
    def page(self, verify, sweep, started=("verify",), done_at="2026-12-16T10:00:00"):
        return S.render_wizard_done({"jobs": {"verify": verify}, "sweep": sweep}, {"started": list(started),
                                                                                  "done_at": done_at}, None, [], [])

    def test_checking_now_says_the_search_starts(self):
        h = self.page({"queued": True}, {"enabled": True})
        self.assertIn("Checking your config now", h)
        self.assertIn("the upgrade search starts once it passes", h)
        self.assertIn("http-equiv=refresh", h)

    def test_checking_with_the_search_off(self):
        h = self.page({"last": "2026-12-15T04:00:00", "rc": 0}, {"enabled": False})     # an older run: still waiting
        self.assertIn("Checking your config now", h)
        self.assertIn("the upgrade search is off", h)

    def test_passed(self):
        h = self.page({"last": "2026-12-16T10:05:00", "rc": 0}, {"enabled": True})
        self.assertIn("Config check passed", h)
        self.assertIn("starts by itself", h)
        self.assertNotIn("http-equiv=refresh", h)

    def test_not_yet(self):
        h = self.page({"last": "2026-12-16T10:05:00", "rc": 1}, {"enabled": True})
        self.assertIn("didn't pass yet", h)
        self.assertIn("/system/logs?job=verify", h)

    def test_none_queued_says_nothing(self):
        self.assertNotIn("wiz-verify", self.page({}, {"enabled": True}, started=()))


if __name__ == "__main__":
    unittest.main()
