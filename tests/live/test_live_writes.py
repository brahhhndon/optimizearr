"""arrtool's Transmission, Deluge and rTorrent writes against the real clients (tests/live).

Opt in: skipped unless OPTIMIZEARR_LIVE=1, after `python3 tests/live/harness.py up`. Each test adds scratch torrents of
its own (a fresh payload under torrents/scratch, one torrent per client, so none is in two clients), drives the write
through arrtool (act_qbit's buttons and their Undo, space-pause, the writers) with every client's switch on, checks
what the client then reports, and takes its scratch torrents away again. The SPEC torrents are never written.
Off-shape calls are refused before a byte is sent."""
import argparse
import base64
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.parse
import xmlrpc.client
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import harness as H  # noqa: E402
import test_live_clients as L  # noqa: E402

LIVE = L.LIVE
if LIVE:
    import arrtool as T  # noqa: E402
    import test_integration as I  # noqa: E402

KINDS = ("transmission", "deluge", "rtorrent")
SCRATCH = "torrents/scratch"


def setUpModule():
    L.setUpModule()


class FakeArr:
    """one Radarr: an empty queue and a root folder the scratch torrents are not in (GET only)"""

    def get(self, path):
        if path.startswith("/queue"):
            return {"records": [], "totalRecords": 0}
        if path == "/rootfolder":
            return [{"path": "/downloads/media/movies"}]
        if path == "/system/status":
            return {"startTime": "2026-01-01T00:00:00Z"}
        return {} if path.startswith("/config") else []


def scratch_spec(kind, tag, announce):
    return {"key": f"w-{kind}-{tag}", "name": f"Live.W{tag}{kind[:2]}.2024.1080p.WEB-DL.x265-LIVE",
            "files": [(f"Live.W{tag}.2024.1080p.WEB-DL.x265-LIVE.mkv", 160_000), ("Sample/w.sample.mkv", 20_000),
                      ("w.nfo", 500)],
            "dir": SCRATCH, "category": "radarr", "private": True, "announce": announce}


