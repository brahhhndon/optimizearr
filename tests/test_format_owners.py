"""1.1.10: whose formats these are (arrtool_parts/owners.py). A plan renames, rewrites and deletes only what the record,
or a rule after it, proves ours; the owner's formats stay beside ours at 0; leaving Managed gives their scores back."""
import copy
import datetime
import glob
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402

NEW = {"LQ groups (block)": "LQ", "LQ titles (block)": "LQ (Release Title)", "Repack or proper": "Repack/Proper"}
THEIRS = {"HD Bluray Tier 01": 1800, "WEB Tier 01": 1700, "LQ": -10000, "Repack/Proper": 5, "Mine": 40}


def cf(name, group="Harbor"):
    return {"name": name, "includeCustomFormatWhenRenaming": False,
            "specifications": [T.spec(group, "ReleaseGroupSpecification", f"^({group})$")]}


class Case(RV.Base):
    LIB = "radarr"

    def run_cmd(self, fn, **kw):
        """each command an hour after the one before: two backups in one second would share a folder"""
        self.hours = getattr(self, "hours", 0) + 1
        real, ahead = T.now, datetime.timedelta(hours=self.hours)
        with mock.patch.object(T, "now", lambda: real() + ahead):
            return super().run_cmd(fn, **kw)

    def arr(self, scored, uhd=None):
        """one Radarr nothing was applied to: {format: score} in 1080p, and in a 4K profile nobody picked"""
        old = self.radarr
        cfs = [dict(cf(n), id=i) for i, n in enumerate(scored, 1)]
        base = {k: v for k, v in old.profiles[0].items() if k != "formatItems"}

        def prof(pid, name, sc):
            return dict(copy.deepcopy(base), id=pid, name=name, minFormatScore=0, cutoffFormatScore=10000,
                        formatItems=[{"format": c["id"], "name": c["name"], "score": sc.get(c["name"], 0)} for c in cfs])
        profs = [prof(1, "1080p", scored)]
        if uhd:
            profs.append(dict(prof(4, "Ultra-HD", uhd), items=[
                {"quality": {"id": 31, "name": "Remux-2160p", "resolution": 2160}, "items": [], "allowed": True}], cutoff=31))
        self.radarr = T.MemArr("radarr", cfs, profs, copy.deepcopy(old.qdefs), version="6.4.4")
        self.clients = {self.LIB: (self.radarr, "radarr", "6.4.4")}
        for f in glob.glob(os.path.join(self.model.state_dir, "library-setup*")):
            os.remove(f)

    def ops(self):
        return T.plan_instance(self.model, self.LIB, "radarr", T.read_live(self.radarr, "radarr"))[0]

    def settle(self, deletes=False):
        """plan and Apply until a plan is empty (the file marker makes a first setup two rounds) -> the plans' text"""
        text = ""
        for _ in range(4):
            path, plan, out = self.plan()
            text += out
            if "nothing to apply" in out:
                return text
            rc, res = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=deletes)
            self.assertEqual(rc, 0, res)
        self.fail("the plan never got empty: " + out[-1500:])

    def scores(self, pid=1):
        p = next(p for p in self.radarr.profiles if p["id"] == pid)
        return {fi["name"]: fi["score"] for fi in p["formatItems"]}

    def names(self):
        return {c["name"]: c["id"] for c in self.radarr.cfs}

    def path(self):
        return T.state_path(self.model, T.OWNERS_FILE)

    def record(self):
        with open(self.path()) as fh:
            return json.load(fh)["libraries"][self.LIB]

    def older(self, journals=True, backups=True):
        """the library and the state folder as an older version left them: the three old names, no record"""
        for c in self.radarr.cfs:
            c["name"] = NEW.get(c["name"], c["name"])
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                fi["name"] = NEW.get(fi["name"], fi["name"])
        os.remove(self.path())
        for f in glob.glob(os.path.join(self.model.state_dir, "pre-*", "*")):
            if not backups or (not journals and f.endswith("journal.jsonl")):
                os.remove(f)
                continue
            with open(f) as fh:
                s = fh.read()
            for a, b in NEW.items():
                s = s.replace(json.dumps(a), json.dumps(b))
            with open(f, "w") as fh:
                fh.write(s)
        self.model.__dict__.pop("_owners_history", None)

    def leave(self, **how):
        inst = self.model.c["instances"][self.LIB]
        for k in ("score_profiles", "keep_formats", "ladder"):
            how.setdefault(k, inst.get(k))
        self.model.c["instances"][self.LIB] = {k: v for k, v in dict(
            {k: inst[k] for k in ("app", "url", "api_key_env") if k in inst}, **how).items() if v is not None}


