"""A small fake Radarr and Sonarr on 127.0.0.1 for tests that run a real arrtool process (the lookup worker's tests,
tests/test_lookup_worker.py): GETs only, fixed answers, every other method refused. It counts the requests it gets,
so a test can say a run read the app. Not a test module."""
import http.server
import json
import os
import re
import tempfile
import threading
import time
import urllib.parse

KEY = "fakearr-test-key-0123456789abcdef"

MOVIE = {"id": 7, "title": "Fake Movie", "year": 2011, "monitored": True, "status": "released", "path": "/m/Fake Movie",
         "sizeOnDisk": 4000000000, "titleSlug": "fake-movie", "tmdbId": 100, "imdbId": "tt0000100",
         "qualityProfileId": 1, "hasFile": True, "isAvailable": True, "inCinemas": "2011-01-01T00:00:00Z",
         "movieFile": {"id": 70, "relativePath": "Fake.Movie.2011.1080p.BluRay.x265-GRP.mkv", "size": 4000000000,
                       "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080}}, "customFormatScore": 10}}
SERIES = {"id": 9, "title": "Fake Show", "year": 2015, "monitored": True, "status": "continuing", "path": "/t/Fake Show",
          "titleSlug": "fake-show", "tvdbId": 900, "imdbId": "tt0000900", "qualityProfileId": 1,
          "statistics": {"sizeOnDisk": 2000000000, "episodeFileCount": 1, "episodeCount": 2},
          "seasons": [{"seasonNumber": 1, "monitored": True,
                       "statistics": {"episodeFileCount": 1, "episodeCount": 2, "sizeOnDisk": 2000000000}}]}
PROFILES = [{"id": 1, "name": "HD", "upgradeAllowed": True, "cutoff": 7, "cutoffFormatScore": 0, "minFormatScore": 0,
             "formatItems": [], "items": [{"quality": {"id": 7, "name": "Bluray-1080p"}, "allowed": True}]}]


def _answer(app, path, q):
    """the JSON an app gives for one GET path (no /api/v3), or None for 404"""
    if path == "/system/status":
        return {"appName": app.capitalize(), "version": "5.2.0.0" if app == "radarr" else "4.0.0.0",
                "instanceName": app.capitalize(), "startTime": "2026-01-01T00:00:00Z"}
    if path == "/qualityprofile":
        return PROFILES
    if path == "/customformat":
        return []
    if path == "/parse":
        t = (q.get("title") or [""])[0]
        return {"title": t, "customFormats": [], "customFormatScore": 0,
                "parsedMovieInfo" if app == "radarr" else "parsedEpisodeInfo": {"releaseGroup": "GRP",
                                                                                "quality": {"quality": {"name": "Bluray-1080p"}}}}
    if app == "radarr":
        if path == "/movie":
            return [MOVIE]
        if path == "/movie/7":
            return MOVIE
        if re.match(r"^/movie/\d+\Z", path):
            return None
        if path == "/moviefile":
            return [MOVIE["movieFile"]]
        if path == "/history/movie":
            return [{"date": "2026-01-01T00:00:00Z", "eventType": "grabbed", "sourceTitle": "Fake.Movie.2011.1080p-GRP",
                     "quality": {"quality": {"name": "Bluray-1080p"}}, "customFormatScore": 10, "data": {}}]
        if path == "/collection":
            return []
    else:
        if path == "/series":
            return [SERIES]
        if path == "/series/9":
            return SERIES
        if re.match(r"^/series/\d+\Z", path):
            return None
        if path == "/episodefile":
            return [{"id": 90, "seasonNumber": 1, "relativePath": "Season 01/Fake.Show.S01E01.1080p.WEB.x265-GRP.mkv",
                     "size": 2000000000, "quality": {"quality": {"name": "WEBDL-1080p"}}, "customFormatScore": 5}]
        if path == "/episode":
            return [{"id": 91, "seasonNumber": 1, "episodeNumber": 1, "title": "One", "airDateUtc": "2015-01-01T00:00:00Z",
                     "monitored": True, "hasFile": True, "episodeFileId": 90},
                    {"id": 92, "seasonNumber": 1, "episodeNumber": 2, "title": "Two", "airDateUtc": "2015-01-08T00:00:00Z",
                     "monitored": True, "hasFile": False, "episodeFileId": 0}]
        if path == "/history/series":
            return []
    if path.startswith("/wanted/"):
        return {"page": int((q.get("page") or ["1"])[0]), "pageSize": 50, "totalRecords": 0, "records": []}
    if path in ("/calendar", "/queue", "/history", "/blocklist", "/tag", "/health", "/config/naming",
                "/config/mediamanagement", "/indexer", "/downloadclient"):
        return {"records": [], "totalRecords": 0} if path in ("/queue", "/history", "/blocklist") else []
    return None


class LongShow:
    """a made-up series of many episodes (id 9, seasons of 20) for a FakeArr("sonarr"). As Sonarr does, a file or a
    history row costs time on every read (it works out each one's custom formats then): per_file and per_row seconds.
    .asked: [(path, how many rows)], in the order they were answered. old: a Sonarr that ignores seriesIds and
    episodeFileIds"""

    def __init__(self, episodes=800, history=2500, per_file=0.0, per_row=0.0, old=False):
        self.per_file, self.per_row, self.old, self.asked = per_file, per_row, old, []
        self.files = [{"id": 5000 + i, "seriesId": 9, "seasonNumber": i // 20 + 1, "customFormatScore": 100,
                       "relativePath": f"Season {i // 20 + 1:02d}/Long.Show.S{i // 20 + 1:02d}E{i % 20 + 1:02d}"
                                       ".1080p.WEB.x265-GRP.mkv", "size": 1000000000, "qualityCutoffNotMet": False,
                       "quality": {"quality": {"name": "WEBDL-1080p"}}} for i in range(episodes)]
        self.eps = [{"id": 1000 + i, "seriesId": 9, "seasonNumber": i // 20 + 1, "episodeNumber": i % 20 + 1,
                     "title": f"Part {i + 1}", "airDateUtc": "2015-01-01T00:00:00Z", "monitored": True,
                     "hasFile": True, "episodeFileId": 5000 + i} for i in range(episodes)]
        self.history = [{"id": i, "seriesId": 9, "episodeId": 1000 + i % episodes, "eventType": "grabbed",
                         "date": f"2026-01-01T{i // 3600:02d}:{i // 60 % 60:02d}:{i % 60:02d}Z",
                         "sourceTitle": f"Long.Show.{i}", "data": {}} for i in range(history)]
        ns = sorted({f["seasonNumber"] for f in self.files})
        self.series = dict(SERIES, title="Long Show", statistics={"sizeOnDisk": episodes * 10 ** 9,
                                                                  "episodeFileCount": episodes, "episodeCount": episodes},
                           seasons=[{"seasonNumber": n, "monitored": True, "statistics": {
                               "episodeFileCount": 20, "episodeCount": 20, "sizeOnDisk": 20 * 10 ** 9}} for n in ns])

    def answer(self, path, q):
        if path == "/series/9":
            return self.series
        if path == "/series":
            return [self.series]
        out, each = None, 0.0
        if path == "/episode":
            out = self.eps
        elif path == "/episodefile":
            ids = {int(x) for x in q.get("episodeFileIds") or []}
            out = self.files if "seriesId" in q or self.old else [f for f in self.files if f["id"] in ids]
            each = self.per_file
        elif path == "/history/series":
            out, each = self.history, self.per_row
        elif path == "/history" and "pageSize" in q:
            rows = sorted(self.history, key=lambda r: r["date"], reverse=True)[:int(q["pageSize"][0])]
            out = {"records": [dict(r, seriesId=3) for r in rows] if self.old else rows, "totalRecords": len(self.history)}
            each = self.per_row
        if out is None:
            return None
        n = len(out["records"]) if isinstance(out, dict) else len(out)
        time.sleep(n * each)
        self.asked.append((path, n))
        return out


class FakeArr:
    """one fake app: .url (no /api/v3), .hits (GET paths it answered), .delay ({path: seconds} before an answer),
    .long (a LongShow: its own answers and delays first), .stop()"""

    def __init__(self, app, long=None):
        self.app, self.hits, self.delay, self.long = app, [], {}, long
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _refuse(self):
                self.send_response(405)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_POST = do_PUT = do_DELETE = _refuse

            def do_GET(self):
                u = urllib.parse.urlsplit(self.path)
                path = re.sub(r"^/api/v\d+", "", u.path)
                if self.headers.get("X-Api-Key") != KEY:
                    self.send_response(401)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                me.hits.append(path)
                if me.delay.get(path):
                    time.sleep(me.delay[path])
                q = urllib.parse.parse_qs(u.query)
                body = me.long.answer(path, q) if me.long is not None else None
                if body is None:
                    body = _answer(me.app, path, q)
                data = json.dumps(body).encode() if body is not None else b'{"message": "NotFound"}'
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.t = threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.t.start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


class LiveArr:
    """a fake app that can be written to: arrtool's in-memory MemArr behind HTTP on 127.0.0.1, for tests that run plan,
    Apply and the config check as real arrtool processes. .url, .mem (the state), .key (the one key it takes), .stop()"""

    def __init__(self, mem, key=KEY):
        self.mem, self.key, self.down = mem, key, False
        me, lock = self, threading.Lock()

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, code, body=None):
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _do(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.headers.get("X-Api-Key") != me.key:
                    return self._answer(401)
                if me.down:
                    return self._answer(503, {"message": "down"})
                path = re.sub(r"^/api/v\d+", "", self.path)
                fn = getattr(me.mem, self.command.lower())
                try:
                    with lock:
                        got = fn(path, json.loads(raw)) if self.command in ("POST", "PUT") else fn(path)
                except KeyError:
                    return self._answer(404, {"message": "NotFound"})
                except RuntimeError as e:
                    return self._answer(400, {"message": str(e)})
                return self._answer(200, got)

            do_GET = do_POST = do_PUT = do_DELETE = _do

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


def static_config(root, radarr_url, sonarr_url, extra=None):
    """a static config for both fake apps in root (instances.json, an empty overlay.json, a state folder) -> path"""
    state = os.path.join(root, "state")
    os.makedirs(state, exist_ok=True)
    cfg = {"schema": 1, "connection": {"method": "static"}, "state_dir": state,
           "instances": {"radarr": {"app": "radarr", "url": radarr_url, "api_key_env": "FAKEARR_RADARR_API_KEY",
                                    "mode": "protect"},
                         "sonarr": {"app": "sonarr", "url": sonarr_url, "api_key_env": "FAKEARR_SONARR_API_KEY",
                                    "mode": "protect"}}}
    cfg.update(extra or {})
    path = os.path.join(root, "instances.json")
    with open(path, "w") as fh:
        json.dump(cfg, fh)
    with open(os.path.join(root, "overlay.json"), "w") as fh:
        json.dump({}, fh)
    return path


def tempdir():
    return tempfile.mkdtemp(prefix="fakearr-")
