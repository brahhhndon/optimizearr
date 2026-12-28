"""1.1.1 A1, the demotion gate: plan scores every file the last audit saw under today's live formats and scores and
under the planned ones, lists the files that would drop into upgrade targets under FILES DEMOTED, and apply refuses
such a plan (or one whose check couldn't run: no audit yet) without --confirm-demotions. Run from the tool folder:
    python3 -m unittest discover -s tests -v"""
import copy, json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

RADARR = "radarr"
# the real case: a UTR re-post of a Tigole encode, scored as Tigole (3760 in that profile) until a data change made
# it match only the UTR fallback rank (650), on a profile whose until score was 5600 (4100 now: the file is set over it)
TIGOLE_UTR = "Heat (1995) (1080p BluRay x265 10bit Tigole) - UTR"
TIGOLE_CF = "x265 Tier 6 (Tigole, DarQ, LSt, HONE)"
FALLBACK_CF = "x265 fallback"


class SmallestFilesSwitch(RV.Base):
    """1.2.5: an existing library given the "Smallest files" ranking changes only by the plan, its FILES DEMOTED and Apply;
    going back gives the old plan"""
    def setUp(self):
        super().setUp()
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.snapshot()

    def row(self, item, name, group, codec="x265", profile="1080p", gib=8):
        return {"item": item, "title": f"Made Up {item}", "year": 2019, "season": None, "name": name, "file": name + ".mkv",
                "scene": False, "group": group, "size": gib * 1024 ** 3, "res": 1080, "codec": codec, "profile": profile,
                "monitored": True, "src": "bluray"}

    def snapshot(self):
        T.write_snapshot(self.model, "snapshot-files.json.gz", {
            "radarr": {"app": "radarr", "files": [
                self.row(2, "Made.Up.2.2019.1080p.BluRay.x265-Ghost", "Ghost"),
                self.row(4, "Made.Up.4.2019.1080p.BluRay.x265-LEGACY265", "LEGACY265"),
                self.row(5, "Made.Up.5.2019.1080p.BluRay.x265-Vyndros", "Vyndros", gib=3),
                self.row(6, "Made.Up.6.2019.1080p.BluRay.x264-CtrlHD", "CtrlHD", codec="x264", gib=6)]},
            "sonarr": {"app": "sonarr", "files": [
                dict(self.row(1, "Made.Up.1.S01E01.1080p.BluRay.x265-Ghost", "Ghost", profile=RV.KEEP), season=1)]}})

    def scores(self):
        return {a: {p["name"]: ({f["name"]: f["score"] for f in p["formatItems"] if f["score"]}, p["cutoffFormatScore"],
                                p["upgradeAllowed"]) for p in arr.profiles}
                for a, arr in (("radarr", self.radarr), ("sonarr", self.sonarr))}

    def test_there_and_back(self):
        before = self.scores()
        for n in ("radarr", "sonarr"):
            S.set_small_files(self.model.c, n, "smallest")
        path, plan, out = self.plan()
        dem = plan["demotions"]
        self.assertIn("FILES DEMOTED: read every line before applying", out)
        self.assertEqual((dem["instances"]["radarr"]["demoted"], dem["needed"]), (2, True), out)      # the QxR file and the x264 one
        self.assertIn("Made Up 6", out)                   # an x265 encode of the short list replaces it now
        self.assertIn("Made Up 2", out)
        self.assertNotIn("Made Up 4", out.split("FILES DEMOTED")[1])          # LEGACY265 stays at the stop
        self.assertNotIn("Made Up 1", out.split("FILES DEMOTED")[1])          # a Keep title doesn't move
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertEqual(self.scores(), before)                                # nothing before the owner's yes
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=True)
        self.assertEqual(rc, 0, out)
        now = self.scores()
        self.assertEqual((now["radarr"]["1080p"][1], now["sonarr"]["1080p"][1]), (5200, 4700))
        self.assertFalse([k for k in now["radarr"]["1080p"][0] if k.startswith("Large x264")], now["radarr"]["1080p"][0])
        self.assertFalse(now["sonarr"].get(RV.KEEP, (0, 0, False))[2])         # Keep never upgrades
        for n in ("radarr", "sonarr"):
            S.set_small_files(self.model.c, n, "best")
        path, plan, out = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.scores(), before)


