"""1.1.0, the owner's decisions 2, 6 and 10.
2: the big confirms (Apply, a Settings save with its danger tick, Remove a saved key, the viewer token and password,
a webhook's rotate and remove) go through only with the single-use token their confirm page carries: confirmed=1
alone gets the confirm page again (a browser) or a 403 (anything else). Mute, Discard, own ranks, Stop checking, Roll
back and the wizard's Save stay one step.
6: the support bundle's form (About) loads no script.
10: GET /api/what-if: one running per login session and about 30 a minute; past it a 429 with a small JSON body.
Offline: a real page server on 127.0.0.1. Run: python3 -m unittest tests.test_confirm_tokens"""
import json, os, re, sys, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

PW = "correct horse battery"
HTML = {"Accept": "text/html"}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Tokens(unittest.TestCase):
    """ConfirmTokens on its own: good once, for one session, one route and the exact fields, for 10 minutes"""

    def setUp(self):
        self.clock = Clock()
        self.ct = S.ConfirmTokens(self.clock)
        self.f = {"source": "radarr", "action": "rotate"}

    def test_good_once(self):
        tok = self.ct.issue("s1", S.WEBHOOK_POST, self.f)
        self.assertRegex(tok, S.CONFIRM_TOKEN_RX)
        posted = dict(self.f, confirmed="1", ctok=tok)
        self.assertTrue(self.ct.take(tok, "s1", S.WEBHOOK_POST, posted))
        self.assertFalse(self.ct.take(tok, "s1", S.WEBHOOK_POST, posted))         # used up

    def test_other_route_fields_session_refused_and_used_up(self):
        for route, fields, session in ((S.VIEWER_POST, self.f, "s1"),
                                       (S.WEBHOOK_POST, dict(self.f, action="remove"), "s1"),
                                       (S.WEBHOOK_POST, dict(self.f, extra="1"), "s1"),
                                       (S.WEBHOOK_POST, self.f, "s2")):
            tok = self.ct.issue("s1", S.WEBHOOK_POST, self.f)
            self.assertFalse(self.ct.take(tok, session, route, fields), (route, fields, session))
            # a wrong try uses it up: the right one after it is refused too
            self.assertFalse(self.ct.take(tok, "s1", S.WEBHOOK_POST, self.f))

    def test_expired(self):
        tok = self.ct.issue("s1", S.WEBHOOK_POST, self.f)
        self.clock.t += S.CONFIRM_TOKEN_TTL + 1
        self.assertFalse(self.ct.take(tok, "s1", S.WEBHOOK_POST, self.f))
        tok = self.ct.issue("s1", S.WEBHOOK_POST, self.f)
        self.clock.t += S.CONFIRM_TOKEN_TTL - 1
        self.assertTrue(self.ct.take(tok, "s1", S.WEBHOOK_POST, self.f))

    def test_tick_typed_boxes_and_blanks_are_not_bound(self):
        tok = self.ct.issue("s1", S.VIEWER_POST, {"action": "password-set", "back": ""}, S.VIEWER_TYPED)
        self.assertTrue(self.ct.take(tok, "s1", S.VIEWER_POST, {"action": "password-set", "new": "x", "again": "x",
                                                                 "understood": "1", "confirmed": "1"},
                                     S.VIEWER_TYPED))
        # without the typed list those boxes are fields like any other
        tok = self.ct.issue("s1", S.VIEWER_POST, {"action": "password-set"})
        self.assertFalse(self.ct.take(tok, "s1", S.VIEWER_POST, {"action": "password-set", "new": "x"}))

    def test_junk_and_cap(self):
        for junk in ("", None, "x" * 31, "x" * 33, "<script>" * 4):
            self.assertFalse(self.ct.take(junk, "s1", S.WEBHOOK_POST, self.f))
        first = self.ct.issue("s1", S.WEBHOOK_POST, self.f)
        for _ in range(S.CONFIRM_TOKEN_KEEP):
            self.ct.issue("s1", S.WEBHOOK_POST, self.f)
        self.assertLessEqual(len(self.ct.tokens), S.CONFIRM_TOKEN_KEEP)
        self.assertFalse(self.ct.take(first, "s1", S.WEBHOOK_POST, self.f))      # the oldest went first

    def test_never_on_disk(self):
        src = _testenv.getsource(S.ConfirmTokens)
        for word in ("open(", "write", "log(", "save"):
            self.assertNotIn(word, src)


