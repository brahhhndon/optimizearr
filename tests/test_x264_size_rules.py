"""1.0.9 x264 size rules (private spec 7, sections c, d, f): the built formats score the owner's cases and the size
rows as the spec's tables say, the switches build what they should, and the invariants refuse a breaking override.
A release is scored on its title with no file name (the arr strips a media extension first); a file on its scene
or renamed name plus its file name with .mkv, as the arr does.

Run from the tool folder:  python3 -m unittest tests.test_x264_size_rules -v"""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.path.join(HERE, "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")


def model(**inst_changes):
    m = T.Model(config_path=CONFIG, overlay_path=OVERLAY, moves_path=False)
    for n, ch in inst_changes.items():
        for k, v in ch.items():
            if isinstance(v, dict):
                m.c["instances"][n].setdefault(k, {}).update(v)
            else:
                m.c["instances"][n][k] = v
    return m


M = model()
R = {app: T.Builder(M, app).build() for app in ("radarr", "sonarr")}


def score(app, title, gib, filename=None, group=None):
    over = {"size_gib": gib, "filename": filename}
    if group:
        over["group"] = group
    got = T.evaluate(list(R[app]["cfs"].values()), title, app, **over)
    return sum(R[app]["scores"].get(n, 0) for n in got)


def movie(title, gib):
    return score("radarr", title, gib)


class OwnerCases(unittest.TestCase):
    def test_owner_cases(self):
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DD5.1.x264-ADDICTION", 7.1), 1315)
        self.assertEqual(score("radarr", "Movie (2019) [Bluray-1080p][x264]-ADDICTION", 7.1,
                               "Movie (2019) [Bluray-1080p][x264]-ADDICTION.mkv"), 2515)
        self.assertEqual(movie("Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-BYNDR", 5.9), 1870)
        byndr = "Movie (2019) [WEBDL-1080p][EAC3 5.1][h264]-BYNDR"
        self.assertEqual(score("radarr", "Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-BYNDR", 5.9, byndr + ".mkv",
                               "BYNDR"), 1960)
        self.assertEqual(score("radarr", byndr, 5.9, byndr + ".mkv", "BYNDR"), 1960)
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES", 10.2), 1925)
        knives = "Movie (2019) [Bluray-1080p][AC3 5.1][x264]-KNiVES"
        self.assertEqual(score("radarr", knives, 10.2, knives + ".mkv", "KNiVES"), 1925)
        self.assertEqual(score("radarr", "Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES", 10.2, knives + ".mkv",
                               "KNiVES"), 1925)

    def test_movie_rows_by_size(self):
        sizes = (3, 6, 8, 10, 14, 20, 30)
        rows = {"Movie.2019.1080p.BluRay.DTS-HD.MA.5.1.x264-DON": (1895, 1895, 1925, 1985, 1985, 1915, 1895),
                "Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES": (1835, 1835, 1865, 1925, 1925, 1855, 1835),
                "Movie.2019.1080p.BluRay.DD5.1.x264-RANDOROW": (85, 85, 1315, 1375, 1375, 1305, 1285),
                "Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-FLUX": (1870,) * 7,
                "Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOWR": (70,) * 7}
        for title, want in rows.items():
            self.assertEqual(tuple(movie(title, g) for g in sizes), want, title)

    def test_episode_rows_by_size(self):
        sizes = (1.2, 3, 5, 8, 12)
        rows = {"Show.S01E01.1080p.BluRay.DD5.1.x264-NTb": (1885, 1975, 1975, 1905, 1885),
                "Show.S01E01.1080p.BluRay.DD5.1.x264-KNiVES": (1835, 1925, 1925, 1855, 1835),
                "Show.S01E01.1080p.BluRay.DD5.1.x264-RANDOROW": (85, 175, 1375, 1305, 1285),
                "Show.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.264-NTb": (1870,) * 5}
        for title, want in rows.items():
            self.assertEqual(tuple(score("sonarr", title, g) for g in sizes), want, title)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.BluRay.x264-RANDO", 3.05), 1365)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.BluRay.x264-KNiVES", 4.0), 1915)
        self.assertEqual(score("sonarr", "Show.S01.1080p.BluRay.DD5.1.x264-KNiVES", 45.0), 1885)

    def test_other_rows(self):
        self.assertEqual(movie("Movie.2019.1080p.HULU.WEB-DL.DDP5.1.H.264-CHDWEB", 5.0), 1510)
        self.assertEqual(movie("Movie.2019.1080p.HULU.WEB-DL.DDP5.1.H.264-RANDOHULU", 7.0), 10)
        self.assertEqual(movie("Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOWEB", 8.0), 70)
        self.assertEqual(movie("Movie.2019.REPACK.1080p.BluRay.DD5.1.x264-KNiVES", 10.2), 2025)
        self.assertEqual(movie("Movie.2019.1080p.WEB-DL.x265-GRiMM", 2.5), 2200)
        legacy = "Movie (2019) [Bluray-1080p][x264]-LEGACY264"
        self.assertEqual(score("radarr", legacy, 4.5, legacy + ".mkv"), 2065)
        big = "Movie (2019) [Bluray-1080p][x264]-RANDOTW"
        self.assertEqual(score("radarr", big, 20.0, big + ".mkv"), 2515)
        # a release title that still ends in .mkv is stripped by the arr: never a file on disk
        self.assertNotIn(T.FILE_MARKER_CF, T.evaluate(list(R["radarr"]["cfs"].values()),
                                                      "Movie.2019.1080p.BluRay.x264-NOGRP", "radarr", size_gib=9))


