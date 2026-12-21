"""1.1.1 (backlog 45): titles by style. The title page and To fix's bulk bars stage a title into any style its library
defines (beside Keep and Efficient), and a title page offers Standard (back to the library's own ladder) to a title
held in one; a held row the upgrade search's guards read as the owner's own choice (hand-picked, a compact
collection) offers one Stage. Every one of them only writes the pending overlay.json (Changes → plan → Apply).
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_overlay_stage as OS_  # noqa: E402

CARTOONS = {"from": "Efficient", "places": {"megusta": "top"}}
BEST = {"from": "Standard", "until": 5600}
BACK = "/title?lib=sonarr&id=42"


class Base(OS_.Base):
    def setUp(self):
        super().setUp()
        self.cfg["instances"]["sonarr"]["styles"] = {"Cartoons": CARTOONS, "Best Only": BEST}
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        self.svc.svc["exec_prefix"] = ""


class Choices(Base):
    def test_a_librarys_styles_are_choices_after_keep_and_efficient(self):
        self.assertEqual(self.svc.overlay_choices(), {"sonarr": ["Keep", "Efficient", "Cartoons", "Best Only"]})

    def test_stage_a_style_and_standard(self):
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Cartoons", "item": "42"})
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertEqual([x["tvdbId"] for x in v["Cartoons"]], [353546])
        # Standard replaces the staged style: one list per title
        self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Standard", "item": "42"})
        v = self.pending_overlay()["instances"]["sonarr"]["variants"]
        self.assertEqual(v.get("Cartoons") or [], [])
        self.assertEqual([x["tvdbId"] for x in v["Standard"]], [353546])

    def test_a_style_another_library_has_is_refused(self):
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "overlay", "instance": "sonarr", "variant": "Kids", "item": "42"})
        self.assertEqual(self.svc.pending_files(), {})

    def test_bulk_takes_a_style_by_name_only(self):
        n, skipped = self.svc.stage_bulk("Best Only", ["sonarr|42"])
        self.assertEqual((n, skipped), (1, []))
        self.assertIn("Best Only", self.pending_overlay()["instances"]["sonarr"]["variants"])
        for bad in ("Kids", "keep it", "<b>X</b>", None):
            with self.assertRaises(ValueError):
                self.svc.stage_bulk(bad, ["sonarr|42"])

    def test_script_may_send_a_style_name_never_markup(self):
        self.assertEqual(S.script_form_refusal(S.BULK_POST, {"variant": "Cartoons"}), "")
        self.assertEqual(S.script_form_refusal(S.BULK_POST, {"variant": "Best Only"}), "")
        # 1.1.2: Standard too (Titles by style's way out of Keep); stage_bulk checks each title
        self.assertEqual(S.script_form_refusal(S.BULK_POST, {"variant": "Standard"}), "")
        for bad in ("cartoons", "<b>X</b>", "A b c d"):
            self.assertNotEqual(S.script_form_refusal(S.BULK_POST, {"variant": bad}), "", bad)


class Buttons(Base):
    def test_title_page_offers_the_styles_and_standard_only_when_held(self):
        ov = self.svc.overlay_choices()
        h = S.overlay_buttons(ov, "sonarr", 42, "Bluey", 2018, back=BACK, current={"Standard"})
        for w in ("Stage: Keep this copy", "Stage: Efficient (prefer smaller)", "Stage: style Cartoons",
                  "Stage: style Best Only"):
            self.assertIn(w, h)
        self.assertNotIn("Stage: Standard", h)                 # on its library's own ladder already
        h = S.overlay_buttons(ov, "sonarr", 42, "Bluey", 2018, back=BACK, current={"Cartoons"})
        self.assertIn("Stage: Standard (the library&#x27;s own ladder)", h.replace("&#39;", "&#x27;"))
        self.assertNotIn("Stage: style Cartoons", h)
        self.assertIn("Standard: back to the library", h)

    def test_list_rows_keep_keep_and_efficient_only(self):
        ov = self.svc.overlay_choices()
        h = S.overlay_buttons(ov, "sonarr", 42, "Bluey", 2018)
        self.assertIn("Stage: Keep this copy", h)
        self.assertNotIn("Cartoons", h)
        self.assertEqual(S.overlay_buttons({"sonarr": ["Cartoons"]}, "sonarr", 42, "Bluey", 2018), "")
        self.assertIn("style Cartoons", S.overlay_buttons(ov, "sonarr", 42, "Bluey", 2018, only="Cartoons"))

    def test_bulk_bars_offer_each_style(self):
        ov = self.svc.overlay_choices()
        h = S.hide_form("/fix", "/fix", False, ov, {"sonarr"})
        for w in ("Stage selected: Keep this copy", "Stage selected: Efficient", "Stage selected: style Cartoons",
                  "Stage selected: style Best Only"):
            self.assertIn(w, h)
        self.assertLess(h.index("Efficient"), h.index("style Cartoons"))
        self.assertIn("value='Best Only'", h)
        self.assertIn("style Cartoons", S.bulk_form("b1", ov, ["sonarr"], "/upgrades", section=True))
        # a bar whose rows take only Keep stays Keep only
        self.assertNotIn("Cartoons", S.hide_form("/fix", "/fix", False, ov, {"sonarr"}, only=("Keep",)))


class HeldRows(unittest.TestCase):
    LIBS = {"sonarr": {"app": "sonarr"}}
    ROW = {"instance": "sonarr", "id": 42, "title": "Bluey", "year": 2018, "season": 1, "guard": "compact",
           "why": "one compact group", "holds": [["compact", "one compact group"]],
           "files_fp": "0123456789abcdef", "files_n": 2, "files_names": ["a.mkv"]}

    def test_suggestion(self):
        ch = ["Keep", "Efficient", "Cartoons", "Best Only"]
        sf = {"Cartoons": "Efficient", "Best Only": "Standard"}
        self.assertEqual(S.held_suggest(["compact"], ch, sf), "Cartoons")
        self.assertEqual(S.held_suggest(["compact"], ["Keep", "Efficient"], {}), "Efficient")
        self.assertEqual(S.held_suggest(["compact"], ["Keep"], {}), "Keep")
        self.assertEqual(S.held_suggest(["handpicked", "compact"], ch, sf), "Keep")
        self.assertIsNone(S.held_suggest(["drift"], ch, sf))
        self.assertIsNone(S.held_suggest(["blocked", "compact"], ch, sf))
        self.assertIsNone(S.held_suggest(["handpicked"], ["Efficient"], {}))

    def test_a_looks_intentional_row_offers_one_stage(self):
        ov = {"sonarr": ["Keep", "Efficient", "Cartoons"]}
        kw = S.held_fix_row("sonarr", self.LIBS, self.ROW, ov, {"sonarr": {"Cartoons": "Efficient"}})
        self.assertEqual(kw["overlay"], {"instance": "sonarr", "item": 42, "title": "Bluey", "year": 2018,
                                         "only": "Cartoons"})
        self.assertTrue(any(w.startswith("Looks intentional: mostly one compact group") for w in kw["why"]))
        h = S.fix_actions(dict(kw, area="held", id="held:sonarr:42:1"), ov)
        self.assertIn("Stage: style Cartoons", h)
        self.assertNotIn("Stage: Keep this copy", h)              # one Stage, the suggested one
        self.assertIn("action='/changes/overlay'", h)
        # no choice for its library, or a guard that isn't the owner's choice: no Stage
        self.assertNotIn("overlay", S.held_fix_row("sonarr", self.LIBS, self.ROW))
        drift = dict(self.ROW, guard="drift", holds=[["drift", "scored lower"]])
        self.assertNotIn("overlay", S.held_fix_row("sonarr", self.LIBS, drift, ov))


if __name__ == "__main__":
    unittest.main()
