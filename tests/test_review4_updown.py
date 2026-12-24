"""review4-updown (the owner's decision of 2026-12-18): Ranks → Organize's Up and Down for a legacy label move it one
place from where it sits NOW (the changes staged so far included), as your own ranks' Up and Down do, so a second
press in place moves it again. Its own exact-shape staging route (LEGACY_STEP_POST); the place is worked out by the
server, never taken from the form. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_review4_updown -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402

FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
JS = dict(FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})
HTML = {"Accept": "text/html"}
OK = {"do": "up", "instance": "radarr", "key": "legacy264"}


def staged(svc, key="legacy264", lib="radarr"):
    """the staged score of a label in a library (None: nothing staged)"""
    return next((e.get("value") for e in svc.pending_edits()
                 if e.get("kind") == "score" and e.get("instance") == lib and e.get("key") == key), None)


class Shape(unittest.TestCase):
    """the route's exact shape: do, instance and key, nothing else, each by a pattern ending in \\Z"""

    def test_exact_fields(self):
        self.assertEqual(S.legacy_step_refusal(OK), "")
        self.assertEqual(S.legacy_step_refusal(dict(OK, do="down")), "")
        for bad in (dict(OK, place="above:mid"), dict(OK, back="organize"), dict(OK, confirmed="1"),
                    {"do": "up", "instance": "radarr"}, {}, None,
                    dict(OK, do="place"), dict(OK, do="UP"), dict(OK, do="up\n"),
                    dict(OK, key="Legacy264"), dict(OK, key="legacy264\n"), dict(OK, key="../x"), dict(OK, key=""),
                    dict(OK, key="a" * 41), dict(OK, instance=""), dict(OK, instance="radarr\n"),
                    dict(OK, instance="../radarr")):
            self.assertTrue(S.legacy_step_refusal(bad), bad)

    def test_a_staging_route_script_may_send(self):
        self.assertIn(S.LEGACY_STEP_POST, S.JS_POSTS)
        self.assertIn(S.LEGACY_STEP_POST, S.CHANGE_POSTS)
        self.assertNotIn(S.LEGACY_STEP_POST, S.JS_APP_WRITES)
        self.assertEqual(S.RECHECK_POSTS[S.LEGACY_STEP_POST], ((), S._STAGES_ONLY))
        # the script's own gate is the route's exact shape
        self.assertEqual(S.script_form_refusal(S.LEGACY_STEP_POST, OK), "")
        self.assertTrue(S.script_form_refusal(S.LEGACY_STEP_POST, dict(OK, place="never")))
        with open(os.path.join(ROOT, "ui", "js", "lib", "net.mjs"), encoding="utf-8") as fh:
            self.assertIn(f'"{S.LEGACY_STEP_POST}"', fh.read())
        # the old precomputed place is gone from the script: no lock until a reload
        with open(os.path.join(ROOT, "ui", "js", "lib", "dialog-inplace.mjs"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertNotIn("lockLegacyMoves", js)
        self.assertIn(f'"{S.LEGACY_STEP_POST}"', js)
        self.assertIn("Show the new order", js)


class Step(CH.Base):
    """Service.stage_legacy_step on the test config: radarr is Managed, LEGACY264 scores 1,990 there"""

    def places(self):
        with self.svc.pending_lock:
            edits = self.svc.pending_edits()
            m = self.svc._staged_model(edits) if edits else self.svc.load_model()
            return S.organizer_places(S.legacy_ladder(m, "radarr"))

    def nxt(self, score, up):
        # 1.1.5 (CHG-2): the nearest place past the next row the Ladder draws, or past the line where upgrades stop
        with self.svc.pending_lock:
            edits = self.svc.pending_edits()
            m = self.svc._staged_model(edits) if edits else self.svc.load_model()
            b, L = S.arrtool.Builder(m, "radarr"), S.legacy_ladder(m, "radarr")
        rows = {r["score"] for r in S.organizer_rows(m.d, b.build(), b.cfg, L) if r["key"] != "legacy264"}
        pts, line = {v for _, _, v in self.places()}, L["cutoff"]
        if up:
            row = min(x for x in rows if x > score)
            return min(v for v in pts if v > row or v >= line > score)
        row = max(x for x in rows if x < score)
        return max(v for v in pts if v <= row or v < line <= score)      # a label at a rank's score is drawn under it

    def test_up_twice_moves_twice(self):
        one = self.nxt(1990, True)
        done, was, now = self.svc.stage_legacy_step("legacy264", "radarr", "up")
        self.assertEqual((was, now), (1990, one))
        self.assertEqual(staged(self.svc), one)
        self.assertTrue(done)
        two = self.nxt(one, True)
        self.assertGreater(two, one)
        _, was, now = self.svc.stage_legacy_step("legacy264", "radarr", "up")
        self.assertEqual((was, now), (one, two))
        self.assertEqual(staged(self.svc), two)
        # and Down comes back one place
        _, was, now = self.svc.stage_legacy_step("legacy264", "radarr", "down")
        self.assertEqual((was, now), (two, one))

    def test_across_bands_like_own_ranks(self):
        # from the score of one place to the next place up crosses into the rank band above, as an own rank's Up does
        self.svc.stage_legacy("legacy264", "radarr", "below:qxr")
        sc = staged(self.svc)
        self.assertEqual(self.svc.stage_legacy_step("legacy264", "radarr", "up")[2], self.nxt(sc, True))
        sc = staged(self.svc)
        self.assertEqual(self.svc.stage_legacy_step("legacy264", "radarr", "down")[2], self.nxt(sc, False))

    def test_top_and_bottom_stage_nothing(self):
        self.svc.stage_legacy("legacy264", "radarr", "above:prof")     # over the top rank: the top place (1.1.1)
        before = self.svc.pending_edits()
        with self.assertRaisesRegex(ValueError, r"at the top place already: nothing was staged"):
            self.svc.stage_legacy_step("legacy264", "radarr", "up")
        self.assertEqual(self.svc.pending_edits(), before)
        low = min(v for _, _, v in self.places())
        self.svc.stage_legacy("legacy264", "radarr",
                              next(t for t, _, v in self.places() if v == low))
        before = self.svc.pending_edits()
        with self.assertRaisesRegex(ValueError, r"at the bottom place already: nothing was staged"):
            self.svc.stage_legacy_step("legacy264", "radarr", "down")
        self.assertEqual(self.svc.pending_edits(), before)

    def test_stale_page_moves_from_the_stored_place(self):
        # another tab staged it to just above QxR; this page still shows 1,990. Down moves from where it is stored
        self.svc.stage_legacy("legacy264", "radarr", "above:qxr")
        stored = staged(self.svc)
        self.assertNotEqual(stored, 1990)
        _, was, now = self.svc.stage_legacy_step("legacy264", "radarr", "down")
        self.assertEqual((was, now), (stored, self.nxt(stored, False)))

    def test_refusals(self):
        for args, rx in ((("legacyreplace", "radarr", "up"), "marks files to be replaced"),
                         (("nope", "radarr", "up"), "pick one of the legacy labels"),
                         (("legacy264", "radarr-4k", "up"), "Managed libraries"),
                         (("legacy264", "nosuch", "up"), "Managed libraries"),
                         (("legacy264", "radarr", "place"), "")):
            with self.assertRaisesRegex(ValueError, rx):
                self.svc.stage_legacy_step(*args)
        self.assertEqual(self.svc.pending_edits(), [])


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def legacy_row_forms(self):
        h = self.req("GET", "/ladder?lib=radarr")[1].decode()         # 1.1.2: Organize is the Ladder
        return h, re.findall(r"<form\b[^>]*action='" + re.escape(S.LEGACY_STEP_POST) + r"'[^>]*>.*?</form>", h, re.S)

    def test_buttons_carry_no_place(self):
        h, forms = self.legacy_row_forms()
        self.assertTrue(forms)
        for f in forms:
            self.assertIn("data-inplace", f)                             # script sends it in place
            self.assertNotIn("name='place'", f)
            # 1.1.3 (U5-03): and the score the page shows, so a press on an old page is refused; still never a place
            self.assertEqual(set(re.findall(r"name='([a-z]+)'", f)), {"do", "instance", "key", "back", "shown"})
        self.assertIn(S._hidden_fields(forms[0]).get("do"), ("up", "down"))
        # Place stays the Rank it like staging, and Up / Down never post to it
        for f in re.findall(r"<form\b[^>]*action='" + re.escape(S.LEGACY_POST) + r"'[^>]*>.*?</form>", h, re.S):
            if "name='preset'" not in f:                                  # 1.1.2: the preset is one button
                self.assertIn("<select", f)

    def test_up_twice_without_script(self):
        one = Step.nxt(self, 1990, True)
        code, _, r = self.req("POST", S.LEGACY_STEP_POST, OK, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertRegex(loc, r"^/ladder\?lib=radarr&row=legacy264&msg=[0-9a-f]{12}")
        self.assertEqual(staged(self.svc), one)
        body = self.req("GET", loc)[1].decode()
        self.assertIn(f"goes up one place, from 1,990 to {S.fmt_n(one)}, radarr only.", body)   # 1.1.2 (R05-09)
        # the same form again (the page's own, unchanged): it moves on from where it sits now
        code, _, _ = self.req("POST", S.LEGACY_STEP_POST, OK, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        self.assertEqual(staged(self.svc), Step.nxt(self, one, True))

    places = Step.places

    def test_up_twice_in_place(self):
        one = Step.nxt(self, 1990, True)
        code, body, r = self.req("POST", S.LEGACY_STEP_POST, OK, dict(self.origin, **JS))
        self.assertEqual(code, 200, body)
        a = json.loads(body)
        self.assertTrue(a["ok"])
        self.assertIn(f"goes up one place, from 1,990 to {S.fmt_n(one)}, radarr only.", a["message"])
        two = Step.nxt(self, one, True)
        a = json.loads(self.req("POST", S.LEGACY_STEP_POST, OK, dict(self.origin, **JS))[1])
        self.assertTrue(a["ok"])
        self.assertIn(f"from {S.fmt_n(one)} to {S.fmt_n(two)}, radarr only.", a["message"])
        self.assertEqual(staged(self.svc), two)

    def test_top_says_so_and_stages_nothing(self):
        self.svc.stage_legacy("legacy264", "radarr", "above:prof")
        before = self.svc.pending_edits()
        code, body, _ = self.req("POST", S.LEGACY_STEP_POST, OK, dict(self.origin, **JS))
        a = json.loads(body)
        self.assertFalse(a["ok"])
        self.assertIn("at the top place already: nothing was staged", a["error"])
        code, _, r = self.req("POST", S.LEGACY_STEP_POST, OK, dict(self.origin, **HTML))
        self.assertRegex(r.getheader("Location"), r"^/ladder\?lib=radarr&row=legacy264&error=")
        self.assertEqual(self.svc.pending_edits(), before)

    def test_other_shapes_refused(self):
        # script: anything but the exact shape is refused before the handler; nothing staged
        for form in (dict(OK, place="never"), dict(OK, confirmed="1"), dict(OK, do="place")):
            code, body, _ = self.req("POST", S.LEGACY_STEP_POST, form, dict(self.origin, **JS))
            self.assertEqual(code, 403, form)
        # a person's form of another shape: a refusal in words, back to Organize
        code, _, r = self.req("POST", S.LEGACY_STEP_POST, dict(OK, place="never"), dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        self.assertRegex(r.getheader("Location"), r"^/ladder\?lib=radarr&row=legacy264&error=")
        # no Origin: refused like every Changes POST
        self.assertEqual(self.req("POST", S.LEGACY_STEP_POST, OK, {"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.svc.pending_edits(), [])


if __name__ == "__main__":
    unittest.main()
