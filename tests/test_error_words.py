"""error_words / error_html: every error the page shows reads plain words first (what happened, what to do, links
built from checked names), with the exact error kept after it, never dropped and never invented"""
import html
import re
import unittest
from unittest import mock

import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: F401,E402
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

# one input per class -> the class
CLASSES = (
    ("radarr: <urlopen error [Errno 111] Connection refused>", "down"),
    ("ERROR: radarr: connection refused (http://radarr:7878)", "down"),
    ("radarr: HTTP Error 401: Unauthorized", "key"),
    ("GET /api/v3/system/status: HTTP 401 (wrong API key, or a proxy in front wants its own login) ", "key"),
    ("the arr refused this key (check it in the arr: Settings → General → API Key)", "key"),
    ("qBittorrent login refused (HTTP 403); not retried", "login"),
    ("environment variable not set: SONARR_API_KEY (API key for sonarr). Export it before running, or save the key "
     "on the page's Settings", "unset"),
    ("radarr: GET /api/v3/queue: timed out", "timeout"),
    ("radarr: <urlopen error [Errno -2] Name or service not known>", "dns"),
    ("sonarr: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate "
     "(_ssl.c:1129)>", "tls"),
    ("qBittorrent GET app/version: got a web page, not JSON. A login page or a reverse proxy is answering: point the "
     "url at the app itself (http://host:port, plus its URL Base if it has one) and check the API key", "webpage"),
    ("GET /api/v3/system/status: HTTP 302 (redirected to another host; refused (set the URL to the final address)) ",
     "redirect"),
    ("radarr: GET /api/v3/movie/403: HTTP 404", "notfound"),
    ("sonarr: HTTP 503 Service Unavailable", "starting"),
    ("STOP: radarr: HTTP Error 502: Bad Gateway", "starting"),
    ('GET /api/v3/system/status: HTTP 500 {"message":"database is locked"}', "applocked"),
    ('GET /api/v3/system/status: HTTP 500 {"message":"Sequence contains no elements"}', "apperror"),
    # 1.3.0 (U8-7): what an app says about its own side
    ('radarr: GET /api/v3/movie: HTTP 500 {"message":"database disk image is malformed"}', "appdb"),
    ('radarr: PUT /api/v3/movie/1: HTTP 500 {"message":"database or disk is full"}', "appdisk"),
    ("sonarr: POST /api/v3/command: HTTP 500 No space left on device", "appdisk"),
    # 1.3.0 (U8-6): the app's own code says who answered; its words are about something else
    ("radarr: POST /api/v3/command: HTTP 500 download client: Connection refused", "apperror"),
    ("radarr: GET /api/v3/queue: HTTP 500 The operation has timed out", "apperror"),
    ("radarr: GET /api/v3/release: HTTP 409 indexer answered HTTP 401 Unauthorized", "refusedreq"),
    ("radarr: POST /api/v3/downloadclient/test: HTTP 400 wrong password", "refusedreq"),
    ("radarr: connection refused", "down"),
    ("POST /api/v3/command: HTTP 400 {\"message\":\"Movie not found\"}", "refusedreq"),
    ("Expecting value: line 1 column 1 (char 0)", "notjson"),
    ("radarr: ConnectionError: GET /api/v3/queue: IncompleteRead: IncompleteRead(0 bytes read)", "notjson"),
    ("[Errno 28] No space left on device: '/config/state/x'", "disk"),
    ("[Errno 30] Read-only file system: '/config/instances.json'", "disk"),
    ("PermissionError: [Errno 13] Permission denied: '/config/state/x'", "permission"),
    ("STOP: permission denied: /config/state/jobs.json. Check the container's PUID/PGID", "permission"),
    ("[Errno 2] No such file or directory: '/host/cache'", "missing"),
    ("GET /api: HTTP 400 (the app refused this host name: add radarr to the app's allowed hosts; in SABnzbd, to host_whitelist) x",
     "host"),
    ("SABnzbd: HTTP 403 on /api (the app refused this host name: add sab to the app's allowed hosts; in SABnzbd, to host_whitelist)",
     "host"),                                                # 1.3.0: said its key was refused
    ("SABnzbd: HTTP 403 on /api" + T.host_refused_hint(403, "denied - X-Forwarded-For received from 172.20.0.9, which is not in "
                                                       "xff_trusted_hosts", "http://sab.example/"), "proxy"),
    ("local connection: connection.host (the server's address) is not set", "setup"),
    ("CRASHED: see the traceback above", "bug"),
    ("audit exited with code 2: KeyError: 'qualityProfileId'", "bug"),
    ("json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)", "notjson"),
    ("RuntimeError: weird {internal} state", "bug"),
    ("ZeroDivisionError happened in {x}", "unknown"),
    ("2 libraries, 1 download client down", "said"),
    # summaries that are already sentences: not "isn't answering", not "something went wrong"
    ("FLEET: 0 danger, 1 warning, 0 health errors on 2 library(ies); 3 not reachable", "said"),
    ("QUEUE CLEAN SAFETY STOP: 14 of 18 downloads would be removed, more than the limit of 5 a run.", "said"),
    ("TIMED OUT: Trash-watch ran past its 30-minute limit and was stopped", "said"),
    ("radarr: not reachable", "down"),
)


