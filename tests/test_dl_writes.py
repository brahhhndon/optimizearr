"""Transmission, Deluge and rTorrent writes: each client's own exact shapes
(tr_write_refusal, de_write_refusal, rt_write_refusal: shape, extra key, wrong method, wrong type, caps), the writers
that turn a qBittorrent-worded operation into those calls (and refuse what the client can't do), the journal (before
the send, never a password or cookie), the read-modify-write of Transmission's labels and Deluge's file priorities,
the per-client switches (off by default; an old config behaves as before), and the buttons and jobs end to end
against fakes built from the live clients' answers (tests/live). Offline.
Run: python3 -m unittest discover -s tests -v"""
import argparse, copy, datetime, json, os, shutil, sys, tempfile, time, unittest, urllib.parse, xmlrpc.client

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_integration as I  # noqa: E402

H1, H2, H3 = "a" * 40, "b" * 40, "c" * 40
PW = "dl-password-4321"


# ----------------------------------------------------------------- fakes (the live clients' answers, trimmed)
class FakeTr:
    """Transmission 4.1.4's RPC: session id dance, torrent-get from self.ts, every other method recorded"""

    def __init__(self, ts=None, fail=None):
        self.ts = ts if ts is not None else {}
        self.writes, self.fail, self.journal_at_send, self.journal_path = [], fail, [], None

    def __call__(self, req):
        if req.get_header("X-transmission-session-id") != "SID1":
            raise DL.http_error(req, 409, {"X-Transmission-Session-Id": "SID1"})
        b = json.loads(req.data)
        m, a = b["method"], b["arguments"]
        if m == "session-get":
            return DL.FakeResp({"result": "success", "arguments": {
                "version": "4.1.4", "seedRatioLimit": 0.5, "seedRatioLimited": True, "idle-seeding-limit": 30,
                "idle-seeding-limit-enabled": False}})
        if m == "torrent-get":
            ids = a.get("ids")
            rows = [dict(t, hashString=h) for h, t in self.ts.items() if ids is None or h in ids]
            return DL.FakeResp({"result": "success", "arguments": {"torrents": [
                {k: v for k, v in r.items() if k in a["fields"]} for r in rows]}})
        if self.journal_path:
            with open(self.journal_path) as fh:
                self.journal_at_send.append([json.loads(x)["phase"] for x in fh])
        self.writes.append((m, a, req.headers.get("Authorization")))
        if self.fail:
            return DL.FakeResp({"result": self.fail, "arguments": {}})
        if m == "torrent-set" and "labels" in a:
            self.ts[a["ids"][0]]["labels"] = list(a["labels"])
        return DL.FakeResp({"result": "success", "arguments": {}})


def tr_client(fake):
    return T.TransmissionClient("http://tr:9091", user="u", password=PW, opener=DL.FakeOpener(fake))


class FakeDe:
    """Deluge 2.2.0's Web UI JSON-RPC: login cookie, the reads the writer makes, every write recorded"""

    def __init__(self, prios=None, labels=("radarr", "sonarr", "seeding"), options=None):
        self.prios = prios or {}
        self.labels, self.options, self.writes, self.finished = list(labels), options or {}, [], set()
        self.removed = True                     # what core.remove_torrent answers

    def __call__(self, req):
        b = json.loads(req.data)
        m, p = b["method"], b["params"]
        ans = {"id": b["id"], "error": None, "result": None}
        if m == "auth.login":
            return DL.FakeResp(dict(ans, result=p == [PW]), {"Set-Cookie": "_session_id=ck99; Path=/json"})
        if req.get_header("Cookie") != "_session_id=ck99":
            return DL.FakeResp(dict(ans, error={"message": "Not authenticated", "code": 1}))
        if m == "web.connected":
            return DL.FakeResp(dict(ans, result=True))
        if m == "core.get_config_values":
            return DL.FakeResp(dict(ans, result={"stop_seed_at_ratio": False, "stop_seed_ratio": 2.0,
                                                 "remove_seed_at_ratio": False, "share_ratio_limit": 2.0}))
        if m == "label.get_labels":
            return DL.FakeResp(dict(ans, result=self.labels))
        if m == "core.get_torrent_status":
            return DL.FakeResp(dict(ans, result={"file_priorities": self.prios.get(p[0], []),
                                                 "is_finished": p[0] in self.finished}))
        if m == "label.get_options":
            return DL.FakeResp(dict(ans, result=self.options.get(p[0], {
                "apply_move_completed": False, "move_completed": False, "apply_queue": False,
                "stop_at_ratio": False, "remove_at_ratio": False})))
        self.writes.append((m, p))
        # Deluge 2.2.0: a remove answers true, every other write null
        return DL.FakeResp(dict(ans, result=self.removed if m == "core.remove_torrent" else None))


def de_client(fake):
    return T.DelugeClient("http://deluge:8112", password=PW, opener=DL.FakeOpener(fake))


class FakeRt:
    """rTorrent 0.16.28's XML-RPC through /RPC2: d.multicall2 rows (labels), every other call recorded"""

    def __init__(self, labels=("radarr", "sonarr"), raws=None):
        self.labels, self.writes = labels, []
        self.raws = raws or {lb: urllib.parse.quote(lb) for lb in labels}      # custom1 as stored
        self.custom5 = ""
        self.erased = {"~_delete_tied": "d.delete_tied=", "!_download_list": "ui.unfocus_download="}
        self.fail_at = None                     # the nth write call (0-based) answers with a fault

    def __call__(self, req):
        params, method = xmlrpc.client.loads(req.data)
        if method == "d.multicall2":
            n = len(params) - 2
            rows = []
            for i, lb in enumerate(self.labels):
                r = [0] * n
                r[0], r[8] = f"{i:040X}", self.raws[lb]
                rows.append(r)
            ans = rows
        elif method == "d.custom5":
            ans = self.custom5
        elif method == "method.get":
            ans = self.erased
        else:
            if self.fail_at is not None and len(self.writes) == self.fail_at:
                self.writes.append(("FAULT", params))
                return DL.FakeResp(xmlrpc.client.dumps(xmlrpc.client.Fault(-501, "Could not find info-hash."),
                                                       methodresponse=True).encode())
            self.writes.append((method, params))
            ans = 0
        return DL.FakeResp(xmlrpc.client.dumps((ans,), methodresponse=True).encode())


def rt_client(fake):
    return T.RTorrentClient("http://rutorrent/RPC2", user="u", password=PW, opener=DL.FakeOpener(fake))


def journal(tmp):
    return T._ActJournal(os.path.join(tmp, "journals", "actions-20261211.jsonl"), "test")


def jrows(tmp):
    with open(os.path.join(tmp, "journals", "actions-20261211.jsonl")) as fh:
        return [json.loads(x) for x in fh]


