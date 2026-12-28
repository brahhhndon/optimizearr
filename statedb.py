"""The state database (1.1.0): one SQLite file under the state folder, shared by arrtool.py and service.py.

Standard library only (sqlite3). It holds:

- every line of the append-only JSONL files: the journals (journals/*.jsonl, a backup's journal.jsonl, the sweep's and
  pack-first's rows included: they go through arrtool.Journal like every other) and the Trends history
  (history/YYYY-MM.jsonl). A line is keyed by its file and its byte offset in that file, so the copy made at the
  first start, a write made by both, and a catch-up from the file later are one and the same row;
- Find's title index, with an FTS5 trigram index when this SQLite has one (a plain substring scan otherwise).

During 1.1.0 the files stay the record: every writer writes the file first, as 1.0.10 does, and then the database
(dual write), so a downgrade loses nothing. Readers prefer the database and fall back to the files. The big audit
snapshots (snapshot-files.json.gz, snapshot-grabs.json.gz, storage-files.json.gz) stay in their files only: a copy in
the database saved no work (the same gzip bytes, read and parsed the same way) and was copied again into every
backup. A database an earlier 1.1.0 build filled keeps its snapshots table, emptied once at the start (migrate). Every function
here returns None / False on any database error and never raises into the caller: with the database gone, broken
or made by a newer version, everything behaves exactly as 1.0.10.

Two programs open the file at once (the threaded service and arrtool subprocesses): WAL mode, short transactions, a
5 s busy timeout and one connection per thread. Where WAL can't be set (a network share: NFS, SMB, a Kubernetes RWX
volume) it falls back to journal_mode=DELETE and status() says so, for the page's "local storage is recommended".
A lock ("database is locked": another process holds it past the busy timeout) is not a network share: that connect
fails, and the caller reads the files this time (get() tries a store again after RETRY_SECS)."""
import datetime
import json
import os
import re
import sqlite3
import threading
import time

DB_NAME = "optimizearr.db"
BACKUP_DIR = "db-backups"
BACKUP_KEEP = 3
ENV = "OPTIMIZEARR_STATE_DB"           # "0": no database at all (the tests' default; the 1.0.10 behavior)
BUSY_MS = 5000
SCHEMA_VERSION = 1
RETRY_SECS = 300                       # a store that failed to open is tried again after this long
# an Undo reads its journal for up to 60 days (arrtool.journal_rows reads the newest 60 actions journals; the
# service's retention never removes a journal under 30 days): a journal's rows are never dropped younger than this
UNDO_KEEP_DAYS = 60
# the audit snapshots: files only (an earlier 1.1.0 build copied them into the snapshots table; migrate empties it)
SNAPSHOTS = ("snapshot-files.json.gz", "snapshot-grabs.json.gz", "storage-files.json.gz")
LOCAL_STORAGE_WORDS = "Local storage is recommended for /config/state: WAL could not be set there"

_STAMP_DIR_RX = re.compile(r"^[a-z][a-z-]*-\d{8}-\d{6}\Z")
_JOURNAL_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.jsonl\Z")
_HISTORY_RX = re.compile(r"^\d{4}-\d{2}\.jsonl\Z")

_MIGRATIONS = [
    # 1: lines of the JSONL files, how far each file is copied, snapshots, Find's titles
    """
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS lines(file TEXT NOT NULL, off INTEGER NOT NULL, end INTEGER NOT NULL, at TEXT,
                                     phase TEXT, row TEXT NOT NULL, PRIMARY KEY(file, off)) WITHOUT ROWID;
    CREATE TABLE IF NOT EXISTS files(file TEXT PRIMARY KEY, synced INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS snapshots(name TEXT PRIMARY KEY, file_key TEXT NOT NULL, at TEXT, data BLOB NOT NULL);
    CREATE TABLE IF NOT EXISTS titles(id INTEGER PRIMARY KEY, lib TEXT, item INTEGER, title TEXT, year INTEGER,
                                      app TEXT, files INTEGER, size INTEGER, codec TEXT, tvdb INTEGER, tmdb INTEGER,
                                      flat TEXT NOT NULL);
    """,
]


