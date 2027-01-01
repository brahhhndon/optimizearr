"""The page's safe commands: search, refresh, Interactive Search + Grab, Bazarr subtitle
search and SABnzbd resume, allowed on protect-mode libraries too, nothing else. Offline: the arr client's gate, the
act command against fakes, and the page's /act route with a fake runner.
Run: python3 -m unittest discover -s tests -v"""
import io, json, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
from test_storage_audit import other_mount  # noqa: E402

PW = "correct horse battery"


def client(app="radarr", protect=True, safe=True):
    c = T.Client("http://arr/api/v3", "k", app, "lib", protect, retry_waits=[])
    c.safe_actions = safe
    c.sent = []
    c._send = lambda m, p, d: c.sent.append((m, p, json.loads(d) if d else None)) or {}
    return c


class Gate(unittest.TestCase):
    def test_protected_library_takes_only_the_safe_shapes(self):
        c = client()
        c.post("/command", {"name": "MoviesSearch", "movieIds": [12]})
        c.post("/command", {"name": "RefreshMovie", "movieIds": [12]})
        with self.assertRaises(T.Abort):            # a grab only of the one release cmd_act was given
            c.post("/release", {"guid": "https://indexer/x?id=1", "indexerId": 3})
        c.release_grab = {"guid": "https://indexer/x?id=1", "indexerId": 3}
        with self.assertRaises(T.Abort):
            c.post("/release", {"guid": "https://indexer/x?id=2", "indexerId": 3})
        c.post("/release", {"guid": "https://indexer/x?id=1", "indexerId": 3})
        self.assertEqual(len(c.sent), 3)
        for m, p, b in (("POST", "/command", {"name": "MoviesSearch", "movieIds": [1, 2]}),       # one title only
                        ("POST", "/command", {"name": "MoviesSearch", "movieIds": [1], "x": 1}),
                        ("POST", "/command", {"name": "RenameFiles", "movieId": 1, "files": [1]}),
                        ("POST", "/command", {"name": "MissingMoviesSearch"}),
                        ("POST", "/command", {"name": "MoviesSearch", "movieIds": [True]}),
                        ("POST", "/release", {"guid": "g", "indexerId": 1, "movieId": 4}),
                        ("POST", "/release", {"guid": "", "indexerId": 1}),
                        ("PUT", "/movie/1", {"id": 1}), ("DELETE", "/movie/1", None),
                        ("POST", "/command", {"name": "SeriesSearch", "seriesId": 1})):             # Sonarr's, not Radarr's
            with self.assertRaises(T.Abort, msg=(m, p, b)):
                c._req(m, p, b)
        self.assertEqual(len([x for x in c.sent if x[0] != "GET"]), 3)      # the gate may read; nothing more is sent

    def test_sonarr_shapes_and_the_safe_client_refuses_other_writes_on_any_library(self):
        c = client("sonarr", protect=False)
        c.post("/command", {"name": "SeasonSearch", "seriesId": 4, "seasonNumber": 2})
        c.post("/command", {"name": "RefreshSeries", "seriesId": 4})
        with self.assertRaises(T.Abort):
            c.put("/qualityprofile/1", {"id": 1})                    # not protected, but this client is the page's
        with self.assertRaises(T.Abort):
            c.post("/command", {"name": "EpisodeSearch", "episodeIds": [1, 2, 3]})
        self.assertEqual(len(c.sent), 2)

    def test_without_the_flag_protect_still_blocks_a_search(self):
        c = client(safe=False)
        with self.assertRaises(T.Abort):
            c.post("/command", {"name": "MoviesSearch", "movieIds": [12]})
        self.assertEqual(c.sent, [])

    def test_bodies(self):
        self.assertEqual(T.safe_command_body("radarr", "search", 5), {"name": "MoviesSearch", "movieIds": [5]})
        self.assertEqual(T.safe_command_body("sonarr", "search", 5, 2),
                         {"name": "SeasonSearch", "seriesId": 5, "seasonNumber": 2})
        self.assertEqual(T.safe_command_body("sonarr", "refresh", 5), {"name": "RefreshSeries", "seriesId": 5})
        self.assertIsNone(T.safe_command_body("radarr", "delete", 5))
        for app in ("radarr", "sonarr"):
            for do in ("search", "refresh"):
                b = T.safe_command_body(app, do, 7, 1 if app == "sonarr" else None)
                self.assertTrue(client(app)._safe_write("POST", "/command", b), b)


class FakeModel:
    def __init__(self, c, state_dir):
        self.c, self.state_dir = c, state_dir

    def inst(self, n):
        return self.c["instances"].get(n)


def act_args_defaults():
    """the confirmed commands' arguments, off"""
    return dict(queue=None, blocklist=False, file=None, after=None)


def act_args(**kw):
    a = dict(do="search", instance="kr", item=12, season=None, title="Parasite", guid=None, indexer=None, release=None,
             **act_args_defaults())
    a.update(kw)
    return type("A", (), a)()


class Act(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = FakeModel({"instances": {"kr": {"app": "radarr", "mode": "protect"},
                                              "tv": {"app": "sonarr", "mode": "tiered"}},
                                "bazarr": [{"name": "bazarr-korean", "url": "http://bz:6768", "api_key_env": "BZ_KEY",
                                            "instances": ["kr"]}],
                                "sab": {"url": "http://sab:8080", "api_key_env": "SAB_KEY"}}, self.tmp)

    def run_act(self, clients=None, **kw):
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: clients or {}), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model, act_args(**kw))
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def journal(self):
        d = os.path.join(self.tmp, "journals")
        rows = []
        for f in os.listdir(d):
            self.assertTrue(f.startswith("actions-"))
            with open(os.path.join(d, f)) as fh:
                rows += [json.loads(x) for x in fh]
        return rows

    def test_search_on_a_protected_library_is_sent_and_journaled(self):
        c = client(safe=False)
        res = self.run_act({"kr": (c, "radarr", "5.0")})
        self.assertTrue(res["ok"])
        self.assertEqual(c.sent, [("POST", "/command", {"name": "MoviesSearch", "movieIds": [12]})])
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["what"], "Search: Parasite")

    def test_releases_and_grab(self):
        c = client(safe=False)
        rel = [{"guid": "g1", "indexerId": 2, "title": "Parasite.2019.KOREAN.1080p", "customFormatScore": 50,
                "languages": [{"name": "Korean"}], "size": 8e9, "rejected": False, "quality": {"quality": {"name": "x"}}},
               {"guid": "g2", "indexerId": 2, "title": "Parasite.2019.MULTI", "customFormatScore": 900, "rejected": True,
                "rejections": ["Not an upgrade"]}]
        c._send = lambda m, p, d: c.sent.append((m, p, d)) or (rel if m == "GET" else {})
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="releases")
        self.assertEqual([r["guid"] for r in res["releases"]], ["g1", "g2"])        # not rejected first
        self.assertEqual(res["releases"][0]["languages"], ["Korean"])
        self.assertEqual(c.sent[0][:2], ("GET", "/release?movieId=12"))
        self.run_act({"kr": (c, "radarr", "5.0")}, do="grab", guid="g1", indexer=2, release="Parasite.2019.KOREAN")
        self.assertEqual(c.sent[-1][:2], ("POST", "/release"))
        self.assertEqual(json.loads(c.sent[-1][2]), {"guid": "g1", "indexerId": 2})
        self.assertIn("Grab for Parasite: Parasite.2019.KOREAN", self.journal()[-1]["what"])
        # a guid is often a download link with an indexer key or passkey in it: never journaled
        key = "https://prowlarr:9696/12/download?apikey=0123456789abcdef0123456789abcdef&link=abc"
        self.run_act({"kr": (c, "radarr", "5.0")}, do="grab", guid=key, indexer=2, release="Parasite.2019.KOREAN")
        self.assertEqual(json.loads(c.sent[-1][2])["guid"], key)                      # sent to the arr as is
        rows = self.journal()
        self.assertTrue(rows and all("0123456789abcdef" not in json.dumps(r) and "g1" not in json.dumps(r.get("body"))
                                     for r in rows if "Grab" in r.get("what", "")))
        self.assertTrue(any((r.get("body") or {}).get("indexerId") == 2 for r in rows))
        with self.assertRaises(T.Abort):
            self.run_act({"tv": (client("sonarr"), "sonarr", "4.0")}, do="releases", instance="tv")  # needs a season

    def test_library_not_in_the_config_is_refused(self):
        with self.assertRaises(T.Abort):
            self.run_act(instance="radarr-4k")

    def test_bazarr_and_sab(self):
        seen = []

        class R:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return self.body

        def opener(req, timeout=None):
            seen.append((req.get_method(), req.full_url, dict(req.header_items())))
            return R(b'{"status": true}' if "mode=resume" in req.full_url else b"")
        with mock.patch.dict(os.environ, {"BZ_KEY": "bazarr-secret-123456", "SAB_KEY": "sab-secret-123456"}), \
                mock.patch.object(T._SIDE_OPENER, "open", opener):
            self.run_act(do="subs")
            self.run_act(do="sab-resume", instance=None, item=None)
        self.assertEqual(seen[0][0], "PATCH")
        self.assertEqual(seen[0][1], "http://bz:6768/api/movies?radarrid=12&action=search-missing")
        self.assertEqual(seen[0][2].get("X-api-key"), "bazarr-secret-123456")
        self.assertEqual(seen[1][0], "GET")
        self.assertIn("mode=resume", seen[1][1])
        text = json.dumps(self.journal())
        self.assertNotIn("secret", text)                          # the SAB key rides in the URL, never the journal
        self.assertIn("Search subtitles: Parasite", text)
        with self.assertRaises(T.Abort):
            self.run_act(do="subs", instance="tv")                  # no Bazarr follows it

    def test_sab_refusal_with_http_200_is_an_error(self):
        # SABnzbd says no (a wrong key) with HTTP 200 and status false: journaled as an error, not ok
        class R:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return self.body
        for body, words in ((b'{"status": false, "error": "API Key Incorrect"}', "SABnzbd refused the resume"),
                            (b"<html>login</html>", "SABnzbd: .*a login page or a reverse proxy")):
            with mock.patch.dict(os.environ, {"SAB_KEY": "sab-secret-123456"}), \
                    mock.patch.object(T._SIDE_OPENER, "open", lambda req, timeout=None: R(body)), \
                    self.assertRaisesRegex(T.Abort, "(?i)" + words):
                self.run_act(do="sab-resume", instance=None, item=None)
        phases = [r["phase"] for r in self.journal() if "SABnzbd" in r.get("what", "")]
        self.assertEqual(phases, ["attempt", "error", "attempt", "error"])
        self.assertNotIn("sab-secret", json.dumps(self.journal()))

    def test_side_action_takes_only_its_fixed_calls(self):
        j = T.Journal(os.path.join(self.tmp, "j.jsonl"))
        conf = {"url": "http://bz", "api_key_env": "BZ_KEY"}
        for path, params in (("/api/movies", {"radarrid": 1, "action": "sync"}),
                             ("/api/system", {"action": "shutdown"}),
                             ("/api/movies", {"radarrid": 1, "action": "search-missing", "x": 1})):
            with self.assertRaises(T.Abort):
                T.side_action("Bazarr", conf, "X-API-KEY", None, path, params, j, "bz")
        with self.assertRaises(T.Abort):
            T.side_action("SABnzbd", conf, None, "apikey", "/api", {"mode": "shutdown", "output": "json"}, j, "sab")


class Page(D.HttpBase):
    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def set_password(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def fake_runner(self, out=None, rc=0):
        self.ran = []

        def run(args, timeout):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, rc, json.dumps(out or {"ok": True, "message": "kr: searching Parasite"})
                                               + "\n", "" if rc == 0 else "\nSTOP: no Bazarr follows kr\n")
        self.svc.act_runner = run

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "protect"}}
        self.fake_runner()

    def test_needs_a_password_same_origin_and_the_login(self):
        self.start()
        form = {"do": "search", "instance": "kr", "item": "12", "back": "/fix?area=dubbed"}
        code, _, h = self.req("POST", "/act", self.html(), form)
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])                          # no page password yet
        self.assertEqual(self.ran, [])
        ck = self.set_password()
        self.assertEqual(self.req("POST", "/act", self.origin, form)[0], 401)        # not logged in
        self.assertEqual(self.ran, [])
        self.assertEqual(self.req("POST", "/act", {"Accept": "text/html"} | ck, form)[0], 403)   # cross-site
        code, _, h = self.req("POST", "/act", self.html(ck), form)
        self.assertEqual((code, h["Location"].split("&")[0]), (303, "/fix?area=dubbed"))
        self.assertIn("&msg=", h["Location"])
        args = self.ran[0]
        self.assertEqual(args[-4:], ["act", "--do=search", "--instance=kr", "--item=12"])
        page = self.req("GET", h["Location"], ck)[1].decode()
        self.assertIn("kr: searching Parasite", page)
        self.assertEqual(self.req("POST", "/act", self.html(ck), form)[0], 303)       # again at once: refused
        self.assertEqual(len(self.ran), 1)

    def test_refusals(self):
        self.start()
        ck = self.set_password()
        for form in ({"do": "delete", "instance": "kr", "item": "1"},
                     {"do": "search", "instance": "radarr-4k", "item": "1"},
                     {"do": "search", "instance": "kr", "item": "1; rm"},
                     {"do": "search", "instance": "kr", "item": "1", "title": "a\nb"},
                     {"do": "grab", "instance": "kr", "item": "1"},
                     {"do": "sab-resume"}):
            self.assertEqual(self.req("POST", "/act", self.origin | ck, form)[0], 400, form)
        self.assertEqual(self.ran, [])
        code, _, h = self.req("POST", "/act", self.html(ck), {"do": "search", "instance": "kr", "item": "1",
                                                             "back": "https://evil/"})
        self.assertTrue(h["Location"].startswith("/fix?"))              # only a To fix page may be the way back
        self.fake_runner(rc=2)
        code, body, _ = self.req("POST", "/act", self.origin | ck, {"do": "subs", "instance": "kr", "item": "3"})
        self.assertEqual((code, body.decode().strip()), (400, "no Bazarr follows kr"))

    def test_interactive_search_page_has_grab_buttons(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "total": 2, "releases": [
            {"guid": "g'1", "indexerId": 2, "title": "Parasite.2019.KOREAN.1080p", "languages": ["Korean"],
             "size": 8e9, "age": 4, "score": 50, "rejected": False, "formats": ["x265"], "protocol": "usenet"},
            {"guid": "g2", "indexerId": 2, "title": "Parasite.MULTI", "rejected": True, "rejections": ["Not an upgrade"]}]})
        code, body, _ = self.req("POST", "/act", self.html(ck), {"do": "releases", "instance": "kr", "item": "12",
                                                                 "title": "Parasite", "back": "/fix?area=dubbed"})
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Parasite.2019.KOREAN.1080p", page)
        self.assertIn("value='g&#x27;1'", page)                        # escaped into the form
        self.assertIn(">Grab anyway<", page)
        self.assertIn("Not an upgrade", page)


