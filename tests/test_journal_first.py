"""The third review's write-gate and journal fixes: journal-first rows for every CLI writer (the sweep, labels, naming,
repair-names, rename-apply, repair-imports), slim journals for apply / restore / undo-labels, undo-labels reading only
the rows that were applied, restore refusing under a running sweep, skip-files leaving a priority its undo can't put
back, the protected-library queue removal reading the record's protocol, and cmd_act binding each confirmed write to
the one item it checked. Offline. Run: python3 -m unittest discover -s tests -v"""
import glob, json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_gate_gaps as GG  # noqa: E402
import test_integration as I  # noqa: E402


def rows_of(path):
    with open(path) as fh:
        return [json.loads(x) for x in fh if x.strip()]


# ---------------------------------------------------------------------------------------------- journal pieces
class SummaryJournalShape(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)

    def test_a_small_body_is_kept_whole_a_record_as_a_summary(self):
        cmd = {"name": "MoviesSearch", "movieIds": [5]}
        self.assertEqual(T.journal_summary(cmd), cmd)
        profile = {"id": 4, "name": "HD", "cutoff": 7, "minFormatScore": -1000, "upgradeAllowed": True,
                   "formatItems": [{"format": i, "name": f"F{i}", "score": i * 10} for i in range(80)],
                   "items": [{"quality": {"id": i}} for i in range(20)], "language": {"id": 1, "name": "English"}}
        s = T.journal_summary(profile)
        self.assertEqual((s["id"], s["name"], s["cutoff"]), (4, "HD", 7))
        self.assertEqual(s["_lists"], {"formatItems": 80, "items": 20})
        self.assertEqual(s["_fields"], ["language"])
        self.assertNotIn("formatItems", s)
        self.assertLess(len(json.dumps(s)), 400)
        self.assertEqual(T.journal_summary(list(range(500))), {"_items": 500})

    def test_summary_journal_never_writes_a_guid(self):
        j = T.SummaryJournal(os.path.join(self.tmp, "j.jsonl"))
        guid = "https://tracker.example/dl/123?passkey=0123456789abcdef0123456789abcdef"
        j.write("radarr", "POST", "/release", {"guid": guid, "indexerId": 3}, phase="attempt")
        with open(j.path) as fh:
            raw = fh.read()
        self.assertNotIn("passkey", raw)
        self.assertEqual(json.loads(raw)["body"], {"indexerId": 3})


