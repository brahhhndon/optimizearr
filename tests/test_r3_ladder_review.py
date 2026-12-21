"""1.1.2, the live review of 2026-12-21 (findings-ranks.json, the Ladder's part of findings-mobile.json): the Ladder as
the owner's one pane for ranks. Every rank down to the LQ ones, one line a score where upgrades stop naming every
profile that stops there, profile names that can't clash, the staged list over the table, file counts that add up,
and a phone row that is a card. Staging stays the existing routes. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_r3_ladder_review -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402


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
        h = S._ladder_band(v)
        self.assertTrue(h.startswith("<details id=lband class=lband><summary><b>Profiles</b>"))
        self.assertIn("<td>“1080p · Efficient”</td><td><span class=mut>its own</span></td>", h)
        self.assertIn("<span class='pill p-mut'>Keep copy</span>", h)
        self.assertIn("never upgrades: keeps the file", h)
        self.assertIn("action='/changes/profile'", h)          # the same staging form, in the fold


class Rows(CH.Base):
    """ranks-2, 7, 8, 10, 11, 14; mobile-18"""

    def test_lq_rows_read_only_at_the_bottom(self):
        R = {"scores": {"LQ": -10000, "LQ groups (last resort)": -25, "x265 Prof": 5200}}
        rows = S.ladder_lq_rows(R)
        self.assertEqual({r["cf"]: r["lq"] for r in rows}, {"LQ": "block", "LQ groups (last resort)": "soft"})
        v = S.ladder_view(self.svc, "sonarr")
        lq = [r for r in v["rows"] if r["kind"] == "lq"]
        self.assertTrue(lq)
        self.assertEqual(v["rows"][-len(lq):], lq)              # the bottom of the ladder
        h = S.render_ladder(v)
        self.assertIn(S.LADDER_LQ_WORDS["block"], h)

    def test_x264_rows_point_at_this_page(self):
        v = S.ladder_view(self.svc, "sonarr")
        v["move"] = {"groups": [("t1", "x264 Tier 1", ["GRP"])]}
        r = {"kind": "x264", "key": "t1", "cf": "x264 Tier 1", "name": "x264 Tier 1", "score": 1800}
        h = S._ladder_controls(r, v)
        self.assertIn("href='/ladder?lib=sonarr&amp;groups=1#lg-t1'>Move one of its groups ↓</a>", h)
        self.assertNotIn("/what-if", h)

    def test_option_words_say_their_relation(self):
        h = S._ladder_place_form("/x", {}, [("above:sev", "just above x265 SEV", 4700),
                                            ("with:sev", "with x265 SEV", 4200)], {"name": "R"}, every=True)
        self.assertIn(">just above x265 SEV · 4,700</option>", h)
        self.assertIn(">same level as x265 SEV · 4,200</option>", h)
        self.assertIn("<span class=lshort aria-hidden=true>All…</span>", h)

    def test_own_score_words(self):
        v = S.ladder_view(self.svc, "sonarr")
        v = dict(v, own_scores=["megusta"], rank_opts={}, rank_why={"megusta": "x"})
        h = S._ladder_controls({"kind": "rank", "key": "megusta", "name": "M", "score": 3400}, v)
        self.assertIn("Your own score (3,400). Clear the box and press Set to use its default place and moves again.", h)
        self.assertNotIn("blank it", h)

    def test_other_files_row_adds_up(self):
        v = {"rows": [{"cf": "A"}, {"cf": "B"}], "files": {"total": 10, "labels": {"A": 4, "B": 3, "A + LQ": 3}}}
        h = S._ladder_other_row(v, 5, [])
        self.assertIn("<td class='num lfl' data-label=files>3</td>", h)
        v["files"]["total"] = 7
        self.assertEqual(S._ladder_other_row(v, 5, []), "")

    def test_your_formats_note_and_badge(self):
        own = [{"name": "x265 (MeGusta) - Survivor", "profiles": [["1080p", 2000]]},
               {"name": "Penalty", "profiles": [["1080p", -50]]}]
        self.assertIn("1 format of yours adds points", S._ladder_adds_note({"own_add": own}))
        self.assertIn("up to +2,000", S._ladder_adds_note({"own_add": own}))
        d = {"x265_tiers": {"megusta": {"names": ["MeGusta"]}, "qxr": {"names": ["QxR"]}}}
        self.assertEqual(S.ladder_add_badges(d, own), {"megusta": [("x265 (MeGusta) - Survivor", 2000)]})
        self.assertEqual(S.ladder_add_short("x265 (MeGusta) - Survivor"), "Survivor")

    def test_groups_open_under_the_name(self):
        v = S.ladder_view(self.svc, "sonarr")
        v["move"] = {"groups": [("megusta", "x265 MeGusta", ["MeGusta"])]}
        h = S._ladder_table(v)
        self.assertIn("<details class=lgd><summary class='gchip mut'", h)
        self.assertIn("href='/ladder?lib=sonarr&amp;group=MeGusta#lmove'", h)

    def test_same_score_words(self):
        self.assertNotIn(">= level<", S.render_ladder(S.ladder_view(self.svc, "sonarr")))


class Page(CH.Base):
    """ranks-1, 5, 18, 19; mobile-3, 4, 18"""

    def test_staged_over_the_table(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        h = S.render_ladder(S.ladder_view(self.svc, "sonarr"))
        self.assertLess(h.index("<aside class=lstagedp"), h.index("<table class=lgrid"))
        self.assertIn("<div class=ledit><div class=lmain>", h)
        empty = S._ladder_staged({"edits": []})
        self.assertIn("<aside class='lstagedp lsempty'", empty)

    def test_audit_time_as_other_pages_say_it(self):
        v = S.ladder_view(self.svc, "sonarr", count=True)
        v["files"] = dict(v["files"], at="2026-12-21T04:05:28", total=2)
        h = S.render_ladder(v)
        self.assertNotIn("(2026-12-21T04:05:28)", h)
        self.assertIn("<time title='2026-12-21 04:05'>", h)

    def test_suggested_ranks_folded(self):
        v = S.ladder_view(self.svc, "sonarr")
        v["move"] = {"suggest": [{"group": "Lumenfall", "tier": "t2", "source": "Dictionarry", "grabs": 9}],
                     "sug_all": False, "source": None, "moves": None}
        h = S._ladder_suggest_and_moves(v)
        self.assertTrue(h.startswith("<details class='hfold lsug'><summary>Suggested ranks"))
        self.assertIn("id=suggested-ranks", h)

    def test_css(self):
        c = css("72-ladder-review.css")
        self.assertIn(".ledit{grid-template-columns:minmax(0,1fr)}", c)
        self.assertIn("@container lmain (max-width:720px)", c)       # mobile-3: the card row
        self.assertIn("table.lgrid tr[data-score]>td.lfl{grid-column:2;grid-row:2", c)
        self.assertIn(".lchips{flex-wrap:nowrap;overflow-x:auto", c)
        self.assertIn("@container lmain (min-width:721px){\n  table.lgrid td.lact{white-space:nowrap}", c)


if __name__ == "__main__":
    unittest.main()