class Render(unittest.TestCase):
    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def item(self):
        return {"id": "dubbed:kr:12", "area": "dubbed", "library": "kr", "what": "Parasite", "detail": "", "fix": "x",
                "cmd": None, "link": None, "overlay": None, "ignored": False,
                "acts": [{"do": "releases", "instance": "kr", "item": "12", "title": "Parasite",
                          "label": "Interactive Search"}]}

    def test_buttons_are_off_without_a_password(self):
        page = S.render_fix([self.item()], "dubbed")
        self.assertIn("disabled title='Set a page password", page)
        S.PAGE_AUTH_FN = lambda: "password"
        page = S.render_fix([self.item()], "dubbed")
        self.assertIn("action='/act'", page)
        self.assertRegex(page, r"name=back value='/fix\?area=dubbed#r-fix-[A-Za-z0-9_-]+'")   # back to the row

    def test_history_shows_commands_and_they_have_no_undo(self):
        rows = [{"journal": "actions-20261207.jsonl", "at": "2026-12-07T10:00:01", "instance": "kr", "method": "POST",
                 "path": "/command", "phase": p, "error": "", "what": "Search: Parasite"} for p in ("attempt", "ok")]
        ev = S.history_events(rows, [], [], [])
        self.assertEqual([(e["kind"], e["what"]) for e in ev], [("command", "kr: Search: Parasite")])
        self.assertIsNone(S.journal_undo("actions-20261207.jsonl", "/x"))


