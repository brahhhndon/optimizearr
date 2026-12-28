"""tools/generate.py --out .../profilarr: a Profilarr v2 database (PCD) that replays cleanly over Dictionarry's schema."""
import glob, io, json, os, shutil, sqlite3, sys, tempfile, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import generate as G  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")
SCHEMA = os.path.join(HERE, "fixtures", "pcd-schema-1.1.0")     # Dictionarry-Hub/schema 1.1.0 ops (MIT)


def replay(files):
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys=ON")
    bad = []
    for f in files:
        buf = ""
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                buf += line
                if sqlite3.complete_statement(buf):
                    try:
                        db.execute(buf)
                    except sqlite3.Error as e:
                        bad.append((os.path.basename(f), str(e), buf[:200]))
                    buf = ""
    return db, bad


class ProfilarrExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.out = os.path.join(cls.tmp, "dist")
        cls.log = io.StringIO()
        with redirect_stdout(cls.log):
            G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", cls.out])
        schema = sorted(glob.glob(os.path.join(SCHEMA, "*.sql")), key=lambda f: int(os.path.basename(f).split(".")[0]))
        cls.db, cls.bad = replay(schema + [os.path.join(cls.out, "profilarr", G.PCD_OPS)])
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def test_replays_over_the_schema_with_foreign_keys(self):
        self.assertEqual(self.bad, [])
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_pcd_json(self):
        with open(os.path.join(self.out, "profilarr", "pcd.json")) as fh:
            pcd = json.load(fh)
        self.assertEqual(pcd["dependencies"], {"https://github.com/Dictionarry-Hub/schema": "1.1.0"})
        self.assertEqual(pcd["arr_types"], ["radarr", "sonarr"])
        self.assertIn(G.MARK, pcd["description"])
        self.assertTrue(G.generated(os.path.join(self.out, "profilarr", "pcd.json")))
        self.assertTrue(G.generated(os.path.join(self.out, "profilarr", G.PCD_OPS)))

    def test_every_format_and_condition_is_there(self):
        names = {r[0] for r in self.db.execute("SELECT name FROM custom_formats")}
        want = set()
        for app in ("radarr", "sonarr"):
            for f in glob.glob(os.path.join(self.out, "docs", "json", app, "cf", "*.json")):
                with open(f) as fh:
                    want.add(json.load(fh)["name"])
        self.assertEqual(names, want)
        self.assertNotIn("no Profilarr equivalent", self.log.getvalue())
        # each regex condition points at a regex whose pattern is the arr's own value, unsplit
        rows = self.db.execute("""SELECT c.custom_format_name, c.name, c.type, c.arr_type, c.negate, c.required, r.pattern
            FROM custom_format_conditions c JOIN condition_patterns p
              ON p.custom_format_name = c.custom_format_name AND p.condition_name = c.name
            JOIN regular_expressions r ON r.name = p.regular_expression_name""").fetchall()
        self.assertTrue(rows)
        self.assertEqual({r[2] for r in rows}, {"release_title", "release_group"})
        self.assertTrue(any(len(r[6]) > 900 for r in rows))      # no --max-regex splitting here

    def test_conditions_keep_negate_required_and_values(self):
        neg = self.db.execute("SELECT count(*) FROM custom_format_conditions WHERE negate = 1").fetchone()[0]
        req = self.db.execute("SELECT count(*) FROM custom_format_conditions WHERE required = 1").fetchone()[0]
        self.assertGreater(neg, 0)
        self.assertGreater(req, 0)
        src = dict(self.db.execute("SELECT custom_format_name || '/' || condition_name, source FROM condition_sources"))
        self.assertTrue(set(src.values()) <= {"bluray", "bluray_raw", "dvd", "television", "web_dl", "webrip"})
        res = {r[0] for r in self.db.execute("SELECT resolution FROM condition_resolutions")}
        self.assertTrue(res <= {"480p", "576p", "720p", "1080p", "2160p"})
        for lo, hi in self.db.execute("SELECT min_bytes, max_bytes FROM condition_sizes"):
            self.assertTrue(lo is None or lo > 0)
            self.assertTrue(hi is None or hi >= (lo or 0))

    def test_profiles_carry_scores_and_thresholds(self):
        profiles = {r[0]: r[1:] for r in self.db.execute(
            "SELECT name, minimum_custom_format_score, upgrade_until_score, upgrade_score_increment FROM quality_profiles")}
        self.assertIn("1080p", profiles)
        said = dict(self.db.execute("SELECT name, description FROM quality_profiles"))
        self.assertIn("In Radarr, set the upgrade until score to 4100.", said["1080p"])
        self.assertNotIn("In Radarr", said["1080p (efficient)"])
        for app in ("radarr", "sonarr"):
            inst = [n for n, c in self.model.c["instances"].items() if c["app"] == app and c["mode"] == "tiered"]
            inst = ([n for n in inst if self.model.c["instances"][n].get("primary")] or inst)[0]
            R, sets = G.build_sets(self.model, inst)
            # 1.2.10: one profile for both apps takes the lower line (TV's 3700) and its description names Radarr's 4100
            thr = dict(R["thresholds"], cutoffFormatScore=3700)
            self.assertEqual(R["thresholds"]["cutoffFormatScore"], {"radarr": 4100, "sonarr": 3700}[app])
            self.assertEqual(profiles["1080p"], (thr["minFormatScore"], thr["cutoffFormatScore"],
                                                 max(1, thr["minUpgradeFormatScore"])))
            scores = dict(self.db.execute("""SELECT custom_format_name, score FROM quality_profile_custom_formats
                WHERE quality_profile_name = '1080p' AND arr_type = ?""", (app,)))
            self.assertEqual(scores, {k: v for k, v in sets["default"].items() if v and k in R["cfs"]})
            for v in sets:
                if v != "default":
                    self.assertIn(f"1080p ({v})", profiles)
                    # each variant keeps its own thresholds (Efficient: cutoff 2200, not the base 5600)
                    vt = dict(R["thresholds"], **T.Builder(self.model, inst).variant_scores(R, v.capitalize())[1])
                    if v == "keep":
                        vt["cutoffFormatScore"] = 3700      # both apps have one, as above; Lossless is Radarr's alone
                    self.assertEqual(profiles[f"1080p ({v})"], (vt["minFormatScore"], vt["cutoffFormatScore"],
                                                               max(1, vt["minUpgradeFormatScore"])), v)
            self.assertEqual(profiles["1080p (efficient)"][1], 2200)

    def test_every_profile_comes_with_upgrades_off(self):
        """1.1.1 (backlog 27): the rollout gate an export can carry: every profile imports with upgrades off, and its
        description says to turn them on after checking the scores, Keep never (Keep is the default scores with
        upgrades off for good)"""
        rows = {n: (u, d) for n, u, d in self.db.execute(
            "SELECT name, upgrades_allowed, description FROM quality_profiles")}
        self.assertEqual({n: u for n, (u, _) in rows.items()}, {n: 0 for n in rows})
        for n, (_, d) in rows.items():
            self.assertIn("Upgrades are off on import: check the new scores first, then turn them on", d)
        self.assertIn("Keep: leave them off", rows["1080p (keep)"][1])
        self.assertNotIn("Keep", rows["1080p"][1])

    def test_shared_formats_use_all_and_names_stay_unique(self):
        both = self.db.execute("SELECT count(*) FROM custom_format_conditions WHERE arr_type = 'all'").fetchone()[0]
        self.assertGreater(both, 0)
        self.assertEqual(self.db.execute("""SELECT count(*) FROM (SELECT custom_format_name, name FROM
            custom_format_conditions GROUP BY 1, 2 HAVING count(*) > 1)""").fetchone()[0], 0)

    def test_same_raw_value_with_different_meaning_is_not_shared(self):
        """SourceSpecification 6 is Radarr's television but Sonarr's bluray: identical raw conditions must not be
        written once as arr_type 'all'"""
        spec = [{"name": "Src", "implementation": "SourceSpecification", "negate": False, "required": True,
                 "fields": [{"name": "value", "value": 6}]}]
        regex = [{"name": "Grp", "implementation": "ReleaseGroupSpecification", "negate": False, "required": True,
                  "fields": [{"name": "value", "value": "^(X)$"}]}]
        self.assertNotEqual(G.pcd_meaning("radarr", spec), G.pcd_meaning("sonarr", spec))
        self.assertEqual(G.pcd_meaning("radarr", regex), G.pcd_meaning("sonarr", regex))
        built = {app: ({"cfs": {"Fmt": {"specifications": spec}}, "thresholds": {}}, {}) for app in ("radarr", "sonarr")}
        warn = []
        out = G.profilarr_ops(built, "P", "x", warn)[1]
        self.assertNotIn("'all'", out)
        self.assertIn("'television'", out)
        self.assertIn("'bluray'", out)

    def test_unmappable_condition_is_warned_and_left_out(self):
        warn = []
        self.assertIsNone(G.pcd_condition("radarr", {"name": "Cam", "implementation": "SourceSpecification",
                                                     "negate": False, "required": True,
                                                     "fields": [{"name": "value", "value": 1}]}, warn))
        self.assertIn("no Profilarr equivalent", warn[0])
        self.assertEqual(G.pcd_condition("sonarr", {"name": "Remux", "implementation": "SourceSpecification",
                                                    "fields": [{"name": "value", "value": 7}]}, warn)[3],
                         ("bluray_raw",))
        self.assertEqual(G.sql("it's"), "'it''s'")

    def test_checked_in_dist_has_the_export(self):
        for rel in ("pcd.json", G.PCD_OPS):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "dist", "profilarr", rel)), rel)


if __name__ == "__main__":
    unittest.main()