class Demotions(RV.Base):
    def setUp(self):
        super().setUp()
        # Radarr as plan wants it first (no snapshot yet: the harness passes --confirm-demotions)
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.hacksaw = next(m for m in self.radarr.items if m["title"] == "Hacksaw Ridge")
        self.prof = next(p for p in self.radarr.profiles if p["id"] == self.hacksaw["qualityProfileId"])
        self.assertEqual(self.prof["name"], "1080p")
        self.assertEqual(self.prof["cutoffFormatScore"], 4100)       # 1.2.10: between QxR and Sartre (3700 before)

    def snapshot(self, name=TIGOLE_UTR, group="UTR", **row):
        r = dict({"item": self.hacksaw["id"], "title": "Hacksaw Ridge", "year": 2016, "season": None, "name": name,
                  "file": name + ".mkv", "scene": False, "group": group, "size": 8 * 1024 ** 3, "res": 1080,
                  "codec": "x265", "profile": "1080p", "monitored": True, "src": "bluray"}, **row)
        T.write_snapshot(self.model, "snapshot-files.json.gz",
                         {RADARR: {"app": "radarr", "files": [r]}, "sonarr": {"app": "sonarr", "files": []}})

    def cf(self, name):
        return next(c for c in self.radarr.cfs if c["name"] == name)

    def live_score(self, name, profile=None):
        """the file's score in Radarr now (the live formats and the 1080p profile)"""
        p = profile or self.prof
        sc = {fi["format"]: fi["score"] for fi in p["formatItems"]}
        ids = {c["id"] for c in self.radarr.cfs if T.cf_matches(c, T._demotion_ctx(
            {"name": name, "file": name + ".mkv", "group": "UTR", "size": 8 * 1024 ** 3, "res": 1080}), "radarr")}
        return sum(sc.get(i, 0) for i in ids)

    def before_the_data_change(self):
        """Radarr as it was before the data change: Tigole's format matched the UTR re-post, the fallback didn't,
        and Tigole scored so the file sat at 4160"""
        self.cf(TIGOLE_CF)["specifications"] = [T.spec("Tigole", "ReleaseTitleSpecification", r"\bTigole\b")]
        self.cf(FALLBACK_CF)["specifications"] = [T.spec("UTR", "ReleaseTitleSpecification", r"\bzzzneverzzz\b")]
        tid = self.cf(TIGOLE_CF)["id"]
        fi = next(fi for fi in self.prof["formatItems"] if fi["format"] == tid)
        fi["score"] = 0
        fi["score"] = 4160 - self.live_score(TIGOLE_UTR)
        self.assertEqual(self.live_score(TIGOLE_UTR), 4160)

    def test_tigole_to_fallback_is_listed_and_apply_needs_the_flag(self):
        self.before_the_data_change()
        self.snapshot()
        path, plan, out = self.plan()
        dem = plan["demotions"]
        self.assertEqual((dem["total"], dem["checked"], dem["needed"]), (1, True, True), out)
        r = dem["instances"][RADARR]
        self.assertEqual(r["demoted"], 1)
        ex = r["causes"]["format changed"]["examples"][0]
        self.assertEqual((ex["score_from"], ex["score_to"], ex["until"]), (4160, 650, 4100))
        self.assertEqual((ex["from"], ex["to"]), (TIGOLE_CF, FALLBACK_CF))
        self.assertIn("FILES DEMOTED: read every line before applying", out)
        self.assertIn("format changed: 1 file(s)", out)
        self.assertIn("4160 -> 650", out)
        self.assertIn("Hacksaw Ridge (2016)", out)
        self.assertIn("--confirm-demotions", out.split("apply with:")[1])
        before = len(self.radarr.writes)
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertIn("--confirm-demotions", str(cm.exception))
        self.assertIn("1 file(s)", str(cm.exception))
        self.assertEqual(len(self.radarr.writes), before)                 # refused before any write
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        self.assertEqual(self.live_score(TIGOLE_UTR), 650)

    def test_no_snapshot_fails_closed(self):
        self.before_the_data_change()
        path, plan, out = self.plan()
        dem = plan["demotions"]
        self.assertEqual((dem["checked"], dem["needed"], dem["total"]), (False, True, 0))
        self.assertIn(RADARR, [u["instance"] for u in dem["unchecked"]])
        self.assertIn("NOT CHECKED", out)
        self.assertIn("run audit", out)
        self.assertIn("--confirm-demotions", out.split("apply with:")[1])
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertIn("couldn't run", str(cm.exception))

    def test_a_corrupt_snapshot_fails_closed_with_the_message(self):
        """a snapshot with a good gzip header and a corrupt deflate stream raises zlib.error (not an OSError or a
        ValueError): the plan still says NOT CHECKED, run audit, instead of a traceback"""
        import gzip, zlib
        self.before_the_data_change()
        self.snapshot()
        path = os.path.join(self.model.state_dir, "snapshot-files.json.gz")
        with open(path, "wb") as fh:          # a good 10-byte header, then a deflate block of the invalid type 3
            fh.write(gzip.compress(b"{}")[:10] + b"\x07" + b"\x00" * 16)
        with self.assertRaises(zlib.error):
            with gzip.open(path, "rt") as fh:
                fh.read()
        snap, why = T.demotion_snapshot(self.model)
        self.assertIsNone(snap)
        self.assertIn("run audit, then plan again", why)
        _, plan, out = self.plan()
        self.assertEqual((plan["demotions"]["checked"], plan["demotions"]["needed"]), (False, True))
        self.assertIn("NOT CHECKED", out)

    def test_a_library_missing_from_the_audit_is_not_checked(self):
        self.before_the_data_change()
        T.write_snapshot(self.model, "snapshot-files.json.gz", {"sonarr": {"app": "sonarr", "files": []}})
        _, plan, out = self.plan()
        self.assertEqual([u["instance"] for u in plan["demotions"]["unchecked"]], [RADARR])
        self.assertIn("not in the last audit", out)

    def test_nothing_demoted_needs_no_flag(self):
        self.snapshot()
        path, plan, out = self.plan()
        self.assertFalse(plan["demotions"]["needed"], out)
        self.assertNotIn("apply with:", out)              # 1.1.6: nothing to apply, so no command for it
        self.assertIn("nothing to apply: every library already matches", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertEqual(rc, 0, out)

    def test_a_score_override_is_named_as_the_cause(self):
        self.snapshot(name="Heat (1995) (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole)", group="Tigole")
        self.model.c["instances"][RADARR]["score_overrides"] = {"tigole": 1900, "large264": 1850}
        _, plan, out = self.plan()
        r = plan["demotions"]["instances"][RADARR]
        self.assertEqual(list(r["causes"]), ["score override"], out)
        self.assertIn("score override: 1 file(s)", out)

    def raise_the_line(self):
        self.snapshot(name="Hacksaw.Ridge.2016.1080p.BluRay.x265-Sartre", group="Sartre")
        self.model.c["instances"][RADARR]["thresholds"] = {"cutoffFormatScore": 5200}

    def test_a_raised_until_score_needs_the_flag(self):
        self.raise_the_line()
        path, plan, out = self.plan()
        r = plan["demotions"]["instances"][RADARR]
        self.assertEqual((r["demoted"], list(r["causes"])), (1, ["until score raised"]), out)
        ex = r["causes"]["until score raised"]["examples"][0]
        self.assertGreaterEqual(ex["score_from"], 4100)
        self.assertEqual((ex["score_from"], ex["until"]), (ex["score_to"], 5200))
        self.assertIn("until score raised: 1 file(s)", out)
        with self.assertRaisesRegex(T.Abort, "--confirm-demotions"):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)

    def test_an_update_from_the_old_line_lists_qxr_files_and_keeps_an_owners_own_line(self):
        """1.2.10: Radarr still at 3700, nothing in the config: the plan opens the QxR file, Apply wants the tick and the
        upgrade search stays locked until then"""
        self.snapshot(name="Hacksaw.Ridge.2016.1080p.BluRay.x265-QxR", group="QxR")
        self.prof["cutoffFormatScore"] = 3700
        path, plan, out = self.plan()
        r = plan["demotions"]["instances"][RADARR]
        self.assertEqual((r["demoted"], list(r["causes"])), (1, ["until score raised"]), out)
        with self.assertRaisesRegex(T.Abort, "--confirm-demotions"):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertEqual(self.prof["cutoffFormatScore"], 3700)                    # nothing was written
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn("the sweep is locked", out)
        self.model.c["instances"][RADARR]["thresholds"] = {"cutoffFormatScore": 3700}
        self.assertEqual(self.plan()[1]["demotions"]["total"], 0)

    def label_at(self, live, own=None, until0=3700):
        """LEGACY264 saved at `own` in the config and at `live` in Radarr, which stops upgrades at until0"""
        self.snapshot(name="Heat.1995.1080p.BluRay.x265-Prof", group="Prof")       # no file of the label's
        self.model.c["instances"][RADARR]["score_overrides"] = {"legacy264": own or live}
        self.prof["cutoffFormatScore"] = until0
        lid = self.cf("Legacy import x264")["id"]
        next(fi for fi in self.prof["formatItems"] if fi["format"] == lid)["score"] = live

    def test_a_label_kept_at_the_old_line_is_named_before_apply(self):
        """1.2.10: placed as never replaced when movies stopped at 3,700: the line goes over it, so the plan and the
        confirm page name it, also with no file of it"""
        self.label_at(3700)
        path, plan, out = self.plan()
        self.assertEqual(plan["demotions"]["labels"], {RADARR: [
            {"name": "Legacy import x264", "score": 3700, "was": 3700, "until": 4100,
             "profiles": plan["demotions"]["labels"][RADARR][0]["profiles"]}]}, out)
        self.assertIn("1080p", plan["demotions"]["labels"][RADARR][0]["profiles"])
        self.assertIn("'Legacy import x264' (3700) is no longer kept in " + ", ".join(plan["demotions"]["labels"][RADARR][0]["profiles"]) +
                      ": upgrades stop at 4100 after this Apply, 3700 today", out)
        pd = {"demotions": S.plan_demotions_of(plan)}
        for h in (S.first_line_html(pd), S.apply_confirm_text({"plan": ""}, dict(pd, libraries=[
                {"instance": "radarr", "changes": 1}]), {})):
            self.assertIn("radarr: Legacy import x264 is no longer kept in " + S.quoted_names(
                plan["demotions"]["labels"][RADARR][0]["profiles"]) + ".</b>", h)
            self.assertIn("“1080p”", h)
            self.assertIn("Its 3,700 points are at or over the line where upgrades stop today (3,700)", h)
            self.assertIn("place it as never replaced on the <a href='/ladder?lib=radarr'>Ladder</a>, then plan again", h)
        # with no file list the label is named too
        snap = plan["demotions"]
        self.assertEqual(S.plan_demotions_of({"demotions": dict(snap, instances={})})["labels"][RADARR][0]["until"], 4100)

    def test_a_label_that_keeps_its_meaning_is_not_named(self):
        for live, own, until0, th in ((3700, 4100, 3700, None),              # placed again: at the new line
                                      (3700, 3700, 3700, 3700),              # the owner's own line stays
                                      (3600, 3600, 3700, None),              # under the line before too
                                      (3700, 3700, 4100, None),              # the line went up in an earlier Apply
                                      (5600, 5600, 3700, None)):             # over both
            self.label_at(live, own, until0)
            self.model.c["instances"][RADARR].pop("thresholds", None)
            if th:
                self.model.c["instances"][RADARR]["thresholds"] = {"cutoffFormatScore": th}
            _, plan, out = self.plan()
            self.assertNotIn("labels", plan["demotions"], (live, own, until0, th))
            self.assertNotIn("no longer kept", out)

    def test_a_profile_that_kept_nothing_names_no_label(self):
        """1.2.10 (V1): a new profile stops upgrades at 0 and scores no format: no label was ever kept there"""
        for until0, live in ((0, 0), (0, 3700), (None, 3700), (3700, 0)):
            self.label_at(live, 3700, until0)
            _, plan, out = self.plan()
            self.assertNotIn("1080p", [p for x in (plan["demotions"].get("labels") or {}).get(RADARR, ()) for p in x["profiles"]],
                             (until0, live))
        self.label_at(3700)                                                  # and one that did still does
        self.assertIn("1080p", self.plan()[1]["demotions"]["labels"][RADARR][0]["profiles"])

    def test_labels_on_a_first_apply_are_not_named(self):
        self.label_at(3700)
        with mock.patch.object(T, "never_set_up", lambda *a: True):
            self.assertNotIn("labels", self.plan()[1]["demotions"])

    def test_an_own_rank_kept_at_the_old_line_is_named_too(self):
        self.label_at(1990)
        self.model.c["instances"][RADARR]["custom_tiers"] = [{"name": "Favorites", "groups": ["ZZTOP"], "score": 3700}]
        path, plan, out = self.plan()
        self.assertNotIn("labels", plan["demotions"])                        # new in this plan: never kept before
        cf = dict(self.cf("Legacy import x264"), id=9901, name="Your rank: Favorites")
        self.radarr.cfs.append(cf)
        for p in self.radarr.profiles:
            p["formatItems"].append({"format": 9901, "name": cf["name"], "score": 3700})
        _, plan, out = self.plan()
        self.assertEqual([x["name"] for x in plan["demotions"]["labels"][RADARR]], ["Your rank: Favorites"], out)

    def test_on_a_first_apply_a_raised_line_is_only_said(self):
        self.raise_the_line()
        os.remove(os.path.join(self.model.state_dir, T.SETUP_DONE_FILE))
        with mock.patch.object(T, "never_set_up", lambda *a: True):
            _, plan, out = self.plan()
        self.assertEqual((plan["demotions"]["needed"], plan["demotions"]["instances"][RADARR]["first_line"]),
                         (False, 1), out)
        self.assertIn("1 file(s) score under the until score this first Apply sets", out)
        pd = {"demotions": S.plan_demotions_of(plan)}
        self.assertIsNone(S.plan_demotions(pd))                                   # no red confirm on the page
        self.assertIn("radarr: 1 file scores under the line", S.first_line_html(pd))
        # 1.1.10: with the upgrade search off, the apps still replace such files: said once, on the confirm too
        self.assertEqual((S.change_effect_html(pd) + S.first_line_html(pd)).count(S.ARR_UPGRADES_TOO), 1)
        h = S.apply_confirm_text({"plan": ""}, dict(pd, libraries=[{"instance": "radarr", "changes": 1}]), {})
        self.assertIn("radarr: 1 file scores under the line", h)
        self.assertEqual(h.count(S.ARR_UPGRADES_TOO), 1)

    def test_never_set_up(self):
        live = T.read_live(self.radarr, "radarr")
        R = T.Builder(self.model, RADARR).build()
        self.assertFalse(T.never_set_up(self.model, RADARR, R, live))
        os.remove(os.path.join(self.model.state_dir, T.SETUP_DONE_FILE))
        self.assertFalse(T.never_set_up(self.model, RADARR, R, live))             # its rank formats are live
        self.assertTrue(T.never_set_up(self.model, RADARR, R, dict(live, cfs=[])))

    def test_upgrades_off_is_not_a_target(self):
        self.before_the_data_change()
        self.prof["upgradeAllowed"] = False
        self.model.c["instances"][RADARR].setdefault("quality_profiles", {})["1080p"] = {"upgrade_allowed": False}
        self.snapshot()
        _, plan, out = self.plan()
        r = plan["demotions"]["instances"][RADARR]
        self.assertEqual((r["demoted"], r["no_upgrade"]), (0, 1), out)
        self.assertFalse(plan["demotions"]["needed"])

    def test_upgrades_allowed_turned_on_says_how_many_files_and_apply_takes_the_plan(self):
        """1.1.8 (P3-2): an amber line with the count, no tick box, and Apply never refuses its own plan over it"""
        self.model.c["instances"][RADARR]["score_profiles"] = ["1080p"]
        self.prof["upgradeAllowed"] = False
        low = "Hacksaw.Ridge.2016.1080p.BluRay.x264-DON"
        self.snapshot(name=low, group="DON", codec="x264")
        path, plan, out = self.plan()
        dem = plan["demotions"]
        self.assertEqual((dem["needed"], dem["total"], dem["instances"][RADARR].get("opened")), (False, 0, {"1080p": 1}), out)
        self.assertIn("Upgrades Allowed goes on in '1080p': better releases can replace 1 of its file(s)", out)
        self.assertNotIn("--confirm-demotions", out)
        pd = {"demotions": S.plan_demotions_of(plan)}
        self.assertIsNone(S.plan_demotions(pd))                                   # no red confirm on the page
        h = S.first_line_html(pd)
        self.assertIn("class=warn", h)
        # 1.1.9: the plan's one count, in the page's words
        e = dem["instances"][RADARR]["effect"]
        self.assertEqual((e["start"], sum(e[k] for k in T.CHANGE_ROWS)), (1, 1))
        said = S.change_effect_html(pd)
        self.assertIn("data-count-start='1'", said)
        self.assertIn("Better releases can replace 1 file", said)
        self.assertIn("turns Upgrades Allowed on in “1080p”. 1 file there scores under the line", h)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertEqual(rc, 0, out)
        self.prof = next(p for p in self.radarr.profiles if p["id"] == self.prof["id"])
        self.assertIs(self.prof["upgradeAllowed"], True)
        # on already: nothing to say; and a file at the line is not opened
        self.assertNotIn("opened", self.plan()[1]["demotions"]["instances"].get(RADARR, {}))
        self.prof["upgradeAllowed"] = False
        self.snapshot(name="Hacksaw.Ridge.2016.1080p.BluRay.x265-Prof", group="Prof")
        self.assertNotIn("opened", self.plan()[1]["demotions"]["instances"][RADARR])

    def test_a_title_moved_from_a_profile_with_upgrades_off_is_counted_and_apply_takes_the_plan(self):
        """1.1.8 (R3-9): the profile it leaves is off and the one it goes to is on: its file opens too, said apart, and
        a title that moves into a copy with upgrades off is not counted"""
        self.prof["upgradeAllowed"] = False
        for to, want in (("Keep", None), ("Efficient", {"1080p" + T.SEP + "Efficient": 1})):
            with open(self.overlay, encoding="utf-8") as fh:
                ov = json.load(fh)
            ov["instances"][RADARR] = {"variants": {to: [{"title": "Hacksaw Ridge", "year": 2016, "tmdbId": None}]}}
            I.wjson(self.overlay, ov)
            self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
            self.model.c["instances"][RADARR]["score_profiles"] = ["1080p"]
            self.model.c["instances"][RADARR]["features"]["variants"] = ["Keep", "Efficient", "Lossless"]
            self.snapshot(name="Hacksaw.Ridge.2016.1080p.BluRay.x264-DON", group="DON", codec="x264")
            path, plan, out = self.plan()
            self.assertEqual([m["to"] for m in plan["instances"][RADARR]["ops"]["moves"]], ["1080p" + T.SEP + to], out)
            r = plan["demotions"]["instances"][RADARR]
            self.assertEqual((r.get("opened"), r.get("opened_moved"), r["demoted"]), (None, want, 0), out)
        self.assertFalse(plan["demotions"]["needed"])
        self.assertIn("titles move to '1080p · Efficient' from a profile with Upgrades Allowed off: better releases can "
                      "replace 1 of their file(s)", out)
        h = S.first_line_html({"demotions": S.plan_demotions_of(plan)})
        self.assertIn("to “1080p · Efficient”, where it is on. 1 file of theirs scores under the line", h)
        self.assertNotIn("this Apply turns Upgrades Allowed on", h)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertEqual(rc, 0, out)
        movie = next(m for m in self.radarr.items if m["id"] == self.hacksaw["id"])
        p = next(p for p in self.radarr.profiles if p["id"] == movie["qualityProfileId"])
        self.assertEqual((p["name"], p["upgradeAllowed"]), ("1080p" + T.SEP + "Efficient", True))

    def test_a_plan_edited_by_hand_or_a_newer_audit_is_refused(self):
        self.before_the_data_change()
        self.snapshot()
        path, plan, _ = self.plan()
        plan["demotions"] = {"needed": False, "total": 0, "unchecked": [], "instances": {}, "digest": "x"}
        I.wjson(path, plan)
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=True)
        self.assertIn("Run plan again", str(cm.exception))
        # an audit since the plan that sees other files: the list the owner read is not the one apply would apply
        path, plan, _ = self.plan()
        self.snapshot(name="Heat.1995.1080p.BluRay.x265-UTR")
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=True)
        self.assertIn("not what plan finds now", str(cm.exception))

    def as_in_1_1_0(self):
        """Radarr as 1.1.0 left it: every tier refused any title with UTR in it, and the fallback took them all"""
        for c in self.radarr.cfs:
            c["specifications"] = [dict(s, fields=[dict(f, value=r"\bUTR\b") if f.get("name") == "value" else f
                                                   for f in s["fields"]]) if s["name"].startswith("Not UTR") else s
                                   for s in c["specifications"] if s["name"] != "Not an encoder's UTR re-post"]

    def file_score(self, row):
        sc = {fi["format"]: fi["score"] for fi in self.prof["formatItems"]}
        ctx = T._demotion_ctx(row)
        return sum(sc.get(c["id"], 0) for c in self.radarr.cfs if T.cf_matches(c, ctx, "radarr"))

    def test_utr_reposts_of_an_encoder_are_never_demoted(self):
        """1.1.1: a UTR re-post naming its encoder QxR's way scores as the encoder. The owner's real files are renamed
        ("21 Jump Street (2012) [Bluray-1080p][x265]-UTR.mkv", release group UTR) with the release as the scene name,
        or without a scene name: none may drop (the first plan built scored the renamed scene-name file 10)"""
        self.as_in_1_1_0()
        base = {"item": self.hacksaw["id"], "title": "Hacksaw Ridge", "year": 2016, "season": None, "group": "UTR",
                "size": 8 * 1024 ** 3, "res": 1080, "codec": "x265", "profile": "1080p", "monitored": True,
                "src": "bluray"}
        renamed = "Hacksaw Ridge (2016) [Bluray-1080p][x265]-UTR"
        rows = [dict(base, name="Hacksaw Ridge 2016 (1080p Bluray x265 HEVC 10bit AAC 5.1 Tigole) [UTR]",
                     file=renamed + ".mkv", scene=True),
                dict(base, name="Hacksaw Ridge (2016) (1080p BluRay x265 HEVC 10bit AAC 5.1 r00t) [UTR]",
                     file=renamed + ".mkv", scene=True),
                dict(base, name="REUP Hacksaw Ridge PROPER 1080p Bluray x265 HEVC 10bit AAC 6 1 Tigole-UTR",
                     file=renamed + ".mkv", scene=True),
                dict(base, name=renamed, file=renamed + ".mkv", scene=False),
                dict(base, name="Hacksaw Ridge (2016) (1080p WEBRip x265 HEVC 10bit AAC 5.1 Sartre) [UTR]",
                     file=renamed + ".mkv", scene=True, src="webrip")]
        before = [self.file_score(r) for r in rows]
        self.assertTrue(all(s >= 650 for s in before), before)           # all fallback in 1.1.0
        T.write_snapshot(self.model, "snapshot-files.json.gz",
                         {RADARR: {"app": "radarr", "files": rows}, "sonarr": {"app": "sonarr", "files": []}})
        path, plan, out = self.plan()
        dem = plan["demotions"]
        self.assertEqual((dem["checked"], dem["total"], dem["needed"]), (True, 0, False), out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_demotions=False)
        self.assertEqual(rc, 0, out)
        after = [self.file_score(r) for r in rows]
        self.assertTrue(all(a >= b for a, b in zip(after, before)), (before, after))
        tig, qxr = (next(fi["score"] for fi in self.prof["formatItems"] if fi["format"] == self.cf(n)["id"])
                    for n in (TIGOLE_CF, "x265 QxR"))
        self.assertGreaterEqual(after[0], tig)                           # the Tigole re-post scores as Tigole
        self.assertGreaterEqual(after[1], qxr)                           # the r00t one as QxR
        self.assertEqual(after[2:], before[2:])                          # REUP, no scene name, Sartre WEB: fallback