class Confirmed(unittest.TestCase):
    """the commands the page asks about first: monitor, queue removal, one file's delete"""
    def arr(self, app="radarr", records=None):
        c = client(app)
        recs = records or {}

        def send(m, p, d):
            c.sent.append((m, p, json.loads(d) if d else None))
            return json.loads(json.dumps(recs.get(p))) if m == "GET" else {}
        c._send = send
        return c

    def writes(self, c):
        return [x for x in c.sent if x[0] != "GET"]

    def test_monitor_change_only(self):
        movie = {"id": 5, "title": "X", "monitored": True, "qualityProfileId": 4, "path": "/m/X"}
        c = self.arr(records={"/movie/5": movie})
        with self.assertRaises(T.Abort):            # only the one title cmd_act checked (monitor_target)
            T.set_monitored(c, "radarr", 5, False, None, "kr", "X")
        c.monitor_target = "/movie/6"
        with self.assertRaises(T.Abort):
            T.set_monitored(c, "radarr", 5, False, None, "kr", "X")
        c.monitor_target = "/movie/5"
        msg = T.set_monitored(c, "radarr", 5, False, None, "kr", "X")
        self.assertIn("unmonitored", msg)
        self.assertEqual(self.writes(c)[0][2]["monitored"], False)
        for bad in (dict(movie, monitored=False, qualityProfileId=1), dict(movie, monitored=False, path="/x"),
                    dict(movie, id=6), {"id": 5, "monitored": False}):
            with self.assertRaises(T.Abort, msg=bad):
                c.put("/movie/5", bad)
        self.assertEqual(len(self.writes(c)), 1)

    def act(self, clients, **kw):
        a = Act()
        a.setUp()
        self.addCleanup(a.doCleanups)
        return a.run_act(clients, **kw)

    def test_cmd_act_binds_the_monitor_to_its_own_title(self):
        movie = {"id": 5, "title": "X", "monitored": True, "qualityProfileId": 4, "path": "/m/X"}
        c = self.arr(records={"/movie/5": movie})
        res = self.act({"kr": (c, "radarr", "5.0")}, do="unmonitor", item=5)
        self.assertTrue(res["ok"], res)
        self.assertEqual([(m, p) for m, p, _ in self.writes(c)], [("PUT", "/movie/5")])
        self.assertEqual(c.monitor_target, "/movie/5")
        # the arr answers with another title for that id: nothing is sent
        c = self.arr(records={"/movie/5": dict(movie, id=6)})
        with self.assertRaises(T.Abort):
            self.act({"kr": (c, "radarr", "5.0")}, do="unmonitor", item=5)
        self.assertEqual(self.writes(c), [])

    def test_cmd_act_flips_only_the_season_asked(self):
        series = {"id": 9, "title": "S", "monitored": True,
                  "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]}
        c = self.arr("sonarr", {"/series/9": series})
        res = self.act({"tv": (c, "sonarr", "4.0")}, do="unmonitor", instance="tv", item=9, season=2)
        self.assertTrue(res["ok"], res)
        sent = self.writes(c)
        self.assertEqual([(m, p) for m, p, _ in sent], [("PUT", "/series/9")])
        self.assertEqual([x["monitored"] for x in sent[0][2]["seasons"]], [True, False])
        self.assertTrue(sent[0][2]["monitored"])

    def test_season_monitor(self):
        series = {"id": 9, "title": "S", "monitored": True, "statistics": {"x": 1},
                  "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]}
        c = self.arr("sonarr", {"/series/9": series})
        c.monitor_target = "/series/9"
        T.set_monitored(c, "sonarr", 9, False, 2, "tv", "S")
        sent = self.writes(c)[0][2]
        self.assertEqual([s["monitored"] for s in sent["seasons"]], [True, False])
        # a season's flag stays a true/false
        odd = json.loads(json.dumps(series))
        odd.pop("statistics")
        for v in ("false", None, 0):
            odd["seasons"][1]["monitored"] = v
            with self.assertRaises(T.Abort, msg=v):
                c.put("/series/9", odd)
        with self.assertRaises(T.Abort):
            T.set_monitored(c, "sonarr", 9, False, 7, "tv", "S")             # no such season

    def test_queue_removal_keeps_usenet_in_its_client(self):
        c = self.arr(records={"/queue/details": [{"id": 3, "protocol": "usenet"}, {"id": 4, "protocol": "torrent"}]})
        tail = "&skipRedownload=false&changeCategory=false"
        with self.assertRaises(T.Abort):            # only the one removal cmd_act checked (queue_remove)
            c.delete("/queue/3?removeFromClient=false&blocklist=false" + tail)
        c.queue_remove = "/queue/3?removeFromClient=false&blocklist=false" + tail
        c.delete("/queue/3?removeFromClient=false&blocklist=false" + tail)
        for bad in ("/queue/3?removeFromClient=true&blocklist=false" + tail,
                    "/queue/3?removeFromClient=false&blocklist=true" + tail,
                    "/queue/4?removeFromClient=true&blocklist=true&skipRedownload=true&changeCategory=false"):
            c.queue_remove = bad
            with self.assertRaises(T.Abort, msg=bad):
                c.delete(bad)
        c.queue_remove = "/queue/4?removeFromClient=true&blocklist=true" + tail
        with self.assertRaises(T.Abort):            # another download than the one checked
            c.delete("/queue/3?removeFromClient=false&blocklist=false" + tail)
        c.delete("/queue/4?removeFromClient=true&blocklist=true" + tail)
        self.assertEqual(len(self.writes(c)), 2)

    def test_only_the_named_file_may_be_deleted(self):
        c = self.arr()
        with self.assertRaises(T.Abort):
            c.delete("/moviefile/7")
        c.delete_file = "/moviefile/7"
        c.delete("/moviefile/7")
        for bad in ("/moviefile/8", "/movie/5?deleteFiles=true", "/moviefile/bulk"):
            with self.assertRaises(T.Abort):
                c.delete(bad)
        self.assertEqual(self.writes(c), [("DELETE", "/moviefile/7", None)])


class ActConfirmed(Act):
    def test_delete_file_then_search_or_unmonitor(self):
        recs = {"/moviefile/7": {"id": 7, "movieId": 12, "relativePath": "Parasite.mkv", "size": 8},
                "/movie/12": {"id": 12, "title": "Parasite", "monitored": True},
                "/config/mediamanagement": {"recycleBin": "/data/.recycle"}}
        c = client(safe=False)
        c._send = lambda m, p, d: c.sent.append((m, p, json.loads(d) if d else None)) or \
            (json.loads(json.dumps(recs.get(p))) if m == "GET" else {})
        self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search")
        w = [x for x in c.sent if x[0] != "GET"]
        self.assertEqual(w, [("DELETE", "/moviefile/7", None),
                             ("POST", "/command", {"name": "MoviesSearch", "movieIds": [12]})])
        c.sent.clear()
        # Delete this copy…: another library has the title with a file (1.3.2: one that is seen on the disk)
        d = self.folders("b")
        self.model.c["storage"] = {"path_map": {"/hd": d, "/kr": d + "/kr"}}
        other = self.lib("/hd/b/p-b.mkv", 9)
        self.model.c["instances"]["b"] = {"app": "radarr", "mode": "protect"}
        recs["/movie/12"].update(tmdbId=496243, path="/kr/Parasite")
        self.run_act({"kr": (c, "radarr", "5.0"), "b": (other, "radarr", "5.0")}, do="delete-file", file=7,
                     after="unmonitor")
        self.assertEqual([x[:2] for x in c.sent if x[0] != "GET"], [("DELETE", "/moviefile/7"), ("PUT", "/movie/12")])
        with self.assertRaises(T.Abort):                                   # another title's file
            self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, item=99, after="search")
        self.assertIn("Delete file, then search: Parasite: Parasite.mkv", json.dumps(self.journal()))

    def lib(self, path, size, fid=7, item=12, fails=False):
        """one Radarr that keeps state: Parasite with this file (None: no file), its folder the file's"""
        c = client(safe=False)
        c.file = {"id": fid, "movieId": item, "path": path, "size": size,
                  "quality": {"quality": {"name": "Bluray-1080p"}}} if path else None

        def send(m, p, d):
            c.sent.append((m, p, json.loads(d) if d else None))
            if fails:
                raise RuntimeError("HTTP 500")
            mv = {"id": item, "title": "Parasite", "tmdbId": 496243, "monitored": True, "hasFile": bool(c.file),
                  "path": os.path.dirname(path or "/x/Parasite/p.mkv")}
            if c.file:
                mv["movieFile"] = c.file
            if m == "DELETE":
                c.file = None
            return json.loads(json.dumps({"/movie": [mv], f"/movie/{item}": mv, f"/moviefile/{fid}": c.file,
                                          "/config/mediamanagement": {"recycleBin": "/bin"}}.get(p))) if m == "GET" else {}
        c._send = send
        return c

    def two(self, a, b):
        self.model.c["instances"]["b"] = {"app": "radarr", "mode": "protect"}
        return {"kr": (a, "radarr", "5.0"), "b": (b, "radarr", "5.0")}

    def test_delete_this_copy_needs_another_copy_now(self):
        # A's copy goes, then B's: at the second press no other library has one, whatever the storage report says
        self.model.c["storage"] = {"path_map": {"/m": self.folders("kr", "b")}}
        a, b = self.lib("/m/kr/p-kr.mkv", 9), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30)
        libs = self.two(a, b)
        pv = self.run_act(libs, do="delete-file", file=70, item=30, instance="b", after="unmonitor", preview=True)
        self.assertEqual((pv["preview"]["kept"], pv["preview"]["refused"]), ([["kr", "Bluray-1080p", 9]], None))
        self.run_act(libs, do="delete-file", file=7, after="unmonitor")
        self.assertIsNone(a.file)
        pv = self.run_act(libs, do="delete-file", file=70, item=30, instance="b", after="unmonitor", preview=True)
        self.assertEqual(pv["preview"]["kept"], [])
        self.assertIn("may be your only copy", pv["preview"]["refused"])
        with self.assertRaises(T.Abort) as cm:
            self.run_act(libs, do="delete-file", file=70, item=30, instance="b", after="unmonitor")
        self.assertIn("may be your only copy. Nothing was deleted", str(cm.exception))
        self.assertTrue(b.file)

    def test_a_copy_whose_file_is_not_on_the_disk_is_no_copy(self):
        d = os.path.join(self.tmp, "media")
        for x in ("kr", "b"):
            os.makedirs(os.path.join(d, x))
        with open(os.path.join(d, "kr", "p.mkv"), "w") as fh:
            fh.write("x" * 9)
        self.model.c["storage"] = {"path_map": {"/m": d}}
        a, b = self.lib("/m/kr/p.mkv", 9), self.lib("/m/b/p2.mkv", 8, fid=70, item=30)
        with self.assertRaises(T.Abort) as cm:
            self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor")
        self.assertIn("b lists a copy of it, but that file isn't on the disk", str(cm.exception))
        self.assertTrue(a.file)
        with open(os.path.join(d, "b", "p2.mkv"), "w") as fh:
            fh.write("x" * 8)
        self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor")
        self.assertIsNone(a.file)

    def folders(self, *names):
        """real files under a folder the arrs call /m, one a library: <name>/p-<name>.mkv"""
        d = os.path.join(self.tmp, "media")
        for x in names:
            os.makedirs(os.path.join(d, x), exist_ok=True)
            with open(os.path.join(d, x, f"p-{x}.mkv"), "w") as fh:
                fh.write("x" * 9)
        return d

    def test_a_copy_nobody_can_look_for_stops_the_delete(self):
        """without a storage folder a file both apps still list may be long gone, or be this one. 1.3.2: refused (since 1.2.1 it was words only)"""
        d = self.folders("kr", "b", "c")
        lib = lambda x, size, fid: self.lib(f"/m/{x}/p-{x}.mkv", size, fid=fid, item=12 if fid == 7 else fid)   # noqa: E731
        os.truncate(d + "/b/p-b.mkv", 8)
        os.truncate(d + "/c/p-c.mkv", 7)
        for path_map, unsure in ((None, "b"), ({"/elsewhere": d}, "b"), ({"/m": d}, ""), ({"/x": d}, "b, c")):
            for rb in ("/bin", ""):
                self.model.c["storage"] = {"path_map": path_map} if path_map else None
                third = "," in unsure
                libs = self.two(lib("kr", 9, 7), lib("b", 8, 70))
                if third:
                    self.model.c["instances"]["c"] = {"app": "radarr", "mode": "protect"}
                    libs["c"] = (lib("c", 7, 80), "radarr", "5.0")
                else:
                    self.model.c["instances"].pop("c", None)
                a = libs["kr"][0]
                a._send = lambda m, p, d_, s=a._send: {"recycleBin": rb} if (m, p) == (
                    "GET", "/config/mediamanagement") else s(m, p, d_)
                pv = self.run_act(libs, do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
                case = (path_map, rb)
                self.assertEqual(pv["unchecked_words"], "")
                if unsure:
                    self.assertIn(f"{unsure} lists a file of it, and nobody can look whether that one is there", pv["refused"], case)
                    self.assertIn(f"Set the folders for kr and {unsure} first: Settings → General → Folders", pv["refused"], case)
                    for after in ("unmonitor", "search"):
                        with self.assertRaises(T.Abort):
                            self.run_act(libs, do="delete-file", file=7, after=after, understood=True)
                    self.assertEqual([x for x in a.sent if x[0] != "GET"], [])
                    continue
                self.assertIsNone(pv["refused"])
                h = S.act_confirm_text({"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "title": "Parasite",
                                        "after": "unmonitor"}, pv)
                self.assertEqual("gone for good" in h, not rb, case)
                self.run_act(libs, do="delete-file", file=7, after="unmonitor", **({} if rb else {"understood": True}))
                self.assertEqual([x[:2] for x in a.sent if x[0] != "GET"], [("DELETE", "/moviefile/7"), ("PUT", "/movie/12")])
        # the preview couldn't be had: the page says what it said before
        h = S.confirm_flat(S.act_confirm_text({"do": "delete-file", "instance": "kr", "item": "12", "file": "7",
                                               "title": "Parasite", "after": "unmonitor"}, None))
        self.assertIn("couldn't be read just now", h)
        self.assertNotIn("on the disk", h)

    def test_the_seven_presses_on_a_third_copy_end_as_before(self):
        """two libraries list one file (/m/s/p-s.mkv), kr has its own; the review of 1.2.0's table"""
        d = self.folders("kr", "s")
        os.truncate(d + "/s/p-s.mkv", 8)
        for case, conf, shared, third, want in (
                ("a separate file", d, "/m/s/p-s.mkv", {}, None),
                ("gone from both apps", d, None, {}, "may be your only copy"),
                ("listed, not on the disk", d, "/m/s/gone.mkv", {}, "isn't on the disk"),
                ("one of the two lists kr's file now", d, "/m/s/p-s.mkv", {"path": "/m/kr/p-kr.mkv", "size": 9}, "lists this same file"),
                ("a library can't be read", d, "/m/s/p-s.mkv", {"fails": True}, "couldn't be read"),
                ("same name and size, no folders", None, "/z/p-kr.mkv", {"path": "/z/p-kr.mkv", "size": 9}, "can't be told from here"),
                # 1.2.6: an app can list a size from before a replace, so the name alone is enough when nobody can look
                ("same name and another size, no folders", None, "/z/p-kr.mkv", {"path": "/z/p-kr.mkv", "size": 5}, "can't be told from here"),
                ("listed, gone from the disk, no folders", None, "/m/s/gone.mkv", {}, "nobody can look")):
            self.model.c["storage"] = {"path_map": {"/m": conf}} if conf else None
            a = self.lib("/m/kr/p-kr.mkv", 9)
            libs = self.two(a, self.lib(shared, third["size"] if "same name" in case else 8, fid=70, item=30))
            self.model.c["instances"]["c"] = {"app": "radarr", "mode": "protect"}
            libs["c"] = (self.lib(**dict({"path": shared, "size": 8, "fid": 80, "item": 40}, **third)), "radarr", "5.0")
            pv = self.run_act(libs, do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
            if want:
                with self.assertRaises(T.Abort) as cm:
                    self.run_act(libs, do="delete-file", file=7, after="unmonitor")
                self.assertIn(want, str(cm.exception), case)
                self.assertTrue(a.file, case)
            else:
                self.run_act(libs, do="delete-file", file=7, after="unmonitor")
                self.assertIsNone(a.file, case)
                self.assertEqual(pv["unchecked_words"], "", case)

    def test_a_copy_that_failed_the_integrity_scan_is_no_copy(self):
        """1.2.6: b's file is there and whole, and the scan already found that it doesn't play"""
        d = self.folders("kr", "b", "c")
        self.model.c["storage"] = {"path_map": {"/m": d}}
        st, words = os.stat(d + "/b/p-b.mkv"), "The copy in b failed the last integrity scan, so this may be your only good copy."
        key, cache = f"{st.st_size}:{int(st.st_mtime)}", T.state_path(self.model, T.INTEGRITY_CACHE)
        fails = {"ok": False, "kind": "decode_errors", "key": key}
        for case, row, third, bad in (
                ("fails", fails, False, True),
                ("a third library has a good one", fails, True, False),
                ("changed since: size", dict(fails, key=f"1:{int(st.st_mtime)}"), False, False),
                ("changed since: time", dict(fails, key=f"{st.st_size}:1"), False, False),
                ("couldn't check", dict(fails, kind="timeout"), False, False),
                ("plays", {"ok": True, "key": key}, False, False),
                ("no scan", None, False, False)):
            for after in ("unmonitor", "search"):
                with self.subTest(case, after=after):
                    if row:
                        with open(cache, "w") as fh:
                            json.dump({d + "/b/p-b.mkv": row}, fh)
                    elif os.path.exists(cache):
                        os.unlink(cache)
                    a, b = self.lib("/m/kr/p-kr.mkv", 9), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30)
                    libs = self.two(a, b)
                    self.model.c["instances"].pop("c", None)
                    if third:
                        self.model.c["instances"]["c"] = {"app": "radarr", "mode": "protect"}
                        libs["c"] = (self.lib("/m/c/p-c.mkv", 9, fid=71, item=31), "radarr", "5.0")
                    pv = self.run_act(libs, do="delete-file", file=7, after=after, preview=True)["preview"]
                    if bad and after == "unmonitor":
                        self.assertIn(words, pv["refused"])
                        with self.assertRaises(T.Abort) as cm:
                            self.run_act(libs, do="delete-file", file=7, after=after)
                        self.assertIn(words, str(cm.exception))
                        self.assertTrue(a.file)
                        continue
                    self.assertNotIn("integrity", pv["refused"] or "")      # Replace file… looks for a new copy anyway
                    if after == "unmonitor":
                        self.assertEqual([k[0] for k in pv["kept"]], ["c"] if third else ["b"])
                        self.run_act(libs, do="delete-file", file=7, after=after)
                        self.assertIsNone(a.file)

    def test_a_damaged_copy_goes_and_the_other_was_never_scanned(self):
        """1.2.10 (L4-3): words on the confirm only: the scan is optional, so the delete stays possible"""
        d = self.folders("kr", "b")
        self.model.c["storage"] = {"path_map": {"/m": d}}
        row = lambda x, **k: {f"{d}/{x}/p-{x}.mkv": dict(k, key=f"9:{int(os.stat(f'{d}/{x}/p-{x}.mkv').st_mtime)}")}    # noqa: E731
        hurt = row("kr", ok=False, kind="decode_errors")
        for case, cache, said in (("other not scanned", hurt, True), ("other plays", dict(hurt, **row("b", ok=True)), False),
                                  ("this one isn't damaged", row("kr", ok=True), False), ("no scan", {}, False)):
            with open(T.state_path(self.model, T.INTEGRITY_CACHE), "w") as fh:
                json.dump(cache, fh)
            libs = self.two(self.lib("/m/kr/p-kr.mkv", 9), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30))
            pv = self.run_act(libs, do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
            self.assertFalse(pv["refused"], case)
            self.assertEqual("The other copy (b) hasn't been scanned yet" in pv["unchecked_words"], said, case)

    def test_a_damaged_episode_file_counts_only_for_its_own_episodes(self):
        d = self.folders("kr", "b", "c")
        self.model.c["storage"] = {"path_map": {"/m": d}}
        rec = lambda x, fid: {"id": fid, "seriesId": 3, "path": f"/m/{x}/p-{x}.mkv", "size": 9}          # noqa: E731
        ep = lambda n, fid: {"id": n, "seriesId": 3, "episodeFileId": fid, "seasonNumber": 1, "episodeNumber": n}   # noqa: E731
        get = lambda got: type("C", (), {"get": staticmethod(lambda p: got[p])})()                       # noqa: E731
        show = {"id": 3, "tvdbId": 5, "title": "Show", "statistics": {"episodeFileCount": 2}}
        mine = get({"/episode?episodeFileId=7": [ep(1, 7)]})
        other = get({"/episodefile?seriesId=3": [rec("b", 70), rec("c", 71)], "/episode?seriesId=3": [ep(1, 70), ep(2, 71)]})
        for x, bad in (("b", True), ("c", False)):                   # b holds this file's episode, c another one
            st = os.stat(f"{d}/{x}/p-{x}.mkv")
            with open(T.state_path(self.model, T.INTEGRITY_CACHE), "w") as fh:
                json.dump({f"{d}/{x}/p-{x}.mkv": {"ok": False, "kind": "decode_errors", "key": f"{st.st_size}:{int(st.st_mtime)}"}}, fh)
            with mock.patch.object(T, "others_now", lambda *a: ({"tv2": (other, "sonarr", [show])}, [])):
                got = T.file_delete_check(self.model, mine, "tv", "sonarr", dict(show, path="/m/kr"), rec("kr", 7), True)
            self.assertEqual(("tv2 failed the last integrity scan" in got["refused"], len(got["kept"])), (bad, 0 if bad else 1), got)

    def test_one_file_is_deleted_at_a_time(self):
        """two presses at once, one a library, would each still see the other's copy"""
        self.model.c["storage"] = {"path_map": {"/m": self.folders("kr", "b")}}
        a, b = self.lib("/m/kr/p-kr.mkv", 9), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30)
        real = T._run_lock
        with real(T.state_path(self.model, "delete-file.lock")) as held, \
                mock.patch.object(T, "_run_lock", lambda p, wait=0: real(p)):
            self.assertTrue(held)
            with self.assertRaises(T.Abort) as cm:
                self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor")
            self.assertIn("nothing was deleted", str(cm.exception))
            self.assertTrue(a.file)
            self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor", preview=True)     # only a look
        self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor")
        self.assertIsNone(a.file)

    def test_delete_file_refuses_a_file_another_library_lists_too(self):
        for path, size, want in (("/kr/P/p.mkv", 9, "b lists this same file"),
                                 ("/other/P/p.mkv", 9, "can't be told from here")):
            for after in ("unmonitor", "search"):
                a, b = self.lib("/kr/P/p.mkv", 9), self.lib(path, size, fid=70, item=30)
                with self.assertRaises(T.Abort) as cm:
                    self.run_act(self.two(a, b), do="delete-file", file=7, after=after)
                self.assertIn(want, str(cm.exception))
                self.assertEqual([x for x in a.sent if x[0] != "GET"], [])

    def test_delete_file_refuses_when_another_library_cannot_be_read(self):
        a, b = self.lib("/kr/P/p.mkv", 9), self.lib("/b/P/p2.mkv", 8, fid=70, item=30, fails=True)
        libs = self.two(a, b)
        for clients in (libs, {"kr": libs["kr"]}):                   # it answers with an error, or not at all
            with self.assertRaises(T.Abort) as cm:
                self.run_act(clients, do="delete-file", file=7, after="unmonitor")
            self.assertIn("b couldn't be read", str(cm.exception))
        self.assertTrue(a.file)

    def test_a_hardlink_is_a_copy_of_its_own_and_one_mount_seen_twice_is_not(self):
        d = os.path.join(self.tmp, "media")
        for x in ("kr", "b"):
            os.makedirs(os.path.join(d, x))
        with open(os.path.join(d, "kr", "p.mkv"), "w") as fh:
            fh.write("x" * 9)
        os.link(os.path.join(d, "kr", "p.mkv"), os.path.join(d, "b", "p.mkv"))
        os.symlink(os.path.join(d, "kr"), os.path.join(d, "again"))
        self.model.c["storage"] = {"path_map": {"/m": d}}
        a, b = self.lib("/m/kr/p.mkv", 9), self.lib("/m/again/p.mkv", 9, fid=70, item=30)
        with self.assertRaises(T.Abort) as cm:                       # another path, the same file once links are followed
            self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor")
        self.assertIn("lists this same file", str(cm.exception))
        b = self.lib("/m/b/p.mkv", 9, fid=70, item=30)
        self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor")
        self.assertIsNone(a.file)

    def test_delete_this_copy_needs_proof_of_two_whole_files(self):
        """what a real app would delete is the file at a's path: each refused case would have lost the only whole one"""
        d = os.path.realpath(self.folders("kr", "b"))
        seen, kr, b = d + "-disk1", d + "/kr/p-kr.mkv", d + "/b/p-b.mkv"
        os.makedirs(d + "/torrents")
        os.link(kr, d + "/torrents/x.mkv")                           # a torrent keeps a third name for the file
        os.link(kr, d + "/b/p-kr.mkv")
        open(d + "/b/none.mkv", "w").close()
        real, same = os.path.realpath, os.path.samefile
        # one folder mounted at two places: links followed or not, it has two paths and one device and inode
        mounted = lambda p: d + "/kr" + p[len(d + "/again"):] if p.startswith(d + "/again") else p   # noqa: E731
        os.symlink(d + "/kr", d + "/again")
        twice = [mock.patch.object(os.path, "realpath", lambda p, **k: p if p.startswith(d + "/again") else real(p, **k)),
                 mock.patch.object(os.path, "samefile", lambda x, y: same(mounted(x), mounted(y)))]
        two = "is another file and not this same one"
        cut = "that file is empty or not the size its app gives"
        for case, path, size, patches, want in (
                ("one folder mounted twice, and a hardlink", "/m/again/p-kr.mkv", 9, twice, "b lists this same file"),
                ("two file systems", "/disk1/kr/p-kr.mkv", 9, [other_mount(d, seen)], two),
                ("two file systems, another name", "/disk1/b/p-b.mkv", 9, [other_mount(d, seen)], None),
                ("cut short", "/m/b/p-b.mkv", 800, [], cut),
                ("empty", "/m/b/none.mkv", 0, [], cut),
                ("a folder", "/m/b", os.stat(d + "/b").st_size, [], cut),
                ("a hardlink in the other library", "/m/b/p-kr.mkv", 9, [], None),
                ("two whole files", "/m/b/p-b.mkv", 9, [], None)):
            self.model.c["storage"] = {"path_map": {"/m": d, "/disk1": seen}}
            for x in patches:
                x.start()
            try:
                for after in ("unmonitor", "search"):
                    a, o = self.lib("/m/kr/p-kr.mkv", 9), self.lib(path, size, fid=70, item=30)
                    pv = self.run_act(self.two(a, o), do="delete-file", file=7, after=after, preview=True)["preview"]
                    # Replace file… looks for a new copy: only one file in both libraries stops it
                    if want and not (after == "search" and case == "cut short"):
                        said = "what lies there now is empty or not the size" if want == cut and after == "search" else want      # 1.3.2
                        self.assertIn(said, pv["refused"], case)
                        with self.assertRaises(T.Abort) as cm:
                            self.run_act(self.two(a, o), do="delete-file", file=7, after=after)
                        self.assertIn(said, str(cm.exception), case)
                        self.assertTrue(a.file, case)
                        self.assertEqual([x for x in a.sent + o.sent if x[0] != "GET"], [], case)
                    elif after == "unmonitor":
                        self.assertEqual((pv["refused"], pv["unchecked_words"]), (None, ""), case)
                        self.run_act(self.two(a, o), do="delete-file", file=7, after=after)
                        self.assertIsNone(a.file, case)
                    else:
                        self.assertNotIn("lists", pv["refused"] or "", case)
            finally:
                for x in patches:
                    x.stop()
        self.assertTrue(os.path.exists(b))

    def test_a_file_in_a_usenet_folder_is_never_deleted(self):
        d = os.path.realpath(self.folders("kr", "b"))
        os.makedirs(d + "/sabdone/sub")
        os.makedirs(d + "/usenet")
        os.symlink(d + "/sabdone", d + "/kr/linked")
        sab = {"url": "http://sab:8080", "path_map": {"/downloads": d + "/sabdone"}}
        share = {"url": "http://sab:8080", "path_map": {"/data": d}}       # the whole share: says nothing about one file
        for path, folders, conf, no in (
                ("/m/usenet/complete/p.mkv", {}, None, True), ("/m/usenet/complete/p.mkv", {"/m": d}, None, True),
                ("/films/p.mkv", {"/films": d + "/usenet/complete", "/m": d}, None, True),
                ("/m/sabdone/p.mkv", {"/m": d}, sab, True), ("/m/kr/linked/p.mkv", {"/m": d}, sab, True),
                # a storage folder that is the client's own, or lies in it, doesn't turn the refusal off
                ("/s/p.mkv", {"/m": d, "/s": d + "/sabdone"}, sab, True), ("/s/p.mkv", {"/m": d, "/s": d + "/sabdone/sub"}, sab, True),
                ("/m/kr/p-kr.mkv", {"/m": d}, sab, False), ("/m/kr/p-kr.mkv", {"/m": d}, share, False)):
            self.model.c["storage"] = {"path_map": folders} if folders else None
            self.model.c["sab"] = conf
            for after in ("unmonitor", "search"):
                a, b = self.lib(path, 9), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30)
                pv = self.run_act(self.two(a, b), do="delete-file", file=7, after=after, preview=True)["preview"]
                self.assertEqual("in a Usenet folder" in (pv["refused"] or ""), no, (path, folders, conf))
                if no:
                    with self.assertRaises(T.Abort) as cm:
                        self.run_act(self.two(a, b), do="delete-file", file=7, after=after)
                    self.assertIn("in a Usenet folder", str(cm.exception))
                    self.assertEqual([x for x in a.sent if x[0] != "GET"], [])
        self.model.c.pop("sab")

    def test_the_apps_disagree_and_the_only_file_stays(self):
        """one real file, d/kr/Zoé.mkv, that both libraries list; what each app says of it is old, or can't be looked at"""
        d = os.path.realpath(self.folders("kr", "b"))
        one, two = "Zo\u00e9.mkv", "Zoe\u0301.mkv"
        for x in ("kr/" + one, "kr/P.mkv"):
            with open(d + "/" + x, "w") as fh:
                fh.write("x" * 9)
        if not os.path.exists(f"{d}/kr/{two}"):        # Linux keeps the two spellings apart: the other mount shows this one
            os.link(f"{d}/kr/{one}", f"{d}/kr/{two}")
        os.symlink(d + "/kr/P.mkv", d + "/b/link.mkv")
        far = other_mount(d, d + "-disk1")
        none, m, films, both = None, {"/m": d}, {"/films": d}, {"/m": d, "/films": d + "-disk1"}
        words, half = "b has a file of the same name", "Settings → General → Folders"
        for case, folders, a, asize, b, bsize, patch, want in (
                ("only the other library's folder, this size is old", films, "/m/kr/P.mkv", 8, "/films/kr/P.mkv", 9, none, "kr has no storage folder"),
                ("only this library's folder, the other size is old", m, "/m/kr/P.mkv", 9, "/films/kr/P.mkv", 8, none, "b has no storage folder"),
                ("only this library's folder, the other name is old", m, "/m/kr/P.mkv", 9, "/films/kr/Old.mkv", 8, none, "b has no storage folder"),
                ("only the other library's folder, this name is old", films, "/m/kr/Old.mkv", 8, "/films/kr/P.mkv", 9, none, "kr has no storage folder"),
                ("no size at all, no folders", none, "/m/kr/P.mkv", None, "/films/kr/P.mkv", 9, none, words),
                ("a Windows app, no folders", none, "D:\\Films\\P\\p.mkv", 9, "/films/kr/P.mkv", 9, none, "kr gives Windows paths"),
                ("no folders, another name", none, "/m/kr/P.mkv", 8, "/films/b/p-b.mkv", 9, none, "no storage folder is set"),
                ("the accent in two ways, two file systems", both, f"/m/kr/{one}", 9, f"/films/kr/{two}", 9, far, words),
                ("a symlink of another name, two file systems", both, "/m/b/link.mkv", 9, "/films/kr/P.mkv", 9, far, words),
                ("two file systems, another size on the disk", both, "/m/kr/P.mkv", 9, "/films/b/P.mkv", 5, far, False)):
            if case.startswith("two file systems"):
                with open(d + "/b/P.mkv", "w") as fh:
                    fh.write("x" * 5)
            self.model.c["storage"] = {"path_map": folders} if folders else None
            x, y = self.lib(a, asize), self.lib(b, bsize, fid=70, item=30)
            with patch or mock.patch.object(os, "getpid", os.getpid):
                pv = self.run_act(self.two(x, y), do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
                if want:
                    self.assertIn(want, pv["refused"] or "", case)
                    self.assertEqual(half in pv["refused"], "no storage folder" in want, case)
                    with self.assertRaises(T.Abort):
                        self.run_act(self.two(x, y), do="delete-file", file=7, after="unmonitor")
                    self.assertTrue(x.file, case)
                else:
                    self.assertIsNone(pv["refused"], case)

    def test_replace_file_never_takes_another_librarys_only_file(self):
        """one folder, mounted once for each library: Replace file… asks what Delete this copy… asks"""
        d = os.path.realpath(self.folders("kr", "b", "c"))
        os.rename(d + "/kr", d + "/Film")
        os.mkdir(d + "/b/Film")
        open(d + "/b/Film/none.mkv", "w").close()
        os.symlink(d, d + "-again")
        self.addCleanup(os.remove, d + "-again")
        real = os.path.realpath
        same = mock.patch.object(os.path, "realpath", lambda p, **k: p if p.startswith(d + "-again") else real(p, **k))
        far, again, disk1 = other_mount(d, d + "-disk1"), {"/m": d, "/films": d + "-again"}, {"/m": d, "/films": d + "-disk1"}
        yes, moved, half = "b lists this same file", "b still lists another name", "b has no storage folder"
        left = "b lists a file of it that isn't there, so this may be that file, renamed or moved. The missing file: old.mkv (b)."
        for case, folders, b, bsize, tmdb, patch, want in (
                ("two mounts", again, "/films/Film/p-kr.mkv", 9, 496243, same, yes),
                ("two mounts, an old size", again, "/films/Film/p-kr.mkv", 8, 496243, same, yes),
                ("two mounts, another title", again, "/films/Film/p-kr.mkv", 9, 1, same, yes),
                ("two mounts, an old name", again, "/films/Film/old.mkv", 8, 496243, same, moved),
                ("two file systems", disk1, "/films/Film/p-kr.mkv", 9, 496243, far, "b has a file of the same name"),
                ("two file systems, another title", disk1, "/films/Film/p-kr.mkv", 9, 1, far, "b has a file of the same name"),
                ("two file systems, an old name", disk1, "/films/Film/old.mkv", 9, 496243, far, moved),
                ("only this folder", {"/m": d}, "/films/Film/p-kr.mkv", 8, 496243, same, half),
                ("only this folder, an old name", {"/m": d}, "/films/Film/old.mkv", 8, 496243, same, half),
                ("only the other folder, an old name", {"/films": d}, "/films/Film/old.mkv", 8, 496243, same, "kr has no storage folder"),
                ("a real copy", again, "/films/b/p-b.mkv", 9, 496243, same, None),
                # 1.3.2: this can be its file, wherever the two folders lie (they went ahead before). Another title's file is not it
                ("the other copy went from its own folder", again, "/films/b/old.mkv", 8, 496243, same, left),
                ("the same, on another file system", disk1, "/films/b/old.mkv", 9, 496243, far, left),
                ("an empty file lies at its place", again, "/films/b/Film/none.mkv", 8, 496243, same, "what lies there now is empty"),
                ("another title, a folder of the same name, its file went", again, "/films/b/Film/old.mkv", 8, 1, same, None),
                ("another title's file went from its folder", again, "/films/b/old.mkv", 8, 1, same, None),
                # 1.2.8 (108): the size that app knows can be old too, so this can be the one file (it was "a real copy" before)
                ("the same, a folder of the same name, another size", disk1, "/films/b/Film/old.mkv", 8, 496243, far, moved),
                ("two file systems, an old name and an old size", disk1, "/films/Film/old.mkv", 5, 496243, far, moved),
                ("an old folder name", again, "/films/Film (2015)/old.mkv", 5, 496243, same, moved),
                ("an old folder name, two file systems", disk1, "/films/Film (2015)/old.mkv", 5, 496243, far, moved),
                ("a folder that went from another library's folder", again, "/films/b/Film (2015)/old.mkv", 5, 496243, same, left),
                ("a library that isn't there at all", again, "/films/uhd/Film/old.mkv", 5, 496243, same, left)):
            self.model.c["storage"] = {"path_map": folders}
            self.model.c["instances"]["c"] = {"app": "radarr", "mode": "protect"}
            for after in ("search", "unmonitor"):
                x, y, z = self.lib("/m/Film/p-kr.mkv", 9), self.lib(b, bsize, fid=70, item=30), self.lib("/m/c/p-c.mkv", 9, fid=80, item=40)
                old = y._send
                y._send = lambda m, p, body, old=old, t=tmdb: [dict(i, tmdbId=t) for i in old(m, p, body)] if p == "/movie" else old(m, p, body)
                libs = dict(self.two(x, y), c=(z, "radarr", "5.0"))
                with patch, self.subTest(case, after=after):
                    pv = self.run_act(libs, do="delete-file", file=7, after=after, preview=True)["preview"]
                    if not want:
                        self.assertIsNone(pv["refused"])
                        continue
                    self.assertIn(want, pv["refused"] or "")
                    if want == moved:                # 1.2.8 (L4-1): a scan can't find it when the title's folder has a new name
                        self.assertEqual("Set its new folder there first" in pv["refused"], "(2015)" in b, case)
                        self.assertEqual("Rescan it there first" in pv["refused"], "(2015)" not in b, case)
                    with self.assertRaises(T.Abort):
                        self.run_act(libs, do="delete-file", file=7, after=after)
                    self.assertTrue(x.file)

    def renamed(self, **kw):
        """kr's 4K file and b's own file of one movie in one folder of movies; b's folder got a new name that b doesn't
        know -> (the movies folder here, the libraries, kr's client)"""
        d = os.path.realpath(os.path.join(self.tmp, "ren"))
        shutil.rmtree(d, True)
        v = dict({"mine": "Parasite 4K/uhd.mkv", "size": 20, "old": "Parasite (2019)", "file": "hd.mkv", "listed": 9, "app": 20, "year": 2019,
                  "here": {"Parasite (2019) {tmdb-496243}/hd.mkv": 9}, "others": []}, **kw)
        for x, n in {v["mine"]: v["size"], **v["here"]}.items():
            os.makedirs(os.path.dirname(f"{d}/{x}"), exist_ok=True)
            with open(f"{d}/{x}", "w") as fh:
                fh.write("x" * n)
        self.model.c["storage"] = {"path_map": {"/m": d}}
        a, b = self.lib("/m/" + v["mine"], v["app"]), self.lib(f"/m/{v['old']}/{v['file']}", v["listed"], fid=70, item=30)
        for c, more in ((a, v["others"]), (b, [])):
            old = c._send
            c._send = lambda m, p, body, old=old, more=more: [dict(i, year=v["year"]) for i in old(m, p, body)] + more \
                if (m, p) == ("GET", "/movie") else old(m, p, body)
        return d, self.two(a, b), a

    def replace(self, libs, **kw):
        return self.run_act(libs, **dict({"do": "delete-file", "file": 7, "after": "search"}, **kw))

    def test_replace_file_finds_the_other_librarys_file_in_its_renamed_folder(self):
        """1.3.2 (opt-167)"""
        d, libs, a = self.renamed()
        pv = self.replace(libs, preview=True)["preview"]
        self.assertIsNone(pv["refused"])
        self.assertIn("b still lists an old folder for this movie. Its own file is there under the new name, Parasite (2019) {tmdb-496243}",
                      pv["found_words"])
        form = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "title": "Parasite"}
        for after, words, said in (("search", pv["found_words"], True), ("search", "", False), ("unmonitor", pv["found_words"], False)):
            page = S.act_confirm_text(dict(form, after=after), dict(pv, found_words=words))
            self.assertEqual("b still lists an old folder for this movie" in page, said, (after, words))
        self.assertIn("&lt;b&gt;", S.act_confirm_text(dict(form, after="search"), dict(pv, found_words="<b>")))
        self.replace(libs)
        self.assertEqual([x[:2] for x in a.sent if x[0] != "GET"], [("DELETE", "/moviefile/7"), ("POST", "/command")])
        # Delete this copy… would leave only a file that its app can't find: refused, and it says where that file is
        _d, libs, a = self.renamed()
        pv = self.replace(libs, after="unmonitor", preview=True)["preview"]
        self.assertIn("b doesn't know the new name of its folder yet", pv["refused"])
        self.assertIn("Parasite (2019) {tmdb-496243}", pv["refused"])
        self.assertEqual(pv["found_words"], "")
        with self.assertRaises(T.Abort):
            self.replace(libs, after="unmonitor")
        self.assertTrue(a.file)

    def test_replace_file_still_refuses_when_the_renamed_folder_is_not_certain(self):
        new, other = "Parasite (2019) {tmdb-496243}", {"id": 99, "title": "X", "tmdbId": 5, "hasFile": False}
        for case, kw in (
                ("nothing is there", {"here": {}}),
                ("this file is the other library's, its folder renamed", {"mine": new + "/hd.mkv", "size": 9, "app": 9, "here": {}}),
                ("the same, and that app knows an old size", {"mine": new + "/hd.mkv", "here": {}}),
                ("this file has the other's size", {"size": 9, "app": 9}),
                ("the same, its own app knows an old size", {"size": 9}),
                ("this file has the other's name", {"mine": "Parasite 4K/hd.mkv"}),
                ("another size there", {"here": {new + "/hd.mkv": 8}}),
                ("another name there", {"here": {new + "/new.mkv": 9}}),
                ("two folders have it", {"here": {new + "/hd.mkv": 9, "Parasite 2019/hd.mkv": 9}}),
                ("a folder that isn't called after the movie", {"here": {".recycle/hd.mkv": 9}}),
                ("the same, with the year in its name", {"here": {"Old 2019/hd.mkv": 9}}),
                ("another year", {"here": {"Parasite (1982)/hd.mkv": 9}}),
                ("no year known", {"year": 0}),
                ("both files in one folder", {"mine": new + "/uhd.mkv"}),
                ("another title has that folder", {"others": [dict(other, path="/m/" + new)]}),
                ("one that can't be looked at has that name", {"others": [dict(other, path="/far/" + new)]}),
                ("a title without a folder", {"others": [other]})):
            with self.subTest(case):
                _d, libs, a = self.renamed(**kw)
                pv = self.replace(libs, preview=True)["preview"]
                self.assertIn("b still lists another name for it", pv["refused"] or "")
                self.assertEqual(pv["found_words"], "")
                with self.assertRaises(T.Abort):
                    self.replace(libs)
                self.assertTrue(a.file)

    def test_replace_file_still_refuses_behind_a_link_or_a_list_it_cannot_read(self):
        new = "Parasite (2019) {tmdb-496243}"
        for case in ("folder", "file", "disk", "list"):
            with self.subTest(case):
                d, libs, a = self.renamed(here={new + "/hd.mkv": 9, **({"Parasite 2019/hd.mkv": 9} if case == "disk" else {})})
                stop, old, lst = mock.patch.object(os, "getpid", os.getpid), a._send, os.lstat
                if case in ("folder", "file"):
                    os.makedirs(d + "/away")
                    x = f"{d}/{new}" + ("/hd.mkv" if case == "file" else "")
                    os.rename(x, d + "/away/x")
                    os.symlink(d + "/away/x", x)
                elif case == "disk":
                    def dead(p, *r, **k):
                        if str(p).endswith("Parasite 2019/hd.mkv"):      # a second one, maybe: nobody knows
                            raise OSError(5, "Input/output error")
                        return lst(p, *r, **k)
                    stop = mock.patch.object(os, "lstat", dead)
                else:
                    a._send = lambda m, p, body, old=old: None if (m, p) == ("GET", "/movie") else old(m, p, body)
                with stop:
                    self.assertIn("b still lists another name for it", self.replace(libs, preview=True)["preview"]["refused"] or "")
                    with self.assertRaises(T.Abort):
                        self.replace(libs)
                self.assertTrue(a.file)

    def test_the_other_librarys_own_file_is_found_beside_an_old_folder_that_is_still_there(self):
        here = {"Parasite (2019) {tmdb-496243}/hd.mkv": 9, "Parasite (2019)/x.nfo": 1}
        _d, libs, a = self.renamed(here=here)
        pv = self.replace(libs, preview=True)["preview"]
        self.assertEqual((pv["refused"], "Parasite (2019) {tmdb-496243}" in pv["found_words"]), (None, True))
        self.assertIn("b doesn't know the new name of its folder yet", self.replace(libs, after="unmonitor", preview=True)["preview"]["refused"])
        self.replace(libs)
        self.assertIsNone(a.file)
        # its file is where b lists it: nothing to look for, whatever lies beside it
        d, libs, a = self.renamed(here=dict(here, **{"Parasite (2019)/hd.mkv": 9}))
        pv = self.replace(libs, preview=True)["preview"]
        self.assertEqual((pv["refused"], pv["found_words"]), (None, ""))
        shutil.rmtree(d + "/Parasite (2019) {tmdb-496243}")
        self.assertIsNone(T.renamed_home(T._storage_conf(self.model), "/m/Parasite 4K/uhd.mkv", {
            "title": "Parasite", "year": 2019, "path": "/m/Parasite (2019)"}, ("/m/Parasite (2019)/hd.mkv", 9), [], {}))

    def test_the_other_librarys_file_stays_when_its_old_folder_is_not_empty(self):
        """1.3.2: one file that both list; its folder got a new name, and b's old folder still has something in it"""
        new, left = "Parasite (2019) {tmdb-496243}/", "b lists a file of it that isn't there, so this may be that file, renamed or moved"
        for name in ("hd.mkv", "new.mkv", "Sub/new.mkv"):        # the file got a new name too, or lies deeper
            for size in (9, 20):                                 # b can list an old size
                with self.subTest(name, size=size):
                    _d, libs, a = self.renamed(mine=new + name, size=size, app=size, here={"Parasite (2019)/x.nfo": 1})
                    old, top = a._send, "/m/" + new.rstrip("/")
                    a._send = lambda m, p, body, old=old, top=top: dict(old(m, p, body), path=top) if (m, p) == ("GET", "/movie/12") else old(m, p, body)
                    self.assertIn(left, self.replace(libs, preview=True)["preview"]["refused"] or "")
                    with self.assertRaises(T.Abort):
                        self.replace(libs)
                    self.assertTrue(a.file)
                    with mock.patch.object(T, "connect", lambda *x, libs=libs, **k: libs):      # Replace corrupt file… asks this
                        self.assertIn(left, T.file_delete_check(self.model, a, "kr", "radarr", a.get("/movie/12"), a.file)["refused"])

    def test_the_other_librarys_episode_stays_when_its_old_folder_is_not_empty(self):
        """1.3.2: the same for a series, whose files lie in season folders (Replace file…, Replace corrupt file…, Remove this fake…)"""
        d = os.path.realpath(os.path.join(self.tmp, "tv"))
        new, old = "Show (2019) {tvdb-1}", "Show (2019)"
        for x in (f"{new}/Season 01/e1.mkv", f"{old}/Season 01/e1.nfo", "Other (2001)/Season 01/x.mkv", "far/Show 4K/Season 01/e1.mkv"):
            os.makedirs(os.path.dirname(f"{d}/{x}"), exist_ok=True)
            with open(f"{d}/{x}", "w") as fh:
                fh.write("x" * 9)
        self.model.c["storage"] = {"path_map": {"/m": d}}
        self.model.c["instances"] = {"kr": {"app": "sonarr", "mode": "protect"}, "b": {"app": "sonarr", "mode": "protect"}}
        for mine, listed, size, tvdb, want in (
                (f"{new}/Season 01/e1.mkv", "Season 01/e1.mkv", 9, 1, True), (f"{new}/Season 01/e1.mkv", "Season 01/old.mkv", 9, 1, True),
                (f"{new}/Season 01/e1.mkv", "Season 01/old.mkv", 5, 1, True), (f"{new}/Season 01/e1.mkv", "Season 1/old.mkv", 5, 1, True),
                (f"{new}/Season 01/e1.mkv", "old.mkv", 5, 1, True),
                (f"{new}/Season 01/e1.mkv", "Season 01/old.mkv", 5, 2, False),            # another series
                ("far/Show 4K/Season 01/e1.mkv", "Season 01/old.mkv", 5, 1, True)):        # wherever this file lies
            it = {"id": 12, "title": "Show", "tvdbId": 1, "path": "/m/" + mine.split("/Season")[0]}
            o = {"id": 30, "title": "Show", "tvdbId": tvdb, "path": f"/m/{old}", "statistics": {"episodeFileCount": 1}}
            cli = mock.Mock(get=lambda p, o=o, f={"id": 70, "seriesId": 30, "path": f"/m/{old}/{listed}", "size": size}: [o] if p == "/series" else [f])
            with mock.patch.object(T, "connect", lambda *x, cli=cli, **k: {"b": (cli, "sonarr", "4.0")}):
                for replace in (True, False):
                    why = T.file_delete_check(self.model, mock.Mock(), "kr", "sonarr", it, {"id": 7, "path": "/m/" + mine, "size": 9}, replace=replace)["refused"]
                    self.assertEqual("so this may be that file, renamed or moved" in why if want else not why, True, (mine, listed, size, tvdb, why))

    def test_the_same_title_wherever_its_missing_file_was(self):
        """1.3.2: one file. b lists it in an older folder, which has another name, another spelling, another letter's folder or another root. The one-file
        deletes and Leaving Soon ask the same: is a file of the same title not at its place?"""
        d = os.path.realpath(os.path.join(self.tmp, "any"))
        for app, sub, key in (("radarr", "", "tmdb"), ("sonarr", "Season 01/", "tvdb")):
            for mine, old in (("r1/Made UP (2019)", "r1/Made Up (2019)"), ("r1/Caf\u00e9 (2019)", "r1/Cafe\u0301 (2019)"), ("r2/New (2019)", "r1/Made Up (2019)"),
                              ("r1/N/New (2019)", "r1/M/Made Up (2019)")):
                for left in (True, False):
                    shutil.rmtree(d, True)
                    self.model.c["storage"] = {"path_map": {"/m": d}}
                    for x in (f"{mine}/{sub}new.mkv", *([f"{old}/x.nfo"] if left else ())):
                        os.makedirs(os.path.dirname(f"{d}/{x}"), exist_ok=True)
                        with open(f"{d}/{x}", "w") as fh:
                            fh.write("x" * 9)
                    rec = {"id": 70, "path": f"/m/{old}/{sub}own.mkv", "size": 8}
                    o = {"id": 30, "title": "Made Up", key + "Id": 5, "path": "/m/" + old, "hasFile": True, "statistics": {"episodeFileCount": 1}}
                    cli = mock.Mock(get=lambda p, rec=rec: [rec])
                    it = {"id": 12, "title": "Made Up", key + "Id": 5, "path": "/m/" + mine}
                    f = {"id": 7, "path": f"/m/{mine}/{sub}new.mkv", "size": 9}
                    # a Mac's disk can take both spellings for one folder: then a scan there finds the file, and nothing is forgotten
                    one = os.path.isdir(f"{d}/{old}") and os.path.samefile(f"{d}/{old}", f"{d}/{mine}")
                    warned = "Rescan it there first" if one else "forget the file, and then this delete goes ahead"      # S1: what an early scan does
                    with self.subTest(app=app, mine=mine, left=left):
                        for other, want in ((o, True), (dict(o, **{key + "Id": 0}), True)):      # without an id it can be the same title
                            with mock.patch.object(T, "others_now", lambda *a, other=other: ({"b": (cli, app, [other])}, [])):
                                for replace in (True, False):
                                    why = T.file_delete_check(self.model, mock.Mock(), "kr", app, it, f, replace=replace)["refused"]
                                    self.assertIn("own.mkv", why)
                                    self.assertIn("Refresh & Scan on the title", why)
                                    self.assertIn(warned, why)
                            why = T.folder_delete_refusal(self.model, "/m/" + mine, {"b": (cli, app, [other])}, [], key=key + ":5")
                            self.assertIn(warned, why)
                        # this title has no id: nobody knows which of b's it is
                        with mock.patch.object(T, "others_now", lambda *a: ({"b": (cli, app, [o])}, [])):
                            self.assertIn("so nobody can tell whether b has it too", T.file_delete_check(
                                self.model, mock.Mock(), "kr", app, dict(it, **{key + "Id": None}), f)["refused"])
                        # another title with the same lost file doesn't hold it, as far as its folder has another name
                        if "New" in mine:
                            self.assertEqual(T.folder_delete_refusal(self.model, "/m/" + mine, {"b": (cli, app, [o])}, [], key=key + ":6"), "")

    def test_leaving_soon_asks_for_every_file_of_the_same_title(self):
        """1.3.2: one that is there lets it go; missing, empty, or one that nobody can look for doesn't"""
        d = os.path.realpath(os.path.join(self.tmp, "ls2"))
        for x, n in (("r1/New/new.mkv", 9), ("r2/Own/own.mkv", 8), ("r2/Own/empty.mkv", 0), ("r2/Own/other.mkv", 5)):
            os.makedirs(os.path.dirname(f"{d}/{x}"), exist_ok=True)
            with open(f"{d}/{x}", "w") as fh:
                fh.write("x" * n)
        for maps, name, size, want in (({"/m": d}, "own.mkv", 8, ""), ({"/m": d}, "own.mkv", 800, ""), ({"/m": d}, "gone.mkv", 8, "The missing file: gone.mkv (b)"),
                                       ({"/m": d}, "empty.mkv", 8, "The missing file: empty.mkv (b)"), ({"/m": d}, "other.mkv", 9, "The missing file: other.mkv (b)"),
                                       ({"/m/r1": d + "/r1"}, "own.mkv", 8, "nobody can look"), ({"/m/r2": d + "/r2"}, "own.mkv", 8, "nobody can look"),
                                       (None, "own.mkv", 8, "nobody can look")):
            self.model.c["storage"] = {"path_map": maps} if maps else None
            o = {"id": 30, "title": "P", "tmdbId": 5, "path": "/m/r2/Own", "hasFile": True, "movieFile": {"id": 70, "path": "/m/r2/Own/" + name, "size": size}}
            for app_has, key in ((o, "tmdb:5"), (dict(o, tmdbId=0), "tmdb:5"), (o, "tmdb:6"), (o, "tvdb:5")):
                got = T.folder_delete_refusal(self.model, "/m/r1/New", {"b": (None, "radarr", [app_has])}, [], key=key)
                self.assertEqual(want in got and bool(got) == bool(want) if key == "tmdb:5" else not got, True, (maps, name, size, key, got))
        self.model.c["storage"] = {"path_map": {"/m": d}}
        os.symlink(d + "/r1/New/new.mkv", d + "/r2/Own/link.mkv")                 # there by name, and the file is the one in this folder
        o["movieFile"] = {"id": 70, "path": "/m/r2/Own/link.mkv", "size": 9}
        self.assertIn("only a link to one in this folder", T.folder_delete_refusal(self.model, "/m/r1/New", {"b": (None, "radarr", [o])}, [], key="tmdb:5"))
        bad = {"b": (mock.Mock(get=lambda p: None), "radarr", [{"id": 30, "title": "P", "tmdbId": 5, "path": "/m/r2/Own", "hasFile": True}])}
        self.assertIn("b couldn't be read", T.folder_delete_refusal(self.model, "/m/r1/New", bad, [], key="tmdb:5"))

    def test_a_folder_that_is_not_known_here_is_checked_before_a_scan(self):
        """1.3.2 (S1): b's folder has no storage folder, and a file of its size lies in this one"""
        d = os.path.realpath(os.path.join(self.tmp, "far"))
        os.makedirs(d + "/P")
        with open(d + "/P/new.mkv", "w") as fh:
            fh.write("x" * 9)
        self.model.c["storage"] = {"path_map": {"/m": d}}
        o = {"id": 30, "title": "P", "tmdbId": 5, "path": "/other/P", "hasFile": True, "movieFile": {"id": 70, "path": "/other/P/own.mkv", "size": 9}}
        why = T.folder_delete_refusal(self.model, "/m/P", {"b": (None, "radarr", [o])}, [], key="tmdb:5")
        self.assertIn("seen through a second mount. Check its folder there first (Edit → Path). Press Refresh & Scan", why)
        self.assertIn("forget the file, and then this delete goes ahead", why)

    def test_a_library_on_windows_is_told_what_can_work(self):
        """1.3.2 (S2): no storage folder can cover its paths, so "set the folder" would never end the refusal"""
        d = os.path.realpath(os.path.join(self.tmp, "win"))
        os.makedirs(d + "/P")
        with open(d + "/P/p.mkv", "w") as fh:
            fh.write("x" * 9)
        win, unix = ("D:\\Films\\P", "D:\\Films\\P\\"), ("/m/P", "/m/P/")
        share = ("\\\\nas\\Films\\P", "\\\\nas\\Films\\P\\")
        for maps in ({"/m": d}, None):
            self.model.c["storage"] = {"path_map": maps} if maps else None
            for mine, theirs, who in ((unix, win, "b gives"), (unix, share, "b gives"), (win, ("/n/P", "/n/P/"), "kr gives"), (win, share, "kr, b give")):
                for name in ("p.mkv", "q.mkv"):
                    with self.subTest(maps=bool(maps), mine=mine[0], theirs=theirs[0], name=name):
                        o = {"id": 30, "title": "P", "tmdbId": 5, "path": theirs[0], "hasFile": True, "movieFile": {"id": 70, "path": theirs[1] + name, "size": 8}}
                        with mock.patch.object(T, "others_now", lambda *a, o=o: ({"b": (mock.Mock(), "radarr", [o])}, [])):
                            for copy in (False, True):
                                why = T.file_delete_check(self.model, mock.Mock(), "kr", "radarr", {"id": 12, "title": "P", "tmdbId": 5, "path": mine[0]},
                                                          {"id": 7, "path": mine[1] + "p.mkv", "size": 9}, copy=copy)["refused"]
                                self.assertIn(who + " Windows paths, which no storage folder can cover" if who != "b gives" else "b gives Windows paths", why)
                                self.assertIn("delete it in Radarr or Sonarr", why)
                                self.assertNotIn("Settings", why)
                        if mine is unix:
                            o["path"] = o["path"][:-1] + "Other"          # a folder of another name: only the title is the same
                            why = T.folder_delete_refusal(self.model, mine[0], {"b": (None, "radarr", [o])}, [], key="tmdb:5")
                            self.assertIn("b gives Windows paths, which no storage folder can cover", why)
                            self.assertIn("delete the title in Radarr or Sonarr", why)

    def test_leaving_soon_keeps_a_series_whose_old_folder_is_not_empty(self):
        """its own check (folder_delete_refusal) looks at the titles' folders, so a season folder hides nothing"""
        d = os.path.realpath(os.path.join(self.tmp, "ls"))
        for x in ("Show (2019) {tvdb-1}/Season 01/e1.mkv", "Show (2019)/Season 01/e1.nfo"):
            os.makedirs(os.path.dirname(f"{d}/{x}"), exist_ok=True)
            with open(f"{d}/{x}", "w") as fh:
                fh.write("x" * 9)
        self.model.c["storage"] = {"path_map": {"/m": d}}
        for name in ("e1.mkv", "old.mkv"):
            for size in (9, 5):
                o = {"id": 30, "title": "Show", "tvdbId": 1, "path": "/m/Show (2019)", "statistics": {"episodeFileCount": 1}}
                cli = mock.Mock(get=lambda p, n=name, s=size: [{"id": 70, "seriesId": 30, "path": "/m/Show (2019)/Season 01/" + n, "size": s}])
                self.assertIn("under a new name", T.folder_delete_refusal(self.model, "/m/Show (2019) {tvdb-1}", {"b": (cli, "sonarr", [o])}, [], key="tvdb:1"))

    def test_only_replace_file_looks_in_a_renamed_folder(self):
        """Replace corrupt file… and Remove this fake… ask as before, and a third library that can't be read still stops it"""
        _d, libs, a = self.renamed()
        it, f = a.get("/movie/12"), a.get("/moviefile/7")
        with mock.patch.object(T, "connect", lambda *x, **k: libs):
            self.assertIn("b still lists another name", T.file_delete_check(self.model, a, "kr", "radarr", it, f)["refused"])
            self.assertEqual(T.file_delete_check(self.model, a, "kr", "radarr", it, f, replace=True)["refused"], "")
            self.model.c["instances"]["c"] = {"app": "radarr", "mode": "protect"}
            self.assertIn("c couldn't be read", T.file_delete_check(self.model, a, "kr", "radarr", it, f, replace=True)["refused"])

    def test_the_same_file_under_another_title_through_a_second_mount(self):
        """b lists kr's file for another title id, c has a real copy: deleting it would take b's file"""
        d = os.path.realpath(self.folders("kr", "c"))
        os.symlink(d, d + "-again")
        self.addCleanup(os.remove, d + "-again")
        real = os.path.realpath
        self.model.c["storage"] = {"path_map": {"/m": d, "/films": d + "-again"}}
        a, b, c = self.lib("/m/kr/p-kr.mkv", 9), self.lib("/films/kr/p-kr.mkv", 9, fid=70, item=30), self.lib("/m/c/p-c.mkv", 9, fid=80, item=40)
        old = b._send

        def other_id(m, p, body):
            r = old(m, p, body)
            return [dict(x, tmdbId=1) for x in r] if p == "/movie" else r
        b._send = other_id
        libs = dict(self.two(a, b), c=(c, "radarr", "5.0"))
        self.model.c["instances"]["c"] = {"app": "radarr", "mode": "protect"}
        with mock.patch.object(os.path, "realpath", lambda p, **k: p if p.startswith(d + "-again") else real(p, **k)):
            pv = self.run_act(libs, do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
        self.assertIn("b lists this same file", pv["refused"])

    def test_a_disk_that_does_not_answer_is_not_a_missing_file(self):
        d = os.path.realpath(self.folders("kr", "b"))
        self.model.c["storage"] = {"path_map": {"/m": d}}
        st = os.stat

        def dead(p, *a, **k):
            if str(p).startswith(d + "/b"):
                raise OSError(5, "Input/output error")
            return st(p, *a, **k)
        for gone in (False, True):
            if gone:
                os.remove(d + "/b/p-b.mkv")
            a, b = self.lib("/m/kr/p-kr.mkv", 9), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30)
            with mock.patch.object(os, "stat", st if gone else dead):
                pv = self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
            self.assertIn("isn't on the disk here" if gone else "can't be read here just now", pv["refused"])
            self.assertNotIn("Refresh", pv["refused"])            # a scan while a disk is away makes the app forget the file

    def test_a_folder_another_library_uses_through_a_second_mount_stays(self):
        """Leaving Soon's delete takes the whole folder"""
        d = os.path.realpath(self.folders("kr", "b"))
        for x in ("kr", "b"):
            os.makedirs(f"{d}/{x}/P")
            os.rename(f"{d}/{x}/p-{x}.mkv", f"{d}/{x}/P/p.mkv")
        os.truncate(d + "/b/P/p.mkv", 8)
        os.makedirs(d + "/kr/P/Sub")
        os.link(d + "/kr/P/p.mkv", d + "/kr/P/Sub/s.mkv")
        os.symlink(d, d + "-again")
        self.addCleanup(os.remove, d + "-again")
        real = os.path.realpath
        same = mock.patch.object(os.path, "realpath", lambda p, **k: p if p.startswith(d + "-again") else real(p, **k))
        self.model.c["storage"] = {"path_map": {"/m": d, "/films": d + "-again", "/disk1": d + "-disk1"}}
        for path, size, patch, want in (
                ("/films/kr/P", 9, same, "b keeps its files of P in the same folder"),
                ("/disk1/kr/P", 9, other_mount(d, d + "-disk1"), "b may keep its files of P in the same folder"),
                ("/disk1/kr/P", 5, other_mount(d, d + "-disk1"), "b may keep its files of P in the same folder"),      # an old size
                ("/disk1/kr", 9, other_mount(d, d + "-disk1"), "b may keep"), ("/disk1/kr/P/Sub", 9, other_mount(d, d + "-disk1"), "b may keep"),
                ("/nowhere/P", 9, same, "b may keep"), ("/nowhere/Q", 9, same, ""),
                ("/disk1/b/P", 8, other_mount(d, d + "-disk1"), ""), ("/films/b/P", 8, same, ""), ("/m/b/P", 8, same, "")):
            o = {"id": 3, "title": "P", "path": path, "hasFile": True, "movieFile": {
                "id": 1, "path": path + {"/disk1/kr": "/P/p.mkv", "/disk1/kr/P/Sub": "/s.mkv"}.get(path, "/p.mkv"), "size": size}}
            with patch:
                got = T.folder_delete_refusal(self.model, "/m/kr/P", {"b": (None, "radarr", [o])}, [])
            self.assertEqual(got[:len(want)] if want else got, want, path)

    def test_an_odd_answer_is_not_no_files(self):
        """the other library uses the same file, and its app answers the question for its files with nothing"""
        self.model.c["storage"] = None
        for bad in (None, {}, [], [None], [{"id": 70, "movieId": 30, "path": "/m/kr/P/p.mkv", "size": 9}]):
            a, b = self.lib("/m/kr/P/p.mkv", 9), self.lib("/m/kr/P/p.mkv", 9, fid=70, item=30)
            old = b._send
            b._send = lambda m, p, body, old=old, bad=bad: bad if p.startswith("/moviefile?") else \
                [{k: v for k, v in x.items() if k != "movieFile"} for x in old(m, p, body)] if p == "/movie" else old(m, p, body)
            want = "b lists this same file" if bad and bad[0] else "b couldn't be read just now"
            for after in ("search", "unmonitor"):
                pv = self.run_act(self.two(a, b), do="delete-file", file=7, after=after, preview=True)["preview"]
                self.assertIn(want, pv["refused"] or "", (bad, after))
                with self.assertRaises(T.Abort):
                    self.run_act(self.two(a, b), do="delete-file", file=7, after=after)
                self.assertTrue(a.file)
            for app, o in (("radarr", {"hasFile": True}), ("sonarr", {"statistics": {"episodeFileCount": 1}})):
                got = T.folder_delete_refusal(self.model, "/m/kr/P", {"b": (mock.Mock(get=lambda p, bad=bad: bad), app, [
                    dict(o, id=30, title="P", path="/m/kr/P")])}, [])
                self.assertIn("in the same folder" if bad and bad[0] else "b couldn't be read", got, (bad, app))
        # its list of titles too; a title without a file is still no copy, and nothing to refuse Replace file… for
        for bad, want in (({}, True), (None, True), ([None], True), ([], False)):
            a, b = self.lib("/m/kr/P/p.mkv", 9), self.lib("/m/b/P/p2.mkv", 8, fid=70, item=30)
            old = b._send
            b._send = lambda m, p, body, old=old, bad=bad: bad if p == "/movie" else old(m, p, body)
            pv = self.run_act(self.two(a, b), do="delete-file", file=7, after="search", preview=True)["preview"]
            self.assertEqual("b couldn't be read" in (pv["refused"] or ""), want, bad)

    def test_a_folder_whose_file_got_a_new_name_stays_too(self):
        """Leaving Soon: the other library uses the same folder, and still lists its file under the old name"""
        d = os.path.realpath(self.folders("kr"))
        os.makedirs(d + "/kr/P/Season 1")
        os.rename(d + "/kr/p-kr.mkv", d + "/kr/P/Season 1/new.mkv")
        os.symlink(d, d + "-again")
        self.addCleanup(os.remove, d + "-again")
        real = os.path.realpath
        same = mock.patch.object(os.path, "realpath", lambda p, **k: p if p.startswith(d + "-again") else real(p, **k))
        self.model.c["storage"] = {"path_map": {"/m": d, "/films": d + "-again", "/disk1": d + "-disk1", "/other": d}}
        far = other_mount(d, d + "-disk1")
        for path, size, patch, want in (("/m/kr/P", 9, same, True), ("/films/kr/P", 9, same, True), ("/films/kr/P", 8, same, True),
                                        ("/other/kr/P", 8, same, True),              # one mount, another path in the app
                                        ("/disk1/kr/P", 9, far, True), ("/nowhere/P", 9, same, True),
                                        # 1.2.8 (108): with an old size too. Two apps that each call another folder "/m" can't be
                                        # told from that, so they are refused as well (they weren't before)
                                        ("/m/kr/P", 5, same, True), ("/disk1/kr/P", 5, far, True), ("/nowhere/P", 5, same, False),
                                        ("/nowhere/P", 0, same, False),
                                        # the title's folder got a new name too, or the whole library isn't there
                                        ("/films/kr/P (2015)", 5, same, True), ("/disk1/kr/P (2015)", 5, far, True),
                                        ("/films/uhd/P (2015)", 5, same, False)):
            o = {"id": 3, "title": "P", "tmdbId": 5, "path": path, "hasFile": True,
                 "movieFile": {"id": 1, "path": path + "/old.mkv", "size": size}}
            with patch:
                got = T.folder_delete_refusal(self.model, "/m/kr/P", {"b": (None, "radarr", [o])}, [], key="tmdb:5")
                other = T.folder_delete_refusal(self.model, "/m/kr/P", {"b": (None, "radarr", [o])}, [], key="tmdb:6")
            self.assertEqual("may keep its files" in other, want and "(2015)" not in path, path)     # another title's lost folder
            # 1.2.8 (L4-1): a scan of the title's old folder finds nothing, and then nothing refuses any more
            self.assertEqual("Rescan it there first" in got, want and "(2015)" not in path and "nowhere" not in path, (path, got))
            self.assertEqual("Check its folder there first (Edit → Path). Press" in got, want and "nowhere" in path, (path, got))     # 1.3.2: not seen from here
            self.assertEqual("Set its new folder there first (Edit → Path). Press" in got, want and "(2015)" in path, (path, got))
            self.assertEqual("If b means another folder by this path, delete the title in Radarr" in got, path == "/m/kr/P", (path, got))
            self.assertEqual("may keep its files of P in the same folder" in got, want, (path, size, got))

    def test_an_old_folder_that_is_still_there(self):
        """1.2.8 (L4-1): the title's folder, or a season's, got a new name, and something was left in the old one"""
        d = os.path.realpath(self.folders("kr"))
        for x in ("/kr/P/Season 01", "/kr/P/Season 1", "/kr/P (2015)", "/uhd/P (2015)", "/kr/P/Old P"):
            os.makedirs(d + x)
        os.rename(d + "/kr/p-kr.mkv", d + "/kr/P/Season 01/new.mkv")
        self.model.c["storage"] = {"path_map": {"/m": d, "/disk1": d + "-disk1"}}
        set_it, far = "Set its new folder there first (Edit → Path). Press Refresh & Scan on the title there only once", other_mount(d, d + "-disk1")
        for path, name, key, patch, want in (("/m/kr/P (2015)", "old.mkv", "tmdb:5", None, set_it), ("/m/kr/P (2015)", "old.mkv", "tmdb:6", None, None),
                                             ("/m/uhd/P (2015)", "old.mkv", "tmdb:5", None, "The missing file: old.mkv (b)"),     # 1.3.2: wherever it lies
                                             ("/m/uhd/P (2015)", "old.mkv", "tmdb:6", None, None),       # another title
                                             ("/disk1/uhd/P (2015)", "old.mkv", "tmdb:5", far, set_it),   # nothing tells on two disks
                                             ("/m/kr/P/Old P", "old.mkv", "tmdb:5", None, set_it),        # a scan in there finds nothing
                                             ("/m/kr/P/Gone", "old.mkv", "tmdb:5", None, set_it),
                                             ("/m/kr", "P/old.mkv", "tmdb:5", None, "Rescan it there first")):
            o = {"id": 3, "title": "P", "tmdbId": 5, "path": path, "hasFile": True, "movieFile": {"id": 1, "path": f"{path}/{name}", "size": 9}}
            with patch or mock.patch.object(os, "getpid", os.getpid):
                got = T.folder_delete_refusal(self.model, "/m/kr/P", {"b": (None, "radarr", [o])}, [], key=key)
            self.assertEqual((want or "") in got and bool(got), bool(want), (path, key, got))
        with open(d + "/kr/P (2015)/old.mkv", "w") as fh:              # its own file is there: two copies
            fh.write("x")
        o.update(path="/m/kr/P (2015)", movieFile={"id": 1, "path": "/m/kr/P (2015)/old.mkv", "size": 1})
        self.assertEqual(T.folder_delete_refusal(self.model, "/m/kr/P", {"b": (None, "radarr", [o])}, [], key="tmdb:5"), "")
        sc = T._storage_conf(self.model)
        for old, top, want in (("/m/kr/P/Season 1/old.mkv", "/m/kr/P", "moved"), ("/m/kr/P/Season 1/old.mkv", None, "gone"),
                               ("/m/kr/P/Season 9/old.mkv", "/m/kr/P", "moved"), ("/m/kr/P (2015)/x.mkv", "/m/kr/P (2015)", "gone"),
                               ("/m/kr/P (2014)/Season 1/old.mkv", "/m/kr/P (2014)", "refiled")):
            self.assertEqual(T.same_file(sc, ("/m/kr/P/Season 01/new.mkv", 9), (old, 9), top), want, (old, top))

    def test_a_copy_nobody_can_tell_from_this_file_is_not_one(self):
        """the library's own file can't be seen here (its folder isn't mounted): the same name may be the same file"""
        d = self.folders("b")
        self.model.c["storage"] = {"path_map": {"/m": d}}
        for path, want in (("/m/gone/P-B.mkv", True), ("/m/gone/other.mkv", False)):
            a, b = self.lib(path, 8), self.lib("/m/b/p-b.mkv", 9, fid=70, item=30)
            pv = self.run_act(self.two(a, b), do="delete-file", file=7, after="unmonitor", preview=True)["preview"]
            self.assertEqual("nothing here proves" in (pv["refused"] or ""), want, path)

    def test_delete_file_with_no_recycle_bin_needs_the_tick(self):
        recs = {"/moviefile/7": {"id": 7, "movieId": 12, "relativePath": "Parasite.mkv"},
                "/movie/12": {"id": 12, "title": "Parasite", "monitored": True},
                "/config/mediamanagement": {"recycleBin": ""}}
        c = client(safe=False)
        c._send = lambda m, p, d: c.sent.append((m, p, json.loads(d) if d else None)) or \
            (json.loads(json.dumps(recs.get(p))) if m == "GET" else {})
        with self.assertRaises(T.Abort) as cm:
            self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search")
        self.assertIn("no Recycle Bin", str(cm.exception))
        self.assertEqual([x for x in c.sent if x[0] != "GET"], [])
        self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search", understood=True)
        self.assertIn(("DELETE", "/moviefile/7", None), c.sent)

    def test_queue_remove_checks_the_title(self):
        c = client(safe=False)
        rec = {"id": 3, "movieId": 12, "protocol": "usenet", "title": "Parasite.NZB"}
        recs = {"/queue/details?movieId=12": [rec], "/queue/details": [rec]}
        c._send = lambda m, p, d: c.sent.append((m, p, d)) or (recs.get(p) if m == "GET" else {})
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, blocklist=True)
        self.assertIn("stays in the download client: remove it there", res["message"])
        self.assertEqual([x[1] for x in c.sent if x[0] == "DELETE"],
                         ["/queue/3?removeFromClient=false&blocklist=false&skipRedownload=false&changeCategory=false"])
        with self.assertRaises(T.Abort):
            self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3, item=13)
        rec["downloadClient"] = "NZBGet"                        # 1.3.0 (words-10): by the name the app has for it
        self.assertIn("stays in NZBGet: remove it there",
                      self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-remove", queue=3)["message"])


class OldButton(Act):
    """1.2.8: a row from before its library pointed to another app, or before that app was set up again: the same numbers,
    another title's file"""

    def setUp(self):
        super().setUp()
        self.recs = {"/moviefile/7": {"id": 7, "movieId": 12, "relativePath": "Heat.1995.mkv", "path": "D:\\films\\Heat.1995.mkv", "size": 8},
                     "/movie/12": {"id": 12, "title": "Heat", "year": 1995, "monitored": True, "tmdbId": 1, "path": "/kr/Heat"},
                     "/config/mediamanagement": {"recycleBin": "/data/.recycle"}}
        self.c = client(safe=False)
        self.c._send = lambda m, p, d: self.c.sent.append((m, p)) or (json.loads(json.dumps(self.recs.get(p))) if m == "GET" else {})

    def press(self, **kw):
        self.c.sent.clear()
        return self.run_act({"kr": (self.c, "radarr", "5.0")}, do="delete-file", file=7, **dict({"after": "search", "title": "Heat"}, **kw))

    def writes(self):
        return [x for x in self.c.sent if x[0] != "GET"]

    def test_another_file_under_the_number_is_refused(self):
        for after in ("search", "unmonitor"):
            for was in ("Parasite.2019.mkv", "heat.1995.mkv", "Heat.1995.mkv.bak", "", " "):
                with self.assertRaises(T.Abort) as e:
                    self.press(fname=was, after=after)
                self.assertIn("Nothing was deleted", str(e.exception))
                self.assertEqual(self.writes(), [])
                pv = self.press(fname=was, after=after, preview=True)["preview"]
                self.assertEqual((list(pv), self.writes()), (["refused"], []))
        self.assertIn("is another file now (Heat.1995.mkv), not Parasite.2019.mkv", self.press(fname="Parasite.2019.mkv", preview=True)["preview"]["refused"])

    def test_a_file_without_a_name_is_refused(self):
        self.recs["/moviefile/7"].update(relativePath="", path=None)
        with self.assertRaises(T.Abort) as e:
            self.press(fname="Heat.1995.mkv")
        self.assertIn("can't be read", str(e.exception))
        self.assertEqual(self.writes(), [])

    def test_the_file_the_row_named_goes(self):
        """whatever its folder is called and whichever slash the app writes"""
        for rel in ("Heat.1995.mkv", "Old folder/Heat.1995.mkv", "Old\\folder\\Heat.1995.mkv", None):
            self.recs["/moviefile/7"]["relativePath"] = rel
            self.press(fname="Heat.1995.mkv")
            self.assertEqual(self.writes(), [("DELETE", "/moviefile/7"), ("POST", "/command")], rel)

    def test_the_confirm_the_journal_and_the_message_name_the_live_title(self):
        pv = self.press(fname="Heat.1995.mkv", preview=True)["preview"]
        self.assertEqual((pv["title"], pv["path"]), ("Heat (1995)", "Heat.1995.mkv"))
        form = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "title": "Parasite", "path": "old/Parasite.mkv", "after": "search"}
        h = str(S.act_confirm_text(form, dict(pv, title="Heat <1995>")))
        self.assertIn("<b>Heat &lt;1995&gt;</b>, <code>Heat.1995.mkv</code>", h)
        self.assertNotIn("old/Parasite.mkv", h)
        self.assertIn("<code>old/Parasite.mkv</code>", str(S.act_confirm_text(form, None)))      # nothing read: the row's own
        self.assertIn("deleted the file of Heat ", self.press(fname="Heat.1995.mkv", title="Heat (1995)")["message"])

    def refused(self, was, live="Heat", **kw):
        """the press and its preview: is it refused, and was nothing sent"""
        self.recs["/movie/12"]["title"] = live
        pv = self.press(fname="Heat.1995.mkv", title=was, preview=True, **kw)["preview"]
        if list(pv) != ["refused"]:
            self.press(fname="Heat.1995.mkv", title=was, understood=True, **kw)
            self.assertIn(("DELETE", "/moviefile/7"), self.writes(), was)
            return False
        with self.assertRaises(T.Abort) as e:
            self.press(fname="Heat.1995.mkv", title=was, understood=True, **kw)
        self.assertIn("Nothing was deleted", str(e.exception))
        self.assertEqual(self.writes(), [])
        return True

    def test_another_title_with_a_file_of_the_same_name_is_refused(self):
        for was, live in (("Parasite", "Heat"), ("Parasite (1995)", "Heat"), ("Split", "It"), ("Heat 2", "Heat"), ("Heat", "Heat 2"),
                          ("The Heat (1995)", "Heat"), ("Heat (2019)", "Heat"), ("Heat (2019) · S01E02", "Heat"), ("Heat (1995) in films", "Heat"), ("Heat", ""), ("#12", "Heat")):
            with self.subTest(was=was, live=live):
                self.assertTrue(self.refused(was, live))

    def test_a_title_the_app_does_not_say_is_refused_as_that(self):
        self.recs["/movie/12"]["title"] = ""
        for was in ("Heat", "Heat (1995)"):
            self.assertIn("The title under that number can't be read", self.press(fname="Heat.1995.mkv", title=was, preview=True)["preview"]["refused"])
        self.assertIn("can't be read", T.not_that_title(None, "", "kr"))

    def test_the_same_title_goes_whatever_the_row_adds_to_it(self):
        long = "Heat " * 30 + "end"
        for was, live in (("Heat", "Heat"), ("Heat (1995)", "Heat"), ("Heat (1995) in kr", "Heat"), ("Heat in kr", "Heat"),
                          ("Heat · S01E02", "Heat"), ("Heat (1995) · S01E02", "Heat"), ("Heat S01", "Heat"), ("Heat Specials", "Heat"),
                          ("Made in kr", "Made in kr"), ("Heat (2019)", "Heat (2019)"), (long, long), (("x" * 260)[:200], "x" * 260)):
            with self.subTest(was=was, live=live):
                self.assertFalse(self.refused(was, live))
        self.recs["/movie/12"]["title"] = "Heat"
        self.assertIn("then search: Heat: Heat.1995.mkv", json.dumps(self.journal()))
        self.assertIn("deleted the file of Heat (1995) in kr ", self.press(fname="Heat.1995.mkv", title="Heat (1995) in kr")["message"])

    def test_a_year_nobody_knows_is_no_other_title(self):
        for year in (None, 0):
            self.recs["/movie/12"]["year"] = year
            self.assertFalse(self.refused("Heat (2019)", "Heat"))
        self.recs["/movie/12"]["year"] = 1995
        with self.assertRaisesRegex(T.Abort, r"another title now \(Heat \(1995\)\), not Heat \(2019\)"):
            self.press(fname="Heat.1995.mkv", title="Heat (2019)")

    def test_by_hand_without_a_name_the_numbers_count(self):
        self.press()                                                       # what every old button did
        self.assertEqual(self.writes()[0], ("DELETE", "/moviefile/7"))


