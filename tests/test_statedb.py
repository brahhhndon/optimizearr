"""The state database (statedb.py, 1.1.0): one SQLite file under the state folder for Find's title index. Up to 1.2.12
it also held a second copy of the journals and the Trends history: the start empties it (1.3.0), every reader has always
had the files, and an earlier version fills it again. Any database failure behaves as 1.0.10. Offline.
Run: python3 -m unittest tests.test_statedb -v"""
import datetime, json, os, sqlite3, subprocess, sys, tempfile, threading, time, types, unittest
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

    def raw(self):
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        self.addCleanup(c.close)
        return c

    def counts(self):
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        try:
            return {t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("lines", "files", "snapshots")}
        finally:
            c.close()

    def fill_as_before(self, *rels, times=1):
        """the second copy as 1.2.12 left it: each line keyed by its offset, how far each file was copied, "migrated" """
        self.assertIsNotNone(D.get(self.sd))
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        for rel in rels:
            for k in range(times):
                pos = 0
                with open(os.path.join(self.sd, rel), "rb") as fh:
                    for raw in fh:
                        c.execute("INSERT INTO lines(file, off, end, at, phase, row) VALUES(?,?,?,?,?,?)",
                                  (f"{rel}{k or ''}", pos, pos + len(raw), None, None, raw.decode().rstrip("\n")))
                        pos += len(raw)
                c.execute("INSERT INTO files(file, synced) VALUES(?, ?)", (f"{rel}{k or ''}", pos))
        c.execute("INSERT INTO snapshots(name, file_key, at, data) VALUES('snapshot-files.json.gz', '1:2', NULL, x'00')")
        c.execute("INSERT INTO meta(k, v) VALUES('migrated', '2026-12-01T00:00:00')")
        c.commit()
        c.close()

    def file_rows(self, rel):
        with open(os.path.join(self.sd, rel)) as fh:
            return [json.loads(x) for x in fh]


