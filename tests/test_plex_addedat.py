"""plex-snapshot and plex-addedat: upgraded titles get their original Plex "date added" back, locked, so they stay
out of Recently Added. A fake Plex server (real HTTP on 127.0.0.1, so PlexClient runs as it does live) next to MemArr.
Offline. Run: python3 -m unittest discover -s tests -v"""
import contextlib, copy, glob, http.server, io, json, os, shutil, sys, tempfile, time, unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

TOKEN = "plex-test-token-9f8e7d6c5b4a"
DAY = 86400
NOW = int(time.time())


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class FakePlex:
    """the endpoints plex-snapshot / plex-addedat use. Every request must carry the token in X-Plex-Token; the server
    records each request line so a test can check the token never went into a URL."""

    def __init__(self):
        self.sections = [{"key": "1", "type": "movie", "title": "Movies", "Location": [{"path": "/media/movies"}]},
                         {"key": "2", "type": "show", "title": "TV Shows", "Location": [{"path": "/media/tv"}]},
                         {"key": "3", "type": "movie", "title": "Movies 4K", "Location": [{"path": "/media/4k"}]},
                         {"key": "4", "type": "artist", "title": "Music", "Location": [{"path": "/media/music"}]}]
        self.items = {}            # ratingKey -> metadata (with "_section", "_type")
        self.requests, self.puts, self.bad_auth = [], [], 0
        self.fail_meta, self.cap = set(), None

    def movie(self, section, rk, title, added, tmdb=None, imdb=None):
        g = ([{"id": f"tmdb://{tmdb}"}] if tmdb else []) + ([{"id": f"imdb://{imdb}"}] if imdb else [])
        self.items[str(rk)] = {"ratingKey": str(rk), "title": title, "addedAt": added, "Guid": g,
                               "_section": str(section), "_type": 1}

    def show(self, section, rk, title, tvdb):
        self.items[str(rk)] = {"ratingKey": str(rk), "title": title, "Guid": [{"id": f"tvdb://{tvdb}"}],
                               "_section": str(section), "_type": 2}

    def episode(self, section, rk, show_rk, season, ep, added):
        self.items[str(rk)] = {"ratingKey": str(rk), "title": f"Ep {season}x{ep}", "addedAt": added,
                               "grandparentRatingKey": str(show_rk), "parentIndex": season, "index": ep,
                               "Guid": [{"id": f"tvdb://9{rk}"}], "_section": str(section), "_type": 4}

    def added(self, rk):
        return self.items[str(rk)]["addedAt"]

    def locked(self, rk):
        return any(f["name"] == "addedAt" and f["locked"] for f in self.items[str(rk)].get("Field") or [])

    def public(self, m):
        return {k: v for k, v in m.items() if not k.startswith("_")}

    def handle(self, method, path, q, token):
        self.requests.append(f"{method} {path}?{urllib.parse.urlencode(q)}")
        if token != TOKEN:
            self.bad_auth += 1
            return 401, {}
        if method == "GET" and path == "/library/sections":
            return 200, {"MediaContainer": {"Directory": self.sections}}
        parts = path.strip("/").split("/")
        if method == "GET" and len(parts) == 4 and parts[:2] == ["library", "sections"] and parts[3] == "all":
            rows = [self.public(m) for m in self.items.values()
                    if m["_section"] == parts[2] and m["_type"] == int(q.get("type", 1))]
            if q.get("includeGuids") != "1":
                rows = [{k: v for k, v in r.items() if k != "Guid"} for r in rows]
            start, size = int(q.get("X-Plex-Container-Start", 0)), int(q.get("X-Plex-Container-Size", 50))
            size = min(size, self.cap or size)
            return 200, {"MediaContainer": {"totalSize": len(rows), "Metadata": rows[start:start + size]}}
        if method == "GET" and len(parts) == 3 and parts[:2] == ["library", "metadata"]:
            if parts[2] in self.fail_meta:
                return 500, {}
            m = self.items.get(parts[2])
            return (404, {}) if m is None else (200, {"MediaContainer": {"Metadata": [self.public(m)]}})
        if method == "PUT" and len(parts) == 4 and parts[:2] == ["library", "sections"] and parts[3] == "all":
            self.puts.append(dict(q, section=parts[2]))
            m = self.items.get(q.get("id"))
            if m is None or m["_section"] != parts[2] or str(m["_type"]) != q.get("type"):
                return 400, {}
            if "addedAt.value" in q:
                m["addedAt"] = int(q["addedAt.value"])
            if "addedAt.locked" in q:
                m["Field"] = [f for f in m.get("Field") or [] if f["name"] != "addedAt"]
                if q["addedAt.locked"] == "1":
                    m["Field"].append({"name": "addedAt", "locked": True})
            return 200, {}
        return 404, {}


class FakePlexServer:
    def __init__(self, plex):
        fake = plex

        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                u = urllib.parse.urlsplit(self.path)
                code, body = fake.handle(self.command, u.path, dict(urllib.parse.parse_qsl(u.query)),
                                         self.headers.get("X-Plex-Token"))
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_PUT = _do

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        _testenv.serve(self.httpd)

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def ev(kind, item_id, ts, app="radarr", reason=None, **extra):
    key = "movieId" if app == "radarr" else "episodeId"
    r = dict({"eventType": kind, key: item_id, "date": iso(ts), "data": {"reason": reason} if reason else {}}, **extra)
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.plex = FakePlex()
        self.srv = FakePlexServer(self.plex)
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            cfg = json.load(fh)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg["plex"] = {"url": self.srv.url, "path_map": {"/media": "/data/media"},
                       "sections": {"Movies": ["radarr"], "TV Shows": ["sonarr"], "Movies 4K": ["radarr-4k"]}}
        self.cfg = cfg
        self.write_cfg()
        env = mock.patch.dict(os.environ, {"PLEX_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        self.radarr = T.MemArr("radarr")
        self.sonarr = T.MemArr("sonarr")
        self.r4k = T.MemArr("radarr")
        self.radarr.rootfolder = [{"path": "/data/media/movies"}]
        self.sonarr.rootfolder = [{"path": "/data/media/tv"}]
        self.r4k.rootfolder = [{"path": "/data/media/4k"}]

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
        return {"radarr": (self.radarr, "radarr", "7.0.3"), "sonarr": (self.sonarr, "sonarr", "4.0.20"),
                "radarr-4k": (self.r4k, "radarr", "7.0.3")}

    def run_cmd(self, name, **kw):
        args = dict({"only": None, "days": 2, "apply": False, "show": 0, "undo": None}, **kw)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: self.clients()), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            fn = {"plex-addedat": T.cmd_plex_addedat, "plex-snapshot": T.cmd_plex_snapshot}[name]
            rc = fn(self.model(), type("A", (), args)())
        return rc, out.getvalue() + err.getvalue()

    def snapshot(self, sections):
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT), "w") as fh:
            json.dump({"at": iso(NOW), "sections": {k: {"title": k, "type": "movie", "items": v}
                                                    for k, v in sections.items()}}, fh)

    def upgrade(self, arr, item_id, ts, app="radarr", **extra):
        arr.history += [ev("movieFileDeleted" if app == "radarr" else "episodeFileDeleted", item_id, ts, app,
                           reason="Upgrade", **extra),
                        ev("downloadFolderImported", item_id, ts, app, **extra)]

    def no_arr_writes(self):
        for a in (self.radarr, self.sonarr, self.r4k):
            self.assertEqual(a.writes, [])


