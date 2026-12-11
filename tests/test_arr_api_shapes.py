"""Shapes the real arrs take that a lax fake would let through: Sonarr 4 has no release type 4, and Radarr / Sonarr 4
accept a quality definition whose min is above its max without a word.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402


def release_types(R):
    return sorted({s["fields"][0]["value"] for cf in R["cfs"].values() for s in cf["specifications"]
                   if s["implementation"] == "ReleaseTypeSpecification"})


class SeasonPackTypes(unittest.TestCase):
    def model(self, types):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.dec["season_pack_release_types"] = types
        return m

    def test_sonarr_4_never_gets_release_type_4(self):
        m = self.model([3, 4])
        self.assertEqual(release_types(T.Builder(m, "sonarr").build()), [3, 4])        # offline: as configured
        m.live_versions["sonarr"] = "5.0.0.3119"
        self.assertEqual(release_types(T.Builder(m, "sonarr").build()), [3, 4])
        m.live_versions["sonarr"] = "4.0.16.2944"
        self.assertEqual(release_types(T.Builder(m, "sonarr").build()), [3])
        self.assertEqual(T.Builder(m, "sonarr-kids").season_pack_types(), [3, 4])     # another library: not read
        m = self.model([4])
        m.live_versions["sonarr"] = "4.0.16.2944"
        self.assertEqual(T.Builder(m, "sonarr").season_pack_types(), [3])



class SizeFloorUnderMax(unittest.TestCase):
    """Radarr's and Sonarr 4's PUT /qualitydefinition/update runs no validator: a floor raised above a quality's max
    is saved as it is, and then nothing of that quality is accepted"""
    setUp_base = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        self.setUp_base()
        for q in self.radarr.qdefs:
            if q["quality"]["name"] == "WEBDL-1080p":
                q["maxSize"] = 8                     # under the floor (10): left alone, with a note
            if q["quality"]["name"] == "WEBRip-1080p":
                q.update(preferredSize=6, maxSize=400)   # preferred under the floor: raised with it

    def qd(self, name):
        return next(q for q in self.radarr.qdefs if q["quality"]["name"] == name)

    def test_floor_never_goes_above_max_or_preferred(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertIn("WEBDL-1080p: max size 8 is under the floor 10; its floor is not raised", out)
        self.assertIn("SIZE FLOOR  WEBRip-1080p: 4 -> 10 MB/min (raise only) (preferred 6 -> 10)", out)
        self.assertNotIn("SIZE FLOOR  WEBDL-1080p", out.split("===== sonarr")[0])
        pf = out.split("plan file: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.qd("WEBDL-1080p")["minSize"], self.qd("WEBDL-1080p")["maxSize"]), (4, 8))
        self.assertEqual((self.qd("WEBRip-1080p")["minSize"], self.qd("WEBRip-1080p")["preferredSize"]), (10, 10))
        self.assertEqual(self.qd("HDTV-1080p")["minSize"], 10)

    def test_execute_reads_the_max_again(self):
        # the max was lowered after the plan: execute reads it again, skips that quality, still sets the rest
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        with open(out.split("plan file: ")[1].split()[0]) as fh:
            ops = json.load(fh)["instances"]["radarr"]["ops"]
        self.assertIn("HDTV-1080p", [q["quality"] for q in ops["qdef_update"]])
        self.qd("HDTV-1080p")["maxSize"] = 6
        logs = []
        T.execute(self.model, self.radarr, ops, T.Builder(self.model, "radarr").build(), logs.append, readback=False)
        self.assertIn("  size floor NOT set for HDTV-1080p: its max 6 is under 10 now", logs)
        self.assertEqual(self.qd("HDTV-1080p")["minSize"], 4)
        self.assertEqual(self.qd("WEBRip-1080p")["minSize"], 10)

if __name__ == "__main__":
    unittest.main()
