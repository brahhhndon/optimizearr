"""The container pieces - the "local" connection (discovery + guards from mounted paths), groups-report and
service.py (scheduler + status page). Offline, like the rest. Run from the tool folder:
python3 -m unittest discover -s tests -v"""
import datetime, http.client, io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_library_variants as R4  # noqa: E402

KEYS = {"binhex-radarr": "0123456789abcdef0123456789abcdef",
        "binhex-sonarr": "fedcba9876543210fedcba9876543210",
        "radarr_4k": "aaaabbbbccccddddeeeeffff00001111"}
# what the server's /proc/mdstat showed inside a container (a paused parity check)
MDSTAT_PAUSED = R4.ParityGuard.PAUSED + "mdResyncCorr=1\n"
MDSTAT_RUNNING = MDSTAT_PAUSED.replace("mdResync=0", "mdResync=23437770700").replace("mdResyncDt=0", "mdResyncDt=30")
MDSTAT_IDLE = "mdState=STARTED\nmdResync=0\nmdResyncPos=0\nmdResyncDt=0\n"


def xml(key, port, urlbase=""):
    return (f"<Config>\n  <LogLevel>info</LogLevel>\n  <Port>{port}</Port>\n  <UrlBase>{urlbase}</UrlBase>\n"
            f"  <BindAddress>*</BindAddress>\n  <ApiKey>{key}</ApiKey>\n</Config>\n")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


class AppdataTree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.appdata = os.path.join(self.tmp, "appdata")
        write(os.path.join(self.appdata, "binhex-radarr", "config.xml"), xml(KEYS["binhex-radarr"], 7878))
        write(os.path.join(self.appdata, "binhex-sonarr", "config.xml"), xml(KEYS["binhex-sonarr"], 8989))
        write(os.path.join(self.appdata, "radarr", "4k", "config.xml"), xml(KEYS["radarr_4k"], 7879, "/r4k/"))
        write(os.path.join(self.appdata, "plex", "config.xml"), "<Config><Port>32400</Port></Config>")   # no ApiKey
        write(os.path.join(self.appdata, "a", "b", "c", "d", "config.xml"), xml("ffff" * 8, 1))           # too deep
        self.con = {"method": "local", "host": "192.168.1.10", "appdata": self.appdata}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ssh_output(self):
        """what ssh-discovery's remote shell loop prints for the same tree (`find -maxdepth 4`, ApiKey required)"""
        out = []
        for dirpath, _, files in os.walk(self.appdata):
            rel = os.path.relpath(os.path.join(dirpath, "config.xml"), self.appdata)
            if "config.xml" not in files or rel.count(os.sep) + 1 > 4:
                continue
            with open(os.path.join(dirpath, "config.xml")) as fh:
                text = fh.read()
            k, p, u = T._xml_tag(text, "ApiKey"), T._xml_tag(text, "Port"), T._xml_tag(text, "UrlBase")
            if k:
                out.append(f"/mnt/user/appdata/{rel}|{p}|{k}|{u}")
        return "\n".join(out) + "\n"


class LocalDiscovery(AppdataTree):
    def test_same_names_and_urls_as_ssh_discovery(self):
        model = mock.Mock()
        model.c = {"connection": self.con}
        local = T.discover(model)
        self.assertEqual(sorted(local), ["binhex-radarr", "binhex-sonarr", "radarr_4k"])
        self.assertEqual(local["radarr_4k"][0], "http://192.168.1.10:7879/r4k/api/v3")
        self.assertEqual(local["binhex-radarr"][0], "http://192.168.1.10:7878/api/v3")
        model.c = {"connection": {"method": "ssh-discovery", "ssh": "root@x", "host": "192.168.1.10",
                                  "appdata": "/mnt/user/appdata"}}
        done = mock.Mock(stdout=self.ssh_output())
        with mock.patch.object(T.subprocess, "run", return_value=done):
            ssh = T.discover(model)
        self.assertEqual(local, ssh)

    def test_missing_appdata_mount_stops(self):
        model = mock.Mock()
        model.c = {"connection": dict(self.con, appdata=os.path.join(self.tmp, "nope"))}
        with self.assertRaises(T.Abort):
            T.discover(model)

    def test_no_key_in_output_logs_or_status(self):
        """a whole read-only command through the real connect(), then the service's status JSON and logs"""
        cfg = RV.load(I.CONFIG)
        cfg["connection"] = dict(self.con, mdstat=os.path.join(self.tmp, "mdstat"),
                                 mover_pid=os.path.join(self.tmp, "run", "mover.pid"), cache_pool=self.tmp)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg["instances"] = {"binhex-radarr": cfg["instances"]["radarr"], "binhex-sonarr": cfg["instances"]["sonarr"]}
        for inst in cfg["instances"].values():
            inst.pop("features", None)
        cpath = os.path.join(self.tmp, "instances.json")
        I.wjson(cpath, cfg)
        write(os.path.join(self.tmp, "mdstat"), MDSTAT_IDLE)
        write(os.path.join(self.tmp, "run", "other.pid"), "1")
        recent = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        backends = {
            "http://192.168.1.10:7878/api/v3": T.MemArr("radarr", history=[
                {"eventType": "grabbed", "date": recent, "sourceTitle": "Film.2024.1080p.WEB-DL.H.264-ZZKEYTEST"}]),
            "http://192.168.1.10:8989/api/v3": T.MemArr("sonarr"),
            "http://192.168.1.10:7879/r4k/api/v3": T.MemArr("radarr")}
        seen_keys = []

        def fake_client(base, key, app, name, protect, journal=None, **kw):
            seen_keys.append(key)
            return backends[base]
        model = T.Model(config_path=cpath, need_overlay=False)
        buf = io.StringIO()
        with mock.patch.object(T, "Client", fake_client), redirect_stdout(buf):
            rc = T.cmd_groups_report(model, type("A", (), {"only": None, "days": 30})())
        out = buf.getvalue()
        self.assertEqual(rc, 1, out)
        self.assertIn("ZZKEYTEST", out)
        self.assertTrue(set(KEYS.values()) <= set(seen_keys))       # the keys were read, in memory
        svc = S.Service(cpath, runner=FakeRunner(), clock=Clock(), notifier=lambda *a: None)
        svc.log("verify").write("debug line X-Api-Key " + KEYS["binhex-radarr"] + "\n")   # even if one leaked in
        status = json.dumps(svc.status())
        files = []
        for dirpath, _, names in os.walk(cfg["state_dir"]):
            for f in names:
                with open(os.path.join(dirpath, f), errors="replace") as fh:
                    files.append(fh.read())
        for k in KEYS.values():
            self.assertNotIn(k, out)
            self.assertNotIn(k, status)
            for i, text in enumerate(files):
                if "debug line" not in text:
                    self.assertNotIn(k, text)
        self.assertIn("[redacted]", status)


class LocalGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.run = os.path.join(self.tmp, "run")
        write(os.path.join(self.run, "docker.pid"), "1")
        self.md = os.path.join(self.tmp, "mdstat")
        write(self.md, MDSTAT_IDLE)
        self.con = {"method": "local", "host": "h", "appdata": self.tmp, "mdstat": self.md,
                    "mover_pid": os.path.join(self.run, "mover.pid"), "cache_pool": self.tmp}
        self.sw = {"max_cache_pct": 75, "max_queue": 25}
        # the temp folder stands in for a pool here (on Linux it shares the root's file system); PoolMount tests
        # pool_problem itself
        p = mock.patch.object(T, "pool_problem", return_value=None)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def states(self, con=None):
        return {g["guard"]: (g["state"], g["detail"]) for g in T.local_guards(con or self.con, self.sw)}

    @staticmethod
    def vfs(pct_used):
        return mock.Mock(f_blocks=1000, f_bfree=1000 - pct_used * 10, f_bavail=1000 - pct_used * 10, f_frsize=10 ** 9)

    def test_all_clear(self):
        with mock.patch("os.statvfs", return_value=self.vfs(40)):
            st = self.states()
        self.assertEqual({k: v[0] for k, v in st.items()}, {"cache": "ok", "mover": "ok", "parity": "ok"}, st)

    def test_parity_running_paused_idle(self):
        for text, want, detail in ((MDSTAT_RUNNING, "wait", "parity check is running"), (MDSTAT_PAUSED, "ok", "paused"),
                                   (MDSTAT_IDLE, "ok", "idle")):
            write(self.md, text)
            with mock.patch("os.statvfs", return_value=self.vfs(10)):
                self.assertEqual(self.states()["parity"], (want, detail))

    def test_mover_pid_file(self):
        with mock.patch("os.statvfs", return_value=self.vfs(10)):
            self.assertEqual(self.states()["mover"], ("ok", "idle"))
            write(self.con["mover_pid"], "3809488\n")
            self.assertEqual(self.states()["mover"], ("wait", "mover is running"))

    def test_cache_above_and_below_limit(self):
        with mock.patch("os.statvfs", return_value=self.vfs(80)):
            self.assertEqual(self.states()["cache"][0], "wait")
        with mock.patch("os.statvfs", return_value=self.vfs(75)):
            self.assertEqual(self.states()["cache"][0], "ok")
        with mock.patch("os.statvfs", side_effect=FileNotFoundError(2, "No such file")):
            self.assertEqual(self.states()["cache"][0], "wait")

    def test_missing_files_mean_wait_never_go(self):
        cases = {"parity": dict(self.con, mdstat=os.path.join(self.tmp, "nope")),
                 "mover": dict(self.con, mover_pid=os.path.join(self.tmp, "norun", "mover.pid")),
                 "cache": dict(self.con, cache_pool=None)}
        for guard, con in cases.items():
            st = self.states(con)
            self.assertEqual(st[guard][0], "wait", (guard, st))
            self.assertTrue(st[guard][1].startswith("cannot"), st[guard])
        write(self.md, "something else entirely\n")                 # no md driver keys: not "idle"
        self.assertEqual(self.states()["parity"][0], "wait")
        os.remove(os.path.join(self.run, "docker.pid"))             # an empty run folder is a missing mount
        self.assertEqual(self.states()["mover"][0], "wait")

    def test_sweep_guards_uses_them_and_static_is_not_applicable(self):
        model = mock.Mock()
        model.c = {"connection": self.con}
        write(self.con["mover_pid"], "1\n")
        with mock.patch("os.statvfs", return_value=self.vfs(10)):
            self.assertEqual(T.sweep_guards(model, {}, self.sw), "mover is running")
        model.c = {"connection": {"method": "static"}}
        self.assertEqual({g["state"] for g in T.host_guards(model, self.sw)}, {"n/a"})
        self.assertIsNone(T.sweep_guards(model, {}, self.sw))