class Restarting(Base):
    """Plex is off for its nightly restart when an hourly run starts"""

    def go(self, answers):
        real, waits = self.plex.handle, []
        left = list(answers)
        self.plex.handle = lambda m, path, q, t: (left.pop(0), {}) if left and path == "/library/sections" \
            else real(m, path, q, t)
        with mock.patch.object(T.time, "sleep", waits.append):
            rc, out = self.run_cmd("plex-addedat", apply=True)
        return rc, waits, out

    def test_the_first_read_is_tried_again_while_nothing_answers(self):
        rc, waits, out = self.go([503, 503])
        self.assertEqual((rc, waits), (0, [10, 20]), out)

    def test_an_answer_that_is_a_refusal_is_not_tried_again(self):
        rc, waits, out = self.go([401, 401])
        self.assertEqual((rc, waits), (1, []), out)

    def test_it_gives_up_and_says_so(self):
        self.srv.close()
        with mock.patch.object(T.time, "sleep") as nap:
            rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual((rc, nap.call_count), (1, 2), out)
        self.assertRegex(out, S.NO_ANSWER_RX)
        self.srv = FakePlexServer(self.plex)                                    # for tearDown


class Movies(Base):
    def setUp(self):
        super().setUp()
        up = NOW - DAY
        # A: upgraded yesterday; Plex reset its date; the snapshot remembers the original
        self.radarr.items = [{"id": 1, "title": "Alpha", "year": 1999, "tmdbId": 100, "imdbId": "tt100",
                              "added": iso(NOW - 900 * DAY)},
                             {"id": 2, "title": "Bravo", "year": 2026, "tmdbId": 200, "added": iso(NOW - DAY)},
                             {"id": 3, "title": "Charlie", "year": 2001, "tmdbId": 300, "added": iso(NOW - 800 * DAY)}]
        self.radarr.history = [ev("downloadFolderImported", 1, NOW - 400 * DAY),
                               ev("downloadFolderImported", 3, NOW - 200 * DAY),
                               ev("downloadFolderImported", 2, up)]           # B: newly added, no upgrade
        self.upgrade(self.radarr, 1, up)
        self.upgrade(self.radarr, 3, up)
        self.plex.movie(1, 11, "Alpha", up + 120, tmdb=100, imdb="tt100")
        self.plex.movie(1, 12, "Alpha", NOW - 2 * DAY, tmdb=999)              # same title, another film
        self.plex.movie(1, 21, "Bravo", up + 120, tmdb=200)
        self.plex.movie(1, 31, "Charlie", up + 120, tmdb=300)
        self.snapshot({"1": {"tmdb:100": NOW - 300 * DAY, "imdb:tt100": NOW - 300 * DAY}})

    def test_upgrade_gets_snapshot_date_back_locked(self):
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.added(11), NOW - 300 * DAY)
        self.assertTrue(self.plex.locked(11))
        self.assertIn("(snapshot)", out)
        put = next(p for p in self.plex.puts if p["id"] == "11")
        self.assertEqual(put, {"type": "1", "id": "11", "addedAt.value": str(NOW - 300 * DAY),
                               "addedAt.locked": "1", "section": "1"})            # editAddedAt's request
        self.assertEqual(self.plex.added(12), NOW - 2 * DAY)                    # matched by tmdb, never by title
        self.no_arr_writes()

    def test_new_movie_is_never_touched(self):
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(21), NOW - DAY + 120)
        self.assertFalse(self.plex.locked(21))
        self.assertFalse(any(p["id"] == "21" for p in self.plex.puts))

    def test_no_snapshot_falls_back_to_earliest_history_import(self):
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)
        self.assertIn("(history)", out)

    def test_no_history_falls_back_to_radarr_added(self):
        self.radarr.history = [r for r in self.radarr.history if not (r["movieId"] == 3 and r["date"] < iso(NOW - 5 * DAY))]
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 800 * DAY)

    def test_a_snapshot_taken_after_the_upgrade_does_not_count(self):
        self.snapshot({"1": {"tmdb:300": NOW - DAY + 120}})                     # the reset date, recorded late
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)                  # history wins

    def test_never_later_than_plex(self):
        self.plex.items["31"]["addedAt"] = NOW - 500 * DAY                      # Plex already has an older date
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 500 * DAY)
        self.assertFalse(any(p["id"] == "31" for p in self.plex.puts))

    def test_outside_the_window_is_left(self):
        rc, out = self.run_cmd("plex-addedat", apply=True, days=0.5)
        self.assertEqual(self.plex.puts, [])

    def test_dry_run_writes_nothing(self):
        rc, out = self.run_cmd("plex-addedat")
        self.assertEqual(rc, 0, out)
        self.assertIn("PLEX ADDEDAT: 2 to put back (dry run)", out)
        self.assertEqual(self.plex.puts, [])
        self.assertFalse([r for r in self.plex.requests if not r.startswith("GET ")])
        self.assertEqual(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "*")), [])
        self.assertEqual(self.plex.added(11), NOW - DAY + 120)

    def test_second_run_is_a_no_op(self):
        self.run_cmd("plex-addedat", apply=True)
        n = len(self.plex.puts)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(len(self.plex.puts), n)
        self.assertIn("PLEX ADDEDAT: 0 put back", out)

    def test_undo_restores_old_values(self):
        self.plex.items["31"]["Field"] = [{"name": "addedAt", "locked": False}]
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(11), NOW - 300 * DAY)
        journal = glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]
        with open(journal) as fh:
            rows = [json.loads(x) for x in fh]
        ok = [r for r in rows if r["phase"] == "ok"]
        self.assertEqual({(r["body"]["id"], r["old"]["addedAt"], r["body"]["addedAt.value"]) for r in ok},
                         {("11", NOW - DAY + 120, NOW - 300 * DAY), ("31", NOW - DAY + 120, NOW - 200 * DAY)})
        self.plex.items["31"]["addedAt"] = NOW - 50 * DAY                       # changed by hand since: left alone
        rc, out = self.run_cmd("plex-addedat", undo=journal)
        self.assertIn("1 item(s) would be restored", out)
        self.assertEqual(self.plex.added(11), NOW - 300 * DAY)                  # dry run
        rc, out = self.run_cmd("plex-addedat", undo=journal, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.added(11), NOW - DAY + 120)
        self.assertFalse(self.plex.locked(11))                                  # it was not locked before
        self.assertEqual(self.plex.added(31), NOW - 50 * DAY)
        self.assertIn("1 left alone (changed since)", out)

    def test_read_back_mismatch_fails(self):
        orig = self.plex.handle

        def ignore_puts(method, path, q, token):
            if method == "PUT":
                return 200, {}                                                  # Plex says ok, changes nothing
            return orig(method, path, q, token)
        self.plex.handle = ignore_puts
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 1)
        self.assertIn("FAILED", out)

    def test_token_never_appears(self):
        self.run_cmd("plex-snapshot")
        rc, out = self.run_cmd("plex-addedat", apply=True)
        rc2, out2 = self.run_cmd("plex-addedat")
        self.assertEqual(self.plex.bad_auth, 0)                                 # the header carried it
        texts = [out, out2] + self.plex.requests
        for dirpath, _, names in os.walk(self.cfg["state_dir"]):
            for f in names:
                with open(os.path.join(dirpath, f), errors="replace") as fh:
                    texts.append(fh.read())
        self.assertTrue(any("plex-addedat-2" in t or '"phase"' in t for t in texts))
        for t in texts:
            self.assertNotIn(TOKEN, t)
        self.assertNotIn(TOKEN, json.dumps(self.cfg))
        # an error text names the path only
        self.plex.handle = lambda *a: (500, {})
        with self.assertRaises(RuntimeError) as cm:
            T.PlexClient(self.cfg["plex"]).get("/library/sections")
        self.assertNotIn(TOKEN, str(cm.exception))
        self.assertNotIn(TOKEN, T.redact(f"x {TOKEN} y"))


