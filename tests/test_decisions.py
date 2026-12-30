"""Run now for read-only jobs, a page-stopped sweep resuming after
the next nightly verify, and the optional page token. Offline. Run: python3 -m unittest discover -s tests -v"""
import contextlib, http.client, io, json, os, shutil, sys, tempfile, types, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

TOKEN = "test-token-0123456789"



REQ_TIMEOUT = 60       # seconds a test request waits for the page (see req)

class Resume(C.ServiceBase):
    def test_page_stop_lasts_until_the_next_scheduled_verify(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)
        svc.request_stop(by_user=True)
        self.runner.spawned[0].rc = 0
        svc.tick()
        self.clock.advance(hours=1)
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)
        self.assertIn("Resumes after the next nightly config check", svc.status()["sweep"]["reason"])
        svc.run_now("verify")                     # a Run now verify unblocks like the nightly one, but never resumes
        svc.tick()
        self.assertEqual(self.runner.calls[-1], "verify")
        self.assertEqual(len(self.runner.spawned), 1)
        self.assertTrue(svc.sweep["user_stopped"])
        svc.queue.append("verify")                # the scheduled one
        svc.tick()
        self.assertFalse(svc.sweep["user_stopped"])
        self.assertEqual(len(self.runner.spawned), 2)
        self.assertFalse(os.path.exists(self.stop_file))

    def test_a_failed_verify_does_not_resume(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}}, rcs={"verify": 1})
        svc.tick()
        svc.request_stop(by_user=True)
        self.runner.spawned[0].rc = 0
        svc.tick()
        svc.queue.append("verify")
        svc.tick()
        self.assertTrue(svc.sweep["user_stopped"])
        self.assertEqual(len(self.runner.spawned), 1)


class RunNow(C.ServiceBase):
    def test_only_read_only_jobs(self):
        self.assertNotIn("repair-imports", S.RUN_NOW)
        self.assertNotIn("queue-clean", S.RUN_NOW)
        for n in S.RUN_NOW:
            self.assertIn(n, S.JOB_ARGS)
            self.assertNotIn("--apply", S.JOB_ARGS[n], n)
        # the writers are on here, so only the RUN_NOW check can refuse them (an "is off" refusal hid a missing one)
        svc = self.service({"drift": {"enabled": False}, "queue-clean": {"enabled": True, "apply": True},
                            "repair-imports": {"enabled": True}, "sweep": {"enabled": True}})
        for n in ("queue-clean", "repair-imports", "plan", "sweep", "../x", ""):
            with self.assertRaisesRegex(ValueError, "can't be started from the page", msg=n):
                svc.run_now(n)
        with self.assertRaisesRegex(ValueError, "is off"):
            svc.run_now("drift")                  # off in the config

    def test_queue_and_rate_limit(self):
        svc = self.service({"drift": {"enabled": False}})
        svc.queue.clear()
        self.assertEqual(svc.run_now("audit"), "audit queued")
        self.assertEqual(svc.run_now("audit"), "audit is already queued")
        while svc.queue:
            svc.tick()
        self.assertIn("audit", self.runner.calls)
        with self.assertRaisesRegex(ValueError, "once every 2 minutes"):
            svc.run_now("audit")
        self.clock.advance(minutes=3)
        self.assertEqual(svc.run_now("audit"), "audit queued")


class HttpBase(C.ServiceBase):
    def start(self, token=None, **service):
        env = {S.TOKEN_ENV: token} if token else {}
        with mock.patch.dict(os.environ, env, clear=False):
            if not token:
                os.environ.pop(S.TOKEN_ENV, None)
            self.svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        self.svc.svc.update(service)              # service() writes the jobs block; the rest is checked in config
        self.svc.tick()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.origin = {"Origin": f"http://127.0.0.1:{self.port}"}

    def req(self, method, path, headers=None, form=None):
        # generous: a heavy page on a busy machine (the full suite next to other runs) can take over 10 s; a hang
        # is still caught, by this and by _testenv's per-test watchdog
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=REQ_TIMEOUT)
        body = urllib.parse.urlencode(form) if form is not None else None
        h = dict(headers or {})
        if body is not None:
            h["Content-Type"] = "application/x-www-form-urlencoded"
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        out = (r.status, r.read(), dict(r.getheaders()))
        c.close()
        return out