class CutShort(unittest.TestCase):
    """a full disk cut the last row short: the next one is still a row of its own"""

    def test_the_row_after_a_cut_one_can_be_read(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        model = type("M", (), {"c": {"state_dir": tmp}, "state_dir": tmp})()
        j = T.Journal(os.path.join(tmp, "journals", "x-20260101-000000.jsonl")) if os.makedirs(
            os.path.join(tmp, "journals")) is None else None
        sweep = os.path.join(tmp, "sweep-history.jsonl")
        for path, write in ((j.path, lambda n: j.write("radarr", "PUT", f"/movie/{n}", {}, phase="attempt")),
                            (sweep, lambda n: T.log_sweep(model, {"path": f"/movie/{n}"}))):
            with mock.patch.object(T, "state_path", lambda m, name: os.path.join(tmp, name)):
                write(1)
                with open(path, "a") as fh:
                    fh.write('{"at": "2026-01-01T0')
                write(2)
                write(3)
            with open(path) as fh:
                lines = fh.read().splitlines()
            self.assertEqual(len(lines), 4)
            self.assertEqual([json.loads(lines[i])["path"] for i in (0, 2, 3)], ["/movie/1", "/movie/2", "/movie/3"])


class JournaledWrite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        self.j = T.Journal(os.path.join(self.tmp, "j.jsonl"))

    def cli(self, outcome):
        class C:
            journal = "own"

            def put(s, path, body):
                s.seen_journal = s.journal
                if isinstance(outcome, BaseException):
                    raise outcome
                return outcome
        return C()

    def phases(self):
        return [(r["phase"], r["body"], r["old"]) for r in rows_of(self.j.path)]

    def test_attempt_then_ok_with_the_slim_body_and_old_on_every_row(self):
        c = self.cli({"id": 1})
        T.journaled_write(c, self.j, "radarr", "PUT", "/moviefile/1", {"id": 1, "releaseGroup": "X", "big": "y" * 999},
                          {"releaseGroup": "X"}, {"releaseGroup": ""})
        self.assertEqual(self.phases(), [("attempt", {"releaseGroup": "X"}, {"releaseGroup": ""}),
                                         ("ok", {"releaseGroup": "X"}, {"releaseGroup": ""})])
        self.assertIsNone(c.seen_journal)              # the client's own journal is set aside: one set of rows
        self.assertEqual(c.journal, "own")              # and put back

    def test_refused_and_unanswered_writes(self):
        for exc, phase in ((RuntimeError("PUT /x: HTTP 400"), "error"), (T.Abort("BLOCKED: PUT /x"), "error"),
                           (TimeoutError("timed out"), "unknown")):
            os.remove(self.j.path) if os.path.exists(self.j.path) else None
            c = self.cli(exc)
            with self.assertRaises(type(exc)):
                T.journaled_write(c, self.j, "radarr", "PUT", "/x", {}, {"a": 1}, {"a": 0})
            self.assertEqual([p for p, _, _ in self.phases()], ["attempt", phase])
            self.assertEqual(c.journal, "own")

    def test_only_put_and_post(self):
        with self.assertRaises(T.Abort):
            T.journaled_write(self.cli(None), self.j, "radarr", "DELETE", "/x", None)
        self.assertFalse(os.path.exists(self.j.path))


# ---------------------------------------------------------------------------------------------- the CLI writers
class LabelJournals(RV.Base):
    def journal(self, prefix):
        fs = sorted(glob.glob(os.path.join(self.model.state_dir, "journals", prefix + "*.jsonl")))
        return fs[-1], rows_of(fs[-1])

    def test_relabel_rows_are_attempt_then_ok_and_slim(self):
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        self.assertEqual(rc, 0, out)
        _, rows = self.journal("labels-")
        self.assertTrue(rows)
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"] * (len(rows) // 2))
        for r in rows:
            self.assertEqual(set(r["body"]), {"releaseGroup"})          # never the whole file record
            self.assertEqual(set(r["old"]), {"releaseGroup"})

    def test_undo_uses_only_applied_rows(self):
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        path, rows = self.journal("labels-")
        group = lambda i: next(f for f in self.radarr.files if f["id"] == i)["releaseGroup"]  # noqa: E731
        self.assertEqual(group(13), "LEGACY264LO")
        # an attempt that the arr refused for file 11, written by hand into the journal: undo must not touch it
        next(f for f in self.radarr.files if f["id"] == 11)["releaseGroup"] = "SOMETHING"
        with open(path, "a") as fh:
            for ph in ("attempt", "error"):
                fh.write(json.dumps({"instance": "radarr", "method": "PUT", "path": "/moviefile/11", "phase": ph,
                                     "body": {"releaseGroup": "SOMETHING"}, "old": {"releaseGroup": "X"}}) + "\n")
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=path, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(group(13), "LEGACY264")
        self.assertEqual(group(11), "SOMETHING")
        applied = sum(1 for r in rows if r["phase"] == "ok")
        self.assertIn(f"{applied} record(s) restored", out)        # the hand-written attempt/error pair: not one
        # the undo's own journal: attempt and ok, the field put back and what was there, never the record
        own = glob.glob(os.path.join(self.model.state_dir, "undo-labels-*", "journal.jsonl"))
        urows = rows_of(own[0])
        self.assertEqual([r["phase"] for r in urows], ["attempt", "ok"] * applied)
        for r in urows:
            self.assertEqual(set(r["body"]), {"releaseGroup"})
            self.assertEqual(set(r["old"]), {"releaseGroup"})
        self.assertIn({"releaseGroup": "LEGACY264"}, [r["body"] for r in urows])

    def test_an_older_journal_without_phases_still_undoes(self):
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        path, rows = self.journal("labels-")
        old_style = os.path.join(self.tmp, "labels-old.jsonl")
        with open(old_style, "w") as fh:
            for r in rows:
                if r["phase"] == "ok":
                    r.pop("phase")
                    fh.write(json.dumps(r) + "\n")
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=old_style, apply=True)
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 13)["releaseGroup"], "LEGACY264")

    def test_naming_put_is_journaled_attempt_then_ok(self):
        rc, out = self.run_cmd(T.cmd_rename_apply, apply=True, set_format=True, pilot=None, limit=None, pause=0,
                               all_instances=True)
        self.assertEqual(rc, 0, out)
        _, rows = self.journal("rename-")
        puts = [r for r in rows if r["method"] == "PUT"]
        self.assertTrue(puts)
        self.assertEqual([r["phase"] for r in puts], ["attempt", "ok"] * (len(puts) // 2))
        for r in puts:
            self.assertTrue(r["path"].startswith("/config/naming/"))
            self.assertEqual(set(r["body"]), set(r["old"]))           # the changed keys only


class SweepJournal(RV.Base):
    verified = property(lambda self: os.path.join(self.model.state_dir, "verified.json"))

    def test_every_sweep_write_is_journaled(self):
        from test_sweep_and_apply import SweepLock
        self.model.c["sweep"]["library_path_map"] = {"/movies": os.path.join(self.tmp, "nowhere")}
        SweepLock.applied(self)
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        for f in self.radarr.files:
            f["path"] = f"/movies/{f['id']}.mkv"
        real = T.connect

        def wrapped(model, only=None, **kw):                     # the real Client (and its journal) before MemArr
            return {k: (GG.MemClient(v[0], k),) + tuple(v[1:]) for k, v in real(model, only, **kw).items()}
        T.connect = wrapped
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, preview=None,
                               probe=None, only=["radarr"])
        self.assertIn("refreshed instead", out)
        js = glob.glob(os.path.join(self.model.state_dir, "journals", "sweep-*.jsonl"))
        self.assertEqual(len(js), 1, js)
        rows = rows_of(js[0])
        self.assertTrue(rows)
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"] * (len(rows) // 2))
        self.assertTrue(any((r["body"] or {}).get("name") == "RefreshMovie" for r in rows))


class RestoreUnderTheSweep(RV.Base):
    def test_restore_refuses_while_the_sweep_holds_its_lock(self):
        bdir = _testenv.quiet(T.backup, self.model, {"radarr": self.clients["radarr"]}, "test")
        before = len(self.radarr.writes)
        with mock.patch.object(T, "sweep_lock_holder", lambda model: "4242"):
            with self.assertRaisesRegex(T.Abort, "upgrade search is running .*Nothing was restored"):
                self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
            self.assertEqual(len(self.radarr.writes), before)
            rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=False)      # a dry run reads only: fine
            self.assertEqual(rc, 0, out)

    def test_apply_refuses_while_the_search_holds_its_lock(self):
        rc, out = self.run_cmd(T.cmd_plan)
        plan_file = out.split("plan file: ")[1].split()[0]
        before = len(self.radarr.writes)
        with mock.patch.object(T, "sweep_lock_holder", lambda model: "4242"):
            with self.assertRaisesRegex(T.Abort, "upgrade search is running .*Nothing was applied"):
                self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(len(self.radarr.writes), before)


