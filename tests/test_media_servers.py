"""Jellyfin and Emby (library check, date-added fix, Leaving Soon collections, watch history), the
cross-seed guard on the page's Remove from queue, the Apps drill-down, the recent upgrades feed and the notification
preview. Fake Jellyfin/Emby servers (real HTTP on 127.0.0.1, so MediaServerClient runs as it does live) next to
MemArr. Offline: no real server is ever called. Run: python3 -m unittest discover -s tests -v"""
import contextlib, glob, http.server, io, json, os, re, shutil, sys, tempfile, threading, time, unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_leaving_soon as LS  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_container as CT  # noqa: E402

KEY = {"jellyfin": "jf-test-key-0a1b2c3d4e5f6a7b", "emby": "emby-test-key-9f8e7d6c5b4a3f2e"}
DAY = 86400
NOW = int(time.time())
UID = "u0000000000000000000000000000001"
UID2 = "u0000000000000000000000000000002"
LIB_M, LIB_T = "f" * 31 + "1", "f" * 31 + "2"


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%S.0000000Z", time.gmtime(ts))


def hexid(n):
    return f"{n:032x}"


class FakeMS:
    """the endpoints MediaServerClient uses, for one kind. Jellyfin wants `Authorization: MediaBrowser ...
    Token="<key>"`; Emby wants X-Emby-Token and serves under /emby. Unknown requests are a 404 and are recorded."""

    def __init__(self, kind):
        self.kind = kind
        self.libs = [{"Name": "Movies", "CollectionType": "movies", "ItemId": LIB_M, "Locations": ["/media/movies"]},
                     {"Name": "Shows", "CollectionType": "tvshows", "ItemId": LIB_T, "Locations": ["/media/tv"]},
                     {"Name": "Music", "CollectionType": "music", "ItemId": "f" * 31 + "3", "Locations": ["/m"]}]
        self.users = [{"Id": UID, "Name": "owner", "Policy": {"IsAdministrator": True, "IsDisabled": False}},
                      {"Id": UID2, "Name": "kid", "Policy": {"IsAdministrator": False, "IsDisabled": False}}]
        self.items = {}            # id -> item (with "_lib")
        self.played = {}           # (uid, id) -> UserData
        self.sessions = []         # GET /Sessions
        self.swaps = False         # Jellyfin 12: a list asked without a user holds the collection, not the titles in it
        self.requests, self.writes, self.unknown, self.bad_auth, self.headers = [], [], [], 0, []
        self.reset_on_write = False
        self._n = 900

    def movie(self, n, name, tmdb, created, path=None, year=2000):
        i = hexid(n)
        self.items[i] = {"Id": i, "Name": name, "Type": "Movie", "ProviderIds": {"Tmdb": str(tmdb)},
                         "DateCreated": iso(created), "ProductionYear": year, "_lib": LIB_M,
                         "Path": path or f"/media/movies/{name}/{name}.mkv", "Genres": ["Drama"], "Tags": ["x"]}
        return i

    def series(self, n, name, tvdb, created=None):
        i = hexid(n)
        self.items[i] = {"Id": i, "Name": name, "Type": "Series", "ProviderIds": {"Tvdb": str(tvdb)},
                         "DateCreated": iso(created or NOW - 900 * DAY), "_lib": LIB_T}
        return i

    def episode(self, n, series_id, season, ep, created, path=None):
        i = hexid(n)
        s = self.items[series_id]
        self.items[i] = {"Id": i, "Name": f"Ep {season}x{ep}", "Type": "Episode", "SeriesId": series_id,
                         "SeriesName": s["Name"], "ParentIndexNumber": season, "IndexNumber": ep,
                         "ProviderIds": {"Tvdb": f"9{n}"}, "DateCreated": iso(created), "_lib": LIB_T,
                         "Path": path or f"/media/tv/{s['Name']}/S{season:02d}E{ep:02d}.mkv"}
        return i

    def play(self, iid, last, uid=UID, count=1):
        self.played[(uid, iid)] = {"Played": True, "PlayCount": count, "LastPlayedDate": iso(last)}

    def half(self, iid, last, uid=UID):
        """started and stopped before the end: a play count and a date, but not Played (what IsPlayed asks for)"""
        self.played[(uid, iid)] = {"Played": False, "PlayCount": 1, "LastPlayedDate": iso(last)}

    def created(self, iid):
        return T._ms_ts(self.items[iid]["DateCreated"])

    def boxsets(self, name="Leaving Soon"):
        return [x for x in self.items.values() if x["Type"] == "BoxSet" and x["Name"] == name]

    def members(self, name="Leaving Soon"):
        b = self.boxsets(name)
        return set(b[0]["_members"]) if b else set()

    def public(self, x, uid=None):
        d = {k: v for k, v in x.items() if not k.startswith("_")}
        if uid:
            d["UserData"] = dict(self.played.get((uid, x["Id"])) or {"Played": False, "PlayCount": 0})
        return d

    def authed(self, h):
        if self.kind == "jellyfin":
            return f'Token="{KEY["jellyfin"]}"' in (h.get("Authorization") or "")
        return h.get("X-Emby-Token") == KEY["emby"]

    def query(self, q, uid=None):
        types = set((q.get("IncludeItemTypes") or "").split(",")) - {""}
        pid = q.get("ParentId")
        rows = []
        if q.get("Ids") and q.get("Recursive") != "true":
            return {"Items": [], "TotalRecordCount": 0}      # ids alone, without Recursive, may find nothing
        for x in self.items.values():
            if pid and pid in self.items and self.items[pid]["Type"] == "BoxSet":
                # a collection's members are linked children: listed only in a user's view (as Jellyfin does)
                if not uid or x["Id"] not in self.items[pid]["_members"]:
                    continue
            elif pid and pid not in (x.get("_lib"), x.get("SeriesId")):
                continue
            if pid and pid == x.get("SeriesId") and x.get("LocationType") == "Virtual":
                continue                     # asked by its series, Jellyfin leaves out an episode without a file; by its library it doesn't
            if types and x["Type"] not in types:
                continue
            if q.get("Ids") and x["Id"] not in q["Ids"].split(","):
                continue
            if q.get("Filters") == "IsPlayed" and not (self.played.get((uid, x["Id"])) or {}).get("Played"):
                continue
            rows.append(self.public(x, uid))
        if self.swaps and not uid and str(q.get("CollapseBoxSetItems")).lower() != "false" and types & {"Movie", "Series"}:
            boxes = [b for b in self.items.values() if b["Type"] == "BoxSet"]
            held = {i for b in boxes for i in b["_members"]}
            hit = {x["Id"] for x in rows} & held
            rows = [x for x in rows if x["Id"] not in hit] + [self.public(b) for b in boxes if hit & set(b["_members"])]
        start, lim = int(q.get("StartIndex", 0)), int(q.get("Limit", 10 ** 6))
        return {"Items": rows[start:start + lim], "TotalRecordCount": len(rows)}

    def handle(self, method, path, q, headers, body):
        self.requests.append(f"{method} {path}?{urllib.parse.urlencode(q)}")
        self.headers.append(dict(headers))
        if self.kind == "emby":
            if not path.startswith("/emby/"):
                return 404, {}
            path = path[len("/emby"):]
        if not self.authed(headers):
            self.bad_auth += 1
            return 401, {}
        parts = path.strip("/").split("/")
        if method == "GET":
            if path == "/System/Info":
                return 200, {"Version": "10.10.3", "ServerName": "fake"}
            if path == "/Library/VirtualFolders":
                return 200, self.libs
            if path == "/Users":
                return 200, self.users
            if path == "/Sessions":
                return 200, self.sessions
            if path == "/Items":
                return 200, self.query(q, q.get("userId") if self.kind == "jellyfin" else None)
            if len(parts) == 3 and parts[0] == "Users" and parts[2] == "Items":
                return 200, self.query(q, parts[1])
            if len(parts) == 4 and parts[0] == "Users" and parts[2] == "Items":
                x = self.items.get(parts[3])
                return (404, {}) if x is None else (200, self.public(x, parts[1]))
            if len(parts) == 2 and parts[0] == "Items" and self.kind == "jellyfin" and q.get("userId"):
                x = self.items.get(parts[1])
                return (404, {}) if x is None else (200, self.public(x, q["userId"]))
        if method == "POST" and len(parts) == 2 and parts[0] == "Items":
            self.writes.append((method, path, dict(q), body))
            x = self.items.get(parts[1])
            if x is None or not isinstance(body, dict) or body.get("Id") != parts[1]:
                return 400, {}
            x["DateCreated"] = body["DateCreated"] if not self.reset_on_write else iso(NOW)
            return 204, None
        if method == "POST" and path == "/Collections":
            self.writes.append((method, path, dict(q), body))
            self._n += 1
            i = hexid(self._n)
            self.items[i] = {"Id": i, "Name": q["Name"], "Type": "BoxSet", "_members": q["Ids"].split(","),
                             "_lib": None}
            return 200, {"Id": i}
        if method in ("POST", "DELETE") and len(parts) == 3 and parts[0] == "Collections" and parts[2] == "Items":
            self.writes.append((method, path, dict(q), body))
            b = self.items.get(parts[1])
            if b is None or b["Type"] != "BoxSet":
                return 404, {}
            for i in q["Ids"].split(","):
                if method == "POST" and i not in b["_members"]:
                    b["_members"].append(i)
                if method == "DELETE" and i in b["_members"]:
                    b["_members"].remove(i)
            return 204, None
        self.unknown.append(f"{method} {path}")
        return 404, {}


