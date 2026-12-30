"""The state database (1.1.0): one SQLite file under the state folder, opened by the service only (1.3.0).

Standard library only (sqlite3). It holds Find's title index, with an FTS5 trigram index when this SQLite has one (a
plain substring scan otherwise). It can be deleted at any time: Find builds it again from the last audit's list.

Versions 1.1.0 to 1.2.12 also kept a second copy of the journals and the Trends history here. The files were always
the record, and since 1.3.0 every page and every Undo reads them, so nothing is copied any more: the service's start
empties what an earlier version copied (drop_copies). The tables and the schema's number stay, so an earlier version
still opens the file, finds nothing copied and copies it all again from the files: going back loses nothing.

Every function here returns None / False on any database error and never raises into the caller: with the database gone,
broken or made by a newer version, Find reads the last audit's list, as 1.0.10 did.

WAL mode, short transactions, a 5 s busy timeout and one connection per thread. Where WAL can't be set (a network
share: NFS, SMB, a Kubernetes RWX volume) it falls back to journal_mode=DELETE and status() says so, for the page's
"local storage is recommended". A lock ("database is locked": another process holds it past the busy timeout) is not a
network share: that connect fails, and the caller reads the files this time (get() tries a store again after
RETRY_SECS)."""
import datetime
import hashlib
import math
import os
import re
import sqlite3
import threading
import time

DB_NAME = "optimizearr.db"
ENV = "OPTIMIZEARR_STATE_DB"           # "0": no database at all (the tests' default; the 1.0.10 behavior)
BUSY_MS = 5000
SCHEMA_VERSION = 1
RETRY_SECS = 300                       # a store that failed to open is tried again after this long
OLD_COPIES_DIR = "db-backups"           # the nightly copies 1.1.0 to 1.2.12 made of this file (the newest 3, and any dated ahead)
OLD_COPIES_DAYS = 30                   # the owner's yes, 2026-12-30: each goes this many days after the date in its name
OLD_COPIES_GAP = 8                     # days between two audits that count; a longer gap may be a jump of the clock
_OLD_COPY_RX = re.compile(r"optimizearr-([0-9]{8})\.db\Z")
DAMAGED_KEEP = 3                       # damaged files set aside and kept; with that many there, one more stays where it is
SHRINK_FROM = 1 << 20                  # bytes free inside the file from which drop_copies makes it smaller
LOCAL_STORAGE_WORDS = "Local storage is recommended for /config/state: WAL could not be set there"

