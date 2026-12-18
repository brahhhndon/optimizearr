"""The service's runtime under stress: config reloads, child processes, notifications, proxies, the page's commands.
Each test is one failure mode from the deep review of f2f807c. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import http.client, io, json, os, subprocess, sys, threading, time, unittest, urllib.parse, urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_title_page as P3  # noqa: E402
import test_safe_commands as SCm  # noqa: E402


class ConfigReload(C.ServiceBase):
    """5 and 13: a reload replaces the running config only when all of it reads; two saves in a second both land"""
    def write(self, text):
        with open(self.cpath, "w") as fh:
            fh.write(text)

    def test_a_config_of_the_wrong_shape_keeps_the_old_one(self):
        svc = self.service({"drift": {"enabled": False}})
        good = svc.cfg
        for text in ("[]", "null", json.dumps(dict(self.cfg, sweep={"pause": "abc"})),
                     json.dumps(dict(self.cfg, notify={"targets": "not a list"})),
                     json.dumps(dict(self.cfg, connection="x"))):
            self.write(text)
            svc._maybe_reload(svc.clock(), force=True)               # must not raise, or swap in half a config
            self.assertIs(svc.cfg, good, text)
            self.assertTrue(svc.config_error, text)
            self.assertIn("config unreadable", svc.problems, text)
        self.write(json.dumps(self.cfg))
        svc._maybe_reload(svc.clock(), force=True)
        self.assertIsNone(svc.config_error)

    def test_a_config_of_the_wrong_shape_at_start_is_a_value_error(self):
        for text in ("[]", json.dumps(dict(self.cfg, sweep={"pause": "abc"}))):
            with open(self.cpath, "w") as fh:
                fh.write(text)
            with self.assertRaises(ValueError):
                S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock, notifier=lambda t, m: None)

    def test_a_change_with_the_same_mtime_is_seen(self):
        svc = self.service({"drift": {"enabled": False}})
        m = os.stat(self.cpath).st_mtime_ns
        cfg = dict(self.cfg, sweep={"pause": 1234})
        self.write(json.dumps(cfg) + "\n" * 3)                       # a second save within the same second
        os.utime(self.cpath, ns=(m, m))
        svc._maybe_reload(svc.clock())
        self.assertEqual(svc.sweep_pause, 1234)

    def test_save_config_reloads_under_the_lock(self):
        svc = self.service({"drift": {"enabled": False}})
        held = []
        real = svc._maybe_reload

        def probe(now, force=False):
            held.append((svc.lock._is_owned(), force))
            return real(now, force)
        with mock.patch.object(svc, "_maybe_reload", probe):
            svc.save_config(lambda c: c.setdefault("sweep", {}).__setitem__("pause", 777), "test")
        self.assertEqual(held, [(True, True)])
        self.assertEqual(svc.sweep_pause, 777)


class Locks(C.ServiceBase):
    """41: a Settings save writes under pending_lock then config_write_lock (Apply's order); 14: the page reads copies"""
    def test_save_config_holds_both_locks(self):
        svc = self.service({"drift": {"enabled": False}})
        held = []
        real = svc._keep_config_copy

        def keep(*a):
            held.append((svc.pending_lock._is_owned(), svc.config_write_lock.locked()))
            return real(*a)
        with mock.patch.object(svc, "_keep_config_copy", keep):
            svc.save_config(lambda c: c.setdefault("sweep", {}).__setitem__("pause", 901), "test")
        self.assertEqual(held, [(True, True)])

    def test_readers_get_copies(self):
        svc = self.service({"drift": {"enabled": False}})
        svc.problems["x"] = {"since": "2026-12-08T00:00:00", "msg": "m"}
        snap = svc.problems_now()
        svc.problems["y"] = {}
        self.assertEqual(list(snap), ["x"])
        self.assertIsNot(svc.jobs_now(), svc.jobs)


class ChildProcess(unittest.TestCase):
    """12: a reader that raises doesn't stop the pipe draining; the output is read only once the pump is done"""
    def test_a_raising_reader_still_drains_the_child(self):
        def bad(line):
            raise RuntimeError("bad line")
        p = S.Proc([sys.executable, "-c", "for i in range(3000): print('x' * 80)"], io.StringIO(), bad)
        try:
            self.assertEqual(p.p.wait(timeout=30), 0)
        finally:
            if p.p.poll() is None:
                p.p.kill()
        p.t.join(5)
        self.assertFalse(p.t.is_alive())
        self.assertTrue(p.p.stdout.closed)
        self.assertEqual(len(p.snapshot()), 400)

    def test_an_abort_reaps_the_child_and_keeps_its_last_lines(self):
        r = S.Runner([sys.executable, "-c", "import sys, time; print('started', flush=True); time.sleep(60)"])
        log = io.StringIO()
        seen = lambda: "started" in log.getvalue()                    # noqa: E731
        rc, lines = r.run("x", [], log, should_abort=seen)            # aborted once the child has printed
        self.assertEqual(rc, -15)
        self.assertEqual(lines, ["started"])

    def test_a_short_run_returns_when_the_child_exits_not_at_the_next_check(self):
        """1.0.10: the wait ends the moment arrtool exits; it used to sleep out the rest of a half-second poll"""
        r = S.Runner([sys.executable, "-c", "import sys; print('done'); sys.exit(3)"])
        asked = []
        with mock.patch.object(S, "RUN_ABORT_EVERY", 30):            # a check that would show a 30 s wait plainly
            t0 = time.monotonic()
            rc, lines = r.run("x", [], io.StringIO(), should_abort=lambda: asked.append(1) or False)
            took = time.monotonic() - t0
        self.assertEqual((rc, lines), (3, ["done"]))
        self.assertLess(took, 15)
        self.assertLessEqual(len(asked), 2)                           # asked before each wait, not in a busy loop


class Notify(unittest.TestCase):
    """11 and 37: tokens and Apprise URLs come from saved keys too; only http(s), never redirected to another host"""
    def test_token_and_urls_from_saved_keys(self):
        saved = {"NTFY_TOKEN": "tok-saved-1", "APPRISE_URLS": "mailto://a:b@c"}
        with mock.patch.object(S, "SAVED_SECRET_FN", lambda n: saved.get(n)), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NTFY_TOKEN", None)
            os.environ.pop("APPRISE_URLS", None)
            r = S.target_request({"type": "ntfy", "token_env": "NTFY_TOKEN"}, "https://ntfy.example/t", "T", "b", "low")
            self.assertEqual(r.get_header("Authorization"), "Bearer tok-saved-1")
            r = S.target_request({"type": "apprise", "urls_env": "APPRISE_URLS"}, "http://apprise:8000/notify", "T",
                                 "b", "low")
            self.assertEqual(json.loads(r.data)["urls"], "mailto://a:b@c")

    def test_only_http_and_no_cross_host_redirect(self):
        with self.assertRaises(ValueError):
            S.notify_open(urllib.request.Request("file:///etc/passwd", data=b"x", method="POST"))
        sent = []
        with mock.patch.object(T._OPENER, "open", lambda req, timeout=0: sent.append(req.full_url)):
            S.notify_open(urllib.request.Request("https://ntfy.example/t", data=b"x", method="POST"))
        self.assertEqual(sent, ["https://ntfy.example/t"])
        h = T._NoWriteRedirect()
        req = urllib.request.Request("https://ntfy.example/t", method="GET")
        with self.assertRaises(urllib.error.HTTPError):
            h.redirect_request(req, None, 302, "Found", {}, "https://elsewhere.example/t")


class ForwardedProto(unittest.TestCase):
    """38: the trusted proxy's own entry is the last one; an earlier one is what the client sent"""
    def test_last_entry(self):
        self.assertTrue(S.forwarded_https("http, https", None))
        self.assertFalse(S.forwarded_https("https, http", None))
        self.assertTrue(S.forwarded_https(None, 'for=1.2.3.4;proto=http, for=10.0.0.1;proto="https"'))
        self.assertFalse(S.forwarded_https(None, "for=1.2.3.4;proto=https, for=10.0.0.1;proto=http"))
        self.assertFalse(S.forwarded_https(None, None))


class PageCommands(P3.Http):
    """39: a Grab's guid goes on stdin, never in the argv; 42: an import preview takes a command slot;
    43: a chunked form is refused"""
    def test_grab_guid_on_stdin(self):
        self.start()
        ck = self.set_password()
        ran = []

        def run(args, timeout, stdin=None):
            ran.append((args, stdin))
            return subprocess.CompletedProcess(args, 0, json.dumps({"ok": True, "message": "ok"}) + "\n", "")
        self.svc.act_runner = run
        guid = "https://indexer.example/dl?apikey=" + "ab" * 16
        code, _, h = self.raw_post(S.ACT_POST, urllib.parse.urlencode(
            {"do": "grab", "instance": "radarr", "item": "5", "indexer": "2", "guid": guid, "release": "R",
             "back": "/fix"}), ck)
        self.assertEqual(code, 303)
        self.assertEqual(len(ran), 1, h)
        args, stdin = ran[0]
        self.assertFalse(any(guid in a or a.startswith("--guid=") for a in args))
        self.assertIn("--guid-stdin", args)
        self.assertEqual(stdin, guid + "\n")

    def test_import_preview_takes_a_slot(self):
        self.start()
        for _ in range(S.ACT_AT_ONCE):
            self.svc.act_slots.acquire()
        try:
            with mock.patch.object(self.svc, "act_args", lambda f: (["import-as"], None)):
                with self.assertRaises(BlockingIOError):
                    self.svc.act_preview({"do": "import"})
        finally:
            for _ in range(S.ACT_AT_ONCE):
                self.svc.act_slots.release()

    def test_chunked_form_refused(self):
        self.start()
        ck = self.set_password()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest("POST", S.ACT_POST)
        for k, v in dict(self.html(ck), **{"Content-Type": "application/x-www-form-urlencoded",
                                          "Transfer-Encoding": "chunked"}).items():
            c.putheader(k, v)
        c.endheaders()
        c.send(b"7\r\ndo=grab\r\n0\r\n\r\n")
        r = c.getresponse()
        body = r.read()
        c.close()
        self.assertIn(r.status, (303, 400))
        self.assertTrue(r.status == 400 or "Content-Length" in urllib.parse.unquote(r.getheader("Location") or ""),
                        (r.status, body[:200]))


class ArrtoolGuidStdin(SCm.Act):
    """39: arrtool's grab reads the guid from stdin when the page says --guid-stdin"""
    def test_grab_reads_stdin(self):
        c = SCm.client(safe=False)
        c._send = lambda m, p, d: c.sent.append((m, p, d)) or {}
        guid = "https://indexer.example/dl?apikey=" + "cd" * 16
        with mock.patch.object(sys, "stdin", io.StringIO(guid + "\n")):
            self.run_act({"kr": (c, "radarr", "5.0")}, do="grab", guid=None, guid_stdin=True, indexer=2, release="R")
        self.assertEqual(json.loads(c.sent[-1][2]), {"guid": guid, "indexerId": 2})
        with mock.patch.object(sys, "stdin", io.StringIO("a\x01b\n")), self.assertRaises(T.Abort):
            self.run_act({"kr": (c, "radarr", "5.0")}, do="grab", guid=None, guid_stdin=True, indexer=2, release="R")


if __name__ == "__main__":
    unittest.main()