class FakeMSServer:
    def __init__(self, fake):
        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                u = urllib.parse.urlsplit(self.path)
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                body = json.loads(raw) if raw.strip() else None
                code, ans = fake.handle(self.command, u.path, dict(urllib.parse.parse_qsl(u.query)), self.headers,
                                        body)
                data = b"" if ans is None else json.dumps(ans).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_DELETE = do_PUT = _do

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        _testenv.serve(self.httpd)

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def ev(kind, item_id, ts, app="radarr", reason=None):
    key = "movieId" if app == "radarr" else "episodeId"
    return {"eventType": kind, key: item_id, "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)),
            "data": {"reason": reason} if reason else {}}


class Base(unittest.TestCase):
    KIND = "jellyfin"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ms = FakeMS(self.KIND)
        self.srv = FakeMSServer(self.ms)
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            cfg = json.load(fh)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg[self.KIND] = {"url": self.srv.url, "path_map": {"/media": "/data/media"},
                          "sections": {"Movies": ["radarr"], "Shows": ["sonarr"]}}
        self.cfg = cfg
        self.write_cfg()
        env = mock.patch.dict(os.environ, {"JELLYFIN_API_KEY": KEY["jellyfin"], "EMBY_API_KEY": KEY["emby"]})
        env.start()
        self.addCleanup(env.stop)
        self.radarr = T.MemArr("radarr")
        self.sonarr = T.MemArr("sonarr")
        self.radarr.rootfolder = [{"path": "/data/media/movies"}]
        self.sonarr.rootfolder = [{"path": "/data/media/tv"}]

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_cfg(self):
        self.cpath = os.path.join(self.tmp, "instances.json")
        with open(self.cpath, "w") as fh:
            json.dump(self.cfg, fh)

    def model(self):
        return T.Model(config_path=self.cpath, need_overlay=False)

    def clients(self):
        return {"radarr": (self.radarr, "radarr", "7.0.3"), "sonarr": (self.sonarr, "sonarr", "4.0.20")}

    def run_cmd(self, name, **kw):
        args = dict({"only": None, "days": 2, "apply": False, "show": 0, "undo": None, "server": None}, **kw)
        out, err = io.StringIO(), io.StringIO()
        fn = {"media-addedat": T.cmd_media_addedat, "media-snapshot": T.cmd_media_snapshot,
              "media-check": T.cmd_media_check}[name]
        with mock.patch.object(T, "connect", lambda model, only=None, **k: self.clients()), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = fn(self.model(), type("A", (), args)())
            except (T.Abort, SystemExit) as e:
                return 2, out.getvalue() + err.getvalue() + str(e)
        return rc, out.getvalue() + err.getvalue()

    def upgrade(self, arr, item_id, ts, app="radarr"):
        arr.history += [ev("movieFileDeleted" if app == "radarr" else "episodeFileDeleted", item_id, ts, app,
                           reason="Upgrade"), ev("downloadFolderImported", item_id, ts, app)]

    def journals(self, pat):
        return sorted(glob.glob(os.path.join(self.cfg["state_dir"], "journals", pat)))


# ----------------------------------------------------------------------------------------------- the client itself
class Client(Base):
    def mc(self, kind=None):
        kind = kind or self.KIND
        return T.MediaServerClient(kind, self.cfg[kind])

    def test_jellyfin_auth_header_and_key_never_in_a_url(self):
        mc = self.mc()
        self.assertEqual(mc.get("/System/Info")["Version"], "10.10.3")
        h = self.ms.headers[-1]
        self.assertIn('MediaBrowser Client="Optimizearr"', h["Authorization"])
        self.assertIn(f'Token="{KEY["jellyfin"]}"', h["Authorization"])
        self.assertNotIn("X-Emby-Token", h)
        self.assertFalse(any(KEY["jellyfin"] in r for r in self.ms.requests))
        self.assertEqual(self.ms.bad_auth, 0)

    def test_redaction_covers_both_header_forms(self):
        self.mc()
        txt = T.redact(f'Authorization: MediaBrowser Token="{KEY["jellyfin"]}" and X-Emby-Token: {KEY["emby"]}')
        self.assertNotIn(KEY["jellyfin"], txt)
        self.assertNotIn(KEY["emby"], txt)

    def test_libraries_movie_and_tv_only(self):
        libs = T.ms_libraries(self.mc())
        self.assertEqual([(x["title"], x["type"]) for x in libs], [("Movies", "movie"), ("Shows", "show")])

    def test_paging(self):
        for n in range(1, 8):
            self.ms.movie(n, f"M{n}", 100 + n, NOW - DAY)
        with mock.patch.object(T, "MS_PAGE", 3):
            rows = list(self.mc().items("/Items", ParentId=LIB_M, IncludeItemTypes="Movie"))
        self.assertEqual(len(rows), 7)
        starts = [re.search(r"StartIndex=(\d+)", r).group(1) for r in self.ms.requests if "StartIndex" in r]
        self.assertEqual(starts, ["0", "3", "6"])

    def test_item_read_uses_userid_and_falls_back(self):
        i = self.ms.movie(1, "A", 1, NOW - DAY)
        mc = self.mc()
        ts, dto = mc.date_created(i)
        self.assertEqual(ts, self.ms.created(i))
        self.assertTrue(any(r.startswith(f"GET /Items/{i}?userId={UID}") for r in self.ms.requests))
        orig = self.ms.handle

        def no_new_route(method, path, q, h, b):          # an older Jellyfin: only /Users/{uid}/Items/{id}
            if method == "GET" and path == f"/Items/{i}":
                return 404, {}
            return orig(method, path, q, h, b)
        self.ms.handle = no_new_route
        self.assertEqual(mc.item(i)["Id"], i)

    def test_write_gate_allows_only_the_two_writes(self):
        i = self.ms.movie(1, "A", 1, NOW - 10 * DAY)
        mc = self.mc()
        mc.collection_name = "Leaving Soon"
        mc.collection_ids.add("c" * 32)
        _, dto = mc.date_created(i)
        ok = dict(dto, DateCreated=T.ms_iso(NOW - 400 * DAY))
        self.assertIsNone(mc.write_refusal("POST", f"/Items/{i}", None, ok))
        self.assertIsNone(mc.write_refusal("POST", "/Collections", {"Name": "Leaving Soon", "Ids": i,
                                                                     "IsLocked": "false"}))
        self.assertIsNone(mc.write_refusal("POST", f"/Collections/{'c' * 32}/Items", {"Ids": i}))
        self.assertIsNone(mc.write_refusal("DELETE", f"/Collections/{'c' * 32}/Items", {"Ids": i}))
        refused = [
            ("DELETE", f"/Items/{i}", None, None),                                    # delete an item
            ("DELETE", f"/Items/{'c' * 32}", None, None),                             # delete the collection
            ("DELETE", "/Items", {"Ids": i}, None),
            ("POST", f"/Items/{i}", None, dict(ok, Name="Renamed")),                  # more than the date
            ("POST", f"/Items/{i}", None, dict(dto, DateCreated=T.ms_iso(NOW + 30 * DAY))),   # later than now
            ("POST", f"/Items/{hexid(2)}", None, dict(ok, Id=hexid(2))),              # an item not read first
            ("POST", f"/Items/{i}/Refresh", {}, None),
            ("POST", "/Collections", {"Name": "Other", "Ids": i}, None),              # another collection
            ("POST", f"/Collections/{'d' * 32}/Items", {"Ids": i}, None),
            ("DELETE", f"/Collections/{'c' * 32}/Items", {"Ids": f"{i},{hexid(2)}"}, None),   # more than one
            ("POST", "/Library/Refresh", {}, None), ("POST", "/Users/x/Policy", {}, {"IsAdministrator": True}),
            ("DELETE", f"/Collections/{'c' * 32}", {}, None)]
        for m, p, q, b in refused:
            self.assertTrue(mc.write_refusal(m, p, q, b), (m, p, q))
            with self.assertRaises(T.Abort):
                mc.write(m, p, q, b)
        self.assertEqual(self.ms.writes, [])

    def test_a_redirect_is_refused(self):
        class R(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.2:1/x")
                self.end_headers()
            do_POST = do_GET

            def log_message(self, *a):
                pass
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), R)
        _testenv.serve(httpd)
        try:
            mc = T.MediaServerClient("jellyfin", {"url": f"http://127.0.0.1:{httpd.server_address[1]}"})
            with self.assertRaises(RuntimeError):
                mc.get("/System/Info")
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_config_validation(self):
        for block, msg in (({"url": "nope"}, "jellyfin must be"), ({"url": "http://j", "api_key": "x"}, "unknown"),
                           ({"url": "http://j", "api_key_env": "lower"}, "api_key_env"),
                           ({"url": "http://j", "sections": "Movies"}, "sections"),
                           ({"url": "http://j", "sections": {"Movies": ["nope"]}}, "not in the config"),
                           ({"url": "http://j", "watch_history": "yes"}, "watch_history"),
                           ({"url": "http://j", "path_map": ["x"]}, "path_map")):
            self.cfg["jellyfin"] = block
            self.write_cfg()
            with self.assertRaises(T.Abort) as cm:
                self.model()
            self.assertIn(msg, str(cm.exception))

    def test_secret_slots(self):
        slots = T.secret_slots({"jellyfin": {"url": "http://j:8096"}, "emby": {"url": "http://e", "api_key_env": "EK"}})
        self.assertEqual([(x["kind"], x["env"]) for x in slots], [("jellyfin", "JELLYFIN_API_KEY"), ("emby", "EK")])