def add_scratch(c, kind, s):
    """write the payload and add it to one client (the harness's own calls, like harness.fill_*) -> its hash"""
    for rel, n in H.files_of(s):
        p = os.path.join(H.DL, s["dir"], s["name"], rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(H.payload_bytes(s, rel, n))
    blob, h = H.make_torrent(s)
    where = f"{H.CLIENT_ROOT}/{s['dir']}"
    if kind == "transmission":
        tr = H.Tr(c)
        tr("torrent-add", metainfo=base64.b64encode(blob).decode(), **{"download-dir": where, "paused": False})
        tr("torrent-set", ids=[h], labels=[s["category"]])
    elif kind == "deluge":
        dg = H.Dg(c)
        dg.login()
        dg("core.add_torrent_file", s["key"] + ".torrent", base64.b64encode(blob).decode(),
           {"download_location": where, "add_paused": False})
        dg("label.set_torrent", h, s["category"])
    else:
        H.Rt(c).p.load.raw_start_verbose("", xmlrpc.client.Binary(blob), f"d.directory.set={where}",
                                         f"d.custom1.set={urllib.parse.quote(s['category'])}")
    return h


def drop_scratch(c, kind, h):
    """take a scratch torrent away again, if a test left it (the harness's own calls). Only one still listed:
    Deluge 2.2 removes a torrent in the background, and a second remove of the same torrent before it is gone leaves
    a dead entry that breaks every later read until the daemon restarts"""
    time.sleep(2)
    try:
        if kind == "transmission":
            tr = H.Tr(c)
            if tr("torrent-get", ids=[h], fields=["hashString"])["torrents"]:
                tr("torrent-remove", ids=[h], **{"delete-local-data": False})
        elif kind == "deluge":
            dg = H.Dg(c)
            dg.login()
            if h in (dg("core.get_torrents_status", {"id": [h]}, ["name"]) or {}):
                dg("core.remove_torrent", h, False)
        elif h.upper() in H.Rt(c).p.download_list("", "main"):
            H.Rt(c).p.d.erase(h.upper())
    except Exception:        # noqa: BLE001  already gone
        pass


class _Live(unittest.TestCase):
    """a model with every torrent client's writes on, the readers on the live clients, scratch torrents per test"""

    def setUp(self):
        self.c = H.creds()
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c["instances"] = {"radarr": dict(self.m.c["instances"]["radarr"])}
        pm = {"/downloads": H.DL}
        for k in KINDS:
            self.m.c[k] = {"url": H.URLS[k], "writes": True, "path_map": dict(pm)}
        # the harness's one tracker holds every test torrent, so a few unregistered scratch ones are a large share
        self.m.c["qbit_writes"] = {"max_per_confirm": 5, "unregistered_wait_hours": 0,
                                   "unregistered_outage_share": 0.6}
        self.m.c["storage"] = {"path_map": dict(pm)}
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.jpath = os.path.join(self.m.state_dir, "journals", f"actions-{time.strftime('%Y%m%d')}.jsonl")
        self.readers = {k: v for k, v in L.readers().items() if k in KINDS}
        self.arrs = {"radarr": (FakeArr(), "radarr", "6")}
        only = mock.patch.object(T, "every_arr_client", lambda model, clients, why=None: dict(self.arrs))
        only.start()                             # no discovery: this one Radarr is all there is
        self.addCleanup(only.stop)
        self.out = []
        self.added = {}

    def scratch(self, announce=H.OK_URL, kinds=KINDS):
        tag = os.urandom(3).hex()
        for k in kinds:
            s = scratch_spec(k, tag, announce)
            self.added[k] = (add_scratch(self.c, k, s), s)
            self.addCleanup(drop_scratch, self.c, k, self.added[k][0])
            self.addCleanup(shutil.rmtree, os.path.join(H.DL, s["dir"], s["name"]), True)
        self.wait(lambda r: all((r[k].get(self.added[k][0]) or {}).get("progress", 0) >= 1 for k in kinds),
                  "the scratch torrents to be complete")
        return {k: self.added[k][0] for k in kinds}

    def downloading(self, kinds=KINDS):
        """scratch torrents still downloading (their payload is nowhere, so they stay so) -> {kind: hash}"""
        tag = os.urandom(3).hex()
        hs = {}
        os.makedirs(os.path.join(H.DL, SCRATCH, f"missing-{tag}"), exist_ok=True)    # rTorrent won't make it
        for k in kinds:
            s = scratch_spec(k, tag, H.OK_URL)
            blob, h = H.make_torrent(s)
            where = f"{H.CLIENT_ROOT}/{s['dir']}/missing-{tag}"
            if k == "transmission":
                H.Tr(self.c)("torrent-add", metainfo=base64.b64encode(blob).decode(),
                             **{"download-dir": where, "paused": False})
            elif k == "deluge":
                dg = H.Dg(self.c)
                dg.login()
                dg("core.add_torrent_file", s["key"] + ".torrent", base64.b64encode(blob).decode(),
                   {"download_location": where, "add_paused": False})
            else:
                H.Rt(self.c).p.load.raw_start_verbose("", xmlrpc.client.Binary(blob), f"d.directory.set={where}")
            hs[k] = h
            self.addCleanup(drop_scratch, self.c, k, h)
        self.addCleanup(shutil.rmtree, os.path.join(H.DL, SCRATCH, f"missing-{tag}"), True)
        self.wait(lambda r: all(str((r[k].get(hs[k]) or {}).get("state")) in T.SPACE_PAUSE_DOWNLOADING
                                for k in kinds), "the scratch torrents to be downloading")
        return hs

    def rows(self):
        return {k: {t["hash"]: t for t in self.readers[k].get("torrents/info")} for k in KINDS}

    def wait(self, ok, what, secs=60):
        end = time.time() + secs
        while time.time() < end:
            r = self.rows()
            if ok(r):
                return r
            time.sleep(1)
        self.fail(f"timed out waiting for {what}")

    def snap(self):
        snap = T.qbit_snapshot(self.m, self.arrs, readers=self.readers)
        self.assertTrue(snap["ok"], snap.get("why"))
        return snap

    def act(self, do, target, **kw):
        # as the confirm page always sends it (1.2.8): "d", the files are deleted, and no torrent named whose files stay
        said = "d" if do in T.QBIT_DANGER_ACTIONS and not kw.get("preview") else None
        args = argparse.Namespace(do=do, target=target, preview=kw.pop("preview", False),
                                  understood=kw.pop("understood", False), keep_files=said)
        T.act_qbit(self.m, args, self.jpath, lambda **r: self.out.append(r), snap=self.snap(), clients=self.arrs)
        return self.out[-1]

    def files(self, kind, h):
        return self.readers[kind].get("torrents/files", hash=h)


class Recheck(_Live):
    def test_each_client(self):
        hs = self.scratch()
        for k in KINDS:
            r = self.act("qbit-recheck", hs[k])
            self.assertTrue(r["ok"], r)
        # each client verifies it again and finds it whole
        self.wait(lambda r: all((r[k].get(hs[k]) or {}).get("progress", 0) >= 1 and
                                not str(r[k][hs[k]].get("state")).startswith("checking") for k in KINDS),
                  "the recheck to finish")


class SkipFilesAndUndo(_Live):
    def test_each_client(self):
        hs = self.downloading()
        for k in KINDS:
            r = self.act("qbit-skip-files", hs[k])
            self.assertTrue(r["ok"], r)
            pr = {f["name"]: f["priority"] for f in self.files(k, hs[k])}
            self.assertEqual({n for n, v in pr.items() if v == 0},
                             {n for n in pr if "sample" in n.lower() or n.endswith(".nfo")}, (k, pr))
            self.act("qbit-undo", r["batch"])
            self.assertFalse([n for n, v in self.files_prio(k, hs[k]).items() if v == 0], k)

    def files_prio(self, k, h):
        return {f["name"]: f["priority"] for f in self.files(k, h)}

    def test_deluge_never_wants_a_skipped_file_of_a_finished_torrent_again(self):
        hs = self.scratch(kinds=("deluge",))
        idx = [i for i, f in enumerate(self.files("deluge", hs["deluge"])) if "sample" in f["name"].lower()][0]
        w = T.torrent_writer("deluge", self.readers["deluge"], T._ActJournal(self.jpath, "live"), 5)
        w.write("torrents/filePrio", {"hash": hs["deluge"], "id": str(idx), "priority": "0"}, {})
        with self.assertRaises(T.QbitError):
            w.write("torrents/filePrio", {"hash": hs["deluge"], "id": str(idx), "priority": "4"}, {})


class TagsAndUndo(_Live):
    def test_transmission_labels_and_the_others_refused(self):
        hs = self.scratch()
        self.wait(lambda r: r["transmission"][hs["transmission"]].get("tracker"), "Transmission to announce", 90)
        r = self.act("qbit-tag-tracker", hs["transmission"])
        self.assertTrue(r["ok"], r)
        t = self.rows()["transmission"][hs["transmission"]]
        self.assertEqual(t["tags"], "radarr, tracker")
        self.act("qbit-undo", r["batch"])
        self.assertEqual(self.rows()["transmission"][hs["transmission"]]["tags"], "radarr")
        for k in ("deluge", "rtorrent"):
            with self.assertRaises(T.Abort, msg=k):
                self.act("qbit-tag-tracker", hs[k])


class SeedWithoutLimitAndUndo(_Live):
    def test_transmission_and_deluge(self):
        hs = self.scratch(kinds=("transmission", "deluge"))
        H.Tr(self.c)("torrent-set", ids=[hs["transmission"]], seedRatioMode=1, seedRatioLimit=5.0, seedIdleMode=0)
        dg = H.Dg(self.c)
        dg.login()
        dg("core.set_torrent_options", [hs["deluge"]], {"stop_at_ratio": True, "stop_ratio": 5.0})
        for k in ("transmission", "deluge"):
            self.wait(lambda r, k=k: r[k][hs[k]]["ratio_limit"] == 5.0, f"{k}'s own ratio limit", 15)
            r = self.act("qbit-unlimit-seed", hs[k])
            self.assertTrue(r["ok"], r)
            self.wait(lambda r, k=k: r[k][hs[k]]["ratio_limit"] == -1, f"{k} without a limit", 15)
            with unittest.mock.patch.object(T, "arrs_remove_completed", lambda model, kinds=("qbit",): False):
                self.act("qbit-undo", r["batch"])
            self.wait(lambda r, k=k: r[k][hs[k]]["ratio_limit"] == 5.0, f"{k}'s limit back", 15)

    def test_rtorrent_refused(self):
        hs = self.scratch(kinds=("rtorrent",))
        with self.assertRaises(T.Abort):
            self.act("qbit-unlimit-seed", hs["rtorrent"])


class CategoryAndUndo(_Live):
    def test_deluge_and_rtorrent_labels(self):
        hs = self.scratch(kinds=("deluge", "rtorrent"))
        for k in ("deluge", "rtorrent"):
            snap = self.snap()
            self.assertEqual(T.torrent_category_block(snap["torrents"][hs[k]], snap, "sonarr"), "", k)
            tw = T.TorrentWriters(snap, T._ActJournal(self.jpath, "live"), 5, kinds=KINDS, category_ok=True)
            raw_before = self.rows()[k][hs[k]].get("category_raw")
            tw.write(k, "torrents/setCategory", {"hashes": hs[k], "category": "sonarr"}, {"hash": hs[k]})
            self.wait(lambda r, k=k: r[k][hs[k]]["category"] == "sonarr", f"{k}'s label", 15)
            with self.assertRaises(T.QbitError, msg=k):           # a label that doesn't exist is never created
                tw.write(k, "torrents/setCategory", {"hashes": hs[k], "category": "never-made-x"}, {})
            tw.write(k, "torrents/setCategory", {"hashes": hs[k], "category": "radarr"}, {"hash": hs[k]})
            self.wait(lambda r, k=k: r[k][hs[k]]["category"] == "radarr", f"{k}'s label back", 15)
            self.assertEqual(self.rows()[k][hs[k]].get("category_raw"), raw_before, k)


class LabelGoneUndo(_Live):
    def test_rtorrent_gets_its_old_label_back_when_nobody_has_it(self):
        h = self.scratch(kinds=("rtorrent",))["rtorrent"]
        for stored in ("only-me-%28x%29", "only me"):             # as ruTorrent stores a label, and as the arrs do
            H.Rt(self.c).p.d.custom1.set(h.upper(), stored)
            label = urllib.parse.unquote(stored)
            snap, batch = self.snap(), f"qb20261227120000{os.urandom(2).hex()}"
            tw = T.TorrentWriters(snap, T._ActJournal(self.jpath, "live"), 5, kinds=KINDS, category_ok=True)
            move = dict(T.qbit_summary(snap["torrents"][h]), do="qbit-category-move", batch=batch,
                        category_before=label, category_to="sonarr")
            if stored != label:
                move["category_before_raw"] = stored
            tw.write("rtorrent", "torrents/setCategory", {"hashes": h, "category": "sonarr"}, move)
            self.wait(lambda r: r["rtorrent"][h]["category"] == "sonarr", "the move", 15)
            self.assertNotIn(label, self.readers["rtorrent"].labels())        # gone with its last torrent
            with self.assertRaises(T.QbitError):                              # the usual gate still never makes one
                tw.write("rtorrent", "torrents/setCategory", {"hashes": h, "category": label}, {})
            got = {}
            T._qbit_undo(self.snap(), None, self.jpath, batch, False, lambda **k: got.update(k),
                         f"qb20261227120001{os.urandom(2).hex()}", kinds=KINDS)
            self.assertTrue(got["ok"], got)
            self.assertEqual(self.rows()["rtorrent"][h]["category_raw"], stored, got)


class RemoveUnregistered(_Live):
    def test_each_client(self):
        hs = self.scratch(announce=H.UNREG_URL)
        seen = {h: int(time.time()) - 3600 for h in hs.values()}
        T.write_json_atomic(T.state_path(self.m, T.QBIT_UNREG_SEEN), seen)
        self.wait(lambda r: all(T.qbit_unregistered(self.readers[k], hs[k]) for k in KINDS),
                  "each client to hear 'unregistered'", 90)
        payload = {k: os.path.join(H.DL, SCRATCH, self.added[k][1]["name"]) for k in KINDS}
        r = self.act("qbit-remove-unreg-files", ",".join(hs[k] for k in ("transmission", "deluge")),
                     preview=True)
        rows = {x["hash"]: x for x in r["preview"]["rows"]}
        for k in ("transmission", "deluge"):
            self.assertTrue(rows[hs[k]]["ok"], rows[hs[k]])
        self.act("qbit-remove-unreg-files", ",".join(hs[k] for k in ("transmission", "deluge")), understood=True)
        now = self.rows()
        for k in ("transmission", "deluge"):
            self.assertNotIn(hs[k], now[k], k)
            gone = not os.path.exists(payload[k])
            self.assertEqual(gone, rows[hs[k]]["delete_files"], (k, rows[hs[k]].get("why")))
        # rTorrent: the torrent only, quarantine being off; its files stay
        r = self.act("qbit-remove-unreg-files", hs["rtorrent"], preview=True)
        self.assertFalse(r["preview"]["rows"][0]["delete_files"])
        self.act("qbit-remove-unreg-files", hs["rtorrent"], understood=True)
        self.assertNotIn(hs["rtorrent"], self.rows()["rtorrent"])
        self.assertTrue(os.path.exists(payload["rtorrent"]))


class RTorrentGuards(_Live):
    def test_erase_refused_when_rutorrent_would_delete_the_data(self):
        hs = self.scratch(kinds=("rtorrent",))
        H.Rt(self.c).p.d.custom5.set(hs["rtorrent"].upper(), "1")      # ruTorrent's "delete data" (the harness)
        w = T.torrent_writer("rtorrent", self.readers["rtorrent"], T._ActJournal(self.jpath, "live"), 5)
        with self.assertRaises(T.QbitError) as e:
            w.write("torrents/delete", {"hashes": hs["rtorrent"], "deleteFiles": "false"}, {})
        self.assertIn("delete data", str(e.exception))
        self.assertIn(hs["rtorrent"], self.rows()["rtorrent"])
        H.Rt(self.c).p.d.custom5.set(hs["rtorrent"].upper(), "")
        self.assertEqual(T.rt_erase_refusal(self.readers["rtorrent"], hs["rtorrent"]), "")   # this ruTorrent's handlers

    def test_a_torrent_erased_mid_batch_leaves_the_rest_accounted(self):
        hs = [self.scratch(kinds=("rtorrent",))["rtorrent"] for _ in range(3)]
        H.Rt(self.c).p.d.erase(hs[1].upper())                          # by hand, mid-batch
        w = T.torrent_writer("rtorrent", self.readers["rtorrent"], T._ActJournal(self.jpath, "live"), 5,
                             pause_ok=True)
        sent, failed = T._mover_send(w, "torrents/stop", hs, "mover-pause", {}, "live")
        self.assertEqual((sent, failed), ([hs[0]], hs[1:]))
        self.wait(lambda r: str(r["rtorrent"][hs[0]]["state"]) in T.MOVER_PAUSE_STOPPED, "the first to stop", 15)
        self.assertNotIn(str(self.rows()["rtorrent"][hs[2]]["state"]), T.MOVER_PAUSE_STOPPED)
        sent, failed = T._mover_send(w, "torrents/start", [hs[0]], "mover-resume", {}, "live")
        self.assertEqual(sent, [hs[0]])


class SpacePause(_Live):
    def test_stop_and_start_each_client(self):
        self.m.c["qbit_writes"]["space_pause"] = {"enabled": True, "pause_below_gb": 10, "resume_above_gb": 20}
        hs = self.downloading()
        T.space_pause_run(self.m, True, free=(5.0, "/x"), readers=self.readers)
        held = T.space_pause_load(self.m)["paused"]
        self.assertEqual({h: held[h].get("client") for h in held}, {hs[k]: k for k in KINDS})
        self.wait(lambda r: all(str(r[k][hs[k]]["state"]) in T.SPACE_PAUSE_STOPPED for k in KINDS),
                  "the clients to show them stopped")
        T.space_pause_run(self.m, True, free=(25.0, "/x"), readers=self.readers)
        self.assertEqual(T.space_pause_load(self.m)["paused"], {})
        self.wait(lambda r: all(str(r[k][hs[k]]["state"]) not in T.SPACE_PAUSE_STOPPED for k in KINDS),
                  "the clients to show them started")


class OffShapeRefused(_Live):
    def test_nothing_off_shape_is_sent(self):
        hs = self.scratch()
        j = T._ActJournal(self.jpath, "live")
        for k, (op, p) in {"transmission": ("app/setPreferences", {"json": "{}"}),
                           "deluge": ("torrents/addTags", {"hashes": hs["deluge"], "tags": "x"}),
                           "rtorrent": ("torrents/delete", {"hashes": hs["rtorrent"], "deleteFiles": "true"})}.items():
            w = T.torrent_writer(k, self.readers[k], j, 5)
            with self.assertRaises(PermissionError, msg=k):
                w.write(op, p, {})
        self.assertTrue(T.tr_write_refusal("session-set", {"seedRatioLimit": 0}, 5))
        self.assertTrue(T.de_write_refusal("core.set_config", [{"stop_seed_ratio": 0}], 5))
        self.assertTrue(T.rt_write_refusal("execute.throw", ["", "true"]))
        with self.assertRaises(PermissionError):              # and the readers still refuse every write
            self.readers["transmission"].call("torrent-remove", ids=[hs["transmission"]])
        with self.assertRaises(PermissionError):
            self.readers["deluge"].call("core.remove_torrent", hs["deluge"], False)
        with self.assertRaises(PermissionError):
            self.readers["rtorrent"].call("d.erase", hs["rtorrent"].upper())
        self.assertFalse(os.path.exists(self.jpath))
        for k in KINDS:                                       # untouched
            self.assertIn(hs[k], self.rows()[k])

    def test_writes_off_sends_nothing(self):
        hs = self.scratch(kinds=("deluge",))
        self.m.c["deluge"]["writes"] = False
        self.m.c["transmission"]["writes"] = True
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", hs["deluge"])
        self.assertFalse(os.path.exists(self.jpath))


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