# ----------------------------------------------------------------- the exact shapes
class TrShapes(unittest.TestCase):
    def test_each_shape_allowed(self):
        ok = [("torrent-remove", {"ids": [H1, H2], "delete-local-data": True}),
              ("torrent-remove", {"ids": [H1], "delete-local-data": False}),
              ("torrent-stop", {"ids": [H1, H2]}), ("torrent-start", {"ids": [H1]}),
              ("torrent-verify", {"ids": [H1]}),
              ("torrent-set", {"ids": [H1], "labels": ["radarr", "tracker.example.org"]}),
              ("torrent-set", {"ids": [H1], "files-unwanted": [2, 3]}),
              ("torrent-set", {"ids": [H1], "files-wanted": [2]}),
              ("torrent-set", {"ids": [H1], "seedRatioMode": 2, "seedIdleMode": 2}),
              ("torrent-set", {"ids": [H1], "seedRatioMode": 1, "seedRatioLimit": 1.5, "seedIdleMode": 0}),
              ("torrent-set", {"ids": [H1], "seedRatioMode": 0, "seedIdleMode": 1, "seedIdleLimit": 30})]
        for m, a in ok:
            self.assertEqual(T.tr_write_refusal(m, a, 20), "", (m, a))

    def test_everything_else_refused(self):
        bad = [("session-set", {"seedRatioLimit": 1}), ("torrent-add", {"filename": "x"}),
               ("torrent-set-location", {"ids": [H1], "location": "/x"}), ("torrent-rename-path", {"ids": [H1]}),
               ("torrent-remove", {"ids": [H1]}),                                   # delete-local-data missing
               ("torrent-remove", {"ids": [H1], "delete-local-data": "true"}),      # a string, not a bool
               ("torrent-remove", {"ids": [H1], "delete-local-data": False, "x": 1}),
               ("torrent-remove", {"ids": "all", "delete-local-data": False}),
               ("torrent-remove", {"ids": [], "delete-local-data": False}),
               ("torrent-remove", {"ids": [H1, H1], "delete-local-data": False}),
               ("torrent-remove", {"ids": [1], "delete-local-data": False}),
               ("torrent-stop", {"ids": ["recently-active"]}),
               ("torrent-verify", {"ids": [H1, H2]}),                                # one torrent
               ("torrent-set", {"ids": [H1, H2], "labels": ["x"]}),
               ("torrent-set", {"ids": [H1], "labels": ["a,b"]}),
               ("torrent-set", {"ids": [H1], "labels": [" x"]}),
               ("torrent-set", {"ids": [H1], "labels": ["x", "x"]}),
               ("torrent-set", {"ids": [H1], "labels": [f"l{i}" for i in range(21)]}),
               ("torrent-set", {"ids": [H1], "labels": ["x"], "files-wanted": [1]}),
               ("torrent-set", {"ids": [H1], "files-unwanted": []}),
               ("torrent-set", {"ids": [H1], "files-unwanted": ["1"]}),
               ("torrent-set", {"ids": [H1], "files-unwanted": [True]}),
               ("torrent-set", {"ids": [H1], "location": "/x"}),
               ("torrent-set", {"ids": [H1], "seedRatioMode": 3, "seedIdleMode": 2}),
               ("torrent-set", {"ids": [H1], "seedRatioMode": 1, "seedIdleMode": 2}),          # limit missing
               ("torrent-set", {"ids": [H1], "seedRatioMode": 2, "seedRatioLimit": 1, "seedIdleMode": 2}),
               ("torrent-set", {"ids": [H1], "seedRatioMode": 1, "seedRatioLimit": -1, "seedIdleMode": 2}),
               ("torrent-set", {"ids": [H1], "seedRatioMode": 0, "seedIdleMode": 1, "seedIdleLimit": 1.5}),
               ("torrent-set", {"ids": [H1], "seedRatioMode": True, "seedIdleMode": 2})]
        for m, a in bad:
            self.assertTrue(T.tr_write_refusal(m, a, 20), (m, a))

    def test_caps(self):
        hs = [f"{i:040x}" for i in range(3)]
        self.assertIn("more torrents", T.tr_write_refusal("torrent-remove", {"ids": hs, "delete-local-data": False}, 2))
        hs = [f"{i:040x}" for i in range(101)]
        self.assertIn("more torrents", T.tr_write_refusal("torrent-stop", {"ids": hs}, 1000))   # the hard max holds
        self.assertIn("file indexes", T.tr_write_refusal("torrent-set", {"ids": [H1], "files-unwanted": list(
            range(T.QB_FILE_IDS_MAX + 1))}, 20))


class DeShapes(unittest.TestCase):
    def test_each_shape_allowed(self):
        ok = [("core.remove_torrent", [H1, True]), ("core.remove_torrent", [H1, False]),
              ("core.pause_torrent", [[H1, H2]]), ("core.resume_torrent", [[H1]]), ("core.force_recheck", [[H1]]),
              ("core.set_torrent_options", [[H1], {"stop_at_ratio": False}]),
              ("core.set_torrent_options", [[H1], {"stop_at_ratio": True, "stop_ratio": 1.5}]),
              ("core.set_torrent_options", [[H1], {"file_priorities": [0, 4, 7, 1]}]),
              ("label.set_torrent", [H1, "radarr-seeding"])]
        for m, p in ok:
            self.assertEqual(T.de_write_refusal(m, p, 20), "", (m, p))

    def test_everything_else_refused(self):
        bad = [("core.remove_torrents", [[H1], True]), ("core.set_config", [{}]), ("label.add", ["x"]),
               ("core.move_storage", [[H1], "/x"]), ("web.connect", ["h"]), ("core.add_torrent_url", ["u", {}]),
               ("core.remove_torrent", [H1]), ("core.remove_torrent", [H1, "true"]), ("core.remove_torrent", [H1, 1]),
               ("core.remove_torrent", ["all", False]), ("core.remove_torrent", [[H1], False]),
               ("core.pause_torrent", [H1]), ("core.pause_torrent", [[H1, H1]]), ("core.pause_torrent", [[]]),
               ("core.force_recheck", [[H1, H2]]),
               ("core.set_torrent_options", [[H1, H2], {"stop_at_ratio": False}]),
               ("core.set_torrent_options", [[H1], {"stop_at_ratio": True}]),
               ("core.set_torrent_options", [[H1], {"stop_at_ratio": False, "stop_ratio": 2}]),
               ("core.set_torrent_options", [[H1], {"stop_at_ratio": True, "stop_ratio": "2"}]),
               ("core.set_torrent_options", [[H1], {"remove_at_ratio": True}]),
               ("core.set_torrent_options", [[H1], {"move_completed": True}]),
               ("core.set_torrent_options", [[H1], {"file_priorities": [8]}]),
               ("core.set_torrent_options", [[H1], {"file_priorities": []}]),
               ("core.set_torrent_options", [[H1], {"stop_at_ratio": False, "file_priorities": [1]}]),
               ("label.set_torrent", [H1, ""]), ("label.set_torrent", [H1, "Radarr"]),
               ("label.set_torrent", [H1, "../x"]), ("label.set_torrent", [H1])]
        for m, p in bad:
            self.assertTrue(T.de_write_refusal(m, p, 20), (m, p))

    def test_caps(self):
        hs = [f"{i:040x}" for i in range(3)]
        self.assertIn("more torrents", T.de_write_refusal("core.pause_torrent", [hs], 2))
        self.assertIn("more torrents", T.de_write_refusal("core.pause_torrent", [[f"{i:040x}" for i in range(101)]],
                                                          1000))


class RtShapes(unittest.TestCase):
    HU = H1.upper()

    def test_each_shape_allowed(self):
        ok = [("d.erase", [self.HU]), ("d.stop", [self.HU]), ("d.close", [self.HU]), ("d.start", [self.HU]),
              ("d.check_hash", [self.HU]), ("d.custom1.set", [self.HU, "radarr%20seeding"]),
              ("f.priority.set", [f"{self.HU}:f3", 0]), ("f.priority.set", [f"{self.HU}:f0", 2]),
              ("d.update_priorities", [self.HU])]
        for m, p in ok:
            self.assertEqual(T.rt_write_refusal(m, p), "", (m, p))

    def test_everything_else_refused(self):
        bad = [("execute.throw", ["rm", "-rf", "/"]), ("d.delete_tied", [self.HU]), ("d.directory.set", [self.HU, "/"]),
               ("d.custom2.set", [self.HU, "x"]), ("d.multicall2", ["", "main", "d.erase="]),
               ("system.multicall", [[]]), ("load.start", ["", "http://x"]), ("method.set_key", ["event", "x", "y"]),
               ("d.erase", [H1]),                         # rTorrent's hashes are upper case
               ("d.erase", [self.HU, "x"]), ("d.erase", []), ("d.erase", [1]), ("d.erase", ["all"]),
               ("d.custom1.set", [self.HU, "a\nb"]), ("d.custom1.set", [self.HU, "a,b"]), ("d.custom1.set", [self.HU, ""]),
               ("d.custom1.set", [self.HU]), ("d.custom1.set", [self.HU, "$d.erase="]),
               ("f.priority.set", [f"{self.HU}:f3", 3]), ("f.priority.set", [f"{self.HU}:f3", "0"]),
               ("f.priority.set", [self.HU, 0]), ("f.priority.set", [f"{self.HU}:p3", 0]),
               ("f.priority.set", [f"{self.HU}:f3", True])]
        for m, p in bad:
            self.assertTrue(T.rt_write_refusal(m, p), (m, p))


