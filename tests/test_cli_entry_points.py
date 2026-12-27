"""arrtool command entry points no other test ran end to end: rename-plan (read-only, the first session's command),
repair-imports (a scheduled writer: a dry run sends nothing), and the "running now" lock refusals of mover-pause
and qbit-tag. Offline (MemArr). Run: python3 -m unittest discover -s tests -v"""
import contextlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402


class Commands(unittest.TestCase):
    setUp, tearDown, run_cmd = I.Integration.setUp, I.Integration.tearDown, I.Integration.run_cmd

    def sent(self):
        return [w for c in (self.radarr, self.sonarr, self.disney) for w in c.writes]

    def test_rename_plan_reads_only_and_writes_its_report(self):
        rc, out = self.run_cmd(T.cmd_rename_plan, all_instances=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.sent(), [])
        self.assertEqual([c for x in (self.radarr, self.sonarr) for c in x.commands], [])
        path = T.state_path(self.model, "rename-plan.json")
        self.assertIn(path, out)
        with open(path) as fh:
            rep = json.load(fh)
        self.assertEqual(set(rep), {"made", "naming", "folders", "affected", "order", "libraries", "unread",
                                    "hash", "skipped", "named",            # 1.2.6: files a rename can't help
                                    "tool_labels"})     # 1.0.8 N15: LEGACYREPLACE files kept

    def test_repair_imports_dry_run_sends_nothing(self):
        rc, out = self.run_cmd(T.cmd_repair_imports, days=1, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("dry run; add --apply", out)
        self.assertNotIn("journal:", out)
        self.assertEqual(self.sent(), [])
        self.assertEqual([c for x in (self.radarr, self.sonarr) for c in x.commands], [])
        rc, out = self.run_cmd(T.cmd_repair_imports, days=1, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("journal: ", out)
        self.assertIn(os.sep + "labels-", out)


class Locks(unittest.TestCase):
    def test_a_second_run_is_refused_while_one_holds_the_lock(self):
        @contextlib.contextmanager
        def held(path, wait=0):
            yield False
        m = type("M", (), {})()
        m.state_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, m.state_dir, True)
        args = type("A", (), {"apply": True})()
        with mock.patch.object(T, "_run_lock", held), \
                mock.patch.object(T, "mover_pause_run", lambda *a: self.fail("ran")), \
                mock.patch.object(T, "qbit_tag_run", lambda *a: self.fail("ran")):
            with self.assertRaisesRegex(T.Abort, "mover-pause is running now"):
                T.cmd_mover_pause(m, args)
            with self.assertRaisesRegex(T.Abort, "qbit-tag is running now"):
                T.cmd_qbit_tag(m, args)


if __name__ == "__main__":
    unittest.main()
