"""1.2.6: the Undo of a category move in rTorrent whose old label no torrent has any more. rTorrent has a label only
while a torrent has it, so a move can take the last one away. A write of its own (RTorrentLabelUndo): the label in this
tool's journal row, on that row's torrent, and nothing else; RTorrentWriter still takes an existing label only. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_dl_writes as W  # noqa: E402

HA, HB = f"{0:040x}", f"{1:040x}"        # FakeRt's torrents, one a label
BATCH = "qb20261211120000abcd"


def move(h=HA, **kw):
    return dict({"do": "qbit-category-move", "batch": BATCH, "hash": h, "name": "N", "client": "rtorrent",
                 "category_before": "radarr", "category_to": "seed"}, **kw)


class Gate(W._Tmp):
    def writer(self, row, labels=("seed", "seed")):
        self.fake = W.FakeRt(labels=labels)
        return T.RTorrentLabelUndo(W.rt_client(self.fake), W.journal(self.tmp), row)

    def test_writes_the_journaled_label_to_that_torrent(self):
        for kw, stored in (({}, "radarr"), ({"category_before": "TV (HD)", "category_before_raw": "TV%20%28HD%29"},
                                            "TV%20%28HD%29"), ({"category_before": "tv sonarr"}, "tv sonarr")):
            w = self.writer(move(**kw))
            w.write("torrents/undoCategory", {"hashes": HA}, {"hash": HA})
            self.assertEqual(self.fake.writes, [("d.custom1.set", (HA.upper(), stored))])
        self.assertEqual([r["phase"] for r in W.jrows(self.tmp)], ["attempt", "ok"] * 3)

    def test_takes_nothing_else(self):
        w = self.writer(move())
        for path, p in (("torrents/undoCategory", {"hashes": HB}),                       # not the move's torrent
                        ("torrents/undoCategory", {"hashes": f"{HA}|{HB}"}),
                        ("torrents/undoCategory", {"hashes": HA, "category": "other"}),  # never the caller's label
                        ("torrents/setCategory", {"hashes": HA, "category": "radarr"}),
                        ("torrents/recheck", {"hashes": HA}), ("torrents/stop", {"hashes": HA}),
                        ("torrents/delete", {"hashes": HA, "deleteFiles": "false"})):
            with self.assertRaises(PermissionError, msg=(path, p)):
                w.write(path, p, {})
        want = (HA.upper(), "radarr")
        self.assertEqual(T.rt_label_undo_refusal("d.custom1.set", list(want), want), "")
        for m, a, wt in (("d.erase", want, want), ("d.custom1.set", (HA.upper(), "x"), want),
                         ("d.custom1.set", (HB.upper(), "radarr"), want), ("d.custom1.set", (*want, "x"), want),
                         ("d.custom1.set", want, None), ("d.custom1.set", (HA.upper(), "a;b"), (HA.upper(), "a;b"))):
            self.assertTrue(T.rt_label_undo_refusal(m, a, wt), (m, a, wt))
        self.assertEqual(self.fake.writes, [])

    def test_only_from_a_journaled_move_of_rtorrent(self):
        for bad in (None, {}, move(client="qbit"), move(client="deluge"), move(do="qbit-tag"), move(undo_of=BATCH),
                    move(category_before=""), move(category_to=""), move(category_before="a;b"), move(hash="x"),
                    move(category_before_raw="sonarr"), move(category_before_raw=7)):
            self.assertIsNone(T.rt_label_undo_want(bad)[0], bad)
            with self.assertRaises(PermissionError, msg=bad):
                self.writer(bad or {}).write("torrents/undoCategory", {"hashes": HA}, {})
            self.assertEqual(self.fake.writes, [])

    def test_read_again_right_before(self):
        for labels in (("sonarr", "seed"), ()):                   # another label by now; no longer there
            with self.assertRaises(T.QbitError):
                self.writer(move(), labels).write("torrents/undoCategory", {"hashes": HA}, {})
            self.assertEqual(self.fake.writes, [])

    def test_report_only_holds_it(self):
        with mock.patch.object(T, "report_only_gate", side_effect=PermissionError("Report only is on")):
            with self.assertRaises(PermissionError):
                self.writer(move()).write("torrents/undoCategory", {"hashes": HA}, {})
        self.assertEqual(self.fake.writes, [])


class Undo(W._Tmp):
    def undo(self, moves, labels, preview=False, kinds=("rtorrent",), shared="", before=("ok",)):
        jdir = os.path.join(self.tmp, "journals")
        os.makedirs(jdir, exist_ok=True)
        jp = os.path.join(jdir, "actions-20261211.jsonl")
        with open(jp, "w") as fh:
            fh.writelines(json.dumps({"phase": p, "qbit": q}) + "\n" for q in moves for p in before)
        self.fake = W.FakeRt(labels=labels)
        cl = W.rt_client(self.fake)
        snap = {"ok": True, "torrents": {t["hash"]: W.row(t["hash"], "rtorrent", category=t["category"])
                                         for t in cl.torrents()}, "clients": {"rtorrent": cl}, "path_maps": {}}
        got = {}
        with mock.patch.object(T, "shared_payload_reason", lambda t, s: shared):
            T._qbit_undo(snap, None, jp, BATCH, preview, lambda **k: got.update(k), "qb20261211120001abcd",
                         kinds=kinds)
        return got

    def test_the_last_torrent_of_a_label_goes_back(self):
        got = self.undo([move()], ("seed", "sonarr"), preview=True)
        self.assertTrue(got["preview"]["rows"][0]["ok"], got)
        got = self.undo([move()], ("seed", "sonarr"))
        self.assertTrue(got["ok"], got)
        self.assertEqual(self.fake.writes, [("d.custom1.set", (HA.upper(), "radarr"))])
        row = W.jrows(self.tmp)[-1]
        self.assertEqual((row["phase"], row["body"]["op"], row["qbit"]["undo_of"], row["qbit"]["category_to"]),
                         ("ok", "torrents/undoCategory", BATCH, "radarr"))

    def test_every_torrent_of_a_run_goes_back(self):
        got = self.undo([move(), move(HB, category_before="tv", category_before_raw="t%76")], ("seed", "seed"))
        self.assertTrue(got["ok"], got)
        self.assertEqual(self.fake.writes, [("d.custom1.set", (HA.upper(), "radarr")),
                                            ("d.custom1.set", (HB.upper(), "t%76"))])

    def test_a_label_some_torrent_has_goes_the_usual_way(self):
        self.undo([move()], ("seed", "radarr"))
        self.assertEqual(self.fake.writes, [("d.custom1.set", (HA.upper(), "radarr"))])
        self.assertEqual(W.jrows(self.tmp)[-1]["body"]["op"], "torrents/setCategory")

    def test_the_other_checks_still_refuse(self):
        for kw in ({"shared": "another torrent shares its files"}, {"kinds": ("deluge",)}):
            self.undo([move()], ("seed", "sonarr"), **kw)
            self.assertEqual(self.fake.writes, [], kw)
        self.undo([move()], ("other", "sonarr"))                  # its label was changed since
        self.assertEqual(self.fake.writes, [])

    def test_the_switch_is_asked_at_the_send_too(self):
        cl = W.rt_client(W.FakeRt(labels=("seed",)))
        tw = T.TorrentWriters({"clients": {"rtorrent": cl}}, W.journal(self.tmp), 5, ("deluge",), category_ok=True)
        with self.assertRaises(PermissionError):
            tw.undo_label(move(), {})

    def test_a_move_to_a_label_nobody_has_is_still_refused(self):
        t = W.row(HA, "rtorrent", category="radarr")
        fake = W.FakeRt(labels=("radarr", "sonarr"))
        snap = {"ok": True, "torrents": {HA: t}, "clients": {"rtorrent": W.rt_client(fake)}, "path_maps": {}}
        with mock.patch.object(T, "shared_payload_reason", lambda t, s: ""):
            self.assertIn("has no label 'seed' (this tool never makes one)", T.torrent_category_block(t, snap, "seed"))
            de = dict(t, client_kind="deluge")                    # Deluge keeps its own list: never made there
            snap["clients"] = {"deluge": W.de_client(W.FakeDe())}
            self.assertIn("has no label", T.torrent_category_block(de, snap, "nope", own_move=move()))
        w = T.RTorrentWriter(W.rt_client(fake), W.journal(self.tmp), 20, category_ok=True)
        with self.assertRaises(T.QbitError):
            w.write("torrents/setCategory", {"hashes": HA, "category": "seed"}, {})
        with self.assertRaises(PermissionError):
            w.write("torrents/undoCategory", {"hashes": HA}, {})
        self.assertEqual(fake.writes, [])


if __name__ == "__main__":
    unittest.main()
