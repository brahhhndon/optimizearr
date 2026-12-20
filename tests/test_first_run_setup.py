"""A stranger's first run on the page: the Unraid seed and Settings → General build what the README
describes (the example's features, score_profiles on the page), Setup walks the whole order (the naming fix and
require_x264_text before the sweep), a hand edit arrtool refuses shows as a problem, and a stale drift result from
the seeded config doesn't sit on To fix."""
import copy, io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def xml(self, rel, name):
        d = os.path.join(self.tmp, "appdata", rel)
        os.makedirs(d)
        with open(os.path.join(d, "config.xml"), "w") as fh:
            fh.write(f"<Config><InstanceName>{name}</InstanceName><Port>1</Port><ApiKey>K</ApiKey></Config>")

    def seed(self, env=None):
        p = os.path.join(self.tmp, "config", "instances.json")
        out = io.StringIO()
        with mock.patch.dict(os.environ, env or {}), redirect_stdout(out):
            S.seed_config(p, os.path.join(self.tmp, "appdata"))
        with open(p) as fh:
            return p, json.load(fh), out.getvalue()


class SeedAndGeneral(Tmp):
    def test_seed_message_skips_the_host_step_when_arr_host_filled_it(self):
        self.xml("radarr", "Radarr")
        with mock.patch.object(S, "seed_guard_paths", return_value={}):
            _, cfg, msg = self.seed({"ARR_HOST": "192.168.1.10"})
        self.assertEqual(cfg["connection"]["host"], "192.168.1.10")
        self.assertNotIn("address wasn't found", msg)
        self.assertIn("follow the setup wizard", msg)
        self.assertIn("until the wizard's Save", msg)

    def test_seed_message_asks_for_the_host_when_it_is_unset(self):
        self.xml("radarr", "Radarr")
        with mock.patch.object(S, "seed_guard_paths", return_value={}), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ARR_HOST", None)
            _, _, msg = self.seed()
        self.assertIn("The server's address wasn't found: the wizard's step 2 asks for it", msg)

    def test_turning_a_seeded_library_managed_builds_the_example_features(self):
        """a first run: managed on Settings → General, then doctor failed and AV1/VVC, Hi10P and the
        LEGACY264 formats were missing. A seeded library now carries the example's settings."""
        self.xml("radarr", "Radarr")
        p, cfg, _ = self.seed()
        mutate, _ = S.config_mutation({"section": "general", "allowed_hosts": "", "mode_radarr": "tiered:standard",
                                       "sp_radarr": "HD-1080p, Ultra-HD"}, cfg)
        mutate(cfg)
        i = cfg["instances"]["radarr"]
        self.assertEqual((i["mode"], i["ladder"]), ("tiered", "standard"))
        self.assertEqual(i["score_profiles"], ["HD-1080p", "Ultra-HD"])
        ex = _testenv.load_json(EXAMPLE)["instances"]["radarr"]
        self.assertEqual(i["features"], ex["features"])
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        m = T.Model(config_path=p, need_overlay=False)
        names = set(T.Builder(m, "radarr").build()["cfs"])
        for want in ("Codec: AV1 (last resort)", "Codec: VVC (last resort)", "x264 10-bit / Hi10P (block)",
                     "Legacy import x264 (low bitrate)", "Legacy import x264 (high bitrate)"):
            self.assertIn(want, names)

    def test_a_bare_library_gets_the_example_settings_when_managed(self):
        """a config seeded by an older first start ({app, mode} only)"""
        cfg = _testenv.load_json(EXAMPLE)
        cfg["instances"] = {"radarr": {"app": "radarr", "mode": "protect"},
                            "radarr-2": {"app": "radarr", "mode": "protect"}}
        mutate, _ = S.config_mutation({"section": "general", "mode_radarr": "tiered:standard",
                                       "mode_radarr-2": "tiered:standard"}, cfg)
        mutate(cfg)
        for n in ("radarr", "radarr-2"):
            self.assertIn("features", cfg["instances"][n], n)
        self.assertEqual([n for n, i in cfg["instances"].items() if i.get("primary")], ["radarr"])

    def test_features_already_set_are_kept(self):
        cfg = _testenv.load_json(EXAMPLE)
        cfg["instances"]["radarr"]["mode"] = "protect"
        cfg["instances"]["radarr"]["features"] = {"variants": []}
        mutate, _ = S.config_mutation({"section": "general", "mode_radarr": "tiered:standard"}, cfg)
        mutate(cfg)
        self.assertEqual(cfg["instances"]["radarr"]["features"], {"variants": []})

    def test_score_profile_names_are_checked(self):
        cfg = _testenv.load_json(EXAMPLE)
        for bad in ("HD\n1080p", "x" * 101, ",".join(f"p{i}" for i in range(21))):
            with self.assertRaises(ValueError, msg=bad):
                S.config_mutation({"section": "general", "sp_radarr": bad}, cfg)

    def test_blank_score_profiles_add_no_key_but_clear_one_that_is_set(self):
        cfg = _testenv.load_json(EXAMPLE)
        del cfg["instances"]["sonarr"]["score_profiles"]
        cfg["instances"]["radarr"]["score_profiles"] = ["HD-1080p"]
        mutate, _ = S.config_mutation({"section": "general", "sp_radarr": " ", "sp_sonarr": ""}, cfg)
        mutate(cfg)
        self.assertEqual(cfg["instances"]["radarr"]["score_profiles"], [])
        self.assertNotIn("score_profiles", cfg["instances"]["sonarr"])

    def test_general_tab_has_a_score_profiles_field(self):
        view = {"instances": {"radarr": "http://radarr:7878"}, "static": True, "ladders": ["standard"],
                "modes": {"radarr": {"mode": "tiered", "ladder": "standard", "app": "radarr",
                                     "score_profiles": ["HD-1080p", "<b>"]}}}
        out = S.render_settings([], True, tab="libraries", view=view)
        self.assertIn("name='sp_radarr'", out)
        self.assertIn("value='HD-1080p, &lt;b&gt;'", out)
        self.assertIn("Quality profiles to score", out)