class Http(HttpBase):
    def test_run_now_post(self):
        self.start()
        code, body, _ = self.req("POST", "/jobs/run", self.origin, {"job": "audit"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["message"], "audit queued")
        self.assertEqual(self.req("POST", "/jobs/run", self.origin, {"job": "repair-imports"})[0], 400)
        self.assertEqual(self.req("POST", "/jobs/run", {}, {"job": "audit"})[0], 403)     # cross-origin
        page = self.req("GET", "/system/tasks")[1].decode()
        self.assertIn("action='/jobs/run'", page)
        self.assertNotIn("value='queue-clean'><button>Run now", page)
        self.assertNotIn("value='repair-imports'><button>Run now", page)

    def test_token_protects_every_page_by_default(self):
        self.start(TOKEN)
        self.assertEqual(self.req("GET", "/")[0], 401)                       # token_for "all", the default
        self.assertEqual(self.req("GET", "/metrics")[0], 401)
        self.assertEqual(self.req("GET", "/metrics", {"Authorization": f"Bearer {TOKEN}"})[0], 200)
        self.assertEqual(self.req("GET", "/healthz")[0], 200)
        self.assertEqual(self.req("GET", "/logo.svg")[0], 200)                # the login page's own pictures
        self.assertEqual(self.req("GET", "/login")[0], 200)

    def test_token_protects_actions(self):
        self.start(TOKEN, token_for="post")
        self.assertEqual(self.req("GET", "/")[0], 200)                       # token_for "post": pages stay open
        self.assertEqual(self.req("POST", "/api/stop-sweep", self.origin)[0], 401)
        self.assertEqual(self.req("POST", "/jobs/run", self.origin, {"job": "audit"})[0], 401)
        ok = dict(self.origin, Authorization=f"Bearer {TOKEN}")
        self.assertEqual(self.req("POST", "/api/stop-sweep", ok)[0], 200)
        self.assertNotIn(TOKEN, self.req("GET", "/api/status")[1].decode())
        self.svc.save()
        with open(self.svc.state_path) as fh:
            self.assertNotIn(TOKEN, fh.read())

    def test_token_for_all_and_login(self):
        self.start(TOKEN, token_for="all")
        self.assertEqual(self.req("GET", "/healthz")[0], 200)
        code, _, h = self.req("GET", "/", {"Accept": "text/html"})
        self.assertEqual((code, h.get("Location")), (303, "/login"))
        self.assertEqual(self.req("GET", "/api/status")[0], 401)
        self.assertEqual(self.req("GET", "/api/status", {"Authorization": f"Bearer {TOKEN}"})[0], 200)
        self.assertEqual(self.req("GET", "/login")[0], 200)
        with mock.patch.object(S.time, "sleep"):
            self.assertEqual(self.req("POST", "/login", self.origin, {"token": "wrong"})[0], 401)
        code, _, h = self.req("POST", "/login", self.origin, {"token": TOKEN})
        self.assertEqual(code, 303)
        cookie = h["Set-Cookie"].split(";")[0]
        self.assertNotIn(TOKEN, cookie)
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertEqual(self.req("GET", "/api/status", {"Cookie": cookie})[0], 200)
        self.assertEqual(self.req("POST", "/jobs/run", dict(self.origin, Cookie=cookie), {"job": "audit"})[0], 200)
        self.assertEqual(self.req("GET", "/api/status", {"Cookie": "oa_session=forged"})[0], 401)

    def test_proxy_without_token_warns(self):
        self.start()
        self.assertEqual(self.req("GET", "/api/status")[0], 200)
        self.assertIsNone(self.svc.proxy_seen)
        self.req("GET", "/api/status", {"X-Forwarded-For": "203.0.113.9"})
        self.assertIsNotNone(self.svc.proxy_seen)
        self.assertIn("this page through a reverse proxy", self.req("GET", "/")[1].decode())
        m = type("M", (), {"state_dir": self.cfg["state_dir"]})()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIn("OPTIMIZEARR_TOKEN", T.page_security_note(m))

    def test_config_checks(self):
        for bad in ({"bind": "example.com"}, {"token_for": "everything"}):
            with self.assertRaises(ValueError, msg=bad):
                S.service_config({"service": bad})
        self.assertEqual(S.service_config({"service": {"bind": "127.0.0.1"}})["bind"], "127.0.0.1")
        self.assertEqual(S.service_config({})["token_for"], "all")
        self.assertEqual(S.service_config({"service": {"token_for": "post"}})["token_for"], "post")
        self.assertFalse(S.service_config({})["secure_cookies"])
        with self.assertRaises(ValueError):
            S.service_config({"service": {"secure_cookies": "yes"}})


class ReviewTiming(C.ServiceBase):
    """a Run now verify must not take the nightly one's place, and a verify already queued when
    Stop is pressed is not the "next" one"""

    def stopped_sweep(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        svc.request_stop(by_user=True)
        self.runner.spawned[0].rc = 0
        svc.tick()
        return svc

    def test_run_now_waiting_at_the_nightly_time_counts_as_the_nightly(self):
        svc = self.stopped_sweep()
        due = svc.next["verify"]
        self.clock.t = due - S.datetime.timedelta(minutes=1)
        svc.run_now("verify")
        self.clock.t = due + S.datetime.timedelta(minutes=1)
        svc.tick()
        self.assertEqual(self.runner.calls.count("verify"), 1)
        self.assertFalse(svc.sweep["user_stopped"])                             # resumed, as the nightly would

    def test_run_now_running_across_the_nightly_time_keeps_it(self):
        svc = self.stopped_sweep()
        due = svc.next["verify"]
        self.clock.t = due - S.datetime.timedelta(minutes=2)
        orig = self.runner.run

        def slow(name, *a, **k):
            self.clock.advance(minutes=10)                                      # runs past 03:30
            return orig(name, *a, **k)
        self.runner.run = slow
        svc.run_now("verify")
        svc.tick()
        self.assertTrue(svc.sweep["user_stopped"])                              # a Run now never resumes
        self.assertEqual(svc.next["verify"], due)                               # the nightly is still due
        svc.tick()
        self.assertEqual(self.runner.calls.count("verify"), 2)
        self.assertFalse(svc.sweep["user_stopped"])

    def test_stop_pressed_while_a_verify_waits_lasts_until_the_next(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        self.clock.t = svc.next["verify"] + S.datetime.timedelta(minutes=1)
        svc.tick()                                  # verify queued; the sweep is asked to end its batch
        self.assertIn("verify", svc.queue)
        self.clock.advance(minutes=1)
        svc.request_stop(by_user=True)              # pressed while that verify waits
        self.runner.spawned[0].rc = 0
        svc.tick()
        self.assertEqual(self.runner.calls.count("verify"), 1)
        self.assertTrue(svc.sweep["user_stopped"])


class ReviewHttp(HttpBase):
    def test_proxy_warning_expires(self):
        self.start()
        self.req("GET", "/api/status", {"X-Forwarded-For": "203.0.113.9"})
        self.assertIsNotNone(self.svc.proxy_warning())
        self.clock.advance(days=S.PROXY_WARN_DAYS + 1)
        self.assertIsNone(self.svc.proxy_warning())
        self.assertNotIn("reached through a reverse proxy", self.req("GET", "/")[1].decode())
        self.svc.save()
        m = type("M", (), {"state_dir": self.cfg["state_dir"]})()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(T.page_security_note(m))
        self.req("GET", "/api/status", {"X-Forwarded-For": "203.0.113.9"})     # back behind a proxy: warns again
        self.assertIsNotNone(self.svc.proxy_warning())

    def test_cookie_is_secure_behind_https(self):
        self.start(TOKEN, token_for="all")
        # X-Forwarded-Proto from a peer that isn't a listed trusted_proxy: ignored, a client can't pick the flags
        _, _, h = self.req("POST", "/login", dict(self.origin, **{"X-Forwarded-Proto": "https"}), {"token": TOKEN})
        self.assertNotIn("Secure", h["Set-Cookie"])
        self.svc.svc["trusted_proxy"] = S.trusted_proxy_config({"cidrs": ["127.0.0.1/32"], "header": "Remote-User"})
        _, _, h = self.req("POST", "/login", dict(self.origin, **{"X-Forwarded-Proto": "https"}), {"token": TOKEN})
        self.assertIn("Secure", h["Set-Cookie"])
        _, _, h = self.req("POST", "/login", self.origin, {"token": TOKEN})
        self.assertNotIn("Secure", h["Set-Cookie"])
        self.svc.svc["trusted_proxy"] = None
        self.svc.svc["secure_cookies"] = True                       # a TLS proxy without ForwardAuth
        _, _, h = self.req("POST", "/login", self.origin, {"token": TOKEN})
        self.assertIn("Secure", h["Set-Cookie"])

    def test_bearer_scripts_need_no_origin(self):
        self.start(TOKEN)
        self.assertEqual(self.req("POST", "/api/stop-sweep", {"Authorization": f"Bearer {TOKEN}"})[0], 200)
        with mock.patch.object(S.time, "sleep"):
            self.assertEqual(self.req("POST", "/api/stop-sweep", {"Authorization": "Bearer wrong"})[0], 403)
        self.assertEqual(self.req("POST", "/login", {}, {"token": TOKEN})[0], 403)   # a login form still needs it

    def test_wrong_tokens_hold_their_source(self):
        self.start(TOKEN, token_for="all")
        held = []
        with mock.patch.object(S.time, "sleep", side_effect=lambda x: held.append(dict(S._SRC_BUSY))):
            self.req("GET", "/api/status", {"Authorization": "Bearer wrong"})
            self.req("POST", "/login", self.origin, {"token": "wrong"})
        self.assertEqual(held, [{"127.0.0.1": 1}, {"127.0.0.1": 1}])           # each wrong second holds a slot
        self.assertEqual(S._SRC_BUSY, {})


class Dec6Service(HttpBase):
    """service.py review findings"""

    def test_wrong_bearer_post_without_origin_is_throttled(self):
        self.start(TOKEN)
        held = []
        with mock.patch.object(S.time, "sleep", side_effect=lambda x: held.append(dict(S._SRC_BUSY))):
            self.assertEqual(self.req("POST", "/api/stop-sweep", {"Authorization": "Bearer wrong"})[0], 403)
        self.assertEqual(held, [{"127.0.0.1": 1}])

    def test_a_flood_of_wrong_tokens_does_not_queue_forever(self):
        checked = []
        with mock.patch.dict(S._SRC_BUSY, {"10.0.0.9": S.SOURCE_INFLIGHT}), \
                mock.patch.object(S.time, "sleep") as sl:
            got = S._source_check("10.0.0.9", lambda: checked.append(1))
            self.assertEqual(S._SRC_BUSY["10.0.0.9"], S.SOURCE_INFLIGHT)      # took no slot it hadn't
        self.assertIs(got, S.FLOODED)
        self.assertEqual(checked, [])            # refused unchecked
        sl.assert_not_called()                   # and at once: a sleeping thread would hold a connection slot

    def test_footer_says_how_the_page_is_protected(self):
        self.start(TOKEN, token_for="all")
        self.assertIn(f"Login: a token ({S.TOKEN_ENV})", S.page("x", ""))
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("keep this page on your home network", S.page("x", ""))

    def test_writers_are_held_while_the_config_is_unreadable(self):
        svc = self.service({"plex-addedat": {"enabled": True}, "drift": {"enabled": False}})
        svc.config_error = "config changed but can't be read: Expecting value"
        rc = svc.run_job("plex-addedat")
        self.assertEqual(rc, 0)
        self.assertNotIn("plex-addedat", self.runner.calls)
        self.assertIn("HELD", svc.jobs["plex-addedat"]["summary"])
        self.assertIsNotNone(svc.next["plex-addedat"])
        svc.config_error = None
        svc.run_job("plex-addedat")
        self.assertIn("plex-addedat", self.runner.calls)

    def test_dst_spring_forward_is_not_an_hour_of_running(self):
        svc = self.service({"drift": {"enabled": False}})
        import datetime as dt
        start = dt.datetime(2027, 3, 14, 1, 58)                 # America/New_York springs forward at 02:00
        self.clock.t = start
        orig = self.runner.run

        def jump(name, args, log, should_abort=lambda: False):
            self.clock.t = dt.datetime(2027, 3, 14, 3, 1)       # 3 real minutes later on the wall clock
            return (124, ["killed"]) if should_abort() else orig(name, args, log)
        self.runner.run = jump
        with mock.patch.dict(os.environ, {"TZ": "America/New_York"}):
            S.time.tzset()
            try:
                rc = svc.run_job("plex-addedat")             # a 20-minute limit
            finally:
                os.environ.pop("TZ", None)
                S.time.tzset()
        self.assertEqual(rc, 0)


class FakeArr:
    """just enough of Radarr/Sonarr for import-as: a queue, /manualimport with and without the hint, /command.
    library: the title's own files. Sonarr 4 answers /manualimport with a seriesId with those, whatever the download
    id (GetMediaFiles: github.com/Sonarr/Sonarr v4.0.20.3014, src/Sonarr.Api.V3/ManualImport/ManualImportController.cs);
    Radarr and Sonarr 5 answer with the download's files"""

    held, eps, recycle = (), (), ""      # 1.2.1: the title's files now, the show's episodes, the Recycle Bin

    def __init__(self, app, first, again, target_ok=True, protocol="torrent", dcs=None, version=None, library=()):
        self.version, self.library = version or ("6.0.0" if app == "radarr" else "4.0.20.3014"), list(library)
        self.app, self.first, self.again, self.posts, self.dcs = app, first, again, [], dcs
        key = "movieId" if app == "radarr" else "seriesId"
        self.queue = {"totalRecords": 1, "records": [{"downloadId": "ABC123", key: 7 if target_ok else None, "title": "x",
                                   "protocol": protocol, "downloadClient": "SAB"}]}
        self.reads = []

    def get(self, p):
        self.reads.append(p)
        if p.startswith("/queue"):
            return self.queue
        if p == "/downloadclient" and self.dcs is not None:
            if isinstance(self.dcs, Exception):
                raise self.dcs
            return self.dcs
        if p.startswith("/movie/") or p.startswith("/series/"):
            return {"id": 7, "title": "Right Title", "year": 2020, "path": "/tv/Right Title"}
        if p in ("/moviefile?movieId=7", "/episodefile?seriesId=7"):
            return list(self.held)
        if p == "/episode?seriesId=7":
            return list(self.eps) or [{"id": n, "seasonNumber": 1, "episodeNumber": n, "episodeFileId": 0} for n in range(1, 20)]
        if p == "/config/mediamanagement":
            return {"recycleBin": self.recycle}
        if p.startswith("/manualimport"):
            if self.app == "sonarr" and self.version.startswith("4.") and "seriesId=" in p:
                return self.library
            return self.again if ("movieId=" in p or "seriesId=" in p) else self.first
        raise KeyError(p)

    def post(self, p, b):
        self.posts.append((p, b))
        return {"id": 99, "status": "queued"}


def mi(rejections=(), eps=None, quality=True):
    it = {"path": "/data/complete/x/file.mkv", "relativePath": "x/file.mkv", "folderName": "x", "size": 4e9,
          "quality": {"quality": {"name": "Bluray-1080p"}} if quality else None, "languages": [{"id": 1}],
          "releaseGroup": "GRP", "rejections": [dict(r) for r in rejections]}
    if eps is not None:
        it["episodes"] = eps
    return it


class ImportAs(unittest.TestCase):
    def test_only_a_title_problem_is_imported(self):
        unknown = {"reason": "Unknown Movie", "type": "permanent"}          # the v3 API's real shape
        cli = FakeArr("radarr", [mi([unknown])], [mi()])
        rows, ref, label = T.import_as_plan(cli, "radarr", "abc123")
        self.assertEqual((len(rows), ref, label), (1, [], "Right Title (2020)"))
        self.assertEqual(rows[0]["entry"]["movieId"], 7)
        self.assertEqual(rows[0]["entry"]["downloadId"], "abc123")
        # an older arr: no reason enum, only the text
        rows, ref, _ = T.import_as_plan(FakeArr("radarr", [mi([{"message": "Found matching movie via grab history, "
                                                                           "but release was matched to movie by ID. "
                                                                           "Manual Import required."}])], [mi()]),
                                        "radarr", "ABC123")
        self.assertEqual((len(rows), ref), (1, []))

    def test_anything_else_is_refused(self):
        cf = ("Not a Custom Format upgrade for existing movie file(s). New: [] (0) do not improve on Existing: "
              "[x] (2700)")
        for first, again in (([mi([{"reason": cf, "type": "permanent"}])], [mi()]),
                             ([mi([{"reason": "Sample", "type": "permanent"}])], [mi()]),
                             ([mi([{"reason": "Unknown Movie", "type": "permanent"},
                                   {"reason": "Caution: Found executable file with extension: '.exe'",
                                    "type": "permanent"}])], [mi()]),
                             ([mi()], [mi([{"reason": "Not an upgrade for existing movie file. Existing quality: "
                                                      "Bluray-1080p. New Quality WEBDL-1080p.",
                                            "type": "permanent"}])]),
                             # an enum name in reason (another shape) refuses the same way
                             ([mi([{"reason": "NotQualityUpgrade"}])], [mi()]),
                             ([mi()], [mi(quality=False)]),
                             ([], [])):
            rows, ref, _ = T.import_as_plan(FakeArr("radarr", first, again), "radarr", "ABC123")
            self.assertTrue(ref, (first, again))
        rows, ref, _ = T.import_as_plan(FakeArr("radarr", [mi()], [mi()], target_ok=False), "radarr", "ABC123")
        self.assertIn("--movie-id", ref[0])
        self.assertIn("not in the queue", T.import_as_plan(FakeArr("radarr", [], []), "radarr", "NOPE")[1][0])

    def test_sonarr_needs_episodes(self):
        ep = [{"id": 11, "seasonNumber": 1, "episodeNumber": 2}]
        rows, ref, _ = T.import_as_plan(FakeArr("sonarr", [mi([{"reason": "Unknown Series", "type": "permanent"}])],
                                                [mi(eps=ep)], version="5.0.0.3041"),
                                        "sonarr", "ABC123")
        self.assertEqual(rows[0]["entry"]["episodeIds"], [11])
        self.assertEqual(rows[0]["episodes"], "S01E02")
        rows, ref, _ = T.import_as_plan(FakeArr("sonarr", [mi()], [mi(eps=[])], version="5.0.0.3041"), "sonarr",
                                        "ABC123")
        self.assertIn("no episode", ref[0])

    BY_ID = {"reason": "Found matching series via grab history, but release was matched to series by ID. Automatic "
                       "import is not possible. Manual Import required.", "type": "permanent"}

    def test_sonarr_4_imports_the_download_never_the_shows_own_files(self):
        """asked with a series id, Sonarr 4 lists the show's library; importing that deletes each file first"""
        own = [dict(mi(eps=[{"id": n, "seasonNumber": 1, "episodeNumber": n}]),
                    path=f"/tv/Right Title/Season 01/e{n}.mkv", relativePath=f"Season 01/e{n}.mkv") for n in (1, 2)]
        got = dict(mi([self.BY_ID], eps=[{"id": 5, "seasonNumber": 1, "episodeNumber": 5}]), series={"id": 7})
        cli = FakeArr("sonarr", [got], own, library=own)
        rows, ref, _ = T.import_as_plan(cli, "sonarr", "ABC123")
        self.assertEqual((ref, [r["entry"]["path"] for r in rows], rows[0]["entry"]["episodeIds"]),
                         ([], ["/data/complete/x/file.mkv"], [5]))
        # another show, or none matched: refused, never this show's id with another show's episodes
        for other in ({"id": 8}, None):
            rows, ref, _ = T.import_as_plan(FakeArr("sonarr", [dict(got, series=other)], own, library=own), "sonarr",
                                            "ABC123")
            self.assertEqual((rows, len(ref)), ([], 1), other)
            self.assertIn("Manual Import", ref[0])

    def test_a_file_outside_the_download_is_refused_on_every_app(self):
        lib = dict(mi(), path="/tv/Right Title/film.mkv")
        for first in ([mi()], [mi(), lib]):              # not listed for the download; listed, but in its own folder
            rows, ref, _ = T.import_as_plan(FakeArr("radarr", first, [lib]), "radarr", "ABC123")
            self.assertEqual((rows, len(ref)), ([], 1))
        self.assertTrue(T.in_folder(r"D:\TV\Show\e1.mkv", "d:/tv/show/"))
        self.assertFalse(T.in_folder("/tv/Show 2/e1.mkv", "/tv/Show"))
        self.assertFalse(T.in_folder("/tv/Show/e1.mkv", None))

    def test_command_is_staged_and_protected_libraries_refuse(self):
        import test_integration as I
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        cli = FakeArr("radarr", [mi([{"reason": "Unknown Movie", "type": "permanent"}])], [mi()])
        a = type("A", (), {"instance": "radarr", "download": "ABC123", "movie_id": None, "series_id": None,
                           "apply": False})()
        tmp = __import__("tempfile").mkdtemp()
        m.state_dir = tmp
        with mock.patch.object(T, "connect", return_value={"radarr": (cli, "radarr", "6.0")}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(T.cmd_import_as(m, a), 0)
            self.assertEqual(cli.posts, [])
            a.apply = True
            self.assertEqual(T.cmd_import_as(m, a), 0)
        self.assertIn("would be imported as Right Title (2020)", out.getvalue())
        self.assertEqual(cli.posts[0][1]["name"], "ManualImport")
        self.assertEqual(cli.posts[0][1]["importMode"], "copy")       # never auto (a move for a Usenet job)
        self.assertEqual(len(os.listdir(os.path.join(tmp, "journals"))), 1)
        m.c["instances"]["radarr"]["mode"] = "protect"
        with self.assertRaises(T.Abort), contextlib.redirect_stdout(io.StringIO()):
            T.cmd_import_as(m, a)
        __import__("shutil").rmtree(tmp, ignore_errors=True)

    GOOD = {"id": 5, "relativePath": "Right.good.mkv", "size": 8e9, "quality": {"quality": {"name": "Bluray-1080p"}}}

    def run_import(self, cli, **kw):
        import test_integration as I
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        a = types.SimpleNamespace(**dict(dict(instance="radarr", download="ABC123", movie_id=None, series_id=None, apply=False,
                                              key=None), **kw))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(T, "connect", return_value={"radarr": (cli, "radarr", "6.0")}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            m.state_dir = tmp
            try:
                rc = T.cmd_import_as(m, a)
            except T.Abort as e:
                return str(e), out.getvalue()
        return rc, out.getvalue()

    def test_the_file_it_replaces_is_named_and_held_to(self):
        """1.2.1: the arr deletes the title's current file before it copies the new one in"""
        def cli(**kw):
            c = FakeArr("radarr", [mi()], [mi()])
            vars(c).update(dict(dict(held=[self.GOOD], recycle="/bin"), **kw))
            return c
        rc, out = self.run_import(cli())
        self.assertEqual(rc, 0, out)
        self.assertEqual(S.import_replaces(out)[0][0]["file"], "Right.good.mkv")
        self.assertEqual(S.import_replaces(out)[1], "/bin")
        key, page = S.import_preview_key(out), S.confirm_flat(S.import_confirm_text({"instance": "radarr", "title": "Right"}, out))
        for want in ("This replaces the file your library has now.", "<code>Right.good.mkv</code> · Bluray-1080p · 8.0 GB",
                     "Recycle Bin (<code>/bin</code>)", "The current file is deleted first.", "move the old one"):
            self.assertIn(want, page)
        self.assertNotIn("To undo, delete the file", page)
        self.assertIn("will be gone for good", S.import_confirm_text({"instance": "radarr"}, self.run_import(cli(recycle=""))[1]))
        # what changed since the look stops the press: the file it replaces, its size, the Recycle Bin, the new file's size
        for kw in ({"held": [dict(self.GOOD, id=6)]}, {"held": [dict(self.GOOD, size=9e9)]}, {"held": []}, {"recycle": ""},
                   {"first": [dict(mi(), size=3e9)], "again": [dict(mi(), size=3e9)]}):
            c = cli(**kw)
            why, _ = self.run_import(c, apply=True, key=key)
            self.assertIn("changed since you looked", str(why), kw)
            self.assertEqual(c.posts, [], kw)
        c = cli()
        self.assertEqual((self.run_import(c, apply=True, key=key)[0], len(c.posts)), (0, 1))
        # no file yet: nothing about one, and the undo as before
        c = cli(held=[])
        out = self.run_import(c)[1]
        self.assertNotIn("REPLACES", out)
        self.assertEqual((self.run_import(c, apply=True, key=S.import_preview_key(out))[0], len(c.posts)), (0, 1))
        self.assertIn("To undo, delete the file", S.confirm_flat(S.import_confirm_text({"instance": "radarr"}, out)))
        # the current file can't be read: refused
        c = cli(held={"message": "x"})
        self.assertIn("can't be read", str(self.run_import(c, apply=True)[0]))
        self.assertEqual(c.posts, [])

    def test_two_files_for_the_same_title_are_refused(self):
        """1.2.1: the arr imports them one at a time, and the second deletes the first"""
        two = [mi(), dict(mi(), path="/data/complete/x/b.mkv", relativePath="x/b.mkv")]
        c = FakeArr("radarr", two, two)
        rc, out = self.run_import(c, apply=True)
        self.assertEqual((rc, c.posts), (1, []))
        self.assertIn("same film or episode", out.strip().splitlines()[-1])
        eps = [[{"id": n, "seasonNumber": 1, "episodeNumber": n} for n in ns] for ns in ((1, 2), (2,), (3,))]
        for pick, refused in (((0, 1), 2), ((0, 2), 0)):
            files = [dict(mi(eps=eps[i]), path=f"/data/complete/x/{i}.mkv", relativePath=f"{i}.mkv") for i in pick]
            rows, ref, _ = T.import_as_plan(FakeArr("sonarr", files, files, version="5.0.0.3041"), "sonarr", "ABC123")
            self.assertEqual((len(rows), len(ref)), (2, refused))

    def test_the_page_takes_a_key_only_with_every_file_shown(self):
        good = ("  IMPORT a.mkv (4.0 GB, x) -> T (2020)\n  REPLACES b (1).mkv (8.0 GB, Bluray-1080p) S01E01, S01E02\n"
                "  RECYCLE BIN NOT READ\n\n1 file(s)\nKEY 0123456789abcdef (1 in, 1 replaced)\nwarning: from stderr")
        self.assertEqual(S.import_preview_key(good), "0123456789abcdef")
        self.assertEqual([(x["file"], x["episodes"]) for x in S.import_replaces(good)[0]], [("b (1).mkv", "S01E01, S01E02")])
        self.assertIn("count on this being for good", S.import_confirm_text({"instance": "r"}, good))
        for bad in (good.replace("1 replaced", "2 replaced"), good.replace("1 in", "2 in"), good.replace("KEY ", "KE "), ""):
            with self.assertRaises(ValueError):
                S.import_preview_key(bad)
        # a name with a line break can't add a line of its own
        nasty = dict(self.GOOD, relativePath="a\nKEY ffffffffffffffff (1 in, 1 replaced)")
        c = FakeArr("radarr", [mi()], [mi()])
        c.held = [nasty]
        self.assertEqual(sum(x.startswith("KEY ") for x in self.run_import(c)[1].splitlines()), 1)

    def test_usenet_needs_remove_completed_known_off(self):
        unknown = [mi([{"reason": "Unknown Movie", "type": "permanent"}])]
        for dcs in ([{"name": "SAB", "removeCompletedDownloads": True}], [{"name": "SAB"}], [{"name": "Other",
                    "removeCompletedDownloads": False}], [], RuntimeError("401"), None):
            cli = FakeArr("radarr", unknown, [mi()], protocol="usenet", dcs=dcs)
            rows, ref, _ = T.import_as_plan(cli, "radarr", "ABC123")
            self.assertEqual(rows, [], dcs)
            self.assertIn("Remove Completed", ref[0], dcs)
            self.assertFalse(any(p.startswith("/manualimport") for p in cli.reads), dcs)
        cli = FakeArr("radarr", unknown, [mi()], protocol="usenet",
                      dcs=[{"name": "SAB", "removeCompletedDownloads": False}])
        rows, ref, _ = T.import_as_plan(cli, "radarr", "ABC123")
        self.assertEqual((len(rows), ref), (1, []))

    def test_usenet_refusal_stops_the_command_before_any_post(self):
        import test_integration as I
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        cli = FakeArr("radarr", [mi([{"reason": "Unknown Movie", "type": "permanent"}])], [mi()], protocol="usenet",
                      dcs=[{"name": "SAB", "removeCompletedDownloads": True}])
        a = type("A", (), {"instance": "radarr", "download": "ABC123", "movie_id": None, "series_id": None,
                           "apply": True})()
        tmp = __import__("tempfile").mkdtemp()
        m.state_dir = tmp
        with mock.patch.object(T, "connect", return_value={"radarr": (cli, "radarr", "6.0")}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(T.cmd_import_as(m, a), 1)
        self.assertEqual(cli.posts, [])
        self.assertIn("REFUSED", out.getvalue())
        __import__("shutil").rmtree(tmp, ignore_errors=True)

    def test_queue_acts_offer_import_on_usenet_only_with_remove_completed_off(self):
        libs = {"radarr": {"app": "radarr", "mode": "managed"}}
        base = {"instance": "radarr", "downloadId": "ABC123", "category": "needs_you", "title": "T", "movieId": 7}
        labels = lambda r: [a["label"] for a in S.queue_acts(r, libs)]
        self.assertIn("Import…", labels(dict(base, protocol="torrent")))
        self.assertNotIn("Import…", labels(dict(base, protocol="usenet")))
        self.assertNotIn("Import…", labels(dict(base, protocol="")))
        self.assertIn("Import…", labels(dict(base, protocol="usenet", remove_completed_off=True)))

    def test_queue_report_marks_remove_completed_off(self):
        class Q:
            def __init__(s, dcs):
                s.dcs, s.reads = dcs, []

            def get(s, p):
                s.reads.append(p)
                if p == "/downloadclient":
                    return s.dcs
                raise KeyError(p)
        recs = [{"id": 1, "downloadClient": "SAB", "protocol": "usenet"}]
        for dcs, want in (([{"name": "SAB", "removeCompletedDownloads": False}], True),
                          ([{"name": "SAB", "removeCompletedDownloads": True}], None),
                          ([{"name": "SAB"}], None), (None, None)):
            q = Q(dcs)
            with mock.patch.object(T, "queue_read", return_value={"records": [dict(recs[0], downloadId="D1",
                                   movieId=7, movie={"title": "M"}, status="completed",
                                   trackedDownloadState="importBlocked")]}), \
                    mock.patch.object(T, "classify_download", return_value=("needs_you", "x")), \
                    mock.patch.object(T, "seed_targets_once", return_value={}), \
                    contextlib.redirect_stdout(io.StringIO()):
                cfg = T.queue_clean_settings(T.Model(config_path=__import__("test_integration").CONFIG,
                                                     need_overlay=False))
                rows = T.queue_clean(T.Model(config_path=__import__("test_integration").CONFIG, need_overlay=False),
                                     "radarr", q, "radarr", cfg, {}, 1e9, {"mi_budget": [0]})
            self.assertEqual(rows[0].get("remove_completed_off"), want, dcs)

    def test_queue_page_offers_the_check_for_writable_libraries_only(self):
        rep = {"at": "2026-12-05T10:00:00Z", "rows": [
            {"instance": "radarr", "downloadId": "ABC123", "category": "needs_you", "title": "T", "movieId": 7,
             "detail": "x"},
            {"instance": "radarr", "downloadId": "DEF456", "category": "stalled", "title": "U", "detail": "y"}],
            "settings": {"categories": {}}}
        html = S.render_queue(rep, "report only", "cmd", "", lambda i, d: f"arrtool import-as --download {d}")
        body = html if isinstance(html, str) else html.decode()
        self.assertIn("import-as --download ABC123", body)
        self.assertNotIn("import-as --download DEF456", body)


class FakePlex:
    def __init__(self, movies, episodes=()):
        self.movies, self.episodes, self.calls = movies, list(episodes), []

    def get(self, path, **kw):
        self.calls.append(path)
        return {"Directory": [{"key": "1", "type": "movie", "title": "Movies", "Location": [{"path": "/media/movies"}]},
                              {"key": "2", "type": "show", "title": "TV", "Location": [{"path": "/media/tv"}]},
                              {"key": "3", "type": "artist", "title": "Music", "Location": [{"path": "/media/music"}]}]}

    def paged(self, path, **kw):
        self.calls.append(path)
        return iter(self.movies if path.endswith("/1/all") else self.episodes)


def pm(title, files, guid="plex://movie/x", ext=True, viewed=False, rk=1):
    return {"ratingKey": rk, "title": title, "year": 2020, "guid": guid, "viewCount": 1 if viewed else 0,
            "Guid": [{"id": f"tmdb://{rk}"}] if ext else [],
            "Media": [{"Part": [{"file": f}]} for f in files]}


class FakeRadarr:
    def __init__(self, movies):
        self.movies = movies

    def get(self, p):
        if p == "/rootfolder":
            return [{"path": "/data/media/movies"}]
        if p == "/movie":
            return self.movies
        raise KeyError(p)


class PlexCheck(unittest.TestCase):
    CONF = {"url": "http://plex:32400", "token_env": "PLEX_TOKEN", "path_map": {"/media": "/data/media"}}

    def movie(self, i, path, added="2026-11-01T00:00:00Z"):
        return {"id": i, "title": f"M{i}", "year": 2020, "movieFile": {"path": path, "dateAdded": added}}

    def test_findings(self):
        arr = FakeRadarr([self.movie(1, "/data/media/movies/A/a.mkv"),
                          self.movie(2, "/data/media/movies/B/b.mkv"),
                          self.movie(3, "/data/media/movies/C/c.mkv", added=T.now().isoformat() + "Z")])
        plex = FakePlex([pm("A", ["/media/movies/A/a.mkv"], viewed=True, rk=1),
                         pm("Old", ["/media/movies/Old/old name.mkv"], rk=2),
                         pm("Dup", ["/media/movies/A/a.mkv", "/media/movies/A/a2.mkv"], rk=3),
                         pm("Loose", ["/media/movies/L/l.mkv"], guid="local://9", ext=False, rk=4),
                         pm("Was watched", ["/media/movies/A/a.mkv"], viewed=False, rk=5)])
        rep, watched = T.plex_check(None, {"radarr": (arr, "radarr", "6")}, plex, self.CONF,
                                    prev_watched=["tmdb://5"], now_ts=T.parse_utc("2026-12-05T12:00:00Z"))
        self.assertEqual([r["title"] for r in rep["missing"]], ["M2"])       # M3 is new: Plex may not have scanned
        self.assertEqual({r["title"] for r in rep["stale"]}, {"Old", "Dup", "Loose"})
        self.assertEqual([r["title"] for r in rep["duplicates"]], ["Dup"])
        self.assertEqual([r["title"] for r in rep["unmatched"]], ["Loose"])
        self.assertEqual([r["title"] for r in rep["watched_lost"]], ["Was watched"])
        self.assertEqual(watched, ["tmdb://1", "tmdb://5"])     # ids only; the lost one stays until watched again
        self.assertNotIn("/library/sections/3/all", plex.calls)             # music is not read

    def test_counts_are_every_one_not_the_500_rows_kept(self):
        # live re-check system-11: "stale 500" was the row cap; the count is every stale path, 500 rows kept
        arr = FakeRadarr([self.movie(1, "/data/media/movies/A/a.mkv")])
        plex = FakePlex([pm(f"Old{i}", [f"/media/movies/O{i}/o.mkv"], rk=10 + i) for i in range(520)])
        rep, _ = T.plex_check(None, {"radarr": (arr, "radarr", "6")}, plex, self.CONF, [],
                              now_ts=T.parse_utc("2026-12-05T12:00:00Z"))
        self.assertEqual(len(rep["stale"]), 500)
        self.assertEqual(rep["counts"]["stale"], 520)

    def test_no_shared_root_means_no_missing_flood(self):
        arr = FakeRadarr([self.movie(1, "/elsewhere/a.mkv")])
        arr.get = lambda p, g=arr.get: [{"path": "/elsewhere"}] if p == "/rootfolder" else g(p)
        rep, _ = T.plex_check(None, {"radarr": (arr, "radarr", "6")}, FakePlex([]), self.CONF, [])
        self.assertEqual(rep["missing"], [])
        self.assertFalse(rep["instances"]["radarr"]["in_plex_roots"])

    A = "/data/media/movies/A/a.mkv"
    MODEL = types.SimpleNamespace(c={"instances": {"radarr": {"app": "radarr"}}})

    def check(self, arr, plex, prev=(), **kw):
        return T.plex_check(self.MODEL, {"radarr": (arr, "radarr", "6")}, plex, self.CONF, list(prev),
                            now_ts=T.parse_utc("2026-12-05T12:00:00Z"), **kw)

    def test_a_library_whose_folders_or_titles_did_not_come_is_not_clean(self):
        """1.2.10 (S10-4)"""
        plex = FakePlex([pm("A", ["/media/movies/A/a.mkv"], rk=1), pm("Old", ["/media/movies/Old/old.mkv"], rk=2)])
        good = FakeRadarr([self.movie(1, self.A), self.movie(2, "/data/media/movies/B/b.mkv")])
        old = self.check(good, plex)[0]
        self.assertEqual((old["counts"]["missing"], old["counts"]["stale"], old["not_read"]), (1, 1, []))

        def answering(**paths):
            arr = FakeRadarr(good.movies)

            def get(p, real=arr.get):
                got = paths.get(p.strip("/"), real)
                if got is None:
                    raise RuntimeError("timed out")
                return got if got is not real else real(p)
            arr.get = get
            return arr
        for name, arr in (("no answer", answering(rootfolder=None)), ("no folders", answering(rootfolder=[])),
                          ("titles fail", answering(movie=None)), ("no titles", answering(movie=[]))):
            rep, _ = self.check(arr, plex, old=old)
            self.assertEqual(rep["not_read"], ["radarr"], name)
            self.assertEqual((rep["missing"], rep["stale"]), (old["missing"], old["stale"]), name)
            self.assertEqual(rep["counts"], old["counts"], name)
            self.assertTrue(rep["instances"]["radarr"]["not_read"], name)
            if name == "no titles":
                continue
            rep, _ = self.check(arr, plex)                                       # no earlier report: nothing claimed
            self.assertEqual((rep["not_read"], rep["stale"], rep["instances"]), (["radarr"], [], {}), name)
            self.assertEqual(T.nothing_found_words([rep], "Plex"), "nothing checked", name)
        rep, _ = self.check(FakeRadarr([]), FakePlex([]))                        # really empty, on both sides
        self.assertEqual((rep["not_read"], T.nothing_found_words([rep], "Plex")), ([], "clean"))

    def test_an_empty_library_counts_after_three_checks(self):
        """1.2.10 (S10-4): an empty library that shares its folder was "not read" for good"""
        plex = FakePlex([pm("A", ["/media/movies/A/a.mkv"], rk=1)])
        old = self.check(FakeRadarr([self.movie(1, self.A)]), plex)[0]
        seen = []
        for _ in range(4):
            old = self.check(FakeRadarr([]), plex, old=old)[0]
            seen.append((old["not_read"], old["instances"]["radarr"]["files"]))
        self.assertEqual(seen, [(["radarr"], 1), (["radarr"], 1), ([], 0), ([], 0)])
        back = self.check(FakeRadarr([]), plex)[0]                               # it never had a file: empty at once
        self.assertEqual(back["not_read"], [])

    def test_a_lost_watched_mark_stays_until_it_is_watched_again_or_gone(self):
        """1.2.10 (F12-1)"""
        arr = FakeRadarr([self.movie(1, self.A)])

        def run(prev, *movies):
            rep, marks = self.check(arr, FakePlex(list(movies)), prev)
            return [r["title"] for r in rep["watched_lost"]], marks
        seen = pm("A", ["/media/movies/A/a.mkv"], viewed=True, rk=1)
        unseen = pm("A", ["/media/movies/A/a.mkv"], rk=1)
        lost, marks = run([], seen)
        self.assertEqual((lost, marks), ([], ["tmdb://1"]))
        for _ in range(3):
            lost, marks = run(marks, unseen)
            self.assertEqual((lost, marks), (["A"], ["tmdb://1"]))
        self.assertEqual(run(marks, seen), ([], ["tmdb://1"]))
        self.assertEqual(run(marks, pm("Other", ["/media/movies/O/o.mkv"], rk=9)), ([], []))

    def test_home_videos_are_not_unmatched(self):
        """1.2.10 (F12-4)"""
        class Two(FakePlex):
            agent = "tv.plex.agents.movie"

            def get(self, path, **kw):
                d = super().get(path, **kw)
                d["Directory"][0]["agent"] = self.agent
                d["Directory"].append({"key": "4", "type": "movie", "title": "Home", "Location": [{"path": "/media/home"}]})
                return d

            def paged(self, path, **kw):
                return iter([pm(f"Home {i}", [f"/media/home/{i}.mkv"], guid=f"local://{i}", ext=False, rk=50 + i)
                             for i in range(3)]) if path.endswith("/4/all") else super().paged(path, **kw)
        arr = FakeRadarr([self.movie(1, self.A)])
        plex = Two([pm("Loose", ["/media/movies/L/l.mkv"], guid="local://9", ext=False, rk=4)])
        rep, _ = self.check(arr, plex)
        self.assertEqual(([r["title"] for r in rep["unmatched"]], rep["counts"]["unmatched"]), (["Loose"], 1))
        plex.agent = "com.plexapp.agents.none"                                   # a library that never matches
        self.assertEqual(self.check(arr, plex)[0]["counts"]["unmatched"], 0)

    def test_optimized_copies_and_legacy_agents(self):
        """1.3.0 (F12-6): Plex's own optimized copy is no second version, and an old agent's id is a match"""
        film = pm("A", [self.A], rk=1)
        film["Media"].append({"proxyType": 42, "Part": [{"file": "/media/movies/A/Plex Versions/Mobile/a.mp4"}]})
        old = pm("B", ["/media/movies/B/b.mkv"], guid="com.plexapp.agents.imdb://tt123?lang=en", ext=False, rk=2)
        rep, _ = self.check(FakeRadarr([self.movie(1, self.A)]), FakePlex([film, old]))
        self.assertEqual((rep["counts"]["duplicates"], rep["counts"]["unmatched"]), (0, 0))
        self.assertFalse([r for r in rep["stale"] + rep["unmanaged"] if "Mobile" in str(r)])

    def test_paging_ends_when_the_page_numbers_are_dropped(self):
        """1.3.0 (S10-8)"""
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": "plex-secret"}):
            pc = T.PlexClient(self.CONF)
        asked = []

        def get(path, **kw):
            asked.append(kw["X-Plex-Container-Start"])
            if len(asked) > 5:
                raise AssertionError("no end")
            return {"Metadata": [{"ratingKey": str(i)} for i in range(T.PLEX_PAGE)]}
        with mock.patch.object(pc, "get", get), self.assertRaisesRegex(RuntimeError, "same page twice"):
            list(pc.paged("/library/sections/1/all"))
        self.assertEqual(len(asked), 2)

    def test_an_answer_without_its_list_is_not_an_empty_server(self):
        """1.2.10 (S10-7): the check's client says whole, so a section that answers {} stops it"""
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": "plex-secret"}):
            pc = T.PlexClient(self.CONF)
        pc.whole = True
        answers = {"/library/sections": {}}
        with mock.patch.object(pc, "get", lambda p, **kw: answers.get(p, {})):
            with self.assertRaisesRegex(RuntimeError, "no list"):
                T.plex_library(pc, {})
            answers["/library/sections"] = {"Directory": [{"key": "1", "type": "movie", "title": "M", "Location": []}]}
            with self.assertRaisesRegex(RuntimeError, "no list"):
                T.plex_library(pc, {})

    def test_the_command_reads_whole_lists_and_never_says_clean_over_a_gap(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        plex = FakePlex([pm("A", ["/media/movies/A/a.mkv"], rk=1)])
        arr = FakeRadarr([self.movie(1, self.A)])
        model = types.SimpleNamespace(c={"instances": {"radarr": {"app": "radarr"}}, "plex": self.CONF})
        client = type("Client", (), {"__new__": lambda cls, conf: plex})         # a type: the check asks isinstance

        def run():
            with mock.patch.object(T, "PlexClient", client), mock.patch.object(T, "banner", lambda *a: None), \
                    mock.patch.object(T, "connect", lambda *a: {"radarr": (arr, "radarr", "6")}), \
                    mock.patch.object(T, "state_path", lambda m, *p: os.path.join(d, *p)), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                T.cmd_plex_check(model, types.SimpleNamespace(only=None))
            return out.getvalue().splitlines()[-1]
        self.assertEqual(run(), "PLEX CHECK: clean")
        self.assertTrue(plex.whole)
        arr.get = mock.Mock(side_effect=RuntimeError("timed out"))
        self.assertEqual(run(), "PLEX CHECK: nothing checked; 1 library not read (radarr): the last results are kept")

    def test_token_stays_in_a_header(self):
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": "plex-secret"}):
            pc = T.PlexClient(self.CONF)
        seen = {}

        class R:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def read(s):
                return b'{"MediaContainer": {"Directory": []}}'

        def fake_open(req, timeout=None):
            seen["url"], seen["headers"] = req.full_url, dict(req.header_items())
            return R()
        with mock.patch.object(T._PLEX_OPENER, "open", fake_open):
            pc.get("/library/sections")
        self.assertNotIn("plex-secret", seen["url"])
        self.assertEqual(seen["headers"].get("X-plex-token"), "plex-secret")
        with mock.patch.dict(os.environ, {}, clear=True), self.assertRaises(T.Abort):
            T.PlexClient(self.CONF)

    def test_an_answer_that_is_not_a_media_container_is_an_error(self):
        with mock.patch.dict(os.environ, {"PLEX_TOKEN": "plex-secret"}):
            pc = T.PlexClient(self.CONF)

        def answering(body):
            class R:
                def __enter__(s):
                    return s

                def __exit__(s, *a):
                    return False

                def read(s):
                    return body
            return lambda req, timeout=None: R()
        for body in (b'["a"]', b'"login"', b'{"MediaContainer": [1]}'):
            with mock.patch.object(T._PLEX_OPENER, "open", answering(body)), self.assertRaises(RuntimeError):
                pc.get("/status/sessions")
        with mock.patch.object(T._PLEX_OPENER, "open", answering(b'{"other": 1}')):
            self.assertEqual(pc.get("/status/sessions"), {})              # no container: empty, as before

    def test_path_map(self):
        self.assertEqual(T.plex_map("/media/movies/x.mkv", {"/media": "/data/media", "/media/movies": "/m"}),
                         "/m/x.mkv")
        self.assertEqual(T.plex_map("/mediax/y", {"/media": "/z"}), "/mediax/y")


class Watch(unittest.TestCase):
    def test_order_keeps_lane_rank_within_groups(self):
        now = 1_800_000_000
        watch = {T._watch_key("movie", "The Recent", 2020): now - 5 * 86400,
                 T._watch_key("movie", "Old", 2010): now - 400 * 86400,
                 T._watch_key("show", "Some Show"): now - 2 * 86400,
                 T._watch_key("movie", "Off By One", 2019): now - 86400}
        rows = [{"app": "radarr", "title": t, "year": y} for t, y in
                (("Never A", 2001), ("Old", 2010), ("Never B", 2002), ("Recent", 2020), ("Off By One", 2020))]
        rows.append({"app": "sonarr", "title": "Some Show"})
        out = T.watch_order(rows, watch, 90, now)
        self.assertEqual([r["title"] for r in out], ["Recent", "Off By One", "Some Show", "Old", "Never A", "Never B"])
        self.assertEqual(out[0]["watch"], "watched 5 d ago")
        self.assertIs(T.watch_order(rows, None), rows)                    # not configured: untouched

    def test_tautulli_history_and_cache(self):
        pages = [{"response": {"result": "success", "data": {"recordsFiltered": 3, "data": [
            {"media_type": "movie", "title": "Recent", "year": 2020, "date": 100},
            {"media_type": "movie", "title": "Recent", "year": 2020, "date": 300},
            {"media_type": "episode", "grandparent_title": "Some Show", "date": 200},
            {"media_type": "track", "title": "Song", "date": 50}]}}}]
        seen = []

        class R:
            def __init__(s, b):
                s.b = b

            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def read(s):
                return json.dumps(s.b).encode()

        def fake_open(url, timeout=None):
            seen.append(url)
            return R(pages[0])
        conf = {"url": "http://tautulli:8181", "api_key_env": "TAUTULLI_API_KEY"}
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "t-key"}), \
                mock.patch.object(T._SIDE_OPENER, "open", fake_open):
            out = T.tautulli_history(conf, now_ts=1_800_000_000)
        self.assertEqual(out[T._watch_key("movie", "Recent", 2020)], 300)
        self.assertEqual(out[T._watch_key("show", "Some Show")], 200)
        self.assertEqual(len(out), 2)
        self.assertIn("cmd=get_history", seen[0])
        tmp = __import__("tempfile").mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        m = type("M", (), {"c": {"tautulli": conf}, "state_dir": tmp})()
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "t-key"}), \
                mock.patch.object(T._SIDE_OPENER, "open", fake_open):
            T.watch_data(m, now_ts=1_800_000_000)
            T.watch_data(m, now_ts=1_800_000_100)                          # cached: no second call
        self.assertEqual(len(seen), 2)
        with open(os.path.join(tmp, "tautulli-watch.json")) as fh:
            text = fh.read()
        self.assertNotIn("Recent", text)
        self.assertNotIn("t-key", text)
        with mock.patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
            m.state_dir = __import__("tempfile").mkdtemp()
            self.addCleanup(__import__("shutil").rmtree, m.state_dir, True)
            self.assertIsNone(T.watch_data(m))                              # unreadable: lanes keep their order
        # a wrong key: Tautulli answers 200 with result "error". Not cached as "no history"; the key never shows
        pages[0] = {"response": {"result": "error", "message": "Invalid apikey t-key", "data": {}}}
        m.state_dir = __import__("tempfile").mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, m.state_dir, True)
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "t-key"}), \
                mock.patch.object(T._SIDE_OPENER, "open", fake_open), \
                contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertIsNone(T.watch_data(m))
        self.assertIn("Invalid apikey", buf.getvalue())
        self.assertNotIn("t-key", buf.getvalue())
        self.assertFalse(os.path.exists(os.path.join(m.state_dir, "tautulli-watch.json")))
        with open(os.path.join(m.state_dir, "tautulli-watch.json"), "w") as fh:
            fh.write("[1, 2]")                                              # not a cache: refetched, no crash
        pages[0] = {"response": {"result": "success", "data": {"recordsFiltered": 0, "data": []}}}
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "t-key"}), \
                mock.patch.object(T._SIDE_OPENER, "open", fake_open):
            self.assertEqual(T.watch_data(m), {})

    def test_config_blocks_are_checked(self):
        import test_integration as I
        with open(I.CONFIG) as fh:
            base = json.load(fh)
        tmp = __import__("tempfile").mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        p = os.path.join(tmp, "c.json")
        for bad in ({"plex": {"url": "plex:32400", "token_env": "PLEX_TOKEN"}},
                    {"plex": {"url": "http://plex:32400", "token": "abc"}},
                    {"tautulli": {"url": "http://t:8181"}},
                    {"tautulli": {"url": "http://t:8181", "api_key_env": "K", "apikey": "x"}}):
            I.wjson(p, dict(base, **bad))
            with self.assertRaises(T.Abort, msg=bad):
                T.Model(config_path=p, need_overlay=False)
        I.wjson(p, dict(base, plex=dict(PlexCheck.CONF), tautulli={"url": "http://t:8181", "api_key_env": "K"}))
        T.Model(config_path=p, need_overlay=False)


if __name__ == "__main__":
    unittest.main()
