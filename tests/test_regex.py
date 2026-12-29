"""Offline fixture tests: every custom format built from data/tiers.json against real-world titles and file names.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CONFIG = os.environ.get("ARRTOOL_TEST_CONFIG", os.path.join(ROOT, "tests", "fixtures", "instances.test.json"))
OVERLAY = os.environ.get("ARRTOOL_TEST_OVERLAY", os.path.join(ROOT, "config", "overlay.example.json"))
INST = {"radarr": os.environ.get("ARRTOOL_TEST_RADARR", "radarr"),
        "sonarr": os.environ.get("ARRTOOL_TEST_SONARR", "sonarr")}


def fixture_formats(cfs, case, app):
    """the formats a fixture matches. A release: its title, a trailing media extension stripped (the arr's parser
    does that). A file ("file" key): true means "t" is the file's own name; a string is the file name and "t" the
    file's scene name. Title conditions see the file name too, as the arr scores a stored file."""
    ctx = dict(case.get("ctx", {}))
    f = case.get("file")
    if not f:
        return T.evaluate(cfs, case["t"], app, **ctx)
    name = f if isinstance(f, str) else case["t"]
    if not T.ARR_MEDIA_EXT_RX.search(name):
        raise AssertionError(f"fixture file {name!r} has no media extension")
    return T.evaluate(cfs, T.release_title(case["t"]), app, filename=name, **ctx)


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        with open(os.path.join(HERE, "fixtures.json")) as fh:
            cls.fx = json.load(fh)

    def run_app(self, app):
        R = T.Builder(self.model, INST[app]).build()
        cfs = list(R["cfs"].values())
        names = set(R["cfs"])
        fails = []
        # a Radarr release is scored without the movie's name: the whole name is read too, so title words stay tested
        whole = [dict(c, ctx=dict(c.get("ctx") or {}, filename="")) for c in self.fx[app] if app == "radarr" and not c.get("file")]
        for case in self.fx[app] + whole:
            got = fixture_formats(cfs, case, app)
            if "score" in case:
                total = sum(R["scores"].get(n, 0) for n in got)
                if total != case["score"]:
                    fails.append(f"SCORE {total} (want {case['score']}) for {case['t']!r}"
                                 f"{' (file)' if case.get('file') else ''} {case.get('ctx', {})} (got {sorted(got)})")
            for m in case.get("must", []):
                self.assertIn(m, names, f"fixture names unknown format '{m}'")
                if m not in got:
                    fails.append(f"MISSING {m!r} for {case['t']!r} (got {sorted(got)})")
            for m in case.get("not", []):
                if m in got:
                    fails.append(f"UNEXPECTED {m!r} for {case['t']!r}")
            tiers = got & set(R["tier_cf"].values())
            if len(tiers) > 1:
                fails.append(f"MORE THAN ONE x265 TIER {sorted(tiers)} for {case['t']!r}")
        self.assertFalse(fails, "\n" + "\n".join(fails))

    def test_radarr(self):
        self.run_app("radarr")

    def test_sonarr(self):
        self.run_app("sonarr")

    def test_regexes_compile_python_and_dotnet_safe(self):
        """every pattern compiles; no Python-only syntax that .NET rejects"""
        dotnet_only = set()
        for app in ("radarr", "sonarr"):
            R = T.Builder(self.model, INST[app]).build()
            for cf in R["cfs"].values():
                for s in cf["specifications"]:
                    v = T.sval(s)
                    if not isinstance(v, str):
                        continue
                    try:
                        re.compile(v, re.I)
                    except re.error as e:
                        # .NET allows variable-width look-behind (TRaSH's streaming 'MA' tag); Python does not
                        self.assertIn("look-behind", str(e), f"{cf['name']} / {s['name']}: {e}")
                        dotnet_only.add(s["name"])
                    self.assertNotIn("(?P<", v, f"{cf['name']}: named groups are Python-only")
                    self.assertNotIn("\\Z", v, f"{cf['name']}: use $ not \\Z")
        self.assertLessEqual(dotnet_only, {"MA"}, f"unexpected .NET-only patterns: {dotnet_only}")

    def test_title_regexes_do_not_backtrack_exponentially(self):
        """audit #10: '[]' or '()' runs after a group-like LQ title name took 2^n steps (24 pairs ~ seconds per regex)"""
        import time
        d = self.model.d
        rxs = [rx for _, rx in d["lq_title"] + d.get("obfuscated", [])]
        tails = ["[]" * 24 + "x", "()" * 24 + "x", "[(" * 24 + "x", "])" * 24 + "x", " ." * 24 + "x", ".mkv" * 24 + "x"]
        for rx in rxs:
            c = re.compile(rx, re.I)
            for tail in tails:
                t = time.perf_counter()
                c.search("Movie 2019 1080p WEB-DL BEN THE MEN EVO TURG HHWEB SicFoI EniaHD " + tail)
                self.assertLess(time.perf_counter() - t, 0.25, f"{rx} on {tail[:8]}...")

    def test_language_conditions_stay_short_and_fast(self):
        """1.1.6: "a language with English beside it" is several conditions, each under the 1000 characters an importer
        takes, and a long list of sound tracks doesn't take 2^n steps"""
        import time
        cfs = T.Builder(self.model, INST["radarr"]).build()["cfs"]
        rxs = {T.sval(s) for n in ("Not original language", "Dual audio (extra language)") for s in cfs[n]["specifications"]
               if s["implementation"] == "ReleaseTitleSpecification"}
        rxs |= {self.model.lang_named_re(self.model.d["lang_tag_template"], "sonarr")}
        self.assertEqual(len(rxs), 7)
        for rx in rxs:
            self.assertLess(len(rx), 1000, rx[:60])
            c = re.compile(rx, re.I)
            for w in ("Japanese DTS-HD MA 5.1 ", "English DTS-HD MA 5.1 ", "English.DD+5.1.", "2019 English ", "Japanese.",
                      "E-AC-3 5.1-", "Dual Audio Japanese "):
                for tail in ("", "Engl", "Japanes"):
                    t = time.perf_counter()
                    c.search("Movie 2019 Japanese " + (w * 40)[:300] + tail)
                    self.assertLess(time.perf_counter() - t, 0.25, f"{rx[:60]} on {w!r}")

    def test_a_long_name_of_two_repeated_parts_is_read_quickly(self):
        """1.3.0 (C9-1): "[Hindi " over and over, then "+" over and over, took a language condition 0.2 s at 1,000
        characters and 3 s at 2,000. The answers stay the same"""
        import time
        for app in ("radarr", "sonarr"):
            cfs = T.Builder(self.model, INST[app]).build()["cfs"]
            rxs = {T.sval(s) for n in ("Not original language", "Dual audio (extra language)", "Foreign language code (block)",
                                       "Foreign dub (RU/UA)", "Audio description") for s in cfs.get(n, {}).get("specifications", ())
                   if s["implementation"] == "ReleaseTitleSpecification"}
            self.assertGreater(len(rxs), 6)
            for rx in rxs:
                c = re.compile(rx, re.I)
                for a in ("[Hindi ", "[Hindi", "[", "Tamil ", "ENG ", "1080p HIN ", "AD ", "Rus "):
                    for b in ("+", ",", "& ", "[", "]", "HIN+", "."):
                        t = time.process_time()
                        c.search("Movie 2019 " + (a * 500)[:500] + (b * 500)[:500])
                        self.assertLess(time.process_time() - t, 0.1, f"{rx[:60]} on {a!r} then {b!r}")
        rx = [T.sval(s) for s in cfs["Dual audio (extra language)"]["specifications"] if s["name"] == "Language codes"][0]
        for t, want in (("Movie 2019 [Hindi + English] 1080p", True), ("Movie 2019 [x, Tamil & Telugu]", True),
                        ("Movie 2019 [Hindi] [a + b]", False), ("Movie 2019 [Hindi 5.1", False)):
            self.assertEqual(bool(re.search(rx, t, re.I)), want, t)

    def tiebreakers(self, app, bluray, season_pack=False):
        """every positive tie-breaker one release can carry at once, per app and source: edition, the highest repack,
        the source bonus, lossless and surround audio (two audio tracks), the Criterion Collection and, for a season
        pack (Sonarr), the season-pack bonus"""
        R = T.Builder(self.model, INST[app]).build()
        S, d = R["scores"], self.model.d
        audio = {n: v for n, rx, v, only in d["audio"] if v > 0 and (not only or app == "radarr")}
        repack = max(S[n] for n in ("Repack or proper", "Repack v2", "Repack v3"))
        src = S["x265 Bluray source"] if bluray else \
            S["Streaming service (top)"] + S.get("Streaming service: MA (below 2160p)", 0)
        lossless = audio.get("Audio lossless", 0) if bluray else 0         # WEB releases carry no lossless audio
        extra = S.get("Criterion Collection", 0) + (S.get("Season pack (prefer)", 0) if season_pack else 0)
        return R, S, S["Preferred edition"] + repack + src + lossless + audio.get("Audio surround", 0) + extra

    def test_the_stack_counts_every_bonus(self):
        """the stack the two tests below use holds the Criterion and season-pack bonuses (they were left out, and
        with them two 'never' claims failed)"""
        _, S, plain = self.tiebreakers("sonarr", True)
        _, _, pack = self.tiebreakers("sonarr", True, season_pack=True)
        self.assertEqual(pack - plain, S["Season pack (prefer)"])
        self.assertGreater(S["Criterion Collection"], 0)

    def test_tier_gap_exceeds_tiebreakers(self):
        """docs/tiers.md principle 2: the whole stack of small bonuses never lifts a release over the tier above"""
        for app in ("radarr", "sonarr"):
            for bluray in (True, False):
                R, S, stack = self.tiebreakers(app, bluray, season_pack=True)
                tier = {t: S[cf] for t, cf in R["tier_cf"].items()}
                lad = ["prof", "sev", "sartre", "qxr", "taoe", "tigole", "mid"]
                for a, b in zip(lad, lad[1:]):
                    self.assertGreaterEqual(tier[a] - tier[b], 500, (app, a, b))
                    self.assertLess(tier[b] + stack, tier[a], (app, bluray, a, b, stack))

    def test_large_x264_file_sits_between_tier_7_and_tier_6(self):
        """1.0.9: Large x264 is for files you own. A big unknown-group x264 FILE with every bonus stays under Tier 6;
        Tier 7 with every bonus never upgrades a kept Large or LEGACY264HQ file (only Tier 6 and up do, docs/tiers.md
        'Legacy labels'). The release side (spec I4/I5): the same big x264 as a release gets the lift, never Large,
        and with every bonus ranks under the lowest listed x264 release (Tier 3 Hulu, stereo) and over Tier 8."""
        big = {"radarr": ("Movie (2019) [Bluray-1080p][x264]-RANDOGRP.mkv", "Movie.2019.1080p.BluRay.x264-RANDOGRP", 20),
               "sonarr": ("Show - S01E01 - Pilot [Bluray-1080p][x264]-RANDOGRP.mkv",
                          "Show.S01E01.1080p.BluRay.x264-RANDOGRP", 6)}
        lift_cf, large_cfs = "x264 Bluray (other group, release)", {"Large x264 (other group)", "Large x264 Bluray source"}
        for app in ("radarr", "sonarr"):
            R, S, _ = self.tiebreakers(app, True)
            cfs = list(R["cfs"].values())
            tier = {t: S[cf] for t, cf in R["tier_cf"].items()}
            step = R["thresholds"]["minUpgradeFormatScore"]
            large = S["Large x264 (other group)"]
            fname, release, gib = big[app]
            got = T.evaluate(cfs, T.release_title(fname), app, filename=fname, size_gib=gib)
            self.assertLessEqual(large_cfs, got, (app, "file"))
            self.assertNotIn(lift_cf, got, (app, "file"))
            got = T.evaluate(cfs, release, app, size_gib=gib)
            self.assertIn(lift_cf, got, (app, "release"))
            self.assertFalse(large_cfs & got, (app, "release"))
            # release ceiling: a repack never gets a size band, so the most an unknown release adds is the larger
            _, _, bstack = self.tiebreakers(app, True)
            repack = max(S[n] for n in ("Repack or proper", "Repack v2", "Repack v3"))
            band = max(S[n] for n in ("x264 Bluray size: a bit small", "x264 Bluray size: sweet spot",
                                      "x264 Bluray size: a bit big"))
            unknown = (S[lift_cf] + bstack - repack + max(repack, band)
                       - S["x265 Bluray source"] + S["x264 Bluray source"])
            lowest = S["x264 Tier 3"] + S["Streaming service: Hulu (penalty)"] + S.get("Audio stereo only", 0)
            self.assertLess(unknown, lowest, app)
            self.assertGreater(S[lift_cf] + S["x264 Bluray source"], tier["compact"] + S["x265 Bluray source"], app)
            for bluray in (True, False):
                _, _, stack = self.tiebreakers(app, bluray)          # Large x264 is never a season pack
                _, _, tstack = self.tiebreakers(app, bluray, season_pack=True)
                x264 = (S["x264 Bluray source"] + S["Large x264 Bluray source"] - S["x265 Bluray source"] if bluray else 0)
                self.assertLess(large + stack + x264, tier["tigole"], (app, bluray))
                for t in ("mid", "midweb", "trusted265"):
                    self.assertLess(tier[t] + tstack, large + step, (app, t, bluray))
                    self.assertLess(tier[t] + tstack, self.model.d["scores"]["legacy264hq"] + step, (app, t, bluray))

    def test_one_x265_tier_per_title(self):
        """a title that names two tiers' groups ("... TAoE QxR", "dkore [Prof]") scores as one tier, never both"""
        for app in ("radarr", "sonarr"):
            b = T.Builder(self.model, INST[app])
            R = b.build()
            cfs = list(R["cfs"].values())
            tier_cfs = set(R["tier_cf"].values())
            names = {t: b.tier_names_of(t) for t in R["tier_cf"] if t not in ("trusted265", "fallback", "hone_bluray")}
            fails = []
            for t1, n1 in names.items():
                for t2, n2 in names.items():
                    if t1 == t2:
                        continue
                    for a in n1[:4]:
                        for c in n2[:4]:
                            for title in (f"Movie (2019) (1080p BluRay x265 10bit AAC 5.1 {a}) [{c}]",
                                          f"Movie (2019) (1080p BluRay x265 SDR DDP 5.1 English - {a} {c})",
                                          f"Movie (2019) (1080p WEBRip x265 10bit AAC 5.1 {a}) [{c}]"):
                                got = T.evaluate(cfs, title, app) & tier_cfs
                                if len(got) > 1:
                                    fails.append(f"{title}: {sorted(got)}")
            self.assertFalse(fails, "\n".join(fails[:20]))

    def test_one_x265_tier_with_a_trusted_group_or_utr(self):
        """the trusted-HEVC tier (matched by release group) and the UTR fallback join the one-tier rule: "... Tigole)-NTb"
        is Tier 6 alone, a lower tier's encoder or the QxR tag under a trusted group is Tier 7 alone, and a UTR
        re-upload of any tier's encode (MeGusta's too) is one tier, season pack or not"""
        for app in ("radarr", "sonarr"):
            b = T.Builder(self.model, INST[app])
            R = b.build()
            cfs = list(R["cfs"].values())
            tier_cfs = set(R["tier_cf"].values())
            lad = [t for t in b.ladder() if t not in ("fallback", "trusted265", "hone_bluray")]
            trusted = b.trusted265_groups()
            self.assertTrue(trusted, app)
            fails = []
            for t in lad:
                for a in b.tier_names_of(t)[:3]:
                    for g in trusted[:3] + ["UTR"]:
                        for title in (f"Movie (2019) (1080p BluRay x265 10bit AAC 5.1 {a})-{g}",
                                      f"Movie.2019.1080p.WEB-DL.DDP5.1.x265.{a}-{g}",
                                      f"Show.S01.1080p.WEB-DL.DDP5.1.x265-{a}-{g}",
                                      f"Show.S01E01.1080p.WEB-DL.DDP5.1.x265-{a}-{g}"):
                            got = T.evaluate(cfs, title, app) & tier_cfs
                            if len(got) > 1:
                                fails.append(f"{app} {title}: {sorted(got)}")
            self.assertFalse(fails, "\n".join(fails[:20]))
        b = T.Builder(self.model, INST["radarr"])
        R = b.build()
        got = T.evaluate(list(R["cfs"].values()), "Movie.2019.1080p.BluRay.x265.Tigole-NTb", "radarr")
        self.assertEqual(got & set(R["tier_cf"].values()), {R["tier_cf"]["tigole"]})

    def test_last_resort_formats_stay_above_the_floor(self):
        """README / docs/tiers.md: AV1, VVC, stereo audio and the last-resort groups are taken when nothing else is,
        never refused; the blocks stay refused"""
        for app in ("radarr", "sonarr"):
            R = T.Builder(self.model, INST[app]).build()
            S, floor = R["scores"], R["thresholds"]["minFormatScore"]
            last = ["Codec: AV1 (last resort)", "Codec: VVC (last resort)", "LQ groups (last resort)",
                    "LQ titles (last resort)", "Obfuscated re-post (last resort)"] + \
                (["Audio stereo only"] if app == "radarr" else [])
            for n in last:
                self.assertLess(S[n], 0, n)                       # below an unknown group's 0
                self.assertGreaterEqual(S[n], floor, n)           # but still taken
            # a codec last resort with every other last-resort penalty one release can carry (stereo audio, a
            # last-resort group, an obfuscated name) is still taken: VVC at -1000 was refused by any second one
            others = sum(S[n] for n in last if not n.startswith("Codec:"))
            for n in ("Codec: AV1 (last resort)", "Codec: VVC (last resort)"):
                self.assertGreaterEqual(S[n] + others, floor, (app, n, others))
            for n, v in S.items():
                if v <= -10000:
                    self.assertLess(v + 5600, floor, n)           # a block never passes, whatever else matches
            # the graded penalties keep the line they had at a 0 floor: X + penalty >= floor iff X + old >= 0
            for n, old in (("AI upscale", -1000), ("Dual audio (extra language)", -2000)):
                self.assertEqual(S[n] - floor, old, n)


