"""1.0.7: Settings → Schedule → upgrade search: Use recommended fills the fix searches' searches a day from what each
would search now (capped), staged into the form only; the 4K HDR lane is greyed when no Managed 4K library would ever
search."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

REP = {"fix_lanes": {"language": {"targets": 40, "per_day": 0}, "hdr": {"targets": 3, "per_day": 0},
                     "badfile": {"targets": 2, "per_day": 0}}}
CFG_4K = {"instances": {"radarr": {"mode": "tiered"}, "radarr4k": {"mode": "addon", "pack": "uhd"}}}
CFG_HD = {"instances": {"radarr": {"mode": "tiered"}, "radarr4k": {"mode": "protect", "uhd": True}}}


class Recommend(unittest.TestCase):
    def test_capped_from_what_each_would_search(self):
        self.assertEqual(S.lanes_recommended(REP, CFG_4K), {"language": 10, "hdr": 3, "badfile": 2})
        self.assertEqual(S.lanes_recommended(REP, CFG_HD), {"language": 10, "hdr": 0, "badfile": 2})
        self.assertEqual(S.lanes_recommended({}, CFG_4K), {})
        self.assertEqual(S.lanes_recommended({"fix_lanes": {"error": "x"}}, CFG_4K), {})

    def test_managed_4k(self):
        self.assertTrue(S.managed_4k(CFG_4K))
        self.assertFalse(S.managed_4k(CFG_HD))                  # a read-only 4K library is never searched
        self.assertTrue(S.managed_4k({"instances": {"r": {"mode": "tiered", "uhd": True}}}))

    def test_cell_offers_then_fills_never_overwriting_a_typed_value(self):
        rec = S.lanes_recommended(REP, CFG_HD)
        h = S.sweep_lanes_cell({}, None, {"rec": rec, "use": False, "no4k": True})
        self.assertIn("lanes=recommended#job-sweep-pace'>Use recommended</a>", h)
        self.assertIn("name=ln_language min=0 max=", h)
        self.assertRegex(h, r"name=ln_language [^>]*value=''")
        self.assertRegex(h, r"<label class=off><input type=number name=ln_hdr [^>]* disabled")
        self.assertIn(S.NO_4K_WORDS, h)
        h = S.sweep_lanes_cell({}, None, {"rec": rec, "use": True, "no4k": True})
        self.assertRegex(h, r"name=ln_language [^>]*value='10'")
        self.assertRegex(h, r"name=ln_badfile [^>]*value='2'")
        self.assertNotIn(">Use recommended<", h)
        self.assertIn("Filled in with the recommended searches a day", h)
        # a 4K HDR lane already on keeps its field
        h = S.sweep_lanes_cell({"lanes": {"hdr": 4}}, None, {"rec": rec, "use": False, "no4k": True})
        self.assertRegex(h, r"name=ln_hdr [^>]*value='4'")
        self.assertNotIn(" disabled", h)
        # a refused save's typed values win
        h = S.sweep_lanes_cell({}, {"ln_language": "3"}, {"rec": rec, "use": True, "no4k": True})
        self.assertRegex(h, r"name=ln_language [^>]*value='3'")

    def test_disabled_hdr_sends_nothing_and_changes_nothing(self):
        self.assertEqual(S.sweep_lanes_form({"ln_shown": "1", "ln_language": "10", "ln_badfile": "2"}, {}),
                         {"language": 10, "badfile": 2})


class Page(VR.Base):
    def test_schedule_tab_fills_on_use_recommended(self):
        self.go()
        ck = self.set_password()
        I.wjson(os.path.join(self.svc.state_dir, "search-report.json"), REP)
        tab = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        self.assertIn(">Use recommended</a>", tab)
        self.assertIn(S.NO_4K_WORDS, tab)
        tab = self.req("GET", "/settings?tab=schedule&lanes=recommended", self.html(ck))[1].decode()
        self.assertRegex(tab, r"name=ln_language [^>]*value='10'")
        with open(self.svc.config_path) as fh:
            self.assertNotIn("lanes", json.load(fh).get("sweep") or {})       # nothing saved


if __name__ == "__main__":
    unittest.main()
