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
        # 1.1.0: 30 GiB is past the big band (-30, owner's call 26); an unknown AMZN WEB-DL of 7 GiB or more gets the
        # WEB-DL lift (owner's call 24)
        rows = {"Movie.2019.1080p.BluRay.DTS-HD.MA.5.1.x264-DON": (1895, 1895, 1925, 1985, 1985, 1915, 1865),
                "Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES": (1835, 1835, 1865, 1925, 1925, 1855, 1805),
                "Movie.2019.1080p.BluRay.DD5.1.x264-RANDOROW": (85, 85, 1315, 1375, 1375, 1305, 1255),
                "Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-FLUX": (1870,) * 7,
                "Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOWR": (70, 70, 1070, 1070, 1070, 1070, 1070)}
        for title, want in rows.items():
            self.assertEqual(tuple(movie(title, g) for g in sizes), want, title)

    def test_episode_rows_by_size(self):
        sizes = (1.2, 3, 5, 8, 12)
        rows = {"Show.S01E01.1080p.BluRay.DD5.1.x264-NTb": (1885, 1975, 1975, 1905, 1855),
                "Show.S01E01.1080p.BluRay.DD5.1.x264-KNiVES": (1835, 1925, 1925, 1855, 1805),
                "Show.S01E01.1080p.BluRay.DD5.1.x264-RANDOROW": (85, 175, 1375, 1305, 1255),
                "Show.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.264-NTb": (1870,) * 5}
        for title, want in rows.items():
            self.assertEqual(tuple(score("sonarr", title, g) for g in sizes), want, title)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.BluRay.x264-RANDO", 3.05), 1365)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.BluRay.x264-KNiVES", 4.0), 1915)
        self.assertEqual(score("sonarr", "Show.S01.1080p.BluRay.DD5.1.x264-KNiVES", 45.0), 1975)   # 1.1.0 pack band

    def test_other_rows(self):
        self.assertEqual(movie("Movie.2019.1080p.HULU.WEB-DL.DDP5.1.H.264-CHDWEB", 5.0), 1510)
        self.assertEqual(movie("Movie.2019.1080p.HULU.WEB-DL.DDP5.1.H.264-RANDOHULU", 7.0), 10)
        self.assertEqual(movie("Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOWEB", 8.0), 1070)   # 1.1.0 WEB-DL lift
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

    def test_the_size_formats_per_app_and_file_only_large(self):
        for app in ("radarr", "sonarr"):
            _, got = self.names(M, app)
            # the season-pack band is Sonarr's only (1.1.0): a movie has no pack
            want = set((T.FILE_MARKER_CF,) + T.X264_SIZE_RULE_CFS) - (set(T.X264_PACK_CFS) if app == "radarr" else set())
            self.assertEqual(sorted(got), sorted(want))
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
        self.assertEqual(sorted(got), sorted(set((T.FILE_MARKER_CF,) + T.X264_SIZE_RULE_CFS) -
                                             ({T.X264_LIFT_CF, T.X264_WEB_LIFT_CF, T.X264_WEBRIP_LIFT_CF} |
                                              set(T.X264_PACK_CFS))))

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


