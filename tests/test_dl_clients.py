"""Download clients beside qBittorrent and SABnzbd (Transmission, Deluge, rTorrent, NZBGet), cross-seed awareness,
unregistered and orphaned torrents, and the torrent hygiene report. Offline: every client talks to a fake opener (or
a fake SCGI socket on 127.0.0.1); the cross-seed tests use temp folders with real hardlinks (os.link).
Run: python3 -m unittest discover -s tests -v"""
import email.message, io, json, os, shutil, socket, sys, tempfile, threading, types, unittest, urllib.error, \
    urllib.request, xmlrpc.client
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_qbit_queue as P2  # noqa: E402


class FakeResp(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(body if isinstance(body, bytes) else json.dumps(body).encode())
        self.headers = email.message.Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeOpener:
    """stands in for urllib's opener: records each request and hands it to handler(req)"""

    def __init__(self, handler):
        self.handler, self.reqs = handler, []

    def open(self, req, timeout=None):
        self.reqs.append(req)
        return self.handler(req)


def http_error(req, code, headers=None):
    m = email.message.Message()
    for k, v in (headers or {}).items():
        m[k] = v
    return urllib.error.HTTPError(req.full_url, code, "error", m, io.BytesIO(b""))


def model(**blocks):
    m = T.Model(config_path=I.CONFIG, need_overlay=False)
    m.c.update(blocks)
    return m


# ================================================================= Transmission
TR_TORRENTS = [
    {"hashString": "AAAA" * 10, "name": "Movie.2020.1080p.x265-G", "status": 6, "percentDone": 1.0, "isPrivate": False,
     "downloadDir": "/downloads/radarr", "uploadRatio": 1.5, "secondsSeeding": 7200, "totalSize": 2000,
     "leftUntilDone": 0, "addedDate": 100, "activityDate": 200, "labels": [], "error": 0, "errorString": "",
     "rateDownload": 0, "rateUpload": 10, "peersSendingToUs": 0, "metadataPercentComplete": 1,
     "trackerStats": [{"announce": "https://t/a", "lastAnnounceSucceeded": True}]},
    {"hashString": "BBBB" * 10, "name": "Show.S01E01", "status": 4, "percentDone": 0.0, "isPrivate": True,
     "downloadDir": "/downloads/sonarr", "uploadRatio": -1, "secondsSeeding": 0, "totalSize": 0, "leftUntilDone": 0,
     "addedDate": 100, "activityDate": 0, "labels": ["tv-sonarr"], "error": 2, "errorString": "Unregistered torrent",
     "rateDownload": 0, "rateUpload": 0, "peersSendingToUs": 0, "metadataPercentComplete": 0,
     "trackerStats": [{"announce": "https://pt/a", "lastAnnounceSucceeded": False, "hasAnnounced": True,
                       "lastAnnounceResult": "Unregistered torrent"}]},
]


def transmission(torrents=TR_TORRENTS, session=None, deny=False):
    calls = []

    def handler(req):
        if deny:
            raise http_error(req, 401)
        if req.get_header("X-transmission-session-id") != "SID1":
            raise http_error(req, 409, {"X-Transmission-Session-Id": "SID1"})
        b = json.loads(req.data)
        calls.append(b)
        if b["method"] == "session-get":
            return FakeResp({"result": "success", "arguments": dict(
                {"version": "4.0.6 (38c164933e)", "rpc-version": 17, "seedRatioLimit": 1.0,
                 "seedRatioLimited": True, "script-torrent-done-filename": "/secret.sh"}, **(session or {}))})
        ids = b["arguments"].get("ids")
        ts = [t for t in torrents if ids is None or t["hashString"].lower() in [i.lower() for i in ids]]
        ts = [{k: t.get(k) for k in b["arguments"]["fields"] if k in t} for t in ts]
        return FakeResp({"result": "success", "arguments": {"torrents": ts}})
    fo = FakeOpener(handler)
    return T.TransmissionClient("http://tr:9091", user="u", password="pw", opener=fo), fo, calls


class Transmission(unittest.TestCase):
    def test_session_id_handshake_basic_auth_and_rows(self):
        cl, fo, calls = transmission()
        rows = cl.get("torrents/info")
        self.assertEqual(fo.reqs[0].full_url, "http://tr:9091/transmission/rpc")
        self.assertIsNone(fo.reqs[0].get_header("X-transmission-session-id"))      # the 409 hands out the id
        self.assertEqual(fo.reqs[1].get_header("X-transmission-session-id"), "SID1")
        self.assertTrue(fo.reqs[1].get_header("Authorization").startswith("Basic "))
        self.assertTrue(all(r.get_method() == "POST" for r in fo.reqs))
        a, b = rows
        self.assertEqual(a["hash"], "aaaa" * 10)
        self.assertIs(a["private"], False)
        self.assertEqual((a["category"], a["content_path"], a["state"]), ("radarr", "/downloads/radarr/Movie.2020.1080p.x265-G",
                                                                         "uploading"))
        self.assertIsNone(b["private"])              # metadata not in yet: unknown, never public
        self.assertEqual((b["category"], b["state"], b["ratio"]), ("tv-sonarr", "metaDL", 0))
        n = len(fo.reqs)
        cl.get("torrents/info")
        self.assertEqual(len(fo.reqs), n + 1)        # the session id is kept: no second 409

    def test_session_get_keeps_only_its_keys(self):
        cl, _, calls = transmission()
        self.assertEqual(cl.get("app/version"), "4.0.6 (38c164933e)")
        self.assertNotIn("script-torrent-done-filename", cl.session())
        self.assertIn("fields", calls[0]["arguments"])

    def test_write_methods_are_refused_before_a_request(self):
        cl, fo, _ = transmission()
        for m in ("torrent-remove", "torrent-stop", "torrent-set", "session-set", "torrent-add"):
            with self.assertRaises(PermissionError):
                cl.call(m, ids=["x"])
        with self.assertRaises(PermissionError):
            cl.get("torrents/delete", hash="x")
        self.assertEqual(fo.reqs, [])

    def test_login_refused_is_not_retried(self):
        cl, fo, _ = transmission(deny=True)
        with self.assertRaisesRegex(T.TorrentClientError, "401"):
            cl.get("torrents/info")
        n = len(fo.reqs)
        with self.assertRaisesRegex(T.TorrentClientError, "not retried"):
            cl.get("torrents/info")
        self.assertEqual(len(fo.reqs), n)

    def test_trackers_files_and_share_limits(self):
        cl, _, _ = transmission([dict(TR_TORRENTS[1], files=[{"name": "S/a.mkv", "length": 5},
                                                             {"name": "S/b.exe", "length": 1}],
                                      fileStats=[{"wanted": True}, {"wanted": False}])])
        trs = cl.get("torrents/trackers", hash="bbbb" * 10)
        self.assertEqual(trs, [{"url": "https://pt/a", "status": 4, "msg": "Unregistered torrent"}])
        fs = cl.get("torrents/files", hash="bbbb" * 10)
        self.assertEqual([f["priority"] for f in fs], [1, 0])
        self.assertEqual(cl.share_limits()["ratio"], 1.0)

    def trackers(self, *stats):
        cl, _, _ = transmission([dict(TR_TORRENTS[1], trackerStats=list(stats))])
        return cl.get("torrents/trackers", hash="bbbb" * 10)

    @staticmethod
    def said(trs):
        return T.qbit_trackers_say(type("Cl", (), {"get": staticmethod(lambda path, **kw: trs)}), "bbbb" * 10)[0]

    def test_a_backup_address_of_the_same_tracker_is_left_out(self):
        """1.1.8: one tier, one tracker by two addresses (as Transmission 4.0.6 and 4.1.4 answer): the second is only a
        backup that is never asked, and it hid the "unregistered" of the first"""
        used = {"announce": "https://pt.example/a", "tier": 0, "isBackup": False, "hasAnnounced": True,
                "lastAnnounceSucceeded": False, "lastAnnounceResult": "Unregistered torrent"}
        spare = {"announce": "http://pt.example/a", "tier": 0, "isBackup": True, "hasAnnounced": False,
                 "lastAnnounceSucceeded": False, "lastAnnounceResult": ""}
        trs = self.trackers(used, spare)
        self.assertEqual([(x["url"], x["status"]) for x in trs], [("https://pt.example/a", 4)])
        self.assertEqual(self.said(trs), "unreg")

    def test_a_backup_at_another_tracker_counts_as_not_asked_yet(self):
        """after a refusal Transmission moves to the tier's next tracker and shows the refusal's words there, so the one
        in use may never have been asked: the torrent isn't called unregistered"""
        moved = {"announce": "https://good.example/a", "tier": 0, "isBackup": False, "hasAnnounced": True,
                 "lastAnnounceSucceeded": False, "lastAnnounceResult": "Unregistered torrent"}
        gone = {"announce": "https://gone.example/a", "tier": 0, "isBackup": True, "hasAnnounced": False,
                "lastAnnounceSucceeded": False, "lastAnnounceResult": ""}
        trs = self.trackers(moved, gone)
        self.assertEqual([x["status"] for x in trs], [4, 1])
        self.assertEqual(self.said(trs), "works")
        # the same address in another tier is no backup of this one
        trs = self.trackers(moved, dict(gone, announce="https://good.example/a", tier=1))
        self.assertEqual(len(trs), 2)

    def test_a_name_written_differently_on_disk(self):
        """1.1.8: Transmission before 4.1 writes "Harbor: Two?" as "Harbor_ Two_"; the file list has the real name"""
        odd = dict(TR_TORRENTS[0], hashString="C" * 40, name="Harbor: Two?",
                   files=[{"name": "Harbor_ Two_/a.mkv", "length": 5}, {"name": "Harbor_ Two_/b.srt", "length": 1}])
        loose = dict(TR_TORRENTS[0], hashString="D" * 40, name="con.mkv", files=[{"name": "_con.mkv", "length": 5}])
        cl, _, calls = transmission([TR_TORRENTS[0], odd, loose])
        rows = {r["hash"]: r for r in cl.get("torrents/info")}
        self.assertEqual(rows["c" * 40]["content_path"], "/downloads/radarr/Harbor_ Two_")
        self.assertEqual(rows["d" * 40]["content_path"], "/downloads/radarr/_con.mkv")
        self.assertEqual(rows["aaaa" * 10]["content_path"], "/downloads/radarr/Movie.2020.1080p.x265-G")
        # one more read, for the odd names only
        self.assertEqual([c["arguments"].get("ids") for c in calls if c["method"] == "torrent-get"],
                         [None, ["c" * 40, "d" * 40]])
        for name in ("A<B", 'A"B', "A|B", "A*B", " A", "A ", "A.", "nul", "COM1.mkv", "A\\B", "A\tB"):
            self.assertTrue(T.TransmissionClient.DISK_NAME_RX.search(name), name)
        for name in ("Movie.2020.1080p.x265-G", "Console.2020", "A [B] (C) & D's", "com10.mkv", "Caf\u00e9"):
            self.assertFalse(T.TransmissionClient.DISK_NAME_RX.search(name), name)

    def test_a_file_list_that_cant_be_read_fails_the_whole_read(self):
        cl, _, _ = transmission([dict(TR_TORRENTS[0], name="Harbor: Two?")])
        real = cl._torrent_get

        def get(fields, ids=None):
            if ids:
                raise T.TorrentClientError("no answer")
            return real(fields)
        cl._torrent_get = get
        snap = T.qbit_snapshot(model(transmission={"url": "http://tr:9091"}), {}, readers={"transmission": cl})
        self.assertFalse(snap["ok"])
        self.assertEqual(snap["torrents"], {})

    def test_a_file_list_missing_from_the_answer_fails_the_whole_read(self):
        """1.1.8: a path guessed from the name could hide that another torrent uses the same file"""
        base = dict(TR_TORRENTS[0], hashString="C" * 40, name="Harbor: Two?")
        for files in (None, [], [{"name": ""}], [{"name": "a/x.mkv"}, {"name": "b/y.mkv"}]):
            odd = dict(base, files=files)
            if files is None:
                del odd["files"]
            cl, _, _ = transmission([TR_TORRENTS[0], odd])
            snap = T.qbit_snapshot(model(transmission={"url": "http://tr:9091"}), {}, readers={"transmission": cl})
            self.assertEqual((snap["ok"], snap["torrents"]), (False, {}), files)
        # a magnet without its metadata has no files yet: that is no reason to stop
        cl, _, _ = transmission([dict(base, metadataPercentComplete=0, percentDone=0, files=[])])
        self.assertEqual(len(cl.get("torrents/info")), 1)


# ================================================================= Deluge
DE_TORRENTS = {
    "cccc" * 10: {"hash": "cccc" * 10, "name": "Movie.2021", "state": "Seeding", "progress": 100.0, "private": True,
                  "save_path": "/dl/complete", "download_location": "/dl/complete", "ratio": 2.0, "seeding_time": 99,
                  "total_size": 10, "total_wanted": 10, "time_added": 1, "label": "radarr",
                  "tracker_status": "Error: Unregistered torrent", "tracker_host": "pt.example",
                  "total_remaining": 0, "num_seeds": 0, "download_payload_rate": 0, "upload_payload_rate": 0,
                  "is_finished": True},
    "dddd" * 10: {"hash": "dddd" * 10, "name": "Magnet", "state": "Downloading", "progress": 0.0, "private": False,
                  "save_path": "/dl/incomplete", "total_size": 0, "label": "radarr", "tracker_status": "Announce OK",
                  "tracker_host": "t.example", "download_payload_rate": 0},
}


def deluge(password="pw", connected=True):
    calls = []

    def handler(req):
        b = json.loads(req.data)
        calls.append((b["method"], req.get_header("Cookie")))
        ans = {"id": b["id"], "error": None, "result": None}
        if b["method"] == "auth.login":
            ok = b["params"] == ["pw"]
            return FakeResp(dict(ans, result=ok), {"Set-Cookie": "_session_id=abc123; Path=/json"} if ok else {})
        if req.get_header("Cookie") != "_session_id=abc123":
            return FakeResp(dict(ans, error={"message": "Not authenticated", "code": 1}))
        if b["method"] == "daemon.info":                  # Deluge 2.x (a live 2.2.0) has no daemon.info
            return FakeResp(dict(ans, error={"message": "Unknown method", "code": 2}))
        res = {"web.connected": connected, "daemon.get_version": "2.1.1",
               "web.update_ui": {"connected": True, "torrents": DE_TORRENTS, "stats": {}},
               "core.get_session_state": list(DE_TORRENTS),
               "core.get_torrent_status": {"tracker_status": "Error: Unregistered torrent", "tracker_host": "pt",
                                           "files": [{"path": "M/m.mkv", "size": 9}], "file_priorities": [1]},
               "core.get_config_values": {"stop_seed_at_ratio": True, "stop_seed_ratio": 0.5,
                                          "remove_seed_at_ratio": True}}[b["method"]]
        return FakeResp(dict(ans, result=res))
    fo = FakeOpener(handler)
    return T.DelugeClient("http://deluge:8112", password=password, opener=fo), fo, calls


class Deluge(unittest.TestCase):
    def test_login_cookie_and_rows(self):
        cl, fo, calls = deluge()
        rows = {r["hash"]: r for r in cl.get("torrents/info")}
        self.assertEqual([c[0] for c in calls[:3]], ["auth.login", "web.connected", "web.update_ui"])
        self.assertEqual(fo.reqs[0].full_url, "http://deluge:8112/json")
        self.assertIsNone(fo.reqs[0].get_header("Authorization"))            # Deluge's login is auth.login only
        c, d = rows["cccc" * 10], rows["dddd" * 10]
        self.assertEqual((c["private"], c["category"], c["tracker"], c["progress"]), (True, "radarr", "", 1.0))
        self.assertEqual(c["content_path"], "/dl/complete/Movie.2021")
        self.assertIsNone(d["private"])                                      # no metadata yet
        self.assertEqual(d["state"], "metaDL")
        self.assertEqual(cl.get("app/version"), "2.1.1")

    def test_unregistered_tracker_and_share_limits(self):
        cl, _, _ = deluge()
        self.assertEqual(cl.get("torrents/trackers", hash="cccc" * 10),
                         [{"url": "pt", "status": 4, "msg": "Unregistered torrent"}])
        self.assertEqual(cl.get("torrents/files", hash="cccc" * 10), [{"name": "M/m.mkv", "size": 9, "priority": 1}])
        self.assertEqual(cl.share_limits(), {"ratio": 0.5, "minutes": None, "action": "remove"})

    def test_refusals(self):
        cl, fo, _ = deluge()
        for m in ("core.remove_torrent", "core.pause_torrent", "web.connect", "core.set_config", "label.set_torrent"):
            with self.assertRaises(PermissionError):
                cl.call(m, "x")
        self.assertEqual(fo.reqs, [])
        cl, fo, calls = deluge(password="wrong")
        with self.assertRaisesRegex(T.TorrentClientError, "login failed"):
            cl.get("torrents/info")
        with self.assertRaisesRegex(T.TorrentClientError, "not retried"):
            cl.get("torrents/info")
        self.assertEqual(len(calls), 1)

    def test_web_ui_without_a_daemon_is_not_connected_by_this_tool(self):
        cl, _, calls = deluge(connected=False)
        with self.assertRaisesRegex(T.TorrentClientError, "never does"):
            cl.get("torrents/info")
        self.assertNotIn("web.connect", [c[0] for c in calls])


# ================================================================= rTorrent
RT_ROW = ["EEEE" * 10, "Movie.2019", 1, 1, 1, 1000, 0, 1500, "radarr%20movies", "/rt/done/Movie.2019",
          "/rt/done/Movie.2019", 1, 1, "", 0, 0, 5, 1700000000, 3, 1700000900, 0]


def rt_answer(method, params):
    rows = [RT_ROW, ["FFFF" * 10, "Dead", 1, 1, 0, 0, 0, 0, "", "/rt/x", "", 0, 0,
                     'Tracker: [Failure reason "Unregistered torrent"]', 0, 0, 0, 0, 0, 0, 0]]
    if T.RTorrentClient.D_TRACKERS in params:          # each row's trackers, from the nested t.multicall
        rows = [rows[0] + [[["https://pt.example/announce", 1, 3, 0]]], rows[1] + [[["https://pt/announce", 1, 0, 4]]]]
    return {"system.client_version": "0.9.8",
            "d.multicall2": rows,
            "t.multicall": [["https://pt/announce", 1, 0, 4]],
            "f.multicall": [["Movie.2019.mkv", 990, 1], ["sample.mkv", 10, 0]]}[method]


def rtorrent():
    calls = []

    def handler(req):
        params, method = xmlrpc.client.loads(req.data)
        calls.append((method, params))
        return FakeResp(xmlrpc.client.dumps((rt_answer(method, params),), methodresponse=True).encode())
    fo = FakeOpener(handler)
    return T.RTorrentClient("http://rutorrent/RPC2", user="u", password="p", opener=fo), fo, calls


class RTorrent(unittest.TestCase):
    def test_http_multicall_rows(self):
        cl, fo, calls = rtorrent()
        rows = {r["hash"]: r for r in cl.get("torrents/info")}
        self.assertEqual(calls[0][0], "d.multicall2")
        self.assertEqual(calls[0][1][:2], ("", "main"))
        self.assertEqual(fo.reqs[0].full_url, "http://rutorrent/RPC2")
        r = rows["eeee" * 10]
        self.assertEqual((r["ratio"], r["category"], r["private"], r["state"]), (1.5, "radarr movies", True, "uploading"))
        self.assertIsNone(r["seeding_time"])           # rTorrent keeps no seeding clock: a seed-time target keeps it
        self.assertIsNone(rows["ffff" * 10]["private"])    # no size yet: unknown
        trs = cl.get("torrents/trackers", hash="ffff" * 10)
        self.assertEqual(trs[0]["status"], 4)
        self.assertIn("Unregistered", trs[0]["msg"])
        self.assertEqual(calls[-1][1][0], "FFFF" * 10)       # rTorrent's own (upper-case) hash
        # a multi-file torrent's files are named from its folder, as qBittorrent names them
        self.assertEqual(cl.get("torrents/files", hash="eeee" * 10)[1],
                         {"name": "Movie.2019/sample.mkv", "size": 10, "priority": 0})

    def test_write_commands_are_refused_even_inside_a_multicall(self):
        cl, fo, _ = rtorrent()
        for m, p in (("d.erase", ("EEEE" * 10,)), ("execute.throw", ("rm", "-rf", "/")), ("d.stop", ()),
                     ("d.multicall2", ("", "main", "d.hash=", "d.erase=")),
                     ("d.multicall2", ("", "main", "d.hash=", "execute.throw=rm,-rf,/")),
                     ("f.multicall", ("EEEE" * 10, "", "f.set_priority=0")),
                     ("t.multicall", ("x", "", "t.url=")), ("system.client_version", ("x",))):
            with self.assertRaises(PermissionError, msg=m):
                cl.call(m, *p)
        self.assertEqual(fo.reqs, [])

    def test_scgi(self):
        seen = {}
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)

        def serve():
            c, _ = srv.accept()
            with c:
                buf = b""
                while b":" not in buf:
                    buf += c.recv(1)
                n, rest = buf.split(b":", 1)
                while len(rest) < int(n) + 1:
                    rest += c.recv(4096)
                hdr, body = rest[:int(n)], rest[int(n) + 1:]
                f = hdr.split(b"\0")
                seen["headers"] = dict(zip(f[0::2], f[1::2]))
                seen["first"] = f[0]
                while len(body) < int(seen["headers"][b"CONTENT_LENGTH"]):
                    body += c.recv(4096)
                params, method = xmlrpc.client.loads(body)
                x = xmlrpc.client.dumps((rt_answer(method, params),), methodresponse=True).encode()
                c.sendall(b"Status: 200 OK\r\nContent-Type: text/xml\r\n\r\n" + x)
        th = threading.Thread(target=serve, daemon=True)
        th.start()
        cl = T.RTorrentClient(f"scgi://127.0.0.1:{srv.getsockname()[1]}", timeout=5)
        self.assertEqual(cl.get("app/version"), "0.9.8")
        th.join(5)
        self.assertEqual(seen["first"], b"CONTENT_LENGTH")      # the SCGI spec: CONTENT_LENGTH comes first
        self.assertEqual(seen["headers"][b"SCGI"], b"1")