class Classes(unittest.TestCase):
    def test_each_class(self):
        for text, kind in CLASSES:
            self.assertEqual(S.error_words(text).kind, kind, text)

    def test_a_title_id_is_not_a_refused_key(self):
        ew = S.error_words("radarr: GET /api/v3/movie/403: HTTP 404")
        self.assertEqual(ew.kind, "notfound")
        self.assertNotIn("key", ew.said.lower())

    def test_who_sent_the_request(self):
        ew = S.error_words("APPLY FAILED: radarr: PUT /api/v3/customformat/12: HTTP 500 Internal Server Error")
        self.assertTrue(ew.head.startswith("radarr answered with an error"), ew.head)

    def test_a_redirect_answered(self):
        ew = S.error_words("HTTP 302 (redirected to another host; refused)", lib="radarr")
        self.assertEqual(ew.kind, "redirect")
        self.assertNotIn("isn't answering", ew.said)

    def test_a_login_page_is_not_a_refused_key(self):
        ew = S.error_words("GET /api/v3/system/status: got a web page, not JSON. A login page or a reverse proxy is "
                           "answering: point the url at the app itself and check the API key", lib="radarr")
        self.assertEqual(ew.kind, "webpage")
        self.assertNotIn("tab=keys", ew.fix)

    def test_bug_or_not(self):
        self.assertFalse(S.looks_like_bug("PermissionError: [Errno 13] Permission denied: '/config/state/x'"))
        self.assertFalse(S.looks_like_bug("OSError: [Errno 28] No space left on device"))
        self.assertFalse(S.looks_like_bug("FileNotFoundError: [Errno 2] No such file or directory: '/host/cache'"))
        self.assertFalse(S.looks_like_bug("json.decoder.JSONDecodeError: Expecting value"))
        self.assertFalse(S.looks_like_bug("RuntimeError: GET /api/v3/queue: HTTP 500"))
        self.assertFalse(S.looks_like_bug("QbitError: qBittorrent not reachable"))
        self.assertTrue(S.looks_like_bug("CRASHED: see the traceback above"))
        self.assertTrue(S.looks_like_bug("x\nCRASHED: see the traceback above"))
        self.assertTrue(S.looks_like_bug("urllib.foo.BarError: unexpected"))
        self.assertTrue(S.looks_like_bug("audit exited with code 2: KeyError: 'qualityProfileId'"))

    def test_dns_keeps_the_library(self):
        raw = "radarr: <urlopen error [Errno -2] Name or service not known>"
        self.assertTrue(S.friendly_error(raw).startswith("radarr: its host name doesn't resolve"))
        self.assertNotIn("7878", S.friendly_error(raw))
        ew = S.error_words(raw, lib="radarr")
        self.assertTrue(ew.head.startswith("radarr "))
        self.assertIn("radarr", ew.detail)
        self.assertIn("href='/settings?tab=libraries#lib-radarr'", ew.fix)

    def test_permission_says_read_or_write(self):
        self.assertIn("read or write", S.friendly_error("[Errno 13] Permission denied: '/config/x'"))
        self.assertIn("read or write", S.error_words("[Errno 13] Permission denied: '/config/x'").said)


