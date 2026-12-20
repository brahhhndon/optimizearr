"""1.1.1 (the owner's call): upgrades stop at QxR. The shipped until score (cutoffFormatScore) is 3700, QxR's score,
on both shipped ladders; a library that sets its own thresholds keeps them; Efficient keeps its own; LEGACY265 stays
over the line. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")


class UntilQxR(unittest.TestCase):
    def setUp(self):
        with open(CONFIG) as fh:
            self.base = json.load(fh)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def model(self, edit=None):
        c = copy.deepcopy(self.base)
        if edit:
            edit(c)
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, overlay_path=OVERLAY)

    def test_the_data(self):
        d = T.Model(config_path=CONFIG, overlay_path=OVERLAY).d
        self.assertEqual(d["thresholds"]["cutoffFormatScore"], 3700)
        self.assertEqual(d["thresholds"]["cutoffFormatScore"], d["scores"]["qxr"])
        self.assertGreater(d["scores"]["legacy265"], d["thresholds"]["cutoffFormatScore"])   # never replaced
        self.assertGreater(d["scores"]["sartre"], d["thresholds"]["cutoffFormatScore"])

    def test_every_shipped_ladder_stops_at_qxr(self):
        m = self.model()
        for lib in ("radarr", "sonarr", "sonarr-kids", "radarr-disney"):     # standard and tv ladders
            with self.subTest(lib=lib):
                R = T.Builder(m, lib).build()
                self.assertEqual(R["thresholds"]["cutoffFormatScore"], 3700)
                self.assertEqual(T.Builder(m, lib).until_score(), 3700)

    def test_a_library_with_its_own_until_keeps_it(self):
        def edit(c):
            c["instances"]["radarr"]["thresholds"] = {"cutoffFormatScore": 5600}
        m = self.model(edit)
        self.assertEqual(T.Builder(m, "radarr").build()["thresholds"]["cutoffFormatScore"], 5600)
        self.assertEqual(T.Builder(m, "sonarr").build()["thresholds"]["cutoffFormatScore"], 3700)
        m = self.model()
        self.assertEqual(T.Builder(m, "sonarr-cartoons").build()["thresholds"].get("cutoffFormatScore"), 400)

    def test_plan_target_for_a_live_profile_at_5600(self):
        m = self.model()
        b = T.Builder(m, "radarr")
        R = b.build()
        _, th, _ = T.profile_target(R, {"name": "1080p", "cutoffFormatScore": 5600, "formatItems": []}, b)
        self.assertEqual(th["cutoffFormatScore"], 3700)
        _, th, _ = T.profile_target(R, {"name": "1080p · Efficient", "cutoffFormatScore": 2200, "formatItems": []}, b)
        self.assertEqual(th["cutoffFormatScore"], 2200)                    # Efficient keeps its own

    def test_the_ladder_checks_pass(self):
        m = self.model()
        for lib in ("radarr", "sonarr", "sonarr-kids", "radarr-disney"):
            with self.subTest(lib=lib):
                self.assertEqual(T.tiered_score_invariants(m, lib, T.Builder(m, lib).build()), [])


if __name__ == "__main__":
    unittest.main()