# ----------------------------------------------------------------- the writers
class _Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


class TrWriter(_Tmp):
    def setUp(self):
        super().setUp()
        self.fake = FakeTr({H1: {"labels": ["radarr"]}, H2: {"labels": []}})
        self.fake.journal_path = os.path.join(self.tmp, "journals", "actions-20261211.jsonl")
        self.w = T.TransmissionWriter(tr_client(self.fake), journal(self.tmp), 20)

    def test_journal_before_send_no_password(self):
        self.w.write("torrents/delete", {"hashes": f"{H1}|{H2}", "deleteFiles": "true"},
                     T.qbit_summary({"hash": H1, "name": "N", "client_kind": "transmission"}))
        self.assertEqual(self.fake.journal_at_send, [["attempt"]])
        self.assertEqual(self.fake.writes[0][:2], ("torrent-remove", {"ids": [H1, H2], "delete-local-data": True}))
        text = json.dumps(jrows(self.tmp))
        self.assertNotIn(PW, text)
        self.assertNotIn("SID1", text)
        rows = jrows(self.tmp)
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["qbit"]["client"], "transmission")
        self.assertEqual(rows[0]["inst"] if "inst" in rows[0] else rows[0].get("instance", "transmission"),
                         "transmission")

    def test_each_operation(self):
        cases = [("torrents/recheck", {"hashes": H1}, ("torrent-verify", {"ids": [H1]})),
                 ("torrents/filePrio", {"hash": H1, "id": "2|3", "priority": "0"},
                  ("torrent-set", {"ids": [H1], "files-unwanted": [2, 3]})),
                 ("torrents/filePrio", {"hash": H1, "id": "2", "priority": "1"},
                  ("torrent-set", {"ids": [H1], "files-wanted": [2]})),
                 ("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "-1",
                                              "inactiveSeedingTimeLimit": "-1"},
                  ("torrent-set", {"ids": [H1], "seedRatioMode": 2, "seedIdleMode": 2})),
                 ("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "1.5", "seedingTimeLimit": "-1",
                                              "inactiveSeedingTimeLimit": "-2"},
                  ("torrent-set", {"ids": [H1], "seedRatioMode": 1, "seedRatioLimit": 1.5, "seedIdleMode": 0}))]
        for op, p, want in cases:
            self.w.write(op, p, {})
            self.assertEqual(self.fake.writes[-1][:2], want, op)

    def test_stop_start_only_for_the_pause_jobs(self):
        with self.assertRaises(PermissionError):
            self.w.write("torrents/stop", {"hashes": H1}, {})
        w = T.TransmissionWriter(tr_client(self.fake), journal(self.tmp), 20, pause_ok="space")
        w.write("torrents/stop", {"hashes": f"{H1}|{H2}"}, {})
        w.write("torrents/start", {"hashes": H1}, {})
        self.assertEqual([x[:2] for x in self.fake.writes], [("torrent-stop", {"ids": [H1, H2]}),
                                                              ("torrent-start", {"ids": [H1]})])

    def test_labels_read_again_and_only_the_tag_changes(self):
        self.fake.ts[H1]["labels"] = ["radarr", "other"]               # changed since any snapshot
        self.w.write("torrents/addTags", {"hashes": H1, "tags": "tracker.example.org"}, {})
        self.assertEqual(self.fake.writes[-1][1]["labels"], ["radarr", "other", "tracker.example.org"])
        self.w.write("torrents/removeTags", {"hashes": H1, "tags": "tracker.example.org"}, {})
        self.assertEqual(self.fake.writes[-1][1]["labels"], ["radarr", "other"])

    def test_no_label_refused_first_label_kept(self):
        with self.assertRaises(T.QbitError):                         # no label: a tag would read as its category
            self.w.write("torrents/addTags", {"hashes": H2, "tags": "x"}, {})
        with self.assertRaises(T.QbitError):                         # its first label is its category
            self.w.write("torrents/removeTags", {"hashes": H1, "tags": "radarr"}, {})
        with self.assertRaises(T.QbitError):
            self.w.write("torrents/removeTags", {"hashes": H1, "tags": "nope"}, {})
        self.fake.ts[H1]["labels"] = ["mine", "radarr"]             # 1.1.8: the arrs' label counts wherever it is
        cl = tr_client(self.fake)
        cl.arr_categories = ("Radarr",)
        w = T.TransmissionWriter(cl, journal(self.tmp), 20)
        for tag in ("mine", "radarr"):
            with self.assertRaises(T.QbitError):
                w.write("torrents/removeTags", {"hashes": H1, "tags": tag}, {})
        self.assertEqual(self.fake.writes, [])

    def test_what_it_cant_do_is_refused(self):
        for op, p in (("torrents/setCategory", {"hashes": H1, "category": "x"}),
                      ("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "60",
                                                   "inactiveSeedingTimeLimit": "-1"}),
                      ("torrents/filePrio", {"hash": H1, "id": "1", "priority": "7"}),
                      ("torrents/addTags", {"hashes": f"{H1}|{H2}", "tags": "x"}),
                      ("torrents/delete", {"hashes": H1, "deleteFiles": "yes"}),
                      ("torrents/delete", {"hashes": H1, "deleteFiles": "true", "x": "1"}),
                      ("app/setPreferences", {"json": "{}"}), ("torrents/recheck", {"hashes": f"{H1}|{H2}"})):
            with self.assertRaises(PermissionError, msg=op):
                self.w.write(op, p, {})
        self.assertEqual(self.fake.writes, [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "journals", "actions-20261211.jsonl")))

    def test_an_answer_that_isnt_success_is_journaled_error(self):
        self.fake.fail = "torrent not found"
        with self.assertRaises(T.QbitError):
            self.w.write("torrents/recheck", {"hashes": H1}, {})
        self.assertEqual([r["phase"] for r in jrows(self.tmp)], ["attempt", "error"])

    def test_no_answer_is_unknown(self):
        def boom(req):
            if req.get_header("X-transmission-session-id") != "SID1":
                raise DL.http_error(req, 409, {"X-Transmission-Session-Id": "SID1"})
            raise OSError("reset")
        w = T.TransmissionWriter(tr_client(boom), journal(self.tmp), 20)
        with self.assertRaises(T.QbitError) as e:
            w.write("torrents/recheck", {"hashes": H1}, {})
        self.assertIn("no answer", str(e.exception))
        self.assertEqual([r["phase"] for r in jrows(self.tmp)], ["attempt", "unknown"])

    def test_reader_still_refuses_writes(self):
        cl = tr_client(self.fake)
        for m in ("torrent-remove", "torrent-set", "torrent-stop"):
            with self.assertRaises(PermissionError):
                cl.call(m, ids=[H1])


