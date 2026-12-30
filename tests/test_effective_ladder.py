"""1.1.1: the ladder's checks read each library's effective scores (its score_overrides and rank places), not the
shipped ranks; MeGusta and the compact ranks are in them; and Efficient follows the library's own Tier 7 instead of
a fixed 2200, never pulling a rank the library scores higher back down.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402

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
            json.dump(dict(c, state_dir=os.path.join(self.tmp, "state")), fh)      # never ~/arrtool-state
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


SMALLEST = {"compact": 5200, "compact2": 5200, "megusta": 4700, "mid": 4200, "midweb": 4200, "trusted265": 4200,
            "tigole": 3700, "qxr": 3200, "taoe": 2700, "sartre": 2700, "sev": 2700, "prof": 2700, "t1": 700, "t2": 650,
            "t3": 600}                                      # small files first: another order that does make sense


def smallest_files():
    with open(os.path.join(ROOT, "config", "examples", "smallest-files.json"), encoding="utf-8") as fh:
        return json.load(fh)


SMALLEST_KEYS = ("score_overrides", "large264", "thresholds")      # the ranking; the rest is the example library itself


class SmallestFiles(Base):
    """1.2.5: config/examples/smallest-files.json, the "Smallest files" ranking, on made-up names in both apps"""
    ORDER = [("Vyndros", 5200), ("HODL", 5200), ("MeGusta", 4700), ("dkore", 4200), ("Tigole", 3700), ("Ghost", 3200),
             ("TAoE", 2700), ("SEV", 2700), ("Prof", 2700), ("PSA", 1000), ("RARBG", 1000), ("iVy", 1000), ("Pahe", 1000)]

    def lib(self, app, key="instances"):
        ex = smallest_files()
        block = ex["instances"][app] if key == "instances" else ex[key]["instances"][app]
        return self.inst(app, **{k: v for k, v in block.items() if k in SMALLEST_KEYS + ("styles",)})

    def score(self, m, app, group, codec="x265", gib=3.0, profile="1080p"):
        b = T.Builder(m, app)
        R = b.build()
        name = ("Made.Up.Show.S01E01" if app == "sonarr" else "Made.Up.Movie.2019") + f".1080p.BluRay.{codec}-{group}"
        got = T.evaluate(list(R["cfs"].values()), name, app, group=group, resolution=1080, size_gib=gib, release_type=1,
                         filename=name + ".mkv")
        return T._whatif_score(b, R, got, profile), R

    def test_the_order_in_both_apps(self):
        for app in ("radarr", "sonarr"):
            m, rows = self.lib(app), []
            for g, want in self.ORDER:
                if app == "radarr" and g == "MeGusta":
                    continue
                s, R = self.score(m, app, g)
                self.assertTrue(want - 100 < s < want + 300, (app, g, s))
                rows.append(s)
            self.assertTrue(all(a > b - 200 for a, b in zip(rows, rows[1:])), rows)
            for g in ("CtrlHD", "DON"):                      # a good x264 group is under every x265 one
                self.assertLess(self.score(m, app, g, codec="x264", gib=9.0)[0], min(rows))

    def test_no_last_resort_release_replaces_a_ranked_x264_file(self):
        """the owner's decision of 2026-12-27: only x265 of the short list may; YTS, CHD, WiKi and the rest stay last, x265 too"""
        for app in ("radarr", "sonarr"):
            m = self.lib(app)
            d, step = m.d, 100
            file = min(self.score(m, app, g, codec="x264", gib=6.0)[0] for g in ("CtrlHD", "DON"))
            cfs = T.Builder(m, app).build()
            ready = T.prepare_cfs(list(cfs["cfs"].values()))

            def pts(group, codec):
                name = ("Made.Up.Show.S01E01" if app == "sonarr" else "Made.Up.Movie.2019") + f".1080p.BluRay.{codec}-{group}"
                return sum(cfs["scores"][n] for n in T.evaluate(ready, name, app, group=group, resolution=1080, size_gib=6.0,
                                                               release_type=1))
            self.assertEqual(sorted(d["small265_groups"]), ["PSA", "Pahe", "RARBG", "iVy"])
            for g in d["lq_soft"]:
                self.assertLess(pts(g, "x264"), file + step, (app, g))
                (self.assertGreaterEqual if g in d["small265_groups"] else self.assertLess)(pts(g, "x265"), file + step, (app, g))

    def test_the_short_list_is_built_for_this_order_only(self):
        for app in ("radarr", "sonarr"):
            for key, there in (("instances", True), ("_for_single_titles", False)):
                self.assertIs(T.SMALL265_CF in T.Builder(self.lib(app, key), app).build()["cfs"], there, (app, key))
            self.assertNotIn(T.SMALL265_CF, T.Builder(self.model(), app).build()["cfs"])
            # nothing for them on the Lossless copy either: there no small x265 file replaces a good x264 one
            b = T.Builder(self.lib(app), app)
            R = b.build()
            name = ("Made.Up.Show.S01E01" if app == "sonarr" else "Made.Up.Movie.2019") + ".1080p.BluRay.%s-%s"
            pts = lambda g, codec, sc: sum(sc[n] for n in T.evaluate(list(R["cfs"].values()), name % (codec, g), app,  # noqa: E731
                                                                     group=g, resolution=1080, size_gib=6.0, release_type=1))
            copy_ = dict(R["scores"], **b.variant_scores(R, "Lossless")[0])
            for g in b.d["small265_groups"]:
                self.assertGreater(pts(g, "x265", R["scores"]), pts("CtrlHD", "x264", R["scores"]), (app, g))
                self.assertLess(pts(g, "x265", copy_), pts("CtrlHD", "x264", copy_), (app, g))
            self.assertNotIn(T.SMALL265_CF, T.Builder(self.model(), app).variant_scores(T.Builder(self.model(), app).build(), "Lossless")[0])
            m = self.lib(app)                            # a group its owner blocks or ranks has that score alone
            m.d["lq_soft"] = [g for g in m.d["lq_soft"] if g != "PSA"]
            self.assertNotIn("PSA", [s["name"] for s in T.Builder(m, app).build()["cfs"][T.SMALL265_CF]["specifications"]])

    def test_an_old_x265_file_is_never_a_target(self):
        for app in ("radarr", "sonarr"):
            for key in ("instances", "_for_single_titles"):
                m = self.lib(app, key)
                prof = "1080p" if key == "instances" else "1080p" + T.SEP + "Smallest"
                s, R = self.score(m, app, "LEGACY265", profile=prof)
                b = T.Builder(m, app)
                stop = T.upgrades_stop_at(b, R, prof)
                self.assertEqual(stop, 5200 if app == "radarr" else 4700, (app, key))
                self.assertGreaterEqual(s, stop, (app, key))
                sc = R["scores"]                         # nor with every small penalty a file can carry at once
                down = sum(min(sc.get(c, 0), 0) for c in ("Audio stereo only", "Obfuscated re-post (last resort)",
                                                          "Streaming service: Hulu (penalty)"))
                self.assertLess(down, -200)
                self.assertGreaterEqual(sc["Legacy import x265"] + down, stop, (app, key))

    def test_which_old_x265_files_are_not_left_alone(self):
        """what docs/tiers.md and Settings say: a LEGACY265 file whose name says AI upscale is under the stop, and a file
        that names a group no rank lists scores next to nothing, as in the shipped ranking"""
        for app in ("radarr", "sonarr"):
            m = self.lib(app)
            b = T.Builder(m, app)
            R = b.build()
            stop, cfs = T.upgrades_stop_at(b, R, "1080p"), list(R["cfs"].values())

            def pts(name, group):
                return T._whatif_score(b, R, T.evaluate(cfs, name, app, group=group, resolution=1080, size_gib=3.0, release_type=1,
                                                        filename=name + ".mkv"), "1080p")
            self.assertGreaterEqual(pts("Made.Up.2019.S01E01.1080p.BluRay.x265", "LEGACY265"), stop)
            self.assertLess(pts("Made.Up.2019.S01E01.1080p.AI.Upscale.BluRay.x265", "LEGACY265"), stop)
            self.assertLess(pts("Made.Up.2019.S01E01.1080p.BluRay.x265-Nobody", "Nobody"), 300)

    def test_no_failure_and_no_note(self):
        for app in ("radarr", "sonarr"):
            for key in ("instances", "_for_single_titles"):
                m = self.lib(app, key)
                R = T.Builder(m, app).build()
                self.assertEqual(T.tiered_score_invariants(m, app, R), [], (app, key))
                n = T.rank_notes(m, app, R)
                if (app, key) == ("radarr", "instances"):       # S14-6: its Lossless copy keeps this library's until score
                    self.assertEqual(len(n), 1, n)
                    self.assertTrue(n[0].startswith("radarr: copy Lossless: upgrades stop at 5,200 points. The best made-up"), n)
                    self.assertIn("upgrades never stop at a rank", n[0])
                    continue
                self.assertEqual(n, [], (app, key))

    def test_a_style_leaves_every_other_title_as_it_was(self):
        for app in ("radarr", "sonarr"):
            m0, m1 = self.model(), None
            R0 = T.Builder(m0, app).build()
            m1 = self.lib(app, "_for_single_titles")
            R1 = T.Builder(m1, app).build()
            self.assertEqual((R0["scores"], R0["thresholds"], R0["cfs"]), (R1["scores"], R1["thresholds"], R1["cfs"]))