class DemotionMath(unittest.TestCase):
    """file_demotions on hand-made states: which drops count"""

    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.R = {"tier_cf": {"a": "A", "b": "B"}, "custom_cf": [], "cfs": {}, "scores": {}}

    def run_(self, s0, s1, until=5600, ranks=(4000, 2000), until0=None, upgrade=True, step=None):
        cfs0 = [{"id": 1, "name": "A", "specifications": [T.spec("x", "ReleaseTitleSpecification", r"\bAAA\b")]},
                {"id": 2, "name": "B", "specifications": [T.spec("x", "ReleaseTitleSpecification", r"\bBBB\b")]},
                {"id": 3, "name": "M", "specifications": [T.spec("x", "ReleaseTitleSpecification", r"\bMMM\b")]}]
        p0 = {"id": 1, "name": "P", "cutoffFormatScore": until if until0 is None else until0, "upgradeAllowed": True,
              "formatItems": [{"format": 1, "score": ranks[0]}, {"format": 2, "score": ranks[1]},
                              {"format": 3, "score": s0}]}
        if step is not None:
            p0["minUpgradeFormatScore"] = step
        p1 = dict(p0, cutoffFormatScore=until, upgradeAllowed=upgrade,
                  formatItems=p0["formatItems"][:2] + [{"format": 3, "score": s1}])
        live = {"cfs": cfs0, "profiles": [p0], "items": [{"id": 7, "qualityProfileId": 1}]}
        f = {"item": 7, "title": "T", "name": "T.2000.MMM", "file": "T.2000.MMM.mkv", "group": "", "size": 1,
             "res": 1080}
        return T.file_demotions(self.model, "radarr", "radarr", live, cfs0, [p1], {"moves": []}, self.R, [f])

    def test_which_drops_count(self):
        self.assertEqual(self.run_(3760, 650)["demoted"], 1)          # under a rank it was over (2000)
        self.assertEqual(self.run_(3760, 3700)["demoted"], 0)         # a smaller drop that passes no rank
        self.assertEqual(self.run_(5600, 5000)["demoted"], 1)         # at the until score, now under it
        self.assertEqual(self.run_(6000, 5700)["demoted"], 0)         # still at or over the until score
        self.assertEqual(self.run_(650, 3760)["demoted"], 0)          # a rise
        # 1.1.4: the until score rose over a file that was done, its score the same or higher
        for s1 in (3760, 4000):
            r = self.run_(3760, s1, until=5200, until0=3700)
            self.assertEqual((r["demoted"], list(r["causes"])), (1, ["until score raised"]))
        self.assertEqual(self.run_(3760, 5300, until=5200, until0=3700)["demoted"], 0)    # rose with the line
        self.assertEqual(self.run_(3000, 3000, until=5200, until0=3700)["demoted"], 0)    # was a target already
        r = self.run_(3760, 650, upgrade=False)
        self.assertEqual((r["demoted"], r["no_upgrade"]), (0, 1))     # never replaced
        self.assertEqual(list(self.run_(3760, 650)["causes"]), ["score changed"])

    def test_a_drop_to_within_one_step_of_a_rank_counts(self):
        """1.1.1 (scoring 25): the Tier 1 Director's Cut REPACK file at 2125 and Tier 7 at 2200 (step 100): a drop to
        2085 passes no rank score, but a bare Tier 7 release now replaces it"""
        self.assertEqual(self.run_(2125, 2085, ranks=(2200, 1800), step=100)["demoted"], 1)
        self.assertEqual(self.run_(2125, 2110, ranks=(2200, 1800), step=100)["demoted"], 0)   # still under a step
        self.assertEqual(self.run_(2085, 2045, ranks=(2200, 1800), step=100)["demoted"], 0)   # was a target already
        self.assertEqual(self.run_(2125, 2085, ranks=(2200, 1800))["demoted"], 0)             # no step: as before


