"""First-run pages: what the wizard and the Estimate say matches what they did (a real LAN address isn't "the
example", a search that found nothing says so, Back says what it didn't keep, one rule beside Keep all)"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402
import test_settings as ST  # noqa: E402

STATIC = {"connection": {"method": "static"}, "_seeded_by": "first start",
          "instances": {"radarr": {"app": "radarr", "mode": "protect", "url": "http://radarr:7878",
                                   "api_key_env": "RADARR_API_KEY"},
                        "sonarr": {"app": "sonarr", "mode": "protect", "url": "http://sonarr:8989",
                                   "api_key_env": "SONARR_API_KEY"}}}


class Words(unittest.TestCase):
    def test_a_lan_address_is_not_the_example(self):
        self.assertTrue(S.wiz_example_url("http://radarr:7878"))
        self.assertFalse(S.wiz_example_url("http://192.168.1.10:7878"))
        new = {"instances": {"radarr": {"mode": "tiered", "url": "http://192.168.1.10:7878"}}}
        self.assertEqual(S.wiz_save_warnings(new), [])

    def test_each_address_hint_has_its_apps_port(self):
        cfg = {"connection": {"method": "static"}, "instances": {
            n: dict(i, url="") for n, i in STATIC["instances"].items()}}
        h = S._wiz_libraries({}, {"auth": "password", "cfg": cfg})
        # 6.2: the example is a line under the empty field, never gray text in it
        self.assertIn("aria-label='sonarr address'><span class=fhelp>e.g. http://192.168.1.10:8989</span>", h)
        self.assertIn("aria-label='radarr address'><span class=fhelp>e.g. http://192.168.1.10:7878</span>", h)

    def test_add_by_hand_points_at_the_table_for_the_key(self):
        h = S._wiz_libraries({}, {"auth": "password", "cfg": STATIC})
        self.assertIn("<summary>Optional: key name</summary>", h)                   # Round 26 J5
        self.assertIn("<span class=fhelp>e.g. radarr-4k</span>", h)
        self.assertNotIn("placeholder=", h.split("Add one by hand")[1])

    def test_integrity_scan_need_names_real_places(self):
        need = S.WIZ_JOB_NEEDS["integrity-scan"]
        self.assertNotIn("Settings → Storage", need)
        self.assertIn("/settings?tab=general#folders", need)          # the Folders field, not the file
        self.assertIn("empty Media share path", need)

    def test_estimate_names_the_lane_and_the_set_it_counts(self):
        sim = {"files_at": None, "notes": [], "instances": {"radarr": {
            "files": 30, "mix": [], "ranked_x265": 18, "noup_files": 0,
            "lanes": {"cf_score": {"files": 12, "size_gb": 50.0, "est_saved_gb": None, "target_files": 3}}}}}
        h = S.render_simulate(sim)
        self.assertIn("<caption>Below their profile&#x27;s upgrade until score</caption>", h)
        self.assertIn("<tr><td>radarr</td><td class=num>12</td><td class=num>3</td></tr>", h)
        self.assertNotIn("Est. saved is unknown", h)

    def test_an_old_plan_recommends_from_the_name(self):
        pd = {"foreign": [{"instance": "radarr", "name": "x265 (HD)", "profiles": [["HD", -10000]]},
                          {"instance": "radarr", "name": "IMAX", "profiles": [["HD", 50]]},
                          {"instance": "radarr", "name": "HD Bluray Tier 01", "profiles": [["HD", 1700]]}]}
        h = "".join(S.apply_warnings(pd, []))
        # a block (every score negative) stays; a tier name is judged from its name: stop scoring it
        self.assertEqual(h.count("We recommend <b>Stop scoring it</b>"), 1)
        self.assertEqual(h.lower().count("judged from its name only"), 2)       # each row's own line
        self.assertNotIn("Keep all", h)

    def test_review_points_at_a_list_only_when_there_is_one(self):
        cfg = W.local()
        d = W.walk(cfg, W.FULL)
        h = S._wiz_review(d, W.ctx(cfg))
        self.assertIn("host-1, host-2…; the list", h)
        self.assertNotIn("the table above", h)


class Flows(ST.D.HttpBase):
    html = ST.Page.html

    def start(self, cfg):
        super().start()
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.svc.cfg = cfg
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        self.h = self.html()
        c, _, h = self.req("POST", "/settings/password", self.h,
                           {"code": self.svc.setup_code(), "new": ST.PW, "again": ST.PW, "next": "wizard"})
        self.h = dict(self.h, Cookie=h["Set-Cookie"].split(";")[0])

    def post(self, form):
        return self.req("POST", "/wizard", self.h, form)

    def page(self, loc):
        return self.req("GET", loc, self.h)[1].decode()

    def test_back_says_a_typed_address_was_not_kept(self):
        self.start(STATIC)
        c, _, h = self.post({"step": "2", "go": "back", "url~radarr": "radarr.local"})
        self.assertTrue(h["Location"].startswith("/wizard?step=1&msg="), h["Location"])
        self.assertIn("Step 2&#x27;s changes weren&#x27;t kept: radarr: an http(s) address", self.page(h["Location"]))

    def test_suggest_addresses_says_when_nothing_was_picked(self):
        self.start(STATIC)
        self.svc.detect_apps = lambda **kw: {"apps": []}
        c, _, h = self.post({"step": "5", "go": "detect"})
        self.assertIn("name no download clients or connections", self.page(h["Location"]))
        self.svc.detect_apps = lambda **kw: {"apps": [{"block": "qbit", "address": "http://10.0.0.2:8080", "found_by": ["radarr"],
                                                       "found": [{"address": "http://10.0.0.2:8080", "version": None, "via": "radarr"}]}]}
        c, _, h = self.post({"step": "5", "go": "detect"})
        self.assertIn("their addresses are picked below", self.page(h["Location"]))

    def test_find_libraries_says_when_nothing_can_be_added(self):
        self.start(W.local())
        self.svc.discover_arrs = lambda **kw: {"found": [{"name": "radarr", "app": "radarr", "answering": True,
                                                          "configured": True}]}
        c, _, h = self.post({"step": "2", "go": "find", "host": "10.0.0.2"})
        self.assertIn("already a", self.page(h["Location"]))
        self.assertNotIn("tick the ones to add", self.page(h["Location"]))
        self.svc.discover_arrs = lambda **kw: {"found": [{"name": "radarr-new", "app": "radarr", "answering": True}]}
        c, _, h = self.post({"step": "2", "go": "find", "host": "10.0.0.2"})
        self.assertIn("tick the ones to add", self.page(h["Location"]))


if __name__ == "__main__":
    unittest.main()