# real errors from the arrtool and service raise sites (notes A and B of the round 18 review)
REAL = [t for t, _ in CLASSES] + [
    "not reachable at http://radarr:7878: <urlopen error [Errno 111] Connection refused>",
    "Plex /library/sections: HTTP 401",
    "Jellyfin /System/Info: <urlopen error timed out>",
    "Seerr: HTTP 403 on /api/v1/request",
    "Seerr: Expecting value: line 1 column 1 (char 0)",
    "qBittorrent login failed (wrong user or password?); not retried",
    "Transmission session-get: HTTP 401",
    "Deluge <method>: not a JSON object",
    "rTorrent d.multicall2: not an XML-RPC answer (ExpatError)",
    "the test timed out (60 s)",
    "Tautulli refused the key",
    "Remove of Dune: radarr: DELETE /api/v3/queue/12: HTTP 500 {\"message\":\"" + "x" * 300 + "\"}",
    "that would make the config fail to load: config: instance radarr mode must be tiered, ladder, addon or protect",
    "The upgrade search exited with code 2: STOP: journal: no space left on device: /config/state/journal/x.jsonl.",
    "the tool printed something that isn't JSON (Expecting value)",
    "Its appdata folder is gone (deleted or archived).",
]


def visible(h):
    return html.unescape(re.sub(r"<[^>]+>", "", h))


