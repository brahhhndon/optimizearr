"""Regression: Radarr's /movie list returns movieFile without
customFormats, so rename-plan flagged every ranked x265 movie as mis-scored (several times the real number).
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

RADARR = "radarr"


class RadarrMisscoredUsesScoredFile(RV.Base):
    def setUp(self):
        super().setUp()
        path, _, _ = self.plan()                       # tier formats exist, as after apply
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.radarr.items.append({"id": 4, "title": "Dune", "year": 2021, "qualityProfileId": 1,
                                  "monitored": True, "runtime": 155})
        self.radarr.files = [
            # correctly named: Radarr scores it as an x265 tier -> NOT mis-scored
            {"id": 12, "movieId": 2, "size": 9e9, "releaseGroup": "Silence",
             "sceneName": "Hacksaw.Ridge.2016.1080p.BluRay.x265-Silence", "mediaInfo": I.mi("x265", "EAC3")},
            # name carries no codec/group: scores as unknown -> mis-scored
            {"id": 14, "movieId": 4, "size": 8e9, "releaseGroup": "Silence",
             "relativePath": "Dune (2021).mkv", "mediaInfo": I.mi("x265", "EAC3")}]

    def test_list_without_formats_is_not_read_as_misscored(self):
        lst = {m["id"]: m for m in self.radarr.get("/movie")}
        self.assertNotIn("customFormats", lst[2]["movieFile"])          # the fake mirrors real Radarr
        rows = T.misscored_files(self.model, RADARR, self.radarr, "radarr")
        self.assertEqual([r["title"] for r in rows], ["Dune"])

    def test_score_snapshot_reads_scored_movie_file(self):
        tiers = set(T.Builder(self.model, RADARR).build()["tier_cf"].values())
        snap = T.score_snapshot(self.radarr, "radarr", 2, tiers)
        self.assertTrue(snap[12][1])


SONARR = "sonarr"


class LongRunningShowPackCondition(RV.Base):
    """a hand-made 'PMTP - Long Runner' gates on a title regex 'S5[0-9]E[0-9][0-9]' (not a release-type condition), so
    drop_release_type_specs did nothing and S50 season packs missed the bonus. set_spec_values widens it."""

    def setUp(self):
        super().setUp()
        self.sonarr.cfs.append({"id": 900, "name": "PMTP - Long Runner", "includeCustomFormatWhenRenaming": False,
                                "specifications": [
                                    T.spec("Show", "ReleaseTitleSpecification", r"\bLong[ .]Runner\b", required=True),
                                    T.spec("Season", "ReleaseTitleSpecification", "S5[0-9]E[0-9][0-9]", required=True),
                                    T.spec("PMTP", "ReleaseTitleSpecification", r"\b(PMTP|Paramount\+)\b",
                                           required=True)]})
        self.sonarr._sync_formats()
        # self-contained: don't depend on the shipped config carrying this entry
        self.model.c["instances"][SONARR]["set_spec_values"] = {
            "PMTP - Long Runner": {"Season": r"\b(?:S[5-9]\d(?=E\d|\b)|Season[ ._-]?[5-9]\d\b)"}}

    def test_plan_widens_the_season_condition_and_apply_is_idempotent(self):
        path, plan, out = self.plan()
        ups = [u for u in plan["instances"][SONARR]["ops"]["cf_update"] if u["old_name"] == "PMTP - Long Runner"]
        self.assertEqual(len(ups), 1, out)
        self.assertIn("Season", ups[0]["why"])
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        cf = next(c for c in self.sonarr.cfs if c["name"] == "PMTP - Long Runner")
        for t, want in (("Long.Runner.S50.1080p.PMTP.WEB-DL.DDP5.1.H.264-NTb", True),
                        ("Long.Runner.S50E01.1080p.PMTP.WEB-DL.DDP5.1.H.264-NTb", True),
                        ("Long.Runner.S49.1080p.PMTP.WEB-DL.DDP5.1.H.264-NTb", False),
                        ("Long.Runner.S05E01.1080p.PMTP.WEB-DL.DDP5.1.H.264-NTb", False)):
            self.assertEqual(T.cf_matches(cf, T._parse_ctx(t), "sonarr"), want, t)

    def test_missing_condition_name_is_a_note_not_a_change(self):
        cf = next(c for c in self.sonarr.cfs if c["name"] == "PMTP - Long Runner")
        cf["specifications"] = [sp for sp in cf["specifications"] if sp["name"] != "Season"]
        _, plan, out = self.plan()
        self.assertFalse([u for u in plan["instances"][SONARR]["ops"]["cf_update"] if u["old_name"] == "PMTP - Long Runner"])
        self.assertIn("no condition named ['Season']", out)


if __name__ == "__main__":
    unittest.main()
