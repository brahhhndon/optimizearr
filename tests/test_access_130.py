"""1.3.0, logins and quicker buttons: the tests and the single media server refresh are one press.
Offline: a real page server on 127.0.0.1 and a fake arrtool. Run: python3 -m unittest discover -s tests -v"""
import os, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

ONE_PRESS = ("prowlarr-retest", "arr-retest", "ms-refresh")
RK = "a" * 32


class OnePress(VR.Base):
    """X11-5: Retest and Refresh in Jellyfin or Emby have no confirm page; Sync and every setting change keep theirs"""
    FORMS = ({"do": "prowlarr-retest", "target": "all"}, {"do": "prowlarr-retest", "target": "5"},
             {"do": "arr-retest", "instance": "radarr"}, {"do": "ms-refresh", "server": "emby", "rk": RK})

    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()
        self.svc.cfg["emby"] = {"url": "http://emby.invalid:8096", "sections": ["1"]}
        self.ran = []

        def run(args, limit, **kw):
            self.ran.append([a for a in args if a.startswith("--do=") or a == "--preview"])
            out = '{"ok": true, "preview": {"title": "Sync", "rows": []}}' if "--preview" in args else \
                '{"ok": true, "message": "done just now"}'
            return subprocess.CompletedProcess(args, 0, out + "\n", "")
        self.svc.act_runner = run

    def test_one_press_sends_it_and_says_so(self):
        for f in self.FORMS:
            with self.subTest(**f):
                self.ran.clear()
                self.clock.advance(seconds=200)
                code, _, h = self.req("POST", S.ACT_POST, self.html(self.ck), dict(f, back="/apps"))
                self.assertEqual(code, 303)
                self.assertIn("msg=", h["Location"])
                self.assertEqual(self.ran, [[f"--do={f['do']}"]])            # sent once, no preview read before it

    def test_the_other_checks_stay(self):
        f = dict(self.FORMS[0], back="/apps")
        self.assertEqual(self.req("POST", S.ACT_POST, {"Accept": "text/html"}, f)[0], 403)      # another origin
        vck = self.viewer_login(self.ck)
        self.assertEqual(self.req("POST", S.ACT_POST, self.html(vck), f)[0], 403)
        self.svc.cfg["report_only"] = {"enabled": True}
        self.assertEqual(self.req("POST", S.ACT_POST, self.html(self.ck), f)[0], 409)
        self.assertEqual(self.ran, [])
        self.assertNotIn(S.ACT_POST, S.JS_POSTS)

    def test_sync_still_asks(self):
        code, body, _ = self.req("POST", S.ACT_POST, self.html(self.ck), {"do": "prowlarr-sync", "back": "/apps"})
        self.assertEqual(code, 200)
        self.assertIn("name=confirmed value=1", body.decode())
        self.assertEqual(self.ran, [["--do=prowlarr-sync", "--preview"]])

    def test_only_these_three_left_the_confirm_list(self):
        for do in ONE_PRESS:
            self.assertNotIn(do, S.CONFIRM_ACTS)
        self.assertEqual([d for d, r in T.WRITE_TABLE.items() if r.confirm == "none"], ["prowlarr-retest", "arr-retest"])
        self.assertEqual(set(T.FIX_ACTIONS) - set(T.CONFIRM_ACTIONS), {"prowlarr-retest", "arr-retest"})
        # the button for up to 20 keeps its page and its tick box
        self.assertEqual(T.BULK_ACT_MAX["ms-refresh"], 20)
        self.assertNotIn("ms-refresh", T.BULK_ACT_NO_TICK)

    def test_a_label_without_a_question_has_no_dots(self):
        S.PAGE_AUTH_FN = lambda: True
        libs = {"radarr": {"app": "radarr"}}
        acts = S.fleet_acts("prowlarr", "", {"key": "IndexerStatusCheck"}) + \
            S.fleet_acts("prowlarr", "", {"key": "prowlarr-failing", "ref": {"indexer": 5}}) + \
            S.fleet_acts("arr", "radarr", {"key": "IndexerStatusCheck"}, libs) + S.ms_refresh_acts("emby", RK, "Heat")
        seen = set()
        for a in acts:
            seen.add(a["do"])
            with self.subTest(do=a["do"]):
                self.assertEqual(a["label"].endswith("…"), a["do"] in S.CONFIRM_ACTS, a["label"])
                self.assertIn("</form>", S.act_form(a, "/apps"))
                if a["do"] in ONE_PRESS:
                    self.assertNotIn("asks", S.ACT_HINT[a["do"]].lower())
        self.assertLessEqual(set(ONE_PRESS), seen)


if __name__ == "__main__":
    unittest.main()