class DeWriter(_Tmp):
    def setUp(self):
        super().setUp()
        self.fake = FakeDe(prios={H1: [4, 4, 4, 1]})
        self.w = T.DelugeWriter(de_client(self.fake), journal(self.tmp), 20)

    def test_a_remove_deluge_didnt_confirm_is_never_done(self):
        """1.1.6 (X1-6): Deluge 2.2.0 answers true; false (or nothing) isn't proof"""
        for ans in (False, None):
            self.fake.removed = ans
            n = len(self.w.sent)
            with self.assertRaisesRegex(T.TorrentClientError, "didn't say"):
                self.w.write("torrents/delete", {"hashes": H1, "deleteFiles": "true"}, {"hashes": [H1]})
            self.assertEqual(len(self.w.sent), n)
            self.assertEqual([r["phase"] for r in jrows(self.tmp)][-2:], ["attempt", "unknown"])

    def test_each_operation(self):
        self.w.write("torrents/delete", {"hashes": f"{H1}|{H2}", "deleteFiles": "true"}, {})
        self.w.write("torrents/recheck", {"hashes": H1}, {})
        self.w.write("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "-1",
                                                 "inactiveSeedingTimeLimit": "-1"}, {})
        self.w.write("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "1.5", "seedingTimeLimit": "-1",
                                                 "inactiveSeedingTimeLimit": "-1"}, {})
        self.assertEqual(self.fake.writes, [
            ("core.remove_torrent", [H1, True]), ("core.remove_torrent", [H2, True]),
            ("core.force_recheck", [[H1]]), ("core.set_torrent_options", [[H1], {"stop_at_ratio": False}]),
            ("core.set_torrent_options", [[H1], {"stop_at_ratio": True, "stop_ratio": 1.5}])])
        self.assertNotIn(PW, json.dumps(jrows(self.tmp)))
        self.assertNotIn("ck99", json.dumps(jrows(self.tmp)))

    def test_file_priorities_whole_list_read_again(self):
        self.w.write("torrents/filePrio", {"hash": H1, "id": "2|3", "priority": "0"}, {})
        self.assertEqual(self.fake.writes[-1], ("core.set_torrent_options", [[H1], {"file_priorities": [4, 4, 0, 0]}]))
        self.fake.prios[H1] = [4, 1, 0, 0]                            # someone changed file 1 since
        self.w.write("torrents/filePrio", {"hash": H1, "id": "2", "priority": "4"}, {})
        self.assertEqual(self.fake.writes[-1][1][1]["file_priorities"], [4, 1, 4, 0])
        with self.assertRaises(T.QbitError):                         # an index it doesn't have
            self.w.write("torrents/filePrio", {"hash": H1, "id": "9", "priority": "0"}, {})

    def test_a_skipped_file_wanted_again_only_while_unfinished(self):
        self.fake.prios[H1] = [4, 0]
        self.fake.finished.add(H1)
        n = len(self.fake.writes)
        with self.assertRaises(T.QbitError) as e:                     # Deluge 2.2 would leave it unremovable
            self.w.write("torrents/filePrio", {"hash": H1, "id": "1", "priority": "4"}, {})
        self.assertIn("Deluge 2.2", str(e.exception))
        self.assertEqual(len(self.fake.writes), n)
        self.w.write("torrents/filePrio", {"hash": H1, "id": "0", "priority": "0"}, {})   # skipping is fine
        self.fake.finished.clear()
        self.fake.prios[H1] = [4, 0]
        self.w.write("torrents/filePrio", {"hash": H1, "id": "1", "priority": "4"}, {})
        self.assertEqual(self.fake.writes[-1][1][1]["file_priorities"], [4, 4])

    def test_labels_existing_only_and_only_for_qbit_category(self):
        with self.assertRaises(PermissionError):
            self.w.write("torrents/setCategory", {"hashes": H1, "category": "seeding"}, {})
        w = T.DelugeWriter(de_client(self.fake), journal(self.tmp), 20, category_ok=True)
        w.write("torrents/setCategory", {"hashes": H1, "category": "seeding"}, {})
        self.assertEqual(self.fake.writes[-1], ("label.set_torrent", [H1, "seeding"]))
        with self.assertRaises(T.QbitError):
            w.write("torrents/setCategory", {"hashes": H1, "category": "new-one"}, {})
        self.assertEqual(len(self.fake.writes), 1)

    def test_what_it_cant_do_is_refused(self):
        for op, p in (("torrents/addTags", {"hashes": H1, "tags": "x"}),
                      ("torrents/removeTags", {"hashes": H1, "tags": "x"}),
                      ("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "-2", "seedingTimeLimit": "-1",
                                                   "inactiveSeedingTimeLimit": "-1"}),
                      ("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "60",
                                                   "inactiveSeedingTimeLimit": "-1"}),
                      ("torrents/stop", {"hashes": H1})):
            with self.assertRaises(PermissionError, msg=op):
                self.w.write(op, p, {})
        self.assertEqual(self.fake.writes, [])

    def test_pause(self):
        w = T.DelugeWriter(de_client(self.fake), journal(self.tmp), 20, pause_ok=True)
        w.write("torrents/stop", {"hashes": f"{H1}|{H2}"}, {})
        w.write("torrents/resume", {"hashes": H1}, {})
        # 1.2.10 (H6-2): a call a torrent, not one with the whole list
        self.assertEqual(self.fake.writes, [("core.pause_torrent", [[H1]]), ("core.pause_torrent", [[H2]]),
                                            ("core.resume_torrent", [[H1]])])

    def test_reader_still_refuses_writes(self):
        cl = de_client(self.fake)
        for m in ("core.remove_torrent", "label.set_torrent", "core.set_torrent_options"):
            with self.assertRaises(PermissionError):
                cl.call(m, H1)


