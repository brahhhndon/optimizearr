"""1.2.6, F3-4: Check now on Queue and Strikes. One press runs `queue-clean --look` with fixed arguments and nothing else,
never beside the job, at most once in 2 minutes, and only for the owner. Offline.
Run: python3 -m unittest tests.test_queue_check_now"""
import datetime, json, os, subprocess, sys, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_home_look as H  # noqa: E402
import test_ux_actions as U  # noqa: E402
import test_wanted_unread as W  # noqa: E402

REP = {"at": "2026-12-09T10:00:00", "rows": [{"instance": "radarr", "downloadId": "D1", "category": "stalled", "act": False,
                                              "title": "M", "release": "R", "detail": "x", "strikes": 1}], "settings": {}}


class CheckNow(U.D.HttpBase):
    html, login = U.BulkService.html, U.BulkService.login

    def start(self, *a, **k):
        super().start(*a, **k)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.ran = []
        self.now = datetime.datetime(2026, 12, 9, 10, 30)
        self.svc.clock = lambda: self.now
        self.answer, self.rc, self.said = {"ok": True, "look": True, "kept": {}}, 0, ""

        def run(args, timeout):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, self.rc, self.said + "\n" + (json.dumps(self.answer) if not self.rc else ""), "")
        self.svc.act_runner = run

    def press(self, h=None, back=None):
        code, _, hd = self.req("POST", S.QUEUE_LOOK_POST, h or self.html(self.ck), {"back": back} if back else {})
        return code, hd.get("Location", ""), (list(self.svc.flash.values()) or [""])[-1]

    def begin(self):
        self.start()
        self.ck = self.login()

    def test_a_press_only_looks_also_when_the_job_removes(self):
        self.begin()
        with mock.patch.object(self.svc, "queue_apply_hold", return_value=None), \
                mock.patch.object(self.svc, "not_upgrade_args", return_value=["--hold-not-upgrade", "why"]):
            code, to, msg = self.press()
        self.assertEqual((code, to.split("msg=")[0]), (303, "/queue?"))
        self.assertIn("It only looked: nothing was removed.", str(msg))
        self.assertEqual(len(self.ran), 1)
        self.assertEqual(self.ran[0][-4:], ["queue-clean", "--look", "--hold-not-upgrade", "why"])
        for flag in ("--apply", "--understood", "--preview"):
            self.assertNotIn(flag, self.ran[0])
        self.assertNotIn("queue-clean", S.RUN_NOW)
        self.assertNotIn(S.QUEUE_LOOK_POST, S.JS_POSTS)
        self.assertFalse(self.svc.queue_looking)

    def test_the_form_adds_nothing_to_the_command(self):
        self.begin()
        self.req("POST", S.QUEUE_LOOK_POST, self.html(self.ck), {"apply": "1", "only_ids": "radarr|D1|malware", "confirmed": "1"})
        self.assertEqual(self.ran[0][-2:], ["queue-clean", "--look"])

    def test_it_comes_back_to_the_page_it_was_pressed_on(self):
        self.begin()
        for back, to in (("/queue/strikes", "/queue/strikes?"), ("/queue?lib=radarr", "/queue?lib=radarr&"),
                         ("//evil.example", "/queue?"), ("/settings", "/queue?")):
            self.svc.act_at.clear()
            self.assertTrue(self.press(back=back)[1].startswith(to + "msg="), back)

    def test_a_library_that_did_not_answer_is_named(self):
        self.begin()
        self.answer["kept"] = {"sonarr": "2026-12-09T09:00:00"}
        self.assertIn("sonarr didn't answer: the downloads shown for it are from an earlier check.", str(self.press()[2]))

    def test_twice_in_two_minutes(self):
        self.begin()
        self.press()
        self.now += datetime.timedelta(seconds=30)
        code, to, msg = self.press()
        self.assertIn("error=", to)
        self.assertIn("wait 90 seconds before pressing it again.", str(msg))
        self.assertIn("class='warn", S.flash_html("", str(msg)).replace('"', "'").replace("class=warn", "class='warn"))
        self.assertEqual(self.req("POST", S.QUEUE_LOOK_POST, dict(self.origin, **self.ck), {})[0], 429)
        self.assertEqual(len(self.ran), 1)
        self.now += datetime.timedelta(seconds=90)
        self.assertIn("msg=", self.press()[1])
        self.assertEqual(len(self.ran), 2)

    def test_never_beside_the_job(self):
        self.begin()
        for how in ("running", "queued"):
            with self.subTest(how):
                self.svc.running, self.svc.queue = ("queue-clean", []) if how == "running" else (None, ["queue-clean"])
                self.assertIn("a check is running now", str(self.press()[2]))
        self.svc.running, self.svc.queue = None, []
        self.assertEqual(self.ran, [])
        # a run from the command line holds the lock
        self.rc, self.said = 1, "STOP: queue-clean is running now (another run holds its lock); try again when it has finished"
        msg = str(self.press()[2])
        self.assertIn("a check is running now", msg)
        self.assertNotIn("lock", msg)
        self.assertFalse(self.svc.queue_looking)

    def test_another_stop_says_its_reason(self):
        self.begin()
        self.rc, self.said = 2, "STOP: queue_clean.strikes must be a number"
        msg = str(self.press()[2])
        self.assertIn("queue_clean.strikes must be a number", msg)
        self.assertNotIn("couldn't read", msg)

    def test_the_job_waits_for_a_look(self):
        self.begin()
        self.svc.queue[:] = ["queue-clean"]
        with mock.patch.object(self.svc, "run_job") as run:
            self.svc.queue_looking = True
            self.svc.tick()
            self.assertEqual((run.call_count, self.svc.queue[:1]), (0, ["queue-clean"]))
            self.svc.queue_looking = False
            self.svc.tick()
            self.assertEqual(run.call_args[0][0], "queue-clean")

    def test_a_second_press_while_one_reads(self):
        self.begin()
        go, on = threading.Event(), threading.Event()
        self.addCleanup(go.set)
        run = self.svc.act_runner
        self.svc.act_runner = lambda *a: (on.set(), go.wait(20), run(*a))[2]
        t = threading.Thread(target=self.svc.queue_look, daemon=True)
        t.start()
        self.assertTrue(on.wait(20))
        with self.assertRaisesRegex(BlockingIOError, "A check is running now"):
            self.svc.queue_look()
        go.set()
        t.join(20)
        self.assertFalse(self.svc.queue_looking)

    def test_before_setup_and_in_safe_mode(self):
        self.begin()
        with mock.patch.object(self.svc, "jobs_wait_setup", return_value=True):
            self.assertIn("waits for setup", str(self.press()[2]))
        self.svc.safe_mode = "x"
        with self.assertRaises(ValueError):
            self.svc.queue_look()
        self.assertEqual(self.ran, [])

    def test_refused_by_get_cross_origin_and_a_token_alone(self):
        self.begin()
        self.assertEqual(self.req("GET", S.QUEUE_LOOK_POST, self.html(self.ck))[2]["Location"], "/queue")
        self.assertEqual(self.req("POST", S.QUEUE_LOOK_POST, dict(self.ck, Accept="text/html"), {})[0], 403)
        self.assertEqual(self.req("POST", S.QUEUE_LOOK_POST, self.html(), {})[0] in (303, 401), True)
        self.assertEqual(self.ran, [])

    def test_a_token_alone_is_refused(self):
        self.start(U.D.TOKEN)
        self.assertEqual(self.req("POST", S.QUEUE_LOOK_POST, {"Authorization": f"Bearer {U.D.TOKEN}"}, {})[0], 403)
        self.assertEqual(self.ran, [])