class TheSamePress(unittest.TestCase):
    """1.1.3 (U5-02), FirstPress on its own: what the first press answered, for the same form sent again"""

    def setUp(self):
        self.clock = Clock()
        self.fp = S.FirstPress(self.clock)

    def test_same_login_route_and_form_only(self):
        mine, first = self.fp.press("s1", "/x", b"a=1&ctok=t&confirmed=1")
        self.assertIsNone(first)
        for other in (("s2", "/x", b"a=1&ctok=t&confirmed=1"), ("s1", "/y", b"a=1&ctok=t&confirmed=1"),
                      ("s1", "/x", b"a=2&ctok=t&confirmed=1"), ("s1", "/x", b"a=1&ctok=t&confirmed=1&understood=1")):
            self.assertIsNone(self.fp.press(*other)[1], other)
        self.fp.land(mine, "/x?msg=1")
        self.assertEqual(self.fp.press("s1", "/x", b"a=1&ctok=t&confirmed=1")[1]["to"], "/x?msg=1")

    def test_how_long_it_counts_as_the_same_press(self):
        for body, to, keep in ((b"ctok=t", "/x#apply", S.CONFIRM_TOKEN_TTL), (b"ctok=u", "/x?error=1", S.PRESS_AGAIN),
                               (b"ctok=v", None, 0)):
            self.fp.land(self.fp.press("s", "/x", body)[0], to)
            self.clock.t += keep
            self.assertIsNotNone(self.fp.press("s", "/x", body)[1], body)
            self.clock.t += 1
            self.assertIsNotNone(self.fp.press("s", "/x", body)[0], body)      # a press of its own again

    def test_nothing_of_the_form_is_kept(self):
        self.fp.press("sess", "/x", b"ctok=SECRETTOKEN&new=hunter2")
        self.assertNotIn("SECRETTOKEN", repr(self.fp.seen))
        self.assertNotIn("hunter2", repr(self.fp.seen))
        for i in range(S.CONFIRM_TOKEN_KEEP + 5):
            self.fp.press("s", "/x", b"%d" % i)
        self.assertLessEqual(len(self.fp.seen), S.CONFIRM_TOKEN_KEEP)


class Limit(unittest.TestCase):
    def test_one_running_and_per_minute(self):
        clock = Clock()
        lim = S.SessionLimit(3, clock)
        self.assertTrue(lim.enter("a"))
        self.assertFalse(lim.enter("a"))              # one running
        self.assertTrue(lim.enter("b"))               # another session is its own
        lim.leave("a")
        lim.leave("b")
        self.assertTrue(lim.enter("a"))
        lim.leave("a")
        self.assertTrue(lim.enter("a"))
        lim.leave("a")
        self.assertFalse(lim.enter("a"))              # 3 in this minute
        clock.t += 61
        self.assertTrue(lim.enter("a"))
        lim.leave("a")


