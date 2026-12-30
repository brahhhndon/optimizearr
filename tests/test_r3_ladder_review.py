"""1.1.2, the live review of 2026-12-21 (findings-ranks.json, the Ladder's part of findings-mobile.json): the Ladder as
the owner's one pane for ranks. Every rank down to the LQ ones, one line a score where upgrades stop naming every
profile that stops there, profile names that can't clash, the staged list over the table, file counts that add up,
and a phone row that is a card. Staging stays the existing routes. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_r3_ladder_review -v"""
import json
import os
import re
import sys
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_r112_a_cache as AC  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402


def css(name):
    with open(os.path.join(ROOT, "ui", "css", name), encoding="utf-8") as fh:
        return fh.read()


class Profiles(unittest.TestCase):
    """ranks-3, ranks-4"""

    def test_no_copy_of_a_copy_and_base_apart(self):
        R = {"thresholds": {"cutoffFormatScore": 3700, "minFormatScore": -1000, "minUpgradeFormatScore": 100}}
        cfg = {"score_profiles": ["1080p", "1080p · Efficient"], "features": {"variants": ["Keep", "Efficient"]}}
        got = S._ladder_profiles(R, None, {"variants": {}}, cfg)
        names = [p["name"] for p in got]
        self.assertEqual(names, ["1080p", "1080p · Keep", "1080p · Efficient"])      # no "· Efficient · Efficient"
        eff = got[2]
        self.assertEqual((eff["base"], eff["copy"], eff["keep"]), ("1080p", "Efficient", False))
        self.assertTrue(got[1]["never"])

    def test_the_arr_profiles_when_read(self):
        R = {"thresholds": {"cutoffFormatScore": 3700}}
        cfg = {"score_profiles": ["1080p"], "features": {"variants": ["Keep", "Efficient", "Lossless"]}}
        live = [{"name": "1080p"}, {"name": "1080p · Efficient"}, {"name": "Other"}]
        self.assertEqual([p["name"] for p in S._ladder_profiles(R, None, {}, cfg, live)], ["1080p", "1080p · Efficient"])

    def test_one_line_a_score_naming_every_profile(self):
        cuts = [{"arr": 3700, "apply": 3700, "read": True, "differs": False, "profiles": ["1080p"]},
                {"arr": 3700, "apply": 3700, "read": False, "differs": False, "profiles": ["1080p · Lossless"]}]
        profs = [{"name": "1080p", "until": 3700}, {"name": "1080p · Lossless", "until": 3700},
                 {"name": "1080p · Keep", "until": 3700, "keep": True, "never": True},
                 {"name": "1080p · Efficient", "until": 2200}]
        got = S._ladder_cut_merge(cuts, profs)
        self.assertEqual([(c["arr"], c["profiles"]) for c in got],
                         [(3700, ["1080p", "1080p · Lossless"]), (2200, ["1080p · Efficient"])])
        self.assertTrue(got[1]["config"])                       # drawn though the Apps check hasn't read it

    def test_counts_add_up_for_a_joined_line_and_zero_for_a_config_one(self):
        fl = {"cuts": {}, "cut_parts": [(3700, frozenset(["A"]), 4, None), (3700, frozenset(["B"]), 3, None)],
              "staged": False}
        self.assertEqual(S._ladder_cut_counts({"arr": 3700, "profiles": ["A", "B"]}, fl), (7, None))
        self.assertEqual(S._ladder_cut_counts({"arr": 2200, "profiles": ["C"], "config": True}, fl), (0, None))

    def test_profile_table_folded(self):
        v = {"library": "sonarr", "profiles": [
            {"name": "1080p · Efficient", "copy": None, "until": 2200, "min": -1000, "step": 100},
            {"name": "1080p · Efficient · Keep", "copy": "Keep", "keep": True, "never": True}], "cutoffs": []}
        L = Ladder(S._ladder_band(v))
        band = L.section("lband")
        self.assertFalse(L.shown("lband"))                     # folded until asked for
        self.assertEqual(L.profiles, {
            "1080p · Efficient": {"until": 2200, "until-now": None, "min": -1000, "step": 100, "copy": None,
                                  "never": False, "staged": False},
            "1080p · Efficient · Keep": {"until": None, "until-now": None, "min": None, "step": None, "copy": "Keep",
                                         "never": True, "staged": False}})
        # each fact is said on its own row too
        rows = {n.get("data-profile"): n.up.text for n in L.all(data_profile=True)}
        self.assertEqual(lacks(rows["1080p · Efficient"], "“1080p · Efficient”", 2200, -1000, 100), [])
        self.assertEqual(lacks(rows["1080p · Efficient · Keep"], "Keep copy", "never upgrades"), [])
        f = band.form("/changes/profile")                      # the same staging form, in the fold
        self.assertEqual(f.hidden, {"instance": "sonarr", "section": "thresholds", "back": "ladder"})
        self.assertEqual(set(f.typed), {"min_score", "until_score", "min_upgrade"})


