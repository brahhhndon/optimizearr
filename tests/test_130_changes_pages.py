"""1.3.0, lane changes, part 2: the pages about a change (Ladder, Changes, Undo, Queue). Offline; made-up titles only"""
import json
import os
import sys
import unittest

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


if __name__ == "__main__":
    unittest.main()