class DropCopies(Base):
    """1.3.0 (137): the start empties the second copy, all of it or nothing, and never touches the log files"""

    RELS = ("journals/actions-20261201.jsonl", "journals/sweep-20261201-030000.jsonl", "history/2026-12.jsonl",
            "apply-20261201-020000/journal.jsonl")
    EMPTY = {"lines": 0, "files": 0, "snapshots": 0}

    def setUp(self):
        super().setUp()
        for i, rel in enumerate(self.RELS):
            self.write_file(rel, [row(i, "attempt"), row(i)])
        self.before = self.tree()

    def tree(self):
        out = {}
        for d, _, files in os.walk(self.sd):
            for f in files:
                if not f.startswith(D.DB_NAME):
                    with open(os.path.join(d, f), "rb") as fh:
                        out[os.path.join(d, f)] = fh.read()
        return out

    def tearDown(self):
        self.assertEqual(self.tree(), self.before)                  # no log file changed, came or went
        super().tearDown()

    def migrated(self):
        return self.raw().execute("SELECT count(*) FROM meta WHERE k='migrated'").fetchone()[0]

    def titles(self):
        D.put_titles(self.sd, "K", [{"lib": "radarr", "item": 1, "title": "Heat", "flat": "heat"}])

    def test_all_of_it_goes_and_finds_titles_stay(self):
        self.titles()
        self.fill_as_before(*self.RELS)
        self.assertEqual(self.counts(), {"lines": 8, "files": 4, "snapshots": 1})
        self.assertTrue(D.drop_copies(self.sd))
        self.assertEqual((self.counts(), self.migrated()), (self.EMPTY, 0))
        self.assertEqual([t["title"] for t in D.titles(self.sd, "K")], ["Heat"])
        self.assertIs(D.drop_copies(self.sd), False)                 # nothing left to empty
        self.assertEqual(self.raw().execute("PRAGMA user_version").fetchone()[0], 1)       # an earlier version opens it

    def test_the_file_gets_smaller(self):
        self.write_file(self.RELS[0], [row(1, old="x" * 6000)] * 300)
        self.before = self.tree()
        self.titles()
        self.fill_as_before(self.RELS[0], times=3)
        db = os.path.join(self.sd, D.DB_NAME)
        self.raw().execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        self.assertGreater(os.path.getsize(db), 5 << 20)
        self.assertTrue(D.drop_copies(self.sd))
        self.assertLess(os.path.getsize(db), 1 << 20)
        self.assertEqual(os.path.getsize(db + "-wal"), 0)

    def test_each_of_the_four_alone_is_reason_enough(self):
        for q in ("INSERT INTO lines(file, off, end, row) VALUES('a', 0, 1, 'x')", "INSERT INTO files(file, synced) VALUES('a', 9)",
                  "INSERT INTO snapshots(name, file_key, data) VALUES('a', '1:2', x'00')",
                  "INSERT INTO meta(k, v) VALUES('migrated', 'x')"):
            with self.subTest(q=q):
                self.assertIsNotNone(D.get(self.sd))
                c = self.raw()
                c.execute(q)
                c.commit()
                self.assertTrue(D.drop_copies(self.sd))
                self.assertEqual((self.counts(), self.migrated()), (self.EMPTY, 0))

    def failing(self, word):
        """the store's connection, which fails at the first statement that starts with word"""
        s = D.get(self.sd)
        real = s.conn()

        class Conn:
            def __getattr__(self, k):
                return getattr(real, k)

            def execute(self, sql, *a):
                if sql.startswith(word):
                    raise sqlite3.OperationalError("database or disk is full")
                return real.execute(sql, *a)
        return mock.patch.object(s, "conn", return_value=Conn())

    def test_cut_off_at_any_step_nothing_is_half_done(self):
        """with the rows gone and `files` left, an earlier version would take its copy for whole and show nothing"""
        self.fill_as_before(*self.RELS)
        full = self.counts()
        for word in ("BEGIN IMMEDIATE", "DELETE FROM lines", "DELETE FROM files", "DELETE FROM snapshots", "DELETE FROM meta",
                     "COMMIT"):
            with self.subTest(at=word):
                with self.failing(word):
                    self.assertIsNone(D.drop_copies(self.sd))
                self.assertEqual((self.counts(), self.migrated()), (full, 1))
                self.assertFalse(D.get(self.sd).conn().in_transaction)
        self.assertTrue(D.drop_copies(self.sd))                      # the next start
        self.assertEqual((self.counts(), self.migrated()), (self.EMPTY, 0))

    def test_a_process_killed_in_the_middle_leaves_all_or_nothing(self):
        self.fill_as_before(*self.RELS)
        full = self.counts()
        code = ("import os, sys\nsys.path.insert(0, sys.argv[1])\nimport statedb as D\ns = D.get(sys.argv[2])\nreal = s.conn()\n"
                "class C:\n"
                "    def __getattr__(self, k): return getattr(real, k)\n"
                "    def execute(self, sql, *a):\n"
                "        if sql.startswith(sys.argv[3]): os._exit(9)\n"
                "        return real.execute(sql, *a)\n"
                "s.conn = C\nD.drop_copies(sys.argv[2])\n")
        for word, want in (("DELETE FROM snapshots", full), ("COMMIT", full), ("VACUUM", self.EMPTY)):
            with self.subTest(at=word):
                p = subprocess.run([sys.executable, "-c", code, ROOT, self.sd, word], env=dict(os.environ, **{D.ENV: "1"}),
                                   timeout=60)
                self.assertEqual(p.returncode, 9)
                self.assertEqual((self.counts(), self.migrated()), (want, 1 if want is full else 0))
        self.assertIs(D.drop_copies(self.sd), False)

    def test_no_room_to_make_the_file_smaller_is_tried_again(self):
        self.write_file(self.RELS[0], [row(1, old="x" * 6000)] * 400)
        self.before = self.tree()
        self.fill_as_before(self.RELS[0])
        db = os.path.join(self.sd, D.DB_NAME)
        with self.failing("VACUUM"):
            self.assertTrue(D.drop_copies(self.sd))                  # the rows are gone all the same
        self.assertEqual(self.counts(), self.EMPTY)
        self.raw().execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        self.assertGreater(os.path.getsize(db), 2 << 20)
        self.assertIs(D.drop_copies(self.sd), False)
        self.assertLess(os.path.getsize(db), 1 << 20)

    def test_a_lock_waits_for_the_next_start(self):
        self.fill_as_before(*self.RELS)
        D.get(self.sd).conn().execute("PRAGMA busy_timeout=20")
        c = self.raw()
        c.execute("BEGIN IMMEDIATE")
        self.assertIsNone(D.drop_copies(self.sd))
        c.rollback()
        self.assertTrue(D.drop_copies(self.sd))

    def test_off_or_newer_nothing_is_touched(self):
        rows = S.journal_rows(self.sd)[0]
        self.assertTrue(rows)
        self.fill_as_before(*self.RELS)
        full = self.counts()
        os.environ[D.ENV] = "0"
        self.assertIsNone(D.drop_copies(self.sd))
        os.environ[D.ENV] = "1"
        c = self.raw()
        c.execute(f"PRAGMA user_version={D.SCHEMA_VERSION + 1}")
        c.commit()
        D.reset()
        self.assertIsNone(D.drop_copies(self.sd))
        self.assertFalse(D.status(self.sd)["ok"])
        self.assertEqual(self.counts(), full)
        self.assertEqual(S.journal_rows(self.sd)[0], rows)

    def test_the_start_does_it_before_the_page_and_the_scheduler(self):
        src = _testenv.getsource(S.main)
        at = src.index("statedb.at_start(svc.state_dir)")
        for later in ("make_server(", "srv.serve_forever", "svc.tick()"):
            self.assertLess(at, src.index(later), later)


