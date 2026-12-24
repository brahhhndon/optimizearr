"""1.1.2 live re-check of the ranks pages (ranks-3, 7, 9, 13, 18, 19): what the second look at the owner's page still
found. Offline. Run: python3 -m unittest tests.test_live_review_ranks2 -v"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402
import test_container as C  # noqa: E402


class RanksCopiesAgreeWithTheLadder(C.ServiceBase):
    """ranks-3: /tiers said "Per-title copies off: … Lossless" while the Ladder listed "1080p · Lossless" as a Lossless
    copy (Apply scores a profile by its name)"""

    def test_scored_copies_by_name(self):
        allv = ["Efficient", "Lossless", "Keep"]
        ic = {"score_profiles": ["1080p"]}
        self.assertEqual(S.ladder_scored_copies(ic, allv, ["1080p · Lossless", "Other · Keep", "1080p"]),
                         ["Lossless"])                                     # "Other" isn't scored: no Keep
        self.assertEqual(S.ladder_scored_copies({"score_profiles": ["1080p", "1080p · Keep"]}, allv), ["Keep"])
        self.assertEqual(S.ladder_scored_copies({}, allv, ["1080p · Lossless"]), [])
        self.assertEqual(S.ladder_scored_copies(None, allv, None), [])

    def test_a_scored_copy_profile_gets_its_column(self):
        self.cfg["instances"]["radarr"]["score_profiles"] = ["HD-1080p"]
        svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                            "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        d = svc.tier_ladder("radarr")
        self.assertNotIn("Efficient", d["own"])
        base = d["profiles"][0]
        real = svc.report
        svc.report = lambda k, *a, **kw: ({"instances": {"radarr": {"profiles": {"quality": [
            {"name": base}, {"name": f"{base} · Efficient"}]}}}} if k == "fleet" else real(k, *a, **kw))
        d = svc.tier_ladder("radarr")
        self.assertIn("Efficient", d["own"])
        h = S.render_tiers(d, "", "", "radarr")
        self.assertIn(">Efficient <br>", h)                               # its own column
        self.assertNotRegex(h, r"Per-title copies off in [^:<]+: [^<]*Efficient")
        self.assertIn("no profile it scores is one of them", h)


class CutLineSaysTheFilesUnderIt(unittest.TestCase):
    """ranks-7: the line said 3,276 below 3,700 while the Files cells under it added up to 3,273"""

    def test_the_rows_under_a_line_and_the_difference_said(self):
        rows = [{"cf": "A"}, {"cf": "B"}, {"cf": "C", "new": True}, {"cf": "D"}]
        fl = {"labels": {"A": 10, "B": 5, "C": 7, "D": 2}, "cuts": {(3700, ("HD",)): (9, None)}}
        self.assertEqual(S._ladder_rows_under(rows, 1, fl), 7)              # B and D; a new row has no files
        v = {"library": "radarr", "files": fl}
        c = {"at": 3700, "arr": 3700, "profiles": ["HD"]}
        def line(*under):
            return Ladder("<table data-oa=ladder>" + S._ladder_cut_row(c, v, 5, *under) + "</table>").lines[0]
        why = "in every profile"
        self.assertEqual((line(7).below, line(7).under), (9, 7))
        self.assertEqual(lacks(line(7).text, "9 files in this profile", 7, why), [])
        for same in (line(9), line()):                                     # the same: nothing to explain
            self.assertEqual((same.below, lacks(same.text, "9 files in this profile", why)), (9, [why]))

    def test_the_table_passes_the_rows_under_each_line(self):
        v = {"library": "radarr", "rows": [
            {"kind": "rank", "cf": "A", "name": "A", "score": 5000, "key": "a"},
            {"kind": "rank", "cf": "B", "name": "B", "score": 3000, "key": "b"}],
            "cutoffs": [{"at": 3700, "arr": 3700, "profiles": ["HD"], "read": True}],
            "files": {"labels": {"A": 10, "B": 4}, "cuts": {(3700, ("HD",)): (6, None)}, "total": 14}}
        L = Ladder(S._ladder_table(v))
        self.assertEqual([(x.at, x.profiles, x.above, x.below, x.under) for x in L.lines], [(3700, ["HD"], ["a"], 6, 4)])
        self.assertEqual([(r.key, r.files) for r in L.rows], [("a", 10), ("b", 4)])
        self.assertEqual(lacks(L.lines[0].text, 6, 4), [])


class PreferencesSummarizesTheLadder(unittest.TestCase):
    """ranks-9: Preferences showed the whole rank table with Edit on Ladder on all 23 rows"""

    def view(self, **kw):
        rows = [{"name": f"R{i}", "kind": "rank", "key": f"r{i}", "cf": f"R{i}", "score": 5000 - i * 100}
                for i in range(1, 6)]
        rows[1]["place"] = "at the top"
        return dict({"library": "radarr", "until": 4700, "rows": rows, "gap": 300}, **kw)

    def test_a_summary_and_the_table_folded(self):
        h = S.prefs_ladder_summary(self.view())
        self.assertIn("<p class=prefsum><span class=ln>5 ranks, best first: R1, R2, R3 …</span> <span class=ln>1 "
                      "rank has a place, a score or a rank of yours.</span></p>", h)
        self.assertIn("<details class='hfold prefall'><summary>Every rank, best first <span class=mut>(5)</span>"
                      "</summary><table class=prefl>", h)
        self.assertIn("Edit on Ladder →", h)                                # still the way to each row
        self.assertIn("<details class='hfold prefall' open>", S.prefs_ladder_summary(self.view(), True))
        v = self.view()
        v["rows"][0]["staged"] = "score 5,200"
        self.assertIn("<details class='hfold prefall' open>", S.prefs_ladder_summary(v))
        v = self.view()
        v["rows"][1].pop("place")
        self.assertIn("Every rank has its default place and score.", S.prefs_ladder_summary(v))

    def test_the_page_uses_it(self):
        h = S.render_preferences(dict(self.view(), libraries=["radarr"], copies=[]))
        self.assertIn("<p class=prefsum>", h)
        self.assertLess(h.index("<p class=prefsum>"), h.index("<table class='cards prefl'>"))


class StagedPanelNamesTheStepLeft(unittest.TestCase):
    """ranks-13: the sidebar said Changes to apply ! (the plan out of date) while the Ladder's panel said only
    Nothing staged yet"""

    def test_the_badge_words_under_nothing_staged(self):
        h = S._ladder_staged({"library": "radarr", "edits": [],
                              "pending_step": "1 step to do: the plan is out of date, so run plan and Apply"})
        box = Ladder(h).section("staged")
        self.assertEqual((lacks(box.text, "Nothing staged", "1 step to do: the plan is out of date, so run plan and Apply"),
                          box.hrefs), ([], ["/changes"]))
        self.assertEqual(Ladder(S._ladder_staged({"library": "radarr", "edits": []})).section("staged").hrefs, [])


class StagedPanelFromTheService(C.ServiceBase):
    def test_ladder_view_reads_the_badge_only_when_nothing_is_staged(self):
        svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                            "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        svc.changes_badge = lambda: (1, "warn", "1 step to do: the plan is out of date, so run plan and Apply",
                                     "/changes")
        v = S.ladder_view(svc, "radarr")
        self.assertEqual(v["pending_step"], "1 step to do: the plan is out of date, so run plan and Apply")
        svc.changes_badge = lambda: None
        self.assertIsNone(S.ladder_view(svc, "radarr")["pending_step"])


class OneTimeFormat(unittest.TestCase):
    """ranks-18: Preferences' More about this showed a raw 2026-12-21T04:05:28"""

    def test_preferences_and_styles_say_the_audit_time_relative(self):
        v = dict(PreferencesSummarizesTheLadder.view(None), libraries=["radarr"], copies=[],
                 files_at="2026-12-21T04:05:28")
        h = S.render_preferences(v)
        self.assertNotIn("(2026-12-21T04:05:28)", h)
        self.assertRegex(h, r"last library audit \(<time title='\d{4}-\d\d-\d\d \d\d:\d\d")


class RankSelectIsWideEnough(unittest.TestCase):
    """ranks-19: the picked rank was cut at 200 px: the forms' field width rule outranked the Ladder's"""

    def test_the_rule_outranks_the_field_width(self):
        css = S.load_css()
        rule = ".lmove form.frow .ctl label.lmto>select[name=tier]{width:auto;min-width:200px;max-width:min(30em,100%)}"
        self.assertIn(rule, css)
        self.assertIn("<label class=lmto><span class=mut>to</span><select name=tier", S._ladder_move({
            "library": "radarr", "move": {"tier": "", "tiers": [], "now": None, "group": "NAN0", "libs": ["radarr"],
                                          "one": None, "groups": []}}))


if __name__ == "__main__":
    unittest.main()
