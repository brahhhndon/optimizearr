"""The state database (statedb.py, 1.1.0): one SQLite file under the state folder for the journals, the Trends
history and Find's title index (the big audit snapshots stay in their files only). The files stay the record (dual write); readers prefer the
database and fall back to the files; any database failure behaves as 1.0.10. Offline.
Run: python3 -m unittest tests.test_statedb -v"""
import datetime, gzip, json, os, sqlite3, subprocess, sys, tempfile, threading, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import statedb as D  # noqa: E402


def row(i, phase="ok", **kw):
    return dict({"at": f"2026-12-01T10:00:{i:02d}", "instance": "radarr", "method": "PUT", "path": f"/movie/{i}",
                 "body": {"id": i}, "old": None, "phase": phase}, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        os.environ[D.ENV] = "1"
        D.reset()
        self.sd = tempfile.mkdtemp()
        self.jd = os.path.join(self.sd, "journals")
        os.makedirs(self.jd)

    def tearDown(self):
        D.reset()

    def write_file(self, rel, rows):
        p = os.path.join(self.sd, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        return p

    def db_rows(self, rel):
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        try:
            return [json.loads(r[0]) for r in c.execute("SELECT row FROM lines WHERE file=? ORDER BY off", (rel,))]
        finally:
            c.close()

    def file_rows(self, rel):
        with open(os.path.join(self.sd, rel)) as fh:
            return [json.loads(x) for x in fh]


class Migration(Base):
    def setUp(self):
        super().setUp()
        self.write_file("journals/actions-20261201.jsonl", [row(1, "attempt"), row(1), row(2)])
        self.write_file("journals/sweep-20261201-030000.jsonl", [row(3, kind="pack-first")])
        self.write_file("history/2026-12.jsonl", [{"at": "2026-12-01T03:00:00", "instance": "radarr", "files": 9}])
        self.write_file("apply-20261201-020000/journal.jsonl", [row(4)])
        with gzip.open(os.path.join(self.sd, "snapshot-files.json.gz"), "wb") as fh:
            fh.write(json.dumps({"at": "x", "instances": {"radarr": {"files": []}}}).encode())

    def test_first_start_copies_everything_once_and_keeps_the_files(self):
        got = D.migrate(self.sd)
        self.assertEqual(got, {"files": 4, "snapshots_dropped": 0})
        for rel in ("journals/actions-20261201.jsonl", "journals/sweep-20261201-030000.jsonl",
                    "history/2026-12.jsonl", "apply-20261201-020000/journal.jsonl"):
            self.assertTrue(os.path.exists(os.path.join(self.sd, rel)), rel)          # kept
            self.assertEqual(self.db_rows(rel), self.file_rows(rel), rel)
        self.assertEqual(D.migrate(self.sd), {"files": 0, "snapshots_dropped": 0, "already": True})  # recorded in meta
        # the snapshot stays a file: nothing copied in
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        self.assertEqual(c.execute("SELECT count(*) FROM snapshots").fetchone()[0], 0)
        c.close()

    def test_running_it_again_copies_no_row_twice(self):
        D.migrate(self.sd)
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        c.execute("DELETE FROM meta WHERE k='migrated'")
        c.execute("UPDATE files SET synced=0")            # as if nothing were recorded as copied
        c.commit()
        c.close()
        D.reset()
        D.migrate(self.sd)
        self.assertEqual(len(self.db_rows("journals/actions-20261201.jsonl")), 3)

    def test_a_line_only_the_file_has_is_caught_up_on_read(self):
        D.migrate(self.sd)
        self.write_file("journals/actions-20261201.jsonl", [row(5)])        # an older version wrote it
        lines = D.read_lines(self.sd, "journals/actions-20261201.jsonl")
        self.assertEqual([json.loads(x)["path"] for x in lines], ["/movie/1", "/movie/1", "/movie/2", "/movie/5"])

    def test_a_half_written_last_line_waits(self):
        p = os.path.join(self.sd, "journals/actions-20261201.jsonl")
        with open(p, "a") as fh:
            fh.write('{"at": "2026-12-01T11:00:00", "pha')
        self.assertEqual(len(D.read_lines(self.sd, "journals/actions-20261201.jsonl")), 3)
        with open(p, "a") as fh:
            fh.write('se": "ok"}\n')
        self.assertEqual(len(D.read_lines(self.sd, "journals/actions-20261201.jsonl")), 4)

    def test_a_schema_from_a_newer_version_reads_the_files(self):
        D.migrate(self.sd)
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        c.execute(f"PRAGMA user_version={D.SCHEMA_VERSION + 1}")
        c.commit()
        c.close()
        D.reset()
        self.assertIsNone(D.get(self.sd))
        self.assertFalse(D.status(self.sd)["ok"])
        rows, _ = S.journal_rows(self.sd)
        self.assertEqual(len(rows), 4)


class DualWrite(Base):
    def test_journal_rows_go_to_the_file_and_the_database(self):
        j = T.Journal(os.path.join(self.jd, "actions-20261202.jsonl"))
        j.write("radarr", "PUT", "/movie/1", {"id": 1}, phase="attempt")
        j.write("radarr", "PUT", "/movie/1", {"id": 1}, phase="ok")
        T.SummaryJournal(os.path.join(self.jd, "sweep-20261202-030000.jsonl")).write(
            "sonarr", "POST", "/release", {"guid": "secret", "indexerId": 3}, phase="attempt", kind="pack-first")
        for rel in ("journals/actions-20261202.jsonl", "journals/sweep-20261202-030000.jsonl"):
            self.assertEqual(self.db_rows(rel), self.file_rows(rel))
        self.assertNotIn("secret", json.dumps(self.db_rows("journals/sweep-20261202-030000.jsonl")))
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        self.assertEqual(c.execute("SELECT synced FROM files WHERE file='journals/actions-20261202.jsonl'")
                         .fetchone()[0], os.path.getsize(os.path.join(self.jd, "actions-20261202.jsonl")))
        c.close()

    def test_the_attempt_row_is_committed_before_the_write_is_sent(self):
        seen = []

        class Cli:
            journal = None

            def post(self, path, body):
                # another connection (another process would see the same): the attempt row is already there
                c = sqlite3.connect(os.path.join(sd, D.DB_NAME))
                seen.append([json.loads(r[0])["phase"] for r in c.execute("SELECT row FROM lines ORDER BY off")])
                c.close()
                return {"ok": True}
        sd = self.sd
        j = T.Journal(os.path.join(self.jd, "actions-20261203.jsonl"))
        T.journaled_write(Cli(), j, "sonarr", "POST", "/command", {"name": "RefreshSeries"})
        self.assertEqual(seen, [["attempt"]])
        self.assertEqual([r["phase"] for r in self.db_rows("journals/actions-20261203.jsonl")], ["attempt", "ok"])

    def test_a_backup_folders_journal_is_mirrored_and_other_paths_are_not(self):
        T.Journal(os.path.join(self.sd, "pre-apply-20261203-010000", "journal.jsonl")).write("r", "PUT", "/x", {})
        self.assertEqual(len(self.db_rows("pre-apply-20261203-010000/journal.jsonl")), 1)
        other = os.path.join(self.sd, "elsewhere", "log.jsonl")
        T.Journal(other).write("r", "PUT", "/x", {})
        self.assertIsNone(D.rel_of_journal(other))

    def test_two_threads_and_another_process_write_at_once(self):
        path = os.path.join(self.jd, "actions-20261204.jsonl")
        T.Journal(path).write("r", "PUT", "/first", {})          # the database exists before the others start
        script = ("import json, os, sys\nsys.path.insert(0, sys.argv[1])\nimport statedb\n"
                  "for i in range(40):\n"
                  "    line = json.dumps({'at': 'x', 'path': '/proc/%d' % i, 'phase': 'ok'}) + '\\n'\n"
                  "    with open(sys.argv[2], 'a') as f:\n"
                  "        f.write(line); f.flush(); os.fsync(f.fileno()); off = f.tell() - len(line)\n"
                  "    statedb.record_line(sys.argv[2], off, line)\n")
        proc = subprocess.Popen([sys.executable, "-c", script, ROOT, path], env=dict(os.environ, **{D.ENV: "1"}))

        def writer(tag):
            j = T.Journal(path)
            for i in range(40):
                j.write("r", "PUT", f"/{tag}/{i}", {}, phase="ok")
        ts = [threading.Thread(target=writer, args=(t,)) for t in ("a", "b")]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(proc.wait(60), 0)
        rel = "journals/actions-20261204.jsonl"
        self.assertEqual(len(self.file_rows(rel)), 121)
        self.assertEqual(sorted(r["path"] for r in self.db_rows(rel)), sorted(r["path"] for r in self.file_rows(rel)))
        self.assertEqual(len(D.read_lines(self.sd, rel)), 121)

    def test_history_lines_go_to_both_and_trends_reads_them(self):
        hd = os.path.join(self.sd, "history")
        os.makedirs(hd)
        p = os.path.join(hd, "2026-12.jsonl")
        line = json.dumps({"at": "2026-12-05T03:00:00", "instance": "radarr", "files": 10}) + "\n"
        with open(p, "a") as fh:
            fh.write(line)
        self.assertTrue(D.record_line(p, 0, line))
        got = S.load_history(self.sd, 30, datetime.datetime(2026, 12, 10))
        self.assertEqual([r["files"] for r in got], [10])
        os.environ[D.ENV] = "0"
        self.assertEqual(S.load_history(self.sd, 30, datetime.datetime(2026, 12, 10)), got)


class Readers(Base):
    def setUp(self):
        super().setUp()
        self.rel = "journals/actions-20261205.jsonl"
        self.write_file(self.rel, [row(1, "attempt", qbit={"batch": "b1", "do": "tag"}),
                                   row(1, qbit={"batch": "b1", "do": "tag"}), row(2, "attempt", qbit={"batch": "b2"})])

    def both(self, fn):
        on = fn()
        os.environ[D.ENV] = "0"
        off = fn()
        os.environ[D.ENV] = "1"
        return on, off

    def test_the_activity_log_and_undo_lookups_read_the_same_from_both(self):
        on, off = self.both(lambda: S.journal_rows(self.sd))
        self.assertEqual(on[0], off[0])
        self.assertEqual([{k: v for k, v in f.items()} for f in on[1]], off[1])
        on, off = self.both(lambda: T.journal_rows(self.jd, "qbit", interrupted=True))
        self.assertEqual(on, off)
        self.assertEqual(len(on), 2)            # b1's ok row, and b2's attempt that never ended

    def test_a_database_that_cannot_open_reads_the_files(self):
        with mock.patch.object(D, "Store", side_effect=sqlite3.OperationalError("disk I/O error")):
            D.reset()
            self.assertIsNone(D.get(self.sd))
            rows, files = S.journal_rows(self.sd)
            self.assertEqual(len(rows), 3)
            self.assertEqual(len(T.journal_rows(self.jd, "qbit")), 1)
            T.Journal(os.path.join(self.jd, "actions-20261205.jsonl")).write("r", "PUT", "/y", {}, phase="ok")
            self.assertEqual(len(self.file_rows(self.rel)), 4)          # the file still gets every row
            self.assertIn("could not open", D.status(self.sd)["why"])
        self.assertIsNone(D.get(self.sd))        # tried again only after RETRY_SECS

    def test_a_broken_database_file_reads_the_files(self):
        with open(os.path.join(self.sd, D.DB_NAME), "wb") as fh:
            fh.write(b"not a database" * 100)
        self.assertIsNone(D.get(self.sd))
        self.assertEqual(len(S.journal_rows(self.sd)[0]), 3)
        T.Journal(os.path.join(self.sd, self.rel)).write("r", "PUT", "/y", {}, phase="ok")
        self.assertEqual(len(self.file_rows(self.rel)), 4)

    def test_off_by_the_environment(self):
        os.environ[D.ENV] = "0"
        T.Journal(os.path.join(self.sd, self.rel)).write("r", "PUT", "/y", {}, phase="ok")
        self.assertFalse(os.path.exists(os.path.join(self.sd, D.DB_NAME)))


class WalFallback(Base):
    def test_no_wal_falls_back_to_delete_and_says_so(self):
        for k, how in enumerate((mock.Mock(return_value=False),
                                 mock.Mock(side_effect=sqlite3.OperationalError("locking protocol")))):
            D.reset()
            for f in os.listdir(self.sd):
                if f.startswith(D.DB_NAME):
                    os.remove(os.path.join(self.sd, f))
            with mock.patch.object(D, "_set_wal", how):
                s = D.get(self.sd)
                self.assertIsNotNone(s)
                self.assertEqual(s.conn().execute("PRAGMA journal_mode").fetchone()[0].lower(), "delete")
                st = D.status(self.sd)
                self.assertTrue(st["ok"])
                self.assertFalse(st["wal"])
                self.assertIn("Local storage is recommended for /config/state", st["why"])
                self.assertIn("Local storage is recommended", S.state_db_words(st))
                T.Journal(os.path.join(self.jd, f"actions-2026120{k}.jsonl")).write("r", "PUT", "/z", {}, phase="ok")
                self.assertEqual(len(D.read_lines(self.sd, f"journals/actions-2026120{k}.jsonl")), 1)

    def test_a_lock_is_not_a_network_share(self):
        # "database is locked" past the busy timeout: that connect fails (the files are read this time), never
        # DELETE mode and never "local storage is recommended"
        with mock.patch.object(D, "_set_wal", mock.Mock(side_effect=sqlite3.OperationalError("database is locked"))):
            self.assertIsNone(D.get(self.sd))
            st = D.status(self.sd)
        self.assertFalse(st["ok"])
        self.assertNotIn("Local storage", st["why"])
        self.assertIn("database is locked", st["why"])
        T.Journal(os.path.join(self.jd, "actions-20261209.jsonl")).write("r", "PUT", "/z", {}, phase="ok")
        self.assertIsNone(D.read_lines(self.sd, "journals/actions-20261209.jsonl"))     # the caller reads the file
        D.reset()
        st = D.status(self.sd)                                    # the lock gone: WAL, as always
        self.assertTrue(st["ok"] and st["wal"], st)

    def test_a_later_threads_connect_never_takes_the_file_out_of_wal(self):
        s = D.get(self.sd)
        self.assertTrue(s.wal)
        got = {}

        def other():
            # another thread's connect meets a failure that isn't a lock: the file is in WAL already, so it is left so
            with mock.patch.object(D, "_set_wal", mock.Mock(side_effect=sqlite3.OperationalError("disk I/O error"))):
                c = s.conn()
                got["mode"] = c.execute("PRAGMA journal_mode").fetchone()[0].lower()
                s.close()
        t = threading.Thread(target=other)
        t.start()
        t.join()
        self.assertEqual(got["mode"], "wal")
        self.assertTrue(s.wal)
        self.assertTrue(D.status(self.sd)["wal"])
        self.assertEqual(s.conn().execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

    def test_only_a_lock_or_busy_answer_counts_as_a_lock(self):
        for m in ("database is locked", "database table is locked", "database is busy"):
            self.assertTrue(D._locked(sqlite3.OperationalError(m)), m)
        for m in ("locking protocol", "disk I/O error", "unable to open database file"):
            self.assertFalse(D._locked(sqlite3.OperationalError(m)), m)

    def test_wal_by_default(self):
        st = D.status(self.sd)
        self.assertTrue(st["ok"] and st["wal"], st)
        self.assertEqual(S.state_db_words(st), "SQLite database (write-ahead log)")
        self.assertEqual(S.state_db_words({"ok": False}), "not in use: the files are read, as before")


class Backup(Base):
    def test_a_backup_is_a_readable_point_in_time_copy_and_old_ones_go(self):
        j = T.Journal(os.path.join(self.jd, "actions-20261207.jsonl"))
        for i in range(5):
            j.write("r", "PUT", f"/m/{i}", {}, phase="ok")
        for day in range(1, 6):
            dest = D.backup(self.sd, keep=3, now=datetime.datetime(2026, 12, day))
        self.assertTrue(dest.endswith("optimizearr-20261205.db"))
        c = sqlite3.connect(dest)
        self.assertEqual(c.execute("SELECT count(*) FROM lines").fetchone()[0], 5)
        self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        c.close()
        self.assertEqual(sorted(os.listdir(os.path.join(self.sd, D.BACKUP_DIR))),
                         ["optimizearr-20261203.db", "optimizearr-20261204.db", "optimizearr-20261205.db"])

    def test_backup_uses_the_sqlite_backup_api(self):
        T.Journal(os.path.join(self.jd, "actions-20261207.jsonl")).write("r", "PUT", "/m", {}, phase="ok")
        s = D.get(self.sd)
        calls = []
        real = s.conn()

        class Spy:
            def __getattr__(self, k):
                return getattr(real, k)

            def backup(self, dst, **kw):
                calls.append(dst)
                return real.backup(dst, **kw)
        with mock.patch.object(s, "conn", return_value=Spy()):
            self.assertIsNotNone(D.backup(self.sd))
        self.assertEqual(len(calls), 1)


class Retention(Base):
    def test_rows_an_undo_may_read_are_kept(self):
        now = datetime.datetime(2026, 12, 17)
        rel = "journals/leaving-soon-20261110-030000.jsonl"            # 37 days old
        self.write_file(rel, [row(1)])
        self.assertEqual(len(D.read_lines(self.sd, rel)), 1)
        self.assertFalse(D.forget_file(self.sd, rel, datetime.datetime(2026, 11, 10, 3), now))     # file still there
        os.remove(os.path.join(self.sd, rel))
        self.assertFalse(S.forget_journal_rows(self.sd, os.path.join(self.sd, rel), now))       # under 60 days
        self.assertEqual(len(self.db_rows(rel)), 1)
        old = "journals/leaving-soon-20260901-030000.jsonl"
        self.write_file(old, [row(2)])
        D.read_lines(self.sd, old)
        os.remove(os.path.join(self.sd, old))
        self.assertTrue(S.forget_journal_rows(self.sd, os.path.join(self.sd, old), now))
        self.assertEqual(self.db_rows(old), [])
        self.assertEqual(len(self.db_rows(rel)), 1)

    def test_rows_of_a_file_gone_before_60_days_go_once_they_are_60_days_old(self):
        # a backup folder is removed by count (about 20 days): forget_file was asked then and kept its rows; the
        # nightly housekeep drops them once they are past UNDO_KEEP_DAYS, as no reader can reach a gone file
        rel = "apply-20261001-020000/journal.jsonl"
        self.write_file(rel, [row(1, at="2026-10-01T02:00:01")])
        keep = "journals/actions-20261201.jsonl"                 # still there: never dropped, however old
        self.write_file(keep, [row(2, at="2026-01-01T00:00:00")])
        young = "apply-20261201-020000/journal.jsonl"            # gone, but under 60 days
        self.write_file(young, [row(3, at="2026-12-01T02:00:01")])
        for r in (rel, keep, young):
            D.read_lines(self.sd, r)
        for d in ("apply-20261001-020000", "apply-20261201-020000"):
            os.remove(os.path.join(self.sd, d, "journal.jsonl"))
            os.rmdir(os.path.join(self.sd, d))
        self.assertFalse(D.forget_file(self.sd, rel, datetime.datetime(2026, 10, 1, 2), datetime.datetime(2026, 10, 21)))
        self.assertEqual(D.forget_gone(self.sd, datetime.datetime(2026, 11, 15)), [])        # 45 days: kept
        self.assertEqual(len(self.db_rows(rel)), 1)
        self.assertEqual(D.forget_gone(self.sd, datetime.datetime(2026, 12, 17)), [rel])
        self.assertEqual(self.db_rows(rel), [])
        self.assertEqual(len(self.db_rows(keep)), 1)
        self.assertEqual(len(self.db_rows(young)), 1)
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        self.assertIsNone(c.execute("SELECT 1 FROM files WHERE file=?", (rel,)).fetchone())
        c.close()
        self.assertEqual(D.forget_gone(self.sd, datetime.datetime(2026, 12, 17)), [])
        # housekeep runs it every night, retention set or not
        self.write_file("apply-20260901-020000/journal.jsonl", [row(4, at="2026-09-01T02:00:01")])
        D.read_lines(self.sd, "apply-20260901-020000/journal.jsonl")
        os.remove(os.path.join(self.sd, "apply-20260901-020000", "journal.jsonl"))
        svc = types.SimpleNamespace(state_dir=self.sd, svc={}, clock=lambda: datetime.datetime(2026, 12, 17, 4),
                                    log=lambda n: types.SimpleNamespace(write=lambda t: None), state_size=None)
        S.Service.housekeep(svc)
        self.assertEqual(self.db_rows("apply-20260901-020000/journal.jsonl"), [])

    def test_housekeep_removes_old_journals_from_both_and_takes_a_backup(self):
        now = datetime.datetime(2026, 12, 17, 4)
        rel = "journals/actions-20260801.jsonl"
        self.write_file(rel, [row(1)])
        young = "journals/actions-20261201.jsonl"
        self.write_file(young, [row(2)])
        D.migrate(self.sd)
        svc = types.SimpleNamespace(state_dir=self.sd, svc={"retention": dict(S.RETENTION_DEFAULT, journals_days=30)},
                                    clock=lambda: now, log=lambda n: types.SimpleNamespace(write=lambda t: None),
                                    state_size=None)
        gone = S.Service.housekeep(svc)
        self.assertEqual(gone, [rel])
        self.assertEqual(self.db_rows(rel), [])
        self.assertEqual(len(self.db_rows(young)), 1)
        self.assertTrue(os.path.exists(os.path.join(self.sd, D.BACKUP_DIR, "optimizearr-20261217.db")))


class Snapshots(Base):
    def db_snapshots(self):
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        try:
            return c.execute("SELECT count(*) FROM snapshots").fetchone()[0]
        finally:
            c.close()

    def test_snapshots_stay_in_their_files(self):
        self.assertIsNotNone(D.get(self.sd))
        model = types.SimpleNamespace(state_dir=self.sd)
        T.write_snapshot(model, "snapshot-files.json.gz", {"radarr": {"files": [{"title": "Heat"}]}})
        T.write_storage_files(model, [{"lib": "radarr", "size": 5}])
        self.assertEqual(T.read_snapshot(self.sd, "snapshot-files.json.gz")["instances"]["radarr"]["files"],
                         [{"title": "Heat"}])
        self.assertEqual(T.read_storage_files(self.sd)["files"], [{"lib": "radarr", "size": 5}])
        self.assertEqual(self.db_snapshots(), 0)
        self.assertFalse(D.put_snapshot(self.sd, "snapshot-files.json.gz"))
        self.assertIsNone(D.read_snapshot(self.sd, "snapshot-files.json.gz"))

    def test_a_database_an_earlier_build_filled_is_emptied_and_still_read(self):
        model = types.SimpleNamespace(state_dir=self.sd)
        T.write_snapshot(model, "snapshot-files.json.gz", {"radarr": {"files": [{"title": "Heat"}]}})
        D.get(self.sd)
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        c.execute("INSERT INTO snapshots(name, file_key, at, data) VALUES(?,?,?,?)",
                  ("snapshot-files.json.gz", "1:2", "2026-12-01T00:00:00", sqlite3.Binary(b"x" * 100000)))
        c.commit()
        c.close()
        # read from the file while the old rows are there (they are never served)
        self.assertEqual(T.read_snapshot(self.sd, "snapshot-files.json.gz")["instances"]["radarr"]["files"],
                         [{"title": "Heat"}])
        self.assertEqual(D.migrate(self.sd)["snapshots_dropped"], 1)
        self.assertEqual(self.db_snapshots(), 0)
        self.assertEqual(D.migrate(self.sd)["snapshots_dropped"], 0)
        self.assertEqual(T.read_snapshot(self.sd, "snapshot-files.json.gz")["instances"]["radarr"]["files"],
                         [{"title": "Heat"}])

    def test_a_newer_file_wins(self):
        model = types.SimpleNamespace(state_dir=self.sd)
        T.write_snapshot(model, "snapshot-files.json.gz", {"a": {}})
        os.environ[D.ENV] = "0"                          # an older version writes the file only
        T.write_snapshot(model, "snapshot-files.json.gz", {"b": {}})
        st = os.stat(os.path.join(self.sd, "snapshot-files.json.gz"))
        os.utime(os.path.join(self.sd, "snapshot-files.json.gz"), ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
        os.environ[D.ENV] = "1"
        self.assertEqual(list(T.read_snapshot(self.sd, "snapshot-files.json.gz")["instances"]), ["b"])


TITLES = [("Spider-Man", 2002), ("Amélie", 2001), ("The Thing", 1982), ("Brotherhood", 2016), ("Beavis and Butt-Head", 1993),
          ("東京物語", 1953), ("Heat", 1995), ("Straße", 2010), ("Up", 2009)]


class Find(Base):
    def setUp(self):
        super().setUp()
        files = [{"item": i + 1, "title": t, "year": y, "size": 10, "codec": "x265"} for i, (t, y) in enumerate(TITLES)]
        T.write_snapshot(types.SimpleNamespace(state_dir=self.sd), "snapshot-files.json.gz",
                         {"radarr": {"app": "radarr", "files": files}})

    def stub(self):
        st = types.SimpleNamespace(state_dir=self.sd, find_lock=threading.Lock(), find_cache=(None, None))
        st._files_snapshot = lambda: S.Service._files_snapshot(st)
        st.find_index = lambda: S.Service.find_index(st)
        return st

    QUERIES = ("spider", "spiderman", "spider man", "amelie", "the", "butthead", "物語", "strasse", "ß", "heat 1995",
               "up", "1982", "nothing here", "th")

    def results(self):
        st = self.stub()
        return {q: S.Service.find_titles(st, q) for q in self.QUERIES}

    def test_search_finds_what_the_file_index_finds(self):
        os.environ[D.ENV] = "0"
        want = self.results()
        os.environ[D.ENV] = "1"
        self.assertEqual(self.results(), want)          # builds and stores the index on the way
        self.assertEqual(self.results(), want)          # now from the database
        self.assertEqual(want["spiderman"][1], 1)
        self.assertEqual(want["the"][1], 1)             # The Thing, not Brotherhood
        self.assertTrue(D.get(self.sd).fts)

    def test_like_fallback_without_fts5(self):
        os.environ[D.ENV] = "0"
        want = self.results()
        os.environ[D.ENV] = "1"
        D.reset()
        with mock.patch.object(D, "_fts_trigram", return_value=False):
            self.assertFalse(D.get(self.sd).fts)
            self.assertEqual(self.results(), want)
            self.assertEqual(self.results(), want)

    def test_the_index_comes_from_the_database_without_reading_the_snapshot(self):
        self.stub().find_index()
        st = self.stub()
        st._files_snapshot = mock.Mock(side_effect=AssertionError("read the snapshot"))
        self.assertEqual(len(S.Service.find_index(st)), len(TITLES))

    def test_a_new_snapshot_is_indexed_again(self):
        self.stub().find_index()
        T.write_snapshot(types.SimpleNamespace(state_dir=self.sd), "snapshot-files.json.gz",
                         {"radarr": {"app": "radarr", "files": [{"item": 99, "title": "Ronin", "year": 1998}]}})
        st = self.stub()
        self.assertEqual([t["title"] for t in S.Service.find_index(st)], ["Ronin"])
        self.assertEqual(S.Service.find_titles(st, "heat")[1], 0)


class Image(unittest.TestCase):
    def test_the_image_ships_statedb(self):
        with open(os.path.join(ROOT, "Dockerfile")) as fh:
            df = fh.read()
        self.assertRegex(df, r"(?m)^COPY [^\n]*\bstatedb\.py\b")
        self.assertIn("/app/statedb.py", df)


if __name__ == "__main__":
    unittest.main()