class Scoring110(unittest.TestCase):
    """1.1.0, the owner's calls 23 (+90 for an x264 Bluray season pack of 15 GiB or more, any named group), 24 (+1000
    for an unknown group's big x264 WEB-DL, not Hulu) and 26 (-30 past the big band, releases only)"""

    def fails(self, ov, n="sonarr"):
        m = model(**{n: {"score_overrides": ov}})
        return T.tiered_score_invariants(m, n, T.Builder(m, n).build())

    def test_too_big_rows(self):
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES", 30), 1805)
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES", 3), 1835)    # the tie goes to 3 GiB
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DTS-HD.MA.5.1.x264-DON", 40), 1835)   # 1.1.1: far too big
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DD5.1.x264-RANDOBIG", 30), 1255)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.BluRay.DD5.1.x264-KNiVES", 10), 1805)
        self.assertEqual(score("sonarr", "Show.S01E01E02.1080p.BluRay.DD5.1.x264-KNiVES", 11), 1835)
        # no file scores lower: a file you own never carries a band
        knives = "Movie (2019) [Bluray-1080p][AC3 5.1][x264]-KNiVES"
        self.assertEqual(score("radarr", knives, 30, knives + ".mkv", "KNiVES"), 1925)

    def test_season_pack_rows(self):
        pk = "Show.S01.1080p.BluRay.DD5.1.x264-{g}"
        self.assertEqual(score("sonarr", pk.format(g="KNiVES"), 40), 1975)          # was 1885
        self.assertEqual(score("sonarr", pk.format(g="KNiVES"), 14.9), 1885)        # under the 15 GiB floor
        self.assertEqual(score("sonarr", pk.format(g="RANDOPK"), 40), 225)          # any named group
        self.assertGreater(score("sonarr", pk.format(g="KNiVES"), 40),
                           score("sonarr", "Show.S01.1080p.AMZN.WEB-DL.DDP5.1.H.264-NTb", 22))   # over T1 WEB 1920

    def test_pack_exception_to_i1_packs_only(self):
        """the owner's stated exception (call 23): a pack one tier higher replaces a listed x264 Bluray episode file
        by tier alone; a single episode release one tier higher still does not, and a same-tier pack never does"""
        step = R["sonarr"]["thresholds"]["minUpgradeFormatScore"]
        f = "Show - S01E01 - Pilot [Bluray-1080p][AC3 5.1][x264]-{g}"
        own_t2 = score("sonarr", f.format(g="KNiVES"), 4, f.format(g="KNiVES") + ".mkv", "KNiVES")
        own_t1 = score("sonarr", f.format(g="NTb"), 4, f.format(g="NTb") + ".mkv", "NTb")
        t1_pack = score("sonarr", "Show.S01.1080p.BluRay.DD5.1.x264-NTb", 40)
        t2_pack = score("sonarr", "Show.S01.1080p.BluRay.DD5.1.x264-KNiVES", 40)
        t1_ep = score("sonarr", "Show.S01E01.1080p.BluRay.DD5.1.x264-NTb", 4)
        self.assertGreaterEqual(t1_pack - own_t2, step)          # the exception: a pack, one tier up
        self.assertLess(t1_ep - own_t2, step)                     # I1 unchanged for a single release
        self.assertLess(t2_pack - own_t2, step)                   # a pack of the same tier: never
        self.assertLess(t1_pack - own_t1, step)
        self.assertTrue(any("own tier" in x for x in self.fails({"season_pack": 150})))

    def test_web_dl_lift_rows(self):
        amzn = "Movie.2019.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOW"
        self.assertEqual(movie(amzn, 8), 1070)                    # was 70
        self.assertEqual(movie(amzn, 6.9), 70)                    # under 7 GiB: unchanged
        self.assertEqual(movie("Movie.2019.1080p.HULU.WEB-DL.DDP5.1.H.264-RANDOW", 8), 10)
        self.assertEqual(movie("Movie.2019.1080p.WEBRip.x264-RANDOW", 8), 900)          # 1.1.1: its own lift
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOW", 3.1), 1070)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.AMZN.WEB-DL.DDP5.1.H.264-RANDOW", 2.9), 70)
        # over Tier 8 compact x265 (Bluray 760), under every listed x264 release, and never over its own file
        self.assertGreater(movie(amzn, 8), movie("Movie.2019.1080p.BluRay.x265-edge2020", 1.6))
        self.assertLess(movie(amzn, 8), movie("Movie.2019.1080p.HULU.WEB-DL.AAC2.0.H.264-CHDWEB", 5))
        own = "Movie (2019) [WEBDL-1080p][EAC3 5.1][x264]-RANDOW"
        self.assertLess(movie(amzn, 8), score("radarr", own, 8, own + ".mkv", "RANDOW"))

    def test_breaking_values_refuse(self):
        for n in ("radarr", "sonarr"):
            self.assertTrue(any("too big" in x for x in self.fails({"x264_size_too_big": 25}, n)), n)
            self.assertTrue(any("too big" in x for x in self.fails({"x264_size_too_big": -100}, n)), n)
            self.assertTrue(any("WEB-DL release" in x and "Tier 8" in x
                                for x in self.fails({"unknown_x264_web_lift": 700}, n)), n)
            self.assertTrue(any("lowest listed" in x for x in self.fails({"unknown_x264_web_lift": 1700}, n)), n)
        self.assertTrue(any("size band scores" in x for x in self.fails({"x264_size_pack": 100})))
        self.assertEqual(self.fails({"x264_size_too_big": -20}), [])

    def test_data_ranges_refuse(self):
        for app, key, bad, why in (("radarr", "web_lift", [6.5, 1000], "web_lift"),
                                   ("sonarr", "web_lift", [2.9, 12], "web_lift"),
                                   ("radarr", "too_big", [19, 1000], "too_big"),
                                   ("sonarr", "pack", [8, 10000], "pack floor"),
                                   # code review 1.1.0 (arrtool 6): a range that ends where it starts never matches
                                   ("sonarr", "web_lift", [12, 3], "web_lift [12, 3] must end above"),
                                   ("radarr", "web_lift", [8, 8], "web_lift [8, 8] must end above"),
                                   ("sonarr", "pack", [15, 15], "pack [15, 15] must end above")):
            m = model()
            m.d = copy.deepcopy(m.d)
            m.d["x264_size"][app][key] = bad
            got = T.tiered_score_invariants(m, app, T.Builder(m, app).build())
            self.assertTrue(any(why in x for x in got), (app, key, got))


