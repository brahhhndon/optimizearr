"""The torrent readers against answers captured from live clients (tests/live, 2026-12-11: Transmission 4.1.4,
Deluge 2.2.0 with libtorrent 2.0.13, rTorrent 0.16.28, qBittorrent 5.3.1), trimmed to the fields the readers ask
for. The torrents are the live harness's own made-up ones. Each test is a bug the live run found in a reader that
had been tested against hand-written fakes only. Offline.
Run: python3 -m unittest discover -s tests -v"""
import http.server, json, os, socket, sys, tempfile, threading, types, unittest, xmlrpc.client
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "live"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_dl_clients as DC  # noqa: E402
import test_qbit_queue as P2  # noqa: E402
import harness as LH  # noqa: E402   tests/live/harness.py (its helpers only; nothing here starts a container)

H_SINGLE, H_MULTI = "7150a9c3ae4cb4ab6dbbfbf24baadfad23913fd2", "8f7ba7b075ca626c4749bf845184164eb5958a8e"
H_DEAD, H_UNREG = "a8db5d053ba945cf94818a91a512f4198561366e", "14b034fb034bd71f7d1c84985c3c0190910f00b7"
H_MISSING = "9a936961c5f00d95843b7b489a645bf817a187f2"


# ================================================================= Deluge 2.2.0
def deluge(answers):
    """a Deluge web UI answering from answers {method: result}; a method it doesn't list is "Unknown method", as
    the live web UI says"""
    calls = []

    def handler(req):
        b = json.loads(req.data)
        calls.append(b["method"])
        ans = {"id": b["id"], "error": None, "result": None}
        if b["method"] == "auth.login":
            return DC.FakeResp(dict(ans, result=True), {"Set-Cookie": "_session_id=s1; Path=/json"})
        if b["method"] not in answers:
            return DC.FakeResp(dict(ans, error={"message": "Unknown method", "code": 2}))
        return DC.FakeResp(dict(ans, result=answers[b["method"]]))
    return T.DelugeClient("http://deluge:8112", password="pw", opener=DC.FakeOpener(handler)), calls


