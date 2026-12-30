"""1.0.6, package H: Ranks → Legacy labels. Each legacy label in words, its score in each Managed library, where it
sits on the ladder, a Rank it like picker and the Prefer legacy files over low ranks preset. Everything stages the
existing score override (Service.stage, kind "score"); nothing new is written to an arr. Also the Changes form's
legacy words and its link to the block. Offline: the test config (made-up names)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402

TIERS = os.path.join(os.path.dirname(HERE), "data", "tiers.json")


def ladder(lib="radarr"):
    return S.legacy_ladder(T.Model(data_path=TIERS, config_path=I.CONFIG), lib)


def ladder_bonus():
    """the smallest bonus a release can bring, from the built Radarr scores"""
    sc = T.Builder(T.Model(data_path=TIERS, config_path=I.CONFIG), "radarr").build()["scores"]
    return min(v for k, v in sc.items() if 0 < v < 200 and not k.startswith("Legacy"))


class PlaceMath(unittest.TestCase):
    """legacy_place_score against the real tiers.json numbers (radarr: the default ladder, no overrides)"""

    def setUp(self):
        self.L = ladder()
        self.lv, self.cut, self.gap = self.L["levels"], self.L["cutoff"], self.L["gap"]

    def place(self, p):
        return S.legacy_place_score(self.lv, p, self.cut, self.gap)

    def test_default_ladder_numbers(self):
        self.assertEqual((self.cut, self.gap), (4100, 100))          # 1.2.10: between QxR and Sartre
        self.assertEqual([lv["name"] for lv in self.lv],
                         ["x265 Prof", "x265 SEV", "x265 Sartre", "x265 QxR", "x265 Tier 5 (TAoE, NAN0, SQS, Vialle)",
                          "x265 Tier 6 (Tigole, DarQ, LSt, HONE)", S.LARGE264_LEVEL_NAME, "x265 Tier 7 (all three ranks)",
                          "x264 Tier 1", "x264 Tier 2", "x264 Tier 3", "x265 fallback / x265 Tier 8 (both ranks)"])
        # 1.0.9: the x264 tiers are 1800 / 1750 / 1700, under one upgrade step apart on purpose, and each is still
        # its own level: just above x264 Tier 2 (1700) a Tier 1 release (1800) replaces the file, a Tier 2 (1750)
        # doesn't
        above = {"prof": 5500, "sev": 5100, "sartre": 4600, "qxr": 4099, "taoe": 3600, "tigole": 3100,
                 "large264": 2600, "mid": 2350, "t1": 2100, "t2": 1700, "t3": 1650, "compact": 1600}
        below = {"prof": 5100, "sev": 4600, "sartre": 4099, "qxr": 3600, "taoe": 3100, "tigole": 2600,
                 "large264": 2350, "mid": 2100, "t1": 1700, "t2": 1650, "t3": 1600, "compact": 500}
        for k, v in above.items():
            self.assertEqual(self.place(f"above:{k}"), v, k)
        for k, v in below.items():
            self.assertEqual(self.place(f"below:{k}"), v, k)
        # a rank that shares a level places the same (Tier 7's three formats, Tier 8's two)
        self.assertEqual(self.place("above:midweb"), 2350)
        self.assertEqual(self.place("above:compact2"), 1600)
        self.assertEqual(self.place("never"), 4100)
        self.assertIsNone(self.place("default"))

    def test_upgrade_gap_holds_for_every_place(self):
        """just above K: a plain K release doesn't replace the file, the rank above's does; just below: K's does,
        the rank under's doesn't. Never over the cutoff, never into another rank's band, except between two x264
        tiers, which 1.0.9 spaces closer than one upgrade step on purpose: there no score is both over the lower
        tier and gap under the higher one, so the place sits under the lower tier's own score (it still doesn't
        replace the file)"""
        x264 = S.LEGACY_OWN_LEVEL_KEYS
        close = lambda a, b: bool(set(a["keys"]) & x264 and set(b["keys"]) & x264 and a["lo"] - b["hi"] < self.gap)
        self.assertEqual(sum(close(self.lv[i - 1], self.lv[i]) for i in range(1, len(self.lv))), 2)   # t1-t2, t2-t3
        for i, lv in enumerate(self.lv):
            k = lv["keys"][0]
            a = self.place(f"above:{k}")
            self.assertLess(lv["hi"] - a, self.gap, k)                        # K doesn't replace it
            if not (i and close(self.lv[i - 1], lv)):
                self.assertGreaterEqual(a, lv["hi"], k)                       # not inside K's band
            if i:
                self.assertGreaterEqual(self.lv[i - 1]["lo"] - a, self.gap, k)  # the rank above does
                self.assertLess(a, self.lv[i - 1]["lo"], k)                    # and stays under its band
                self.assertEqual(a, self.place(f"below:{self.lv[i - 1]['keys'][0]}"))
            if lv["hi"] < self.cut:
                self.assertLess(a, self.cut, k)                           # under the cutoff when K is (1.1.1)
            b = self.place(f"below:{k}")
            self.assertGreaterEqual(lv["lo"] - b, self.gap, k)                # K replaces it
            if i + 1 < len(self.lv):
                self.assertLess(self.lv[i + 1]["hi"] - b, self.gap, k)        # the rank under doesn't
                if not close(lv, self.lv[i + 1]):
                    self.assertGreaterEqual(b, self.lv[i + 1]["hi"], k)

    def test_a_place_between_ranks_follows_the_stop_score_in_use(self):
        """1.2.10: where the rank under it is under the stop score, the place is too, whatever that score is"""
        for cut, want in ((3700, 4100), (3701, 3700), (4000, 3999), (4100, 4099), (4101, 4100), (5600, 4100)):
            for p in ("above:qxr", "below:sartre"):
                self.assertEqual(S.legacy_place_score(self.lv, p, cut, self.gap), want, (cut, p))
        self.assertEqual(S.legacy_place_score(self.lv, "above:sartre", 4600, self.gap), 4599)
        self.assertEqual(S.legacy_place_score(self.lv, "above:prof", 5300, self.gap), 5500)       # no rank above it
        tv = ladder("sonarr")
        self.assertEqual((tv["cutoff"], S.legacy_place_score(tv["levels"], "above:qxr", tv["cutoff"], tv["gap"])),
                         (3700, 4100))

    def test_the_place_just_under_the_stop_score_reads_back_as_itself(self):
        w = lambda sc: S.legacy_where_words(sc, self.lv, self.cut, self.gap)
        self.assertEqual(w(4099), "sits above x265 QxR: a release ranked x265 Sartre or higher replaces it; x265 QxR doesn't. "
                                  "A file with a bonus (service, edition, repack, lossless sound) reaches 4,100, where "
                                  "upgrades stop, and is kept")
        self.assertNotIn("bonus", w(4098))
        # and that is what the scores do: a plain file is open to Sartre, the smallest bonus (+10) takes it to the line
        self.assertTrue(4099 < self.cut and 4200 - 4099 >= self.gap)
        self.assertGreaterEqual(4099 + ladder_bonus(), self.cut)
        # a label placed there before 1.2.10 has 4,100 saved: it was never replaced, it still isn't, and the page says so
        self.assertEqual(w(4100), "never replaced: it is at the upgrade until score, where Radarr/Sonarr stops upgrading")
        pl = S.organizer_places(self.L)
        self.assertEqual([(t, sc) for t, _, sc in pl if 3700 < sc < 4200], [("never", 4100), ("above:qxr", 4099)])
        self.assertIn("between x265 Sartre and x265 QxR", next(x for t, x, _ in pl if t == "above:qxr"))
        self.assertEqual(S.organizer_step(pl, 4100, False), ("above:qxr", 4099))
        self.assertEqual(S.organizer_step(pl, 4099, True), ("never", 4100))

    def test_close_ranks_are_one_level(self):
        # MeGusta/fallback 650 and Tier 8 600 are 50 apart: neither replaces the other, so one step
        lv = S.legacy_levels([(650, "megusta", "x265 MeGusta"), (600, "compact", "Tier 8"), (1100, "t3", "x264 Tier 3")],
                             100)
        self.assertEqual([(x["hi"], x["lo"], x["name"]) for x in lv],
                         [(1100, 1100, "x264 Tier 3"), (650, 600, "x265 MeGusta / Tier 8")])
        self.assertEqual(S.legacy_place_score(lv, "below:megusta", 5600, 100), 500)   # both replace it
        self.assertEqual(S.legacy_place_score(lv, "above:compact", 5600, 100), 1000)  # neither does

    def test_x264_tiers_stay_one_level_each(self):
        # 1.0.9 spaces the x264 tiers 50 apart (under the upgrade step): still one level, one row, each; other ranks
        # that close are still one level
        raw = [(1800, "t1", "x264 Tier 1"), (1750, "t2", "x264 Tier 2"), (1700, "t3", "x264 Tier 3"),
               (650, "megusta", "x265 MeGusta"), (600, "compact", "Tier 8")]
        lv = S.legacy_levels(raw, 100)
        self.assertEqual([x["name"] for x in lv], ["x264 Tier 1", "x264 Tier 2", "x264 Tier 3", "x265 MeGusta / Tier 8"])
        place = lambda p: S.legacy_place_score(lv, p, 5600, 100)
        self.assertEqual((place("above:t2"), place("below:t1")), (1700, 1700))   # Tier 1 replaces it, Tier 2 doesn't
        self.assertEqual((place("above:t3"), place("below:t2")), (1650, 1650))   # Tier 2 replaces it, Tier 3 doesn't
        self.assertEqual(place("above:t1"), 5500)
        self.assertEqual(place("above:compact"), 1600)
        # x264 tiers at least a step apart (an owner's overrides) place as every other rank does
        lv = S.legacy_levels([(1800, "t1", "a"), (1450, "t2", "b"), (1100, "t3", "c")], 100)
        self.assertEqual([S.legacy_place_score(lv, f"above:{k}", 5600, 100) for k in ("t1", "t2", "t3")],
                         [5500, 1700, 1350])

    def test_refusals(self):
        for bad in ("above:nope", "beside:mid", "", "above:", "above:MID"):
            with self.assertRaises(ValueError):
                self.place(bad)

    def test_overridden_ladder(self):
        # radarr-disney overrides its x264 tiers and Tier 8: the place follows that library's own scores
        L = ladder("radarr-disney")
        self.assertEqual(S.legacy_place_score(L["levels"], "above:t1", L["cutoff"], L["gap"]), 1700)  # under Tier 8b
        self.assertEqual(L["scores"]["legacy264"], 1550)
        self.assertIsNone(L["scores"]["legacy264hq"])                 # features.hq_label off: the format isn't built


class WhereWords(unittest.TestCase):
    def test_default_labels(self):
        L = ladder()
        w = {k: S.legacy_where_words(v, L["levels"], L["cutoff"], L["gap"]) for k, v in L["scores"].items()}
        self.assertEqual(w["legacy264"], "sits above x264 Tier 1: a release ranked x265 Tier 7 (all three ranks) or higher replaces it; "
                                         "x264 Tier 1 doesn't")
        self.assertEqual(w["legacy264hq"], f"has the same score as {S.LARGE264_LEVEL_NAME}: a release ranked x265 Tier 6 (Tigole, "
                                           f"DarQ, LSt, HONE) or higher replaces it; {S.LARGE264_LEVEL_NAME} doesn't")
        self.assertEqual(w["legacy265"], "never replaced: it is over the upgrade until score, where Radarr/Sonarr stops upgrading")
        self.assertIn("x264 Tier 3 or higher", w["legacy264lo"])          # 1.0.9: Tier 3 is 1700
        self.assertEqual(S.legacy_where_words(5500, L["levels"], 5600, 100), "above every rank: no ranked release "
                                                                             "replaces it")
        self.assertTrue(S.legacy_where_words(500, L["levels"], 5600, 100).startswith("below every rank"))
        self.assertEqual(S.legacy_where_words(None, L["levels"], 5600, 100), "not used on this library")

    def test_labels_from_the_data(self):
        d = {"legacy_labels": {"legacy264": ["Legacy import x264", "LEGACY264"],
                               "legacyreplace": ["Legacy import (replace me)", "LEGACYREPLACE"],
                               "noscore": ["No score", "NOSCORE"]},
             "scores": {"legacy264": 1950, "legacyreplace": 10}}
        self.assertEqual(list(S.legacy_label_keys(d)), ["legacy264", "legacyreplace"])     # one with a score only
        self.assertEqual(S.legacy_label_word(d, "legacyreplace"), "Legacy import (replace me, LEGACYREPLACE)")
        self.assertEqual(S.legacy_label_word(d, "legacy264"), "Legacy import x264 (LEGACY264)")
        self.assertIsNone(S.legacy_label_word(d, "prof"))


class Staging(CH.Base):
    def edits(self):
        return self.svc.pending_edits()

    def test_place_stages_the_score_override(self):
        before = self.live_cfg()
        words = self.svc.stage_legacy("legacy264", "radarr", "above:mid")
        self.assertEqual(words, ["radarr: Legacy import x264 (LEGACY264) ranks just above x265 Tier 7 (dkore, GRiMM, TimeDistortion) (score 2,350)"])
        self.assertEqual(self.edits(), [{"kind": "score", "instance": "radarr", "key": "legacy264", "value": 2350,
                                         "place": "above:mid"}])
        self.assertEqual(self.live_cfg(), before)                         # staged only: the live config is untouched
        with open(self.svc.pending_files()["instances.json"]) as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["score_overrides"], {"legacy264": 2350})
        # the same edit key as Changes → Score override: a raw score replaces it, Unstage takes it away
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "legacy264", "value": "2000"})
        self.assertEqual(self.edits(), [{"kind": "score", "instance": "radarr", "key": "legacy264", "value": 2000}])
        self.svc.unstage(0)
        self.assertEqual(self.edits(), [])

    def test_a_label_between_qxr_and_sartre_and_one_saved_there_before(self):
        """1.2.10: the page's words for the place a press stages, and for the 4,100 an older version saved"""
        where = lambda: next(r["where"] for r in self.svc.legacy_view("radarr")["labels"] if r["key"] == "legacy264")
        words = self.svc.stage_legacy("legacy264", "radarr", "above:qxr")
        self.assertEqual(words, ["radarr: Legacy import x264 (LEGACY264) ranks just above x265 QxR (score 4,099)"])
        self.assertIn("above x265 QxR: a release ranked x265 Sartre or higher replaces it", where())
        self.svc.discard()
        c = self.live_cfg()
        c["instances"]["radarr"]["score_overrides"] = {"legacy264": 4100}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.assertTrue(where().startswith("never replaced: it is at the upgrade until score"), where())
        self.svc.stage_legacy_step("legacy264", "radarr", "down")
        self.assertEqual(self.edits()[0]["value"], 4099)
        self.svc.stage_legacy_step("legacy264", "radarr", "up")
        self.assertEqual(self.edits(), [])

    def test_never_and_all_libraries(self):
        words = self.svc.stage_legacy("legacy264", "*", "never")
        self.assertEqual({e["instance"] for e in self.edits()}, {"radarr", "radarr-disney", "sonarr", "sonarr-kids"})
        self.assertTrue(all(e["value"] == (4100 if e["instance"].startswith("radarr") else 3700)
                            and e["place"] == "never" for e in self.edits()))
        self.assertIn("sonarr: Legacy import x264 (LEGACY264) is never replaced (score 3,700)", words)
        # LEGACY265 is at 5600 by default, over the cutoff: "never" doesn't lower it, so nothing is staged
        self.assertEqual(self.svc.stage_legacy("legacy265", "radarr", "never"),
                         ["radarr: Legacy import x265 (LEGACY265) is at its default already"])

    def test_default_removes_or_unstages(self):
        # radarr-disney has legacy264 1550 in its config: the default stages the override's removal
        self.svc.stage_legacy("legacy264", "radarr-disney", "default")
        self.assertEqual(self.edits(), [{"kind": "score", "instance": "radarr-disney", "key": "legacy264",
                                         "value": None}])
        # radarr has none: a staged place comes off the list, nothing else is staged
        self.svc.stage_legacy("legacy264", "radarr", "above:t1")
        self.svc.stage_legacy("legacy264", "radarr", "default")
        self.assertEqual([e["instance"] for e in self.edits()], ["radarr-disney"])
        self.assertEqual(self.svc.stage_legacy("legacy264", "radarr", "default"),
                         ["radarr: Legacy import x264 (LEGACY264) is at its default already"])

    def test_refusals(self):
        for inst in ("radarr-4k", "radarr-archive", "sonarr-4k", "sonarr-cartoons", "nope"):   # read only, add-on,
            with self.assertRaisesRegex(ValueError, "Managed libraries"):                       # ladder, unknown
                self.svc.stage_legacy("legacy264", inst, "never")
        with self.assertRaisesRegex(ValueError, "Label"):
            self.svc.stage_legacy("prof", "radarr", "never")            # a rank, not a legacy label
        with self.assertRaisesRegex(ValueError, "Place"):
            self.svc.stage_legacy("legacy264", "radarr", "2350")         # a number is the raw form's, not this one's
        with self.assertRaisesRegex(ValueError, "isn't on this library"):
            self.svc.stage_legacy("legacy264", "radarr", "above:nope")
        self.assertEqual(self.edits(), [])
        # a "place" never comes from a form: stage() keeps it only on a legacy label, and only a known token
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750", "place": "never"})
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "legacy264", "value": "2000", "place": "<b>"})
        self.assertTrue(all("place" not in e for e in self.edits()))

    def test_preset_only_raises(self):
        v = self.svc.legacy_view("radarr")
        self.assertEqual(v["preset_at"], "x265 Tier 7 (all three ranks)")
        pre = {(n, k): (a, b) for n, k, a, b in v["preset"]}
        self.assertEqual(pre[("radarr", "legacy264")], (1990, 2350))
        self.assertNotIn(("radarr", "legacy265"), pre)                  # 5600: already higher, never lowered
        self.assertNotIn(("radarr", "legacy264hq"), pre)                # 2450, like Large x264: already higher
        self.assertNotIn(("radarr", "legacy264lo"), pre)                # low-bitrate files stay replaceable
        words = self.svc.stage_legacy_preset("radarr")
        self.assertEqual(words, ["radarr: Legacy import x264 (LEGACY264) ranks just above x265 Tier 7 (dkore, GRiMM, TimeDistortion) (score 2,350)"])
        self.assertFalse([r for r in self.svc.legacy_view("radarr")["preset"] if r[0] == "radarr"])
        with self.assertRaisesRegex(ValueError, "nothing was staged"):
            self.svc.stage_legacy_preset("radarr")
        self.svc.stage_legacy_preset("*")
        self.assertEqual({e["instance"] for e in self.edits()}, {"radarr", "radarr-disney", "sonarr", "sonarr-kids"})
        with self.assertRaisesRegex(ValueError, "Managed libraries"):
            self.svc.stage_legacy_preset("radarr-4k")


