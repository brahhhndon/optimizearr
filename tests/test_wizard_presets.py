"""1.1.1 (backlog 37): the setup wizard's presets (the owner's: Best encoders, still small, Smallest files (1.2.5), Keep big x264 / lossless,
Anime / foreign originals). A preset only fills step 3's starting choices for a new setup (the first start's config,
or one with no Radarr/Sonarr yet), says what it sets before it is used, never touches an existing config's choices,
and nothing is saved until Review's Save and its confirm page.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402


def seeded():
    c = W.local(_seeded_by="optimizearr 1.1.1")
    c["instances"]["sonarr-anime"] = {"app": "sonarr", "mode": "protect", "url": "http://sa:8989",
                                      "api_key_env": "SONARR_ANIME_API_KEY"}
    return c


class Offered(unittest.TestCase):
    def test_only_a_new_setup(self):
        self.assertTrue(S.wiz_presets_offered(seeded()))
        self.assertTrue(S.wiz_presets_offered({"instances": {}}))
        self.assertFalse(S.wiz_presets_offered(W.local()))
        with self.assertRaises(ValueError):
            S.wizard_apply_preset(S.wizard_draft_from_config(W.local()), W.local(), "keep")
        with self.assertRaises(ValueError):
            S.wizard_apply_preset({}, seeded(), "kids")

    def test_step_three_shows_what_each_sets(self):
        cfg = seeded()
        h = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("Start from a preset", h)
        self.assertEqual([k for k, _n, _w in S.WIZ_PRESETS], ["small", "smallest", "keep", "originals"])
        for _k, n, ws in S.WIZ_PRESETS:
            self.assertIn(S._e(n), h)
            for w in ws:
                self.assertIn(S._e(w), h)
            # 1.3.0 (U1-4): one plain sentence shows, the ladder's words are in the fold under it
            self.assertRegex(S.WIZ_PRESET_SAID[_k], r"\A[^0-9]{20,130}\Z")
            self.assertNotRegex(S.WIZ_PRESET_SAID[_k], r"x26|QxR|rank|guards|ladder")
            self.assertIn(f"<b>{S._e(n)}</b><span class=mut>{S._e(S.WIZ_PRESET_SAID[_k])}", h)
            self.assertLess(h.index(S._e(S.WIZ_PRESET_SAID[_k])), h.index("What it sets", h.index(f"<b>{S._e(n)}</b><span")))
        self.assertIn("name=go value=preset", h)
        self.assertIn("3,700", h)
        self.assertNotIn("Start from a preset", S._wiz_taste(S.wizard_draft_from_config(W.local()), W.ctx(W.local())))


class Fill(unittest.TestCase):
    def test_smallest_is_todays_default(self):
        cfg = seeded()
        d0 = S.wizard_draft_from_config(cfg)
        d = S.wizard_apply_preset(d0, cfg, "small")
        self.assertEqual((d["files"], d["lossless"], d["originals"], d["preset"]), ("small", True, "no", "small"))
        self.assertEqual(d["libs"], d0["libs"])                 # no library's pick changes

    def test_the_old_preset_keeps_its_key_under_its_honest_name(self):
        self.assertEqual(S.WIZ_PRESETS[0][:2], ("small", "Best encoders, still small"))
        for _k, n, ws in S.WIZ_PRESETS:
            self.assertNotIn("Smallest good files", n + " ".join(ws))

    def test_smallest_files_goes_only_to_the_libraries_picked(self):
        cfg = seeded()
        d = S.wizard_apply_preset(S.wizard_draft_from_config(cfg), cfg, "smallest")
        self.assertEqual((d["files"], d["lossless"], d["preset"]), ("smallest", False, "smallest"))
        h = S._wiz_taste(d, W.ctx(cfg))
        self.assertIn("<input type=checkbox name='sm~radarr' value=on checked>", h)
        self.assertNotIn("sm~radarr-4k", h)
        form = {"files": "smallest", "originals": "no", "mode~radarr": "tiered", "mode~sonarr": "tiered", "llshown": "1",
                "smshown~radarr": "1", "smshown~sonarr": "1", "sm~sonarr": "on", "smshown~sonarr-anime": "1",
                "sm~sonarr-anime": "on"}
        d = S.wizard_clean({"draft": S.wizard_update(3, form, d, W.ctx(cfg))})["draft"]
        self.assertEqual(S.wiz_small_libs(d, cfg), ["sonarr"])       # radarr unticked, the anime one stays Read only
        new, _f, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertTrue(S.small_files_on(new["instances"]["sonarr"]))
        for n in ("radarr", "radarr-4k", "sonarr-anime"):
            self.assertFalse(S.small_files_on(new["instances"][n]), n)
            self.assertNotIn("large264", new["instances"][n])
        words = [w for w in S.wizard_words(d, cfg) if "Smallest files" in w]
        self.assertTrue(any(w.startswith("sonarr: Smallest files. The smallest x265 encodes win") for w in words), words)
        self.assertFalse(any(w.startswith("radarr:") for w in words), words)
        # the old preset gives what it gave: no library gets a key of it
        d1 = S.wizard_update(3, dict(form, files="small"), S.wizard_apply_preset(S.wizard_draft_from_config(cfg), cfg, "small"), W.ctx(cfg))
        new, _f, _e = S.wizard_preview(d1, cfg)
        self.assertFalse(any(S.small_files_on(i) for i in new["instances"].values()))

    def test_an_existing_setup_never_gets_it_from_here(self):
        cfg = W.local()
        with self.assertRaises(ValueError):
            S.wizard_update(3, {"files": "smallest", "originals": "no"}, S.wizard_draft_from_config(cfg), W.ctx(cfg))
        libs = {"radarr": {"mode": "tiered", "small": True}}
        self.assertEqual(S.wiz_small_libs({"files": "smallest", "libs": libs}, seeded()), ["radarr"])
        self.assertEqual(S.wiz_small_libs({"files": "smallest", "libs": libs}, cfg), [])

    def test_keep_offers_keep_on_managed_libraries_only_when_new(self):
        cfg = seeded()
        d = S.wizard_apply_preset(S.wizard_draft_from_config(cfg), cfg, "keep")
        d = S.wizard_update(3, {"files": d["files"], "originals": "no", "mode~radarr": "tiered",
                                "llshown": "1", "lossless": "on"}, d, W.ctx(cfg))
        self.assertEqual(d["files"], "keep")
        forms = S.wizard_forms(d, cfg)
        more = [f for f in forms if any(k.startswith("vkshown~") for k in f)]
        self.assertTrue(more)
        self.assertEqual(more[0].get("vk~radarr~0"), "Keep")
        self.assertNotIn("vkshown~radarr-4k", more[0])             # a 4K library gets no copies
        words = S.wizard_words(d, cfg)
        self.assertTrue(any("radarr: Keep this copy is offered" in w for w in words))
        self.assertTrue(any("Started from the preset Keep big x264 / lossless" in w for w in words))
        new, _f, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertIn("Keep", new["instances"]["radarr"]["features"]["variants"])
        self.assertIn("Lossless", new["instances"]["radarr"]["features"]["variants"])
        h = S._wiz_taste(d, W.ctx(cfg))
        self.assertIn("name=files value=keep", h)
        self.assertIn(S._e(S.WIZ_FILES_KEEP[0]), h)
        # an existing config: the same answer changes nothing library-wide
        cfg2 = W.local()
        d2 = S.wizard_update(3, {"files": "keep", "originals": "no"}, S.wizard_draft_from_config(cfg2), W.ctx(cfg2))
        self.assertEqual(S.wizard_forms(d2, cfg2), [])

    def test_originals_picks_managed_anime_where_suggested(self):
        cfg = seeded()
        d = S.wizard_apply_preset(S.wizard_draft_from_config(cfg), cfg, "originals")
        self.assertEqual(d["libs"]["sonarr-anime"]["mode"], "anime")
        self.assertEqual(d["originals"], "no")                  # language guards on
        self.assertNotEqual(d["libs"].get("radarr", {}).get("mode"), "anime")


class Page(W.Page):
    def test_fill_in_a_preset_then_review_still_confirms(self):
        cfg = seeded()
        self.start(cfg)
        c, _, h = self.post({"step": "3", "go": "preset", "preset": "keep", "files": "small", "originals": "no"})
        self.assertEqual(c, 303)
        self.assertTrue(h["Location"].startswith("/wizard?step=3&msg="))
        st = self.state()
        self.assertEqual((st["draft"]["preset"], st["draft"]["files"]), ("keep", "keep"))
        with open(self.svc.config_path) as fh:
            self.assertEqual(json.load(fh).get("_seeded_by"), "optimizearr 1.1.1")     # nothing saved yet
        body = self.req("GET", "/wizard?step=3", self.h)[1].decode()
        self.assertIn("Filled in from <b>Keep big x264 / lossless</b>", body)

    def test_next_with_another_preset_fills_it_in(self):
        # 1.1.1: a preset picked and Next pressed (not Fill in this preset) is filled in, and step 3 shown again
        cfg = seeded()
        self.start(cfg)
        c, _, h = self.post({"step": "3", "go": "next", "preset": "keep", "files": "small", "originals": "no"})
        self.assertEqual(c, 303)
        self.assertTrue(h["Location"].startswith("/wizard?step=3&msg="), h["Location"])
        st = self.state()
        self.assertEqual((st["draft"]["preset"], st["draft"]["files"]), ("keep", "keep"))
        # the same preset again (or the first one, untouched): Next goes on
        c, _, h = self.post({"step": "3", "go": "next", "preset": "keep", "files": "keep", "originals": "no"})
        self.assertTrue(h["Location"].startswith("/wizard?step=4"), h["Location"])

    def test_picked_helper(self):
        cfg = seeded()
        d = S.wizard_draft_from_config(cfg)
        self.assertIsNone(S.wiz_preset_picked(3, {"preset": "small"}, d, cfg))
        self.assertEqual(S.wiz_preset_picked(3, {"preset": "keep"}, d, cfg), "keep")
        self.assertIsNone(S.wiz_preset_picked(4, {"preset": "keep"}, d, cfg))
        self.assertIsNone(S.wiz_preset_picked(3, {"preset": "kids"}, d, cfg))
        self.assertIsNone(S.wiz_preset_picked(3, {"preset": "keep"}, d, W.local()))     # an existing config

    def test_anime_preset_says_when_no_library_is_anime(self):
        cfg = W.local(_seeded_by="optimizearr 1.1.1")
        d = S.wizard_draft_from_config(cfg)
        self.assertEqual(S.wiz_anime_libs(d, cfg), [])
        self.assertIn(S._e(S.WIZ_NO_ANIME), S._wiz_taste(d, W.ctx(cfg)))
        self.assertNotIn(S._e(S.WIZ_NO_ANIME), S._wiz_taste(S.wizard_draft_from_config(seeded()), W.ctx(seeded())))

    def test_refused_on_an_existing_config(self):
        self.start(W.local())
        c, _, h = self.post({"step": "3", "go": "preset", "preset": "keep", "files": "small", "originals": "no"})
        self.assertIn("error=", h["Location"])


if __name__ == "__main__":
    unittest.main()