class EmbyClient(Base):
    KIND = "emby"

    def test_emby_uses_x_emby_token_under_emby(self):
        mc = T.MediaServerClient("emby", self.cfg["emby"])
        self.assertEqual(mc.get("/System/Info")["Version"], "10.10.3")
        self.assertTrue(self.ms.requests[-1].startswith("GET /emby/System/Info"))
        self.assertEqual(self.ms.headers[-1].get("X-Emby-Token"), KEY["emby"])
        self.assertNotIn("Authorization", self.ms.headers[-1])
        # a url that already ends with /emby is not doubled
        mc2 = T.MediaServerClient("emby", dict(self.cfg["emby"], url=self.srv.url + "/emby"))
        mc2.get("/System/Info")
        self.assertTrue(self.ms.requests[-1].startswith("GET /emby/System/Info"))

    def test_emby_user_items_path(self):
        i = self.ms.movie(1, "A", 1, NOW - DAY)
        self.ms.play(i, NOW - 5 * DAY)
        mc = T.MediaServerClient("emby", self.cfg["emby"])
        played = T.ms_played(mc, {"key": LIB_M, "type": "movie"})
        self.assertIn(i, played)
        self.assertTrue(any(r.startswith(f"GET /emby/Users/{UID}/Items?") for r in self.ms.requests))
        mc.date_created(i)
        self.assertTrue(any(r.startswith(f"GET /emby/Users/{UID}/Items/{i}") for r in self.ms.requests))


# ----------------------------------------------------------------------------------------------- library check
class LibraryCheck(Base):
    def setUp(self):
        super().setUp()
        self.radarr.items = [{"id": 1, "title": "Alpha", "year": 1999, "tmdbId": 100},
                             {"id": 2, "title": "Bravo", "year": 2001, "tmdbId": 200}]
        self.radarr.files = [{"id": 11, "movieId": 1, "path": "/data/media/movies/Alpha/Alpha.mkv",
                              "dateAdded": "2020-01-01T00:00:00Z"},
                             {"id": 12, "movieId": 2, "path": "/data/media/movies/Bravo/Bravo.mkv",
                              "dateAdded": "2020-01-01T00:00:00Z"}]
        self.ms.movie(1, "Alpha", 100, NOW - 300 * DAY)
        self.ms.movie(3, "Old", 300, NOW - 300 * DAY, path="/media/movies/Old/old name.mkv")
        a = self.ms.movie(4, "Loose", 0, NOW - 300 * DAY, path="/media/movies/L/l.mkv")
        self.ms.items[a]["ProviderIds"] = {}

    def test_report_and_to_fix_rows(self):
        rc, out = self.run_cmd("media-check")
        self.assertEqual(rc, 1, out)
        self.assertIn("MEDIA CHECK:", out)
        with open(os.path.join(self.cfg["state_dir"], T.MS_CHECK_REPORT)) as fh:
            rep = json.load(fh)
        jf = rep["servers"]["jellyfin"]
        self.assertEqual([r["title"] for r in jf["missing"]], ["Bravo"])
        self.assertEqual({r["title"] for r in jf["stale"]}, {"Old", "Loose"})
        self.assertEqual([r["title"] for r in jf["unmatched"]], ["Loose"])
        self.assertEqual(self.ms.writes, [])
        self.assertTrue(jf["watch_read"])
        # the page: To fix rows, linked to /media
        svc = S.Service(self.cpath, runner=CT.FakeRunner(None), clock=CT.Clock(), notifier=lambda t, m: None)
        rows = [i for i in svc.fix_items() if i["area"] == "plex"]
        self.assertTrue(any("not in Jellyfin" in i["detail"] for i in rows), rows)
        # a row whose title is known opens it (1.0.4, 3.F17); the rest open /media
        self.assertTrue(all(i.get("link") == "/media" or str(i.get("link")).startswith("/title?") for i in rows))

    def test_played_state_not_read_loses_no_mark(self):
        """1.2.10: an unreadable played state made every watched title look lost"""
        self.ms.play(hexid(1), NOW - 5 * DAY)
        path = os.path.join(self.cfg["state_dir"], f"{self.KIND}-watched.json")

        def run():
            self.run_cmd("media-check")
            with open(os.path.join(self.cfg["state_dir"], T.MS_CHECK_REPORT)) as fh:
                rep = json.load(fh)["servers"][self.KIND]
            with open(path) as fh:
                return rep["watch_read"], [r["title"] for r in rep["watched_lost"]], json.load(fh)["watched"]
        read, lost, marks = run()
        self.assertEqual((read, lost, len(marks)), (True, [], 1))
        with mock.patch.object(T, "ms_played", side_effect=RuntimeError("timed out")):
            self.assertEqual(run(), (False, [], marks))
        self.ms.played.clear()
        self.assertEqual(run(), (True, ["Alpha"], marks))
        with mock.patch.object(T, "ms_played", side_effect=RuntimeError("timed out")):
            self.assertEqual(run(), (False, ["Alpha"], marks))         # listed before: it stays

    def test_clean_only_with_the_played_state_it_wanted(self):
        rep = {"instances": {"radarr": {"in_plex_roots": True}}, "not_read": [], "counts": {}}
        self.assertEqual(T.nothing_found_words([rep], "X"), "clean")           # read, or watch_history is off
        self.assertIn("Clean", S.ms_check_result(rep, {}, "X"))
        gap = dict(rep, watch_unread=True)
        self.assertNotIn("clean", T.nothing_found_words([gap], "X"))
        self.assertNotIn("Clean", S.ms_check_result(gap, {}, "X"))
        self.assertNotIn("agree", S.ms_agree_words(gap, "X"))
        self.assertIn("agree", S.ms_agree_words(rep, "X"))

    def test_a_run_the_server_failed_keeps_the_last_good_check(self):
        """1.2.10: one failed run forgot what the check had found, on To fix and for the next run"""
        path = os.path.join(self.cfg["state_dir"], T.MS_CHECK_REPORT)

        def run():
            self.run_cmd("media-check")
            with open(path) as fh:
                return json.load(fh)["servers"][self.KIND]
        good = run()
        with mock.patch.object(T, "plex_check", side_effect=RuntimeError("down")):
            for _ in range(2):
                bad = run()
                self.assertIn("down", bad["error"])
                self.assertEqual(bad["last"], good)
        svc = S.Service(self.cpath, runner=CT.FakeRunner(None), clock=CT.Clock(), notifier=lambda t, m: None)
        self.assertTrue([i for i in svc.fix_items() if i["area"] == "plex"])
        seen = []
        real = T.plex_check
        with mock.patch.object(T, "plex_check", side_effect=lambda *a, **kw: seen.append(kw["old"]) or real(*a, **kw)):
            self.assertNotIn("last", run())
        self.assertEqual(seen, [good])

    def test_server_down_is_reported_not_raised(self):
        self.srv.close()
        rc, out = self.run_cmd("media-check")
        self.assertEqual(rc, 1)
        self.assertIn("NOT READ", out)
        with open(os.path.join(self.cfg["state_dir"], T.MS_CHECK_REPORT)) as fh:
            self.assertIn("error", json.load(fh)["servers"]["jellyfin"])
        self.srv = FakeMSServer(self.ms)          # for tearDown

    def test_no_block_does_nothing(self):
        self.cfg.pop("jellyfin")
        self.write_cfg()
        rc, out = self.run_cmd("media-check")
        self.assertEqual(rc, 0)
        self.assertIn("nothing to check", out)


