"""score_overrides: unknown keys stop the config from loading (never ignored without a word), and the
ladder's promises hold on the scores a tiered library carries (verify and the page's score staging both check them).
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_changes as CH  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")


class Base(unittest.TestCase):
    def setUp(self):
        with open(CONFIG) as fh:
            self.base = json.load(fh)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def model(self, edit):
        c = copy.deepcopy(self.base)
        edit(c)
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, overlay_path=OVERLAY)

    def overridden(self, inst, ov):
        def edit(c):
            c["instances"][inst]["score_overrides"] = ov
        return self.model(edit)

    def promise_fails(self, inst, ov):
        m = self.overridden(inst, ov)
        return T.tiered_score_invariants(m, inst, T.Builder(m, inst).build())


class UnknownKeysStopTheLoad(Base):
    def test_a_format_name_on_a_tiered_library(self):
        """docs/FAQ.md shows a key that works: a format name on a tiered library would be refused"""
        with self.assertRaises(T.Abort) as cm:
            self.overridden("radarr", {"x265 Tier 6 (Tigole, DarQ, LSt, HONE)": 3000})
        msg = str(cm.exception)
        self.assertIn("not format names", msg)
        self.assertIn("tigole", msg)                     # the keys that work are listed

    def test_a_typo(self):
        with self.assertRaises(T.Abort) as cm:
            self.overridden("radarr", {"tigol": 3000})
        self.assertIn("['tigol']", str(cm.exception))

    def test_keys_an_override_cannot_move(self):
        for k, hint in (("hevc_webdl_untouched", "decisions.hevc_webdl_untouched.score"),
                        ("x265br_radarr", '"x265br"')):
            with self.assertRaises(T.Abort) as cm:
                self.overridden("radarr", {k: 1})
            self.assertIn(hint, str(cm.exception), k)

    def test_score_keys_load_and_take_effect(self):
        m = self.overridden("radarr", {"tigole": 3000, "x265br": 120, "_why": "a note"})
        R = T.Builder(m, "radarr").build()
        self.assertEqual(R["scores"][R["tier_cf"]["tigole"]], 3000)
        self.assertEqual(R["scores"]["x265 Bluray source"], 120)

    def test_values_must_be_whole_numbers(self):
        for v in ("3000", 2.5, True):
            with self.assertRaises(T.Abort, msg=repr(v)):
                self.overridden("radarr", {"tigole": v})

    def test_addon_takes_guard_keys_and_pack_format_names(self):
        pk = "radarr-uhd"
        self.base["instances"][pk] = {"app": "radarr", "mode": "addon", "pack": "uhd", "url": "http://radarr-uhd",
                                      "api_key_env": "RADARR_UHD_KEY"}
        fmt = T.pack_formats(T.Model(config_path=CONFIG, overlay_path=OVERLAY).d, "uhd", "radarr")[0][0]
        m = self.overridden(pk, {"foreign_block": -9000, fmt: 7})
        R = T.Builder(m, pk).build()
        self.assertEqual(R["scores"][fmt], 7)
        self.assertEqual(R["scores"]["Foreign dub (RU/UA)"], -9000)
        with self.assertRaises(T.Abort) as cm:                 # a guard's format name, or a tiered score key
            self.overridden(pk, {"Foreign dub (RU/UA)": 0})
        self.assertIn("language-guard score keys", str(cm.exception))
        with self.assertRaises(T.Abort):
            self.overridden(pk, {"tigole": 3000})

    def test_a_ladder_library_sets_scores_not_overrides(self):
        lad = next(n for n, c in self.base["instances"].items() if c.get("mode") == "ladder")
        with self.assertRaises(T.Abort) as cm:
            self.overridden(lad, {"prof": 500})
        self.assertIn('"scores"', str(cm.exception))

        def bad_scores(c):
            c["instances"][lad]["scores"] = {"nope": 1}
        with self.assertRaises(T.Abort):
            self.model(bad_scores)

    def test_the_shipped_configs_load(self):
        for path in (CONFIG, os.path.join(ROOT, "config", "instances.example.json")):
            T.Model(config_path=path, overlay_path=OVERLAY)


class LadderPromises(Base):
    def test_the_shipped_scores_keep_every_promise(self):
        m = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        for n, c in m.c["instances"].items():
            if c["mode"] == "tiered":
                self.assertEqual(T.tiered_score_invariants(m, n, T.Builder(m, n).build()), [], n)

    def test_a_block_stays_a_block(self):
        for k in ("lq", "hdr_block"):
            fails = self.promise_fails("radarr", {k: -500 if k == "lq" else -900})
            self.assertTrue(any(f"'{k}'" in f and "no longer blocks" in f for f in fails), fails)
        self.assertEqual(self.promise_fails("radarr", {"lq": -9000}), [])     # still far below the floor

    def test_no_x264_format_reaches_tier_6(self):
        for k, cf in (("large264", "Large x264 (other group)"), ("t1", "x264 Tier 1")):
            fails = self.promise_fails("radarr", {k: 2750})
            self.assertTrue(any(f"'{cf}'" in f for f in fails), (k, fails))

    def test_tie_breakers_stay_small(self):
        fails = self.promise_fails("radarr", {"repack": 600})
        self.assertTrue(any("bonus stack" in f for f in fails), fails)
        fails = self.promise_fails("sonarr", {"streaming_top": 400})
        self.assertTrue(any("'streaming_top'" in f and "re-download" in f for f in fails), fails)
        self.assertEqual(self.promise_fails("radarr", {"edition": 60}), [])

    def test_an_owner_who_moves_tiers_on_purpose(self):
        """a library with its own tier steps (the family example: compact above x264) is the owner's call"""
        self.assertEqual(self.promise_fails("radarr", {"compact": 2000, "compact2": 1800, "t1": 1400, "t2": 1050,
                                                       "t3": 700}), [])

    def test_verify_runs_them(self):
        m = self.overridden("radarr", {"lq": -500})
        R = T.Builder(m, "radarr").build()
        prof = [{"id": 1, "name": "HD-1080p", "formatItems": [{"name": n, "score": s} for n, s in R["scores"].items()],
                 **R["thresholds"], "upgradeAllowed": True, "items": [], "cutoff": 1}]
        self.assertTrue(any("no longer blocks" in f for f in T.invariants(m, "radarr", R, list(R["cfs"].values()), prof)))


class PageStaging(CH.Base):
    def test_a_score_that_breaks_the_ladder_is_refused(self):
        for key, v in (("lq", "-500"), ("t1", "2800"), ("repack", "600")):
            with self.assertRaises(ValueError, msg=key) as cm:
                self.svc.stage({"kind": "score", "instance": "radarr", "key": key, "value": v})
            self.assertIn("breaks a scoring rule", str(cm.exception))
        self.assertEqual(self.svc.pending_edits(), [])
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "lq", "value": "-9000"})   # still a block
        self.assertEqual(len(self.svc.pending_edits()), 1)

    def test_only_keys_an_override_can_move_are_offered(self):
        keys = self.svc.change_choices()["libraries"]["radarr"]
        self.assertIn("tigole", keys)
        for k in ("hevc_webdl_untouched", "x265br_radarr", "hone_bluray"):
            self.assertNotIn(k, keys)


if __name__ == "__main__":
    unittest.main()
