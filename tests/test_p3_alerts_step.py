"""1.0.7: Setup's optional "Get alerts on your phone" step (done with a notification target, or No thanks), and
Settings → Notifications' blank Status page address filled in from the page's own address (saved only by Save…)."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402


class Origin(unittest.TestCase):
    def test_only_a_plain_host(self):
        self.assertEqual(S.page_origin("192.0.2.4:8484"), "http://192.0.2.4:8484")
        self.assertEqual(S.page_origin("tower.local", "https"), "https://tower.local")
        self.assertEqual(S.page_origin("[2001:db8::1]:8484"), "http://[2001:db8::1]:8484")
        for bad in ("", None, "a b", "x'><b>", "host/path", "h:99999999"):
            self.assertIsNone(S.page_origin(bad), bad)

    def test_step_words_and_action(self):
        self.assertIn("phone alerts", S.SETUP_ANY_TIME)
        act = S.setup_action("phone alerts", {})
        self.assertIn("#notify-targets'>Set up alerts →</a>", act)
        self.assertIn(S.PHONE_ALERTS_ID, act)
        self.assertIn("No thanks", act)


class OptionalNeverCounts(unittest.TestCase):
    """a 1.0.6 install with every step done still reads All good after 1.0.7 adds the optional alerts step"""
    def st(self, alerts=False):
        cl = [[k, True, ""] for k in ("password set", "config edited", "fleet job ran", "every library reachable",
                                      "first audit done", "VERIFY PASSED", "naming fixed", "x264 text required",
                                      "guards working", "private trackers")]
        cl.append(["phone alerts", alerts, "add a target"])
        cl.append(["sweep enabled", True, ""])
        return {"jobs": {}, "sweep": {"enabled": True, "state": "running", "reason": "", "searches": [],
                                      "stop_requested": False, "waiting_on": None, "waiting_since": None},
                "guards": [], "audit": None, "groups": None, "versions": {"tool": "1.0.7", "data_version": "x"},
                "to_fix": {}, "pending_changes": 0, "checklist": cl, "setup_na": {}}

    def test_status_setup_and_counts(self):
        st = self.st()
        self.assertEqual(S.setup_left(st), [])
        self.assertEqual(S.setup_next_line(st), "")
        self.assertEqual(S.setup_next_step(st), ())
        self.assertEqual(len(S.setup_counted(st["checklist"])), 11)
        self.assertIn("All good.", S.needs_you_html(st))
        self.assertNotIn("Setting up", S.render(st))
        page = S.render_setup(st)
        self.assertIn("Set up: all 11 steps done", page)
        self.assertIn("p-mut'>optional</span>", page)
        self.assertIn(S.PHONE_ALERTS_ID, page)                         # No thanks is still offered
        self.assertNotIn("isn't needed here", page)
        done = S.render_setup(self.st(alerts=True))
        self.assertNotIn("p-mut'>optional</span>", done)
        self.assertIn("Get alerts on your phone", done)


class Page(VR.Base):
    def test_no_thanks_marks_it_done_and_the_address_is_filled_in(self):
        self.go()
        ck = self.set_password()
        st = self.req("GET", "/setup", self.html(ck))[1].decode()
        self.assertIn("Get alerts on your phone", st)
        # its own fold, Optional (the owner, 2026-12-18). This server has a target already, so its pill says done;
        # the "optional" pill this line found before was a not-needed step's, which says "not needed here" now
        self.assertIn("<h2>Optional (1)</h2>", st)
        _, _, h = self.req("POST", "/fix/ignore", self.html(ck), {"id": S.PHONE_ALERTS_ID, "days": "forever"})
        self.assertIn("/setup", h["Location"])
        st = self.svc.status() if hasattr(self.svc, "status") else None
        cl = {k: ok for k, ok, _h in (st or {}).get("checklist") or []}
        if cl:
            self.assertTrue(cl["phone alerts"])
        tab = self.req("GET", "/settings?tab=notifications", self.html(ck))[1].decode()
        self.assertRegex(tab, r"name=base_url size=36 value='http://[^']+'")
        self.assertIn("Filled in with the address you opened this page at", tab)
        with open(self.svc.config_path) as fh:
            self.assertFalse((json.load(fh).get("notify") or {}).get("base_url"))       # nothing saved


if __name__ == "__main__":
    unittest.main()
