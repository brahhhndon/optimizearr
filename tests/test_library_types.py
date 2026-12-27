"""Library types on the setup wizard's step 3 and Settings → Libraries: Read only, Language guards only, Managed,
Managed (4K) (mode addon + the uhd pack) and Managed (anime) (mode addon + the anime pack), each offered where it
fits, suggested where it is the safe choice, refused where it isn't, and said in plain words on every confirm. Also
the unsafe-choice fixes around them: the uhd pack on a 1080p library, Managed on an anime library, TRaSH size presets
on a Managed library, Leaving Soon without Tautulli, the Schedule's write ticks, Require x264 counts and the Profiles
language choice. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, io, json, os, shutil, sys, tempfile, types, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402
import test_packs as P  # noqa: E402


def loads(cfg):
    """the arrtool model takes this config (raises Abort if not)"""
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        return T.Model(config_path=p, need_overlay=False)


def anime_cfg():
    c = W.fixture()
    c["instances"]["sonarr-anime"] = {"app": "sonarr", "mode": "protect", "url": "http://sonarr-anime:8989",
                                      "api_key_env": "SONARR_ANIME_API_KEY"}
    return c


class Kinds(unittest.TestCase):
    def test_kind_of_each_config_shape(self):
        self.assertEqual(S.lib_kind({"mode": "protect"}), "protect")
        self.assertEqual(S.lib_kind({"mode": "tiered", "ladder": "tv"}), "tiered")
        self.assertEqual(S.lib_kind({"mode": "addon"}), "addon")
        self.assertEqual(S.lib_kind({"mode": "addon", "pack": "uhd"}), "uhd")
        self.assertEqual(S.lib_kind({"mode": "addon", "pack": "anime"}), "anime")
        self.assertIsNone(S.lib_kind({"mode": "ladder"}))               # set in the config file only
        self.assertIsNone(S.lib_kind({"mode": "addon", "pack": "8k"}))
        self.assertEqual(S.inst_mode_words({"mode": "addon", "pack": "uhd"}), "Managed (4K)")

    def test_offered_where_it_fits(self):
        self.assertEqual([k for k, _ in S.kinds_offered("radarr-4k", {"app": "radarr"})],
                         ["protect", "addon", "tiered", "uhd"])
        self.assertTrue(dict(S.kinds_offered("radarr-4k", {"app": "radarr"}))["tiered"])     # grayed, with why
        self.assertEqual([k for k, _ in S.kinds_offered("sonarr-anime", {"app": "sonarr"})],
                         ["protect", "addon", "tiered", "anime"])
        # anime is offered on any 1080p library (a library holding anime may have any name), suggested only by name
        self.assertIn("anime", dict(S.kinds_offered("radarr", {"app": "radarr"})))
        # 4K by its profiles, and a 4K-looking name that is really 1080p
        self.assertIn("uhd", dict(S.kinds_offered("films", {"app": "radarr", "score_profiles": ["Ultra-HD"]})))
        self.assertNotIn("uhd", dict(S.kinds_offered("radarr-4k", {"app": "radarr", "uhd": False})))

    def test_refusals(self):
        cfg = W.fixture()
        r = lambda n, i, m, p: S.kind_refusal(n, i, m, p, cfg)  # noqa: E731
        self.assertIn("1080p ladder would block HDR", r("radarr-4k", {"app": "radarr"}, "tiered", None))
        self.assertIn("Managed (4K) is for a 4K library", r("radarr", {"app": "radarr"}, "addon", "uhd"))
        self.assertIn("for a 4K library use Managed (4K)", r("radarr-4k", {"app": "radarr"}, "addon", "anime"))
        self.assertIsNone(r("radarr-4k", {"app": "radarr"}, "addon", "uhd"))
        self.assertIsNone(r("sonarr-anime", {"app": "sonarr"}, "addon", "anime"))
        self.assertIn("no ladder", S.kind_refusal("radarr", {"app": "radarr"}, "addon", "anime", {"ladders": {}}))


class Model(unittest.TestCase):
    def cfg(self, name, **i):
        c = P.pack_config()
        c["instances"] = {name: dict({"app": "radarr", "mode": "addon", "pack": "uhd", "url": "http://x",
                                      "api_key_env": "X_API_KEY"}, **i)}
        return c

    def test_uhd_pack_refused_on_a_1080p_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, extra in (("radarr", {}), ("radarr-4k", {"uhd": False})):
                with self.subTest(name=name), self.assertRaises(T.Abort) as e:
                    P.model_for(self.cfg(name, **extra), tmp)
                self.assertIn('names "pack": "uhd" but is not a 4K library', str(e.exception))
            P.model_for(self.cfg("radarr-4k"), tmp)                         # 4K by name
            P.model_for(self.cfg("films", uhd=True), tmp)                   # 4K by its own key
        self.assertFalse(T.uhd_pack_fits("radarr", {"pack": "uhd"}))        # the pack alone doesn't make it 4K


class SetMode(unittest.TestCase):
    def test_packs_written_and_taken_out(self):
        c = W.fixture()
        S.set_library_mode(c, "radarr-4k", "addon", None, "uhd")
        i = c["instances"]["radarr-4k"]
        self.assertEqual((i["mode"], i["pack"], i["features"]), ("addon", "uhd", {"language_blocks": True}))
        self.assertNotIn("uhd", i)                                         # its name already says 4K
        loads(c)
        S.set_library_mode(c, "radarr-4k", "protect", None)
        self.assertNotIn("pack", c["instances"]["radarr-4k"])
        c["instances"]["films"] = {"app": "radarr", "mode": "protect", "score_profiles": ["Ultra-HD"]}
        S.set_library_mode(c, "films", "addon", None, "uhd")
        self.assertNotIn("uhd", c["instances"]["films"])                 # 4K by its profiles: one rule reads them
        loads(c)


class One4KRule(unittest.TestCase):
    """the page, the config check and plan use arrtool.is_4k_conf: a library 4K by its scored profiles is refused as
    Managed by all three"""
    def cfg(self):
        c = W.fixture()
        c["instances"]["films"] = {"app": "radarr", "mode": "tiered", "ladder": next(iter(c["ladders"])),
                                   "score_profiles": ["Ultra-HD"], "url": "http://films:7878",
                                   "api_key_env": "FILMS_API_KEY"}
        return c

    def test_page_model_and_plan_agree(self):
        c = self.cfg()
        i = c["instances"]["films"]
        self.assertTrue(T.is_4k_conf("films", i))
        self.assertTrue(S.library_is_4k("films", i))
        self.assertIn("4K", S.kind_refusal("films", i, "tiered", None, c))
        with self.assertRaises(T.Abort) as cm:
            loads(c)
        self.assertIn("is a 4K library", str(cm.exception))
        m = types.SimpleNamespace(inst=lambda n: i)
        with self.assertRaises(T.Abort):
            T.plan_instance(m, "films", "radarr", {})
        self.assertTrue(T.is_4k("films", m))
        mixed = dict(i, score_profiles=["HD-1080p", "Ultra-HD"])        # a 1080p library that also scores Ultra-HD
        self.assertFalse(T.is_4k_conf("films", mixed))
        self.assertFalse(S.library_is_4k("films", mixed))
        i["uhd"] = False                                                 # really 1080p: said in the config
        self.assertFalse(T.is_4k_conf("films", i))
        self.assertIsNone(S.kind_refusal("films", i, "tiered", None, c))
        loads(c)

    def test_anime_made_managed_keeps_dual_audio_and_hi10p(self):
        c = anime_cfg()
        S.set_library_mode(c, "sonarr-anime", "tiered", "tv")
        f = c["instances"]["sonarr-anime"]["features"]
        self.assertIs(f["language_guards"], False)
        self.assertIs(f["codec_rules"], False)
        fresh = c
        c = anime_cfg()
        c["instances"]["sonarr-anime"]["features"] = {"language_guards": True, "codec_rules": True}
        S.set_library_mode(c, "sonarr-anime", "tiered", "tv")              # a features block already there
        # 1.1.2 (batch G, item 5): a features block the owner already has is theirs and is kept; the anime rule is
        # written only on a block made then (tests/test_r112_g_settings.py)
        self.assertEqual(c["instances"]["sonarr-anime"]["features"], {"language_guards": True,
                                                                       "codec_rules": True})
        c = fresh
        w = " ".join(S.managed_features_words("sonarr-anime", {"app": "sonarr"},
                                              S.managed_feats(anime_cfg(), "sonarr-anime")))
        self.assertIn("anime, so the language guards and codec rules stay off", w)
        self.assertNotIn("codec rules (AV1", w)
        # and with the guards off, the real dual-audio and Hi10P anime titles aren't refused
        m = loads(c)
        cfs = list(T.Builder(m, "sonarr-anime").build()["cfs"].values())
        for t in ("[Judas] Frieren - S01E05 [1080p][HEVC x265 10bit][Dual-Audio]",
                  "Frieren.S01E05.1080p.BluRay.x264.10bit.Dual.Audio.FLAC-Vodes"):
            hit = T.evaluate(cfs, t, "sonarr", size_gib=2)
            self.assertFalse({"Dual audio (English title)", "Dual audio (extra language)", "x264 10-bit (block)"}
                             & set(hit), (t, hit))


class Wizard(unittest.TestCase):
    def test_step3_rows_and_suggestions(self):
        cfg = anime_cfg()
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        # saved Read only (not a first-start config) is a pick: no Suggested pill pulls it away
        self.assertNotIn("name='mode~radarr-4k' value=uhd> Managed (4K)</label> <span class='pill p-ok'>", html)
        cfg["_seeded_by"] = "x"
        html = S._wiz_taste(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("name='mode~radarr-4k' value=uhd> Managed (4K)</label> <span class='pill p-ok'>Suggested", html)
        self.assertIn("name='mode~sonarr-anime' value=anime> Managed (anime)</label> <span class='pill p-ok'>"
                      "Suggested", html)
        self.assertNotIn("name='mode~radarr' value=uhd", html)             # 4K only on a 4K library
        self.assertNotIn("name='mode~radarr-4k' value=anime", html)
        self.assertEqual(S.wiz_suggest("sonarr-anime", "sonarr", {"app": "sonarr"}, cfg)[0], "anime")
        self.assertEqual(S.wiz_suggest("radarr-4k", "radarr", {"app": "radarr"}, cfg)[0], "uhd")

    def test_step3_refuses_what_it_doesnt_offer(self):
        cfg = anime_cfg()
        d = S.wizard_draft_from_config(cfg)
        with self.assertRaisesRegex(ValueError, "Managed \\(4K\\) is for a 4K library"):
            S.wizard_update(3, {"files": "small", "originals": "no", "mode~radarr": "uhd"}, d, W.ctx(cfg))
        with self.assertRaisesRegex(ValueError, "for a 4K library use Managed \\(4K\\)"):
            S.wizard_update(3, {"files": "small", "originals": "no", "mode~radarr-4k": "anime"}, d, W.ctx(cfg))

    def test_save_review_and_model(self):
        cfg = anime_cfg()
        d = S.wizard_update(3, {"files": "small", "originals": "no", "mode~radarr-4k": "uhd",
                                "mode~sonarr-anime": "anime"}, S.wizard_draft_from_config(cfg), W.ctx(cfg))
        new, forms, err = S.wizard_preview(d, cfg)
        self.assertIsNone(err)
        self.assertEqual((new["instances"]["radarr-4k"]["mode"], new["instances"]["radarr-4k"]["pack"]),
                         ("addon", "uhd"))
        self.assertEqual(new["instances"]["sonarr-anime"]["pack"], "anime")
        loads(new)
        words = " ".join(S.wizard_words(d, cfg))
        self.assertIn("radarr-4k: Managed (4K) (nothing is changed in it until you review a plan", words)
        self.assertIn("Dolby Vision without an HDR10 layer is refused", words)
        self.assertIn("set each anime series' type to Anime", words)
        g = S.wizard_groups(d, cfg)
        self.assertIn(("Managed (4K)", ["radarr-4k"]), g["modes"])
        self.assertIn(("Managed (anime)", ["sonarr-anime"]), g["modes"])
        prof = S._wiz_profiles(d, W.ctx(cfg))
        self.assertIn("<b>radarr-4k</b> <span class=mut>· Radarr · Managed (4K)</span>", prof)   # Round 26 J16
        self.assertIn("Managed (anime): its own formats, profiles and qualities stay", prof)


class Libraries(unittest.TestCase):
    def svc(self, cfg):
        svc = S.Service.__new__(S.Service)
        svc.cfg = cfg
        svc.pending_edits = lambda: []
        return svc

    def test_select_offers_each_type_where_it_fits(self):
        cfg = anime_cfg()
        modes = {n: {"mode": i.get("mode"), "ladder": i.get("ladder"), "app": i.get("app"), "pack": i.get("pack"),
                     "kind": S.lib_kind(i), "offered": S.kinds_offered(n, i), "anime": S._wiz_anime(n)}
                 for n, i in cfg["instances"].items()}
        k4 = S.libraries_mode_select("radarr-4k", modes["radarr-4k"], ["standard", "tv"])
        self.assertIn("<option value='addon:uhd'>Managed (4K)</option>", k4)
        self.assertIn("disabled>Managed (1080p only, not for 4K)", k4)
        # saved Read only is the owner's pick: no Suggested pill pulls at it (2.F10); on a first-start config it
        # is suggested, as a neutral pill (2.11)
        self.assertNotIn("Suggested", k4)
        k4 = S.libraries_mode_select("radarr-4k", dict(modes["radarr-4k"], seeded=True), ["standard", "tv"])
        self.assertIn("<span class='pill p-mut'>Suggested</span> Managed (4K)", k4)
        an = S.libraries_mode_select("sonarr-anime", dict(modes["sonarr-anime"], seeded=True), ["standard", "tv"])
        self.assertIn("<option value='addon:anime'>Managed (anime)</option>", an)
        self.assertIn("Suggested</span> Managed (anime): the 1080p ladder and language guards would refuse", an)
        main = S.libraries_mode_select("radarr", modes["radarr"], ["standard", "tv"])
        self.assertIn("<option value='tiered:standard' selected>Managed</option>", main)
        self.assertNotIn("TV ladder", main)                                # the other app's ladder isn't offered
        self.assertNotIn("Suggested", main)
        self.assertNotIn("addon:uhd", main)
        self.assertIn("<option value=addon>Language guards only</option>", main)
        self.assertIn("<option value=protect>Read only</option>", main)

    def test_staged_and_saved_picks(self):
        cfg = anime_cfg()
        edits = S.library_mode_edits({"mode_radarr-4k": "addon:uhd", "mode_sonarr-anime": "addon:anime"}, cfg)
        self.assertEqual(edits, [{"kind": "mode", "instance": "radarr-4k", "mode": "addon", "ladder": None,
                                  "pack": "uhd"},
                                 {"kind": "mode", "instance": "sonarr-anime", "mode": "addon", "ladder": None,
                                  "pack": "anime"}])
        with self.assertRaisesRegex(ValueError, "Managed \\(4K\\) is for a 4K library"):
            S.library_mode_edits({"mode_radarr": "addon:uhd"}, cfg)
        with self.assertRaisesRegex(ValueError, "Managed \\(4K\\) is for a 4K library"):
            S.config_mutation({"section": "general", "tab": "libraries", "mode_radarr": "addon:uhd"}, cfg)
        svc = self.svc(cfg)
        self.assertEqual(svc._mode_edit({"instance": "radarr-4k", "mode": "addon", "pack": "uhd"})["pack"], "uhd")
        with self.assertRaises(ValueError):
            svc._mode_edit({"instance": "radarr", "mode": "addon", "pack": "uhd"})
        txt = svc.mode_edit_words(edits[1])
        self.assertIn("sonarr-anime: Read only → Managed (anime), staged on Changes", txt)
        self.assertIn("set each anime series' type to Anime", txt)
        self.assertEqual(S._describe_edit(edits[0]), "radarr-4k: make it Managed (4K) (instances.json)")
        m, _w = S.config_mutation({"section": "general", "tab": "libraries", "mode_radarr-4k": "addon:uhd"}, cfg)
        work = copy.deepcopy(cfg)
        m(work)
        self.assertEqual(work["instances"]["radarr-4k"]["pack"], "uhd")
        loads(work)

    def test_glossary_lists_only_the_offered_types(self):
        for w in S.KIND_WORDS.values():
            self.assertIn(f"<dt>{w}</dt>", S.MODE_HELP)
        for internal in ("(tiered)", "(addon)", "(ladder)", "(config file: protect)", "<dt>Movie ladder"):
            self.assertNotIn(internal, S.MODE_HELP)
        self.assertIn("Pick this for", S.MODE_HELP)


class SmallestFiles(W.Page):
    """1.2.5: Settings → Libraries' Files: "Smallest files" for one Managed library, staged on Changes and never at once"""
    FORM = {"section": "general", "tab": "libraries"}

    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_it_writes_the_example_and_takes_out_only_that(self):
        with open(os.path.join(os.path.dirname(HERE), "config", "examples", "smallest-files.json"), encoding="utf-8") as fh:
            ex = json.load(fh)["instances"]
        for n in ("radarr", "sonarr"):
            c = W.fixture()
            c["instances"][n].update(score_overrides={"repack": 101}, thresholds={"minUpgradeFormatScore": 100})
            was = copy.deepcopy(c)
            S.set_small_files(c, n, "smallest")
            got = c["instances"][n]
            self.assertEqual(got["score_overrides"], dict(ex[n]["score_overrides"], repack=101))
            self.assertEqual(got["thresholds"], dict(ex[n]["thresholds"], minUpgradeFormatScore=100))
            self.assertIs(got["large264"], False)
            self.assertTrue(S.small_files_on(got))
            loads(c)
            S.set_small_files(c, n, "best")
            self.assertEqual(c, was)

    def test_a_score_put_back_on_the_ladder_leaves_a_way_out(self):
        """one score back to its default takes its key out: still Smallest files, and going back takes out the rest"""
        for n in ("radarr", "sonarr"):
            for gone in (("t3",), ("t3", "qxr", "small265", "stop")):
                c = W.fixture()
                was = copy.deepcopy(c)
                S.set_small_files(c, n, "smallest")
                i = c["instances"][n]
                for k in gone:
                    i.pop("thresholds") if k == "stop" else i["score_overrides"].pop(k)
                self.assertEqual(S.small_files_view(n, i)["value"], "smallest", (n, gone))
                self.assertNotIn("changed since", S.small_files_edit_words(n, i, "best"))
                S.set_small_files(c, n, "best")
                self.assertEqual(c, was, (n, gone))
        few = {"app": "sonarr", "mode": "tiered", "large264": False, "score_overrides": {"compact": 5200, "qxr": 3200}}
        self.assertFalse(S.small_files_on(few))                     # two scores like it are the owner's own

    def test_the_words_about_old_x265_files(self):
        """what the scores do (test_effective_ladder measures it): only a LEGACY265 file is left alone, an AI upscale isn't"""
        for app in ("radarr", "sonarr"):
            words = " ".join(S.small_files_what(app))
            self.assertIn("with no group name (labeled LEGACY265) stays too, unless its name says AI upscale", words)
            self.assertIn("names a group no rank lists can be replaced", words)

    def test_the_words_say_what_happens(self):
        for app in ("radarr", "sonarr"):
            i = dict(W.fixture()["instances"][app], features={"variants": ["Keep"]})
            words = S.small_files_edit_words(app, i, "smallest")
            for w in ("The plan counts the files", "x265 encodes from PSA, RARBG, iVy, Pahe", "such as YTS, stay last",
                      "not by the size of the file", "its score-drift guard holds such files", "so the library shrinks slowly", "under Held"):
                self.assertIn(w, words)
            self.assertNotIn("lists each file", words)
            self.assertNotIn("Titles on Efficient", words)
            self.assertNotIn("Titles on Lossless", words)
            words = S.small_files_edit_words(app, dict(i, features={"variants": ["Efficient", "Lossless"]}), "smallest")
            self.assertIn("Titles on Efficient keep their own stop", words)
            self.assertIn("Titles on Lossless keep their own rules", words)
            self.assertIn("can then be replaced again, by a second download", S.small_files_edit_words(app, i, "best"))

    def test_refused_over_the_owners_own_scores(self):
        for kw, word in (({"score_overrides": {"qxr": 3900}}, "x265 QxR"), ({"rank_places": {"megusta": "top"}}, "MeGusta"),
                         ({"thresholds": {"cutoffFormatScore": 5600}}, "where upgrades stop"),
                         ({"score_overrides": {"legacy265": 3000}}, "Legacy import x265"),
                         ({"large264": False}, "large264"), ({"mode": "protect"}, "Managed library only")):
            i = dict(W.fixture()["instances"]["sonarr"], **kw)
            self.assertIn(word, S.small_files_refusal("sonarr", i), kw)
        self.assertIn("4K", S.small_files_refusal("radarr-4k", dict(W.fixture()["instances"]["radarr"])))
        self.assertIsNone(S.small_files_view("radarr", {"app": "radarr", "mode": "protect"}))

    def test_a_pick_is_only_staged(self):
        self.start(W.local())
        before = self.live()
        page = self.req("GET", "/settings?tab=libraries", self.h)[1].decode()
        self.assertIn("<select name='files_radarr'", page)
        self.assertIn("<option value=best selected>Best encoders, still small</option>", page)
        self.assertNotIn("files_radarr-4k", page)
        form = dict(self.FORM, files_radarr="smallest", files_sonarr="best")
        c, body, _ = self.req("POST", S.CONFIG_POST, dict(self.h, Accept="text/html"), form)
        text = body.decode()
        self.assertEqual(c, 200)
        for w in ("Best encoders, still small → Smallest files, staged on Changes", "Picture quality goes down",
                  "only the app&#x27;s Recycle Bin can bring it back", "Titles on Keep stay as they are"):
            self.assertIn(w, text)
        self.assertEqual(self.svc.pending_edits(), [])
        c, _, h = self.req("POST", S.CONFIG_POST, dict(self.h, Accept="text/html"), dict(form, confirmed="1"))
        self.assertEqual(c, 303, h)
        self.assertEqual(self.live(), before)                              # the live config waits for Apply
        self.assertEqual(self.svc.pending_edits(), [{"kind": "files", "instance": "radarr", "value": "smallest"}])
        staged = self.svc.materialize(self.svc.pending_edits())[1]["instances"]
        self.assertTrue(S.small_files_on(staged["radarr"]))
        self.assertEqual(staged["sonarr"], before["instances"]["sonarr"])
        self.assertIn("radarr: rank its files for Smallest files", S.describe_edit(self.svc.pending_edits()[0]))
        page = self.req("GET", "/settings?tab=libraries", self.h)[1].decode()
        self.assertIn("staged on Changes</a> <span class=mut>now Best encoders, still small", page)
        self.assertEqual(self.req("GET", "/changes", self.h)[0], 200)

    def test_the_confirm_says_when_the_search_has_a_lowest_rank(self):
        self.start(W.local())
        e = {"kind": "files", "instance": "radarr", "value": "smallest"}
        self.assertNotIn("sweep_min_tier", self.svc.files_edit_words(e))
        self.svc.cfg.setdefault("decisions", {})["sweep_min_tier"] = "qxr"
        self.assertIn("Your upgrade search grabs only x265 QxR", self.svc.files_edit_words(e))

    def test_staged_with_the_other_changes(self):
        self.start(W.local())
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": 3800})
        with self.assertRaisesRegex(ValueError, r"x265 QxR.* Nothing was staged\.\Z"):
            self.svc.stage({"kind": "files", "instance": "radarr", "value": "smallest"})
        self.assertEqual(len(self.svc.pending_edits()), 1)
        self.svc.unstage(0)
        self.svc.stage({"kind": "files", "instance": "radarr", "value": "smallest"})
        self.svc.stage({"kind": "files", "instance": "radarr", "value": None})
        self.assertEqual(self.svc.pending_edits(), [])

    def test_going_back_names_what_you_changed_since(self):
        c = W.fixture()
        S.set_small_files(c, "sonarr", "smallest")
        c["instances"]["sonarr"]["score_overrides"]["qxr"] = 3300
        i = c["instances"]["sonarr"]
        self.assertTrue(S.small_files_on(i))
        self.assertIn("The ones you changed since go too: x265 QxR.", S.small_files_edit_words("sonarr", i, "best"))
        S.set_small_files(c, "sonarr", "best")
        self.assertNotIn("score_overrides", i)


