"""1.1.3, the review of To fix's alerts, Suggestions (SUGG-1 to SUGG-10): far smaller compares like with like and leaves
clips out, a guide's row says what the other guide thinks, a staged group isn't asked for again, a plain SDR 4K file is a
note, Keep isn't suggested where nothing would replace the copy, no button on a file it would leave as it is, and
file-only advice that is true for the format. For each count that drops, a real case still counts.
Offline, made-up titles and libraries.
Run: PYTHONPATH=tests python3 -m unittest test_fix113c_sugg"""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_fix_rows as B1  # noqa: E402
import test_adversarial as RV  # noqa: E402
from test_fixhub import wj  # noqa: E402

AT = "2026-12-22T06:00:00"
_ids = iter(range(1, 10 ** 6))


def show(name, gbh, n=6, group="LEGACY265", season=1, minutes=60, runtime="1:00:00", genres=("Drama",), src="webRip",
         profile=1, **it):
    """n episodes of one made-up show, each gbh GB an hour"""
    item = dict({"id": next(_ids), "title": name, "runtime": minutes, "genres": list(genres),
                 "qualityProfileId": profile}, **it)
    return [(item, {"id": next(_ids), "seasonNumber": season, "releaseGroup": group, "size": gbh * minutes / 60 * 1e9,
                    "relativePath": f"{name}.S01E{k:02d}.mkv", "quality": {"quality": {"resolution": 1080, "source": src}},
                    "mediaInfo": {"videoCodec": "x265", "runTime": runtime}}) for k in range(n)]


def small(files, **kw):
    kw.setdefault("encoders", {"legacy265", "tinyenc"})
    return T.size_outliers(T.size_bands(files), **kw)


def titles(rows):
    return sorted({r["title"] for r in rows})


LIVE = [f for k in range(5) for f in show(f"Live Drama {k}", 2.0)]
CARTOONS = [f for k in range(4) for f in show(f"Cartoon {k}", 0.4, genres=("Animation", "Comedy"))]


class FarSmaller(unittest.TestCase):
    """SUGG-1 and SUGG-2"""

    def test_a_cartoon_is_not_measured_against_live_action(self):
        self.assertEqual(small(LIVE + CARTOONS), [])
        # Sonarr's series type says it too, without a genre
        self.assertEqual(small(LIVE + show("Drawn", 0.4, n=3, seriesType="anime")), [])

    def test_a_really_broken_encode_is_still_listed(self):
        rows = small(LIVE + CARTOONS + show("Starved Movie Night", 0.3, n=2) +
                     show("Broken Cartoon", 0.05, n=1, genres=("Animation",)))
        self.assertEqual(titles(rows), ["Broken Cartoon", "Starved Movie Night"])
        self.assertEqual({r["title"]: (r["norm"], r["of"]) for r in rows},
                         {"Broken Cartoon": ("group", "animation"), "Starved Movie Night": ("group", "live action")})

    def test_one_bad_episode_of_a_show_is_listed_by_the_shows_own_norm(self):
        good = show("Long Saga", 2.0, n=8)
        bad = show("x", 0.3, n=1)[0][1]
        rows = small(good + [(good[0][0], bad)])
        self.assertEqual([(r["title"], r["norm"], r["n"]) for r in rows], [("Long Saga", "show", 9)])

    def test_a_live_action_show_starved_as_a_whole_is_still_listed(self):
        rows = small(LIVE + show("Starved Bureau", 0.45, n=10))
        self.assertEqual((titles(rows), len(rows), rows[0]["norm"]), (["Starved Bureau"], 10, "group"))

    def test_a_web_dl_and_an_efficient_title_are_measured_by_their_own_show(self):
        netw = [f for k in range(4) for f in show(f"Web Show {k}", 4.0, group="NetRip", src="web")]
        low = show("Low Stream", 1.0, group="NetRip", src="web")
        self.assertEqual(small(netw + low), [])                            # the service's own small stream
        odd = show("x", 0.2, n=1, group="NetRip", src="web")[0][1]
        self.assertEqual(titles(small(netw + low + [(low[0][0], odd)])), ["Low Stream"])   # one broken download
        # an encoder's file labeled WEB-DL is an encode
        self.assertEqual(titles(small(LIVE + show("Starved Label", 0.3, n=2, src="web"))), ["Starved Label"])
        eff = show("Chosen Small", 0.5, n=6, profile=9)
        self.assertEqual(small(LIVE + eff, small_profiles={9}), [])
        self.assertEqual(titles(small(LIVE + eff)), ["Chosen Small"])      # on another profile it is listed

    def test_no_fair_norm_no_row(self):
        self.assertEqual(small(show("Only Show", 2.0, n=9)[:9] + show("Lone", 0.3, n=2)), [])   # one show is no norm

    def test_clips_and_specials_are_left_out(self):
        clip = show("Clip Show", 0.01, n=1, minutes=30, runtime="1:30")
        special = show("Clip Show", 0.1, n=1, season=0, minutes=45, runtime="45:00")
        self.assertEqual(small(LIVE + clip + special), [])
        self.assertIsNone(T.size_hours(clip[0][0], clip[0][1]))
        # a file the arr never measured still goes by the title's runtime
        f = dict(clip[0][1], mediaInfo={})
        self.assertEqual(T.size_hours(clip[0][0], f), 0.5)