class ArrtoolMessages(Tmp):
    def test_an_undefined_ladder_names_the_ones_there_are(self):
        cfg = _testenv.load_json(EXAMPLE)
        cfg["instances"]["radarr"]["ladder"] = None
        p = os.path.join(self.tmp, "i.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        with self.assertRaises(T.Abort) as e:
            T.Model(config_path=p, need_overlay=False)
        self.assertIn("'standard', 'tv'", str(e.exception))

    def test_named_profiles_say_run_plan_not_name_them(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["instances"]["radarr"]["score_profiles"] = ["HD-1080p"]
        R = T.Builder(m, "radarr").build()
        f = T.invariants(m, "radarr", R, [], [{"name": "HD-1080p", "formatItems": []}])
        line = next(x for x in f if "no quality profile carries format scores" in x)
        self.assertIn("score_profiles names 'HD-1080p': run plan, then apply", line)
        self.assertNotIn("Name the profile", line)
        # a name that isn't a live profile: the hint that lists the real ones
        m.c["instances"]["radarr"]["score_profiles"] = ["Gone"]
        f = T.invariants(m, "radarr", R, [], [{"name": "HD-1080p", "formatItems": []}])
        self.assertIn("Name the profile", next(x for x in f if "carries format scores" in x))


class LiveConfigCheck(C.ServiceBase):
    def edit(self, svc, change):
        cfg = _testenv.load_json(self.cpath)
        change(cfg)
        I.wjson(self.cpath, cfg)
        os.utime(self.cpath, (1, 2000000000))       # a new mtime the reload sees
        svc._maybe_reload(self.clock())

    def test_a_refused_edit_is_a_problem_and_keeps_setup_open(self):
        svc = self.service()
        svc.tick()
        self.assertFalse(svc.config_refused)
        self.edit(svc, lambda c: c["instances"]["radarr"].__setitem__("ladder", "nope"))
        self.assertIn("ladder 'nope' is not defined", svc.config_refused)
        self.assertIn("config refused", svc.problems)
        row = next(x for x in svc.status()["checklist"] if x[0] == "config edited")
        self.assertFalse(row[1])
        self.assertIn("the config is refused", row[2])
        self.edit(svc, lambda c: c["instances"]["radarr"].__setitem__("ladder", "standard"))
        self.assertIsNone(svc.config_refused)
        self.assertNotIn("config refused", svc.problems)

    def test_the_first_tick_checks_the_config_it_started_on(self):
        self.cfg["instances"]["radarr"]["ladder"] = "nope"
        svc = self.service()
        self.assertFalse(hasattr(svc, "config_refused"))
        svc.tick()
        self.assertIn("config refused", svc.problems)


class SetupOrder(C.ServiceBase):
    def fleet(self, svc, matrix):
        I.wjson(os.path.join(svc.state_dir, S.REPORTS["fleet"]),
                {"instances": {n: {"app": "radarr" if n.startswith("radarr") else "sonarr", "matrix": m}
                               for n, m in matrix.items()}})

    def row(self, svc, key):
        return next(x for x in svc.status()["checklist"] if x[0] == key)

    def test_naming_and_x264_come_before_the_sweep(self):
        svc = self.service()
        keys = [x[0] for x in svc.status()["checklist"]]
        self.assertLess(keys.index("VERIFY PASSED"), keys.index("naming fixed"))
        self.assertLess(keys.index("naming fixed"), keys.index("x264 text required"))
        self.assertLess(keys.index("x264 text required"), keys.index("sweep enabled"))

    def test_naming_fixed_reads_the_apps_check(self):
        svc = self.service()
        managed = [n for n, i in self.cfg["instances"].items() if i["mode"] != "protect"]
        good = {"naming_codec": True, "naming_group": True}
        self.fleet(svc, {n: dict(good) for n in managed})
        self.assertTrue(self.row(svc, "naming fixed")[1])
        self.fleet(svc, dict({n: dict(good) for n in managed}, sonarr={"naming_codec": True, "naming_group": False}))
        ok, hint = self.row(svc, "naming fixed")[1:]
        self.assertFalse(ok)
        self.assertIn("sonarr", hint)
        self.assertIn("Naming fix", hint)
        self.assertNotIn("rename-apply", hint)

    def test_x264_step_follows_the_decision(self):
        svc = self.service()
        self.assertFalse(self.row(svc, "x264 text required")[1])
        cfg = copy.deepcopy(svc.cfg)
        cfg["decisions"]["require_x264_text"] = {"enabled": True}
        svc.cfg = cfg
        self.assertTrue(self.row(svc, "x264 text required")[1])

    def test_sweep_button_waits_for_the_naming_steps(self):
        st = {"verify_passed": True, "checklist": [["naming fixed", False, ""], ["x264 text required", True, ""]]}
        self.assertIn("after the naming fix", S.setup_action("sweep enabled", st))
        st["checklist"][0][1] = True
        self.assertIn("sweep_on", S.setup_action("sweep enabled", st))


    def test_x264_step_links_to_changes_not_the_json(self):
        svc = self.service()
        hint = self.row(svc, "x264 text required")[2]
        self.assertIn("on Changes", hint)
        self.assertNotIn("in the config", hint)
        self.assertIn("href='/changes?decision=require_x264_text#decision'", S.setup_action("x264 text required", {}))

    def test_naming_steps_wait_for_the_config_step_on_a_seeded_config(self):
        """a seed lists every library as protect: nothing to rename, but that is not "done" until the config is set"""
        svc = self.service()
        cfg = copy.deepcopy(svc.cfg)
        cfg["_seeded_by"] = "first start"
        for i in cfg["instances"].values():
            i["mode"] = "protect"
        svc.cfg = cfg
        for key in ("naming fixed", "x264 text required"):
            ok, hint = self.row(svc, key)[1:]
            self.assertFalse(ok, key)
            self.assertEqual(hint, "after the config step")


class ConfigUnedited(C.ServiceBase):
    """Gemini #4: a Compose user on the arrs' shared Docker network keeps the example's urls. Once a library names a
    quality profile the config is edited, so Setup moves on and failed jobs alert."""

    def shared_network(self, svc, profiles):
        cfg = copy.deepcopy(svc.cfg)
        cfg.pop("_seeded_by", None)
        cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered", "url": "http://radarr:7878",
                                       "score_profiles": list(profiles)},
                            "sonarr": {"app": "sonarr", "mode": "tiered", "url": "http://sonarr:8989",
                                       "score_profiles": []}}
        svc.cfg = cfg
        return svc

    def test_the_example_copied_as_is_is_unedited(self):
        self.assertTrue(self.shared_network(self.service(), []).config_unedited())

    def test_shared_network_urls_with_a_profile_named_are_edited(self):
        svc = self.shared_network(self.service(), ["HD-1080p"])
        self.assertFalse(svc.config_unedited())
        self.assertTrue(self.row_ok(svc, "config edited"))

    def test_seeded_by_still_means_unedited(self):
        svc = self.shared_network(self.service(), ["HD-1080p"])
        svc.cfg["_seeded_by"] = "first start"
        self.assertTrue(svc.config_unedited())

    def row_ok(self, svc, key):
        return next(x for x in svc.status()["checklist"] if x[0] == key)[1]