class UntouchedHevcDecision(unittest.TestCase):
    """decisions.hevc_webdl_untouched on: a trusted group's untouched H.265 WEB-DL is its own tier, and every title
    still scores as one x265 tier at most, none of them as nothing"""
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        cls.model.c["decisions"]["hevc_webdl_untouched"]["enabled"] = True

    def tiers_of(self, app, title):
        R = T.Builder(self.model, INST[app]).build()
        return T.evaluate(list(R["cfs"].values()), title, app) & set(R["tier_cf"].values())

    def test_each_title_scores_one_tier(self):
        want = {"X.2020.1080p.WEBRip.x265-HONE": "x265 Tier 6 (HONE, not WEB-DL)",
                "X.2020.1080p.BluRay.x265-HONE": "x265 Tier 6 (HONE, not WEB-DL)",
                "X.2020.1080p.WEB-DL.H.265-HONE": "HEVC WEB-DL (untouched)",
                "X.2020.1080p.AMZN.WEB-DL.H.265-FLUX": "HEVC WEB-DL (untouched)",
                "X.2020.1080p.WEB.H265-FLUX": "HEVC WEB-DL (untouched)",
                "X.2020.1080p.WEB-DL.x265-FLUX": "x265 Tier 7 (HEVC by trusted WEB/x264 groups)",
                "X.2020.1080p.AMZN.WEBRip.x265-FLUX": "x265 Tier 7 (HEVC by trusted WEB/x264 groups)",
                "X (2020) (1080p WEB-DL H.265 Tigole)-NTb": "x265 Tier 6 (Tigole, DarQ, LSt, HONE)"}
        for app in ("radarr", "sonarr"):
            for title, cf in want.items():
                t = title.replace("2020", "S01E01") if app == "sonarr" else title
                self.assertEqual(self.tiers_of(app, t), {cf}, (app, t))

    def test_one_tier_with_a_trusted_group(self):
        """every tier name under every trusted group, WEB-DL H.265 / WEB-DL x265 / Bluray: never two tiers"""
        fails = []
        for app in ("radarr", "sonarr"):
            b = T.Builder(self.model, INST[app])
            R = b.build()
            cfs, tier_cfs = list(R["cfs"].values()), set(R["tier_cf"].values())
            for t in [t for t in b.ladder() if t not in ("fallback", "trusted265")]:
                for a in b.tier_names_of(t)[:3]:
                    for g in b.trusted265_groups()[:3] + ["FLUX", "HONE"]:
                        for title in (f"Movie (2019) (1080p WEB-DL H.265 {a})-{g}",
                                      f"Movie.2019.1080p.WEB-DL.DDP5.1.x265.{a}-{g}",
                                      f"Movie (2019) (1080p BluRay x265 10bit AAC 5.1 {a})-{g}"):
                            got = T.evaluate(cfs, title, app) & tier_cfs
                            if len(got) > 1:
                                fails.append(f"{app} {title}: {sorted(got)}")
        self.assertFalse(fails, "\n".join(fails[:20]))