# ----------------------------------------------------------------------------------------------- date-added fix
class AddedAt(Base):
    def setUp(self):
        super().setUp()
        up = NOW - DAY
        self.radarr.items = [{"id": 1, "title": "Alpha", "year": 1999, "tmdbId": 100, "added": iso(NOW - 900 * DAY)},
                             {"id": 2, "title": "Bravo", "year": 2026, "tmdbId": 200, "added": iso(NOW - DAY)}]
        self.radarr.history = [ev("downloadFolderImported", 1, NOW - 400 * DAY), ev("downloadFolderImported", 2, up)]
        self.upgrade(self.radarr, 1, up)
        self.a = self.ms.movie(11, "Alpha", 100, up + 120)
        self.a2 = self.ms.movie(12, "Alpha", 999, NOW - 2 * DAY)      # same name, another film
        self.b = self.ms.movie(21, "Bravo", 200, up + 120)

    def read(self, name):
        with open(os.path.join(self.cfg["state_dir"], name)) as fh:
            return json.load(fh)

    def jrows(self, path):
        with open(path) as fh:
            return [json.loads(x) for x in fh if x.strip()]

    def test_skip_lines_name_this_server_not_plex(self):
        self.radarr.items.append({"id": 3, "title": "Charlie", "year": 2001, "tmdbId": 300,
                                  "added": iso(NOW - 900 * DAY)})
        self.radarr.history.append(ev("downloadFolderImported", 3, NOW - 400 * DAY))
        self.upgrade(self.radarr, 3, NOW - DAY)                            # upgraded, but not on the server
        rc, out = self.run_cmd("media-addedat")
        self.assertIn("skipped 1: not in", out)
        self.assertNotIn("Plex", out)

    def test_same_day_move_shows_the_times(self):
        t = time.mktime((2026, 12, 1, 20, 0, 0, 0, 0, -1))
        self.assertEqual(T._ms_when(t, t - 3 * 3600), "2026-12-01 20:00 -> 17:00")
        self.assertEqual(T._ms_when(t, t - 3 * DAY), "2026-12-01 -> 2026-11-28")

    def test_dry_run_then_apply_then_undo(self):
        rc, out = self.run_cmd("media-addedat")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 to put back (dry run)", out)
        self.assertEqual(self.ms.writes, [])
        rep = self.read(f"{self.KIND}-addedat-report.json")
        self.assertEqual([r["rk"] for r in rep["rows"]], [self.a])
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.created(self.a), NOW - 400 * DAY)
        self.assertEqual(self.ms.created(self.a2), NOW - 2 * DAY)          # matched by provider id only
        self.assertEqual(self.ms.created(self.b), NOW - DAY + 120)         # a new movie is never touched
        posts = [w for w in self.ms.writes if w[1].startswith("/Items/")]
        self.assertEqual(len(posts), 1)
        body = posts[0][3]
        self.assertEqual(body["Name"], "Alpha")                            # the whole DTO, only the date changed
        self.assertEqual(body["Genres"], ["Drama"])
        js = self.journals(f"{self.KIND}-addedat-2*.jsonl")
        self.assertEqual(len(js), 1)
        rows = self.jrows(js[0])
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        with open(js[0]) as fh:
            self.assertNotIn(KEY[self.KIND], fh.read())
        # undo: dry run first, then apply
        rc, out = self.run_cmd("media-addedat", undo=js[0])
        self.assertIn("would be restored", out)
        self.assertEqual(self.ms.created(self.a), NOW - 400 * DAY)
        rc, out = self.run_cmd("media-addedat", undo=js[0], apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.created(self.a), NOW - DAY + 120)
        # the next run leaves the restored item alone
        n = len(self.ms.writes)
        self.run_cmd("media-addedat", apply=True)
        self.assertEqual(len(self.ms.writes), n)

    def test_never_later_than_now(self):
        self.radarr.history = [ev("downloadFolderImported", 1, NOW + 30 * DAY)]
        self.upgrade(self.radarr, 1, NOW - DAY)
        self.radarr.items[0]["added"] = iso(NOW + 30 * DAY)
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertFalse([w for w in self.ms.writes if w[1].startswith("/Items/")], out)

    def test_read_back_mismatch_fails_and_is_undoable(self):
        self.ms.reset_on_write = True
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("FAILED", out)
        rows = self.jrows(self.journals(f"{self.KIND}-addedat-2*.jsonl")[0])
        self.assertEqual(rows[-1]["phase"], "error")
        self.assertIn("read back", rows[-1]["error"])

    def test_snapshot_records_dates_by_provider_id(self):
        self.ms.items[self.a]["DateCreated"] = iso(NOW - 700 * DAY)
        rc, out = self.run_cmd("media-snapshot")
        self.assertEqual(rc, 0, out)
        snap = self.read(f"{self.KIND}-addedat.json")
        items = snap["sections"][LIB_M]["items"]
        self.assertEqual(items["tmdb:100"], NOW - 700 * DAY)
        self.assertEqual(self.ms.writes, [])

    def test_job_is_off_until_enabled(self):
        svc = S.Service.__new__(S.Service)
        svc.svc = {"jobs": {"media-addedat": {"every_hours": 1}, "media-snapshot": {"at": "01:40"},
                            "sweep": {}}}
        self.assertFalse(svc.job_spec("media-addedat")["enabled"])
        self.assertFalse(svc.job_spec("media-snapshot")["enabled"])
        self.assertFalse(S.DEFAULTS["jobs"]["media-addedat"]["enabled"])
        self.assertNotIn("media-addedat", S.RUN_NOW)
        self.assertIn("media-check", S.RUN_NOW)
        self.assertIn("media-addedat", S.CONFIG_HELD_WRITERS)
        self.assertEqual(S.JOB_ARGS["media-addedat"], ["media-addedat", "--days", "2", "--apply"])

    def older_file(self, old_for, snapshot=True):
        """Alpha, on the server for 700 days, upgraded a day ago by a file whose own time is old_for seconds older than
        that: a new item with the file's time as its date (seen on Jellyfin 12.4 and Emby 4.10)"""
        if snapshot:
            self.ms.items[self.a]["DateCreated"] = iso(NOW - 700 * DAY)
            self.assertEqual(self.run_cmd("media-snapshot")[0], 0)
        del self.ms.items[self.a]
        self.a = self.ms.movie(31, "Alpha", 100, NOW - DAY - old_for)

    def test_an_upgrade_whose_file_is_older_gets_its_date_back(self):
        for old_for in (9 * DAY, 2.4 * 3600):
            with self.subTest(old_for):
                self.older_file(old_for)
                rc, out = self.run_cmd("media-addedat")
                self.assertIn("1 to put back (dry run)", out)
                self.assertEqual(self.ms.writes, [])
                rc, out = self.run_cmd("media-addedat", apply=True)
                self.assertEqual(rc, 0, out)
                self.assertEqual(self.ms.created(self.a), NOW - 700 * DAY)
                rc, out = self.run_cmd("media-addedat", undo=self.journals(f"{self.KIND}-addedat-2*.jsonl")[-1], apply=True)
                self.assertEqual(self.ms.created(self.a), NOW - DAY - old_for, out)
                n = len(self.ms.writes)
                rc, out = self.run_cmd("media-addedat", apply=True)      # undone: left alone, and named as this command's
                self.assertEqual(len(self.ms.writes), n)
                self.assertIn("put back by media-addedat --undo", out)
                self.tearDown()
                self.setUp()

    def test_an_older_date_without_a_snapshot_is_left(self):
        """no snapshot: the server may have kept its own date, so the arr's history doesn't replace it"""
        self.older_file(9 * DAY, snapshot=False)
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.writes, [])
        self.assertIn("no snapshot from before it says it changed", out)
        self.assertNotIn("Plex", out)

    def test_a_date_the_server_kept_is_left(self):
        self.ms.items[self.a]["DateCreated"] = iso(NOW - 700 * DAY)
        self.run_cmd("media-snapshot")
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(self.ms.writes, [])
        self.assertIn("already at or before the original date", out)

    def test_single_item_safe_command_preview_then_apply(self):
        self.run_cmd("media-addedat")                  # the dry run's report holds the row
        model = self.model()
        out = io.StringIO()
        args = dict(SC.act_args_defaults(), do="ms-fix-date", server=self.KIND, rk=self.a, section=LIB_M,
                    preview=True, instance=None, item=None, season=None, title=None, guid=None, indexer=None,
                    release=None)
        with mock.patch.object(T, "connect", lambda model, only=None, **k: self.clients()), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(model, type("A", (), args)())
        res = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertIn("Alpha", res["preview"]["title"])
        self.assertEqual(self.ms.writes, [])
        out = io.StringIO()
        args["preview"] = False
        with mock.patch.object(T, "connect", lambda model, only=None, **k: self.clients()), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(model, type("A", (), args)())
        res = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertTrue(res["ok"], res)
        self.assertIn("put back", res["message"])
        self.assertEqual(self.ms.created(self.a), NOW - 400 * DAY)
        self.assertEqual(len(self.journals(f"{self.KIND}-addedat-2*.jsonl")), 1)
        if self.KIND == "emby":
            self.assertTrue(all(r.split(" ")[1].startswith("/emby/") for r in self.ms.requests))
        # a bad id is refused before anything is read
        args["rk"] = "../../Users"
        with self.assertRaises(T.Abort), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            T.cmd_act(model, type("A", (), args)())

    def test_service_act_args(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = self.cfg
        other = "emby" if self.KIND == "jellyfin" else "jellyfin"        # not in this config
        args, key = svc.act_args({"do": "ms-fix-date", "server": self.KIND, "rk": self.a, "section": LIB_M})
        self.assertEqual(args, ["act", "--do=ms-fix-date", f"--server={self.KIND}", f"--rk={self.a}",
                                f"--section={LIB_M}"])
        for bad in ({"server": other}, {"rk": "1; rm"}, {"section": "x/y"}, {"server": "plex"}):
            with self.assertRaises(ValueError):
                svc.act_args(dict({"do": "ms-fix-date", "server": self.KIND, "rk": self.a, "section": LIB_M}, **bad))
        self.assertIn("ms-fix-date", S.CONFIRM_ACTS)
        self.assertIn("ms-fix-date", T.PREVIEW_ACTIONS)
        self.assertEqual(S.journal_undo(f"{self.KIND}-addedat-20261207-101010.jsonl", "/j"),
                         ["media-addedat", f"--server={self.KIND}", "--undo", "/j"])
        self.assertIsNone(S.journal_undo(f"{self.KIND}-addedat-undo-20261207-101010.jsonl", "/j"))


class EmbyAddedAt(AddedAt):
    KIND = "emby"

    def test_dry_run_then_apply_then_undo(self):
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.created(self.a), NOW - 400 * DAY)
        self.assertTrue(all(r.split(" ")[1].startswith("/emby/") for r in self.ms.requests))
        js = self.journals("emby-addedat-2*.jsonl")
        rc, out = self.run_cmd("media-addedat", undo=js[0], apply=True)
        self.assertEqual(self.ms.created(self.a), NOW - DAY + 120)


