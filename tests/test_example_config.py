"""The shipped example config (one Radarr, one Sonarr) loads, builds and passes the tool's own invariants."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")
EXTRA = os.path.join(ROOT, "config", "examples", "extra-libraries.json")
MEDIA = os.path.join(ROOT, "config", "examples", "media-servers.json")


class ExampleConfig(unittest.TestCase):
    def test_example_is_one_radarr_and_one_sonarr(self):
        m = T.Model(config_path=EXAMPLE, need_overlay=False)
        self.assertEqual(sorted(m.c["instances"]), ["radarr", "sonarr"])
        for name in ("radarr", "sonarr"):
            built = T.Builder(m, name).build()
            self.assertTrue(built, name)

    def test_extra_libraries_are_valid_instances(self):
        import json
        extra = _testenv.load_json(EXTRA)["instances"]
        base = _testenv.load_json(EXAMPLE)
        base["instances"].update(extra)
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(base, fh)
        try:
            m = T.Model(config_path=fh.name, need_overlay=False)
            built = 0
            for name, inst in extra.items():
                self.assertIn(name, m.c["instances"])
                if inst["mode"] in ("tiered", "ladder", "addon"):
                    self.assertTrue(T.Builder(m, name).build(), name)
                    built += 1
            self.assertTrue(built, "no extra library was built")
        finally:
            os.unlink(fh.name)

    def test_media_servers_example_is_valid(self):
        import json, tempfile
        with open(MEDIA) as fh:
            ex = json.load(fh)
        with open(EXAMPLE) as fh:
            base = json.load(fh)
        for k in ("jellyfin", "emby", "leaving_soon"):
            base[k] = ex[k]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(base, fh)
        try:
            m = T.Model(config_path=fh.name, need_overlay=False)
            self.assertEqual(T.ms_configured(m), ["jellyfin", "emby"])
            self.assertEqual(T.ls_server(T.leaving_soon_conf(m), "radarr"), "jellyfin")
        finally:
            os.unlink(fh.name)


if __name__ == "__main__":
    unittest.main()
