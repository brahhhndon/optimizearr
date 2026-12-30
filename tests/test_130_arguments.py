"""1.3.0 (U9-7): commas in --only and --exclude, a journal by its name alone, and where the plan file goes"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402


class Names(unittest.TestCase):
    def parsed(self, *argv):
        with mock.patch.object(T, "run_parsed", side_effect=lambda a: a):
            return T.main(list(argv))

    def refused(self, *argv):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as e:
            self.parsed(*argv)
        self.assertEqual(e.exception.code, 2)
        return err.getvalue()

    def test_commas_spaces_and_both(self):
        for argv in (["radarr,sonarr"], ["radarr", "sonarr"], ["radarr,", "sonarr"], ["radarr, sonarr"]):
            with self.subTest(argv):
                self.assertEqual(self.parsed("plan", "--only", *argv).only, ["radarr", "sonarr"])
                self.assertEqual(self.parsed("plan", "--exclude", *argv).exclude, ["radarr", "sonarr"])
        self.assertIsNone(self.parsed("plan").only)

    def test_a_list_with_no_name_is_refused_and_never_means_every_library(self):
        for v in (",", "", " , "):
            self.assertIn("--only names no library", self.refused("plan", "--only", v))
            self.assertIn("--exclude names no library", self.refused("plan", "--exclude", v))

    def test_a_pilot_by_id_still_wants_one_library(self):
        self.assertIn("--only with one library",
                      self.refused("rename-apply", "--pilot", "X", "--pilot-id", "3", "--only", "radarr,sonarr"))

    def test_the_plan_file_goes_first(self):
        self.assertIn("required: planfile. Put the plan file first, before --only",
                      self.refused("apply", "--only", "radarr", "plan.json"))
        self.assertIn("Put the journal first", self.refused("undo-labels", "--only", "radarr", "x.jsonl"))
        self.assertNotIn("first", self.refused("relabel-files"))
        self.assertEqual(self.parsed("apply", "plan.json", "--only", "radarr").planfile, "plan.json")


class JournalByName(unittest.TestCase):
    def setUp(self):
        self.state, self.cwd = tempfile.mkdtemp(), tempfile.mkdtemp()
        for d in (self.state, self.cwd):
            self.addCleanup(shutil.rmtree, d, True)
        os.makedirs(os.path.join(self.state, "journals"))
        self.path = os.path.join(self.state, "journals", "labels-20260101-000000.jsonl")
        for p in (self.path, os.path.join(self.state, "secret.jsonl")):
            open(p, "w").close()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.cwd)

    def seen(self, *argv, key="journal", fn="cmd_undo_labels"):
        got = []
        model = types.SimpleNamespace(c={}, config_path=None, state_dir=self.state)
        with mock.patch.object(T, "Model", return_value=model), mock.patch.object(T, "apply_saved_keys"), \
                mock.patch.object(T, fn, side_effect=lambda m, a: got.append(getattr(a, key))):
            self.assertEqual(T.main(list(argv)), 0)
        return got[0]

    def test_a_name_alone_is_found_in_the_journals_folder(self):
        n = os.path.basename(self.path)
        self.assertEqual(self.seen("undo-labels", n), self.path)
        self.assertEqual(self.seen("undo-labels", "journals/" + n), self.path)
        self.assertEqual(self.seen("undo-labels", self.path), self.path)
        self.assertEqual(self.seen("repair-quality", "--undo", n, key="undo", fn="cmd_repair_quality"), self.path)
        # the upgrade search's undo takes the name itself, and refuses a path
        self.assertEqual(self.seen("undo-search-run", "--journal", n, fn="cmd_undo_search_run"), n)

    def test_a_file_here_comes_first_and_nothing_else_is_guessed(self):
        n = os.path.basename(self.path)
        for v in ("other.jsonl", "../secret.jsonl", "journals/../../secret.jsonl", ""):
            self.assertEqual(self.seen("undo-labels", v), v)
        open(n, "w").close()
        self.assertEqual(self.seen("undo-labels", n), n)


if __name__ == "__main__":
    unittest.main()
