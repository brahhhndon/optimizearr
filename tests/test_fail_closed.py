"""Nothing may hang, fail open, lose a journal line or write against an arr version it
wasn't tested on. Offline. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import http.server, io, json, os, re, shutil, sys, tempfile, time, unittest, urllib.error
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402


# ---------------------------------------------------------------- a stopped arr no longer stalls a job for hours
class StoppedArr(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.slept = []
        p = mock.patch.object(T.Client, "_sleep", staticmethod(lambda s: self.slept.append(s)))
        p.start()
        self.addCleanup(p.stop)

    def test_connect_gives_up_on_a_refused_arr_in_seconds(self):
        # port 9 refuses: the probe retries twice (30 s in all), not 21 times over 2.8 hours
        with mock.patch.object(T, "discover", lambda m: {"radarr": ("http://127.0.0.1:9/api/v3", "k")}), \
                redirect_stdout(io.StringIO()):
            found = T.connect(self.model)
        self.assertEqual(found, {})
        self.assertIn("radarr", self.model.unreachable)
        self.assertLessEqual(sum(self.slept), 30)
        self.assertEqual(sum(T.PROBE_WAITS), 30)

    def test_stop_file_ends_a_retry_wait(self):
        stop = os.path.join(self.model.state_dir if os.path.isdir(self.model.state_dir) else HERE, "x.stop")
        cli = T.Client("http://127.0.0.1:9/api/v3", "k", "radarr", "radarr", False, retry_waits=[600, 600])
        cli.stop_path = stop
        open(stop, "w").close()
        self.addCleanup(os.remove, stop)
        with redirect_stdout(io.StringIO()), self.assertRaises(T.StopRequested):
            cli.get("/system/status")
        self.assertEqual(self.slept, [])            # checked before the first 5 s step


class JobTimeout(C.ServiceBase):
    def test_a_job_past_its_limit_is_killed_and_alerts(self):
        svc = self.service(jobs={"queue-clean": {"every_hours": 0.5, "timeout_min": 5}})
        clock = self.clock

        def slow(name, args, log, should_abort=lambda: False):
            for _ in range(20):
                clock.advance(minutes=1)
                if should_abort():
                    return -15, ["partial output"]
            return 0, ["QUEUE CLEAN: done"]
        svc.runner.run = slow
        rc = svc.run_job("queue-clean")
        self.assertEqual(rc, 124)
        self.assertTrue(svc.jobs["queue-clean"]["summary"].startswith("TIMED OUT:"))
        self.assertIn("Optimizearr: Queue cleaning failed", self.sent)

    def test_timeout_setting_is_checked(self):
        for bad in (0, -1, "30", True):
            self.cfg["service"] = {"jobs": {"audit": {"timeout_min": bad}}}
            with self.assertRaises(ValueError, msg=bad):
                S.service_config(self.cfg)
        self.cfg.pop("service")
        self.assertEqual(self.service().job_timeout("queue-clean"), 30)


# ---------------------------------------------------------------- not-an-upgrade removals need a verified config
class NotUpgradeHold(F.QueueClean):
    def queue(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'"),
                             F.blocked(2, "Not a Custom Format upgrade for existing movie file(s)")]

    def test_config_changed_since_verify_holds_not_upgrade_only(self):
        self.queue()
        self.model.c["decisions"]["naming"] = {"changed": True}      # a hand edit after the passing verify
        rc, out = self.run_clean(apply=True)
        self.assertEqual(rc, 0, out)
        dels = [p for m, p in self.radarr.writes if m == "DELETE"]
        self.assertEqual(len(dels), 1, dels)                           # the malware one still goes
        self.assertTrue(dels[0].startswith("/queue/1?"))
        rows = {r["queue_id"]: r for r in self.report()["rows"]}
        self.assertFalse(rows[2]["act"])
        self.assertIn("aren't verified", rows[2]["held"])
        self.assertIn("kept for now", out)
        html = S.render_queue(self.report(), None, "cmd")
        self.assertIn("held, not removed", html)
        self.assertIn("Why: The live formats aren", html)           # why it holds, not "a choice in the rules"
        self.assertNotIn("a choice in the", html)

    def test_drift_hold_from_the_service(self):
        self.queue()
        rc, out = self.run_cmd(T.cmd_queue_clean, apply=True, hold_not_upgrade="the last drift found differences")
        self.assertEqual([p[:9] for m, p in self.radarr.writes if m == "DELETE"], ["/queue/1?"])

    def test_verified_config_removes_both(self):
        self.queue()
        self.run_clean(apply=True)
        self.assertEqual(len([p for m, p in self.radarr.writes if m == "DELETE"]), 2)


class ServicePassesDriftHold(C.ServiceBase):
    def test_last_drift_found_differences(self):
        svc = self.service(jobs={"queue-clean": {"every_hours": 0.5, "apply": True}})
        svc.jobs["verify"] = {"rc": 0, "passed": "2026-12-04T03:30:00"}
        svc.jobs["drift"] = {"rc": 1}
        seen = []
        svc.runner.run = lambda name, args, log, should_abort=None: (seen.append(args), (0, ["QUEUE CLEAN: 0"]))[1]
        svc.run_job("queue-clean")
        self.assertIn("--apply", seen[0])
        self.assertIn("--hold-not-upgrade", seen[0])
        svc.jobs["drift"] = {"rc": 0}
        svc.run_job("queue-clean")
        self.assertNotIn("--hold-not-upgrade", seen[1])

    def test_a_drift_that_did_not_finish_holds_too(self):
        """code review 2 (new 1): crash (3), Abort (2), time limit (124), couldn't start (99): the formats weren't
        checked, so "not an upgrade" is held, with its own reason. Only a clean 0 lets it through"""
        svc = self.service(jobs={"queue-clean": {"every_hours": 0.5, "apply": True}})
        svc.jobs["verify"] = {"rc": 0, "passed": "2026-12-04T03:30:00"}
        seen = []
        svc.runner.run = lambda name, args, log, should_abort=None: (seen.append(args), (0, ["QUEUE CLEAN: 0"]))[1]
        for rc in (2, 3, 124, 99):
            svc.jobs["drift"] = {"rc": rc, "summary": "STOP: Optimizearr can't start: x"}
            svc.run_job("queue-clean")
            args = seen[-1]
            self.assertIn("--apply", args)
            self.assertIn("--hold-not-upgrade", args, rc)
            why = args[args.index("--hold-not-upgrade") + 1]
            self.assertIn(f"didn't finish (exit {rc})", why)
            self.assertIn("'not an upgrade' can't be trusted yet", why)
        svc.jobs["drift"] = {"rc": 1, "summary": "DRIFT: radarr: 1 difference(s)"}
        self.assertIn("found formats edited", svc.not_upgrade_hold())
        svc.jobs["drift"] = {"rc": 0, "summary": "no drift"}
        self.assertIsNone(svc.not_upgrade_hold())
        svc.jobs.pop("drift")                        # never ran: arrtool's own verified-config check still holds
        self.assertIsNone(svc.not_upgrade_hold())
        # the page's bulk Remove passes the same hold
        svc.jobs["drift"] = {"rc": 3}
        with mock.patch.object(svc, "queue_bulk_off", return_value=None):
            args = svc.queue_bulk_ids(["radarr|abc|not_upgrade"], {"understood": "1", "n": "1"})
        self.assertIn("didn't finish (exit 3)", args[args.index("--hold-not-upgrade") + 1])


class DriftUnreachableOnlyDoesNotHold(C.ServiceBase):
    """owner, 2026-12-19 ("Don't hold then"): a drift run whose every finding was a library it couldn't reach found no
    edit, so queue cleaning's "not an upgrade" removals aren't held. Told from drift's whole output, never its summary
    (three items, 200 characters). A crash, time limit, stop, can't-start or any found edit still holds; a record
    without the flag (an older one) holds"""

    UNREACH = ["== drift ==", "  note: configured but not reachable: radarr (connection refused)", "DRIFT:",
               "  radarr: configured but not reachable"]

    def queue_svc(self):
        svc = self.service(jobs={"queue-clean": {"every_hours": 0.5, "apply": True}, "drift": {"every_hours": 6}})
        svc.jobs["verify"] = {"rc": 0, "passed": "2026-12-04T03:30:00"}
        svc.alert = lambda *a, **k: True
        return svc

    def run_drift(self, svc, rc, lines):
        svc.runner.run = lambda name, args, log, should_abort=None: (rc, list(lines))
        svc.run_job("drift")
        return svc.jobs["drift"]

    def queue_args(self, svc):
        seen = []
        svc.runner.run = lambda name, args, log, should_abort=None: (seen.append(args), (0, ["QUEUE CLEAN: 0"]))[1]
        svc.run_job("queue-clean")
        return seen[-1]

    def test_the_helper(self):
        f = S.drift_unreachable_only
        self.assertTrue(f(1, self.UNREACH))
        self.assertTrue(f(1, ["DRIFT:", "  radarr: configured but not reachable", "  sonarr 4k: configured but not reachable",
                              "  (notify failed: timed out)"]))
        self.assertTrue(f(1, ["DRIFT:", "  no library could be read: radarr: Radarr didn't answer"]))
        self.assertFalse(f(1, ["DRIFT:", "  radarr: configured but not reachable", "  sonarr: 2 difference(s) from desired state"]))
        # a fourth item past what the summary keeps is still read
        self.assertFalse(f(1, ["DRIFT:"] + [f"  r{i}: configured but not reachable" for i in range(3)] +
                          ["  sonarr: 1 difference(s) from desired state"]))
        self.assertFalse(f(1, ["DRIFT:", "  sonarr: another tool is probably writing this library: x came back"]))
        self.assertFalse(f(1, ["DRIFT:", "  radarr: configured but not reachable", "Traceback (most recent call last):"]))
        self.assertFalse(f(1, ["DRIFT: radarr: configured but not reachable"]))     # not drift's own layout
        self.assertFalse(f(1, ["DRIFT:"]))                                          # nothing listed
        self.assertFalse(f(1, ["radarr: configured but not reachable"]))           # no heading
        self.assertFalse(f(1, []))
        for rc in (0, 2, 3, 99, 124, None):
            self.assertFalse(f(rc, self.UNREACH), rc)

    def test_an_unreachable_only_run_does_not_hold(self):
        svc = self.queue_svc()
        j = self.run_drift(svc, 1, self.UNREACH)
        self.assertIs(j["unreachable_only"], True)
        self.assertIsNone(svc.not_upgrade_hold())
        args = self.queue_args(svc)
        self.assertIn("--apply", args)
        self.assertNotIn("--hold-not-upgrade", args)

    def test_a_found_edit_still_holds(self):
        svc = self.queue_svc()
        j = self.run_drift(svc, 1, self.UNREACH + ["  sonarr: 3 difference(s) from desired state"])
        self.assertIs(j["unreachable_only"], False)
        self.assertIn("found formats edited", svc.not_upgrade_hold())
        self.assertIn("--hold-not-upgrade", self.queue_args(svc))

    def test_a_run_that_did_not_finish_still_holds(self):
        for rc in (2, 3, 124, 99):          # stop, crash, time limit, couldn't start: same lines, still held
            svc = self.queue_svc()
            j = self.run_drift(svc, rc, self.UNREACH)
            self.assertIs(j["unreachable_only"], False, rc)
            why = svc.not_upgrade_hold()
            self.assertIn(f"didn't finish (exit {svc.jobs['drift']['rc']})", why, rc)
            self.assertIn("--hold-not-upgrade", self.queue_args(svc), rc)

    def test_a_record_without_the_flag_holds(self):
        svc = self.queue_svc()
        svc.jobs["drift"] = {"rc": 1, "summary": "DRIFT: radarr: configured but not reachable"}
        self.assertIn("found formats edited", svc.not_upgrade_hold())
        svc.jobs["drift"] = {"rc": 1, "summary": "DRIFT: radarr: configured but not reachable", "unreachable_only": "1"}
        self.assertIsNotNone(svc.not_upgrade_hold())          # True only, never a truthy stand-in
        svc.jobs["drift"] = {"rc": 3, "unreachable_only": True}
        self.assertIn("didn't finish (exit 3)", svc.not_upgrade_hold())

    def test_first_run_no_drift_record_no_service_hold(self):
        """owner, 2026-12-19: no drift run yet adds no service hold (arrtool's verified-config check still guards)"""
        svc = self.queue_svc()
        svc.jobs.pop("drift", None)
        self.assertIsNone(svc.not_upgrade_hold())
        args = self.queue_args(svc)
        self.assertIn("--apply", args)
        self.assertNotIn("--hold-not-upgrade", args)


class DriftRcOneWithoutItsHeadline(C.ServiceBase):
    """code review 2 (H2): rc 1 is "found something" for drift and groups-report only with their own headline; a tool
    that can't start (an older launcher exited 1) is a failed job, said as one"""

    def test_drift_and_groups_report_rc_1_without_the_headline_fail(self):
        svc = self.service(jobs={"drift": {"every_hours": 6}, "groups-report": {"every_hours": 24}})
        stop = "STOP: Optimizearr can't start: the files in arrtool_parts/ don't match this arrtool.py."
        alerts = []
        svc.alert = lambda key, *a, **k: alerts.append(key) or True
        for name in ("drift", "groups-report"):
            svc.runner.run = lambda n, args, log, should_abort=None: (1, ["Developers: set PARTS_SHA256", stop])
            svc.run_job(name)
            j = svc.jobs[name]
            self.assertEqual(j["fails"], 1, name)
            self.assertEqual(j["runs"][-1]["kind"], "failed", name)
            self.assertIn(f"job failed: {name}", alerts)
            self.assertEqual(S.job_pill(name, j)[0], "failed", name)
        self.assertNotIn("drift found", alerts)
        self.assertNotIn("new release groups", alerts)
        # with the headline it is findings, as before
        alerts.clear()
        svc.runner.run = lambda n, args, log, should_abort=None: (1, ["DRIFT: radarr: 1 difference(s) from desired state"])
        svc.run_job("drift")
        self.assertIn("drift found", alerts)
        self.assertEqual(svc.jobs["drift"]["fails"], 0)
        self.assertEqual(S.job_pill("drift", svc.jobs["drift"])[0], "findings")


# ---------------------------------------------------------------- history reads ask only for the events they use
class HistoryByType(RV.Base):
    def test_rename_rows_are_never_fetched(self):
        recent = F.utc(days=-1)
        hist = [{"id": i, "eventType": "episodeFileRenamed", "date": recent, "episodeId": 1} for i in range(10000)]
        hist += [{"id": 20000, "eventType": "downloadFolderImported", "date": recent, "episodeId": 7,
                  "sourceTitle": "Show.S01E01.1080p.WEB.x265-GRP", "customFormatScore": 100}]
        self.sonarr.history = hist
        calls = []
        orig = self.sonarr.get

        def get(path):
            out = orig(path)
            if path.startswith("/history/since"):
                calls.append((path, len(out)))
            return out
        self.sonarr.get = get
        rows, items = T.upgrade_ledger(self.model, "sonarr", self.sonarr, "sonarr", 30)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(calls), 2)                               # imports, deletes
        self.assertTrue(all("eventType=" in p for p, _ in calls))
        self.assertEqual(sum(k for _, k in calls), 1)                 # none of the 10,000 renames came back

    def test_memarr_filters_by_name_and_number(self):
        self.radarr.history = [{"id": 1, "eventType": 3, "date": "2026-12-01"},
                               {"id": 2, "eventType": "movieFileRenamed", "date": "2026-12-01"}]
        got = T.history_since(self.radarr, "2026-11-01", ["downloadFolderImported", "movieFileDeleted"])
        self.assertEqual([r["id"] for r in got], [1])