class EfficientCompact(unittest.TestCase):
    """Efficient scores both compact tiers at its cutoff, so a compact x265 file is
    kept there instead of being replaced by x264"""
    def test_both_compact_tiers_reach_the_cutoff(self):
        with open(os.path.join(ROOT, "data", "tiers.json")) as fh:
            d = json.load(fh)
        eff = d["variants"]["Efficient"]
        for t in ("compact", "compact2"):
            self.assertEqual(eff["scores"].get(d["x265_tiers"][t]["cf"]), eff["thresholds"]["cutoffFormatScore"], t)


class EfficientRefusesPenalties(unittest.TestCase):
    """1.1.1: Efficient stops at 2200, so -2000 (AI upscale) and -3000 (extra-language dual audio) left a 2200 group's
    release at +200 and -800, both above the -1000 floor: with nothing better on offer the arr took them. On Efficient
    they are refused in full: the best tier with every bonus stays under the floor, while ordinary Efficient releases
    (600 to 2200, Hulu's -200 included) still pass"""
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def efficient(self, app):
        b = T.Builder(self.model, INST[app])
        R = b.build()
        sc, th, _ = b.variant_scores(R, "Efficient")
        scores, thr = dict(R["scores"], **sc), dict(R["thresholds"], **th)
        return R, scores, thr["minFormatScore"]

    def total(self, R, scores, title, app, **ctx):
        got = T.evaluate(list(R["cfs"].values()), title, app, **ctx)
        return sum(scores.get(n, 0) for n in got), got

    def test_the_best_release_with_a_penalty_stays_under_the_floor(self):
        for app in ("radarr", "sonarr"):
            R, scores, floor = self.efficient(app)
            top = max(scores[c] for c in R["tier_cf"].values() if c in scores)
            stack = T.bonus_stack(dict(R, scores=scores))
            for n in ("AI upscale", "Dual audio (extra language)"):
                self.assertIn(n, R["cfs"], n)
                self.assertLess(top + stack + scores[n], floor, f"{app} {n}")

    def test_real_titles(self):
        R, scores, floor = self.efficient("radarr")
        refused = [("Movie.1999.Regraded.1080p.BluRay.x265-edge2020", {}, "AI upscale"),
                   ("Movie (2019) (1080p BluRay x265 HEVC 10bit AAC 5.1 Upscale MeGusta)", {}, "AI upscale"),
                   ("Movie.2024.FR.EN.1080p.BluRay.x265-edge2020", {"languages": ["French", "English"],
                                                                     "original": "English"},
                    "Dual audio (extra language)")]
        for t, ctx, n in refused:
            s, got = self.total(R, scores, t, "radarr", **ctx)
            self.assertIn(n, got, t)
            self.assertLess(s, floor, f"{t}: {s} {sorted(got)}")
        for t in ("Movie.2019.1080p.BluRay.x265-edge2020", "Movie.2019.1080p.HULU.WEB-DL.DDP5.1.x265-edge2020",
                  "Movie (2019) (1080p BluRay x265 HEVC 10bit AAC 5.1 UTR)"):
            s, got = self.total(R, scores, t, "radarr")
            self.assertGreaterEqual(s, floor, f"{t}: {s} {sorted(got)}")
            self.assertGreater(s, 0, f"{t}: {s} {sorted(got)}")

    def test_guards_off_leaves_a_left_over_copy_at_zero(self):
        cfg = dict(self.model.inst(INST["radarr"]))
        cfg["features"] = dict(cfg.get("features") or {}, language_guards=False)
        b = T.Builder(self.model, INST["radarr"], cfg=cfg)
        R = b.build()
        sc = b.variant_scores(R, "Efficient")[0]
        self.assertNotIn("Dual audio (extra language)", sc)
        self.assertEqual(sc["AI upscale"], -10000)



