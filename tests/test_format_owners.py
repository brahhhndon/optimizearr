"""1.1.10: whose formats these are (arrtool_parts/owners.py). A plan renames, rewrites and deletes only what the record,
or a rule after it, proves ours; the owner's formats stay beside ours at 0; leaving Managed gives their scores back."""
import contextlib
import copy
import datetime
import glob
import io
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


class RenamedInTheApp(Case):
    """1.3.0 (S5-5)"""
    def rename(self, old, new):
        for c in self.radarr.cfs:
            if c["name"] == old:
                c["name"] = new
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                if fi["name"] == old:
                    fi["name"] = new

    def said(self):
        ops = self.ops()
        return [n for n in ops["notes"] if "You renamed ours" in n], {r["name"]: r.get("renamed_from") for r in ops["foreign_scored"]}

    def test_the_plan_says_which_format_of_ours_it_was(self):
        self.arr({"Mine": 40})
        self.settle()
        self.assertEqual(self.said()[0], [])
        self.rename("Legacy import x265", "My best")
        notes, rows = self.said()
        self.assertEqual(len(notes), 1)
        self.assertIn("'My best' was Optimizearr's 'Legacy import x265'", notes[0])
        self.assertEqual(rows["My best"], "Legacy import x265")
        self.assertIn("You renamed ours", self.plan()[2])
        # nothing is renamed or deleted for it
        ops = self.ops()
        self.assertNotIn("My best", [u["old_name"] for u in ops["cf_update"]] + [c["name"] for c in ops["cf_delete"]])
        self.rename("My best", "Legacy import x265")
        self.assertEqual(self.said()[0], [])

    def test_the_same_number_with_other_conditions_is_not_ours(self):
        self.arr({"Mine": 40})
        self.settle()
        self.rename("Legacy import x265", "My best")
        next(c for c in self.radarr.cfs if c["name"] == "My best")["specifications"] = cf("x")["specifications"]
        notes, rows = self.said()
        self.assertEqual((notes, rows["My best"]), ([], None))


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


