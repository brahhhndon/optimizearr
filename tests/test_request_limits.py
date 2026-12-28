"""Page limits and hardening: a whole-request deadline on POST bodies, a cap per address and health-only slots, the
ForwardAuth range warning and a header-less trusted_proxy, an unlisted proxy in front of a login, the support bundle's
IPv6 / email / requester scrubbing, a short page token, /healthz's fixed config text, ffprobe's minimal environment,
owner and viewer passwords kept apart, Unicode line breaks refused, Discord markdown escaped, fast page lookups, the
Discard confirm, the queue-remove confirm's words, "showing N of M", Leaving Soon's wording, the jobs tile before
anything ran, the weekly job count, contrast, HTML nesting and empty titles. Offline: a real page server on 127.0.0.1
where one is needed."""
import json, os, socket, subprocess, sys, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_page_auth as PA  # noqa: E402

PW = PA.PW


def contrast(fg, bg):
    def lum(h):
        h = h.lstrip("#")
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    a, b = lum(fg), lum(bg)
    return (max(a, b) + .05) / (min(a, b) + .05)


class Server(unittest.TestCase):
    def serve(self):
        srv = S.make_server(mock.Mock(), 0, "127.0.0.1")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv, srv.server_address[1]

    def test_per_address_cap(self):
        with mock.patch.object(S, "PER_ADDRESS", 2), mock.patch.object(S, "HEADER_DEADLINE", 30):
            srv, port = self.serve()
            held = [socket.create_connection(("127.0.0.1", port)) for _ in range(2)]
            for h in held:
                self.addCleanup(h.close)
            time.sleep(0.2)
            s3 = socket.create_connection(("127.0.0.1", port), timeout=5)
            self.addCleanup(s3.close)
            self.assertTrue(s3.recv(100).startswith(b"HTTP/1.0 503"))     # the third from one address: refused
            for h in held:
                h.close()
            deadline = time.time() + 5
            while srv.per_addr and time.time() < deadline:
                time.sleep(0.05)
            self.assertEqual(srv.per_addr, {})                            # every slot given back

    def test_slow_body_is_cut_off(self):
        """a POST body dripped a byte at a time held its slot for hours (the 30 s timeout is per read)"""
        class Svc:
            def __getattr__(self, k):
                raise AttributeError(k)
        h = S.Handler.__new__(S.Handler)
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        h.connection, h.rfile, h.timeout = a, a.makefile("rb"), 30
        b.sendall(b"ab")
        with mock.patch.object(S, "BODY_DEADLINE", 0.6):
            t0 = time.time()
            with self.assertRaises(ValueError):
                h._read_body(10)
            self.assertLess(time.time() - t0, 3)
            self.assertTrue(h.close_connection)
        b.sendall(b"0123456789")
        h2 = S.Handler.__new__(S.Handler)
        h2.connection, h2.rfile, h2.timeout = a, a.makefile("rb"), 30
        self.assertEqual(h2._read_body(10), b"0123456789")               # a body that arrives in time is read whole


class ProxyConfig(unittest.TestCase):
    def test_header_null_means_no_forward_auth(self):
        tp = S.trusted_proxy_config({"cidrs": ["172.18.0.5/32"], "header": None})
        self.assertIsNone(tp["header"])
        self.assertEqual(tp["wide"], [])
        h = S.Handler.__new__(S.Handler)
        h.service = mock.Mock(svc={"trusted_proxy": tp})
        h.client_address = ("172.18.0.5", 1)
        h.headers = {"Remote-User": "x"}
        self.assertIsNone(h._forward_user())
        with self.assertRaises(ValueError):                              # left out is still a mistake
            S.trusted_proxy_config({"cidrs": ["172.18.0.5/32"]})

    def test_wide_range_is_named(self):
        tp = S.trusted_proxy_config({"cidrs": ["172.18.0.0/16", "172.18.0.5/32"], "header": "Remote-User"})
        self.assertEqual(tp["wide"], ["172.18.0.0/16"])

    def test_docs_example_is_one_address(self):
        doc = _testenv.read(os.path.join(os.path.dirname(HERE), "docs", "status-page.md"))
        self.assertIn('"cidrs": ["172.18.0.5/32"]', doc)
        self.assertNotIn('"cidrs": ["172.18.0.0/16"]', doc)


