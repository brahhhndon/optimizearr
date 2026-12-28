"""Pushes, the daily digest, the Delivery log and /api/summary in plain words: every alert key the service raises
has a title in the page's words, push bodies don't lead with arrtool's capitals or "exited with code", the digest
names each kind once, delivery results say what they mean (never a URL), and the dashboard fields gain their
word forms while the old ids stay. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, http.server, json, os, re, sys, threading, unittest, urllib.error, urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_page_routes as PR  # noqa: E402

SRC = _testenv.service_source()


def alert_keys():
    """every alert key the service can raise: the literal ones at the alert calls, Leaving Soon's three, and the
    keys built from a job id (each job), as the RUN_NOW test collects its list"""
    keys = set(re.findall(r"\.alert\(\s*\"([^\"]+)\"", SRC))
    keys |= set(re.findall(r"\"(leaving soon: (?:new|due|shrink))\"", SRC))
    keys |= {f"job failed: {j}" for j in S.JOB_ORDER} | {f"new to fix: {j}" for j in S.FIX_SOURCES} | {"new to fix: scan"}
    keys |= {"sweep waiting: mover", "sweep waiting: parity"}
    return keys


# arrtool's real summary lines (copied from its print sites), as alerts carry them
ARRTOOL_LINES = {
    "new release groups": "GROUPS REPORT: 2 new group(s): FLUX, NTb",
    "TRaSH lists changed": "TRASH WATCH: 3 new since the last run, 9 difference(s) in all",
    "Dictionarry lists changed": "DICT WATCH: 4 change(s) in Dictionarry's group lists",
    "arr settings changed": "ARR SETTINGS: 2 change(s) since the last run. It only reads: nothing was changed; no secret "
                            "was read",
    "fleet problems": "FLEET: 1 danger, 2 warning(s), 1 health error(s) on 3 instance(s), 1 new: radarr "
                      "IndexerStatusCheck",
    "upgrade loops": "UPGRADE REPORT: 2 title(s) looped 3+ times",
    "drift found": "DRIFT: radarr: format differs",
    "job failed: plex-check": "plex-check exited with code 2: ABORT: Plex: <urlopen error timed out>",
    "job failed: audit": "STOP: radarr: HTTP 401 Unauthorized (exit code 2)",
}


class Titles(unittest.TestCase):
    def test_every_alert_key_has_a_title_in_words(self):
        keys = alert_keys()
        self.assertGreater(len(keys), 25)
        for k in keys:
            self.assertNotEqual(S.alert_title(k), k, k)
            self.assertTrue(S.alert_fix(k)[1], k)                     # and a place to look

    def test_new_kinds_and_rules(self):
        self.assertEqual(S.alert_title("new release groups"), "New release groups to rank")
        self.assertEqual(S.alert_title("new to fix: fleet"), "New on To fix (from the Apps check)")
        self.assertEqual(S.alert_title("new to fix: scan"), "New on To fix")
        self.assertEqual(S.alert_title("new to fix: ../x"), "new to fix: ../x")       # never a job from text
        self.assertEqual(S.alert_title("resolved: verify failed"), "Fixed: Config check")
        self.assertEqual(S.alert_noun("job failed: plex-check"), "Plex check")
        self.assertEqual(S.alert_fix("state not writable")[1], "/system/about")
        self.assertEqual(S.alert_fix("service error")[2], "Service log")


class Bodies(unittest.TestCase):
    def test_push_bodies_lead_with_words(self):
        for key, line in ARRTOOL_LINES.items():
            body = S.alert_push_text(key, line)
            self.assertFalse(re.match(r"[A-Z]{2,} [A-Z]{2,}", body), (key, body))
            self.assertNotIn("exited with code", body, key)
            self.assertNotIn("urlopen", body, key)

    def test_each_kind_ends_with_what_to_do(self):
        self.assertTrue(S.alert_push_text("new release groups", ARRTOOL_LINES["new release groups"])
                        .endswith("Place them on Changes."))
        fleet = S.alert_push_text("fleet problems", S.fleet_alert_words(ARRTOOL_LINES["fleet problems"]))
        self.assertIn("1 serious finding, 2 warnings, 1 app health error across 3 libraries", fleet)
        self.assertIn("an indexer is failing", fleet)
        self.assertNotIn("IndexerStatusCheck", fleet)
        self.assertTrue(fleet.endswith("Open Apps."))

    def test_queue_and_pause_bodies_keep_the_raw_detail(self):
        q = S.queue_stop_words("SAFETY STOP (nothing removed there): radarr: 12 downloads would go (limit 10)")
        self.assertTrue(q.startswith("Queue cleaning stopped itself"))
        self.assertIn("12 of radarr's downloads", q)
        self.assertIn("Nothing was removed", q)
        self.assertIn("max_removals", q)
        line = "MOVER PAUSE RESUME HELD: 3 torrents this job stopped stay stopped: their client's writes are off"
        p = S.pause_held_words(line, "mover")
        self.assertTrue(p.startswith("Torrents paused for the mover could not be started again"))
        self.assertIn("MOVER PAUSE RESUME HELD", p)                  # the job's own word, last
        self.assertEqual(S.pause_held_words("odd line", "space"), "odd line")
        self.assertEqual(S.fleet_alert_words("FLEET: something new"), "FLEET: something new")

    def test_public_body_names_every_known_kind(self):
        for k in alert_keys():
            for level in ("high", "low", "resolved"):
                b = S.public_body("t", "Movie (2001) looped", level, k)
                self.assertFalse(b.startswith("Something changed."), (k, level, b))
                self.assertNotIn("Movie", b)
        self.assertEqual(S.public_body("t", "x", "low", "job failed: fleet"),
                         "A job failed: Apps check. Details are on the status page.")
        self.assertNotIn("failed: Apps check failed", S.public_body("t", "x", "low", "job failed: fleet"))

    def test_resolved_text(self):
        t = S.resolved_text("verify failed", "2 h", "the config check passed")
        self.assertEqual(t, "The config check passed; it had been open for 2 h. The upgrade search may run.")
        self.assertIn("under a minute", S.resolved_text("disk running out", "0 min"))


class Links(unittest.TestCase):
    """1.2.0: a push opens the page it is about; the link is one of the page's own fixed addresses"""
    BASE = "http://tower:8484"
    # no click field of their own get an "Open:" line instead
    TYPES = ("ntfy", "gotify", "pushover", "webhook", "discord-embed", "telegram", "slack", "apprise", "discord")

    def link(self, kind, key, level="low", base=BASE, **t):
        """the link a target of this type is sent, or None"""
        sent = []
        svc = mock.Mock(cfg={"notify": {"base_url": base}})
        t = dict({"type": kind.split("-")[0], "embeds": kind == "discord-embed", "details": True}, **t)
        with mock.patch.object(S, "notify_open", sent.append):
            S.Service._post_target(svc, t, "http://hook.invalid/x", "T", "Some Film (2001) in my-library /data/x", level, key)
        r = sent[0]
        if kind == "ntfy":
            return r.get_header("Click")
        d = json.loads(r.data)
        text = str(d.get("text") or d.get("body") or d.get("content") or "")
        if kind == "slack":
            text = text.replace("&amp;", "&")              # Slack's own escape: it shows and opens "&"
        said = text.split("\nOpen: ", 1)[1] if "\nOpen: " in text else None
        return {"gotify": lambda: d.get("extras", {}).get("client::notification", {}).get("click", {}).get("url"),
                "pushover": lambda: d.get("url"), "webhook": lambda: d.get("link"),
                "discord-embed": lambda: d["embeds"][0].get("url")}.get(kind, lambda: said)()

    def test_each_kind_opens_its_page_on_every_type(self):
        for key in sorted(alert_keys()):
            want = self.BASE + S.alert_fix(key)[1]
            for kind in self.TYPES:
                for level in ("high", "low", "resolved"):
                    self.assertEqual(self.link(kind, key, level), want, (kind, key, level))

    def test_a_new_to_fix_message_opens_the_new_tab(self):
        """1.2.10 (X5-3): it opened the first tab with rows, old ones"""
        for key in ("new to fix: scan", "new to fix: audit"):
            self.assertEqual(S.alert_page({}, key), "/fix?tab=new")
            self.assertEqual(S.alert_page({"requester": True}, key), "/")
        self.assertIn("href='/fix'>See all", S.render_fix([], tab="new"))          # a late tap: its rows are older now
        self.assertNotIn("See all of To fix", S.render_fix([], tab="problems"))

    def test_no_name_ever_gets_into_a_link(self):
        for href in ("/title?name=Some Film", "/title/Some%20Film", "//evil.invalid/x", "http://evil.invalid/", "/fix\n",
                     "/data/Some.Film.2001.mkv", ""):
            with mock.patch.object(S, "alert_fix", lambda k, h=href: ("w", h, "l")):
                self.assertEqual(S.alert_page({}, "x"), "/", href)
        for key in ("sweep waiting: Some Film", "new to fix: my-library", "job failed: ../x", "Some Film (2001)"):
            self.assertNotRegex(self.link("webhook", key), "Film|library|\\.\\.")

    def test_an_unknown_kind_and_no_address_are_as_before(self):
        for key in ("digest", "something new", "test", "", None):
            self.assertEqual(self.link("webhook", key), self.BASE + "/", key)
        self.assertEqual(self.link("ntfy", "drift found", base=self.BASE + "/"), self.BASE + "/fix?area=drift")   # one slash
        self.assertEqual(self.link("ntfy", "drift found", base="http://tower/opt"), "http://tower/opt/fix?area=drift")
        for kind in self.TYPES:
            self.assertIsNone(self.link(kind, "drift found", base=""), kind)

    def test_discord_escapes_all_but_its_own_link(self):
        body = f"a_b [x](http://e)\nOpen: {self.BASE}/changes#plan"
        t = {"type": "discord"}
        d = json.loads(S.target_request(t, "http://h.invalid/", "T", body, "high", "apply from the page failed",
                                        self.BASE).data)["content"]
        self.assertTrue(d.endswith(f"\nOpen: {self.BASE}/changes#plan"), d)
        self.assertIn(r"a\_b \[x\]\(http://e\)", d)
        d = json.loads(S.target_request(t, "http://h.invalid/", "T", "Open: http://e.invalid/a_b", "high", "drift found",
                                        self.BASE).data)["content"]
        self.assertIn(r"a\_b", d)                                        # an address in a message is still escaped

    def test_household_and_requester_keep_the_home_link(self):
        """they have no login here"""
        self.assertEqual(self.link("ntfy", "leaving soon: new"), self.BASE + "/leaving-soon")
        self.assertEqual(self.link("ntfy", "leaving soon: new", only=["leaving soon"]), self.BASE + "/")
        self.assertEqual(self.link("telegram", "leaving soon: new", only=["leaving soon"]), self.BASE + "/")
        self.assertEqual(self.link("ntfy", S.LS_FOR + "abc", requester="alice"), self.BASE + "/")