# ================================================================= NZBGet
NG = {"version": "24.3",
      "status": {"DownloadPaused": False, "Download2Paused": False, "FreeDiskSpaceMB": 51200},
      "listgroups": [{"NZBID": 7, "NZBName": "Show.S01E02", "Status": "DOWNLOADING", "Category": "tv"},
                     {"NZBID": 8, "NZBName": "Show.S01E03", "Status": "UNPACKING", "Category": "tv"}],
      "history": [{"NZBID": 1, "Name": "Movie.A", "Status": "SUCCESS/ALL", "Category": "movies", "Kind": "NZB",
                   "HistoryTime": 0, "FinalDir": "/dl/complete/movies/Movie.A",
                   "Parameters": [{"Name": "drone", "Value": "abc-guid"}]},
                  {"NZBID": 2, "Name": "Movie.B", "Status": "FAILURE/PAR", "Category": "movies", "Kind": "NZB",
                   "HistoryTime": 0},
                  {"NZBID": 3, "Name": "Old", "Status": "DELETED/DUPE", "Category": "movies", "Kind": "NZB"}]}


def nzbget(answers=NG):
    calls = []

    def handler(req):
        b = json.loads(req.data)
        calls.append(b["method"])
        return FakeResp({"version": "1.1", "id": b["id"], "result": answers[b["method"]]})
    fo = FakeOpener(handler)
    return T.NzbgetClient("http://nzbget:6789", user="nzb", password="pw", opener=fo), fo, calls