class RtWriter(_Tmp):
    def setUp(self):
        super().setUp()
        self.fake = FakeRt(labels=("radarr", "radarr seeding"))
        self.w = T.RTorrentWriter(rt_client(self.fake), journal(self.tmp), 20)
        self.HU = H1.upper()

    def test_each_operation(self):
        self.w.write("torrents/delete", {"hashes": f"{H1}|{H2}", "deleteFiles": "false"}, {})
        self.w.write("torrents/recheck", {"hashes": H1}, {})
        self.w.write("torrents/filePrio", {"hash": H1, "id": "0|2", "priority": "0"}, {})
        self.assertEqual(self.fake.writes, [
            ("d.erase", (self.HU,)), ("d.erase", (H2.upper(),)), ("d.check_hash", (self.HU,)),
            ("f.priority.set", (f"{self.HU}:f0", 0)), ("f.priority.set", (f"{self.HU}:f2", 0)),
            ("d.update_priorities", (self.HU,))])

    def test_never_deletes_files(self):
        with self.assertRaises(PermissionError) as e:
            self.w.write("torrents/delete", {"hashes": H1, "deleteFiles": "true"}, {})
        self.assertIn("can't delete files", str(e.exception))
        self.assertEqual(self.fake.writes, [])

    def test_stop_is_stop_and_close_start_is_start(self):
        w = T.RTorrentWriter(rt_client(self.fake), journal(self.tmp), 20, pause_ok=True)
        w.write("torrents/stop", {"hashes": H1}, {})
        w.write("torrents/start", {"hashes": H1}, {})
        self.assertEqual(self.fake.writes, [("d.stop", (self.HU,)), ("d.close", (self.HU,)), ("d.start", (self.HU,))])

    def test_erase_only_when_it_cant_delete_files(self):
        self.w.write("torrents/delete", {"hashes": H1, "deleteFiles": "false"}, {})
        self.assertEqual(self.fake.writes, [("d.erase", (self.HU,))])
        hist = ('execute.nothrow={sh,-c,\\"$0\\" \\"$@\\" </dev/null >/dev/null 2>&1 &,php,'
                '/var/www/rutorrent/plugins/history/update.php,3,$d.name=,$d.size_bytes=,rtorrent}')
        self.fake.erased["thistory"] = hist                       # ruTorrent's history plugin: fine
        self.w.write("torrents/delete", {"hashes": H1, "deleteFiles": "false"}, {})
        self.assertEqual(len(self.fake.writes), 2)
        for setup in (lambda f: setattr(f, "custom5", "1"),
                      lambda f: f.erased.update(rm="execute=rm,-rf,--,$d.base_path="),
                      lambda f: f.erased.update(erasedata0="d.open= ; branch=d.custom5=,..."),
                      lambda f: f.erased.update(x=["cat="]),
                      lambda f: f.erased.update(thistory=hist.replace(",3,", ",3,$execute=rm,-rf,/,")),
                      lambda f: setattr(f, "erased", "?")):
            self.fake = FakeRt(labels=("radarr", "radarr seeding"))
            setup(self.fake)
            w = T.RTorrentWriter(rt_client(self.fake), journal(self.tmp), 20)
            with self.assertRaises(T.QbitError) as e:
                w.write("torrents/delete", {"hashes": H1, "deleteFiles": "false"}, {})
            self.assertIn("erase", str(e.exception).lower() + "erase")
            self.assertEqual([m for m, _ in self.fake.writes], [], setup)

    def test_reader_reads_only_these_two_shapes(self):
        cl = rt_client(self.fake)
        self.assertEqual(cl.call("d.custom5", self.HU), "")
        for m, p in (("d.custom5", (H1,)), ("d.custom5", (self.HU, "x")), ("method.get", ("", "event.download.inserted")),
                     ("method.get", ("", "event.download.erased", "x"))):
            with self.assertRaises(PermissionError, msg=(m, p)):
                cl.call(m, *p)

    def test_partial_stop_keeps_what_landed(self):
        self.fake.fail_at = 4                                     # d.stop+d.close of H1 and H2 land; H3's d.stop doesn't
        w = T.RTorrentWriter(rt_client(self.fake), journal(self.tmp), 20, pause_ok=True)
        rows = {h: {"name": h[:4]} for h in (H1, H2, H3)}
        sent, failed = T._mover_send(w, "torrents/stop", [H1, H2, H3], "mover-pause", rows, "b1")
        self.assertEqual((sent, failed), ([H1, H2], [H3]))
        ok = [r for r in jrows(self.tmp) if r["phase"] == "ok"]
        self.assertEqual(len(ok), 1)
        self.assertEqual(ok[0]["qbit"]["hashes"], [H1, H2])
        self.assertIn("partly sent", ok[0]["error"])

    def test_partial_file_priorities_seen_by_undo(self):
        self.fake.fail_at = 1                                     # file 0 lands, file 2 doesn't
        summ = {"hash": H1, "files": [[0, 1, "a"], [2, 1, "b"]]}
        with self.assertRaises(T.TorrentPartialError):
            self.w.write("torrents/filePrio", {"hash": H1, "id": "0|2", "priority": "0"}, summ)
        ok = [r for r in jrows(self.tmp) if r["phase"] == "ok"]
        self.assertEqual(ok[0]["qbit"]["files"], [[0, 1, "a"]])  # journal_rows (Undo) finds what changed
        self.assertEqual([q["files"] for _, q in T.journal_rows(os.path.join(self.tmp, "journals"), "qbit")],
                         [[[0, 1, "a"]]])

    def test_labels_written_as_stored(self):
        self.fake = FakeRt(labels=("radarr", "tv sonarr"), raws={"radarr": "radarr", "tv sonarr": "tv sonarr"})
        w = T.RTorrentWriter(rt_client(self.fake), journal(self.tmp), 20, category_ok=True)
        w.write("torrents/setCategory", {"hashes": H1, "category": "tv sonarr"}, {})   # as the arr wrote it
        self.assertEqual(self.fake.writes[-1], ("d.custom1.set", (self.HU, "tv sonarr")))
        self.fake.raws["tv sonarr"] = "tv%20sonarr"
        w.write("torrents/setCategory", {"hashes": H1, "category": "tv%20sonarr"}, {})  # Undo: a stored value as is
        self.assertEqual(self.fake.writes[-1], ("d.custom1.set", (self.HU, "tv%20sonarr")))

    def test_label_url_encoded_existing_only(self):
        w = T.RTorrentWriter(rt_client(self.fake), journal(self.tmp), 20, category_ok=True)
        w.write("torrents/setCategory", {"hashes": H1, "category": "radarr seeding"}, {})
        self.assertEqual(self.fake.writes[-1], ("d.custom1.set", (self.HU, "radarr%20seeding")))
        with self.assertRaises(T.QbitError):
            w.write("torrents/setCategory", {"hashes": H1, "category": "brand-new"}, {})

    def test_what_it_cant_do_is_refused(self):
        for op, p in (("torrents/addTags", {"hashes": H1, "tags": "x"}),
                      ("torrents/setShareLimits", {"hashes": H1, "ratioLimit": "-1", "seedingTimeLimit": "-1",
                                                   "inactiveSeedingTimeLimit": "-1"}),
                      ("torrents/filePrio", {"hash": H1, "id": "1", "priority": "6"})):
            with self.assertRaises(PermissionError, msg=op):
                self.w.write(op, p, {})
        self.assertEqual(self.fake.writes, [])

    def test_reader_still_refuses_writes(self):
        cl = rt_client(self.fake)
        for m in ("d.erase", "d.stop", "d.custom1.set", "execute.throw"):
            with self.assertRaises(PermissionError):
                cl.call(m, self.HU)


# ----------------------------------------------------------------- the switches and the policy
class Switches(unittest.TestCase):
    def test_old_config_behaves_as_before(self):
        c = {"qbit": {"url": "http://q"}, "qbit_writes": {"enabled": True},
             "transmission": {"url": "http://t"}, "deluge": {"url": "http://d"}}
        conf = T.qbit_writes_conf(c)
        self.assertEqual(conf["kinds"], ("qbit",))
        self.assertTrue(conf["enabled"] and conf["any"])
        self.assertEqual(T.qbit_writes_conf({"qbit": {"url": "http://q"}})["kinds"], ())

    def test_each_client_its_own_switch(self):
        c = {"transmission": {"url": "http://t", "writes": True}, "deluge": {"url": "http://d", "writes": False},
             "rtorrent": {"url": "scgi://r:5000", "writes": "yes"}}
        conf = T.qbit_writes_conf(c)
        self.assertEqual(conf["kinds"], ("transmission",))
        self.assertFalse(conf["enabled"])                             # qBittorrent's stays off
        self.assertTrue(conf["any"])
        self.assertTrue([e for e in T.dl_client_conf_errors(c) if "rtorrent.writes" in e])
        self.assertTrue(T.mover_pause_conf(dict(c, qbit_writes={"mover_pause": {"enabled": True}}))["enabled"])

    def test_page_switches(self):
        for k in T.TORRENT_WRITE_KINDS:
            sw = f"{k}.writes"
            self.assertIn((k, "writes"), S.WRITER_SWITCH_KEYS)
            self.assertIn((k, "writes"), S.ROLLBACK_SWITCH_WORDS)
            mut, what = S.writer_switch_mutation({"switch": sw, "enabled": "on"}, {k: {"url": "http://x"}})
            c = {k: {"url": "http://x", "path_map": {"/a": "/b"}}}
            mut(c)
            self.assertEqual(c[k], {"url": "http://x", "path_map": {"/a": "/b"}, "writes": True})
            on = S.writer_switch_confirm_text(sw, "on", c)
            self.assertIn("Undo:", on)
            self.assertIn(S.CLIENT_SWITCH_LACKS[k][:20].replace("'", "&#x27;")[:10], on)
            self.assertIn("<b>Undo:</b> turn the buttons on again", S.writer_switch_confirm_text(sw, "off", c))
            self.assertTrue(S.page_switch_on(c, sw))
            self.assertEqual([x[0] for x in S.writers_turned_on({k: {"url": "x"}}, c)], [sw])
        self.assertIn("quarantine", S.writer_switch_confirm_text("rtorrent.writes", "on", {}))

    def test_card_shows_the_switch_once_set_up(self):
        html = S._integration_card("deluge", {"url": "http://d:8112"}, None, False, switches={"deluge.writes": False})
        self.assertIn("Turn Deluge buttons on…", html)
        html = S._integration_card("deluge", {}, None, False, switches={"deluge.writes": False})
        self.assertNotIn("Turn Deluge buttons on…", html)
        html = S._integration_card("deluge", {"url": "http://d:8112", "writes": True}, None, False,
                                   switches={"deluge.writes": True})
        self.assertIn("Deluge&#x27;s buttons", html.replace("'", "&#x27;"))

    def test_card_says_what_is_sent(self):
        off = S._integration_card("rtorrent", {"url": "http://r/RPC2"}, None, False, switches={"rtorrent.writes": False})
        self.assertIn("Only reads are sent until you turn its buttons on", off)
        on = S._integration_card("rtorrent", {"url": "http://r/RPC2", "writes": True}, None, False,
                                 switches={"rtorrent.writes": True})
        self.assertNotIn("Only reads are sent", on)
        self.assertIn("buttons are on", on)

    def test_jobs_need_a_client_that_can_do_them(self):
        need = lambda n, have: S.job_missing_app(n, set(have))  # noqa: E731
        for n in ("mover-pause", "space-pause"):
            self.assertIsNone(need(n, ["transmission"]))
        self.assertIsNone(need("qbit-tag", ["transmission"]))
        self.assertEqual(need("qbit-tag", ["deluge", "rtorrent"]), "qbit")
        self.assertIsNone(need("qbit-category", ["deluge"]))
        self.assertEqual(need("qbit-category", ["transmission"]), "qbit")
        self.assertIn("qBittorrent or Transmission", S.needs_app_html("qbit", S.JOB_NEEDS["qbit-tag"]))
        self.assertIn("a torrent client", S.needs_app_html("qbit", S.JOB_NEEDS["mover-pause"]))

    def test_never_a_card_field_or_import(self):
        for k in T.TORRENT_WRITE_KINDS:
            self.assertNotIn("writes", {f for f, *_ in S.INTEGRATION_EDITORS[k][1]})
            self.assertNotIn(k, T.IMPORT_BLOCKS)


