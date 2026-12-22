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
        h = S._ladder_cut_row(c, v, 5, 7)
        self.assertIn("9 files in this profile score below it today</span> <span class='mut lcutu'>(the Files "
                      "under it: 7, by rank in every profile)</span>", h)
        self.assertNotIn("lcutu", S._ladder_cut_row(c, v, 5, 9))           # the same: nothing to explain
        self.assertNotIn("lcutu", S._ladder_cut_row(c, v, 5))

    def test_the_table_passes_the_rows_under_each_line(self):
        v = {"library": "radarr", "rows": [
            {"kind": "rank", "cf": "A", "name": "A", "score": 5000, "key": "a"},
            {"kind": "rank", "cf": "B", "name": "B", "score": 3000, "key": "b"}],
            "cutoffs": [{"at": 3700, "arr": 3700, "profiles": ["HD"], "read": True}],
            "files": {"labels": {"A": 10, "B": 4}, "cuts": {(3700, ("HD",)): (6, None)}, "total": 14}}
        h = S._ladder_table(v)
        self.assertIn("(the Files under it: 4, by rank in every profile)", h)


if __name__ == "__main__":
    unittest.main()
