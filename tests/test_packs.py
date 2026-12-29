"""Opt-in preset packs (data/tiers.json "packs": uhd = 4K HDR/DV/Atmos, anime): fixtures for every pack format, the
scoring promises in each pack's checks, validation, and plan -> apply -> verify on in-memory arrs. Packs are off unless
an addon instance names one, so none of this touches the 1080p tiers."""
import copy, io, json, os, re, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

LADDER = ["prof", "sev", "sartre", "qxr", "taoe", "tigole", "mid", "midweb", "trusted265", "compact", "compact2",
          "fallback"]
PACKS = ("uhd", "anime")


def pack_config(extra=None):
    c = {"schema": 1, "connection": {"method": "static"}, "ladders": {"standard": LADDER}, "instances": {}}
    for app in ("radarr", "sonarr"):
        for pk in PACKS:
            c["instances"][f"{app}-{pk}"] = {"app": app, "mode": "addon", "pack": pk, "url": f"http://{app}-{pk}",
                                             "api_key_env": "X_API_KEY", "features": {"language_blocks": True}}
    if extra:
        extra(c)
    return c


def model_for(c, tmp):
    p = os.path.join(tmp, "instances.json")
    with open(p, "w") as fh:
        json.dump(c, fh)
    m = T.Model(config_path=p, overlay_path=os.path.join(tmp, "none.json"), need_overlay=False)
    m.state_dir = os.path.join(tmp, "state")
    return m


class PackBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = model_for(pack_config(), self.tmp)
        with open(os.path.join(HERE, "fixtures.json")) as fh:
            self.fx = json.load(fh)["packs"]

    def built(self, app, pk):
        return T.Builder(self.model, f"{app}-{pk}").build()


class PackFixtures(PackBase):
    def test_fixtures(self):
        fails = []
        for pk in PACKS:
            ch = self.model.d["packs"][pk]["checks"]
            for app in ("radarr", "sonarr"):
                R = self.built(app, pk)
                cfs = list(R["cfs"].values())
                for case in self.fx[pk][app]:
                    got = T.evaluate(cfs, case["t"], app, **case.get("ctx", {}))
                    for n in case.get("must", []) + case.get("not", []):
                        self.assertIn(n, R["cfs"], f"{pk}/{app} fixture names unknown format '{n}'")
                    fails += [f"{pk}/{app} MISSING {n!r} for {case['t']!r} (got {sorted(got)})"
                              for n in case.get("must", []) if n not in got]
                    fails += [f"{pk}/{app} UNEXPECTED {n!r} for {case['t']!r}" for n in case.get("not", []) if n in got]
                    for grp in ch["exclusive"]:
                        if len(got & set(grp)) > 1:
                            fails.append(f"{pk}/{app} {sorted(got & set(grp))} together for {case['t']!r}")
        self.assertFalse(fails, "\n" + "\n".join(fails))

    def test_every_pack_format_has_a_positive_and_a_negative_case(self):
        for pk in PACKS:
            for app in ("radarr", "sonarr"):
                R = self.built(app, pk)
                must = {n for c in self.fx[pk][app] for n in c.get("must", [])}
                nots = {n for c in self.fx[pk][app] for n in c.get("not", [])}
                for n in R["pack_cfs"]:
                    self.assertIn(n, must, f"{pk}/{app}: no fixture that must match '{n}'")
                    self.assertIn(n, nots, f"{pk}/{app}: no fixture that must not match '{n}'")

    def test_verify_titles_match_offline(self):
        for pk in PACKS:
            for app in ("radarr", "sonarr"):
                R = self.built(app, pk)
                base = "Barbershop.2002" if app == "radarr" else "Barbershop"
                for t, must, no in self.model.d["packs"][pk]["verify"][app]:
                    got = T.evaluate(list(R["cfs"].values()), t.format(base=base), app)
                    self.assertLessEqual(set(must), got, t)
                    self.assertFalse(got & set(no), t)

    def test_regexes_compile(self):
        import re
        for pk in PACKS:
            for app in ("radarr", "sonarr"):
                for c in self.built(app, pk)["cfs"].values():
                    for s in c["specifications"]:
                        if isinstance(T.sval(s), str):
                            re.compile(T.sval(s), re.I)
                            self.assertNotIn("(?P<", T.sval(s))