def outlier(**kw):
    return dict({"title": "Starved Bureau", "year": None, "season": 1, "group": "legacy265", "group_name": "LEGACY265",
                 "res": 1080, "codec": "x265", "gbh": 0.42, "median": 2.1, "n": 120, "norm": "group",
                 "of": "live action", "file": "Starved.Bureau.S01E02.mkv", "item_id": 7, "file_id": 70}, **kw)


class SizeRows(B1.Base):
    """SUGG-1 and SUGG-9 on To fix"""

    def rows(self, *rs):
        svc = self.service(jobs={})
        lib = next(n for n, c in svc.cfg["instances"].items() if c.get("app") == "sonarr" and c.get("mode") == "tiered")
        wj(self.state, "group-audit.json", {"at": AT, "instances": {lib: {"app": "sonarr", "rows": [],
                                                                          "size_outliers": list(rs)}}})
        return self.items(svc, "size")

    def test_the_row_says_what_it_was_measured_against(self):
        a, b = self.rows(outlier(), outlier(norm="show", file_id=71, item_id=8, title="Other"))
        self.assertIn("your older live action x265 imports (LEGACY265) are usually 2.1 GB/h", a["detail"])
        self.assertIn("this show's other LEGACY265 files are usually 2.1 GB/h", b["detail"])
        self.assertNotIn("older version", a["detail"])

    def test_an_older_report_says_its_comparison_was_cruder(self):
        r = outlier()
        del r["norm"], r["of"]
        self.assertIn("run it again first", self.rows(r)[0]["detail"])

    def test_no_button_where_the_label_would_change_nothing(self):
        ok, left = self.rows(outlier(left="", left_why=""),
                             outlier(file_id=71, item_id=8, title="Other", left="title-unmonitored",
                                     left_why="the title isn't monitored, so the upgrade search leaves it alone"))
        self.assertTrue(ok.get("gate"))
        self.assertFalse(left.get("gate"))
        self.assertIn("isn't monitored", left["fix"])

    def test_group_audit_knows_why_a_file_is_left(self):
        m = RV.Base("run_cmd")
        m.setUp()
        self.addCleanup(m.doCleanups)
        self.addCleanup(m.tearDown)
        prof = {"id": 1, "name": "1080p", "upgradeAllowed": True, "cutoffFormatScore": 5000}
        f = {"id": 70, "seasonNumber": 1, "releaseGroup": "LEGACY265", "relativePath": "a.mkv",
             "quality": {"quality": {"name": "WEBDL-1080p", "resolution": 1080}}}
        it = {"id": 7, "title": "Starved Bureau", "monitored": False, "seasons": [{"seasonNumber": 1, "monitored": True}]}
        code, why = T.size_row_left(m.model, "sonarr", it, prof, f)
        self.assertTrue(code and why)
        self.assertEqual(T.size_row_left(m.model, "sonarr", dict(it, monitored=True), prof, f), ("", ""))
        self.assertTrue(T.size_row_left(m.model, "sonarr", dict(it, monitored=True), dict(prof, upgradeAllowed=False),
                                        f)[0])


