"""1.2.6, F3-4: queue-clean --look (what Queue's Check now will run) reads the queues and renews the report, and nothing else:
no removal, no strike, no alert used up. Offline, on the adversarial tests' fake Radarr and Sonarr.
Run: python3 -m unittest tests.test_queue_look"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_features as F  # noqa: E402
import test_wanted_unread as U  # noqa: E402

FILES = ("queue-strikes.json", T.QUEUE_STRIKE_LOG, "grab-loops-seen.json", "queue-messages.json", "content-verdicts.json", T.QUEUE_SLOW)


class Look(RV.Base):
    def setUp(self):
        super().setUp()
        self.t = T.time.time()
        p = mock.patch.object(T.time, "time", lambda: self.t)
        p.start()
        self.addCleanup(p.stop)
        # stuck, and another download of the same client that moves: so the line is up and the strike counts
        self.stuck = F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", sizeleft=5e9, downloadClient="c", status="warning",
                            errorMessage="The download is stalled with no connections")
        self.radarr.queue = [self.stuck, F.qrec(2, "M.2.1080p.x264-G", downloadId="H2", sizeleft=5e9, downloadClient="c", timeleft="00:10:00")]

    def go(self, **kw):
        self.t += 3 * 3600
        kw = dict({"apply": False, "hold_not_upgrade": ""}, **kw)
        return self.run_cmd(T.cmd_queue_clean, **kw)

    def path(self, name):
        return T.state_path(self.model, name)

    def report(self):
        with open(self.path("queue-clean.json")) as fh:
            return json.load(fh)

    def row(self, i=1):
        return next((r for r in self.report()["rows"] if r["queue_id"] == i), None)

    def bytes(self):
        out = {}
        for f in FILES:
            if os.path.exists(self.path(f)):
                with open(self.path(f), "rb") as fh:
                    out[f] = fh.read()
        return out

    def test_ten_looks_one_strike_short_change_nothing(self):
        for _ in range(2):
            self.go(apply=True)
        self.assertEqual(self.row()["strikes"], 2)
        before, journals = self.bytes(), sorted(os.listdir(self.path("journals")))
        self.assertIn("queue-strikes.json", before)
        with mock.patch.object(self.radarr, "delete", side_effect=AssertionError("a look removed a download")):
            for _ in range(10):
                self.assertEqual(self.go(look=True)[0], 0)
                self.assertEqual((self.row()["strikes"], self.row()["act"]), (2, False))
        self.assertEqual((self.bytes(), sorted(os.listdir(self.path("journals")))), (before, journals))
        self.assertTrue(self.report()["look"])
        self.go()
        self.assertEqual(self.row()["strikes"], 3)                       # the next run counts one
        self.assertNotIn("look", self.report())

    def test_a_read_only_library_is_read_and_nothing_else(self):
        self.model.inst("radarr")["mode"] = "protect"
        self.assertTrue(self.model.protected("radarr"))
        for _ in range(2):
            self.go(apply=True)
        before = self.bytes()
        with mock.patch.object(self.radarr, "delete", side_effect=AssertionError("a look removed a download")):
            for _ in range(3):
                self.assertEqual(self.go(look=True)[0], 0)
        self.assertEqual((self.row()["strikes"], self.row()["report_only"], self.bytes()), (2, True, before))

    def test_a_download_that_left_leaves_the_page(self):
        self.go()
        self.radarr.queue = self.radarr.queue[1:]
        self.go(look=True)
        self.assertIsNone(self.row())

    def test_it_is_refused_with_a_flag_that_removes(self):
        for kw in ({"apply": True}, {"only_ids": "radarr|H1|stalled"}, {"preview": True}):
            with self.assertRaises(T.Abort):
                self.go(look=True, **kw)
        self.assertFalse(os.path.exists(self.path("queue-clean.json")))
        with T._run_lock(self.path("queue-clean.lock")) as mine:
            self.assertTrue(mine)
            with self.assertRaises(T.Abort) as cm:
                self.go(look=True)
        self.assertIn("running now", str(cm.exception))

    def test_a_library_that_breaks_off_keeps_its_rows_with_their_time(self):
        self.go()
        at, before = self.report()["at"], self.bytes()
        with mock.patch.object(T, "queue_read", side_effect=RuntimeError("HTTP 503")):
            with self.assertRaises(RuntimeError):
                self.go()                                                # a run still stops there
        before = self.bytes()
        real = T.queue_read
        with mock.patch.object(T, "queue_read", lambda c, *a, **k: (_ for _ in ()).throw(RuntimeError("HTTP 503"))
                               if c is self.radarr else real(c, *a, **k)):
            self.assertEqual(self.go(look=True)[0], 0)
            self.go(look=True)
        r = self.report()
        self.assertEqual((r["kept"], self.row()["downloadId"]), ({"radarr": at}, "H1"))
        self.assertEqual({x["downloadId"] for x in r["queued"] if x["instance"] == "radarr"}, {"H1", "H2"})
        self.assertIn("radarr", r["queued_libs"])
        self.assertEqual(self.bytes(), before)
        for h in (S.render_queue(r, None, "x"), S.render_queue_strikes(r, None)):
            self.assertIn("radarr didn't answer the last check. Its downloads here are from", U.words(h))
        self.go(look=True)
        self.assertEqual(self.report()["kept"], {})

    def test_one_that_breaks_off_after_its_queue_was_read_is_not_said_to_be_read_whole(self):
        self.go()
        for was in (False, True):
            r = self.report()
            r["queued_libs"] = ["radarr"] if was else []
            with open(self.path("queue-clean.json"), "w") as fh:
                json.dump(r, fh)
            with mock.patch.object(T, "queue_block_message", side_effect=RuntimeError("HTTP 503")):
                self.assertEqual(self.go(look=True)[0], 0)
            r = self.report()
            self.assertIn("radarr", r["kept"])
            self.assertEqual("radarr" in r["queued_libs"], was)

    def test_a_new_grab_loop_is_left_for_the_run_that_alerts(self):
        loop = {"m1": {"title": "M", "grabs": 4, "imported": 0, "failed": 0}}
        with mock.patch.object(T, "grab_loops", lambda *a, **k: json.loads(json.dumps(loop))):
            self.assertNotIn("GRAB LOOP NEW", self.go(look=True)[1])
            self.assertIn("GRAB LOOP NEW", self.go()[1])

    def test_the_words(self):
        self.go(look=True)
        w = U.words(S.render_queue(self.report(), None, "x"))
        self.assertIn("That check only looked: it removed nothing and gave no strike.", w)
        self.assertNotIn("didn't answer the last check", w)
        self.assertEqual(S.queue_kept({"kept": {"a": "x", "b": None}}), {})
        self.assertEqual(S.queue_kept({"kept": [1]}), {})


if __name__ == "__main__":
    unittest.main()