class Deluge22(unittest.TestCase):
    def test_version_is_daemon_get_version(self):
        """daemon.info is Deluge 1.3's; 2.2.0 answers "Unknown method", which failed every Deluge snapshot (and so
        queue-clean, queue-review and torrent-audit) before a torrent was read"""
        cl, calls = deluge({"web.connected": True, "daemon.get_version": "2.2.0"})
        self.assertEqual(cl.get("app/version"), "2.2.0")
        self.assertNotIn("daemon.info", calls)

    def test_deluge_13_still_answers(self):
        cl, calls = deluge({"web.connected": True, "daemon.info": "1.3.15"})
        self.assertEqual(cl.get("app/version"), "1.3.15")
        self.assertEqual(calls[-2:], ["daemon.get_version", "daemon.info"])

    def test_snapshot_reads(self):
        row = {"seeding_time": 220, "download_payload_rate": 0, "hash": H_DEAD, "is_finished": True, "message": "OK",
               "num_seeds": 0, "progress": 100.0, "save_path": "/downloads/torrents/radarr",
               "download_location": "/downloads/torrents/radarr", "state": "Seeding", "time_added": 1797019572,
               "total_wanted": 120000, "total_remaining": 0, "tracker_host": "127.0.0.1",
               "tracker_status": "Error: Connection refused", "upload_payload_rate": 0, "private": False,
               "total_size": 120000, "ratio": 0.0, "name": "Live.Dead.2018.720p.WEB-DL.x264-LIVE.mkv",
               "time_since_transfer": -1, "label": "radarr"}
        cl, _ = deluge({"web.connected": True, "daemon.get_version": "2.2.0",
                        "web.update_ui": {"connected": True, "torrents": {H_DEAD: row}, "stats": {}},
                        "core.get_session_state": [H_DEAD]})
        snap = T.qbit_snapshot(DC.model(deluge={"url": "http://deluge:8112"}), {}, readers={"deluge": cl})
        self.assertTrue(snap["ok"], snap["why"])
        self.assertEqual(snap["version"], "2.2.0")
        t = snap["torrents"][H_DEAD]
        self.assertEqual((t["state"], t["tracker"], t["category"], t["last_activity"]),
                         ("stalledUP", "", "radarr", None))

    def test_announce_sent_is_not_a_working_tracker(self):
        """2.2.0 says "Announce Sent" between a dead tracker's "Error: Connection refused" answers: that is
        qBittorrent's 3 (updating), not 2 (working)"""
        cl, _ = deluge({"web.connected": True,
                        "core.get_torrent_status": {"tracker_status": "Announce Sent", "tracker_host": "127.0.0.1"}})
        self.assertEqual(cl.get("torrents/trackers", hash=H_DEAD), [{"url": "127.0.0.1", "status": 3,
                                                                      "msg": "Announce Sent"}])
        cl, _ = deluge({"web.connected": True, "core.get_torrent_status": {
            "tracker_status": "Error: skipping tracker announce (unreachable)", "tracker_host": "tracker"}})
        self.assertEqual(cl.get("torrents/trackers", hash=H_UNREG)[0]["status"], T.QB_TRACKER_UNREACHABLE)
        cl, _ = deluge({"web.connected": True, "core.get_torrent_status": {
            "tracker_status": "Error: Unregistered torrent", "tracker_host": "tracker"}})
        self.assertEqual(T.qbit_unregistered(cl, H_UNREG), "Unregistered torrent")

    def test_unreachable_is_never_the_tracker_error_signal(self):
        """Deluge keeps only libtorrent's latest message, often "skipping tracker announce (unreachable)" for an
        unregistered torrent or a short outage; qBittorrent 5 says the same with its 6 (unreachable), which the
        signals job never tags. Deluge's was a 4: a "tracker error" tag"""
        cl, _ = deluge({"web.connected": True, "core.get_torrent_status": {
            "tracker_status": "Error: skipping tracker announce (unreachable)", "tracker_host": "tracker"}})
        self.assertEqual(cl.get("torrents/trackers", hash=H_UNREG),
                         [{"url": "tracker", "status": 6, "msg": "skipping tracker announce (unreachable)"}])
        self.assertEqual(T.qbit_tracker_state(cl, H_UNREG), ("", "", ""))
        cl, _ = deluge({"web.connected": True, "core.get_torrent_status": {
            "tracker_status": "Error: Connection refused", "tracker_host": "tracker"}})
        self.assertEqual(T.qbit_tracker_state(cl, H_UNREG), ("error", "tracker", "Connection refused"))


def deluge_daemon(state):
    """a Deluge web UI whose daemon comes and goes: state["daemon"]; a daemon.*, core.* or label.* call while it
    is gone hangs until the timeout, as the live 2.2.0 web UI does (web.update_ui answers connected: False)"""
    calls = []

    def handler(req):
        b = json.loads(req.data)
        m = b["method"]
        calls.append(m)
        ans = {"id": b["id"], "error": None, "result": None}
        if m == "auth.login":
            return DC.FakeResp(dict(ans, result=True), {"Set-Cookie": "_session_id=s1; Path=/json"})
        if m == "web.connected":
            return DC.FakeResp(dict(ans, result=state["daemon"]))
        if m == "web.update_ui":
            return DC.FakeResp(dict(ans, result={"connected": state["daemon"], "stats": {},
                                                 "torrents": {} if state["daemon"] else None}))
        if not state["daemon"]:
            raise socket.timeout("timed out")
        return DC.FakeResp(dict(ans, result={"daemon.get_version": "2.2.0", "label.get_labels": ["radarr"],
                                             "core.get_session_state": []}.get(m)))
    return T.DelugeClient("http://deluge:8112", password="pw", opener=DC.FakeOpener(handler)), calls