class PoolMount(unittest.TestCase):
    """1.0.7: the cache guard read an empty /mnt/cache (a folder of Unraid's RAM root file system on a server whose
    pools have other names) and said "OK, 5% full". A path that isn't a pool of its own now waits, saying why"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def other_dev(self, *paths):
        real = os.stat
        dev = real("/").st_dev + 1
        return mock.patch.object(T.os, "stat", lambda p, *a, **k: os.stat_result(
            (0o40755, 0, dev) + (0,) * 7) if p in paths else real(p, *a, **k))

    def test_same_file_system_as_root_is_no_pool(self):
        write(os.path.join(self.tmp, "media", "x"), "1")
        why = T.pool_problem(self.tmp, root=os.path.dirname(os.path.join(self.tmp, "media", "x")))
        self.assertIn("this container's own file system", why)

    def test_empty_folder_is_no_pool_and_a_full_one_is(self):
        empty = os.path.join(self.tmp, "cache")
        os.makedirs(empty)
        with self.other_dev(empty):
            self.assertIn("empty", T.pool_problem(empty))
        write(os.path.join(empty, "library", "a"), "1")
        with self.other_dev(empty):
            self.assertIsNone(T.pool_problem(empty))
        self.assertIn("can't be read", T.pool_problem(os.path.join(self.tmp, "nope")))

    def test_guard_waits_and_says_why(self):
        empty = os.path.join(self.tmp, "cache")
        os.makedirs(empty)
        with self.other_dev(empty), mock.patch("os.statvfs", return_value=mock.Mock(
                f_blocks=1000, f_bfree=950, f_bavail=950, f_frsize=10 ** 9)):
            g = next(x for x in T.local_guards({"cache_pool": empty}, {}) if x["guard"] == "cache")
        self.assertEqual(g["state"], "wait")
        self.assertTrue(g["detail"].startswith("cannot read cache pool"), g)
        self.assertIn("this path isn't a pool", g["detail"])

    def test_ssh_df_on_the_root_file_system_waits(self):
        model = mock.Mock()
        model.c = {}
        out = ("rootfs 16000000 800000 15200000 5% /\nMOVER=0\nmdResyncPos=0\nGUARDS-END\n")
        with mock.patch.object(T, "ssh_run", return_value=out):
            g = T.ssh_guards(model, {"cache_pool": "/mnt/cache"})[0]
        self.assertEqual(g["state"], "wait")
        self.assertIn("isn't a pool", g["detail"])
        with mock.patch.object(T, "ssh_run", return_value=out.replace(" /\n", " /mnt/cache\n", 1)):
            self.assertEqual(T.ssh_guards(model, {"cache_pool": "/mnt/cache"})[0]["state"], "ok")

    def test_candidates_from_the_mount_table(self):
        for d in ("host/cache", "host/downloads", "host/media", "config"):
            os.makedirs(os.path.join(self.tmp, d))
        t = self.tmp
        mi = os.path.join(self.tmp, "mountinfo")
        write(mi, "\n".join([
            "1 0 0:31 / / rw - overlay overlay rw",
            f"2 1 0:44 / {t}/host/cache ro - btrfs /dev/nvme0n1p1 rw",
            f"3 1 0:45 /library {t}/host/downloads ro - xfs /dev/sdb1 rw",
            f"4 1 0:46 /library {t}/host/media ro - fuse.shfs shfs rw",
            "5 1 0:44 /appdata/optimizearr /config rw - btrfs /dev/nvme0n1p1 rw",
            "6 1 0:44 /x /etc/hosts rw - btrfs /dev/nvme0n1p1 rw",
            "7 1 0:5 / /proc rw - proc proc rw"]) + "\n")
        with mock.patch.object(T, "_POOL_SKIP_RX", T.re.compile(r"^/(proc|etc|config)(/|\Z)")):
            got = T.pool_candidates(mi)
        self.assertEqual([(x["path"], x["whole"], x["fs"]) for x in got],
                         [(f"{t}/host/cache", True, "btrfs"), (f"{t}/host/downloads", False, "xfs")])
        self.assertEqual(T.pool_candidates(os.path.join(self.tmp, "none")), [])


class GroupsReport(RV.Base):
    def history(self, *titles, days_ago=1):
        when = (datetime.datetime.utcnow() - datetime.timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return [{"eventType": "grabbed", "date": when, "sourceTitle": t, "data": {}} for t in titles]

    def test_known_aliases_and_new_group_once(self):
        self.sonarr.history = self.history(
            "Show.S01E01.1080p.WEB.h264-NTb", "Show.S01.1080p.AMZN.WEB-DL.DDP5.1.H.264-CasSt",
            "Show.S01E02.1080p.WEB.h264-play", "Show.S01E03.1080p.WEB.h264-DiMEPiE", "Show.S01E04.1080p.WEB.h264-POKE",
            "Show.S01E05.1080p.WEB.h264-PublicHD", "Show.S01E06.1080p.BluRay.x265-Tigole",
            "Show.S01E07.1080p.WEB.h264-ZZNEWGRP", "Show.S01E08.1080p.WEB.h264-ZZNEWGRP") + \
            self.history("Show.S01E09.1080p.WEB.h264-ZZOLDGRP", days_ago=90)
        self.radarr.history = self.history("Film.2024.1080p.WEB-DL.DDP5.1.x265-ZZNEWGRP")
        rc, out = self.run_cmd(T.cmd_groups_report, days=30)
        self.assertEqual(rc, 1, out)
        rep = RV.load(os.path.join(self.model.state_dir, "groups-report.json"))
        self.assertEqual([g["group"] for g in rep["groups"]], ["ZZNEWGRP"], out)
        self.assertEqual(rep["groups"][0]["grabs"], 3)
        self.assertEqual(sorted(rep["groups"][0]["instances"]), ["radarr", "sonarr"])
        self.assertEqual(rep["new"], ["ZZNEWGRP"])
        rc, out = self.run_cmd(T.cmd_groups_report, days=30)       # seen now: listed, not new
        self.assertEqual(rc, 0, out)
        self.assertIn("ZZNEWGRP", out)
        self.assertEqual(RV.load(os.path.join(self.model.state_dir, "groups-report.json"))["new"], [])

    def test_cli_wires_the_command(self):
        with mock.patch.object(T, "cmd_groups_report", return_value=0) as fn, \
                mock.patch.object(T, "Model", return_value=self.model):
            self.assertEqual(T.main(["groups-report", "--days", "7"]), 0)
        self.assertEqual(fn.call_args[0][1].days, 7)


# ================================================================= service.py
class Clock:
    def __init__(self, t=None):
        self.t = t or datetime.datetime(2026, 12, 4, 12, 0, 0)

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += datetime.timedelta(**kw)

    def mono(self):
        """the service's monotonic clock (job time limits) follows this fake one in tests: real seconds, so a DST
        change of the local wall time is not an hour of running (.timestamp() reads the naive time as local)"""
        return self.t.timestamp()


class FakePopen:
    """the Popen inside a FakeProc: terminate/kill end it (rc -15 / -9) unless it ignores signals"""
    def __init__(self, proc):
        self.proc, self.signals, self.ignore = proc, [], False

    def terminate(self):
        self.signals.append("term")
        if not self.ignore:
            self.proc.rc = -15

    def kill(self):
        self.signals.append("kill")
        self.proc.rc = -9

    def wait(self, timeout=None):
        if self.proc.rc is None:
            import subprocess
            raise subprocess.TimeoutExpired("fake", timeout)
        return self.proc.rc


class FakeProc:
    def __init__(self):
        self.rc = None
        self.lines = []
        self.p = FakePopen(self)

    def poll(self):
        return self.rc


class FakeRunner:
    def __init__(self, rcs=None):
        self.rcs = rcs or {}
        self.calls, self.spawned = [], []
        self.active = self.max_active = 0
        self.during = []            # (job, sweep alive?) at the moment each job ran

    def run(self, name, args, log, should_abort=lambda: False):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.calls.append(name)
        self.during.append((name, bool(self.spawned and self.spawned[-1].rc is None)))
        rc = self.rcs.get(name, 0)
        if name in getattr(self, "lines", {}):        # a test gives the exact output
            log.write(f"{name} ran\n")
            self.active -= 1
            return rc, list(self.lines[name])
        line = {"verify": "VERIFY PASSED" if rc == 0 else "VERIFY FAILED - the sweep stays locked.",
                "drift": "no drift" if rc == 0 else "DRIFT:", "groups-report": "GROUPS REPORT: 1 new group(s): X"}
        log.write(f"{name} ran\n")
        self.active -= 1
        return rc, [f"{name} ran", line.get(name, "done")]

    def spawn(self, args, log, on_line):
        p = FakeProc()
        p.on_line = on_line
        self.spawned.append(p)
        return p


class ServiceBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = RV.load(I.CONFIG)
        cfg["state_dir"] = os.path.join(self.tmp, "state")
        cfg["notify"] = {"ntfy_url": "http://ntfy.invalid/topic"}
        self.cfg = cfg
        self.cpath = os.path.join(self.tmp, "instances.json")
        I.wjson(os.path.join(self.tmp, "overlay.json"), {"schema": 1, "instances": {"sonarr": {"variants": {
            "Keep": [{"title": "Example Keep Show", "year": 2002, "tvdbId": None}],
            "Efficient": [{"title": "Example Sitcom", "year": 1999, "tvdbId": None}]}}}})
        self.clock = Clock()
        self.sent = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def service(self, jobs=None, rcs=None):
        if jobs is not None:
            # the report jobs stay out of the scheduler tests unless a test names them
            jobs = dict({k: {"enabled": False} for k in ("queue-clean", "upgrade-report", "import-check",
                                                          "trash-watch", "fleet", "search-report", "dict-watch",
                                                          "hdr-audit", "group-audit", "scorecard", "plex-check",
                                                          "early-fakes")}, **jobs)
            self.cfg["service"] = {"jobs": jobs}
        I.wjson(self.cpath, self.cfg)
        self.runner = FakeRunner(rcs)
        return S.Service(self.cpath, runner=self.runner, clock=self.clock,
                         notifier=lambda title, msg: self.sent.append(title))

    @property
    def stop_file(self):
        return os.path.join(self.cfg["state_dir"], "sweep.stop")


class LibraryDidNotAnswer(ServiceBase):
    """a report that couldn't read a library runs once more, ten minutes later; never again until a run reads it"""
    def test_one_more_run(self):
        svc = self.service(jobs={"audit": {"at": "05:00"}})
        for line in ("AUDIT: 3 mis-scored file(s) in 2 title(s); 1 library not read (radarr): the last results are kept",
                     "STOP: no library answered (radarr, sonarr): nothing was checked, the last results are kept"):
            svc.recheck_due.clear()
            self.runner.lines = {"audit": [line]}
            svc.run_job("audit")
            due = svc.recheck_due["audit"]
            self.assertEqual((due - self.clock()).total_seconds(), 600)
            svc.recheck_due.clear()
            svc.run_job("audit")                                 # still down: the next run is the scheduled one
            self.assertEqual(svc.recheck_due, {})
            self.runner.lines = {"audit": ["AUDIT: 3 mis-scored file(s) in 2 title(s)"]}
            svc.run_job("audit")
            self.assertEqual(svc.recheck_due, {})


