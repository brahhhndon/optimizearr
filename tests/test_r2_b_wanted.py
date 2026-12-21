"""Round 2 batch B, Wanted: a failed read never replaces a library's good read (a time limit, a busy run, a STOP for
the whole run or one library failing inside it: the read stays, with the failure as a note on its age), the run of
every library gets a time limit that grows with the libraries, the background reader never stays "reading again…",
and one read that works clears the last Apps check's "not answering" for that library.
Offline: fake runners. Run: python3 -m unittest tests.test_r2_b_wanted"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402
import service as S  # noqa: E402
import test_r112_b_wanted as W  # noqa: E402


class Kept(W.Base):
    def old_reads(self):
        old = time.monotonic() - S.WANTED_TTL - 5
        for n in self.libs:
            self.svc.wanted_cache[(n, 1, "newest")] = (old, W.one(n, self.app(n), at="2026-12-21T09:00:00"))

    def view_after(self, run):
        self.old_reads()
        self.svc.explain_runner = run
        first = self.svc.wanted_every()
        self.assertTrue(all(isinstance(v, dict) and v.get("reading") for _n, v in first))
        self.wait_bg()
        return dict(self.svc.wanted_every())

    def assert_kept(self, got, words=None):
        for n in self.libs:
            v = got[n]
            self.assertIsInstance(v, dict, n)                       # the read, never failure words in its place
            self.assertEqual(v["instance"], n)
            self.assertTrue(v.get("failed"), n)
            self.assertFalse(v.get("reading"), n)               # not read again for WANTED_FAIL_TTL
            if words:
                self.assertIn(words, v["failed"])

    def test_a_time_limit_keeps_every_read_with_a_note(self):
        def run(args, timeout=None):
            raise subprocess.TimeoutExpired(args, 120)
        got = self.view_after(run)
        self.assert_kept(got, "not read this time: the read of all libraries stopped at 120 s")
        self.assertFalse(any("took too long" in v["failed"] for v in got.values()))
        h = S.render_wanted(None, None, self.libs, self.svc.libs(), every=list(got.items()))
        self.assertIn("the last read failed", h)
        self.assertIn(f"check={self.libs[0]}'>Check again</a>", h)
        self.assertNotIn("No library could be read", h)
        assert_scripts_ok(self, h)

    def test_a_library_never_read_says_it_took_too_long(self):
        def run(args, timeout=None):
            raise subprocess.TimeoutExpired(args, 120)
        self.svc.explain_runner = run
        never = self.libs[0]
        old = time.monotonic() - S.WANTED_TTL - 5
        for n in self.libs[1:]:
            self.svc.wanted_cache[(n, 1, "newest")] = (old, W.one(n, self.app(n)))
        got = dict(self.svc.wanted_every())
        self.wait_bg()
        got = dict(self.svc.wanted_every())
        self.assertIsInstance(got[never], str)
        self.assertIn(f"{never} took too long", got[never])
        self.assertIsInstance(got[self.libs[1]], dict)

    def test_busy_keeps_every_read(self):
        self.fake()
        self.svc.extras_lock.acquire()
        try:
            with mock.patch.object(S, "WANTED_BG_LOCK_WAIT", 0.05):
                got = self.view_after(self.svc.explain_runner)
        finally:
            self.svc.extras_lock.release()
        self.assert_kept(got, "Another read from the apps is running")

    def test_a_stop_for_the_whole_run_keeps_every_read(self):
        def run(args, timeout=None):
            return subprocess.CompletedProcess(args, 2, "", "STOP: the config can't be read\n")
        self.assert_kept(self.view_after(run))

    def test_one_library_failing_inside_the_run_keeps_its_own_read(self):
        bad = self.libs[0]
        self.fake(fail={bad})
        got = self.view_after(self.svc.explain_runner)
        self.assertIsInstance(got[bad], dict)
        self.assertIn("took too long", got[bad]["failed"])
        self.assertTrue(all(not got[n].get("failed") for n in self.libs[1:]))
        # one library's own tab says the same, with its read
        d = self.svc.wanted(bad, 1, "newest")
        self.assertTrue(d.get("failed"))
        self.assertFalse(d.get("reading"))
        h = S.render_wanted(d, bad, self.libs, self.svc.libs())
        self.assertIn("the last read failed", h)

    def test_after_a_minute_it_is_read_again_and_the_note_goes(self):
        bad = self.libs[0]
        self.fake(fail={bad})
        self.view_after(self.svc.explain_runner)
        with self.svc.lock:
            t, w = self.svc._wanted_fails()[bad]
            self.svc._wanted_fails()[bad] = (t - S.WANTED_FAIL_TTL - 1, w)
        self.fake()
        got = dict(self.svc.wanted_every())
        self.assertTrue(got[bad].get("reading"))                    # read again, the old read and note shown meanwhile
        self.wait_bg()
        got = dict(self.svc.wanted_every())
        self.assertFalse(got[bad].get("failed"))

    def test_the_time_limit_grows_with_the_libraries(self):
        self.assertEqual(S.Service._wanted_all_timeout(1), 120)
        self.assertEqual(S.Service._wanted_all_timeout(8), 240)
        self.assertEqual(S.Service._wanted_all_timeout(40), 300)
        seen = []

        def fake_run(argv, **kw):
            seen.append(kw.get("timeout"))
            return subprocess.CompletedProcess(argv, 0, json.dumps({"libraries": {}}) + "\n", "")
        self.svc.explain_runner = S.Service._run_explain
        with mock.patch.object(S.subprocess, "run", fake_run):
            self.svc._wanted_read_many(self.libs)
        self.assertEqual(seen, [S.Service._wanted_all_timeout(len(self.libs))])
        with mock.patch.object(S.subprocess, "run", fake_run):
            S.Service._run_explain(["x"])                          # every other caller: 120 s as before
        self.assertEqual(seen[-1], 120)


class Reader(W.Base):
    def test_reading_marks_cleared_whatever_raises(self):
        self.fake()
        with mock.patch.object(S.Service, "_wanted_store", side_effect=KeyError("boom")):
            t = self.svc.wanted_refresh(self.libs)
            t.join(10)
        self.assertFalse(t.is_alive())
        self.assertFalse(self.svc.wanted_reading())


class AppsCheck(W.Base):
    def down(self, lib):
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": (datetime.datetime.now() - datetime.timedelta(seconds=30)).isoformat(timespec="seconds"),
                       "instances": {}, "unreachable": [lib], "connect_errors": {lib: "timed out"}}, fh)

    def test_one_good_read_clears_the_refusal_for_the_library(self):
        self.fake()
        lib = self.libs[0]
        self.down(lib)
        self.assertTrue(self.svc.apps_check_down(lib))
        self.svc.wanted(lib, 1, "newest", fresh=True)               # Check again / Try anyway worked
        self.assertIsNone(self.svc.apps_check_down(lib))
        self.fake(fail={lib})                                       # a failed read: refused at once again
        with self.assertRaises(RuntimeError):
            self.svc.wanted(lib, 2, "oldest", fresh=True)
        self.assertTrue(self.svc.apps_check_down(lib))

    def test_a_stale_read_of_a_down_library_is_shown_with_why(self):
        self.fake()
        lib = self.libs[0]
        self.down(lib)
        self.svc.wanted_cache[(lib, 1, "newest")] = (time.monotonic() - S.WANTED_TTL - 5, W.one(lib, self.app(lib)))
        got = dict(self.svc.wanted_every())
        self.assertIsInstance(got[lib], dict)
        self.assertIn("not answering at the last Apps check", got[lib]["failed"])
        self.wait_bg()
        self.assertTrue(all(lib not in x.split("=", 1)[1].split(",") for a in self.ran for x in a
                            if x.startswith("--libs=")))

    def test_check_again_on_every_library_keeps_the_read_and_reads_it(self):
        self.fake()
        lib = self.libs[0]
        self.down(lib)
        self.svc.wanted_cache[(lib, 1, "newest")] = (time.monotonic(), W.one(lib, self.app(lib)))
        self.svc.wanted_check(lib)
        got = dict(self.svc.wanted_every())
        self.assertTrue(got[lib].get("reading"))                    # shown at once, being read
        self.wait_bg()
        self.assertTrue(any(lib in x.split("=", 1)[1].split(",") for a in self.ran for x in a
                            if x.startswith("--libs=")))


if __name__ == "__main__":
    unittest.main()