# ---------------------------------------------------------------- only releases the arr approves are grabbed
class ApprovedOnly(unittest.TestCase):
    def test_temporary_rejection_is_not_grabbed(self):
        model = T.Model(config_path=I.CONFIG, need_overlay=False)
        posted = []

        class Cli:
            def get(self, path):
                good = "Movie.2020.1080p.BluRay.x265-Tigole"
                return [{"title": good, "guid": "a", "indexerId": 1, "rejected": False, "approved": False,
                         "customFormatScore": 4000},                      # delay profile: wait, don't force it
                        {"title": good, "guid": "b", "indexerId": 1, "rejected": False, "approved": True,
                         "customFormatScore": 3000, "releaseWeight": 5},
                        {"title": good, "guid": "c", "indexerId": 1, "rejected": False, "approved": True,
                         "customFormatScore": 3000, "releaseWeight": 2}]  # the arr's preferred of the tie

            def post(self, path, body):
                posted.append(body)
        T.search_min_tier(model, Cli(), "radarr", {"id": 1, "season": ""}, "tigole")
        self.assertEqual([b["guid"] for b in posted], ["c"])


# ---------------------------------------------------------------- a write is journaled before it is sent
class JournalFirst(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.j = T.Journal(os.path.join(self.tmp, "j.jsonl"))

    def lines(self):
        with open(self.j.path) as fh:
            return [json.loads(x) for x in fh if x.strip()]

    def test_timeout_after_send_leaves_an_unknown_outcome(self):
        cli = T.Client("http://x/api/v3", "k", "radarr", "radarr", False, journal=self.j)

        def send(method, path, data):
            raise TimeoutError("read timed out")       # the arr may have applied it
        cli._send = send
        with self.assertRaises(TimeoutError):
            cli.put("/qualityprofile/1", {"a": 1})
        ph = [(r["phase"], r["method"]) for r in self.lines()]
        self.assertEqual(ph, [("attempt", "PUT"), ("unknown", "PUT")])
        self.assertEqual(self.lines()[0]["body"], {"a": 1})
        # undo-labels points at it
        model = T.Model(config_path=I.CONFIG, need_overlay=False)
        args = type("A", (), {"journal": self.j.path, "only": None, "apply": False})()
        buf = io.StringIO()
        with mock.patch.object(T, "connect", lambda *a, **k: {}), redirect_stdout(buf):
            T.cmd_undo_labels(model, args)
        self.assertIn("unknown outcome", buf.getvalue())

    def test_ok_and_error(self):
        cli = T.Client("http://x/api/v3", "k", "radarr", "radarr", False, journal=self.j)
        cli._send = lambda m, p, d: {"id": 1}
        cli.post("/command", {"name": "x"})
        cli.get("/system/status")                       # reads are not journaled

        def bad(m, p, d):
            raise RuntimeError("PUT /x: HTTP 400 nope")
        cli._send = bad
        with self.assertRaises(RuntimeError):
            cli.put("/x", {})
        self.assertEqual([r["phase"] for r in self.lines()], ["attempt", "ok", "attempt", "error"])


# ---------------------------------------------------------------- cache pool: no fake default; disk guards
class Guards(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)

    def test_unset_cache_pool_waits_with_a_hint(self):
        self.model.c["connection"] = {"method": "ssh-discovery", "ssh": "x", "host": "h", "appdata": "/a"}
        out = "MOVER=0\nmdResyncPos=0\nGUARDS-END\n"
        with mock.patch.object(T, "ssh_run", lambda m, cmd: (self.assertNotIn("df", cmd), out)[1]):
            g = {x["guard"]: x for x in T.host_guards(self.model, {"max_cache_pct": 75})}
        self.assertEqual(g["cache"]["state"], "wait")
        self.assertIn("sweep.cache_pool is not set", g["cache"]["detail"])
        self.assertEqual(g["mover"]["state"], "ok")

    def test_disk_guards_work_on_a_static_setup(self):
        self.model.c["connection"] = {"method": "static"}
        sw = {"max_cache_pct": 75, "disk_guards": [{"path": HERE, "max_pct": 100}, {"path": "/no/such/path"}]}
        g = T.host_guards(self.model, sw)
        disk = [x for x in g if x["guard"] == "disk"]
        self.assertEqual([x["state"] for x in disk], ["ok", "wait"])
        self.assertTrue(disk[1]["detail"].startswith("cannot read disk /no/such/path"))
        self.assertEqual(S.guard_of(disk[1]["detail"]), "disk")
        self.assertEqual({x["state"] for x in g if x["guard"] != "disk"}, {"n/a"})

    def test_disk_guards_config_is_checked(self):
        for bad in ([{"path": ""}], [{"path": "/x", "max_pct": 0}], {"path": "/x"}, [{"path": "/x", "max_pct": True}]):
            self.model.c["sweep"] = {"disk_guards": bad}
            with self.assertRaises(T.Abort, msg=bad):
                self.model._validate()


# ---------------------------------------------------------------- healthz and the guard cache
class Health(C.ServiceBase):
    def test_guards_are_cached_for_a_minute(self):
        svc = self.service()
        calls = []
        svc._guards = lambda: (calls.append(1), ([], None))[1]
        svc.guards()
        svc.guards()
        self.assertEqual(len(calls), 1)
        svc._guards_cache = (time.monotonic() - S.GUARDS_TTL - 1, svc._guards_cache[1])
        svc.guards()
        self.assertEqual(len(calls), 2)

    def test_healthz(self):
        svc = self.service()
        self.assertEqual(svc.healthz()[0], True)                  # starting
        svc.tick()
        self.assertEqual(svc.healthz(), (True, "ok"))
        svc.last_tick -= S.HEALTH_TICK_MAX + 1
        ok, why = svc.healthz()
        self.assertFalse(ok)
        self.assertIn("has not ticked", why)
        svc.running, svc.job_started = "audit", time.monotonic()  # a long job holds the scheduler legitimately
        self.assertTrue(svc.healthz()[0])
        svc.running = None
        svc.config_error = "config changed but can't be read: x"
        self.assertFalse(svc.healthz()[0])
        # liveness doesn't fail on it: a restart can't get past the bad file, it would only crash-loop
        svc.last_tick = time.monotonic()
        self.assertFalse(svc.healthz()[0])
        ok, why = svc.healthz(live=True)
        self.assertTrue(ok)
        svc.last_tick -= S.HEALTH_TICK_MAX + 1
        self.assertFalse(svc.healthz(live=True)[0])                # a stuck scheduler still fails it

    def test_healthz_route(self):
        svc = self.service()
        srv = S.make_server(svc, 0, "127.0.0.1")
        _testenv.serve(srv)
        self.addCleanup(srv.shutdown)
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        svc.last_tick = time.monotonic() - S.HEALTH_TICK_MAX - 5
        c.request("GET", "/healthz")
        r = c.getresponse()
        self.assertEqual(r.status, 503)
        r.read()
        svc.last_tick = time.monotonic()
        c.request("GET", "/healthz")
        r = c.getresponse()
        self.assertEqual(r.status, 200)
        r.read()
        svc.config_error = "config changed but can't be read: x"
        c.request("GET", "/healthz")
        r = c.getresponse()
        self.assertEqual(r.status, 503)                            # plain /healthz: the error shows outside
        r.read()
        c.request("GET", "/healthz?live=1")
        r = c.getresponse()
        self.assertEqual(r.status, 200)                            # liveness: not restarted
        self.assertIn(b"can't be read", r.read())

    def test_dockerfile_uses_healthz(self):
        with open(os.path.join(os.path.dirname(HERE), "Dockerfile")) as fh:
            self.assertIn("/healthz", fh.read())


# ---------------------------------------------------------------- version gate and redirected writes
class VersionGate(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)

    def test_untested_major_refuses_writes_until_allowed(self):
        self.assertEqual(T.version_gate(self.model, "radarr", "7.0.3.10918"), (None, {}))   # verified live
        wb, paths = T.version_gate(self.model, "radarr", "8.0.0.1")
        self.assertIn('allow_untested_arr_versions lists "radarr 8"', wb)
        cli = _testenv.offline_client("http://127.0.0.1:9/api/v3", "k", "radarr", "radarr", False)
        cli.write_block = wb
        with self.assertRaisesRegex(T.Abort, "BLOCKED: PUT"):
            cli.put("/qualityprofile/1", {})
        self.model.dec["allow_untested_arr_versions"] = ["radarr 8"]
        self.assertEqual(T.version_gate(self.model, "radarr", "8.0.1"), (None, {}))
        self.assertEqual(T.version_gate(self.model, "radarr", "6.4.4"), (None, {}))
        self.assertEqual(T.version_gate(self.model, "sonarr", "4.0.20"), (None, {}))

    def test_sonarr5_quality_sizes_are_refused_even_when_allowed(self):
        self.model.dec["allow_untested_arr_versions"] = ["sonarr 5"]
        wb, paths = T.version_gate(self.model, "sonarr", "5.0.1")
        self.assertIsNone(wb)
        cli = _testenv.offline_client("http://127.0.0.1:9/api/v3", "k", "sonarr", "sonarr", False)
        cli.blocked_paths = paths
        with self.assertRaisesRegex(T.Abort, "quality sizes live in the profiles"):
            cli.put("/qualitydefinition/update", [])

    def test_connect_sets_the_gate(self):
        class Fake(T.Client):
            def get(self, p):
                return {"appName": "Radarr", "version": "8.0.0"}
        with mock.patch.object(T, "discover", lambda m: {"radarr": ("http://x/api/v3", "k")}), \
                mock.patch.object(T, "Client", Fake), redirect_stdout(io.StringIO()):
            cli = T.connect(self.model)["radarr"][0]
        self.assertIn("newer than this tool was tested on", cli.write_block)

    def test_config_format(self):
        self.model.c["decisions"]["allow_untested_arr_versions"] = ["radarr7"]
        with self.assertRaises(T.Abort):
            self.model._validate()

    def test_redirected_write_fails_instead_of_becoming_a_read(self):
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.send_response(301)
                self.send_header("Location", "/api/v3/elsewhere")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                body = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        _testenv.serve(srv)
        self.addCleanup(srv.shutdown)
        cli = T.Client(f"http://127.0.0.1:{srv.server_address[1]}/api/v3", "k", "radarr", "radarr", False)
        with self.assertRaisesRegex(RuntimeError, "HTTP 301"):
            cli.post("/command", {"name": "x"})


# ---------------------------------------------------------------- tier data
class TierData(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.ai = re.compile(self.model.rx("ai_upscale"), re.I)
        self.ed = re.compile(self.model.rx("edition"), re.I)

    def test_ai_upscales(self):
        for t in ("Movie.2019.AI-REMASTER.1080p.WEB-DL.x265-X", "Movie.2019.1080p.AI.Remastered.HEVC-X",
                  "Movie.1985.Upscaled.UHD.2160p.BluRay-X", "Movie.2019.1080p.BluRay.x265-RW"):
            self.assertTrue(self.ai.search(t), t)
            self.assertFalse(self.ed.search(t), t)                    # no +40 edition bonus for an AI remaster
        for t in ("Movie.1985.Remastered.1080p.BluRay.x264-GRP", "The.Upscale.Life.2019.1080p.WEB-DL-GRP",
                  "Movie.2019.1080p.BluRay.x265-RWX", "Movie.2019.1080p.BluRay.x265-ARW"):
            self.assertFalse(self.ai.search(t), t)
        self.assertTrue(self.ed.search("Movie.1985.Remastered.1080p.BluRay.x264-GRP"))

    def test_cmv4_is_lq(self):
        rx = dict(self.model.d["lq_title"])["CMv4"]
        self.assertTrue(re.search(rx, "Movie.2020.2160p.DV.CMv4.0-SiCFoI", re.I))


# ---------------------------------------------------------------- the plan page shows every delete
class PlanPage(C.ServiceBase):
    def test_eighty_deletes_all_render_and_the_command_waits_for_the_box(self):
        svc = self.service()
        ops = {k: [] for k in ("cf_create", "cf_update", "profile_create", "profile_update", "profile_delete",
                               "moves", "notes")}
        ops.update(instance="radarr", app="radarr", mode="tiered", qdef_update=None, mm_update=None,
                   cf_delete=[{"id": i, "name": f"Old {i}", "why": "retired"} for i in range(80)])
        pf = os.path.join(self.tmp, "plan.json")
        I.wjson(pf, {"instances": {"radarr": {"ops": ops}},
                     "scored_deletes": [{"instance": "radarr", "id": 3, "name": "Old 3", "scored": ["radarr 'x' +5"]}]})
        svc.plan_result = {"at": "2026-12-05T10:00:00", "rc": 0, "file": pf, "edits": svc.pending_edits(),
                           "config": svc.config_path, "data": S.IMAGE_TIERS, "promote": []}
        cs = svc.changes_status()
        self.assertEqual(len(cs["plan_details"]["deletes"]), 80)
        html = S.render_changes(cs, svc.change_choices(), "")
        self.assertEqual(sum(html.count(f">Old {i}<") for i in range(80)), 79)   # one is marked !!
        self.assertIn("<b>!!</b> Old 3", html)
        self.assertIn("id=ackdel", html)
        self.assertLess(html.index("id=ackdel"), html.index("class=gate"))


# ---------------------------------------------------------------- the four writers nobody tested
class Writers(RV.Base):
    def journal_rows(self, prefix):
        jdir = os.path.join(self.model.state_dir, "journals")
        fs = sorted(f for f in os.listdir(jdir) if f.startswith(prefix)) if os.path.isdir(jdir) else []
        rows = []
        for f in fs:
            with open(os.path.join(jdir, f)) as fh:
                rows += [json.loads(x) for x in fh if x.strip()]
        return rows, [os.path.join(jdir, f) for f in fs]

    def puts(self, mem):
        return [p for m, p in mem.writes if m == "PUT"]

    def test_relabel_lo_dry_run_apply_and_undo(self):
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.puts(self.radarr) + self.puts(self.sonarr), [])
        self.assertIn("(dry run)", out)
        rc, out = self.run_cmd(T.cmd_relabel_lo, apply=True)
        f13 = next(f for f in self.radarr.files if f["id"] == 13)
        self.assertEqual(f13["releaseGroup"], "LEGACY264LO")             # 2 GB over 1:40 h: under 2 GB/h
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 11)["releaseGroup"], "LEGACY264")
        rows, files = self.journal_rows("labels-")
        self.assertTrue(any(r.get("old") == {"releaseGroup": "LEGACY264"} and r["path"] == "/moviefile/13"
                            for r in rows))
        self.assertEqual(self.disney.writes, [])
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=files[-1], apply=True)
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 13)["releaseGroup"], "LEGACY264")

    def test_label_imports(self):
        self.radarr.items.append({"id": 4, "title": "Heat", "year": 1995, "qualityProfileId": 1, "monitored": True,
                                  "runtime": 170})
        self.radarr.files.append({"id": 14, "movieId": 4, "size": 5e9, "releaseGroup": "",
                                  "mediaInfo": I.mi("x265", "EAC3")})
        rc, out = self.run_cmd(T.cmd_label_imports, apply=False)
        self.assertEqual(self.puts(self.radarr), [])
        rc, out = self.run_cmd(T.cmd_label_imports, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 14)["releaseGroup"], "LEGACY265")
        self.assertEqual(self.disney.writes, [])
        rows, files = self.journal_rows("labels-")
        self.run_cmd(T.cmd_undo_labels, journal=files[-1], apply=True)
        self.assertEqual(next(f for f in self.radarr.files if f["id"] == 14)["releaseGroup"], "")

    def test_repair_names_dry_run_writes_nothing(self):
        rc, out = self.run_cmd(T.cmd_repair_names, apply=False, overwrite=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.puts(self.radarr) + self.puts(self.sonarr) + self.disney.writes, [])

    def test_repair_names_apply_journals_before_and_after(self):
        pf, plan, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=pf)
        self.assertEqual(rc, 0, out)
        # a Tigole x265 file whose name carries no group: the tier format can't match it
        self.radarr.files.append({"id": 15, "movieId": 3, "size": 5e9, "releaseGroup": "Tigole",
                                  "relativePath": "Barbershop (2002).mkv", "mediaInfo": I.mi("x265", "EAC3")})
        self.radarr.files = [f for f in self.radarr.files if f["id"] != 13]
        rc, out = self.run_cmd(T.cmd_repair_names, apply=True, overwrite=False)
        self.assertEqual(rc, 0, out)
        f15 = next(f for f in self.radarr.files if f["id"] == 15)
        rows, _ = self.journal_rows("scenenames-")
        self.assertEqual(f15["sceneName"], "Barbershop.2002.1080p.WEB-DL.x265-Tigole")
        self.assertTrue(any(r["path"] == "/moviefile/15" and r.get("old") == {"sceneName": None} for r in rows))
        self.assertEqual(self.disney.writes, [])

    def test_overlay_pin(self):
        rc, out = self.run_cmd(T.cmd_overlay_pin, apply=False)
        self.assertEqual(rc, 0, out)
        self.assertIn("0 titles pinned", out)            # no TVDB ids known yet: nothing to pin
        with open(self.overlay) as fh:
            self.assertIsNone(json.load(fh)["instances"]["sonarr"]["variants"]["Keep"][0]["tvdbId"])
        for s in self.sonarr.items:
            s["tvdbId"] = 1000 + s["id"]
        self.add_keep_profile()
        next(s for s in self.sonarr.items if s["title"] == "Example Keep Show")["qualityProfileId"] = 3
        rc, out = self.run_cmd(T.cmd_overlay_pin, apply=True)
        self.assertEqual(self.sonarr.writes, [])                       # it writes the overlay file, not Sonarr
        with open(self.overlay) as fh:
            keep = json.load(fh)["instances"]["sonarr"]["variants"]["Keep"][0]
        self.assertIn("wrote", out)
        self.assertEqual(keep["tvdbId"], 1001)

    def test_protected_library_refuses_label_writes(self):
        cli = _testenv.offline_client("http://127.0.0.1:9/api/v3", "k", "radarr", "radarr-archive", True)
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):
            T.write_label(type("C", (), {"get": lambda s, p: {"releaseGroup": "LEGACY264"},
                                         "put": cli.put})(), "radarr", T.Journal(os.path.join(self.tmp, "j.jsonl")),
                          "radarr-archive", {"id": 1}, "LEGACY264LO", "LEGACY264")

    def test_multi_episode_file_is_written_once(self):
        # one file holding S01E01-E02 is listed once per episode by some reads: label it once
        f = {"id": 31, "seriesId": 2, "seasonNumber": 1, "size": 1e9, "releaseGroup": "",
             "mediaInfo": I.mi("x264", "AC3", "0:22:00"), "relativePath": "S01E01E02.mkv"}
        self.sonarr.files += [f, dict(f)]
        self.run_cmd(T.cmd_label_imports, apply=True)
        self.assertEqual(self.puts(self.sonarr).count("/episodefile/31"), 1)


