"""1.1.1 (the owner's call): upgrades stop at QxR. The shipped until score (cutoffFormatScore) is 3700, QxR's score,
and 4100 for movies from 1.2.10 (thresholds_radarr), so a QxR movie can still get its Bluray or a better group; a library that sets its own thresholds keeps them; Efficient keeps its own; LEGACY265 stays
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
        for lib, stop in (("radarr", 4100), ("sonarr", 3700), ("sonarr-kids", 3700), ("radarr-disney", 4100)):
            with self.subTest(lib=lib):
                R = T.Builder(m, lib).build()
                self.assertEqual(R["thresholds"]["cutoffFormatScore"], stop)
                self.assertEqual(T.Builder(m, lib).until_score(), stop)
                self.assertEqual(R["thresholds"]["minUpgradeFormatScore"], 100)     # the rest is shared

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
        self.assertEqual(th["cutoffFormatScore"], 4100)
        _, th, _ = T.profile_target(R, {"name": "1080p · Efficient", "cutoffFormatScore": 2200, "formatItems": []}, b)
        self.assertEqual(th["cutoffFormatScore"], 2200)                    # Efficient keeps its own

    def test_the_ladder_checks_pass(self):
        m = self.model()
        for lib in ("radarr", "sonarr", "sonarr-kids", "radarr-disney"):
            with self.subTest(lib=lib):
                self.assertEqual(T.tiered_score_invariants(m, lib, T.Builder(m, lib).build()), [])


class MoviesStopOverQxR(unittest.TestCase):
    """1.2.10: movies stop at 4100, between QxR and Sartre. QxR files are open, the three groups over it are finished, and
    nothing goes in circles"""
    TAIL = "x265 HEVC 10bit {a} Silence) [QxR]"

    @classmethod
    def setUpClass(cls):
        cls.R = T.Builder(T.Model(config_path=CONFIG, overlay_path=OVERLAY), "radarr").build()
        cls.stop, cls.step = (cls.R["thresholds"][k] for k in ("cutoffFormatScore", "minUpgradeFormatScore"))

    def score(self, name, file=False, **kw):
        if file:
            kw["filename"] = name + ".mkv"
        got = T.evaluate(list(self.R["cfs"].values()), name, "radarr", size_gib=6, **kw)
        return sum(self.R["scores"].get(x, 0) for x in got)

    def replaces(self, new, old):
        return old < self.stop and new - old >= self.step        # Radarr's own rule, on one quality level

    def names(self, src):
        for ed in ("", " Directors Cut"):
            for rp in ("", " REPACK"):
                for a in ("AAC 2.0", "EAC3 5.1", "DTS-HD MA 5.1"):
                    yield f"Movie{ed} (2025){rp} (1080p {src} " + self.TAIL.format(a=a)

    def test_the_bluray_replaces_the_web_file(self):
        br = self.score("Movie (2025) (1080p BluRay " + self.TAIL.format(a="EAC3 5.1"))
        for src in ("WEB-DL", "NF WEB-DL", "AMZN WEB-DL"):
            web = self.score(f"Movie (2025) (1080p {src} " + self.TAIL.format(a="EAC3 5.1"), file=True)
            self.assertGreaterEqual(web, 3700, src)              # at the old line already: 3700 refused every Bluray
            self.assertTrue(self.replaces(br, web), (src, web, br))

    def test_qxr_is_open_and_the_groups_over_it_are_finished(self):
        for s_ in ("WEB-DL", "BluRay"):
            for n in self.names(s_):
                self.assertLess(self.score(n, file=True), self.stop, n)
        sc = self.R["scores"]
        self.assertLess(sc["x265 QxR"] + sc["x265 Bluray source"] + sc["Repack v3"] + 40 + 30 + 10, self.stop)
        own = self.score("Movie (2025) (1080p BluRay " + self.TAIL.format(a="EAC3 5.1"), file=True)
        for g in ("Sartre", "SEV", "Prof"):
            n = f"Movie.2025.1080p.BluRay.DDP5.1.x265-{g}"
            self.assertGreaterEqual(self.score(n, file=True) - 45, self.stop, g)      # stereo and an obfuscated name too
            self.assertTrue(self.replaces(self.score(n), own), g)

    def test_a_qxr_bluray_is_not_swapped_for_another_plain_qxr_copy(self):
        for a in ("EAC3 5.1", "DTS-HD MA 5.1"):
            own = self.score("Movie (2025) (1080p BluRay " + self.TAIL.format(a=a), file=True)
            for src in ("WEB-DL", "AMZN WEB-DL", "MA WEB-DL", "BluRay"):
                for n in self.names(src):
                    if "REPACK" not in n or src != "BluRay":
                        self.assertFalse(self.replaces(self.score(n), own), (a, n))

    def test_the_same_release_comes_back_only_when_the_files_name_lost_the_repack(self):
        """1.2.10 (docs/tiers.md): the condition under which one release can replace its own file, over and over: the
        score of the file, read by a name without REPACK, stays a full step under the release's"""
        for src in ("WEB-DL", "BluRay"):
            rel = "Movie (2025) (1080p " + src + " " + self.TAIL.format(a="EAC3 5.1")
            again = rel.replace("(1080p", "REPACK (1080p", 1)
            self.assertFalse(self.replaces(self.score(again), self.score(again, file=True)), src)
            self.assertTrue(self.replaces(self.score(again), self.score(rel, file=True)), src)

    def test_no_two_copies_replace_each_other(self):
        every = [n for s in ("WEB-DL", "NF WEB-DL", "AMZN WEB-DL", "MA WEB-DL", "BluRay") for n in self.names(s)]
        rel, own = {n: self.score(n) for n in every}, {n: self.score(n, file=True) for n in every}
        for a in every:
            self.assertFalse(self.replaces(rel[a], own[a]), a)               # a release never replaces its own file
            for b in every:
                self.assertFalse(self.replaces(rel[a], own[b]) and self.replaces(rel[b], own[a]), (a, b))

    def test_the_pages_say_the_same_number(self):
        import service as S
        m = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        self.assertEqual([S.legacy_ladder(m, n)["cutoff"] for n in ("radarr", "sonarr")], [4100, 3700])


if __name__ == "__main__":
    unittest.main()
