"""PR 3 (1.1.0): the "a person pressed this" gate on confirmed POSTs (service.fetch_metadata_gate). Where the browser
sends Fetch Metadata, a confirm's final POST must be Sec-Fetch-Mode navigate with Sec-Fetch-User ?1; "report" logs
one that isn't and lets it go on, "enforce" refuses it. No Fetch Metadata at all: exactly as before. Offline."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

PRESSED = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1",
           "Sec-Fetch-Dest": "document"}
FETCHED = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty"}
NO_CORS = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "empty"}
SCRIPTED = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}   # form.submit()


class Verdict(unittest.TestCase):
    def test_no_fetch_metadata_is_not_judged(self):
        self.assertIsNone(S.fetch_metadata_unpressed({}))
        self.assertIsNone(S.fetch_metadata_unpressed({"Origin": "http://x", "Accept": "text/html"}))

    def test_a_press_passes(self):
        self.assertEqual(S.fetch_metadata_unpressed(PRESSED), "")
        # Sec-Fetch-Site left out: _same_origin treats it as optional too
        self.assertEqual(S.fetch_metadata_unpressed({"Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1"}), "")

    def test_what_is_flagged(self):
        for h, want in ((FETCHED, "Sec-Fetch-Mode cors"), (NO_CORS, "Sec-Fetch-Mode no-cors"),
                        (SCRIPTED, "Sec-Fetch-User none"),
                        (dict(PRESSED, **{"Sec-Fetch-User": "?0"}), "Sec-Fetch-User ?0"),
                        (dict(PRESSED, **{"Sec-Fetch-Site": "cross-site"}), "Sec-Fetch-Site cross-site"),
                        (dict(PRESSED, **{"Sec-Fetch-Site": "same-site"}), "Sec-Fetch-Site same-site"),
                        ({"Sec-Fetch-Site": "same-origin"}, "Sec-Fetch-Mode none"),
                        ({"Sec-Fetch-Dest": "document"}, "Sec-Fetch-Mode none")):
            got = S.fetch_metadata_unpressed(h)
            self.assertTrue(got, h)
            self.assertIn(want, got, h)

    def test_header_values_are_made_safe_to_log(self):
        got = S.fetch_metadata_unpressed({"Sec-Fetch-Mode": "cors\r\nX: <b>" + "a" * 80, "Sec-Fetch-User": "?1"})
        self.assertNotIn("\n", got)
        self.assertNotIn("<", got)
        self.assertLess(len(got), 60)

    def test_confirmed_form(self):
        for body, want in ((b"confirmed=1", True), (b"a=b&understood=1", True), (b"x=1&confirmed=1&y=2", True),
                           (b"confirmed=0", False), (b"confirmed=", False), (b"confirm=1", False), (b"", False),
                           (b"confirm_deletes=1", False), (b"x=confirmed%3D1", False)):
            self.assertEqual(S.confirmed_form(body), want, body)


class Config(unittest.TestCase):
    def test_report_by_default_and_checked(self):
        self.assertEqual(S.service_config({})["fetch_metadata_gate"], "report")
        self.assertEqual(S.service_config({"service": {"fetch_metadata_gate": "enforce"}})["fetch_metadata_gate"],
                         "enforce")
        for bad in ("off", "", None, True, "Enforce"):
            with self.assertRaisesRegex(ValueError, "fetch_metadata_gate", msg=bad):
                S.service_config({"service": {"fetch_metadata_gate": bad}})

    def test_safe_mode_keeps_it(self):
        self.assertIn("fetch_metadata_gate", S.SAFE_MODE_KEEP)
        self.assertIn("fetch_metadata_gate", S.SERVICE_KEYS)


class Gate(D.HttpBase):
    """/logout with confirmed=1 is the confirmed POST here: without it the page shows its confirm (200), with it the
    sessions end (303). The page has no login in these tests, so every request is the owner's"""

    def logout(self, fm, confirmed=True):
        h = dict(self.origin, Accept="text/html", **fm)
        return self.req("POST", "/logout", h, {"confirmed": "1"} if confirmed else {"x": "1"})[0]

    def log(self):
        p = os.path.join(self.cfg["state_dir"], "logs", "service.log")
        if not os.path.exists(p):
            return ""
        with open(p) as fh:
            return fh.read()

    def test_report_mode_logs_and_lets_it_through(self):
        self.start()
        self.assertEqual(self.svc.svc["fetch_metadata_gate"], "report")
        self.assertEqual(self.logout({}), 303)                      # no Fetch Metadata: as before, nothing logged
        self.assertEqual(self.logout(PRESSED), 303)                 # a press
        self.assertNotIn("fetch metadata", self.log())
        self.assertEqual(self.logout(SCRIPTED), 303)                # flagged, still done: the handler got the form
        log = self.log()
        self.assertEqual(log.count("fetch metadata: a confirmed POST to /logout"), 1)
        self.assertIn("Sec-Fetch-User none", log)
        self.assertIn("allowed: service.fetch_metadata_gate is report", log)
        # 1.1.0 (PR 4): a fetch() isn't a navigation at all: /logout isn't in JS_POSTS, so it is refused in report
        # mode too (_script_gate; tests/test_page_script.py)
        self.assertEqual(self.logout(FETCHED), 403)
        self.assertIn("page script: a POST to /logout was refused (Sec-Fetch-Mode cors)", self.log())

    def test_enforce_refuses_what_no_person_pressed(self):
        self.start(fetch_metadata_gate="enforce")
        for fm in (FETCHED, NO_CORS, SCRIPTED, dict(PRESSED, **{"Sec-Fetch-User": "?0"})):
            self.assertEqual(self.logout(fm), 403, fm)
        self.assertIn("refused (service.fetch_metadata_gate enforce)", self.log())
        code, body, _ = self.req("POST", "/logout", dict(self.origin, Accept="text/html", **FETCHED), {"confirmed": "1"})
        self.assertEqual(code, 403)
        self.assertIn("pressed on the page", body.decode())
        self.assertNotIn("Safari", body.decode())
        # 1.2.10 (X12-1): Safari's own headers are the same as a script's form.submit(): still refused, and it says why
        code, body, _ = self.req("POST", "/logout", dict(self.origin, Accept="text/html", **SCRIPTED), {"confirmed": "1"})
        self.assertEqual((code, "Safari never says who pressed" in body.decode()), (403, True))
        self.assertEqual(self.logout(PRESSED), 303)                 # a person's press
        self.assertEqual(self.logout({}), 303)                      # plain HTTP, curl: exactly as before

    def test_only_the_confirmed_post_is_judged(self):
        self.start(fetch_metadata_gate="enforce")
        self.assertEqual(self.logout(SCRIPTED, confirmed=False), 200)   # the confirm page itself is not a write
        self.assertNotIn("fetch metadata", self.log())

    def test_the_danger_tick_box_counts_as_confirmed(self):
        self.start(fetch_metadata_gate="enforce")
        h = dict(self.origin, Accept="text/html", **FETCHED)
        self.assertEqual(self.req("POST", "/logout", h, {"understood": "1"})[0], 403)


if __name__ == "__main__":
    unittest.main()
