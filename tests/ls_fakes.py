"""Shared offline fakes for the Leaving Soon tests (delete, Seerr clear, detect deletions, more rules): an
in-memory Radarr/Sonarr behind the real arrtool.Client (its gates and journal run; only _send is replaced), a fake
Seerr on 127.0.0.1, and a Leaving Soon setup on the fake Plex of test_leaving_soon. Not a test module."""
import contextlib, copy, http.server, io, json, os, re, shutil, sys, tempfile, time, unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import arrtool as T  # noqa: E402
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import test_integration as I  # noqa: E402
import test_leaving_soon as L  # noqa: E402

DAY = 86400
NOW = int(time.time())
ARR_KEY = "0123456789abcdef0123456789abcdef"
SEERR_KEY = "seerr-key-9f8e7d6c5b4a"


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class FakeArr:
    """Radarr or Sonarr in memory: items, episode files, tags, media management, disks, history; DELETE of a title
    (with deleteFiles) or one episode file, PUT of a series, POST /command. Every call is recorded."""

    def __init__(self, app):
        self.app = app
        self.items, self.files, self.tags, self.history, self.commands = [], [], [], [], []
        self.mm = {"id": 1, "recycleBin": "/recycle"}
        self.roots, self.disks = [], []
        self.calls = []
        self.episodes = []              # Sonarr's /episode rows: {id, seriesId, seasonNumber, monitored}
        self.cascade = True             # a series PUT that flips a season's flag sets its episodes to match (Sonarr's)
        self.on_get = {}                # path -> callable(item) run on each GET of that path (a change meanwhile)

    def _item(self, i):
        return next((x for x in self.items if x["id"] == i), None)

    def handle(self, method, path, body):
        self.calls.append((method, path))
        u = urllib.parse.urlsplit(path)
        p, q = u.path, dict(urllib.parse.parse_qsl(u.query))
        kind = "movie" if self.app == "radarr" else "series"
        if method == "GET":
            if p == "/system/status":
                return {"appName": self.app.capitalize(), "version": "5.0.0"}
            if p == f"/{kind}":
                return copy.deepcopy(self.items)
            m = re.match(rf"^/{kind}/(\d+)$", p)
            if m:
                it = self._item(int(m.group(1)))
                if it is None:
                    raise RuntimeError(f"GET {path}: HTTP 404 not found")
                if p in self.on_get:
                    self.on_get[p](it)
                return copy.deepcopy(it)
            if p == "/qualityprofile":
                return [{"id": 1, "name": "1080p", "formatItems": []}]
            if p == "/tag":
                return copy.deepcopy(self.tags)
            if p == "/config/mediamanagement":
                return copy.deepcopy(self.mm)
            if p == "/rootfolder":
                return copy.deepcopy(self.roots)
            if p == "/diskspace":
                return copy.deepcopy(self.disks)
            if p == "/episodefile":
                return [copy.deepcopy(f) for f in self.files if f.get("seriesId") == int(q["seriesId"])]
            if p == "/episode":
                return [copy.deepcopy(e) for e in self.episodes if e.get("seriesId") == int(q["seriesId"])]
            if p == f"/history/{kind}":        # one title's whole history: "eventType" is the name, no paging
                return [copy.deepcopy(h) for h in self.history if h.get(f"{kind}Id") == int(q[f"{kind}Id"])]
            if p == "/history/since":
                return [copy.deepcopy(h) for h in self.history if h.get("eventType") == q.get("eventType")]
            raise RuntimeError(f"GET {path}: HTTP 404 unknown")
        if method == "DELETE":
            m = re.match(rf"^/{kind}/(\d+)$", p)
            if m:
                self.items = [x for x in self.items if x["id"] != int(m.group(1))]
                self.files = [f for f in self.files if f.get("movieId" if self.app == "radarr" else "seriesId")
                              != int(m.group(1))]
                return None
            m = re.match(r"^/episodefile/(\d+)$", p)
            if m:
                self.files = [f for f in self.files if f["id"] != int(m.group(1))]
                return None
            raise RuntimeError(f"DELETE {path}: HTTP 404")
        if method == "PUT":
            m = re.match(rf"^/{kind}/(\d+)$", p)
            if m:
                i = next(k for k, x in enumerate(self.items) if x["id"] == int(m.group(1)))
                if self.cascade and self.app == "sonarr":
                    was = {s_["seasonNumber"]: s_.get("monitored") for s_ in self.items[i].get("seasons") or []}
                    for s_ in body.get("seasons") or []:
                        if was.get(s_["seasonNumber"]) != s_.get("monitored"):
                            for e in self.episodes:
                                if e.get("seriesId") == body["id"] and e.get("seasonNumber") == s_["seasonNumber"]:
                                    e["monitored"] = s_.get("monitored")
                self.items[i] = copy.deepcopy(body)
                return body
            raise RuntimeError(f"PUT {path}: HTTP 404")
        if method == "POST" and p == "/command":
            self.commands.append(body)
            return {"id": len(self.commands), "status": "queued"}
        raise RuntimeError(f"{method} {path}: HTTP 405")