class NothingIsCopied(Base):
    def test_no_journal_no_history_and_no_snapshot_goes_in(self):
        self.assertIsNotNone(D.get(self.sd))
        model = types.SimpleNamespace(state_dir=self.sd)
        T.Journal(os.path.join(self.jd, "actions-20261202.jsonl")).write("radarr", "PUT", "/movie/1", {"id": 1}, phase="ok")
        T.SummaryJournal(os.path.join(self.jd, "sweep-20261202-030000.jsonl")).write(
            "sonarr", "POST", "/release", {"guid": "secret", "indexerId": 3}, phase="attempt", kind="pack-first")
        T.Journal(os.path.join(self.sd, "pre-apply-20261203-010000", "journal.jsonl")).write("r", "PUT", "/x", {})
        T.write_snapshot(model, "snapshot-files.json.gz", {"radarr": {"files": [{"title": "Heat"}]}})
        T.write_storage_files(model, [{"lib": "radarr", "size": 5}])
        self.assertEqual(self.counts(), DropCopies.EMPTY)
        self.assertEqual(T.read_snapshot(self.sd, "snapshot-files.json.gz")["instances"]["radarr"]["files"], [{"title": "Heat"}])
        self.assertEqual(T.read_storage_files(self.sd)["files"], [{"lib": "radarr", "size": 5}])

    def test_arrtool_never_opens_it(self):
        """every journal class is arrtool's, and arrtool doesn't know the database any more"""
        self.assertFalse(hasattr(T, "statedb"))
        self.assertNotRegex(_testenv.arrtool_source(), r"import statedb|\bstatedb\.(?!py\b)|optimizearr\.db")

    def test_the_attempt_row_is_in_the_file_before_the_write_is_sent(self):
        seen, path = [], os.path.join(self.jd, "actions-20261203.jsonl")

        class Cli:
            journal = None

            def post(self, p, body):
                with open(path) as fh:
                    seen.append([json.loads(x)["phase"] for x in fh])
                return {"ok": True}
        T.journaled_write(Cli(), T.Journal(path), "sonarr", "POST", "/command", {"name": "RefreshSeries"})
        self.assertEqual(seen, [["attempt"]])
        self.assertEqual([r["phase"] for r in self.file_rows("journals/actions-20261203.jsonl")], ["attempt", "ok"])

    def test_housekeep_makes_no_copy_and_removes_old_journals(self):
        now = datetime.datetime(2026, 12, 17, 4)
        rel, young = "journals/actions-20260801.jsonl", "journals/actions-20261201.jsonl"
        self.write_file(rel, [row(1)])
        self.write_file(young, [row(2)])
        svc = types.SimpleNamespace(state_dir=self.sd, svc={"retention": dict(S.RETENTION_DEFAULT, journals_days=30)},
                                    clock=lambda: now, log=lambda n: types.SimpleNamespace(write=lambda t: None),
                                    state_size=None, lock=threading.RLock(), housekept={"at": "2026-12-16T04:00:00"})
        self.assertEqual(S.Service.housekeep(svc), [rel])
        self.assertTrue(os.path.exists(os.path.join(self.sd, young)))
        self.assertFalse(os.path.exists(os.path.join(self.sd, "db-backups")))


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

    def test_a_wrong_row_in_the_database_never_wins(self):
        """1.3.0 (C13-1): the database's rows, copied in, then changed there; the files stay as they were"""
        q = {"src": "/m/a.mkv", "dst": "/q/a.mkv", "batch": "b9", "kept_files": ["/m/b.mkv"]}
        self.write_file(self.rel, [row(3, quarantine=q)])
        hist = "history/2026-12.jsonl"
        self.write_file(hist, [{"at": "2026-12-05T03:00:00", "instance": "radarr", "files": 10, "free_bytes": 500}])
        self.fill_as_before(self.rel, hist)
        with sqlite3.connect(os.path.join(self.sd, D.DB_NAME)) as c:
            for a, b in (("/movie/", "/wrong/"), ('"batch": "b', '"batch": "x'), ("/m/b.mkv", "/m/z.mkv"),
                         ('"files": 10', '"files": 77'), ('"free_bytes": 500', '"free_bytes": 900')):
                c.execute("UPDATE lines SET row=replace(row, ?, ?)", (a, b))
        c.close()
        self.assertIn("/wrong/", self.raw().execute("SELECT row FROM lines WHERE file=?", (self.rel,)).fetchone()[0])      # the copy is wrong
        self.assertEqual({r["path"][:7] for r in S.journal_rows(self.sd)[0]}, {"/movie/"})
        self.assertEqual({q["batch"] for _, q in T.journal_rows(self.jd, "qbit", interrupted=True)}, {"b1", "b2"})
        self.assertEqual(T.quarantine_kept(self.jd)["/q/a.mkv"]["kept_files"], ["/m/b.mkv"])
        now = datetime.datetime(2026, 12, 10)
        self.assertEqual([r["files"] for r in S.load_history(self.sd, 30, now)], [10])
        self.assertEqual([r[1] for r in T.free_readings(self.sd, now - datetime.timedelta(days=30))["radarr"]], [500])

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
        for how in (mock.Mock(return_value=False),
                                 mock.Mock(side_effect=sqlite3.OperationalError("locking protocol"))):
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
                self.assertTrue(D.put_titles(self.sd, "K", [{"title": "Heat", "flat": "heat"}]))
                self.assertEqual(len(D.titles(self.sd, "K")), 1)

    def test_a_lock_is_not_a_network_share(self):
        # "database is locked" past the busy timeout: that connect fails (the files are read this time), never
        # DELETE mode and never "local storage is recommended"
        with mock.patch.object(D, "_set_wal", mock.Mock(side_effect=sqlite3.OperationalError("database is locked"))):
            self.assertIsNone(D.get(self.sd))
            st = D.status(self.sd)
        self.assertFalse(st["ok"])
        self.assertNotIn("Local storage", st["why"])
        self.assertIn("database is locked", st["why"])
        self.assertIsNone(D.titles(self.sd, "K"))                 # the caller reads the last audit's list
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

    def test_sqlites_code_decides_before_its_words(self):
        for code, words, locked in ((sqlite3.SQLITE_BUSY, "x", True), (sqlite3.SQLITE_LOCKED, "x", True),
                                    (sqlite3.SQLITE_BUSY_RECOVERY, "x", True),                # an extended code
                                    (sqlite3.SQLITE_IOERR, "database is locked", False),
                                    (sqlite3.SQLITE_PROTOCOL, "locking protocol", False)):
            e = sqlite3.OperationalError(words)
            e.sqlite_errorcode = code
            self.assertIs(D._locked(e), locked, code)

    def test_a_real_lock_carries_the_code(self):
        p = os.path.join(self.sd, "held.db")
        a, b = (sqlite3.connect(p, timeout=0, isolation_level=None) for _ in "ab")
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        a.execute("BEGIN EXCLUSIVE")
        with self.assertRaises(sqlite3.OperationalError) as cm:
            b.execute("CREATE TABLE t(x)")
        self.assertIsNotNone(cm.exception.sqlite_errorcode)
        self.assertTrue(D._locked(cm.exception))

    def test_wal_by_default(self):
        st = D.status(self.sd)
        self.assertTrue(st["ok"] and st["wal"], st)
        self.assertEqual(S.state_db_words(st), "SQLite database (write-ahead log)")
        self.assertEqual(S.state_db_words({"ok": False}), "not in use: Find reads the last audit's list")


