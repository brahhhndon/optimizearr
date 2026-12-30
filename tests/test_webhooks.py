"""Event webhooks: Radarr, Sonarr, Tautulli and Seerr POST to /api/webhooks/<source>/<secret> and the matching jobs
are queued (debounced). Offline: a real page server on 127.0.0.1 with the container fixture's config and a fake job
runner; secrets.json lives in the test's temp folder. Run: python3 -m unittest discover -s tests -v"""
import http.client, json, os, re, socket, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402

PW = "correct horse battery"
DOWNLOAD = {"eventType": "Download", "isUpgrade": True, "movie": {"id": 42, "title": "A Movie; rm -rf /"},
            "release": {"releaseTitle": "x" * 50}}


class Rules(unittest.TestCase):
    def test_fixed_job_list(self):
        for src, table in S.WEBHOOK_EVENTS.items():
            self.assertIn(src, S.WEBHOOK_SOURCES)
            for ev, jobs in table.items():
                for j in jobs:
                    self.assertIn(j, S.WEBHOOK_JOBS, (src, ev))
        for j in S.WEBHOOK_JOBS:
            self.assertIn(j, S.JOB_ARGS)
            self.assertNotIn(j, ("apply", "plan", "sweep", "verify"))
            # read-only jobs, or a scheduled writer the owner must have turned on (queue-clean: its own apply; early-fakes: early_fakes_args)
            self.assertTrue(j in S.RUN_NOW or j in S.WEBHOOK_WRITERS or j in ("queue-clean", "early-fakes"), j)
            if j not in S.WEBHOOK_WRITERS:
                self.assertNotIn("--apply", S.JOB_ARGS[j], j)

    def test_classify_keeps_only_names_and_integer_ids(self):
        ev, jobs, ids = S.webhook_classify("radarr", DOWNLOAD)
        self.assertEqual(ev, "Download (upgrade)")
        self.assertIn("import-check", jobs)
        self.assertEqual(ids, {"movie": 42})
        ev, jobs, ids = S.webhook_classify("sonarr", {"eventType": "<script>", "series": {"id": "7; ls"}})
        self.assertEqual((ev, jobs, ids), ("other", (), {}))
        ev, jobs, ids = S.webhook_classify("sonarr", {"eventType": "health", "series": {"id": True}})
        self.assertEqual((ev, jobs, ids), ("Health", ("fleet",), {}))
        self.assertEqual(S.webhook_classify("seerr", {"notification_type": "MEDIA_AVAILABLE", "media": {
            "tmdbId": "603", "tvdbId": ""}}), ("MEDIA_AVAILABLE", ("requests-audit",), {"tmdb": 603}))
        self.assertEqual(S.webhook_classify("tautulli", {"event": "created", "rating_key": "99"})[1],
                         ("plex-addedat", "plex-check"))
        self.assertEqual(S.webhook_classify("radarr", {"eventType": "Test"})[1], ())
        self.assertEqual(S.webhook_classify("radarr", {"movie": {"id": 2 ** 40}})[2], {})


