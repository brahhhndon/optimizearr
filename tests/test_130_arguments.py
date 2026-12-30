"""1.3.0 (U9-7): commas in --only and --exclude, a journal by its name alone, and where the plan file goes. A name that is
no library stops the command"""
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


class NoSuchLibrary(unittest.TestCase):
    def model(self, method="static"):
        return types.SimpleNamespace(c={"connection": {"method": method}, "instances": {
            "_comment": "x", "radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}},
            config_path=None, state_dir="/nowhere", inst=lambda n: None, discover_only=None)

    def run_plan(self, *argv, method="static", found=None):
        """(exit code, stderr, [cmd_plan's exclude], discover's calls)"""
        ran, err = [], io.StringIO()
        with mock.patch.object(T, "Model", return_value=self.model(method)), mock.patch.object(T, "apply_saved_keys"), \
                mock.patch.object(T, "discover", return_value=dict.fromkeys(found or ())) as disc, \
                mock.patch.object(T, "cmd_plan", side_effect=lambda m, a: ran.append((a.only, sorted(m.cli_exclude)))), \
                contextlib.redirect_stderr(err):
            rc = T.main(["plan", *argv])
        return rc, err.getvalue(), ran, disc.call_count

    def test_a_misspelled_name_stops_before_anything_is_read(self):
        for flag in ("--exclude", "--only"):
            rc, err, ran, looked = self.run_plan(flag, "radarr,sonar")
            self.assertEqual((rc, ran, looked), (2, [], 0), flag)
            self.assertIn(f"STOP: {flag}: there is no library called sonar. The libraries are: radarr, sonarr. Nothing was "
                          "changed", err)
        self.assertEqual(self.run_plan("--exclude", "_comment")[0], 2)

    def test_the_names_there_are_still_work(self):
        self.assertEqual(self.run_plan("--exclude", "radarr")[2:], ([(None, ["radarr"])], 0))
        self.assertEqual(self.run_plan("--only", "sonarr")[2:], ([(["sonarr"], [])], 0))
        self.assertEqual(self.run_plan()[2:], ([(None, [])], 0))

    def test_a_library_that_only_discovery_knows_may_be_named(self):
        for method in ("local", "ssh-discovery"):
            got = self.run_plan("--exclude", "lidarr", method=method, found=["radarr", "lidarr"])
            self.assertEqual((got[0], got[2]), (0, [(None, ["lidarr"])]))
            rc, err, ran, _ = self.run_plan("--exclude", "lidar", method=method, found=["radarr", "lidarr"])
            self.assertEqual((rc, ran), (2, []))
            self.assertIn("The libraries are: lidarr, radarr, sonarr", err)

    def test_exclude_leaves_a_lidarr_out_too(self):
        m = self.model("local")
        T.lib_filter(m, types.SimpleNamespace(only=None, exclude=None, app=None))
        with mock.patch.object(T, "discover", return_value={"lidarr": ("http://127.0.0.1:1/api/v3", "k")}), \
                mock.patch.object(T, "Client") as client, mock.patch.object(T, "version_gate", return_value=("", ())):
            client.return_value.get.return_value = {"version": "3.1.0"}
            self.assertEqual(list(T.connect_lidarr(m)), ["lidarr"])
            client.reset_mock()
            T.lib_filter(m, types.SimpleNamespace(only=None, exclude=["lidarr"], app=None))
            self.assertEqual(T.connect_lidarr(m), {})
            client.assert_not_called()

    def test_a_check_for_unowned_torrents_still_sees_an_excluded_lidarr(self):
        """a Lidarr left out of the run that has a torrent queued, or can't be read, must never make it look unowned"""
        m = self.model("local")
        m.c["instances"] = {}
        for left_out in ({"exclude": ["lidarr"], "app": None}, {"exclude": None, "app": "radarr"}):
            with self.subTest(left_out), \
                    mock.patch.object(T, "discover", return_value={"lidarr": ("http://127.0.0.1:1/api/v3", "k")}), \
                    mock.patch.object(T, "Client") as client, mock.patch.object(T, "version_gate", return_value=("", ())), \
                    mock.patch.object(T, "queue_unread", return_value=({"records": [{"downloadId": "ABC"}]}, "")):
                T.lib_filter(m, types.SimpleNamespace(only=None, **left_out))
                client.return_value.get.return_value = {"version": "3.1.0"}
                self.assertEqual(T.arr_queue_ids({}, m), {"abc"})
                self.assertEqual(list(T.every_arr_client(m, {})), ["lidarr"])
                client.return_value.get.side_effect = OSError("down")
                self.assertIsNone(T.arr_queue_ids({}, m))
                self.assertIsNone(T.every_arr_client(m, {}))

    def test_a_library_whose_name_starts_with_an_underscore_may_be_named(self):
        m = self.model()
        m.c["instances"]["_archive-radarr"] = {"app": "radarr", "mode": "protect"}
        T.lib_filter(m, types.SimpleNamespace(only=["_archive-radarr"], exclude=None, app=None))


if __name__ == "__main__":
    unittest.main()
