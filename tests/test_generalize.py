"""Server-neutral detection: 4K libraries by flag, pack or name; per-library verify_cases; drop_release_type_specs
without a decision. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


class Is4K(unittest.TestCase):
    def test_names(self):
        for n in ("radarr-4k", "radarr4k", "Sonarr-UHD", "radarr_2160p", "sonarr-2160"):
            self.assertTrue(T.is_4k(n), n)
        for n in ("radarr", "sonarr-anime", "radarr-kids"):
            self.assertFalse(T.is_4k(n), n)

    def test_flag_and_pack_win(self):
        class M:
            c = {"instances": {"radarr-big": {"uhd": True}, "radarr-4k-old": {"uhd": False},
                               "radarr-hdr": {"pack": "uhd"}}}

            def inst(self, n):
                return self.c["instances"].get(n)
        m = M()
        self.assertTrue(T.is_4k("radarr-big", m))
        self.assertFalse(T.is_4k("radarr-4k-old", m))
        self.assertTrue(T.is_4k("radarr-hdr", m))

    def test_pairs_by_name(self):
        class M:
            def inst(self, n):
                return {}
        orig = T.fleet_settings
        T.fleet_settings = lambda model: {}
        try:
            self.assertEqual(T.fleet_pairs(M(), ["radarr", "radarr-uhd", "sonarr", "sonarr-2160p"]),
                             {"radarr-uhd": "radarr", "sonarr-2160p": "sonarr"})
        finally:
            T.fleet_settings = orig


class ConfigChecks(unittest.TestCase):
    def load(self, inst_cfg):
        c = _testenv.load_json(I.CONFIG)
        c["instances"]["radarr"].update(inst_cfg)
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "instances.json")
            with open(p, "w") as fh:
                json.dump(c, fh)
            return T.Model(config_path=p, overlay_path=os.path.join(tmp, "none.json"), need_overlay=False)

    def test_bad_values_refused(self):
        for bad in ({"uhd": "yes"}, {"archived": 1}, {"verify_cases": [{"title": "x", "must": "NF"}]},
                    {"verify_cases": [{"must": ["NF"]}]}, {"verify_cases": [{"title": "x", "other": 1}]}):
            with self.assertRaises(T.Abort, msg=bad):
                self.load(bad)

    def test_good_values_load(self):
        m = self.load({"uhd": False, "archived": False,
                       "verify_cases": [{"title": "Show.S50.1080p.WEB-DL-GRP", "must": ["My format"], "not": []}]})
        self.assertEqual(m.inst("radarr")["verify_cases"][0]["must"], ["My format"])


class VerifyCases(RV.Base):
    def test_owner_cases_run(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        title = "Owner.Check.2020.1080p.BluRay.x264-NOSUCHGROUP"
        self.model.inst("radarr")["verify_cases"] = [{"title": title, "must": ["A format that does not exist"]}]
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertNotEqual(rc, 0)
        self.assertIn(title, out)

    def test_drop_release_type_specs_needs_no_decision(self):
        self.model.inst("sonarr")["drop_release_type_specs"] = ["Some format"]
        R = T.Builder(self.model, "sonarr").build()
        self.assertEqual(R["drop_release_type_specs"], ["Some format"])


if __name__ == "__main__":
    unittest.main()
