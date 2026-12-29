"""1.3.0, lane changes, part 2: the pages about a change (Ladder, Changes, Undo, Queue). Offline; made-up titles only"""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_ladder_tabs as LT  # noqa: E402


class OrderNotes(LT.Pages):
    """S14-7"""
    PATH = "/ladder?lib=radarr"

    def odd(self, **scores):
        with open(self.cpath) as fh:
            c = json.load(fh)
        c["instances"]["radarr"]["score_overrides"] = scores
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.svc.load_model()

    def test_a_sensible_order_shows_nothing(self):
        self.assertEqual(self.get(self.PATH).all(id="lorder"), [])

    def test_a_note_is_folded_and_can_be_on_purpose(self):
        self.odd(lq_soft=4500)
        box = self.get(self.PATH).all("details", id="lorder")[0]
        self.assertNotIn("open", box)
        self.assertEqual(box.all("summary")[0].text, "1 note about the order of these ranks")
        self.assertIn("(a last-resort group, 4,575 points) ranks above", box.text)
        form = box.all("form")[0]
        fields = {i.get("name"): i.get("value") for i in form.all("input")}
        self.assertEqual((form.get("action"), fields["days"]), ("/fix/ignore", "forever"))
        self.assertTrue(S.script_form_refusal("/fix/ignore", fields), "the page around it changes: never in place")
        fields.pop("csrf", None)
        self.assertEqual(self.press("/fix/ignore", fields), self.PATH + "&at=order#lorder")
        box = self.get(self.PATH).all("details", id="lorder")[0]
        self.assertEqual(box.all("summary")[0].text, "The order of these ranks: 1 note, all on purpose")
        self.assertIn("ranks above", box.text)
        # other points: another note, not covered by that answer
        self.odd(lq_soft=5000)
        self.assertEqual(self.get(self.PATH).all("details", id="lorder")[0].all("summary")[0].text,
                         "1 note about the order of these ranks")

    def test_only_the_ladders_own_way_back(self):
        ok = "/ladder?lib=radarr-4k&at=order#lorder"
        self.assertEqual(S.hide_back(ok), ok)
        for bad in (ok + "\n", "/ladder?lib=a/b&at=order#lorder", "//x" + ok, "/ladder?lib=<b>&at=order#lorder"):
            self.assertEqual(S.hide_back(bad), "/fix")