class PackData(PackBase):
    def test_every_format_names_its_trash_source(self):
        for pk in PACKS:
            for e in self.model.d["packs"][pk]["formats"]:
                if e["trash"] is None:                       # our own format, not one of TRaSH's
                    self.assertTrue(e["why"].startswith("POLICY: not in TRaSH"), e["name"])
                    continue
                self.assertTrue(e["trash"]["file"].startswith("docs/json/{app}/cf/"), e["name"])
                self.assertTrue(e["trash"]["trash_id"], e["name"])
                self.assertIn("score", e["trash"], e["name"])
                self.assertTrue(e.get("why"), e["name"])
                ours = e["score"] if e.get("score") is not None else None
                if ours is not None and ours != e["trash"]["score"]:
                    self.assertTrue(e["why"].startswith("POLICY"), f"{e['name']}: differs from TRaSH, why must say POLICY")

    def test_packs_are_drafts_and_off_by_default(self):
        for pk in PACKS:
            self.assertEqual(self.model.d["packs"][pk]["status"], "draft")
        ex = T.Model(config_path=os.path.join(ROOT, "config", "instances.example.json"), need_overlay=False)
        for n in ex.c["instances"]:
            self.assertIsNone(T.Builder(ex, n).build().get("pack"), n)

    def test_scores_and_thresholds(self):
        R = self.built("radarr", "uhd")
        S = R["scores"]
        self.assertEqual((S["Remux Tier 01"], S["UHD Bluray Tier 01"], S["WEB Tier 01"]), (1950, 1800, 1700))
        self.assertEqual((S["DV Boost"], S["HDR"], S["HDR10+ Boost"]), (1000, 500, 100))
        self.assertEqual(S["DV (w/o HDR fallback)"], -10000)
        self.assertEqual(S["IMAX Enhanced"], 800)
        self.assertEqual(S["HLG"] + S["HDR"], 0)                 # HLG-only ranks like SDR, not refused
        self.assertLess(S["TrueHD ATMOS"], R["thresholds"]["minUpgradeFormatScore"])
        self.assertEqual(self.built("sonarr", "uhd")["scores"]["Remux Tier 01"], 1900)
        A = self.built("sonarr", "anime")
        self.assertEqual(A["scores"]["Anime BD Tier 01"], 1400)
        self.assertEqual(A["scores"]["Remux Tier 01"], 975)
        self.assertEqual(A["thresholds"], {"minFormatScore": -1000, "cutoffFormatScore": 10000, "minUpgradeFormatScore": 1})

    def score_of(self, app, t, **ctx):
        R = self.built(app, "uhd")
        got = T.evaluate(list(R["cfs"].values()), t, app, **ctx)
        return sum(R["scores"][n] for n in got if n in R["pack_cfs"])

    def test_an_mp4_release_loses_to_the_same_one_in_mkv_only(self):
        """1.2.6: 125 is HDR10+ Boost and one upgrade step, so MKV wins even without HDR10+, and a release that is worse
        by more (no Dolby Vision, no listed group) still loses to the MP4"""
        for app, h in (("radarr", "Movie.2019"), ("sonarr", "Show.S01E01")):
            step = self.built(app, "uhd")["thresholds"]["minUpgradeFormatScore"]
            for g in ("GRP", "FLUX"):
                mp4 = self.score_of(app, f"{h}.2160p.AMZN.WEB-DL.DV.HDR10+.DDP5.1.Atmos.H265.MP4-{g}")
                self.assertEqual(mp4 + 125, self.score_of(app, f"{h}.2160p.AMZN.WEB-DL.DV.HDR10+.DDP5.1.Atmos.H265-{g}"))
                self.assertGreaterEqual(self.score_of(app, f"{h}.2160p.AMZN.WEB-DL.DV.HDR.DDP5.1.Atmos.H265-{g}"), mp4 + step)
                self.assertGreater(mp4, self.score_of(app, f"{h}.2160p.AMZN.WEB-DL.HDR10+.DDP5.1.Atmos.H265-{g}") + step)
            self.assertGreater(self.score_of(app, f"{h}.2160p.WEB-DL.DV.HDR.H265.MP4-FLUX"),
                               self.score_of(app, f"{h}.2160p.WEB-DL.DV.HDR.H265-GRP") + step)

    def test_the_mp4_penalty_refuses_nothing(self):
        for app, h in (("radarr", "Movie.2019"), ("sonarr", "Show.S01E01")):
            low = self.built(app, "uhd")["thresholds"]["minFormatScore"]
            for v in ("", "SDR.", "HLG.", "HDR.HLG.", "HLG.HDR10.", "HDR.", "HDR10.", "HDR10+.", "HDR10Plus.", "PQ.", "DV.HDR.",
                      "HULU.DV.", "DoVi.HDR10."):
                for a in ("H.265", "DDP5.1.Atmos.H.265"):
                    self.assertGreaterEqual(self.score_of(app, f"{h}.2160p.WEB-DL.{v}{a}.MP4-GRP"), low, (app, v, a))

    def test_an_mp4_file_never_scores_under_its_own_release(self):
        """a file that scored lower than its release would make the app get the same release again"""
        for app, h, x in (("radarr", "Movie.2019", "Movie (2019) "), ("sonarr", "Show.S01E01", "Show - S01E01 ")):
            tail = "2160p.AMZN.WEB-DL.DV.HDR.DDP5.1.H265"
            for rel in (f"{h}.{tail}.MP4-GRP", f"{h}.{tail}-GRP", f"{h}.{tail}.MP4", f"{h}.{tail}.MP4-GRP.mp4", f"{h} {tail} MP4 [GRP]"):
                for ext in (".mkv", ".mp4"):
                    for fn in (f"{x}[AMZN WEBDL-2160p][DV HDR10][EAC3 5.1][h265]-GRP{ext}", (rel[:-4] if rel.endswith(".mp4") else rel) + ext):
                        self.assertGreaterEqual(self.score_of(app, rel, filename=fn), self.score_of(app, rel), (rel, fn))

    # every way a release writes HDR or Dolby Vision, and what a 4K library reads in it: the formats of a WEB release
    # (a Blu-ray with Dolby Vision always has the HDR10 layer). 1.3.0 (119, C2-4): the 1080p block reads the same names
    DV_HDR = ("DV.HDR", "DV.HDR10", "DoVi.HDR10", "DVHDR", "DVHDR10", "DoViHDR10", "HDRDV", "HDR10DV", "HDR10.DV", "DolbyVisionHDR",
              "DVP7", "DVP8", "DoVi8", "DoViP8")
    DV_HDR_PLUS = ("DV.HDR10+", "DVHDR10+", "DVHDR10P", "DVHDR10Plus", "HDR10PlusDV", "HDR10+DV", "HDR10P.DV")
    DV_ONLY = ("DV", "DoVi", "Dolby.Vision", "DolbyVision", "DVP5", "DV5", "DVp5", "DoVi5", "DoViP5")
    HDR_ONLY = ("HDR", "HDR10", "HDRVivid", "PQ", "PQ10")
    HDR_PLUS = ("HDR10+", "HDR10P", "HDR10Plus")
    HLG = ("HLG", "HLG10")

    def test_every_hdr_and_dolby_vision_name_is_read_the_same_everywhere(self):
        block = re.compile(self.model.rx("hdr"), re.I)
        dv, hdr, plus = {"DV Boost"}, {"HDR"}, {"HDR10+ Boost"}
        picture = dv | hdr | plus | {"HLG", "DV (w/o HDR fallback)", "SDR (no WEBDL)"}
        for app, h in (("radarr", "Movie.2019"), ("sonarr", "Show.S01E01")):
            cfs = list(self.built(app, "uhd")["cfs"].values())
            for words, web, disc in ((self.DV_HDR, dv | hdr, dv | hdr), (self.DV_HDR_PLUS, dv | hdr | plus, dv | hdr | plus),
                                     (self.DV_ONLY, dv | {"DV (w/o HDR fallback)"}, dv | hdr), (self.HDR_ONLY, hdr, hdr),
                                     (self.HDR_PLUS, hdr | plus, hdr | plus), (self.HLG, hdr | {"HLG"}, hdr | {"HLG"}),
                                     (("SDR", "10bit", "DVDRip", "DVB", "Advent"), set(), {"SDR (no WEBDL)"})):
                for w in words:
                    for src, want in (("WEB-DL", web), ("BluRay", disc)):
                        t = f"{h}.2160p.{src}.{w}.DDP5.1.H.265.MP4-GRP"
                        with self.subTest(t=t):
                            got = T.evaluate(cfs, t, app)
                            self.assertEqual(got & picture, want)
                            self.assertEqual("MP4 release" in got, bool(want & (dv | hdr)) and "HLG" not in want)
                            self.assertEqual(bool(block.search(t)), bool(want & (dv | hdr)))

    def test_anime_drops_the_dual_audio_guards(self):
        for app in ("radarr", "sonarr"):
            names = set(self.built(app, "anime")["cfs"])
            self.assertFalse(names & {"Dual audio (extra language)", "Dual audio (English title)",
                                      "Language code tag (not original)", "Polish voice-over (block)"})
            self.assertLessEqual({"Foreign dub (RU/UA)", "Not original language"}, names)
            # 1.3.0 (S13-5): MULTi on an anime release means Japanese and more, elsewhere it is still refused
            for pack, want in (("anime", False), ("uhd", True)):
                got = T.evaluate(list(self.built(app, pack)["cfs"].values()), "Orchard.Knights.S01E05.MULTi.1080p.WEB-DL.H.264-VARYG",
                                 app, languages=["Japanese"], original="Japanese")
                self.assertEqual("Foreign dub (RU/UA)" in got, want, (app, pack))
            uhd = set(self.built(app, "uhd")["cfs"])
            self.assertLessEqual(set(T.ADDON_LANGUAGE + T.ADDON_LANGUAGE_BLOCKS), uhd)

    def test_language_conditions_carry_except_language(self):
        da = self.built("sonarr", "anime")["cfs"]["Anime Dual Audio"]
        for s in da["specifications"]:
            if s["implementation"] == "LanguageSpecification":
                self.assertEqual(T.fval(s, "exceptLanguage"), False)

    def test_sources_map_per_app(self):
        r = self.built("radarr", "uhd")["cfs"]["WEB Tier 01"]
        s = self.built("sonarr", "uhd")["cfs"]["WEB Tier 01"]
        self.assertEqual(sorted(T.sval(x) for x in r["specifications"] if x["implementation"] == "SourceSpecification"),
                         [7, 8])
        self.assertEqual(sorted(T.sval(x) for x in s["specifications"] if x["implementation"] == "SourceSpecification"),
                         [3, 4])
        rx = self.built("sonarr", "uhd")["cfs"]["Remux Tier 01"]
        self.assertIn(7, [T.sval(x) for x in rx["specifications"] if x["implementation"] == "SourceSpecification"])


