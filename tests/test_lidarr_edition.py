"""Lidarr's album editions (1.3.0, opt-1019): which edition a finished download is, and Import this edition…, the first write to an
album in Lidarr. The rule: docs/write-gates.md, "Import this edition". A made-up Lidarr on one local port, with the answers of a
real 3.1.6 (tried on a throwaway one). Offline. Run: python3 -m unittest tests.test_lidarr_edition -v"""
import copy
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

KEY = "0123456789abcdef0123456789abcdef"
NAMES = ["Copper Morning", "Slow Tide", "Window Seat", "Old Lanterns", "Last Ferry", "Bonus Rain", "Bonus Snow"]
SECS = [31, 37, 43, 34, 40, 46, 52]
DL = "hole_Paper Harbor - Quiet Engines (2019) [FLAC]_639341891440000000"
NOW = 1_790_000_000
NOT_ASKED = "Album release not requested"


class Lidarr:
    """one album (7) with its editions, one finished download of five tracks in the queue"""
    def __init__(self, editions=None):
        self.calls, self.gets, self.imports, self.reject, self.fail = [], [], True, {}, {}
        self.status = "completed"
        self.editions = editions or [(1, "deluxe", NAMES), (2, "", NAMES[:5]), (3, "Japan", NAMES[:6])]
        self.album = {"id": 7, "title": "Quiet Engines", "anyReleaseOk": False, "monitored": True, "duration": 283000,
                      "releases": [{"id": i, "albumId": 7, "title": "Quiet Engines", "trackCount": len(ns), "disambiguation": d,
                                    "format": "CD", "country": ["United States"], "monitored": n == 0}
                                   for n, (i, d, ns) in enumerate(self.editions)],
                      "statistics": {"trackFileCount": 0, "trackCount": 7}}
        self.files = [dict(path=f"/downloads/q/{n:02d} - {x}.flac", size=1000 + n, title=x, n=n, secs=s)
                      for n, (x, s) in enumerate(zip(NAMES[:5], SECS), 1)]
        self.rec = {"id": 55, "artistId": 1, "albumId": 7, "title": "Paper Harbor - Quiet Engines (2019) [FLAC]", "status": "completed",
                    "trackedDownloadStatus": "warning", "trackedDownloadState": "importFailed", "size": 5000, "sizeleft": 0,
                    "statusMessages": [{"title": "One or more tracks expected in this release were not imported or missing from the "
                                                 "release", "messages": []},
                                       {"title": "01 - Copper Morning.flac", "messages": [NOT_ASKED]}],
                    "downloadId": DL, "protocol": "TorrentDownloadProtocol", "downloadClient": "hole",
                    "album": {"title": "Quiet Engines"}, "artist": {"artistName": "Paper Harbor"}}
        self.dcs = [{"name": "hole", "removeCompletedDownloads": False}]
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def go(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                p = self.path.replace("/api/v1", "", 1)
                (me.gets if self.command == "GET" else me.calls).append(p if self.command == "GET" else
                                                                       (self.command, p, json.loads(raw) if raw else None))
                code, body = me.fail.get((self.command, p.split("?")[0])) or me.say(self.command, p, json.loads(raw) if raw else None)
                out = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
            do_GET = do_POST = do_PUT = do_DELETE = go
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def tracks(self, ed):
        return [{"id": ed * 100 + n, "albumId": 7, "title": x, "duration": s * 1000, "absoluteTrackNumber": n, "trackNumber": str(n),
                 "mediumNumber": 1} for n, (x, s) in enumerate(zip(next(ns for i, _, ns in self.editions if i == ed), SECS), 1)]

    def items(self):
        now = next(r["id"] for r in self.album["releases"] if r["monitored"])
        best = next((r["id"] for r in self.album["releases"] if r["trackCount"] == len(self.files)), now)
        by = {t["title"]: t for t in self.tracks(best)}
        return [{"path": f["path"], "name": f["title"], "size": f["size"], "artist": {"id": 1}, "album": {"id": 7}, "albumReleaseId": best,
                 "tracks": [by[f["title"]]] if f["title"] in by else [], "quality": {"quality": {"id": 6, "name": "FLAC"}, "revision": {"version": 1}},
                 "indexerFlags": 0, "downloadId": DL,
                 "rejections": [{"reason": x, "type": "permanent"} for x in ([NOT_ASKED] if best != now else []) + self.reject.get(f["n"], [])],
                 "audioTags": {"title": f["title"], "discNumber": 1, "duration": f"00:00:{f['secs']:02d}", "trackNumbers": [f["n"]]}}
                for f in self.files]

    def say(self, method, p, body):
        if method == "GET":
            if p.startswith("/queue/details"):
                return 200, [self.rec]
            if p == "/album/7":
                return 200, self.album
            if p.startswith("/track?albumReleaseId="):
                return 200, self.tracks(int(p.split("=")[1]))
            if p.startswith("/manualimport?"):
                return 200, self.items()
            if p == "/downloadclient":
                return 200, self.dcs
            if p == "/command/9":
                return 200, {"id": 9, "status": self.status}
        if method == "PUT" and p == "/album/7":
            self.album = dict(copy.deepcopy(body), statistics=self.album["statistics"])
            return 202, self.album
        if method == "POST" and p == "/command":
            if self.imports:
                self.album = dict(self.album, statistics={"trackFileCount": len(body["files"]), "trackCount": 5})
            return 201, {"id": 9, "status": "queued"}
        return 404, {"message": "NotFound"}


class Base(unittest.TestCase):
    def start(self, **k):
        self.lid = Lidarr(**k)
        self.addCleanup(self.lid.close)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.journal = os.path.join(self.dir, "act.jsonl")
        p = mock.patch.object(T, "connect_lidarr", lambda m, only=None, missed=None: {"lidarr": (self.client(), "lidarr", "3.1.6")}
                              if only == ["lidarr"] else {})
        p.start()
        self.addCleanup(p.stop)
        return self.lid

    def client(self):
        cli = T.Client(f"http://127.0.0.1:{self.lid.srv.server_port}/api/v1", KEY, "lidarr", "lidarr", True)
        cli._sleep = lambda s: None
        return cli

    def fit(self):
        return T.lidarr_edition_fit(self.client(), self.lid.rec)

    def act(self, **k):
        a = dict(instance="lidarr", item=7, queue=55, title="Quiet Engines", preview=False, key=None, understood=True)
        got = []
        T._ActJournal.sent_ok, T._ActJournal.in_doubt, T._ActJournal.part = [], "", ""
        T.act_lidarr_edition(None, types.SimpleNamespace(**dict(a, **k)), self.journal, lambda ok, **x: got.append(dict(x, ok=ok)))
        return got[0]

    def look(self):
        return self.act(preview=True, understood=False)["preview"]

    def press(self, **k):
        return self.act(key=self.look()["key"], **k)

    def refused(self, rx, **k):
        with self.assertRaisesRegex(T.Abort, rx):
            self.act(**k)
        self.assertEqual(self.lid.calls, [])


class Fit(Base):
    def test_the_one_edition_with_exactly_these_tracks(self):
        self.start()
        f = self.fit()
        self.assertEqual((f["fit"]["id"], f["now"]["id"]), (2, 1))
        self.assertEqual(f["words"], "This is the 5-track edition (CD, United States). Lidarr expects the 7-track edition (deluxe, CD, "
                                     "United States)")
        self.assertEqual(self.lid.calls, [])

    def test_two_editions_with_the_same_tracks_none_is_suggested(self):
        self.start(editions=[(1, "deluxe", NAMES), (2, "", NAMES[:5]), (3, "Japan", NAMES[:5])])
        f = self.fit()
        self.assertIsNone(f["fit"])
        self.assertIn("2 editions have exactly these 5 tracks, so none is suggested", f["words"])

    def test_no_edition_with_these_tracks(self):
        self.start(editions=[(1, "deluxe", NAMES), (3, "Japan", NAMES[:6])])
        self.assertIsNone(self.fit()["fit"])
        self.assertIn("None of the 2 editions Lidarr knows has exactly these 5 tracks", self.fit()["words"])

    def test_the_same_number_of_other_tracks_is_no_fit(self):
        self.start(editions=[(1, "deluxe", NAMES), (2, "", NAMES[2:])])
        self.assertIsNone(self.fit()["fit"])

    def test_the_edition_lidarr_expects_already_says_nothing(self):
        self.start(editions=[(2, "", NAMES[:5]), (1, "deluxe", NAMES)])
        self.assertEqual((self.fit()["fit"], self.fit()["words"]), (None, ""))

    def test_a_track_in_another_place_or_of_another_length_is_no_match(self):
        self.start()
        items, ts = self.lid.items(), self.lid.tracks(2)
        self.assertTrue(T.lidarr_tracks_match(items, ts))
        cases = {"another number": dict(trackNumbers=[9]), "no number": dict(trackNumbers=[]), "another disc": dict(discNumber=2),
                 "20 seconds longer": dict(duration="00:00:51"), "another name and 5 seconds": dict(title="Other", duration="00:00:36"),
                 "another name, no length": dict(title="Other", duration=None)}
        for name, tags in cases.items():
            with self.subTest(name):
                bad = copy.deepcopy(items)
                bad[0]["audioTags"].update(tags)
                self.assertFalse(T.lidarr_tracks_match(bad, ts))
        near = copy.deepcopy(items)
        near[0]["audioTags"].update(title="Copper Morning (live)", duration="00:00:32.4")
        self.assertTrue(T.lidarr_tracks_match(near, ts), "the length says it is the same track")
        self.assertFalse(T.lidarr_tracks_match(items[:4], ts), "a track is missing")
        self.assertFalse(T.lidarr_tracks_match(items + [items[0]], ts), "a track twice")

    def test_a_number_that_starts_again_on_each_disc(self):
        self.start()
        items, ts = self.lid.items()[:2], self.lid.tracks(2)[:2]
        items[1]["audioTags"].update(discNumber=2, trackNumbers=[1])
        ts[1].update(mediumNumber=2)
        self.assertTrue(T.lidarr_tracks_match(items, ts))

    def test_no_single_monitored_edition_or_no_files_is_not_compared(self):
        lid = self.start()
        lid.album["releases"][1]["monitored"] = True
        self.assertEqual((self.fit()["fit"], self.fit()["words"]), (None, T.LIDARR_NOT_COMPARED))
        lid.album["releases"][1]["monitored"] = False
        lid.files = []
        self.assertEqual(self.fit()["words"], T.LIDARR_NOT_COMPARED)

    def test_too_many_editions_are_not_compared(self):
        self.start(editions=[(1, "deluxe", NAMES)] + [(n, "", NAMES[:5]) for n in range(2, 3 + T.LIDARR_EDITIONS_MAX)])
        self.assertIsNone(self.fit()["fit"])
        self.assertIn("too many to compare", self.fit()["words"])
        self.assertFalse([g for g in self.lid.gets if g.startswith("/track")])

    def test_only_these_reads(self):
        self.start()
        for p in ("/album", "/album/7?x=1", "/config/host", "/track?albumReleaseId=2&x=1", "/manualimport?downloadId=a"):
            with self.subTest(p), self.assertRaisesRegex(T.Abort, "not one of the reads"):
                T.lidarr_read(self.client(), p)
        self.assertEqual(self.lid.gets, [])


BY_HAND = "inish it in Lidarr: Activity → Queue, then Manual Import at this download"


class Button(Base):
    def test_the_preview_only_reads_and_the_press_sends_two_writes(self):
        lid = self.start()
        p = self.look()
        self.assertEqual(lid.calls, [])
        self.assertEqual([x["track"] for x in p["files"]], NAMES[:5])
        self.assertIn("5-track edition", p["new"])
        got = self.act(key=p["key"])
        self.assertTrue(got["ok"], got)
        self.assertIn("5 tracks were imported", got["message"])
        self.assertEqual([c[:2] for c in lid.calls], [("PUT", "/album/7"), ("POST", "/command")])
        put, cmd = lid.calls[0][2], lid.calls[1][2]
        self.assertEqual([r["id"] for r in put["releases"] if r["monitored"]], [2])
        self.assertEqual((cmd["name"], cmd["importMode"]), ("ManualImport", "copy"))
        self.assertEqual([f["trackIds"] for f in cmd["files"]], [[201], [202], [203], [204], [205]])
        self.assertTrue(all(f["albumReleaseId"] == 2 and f["disableReleaseSwitching"] is True and f["downloadId"] == DL for f in cmd["files"]))

    def test_the_journal_has_the_old_edition_first_and_no_path(self):
        self.start()
        self.press()
        with open(self.journal, encoding="utf-8") as f:
            text = f.read()
        rows = [json.loads(x) for x in text.splitlines()]
        self.assertEqual([(r["method"], r.get("phase")) for r in rows],
                         [("PUT", "attempt"), ("PUT", "ok"), ("POST", "attempt"), ("POST", "ok")])
        self.assertEqual(rows[0]["old_edition"], {"id": 1, "name": "the 7-track edition (deluxe, CD, United States)"})
        self.assertEqual(rows[0]["body"], {"id": 7, "edition": 2})
        self.assertNotIn("/downloads/", text)

    def test_lidarr_says_successful_but_brought_nothing_in(self):
        self.start().imports = False
        got = self.press()
        self.assertFalse(got["ok"])
        self.assertIn("Lidarr brought in 0 of 5 tracks", got["message"])
        self.assertIn(BY_HAND, got["message"])
        self.assertIn("it was the 7-track edition", got["message"])

    def test_an_import_that_runs_longer_or_fails_is_said(self):
        lid = self.start()
        lid.imports, lid.status = False, "started"
        got = self.press()
        self.assertTrue(got["ok"])
        self.assertIn("is importing the download", got["message"])
        self.assertNotIn("were imported", got["message"])

    def test_a_failed_import(self):
        lid = self.start()
        lid.imports, lid.status = False, "failed"
        got = self.press()
        self.assertFalse(got["ok"])
        self.assertIn("import failed", got["message"])
        self.assertIn(BY_HAND, got["message"])

    def test_the_edition_changes_but_lidarr_then_refuses_a_file_nothing_is_imported(self):
        lid = self.start()
        key, say = self.look()["key"], lid.say

        def later(m, p, b):
            if m == "PUT":
                lid.reject = {3: ["Not an upgrade"]}
            return say(m, p, b)
        lid.say = later
        got = self.act(key=key)
        self.assertFalse(got["ok"])
        self.assertIn("nothing was imported: Lidarr also refuses 03 - Window Seat.flac: Not an upgrade", got["message"])
        self.assertIn(BY_HAND, got["message"])
        self.assertEqual([c[0] for c in lid.calls], ["PUT"])

    def test_a_stop_or_a_refusal_after_the_edition_changed_says_how_to_finish(self):
        """1.3.1 (S6): the button isn't offered again then"""
        for e, words in ((T.Terminated("SIGTERM"), lambda: T.PART_WAY["words"]), (RuntimeError("POST /command: HTTP 500"), None)):
            def send(model, args, e=e):
                T._ActJournal.sent_ok.append("PUT /album/7")
                T._ActJournal.part = "music: the album is set to the 5-track edition"
                T._ActJournal.by_hand = "If nothing was imported: " + BY_HAND
                raise e
            with self.subTest(type(e).__name__), mock.patch.object(T, "cmd_act_send", send), mock.patch.dict(T.PART_WAY):
                with self.assertRaises(BaseException) as got:
                    T.cmd_act(None, mock.Mock(instance="music"))
                self.assertIn(BY_HAND, words() if words else str(got.exception))
        lid = self.start()
        lid.fail[("POST", "/command")] = (500, {"message": "no"})
        with self.assertRaises(BaseException):
            self.press()
        self.assertIn(BY_HAND[1:], T._ActJournal.by_hand)

    def test_lidarr_refuses_the_edition_nothing_else_is_sent(self):
        lid = self.start()
        key = self.look()["key"]
        lid.fail[("PUT", "/album/7")] = (400, {"message": "no"})
        with self.assertRaises(RuntimeError):
            self.act(key=key)
        self.assertEqual([c[0] for c in lid.calls], ["PUT"])


class Report(Base):
    def row(self, budget=10):
        say = self.lid.say
        self.lid.say = lambda m, p, b: (200, {"totalRecords": 1, "records": [self.lid.rec]}) if p.startswith("/queue?") else say(m, p, b)
        with open(os.path.join(HERE, "..", "config", "instances.example.json"), encoding="utf-8") as f:
            conf = dict(json.load(f), queue_clean={})
        with open(os.path.join(self.dir, "c.json"), "w", encoding="utf-8") as f:
            json.dump(conf, f)
        model = T.Model(config_path=os.path.join(self.dir, "c.json"), need_overlay=False)
        with mock.patch("builtins.print"):
            rows = T.queue_clean(model, "lidarr", self.client(), "lidarr", T.queue_clean_settings(model), {}, NOW, {"mi_budget": [budget]})
        self.assertEqual(self.lid.calls, [])
        return rows[0]

    def test_the_queue_check_names_the_edition(self):
        self.start()
        r = self.row()
        self.assertEqual((r["category"], r["edition"], r["albumId"], r["act"]), ("needs_you", True, 7, False))
        self.assertIn("This is the 5-track edition", r["detail"])
        self.assertEqual([a["do"] for a in S.queue_acts(r, {})], ["lidarr-edition"])

    def test_no_edition_is_marked_when_none_fits_or_nothing_is_known(self):
        lid = self.start(editions=[(1, "deluxe", NAMES), (2, "", NAMES[:5]), (3, "Japan", NAMES[:5])])
        self.assertIs(self.row()["edition"], False)
        for path in ("/album/7", "/manualimport"):
            with self.subTest(path):
                lid.fail = {("GET", path): (500, {"message": "no"})}
                r = self.row()
                self.assertEqual((r["edition"], r["detail"]), (False, T.LIDARR_NOT_COMPARED))

    def test_a_download_with_another_reason_or_no_reads_left_is_not_compared(self):
        self.start()
        self.assertNotIn("edition", self.row(0))
        self.assertFalse([g for g in self.lid.gets if g.startswith(("/album", "/manualimport"))])
        self.lid.rec["statusMessages"] = [{"title": "x", "messages": ["Not a preferred word upgrade"]}]
        self.assertNotIn("edition", self.row())

    def test_a_usenet_row_only_with_remove_completed_off(self):
        self.start().rec["protocol"] = "UsenetDownloadProtocol"
        self.assertEqual(len(S.queue_acts(self.row(), {})), 1)
        self.lid.dcs[0]["removeCompletedDownloads"] = True
        self.assertEqual(S.queue_acts(self.row(), {}), [])

    def test_the_button_goes_through_the_act_command(self):
        self.start()
        said = []
        model = types.SimpleNamespace(c={"instances": {}}, state_dir=self.dir, inst=lambda n: None)
        a = types.SimpleNamespace(do="lidarr-edition", instance="lidarr", item=7, queue=55, title="Quiet Engines", preview=True, key=None,
                                  understood=False, bulk=None)
        with mock.patch.object(T, "act_print", lambda ok, **k: said.append(k)):
            T.cmd_act(model, a)
            a.preview, a.understood, a.key = False, True, said[0]["preview"]["key"]
            T.cmd_act(model, a)
        self.assertIn("5 tracks were imported", said[1]["message"])
        self.assertTrue([f for f in os.listdir(os.path.join(self.dir, "journals")) if f.startswith("actions-")])


class Refusals(Base):
    def setUp(self):
        self.start()

    def test_no_tick_no_key_another_key(self):
        self.refused("tick ", understood=False)
        self.refused("changed since you looked")
        self.refused("changed since you looked", key="0" * 16)

    def test_what_changed_since_the_preview(self):
        key = self.look()["key"]
        self.lid.files[0]["size"] += 1
        self.refused("changed since you looked", key=key)

    def test_another_download_album_or_library(self):
        self.refused("not in Lidarr's queue", item=8)
        self.refused("not in Lidarr's queue", queue=56)
        self.refused("no Lidarr of that name", instance="radarr")
        self.refused("--item and --queue", item=None)

    def test_a_download_that_isnt_held_for_its_import(self):
        for state in ("downloading", "imported", "importing", ""):
            with self.subTest(state):
                self.lid.rec["trackedDownloadState"] = state
                self.refused("isn't one Lidarr finished", preview=True)

    def test_no_single_edition(self):
        self.lid.editions = [(1, "deluxe", NAMES), (2, "", NAMES[:5]), (3, "Japan", NAMES[:5])]
        self.lid.album["releases"][2]["trackCount"] = 5
        self.refused("none is suggested", preview=True)

    def test_an_album_with_files_or_an_unknown_count(self):
        for had in (3, None, True):
            with self.subTest(had):
                self.lid.album["statistics"] = {"trackFileCount": had}
                self.refused("has files for this album already", preview=True)

    def test_a_file_lidarr_refuses_for_another_reason(self):
        self.lid.reject = {2: ["Not an upgrade for existing track file(s)"]}
        self.refused("Lidarr also refuses 02 - Slow Tide.flac", preview=True)

    def test_lidarr_itself_matches_the_file_to_something_else(self):
        real = self.lid.items
        for name, change in (("edition", {"albumReleaseId": 3}), ("album", {"album": {"id": 8}}), ("no track", {"tracks": []})):
            with self.subTest(name):
                self.lid.items = lambda change=change: [dict(x, **change) if n == 0 else x for n, x in enumerate(real())]
                self.refused("doesn't match 01 - Copper Morning.flac", preview=True)

    def test_a_usenet_download_unless_remove_completed_is_off(self):
        self.lid.rec["protocol"] = "UsenetDownloadProtocol"
        self.assertTrue(self.look()["key"])
        for dcs in ([{"name": "hole", "removeCompletedDownloads": True}], [{"name": "hole"}], []):
            with self.subTest(dcs):
                self.lid.dcs = dcs
                self.refused("Remove Completed", preview=True)

    def test_report_only_sends_nothing(self):
        key = self.look()["key"]
        with mock.patch.dict(T.REPORT_ONLY, {"on": True}):
            self.refused("BLOCKED", key=key)


class Gate(Base):
    def setUp(self):
        self.start()
        self.cli = self.client()
        self.body = {"name": "ManualImport", "importMode": "copy", "files": T.lidarr_import_entries(self.lid.rec, self.fit(), True)}
        self.lid.gets.clear()

    def bind(self, cli=None, **k):
        cli = cli or self.cli
        cli.safe_actions = True
        cli.lidarr_edition = dict({"album": 7, "from": 1, "to": 2, "import": self.body, "step": 0}, **k)
        return cli

    def album(self, new=2, **k):
        return dict(self.lid.album, releases=[dict(r, monitored=r["id"] == new) for r in self.lid.album["releases"]], **k)

    def blocked(self, method, path, body, cli=None):
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            (cli or self.cli)._req(method, path, body)
        self.assertEqual(self.lid.calls, [])

    def test_unbound_lidarr_is_never_written(self):
        self.blocked("PUT", "/album/7", self.album())
        self.cli.safe_actions = True
        self.blocked("PUT", "/album/7", self.album())
        self.blocked("POST", "/command", self.body)

    def test_the_edition_and_nothing_else_in_the_album(self):
        other = self.album()
        other["releases"][0]["title"] = "x"
        for name, body in (("another field", self.album(monitored=False)), ("anyReleaseOk", self.album(anyReleaseOk=True)),
                           ("another edition", self.album(3)), ("no change", self.album(1)), ("no edition", self.album(99)),
                           ("an edition's title", other), ("an edition gone", dict(self.album(), releases=self.album()["releases"][:2]))):
            with self.subTest(name):
                self.bind()
                self.blocked("PUT", "/album/7", body)

    def test_the_album_changed_in_lidarr_meanwhile(self):
        body = self.album()
        self.lid.album = dict(self.lid.album, monitored=False)
        self.bind()
        self.blocked("PUT", "/album/7", body)

    def test_other_paths_methods_and_orders(self):
        for m, p, b in (("PUT", "/album/8", self.album()), ("PUT", "/artist/1", {}), ("DELETE", "/album/7", None),
                        ("PUT", "/album/7?moveFiles=true", self.album()), ("POST", "/command", self.body), ("DELETE", "/queue/55", None)):
            with self.subTest(m + p):
                self.bind()
                self.blocked(m, p, b)

    def test_nothing_another_button_may_send_goes_out_while_it_is_bound(self):
        self.bind()
        with mock.patch.object(T.Client, "_safe_write", lambda *a: True):
            self.blocked("POST", "/command", {"name": "RefreshArtist"})

    def test_each_once(self):
        self.bind()
        self.cli.put("/album/7", self.album())
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            self.cli.put("/album/7", self.album())
        self.cli.post("/command", self.body)
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            self.cli.post("/command", self.body)
        self.assertEqual(len(self.lid.calls), 2)

    def test_the_import_is_the_bound_one_in_copy_mode(self):
        moved = dict(self.body, importMode="move")
        for name, bound, sent in (("another body", self.body, dict(self.body, files=self.body["files"][:4])), ("move", moved, moved)):
            with self.subTest(name):
                self.bind(step=1, **{"import": bound})
                self.blocked("POST", "/command", sent)

    def test_only_a_lidarr(self):
        cli = T.Client(f"http://127.0.0.1:{self.lid.srv.server_port}/api/v3", KEY, "radarr", "radarr", False)
        self.bind(cli)
        self.blocked("PUT", "/album/7", self.album(), cli)

    def test_the_imports_shape(self):
        ok = lambda **k: T.lidarr_import_body_ok(dict(self.body, **k), 7, 2)  # noqa: E731
        fs = self.body["files"]
        self.assertTrue(ok())
        for name, files in (("none", []), ("too many", fs * 21), ("another key", [dict(fs[0], x=1)]), ("another album", [dict(fs[0], albumId=8)]),
                            ("another edition", [dict(fs[0], albumReleaseId=1)]), ("switching", [dict(fs[0], disableReleaseSwitching=False)]),
                            ("two tracks", [dict(fs[0], trackIds=[1, 2])]), ("one track twice", [fs[0], dict(fs[1], trackIds=fs[0]["trackIds"])]),
                            ("one file twice", [fs[0], dict(fs[1], path=fs[0]["path"])]), ("two downloads", [fs[0], dict(fs[1], downloadId="x")]),
                            ("no download", [dict(fs[0], downloadId="")])):
            with self.subTest(name):
                self.assertFalse(ok(files=files))
        self.assertFalse(ok(name="RescanFolders"))
        self.assertFalse(T.lidarr_import_body_ok(dict(self.body, x=1), 7, 2))


ROW = {"instance": "lidarr", "app": "lidarr", "queue_id": 55, "albumId": 7, "artistId": 1, "downloadId": DL, "title": "Quiet Engines",
       "release": "Paper Harbor - Quiet Engines", "protocol": "torrentdownloadprotocol", "category": "needs_you", "edition": True,
       "detail": "This is the 5-track edition (CD). Lidarr expects the 7-track edition (deluxe, CD)", "status": "completed"}


class Page(unittest.TestCase):
    LIBS = {"radarr": {"app": "radarr", "mode": "managed"}}

    def dos(self, **k):
        return [a["do"] for a in S.queue_acts(dict(ROW, **k), self.LIBS)]

    def test_the_button_only_for_one_edition_that_fits(self):
        self.assertEqual(self.dos(), ["lidarr-edition"])
        for k in (dict(edition=False), dict(edition=None), dict(removed=True), dict(app="readarr"), dict(albumId=None), dict(queue_id=None),
                  dict(protocol="usenetdownloadprotocol"), dict(instance="radarr")):
            with self.subTest(k):
                self.assertNotIn("lidarr-edition", self.dos(**k))
        self.assertEqual(self.dos(protocol="usenetdownloadprotocol", remove_completed_off=True), ["lidarr-edition"])
        self.assertEqual(S.queue_acts(ROW, self.LIBS, {"lidarr:55": "import sent"}), [])

    def test_the_row_has_the_button_and_the_steps_by_hand(self):
        cell = S.queue_act_cell(ROW, self.LIBS, {}, "q1")
        self.assertIn("Import this edition…", cell)
        for row in (ROW, dict(ROW, edition=False)):
            self.assertIn("open the album → Edit", S.queue_noimport_note(row, self.LIBS))
            self.assertIn("Automatically Switch Release", S.queue_noimport_note(row, self.LIBS))
        self.assertNotIn("Import this edition…", S.queue_act_cell(dict(ROW, edition=False), self.LIBS, {}, "q1"))

    def test_the_form_is_checked_before_a_command_starts(self):
        svc = types.SimpleNamespace(cfg={"instances": {"radarr": {"app": "radarr"}}}, report=lambda n: {"rows": [ROW]})
        f = {"do": "lidarr-edition", "instance": "lidarr", "item": "7", "queue": "55", "title": "Quiet Engines"}
        args = lambda **k: S.Service.act_args(svc, dict(f, **k))  # noqa: E731
        self.assertEqual(args()[0], ["act", "--do=lidarr-edition", "--instance=lidarr", "--item=7", "--queue=55", "--title=Quiet Engines"])
        self.assertIn("--key=0123456789abcdef", args(key="0123456789abcdef")[0])
        for k in (dict(instance="radarr"), dict(instance="other"), dict(item="x"), dict(queue="x"), dict(title=""), dict(title="a\nb"), dict(key="x")):
            with self.subTest(k), self.assertRaises(ValueError):
                args(**k)
        for do in ("queue-remove", "force-import", "delete-file"):
            with self.subTest(do), self.assertRaisesRegex(ValueError, "not one in the config"):
                args(do=do)

    def test_nothing_starts_before_the_confirm_was_seen(self):
        """the service's own check: the tick box and the fingerprint its confirm page carries, both"""
        f = {"do": "lidarr-edition", "instance": "lidarr", "item": "7", "queue": "55", "title": "Quiet Engines"}
        svc = types.SimpleNamespace(cfg={"instances": {}}, report=lambda n: {"rows": [ROW]})     # no clock and no runner: a start fails
        svc.act_args = lambda x: S.Service.act_args(svc, x)
        for k, words in (({}, "tick "), ({"key": "0123456789abcdef"}, "tick "), ({"understood": "1"}, "look at the files on the confirm page first")):
            with self.subTest(k), self.assertRaisesRegex(ValueError, words):
                S.Service._act(svc, dict(f, **k))
        with self.assertRaises(AttributeError):                  # with both it goes on to its start
            S.Service._act(svc, dict(f, key="0123456789abcdef", understood="1"))

    def test_the_confirm_says_there_is_no_undo_and_what_an_edition_is(self):
        t = S.act_confirm_text(dict(do="lidarr-edition", instance="lidarr", title="Quiet <Engines>"),
                               {"new": "the 5-track edition (<b>)", "old": "the 7-track edition", "files": [
                                   {"file": "<i>.flac", "track": "<u>", "size": 31_000_000}]})
        self.assertNotIn("<Engines>", t)
        self.assertNotIn("<i>.flac", t)
        self.assertIn("31.0 MB", t)
        self.assertIn("none from this page", t.slots["undo"])
        self.assertIn("no longer counts these files", t.slots["undo"])
        self.assertIn("lidarr-edition", T.DANGER_ACTIONS)
        self.assertEqual(S.danger_check("lidarr-edition"), T.LIDARR_EDITION_UNDERSTOOD)


if __name__ == "__main__":
    unittest.main()