class RealCounts(AC.Base):
    """1.1.8: the Ladder counts the files that are there"""

    def setUp(self):
        super().setUp()
        # these tests move files over the line at x265 QxR: movies stop at 4100 from 1.2.10, so the line is set here
        c = self.live_cfg()
        c["instances"]["radarr-disney"]["thresholds"] = {"cutoffFormatScore": 3700}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.config(score_profiles=["1080p"], thresholds={"cutoffFormatScore": 3700})

    def config(self, **over):
        c = self.live_cfg()
        c["instances"]["radarr"].update(over)
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)

    def files_are(self, rows, lib="radarr"):
        T.write_snapshot(types.SimpleNamespace(state_dir=self.svc.state_dir), "snapshot-files.json.gz",
                         {lib: {"files": rows}})

    def fleet(self, quality, lib="radarr"):
        with open(os.path.join(self.svc.state_dir, S.REPORTS["fleet"]), "w") as fh:
            json.dump({"at": "2026-01-01T00:00:00", "instances": {lib: {"profiles": {"quality": quality}}}}, fh)

    def page(self, lib="radarr"):
        v = S.ladder_view(self.svc, lib, count=True)
        return v, Ladder(S.render_ladder(v))

    @staticmethod
    def film(*a):
        return dict(AC.movie(*a), res=1080)

    @staticmethod
    def zones(L):
        return {n.get("data-zone"): int(n.get("data-zone-files")) for n in L.all(data_zone=True)}

    def test_a_lq_row_shows_its_files(self):
        name = "LQ groups (last resort)"
        g = self.svc.load_model().d["lq_soft"][0]
        self.files_are([self.film(i, g, "1080p") for i in range(3)])
        v, L = self.page()
        self.assertEqual({r.key: r.files for r in L.rows if r.kind == "lq" and r.files}, {name: 3})
        self.assertEqual(L.all(data_files_other=True), [])
        self.assertEqual(sum(self.zones(L).values()), 3)

    def test_a_zone_counts_each_file_by_its_own_profile(self):
        p = "1080p"
        names = [p, p + T.SEP + "Efficient", p + T.SEP + "Keep"]
        self.files_are([self.film(i, "edge2020", names[i % 3]) for i in range(9)] + [self.film(9, "edge2020", "Someone else's")])
        self.fleet([{"name": n, "upgrades": not n.endswith("Keep"), "until_score": u}
                    for n, u in zip(names, (3700, 2200, 3700))])
        v, L = self.page()
        # the Efficient copy stops at its own line and the Keep copy never upgrades: only the first profile's 3 are open
        self.assertEqual({z: n for z, n in self.zones(L).items() if n}, {"keep": 6, "up": 3})
        said = next(n for n in L.all(data_ladder="files")).text
        self.assertEqual(lacks(said, "1 file is in profiles this library doesn't score", "each file's own profile"), [])

    def test_careful_counts_the_files_that_cross_the_line_as_the_zones_do(self):
        """1.1.8 (R4-1): not every file on the rank: a Keep copy never upgrades, an Efficient one stops lower, and a file
        with points of its own stays over the line"""
        p, qxr = "1080p", "QxR"
        names = [p, p + T.SEP + "Efficient", p + T.SEP + "Keep"]
        self.files_are([self.film(i, qxr, names[i % 3]) for i in range(9)])
        self.fleet([{"name": n, "upgrades": not n.endswith("Keep"), "until_score": u}
                    for n, u in zip(names, (3700, 2200, 3700))])
        v, L = self.page()
        self.assertEqual(self.zones(L)["keep"], 9)
        line = S._ladder_main_line(v)
        row = next(r for r in v["rows"] if r["key"] == "qxr")
        # before the press: the fold, and the line's own list
        fold = read(S._ladder_cross_html(dict(row), dict(v, shifts={("qxr", False): {"qxr": (3700, 3500)}}))).text
        self.assertIn("3 of its 9 files can be replaced", fold)
        up = dict(v, shifts={("qxr", True): {"qxr": (3500, 3700)}}, files=dict(v["files"], by={
            (row["cf"], n, 3500): 3 for n in names}))
        self.assertIn("3 of its 9 files are kept", read(S._ladder_cross_html(dict(row), up)).text)
        x = {"lib": "radarr", "cf": row["cf"], "key": "qxr", "name": "x265 QxR", "was": 3700, "now": 3500, "until": 3700,
             "raised": None, "profiles": [p], "keeps": True, "tie": None}
        self.assertIn("After Apply 3 of its 9 files become upgrade targets", S._ladder_drop_html(x, v, move=True))
        more = dict(v, files=dict(v["files"], by={**v["files"]["by"], (row["cf"], p, 4000): 2}))
        self.assertIn("After Apply 3 of its 11 files", S._ladder_drop_html(x, more, move=True))      # 4,000 - 200 stays
        self.assertIn("counted in another Careful line", S._ladder_drop_html(dict(x, profiles=["Other"]), v, move=True))
        # the line moved up over them: only the files of the profiles that stop there
        form = S._ladder_line_form(dict(v, stops=[3700, 5000], rows=v["rows"] + [dict(row, key="z", cf="z", score=5000)]), line)
        self.assertIn("3 more files can be replaced", form)
        # staged: the same number the zones move by
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "3500"})
        v, L = self.page()
        self.assertEqual(self.zones(L)["keep"], 6)
        self.assertIn("After Apply 3 of its 9 files become upgrade targets", L.main.text)

    @staticmethod
    def careful(L):
        return [int(n.get("data-starts")) for n in L.all(data_starts=True) if "ldrop" in (n.get("class") or "")]

    def test_a_staged_group_move_under_the_line_is_said_and_counted(self):
        """1.1.9 (P3-5): no rank's score changes, so no warning said that a moved group's files can be replaced"""
        p, keep = "1080p", "1080p" + T.SEP + "Keep"
        self.files_are([self.film(i, "Ghost", [p, p, keep][i % 3]) for i in range(9)] + [self.film(9, "edge2020", p)])
        self.fleet([{"name": n, "upgrades": n == p, "until_score": 3700} for n in (p, keep)])
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        bare_ = S.ladder_view(self.svc, "radarr")                      # not counted yet: said without a number
        self.assertIn("they can be searched for and downloaded again", S._ladder_careful(dict(bare_, files=None)))
        v, L = self.page()
        self.assertEqual([(x["groups"], x["cf"], x["profiles"]) for x in v["group_drops"]], [(["Ghost"], "x265 QxR", [p])])
        self.assertEqual(self.careful(L), [6])                          # the Keep copies never upgrade
        self.assertEqual(lacks(L.main.text, "Careful: Ghost moves from x265 QxR", "After Apply 6 files", "in radarr"), [])

    def ghosts(self, n=9, *more):
        """n files of Ghost (x265 QxR, 3,700) in one profile that stops at 3,700, with nothing staged yet"""
        self.files_are([self.film(i, "Ghost", "1080p") for i in range(n)] + list(more))
        self.fleet([{"name": "1080p", "upgrades": True, "until_score": 3700}])

    def said(self, L):
        return [n.text for n in L.all(data_starts=True) if "ldrop" in (n.get("class") or "")]

    def test_a_rank_and_a_group_staged_together_count_each_file_once(self):
        """1.1.9 (R3-1, R3-6): the group's line said that no file falls, while the rank's line counted its files"""
        self.ghosts(9, self.film(9, "QxR", "1080p"))
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "3500"})
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        v, L = self.page()
        self.assertEqual(self.careful(L), [10, 0])                     # the rank's own line has them all, once
        self.assertIn("counted in another Careful line here", self.said(L)[1])
        self.assertNotIn("No file on disk falls", L.main.text)
        self.assertNotIn("the staged changes take", L.main.text)

    def test_the_page_says_the_files_that_only_the_rest_line_counts(self):
        """1.1.9 (R3-6): through the page, not the function alone"""
        self.ghosts(4)
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        v, _ = self.page()
        self.assertIn("the staged changes take 4 files in radarr", read(S.render_ladder(dict(v, group_drops=[]))).text)

    def test_a_move_for_every_library_names_each_one_it_takes_under_a_line(self):
        """1.1.9 (R3-2): only the library shown had a warning"""
        self.ghosts()
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact"})
        v, L = self.page()
        libs = [n for n, c in self.svc.load_model().c["instances"].items() if c.get("mode") == "tiered"]
        self.assertGreater(len(libs), 2)
        self.assertEqual(sorted(n for x in v["group_drops"] for n in x["libs"]), sorted(libs))
        self.assertEqual((v["group_drops"][0]["lib"], self.careful(L)), ("radarr", [9]))      # only the one shown is counted
        others = [n for n in L.all() if "ldrop" in (n.get("class") or "")][1:]
        self.assertEqual([n for n in libs if n != "radarr" and not any(n in o.text for o in others)], [])
        self.assertNotIn("No file on disk", " ".join(o.text for o in others))
        with mock.patch.object(S, "_ladder_group_rows", side_effect=AssertionError("worked out with no move staged")):
            self.svc.discard()
            self.page()

    def test_a_move_to_an_x264_rank_names_the_rank_its_x265_files_land_on(self):
        """1.1.9 (R3-3): it said "to no rank (0)" and warned for a line the files stay on"""
        p, eff = "1080p", "1080p" + T.SEP + "Efficient"
        self.files_are([self.film(i, "Ghost", [p, eff][i % 2]) for i in range(8)])
        self.fleet([{"name": n, "upgrades": True, "until_score": u} for n, u in ((p, 3700), (eff, 2200))])
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "t1", "instance": "radarr"})
        v, L = self.page()
        x, = v["group_drops"]
        score = next(r["score"] for r in v["rows"] if r["key"] == "trusted265")
        self.assertEqual((x["to"], x["now"], x["profiles"]), ("x265 Tier 7 (HEVC by trusted WEB/x264 groups)", score, [p]))
        self.assertEqual(self.careful(L), [4])
        self.assertNotIn("no rank (0)", " ".join(self.said(L)))

    def test_a_group_whose_x265_files_leave_the_trusted_rank_is_named(self):
        """1.1.9 (RC3-1): that rank names no group, so a move to LQ had no warning for the files on it"""
        eff = "1080p" + T.SEP + "Efficient"
        self.fleet([{"name": eff, "upgrades": True, "until_score": 2200}])
        self.svc.stage({"kind": "move", "group": "FLUX", "tier": "lq", "instance": "radarr"})
        v, _ = self.page()
        x, = [x for x in v["group_drops"] if "trusted" in x["name"]]
        self.assertEqual((x["was"], x["until"], x["profiles"], x["groups"]), (2200, 2200, [eff], ["FLUX"]))
        self.assertIn("LQ groups (block)", x["to_name"])

    def test_a_row_with_no_file_of_its_own_does_not_point_at_another_line(self):
        """1.1.9 (RC3-2): any falling file made it say that its own are counted elsewhere"""
        self.ghosts()
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        v, _ = self.page()
        x = v["group_drops"][0]
        L = read(S.render_ladder(dict(v, group_drops=[x, dict(x, profiles=["1080p" + T.SEP + "Lossless"])])))
        self.assertEqual(self.careful(L), [9, 0])
        self.assertIn("No file on disk falls under it now", self.said(L)[1])
        self.assertNotIn("another Careful line", " ".join(self.said(L)))

    def test_a_count_that_was_cut_says_at_least(self):
        """1.1.9 (R3-7): the first files of a big library were given as all of them"""
        self.ghosts()
        v, _ = self.page()
        now = dict(v, files=dict(v["files"], of=20))                   # nothing staged: before the press
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        v, _ = self.page()
        cut = dict(v, files=dict(v["files"], of=20))
        self.assertIn("After Apply at least 9 files", S._ladder_careful(cut))
        self.assertIn("the first 9 of 20 files", S._ladder_careful(cut))
        self.assertIn("take at least 9 files", S._ladder_careful(dict(cut, group_drops=[])))
        x = dict(v["group_drops"][0], cf="gone")
        self.assertIn("not every file is counted", S._ladder_group_drop_html(x, cut, {"starts": 0, "moved": 0}))
        d = {"lib": "radarr", "cf": "x265 QxR", "name": "x265 QxR", "was": 3700, "now": 3500, "until": 3700, "raised": None,
             "profiles": ["1080p"], "keeps": False, "tie": None}
        self.assertIn("at least 9 of its files", S._ladder_drop_html(d, cut))
        self.assertIn("at least 9 of its files", S._ladder_drop_html(d, now, move=True))
        row = next(r for r in v["rows"] if r["key"] == "qxr")
        fold = S._ladder_cross_html(dict(row), dict(now, shifts={("qxr", False): {"qxr": (3700, 3500)}}))
        self.assertIn("at least 9 of its files can be replaced", fold)
        pv = {"order": [("qxr", "x265 QxR", 3750, 3500, True)], "drops": []}
        self.assertIn("at least 9 files", S._ladder_preview_rest(pv, now))
        self.assertNotIn("at least", S._ladder_careful(v))

    def test_titles_staged_for_another_copy_are_said_not_counted(self):
        """1.1.9 (R3-8): a file's profile is the audit's on both sides, so a title's new copy isn't in these counts"""
        self.config(score_profiles=["1080p"], features={"variants": ["Efficient"]})
        self.ghosts()
        self.assertNotIn("staged for another copy", self.page()[1].main.text)
        ent = {"title": "Movie 6", "year": 2006, "tmdbId": 6}
        with mock.patch.object(self.svc, "resolve_overlay_title", return_value=ent):
            self.svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Efficient", "item": "6"})
        self.assertIn("Titles staged for another copy are not in these counts", self.page()[1].main.text)

    def test_the_line_says_who_crosses_it_though_as_many_stand_under_it(self):
        """1.1.9: three start and three stop: the number under the line stays, and it said nothing"""
        p = "1080p"
        self.files_are([self.film(i, "Ghost" if i % 2 else "edge2020", p) for i in range(6)])
        self.fleet([{"name": p, "upgrades": True, "until_score": 3700}])
        self.svc.stage({"kind": "move", "group": "Ghost", "tier": "compact", "instance": "radarr"})
        self.svc.stage({"kind": "move", "group": "edge2020", "tier": "qxr", "instance": "radarr"})
        v, L = self.page()
        line = next(n for n in L.all(data_stops=True))
        self.assertEqual([line.get(f"data-{k}") for k in ("below", "starts", "stops")], ["3", "3", "3"])
        self.assertIn("3 more can be replaced and 3 no longer", L.main.text)
        self.assertEqual(self.careful(L), [3])

    def test_a_file_that_falls_by_its_whole_score_is_never_left_unsaid(self):
        """1.1.9: rank and warnings go by the rank's score; a file with points taken off crosses its line alone"""
        p = "1080p"
        self.files_are([self.film(i, "QxR", p) for i in range(4)])
        self.fleet([{"name": p, "upgrades": True, "until_score": 3700}])
        v, _ = self.page()
        ch = {("x265 QxR", 3700, "x265 QxR", 3690, p): 4, ("x265 QxR", 3600, "x265 QxR", 3500, p): 2}
        v = dict(v, files=dict(v["files"], change=ch), drops=[], group_drops=[], ends_was=v["ends"])
        said = read(S._ladder_rest_html(v)).text
        self.assertEqual(lacks(said, "Careful: the staged changes take 4 files in radarr under the line", "4 on x265 QxR"), [])
        x = {"lib": "radarr", "cf": "x265 QxR", "profiles": [p], "until": 3700}
        self.assertEqual(S._ladder_rest_html(dict(v, drops=[x])), "")    # another warning counts them already
        self.assertEqual(S._ladder_rest_html(dict(v, files=dict(v["files"], change=None))), "")
        # and before the press: a rank that stays over the line while some of its files don't
        by = {("x265 QxR", p, 3700): 3, ("x265 QxR", p, 3800): 1}
        row = next(r for r in v["rows"] if r["key"] == "qxr")
        w = dict(v, files=dict(v["files"], by=by, change=None), shifts={("qxr", False): {"qxr": (3750, 3700)}})
        fold = read(S._ladder_cross_html(dict(row), w)).text
        self.assertIn("Down one puts 3 files of this rank under the line", fold)
        # and a previewed move says the same
        pv = {"order": [("qxr", "x265 QxR", 3750, 3700, True)], "drops": []}
        self.assertIn("Careful: 3 files fall under the line", read(S._ladder_preview_rest(pv, w)).text)
        self.assertEqual(S._ladder_preview_rest(dict(pv, drops=[x]), w), "")

    def test_careful_names_and_counts_a_lossless_copy_that_keeps_the_rank_score(self):
        """1.1.8: a copy's own scores hold only what it changes, so a rank it scores as the library does was left out"""
        p, lossless = "1080p", "1080p" + T.SEP + "Lossless"
        self.files_are([self.film(i, "QxR", [p, p, lossless][i % 3]) for i in range(9)])
        self.fleet([{"name": n, "upgrades": True, "until_score": 3700} for n in (p, lossless)])
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "3500"})
        v, L = self.page()
        drop, = v["drops"]
        self.assertEqual(drop["profiles"], [p, lossless])
        self.assertEqual(self.zones(L)["up"], 9)
        self.assertIn("After Apply its 9 files are upgrade targets", L.main.text)

    def test_a_profile_that_only_carries_scores_is_listed_and_counted(self):
        p = "1080p"
        self.files_are([self.film(i, "edge2020", "Second") for i in range(4)] + [self.film(5, "edge2020", p)])
        self.fleet([{"name": p, "upgrades": True, "until_score": 3700, "scored": 40},
                    {"name": "Second", "upgrades": True, "until_score": 3700, "scored": 40},
                    {"name": "Ultra-HD", "upgrades": True, "until_score": 3700, "scored": 40},      # 4K, not named: left out
                    {"name": "Plain", "upgrades": True, "until_score": 0, "scored": 0}])
        v, L = self.page()
        self.assertEqual(sorted(L.profiles), sorted([p, "Second"]))
        main = next(c for c in L.lines if c.at == 3700)
        self.assertEqual(sorted(main.profiles), sorted([p, "Second"]))
        self.assertEqual(self.zones(L)["up"], 5)
        self.assertEqual([x["below"] for x in self.svc.organizer_view("radarr")["cutoffs"]], [5])

    def test_a_lossless_profile_has_its_scores_on_the_rows(self):
        p = "1080p"
        self.config(features=dict(self.live_cfg()["instances"]["radarr"].get("features") or {}, variants=[]))
        self.fleet([{"name": p, "upgrades": True, "until_score": 3700},
                    {"name": p + T.SEP + "Lossless", "upgrades": True, "until_score": 3700}])
        self.assertIn("Lossless", dict(S.ladder_view(self.svc, "radarr")["copies"]))

    def test_a_staged_move_of_an_x264_or_a_lq_group_marks_the_rows_it_leaves(self):
        d = self.svc.load_model().d
        x, lq = d["x264_groups"]["br1"][0], d["lq_groups"][0]
        self.svc.stage({"kind": "move", "group": x, "tier": "t3"})
        self.svc.stage({"kind": "move", "group": lq, "tier": "t2"})
        L = Ladder(S.render_ladder(S.ladder_view(self.svc, "radarr")))
        self.assertEqual(L.staged_keys(), ["LQ groups (block)", "t1", "t2", "t3"])

    def test_a_move_staged_to_go_back_has_no_second_stage_button(self):
        rows = [{"group": "GRP", "to": "qxr", "shipped_now": ["t1"], "shipped_then": ["t1"], "library": None}]
        mv = {"rows": rows, "error": None, "file": True}
        h = read(S.ranks_in_use_html("moves", None, moves=mv, lib="radarr"))
        self.assertEqual(len(h.forms), 1)
        h = read(S.ranks_in_use_html("moves", None, moves=mv, lib="radarr", back={("grp", "")}))
        self.assertEqual((h.forms, lacks(h.text, "going back")), ([], []))

    def test_a_cut_count_says_so(self):
        self.files_are([self.film(i, "edge2020", "1080p") for i in range(7)])
        with mock.patch.object(T, "LADDER_FILES_MAX", 5):
            v, L = self.page()
        self.assertEqual(lacks(next(n for n in L.all(data_ladder="files")).text, "The first 5 of 7 files counted"), [])
        self.assertEqual(T.ladder_counted_words(50000, 103011), "the first 50,000 of 103,011 files")
        self.assertEqual(T.ladder_counted_words(1, 1), "1 file")
        m = T.ladder_file_matches(self.svc.load_model(), "radarr", [self.film(i, "QxR", "x") for i in range(3)])
        back = T.ladder_matches_from_json(json.loads(json.dumps(T.ladder_matches_to_json(dict(m, of=9)))))
        self.assertEqual((back["of"], len(back["files"])), (9, 3))          # it survives the run's own file

    def test_quality_comes_before_score_in_the_words(self):
        v, L = self.page()
        keep = next((n for n in L.all(data_zone="keep")), None)
        self.assertEqual(lacks(keep.text, "quality its profile asks for"), [])
        self.assertIn("quality", S.LADDER_KEPT_THEN)
        self.assertIn("quality", dict(S.GLOSSARY)["Stop line"])
        self.assertIn("best quality on offer, then the highest rank", S._ladder_sentence(v))