class PlanWords(unittest.TestCase):
    """F4-5, F4-6, F4-8, U1-6: a plan's values, and the confirm that names instead of counting"""
    OPS = {"qsize_update": [{"id": 1, "quality": "Bluray-1080p", "changes": {"min": [2, 5], "max": [None, 90.5]}}],
           "qsize_profile_update": [{"name": "HD", "sizes": [{"quality": "SDTV", "changes": {"preferred": [None, 60]}}]}],
           "qdef_update": [{"quality": "WEBDL-1080p", "old": 1, "new": 4, "preferred": [3, 4]}],
           "mm_update": {"downloadPropersAndRepacks": "doNotPrefer"}, "mm_was": {"downloadPropersAndRepacks": "preferAndUpgrade"},
           "unmonitor": [{"title": f"Film {i:02}", "year": 2001} for i in range(12)]}

    def test_the_rows_hold_both_values(self):
        rows = dict(S.plan_rows(self.OPS))
        self.assertEqual(rows["Size limit Bluray-1080p"], "minimum 2 → 5, maximum no limit → 90.5 MB a minute")
        self.assertEqual(rows["Size limits in HD"], "SDTV: preferred no limit → 60 MB a minute")
        self.assertIn("and the preferred size from 3 to 4", rows["Size limit WEBDL-1080p"])
        self.assertEqual(rows["Media management"], "Propers and Repacks: Prefer and Upgrade → Do not Prefer. A repack or proper then "
                         "counts by its format's score only")
        self.assertNotIn("downloadPropers", str(rows))
        old = dict(S.plan_rows({"mm_update": self.OPS["mm_update"], "qsize_update": [{"quality": "SDTV"}]}))      # an older plan's file
        self.assertTrue(old["Media management"].startswith("Propers and Repacks: → Do not Prefer"))
        self.assertEqual(old["Size limit SDTV"], "change the limits")

    def test_settings_are_in_words_on_a_library_already_set_up(self):
        ch = ["minFormatScore: 0 -> 500", "upgradeAllowed: False -> True", "language: English -> Any"] + [f"F{i}: 0 -> 5" for i in range(9)]
        rows = S.plan_rows({"profile_update": [{"name": "HD", "changes": ch}]})
        confirm = S.apply_confirm_profile_lines([{"instance": "a", "profile_lines": [["HD", c] for c in ch]}])
        for h in (S.render_plan_rows({"rows": rows, "text": ""}), confirm, S.render_plan_rows({"rows": rows, "text": "", "setup": "part2"})):
            top = h.split("<details")[0]
            for w in ("Min score (Minimum Custom Format Score): 0", "Upgrades Allowed: off", "Language: English"):
                self.assertIn(w, top)
            self.assertNotIn("FormatScore:", h)
            self.assertNotIn("upgradeAllowed", h)

    def test_the_confirm_says_what_it_counted(self):
        dels = [{"instance": "a", "name": f"Old {i:02}"} for i in range(12)]
        held = ["!! 2 titles not moved into '1080p · Keep' (A, B): Upgrades Allowed is on in it"]
        libs = [{"instance": n, "changes": 5, "summary": {"other": 3}, "rows": S.plan_rows(self.OPS), "notes": held} for n in ("a", "b")]
        h = S.apply_confirm_text({"plan": ""}, {"libraries": libs, "deletes": dels}, {})
        self.assertIn("<li><b>a, b</b>: Size limit Bluray-1080p: minimum 2 → 5", h)
        self.assertIn("Propers and Repacks: Prefer and Upgrade → Do not Prefer", h)
        self.assertIn("<b>a</b>: 12 titles no longer monitored (the files stay): Film 00 (2001), ", h)
        self.assertIn("Film 09 (2001) and 2 more", h)
        self.assertIn("Old 00, Old 01", h)
        self.assertIn("Old 09 and 2 more", h)
        self.assertEqual(h.count("Held back, not in this Apply:"), 1)
        self.assertIn("(a, b). The plan on Changes says why.", h)
        self.assertNotIn("Held back", S.apply_confirm_text({"plan": ""}, {"libraries": [dict(libs[0], notes=[])]}, {}))

    def test_the_same_change_is_one_line_and_yours_come_first(self):
        cut, av1 = "cutoffFormatScore: 5600 -> 3700", f"{S.tier_word('av1')}: 0 -> -750"
        libs = [{"instance": f"lib{i}", "changes": 2, "summary": {"profiles": 1}, "profile_lines": [["HD", cut]] + (
            [["Any", cut]] if i == 0 else []) + ([["HD", av1]] if i == 1 else [])} for i in range(7)]
        h = S.apply_confirm_text({"plan": ""}, {"libraries": libs}, {}, staged=[
            {"kind": "score", "instance": "lib1", "key": "av1", "value": "-750"}])
        self.assertIn("Upgrade until score (Upgrade Until Custom Format Score): 5600 → 3700: 8 profiles in 7 libraries", h)
        self.assertEqual(h.count("5600 → 3700"), 1)
        first, rest = h.split("<b>From what you staged:</b>")[1].split("<b>Also changes:</b>")
        self.assertIn("-750", first)
        self.assertIn("5600", rest)
        self.assertIn("<b>lib0, lib1, lib2, lib3, lib4, lib5, lib6</b>" if "In each of" not in h else "In each of the 7 libraries", h)
        none = S.apply_confirm_profile_lines(libs)
        self.assertNotIn("Also changes", none)                       # nothing staged: nothing to tell apart
        self.assertFalse(S.staged_change_line([{"kind": "decision", "key": "x"}], "lib1", "HD", av1))


class FailedAndUndo(unittest.TestCase):
    AP = {"at": "2026-12-08T03:00:00", "rc": 1, "summary": "APPLY FAILED: radarr: PUT /customformat/3 HTTP 500 boom"}
    PL = {"at": "2026-12-08T04:00:00", "rc": 0}

    def cs(self, changes=2, **more):
        return dict({"apply": self.AP, "plan": self.PL, "edits": [], "plan_details": {"libraries": [
            {"instance": "radarr", "changes": changes}]}}, **more)

    def test_the_failed_line_and_the_plan_agree(self):
        """U8-5: "run plan again" and "the plan is already current" stood in one box"""
        said = lambda cs: S.apply_failed_words(self.AP, "x", cs["plan"], cs)[0]                          # noqa: E731
        self.assertIn("the plan is already current", said(self.cs()))
        failed = {"last": "2026-12-08T05:00:00", "rc": 1, "passed": "2026-12-01T05:00:00", "diffs": 3}
        cs = self.cs(changes=0, verify_job=failed)
        self.assertIsNotNone(S.check_state(cs))
        self.assertIn("run plan again", said(cs))
        self.assertNotIn("already current", said(cs) + S.apply_failed_html(self.AP, self.PL, cs))
        self.assertNotIn("already current", said(self.cs(edits=[{"kind": "score"}])))                    # staged since
        nothing = said(self.cs(changes=0))
        self.assertIn("finds nothing left to change, so there is nothing to press", nothing)
        self.assertNotIn("press Apply", nothing)

    def test_every_library_of_an_apply_can_be_picked(self):
        """F4-7"""
        libs, name = [f"lib{i}" for i in range(14)], "pre-apply-20261208-030000"
        with mock.patch.object(S, "undo_backup_libs", return_value=(libs, True)):
            code, h = S.render_undo_apply_pick([{"name": name}], name)
        self.assertEqual((code, h.count("<label class=upick>")), (200, 14))
        self.assertIn("This Apply changed 14 libraries", h)


if __name__ == "__main__":
    unittest.main()