class Debounce(C.ServiceBase):
    def svc_with(self, **jobs):
        svc = self.service(dict({"drift": {"enabled": False}, "import-check": {}, "upgrade-report": {}}, **jobs))
        svc.queue.clear()
        for n in svc.next:
            svc.next[n] = None                    # only webhook runs in these tests
        return svc

    def test_a_burst_queues_each_job_once(self):
        svc = self.svc_with()
        for _ in range(5):
            rec = svc.webhook_event("radarr", DOWNLOAD)
        self.assertEqual(rec["queued"], ["import-check", "upgrade-report"])
        svc.tick()
        self.assertEqual(self.runner.calls, [])     # still settling
        self.clock.advance(seconds=S.WEBHOOK_SETTLE + 1)
        svc.tick()
        svc.tick()
        self.assertEqual(sorted(self.runner.calls), ["import-check", "upgrade-report"])
        # the next event waits for the job's minimum gap, and a burst still runs it once
        self.runner.calls.clear()
        svc.webhook_event("radarr", DOWNLOAD)
        svc.webhook_event("radarr", DOWNLOAD)
        self.clock.advance(seconds=S.WEBHOOK_SETTLE + 1)
        svc.tick()
        self.assertEqual(self.runner.calls, [])                   # both ran a moment ago
        self.clock.advance(seconds=S.WEBHOOK_JOB_EVERY)
        svc.tick()
        svc.tick()
        self.assertEqual(self.runner.calls, ["upgrade-report"])
        self.clock.advance(seconds=S.WEBHOOK_JOB_EVERY_JOB["import-check"])
        for _ in range(3):
            svc.tick()
        self.assertEqual(self.runner.calls, ["upgrade-report", "import-check"])

    def test_disabled_writers_and_jobs_are_not_queued(self):
        svc = self.svc_with(**{"import-check": {"enabled": False}})
        rec = svc.webhook_event("radarr", DOWNLOAD)
        self.assertEqual(rec["queued"], ["upgrade-report"])
        self.assertIn("off", rec["skipped"]["import-check"])
        self.assertIn("once you turn it on", rec["skipped"]["plex-addedat"])
        self.assertIn("repair-imports", rec["skipped"])
        rec = svc.webhook_event("radarr", {"eventType": "Grab"})
        self.assertIn("queue-clean", rec["skipped"])          # off in this config
        self.clock.advance(minutes=10)
        for _ in range(4):
            svc.tick()
        self.assertEqual(self.runner.calls, ["upgrade-report"])

    def test_enabled_writer_runs_as_scheduled_never_with_more(self):
        svc = self.svc_with(**{"plex-addedat": {"enabled": True, "every_hours": 1}})
        svc.next["plex-addedat"] = None
        rec = svc.webhook_event("tautulli", {"event": "created"})
        self.assertIn("plex-addedat", rec["queued"])
        self.clock.advance(seconds=S.WEBHOOK_SETTLE_JOB["plex-addedat"] + 1)
        args = []
        orig = self.runner.run

        def run(name, a, log, should_abort=lambda: False):
            args.append((name, list(a)))
            return orig(name, a, log, should_abort)
        self.runner.run = run
        for _ in range(3):
            svc.tick()
        got = [a for n, a in args if n == "plex-addedat"]
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0][-len(S.JOB_ARGS["plex-addedat"]):], S.JOB_ARGS["plex-addedat"])
        # turned off between the event and its run: dropped
        svc.svc["jobs"]["plex-addedat"]["enabled"] = False
        svc.webhook_event("tautulli", {"event": "created"})
        self.clock.advance(seconds=S.WEBHOOK_JOB_EVERY + S.WEBHOOK_SETTLE_JOB["plex-addedat"] + 1)
        svc.tick()
        self.assertEqual(len([a for n, a in args if n == "plex-addedat"]), 1)

    def test_queue_clean_keeps_its_own_apply_rule(self):
        svc = self.svc_with(**{"queue-clean": {"every_hours": 0.5}})   # apply not set: report only
        svc.next["queue-clean"] = None
        args = []
        orig = self.runner.run
        def run(n, a, log, should_abort=None):
            args.append(list(a))
            return orig(n, a, log)
        self.runner.run = run
        svc.webhook_event("sonarr", {"eventType": "ManualInteractionRequired"})
        self.clock.advance(minutes=1)
        svc.tick()
        self.assertEqual(len(args), 1)
        self.assertNotIn("--apply", args[0])


