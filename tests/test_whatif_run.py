"""1.1.3 (N-01): What if scores its files in an arrtool process of its own (`what-if --out`, only reads), never in the
page's process, so other pages stay quick while it works; one at a time; the same answer as the in-process call. Call
counts and answers, never wall times.
Run: python3 -m unittest tests.test_whatif_run -v"""
import json
import os
import shutil
import subprocess
import sys
import threading
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_r112_a_cache as A  # noqa: E402

MOVES = [("SEV", "qxr"), ("NTb", "t3"), ("QxR", "lq"), ("Tigole", "none"), ("ZZTOP", "sev")]


class RealRunner(S.Runner):
    def __init__(self):
        super().__init__([sys.executable, S.ARRTOOL])
        self.ran = []

    def run(self, name, args, log, should_abort=lambda: False):
        self.ran.append((name, list(args)))
        return super().run(name, args, log, should_abort)


class Base(A.Base):
    def setUp(self):
        super().setUp()
        T.write_snapshot(types.SimpleNamespace(state_dir=self.svc.state_dir), "snapshot-grabs.json.gz",
                         {"radarr": {"grabs": [{"title": f["name"][:-4], "group": f["group"], "date": "2026-12-01"}
                                               for f in self.files["radarr"][:20]]}})
        self.model = self.svc.load_model()

    def in_process(self, g, t, lib=None):
        return json.loads(json.dumps(T.what_if(self.model, [(g, t)], self.svc.state_dir, limit=100, library=lib)))


class Matcher(Base):
    def test_one_pass_gives_the_two_full_passes_answers(self):
        """the formats a move leaves alone are matched once; both sides are what evaluate says for each"""
        changed = 0
        for g, t in MOVES:
            new = T.copy.copy(self.model)
            new.d = T.apply_moves(self.model.d, [(g, t)])
            new._lib_d = {}
            Ro, Rn = (T.Builder(m, "radarr").build() for m in (self.model, new))
            match = T._what_if_matcher(Ro, Rn)
            co, cn = (T.prepare_cfs(R["cfs"].values()) for R in (Ro, Rn))
            for f in self.files["radarr"]:
                kw = {"group": f["group"], "size_gib": f["size"] / 1024 ** 3, "release_type": 1,
                      "resolution": f["res"], "filename": f["name"]}
                want = (T.evaluate(co, f["name"], "radarr", **kw), T.evaluate(cn, f["name"], "radarr", **kw))
                self.assertEqual(match(f["name"], "radarr", **kw), want, (g, t, f["name"]))
                changed += want[0] != want[1]
        self.assertGreater(changed, 5)

    def test_a_format_the_move_leaves_alone_is_matched_once(self):
        seen = []
        real = T.evaluate
        with mock.patch.object(T, "evaluate", side_effect=lambda cfs, *a, **k: (seen.append(len(cfs)),
                                                                              real(cfs, *a, **k))[1]):
            r = T.what_if(self.model, [("SEV", "qxr")], self.svc.state_dir, library="radarr")
        c = r["instances"]["radarr"]["counts"]
        self.assertEqual(len(seen), c["files_checked"] + c["grabs_checked"])           # one pass a row, not two
        self.assertLess(seen[0], 1.5 * len(T.Builder(self.model, "radarr").build()["cfs"]))


class Staged(Base):
    def test_what_if_starts_from_what_is_staged(self):
        """1.1.9 (P3-6): the same answer as after those changes, from the arrtool run and in this process; the page says so"""
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "sev", "value": "100"})
        m = self.svc._staged_model(self.svc.pending_edits())
        want = json.loads(json.dumps(T.what_if(m, [("SEV", "qxr")], self.svc.state_dir, limit=100, library="radarr")))
        self.assertNotEqual(want["instances"]["radarr"]["counts"], self.in_process("SEV", "qxr", "radarr")["instances"]["radarr"]["counts"])
        self.svc.runner = RealRunner()
        for runner in (RealRunner(), None):
            self.svc.runner = runner
            self.svc._org_cache = {}
            got = self.svc.what_if("SEV", "qxr", "radarr")
            self.assertEqual(json.loads(json.dumps(got["instances"])), want["instances"], runner)
            self.assertEqual(got["staged"], 1)
        self.assertIn("on top of your", S.render_whatif(got, [], "SEV", "qxr", lib="radarr"))

    def test_a_staged_move_of_the_same_group_is_the_answer_not_the_start(self):
        self.svc.stage({"kind": "move", "group": "SEV", "tier": "qxr", "instance": "radarr"})
        model, edits, _ = self.svc.whatif_model("sev", "radarr")
        self.assertEqual((edits, model.d_for("radarr") == self.model.d_for("radarr")), ([], True))
        self.assertEqual(len(self.svc.whatif_model("NTb", "radarr")[1]), 1)


    def test_a_library_staged_as_read_only_still_gets_its_answer(self):
        """1.1.9 (R3-5): it stopped with "not a Managed library"; 1.1.8 answered from the config in use"""
        want = self.in_process("SEV", "qxr", "radarr")["instances"]
        self.svc.stage({"kind": "mode", "instance": "radarr", "mode": "protect"})
        with mock.patch.object(S, "Runner", RealRunner):
            for runner in (RealRunner(), None):
                self.svc.runner = runner
                self.svc._org_cache = {}
                got = self.svc.what_if("SEV", "qxr", "radarr")
                self.assertEqual(json.loads(json.dumps(got["instances"])), want)
                self.assertIn("radarr is staged to become Read only", S.render_whatif(got, [], "SEV", "qxr", lib="radarr"))
            every = self.svc.what_if("SEV", "qxr")
        self.assertNotIn("radarr", every["instances"])
        self.assertIn("Not scored: radarr", " ".join(every["notes"]))

    def test_staged_changes_that_cannot_be_read_are_said(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "sev", "value": "100"})
        with mock.patch.object(self.svc, "_staged_model", side_effect=ValueError("x")):
            got = self.svc.what_if("SEV", "qxr", "radarr")
        self.assertIn("Your staged changes are left out", " ".join(got["notes"]))
        self.assertFalse(got.get("staged"))

    def test_an_old_full_copy_in_use_is_its_own_reason(self):
        """1.1.9 (RC3-3): it said that the staged changes can't be read together"""
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "sev", "value": "100"})
        shutil.copy(S.IMAGE_TIERS, self.svc.tiers_copy)
        said = self.svc.whatif_model("SEV", "radarr")[2]
        self.assertIn("old full copy", said)
        self.assertNotIn("read together", said)