class PlanNotes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def plan(self, model, name, app, profiles):
        cfs, _p, _f = P.owner_state(model, name, app)
        mem = T.MemArr(app, cfs, profiles, [], items=[], version="6.4.4" if app == "radarr" else "4.0.20")
        ops, _R = T.plan_instance(model, name, app, T.read_live(mem, app))
        return T.describe(ops)

    def prof(self, res):
        q = {"id": 1, "name": f"Q{res}", "resolution": res}
        return {"id": 1, "name": "P", "upgradeAllowed": True, "cutoff": 1, "minFormatScore": 0, "cutoffFormatScore": 0,
                "minUpgradeFormatScore": 1, "language": {"id": -1, "name": "Any"},
                "items": [{"quality": q, "allowed": True, "items": []}],
                "formatItems": [{"format": 1, "name": "My own format", "score": 50}]}

    def test_uhd_pack_on_1080p_profiles_and_anime_series_type(self):
        m = P.model_for(P.pack_config(), self.tmp)
        out = self.plan(m, "radarr-uhd", "radarr", [self.prof(1080)])
        self.assertIn("===== radarr-uhd (radarr, Managed (4K))", out)
        self.assertIn("!! the 4K pack is on, but none of the scored profiles", out)
        self.assertNotIn("!! the 4K pack", self.plan(m, "radarr-uhd", "radarr", [self.prof(2160)]))
        out = self.plan(m, "sonarr-anime", "sonarr", [self.prof(1080)])
        self.assertIn("===== sonarr-anime (sonarr, Managed (anime))", out)
        self.assertIn("set each anime series' type to Anime in Sonarr", out)
        self.assertNotIn("series' type", self.plan(m, "radarr-anime", "radarr", [self.prof(1080)]))

    def test_quality_sizes_above_the_x265_line(self):
        d = T.Model(config_path=W.FIXTURE, need_overlay=False).d
        self.assertTrue(T.size_min_refuses_x265(d, "Bluray-1080p", 50.8))       # TRaSH Movie
        self.assertFalse(T.size_min_refuses_x265(d, "Bluray-1080p", 25))
        self.assertFalse(T.size_min_refuses_x265(d, "Remux-1080p", 102))       # a remux isn't an encode
        cat = T.trash_catalog()
        movie = next(z for z in cat["radarr"]["sizes"] if z["name"] == "movie")
        uhd = next(z for z in cat["radarr"]["sizes"] if z["name"] == "sqp-uhd")
        anime = next(z for z in cat["radarr"]["sizes"] if z["name"] == "anime")
        self.assertIn("Bluray-1080p", S.trash_size_x265_hostile(movie))
        self.assertEqual(S.trash_size_fit(movie, "radarr", {"mode": "tiered"}),
                         "refuses small x265 encodes, so it isn't for a Managed library")
        self.assertEqual(S.trash_size_fit(movie, "radarr-4k", {"mode": "addon"}), "")
        self.assertIn("4K libraries only", S.trash_size_fit(uhd, "radarr", {"mode": "addon"}))
        self.assertEqual(S.trash_size_fit(anime, "radarr", {"mode": "tiered"}), "")
        html = S.render_trash_sizes(cat, {"radarr": ["radarr"], "sonarr": []}, {}, "", "",
                                    {"radarr": {"app": "radarr", "mode": "tiered"}})
        mv = html[html.index("ts-radarr-movie"):html.index("ts-radarr-sqp-streaming")]
        self.assertIn("can&#x27;t be staged: it refuses small x265 encodes", mv)        # said once, on the header
        self.assertEqual(mv.count("refuses small x265 encodes"), 1)
        self.assertNotIn("<button class=stg>Stage</button>", mv)

    def test_x264_text_losses_from_the_audit(self):
        m = T.Model(config_path=W.FIXTURE, need_overlay=False)
        snap = {"radarr": {"files": [{"codec": "x264", "name": "Heat.1995.1080p.BluRay.x264-NTb"},
                                     {"codec": "x264", "name": "Heat (1995) Bluray-1080p.mkv"},
                                     {"codec": "x265", "name": "Heat (1995).mkv"}]},
                "radarr-4k": {"files": [{"codec": "x264", "name": "x.mkv"}]}}       # Read only: not counted
        m.state_dir = tempfile.mkdtemp()                 # as the audit leaves it on disk
        self.addCleanup(shutil.rmtree, m.state_dir, True)
        T.write_snapshot(m, "snapshot-files.json.gz", snap)
        self.assertEqual(T.x264_text_losses(m), {"radarr": 1})
        self.assertIn("1 x264 file with no x264, h264 or AVC in the name (radarr)", S.x264_loss_words({"radarr": 1}))
        self.assertEqual(S.x264_loss_words({}), "")


