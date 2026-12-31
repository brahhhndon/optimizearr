"""Leaving Soon: titles the owner's rules pick go into a Plex collection for a grace period; after it, plan offers to
unmonitor them and apply writes it. Nothing is ever deleted. A fake Plex (real HTTP on 127.0.0.1, with the collection
endpoints python-plexapi uses) next to MemArr; Tautulli and Seerr are fed as data. Offline.
Run: python3 -m unittest discover -s tests -v"""
import ast, contextlib, copy, datetime, glob, http.server, io, json, os, re, shutil, sys, tempfile, time, types, unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402

TOKEN = "plex-test-token-1a2b3c4d5e6f"
DAY = 86400
NOW = int(time.time())
MID = "abc123machine"


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class FakePlex:
    """sections, movies/shows with lastViewedAt, and regular collections: list (type=18), children, create (POST
    /library/collections), add (PUT .../items?uri=), remove (DELETE .../items/<rk>). Anything else is a 404 and
    is recorded, so a test can tell no other write was made."""

    def __init__(self):
        self.sections = [{"key": "1", "type": "movie", "title": "Movies", "Location": [{"path": "/media/movies"}]},
                         {"key": "2", "type": "show", "title": "TV Shows", "Location": [{"path": "/media/tv"}]},
                         {"key": "3", "type": "movie", "title": "Other", "Location": [{"path": "/media/other"}]}]
        self.items = {}
        self.collections = {}          # rk -> {"title", "section", "smart", "members": [rk]}
        self.writes, self.unknown = [], []
        self.sessions = []             # what is playing now (Plex answers {"size": 0} with no list when nothing is)
        self._next = 900

    def movie(self, rk, title, tmdb, last=None, added=None, section="1"):
        self.items[str(rk)] = {"ratingKey": str(rk), "title": title, "Guid": [{"id": f"tmdb://{tmdb}"}],
                               "lastViewedAt": last, "addedAt": added or NOW - 1000 * DAY, "_s": section, "_t": 1}

    def show(self, rk, title, tvdb, last=None, section="2"):
        self.items[str(rk)] = {"ratingKey": str(rk), "title": title, "Guid": [{"id": f"tvdb://{tvdb}"}],
                               "lastViewedAt": last, "addedAt": NOW - 1000 * DAY, "_s": section, "_t": 2}

    def members(self, title="Leaving Soon", section="1"):
        c = [c for c in self.collections.values() if c["title"] == title and c["section"] == section]
        return set(c[0]["members"]) if c else set()

    def handle(self, method, path, q, token):
        if token != TOKEN:
            return 401, {}
        parts = path.strip("/").split("/")
        if method == "GET" and path == "/":
            return 200, {"MediaContainer": {"machineIdentifier": MID}}
        if method == "GET" and path == "/status/sessions":
            return 200, {"MediaContainer": dict({"size": len(self.sessions)},
                                                **({"Metadata": self.sessions} if self.sessions else {}))}
        if method == "GET" and path == "/library/sections":
            return 200, {"MediaContainer": {"Directory": self.sections}}
        if method == "GET" and len(parts) == 4 and parts[:2] == ["library", "sections"] and parts[3] == "all":
            t = int(q.get("type", 1))
            if t == 18:
                rows = [{"ratingKey": rk, "title": c["title"], "smart": "1" if c["smart"] else "0", "type": "collection"}
                        for rk, c in self.collections.items() if c["section"] == parts[2]]
                return 200, {"MediaContainer": {"Metadata": rows}}
            rows = [{k: v for k, v in m.items() if not k.startswith("_") and v is not None}
                    for m in self.items.values() if m["_s"] == parts[2] and m["_t"] == t]
            return 200, {"MediaContainer": {"totalSize": len(rows), "Metadata": rows}}
        if method == "GET" and len(parts) == 4 and parts[:2] == ["library", "collections"] and parts[3] == "children":
            c = self.collections.get(parts[2])
            if c is None:
                return 404, {}
            rows = [{"ratingKey": rk} for rk in c["members"]]
            return 200, {"MediaContainer": {"totalSize": len(rows), "Metadata": rows}}
        if method == "GET" and len(parts) == 3 and parts[:2] == ["library", "metadata"] and parts[2] in self.items:
            m = self.items[parts[2]]            # one item (Leaving Soon's delete reads its last play again)
            return 200, {"MediaContainer": {"Metadata": [{k: v for k, v in m.items() if not k.startswith("_")
                                                          and v is not None}]}}
        uri_rk = str(q.get("uri", "")).rsplit("/", 1)[-1]
        if method == "POST" and path == "/library/collections":
            self.writes.append((method, path, dict(q)))
            assert q["uri"].startswith(f"server://{MID}/com.plexapp.plugins.library/library/metadata/"), q
            assert q["smart"] == "0"
            self._next += 1
            rk = str(self._next)
            self.collections[rk] = {"title": q["title"], "section": q["sectionId"], "smart": False, "members": [uri_rk]}
            return 200, {"MediaContainer": {"Metadata": [{"ratingKey": rk}]}}
        if method == "PUT" and len(parts) == 4 and parts[:2] == ["library", "collections"] and parts[3] == "items":
            self.writes.append((method, path, dict(q)))
            c = self.collections[parts[2]]
            if uri_rk not in c["members"]:
                c["members"].append(uri_rk)
            return 200, {}
        if method == "DELETE" and len(parts) == 5 and parts[:2] == ["library", "collections"] and parts[3] == "items":
            self.writes.append((method, path, dict(q)))
            c = self.collections[parts[2]]
            c["members"] = [x for x in c["members"] if x != parts[4]]
            return 200, {}
        self.unknown.append((method, path))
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

            do_GET = do_PUT = do_POST = do_DELETE = _do

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        _testenv.serve(self.httpd)

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def movie(i, title, tmdb, added_days, monitored=True, has_file=True, profile=1):
    return {"id": i, "title": title, "year": 2000 + i, "tmdbId": tmdb, "monitored": monitored, "hasFile": has_file,
            "added": iso(NOW - added_days * DAY), "qualityProfileId": profile}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.plex = FakePlex()
        self.srv = FakePlexServer(self.plex)
        with open(os.path.join(HERE, "fixtures", "instances.test.json")) as fh:
            cfg = json.load(fh)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg["plex"] = {"url": self.srv.url, "sections": ["Movies", "TV Shows"]}
        cfg["seerr"] = {"url": "http://seerr.invalid:5055", "api_key_env": "SEERR_API_KEY"}
        cfg["leaving_soon"] = {"enabled": True, "grace_days": 14, "warn_days": 3, "libraries": {
            "radarr": {"section": "Movies", "watched_more_than_days": 365, "never_played_added_more_than_days": 180,
                       "min_age_days": 90, "exclude_played_within_days": 60, "not_requested_within_days": 90,
                       "keep_requested_by": ["Alice"]},
            "sonarr": {"section": "TV Shows", "watched_more_than_days": 365}}}
        self.cfg = cfg
        self.overlay = os.path.join(self.tmp, "overlay.json")
        I.wjson(self.overlay, {"schema": 1, "instances": {"radarr": {"variants": {
            "Keep": [{"title": "Foxtrot", "year": 2006, "tmdbId": 106}]}}}})
        self.write_cfg()
        env = mock.patch.dict(os.environ, {"PLEX_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        profiles = [{"id": 1, "name": "1080p", "formatItems": []}, {"id": 2, "name": "1080p" + T.SEP + "Keep",
                                                                    "formatItems": []}]
        self.radarr = T.MemArr("radarr", profiles=profiles, items=[
            movie(1, "Alpha", 101, 900),                     # last played 800 d ago: watched rule
            movie(2, "Bravo", 102, 400),                     # never played, added 400 d ago: never-played rule
            movie(3, "Charlie", 103, 900),                   # played 10 d ago (Plex): excluded
            movie(4, "Delta", 104, 900),                     # requested in Seerr 5 d ago: excluded
            movie(5, "Echo", 105, 900),                      # requested by Alice long ago: kept
            movie(6, "Foxtrot", 106, 900),                   # in the overlay Keep list: kept
            movie(7, "Golf", 107, 30),                       # added 30 d ago: under min_age_days
            movie(8, "Hotel", 108, 900, monitored=False),    # not monitored
            movie(9, "India", 109, 900),                     # not in Plex
            movie(10, "Juliet", 110, 900, profile=2)],       # in a Keep profile
            files=[{"id": 100 + i, "movieId": i, "size": 5e9, "path": f"/m/{i}.mkv"} for i in range(1, 11)])
        self.sonarr = T.MemArr("sonarr", profiles=profiles, items=[
            {"id": 1, "title": "Show One", "year": 2001, "tvdbId": 501, "monitored": True, "added": iso(NOW - 900 * DAY),
             "qualityProfileId": 1, "statistics": {"episodeFileCount": 3}}])
        for i, (rk, last) in enumerate([(11, NOW - 800 * DAY), (12, None), (13, NOW - 10 * DAY), (14, None),
                                        (15, None), (16, None), (17, None), (18, None), (20, None)], start=1):
            tmdb = 100 + (i if rk != 20 else 10)
            self.plex.movie(rk, f"m{rk}", tmdb, last)
        self.plex.show(51, "Show One", 501, NOW - 400 * DAY)
        self.watch = {}
        self.seerr = {("movie", 104): {"last": NOW - 5 * DAY, "by": {"bob"}},
                      ("movie", 105): {"last": NOW - 400 * DAY, "by": {"alice"}}}

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def later(self, secs=2):
        """the tool's clock moves on: the next run is a later one than the last, with no wait"""
        self.ahead = ahead = getattr(self, "ahead", 0) + secs
        real, now = time.time, T.now
        clock = types.SimpleNamespace(**dict(vars(time), time=lambda: real() + ahead))
        first = getattr(self, "_now", None) or now
        self._now = first
        for k, v in (("time", clock), ("now", lambda: first() + datetime.timedelta(seconds=ahead))):
            p = mock.patch.object(T, k, v)
            p.start()
            self.addCleanup(p.stop)

    def write_cfg(self):
        self.cpath = os.path.join(self.tmp, "instances.json")
        I.wjson(self.cpath, self.cfg)

    def model(self):
        return T.Model(config_path=self.cpath, overlay_path=self.overlay)

    def clients(self):
        return {"radarr": (self.radarr, "radarr", "5.0.0"), "sonarr": (self.sonarr, "sonarr", "4.0.0")}

    def run_ls(self, **kw):
        args = dict({"only": None, "apply": False, "show": 0, "undo": None}, **kw)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: {
                n: v for n, v in self.clients().items() if not only or n in only}), \
                mock.patch.object(T, "_leaving_soon_inputs", lambda *a: (self.watch, self.seerr)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = T.cmd_leaving_soon(self.model(), type("A", (), args)())
            except T.Abort as e:
                return 2, out.getvalue() + str(e)
        return rc, out.getvalue() + err.getvalue()

    def state(self):
        with open(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)) as fh:
            return json.load(fh)

    def report(self):
        with open(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_REPORT)) as fh:
            return json.load(fh)

    def no_arr_writes(self):
        self.assertEqual(self.radarr.writes, [])
        self.assertEqual(self.sonarr.writes, [])


