"""1.1.3 (the owner's decisions of 2026-12-22): a Managed library in somebody else's setup. A 4K profile nobody picked
is left alone (plan, apply, verify, the page), a picked one says what it costs, one an earlier version scored is not
put back; an unticked profile that is still scored says so. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_setup_wizard as W  # noqa: E402

HDR = "HDR/DV (block)"


def quals(*names):
    return [{"allowed": True, "items": [], "quality": {"id": 50 + i, "name": n, "resolution": T.quality_res(n)}}
            for i, n in enumerate(names)]


def uhd_profile(like, scores, name="Ultra-HD", names=("Bluray-2160p", "WEBDL-2160p"), pid=77):
    p = copy.deepcopy(like)
    p.update(id=pid, name=name, items=quals(*names), minFormatScore=7, cutoffFormatScore=1234)
    for fi in p["formatItems"]:
        fi["score"] = scores.get(fi["name"], 0)
    return p


class Is4kProfile(unittest.TestCase):
    def test_rule(self):
        for name, names, want in (("Ultra-HD", ("Bluray-2160p",), True), ("UHD Bluray + WEB", ("WEBDL-2160p",), True),
                                  ("Best", ("Bluray-2160p", "WEBDL-2160p"), True),
                                  ("4K", ("Bluray-1080p", "Bluray-2160p"), True),          # a lower fallback
                                  ("Any", ("DVD", "Bluray-1080p", "Bluray-2160p"), False),
                                  ("HD-1080p", ("Bluray-1080p",), False),
                                  ("4K later", ("Bluray-1080p",), False),
                                  ("1080p and 4K", ("Bluray-1080p", "Bluray-2160p"), False)):
            self.assertEqual(T.is_4k_profile({"name": name, "items": quals(*names)}), want, name)
            # the Apps check's row says the same
            self.assertEqual(T.is_4k_profile({"name": name, "allowed": [[n, []] for n in names]}), want, name)
        self.assertTrue(T.is_4k_profile({"name": "Ultra-HD"}))
        self.assertFalse(T.is_4k_profile({"name": "HD-1080p"}))
        self.assertFalse(T.is_4k_profile(None))

    def test_left_out_only_when_not_named_in_a_managed_library(self):
        p = {"name": "Ultra-HD", "items": quals("Bluray-2160p")}
        self.assertTrue(T.left_out_4k({"mode": "tiered", "score_profiles": ["HD-1080p"]}, p))
        self.assertTrue(T.left_out_4k({"mode": "tiered"}, p))
        self.assertFalse(T.left_out_4k({"mode": "tiered", "score_profiles": ["Ultra-HD"]}, p))
        self.assertFalse(T.left_out_4k({"mode": "tiered", "score_profiles": ["Ultra-HD"]},
                                       dict(p, name="Ultra-HD" + T.SEP + "Keep")))
        self.assertFalse(T.left_out_4k({"mode": "addon", "pack": "uhd"}, p))


class PlanLeaves4kAlone(RV.Base):
    def setUp(self):
        super().setUp()
        self.fmt = next(fi["name"] for fi in self.radarr.profiles[0]["formatItems"])

    def add(self, scores, **kw):
        self.radarr.profiles.append(uhd_profile(self.radarr.profiles[0], scores, **kw))
        return self.radarr.profiles[-1]

    def ops(self):
        return T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))[0]

    def test_not_picked_is_left_out_and_said(self):
        self.add({self.fmt: 500})
        ops = self.ops()
        self.assertNotIn("Ultra-HD", [u["name"] for u in ops["profile_update"]])
        said = [n for n in ops["notes"] if "'Ultra-HD' is left alone" in n]
        self.assertEqual(len(said), 1, ops["notes"])
        self.assertIn("would refuse every HDR and Dolby Vision release", said[0])

    def test_unscored_says_nothing(self):
        self.add({})
        self.assertFalse([n for n in self.ops()["notes"] if "Ultra-HD" in n])

    def test_picked_is_scored_with_a_warning(self):
        self.add({self.fmt: 500})
        self.model.c["instances"]["radarr"]["score_profiles"] = ["1080p", "Ultra-HD"]
        ops = self.ops()
        self.assertIn("Ultra-HD", [u["name"] for u in ops["profile_update"]])
        said = [n for n in ops["notes"] if "'Ultra-HD' is a 4K profile and it is picked" in n]
        self.assertEqual(len(said), 1, ops["notes"])
        self.assertTrue(said[0].startswith("!! "))

    def test_apply_leaves_it_and_verify_passes_with_a_warning(self):
        path, _p, _o = self.plan()
        self.run_cmd(T.cmd_apply, planfile=path)                       # the library as the tool leaves it
        base = next(p for p in self.radarr.profiles if p["name"] == "1080p")
        if not any(fi["name"] == HDR for fi in base["formatItems"]):
            self.skipTest("the fixture has no HDR block")
        # an earlier version scored the 4K profile too
        self.add({fi["name"]: fi["score"] for fi in base["formatItems"]})
        before = copy.deepcopy(self.radarr.profiles[-1])
        path, _p, out = self.plan()
        self.assertIn("'Ultra-HD' is a 4K profile that this tool scored before", out)
        self.assertIn("nothing is put back", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.profiles[-1], before)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"warn +radarr: 'Ultra-HD' is a 4K profile that this tool scored before")

    def test_config_review_never_asks_to_score_it(self):
        rows = [{"name": "Ultra-HD", "titles": 500, "scored": False, "uhd": True},
                {"name": "Other", "titles": 500, "scored": False}]
        live = {"libraries": {"radarr": {"titles": 1000, "profiles": rows}}}
        got = str(T.config_review({"instances": {"radarr": {"mode": "tiered", "app": "radarr",
                                                              "score_profiles": ["1080p"]}}}, None, live))
        self.assertNotIn("Ultra-HD", got)


LIVE = [{"name": "HD-1080p", "scored": 40}, {"name": "Any", "scored": 3}, {"name": "SD", "scored": 0},
        {"name": "Ultra-HD", "scored": 5, "uhd": True}]


class PageSaysIt(unittest.TestCase):
    def cell(self, sp, mode="tiered", **kw):
        return S.libraries_profiles_cell("films", dict({"mode": mode, "app": "radarr", "score_profiles": sp}, **kw), LIVE)

    def test_unticked_but_scored(self):
        h = self.cell(["HD-1080p"], lang_any=True)
        self.assertEqual(h.count("Not ticked, still scored"), 1)              # Any; not SD, not HD-1080p, not Ultra-HD
        self.assertIn("Apply sets its scores, minimum and cutoff and its language.", h)
        self.assertNotIn("language", self.cell(["HD-1080p"]))
        self.assertIn("Not ticked, still scored", self.cell([], mode="addon"))
        self.assertNotIn("minimum", self.cell([], mode="addon"))
        self.assertNotIn("still scored", self.cell([], mode="protect"))

    def test_4k(self):
        self.assertIn("4K, not ticked: left alone", self.cell(["HD-1080p"]))
        self.assertIn("warnline'>This is a 4K profile", self.cell(["HD-1080p", "Ultra-HD"]))
        self.assertNotIn("4K, not ticked", self.cell([], mode="addon"))

    def test_saved_and_confirm_words(self):
        old = {"instances": {"films": {"mode": "tiered", "app": "radarr", "score_profiles": ["Any", "Ultra-HD"],
                                       "features": {"profile_language_any": True}}}}
        new = copy.deepcopy(old)
        new["instances"]["films"]["score_profiles"] = ["HD-1080p"]
        got = S.profile_pick_said(old, new, {"films": LIVE})
        self.assertEqual(len(got), 2, got)
        self.assertIn("films: Any is still scored without a tick", got[0])
        self.assertIn("minimum, cutoff and language", got[0])
        self.assertIn("Ultra-HD is a 4K profile and is left alone from now on", got[1])
        self.assertIn("refuses every HDR", " ".join(S.profile_pick_said(new, old, {"films": LIVE})))
        self.assertEqual(S.profile_pick_said(old, old, {"films": LIVE}), [])

    def test_profiles_page_agrees(self):
        lb = {"mode": "tiered", "score_profiles": ["HD-1080p"], "want": {}}
        row = {"name": "Ultra-HD", "scored": 5, "allowed": [["Bluray-2160p", []]]}
        self.assertFalse(S.profile_tool_sets(lb, row)["scored"])
        self.assertTrue(S.profile_tool_sets(dict(lb, score_profiles=["Ultra-HD"]), row)["scored"])

    def test_wizard_step_4(self):
        rows = T.profile_usage_rows([{"id": 1, "name": "Ultra-HD", "items": quals("Bluray-2160p")},
                                     {"id": 2, "name": "HD-1080p", "items": quals("Bluray-1080p")}],
                                    [{"qualityProfileId": 1}] * 9 + [{"qualityProfileId": 2}])
        self.assertEqual([r.get("uhd") for r in rows], [True, None])
        usage = {"libraries": {"radarr": {"profiles": rows}}}
        cfg = W.fixture()
        cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered", "ladder": "standard", "score_profiles": []}}
        h = S._wiz_profiles({}, {"cfg": cfg, "usage": usage})
        self.assertRegex(h, r"value='HD-1080p' checked")               # not the 4K one, though most titles use it
        self.assertNotRegex(h, r"value='Ultra-HD' checked")
        self.assertIn("This profile is for 4K", h)
        self.assertIn("A 4K profile you don't tick is left alone", h)


if __name__ == "__main__":
    unittest.main()
