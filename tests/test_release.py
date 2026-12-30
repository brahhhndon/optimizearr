"""tools/release.py: the steps a release needs done to its files, and the checks in CI that stop a release without
them (.github/workflows/image.yml: release-check, and the image job before it publishes a new version).
Offline. Run: python3 -m unittest tests.test_release -v"""
import contextlib
import datetime
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import release as R  # noqa: E402

TOOL = 'import os\nVERSION = "1.2.0"\nPARTS = ("one",\n         "two")\nPARTS_SHA256 = "%s"\nprint(1)\n'
RULES = 'X = 1\nRESULTS_CHANGED_IN = "1.1.0"\nRESULTS_ASKED_IN = "%s"\n'
LOG = "# Changelog\n\nHow versions work.\n\n## Version 1.1.0 (2026-01-02)\n\n- Old.\n"
LINE = R.APPLY_LINES["needed"]
TODAY = "2026-03-04"            # the day the tool is given: a suite that runs past midnight has two
DONE = "".join(f"{v} | {name} | 2026-01-02 | fine\n" for v in ("1.2.0", "1.2.1") for name in R.CHECKS)


class Day(datetime.date):
    @classmethod
    def today(cls):
        return cls.fromisoformat(TODAY)


class Tree(unittest.TestCase):
    """a small made-up tree with arrtool.py's three lines"""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        p = mock.patch.object(R, "datetime", types.SimpleNamespace(date=Day))
        p.start()
        self.addCleanup(p.stop)
        self.put("arrtool.py", TOOL % ("0" * 64))
        self.put("arrtool_parts/one.py", "A = 1\n")
        self.put("arrtool_parts/two.py", "B = 2\n")
        self.put("CHANGELOG.md", LOG)
        self.put("service_parts/07_help_tasks.py", RULES % "1.2.0")       # answered for this version
        self.put("tools/release_checks.txt", DONE)                        # and written down (test class ByHand)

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

    def steps(self, *argv):
        """the release's steps, with the --apply answer (test class Apply is about that one)"""
        return self.run_it("--apply", "needed", *argv)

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
        self.put("CHANGELOG.md", LOG.replace("1.1.0", "1.2.0"))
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


class Rules(Tree):
    """1.1.6 (C8-1): a release says whether a check's rules changed, so an old result never counts as current"""
    PART = "service_parts/07_help_tasks.py"

    def setUp(self):
        super().setUp()
        self.put(self.PART, RULES % "1.1.0")
        self.put("changes/a.md", "- One.\n")

    def test_no_answer_stops_the_release(self):
        before = self.files()
        rc, out = self.steps()
        self.assertEqual(rc, 1)
        self.assertIn("--rules changed or --rules same", out)
        self.assertEqual(self.files(), before)
        self.run_it("--parts")
        self.assertIn("--rules changed", self.run_it("--check")[1])

    def test_each_answer_is_kept(self):
        self.assertEqual(self.steps("--rules", "same")[0], 0)
        self.assertEqual(self.get(self.PART), RULES % "1.2.0")
        self.assertEqual(self.run_it("--check")[0], 0)
        self.assertEqual(self.run_it("--rules", "changed")[0], 0)
        self.assertEqual(self.get(self.PART), (RULES % "1.2.0").replace('CHANGED_IN = "1.1.0"', 'CHANGED_IN = "1.2.0"'))

    def test_the_real_file_has_both_lines(self):
        with open(os.path.join(ROOT, R.RULES_FILE), encoding="utf-8") as fh:
            src = fh.read()
        self.assertEqual((len(R.CHANGED_RX.findall(src)), len(R.ASKED_RX.findall(src))), (1, 1))