class DelugeJustStarted(unittest.TestCase):
    """1.3.2 (opt-150): a live 2.1.1 says for about a second after its start that it is connected and has no torrent"""
    def rows(self, lists, states):
        """torrents() over what the web UI lists and what its daemon says, one answer a read (None: "Unknown method")"""
        lists, states, calls = list(lists), list(states), []

        def handler(req):
            b = json.loads(req.data)
            calls.append(b["method"])
            ans = {"id": b["id"], "error": None, "result": True}
            if b["method"] == "auth.login":
                return DC.FakeResp(ans, {"Set-Cookie": "_session_id=s1; Path=/json"})
            if b["method"] == "web.update_ui":
                ans["result"] = {"connected": True, "stats": {}, "torrents": {h: {"hash": h, "name": h} for h in lists.pop(0)}}
            elif b["method"] == "core.get_session_state":
                ans["result"] = states.pop(0)
                if ans["result"] is None:
                    ans["error"] = {"message": "Unknown method", "code": 2}
            return DC.FakeResp(ans)
        cl = T.DelugeClient("http://deluge:8112", password="pw", opener=DC.FakeOpener(handler))
        cl.LIST_AGAIN = 0
        return cl, calls

    def test_a_list_that_lacks_a_torrent_of_the_daemon_is_not_a_list(self):
        for case, states in (("the daemon isn't ready either", [None] * 2), ("it has them all", [[H_DEAD, H_UNREG]] * 2)):
            for listed in ([], [H_DEAD]):
                with self.subTest(case, listed=listed):
                    cl, _ = self.rows([listed] * 2, states)
                    with self.assertRaisesRegex(T.TorrentClientError, "has just started"):
                        cl.torrents()

    def test_a_snapshot_then_says_it_was_not_read(self):
        cl, _ = self.rows([[]] * 2, [[H_DEAD]] * 2)
        cl.version = lambda: "2.1.1"
        m = types.SimpleNamespace(c={"deluge": {"url": "http://deluge:8112"}, "instances": {}})
        with mock.patch.object(T, "dl_client", lambda *a: (cl, "")), mock.patch.object(T, "arr_qb_clients", lambda *a, **k: {}):
            snap = T.qbit_snapshot(m, {})
        self.assertEqual((snap["ok"], snap["torrents"]), (False, {}))
        self.assertIn("has just started", snap["why"])

    def test_a_whole_list_and_an_empty_deluge_are_read(self):
        for listed, states in (([H_DEAD], [[H_DEAD.upper()]]), ([], [[]]), ([H_DEAD, H_UNREG], [[H_DEAD]])):
            cl, calls = self.rows([listed], states)
            self.assertEqual([r["hash"] for r in cl.torrents()], listed)
            self.assertEqual(calls.count("core.get_session_state"), 1)

    def test_both_are_read_once_more(self):
        """one added between the two reads, and a web UI that is whole a moment later"""
        for first, states in (([H_DEAD], [[H_DEAD, H_UNREG]] * 2), ([], [None, [H_DEAD, H_UNREG]])):
            cl, _ = self.rows([first, [H_DEAD, H_UNREG]], states)
            self.assertEqual(len(cl.torrents()), 2)


class DelugeDaemonLost(unittest.TestCase):
    def test_update_ui_without_its_daemon(self):
        """web.update_ui answers {"connected": False, "torrents": None} then: the "lost its daemon" check came
        after the torrent-list check and never ran ("did not return a torrent list")"""
        st = {"daemon": True}
        cl, _ = deluge_daemon(st)
        self.assertEqual(cl.get("torrents/info"), [])
        st["daemon"] = False
        with self.assertRaisesRegex(T.TorrentClientError, "lost its daemon"):
            cl.get("torrents/info")

    def test_a_daemon_call_that_times_out_names_the_cause(self):
        """a daemon call hung for the whole timeout, then said only "not reachable: timed out"; every later one did
        the same, and labels() quietly said None (plugin off)"""
        st = {"daemon": True}
        cl, calls = deluge_daemon(st)
        self.assertEqual(cl.version(), "2.2.0")
        st["daemon"] = False
        with self.assertRaisesRegex(T.TorrentClientError, "lost its daemon"):
            cl.version()
        del calls[:]
        with self.assertRaisesRegex(T.TorrentClientError, "lost its daemon"):
            cl.labels()
        self.assertEqual(calls, ["web.connected"])          # at once: no second timeout
        st["daemon"] = True
        self.assertEqual(cl.labels(), ["radarr"])
        self.assertFalse(cl._daemon_lost)

    def test_a_fresh_client_says_so_on_every_call(self):
        """its first call said "not connected to a daemon", but the cookie was already set, so the second said
        "did not return a torrent list" """
        cl, calls = deluge_daemon({"daemon": False})
        for _ in (0, 1):
            with self.assertRaisesRegex(T.TorrentClientError, "not connected to a daemon"):
                cl.get("torrents/info")
        self.assertEqual(calls.count("auth.login"), 2)
        self.assertNotIn("web.update_ui", calls)