class LinkPages(PR.Base):
    def test_every_alert_link_opens(self):
        """over real HTTP, logged in: 200, not the 404 page and not a hop to another page"""
        for path in sorted({S.alert_page({}, k).split("#")[0] for k in alert_keys()}):
            self.assertNotEqual(path, "/")
            code, body, hdr = self.req("GET", path, self.ck)
            self.assertEqual(code, 200, (path, hdr.get("Location")))

    def test_the_login_goes_back_to_it(self):
        """not logged in: the login keeps the whole address, filters too"""
        for path in sorted({S.alert_page({}, k).split("#")[0] for k in alert_keys()}):
            self.assertEqual(S.login_next(path), path)


class Digest(unittest.TestCase):
    def test_no_doubled_keys_and_lists_one_per_line(self):
        items = [{"at": "1", "key": "leaving soon: new", "msg": "1 title(s) in 'LS' (radarr): A (2001)\n"
                                                                "2 title(s) in 'LS' (sonarr): B, C"},
                 {"at": "2", "key": "resolved: verify failed", "msg": "verify failed: resolved after 2 h (verify passed)"},
                 {"at": "3", "key": "drift found", "msg": "DRIFT: radarr: format differs"},
                 {"at": "4", "key": "new to fix: fleet", "msg": "Apps: 2. First: x."}]
        title, body = S.digest_message(items, {"verify failed": {}})
        self.assertEqual(title, "Optimizearr daily digest: 4 updates, 1 alert still open")
        for d in items:
            self.assertNotIn(f"{d['key']}: {d['key']}", body)
        self.assertNotIn("verify failed: verify failed", body)
        self.assertIn("- Fixed: Config check: ", body)
        self.assertIn("  · 1 title in 'LS' (radarr): A (2001)", body)
        self.assertIn("- Edits in Radarr or Sonarr: ", body)
        self.assertNotIn("DRIFT:", body)
        # the no-details target still reads the counts from the new title
        self.assertEqual(S.public_body(title, body, "low", "digest"),
                         "4 things waited for the digest; 1 alert still open. Details are on the status page.")