class Notes(Tree):
    def test_the_notes_become_the_versions_section(self):
        self.put("changes/README.md", "the format\n")
        self.put("changes/_intro.md", "What this release\nis about.\n")
        self.put("changes/b.md", "**For contributors**\n\n- Dev.\n\n**Speed**\n\n- Fast.\n")
        self.put("changes/a.md", "- **No group.** Two\n  lines.\n")
        self.put("changes/c.md", "**Pages**\n- Clear.\n\n**Speed**\n- Faster.\n- Fastest.\n")
        rc, out = self.steps()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.get("CHANGELOG.md"), LOG.replace("## Version 1.1.0", f"""## Version 1.2.0 ({TODAY})

What this release
is about.

{LINE}

- **No group.** Two
  lines.

**Speed**

- Fast.
- Faster.
- Fastest.

**Pages**

- Clear.

**For contributors**

- Dev.

## Version 1.1.0"""))
        self.assertEqual(os.listdir(os.path.join(self.root, "changes")), ["README.md"])
        self.assertEqual(self.run_it("--check"), (0, "ready to release\n"))
        self.assertEqual(self.steps()[0], 0)                       # again, with nothing left: nothing changes
        self.assertEqual(self.run_it("--check")[0], 0)

    def test_a_late_fix_joins_the_same_section_only_when_asked(self):
        self.put("changes/_intro.md", "About.\n")
        self.put("changes/a.md", "- One.\n\n**Speed**\n\n- Fast.\n\n**For contributors**\n\n- Dev.\n")
        self.steps()
        self.put("changes/late.md", "**Speed**\n\n- Late.\n\n**New**\n\n- N.\n")
        before = self.files()
        self.assertEqual(self.run_it("--check")[0], 1)
        rc, out = self.steps()
        self.assertEqual(rc, 1)
        self.assertIn("--again", out)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.run_it("--again")[0], 0)
        self.assertIn(f"## Version 1.2.0 ({TODAY})\n\nAbout.\n\n{LINE}\n\n- One.\n\n**Speed**\n\n- Fast.\n- Late.\n\n**New**\n\n- N.\n\n"
                      "**For contributors**\n\n- Dev.\n\n## Version 1.1.0", self.get("CHANGELOG.md"))
        self.assertEqual(self.run_it("--check")[0], 0)
        # a section someone changed into another shape is left alone, and so is the note
        self.put("CHANGELOG.md", self.get("CHANGELOG.md").replace("- One.", "- One.\n<details>"))
        self.put("changes/late.md", "- L.\n")
        before = self.files()
        self.assertEqual(self.run_it("--again")[0], 1)
        self.assertEqual(self.files(), before)

    def test_a_bad_note_stops_it_before_anything_changes(self):
        for name, text in (("a.md", "Just words.\n"), ("a.md", "- " + "x" * (R.MAX_NOTE + 1) + "\n"), ("a.md", ""),
                           ("a.md", "**Speed**\n"), ("a.md", "## Version 9.9.9\n\n- X.\n"),
                           ("_intro.md", "- An entry.\n"), ("_intro.md", "y" * (R.MAX_INTRO + 1))):
            self.put("changes/" + name, text)
            before = self.files()
            self.assertEqual(self.steps()[0], 1, text)
            self.assertEqual(self.run_it("--check")[0], 1, text)
            self.assertEqual(self.files(), before)
            os.remove(os.path.join(self.root, "changes", name))

    def test_a_version_with_nothing_said_about_it_isnt_ready(self):
        self.assertEqual(self.steps()[0], 1)
        self.run_it("--parts")
        rc, out = self.run_it("--check")
        self.assertEqual(rc, 1)
        self.assertIn("CHANGELOG.md has no section for 1.2.0", out)

    def test_a_longer_version_number_isnt_this_one(self):
        self.put("CHANGELOG.md", LOG.replace("1.1.0", "1.2.01").replace("Old", "Other"))
        self.put("changes/a.md", "- One.\n")
        self.assertEqual(self.steps()[0], 0)
        self.assertIn("## Version 1.2.01 (2026-01-02)\n\n- Other.", self.get("CHANGELOG.md"))

    def test_the_notes_in_this_repository_can_be_joined(self):
        intro, groups, paths = R.notes(ROOT)
        self.assertEqual(bool(groups or intro), bool(paths))


