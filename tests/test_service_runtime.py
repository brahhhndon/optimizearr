"""The service's runtime under stress: config reloads, child processes, notifications, proxies, the page's commands.
Each test is one failure mode from the deep review of f2f807c. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import ast, collections, datetime, http.client, io, json, os, re, subprocess, sys, threading, time, types, unittest, urllib.parse, urllib.request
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

    def test_a_changed_schedule_is_remembered(self):
        """1.2.10 (X1-1): a job turned back on after weeks missed nothing; the page counts from then (job_missed)"""
        svc = self.service({"drift": {"at": "04:00"}, "audit": {"at": "05:00"}})
        old = S.iso(svc.clock() - datetime.timedelta(days=20))
        for n in ("drift", "audit"):
            svc.jobs[n].update(last=old, rc=0)
        jobs = {"drift": {"at": "04:30"}, "audit": {"at": "05:00", "note": "x"}, "fleet": {"enabled": False}}
        self.write(json.dumps(dict(self.cfg, service={"jobs": jobs})))
        svc._maybe_reload(svc.clock(), force=True)
        self.assertIsNone(svc.config_error)
        self.assertEqual(svc.jobs["drift"]["sched_at"], S.iso(svc.clock()))
        self.assertNotIn("sched_at", svc.jobs["audit"])                         # its times are the same
        self.assertNotIn("sched_at", svc.jobs["fleet"])                         # it never ran
        with svc.lock:
            self.assertEqual(svc._job_view("drift")["sched_at"], S.iso(svc.clock()))

    def test_how_long_the_search_is_held_outlasts_the_checks_that_take_turns(self):
        """1.2.10 (X1-1, review T1): each check's own wait starts again with the next one and at the nightly stop"""
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}, "verify": {"enabled": False}, "audit": {"enabled": False}})
        svc._sweep_maybe_start = lambda now: None                   # the test plays the search's own process
        found = "  12-01 01:00 searched [x264]: radarr Made Up 7"

        def turn(line, **later):
            if svc.sweep["proc"] is None:
                svc.sweep["proc"] = C.FakeProc()
            svc.on_sweep_line(line)
            svc.tick()
            self.clock.advance(**later)

        def night(lines=()):
            svc.sweep["proc"].rc, svc.sweep["proc"].lines = 0, list(lines)
            svc.tick()
            self.assertIsNone(svc.sweep["proc"])

        turn(found, hours=1)
        self.assertIsNone(svc.sweep["held_since"])
        start = self.clock()
        for _day in range(5):
            turn("  12-01 02:00 waiting: mover is running", hours=9)
            turn("  12-01 11:00 waiting: parity check is running", hours=9)
            turn("  12-01 20:00 waiting: quiet hours (20:00-02:00)", hours=5)
            night()
            self.clock.advance(hours=1)
        self.assertEqual(svc.sweep["held_since"], start)
        turn("  12-06 02:00 waiting: mover is running", minutes=1)
        self.assertLess(self.clock() - svc.sweep["wait_since"], datetime.timedelta(hours=1))
        last = {"at": S.iso(start - datetime.timedelta(hours=1))}
        st = {"now": S.iso(self.clock()), "jobs": {}, "recent_searches": [last],
              "sweep": {"enabled": True, "state": "waiting", "reason": svc.sweep["reason"], "held_since": S.iso(svc.sweep["held_since"])}}
        self.assertEqual(S.sweep_held_long(st), "there was no upgrade search for 5 days")
        svc.save()
        again = S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock, notifier=lambda t, m: None)
        self.assertEqual(again.sweep["held_since"], start)                      # and a restart
        for what, end in (("a search", lambda: turn(found)),
                          ("a limit", lambda: turn("  12-06 03:00 waiting: 100 searches in the last 24 h (limit 100)")),
                          ("nothing left", lambda: night([T.SWEEP_NOTHING_LEFT])),
                          ("a Stop", lambda: (svc.sweep.update(user_stopped=True), svc.tick())),
                          ("off", lambda: (svc.sweep.update(user_stopped=False, enabled=False), svc.tick()))):
            with self.subTest(what):
                svc.sweep.update(held_since=start)
                end()
                self.assertIsNone(svc.sweep["held_since"])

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

    def test_locks_are_taken_in_one_order(self):
        """1.3.0 (C10-4): nothing takes a lock of ORDER while it holds a later one, directly or through the service's own
        functions (found by name, so this can miss a call; it can't pass one it sees)"""
        order = ["pending_lock", "config_write_lock", "lock"]
        funcs = collections.defaultdict(list)                   # name -> [(locks taken, calls)], each with the locks held

        def lock_of(e):
            s = ast.unparse(e)
            m = re.search(r"\b(pending_lock|config_write_lock|_quiet_lock|self\.lock|svc\.lock)\b", s)
            return m and (m.group(1) if m.group(1) in order else "lock")

        def walk(n, held, out):
            if isinstance(n, (ast.FunctionDef, ast.Lambda)):
                return                                          # its body runs elsewhere
            if isinstance(n, ast.With):
                for it in n.items:
                    if got := lock_of(it.context_expr):
                        out[0].append((got, held))
                        held = held + (got,)
                for b in n.body:
                    walk(b, held, out)
                return
            if isinstance(n, ast.Call):
                for f in [n.func, *n.args]:                     # self.x handed on (tick's _side) counts as a call
                    if isinstance(f, ast.Attribute) and ast.unparse(f.value) in ("self", "svc", "self.service"):
                        out[1].append((f.attr, held))
            for c in ast.iter_child_nodes(n):
                walk(c, held, out)
        parts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "service_parts")
        for f in sorted(os.listdir(parts)):
            if f.endswith(".py"):
                with open(os.path.join(parts, f), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                for fn in [x for x in ast.walk(tree) if isinstance(x, ast.FunctionDef)]:
                    out = ([], [])
                    for b in fn.body:
                        walk(b, (), out)
                    funcs[fn.name].append(out)
        takes = {n: {k for o in v for k, _ in o[0]} for n, v in funcs.items()}
        more = True
        while more:
            more = False
            for n, v in funcs.items():
                new = set().union(*(takes.get(c, ()) for o in v for c, _ in o[1])) - takes[n]
                if new:
                    takes[n] |= new
                    more = True
        self.assertIn("lock", takes["run_plan"])                 # the map sees through calls
        self.assertIn("pending_lock", takes["tick"])
        wrong = sorted({f"{n} holds {h} and takes {k}" + (f" in {c}" if c else "") for n, v in funcs.items() for o in v
                        for k, held, c in [(k, held, "") for k, held in o[0]] +
                        [(k, held, c) for c, held in o[1] for k in takes.get(c, ())]
                        for h in held if h != k and order.index(h) > order.index(k) and k not in held})
        self.assertEqual(wrong, [])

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

    def test_the_searchs_end_waits_for_its_last_lines_and_holds_no_lock(self):
        """1.3.0 (C10-3): the reader needs the service's lock for each line; the exit was taken while holding it"""
        lock, seen, go = threading.RLock(), [], threading.Event()

        def on_line(x):
            go.wait(20)
            with lock:
                seen.append(x)
        p = S.Proc([sys.executable, "-c", "print('one'); print('STOP: the reason')"], io.StringIO(), on_line)
        p.p.wait(30)
        with lock:
            go.set()
            t0 = time.monotonic()
            self.assertIsNone(S.proc_ended(p))
            self.assertLess(time.monotonic() - t0, 2)
        p.t.join(20)
        self.assertEqual((S.proc_ended(p), seen[-1]), (0, "STOP: the reason"))
        # something keeps the pipe open: the exit counts after a minute
        p.t = types.SimpleNamespace(is_alive=lambda: True)
        self.assertIsNone(p.ended())
        p.exit_at -= S.PROC_READ_END + 1
        self.assertEqual(p.ended(), 0)

    def test_the_service_takes_the_searchs_exit_on_a_later_tick(self):
        c = C.ServiceBase()
        c.setUp()
        self.addCleanup(c.tearDown)
        svc = c.service({})
        p = C.FakeProc()
        p.poll = lambda: self.fail("poll() waits for the reader")
        p.lines, got = ["STOP: the reason"], [None, 2]
        p.ended = lambda: got[0]
        svc.sweep["proc"] = p
        svc._sweep_poll(svc.clock())
        self.assertIs(svc.sweep["proc"], p)
        self.assertTrue(svc.sweep_alive())
        got[0] = 2
        svc._sweep_poll(svc.clock())
        self.assertIsNone(svc.sweep["proc"])
        self.assertIn("the reason", svc.sweep["blocked"])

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


class QueueAndRestart(C.ServiceBase):
    """the scheduler's queue across a config save, a restart, a search that never ends and two saves at once"""
    def start(self, on, **rcs):
        """a service with only the jobs in `on` switched on: name -> its row"""
        jobs = {n: {"enabled": False} for n in S.JOB_ORDER}
        jobs.update(on)
        return self.service(jobs, rcs)

    def again(self):
        self.runner = C.FakeRunner()
        return S.Service(self.cpath, runner=self.runner, clock=self.clock,
                         notifier=lambda title, msg: self.sent.append(title))

    def save(self, svc, change):
        def mutate(c):
            change(c)
        svc.save_config(mutate, "a save")

    def test_a_job_turned_off_while_it_waits_does_not_run(self):
        for name, row in (("plex-addedat", {"enabled": True, "every_hours": 6}),
                          ("queue-clean", {"every_hours": 6, "apply": True})):
            svc = self.start({name: row, "audit": {"every_hours": 24}})
            svc.queue[:] = ["audit", name]
            svc.next.update({name: None, "audit": None})
            self.save(svc, lambda c, n=name: c["service"]["jobs"][n].update(enabled=False))
            self.assertEqual([n for n in svc.queue if n in ("audit", name)], ["audit"])
            for _ in range(4):
                self.clock.advance(minutes=1)
                svc.tick()
            self.assertIn("audit", self.runner.calls)
            self.assertNotIn(name, self.runner.calls)

    def test_a_save_keeps_a_due_job_unless_its_own_row_changed(self):
        for moved in (False, True):
            self.clock.t = self.clock.t.replace(hour=4, minute=29)
            svc = self.start({"groups-report": {"at": "04:30"}})
            self.clock.advance(minutes=2)                              # due, and not queued yet
            self.save(svc, lambda c: c["service"]["jobs"]["groups-report"].update(at="09:00") if moved
                      else c.setdefault("notify", {}).update(disk_days=15))
            self.clock.advance(seconds=10)
            svc.tick()
            self.assertEqual("groups-report" in self.runner.calls, not moved, moved)
            if moved:
                self.assertEqual(svc.next["groups-report"].hour, 9)
            self.clock.advance(days=1)

    def stopped_run(self, svc, name):
        svc.jobs[name] = {"last": S.iso(self.clock()), "rc": 0, "summary": "last good result", "fails": 0}
        self.clock.advance(hours=25)
        self.runner.rcs[name] = -15
        svc.begin_shutdown()                                           # the stop came while it ran
        svc.run_job(name)

    def test_a_check_ended_by_the_stop_is_no_failure_and_runs_again_after_the_start(self):
        for name in ("audit", "scorecard"):                            # one that catches up, one that doesn't
            svc = self.start({name: {"at": "04:00", "weekday": "sun"}})
            self.stopped_run(svc, name)
            self.assertEqual((svc.jobs[name]["fails"], svc.jobs[name]["summary"]), (0, "last good result"))
            self.assertEqual((self.sent, svc.problems), ([], {}))
            svc = self.again()
            for _ in range(4):
                self.clock.advance(minutes=1)
                svc.tick()
            self.assertEqual(self.runner.calls, [name])
            self.assertEqual(self.again().recheck_due, {}, "once")

    def test_a_writer_ended_by_the_stop_waits_for_its_next_time(self):
        svc = self.start({"plex-addedat": {"enabled": True, "every_hours": 6}})
        self.stopped_run(svc, "plex-addedat")
        self.assertEqual((svc.jobs["plex-addedat"]["fails"], self.sent), (0, []))
        svc = self.again()
        self.clock.advance(minutes=5)
        svc.tick()
        self.assertEqual(self.runner.calls, [])
        self.assertGreater(svc.next["plex-addedat"], self.clock())

    def test_a_recheck_that_waits_in_the_queue_outlasts_a_restart(self):
        svc = self.start({"audit": {"every_hours": 900}, "scorecard": {"every_hours": 900}})
        for n in ("audit", "scorecard"):
            svc.jobs[n] = {"last": S.iso(self.clock()), "rc": 0}
            svc.next[n] = None
        self.clock.advance(hours=1)
        svc.recheck_due.update({n: self.clock() for n in ("audit", "scorecard")})
        svc.save()
        with svc.lock:
            svc._recheck_tick(self.clock())
        svc.queue.remove("audit")
        svc.run_job("audit", manual=True)                              # one ran, the other still waits at the stop
        self.assertEqual(list(self.again().recheck_due), ["scorecard"])

    def test_the_pause_jobs_go_before_waiting_reports_and_after_an_apply(self):
        svc = self.start({"mover-pause": {"enabled": True, "every_hours": 0.25}})
        svc.next["mover-pause"] = self.clock()
        for waits, want in ((["audit", "fleet"], ["mover-pause", "audit", "fleet"]),
                            (["apply", "audit"], ["apply", "mover-pause", "audit"])):
            svc.queue[:] = list(waits)
            svc.next["mover-pause"] = self.clock()
            seen = []
            with mock.patch.object(svc, "run_job", lambda n, manual=False: seen.append([n] + svc.queue)), \
                    mock.patch.object(svc, "run_apply", lambda: seen.append(["apply"] + svc.queue)):
                svc.tick()
            self.assertEqual(seen, [want])
            svc.running = None

    def test_a_search_that_never_ends_is_ended_for_the_config_check(self):
        svc = self.start({"verify": {"at": "03:30"}, "sweep": {"enabled": True}})
        proc = C.FakeProc()
        svc.sweep["proc"] = proc
        ended = []
        proc.p.terminate = lambda: ended.append("term")
        proc.p.kill = lambda: (ended.append("kill"), setattr(proc, "rc", -9))
        svc.queue[:] = ["verify"]
        svc.next["verify"] = None
        for _ in range(14):
            svc.tick()
            self.clock.advance(minutes=1)
        self.assertEqual((ended, svc.problems), ([], {}))
        for _ in range(4):
            self.clock.advance(minutes=1)
            svc.tick()
        self.assertEqual(ended, ["term", "kill"])
        self.assertTrue(any("The upgrade search stopped" in t for t in self.sent), self.sent)
        self.assertIn("verify", self.runner.calls)

    def test_two_saves_of_the_recent_fixes_at_once_both_work_and_the_newest_stays(self):
        svc = self.start({})
        real, errs, inside = svc._write_json, [], []

        def slow(path, data):
            inside.append(1)
            if len(inside) > 1:
                errs.append("two writers at once")
            time.sleep(0.05)
            real(path, data)
            inside.pop()
        with mock.patch.object(svc, "_write_json", slow):
            ts = []
            for i in range(4):
                svc.recent_fixes = [{"job": "audit", "at": S.iso(self.clock()), "item": str(i)}]
                ts.append(threading.Thread(target=svc._recheck_save))
                ts[-1].start()
                time.sleep(0.01)
            for t in ts:
                t.join()
        self.assertEqual(errs, [])
        with open(svc.recheck_path) as fh:
            self.assertEqual(json.load(fh)["fixes"][0]["item"], "3")

    def test_a_save_that_waited_never_writes_over_a_newer_one(self):
        svc = self.start({})
        fix = lambda item: [{"job": "audit", "at": S.iso(self.clock()), "item": item}]  # noqa: E731
        real, first = svc._recheck_file_lock, []

        class Late:
            """the first save waits here while a second one, with newer fixes, is written"""
            def __enter__(self):
                if not first:
                    first.append(1)
                    svc.recent_fixes = fix("new")
                    svc._recheck_save()
                return real.__enter__()

            def __exit__(self, *a):
                return real.__exit__(*a)
        svc._recheck_file_lock = Late()
        svc.recent_fixes = fix("old")
        svc._recheck_save()
        with open(svc.recheck_path) as fh:
            self.assertEqual(json.load(fh)["fixes"][0]["item"], "new")

    def test_a_damaged_state_file_is_kept_and_said_and_the_search_waits(self):
        for text in ('{"sweep_hold": {"user_stop', "[]", '{"jobs": [1]}'):
            svc = self.start({"sweep": {"enabled": True}})
            with open(svc.state_path, "w") as fh:
                fh.write(text)
            self.sent.clear()
            svc = self.again()
            self.assertTrue(svc.sweep["user_stopped"], text)
            svc.tick()
            self.assertEqual(self.runner.spawned, [])
            self.assertEqual(len(self.sent), 1, text)
            bad = [f for f in os.listdir(svc.state_dir) if f.startswith("service.json.bad-")]
            self.assertEqual(len(bad), 1)
            with open(os.path.join(svc.state_dir, bad[0])) as fh:
                self.assertEqual(fh.read(), text)
            os.remove(os.path.join(svc.state_dir, bad[0]))
            with open(svc.log("service").path) as fh:
                self.assertIn("service.json was damaged", fh.read())

    def test_a_damaged_state_file_is_a_problem_until_the_nightly_check_passes(self):
        svc = self.start({"verify": {"at": "03:30"}, "sweep": {"enabled": True}})
        with open(svc.state_path, "w") as fh:
            fh.write("{")
        svc = self.again()
        svc.tick()
        self.assertIn("state file damaged", svc.problems)
        self.assertEqual(S.ALERT_LEVELS["state file damaged"], "high")
        svc = self.again()                                         # a restart meanwhile keeps the problem and its reason
        svc.tick()
        self.assertIn("state file damaged", svc.problems)
        sw = svc.status()["sweep"]
        word, plain, _ = S.sweep_reason_words(sw["state"], sw["reason"])
        self.assertEqual(word, "held")
        self.assertIn("saved state was damaged", plain)
        self.assertNotIn("Stopped by you", plain)
        svc.run_job("verify", manual=True)                         # a check by hand doesn't end the hold
        self.assertIn("state file damaged", svc.problems)
        self.assertTrue(svc.sweep["user_stopped"])
        svc.run_job("verify")
        self.assertNotIn("state file damaged", svc.problems)
        self.assertFalse(svc.sweep["user_stopped"] or svc.sweep["state_lost"])

    def test_a_muted_alert_stays_out_of_the_digest(self):
        svc = self.start({})
        muted = {"leaving soon: new", "fleet problems"}
        with mock.patch.object(svc, "muted", lambda k: k in muted):
            svc.alert("leaving soon: new", "A Film", "digest")
            svc.alert("fleet problems", "an app is down")
            svc.digest.append({"at": S.iso(self.clock()), "key": "resolved: fleet problems", "msg": "x"})
            self.clock.advance(days=4)
            sent = []
            svc._send = lambda *a: sent.append(a)
            self.assertFalse(svc.send_digest(self.clock()))            # nothing but muted ones: no empty digest
            svc.alert("drift found", "one edit", "digest")
            self.assertTrue(svc.send_digest(self.clock()))
        self.assertEqual(sent[0][1].count("\n"), 0, sent)

    def run_lines(self, svc, name, rc, *lines):
        svc.runner.run = lambda n, args, log, should_abort=None: (rc, list(lines))
        svc.run_job(name)

    def test_one_run_with_no_answer_is_only_said_when_the_next_fails_too(self):
        svc = self.start({"plex-addedat": {"enabled": True, "every_hours": 1}, "fleet": {"enabled": True, "every_hours": 6}})
        down = "PLEX ADDEDAT: stopped, nothing changed: Plex /library/sections: [Errno 111] Connection refused"
        with mock.patch.object(svc, "config_unedited", lambda: False):
            self.run_lines(svc, "plex-addedat", 1, down)
            self.assertEqual((self.sent, svc.jobs["plex-addedat"]["fails"]), ([], 1))
            self.clock.advance(hours=1)
            self.run_lines(svc, "plex-addedat", 1, down)
            self.assertIn("job failed: plex-addedat", svc.problems)
            self.run_lines(svc, "plex-addedat", 0, "PLEX ADDEDAT: nothing to do")
            self.sent.clear()
            self.run_lines(svc, "plex-addedat", 1, "PLEX ADDEDAT: stopped: Plex: HTTP 401")      # an answer: said at once
            self.run_lines(svc, "fleet", 1, "could not start: Connection refused")               # next run hours away
            self.assertEqual(len(self.sent), 2)

    def test_a_run_that_could_not_read_is_no_answer_too(self):
        """1.1.9 (G6-2): one library that didn't answer, then the media server an hour later: two short outages, no push"""
        svc = self.start({"plex-addedat": {"enabled": True, "every_hours": 1}})
        unread = "PLEX ADDEDAT: 0 put back; 1 could not be read (looked at again next run)"
        down = "PLEX ADDEDAT: stopped, nothing changed: Plex /library/sections: [Errno 111] Connection refused"
        with mock.patch.object(svc, "config_unedited", lambda: False):
            for first, second in ((unread, down), (down, unread)):
                self.run_lines(svc, "plex-addedat", 1, first)
                self.run_lines(svc, "plex-addedat", 1, second)
                self.assertEqual((self.sent, svc.problems.get("job failed: plex-addedat")), ([], None))
                self.run_lines(svc, "plex-addedat", 0, "PLEX ADDEDAT: nothing to do")
            # one that lasts is said: the same one twice, or any three in a row
            for lines in ((unread, unread), (down, unread, down)):
                for x in lines:
                    self.run_lines(svc, "plex-addedat", 1, x)
                self.assertIn("job failed: plex-addedat", svc.problems)
                self.run_lines(svc, "plex-addedat", 0, "PLEX ADDEDAT: nothing to do")
            # a write that failed is said at once, and so is a failure of another kind after a short outage
            self.sent.clear()
            self.clock.advance(days=2)
            self.run_lines(svc, "plex-addedat", 1, "PLEX ADDEDAT: 1 put back, 2 FAILED; 1 could not be read (looked at again "
                                                   "next run)")
            self.assertEqual(len(self.sent), 1)
            self.run_lines(svc, "plex-addedat", 0, "PLEX ADDEDAT: nothing to do")
            self.run_lines(svc, "plex-addedat", 1, unread)
            self.run_lines(svc, "plex-addedat", 1, "PLEX ADDEDAT: stopped: Plex: HTTP 401")
            self.assertIn("job failed: plex-addedat", svc.problems)

    def test_drift_that_could_not_read_a_library_is_no_edit(self):
        svc = self.start({"drift": {"enabled": True, "every_hours": 6}})
        with mock.patch.object(svc, "config_unedited", lambda: False):
            keys = lambda: {d["key"] for d in svc.digest}                                       # noqa: E731
            self.run_lines(svc, "drift", 1, "  by library: radarr clean, sonarr not reachable", "DRIFT:",
                           "  sonarr: configured but not reachable")
            self.assertEqual(keys(), {"drift not checked"})
            self.run_lines(svc, "drift", 1, "  by library: radarr found edits, sonarr not reachable", "DRIFT:",
                           "  sonarr: configured but not reachable")                             # cut short: edits below
            self.assertIn("drift found", keys())


if __name__ == "__main__":
    unittest.main()