# ----------------------------------------------------------------------------------------------- page
class Page(Base):
    def test_media_page_renders(self):
        sd = self.cfg["state_dir"]
        os.makedirs(os.path.join(sd, "journals"))
        with open(os.path.join(sd, "jellyfin-addedat-report.json"), "w") as fh:
            json.dump({"at": "2026-12-07T10:00:00", "mode": "dry run", "days": 2, "rows": [
                {"section": "Movies", "instance": "radarr", "title": "Alpha", "upgraded": NOW - DAY,
                 "old": NOW - DAY, "new": NOW - 400 * DAY, "source": "snapshot", "rk": hexid(11),
                 "section_key": LIB_M}]}, fh)
        open(os.path.join(sd, "journals", "jellyfin-addedat-20261207-101010.jsonl"), "w").close()
        with open(os.path.join(sd, T.MS_CHECK_REPORT), "w") as fh:
            json.dump({"at": "2026-12-07T10:00:00", "servers": {"jellyfin": {
                "at": "2026-12-07T10:00:00", "counts": {"missing": 2}, "watch_read": True,
                "instances": {"radarr": {"files": 5, "missing": 2, "in_plex_roots": True}}}}}, fh)
        svc = S.Service.__new__(S.Service)
        svc.state_dir, svc.cfg, svc.lock, svc.jobs, svc.next = sd, self.cfg, threading.RLock(), {}, {}
        svc.clock = lambda: S.datetime.datetime.now() if hasattr(S, "datetime") else None
        svc.svc = {"jobs": {"media-addedat": {}, "media-snapshot": {}, "media-check": {}, "sweep": {}}}
        svc.cli_line = lambda args: "arrtool " + " ".join(args)
        d = svc.media_page("jellyfin")
        self.assertEqual(d["server"], "jellyfin")
        self.assertEqual(d["check"]["counts"], {"missing": 2})
        self.assertIn("--undo", d["undo"]["command"])
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            html = S.render_media(d)
        self.assertIn("Put the date back", html)
        self.assertIn("ms-fix-date", html)
        self.assertIn("Jellyfin / Emby check", html)
        # S18 (1.0.6): the check card has no Check again of its own beside the toolbar's (same Run now)
        card = html[html.index("<h2>Jellyfin check</h2>"):]
        card = card[:card.index("</section>")]
        self.assertNotIn("Check again", card)
        self.assertIn("/media", dict(S.NAV))
        self.assertNotIn(KEY["jellyfin"], html)