class Http(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        self.slow = []
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: self.slow.append(1)))
        p.start()
        self.addCleanup(p.stop)
        for n in ("import-check", "upgrade-report"):
            self.svc.svc["jobs"][n].pop("enabled", None)
        self.svc.queue.clear()
        for n in self.svc.next:
            self.svc.next[n] = None

    def login(self):
        code, _, h = self.req("POST", "/settings/password", dict(self.origin, Accept="text/html"),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return dict(self.origin, Cookie=h["Set-Cookie"].split(";")[0])

    def make(self, ck, source="radarr", action="create"):
        form = {"source": source, "action": action}
        if action == "rotate":       # the confirm page's own form (1.1.0: with its single-use token)
            form = _testenv.with_ctok(self.req, S.WEBHOOK_POST, ck, dict(form, confirmed="1"))
        code, body, _ = self.req("POST", S.WEBHOOK_POST, dict(ck, Accept="text/html"), form)
        self.assertEqual(code, 200, body)
        url = re.search(r"http://[^<\s]+/api/webhooks/" + source + r"/[A-Za-z0-9_-]+", body.decode()).group(0)
        return url.split(f":{self.port}", 1)[1], body.decode()

    def hook(self, path, body=None, headers=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        data = raw if raw is not None else json.dumps(body if body is not None else DOWNLOAD).encode()
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        c.request("POST", path, body=data, headers=h)
        r = c.getresponse()
        out = (r.status, r.read())
        c.close()
        return out

    def everything_shown_or_logged(self, ck):
        text = ""
        for p in ("/settings", "/activity", "/", "/api/status"):
            text += self.req("GET", p, ck)[1].decode()
        for f in os.listdir(os.path.join(self.svc.state_dir, "logs")):
            with open(os.path.join(self.svc.state_dir, "logs", f)) as fh:
                text += fh.read()
        with open(self.svc.state_path) as fh:
            text += fh.read()
        with open(self.svc.secrets_path) as fh:
            text += fh.read()
        return text

    def test_needs_a_login_and_the_page(self):
        self.start()
        code, _, h = self.req("POST", S.WEBHOOK_POST, dict(self.origin, Accept="text/html"),
                              {"source": "radarr", "action": "create"})
        self.assertIn("error=", h["Location"])                 # no password yet: nothing made
        self.assertFalse(os.path.exists(self.svc.secrets_path))
        ck = self.login()
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, {}, {"source": "radarr", "action": "create"})[0], 403)
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, self.origin, {"source": "radarr", "action": "create"})[0],
                         401)
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, ck, {"source": "nzbget", "action": "create"})[0], 400)

    def test_remove_needs_a_login_too(self):
        """1.2.10 (W4-1): the login went and "No login on this network" was picked: anyone at home could press Remove"""
        self.start()
        self.make(self.login())
        with mock.patch.object(self.svc, "auth_on", return_value=False), self.assertRaisesRegex(ValueError, "set a password first"):
            self.svc.remove_webhook("radarr")
        self.assertIn("radarr", self.svc._hooks(self.svc._store()))
        self.svc.remove_webhook("radarr")
        self.assertNotIn("radarr", self.svc._hooks(self.svc._store()))

    def test_a_slow_calls_log_line_holds_no_secret(self):
        self.start()
        path, _ = self.make(self.login())
        with mock.patch.object(S, "SLOW_PAGE_SECS", 0):
            self.assertEqual(self.hook(path)[0], 200)
        for _ in range(100):
            with open(self.svc.log("service").path) as fh:         # the raw file: the Logs page redacts it anyway
                text = fh.read()
            if "slow page: POST /api/webhooks/" in text:
                break
            time.sleep(0.02)
        self.assertIn("slow page: POST /api/webhooks/", text)
        self.assertNotIn(path.rsplit("/", 1)[1], text)

    def test_secret_auth_queue_and_never_shown_again(self):
        self.start()
        ck = self.login()
        path, created = self.make(ck)
        secret = path.rsplit("/", 1)[1]
        self.assertGreaterEqual(len(secret), 40)
        self.assertIn("not shown again", created)
        self.assertIn("through a tunnel or a", created)
        code, body = self.hook(path)
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(body)["queued"], ["import-check", "upgrade-report"])
        self.assertEqual(self.slow, [])
        # no cookie, no Origin: the secret alone lets it in, and only to queue
        self.assertEqual(self.svc.webhook_stats["radarr"]["count"], 1)
        settings = self.req("GET", "/settings?tab=integrations", ck)[1].decode()
        self.assertIn("Rotate", settings)
        activity = self.req("GET", "/activity", ck)[1].decode()
        self.assertIn("Download (upgrade)", activity)
        self.assertIn("movie 42", activity)
        self.assertNotIn("rm -rf", activity)
        text = self.everything_shown_or_logged(ck)
        self.assertNotIn(secret, text)
        self.assertNotIn("rm -rf", text)                        # body text is never kept
        self.assertIn("webhook from radarr", text)
        self.assertEqual(T.redact(path), "/api/webhooks/[redacted]")
        # wrong source for the secret, wrong secret, malformed: 404, each costs a wrong answer
        for bad in (path.replace("/radarr/", "/sonarr/"), path[:-3] + "AAA", "/api/webhooks/radarr/short",
                    "/api/webhooks/x"):
            self.assertEqual(self.hook(bad)[0], 404, bad)
        self.assertEqual(len(self.slow), 4)
        # rotate: the old URL stops working
        new, _ = self.make(ck, action="rotate")
        self.assertEqual(self.hook(path)[0], 404)
        self.assertEqual(self.hook(new)[0], 200)
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, ck, _testenv.with_ctok(
            self.req, S.WEBHOOK_POST, ck, {"source": "radarr", "action": "remove", "confirmed": "1"}))[0], 200)
        self.assertEqual(self.hook(new)[0], 404)

    def test_a_proxy_header_is_seen_empty_or_below_a_line_python_cannot_read(self):
        """the webhooks read a request's headers as the login lock does (Handler._proxied)"""
        self.start()
        path, _ = self.make(self.login())
        body = b'{"eventType": "Test"}'

        def raw(*lines):
            head = [f"POST {path} HTTP/1.1", f"Host: 127.0.0.1:{self.port}", *lines, f"Content-Length: {len(body)}"]
            with socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
                s.sendall(("\r\n".join(head) + "\r\n\r\n").encode("latin-1") + body)
                return int(s.makefile("rb").readline().split(b" ")[1])
        for lines in (["X-Forwarded-For:"], ["X_Forwarded_For: 8.8.8.8"], ["CF-Ray: 1"], ["Via: 1.1 proxy"],
                      ["Foo : bar", "X-Forwarded-For: 8.8.8.8"], ["nonsense", "X-Forwarded-For: 8.8.8.8"]):
            self.assertEqual(raw(*lines), 403, lines)
        # what the apps themselves send, and a header of the owner's own (the arrs' webhook form has a field for them)
        self.assertEqual(raw("User-Agent: Radarr/6.0.4 (alpine 3.22)", "Accept: application/json", "Accept-Encoding: gzip, br",
                             "Content-Type: application/json", "Connection: close", "Authorization: Basic bWFkZTp1cA==",
                             "X-Api-Key: made-up"), 200)
        self.assertEqual(raw("User-Agent: python-requests/2.32", "Accept: */*", "Connection: keep-alive"), 200)

    def test_flood_gate_rate_limit_and_body_cap(self):
        self.start()
        ck = self.login()
        path, _ = self.make(ck, "sonarr")
        with mock.patch.dict(S._SRC_BUSY, {"127.0.0.1": S.SOURCE_INFLIGHT}):
            self.assertEqual(self.hook(path)[0], 429)            # even the right secret waits out a flood
            self.assertEqual(self.hook(path[:-2] + "zz")[0], 429)
        self.assertEqual(self.slow, [])
        self.assertEqual(self.hook(path, raw=b"x" * (S.WEBHOOK_BODY_MAX + 1))[0], 413)
        self.assertEqual(self.hook(path, raw=b"not json")[0], 400)
        self.assertEqual(self.hook(path, raw=b"[1, 2]")[0], 400)
        self.assertEqual(self.hook(path, raw=b"[" * 5000 + b"]" * 5000)[0], 400)
        # browsers and proxies are refused before the secret is looked at
        self.assertEqual(self.hook(path, headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.hook(path, headers={"X-Forwarded-For": "1.2.3.4"})[0], 403)
        self.assertEqual(self.hook(path, headers={"CF-Connecting-IP": "1.2.3.4"})[0], 403)
        self.assertEqual(self.hook(path, headers={"Host": "evil.example"})[0], 421)
        n = S.WEBHOOK_RATE[0] - 4                  # the 413/400s above counted against the rate
        for _ in range(n):
            self.assertEqual(self.hook(path, {"eventType": "Grab"})[0], 200)
        self.assertEqual(self.hook(path, {"eventType": "Grab"})[0], 429)
        self.clock.advance(seconds=S.WEBHOOK_RATE[1] + 1)
        self.assertEqual(self.hook(path, {"eventType": "Test"})[0], 200)

    def test_a_whole_seasons_imports_in_a_minute_are_taken(self):
        """F18-8: 48 episodes at once, a Grab and an import each"""
        self.start()
        path, _ = self.make(self.login(), "sonarr")
        codes = {self.hook(path, {"eventType": e})[0] for _ in range(48) for e in ("Grab", "Download")}
        self.assertEqual(codes, {200})

    def test_token_for_all_and_unreadable_store(self):
        self.start(token=D.TOKEN, token_for="all")
        code, body, _ = self.req("POST", S.WEBHOOK_POST, {"Authorization": "Bearer " + D.TOKEN},
                                 {"source": "seerr", "action": "create"})
        self.assertEqual(code, 403)                       # made on the page only, never by a script's header
        ck = dict(self.origin, Authorization="Bearer " + D.TOKEN)
        path, _ = self.make(ck, "seerr")
        self.assertEqual(self.hook(path, {"notification_type": "MEDIA_AVAILABLE"})[0], 200)
        self.assertEqual(self.req("GET", "/activity")[0], 401)          # the pages keep their login
        with open(self.svc.secrets_path, "w") as fh:
            fh.write("{broken")
        self.assertEqual(self.hook(path, {"notification_type": "MEDIA_AVAILABLE"})[0], 404)


if __name__ == "__main__":
    unittest.main()
