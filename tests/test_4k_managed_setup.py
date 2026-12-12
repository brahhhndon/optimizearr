"""A 4K library made Managed (or added, or seeded) gets no profile
copies and the Libraries and Add confirms say what Managed brings; the type a 4K library is offered instead of the 1080p
ladder is Managed (4K) (mode addon with the uhd pack), and its confirm says what that brings; Prowlarr is an optional row on the wizard's step 5
and on Integrations, and an unset one is not a thing to look at; the wizard's step 3 asks about the Lossless copy.
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402


class FourK(unittest.TestCase):
    def test_is_4k_by_name_ladder_profiles_and_key(self):
        self.assertTrue(S.library_is_4k("radarr-4k", {}))
        self.assertTrue(S.library_is_4k("movies", {"score_profiles": ["Ultra-HD"]}))
        self.assertTrue(S.library_is_4k("movies", {"score_profiles": ["2160p"]}))
        self.assertTrue(S.library_is_4k("movies", {"ladder": "uhd"}))
        self.assertTrue(S.library_is_4k("movies", {"pack": "uhd"}))
        self.assertFalse(S.library_is_4k("radarr-4k", {"uhd": False}))
        self.assertFalse(S.library_is_4k("radarr", {"score_profiles": ["HD-1080p"], "ladder": "standard"}))

    def test_example_defaults_without_variants_for_4k(self):
        self.assertEqual(S.example_instance_defaults("radarr")["features"]["variants"], ["Lossless"])
        uhd = S.example_instance_defaults("radarr", uhd=True)["features"]
        self.assertNotIn("variants", uhd)
        self.assertTrue(uhd["language_guards"])                     # the other features stay
        self.assertNotIn("variants", S.example_instance_defaults("sonarr", uhd=True)["features"])

    def test_set_library_mode_and_add(self):
        c = W.fixture()
        S.set_library_mode(c, "radarr-4k", "tiered", "standard")
        self.assertNotIn("variants", c["instances"]["radarr-4k"]["features"])
        self.assertTrue(c["instances"]["radarr-4k"]["features"]["size_floor"])
        c["instances"]["radarr-plain"] = {"app": "radarr", "mode": "protect"}
        S.set_library_mode(c, "radarr-plain", "tiered", "standard")
        self.assertEqual(c["instances"]["radarr-plain"]["features"]["variants"], ["Lossless"])
        m, _w = S.instance_add_mutation({"new_name": "sonarr-uhd", "new_app": "sonarr", "new_url": "http://h:8989"},
                                        W.fixture())
        work = W.fixture()
        m(work)
        self.assertNotIn("variants", work["instances"]["sonarr-uhd"]["features"])

    def test_words(self):
        c = W.fixture()
        i = c["instances"]["radarr-4k"]
        w = " ".join(S.managed_features_words("radarr-4k", i, S.managed_feats(c, "radarr-4k")))
        self.assertIn("a 4K library gets no profile copies", w)
        self.assertIn("language guards", w)
        self.assertNotIn("Lossless copy of", w)
        c["instances"]["radarr-plain"] = {"app": "radarr", "mode": "protect", "score_profiles": ["HD-1080p"]}
        w = " ".join(S.managed_features_words("radarr-plain", c["instances"]["radarr-plain"],
                                              S.managed_feats(c, "radarr-plain")))
        self.assertIn("radarr-plain: titles with lossless audio move to a 'HD-1080p · Lossless' copy of the profile "
                      "(the Lossless variant, added with Managed; the plan names them).", w)
        w = " ".join(S.managed_features_words("sonarr", c["instances"]["sonarr"], c["instances"]["sonarr"]["features"]))
        self.assertIn("Keep and Efficient copies of the profile are made only when a title you list", w)

    def test_libraries_confirm_lists_the_features(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = W.fixture()
        svc.pending_edits = lambda: []
        txt = svc.mode_edit_words({"kind": "mode", "instance": "radarr-4k", "mode": "tiered", "ladder": "standard"})
        self.assertIn("Read only → Managed", txt)
        self.assertIn("a 4K library gets no profile copies", txt)


    def test_managed_4k_is_the_type_offered_and_confirmed(self):
        c = W.fixture()
        offered = dict(S.kinds_offered("radarr-4k", c["instances"]["radarr-4k"]))
        self.assertIn("uhd", offered)
        self.assertTrue(offered["tiered"])                               # the 1080p ladder: greyed, with why
        self.assertEqual(S.wiz_suggest("radarr-4k", "radarr", c["instances"]["radarr-4k"], c)[0], "uhd")
        S.set_library_mode(c, "radarr-4k", "addon", None, "uhd")
        i = c["instances"]["radarr-4k"]
        self.assertEqual((i["mode"], i["pack"]), ("addon", "uhd"))
        self.assertNotIn("variants", i["features"])                    # no profile copies here either
        self.assertNotIn("ladder", i)
        svc = S.Service.__new__(S.Service)
        svc.cfg = W.fixture()
        svc.pending_edits = lambda: []
        txt = svc.mode_edit_words({"kind": "mode", "instance": "radarr-4k", "mode": "addon", "pack": "uhd"})
        self.assertIn("Read only → Managed (4K)", txt)
        self.assertIn("Dolby Vision without an HDR10 layer is refused", txt)


class Prowlarr(unittest.TestCase):
    def test_integrations_editor_fills_the_variable(self):
        m, _w = S.integration_mutation({"section": "integration", "block": "prowlarr", "url": "http://h:9696"},
                                       W.fixture())
        c = W.fixture()
        m(c)
        self.assertEqual(c["prowlarr"], {"url": "http://h:9696", "api_key_env": "PROWLARR_API_KEY"})
        self.assertIn("prowlarr", S.INTEGRATION_ORDER)

    def test_wizard_step5_row_static(self):
        cfg = W.fixture()
        d = S.wizard_update(5, {"appurl~prowlarr": "http://10.0.0.2:9696"}, S.wizard_draft_from_config(cfg),
                            W.ctx(cfg))
        self.assertEqual(d["apps"]["prowlarr"], "http://10.0.0.2:9696")
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual(new["prowlarr"]["api_key_env"], "PROWLARR_API_KEY")
        html = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("name='appurl~prowlarr'", html)
        self.assertIn("placeholder='http://192.168.1.10:9696'", html)

    def test_wizard_step5_row_local(self):
        cfg = W.local()
        html = S._wiz_apps(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("Its key is read from its appdata folder: nothing to type", html)
        self.assertNotIn("name='appurl~prowlarr'", html)

    def test_unset_prowlarr_is_not_a_problem(self):
        rep = {"prowlarr": {"error": "no Prowlarr found (set prowlarr.url and prowlarr.api_key_env for a static "
                                     "setup)"}, "instances": {}}
        probs, bad, _ix = S.apps_look(rep, {})
        self.assertFalse([p for p in probs if p[0] == "prowlarr"])
        self.assertFalse(bad)
        html = S.render_fleet(rep)
        self.assertIn("Prowlarr: not set up (optional). Add its address on", html)
        self.assertIn("Settings → Integrations", html)
        rep["prowlarr"] = {"error": "prowlarr.api_key_env (PROWLARR_API_KEY) is not set"}
        probs, bad, _ix = S.apps_look(rep, {})
        self.assertTrue([p for p in probs if p[0] == "prowlarr"])          # set up but unreadable: still a problem


class LosslessTick(unittest.TestCase):
    def test_default_ticked_and_untick_removes(self):
        cfg = W.fixture()
        d = S.wizard_draft_from_config(cfg)
        self.assertTrue(d["lossless"])
        html = S._wiz_taste(d, W.ctx(cfg))
        self.assertIn("name=lossless value=on checked", html)
        self.assertIn("Keep lossless audio where you have it", html)
        self.assertEqual(S.wizard_forms(d, cfg), [])                  # ticked: nothing changes
        d = S.wizard_update(3, {"files": "small", "originals": "no", "llshown": "1"}, d, W.ctx(cfg))
        self.assertFalse(d["lossless"])
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertNotIn("variants", new["instances"]["radarr"]["features"])
        self.assertEqual(new["instances"]["sonarr"]["features"]["variants"], ["Keep", "Efficient"])
        self.assertIn("radarr: titles with lossless audio stay in their profile (no Lossless copy).",
                      S.wizard_words(d, cfg))
        # a re-run starts unticked, and ticking puts it back on the Radarr libraries
        d2 = S.wizard_draft_from_config(new)
        self.assertFalse(d2["lossless"])
        self.assertEqual(S.wizard_forms(d2, new), [])
        d2 = S.wizard_update(3, {"files": "small", "originals": "no", "llshown": "1", "lossless": "on"}, d2,
                             W.ctx(new))
        again, _f, err = S.wizard_preview(d2, new)
        self.assertIsNone(err)
        self.assertEqual(again["instances"]["radarr"]["features"]["variants"], ["Lossless"])

    def test_4k_never_gets_one(self):
        c = W.fixture()
        with self.assertRaisesRegex(ValueError, "4K library gets no Lossless"):
            c["instances"]["radarr-4k"]["mode"] = "tiered"
            S.config_mutation({"section": "general", "tab": "libraries", "llshown~radarr-4k": "1",
                               "ll~radarr-4k": "on"}, c)
        self.assertIsNone(S.wizard_lossless("radarr-4k", "radarr", True, {}, W.fixture()))

    def test_readme_matches_the_wizard(self):
        with open(os.path.join(os.path.dirname(HERE), "README.md"), encoding="utf-8") as fh:
            txt = " ".join(fh.read().split())       # the README wraps lines anywhere
        self.assertNotIn("smallest files or keep big x264", txt)
        self.assertIn("titles with lossless audio move to a Lossless copy of their profile", txt)


if __name__ == "__main__":
    unittest.main()