class Scoring111(unittest.TestCase):
    """1.1.1 scoring, backlog 22-27. Sonarr hands a custom format a season pack's whole size (DownloadDecisionMaker
    passes Release.Size; SizeSpecification compares it as is), so a pack's bands assume a season of 6 to 24 episodes"""

    def fails(self, ov, n="sonarr"):
        m = model(**{n: {"score_overrides": ov}})
        return T.tiered_score_invariants(m, n, T.Builder(m, n).build())

    def test_23_pack_bands_by_what_a_season_could_hold(self):
        pk = "Show.S01.1080p.BluRay.DD5.1.x264-KNiVES"
        # 10 episodes at 4 GiB, 24 at 6: still the sweet spot's +90
        self.assertEqual([score("sonarr", pk, g) for g in (40, 144)], [1975, 1975])
        # past 24 x 6 GiB no season of up to 24 episodes is in the sweet spot: the big band (+20)
        self.assertEqual([score("sonarr", pk, g) for g in (144.1, 216)], [1905, 1905])
        # past 24 x 9 GiB every one is too big (-30)
        self.assertEqual(score("sonarr", pk, 250), 1855)
        # a multi-season pack: its episode count is anyone's guess, so past 144 GiB no band at all
        self.assertEqual(score("sonarr", "Show.S01-S03.1080p.BluRay.DD5.1.x264-KNiVES", 100), 1975)
        self.assertEqual(score("sonarr", "Show.S01-S03.1080p.BluRay.DD5.1.x264-KNiVES", 250), 1885)
        # a big pack still ranks over a Tier 1 WEB pack only while it could be in the sweet spot
        web = score("sonarr", "Show.S01.1080p.AMZN.WEB-DL.DDP5.1.H.264-NTb", 22)
        self.assertGreater(score("sonarr", pk, 144), web)
        self.assertLess(score("sonarr", pk, 250), web)

    def test_23_pack_bands_are_release_only(self):
        """a file is never a pack (Sonarr scores each episode file): no file you own scores differently"""
        f = "Show - S01E01 - Pilot [Bluray-1080p][AC3 5.1][x264]-KNiVES"
        got = T.evaluate(list(R["sonarr"]["cfs"].values()), f, "sonarr", filename=f + ".mkv", size_gib=250,
                         group="KNiVES")
        self.assertFalse(got & set(T.X264_PACK_CFS))
        for n in T.X264_PACK_CFS:
            self.assertIn("Not a file on disk", [s["name"] for s in R["sonarr"]["cfs"][n]["specifications"]])

    def test_24_webrip_lift(self):
        rip = "Movie.2019.1080p.WEBRip.x264-RANDOW"
        self.assertEqual([movie(rip, g) for g in (6.9, 7.1, 30)], [0, 900, 900])
        self.assertEqual(movie("Movie.2019.1080p.AMZN.WEBRip.DDP5.1.x264-RANDOW", 8), 970)
        self.assertEqual(movie("Movie.2019.1080p.HULU.WEBRip.x264-RANDOW", 8), 0)                 # never Hulu
        self.assertEqual(movie("Movie.2019.1080p.WEBRip.x264-FLUX", 8), 1800)                     # a listed group
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.WEBRip.x264-RANDOW", 3.5), 900)
        self.assertEqual(score("sonarr", "Show.S01E01.1080p.WEBRip.x264-RANDOW", 2.9), 0)
        # under the WEB-DL lift, over Tier 8 compact x265, under every listed x264 release, never over its own file
        self.assertLess(movie(rip, 8), movie("Movie.2019.1080p.WEB-DL.DDP5.1.H.264-RANDOW", 8))
        self.assertGreater(movie(rip, 8), movie("Movie.2019.1080p.BluRay.x265-edge2020", 1.6))
        self.assertLess(movie("Movie.2019.1080p.AMZN.WEBRip.DDP5.1.x264-RANDOW", 8),
                        movie("Movie.2019.1080p.HULU.WEB-DL.AAC2.0.H.264-CHDWEB", 5))
        own = "Movie (2019) [WEBRip-1080p][x264]-RANDOW"
        self.assertEqual(score("radarr", own, 8, own + ".mkv", "RANDOW"), 2450)
        for n in ("radarr", "sonarr"):
            self.assertTrue(any("WEBRip release" in x and "Tier 8" in x
                                for x in self.fails({"unknown_x264_webrip_lift": 700}, n)), n)
            self.assertTrue(any("over its WEB-DL" in x for x in self.fails({"unknown_x264_webrip_lift": 1100}, n)), n)

    def test_26_far_too_big(self):
        """a second step past the too-big band: two very big copies of one tier don't tie, releases only"""
        kn = "Movie.2019.1080p.BluRay.DD5.1.x264-KNiVES"
        self.assertEqual([movie(kn, g) for g in (10, 25, 30, 30.1, 60)], [1925, 1805, 1805, 1775, 1775])
        self.assertEqual(movie("Movie.2019.1080p.BluRay.DD5.1.x264-RANDOBIG", 40), 1225)    # still over Tier 8
        ep = "Show.S01E01.1080p.BluRay.DD5.1.x264-KNiVES"
        self.assertEqual([score("sonarr", ep, g) for g in (10, 13, 13.1)], [1805, 1805, 1775])
        self.assertEqual(score("sonarr", "Show.S01E01E02.1080p.BluRay.DD5.1.x264-KNiVES", 15), 1835)
        self.assertEqual(movie("Movie.2019.REPACK.1080p.BluRay.DD5.1.x264-KNiVES", 40), 2025)  # a repack: no band
        knives = "Movie (2019) [Bluray-1080p][AC3 5.1][x264]-KNiVES"
        self.assertEqual(score("radarr", knives, 40, knives + ".mkv", "KNiVES"), 1925)      # a file: unchanged
        for n in ("radarr", "sonarr"):
            self.assertTrue(any("far too big" in x for x in self.fails({"x264_size_far_too_big": -20}, n)), n)
            self.assertTrue(any("far too big" in x for x in self.fails({"x264_size_far_too_big": -100}, n)), n)
        self.assertEqual(self.fails({"x264_size_far_too_big": -90}), [])

    def test_25_edition_repack_file_is_replaced_by_plain_tier_7(self):
        step = R["radarr"]["thresholds"]["minUpgradeFormatScore"]
        dc = "Movie.2019.Directors.Cut.REPACK{n}.1080p.BluRay.DTS-HD.MA.5.1.x264-DON"
        own = {n: score("radarr", dc.format(n=n), 14, dc.format(n=n) + ".mkv") for n in ("", "3")}
        self.assertEqual(own, {"": 2085, "3": 2089})                                     # were 2125 and 2129
        t7 = movie("Movie.2019.1080p.WEB-DL.x265-GRiMM", 2.5)
        self.assertEqual(t7, 2200)
        self.assertTrue(all(t7 - v >= step for v in own.values()), own)                  # replaced again
        # its own repack release, and the next repack, stay under the step (no re-grab)
        self.assertLess(movie(dc.format(n=""), 14) - own[""], step)
        self.assertLess(movie(dc.format(n="2"), 14) - own[""], step)
        # no x264 release replaces it (the best listed x264 release with every bonus)
        self.assertLess(movie("Movie.2019.Directors.Cut.Criterion.REPACK3.1080p.BluRay.DTS-HD.MA.5.1.x264-DON", 14) -
                        own[""], step)
        # files without the edition, without the repack, a renamed file, an x265 file and a release: as before
        plain = "Movie.2019.REPACK.1080p.BluRay.DTS-HD.MA.5.1.x264-DON"
        self.assertEqual(score("radarr", plain, 14, plain + ".mkv"), 2085)
        ed = "Movie.2019.Directors.Cut.1080p.BluRay.DTS-HD.MA.5.1.x264-DON"
        self.assertEqual(score("radarr", ed, 14, ed + ".mkv"), 2025)
        x5 = "Movie.2019.Directors.Cut.REPACK.1080p.BluRay.x265-GRiMM"
        self.assertEqual(score("radarr", x5, 3, x5 + ".mkv"), 2500)
        self.assertEqual(movie(dc.format(n=""), 14), 2125)
        ren = "Movie (2019) {edition-Directors Cut} [Bluray-1080p Proper][DTS-HD MA 5.1][x264]-DON"
        self.assertEqual(score("radarr", dc.format(n=""), 14, ren + ".mkv", "DON"), 2085)
        for n in ("radarr", "sonarr"):
            self.assertTrue(any("edition" in x and "Tier 7" in x
                                for x in self.fails({"x264_kept_edition_repack": -10}, n)), n)
            self.assertTrue(any("minus the upgrade step" in x
                                for x in self.fails({"x264_kept_edition_repack": -100}, n)), n)

    def test_25_the_demotion_gate_lists_those_files(self):
        """the files 25 lowers are upgrade targets now: FILES DEMOTED lists them (live = the formats without the new
        one, as 1.1.0 left them; planned = with it)"""
        app = "radarr"
        cfs1 = [dict(c, id=i + 1) for i, c in enumerate(copy.deepcopy(list(R[app]["cfs"].values())))]
        cfs0 = [c for c in cfs1 if c["name"] != T.X264_KEPT_EDITION_CF]
        sc = R[app]["scores"]
        th = R[app]["thresholds"]

        def prof(cfs):
            return {"id": 1, "name": "1080p", "upgradeAllowed": True, "cutoffFormatScore": th["cutoffFormatScore"],
                    "minUpgradeFormatScore": th["minUpgradeFormatScore"],
                    "formatItems": [{"format": c["id"], "score": sc.get(c["name"], 0)} for c in cfs]}
        live = {"cfs": cfs0, "profiles": [prof(cfs0)], "items": [{"id": 7, "qualityProfileId": 1}]}
        dc = "Movie.2019.Directors.Cut.REPACK.1080p.BluRay.DTS-HD.MA.5.1.x264-DON"
        pl = "Movie.2019.REPACK.1080p.BluRay.DTS-HD.MA.5.1.x264-DON"
        files = [{"item": 7, "title": "Movie", "year": 2019, "name": n, "file": n + ".mkv", "group": "DON",
                  "size": 14 * 1024 ** 3, "res": 1080} for n in (dc, pl)]
        got = T.file_demotions(M, app, app, live, cfs1, [prof(cfs1)], {"moves": []}, R[app], files)
        self.assertEqual(got["demoted"], 1, got)
        ex = got["causes"]["format changed"]["examples"][0]
        self.assertEqual((ex["score_from"], ex["score_to"]), (2125, 2085))

    def test_23_pack_ranges_refuse_overlap(self):
        m = model()
        m.d = copy.deepcopy(m.d)
        m.d["x264_size"]["sonarr"]["pack_big"] = [100, 216]
        got = T.tiered_score_invariants(m, "sonarr", T.Builder(m, "sonarr").build())
        self.assertTrue(any("pack bands" in x for x in got), got)