class LeavingSoonPlays(unittest.TestCase):
    def cfg(self, **extra):
        c = W.fixture(plex={"url": "http://plex:32400"},
                      leaving_soon={"enabled": True, "libraries": {"radarr": {"section": "Movies",
                                                                              "watched_more_than_days": 365}}})
        c.update(extra)
        return c

    def test_plex_without_tautulli_says_so(self):
        self.assertTrue(S.ls_plex_owner_plays_only(self.cfg()))
        self.assertFalse(S.ls_plex_owner_plays_only(self.cfg(tautulli={"url": "http://t:8181"})))
        self.assertIn("only plays by the Plex account whose token this is count",
                      S.ls_delete_confirm_text("on", self.cfg()))
        self.assertNotIn("whose token", S.ls_delete_confirm_text("on", self.cfg(tautulli={"url": "http://t"})))
        html = S.render_leaving_soon({"enabled": True, "plex_owner_plays_only": True, "grace_days": 14})
        self.assertIn("<section class=warn><p>Without Tautulli, only plays by the Plex account", html)
        self.assertIn("Leaving Soon", S.INTEGRATION_WHAT["tautulli"])


class ScheduleWriteTicks(unittest.TestCase):
    def test_tick_shows_and_turning_it_on_is_a_danger_confirm(self):
        cfg = W.fixture(service={"jobs": {"qbit-tag": {"enabled": True, "every_hours": 6}}})
        f = {"section": "schedule", "en_qbit-tag": "on", "kind_qbit-tag": "every", "every_qbit-tag": "6",
             "apshown_qbit-tag": "1", "ap_qbit-tag": "on"}
        on = S.schedule_turning_on(f, cfg)
        self.assertIn(("qbit_tag_apply", "Tag torrents: set the tags"), on)
        self.assertIn("tags torrents in the torrent clients", S.schedule_danger_text(on))
        m, _w = S.config_mutation(f, cfg)
        work = copy.deepcopy(cfg)
        m(work)
        self.assertIs(work["service"]["jobs"]["qbit-tag"]["apply"], True)
        f.pop("ap_qbit-tag")                                                    # unticked: back to report only
        m, _w = S.config_mutation(f, work)
        m(work)
        self.assertNotIn("apply", work["service"]["jobs"]["qbit-tag"])
        self.assertEqual(S.schedule_turning_on(f, work), [])


