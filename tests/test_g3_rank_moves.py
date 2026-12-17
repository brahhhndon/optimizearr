"""1.0.8 test review M10, M11, M12: rank-moves.json edges the main rank-move tests don't reach: schema 2 with no
library moves, "_comment" keys, the RANK_MOVES_MAX limit counted across libraries, a library that is not in the
config, case-only duplicates inside one library, a file written by a newer version than this one reads, and a plan
hash that does not depend on the order the moves were written in. Offline."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_library_rank_moves as LR  # noqa: E402

LIB = LR.LIB


def mv(to="qxr"):
    return {"to": to, "shipped": []}


class Edges(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.moves = os.path.join(self.tmp, "rank-moves.json")

    def model(self):
        return T.Model(config_path=I.CONFIG, overlay_path=os.path.join(self.tmp, "o.json"), moves_path=self.moves)

    def test_schema_2_with_empty_libraries_is_schema_1(self):
        for libs in ({}, {LIB: {}}):
            doc = T.check_rank_moves({"schema": 2, "moves": {"ZZNEW": mv()}, "libraries": libs})
            self.assertEqual(doc["schema"], 1)
            self.assertNotIn("libraries", doc)
            saved = T.rank_moves_to_save(doc)
            self.assertEqual(saved["schema"], 1)                          # an older version still reads it
            self.assertNotIn("libraries", saved)
        # saved with an empty libraries object by hand: still written as schema 1
        self.assertEqual(T.rank_moves_to_save({"schema": 2, "moves": {}, "libraries": {LIB: {}}})["schema"], 1)

    def test_comment_keys_are_skipped_everywhere(self):
        doc = T.check_rank_moves({"schema": 2, "_comment": "x", "moves": {"_note": "text", "ZZNEW": mv()},
                                  "libraries": {"_comment": "text", LIB: {"_c": 1, "ZZNEW": mv()}}})
        self.assertEqual(list(doc["moves"]), ["ZZNEW"])
        self.assertEqual(list(doc["libraries"]), [LIB])
        self.assertEqual(list(doc["libraries"][LIB]), ["ZZNEW"])
        self.assertEqual(T.rank_moves_flat(doc), {("ZZNEW", None): "qxr", ("ZZNEW", LIB): "qxr"})

    def test_the_limit_counts_moves_across_every_library(self):
        with mock.patch.object(T, "RANK_MOVES_MAX", 4):
            ok = {"schema": 2, "moves": {"A1": mv(), "A2": mv()}, "libraries": {LIB: {"B1": mv(), "B2": mv()}}}
            T.check_rank_moves(ok)                                           # exactly the limit
            over = {"schema": 2, "moves": {"A1": mv(), "A2": mv()},
                    "libraries": {LIB: {"B1": mv()}, "radarr": {"B2": mv(), "B3": mv()}}}
            with self.assertRaises(T.Abort) as cm:
                T.check_rank_moves(over)
            self.assertIn("more than 4 moves", str(cm.exception))
        big = {"schema": 2, "moves": {f"G{i}": mv() for i in range(T.RANK_MOVES_MAX // 2 + 1)},
               "libraries": {LIB: {f"H{i}": mv() for i in range(T.RANK_MOVES_MAX // 2)}}}
        with self.assertRaises(T.Abort):
            T.check_rank_moves(big)

    def test_case_only_duplicates_inside_one_library_stop(self):
        with self.assertRaises(T.Abort) as cm:
            T.check_rank_moves({"schema": 2, "moves": {}, "libraries": {LIB: {"Edge": mv(), "EDGE": mv()}}})
        self.assertIn("listed twice", str(cm.exception))
        # the same group in two different libraries, or global plus one library, is fine
        T.check_rank_moves({"schema": 2, "moves": {"Edge": mv()},
                            "libraries": {LIB: {"Edge": mv()}, "radarr": {"edge": mv()}}})

    def test_bad_library_names_and_shapes_stop(self):
        for libs in ({"../x": {"A": mv()}}, {"a b": {"A": mv()}}, {LIB: ["A"]}, {LIB: "A"}, ["x"], "x"):
            with self.assertRaises(T.Abort, msg=libs):
                T.check_rank_moves({"schema": 2, "moves": {}, "libraries": libs})
        with self.assertRaises(T.Abort):                                      # schema 1 cannot hold library moves
            T.check_rank_moves({"schema": 1, "moves": {}, "libraries": {LIB: {"A": mv()}}})

    def test_a_library_missing_from_the_config_does_not_stop_the_load(self):
        doc = T.new_rank_moves()
        T.set_rank_move(doc, LR.shipped(), "Edge2020", "qxr", library=LIB)
        doc["schema"] = 2
        doc["libraries"]["gone-library"] = {"ZZNEW": mv()}
        I.wjson(self.moves, T.rank_moves_to_save(doc))
        with redirect_stderr(io.StringIO()) as err:
            m = self.model()
        self.assertIn("no library named gone-library", err.getvalue())
        self.assertIn("gone-library", m.library_skipped)                     # said, not an error
        self.assertIn("edge2020", {n.lower() for n in m.d_for(LIB)["x265_tiers"]["qxr"]["names"]})  # the rest applied
        self.assertIs(m.d_for("radarr"), m.d)

    def test_a_file_from_a_newer_version_than_this_one_reads_stops_and_is_left_alone(self):
        # a file 1.0.8 wrote (schema 2), read by a version that only knows schema 1
        doc = T.new_rank_moves()
        T.set_rank_move(doc, LR.shipped(), "Edge2020", "qxr", library=LIB)
        saved = T.rank_moves_to_save(doc)
        self.assertEqual((saved["schema"], saved["written_by"]), (2, T.VERSION))
        I.wjson(self.moves, saved)
        with open(self.moves, "rb") as fh:
            before = fh.read()
        with mock.patch.object(T, "RANK_MOVES_SCHEMAS", (1,)):
            with self.assertRaises(T.Abort) as cm:
                T.load_rank_moves(self.moves)
        msg = str(cm.exception)
        self.assertIn(f"written by Optimizearr {T.VERSION}", msg)
        self.assertIn("reads schemas 1 only", msg)
        self.assertNotIn("\n", msg.strip())                                  # one sentence block, no traceback
        self.assertNotIn("Traceback", msg)
        with open(self.moves, "rb") as fh:
            self.assertEqual(fh.read(), before)                              # byte-identical afterwards

    def test_a_schema_that_is_not_a_number_is_a_plain_stop(self):
        for sch in ("2", 2.5, True, None, [], -1, 0):
            with self.assertRaises(T.Abort, msg=sch):
                T.check_rank_moves({"schema": sch, "moves": {}})


class PlanHash(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def model(self, name, doc):
        path = os.path.join(self.tmp, name)
        I.wjson(path, T.rank_moves_to_save(doc))
        return T.Model(config_path=I.CONFIG, overlay_path=os.path.join(self.tmp, "o.json"), moves_path=path)

    def doc(self, order):
        d, sh = T.new_rank_moves(), LR.shipped()
        for lib, g, t in order:
            T.set_rank_move(d, sh, g, t, library=lib)
        return d

    def test_the_plan_hash_does_not_depend_on_the_order_moves_were_staged(self):
        a = [(LIB, "Edge2020", "qxr"), ("radarr", "ZZNEW", "t1"), (LIB, "ZZNEW", "t1")]
        m1, m2 = self.model("a.json", self.doc(a)), self.model("b.json", self.doc(list(reversed(a))))
        self.assertEqual(T.desired_parts(m1)["data"], T.desired_parts(m2)["data"])
        self.assertEqual(T.desired_parts(m1)["data"], T.desired_parts(m1)["data"])   # and twice the same

    def test_staging_the_same_move_twice_changes_nothing(self):
        d = self.doc([(LIB, "Edge2020", "qxr")])
        once = json.dumps(T.rank_moves_to_save(d))
        T.set_rank_move(d, LR.shipped(), "Edge2020", "qxr", library=LIB)
        self.assertEqual(json.dumps(T.rank_moves_to_save(d)), once)


if __name__ == "__main__":
    unittest.main()