# ----------------------------------------------------------------- checks per client
def row(h, kind, **kw):
    t = {"hash": h, "name": f"T {h[:4]}", "state": "stalledUP", "progress": 1.0, "category": "radarr",
         "tracker": "https://tracker.example.org/announce", "size": 4e9, "ratio": 2.5, "seeding_time": 3600,
         "ratio_limit": 1.0, "seeding_time_limit": -1, "inactive_seeding_time_limit": -1, "tags": "radarr",
         "save_path": "/data/torrents", "content_path": f"/data/torrents/T {h[:4]}", "private": False,
         "added_on": 100, "client_kind": kind}
    t.update(kw)
    return t


class Checks(unittest.TestCase):
    def ctx(self, **kw):
        return dict({"conf": T.qbit_writes_conf({}), "tracked": set(), "glob": None, "globs": {}, "qb": None,
                     "kinds": ("transmission", "deluge", "rtorrent")}, **kw)

    def test_what_each_client_lacks(self):
        snap = {"ok": True, "torrents": {}, "clients": {}}
        for kind, do in (("deluge", "qbit-tag-tracker"), ("rtorrent", "qbit-tag-obsolete"),
                         ("rtorrent", "qbit-unlimit-seed")):
            ok, why, _ = T.qbit_check(do, row(H1, kind), snap, self.ctx())
            self.assertFalse(ok)
            self.assertIn(T.DL_CLIENT_LABELS[kind], why)

    def test_writes_off_refused(self):
        ok, why, _ = T.qbit_check("qbit-recheck", row(H1, "deluge"), {"ok": True}, self.ctx(kinds=("qbit",)))
        self.assertFalse(ok)
        self.assertIn("writes are off", why)
        self.assertTrue(T.qbit_check("qbit-recheck", row(H1, "deluge"), {"ok": True}, self.ctx())[0])
        ok, why, _ = T.qbit_check("qbit-recheck", row(H1, "deluge", also_in=["qbit"]), {"ok": True}, self.ctx())
        self.assertFalse(ok)

    def test_rtorrent_remove_with_files_is_torrent_only_without_quarantine(self):
        snap = {"ok": True, "torrents": {}, "clients": {"rtorrent": rt_client(FakeRt())}}
        ok, why, extra = T.qbit_check("qbit-remove-done-files", row(H1, "rtorrent"), snap, self.ctx(glob=None))
        self.assertTrue(ok)
        self.assertFalse(extra["delete_files"])
        self.assertIn("can't delete files", why)

    def test_transmission_tag_needs_a_label(self):
        ok, why, _ = T.qbit_check("qbit-tag-tracker", row(H1, "transmission", tags=""), {"ok": True}, self.ctx())
        self.assertFalse(ok)
        self.assertIn("category", why)
        ok, _, extra = T.qbit_check("qbit-tag-tracker", row(H1, "transmission"), {"ok": True}, self.ctx())
        self.assertTrue(ok)
        self.assertEqual(extra["tags"], "tracker.example.org")

    def test_deluge_skip_files_any_priority_it_can_put_back(self):
        class Cl:
            def get(self, path, **kw):
                return [{"name": "M/m.mkv", "size": 9e9, "priority": 4}, {"name": "M/sample.mkv", "size": 10,
                                                                          "priority": 4},
                        {"name": "M/x.nfo", "size": 1, "priority": 0}]
        snap = {"ok": True, "clients": {"deluge": Cl()}}
        ok, _, extra = T.qbit_check("qbit-skip-files", row(H1, "deluge", progress=0.5), snap, self.ctx())
        self.assertTrue(ok)
        self.assertEqual(extra["files"], [(1, 4, "M/sample.mkv")])

    def test_seed_goal_from_the_clients_own_limits(self):
        snap = {"ok": True, "torrents": {}, "clients": {}}
        ok, why, _ = T.qbit_check("qbit-remove-done", row(H1, "deluge", ratio=0.5, ratio_limit=1.5), snap, self.ctx())
        self.assertFalse(ok)
        self.assertIn("seed goal", why)
        self.assertTrue(T.qbit_check("qbit-remove-done", row(H1, "deluge", ratio=1.6, ratio_limit=1.5), snap,
                                     self.ctx())[0])

    def test_leaving_a_deluge_label_never_brings_the_ratio_rule_back(self):
        """1.2.10: the Label plugin first undoes the old label, and one with queue settings of its own then gives the torrent
        Deluge's general stop and remove at a ratio"""
        plain = {"apply_move_completed": False, "move_completed": False, "apply_queue": False, "stop_at_ratio": False,
                 "remove_at_ratio": False}
        own = dict(plain, apply_queue=True)
        tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        t = row(H1, "deluge")
        with open(os.path.join(tmp, "T aaaa"), "w") as fh:
            fh.write("x")

        def move(old, rule, new=plain, category="radarr", progress=1.0):
            fake = FakeDe(options={"radarr": old, "seeding": new})
            cl = de_client(fake)
            cl.all_files = lambda: {H1: (t["save_path"], [(t["name"], 1, 1)])}
            real = cl.call

            def call(m, *a):
                if m == "core.get_config_values":
                    if isinstance(rule, Exception):
                        raise rule
                    return rule
                return real(m, *a)
            cl.call = call
            why = T.label_move_block(dict(t, category=category, progress=progress), {"ok": True, "torrents": {H1: t}, "clients": {"deluge": cl},
                                                                  "path_maps": {"deluge": {"/data/torrents": tmp}}}, "seeding")
            self.assertEqual(fake.writes, [])
            return why
        on, off = {"stop_seed_at_ratio": True, "stop_seed_ratio": 2.0}, {"stop_seed_at_ratio": False}
        self.assertIn("Deluge's general stop at a ratio would apply to it", move(own, on))
        for unread in ({}, None, {"stop_seed_at_ratio": None}):
            self.assertIn("general stop at a ratio", move(own, unread), unread)
        self.assertIn("can't be read", move(own, T.TorrentClientError("down")))
        self.assertIn("now can't be read", move("x", on))
        self.assertEqual(move(own, off), "")                     # harmless: these moves worked before and still do
        self.assertEqual(move(plain, on), "")
        self.assertEqual(move(own, on, category=""), "")         # no label to leave
        self.assertEqual(move(own, on, new=own), "")             # the new label's own settings say never
        # its own Move completed: Deluge's general one comes back, and moves an unfinished torrent once it is done
        moves = dict(plain, apply_move_completed=True, move_completed=True)
        off_, on_ = dict(off, move_completed=False), dict(off, move_completed=True)
        for rule in (on_, off, {}, None):                        # on, or not said
            self.assertIn("general Move completed would move it", move(moves, rule, progress=0.4), rule)
        self.assertIn("general Move completed", move(moves, on_, progress=None))
        self.assertEqual(move(moves, on_), "")                   # finished: it stays where it is
        self.assertEqual(move(moves, off_, progress=0.4), "")
        self.assertEqual(move(plain, on_, progress=0.4), "")
        self.assertEqual(move(moves, on_, progress=0.4, new=dict(plain, apply_move_completed=True)), "")     # the new one says never


