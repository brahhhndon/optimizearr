"""A format renamed in data/tiers.json (data version 2026.12.10: x265 Sev -> x265 SEV, x265 SARTRE -> x265 Sartre,
x265 Tier 7 WEB (PiRaTeS, SARTRE) -> ... Sartre)) is planned as a rename of the same format, by id: an update with
old->new names, never a delete and a create. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, glob, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402

RENAMES = {"x265 SEV": "x265 Sev", "x265 Sartre": "x265 SARTRE",
           "x265 Tier 7 WEB (PiRaTeS, Sartre)": "x265 Tier 7 WEB (PiRaTeS, SARTRE)"}


class RenamedFormats(RV.Base):
    def setUp(self):
        super().setUp()
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        # the arr as an older version left it: the same formats under their old names, scored in the profiles
        self.ids = {}
        for c in self.radarr.cfs:
            if c["name"] in RENAMES:
                self.ids[c["name"]] = c["id"]
                c["name"] = RENAMES[c["name"]]
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                fi["name"] = RENAMES.get(fi["name"], fi["name"])
        self.assertEqual(set(self.ids), set(RENAMES))
        os.remove(os.path.join(self.model.state_dir, T.OWNERS_FILE))     # an older version kept no such record
        for f in glob.glob(os.path.join(self.model.state_dir, "pre-*", T.OWNERS_AFTER)):      # nor a copy of it
            os.remove(f)

    def test_data_names_and_adopts_the_old_ones(self):
        d = self.model.d
        self.assertEqual(d["x265_tiers"]["sev"]["cf"], "x265 SEV")
        self.assertEqual(d["x265_tiers"]["sartre"]["cf"], "x265 Sartre")
        self.assertEqual(d["cartoon_tiers"]["sev"]["cf"], "x265 SEV")
        self.assertEqual(d["cartoon_tiers"]["sartre"]["cf"], "x265 Sartre")
        for k in ("x265_tiers", "cartoon_tiers"):
            for t in d[k].values():
                if t["cf"] in RENAMES:
                    self.assertIn(RENAMES[t["cf"]], t.get("adopt") or [], t["cf"])

    def test_plan_renames_by_id_not_delete_and_create(self):
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        created = {c["name"] for c in ops["cf_create"]}
        deleted = {c["name"] for c in ops["cf_delete"]}
        for new, old in RENAMES.items():
            self.assertNotIn(new, created)
            self.assertNotIn(old, deleted)
            u = next((u for u in ops["cf_update"] if u["id"] == self.ids[new]), None)
            self.assertIsNotNone(u, new)
            self.assertEqual((u["old_name"], u["body"]["name"]), (old, new))
        self.assertIn("x265 Sev", T.describe(ops))

    def test_apply_keeps_the_id_and_the_scores(self):
        before = {p["id"]: {fi["format"]: fi["score"] for fi in p["formatItems"]} for p in self.radarr.profiles}
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        names = {c["id"]: c["name"] for c in self.radarr.cfs}
        for new in RENAMES:
            self.assertEqual(names[self.ids[new]], new)
        self.assertEqual(sum(1 for c in self.radarr.cfs if c["name"] in set(RENAMES.values())), 0)
        for p in self.radarr.profiles:
            for fid in self.ids.values():
                self.assertEqual({fi["format"]: fi["score"] for fi in p["formatItems"]}[fid], before[p["id"]][fid])
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)

    def test_ladder_library_adopts_too(self):
        cfg = {"app": "radarr", "mode": "ladder", "url": "http://r2:7878", "api_key_env": "R2_KEY",
               "tiers": ["prof", "sev", "sartre"], "scores": {"prof": 400, "sev": 350, "sartre": 300}}
        m = copy.copy(self.model)
        m.c = copy.deepcopy(self.model.c)
        m.c["instances"]["kids"] = cfg
        R = T.Builder(m, "kids").build()
        self.assertEqual(R["adopt"].get("x265 SEV"), ["x265 Sev"])
        self.assertEqual(R["adopt"].get("x265 Sartre"), ["x265 SARTRE"])


if __name__ == "__main__":
    unittest.main()