class FakeClient(T.Client):
    """the real Client (gates, journal), talking to a FakeArr"""

    def __init__(self, fake, name, protect=False):
        super().__init__("http://arr.invalid/api/v3", ARR_KEY, fake.app, name, protect, retry_waits=[])
        self.fake = fake

    def _send(self, method, path, data, drop=()):
        return self.fake.handle(method, path, json.loads(data) if data else None)


def movie(i, title, tmdb, size=4e9, tags=None, monitored=True):
    return {"id": i, "title": title, "year": 2000 + i, "tmdbId": tmdb, "monitored": monitored, "hasFile": True,
            "added": iso(NOW - 900 * DAY), "qualityProfileId": 1, "sizeOnDisk": size, "path": f"/movies/{title}",
            "tags": list(tags or [])}


def series(i, title, tvdb, seasons, tmdb=None):
    """seasons: {number: (files, monitored)}"""
    return {"id": i, "title": title, "year": 2000 + i, "tvdbId": tvdb, "tmdbId": tmdb, "monitored": True,
            "added": iso(NOW - 900 * DAY), "qualityProfileId": 1, "path": f"/tv/{title}", "tags": [],
            "statistics": {"episodeFileCount": sum(f for f, _ in seasons.values()),
                           "sizeOnDisk": 1e9 * sum(f for f, _ in seasons.values())},
            "seasons": [{"seasonNumber": n, "monitored": mon, "statistics": {"episodeFileCount": f,
                                                                               "sizeOnDisk": 1e9 * f}}
                        for n, (f, mon) in sorted(seasons.items())]}