class ReaderSeedFields(unittest.TestCase):
    def test_transmission_modes(self):
        f = T.TransmissionClient._limit
        self.assertEqual((f(0, 2.0), f(2, 2.0), f(1, 2.0), f(1, None), f(None, 1)), (-2, -1, 2.0, None, None))
        r = T.TransmissionClient._row({"hashString": H1.upper(), "name": "N", "percentDone": 1,
                                       "labels": ["radarr", "x"], "seedRatioMode": 1, "seedRatioLimit": 2.0,
                                       "seedIdleMode": 2, "seedIdleLimit": 30, "downloadDir": "/d"})
        self.assertEqual((r["tags"], r["ratio_limit"], r["seeding_time_limit"], r["inactive_seeding_time_limit"],
                          r["category"]), ("radarr, x", 2.0, -1, -1, "radarr"))

    def test_deluge_stop_ratio(self):
        r = T.DelugeClient._row(H1, {"name": "N", "state": "Seeding", "progress": 100, "total_size": 9,
                                     "stop_at_ratio": True, "stop_ratio": 1.5})
        self.assertEqual(r["ratio_limit"], 1.5)
        r = T.DelugeClient._row(H1, {"name": "N", "state": "Seeding", "progress": 100, "total_size": 9,
                                     "stop_at_ratio": False, "stop_ratio": 1.5})
        self.assertEqual(r["ratio_limit"], -1)

    def test_transmission_seed_prefs(self):
        p = tr_client(FakeTr()).seed_prefs()
        self.assertEqual((p["max_ratio_enabled"], p["max_ratio"], p["max_inactive_seeding_time_enabled"]),
                         (True, 0.5, False))
        t = {"ratio_limit": -2, "seeding_time_limit": -1, "inactive_seeding_time_limit": -1, "ratio": 0.6}
        self.assertTrue(T.qb_seed_limit_reached(t, p, time.time()))


# ----------------------------------------------------------------- the buttons end to end
class Act(_Tmp):
    """act_qbit against fake Transmission, Deluge and rTorrent clients, as the To fix page runs it"""

    def setUp(self):
        super().setUp()
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c.update(transmission={"url": "http://tr:9091", "writes": True},
                        deluge={"url": "http://deluge:8112", "writes": True},
                        rtorrent={"url": "http://rutorrent/RPC2", "writes": True},
                        qbit_writes={"max_per_confirm": 5})
        self.m.c["instances"] = {"radarr": dict(self.m.c["instances"]["radarr"])}
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.jpath = os.path.join(self.m.state_dir, "journals", "actions-20261211.jsonl")
        self.tr = FakeTr({H1: {"labels": ["radarr"]}})
        self.de = FakeDe(prios={H2: [4, 4]})
        self.rt = FakeRt()
        self.cls = {"transmission": tr_client(self.tr), "deluge": de_client(self.de), "rtorrent": rt_client(self.rt)}
        self.out = []

    def snap(self, *ts):
        return {"configured": True, "ok": True, "torrents": {t["hash"]: t for t in ts}, "clients": self.cls,
                "path_maps": {}, "torrent_roots": [], "label": "x", "arr_clients": {}}

    def act(self, do, target, snap, **kw):
        class Arr:
            def get(self, path):
                return {"records": [], "totalRecords": 0} if path.startswith("/queue") else \
                    {"startTime": "2020-01-01T00:00:00Z"} if path == "/system/status" else []
        args = argparse.Namespace(do=do, target=target, preview=kw.pop("preview", False),
                                  understood=kw.pop("understood", False))
        return T.act_qbit(self.m, args, self.jpath, lambda **r: self.out.append(r), snap=snap,
                          clients={"radarr": (Arr(), "radarr", "6")})

    def test_recheck_each_client(self):
        snap = self.snap(row(H1, "transmission"), row(H2, "deluge"), row(H3, "rtorrent"))
        for h in (H1, H2, H3):
            self.act("qbit-recheck", h, snap)
        self.assertEqual(self.tr.writes[0][:2], ("torrent-verify", {"ids": [H1]}))
        self.assertEqual(self.de.writes, [("core.force_recheck", [[H2]])])
        self.assertEqual(self.rt.writes, [("d.check_hash", (H3.upper(),))])

    def test_remove_done_mixed_clients_torrent_only(self):
        snap = self.snap(row(H1, "transmission"), row(H2, "deluge"), row(H3, "rtorrent"))
        self.act("qbit-remove-done", f"{H1},{H2},{H3}", snap)
        self.assertEqual(self.tr.writes[0][:2], ("torrent-remove", {"ids": [H1], "delete-local-data": False}))
        self.assertEqual(self.de.writes, [("core.remove_torrent", [H2, False])])
        self.assertEqual(self.rt.writes, [("d.erase", (H3.upper(),))])
        self.assertIn("Transmission + Deluge + rTorrent", self.out[-1]["message"])

    def test_deluges_unproven_remove_is_never_called_not_sent(self):
        self.de.removed = False
        snap = self.snap(row(H1, "transmission"), row(H2, "deluge"), row(H3, "rtorrent"))
        self.act("qbit-remove-done", f"{H1},{H2},{H3}", snap)
        msg = self.out[-1]["message"]
        self.assertIn("1 torrent done before it", msg)
        self.assertIn("may or may not have been removed: look in Deluge; 1 torrent not sent", msg)

    def test_a_client_whose_writes_are_off_is_left_alone(self):
        self.m.c["deluge"]["writes"] = False
        snap = self.snap(row(H1, "transmission"), row(H2, "deluge"))
        self.act("qbit-recheck", H1, snap)
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", H2, snap)
        self.assertEqual(self.de.writes, [])

    def test_all_off_sends_nothing(self):
        for k in T.TORRENT_WRITE_KINDS:
            self.m.c[k].pop("writes")
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", H1, self.snap(row(H1, "transmission")))
        self.assertEqual(self.tr.writes, [])

    def test_skip_files_and_undo_on_deluge(self):
        class Files:
            pass
        de = self.cls["deluge"]
        de.files = lambda h: [{"name": "M/m.mkv", "size": 9e9, "priority": 4},
                              {"name": "M/sample.mkv", "size": 10, "priority": 4}]
        snap = self.snap(row(H2, "deluge", progress=0.5))
        self.act("qbit-skip-files", H2, snap)
        self.assertEqual(self.de.writes[-1], ("core.set_torrent_options", [[H2], {"file_priorities": [4, 0]}]))
        self.de.prios[H2] = [4, 0]
        batch = self.out[-1]["batch"]
        self.act("qbit-undo", batch, snap)
        self.assertEqual(self.de.writes[-1], ("core.set_torrent_options", [[H2], {"file_priorities": [4, 4]}]))

    def test_tag_and_undo_on_transmission(self):
        snap = self.snap(row(H1, "transmission"))
        self.act("qbit-tag-tracker", H1, snap)
        self.assertEqual(self.tr.writes[-1][1]["labels"], ["radarr", "tracker.example.org"])
        self.act("qbit-undo", self.out[-1]["batch"], snap)
        self.assertEqual(self.tr.writes[-1][1]["labels"], ["radarr"])
        with open(self.jpath) as fh:
            j = [r for r in [json.loads(x) for x in fh] if r.get("phase") == "ok"]
        self.assertEqual([r["qbit"]["client"] for r in j], ["transmission", "transmission"])

    def test_unlimit_and_undo_on_transmission(self):
        t = row(H1, "transmission", private=True, ratio_limit=-2, inactive_seeding_time_limit=-2, ratio=0.1,
                last_activity=time.time())
        snap = self.snap(t)
        self.act("qbit-unlimit-seed", H1, snap)
        self.assertEqual(self.tr.writes[-1][1], {"ids": [H1], "seedRatioMode": 2, "seedIdleMode": 2})
        t.update(ratio_limit=-1, inactive_seeding_time_limit=-1)
        with unittest.mock.patch.object(T, "arrs_remove_completed", lambda model, kinds=("qbit",): False):
            self.act("qbit-undo", self.out[-1]["batch"], snap)
        self.assertEqual(self.tr.writes[-1][1], {"ids": [H1], "seedRatioMode": 0, "seedIdleMode": 0})

    def test_rtorrent_cant_unlimit_or_tag(self):
        snap = self.snap(row(H3, "rtorrent", private=True))
        for do in ("qbit-unlimit-seed", "qbit-tag-tracker"):
            with self.assertRaises(T.Abort):
                self.act(do, H3, snap)
        self.assertEqual(self.rt.writes, [])