class Switches(unittest.TestCase):
    def names(self, m, n):
        R_ = T.Builder(m, n).build()
        return R_, [x for x in R_["cfs"] if x in T.X264_SIZE_RULE_CFS or x == T.FILE_MARKER_CF]

    def test_seven_formats_per_app_and_file_only_large(self):
        for app in ("radarr", "sonarr"):
            _, got = self.names(M, app)
            self.assertEqual(sorted(got), sorted((T.FILE_MARKER_CF,) + T.X264_SIZE_RULE_CFS))
            self.assertEqual(R[app]["scores"][T.FILE_MARKER_CF], 0)
            for n in T.LARGE_FILE_ONLY_CFS:
                self.assertIn(T.FILE_MARKER_CF, [s["name"] for s in R[app]["cfs"][n]["specifications"]])
            self.assertNotIn(T.FILE_MARKER_CF, [s["name"] for s in
                                                R[app]["cfs"]["Large x264 (legacy import)"]["specifications"]])
            self.assertEqual(R[app]["scores"]["Large x264 (legacy import)"], 460)

    def test_file_marker_off(self):
        m = model(radarr={"features": {"file_marker": False}})
        R_, got = self.names(m, "radarr")
        self.assertEqual(got, [])
        self.assertNotIn(T.FILE_MARKER_CF, [s["name"] for s in R_["cfs"]["Large x264 (other group)"]["specifications"]])
        self.assertEqual(R_["scores"]["x264 Tier 2"], 1750)
        self.assertEqual(T.tiered_score_invariants(m, "radarr", R_), [])

    def test_large264_off_drops_the_lift_only(self):
        m = model(radarr={"large264": False})
        _, got = self.names(m, "radarr")
        self.assertEqual(sorted(got), sorted(set((T.FILE_MARKER_CF,) + T.X264_SIZE_RULE_CFS) - {T.X264_LIFT_CF}))

    def test_large264_off_bands_for_listed_groups_only(self):
        # nothing gives an unknown group's file its band back when Large is off, so its release gets none either (a
        # band on the release alone was a self-loop risk); a listed group keeps its bands, and with Large on (the
        # default) an unknown group's release keeps them
        for app, title, ren, gib in (
                ("radarr", "Movie.2019.1080p.BluRay.DD5.1.x264-{g}", "Movie (2019) [Bluray-1080p][DD 5 1][x264]-{g}", 10.0),
                ("sonarr", "Show.S01E01.1080p.BluRay.DD5.1.x264-{g}",
                 "Show - S01E01 - Title [Bluray-1080p][DD 5 1][x264]-{g}", 2.0)):
            for large, unknown_band in ((False, False), (True, True)):
                m = model(**{app: {"large264": large}})
                R_ = T.Builder(m, app).build()
                cfs = list(R_["cfs"].values())
                band = set(T.X264_SIZE_CF.values())
                got = T.evaluate(cfs, title.format(g="ADDICTION"), app, size_gib=gib, group="ADDICTION")
                self.assertEqual(bool(got & band), unknown_band, (app, large))
                self.assertTrue(T.evaluate(cfs, title.format(g="NTb"), app, size_gib=gib, group="NTb") & band,
                                (app, large))
                if not large:
                    # the release no longer scores over its own renamed file
                    sc = lambda x: sum(R_["scores"].get(n, 0) for n in x)
                    f = T.evaluate(cfs, ren.format(g="ADDICTION"), app, filename=ren.format(g="ADDICTION") + ".mkv",
                                   size_gib=gib, group="ADDICTION")
                    self.assertLessEqual(sc(got), sc(f), app)

    def test_ladder_addon_protect_get_nothing_new(self):
        for n in ("sonarr-cartoons", "sonarr-4k", "radarr-4k"):
            self.assertEqual(self.names(M, n)[1], [], n)

    def test_variants_zero_nothing_new(self):
        b = T.Builder(M, "radarr")
        for v in ("Efficient", "Lossless", "Keep"):
            sc, _, _ = b.variant_scores(R["radarr"], v)
            self.assertFalse(set(sc) & set(T.X264_SIZE_RULE_CFS + (T.FILE_MARKER_CF,)), v)