class Rules(Base):
    def test_dry_run_picks_by_rules_and_writes_nothing(self):
        rc, out = self.run_ls()
        self.assertEqual(rc, 0, out)
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        added = {x["title"]: x["reason"] for x in rep["radarr"]["added"]}
        self.assertEqual(set(added), {"Alpha", "Bravo"}, out)
        self.assertIn("last played 800 d ago", added["Alpha"])
        self.assertIn("added 400 d ago", added["Bravo"])
        self.assertEqual({x["title"] for x in rep["sonarr"]["added"]}, {"Show One"})
        skipped = rep["radarr"]["skipped"]
        for why in ("in Keep", "not monitored", "not in the media server's library", "played N d ago",
                    "requested by someone whose requests stay", "requested in Seerr N d ago", "added N d ago (min_age_days N)"):
            self.assertIn(why, skipped, skipped)
        self.assertEqual(skipped["in Keep"], 2)                     # the overlay list and the Keep profile
        self.assertEqual(self.plex.writes, [])
        self.assertFalse(os.path.exists(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)))
        self.assertIn("dry run", out)
        self.no_arr_writes()

    def test_tautulli_play_excludes_and_counts_as_last_play(self):
        self.watch = {T._watch_key("movie", "Bravo", 2002): {"last": NOW - 20 * DAY, "plays": 1}}
        self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual({x["title"] for x in rep["radarr"]["added"]}, {"Alpha"})

    def test_off_by_default_does_nothing(self):
        self.cfg["leaving_soon"]["enabled"] = False
        self.write_cfg()
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0)
        self.assertIn("leaving_soon is off", out)
        self.assertEqual(self.plex.writes, [])

    def test_section_must_be_listed_in_plex_sections(self):
        self.cfg["plex"]["sections"] = ["TV Shows"]
        self.write_cfg()
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 2)
        self.assertIn("plex.sections", out)
        self.assertEqual(self.plex.writes, [])

    def test_validation(self):
        bad = [({"enabled": "yes"}, "enabled must be true or false"),
               ({"enabled": True, "libraries": {"radarr-4k": {"section": "Movies", "watched_more_than_days": 9}}},
                "protected"),
               ({"libraries": {"radarr": {"section": "Movies"}}}, "needs a rule"),
               ({"libraries": {"radarr": {"section": "Movies", "watched_more_than_days": -1}}}, "above 0"),
               ({"libraries": {"radarr": {"section": "Movies", "watched_more_than_days": 9, "max_per_run": 0}}},
                "max_per_run"),
               ({"enabled": True, "libraries": {"nope": {"section": "Movies", "watched_more_than_days": 9}}},
                "not in the config"),
               ({"grace": 3}, "unknown leaving_soon key")]
        for block, msg in bad:
            self.cfg["leaving_soon"] = block
            self.write_cfg()
            with self.assertRaises(T.Abort) as cm:
                self.model()
            self.assertIn(msg, str(cm.exception))
        # while it is off, a library that isn't an instance or is protected is only skipped (the example names
        # both radarr and sonarr; deleting the one you don't have must not stop every command)
        for libs in ({"nope": {"section": "Movies", "watched_more_than_days": 9}},
                     {"radarr-4k": {"section": "Movies", "watched_more_than_days": 9}}):
            self.cfg["leaving_soon"] = {"enabled": False, "libraries": libs}
            self.write_cfg()
            self.assertEqual(T.leaving_soon_conf(self.model())["libraries"], {})
        self.cfg.pop("plex")
        self.cfg["leaving_soon"] = {"enabled": True, "libraries": {"sonarr": {"section": "TV Shows",
                                                                             "watched_more_than_days": 9}}}
        self.write_cfg()
        with self.assertRaises(T.Abort) as cm:
            self.model()
        self.assertIn("needs the plex block", str(cm.exception))


class PreviewWhileOff(Base):
    """1.2.0: while Leaving Soon is off, a run without --apply shows who would enter. It is no run: nothing is written
    but its report, and nothing may act on that report"""
    def setUp(self):
        super().setUp()
        self.cfg["leaving_soon"]["enabled"] = False
        self.write_cfg()

    def files(self):
        return sorted(os.path.relpath(os.path.join(d, f), self.cfg["state_dir"])
                      for d, _, fs in os.walk(self.cfg["state_dir"]) for f in fs)

    def page(self, **kw):
        """what the page gets, from the service's own reading of the state folder"""
        svc = mock.MagicMock()
        svc.cfg, svc.state_dir, svc.jobs, svc.next = self.cfg, self.cfg["state_dir"], {}, {}
        svc.clock = S.datetime.datetime.now
        svc.cli_line = lambda a: "arrtool.py " + " ".join(a)
        svc.pending_edits.return_value, svc.auth_on.return_value = [], True
        svc.job_spec.return_value = {"enabled": False}
        return dict(S.Service.leaving_soon_page(svc), **kw)

    def test_lists_who_would_enter_and_writes_only_its_report(self):
        before = self.files()
        rc, out = self.run_ls()
        self.assertEqual(rc, 0, out)
        self.assertEqual(set(self.files()) - set(before), {T.LEAVING_SOON_REPORT})
        rep = self.report()
        self.assertEqual((rep["enabled"], rep["preview"], rep["mode"], rep["error"]), (False, True, "dry run", None))
        libs = {x["instance"]: x for x in rep["libraries"]}
        self.assertEqual({x["title"] for x in libs["radarr"]["added"]}, {"Alpha", "Bravo"})
        self.assertIn("last played 800 d ago", {x["title"]: x["reason"] for x in libs["radarr"]["added"]}["Alpha"])
        for lb in libs.values():
            self.assertFalse({"in", "past_grace", "due", "removed"} & set(lb))
            for x in lb["added"]:
                self.assertFalse({"key", "deadline"} & set(x))           # nothing entered: no date, nothing for Keep
        self.assertEqual((self.plex.writes, self.plex.unknown), ([], []))
        self.no_arr_writes()
        self.assertIn("2 would enter", out)
        self.assertIn("Nothing was changed", out)
        self.assertNotIn("deadline", out)
        self.assertNotIn("--apply", out)

    def test_on_again_is_no_preview(self):
        self.cfg["leaving_soon"]["enabled"] = True
        self.write_cfg()
        self.run_ls()
        self.assertIs(self.report()["preview"], False)
        self.assertIn("deadline", self.report()["libraries"][0]["added"][0])

    def test_why_not_works_while_off_and_writes_nothing(self):
        before = self.files()
        rc, out = self.run_ls(title="Charlie")
        self.assertEqual(rc, 0, out)
        self.assertIn("LEAVING SOON TITLE: 1 title", out)
        self.assertEqual(self.files(), before)

    def test_apply_refuses_and_leaves_the_preview(self):
        self.run_ls()
        was = self.report()
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0)
        self.assertIn("leaving_soon is off", out)
        self.assertEqual(self.report(), was)
        self.assertEqual(self.plex.writes, [])
        self.assertFalse(os.path.exists(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)))
        os.remove(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_REPORT))        # with no preview: as before 1.2.0
        self.run_ls(apply=True)
        self.assertEqual((self.report()["preview"], self.report()["error"]), (False, "leaving_soon is off"))

    def test_nothing_acts_on_a_preview(self):
        """a title past its days from when it was on, and a preview's report: no unmonitor, no delete, no Keep"""
        self.cfg["leaving_soon"]["delete"] = {"enabled": True}
        self.write_cfg()
        m = self.model()
        T.write_ls_state(m, {"radarr": {"synced_at": NOW, "section": "1", "held": {}, "entries": {"tmdb:101": {
            "title": "Alpha", "year": 2001, "id": 1, "rk": "11", "status": "in", "entered": NOW - 40 * DAY,
            "deadline": NOW - 20 * DAY}}}})
        self.run_ls()
        self.assertTrue(self.report()["preview"])
        self.assertEqual(T.leaving_soon_unmonitor(m, "radarr", "radarr", {"items": self.radarr.items}, NOW), ([], []))
        with self.assertRaisesRegex(T.Abort, "Leaving Soon is off"):
            T.cmd_ls_delete(m, type("A", (), {"sel": ["radarr:tmdb:101"], "preview": False, "understood": True})())
        svc = mock.MagicMock()
        svc.cfg = self.cfg
        with self.assertRaisesRegex(ValueError, "Leaving Soon is off"):
            S.Service.ls_delete_args(svc, "delete", ["radarr:tmdb:101"])
        jp = os.path.join(self.tmp, "actions.jsonl")
        for item, key in ((1, "tmdb:101"), (2, "tmdb:102")):       # one from before, one only the preview lists
            with self.assertRaisesRegex(T.Abort, "preview"):
                T.ls_keep(m, "radarr", item, key, "A title", jp)
        self.cfg["leaving_soon"]["enabled"] = True                 # on, but not synced yet: still only a preview
        self.write_cfg()
        with self.assertRaisesRegex(T.Abort, "preview"):
            T.ls_keep(self.model(), "radarr", 2, "tmdb:102", "Bravo", jp)
        self.assertFalse(os.path.exists(jp))
        self.assertEqual(self.plex.writes, [])
        self.no_arr_writes()

    def test_page_shows_it_with_nothing_to_press(self):
        self.run_ls()
        d = self.page()
        self.assertIsNone(d["last_run"])
        h = S.render_leaving_soon(d, {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}, ov={"radarr": ["Keep"]})
        sec = h.split("id=ls-preview", 1)[1].split("</section>", 1)[0]
        self.assertIn("This is a preview", sec)
        self.assertIn("Alpha", sec)
        self.assertIn("2 years ago", sec)                          # why: last played 800 days ago
        # 1.3.0 (M1-4): its one button makes the preview again; it sends no field, so no title and nothing to change
        again = "<form class=inline method=post action='/leaving-soon/preview'><button class='small'>Preview again</button></form>"
        self.assertEqual(sec.count(again), 1)
        for bad in ("<form", "<input", "<button", "deadline", "Keep this copy</button"):
            self.assertNotIn(bad, sec.replace(again, ""))
        self.assertNotIn("<h2>Last run</h2>", h)
        self.assertNotIn("ls-keep", h)
        self.cfg["leaving_soon"]["enabled"] = True                 # on: a preview is neither a run nor shown
        d = self.page()
        self.assertEqual((d["last_run"], d["preview"]), (None, None))
        self.assertNotIn("id=ls-preview", S.render_leaving_soon(d))

    def test_page_before_the_first_preview_names_the_command(self):
        h = S.render_leaving_soon(self.page())
        self.assertIn("arrtool.py leaving-soon<", h.split("id=ls-preview", 1)[1])
        for d in (self.page(libraries=[]), self.page(needs_server="Leaving Soon needs a media server.")):
            self.assertNotIn("id=ls-preview", S.render_leaving_soon(d))        # it would have nothing to show

    def test_says_what_is_missing(self):
        libs = self.cfg["leaving_soon"]["libraries"]
        plex = self.cfg.pop("plex")
        for change, said in ((lambda: None, "no media server is set up"),
                             (lambda: self.cfg.update(plex=plex, leaving_soon=dict(self.cfg["leaving_soon"], libraries={})),
                              "no library has Leaving Soon rules"),
                             (lambda: (self.cfg.update(leaving_soon=dict(self.cfg["leaving_soon"], libraries=libs)),
                                       self.cfg.pop("seerr", None)), "Seerr isn't set up")):
            change()
            self.write_cfg()
            rc, out = self.run_ls()
            self.assertEqual(rc, 0, out)
            self.assertIn(said, out)
            self.assertIn(said, self.report()["error"])
            self.assertTrue(self.report()["preview"])

    def test_a_library_that_does_not_answer_stops_it(self):
        self.clients = lambda: {"sonarr": (self.sonarr, "sonarr", "4.0.0")}
        rc, out = self.run_ls()
        self.assertEqual(rc, 1)
        d = self.page()
        self.assertIn("The preview stopped", S.render_leaving_soon(d))


