"""The Transmission, Deluge and rTorrent writers' guards that only one line protects: each test here fails if that
line is removed or loosened (the pattern of tests/test_mutation_kills_client.py)."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_dl_writes as W  # noqa: E402

H1, H2 = W.H1, W.H2


class _Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.jfile = os.path.join(self.tmp, "journals", "actions-20261211.jsonl")


class WriterGuards(_Tmp):
    def writers(self, **kw):
        tr, de, rt = W.FakeTr({H1: {"labels": ["radarr"]}}), W.FakeDe(prios={H1: [4]}), W.FakeRt()
        return [(T.TransmissionWriter(W.tr_client(tr), W.journal(self.tmp), 20, **kw), tr),
                (T.DelugeWriter(W.de_client(de), W.journal(self.tmp), 20, **kw), de),
                (T.RTorrentWriter(W.rt_client(rt), W.journal(self.tmp), 20, **kw), rt)]

    def test_pause_role_line(self):                         # `if path in TORRENT_PAUSE_OPS and not self.pause_ok`
        for w, f in self.writers():
            for op in ("torrents/stop", "torrents/start", "torrents/pause", "torrents/resume"):
                with self.assertRaises(PermissionError, msg=(w.KIND, op)):
                    w.write(op, {"hashes": H1}, {})
            self.assertEqual(f.writes, [])

    def test_pause_role_must_be_a_known_role(self):
        for w, f in self.writers(pause_ok="cleanup"):
            self.assertFalse(w.pause_ok)

    def test_category_role_line(self):                      # `if path == "torrents/setCategory" and not ...`
        for w, f in self.writers(category_ok="yes"):
            with self.assertRaises(PermissionError, msg=w.KIND):
                w.write("torrents/setCategory", {"hashes": H1, "category": "radarr"}, {})
            self.assertEqual(f.writes, [])

    def test_plain_values_line(self):
        for w, f in self.writers():
            for p in ({"hashes": [H1]}, {"hashes": H1, "deleteFiles": False}):
                with self.assertRaises(PermissionError, msg=w.KIND):
                    w.write("torrents/delete", p, {})
            self.assertEqual(f.writes, [])

    def test_every_call_checked_against_the_shapes(self):   # the refusal loop over native()'s calls
        for w, f in self.writers():
            w.native = lambda path, params, k=w.KIND: [{"transmission": ("session-set", {"x": 1}),
                                                        "deluge": ("core.set_config", [{}]),
                                                        "rtorrent": ("execute.throw", ["sh"])}[k]]
            with self.assertRaises(PermissionError, msg=w.KIND):
                w.write("torrents/recheck", {"hashes": H1}, {})
            self.assertEqual(f.writes, [])
        self.assertFalse(os.path.exists(self.jfile))

    def test_journal_before_any_send(self):
        for w, f in self.writers():
            seen = []
            w.send = lambda m, a, w=w: seen.append(os.path.exists(self.jfile))
            w.write("torrents/recheck", {"hashes": H1}, {})
            self.assertEqual(seen, [True], w.KIND)

    def test_the_cap_counts_torrents_not_calls(self):      # Deluge and rTorrent send one call a torrent
        hs = "|".join(f"{i:040x}" for i in range(3))
        for w, f in self.writers():
            w.cap = 2
            with self.assertRaises(PermissionError, msg=w.KIND):
                w.write("torrents/delete", {"hashes": hs, "deleteFiles": "false"}, {})
            self.assertEqual(f.writes, [])

    def test_hard_cap_holds_above_the_config(self):
        hs = "|".join(f"{i:040x}" for i in range(T.QBIT_WRITES_HARD_MAX + 1))
        for w, f in self.writers():
            w.cap = 10 ** 6
            with self.assertRaises(PermissionError, msg=w.KIND):
                w.write("torrents/delete", {"hashes": hs, "deleteFiles": "false"}, {})
            self.assertEqual(f.writes, [])


class WritersPerClient(_Tmp):
    def test_a_kind_whose_writes_are_off(self):             # `if kind not in self.kinds`
        tw = T.TorrentWriters({"clients": {"deluge": W.de_client(W.FakeDe())}}, W.journal(self.tmp), 20,
                              kinds=("transmission",))
        with self.assertRaises(PermissionError):
            tw.get("deluge")
        with self.assertRaises(PermissionError):
            tw.get(None)                                    # a row without a client is qBittorrent's

    def test_qbit_gets_qbits_writer(self):
        import test_qbit_writes as Q
        self.assertIsInstance(T.torrent_writer("qbit", Q.qb_client(Q.FakeQbHttp()), None, 20), T.QbitWriter)
        with self.assertRaises(PermissionError):
            T.torrent_writer("nzbget", object(), None, 20)


class CheckGuards(unittest.TestCase):
    def ctx(self, kinds=("deluge",)):
        return {"conf": T.qbit_writes_conf({}), "tracked": set(), "glob": None, "globs": {}, "qb": None,
                "kinds": kinds}

    def test_also_in_line(self):
        ok, why, _ = T.qbit_check("qbit-recheck", W.row(H1, "deluge", also_in=["qbit"]), {"ok": True}, self.ctx())
        self.assertFalse(ok)
        self.assertIn("two torrent clients", why)

    def test_kinds_line(self):
        ok, _, _ = T.qbit_check("qbit-recheck", W.row(H1, "deluge"), {"ok": True}, self.ctx(("qbit",)))
        self.assertFalse(ok)

    def test_capability_line(self):
        ok, _, _ = T.qbit_check("qbit-tag-obsolete", W.row(H1, "deluge"), {"ok": True}, self.ctx())
        self.assertFalse(ok)

    def test_rtorrent_files_only_with_quarantine(self):
        ok, _, extra = T.qbit_check("qbit-remove-done-files", W.row(H1, "rtorrent"),
                                    {"ok": True, "torrents": {}, "clients": {"rtorrent": W.rt_client(W.FakeRt())}},
                                    self.ctx(("rtorrent",)))
        self.assertTrue(ok)
        self.assertIs(extra.get("delete_files"), False)


class LabelMoves(_Tmp):
    def test_label_must_exist_and_move_completed_refused(self):
        t = W.row(H1, "deluge")
        with open(os.path.join(self.tmp, "T aaaa"), "w") as fh:
            fh.write("x")
        snap = {"ok": True, "torrents": {H1: t}, "path_maps": {"deluge": {"/data/torrents": self.tmp}}, "clients": {"deluge": W.de_client(W.FakeDe(options={
            "seeding": {"apply_move_completed": True, "move_completed": True}}))}}
        snap["clients"]["deluge"].all_files = lambda: {H1: (t["save_path"], [(t["name"], 1, 1)])}
        self.assertTrue(T.label_move_block(t, snap, "seeding"))
        self.assertTrue(T.label_move_block(t, snap, "nope"))
        self.assertEqual(T.label_move_block(t, snap, "sonarr"), "")


if __name__ == "__main__":
    unittest.main()
