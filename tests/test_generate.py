"""tools/generate.py: output is valid, stable, and split regexes match exactly like the originals."""
import glob, io, json, os, shutil, sys, tempfile, unittest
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


class GenerateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        cls.out = os.path.join(cls.tmp, "dist")
        with redirect_stdout(io.StringIO()):
            G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", cls.out])
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        with open(os.path.join(HERE, "fixtures.json")) as fh:
            cls.fx = json.load(fh)

    def load(self, app):
        out = []
        for f in sorted(glob.glob(os.path.join(self.out, "docs", "json", app, "cf", "*.json"))):
            with open(f) as fh:
                out.append(json.load(fh))
        return out

    def test_schema_and_ids(self):
        for app in ("radarr", "sonarr"):
            docs = self.load(app)
            self.assertGreater(len(docs), 40)
            ids = [d["trash_id"] for d in docs]
            self.assertEqual(len(ids), len(set(ids)))
            for d in docs:
                self.assertEqual(d["trash_id"], G.trash_id(app, d["name"]))
                self.assertIn("default", d["trash_scores"])
                for s in d["specifications"]:
                    self.assertEqual(set(s), {"name", "implementation", "negate", "required", "fields"})

    def test_size_warnings(self):
        spec = lambda v: {"name": "c", "implementation": "ReleaseTitleSpecification", "negate": False,  # noqa: E731
                          "required": False, "fields": {"value": v}}
        warn = []
        G.size_warnings("radarr", "ok", [spec("x" * G.MAX_REGEX_HARD)] * G.MAX_CONDITIONS, warn)
        self.assertEqual(warn, [])
        G.size_warnings("radarr", "big", [spec("x")] * (G.MAX_CONDITIONS + 1) + [spec("x" * 1001)], warn)
        self.assertEqual(len(warn), 2)
        self.assertIn("242 conditions", warn[0])
        self.assertIn("1001-character regex", warn[1])

    def test_todays_dist_has_no_warning(self):
        out = io.StringIO()
        with redirect_stdout(out):
            G.main(["--out", os.path.join(self.tmp, "dist-example")])        # config/instances.example.json
        self.assertNotIn("warning:", out.getvalue())
        for app in ("radarr", "sonarr"):
            for d in self.load(app):
                self.assertLessEqual(len(d["specifications"]), G.MAX_CONDITIONS, d["name"])

    def test_no_id_names_two_different_formats(self):
        """a pack's 'Repack/Proper' or 'Remux Tier 01' is its own format: its id is not the main set's, nor another
        pack's, so a tool that merges the JSONs by trash_id never mixes two definitions"""
        seen = {}
        for f in sorted(glob.glob(os.path.join(self.out, "**", "cf", "*.json"), recursive=True)):
            with open(f) as fh:
                d = json.load(fh)
            body = json.dumps([d["name"], d["specifications"], d["trash_scores"]], sort_keys=True)
            self.assertEqual(seen.setdefault(d["trash_id"], (body, f))[0], body, (f, seen[d["trash_id"]][1]))
            pk = G.pack_of(f)
            app = "radarr" if f"{os.sep}radarr{os.sep}" in f else "sonarr"
            self.assertEqual(d["trash_id"], G.trash_id(app, d["name"], pk), f)
        self.assertTrue(any(G.pack_of(f) for f in glob.glob(os.path.join(self.out, "packs", "*", "docs", "json", "*",
                                                                          "cf", "*.json"))))

    def test_split_formats_match_like_originals(self):
        for app, inst in (("radarr", "radarr"), ("sonarr", "sonarr")):
            R = T.Builder(self.model, inst).build()
            gen = [{"name": d["name"], "specifications": [dict(s, fields=[{"name": k, "value": v}
                                                                          for k, v in s["fields"].items()])
                                                         for s in d["specifications"]]} for d in self.load(app)]
            for case in self.fx[app]:
                a = T.evaluate(list(R["cfs"].values()), case["t"], app, **case.get("ctx", {}))
                b = T.evaluate(gen, case["t"], app, **case.get("ctx", {}))
                self.assertEqual(a, b, case["t"])

    def test_split_regex_roundtrip(self):
        alts = [f"G{i:03d}" for i in range(400)]
        pat = r"^(" + "|".join(alts) + r")$"
        parts = G.split_regex(pat, 900)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 900 for p in parts))
        import re
        for g in ("G000", "G399", "G200"):
            self.assertEqual(sum(bool(re.search(p, g)) for p in parts), 1)
        self.assertIsNone(G.top_level_split(r"a|b"))

    def test_split_keeps_quantified_groups_and_leading_bracket_classes(self):
        """audit 1.2 tools #3: '(?:a|b)+' can't become '(?:a)+' OR '(?:b)+'; '[]a|b]' is one class, not an alternation"""
        import re
        self.assertIsNone(G.top_level_split(r"^(?:aaa|bbb)+$"))
        self.assertIsNone(G.top_level_split(r"^(aaa|bbb){2}$"))
        self.assertEqual(G.top_level_split(r"^(?:x|y)+-(?:c|d)$"), ("^(?:x|y)+-", "(?:", ["c", "d"], "$"))
        self.assertEqual(G.split_alts(r"[]a|b]|c"), [r"[]a|b]", "c"])
        self.assertEqual(G.split_alts(r"[^]|]x|y"), [r"[^]|]x", "y"])
        self.assertIsNone(G.top_level_split(r"[]|]a|b"))                   # top-level | after the class
        self.assertEqual(G.top_level_split(r"x([]|)]|y)z"), ("x", "(", [r"[]|)]", "y"], "z"))
        pat = "^(?:" + "|".join(["[]|]" + f"G{i:03d}" for i in range(300)]) + ")+$"
        self.assertEqual(G.split_regex(pat, 900), [pat])                  # quantified: left whole (and warned)
        pat = r"^(" + "|".join(f"[]|]G{i:03d}" for i in range(300)) + r")$"
        parts = G.split_regex(pat, 900)
        self.assertGreater(len(parts), 1)
        for s in ("]G000", "|G299", "]G150"):
            self.assertEqual(bool(re.search(pat, s)), any(re.search(p, s) for p in parts), s)
            self.assertEqual(sum(bool(re.search(p, s)) for p in parts), 1, s)

    def test_over_limit_piece_is_warned(self):
        long_alt = "X" * 950
        spec = {"name": "Group", "implementation": "ReleaseTitleSpecification", "negate": False, "required": False,
                "fields": [{"name": "value", "value": "^(" + "|".join(["a", long_alt, "b"]) + ")$"}]}
        warn = []
        out = G.to_trash_spec(spec, 900, warn)
        self.assertGreater(len(out), 1)
        self.assertTrue(any("still over 900" in w for w in warn), warn)

    def test_yaml_profile_names_are_quoted_when_needed(self):
        self.assertEqual(G.yaml_str("1080p"), "1080p")
        self.assertEqual(G.yaml_str("HD-1080p"), "HD-1080p")
        for name in ("HD: main #1", "1080", "yes", "1e3", "Ultra HD", "x # y", "null", "- a", "0x1F"):
            q = G.yaml_str(name)
            self.assertTrue(q.startswith('"'), name)
            self.assertEqual(json.loads(q), name)
        out = os.path.join(self.tmp, "quoted")
        with redirect_stdout(io.StringIO()):
            G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", out, "--profile", "HD: main #1"])
        for tool in ("configarr", "recyclarr"):
            with open(os.path.join(out, tool, "radarr.yml")) as fh:
                text = fh.read()
            self.assertIn('name: "HD: main #1"', text)
            self.assertNotIn("name: HD: main", text)

    def test_recyclarr_sets_the_upgrade_step(self):
        """without min_upgrade_format_score the arr keeps a step of 1 and a +10 audio tie-breaker re-downloads"""
        for app in ("radarr", "sonarr"):
            with open(os.path.join(self.out, "recyclarr", f"{app}.yml")) as fh:
                text = fh.read()
            self.assertIn("    min_upgrade_format_score: 100\n", text, app)

    def test_every_export_carries_the_rollout_note(self):
        """no two-round rollout outside Optimizearr: each export says so, in the file where comments are possible"""
        key = "No rollout gate outside Optimizearr"
        for f in ("configarr/radarr.yml", "configarr/sonarr.yml", "recyclarr/radarr.yml", "recyclarr/sonarr.yml",
                  "scores.md", "NOTICE.md", "profilarr/pcd.json", "profilarr/ops/0.optimizearr.sql"):
            with open(os.path.join(self.out, f)) as fh:
                text = fh.read()
            self.assertIn(key, text, f)
            self.assertIn("upgrades OFF", text, f)

    def test_yaml_exports_import_with_upgrades_off(self):
        """1.1.1 (backlog 27): the gate a Recyclarr or Configarr file can carry: its profile imports with upgrades off,
        the line itself says when to turn them on, and no profile anywhere says allowed: true"""
        for f in ("configarr/radarr.yml", "configarr/sonarr.yml", "recyclarr/radarr.yml", "recyclarr/sonarr.yml"):
            with open(os.path.join(self.out, f)) as fh:
                text = fh.read()
            self.assertIn("      allowed: false  # the rollout gate: turn on after checking the scores", text, f)
            self.assertNotIn("allowed: true", text, f)

    def test_duplicate_slugs_are_refused(self):
        from unittest import mock
        out = os.path.join(self.tmp, "dupes")
        with mock.patch.object(G, "slug", lambda name: "same"), redirect_stdout(io.StringIO()):
            with self.assertRaises(T.Abort) as cm:
                G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", out])
        self.assertIn("same.json", str(cm.exception))
        self.assertFalse(os.path.exists(out))

    def test_out_removes_only_what_it_wrote(self):
        """--out never removes the whole folder"""
        out = os.path.join(self.tmp, "guide")
        cfdir = os.path.join(out, "docs", "json", "radarr", "cf")
        os.makedirs(cfdir)
        mine = {"keep.txt": "owner's notes", os.path.join("docs", "json", "radarr", "cf", "theirs.json"):
                json.dumps({"trash_id": "0" * 32, "name": "Someone else's format"})}
        for rel, body in mine.items():
            with open(os.path.join(out, rel), "w") as fh:
                fh.write(body)
        stale = os.path.join(cfdir, "renamed-format.json")
        with open(stale, "w") as fh:
            json.dump({"trash_id": G.trash_id("radarr", "Renamed format"), "name": "Renamed format"}, fh)
        with redirect_stdout(io.StringIO()):
            G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", out])
            G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", out])     # a re-run replaces its own files
        for rel, body in mine.items():
            with open(os.path.join(out, rel)) as fh:
                self.assertEqual(fh.read(), body)
        self.assertFalse(os.path.exists(stale))
        self.assertTrue(os.path.exists(os.path.join(out, "scores.md")))
        # a file of the same name that this script didn't write is not overwritten
        with open(os.path.join(out, "scores.md"), "w") as fh:
            fh.write("my own scores\n")
        with redirect_stdout(io.StringIO()), self.assertRaises(T.Abort):
            G.main(["--config", CONFIG, "--overlay", OVERLAY, "--out", out])
        with open(os.path.join(out, "scores.md")) as fh:
            self.assertEqual(fh.read(), "my own scores\n")


if __name__ == "__main__":
    unittest.main()