# ================================================================= rTorrent 0.16.28
RT_TRACKERS = T.RTorrentClient.D_TRACKERS
RT_ROWS = [
    ["8F7BA7B075CA626C4749BF845184164EB5958A8E", "Live.Show.S01.1080p.WEB-DL.x265-LIVE", 1, 1, 1, 450700, 0, 0,
     "sonarr", "/downloads/torrents/sonarr/Live.Show.S01.1080p.WEB-DL.x265-LIVE",
     "/downloads/torrents/sonarr/Live.Show.S01.1080p.WEB-DL.x265-LIVE", 1, 0, "", 0, 0, 0, 1797019572, 0, 1797019572, 0,
     [["http://tracker:6969/announce", 1, 3, 0]]],
    ["A8DB5D053BA945CF94818A91A512F4198561366E", "Live.Dead.2018.720p.WEB-DL.x264-LIVE.mkv", 1, 1, 1, 120000, 0, 0,
     "radarr", "/downloads/torrents/radarr", "/downloads/torrents/radarr/Live.Dead.2018.720p.WEB-DL.x264-LIVE.mkv", 0,
     0, "Tracker: [v4 : Could not connect to server]", 0, 0, 0, 1797019572, 0, 1797019572, 0, [["http://127.0.0.1:1/announce", 1, 0, 8]]],
    ["14B034FB034BD71F7D1C84985C3C0190910F00B7", "Live.Unreg.2017.1080p.WEB-DL.x265-LIVE.mkv", 1, 1, 1, 130000, 0, 0,
     "radarr", "/downloads/torrents/radarr", "/downloads/torrents/radarr/Live.Unreg.2017.1080p.WEB-DL.x265-LIVE.mkv", 0,
     1, 'Tracker: [v4 : Failure reason "Unregistered torrent"]', 0, 0, 0, 1797019572, 0, 1797019572, 0,
     [["http://tracker:6969/unreg/announce", 1, 0, 8]]],
    # its file deleted under it: stopped and started again ...
    ["9A936961C5F00D95843B7B489A645BF817A187F2", "Live.Missing.2016.1080p.WEB-DL.x265-LIVE.mkv", 1, 0, 0, 140000,
     140000, 0, "sonarr", "/downloads/torrents/sonarr",
     "/downloads/torrents/sonarr/Live.Missing.2016.1080p.WEB-DL.x265-LIVE.mkv", 0, 1,
     "Could not resume download: Could not open file: No such file or directory", 0, 0, 0, 1797019572, 0, 1797019572, 0,
     [["http://127.0.0.1:1/announce", 1, 0, 6]]],
]
# a magnet still fetching its metadata (rTorrent's meta download: d.is_meta 1, named "<HASH>.meta", 1 byte)
H_MAGNET = "5d3b5e0c6f4b1a2e9c8d7f6a5b4c3d2e1f0a9b8c"
RT_MAGNET = [H_MAGNET.upper(), H_MAGNET.upper() + ".meta", 1, 1, 0, 1, 1, 0, "radarr", "/downloads/torrents/radarr",
             "/downloads/torrents/radarr/" + H_MAGNET.upper() + ".meta", 0, 0, "", 0, 0, 0, 1797019572, 0, 0, 1,
             [["http://tracker:6969/announce", 1, 0, 0]]]
# ... or closed and opened: the hash check fails
RT_HASH_FAILED = RT_ROWS[3][:13] + ["Download registered as completed, but hash check returned unfinished chunks."] + \
    RT_ROWS[3][14:]