class Damaged(Base):
    """1.3.0: a damaged file is set aside whole at the start, and only then; nothing but Find's titles is built again"""

    def setUp(self):
        super().setUp()
        self.log = self.write_file("journals/actions-20261201.jsonl", [row(1)])
        self.db = os.path.join(self.sd, D.DB_NAME)
        D.put_titles(self.sd, "K", [{"lib": "radarr", "item": i, "title": f"T{i}", "flat": f"title {i}"} for i in range(3000)])
        D.get(self.sd).conn().execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        D.reset()

    def names(self):
        return sorted(f for f in os.listdir(self.sd) if ".damaged" in f)

    def harm(self, at, data):
        with open(self.db, "r+b") as fh:
            fh.seek(at)
            fh.write(data)
        with open(self.db, "rb") as fh:
            return fh.read()

    def test_a_whole_one_stays(self):
        self.assertIsNone(D.at_start(self.sd))
        self.assertEqual(len(D.titles(self.sd, "K")), 3000)
        self.assertEqual(self.names(), [])

    def test_no_database_at_all_and_damage_inside(self):
        for at, data, opens in ((0, b"not a database", False), (4096 * 3, b"\xff" * 4096 * 20, True)):
            with self.subTest(opens=opens):
                D.reset()
                for f in os.listdir(self.sd):
                    if f.startswith(D.DB_NAME):
                        os.remove(os.path.join(self.sd, f))
                D.put_titles(self.sd, "K", [{"title": f"T{i}", "flat": f"title {i}"} for i in range(3000)])
                D.get(self.sd).conn().execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
                D.reset()
                bad = self.harm(at, data)
                self.assertEqual(D.get(self.sd) is not None, opens)
                D.reset()
                self.assertEqual(D.at_start(self.sd), "optimizearr.db.damaged")
                with open(os.path.join(self.sd, "optimizearr.db.damaged"), "rb") as fh:
                    self.assertEqual(fh.read(), bad)                 # whole, for whoever wants to look
                self.assertTrue(D.status(self.sd)["ok"])
                self.assertIsNone(D.titles(self.sd, "K"))            # Find builds it again from the audit's list
                self.assertTrue(D.put_titles(self.sd, "K", [{"title": "Heat", "flat": "heat"}]))
                self.assertIsNone(D.at_start(self.sd))
                self.assertEqual(len(D.titles(self.sd, "K")), 1)
                self.assertEqual(len(self.file_rows("journals/actions-20261201.jsonl")), 1)

    def test_a_damaged_search_index_counts_too(self):
        c = self.raw()
        c.execute("DELETE FROM titles_fts_data WHERE id > 10")
        c.commit()
        self.assertEqual(D.at_start(self.sd), "optimizearr.db.damaged")

    def test_a_lock_a_full_disk_a_read_error_and_a_newer_version_move_nothing(self):
        for code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_READONLY,
                     None):
            e = sqlite3.OperationalError("file is not a database")               # the code decides, never the words
            if code is not None:
                e.sqlite_errorcode = code
            with self.subTest(code=code):
                D.reset()
                with mock.patch.object(D, "Store", side_effect=e):
                    self.assertIsNone(D.at_start(self.sd))
                D.reset()
                s, real = D.get(self.sd), D.get(self.sd).conn()
                fails = types.SimpleNamespace(execute=mock.Mock(side_effect=e), in_transaction=False)
                with mock.patch.object(s, "conn", return_value=fails):
                    self.assertIsNone(D.at_start(self.sd))
                self.assertEqual(self.names(), [])
        real.execute(f"PRAGMA user_version={D.SCHEMA_VERSION + 1}")
        D.reset()
        self.assertIsNone(D.at_start(self.sd))
        self.assertEqual(self.names(), [])
        self.assertIn("newer version", D.status(self.sd)["why"])

    def test_no_more_than_three_are_kept(self):
        for name in ("optimizearr.db.damaged", "optimizearr.db.damaged-2", "optimizearr.db.damaged-3", ""):
            D.reset()
            self.harm(0, b"not a database")
            self.assertEqual(D.at_start(self.sd), name)
        self.assertFalse(D.status(self.sd)["ok"])                    # the fourth stays where it is; the files are read
        self.assertEqual(self.names(), ["optimizearr.db.damaged", "optimizearr.db.damaged-2", "optimizearr.db.damaged-3"])
        self.assertTrue(os.path.exists(self.db))
        self.assertIn("delete the optimizearr.db.damaged files", D.status(self.sd)["why"])
        self.assertIsNone(D.get(self.sd))                            # and isn't opened again until the next start
        self.assertEqual(len(S.journal_rows(self.sd)[0]), 1)

    def test_cut_off_between_two_renames(self):
        """SQLite usually ends the side files itself; one that is there goes first, so never a new file beside an old -wal"""
        for x in ("-wal", "-shm"):
            with open(self.db + x, "wb") as fh:
                fh.write(b"old")
        real = os.rename

        def once(a, b):
            if a == self.db:
                raise OSError(5, "cut off")
            real(a, b)
        with mock.patch.object(D.os, "rename", once):
            self.assertRaises(OSError, D._set_aside, self.sd)
        self.assertEqual(self.names(), ["optimizearr.db.damaged-shm", "optimizearr.db.damaged-wal"])
        self.assertEqual([f for f in os.listdir(self.sd) if f.startswith(D.DB_NAME) and "damaged" not in f], [D.DB_NAME])
        self.assertEqual(D._set_aside(self.sd), "optimizearr.db.damaged-2")
        self.assertFalse(os.path.exists(self.db))

    def test_a_changed_title_makes_find_build_its_list_again(self):
        c = self.raw()
        for q in ("UPDATE titles SET title='Wrong' WHERE id=7", "UPDATE titles SET flat='wrong' WHERE id=7",
                  "DELETE FROM titles WHERE id=7", "DELETE FROM meta WHERE k='titles_sum'"):
            with self.subTest(q=q):
                D.put_titles(self.sd, "K", [{"title": f"T{i}", "year": "1995", "flat": f"title {i}"} for i in range(9)])
                self.assertEqual(len(D.titles(self.sd, "K")), 9)
                c.execute(q)
                c.commit()
                self.assertIsNone(D.titles(self.sd, "K"))
                self.assertTrue(D.status(self.sd)["ok"])

    def test_damage_found_while_in_use_waits_for_the_next_start(self):
        s = D.get(self.sd)
        e = sqlite3.DatabaseError("database disk image is malformed")
        e.sqlite_errorcode = sqlite3.SQLITE_CORRUPT
        with mock.patch.object(s, "titles", side_effect=e):
            self.assertIsNone(D.titles(self.sd, "K"))
        self.assertFalse(D.status(self.sd)["ok"])
        self.assertIn("next start", D.status(self.sd)["why"])
        self.assertEqual(self.names(), [])


