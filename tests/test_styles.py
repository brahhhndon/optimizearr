"""1.1.1 (backlog 41): the owner's own styles. A style is a profile copy ("1080p · Cartoons") beside Keep, Efficient
and Lossless, built from Standard or Efficient with its own rank places, scores and until score, its titles listed
in overlay.json under its name (the lists only add). The config check, the scores, plan → apply → verify, the
ladder's checks per style and the demotion gate.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")
EXAMPLE = os.path.join(ROOT, "config", "examples", "styles.json")
CARTOONS = {"from": "Efficient", "places": {"megusta": "top"}}
MEGUSTA, COMPACT = "x265 MeGusta", "x265 Tier 8 compact (Edge2020, Vyndros)"


def with_styles(tmp, styles, inst="sonarr", extra=None):
    with open(CONFIG) as fh:
        c = json.load(fh)
    c["instances"][inst]["styles"] = styles
    if extra:
        c["instances"][inst].update(extra)
    p = os.path.join(tmp, "instances.json")
    with open(p, "w") as fh:
        json.dump(c, fh)
    return p


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def model(self, styles, inst="sonarr", extra=None):
        return T.Model(config_path=with_styles(self.tmp, styles, inst, extra), overlay_path=OVERLAY)


class Scores(Tmp):
    def test_from_efficient_with_megusta_on_top(self):
        m = self.model({"Cartoons": CARTOONS})
        b = T.Builder(m, "sonarr")
        R = b.build()
        self.assertEqual(R["styles"], ["Cartoons"])
        self.assertIn("Cartoons", R["variants"])
        sc, th, fl = b.variant_scores(R, "Cartoons")
        self.assertEqual(sc[MEGUSTA], 5700)                 # over Prof (5200) by the gap, over the until score
        self.assertEqual(sc[COMPACT], 2200)                 # Efficient's settle line for the rest
        self.assertEqual(sc["AI upscale"], -10000)          # Efficient's refusals come along
        self.assertEqual(th["cutoffFormatScore"], 2200)
        self.assertEqual(fl, {})
        self.assertEqual(R["scores"][MEGUSTA], 650)         # the library's own ladder is untouched

    def test_from_standard_with_scores_and_until(self):
        m = self.model({"Big Files": {"scores": {"compact": 1600}, "until": 5600}})
        b = T.Builder(m, "sonarr")
        R = b.build()
        sc, th, _ = b.variant_scores(R, "Big Files")
        self.assertEqual(sc, {COMPACT: 1600})
        self.assertEqual(th, {"cutoffFormatScore": 5600})
        self.assertEqual(T.variant_of("1080p" + T.SEP + "Big Files"), "Big Files")
        self.assertEqual(T.base_of("1080p" + T.SEP + "Big Files"), "1080p")

    def test_efficient_style_own_scores_win_and_own_until(self):
        m = self.model({"Lean": {"from": "Efficient", "scores": {"compact": 1000}, "until": 1500}})
        b = T.Builder(m, "sonarr")
        sc, th, _ = b.variant_scores(b.build(), "Lean")
        self.assertEqual(sc[COMPACT], 1000)                 # the style's own score, not Efficient's 2200
        self.assertEqual(sc[MEGUSTA], 2200)
        self.assertEqual(th["cutoffFormatScore"], 1500)

    def test_another_librarys_style_scores_as_the_base(self):
        m = self.model({"Cartoons": CARTOONS})
        b = T.Builder(m, "sonarr-kids")
        self.assertEqual(b.variant_scores(b.build(), "Cartoons"), ({}, {}, {}))

    def test_the_ladder_checks_run_per_style(self):
        m = self.model({"Cartoons": CARTOONS})
        self.assertEqual(T.tiered_score_invariants(m, "sonarr", T.Builder(m, "sonarr").build()), [])
        # a style whose x264 tier reaches Tier 6 breaks a promise the library's own ladder keeps
        m = self.model({"Bad": {"scores": {"t1": 2800}}})
        fails = T.tiered_score_invariants(m, "sonarr", T.Builder(m, "sonarr").build())
        self.assertTrue(any(f.startswith("sonarr: style Bad: ") and "x264 Tier 1" in f for f in fails), fails)


class ConfigCheck(Tmp):
    def bad(self, styles, want, inst="sonarr"):
        with self.assertRaisesRegex(T.Abort, want):
            self.model(styles, inst)

    def test_refusals(self):
        self.bad([], "styles must be")
        self.bad({"Keep": {"until": 2000}}, "not Keep, Efficient")
        self.bad({"standard": {"until": 2000}}, "starting with a capital")
        self.bad({"Two  Spaces": {"until": 2000}}, "starting with a capital")
        self.bad({"X" * 17: {"until": 2000}}, "starting with a capital")
        self.bad({"A": {"from": "Keep", "until": 2000}}, '"from" must be')
        self.bad({"A": {"until": True}}, "until must be a whole number")
        self.bad({"A": {"until": 20000}}, "until must be a whole number")
        self.bad({"A": {"scores": {"repack": 5}}}, "not a rank of this library")
        self.bad({"A": {"scores": {"legacyreplace": 5}}}, "not a rank of this library")
        self.bad({"A": {"scores": {"compact": "high"}}}, "must be a whole number")
        self.bad({"A": {"places": {"megusta": "middle"}}}, 'must be "top", "with:<rank>" or "slot:<rank>"')
        self.bad({"A": {"places": {"megusta": "top"}, "scores": {"megusta": 100}}}, "both places and scores")
        self.bad({"A": {"from": "Efficient"}}, "changes nothing")
        self.bad({"A": {"color": 1, "until": 2000}}, "unknown keys")
        self.bad({"S%d" % i: {"until": 2000} for i in range(9)}, "at most 8")
        self.bad({"A": {"until": 2000}}, "need a Managed", inst="radarr-4k")

    def test_known_key_and_schema(self):
        self.assertIn("styles", T.KNOWN_INSTANCE_KEYS)
        with open(os.path.join(ROOT, "config", "schema", "instances.schema.json")) as fh:
            self.assertIn('"styles"', fh.read())

    def test_the_example_loads(self):
        with open(EXAMPLE) as fh:
            ex = json.load(fh)
        for inst, block in ex["instances"].items():
            m = self.model(block["styles"])
            b = T.Builder(m, "sonarr")
            R = b.build()
            for st in block["styles"]:
                self.assertIn(st, R["styles"])
            self.assertEqual(T.tiered_score_invariants(m, "sonarr", R), [])
        with open(os.path.join(ROOT, "config", "examples", "styles.overlay.json")) as fh:
            ov = json.load(fh)
        self.assertEqual(set(ov["instances"]["sonarr"]["variants"]), set(ex["instances"]["sonarr"]["styles"]))


class PlanApplyVerify(unittest.TestCase):
    """the integration fixture (test_integration) with a Cartoons style on Sonarr and one show listed in it"""
    setUp = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def use(self, styles, listed):
        p = with_styles(self.tmp, styles)
        I.wjson(self.overlay, {"schema": 1, "instances": {"sonarr": {"variants": {
            "Keep": [{"title": "Example Keep Show", "year": 2002, "tvdbId": None}],
            "Efficient": [{"title": "Silo", "year": 2023, "tvdbId": None}],
            "Cartoons": [{"title": t, "year": y, "tvdbId": None} for t, y in listed]}}}})
        sd = self.model.state_dir
        self.model = T.Model(config_path=p, overlay_path=self.overlay)
        self.model.state_dir = sd

    def plan(self):
        rc, out = self.run_cmd(T.cmd_plan, only=["sonarr"])
        self.assertEqual(rc, 0, out)
        path = out.split("plan file: ")[1].split()[0]
        with open(path) as fh:
            return path, json.load(fh), out

    def test_a_listed_show_moves_into_its_style_and_verify_holds_it(self):
        self.use({"Cartoons": CARTOONS}, [("Example Sitcom", 1999)])
        path, plan, out = self.plan()
        ops = plan["instances"]["sonarr"]["ops"]
        moves = {m["title"]: m["to"] for m in ops["moves"]}
        self.assertEqual(moves.get("Example Sitcom (1999)"), "1080p" + T.SEP + "Cartoons")
        self.assertIn({"name": "1080p" + T.SEP + "Cartoons", "base": "1080p", "variant": "Cartoons"},
                      ops["profile_create"])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        p = next(p for p in self.sonarr.profiles if p["name"] == "1080p" + T.SEP + "Cartoons")
        sc = {fi["name"]: fi["score"] for fi in p["formatItems"]}
        self.assertEqual((sc[MEGUSTA], sc[COMPACT], p["cutoffFormatScore"]), (5700, 2200, 2200))
        series = next(s for s in self.sonarr.items if s["title"] == "Example Sitcom")
        self.assertEqual(series["qualityProfileId"], p["id"])
        R = T.Builder(self.model, "sonarr").build()
        self.assertEqual(T.invariants(self.model, "sonarr", R, self.sonarr.cfs, self.sonarr.profiles), [])
        # a second plan is empty, and a hand edit of the copy's score is caught by verify
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        next(fi for fi in p["formatItems"] if fi["name"] == MEGUSTA)["score"] = 650
        fails = T.invariants(self.model, "sonarr", R, self.sonarr.cfs, self.sonarr.profiles)
        self.assertTrue(any("style Cartoons: must be 5700" in f for f in fails), fails)

    def test_the_list_only_adds_and_a_style_with_no_list_holds_its_titles(self):
        self.use({"Cartoons": CARTOONS}, [("Example Sitcom", 1999)])
        path, _, _ = self.plan()
        self.run_cmd(T.cmd_apply, planfile=path)
        # the list is emptied: the show stays in its style (no list moves a title out but its own "Standard")
        self.use({"Cartoons": CARTOONS}, [])
        _, plan, out = self.plan()
        moves = {m["title"]: m["to"] for m in plan["instances"]["sonarr"]["ops"]["moves"]}
        self.assertNotIn("Example Sitcom", moves)
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", out)            # held because nothing names it elsewhere

    def test_a_style_change_that_lowers_files_reaches_the_demotion_gate(self):
        self.use({"Cartoons": CARTOONS}, [("Example Sitcom", 1999)])
        path, _, _ = self.plan()
        self.run_cmd(T.cmd_apply, planfile=path)
        prof = next(p for p in self.sonarr.profiles if p["name"] == "1080p" + T.SEP + "Cartoons")
        sitcom = next(s for s in self.sonarr.items if s["title"] == "Example Sitcom")
        name = "Example.Sitcom.S01E01.1080p.WEB.x265-MeGusta"
        T.write_snapshot(self.model, "snapshot-files.json.gz", {
            "sonarr": {"app": "sonarr", "files": [{
                "item": sitcom["id"], "title": "Example Sitcom", "year": 1999, "season": 1, "name": name,
                "file": name + ".mkv", "scene": False, "group": "MeGusta", "size": 1024 ** 3, "res": 1080,
                "codec": "x265", "profile": prof["name"], "monitored": True, "src": "web"}]},
            "radarr": {"app": "radarr", "files": []}})
        # the style now scores MeGusta 600, under the copy's until score (2200): its file becomes an upgrade target
        self.use({"Cartoons": {"from": "Efficient", "scores": {"megusta": 600}}}, [("Example Sitcom", 1999)])
        _, plan, out = self.plan()
        dem = plan["demotions"]
        self.assertEqual((dem["total"], dem["needed"]), (1, True), out)
        self.assertIn("FILES DEMOTED", out)


if __name__ == "__main__":
    unittest.main()