class LsBase(unittest.TestCase):
    """Leaving Soon on the fake Plex, a FakeArr Radarr (Alpha, Bravo, Charlie, Delta past their grace period) and
    Sonarr (Show One, past its grace period). Watch history and Seerr off unless a test sets them."""
    DELETE = {"enabled": True, "max_per_batch": 3}

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.plex = L.FakePlex()
        self.srv = L.FakePlexServer(self.plex)
        self.addCleanup(self.srv.close)
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            cfg = json.load(fh)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg["plex"] = {"url": self.srv.url, "sections": ["Movies", "TV Shows"]}
        cfg["leaving_soon"] = {"enabled": True, "grace_days": 14, "delete": dict(self.DELETE), "libraries": {
            "radarr": {"section": "Movies", "watched_more_than_days": 365},
            "sonarr": {"section": "TV Shows", "watched_more_than_days": 365}}}
        self.cfg = cfg
        self.overlay = os.path.join(self.tmp, "overlay.json")
        I.wjson(self.overlay, {"schema": 1, "instances": {}})
        self.write_cfg()
        env = mock.patch.dict(os.environ, {"PLEX_TOKEN": L.TOKEN, "SEERR_API_KEY": SEERR_KEY})
        env.start()
        self.addCleanup(env.stop)
        self.radarr, self.sonarr = FakeArr("radarr"), FakeArr("sonarr")
        # the config's other libraries, empty: a delete reads each one first (a test may add a title, or drop one)
        self.others = {n: FakeArr(c["app"]) for n, c in cfg["instances"].items() if n not in ("radarr", "sonarr")}
        self.radarr.roots, self.sonarr.roots = [{"path": "/movies"}], [{"path": "/tv"}]   # the delete checks the folder
        for i, (t, tmdb) in enumerate([("Alpha", 101), ("Bravo", 102), ("Charlie", 103), ("Delta", 104)], start=1):
            self.radarr.items.append(movie(i, t, tmdb, size=i * 1e9))
            self.plex.movie(10 + i, t, tmdb, NOW - 800 * DAY)
        self.sonarr.items.append(series(1, "Show One", 501, {1: (2, True), 2: (1, True)}, tmdb=9501))
        self.sonarr.files = [{"id": 70 + k, "seriesId": 1, "seasonNumber": s, "dateAdded": iso(NOW - 700 * DAY)}
                             for k, s in enumerate([1, 1, 2])]
        self.plex.show(51, "Show One", 501, NOW - 400 * DAY)
        self.watch, self.seerr = {}, None
        self.entries = {"radarr": {}, "sonarr": {}}
        for i, tmdb in enumerate([101, 102, 103, 104], start=1):
            self.entry("radarr", f"tmdb:{tmdb}", i, str(10 + i))
        self.entry("sonarr", "tvdb:501", 1, "51")
        self.save_state()

    def entry(self, n, k, i, rk, **kw):
        e = {"title": next(x["title"] for x in self.arr(n).items if x["id"] == i), "id": i, "rk": rk,
             "entered": NOW - 20 * DAY, "deadline": NOW - 6 * DAY, "status": "in", "reason": "rules"}
        e.update(kw)
        self.entries[n][k] = e

    def arr(self, n):
        return self.radarr if n == "radarr" else self.sonarr

    def save_state(self, held=None):
        """the state, and the collections as the last sync left them: the delete reads them again (1.2.7)"""
        for rk, sec, n in (("890", "1", "radarr"), ("891", "2", "sonarr")):
            self.plex.collections[rk] = {"title": "Leaving Soon", "section": sec, "smart": False, "members": [
                e["rk"] for e in self.entries[n].values() if e.get("status") in ("in", "owner")]}
        st = {"instances": {n: {"synced_at": NOW - 3600, "entries": es, "held": (held or {}).get(n, {})}
                            for n, es in self.entries.items()}}
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)

    def state(self):
        with open(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)) as fh:
            return json.load(fh)

    def write_cfg(self):
        self.cpath = os.path.join(self.tmp, "instances.json")
        I.wjson(self.cpath, self.cfg)

    def model(self):
        return T.Model(config_path=self.cpath, overlay_path=self.overlay)

    def clients(self):
        return {"radarr": (FakeClient(self.radarr, "radarr"), "radarr", "5.0.0"),
                "sonarr": (FakeClient(self.sonarr, "sonarr"), "sonarr", "4.0.0"),
                **{n: (FakeClient(f, n), f.app, "5.0.0") for n, f in self.others.items()}}

    @contextlib.contextmanager
    def patched(self):
        cl = self.clients()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: {
                n: v for n, v in cl.items() if not only or n in only}), \
                mock.patch.object(T, "ls_seerr_now", lambda model: self.seerr), \
                mock.patch.object(T, "_leaving_soon_inputs", lambda *a: (self.watch, self.seerr)):
            yield cl

    def run_cmd(self, fn, **kw):
        """-> (rc, the JSON result or the STOP text, stdout)"""
        args = dict({"only": None, "sel": None, "preview": False, "understood": False, "no_recycle_understood": False,
                     "seerr_clear": False, "seerr_only": False, "refresh": False}, **kw)
        out = io.StringIO()
        with self.patched(), contextlib.redirect_stdout(out):
            try:
                rc = fn(self.model(), type("A", (), args)())
            except T.Abort as e:
                return 2, str(e), out.getvalue()
        lines = [x for x in out.getvalue().splitlines() if x.startswith("{")]
        return rc or 0, (json.loads(lines[-1]) if lines else None), out.getvalue()

    def ls_delete(self, *sels, **kw):
        """shown: what the confirm page listed; without it every season of a per_season library, as if all were listed, and of
        another library each title's size now"""
        libs, fakes = self.cfg["leaving_soon"]["libraries"], dict(self.others, radarr=self.radarr, sonarr=self.sonarr)
        shown = []
        for s in sels if "shown" not in kw else ():
            if not T.LS_SEL_RX.match(s):
                continue
            n, k = s.split(":", 1)
            it = next((x for x in getattr(fakes.get(n), "items", ()) for a in ("radarr", "sonarr") if T.ls_key(a, x) == k), {})
            shown.append(s + "=" + (",".join(f"{i}:{v.removeprefix('size:')}" for i, v in T.ls_season_sizes(it, range(10)).items())
                                    if (libs.get(n) or {}).get("per_season") else T.ls_size_shown(T.ls_item_size(it))))
        kw.setdefault("shown", shown)
        return self.run_cmd(T.cmd_ls_delete, sel=list(sels), **kw)

    def journal(self):
        d = os.path.join(self.cfg["state_dir"], "journals")
        rows = []
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.startswith("actions-"):
                with open(os.path.join(d, f)) as fh:
                    rows += [json.loads(x) for x in fh if x.strip()]
        return rows

    def deletes(self, fake):
        return [c for c in fake.calls if c[0] == "DELETE"]


