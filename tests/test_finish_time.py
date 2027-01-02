"""When a torrent finished, read from each torrent client, and what waits on it: the noHL tag (qbit-signals) and
category moves (qbit-category). The field names were read from real clients (tests/live, 2026-12-27: Transmission
4.1.4 doneDate, Deluge 2.2.0 completed_time, rTorrent 0.16.28 d.timestamp.finished): the finish time once complete,
0 while a torrent downloads. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_dl_clients as DC  # noqa: E402
import test_dl_live_shapes as LS  # noqa: E402

HASH = "ab" * 20
NOW = 1_797_100_000
HOUR = 3600
DAY = 24 * HOUR


def transmission(done, added=NOW - 90 * DAY):
    row = {"hashString": HASH, "name": "Movie.2024", "status": 6, "percentDone": 1.0, "isPrivate": False,
           "downloadDir": "/dl/radarr", "uploadRatio": 0.1, "secondsSeeding": 60, "totalSize": 10, "leftUntilDone": 0,
           "addedDate": added, "labels": ["radarr"], "error": 0, "errorString": "", "metadataPercentComplete": 1.0,
           "trackerStats": []}
    if done is not None:
        row["doneDate"] = done

    def handler(req):
        want = json.loads(req.data)["arguments"].get("fields") or []
        return DC.FakeResp({"result": "success", "arguments": {"torrents": [{k: v for k, v in row.items() if k in want}]}})
    return T.TransmissionClient("http://tr:9091", opener=DC.FakeOpener(handler))


def deluge(done, added=NOW - 90 * DAY):
    row = {"hash": HASH, "name": "Movie.2024", "state": "Seeding", "progress": 100.0, "private": False,
           "save_path": "/dl/radarr", "download_location": "/dl/radarr", "ratio": 0.1, "seeding_time": 60,
           "total_size": 10, "total_wanted": 10, "total_remaining": 0, "time_added": added, "label": "radarr",
           "tracker_status": "Announce OK", "tracker_host": "t.example", "is_finished": True}
    if done is not None:
        row["completed_time"] = done

    def handler(req):
        b = json.loads(req.data)
        ans = {"id": b["id"], "error": None, "result": None}
        if b["method"] == "auth.login":
            return DC.FakeResp(dict(ans, result=True), {"Set-Cookie": "_session_id=s1; Path=/json"})
        if b["method"] == "web.connected":
            return DC.FakeResp(dict(ans, result=True))
        if b["method"] == "core.get_session_state":
            return DC.FakeResp(dict(ans, result=[HASH]))
        return DC.FakeResp(dict(ans, result={"connected": True, "stats": {}, "torrents": {
            HASH: {k: v for k, v in row.items() if k in b["params"][0]}}}))
    return T.DelugeClient("http://deluge:8112", password="pw", opener=DC.FakeOpener(handler))


def rtorrent(done, added=NOW - 90 * DAY):
    row = [HASH.upper(), "Movie.2024", 1, 1, 1, 10, 0, 100, "radarr", "/dl/radarr", "/dl/radarr/Movie.2024", 0, 0, "",
           0, 0, 0, added, 0, done or 0, 0, [["http://t.example/announce", 1, 1, 0]]]
    return LS.rtorrent([row], finished=done is not None)[0]


class QbRow:
    """qBittorrent's own row: completion_on is its field"""

    def __init__(self, done):
        self.row = {"hash": HASH, "name": "Movie.2024", "state": "stalledUP", "progress": 1, "category": "radarr",
                    "added_on": NOW - 90 * DAY, "completion_on": -1 if done is None else done, "tracker": "http://t.example/a"}

    def get(self, path, **kw):
        return [dict(self.row)]


CLIENTS = {"transmission": transmission, "deluge": deluge, "rtorrent": rtorrent, "qbit": QbRow}


def read(kind, done):
    """the one row as the snapshot holds it"""
    t = CLIENTS[kind](done).get("torrents/info")[0]
    return t if kind == "qbit" else dict(t, client_kind=kind, client_id=kind)


class TheFinishTimeIsRead(unittest.TestCase):
    def test_each_client(self):
        for kind in CLIENTS:
            with self.subTest(kind=kind):
                self.assertEqual(read(kind, NOW - 5)["completion_on"], NOW - 5)

    def test_unknown_is_never_a_time(self):
        for kind in CLIENTS:
            for done in (None, 0, -1):
                with self.subTest(kind=kind, done=done):
                    self.assertIsNone(T.hours_since_finished(read(kind, done), NOW))
        self.assertIsNone(T.hours_since_finished({"completion_on": 4294967295}, NOW))      # qBittorrent's old "never"
        self.assertIsNone(T.hours_since_finished({"completion_on": "soon"}, NOW))
        self.assertIsNone(T.hours_since_finished(None, NOW))
        self.assertAlmostEqual(T.hours_since_finished({"completion_on": NOW - 2 * HOUR}, NOW), 2)

    def test_an_old_rtorrent_without_the_getter_still_reads(self):
        cl, calls = LS.rtorrent(finished=False, is_meta=False)
        rows = cl.get("torrents/info")
        self.assertEqual(len(rows), len(LS.RT_ROWS))
        self.assertEqual({r["completion_on"] for r in rows}, {None})
        self.assertEqual({r["added_on"] for r in rows}, {1797019572})
        self.assertEqual(len(calls), 5)
        cl, calls = LS.rtorrent(finished=False, is_meta=False, nested=False)
        self.assertEqual(len(cl.get("torrents/info")), len(LS.RT_ROWS))
        self.assertEqual(len(calls), 6)