# ----------------------------------------------------------------------------------------------- Leaving Soon
class LeavingSoonMS(LS.Base):
    KIND = "jellyfin"

    def setUp(self):
        super().setUp()
        self.ms = FakeMS(self.KIND)
        self.mss = FakeMSServer(self.ms)
        self.addCleanup(self.mss.close)
        os.environ.update({"JELLYFIN_API_KEY": KEY["jellyfin"], "EMBY_API_KEY": KEY["emby"]})
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("JELLYFIN_API_KEY", "EMBY_API_KEY")])
        self.cfg[self.KIND] = {"url": self.mss.url, "sections": ["Movies", "Shows"]}
        libs = self.cfg["leaving_soon"]["libraries"]
        libs["radarr"]["server"] = self.KIND
        libs["sonarr"] = {"section": "Shows", "watched_more_than_days": 365, "server": self.KIND}
        self.write_cfg()
        self.plex.movie("31", "Zulu", 199, last=NOW - 800 * DAY, section="3")               # no library on Plex is empty
        # the same titles as the Plex fake: Alpha watched 800 d ago, Bravo never, Charlie 10 d ago (excluded)
        for rk, tmdb, last in ((11, 101, NOW - 800 * DAY), (12, 102, None), (13, 103, NOW - 10 * DAY), (14, 104, None),
                               (15, 105, None), (16, 106, None), (17, 107, None), (18, 108, None), (20, 110, None)):
            i = self.ms.movie(rk, f"m{rk}", tmdb, NOW - 900 * DAY)
            if last:
                self.ms.play(i, last, uid=UID2)
        s = self.ms.series(51, "Show One", 501)
        e = self.ms.episode(52, s, 1, 1, NOW - 900 * DAY)
        self.ms.play(e, NOW - 400 * DAY)

    def test_dry_run_then_apply_then_undo(self):
        rc, out = self.run_ls()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.writes, [])
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual({x["title"] for x in rep["radarr"]["added"]}, {"Alpha", "Bravo"}, out)
        self.assertEqual(rep["radarr"]["server"], self.KIND)
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.members(), {hexid(11), hexid(12), hexid(51)})
        self.assertEqual(len(self.ms.boxsets()), 1)                     # one server-wide collection
        self.assertEqual(self.ms.unknown, [])
        self.assertFalse([w for w in self.ms.writes if w[0] == "DELETE"])
        self.assertEqual(self.plex.writes, [])                          # Plex is not touched
        self.no_arr_writes()
        # the owner's own items stay; a hand removal is held
        col = self.ms.boxsets()[0]
        col["_members"].append(hexid(13))
        col["_members"].remove(hexid(12))
        rc, out = self.run_ls(apply=True)
        self.assertEqual(self.ms.members(), {hexid(11), hexid(13), hexid(51)}, out)
        # undo of the first run: dry run, then apply; the collection itself stays
        j = self.journals()[0]
        rc, out = self.run_ls(undo=j)
        self.assertIn("would be undone", out)
        rc, out = self.run_ls(undo=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.members(), {hexid(13)})
        self.assertEqual(len(self.ms.boxsets()), 1)
        self.assertFalse([w for w in self.ms.writes if w[1].startswith("/Items")])

    def unclear_create(self):
        """the server makes a collection and a proxy answers 504"""
        real = self.ms.handle

        def handle(method, path, *a):
            got = real(method, path, *a)
            return (504, {}) if method == "POST" and path.endswith("/Collections") else got
        self.ms.handle = handle
        return lambda: setattr(self.ms, "handle", real)

    def one_collection(self, only, members):
        """1.1.8: a create with no clear answer is not sent again for the run's next library, nor by the next run"""
        back = self.unclear_create()
        rc, out = self.run_ls(apply=True, only=only)
        self.assertEqual(rc, 1, out)
        self.assertEqual([w[1] for w in self.ms.writes], ["/Collections"], out)
        self.assertEqual(out.count("making the collection had no clear answer"), len(only), out)
        back()
        for _ in range(2):
            rc, out = self.run_ls(apply=True, only=only)
            self.assertEqual(rc, 0, out)
            self.assertEqual(len(self.ms.boxsets()), 1)
            self.assertEqual(self.ms.members(), {hexid(n) for n in members}, out)

    def test_an_unclear_create_with_two_libraries(self):
        self.one_collection(["radarr", "sonarr"], (11, 12, 51))

    def test_an_unclear_create_with_three_libraries(self):
        libs = self.cfg["leaving_soon"]["libraries"]
        libs["radarr-disney"] = dict(libs["radarr"])
        self.write_cfg()
        disney = T.MemArr("radarr", profiles=self.radarr.profiles, items=[LS.movie(1, "Kilo", 111, 900)],
                          files=[{"id": 1, "movieId": 1, "size": 5e9, "path": "/m/k.mkv"}])
        self.ms.play(self.ms.movie(21, "m21", 111, NOW - 900 * DAY), NOW - 800 * DAY, uid=UID2)
        real = self.clients
        self.clients = lambda: dict(real(), **{"radarr-disney": (disney, "radarr", "5.0.0")})
        self.one_collection(["radarr", "radarr-disney", "sonarr"], (11, 12, 21, 51))

    def test_a_half_watched_title_is_not_never_played(self):
        self.ms.half(hexid(12), NOW - 2 * DAY, uid=UID2)                 # Bravo, excluded: played 2 days ago
        self.ms.half(hexid(52), NOW - 3 * DAY)                           # an episode of Show One
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual({x["title"] for x in rep["radarr"]["added"]}, {"Alpha"}, out)
        self.assertEqual(rep["sonarr"]["added"], [], out)

    def test_an_old_half_watched_title_is_not_watched_either(self):
        self.ms.half(hexid(12), NOW - 800 * DAY)
        self.ms.half(hexid(52), NOW - 800 * DAY)
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual({x["title"] for x in rep["radarr"]["added"]}, {"Alpha"}, out)
        self.assertEqual(rep["sonarr"]["added"], [], out)

    def test_the_check_before_a_delete_sees_a_half_watched_episode(self):
        self.ms.half(hexid(52), NOW - DAY)
        self.assertEqual(T.ls_last_played_now(self.model(), {"libraries": {"sonarr": {"server": self.KIND}}},
                                              "sonarr", "sonarr", hexid(51), None, 365, NOW), int(NOW - DAY))

    def seasons(self, season=1, played=None):
        """per season, never played: Sonarr's Show One has seasons 1 (one file); the server numbers it `season`"""
        self.cfg["leaving_soon"]["libraries"]["sonarr"].update(per_season=True, never_played_added_more_than_days=300)
        self.write_cfg()
        self.sonarr.items[0]["seasons"] = [{"seasonNumber": 1, "monitored": True, "statistics": {"episodeFileCount": 1}}]
        self.sonarr.files = [{"id": 70, "seriesId": 1, "seasonNumber": 1, "size": 1e9,
                              "dateAdded": LS.iso(NOW - 900 * DAY)}]
        s = self.ms.series(61, "Other", 599)                          # an old play: the history is long enough
        self.ms.play(self.ms.episode(62, s, 1, 1, NOW - 950 * DAY), NOW - 900 * DAY)
        self.ms.items[hexid(52)]["ParentIndexNumber"] = season
        self.ms.played.pop((UID, hexid(52)), None)
        self.plex.items["51"]["lastViewedAt"] = None                  # nor on Plex, whose plays count too (1.2.8)
        if played:
            self.ms.play(hexid(52), played)

    def sonarr_added(self):
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        return [x["title"] for x in rep["sonarr"]["added"]], rep["sonarr"]["skipped"], out

    def test_a_season_numbered_otherwise_is_not_never_played(self):
        for season in (2011, None):                                  # None: "Season Unknown"
            self.seasons(season, played=NOW - 10 * DAY)
            added, skipped, out = self.sonarr_added()
            self.assertEqual(added, [], out)
            self.assertIn(f"{T.LS_LABEL[self.KIND]} doesn't list season N, so its plays aren't known", skipped)
            with self.assertRaises(RuntimeError):
                T.ls_last_played_now(self.model(), {"libraries": {"sonarr": {"server": self.KIND}}}, "sonarr", "sonarr",
                                     hexid(51), [1], 365, NOW)
        self.seasons(1)                                              # listed, never played: it goes in
        self.assertEqual(self.sonarr_added()[0], ["Show One"])

    def test_an_upgraded_movies_old_id_is_unknown(self):
        with self.assertRaises(RuntimeError):                        # HTTP 200 with no items (hexid 99: gone)
            real = self.ms.query
            self.ms.query = lambda q, uid=None: ({"Items": [], "TotalRecordCount": 0} if q.get("Ids") else real(q, uid))
            T.ls_last_played_now(self.model(), {"libraries": {"radarr": {"server": self.KIND}}}, "radarr", "radarr",
                                 hexid(99), None, 365, NOW)

    def test_the_read_before_a_movies_delete_takes_only_its_own_id(self):
        """1.2.8: asked with Recursive. Another item in the answer isn't the movie, and an empty answer refuses the delete"""
        def last(rk):
            return T.ls_last_played_now(self.model(), {"libraries": {"radarr": {"server": self.KIND}}}, "radarr", "radarr", rk,
                                        None, 365, NOW)
        self.ms.play(hexid(11), NOW - 100 * DAY, uid=UID2)
        self.assertEqual(last(hexid(11)), NOW - 100 * DAY)
        real = self.ms.query
        for answer in ([self.ms.public(self.ms.items[hexid(12)], UID)], []):
            self.ms.query = lambda q, uid=None, a=answer: ({"Items": a, "TotalRecordCount": len(a)} if q.get("Ids") else
                                                           real(q, uid))
            with self.assertRaisesRegex(RuntimeError, "users' lists don't hold it"):
                last(hexid(11))

    def test_a_history_younger_than_the_rule_calls_nothing_never_played(self):
        self.ms.play(hexid(11), NOW - 100 * DAY, uid=UID2)           # the oldest play in Movies: 100 days
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual(rep["radarr"]["added"], [], out)
        self.assertTrue([k for k in rep["radarr"]["skipped"]
                         if k.startswith(f"the oldest play {T.LS_LABEL[self.KIND]} has in this library")],
                        rep["radarr"]["skipped"])

    def test_partial_and_empty_answers_stop_the_run(self):
        real = self.ms.query

        def cut(q, uid=None):
            d = real(q, uid)
            return dict(d, Items=[] if int(q.get("StartIndex", 0)) else d["Items"][:1]) if uid else d
        for name, fake in (("query", cut), ("query", lambda q, uid=None: {} if uid else real(q, uid)),
                           ("users", []), ("users", {})):
            old = getattr(self.ms, name)
            setattr(self.ms, name, fake)
            rc, out = self.run_ls(apply=True)
            setattr(self.ms, name, old)
            self.assertEqual(rc, 1, out)
            self.assertIn("stopped, nothing changed", out)
        self.assertEqual(self.ms.writes, [])

    def test_a_title_no_users_list_holds_is_kept(self):
        real = self.ms.query

        def hidden(q, uid=None):
            d = real(q, uid)
            rows = [x for x in d["Items"] if not (uid and x["Id"] == hexid(12))]
            return {"Items": rows, "TotalRecordCount": len(rows)}
        self.ms.query = hidden
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual([x["title"] for x in rep["radarr"]["added"]], ["Alpha"], out)

    def test_a_series_no_users_list_holds_is_kept(self):
        self.seasons(1)
        self.cfg["leaving_soon"]["libraries"]["sonarr"].pop("per_season")
        self.write_cfg()
        self.assertEqual(self.sonarr_added()[0], ["Show One"])
        real = self.ms.query

        def hidden(q, uid=None):
            rows = [x for x in real(q, uid)["Items"] if not (uid and x["Id"] == hexid(52))]
            return {"Items": rows, "TotalRecordCount": len(rows)}
        self.ms.query = hidden
        added, skipped, out = self.sonarr_added()
        self.assertEqual(added, [], out)
        self.assertIn("the media server's users' lists don't hold it, so its plays aren't known", skipped)

    def test_watched_since_leaves_the_collection(self):
        self.run_ls(apply=True)
        self.ms.play(hexid(11), NOW - DAY)
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertNotIn(hexid(11), self.ms.members())
        self.assertIn(hexid(11), self.ms.items)                         # only the membership is gone

    def test_server_must_be_configured(self):
        self.cfg.pop(self.KIND)
        self.write_cfg()
        with self.assertRaises(T.Abort):
            self.model()

    def test_no_delete_of_an_item_or_the_collection(self):
        import inspect
        for fn in (T.ms_ls_write, T._ls_remove, T._ls_add, T._ls_undo_run_ms):
            src = inspect.getsource(fn)
            self.assertNotIn('"DELETE", f"/Items', src)
            self.assertNotIn("deleteFiles", src)

    def journals(self):
        return sorted(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "leaving-soon-2*.jsonl")))