class RankNotes(Base):
    """1.2.5: rank_notes, what makes no sense in a ranking, measured on made-up releases. Notes, never failures"""
    def notes(self, m, lib):
        return T.rank_notes(m, lib, T.Builder(T.library_model(m, lib), lib).build())

    def fails(self, m, lib):
        return T.tiered_score_invariants(m, lib, T.Builder(T.library_model(m, lib), lib).build())

    def one(self, lib, *words, **kw):
        """the notes with these settings, of which exactly one says all the words; none of them is a failure"""
        m = self.inst(lib, **kw)
        n = self.notes(m, lib)
        self.assertEqual(len([x for x in n if all(w in x for w in words)]), 1, n)
        self.assertEqual(self.fails(m, lib), [])
        return n

    def test_the_shipped_ranking_has_none(self):
        m = self.model()
        for lib in ("radarr", "sonarr", "sonarr-kids"):
            self.assertEqual(self.notes(m, lib), [], lib)
        for lib in ("sonarr-4k", "sonarr-cartoons", "radarr-4k"):            # their own checks, or none
            self.assertEqual(T.rank_notes(m, lib, T.Builder(m, lib).build()), [], lib)

    def test_the_examples(self):
        """each example gives none, or one that is true of it: its compact ranks sit 200 under Tier 7 on purpose, and
        Best Only's until score is over every release"""
        want = {"rank-places": {"sonarr-reality": 0}, "styles": {"sonarr": 1}, "extra-libraries": {"radarr-family": 2}}
        for f, libs in want.items():
            with open(os.path.join(ROOT, "config", "examples", f + ".json")) as fh:
                ex = {k: {a: b for a, b in v.items() if not a.startswith("_")} for k, v in json.load(fh)["instances"].items()}
            m = self.model(lambda c: [c["instances"].setdefault(k, {}).update(v) for k, v in ex.items()])
            for lib, k in libs.items():
                n = self.notes(m, lib)
                self.assertEqual(len(n), k, n)
                if lib == "sonarr":
                    self.assertTrue(n[0].startswith("sonarr: style Best Only: upgrades stop at 5,600 points. The best made-up"), n)
                if lib == "radarr-family":
                    self.assertTrue(all("ranks above" in x for x in n), n)

    def test_a_ranking_the_other_way_round_has_none(self):
        for lib in ("radarr", "sonarr"):
            ov = {k: v for k, v in SMALLEST.items() if lib == "sonarr" or k != "megusta"}
            until = {"cutoffFormatScore": 4700 if lib == "sonarr" else 4200}
            n = self.notes(self.inst(lib, score_overrides=ov, large264=False, thresholds=until), lib)
            if lib == "radarr":                      # S14-6: its Lossless copy scores fewer ranks, and the until score isn't its own
                self.assertTrue(n.pop(0).startswith("radarr: copy Lossless: upgrades stop at 4,200 points"))
            self.assertEqual(n, [])
            n = self.notes(self.inst(lib, score_overrides=dict(ov, t1=3650), large264=False, thresholds=until), lib)
            self.assertTrue(any("(x264 Tier 1, " in x and "ranks above" in x for x in n), n)

    def test_bonuses_that_lift_a_lower_rank_over_a_higher_one(self):
        for lib in ("radarr", "sonarr"):
            n = self.one(lib, "x264-", "(x264 Tier 1, 2,979 points) ranks above", "x265-Tigole'", "2,700)",
                         score_overrides={"t1": 2650})
            self.assertEqual(len(n), 1, n)

    def test_a_rank_half_under_the_until_score(self):
        for lib, until, qxr in (("radarr", 4100, 3950), ("sonarr", 3700, 3550)):
            n = self.one(lib, f"upgrades stop at {until:,} points", f"(x265 QxR) has {qxr:,}", score_overrides={"qxr": qxr})
            self.assertEqual(len(n), 1, n)

    def test_an_until_score_no_release_reaches(self):
        self.one("sonarr", "upgrades stop at 9,000 points. The best made-up release, ", "upgrades never stop at a rank", thresholds={"cutoffFormatScore": 9000})

    def test_never_stops_only_where_no_bonus_gets_there(self):
        """a season pack's bonus and an own format's points are on no made-up release: with them a release can get there"""
        plus = [{"name": "Atmos", "score": 40, "specifications": [T.spec("a", "ReleaseTitleSpecification", "Atmos")]}]
        for lib, until, kw in (("sonarr", 5500, {}), ("sonarr", 5580, {"custom_formats": plus})):
            th = {"cutoffFormatScore": until}
            n = self.one(lib, f"upgrades stop at {until:,} points", "only bonuses it doesn't have", thresholds=th, **kw)
            self.assertFalse([x for x in n if "never stop" in x], n)
        self.one("sonarr", "upgrades stop at 5,580 points", "never stop at a rank", thresholds={"cutoffFormatScore": 5580})

    def test_an_own_format_is_never_matched(self):
        """a slow pattern of the owner's would keep verify from ending: evaluate gets none of their formats. The notes say it"""
        slow = [{"name": "Slow", "score": 5, "specifications": [T.spec("a", "ReleaseTitleSpecification", r"^(\w+[. ]?)+$")]}]
        m, seen, real = self.inst("sonarr", custom_formats=slow, thresholds={"cutoffFormatScore": 9000}), set(), T.prepare_cfs

        def prepare(cfs):
            cfs = list(cfs)
            seen.update(c["name"] for c in cfs)
            return real([c for c in cfs if c["name"] != "Slow"])
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(R["user_cfs"], ["Slow"])
        with mock.patch.object(T, "prepare_cfs", prepare):
            n = T.rank_note_lines(m, "sonarr", R)
        self.assertIn("x265 QxR", seen)
        self.assertNotIn("Slow", seen)
        self.assertEqual(len(n), 2, n)
        self.assertIn("leave out your own formats", n[1])
        self.assertEqual(len(T.rank_note_lines(m, "sonarr", R)), 2)            # and with the slow pattern itself, it ends

    def test_what_is_no_rank_is_looked_at_too(self):
        """1.3.0 (S14-6): a last-resort group or a re-post over a rank, an old file under every rank"""
        for lib in ("radarr", "sonarr"):
            n = self.one(lib, "(a last-resort group, ", "ranks above", "(x265 ", score_overrides={"lq_soft": 4500})
            self.assertFalse([x for x in n if "last-resort" not in x], n)
            n = self.one(lib, "x265-UTR' (a re-post, 6,", "ranks above", "(x265 Prof, ", score_overrides={"fallback": 6000})
            self.assertEqual(len(n), 1, n)
            for label, pts in (("LEGACY265", 100), ("LEGACY264", 175)):
                n = self.one(lib, f"an old file that has the label {label} ({pts} points) is replaced by any rank, the lowest one too",
                             score_overrides={label.lower(): 100})
                self.assertEqual(len(n), 1, n)
        # an odd score that lifts nothing over a rank is no note, and neither is a rank a Lossless copy leaves out
        self.assertEqual(self.notes(self.inst("radarr", score_overrides={"lq_soft": 50}), "radarr"), [])

    def test_the_efficient_and_lossless_copies_are_looked_at(self):
        """1.3.0 (S14-6): a stop above every release of a copy that Standard's best rank does reach"""
        def copies(c):
            c["instances"]["radarr"]["features"]["variants"] = ["Keep", "Efficient", "Lossless"]
        self.assertEqual(self.notes(self.model(copies), "radarr"), [])
        m = self.inst("radarr", score_overrides={k: v for k, v in SMALLEST.items() if k != "megusta"}, thresholds={"cutoffFormatScore": 5200})
        self.assertTrue(any(x.startswith("radarr: copy Lossless: upgrades stop at 5,200") for x in self.notes(m, "radarr")))
        real = T.Builder.variant_scores

        def odd(b, R, v):
            sc, th, f = real(b, R, v)
            return dict(sc, **({"x264 Tier 1": 2650} if v == "Efficient" else {})), th, f
        with mock.patch.object(T.Builder, "variant_scores", odd):
            n = self.notes(self.model(copies), "radarr")
        self.assertTrue(n and all(x.startswith("radarr: copy Efficient: ") for x in n), n)

    def test_a_step_too_small_to_replace(self):
        """the minimum upgrade step at 400: x264 Tier 1 is over the compact ranks by more, Tier 7 over x264 by less"""
        n = self.notes(self.inst("sonarr", thresholds={"minUpgradeFormatScore": 450}), "sonarr")
        self.assertTrue(any("doesn't replace the file" in x and "450 points more" in x for x in n), n)

    def test_a_small_bonus_that_replaces_a_file_by_itself(self):
        """a step of 20: under each bonus. The check on the shipped step doesn't look at these"""
        n = self.notes(self.inst("sonarr", thresholds={"minUpgradeFormatScore": 20}), "sonarr")
        self.assertTrue(any("for the edition alone: x265 QxR" in x for x in n), n)
        self.assertTrue(any("for the streaming service alone: x265 QxR" in x for x in n), n)

    def test_two_releases_of_one_rank(self):
        own = [{"name": "Mine", "score": 150, "specifications": [
            T.spec("g", "ReleaseGroupSpecification", "^(DarQ)$", required=True)]}]
        m = self.inst("sonarr")
        R = T.Builder(m, "sonarr").build()
        R["cfs"]["Mine"], R["scores"]["Mine"] = {"name": "Mine", "specifications": own[0]["specifications"]}, 150
        n = T.rank_notes(m, "sonarr", R)
        self.assertEqual([x for x in n if "Tier 6" not in x], [], n)
        self.assertTrue(any("x265-DarQ' (2,950 points) replaces the file" in x and "both have one rank: x265 Tier 6" in x for x in n), n)

    def test_a_group_in_two_ranks_and_a_blocked_one(self):
        m = self.model()
        R = T.Builder(m, "sonarr").build()
        block = {"name": "Mine (block)", "specifications": [T.spec("g", "ReleaseGroupSpecification", "^(SEV)$", required=True)]}
        both = {"name": "x265 Prof", "specifications": [T.spec("g", "ReleaseGroupSpecification", "^(Prof|dkore)$", required=True)]}
        R["cfs"].update({"Mine (block)": block, "x265 Prof": both})
        R["scores"]["Mine (block)"] = -10000
        n = T.rank_notes(m, "sonarr", R)
        self.assertEqual(len([x for x in n if "x265-SEV' has the rank x265 SEV (4,700) but 'Mine (block)' (-10,000) blocks it" in x]), 1, n)
        self.assertEqual(len([x for x in n if "x265-dkore'" in x and "a release should have one rank" in x]), 1, n)

    def test_a_block_the_best_release_gets_past(self):
        m = self.model()
        R = T.Builder(m, "sonarr").build()
        R["thresholds"] = dict(R["thresholds"], minFormatScore=-20000)
        n = T.rank_notes(m, "sonarr", R)
        self.assertTrue(any("doesn't stop 'Made.Up.Show" in x and "over the minimum of -20,000" in x for x in n), n)

    def test_the_failures_of_before_still_fail(self):
        self.assertTrue(any("is not below" in f for f in self.fails(self.inst("sonarr", score_overrides={"t1": 3650}), "sonarr")))
        self.assertTrue(any("no longer blocks" in f for f in self.fails(self.inst("sonarr", score_overrides={"lq": -10}), "sonarr")))

    def test_what_one_library_matched_serves_only_the_same_formats(self):
        """the check hands one store to every library: a library with a moved group must not read another one's answers"""
        m, hits = self.model(), {}
        own = {"name": "x265 Prof", "specifications": [T.spec("g", "ReleaseGroupSpecification", "^(Prof|dkore)$", required=True)]}
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(T.rank_notes(m, "sonarr", R, hits), [])
        with mock.patch.object(T, "evaluate", side_effect=AssertionError("matched again")):
            self.assertEqual(T.rank_notes(m, "sonarr", R, hits), [])
        R2 = dict(R, cfs=dict(R["cfs"], **{"x265 Prof": own}))
        alone = T.rank_notes(m, "sonarr", R2)
        self.assertTrue(alone)
        self.assertEqual(T.rank_notes(m, "sonarr", R2, hits), alone)

    def test_no_more_lines_than_the_limit_and_never_an_error(self):
        m = self.model()
        with mock.patch.object(T, "rank_notes", lambda *a: [f"sonarr: {i}" for i in range(9)]):
            n = T.rank_note_lines(m, "sonarr", {})
        self.assertEqual((len(n), n[-1]), (7, "sonarr: 3 more notes about the order of the ranks"))
        with mock.patch.object(T, "rank_notes", side_effect=KeyError("x")):
            self.assertEqual(T.rank_note_lines(m, "sonarr", {}),
                             ["sonarr: the order of the ranks could not be looked at (KeyError)"])


class RankNotesInVerify(RV.Base):
    def test_a_note_changes_nothing_else(self):
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        vp = os.path.join(self.model.state_dir, "verified.json")

        def check(notes):
            if os.path.exists(vp):
                os.remove(vp)
            with mock.patch.object(T, "rank_notes", lambda *a: notes):
                rc, out = self.run_cmd(T.cmd_verify)
            with open(vp) as fh:
                v = json.load(fh)
            return rc, out, {k: x for k, x in v.items() if k not in ("at", "ts", "time", "when")}
        rc, plain, v = check([])
        rc2, out, v2 = check(["radarr: a made-up note"])
        self.assertEqual((rc, rc2), (0, 0), out)
        self.assertEqual(v, v2)
        self.assertIn("  note  radarr: a made-up note\n", out)
        self.assertEqual([x for x in out.splitlines() if "made-up note" not in x], plain.splitlines())


if __name__ == "__main__":
    unittest.main()