class NoHardlinkWaits(unittest.TestCase):
    """Transmission's rows had no finish time, so the wait counted from when a torrent was added: one that took two
    days to download was tagged "no hardlink" the minute it finished, before the app could import it"""

    def scan(self, kind, done, **conf):
        t = read(kind, done)
        sconf = T.signals_conf({"qbit_writes": {"signals": dict({"dead_tag": "", "tracker_error_tag": ""}, **conf)}})
        with mock.patch.object(T, "_xseed_state", lambda s: {}), mock.patch.object(T, "_outside_link", lambda h, st: False):
            return T.qbit_signals_scan({"ok": True, "torrents": {HASH: t}, "clients": {}}, None, sconf, {}, NOW,
                                       kinds=(kind,))

    def test_the_wait_counts_from_the_finish(self):
        for kind in ("transmission", "qbit"):              # the two with tags
            for hours, tagged in ((0, []), (23, []), (25, ["nohl"])):
                with self.subTest(kind=kind, hours=hours):
                    rows, notes = self.scan(kind, NOW - hours * HOUR)
                    self.assertEqual([r["signal"] for r in rows], tagged)
                    self.assertEqual(notes, [])

    def test_unknown_is_not_tagged_and_says_why(self):
        for kind in ("transmission", "qbit"):
            with self.subTest(kind=kind):
                rows, notes = self.scan(kind, None)
                self.assertEqual(rows, [])
                self.assertEqual(len(notes), 1)
                self.assertIn("1 finished torrent not checked for a hardlink: when it finished is unknown", notes[0])
                self.assertIn("nohl_min_hours 0", notes[0])
                self.assertEqual([r["signal"] for r in self.scan(kind, None, nohl_min_hours=0)[0]], ["nohl"])


class CategoryMovesWait(unittest.TestCase):
    """with the default wait of an hour no torrent of Deluge or rTorrent was ever moved: their finish time wasn't read"""

    def plan(self, kind, done, **conf):
        t = read(kind, done)
        c = T.category_moves_conf({"qbit_writes": {"category_moves": dict(
            {"enabled": True, "rules": [{"from": "radarr", "to": "radarr-seeding"}]}, **conf)}})
        off = {"apply_move_completed": False, "move_completed": False, "apply_queue": False}
        labels = mock.Mock(labels=lambda: ["radarr", "radarr-seeding"], label_options=lambda x: off)
        snap = {"ok": True, "torrents": {HASH: t}, "clients": {kind: labels}}
        with mock.patch.object(T, "shared_payload_reason", lambda t, s: ""), \
                mock.patch.object(T, "category_move_block", lambda t, s, to: ""):
            return T.category_moves_plan(snap, c, set(), {"radarr-seeding": {}}, NOW,
                                         labels={kind: ["radarr", "radarr-seeding"]}, kinds=(kind,))[0]

    def test_default_settings(self):
        for kind in ("qbit", "deluge", "rtorrent"):
            for hours, ok in ((0, False), (0.9, False), (1.1, True), (23, True), (25, True)):
                with self.subTest(kind=kind, hours=hours):
                    r = self.plan(kind, NOW - hours * HOUR)
                    self.assertEqual((r["ok"], r["why"]), (ok, "" if ok else "finished less than 1 h ago"))

    def test_a_longer_wait(self):
        for kind in ("qbit", "deluge", "rtorrent"):
            self.assertFalse(self.plan(kind, NOW - 23 * HOUR, min_hours=24)["ok"])
            self.assertTrue(self.plan(kind, NOW - 25 * HOUR, min_hours=24)["ok"])

    def test_unknown_stays_and_says_so(self):
        for kind in ("qbit", "deluge", "rtorrent"):
            with self.subTest(kind=kind):
                r = self.plan(kind, None)
                self.assertFalse(r["ok"])
                self.assertIn("when it finished is unknown", r["why"])
                self.assertIn("min_hours is 1; 0 moves without that wait", r["why"])
                self.assertTrue(self.plan(kind, None, min_hours=0)["ok"])

    def test_transmission_has_no_categories(self):
        r = self.plan("transmission", NOW - 25 * HOUR)
        self.assertFalse(r["ok"])
        self.assertNotIn("finished", r["why"])


if __name__ == "__main__":
    unittest.main()
