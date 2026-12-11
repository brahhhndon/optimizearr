"""local / ssh-discovery: an instance's "discovery_url" replaces the address built from config.xml's <Port> (the port
inside the container), while the key still comes from config.xml. Found live: a second Sonarr mapped 8995 -> 8989
was looked for on 8989, which is another Sonarr.
Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, tempfile, unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402


def write_xml(root, name, port, key):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "config.xml"), "w") as fh:
        fh.write(f"<Config><Port>{port}</Port><ApiKey>{key}</ApiKey><UrlBase></UrlBase></Config>")


class DiscoveryUrl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        write_xml(self.tmp.name, "sonarr", 8989, "k-real")
        write_xml(self.tmp.name, "sonarr-v5-test", 8989, "k-test")

    def tearDown(self):
        self.tmp.cleanup()

    def model(self, instances):
        return SimpleNamespace(c={"connection": {"method": "local", "appdata": self.tmp.name, "host": "10.0.0.5"},
                                  "instances": instances})

    def test_without_url_both_get_the_inside_port(self):
        d = T.discover(self.model({"sonarr": {}, "sonarr-v5-test": {}}))
        self.assertEqual(d["sonarr"][0], "http://10.0.0.5:8989/api/v3")
        self.assertEqual(d["sonarr-v5-test"][0], "http://10.0.0.5:8989/api/v3")

    def test_url_replaces_address_and_keeps_discovered_key(self):
        d = T.discover(self.model({"sonarr": {}, "sonarr-v5-test": {"discovery_url": "http://10.0.0.5:8995/"}}))
        self.assertEqual(d["sonarr-v5-test"], ("http://10.0.0.5:8995/api/v3", "k-test"))
        self.assertEqual(d["sonarr"], ("http://10.0.0.5:8989/api/v3", "k-real"))

    def test_url_for_an_undiscovered_instance_adds_nothing(self):
        d = T.discover(self.model({"elsewhere": {"discovery_url": "http://10.0.0.9:8989"}}))
        self.assertNotIn("elsewhere", d)

    def test_plain_url_is_still_ignored_by_discovery(self):
        d = T.discover(self.model({"sonarr-v5-test": {"url": "http://placeholder:8989"}}))
        self.assertEqual(d["sonarr-v5-test"][0], "http://10.0.0.5:8989/api/v3")

    def test_bad_url_stops(self):
        with self.assertRaises(T.Abort):
            T.discover(self.model({"sonarr-v5-test": {"discovery_url": "10.0.0.5:8995"}}))


class PlanSkipsUnlisted(unittest.TestCase):
    """an arr discovery finds but the config doesn't list is protected: plan builds no desired state for it and doesn't
    stop with 'instance ... is not in the config' (as on the live v5 test, where every other arr is unlisted)"""
    setUp, tearDown, run_cmd = I.Integration.setUp, I.Integration.tearDown, I.Integration.run_cmd

    def test_plan_notes_and_skips_an_unlisted_arr(self):
        other = T.MemArr("radarr", [], [], [], version="6.4.4")
        self.clients["binhex-radarr-unlisted"] = (other, "radarr", "6.4.4")
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertIn("not in config, treated as protected and not planned: binhex-radarr-unlisted", out)
        plan_file = out.split("plan file: ")[1].split()[0]
        with open(plan_file) as fh:
            self.assertNotIn("binhex-radarr-unlisted", json.load(fh)["instances"])
        self.assertEqual(other.writes, [])


if __name__ == "__main__":
    unittest.main()