class Nzbget(unittest.TestCase):
    def test_snapshot_in_sabnzbd_shape(self):
        ng, fo, calls = nzbget()
        s = T.nzbget_snapshot(ng, 7, now_ts=10 ** 9)
        self.assertTrue(s["ok"], s)
        self.assertEqual(fo.reqs[0].full_url, "http://nzbget:6789/jsonrpc")
        self.assertTrue(fo.reqs[0].get_header("Authorization").startswith("Basic "))
        self.assertEqual([{k: x[k] for k in ("filename", "status")} for x in s["queue"]["slots"]],
                         [{"filename": "Show.S01E02", "status": "Downloading"}])
        self.assertAlmostEqual(s["queue"]["diskspace1"], 50.0)
        h = {x["name"]: x for x in s["history"]}
        self.assertEqual(h["Movie.A"]["nzo_id"], "abc-guid")           # the arrs' own id for it
        self.assertEqual(h["Movie.B"]["status"], "Failed")
        self.assertNotIn("Old", h)
        self.assertEqual(h["Show.S01E03"]["status"], "Extracting")
        kinds = {f["kind"] for f in T.usenet_findings(s, [], set(), now_ts=10 ** 9)}
        self.assertIn("failed", kinds)
        self.assertIn("post_processing", kinds)

    def test_every_post_processing_state_is_one(self):
        states = ("QS_QUEUED", "QS_EXECUTING", "POST_UNPACK_RENAMING", "POST_DOWNLOAD_RENAMING", "PP_QUEUED", "UNPACKING")
        groups = [dict(NG["listgroups"][0], NZBID=100 + i, Status=s) for i, s in enumerate(states + ("DOWNLOADING",))]
        s = T.nzbget_snapshot(nzbget(dict(NG, listgroups=groups))[0], 7, now_ts=10 ** 9)
        self.assertEqual([x["status"] for x in s["queue"]["slots"]], ["Downloading"])
        self.assertEqual({x["status"] for x in s["history"] if x["nzo_id"].startswith("10")}, {"Running", "Extracting"})

    def test_refusals(self):
        ng, fo, _ = nzbget()
        for m in ("config", "editqueue", "pausedownload", "shutdown", "append", "scan"):
            with self.assertRaises(PermissionError):
                ng.call(m)
        self.assertEqual(fo.reqs, [])

    def test_sweep_guard(self):
        m = type("M", (), {"c": {"nzbget": {"url": "http://nzbget:6789"}}})()
        paused = lambda c: nzbget(dict(NG, status={"DownloadPaused": True}))[0]    # noqa: E731
        self.assertEqual(T.sab_guard(m, {}, make_nzbget=paused), "NZBGet is paused")
        self.assertIsNone(T.sab_guard(m, {}, make_nzbget=lambda c: nzbget()[0]))
        self.assertIsNone(T.sab_guard(m, {"sab_guard": False}, make_nzbget=paused))

        def boom(c):
            raise T.TorrentClientError("NZBGet not reachable")
        self.assertIn("can't be read", T.sab_guard(m, {}, make_nzbget=boom))   # fails closed