class Delivery(unittest.TestCase):
    def test_every_status_in_words_and_never_a_url(self):
        for res, want in (("HTTP 400", "chat id"), ("HTTP 401", "Settings → Keys"), ("HTTP 403", "revoked"),
                          ("HTTP 404", "webhook was deleted"), ("HTTP 429", "rate-limiting"),
                          ("HTTP 502", "error of its own"), ("HTTP 503", "error of its own"),
                          ("error: URLError", "Couldn't reach"), ("error: TimeoutError", "Couldn't reach"),
                          ("error: gaierror", "Couldn't reach"), ("error: SSLCertVerificationError", "certificate"),
                          ("error: ValueError", "Service log")):
            w = S.delivery_words(res, "telegram")
            self.assertIn(want, w, res)
            self.assertIn(res.replace("error: ", ""), w)            # the bare status stays, last
            self.assertNotIn("http", w.lower().replace("http ", ""))
        for ok in ("HTTP 200", "HTTP 204", "sent", "muted", "handed to the notifier", ""):
            self.assertEqual(S.delivery_words(ok, "ntfy"), "", ok)
        self.assertIn("user key", S.delivery_words("HTTP 400", "pushover"))
        self.assertTrue(S.delivery_words("HTTP 404", "webhook").startswith("The webhook"))
        self.assertIn("reach the webhook", S.delivery_words("error: URLError", "webhook"))

    def listener(self, code, body, headers=()):
        """a server on this machine that answers every POST with code and body, and notes the headers it got"""
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(h):
                h.rfile.read(int(h.headers.get("Content-Length") or 0))
                seen.append(dict(h.headers))
                # one Server header, as a real answer has
                (h.send_response_only if "Server" in dict(headers) else h.send_response)(code)
                for k, v in headers:
                    h.send_header(k, v)
                h.send_header("Content-Length", str(len(body)))
                h.end_headers()
                h.wfile.write(body)
            do_GET = do_POST

            def log_message(h, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(t.join)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_port}", seen

    def post(self, url):
        t = {"type": "discord", "url_env": "NW_LOCAL"}
        try:
            return S.delivery_result(S.notify_open(S.target_request(t, url + "/hook", "T", "b", "low")))
        except urllib.error.HTTPError as e:
            return S.delivery_result(None, e)

    def test_every_client_names_itself(self):
        """1.1.6: Cloudflare in front of Discord refuses Python's own name (error 1010), so nothing arrived"""
        url, seen = self.listener(200, b"{}")
        want = f"Optimizearr/{S.arrtool.VERSION}"
        self.assertEqual(self.post(url), "HTTP 200")
        for op in (S.arrtool._OPENER, S.arrtool._SIDE_OPENER, S.arrtool._PLEX_OPENER,
                   S.arrtool.named_opener(S.arrtool._NoWriteRedirect)):
            op.open(url + "/x", timeout=20).close()
        self.assertEqual([h["User-Agent"] for h in seen], [want] * 5)
        op = S.arrtool._OPENER                               # a request that names itself keeps its own name
        op.open(urllib.request.Request(url, headers={"User-Agent": "own"}), timeout=20).close()
        self.assertEqual(seen[-1]["User-Agent"], "own")

    def test_a_cloudflare_refusal_does_not_blame_the_webhook(self):
        for code, body, headers, want in (
                (403, b"error code: 1010", (), "HTTP 403 Cloudflare 1010"),
                (403, b"<html><span class=\"cf-error-code\">1020</span>", (), "HTTP 403 Cloudflare 1020"),
                (403, b"<html>Just a moment", (("cf-mitigated", "challenge"),), "HTTP 403 Cloudflare"),
                (403, b"<h1><span>Error</span> <span>1010</span></h1>", (("Server", "cloudflare"),), "HTTP 403 Cloudflare 1010"),
                (403, b"<h1>Error 1010</h1>", (), "HTTP 403"),              # another server's page
                (403, b'{"message": "Missing Permissions", "code": 50013}', (), "HTTP 403"),
                (404, b'{"message": "Unknown Webhook", "code": 10015}', (("Server", "cloudflare"),), "HTTP 404")):
            with self.subTest(body=body):
                res = self.post(self.listener(code, body, headers)[0])
                self.assertEqual(res, want)
                w = S.delivery_words(res, "discord")
                if "Cloudflare" in res:
                    self.assertIn("may be fine: keep them", w)
                    self.assertNotIn("revoked", w)
                else:
                    self.assertNotIn("Cloudflare", w)

    def test_cloudflare_that_cant_reach_the_service_isnt_a_block(self):
        for n in ("1016", "1033"):
            res = self.post(self.listener(530, f"error code: {n}".encode())[0])
            self.assertEqual(res, f"HTTP 530 Cloudflare {n}")
            w = S.delivery_words(res, "ntfy")
            self.assertIn("in front of ntfy, couldn't reach it", w)
            self.assertNotIn("blocked", w)

    def test_the_log_shows_the_meaning_under_the_status(self):
        h = S.render_notify_log([{"at": "2026-12-12T08:00:00", "target": "discord", "key": "verify failed",
                                  "level": "high", "result": "HTTP 404"},
                                 {"at": "2026-12-12T08:00:00", "target": "ntfy", "key": "verify failed",
                                  "level": "high", "result": "HTTP 200"}], {})
        self.assertIn("HTTP 404<br><small class=mut>Discord doesn&#x27;t know this address", h)
        self.assertEqual(h.count("<br><small class=mut>"), 1)