def rtorrent(rows=RT_ROWS, nested=True, is_meta=True, finished=True):
    calls = []

    def answer(method, params):
        if method == "d.multicall2":
            if "d.is_meta=" in params and not is_meta:
                raise xmlrpc.client.Fault(-506, 'Method "d.is_meta" not defined')
            if "d.timestamp.finished=" in params and not finished:
                raise xmlrpc.client.Fault(-506, 'Method "d.timestamp.finished" not defined')
            out = [list(r) for r in rows]
            if "d.is_meta=" not in params:
                out = [r[:-2] + r[-1:] for r in out]
            if "d.timestamp.finished=" not in params:
                out = [r[:-2] + r[-1:] for r in out]
            if RT_TRACKERS in params:
                if not nested:
                    raise xmlrpc.client.Fault(-500, 'Command "t.multicall" does not exist.')
                return out
            return [r[:-1] for r in out]
        if method == "t.multicall":
            return next(r[-1] for r in rows if r[0] == params[0])
        if method == "f.multicall":
            if params[0] == H_MAGNET.upper():
                return [[H_MAGNET.upper() + ".meta", 1, 1]]
            return [["Live.Show.S01E01.1080p.WEB-DL.x265-LIVE.mkv", 200000, 1], ["Sample/live.show.sample.mkv", 40000, 1]]
        return "0.16.28"

    def handler(req):
        params, method = xmlrpc.client.loads(req.data)
        calls.append(method)
        try:
            body = xmlrpc.client.dumps((answer(method, params),), methodresponse=True)
        except xmlrpc.client.Fault as f:
            body = xmlrpc.client.dumps(f, methodresponse=True)
        return DC.FakeResp(body.encode())
    return T.RTorrentClient("http://rt/RPC2", opener=DC.FakeOpener(handler)), calls