# ---------------------------------------------------------------- one redactor
class Redact(unittest.TestCase):
    def test_everything_secret_is_hidden(self):
        T.add_secret("https://ntfy.example.org/my-secret-topic-123")
        cases = ["key 0123456789abcdef0123456789ABCDEF here", "GET /x?apikey=s3cr3t&y=1", "X-Api-Key: s3cr3t",
                 "token=s3cr3t", "Authorization: Bearer s3cr3t", "http://user:s3cr3t@host/x",
                 "https://discord.com/api/webhooks/123/s3cr3t", "<urlopen error ntfy.example.org/my-secret-topic-123>",
                 "password=s3cr3t"]
        for c in cases:
            out = T.redact(c)
            self.assertNotIn("s3cr3t", out, c)
            self.assertNotIn("my-secret-topic-123", out, c)
            self.assertNotIn("0123456789abcdef", out, c)
        self.assertEqual(T.redact("nothing to hide"), "nothing to hide")

    def test_service_alerts_and_pages_use_it(self):
        self.assertEqual(S.SECRET_RX.sub("[redacted]", "token=abc"), "token=[redacted]")
        self.assertEqual(S.summary_of(["QUEUE CLEAN: apikey=abc"]), "QUEUE CLEAN: apikey=[redacted]")


class RedactAlerts(C.ServiceBase):
    def test_alert_text_and_ntfy_failure_are_redacted(self):
        svc = self.service()
        got = []
        svc.notifier = lambda t, m: got.append(m)
        svc.alert("x", "failed at http://ntfy.invalid/topic with Authorization: Bearer zzz")
        self.assertNotIn("zzz", got[0])
        svc.notifier = svc._ntfy
        with mock.patch.object(S, "notify_open",
                               side_effect=urllib.error.URLError("http://ntfy.invalid/topic refused")):
            svc._ntfy("t", "m")
        with open(os.path.join(self.cfg["state_dir"], "logs", "service.log")) as fh:
            log = fh.read()
        self.assertIn("ntfy failed", log)
        self.assertNotIn("ntfy.invalid/topic", log.split("ntfy failed")[1])


if __name__ == "__main__":
    unittest.main()