class StaleDrift(C.ServiceBase):
    def test_only_unreachable(self):
        self.assertTrue(S.only_unreachable("DRIFT: radarr: configured but not reachable"))
        self.assertTrue(S.only_unreachable("DRIFT: radarr: configured but not reachable; sonarr: configured but "
                                           "not reachable at http://x"))
        self.assertFalse(S.only_unreachable("DRIFT: radarr: configured but not reachable; sonarr: 3 formats differ"))
        self.assertFalse(S.only_unreachable(""))

    def drift_row(self, svc):
        return next((i for i in svc.fix_items() if i["area"] == "drift"), None)

    def test_unreachable_is_labeled_as_reachability(self):
        svc = self.service(rcs={"drift": 1})
        self.runner.lines = {"drift": ["DRIFT:", "  radarr: configured but not reachable"]}
        svc.run_job("drift")
        it = self.drift_row(svc)
        self.assertEqual(it["what"], "A library can't be reached")

    def test_a_drift_from_before_the_config_changed_is_not_shown(self):
        svc = self.service(rcs={"drift": 1})
        self.runner.lines = {"drift": ["DRIFT:", "  radarr: 3 formats differ"]}
        svc.run_job("drift")
        self.assertIsNotNone(self.drift_row(svc))
        self.clock.advance(minutes=5)
        cfg = _testenv.load_json(self.cpath)                # 1.1.1: a change drift compares (not only the service block)
        cfg.setdefault("decisions", {})["stale_drift_probe"] = True
        I.wjson(self.cpath, cfg)
        os.utime(self.cpath, (1, 2000000000))
        svc._maybe_reload(self.clock())
        self.assertIsNone(self.drift_row(svc))
        self.clock.advance(minutes=5)
        svc.run_job("drift")                      # the next run, on the new config, says what is true
        self.assertIsNotNone(self.drift_row(svc))

    def test_a_drift_older_than_a_passing_verify_is_not_shown(self):
        svc = self.service(rcs={"drift": 1, "verify": 0})
        self.runner.lines = {"drift": ["DRIFT:", "  radarr: 3 formats differ"], "verify": ["VERIFY PASSED"]}
        svc.run_job("drift")
        self.clock.advance(minutes=5)
        svc.run_job("verify")
        self.assertIsNone(self.drift_row(svc))