def cond(*groups):
    return {g: f"ReleaseGroupSpecification: ^({g})$" for g in groups}


SPECS = {"radarr/lq": cond("AgreeLow", "OnlyTrashLow"), "radarr/hd-bluray-tier-01": cond("BothTop"),
         "radarr/web-tier-02": cond("AgreeRank"), "sonarr/bad-dual-groups": cond("BothLow")}
CFS = {"Banned Groups": ["BothLow", "AgreeRank", "OnlyDictLow"], "1080p Quality Tier 1": ["BothTop"],
       "1080p Quality Tier 6": ["AgreeLow", "OnlyDictTier"]}
DICT_ROWS = [
    {"kind": "dict_banned_ranked", "group": "AgreeRank", "ours": ["x264 list br2"], "note": "Dictionarry bans it (Banned "
     "Groups); your tiers rank it"},
    {"kind": "dict_banned_ranked", "group": "BothLow", "ours": ["x264 list br3"], "files": 2, "note": "Dictionarry bans it "
     "(Banned Groups); your tiers rank it"},
    {"kind": "dict_banned_ranked", "group": "OnlyDictLow", "ours": ["x264 list br3"], "note": "Dictionarry bans it"},
    {"kind": "dict_tier_lq", "group": "AgreeLow", "ours": ["lq_soft"], "note": "Dictionarry tiers it; you list it as LQ"},
    {"kind": "dict_tier_lq", "group": "OnlyDictTier", "ours": ["lq_soft"], "note": "Dictionarry tiers it"},
    {"kind": "dict_tier_lq", "group": "BothTop", "ours": ["x264 list br1", "x264 list demoted", "lq_soft"],
     "note": "Dictionarry tiers it (1080p Quality Tier 1); you list it as LQ"}]
TRASH_ROWS = [
    {"kind": "conflict", "group": "BothLow", "trash": ["sonarr/bad-dual-groups"], "ours": ["x264 list br3"], "note": "n"},
    {"kind": "conflict", "group": "BothTop", "trash": ["radarr/hd-bluray-tier-01"], "ours": ["lq_soft"], "note": "n"},
    {"kind": "new_lq", "group": "OnlyTrashLow", "trash": ["radarr/lq"], "ours": [], "note": "n"}]