class NextToTheRest(Case):
    """1.2.8: one thing of a library never fails a good Apply, nor stops the other libraries"""
    def inst(self, lib="radarr"):
        return self.model.c["instances"][lib]

    def profile(self, name, scored=False, **kw):
        p = copy.deepcopy(self.radarr.profiles[0])
        p.update(id=77, name=name, **kw)
        for fi in p["formatItems"] if not scored else ():
            fi["score"] = 0
        self.radarr.profiles.append(p)
        return p

    def edit_sonarr(self):
        """a change in the library after this one, so it has something to write"""
        fi = next(fi for fi in self.sonarr.profiles[0]["formatItems"] if fi["score"])
        fi["score"] += 7
        self.sonarr.writes.clear()

    def once(self, **kw):
        path, plan, text = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, **kw)
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.sonarr.writes, out)
        return plan["instances"][self.LIB]["ops"], text, out

    # S5-1
    def test_a_profile_in_use_is_not_planned_for_deletion(self):
        self.settle()
        self.profile("Old one", minFormatScore=5)["formatItems"][0]["score"] = 40         # what the checks refuse in one we score
        it = self.radarr.items[0]
        home, it["qualityProfileId"] = it["qualityProfileId"], 77
        self.inst()["delete_profiles"] = ["Old one"]
        self.edit_sonarr()
        ops, text, _ = self.once()
        self.assertEqual(ops["profile_delete"], [])
        self.assertIn(f"'Old one' isn't deleted yet: 1 title still uses it ('{it['title']}')", text)
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)
        it["qualityProfileId"] = home
        self.edit_sonarr()
        ops, _, _ = self.once()
        self.assertEqual([p["name"] for p in ops["profile_delete"]], ["Old one"])
        self.assertNotIn("Old one", [p["name"] for p in self.radarr.profiles])

    def test_a_profile_the_app_keeps_is_said_and_the_rest_is_written(self):
        """something this tool doesn't read uses it: an import list, a collection"""
        self.settle()
        self.profile("Old one")
        self.inst()["delete_profiles"] = ["Old one"]
        self.edit_sonarr()
        gone = self.radarr.delete

        def used(p, *a, **k):
            if p == "/qualityprofile/77":
                raise RuntimeError("DELETE /qualityprofile/77: HTTP 500 in use")
            return gone(p, *a, **k)
        self.radarr.delete = used
        _, _, out = self.once()
        self.assertIn("profile 'Old one' stays: the app didn't let it go", out)
        self.assertNotIn("a re-plan is empty", out)
        self.assertIn("a re-plan only deletes 'Old one' (radarr), which the app kept", out.strip().splitlines()[-1])
        rc, out = self.run_cmd(T.cmd_verify)                      # still a change that waits: it names it and the way out
        self.assertEqual(rc, 1)
        self.assertIn("(1 change(s)); run plan + apply first. It is only the delete of 'Old one'", out)
        self.assertIn("take it off the library's delete_profiles", out)

    # L2-5
    def test_titles_in_such_a_profile_are_not_searched(self):
        """nothing scores that profile any more, so the blocks in it may be gone"""
        self.settle()
        it, sw = self.radarr.items[0], {"lanes": {"x264": 50, "cf_score": 50}}
        self.profile("Old one")
        it["qualityProfileId"], it["hasFile"] = 77, True
        rec = dict(it, movieFile={"id": 11}, isAvailable=True)
        lib = {self.LIB: self.clients[self.LIB]}

        def found(kind):
            with mock.patch.object(T, "read_wanted_all", lambda *a, **k: ([dict(rec)], 1, False)), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                got = T.sweep_targets(self.model, lib, sw) if kind == "own" else T.wanted_targets(self.model, lib, sw, kind)
            return [r["id"] for r in got if r["id"] == it["id"]], out.getvalue()
        for kind in ("own", "missing", "cutoff"):
            self.inst().pop("delete_profiles", None)
            self.assertEqual(found(kind)[0], [it["id"]], kind)
            self.inst()["delete_profiles"] = ["Old one"]
            got, out = found(kind)
            self.assertEqual(got, [], kind)
            self.assertIn("1 title not searched: the library's delete_profiles names their profile", out)
        self.assertEqual(T.leaving_profile(dict(self.inst(), mode="protect"), "Old one"), "")

    def test_shows_in_such_a_profile_are_not_searched(self):
        """1.2.11 (L6-8): the same for Sonarr, whose episodes name their series"""
        show = self.sonarr.items[0]
        name = next(p["name"] for p in self.sonarr.profiles if p["id"] == show["qualityProfileId"])
        rec = {"id": 900, "seriesId": show["id"], "seasonNumber": 1, "episodeNumber": 1, "monitored": True, "episodeFileId": 0,
               "airDateUtc": "2001-01-01T00:00:00Z", "series": dict(show, monitored=True)}
        lib = {"sonarr": self.clients["sonarr"]}
        for kind in ("missing", "cutoff"):
            for going, want in (([], [show["id"]]), ([name], [])):
                self.inst("sonarr")["delete_profiles"] = going
                with mock.patch.object(T, "read_wanted_all", lambda *a, **k: ([copy.deepcopy(rec)], 1, False)), \
                        mock.patch.object(T, "file_misscored", lambda *a: (False, "")), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    got = T.wanted_targets(self.model, lib, {}, kind)
                self.assertEqual([r["id"] for r in got], want, (kind, out.getvalue()))
        self.assertIn("1 title not searched: the library's delete_profiles names their profile", out.getvalue())

    # L2-1
    def test_no_title_moves_into_a_copy_that_no_plan_sets(self):
        """a hand-made "1080p · Keep" with upgrades on: the app could replace the file that Keep promises to keep"""
        self.settle()
        son, cfg = self.sonarr, self.inst("sonarr")
        for k in ("score_profiles", "quality_profiles"):
            cfg.pop(k, None)
        show = next(s for s in son.items if s["title"] == "Example Keep Show")
        keep = next(p for p in son.profiles if p["name"] == RV.KEEP)
        base = next(p for p in son.profiles if p["name"] == T.base_of(RV.KEEP))
        son.profiles.remove(keep)
        mine = dict(copy.deepcopy(keep), id=88, upgradeAllowed=True)
        for fi in mine["formatItems"]:
            fi["score"] = 0
        son.profiles.append(mine)

        def plan():
            show["qualityProfileId"] = base["id"]
            ops, _R = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(son, "sonarr"))
            return [m["to"] for m in ops["moves"] if m["id"] == show["id"]], [n for n in ops["notes"] if "not moved into" in n]
        moves, notes = plan()
        self.assertEqual(moves, [])
        self.assertEqual(len(notes), 1)
        self.assertIn(f"!! 1 title not moved into '{RV.KEEP}' ('Example Keep Show (2002)'): Upgrades Allowed is on in it", notes[0])
        self.assertIn(f"warn  sonarr: 1 title not moved into '{RV.KEEP}'", self.run_cmd(T.cmd_verify)[1])
        mine["upgradeAllowed"] = False
        self.assertEqual(plan(), ([RV.KEEP], []))
        cfg["delete_profiles"] = [RV.KEEP]
        moves, notes = plan()
        self.assertEqual(moves, [])
        self.assertIn("the library's delete_profiles names it", notes[0])
        son.profiles.remove(mine)                               # deleted already: it isn't made again for the title
        moves, notes = plan()
        self.assertEqual(moves, [])
        self.assertIn("the library's delete_profiles names it", notes[0])
        ops, _R = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(son, "sonarr"))
        self.assertNotIn(RV.KEEP, [p.get("name") for p in ops["profile_create"]])
        son.profiles.append(mine)
        # upgrades on, and the plan turns them off: the move stays
        cfg.pop("delete_profiles")
        mine["upgradeAllowed"], cfg["score_profiles"] = True, [base["name"]]
        self.assertEqual(plan(), ([RV.KEEP], []))
        # an Efficient copy that nothing scores
        cfg.pop("score_profiles")
        mine.update(name=RV.EFF)
        son.profiles[:] = [p for p in son.profiles if p["name"] != RV.EFF or p is mine]
        two = next(s for s in son.items if s["title"] == "Example Sitcom")
        two["qualityProfileId"] = base["id"]
        ops, _R = T.plan_instance(self.model, "sonarr", "sonarr", T.read_live(son, "sonarr"))
        self.assertNotIn(RV.EFF, [m["to"] for m in ops["moves"]])
        self.assertIn(f"not moved into '{RV.EFF}' ('Example Sitcom (1999)'): nothing scores it here", str(ops["notes"]))

    # S5-2
    def ours(self):
        n = next(c["name"] for c in self.radarr.cfs if c["name"] in self.record()["formats"] and c["name"] != T.FILE_MARKER_CF)
        return next(c for c in self.radarr.cfs if c["name"] == n)

    def test_the_renaming_switch_stays_through_an_apply(self):
        self.settle()
        for was, now in ((True, True), (False, False), (None, False)):
            c = self.ours()
            c.pop(T.RENAME_SWITCH) if was is None else c.update({T.RENAME_SWITCH: was})
            right = copy.deepcopy(c["specifications"])
            c["specifications"] = right[:-1] + [T.spec("other", "ReleaseTitleSpecification", "zzz")]
            self.settle()
            c = self.ours()
            self.assertEqual((c[T.RENAME_SWITCH], c["specifications"]), (now, right), was)

    def test_restore_and_compare_see_the_switch_and_the_condition_names(self):
        self.settle()
        c = self.ours()
        c[T.RENAME_SWITCH], name = True, c["specifications"][0]["name"]
        bdir = _testenv.quiet(T.backup, self.model, {self.LIB: self.clients[self.LIB]}, "switch")
        with open(os.path.join(bdir, self.LIB + ".json")) as fh:
            snap = json.load(fh)
        for change in ({T.RENAME_SWITCH: False}, {"specifications": [dict(c["specifications"][0], name="renamed")]
                                                  + c["specifications"][1:]}):       # each on its own, then both
            one = [dict(x, **change) if x is c else x for x in self.radarr.cfs]
            self.assertEqual(T.backup_diff(snap, dict(snap, customformat=one))["formats"]["changed"], [c["name"]])
        c.update({T.RENAME_SWITCH: False})
        c["specifications"][0]["name"] = "renamed"
        self.assertEqual(T.backup_diff(snap, dict(snap, customformat=self.radarr.cfs))["formats"]["changed"], [c["name"]])
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=False, understood=False)
        line = next(x for x in S.restore_values(out) if x.startswith(f"custom format '{c['name']}': "))
        self.assertIn("Include Custom Format when Renaming: off -> on", line)
        self.assertIn(f"condition names: 'renamed' -> '{name}'", line)
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        c = next(x for x in self.radarr.cfs if x["name"] == c["name"])
        self.assertEqual((rc, c[T.RENAME_SWITCH], c["specifications"][0]["name"]), (0, True, name), out)

    # S5-3
    def test_a_deleted_file_marker_is_part_1_of_2_not_a_failure(self):
        self.settle()
        mid = self.names()[T.FILE_MARKER_CF]
        self.radarr.delete(f"/customformat/{mid}")
        fi = next(fi for fi in self.radarr.profiles[0]["formatItems"] if fi["score"])
        fi["score"], right = 1234, fi["score"]
        self.edit_sonarr()
        ops, _, out = self.once()
        self.assertTrue(ops["rollout"]["held"])
        self.assertIn("APPLY OK (part 1 of 2: radarr)", out)
        self.assertEqual(self.scores()[fi["name"]], 1234)               # held, and said; the next plan has it
        self.settle()
        self.assertEqual(self.scores()[fi["name"]], right)

    def test_more_than_was_held_back_is_still_a_failure(self):
        none = {k: [] for k in ("cf_create", "cf_update", "cf_delete", "profile_create", "profile_update", "profile_delete",
                                "moves")}
        none.update(qdef_update=None, mm_update=None)
        held = dict(none, rollout={"held": True, "held_formats": 1, "held_profiles": 1, "held_other": 0})
        two, three = (dict(none, cf_update=[{}] * n, rollout={"held": False}) for n in (2, 3))
        at = {"profiles": [{"formatItems": [{"name": "Mine", "score": 40}, {"name": "Never", "score": 0}]}]}
        self.assertEqual(T.apply_leftover(held, two, at), (0, True, []))
        self.assertEqual(T.apply_leftover(held, three, at), (3, False, []))
        self.assertEqual(T.apply_leftover(none, two, at), (2, False, []))
        gone = [{"id": i, "name": n, "why": T.UNUSED_WHY} for i, n in enumerate(("Mine", "Never"))]
        self.assertEqual(T.apply_leftover(none, dict(none, cf_delete=gone), at), (1, True, []))
        self.assertEqual(T.apply_leftover(none, dict(none, cf_delete=[dict(gone[0], why="retired format")]), at),
                         (1, False, []))

    # S5-4
    def test_a_renamed_profile_stops_only_its_own_library(self):
        self.settle()
        self.inst()["score_profiles"] = [self.radarr.profiles[0]["name"]]
        self.radarr.profiles[0]["name"], was = "HD", self.radarr.profiles[0]["name"]
        self.edit_sonarr()
        self.radarr.writes.clear()
        ops, text, _ = self.once()
        self.assertEqual(ops["unproven"]["profiles"]["now"], {was: "HD"})
        said = f"radarr: nothing planned. The profiles to score (score_profiles in the config file) name "\
                f"a profile Radarr doesn't have: '{was}' (it is called 'HD' now)"
        self.assertIn(said, text)
        self.assertEqual(self.radarr.writes, [])
        for cmd in (T.cmd_verify, T.cmd_drift):                     # never "nothing to change", and the search stays locked
            rc, out = self.run_cmd(cmd)
            self.assertEqual(rc, 1, out)
            self.assertIn(said, out)
            self.assertNotIn("sonarr: live differs", out)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))
        h = S.whose_unproven_html({"libraries": [dict(ops, instance="radarr")]})
        self.assertIn("href='/settings?tab=libraries'", h)
        self.assertNotIn("These are Optimizearr", h)
        self.radarr.profiles[0]["name"] = was
        self.assertNotIn("unproven", self.ops())

    def test_a_declared_profile_that_is_gone_is_said_the_same(self):
        self.settle()
        self.inst()["quality_profiles"] = {"Nope": {"upgrade_allowed": False}}
        words = T.unproven_words("radarr", self.ops())
        self.assertIn("The quality profile settings (quality_profiles in the config file) name a profile Radarr doesn't have: 'Nope'. Its profiles: ", words)
        rc, out = self.run_cmd(T.cmd_doctor)                      # L2-2: doctor fails on it, as before 1.2.8
        self.assertEqual(rc, 1)
        self.assertIn("radarr: nothing planned. ", out.split("DOCTOR FAILED:")[1])

    # C8-2
    def test_a_format_you_stop_scoring_is_not_deleted(self):
        self.arr({"Mine": 40})
        self.settle()
        self.model.c["decisions"] = dict(self.model.c.get("decisions") or {}, delete_unmanaged_formats=True)
        self.inst()["zero_formats"] = ["Mine"]
        self.assertIn("not deleted (you chose Stop scoring it): 'Mine'", self.settle(deletes=True))
        self.assertEqual(self.scores()["Mine"], 0)

    def test_a_format_this_apply_set_to_0_waits_for_the_next_plan(self):
        self.arr({"Mine": 40})
        self.settle()
        self.model.c["decisions"] = dict(self.model.c.get("decisions") or {}, delete_unmanaged_formats=True)
        self.inst()["features"] = dict(self.inst().get("features") or {}, language_blocks=False)
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK (part 1 of 2: radarr)", out)
        self.assertIn("AI dub (block)", self.names())
        self.settle(deletes=True)
        self.assertNotIn("AI dub (block)", self.names())
        self.assertIn("Mine", self.names())

    # C8-4
    def test_a_copy_nothing_scores_is_said_not_refused(self):
        self.settle()
        for name, word in (("720p · Keep", "Keep"), ("720p · Efficient", "Efficient"), ("720p · Lossless", "Lossless")):
            p = self.profile(name, upgradeAllowed=True)
            self.edit_sonarr()
            _, text, _ = self.once()
            self.assertIn(f"!! '{name}' has the name of a {word} copy, but nothing scores it here", text)
            rc, out = self.run_cmd(T.cmd_verify)
            self.assertEqual(rc, 0, out)
            self.assertIn(f"warn  radarr: '{name}' has the name of", out)
            next(fi for fi in p["formatItems"])["score"] = 40       # scored here: the check holds as before
            if word == "Lossless":                                  # no check asks for its scores: only the note goes
                self.assertNotIn(f"'{name}' has the name of", self.once()[1])
            else:
                self.assertTrue([x for x in T.invariants(self.model, "radarr", T.Builder(self.model, "radarr").build(),
                                                         self.radarr.cfs, self.radarr.profiles) if name in x])
            self.radarr.profiles[:] = [x for x in self.radarr.profiles if x["name"] != name]    # Apply wrote it anew

    def test_an_x264_name_of_yours_is_said_not_refused(self):
        self.settle()
        mine = dict(cf("x264 Bluray"), id=900, specifications=[T.spec("BluRay", "ReleaseTitleSpecification", "BluRay")])
        self.radarr.cfs.append(mine)
        for p in self.radarr.profiles:
            p["formatItems"].append({"format": 900, "name": "x264 Bluray", "score": 0})
        self.edit_sonarr()
        _, text, _ = self.once()
        self.assertIn("!! 'x264 Bluray' has an x264 name but also matches x265 releases", text)
        R = T.Builder(self.model, "radarr").build()
        cfs = [dict(c, specifications=mine["specifications"]) if c["name"] == "x264 Tier 1" else c for c in self.radarr.cfs]
        self.assertTrue([x for x in T.invariants(self.model, "radarr", R, cfs, self.radarr.profiles)
                         if "x264 formats ['x264 Tier 1'] match" in x])

    # F11-1, the plan's half
    def test_a_planned_4k_profile_is_warned_of_before_apply(self):
        self.settle()
        p = self.radarr.profiles[0]
        self.inst()["score_profiles"] = [p["name"]]
        with mock.patch.object(T, "is_4k_profile", lambda x: x.get("upgradeAllowed") is False):
            self.assertNotIn("is a 4K profile and it is picked", str(self.ops()["notes"]))
            self.inst()["quality_profiles"] = {p["name"]: {"upgrade_allowed": False}}
            self.assertIn(f"'{p['name']}' is a 4K profile and it is picked", str(self.ops()["notes"]))


