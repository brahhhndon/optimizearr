"""1.1.3: very long series on the title page (U1-01, U1-02). Every season's files are read and shown (the page kept the
400 oldest before), the arr is asked for everything together and a long series' files in parts, only the newest
history rows are asked for, the last read of a slow title is shown at once with its age, and the slow-page log names
the read that was slow. Offline: a made-up 800-episode series on a fake Sonarr (tests/_fakearr.py LongShow).
Run: PYTHONPATH=tests python3 -m unittest test_long_series"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import _fakearr as F  # noqa: E402
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_r112_b_title as TB  # noqa: E402
import test_title_page as TP  # noqa: E402


class Model:
    """what title_info asks of the config model for a read-only library"""
    c = {}                               # a config with no upgrade search
    dec = {}

    def __init__(self):
        self.state_dir = tempfile.mkdtemp()

    def tool_info(self):
        return {}

    def inst(self, n):
        return {"app": "sonarr", "mode": "protect"}

    def protected(self, n):
        return True


class Reads(unittest.TestCase):
    def info(self, long):
        arr = F.FakeArr("sonarr", long)
        self.addCleanup(arr.stop)
        cli = T.Client(arr.url + "/api/v3", F.KEY, "sonarr", "sonarr", True, retry_waits=[])
        res = T.title_info(Model(), "sonarr", cli, "sonarr", 9)
        self.assertNotIn("error", res["search"] or {})           # the stand-in is enough for the search's part too
        return res, arr

    def test_every_season_has_its_files(self):
        res, _ = self.info(F.LongShow(800, 40))
        self.assertEqual((len(res["files"]), res["files_total"]), (800, 800))
        self.assertEqual({f["season"] for f in res["files"]}, set(range(1, 41)))

    def test_a_long_series_is_read_in_parts_and_only_its_newest_history(self):
        long = F.LongShow(800, 2500)
        res, _ = self.info(long)
        self.assertEqual(sorted(x for x in long.asked if x[0] == "/episodefile"), [("/episodefile", 200)] * 4)
        self.assertEqual([x for x in long.asked if "history" in x[0]], [("/history", 15)])
        self.assertEqual(res["history"][0]["release"], "Long.Show.2499")
        self.assertEqual(len(res["history"]), 15)

    def test_the_reads_run_together(self):
        # 0.2 s of files in each of 4 parts, 0.2 s for the profiles and the history: one after another it is over 1.2 s
        long = F.LongShow(800, 2500, per_file=0.001, per_row=0.2 / 15)
        arr = F.FakeArr("sonarr", long)
        self.addCleanup(arr.stop)
        at, most, lock = [0], [0], threading.Lock()
        real = T.Client.get

        class Cli(T.Client):
            def get(self, p):
                with lock:
                    at[0] += 1
                    most[0] = max(most[0], at[0])
                try:
                    return real(self, p)
                finally:
                    with lock:
                        at[0] -= 1
        T.title_info(Model(), "sonarr", Cli(arr.url + "/api/v3", F.KEY, "sonarr", "sonarr", True, retry_waits=[]),
                     "sonarr", 9)
        self.assertGreaterEqual(most[0], 3)

    def test_an_older_sonarr_answers_the_same(self):
        """one that ignores seriesIds and episodeFileIds: the whole reads, never another series' history"""
        new, _ = self.info(F.LongShow(400, 60))
        long = F.LongShow(400, 60, old=True)
        old, _ = self.info(long)
        self.assertIn(("/history/series", 60), long.asked)
        for d in (new, old):
            d.pop("reads")
        self.assertEqual(new, old)

    def test_a_short_series_is_one_file_read(self):
        long = F.LongShow(40, 10)
        self.info(long)
        self.assertEqual([x for x in long.asked if x[0] == "/episodefile"], [("/episodefile", 40)])

    def test_it_says_how_long_each_read_took(self):
        res, _ = self.info(F.LongShow(40, 10, per_file=0.01))
        self.assertEqual(set(res["reads"]), {"title", "profiles", "files", "episodes", "history", "why"})
        self.assertGreaterEqual(res["reads"]["files"], 0.4)

    def test_why_not_does_not_read_the_files_again(self):
        got = []
        cli = T._ReadOnce(types.SimpleNamespace(get=lambda p: got.append(p) or [p], write_block="only reads"))
        self.assertEqual((cli.get("/a"), cli.get("/a"), cli.write_block), (["/a"], ["/a"], "only reads"))
        cli.keep("/episodefile?seriesId=9", [1])
        self.assertEqual(cli.get("/episodefile?seriesId=9"), [1])
        self.assertEqual(got, ["/a"])

    def test_past_the_limit_the_newest_files_are_kept(self):
        old = T.TITLE_FILES_MAX
        T.TITLE_FILES_MAX = 60
        self.addCleanup(setattr, T, "TITLE_FILES_MAX", old)
        res, _ = self.info(F.LongShow(100, 5))
        self.assertEqual({f["season"] for f in res["files"]}, {3, 4, 5})
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", {}, (), 1)
        self.assertEqual(h.count("file details not read"), 20)          # never an empty cell that reads as no file
        self.assertIn("File details for the newest 60 of 100 files.", h)
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", {}, (), 5)
        self.assertNotIn("not read", h.split("id='season-5'")[1].split("</details>")[0])