class Report(Movies):
    """plex-addedat-report.json: the last run for the status page's /plex, written by every run, no token.
    Movies' library; Movies' own tests are not run again here (set to None below)."""
    def report(self):
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_REPORT)) as fh:
            return json.load(fh)

    def test_dry_run_writes_the_report(self):
        rc, out = self.run_cmd("plex-addedat")
        self.assertEqual(rc, 0, out)
        r = self.report()
        self.assertEqual(r["mode"], "dry run")
        self.assertEqual(r["days"], 2)
        self.assertIsNone(r["journal"])
        self.assertEqual({x["title"] for x in r["sections"]}, {"Movies", "TV Shows", "Movies 4K"})
        self.assertEqual(sorted(x["title"] for x in r["rows"]), ["Alpha (1999)", "Charlie (2001)"])
        a = next(x for x in r["rows"] if x["title"].startswith("Alpha"))
        self.assertEqual((a["section"], a["old"], a["new"], a["source"], a["result"]),
                         ("Movies", NOW - DAY + 120, NOW - 300 * DAY, "snapshot", "would put back"))
        self.assertEqual(set(a), {"section", "instance", "title", "upgraded", "old", "new", "source", "result",
                                  "rk", "section_key"})          # Plex's ids: the /plex page's Refresh / Fix buttons
        self.assertEqual(self.plex.puts, [])

    def test_apply_writes_results_and_journal(self):
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        r = self.report()
        self.assertEqual(r["mode"], "apply")
        self.assertEqual({x["result"] for x in r["rows"]}, {"put back"})
        self.assertTrue(os.path.basename(r["journal"]).startswith("plex-addedat-2"))
        self.assertTrue(os.path.exists(r["journal"]))
        text = json.dumps(r)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(self.srv.url, text)                                  # no Plex URL either
        rc, out = self.run_cmd("plex-addedat", apply=True)                    # nothing to do: an empty table
        self.assertEqual(self.report()["rows"], [])

    def test_skips_and_failures_are_in_the_report(self):
        orig = self.plex.handle

        def ignore_puts(method, path, q, token):
            if method == "PUT":
                return 200, {}
            return orig(method, path, q, token)
        self.plex.handle = ignore_puts
        self.run_cmd("plex-addedat", apply=True)
        r = self.report()
        self.assertTrue(all(x["result"].startswith("FAILED") for x in r["rows"]))
        self.radarr.history.append(ev("movieFileDeleted", 2, NOW - DAY // 2, "radarr", reason="Upgrade"))  # no import
        self.plex.handle = orig
        self.run_cmd("plex-addedat")
        self.assertEqual(self.report()["skipped"].get("upgrade without a paired import"), 1)

    def test_plex_down_writes_an_error_report(self):
        self.plex.handle = lambda *a: (500, {})
        rc, out = self.run_cmd("plex-addedat")
        self.assertEqual(rc, 1)
        r = self.report()
        self.assertIn("stopped, nothing changed", r["error"])
        self.assertEqual(r["rows"], [])
        self.assertNotIn(TOKEN, json.dumps(r))


for _n in [n for n in vars(Movies) if n.startswith("test_")]:
    setattr(Report, _n, None)


class Protected(Base):
    def test_protected_instance_history_is_read_its_plex_section_fixed(self):
        self.r4k.items = [{"id": 7, "title": "Delta", "year": 1990, "tmdbId": 700, "added": iso(NOW - 600 * DAY)}]
        self.r4k.history = [ev("downloadFolderImported", 7, NOW - 600 * DAY)]
        self.upgrade(self.r4k, 7, NOW - 3600)
        self.plex.movie(3, 71, "Delta", NOW - 3000, tmdb=700)
        self.plex.movie(1, 72, "Delta", NOW - 3000, tmdb=700)                  # the 1080p library's copy: not its section
        self.assertTrue(self.model().protected("radarr-4k"))
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(71), NOW - 600 * DAY)
        self.assertEqual(self.plex.added(72), NOW - 3000)
        self.no_arr_writes()


class Episodes(Base):
    def test_matched_by_tvdb_season_episode(self):
        up = NOW - DAY
        self.sonarr.items = [{"id": 5, "title": "Echo", "tvdbId": 555}, {"id": 6, "title": "Echo", "tvdbId": 666}]
        series = {"id": 5, "title": "Echo", "tvdbId": 555}
        episode = {"id": 51, "seriesId": 5, "seasonNumber": 2, "episodeNumber": 3}
        self.sonarr.history = [ev("downloadFolderImported", 51, NOW - 700 * DAY, "sonarr", seriesId=5)]
        self.upgrade(self.sonarr, 51, up, "sonarr", seriesId=5, series=series, episode=episode)
        self.plex.show(2, 50, "Echo", 555)
        self.plex.show(2, 60, "Echo", 666)                                      # same title, other show
        self.plex.episode(2, 501, 50, 2, 3, up + 60)
        self.plex.episode(2, 502, 50, 3, 2, up + 60)                            # same show, other episode
        self.plex.episode(2, 601, 60, 2, 3, up + 60)                            # same S/E, other show
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.added(501), NOW - 700 * DAY)
        self.assertTrue(self.plex.locked(501))
        self.assertEqual(self.plex.added(502), up + 60)
        self.assertEqual(self.plex.added(601), up + 60)
        put = next(p for p in self.plex.puts if p["id"] == "501")
        self.assertEqual((put["type"], put["section"]), ("4", "2"))
        self.assertIn("Echo S02E03", out)

    def test_snapshot_records_episodes_and_keeps_the_earliest(self):
        self.plex.show(2, 50, "Echo", 555)
        self.plex.episode(2, 501, 50, 2, 3, NOW - 100 * DAY)
        self.plex.movie(1, 11, "Alpha", NOW - 300 * DAY, tmdb=100, imdb="tt100")
        rc, out = self.run_cmd("plex-snapshot")
        self.assertEqual(rc, 0, out)
        self.assertIn("PLEX SNAPSHOT:", out)
        self.plex.items["501"]["addedAt"] = NOW                                 # an upgrade reset it
        self.plex.items["11"]["addedAt"] = NOW
        self.run_cmd("plex-snapshot")
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT)) as fh:
            snap = json.load(fh)
        self.assertEqual(snap["sections"]["2"]["items"]["tvdb:555:2:3"], NOW - 100 * DAY)
        self.assertEqual(snap["sections"]["1"]["items"]["tmdb:100"], NOW - 300 * DAY)
        self.assertEqual(snap["sections"]["1"]["items"]["imdb:tt100"], NOW - 300 * DAY)
        self.assertNotIn("4", snap["sections"])                                 # Music is never listed
        self.assertFalse([r for r in self.plex.requests if not r.startswith("GET ")])


