"""1.1.1: the ladder's checks read each library's effective scores (its score_overrides and rank places), not the
shipped ranks; MeGusta and the compact ranks are in them; and Efficient follows the library's own Tier 7 instead of
a fixed 2200, never pulling a rank the library scores higher back down.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")


class Base(unittest.TestCase):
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

    def inst(self, name, **kw):
        def edit(c):
            c["instances"][name].update(kw)
        return self.model(edit)

    @staticmethod
    def efficient(m, name, until=None):
        R = T.Builder(m, name).build()
        sc, th, _ = T.Builder(m, name).variant_scores(R, "Efficient")
        return R, sc, th


class Levels(Base):
    def test_megusta_and_compact_are_one_level_and_fallback_is_none(self):
        m = self.model()
        R = T.Builder(m, "sonarr").build()
        lv = T.x265_levels(m, "sonarr", R)
        low = lv[-1]
        self.assertEqual(set(low["keys"]), {"compact", "compact2", "megusta"})
        self.assertNotIn("fallback", [k for x in lv for k in x["keys"]])
        self.assertEqual([g["gap"] for g in T.x265_level_gaps(lv)], [500] * 6 + [1550])
        self.assertEqual(T.tiered_score_invariants(m, "sonarr", R), [])

    def test_a_rank_scored_into_another_band_is_checked_where_it_lands(self):
        """SEV overridden to 3750 sits 50 over QxR: the shipped ranks said SEV is rank 7, QxR rank 5, so the old
        static check never compared them. On effective scores a SEV release no longer upgrades a QxR file"""
        def edit(c):
            c["instances"]["radarr"]["score_overrides"] = {"sev": 3750}
            c["instances"]["radarr"]["thresholds"] = {"minUpgradeFormatScore": 100}
        m = self.model(edit)
        R = T.Builder(m, "radarr").build()
        fails = T.invariants(m, "radarr", R, [], [])
        self.assertTrue(any("tier gap 50" in f for f in fails), fails)

    def test_an_owner_override_stays_the_owners_call(self):
        """score_overrides that compress the ladder on purpose (the fixture's Disney library) still pass"""
        m = self.model()
        R = T.Builder(m, "radarr-disney").build()
        self.assertEqual(T.tiered_score_invariants(m, "radarr-disney", R), [])
        m = self.inst("sonarr", score_overrides={"megusta": 2150})
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(T.tiered_score_invariants(m, "sonarr", R), [])


class EfficientFollowsTheLibrary(Base):
    def test_shipped_ladder_is_unchanged(self):
        _, sc, th = self.efficient(self.model(), "sonarr")
        self.assertEqual(th["cutoffFormatScore"], 2200)
        self.assertEqual(sc["x265 MeGusta"], 2200)
        self.assertEqual(sc["x265 Tier 8 compact (Edge2020, Vyndros)"], 2200)

    def test_tier7_moved_moves_the_settle_line(self):
        m = self.inst("sonarr", score_overrides={"mid": 2400})
        R, sc, th = self.efficient(m, "sonarr")
        self.assertEqual(th["cutoffFormatScore"], 2400)
        self.assertEqual(sc["x265 MeGusta"], 2400)
        prof = {"name": "1080p · Efficient", "cutoffFormatScore": 2400,
                "formatItems": [{"name": n, "score": v} for n, v in {**R["scores"], **sc}.items()]}
        cfs = [{"name": n, "specifications": []} for n in R["cfs"]]
        fails = [f for f in T.invariants(m, "sonarr", R, cfs, [prof]) if "Efficient" in f]
        self.assertEqual(fails, [])
        prof["cutoffFormatScore"] = 2200
        fails = [f for f in T.invariants(m, "sonarr", R, cfs, [prof]) if "Efficient" in f]
        self.assertTrue(any("must be 2400" in f for f in fails), fails)

    def test_a_rank_scored_higher_is_never_pulled_back(self):
        m = self.inst("sonarr", score_overrides={"megusta": 5600})
        _, sc, th = self.efficient(m, "sonarr")
        self.assertEqual(sc["x265 MeGusta"], 5600)
        self.assertEqual(th["cutoffFormatScore"], 2200)
        self.assertEqual(sc["x265 Tier 8 compact (Edge2020, Vyndros)"], 2200)

    def test_penalties_stay_as_the_data_has_them(self):
        m = self.inst("sonarr", score_overrides={"mid": 2400})
        _, sc, _ = self.efficient(m, "sonarr")
        self.assertEqual(sc.get("AI upscale"), -10000)


if __name__ == "__main__":
    unittest.main()