class Candidates(unittest.TestCase):
    """torrent-audit's list behind the buttons: every client's rows, each with its client, only what it can do"""

    def test_rows_from_each_client(self):
        class Cl:
            def __init__(self, prefs):
                self.prefs = prefs

            def share_limits(self):
                return None

            def seed_prefs(self):
                return self.prefs

            def get(self, path, **kw):
                return []
        ts = [row(H1, "transmission", private=True, ratio_limit=-2, ratio=0.1),
              row(H2, "deluge"), row(H3, "rtorrent", private=True, ratio_limit=0.5, ratio=0.1)]
        snap = {"ok": True, "torrents": {t["hash"]: t for t in ts}, "path_maps": {}, "torrent_roots": [],
                "clients": {"transmission": Cl({"max_ratio_enabled": True, "max_ratio": 2.0}), "deluge": Cl({}),
                            "rtorrent": Cl(None)}}
        with unittest.mock.patch.object(T, "arr_queue_ids", lambda clients, model, **k: set()):
            out = T.qbit_candidates(snap, {}, T.qbit_writes_conf({"deluge": {"url": "x", "writes": True}}))
        self.assertEqual(out["kinds"], ["deluge"])
        self.assertEqual({r["hash"]: r.get("client") for r in out["tag_tracker"]}, {H1: "transmission"})
        self.assertEqual([r["hash"] for r in out["seed_limited"]], [H1])          # rTorrent can't, so not listed
        done = {r["hash"]: r for r in out["done_seeding"]}
        self.assertIn(H2, done)
        self.assertEqual(done[H2]["client"], "deluge")
        self.assertFalse(done.get(H3, {}).get("files_ok"))                          # rTorrent: never its files


class Signals(unittest.TestCase):
    """the tracker-status review (qBittorrent 5's 5 tracker error and 6 unreachable count as not working): an
    outage, where most of a tracker's torrents fail at once, tags nothing, and unreachable alone is never
    unregistered"""

    def trackers(self, status, msg):
        class Cl:
            def get(self, path, **kw):
                return [{"url": "https://t.example/announce", "status": status, "msg": msg}]
        return Cl()

    def test_unreachable_is_never_unregistered(self):
        for st in (4, 5, 6):
            self.assertEqual(T.qbit_unregistered(self.trackers(st, "Connection refused"), H1), "")
        for st in (4, 5):
            self.assertEqual(T.qbit_tracker_state(self.trackers(st, "timed out"), H1)[0], "error")
        # 6 (unreachable) is no tracker error signal at all, however few torrents the tracker has
        self.assertEqual(T.qbit_tracker_state(self.trackers(6, "timed out"), H1), ("", "", ""))
        cl = self.trackers(6, "Connection timed out")
        one = {H1: {"hash": H1, "name": "T", "tracker": "", "progress": 1, "state": "stalledUP"}}
        rows, _ = T.qbit_signals_scan({"torrents": one, "clients": {"qbit": cl}}, cl, T.signals_conf({}),
                                      {H1: {"err": 5}}, time.time())
        self.assertEqual(rows, [])
        self.assertTrue(T.qbit_unregistered(self.trackers(5, "Unregistered torrent"), H1))
        self.assertEqual(T.qbit_unregistered(self.trackers(3, "Unregistered torrent"), H1), "")   # updating

    def test_a_tracker_outage_tags_nothing(self):
        cl = self.trackers(4, "Connection timed out")
        ts = {f"{i:040x}": {"hash": f"{i:040x}", "name": f"T{i}", "tracker": "", "progress": 1, "state": "stalledUP"}
              for i in range(4)}
        sconf = T.signals_conf({})
        seen = {h: {"err": 5} for h in ts}
        rows, notes = T.qbit_signals_scan({"torrents": ts, "clients": {"qbit": cl}}, cl, sconf, seen, time.time())
        self.assertEqual([r for r in rows if r["signal"] == "tracker_error"], [])
        self.assertTrue(any("fail at once" in n for n in notes))
        one = dict(list(ts.items())[:1])                                    # one torrent of its tracker: tagged
        rows, _ = T.qbit_signals_scan({"torrents": one, "clients": {"qbit": cl}}, cl, sconf, {k: {"err": 5} for k in one},
                                      time.time())
        self.assertEqual([r["signal"] for r in rows], ["tracker_error"])

    def test_signals_tag_transmission_not_deluge(self):
        cl = self.trackers(4, "Connection refused")
        ts = {H1: dict(row(H1, "transmission", tracker=""), name="A"), H2: dict(row(H2, "deluge", tracker=""))}
        rows, _ = T.qbit_signals_scan({"torrents": ts, "clients": {"transmission": cl, "deluge": cl}}, None,
                                      T.signals_conf({}), {H1: {"err": 5}, H2: {"err": 5}}, time.time(),
                                      kinds=("transmission", "deluge"))
        self.assertEqual({r["hash"] for r in rows}, {H1})


class Pause(_Tmp):
    """mover-pause's and space-pause's stop and start in the other clients, and their Undo"""

    def setUp(self):
        super().setUp()
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c.update(deluge={"url": "http://deluge:8112", "writes": True},
                        qbit_writes={"space_pause": {"enabled": True, "pause_below_gb": 10, "resume_above_gb": 20}})
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.de = FakeDe()
        cl = de_client(self.de)
        self.rows = [{"hash": H1, "name": "D", "state": "downloading", "progress": 0.5, "save_path": "/d"},
                     {"hash": H2, "name": "U", "state": "stalledDL", "progress": 0.2,
                      "save_path": "/data/usenet/x"}]
        cl.get = lambda path, **kw: self.rows if path == "torrents/info" else {}
        self.readers = {"deluge": cl}

    def test_space_pause_stops_and_starts_deluge(self):
        T.space_pause_run(self.m, True, free=(5.0, "/d"), readers=self.readers)
        self.assertEqual(self.de.writes, [("core.pause_torrent", [[H1]])])          # never Usenet
        st = T.space_pause_load(self.m)
        self.assertEqual(st["paused"][H1]["client"], "deluge")
        self.rows[0]["state"] = "pausedDL"
        T.space_pause_run(self.m, True, free=(25.0, "/d"), readers=self.readers)
        self.assertEqual(self.de.writes[-1], ("core.resume_torrent", [[H1]]))
        self.assertEqual(T.space_pause_load(self.m)["paused"], {})

    def test_held_but_writes_turned_off_stays_held(self):
        T.space_pause_run(self.m, True, free=(5.0, "/d"), readers=self.readers)
        self.m.c["deluge"]["writes"] = False
        self.m.c["qbit"] = {"url": "http://q"}
        self.m.c["qbit_writes"]["enabled"] = True
        self.rows[0]["state"] = "pausedDL"
        T.space_pause_run(self.m, True, free=(25.0, "/d"), readers=self.readers,
                          qb=_FakeQbIdle())
        self.assertEqual(len(self.de.writes), 1)
        self.assertIn(H1, T.space_pause_load(self.m)["paused"])

    def test_report_only_without_apply(self):
        T.space_pause_run(self.m, False, free=(5.0, "/d"), readers=self.readers)
        self.assertEqual(self.de.writes, [])


class _FakeQbIdle:
    def get(self, path, **kw):
        return {"app/webapiVersion": "2.11.2", "torrents/info": []}.get(path, {})


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
