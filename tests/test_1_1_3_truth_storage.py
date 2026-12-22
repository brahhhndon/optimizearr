"""1.1.3 (A-02): a Storage check that left the folders out (a parity check runs) keeps the last full check's lists and
says so; it is never shown as a clean 0. Offline; made-up names only."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_storage_audit as SA  # noqa: E402
from test_fixhub import wj  # noqa: E402

LISTS = {"untracked": [{"path": "/media/movies/Made Up (2001)/old.mkv", "gb": 14.2, "instance": "radarr"}],
         "not_linked": [], "untracked_count": 1, "untracked_gb": 14.2, "not_linked_count": 0, "not_linked_gb": 0}


class KeptLists(SA.StorageBase):
    def parity(self, on):
        T.host_guards = (lambda m, sw: [{"guard": "parity", "state": "wait", "detail": "parity check 12%"}]) if on \
            else self._host_guards

    def test_a_skipped_walk_keeps_the_last_full_lists(self):
        self.parity(True)
        rc, out, rep = self.audit()
        self.assertEqual((rep["fs"]["ran"], rep["fs"].get("kept_at"), rc), (False, None, 0), out)
        wj(self.model.state_dir, "storage-audit.json", {"at": "2026-12-20T07:17:00", "fs": dict(LISTS, ran=True)})
        for _ in range(2):                                   # skipped twice: still the full check's time
            rc, out, rep = self.audit()
            self.assertEqual(rep["fs"]["untracked"], LISTS["untracked"])
            self.assertEqual((rep["fs"]["ran"], rep["fs"]["kept_at"]), (False, "2026-12-20T07:17:00"))
            self.assertIn("file-system checks not run", out)
            self.assertIn("the lists of 2026-12-20 07:17 are kept", out)
            self.assertEqual(rc, 0, out)                     # nothing new was found by this run
        self.parity(False)
        rc, out, rep = self.audit()
        self.assertTrue(rep["fs"]["ran"])
        self.assertNotIn("kept_at", rep["fs"])
        self.assertNotIn(LISTS["untracked"][0], rep["fs"]["untracked"])

    def test_no_folders_set_up_keeps_nothing(self):
        wj(self.model.state_dir, "storage-audit.json", {"at": "2026-12-20T07:17:00", "fs": dict(LISTS, ran=True)})
        self.model.c.pop("storage")
        _, _, rep = self.audit()
        self.assertEqual(rep["fs"]["untracked"], [])


class Page(C.ServiceBase):
    def page(self, fs):
        svc = self.service(jobs={})
        wj(svc.state_dir, "storage-audit.json", {"at": "2026-12-20T21:00:00", "duplicates": [], "fs": fs})
        return svc, S.render_fix(svc.fix_items(), tab="storage")

    def test_kept_lists_show_with_their_date(self):
        fs = dict(LISTS, ran=False, skipped="parity check running: no folder was walked", kept_at="2026-12-20T07:17:00")
        svc, h = self.page(fs)
        self.assertIn("Folders not checked", h)
        self.assertIn("(parity check running)", h)
        self.assertIn("are from the check", h)
        self.assertIn("Made Up (2001)", h)
        self.assertIn("Folders not checked", S.render_storage(svc.storage_page("copies"), {}))

    def test_never_checked_is_not_a_zero(self):
        _, h = self.page({"ran": False, "skipped": "parity check running: no folder was walked", "untracked": [],
                          "not_linked": []})
        self.assertIn("are not checked yet", h)
        self.assertNotIn("No storage ideas right now", h)
        _, h = self.page({"ran": False, "skipped": "no storage block, so no folder was walked"})
        self.assertIn("no media folders are set up", h)

    def test_a_check_that_looked_says_nothing(self):
        _, h = self.page(dict(LISTS, ran=True))
        self.assertNotIn("not checked", h.split("<main", 1)[-1])


if __name__ == "__main__":
    unittest.main()