class RebuiltApp(Case):
    """C14-1: a rebuilt app numbers its titles anew"""
    def setUp(self):
        super().setUp()
        other = copy.deepcopy(self.radarr.profiles[0])
        other.update(id=77, name="Second")
        self.radarr.profiles.append(other)
        self.radarr.items[:] = [
            {"id": i, "title": t, "tmdbId": m, "year": 2020, "qualityProfileId": p, "monitored": True}
            for i, t, m, p in ((1, "Oak", 501, 1), (2, "Elm", 502, 77), (3, "Fir", 503, 77))]
        both = {"enableUsenet": True, "enableTorrent": True, "preferredProtocol": "usenet", "torrentDelay": 0}
        self.radarr.delayprofile = [dict(both, id=1, order=2147483647, usenetDelay=0, tags=[]),
                                    dict(both, id=2, order=1, usenetDelay=5, tags=[4])]
        self.radarr.mm["recycleBin"] = "/old/bin"
        self.bdir = _testenv.quiet(T.backup, self.model, {self.LIB: self.clients[self.LIB]}, "before")
        self.file = os.path.join(self.bdir, self.LIB + ".json")

    def rebuild(self):
        a, b, c = self.radarr.items
        a.update(title="Elm", tmdbId=502, qualityProfileId=77)
        b.update(title="Oak", tmdbId=501, qualityProfileId=1)
        c["qualityProfileId"] = 1                                       # the same title under its own number: goes back
        self.radarr.mm["recycleBin"] = "/new/bin"
        for d in self.radarr.delayprofile:
            d["usenetDelay"] = 9

    def restore(self, apply=True):
        return self.run_cmd(T.cmd_restore, dir=self.bdir, apply=apply, understood=apply)

    def test_a_title_gets_only_its_own_profile_back(self):
        self.rebuild()
        rc, out = self.restore(apply=False)
        said = ("not restored: the profile of 2 titles (the backup's number is another title's: was Radarr rebuilt?): "
                "'Elm', 'Oak'")
        for words in (said, "not restored: the Recycle Bin folder", "not restored: delay profiles with a tag",
                      "1 title goes back to the profile it had then"):
            self.assertIn(words, out)
        self.assertNotIn("Recycle bin:", out)
        self.assertIn(S._e(said[14:60]), S.restore_dry_run_html(out, self.LIB))
        rc, out = self.restore()
        self.assertEqual(rc, 0, out)
        self.assertEqual({x["title"]: x["qualityProfileId"] for x in self.radarr.items}, {"Elm": 77, "Oak": 1, "Fir": 77})
        self.assertIn(f"{self.LIB}: restored and checked; left alone: the profile of 2 titles; the Recycle Bin folder; delay profiles with a tag", out)
        self.assertEqual(self.radarr.mm["recycleBin"], "/new/bin")
        self.assertEqual([d["usenetDelay"] for d in self.radarr.delayprofile], [0, 9])

    def test_a_rebuilt_app_that_is_still_empty(self):
        """L2-3: none of the backup's numbers is there, so its folder and tag numbers are the old app's too"""
        self.rebuild()
        for items in ([], [dict(self.radarr.items[0], id=9)]):
            self.radarr.items[:] = items
            out = self.restore(apply=False)[1]
            for words in ("not restored: the profiles of its titles (none of the backup's 3 titles is in Radarr under its number: "
                          "was Radarr rebuilt?)", "not restored: the Recycle Bin folder", "not restored: delay profiles with a tag"):
                self.assertIn(words, out)
        rc, out = self.restore()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.mm["recycleBin"], "/new/bin")
        self.assertEqual([d["usenetDelay"] for d in self.radarr.delayprofile], [0, 9])

    def test_the_same_app_gets_everything_back(self):
        for x in self.radarr.items:
            x["qualityProfileId"] = 1
        self.radarr.mm["recycleBin"] = "/new/bin"
        rc, out = self.restore()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("not restored: the", out)
        self.assertEqual([x["qualityProfileId"] for x in self.radarr.items], [1, 77, 77])
        self.assertEqual(self.radarr.mm["recycleBin"], "/old/bin")

    def test_an_older_backup_says_it_cannot_be_checked(self):
        with open(self.file) as fh:
            s = json.load(fh)
        self.assertEqual(s.pop("title_ids"), {"1": [501, "Oak"], "2": [502, "Elm"], "3": [503, "Fir"]})
        I.wjson(self.file, s)
        self.assertIn("WARNING: this backup doesn't say which title each number stands for", self.restore(apply=False)[1])
        self.assertIsNotNone(T.restore_snapshot_problem(dict(s, title_ids=[1])))