class OldCopies(Base):
    """the nightly copies up to 1.2.12 made go 30 days after their date (the owner's yes, 2026-12-30), nothing else does"""

    def setUp(self):
        super().setUp()
        self.d = os.path.join(self.sd, "db-backups")
        os.makedirs(self.d)

    def put(self, *names):
        for n in names:
            with open(os.path.join(self.d, n), "w") as fh:
                fh.write("x")

    @staticmethod
    def nights(last, n=400, step=1):
        return [last - datetime.timedelta(days=step * i) for i in range(n)]

    def test_a_clock_far_ahead_that_stays_there(self):
        """29 good nights, then the clock is years ahead for good: only the days that passed count"""
        self.put("optimizearr-20261201.db")
        ran = self.nights(datetime.datetime(2026, 12, 30, 4), 40)
        ahead = datetime.datetime(2031, 6, 1, 4)
        self.assertEqual(D.drop_old_copies(self.sd, ahead, ran), [])
        self.assertEqual(D.drop_old_copies(self.sd, ahead + datetime.timedelta(days=1), [*ran, ahead]), [])
        later = ahead + datetime.timedelta(days=3)
        self.assertEqual(D.drop_old_copies(self.sd, later, ran + self.nights(later, 4)), ["optimizearr-20261201.db"])

    def test_weekly_audits_count_and_no_record_removes_nothing(self):
        now = datetime.datetime(2027, 1, 6, 4)
        self.put("optimizearr-20261201.db")
        self.assertEqual(D.drop_old_copies(self.sd, now, []), [])
        self.assertEqual(D.drop_old_copies(self.sd, now, self.nights(now, 9, 7)), ["optimizearr-20261201.db"])

    def test_by_the_date_in_the_name(self):
        now = datetime.datetime(2027, 1, 31, 4)
        old, young = ["optimizearr-20261229.db", "optimizearr-20261231.db"], ["optimizearr-20270101.db", "optimizearr-20281201.db"]
        other = ["optimizearr-20201399.db", "optimizearr-20201201.db.bak", "my-optimizearr-20201201.db", "optimizearr-2020120.db",
                 "Optimizearr-20201201.db", "optimizearr-20201201.db\n", "optimizearr-\u0662\u0660201201.db", "optimizearr-202012011.db",
                 "optimizearr-20201201-1.db", "optimizearr-20201201.db-wal", "notes.txt"]
        self.put(*old, *young, *other)
        os.makedirs(os.path.join(self.d, "optimizearr-20200101.db"))                          # a folder, not a copy
        outside = os.path.join(self.sd, "outside.db")
        with open(outside, "w") as fh:
            fh.write("x")
        os.symlink(outside, os.path.join(self.d, "optimizearr-20200102.db"))
        self.assertEqual(D.drop_old_copies(self.sd, now, self.nights(now)), old)
        self.assertEqual(sorted(os.listdir(self.d)), sorted(young + other + ["optimizearr-20200101.db", "optimizearr-20200102.db"]))
        self.assertTrue(os.path.exists(outside))

    def test_the_empty_folder_goes_with_the_last_one(self):
        self.put("optimizearr-20261201.db")
        self.assertEqual(D.drop_old_copies(self.sd, datetime.datetime(2026, 12, 31), self.nights(datetime.datetime(2027, 1, 1))), [])     # 30 days: not yet over
        self.assertEqual(D.drop_old_copies(self.sd, datetime.datetime(2027, 1, 1), self.nights(datetime.datetime(2027, 1, 1))), ["optimizearr-20261201.db"])
        self.assertFalse(os.path.exists(self.d))
        self.assertEqual(D.drop_old_copies(self.sd, datetime.datetime(2027, 1, 2), []), [])

    def test_a_folder_that_is_a_link_is_left_alone(self):
        away = os.path.join(self.sd, "away")
        os.rename(self.d, away)
        os.symlink(away, self.d)
        self.put("optimizearr-20200101.db")
        self.assertEqual(D.drop_old_copies(self.sd, datetime.datetime(2027, 1, 1), self.nights(datetime.datetime(2027, 1, 1), 2600)), [])
        self.assertEqual(os.listdir(away), ["optimizearr-20200101.db"])

    def housekeep(self, last, now):
        logged = []
        svc = types.SimpleNamespace(state_dir=self.sd, svc={}, clock=lambda: now, state_size=None, lock=threading.RLock(),
                                    log=lambda n: types.SimpleNamespace(write=logged.append), housekept={"at": last})
        S.Service.housekeep(svc)
        return logged

    def test_the_nightly_cleanup_waits_out_a_jump_of_the_clock(self):
        self.put("optimizearr-20261201.db")
        self.write_file("history/2026-12.jsonl", [{"at": f"2026-12-{d:02d}T04:00:00", "instance": "radarr"} for d in range(1, 6)])
        self.housekeep("2026-12-05T04:00:00", datetime.datetime(2027, 6, 1, 4))
        self.assertEqual(os.listdir(self.d), ["optimizearr-20261201.db"])                     # the clock may be wrong tonight
        self.write_file("history/2027-06.jsonl", [{"at": "2027-06-01T04:00:00", "instance": "radarr"}])
        self.housekeep("2027-06-01T04:00:00", datetime.datetime(2027, 6, 2, 4))                   # the second night: still wrong
        self.assertEqual(os.listdir(self.d), ["optimizearr-20261201.db"])
        self.write_file("history/2027-05.jsonl", [{"at": f"2027-05-{d:02d}T04:00:00", "instance": "radarr"} for d in range(1, 32)])
        logged = self.housekeep("2027-05-31T04:00:00", datetime.datetime(2027, 6, 1, 4))
        self.assertFalse(os.path.exists(self.d))
        self.assertEqual(logged, ["06-01 04:00 removed 1 old nightly database copy: optimizearr-20261201.db\n"])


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

    def test_without_the_database_only_the_titles_that_can_match_are_looked_at(self):
        """1.3.0 (C13-4): the same hits, from each title's text kept in memory"""
        os.environ[D.ENV] = "0"
        st, looked = self.stub(), []
        real = S.find_match
        with mock.patch.object(S, "find_match", lambda q, text: looked.append(text) or real(q, text)):
            hits, n = S.Service.find_titles(st, "heat 1995")
        self.assertEqual((n, hits[0]["title"]), (1, "Heat"))
        self.assertEqual(looked, ["Heat 1995"])
        first = st.find_flats
        S.Service.find_titles(st, "spider")
        self.assertIs(st.find_flats, first)                                  # made once for a list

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

    def test_one_failed_read_empties_nothing(self):
        """1.3.0 (C13-5): the empty list was saved under the good list's key, so Find stayed empty until the next audit"""
        for on in ("0", "1"):
            with self.subTest(database=on):
                os.environ[D.ENV] = on
                st = self.stub()
                with mock.patch.object(S.arrtool, "read_snapshot", side_effect=OSError(5, "Input/output error")) as rd:
                    self.assertEqual(S.Service.find_index(st), [])
                    self.assertEqual(S.Service.find_index(st), [])
                    self.assertEqual(rd.call_count, 1)                   # not on every key typed
                    self.assertTrue(S.Service.find_list_unread(st))
                    self.assertIn("couldn't be read", S.render_find("heat", [], [], {}, ([], 0), unread=True))
                self.assertEqual(len(S.Service.find_index(self.stub())), len(TITLES))      # after a restart
                with mock.patch.object(S.time, "monotonic", return_value=S.time.monotonic() + S.FIND_READ_AGAIN + 1):
                    self.assertEqual(len(S.Service.find_index(st)), len(TITLES))           # and by itself
                self.assertFalse(S.Service.find_list_unread(st))

    def test_a_list_damaged_inside_is_one_that_cannot_be_read(self):
        """a broken deflate stream raises zlib.error, which is no OSError, ValueError or EOFError"""
        st, bad = self.stub(), b"\x1f\x8b\x08\0\0\0\0\0\0\xff" + b"\xff" * 40
        for name in ("snapshot-files.json.gz", S.arrtool.STORAGE_FILES):
            with open(os.path.join(st.state_dir, name), "wb") as fh:
                fh.write(bad)
        self.assertEqual(S.Service._files_snapshot(st), {})
        self.assertIsNone(S.arrtool.read_storage_files(st.state_dir))

    def test_a_new_snapshot_is_indexed_again(self):
        self.stub().find_index()
        T.write_snapshot(types.SimpleNamespace(state_dir=self.sd), "snapshot-files.json.gz",
                         {"radarr": {"app": "radarr", "files": [{"item": 99, "title": "Ronin", "year": 1998}]}})
        st = self.stub()
        self.assertEqual([t["title"] for t in S.Service.find_index(st)], ["Ronin"])
        self.assertEqual(S.Service.find_titles(st, "heat")[1], 0)