class LeavingSoonEmby(LeavingSoonMS):
    KIND = "emby"


# ----------------------------------------------------------------------------------------------- watch history
class WatchHistory(Base):
    def setUp(self):
        super().setUp()
        a = self.ms.movie(1, "Alpha", 100, NOW - DAY, year=1999)
        b = self.ms.movie(2, "Bravo", 200, NOW - DAY, year=2001)
        self.ms.play(a, NOW - 3 * DAY, count=2)
        self.ms.play(a, NOW - 5 * DAY, uid=UID2)
        self.ms.play(b, NOW - 900 * DAY)                                 # outside the window
        s = self.ms.series(3, "Show", 7)
        for n, ep in ((4, 1), (5, 2)):
            self.ms.play(self.ms.episode(n, s, 1, ep, NOW - DAY), NOW - 2 * DAY)

    def test_stats_from_each_users_play_data(self):
        mc = T.MediaServerClient("jellyfin", self.cfg["jellyfin"])
        st = T.ms_watch_stats(mc, 365, NOW)
        a = st[T._watch_key("movie", "Alpha", 1999)]
        self.assertEqual(a["plays"], 3)
        self.assertEqual(a["last"], NOW - 3 * DAY)
        self.assertNotIn(T._watch_key("movie", "Bravo", 2001), st)
        self.assertEqual(st[T._watch_key("show", "Show")]["plays"], 1)
        self.assertEqual(self.ms.writes, [])

    def test_watch_audit_sources_and_cache_hold_no_names(self):
        m = self.model()
        self.assertEqual(T.ms_watch_sources(m), ["jellyfin"])
        st = T.all_watch_stats(m, 365, NOW)
        self.assertTrue(st)
        with open(os.path.join(self.cfg["state_dir"], "jellyfin-watch-stats.json")) as fh:
            raw = fh.read()
        for word in ("Alpha", "owner", "kid", UID):
            self.assertNotIn(word, raw)
        since, who = T.all_history_since(m, 365, NOW)                    # the cache keeps it too
        self.assertEqual((since, who), (int(NOW - 900 * DAY), "the oldest play Jellyfin has is from"))
        self.assertEqual(T.all_history_since(m, 365, NOW, [("Emby", "down")])[0], NOW)
        self.cfg["jellyfin"]["watch_history"] = False
        self.write_cfg()
        self.assertEqual(T.ms_watch_sources(self.model()), [])
        self.assertEqual(T.all_history_since(self.model(), 365, NOW), (None, ""))


# ----------------------------------------------------------------------------------------------- cross-seed guard
class CrossSeedAct(SC.Act):
    def queue(self):
        c = SC.client(safe=False)
        rec = {"id": 3, "movieId": 12, "protocol": "torrent", "title": "Parasite.TORRENT", "downloadId": "ABCDEF",
               "downloadClient": "qb"}
        recs = {"/queue/details?movieId=12": [rec], "/queue/details": [rec],
                "/downloadclient": [{"name": "qb", "removeFailedDownloads": True}]}
        c._send = lambda m, p, d: c.sent.append((m, p, d)) or (recs.get(p) if m == "GET" else {})
        return c

    def deletes(self, c):
        return [x[1] for x in c.sent if x[0] == "DELETE"]

    def test_a_cross_seeded_torrent_stays_in_the_client(self):
        c = self.queue()
        snap = {"configured": True, "ok": True, "label": "qBittorrent", "torrents": {"abcdef": {"hash": "abcdef"}}}
        with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: snap), \
                mock.patch.object(T, "shared_payload_reason", lambda t, s: "cross-seeded: hardlinked with B"):
            res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, blocklist=True)
        self.assertIn("kept in the client: cross-seeded", res["message"])
        self.assertTrue(res["kept_in_client"])
        self.assertEqual(self.deletes(c), ["/queue/3?removeFromClient=false&blocklist=false&skipRedownload=false"
                                           "&changeCategory=false"])           # Remove Failed is on: no blocklist
        self.assertIn("(kept in the client: cross-seeded)", json.dumps(self.journal()))

    def test_not_shared_goes_from_the_client(self):
        c = self.queue()
        snap = {"configured": True, "ok": True, "label": "qBittorrent", "torrents": {"abcdef": {"hash": "abcdef"}}}
        with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: snap), \
                mock.patch.object(T, "shared_payload_reason", lambda t, s: ""), \
                mock.patch.object(T, "queue_id_owners", lambda m, c, **k: {"abcdef": {"kr"}}):
            with self.assertRaises(T.Abort) as cm:      # 8a: the red confirm's tick box, checked right before
                self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, blocklist=True)
            self.assertIn("--understood", str(cm.exception))
            self.assertEqual(self.deletes(c), [])
            res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, blocklist=True,
                               understood=True)
        self.assertIsNone(res["kept_in_client"])
        self.assertEqual(self.deletes(c), ["/queue/3?removeFromClient=true&blocklist=true&skipRedownload=false"
                                           "&changeCategory=false"])

    def test_another_librarys_queue_keeps_it_in_the_client(self):
        snap = {"configured": True, "ok": True, "label": "qBittorrent", "torrents": {"abcdef": {"hash": "abcdef"}}}
        for owners, want in (({"abcdef": {"kr", "kr_4k"}}, "also queued in kr_4k"),
                             (None, "queue could not be read")):
            c = self.queue()
            with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: snap), \
                    mock.patch.object(T, "shared_payload_reason", lambda t, s: ""), \
                    mock.patch.object(T, "queue_id_owners", lambda m, cl, o=owners, **k: o):
                res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3)
            self.assertIn(want, res["kept_in_client"])
            self.assertTrue(all("removeFromClient=false" in p for p in self.deletes(c)))

    def test_unreadable_client_fails_safe(self):
        for snap in ({"configured": True, "ok": False, "why": "HTTP 403", "label": "qBittorrent"},
                     {"configured": False}, {"configured": True, "ok": True, "torrents": {}}):
            c = self.queue()
            with mock.patch.object(T, "qbit_snapshot", lambda *a, s=snap, **k: s):
                res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3)
            self.assertTrue(res["kept_in_client"], snap)
            self.assertTrue(self.deletes(c)[0].startswith("/queue/3?removeFromClient=false"), snap)
        c = self.queue()

        def boom(*a, **k):
            raise RuntimeError("connection refused")
        with mock.patch.object(T, "qbit_snapshot", boom):
            res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3)
        self.assertIn("stays", res["kept_in_client"])
        self.assertTrue(self.deletes(c)[0].startswith("/queue/3?removeFromClient=false"))

    def test_blocklist_kept_when_remove_failed_is_off(self):
        c = self.queue()
        rec = {"id": 3, "movieId": 12, "protocol": "torrent", "title": "P", "downloadId": "ABCDEF",
               "downloadClient": "qb"}
        recs = {"/queue/details?movieId=12": [rec], "/queue/details": [rec],
                "/downloadclient": [{"name": "qb", "removeFailedDownloads": False}]}
        c._send = lambda m, p, d: c.sent.append((m, p, d)) or (recs.get(p) if m == "GET" else {})
        with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: {"configured": False}):
            self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, blocklist=True)
        self.assertEqual(self.deletes(c), ["/queue/3?removeFromClient=false&blocklist=true&skipRedownload=false"
                                           "&changeCategory=false"])