class Http(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)

    def login(self):
        code, _, h = self.req("POST", "/settings/password", dict(self.origin, **HTML),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return dict(self.origin, Cookie=h["Set-Cookie"].split(";")[0])

    def second_login(self):
        code, _, h = self.req("POST", "/login", self.origin, {"token": PW})
        self.assertEqual(code, 303)
        return dict(self.origin, Cookie=h["Set-Cookie"].split(";")[0])

    def webhook_confirm(self, ck, action="rotate"):
        code, body, _ = self.req("POST", S.WEBHOOK_POST, dict(ck, **HTML), {"source": "radarr", "action": action})
        self.assertEqual(code, 200, body)
        self.assertIn(b"name=confirmed value=1", body)
        tok = _testenv.ctok(body)
        self.assertTrue(tok)
        return tok

    def made(self):
        return bool((self.svc._store().get("webhooks") or {}).get("radarr"))

    def test_webhook_token_once_and_js_off_flow(self):
        self.start()
        ck = self.login()
        tok = self.webhook_confirm(ck)
        form = {"source": "radarr", "action": "rotate", "confirmed": "1", "ctok": tok}
        code, body, _ = self.req("POST", S.WEBHOOK_POST, dict(ck, **HTML), form)       # the person's press
        self.assertEqual(code, 200, body)
        self.assertIn(b"/api/webhooks/radarr/", body)
        self.assertTrue(self.made())
        secret = dict(self.svc._store()["webhooks"])
        # the same form again: a browser gets the confirm page again (a new token), nothing changes
        code, body, _ = self.req("POST", S.WEBHOOK_POST, dict(ck, **HTML), form)
        self.assertEqual(code, 200)
        self.assertIn(b"name=confirmed value=1", body)
        self.assertNotIn(b"/api/webhooks/radarr/", body)
        self.assertNotEqual(_testenv.ctok(body), tok)
        # anything else: a 403
        code, body, _ = self.req("POST", S.WEBHOOK_POST, ck, form)
        self.assertEqual(code, 403)
        self.assertIn(b"confirm page", body)
        self.assertEqual(dict(self.svc._store()["webhooks"]), secret)

    def test_a_used_token_in_a_browser_goes_to_the_first_result_and_runs_nothing(self):
        """1.1.3 (U5-02): the double click on Remove: one removal, and both answers name the same page"""
        self.start()
        ck = dict(self.login(), **HTML)
        self.svc.save_key("RADARR_API_KEY", "a" * 32)
        tok = _testenv.ctok(self.req("POST", "/settings/remove", ck, {"env": "RADARR_API_KEY"})[1])
        form = {"env": "RADARR_API_KEY", "confirmed": "1", "ctok": tok}
        with mock.patch.object(self.svc, "remove_key", side_effect=self.svc.remove_key) as rm:
            one = self.req("POST", "/settings/remove", ck, form)
            two = self.req("POST", "/settings/remove", ck, form)
            self.assertEqual((one[0], two[0]), (303, 303))
            self.assertEqual(one[2]["Location"], two[2]["Location"])
            self.assertNotIn("error=", two[2]["Location"])
            self.assertEqual(rm.call_count, 1)
            # another login with the same token gets nothing from it
            other = dict(self.second_login(), **HTML)
            self.assertNotEqual(self.req("POST", "/settings/remove", other, form)[2].get("Location"),
                                one[2]["Location"])
            self.assertEqual(rm.call_count, 1)

    def test_confirmed_alone_is_not_enough(self):
        self.start()
        ck = self.login()
        tok = self.webhook_confirm(ck)
        code, body, _ = self.req("POST", S.WEBHOOK_POST, ck, {"source": "radarr", "action": "rotate", "confirmed": "1"})
        self.assertEqual(code, 403, body)
        self.assertFalse(self.made())
        # a non-HTML client without confirmed: told to open the confirm page (no "add confirmed=1")
        code, body, _ = self.req("POST", S.WEBHOOK_POST, ck, {"source": "radarr", "action": "rotate"})
        self.assertEqual(code, 400)
        self.assertNotIn(b"add confirmed=1", body)
        self.assertIn(b"confirm page", body)
        # the page's own token still works after those
        code, _, _ = self.req("POST", S.WEBHOOK_POST, ck, {"source": "radarr", "action": "rotate", "confirmed": "1",
                                                            "ctok": tok})
        self.assertEqual(code, 200)
        self.assertTrue(self.made())

    def test_other_session_route_and_fields_refused(self):
        self.start()
        ck = self.login()
        other = self.second_login()
        tok = self.webhook_confirm(ck)
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, other, {"source": "radarr", "action": "rotate",
                                                                  "confirmed": "1", "ctok": tok})[0], 403)
        tok = self.webhook_confirm(ck)
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, ck, {"source": "sonarr", "action": "rotate",
                                                               "confirmed": "1", "ctok": tok})[0], 403)
        tok = self.webhook_confirm(ck)
        self.assertEqual(self.req("POST", S.VIEWER_POST, ck, {"action": "token-create", "confirmed": "1",
                                                              "ctok": tok})[0], 403)
        self.assertFalse(self.made())
        self.assertFalse(self.svc.viewer_state().get("token"))

    def test_expired_refused(self):
        self.start()
        ck = self.login()
        tok = self.webhook_confirm(ck)
        clock = self.svc.confirm_tokens.clock
        with mock.patch.object(self.svc.confirm_tokens, "clock", lambda: clock() + S.CONFIRM_TOKEN_TTL + 5):
            self.assertEqual(self.req("POST", S.WEBHOOK_POST, ck, {"source": "radarr", "action": "rotate",
                                                                   "confirmed": "1", "ctok": tok})[0], 403)
        self.assertFalse(self.made())

    def test_viewer_password_typed_on_the_confirm_page(self):
        self.start()
        ck = self.login()
        code, body, _ = self.req("POST", S.VIEWER_POST, dict(ck, **HTML), {"action": "password-set"})
        self.assertEqual(code, 200)
        tok = _testenv.ctok(body)
        self.assertTrue(tok)
        self.assertIn(b"type=password", body)
        vp = "viewer horse battery staple"
        self.assertEqual(self.req("POST", S.VIEWER_POST, ck, {"action": "password-set", "new": vp, "again": vp,
                                                              "confirmed": "1"})[0], 403)
        self.assertFalse(self.svc.check_viewer_password(vp))
        code, _, _ = self.req("POST", S.VIEWER_POST, ck, {"action": "password-set", "new": vp, "again": vp,
                                                          "confirmed": "1", "ctok": tok})
        self.assertEqual(code, 200)
        self.assertTrue(self.svc.check_viewer_password(vp))

    def test_remove_a_saved_key(self):
        self.start()
        ck = self.login()
        self.svc.save_key("RADARR_API_KEY", "a" * 32)
        code, body, _ = self.req("POST", "/settings/remove", dict(ck, **HTML), {"env": "RADARR_API_KEY"})
        self.assertEqual(code, 200)
        tok = _testenv.ctok(body)
        self.assertEqual(self.req("POST", "/settings/remove", ck, {"env": "RADARR_API_KEY", "confirmed": "1"})[0],
                         403)
        self.assertIn("RADARR_API_KEY", self.svc._store().get("keys") or {})
        self.assertEqual(self.req("POST", "/settings/remove", ck, {"env": "RADARR_API_KEY", "confirmed": "1",
                                                                   "ctok": tok})[0], 200)
        self.assertNotIn("RADARR_API_KEY", self.svc._store().get("keys") or {})

    def test_token_never_logged_or_saved(self):
        self.start()
        ck = self.login()
        tok = self.webhook_confirm(ck)
        self.req("POST", S.WEBHOOK_POST, ck, {"source": "radarr", "action": "rotate", "confirmed": "1", "ctok": tok})
        text = ""
        for root, _d, files in os.walk(self.svc.state_dir):
            for n in files:
                with open(os.path.join(root, n), "rb") as fh:
                    text += fh.read().decode("utf-8", "replace")
        with open(self.svc.secrets_path) as fh:
            text += fh.read()
        self.assertNotIn(tok, text)

    def test_kept_one_step(self):
        """Mute and Discard (and Roll back, own ranks, Stop checking, the wizard's Save) take confirmed=1 alone"""
        self.start()
        ck = self.login()
        with mock.patch.object(self.svc, "mute_check", return_value=("k", "7")), \
                mock.patch.object(self.svc, "set_mute", return_value="muted") as sm:
            code, body, _ = self.req("POST", S.MUTE_POST, ck, {"action": "mute", "key": "k", "days": "7",
                                                               "confirmed": "1"})
        self.assertEqual(code, 200, body)
        sm.assert_called_once()
        with mock.patch.object(self.svc, "discard") as dc:
            code, body, _ = self.req("POST", "/changes/discard", ck, {"confirmed": "1"})
        self.assertLess(code, 400, body)
        dc.assert_called_once()
        # their confirm pages carry no token
        with mock.patch.object(self.svc, "mute_check", return_value=("k", "7")):
            body = self.req("POST", S.MUTE_POST, dict(ck, **HTML), {"action": "mute", "key": "k", "days": "7"})[1]
        self.assertIn(b"name=confirmed value=1", body)
        self.assertEqual(_testenv.ctok(body), "")

    def test_source_names_the_kept_ones(self):
        """the token is asked for only where decision 2 says: never in the kept one-step handlers"""
        src = _testenv.getsource(S.Handler._change_post) + _testenv.getsource(S.Handler._stop_checking_post) + \
            _testenv.getsource(S.Handler._wizard_post)
        self.assertNotIn("_ctok", src)
        ops = _testenv.getsource(S.Handler._ops_post)
        self.assertEqual(ops.count("_ctok_take("), 1)          # the viewer's only, not Roll back or Mute
        self.assertIn("_ctok_take(path, f, tok, VIEWER_TYPED)", ops)