class Review2(Base):
    """code review round 2 (statedb items 4, 5, 6, 9 and the H6 clean-ups)"""

    def test_after_a_wal_fallback_a_later_thread_never_tries_wal_again(self):
        how = mock.Mock(return_value=False)
        with mock.patch.object(D, "_set_wal", how):
            s = D.get(self.sd)
            self.assertFalse(s.wal)
            self.assertEqual(how.call_count, 1)
            got = {}

            def other():
                got["mode"] = s.conn().execute("PRAGMA journal_mode").fetchone()[0].lower()
                s.close()
            t = threading.Thread(target=other)
            t.start()
            t.join()
        self.assertEqual(how.call_count, 1)                  # the second thread's connect skipped it
        self.assertEqual(got["mode"], "delete")
        self.assertFalse(D.status(self.sd)["wal"])

    def test_a_wal_store_still_sets_wal_on_each_connect(self):
        s = D.get(self.sd)
        self.assertTrue(s.wal)
        how = mock.Mock(return_value=True)
        with mock.patch.object(D, "_set_wal", how):
            t = threading.Thread(target=lambda: (s.conn(), s.close()))
            t.start()
            t.join()
        self.assertEqual(how.call_count, 1)

    def test_a_failed_open_closes_its_connection(self):
        c = sqlite3.connect(os.path.join(self.sd, D.DB_NAME))
        c.execute(f"PRAGMA user_version={D.SCHEMA_VERSION + 1}")
        c.close()
        closed = []
        real = D.Store.close
        with mock.patch.object(D.Store, "close", autospec=True,
                               side_effect=lambda self_: (closed.append(1), real(self_))):
            self.assertIsNone(D.get(self.sd))
        self.assertEqual(closed, [1])
        self.assertIn("newer version", D.status(self.sd)["why"])

    def test_a_failed_migration_commit_keeps_its_own_error(self):
        class Conn:
            in_transaction = False            # a failed COMMIT ended the transaction

            def execute(self, sql, *a):
                if sql == "COMMIT":
                    raise sqlite3.OperationalError("disk full")
                if sql == "ROLLBACK":
                    raise AssertionError("ROLLBACK outside a transaction")
                return types.SimpleNamespace(fetchone=lambda: (0,))
        st = D.Store.__new__(D.Store)
        st._local = threading.local()
        with self.assertRaisesRegex(sqlite3.OperationalError, "disk full"):
            st._open_schema(Conn())

    def rows(self, *titles):
        return [{"lib": "radarr", "item": i, "title": t, "flat": t.lower()} for i, t in enumerate(titles, 1)]

    def test_titles_never_hands_back_another_snapshots_rows_under_its_key(self):
        s = D.get(self.sd)
        s.put_titles("S2", self.rows("Heat", "Ronin"))
        fired = []

        def trace(q):
            if "FROM titles t" in q and not fired:      # between the key check and the rows: a late S1 put commits
                fired.append(1)
                t = threading.Thread(target=lambda: D.put_titles(self.sd, "S1", self.rows("Old")))
                t.start()
                t.join(10)
        c = s.conn()
        c.set_trace_callback(trace)
        try:
            got = s.titles("S2")
        finally:
            c.set_trace_callback(None)
        self.assertEqual(fired, [1])
        self.assertEqual([t["title"] for t in got], ["Heat", "Ronin"])
        self.assertEqual(s.titles_key(), "S1")
        self.assertIsNone(s.titles("S2"))                 # and the next read sees the new key
        self.assertFalse(c.in_transaction)

    def test_search_titles_checks_its_key_in_the_same_read(self):
        s = D.get(self.sd)
        s.put_titles("S2", self.rows("Heat"))
        self.assertEqual([t["title"] for t in s.search_titles("S2", ["heat"])], ["Heat"])
        self.assertIsNone(s.search_titles("S1", ["heat"]))
        self.assertFalse(s.conn().in_transaction)

    def test_a_slow_first_open_never_blocks_another_folders_store(self):
        other = tempfile.mkdtemp()
        ready = D.get(other)
        self.assertIsNotNone(ready)
        entered, release = threading.Event(), threading.Event()
        real = D.Store

        def slow(state_dir):
            entered.set()
            release.wait(10)
            return real(state_dir)
        got = {}
        with mock.patch.object(D, "Store", slow):
            t = threading.Thread(target=lambda: got.setdefault("s", D.get(self.sd)))
            t.start()
            self.assertTrue(entered.wait(5))
            start = time.monotonic()
            self.assertIs(D.get(other), ready)            # not held up by the open in progress
            self.assertLess(time.monotonic() - start, 1)
            release.set()
            t.join(10)
        self.assertIsNotNone(got["s"])
        self.assertIs(D.get(self.sd), got["s"])

    def test_two_first_opens_of_one_folder_make_one_store(self):
        made = []
        real = D.Store

        def counted(state_dir):
            made.append(1)
            time.sleep(0.05)
            return real(state_dir)
        out = []
        with mock.patch.object(D, "Store", counted):
            ts = [threading.Thread(target=lambda: out.append(D.get(self.sd))) for _ in range(4)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(10)
        self.assertEqual(len(made), 1)
        self.assertEqual(len({id(x) for x in out}), 1)


class Image(unittest.TestCase):
    def test_the_image_ships_statedb(self):
        with open(os.path.join(ROOT, "Dockerfile")) as fh:
            df = fh.read()
        self.assertRegex(df, r"(?m)^COPY [^\n]*\bstatedb\.py\b")
        self.assertIn("/app/statedb.py", df)


if __name__ == "__main__":
    unittest.main()