class NextRun(unittest.TestCase):
    def test_at_and_every_hours(self):
        t = datetime.datetime(2026, 12, 4, 3, 0)
        self.assertEqual(S.next_run({"at": "03:30"}, t), datetime.datetime(2026, 12, 4, 3, 30))
        self.assertEqual(S.next_run({"at": "03:30"}, datetime.datetime(2026, 12, 4, 3, 30)),
                         datetime.datetime(2026, 12, 5, 3, 30))                 # just ran: tomorrow
        self.assertEqual(S.next_run({"at": "03:30"}, datetime.datetime(2026, 12, 31, 23, 0)),
                         datetime.datetime(2027, 1, 1, 3, 30))
        self.assertEqual(S.next_run({"every_hours": 6}, t), t)                  # never ran: now
        self.assertEqual(S.next_run({"every_hours": 6}, t, t - datetime.timedelta(hours=1)),
                         t + datetime.timedelta(hours=5))
        self.assertEqual(S.next_run({"every_hours": 6}, t, t - datetime.timedelta(days=2)), t)   # overdue: now
        self.assertEqual(S.next_run({"every_hours": 0.5}, t, t), t + datetime.timedelta(minutes=30))
        self.assertIsNone(S.next_run({"enabled": False, "every_hours": 1}, t))

    def test_config_defaults_and_typos(self):
        c = S.service_config({})
        self.assertEqual(c["port"], 8484)
        self.assertEqual(c["jobs"]["verify"], {"at": "03:30"})
        self.assertIs(c["jobs"]["sweep"]["enabled"], False)
        self.assertEqual(S.service_config({"service": {"jobs": {"drift": {"every_hours": 2}}}})["jobs"]["drift"],
                         {"every_hours": 2})
        self.assertEqual(S.service_config({"service": {"jobs": {"audit": {"every_hours": 12}}}})["jobs"]["audit"],
                         {"every_hours": 12})          # replaces the default "at", not added to it
        for bad in ({"jobs": {"verfy": {}}}, {"jobs": {"verify": {"at": "3:75"}}}, {"prot": 1},
                    {"allowed_hosts": "tower.local"}, {"allowed_hosts": [""]}):
            with self.assertRaises(ValueError):
                S.service_config({"service": bad})

    def test_arrtool_accepts_the_service_block(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.assertIn("service", m.c)


class Scheduler(ServiceBase):
    def test_one_job_at_a_time_in_order(self):
        self.clock.t = datetime.datetime(2026, 12, 4, 3, 0)
        svc = self.service({"verify": {"at": "03:30"}, "audit": {"at": "03:30"}, "groups-report": {"at": "03:30"},
                            "drift": {"every_hours": 6}})
        svc.tick()
        self.assertEqual(self.runner.calls, ["drift"])          # never ran: due now; the rest wait for 03:30
        self.clock.advance(minutes=31)
        for _ in range(5):
            svc.tick()
        self.assertEqual(self.runner.calls, ["drift", "verify", "audit", "groups-report"])
        self.assertEqual(self.runner.max_active, 1)
        st = RV.load(os.path.join(self.cfg["state_dir"], "service.json"))
        self.assertEqual(st["jobs"]["verify"]["rc"], 0)
        self.assertEqual(st["jobs"]["verify"]["summary"], "VERIFY PASSED")
        self.assertEqual(st["next"]["verify"], "2026-12-05T03:30:00")
        self.assertEqual(st["next"]["drift"], "2026-12-04T09:00:00")

    def test_verify_stops_the_sweep_first_and_restarts_it_after_a_pass(self):
        self.clock.t = datetime.datetime(2026, 12, 4, 3, 0)
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}, "audit": {"enabled": False},
                            "groups-report": {"enabled": False}})
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)
        first = self.runner.spawned[0]
        self.clock.advance(minutes=30)
        svc.tick()
        self.assertTrue(os.path.exists(self.stop_file))          # asked to end its batch
        self.assertEqual(self.runner.calls, [])                  # verify waits for it
        svc.tick()
        self.assertEqual(self.runner.calls, [])
        os.remove(self.stop_file)                                # the sweep reads and removes it, then exits 0
        first.rc = 0
        svc.tick()
        self.assertEqual(self.runner.calls, ["verify"])
        self.assertEqual(self.runner.during, [("verify", False)])  # never alongside a sweep
        self.assertEqual(len(self.runner.spawned), 2)            # restarted right after the pass

    def test_failed_verify_keeps_the_sweep_stopped_and_alerts(self):
        self.clock.t = datetime.datetime(2026, 12, 4, 3, 29)
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}, "audit": {"enabled": False},
                            "groups-report": {"enabled": False}}, rcs={"verify": 1})
        svc.tick()
        self.clock.advance(minutes=1)
        svc.tick()
        self.runner.spawned[0].rc = 0
        svc.tick()
        self.assertEqual(self.runner.calls, ["verify"])
        self.clock.advance(hours=2)
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)
        self.assertIn("Optimizearr: Config check failed", self.sent)
        self.assertEqual(svc.status()["sweep"]["state"], "error")

    def test_sweep_restarts_after_pause_but_not_after_an_error(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}, "verify": {"enabled": False},
                            "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        svc.tick()
        self.runner.spawned[0].rc = 0
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)            # waits sweep.pause first
        self.clock.advance(seconds=self.cfg["sweep"]["pause"] + 1)
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 2)
        p = self.runner.spawned[1]
        p.lines = ["", "STOP: radarr: not reachable"]
        p.rc = 2
        svc.tick()
        self.clock.advance(hours=3)
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 2)
        self.assertIn("Optimizearr: The upgrade search stopped", self.sent)
        self.assertIn("radarr: not reachable", svc.status()["sweep"]["reason"])

    def test_repair_imports_only_while_the_sweep_is_off(self):
        svc = self.service({"repair-imports": {"enabled": True, "every_hours": 1}, "drift": {"enabled": False}})
        svc.tick()
        self.assertEqual(self.runner.calls, ["repair-imports"])
        svc = self.service({"repair-imports": {"enabled": True}, "sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        self.assertNotIn("repair-imports", self.runner.calls[1:])

    def test_long_guard_wait_alerts(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        p = self.runner.spawned[0]
        p.on_line("  12-04 12:00 waiting: parity check is running")
        self.clock.advance(hours=11)
        p.on_line("  12-04 23:00 waiting: parity check is running")
        svc.tick()
        self.assertEqual(self.sent, [])
        self.clock.advance(hours=2)
        svc.tick()
        self.assertEqual(self.sent, ["Optimizearr: The upgrade search is waiting: parity"])
        self.assertEqual(svc.status()["sweep"]["waiting_on"], "parity")

    def test_sigterm_writes_stop_and_waits_at_most_60s(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        svc.begin_shutdown()
        self.assertTrue(os.path.exists(self.stop_file))
        naps = []

        def sleep(s):
            naps.append(s)
            self.clock.advance(seconds=s)
        svc.finish_shutdown(sleep)
        self.assertEqual(sum(naps), 60)
        svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)            # nothing new starts once stopping

    def test_a_sweep_still_running_after_the_wait_is_ended(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        p = self.runner.spawned[0]
        p.p.ignore = True                                        # it ignores SIGTERM
        svc.begin_shutdown()
        svc.finish_shutdown(lambda s: self.clock.advance(seconds=s))
        self.assertEqual(p.p.signals, ["term", "kill"])          # not left running with nothing watching it
        self.assertIsNotNone(p.poll())

    def test_a_stop_that_cant_be_written_ends_the_sweep(self):
        svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        svc.tick()
        p = self.runner.spawned[0]
        real_open = open

        def no_space(path, *a, **k):
            if str(path) == svc.stop_file:
                raise OSError(28, "No space left on device")
            return real_open(path, *a, **k)
        with mock.patch("builtins.open", no_space):
            svc.request_stop()                                   # must not raise out of SIGTERM and the tick
        self.assertEqual(p.p.signals, ["term"])
        self.assertIn(svc.stop_file, S.STATE_WRITE_ERRORS)
        S.STATE_WRITE_ERRORS.pop(svc.stop_file, None)

    def test_alerts_at_most_once_a_day(self):
        svc = self.service()
        self.assertTrue(svc.alert("new release groups", "x"))
        self.clock.advance(hours=19)                             # 1.3.0 (C12-5): a day is 20 hours or more, it was 24
        self.assertFalse(svc.alert("new release groups", "x"))
        self.assertTrue(svc.alert("job failed: audit", "y"))     # another alert is its own key
        svc = self.service()                                     # survives a restart
        self.assertFalse(svc.alert("new release groups", "x"))
        self.clock.advance(hours=2)
        self.assertTrue(svc.alert("new release groups", "x"))
        self.assertEqual(self.sent, ["Optimizearr: New release groups to rank", "Optimizearr: Library audit failed",
                                     "Optimizearr: New release groups to rank"])

    def test_job_results_raise_the_right_alerts(self):
        svc = self.service({"drift": {"every_hours": 6}, "groups-report": {"every_hours": 24},
                            "audit": {"every_hours": 24}}, rcs={"drift": 1, "groups-report": 1, "audit": 2})
        for _ in range(4):
            svc.tick()
        self.assertEqual(sorted(self.sent), ["Optimizearr: Library audit failed", "Optimizearr: New release groups to rank"])
        self.assertEqual([d["key"] for d in svc.digest], ["drift found"])     # drift waits for the digest


class StatusServer(ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False}})
        self.svc.tick()
        os.makedirs(os.path.join(self.cfg["state_dir"]), exist_ok=True)
        with open(os.path.join(self.cfg["state_dir"], "audit-20261204-040000.md"), "w") as fh:
            fh.write("# arrtool audit\n\n## radarr (radarr 6.4.4)\n- mis-scored x265 files: 12 in 4 titles (3 in "
                     "monitored titles)\n\n## radarr-archive (radarr 6.4.4) PROTECTED\n")
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, body

    def test_api_status_keys_and_no_secrets(self):
        code, body = self.req("GET", "/api/status")
        self.assertEqual(code, 200)
        st = json.loads(body)
        self.assertTrue({"jobs", "sweep", "guards", "audit", "groups", "versions", "verify_passed"} <= set(st))
        self.assertEqual(set(st["jobs"]), {"verify", "drift", "fleet", "audit", "groups-report", "repair-imports",
                                           "queue-clean", "upgrade-report", "import-check", "trash-watch",
                                           "search-report", "dict-watch", "hdr-audit", "group-audit", "scorecard",
                                           "plex-check", "plex-snapshot", "plex-addedat", "sub-audit",
                                           "requests-audit", "usenet-audit", "storage-audit", "watch-audit",
                                           "leaving-soon", "media-check", "media-snapshot", "media-addedat",
                                           "torrent-audit", "integrity-scan", "detect-deletions",
                                           "posters", "backup-check", "profile-templates", "hygiene-audit",
                                           "backup", "arr-settings", "mover-pause", "lidarr-report", "qbit-tag",
                                           "qbit-signals", "qbit-category", "space-pause", "load-report",
                                           "blocklist-report", "removal-regret", "keep-fixed", "indexer-retest",
                                           "early-fakes", "legacy-groups"})
        for j in st["jobs"].values():
            self.assertTrue({"last", "rc", "duration", "summary", "next", "log", "enabled"} <= set(j), j)
        self.assertEqual(st["audit"]["libraries"]["radarr"]["misscored"], 12)
        self.assertEqual(st["sweep"]["state"], "running")
        self.assertEqual({g["guard"] for g in st["guards"]}, {"cache", "mover", "parity"})
        text = body.decode()
        self.assertNotIn("ntfy.invalid", text)                   # the alert URL is a secret too
        for k in ("api_key", "ApiKey", "X-Api-Key"):
            self.assertNotIn(k, text)
        code, page = self.req("GET", "/search")                  # the search's own page
        self.assertEqual(code, 200)
        self.assertIn(b">Stop upgrade search</button>", page)
        self.assertNotIn(b">Stop upgrade search</button>", self.req("GET", "/")[1])   # Status: a summary
        # E33: that Stop is a pause is said before the button
        self.assertLess(page.index(b"is a pause:</b> it starts again by itself"), page.index(b">Stop upgrade search</button>"))
        assert_scripts_ok(self, page)
        self.assertNotIn(b"http", page.split(b"<body>")[1].replace(b"http-equiv", b""))   # no external assets

    def test_stop_sweep_needs_post_and_same_origin(self):
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        self.assertEqual(self.req("POST", "/api/stop-sweep")[0], 403)
        self.assertEqual(self.req("POST", "/api/stop-sweep", {"Origin": "http://evil.example"})[0], 403)
        self.assertFalse(os.path.exists(self.stop_file))
        self.assertEqual(self.req("GET", "/api/stop-sweep", origin)[0], 405)
        self.assertEqual(self.req("POST", "/api/stop-sweep", origin)[0], 200)
        self.assertTrue(os.path.exists(self.stop_file))
        self.runner.spawned[0].rc = 0                            # the sweep ends its batch
        os.remove(self.stop_file)
        self.svc.tick()
        self.clock.advance(hours=1)
        self.svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)            # and is not restarted
        self.assertIn("stopped from the status page", self.svc.status()["sweep"]["reason"])

    def test_everything_else_is_404_or_405(self):
        for m, p, want in (("GET", "/nope", 404), ("GET", "/api/plan", 404), ("POST", "/", 404),
                           ("POST", "/api/apply", 404), ("PUT", "/api/stop-sweep", 405), ("DELETE", "/", 405),
                           ("PATCH", "/api/status", 405), ("OPTIONS", "/", 405)):
            self.assertEqual(self.req(m, p, {"Origin": f"http://127.0.0.1:{self.port}"})[0], want, (m, p))

    def test_unknown_host_names_are_refused(self):
        """DNS rebinding: a page on evil.example resolves its own name to this server, so the browser sends
        Host: evil.example and Origin: http://evil.example - which would pass a plain same-origin check"""
        evil = {"Host": f"evil.example:{self.port}", "Origin": f"http://evil.example:{self.port}"}
        for m, p in (("GET", "/api/status"), ("GET", "/"), ("POST", "/api/stop-sweep"), ("PUT", "/api/stop-sweep")):
            code, body = self.req(m, p, evil)
            self.assertEqual(code, 421, (m, p))
            self.assertNotIn(b"sweep", body)
        self.assertFalse(os.path.exists(self.stop_file))
        self.assertEqual(self.req("GET", "/api/status", {"Host": ""})[0], 421)
        for host in (f"localhost:{self.port}", f"[::1]:{self.port}", f"192.168.1.10:{self.port}"):
            self.assertEqual(self.req("GET", "/api/status", {"Host": host})[0], 200, host)
        # a name the owner listed (and connection.host) is accepted
        self.cfg["service"]["allowed_hosts"] = ["Tower.local"]
        self.cfg["connection"] = {"method": "static", "host": "nas.lan"}
        svc = self.service()
        self.assertTrue(S.host_allowed("tower.local:8484", svc.allowed_hosts))
        self.assertTrue(S.host_allowed("nas.lan", svc.allowed_hosts))
        self.assertFalse(S.host_allowed("tower.local.evil.example", svc.allowed_hosts))

    def test_stop_sweep_refuses_cross_site_fetch_metadata_and_referer_only(self):
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        self.assertEqual(self.req("POST", "/api/stop-sweep", dict(origin, **{"Sec-Fetch-Site": "cross-site"}))[0], 403)
        self.assertEqual(self.req("POST", "/api/stop-sweep", {"Referer": f"http://127.0.0.1:{self.port}/"})[0], 403)
        self.assertFalse(os.path.exists(self.stop_file))
        self.assertEqual(self.req("POST", "/api/stop-sweep", dict(origin, **{"Sec-Fetch-Site": "same-origin"}))[0], 200)

    def test_security_headers(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        for path in ("/", "/api/status", "/nope"):
            c.request("GET", path)
            r = c.getresponse()
            r.read()
            csp = r.getheader("Content-Security-Policy") or ""
            self.assertIn("default-src 'none'", csp, path)
            self.assertIn("frame-ancestors 'none'", csp, path)
            # 1.1.0: one of the two fixed CSPs; script-src 'self' only, and only on a page that loads the page script
            self.assertIn(csp, (S.CSP, S.CSP_SCRIPT), path)
            self.assertNotIn("unsafe-eval", csp)
            self.assertNotIn("'unsafe-inline'", csp.split("script-src")[1].split(";")[0] if "script-src" in csp else "")
            self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(r.getheader("Referrer-Policy"), "same-origin")
            self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        c.close()

    def test_log_secrets_are_redacted(self):
        self.svc.log("drift").write("oops 0123456789abcdef0123456789abcdef\n")
        self.svc.log("drift").write("GET http://radarr:7878/api/v3/queue?apikey=s3cr3t&page=1\n")
        st = json.loads(self.req("GET", "/api/status")[1])
        self.assertEqual(st["jobs"]["drift"]["log"][-2:], ["oops [redacted]",
                                                          "GET http://radarr:7878/api/v3/queue?apikey=[redacted]&page=1"])


class RotatingLogFile(unittest.TestCase):
    def test_rotates_and_keeps_three(self):
        tmp = tempfile.mkdtemp()
        try:
            log = S.RotatingLog(os.path.join(tmp, "logs", "x.log"), max_bytes=100, keep=3)
            for i in range(10):
                log.write(f"{i}" * 60 + "\n")
            names = sorted(os.listdir(os.path.join(tmp, "logs")))
            self.assertEqual(names, ["x.log", "x.log.1", "x.log.2", "x.log.3"])
            self.assertEqual(S.tail(os.path.join(tmp, "logs", "x.log"), 1), ["9" * 60])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