class X265Family(unittest.TestCase):
    def test_the_web_dl_lift_is_in_the_x264_family_check(self):
        """code review 1.1.0 (arrtool 5): "no x264-family format matches an x265 title" covers the WEB-DL lift: the
        format as built passes, and the same format without its codec conditions ("Not x265" and "x264") fails
        the check"""
        for app in ("radarr", "sonarr"):
            cfs = copy.deepcopy(list(R[app]["cfs"].values()))
            msg = lambda fails: [f for f in fails if "match the x265 title" in f]
            self.assertEqual(msg(T.invariants(M, app, R[app], cfs, [])), [], app)
            web = next(c for c in cfs if c["name"] == T.X264_WEB_LIFT_CF)
            web["specifications"] = [sp for sp in web["specifications"] if sp["name"] not in ("Not x265", "x264")]
            got = msg(T.invariants(M, app, R[app], cfs, []))
            self.assertTrue(any(T.X264_WEB_LIFT_CF in f for f in got), (app, got))


class PageWords(unittest.TestCase):
    """the page names the new score keys and the file_marker feature in words, and the Large x264 level by its 1.0.9
    meaning (files you own)"""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, HERE)
        import service
        cls.S = service

    def test_new_score_keys_have_words_and_a_group(self):
        S = self.S
        keys = ("x264_size_small", "x264_size_sweet", "x264_size_big", "unknown_x264_lift", "x264_size_too_big",
                "x264_size_pack", "unknown_x264_web_lift", "unknown_x264_webrip_lift", "x264_size_far_too_big",
                "x264_kept_edition_repack")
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
        self.assertIn("x264 Bluray size: too big · -30", grp)
        self.assertIn("x264 Bluray season pack, 15 to 144 GiB · 90", grp)
        self.assertIn("x264 WEB-DL, other group (release) · 1,000", grp)
        self.assertIn("x264 WEBRip, other group (release) · 900", grp)
        self.assertIn("x264 Bluray size: far too big · -60", grp)
        self.assertIn("x264 file you own: less for a repack with an edition · -40", grp)
        self.assertEqual(S.score_key_word("large264"), "Large x264 file you own (other group)")

    def test_file_marker_feature_in_words(self):
        w = " ".join(self.S.managed_features_words("radarr", {"app": "radarr"}, {"file_marker": True}))
        self.assertIn("the file marker (needed for the x264 size rules: it tells a file you own from a release so "
                      "your files keep their score and releases rank by size)", w)
        self.assertNotIn("file marker,", w)

    def test_large_level_is_files_you_own(self):
        self.assertEqual(self.S.LARGE264_LEVEL_NAME, "Large x264 files (a size rule)")
        self.assertNotIn("releases", self.S.LARGE264_LEVEL_NAME)


if __name__ == "__main__":
    unittest.main()