class Config(Base):
    def test_section_by_id_and_root_folder_coverage(self):
        self.cfg["plex"]["sections"] = ["1", "TV Shows"]
        self.write_cfg()
        rows, skipped, secs = T.plex_addedat_plan(self.model(), self.clients(), T.PlexClient(self.cfg["plex"]),
                                                  self.cfg["plex"], {}, 2)
        self.assertEqual({s["title"]: s["instances"] for s in secs}, {"Movies": ["radarr"], "TV Shows": ["sonarr"]})

    def test_doctor_checks_reachable_and_sections(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(T.doctor_plex(self.model()), [])
        self.assertIn("reachable", buf.getvalue())
        self.cfg["plex"]["sections"] = ["Movies", "Films"]
        self.write_cfg()
        with contextlib.redirect_stdout(io.StringIO()):
            bad = T.doctor_plex(self.model())
        self.assertTrue(bad and "'Films'" in bad[0], bad)
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": ""}), contextlib.redirect_stdout(io.StringIO()):
            bad = T.doctor_plex(self.model())
        self.assertTrue(bad and "PLEX_TOKEN" in bad[0], bad)
        self.srv.close()
        self.cfg["plex"]["sections"] = ["Movies"]
        self.write_cfg()
        with contextlib.redirect_stdout(io.StringIO()):
            bad = T.doctor_plex(self.model())
        self.assertTrue(bad and bad[0].startswith("plex:"), bad)
        self.srv = FakePlexServer(self.plex)                                    # for tearDown

    def test_missing_section_stops_the_job(self):
        self.cfg["plex"]["sections"] = ["Films"]
        self.write_cfg()
        with self.assertRaises(T.Abort):
            self.run_cmd("plex-addedat")

    def test_config_validation(self):
        for bad in ("Movies", [True], {"Movies": "radarr"}):
            self.cfg["plex"]["sections"] = bad
            self.write_cfg()
            with self.assertRaises(T.Abort):
                self.model()
        self.cfg["plex"]["sections"] = ["Movies", 2]
        self.cfg["plex"]["token_env"] = "MY_PLEX"
        self.write_cfg()
        self.model()
        with mock.patch.dict(os.environ, {"MY_PLEX": TOKEN}):
            self.assertEqual(T.PlexClient(self.cfg["plex"]).token, TOKEN)


class AddedAtEdges(Base):
    """plex-addedat edge cases: each test is one failure mode"""

    def movie_upgraded(self, mid=3, rk=31, tmdb=300, added_days=800, imported_days=200, plex_at=None, up=None):
        up = up or NOW - DAY
        self.radarr.items.append({"id": mid, "title": f"M{mid}", "year": 2001, "tmdbId": tmdb,
                                  "added": iso(NOW - added_days * DAY) if added_days else "0001-01-01T00:00:00Z"})
        if imported_days:
            self.radarr.history.append(ev("downloadFolderImported", mid, NOW - imported_days * DAY))
        self.upgrade(self.radarr, mid, up)
        self.plex.movie(1, rk, f"M{mid}", up + 120 if plex_at is None else plex_at, tmdb=tmdb)
        return up

    def test_plex_kept_its_date_is_left_alone(self):
        # a second edition with the same tmdb id, or an item Plex hasn't rescanned: its date predates the upgrade
        self.movie_upgraded(plex_at=NOW - 30 * DAY)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.puts, [])
        self.assertIn("Plex kept its date through the upgrade", out)

    def test_undo_is_not_reverted_by_the_next_run(self):
        up = self.movie_upgraded()
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)
        journal = glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]
        rc, out = self.run_cmd("plex-addedat", undo=journal, apply=True)
        self.assertEqual((rc, self.plex.added(31)), (0, up + 120), out)
        rc, out = self.run_cmd("plex-addedat", apply=True)                      # the hourly job
        self.assertEqual(self.plex.added(31), up + 120)
        self.assertIn("put back by plex-addedat --undo", out)
        later = NOW - 3600                                                      # upgraded again: fixed again
        self.upgrade(self.radarr, 3, later)
        self.plex.items["31"]["addedAt"] = later + 60
        self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)

    def test_history_read_failure_skips_instead_of_falling_back(self):
        self.movie_upgraded()
        orig = self.radarr.get

        def broken(path, *a, **k):
            if path.startswith("/history/movie"):
                raise RuntimeError("radarr /history/movie: HTTP 500")
            return orig(path, *a, **k)
        self.radarr.get = broken
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.puts, [])                                    # not the movie's `added` date
        self.assertIn("could not be read (tried again next run)", out)

    def test_placeholder_added_date_is_not_used(self):
        self.movie_upgraded(added_days=None, imported_days=None)               # added 0001-01-01, no earlier import
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.puts, [])
        self.assertIn("no earlier date known", out)

    def episode_upgraded(self, series_added=None, air=None, imported_days=None):
        up = NOW - DAY
        series = {"id": 5, "title": "Echo", "tvdbId": 555}
        self.sonarr.items = [dict(series, **({"added": iso(series_added)} if series_added else {}))]
        episode = dict({"id": 51, "seriesId": 5, "seasonNumber": 1, "episodeNumber": 1},
                       **({"airDateUtc": iso(air)} if air else {}))
        if imported_days:
            self.sonarr.history.append(ev("downloadFolderImported", 51, NOW - imported_days * DAY, "sonarr",
                                          seriesId=5))
        self.upgrade(self.sonarr, 51, up, "sonarr", seriesId=5, series=series, episode=episode)
        self.plex.show(2, 50, "Echo", 555)
        self.plex.episode(2, 501, 50, 1, 1, up + 60)
        return up

    def test_sonarr_falls_back_to_series_added_or_air_date(self):
        self.episode_upgraded(series_added=NOW - 400 * DAY, air=NOW - 90 * DAY)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(501), NOW - 90 * DAY)                  # the later of the two
        self.assertIn("(air date)", out)

    def test_sonarr_series_added_alone(self):
        self.episode_upgraded(series_added=NOW - 400 * DAY)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(501), NOW - 400 * DAY)
        self.assertIn("(series added)", out)

    def test_sonarr_with_only_the_upgrade_import_is_skipped(self):
        up = self.episode_upgraded(air=NOW - 3600)                              # aired after the upgrade: no use
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.puts, [])
        self.assertIn("no earlier date known", out)

    def test_numeric_event_types(self):
        self.radarr.items = [{"id": 3, "title": "Charlie", "year": 2001, "tmdbId": 300, "added": iso(NOW - 800 * DAY)}]
        ty = T.HISTORY_TYPES["radarr"]
        self.radarr.history = [
            dict(ev("x", 3, NOW - 200 * DAY), eventType=ty["downloadFolderImported"]),
            dict(ev("x", 3, NOW - DAY, reason="Upgrade"), eventType=ty["movieFileDeleted"]),
            dict(ev("x", 3, NOW - DAY), eventType=ty["downloadFolderImported"])]
        self.plex.movie(1, 31, "Charlie", NOW - DAY + 120, tmdb=300)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)

    def test_plex_paging(self):
        for i in range(7):
            self.plex.movie(1, 100 + i, f"P{i}", NOW - (300 + i) * DAY, tmdb=1000 + i)
        with mock.patch.object(T, "PLEX_PAGE", 2):
            rc, out = self.run_cmd("plex-snapshot")
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT)) as fh:
            items = json.load(fh)["sections"]["1"]["items"]
        self.assertEqual({k for k in items if k.startswith("tmdb:10")}, {f"tmdb:{1000 + i}" for i in range(7)})

    def test_legacy_agent_guids(self):
        self.assertEqual(T.plex_movie_keys({"guid": "com.plexapp.agents.imdb://tt0133093?lang=en"}),
                         ["imdb:tt0133093"])
        self.assertEqual(T.plex_movie_keys({"guid": "com.plexapp.agents.themoviedb://603?lang=en"}), ["tmdb:603"])
        self.assertEqual(T.plex_show_tvdb({"guid": "com.plexapp.agents.thetvdb://555?lang=en"}), "555")
        self.assertIsNone(T.plex_show_tvdb({"guid": "plex://show/5d9c086c"}))

    def test_snapshot_forgets_keys_plex_stopped_listing(self):
        self.plex.movie(1, 11, "Alpha", NOW - 300 * DAY, tmdb=100)
        self.plex.movie(1, 12, "Gone", NOW - 300 * DAY, tmdb=101)
        self.run_cmd("plex-snapshot")
        del self.plex.items["12"]
        self.run_cmd("plex-snapshot")
        path = os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT)
        with open(path) as fh:
            snap = json.load(fh)
        self.assertIn("tmdb:101", snap["sections"]["1"]["items"])              # missing one night: kept
        with mock.patch.object(T.time, "time", return_value=NOW + (T.ADDEDAT_FORGET_DAYS + 1) * DAY):
            self.run_cmd("plex-snapshot")
        with open(path) as fh:
            snap = json.load(fh)
        self.assertNotIn("tmdb:101", snap["sections"]["1"]["items"])           # gone for weeks: forgotten
        self.assertIn("tmdb:100", snap["sections"]["1"]["items"])

    def test_unreadable_snapshot_is_moved_aside_not_overwritten(self):
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        path = os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT)
        with open(path, "w") as fh:
            fh.write('{"sections": {"1": {"items": {"tmdb:1"')
        rc, out = self.run_cmd("plex-addedat")
        self.assertIn("could not be read", out)
        self.assertTrue(os.path.exists(path))                                   # a dry run moves nothing
        rc, out = self.run_cmd("plex-snapshot")
        self.assertEqual(rc, 0, out)
        aside = glob.glob(path + ".unreadable-*")
        self.assertEqual(len(aside), 1)
        with open(aside[0]) as fh:
            self.assertIn("tmdb:1", fh.read())

    def test_plex_down_is_a_clean_stop(self):
        self.movie_upgraded()
        self.srv.close()
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 1)
        self.assertIn("PLEX ADDEDAT: stopped, nothing changed", out)
        rc, out = self.run_cmd("plex-snapshot")
        self.assertEqual(rc, 1)
        self.assertIn("PLEX SNAPSHOT: stopped", out)
        self.srv = FakePlexServer(self.plex)                                    # for tearDown

    def test_failed_read_back_is_journaled_and_undoable(self):
        self.movie_upgraded()
        orig, puts = self.plex.handle, []

        def fail_after_put(method, path, q, token):
            if method == "PUT":
                puts.append(1)
            elif puts and path.startswith("/library/metadata/"):
                return 500, {}
            return orig(method, path, q, token)
        self.plex.handle = fail_after_put
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 1)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)                  # the PUT did go through
        journal = glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]
        with open(journal) as fh:
            self.assertIn("unknown", [json.loads(x)["phase"] for x in fh])
        self.plex.handle = orig
        rc, out = self.run_cmd("plex-addedat", undo=journal, apply=True)
        self.assertEqual(self.plex.added(31), NOW - DAY + 120, out)

    def test_undo_restores_a_lock_that_was_there(self):
        self.movie_upgraded()
        self.plex.items["31"]["Field"] = [{"name": "addedAt", "locked": True}]
        self.run_cmd("plex-addedat", apply=True)
        journal = glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]
        self.run_cmd("plex-addedat", undo=journal, apply=True)
        self.assertEqual(self.plex.added(31), NOW - DAY + 120)
        self.assertTrue(self.plex.locked(31))

    def test_undo_checks_the_journal(self):
        with self.assertRaises(T.Abort):
            self.run_cmd("plex-addedat", undo=os.path.join(self.tmp, "nope.jsonl"), apply=True)
        self.plex.movie(3, 71, "Delta", NOW, tmdb=700)
        self.plex.movie(1, 11, "Alpha", NOW, tmdb=100)
        bad = os.path.join(self.tmp, "bad.jsonl")
        rows = [{"instance": "plex", "phase": "ok", "path": "/library/sections/9/all",          # not listed
                 "body": {"type": 1, "id": "11", "addedAt.value": NOW, "addedAt.locked": 1},
                 "old": {"addedAt": NOW - 10 * DAY, "locked": False}},
                {"instance": "plex", "phase": "ok", "path": "/library/sections/1/all",          # id not a number
                 "body": {"type": 1, "id": "11/../x", "addedAt.value": NOW, "addedAt.locked": 1},
                 "old": {"addedAt": NOW - 10 * DAY, "locked": False}},
                {"instance": "plex", "phase": "ok", "path": "/library/sections/1/all",          # wrong type
                 "body": {"type": 4, "id": "11", "addedAt.value": NOW, "addedAt.locked": 1},
                 "old": {"addedAt": NOW - 10 * DAY, "locked": False}}]
        with open(bad, "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        rc, out = self.run_cmd("plex-addedat", undo=bad, apply=True)
        self.assertEqual(self.plex.puts, [])
        self.assertIn("3 journal row(s) ignored", out)
        with open(bad, "a") as fh:
            fh.write("not json\n")
        with self.assertRaises(T.Abort):
            self.run_cmd("plex-addedat", undo=bad, apply=True)

    def test_journal_line_only_when_something_was_written(self):
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertNotIn("journal:", out)
        self.assertEqual(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "*")), [])

    def test_window_reaches_back_to_the_last_good_run(self):
        self.movie_upgraded(up=NOW - 5 * DAY)
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_STATE), "w") as fh:
            json.dump({"last_ok": NOW - 6 * DAY, "undone": {}}, fh)
        rc, out = self.run_cmd("plex-addedat", days=2)                         # a dry run keeps --days
        self.assertIn("PLEX ADDEDAT: 0 to put back", out)
        rc, out = self.run_cmd("plex-addedat", days=2, apply=True)              # the hourly job after an outage
        self.assertIn("looking back", out)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_STATE)) as fh:
            self.assertGreaterEqual(json.load(fh)["last_ok"], NOW)


