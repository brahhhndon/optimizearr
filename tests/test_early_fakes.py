"""early-fakes (1.3.0): episodes that are proven fakes, stopped before the import and removed after it, by hand or by
itself. The rule: docs/write-gates.md, "Fake episodes". Made-up shows, a made-up Sonarr on one local port. Offline.
Run: python3 -m unittest tests.test_early_fakes -v"""
import contextlib
import copy
import http.server
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

KEY = "0123456789abcdef0123456789abcdef"
NOW = 1_790_000_000
MIN, HOUR, DAY = 60, 3600, 86400
MB = 1_000_000


def iso(t):
    return T.utc_from_ts(t).strftime("%Y-%m-%dT%H:%M:%SZ")


class Net:
    """made-up Sonarrs (and a Radarr) by the first part of the path. Each has shows, episodes, files, history and a queue"""
    def __init__(self):
        net, self.calls, self.fail, self.answer = self, [], {}, {}
        self.libs = {}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def go(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                who, _, p = self.path[1:].partition("/")
                p = "/" + p.replace("api/v3/", "", 1)
                if self.command != "GET":
                    net.calls.append((who, self.command, p, json.loads(raw) if raw else None))
                got = net.say(who, self.command, p)
                if got is None:
                    self.connection.close()
                    return
                code, body = got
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
        self.url = f"http://127.0.0.1:{self.srv.server_port}"

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def lib(self, name, app="sonarr"):
        self.libs[name] = {"app": app, "series": {}, "episodes": {}, "files": {}, "history": [], "queue": [],
                           "mm": {"recycleBin": "/tv/.bin", "recycleBinCleanupDays": 7}, "redownload": True}
        return self.libs[name]

    def say(self, who, method, path):
        d = self.libs.get(who)
        for (w, m, rx), got in self.fail.items():
            if w == who and m == method and re.search(rx, path):
                return got
        if d is None:
            return 404, {"message": "NotFound"}
        p, _, q = path.partition("?")
        q = urllib.parse.parse_qs(q)
        one = lambda k: (q.get(k) or [""])[0]  # noqa: E731
        if method == "DELETE" and p.startswith("/episodefile/"):
            fid = int(p.rsplit("/", 1)[1])
            d["files"].pop(fid, None)
            for e in d["episodes"].values():
                if e["episodeFileId"] == fid:
                    e.update(episodeFileId=0, hasFile=False)
            return 200, {}
        if method == "DELETE" and p.startswith("/queue/"):
            d["queue"] = [r for r in d["queue"] if r["id"] != int(p.rsplit("/", 1)[1])]
            return 200, {}
        if method != "GET":
            return 200, {}
        for kind, store in (("series", "series"), ("episode", "episodes"), ("episodefile", "files")):
            m = re.fullmatch(rf"/{kind}/(\d+)", p)
            if m:
                got = d[store].get(int(m.group(1)))
                return (200, got) if got else (404, {"message": "NotFound"})
        if p == "/system/status":
            return 200, {"appName": d["app"].capitalize(), "version": "4.0.20.1" if d["app"] == "sonarr" else "6.0.0.1"}
        if p in ("/series", "/movie"):
            return 200, list(d["series"].values())
        if p == "/episodefile":
            return 200, [f for f in d["files"].values() if str(f["seriesId"]) == one("seriesId")]
        if p == "/episode":
            return 200, [e for e in d["episodes"].values() if (one("episodeFileId") and str(e["episodeFileId"]) == one("episodeFileId"))
                         or (one("seriesId") and str(e["seriesId"]) == one("seriesId"))]
        if p in ("/history/since", "/history/series", "/history"):
            rows = [dict(h, series=d["series"].get(h["seriesId"]), episode=d["episodes"].get(h["episodeId"])) for h in d["history"]]
            if p == "/history/since":
                rows = [h for h in rows if h["eventType"] == one("eventType") and h["date"] >= one("date")]
            elif p == "/history/series":
                rows = [h for h in rows if str(h["seriesId"]) == one("seriesId")]
            else:
                rows = [h for h in rows if h["downloadId"] == one("downloadId")]
                return 200, {"totalRecords": len(rows), "records": rows}
            return 200, rows
        if p == "/queue":
            return 200, {"totalRecords": len(d["queue"]), "records": d["queue"]}
        if p == "/config/mediamanagement":
            return 200, d["mm"]
        if p == "/config/downloadclient":
            return 200, {"autoRedownloadFailed": d["redownload"]}
        if p == "/qualityprofile":
            return 200, [{"id": 1, "name": "HD"}, {"id": 2, "name": "HD" + T.SEP + "Keep"}]
        if p == "/downloadclient":
            return 200, [{"id": 1, "name": "qb", "removeFailedDownloads": False, "enable": True}]
        if p in ("/health", "/tag", "/customformat"):
            return 200, []
        return 404, {"message": "NotFound"}

    def writes(self):
        return [c for c in self.calls if c[1] != "GET"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.net = Net()
        self.addCleanup(self.net.close)
        self.t = NOW
        for p in (mock.patch.dict(os.environ, {"EF_KEY": KEY}), mock.patch.object(T.time, "time", lambda: self.t),
                  mock.patch.object(T, "PROBE_WAITS", [])):
            p.start()
            self.addCleanup(p.stop)
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            self.cfg = json.load(fh)
        for k in ("service", "cloudflare", "report_only", "leaving_soon", "plex", "prowlarr", "qbit", "storage"):
            self.cfg.pop(k, None)
        self.cfg.update(state_dir=os.path.join(self.tmp, "state"), connection={"method": "static"}, instances={},
                        queue_clean={"remove_imported_fakes": True})
        self.ids = 100
        self.tv = self.add("tv")

    def add(self, name, app="sonarr", mode="addon"):
        self.cfg["instances"][name] = {"app": app, "mode": mode, "url": f"{self.net.url}/{name}", "api_key_env": "EF_KEY"}
        return self.net.lib(name, app)

    def new_id(self):
        self.ids += 1
        return self.ids

    def episode(self, d=None, airs=5 * DAY, show=None, title="Made Up Show"):
        """a show's episode, `airs` seconds from now -> its id"""
        d = d or self.tv
        sid = show or self.new_id()
        d["series"].setdefault(sid, {"id": sid, "title": title if show is None else "Made Up Show", "tvdbId": 9000 + sid,
                                     "path": f"/tv/show{sid}", "qualityProfileId": 1, "monitored": True})
        e = self.new_id()
        d["episodes"][e] = {"id": e, "seriesId": sid, "seasonNumber": 2, "episodeNumber": e % 90 + 1, "title": f"Part {e}",
                            "airDateUtc": iso(self.t + airs), "episodeFileId": 0, "hasFile": False, "monitored": True}
        return e

    def grab(self, e, d=None, said=1000 * MB, ago=HOUR, dl=None, proto="2"):
        d, dl = d or self.tv, dl or f"HASH{self.new_id()}"
        ep = d["episodes"][e]
        d["history"].append({"id": self.new_id(), "eventType": "grabbed", "date": iso(self.t - ago), "seriesId": ep["seriesId"],
                             "episodeId": e, "downloadId": dl, "data": {"size": str(said), "protocol": proto},
                             "sourceTitle": f"Made.Up.Show.S02E{ep['episodeNumber']:02d}.1080p.WEB-GRP"})
        return dl

    def imported(self, e, size=300 * MB, d=None, said=1000 * MB, ago=HOUR, name=None, proto="2", **grab):
        """a whole early import: the grab, then its file -> the file's id"""
        d = d or self.tv
        dl, ep, fid = self.grab(e, d, said, ago + 2 * MIN, proto=proto, **grab), d["episodes"][e], self.new_id()
        base = f"Made Up Show - S02E{ep['episodeNumber']:02d} {fid}.mkv"
        path = f"/tv/show{ep['seriesId']}/{base}"
        d["files"][fid] = {"id": fid, "seriesId": ep["seriesId"], "size": size, "relativePath": base, "path": path,
                           "seasonNumber": 2, "dateAdded": iso(self.t - ago),
                           "mediaInfo": {"resolution": "1280x720", "videoCodec": "x264", "runTime": "36:05"}}
        ep.update(episodeFileId=fid, hasFile=True)
        d["history"].append({"id": self.new_id(), "eventType": "downloadFolderImported", "date": iso(self.t - ago),
                             "seriesId": ep["seriesId"], "episodeId": e, "downloadId": dl, "sourceTitle": base,
                             "data": {"size": str(size), "fileId": str(fid), "importedPath": path,
                                      "droppedPath": "/dl/" + (name or f"Made.Up.Show.S02E{ep['episodeNumber']:02d}.mkv")}})
        return fid

    def queued(self, e, size=300 * MB, d=None, said=1000 * MB, added=2 * MIN, dl=None, **kw):
        d = d or self.tv
        dl = dl or self.grab(e, d, said, added)
        ep = d["episodes"][e]
        d["queue"].append(dict({"id": self.new_id(), "downloadId": dl, "protocol": "torrent", "episodeId": e,
                                "seriesId": ep["seriesId"], "episode": ep, "series": d["series"][ep["seriesId"]],
                                "title": "Made.Up.Show.S02.1080p.WEB-GRP", "size": size, "sizeleft": size, "status": "downloading",
                                "trackedDownloadState": "downloading", "trackedDownloadStatus": "ok",
                                "added": iso(self.t - added), "statusMessages": [], "downloadClient": "qb"}, **kw))
        return dl

    def main(self, *argv, after=0):
        self.t += after
        path = os.path.join(self.tmp, "instances.json")
        with open(path, "w") as fh:
            json.dump(self.cfg, fh)
        out = io.StringIO()
        self.rc = None
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                self.rc = T.main(["--config", path, *argv])
            except (SystemExit, T.Abort) as e:
                self.rc, _ = 1, out.write(str(e))
        self.out = out.getvalue()
        return self.out

    def run_job(self, *flags, after=0):
        self.main("early-fakes", *flags, after=after)
        return self.read(T.EARLY_FAKES_REPORT)

    def twice(self, *flags):
        """two looks half an hour apart: the second may remove"""
        self.run_job(*(flags or ("--apply",)))
        return self.run_job(*(flags or ("--apply",)), after=30 * MIN)

    def spath(self, name):
        return os.path.join(self.cfg["state_dir"], name)

    def read(self, name):
        try:
            with open(self.spath(name)) as fh:
                return json.load(fh)
        except OSError:
            return None

    def journal(self):
        d, rows = self.spath("journals"), []
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.endswith(".jsonl"):
                with open(os.path.join(d, f)) as fh:
                    rows += [json.loads(x) for x in fh]
        return rows

    def grab_id(self, d=None):
        return next(h["id"] for h in (d or self.tv)["history"] if h["eventType"] == "grabbed")


class Proof(Base):
    """what a certain fake is, and what never is one"""
    def verdicts(self):
        rep = self.run_job()
        self.assertEqual(self.net.writes(), [])
        return [(r["verdict"], r["sign"]) for r in rep["rows"]]

    def test_far_smaller_than_the_indexer_said(self):
        self.imported(self.episode())
        self.assertEqual(self.verdicts(), [("certain", "A")])
        r = self.read(T.EARLY_FAKES_REPORT)["rows"][0]
        self.assertEqual((r["size"], r["said"], r["media"]), (300 * MB, 1000 * MB, "1280x720 x264, 36:05 long"))
        self.assertIn("it is 300 MB, and the indexer said 1,000 MB", r["why"])

    def test_sizes_over_two_gigabytes(self):
        self.imported(self.episode(), size=2300 * MB, said=9000 * MB)
        self.cfg["queue_clean"] = {"remove_imported_fakes": True}
        self.twice()
        self.assertEqual(len(self.net.writes()), 2)
        self.assertFalse(self.run_job("--apply", after=30 * MIN)["held"])

    def test_the_edges_of_the_size_sign(self):
        for size, want in ((849, True), (850, False), (1000, False), (1400, False), (479, True), (480, False), (500, False),
                           (520, False), (521, True)):
            self.assertEqual(bool(T.early_fake_short(size * MB, 1000 * MB)), want, size)
        self.assertEqual((T.early_fake_short(None, 5), T.early_fake_short(5, None)), ("", ""))

    def test_exactly_the_size_of_another_shows_episode(self):
        old = self.episode(airs=-20 * DAY)
        self.imported(old, size=987_654_321, said=987_654_321, ago=10 * DAY)
        self.imported(self.episode(), size=987_654_321, said=987_654_321)
        self.assertEqual(self.verdicts(), [("certain", "B")])

    def test_one_byte_more_is_nothing(self):
        self.imported(self.episode(airs=-20 * DAY), size=987_654_321, said=987_654_321, ago=10 * DAY)
        self.imported(self.episode(), size=987_654_322, said=987_654_322)
        self.assertEqual(self.verdicts(), [])

    def test_the_same_show_only_when_the_name_fits_nothing(self):
        old = self.episode(airs=-20 * DAY)
        show = self.tv["episodes"][old]["seriesId"]
        self.imported(old, size=987_654_321, said=987_654_321, ago=10 * DAY)
        e = self.episode(show=show)
        self.imported(e, size=987_654_321, said=987_654_321)
        self.assertEqual(self.verdicts(), [])
        self.tv["history"][-1]["data"]["droppedPath"] = "/dl/readme.mkv"
        self.assertEqual(self.verdicts(), [("certain", "B")])

    def test_never_without_the_date(self):
        for airs in (-DAY, 20 * HOUR):                    # aired; or it airs within a day of the import
            self.imported(self.episode(airs=airs))
        self.assertEqual(self.verdicts(), [])

    def test_never_usenet_a_pack_or_an_unknown_size(self):
        self.imported(self.episode(), proto="1")
        self.imported(self.episode(), said=0)
        a, b = self.episode(), None
        b = self.episode(show=self.tv["episodes"][a]["seriesId"])
        self.imported(a, dl="PACK")
        self.grab(b, dl="PACK")
        self.assertEqual(self.verdicts(), [])

    def test_only_its_name_is_only_suspected(self):
        self.imported(self.episode(), size=1000 * MB, name="readme.mkv")
        self.assertEqual(self.verdicts(), [("suspected", "")])
        self.twice()
        self.assertEqual(self.net.writes(), [])

    def test_a_file_replaced_since_is_not_looked_at(self):
        e = self.episode()
        fid = self.imported(e)
        f = self.tv["files"].pop(fid)
        self.tv["files"][999] = dict(f, id=999, size=1000 * MB)
        self.tv["episodes"][e]["episodeFileId"] = 999
        self.assertEqual(self.verdicts(), [])

    def test_never_a_movie(self):
        self.add("films", "radarr")
        self.run_job()
        self.assertNotIn("films", self.out)


class Queue(Base):
    """part 1: before the import"""
    def deletes(self):
        return [c for c in self.net.writes() if c[1] == "DELETE"]

    def test_a_proven_grab_goes_at_the_first_look_and_nothing_is_searched(self):
        self.queued(self.episode())
        self.run_job("--apply-queue")
        self.assertEqual(len(self.net.writes()), 1, self.out)
        path = self.deletes()[0][2]
        self.assertTrue(path.startswith("/queue/"))
        # no torrent client is set up here, so nobody can say that no other torrent uses its files: it stays there
        self.assertIn("removeFromClient=false&blocklist=true&skipRedownload=true", path)
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "ok"])
        self.assertIsNone(self.read("queue-strikes.json"))           # its own look counts no strike
        self.assertIsNone(self.read("queue-clean.json"))

    def test_without_the_flag_it_only_says(self):
        self.queued(self.episode())
        self.run_job()
        self.assertEqual(self.net.writes(), [])
        self.assertIn("1 new grab(s) would be removed", self.out)

    def test_queue_cleaning_itself_needs_no_strikes_either(self):
        self.queued(self.episode())
        self.main("queue-clean", "--apply")
        self.assertEqual(len(self.deletes()), 1, self.out)

    def test_what_is_not_proven_stays(self):
        self.queued(self.episode(), size=900 * MB)                    # about the size that was said
        self.queued(self.episode(airs=20 * HOUR))                     # it airs within a day
        self.queued(self.episode(airs=-HOUR))
        self.queued(self.episode(), size=0)                           # not known yet
        self.queued(self.episode(), trackedDownloadState="importing")
        self.queued(self.episode(), protocol="usenet")
        self.run_job("--apply-queue")
        self.assertEqual(self.net.writes(), [], self.out)

    def test_an_unreadable_history_proves_nothing(self):
        self.queued(self.episode())
        self.net.fail[("tv", "GET", r"^/history\?")] = (500, {"message": "no"})
        self.run_job("--apply-queue")
        self.assertEqual(self.net.writes(), [])

    def test_the_fake_category_off_or_quiet_hours_or_read_only_hold_it(self):
        for change in ({"queue_clean": {"categories": {"fake": False}}}, {"queue_clean": {"quiet_hours": "00:00-23:59"}}):
            self.tv["queue"], self.tv["history"] = [], []
            self.queued(self.episode())
            with mock.patch.dict(self.cfg, change):
                self.run_job("--apply-queue")
            self.assertEqual(self.net.writes(), [], (change, self.out))
        self.cfg["instances"]["tv"]["mode"] = "protect"
        self.run_job("--apply-queue")
        self.assertEqual(self.net.writes(), [])

    def test_nothing_else_is_removed_by_that_look(self):
        self.queued(self.episode())
        self.queued(self.episode(airs=-DAY), size=1000 * MB, trackedDownloadState="importBlocked", trackedDownloadStatus="warning",
                    statusMessages=[{"title": "x", "messages": ["Caution: Found executable file with extension: '.exe'"]}])
        self.run_job("--apply-queue")
        self.assertEqual(len(self.net.writes()), 1, self.out)
        self.assertEqual(len(self.tv["queue"]), 1)


