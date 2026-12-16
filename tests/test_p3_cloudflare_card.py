"""1.0.7: Settings → Integrations → Cloudflare cache. With a solver found by Look for apps and the cache off: "Turn on
the Cloudflare cache with Byparr…", a config save of cloudflare.proxy and solver_url only (confirm page, restart note);
on: its /stats from the last Apps check, the Prowlarr step and Turn off…. Made-up addresses only."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

DET = {"helpers": [{"key": "solver", "name": "Byparr", "folders": ["byparr"], "found": []}]}


class Card(unittest.TestCase):
    def test_hidden_without_a_solver_or_the_cache(self):
        self.assertEqual(S.render_cloudflare_card({}), "")

    def test_offers_it_with_the_found_solver(self):
        h = S.render_cloudflare_card({"detected": DET, "cloudflare": {}})
        self.assertIn("name=cf_solver_url value='http://byparr:8191'", h)
        self.assertIn("Turn on the Cloudflare cache with Byparr…", h)
        self.assertIn("http://optimizearr:8191", h)
        self.assertIn("href='/indexers'", h)
        det = {"helpers": [{"key": "solver", "name": "FlareSolverr", "folders": [],
                            "found": [{"address": "http://192.0.2.10:8191"}]}]}
        self.assertEqual(S.solver_found(det), ("FlareSolverr", "http://192.0.2.10:8191"))

    def test_on_shows_stats_and_the_restart(self):
        h = S.render_cloudflare_card({"cloudflare": {"proxy": True, "solver_url": "http://byparr:8191"},
                                      "cf_stats": {"hit_rate": 0.82, "backoff": ["a.example"]}, "cf_running": False})
        self.assertIn("it starts when the container restarts", h)
        self.assertIn("cookies reused for 82% of requests; backing off: a.example", h)
        self.assertIn("Turn the Cloudflare cache off…", h)


class Mutation(unittest.TestCase):
    def run_(self, f, cfg):
        m, what = S.config_mutation(dict(f, section="cloudflare"), cfg)
        c = json.loads(json.dumps(cfg))
        m(c)
        return c, what

    def test_on_sets_only_its_keys(self):
        c, what = self.run_({"cf_action": "on", "cf_solver_url": "http://byparr:8191/"},
                            {"cloudflare": {"port": 8192, "_": "note"}})
        self.assertEqual(c["cloudflare"], {"port": 8192, "_": "note", "proxy": True, "solver_url": "http://byparr:8191"})
        self.assertIn("container restarts", what)
        c, _ = self.run_({"cf_action": "off"}, c)
        self.assertEqual(c["cloudflare"]["proxy"], False)
        self.assertEqual(c["cloudflare"]["solver_url"], "http://byparr:8191")

    def test_refuses(self):
        for bad in ({"cf_action": "on", "cf_solver_url": "byparr:8191"},
                    {"cf_action": "on", "cf_solver_url": "http://a/b c"},
                    {"cf_action": "on", "cf_solver_url": "http://byparr:8191", "allow_private_targets": "true"},
                    {"cf_action": "maybe"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                S.config_mutation(dict(bad, section="cloudflare"), {})
        with self.assertRaises(S.NothingToSave):
            S.config_mutation({"section": "cloudflare", "cf_action": "off"}, {})


class Page(VR.Base):
    def test_turn_on_through_the_confirm_page(self):
        self.go()
        ck = self.set_password()
        form = {"section": "cloudflare", "cf_action": "on", "cf_solver_url": "http://byparr:8191"}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("name=confirmed value=1", page)
        self.assertIn("container restarts", page)
        self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        with open(self.svc.config_path) as fh:
            cf = json.load(fh)["cloudflare"]
        self.assertEqual((cf["proxy"], cf["solver_url"]), (True, "http://byparr:8191"))
        tab = self.req("GET", "/settings?tab=integrations", self.html(ck))[1].decode()
        self.assertIn("id=cloudflare", tab)
        self.assertIn("Not running yet", tab)


if __name__ == "__main__":
    unittest.main()