class Sections(Base):
    def test_listed_by_name_and_id_is_one_section(self):
        self.cfg["plex"]["sections"] = {"Movies": ["radarr"], "1": None, "TV Shows": None}
        self.write_cfg()
        secs, missing = T.plex_resolve_sections(T.PlexClient(self.cfg["plex"]), self.cfg["plex"])
        self.assertEqual(sorted(s["key"] for s in secs), ["1", "2"])

    def test_two_libraries_with_one_name_need_an_id(self):
        self.plex.sections.append({"key": "5", "type": "movie", "title": "Movies", "Location": [{"path": "/x"}]})
        with self.assertRaisesRegex(T.Abort, "list it by its id"):
            T.plex_resolve_sections(T.PlexClient(self.cfg["plex"]), self.cfg["plex"])
        self.cfg["plex"]["sections"] = ["5"]
        secs, _ = T.plex_resolve_sections(T.PlexClient(self.cfg["plex"]), self.cfg["plex"])
        self.assertEqual([s["key"] for s in secs], ["5"])

    def test_instance_names_are_checked(self):
        self.cfg["plex"]["sections"] = {"Movies": ["radarr-typo"]}
        self.write_cfg()
        with self.assertRaisesRegex(T.Abort, "radarr-typo"):
            self.model()
        self.cfg["plex"]["sections"] = {"Movies": None, "TV Shows": ["sonarr"]}
        self.write_cfg()
        self.model()