class Removes(Base):
    """part 2: after the import, by itself"""
    def one(self, **kw):
        self.e = self.episode()
        self.fid = self.imported(self.e, **kw)
        return self.fid

    def sent(self):
        return [c[1:] for c in self.net.writes()]

    def test_two_looks_then_the_two_requests_in_order(self):
        self.one()
        self.run_job("--apply")
        self.assertEqual(self.sent(), [])
        self.run_job("--apply", after=10 * MIN)
        self.assertEqual(self.sent(), [])                             # too soon after the first look
        rep = self.run_job("--apply", after=20 * MIN)
        self.assertEqual(self.sent(), [("DELETE", f"/episodefile/{self.fid}", None),
                                       ("POST", f"/history/failed/{self.grab_id()}", None)], self.out)
        self.assertIn("FAKE REMOVED: Made Up Show S02E", self.out)
        for w in ("it is 300 MB, and the indexer said 1,000 MB", "Recycle Bin for 7 days", "searches for the episode again at once"):
            self.assertIn(w, self.out)
        self.assertEqual([(r["method"], r["phase"]) for r in self.journal()],
                         [("DELETE", "attempt"), ("DELETE", "ok"), ("POST", "attempt"), ("POST", "ok")])
        self.assertEqual([(x["by"], x["outcome"]) for x in rep["removed"]], [("auto", "ok")])

    def test_off_by_default_and_refused_while_off(self):
        self.one()
        self.cfg["queue_clean"] = {}
        self.assertIs(T.QUEUE_CLEAN_DEFAULTS["remove_imported_fakes"], False)
        self.twice()
        self.assertIn("REFUSED: --apply", self.out)
        self.twice("--search")
        self.assertEqual(self.sent(), [])

    def held(self, why, **kw):
        self.one(**kw)
        yield
        self.twice()
        self.assertEqual(self.sent(), [], self.out)
        self.assertIn(why, self.out)

    def test_no_recycle_bin(self):
        for _ in self.held("no Recycle Bin set"):
            self.tv["mm"] = {"recycleBin": "", "recycleBinCleanupDays": 7}

    def test_a_recycle_bin_that_is_not_said(self):
        for _ in self.held("didn't say whether"):
            self.tv["mm"] = {}

    def test_media_management_not_read(self):
        for _ in self.held("couldn't be read"):
            self.net.fail[("tv", "GET", "^/config/mediamanagement")] = (500, {})

    def test_a_read_only_library(self):
        for _ in self.held("Read only library"):
            self.cfg["instances"]["tv"]["mode"] = "protect"

    def test_quiet_hours(self):
        for _ in self.held("quiet hours"):
            self.cfg["queue_clean"]["quiet_hours"] = "00:00-23:59"

    def test_a_title_you_keep(self):
        for _ in self.held("Keep list"):
            for s in self.tv["series"].values():
                s["qualityProfileId"] = 2

    def test_another_library_that_cannot_be_read(self):
        for _ in self.held("tv2"):
            self.add("tv2")
            self.net.fail[("tv2", "GET", "^/series")] = (500, {})

    def test_another_library_with_the_same_file(self):
        for _ in self.held("not removed"):
            self.net.libs["tv2"] = dict(copy.deepcopy(self.tv), queue=[], history=[])
            self.cfg["instances"]["tv2"] = dict(self.cfg["instances"]["tv"], url=self.net.url + "/tv2")

    def test_a_release_marked_failed_before(self):
        for _ in self.held("marked failed already"):
            h = self.tv["history"][0]
            self.tv["history"].append(dict(h, id=self.new_id(), eventType="downloadFailed"))

    def test_report_only(self):
        self.one()
        self.cfg["report_only"] = {"enabled": True}
        self.twice()
        self.assertEqual((self.sent(), self.read(T.EARLY_FAKES_STATE)["removed"]), ([], []))
        self.assertIs(self.read(T.EARLY_FAKES_REPORT)["applied"], False)              # the look itself still ran to its end
        fid = self.fid
        self.main("act", "--do", "remove-fake", "--instance", "tv", "--item", str(self.tv["files"][fid]["seriesId"]), "--file",
                  str(fid), "--fname", self.tv["files"][fid]["relativePath"], "--understood")
        self.assertEqual((self.sent(), self.read(T.EARLY_FAKES_STATE)["removed"]), ([], []))

    def test_more_than_two_at_once_stop_it_all(self):
        for _ in range(3):
            self.one()
        self.twice()
        self.assertEqual(self.sent(), [])
        self.assertIn("FAKES HELD: 3", self.out)

    def test_one_a_library_a_run_and_two_a_day(self):
        self.one()
        self.one()
        self.twice()
        self.assertEqual(len(self.sent()), 2)                         # one file, its failed mark
        self.run_job("--apply", after=30 * MIN)
        self.assertEqual(len(self.sent()), 4)
        self.one()
        self.run_job("--apply", after=30 * MIN)
        self.run_job("--apply", after=30 * MIN)
        self.assertEqual(len(self.sent()), 4)
        self.assertIn("2 were removed in the last 24 hours", self.out)

    def test_a_file_put_back_is_left(self):
        self.one()
        f, ep = copy.deepcopy(self.tv["files"][self.fid]), self.tv["episodes"][self.e]
        self.twice()
        self.assertEqual(len(self.sent()), 2)
        self.tv["files"][self.fid] = f
        ep.update(episodeFileId=self.fid, hasFile=True)
        self.t += 2 * DAY
        self.twice()
        self.assertEqual(len(self.sent()), 2)
        self.assertIn("someone put it back", self.out)
        # the same when the delete was never confirmed: not tried again, and no word that somebody put it back
        path = self.spath(T.EARLY_FAKES_STATE)
        with open(path) as fh:
            st = json.load(fh)
        st["removed"][0]["outcome"] = "error"
        with open(path, "w") as fh:
            json.dump(st, fh)
        self.run_job("--apply", after=30 * MIN)
        self.assertEqual(len(self.sent()), 2)
        self.assertIn("Sonarr didn't confirm it", self.out)
        self.assertNotIn("someone put it back", self.out)

    def test_two_ever_for_one_episode(self):
        self.one()
        self.twice()
        for size, n in ((310 * MB, 4), (320 * MB, 4)):
            self.t += DAY + HOUR
            self.tv["episodes"][self.e]["airDateUtc"] = iso(self.t + 5 * DAY)
            self.fid = self.imported(self.e, size=size)
            self.twice()
            self.assertEqual(len(self.sent()), n, self.out)
        self.assertIn("2 fakes of this episode were removed already", self.out)

    def test_an_unclear_answer_is_never_sent_again_and_no_failed_mark_follows(self):
        self.one()
        self.net.fail[("tv", "DELETE", "^/episodefile/")] = None
        self.twice()
        self.assertEqual(len(self.sent()), 1)
        self.assertIn("may or may not be deleted", self.out)
        self.t += 2 * DAY
        self.twice()
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "unknown"])

    def test_a_state_that_cannot_be_read_stops_it(self):
        self.one()
        self.run_job("--apply")
        for bad in ("{", "[]", '{"seen": {}, "removed": [{"at": 1}]}'):
            with open(self.spath(T.EARLY_FAKES_STATE), "w") as fh:
                fh.write(bad)
            rep = self.run_job("--apply", "--search", after=30 * MIN)
            self.assertEqual(self.sent(), [], bad)
            self.assertTrue(rep["held"])
            with open(self.spath(T.EARLY_FAKES_STATE)) as fh:
                self.assertEqual(fh.read(), bad)                      # left as it is

    def test_a_state_that_is_gone_comes_back_from_the_report(self):
        self.one()
        self.twice()
        os.unlink(self.spath(T.EARLY_FAKES_STATE))
        self.run_job("--apply", after=30 * MIN)
        self.assertEqual(len(self.read(T.EARLY_FAKES_STATE)["removed"]), 1)

    def test_nothing_is_sent_when_the_state_cannot_be_saved(self):
        self.one()
        self.run_job("--apply")
        real = T.early_fakes_save

        def save(model, state):
            if state["removed"]:
                raise OSError("disk full")
            return real(model, state)
        with mock.patch.object(T, "early_fakes_save", save), self.assertRaises(OSError):
            self.run_job("--apply", after=30 * MIN)
        self.assertEqual(self.sent(), [])