class Apply(Tree):
    """1.2.10 (I10-2): a release says whether the owner must press Apply, in one fixed line"""
    def setUp(self):
        super().setUp()
        self.put("data/tiers.json", "{}\n")
        self.put("changes/a.md", "- One.\n")

    def tagged(self):
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "one")
        self.git("tag", "v1.1.0")

    def test_no_answer_stops_it(self):
        before = self.files()
        rc, out = self.run_it()
        self.assertEqual((rc, self.files()), (1, before))
        self.assertIn("--apply needed or --apply none", out)

    def test_none_is_checked_against_the_last_version(self):
        self.assertIn("git fetch --tags", self.run_it("--apply", "none")[1])           # git can't say: not a yes
        self.tagged()
        self.put("data/tiers.json", '{"x": 1}\n')
        rc, out = self.run_it("--apply", "none")
        self.assertEqual(rc, 1)
        self.assertIn("data/tiers.json changed", out)
        self.put("data/tiers.json", "{}\n")
        self.assertEqual(self.run_it("--apply", "none")[0], 0)
        self.assertIn(f"({TODAY})\n\n{R.APPLY_LINES['none']}\n\n- One.\n", self.get("CHANGELOG.md"))

    def test_the_line_is_there_once_after_a_late_fix(self):
        for intro in ("", "About.\n"):
            self.put("CHANGELOG.md", LOG)
            self.put("changes/a.md", "- One.\n")
            if intro:
                self.put("changes/_intro.md", intro)
            self.assertEqual(self.run_it("--apply", "needed")[0], 0)
            self.put("changes/late.md", "- Late.\n")
            self.assertEqual(self.run_it("--again", "--apply", "none")[0], 1)           # another answer: by hand
            self.assertEqual(self.run_it("--again")[0], 0)
            self.assertEqual(self.get("CHANGELOG.md").count(LINE), 1)
            self.assertIn(f"{LINE}\n\n- One.\n- Late.\n", self.get("CHANGELOG.md"))


class ByHand(Tree):
    """1.3.0 (I8-4): a version needs a dated line for each check that nobody runs by itself"""

    def setUp(self):
        super().setUp()
        self.put("changes/a.md", "- One.\n")
        self.steps()

    def test_each_missing_line_is_named_and_an_older_versions_doesnt_count(self):
        self.assertEqual(self.run_it("--check")[0], 0)
        for name, (what, command) in R.CHECKS.items():
            self.put("tools/release_checks.txt", "# About\n\n" + DONE.replace(f"1.2.0 | {name} |", f"1.1.9 | {name} |"))
            rc, out = self.run_it("--check")
            self.assertEqual(rc, 1, name)
            self.assertIn(what, out)
            self.assertIn(command, out)
            self.assertEqual(out.count("no line that says"), 1)
        os.remove(os.path.join(self.root, "tools", "release_checks.txt"))
        self.assertEqual(self.run_it("--check")[1].count("no line that says"), 3)

    def test_checked_writes_the_line_once_with_the_day(self):
        self.put("tools/release_checks.txt", "# About\n1.1.0 | layout | 2026-01-01 | old\n")
        for name in R.CHECKS:
            self.assertEqual(self.run_it("--checked", name, "--said", "first")[0], 0)
        self.assertEqual(self.run_it("--checked", "layout", "--said", " 813 pages,\n 0 findings ")[0], 0)
        self.assertEqual(self.get("tools/release_checks.txt"), "# About\n1.1.0 | layout | 2026-01-01 | old\n"
                         f"1.2.0 | template | {TODAY} | first\n1.2.0 | clients | {TODAY} | first\n"
                         f"1.2.0 | layout | {TODAY} | 813 pages, 0 findings\n")
        self.assertEqual(self.run_it("--check")[0], 0)

    def test_an_empty_answer_or_a_line_it_cant_read_stops(self):
        before = self.files()
        for said in ("", "  ", "x" * (R.MAX_SAID + 1)):
            self.assertEqual(self.run_it("--checked", "layout", "--said", said)[0], 1)
        self.assertEqual(self.files(), before)
        for bad in ("1.2.0 | layout | 2026-01-02 |", "1.2.0 | layout | 2026-13-02 | x", "1.2.0 | other | 2026-01-02 | x", "yes"):
            self.put("tools/release_checks.txt", DONE + bad + "\n")
            before = self.files()
            self.assertEqual(self.run_it("--check")[0], 1, bad)
            self.assertEqual(self.run_it("--checked", "layout", "--said", "x")[0], 1, bad)
            self.assertEqual(self.files(), before)

    def test_the_file_in_this_repository_can_be_read(self):
        self.assertIsInstance(R.checks_done(ROOT), dict)