class DangerSave(VR.Base):
    """a Settings save with a danger tick: Report only off (writers back on). An ordinary save stays one step"""

    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_report_only_off_needs_the_token(self):
        self.go()
        ck = dict(self.origin, **self.set_password())
        # turning it on has no danger tick: confirmed=1 alone still saves it
        code, body, _ = self.req("POST", S.CONFIG_POST, ck, {"section": "report_only", "enabled": "on",
                                                             "confirmed": "1"})
        self.assertEqual(code, 200, body)
        self.assertTrue(self.svc.report_only_on())
        form = {"section": "report_only", "enabled": "off"}
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        self.assertEqual(code, 200, body)
        tok = _testenv.ctok(body)
        self.assertTrue(tok)
        sure = dict(form, confirmed="1", understood="1")
        self.assertEqual(self.req("POST", S.CONFIG_POST, ck, sure)[0], 403)
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), sure)
        self.assertEqual(code, 200)                                    # the confirm page again, a new token
        self.assertIn(b"name=understood value=1 required", body)
        self.assertTrue(self.svc.report_only_on())
        self.assertIs(self.live()["report_only"]["enabled"], True)
        tok2 = _testenv.ctok(body)
        self.assertNotEqual(tok2, tok)
        # the tick box is still checked first
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1", ctok=tok2))
        self.assertIn("error=", h["Location"])
        self.assertTrue(self.svc.report_only_on())
        # the person's press: the confirm page's own form
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(sure, ctok=tok))
        self.assertEqual(code, 303)
        self.assertIs(self.live()["report_only"]["enabled"], False)
        # on again: the used token is refused, the other page's still good
        self.req("POST", S.CONFIG_POST, ck, {"section": "report_only", "enabled": "on", "confirmed": "1"})
        self.assertTrue(self.svc.report_only_on())
        self.assertEqual(self.req("POST", S.CONFIG_POST, ck, dict(sure, ctok=tok))[0], 403)
        self.assertTrue(self.svc.report_only_on())
        self.assertEqual(self.req("POST", S.CONFIG_POST, ck, dict(sure, ctok=tok2))[0], 200)
        self.assertFalse(self.svc.report_only_on())


