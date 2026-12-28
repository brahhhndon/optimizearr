"""Formats the tool didn't build: deleted only with decisions.delete_unmanaged_formats (off by default), never one in
an instance's keep_formats, and a data/tiers.json cleanup_delete name ('1080p', 'NF') only when its conditions look
like the old format of that name. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


class FormatCleanup(RV.Base):
    def add(self, name, specs, score=0):
        cid = self.radarr.nid()
        self.radarr.cfs.append({"id": cid, "name": name, "includeCustomFormatWhenRenaming": False, "specifications": specs})
        for p in self.radarr.profiles:
            p["formatItems"].append({"format": cid, "name": name, "score": score})

    def setUp(self):
        super().setUp()
        self.add("NF", [T.spec("NF", "ReleaseTitleSpecification", r"\b(nf|netflix(u?hd)?)\b"),
                        T.spec("WEBDL", "SourceSpecification", 7)])
        self.add("1080p", [T.spec("Group", "ReleaseGroupSpecification", r"^FLUX$")])      # someone's own '1080p'
        self.add("My unscored CF", [T.spec("x", "ReleaseTitleSpecification", r"\bzzz\b")])

    def plan_ops(self):
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        return ops, {c["name"] for c in ops["cf_delete"]}

    def turn_on(self):
        self.model.c.setdefault("decisions", {})["delete_unmanaged_formats"] = {"enabled": True}

    def test_off_by_default_deletes_none_and_lists_them(self):
        ops, gone = self.plan_ops()
        self.assertFalse({"NF", "1080p", "My unscored CF"} & gone, gone)
        note = next(n for n in ops["notes"] if "delete_unmanaged_formats is off" in n)
        for n in ("NF", "1080p", "My unscored CF"):
            self.assertIn(repr(n), note)

    def test_on_deletes_matching_shape_and_unused_but_not_a_lookalike(self):
        self.turn_on()
        ops, gone = self.plan_ops()
        self.assertTrue({"NF", "My unscored CF"} <= gone, gone)
        self.assertNotIn("1080p", gone)
        self.assertTrue(any("aren't the old format" in n and "'1080p'" in n for n in ops["notes"]), ops["notes"])

    def test_a_common_name_you_chose_to_stop_scoring_stays_at_0(self):
        """1.2.8 (words-2): the cleanup list looked at keep_formats only"""
        self.turn_on()
        self.model.c["instances"]["radarr"]["zero_formats"] = ["NF"]
        ops, gone = self.plan_ops()
        self.assertNotIn("NF", gone)
        self.assertIn("My unscored CF", gone)                      # the others still go
        self.assertTrue(any("you chose Stop scoring it" in n and "'NF'" in n for n in ops["notes"]), ops["notes"])

    def test_keep_formats_wins(self):
        self.turn_on()
        self.model.inst("radarr")["keep_formats"] = ["NF", "My unscored CF"]
        ops, gone = self.plan_ops()
        self.assertFalse({"NF", "My unscored CF"} & gone, gone)
        self.assertTrue(any(n.startswith("kept (keep_formats)") for n in ops["notes"]), ops["notes"])

    def test_a_format_file_names_may_use_is_held(self):
        self.turn_on()
        next(c for c in self.radarr.cfs if c["name"] == "My unscored CF")["includeCustomFormatWhenRenaming"] = True
        ops, gone = self.plan_ops()
        self.assertNotIn("My unscored CF", gone)
        self.assertTrue(any("file names may use it" in n and "'My unscored CF'" in n for n in ops["notes"]), ops["notes"])

    def test_retired_format_scores_0_and_is_deleted_only_when_allowed(self):
        """a format the tool no longer builds (data/tiers.json retired_formats) is scored 0 while it is still in the
        arr; it is deleted only with delete_unmanaged_formats, and never when it is in keep_formats"""
        old = self.model.d["retired_formats"][0]
        self.add(old, [T.spec("Group", "ReleaseGroupSpecification", r"^DON$")], score=2450)
        ops, gone = self.plan_ops()
        self.assertNotIn(old, gone)
        ch = [c for p in ops["profile_update"] for c in p["changes"] if old in str(c)]
        self.assertTrue(ch and all("0" in str(c) for c in ch), ops["profile_update"])
        R = T.Builder(self.model, "radarr").build()
        self.assertEqual(R["scores"][old], 0)
        self.assertIn(old, R["retired"])
        for p in self.radarr.profiles:                  # as after apply: scored 0 everywhere
            for fi in p["formatItems"]:
                if fi["name"] == old:
                    fi["score"] = 0
        ops, gone = self.plan_ops()
        self.assertNotIn(old, gone)                     # delete_unmanaged_formats off: listed, kept
        self.assertTrue(any(repr(old) in n for n in ops["notes"] if "delete_unmanaged_formats is off" in n))
        self.turn_on()
        _, gone = self.plan_ops()
        self.assertIn(old, gone)
        self.model.inst("radarr")["keep_formats"] = [old]
        _, gone = self.plan_ops()
        self.assertNotIn(old, gone)

    def test_delete_cfs_is_the_owners_list_and_still_works_when_off(self):
        self.add("Old thing", [T.spec("x", "ReleaseTitleSpecification", r"\byyy\b")])
        self.model.inst("radarr")["delete_cfs"] = ["Old thing"]
        _, gone = self.plan_ops()
        self.assertIn("Old thing", gone)

    def test_delete_cfs_wins_over_a_held_cleanup_name(self):
        # 'NF' is also a cleanup name: held while the decision is off, but the owner's delete_cfs still deletes it
        self.model.inst("radarr")["delete_cfs"] = ["NF"]
        _, gone = self.plan_ops()
        self.assertIn("NF", gone)

    def test_no_personal_names_ship(self):
        self.assertNotIn("always_delete", self.model.d)

    def config_error(self, inst_cfg):
        c = _testenv.load_json(I.CONFIG)
        c["instances"]["radarr"].update(inst_cfg)
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "instances.json")
            with open(p, "w") as fh:
                json.dump(c, fh)
            with self.assertRaises(T.Abort) as e:
                T.Model(config_path=p, overlay_path=os.path.join(tmp, "none.json"), need_overlay=False)
        return str(e.exception)

    def test_config_checks(self):
        self.assertIn("keep_formats must be a list", self.config_error({"keep_formats": "NF"}))
        self.assertIn("both keep_formats and delete_cfs", self.config_error({"keep_formats": ["A"], "delete_cfs": ["A"]}))
        self.assertIn("delete_unmanaged_formats", T.KNOWN_DECISIONS)


class ShapeCheck(unittest.TestCase):
    def ok(self, name, *specs):
        return T.cleanup_shape_ok(name, {"specifications": list(specs)})

    def test_shapes(self):
        t = lambda rx: T.spec("t", "ReleaseTitleSpecification", rx)
        self.assertTrue(self.ok("MA", t(r"\bMA\b")))
        self.assertTrue(self.ok("x265", t(r"[xh][ ._-]?265|\bHEVC(\b|\d)")))
        self.assertTrue(self.ok("Upscaled", t(r"\b(AI[ ._-]?Enhanced|Upscale[d]?)\b")))
        self.assertTrue(self.ok("1080p", T.spec("r", "ResolutionSpecification", 1080)))
        self.assertFalse(self.ok("MA", t(r"\bMAX\b")))
        self.assertFalse(self.ok("iT", t(r"\bedition\b")))
        self.assertFalse(self.ok("IMAX", t(r"\bIMAX\b"), T.spec("l", "LanguageSpecification", 1)))
        self.assertFalse(self.ok("CC"))


if __name__ == "__main__":
    unittest.main()
