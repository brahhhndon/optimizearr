"""tools/release.py: the steps a release needs done to its files, and the checks in CI that stop a release without
them (.github/workflows/image.yml: release-check, and the image job before it publishes a new version).
Offline. Run: python3 -m unittest tests.test_release -v"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import release as R  # noqa: E402

TOOL = 'import os\nVERSION = "1.2.0"\nPARTS = ("one",\n         "two")\nPARTS_SHA256 = "%s"\nprint(1)\n'


class Tree(unittest.TestCase):
    """a small made-up tree with arrtool.py's three lines"""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.put("arrtool.py", TOOL % ("0" * 64))
        self.put("arrtool_parts/one.py", "A = 1\n")
        self.put("arrtool_parts/two.py", "B = 2\n")

    def put(self, name, text):
        path = os.path.join(self.root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def get(self, name):
        return _testenv.read(os.path.join(self.root, *name.split("/")))

    def files(self):
        return {os.path.relpath(os.path.join(d, f), self.root): self.get(os.path.relpath(os.path.join(d, f), self.root))
                for d, dirs, fs in os.walk(self.root) for f in fs if ".git" not in d.split(os.sep)}

    def run_it(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = R.main(list(argv), root=self.root)
        return rc, out.getvalue()

    def git(self, *argv):
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.test",
                        "-c", "commit.gpgsign=false"] + list(argv), check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)


class Parts(Tree):
    def test_it_is_the_number_arrtool_works_out(self):
        self.assertEqual(R.parts_sha(ROOT), T.parts_sha256())

    def test_parts_sets_that_one_line(self):
        rc, out = self.run_it("--parts")
        self.assertEqual((rc, out.strip()), (0, "PARTS_SHA256 set"))
        self.assertEqual(self.get("arrtool.py"), TOOL % R.parts_sha(self.root))
        self.assertEqual(self.run_it("--parts")[1].strip(), "PARTS_SHA256 was right already")
        self.put("arrtool_parts/two.py", "B = 3\n")
        self.assertEqual(self.run_it("--check")[0], 1)
        self.run_it("--parts")
        self.assertEqual(self.run_it("--check")[0], 0)

    def test_line_ends_dont_change_it(self):
        sha = R.parts_sha(self.root)
        self.put("arrtool_parts/two.py", "B = 2\r\n")
        self.assertEqual(R.parts_sha(self.root), sha)

    def test_check_changes_nothing_and_says_what_is_missing(self):
        before = self.files()
        rc, out = self.run_it("--check")
        self.assertEqual(rc, 1)
        self.assertIn("PARTS_SHA256", out)
        self.assertEqual(self.files(), before)

    def test_a_file_it_cant_read_right_stops_it(self):
        for text in (TOOL.replace("PARTS_SHA256", "OTHER") % "", (TOOL + 'PARTS_SHA256 = "x"\n') % "",
                     TOOL.replace("VERSION", "V") % "", TOOL.replace('"two"', '"gone"') % ""):
            self.put("arrtool.py", text)
            for argv in (["--check"], ["--check", "--if-new-since", "HEAD"]):
                self.assertEqual(self.run_it(*argv)[0], 1, text)
            self.assertEqual(self.get("arrtool.py"), text)


class OnlyForANewVersion(Tree):
    """--check --if-new-since REV: skipped only when git says VERSION at REV is the same"""

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")

    def check(self, rev="HEAD"):
        return self.run_it("--check", "--if-new-since", rev)[0]

    def test_the_same_version_is_not_checked(self):
        self.assertEqual(self.check(), 0)

    def test_a_new_version_without_the_steps_fails_and_with_them_passes(self):
        self.put("arrtool.py", self.get("arrtool.py").replace("1.2.0", "1.2.1"))
        self.assertEqual(self.check(), 1)
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.check(), 0)

    def test_a_commit_git_cant_read_is_checked(self):
        self.assertEqual(self.check("HEAD^1"), 1)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.wf = _testenv.read(os.path.join(ROOT, ".github", "workflows", "image.yml"))
        self.jobs = dict(re.findall(r"(?m)^  ([a-z-]+):\n((?:(?:    .*| *#.*)\n|\n)+)", self.wf.split("\njobs:\n", 1)[1]))

    def test_every_run_checks_a_new_version_against_the_commit_before(self):
        job = self.jobs["release-check"]
        self.assertIn("run: python3 tools/release.py --check --if-new-since HEAD^1\n", job)
        self.assertIn("fetch-depth: 2 ", job)
        self.assertNotRegex(job, r"(?m)^    if:")
        self.assertIn("needs.release-check.result == 'success'", self.jobs["image"])

    def test_nothing_new_is_pushed_before_the_check(self):
        job = self.jobs["image"]
        check = "if: steps.meta.outputs.release == 'true'\n        run: python3 tools/release.py --check\n"
        self.assertEqual(job.count(check), 1)
        self.assertLess(job.index(check), job.index("tools/release.py --parts"))     # the committed number is judged
        self.assertLess(job.index("tools/release.py --parts"), job.index("docker/build-push-action"))

    def test_the_checked_image_gets_the_number_the_same_way(self):
        job = self.jobs["image-check"]
        self.assertLess(job.index("run: python3 tools/release.py --parts\n"), job.index("docker/build-push-action"))


if __name__ == "__main__":
    unittest.main()