class Searches(Base):
    def setUp(self):
        super().setUp()
        self.e = self.episode()
        self.imported(self.e)
        self.twice()
        self.net.calls.clear()

    def air(self, after):
        self.t = T.parse_utc(self.tv["episodes"][self.e]["airDateUtc"]) + after

    def test_once_after_it_aired(self):
        self.air(2 * HOUR)
        self.run_job("--search")
        self.assertEqual(self.net.writes(), [])
        self.air(4 * HOUR)
        self.run_job()                                                # no flag: said, not sent
        self.assertEqual(self.net.writes(), [])
        self.run_job("--search")
        self.run_job("--search", after=30 * MIN)
        self.assertEqual(self.net.writes(), [("tv", "POST", "/command", {"name": "EpisodeSearch", "episodeIds": [self.e]})])

    def test_not_when_it_has_a_file_is_not_monitored_or_too_late(self):
        ep = self.tv["episodes"][self.e]
        saved = self.read(T.EARLY_FAKES_STATE)
        for change, after in (({"hasFile": True}, 4 * HOUR), ({"monitored": False}, 4 * HOUR), ({}, 8 * DAY)):
            T.write_json_atomic(self.spath(T.EARLY_FAKES_STATE), saved)
            with mock.patch.dict(ep, change):
                self.air(after)
                self.run_job("--search")
            self.assertEqual(self.net.writes(), [], change)

    def test_a_moved_air_date_waits(self):
        self.air(4 * HOUR)
        self.tv["episodes"][self.e]["airDateUtc"] = iso(self.t + 5 * DAY)
        self.run_job("--search")
        self.assertEqual(self.net.writes(), [])