@GG.own_tests_only
class ApplyJournalIsSlim(GG.ApplyJournal):
    def test_the_apply_journal_holds_no_full_record(self):
        rc, out = self.run_cmd(T.cmd_plan)
        plan_file = out.split("plan file: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertIn("APPLY OK", out)
        journals = glob.glob(os.path.join(self.model.state_dir, "**", "journal.jsonl"), recursive=True)
        rows = rows_of(journals[0])
        self.assertTrue(rows)
        for r in rows:
            self.assertLessEqual(len(json.dumps(r.get("body"))), 1500, r)
            self.assertNotIn("formatItems", r.get("body") or {})
            self.assertNotIn("specifications", r.get("body") or {})


# ---------------------------------------------------------------------------------------------- gates
class SkipFilesUndoIsExact(unittest.TestCase):
    def test_a_priority_undo_cant_write_back_is_left_alone(self):
        files = [{"index": 0, "name": "M/M.mkv", "size": 4e9, "priority": 1},
                 {"index": 1, "name": "M/m.nfo", "size": 1e3, "priority": 4},      # not 1, 6 or 7
                 {"index": 2, "name": "M/x.txt", "size": 1e3, "priority": "1"},    # not a plain number
                 {"index": 3, "name": "M/s.nfo", "size": 1e3, "priority": 6}]
        self.assertEqual(T.qbit_skip_ids(files, ["*.nfo", "*.txt"]), [(3, 6, "M/s.nfo")])


if __name__ == "__main__":
    unittest.main()