class Rows(CH.Base):
    """ranks-2, 7, 8, 10, 11, 14; mobile-18"""

    def test_lq_rows_read_only_at_the_bottom(self):
        R = {"scores": {"LQ groups (block)": -10000, "LQ groups (last resort)": -25, "x265 Prof": 5200}}
        rows = S.ladder_lq_rows(R)
        self.assertEqual({r["cf"]: r["lq"] for r in rows}, {"LQ groups (block)": "block", "LQ groups (last resort)": "soft"})
        v = S.ladder_view(self.svc, "sonarr")
        lq = [r for r in v["rows"] if r["kind"] == "lq"]
        self.assertTrue(lq)
        self.assertEqual(v["rows"][-len(lq):], lq)              # the bottom of the ladder
        L = Ladder(S.render_ladder(v))
        self.assertEqual(L.keys("lq"), [r["cf"] for r in lq])
        self.assertEqual([(r.forms, r.moves(), r.tick) for r in L.rows if r.kind == "lq"], [([], [], None)] * len(lq))
        for r, x in zip([r for r in L.rows if r.kind == "lq"], lq):      # what it does to a file, said
            row = next(n for n in r.node.over() if n.tag == "tr")          # LQ formats that do the same share a row
            self.assertEqual(lacks(row.spoken, S.LADDER_LQ_WORDS[x["lq"]]), [], r.key)

    def test_x264_rows_point_at_this_page(self):
        v = S.ladder_view(self.svc, "sonarr")
        v["move"] = {"groups": [("t1", "x264 Tier 1", ["GRP"])]}
        r = {"kind": "x264", "key": "t1", "cf": "x264 Tier 1", "name": "x264 Tier 1", "score": 1800}
        self.assertEqual([x for x in read(S._ladder_controls(r, v)).hrefs if not x.startswith("/ladder?")], [])
        self.assertTrue("/ladder?lib=sonarr&tab=groups&groups=1#lg-t1" in read(S._ladder_controls(r, v)).hrefs)

    def test_option_words_say_their_relation(self):
        h = S._ladder_place_form("/x", {}, [("above:sev", "just above x265 SEV", 4700),
                                            ("with:sev", "with x265 SEV", 4200)], {"name": "R"}, every=True)
        f, = read(h).forms
        self.assertEqual(f.offers(), ["above:sev", "with:sev"])
        self.assertEqual([lacks(f.choice("above:sev"), "above", "x265 SEV", 4700),
                          lacks(f.choice("with:sev"), "same level", "x265 SEV", 4200)], [[], []])
        self.assertEqual([b.get("value") for b in f.buttons if b.get("name") == "every"], ["1"])
        # a button that shows a short word on a phone hides that word from a screen reader, which has the whole one
        self.assertEqual([n.text for n in f.node.all(aria_hidden="true") if "every" in n.text.lower()], [])

    def test_own_score_words(self):
        v = S.ladder_view(self.svc, "sonarr")
        v = dict(v, own_scores=["megusta"], rank_opts={}, rank_why={"megusta": "x"})
        n = read(S._ladder_controls({"kind": "rank", "key": "megusta", "name": "M", "score": 3400}, v))
        self.assertEqual(lacks(n.spoken, 3400, "Your own score", "Clear the box", "default place"), [])
        self.assertEqual(n.forms, [])                          # no move while its own score holds it

    def test_other_files_row_adds_up(self):
        v = {"rows": [{"cf": "A"}, {"cf": "B"}], "files": {"total": 10, "labels": {"A": 4, "B": 3, "A + LQ": 3}}}
        row, = read("<table>" + S._ladder_other_row(v) + "</table>").all(data_files_other=True)
        self.assertEqual((row.get("data-files-other"), lacks(row.text, 3)), ("3", []))
        v["files"]["total"] = 7
        self.assertEqual(S._ladder_other_row(v), "")

    def test_your_formats_note_and_badge(self):
        own = [{"name": "x265 (MeGusta) - Shelf", "profiles": [["1080p", 2000]]},
               {"name": "Penalty", "profiles": [["1080p", -50]]}]
        note = read(S._ladder_adds_note({"own_add": own}))
        self.assertEqual((lacks(note.text, "1 format", "+2,000"), note.hrefs), ([], ["/ladder?tab=own#ladd"]))
        d = {"x265_tiers": {"megusta": {"names": ["MeGusta"]}, "qxr": {"names": ["QxR"]}}}
        self.assertEqual(S.ladder_add_badges(d, own), {"megusta": [("x265 (MeGusta) - Shelf", 2000)]})
        self.assertEqual(S.ladder_add_short("x265 (MeGusta) - Shelf"), "Shelf")

    def test_groups_open_under_the_name(self):
        v = S.ladder_view(self.svc, "sonarr")
        v["move"] = {"groups": [("megusta", "x265 MeGusta", ["MeGusta"])]}
        L = Ladder(S._ladder_table(v))
        self.assertEqual([h for h in L.row("megusta").hrefs if h.endswith("#lmove")],
                         ["/ladder?lib=sonarr&group=MeGusta#lmove"])
        fold = next(n for a in L.row("megusta").node.links if a.href.endswith("#lmove") for n in a.node.over()
                    if n.tag == "details")
        self.assertFalse("open" in fold)

    def test_same_score_words(self):
        L = Ladder(S.render_ladder(S.ladder_view(self.svc, "sonarr")))
        self.assertEqual([r.key for r in L.rows if "= level" in r.spoken], [])