class PackInvariants(PackBase):
    def test_shipped_packs_pass(self):
        for pk in PACKS:
            for app in ("radarr", "sonarr"):
                R = self.built(app, pk)
                self.assertEqual(T.pack_invariants(self.model, f"{app}-{pk}", R, []), [])

    def test_audio_at_the_upgrade_step_fails(self):
        self.model.d = copy.deepcopy(self.model.d)
        e = next(x for x in self.model.d["packs"]["uhd"]["formats"] if x["name"] == "TrueHD ATMOS")
        e["score"] = 30
        R = self.built("radarr", "uhd")
        f = T.pack_invariants(self.model, "radarr-uhd", R, [])
        self.assertTrue(any("re-download on its own" in x for x in f), f)
        self.assertTrue(any("tie-breakers" in x for x in f), f)

    def test_a_block_lifted_by_bonuses_fails(self):
        self.model.d = copy.deepcopy(self.model.d)
        e = next(x for x in self.model.d["packs"]["uhd"]["formats"] if x["name"] == "SDR (no WEBDL)")
        e["score"] = -1000
        f = T.pack_invariants(self.model, "radarr-uhd", self.built("radarr", "uhd"), [])
        self.assertTrue(any("no longer blocks" in x for x in f), f)

    def test_versions_must_rise(self):
        self.model.d = copy.deepcopy(self.model.d)
        next(x for x in self.model.d["packs"]["anime"]["formats"] if x["name"] == "v3")["score"] = 2
        f = T.pack_invariants(self.model, "sonarr-anime", self.built("sonarr", "anime"), [])
        self.assertTrue(any("must rise" in x for x in f), f)

    def test_owner_override_is_their_call(self):
        def edit(c):
            c["instances"]["radarr-uhd"]["score_overrides"] = {"TrueHD ATMOS": 300, "DV (w/o HDR fallback)": 0}
        m = model_for(pack_config(edit), self.tmp)
        R = T.Builder(m, "radarr-uhd").build()
        self.assertEqual(R["scores"]["TrueHD ATMOS"], 300)
        self.assertEqual(R["scores"]["DV (w/o HDR fallback)"], 0)
        self.assertEqual(T.pack_invariants(m, "radarr-uhd", R, []), [])

    def test_instance_thresholds_override_the_pack(self):
        def edit(c):
            c["instances"]["sonarr-anime"]["thresholds"] = {"minFormatScore": 100}
        m = model_for(pack_config(edit), self.tmp)
        self.assertEqual(T.Builder(m, "sonarr-anime").build()["thresholds"]["minFormatScore"], 100)