class Command(Base):
    def test_out_writes_the_same_answer_as_json(self):
        out = os.path.join(self.svc.state_dir, "w.json")
        r = subprocess.run([sys.executable, S.ARRTOOL] + self.svc.flags() +
                           ["what-if", "--move=SEV=qxr", "--library=radarr", f"--out={out}", "--limit=2",
                            f"--state-dir={self.svc.state_dir}"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out) as fh:
            got = json.load(fh)
        self.assertEqual(got, json.loads(json.dumps(T.what_if(self.model, [("SEV", "qxr")], self.svc.state_dir, limit=2,
                                                             library="radarr"))))
        self.assertEqual(len(got["instances"]["radarr"]["files"]), 2)

    def test_the_lookup_worker_does_not_take_it(self):
        self.assertNotIn("what-if", T.LOOKUP_WORKER_CMDS)


class ByArrtool(Base):
    def setUp(self):
        super().setUp()
        self.svc.runner = self.runner = RealRunner()
        # the service asks for exactly its own Runner; this one only writes down what it ran
        p = mock.patch.object(S, "Runner", RealRunner)
        p.start()
        self.addCleanup(p.stop)

    def test_the_page_process_scores_nothing_and_the_answer_is_the_same(self):
        want = {k: self.in_process(*k) for k in (("SEV", "qxr", None), ("NTb", "t3", "radarr"))}
        with mock.patch("arrtool.what_if", side_effect=AssertionError("scored in the page process")):
            for k, w in want.items():
                self.assertEqual(self.svc.what_if(*k), w)
                self.assertEqual(self.svc.what_if(*k), w)                              # kept: no second run
        self.assertEqual([n for n, _ in self.runner.ran], ["what-if"] * 2)
        argv = self.runner.ran[1][1]
        self.assertIn("--move=NTb=t3", argv)
        self.assertIn("--library=radarr", argv)
        self.assertFalse(any(a in ("--apply", "--understood", "--confirmed") for a in argv))
        out = next(a for a in argv if a.startswith("--out="))[6:]
        self.assertFalse(os.path.exists(os.path.dirname(out)))                         # its folder is gone

    def test_one_at_a_time_and_a_turn_that_never_comes_is_said(self):
        going, most, lock, go = [0], [0], threading.Lock(), threading.Event()
        real = self.svc._what_if_by_arrtool

        def slow(*a):
            with lock:
                going[0] += 1
                most[0] = max(most[0], going[0])
            go.wait(10)
            try:
                return {"instances": {}, "of": a[0]}
            finally:
                with lock:
                    going[0] -= 1
        self.svc._what_if_by_arrtool = slow
        got = []
        ts = [threading.Thread(target=lambda m=m: got.append(self.svc.what_if(*m)["of"])) for m in MOVES[:3]]
        for t in ts:
            t.start()
        # all three are in the line (one going, two waiting for its turn) before the short wait is set: a thread that
        # reached the line later on a busy machine took the short wait itself, and was turned away
        line = self.svc.whatif_slots._cond._waiters
        for _ in range(500):
            if going[0] and len(line) == 2:
                break
            threading.Event().wait(0.02)
        self.assertIn("What if", self.svc.busy_now())                                  # the slow-page log names it
        with mock.patch.object(S, "WHATIF_WAIT_S", 0.05), self.assertRaises(S.WhatIfBusy):
            self.svc.what_if("Tigole", "none")
        go.set()
        for t in ts:
            t.join(20)
        self.assertEqual((sorted(got), most[0]), (["NTb", "QxR", "SEV"], S.WHATIF_AT_ONCE))
        self.assertNotIn("What if", self.svc.busy_now())
        self.svc._what_if_by_arrtool = real                                            # the turn was given back
        self.assertIn("radarr", self.svc.what_if("Tigole", "none")["instances"])

    def test_a_failed_run_is_said_and_kept_by_nothing(self):
        with mock.patch.object(RealRunner, "run", return_value=(2, ["STOP: no such rank"])):
            with self.assertRaises(RuntimeError) as cm:
                self.svc.what_if("SEV", "qxr")
        self.assertIn("exit 2", str(cm.exception))
        self.assertIn("no such rank", str(cm.exception))
        self.assertIn("radarr", self.svc.what_if("SEV", "qxr")["instances"])           # the next press works


if __name__ == "__main__":
    unittest.main()
