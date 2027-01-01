"""A config that won't load at service start no longer stops the service. It starts in safe
mode: the page comes up with a red banner on every page, every scheduled job, webhook, Run now and button that
changes something is off, no arrtool write runs, and Settings → General → Roll back… still works. Once the file
loads again the service restarts on it. Offline: a real page server on 127.0.0.1, fake runners.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, io, json, os, re, shutil, socket, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402

PW = "safe mode page password 1"
# config refusals that would otherwise stop the service at start, and two more shapes
BAD = {"notify list": lambda c: dict(c, notify=[]),
       "bad time": lambda c: dict(c, service={"jobs": {"verify": {"at": "25:99"}}}),
       "sweep string": lambda c: dict(c, sweep="x"),
       "unknown service key": lambda c: dict(c, service={"nope": 1})}


class SafeBase(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: setattr(S, "SAFE_MODE_FN", lambda: None))
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def write(self, data):
        with open(self.cpath, "w") as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data))

    def safe(self, data, **kw):
        self.write(data)
        self.runner = C.FakeRunner()
        return S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda t, m: self.sent.append(t),
                         safe_mode_ok=True, **kw)


class StartsInSafeMode(SafeBase):
    def test_each_refusal_starts_safe_mode_instead_of_stopping(self):
        for name, bad in BAD.items():
            with self.subTest(name):
                with self.assertRaises(ValueError):          # without safe_mode_ok (tests, tools): still refused
                    self.write(bad(self.cfg))
                    S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock)
                svc = self.safe(bad(self.cfg))
                self.assertTrue(svc.safe_mode)
                self.assertEqual(svc.state_dir, self.cfg["state_dir"])   # the backups are where the file says
                self.assertEqual(svc.cfg.get("instances"), {})
                self.assertIsInstance(svc.runner, S.SafeModeRunner)
                self.assertTrue(all(t is None for t in svc.next.values()), svc.next)
                self.assertFalse(svc.sweep["enabled"])

    def test_without_a_backup_it_doesnt_say_roll_back(self):
        """1.3.0 (S9-4): a first start cut off halfway has nothing to roll back to"""
        svc = self.safe("{")
        # no state_dir can be read from that file, so it is the one in the test home: other tests expect none there
        self.assertEqual(svc.state_dir, os.path.join(os.environ["_OPTIMIZEARR_TEST_HOME"], "arrtool-state"))
        self.addCleanup(shutil.rmtree, svc.state_dir, True)
        h = S.safe_mode_html()
        self.assertNotIn("Roll back…", h)
        self.assertIn("delete the file and restart the container", h)
        d = os.path.join(svc.state_dir, "config-backups")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "instances-20261201-040000.json"), "w") as fh:
            fh.write("{}")
        self.assertIn("Roll back…", S.safe_mode_html())

    def test_a_good_config_never_starts_safe_mode(self):
        self.write(self.cfg)
        svc = S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock, safe_mode_ok=True)
        self.assertIsNone(svc.safe_mode)
        self.assertIsNone(S.SAFE_MODE_FN())
        self.assertEqual(S.safe_mode_html(), "")

    def test_bad_json_names_the_file_and_still_finds_the_state_folder(self):
        sd = self.cfg["state_dir"]
        self.write('{"state_dir": %s,\n "instances": {' % json.dumps(sd))
        with open(self.cpath) as fh:
            svc = self.safe(fh.read())
        self.assertIn("is not valid JSON", svc.safe_mode)
        self.assertIn(self.cpath, svc.safe_mode)
        self.assertEqual(svc.state_dir, sd)
        # nothing names it: <config folder>/state when it exists (the container's layout), else the default
        os.makedirs(os.path.join(self.tmp, "state"), exist_ok=True)
        self.assertEqual(S.safe_mode_config(self._text('{"x": ')) ["state_dir"], os.path.join(self.tmp, "state"))
        self.assertEqual(S.safe_mode_config(self._text("[]"))["state_dir"], os.path.join(self.tmp, "state"))

    def _text(self, t):
        self.write(t)
        return self.cpath

    def test_service_keys_that_pass_alone_are_kept(self):
        cfg = dict(self.cfg, sweep="x", connection={"host": "tower.lan"},
                   service={"port": 8777, "allowed_hosts": ["opt.example.org"], "bind": "not an ip", "token_for": "post",
                            "jobs": {"verify": {"at": "25:99"}}, "nope": 1})
        svc = self.safe(cfg)
        self.assertEqual(svc.svc["port"], 8777)
        self.assertEqual(svc.svc["bind"], "0.0.0.0")                # refused alone: the default
        self.assertEqual(svc.svc["token_for"], "post")
        self.assertIn("opt.example.org", svc.allowed_hosts)
        self.assertIn("tower.lan", svc.allowed_hosts)
        self.assertTrue(all(j.get("enabled") is False for j in svc.svc["jobs"].values()))

    def test_tick_runs_nothing_and_state_is_left_alone(self):
        svc = self.safe(BAD["sweep string"](self.cfg))
        sj = os.path.join(svc.state_dir, "service.json")
        before = _testenv.read(sj) if os.path.exists(sj) else None
        for _ in range(5):
            self.clock.advance(hours=7)
            svc.tick()
        self.assertEqual(self.runner.calls, [])
        self.assertEqual(svc.queue, [])
        self.assertIsNone(svc.running)
        self.assertEqual(self.sent, [])
        self.assertEqual(_testenv.read(sj) if os.path.exists(sj) else None, before)
        with self.assertRaisesRegex(ValueError, "safe mode|refused|off"):
            svc.run_now("audit")
        # belt and braces: the runner and the page commands refuse on their own
        rc, out = svc.runner.run("apply", ["apply", "x"], svc.log("service"))
        self.assertEqual(rc, 2)
        self.assertIn("safe mode", out[0])
        with self.assertRaisesRegex(RuntimeError, "safe mode"):
            svc.act_runner(["act"], 5)
        with self.assertRaises(OSError):
            svc.runner.spawn(["sweep"], svc.log("service"), lambda line: None)

    def test_healthz_fails_except_as_a_liveness_probe(self):
        svc = self.safe(BAD["notify list"](self.cfg))
        svc.tick()
        ok, why = svc.healthz()
        self.assertFalse(ok)
        self.assertIn("safe mode", why)
        self.assertTrue(svc.healthz(live=True)[0])

    def test_a_config_that_loads_again_asks_for_a_restart(self):
        svc = self.safe(BAD["bad time"](self.cfg))
        svc.tick()
        self.assertIsNone(svc.restart_wanted)
        self.write(BAD["sweep string"](self.cfg))                  # still refused: the banner shows the new reason
        svc.tick()
        self.assertIn("sweep", svc.safe_mode)
        self.assertIsNone(svc.restart_wanted)
        self.write(self.cfg)
        svc.tick()
        self.assertTrue(svc.restart_wanted)
        self.assertTrue(svc.safe_mode)                             # never swapped in: the restart builds on it
        self.assertEqual(svc.cfg.get("instances"), {})
        self.assertIn("restarting", S.safe_mode_html())
        self.assertEqual(self.runner.calls, [])


class SafeModePage(SafeBase, D.HttpBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        # a good config first, so there is a backup to roll back to; then the bad edit, then the start
        self.write(self.cfg)
        good = S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock)
        self.clock.advance(seconds=5)
        good.save_config(lambda c: c.setdefault("notify", {}).update(digest_at="09:30"), "test")
        self.backup = good.last_config_backup
        self.clock.advance(seconds=5)
        self.svc = self.safe(BAD["sweep string"](self.cfg))
        self.svc.tick()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.origin = {"Origin": f"http://127.0.0.1:{self.port}"}

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def test_every_page_has_the_banner(self):
        for path in ("/", "/fix", "/changes", "/settings", "/settings?tab=general", "/settings?tab=schedule",
                     "/system/tasks", "/system/logs", "/system/about", "/activity", "/apps", "/ladder"):
            code, body, _ = self.req("GET", path, self.html())
            page = body.decode()
            # /changes can't read a library from the stand-in config: its own "cannot load the config" page
            self.assertEqual(code, 500 if path == "/changes" else 200, path)
            self.assertIn("<section class=bad id=safe-mode role=alert>", page, path)
            self.assertIn("Safe mode: the settings file can't be read", page, path)
            # the path wraps between its parts (wrap_path): read it as a person sees it
            seen = re.sub(r"<span class=nwg>([^<]*)</span>", r"\1", page.replace("<wbr>", ""))
            self.assertIn(self.cpath, seen, path)
            self.assertIn("sweep", page, path)                     # the error itself
            self.assertIn("/settings?tab=general#config-backups", page, path)
            self.assertIn("Roll back", page, path)
            self.assertIn("restarts itself", page, path)
        ck = self.login()
        body = self.req("GET", "/login?r=1", self.html())[1].decode()
        self.assertIn("Safe mode: the settings file can't be read", body)     # the bare login page too, in one line
        self.assertNotIn("id=safe-mode", body)
        self.assertIn(self.backup, self.req("GET", "/settings?tab=general", self.html(ck))[1].decode())
        st = json.loads(self.req("GET", "/api/status", ck)[1])
        self.assertIn("sweep", st["safe_mode"])
        code, body, _ = self.req("GET", "/healthz")
        self.assertEqual((code, body.decode()), (503, "safe mode: the config was refused at start\n"))
        with open(os.path.join(os.path.dirname(HERE), "docs", "diagnostics.md"), encoding="utf-8") as fh:
            self.assertIn(f"`{body.decode().strip()}`", fh.read())        # opt-1045: the docs say what it answers

    def test_every_write_post_is_refused(self):
        ck = self.login()
        for path, form in (("/jobs/run", {"job": "audit"}), ("/changes/move", {"group": "ZZNEW", "tier": "qxr"}),
                           ("/changes/plan", {}), ("/changes/apply", {"plan": "x"}), ("/act", {"do": "x"}),
                           (S.CONFIG_POST, {"form": "general"}), ("/settings/key", {"env": "RADARR_API_KEY"}),
                           ("/api/stop-sweep", {}), (S.VIEWER_POST, {"action": "token-create"})):
            code, body, _ = self.req("POST", path, self.html(ck), form)
            self.assertEqual(code, 503, path)
            self.assertIn("Safe mode", body.decode(), path)
        code, body, _ = self.req("POST", S.WEBHOOK_PREFIX + "radarr", {"Content-Type": "application/json"}, None)
        self.assertEqual(code, 503)
        self.assertIn(b"safe mode", body)
        self.assertEqual(self.runner.calls, [])
        self.assertEqual(self.svc.queue, [])
        self.assertFalse(os.path.exists(self.svc.pending_dir))

    def test_roll_back_works_and_asks_for_the_restart(self):
        ck = self.login()
        code, body, _ = self.req("POST", S.ROLLBACK_POST, self.html(ck), {"backup": self.backup})
        self.assertEqual(code, 200)                                # the confirm page first
        self.assertIn("name=confirmed value=1", body.decode())
        self.clock.advance(seconds=5)
        code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(ck), {"backup": self.backup, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("msg=", h["Location"])
        with open(self.cpath) as fh, open(os.path.join(self.svc.state_dir, "config-backups", self.backup)) as b:
            self.assertEqual(json.load(fh), json.load(b))
        self.assertTrue(self.svc.restart_wanted)
        page = self.req("GET", h["Location"], self.html(ck))[1].decode()
        self.assertIn("leaves safe mode", page)                    # the roll back's own message
        self.assertIn("restarting on it", page)                    # and the banner
        self.assertEqual(self.runner.calls, [])
        # a fresh start on the rolled-back file is a normal one
        S.SAFE_MODE_FN = lambda: None
        again = S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock, safe_mode_ok=True)
        self.assertIsNone(again.safe_mode)

    def test_discard_still_works(self):
        """a staged change blocks Roll back: Discard stays on so the owner can clear it"""
        os.makedirs(self.svc.pending_dir)
        with open(os.path.join(self.svc.pending_dir, "pending.json"), "w") as fh:
            json.dump({"edits": [{"kind": "move", "group": "ZZNEW", "tier": "qxr"}]}, fh)
        ck = self.login()
        code, _, h = self.req("POST", S.ROLLBACK_POST, self.html(ck), {"backup": self.backup, "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        code, _, _ = self.req("POST", "/changes/discard", dict(self.origin, **ck), {"confirmed": "1"})
        self.assertEqual(code, 200)
        self.assertFalse(os.path.exists(self.svc.pending_dir))


class Restart(SafeBase):
    def test_restart_service_execs_the_same_command(self):
        srv, lock, calls = mock.Mock(), mock.Mock(), []
        with contextlib.redirect_stdout(io.StringIO()):
            rc = S.restart_service(None, srv, lock, ["--config", self.cpath],
                                   execv=lambda exe, args: calls.append((exe, args)), sleep=lambda s: None)
        self.assertEqual(rc, 0)
        srv.shutdown.assert_called_once_with()
        srv.server_close.assert_called_once_with()
        lock.close.assert_called_once_with()
        self.assertEqual(calls, [(sys.executable, [sys.executable, os.path.abspath(S.__file__), "--config",
                                                   self.cpath])])

    def test_main_comes_up_in_safe_mode_and_restarts_once_the_config_loads(self):
        self.write(BAD["sweep string"](self.cfg))
        good = json.dumps(self.cfg)
        ticks = []

        def fake_sleep(s):                     # the owner fixes the file while the page is up
            ticks.append(s)
            if len(ticks) == 3:
                with open(self.cpath, "w") as fh:
                    fh.write(good)
        err = io.StringIO()
        with socket.socket() as one:               # a free port: --port 0 means the config's own, 8484, which another run may hold
            one.bind(("", 0))
            port = one.getsockname()[1]
        with mock.patch.object(S, "restart_service", return_value=0) as rs, \
                mock.patch.object(S.time, "sleep", fake_sleep), mock.patch.object(S, "start_cfcache") as cf, \
                mock.patch.object(S, "PORT_FILE", os.path.join(self.tmp, "port")), \
                mock.patch.object(S.signal, "signal"), mock.patch.object(S, "ANNOUNCE_SETUP_CODE", False), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = S.main(["--config", self.cpath, "--port", str(port)])
        self.assertEqual(rc, 0)
        self.assertIn("SAFE MODE", err.getvalue())
        self.assertNotIn("STOP:", err.getvalue())
        self.assertEqual(rs.call_count, 1)
        svc = rs.call_args[0][0]
        self.assertTrue(svc.safe_mode and svc.restart_wanted)
        with open(svc.log("service").path) as fh:                    # each start is one line, with its version
            self.assertRegex(fh.read(), rf"(?m)^\d\d-\d\d \d\d:\d\d started, version {re.escape(S.arrtool.VERSION)}$")
        cf.assert_called_once()
        self.assertIsNone(cf.call_args[0][0].get("cloudflare"))   # the stand-in has no Cloudflare block
        rs.call_args[0][1].shutdown()
        rs.call_args[0][1].server_close()
        with open(os.path.join(self.tmp, "port")) as fh:
            self.assertRegex(fh.read(), r"^127\.0\.0\.1:\d+$")       # what the image's health check asks
        lock = rs.call_args[0][2]
        if hasattr(lock, "close"):
            lock.close()


class SecondServiceInSafeMode(SafeBase):
    """code review round 2, item 3: a config that isn't JSON still locks its state folder before the Service is
    built, and safe mode never removes sweep.stop or a .tmp file (they may be a running service's)"""

    def leftovers(self):
        sd = self.cfg["state_dir"]
        os.makedirs(sd, exist_ok=True)
        stop = os.path.join(sd, "sweep.stop")
        with open(stop, "w") as fh:
            fh.write("service\n")
        tmp = os.path.join(sd, "service.json.tmp4000000")      # a pid not alive here (another container's)
        with open(tmp, "w") as fh:
            fh.write("{}")
        return stop, tmp

    def test_a_second_service_on_a_config_that_isnt_json_leaves_the_first_ones_files(self):
        sd = self.cfg["state_dir"]
        self.write('{"state_dir": %s,\n "instances": {' % json.dumps(sd))
        stop, tmp = self.leftovers()
        held = S.take_service_lock(sd)                 # the first service, still running
        self.addCleanup(held.close)
        built = mock.Mock(side_effect=AssertionError("built a Service before the lock"))
        with mock.patch.object(S, "Service", built), contextlib.redirect_stderr(io.StringIO()):
            rc = S.main(["--config", self.cpath, "--port", "0"])
        self.assertEqual(rc, 2)
        built.assert_not_called()
        self.assertTrue(os.path.exists(stop))
        self.assertTrue(os.path.exists(tmp))

    def test_safe_mode_leaves_sweep_stop_and_tmp_files(self):
        stop, tmp = self.leftovers()
        svc = self.safe(BAD["sweep string"](self.cfg))
        self.assertTrue(svc.safe_mode)
        self.assertTrue(os.path.exists(stop))
        self.assertTrue(os.path.exists(tmp))

    def test_a_normal_start_still_clears_them(self):
        stop, tmp = self.leftovers()
        self.write(self.cfg)
        svc = S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock, safe_mode_ok=True)
        self.assertIsNone(svc.safe_mode)
        self.assertFalse(os.path.exists(stop))
        self.assertFalse(os.path.exists(tmp))


if __name__ == "__main__":
    unittest.main()