class PageConfirm(Page):
    def test_a_button_for_another_file_shows_no_confirm(self):
        """1.2.8: refused on the confirm; a button that names no file never gets there"""
        self.start()
        ck = self.set_password()
        form = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "after": "search", "title": "Parasite",
                "path": "Parasite.mkv", "back": "/fix"}
        for kw in ({}, {"confirmed": "1"}, {"fname": "x" * 401}):
            _, _, h = self.req("POST", "/act", self.html(ck), dict(form, **kw))
            self.assertIn("error=", h["Location"])
            self.assertEqual(self.ran, [])
        self.fake_runner({"ok": True, "preview": {"refused": "That number is another file now (Heat.mkv), not Parasite.mkv."}})
        code, page, h = self.req("POST", "/act", self.html(ck), dict(form, fname="Parasite.mkv"))
        self.assertEqual(code, 303)
        self.assertNotIn(b"name=confirmed", page)
        self.assertEqual([a[-2:] for a in self.ran], [["--fname=Parasite.mkv", "--preview"]])
        # 1.2.8 (L6-6): two long names leave the way out whole
        why = T.not_that_file({"relativePath": "a" * 250}, "b" * 250)
        self.fake_runner({"ok": True, "preview": {"refused": f"{why} Another reason."}})
        h = self.req("POST", "/act", self.html(ck), dict(form, fname="Parasite.mkv"))[2]
        said = self.svc.flash[re.search(r"error=(\w+)", h["Location"]).group(1)]
        self.assertIn(T.OLD_ROW_WAY_OUT, str(said))
        self.fake_runner({"ok": True, "preview": {"recycle": "/bin"}})
        page = self.req("POST", "/act", self.html(ck), dict(form, fname="Parasite.mkv"))[1].decode()
        self.assertRegex(page, r"name=['\"]?fname['\"]? value=['\"]?Parasite.mkv")               # the send carries it too

    def test_confirm_page_first_then_the_command(self):
        self.start()
        ck = self.set_password()
        form = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "after": "search",
                "title": "Parasite", "path": "Parasite.mkv", "fname": "Parasite.mkv", "back": "/fix?area=import"}
        code, body, _ = self.req("POST", "/act", self.html(ck), form)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Replace Parasite's file?", page)
        self.assertIn("Radarr/Sonarr deletes this file, then searches for a new copy.", page)
        self.assertIn("name=confirmed value=1", page)
        self.assertIn("class='danger'", page)
        # only the read-only preview ran (the space the delete really frees), never the delete itself
        self.assertTrue(all(a[-1] == "--preview" for a in self.ran), self.ran)
        self.assertNotIn("name=blocklist", page)                         # the preview found no torrent grab
        self.ran.clear()
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertEqual(self.ran[-1][-8:], ["act", "--do=delete-file", "--instance=kr", "--item=12",
                                            "--title=Parasite", "--file=7", "--after=search", "--fname=Parasite.mkv"])
        self.assertEqual(self.req("POST", "/act", self.origin | ck, dict(form, after="everything"))[0], 400)

    def test_delete_file_confirm_with_the_blocklist_box_and_no_recycle_bin(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "preview": {"blocklist": {"ok": True, "release": "CleanTree.2020.1080p", "indexer":
                                                                "idx"}, "recycle": "", "freed_words": "Frees 1.0 GB."}})
        form = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "after": "search",
                "title": "CleanTree", "path": "CleanTree.mkv", "fname": "CleanTree.mkv", "back": "/fix?area=import", "blocklist": "1"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("name=blocklist", page)                              # the preview found the torrent grab
        self.assertIn("CleanTree.2020.1080p", page.replace("<wbr>", ""))
        self.assertIn("gone for good", page)                               # no Recycle Bin: said in red
        self.assertIn("Frees 1.0 GB.", page)
        self.assertNotIn("name=blocklist value=1 checked", page)           # the request's own blocklist=1 is dropped
        self.assertTrue(all("--preview" in a for a in self.ran), self.ran)

    def queue_report(self, protocol):
        with open(os.path.join(self.svc.state_dir, "queue-clean.json"), "w") as fh:
            json.dump({"rows": [{"instance": "kr", "queue_id": 7, "downloadId": "abc", "title": "CleanTree",
                                 "category": "needs_you", "detail": "no files found", "protocol": protocol}]}, fh)

    def test_queue_remove_confirm_names_what_goes(self):
        self.start()
        ck = self.set_password()
        self.fake_runner()
        form = {"do": "queue-remove", "instance": "kr", "item": "12", "queue": "7", "title": "CleanTree",
                "back": "/queue"}
        self.queue_report("torrent")
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("no files found", page)                              # why the report flagged it
        self.assertIn(S.QUEUE_REMOVE_LABEL["torrent"], page)
        self.queue_report("usenet")
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn(S.QUEUE_REMOVE_LABEL["usenet"], page)
        self.assertNotIn(S.QUEUE_REMOVE_LABEL["torrent"], page)
        # the confirm pages sent nothing: only the torrent's dry run, which reads (1.1.3, B-07); Usenet needs none
        self.assertEqual([a[-1] for a in self.ran], ["--preview"])

    def test_import_shows_the_dry_run_and_never_on_protect(self):
        self.start()
        ck = self.set_password()
        self.svc.cfg["instances"]["rad"] = {"app": "radarr", "mode": "tiered"}
        self.fake_runner()
        self.svc.act_runner = lambda args, t: (self.ran.append(args), subprocess.CompletedProcess(
            args, 0, "  IMPORT Parasite.mkv (8.0 GB, Bluray-1080p) -> Parasite (2019)\n1 file(s) would be imported as Parasite."
                     "\n" + self.look_key, ""))[1]
        self.look_key = "KEY 0123456789abcdef (1 in, 0 replaced)\n"
        form = {"do": "import", "instance": "rad", "download": "SABnzbd_nzo_abc", "title": "Parasite",
                "back": "/queue"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("IMPORT Parasite.mkv", page)
        self.assertNotIn("--apply", self.ran[-1])
        # 1.2.1: the press carries the look's fingerprint, never one the form made up; without one nothing is sent
        self.assertRegex(page, r"name=['\"]?key['\"]? value=['\"]?0123456789abcdef")
        n = len(self.ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(self.ran), n)
        self.look_key, was = "", self.look_key
        page_ = self.req("POST", "/act", self.html(ck), dict(form, key="f" * 16))
        self.assertIn("error=", page_[2]["Location"])
        self.look_key = was
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", key="0123456789abcdef"))
        self.assertEqual((code, h["Location"].split("?")[0]), (303, "/queue"))
        self.assertIn("--apply", self.ran[-1])
        self.assertIn("--key=0123456789abcdef", self.ran[-1])
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, instance="kr"))
        self.assertIn("error=", h["Location"])                              # kr is protected

    def test_a_sent_blocklist_field_is_dropped(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "preview": {"recycle": "/bin", "freed_words": "Frees 1.0 GB."}})
        form = {"do": "delete-file", "instance": "kr", "item": "12", "file": "7", "after": "search",
                "title": "CleanTree", "path": "CleanTree.mkv", "fname": "CleanTree.mkv", "back": "/fix", "blocklist": "1"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("name=confirmed", page)
        self.assertNotRegex(page, r"name=['\"]?blocklist")


class Buttons(unittest.TestCase):
    def test_queue_buttons(self):
        libs = {"kr": {"app": "radarr", "mode": "protect"}, "rad": {"app": "radarr", "mode": "tiered"}}
        r = {"instance": "rad", "category": "needs_you", "downloadId": "abc", "movieId": 4, "queue_id": 9,
             "protocol": "torrent", "title": "T"}
        self.assertEqual([a["label"] for a in S.queue_acts(r, libs)],
                         ["Import…", "Remove…", "Remove and blocklist…", "Remove from the queue, keep the torrent…"])
        self.assertEqual([a["label"] for a in S.queue_acts(dict(r, instance="kr", protocol="usenet"), libs)],
                         ["Remove…"])
        self.assertEqual(S.queue_acts(dict(r, instance="other"), libs), [])
        self.assertEqual(S.queue_acts(dict(r, removed=True), libs), [])

    def test_why_not_buttons(self):
        libs = {"tv": {"app": "sonarr", "mode": "protect"}}
        t = {"instance": "tv", "id": 3, "title": "S", "monitored": False, "targets": [{"season": 2}, {"season": 1}]}
        self.assertEqual([a["label"] for a in S.why_not_acts(t, libs)],
                         ["Search now", "Interactive Search season 1", "Interactive Search season 2", "Rescan files", "Monitor…"])
        self.assertEqual(S.why_not_acts(dict(t, instance="x"), libs), [])

    def test_back_is_checked(self):
        self.assertEqual(S.act_back("/why-not?title=Parasite%20%282019%29"), "/why-not?title=Parasite%20%282019%29")
        for bad in ("https://evil", "/why-not?title=a\r\nSet-Cookie:x", "//evil", "/settings"):
            self.assertEqual(S.act_back(bad), "/fix")


class PlexWriteGate(unittest.TestCase):
    def test_plex_write_refuses_anything_but_the_collection_shapes(self):
        pc = T.PlexClient.__new__(T.PlexClient)
        pc._open = lambda *a, **k: (_ for _ in ()).throw(AssertionError("sent"))
        for m, p in (("PUT", "/library/sections/1/all"), ("DELETE", "/library/metadata/5"),
                     ("POST", "/library/collections/3/items"), ("DELETE", "/library/collections/3")):
            with self.assertRaises(RuntimeError):
                pc.write(m, p)


if __name__ == "__main__":
    unittest.main()