class RTorrent016(unittest.TestCase):
    def test_the_working_tracker_is_named(self):
        """the row's tracker was "(no tracker message)" whenever d.message was empty: no host, so
        queue_clean.ignore.trackers never matched an rTorrent torrent and torrent-audit showed no tracker"""
        cl, _ = rtorrent()
        rows = {r["hash"]: r for r in cl.get("torrents/info")}
        self.assertEqual(rows[H_MULTI]["tracker"], "http://tracker:6969/announce")
        self.assertEqual(T._tracker_host(rows[H_MULTI]["tracker"]), "tracker")
        self.assertEqual((rows[H_DEAD]["tracker"], rows[H_UNREG]["tracker"]), ("", ""))
        cfg = {"ignore": {"trackers": ["tracker"]}}
        self.assertIn("ignored: tracker tracker", T.queue_ignored(rows[H_MULTI], cfg))

    def test_a_missing_payload_is_missing_files(self):
        """a payload deleted under it was "pausedDL" (or "stalledDL"); qBittorrent and Transmission say
        missingFiles, which queue-clean reads as the client having lost the files"""
        cl, _ = rtorrent()
        self.assertEqual({r["hash"]: r["state"] for r in cl.get("torrents/info")}[H_MISSING], "missingFiles")
        cl, _ = rtorrent(RT_ROWS[:3] + [RT_HASH_FAILED])
        self.assertEqual({r["hash"]: r["state"] for r in cl.get("torrents/info")}[H_MISSING], "missingFiles")
        # rTorrent's own error is no tracker's message
        self.assertEqual(cl.get("torrents/trackers", hash=H_MISSING),
                         [{"url": "http://127.0.0.1:1/announce", "status": 4, "msg": ""}])

    def test_unregistered_and_dead_trackers(self):
        cl, _ = rtorrent()
        cl.get("torrents/info")
        self.assertIn("Unregistered torrent", T.qbit_unregistered(cl, H_UNREG))
        self.assertEqual(T.qbit_unregistered(cl, H_DEAD), "")
        self.assertEqual(cl.get("torrents/trackers", hash=H_MULTI), [{"url": "http://tracker:6969/announce",
                                                                       "status": 2, "msg": ""}])

    def test_without_nested_multicall_it_still_reads(self):
        cl, calls = rtorrent(nested=False)
        rows = {r["hash"]: r for r in cl.get("torrents/info")}
        self.assertEqual(calls, ["d.multicall2", "d.multicall2"])
        self.assertEqual(rows[H_MULTI]["tracker"], "(no tracker message)")
        self.assertEqual(rows[H_DEAD]["tracker"], "")

    def test_file_names_start_with_the_torrent_folder(self):
        """rTorrent's f.path is inside a multi-file torrent's folder; qBittorrent's names start with it"""
        cl, calls = rtorrent()
        self.assertEqual([f["name"] for f in cl.get("torrents/files", hash=H_MULTI)],
                         ["Live.Show.S01.1080p.WEB-DL.x265-LIVE/Live.Show.S01E01.1080p.WEB-DL.x265-LIVE.mkv",
                          "Live.Show.S01.1080p.WEB-DL.x265-LIVE/Sample/live.show.sample.mkv"])
        self.assertEqual(calls, ["d.multicall2", "f.multicall"])        # it learns which torrents are multi-file

    def test_a_magnet_without_metadata(self):
        """the row read "has metadata", "public" and stalledDL, size 1, its one file "<HASH>.meta": the public
        strike rules matched it, metadata_stuck never fired and the content blocker saw a junk file"""
        for is_meta in (True, False):             # without d.is_meta (before 0.9.7) the name says it
            with self.subTest(is_meta=is_meta):
                cl, calls = rtorrent(RT_ROWS + [RT_MAGNET], is_meta=is_meta)
                rows = {r["hash"]: r for r in cl.get("torrents/info")}
                r = rows[H_MAGNET]
                self.assertEqual((r["state"], r["private"], r["has_metadata"], r["size"], r["progress"]),
                                 ("metaDL", None, False, 0, 0))
                self.assertEqual(cl.get("torrents/files", hash=H_MAGNET), [])
                self.assertNotIn("f.multicall", calls)
                self.assertEqual((rows[H_MULTI]["state"], rows[H_MULTI]["has_metadata"]), ("stalledUP", True))
                self.assertEqual(len(calls), 1 if is_meta else 3)

    def test_trackers_on_a_fresh_client(self):
        """d.message (an unregistered tracker's answer) came only from an earlier torrents(): before one, the
        unregistered torrent read as a plain tracker error"""
        cl, calls = rtorrent()
        self.assertEqual(T.qbit_tracker_state(cl, H_UNREG)[0], "unreg")
        self.assertEqual(calls, ["d.multicall2", "t.multicall"])
        del calls[:]
        self.assertEqual(T.qbit_tracker_state(cl, H_UNREG)[0], "unreg")
        self.assertEqual(calls, ["t.multicall"])                    # the list once, not on every read

    def test_the_tracker_getter_is_one_fixed_string(self):
        cl, _ = rtorrent()
        for bad in ("t.multicall=,t.url=,d.erase=", "t.multicall=,t.url=", RT_TRACKERS + ",execute.throw=rm"):
            with self.assertRaises(PermissionError):
                cl.call("d.multicall2", "", "main", "d.hash=", bad)


# ================================================================= Transmission 4.1.4
TR = [{"activityDate": 0, "addedDate": 1797019569, "downloadDir": "/downloads/torrents/sonarr", "error": 3,
       "errorString": "No data found! Ensure your drives are connected or use \"Set Location\". To re-download, use "
                      "\"Verify Local Data\" and start the torrent afterwards.",
       "hashString": H_MISSING, "isPrivate": True, "labels": ["sonarr"], "leftUntilDone": 0,
       "metadataPercentComplete": 1.0, "name": "Live.Missing.2016.1080p.WEB-DL.x265-LIVE.mkv", "peersSendingToUs": 0,
       "percentDone": 1.0, "rateDownload": 0, "rateUpload": 0, "secondsSeeding": 199, "status": 0, "totalSize": 140000,
       "trackerStats": [{"announce": "http://127.0.0.1:1/announce", "hasAnnounced": True, "host": "127.0.0.1:1",
                         "lastAnnounceResult": "Could not connect to tracker", "lastAnnounceSucceeded": False}],
       "uploadRatio": 0.0},
      {"activityDate": 0, "addedDate": 1797019569, "downloadDir": "/downloads/torrents/radarr", "error": 2,
       "errorString": "Unregistered torrent", "hashString": H_UNREG, "isPrivate": True, "labels": ["radarr"],
       "leftUntilDone": 0, "metadataPercentComplete": 1.0, "name": "Live.Unreg.2017.1080p.WEB-DL.x265-LIVE.mkv",
       "peersSendingToUs": 0, "percentDone": 1.0, "rateDownload": 0, "rateUpload": 0, "secondsSeeding": 665,
       "status": 6, "totalSize": 130000,
       "trackerStats": [{"announce": "http://tracker:6969/unreg/announce", "hasAnnounced": True, "host": "tracker:6969",
                         "lastAnnounceResult": "Unregistered torrent", "lastAnnounceSucceeded": False}],
       "uploadRatio": 0.0}]


