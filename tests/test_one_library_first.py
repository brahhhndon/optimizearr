"""One library first, from a terminal (docs/tiers.md): plan --only, apply and verify --only change and check one library,
the others stay as they were and say so, and the upgrade search waits until they are done too. Offline, MemArr. Run from
the tool folder:
    python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402


class OneLibraryFirst(unittest.TestCase):
    def setUp(self):
        b = I.Integration("run_cmd")                    # its two fake apps, not its tests
        b.setUp()
        self.addCleanup(b.doCleanups)
        self.addCleanup(b.tearDown)
        self.model, self.radarr, self.sonarr, self.run_cmd = b.model, b.radarr, b.sonarr, b.run_cmd

    def scores(self, mem, fmt="x265 QxR"):
        fid = next(c["id"] for c in mem.cfs if c["name"] == fmt)
        return {i["score"] for p in mem.profiles for i in p["formatItems"] if i["format"] == fid}

    def planned(self, **kw):
        rc, out = self.run_cmd(T.cmd_plan, **kw)
        self.assertEqual(rc, 0, out)
        path = out.split("plan file: ")[1].split()[0]
        with open(path) as fh:
            return path, json.load(fh)["instances"]

    def apply(self, path):
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)

    def test_the_way_in_the_docs(self):
        self.apply(self.planned()[0])
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        old_r, old_s = self.scores(self.radarr), self.scores(self.sonarr)
        for n in ("radarr", "sonarr"):                  # one change that reaches both libraries
            self.model.c["instances"][n]["score_overrides"] = {"qxr": 3650}
        before = copy.deepcopy((self.radarr.cfs, self.radarr.profiles))

        path, inst = self.planned(only=["sonarr"])
        self.assertEqual(set(inst), {"sonarr"})
        with self.assertRaisesRegex(T.Abort, "does not take --only"):
            self.run_cmd(T.cmd_apply, planfile=path, only=["sonarr"])
        self.apply(path)
        self.assertIn(3650, self.scores(self.sonarr))
        self.assertNotEqual(self.scores(self.sonarr), old_s)
        self.assertEqual((self.radarr.cfs, self.radarr.profiles), before)       # the other library: not touched
        rc, out = self.run_cmd(T.cmd_verify, only=["sonarr"])
        self.assertEqual(rc, 0, out)

        rc, out = self.run_cmd(T.cmd_drift)                                     # the other one is named, this one isn't
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"radarr: \d+ difference\(s\) from desired state")
        self.assertNotRegex(out, r"sonarr: \d+ difference\(s\)")
        left = T.verify_left_out(self.model)                                    # queue cleaning holds "not an upgrade" there
        self.assertIn("radarr", left)
        self.assertNotIn("sonarr", left)
        self.radarr.naming = dict({"id": 1}, **T.naming_target(self.model, "radarr", {}))
        with self.assertRaisesRegex(T.Abort, "verify did not cover radarr"):    # and no search starts
            self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1)
        self.assertFalse([c for c in self.radarr.commands + self.sonarr.commands if "Search" in str(c.get("name"))])

        path, inst = self.planned()                                             # then the rest
        self.assertEqual(T.count_ops(inst["sonarr"]["ops"]), 0)
        self.assertGreater(T.count_ops(inst["radarr"]["ops"]), 0)
        self.apply(path)
        self.assertNotEqual(self.scores(self.radarr), old_r)
        for fn in (T.cmd_verify, T.cmd_drift):
            rc, out = self.run_cmd(fn)
            self.assertEqual(rc, 0, out)
        self.assertFalse({"radarr", "sonarr"} & T.verify_left_out(self.model))


if __name__ == "__main__":
    unittest.main()