class PlexAddedAtEdges(Base):
    """more plex-addedat edge cases"""
    movie_upgraded = AddedAtEdges.movie_upgraded
    episode_upgraded = AddedAtEdges.episode_upgraded

    def state(self):
        return T.read_addedat_state(self.model())

    def set_last_ok(self, ts):
        T.write_addedat_state(self.model(), {"last_ok": ts, "undone": {}})

    def journal(self):
        return glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]

    def test_a_read_failure_fails_the_run_and_keeps_last_ok(self):
        self.movie_upgraded()
        self.set_last_ok(NOW - 5 * DAY)
        orig = self.radarr.get
        self.radarr.get = lambda path, *a, **k: (_ for _ in ()).throw(RuntimeError("HTTP 500")) \
            if path.startswith("/history/movie") else orig(path, *a, **k)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.state()["last_ok"], NOW - 5 * DAY)
        self.assertIn("could not be read (looked at again next run)", out)

    def test_an_unreachable_listed_instance_fails_the_run(self):
        self.movie_upgraded()
        self.set_last_ok(NOW - 5 * DAY)
        self.clients = lambda: {"radarr": (self.radarr, "radarr", "7.0.3"), "sonarr": (self.sonarr, "sonarr", "4")}
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("radarr-4k: not reachable", out)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY)              # the reachable ones are still fixed
        self.assertEqual(self.state()["last_ok"], NOW - 5 * DAY)

    def test_only_does_not_advance_last_ok(self):
        self.movie_upgraded()
        self.set_last_ok(NOW - 5 * DAY)
        rc, out = self.run_cmd("plex-addedat", apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.state()["last_ok"], NOW - 5 * DAY)

    def test_a_failed_series_read_never_falls_back_to_the_air_date(self):
        self.episode_upgraded(air=NOW - 3650 * DAY)                         # history's series has no `added`
        orig = self.sonarr.get
        self.sonarr.get = lambda path, *a, **k: (_ for _ in ()).throw(RuntimeError("HTTP 500")) \
            if path.startswith("/series/") else orig(path, *a, **k)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.puts, [])
        self.assertEqual(rc, 1, out)

    def test_undo_covers_an_edit_that_never_got_its_result(self):
        up = self.movie_upgraded()
        self.run_cmd("plex-addedat", apply=True)
        path = self.journal()
        with open(path) as fh:
            rows = [json.loads(x) for x in fh]
        with open(path, "w") as fh:                                         # killed after the PUT: attempt only
            fh.write(json.dumps(rows[0]) + "\n")
        rc, out = self.run_cmd("plex-addedat", undo=path, apply=True)
        self.assertEqual((rc, self.plex.added(31)), (0, up + 120), out)

    def test_undo_leaves_out_an_edit_plex_refused(self):
        self.movie_upgraded()
        self.run_cmd("plex-addedat", apply=True)
        path = self.journal()
        with open(path) as fh:
            rows = [json.loads(x) for x in fh]
        rows[-1].update(phase="error", error="Plex /library/sections/1/all: HTTP 400")
        with open(path, "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        rc, out = self.run_cmd("plex-addedat", undo=path, apply=True)
        self.assertIn("0 item(s) restored", out)

    def test_undo_keeps_going_and_counts_only_what_it_restored(self):
        a = self.movie_upgraded()
        self.movie_upgraded(mid=4, rk=41, tmdb=400)
        self.run_cmd("plex-addedat", apply=True)
        self.plex.fail_meta = {"41"}
        rc, out = self.run_cmd("plex-addedat", undo=self.journal(), apply=True)
        self.assertEqual(rc, 1)
        self.assertIn("1 item(s) restored", out)
        self.assertIn("1 FAILED", out)
        self.assertEqual(self.plex.added(31), a + 120)
        self.assertIn("31", self.state()["undone"])

    def test_a_put_without_an_answer_is_journaled_unknown(self):
        self.movie_upgraded()
        with mock.patch.object(T.PlexClient, "put", side_effect=T.PlexUnsure("Plex x: timed out")):
            rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 1)
        with open(self.journal()) as fh:
            self.assertEqual(json.loads(fh.readlines()[-1])["phase"], "unknown")

    def test_undone_item_upgraded_again_while_plex_keeps_the_date(self):
        up = self.movie_upgraded()
        self.run_cmd("plex-addedat", apply=True)
        self.run_cmd("plex-addedat", undo=self.journal(), apply=True)
        self.upgrade(self.radarr, 3, NOW - 3600)                            # upgraded again; Plex keeps up + 120
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), up + 120)
        self.assertIn("put back by plex-addedat --undo", out)

    def test_delete_and_import_either_side_of_the_window(self):
        edge = NOW - 2 * DAY
        self.radarr.items.append({"id": 3, "title": "M3", "year": 2001, "tmdbId": 300, "added": iso(NOW - 800 * DAY)})
        self.radarr.history += [ev("downloadFolderImported", 3, NOW - 200 * DAY),
                                ev("movieFileDeleted", 3, edge - 5, reason="Upgrade"),
                                ev("downloadFolderImported", 3, edge + 5)]
        self.plex.movie(1, 31, "M3", edge + 60, tmdb=300)
        with mock.patch.object(T, "time", wraps=T.time) as t:
            t.time.return_value = NOW
            rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(self.plex.added(31), NOW - 200 * DAY, out)

    def test_two_instances_one_section_make_one_edit(self):
        self.cfg["plex"]["sections"] = {"Movies": ["radarr", "radarr-4k"]}
        self.write_cfg()
        self.movie_upgraded()
        self.r4k.items.append({"id": 3, "title": "M3", "year": 2001, "tmdbId": 300, "added": iso(NOW - 900 * DAY)})
        self.r4k.history.append(ev("downloadFolderImported", 3, NOW - 300 * DAY))
        self.upgrade(self.r4k, 3, NOW - DAY + 30)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(len(self.plex.puts), 1, out)
        self.assertEqual(self.plex.added(31), NOW - 300 * DAY)

    def test_runs_that_write_take_turns(self):
        self.movie_upgraded()
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with T._run_lock(os.path.join(self.cfg["state_dir"], "plex-addedat.lock")) as mine:
            self.assertTrue(mine)
            rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual((rc, self.plex.puts), (1, []))
        self.assertIn("another plex-addedat", out)
        rc, out = self.run_cmd("plex-addedat")                              # a dry run doesn't wait
        self.assertEqual(rc, 0, out)

    def test_snapshot_reads_past_a_capped_page(self):
        for i in range(7):
            self.plex.movie(1, 100 + i, f"M{i}", NOW - DAY, tmdb=1000 + i)
        self.plex.cap = 3
        with mock.patch.object(T, "PLEX_PAGE", 10):
            rc, out = self.run_cmd("plex-snapshot")
        snap = T.read_addedat_snapshot(self.model())
        self.assertEqual(len(snap["sections"]["1"]["items"]), 7, out)

    def test_snapshot_keeps_a_section_taken_out_for_a_while(self):
        self.plex.movie(3, 71, "Delta", NOW - 50 * DAY, tmdb=700)
        self.run_cmd("plex-snapshot")
        del self.cfg["plex"]["sections"]["Movies 4K"]
        self.write_cfg()
        rc, out = self.run_cmd("plex-snapshot")
        snap = T.read_addedat_snapshot(self.model())
        self.assertEqual(snap["sections"]["3"]["items"], {"tmdb:700": NOW - 50 * DAY})
        self.assertIn("no longer listed", out)

    def test_corrupt_snapshot_stays_while_plex_is_down(self):
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        p = os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT)
        with open(p, "w") as fh:
            fh.write("not json")
        self.srv.close()
        rc, out = self.run_cmd("plex-snapshot")
        self.assertEqual(rc, 1)
        self.assertTrue(os.path.exists(p))
        self.srv = FakePlexServer(self.plex)                                # for tearDown