class ChangeRow(unittest.TestCase):
    """1.1.9 (P3-1): the one rule every count of a change asks"""

    def test_the_edges(self):
        for was, now_, want in (((True, 3699, 3700), (True, 3700, 3700), "stop"),       # at the line is done
                                ((True, 3700, 3700), (True, 3699, 3700), "start"),
                                ((True, 3700, 3700), (True, 3700, 3701), "start"),      # the line goes up over it
                                ((True, 100, 3700), (True, 200, 3700), "higher"),
                                ((True, 200, 3700), (True, 100, 3700), "lower"),
                                ((True, 200, 3700), (True, 200, 5200), "same"),         # open, and open still
                                ((True, 5000, 3700), (True, 4000, 3700), "lower"),
                                ((False, 200, 3700), (True, 200, 3700), "start"),       # upgrades turned on
                                ((True, 200, 3700), (False, 200, 3700), "stop"),
                                ((False, 200, 3700), (False, 100, 3700), "lower"),
                                ((True, 200, None), (True, 100, None), "lower")):       # a Keep copy has no line
            self.assertEqual(T.change_row(was, now_), want, (was, now_))

    def test_every_file_is_in_one_row(self):
        a, b, c = (True, 1, 5), (True, 9, 5), (True, 2, 5)
        self.assertEqual(T.change_effect([(a, b, 3), (b, a, 2), (a, c, 4), (a, a, 1)]),
                         {"start": 2, "stop": 3, "higher": 4, "lower": 0, "same": 1})

    def test_the_list_of_the_plan_is_wider_than_start(self):
        self.assertTrue(T.change_demotes(2500, 3700, 2000, 3700, [2200]))              # open before and after, under a rank
        self.assertEqual(T.change_row((True, 2500, 3700), (True, 2000, 3700)), "lower")
        self.assertFalse(T.change_demotes(2500, 3700, 2300, 3700, [2200]))
        self.assertTrue(T.change_demotes(2125, 3700, 2085, 3700, [2200], 100))         # to within one step of it
        self.assertFalse(T.change_demotes(3000, 3700, 3100, 5200, [2200]))             # open already, and higher


