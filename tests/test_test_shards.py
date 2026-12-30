"""tools/test_shards.py (1.1.3, CI only): the test suite split into shards. Every module discover runs is in exactly
one shard, a new module (not in the timing file) still runs, and the workflow's shard count, shard jobs and final
check agree."""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import run_tests as RT  # noqa: E402
import test_shards as TS  # noqa: E402


def _files(folder, names):
    for n in names:
        with open(os.path.join(folder, n), "w") as fh:
            fh.write("")


class TestModules(unittest.TestCase):
    def test_lists_every_test_file_at_the_top_of_tests(self):
        names = TS.modules()
        want = sorted(f[:-3] for f in os.listdir(HERE) if f.startswith("test") and f.endswith(".py"))
        self.assertEqual(names, want)
        self.assertIn("test_test_shards", names)
        self.assertNotIn("_testenv", names)
        self.assertNotIn("test_live_clients", names)          # tests/live is opt in, and discover never enters it

    def test_a_package_under_tests_stops_the_split(self):
        # discover would run a package's tests; the shards would not, so the split refuses instead of skipping them
        with tempfile.TemporaryDirectory() as d:
            _files(d, ["test_a.py"])
            os.mkdir(os.path.join(d, "pkg"))
            _files(os.path.join(d, "pkg"), ["__init__.py", "test_b.py"])
            with self.assertRaises(TS.ShardError):
                TS.modules(d)
            os.remove(os.path.join(d, "pkg", "__init__.py"))
            self.assertEqual(TS.modules(d), ["test_a"])        # a plain folder: discover skips it too

    def test_only_test_py_files_count(self):
        with tempfile.TemporaryDirectory() as d:
            _files(d, ["test_a.py", "_helper.py", "test_b.json", "testc.py", "notes_test.py", "test-d.py"])
            self.assertEqual(TS.modules(d), ["test_a", "testc"])     # discover's pattern: test*.py, importable


class TestAssign(unittest.TestCase):
    def test_every_real_module_is_in_exactly_one_shard(self):
        names = TS.modules()
        times = TS.load_times()
        for count in (*range(1, 9), 12):
            shards, totals = TS.assign(names, times, count)
            self.assertEqual(TS.check(names, shards), [], count)
            self.assertEqual(sorted(n for s in shards for n in s), sorted(names))
            self.assertEqual(len(totals), count)

    def test_a_module_missing_from_the_timing_file_still_runs_at_the_median(self):
        names = ["test_a", "test_b", "test_c", "test_new"]
        times = {"test_a": 10.0, "test_b": 2.0, "test_c": 4.0, "test_gone": 500.0}
        w = TS.weights(names, times)
        self.assertEqual(w["test_new"], 4.0)                 # the median of the modules that still exist
        shards, _totals = TS.assign(names, times, 2)
        self.assertEqual(TS.check(names, shards), [])
        self.assertNotIn("test_gone", [n for s in shards for n in s])   # a gone module is ignored, never run

    def test_balanced_and_the_same_every_time(self):
        names = ["test_%02d" % i for i in range(40)]
        times = {n: float(i % 7 + 1) for i, n in enumerate(names)}
        a = TS.assign(names, times, 4)
        b = TS.assign(list(reversed(names)), dict(reversed(list(times.items()))), 4)
        self.assertEqual(a, b)                               # every shard job and the check compute one split
        self.assertLessEqual(max(a[1]) - min(a[1]), max(times.values()))

    def test_check_names_every_problem(self):
        names = ["test_a", "test_b", "test_c"]
        problems = TS.check(names, [["test_a", "test_b"], ["test_b", "test_x"], []])
        self.assertTrue(any("test_b is in shard 1 and shard 2" in p for p in problems), problems)
        self.assertTrue(any("test_c is in no shard" in p for p in problems), problems)
        self.assertTrue(any("test_x is in a shard but has no file" in p for p in problems), problems)
        self.assertTrue(any("shard 3 has no modules" in p for p in problems), problems)

    def test_the_timing_file_is_module_to_seconds(self):
        with open(TS.TIMES, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertTrue(data)
        for name, secs in data.items():
            self.assertRegex(name, r"\Atest\w*\Z")
            self.assertIsInstance(secs, (int, float))
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "t.json")
            with open(bad, "w") as fh:
                json.dump({"test_a": "slow"}, fh)
            with self.assertRaises(TS.ShardError):
                TS.load_times(bad)
            self.assertEqual(TS.load_times(os.path.join(d, "none.json")), {})

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(TS.main(["--of", "4", "--check"]), 0)
        self.assertIn("in exactly one of 4 shards", out.getvalue())
        seen = []
        for i in range(1, 5):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(TS.main(["--of", "4", "--shard", str(i)]), 0)
            seen += out.getvalue().split()
        self.assertEqual(sorted(seen), TS.modules())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(TS.main(["--of", "4", "--shard", "5"]), 2)
            self.assertEqual(TS.main(["--of", "4", "--shard", "0"]), 2)