class GitHub(Tree):
    """what CI asks this script for when it makes the release"""

    def test_the_release_page_gets_the_versions_own_words(self):
        """1.3.0 (I9-3): it said "What changed: CHANGELOG.md." and nothing else"""
        self.put("CHANGELOG.md", LOG.replace("## Version 1.1.0", "## Version 1.2.0 (2026-02-03)\n\nAbout this\nversion.\n\n"
                                             f"{LINE}\n\n- One.\n\n**Speed**\n\n- Fast.\n  More.\n- Faster.\n\n## Version 1.1.0"))
        self.assertEqual(self.run_it("--github-notes", "Some-One/optimizearr"), (0, (
            f"About this\nversion.\n\n{LINE}\n\nWhat changed:\n\n- General: 1 entry\n- Speed: 2 entries\n\n"
            "[Everything in this version](https://github.com/Some-One/optimizearr/blob/v1.2.0/CHANGELOG.md"
            "#version-120-2026-02-03)\n\nImage: `ghcr.io/some-one/optimizearr:v1.2.0`\n")))

    def test_no_section_or_a_strange_repository_stops(self):
        self.assertEqual(self.run_it("--github-notes", "a/b")[0], 1)               # the log has 1.1.0 only
        self.put("CHANGELOG.md", LOG.replace("1.1.0", "1.2.0"))
        self.assertEqual(self.run_it("--github-notes", "a/b")[0], 0)
        for bad in ("a", "a/b/c", "a b/c", ""):
            self.assertEqual(self.run_it("--github-notes", bad)[0], 1, bad)

    def test_the_commit_of_an_image(self):
        """1.3.0 (I8-5): every platform must name the same one; anything else is "not known", never a guess"""
        one, two = "a" * 40, "b" * 40

        def img(sha):
            return {"config": {"Labels": {R.REVISION: sha, "other": "x"}}}
        for got, want in ((img(one), one), ({"linux/amd64": img(one), "linux/arm64": img(one)}, one),
                          ({"linux/amd64": img(one), "linux/arm64": img(two)}, ""), (img("main"), ""), (img(one + "\n"), ""),
                          ({"linux/amd64": img(one), "linux/arm64": {"config": {}}}, ""), ({"config": {"Labels": None}}, ""),
                          ({}, ""), ([], ""), ({"x": 1}, "")):
            self.put("image.json", R.json.dumps(got))
            self.assertEqual(self.run_it("--image-commit", os.path.join(self.root, "image.json")), (0, want + "\n"), got)
        self.put("image.json", "not json")
        self.assertEqual(self.run_it("--image-commit", os.path.join(self.root, "image.json")), (0, "\n"))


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
        self.put("changes/a.md", "- One.\n")
        self.assertEqual(self.check(), 1)
        self.assertEqual(self.steps("--rules", "same")[0], 0)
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

    def test_the_release_job_uses_the_scripts_own_words_and_commit(self):
        self.assertIn('python3 tools/release.py --image-commit /tmp/image.json)', self.jobs["image"])
        self.assertIn(R.REVISION + "=${{ github.sha }}", self.jobs["image"])          # the label it reads is the one it wrote
        self.assertIn('--github-notes "${GITHUB_REPOSITORY}" > /tmp/notes.md\n', self.jobs["release"])
        self.assertIn("--notes-file /tmp/notes.md", self.jobs["release"])

    def test_the_checked_image_gets_the_number_the_same_way(self):
        job = self.jobs["image-check"]
        self.assertLess(job.index("run: python3 tools/release.py --parts\n"), job.index("docker/build-push-action"))


if __name__ == "__main__":
    unittest.main()
