"""1.1.0 (owner decision 2026-12-19, item 5): a Keep / Efficient / Lossless copy of a profile named in score_profiles
is scored by the plan with its base, even before it carries a format score of its own (arrtool.scored_by_name). A
Keep copy keeps Upgrades Allowed off; a copy whose base isn't named stays unscored; the page's profile_tool_sets and
Settings → Libraries' tick-it warning agree. Offline. Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import service as S  # noqa: E402

EFF = "1080p" + T.SEP + "Efficient"
KEEP = "1080p" + T.SEP + "Keep"
LOSSLESS = "1080p" + T.SEP + "Lossless"


def unscore(p):
    for fi in p["formatItems"]:
        fi["score"] = 0


class ScoredByName(unittest.TestCase):
    def test_rule(self):
        self.assertTrue(T.scored_by_name("1080p", ["1080p"]))
        self.assertTrue(T.scored_by_name(EFF, ["1080p"]))
        self.assertTrue(T.scored_by_name(KEEP, ["1080p"]))
        self.assertTrue(T.scored_by_name(LOSSLESS, ["1080p"]))
        self.assertFalse(T.scored_by_name(EFF, ["4K"]))
        self.assertFalse(T.scored_by_name("1080p", []))
        self.assertFalse(T.scored_by_name("1080p (copy)", ["1080p"]))     # not a per-title copy
        self.assertFalse(T.scored_by_name(None, ["1080p"]))
        self.assertFalse(T.scored_by_name(EFF, None))


class PlanScoresCopies(RV.Base):
    def setUp(self):
        super().setUp()
        # the copies carry no format score yet; the base carries its scores
        for mem in (self.radarr, self.sonarr):
            for p in mem.profiles:
                if T.variant_of(p["name"]):
                    unscore(p)
                    p["upgradeAllowed"] = False
        self.add_keep_profile()
        unscore(self.sonarr.profiles[-1])

    def ops(self, n, mem):
        ops, _ = T.plan_instance(self.model, n, n, T.read_live(mem, n))
        return {u["name"]: u["changes"] for u in ops["profile_update"]}

    def test_copy_of_a_named_profile_is_scored(self):
        self.model.c["instances"]["sonarr"]["score_profiles"] = ["1080p"]
        rows = self.ops("sonarr", self.sonarr)
        self.assertIn(EFF, rows)
        self.assertTrue(any(" -> " in c and not c.startswith(("Upgrades", "language")) for c in rows[EFF]), rows[EFF])
        self.assertTrue(any(c.startswith("Upgrades Allowed: off -> on") for c in rows[EFF]))
        # the Keep copy gets its scores, but Upgrades Allowed stays off
        self.assertIn(KEEP, rows)
        self.assertTrue(any(" -> " in c and not c.startswith(("Upgrades", "language")) for c in rows[KEEP]))
        self.assertFalse(any("Upgrades Allowed" in c for c in rows[KEEP]), rows[KEEP])

    def test_apply_then_nothing_left_and_verify_passes(self):
        for n in ("radarr", "sonarr"):
            self.model.c["instances"][n]["score_profiles"] = ["1080p"]
        path, plan, out = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        by = {p["name"]: p for p in self.sonarr.profiles}
        self.assertTrue(any(fi["score"] for fi in by[EFF]["formatItems"]))
        self.assertTrue(any(fi["score"] for fi in by[KEEP]["formatItems"]))
        self.assertTrue(by[EFF]["upgradeAllowed"])
        self.assertFalse(by[KEEP]["upgradeAllowed"])
        lossless = next(p for p in self.radarr.profiles if p["name"] == LOSSLESS)
        self.assertTrue(any(fi["score"] for fi in lossless["formatItems"]))
        for n, mem in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            ops, R = T.plan_instance(self.model, n, n, T.read_live(mem, n))
            self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
            self.assertEqual(T.invariants(self.model, n, R, mem.cfs, mem.profiles), [])
        self.assertEqual(self.disney.writes, [])                 # the protected library: never written

    def test_copy_of_an_unnamed_base_stays_unscored(self):
        # the base carries scores but isn't named: its copies are not scored by name
        self.model.c["instances"]["sonarr"]["score_profiles"] = []
        rows = self.ops("sonarr", self.sonarr)
        for n in (EFF, KEEP):
            self.assertFalse(any(" -> " in c and not c.startswith(("Upgrades", "language")) for c in rows.get(n, [])),
                             rows.get(n))

    def test_deleted_profile_is_never_scored(self):
        self.model.c["instances"]["sonarr"].update(score_profiles=["1080p"], delete_profiles=[EFF])
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertNotIn(EFF, [u["name"] for u in ops["profile_update"]])

    def test_deleted_copy_is_never_a_move_source(self):
        # a copy of a named base is scored by name, but one in delete_profiles is never a move's source (as
        # scored_profiles leaves it out): Silo stays where it is, not moved out of a profile the plan deletes
        self.model.c["instances"]["sonarr"]["score_profiles"] = ["1080p"]
        # 1.1.1: the overlay only adds, so Silo leaves Efficient only when its Standard list names it
        silo = next(s for s in self.sonarr.items if s["title"] == "Silo")
        self.model.o.setdefault("instances", {}).setdefault("sonarr", {}).setdefault("variants", {})["Standard"] = [
            {"title": "Silo", "year": silo.get("year")}]
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertIn(EFF, [m["from"] for m in ops["moves"]])        # the control: Silo leaves Efficient
        self.model.c["instances"]["sonarr"]["delete_profiles"] = [EFF]
        ops, _ = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(self.sonarr, "sonarr"))
        self.assertNotIn(EFF, [m["from"] for m in ops["moves"]], ops["moves"])


class PageAgrees(unittest.TestCase):
    def lb(self, sp):
        return {"mode": "tiered", "score_profiles": sp, "want": {}}

    def test_profile_tool_sets(self):
        t = S.profile_tool_sets(self.lb(["1080p"]), {"name": EFF, "scored": 0})
        self.assertEqual((t["scored"], t["upgrades"]), (True, True))
        t = S.profile_tool_sets(self.lb(["1080p"]), {"name": KEEP, "scored": 0})
        self.assertEqual((t["scored"], t["upgrades"]), (True, False))
        t = S.profile_tool_sets(self.lb([]), {"name": EFF, "scored": 0})
        self.assertFalse(t["scored"])

    def cell(self, sp, base_scored):
        live = [{"name": "1080p", "scored": 40 if base_scored else 0}, {"name": EFF, "scored": 0}]
        return S.libraries_profiles_cell("sonarr", {"score_profiles": sp, "mode": "tiered",
                                                    "variants": ["Efficient"]}, live)

    def test_settings_warning_only_when_base_is_not_ticked(self):
        warn = "has no format scores yet and isn't ticked"
        self.assertNotIn(warn, self.cell(["1080p"], True))       # the plan scores the copy with its ticked base
        self.assertNotIn(warn, self.cell(["1080p"], False))
        self.assertIn(warn, self.cell([], True))                  # base scored, not ticked: the copy is left out

    def test_settings_warning_narrowed(self):
        warn = "has no format scores yet and isn't ticked"

        def cell(base_scored, copy_scored):
            live = [{"name": "1080p", "scored": 40 if base_scored else 0}, {"name": EFF, "scored": 12 if copy_scored else 0}]
            return S.libraries_profiles_cell("sonarr", {"score_profiles": [], "mode": "tiered",
                                                        "variants": ["Efficient"]}, live)
        # the base neither ticked nor scored, the copy carries scores of its own: the plan scores it, no warning
        self.assertNotIn(warn, cell(False, True))
        # neither carries scores and nothing is ticked: nothing in the library is scored, no warning on the copy
        self.assertNotIn(warn, cell(False, False))
        # the base carries scores but isn't ticked, the copy has none: the copy is left out, the warning says so
        self.assertIn(warn, cell(True, False))
        # the copy carries scores of its own: scored whatever its base, no warning
        self.assertNotIn(warn, cell(True, True))


if __name__ == "__main__":
    unittest.main()