class WhatIfLimit(D.HttpBase):
    def test_one_running_and_about_30_a_minute(self):
        self.start()
        gate, inside = threading.Event(), threading.Event()

        def slow(*a, **k):
            if not inside.is_set():                   # the first one waits until the test lets it go
                inside.set()
                gate.wait(10)
            return {"instances": {}}
        out = []
        with mock.patch.object(self.svc, "what_if", side_effect=slow):
            t = threading.Thread(target=lambda: out.append(self.req("GET", "/api/what-if?group=X&tier=t1")))
            t.start()
            self.assertTrue(inside.wait(10))
            code, body, h = self.req("GET", "/api/what-if?group=X&tier=t1")
            self.assertEqual(code, 429)
            self.assertTrue(h.get("Content-Type", "").startswith("application/json"))
            self.assertEqual(json.loads(body)["busy"], True)
            self.assertIn("Try again in a moment", json.loads(body)["error"])
            # another login session is its own
            self.assertEqual(self.req("GET", "/api/what-if?group=X&tier=t1", {"Cookie": "oa_session=other"})[0], 200)
            gate.set()
            t.join(10)
        self.assertEqual(out[0][0], 200)
        with mock.patch.object(self.svc, "what_if", return_value={"instances": {}}):
            codes = [self.req("GET", "/api/what-if?group=X&tier=t1")[0] for _ in range(S.WHATIF_PER_MINUTE)]
        # one already counted above (and refused one doesn't count): 29 more pass, then 429s
        self.assertEqual(codes.count(200), S.WHATIF_PER_MINUTE - 1)
        self.assertEqual(codes[-1], 429)
        # the What if page itself (no script) has no limit
        with mock.patch.object(self.svc, "what_if", return_value={"instances": {}}):
            self.assertNotEqual(self.req("GET", "/what-if?group=X&tier=t1")[0], 429)


class NoScript(unittest.TestCase):
    def test_bundle_form_page_loads_no_script(self):
        body = S.support_bundle_html(True)
        self.assertIn(f"action='{S.BUNDLE_POST}'", body)
        self.assertTrue(S.NO_SCRIPT_RX.search(body))
        with mock.patch.object(S, "script_html", return_value="<script type=module src='/ui/js/x/app.mjs'></script>"):
            self.assertEqual(S.page_script("About", "<p>about</p>" + body), "")
            self.assertNotEqual(S.page_script("About", "<p>about</p>" + S.support_bundle_html(False)), "")
            # the narrowest match: another form, or a link to the bundle, keeps the script
            self.assertNotEqual(S.page_script("Tasks", "<form method=post action='/jobs/run'></form>"
                                                       "<a href='/system/about#support'>bundle</a>"), "")


if __name__ == "__main__":
    unittest.main()
