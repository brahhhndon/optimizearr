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


class Page(VR.Base):
    def test_no_thanks_marks_it_done_and_the_address_is_filled_in(self):
        self.go()
        ck = self.set_password()
        st = self.req("GET", "/setup", self.html(ck))[1].decode()
        self.assertIn("Get alerts on your phone (optional)", st)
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