class Guides(B1.Base):
    """SUGG-3, SUGG-4 and SUGG-6"""

    def svc_(self):
        svc = self.service(jobs={})
        wj(self.state, "dict-watch.json", {"at": AT, "cfs": CFS, "rows": DICT_ROWS})
        wj(self.state, "trash-watch.json", {"at": AT, "specs": SPECS, "rows": TRASH_ROWS})
        return svc

    def by(self, svc, area):
        return {i["what"]: i for i in self.items(svc, area)}

    def test_a_guide_that_agrees_with_you_makes_it_a_note(self):
        svc = self.svc_()
        d = self.by(svc, "dict")
        for g, words in (("AgreeLow", "TRaSH lists it as low quality too, as Optimizearr does"),
                         ("AgreeRank", "TRaSH ranks it too, as Optimizearr does")):
            self.assertTrue(d[g].get("info"), g)
            self.assertIn(words, d[g]["detail"])
            self.assertFalse(d[g].get("stage"), g)

    def test_what_is_real_still_counts_once_with_its_button(self):
        svc = self.svc_()
        d, t = self.by(svc, "dict"), self.by(svc, "trash")
        self.assertIn("both guides differ from Optimizearr", d["BothTop"]["detail"])
        self.assertEqual(d["BothTop"]["stage"]["fields"]["tier"], "t1")        # what both say, never 0 points
        self.assertEqual(d["BothLow"]["stage"]["fields"]["tier"], "lq")
        self.assertIn("You have 2 files from it", d["BothLow"]["detail"])
        self.assertEqual(d["OnlyDictTier"]["stage"]["fields"]["tier"], "none")
        self.assertIn("TRaSH doesn't list it", d["OnlyDictTier"]["detail"])
        self.assertFalse(d["OnlyDictLow"].get("info"))
        self.assertEqual(svc.fix_counts()["dict"], 4)
        self.assertEqual(svc.fix_counts()["trash"], 1)                         # the two others are Dictionarry's rows
        self.assertIn("counted once, under Differences from Dictionarry", t["BothTop"]["detail"])
        self.assertFalse(t["OnlyTrashLow"].get("info"))
        self.assertIn("Dictionarry doesn't list it", t["OnlyTrashLow"]["detail"])
        # both guides first, notes last
        order = [i["what"] for i in self.items(svc, "dict")]
        self.assertEqual(set(order[:2]), {"BothTop", "BothLow"})
        self.assertEqual(set(order[-2:]), {"AgreeLow", "AgreeRank"})

    def test_a_rank_is_yours_only_when_you_moved_it(self):
        """1.2.3 (FIRST-4): "you rank it" only for a group the owner moved, now or on Changes"""
        svc = self.svc_()
        self.assertIn("but Optimizearr ranks it", self.by(svc, "dict")["BothLow"]["detail"])
        self.assertIn("but Optimizearr lists it as", self.by(svc, "dict")["BothTop"]["detail"])
        svc._stage({"kind": "move", "group": "BothLow", "tier": "lq"})
        self.assertIn("but you rank it", self.by(svc, "dict")["BothLow"]["detail"])
        ours = next(r["ours"] for r in DICT_ROWS if r["group"] == "BothTop")
        with mock.patch.object(svc, "placed_groups", return_value={"bothtop": "LQ"}), \
                mock.patch.object(S.arrtool, "group_position", return_value=ours):
            d = self.by(svc, "dict")
            self.assertIn("but you list it as", d["BothTop"]["detail"])
            self.assertIn("both guides differ from you", d["BothTop"]["detail"])
            self.assertIn("as Optimizearr does", d["AgreeLow"]["detail"])
        svc.tiers_legacy = lambda: True                  # the owner's own full copy of the ranks
        self.assertIn("as you do", self.by(svc, "dict")["AgreeLow"]["detail"])

    def test_notes_come_last_with_nothing_to_select(self):
        h = S.render_fix(self.items(self.svc_(), "trash"), area="trash")
        self.assertLess(h.index("OnlyTrashLow"), h.index("BothTop"))
        self.assertNotIn("Select these", h)
        self.assertIn("Select these 4", S.render_fix(self.items(self.svc_(), "dict"), area="dict"))

    def test_two_guides_that_disagree_push_no_button(self):
        v = S.guide_verdicts({"specs": {"radarr/lq": cond("Split")}}, {"cfs": {"1080p Quality Tier 1": ["Split"]}})
        r = S.guide_view("trash", {"kind": "new_lq", "group": "Split", "trash": ["radarr/lq"], "ours": []}, v)
        self.assertEqual((r["note"], r["tier"]), (True, None))
        self.assertIn("The guides disagree: Dictionarry has it in Tier 1", " ".join(r["words"]))
        # a tier the other guide doesn't share, and one it does
        v = S.guide_verdicts({}, {"cfs": {"1080p Quality Tier 1": ["Mis"], "1080p Quality Tier 2": ["Two"]}})
        row = {"kind": "tier_mismatch", "trash": ["radarr/hd-bluray-tier-02"], "ours": ["x264 list br1"],
               "note": "radarr: TRaSH tier 2, yours T1"}
        self.assertTrue(S.guide_view("trash", dict(row, group="Mis"), v)["note"])
        two = S.guide_view("trash", dict(row, group="Two"), v)
        self.assertEqual((two["note"], two["both"], two["tier"]), (False, True, "t2"))

    def test_no_other_report_yet_says_nothing_about_it(self):
        v = S.guide_verdicts(None, {"cfs": CFS})
        r = S.guide_view("dict", DICT_ROWS[4], v)
        self.assertEqual((r["words"], r["note"], r["tier"]), ([], False, "none"))

    def test_a_staged_group_is_staged_and_not_counted(self):
        svc = self.svc_()
        svc._stage({"kind": "move", "group": "BothLow", "tier": "lq"})
        d, t = self.by(svc, "dict"), self.by(svc, "trash")
        for i in (d["BothLow"], t["BothLow"]):
            self.assertTrue(i.get("staged"))
            self.assertFalse(i.get("stage"))
            self.assertEqual(i["link"], "/changes")
            self.assertIn("it waits on Changes until you Apply", i["fix"])
        self.assertEqual(svc.fix_counts()["dict"], 3)
        h = S.render_dict(svc.report("dict"), view=lambda r, v=svc.guide_views(): v("dict", r))
        self.assertIn("Staged: LQ, blocked (never grabbed), waits for Apply", h)
        self.assertNotIn("group=BothLow&amp;tier=lq#lmove", h)

    def test_a_move_for_one_library_only_still_asks(self):
        svc = self.svc_()
        lib = next(n for n, c in svc.cfg["instances"].items() if c.get("app") == "radarr" and c.get("mode") == "tiered")
        svc.pending_edits = lambda: [{"kind": "move", "group": "BothLow", "tier": "lq", "instance": lib}]
        self.assertFalse(svc.guide_views()("dict", DICT_ROWS[1])["staged"])

    def test_both_pages_say_it_and_name_the_rank_in_effect(self):
        svc = self.svc_()
        v = svc.guide_views()
        h = S.render_dict(svc.report("dict"), view=lambda r: v("dict", r))
        self.assertIn("as you do", h)
        self.assertIn("yours: LQ, last resort", h)
        self.assertNotIn("demoted", h)
        self.assertIn("group=BothTop&amp;tier=t1#lmove", h)
        self.assertNotIn("group=AgreeLow&amp;tier=none#lmove", h)
        h = S.render_trash(svc.report("trash"), view=lambda r: v("trash", r))
        self.assertIn("counted once, under Differences from Dictionarry", h)
        self.assertIn("group=OnlyTrashLow&amp;tier=lq#lmove", h)