class Renames(Base):
    """--include-renames: a file the arr renamed (rename-apply) that Plex took as new gets its snapshot date
    back through the same plan, read-back, journal and undo as an upgrade. Off by default."""

    def setUp(self):
        super().setUp()
        self.ren = NOW - DAY
        # a movie renamed yesterday; Plex reset its date; the snapshot remembers the original
        self.radarr.items = [{"id": 7, "title": "Golf", "year": 2005, "tmdbId": 700, "added": iso(NOW - 900 * DAY)},
                             {"id": 8, "title": "Hotel", "year": 2006, "tmdbId": 800, "added": iso(NOW - 900 * DAY)}]
        self.radarr.history = [ev("movieFileRenamed", 7, self.ren),
                               ev("movieFileRenamed", 8, self.ren)]                 # Hotel: Plex kept its date
        self.plex.movie(1, 71, "Golf", self.ren + 120, tmdb=700)
        self.plex.movie(1, 81, "Hotel", NOW - 300 * DAY, tmdb=800)
        # an episode renamed yesterday, the same
        series = {"id": 5, "title": "Echo", "tvdbId": 555}
        episode = {"id": 51, "seriesId": 5, "seasonNumber": 1, "episodeNumber": 2}
        self.sonarr.items = [series]
        self.sonarr.history = [ev("episodeFileRenamed", 51, self.ren, "sonarr", seriesId=5, series=series,
                                  episode=episode)]
        self.plex.show(2, 50, "Echo", 555)
        self.plex.episode(2, 512, 50, 1, 2, self.ren + 60)
        os.makedirs(self.cfg["state_dir"], exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_SNAPSHOT), "w") as fh:
            json.dump({"at": iso(NOW), "sections": {
                "1": {"title": "Movies", "type": "movie",
                      "items": {"tmdb:700": NOW - 400 * DAY, "tmdb:800": NOW - 300 * DAY}},
                "2": {"title": "TV Shows", "type": "show", "items": {"tvdb:555:1:2": NOW - 500 * DAY}}}}, fh)

    def journal(self):
        return glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]

    def test_renames_are_ignored_without_the_flag(self):
        paths = []
        for a in (self.radarr, self.sonarr):
            a.get = (lambda orig: lambda path, *x, **k: (paths.append(path), orig(path, *x, **k))[1])(a.get)
        rc, out = self.run_cmd("plex-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.puts, [])
        self.assertEqual((self.plex.added(71), self.plex.added(512)), (self.ren + 120, self.ren + 60))
        self.assertTrue(any(p.startswith("/history/since") for p in paths))
        self.assertFalse([p for p in paths if "Renamed" in p])              # rename history isn't even read
        self.assertNotIn("renamed", out)

    def test_renamed_movie_and_episode_get_the_snapshot_date_back(self):
        rc, out = self.run_cmd("plex-addedat", apply=True, include_renames=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.added(71), NOW - 400 * DAY)
        self.assertTrue(self.plex.locked(71))
        self.assertEqual(self.plex.added(512), NOW - 500 * DAY)
        self.assertTrue(self.plex.locked(512))
        self.assertEqual(self.plex.added(81), NOW - 300 * DAY)              # already right: left alone
        self.assertFalse(any(p["id"] == "81" for p in self.plex.puts))
        self.assertIn("Plex kept its date through the rename", out)
        self.assertIn("upgraded or renamed", out)
        self.assertRegex(out, r"Golf \(2005\) +renamed ")
        self.assertRegex(out, r"Echo S01E02 +renamed ")
        self.assertNotIn(" upgraded 20", out)
        with open(os.path.join(self.cfg["state_dir"], T.ADDEDAT_REPORT)) as fh:
            rep = json.load(fh)
        self.assertTrue(rep["include_renames"])
        self.assertEqual({r["title"]: r["change"] for r in rep["rows"]},
                         {"Golf (2005)": "renamed", "Echo S01E02": "renamed"})
        with open(self.journal()) as fh:
            ok = [json.loads(x) for x in fh if '"ok"' in x]
        self.assertEqual({r["change"] for r in ok}, {"renamed"})
        self.assertIsNotNone(T.read_addedat_state(self.model())["last_ok"])  # a full run, like any other
        self.no_arr_writes()
        rc, out = self.run_cmd("plex-addedat", apply=True, include_renames=True)   # the next run: nothing to do
        self.assertEqual(rc, 0, out)
        self.assertIn("PLEX ADDEDAT: 0 put back", out)

    def test_upgrade_and_rename_of_one_movie_is_one_upgraded_row(self):
        self.upgrade(self.radarr, 7, NOW - 2 * 3600)
        self.plex.items["71"]["addedAt"] = NOW - 2 * 3600 + 60
        rc, out = self.run_cmd("plex-addedat", include_renames=True)
        self.assertRegex(out, r"Golf \(2005\) +upgraded ")
        self.assertEqual(out.count("Golf (2005)"), 1)

    def test_newer_than_the_snapshot_only(self):
        self.plex.items["71"]["addedAt"] = NOW - 400 * DAY                  # at the snapshot date already
        rc, out = self.run_cmd("plex-addedat", apply=True, include_renames=True)
        self.assertFalse(any(p["id"] == "71" for p in self.plex.puts))
        self.assertEqual(self.plex.added(71), NOW - 400 * DAY)

    def test_undo_restores_a_rename_edit(self):
        self.run_cmd("plex-addedat", apply=True, include_renames=True)
        j = self.journal()
        rc, out = self.run_cmd("plex-addedat", undo=j)
        self.assertIn("2 item(s) would be restored", out)
        self.assertEqual(self.plex.added(71), NOW - 400 * DAY)              # dry run
        rc, out = self.run_cmd("plex-addedat", undo=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.plex.added(71), self.plex.locked(71)), (self.ren + 120, False))
        self.assertEqual((self.plex.added(512), self.plex.locked(512)), (self.ren + 60, False))
        rc, out = self.run_cmd("plex-addedat", apply=True, include_renames=True)   # the hourly job leaves them
        self.assertEqual(self.plex.added(71), self.ren + 120)
        self.assertIn("put back by plex-addedat --undo", out)

    def test_unread_rename_history_fails_the_run(self):
        T.write_addedat_state(self.model(), {"last_ok": NOW - 5 * DAY, "undone": {}})
        self.upgrade(self.radarr, 8, NOW - 3600)                            # an upgrade still goes through
        self.plex.items["81"]["addedAt"] = NOW - 3600 + 60
        orig = self.radarr.get

        def broken(path, *a, **k):
            if path.startswith("/history/since") and "movieFileRenamed" in path:
                raise RuntimeError("radarr /history/since: HTTP 500")
            return orig(path, *a, **k)
        self.radarr.get = broken
        rc, out = self.run_cmd("plex-addedat", apply=True, include_renames=True)
        self.assertEqual(rc, 1, out)
        self.assertIn("could not be read (looked at again next run)", out)
        self.assertEqual(self.plex.added(71), self.ren + 120)               # the rename wasn't read
        self.assertEqual(self.plex.added(81), NOW - 300 * DAY)              # the upgrade was fixed
        self.assertEqual(T.read_addedat_state(self.model())["last_ok"], NOW - 5 * DAY)
        rc, out = self.run_cmd("plex-addedat", include_renames=True)        # the dry run fails closed too
        self.assertEqual(rc, 1, out)
        rc, out = self.run_cmd("plex-addedat", apply=True)                  # without the flag it isn't read
        self.assertEqual(rc, 0, out)

    def test_dry_run_writes_nothing(self):
        rc, out = self.run_cmd("plex-addedat", include_renames=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("PLEX ADDEDAT: 2 to put back (dry run)", out)
        self.assertEqual(self.plex.puts, [])
        self.assertFalse([r for r in self.plex.requests if not r.startswith("GET ")])
        self.assertEqual(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "*")), [])
        self.assertIsNone(T.read_addedat_state(self.model()).get("last_ok"))
        self.assertEqual((self.plex.added(71), self.plex.added(512)), (self.ren + 120, self.ren + 60))
        self.no_arr_writes()

    def test_service_job_does_not_include_renames(self):
        self.assertEqual(S.JOB_ARGS["plex-addedat"], ["plex-addedat", "--days", "2", "--apply"])