class PackValidation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_pack_needs_addon_mode(self):
        def edit(c):
            c["instances"]["radarr-uhd"].update(mode="tiered", ladder="standard")
        with self.assertRaisesRegex(T.Abort, "addon"):
            model_for(pack_config(edit), self.tmp)

    def test_unknown_pack(self):
        def edit(c):
            c["instances"]["radarr-uhd"]["pack"] = "8k"
        with self.assertRaisesRegex(T.Abort, "unknown pack"):
            model_for(pack_config(edit), self.tmp)


def owner_state(model, name, app):
    """a 4K/anime library as an owner (or Recyclarr) left it: its own profile and formats, one TRaSH-named format with
    another score, one format the tool never built"""
    R = T.Builder(model, name).build()
    cfs = [{"id": 1, "name": "My own format", "includeCustomFormatWhenRenaming": False,
            "specifications": [T.spec("x", "ReleaseTitleSpecification", r"\bMYTAG\b", required=True)]}]
    first = R["pack_cfs"][0]
    cfs.append(dict(copy.deepcopy(R["cfs"][first]), id=2))
    prof = {"id": 1, "name": "Ultra-HD" if "uhd" in name else "Anime", "upgradeAllowed": True, "cutoff": 1,
            "items": [], "minFormatScore": 0, "cutoffFormatScore": 0, "minUpgradeFormatScore": 1,
            "language": {"id": -1, "name": "Any"},
            "formatItems": [{"format": 1, "name": "My own format", "score": 50},
                            {"format": 2, "name": first, "score": 7}]}
    return cfs, [prof], first


