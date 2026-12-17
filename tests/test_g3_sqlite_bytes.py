"""1.0.8 test review H3: reading a settings database from bytes (the page's upload; Python 3.11+'s deserialize) is
exercised on every Python: the branch that needs 3.11 is tested here with a stand-in connection, so a machine on 3.9
runs both sides (test_import's real-deserialize test still runs where it exists). Offline."""
import argparse
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_import as TI  # noqa: E402

REAL_CONNECT = sqlite3.connect


class NoDeserialize:
    """a connection of a Python before 3.11: no deserialize"""
    closed = False

    def close(self):
        self.closed = True


class WithDeserialize:
    """a connection of Python 3.11+: deserialize(data) loads a database from bytes (done here with a temp file)"""

    def __init__(self, fail=False):
        self.con, self.fail, self.given = REAL_CONNECT(":memory:"), fail, None

    def deserialize(self, data):
        self.given = bytes(data)
        if self.fail:
            raise sqlite3.DatabaseError("file is not a database")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.db")
            with open(p, "wb") as fh:
                fh.write(data)
            src = REAL_CONNECT(p)
            try:
                src.backup(self.con)
            finally:
                src.close()

    def __getattr__(self, name):
        return getattr(self.con, name)


def connector(stand_in):
    def connect(target, *a, **kw):
        return stand_in if target == ":memory:" else REAL_CONNECT(target, *a, **kw)
    return connect


class FromBytes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        self.db = os.path.join(self.tmp, "c.db")
        TI.cleanuparr_db(self.db)
        with open(self.db, "rb") as fh:
            self.data = fh.read()

    def test_a_python_before_3_11_says_so_and_closes_the_connection(self):
        con = NoDeserialize()
        with mock.patch.object(sqlite3, "connect", connector(con)):
            with self.assertRaises(T.Abort) as cm:
                T.import_read_db(self.data, None, {"arr_instances": ("id",)})
        self.assertIn("3.11", str(cm.exception))
        self.assertIn("path instead of -", str(cm.exception))
        self.assertTrue(con.closed)

    def test_a_python_with_deserialize_reads_the_bytes_and_only_the_listed_columns(self):
        con = WithDeserialize()
        with mock.patch.object(sqlite3, "connect", connector(con)):
            rows = T.import_read_db(self.data, None, {"arr_instances": ("id", "name", "nope"), "other": ("x",)})
        self.assertEqual(con.given, self.data)
        self.assertEqual(set(rows), {"arr_instances"})
        self.assertEqual(list(rows["arr_instances"][0]), ["id", "name"])           # listed and existing columns only

    def test_the_whole_import_from_bytes_on_the_stand_in(self):
        con = WithDeserialize()
        with mock.patch.object(sqlite3, "connect", connector(con)):
            out = T.import_run(TI.model(), "cleanuparr", self.data, None, argparse.Namespace()).as_json()
        TI.Databases.check_cleanuparr(self, out)                                    # the same checks as the real one
        self.assertNotIn("made-up", str(out))                                       # no key or password in the answer

    def test_bytes_that_are_not_a_database_are_one_plain_stop(self):
        con = WithDeserialize(fail=True)
        with mock.patch.object(sqlite3, "connect", connector(con)):
            with self.assertRaises(T.Abort) as cm:
                T.import_read_db(b"not a database", None, {"arr_instances": ("id",)})
        self.assertIn("not a SQLite database", str(cm.exception))
        self.assertNotIn("Traceback", str(cm.exception))

    def test_a_path_never_needs_deserialize(self):
        con = NoDeserialize()                                                       # an old Python: the path still works
        with mock.patch.object(sqlite3, "connect", connector(con)):
            rows = T.import_read_db(None, self.db, {"arr_instances": ("id",)})
        self.assertEqual(rows["arr_instances"][0]["id"], "1")


if __name__ == "__main__":
    unittest.main()