# ================================================================= read-only plumbing
class ReadOnlyPlumbing(unittest.TestCase):
    def test_every_client_refuses_cross_host_and_post_redirects(self):
        for cls in (T.TransmissionClient, T.DelugeClient, T.RTorrentClient, T.NzbgetClient):
            cl = cls("http://host:1")
            hs = [h for h in cl.opener.handlers if isinstance(h, T._NoWriteRedirect)]
            self.assertTrue(hs, cls)
            post = urllib.request.Request("http://host:1/rpc", data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError):
                hs[0].redirect_request(post, None, 302, "Found", {}, "http://host:1/other")
            get = urllib.request.Request("https://host:1/x")
            for to in ("http://evil:1/x", "http://host:1/x"):
                with self.assertRaises(urllib.error.HTTPError, msg=to):
                    hs[0].redirect_request(get, None, 302, "Found", {}, to)

    def test_passwords_are_redacted(self):
        T.TransmissionClient("http://h:1", user="u", password="s3cret-pw")
        self.assertNotIn("s3cret-pw", T.redact("token s3cret-pw here"))


# ================================================================= one interface: snapshots, keep reasons, unknown => keep
class Snapshot(unittest.TestCase):
    def test_transmission_through_qbit_snapshot_and_keep_reason(self):
        cl, _, _ = transmission()
        m = model(transmission={"url": "http://tr:9091"})
        snap = T.qbit_snapshot(m, {}, readers={"transmission": cl})
        self.assertTrue(snap["ok"], snap["why"])
        self.assertEqual(snap["label"], "Transmission")
        t = snap["torrents"]["bbbb" * 10]
        self.assertEqual(t["client_kind"], "transmission")
        # still fetching its metadata (no files, nothing downloaded): its unknown private flag doesn't keep it
        # (2026-12-21); an unread second queue still does
        self.assertIn("could not be read", T.torrent_keep_reason("I", t, snap, {"private_indexers": {}}, dict))
        self.assertEqual(T.torrent_keep_reason("I", t, snap, {"private_indexers": {}, "queue_owners": {}}, dict), "")
        self.assertEqual(T.torrent_keep_reason("I", dict(t, state="stalledDL", has_metadata=True, size=10), snap,
                                               {"private_indexers": {}}, dict), "private flag unknown")
        dead = T.tracker_errors(snap, None)
        self.assertEqual([(x["kind"], x["client"]) for x in dead], [("unregistered", "Transmission")])

    def test_transmission_category_is_the_arrs_label_wherever_it_is(self):
        """1.1.8: the arrs send their labels in no fixed order, so the category may be the second one"""
        class Arr:
            def get(self, path):
                return [{"implementation": "Transmission", "name": "TR", "fields": [
                    {"name": "movieCategory", "value": "Radarr"}, {"name": "movieImportedCategory", "value": "done"}]}]
        ts = [dict(TR_TORRENTS[0], hashString=h * 40, labels=labels) for h, labels in (
            ("1", ["mine", "radarr"]), ("2", ["radarr", "mine"]), ("3", ["mine", "other"]), ("4", ["mine", "done"]),
            ("5", []))]
        cl, _, _ = transmission(ts)
        snap = T.qbit_snapshot(model(transmission={"url": "http://tr:9091"}), {"radarr": (Arr(), "radarr", "6")},
                               readers={"transmission": cl})
        self.assertTrue(snap["ok"], snap["why"])
        self.assertEqual([snap["torrents"][h * 40]["category"] for h in "12345"],
                         ["radarr", "radarr", "mine", "done", "radarr"])

    def test_an_ignored_category_matches_any_transmission_label(self):
        m = model(ignored_downloads={"categories": ["Private"]})
        for labels in (["radarr", "private"], ["private", "radarr"]):
            cl, _, _ = transmission([dict(TR_TORRENTS[0], labels=labels)])
            t = dict(cl.get("torrents/info")[0], client_kind="transmission")
            self.assertIn("category private", T.download_ignored(m.c, t=t), labels)
            self.assertIn("category private", T.queue_ignored(t, {"ignore": {"categories": ["private"]}}), labels)
            # a qBittorrent tag is no category
            q = dict(t, category="radarr", client_kind="qbit")
            self.assertFalse(T.download_ignored(m.c, t=q))
            self.assertFalse(T.queue_ignored(q, {"ignore": {"categories": ["private"]}}))

    def test_one_unreadable_client_fails_the_whole_snapshot(self):
        tr, _, _ = transmission(deny=True)
        m = model(qbit={"url": "http://qb:8080"}, transmission={"url": "http://tr:9091"})
        snap = T.qbit_snapshot(m, {}, P2.FakeQb([P2.torrent("h1")]), readers={"transmission": tr})
        self.assertFalse(snap["ok"])
        self.assertEqual(snap["torrents"], {})
        self.assertIn("Transmission", snap["why"])
        why = T.torrent_keep_reason("I", P2.torrent("h1", private=False), snap, {"private_indexers": {}}, dict)
        self.assertIn("not readable", why)

    def test_same_torrent_in_two_clients_stays(self):
        de, _, _ = deluge()
        m = model(qbit={"url": "http://qb:8080"}, deluge={"url": "http://deluge:8112"})
        snap = T.qbit_snapshot(m, {}, P2.FakeQb([P2.torrent("cccc" * 10, private=False)]), readers={"deluge": de})
        self.assertTrue(snap["ok"], snap["why"])
        self.assertEqual(snap["torrents"]["cccc" * 10]["also_in"], ["deluge"])
        self.assertIn("also in Deluge", T.shared_payload_reason(snap["torrents"]["cccc" * 10], snap))
        self.assertIs(snap["client"], snap["clients"]["qbit"])           # fleet's qbit_lint reads qBittorrent

    def test_arr_download_clients_of_every_kind(self):
        class Arr:
            def get(self, path):
                return [{"implementation": "QBittorrent", "name": "qB", "fields": [{"name": "movieCategory",
                                                                                   "value": "radarr"}]},
                        {"implementation": "Transmission", "name": "TR", "fields": [{"name": "movieCategory",
                                                                                    "value": "radarr-tr"},
                                                                                   {"name": "password", "value": "x"}]}]
        out = T.arr_qb_clients({"radarr": (Arr(), "radarr", "6")}, T.TORRENT_CLIENT_KINDS)
        self.assertEqual(out["radarr"]["category"], "radarr")
        self.assertEqual(out["radarr (transmission)"]["kind"], "transmission")
        self.assertNotIn("password", json.dumps(out))
        self.assertEqual(list(T.arr_qb_clients({"radarr": (Arr(), "radarr", "6")})), ["radarr"])
        # qBittorrent's default url never comes from another client's download-client entry
        m = model(qbit={})
        self.assertIsNone(T.qbit_client(m, {"radarr (transmission)": {"host": "tr", "port": 9091, "ssl": False,
                                                                       "urlBase": "", "kind": "transmission"}})[0])