class Button(Base):
    """Remove this fake…: one file a press"""
    def press(self, *extra, item=None, file=None, fname=None):
        f = self.tv["files"].get(self.fid) or {}
        out = self.main("act", "--do", "remove-fake", "--instance", "tv", "--item", str(item or f.get("seriesId")), "--file",
                        str(file or self.fid), "--fname", fname or f.get("relativePath", "x"), *extra)
        try:
            return json.loads(out.strip().splitlines()[-1])
        except ValueError:
            return {"ok": False, "message": out}

    def setUp(self):
        super().setUp()
        self.cfg["queue_clean"] = {}                                  # its switch is about the automatic part alone
        self.e = self.episode()
        self.fid = self.imported(self.e)

    def test_the_preview_only_reads(self):
        pv = self.press("--preview")["preview"]
        self.assertEqual(self.net.writes(), [])
        self.assertEqual((pv["verdict"], pv["size"], pv["said"], pv["recycle"], pv["blocks"], pv["redownload"], pv["refused"]),
                         ("certain", 300 * MB, 1000 * MB, "/tv/.bin", True, True, None))

    def test_it_needs_the_tick(self):
        self.assertIn("tick", self.press()["message"])
        self.assertEqual(self.net.writes(), [])

    def test_the_two_requests(self):
        got = self.press("--understood")
        self.assertTrue(got["ok"], got)
        self.assertEqual([c[1:3] for c in self.net.writes()], [("DELETE", f"/episodefile/{self.fid}"),
                                                               ("POST", f"/history/failed/{self.grab_id()}")])
        self.assertIn("Recycle Bin", got["message"])
        self.assertEqual(self.read(T.EARLY_FAKES_STATE)["removed"][0]["by"], "button")

    def test_without_a_recycle_bin_it_says_gone_for_good(self):
        self.tv["mm"] = {"recycleBin": "", "recycleBinCleanupDays": 7}
        self.assertEqual(self.press("--preview")["preview"]["recycle"], "")
        self.assertIn("gone for good", self.press("--understood")["message"])

    def test_a_suspected_one_may_go_by_hand(self):
        self.tv["files"], self.tv["history"] = {}, []
        self.fid = self.imported(self.episode(), size=1000 * MB, name="readme.mkv")
        self.assertEqual(self.press("--preview")["preview"]["verdict"], "suspected")
        self.assertTrue(self.press("--understood")["ok"])

    def test_another_file_or_a_read_only_library_is_refused(self):
        self.assertIn("isn't one of the early episodes", self.press("--understood", file=998)["message"])
        self.assertIn("isn't one of the early episodes", self.press("--understood", fname="other.mkv")["message"])
        self.cfg["instances"]["tv"]["mode"] = "protect"
        self.assertIn("Read only", self.press("--understood")["message"])
        self.assertEqual(self.net.writes(), [])