class Rendering(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(S, "KEY_ENV_FN", lambda kind, name=None: {"radarr": "RADARR_API_KEY"}.get(name or kind))
        p.start()
        self.addCleanup(p.stop)

    def test_plain_first_then_the_exact_error(self):
        for raw in REAL:
            h = S.error_html(S.error_words(raw, lib="radarr"))
            self.assertTrue(h.startswith("<span class=errp>"), raw)
            ew = S.error_words(raw, lib="radarr")
            if ew.detail:
                self.assertIn("class=errd", h, raw)
                self.assertLess(h.index("errp"), h.index("errd"), raw)
                self.assertIn(ew.detail, visible(h[h.index("class=errd"):]), raw)

    def test_the_raw_text_is_never_dropped(self):
        for raw in REAL:
            ew = S.error_words(raw)
            seen = visible(S.error_html(ew))
            # an arrtool STOP line is read without its "STOP: " (never as "Refused: …", which isn't the tool's line)
            core = S._clean_error(re.sub(r"^STOP:\s*", "", S._EXITED_RX.sub("", raw)))
            core = S._ERR_EXPORT_RX.sub("", core).rstrip(" .")
            # the exact error (cleaned of the tool's wrapping) is in the detail, or the plain line is that text itself
            self.assertTrue(any(x[:80] in seen for x in (core, S.friendly_error(core), raw)), (raw, seen))

    def test_short_is_a_line_long_is_a_fold(self):
        short = S.error_html(S.error_words("radarr: connection refused", lib="radarr"))
        self.assertIn("<small class=errd>The exact error: <code>radarr: connection refused</code></small>", short)
        long = S.error_html(S.error_words(REAL[-5]))
        self.assertIn("<details class=errd><summary>The exact error</summary>", long)
        self.assertIn("x" * 300, long)                      # whole, not cut at 300

    def test_no_link_from_the_error_text(self):
        for raw in REAL + ["<urlopen error [Errno 111] Connection refused> http://evil.example/x'><script>"]:
            h = S.error_html(S.error_words(raw, "evil'><x", "a'b"))
            for href in re.findall(r"href='([^']*)'", h):
                self.assertTrue(href.startswith(("/settings?", "/system/about", "/changes")), href)
            assert_scripts_ok(self, h)

    def test_unknown_says_so_and_points_at_the_bundle(self):
        ew = S.error_words("ZeroDivisionError happened in {x}")
        self.assertEqual(ew.head, "Something went wrong")
        self.assertIn("/system/about#support", ew.fix)
        self.assertEqual(ew.detail, "ZeroDivisionError happened in {x}")

    def test_strong_head_for_a_row(self):
        h = S.error_html(S.error_words("connection refused", lib="radarr"), strong=True, after_head=" · 3 jobs failed")
        self.assertTrue(h.startswith("<span class=errp><b>radarr isn&#x27;t answering · 3 jobs failed</b>: is it"))


class UnreachableList(unittest.TestCase):
    def test_no_stray_bracket_after_the_fix_links(self):
        # Apps → Not reachable: the exact error is a block, so it must not sit inside "( … )"
        for err in ("<urlopen error [Errno 111] Connection refused>", "HTTP Error 401: Unauthorized", "x" * 200,
                    "Its appdata folder is gone (deleted or archived)."):
            h = S.unreachable_links(["radarr"], {"radarr": err})
            self.assertNotIn(")</span>", h.replace("(deleted or archived)", ""))
            self.assertNotIn("<span class=mut>(", h)
            self.assertIn("radarr", visible(h))
            if "errd" in h:
                self.assertTrue(h.rstrip().endswith(("</small>", "</details>")), h)


class Helpers(unittest.TestCase):
    def test_exit_and_timeout_words(self):
        self.assertEqual(S.exit_words(2), "it refused or couldn't read something")
        self.assertEqual(S.exit_words(124), "it ran past its time limit")
        self.assertEqual(S.exit_words(-9), "it was stopped")
        self.assertEqual(S.exit_words(5), "it stopped on an error")
        self.assertEqual(S.exit_words(None), "it stopped without saying why")
        self.assertIn("Nothing was changed", S.timeout_words("radarr"))
        self.assertIn("may still finish", S.timeout_words("radarr", wrote=True))

    def test_tasks_row_of_a_failed_job(self):
        jobs = {"audit": {"enabled": True, "rc": 2, "fails": 1,
                          "summary": "radarr: <urlopen error [Errno 111] Connection refused>"}}
        h = S.render_jobs(jobs, S.datetime.datetime.now())
        row = h[h.index("id='job-audit'"):]
        self.assertIn("radarr isn&#x27;t answering: is it running?", row)
        self.assertIn("exit code 2", visible(row))
        self.assertLess(row.index("errp"), row.index("errd"))
        h = S.render_jobs({"audit": {"enabled": True, "rc": 2, "fails": 1, "summary": ""}},
                          S.datetime.datetime.now())
        self.assertIn("refused or couldn", h)
        h = S.render_jobs({"verify": {"enabled": True, "rc": 1, "fails": 1,
                                      "summary": "VERIFY FAILED - the sweep is locked."}}, S.datetime.datetime.now())
        self.assertNotIn("VERIFY FAILED", h.split("class=errd")[0])     # words first; arrtool's line only as detail

    def test_to_fix_rows_say_what_status_says(self):
        msg = "audit exited with code 2: radarr: HTTP Error 401: Unauthorized"
        ew = S.problem_words("job failed: audit", msg)
        self.assertEqual(ew.kind, "key")
        body, _ = S.problem_html("job failed: audit", msg)
        self.assertIn(S._e(ew.head), body)



class ToFixRow(D.HttpBase):
    def test_to_fix_problem_row(self):
        self.start()
        self.svc.problems["job failed: audit"] = {"since": S.iso(self.clock()), "reminders": 0,
                                                  "msg": "audit exited with code 2: KeyError: 'x'"}
        it = next(i for i in self.svc.fix_items() if i["area"] == "problem")
        self.assertIn("a bug, not a setting", it["detail"])
        self.assertIn("KeyError", it["detail"])                      # the exact error kept
        self.assertIn("support bundle", it["fix"])


if __name__ == "__main__":
    unittest.main()
