"""The plan turns Upgrades Allowed on for the profiles a managed library scores
(never a Keep copy, an add-on or protected library, or where quality_profiles sets upgrade_allowed), verify and drift
check it, and the day-one estimate counts only files that can upgrade and says what it measures from.
Offline. Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_protected_sweep_custom_formats as G  # noqa: E402
import service as S  # noqa: E402

LOSSLESS = "1080p" + T.SEP + "Lossless"
KEEP = "1080p" + T.SEP + "Keep"


class PlanTurnsUpgradesOn(RV.Base):
    def setUp(self):
        super().setUp()
        for n in ("radarr", "sonarr"):
            self.model.c["instances"][n]["score_profiles"] = ["1080p"]
        for p in self.radarr.profiles + self.sonarr.profiles:
            p["upgradeAllowed"] = False
        self.add_keep_profile()

    def by(self, mem):
        return {p["name"]: p for p in mem.profiles}

    def test_plan_line_apply_verify_drift(self):
        path, plan, out = self.plan()
        self.assertIn("Upgrades Allowed: off -> on", out)
        rows = {u["name"]: u["changes"] for u in plan["instances"]["radarr"]["ops"]["profile_update"]}
        self.assertTrue(any(c.startswith("Upgrades Allowed: off -> on") for c in rows["1080p"]))
        self.assertTrue(any(c.startswith("Upgrades Allowed") for c in rows[LOSSLESS]))
        srows = {u["name"]: u["changes"] for u in plan["instances"]["sonarr"]["ops"]["profile_update"]}
        self.assertFalse(any("Upgrades Allowed" in c for c in srows.get(KEEP, [])))   # Keep stays off
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.by(self.radarr)["1080p"]["upgradeAllowed"])
        self.assertTrue(self.by(self.radarr)[LOSSLESS]["upgradeAllowed"])
        self.assertTrue(self.by(self.sonarr)["1080p"]["upgradeAllowed"])
        self.assertFalse(self.by(self.sonarr)[KEEP]["upgradeAllowed"])
        for n, mem in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            ops, R = T.plan_instance(self.model, n, n, T.read_live(mem, n))
            self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
            self.assertEqual(T.invariants(self.model, n, R, mem.cfs, mem.profiles), [])
        self.assertEqual(self.disney.writes, [])                 # the protected library: never written
        # a hand edit back to off is drift, and verify fails until plan + apply
        self.by(self.radarr)["1080p"]["upgradeAllowed"] = False
        rc, out = self.run_cmd(T.cmd_drift)
        self.assertEqual(rc, 1, out)
        self.assertIn("Upgrades Allowed", out)
        R = T.Builder(self.model, "radarr").build()
        self.assertTrue(any("Upgrades Allowed off" in f for f in
                            T.invariants(self.model, "radarr", R, self.radarr.cfs, self.radarr.profiles)))

    def test_a_simulated_format_never_gets_a_live_formats_id(self):
        """1.1.10: the simulated copy numbered its new formats from 1001, whatever the app already had. With a live 1001 two
        formats shared one id, and the files on disk were judged by the wrong scores"""
        live = T.read_live(self.radarr, "radarr")
        gone = {live["cfs"].pop()["id"] for _ in range(2)}               # two formats the plan makes again
        for p in live["profiles"]:
            p["formatItems"] = [fi for fi in p["formatItems"] if fi["format"] not in gone]
        live["cfs"].append({"id": 1001, "name": "My own format", "includeCustomFormatWhenRenaming": False, "specifications": []})
        for p in live["profiles"]:
            p["formatItems"].append({"format": 1001, "name": "My own format", "score": 7})
        ops, R = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertTrue(ops["cf_create"])
        cfs, _profiles, _q = T.simulate(self.model, "radarr", "radarr", live, ops, R)
        ids = [c["id"] for c in cfs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([c["name"] for c in cfs if c["id"] == 1001], ["My own format"])

    def test_stale_plan_is_refused(self):
        path, plan, out = self.plan()
        self.by(self.radarr)["1080p"]["upgradeAllowed"] = True       # changed in the arr after the plan
        with self.assertRaisesRegex(T.Abort, "changed since the plan was made"):
            self.run_cmd(T.cmd_apply, planfile=path)

    def test_owner_value_wins(self):
        self.model.c["instances"]["radarr"]["quality_profiles"] = {"1080p": {"upgrade_allowed": False}}
        R = T.Builder(self.model, "radarr").build()
        self.assertFalse(T.plan_turns_upgrades_on(R, "1080p"))
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))
        self.assertFalse(any("Upgrades Allowed" in c for u in ops["profile_update"] for c in u["changes"]))

    def test_not_listed_addon_or_protect(self):
        self.model.c["instances"]["radarr"]["score_profiles"] = []
        R = T.Builder(self.model, "radarr").build()
        self.assertFalse(T.plan_turns_upgrades_on(R, "1080p"))          # scored, but not named in score_profiles
        for mode in ("addon", "protect"):
            self.model.c["instances"]["radarr"].update(mode=mode, score_profiles=["1080p"])
            R = T.Builder(self.model, "radarr").build()
            self.assertEqual(R["upgrades_on"], [], mode)
            self.assertFalse(T.plan_turns_upgrades_on(R, "1080p"), mode)
        R = {"upgrades_on": ["1080p"], "profile_settings": {}}
        self.assertFalse(T.plan_turns_upgrades_on(R, KEEP))
        self.assertTrue(T.plan_turns_upgrades_on(R, LOSSLESS))
        self.assertFalse(T.plan_turns_upgrades_on(R, None))


class EstimateLeavesOutNoUpgrade(G.Simulate):
    def write(self, files, noup=()):
        os.makedirs(self.model.state_dir, exist_ok=True)
        T.write_snapshot(self.model, "snapshot-files.json.gz",
                         {"radarr": {"app": "radarr", "files": files, "noup_profiles": list(noup)}})

    def test_profile_with_upgrades_off_not_counted(self):
        self.model.c["instances"]["radarr"]["score_profiles"] = []
        self.write(self.library(), noup=["HD-1080p"])
        r = T.day_one_estimate(self.model)["instances"]["radarr"]
        self.assertEqual(r["lanes"]["x264"]["files"], 0)
        self.assertEqual(r["noup_files"], 12)
        self.assertEqual(r["ranked_x265"], 6)

    def test_counted_when_the_plan_turns_it_on(self):
        self.model.c["instances"]["radarr"]["score_profiles"] = ["HD-1080p"]
        self.write(self.library(), noup=["HD-1080p"])
        r = T.day_one_estimate(self.model)["instances"]["radarr"]
        self.assertEqual(r["lanes"]["x264"]["files"], 6)
        self.assertEqual(r["noup_files"], 0)


class EstimatePage(unittest.TestCase):
    def sim(self, ranked=2, noup=0):
        return {"files_at": None, "notes": [], "instances": {"radarr": {
            "files": 8, "mix": [], "ranked_x265": ranked, "noup_files": noup,
            "lanes": {"x264": {"files": 6, "size_gb": 60.0, "est_saved_gb": None}}}}}

    def test_unknown_explained_below_the_table(self):
        html = S.render_simulate(self.sim())
        self.assertIn("<summary>Why unknown?</summary>", html)
        self.assertIn("An estimate needs at least 5 files on each side: files that would upgrade, and files already "
                      "at the target to measure from.", html)
        # each library's two counts in a small table: 6 to upgrade, 2 ranked x265 files to measure from
        self.assertIn("<td class=num>6</td><td class=num>2</td></tr>", html)
        self.assertIn("often 4 to 6 GB (<a href='https://github.com/brahhhndon/optimizearr#how-much-space' "
                      "target=_blank rel=noopener>How much space? ↗</a>)", html)
        self.assertIn("<td class=num>unknown</td>", html)                # the table keeps "unknown", no number
        self.assertNotIn("Not counted", html)

    def test_not_counted_line(self):
        html = S.render_simulate(self.sim(noup=3))
        self.assertIn("Not counted: radarr: 3 files on <a href='/profiles?lib=radarr#lib-radarr'>profiles with upgrades off</a>",
                      html)


if __name__ == "__main__":
    unittest.main()