def enabled():
    return os.environ.get(ENV, "1") != "0"


def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _locked(e):
    """an OperationalError that is a lock or busy answer (another connection holds the file), not a file system that
    can't do WAL. SQLite's error code says which (an extended code's low byte is its main one); an error without a
    code is read by SQLite's own words ("database is locked", "database table is locked", "database is busy")"""
    code = getattr(e, "sqlite_errorcode", None)
    if code is not None:
        return code & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
    return bool(re.search(r"\b(?:is locked|is busy)\b", str(e)))


def _set_wal(conn):
    """PRAGMA journal_mode=WAL -> True when the database is in WAL mode now (a network file system answers with
    another mode or an error). Its own function so a test can make it fail."""
    mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()
    return bool(mode) and str(mode[0]).lower() == "wal"


def _fts_trigram(conn):
    """does this SQLite build have FTS5 with the trigram tokenizer (3.34+)? Its own function so a test can say no"""
    try:
        conn.execute("CREATE VIRTUAL TABLE temp._fts_probe USING fts5(a, tokenize='trigram')")
        conn.execute("DROP TABLE temp._fts_probe")
        return True
    except sqlite3.Error:
        return False


class Store:
    def __init__(self, state_dir):
        self.state_dir = state_dir
        self.path = os.path.join(state_dir, DB_NAME)
        self.wal = None
        self.fts = None
        self.why = ""
        self._local = threading.local()
        self._open()

    # -- connections
    def _connect(self):
        """-> (a connection, whether the file is in WAL mode). A lock or busy answer is raised, never taken for "this
        folder can't do WAL"; DELETE is set only on a file that isn't in WAL mode (never taken out of WAL for the
        other processes)"""
        conn = sqlite3.connect(self.path, timeout=BUSY_MS / 1000, isolation_level=None)
        try:
            conn.execute(f"PRAGMA busy_timeout={BUSY_MS}")
            wal = False
            # the store's first connection found this folder can't do WAL: a later thread's connect doesn't try
            # again (each try needs a lock and can wait out the busy timeout behind another process)
            if self.wal is not False:
                try:
                    wal = _set_wal(conn)
                except sqlite3.OperationalError as e:
                    if _locked(e):
                        raise
                    wal = False
            if not wal:
                mode = conn.execute("PRAGMA journal_mode").fetchone()
                got = str(mode[0]).lower() if mode else ""
                if got == "wal":
                    wal = True               # already WAL (another process set it): leave it so
                elif got != "delete":
                    conn.execute("PRAGMA journal_mode=DELETE")
            # FULL: a commit is on disk when it returns, so an "attempt" row is there before the write is sent
            conn.execute("PRAGMA synchronous=FULL")
        except BaseException:
            conn.close()
            raise
        return conn, wal

    def conn(self):
        c = getattr(self._local, "conn", None)
        if c is None:
            c, self._local.wal = self._connect()
            self._local.conn = c
        return c

    def close(self):
        c = getattr(self._local, "conn", None)
        if c is not None:
            self._local.conn = None
            c.close()

    def _open(self):
        c = self.conn()
        try:
            self._open_schema(c)
        except BaseException:
            self.close()                     # never leave a half-built store's connection to the garbage collector
            raise

    def _open_schema(self, c):
        # what status() says: this store's first connection only (a later thread's connect never changes it)
        self.wal = bool(getattr(self._local, "wal", False))
        ver = c.execute("PRAGMA user_version").fetchone()[0]
        if ver > SCHEMA_VERSION:
            raise sqlite3.DatabaseError(f"{DB_NAME} was made by a newer version (schema {ver}); reading the files")
        if ver < SCHEMA_VERSION:
            c.execute("BEGIN IMMEDIATE")
            try:
                ver = c.execute("PRAGMA user_version").fetchone()[0]       # another process may have done it
                for i in range(ver, SCHEMA_VERSION):
                    for stmt in [s for s in _MIGRATIONS[i].split(";") if s.strip()]:
                        c.execute(stmt)
                    c.execute(f"PRAGMA user_version={i + 1}")
                c.execute("COMMIT")
            except BaseException:
                if c.in_transaction:         # a failed COMMIT may have ended it: keep the first error, not ROLLBACK's
                    c.execute("ROLLBACK")
                raise
        self.fts = _fts_trigram(c)
        if self.fts:
            try:
                c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS titles_fts USING fts5(flat, tokenize='trigram')")
            except sqlite3.Error:
                self.fts = False
        if not self.wal:
            self.why = LOCAL_STORAGE_WORDS

    def tx(self):
        return _Tx(self.conn())

    # -- JSONL lines
    def append_line(self, rel, off, text):
        """one line a writer has just appended (and synced) to state_dir/rel at byte offset off"""
        text = text if text.endswith("\n") else text + "\n"
        end = off + len(text.encode("utf-8"))
        at, phase = _row_fields(text)
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO lines(file, off, end, at, phase, row) VALUES(?,?,?,?,?,?)",
                      (rel, off, end, at, phase, text.rstrip("\n")))
            c.execute("INSERT OR IGNORE INTO files(file, synced) VALUES(?, 0)", (rel,))
            # the file is copied without a gap up to `synced`: this line extends it only when it starts inside it
            c.execute("UPDATE files SET synced=? WHERE file=? AND synced>=? AND synced<?", (end, rel, off, end))

    def sync_file(self, rel):
        """copy the lines of state_dir/rel the database doesn't hold yet (written by an older version, or while the
        database was busy or down): complete lines only, each keyed by its byte offset -> the file's size, or None
        when it can't be read"""
        path = os.path.join(self.state_dir, rel)
        try:
            size = os.path.getsize(path)
        except OSError:
            return None
        row = self.conn().execute("SELECT synced FROM files WHERE file=?", (rel,)).fetchone()
        synced = row[0] if row else 0
        if size == synced:
            return size
        start = 0 if size < synced else synced
        with open(path, "rb") as fh:
            fh.seek(start)
            data = fh.read(size - start)
        rows, pos = [], start
        for raw in data.splitlines(True):
            if not raw.endswith(b"\n"):
                break                  # a line still being written: copied next time
            text = raw.decode("utf-8", errors="replace")
            at, phase = _row_fields(text)
            rows.append((rel, pos, pos + len(raw), at, phase, text.rstrip("\r\n")))
            pos += len(raw)
        # one write transaction, `synced` and the file's size read again inside it: another thread's catch-up of the
        # same file between the reads above and here is seen, so a shrunk file's old rows are dropped once and never a
        # fresh copy. The size is read again because the one above may be stale: a file that grew and was mirrored
        # meanwhile would otherwise look shorter than `now_synced` and lose every row.
        with self.tx() as c:
            row = c.execute("SELECT synced FROM files WHERE file=?", (rel,)).fetchone()
            now_synced = row[0] if row else 0
            try:
                cur = os.path.getsize(path)
            except OSError:
                cur = size
            if cur < now_synced:       # the file was replaced by a shorter one: its old rows are not this file's
                c.execute("DELETE FROM lines WHERE file=?", (rel,))
                c.execute("DELETE FROM files WHERE file=?", (rel,))
                if start:              # read from the old copy's end: copied from the start next time, never a gap
                    rows, pos = [], 0
            c.executemany("INSERT OR IGNORE INTO lines(file, off, end, at, phase, row) VALUES(?,?,?,?,?,?)", rows)
            c.execute("INSERT OR IGNORE INTO files(file, synced) VALUES(?, 0)", (rel,))
            c.execute("UPDATE files SET synced=? WHERE file=? AND synced<?", (pos, rel, pos))
        return size

    def lines(self, rel, limit=None):
        """the lines of state_dir/rel, oldest first (the newest `limit` only), after copying any the database is
        missing -> [text], or None when the file isn't there"""
        if self.sync_file(rel) is None:
            return None
        if limit:
            out = [r[0] for r in self.conn().execute(
                "SELECT row FROM lines WHERE file=? ORDER BY off DESC LIMIT ?", (rel, int(limit)))]
            out.reverse()
            return out
        return [r[0] for r in self.conn().execute("SELECT row FROM lines WHERE file=? ORDER BY off", (rel,))]

    def forget_gone(self, now=None):
        """drop the rows of every mirrored file that is no longer there and whose newest row is over UNDO_KEEP_DAYS
        old (or has no time): no reader serves them (lines() reads only a file that exists, and every Undo lists the
        files first), and forget_file, asked once when retention removed a file, keeps a younger one -> the files
        whose rows were dropped"""
        now = now or datetime.datetime.now()
        out = []
        for (rel,) in self.conn().execute("SELECT file FROM files ORDER BY file").fetchall():
            if os.path.exists(os.path.join(self.state_dir, rel)):
                continue
            row = self.conn().execute("SELECT max(at) FROM lines WHERE file=?", (rel,)).fetchone()
            written = _parse_at(row[0] if row else None)
            if written is not None and (now - written).total_seconds() < UNDO_KEEP_DAYS * 86400:
                continue
            with self.tx() as c:
                c.execute("DELETE FROM lines WHERE file=?", (rel,))
                c.execute("DELETE FROM files WHERE file=?", (rel,))
            out.append(rel)
        return out

    def drop_snapshots(self):
        """empty the snapshots table an earlier 1.1.0 build filled (the files are the snapshots), then VACUUM once so
        the file and its backups shrink -> the rows dropped"""
        c = self.conn()
        n = c.execute("SELECT count(*) FROM snapshots").fetchone()[0]
        if not n:
            return 0
        with self.tx() as cc:
            cc.execute("DELETE FROM snapshots")
        c.execute("VACUUM")
        return n

    def forget_file(self, rel, written, now=None):
        """drop the rows of a JSONL file its retention removed: never one an Undo may still read (a journal whose
        last row can be under UNDO_KEEP_DAYS old, or whose file is still there) -> True when dropped"""
        now = now or datetime.datetime.now()
        if written is None or (now - written).total_seconds() < UNDO_KEEP_DAYS * 86400:
            return False
        if os.path.exists(os.path.join(self.state_dir, rel)):
            return False
        with self.tx() as c:
            c.execute("DELETE FROM lines WHERE file=?", (rel,))
            c.execute("DELETE FROM files WHERE file=?", (rel,))
        return True

    # -- Find's titles
    def put_titles(self, key, rows):
        """replace the title index with rows ({lib, item, title, year, app, files, size, codec, tvdbId, tmdbId,
        flat}) built from the snapshot whose (mtime, size) key is `key`"""
        with self.tx() as c:
            c.execute("DELETE FROM titles")
            if self.fts:
                c.execute("DELETE FROM titles_fts")
            for i, t in enumerate(rows, 1):
                c.execute("INSERT INTO titles(id, lib, item, title, year, app, files, size, codec, tvdb, tmdb, flat) "
                          "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          (i, t.get("lib"), t.get("item"), t.get("title"), t.get("year"), t.get("app"), t.get("files"),
                           t.get("size"), t.get("codec"), _id_or_none(t.get("tvdbId")), _id_or_none(t.get("tmdbId")),
                           t.get("flat") or ""))
                if self.fts:
                    c.execute("INSERT INTO titles_fts(rowid, flat) VALUES(?, ?)", (i, t.get("flat") or ""))
            c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('titles_key', ?)", (key,))

    def titles_key(self):
        row = self.conn().execute("SELECT v FROM meta WHERE k='titles_key'").fetchone()
        return row[0] if row else None

    _TITLE_COLS = "t.lib, t.item, t.title, t.year, t.app, t.files, t.size, t.codec, t.tvdb, t.tmdb"

    def titles(self, key):
        """every title of the index when it was built from the snapshot with this key, else None. The key check and
        the rows are one read transaction: a put_titles committed between them can't hand back another snapshot's
        rows under this key"""
        with _Read(self.conn()) as c:
            row = c.execute("SELECT v FROM meta WHERE k='titles_key'").fetchone()
            if (row[0] if row else None) != key:
                return None
            return [_title_row(r) for r in c.execute(f"SELECT {self._TITLE_COLS} FROM titles t ORDER BY t.id")]

    def search_titles(self, key, words):
        """titles whose flat text holds every word (folded, no punctuation) as a substring: the candidates Find then
        checks word by word (a superset of find_match's hits). FTS5 trigram for words of 3+ characters, instr()
        for the rest and when there is no FTS5. None when the index isn't this snapshot's."""
        words = [str(w).casefold() for w in words if w]
        long_ = [w for w in words if len(w) >= 3]
        where = " AND ".join(["instr(t.flat, ?) > 0"] * len(words)) or "1"
        args = list(words)
        if self.fts and long_:
            q = " AND ".join('"' + w.replace('"', '""') + '"' for w in long_)
            sql = (f"SELECT {self._TITLE_COLS} FROM titles t WHERE t.id IN "
                   f"(SELECT rowid FROM titles_fts WHERE titles_fts MATCH ?) AND {where} ORDER BY t.id")
            args = [q] + args
        else:
            sql = f"SELECT {self._TITLE_COLS} FROM titles t WHERE {where} ORDER BY t.id"
        with _Read(self.conn()) as c:        # the key check and the search in one read, as titles()
            row = c.execute("SELECT v FROM meta WHERE k='titles_key'").fetchone()
            if (row[0] if row else None) != key:
                return None
            return [_title_row(r) for r in c.execute(sql, args)]

    # -- backups
    def backup_to(self, dest):
        """a consistent point-in-time copy with Connection.backup() (never a file copy of a live WAL database),
        written next to dest and renamed into place"""
        tmp = f"{dest}.tmp{os.getpid()}"
        try:
            os.remove(tmp)
        except OSError:
            pass
        dst = sqlite3.connect(tmp)
        try:
            self.conn().backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")       # one self-contained file: no -wal or -shm beside it
        finally:
            dst.close()
        for side in ("-wal", "-shm"):        # left by the copy's WAL header before the switch; unused in DELETE mode
            try:
                os.remove(tmp + side)
            except OSError:
                pass
        os.replace(tmp, dest)
        return dest

    def status(self):
        return {"ok": True, "wal": bool(self.wal), "fts": bool(self.fts), "why": self.why, "path": self.path}