class RadarrReleaseTitle(unittest.TestCase):
    """1.3.0 (S13-3): Radarr puts "A.Movie" in place of a movie's name before it scores a release, not for a file"""
    def test_the_name_ends_where_radarr_ends_it(self):
        for t, want in (
                ("Kievan.Rus.2012.1080p.BluRay.x264-DON", "A.Movie.2012.1080p.BluRay.x264-DON"),
                ("Kievan Rus (2012) (1080p BluRay x265 Tigole) [QxR]", "A Movie (2012) (1080p BluRay x265 Tigole) [QxR]"),
                ("Orchard.2049.2017.1080p.WEB-GRP", "A.Movie.2017.1080p.WEB-GRP"),
                ("Orchard.Final.Cut.1982.1080p.BluRay-GRP", "A Movie.Final.Cut.1982.1080p.BluRay-GRP"),
                ("Orchard.German.2018.1080p.BluRay-GRP", "A Movie.German.2018.1080p.BluRay-GRP"),
                ("The.German.Orchard.2013.1080p.BluRay-GRP", "A.Movie.2013.1080p.BluRay-GRP"),
                ("Orchard [2004] 1080p BDRip-GRP", "A Movie [2004] 1080p BDRip-GRP"),
                ("[Group] Quiet Orchard (1993) [1080p]", "[Group] A Movie (1993) [1080p]"),
                ("[site.org] Quiet.Orchard.1987.1080p.H.265-EDGE2020", "[site.org] A.Movie.1987.1080p.H.265-EDGE2020"),
                ("Quiet.Orchard.1080p.WEB-GRP", "Quiet.Orchard.1080p.WEB-GRP")):
            self.assertEqual(T.radarr_release_title(t), want)

    def test_only_a_radarr_release_is_read_without_its_name(self):
        m = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        t, ctx = "The.MP3.Orchard.2019.1080p.BluRay.x264-DON", {"languages": ["English"], "original": "English"}
        cfs = list(T.Builder(m, INST["radarr"]).build()["cfs"].values())
        self.assertNotIn("LQ titles (block)", T.evaluate(cfs, t, "radarr", **ctx))
        for fn in ("", t + ".mkv"):
            self.assertIn("LQ titles (block)", T.evaluate(cfs, t, "radarr", filename=fn, **ctx))
        cfs = list(T.Builder(m, INST["sonarr"]).build()["cfs"].values())
        self.assertIn("LQ titles (block)", T.evaluate(cfs, "The.MP3.Orchard.S01E02.1080p.WEB.x264-DON", "sonarr", **ctx))

    def test_a_long_name_is_read_quickly(self):
        import time
        for t in ("a." * 400, "[a" * 400, "German." * 100, "2011" * 200, "-" * 800, "Extended." * 80 + "x", "a" * 800):
            t0 = time.process_time()
            T.radarr_release_title(t)
            self.assertLess(time.process_time() - t0, 0.25, t[:12])