class StagedLadder(CH.Base):
    """1.2.10 (F10-1): with a rank move staged, the place shown and the place staged come from one ladder, the staged
    one. The press read the live one and staged another score than the one offered"""
    def setUp(self):
        super().setUp()
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "3500"})
        self.rest = self.svc.pending_edits()

    def test_every_offered_place_stages_the_score_it_shows(self):
        v = self.svc.legacy_view("radarr")
        live = {(lv["hi"], lv["lo"]) for lv in ladder()["levels"]}
        self.assertNotEqual({(lv["hi"], lv["lo"]) for lv in self.svc._staged_legacy_ladders(
            self.svc.load_model(), self.rest)["radarr"]["levels"]}, live)
        self.assertTrue(v["options"])
        for place, _, score in v["options"]:
            with self.subTest(place=place):
                self.svc._write_pending(self.rest)
                self.svc.stage_legacy("legacy264", "radarr", place)
                got = T.Builder(self.svc._staged_model(self.svc.pending_edits()), "radarr").scores()["legacy264"]
                self.assertEqual(got, score)

    def test_never_uses_the_staged_line(self):
        self.svc.stage({"kind": "profile", "instance": "radarr", "section": "thresholds", "match": "",
                        "value": {"cutoffFormatScore": 4600}})
        L = self.svc._staged_legacy_ladders(self.svc.load_model(), self.svc.pending_edits())["radarr"]
        self.assertEqual(L["cutoff"], 4600)
        self.svc.stage_legacy("legacy264", "radarr", "never")
        e = next(e for e in self.svc.pending_edits() if e.get("key") == "legacy264")
        self.assertEqual(e["value"], 4600)