_MIGRATIONS = [
    # 1: Find's titles; and lines, files and snapshots, which 1.1.0 to 1.2.12 filled. They stay, empty: an earlier
    # version opens a file of this number without making them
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


def _locked(e):
    """an OperationalError that is a lock or busy answer (another connection holds the file), not a file system that
    can't do WAL. SQLite's error code says which (an extended code's low byte is its main one); an error without a
    code is read by SQLite's own words ("database is locked", "database table is locked", "database is busy")"""
    code = getattr(e, "sqlite_errorcode", None)
    if code is not None:
        return code & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
    return bool(re.search(r"\b(?:is locked|is busy)\b", str(e)))


def _damaged(e):
    """SQLite's own answer that the file is damaged, or is no database. Never a lock, a full disk, a read error or a
    schema of a newer version: those files may be whole"""
    code = getattr(e, "sqlite_errorcode", None)
    return code is not None and code & 0xff in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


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
        self.bad = False                 # found damaged while in use: Find reads the list until the next start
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
            # FULL: a commit is on disk when it returns, also the one that empties the old copies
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

    # -- the second copy of the logs an earlier version kept here
    def drop_copies(self):
        """empty what 1.1.0 to 1.2.12 copied in: the rows, how far each file was copied and the note that all was copied
        go in one transaction. With one of them left, an earlier version would take the copy for whole and show nothing.
        Then the file is made smaller, also when much of it is free though no row went: so a try that failed (a full disk, a
        lock) is made again at the next start -> True when rows went"""
        c = self.conn()
        had = c.execute("SELECT EXISTS(SELECT 1 FROM lines) OR EXISTS(SELECT 1 FROM files) OR "
                        "EXISTS(SELECT 1 FROM snapshots) OR EXISTS(SELECT 1 FROM meta WHERE k='migrated')").fetchone()[0]
        if had:
            with self.tx() as cc:
                for q in ("DELETE FROM lines", "DELETE FROM files", "DELETE FROM snapshots",
                          "DELETE FROM meta WHERE k='migrated'"):
                    cc.execute(q)
        free = c.execute("PRAGMA freelist_count").fetchone()[0] * c.execute("PRAGMA page_size").fetchone()[0]
        if had or free >= SHRINK_FROM:
            _quiet(lambda: self._shrink(c))
        return bool(had)

    def _shrink(self, c):
        c.execute("VACUUM")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()

    def check(self):
        """is the file damaged? SQLite's quick check (it looks at the title search's index too)"""
        try:
            return self.conn().execute("PRAGMA quick_check(1)").fetchone()[0] != "ok"
        except sqlite3.Error as e:
            return _damaged(e)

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
            c.execute("INSERT OR REPLACE INTO meta(k, v) VALUES('titles_sum', ?)", (_titles_sum(self._all_titles(c)),))

    def _all_titles(self, c):
        return c.execute(f"SELECT {self._TITLE_COLS}, t.flat FROM titles t ORDER BY t.id").fetchall()

    def titles_key(self):
        row = self.conn().execute("SELECT v FROM meta WHERE k='titles_key'").fetchone()
        return row[0] if row else None

    _TITLE_COLS = "t.lib, t.item, t.title, t.year, t.app, t.files, t.size, t.codec, t.tvdb, t.tmdb"

    def titles(self, key):
        """every title of the index when it was built from the snapshot with this key and is still as it was saved (its
        checksum; an earlier version saves none), else None: the caller builds it again. The key check and
        the rows are one read transaction: a put_titles committed between them can't hand back another snapshot's
        rows under this key"""
        with _Read(self.conn()) as c:
            row = c.execute("SELECT v FROM meta WHERE k='titles_key'").fetchone()
            if (row[0] if row else None) != key:
                return None
            was, rows = c.execute("SELECT v FROM meta WHERE k='titles_sum'").fetchone(), self._all_titles(c)
            return [_title_row(r) for r in rows] if was and was[0] == _titles_sum(rows) else None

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


def _titles_sum(rows):
    return hashlib.sha256(repr(rows).encode("utf-8", "backslashreplace")).hexdigest()


def _title_row(r):
    return {"lib": r[0], "item": r[1], "title": r[2], "year": r[3], "app": r[4], "files": r[5], "size": r[6],
            "codec": r[7], "tvdbId": r[8], "tmdbId": r[9]}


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
    RETRY_SECS; Find reads the last audit's list, as 1.0.10). A first open can wait on another process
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
                _failed[k] = (time.monotonic(), f"{type(e).__name__}: {e}"[:300], _damaged(e))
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


def _ask(s, fn, default=None):
    """fn() on store s, quiet as _quiet; a file that turns out to be damaged is noted for status()"""
    try:
        return fn()
    except (sqlite3.Error, OSError, ValueError, MemoryError) as e:
        s.bad = s.bad or _damaged(e)
        return default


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
    if s.bad:
        return {"ok": False, "wal": False, "fts": False, "why": f"{DB_NAME} is damaged: it is set aside at the next start"}
    return s.status()


def put_titles(state_dir, key, rows):
    s = get(state_dir)
    return bool(s) and _ask(s, lambda: s.put_titles(key, rows) or True, False)


def titles(state_dir, key):
    s = get(state_dir)
    return _ask(s, lambda: s.titles(key)) if s else None


def search_titles(state_dir, key, words):
    s = get(state_dir)
    return _ask(s, lambda: s.search_titles(key, words)) if s else None


def at_start(state_dir):
    """the service's start, before the page, the scheduler and any other connection: empty an earlier version's second
    copy (drop_copies), then look whether the file is damaged. A damaged one is set aside, whole, and a new one begun:
    Find builds its title index again from the last audit's list, and nothing else was in it that a page reads. Only at
    a start: SQLite may drop the new file's -wal when a connection to a file moved away closes
    -> the name it was set aside under; "" when DAMAGED_KEEP are kept already: nothing is deleted or written over, the
    file stays where it is and isn't used, and status() says so; None when nothing is wrong with it"""
    drop_copies(state_dir)
    s = get(state_dir)
    k = os.path.realpath(state_dir) if state_dir else ""
    if s is None:
        f = _failed.get(k) if enabled() else None
        if not f or not f[2]:
            return None
    elif not s.check():
        return None
    else:
        _quiet(s.close)
    with _lock:
        _stores.pop(k, None)
    aside = _quiet(lambda: _set_aside(state_dir))
    with _lock:
        if not aside:
            why = (f"{DB_NAME} is damaged, and {DAMAGED_KEEP} damaged ones are kept already: delete the {DB_NAME}.damaged files and "
                   "start again") if aside == "" else f"{DB_NAME} is damaged and couldn't be set aside: the next start tries again"
            _failed[k] = (math.inf, why, True)
            return aside
        _failed.pop(k, None)
    get(state_dir)
    return aside


def _set_aside(state_dir):
    """rename the database and its two side files to the first free name of DAMAGED_KEEP. The database last: cut off in
    between, the next start finds it damaged again, never a new one beside an old -wal -> the name, "" when none is free"""
    path = os.path.join(state_dir, DB_NAME)
    for i in range(1, DAMAGED_KEEP + 1):
        name = f"{DB_NAME}.damaged" + (f"-{i}" if i > 1 else "")
        to = os.path.join(state_dir, name)
        if any(os.path.lexists(to + x) for x in ("", "-wal", "-shm")):
            continue
        for x in ("-wal", "-shm", ""):
            if os.path.lexists(path + x):
                os.rename(path + x, to + x)
        return name
    return ""


def drop_copies(state_dir):
    """every start of the service (at_start): Store.drop_copies. Every time and not once: a copy
    of the database put back, or a while on an earlier version, brings the rows back -> True, False (nothing to empty) or
    None (no store, or an error: the next start tries again)"""
    s = get(state_dir)
    return _quiet(s.drop_copies) if s else None


def _days_lived(since, now, ran):
    """the days from since to now that the audits (ran: their times) went by in: a gap of more than OLD_COPIES_GAP days
    counts for nothing, so a clock that jumps ahead and stays there makes no copy old"""
    at = [since, *sorted(t for t in ran if since <= t <= now), now]
    return sum((b - a).total_seconds() for a, b in zip(at, at[1:]) if b - a <= datetime.timedelta(days=OLD_COPIES_GAP)) // 86400


def drop_old_copies(state_dir, now, ran, days=OLD_COPIES_DAYS):
    """the nightly cleanup: remove the copies earlier versions made of the database each night, once they are more than
    `days` days past the date in their name; then their folder, when nothing else is in it. A plain file of exactly that
    name only: nothing else there is touched, and none is made any more. ran: the times of the audits on record, which
    the days are counted by (_days_lived)
    -> [the names removed]"""
    d, out = os.path.join(state_dir, OLD_COPIES_DIR), []
    if os.path.islink(d):
        return out
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return out
    for f in names:
        m, p = _OLD_COPY_RX.match(f), os.path.join(d, f)
        try:
            if m and _days_lived(datetime.datetime.strptime(m.group(1), "%Y%m%d"), now, ran) > days and os.path.isfile(p) \
                    and not os.path.islink(p):
                os.remove(p)
                out.append(f)
        except (OSError, ValueError):          # can't be removed now, or a number that is no date: it stays
            continue
    if out:
        try:
            os.rmdir(d)                        # only an empty one goes
        except OSError:
            pass
    return out