class TestTimes(unittest.TestCase):
    """1.3.0 (P8-5): the timings come from a GitHub run's log, where a shard builds the demo once"""
    LINE = "test (3.14, 1, 2)\tRun\t2026-01-04T03:26:01.35Z " + TS.TIMES_LINE

    def test_the_longest_time_of_a_module_that_is_still_there(self):
        log = "x\n" + self.LINE + '{"test_a": 3.0, "test_gone": 9}\n' + self.LINE + '{"test_a": 2.0, "test_b": 1.5}\n'
        self.assertEqual(TS.times_from(log, ["test_a", "test_b", "test_new"]), {"test_a": 3.0, "test_b": 1.5})
        for bad in ("", self.LINE + "{", self.LINE + '{"test_gone": 9}'):
            with self.assertRaises(TS.ShardError):
                TS.times_from(bad, ["test_a"])

    def test_it_writes_the_file_and_keeps_what_the_run_did_not_have(self):
        with tempfile.TemporaryDirectory() as d:
            times, log = os.path.join(d, "t.json"), os.path.join(d, "run.log")
            with open(times, "w") as fh:
                json.dump({"test_test_shards": 1.0, "test_sweep": 7.0, "test_gone": 5}, fh)
            with open(log, "w") as fh:
                fh.write(self.LINE + '{"test_test_shards": 2.5}\n')
            with mock.patch.object(TS, "TIMES", times), mock.patch.object(TS.load_times, "__defaults__", (times,)), \
                    mock.patch.object(TS, "modules", return_value=["test_test_shards", "test_sweep"]), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(TS.main(["--times-from", log]), 0)
                self.assertEqual(TS.load_times(times), {"test_test_shards": 2.5, "test_sweep": 7.0})
                self.assertEqual(TS.main(["--times-from", times]), 2)            # no run's log: the file stays
                self.assertEqual(TS.load_times(times), {"test_test_shards": 2.5, "test_sweep": 7.0})