class UnlistedProxy(PA.Base):
    def test_status_names_an_unlisted_proxy_in_front_of_a_login(self):
        self.start()
        cookie = self.set_password()
        self.req("GET", "/", dict(cookie, **{"X-Forwarded-For": "203.0.113.9"}))
        self.assertEqual(self.svc.proxy_untrusted_warning(), "127.0.0.1")
        page = self.req("GET", "/", cookie)[1].decode()
        self.assertIn("isn't listed as trusted", page)
        self.assertIn("(service.trusted_proxy)", page)
        self.svc.svc["trusted_proxy"] = S.trusted_proxy_config({"cidrs": ["127.0.0.1/32"], "header": None})
        self.svc.proxy_untrusted = None
        self.req("GET", "/", dict(cookie, **{"X-Forwarded-For": "203.0.113.9"}))
        self.assertIsNone(self.svc.proxy_untrusted_warning())             # listed: no warning

    def test_wide_forward_auth_range_warns(self):
        self.start()
        self.set_password()
        self.svc.svc["trusted_proxy"] = S.trusted_proxy_config({"cidrs": ["172.18.0.0/16"], "header": "Remote-User"})
        st = self.svc.status()
        self.assertEqual(st["security"]["forward_auth_wide"], ["172.18.0.0/16"])
        page = S.render(st)
        self.assertIn("172.18.0.0/16", page)
        self.assertIn("/32", page)

    def test_health_slots_answer_only_healthz(self):
        self.start()
        self.srv.slots = threading.BoundedSemaphore(1)
        hold = socket.create_connection(("127.0.0.1", self.port))          # takes the only normal slot
        self.addCleanup(hold.close)
        time.sleep(0.2)
        h = socket.create_connection(("127.0.0.1", self.port), timeout=5)  # a health slot
        self.addCleanup(h.close)
        h.sendall(b"GET /healthz HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
        self.assertRegex(h.recv(200), rb"^HTTP/1\.[01] (200|503) ")
        o = socket.create_connection(("127.0.0.1", self.port), timeout=5)  # another page on a health slot: busy
        self.addCleanup(o.close)
        o.sendall(b"GET /settings HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
        self.assertTrue(o.recv(100).startswith(b"HTTP/1.0 503"))

    def test_owner_password_differs_from_the_viewer_password(self):
        self.start()
        self.set_password()
        self.svc.set_viewer_password("viewer pass word", "viewer pass word")
        with self.assertRaises(ValueError) as cm:
            self.svc.set_password("viewer pass word", "viewer pass word")
        self.assertIn("viewer", str(cm.exception))
        self.assertTrue(self.svc.check_password(PW))                     # the old one stays

    def test_short_token_warns(self):
        self.start("short-token")
        st = self.svc.status()
        self.assertTrue(st["security"]["token_short"])
        self.assertIn(f"{S.TOKEN_ENV} is shorter than {S.TOKEN_MIN}", S.render(st))

    def test_healthz_never_shows_the_parser_message(self):
        self.start()
        self.svc.config_error = "config changed but can't be read: /config/instances.json line 3 Expecting value"
        code, body, _ = self.req("GET", "/healthz")
        self.assertEqual(code, 503)
        self.assertNotIn(b"instances.json", body)
        self.assertNotIn(b"Expecting", body)
        code, body, _ = self.req("GET", "/healthz?live=1")
        self.assertEqual(code, 200)
        self.assertIn(b"alive; the config can't be read", body)
        self.assertNotIn(b"instances.json", body)


class Scrubber(unittest.TestCase):
    def test_ipv6_email_and_requester(self):
        sc = S.Scrubber()
        out = sc.text("connect to 2001:db8:85a3::8a2e:370:7334 failed; client fe80::1%eth0; mail a.b@example.com; "
                      "#3 movie X: requested 2026-12-01 by Alex Example Jo; Seerr: pending")
        for leak in ("2001:db8", "fe80", "example.com", "Alex Example"):
            self.assertNotIn(leak, out)
        self.assertIn("by user-1", out)
        # times, :: in code, a loopback: left alone
        self.assertEqual(sc.text("at 12:30:45 std::vector a::b ::1"), "at 12:30:45 std::vector a::b ::1")

    def test_trackers_and_a_chat_id_are_hidden(self):
        """1.2.10 (J2-4): which private trackers someone uses; how many there are stays"""
        cfg = {"queue_clean": {"ignore": {"trackers": ["one.example", "two.example"]}, "keep_in_client_indexers": ["My Indexer (Prowlarr)"]},
               "qbit_writes": {"category_moves": {"rules": [{"trackers": ["one.example"], "to": "tv"}]}},
               "notify": {"targets": [{"chat_id": "-1001234"}, {"chat_id": -1001234, "user_ok": True, "topic": None}]}}
        sc = S.Scrubber(trackers=S.config_trackers(cfg))
        out = sc.config(cfg)
        self.assertEqual(out["queue_clean"], {"ignore": {"trackers": ["tracker-1", "tracker-2"]},
                                              "keep_in_client_indexers": ["tracker-3"]})
        self.assertEqual(out["qbit_writes"]["category_moves"]["rules"], [{"trackers": ["tracker-1"], "to": "tv"}])
        self.assertEqual(out["notify"]["targets"], [{"chat_id": "[redacted]"}, {"chat_id": "[redacted]", "user_ok": True, "topic": None}])
        # the logs name them too, with Prowlarr's ending or without it; a word that only holds one stays
        self.assertEqual(sc.text("ONE.example gave 3, My Indexer (Prowlarr) and my indexer none, someone.example 1"),
                         "tracker-1 gave 3, tracker-3 and tracker-3 none, someone.example 1")

    def test_the_owners_own_pages_show_the_names(self):
        """1.2.10: what a rollback or the wizard changes: "tracker-1" to "tracker-2" would tell the owner nothing"""
        a, b = ({"queue_clean": {"ignore": {"trackers": [t]}}} for t in ("one.example", "two.example"))
        rows = S.wizard_diff(a, b)
        self.assertIn("one.example", json.dumps([r["old"] for r in rows]))
        self.assertIn("two.example", json.dumps([r["new"] for r in rows]))

    def test_requested_by_keys_are_redacted(self):
        out = S.Scrubber().config({"leaving_soon": {"libraries": {"radarr": {"keep_requested_by": ["Alex Example"]}}},
                                   "x": {"requested_by": "Pat", "email": "p@example.com"}})
        self.assertNotIn("Alex Example", json.dumps(out))
        self.assertNotIn("Pat", json.dumps(out))
        self.assertNotIn("example.com", json.dumps(out))


class Inputs(unittest.TestCase):
    def test_unicode_line_breaks_refused_in_act_fields(self):
        for bad in ("A B", "A B", "A\x85B", "A\x7fB", "A\nB"):
            self.assertTrue(S.has_line_break_or_control(bad), repr(bad))
        self.assertFalse(S.has_line_break_or_control("Amélie (2001) — x265"))
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}
        with self.assertRaises(ValueError):
            svc.act_args({"do": "search", "instance": "radarr", "item": "5", "title": "Heat FAKE LOG LINE"})

    def test_discord_markdown_escaped(self):
        req = S.target_request({"type": "discord"}, "https://discord.invalid/x", "New group [x](http://e)",
                               "**bold** `code` ||spoiler|| <@123> # head", "low")
        d = json.loads(req.data)
        self.assertNotIn("[x](", d["content"])
        self.assertIn("\\[x\\]\\(", d["content"])
        self.assertNotIn("||spoiler", d["content"])
        self.assertEqual(d["flags"], 4 | 4096)          # no embeds, no sound (a low message)
        self.assertEqual(d["allowed_mentions"], {"parse": []})

    def test_ffprobe_gets_a_minimal_environment(self):
        seen = []

        def run(args, **kw):
            seen.append(kw.get("env"))
            return subprocess.CompletedProcess(args, 0, '{"format": {"duration": "9"}}', "")
        with mock.patch.dict(os.environ, {"RADARR_API_KEY": "k" * 32, S.TOKEN_ENV: "t" * 32, "PATH": "/usr/bin"}):
            T.ffprobe_file("ffprobe", "/x.mkv", 60, run=run)
        env = seen[0]
        self.assertEqual(env.get("PATH"), "/usr/bin")
        self.assertNotIn("RADARR_API_KEY", env)
        self.assertNotIn(S.TOKEN_ENV, env)


class Lookups(C.ServiceBase):
    def test_page_lookups_run_interactive(self):
        seen = []

        def fake_run(args, **kw):
            seen.append(kw.get("env") or {})
            return subprocess.CompletedProcess(args, 2, "", "STOP: not found / not reachable: radarr\n")
        with mock.patch.object(S.subprocess, "run", fake_run):
            r = S.Service._run_explain(["x"])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(seen[0].get(T.INTERACTIVE_ENV), "1")
        svc = self.service()
        svc.explain_runner = lambda args: subprocess.CompletedProcess(args, 2, "", "STOP: radarr: unreachable\n")
        with self.assertRaises(RuntimeError) as cm:
            svc.explain("Heat.1995.1080p.BluRay.x264-GRP")
        self.assertEqual(str(cm.exception), "radarr: unreachable")         # no "STOP:"

    def test_interactive_client_has_no_retry_waits(self):
        with mock.patch.dict(os.environ, {T.INTERACTIVE_ENV: "1"}):
            c = T.Client("http://127.0.0.1:1", "k" * 32, "radarr", "radarr", True)
        self.assertEqual((c.retry_waits, c.timeout), ([], T.INTERACTIVE_TIMEOUT))
        os.environ.pop(T.INTERACTIVE_ENV, None)
        c = T.Client("http://127.0.0.1:1", "k" * 32, "radarr", "radarr", True)
        self.assertEqual(c.retry_waits, T.Client.RETRY_WAITS)              # a job still waits out a restart

    def test_tasks_tile_before_anything_ran(self):
        tiles = S.status_tiles({"jobs": {"verify": {"enabled": True, "rc": None}}})
        self.assertIn("not run yet", tiles)
        self.assertNotIn("all OK", tiles)
        tiles = S.status_tiles({"jobs": {"verify": {"enabled": True, "rc": 0}}})
        self.assertIn("all OK", tiles)

    def test_weekly_counts_jobs_that_are_on(self):
        svc = self.service()
        conf = sorted(k for k in S.JOB_NEEDS_APPS if svc.cfg.get(k))         # as Tasks counts them
        on = sum(1 for n in S.JOB_ORDER if svc.job_spec(n).get("enabled") is not False
                 and not S.job_missing_app(n, conf))
        body = svc.weekly_data(svc.clock()) if hasattr(svc, "weekly_data") else None
        text = json.dumps(body) if body is not None else ""
        self.assertIn(f"of {on}", text)


class Changes(PA.Base):
    def test_discard_asks_first(self):
        self.start()
        cookie = self.set_password()
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        code, body, _ = self.req("POST", "/changes/discard", self.html(cookie), {})
        self.assertEqual(code, 200)
        page = body.decode()
        self.assertIn("Discard 1 staged change?", page)
        self.assertIn("ZZNEW", page)
        self.assertIn("Undo:</b> none", page)
        self.assertIn("name=confirmed value=1", page)
        self.assertTrue(os.path.exists(self.svc.pending_dir))             # nothing gone yet
        code, _, _ = self.req("POST", "/changes/discard", self.html(cookie), {"confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertFalse(os.path.exists(self.svc.pending_dir))
        self.assertNotIn("/changes/discard", S.toolbar_actions("Changes"))


class Words(unittest.TestCase):
    def test_queue_remove_confirm_says_what_happens(self):
        f = {"do": "queue-remove", "instance": "radarr", "title": "Heat", "release": "Heat.1995", "queue": "7"}
        t = S.confirm_flat(S.act_confirm_text(f, {"protocol": "torrent"}))
        self.assertIn("downloaded files are removed from the download client", t)
        self.assertIn("cross-seed", t)
        self.assertIn("Undo:</b> none", t)
        self.assertNotIn("Usenet", t)
        u = S.confirm_flat(S.act_confirm_text(f, {"protocol": "usenet"}))
        self.assertIn("never blocklisted", u)
        self.assertNotIn("cross-seed", u)
        both = S.confirm_flat(S.act_confirm_text(f, None))
        self.assertIn("If it is a torrent", both)
        self.assertIn("Undo:</b> none", both)
        bl = S.confirm_flat(S.act_confirm_text(dict(f, blocklist="1"), {"protocol": "torrent"}))
        self.assertIn("blocklisted so Radarr/Sonarr won't grab it again", bl.replace("&#x27;", "'"))

    def test_queue_protocol_from_the_report(self):
        svc = S.Service.__new__(S.Service)
        svc.report = lambda kind: {"rows": [{"instance": "radarr", "queue_id": 7, "protocol": "torrent"}],
                                   "delayed": [{"instance": "sonarr", "queue_id": 9, "protocol": "usenet"}]}
        self.assertEqual(svc.queue_protocol("radarr", "7"), "torrent")
        self.assertEqual(svc.queue_protocol("sonarr", 9), "usenet")
        self.assertIsNone(svc.queue_protocol("radarr", "9"))
        rep = svc.report("queue")                                    # 1.2.8: a healthy one too, so a Usenet one gets no red confirm
        svc.report = lambda kind: dict(rep, normal=[{"instance": "radarr", "queue_id": 11, "protocol": "usenet", "qb": {"private": None}},
                                                    {"instance": "radarr", "queue_id": 12, "protocol": "torrent", "qb": {"private": True}}])
        self.assertEqual((svc.queue_protocol("radarr", 11), svc.queue_protocol("radarr", 12)), ("usenet", "torrent"))
        self.assertEqual(svc.queue_row_context("radarr", 12), {"why": "", "private": True, "unpacking": False, "downloading": False})
        self.assertIsNone(svc.queue_protocol("radarr", "x"))

    def test_more_rows(self):
        self.assertEqual(S.more_rows(200, 200), "")
        self.assertIn("Showing the first 200 of 500", S.more_rows(500, 200))
        rows = [{"instance": "radarr", "category": "stalled", "title": f"T{i}", "downloadId": f"d{i}"}
                for i in range(250)]
        page = S.render_queue({"rows": rows, "at": "2026-12-08T09:00:00"}, {}, "")
        self.assertIn("Showing the first 200 of 250", page)

    def test_leaving_soon_lead_and_glossary(self):
        lead = " ".join(S.PAGE_HELP["Leaving Soon"]) if hasattr(S, "PAGE_HELP") else ""
        gl = dict(S.GLOSSARY)["Leaving Soon"]
        for t in (lead, gl):
            if t:
                self.assertIn("unless you turn", t)
                self.assertNotIn("Nothing is deleted:", t)

    def test_want_value_words(self):
        self.assertEqual(S.want_value("bypass_if_highest_quality", True), "yes")
        self.assertEqual(S.want_value("usenet_delay", 0), "0 min")
        self.assertEqual(S.want_value("tags", ["a", "b"]), "a, b")

    def test_stale_step_3_wording_gone(self):
        src = _testenv.service_source()
        self.assertNotIn("run the command in step 3", src)

    def test_contrast(self):
        css = S.CSS
        self.assertIn("nav .links a.off{color:var(--sidemut)}", css)   # the ink band is the same in both themes
        self.assertNotIn("a.off{opacity", css)
        for fg, bg in (("#8d9bab", "#0a0e13"), ("#8d9bab", "#1c2530"), ("#8d9bab", "#10171f"),
                       ("#8d9bab", "#1b2430"), ("#5b6878", "#ffffff")):
            self.assertGreaterEqual(contrast(fg, bg), 4.5, (fg, bg))

    def test_forms_not_inside_span_or_p(self):
        ov = {"radarr": ["Keep", "Efficient"]}
        b = S.overlay_buttons(ov, "radarr", 5, "Heat", 1995)
        self.assertTrue(b.startswith("<div class=ovb>") and b.endswith("</div>"))
        d = {"now": "2026-12-08T09:00:00", "enabled": True, "collection": "Leaving Soon", "grace_days": 14,
             "unmonitor": True, "job": {"enabled": True}, "last_run": None, "undo": None,
             "delete": {"enabled": False}, "auth": True}
        html = S.render_leaving_soon(d, {"radarr": {"app": "radarr", "mode": "tiered"}})
        import re
        self.assertIsNone(re.search(r"<p[ >](?:(?!</p>).)*<form", html, re.S))

    def test_empty_title_gets_words(self):
        libs = {"radarr": {"app": "radarr"}}
        self.assertIn(">(no title)</a>", S.title_link("", "radarr", 5, libs))
        self.assertIn(">(no title)</a>", S.title_link("  ", "radarr", 5, libs))
        self.assertIn(">Heat</a>", S.title_link("Heat", "radarr", 5, libs))


if __name__ == "__main__":
    unittest.main()