class DemotionSpeed(unittest.TestCase):
    """1.1.3 (O-02): the check prepares each library's formats once. Its lists and digests are exactly the ones the
    plain matcher (cf_matches) gives: the confirm the owner ticks and Apply's own second check both rest on them"""
    LIBS = ("radarr", "radarr-disney", "sonarr", "sonarr-cartoons")

    def setUp(self):
        self.model = T.Model(config_path=os.path.join(HERE, "fixtures", "instances.test.json"),
                             overlay_path=os.path.join(os.path.dirname(HERE), "config", "overlay.example.json"))
        with open(os.path.join(HERE, "fixtures.json")) as fh:
            self.fx = json.load(fh)

    def check(self, lib, old, new, d_scores=None, until=5200, up=(True, True), effect=False):
        """file_demotions over every fixture title of lib, from Builder result `old` to `new`; d_scores moves scores,
        until: the line after, up: Upgrades Allowed before and after"""
        app, R = self.model.inst(lib)["app"], new
        old_id = {k: i for i, k in enumerate(old["cfs"], 1)}
        new_id = {k: old_id.get(k, 1000 + i) for i, k in enumerate(new["cfs"])}

        def prof(r, ids, over=None, until=5200, up=True):
            sc = dict(r["scores"], **(over or {}))
            return {"id": 1, "name": "P", "upgradeAllowed": up, "minUpgradeFormatScore": 100,
                    "cutoffFormatScore": until, "formatItems": [{"format": i, "score": sc.get(k) or 0}
                                                               for k, i in ids.items()]}
        live = {"cfs": [dict(c, id=old_id[k]) for k, c in old["cfs"].items()], "profiles": [prof(old, old_id, up=up[0])],
                "items": [{"id": n, "qualityProfileId": 1} for n in range(len(self.fx[app]))]}
        after = [dict(c, id=new_id[k]) for k, c in new["cfs"].items()]
        files = []
        for n, case in enumerate(self.fx[app]):
            m = re.search(r"-([A-Za-z0-9]+)\Z", case["t"])
            files.append({"item": n, "title": f"Title {n}", "name": case["t"], "file": case["t"] + ".mkv",
                          "scene": bool(n % 2), "group": (case.get("ctx") or {}).get("group") or (m.group(1) if m else ""),
                          "size": (1 + n % 12) * 1024 ** 3, "res": (1080, 720, 2160)[n % 3],
                          "src": ("bluray", "webdl", "webrip", None)[n % 4]})
        return T.file_demotions(self.model, lib, app, live, after, [prof(new, new_id, d_scores, until, up[1])], {"moves": []}, R,
                                files, effect=effect)

    def both(self, *a, **k):
        """(the check as it is, the same with every format matched the plain way)"""
        fast = self.check(*a, **k)
        with mock.patch("arrtool.prepare_cfs", lambda cfs: [(c.get("name"), c) for c in cfs]), \
                mock.patch("arrtool._prepared_matches", T.cf_matches):
            slow = self.check(*a, **k)
        return fast, slow

    def test_same_lists_and_digests_as_the_plain_matcher(self):
        demoted = 0
        for lib in self.LIBS:
            if (self.model.inst(lib) or {}).get("mode") != "tiered":
                continue
            old = T.Builder(self.model, lib).build()
            # a plan that moves scores: every x265 rank 900 lower
            down = {k: v - 900 for k, v in old["scores"].items() if k.startswith("x265") and isinstance(v, int)}
            # a plan that changes formats: every second format's first condition is another title pattern
            new = copy.deepcopy(old)
            for i, c in enumerate(new["cfs"].values()):
                if i % 2 and c["specifications"]:
                    c["specifications"][0] = T.spec("moved", "ReleaseTitleSpecification", r"\bzzzneverzzz\b")
            for what, args in (("scores", (old, old, down)), ("formats", (old, new)), ("nothing", (old, old))):
                fast, slow = self.both(lib, *args)
                self.assertEqual(fast, slow, (lib, what))
                self.assertEqual(json.dumps(fast, sort_keys=True), json.dumps(slow, sort_keys=True))
                self.assertGreater(fast["files_checked"], 50)
                demoted += fast["demoted"]
                if what == "nothing":
                    self.assertEqual(fast["demoted"], 0)
        self.assertGreater(demoted, 20)              # demoting plans are among them

    def test_the_count_of_every_file_adds_up_and_leaves_the_list_as_it_is(self):
        """1.1.9 (P3-1): "effect" is beside the list, never in it: the same demoted files, causes, examples and digest"""
        old = T.Builder(self.model, "radarr").build()
        down = {k: v - 900 for k, v in old["scores"].items() if k.startswith("x265") and isinstance(v, int)}
        moved = {k: -v for k, v in down.items()}
        for what, kw, rows in (("nothing", {}, {"same"}), ("lower", {"d_scores": down}, {"start", "lower", "same"}),
                               ("line up", {"until": 6000}, {"start", "same"}), ("line down", {"until": 2000}, {"stop", "same"}),
                               ("other way", {"d_scores": moved}, {"start", "lower", "same"}),
                               ("on", {"up": (False, True)}, {"start", "same"}), ("off", {"up": (True, False)}, {"stop", "same"})):
            with self.subTest(what):
                plain, got = self.check("radarr", old, old, **kw), self.check("radarr", old, old, effect=True, **kw)
                e = got.pop("effect")
                self.assertEqual(got, plain)
                self.assertNotIn("effect", plain)
                self.assertEqual({k for k in T.CHANGE_ROWS if e[k]}, rows)
                self.assertEqual(sum(e[k] for k in T.CHANGE_ROWS), got["files_checked"])
                if e["start"] and kw.get("up") is None:
                    self.assertGreaterEqual(got["demoted"], e["start"])       # the list is never the shorter one
                self.assertEqual(got["demoted"] - e["again"], e["start"] if got["demoted"] else 0)

    def test_the_count_reads_no_more_formats_than_it_needs(self):
        """1.1.9: a file that can't be demoted is read only until it is sure on which side of its line it stands: the same
        counts as with its whole score, with far fewer formats tried. A lowered line made a plan take ten times as long"""
        old = T.Builder(self.model, "radarr").build()
        moved = {k: v + 900 for k, v in old["scores"].items() if k.startswith("x265") and isinstance(v, int)}
        whole = (lambda pts, ready, ctx, app, low, high: low <= sum(
            r[0] for r in pts[0] + pts[1] if r[1] and T.cf_matches(r[1], ctx, app)) < high)
        real, tried = T._prepared_matches, []
        for kw in ({"until": 2000}, {"until": 3700}, {"d_scores": moved}, {"d_scores": moved, "until": 4000},
                   {"until": 2000, "up": (True, False)}, {"until": 2000, "up": (False, False)}):
            with self.subTest(kw if "d_scores" not in kw else "higher"):
                with mock.patch("arrtool._demotion_between", whole):
                    want = self.check("radarr", old, old, effect=True, **kw)
                self.assertEqual(self.check("radarr", old, old, effect=True, **kw), want)
        with mock.patch("arrtool._prepared_matches", side_effect=lambda *a: (tried.append(1), real(*a))[1]):
            got = self.check("radarr", old, old, until=2000, effect=True)
        scored = sum(1 for v in old["scores"].values() if v)
        self.assertLess(len(tried), got["files_checked"] * scored / 2)

    def test_between_two_lines_is_the_whole_score_s_answer(self):
        """every mix of matching formats, blocks among them: the quick answer is the one the sum gives"""
        pts = [-10000, -20000, 5200, 3700, -2000, 9500, 100, -25]
        cfs = [{"id": i} for i in range(len(pts))]
        ready = {id(c): i for i, c in enumerate(cfs)}
        read = T._demotion_points(cfs, dict(enumerate(pts)))
        with mock.patch("arrtool._prepared_matches", lambda i, ctx, app: bool(ctx >> i & 1)):
            for mix in range(2 ** len(pts)):
                s = sum(x for i, x in enumerate(pts) if mix >> i & 1)
                for low, high in ((3200, 3700), (-5000, 100), (float("-inf"), 3700), (5200, 5200), (0, 9000)):
                    self.assertEqual(T._demotion_between(read, ready, mix, "radarr", low, high), low <= s < high, (mix, low))

    def test_the_formats_are_prepared_once_not_per_file(self):
        old = T.Builder(self.model, "radarr").build()
        down = {k: v - 900 for k, v in old["scores"].items() if k.startswith("x265") and isinstance(v, int)}
        with mock.patch("arrtool.cf_matches", side_effect=AssertionError("the slow matcher ran")), \
                mock.patch("arrtool.prepare_cfs", side_effect=T.prepare_cfs) as pc:
            self.assertGreater(self.check("radarr", old, old, down)["demoted"], 0)
        self.assertEqual(pc.call_count, 2)           # the live formats and the planned ones

    def test_a_pattern_that_does_not_compile_never_matches_joined_or_not(self):
        cf = {"id": 1, "name": "A", "specifications": [T.spec("a", "ReleaseTitleSpecification", r"foo)|(?:bar"),
                                                       T.spec("b", "ReleaseTitleSpecification", r"\bbaz\b")]}
        for t in ("foo", "bar", "baz", "other"):
            self.assertEqual("A" in T.evaluate(T.prepare_cfs([cf]), t, "radarr"),
                             T.cf_matches(cf, T._parse_ctx(t), "radarr"), t)