class ScoreNames(unittest.TestCase):
    """tests/score_names.json: good and bad release names with their scores, so a changed pattern shows every score it moves"""
    def test_each_name_has_its_score(self):
        with open(os.path.join(HERE, "score_names.json"), encoding="utf-8") as fh:
            d = json.load(fh)
        m = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        built = {a: T.Builder(m, INST[a]).build() for a in ("radarr", "sonarr")}
        ready = {a: T.prepare_cfs(list(R["cfs"].values())) for a, R in built.items()}
        fails, scores, seen = [], {"radarr": set(), "sonarr": set()}, set()
        for row in d["names"]:
            app, ctx = row["app"], row.get("ctx") or {"languages": ["English"], "original": "English"}
            if "release" in row:
                self.assertNotEqual(row["release"], row["score"], row["t"])
            # filename="": the whole name, title words too. A Radarr release is scored without the movie's name
            for want, over in ((row["score"], {"filename": ""}), (row.get("release", row["score"]), {})):
                got = T.evaluate(ready[app], row["t"], app, **over, **ctx)
                s = sum(built[app]["scores"].get(n, 0) for n in got)
                scores[app].add(s < 0)
                if s != want:
                    fails.append(f"{s} (want {want}) for {row['t']!r} {ctx} {over} (got {sorted(got)})")
            if "was" in row:                              # a move says why
                self.assertNotEqual(row["was"], row["score"], row["t"])
                self.assertIn(row["why"], d["reasons"])
                seen.add(row["why"])
        self.assertFalse(fails, "\n" + "\n".join(fails))
        self.assertEqual(seen, set(d["reasons"]))
        self.assertGreater(len(d["names"]), 400)
        self.assertEqual(scores, {"radarr": {True, False}, "sonarr": {True, False}})