class Invariants(unittest.TestCase):
    def fails(self, ov, n="radarr"):
        m = model(**{n: {"score_overrides": ov}})
        return T.tiered_score_invariants(m, n, T.Builder(m, n).build())

    def test_shipped_data_holds(self):
        for n in ("radarr", "sonarr", "radarr-disney", "sonarr-kids"):
            self.assertEqual(T.tiered_score_invariants(M, n, T.Builder(M, n).build()), [], n)

    def test_breaking_overrides_refuse(self):
        cases = {"x264_size_sweet": (100, "size alone"), "x264_size_big": (95, "sweet spot must score more"),
                 "unknown_x264_lift": (1300, "reaches the lowest listed"), "streaming_hulu": (-300, "lowest listed"),
                 "x264br": (95, "LEGACY264 file")}
        for k, (v, why) in cases.items():
            self.assertTrue(any(why in f for f in self.fails({k: v})), (k, v))
        self.assertTrue(any("not over Tier 8" in f for f in self.fails({"unknown_x264_lift": 600})))

    def test_owner_rank_overrides_skip_their_checks(self):
        # owner's rule: a library that sets t1/t2/t3/mid itself placed them on purpose; I7 (Tier 7 over every listed
        # x264 file) and I8 (over LEGACY264) are skipped like I1/I4, on both apps
        for n in ("radarr", "sonarr"):
            for ov in ({"t1": 1810, "t2": 1760, "t3": 1710}, {"t1": 2150}, {"mid": 1900}):
                self.assertFalse([f for f in self.fails(ov, n) if "Tier 7" in f], (n, ov))
        # the new keys are not ranks: breaking them still refuses, rank overrides or not
        t = {"t1": 1810, "t2": 1760, "t3": 1710}
        for k, (v, why) in {"x264_size_sweet": (100, "size alone"), "x264_size_big": (95, "sweet spot must score more"),
                            "x264br": (95, "LEGACY264 file"), "unknown_x264_lift": (600, "not over Tier 8")}.items():
            self.assertTrue(any(why in f for f in self.fails(dict(t, **{k: v}))), k)
        self.assertTrue(any("lowest listed" in f for f in self.fails({"streaming_hulu": -300, "mid": 1900})))

    def test_data_tier_steps(self):
        m = model()
        m.d = copy.deepcopy(m.d)
        m.d["scores"]["t3"] = 1600          # Tier 1 over Tier 3 by 200: tier alone would swap listed files
        self.assertTrue(any("tier steps" in f for f in
                            T.tiered_score_invariants(m, "radarr", T.Builder(m, "radarr").build())))
        m.d["x264_size"] = copy.deepcopy(m.d["x264_size"])
        m.d["scores"]["t3"] = 1700
        m.d["x264_size"]["radarr"]["lift"] = [6.5, 1000]
        self.assertTrue(any("lift" in f for f in
                            T.tiered_score_invariants(m, "radarr", T.Builder(m, "radarr").build())))


class PageWords(unittest.TestCase):
    """the page names the new score keys and the file_marker feature in words, and the Large x264 level by its 1.0.9
    meaning (files you own)"""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, HERE)
        import _testenv  # noqa: F401  each test starts clean (tests/_testenv.py)
        import service
        cls.S = service

    def test_new_score_keys_have_words_and_a_group(self):
        S = self.S
        keys = ("x264_size_small", "x264_size_sweet", "x264_size_big", "unknown_x264_lift")
        h = S.score_key_options(set(keys) | {"x264br"})
        grp = h[h.index("<optgroup label='Bitrate and size'>"):]
        grp = grp[:grp.index("</optgroup>")]
        for k in keys:
            self.assertIn(f"<option value='{k}'>", grp, k)
        self.assertNotIn("Other", h)
        self.assertNotIn("X264 size", h)
        self.assertIn("x264 Bluray size: a bit small · 30", grp)
        self.assertIn("x264 Bluray size: sweet spot (and x264 files you own) · 90", grp)
        self.assertIn("x264 Bluray size: a bit big · 20", grp)
        self.assertIn("x264 Bluray, other group (release) · 1,200", grp)
        self.assertEqual(S.score_key_word("large264"), "Large x264 file you own (other group)")

    def test_file_marker_feature_in_words(self):
        w = " ".join(self.S.managed_features_words("radarr", {"app": "radarr"}, {"file_marker": True}))
        self.assertIn("the file marker (needed for the x264 size rules: it tells a file you own from a release so "
                      "your files keep their score and releases rank by size)", w)
        self.assertNotIn("file marker,", w)

    def test_large_level_is_files_you_own(self):
        self.assertEqual(self.S.LARGE264_LEVEL_NAME, "Large x264 files (a size rule for files you own)")
        self.assertNotIn("releases", self.S.LARGE264_LEVEL_NAME)


if __name__ == "__main__":
    unittest.main()