class DemotionSource(unittest.TestCase):
    """the check scores a stored file's source as the arr does: from its stored quality, not from its name"""
    WEB_DL = T.spec("WEB-DL", "SourceSpecification", 7)        # Radarr's WEBDL source
    WEBRIP = T.spec("WEBRip", "SourceSpecification", 8)

    def ctx(self, name, **row):
        return T._demotion_ctx(dict({"name": name, "file": name + ".mkv", "group": "GRP", "size": 4 * 1024 ** 3,
                                     "res": 1080}, **row))

    def test_a_webdl_file_with_a_webrip_scene_name_scores_as_webdl(self):
        c = self.ctx("Movie.2020.1080p.WEBRip.x265-GRP", src="webdl")
        self.assertEqual(c["source"], "webdl")
        self.assertTrue(T.spec_matches(self.WEB_DL, c, "radarr"))
        self.assertFalse(T.spec_matches(self.WEBRIP, c, "radarr"))

    def test_a_cut_off_name_takes_the_stored_source(self):
        self.assertEqual(self.ctx("Movie 2020 1080p x265-GRP", src="bluray")["source"], "bluray")
        self.assertEqual(self.ctx("Show S01E01 1080p x265-GRP", src="web")["source"], "webdl")      # Sonarr's name

    def test_a_tv_quality_is_not_bluray(self):
        self.assertEqual(self.ctx("Movie.2020.1080p.BluRay.x264-GRP", src="tv")["source"], "hdtv")

    def test_a_stored_remux_keeps_its_modifier(self):
        c = self.ctx("Show S01E01 1080p x264-GRP", src="blurayraw")
        self.assertEqual((c["source"], c["modifier"]), ("bluray", 5))

    def test_no_stored_source_keeps_the_name(self):
        self.assertEqual(self.ctx("Movie.2020.1080p.WEBRip.x265-GRP")["source"], "webrip")
        self.assertEqual(self.ctx("Movie.2020.1080p.WEBRip.x265-GRP", src="unknown")["source"], "webrip")
        self.assertEqual(self.ctx("Movie.2020.1080p.WEBRip.x265-GRP", src="dvd")["source"], "webrip")


if __name__ == "__main__":
    unittest.main()