class IdTagAfterTheGroup(unittest.TestCase):
    """1.2.5: a file name format may end with the media server's id. A name that counts only at the end keeps its rank there;
    nothing else may follow it, and a word of the title is still no group"""
    IDS = (" [tmdbid-1234]", " [tmdb-1234]", " {tmdb-1234}", " [imdbid-tt0123456]", " {imdb-tt0123456}", "[tvdbid-81189]",
           " {tvdb-81189}", " [tvdbid=81189]", ".[TMDBID-1234]", " [imdbid-tt0123456][tmdbid-1234]")

    @classmethod
    def setUpClass(cls):
        cls.m = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        cls.apps = {}
        for app, head in (("radarr", "Copper Lantern (2021)"), ("sonarr", "Marsh House - S03E07 - The Quarry")):
            R = T.Builder(cls.m, INST[app]).build()
            cls.apps[app] = (T.prepare_cfs(list(R["cfs"].values())), R["scores"], set(R["tier_cf"].values()), head)

    def score(self, app, name):
        cfs, scores, tiers, _head = self.apps[app]
        got = T.evaluate(cfs, T.release_title(name), app, filename=name)
        return sum(scores.get(n, 0) for n in got), got & tiers

    def test_the_rank_stays(self):
        names = self.m.d["risky_names"]
        self.assertLessEqual({"SEV", "SAMPA", "Ainz", "LSt", "YELLO", "Ralphy", "Goki", "HONE"}, set(names))
        ranked = 0
        for app, (_c, _s, _t, head) in self.apps.items():
            for g in names:
                want = self.score(app, f"{head} [Bluray-1080p][x265]-{g}.mkv")
                ranked += bool(want[1])
                for tail in self.IDS:
                    self.assertEqual(self.score(app, f"{head} [Bluray-1080p][x265]-{g}{tail}.mkv"), want, (app, g, tail))
                    self.assertEqual(self.score(app, f"{head} [Bluray-1080p][x265][{g}]{tail}.mkv")[1], want[1], (app, g, tail))
        self.assertGreater(ranked, len(names))

    def test_two_bluray_formats_match_what_the_one_did_and_never_both(self):
        """1.2.5: "x265 Bluray source" had no room for the id tag (900 characters), so the names that count only at the end
        have a format of their own: the same bonus, for the same names"""
        with open(os.path.join(HERE, "fixtures.json"), encoding="utf-8") as fh:
            fx = json.load(fh)
        two, checked = set(T.X265_BLURAY_CFS), 0
        for app, (_c, _s, _t, head) in self.apps.items():
            b = T.Builder(self.m, INST[app])
            R = b.build()
            with mock.patch.object(T.Builder, "split_risky", lambda self, n: (list(n), [])):
                one = T.Builder(self.m, INST[app]).build()
            self.assertEqual(set(R["cfs"]) - set(one["cfs"]), {T.X265_BLURAY_CFS[1]})
            self.assertEqual(len({R["scores"][n] for n in two}), 1)
            new, old = (T.prepare_cfs([c for n, c in r["cfs"].items() if n in two]) for r in (R, one))
            for n in two:
                self.assertLessEqual(max(len(str(f["value"])) for s in R["cfs"][n]["specifications"] if not s["negate"]
                                         for f in s["fields"]), 900)
            names = b.x265br_names() + sorted(b.utr_encoder_names()) + ["NTb", "NOBODY", "UTR"]
            titles = [f["t"] for f in fx[app]]
            for g in names:
                titles += [f"{head} (1080p BluRay x265 HEVC {g}) [UTR]", f"{head} 1080p BluRay x265 {g}-UTR",
                           f"The {g} (2019) 1080p BluRay x265-NTb", f"{head} 1080p BluRay x265 UTR-{g}",
                           f"{head} 1080p BluRay x265 eSev UTR-{g}"]
                titles += [f"{head} 1080p BluRay x265{sep}{g}{tail}" for sep in ("-", " ") for tail in ("", ".mkv", "[TGx]", *self.IDS)]
                titles += [f"{head} (1080p BluRay x265 {g}{x}{o})" for o in ("TAoE", "SEV", "NTb", "HONE") for x in ("-", " ")]
            for t in titles:
                got, want = T.evaluate(new, t, app), T.evaluate(old, t, app)
                self.assertLessEqual(len(got), 1, t)
                self.assertEqual(bool(got), bool(want), t)
                checked += bool(got)
            # a file's scene name and its own name are both read: one name in each is still one bonus
            for a in ("TAoE", "SEV"):
                for z in ("TAoE", "SEV", "NTb"):
                    scene, fn = f"{head} 1080p BluRay x265-{a}", f"{head} [Bluray-1080p][x265]-{z}.mkv"
                    got = T.evaluate(new, scene, app, filename=fn)
                    self.assertEqual((len(got), bool(T.evaluate(old, scene, app, filename=fn))), (1, True), (a, z))
        self.assertGreater(checked, 1000)

    def test_two_encoder_names_before_utr_score_the_same_wherever_the_list_breaks(self):
        """1.3.0 (129): the "Not UTR" list is cut in parts for its length. Of two names side by side, the one whose own
        "(... Name) [UTR]" form it is decides, whichever part each is in: the same answers as the list in one piece"""
        for app, (_c, _s, _t, head) in self.apps.items():
            b = T.Builder(self.m, INST[app])
            cfs = {n: c for n, c in b.build()["cfs"].items() if any(s["name"].startswith("Not UTR") for s in c["specifications"])}
            for names in [self.m.d["x265_tiers"][t]["names"] for t in ("qxr", "taoe", "tigole")] + [b.x265br_names()]:
                own = [n for n in names if n.lower() in b.utr_named()]
                whole = re.compile(b.utr_exclusion_regex(own, True), re.I)
                parts = [re.compile(T.sval(s), re.I) for s in b.tier_specs(own, exclude=["UTR"], compact=True) if "Not UTR" in s["name"]]
                self.assertEqual(len(parts) > 1, len(own) > 60, len(own))
                for x in own:
                    for y in own + ["NOBODY"]:
                        for t in (f"{head} (1080p BluRay x265 HEVC 10bit AAC 5.1 {x} {y}) [UTR]",
                                  f"{head} (1080p BluRay x265 HEVC 10bit AAC 5.1 {x} {y}) UTR"):
                            self.assertEqual(any(r.search(t) for r in parts), bool(whole.search(t)), t)
            for c in cfs.values():
                for s in c["specifications"]:
                    if s["name"].startswith("Not UTR"):
                        self.assertLessEqual(len(T.sval(s)), 900, c["name"])
            got = [T.evaluate(T.prepare_cfs(cfs.values()), f"{head} (1080p BluRay x265 HEVC 10bit AAC 5.1 {p}) [UTR]", app)
                   for p in ("QxR Celdra", "Celdra QxR", "Celdra")]
            self.assertEqual(got, [{"x265 QxR", T.X265_BLURAY_CFS[0]}] * 3)

    def test_a_word_of_the_title_is_no_group(self):
        for app, (_c, _s, _t, head) in self.apps.items():
            plain = self.score(app, f"{head} [Bluray-1080p][x265]-SomeGrp.mkv")
            for g in self.m.d["risky_names"]:
                for tail in self.IDS:
                    for name in (f"The {g}{tail} {head} [Bluray-1080p][x265]-SomeGrp.mkv",
                                 f"{head} The {g} [Bluray-1080p][x265]-SomeGrp{tail}.mkv"):
                        self.assertEqual(self.score(app, name), plain, (app, name))

    def test_only_an_id_may_follow(self):
        rx = {g: re.compile(T.tier_name_regex(self.m.d, g), re.I) for g in self.m.d["risky_names"]}
        for g, r in rx.items():
            self.assertTrue(r.search(f"Film x265-{g} [tmdbid-1234].mkv"))
            for tail in (" [1234]", " [tmdbid-]", " tmdbid-1234", " [Remastered-1234]", " [tmdbid-1234] Remastered", " [tmdb 12 34]",
                         " [tmdbid-1234"):
                self.assertFalse(r.search(f"Film x265-{g}{tail}.mkv"), (g, tail))

    def test_it_stays_fast(self):
        import time
        r = re.compile(self.m.d["regex"]["tracker_suffix"] + r"[\])\s.]*$", re.I)
        for bit in (" [tmdbid-1", "[tmdb-1]", " ._- ", "{imdb-tt" + "0" * 40):
            t = time.perf_counter()
            r.search(bit * 60 + "!")
            self.assertLess(time.perf_counter() - t, 0.25, bit)


class LosslessZeroesEveryLowerTier(unittest.TestCase):
    """Lossless keeps the top x265 tiers and zeroes the rest; a tier left out of zero_tiers (MeGusta was) would keep
    its score and outrank every zeroed tier above it"""
    def test_every_tier_at_or_below_tier_5_is_zeroed(self):
        with open(os.path.join(ROOT, "data", "tiers.json")) as fh:
            d = json.load(fh)
        zero = set(d["variants"]["Lossless"]["zero_tiers"])
        top = d["scores"]["taoe"]
        for t in d["x265_tiers"]:
            if t in d["scores"] and d["scores"][t] <= top:
                self.assertIn(t, zero, t)

if __name__ == "__main__":
    unittest.main()