# ================================================================= cross-seeds (real hardlinks)
class _Folders(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.lib = os.path.join(self.root, "library")
        os.makedirs(self.lib)
        self.torrents = {}

    def put(self, h, rel, files=("a.mkv",), link_from=None, category="radarr", **kw):
        d = os.path.join(self.root, "t", rel)
        os.makedirs(d, exist_ok=True)
        for f in files:
            p = os.path.join(d, f)
            if link_from:
                os.link(link_from, p)
            else:
                with open(p, "w") as fh:
                    fh.write(h)
        t = dict(P2.torrent(h, private=False, progress=1, category=category,
                            save_path="/data/" + rel.rsplit("/", 1)[0], content_path="/data/" + rel, name=rel.rsplit("/", 1)[1]),
                 **kw)
        self.torrents[h] = t
        return os.path.join(d, files[0])

    def snap(self):
        return {"configured": True, "ok": True, "torrents": dict(self.torrents),
                "path_maps": {"qbit": {"/data": os.path.join(self.root, "t")}},
                "arr_clients": {"radarr": {"category": "radarr"}}}


class CrossSeed(_Folders):
    def test_hardlinked_cross_seed_stays_and_a_library_link_does_not_count(self):
        a = self.put("a1", "movies/A")
        self.put("b1", "xseed/B", link_from=a)                   # cross-seed: the same file, hardlinked
        c = self.put("c1", "movies/C")
        os.link(c, os.path.join(self.lib, "C.mkv"))              # the arr's import link: not a cross-seed
        snap = self.snap()
        self.assertIn("hardlinked with B", T.shared_payload_reason(self.torrents["a1"], snap))
        self.assertIn("hardlinked with A", T.shared_payload_reason(self.torrents["b1"], snap))
        self.assertEqual(T.shared_payload_reason(self.torrents["c1"], snap), "")
        keep = T.torrent_keep_reason("I", self.torrents["a1"], snap, {"private_indexers": {}}, dict)
        self.assertIn("cross-seeded", keep)
        self.assertEqual(T.torrent_keep_reason("I", self.torrents["c1"], snap,
                                               {"private_indexers": {}, "queue_owners": {}}, dict), "")
        g = T.cross_seed_groups(snap)
        self.assertEqual([x["hashes"] for x in g["groups"]], [["a1", "b1"]])
        self.assertEqual(g["groups"][0]["how"], ["hardlinks"])
        self.assertEqual(g["unknown"], 0)

    def test_same_path_and_nested_paths(self):
        self.put("a1", "movies/A")
        self.torrents["d1"] = dict(self.torrents["a1"], hash="d1", name="T d1")     # same folder, another torrent
        self.torrents["e1"] = dict(self.torrents["a1"], hash="e1", content_path="/data/movies/A/a.mkv",
                                   name="a.mkv", save_path="/data/movies/A")       # one file inside A's folder
        snap = self.snap()
        for h in ("a1", "d1", "e1"):
            self.assertIn("the same files", T.shared_payload_reason(self.torrents[h], snap), h)
        self.assertEqual(T.cross_seed_groups(snap)["groups"][0]["hashes"], ["a1", "d1", "e1"])

    def test_two_clients_with_different_mounts_on_the_same_files(self):
        """qBittorrent sees /data/movies/A, Deluge the same folder as /downloads/movies/A: the client paths differ, the
        files here are one folder. Different infohashes, so also_in doesn't catch it; the local paths must."""
        self.put("a1", "movies/A")
        self.torrents["d1"] = dict(self.torrents["a1"], hash="d1", name="A (deluge)", client_kind="deluge",
                                   save_path="/downloads/movies", content_path="/downloads/movies/A")
        snap = self.snap()
        snap["path_maps"] = dict(snap["path_maps"], deluge={"/downloads": os.path.join(self.root, "t")})
        self.assertIn("the same files here", T.shared_payload_reason(self.torrents["a1"], snap))
        self.assertIn("the same files here", T.shared_payload_reason(self.torrents["d1"], snap))
        # one inside the other through the second mount
        self.torrents["d1"] = dict(self.torrents["d1"], content_path="/downloads/movies/A/a.mkv", name="a.mkv",
                                   save_path="/downloads/movies/A")
        snap = self.snap()
        snap["path_maps"] = dict(snap["path_maps"], deluge={"/downloads": os.path.join(self.root, "t")})
        self.assertIn("the same files here", T.shared_payload_reason(self.torrents["a1"], snap))

    def test_a_symlinked_payload_or_folder_is_never_ruled_out(self):
        real = self.put("a1", "movies/A")
        link = os.path.join(self.root, "t", "movies", "L")
        os.symlink(os.path.dirname(real), link)                  # L -> A: deleting L's "files" deletes A's
        self.torrents["l1"] = dict(self.torrents["a1"], hash="l1", name="L", content_path="/data/movies/L")
        snap = self.snap()
        self.assertIn("symlink", T.shared_payload_reason(self.torrents["l1"], snap))
        self.assertIn("the same files here", T.shared_payload_reason(self.torrents["a1"], snap))   # by real path

    def test_unknown_means_keep(self):
        self.put("c1", "movies/C")
        snap = self.snap()
        self.assertEqual(T.shared_payload_reason(self.torrents["c1"], snap), "")
        # its files not here
        self.torrents["f1"] = P2.torrent("f1", content_path="/data/movies/F", save_path="/data/movies", name="F")
        self.assertIn("aren't readable here", T.shared_payload_reason(self.torrents["f1"], self.snap()))
        # a torrent outside the path_map: its folder isn't walked, so a link there can't be ruled out
        self.torrents["g1"] = P2.torrent("g1", content_path="/elsewhere/G", save_path="/elsewhere", name="G")
        snap = self.snap()
        self.assertIn("outside qbit.path_map", T.shared_payload_reason(self.torrents["g1"], snap))
        self.assertIn("outside the path_map", T.shared_payload_reason(self.torrents["c1"], snap))
        # no path from the client, no path_map for the client, a folder that can't be walked
        self.assertIn("gives no path", T.shared_payload_reason(P2.torrent("x", content_path="", save_path=""), snap))
        del self.torrents["f1"], self.torrents["g1"]
        snap = dict(self.snap(), path_maps={})
        self.assertIn("no qbit.path_map", T.shared_payload_reason(self.torrents["c1"], snap))
        snap = self.snap()
        snap["_xseed"] = T._xseed_state(snap)
        snap["_xseed"]["index"] = (None, "/x could not be read")
        self.assertIn("incomplete", T.shared_payload_reason(self.torrents["c1"], snap))
        deluge_t = dict(self.torrents["c1"], client_kind="deluge")
        self.assertIn("no deluge.path_map", T.shared_payload_reason(deluge_t, self.snap()))

    def test_usenet_folders_are_never_walked(self):
        u = os.path.join(self.root, "t", "usenet", "complete")
        os.makedirs(u)
        a = self.put("a1", "movies/A")
        os.link(a, os.path.join(u, "a.mkv"))
        idx, why = T._hardlink_index([os.path.join(self.root, "t")])
        self.assertFalse([p for ps in idx.values() for p in ps if "/usenet/" in p])

    def test_symlinked_cross_seed_stays(self):
        """cross-seed's linkType "symlink": a file or a folder elsewhere under the torrent roots that points into
        a payload means that payload is shared, both ways"""
        a = self.put("a1", "movies/A")
        d = os.path.join(self.root, "t", "xseed", "B")
        os.makedirs(d)
        os.symlink(a, os.path.join(d, "a.mkv"))                   # B's file is a symlink into A
        self.torrents["b1"] = dict(P2.torrent("b1", private=False, progress=1, category="xs", save_path="/data/xseed",
                                              content_path="/data/xseed/B", name="B"))
        f = self.put("f1", "movies/F")
        os.symlink(os.path.dirname(f), os.path.join(self.root, "t", "xseed", "F"))   # a symlinked folder into F
        self.put("c1", "movies/C")
        snap = self.snap()
        self.assertIn("symlinked from B", T.shared_payload_reason(self.torrents["a1"], snap))
        self.assertIn("symlinked from", T.shared_payload_reason(self.torrents["f1"], snap))
        self.assertEqual(T.shared_payload_reason(self.torrents["c1"], snap), "")
        keep = T.torrent_keep_reason("I", self.torrents["a1"], snap, {"private_indexers": {}}, dict)
        self.assertIn("cross-seeded", keep)
        idx, why = T._hardlink_index([os.path.join(self.root, "t")])
        self.assertEqual(len(idx.links), 2)

    def test_unreadable_symlink_fails_closed(self):
        self.put("c1", "movies/C")
        link = os.path.join(self.root, "t", "xseed", "x.mkv")
        os.makedirs(os.path.dirname(link))
        os.symlink("/nowhere", link)
        real = os.readlink

        def boom(p, *a, **k):
            if p == link:
                raise PermissionError(13, "denied", p)
            return real(p, *a, **k)
        with mock.patch.object(T.os, "readlink", boom):
            idx, why = T._hardlink_index([os.path.join(self.root, "t")])
        self.assertIsNone(idx)
        self.assertIn("could not be read", why)


# ================================================================= unregistered, orphans, hygiene
class DelugeFiles(_Folders):
    """1.1.6 (X1-2): a Deluge name is only a label: files go with a torrent only when Deluge's own file lists prove
    that nothing else uses them"""

    def deluge(self, h, rel, files=("a.mkv",), size=None, **kw):
        """a Deluge torrent whose files are in rel, whatever its name says"""
        self.lists[h] = ["/data/m", [[f"{rel}/{f}", len(h) if size is None else size, 1] for f in files]]
        return dict(P2.torrent(h, private=False, progress=1, save_path="/data/m", content_path="/data/m/" + rel, name=rel),
                    **dict({"client_kind": "deluge"}, **kw))

    def why(self, h, broken=False):
        def lists():
            if broken:
                raise T.TorrentClientError("Deluge core.get_torrents_status: timed out")
            return {k: (s, [tuple(f) for f in fs]) for k, (s, fs) in self.lists.items()}
        snap = self.snap()
        snap["path_maps"]["deluge"] = snap["path_maps"]["qbit"]
        snap["clients"] = {"deluge": types.SimpleNamespace(all_files=lists)}
        lib = {"why": None, "arr_roots": [], "forbid": [], "refs": set(), "full": True,
               "dl_roots": [os.path.join(self.root, "t")]}
        ok, why = T.qbit_files_ok(self.torrents[h], snap, lib)
        self.assertEqual(ok, not why)
        return why

    def setUp(self):
        super().setUp()
        self.lists = {}
        self.root = os.path.realpath(self.root)
        self.put("a1", "m/Pack", files=("Ep1.mkv", "Ep2.mkv"))
        self.torrents["a1"] = self.deluge("a1", "Pack", ("Ep1.mkv", "Ep2.mkv"))

    def test_its_files_go_when_nothing_else_uses_them(self):
        self.put("b1", "m/Other")
        self.torrents["b1"] = self.deluge("b1", "Other", size=5 << 30)
        self.assertEqual(self.why("a1"), "")
        self.assertIn("couldn't be read", self.why("a1", broken=True))

    def test_another_torrent_with_its_own_name_on_the_same_folder(self):
        self.torrents["b1"] = self.deluge("b1", "Pack", name="My own words", content_path="/data/m/My own words")
        self.assertIn("cross-seeded: My own words", self.why("a1"))
        # the same through qBittorrent: its delete is as wrong
        self.torrents["a1"].pop("client_kind")
        self.assertIn("cross-seeded: My own words", self.why("a1"))

    def test_a_pack_whose_files_left_its_folder(self):
        """Deluge then names it after its first file: the check saw that one, the delete would take the others too"""
        self.torrents["a1"].update(name="Ep1.mkv", content_path="/data/m/Pack/Ep1.mkv", save_path="/data/m/Pack")
        self.assertIn("outside the folder its name says", self.why("a1"))

    def test_a_file_that_isnt_here_is_unknown_only_when_it_could_be_one_of_these(self):
        self.torrents["b1"] = self.deluge("b1", "Moved away")             # no such folder here; 2 bytes, as Ep1
        self.assertIn("isn't here", self.why("a1"))
        self.torrents["b1"] = self.deluge("b1", "Moved away", size=9)
        self.assertEqual(self.why("a1"), "")

    def test_the_same_file_under_another_path(self):
        os.makedirs(os.path.join(self.root, "elsewhere"))            # outside the folders the hardlink check walks
        os.link(os.path.join(self.root, "t", "m", "Pack", "Ep2.mkv"), os.path.join(self.root, "elsewhere", "x.mkv"))
        self.torrents["b1"] = self.deluge("b1", "Other")
        self.lists["b1"] = ["/else", [["x.mkv", 2, 1]]]
        maps = {"/data": os.path.join(self.root, "t"), "/else": os.path.join(self.root, "elsewhere")}
        real = self.snap
        self.snap = lambda: dict(real(), path_maps={"qbit": maps})
        with mock.patch.object(T, "_xseed_index", lambda st: ({}, "")):
            self.assertIn("cross-seeded: Other uses the same files", self.why("a1"))

    def test_a_skipped_file_that_isnt_here_was_never_written(self):
        self.torrents["b1"] = self.deluge("b1", "Partly")             # the size of one of these files, and not here
        self.assertIn("isn't here", self.why("a1"))
        self.lists["b1"][1][0][2] = 0                                 # Deluge's priority 0
        self.assertEqual(self.why("a1"), "")

    def test_the_sizes_deluge_lists_for_it_count(self):
        # a file of its own that isn't whole here yet: another torrent's missing file of the listed size may be it
        self.lists["a1"][1][1][1] = 7
        self.torrents["b1"] = self.deluge("b1", "Moved away", size=7)
        self.assertIn("isn't here", self.why("a1"))

    def test_a_file_without_a_path_here_is_unknown(self):
        self.torrents["b1"] = self.deluge("b1", "Other", size=9)
        self.assertEqual(self.why("a1"), "")
        for save, name in (("/not/mapped", "x.mkv"), ("", "x.mkv"), ("/data/m", ""), ("/data/m", None)):
            self.lists["b1"] = [save, [[name, 9, 1]]]
            self.assertIn("gives no path here", self.why("a1"), (save, name))

    def test_no_list_is_unknown(self):
        self.torrents["b1"] = self.deluge("b1", "Magnet", (), has_metadata=False)
        self.assertEqual(self.why("a1"), "")
        self.torrents["b1"]["has_metadata"] = True
        self.assertIn("gives no list", self.why("a1"))
        del self.lists["a1"]
        self.assertIn("its own files", self.why("a1"))

    def test_the_read_and_the_progress_in_error(self):
        cl, _, calls = deluge()
        cl.call = lambda m, *a: calls.append((m, a)) or {"AB": {"download_location": "/d", "file_priorities": [0], "files": [
            {"path": "x/y", "size": 5 << 30}]}}
        self.assertEqual(cl.all_files(), {"ab": ("/d", [("x/y", 5 << 30, 0)])})
        self.assertEqual(calls[-1][0], "core.get_torrents_status")
        # X1-4: a real 2.2.0 answer for a half-finished pack in Error
        t = {"name": "N", "state": "Error", "progress": 100.0, "is_finished": False, "total_remaining": 3 << 30,
             "total_wanted": 6 << 30, "total_size": 6 << 30, "message": "Permission denied"}
        row = T.DelugeClient._row
        self.assertEqual((row("h", t)["progress"], row("h", t)["state"]), (0.5, "error"))
        self.assertEqual(T.qbit_seed_done(dict(row("h", t), ratio=9, ratio_limit=1), None), "not finished")
        self.assertEqual(row("h", dict(t, state="Moving", total_remaining=None))["progress"], 0)
        self.assertEqual(row("h", dict(t, total_remaining=0, is_finished=True))["progress"], 1)
        self.assertEqual(row("h", dict(t, state="Seeding"))["progress"], 1)


class Hygiene(_Folders):
    def test_orphans_untracked_and_unknowns(self):
        self.put("x1", "movies/X")                                   # one link, no arr knows it
        c = self.put("c1", "movies/C")
        os.link(c, os.path.join(self.lib, "C.mkv"))                  # linked into the library, no arr knows it
        self.put("y1", "movies/Y")                                   # an arr grabbed it
        self.put("z1", "other/Z", category="manual")                 # history can't be read: not reported
        self.put("q1", "movies/Q")                                   # in a queue
        hist = {"x1": False, "c1": False, "y1": True, "z1": None}
        looked = []

        def has(h):
            looked.append(h)
            return hist[h]
        hy = T.torrent_hygiene(self.snap(), {"q1"}, has)
        self.assertEqual(sorted(x["hash"] for x in hy["untracked"]), ["c1", "x1"])
        self.assertEqual([x["hash"] for x in hy["orphans"]], ["x1"])
        self.assertNotIn("q1", looked)
        self.assertIn("not checked", T.torrent_hygiene(self.snap(), None, has)["note"])
        hy = T.torrent_hygiene(self.snap(), set(), has, max_lookups=1)
        self.assertEqual(hy["not_checked"], 4)

    def test_history_lookup(self):
        class Arr:
            def __init__(self, ids, fail=False):
                self.ids, self.fail, self.paths = ids, fail, []

            def get(self, path):
                self.paths.append(path)
                if self.fail:
                    raise RuntimeError("down")
                return {"records": [{"id": 1}] if any(i in path for i in self.ids) else []}
        a = Arr({"ABC"})
        has = T.arr_history_lookup({"radarr": (a, "radarr", "6")})
        self.assertTrue(has("abc"))
        self.assertIn("downloadId=ABC", a.paths[0])               # the arrs keep torrent hashes upper-case
        self.assertIs(has("def"), False)
        self.assertIsNone(T.arr_history_lookup({"r": (Arr(set()), "radarr", "6"),
                                                "s": (Arr(set(), True), "sonarr", "4")})("def"))
        for odd in ({}, None, "", {"message": "x"}, {"records": None}):          # 1.2.7: no answer about its history
            cli = types.SimpleNamespace(get=lambda _p, odd=odd: odd)
            self.assertIsNone(T.arr_history_lookup({"r": (cli, "radarr", "6")})("def"), odd)
            self.assertTrue(T.arr_history_lookup({"r": (cli, "radarr", "6"), "s": (a, "sonarr", "4")})("abc"), odd)

    def test_audit_sections_and_share_limits(self):
        self.put("x1", "movies/X")
        a = self.put("a1", "movies/A")
        self.put("b1", "xseed/B", link_from=a)

        class Qb(P2.FakeQb):
            def share_limits(self):
                return {"ratio": 1.0, "minutes": None, "action": "stop"}
        qb = Qb(list(self.torrents.values()), trackers={"x1": [{"url": "https://pt", "status": 4,
                                                                "msg": "Torrent not registered with this tracker"}]})
        self.torrents["x1"]["tracker"] = ""
        snap = dict(self.snap(), client=qb, clients={"qbit": qb, "rtorrent": T.RTorrentClient("http://rt/RPC2")})

        class Arr:
            def get(self, path):
                if path.startswith("/indexer"):
                    return [{"name": "PT (Prowlarr)", "fields": [{"name": "seedCriteria.seedRatio", "value": 2.0}]}]
                if path.startswith("/queue"):
                    return {"records": [], "totalRecords": 0}
                return {"records": []}
        rep = T.torrent_audit_clients(snap, {"radarr": (Arr(), "radarr", "6")})
        self.assertEqual([x["hash"] for x in rep["unregistered"]], ["x1"])
        self.assertEqual([g["hashes"] for g in rep["cross_seed"]["groups"]], [["a1", "b1"]])
        self.assertEqual(sorted(x["hash"] for x in rep["orphan_torrents"]), ["a1", "b1", "x1"])
        texts = [x["text"] for x in rep["share_limits"]]
        self.assertTrue(any("qBittorrent" in t and "PT (Prowlarr)" in t and "wants 2" in t for t in texts), texts)
        self.assertTrue(any("rTorrent: share limits not read" in t for t in texts), texts)
        rep = T.torrent_audit_clients(snap, {"radarr": (Arr(), "radarr", "6")}, links=False)
        self.assertEqual(rep["orphan_torrents"], [])
        self.assertIn("parity", " ".join(rep["client_notes"]))


# ================================================================= config, saved-key slots
class Config(unittest.TestCase):
    def test_blocks(self):
        c = RV.load(I.CONFIG)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "c.json")
        good = {"transmission": {"url": "http://tr:9091", "user_env": "TR_USER", "pass_env": "TR_PASS",
                                 "path_map": {"/downloads": "/host/t"}},
                "deluge": {"url": "http://deluge:8112", "pass_env": "DELUGE_PASS"},
                "rtorrent": {"url": "scgi://rtorrent:5000"},
                "nzbget": {"url": "http://nzbget:6789", "user_env": "NZBGET_USER", "pass_env": "NZBGET_PASS",
                           "days": 3}}
        I.wjson(p, dict(c, **good))
        m = T.Model(config_path=p, need_overlay=False)
        slots = {(s["kind"], s["label"]) for s in T.secret_slots(m.c)}
        for want in (("transmission", "Transmission password"), ("deluge", "Deluge password"),
                     ("nzbget", "NZBGet user name")):
            self.assertIn(want, slots)
        for bad in ({"transmission": {"url": "http://tr:9091", "password": "hunter2"}},
                    {"deluge": {"url": "http://d:8112", "user_env": "DU"}},
                    {"rtorrent": {"url": "scgi://rt:5000", "pass_env": "RP"}},
                    {"rtorrent": {"url": "scgi://rt"}},
                    {"nzbget": {"url": "ftp://nzbget"}},
                    {"transmission": {"url": "http://tr", "pass_env": "lower case"}},
                    {"deluge": {"url": "http://d", "path_map": ["/x"]}},
                    {"nzbget": "http://nzbget:6789"}):
            I.wjson(p, dict(c, **bad))
            with self.assertRaises(T.Abort, msg=bad):
                T.Model(config_path=p, need_overlay=False)

    def test_example_config_validates_with_the_blocks_renamed(self):
        ex = RV.load(os.path.join(os.path.dirname(HERE), "config", "instances.example.json"))
        for k in ("transmission", "deluge", "rtorrent", "nzbget"):
            self.assertIn(f"_{k}_example", ex)
            self.assertEqual(T.dl_client_conf_errors({k: {x: y for x, y in ex[f"_{k}_example"].items()
                                                         if not x.startswith("_")}}), [])


if __name__ == "__main__":
    unittest.main()
