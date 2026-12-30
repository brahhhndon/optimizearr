"""Leaving Soon's Preview now (1.3.0, M1-4; docs/write-gates.md, Leaving Soon): exactly `leaving-soon`, never --apply, and only while
Leaving Soon is off. Made-up names."""
import os, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402


class Preview(D.HttpBase):
    html = ST.Page.html

    def setUp(self):
        super().setUp()
        self.start()
        self.ck = dict(self.origin, Accept="text/html", **ST.Page.set_password(self))
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.ran, self.rc = [], 0

        def run(args, timeout, **kw):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, self.rc, "STOP: no answer\n" if self.rc else "", "")
        self.svc.act_runner = run
        self.svc.cfg["leaving_soon"] = {"enabled": False, "libraries": {}}

    def post(self, form=(), hd=None):
        return self.req("POST", S.LS_PREVIEW_POST, hd or self.ck, list(form))

    def said(self):
        return str(list(self.svc.flash.values())[-1])

    def test_exactly_the_dry_run(self):
        code, _, h = self.post()
        self.assertEqual((code, h["Location"].startswith("/leaving-soon?msg=")), (303, True), h["Location"])
        self.assertEqual(len(self.ran), 1)
        self.assertEqual(self.ran[0][-1], "leaving-soon")
        self.assertNotIn("--apply", self.ran[0])
        self.assertIn("Nothing was changed", self.said())

    def test_refused(self):
        self.svc.cfg["leaving_soon"]["enabled"] = True
        self.assertIn("error=", self.post()[2]["Location"])
        self.assertIn("Leaving Soon is on", self.said())
        self.svc.cfg["leaving_soon"]["enabled"] = False
        self.assertIn("error=", self.post([("apply", "1")])[2]["Location"])
        with self.svc.ls_preview_lock:
            self.assertIn("error=", self.post()[2]["Location"])
        self.assertIn("running already", self.said())
        self.assertEqual(self.post(hd=dict(self.ck, Origin="http://evil.invalid"))[0], 403)
        self.assertNotIn("Location", {k: v for k, v in self.post(hd=dict(self.origin))[2].items() if "msg=" in str(v)})
        self.assertEqual(self.ran, [])
        self.assertNotIn(S.LS_PREVIEW_POST, S.JS_POSTS)
        self.assertNotIn("leaving-soon", S.RUN_NOW)

    def test_a_run_that_stopped_says_so(self):
        self.rc = 1
        self.assertIn("error=", self.post()[2]["Location"])
        self.assertIn("no answer", self.said())

    def test_the_button_is_there_only_when_it_can_run(self):
        d = {"libraries": ["radarr"], "dry_run": "arrtool.py leaving-soon", "enabled": False, "preview": None}
        self.assertIn(f"action='{S.LS_PREVIEW_POST}'", S.ls_preview_html(d))
        self.assertIn("Preview now", S.ls_preview_html(d))
        self.assertIn("Preview again", S.ls_preview_html(dict(d, preview={"at": None, "libraries": [], "error": None})))
        self.assertEqual(S.ls_preview_html(dict(d, libraries=[])), "")
        self.assertNotIn(S.LS_PREVIEW_POST, S.ls_preview_html(dict(d, needs_server="x", preview={"at": None, "libraries": []})))


if __name__ == "__main__":
    unittest.main()