class TrashGap(RV.Base):
    """SUGG-5"""

    def test_a_group_the_title_format_blocks_is_no_gap(self):
        d = self.model.d
        d["lq_title"] = [["Made Up", r"-MadeUpLow$"], ["Radarr only", r"-RadarrLow$"]]
        d["lq_title_radarr_only"] = ["Radarr only"]

        def fetch(url):
            gs = ["MadeUpLow", "RadarrLow", "TrueGapGrp"] if url.endswith("/lq.json") else []
            return json.dumps({"specifications": [{"name": g, "implementation": "ReleaseGroupSpecification",
                                                   "negate": False, "fields": {"value": f"^({g})$"}} for g in gs]}).encode()
        rows, _ = T.trash_watch(self.model, fetch=fetch)
        got = {r["group"] for r in rows if r["kind"] == "new_lq"}
        self.assertNotIn("MadeUpLow", got)
        self.assertIn("RadarrLow", got)             # Sonarr's format has no such pattern: a real gap there
        self.assertIn("TrueGapGrp", got)

    def test_the_rows_say_how_many_files_you_have(self):
        rows = [{"group": "OddGrp"}, {"group": "NoneOfIt"}]
        orig = T.read_snapshot
        T.read_snapshot = lambda *a: {"instances": {"radarr": {"files": [{"group": "oddgrp"}, {"group": "OddGrp"}]}}}
        try:
            T.group_files_owned(self.model, rows)
        finally:
            T.read_snapshot = orig
        self.assertEqual([r["files"] for r in rows], [2, 0])