class PackPlanApplyVerify(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = model_for(pack_config(), self.tmp)
        self.mems, self.first = {}, {}
        for app in ("radarr", "sonarr"):
            for pk in PACKS:
                n = f"{app}-{pk}"
                cfs, profiles, first = owner_state(self.model, n, app)
                items = [{"id": 1, "title": "Barbershop", "year": 2002, "qualityProfileId": 1, "monitored": True}]
                self.mems[n] = T.MemArr(app, cfs, profiles, [], items=items,
                                        version="6.4.4" if app == "radarr" else "4.0.20")
                self.first[n] = first
        self._connect = T.connect

        def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
            model.unreachable = []
            return {k: (v, v.app, v.version) for k, v in self.mems.items() if not only or k in only}
        T.connect = connect
        self.addCleanup(setattr, T, "connect", self._connect)

    def run_cmd(self, fn, **kw):
        # 1.1.1 A1: these tests write no audit snapshot, so every apply would need --confirm-demotions (the
        # check fails closed); the tests of the gate itself (test_demotions.py) pass it explicitly
        if fn is T.cmd_apply:
            kw.setdefault("confirm_demotions", True)
        args = type("A", (), dict({"only": None}, **kw))()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = fn(self.model, args)
        return rc, buf.getvalue()

    def test_plan_apply_verify(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        plan_file = out.split("plan file: ")[1].split()[0]
        with open(plan_file) as fh:
            plan = json.load(fh)
        for n, mem in self.mems.items():
            ops = plan["instances"][n]["ops"]
            self.assertEqual(ops["cf_delete"], [], n)                 # addon: never deletes the owner's formats
            self.assertFalse(any(u["old_name"] == "My own format" for u in ops["cf_update"]), n)
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        for n, mem in self.mems.items():
            app = mem.app
            R = T.Builder(self.model, n).build()
            self.assertEqual(T.invariants(self.model, n, R, mem.cfs, mem.profiles), [], n)
            ops, _ = T.plan_instance(self.model, n, app, T.read_live(mem, app))
            self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
            p = mem.profiles[0]
            sc = {fi["name"]: fi["score"] for fi in p["formatItems"]}
            self.assertEqual(sc["My own format"], 50)                 # the owner's own score stays
            self.assertEqual(sc[self.first[n]], R["scores"][self.first[n]])
            for k, v in R["thresholds"].items():
                self.assertEqual(p[k], v, (n, k))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertIn("VERIFY PASSED", out)
        self.assertIn("Atmos-FraMeSToR", out)                          # the pack's own verify titles ran
        self.assertIn("v2.AAC2.0.H.264-SCY", out)

    def test_verify_fails_when_a_pack_score_drifts(self):
        rc, out = self.run_cmd(T.cmd_plan)
        plan_file = out.split("plan file: ")[1].split()[0]
        self.run_cmd(T.cmd_apply, planfile=plan_file)
        mem = self.mems["radarr-uhd"]
        for fi in mem.profiles[0]["formatItems"]:
            if fi["name"] == "DV (w/o HDR fallback)":
                fi["score"] = 0
        R = T.Builder(self.model, "radarr-uhd").build()
        f = T.invariants(self.model, "radarr-uhd", R, mem.cfs, mem.profiles)
        self.assertTrue(any("DV (w/o HDR fallback)" in x for x in f), f)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)


if __name__ == "__main__":
    unittest.main()