class TestRunTests(unittest.TestCase):
    """tools/run_tests.py (1.3.0, P8-1): lanes side by side, and one that failed or ran nothing never passes"""

    def test_side_by_side_only_when_asked(self):
        # a shared machine counts the whole command as one test run
        with mock.patch.object(RT, "run", return_value=True) as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual([RT.main([]), RT.main(["--jobs", "3"])], [0, 0])
        self.assertEqual([len(c.args[0]) for c in run.call_args_list], [1, 3])

    def test_the_jobs_together_run_every_module_once(self):
        for jobs, of in ((3, 4), (3, 1), (1, 4), (2, 3)):
            got = [RT.lanes(jobs, job, of) for job in range(1, of + 1)]
            self.assertEqual([len(x) for x in got], [jobs] * of)
            self.assertEqual(sorted(n for x in got for n, _ in x), list(range(1, jobs * of + 1)))
            self.assertEqual(sorted(m for x in got for _, mods in x for m in mods), TS.modules())
        for bad in ((0, 1, 1), (3, 0, 4), (3, 5, 4), (10 ** 4, 1, 1)):       # the last: more lanes than modules, so empty ones
            with self.assertRaises(TS.ShardError):
                RT.lanes(*bad)

    def go(self, files, todo, show_all=False):
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "tests"))
            for name, text in files.items():
                with open(os.path.join(d, "tests", name + ".py"), "w") as fh:
                    fh.write(text)
            out = io.StringIO()
            with mock.patch.object(RT, "ROOT", d), contextlib.redirect_stdout(out):
                return RT.run(todo, d, show_all), out.getvalue()

    def test_one_bad_lane_fails_the_run_and_its_log_is_shown(self):
        good = "import unittest\n\n\nclass A(unittest.TestCase):\n    def test_a(self):\n        pass\n"
        files = {"test_good": good, "test_bad": good.replace("pass", "self.fail('made up')"), "test_none": "",
                 "test_exit": good + "\n\nimport os\nos._exit(0)\n"}
        ok, said = self.go(files, [(1, ["test_good"]), (2, ["test_good"])])
        self.assertTrue(ok, said)
        self.assertNotIn("----", said)
        ok, said = self.go(files, [(1, ["test_good"])], True)
        self.assertIn("---- lane 1, passed", said)
        self.assertRegex(said, r'(?m)^seconds per module: \{"test_good": \d+\.\d+\}$')
        self.assertNotRegex(said, r"(?m)^\d+\.\d+s ")                 # the list of each test's seconds isn't repeated
        ok, said = self.go(files, [(1, ["test_good"]), (2, ["test_bad"])])
        self.assertFalse(ok)
        self.assertIn("made up", said)
        self.assertIn("lane 2 failed: test_a", said)
        self.assertNotIn("---- lane 1", said)
        for name in ("test_none", "test_exit", "test_gone"):          # no test ran, it left without a word, no such module
            self.assertFalse(self.go(files, [(1, ["test_good"]), (2, [name])])[0], name)


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.wf = _testenv.read(os.path.join(ROOT, ".github", "workflows", "image.yml"))
        self.test_job = self.wf.split("\n  test:\n")[1].split("\n  test-all:\n")[0]
        self.all_job = self.wf.split("\n  test-all:\n")[1].split("\n  js:\n")[0]

    def test_shard_count_is_the_same_everywhere(self):
        shards = re.search(r"(?m)^        shard: \[([0-9, ]+)\]$", self.test_job).group(1)
        nums = [int(x) for x in shards.split(",")]
        counts = set(re.findall(r"test_shards\.py --of (\d+)", self.wf))
        self.assertEqual(len(counts), 1, counts)
        lanes = int(counts.pop())
        # 1.3.0 (P8-1): each job runs 3 of the 12 lanes side by side
        jobs, n = map(int, re.search(r'exec python3 tools/run_tests\.py --jobs (\d+) --job "\$\{SHARD\}" --of (\d+)\n',
                                     self.test_job).groups())
        self.assertEqual((nums, jobs * n), (list(range(1, n + 1)), lanes))
        self.assertIn("shard ${SHARD} of %d" % n, self.test_job)
        self.assertIn("SHARD: ${{ matrix.shard }}", self.test_job)
        self.assertIn("set -eu", self.test_job)
        self.assertIn("fail-fast: false", self.test_job)

    def test_the_final_check_needs_every_shard_and_runs_even_when_one_fails(self):
        self.assertIn("    needs: [plan, test]\n", self.all_job)
        self.assertIn("    if: always()\n", self.all_job)
        self.assertIn("python3 tools/test_shards.py --of 12 --check", self.all_job)
        self.assertIn("RESULT: ${{ needs.test.result }}", self.all_job)
        self.assertIn('test "${RESULT}" = "success" || ', self.all_job)    # or the proof: tests/test_ci_tree_proof.py
        self.assertIn("timeout-minutes:", self.all_job)
        image = self.wf.split("\n  image:\n")[1]
        needs = re.search(r"(?m)^    needs: \[([^\]]*)\]", image).group(1).replace(" ", "").split(",")
        self.assertIn("test", needs)
        self.assertIn("test-all", needs)
        # main only, never a pull request (tests/test_ci_tree_proof.py works the whole condition out)
        self.assertIn("github.event_name != 'pull_request' && github.ref == 'refs/heads/main'\n", image)

    def test_stale_runs_are_cancelled_but_never_on_main(self):
        top = self.wf.split("\njobs:\n")[0]
        self.assertIn("\nconcurrency:\n", top)
        self.assertIn("cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}", top)
        # each run on main is its own group: never cancelled, never replaced while pending
        group = re.search(r"(?m)^  group: (.*)$", top).group(1)
        self.assertIn("github.ref == 'refs/heads/main' && format('main-{0}', github.run_id)", group)
        self.assertIn("|| github.ref", group)


if __name__ == "__main__":
    unittest.main()