class Hdr(B1.Base):
    """SUGG-7"""

    def test_what_the_report_says_of_an_sdr_file(self):
        def f(name, scene=None):
            return ({"title": "Made Up"}, {"id": 1, "relativePath": name, "sceneName": scene, "releaseGroup": "GRP",
                                           "quality": {"quality": {"resolution": 2160}},
                                           "mediaInfo": {"resolution": "3840x2160", "videoDynamicRangeType": ""}})
        m = RV.Base("run_cmd")
        m.setUp()
        self.addCleanup(m.doCleanups)
        self.addCleanup(m.tearDown)
        files = [f("Made.Up.2160p-GRP.mkv"), f("Made Up {edition-Upscaled} 2160p.mkv"),
                 f("Made.Up.mkv", "Made.Up.1985.2160p.SDR.HEVC-GRP"), f("SDRama.2160p-GRP.mkv")]
        rows = T.hdr_rows(m.model, [], files)
        rows = rows[0] if isinstance(rows, tuple) else rows
        self.assertEqual([r.get("sdr") for r in rows], [None, "upscaled", "named", None])
        self.assertNotIn("likely exists", json.dumps(rows))

    def test_what_a_name_leaves_out_is_one_note_a_library(self):
        """1.3.0 (M3-5)"""
        svc = self.service(jobs={})
        wj(self.state, "hdr-audit.json", {"at": AT, "instances": {}, "notes": {"radarr": {
            "bits10": {"count": 7, "titles": [f"Made Up {i}" for i in range(7)], "ids": list(range(7))},
            "hdr": {"count": 1, "titles": ["Made Up Z"], "ids": [9]}}, "gone": {"hdr": {"count": 1, "titles": ["X"], "ids": [1]}}}})
        rows = [i for i in svc.fix_items() if i["area"] == "hdr"]
        self.assertEqual([i["what"] for i in rows], ["7 files with 10-bit x264 video", "1 file under 4K with HDR that their names don't say"])
        self.assertTrue(all(i["info"] and not i.get("acts") for i in rows))                 # a fact: never counted, no button
        self.assertIn("no score changes", rows[0]["fix"])

    def test_sdr_is_a_note_and_dolby_vision_still_counts(self):
        svc = self.service(jobs={})
        old = "SDR at 2160p: an HDR release likely exists"
        wj(self.state, "hdr-audit.json", {"at": AT, "instances": {"radarr": {"rows": [
            {"title": "Plain", "year": 1990, "range": "", "problems": [old]},
            {"title": "Upscale", "year": 1991, "range": "", "sdr": "upscaled", "problems": ["SDR at 2160p: x"]},
            {"title": "Wrong Colors", "year": 2020, "range": "DV", "problems": [T.HDR_FLAGS["DV"]]}]}}})
        rows = {i["what"]: i for i in self.items(svc, "hdr")}
        self.assertEqual(set(rows), {"Plain (1990)", "Wrong Colors (2020)"})
        self.assertTrue(rows["Plain (1990)"].get("info"))
        self.assertNotIn("likely exists", rows["Plain (1990)"]["detail"])
        self.assertIn("can't tell whether an HDR release exists", rows["Plain (1990)"]["fix"])
        self.assertEqual(svc.fix_counts()["hdr"], 1)

    def test_a_suggestion_is_no_needs_you_on_the_title_page(self):
        from test_ux104_p11 import movie
        fix = {"area": "hdr", "what": "Oak Tree", "library": "radarr", "id": "x"}
        st = S.title_state(movie(), {"fix": [fix]})
        self.assertFalse(st["needs"])
        self.assertIn("1 suggestion", S.title_state_tail(st, "radarr"))
        self.assertTrue(S.title_state(movie(), {"fix": [dict(fix, area="loops")]})["needs"])