class Block(CH.Base):
    def test_block_words(self):
        h = S.legacy_labels_html(self.svc.legacy_view("radarr"))
        self.assertIn("<section id=legacy class='legacy fold'><details><summary><h2>Legacy labels <span class=mut>", h)  # 1.1.2
        self.assertIn("<b>Legacy import x265</b> <span class=mut>(LEGACY265)</span>", h)
        # where it sits, what replaces it, what doesn't: a line each (1.0.10)
        self.assertIn("<span class=ln>sits above x264 Tier 1:</span><span class=ln>a release ranked x265 Tier 7 (all "
                      "three ranks) or higher replaces it</span>", h)
        # 1.1.2 (the owner's decision 1 of 2026-12-21): this block only reads; a label is placed and the preset staged
        # on the Ladder
        self.assertNotIn("<form", h)
        self.assertIn("href='/ladder?lib=radarr&amp;row=legacy264#lr-legacy264'", h)
        self.assertIn("radarr-disney 1,550 <span class=mut>your override</span>", h)
        self.assertIn("Not listed: radarr-4k, radarr-archive, sonarr-4k, sonarr-cartoons", h)
        self.assertIn("Prefer legacy files over low ranks", h)
        assert_scripts_ok(self, h)
        self.svc.stage_legacy("legacy264", "radarr", "above:mid")
        h = S.legacy_labels_html(self.svc.legacy_view("radarr"))
        self.assertIn("<span class='pill p-run'>staged: 2,350</span>", h)

    def test_replace_label_has_no_control(self):
        """LEGACYREPLACE (package G): shown with its words, no Rank it like, never in the preset, refused if posted"""
        v = self.svc.legacy_view("radarr")
        row = next(r for r in v["labels"] if r["key"] == "legacyreplace")
        self.assertEqual(row["where"], "marked for replacement: any ranked release replaces it")
        self.assertNotIn("legacyreplace", {k for _, k, _, _ in v["preset"]})
        h = S.legacy_labels_html(v)
        self.assertIn("(LEGACYREPLACE)", h)
        self.assertNotIn("name=key value='legacyreplace'", h)
        with self.assertRaisesRegex(ValueError, "marks files to be replaced"):
            self.svc.stage_legacy("legacyreplace", "radarr", "never")
        self.assertEqual(self.svc.pending_edits(), [])

    def test_nothing_without_a_managed_library(self):
        self.assertEqual(S.legacy_labels_html({}), "")


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def test_post_and_changes_line(self):
        code, _, r = self.req("POST", S.LEGACY_POST, {"key": "legacy264", "instance": "radarr", "place": "above:mid"},
                              dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertRegex(loc, r"^/ladder\?lib=radarr&tab=own&at=legacy&msg=[0-9a-f]{12}#legacy\Z")
        body = self.req("GET", loc.split("#")[0])[1].decode()
        blk = body[body.index("<section id=legacy"):]
        self.assertIn("Staged: radarr: Legacy import x264 (LEGACY264) ranks just above x265 Tier 7 (dkore, GRiMM, TimeDistortion) "
                      "(score 2,350).", blk)
        self.assertEqual(body.count("id=msg"), 1)
        ch = self.req("GET", "/changes")[1].decode()
        self.assertIn("radarr: Legacy import x264 (LEGACY264) ranks just above x265 Tier 7 (dkore, GRiMM, TimeDistortion) (score 2,350) "
                      "<a class=small href='/ladder?lib=radarr#lr-legacy264'>Ladder →</a>", ch)
        # the preset button and a refusal (a read-only library) land back on the block
        code, _, r = self.req("POST", S.LEGACY_POST, {"preset": "low", "instance": "radarr-4k"},
                              dict(self.origin, Accept="text/html"))
        self.assertRegex(r.getheader("Location"), r"^/ladder\?lib=radarr-4k&tab=own&at=legacy&error=[0-9a-f]{12}#legacy\Z")
        self.assertEqual(self.req("POST", S.LEGACY_POST, {"key": "legacy264", "instance": "radarr"}, self.origin)[0],
                         400)                                            # no place picked
        self.assertIn(S.LEGACY_POST, S.CHANGE_POSTS)

    def test_changes_form_words_and_link(self):
        h = self.req("GET", "/changes")[1].decode()
        sc = h[h.index("action='/changes/score'"):]
        sc = sc[:sc.index("</form>")]
        # 1.1.2 (the owner's decision of 2026-12-21): a rank's or a legacy label's score is set on the Ladder only, so
        # Score override leaves them out and says where they are
        self.assertNotIn("value='legacy264'", sc)
        self.assertNotIn("value='legacy264lo'", sc)
        self.assertIn("legacy labels</span> are set on the <a href='/ladder'>Ladder</a>.", sc)


if __name__ == "__main__":
    unittest.main()