class UnclearAdds(Base):
    """1.1.8: a write Plex made and a proxy answered with 504"""
    def unclear(self, *methods):
        """answer 504 to these methods, after doing them"""
        real = self.plex.handle

        def handle(method, path, q, token):
            code, body = real(method, path, q, token)
            return (504, {}) if method in methods else (code, body)
        self.plex.handle = handle
        return lambda: setattr(self.plex, "handle", real)

    def more_libraries(self, names):
        """more Radarr libraries in the same Plex section, each with one title that matches the rules"""
        libs, more = self.cfg["leaving_soon"]["libraries"], {}
        for i, n in enumerate(names):
            self.cfg["instances"].setdefault(n, dict(self.cfg["instances"]["radarr-disney"], url=f"http://{n}:7878"))
            libs[n] = dict(libs["radarr"])
            arr = T.MemArr("radarr", profiles=self.radarr.profiles, items=[movie(1, f"Kilo {i}", 111 + i, 900)],
                           files=[{"id": 1, "movieId": 1, "size": 5e9, "path": f"/m/k{i}.mkv"}])
            self.plex.movie(21 + i, f"m{21 + i}", 111 + i, NOW - 800 * DAY)
            more[n] = (arr, "radarr", "5.0.0")
        self.write_cfg()
        real = self.clients
        self.clients = lambda: dict(real(), **more)

    def one_collection(self, more, members):
        self.more_libraries(more)
        back = self.unclear("POST")
        rc, out = self.run_ls(apply=True, only=["radarr", *more])
        self.assertEqual(rc, 1, out)
        self.assertEqual([w[0] for w in self.plex.writes], ["POST"], out)
        self.assertEqual(out.count("1 title(s) not sent: making the collection had no clear answer"), 1 + len(more), out)
        back()
        rc, out = self.run_ls(apply=True, only=["radarr", *more])
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.plex.collections), 1)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), members)

    def test_two_libraries_in_one_section_make_one_collection(self):
        self.one_collection(["radarr-disney"], {"11", "12", "21"})

    def test_three_libraries_in_one_section_make_one_collection(self):
        self.one_collection(["radarr-disney", "radarr-extra"], {"11", "12", "21", "22"})

    def test_an_unclear_add_that_no_longer_matches_is_taken_out(self):
        self.plex.items["12"]["lastViewedAt"] = NOW - DAY
        self.run_ls(apply=True, only=["radarr"])                     # Alpha
        self.plex.items["12"]["lastViewedAt"] = None
        self.later()
        back = self.unclear("PUT")
        self.run_ls(apply=True, only=["radarr"])                     # Bravo: added, and answered 504
        back()
        self.assertEqual(self.plex.members(), {"11", "12"})
        self.plex.items["12"]["lastViewedAt"] = NOW - DAY            # played before the next run
        self.plex.collections[next(iter(self.plex.collections))]["members"].append("13")       # and the owner's own
        rc, out = self.run_ls()
        self.assertIn("would REMOVE  Bravo", out)
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members(), {"11", "13"}, out)
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:102"]["status"], "removed")
        self.no_arr_writes()

    def back_again(self):
        """Bravo was in, was played, left, matches again, and its new add was done but answered 504"""
        played = self.plex.items["12"]
        self.run_ls(apply=True, only=["radarr"])
        for at in (NOW - DAY, None):
            self.later()
            played["lastViewedAt"] = at
            back = self.unclear("PUT") if at is None else None
            self.run_ls(apply=True, only=["radarr"])
            self.assertEqual(self.plex.members(), {"11", "12"} if at is None else {"11"})
        back()
        return played

    def test_an_unclear_add_of_a_title_that_left_before(self):
        self.back_again()
        rc, out = self.run_ls(apply=True, only=["radarr"])           # it still matches: this tool's, never the owner's
        self.assertEqual(rc, 0, out)
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:102"]
        self.assertEqual(e["status"], "in", out)
        self.assertGreater(e["deadline"], e["entered"])

    def test_an_unclear_add_of_a_title_that_left_before_is_taken_out(self):
        self.back_again()["lastViewedAt"] = NOW - DAY
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members(), {"11"}, out)


class TwoLibraries(Base):
    """1.3.0 (F13-3): an HD and a 4K Radarr on one Plex library. The second one's title was called the owner's"""

    def setUp(self):
        super().setUp()
        libs = self.cfg["leaving_soon"]["libraries"]
        libs["radarr"] = {"section": "Movies", "watched_more_than_days": 365}
        self.cfg["leaving_soon"]["libraries"] = {"radarr": libs["radarr"], "radarr-disney": dict(libs["radarr"])}
        self.write_cfg()
        self.second = T.MemArr("radarr", profiles=self.radarr.profiles, items=[movie(1, "Alpha", 101, 400)],
                               files=[{"id": 101, "movieId": 1, "size": 5e9, "path": "/uhd/1.mkv"}])

    def clients(self):
        return dict(super().clients(), **{"radarr-disney": (self.second, "radarr", "5.0.0")})

    def entry(self, n):
        return (self.state()["instances"][n]["entries"].get("tmdb:101") or {}).get("status")

    def test_each_has_its_own_entry_and_the_last_one_takes_it_out(self):
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, self.entry("radarr"), self.entry("radarr-disney")), (0, "in", "in"), out)
        adds = [w for w in self.plex.writes if "11" in str(w)]
        self.assertEqual(len(adds), 1, adds)                                                # one write for one item
        self.assertEqual([x["owner"] for x in self.report()["libraries"] if x.get("owner")], [])
        self.radarr.items[0]["monitored"] = False                                           # it leaves the first library's list
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, self.entry("radarr"), self.entry("radarr-disney")), (0, "removed", "in"), out)
        self.assertIn("11", self.plex.members("Leaving Soon", "1"))
        self.assertIn("1 title left Leaving Soon here and stays in the collection: another library in Leaving Soon has it", out)
        self.second.items[0]["monitored"] = False
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, self.entry("radarr-disney")), (0, "removed"), out)
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))

    def test_both_leave_in_one_run(self):
        self.run_ls(apply=True)
        self.radarr.items[0]["monitored"] = self.second.items[0]["monitored"] = False
        self.run_ls(apply=True)
        self.assertEqual((self.entry("radarr"), self.entry("radarr-disney")), ("removed", "removed"))
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))

    def test_a_run_for_one_library_knows_the_others_and_an_old_owner_entry_ends(self):
        self.run_ls(apply=True, only=["radarr"])
        st = self.state()
        st["instances"]["radarr-disney"] = {"synced_at": NOW - DAY, "held": {}, "section": "1", "entries": {
            "tmdb:101": {"title": "Alpha", "id": 1, "rk": "11", "status": "owner", "seen": NOW - DAY}}}
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        rc, out = self.run_ls(apply=True, only=["radarr-disney"])
        self.assertEqual((rc, self.entry("radarr-disney")), (0, "in"), out)

    def test_the_owners_own_title_stays_the_owners_for_both(self):
        self.plex.collections["890"] = {"title": "Leaving Soon", "section": "1", "smart": False, "members": ["11"]}
        self.run_ls(apply=True)
        self.assertEqual((self.entry("radarr"), self.entry("radarr-disney")), ("owner", "owner"))
        self.radarr.items[0]["monitored"] = self.second.items[0]["monitored"] = False
        self.run_ls(apply=True)
        self.assertIn("11", self.plex.members("Leaving Soon", "1"))

    def test_a_title_taken_out_by_hand_is_held_for_both(self):
        self.run_ls(apply=True)
        next(iter(self.plex.collections.values()))["members"].remove("11")
        self.run_ls(apply=True)
        for n in ("radarr", "radarr-disney"):
            self.assertIn("tmdb:101", self.state()["instances"][n]["held"], n)
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))