class Dec6Small(unittest.TestCase):
    def test_short_url_path_is_not_a_secret(self):
        T.add_secret("http://ntfy.local/x")
        T.add_secret("ab?secret12345")
        self.assertEqual(T.redact("Plex abcd"), "Plex abcd")
        T.add_secret("https://ntfy.sh/longtopic-77aa")
        self.assertNotIn("longtopic-77aa", T.redact("topic longtopic-77aa"))

    def test_activity_undo_command_by_journal(self):
        self.assertEqual(S.journal_undo("plex-addedat-20261205-120000.jsonl", "/p")[:2], ["plex-addedat", "--undo"])
        self.assertIsNone(S.journal_undo("plex-addedat-undo-20261205-120000.jsonl", "/p"))
        self.assertIsNone(S.journal_undo("queue-clean-20261205-120000.jsonl", "/p"))
        self.assertIsNone(S.journal_undo("import-as-20261205-120000.jsonl", "/p"))
        self.assertEqual(S.journal_undo("labels-20261205-120000.jsonl", "/p")[0], "undo-labels")

    def test_plex_refuses_a_redirect_to_another_host(self):
        h = T._PlexRedirect()
        req = T.urllib.request.Request("http://plex:32400/library/sections", headers={"X-Plex-Token": "t"})
        with self.assertRaises(T.urllib.error.HTTPError):
            h.redirect_request(req, None, 302, "Found", {}, "http://elsewhere/x")


class Service(unittest.TestCase):
    def test_jobs_off_by_default_and_only_addedat_applies(self):
        svc = S.service_config({})
        self.assertIs(svc["jobs"]["plex-snapshot"]["enabled"], False)
        self.assertIs(svc["jobs"]["plex-addedat"]["enabled"], False)
        self.assertEqual(svc["jobs"]["plex-addedat"]["every_hours"], 1)
        self.assertEqual(S.JOB_ARGS["plex-addedat"], ["plex-addedat", "--days", "2", "--apply"])
        self.assertEqual(S.JOB_ARGS["plex-snapshot"], ["plex-snapshot"])
        self.assertIn("plex-snapshot", S.RUN_NOW)
        self.assertNotIn("plex-addedat", S.RUN_NOW)                             # a writer: never from the page
        on = S.service_config({"service": {"jobs": {"plex-addedat": {"enabled": True}}}})
        self.assertIs(on["jobs"]["plex-addedat"]["enabled"], True)
        self.assertEqual(on["jobs"]["plex-addedat"]["every_hours"], 1)

    def test_timeouts_and_snapshot_time(self):
        self.assertEqual(S.JOB_TIMEOUT_MIN["plex-addedat"], 20)
        self.assertEqual(S.JOB_TIMEOUT_MIN["plex-snapshot"], 30)
        self.assertEqual(S.service_config({})["jobs"]["plex-snapshot"]["at"], "01:30")   # before Plex's 02:00-05:00

    def test_service_process_registers_the_plex_token(self):
        secret = "plex-service-secret-55aa"
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": secret}):
            S.register_targets({"plex": {"url": "http://plex:32400"}})
        self.assertNotIn(secret, T.redact(f"x {secret} y"))


class OriginalDate(unittest.TestCase):
    """a file renamed right after its first import is a new title, not one to backdate"""

    def test_rename_right_after_first_import_has_no_earlier_date(self):
        at = 1_800_000_000
        self.assertEqual(T.addedat_original({}, [], at, [at - 30], 1_790_000_000, "added", renamed=True), (None, None))

    def test_rename_with_no_import_history_uses_the_fallback(self):
        at = 1_800_000_000
        self.assertEqual(T.addedat_original({}, [], at, [], 1_790_000_000, "added", renamed=True)[0], 1_790_000_000)

    def test_upgrade_of_a_bulk_added_title_keeps_the_fallback(self):
        # the live dry run: Radarr has only the upgrade's own import for a library added in bulk
        at = 1_800_000_000
        self.assertEqual(T.addedat_original({}, [], at, [at - 30], 1_790_000_000, "added")[0], 1_790_000_000)


if __name__ == "__main__":
    unittest.main()