class ProfilesLanguage(unittest.TestCase):
    def test_managed_radarr_shows_any_instead_of_a_choice(self):
        lb = {"instance": "radarr", "app": "radarr", "lang_any": True, "live": {}}
        html = S.profile_forms(lb)
        self.assertNotIn("name=language", html)
        self.assertIn("Set by Optimizearr to Any in the scored profiles", html)
        self.assertIn("name=language", S.profile_forms(dict(lb, lang_any=False)))
        svc = S.Service.__new__(S.Service)
        svc.cfg = W.fixture()
        with self.assertRaisesRegex(ValueError, "set to Any by Managed"):
            svc._profile_edit({"instance": "radarr", "section": "quality_profiles", "match": "HD-1080p",
                               "value": {"language": "Original"}})


class RulesWords(unittest.TestCase):
    def test_rules_cards_say_what_they_hold(self):
        html = S.render_integration_forms({"blocks": {}, "found": {}}, rules=True)
        self.assertIn("for each library its media server (Plex, Jellyfin or Emby), its library there and the rules "
                      "that put a title in. Exclusions and the other rules are set in the config file", html)
        self.assertNotIn("which titles go in", html)
        self.assertIn("An executable inside the download. At once", html)              # each category says what (K16: capital)
        self.assertIs(S.INTEGRATION_DEFAULTS["leaving_soon"]["efficient_first"]["enabled"], False)

    def test_internal_names_left_the_page_words(self):
        self.assertNotIn("(In the config file: protect, tiered, addon and ladder.)", str(S.GLOSSARY))
        self.assertNotIn("api_key_env", S.render_config_tab("general", {"instances": {}, "modes": {}, "ladders": [],
                                                                         "static": True}, True))
        for n in S.APPLY_TICK:
            self.assertIn("Settings → Schedule", S.job_label(n)[1], n)
            self.assertNotIn("its apply is on", S.job_label(n)[1], n)
        for n in S.PAUSE_JOB_NEEDS:                                  # 1.0.7: its page switch, said plainly
            self.assertIn("(Settings → Rules → Torrent jobs)", S.PAUSE_JOB_NEEDS[n])
            self.assertIn(f"qbit_writes.{n.replace('-', '_')} with enabled: true", S.PAUSE_JOB_KEYS[n])
        html = S.render_settings([], True, tab="schedule", view={"jobs": {"mover-pause": {}, "qbit-tag": {}},
                                                                 "instances": {}, "modes": {}, "ladders": []})
        self.assertIn("name='apshown_qbit-tag'", html)
        self.assertIn("qbit_writes.mover_pause with enabled: true", html)


class SchedulePostersPerNight(unittest.TestCase):
    def test_saved_blank_and_refused(self):
        cfg = W.fixture(service={"jobs": {"posters": {"enabled": True, "at": "03:20"}}})
        base = {"section": "schedule", "en_posters": "on", "kind_posters": "at", "at_posters": "03:20", "po_shown": "1"}
        m, _w = S.config_mutation(dict(base, po_per_night="800"), cfg)
        work = copy.deepcopy(cfg)
        m(work)
        self.assertEqual(work["service"]["jobs"]["posters"]["per_night"], 800)
        m, _w = S.config_mutation(dict(base, po_per_night=""), work)
        m(work)
        self.assertNotIn("per_night", work["service"]["jobs"]["posters"])
        for bad in ("0", "5001", "x"):
            with self.assertRaises(S.ScheduleFieldError):
                S.config_mutation(dict(base, po_per_night=bad), cfg)
        with self.assertRaises(ValueError):
            S.service_config({"service": {"jobs": {"verify": {"per_night": 5}}}})


if __name__ == "__main__":
    unittest.main()