class ServiceFlows(C.ServiceBase):
    def test_fixed_push_and_dashboard_fields(self):
        svc = self.service(jobs={})
        got = []
        svc.notifier = lambda t, m, level=None, key=None: got.append((t, m))
        svc.alert("verify failed", "Config check failed: radarr: a test release didn't score as expected.")
        s = svc.summary()
        self.assertEqual(s["open_problems"], ["verify failed"])                    # the stable ids, as before
        self.assertEqual(s["open_problems_text"], ["Config check failed"])
        self.assertIsInstance(s["failing_jobs"], list)
        self.assertEqual(len(s["failing_jobs_text"]), len(s["failing_jobs"]))
        self.clock.advance(hours=2)
        svc.resolve("verify failed", "the config check passed")
        title, body = got[-1]
        self.assertEqual(title, "Optimizearr: fixed: Config check")
        self.assertEqual(body, "The config check passed; it had been open for 2 h. The upgrade search may run.")

    def test_failing_job_text_is_its_label(self):
        svc = self.service(jobs={})
        svc.jobs["fleet"] = dict(svc.jobs.get("fleet") or {}, rc=2, fails=2, last=S.iso(self.clock()))
        s = svc.summary()
        for i, j in enumerate(s["failing_jobs"]):
            self.assertEqual(s["failing_jobs_text"][i], S.job_label(j)[0])

    def test_send_test_failure_says_why(self):
        self.cfg["notify"] = {"targets": [{"type": "discord", "url_env": "NW_HOOK"}]}
        self.addCleanup(os.environ.pop, "NW_HOOK", None)
        os.environ["NW_HOOK"] = "http://discord.invalid/api/webhooks/secret-path"
        svc = self.service(jobs={})
        import urllib.error

        def boom(req):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        old = S.notify_open
        S.notify_open = boom
        self.addCleanup(setattr, S, "notify_open", old)
        with self.assertRaises(ValueError) as cm:
            svc.test_notify(0)
        msg = str(cm.exception)
        self.assertTrue(msg.startswith("The test didn't arrive. Discord doesn't know this address"), msg)
        self.assertNotIn("secret-path", msg)


if __name__ == "__main__":
    unittest.main()