class PlanOnThePage(unittest.TestCase):
    """F4-2, F4-3: what a plan's words may not hide"""
    def test_settings_come_before_scores_and_never_fold(self):
        p = {"name": "1080p", "formatItems": [{"name": f"F{i:02}", "score": 0} for i in range(30)], "upgradeAllowed": False,
             "minFormatScore": 0, "cutoffFormatScore": 0, "language": {"id": 1, "name": "English"}, "items": []}
        ch = T.apply_profile(p, {f"F{i:02}": 10 + i for i in range(30)}, {"minFormatScore": -1000, "cutoffFormatScore": 5600},
                             {"upgradeAllowed": True, "language": {"id": -1, "name": "Any"}}, {})
        self.assertEqual(len(ch), 34)
        self.assertTrue(all(c.startswith("F") for c in ch[4:]) and not any(c.startswith("F") for c in ch[:4]), ch)
        ops = {"profile_update": [{"name": "1080p", "changes": ch}]}
        h = S.render_plan_rows({"rows": S.plan_rows(ops), "text": ""})
        top, rest = h.split("<details><summary>and 28 more scores</summary>")
        for words in ("Upgrades Allowed: off", "Min score (Minimum Custom Format Score): 0", "Upgrade until score (Upgrade Until Custom "
                      "Format Score): 0", "Language: English", "F01: 0"):             # 1.3.0 (F4-6): in words
            self.assertIn(words, top)
        self.assertIn("F29: 0", rest)
        libs = [{"instance": n, "profile_lines": S.plan_profile_lines(ops)} for n in ("a", "b", "c", "d")]
        shown = S.apply_confirm_profile_lines(libs).split("<details")[0]
        # 1.3.0 (F4-8): the same change in four libraries is one line, so the first scores have room beside the settings
        self.assertEqual((shown.count("Upgrades Allowed"), shown.count("4 profiles in 4 libraries")), (1, 12), shown)
        self.assertEqual(shown.count("Min score") + shown.count("Upgrade until score") + shown.count("Language"), 3, shown)

    def test_a_move_for_every_library_never_hides_the_other_changes(self):
        score = {"kind": "score", "instance": "tv", "key": "av1", "value": "-1"}
        rank = {"kind": "rank", "group": "Tigole", "to": "prof"}
        own = "The changes in movies don't come from what you staged"
        libs = [{"instance": "movies", "changes": 3}, {"instance": "tv", "changes": 1}]
        self.assertIn(own, S.unstaged_change_note(["movies", "tv"], [score]))
        self.assertIn(own, S.apply_confirm_text({"plan": ""}, {"libraries": libs}, {}, staged=[score]))
        for h in (S.unstaged_change_note(["movies", "tv"], [score, rank]),
                  S.apply_confirm_text({"plan": ""}, {"libraries": libs}, {}, staged=[score, rank])):
            self.assertIn("<p class='mut morechg'>This plan can hold more than what you staged", h)       # not known: no warning
        self.assertEqual(S.unstaged_change_note(["tv"], [score]), "")
        self.assertEqual(S.unstaged_change_note([], [rank]), "")


if __name__ == "__main__":
    unittest.main()