class Transmission414(unittest.TestCase):
    """no bug here: the live answers pin what the reader already got right"""

    def client(self):
        def handler(req):
            b = json.loads(req.data)
            ids = b["arguments"].get("ids")
            return DC.FakeResp({"result": "success", "arguments": {
                "torrents": [t for t in TR if ids is None or t["hashString"] in ids]}})
        return T.TransmissionClient("http://tr:9091", opener=DC.FakeOpener(handler))

    def test_the_url_may_end_in_its_rpc_base_or_web_ui(self):
        """http://host:9091/transmission (the arrs' URL base) and the web UI's /transmission/web/ got a bare HTTP 404
        or 405"""
        for url in ("http://tr:9091", "http://tr:9091/", "http://tr:9091/transmission", "http://tr:9091/transmission/",
                    "http://tr:9091/transmission/web", "http://tr:9091/transmission/web/",
                    "http://tr:9091/transmission/rpc"):
            with self.subTest(url=url):
                self.assertEqual(T.TransmissionClient(url).rpc, "http://tr:9091/transmission/rpc")
        self.assertEqual(T.TransmissionClient("https://h/torrents/transmission/web/").rpc,
                         "https://h/torrents/transmission/rpc")
        self.assertEqual(T.TransmissionClient("http://h/my/rpc").rpc, "http://h/my/rpc")

    def test_rows_and_trackers(self):
        cl = self.client()
        rows = {r["hash"]: r for r in cl.get("torrents/info")}
        self.assertEqual((rows[H_MISSING]["state"], rows[H_MISSING]["category"]), ("missingFiles", "sonarr"))
        self.assertEqual((rows[H_UNREG]["state"], rows[H_UNREG]["tracker"], rows[H_UNREG]["last_activity"]),
                         ("stalledUP", "", None))
        self.assertEqual(T.qbit_unregistered(cl, H_UNREG), "Unregistered torrent")
        self.assertEqual(T.qbit_unregistered(cl, H_MISSING), "")


# ================================================================= a login in a client url
class UrlLogin(unittest.TestCase):
    def test_never_sent_and_never_shown(self):
        """http://user:pass@host was taken for a host name: "not reachable", and a password holding a / came out in
        the error ("nonnumeric port: 'se'")"""
        for url in ("http://u:se/cr@et99@tr:9091", "http://u:secretpw99@tr:9091/transmission/"):
            for C in (T.TransmissionClient, T.DelugeClient, T.RTorrentClient, T.NzbgetClient):
                with self.subTest(url=url, cls=C.__name__):
                    fo = DC.FakeOpener(lambda req: self.fail("sent"))
                    cl = C(url, opener=fo)
                    with self.assertRaisesRegex(T.TorrentClientError, "url holds a login") as e:
                        cl.version() if C is not T.NzbgetClient else cl.call("version")
                    self.assertEqual(fo.reqs, [])
                    self.assertNotIn("se/cr", str(e.exception) + cl.url)
                    self.assertNotIn("secretpw99", str(e.exception) + cl.url)
        self.assertEqual(T.redact("Transmission http://u:se/cr@et99@tr:9091/x and http://u:p@h"),
                         "Transmission http://[redacted]@tr:9091/x and http://[redacted]@h")
        self.assertEqual(T.redact("http://tr:9091/transmission/rpc"), "http://tr:9091/transmission/rpc")