class _Tx:
    """BEGIN IMMEDIATE ... COMMIT (ROLLBACK on an error): one short write transaction"""
    def __init__(self, conn):
        self.c = conn

    def __enter__(self):
        self.c.execute("BEGIN IMMEDIATE")
        return self.c

    def __exit__(self, et, ev, tb):
        if et is None:
            try:
                self.c.execute("COMMIT")
                return False
            except sqlite3.Error:
                if self.c.in_transaction:
                    self.c.execute("ROLLBACK")
                raise
        if self.c.in_transaction:
            self.c.execute("ROLLBACK")
        return False


class _Read:
    """BEGIN ... COMMIT around reads: one consistent view of the database (WAL: one snapshot; otherwise the shared
    lock is held from the first read to the last)"""
    def __init__(self, conn):
        self.c = conn

    def __enter__(self):
        self.c.execute("BEGIN")
        return self.c

    def __exit__(self, et, ev, tb):
        if self.c.in_transaction:
            self.c.execute("COMMIT" if et is None else "ROLLBACK")
        return False


def _id_or_none(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def _title_row(r):
    return {"lib": r[0], "item": r[1], "title": r[2], "year": r[3], "app": r[4], "files": r[5], "size": r[6],
            "codec": r[7], "tvdbId": r[8], "tmdbId": r[9]}


def _parse_at(at):
    """a row's "at" (ISO, local time as the writers make it) -> datetime, or None"""
    try:
        return datetime.datetime.fromisoformat(str(at)[:19]) if at else None
    except ValueError:
        return None


def _row_fields(text):
    try:
        r = json.loads(text)
    except ValueError:
        return None, None
    if not isinstance(r, dict):
        return None, None
    at, phase = r.get("at"), r.get("phase")
    return (at if isinstance(at, str) else None), (phase if isinstance(phase, str) else None)


# ---------------------------------------------------------------- one store per state folder per process
_stores = {}
_failed = {}
_lock = threading.Lock()               # guards the three dicts only: never held through an open
_opening = {}                          # one lock per state folder, held while that folder's store is first opened


def _lookup(k):
    """under _lock: (the open store, or None; whether a recent failure says don't try yet)"""
    s = _stores.get(k)
    if s is not None:
        return s, False
    f = _failed.get(k)
    return None, bool(f and time.monotonic() - f[0] < RETRY_SECS)


def get(state_dir):
    """the Store for this state folder, or None (turned off, or it can't be opened: then tried again after
    RETRY_SECS; the caller reads and writes the files only, as 1.0.10). A first open can wait on another process
    (the busy timeout, twice): it holds only its own folder's lock, so a store that is already open is handed out
    meanwhile"""
    if not state_dir or not enabled() or not os.path.isdir(state_dir):
        return None
    k = os.path.realpath(state_dir)
    with _lock:
        s, wait = _lookup(k)
        if s is not None or wait:
            return s
        opening = _opening.setdefault(k, threading.Lock())
    with opening:
        with _lock:                    # another thread may have opened it (or failed) while this one waited
            s, wait = _lookup(k)
            if s is not None or wait:
                return s
        try:
            s = Store(state_dir)
        except (sqlite3.Error, OSError) as e:
            with _lock:
                _failed[k] = (time.monotonic(), f"{type(e).__name__}: {e}"[:300])
            return None
        with _lock:
            _failed.pop(k, None)
            _stores[k] = s
        return s


def reset():
    """forget every open store (the tests)"""
    with _lock:
        for s in _stores.values():
            try:
                s.close()
            except sqlite3.Error:
                pass
        _stores.clear()
        _failed.clear()


def _quiet(fn, default=None):
    try:
        return fn()
    except (sqlite3.Error, OSError, ValueError, MemoryError):
        return default


def status(state_dir):
    """{"ok", "wal", "fts", "why"} for the page: ok False with why when the files are read instead"""
    if not enabled():
        return {"ok": False, "wal": False, "fts": False, "why": "off (OPTIMIZEARR_STATE_DB=0): reading the files"}
    s = get(state_dir)
    if s is None:
        f = _failed.get(os.path.realpath(state_dir)) if state_dir else None
        return {"ok": False, "wal": False, "fts": False,
                "why": f"could not open {DB_NAME}: reading the files ({f[1] if f else 'unknown'})"}
    return s.status()


def rel_of_journal(path):
    """(state_dir, relative name) for a journal file this tool writes: <state>/journals/X.jsonl or a backup's
    <state>/<label-YYYYmmdd-HHMMSS>/journal.jsonl; None for any other path"""
    p = os.path.abspath(path)
    d, name = os.path.split(p)
    parent = os.path.basename(d)
    if not _JOURNAL_RX.match(name):
        return None
    if parent == "journals" or (name == "journal.jsonl" and _STAMP_DIR_RX.match(parent)):
        return os.path.dirname(d), f"{parent}/{name}"
    return None


def record_line(path, off, text):
    """dual write: a line just appended to a journal or history file at byte offset off. Quiet on any error (the
    file holds it; the next read copies it in)"""
    if not enabled():
        return False
    got = rel_of_journal(path)
    if got is None:
        d, name = os.path.split(os.path.abspath(path))
        if os.path.basename(d) == "history" and _HISTORY_RX.match(name):
            got = (os.path.dirname(d), f"history/{name}")
    if got is None:
        return False
    s = get(got[0])
    return bool(s) and _quiet(lambda: s.append_line(got[1], off, text) or True, False)


def read_lines(state_dir, rel, limit=None):
    """the lines of a JSONL file from the database (catching up from the file first) -> [text] or None (no store,
    an error, or no such file): the caller then reads the file itself"""
    s = get(state_dir)
    return _quiet(lambda: s.lines(rel, limit)) if s else None


def forget_file(state_dir, rel, written, now=None):
    s = get(state_dir)
    return bool(s) and _quiet(lambda: s.forget_file(rel, written, now), False)


def forget_gone(state_dir, now=None):
    """housekeep: the rows of files that are gone and past UNDO_KEEP_DAYS (Store.forget_gone) -> [rel] or None"""
    s = get(state_dir)
    return _quiet(lambda: s.forget_gone(now)) if s else None


def put_snapshot(state_dir, name):
    """the snapshots stay in their files only: nothing is copied in (kept so a caller of the earlier 1.1.0 build's
    dual write needs no change) -> False"""
    return False


def read_snapshot(state_dir, name):
    """the snapshots are read from their files: always None (the caller reads the file, as 1.0.10)"""
    return None


def put_titles(state_dir, key, rows):
    s = get(state_dir)
    return bool(s) and _quiet(lambda: s.put_titles(key, rows) or True, False)


def titles(state_dir, key):
    s = get(state_dir)
    return _quiet(lambda: s.titles(key)) if s else None


def search_titles(state_dir, key, words):
    s = get(state_dir)
    return _quiet(lambda: s.search_titles(key, words)) if s else None


def drop_old_snapshots(state_dir):
    """the service's start, before the page and the scheduler: empty the snapshots table an earlier 1.1.0 build filled,
    with its one VACUUM (Store.drop_snapshots; a database without old rows returns at once) -> the rows dropped, or
    None (no store, or an error: then migrate tries again)"""
    s = get(state_dir)
    return _quiet(s.drop_snapshots) if s else None


def migrate(state_dir):
    """each start: empty the snapshots an earlier 1.1.0 build copied in (the files are the record). The first start:
    copy the journals and the Trends history in, once (recorded in meta as "migrated"; running it again copies
    nothing twice: every line is keyed by file and offset). The files are kept.
    -> {"files": n, "snapshots_dropped": n} or None"""
    s = get(state_dir)
    if not s:
        return None

    def run():
        c = s.conn()
        dropped = _quiet(s.drop_snapshots, 0) or 0
        if c.execute("SELECT v FROM meta WHERE k='migrated'").fetchone():
            return {"files": 0, "snapshots_dropped": dropped, "already": True}
        n = 0
        for rel in jsonl_files(state_dir):
            if _quiet(lambda: s.sync_file(rel)) is not None:
                n += 1
        with s.tx() as cc:
            cc.execute("INSERT OR IGNORE INTO meta(k, v) VALUES('migrated', ?)", (_now_iso(),))
        return {"files": n, "snapshots_dropped": dropped}
    return _quiet(run)


def jsonl_files(state_dir):
    """the JSONL files the database mirrors, relative to the state folder"""
    out = []
    for sub, rx in (("journals", _JOURNAL_RX), ("history", _HISTORY_RX)):
        try:
            out += [f"{sub}/{f}" for f in sorted(os.listdir(os.path.join(state_dir, sub))) if rx.match(f)]
        except OSError:
            pass
    try:
        for d in sorted(os.listdir(state_dir)):
            if _STAMP_DIR_RX.match(d) and os.path.isfile(os.path.join(state_dir, d, "journal.jsonl")):
                out.append(f"{d}/journal.jsonl")
    except OSError:
        pass
    return out


def backup(state_dir, keep=BACKUP_KEEP, now=None):
    """a dated copy in state_dir/db-backups by Connection.backup(), the newest `keep` kept -> its path or None. 1.2.11: a
    copy dated after today (made while the clock ran ahead) isn't counted until its day comes, so it never pushes out today's"""
    s = get(state_dir)
    if not s:
        return None

    def run():
        d = os.path.join(state_dir, BACKUP_DIR)
        os.makedirs(d, exist_ok=True)
        dest = os.path.join(d, f"optimizearr-{(now or datetime.datetime.now()):%Y%m%d}.db")
        s.backup_to(dest)
        olds = sorted(f for f in os.listdir(d) if re.fullmatch(r"optimizearr-\d{8}\.db", f) and f <= os.path.basename(dest))
        for f in olds[:-keep] if keep > 0 else []:
            os.remove(os.path.join(d, f))
        return dest
    return _quiet(run)
