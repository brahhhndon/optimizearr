"""tools/test_shards.py (1.1.3, CI only): the test suite split into shards. Every module discover runs is in exactly
one shard, a new module (not in the timing file) still runs, and the workflow's shard count, shard jobs and final
check agree."""
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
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
        for count in range(1, 9):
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
        import contextlib
        import io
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
        n = int(counts.pop())
        self.assertEqual(nums, list(range(1, n + 1)))
        self.assertIn("shard ${SHARD} of %d" % n, self.test_job)
        self.assertIn("SHARD: ${{ matrix.shard }}", self.test_job)
        self.assertIn('--shard "${SHARD}"', self.test_job)
        self.assertIn('test -n "${mods}"', self.test_job)           # an empty shard never passes by running nothing
        self.assertIn("set -eu", self.test_job)
        self.assertIn("fail-fast: false", self.test_job)

    def test_the_final_check_needs_every_shard_and_runs_even_when_one_fails(self):
        self.assertIn("    needs: [plan, test]\n", self.all_job)
        self.assertIn("    if: always()\n", self.all_job)
        self.assertIn("python3 tools/test_shards.py --of 4 --check", self.all_job)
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