class Gate(unittest.TestCase):
    """Client._early_fake_write: two paths, no body, each once, in order"""
    def cli(self, app="sonarr", protect=False, **bound):
        c = T.Client("http://arr/api/v3", "k", app, "tv", protect, retry_waits=[])
        c.sent = []
        c._send = lambda m, p, d: c.sent.append((m, p)) or {}
        c.safe_actions = True
        c.early_fake = dict({"delete": "/episodefile/7", "failed": "/history/failed/9", "step": 0}, **bound)
        return c

    def refused(self, c, method, path, body=None):
        n = len(c.sent)
        with self.assertRaises(T.Abort):
            c._req(method, path, body)
        self.assertEqual(len(c.sent), n)

    def test_in_order_and_once(self):
        c = self.cli()
        self.refused(c, "POST", "/history/failed/9")
        c.delete("/episodefile/7")
        self.refused(c, "DELETE", "/episodefile/7")
        c.post("/history/failed/9", None)
        self.refused(c, "POST", "/history/failed/9")
        self.assertEqual(c.sent, [("DELETE", "/episodefile/7"), ("POST", "/history/failed/9")])

    def test_everything_else_is_refused_while_it_is_bound(self):
        for m, p, b in (("DELETE", "/episodefile/8", None), ("DELETE", "/episodefile/7?x=1", None), ("DELETE", "/episodefile/7", {}),
                        ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [3]}), ("PUT", "/episodefile/7", None),
                        ("DELETE", "/episodefile/7\n", None), ("DELETE", "/episodefile/bulk", None)):
            self.refused(self.cli(), m, p, b)
        self.refused(self.cli(delete="/episodefile/bulk"), "DELETE", "/episodefile/bulk")
        self.refused(self.cli(delete="/series/7"), "DELETE", "/series/7")
        self.refused(self.cli(step=2), "DELETE", "/episodefile/7")

    def test_never_a_radarr_a_read_only_library_or_without_safe_actions(self):
        self.refused(self.cli(app="radarr"), "DELETE", "/episodefile/7")
        self.refused(self.cli(protect=True), "DELETE", "/episodefile/7")
        c = self.cli()
        c.safe_actions = False
        self.refused(c, "DELETE", "/episodefile/7")


if __name__ == "__main__":
    unittest.main()
