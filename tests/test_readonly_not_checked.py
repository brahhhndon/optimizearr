"""Onboarding: Read only libraries are "not checked", never counted as 0; the wizard's first
look fills Upgrades; the config check runs after Apply too. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

RO = {"file": "audit-20261209-040712.md", "libraries": {
    "radarr": {"misscored": None, "titles": None, "protected": True},
    "sonarr": {"misscored": None, "titles": None, "protected": True}}}


class WizardDoneReadOnly(unittest.TestCase):
    def test_all_read_only_is_not_a_zero(self):
        h = S.render_wizard_done({"jobs": {}, "audit": RO}, {}, None, [], managed=[])
        self.assertNotIn("0 files would score wrong", h)
        self.assertIn("not checked, every library is Read only", h)
        self.assertIn("Read only libraries aren't scored", h)
        for link in ("/upgrades", "/apps", "/queue"):
            self.assertIn(f"href='{link}'", h)

    def test_mixed_names_what_was_skipped(self):
        a = {"file": RO["file"], "libraries": dict(RO["libraries"], radarr={"misscored": 3, "titles": 2,
                                                                            "protected": False})}
        h = S.render_wizard_done({"jobs": {}, "audit": a}, {}, None, [], managed=["radarr"])
        self.assertIn("3 files would score wrong today", h)
        self.assertIn("Not checked: sonarr (Read only)", h)

    def test_all_managed_has_no_note(self):
        a = {"file": RO["file"], "libraries": {"radarr": {"misscored": 0, "titles": 0, "protected": False}}}
        h = S.render_wizard_done({"jobs": {}, "audit": a}, {}, None, [], managed=["radarr"])
        self.assertIn("0 files would score wrong today", h)                 # a real 0: the library was checked
        self.assertNotIn("Not checked", h)

    def test_first_look_fills_upgrades_and_stays_read_only(self):
        self.assertIn("upgrade-report", S.WIZARD_FIRST_LOOK)
        for n in S.WIZARD_FIRST_LOOK:
            self.assertIn(n, S.RUN_NOW)                                     # the RUN_NOW test keeps it read-only
            self.assertNotIn("--apply", S.JOB_ARGS[n])
        h = S.render_wizard_done({"jobs": {"upgrade-report": {"running": True}}}, {}, None, [], managed=[])
        self.assertIn("Reading your libraries", h)
        self.assertEqual(S.wizard_clean({"started": ["upgrade-report", "sweep"]})["started"], ["upgrade-report"])


class StatusAndTrends(unittest.TestCase):
    def test_status_audit_all_read_only(self):
        h = S.render_status_audit(RO)
        self.assertNotIn("0 mis-scored files", h)
        self.assertIn("mis-scored files not checked", h)
        self.assertIn("radarr <span class=mut>(read only: not checked)</span>", h)

    def test_trends_all_read_only(self):
        h = S.render_trends({}, [], None, "", read_only=["radarr", "sonarr"], none_managed=True)
        self.assertIn("Not checked", h)
        self.assertIn("Every library is Read only", h)
        self.assertNotIn("No history yet", h)
        self.assertIn("No history yet", S.render_trends({}, []))

    def test_read_only_libs(self):
        cfg = {"instances": {"radarr": {"mode": "tiered"}, "sonarr": {"mode": "protect"}, "_c": {"mode": "protect"}}}
        self.assertEqual(S.read_only_libs(cfg), (["sonarr"], ["radarr"]))
        self.assertEqual(S.read_only_libs({}), ([], []))


class WeeklyReadOnly(C.ServiceBase):
    def test_weekly_says_not_checked(self):
        svc = self.service(jobs={})
        svc.cfg = dict(svc.cfg, instances={n: dict(c, mode="protect") for n, c in svc.cfg["instances"].items()})
        d = svc.weekly_data()
        self.assertTrue(d["headline"].startswith("x265 not checked (every library is Read only)"), d["headline"])
        self.assertEqual(sorted(d["not_checked"]), sorted(svc.cfg["instances"]))
        h = S.render_weekly(d)
        self.assertIn("Not checked: ", h)
        self.assertIn("Read only libraries aren't scored", h)


class VerifyAfterApply(unittest.TestCase):
    def test_no_page_text_says_nightly_only(self):
        with open(os.path.join(os.path.dirname(HERE), "service.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("(it runs nightly; or press Check config", src)
        self.assertNotIn("score as expected. Runs nightly.\"", src)
        self.assertIn("runs nightly and after Apply", src)


if __name__ == "__main__":
    unittest.main()
