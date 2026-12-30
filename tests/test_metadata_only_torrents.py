"""2026-12-21 (owner-approved): a torrent still fetching its metadata has no files and nothing downloaded, so its
unknown private flag no longer keeps it in the client; everything else that keeps a torrent still does. And a
removal that left a torrent in the client says so on Queue."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_qbit_queue as P2  # noqa: E402

OK_SNAP = {"configured": True, "ok": True, "label": "qBittorrent"}
CTX = {"private_indexers": {}, "queue_owners": {}}


def meta(**kw):
    t = P2.torrent("h", state="metaDL", progress=0, size=0, amount_left=0, has_metadata=False, private=None,
                   save_path=None, content_path=None)
    t.update(kw)
    return t


def keep(t, ctx=None, snap=None):
    return T.torrent_keep_reason("Idx", t, snap or OK_SNAP, CTX if ctx is None else ctx, lambda: {})


class MetadataOnly(unittest.TestCase):
    def test_metadata_only_may_go(self):
        self.assertTrue(T.metadata_only_torrent(meta()))
        self.assertEqual(keep(meta()), "")
        self.assertEqual(keep(meta(state="forcedMetaDL", has_metadata=None)), "")
        self.assertEqual(keep(meta(state="stalledDL", has_metadata=False)), "")
        self.assertEqual(keep(meta(size=None, progress=None)), "")

    def test_anything_with_files_or_progress_still_stays(self):
        self.assertEqual(keep(meta(progress=0.01)), "private flag unknown")
        self.assertEqual(keep(meta(size=8e9)), "private flag unknown")
        self.assertEqual(keep(meta(state="stalledDL", has_metadata=True)), "private flag unknown")
        self.assertEqual(keep(meta(size="0")), "private flag unknown")
        self.assertEqual(keep(meta(progress=True)), "private flag unknown")
        self.assertFalse(T.metadata_only_torrent(None))

    def test_other_guards_still_keep_it(self):
        self.assertEqual(keep(meta(private=True)), "private torrent")
        self.assertIn("private indexer", keep(meta(), ctx={"private_indexers": {"Idx": "x"}, "queue_owners": {}}))
        self.assertIn("Prowlarr", keep(meta(), ctx={"queue_owners": {}}))
        self.assertIn("Prowlarr", keep(meta(), ctx={"prowlarr_down": True, "private_indexers": {}, "queue_owners": {}}))
        self.assertIn("also queued in", keep(meta(), ctx={"private_indexers": {}, "queue_owners": {"h": {"a", "b"}}}))
        self.assertIn("could not be read", keep(meta(), ctx={"private_indexers": {}, "queue_owners": None}))
        self.assertIn("not readable", keep(meta(), snap={"configured": True, "ok": False}))
        self.assertIn("not found", keep(None))
        self.assertIn("also in", keep(meta(also_in=["qbit2"])))

    def test_queue_url_blocklists_and_removes_it(self):
        row = {"category": "metadata_stuck", "protocol": "torrent", "indexer": "Idx", "queue_id": 7,
               "client": "qBittorrent", "keep_in_client": keep(meta()) or None}
        url = T.queue_delete_path(row, {"remove_from_client": True, "keep_in_client_indexers": []}, {})
        self.assertIn("removeFromClient=true", url)
        self.assertIn("blocklist=true", url)


class QueueWords(unittest.TestCase):
    def test_removed_but_kept_says_still_in_the_client(self):
        rep = {"at": "x", "rows": [{"title": "Winter House", "category": "metadata_stuck", "protocol": "torrent",
                                    "removed": True, "keep_in_client": "private flag unknown",
                                    "not_blocklisted": "kept", "client": "qBittorrent", "instance": "sonarr",
                                    "qb": {"state": "metaDL"}}]}
        page = S.render_queue(rep, "report only", "cmd")
        self.assertIn("removed from the queue only", page)
        self.assertIn("but stays in qBittorrent: private flag unknown", page)
        self.assertNotIn("(kept in the client)", page)


if __name__ == "__main__":
    unittest.main()