class Page(unittest.TestCase):
    def test_the_newest_season_shows_every_file(self):
        res = dict(TP.SERIES, **Reads.info(self, F.LongShow(800, 5))[0])
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", {})
        s40 = h.split("id='season-40'")[1].split("id='season-39'")[0]
        self.assertEqual(s40.count("<div class=fp>"), 20)
        self.assertIn("20 files", s40)
        self.assertIn("Replace file…", s40)

    def test_a_file_named_without_its_episode_is_matched_by_sonarrs_link(self):
        res = Reads.info(self, F.LongShow(20, 5))[0]
        for f in res["files"]:
            f["name"] = f"Long.Show.2015.01.{f['id'] % 28 + 1:02d}.1080p.WEB-GRP.mkv"
        self.assertEqual(S.render_seasons(res, "/t", {}).count("<div class=fp>"), 20)


class LastRead(TB.Base):
    """a slow title's last read at once, one background read behind it"""

    def slow(self, secs=4.0):
        self.n = 0
        self.gate = threading.Event()
        self.gate.set()

        def run(args):
            self.n += 1
            self.gate.wait(10)
            if self.fail:
                return subprocess.CompletedProcess(args, 2, "", "STOP: sonarr: not reachable\n")
            return subprocess.CompletedProcess(args, 0, json.dumps(dict(TP.SERIES, year=2000 + self.n,
                                                                        reads={"files": secs})) + "\n", "")
        self.fail = False
        self.svc.explain_runner = run

    def age(self, secs):
        c = self.svc._lookup_cache
        for k in list(c):
            c[k] = (c[k][0] - secs, c[k][1])

    def settle(self):
        for t in threading.enumerate():
            if t.name == "title-refresh":
                t.join(10)

    def test_an_old_slow_read_is_shown_at_once_and_read_again_behind_it(self):
        self.slow()
        self.svc.title_lookup("sonarr", "42")
        self.age(600)
        self.gate.clear()
        for _ in range(2):                                    # two views, one background read
            t = time.monotonic()
            res, age = self.svc.title_lookup("sonarr", "42")
            self.assertLess(time.monotonic() - t, 2)
            self.assertEqual((res["year"], res["reading"]), (2001, True))
            self.assertGreaterEqual(age, 600)
            for _i in range(100):
                if self.n == 2:
                    break
                time.sleep(0.02)
        self.assertEqual(self.n, 2)
        h = S.render_title(res, {}, read_age=age)
        self.assertIn("read from Sonarr 10 min ago, reading it again now", h)
        self.gate.set()
        self.settle()
        res, age = self.svc.title_lookup("sonarr", "42")
        self.assertEqual((res["year"], res.get("reading")), (2002, None))

    def test_a_quick_title_is_read_first_as_before(self):
        self.slow(0.2)
        self.svc.title_lookup("sonarr", "42")
        self.age(600)
        self.assertEqual(self.svc.title_lookup("sonarr", "42"), (dict(TP.SERIES, year=2002, reads={"files": 0.2, "wait": 0.0}), 0.0))

    def test_a_failed_background_read_is_said_and_not_tried_at_once(self):
        self.slow()
        self.svc.title_lookup("sonarr", "42")
        self.age(600)
        self.fail = True
        self.svc.title_lookup("sonarr", "42")
        self.settle()
        res, age = self.svc.title_lookup("sonarr", "42")
        self.assertIn("not reachable", res["failed"])
        self.assertIn("not read again: ", S.render_title(res, {}, read_age=age))
        self.assertEqual(self.n, 2)

    def test_a_button_drops_a_background_read_begun_before_it(self):
        self.slow()
        self.svc.title_lookup("sonarr", "42")
        self.age(600)
        self.gate.clear()
        self.svc.title_lookup("sonarr", "42")
        for _i in range(100):
            if self.n == 2:
                break
            time.sleep(0.02)
        self.svc.lookup_forget("sonarr", 42)
        self.gate.set()
        self.settle()
        self.assertNotIn(("title", "sonarr", 42, False), self.svc._lookup_cache)
        self.assertEqual(self.svc.title_lookup("sonarr", "42")[0]["year"], 2003)


class SlowLog(TB.Base):
    def test_the_line_names_the_slow_read_and_nothing_else(self):
        h = types.SimpleNamespace(path="/title?lib=sonarr&id=9", command="GET", service=self.svc,
                                  _app_reads={"files": 8.12, "history": 2.0, "title": 0.02, "Secret Show": 9, "why": "x"})
        S.Handler._log_slow(h, 9.7)
        with open(os.path.join(self.svc.state_dir, "logs", "service.log")) as fh:
            line = [x for x in fh if "slow page" in x][-1]
        self.assertTrue(line.endswith("while: nothing else running; app reads: files 8.1 s, history 2.0 s\n"), line)
        self.assertNotRegex(line, re.compile("secret|sonarr", re.I))

    def test_a_page_with_no_read_says_nothing_of_it(self):
        self.assertEqual((S.app_reads_words(None), S.app_reads_words({"files": 0.01})), ("", ""))


if __name__ == "__main__":
    unittest.main()
