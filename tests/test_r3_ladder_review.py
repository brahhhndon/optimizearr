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
        self.assertIn("@container lmain (max-width:720px)", c)       # mobile-3: a phone's rows
        self.assertIn(".lchips{flex-wrap:nowrap;overflow-x:auto", c)
        self.assertIn("scroll-padding-bottom", c)                     # the bar never covers what has the focus
        # 1.1.8 (C11-2, X2-4, S1-8): room for the bar as tall as it is on a phone, and with its list open; the open list as
        # wide as the bar; on a very short window the bar doesn't stick; the profiles' numbers stack
        self.assertIn("html:has(.lstagedp:not(.lsempty)){scroll-padding-bottom:calc(64px + 8rem)}", c)
        self.assertIn("html:has(.lstagedp details.lsd[open]){scroll-padding-bottom:calc(min(45vh,24rem) + 64px + 8rem)}", c)
        self.assertRegex(c, r"@media \(max-height:500px\)\{\s*\.lstagedp:not\(\.lsempty\)\{position:static\}")
        self.assertIn("details.lsd[open]{flex-basis:100%}", c)
        self.assertIn("table.lprof thead{display:none}", c)


if __name__ == "__main__":
    unittest.main()