class FakeSeerr:
    """GET /api/v1/request (paged), /api/v1/movie/<tmdb>, /api/v1/tv/<tmdb>; DELETE /api/v1/request/<id> and
    /api/v1/media/<id>. Records every call and the key it was given."""

    def __init__(self):
        self.requests, self.media, self.calls, self.keys = [], {}, [], set()
        self.fail_delete = set()            # request ids whose delete fails inside Seerr

    def handle(self, method, path, q, key):
        self.keys.add(key)
        self.calls.append((method, path))
        if method == "GET" and path == "/api/v1/request":
            skip, take = int(q.get("skip", 0)), int(q.get("take", 20))
            return 200, {"pageInfo": {"pages": -(-len(self.requests) // take), "pageSize": take,
                                      "results": len(self.requests), "page": skip // take + 1},
                         "results": self.requests[skip:skip + take]}
        m = re.match(r"^/api/v1/(movie|tv)/(\d+)$", path)
        if method == "GET" and m:
            mi = self.media.get((m.group(1), int(m.group(2))))
            return 200, {"id": int(m.group(2)), "mediaInfo": mi} if mi else {"id": int(m.group(2))}
        m = re.match(r"^/api/v1/request/(\d+)$", path)
        if method == "GET" and m:
            r = next((r for r in self.requests if r["id"] == int(m.group(1))), None)
            return (200, r) if r else (404, {"message": "Request not found."})
        m = re.match(r"^/api/v1/(request|media)/(\d+)$", path)
        if method == "DELETE" and m:
            if m.group(1) == "request":
                # any error on the way is this same 404, with the request still there (server/routes/request.ts,
                # seerr 18a90b4e): a 404 doesn't say it is gone
                if int(m.group(2)) in self.fail_delete:
                    return 404, {"message": "Request not found."}
                before = len(self.requests)
                self.requests = [r for r in self.requests if r["id"] != int(m.group(2))]
                return (204, None) if len(self.requests) < before else (
                    404, {"message": "Request not found."})
            return 204, None
        return 404, {}


class FakeSeerrServer:
    def __init__(self, fake):
        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                u = urllib.parse.urlsplit(self.path)
                code, body = fake.handle(self.command, u.path, dict(urllib.parse.parse_qsl(u.query)),
                                         self.headers.get("X-Api-Key"))
                data = b"" if body is None else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_DELETE = do_POST = do_PUT = _do

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        _testenv.serve(self.httpd)

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