class Record(Case):
    def test_an_empty_library_every_format_is_made(self):
        self.arr({})
        self.radarr.profiles[0]["formatItems"] = []
        self.model.c["instances"][self.LIB]["score_profiles"] = ["1080p"]
        self.settle()
        r = self.record()
        self.assertEqual({v["origin"] for v in r["formats"].values()}, {"made"})
        self.assertEqual({n: v["id"] for n, v in r["formats"].items()}, self.names())
        self.assertEqual(r["profiles"], {str(p["id"]): p["name"] for p in self.radarr.profiles})
        self.assertEqual(set(r), {"profiles", "formats", "beside", "rescored", "left"})
        with open(self.path()) as fh:
            self.assertNotIn("Fast Five", fh.read())

    def test_an_older_install_is_worked_out_and_only_three_are_renamed(self):
        for kw in ({}, {"journals": False}, {"backups": False}):
            with self.subTest(**kw):
                self.tearDown()                          # setUp puts its fake connect in place again
                self.setUp()
                self.arr({"Mine": 40})
                self.settle()
                was, ids = self.scores(), self.names()
                self.older(**kw)
                if kw:                                  # neither: the owner says so once
                    self.model.c["instances"][self.LIB]["claim_formats"] = sorted(NEW.values()) if "backups" in kw else []
                ops = self.ops()
                self.assertEqual(sorted((u["old_name"], u["body"]["name"]) for u in ops["cf_update"]),
                                 sorted((b, a) for a, b in NEW.items()))
                self.assertEqual((ops["cf_create"], ops["cf_delete"], ops["profile_update"]), ([], [], []))
                self.assertIn("RENAMED, ours, same scores:", T.describe(ops))
                self.settle()
                self.assertEqual((self.scores(), self.names()), (was, ids))
                self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)

    def test_older_with_no_proof_and_no_claim_goes_beside(self):
        self.arr({"Mine": 40})
        self.settle()
        self.older(backups=False)
        os.remove(T.state_path(self.model, "library-setup.json"))
        ops = self.ops()
        self.assertNotIn("unproven", ops)                       # the rest has our own conditions
        self.assertEqual(ops["cf_update"], [])
        self.assertTrue(set(NEW) <= {b["name"] for b in ops["cf_create"]})
        self.settle()
        self.assertEqual([self.scores()[n] for n in NEW.values()], [0, 0, 0])

    def test_an_apply_cut_off_after_some_writes_loses_nothing(self):
        self.arr(dict(THEIRS))
        send, n = T.MemArr.post, ["over"]

        def cut(mem, p, body):
            n.append(p)
            if len(n) > 12 and n[0] != "over":
                raise RuntimeError("HTTP 500")
            return send(mem, p, body)
        with mock.patch.object(T.MemArr, "post", cut):           # the fake keeps the one it has at its first connect
            path, _, _ = self.plan()
            self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)      # round 1 makes the file marker alone
            path, _, _ = self.plan()
            n.clear()
        rc, res = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 1, res + str(n))
        n.insert(0, "over")
        made = set(self.names()) - set(THEIRS)
        self.assertEqual(len(made), 13)
        self.assertEqual({k for k, v in self.record()["formats"].items() if v["origin"] == "made"}, made)
        os.remove(self.path())                                   # and the journal alone proves the same
        own = T.format_owners(self.model, self.LIB, T.Builder(self.model, self.LIB).build(),
                              T.read_live(self.radarr, "radarr"))
        self.assertEqual({r["name"] for r in own["rows"].values()}, made)
        self.settle()
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)

    def test_a_shared_name_changed_since_is_let_go_for_good(self):
        self.arr({"Mine": 40})
        self.settle()
        self.older()
        lq = next(c for c in self.radarr.cfs if c["name"] == "LQ")
        lq["specifications"] = cf("LQ")["specifications"]
        ops = self.ops()
        self.assertNotIn("LQ", [u["old_name"] for u in ops["cf_update"]])
        self.assertIn("LQ groups (block)", [b["name"] for b in ops["cf_create"]])
        self.assertEqual(ops["whose"]["zero"][0]["name"], "LQ")
        self.settle()
        self.assertEqual((self.scores()["LQ"], self.scores()["LQ groups (block)"]), (0, -10000))
        self.assertEqual(lq["specifications"], cf("LQ")["specifications"])
        self.assertNotIn("LQ", self.record()["formats"])

    def test_our_lists_changing_in_an_update_lets_nothing_go(self):
        self.arr({"Mine": 40})
        self.settle()
        self.older()
        self.model.d["lq_groups"] = list(self.model.d["lq_groups"]) + ["MadeUpHarbor"]
        ops = self.ops()
        self.assertIn(("LQ", "LQ groups (block)"), [(u["old_name"], u["body"]["name"]) for u in ops["cf_update"]])
        self.assertEqual(ops["cf_create"], [])

    def test_our_name_with_other_conditions_and_no_proof_plans_nothing(self):
        self.arr({"x265 Prof": 3000, "Mine": 40})
        before = copy.deepcopy((self.radarr.cfs, self.radarr.profiles))
        path, plan, out = self.plan()
        self.assertEqual(plan["instances"][self.LIB]["ops"]["unproven"]["names"], ["x265 Prof"])
        self.assertIn("radarr: nothing planned. 'x265 Prof' has the name of one of our formats, but nothing shows we made "
                      "it and its conditions differ. If it is Optimizearr's: press These are Optimizearr's on Changes to "
                      "apply (or name it in the library's claim_formats). If another tool or you made it: rename it in "
                      "Radarr, then run plan again", out)
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual((self.radarr.writes, (self.radarr.cfs, self.radarr.profiles)), ([], before))
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 1)
        self.model.c["instances"][self.LIB]["claim_formats"] = ["x265 Prof"]
        mine = self.names()["x265 Prof"]
        self.settle()
        got = next(c for c in self.radarr.cfs if c["name"] == "x265 Prof")
        self.assertEqual((got["id"], T.norm(got)), (mine, T.norm(dict(got, **T.Builder(
            self.model, self.LIB).build()["cfs"]["x265 Prof"]))))

    def test_one_library_without_proof_does_not_stop_the_others(self):
        sonarr = self.clients["sonarr"]
        self.arr({"x265 Prof": 3000})
        self.clients["sonarr"] = sonarr
        T.setup_done_mark(self.model, ["sonarr"])
        path, plan, out = self.plan()
        rc, res = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(self.radarr.writes, [])
        self.assertTrue(sonarr[0].writes, res)

    def test_a_damaged_record_plans_nothing(self):
        self.arr(dict(THEIRS))
        self.settle()
        good = self.record()
        for bad in ("{", "[]", '{"schema": 2, "libraries": {}}', '{"schema": 1, "libraries": {"radarr": {"formats": []}}}',
                    '{"schema": 1, "libraries": {"radarr": {"beside": {"LQ": {"id": 1, "scores": {}, "ours": 3}}}}}'):
            with self.subTest(bad=bad):
                with open(self.path(), "w") as fh:
                    fh.write(bad)
                ops = self.ops()
                self.assertTrue(ops["unproven"]["broken"])
                self.assertIn("The record of whose formats these are", T.describe(ops))
        I.wjson(self.path(), {"schema": 1, "libraries": {self.LIB: good}})
        self.assertNotIn("unproven", self.ops())

    def test_restore_puts_the_record_back(self):
        self.arr(dict(THEIRS))
        self.settle()
        before, rec = self.scores(), self.record()
        self.model.c["instances"][self.LIB]["zero_formats"] = ["Mine"]
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        dirs = sorted(glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")), key=os.path.basename)
        rc, out = self.run_cmd(T.cmd_restore, dir=dirs[-1], apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.scores(), before)
        now = self.record()
        self.assertEqual({k: v["id"] for k, v in now["formats"].items()}, {k: v["id"] for k, v in rec["formats"].items()})
        self.assertEqual((now["beside"], now["rescored"]), (rec["beside"], rec["rescored"]))
        del self.model.c["instances"][self.LIB]["zero_formats"]
        self.assertIn("nothing to apply", self.plan()[2])
        # the first backup is from before the record: what was the owner's is the owner's again
        rc, out = self.run_cmd(T.cmd_restore, dir=dirs[0], apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual({n: s for n, s in self.scores().items() if s}, THEIRS)
        ops = self.ops()
        self.assertEqual((ops.get("unproven"), ops["cf_update"], ops["cf_delete"]), (None, [], []))


class Beside(Case):
    def test_theirs_stay_as_they_are_and_score_0(self):
        self.arr(dict(THEIRS), uhd={"WEB Tier 01": 1700, "LQ": -10000})
        self.model.c["instances"][self.LIB]["score_profiles"] = ["1080p"]
        theirs = copy.deepcopy(self.radarr.cfs)
        text = self.settle()
        now = {c["name"]: c for c in self.radarr.cfs}
        for c in theirs:
            self.assertEqual(now[c["name"]], c)
        sc = self.scores()
        self.assertEqual({n: sc[n] for n in THEIRS}, {"HD Bluray Tier 01": 0, "WEB Tier 01": 0, "LQ": 0,
                                                      "Repack/Proper": 0, "Mine": 40})
        self.assertEqual({n: s for n, s in self.scores(4).items() if s}, {"WEB Tier 01": 1700, "LQ": -10000})
        self.assertEqual(self.record()["beside"]["WEB Tier 01"]["scores"], {"1": 1700})
        for words in ("WHOSE FORMATS: ours ", "SET TO 0 in '1080p', because ours do the same job",
                      "If another tool (Recyclarr, Configarr, Profilarr, Notifiarr) scores '1080p' too",
                      "Recyclarr's reset_unmatched_scores", "Not touched: 'Ultra-HD' keeps every score it has"):
            self.assertIn(words, text)
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)

    def test_scored_again_by_another_tool_is_said(self):
        self.arr(dict(THEIRS))
        self.settle()
        next(fi for fi in self.radarr.profiles[0]["formatItems"] if fi["name"] == "WEB Tier 01")["score"] = 1700
        self.assertIn("!! SCORED AGAIN since the last Apply: 'WEB Tier 01'", T.describe(self.ops()))
        self.settle()
        self.assertEqual(self.scores()["WEB Tier 01"], 0)

    def test_delete_unmanaged_never_deletes_one_beside_ours(self):
        self.arr(dict(THEIRS, Old=0))
        self.model.c["decisions"] = dict(self.model.c.get("decisions") or {}, delete_unmanaged_formats=True)
        self.settle(deletes=True)
        self.assertTrue({"HD Bluray Tier 01", "WEB Tier 01", "LQ", "Repack/Proper", "Mine"} <= set(self.names()))

    def test_keep_and_zero_do_what_they_say(self):
        self.arr(dict(THEIRS))
        self.model.c["instances"][self.LIB].update(keep_formats=["WEB Tier 01"], zero_formats=["Mine"])
        self.settle()
        self.assertEqual((self.scores()["WEB Tier 01"], self.scores()["Mine"], self.scores()["LQ"]), (1700, 0, 0))

    def test_a_copy_of_a_shared_name_in_a_4k_profile_stays(self):
        """ours, but the owner's 4K profile scores it: it is let go, and ours is made beside it"""
        self.arr({"Mine": 40}, uhd={"Mine": 40})
        self.model.c["instances"][self.LIB]["score_profiles"] = ["1080p"]
        self.settle()
        self.older()
        next(fi for fi in self.radarr.profiles[1]["formatItems"] if fi["name"] == "LQ")["score"] = -10000
        self.settle()
        self.assertEqual((self.scores(4)["LQ"], self.scores()["LQ"], self.scores()["LQ groups (block)"]), (-10000, 0, -10000))


class Leave(Case):
    def test_language_guards_only_gives_every_score_back(self):
        self.arr(dict(THEIRS, **{"Criterion Collection": 7}), uhd={"WEB Tier 01": 1700})
        self.model.c["instances"][self.LIB]["score_profiles"] = ["1080p"]
        self.settle()
        self.assertNotEqual(self.scores()["Criterion Collection"], 7)
        prof = self.radarr.profiles[0]
        low, until = prof["minFormatScore"], prof["cutoffFormatScore"]
        self.leave(mode="addon")
        text = self.settle()
        guards = set(T.Builder(self.model, self.LIB).build()["cfs"])
        self.assertEqual({n: s for n, s in self.scores().items() if s and n not in guards},
                         dict(THEIRS, **{"Criterion Collection": 7}))
        self.assertEqual(self.scores(4)["WEB Tier 01"], 1700)
        for words in ("LEAVING MANAGED", "of ours -> 0 in '1080p'", "back in '1080p', as before Managed:",
                      f"STAY AS THEY ARE in '1080p': minimum score {low}, until score {until}"):
            self.assertIn(words, text)
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)
        # done once: a score the owner sets on one of ours later is theirs to set
        next(fi for fi in prof["formatItems"] if fi["name"] == "x265 Prof")["score"] = 100
        self.assertIn("nothing to apply", self.plan()[2])

    def test_a_feature_switched_off_stops_scoring(self):
        self.arr({"Mine": 40})
        inst = self.model.c["instances"][self.LIB]
        inst["features"] = dict(inst.get("features") or {}, codec_rules=True)
        on = set(T.Builder(self.model, self.LIB).build()["cfs"])
        self.settle()
        inst["features"]["codec_rules"] = False
        off = on - set(T.Builder(self.model, self.LIB).build()["cfs"])
        self.assertTrue(off)
        self.assertTrue(any(self.scores()[n] for n in off))
        self.assertIn("SWITCHED OFF", self.settle())
        self.assertEqual({self.scores()[n] for n in off}, {0})

    def test_read_only_writes_nothing_and_says_what_stays(self):
        self.arr(dict(THEIRS))
        self.settle()
        n = len(self.radarr.writes)
        self.leave(mode="protect")
        _, _, out = self.plan()
        self.assertRegex(out, r"\d+ scores of ours stay in '1080p': Read only writes nothing\. To take them back, and give "
                              "yours back, first set this library to Language guards only and press Apply, then set Read only")
        self.assertEqual(len(self.radarr.writes), n)

    def test_a_library_with_an_efficient_copy_can_leave(self):
        self.clients = {"sonarr": self.clients["sonarr"]}
        self.radarr, self.LIB = self.sonarr, "sonarr"
        for _ in range(3):
            path, _, out = self.plan()
            if "nothing to apply" in out:
                break
            self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)[0], 0)
        self.assertTrue(self.scores(2)["x265 Prof"])
        self.leave(mode="addon")
        self.assertIn("LEAVING MANAGED", self.settle())
        for pid in (1, 2):
            self.assertEqual({n for n, s in self.scores(pid).items() if s and (n.startswith("x26") or n in NEW)}, set())
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)

    def test_restore_after_leaving(self):
        self.arr(dict(THEIRS))
        self.settle()
        managed = self.scores()
        self.leave(mode="addon")
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.assertNotEqual(self.scores(), managed)
        last = max(glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")), key=os.path.basename)
        rc, out = self.run_cmd(T.cmd_restore, dir=last, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.scores(), managed)
        self.assertIn("LEAVING MANAGED", self.plan()[2])


class DriftGuard(Case):
    """the score-drift guard leaves out exactly the points an Apply took away by setting a format to 0"""
    GRAB, LATER = "2020-01-01T10:00:00Z", "2099-01-01T10:00:00Z"

    def held(self, grab, now_, formats, at=None):
        f = {"id": 5, "dateAdded": at or self.GRAB, "customFormatScore": now_, "customFormats": [{"name": n} for n in formats]}
        p = [T._iso_ts(at or self.GRAB), grab, "rss", None, None, None]
        return T.drift_score(p, f, None, "1080p", T.rescored_reader(self.model, self.LIB)) is not None

    def test_set_to_0_beside_ours(self):
        self.arr(dict(THEIRS))
        self.settle()
        on = ["WEB Tier 01", "x264 Tier 1"]
        self.assertFalse(self.held(3700, 2000, on))                             # 1,700 of it was theirs
        self.assertTrue(self.held(3700, 2000 - T.DRIFT_STEP - 1, on))           # any other drop still counts
        self.assertTrue(self.held(3700, 0, []))                                 # the file lost its group
        self.assertTrue(self.held(3700, 2000, on, at=self.LATER))               # grabbed after the Apply
        self.assertTrue(self.held(3700, 2000, ["x264 Tier 1"]))

    def test_after_leaving_managed(self):
        self.arr(dict(THEIRS))
        self.settle()
        was = self.scores()["x265 Prof"]
        self.leave(mode="addon")
        self.settle()
        self.assertFalse(self.held(was, 0, ["x265 Prof"]))
        self.assertTrue(self.held(was, 0, []))

    def test_a_damaged_record_leaves_the_guard_as_it_was(self):
        self.arr(dict(THEIRS))
        self.settle()
        with open(self.path(), "w") as fh:
            fh.write("{")
        self.assertTrue(self.held(3700, 2000, ["WEB Tier 01"]))


if __name__ == "__main__":
    unittest.main()
