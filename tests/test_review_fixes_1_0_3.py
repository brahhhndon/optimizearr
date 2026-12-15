"""1.0.3 review fixes: a new library's key variable is one nothing else uses (another library, Prowlarr, SABnzbd...),
and the refusal's hint names a variable only when it is free; "set just now" is read from the journal once per
change of its files, and found however long the day was; a long non-ASCII search survives a button's way back;
Copies' Show all clears the library; Indexers with no scorecard still shows the box that filters it. Made-up names.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import builtins, copy, datetime, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_filters_1_0_3 as F  # noqa: E402

TYPED = "http://10.0.0.5:7879"


def static_cfg():
    return {"connection": {"method": "static"},
            "instances": {"radarr": {"app": "radarr", "mode": "tiered", "url": "http://10.0.0.5:7878",
                                     "api_key_env": "RADARR_API_KEY"}},
            "prowlarr": {"url": "http://10.0.0.5:9696", "api_key_env": "PROWLARR_API_KEY"},
            "sab": {"url": "http://10.0.0.5:8080", "api_key_env": "SAB_API_KEY"}}


class KeyVariables(unittest.TestCase):
    def test_wizard_refuses_another_apps_variable(self):
        for env, who in (("PROWLARR_API_KEY", "Prowlarr API key"), ("SAB_API_KEY", "SABnzbd API key")):
            with self.subTest(env=env), self.assertRaises(ValueError) as e:
                S.wizard_add_hand({"new_name": "kids", "new_app": "radarr", "new_url": TYPED, "new_key_env": env},
                                  {}, static_cfg())
            self.assertIn(f"{env} is already the variable of the {who}", str(e.exception))
            self.assertIn("leave the field blank for KIDS_API_KEY", str(e.exception))
        d = S.wizard_add_hand({"new_name": "kids", "new_app": "radarr", "new_url": TYPED}, {}, static_cfg())
        self.assertEqual(d["manual"][0]["env"], "KIDS_API_KEY")

    def test_draft_lib_refuses_another_apps_variable(self):
        for env in ("PROWLARR_API_KEY", "SAB_API_KEY", "RADARR_API_KEY"):
            c = static_cfg()
            with self.subTest(env=env), self.assertRaises(T.Abort) as e:
                T.draft_lib(c, f"kids=radarr={env}={TYPED}")
            self.assertIn(f"{env} is already", str(e.exception))
            self.assertNotIn("kids", c["instances"])
        c = static_cfg()
        T.draft_lib(c, f"kids=radarr=KIDS_API_KEY={TYPED}")
        self.assertEqual(c["instances"]["kids"]["api_key_env"], "KIDS_API_KEY")

    def test_settings_add_a_library_refuses_a_used_variable(self):
        for env in ("PROWLARR_API_KEY", "SAB_API_KEY", "RADARR_API_KEY"):
            with self.subTest(env=env), self.assertRaises(ValueError) as e:
                S.config_mutation({"section": "instance_add", "new_name": "kids", "new_app": "radarr",
                                   "new_url": TYPED, "new_key_env": env}, static_cfg())
            self.assertIn(f"{env} is already", str(e.exception))
        c = static_cfg()
        mutate, _ = S.config_mutation({"section": "instance_add", "new_name": "kids", "new_app": "radarr",
                                       "new_url": TYPED}, c)
        mutate(c)
        self.assertEqual(c["instances"]["kids"]["api_key_env"], "KIDS_API_KEY")

    def test_hint_names_the_blank_fields_variable_only_when_it_is_free(self):
        d = S.wizard_add_hand({"new_name": "radarr.x", "new_app": "radarr", "new_url": TYPED}, {}, static_cfg())
        self.assertEqual(d["manual"][0]["env"], "RADARR_X_API_KEY")
        # radarr-x's blank field would give RADARR_X_API_KEY too: that one is taken, so the hint says to type one
        with self.assertRaises(ValueError) as e:
            S.wizard_add_hand({"new_name": "radarr-x", "new_app": "radarr", "new_url": "http://10.0.0.5:7880"}, d,
                              static_cfg())
        self.assertIn("RADARR_X_API_KEY is already radarr.x's key variable", str(e.exception))
        self.assertNotIn("leave the field blank", str(e.exception))
        self.assertIn("type another variable name", str(e.exception))
        cfg = static_cfg()
        cfg["prowlarr"]["api_key_env"] = "KIDS_API_KEY"         # the blank field's own variable is another app's
        self.assertNotIn("leave the field blank", S.key_env_taken(cfg, "RADARR_API_KEY", "kids"))
        self.assertIn("leave the field blank for KIDS_API_KEY", S.key_env_taken(static_cfg(), "RADARR_API_KEY", "kids"))
        self.assertEqual(S.key_env_taken(static_cfg(), "KIDS_API_KEY", "kids"), "")


class JournalRead(C.ServiceBase):
    AT = "2026-12-13T07:20:05"

    def setUp(self):
        super().setUp()
        self.clock.t = datetime.datetime(2026, 12, 13, 9, 0)
        self.svc = self.service(jobs={})
        self.jd = os.path.join(self.svc.state_dir, "journals")
        os.makedirs(self.jd, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "scorecard.json"), "w") as fh:
            json.dump({"at": self.AT, "indexers": [{"indexer": "Fast", "priority": 25, "suggest": 10}],
                       "indexer_health": {"rows": [{"id": 8, "name": "Fast"}]}}, fh)
        self.fix = {"do": "indexer-priority", "via": "indexer-suggested", "instance": "", "target": 8, "name": "Fast",
                    "field": "priority", "before": 25, "after": 10}

    def write(self, lines, mode="w"):
        with open(os.path.join(self.jd, "actions-20261213.jsonl"), mode) as fh:
            fh.write("".join(json.dumps(x) + "\n" for x in lines))

    def fast(self):
        return next(r for r in self.svc.report("scorecard")["indexers"] if r["indexer"] == "Fast")

    def test_found_after_a_long_day(self):
        other = {"at": "2026-12-13T08:30:00", "phase": "ok", "method": "POST", "path": "/command", "what": "x"}
        self.write([{"at": "2026-12-13T08:00:01", "phase": "ok", "fix": self.fix}] + [other] * 5000)
        self.assertEqual((self.fast()["priority"], self.fast().get("set_now")), (10, True))

    def test_read_once_until_a_file_changes(self):
        self.write([{"at": "2026-12-13T08:00:01", "phase": "ok", "fix": self.fix}])
        opened = []
        real = builtins.open

        def counting(p, *a, **k):
            if "actions-" in str(p) and not any(m in str(a[0] if a else k.get("mode", "r")) for m in "wax"):
                opened.append(p)                                     # reads only, not this test's own writes
            return real(p, *a, **k)
        with mock.patch("builtins.open", counting):
            self.assertTrue(self.fast().get("set_now"))
            n = len(opened)
            self.assertEqual(n, 1)
            self.svc.report("scorecard")
            self.svc.report("fleet")
            self.assertEqual(len(opened), n)                       # the same files: not read again
            # an Undo since: a new line changes the file, so it is read again and the row is as the scorecard read it
            self.write([{"at": "2026-12-13T08:30:00", "phase": "ok", "fix": dict(self.fix, before=10, after=25)}], "a")
            self.assertFalse(self.fast().get("set_now"))
            self.assertEqual(len(opened), n + 1)

    def test_no_prowlarr_rows_no_read(self):
        self.write([{"at": "2026-12-13T08:00:01", "phase": "ok", "fix": self.fix}])
        with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": self.AT, "instances": {}}, fh)
        with mock.patch.object(self.svc, "ix_acted_journal", side_effect=AssertionError("read")):
            self.svc.report("fleet")


class BackKeepsALongSearch(unittest.TestCase):
    def test_non_ascii_q(self):
        q = S.filter_q("東京" * 20)
        self.assertEqual(len(q), 40)
        with S.url_keep(("/fix",), lib="radarr", q=q):
            back = S.page_url("/fix", tab="problems")
            hide = S.page_url("/fix", area="drift", sort="new", dir="desc", page=2)
        self.assertGreater(len(back), 300)
        self.assertEqual(S.act_back(back), back)
        self.assertEqual(S.hide_back(hide), hide)
        enc = S.page_url("/x", q="東" * 100)[len("/x?"):]
        self.assertLessEqual(len(enc), 1200)
        for rx in (S.FIX_LIB_BACK_RX, S.HIDE_BACK_RX, S.MISMATCH_FILTER_BACK_RX, S.MISMATCH_BACK_RX, S.QUEUE_BACK_RX):
            self.assertTrue(rx.pattern.endswith("\\Z"))
            self.assertIn("{1,1200}", rx.pattern)
        self.assertTrue(S.QUEUE_BACK_RX.match("/queue?" + enc))
        self.assertTrue(S.MISMATCH_FILTER_BACK_RX.match("/mismatches?" + enc))
        self.assertEqual(S.act_back("/fix?q=" + "a" * 1201 + "&tab=problems"), "/fix")


class CopiesShowAll(unittest.TestCase):
    def test_show_all_drops_the_library(self):
        h = F.Storage().copies({"q": "nowhere", "lib": "radarr"})
        self.assertIn("Nothing matches “nowhere” in radarr. <a href='/storage?view=copies&amp;lib='>Show all</a>", h)
        h = F.Storage().copies({"q": "nowhere", "show4k": "1"})
        self.assertIn("<a href='/storage?view=copies&amp;show4k=1&amp;lib='>Show all</a>", h)


class IndexersWithoutScorecard(unittest.TestCase):
    def test_the_filter_box_shows(self):
        h = S.render_scorecard(None, fleet=F.Indexers.FLEET, q="open tracker")
        self.assertIn("placeholder='filter by indexer or library'", h)
        self.assertIn("<a href='/indexers'>clear</a>", h)
        self.assertNotIn("Harbour Index", h)
        self.assertIn("Open Tracker", h)
        self.assertLess(h.index("name=q"), h.index("<section id=health>"))
        h = S.render_scorecard(None, fleet=F.Indexers.FLEET)
        self.assertIn("filter by indexer or library", h)
        self.assertNotIn(">clear</a>", h)
        self.assertNotIn("filter by indexer", S.render_scorecard(None, fleet=None))  # nothing to filter: no box


if __name__ == "__main__":
    unittest.main()