# ----------------------------------------------------------------------------------------------- Apps drill-down
class Apps(unittest.TestCase):
    def rep(self):
        return {"at": "2026-12-07T10:00:00Z", "instances": {}, "prowlarr": {"name": "prowlarr", "indexer_health": {
            "days": 30, "rows": [
                {"name": "Good", "enable": True, "queries": 100, "rss_queries": 10, "grabs": 5, "failed_queries": 0,
                 "flags": []},
                {"name": "Flaky", "enable": True, "queries": 50, "rss_queries": 0, "grabs": 1, "failed_queries": 20,
                 "flags": ["FAILING", "DISABLED"], "disabled_till": "2026-12-08T01:00:00Z",
                 "failing_since": "2026-12-06T10:00:00Z"},
                {"name": "Off", "enable": False, "queries": 0, "grabs": 0, "failed_queries": 0, "flags": []}]}},
            "download_clients": [
                {"kind": "qbit", "client": "qBittorrent", "ok": True, "version": "v5.0.2", "connection": "connected",
                 "queue": 12, "downloading": 3, "stalled": 1, "free_gb": 812.4},
                {"kind": "sab", "client": "SABnzbd", "ok": True, "version": "4.4.0", "connection": "paused",
                 "queue": 2, "downloading": 2, "post_processing": 1, "free_gb": 100.0},
                {"kind": "nzbget", "client": "NZBGet", "ok": False, "why": "HTTP 401"}]}

    def test_drill_down_renders_indexers_and_clients(self):
        html = S.render_fleet(S.clean_report("fleet", self.rep()))
        local = f"{S.local_dt('2026-12-08T01:00:00Z'):%Y-%m-%d %H:%M}"     # Prowlarr's UTC time, shown local
        for s in ("<h2>Download clients</h2>", "qBittorrent", "812.4 GB", "paused", "not read: <span class=errp>NZBGet refused the login", "<code>HTTP 401</code>",
                  "href='/indexers#health'", "needs a look"):             # one indexer
            self.assertIn(s, html)
        self.assertIn("id='prowlarr'", html)
        self.assertIn("id='clients'", html)
        self.assertNotIn("failing since", html)                             # the indexer table: on Indexers
        ix = S.render_scorecard(None, fleet=S.clean_report("fleet", self.rep()))
        for s in ("id=health", "<h2>Prowlarr indexer health <span class=mut>(3 indexers, Prowlarr's own counts)"
                  "</span></h2>", "Flaky", local, "failing since", ">20 (40%)<"):
            self.assertIn(s, ix)

    def test_nothing_to_show_has_no_sections(self):
        html = S.render_fleet(S.clean_report("fleet", {"instances": {}}))
        self.assertNotIn("id='clients'", html)

    def test_download_clients_status_shape(self):
        class Q:
            def get(self, p, **k):
                return {"app/version": "v5", "transfer/info": {"connection_status": "connected"},
                        "torrents/info": [{"progress": 0.5, "state": "stalledDL"}, {"progress": 1, "state": "up"}],
                        "sync/maindata": {"server_state": {"free_space_on_disk": 5e11}}}[p]
        m = type("M", (), {"c": {"qbit": {"url": "http://qb"}}})()
        with mock.patch.object(T, "arr_qb_clients", lambda *a: {}), \
                mock.patch.object(T, "qbit_client", lambda *a: (Q(), "")):
            rows = T.download_clients_status(m, {})
        self.assertEqual(rows[0]["queue"], 2)
        self.assertEqual(rows[0]["downloading"], 1)
        self.assertEqual(rows[0]["free_gb"], 500.0)
        self.assertTrue(rows[0]["ok"])


# ----------------------------------------------------------------------------------------------- Status feed
class RecentUpgrades(unittest.TestCase):
    def test_feed_has_size_codec_and_score_change(self):
        rep = {"instances": {"radarr": {"recent": [
            {"title": "Alpha", "date": "2026-12-06T10:00:00Z", "size": 4e9, "old_size": 10e9, "codec": "x265",
             "old_codec": "x264", "score": 1500, "old_score": 1200, "tier": "T1", "old_tier": "T2", "change": "up"},
            {"title": "Bravo", "date": "2026-12-07T10:00:00Z", "codec": "x264", "change": "new", "score": 900}]},
            "sonarr": {"recent": [{"title": "Show S01E01", "date": "2026-12-05T10:00:00Z"}, "junk"]}}}
        rows = S.recent_upgrades_feed(rep)
        self.assertEqual([r["title"] for r in rows], ["Bravo", "Alpha", "Show S01E01"])
        a = rows[1]
        self.assertEqual((a["size_delta_gb"], a["score_delta"], a["old_codec"], a["codec"]), (-6.0, 300, "x264", "x265"))
        html = S.render_recent_upgrades(rows, "2026-12-07T12:00:00")
        for s in ("Latest imports", "x264 → x265", "(6\u00a0GB smaller)", "(+300)", "(new)",
                  # core-17 (65497cdb, deliberate): the arrow goes with the rank it points to
                  "<span class=tmove><span class='tier lt-x2'>T2</span><span class=nw><span class=tarr "
                  "aria-hidden=true>→</span><span class='tier lt-x1'>T1</span></span></span>", "<span class='sbar dn' aria-hidden=true><span style='--w:60'>"):
            self.assertIn(s, html)
        self.assertEqual(S.recent_upgrades_feed(None), [])
        self.assertEqual(S.render_recent_upgrades([]), "")

    def test_size_ends_at_the_columns_right_edge(self):
        # the bar comes before the size, so every row's size sits under the right-aligned "size" header, bar or not
        rows = [{"title": "A", "instance": "radarr", "date": "2026-12-06T10:00:00Z", "size_gb": 4.0, "size_delta_gb": -6.0},
                {"title": "B", "instance": "radarr", "date": "2026-12-06T10:00:00Z", "size_gb": 2.9}]
        html = S.render_recent_upgrades(rows, "2026-12-07T12:00:00")
        cells = re.findall(r"<td class=num>(.*?)</td>", html)
        self.assertTrue(cells[0].startswith("<span class=sbart title="), cells[0])   # the bar, in its hover-title span
        self.assertIn("<span class='sbar dn'", cells[0])
        self.assertTrue(cells[0].endswith("smaller)</span>"), cells[0])
        self.assertNotIn("sbar", cells[2])
        self.assertIn("#recent .sbar{margin:0 8px 0 0}", S.CSS)

    def test_queue_grid_header_lines_up_with_its_rows(self):
        # 761-1279 px: every Queue row is its own grid, so no track may size to its content (a row's full-width button
        # row widened State and the header drifted), and a plain header gets the sort link's padding
        css = S.CSS
        self.assertNotIn("minmax(min-content,1.5fr)", css)
        self.assertIn("minmax(0,.9fr) minmax(0,1.8fr) minmax(0,1.5fr)}", css)
        self.assertIn("table:has(>colgroup.qcols) tr>th:not(.act):not(:has(a.srt)){padding-block:12px}", css)


# ----------------------------------------------------------------------------------------------- notify preview
class NotifyPreview(CT.ServiceBase):
    def test_preview_shows_digest_and_weekly_and_sends_nothing(self):
        svc = self.service()
        svc.digest = [{"at": "2026-12-07T09:00:00", "key": "leaving soon: new", "msg": "Alpha (1999)"}]
        svc.problems = {"fleet problems": {"since": "2026-12-07T08:00:00", "msg": "x"}}
        sent = []
        with mock.patch.object(type(svc), "_send", lambda self, *a, **k: sent.append(a)):
            pv = svc.notify_preview()
        self.assertEqual(sent, [])
        self.assertEqual(len(svc.digest), 1)                           # nothing cleared
        self.assertIn("daily digest: 1 update, 1 alert still open", pv["digest"]["title"])
        self.assertIn("Still open: App problems", pv["digest"]["body"])
        self.assertIn("weekly report", pv["weekly"]["title"])
        html = S.render_notify_preview(pv)
        self.assertIn("Preview", html)
        self.assertIn("Leaving Soon: new in the collection", html)
        self.assertNotIn("Quiet hours", html)                          # set above it, not repeated
        tab = S.render_config_tab("notifications", S.settings_view(svc), True)
        self.assertIn("notify-preview", tab)

    def test_a_muted_alert_is_left_out_as_the_digest_leaves_it_out(self):
        svc = self.service()
        waits = [{"at": "2026-12-07T09:00:00", "key": "leaving soon: new", "msg": "Alpha (1999)"},
                 {"at": "2026-12-07T09:00:00", "key": "drift found", "msg": "Beta"}]
        svc.digest, svc.problems = list(waits), {"fleet problems": {"since": "2026-12-07T08:00:00", "msg": "x"}}
        got = []
        svc.notifier = lambda t, m, level=None, key=None: got.append((t, m))
        with mock.patch.object(type(svc), "mutes", lambda s: {"leaving soon: new": 1, "fleet problems": 1}):
            pv = svc.notify_preview()["digest"]
            self.assertNotIn("Alpha", pv["body"])
            self.assertEqual((pv["items"], pv["open"]), (1, []))
            svc.digest = waits[:1]
            self.assertEqual(svc.notify_preview()["digest"]["none"], "Nothing would be sent: what waits is muted.")
            svc.digest = list(waits)
            svc.send_digest(svc.clock())
        self.assertEqual(got, [(pv["title"], pv["body"])])

    def test_empty_digest(self):
        svc = self.service()
        svc.digest, svc.problems = [], {}
        pv = svc.notify_preview()
        self.assertIsNone(pv["digest"])
        self.assertIn("Nothing waiting", S.render_notify_preview(pv))


if __name__ == "__main__":
    unittest.main()