class Reader(H.Base):
    def test_a_viewer_can_not_press_it(self):
        self.start()
        self.svc.set_password(H.PW, H.PW)
        self.svc.set_viewer_password(H.VPW, H.VPW)
        with mock.patch.object(self.svc, "queue_look") as look:
            code = self.req("POST", S.QUEUE_LOOK_POST, dict(self.cookie(H.VPW), **self.origin), {})[0]
        self.assertEqual((code, look.call_count), (403, 0))


class Page(unittest.TestCase):
    def test_the_button_on_both_pages_and_none_for_a_reader(self):
        for h in (S.render_queue(REP, None, "x"), S.render_queue_strikes(REP, None),
                  S.render_queue_strikes(dict(REP, rows=[]), None)):
            self.assertIn(f"action='{S.QUEUE_LOOK_POST}'", h)
            self.assertIn("Check now Only looks. Nothing is removed.", W.words(h))
            for login in (None, "/queue"):
                w = S.viewer_html(h, login)
                self.assertNotIn(S.QUEUE_LOOK_POST, w)
                self.assertNotIn("Only looks", w)
                self.assertIn("Checked ", w + "Checked " * ("No strikes." in w))

    def test_it_comes_back_to_the_filters(self):
        self.assertIn("name=back value='/queue?lib=radarr'", S.render_queue(REP, None, "x", q={"lib": "radarr"}))
        self.assertIn("name=back value='/queue/strikes'", S.render_queue_strikes(REP, None))


if __name__ == "__main__":
    unittest.main()