class CleanTree(unittest.TestCase):
    """a contributor can point OPTIMIZEARR_CLEAN_WORDS at a list of words that must not appear in the tree, one per
    line. A line "allow: TEXT" names text that may stay. Without it the test is skipped."""

    # every text type the repo keeps (1.1.0 adds the page script's .mjs, the stylesheet's .css and ruff.toml; the icons
    # are .svg; a demo or doc page can be .html) and the files without one
    EXTS = (".py", ".md", ".json", ".yml", ".yaml", ".xml", ".sh", ".txt", ".sql", ".tpl", ".mjs", ".css", ".toml",
            ".svg", ".html", ".conf")
    NAMES = ("Dockerfile", "NOTICE", "LICENSE", ".gitignore", ".dockerignore", ".helmignore", ".gitattributes")
    # never read: git's own, the owner's private notes, caches (Python's, ruff's), local-only corpora and third-party
    # packages (dev/js's node_modules: not in the tree, and slow)
    SKIP_DIRS = (".git", "private", "__pycache__", ".ruff_cache", ".claude", "local", "node_modules", ".state")

    @staticmethod
    def words_file():
        return os.environ.get("OPTIMIZEARR_CLEAN_WORDS") or os.path.join(ROOT, "private", "clean-tree-words.txt")

    def test_no_owner_details_in_the_tree(self):
        path = self.words_file()
        if not os.path.isfile(path):
            self.skipTest("no word list here")
        words, allow = [], []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.lower().startswith("allow:"):
                    allow.append(line[6:].strip().lower())
                else:
                    words.append(line.lower())
        hits = []
        for d, dirs, files in os.walk(ROOT):
            dirs[:] = [x for x in dirs if x not in self.SKIP_DIRS]
            for f in files:
                if not f.endswith(self.EXTS) and f not in self.NAMES:
                    continue
                p = os.path.join(d, f)
                with open(p, encoding="utf-8", errors="replace") as fh:
                    text = fh.read().lower()
                for a in allow:
                    text = text.replace(a, "")
                hits += [f"{os.path.relpath(p, ROOT)}: {w}" for w in words if w in text]
        self.assertEqual(hits, [])

    def test_the_scan_reads_every_text_type_the_tree_has(self):
        # runs without the word list: a file type the tree gains is read, or named here on purpose
        never = {".png", ".jpg", ".woff2", ".ico", ".pyc", ".gz", ".tgz", ".zip", ".lock"}
        seen, bare = set(), set()
        for d, dirs, files in os.walk(ROOT):
            dirs[:] = [x for x in dirs if x not in self.SKIP_DIRS]
            seen |= {os.path.splitext(f)[1] for f in files if os.path.splitext(f)[1]}
            bare |= {f for f in files if not os.path.splitext(f)[1] and f not in (".DS_Store", ".git")}
        self.assertEqual(sorted(seen - set(self.EXTS) - never), [])
        self.assertEqual(sorted(bare - set(self.NAMES)), [])
        for ext in (".mjs", ".css", ".toml", ".svg", ".html"):
            self.assertIn(ext, self.EXTS)
        self.assertIn("node_modules", self.SKIP_DIRS)


if __name__ == "__main__":
    unittest.main()