# ================================================================= the live harness's own helpers
class LiveHarness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        st = os.path.join(self.tmp.name, "a", ".state")
        p = mock.patch.multiple(LH, STATE=st, ENV_FILE=os.path.join(st, "env"))
        p.start()
        self.addCleanup(p.stop)

    def test_no_new_passwords_outside_up(self):
        """status and the tests made a fresh env (new passwords) in a clone without one: every client then
        answered 401, with no hint why"""
        with self.assertRaisesRegex(SystemExit, "harness.py up"):
            LH.creds()
        self.assertFalse(os.path.exists(LH.ENV_FILE))
        self.assertIn("LIVE_RT_PASS", LH.creds(create=True))
        self.assertIn("LIVE_RT_PASS", LH.creds())

    def test_another_clones_harness_is_named(self):
        other = os.path.join(self.tmp.name, "b")
        os.makedirs(os.path.join(other, ".state"))
        with mock.patch.object(LH, "running_from", return_value={other}):
            with self.assertRaisesRegex(SystemExit, "another clone: " + other):
                LH.check_owner()
            os.makedirs(os.path.dirname(LH.STATE))
            os.symlink(os.path.join(other, ".state"), LH.STATE)       # its state shared here: fine
            LH.check_owner()
        with mock.patch.object(LH, "running_from", return_value=set()):
            LH.check_owner()

    def test_rtorrent_password_not_in_errors(self):
        """the harness's ServerProxy url held user:password@, so a ProtocolError (a 413) printed the password"""
        seen = []

        class H413(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(self.headers.get("Authorization"))
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(413)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H413)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with mock.patch.dict(LH.URLS, rtorrent=f"http://127.0.0.1:{srv.server_port}/RPC2"):
            rt = LH.Rt({"LIVE_RT_USER": "livetest", "LIVE_RT_PASS": "pw-Secret-0123456789"}).p
            with self.assertRaises(xmlrpc.client.ProtocolError) as e:
                rt.system.client_version()
        self.assertNotIn("pw-Secret", repr(e.exception) + str(e.exception) + e.exception.url)
        self.assertEqual(seen, ["Basic bGl2ZXRlc3Q6cHctU2VjcmV0LTAxMjM0NTY3ODk="])


# ================================================================= qBittorrent 5.3.1
class Qbit53(unittest.TestCase):
    def test_tracker_error_status_5_counts(self):
        """qBittorrent 5 reports a tracker's error answer as status 5 (and unreachable as 6), not 4: an
        unregistered torrent was never found on it (torrent-audit, Remove unregistered, the signal tags)"""
        trs = [{"url": "** [DHT] **", "status": 0, "msg": "This torrent is private"},
               {"url": "** [PeX] **", "status": 0, "msg": "This torrent is private"},
               {"url": "** [LSD] **", "status": 0, "msg": "This torrent is private"},
               {"url": "http://tracker:6969/unreg/announce", "status": 5, "msg": "Unregistered torrent"}]
        qb = P2.FakeQb([P2.torrent(H_UNREG, state="stalledUP", progress=1, category="radarr")],
                       trackers={H_UNREG: trs})
        self.assertEqual(T.qbit_unregistered(qb, H_UNREG), "Unregistered torrent")
        self.assertEqual(T.qbit_tracker_state(qb, H_UNREG), ("unreg", "tracker", "Unregistered torrent"))
        snap = T.qbit_snapshot(DC.model(qbit={"url": "http://qb:8080"}), {}, qb)
        self.assertEqual([x["kind"] for x in T.tracker_errors(snap, None)], ["unregistered"])
        trs[-1] = {"url": "http://127.0.0.1:1/announce", "status": 4, "msg": "Connection refused"}
        self.assertEqual(T.qbit_tracker_state(qb, H_UNREG)[0], "error")
        # 6 (unreachable, most often a short outage) is never the tracker error signal
        trs[-1] = {"url": "http://127.0.0.1:1/announce", "status": 6, "msg": "Connection refused"}
        self.assertEqual(T.qbit_tracker_state(qb, H_UNREG), ("", "", ""))


if __name__ == "__main__":
    unittest.main()