class Keep(unittest.TestCase):
    """SUGG-8"""
    PROF = {"id": 1, "name": "1080p", "upgradeAllowed": True, "cutoffFormatScore": 5000, "cutoff": 3,
            "items": [{"quality": {"id": 3, "name": "WEBDL-1080p"}, "allowed": True}]}

    @staticmethod
    def f(score, season=1):
        return {"seasonNumber": season, "customFormatScore": score, "quality": {"quality": {"id": 3}}}

    def test_moot_only_when_nothing_would_replace_the_copy(self):
        it = {"id": 1, "monitored": True}
        full = [self.f(5200), self.f(5000)]
        self.assertTrue(T.keep_moot(None, "sonarr", it, self.PROF, full))
        self.assertTrue(T.keep_moot(None, "sonarr", it, self.PROF, full + [self.f(0, 0)]))      # a special doesn't count
        self.assertFalse(T.keep_moot(None, "sonarr", it, self.PROF, full + [self.f(100)]))      # one can still go
        self.assertFalse(T.keep_moot(None, "sonarr", it, self.PROF, []))
        self.assertTrue(T.keep_moot(None, "sonarr", dict(it, monitored=False), self.PROF, [self.f(1)]))
        self.assertTrue(T.keep_moot(None, "sonarr", it, dict(self.PROF, upgradeAllowed=False), [self.f(1)]))

    def test_a_movie_reads_its_scored_file(self):
        class Cli:
            def get(self, p):
                return [{"customFormatScore": 5100, "quality": {"quality": {"id": 3}}}]
        self.assertTrue(T.keep_moot(Cli(), "radarr", {"id": 1, "monitored": True}, self.PROF))


class KeepRows(B1.Base):
    def test_an_older_report_leaves_out_what_the_audit_found_settled(self):
        svc = self.service(jobs={})
        lib = next(n for n, c in svc.cfg["instances"].items() if c.get("app") == "sonarr" and c.get("mode") == "tiered")
        svc.safe_overlay_choices = lambda: {lib: ["Keep", "Efficient"]}

        def r(i, title, prof="1080p"):
            return {"kind": "keep", "instance": lib, "app": "sonarr", "id": i, "title": title, "plays": 5, "profile": prof}
        wj(self.state, "watch-audit.json", {"at": AT, "rows": [
            r(1, "At Target"), r(2, "Chosen Small", "1080p" + T.SEP + "Efficient"), r(3, "Still Moving"),
            r(4, "One Season Done")]})
        wj(self.state, T.MONITOR_REVIEW_FILE, {"at": AT, "instances": {lib: {"app": "sonarr", "low": [], "done": [
            {"item": 1, "whole": True, "season": None}, {"item": 4, "season": 1}]}}})
        rows = {i["what"]: i for i in self.items(svc, "keep")}
        self.assertEqual(set(rows), {"Still Moving", "One Season Done"})
        self.assertIn("new episodes keep their first copy", rows["Still Moving"]["fix"])


class FileOnly(unittest.TestCase):
    """SUGG-10"""

    def words(self, *names):
        return " ".join(T.file_only_words("radarr", {"formats": [[n, -500] for n in names], "gap": 500}))

    def test_each_kind_of_format_gets_advice_that_is_true_for_it(self):
        self.assertIn("An MKV from another group would not carry it", self.words("MP4"))
        self.assertIn("a group that isn't on that list", self.words("LQ groups (last resort)"))
        self.assertIn("A different release may not carry it", self.words("My Own Rule"))
        lang = self.words("Not original language")
        self.assertIn("Check the file's audio", lang)
        self.assertIn("Leave the format's score alone", lang)
        self.assertNotIn("change that format's score", lang)
        self.assertNotIn("the copy it brings would", self.words("MP4"))


if __name__ == "__main__":
    unittest.main()
