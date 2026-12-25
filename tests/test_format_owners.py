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
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_format_choices_clear as FC  # noqa: E402
import test_integration as I  # noqa: E402
from test_ux_changes_settings import changes_cs  # noqa: E402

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
            if not backups or (not journals and f.endswith("journal.jsonl")) or f.endswith(T.OWNERS_AFTER):
                os.remove(f)
                continue
            with open(f) as fh:
                s = fh.read()
            if f.endswith(self.LIB + ".json"):                     # an older version kept no record in its backups
                s = json.dumps({k: v for k, v in json.loads(s).items() if k != "format_owners"})
            for a, b in NEW.items():
                s = s.replace(json.dumps(a), json.dumps(b))
            with open(f, "w") as fh:
                fh.write(s)
        self.model.__dict__.pop("_owners_history", None)

    def forget(self, kept=True):
        """the record is gone (removed by hand); kept: the copies beside the backups are still there"""
        os.remove(self.path())
        for f in [] if kept else glob.glob(os.path.join(self.model.state_dir, "pre-*", T.OWNERS_AFTER)):
            os.remove(f)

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
        self.forget(kept=False)                                  # and the journal alone proves the same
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

    def test_a_broken_condition_of_theirs_is_only_said(self):
        self.arr({"HD Bluray Tier 01": 1800})
        c = self.radarr.cfs[0]
        c["specifications"] = [T.spec("Words", "ReleaseTitleSpecification", r"\[GRP\]")]
        was = copy.deepcopy(c)
        ops = self.ops()
        self.assertNotIn(c["id"], [o["id"] for o in ops["cf_update"]])
        self.assertEqual(len([n for n in ops["notes"] if n.startswith("!! 'HD Bluray Tier 01' has a condition that")]), 1)
        self.settle()
        self.assertEqual(next(x for x in self.radarr.cfs if x["id"] == was["id"]), was)

    def test_the_record_is_kept_before_the_first_write(self):
        self.arr(THEIRS)
        kept, sends = [], {k: getattr(T.MemArr, k) for k in ("post", "put")}

        def seen(kind):
            def send(mem, p, body):
                if on and mem is self.radarr and not kept:              # never the plan's own try-out copy
                    kept.append(self.record() if os.path.exists(self.path()) else {})
                return sends[kind](mem, p, body)
            return send
        on = []
        with mock.patch.object(T.MemArr, "post", seen("post")), mock.patch.object(T.MemArr, "put", seen("put")):
            for _ in range(4):                       # the first Apply that has a score of theirs to put to 0
                path, plan, _out = self.plan()
                on[:] = [1] if plan["instances"][self.LIB]["ops"]["owned"]["was"] else []
                self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
                if kept:
                    break
        self.assertEqual({n: list(b["scores"].values()) for n, b in kept[0].get("beside", {}).items()},
                         {n: [v] for n, v in THEIRS.items() if n != "Mine"})       # Mine isn't in the way of ours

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


    def dirs(self):
        return sorted(glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")), key=os.path.basename)

    def test_a_restore_that_fails_first_keeps_the_record(self):
        """1.1.10 review 2: nothing was written, so what the owner's scores were is still known"""
        self.arr(dict(THEIRS))
        self.settle()
        was = self.record()
        with mock.patch.object(T, "restore_instance", side_effect=RuntimeError("HTTP 503")):
            rc, _out = self.run_cmd(T.cmd_restore, dir=self.dirs()[-1], apply=True, understood=True)
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.record(), was)
        self.leave(mode="addon")
        self.settle()
        self.assertEqual({n: self.scores()[n] for n in THEIRS}, THEIRS)

    def test_a_damaged_record_does_not_stop_a_restore(self):
        """1.1.10 review 4: Restore is the way out"""
        self.arr(dict(THEIRS))
        self.settle()
        was = self.record()
        self.model.c["instances"][self.LIB]["zero_formats"] = ["Mine"]
        self.settle()                                            # the last backup is of the library settled
        with open(self.path(), "w") as fh:
            fh.write("{")
        rc, out = self.run_cmd(T.cmd_restore, dir=self.dirs()[-1], apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("the record of whose formats these are can't be used", out)
        self.assertEqual(len(glob.glob(self.path() + ".bad-*")), 1)
        self.assertEqual({n: b["scores"] for n, b in self.record()["beside"].items()},
                         {n: b["scores"] for n, b in was["beside"].items()})

    def test_a_removed_record_comes_back_from_the_backups(self):
        """1.1.10 review 5: our own words say to remove a damaged one"""
        self.arr(dict(THEIRS))
        self.settle()
        was = self.record()
        self.forget()
        own = T.format_owners(self.model, self.LIB, T.Builder(self.model, self.LIB).build(), T.read_live(self.radarr, "radarr"))
        self.assertEqual(own["block"], was)
        self.leave(mode="addon")
        self.settle()
        self.assertEqual({n: self.scores()[n] for n in THEIRS}, THEIRS)
        self.assertIn("An old score of yours that no backup holds stays at 0",
                      T.unproven_words("radarr", {"unproven": {"names": [], "broken": "x"}}))

    def test_a_backup_with_the_record_alone_is_enough(self):
        self.arr(dict(THEIRS))
        self.settle()
        self.model.c["instances"][self.LIB]["zero_formats"] = ["Mine"]
        self.settle()                                            # its backup holds the record of the Apply before
        self.forget(kept=False)
        self.model.c["instances"][self.LIB].pop("zero_formats")
        self.leave(mode="addon")
        self.settle()
        self.assertEqual({n: self.scores()[n] for n in THEIRS if n != "Mine"}, {n: s for n, s in THEIRS.items() if n != "Mine"})


class Ask(Case):
    """1.1.10 review 3: LQ, LQ (Release Title), Repack/Proper with nothing that proves them: the plan asks"""
    def old(self):
        self.arr({"Mine": 40})
        self.settle()
        self.older(backups=False)

    def test_asked_while_ours_is_not_there_and_a_claim_renames(self):
        self.old()
        ops = self.ops()
        self.assertEqual(ops["whose"]["ask"], sorted(NEW.values()))
        self.assertIn("press These are Optimizearr's on Changes before you apply: then they are renamed", T.describe(ops))
        self.model.c["instances"][self.LIB]["claim_formats"] = sorted(NEW.values())
        ops = self.ops()
        self.assertEqual((ops["whose"]["ask"], len(ops["cf_update"]), ops["cf_create"]), ([], 3, []))

    def test_not_asked_once_ours_stands_beside_and_a_late_claim_says_so(self):
        self.old()
        self.settle()
        self.assertEqual(self.ops()["whose"]["ask"], [])
        self.model.c["instances"][self.LIB]["claim_formats"] = ["LQ"]
        ops = self.ops()
        self.assertEqual(ops["cf_update"], [])
        self.assertTrue([n for n in ops["notes"] if n.startswith("'LQ' was said to be Optimizearr's, but 'LQ groups (block)'")])

    def test_not_asked_in_a_library_no_apply_finished(self):
        self.arr(dict(THEIRS))
        self.assertEqual(self.ops()["whose"]["ask"], [])

    def test_a_kept_score_comes_back(self):
        """1.1.10 review 10: Keep it scored as it is, after an Apply put it to 0; once, then it is the owner's to set"""
        self.arr(dict(THEIRS))
        self.settle()
        self.model.c["instances"][self.LIB]["keep_formats"] = ["WEB Tier 01"]
        text = self.settle()
        self.assertIn("YOUR SCORES BACK", text)
        self.assertNotIn("SWITCHED OFF", text)
        self.assertEqual((self.scores()["WEB Tier 01"], self.scores()["LQ"]), (1700, 0))
        next(fi for fi in self.radarr.profiles[0]["formatItems"] if fi["name"] == "WEB Tier 01")["score"] = 0
        self.assertIn("nothing to apply", self.plan()[2])

    def test_the_audit_says_a_library_waits(self):
        """1.1.10 review 13"""
        self.arr({"x265 Prof": 3000})
        _rc, _out = self.run_cmd(T.cmd_audit)
        texts = []
        for f in glob.glob(os.path.join(self.model.state_dir, "**", "*.md"), recursive=True):
            with open(f) as fh:
                texts.append(fh.read())
        self.assertIn("- drift: not known: radarr: nothing planned", "".join(texts) + _out)
        self.assertNotIn("- drift: 0", "".join(texts) + _out)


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

    def ours_left(self):
        guards = set(T.Builder(self.model, self.LIB).build()["cfs"])
        return {n for n, s in self.scores().items() if s and n not in guards and n != "Mine"}

    def test_right_after_the_update_with_no_record(self):
        """1.1.10 review 1: an older version's library that leaves Managed before any 1.1.10 Apply"""
        for kw in ({}, {"journals": False}, {"backups": False}):
            with self.subTest(**kw):
                self.tearDown()
                self.setUp()
                self.arr({"Mine": 40})
                self.settle()
                self.older(**kw)
                self.leave(mode="addon")
                self.assertIn("LEAVING MANAGED", self.settle())
                self.assertEqual((self.ours_left(), self.scores()["Mine"]), (set(), 40))

    def test_a_profile_copied_by_hand_is_named(self):
        """1.1.10 review, suspected: the record doesn't list it, so it is left alone, and the plan says so"""
        self.arr(dict(THEIRS))
        self.settle()
        self.radarr.profiles.append(dict(copy.deepcopy(self.radarr.profiles[0]), id=9, name="Copy"))
        was = self.scores(9)
        self.leave(mode="addon")
        self.assertRegex(self.settle(), r"'Copy' keeps \d+ scores of ours: no Apply wrote that profile")
        guards = set(T.Builder(self.model, self.LIB).build()["cfs"])       # those score every profile, as always
        self.assertEqual({n: x for n, x in self.scores(9).items() if n not in guards},
                         {n: x for n, x in was.items() if n not in guards})

    def test_no_record_and_a_list_that_changed_since(self):
        self.arr({"Mine": 40})
        self.settle()
        self.older(backups=False)
        lq = next(c for c in self.radarr.cfs if c["name"] == "LQ")
        lq["specifications"] = cf("LQ")["specifications"]
        self.leave(mode="addon")
        ops = self.ops()
        self.assertEqual(ops["whose"]["ask"], ["LQ"])
        self.assertIn("then it goes to 0", T.describe(ops))
        self.assertNotIn("LQ", [n for _p, v in ops["whose"]["own"] for n in v])
        self.model.c["instances"][self.LIB]["claim_formats"] = ["LQ"]
        self.settle()
        self.assertEqual(self.ours_left(), set())

    def test_no_record_and_nothing_like_ours_waits_for_an_answer(self):
        self.arr({"x265 Prof": 3000, "Mine": 40})
        self.leave(mode="addon")
        self.assertNotIn("unproven", self.ops())                 # no Apply on record: it never was ours to ask about
        T.setup_done_mark(self.model, [self.LIB])
        self.assertEqual(self.ops()["unproven"]["names"], ["x265 Prof"])
        self.model.c["instances"][self.LIB]["claim_formats"] = ["x265 Prof"]
        self.settle()
        self.assertEqual((self.scores()["x265 Prof"], self.scores()["Mine"]), (0, 40))

    def test_lq_with_our_conditions_alone_is_no_proof(self):
        """1.1.10 recheck N3: copied from a Managed library into one that never was"""
        self.arr({"LQ": -10000, "Mine": 40})
        want = T.managed_builds(self.model, "radarr")["LQ groups (block)"][0]
        self.radarr.cfs[0].update(specifications=copy.deepcopy(T.Builder(
            self.model, self.LIB).build()["cfs"]["LQ groups (block)"]["specifications"]))
        self.assertEqual(T.norm(dict(self.radarr.cfs[0], name="LQ groups (block)")), want)
        self.leave(mode="addon")
        ops = self.ops()
        self.assertEqual((ops["whose"]["own"], ops["whose"]["ask"]), ([], []))
        self.settle()
        self.assertEqual(self.scores()["LQ"], -10000)

    def test_the_record_and_every_copy_gone_is_said(self):
        """1.1.10 recheck N4"""
        words = "the record of your own scores is gone, and so is every copy of it"
        self.arr(dict(THEIRS))
        self.settle()
        inst = copy.deepcopy(self.model.c["instances"][self.LIB])
        self.leave(mode="addon")
        self.assertNotIn(words, T.describe(self.ops()))
        self.model.c["instances"][self.LIB] = inst
        self.forget(kept=False)
        for f in glob.glob(os.path.join(self.model.state_dir, "pre-*", self.LIB + ".json")):
            with open(f) as fh:
                snap = json.load(fh)
            snap.pop("format_owners", None)
            I.wjson(f, snap)
        self.leave(mode="addon")
        self.assertIn(words, T.describe(self.ops()))

    def test_a_claim_too_late_is_said_on_leaving(self):
        self.arr(dict(THEIRS))
        self.settle()
        self.leave(mode="addon", claim_formats=["LQ"])
        self.assertIn("'LQ' was said to be Optimizearr's, but the record has it as yours: its score comes back",
                      T.describe(self.ops()))

    def test_no_record_never_touches_a_4k_profile_nobody_picked(self):
        self.arr({"Mine": 40}, uhd={"Mine": 40})
        self.model.c["instances"][self.LIB]["score_profiles"] = ["1080p"]
        self.settle()
        next(fi for fi in self.radarr.profiles[1]["formatItems"] if fi["name"] == "x265 Prof")["score"] = 3000
        self.older(backups=False)
        self.leave(mode="addon")
        self.settle()
        self.assertEqual((self.ours_left(), self.scores(4)["x265 Prof"]), (set(), 3000))

    def test_a_pack_switched_off_gives_a_score_back(self):
        """1.1.10 review 8"""
        name = next(f["name"] for f in self.model.d["packs"]["anime"]["formats"] if f["name"].startswith("Anime BD Tier 01"))
        self.arr({name: 77, "Mine": 40})
        self.leave(mode="addon", pack="anime", score_profiles=["1080p"])
        self.settle()
        self.assertNotEqual(self.scores()[name], 77)
        self.leave(mode="addon", score_profiles=["1080p"])
        text = self.settle()
        self.assertEqual((self.scores()[name], self.scores()["Mine"]), (77, 40))
        self.assertIn("THE PACK IS OFF", text)
        self.assertNotIn("LEAVING MANAGED", text)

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

    def test_a_profile_renamed_since(self):
        """1.1.10 review 12: matched by its number"""
        self.arr(dict(THEIRS))
        self.settle()
        f = {"id": 5, "dateAdded": self.GRAB, "customFormatScore": 2000, "customFormats": [{"name": "WEB Tier 01"}]}
        p = [T._iso_ts(self.GRAB), 3700, "rss", None, None, None]
        for profs, name, kw in (([{"id": 1, "name": "HD"}], "HD", {}), ((), "HD", {"pid": 1})):
            points = T.rescored_reader(self.model, self.LIB, profs)
            self.assertEqual(points(f, p, name, **kw), 1700)
        self.assertEqual(T.rescored_reader(self.model, self.LIB, [{"id": 2, "name": "HD"}])(f, p, "HD"), 0)

    def test_a_damaged_record_leaves_the_guard_as_it_was(self):
        self.arr(dict(THEIRS))
        self.settle()
        with open(self.path(), "w") as fh:
            fh.write("{")
        self.assertTrue(self.held(3700, 2000, ["WEB Tier 01"]))


class Page(Case):
    """Changes and the setup wizard's map say it from the plan's own facts"""
    def pd(self):
        path, plan, _ = self.plan()
        svc = S.Service.__new__(S.Service)
        svc.plan_result, svc.simulate = {"file": path, "rc": 0}, lambda: {}
        return svc.plan_details()

    def page(self, pd, edits=()):
        return FC.page(list(edits), pd=pd)

    def test_what_goes_to_0_is_named_with_its_button(self):
        self.arr(dict(THEIRS))
        self.settle()
        next(fi for fi in self.radarr.profiles[0]["formatItems"] if fi["name"] == "WEB Tier 01")["score"] = 1700
        pd = self.pd()
        h = self.page(pd)
        sec = h[h.index("id=whose>"):].split("</section>")[0]
        for words in ("1 format of yours goes to 0 beside ours", "are yours and stay as they are", "<b>WEB Tier 01</b>",
                      "Same job as Optimizearr's x264 Tier 1.", "Scored again since the last Apply:</b> WEB Tier 01",
                      "Leaving Managed puts your scores back", "reset_unmatched_scores", ">Keep it scored as it is</button>"):
            self.assertIn(words, sec)
        keep = {"kind": "fmtkeep", "instance": self.LIB, "key": "WEB Tier 01", "choice": "keep"}
        self.assertIn("Staged: keep it scored as it is", self.page(pd, [keep]))

    def test_leaving_managed(self):
        self.arr(dict(THEIRS))
        self.settle()
        self.leave(mode="addon")
        h = S.whose_html(self.pd())
        for words in ("<h4>Leaving Managed</h4>", "of Optimizearr&#x27;s go to 0 in 1080p" if "&#x27;s go" in h else
                      "of Optimizearr's go to 0 in 1080p", "Back in 1080p, as before Managed: ", "WEB Tier 01 1,700",
                      "minimum score ", "<a href='/backups'>Undo an apply</a>"):
            self.assertIn(words, h)

    def test_the_refusal_word_for_word_and_its_one_button(self):
        self.arr({"x265 Prof": 3000})
        pd = self.pd()
        h = self.page(pd)
        self.assertIn(T.html_escape(T.unproven_words(self.LIB, pd["libraries"][0], False)) if hasattr(T, "html_escape") else
                      S._e(T.unproven_words(self.LIB, pd["libraries"][0], False)), h)
        self.assertEqual(h.count(S._e("These are Optimizearr's") + "</button>"), 1)
        self.assertIn(S.UNPROVEN_WAITS, h)
        self.assertNotIn(S.NOTHING_TO_APPLY, h)
        claim = {"kind": "fmtkeep", "instance": self.LIB, "key": "x265 Prof", "choice": "claim"}
        self.assertIn("Run plan again to go on", self.page(pd, [claim]))

    def test_a_broken_record_has_no_button(self):
        self.arr({})
        with open(self.path(), "w") as fh:
            fh.write("{")
        h = self.page(self.pd())
        self.assertIn("can&#x27;t be used" if "can&#x27;t be used" in h else "can't be used", h)
        self.assertNotIn("These are Optimizearr", h)

    def test_the_shared_names_have_their_button(self):
        """1.1.10 review 3"""
        self.arr({"Mine": 40})
        self.settle()
        self.older(backups=False)
        pd = self.pd()
        h = self.page(pd)
        self.assertIn("LQ, LQ (Release Title), Repack/Proper", h)
        self.assertLess(h.index("<a href='#whose'>Say so before you apply"), h.index("id=whose>"))
        self.assertEqual(h.count(S._e("These are Optimizearr's") + "</button>"), 1)
        said = [{"kind": "fmtkeep", "instance": self.LIB, "key": n, "choice": "claim"} for n in NEW.values()]
        h = self.page(pd, said)
        self.assertNotIn(S._e("These are Optimizearr's") + "</button>", h)
        self.assertNotIn("Say so before you apply", h)
        self.assertIn(S._e("Staged: it is Optimizearr's. Run plan again to go on."), h)

    def test_still_waiting_after_the_others_were_applied(self):
        """1.1.10 review 6"""
        self.arr({"x265 Prof": 3000})
        pd, at = self.pd(), "2026-12-10T10:00:00"
        ap = {"at": "2026-12-10T10:05:00", "rc": 0, "verify_rc": 0, "plan": at, "summary": "apply: OK"}
        h = FC.page([], pd=pd, apply=ap)
        self.assertEqual(S.plan_freshness(changes_cs(plan={"at": at, "rc": 0, "edits": []}, apply=ap),
                                          {"at": at, "rc": 0, "edits": []})[0], "applied")
        self.assertIn("radarr is waiting for your answer", h)
        self.assertEqual(h.count(S._e("These are Optimizearr's") + "</button>"), 1)
        self.assertIn(S._e("Applied, but radarr wasn't applied: it waits for your answer."), h)
        step = h[h.index("<section id=apply"):][:200]
        self.assertNotIn("st-done", step)
        self.assertIn("a library waits for your answer", h)

    def test_the_map_has_a_word_for_it(self):
        w, t = S.wiz_map_fate({"fate": "beside", "to": "x264 Tier 1"})
        self.assertEqual(w, "Set to 0")
        self.assertIn(w, S.WIZ_MAP_ORDER)
        self.assertIn("x264 Tier 1 does the same job", t)


class Claim(FC.PR.Base):
    """These are Optimizearr's: staged like any change, by a plain form, only for the names the plan asks about"""
    def setUp(self):
        super().setUp()
        self.inst = next(n for n, i in self.file()["instances"].items() if i.get("mode") == "tiered")
        self.pd = {"libraries": [{"instance": self.inst, "app": "radarr", "changes": 0, "mode": "tiered",
                                  "unproven": {"names": ["x265 Prof"], "broken": ""}}], "foreign": [], "deletes": []}
        p = mock.patch.object(S.Service, "plan_details", lambda s: self.pd)
        p.start()
        self.addCleanup(p.stop)

    def edits(self):
        return [e for e in self.svc.pending_edits() if e.get("kind") == "fmtkeep"]

    def test_the_press_stages_it_and_unstage_takes_it_back(self):
        code, _, h = self.post(S.FMTKEEP_POST, {"all": "claim", "instance": self.inst, "name": "Mine"})
        self.assertEqual(code, 303)
        self.assertEqual([(e["key"], e["choice"]) for e in self.edits()], [("x265 Prof", "claim")])
        self.assertEqual(self.svc.materialize(self.svc.pending_edits())[1]["instances"][self.inst]["claim_formats"], ["x265 Prof"])
        self.assertNotIn("claim_formats", json.dumps(self.file()))
        self.assertIn("x265 Prof is Optimizearr's", S.describe_edit(self.edits()[0]))
        self.post(S.UNSTAGE_POST, S.unstage_fields(0, self.svc.pending_edits()[0]))
        self.assertEqual(self.edits(), [])

    def test_only_what_the_plan_asks_about(self):
        for bad in ({"name": "Mine", "choice": "claim"}, {"name": "x265 Prof", "choice": "keep"},
                    {"name": "x265 Prof", "choice": "zero"}):
            self.post(S.FMTKEEP_POST, dict(bad, instance=self.inst))
            self.assertEqual(self.edits(), [], bad)
        self.pd["libraries"][0].update(unproven={}, whose={"zero": [{"name": "LQ", "ours": "LQ groups (block)",
                                                                     "scores": [["HD", -10000]]}]})
        self.post(S.FMTKEEP_POST, {"instance": self.inst, "name": "LQ", "choice": "claim"})
        self.assertEqual(self.edits(), [])
        self.post(S.FMTKEEP_POST, {"instance": self.inst, "name": "LQ", "choice": "keep"})
        self.assertEqual([(e["key"], e["choice"]) for e in self.edits()], [("LQ", "keep")])

    def test_a_shared_name_the_plan_asks_about(self):
        """1.1.10 review 3: all of them with one press, or keep one; the page writes nothing but the staged change"""
        self.pd["libraries"][0].update(unproven={}, whose={"ask": ["LQ", "Repack/Proper"], "zero": [
            {"name": n, "ours": "x", "scores": [["HD", -10000]]} for n in ("LQ", "Repack/Proper", "WEB Tier 01")]})
        self.post(S.FMTKEEP_POST, {"instance": self.inst, "name": "LQ", "choice": "zero"})
        self.assertEqual(self.edits(), [])
        self.assertEqual(self.post(S.FMTKEEP_POST, {"all": "claim", "instance": self.inst})[0], 303)
        self.assertEqual([(e["key"], e["choice"]) for e in self.edits()], [("LQ", "claim"), ("Repack/Proper", "claim")])
        self.assertNotIn("claim_formats", json.dumps(self.file()))
        self.post(S.FMTKEEP_POST, {"instance": self.inst, "name": "LQ", "choice": "keep"})
        self.assertEqual({e["key"]: e["choice"] for e in self.edits()}, {"LQ": "keep", "Repack/Proper": "claim"})


if __name__ == "__main__":
    unittest.main()