class Page(CH.Base):
    """ranks-1, 5, 18, 19; mobile-3, 4, 18"""

    def test_staged_at_the_bottom_of_the_page(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        L = Ladder(S.render_ladder(S.ladder_view(self.svc, "sonarr")))
        order = [n for n in L.walk() if n is L.section("staged") or n is L.tables[0]]
        self.assertIs(order[-1], L.section("staged"))
        self.assertEqual(len(L.staged_list), 1)
        empty = Ladder(S._ladder_staged({"edits": []}))
        self.assertEqual((empty.staged_list, empty.section("staged").forms), ([], []))

    def test_audit_time_as_other_pages_say_it(self):
        v = S.ladder_view(self.svc, "sonarr", count=True)
        v["files"] = dict(v["files"], at="2026-12-21T04:05:28", total=2)
        at = Ladder(S.render_ladder(v)).section("files")
        self.assertEqual([t.get("title") for t in at.all("time")], ["2026-12-21 04:05"])     # the exact time, on hover
        self.assertEqual(lacks(at.text, "2026-12-21T04:05:28"), ["2026-12-21T04:05:28"])

    def test_suggested_ranks_folded(self):
        v = S.ladder_view(self.svc, "sonarr")
        v["move"] = {"suggest": [{"group": "Lumenfall", "tier": "t2", "source": "Dictionarry", "grabs": 9}],
                     "sug_all": False, "source": None, "moves": None}
        n = read(S._ladder_suggest_and_moves(v))
        sec, = n.all(id="suggested-ranks")
        self.assertEqual(["open" in x for x in sec.over() if x.tag == "details"], [False])
        self.assertEqual(lacks(sec.text, "Lumenfall", "Dictionarry"), [])

    def test_css(self):
        c = css("95-ladder.css")
        self.assertIn("@container lmain (max-width:45rem)", c)       # mobile-3: a phone's rows
        self.assertIn(".lchips{flex-wrap:nowrap;overflow-x:auto", c)
        self.assertIn("scroll-padding-bottom", c)                     # the bar never covers what has the focus
        # 1.1.8 (C11-2, X2-4, S1-8): room for the bar as tall as it is on a phone, and with its list open; the open list as
        # wide as the bar; on a very short window the bar doesn't stick; the profiles' numbers stack
        self.assertIn("html:has(.lstagedp:not(.lsempty)){scroll-padding-bottom:calc(4rem + 8rem)}", c)
        self.assertIn("html:has(.lstagedp details.lsd[open]){scroll-padding-bottom:calc(min(45vh,24rem) + 4rem + 8rem)}", c)
        self.assertRegex(c, r"@media \(max-height:31.25em\)\{\s*\.lstagedp:not\(\.lsempty\)\{position:static\}")
        self.assertIn("details.lsd[open]{flex-basis:100%}", c)
        self.assertIn("table.lprof thead{display:none}", c)


if __name__ == "__main__":
    unittest.main()
