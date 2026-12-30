"""1.0.8 test review M5 and M6: the one-time carry-over of a Hide when a To fix row's id changes form (N8), on its edges:
a Hide with an expiry, two old ids for one new row, a failing save, doing it twice, a Hide the new id already has,
odd "was" values; and the "not in any arr" folder row, whose old per-file ids carry only for a one-file folder.
Offline; made-up titles."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_fix_rows as B1  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402

NEW = "language:radarr:t:50:first"
OLD = "language:radarr:501"
OLD2 = "language:radarr:t:50:audio"


class Carry(B1.Base):
    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={})

    def carry(self, items):
        self.svc.fix_row_carry(items)

    def test_a_hide_with_an_expiry_carries_with_the_same_expiry(self):
        until = "2027-01-15T00:00:00"
        self.svc.ignored[OLD] = until
        self.carry([{"id": NEW, "was": [OLD]}])
        self.assertEqual(self.svc.ignored, {NEW: until})

    def test_two_old_ids_for_one_new_row_move_one_and_leave_the_other(self):
        self.svc.ignored.update({OLD: "forever", OLD2: "2027-01-15T00:00:00"})
        self.carry([{"id": NEW, "was": [OLD, OLD2]}])
        self.assertIn(NEW, self.svc.ignored)
        self.assertEqual(self.svc.ignored[NEW], "forever")                   # the first listed
        self.assertEqual(self.svc.ignored[OLD2], "2027-01-15T00:00:00")      # the other is left as it was
        self.assertNotIn(OLD, self.svc.ignored)

    def test_the_second_call_changes_nothing(self):
        self.svc.ignored[OLD] = "forever"
        self.carry([{"id": NEW, "was": [OLD]}])
        before = dict(self.svc.ignored)
        with mock.patch.object(self.svc, "save") as save:
            self.carry([{"id": NEW, "was": [OLD]}])
            save.assert_not_called()                                         # nothing moved: nothing written
        self.assertEqual(self.svc.ignored, before)

    def test_a_save_that_fails_is_swallowed_and_the_move_stays_in_memory(self):
        self.svc.ignored[OLD] = "forever"
        with mock.patch.object(self.svc, "save", side_effect=OSError("disk full")) as save:
            self.carry([{"id": NEW, "was": [OLD]}])
            save.assert_called_once()
        self.assertEqual(self.svc.ignored, {NEW: "forever"})

    def test_a_save_is_made_only_when_something_moved(self):
        with mock.patch.object(self.svc, "save") as save:
            self.carry([{"id": NEW, "was": [OLD]}, {"id": "x:y:z"}, {"id": "a:b:c", "was": []}])
            save.assert_not_called()
            self.svc.ignored[OLD] = "forever"
            self.carry([{"id": NEW, "was": [OLD]}])
            save.assert_called_once()

    def test_a_hide_the_new_id_already_has_is_never_overwritten_and_the_old_one_stays(self):
        self.svc.ignored.update({NEW: "2027-02-01T00:00:00", OLD: "forever"})
        self.carry([{"id": NEW, "was": [OLD]}])
        self.assertEqual(self.svc.ignored[NEW], "2027-02-01T00:00:00")
        self.assertEqual(self.svc.ignored[OLD], "forever")

    def test_odd_was_values_are_skipped(self):
        self.svc.ignored[OLD] = "forever"
        for was in (None, [], [None], [5], [OLD.encode()], ["", "nope"], [NEW], [[OLD]]):
            self.carry([{"id": NEW, "was": was}])
            self.assertEqual(self.svc.ignored, {OLD: "forever"}, was)
        self.carry([{"id": NEW}, {"id": NEW, "was": None}])
        self.assertEqual(self.svc.ignored, {OLD: "forever"})

    def test_a_row_listing_its_own_id_does_not_move_it_onto_itself(self):
        self.svc.ignored[NEW] = "forever"
        self.carry([{"id": NEW, "was": [NEW]}])
        self.assertEqual(self.svc.ignored, {NEW: "forever"})

    def test_two_rows_that_were_one_are_both_hidden_once(self):
        """1.3.0: the owner hid the one row that stood for both. Its Hide is moved, so a row that comes later gets none"""
        two = "language:radarr:t:51:first"
        self.svc.ignored[OLD] = "2027-01-15T00:00:00"
        self.carry([{"id": NEW, "was": [OLD]}, {"id": two, "was": [OLD]}])
        self.assertEqual(self.svc.ignored, dict.fromkeys((NEW, two), "2027-01-15T00:00:00"))
        self.carry([{"id": "language:radarr:t:52:first", "was": [OLD]}])
        self.assertEqual(sorted(self.svc.ignored), sorted((NEW, two)))

    def test_the_carried_hide_is_written_to_disk(self):
        self.svc.ignored[OLD] = "forever"
        self.carry([{"id": NEW, "was": [OLD]}])
        again = self.service(jobs={})                                        # a new Service reads the same state
        self.assertEqual(again.ignored.get(NEW), "forever")
        self.assertNotIn(OLD, again.ignored)


class UntrackedFolderRows(C.ServiceBase):
    """the folder row's old per-file ids carry for a one-file folder only (a many-file folder is a new kind of row)"""
    state = property(lambda self: self.cfg["state_dir"])

    def files(self, svc, paths):
        wj(self.state, "storage-audit.json", {"fs": {"untracked": [
            {"path": p, "instances": ["sonarr"], "gb": 1.0} for p in paths]}})
        return [i for i in svc.fix_items() if i["area"] == "storage"]

    def test_a_many_file_folder_does_not_inherit_hides_of_its_files_old_ids(self):
        svc = self.service(jobs={})
        one = self.files(svc, ["/tv/Show/Season 1/a.mkv"])[0]
        old = one["was"][0]
        self.assertIn(":untracked:", old)
        two = self.files(svc, ["/tv/Show/Season 1/a.mkv", "/tv/Show/Season 2/b.mkv"])
        self.assertEqual(len(two), 1)
        row = two[0]
        self.assertEqual(len(row["files"]), 2)
        self.assertIn(":untracked-dir:", row["id"])
        # a Hide made under a file's own old id: the group is not hidden by it (documented: only a one-file row carries)
        svc.ignore_fix(old, "forever")
        row = self.files(svc, ["/tv/Show/Season 1/a.mkv", "/tv/Show/Season 2/b.mkv"])[0]
        self.assertFalse(row["ignored"])
        self.assertEqual(svc.ignored.get(old), "forever")                   # and the old Hide is left untouched

    def test_a_one_file_folder_carries_and_is_idempotent(self):
        svc = self.service(jobs={})
        row = self.files(svc, ["/movies/x/old.mkv"])[0]
        svc.ignore_fix(row["was"][0], "forever")
        for _ in range(2):
            row = self.files(svc, ["/movies/x/old.mkv"])[0]
            self.assertTrue(row["ignored"])
        self.assertNotIn(row["was"][0], svc.ignored)
        self.assertEqual(svc.ignored[row["id"]], "forever")

    def test_hiding_one_folder_leaves_its_sibling_folder_alone(self):
        svc = self.service(jobs={})
        rows = self.files(svc, ["/tv/A/Season 1/a.mkv", "/tv/B/Season 1/b.mkv"])
        self.assertEqual(len(rows), 2)
        svc.ignore_fix(rows[0]["id"], "forever")
        again = {r["id"]: r for r in self.files(svc, ["/tv/A/Season 1/a.mkv", "/tv/B/Season 1/b.mkv"])}
        self.assertEqual(sum(1 for r in again.values() if r["ignored"]), 1)


if __name__ == "__main__":
    unittest.main()