class Sync(Base):
    def test_apply_creates_the_collection_and_records_entry(self):
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        self.assertEqual(self.plex.members("Leaving Soon", "2"), {"51"})
        methods = [w[0] for w in self.plex.writes]
        self.assertEqual(methods.count("POST"), 2)                    # one collection per section
        self.assertNotIn("DELETE", methods)
        self.assertEqual(self.plex.unknown, [])
        st = self.state()["instances"]["radarr"]
        e = st["entries"]["tmdb:101"]
        self.assertEqual(e["status"], "in")
        self.assertAlmostEqual(e["deadline"] - e["entered"], 14 * DAY, delta=1)
        self.assertTrue(st["synced_at"])
        self.assertIn("LEAVING SOON NEW:", out)
        self.assertEqual(len(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "leaving-soon-*.jsonl"))), 1)
        self.no_arr_writes()
        # a second run changes nothing in Plex
        n = len(self.plex.writes)
        rc, out = self.run_ls(apply=True)
        self.assertEqual(len(self.plex.writes), n, out)
        self.assertNotIn("LEAVING SOON NEW:", out)

    def test_an_odd_answer_changes_nothing(self):
        """an empty or odd answer took every title out of the collection, and the next good run gave each a new deadline"""
        self.assertEqual(self.run_ls(apply=True)[0], 0)
        was, n, get = self.state()["instances"], len(self.plex.writes), self.radarr.get
        for path in ("/movie", "/qualityprofile"):
            for bad in (None, {}, "", {"message": "x"}, [None]):
                with mock.patch.object(self.radarr, "get", lambda p, *a, path=path, bad=bad, **k: bad if p == path else get(p, *a, **k)):
                    rc, out = self.run_ls(apply=True)
                self.assertEqual(rc, 1, (path, bad, out))
                self.assertIn("stopped, nothing changed", out)
                self.assertEqual((self.state()["instances"], len(self.plex.writes)), (was, n), (path, bad))
        with mock.patch.object(self.radarr, "get", lambda p, *a, **k: [] if p == "/movie" else get(p, *a, **k)):
            rc, out = self.run_ls(apply=True)                     # a library that really is empty
        self.assertEqual((rc, self.plex.members("Leaving Soon", "1")), (0, set()), out)

    def test_max_per_run(self):
        self.cfg["leaving_soon"]["libraries"]["radarr"]["max_per_run"] = 1
        self.write_cfg()
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11"})      # oldest activity first
        self.assertIn("1 more match", out)
        self.assertNotIn("sonarr", self.state()["instances"])               # --only: only its instance
        self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})

    def test_watched_or_requested_since_leaves_the_collection(self):
        self.run_ls(apply=True)
        self.plex.items["11"]["lastViewedAt"] = NOW - DAY               # watched again
        self.seerr[("movie", 102)] = {"last": NOW - DAY, "by": {"bob"}}  # requested again
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), set())
        self.assertIn("11", self.plex.items)                            # only the membership is gone
        st = self.state()["instances"]["radarr"]["entries"]
        self.assertEqual(st["tmdb:101"]["status"], "removed")
        self.assertIn("played", st["tmdb:101"]["left_why"])
        self.assertIn("requested", st["tmdb:102"]["left_why"])

    def test_a_play_or_a_request_takes_it_out_whatever_the_rules_look_at(self):
        """1.3.0 (F13-2): a tag schedule doesn't look at plays, and none of the form's own rules at requests"""
        self.cfg["leaving_soon"]["libraries"]["radarr"] = {"section": "Movies", "tag_schedules": {"7d": 7},
                                                           "never_played_added_more_than_days": 180}
        self.write_cfg()
        tagged = mock.patch.object(T, "ls_tag_schedule", lambda it, lib, extra: ("7d", 7.0) if it.get("tmdbId") == 101 else None)
        tagged.start()
        self.addCleanup(tagged.stop)
        self.run_ls(apply=True)
        self.assertLessEqual({"11", "12", "14"}, self.plex.members("Leaving Soon", "1"))
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:104"]["status"], "in")    # asked for before that
        self.plex.items["13"]["lastViewedAt"] = NOW - 900 * DAY          # so that Plex's history still goes back far enough
        self.plex.items["11"]["lastViewedAt"] = int(time.time()) + 5
        self.seerr[("movie", 102)] = {"last": int(time.time()) + 5, "by": {"bob"}}
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        inst = self.state()["instances"]["radarr"]
        self.assertEqual([inst["entries"][k]["left_why"] for k in ("tmdb:101", "tmdb:102")],
                         ["played since it entered Leaving Soon", "requested in Seerr since it entered Leaving Soon"])
        self.assertIn("14", self.plex.members("Leaving Soon", "1"))
        self.run_ls(apply=True)                                         # held, so it isn't put straight back with new days
        self.assertFalse({"11", "12"} & self.plex.members("Leaving Soon", "1"))

    def test_seerr_is_read_only_when_it_is_set_up(self):
        lib = self.cfg["leaving_soon"]["libraries"]["radarr"]
        for k in ("not_requested_within_days", "keep_requested_by"):
            lib.pop(k)
        for block, want in ((self.cfg["seerr"], 1), (None, 0)):
            self.cfg.pop("seerr", None)
            if block:
                self.cfg["seerr"] = block
            self.write_cfg()
            m = self.model()
            with mock.patch.dict(os.environ, {"SEERR_API_KEY": "k" * 20}), \
                    mock.patch.object(T, "ls_seerr_index", return_value={}) as read:
                _w, seerr = T._leaving_soon_inputs(m, T.leaving_soon_conf(m), ["radarr"], NOW)
            self.assertEqual((read.call_count, seerr is None), (want, not want))

    def test_owner_items_are_never_touched_and_hand_removal_is_held(self):
        self.run_ls(apply=True)
        col = next(rk for rk, c in self.plex.collections.items() if c["section"] == "1")
        self.plex.collections[col]["members"].append("13")              # the owner added Charlie by hand
        self.plex.collections[col]["members"].remove("12")              # and took Bravo out
        rc, out = self.run_ls(apply=True)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "13"}, out)
        st = self.state()["instances"]["radarr"]
        self.assertEqual(st["entries"]["tmdb:102"]["status"], "removed")
        self.assertIn("tmdb:102", st["held"])
        self.run_ls(apply=True)
        self.assertNotIn("12", self.plex.members("Leaving Soon", "1"))   # not added back

    def test_monitored_again_starts_new_days(self):
        """1.2.11 (soon-5): Leaving Soon unmonitored it, somebody monitored it again before the next run"""
        self.run_ls(apply=True)
        st = self.state()
        for k in ("tmdb:101", "tmdb:102"):
            st["instances"]["radarr"]["entries"][k].update(entered=NOW - 15 * DAY, deadline=NOW - DAY, warned=True)
        st["instances"]["radarr"]["entries"]["tmdb:101"]["unmonitored_at"] = NOW - DAY
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        rc, out = self.run_ls(apply=True)
        got = self.state()["instances"]["radarr"]["entries"]
        self.assertEqual((rc, got["tmdb:101"]["status"], "unmonitored_at" in got["tmdb:101"]), (0, "in", False), out)
        self.assertGreater(got["tmdb:101"]["deadline"], NOW + 13 * DAY)
        self.assertEqual(got["tmdb:102"]["deadline"], NOW - DAY)                    # the other one keeps its date
        self.run_ls(apply=True)
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:101"]["deadline"], got["tmdb:101"]["deadline"])

    def test_monitored_again_never_brings_the_date_forward(self):
        self.run_ls(apply=True)
        st = self.state()
        st["instances"]["radarr"]["entries"]["tmdb:101"].update(deadline=NOW + 90 * DAY, unmonitored_at=NOW - DAY)
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        self.run_ls(apply=True)
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:101"]
        self.assertEqual((e["deadline"], "unmonitored_at" in e), (NOW + 90 * DAY, False))

    def test_a_hold_survives_a_clock_that_ran_ahead(self):
        """1.2.11 (W3-3)"""
        self.run_ls(apply=True)
        col = next(rk for rk, c in self.plex.collections.items() if c["section"] == "1")
        self.plex.collections[col]["members"].remove("12")
        self.run_ls(apply=True)
        held = lambda: self.state()["instances"]["radarr"]["held"].get("tmdb:102")          # noqa: E731
        write = lambda at: T.write_ls_state(self.model(), {"radarr": self.state()["instances"]["radarr"]}, at)   # noqa: E731
        write(NOW + 365 * DAY)                                                              # one run, a year ahead
        self.assertTrue(T.ls_hold_over(held(), NOW + 365 * DAY))
        self.run_ls(apply=True)
        self.assertNotIn("12", self.plex.members("Leaving Soon", "1"))
        self.assertNotIn("over", held())                                                    # the clock is right again
        write(NOW + 31 * DAY)                                                               # its 30 days are really over
        self.assertEqual(T.ls_delete_refusal(self.model(), T.leaving_soon_conf(self.model()), "radarr", "tmdb:102",
                                             {"status": "in", "deadline": NOW, "id": 2}, {"tmdb:102": held()},
                                             {"del_cands": {"tmdb:102": {"id": 2}}}, NOW + 32 * DAY), "")
        write(NOW + 62 * DAY)
        self.assertIsNone(held())

    def test_an_unmonitored_title_stays_listed_while_its_file_exists(self):
        """1.3.0 (F13-7): it dropped off Past the grace period 60 days after it left the collection, without a word"""
        self.run_ls(apply=True)
        path = os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)
        entries = lambda: self.state()["instances"]["radarr"]["entries"]                    # noqa: E731

        def put(**kw):
            st = self.state()
            st["instances"]["radarr"]["entries"]["tmdb:101"].update(kw)
            I.wjson(path, st)
        for c in self.plex.collections.values():
            c["members"] = [x for x in c["members"] if x not in ("11", "12")]
        put(status="unmonitored", entered=NOW - 100 * DAY, deadline=NOW - 80 * DAY, unmonitored_at=NOW - 79 * DAY,
            left_at=NOW - 78 * DAY)
        st = self.state()
        st["instances"]["radarr"]["entries"]["tmdb:102"].update(status="removed", left_at=NOW - 78 * DAY)
        I.wjson(path, st)
        it = next(x for x in self.radarr.items if x["tmdbId"] == 101)
        it["monitored"] = False
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, entries()["tmdb:101"]["status"]), (0, "unmonitored"), out)
        self.assertNotIn("gone_at", entries()["tmdb:101"])
        rep = T.load_json(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_REPORT), "report")
        lib = next(x for x in rep["libraries"] if x["instance"] == "radarr")
        self.assertIn("tmdb:101", [x["key"] for x in lib["past_grace"]])
        self.assertNotEqual((entries().get("tmdb:102") or {}).get("status"), "removed")     # taken out: 60 days, as before
        files = list(self.radarr.files)
        no_file = lambda gone: (it.update(hasFile=not gone),                                # noqa: E731
                                setattr(self.radarr, "files", [f for f in files if not gone or f["movieId"] != 1]))
        no_file(True)                                                                       # its file is gone: 60 days from now
        self.run_ls(apply=True)
        self.assertGreaterEqual(entries()["tmdb:101"]["gone_at"], NOW)
        no_file(False)                                                                      # back: the count starts over
        self.run_ls(apply=True)
        self.assertNotIn("gone_at", entries()["tmdb:101"])
        no_file(True)
        self.run_ls(apply=True)
        put(gone_at=NOW - 61 * DAY)
        self.run_ls(apply=True)
        self.assertNotIn("tmdb:101", entries())

    def test_two_runs_with_the_clock_ahead_keep_the_hold(self):
        """1.3.0 (library-3): the first run ends the hold, the second puts the title in. The clock is right again: it is out"""
        self.run_ls(apply=True)
        col = next(rk for rk, c in self.plex.collections.items() if c["section"] == "1")
        self.plex.collections[col]["members"].remove("12")
        self.run_ls(apply=True)
        with mock.patch.object(T.time, "time", lambda: NOW + 31 * DAY):
            self.run_ls(apply=True)
            self.run_ls(apply=True)
        self.assertIn("12", self.plex.members("Leaving Soon", "1"))
        inst = self.state()["instances"]["radarr"]
        self.assertTrue(T.ls_hold_over(inst["held"]["tmdb:102"], NOW + 31 * DAY))
        # until the next sync nothing of it is offered either
        inst["entries"]["tmdb:102"].update(entered=NOW - 20 * DAY, deadline=NOW - 6 * DAY)
        inst["synced_at"] = NOW
        hold = inst["held"]["tmdb:102"]
        for h, offered in (({}, True), ({"tmdb:102": hold}, False)):
            st = self.state()
            st["instances"]["radarr"] = dict(inst, held=h)
            I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
            rows, _ = T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", {"items": self.radarr.items}, NOW)
            self.assertEqual("tmdb:102" in [r["key"] for r in rows], offered)
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("12", self.plex.members("Leaving Soon", "1"))
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:102"]
        self.assertEqual((e["status"], e["left_why"]), ("removed", "held out (taken out in Plex)"))
        self.run_ls(apply=True)
        self.assertNotIn("12", self.plex.members("Leaving Soon", "1"))

    def test_a_hold_that_ended_is_no_hold(self):
        self.run_ls(apply=True)
        col = next(rk for rk, c in self.plex.collections.items() if c["section"] == "1")
        self.plex.collections[col]["members"].remove("12")
        self.run_ls(apply=True)
        st = self.state()
        st["instances"]["radarr"]["held"]["tmdb:102"]["at"] = NOW - 31 * DAY
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        _, out = self.run_ls(title="Bravo")
        self.assertIn("held out:", out)
        self.run_ls(apply=True)                                                             # this run ends it, the next takes it
        _, out = self.run_ls(title="Bravo")
        self.assertIn("## Bravo", out)
        self.assertNotIn("held out:", out)
        self.run_ls(apply=True)
        self.assertIn("12", self.plex.members("Leaving Soon", "1"))

    def put(self, k="tmdb:101", inst=None, **kw):
        """change one entry of the state (None takes a field out), and the library's own fields"""
        st = self.state()
        v = st["instances"]["radarr"]
        v.update(inst or {})
        for f, x in kw.items():
            v["entries"][k].pop(f, None) if x is None else v["entries"][k].update({f: x})
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)

    def got(self, k="tmdb:101"):
        return self.state()["instances"]["radarr"]["entries"].get(k) or {}

    def by_tag(self):
        """Alpha is in by a tag's schedule and Bravo as never played: neither rule looks at requests, the first not at plays"""
        self.cfg["leaving_soon"]["libraries"]["radarr"] = {"section": "Movies", "tag_schedules": {"7d": 7},
                                                           "never_played_added_more_than_days": 180}
        self.write_cfg()
        p = mock.patch.object(T, "ls_tag_schedule", lambda it, lib, extra: ("7d", 7.0) if it.get("tmdbId") == 101 else None)
        p.start()
        self.addCleanup(p.stop)
        self.plex.items["13"]["lastViewedAt"] = NOW - 900 * DAY          # so that Plex's history goes back far enough
        self.run_ls(apply=True)
        self.assertLessEqual({"11", "12"}, self.plex.members())

    def test_a_play_or_a_request_counts_for_a_title_that_entered_while_the_clock_was_ahead(self):
        """1.3.1 (state-2): its entry date is later than every real play, so none counted"""
        self.by_tag()
        for k in ("tmdb:101", "tmdb:102"):
            self.put(k, entered=NOW + 60 * DAY, deadline=NOW + 74 * DAY)
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, self.got()["status"], self.got("tmdb:102")["status"]), (0, "in", "in"), out)     # nothing new: both stay
        self.assertEqual(self.got()["deadline"], NOW + 74 * DAY)         # and the date isn't brought forward
        self.assertTrue(NOW <= self.got()["ahead"] < NOW + 3600)         # a play before this run doesn't count at the next one
        self.put(ahead=NOW - 2 * DAY)                                    # that run looked two days ago
        self.put("tmdb:102", ahead=NOW - 2 * DAY)
        self.plex.items["11"]["lastViewedAt"] = NOW - 3 * DAY            # before that: already looked at
        self.run_ls(apply=True)
        self.assertEqual(self.got()["status"], "in")
        for k in ("tmdb:101", "tmdb:102"):
            self.put(k, ahead=NOW - 2 * DAY)
        self.plex.items["11"]["lastViewedAt"] = NOW - DAY
        self.seerr[("movie", 102)] = {"last": NOW - DAY, "by": {"bob"}}
        self.run_ls(apply=True)
        self.assertEqual([(self.got(k)["status"], self.got(k)["left_why"].split(",")[0]) for k in ("tmdb:101", "tmdb:102")],
                         [("removed", "played recently"), ("removed", "requested in Seerr recently")])
        self.run_ls(apply=True)                                          # held, not put straight back
        self.assertFalse({"11", "12"} & self.plex.members())

    def test_the_first_run_after_the_clock_was_ahead_looks_one_grace_period_back(self):
        for days, status in ((13, "removed"), (15, "in")):
            with self.subTest(days):
                self.assertEqual(T.ls_saved_since({"entered": NOW + 60 * DAY}, {"last": NOW - days * DAY}, NOW, 14 * DAY) != "",
                                 status == "removed")
        # a clock that is behind now (every date looks later than now) takes nothing out
        self.assertEqual(T.ls_saved_since({"entered": NOW}, {"last": NOW - 800 * DAY}, NOW - 2000 * DAY, 14 * DAY), "")

    def test_a_play_between_the_last_look_and_the_entry_date_still_counts(self):
        self.by_tag()
        self.put(entered=NOW - DAY, deadline=NOW + 13 * DAY, ahead=NOW - 3 * DAY)      # the wrong date has passed since
        self.plex.items["11"]["lastViewedAt"] = NOW - 2 * DAY
        self.run_ls(apply=True)
        self.assertEqual(self.got()["status"], "removed")

    def test_a_grace_period_that_passed_between_two_runs_starts_again_once(self):
        """1.3.1 (state-3): it entered while the server had an old date, and was due on its first real day"""
        self.run_ls(apply=True)
        old = NOW - 400 * DAY
        # last played before that date too, or the play alone would take it out
        self.put(entered=old, deadline=old + 14 * DAY, inst={"ran_at": old + 3600, "synced_at": old + 3600})
        self.put("tmdb:102", entered=old - 15 * DAY, deadline=old - DAY)                         # due before that run: it had its days
        live = {"items": self.radarr.get("/movie")}
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("The whole grace period of 1 title passed since the last run", out)
        self.assertIn("Alpha", out.split("LEAVING SOON NEW:")[1])        # said again, with its new date
        self.assertGreater(self.got()["deadline"], NOW + 13 * DAY)
        self.assertEqual(self.got("tmdb:102")["deadline"], old - DAY)
        self.assertEqual([r["key"] for r in T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", live)[0]], ["tmdb:102"])
        self.put(deadline=NOW - DAY, inst={"ran_at": NOW - 40 * DAY, "synced_at": NOW - 40 * DAY})      # a job that runs once a month
        self.run_ls(apply=True)
        self.assertEqual(self.got()["deadline"], NOW - DAY)              # only once

    def test_a_run_every_day_never_starts_the_days_again(self):
        for grace, gap, want in ((14, 1, False), (14, 13, False), (1, 1, False), (14, 14, True), (1, 3, True)):
            e = {"entered": NOW - 90 * DAY, "deadline": NOW - 60}
            self.assertEqual(T.ls_jumped(e, {"ran_at": NOW - gap * DAY}, NOW, grace * DAY), want, (grace, gap))
        # a run with a title that failed counts as a run; with no run on record the entry date does
        self.assertFalse(T.ls_jumped(e, {"ran_at": NOW - DAY, "synced_at": NOW - 90 * DAY}, NOW, 14 * DAY))
        self.assertTrue(T.ls_jumped(e, {}, NOW, 14 * DAY))

    def test_a_run_with_the_clock_ahead_leaves_the_real_date(self):
        self.run_ls(apply=True)
        date = self.got()["deadline"]
        with mock.patch.object(T.time, "time", lambda: NOW + 100 * DAY):
            self.run_ls(apply=True)
            self.assertEqual(self.got()["deadline"], NOW + 114 * DAY)    # not due at once under that clock either
        self.run_ls(apply=True)
        self.assertNotIn("jumped", self.got())
        self.assertTrue(date <= self.got()["deadline"] < date + 3600, self.got())

    def test_a_stopped_run_under_an_old_date_is_a_run_too(self):
        """what it saved after its first title says when it ran, or that title would be due at once"""
        self.plex.items["12"]["lastViewedAt"] = NOW - DAY
        self.run_ls(apply=True, only=["radarr"])                         # a whole run at the right time: Alpha
        self.plex.items["12"]["lastViewedAt"] = None
        for i in self.radarr.items:
            i["added"] = iso(NOW - 3000 * DAY)
        real, n, old = T.ls_find_collection, [], NOW - 400 * DAY

        def stop(*a):
            n.append(1)
            if len(n) == 2:                                              # the read-back after Bravo's add
                raise KeyboardInterrupt
            return real(*a)
        with mock.patch.object(T.time, "time", lambda: old), mock.patch.object(T, "ls_find_collection", stop), \
                self.assertRaises(KeyboardInterrupt):
            self.run_ls(apply=True, only=["radarr"])
        self.assertEqual((self.got("tmdb:102")["entered"], self.got("tmdb:102")["status"]), (old, "in"))
        self.run_ls(apply=True, only=["radarr"])
        self.assertGreater(self.got("tmdb:102")["deadline"], NOW + 13 * DAY)

    def test_a_run_stopped_before_it_gave_the_new_days_is_no_run(self):
        """a title it took out first was saved as "ran today", and the others would be due at once at the next one"""
        self.run_ls(apply=True)
        old = NOW - 40 * DAY
        self.put(entered=old, deadline=NOW - 26 * DAY, inst={"ran_at": old, "synced_at": old})
        self.plex.items["12"]["lastViewedAt"] = NOW - DAY                # Bravo leaves
        with mock.patch.object(T, "ls_note_gone", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_ls(apply=True)
        self.assertEqual((self.got("tmdb:102")["status"], self.got()["deadline"]), ("removed", NOW - 26 * DAY))
        self.assertTrue(T.ls_jumped(self.got(), self.state()["instances"]["radarr"], NOW, 14 * DAY))       # Delete refuses it still
        self.run_ls(apply=True)
        self.assertGreater(self.got()["deadline"], NOW + 13 * DAY)

    def test_a_request_without_a_date_never_lets_a_title_in(self):
        """1.3.1 (state-5): it entered with a notice, the next run took it out for 30 days, and then it entered again"""
        self.cfg["leaving_soon"]["libraries"]["radarr"] = {"section": "Movies", "watched_more_than_days": 365,
                                                           "never_played_added_more_than_days": 180}
        self.write_cfg()
        self.seerr[("movie", 101)] = {"last": 0, "by": {"bob"}}
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("11", self.plex.members())
        self.assertIn("12", self.plex.members())
        self.assertEqual((self.got(), self.state()["instances"]["radarr"]["held"]), ({}, {}))
        self.assertIn("requested in Seerr, date unknown",
                      next(x for x in self.report()["libraries"] if x["instance"] == "radarr")["skipped"])
        self.plex.collections[next(iter(self.plex.collections))]["members"].append("11")       # the owner puts it in by hand
        self.run_ls(apply=True, only=["radarr"])
        self.assertEqual((self.got()["status"], "11" in self.plex.members()), ("owner", True))

    def test_an_empty_library_stops_the_run(self):
        """1.3.1 (state-6): each title counted as taken out by hand, and stayed out for 30 days after the disk was back"""
        self.run_ls(apply=True)
        before, items, cols = self.state(), dict(self.plex.items), copy.deepcopy(self.plex.collections)
        self.plex.items = {k: v for k, v in items.items() if v["_s"] != "1"}
        for c in self.plex.collections.values():
            c["members"] = [] if c["section"] == "1" else c["members"]
        for apply in (False, True):
            rc, out = self.run_ls(apply=apply)
            self.assertEqual(rc, 1, out)
            self.assertIn("stopped, nothing changed: Plex's library Movies lists no title this tool knows by id, and 2 titles of radarr", out)
            self.assertEqual(self.state(), before)
        self.plex.items, self.plex.collections = items, cols
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, self.got()["status"], self.plex.members()), (0, "in", {"11", "12"}), out)

    def test_an_empty_library_with_nothing_in_the_collection_stops_nothing(self):
        self.plex.items = {k: v for k, v in self.plex.items.items() if v["_s"] != "1"}
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "2"), {"51"})

    def test_the_id_saved_at_entry_is_another_title_now(self):
        """opt-152: Plex matched item 11 to another film. Alpha is item 77, which isn't in the collection"""
        self.run_ls(apply=True)
        self.plex.items.pop("11")
        self.plex.movie(77, "m77", 101, NOW - 800 * DAY)
        self.plex.movie(11, "Someone Else", 999, NOW - DAY)
        self.plex.items["12"]["lastViewedAt"] = NOW - 700 * DAY
        self.plex.writes.clear()
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, self.got()["status"]), (0, "removed"), out)
        self.assertIn("tmdb:101", self.state()["instances"]["radarr"]["held"])
        self.assertFalse([w for w in self.plex.writes if w[0] == "DELETE"])                    # never that other film's place in it
        self.assertIn("11", self.plex.members())
        # not listed at all, or listed twice: the saved id is all there is, unless another title has it
        for plex, want in (({}, "5"), ({"b": {"rk": "5"}}, None), ({"b": {"ambiguous": 2, "rks": ["5", "6"]}}, None),
                           ({"a": {"ambiguous": 2, "rks": ["5", "6"]}}, "5"), ({"a": {"rk": "7"}}, None)):
            self.assertEqual(T.ls_rk_in({"plex": plex}, "a", {"rk": "5"}, {"5"}), want, plex)

    def test_a_removal_with_no_clear_answer_keeps_the_title(self):
        """opt-152: Leaving Soon unmonitored it and took it out, and nobody can tell whether that was by hand. So it isn't offered"""
        self.run_ls(apply=True, only=["radarr"])
        self.put(entered=NOW - 20 * DAY, deadline=NOW - 6 * DAY, unmonitored_at=NOW - DAY)
        self.radarr.items[0]["monitored"] = False
        self.later()
        self.stopped("DELETE")
        self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(self.got()["status"], "removed")
        self.assertNotIn("tmdb:101", [x["key"] for x in next(
            r for r in self.report()["libraries"] if r["instance"] == "radarr")["past_grace"]])

    def stopped(self, method):
        """a run --apply that dies right after Plex applied its first collection write of this method"""
        with mock.patch.object(T, "ls_plex_write", self.dying(T.ls_plex_write, method)):
            with self.assertRaises(KeyboardInterrupt):
                self.run_ls(apply=True, only=["radarr"])

    def dying(self, real, method):
        def write(pc, journal, m, path, params, **kw):
            if m != method:
                return real(pc, journal, m, path, params, **kw)
            row = journal.write

            def only_the_attempt(*a, **k):                         # killed before the answer could be noted
                if k.get("phase") != "attempt":
                    raise KeyboardInterrupt
                return row(*a, **k)
            journal.write = only_the_attempt
            return real(pc, journal, m, path, params, **kw)
        return write

    def test_a_stopped_runs_own_titles_are_never_the_owners(self):
        self.plex.items["12"]["lastViewedAt"] = NOW - DAY
        self.run_ls(apply=True, only=["radarr"])                   # a whole run before: Alpha
        self.plex.items["12"]["lastViewedAt"] = None
        self.later()
        self.stopped("PUT")                                        # Bravo added in Plex and not saved
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        es = self.state()["instances"]["radarr"]["entries"]
        self.assertEqual({k: e["status"] for k, e in es.items()}, {"tmdb:101": "in"})
        n = len(self.plex.writes)
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(rc, 0, out)
        es = self.state()["instances"]["radarr"]["entries"]
        self.assertEqual({k: e["status"] for k, e in es.items()}, {"tmdb:101": "in", "tmdb:102": "in"}, out)
        self.assertGreater(es["tmdb:102"]["deadline"], NOW + 13 * DAY)
        self.assertEqual(len(self.plex.writes), n)                 # taken over, not added again
        self.assertNotIn("put there by you", out)

    def test_a_stopped_first_add_is_known_too(self):
        self.stopped("POST")
        self.run_ls(apply=True, only=["radarr"])
        es = self.state()["instances"]["radarr"]["entries"]
        self.assertEqual({e["status"] for e in es.values()}, {"in"})

    def test_a_stopped_removal_is_not_a_removal_by_hand(self):
        self.run_ls(apply=True, only=["radarr"])
        self.plex.items["11"]["lastViewedAt"] = NOW - DAY
        self.later()
        self.stopped("DELETE")
        self.plex.items["11"]["lastViewedAt"] = NOW - 800 * DAY
        self.run_ls(apply=True, only=["radarr"])
        self.assertNotIn("tmdb:101", self.state()["instances"]["radarr"]["held"])

    def without_journals(self):
        shutil.rmtree(os.path.join(self.cfg["state_dir"], "journals"))

    def test_each_add_and_removal_is_saved_at_once(self):
        """the state alone knows them, with no journal to fall back on"""
        real, n = T.ls_plex_write, []

        def write(pc, journal, m, *a, **kw):
            n.append(m)
            if len(n) == 2:
                raise KeyboardInterrupt
            return real(pc, journal, m, *a, **kw)
        with mock.patch.object(T, "ls_plex_write", write), self.assertRaises(KeyboardInterrupt):
            self.run_ls(apply=True, only=["radarr"])                 # stopped at the second title
        self.assertEqual(len(self.plex.members("Leaving Soon", "1")), 1)
        self.without_journals()
        self.assertEqual([e["status"] for e in self.state()["instances"]["radarr"]["entries"].values()], ["in"])
        self.run_ls(apply=True, only=["radarr"])
        self.assertEqual({e["status"] for e in self.state()["instances"]["radarr"]["entries"].values()}, {"in"})
        for rk in ("11", "12"):                                      # both watched: two removals, stopped at the second
            self.plex.items[rk]["lastViewedAt"] = NOW - DAY
        n.clear()
        with mock.patch.object(T, "ls_plex_write", write), self.assertRaises(KeyboardInterrupt):
            self.run_ls(apply=True, only=["radarr"])
        self.without_journals()
        self.assertEqual(n, ["DELETE", "DELETE"])
        self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(self.state()["instances"]["radarr"]["held"], {})

    def test_an_add_the_read_back_missed_is_taken_over(self):
        real, reads = T.ls_find_collection, []

        def late(pc, sec, title):
            col = real(pc, sec, title)
            reads.append(1)
            return dict(col, members=set()) if col and len(reads) == 3 else col        # 3: the read-back
        with mock.patch.object(T, "ls_find_collection", late):
            self.run_ls(apply=True, only=["radarr"])
        es = self.state()["instances"]["radarr"]["entries"]
        self.assertTrue(all(e["left_why"].startswith(T.LS_UNCONFIRMED) for e in es.values()), es)
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual({e["status"] for e in self.state()["instances"]["radarr"]["entries"].values()}, {"in"}, out)

    def test_a_refused_write_is_not_this_tools(self):
        d = os.path.join(self.cfg["state_dir"], "journals")
        os.makedirs(d)

        def row(sec, phase, op="add", key="tmdb:101", rk="11"):
            return {"at": f"2026-01-01T00:00:{sec:02d}", "phase": phase, "ls_op": op, "instance_name": "radarr", "key": key,
                    "collection": "Leaving Soon", "path": f"/library/collections/1/items/{rk}"}
        rows = [row(1, "attempt"), row(2, "ok"), row(3, "attempt", "remove"), row(4, "error", "remove"),
                row(5, "attempt", key="tmdb:102", rk="12"), row(6, "error", key="tmdb:102", rk="12"),
                row(7, "attempt", key="tmdb:103", rk="13"), row(8, "unknown", key="tmdb:103", rk="13")]
        with open(os.path.join(d, "leaving-soon-20260101-000000.jsonl"), "w") as fh:
            fh.write("\n".join(json.dumps(r) for r in rows))
        got = {k[1]: w[1:] for k, w in T.ls_own_writes(self.model()).items()}
        self.assertEqual(got, {"tmdb:101": ("add", "11"), "tmdb:103": ("add", "13")})

    def test_a_title_the_owner_put_in_stays_the_owners(self):
        self.run_ls(apply=True, only=["radarr"])
        col = next(rk for rk, c in self.plex.collections.items() if c["section"] == "1")
        self.plex.collections[col]["members"].append("13")
        self.plex.items["13"]["lastViewedAt"] = NOW - 700 * DAY      # and it matches a rule now
        rc, out = self.run_ls(apply=True, only=["radarr"])
        self.assertEqual(self.state()["instances"]["radarr"]["entries"]["tmdb:103"]["status"], "owner")
        self.assertIn("put there by you", out)

    def test_smart_collection_is_refused(self):
        self.plex.collections["700"] = {"title": "Leaving Soon", "section": "1", "smart": True, "members": []}
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 2)
        self.assertIn("smart collection", out)
        self.assertEqual(self.plex.writes, [])

    def test_undo_takes_out_what_the_run_added_and_holds_it(self):
        self.run_ls(apply=True)
        j = glob.glob(os.path.join(self.cfg["state_dir"], "journals", "leaving-soon-2*.jsonl"))[0]
        rc, out = self.run_ls(undo=j)                                   # dry run first
        self.assertIn("would be undone", out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        rc, out = self.run_ls(undo=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), set())
        self.assertEqual(self.plex.members("Leaving Soon", "2"), set())
        self.assertEqual(len(self.plex.collections), 2)                 # the collections stay: never deleted
        st = self.state()["instances"]["radarr"]
        self.assertEqual(st["entries"]["tmdb:101"]["status"], "removed")
        self.assertIn("tmdb:101", st["held"])
        self.run_ls(apply=True)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), set())  # the hold keeps them out
        # a rules change ends the hold
        self.cfg["leaving_soon"]["libraries"]["radarr"]["min_age_days"] = 91
        self.write_cfg()
        self.run_ls(apply=True)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})

    def test_undo_of_a_removal_puts_it_back_with_its_old_date(self):
        self.run_ls(apply=True)
        entered = self.state()["instances"]["radarr"]["entries"]["tmdb:101"]["entered"]
        self.plex.items["11"]["lastViewedAt"] = NOW - DAY
        self.run_ls(apply=True)
        js = sorted(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "leaving-soon-2*.jsonl")))
        with mock.patch.object(T, "undo_row") as row:                   # the confirm page's row: true words, not "held"
            self.run_ls(undo=js[-1])
        self.assertIn("the next sync takes it out again while it still isn't a match", row.call_args[0][3])
        rc, out = self.run_ls(undo=js[-1], apply=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("11", self.plex.members("Leaving Soon", "1"))
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:101"]
        self.assertEqual((e["status"], e["entered"]), ("in", entered))

    def test_due_warning_line(self):
        self.run_ls(apply=True)
        st = self.state()
        st["instances"]["radarr"]["entries"]["tmdb:101"].update(deadline=NOW + DAY, entered=NOW - 13 * DAY)
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        rc, out = self.run_ls(apply=True)
        self.assertIn("LEAVING SOON DUE:", out)
        self.assertIn("Alpha", out.split("LEAVING SOON DUE:")[1])
        rc, out = self.run_ls(apply=True)
        self.assertNotIn("LEAVING SOON DUE:", out)                      # said once


class Unmonitor(Base):
    """the grace deadline -> plan's "unmonitor" op"""

    def due_state(self, synced=None, deadline=None):
        self.run_ls(apply=True)
        st = self.state()
        inst = st["instances"]["radarr"]
        end = deadline or NOW - DAY
        inst["entries"]["tmdb:101"].update(deadline=end, entered=end - 14 * DAY)
        if synced is not None:
            inst["synced_at"] = synced
        I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)

    def live(self):
        return {"items": self.radarr.get("/movie")}

    def test_past_deadline_is_offered_only_then(self):
        self.due_state(deadline=NOW + DAY)
        rows, notes = T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())
        self.assertEqual(rows, [])
        self.due_state()
        rows, notes = T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())
        self.assertEqual([r["title"] for r in rows], ["Alpha"])
        ops = {"instance": "radarr", "app": "radarr", "mode": "tiered", "cf_create": [], "cf_update": [],
               "cf_delete": [], "profile_create": [], "profile_update": [], "profile_delete": [], "qdef_update": None,
               "mm_update": None, "moves": [], "notes": [], "unmonitor": rows}
        self.assertEqual(T.count_ops(ops), 1)
        self.assertIn("UNMONITOR   Alpha", T.describe(ops))
        self.assertEqual(T.planned_write_paths(ops), {"/movie/editor"})

    def test_a_longer_grace_period_counts_for_titles_already_in(self):
        # it entered 20 days ago with 14 days of grace
        self.due_state(deadline=NOW - 6 * DAY)
        for days, n in ((14, 1), (60, 0), (5, 1)):               # a shorter one never brings the end forward
            self.cfg["leaving_soon"]["grace_days"] = days
            self.write_cfg()
            m = self.model()
            rows, _ = T.leaving_soon_unmonitor(m, "radarr", "radarr", self.live(), NOW)
            self.assertEqual(len(rows), n, days)
            end = T.read_ls_state(m)["instances"]["radarr"]["entries"]["tmdb:101"]["deadline"]
            self.assertEqual(end, NOW - 20 * DAY + max(days, 14) * DAY)

    def test_stale_sync_offers_nothing(self):
        self.due_state(synced=NOW - 3 * DAY)
        rows, notes = T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())
        self.assertEqual(rows, [])
        self.assertIn("run leaving-soon --apply first", notes[0])

    def test_one_taken_out_by_hand_is_not_offered_before_the_next_sync(self):
        """opt-152: plan went by the state file alone"""
        self.due_state()
        offer = lambda: T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())     # noqa: E731
        self.assertEqual(([r["key"] for r in offer()[0]], offer()[1]), (["tmdb:101"], []))
        col = next(c for c in self.plex.collections.values() if c["section"] == "1")
        col["members"].remove("11")
        self.assertEqual(offer(), ([], ["leaving soon: 1 title past the grace deadline not offered: no longer in the 'Leaving Soon' "
                                        "collection"]))
        col["members"].append("11")
        real = self.plex.handle
        for part in ("/children", "/library/sections"):                 # not read is never "still in it"
            self.plex.handle = lambda m, p, q, t: (500, {}) if p.endswith(part) else real(m, p, q, t)        # noqa: B023
            rows, notes = offer()
            self.assertEqual((rows, len(notes)), ([], 1), part)
            self.assertIn("couldn't be read just now", notes[0])
        self.plex.handle = real
        self.plex.collections.clear()
        self.assertEqual(offer()[0], [])

    def test_the_media_server_is_read_only_for_a_title_that_is_due(self):
        self.due_state(deadline=NOW + DAY)
        with mock.patch.object(T, "ls_client", side_effect=AssertionError):
            self.assertEqual(T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live()), ([], []))

    def test_keep_now_or_unmonitored_or_off_offers_nothing(self):
        self.due_state()
        I.wjson(self.overlay, {"schema": 1, "instances": {"radarr": {"variants": {
            "Keep": [{"title": "Alpha", "year": 2001, "tmdbId": 101}]}}}})
        self.assertEqual(T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())[0], [])
        I.wjson(self.overlay, {"schema": 1, "instances": {}})
        self.radarr.items[0]["monitored"] = False
        self.assertEqual(T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())[0], [])
        self.radarr.items[0]["monitored"] = True
        self.cfg["leaving_soon"]["unmonitor"] = False
        self.write_cfg()
        self.assertEqual(T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", self.live())[0], [])

    def test_execute_unmonitors_and_deletes_nothing(self):
        ops = {"instance": "radarr", "app": "radarr", "unmonitor": [{"id": 1, "title": "Alpha"}, {"id": 8}]}
        T.execute_unmonitor(self.radarr, ops, lambda s: None)
        self.assertFalse(self.radarr.items[0]["monitored"])
        self.assertEqual(self.radarr.writes, [("PUT", "/movie/editor")])   # Hotel was already unmonitored
        self.assertEqual(len(self.radarr.items), 10)


class PlanApply(I.Integration):
    """end to end: plan lists the unmonitor, apply writes it with its usual checks, a hand-edited one is dropped"""

    def setUp(self):
        super().setUp()
        self.model.c["leaving_soon"] = {"enabled": True, "grace_days": 14, "libraries": {
            "radarr": {"section": "Movies", "watched_more_than_days": 365}}}
        st = {"instances": {"radarr": {"synced_at": NOW - 3600, "entries": {
            "tmdb:501": {"title": "Fast Five", "id": 1, "rk": "1", "entered": NOW - 20 * DAY,
                         "deadline": NOW - 6 * DAY, "status": "in", "reason": "last played 900 d ago"}}, "held": {}}}}
        for m in self.radarr.items:
            m["tmdbId"] = 500 + m["id"]
        # no media server here: each title is still in its collection (Unmonitor has the read itself)
        p = mock.patch.object(T, "ls_rows_in_collection", lambda model, conf, name, rows, entries: (rows, []))
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(self.model.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.model.state_dir, T.LEAVING_SOON_STATE), st)

    def test_plan_then_apply_unmonitors(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        self.assertIn("UNMONITOR   Fast Five", out)
        plan_file = out.split("plan file: ")[1].split()[0]
        with open(plan_file) as fh:
            plan = json.load(fh)
        self.assertEqual([u["id"] for u in plan["instances"]["radarr"]["ops"]["unmonitor"]], [1])
        # a hand-added unmonitor is not one plan offers: it is left out
        plan["instances"]["radarr"]["ops"]["unmonitor"].append({"id": 3, "title": "Barbershop"})
        I.wjson(plan_file, plan)
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        self.assertIn("1 planned unmonitor(s) left out", out)
        mon = {m["id"]: m["monitored"] for m in self.radarr.items}
        self.assertEqual(mon, {1: False, 2: True, 3: True})
        self.assertFalse(any(w[0] == "DELETE" and "movie" in w[1] for w in self.radarr.writes))
        self.assertEqual(len(self.radarr.items), 3)
        self.assertEqual(len(self.radarr.files), 3)
        st = T.read_ls_state(self.model)["instances"]["radarr"]["entries"]["tmdb:501"]
        self.assertTrue(st.get("unmonitored_at"))
        # 1.2.6 (F4-1): Undo turns it on again, and the plan right after it doesn't offer it once more
        bdir = next(d for d in glob.glob(os.path.join(self.model.state_dir, "pre-apply-*")))
        with mock.patch.object(T, "_settle_sleep", lambda s: None):
            rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual((rc, self.radarr.items[0]["monitored"]), (0, True), out)
        self.assertNotIn("UNMONITOR   Fast Five", self.run_cmd(T.cmd_plan)[1])

    def test_a_season_monitored_again_is_not_offered_once_more(self):
        show = self.sonarr.items[2]
        show.update(tvdbId=77, seasons=[{"seasonNumber": 0, "monitored": True}, {"seasonNumber": 1, "monitored": True}])
        self.model.c["leaving_soon"]["libraries"]["sonarr"] = {"section": "TV", "watched_more_than_days": 365}
        e = {"title": "x", "id": 3, "entered": NOW - 20 * DAY, "deadline": NOW - DAY, "status": "in", "seasons": [0, 1]}
        for more, want in (({}, [0, 1]), ({"unmonitored_at": 1, "unmonitored_seasons": [1]}, [0]),
                           ({"unmonitored_at": 1, "unmonitored_seasons": [0, 1]}, []), ({"unmonitored_at": 1}, [])):
            I.wjson(os.path.join(self.model.state_dir, T.LEAVING_SOON_STATE), {"instances": {"sonarr": {
                "synced_at": NOW - 3600, "held": {}, "entries": {"tvdb:77": dict(e, **more)}}}})
            rows, _notes = T.leaving_soon_unmonitor(self.model, "sonarr", "sonarr", {"items": self.sonarr.items})
            self.assertEqual([r["seasons"] for r in rows], [want] if want else [])


class Service(unittest.TestCase):
    def test_job_is_off_by_default_and_never_run_now(self):
        self.assertIs(S.DEFAULTS["jobs"]["leaving-soon"]["enabled"], False)
        self.assertNotIn("leaving-soon", S.RUN_NOW)
        self.assertIn("leaving-soon", S.CONFIG_HELD_WRITERS)
        self.assertEqual(S.JOB_ARGS["leaving-soon"], ["leaving-soon", "--apply"])
        self.assertIn("leaving-soon", S.JOB_ORDER)

    def test_page_renders_the_report(self):
        rep = {"at": "2026-12-07T02:45:00", "mode": "apply", "libraries": [
            {"instance": "radarr", "section": "Movies", "added": [], "removed": [{"title": "X", "why": "played 2 d ago"}],
             "in": [{"title": "<Alpha>", "year": 2001, "entered": NOW - 20 * DAY, "deadline": NOW - DAY,
                     "reason": "last played 800 d ago", "due": True}], "waiting": [], "failed": [],
             "skipped": {"in Keep": 2}}]}
        d = {"now": "2026-12-07T09:00:00", "enabled": True, "collection": "Leaving Soon", "grace_days": 14,
             "unmonitor": True, "job": {"enabled": False}, "last_run": S.clean_ls_report(rep), "undo": None,
             "dry_run": "python3 arrtool.py leaving-soon"}
        html = S.render_leaving_soon(d)
        self.assertIn("&lt;Alpha&gt;", html)
        self.assertIn("offered by plan", html)
        self.assertIn("Nothing is deleted while Delete is off", html)
        self.assertNotIn("Run now", html)
        self.assertIn("/leaving-soon", S.nav_html())
        self.assertEqual(S.journal_undo("leaving-soon-20261207-024500.jsonl", "/x")[:2], ["leaving-soon", "--undo"])
        self.assertIsNone(S.journal_undo("leaving-soon-undo-20261207-024500.jsonl", "/x"))


import test_container as C  # noqa: E402


class SkipWords(unittest.TestCase):
    """R4-1: every reason the engine gives for a title not picked has the page's own words. The reasons are read out of
    the engine's code, so a new one with no words here fails"""
    ENGINE = ("ls_judge", "_ls_judge_own", "ls_more_refusal", "ls_prop_refusal", "ls_judge_seasons", "ls_season_data", "history_too_young")
    # a value in a reason, by the name the engine reads it from; every other one is a number
    VALUE = {"where": "tmdb rating", "srv": "Jellyfin", "dark": "Emby", "who": "Plex", "tagged": "a tag", "ts": "a tag", "t": "Some Film", "cur": "ended"}

    def texts(self, n):
        """every text an expression can be ([] when it holds none)"""
        if isinstance(n, ast.Constant):
            return [n.value] if isinstance(n.value, str) else []
        if isinstance(n, ast.IfExp):
            return self.texts(n.body) + self.texts(n.orelse)
        if isinstance(n, ast.BoolOp):
            return [t for v in n.values for t in self.texts(v)]
        if isinstance(n, ast.BinOp):
            left, right = self.texts(n.left), self.texts(n.right)
            return [a + b for a in left for b in right] or left or right
        if not isinstance(n, ast.JoinedStr):
            return []
        out = [""]
        for part in n.values:
            if isinstance(part, ast.Constant):
                some = [part.value]
            else:
                names = {x.id for x in ast.walk(part.value) if isinstance(x, ast.Name)}
                some = self.texts(part.value) if isinstance(part.value, ast.IfExp) else \
                    ["2026-01-02"] if "day" in names else ["7"] if part.format_spec else \
                    [next((w for k, w in self.VALUE.items() if k in names), "7")]
            out = [a + b for a in out for b in some]
        return out

    def reasons(self):
        out = set()
        parts = os.path.join(os.path.dirname(HERE), "arrtool_parts")
        for f in ("leaving_soon.py", "storage.py"):
            with open(os.path.join(parts, f), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for fn in (x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name in self.ENGINE):
                for x in ast.walk(fn):
                    got = []
                    if isinstance(x, ast.Call) and getattr(x.func, "id", "") == "stop":
                        got = self.texts(x.args[1])
                    elif isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == "append" \
                            and getattr(x.func.value, "id", "") == "kept":
                        got = ["no season matches: " + t for t in self.texts(x.args[0])]
                    elif isinstance(x, ast.Assign):
                        for to in x.targets:
                            pairs = zip(to.elts, x.value.elts) if isinstance(to, ast.Tuple) and \
                                isinstance(x.value, ast.Tuple) else [(to, x.value)]
                            for a, v in pairs:
                                if getattr(a, "id", "") == "why":
                                    got += self.texts(v)
                                elif getattr(a, "id", "") == "unread" or isinstance(a, ast.Subscript) and \
                                        getattr(a.slice, "value", "") == "unlisted":
                                    got += [t + ", so its plays aren't known" for t in self.texts(v)]
                    elif isinstance(x, ast.Return) and isinstance(x.value, ast.Tuple) and fn.name != "ls_season_data":
                        first = x.value.elts[0]
                        if not (isinstance(first, ast.Constant) and first.value is True):
                            got = self.texts(x.value.elts[1])
                    elif isinstance(x, ast.Return) and fn.name == "history_too_young":
                        got = self.texts(x.value)
                    # one that only holds others (f"{unread}, so ...", "no season matches: " + ...) is put together above
                    out |= {t for t in got if t and t != "no season matches: " and not t.startswith("7, so its plays")}
        return out

    def test_every_reason_of_the_engine_has_words(self):
        got = self.reasons()
        self.assertGreater(len(got), 55, sorted(got))
        for want in ("no file", "on a user's watchlist", "Plex doesn't list season 7, so its plays aren't known",
                     "no season matches: S7 came 7 d ago (stays out for 7 d)"):
            self.assertIn(want, got)
        for t in sorted(got):
            with self.subTest(reason=t):
                k = re.sub(r"\d+", "N", t)                       # as the report keeps it
                said = S.ls_skip_words(k)
                self.assertTrue(any(rx.match(re.sub(r"N\.N", "N", p)) for p in k.replace(
                    "no season matches: ", "").split("; ") for rx, _w in S.LS_SKIP_WORDS), "the page has no words for it")
                self.assertNotRegex(said, r"\bS?N\b|_|7")
                self.assertNotIn("Some Film", said)

    def test_rows_with_the_same_words_are_one(self):
        rows = S.ls_skip_rows({"tagged a in Radarr/Sonarr": 2, "tagged b in Radarr/Sonarr": 3, "no file": 4})
        self.assertEqual(rows, [("has a tag that keeps it", 5), ("no file yet", 4)])
        r = {"min_age_days": 365}
        self.assertEqual(S.ls_skip_words("its file came N d ago (min_age_days N)", r), "its file came in the last 1 year")
        self.assertEqual(S.ls_skip_words("last played N d ago on Jellyfin"), "played on another media server of yours")
        self.assertEqual(S.ls_skip_words("a reason of a later version"), "a reason of a later version")

    def test_a_note_names_the_rule_as_the_page_does(self):
        self.assertEqual(S.ls_note_words("skip_watchlisted: 1 watchlist(s) had titles before"),
                         "On a watchlist: 1 watchlist had titles before")
        self.assertEqual(S.ls_note_words("skip_watchlisted: 1 of 3 watchlist(s) are empty"),
                         "On a watchlist: 1 of 3 watchlists are empty")

    def test_the_delete_confirm_says_where_the_exclusion_setting_is(self):
        h = S.ls_added_again_note([{"title": "x", "collection": "y"}], False)
        self.assertIn("a setting in the config file, not on a page", h.split("<details>")[0])
        self.assertNotIn("add_import_exclusion", h.split("<details>")[0])
        self.assertIn("add_import_exclusion", h)


class DigestAlerts(C.ServiceBase):
    def test_new_and_due_lines_go_to_the_digest(self):
        svc = self.service({"leaving-soon": {"enabled": True, "at": "02:45"}, "drift": {"enabled": False}})
        self.runner.lines = {"leaving-soon": [
            "LEAVING SOON NEW: 2 title(s) entered 'Leaving Soon' in Movies (radarr): Alpha, Bravo",
            "LEAVING SOON DUE: 1 title(s) in 'Leaving Soon' (radarr) reach their grace deadline by 2026-12-10: Alpha",
            "LEAVING SOON: 2 in the collection, 2 added, 0 taken out, 0 past the grace deadline. Nothing is deleted."]}
        svc.run_job("leaving-soon")
        keys = {d["key"]: d["msg"] for d in svc.digest}
        self.assertIn("Alpha, Bravo", keys["leaving soon: new"])
        self.assertIn("grace deadline", keys["leaving soon: due"])
        self.assertEqual(self.sent, [])                       # digest level: no push now

    def test_off_by_default_never_runs(self):
        svc = self.service({"drift": {"enabled": False}})
        self.assertFalse(svc.job_spec("leaving-soon")["enabled"])
        svc2 = self.service({"leaving-soon": {"at": "02:45"}, "drift": {"enabled": False}})
        self.assertFalse(svc2.job_spec("leaving-soon")["enabled"])       # only "enabled": true turns it on


class Redirects(Base):
    def test_a_redirected_collection_write_is_refused(self):
        class R(http.server.BaseHTTPRequestHandler):
            def _do(self):
                self.send_response(307)
                self.send_header("Location", "http://other.invalid/library/collections")
                self.end_headers()
            do_PUT = do_POST = do_DELETE = _do

            def log_message(self, *a):
                pass
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), R)
        _testenv.serve(httpd)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        pc = T.PlexClient({"url": f"http://127.0.0.1:{httpd.server_address[1]}"})
        j = T.Journal(os.path.join(self.tmp, "j", "leaving-soon-x.jsonl"))
        ok, _ = T.ls_plex_write(pc, j, "PUT", "/library/collections/5/items", {"uri": "server://a/x/1"})
        self.assertFalse(ok)
        with open(j.path) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "error"])
        self.assertNotIn(TOKEN, json.dumps(rows))


class NothingDeletes(unittest.TestCase):
    def test_no_delete_path_in_the_leaving_soon_code(self):
        import inspect
        src = "".join(inspect.getsource(f) for f in (
            T.leaving_soon_sync, T._ls_undo_run, T.execute_unmonitor, T.ls_plex_write, T.leaving_soon_unmonitor))
        self.assertNotIn('"deleteFiles"', src)
        self.assertNotIn("cli.delete", src)
        # the only Plex DELETE allowed is a collection membership
        for m, rx in T._LS_WRITES:
            if m == "DELETE":
                self.assertTrue(rx.match("/library/collections/5/items/9"))
                self.assertFalse(rx.match("/library/metadata/9"))
                self.assertFalse(rx.match("/library/collections/5"))
        with self.assertRaises(T.Abort):
            T.ls_plex_write(None, None, "DELETE", "/library/metadata/9", {})


if __name__ == "__main__":
    unittest.main()
