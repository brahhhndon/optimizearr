"""State files, locks and crash recovery: the sweep lock under a race, snoozes the sweep can't write over,
owner state that is never taken as empty, a scheduler that survives a full disk, catch-up runs, journals in
order, Undo for a move cut off before its ok line, atomic writes, queue-clean's lock, one service per state dir"""
import contextlib, datetime, errno, io, json, os, re, shutil, subprocess, sys, tempfile, textwrap, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_leaving_soon as LS  # noqa: E402


class FakeModel:
    c = {}

    def __init__(self, d):
        self.state_dir = d

    def tool_info(self):
        return {"data_sha": "x"}


def tmpdir(tc):
    d = tempfile.mkdtemp()
    tc.addCleanup(shutil.rmtree, d, True)
    return d


RACER = textwrap.dedent("""
    import json, os, sys, time
    sys.path.insert(0, {root!r})
    import arrtool as T
    lock, log, hold = sys.argv[1], sys.argv[2], float(sys.argv[3])
    try:
        h = T.take_sweep_lock(lock, lambda held: "busy", wait=0)
    except T.Abort:
        sys.exit(3)
    t0 = time.time()
    time.sleep(hold)
    with open(log, "a") as fh:
        fh.write(json.dumps([os.getpid(), t0, time.time()]) + "\\n")
    h.release()
""")


class SweepLockRace(unittest.TestCase):
    """two processes never hold the sweep lock at once, and a run never removes a lock that isn't its own"""
    def test_processes_never_overlap(self):
        d = tmpdir(self)
        lock, log = os.path.join(d, "sweep.lock"), os.path.join(d, "held.jsonl")
        script = os.path.join(d, "racer.py")
        with open(script, "w") as fh:
            fh.write(RACER.format(root=ROOT))
        procs = [subprocess.Popen([sys.executable, script, lock, log, "0.3"]) for _ in range(6)]
        rcs = [p.wait(timeout=60) for p in procs]
        self.assertIn(0, rcs)
        self.assertTrue(all(rc in (0, 3) for rc in rcs), rcs)
        with open(log) as fh:
            spans = sorted(json.loads(x)[1:] for x in fh)
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            self.assertLessEqual(a1, b0 + 0.01)                     # never two holders at once
        self.assertFalse(os.path.exists(lock))

    def test_release_keeps_someone_elses_pid_file(self):
        d = tmpdir(self)
        lock = os.path.join(d, "sweep.lock")
        h = T.take_sweep_lock(lock, lambda held: "busy")
        with open(lock, "w") as fh:
            fh.write("12345")                                      # not this process's any more
        h.release()
        self.assertTrue(os.path.exists(lock))

    def test_empty_pid_file_counts_as_held_while_fresh(self):
        d = tmpdir(self)
        lock = os.path.join(d, "sweep.lock")
        open(lock, "w").close()
        self.assertEqual(T.lock_holder(lock), "?")                 # its writer may be between create and write
        old = time.time() - 600
        os.utime(lock, (old, old))
        self.assertIsNone(T.lock_holder(lock))

    def test_holder_seen_through_the_flock(self):
        d = tmpdir(self)
        lock = os.path.join(d, "sweep.lock")
        h = T.take_sweep_lock(lock, lambda held: "busy")
        self.assertEqual(T.lock_holder(lock), str(os.getpid()))
        h.release()
        self.assertIsNone(T.lock_holder(lock))

    def test_service_reads_the_same_holder(self):
        svc = type("Svc", (), {"state_dir": tmpdir(self)})()
        lock = os.path.join(svc.state_dir, "sweep.lock")
        h = T.take_sweep_lock(lock, lambda held: "busy")
        self.addCleanup(h.release)
        self.assertEqual(S.Service.sweep_lock_held(svc), str(os.getpid()))


class SweepTakesTheLockFirst(unittest.TestCase):
    """the sweep reads its snoozes only once it holds the lock: a Snooze made before then is read, one made after goes to
    the inbox the run takes in, none is written over"""
    def test_meta_is_read_under_the_lock(self):
        d = tmpdir(self)
        m = FakeModel(d)
        seen = []

        def fake(model, args):
            seen.append(T.sweep_lock_holder(model))
            T.load_meta(model)
            return 0
        with mock.patch.object(T, "_cmd_sweep", fake):
            T.cmd_sweep(m, type("A", (), {"apply": True, "probe": None})())
            T.cmd_sweep(m, type("A", (), {"apply": False, "probe": 3})())
        self.assertEqual(seen, [str(os.getpid())] * 2)
        self.assertIsNone(T.sweep_lock_holder(m))

    def test_a_dry_run_takes_no_lock(self):
        m = FakeModel(tmpdir(self))
        with mock.patch.object(T, "_cmd_sweep", lambda model, args: T.sweep_lock_holder(model)):
            self.assertIsNone(T.cmd_sweep(m, type("A", (), {"apply": False, "probe": None})()))

    def test_snooze_while_a_run_holds_it_is_taken_in_by_the_run(self):
        d = tmpdir(self)
        m = FakeModel(d)
        jpath = os.path.join(d, "journals", "actions-x.jsonl")
        T.sweep_snooze(m, "kr", "radarr", 12, None, "forever", "Movie", jpath)
        h = T.take_sweep_lock(T.state_path(m, "sweep.lock"), lambda held: "busy")
        running = T.load_meta(m)                                   # what the run keeps in memory
        msg = T.sweep_snooze(m, "kr", "radarr", 13, None, "7", "Other", jpath)
        self.assertIn("before its next search", msg)
        self.assertNotIn("kr:13:", T.load_meta(m))                 # not written behind the run's back
        with self.assertRaises(T.Abort):                           # the same refusals as with no run
            T.sweep_snooze(m, "kr", "radarr", 14, None, None, "Third", jpath)
        T.sweep_snooze(m, "kr", "radarr", 12, None, None, "Movie", jpath)
        T.sweep_snooze(m, "kr", "radarr", 12, None, "30", "Movie", jpath)      # in the order they were pressed
        self.assertEqual(T.take_sweep_inbox(m, running), 3)
        self.assertEqual(T.take_sweep_inbox(m, running), 0)
        self.assertEqual((running["kr:12:"]["manual"], running["kr:13:"]["manual"]), ("30", "7"))
        r = {"instance": "kr", "app": "radarr", "id": 13, "season": "", "lane": "x264"}
        self.assertEqual(T.owner_skips(running, r), "you skipped it")
        self.assertEqual(T.owner_skips(running, dict(r, id=99)), "")
        self.assertEqual(T.owner_skips(running, dict(r, id=99, allowed=["compact"])), "you ended its allow")
        h.release()
        meta = T.load_meta(m)
        self.assertEqual(meta["kr:13:"]["manual"], "7")
        self.assertGreater(meta["kr:12:"]["next"], 0)
        with open(jpath) as fh:
            phases = [json.loads(x)["phase"] for x in fh]
        self.assertEqual(phases, ["attempt", "ok"] * 4)             # the refused one wrote nothing

    def test_a_press_that_could_not_be_written_whole_leaves_nothing_behind(self):
        m = FakeModel(tmpdir(self))
        jpath = os.path.join(m.state_dir, "j.jsonl")
        h = T.take_sweep_lock(T.state_path(m, "sweep.lock"), lambda held: "busy")
        self.addCleanup(h.release)
        T.sweep_snooze(m, "kr", "radarr", 12, None, "7", "Movie", jpath)
        inbox = os.stat(T.state_path(m, "sweep-inbox.jsonl")).st_ino
        write, sync, left = os.write, os.fsync, [10]

        def full(fd, data):                                        # the inbox's disk takes 10 bytes, then no more
            if os.fstat(fd).st_ino != inbox:
                return write(fd, data)
            if not left:
                raise OSError(28, "No space left on device")
            return write(fd, bytes(data)[:left.pop()])

        def no_sync(fd):
            if os.fstat(fd).st_ino == inbox:
                raise OSError(28, "No space left on device")
            return sync(fd)
        with mock.patch.object(os, "write", full), mock.patch.object(os, "fsync", no_sync), self.assertRaises(T.Abort):
            T.sweep_snooze(m, "kr", "radarr", 13, None, "7", "Other", jpath)
        T.sweep_snooze(m, "kr", "radarr", 14, None, "7", "Third", jpath)
        meta = T.load_meta(m)
        self.assertEqual(T.take_sweep_inbox(m, meta), 2)
        self.assertEqual(sorted(k for k in meta if k.startswith("kr:")), ["kr:12:", "kr:14:"])

    def test_a_run_takes_in_what_was_pressed_before_it_was_stopped(self):
        m = FakeModel(tmpdir(self))

        def stopped(model, args):
            T.sweep_snooze(model, "kr", "radarr", 13, None, "7", "Other", os.path.join(m.state_dir, "j.jsonl"))
            raise SystemExit(143)
        with mock.patch.object(T, "_cmd_sweep", stopped), self.assertRaises(SystemExit):
            T.cmd_sweep(m, type("A", (), {"apply": True, "probe": None})())
        self.assertEqual(T.load_meta(m)["kr:13:"]["manual"], "7")

    def test_a_press_as_the_run_ends_is_not_left_in_the_inbox(self):
        """the run let go of the lock between the press finding it busy and its line being written"""
        m = FakeModel(tmpdir(self))
        h = T.take_sweep_lock(T.state_path(m, "sweep.lock"), lambda held: "busy")
        real = T._sweep_inbox

        def ends(model):
            h.release()
            return real(model)
        with mock.patch.object(T, "_sweep_inbox", ends):
            T.sweep_snooze(m, "kr", "radarr", 13, None, "7", "Other", os.path.join(m.state_dir, "j.jsonl"))
        self.assertEqual(T.load_meta(m)["kr:13:"]["manual"], "7")


class OwnerStateNeverEmpty(unittest.TestCase):
    """an unreadable snooze or Leaving Soon file stops what would use it; it is never taken as empty and written back"""
    def setUp(self):
        self.d = tmpdir(self)
        self.m = FakeModel(self.d)

    def test_unreadable_meta(self):
        p = T.state_path(self.m, "sweep-meta.json")
        with open(p, "w") as fh:
            fh.write('{"kr:1:": {"next": 99')                     # torn
        with self.assertRaises(T.Abort) as cm:
            T.load_meta(self.m)
        self.assertIn("can't be read", str(cm.exception))
        self.assertEqual(T.load_meta(self.m, lenient=True), {"_data_sha": "x"})    # a report still opens
        with self.assertRaises(T.Abort):
            T.sweep_snooze(self.m, "kr", "radarr", 1, None, "7", "M", os.path.join(self.d, "j.jsonl"))
        with open(p) as fh:
            self.assertEqual(fh.read(), '{"kr:1:": {"next": 99')     # untouched
        with open(p, "w") as fh:
            fh.write("[1, 2]")                                      # not an object
        with self.assertRaises(T.Abort):
            T.load_meta(self.m)

    def test_missing_is_a_fresh_start(self):
        self.assertEqual(T.load_meta(self.m), {"_data_sha": "x"})
        self.assertEqual(T.read_ls_state(self.m)["instances"], {})

    def test_unreadable_leaving_soon_state(self):
        p = T.state_path(self.m, T.LEAVING_SOON_STATE)
        with open(p, "w") as fh:
            fh.write("")                                            # zero-length after a power cut
        with self.assertRaises(T.Abort):
            T.read_ls_state(self.m)
        with self.assertRaises(T.Abort):
            T.write_ls_state(self.m, {"radarr": {"entries": {}, "held": {}}})
        self.assertEqual(os.path.getsize(p), 0)                     # nothing written over it
        self.assertEqual(T.read_ls_state(self.m, lenient=True)["instances"], {})

    def test_baseline_file_is_moved_aside(self):
        p = T.state_path(self.m, "groups-seen.json")
        with open(p, "w") as fh:
            fh.write("{bad")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T.read_json_aside(p), {})
        self.assertFalse(os.path.exists(p))
        self.assertTrue([f for f in os.listdir(self.d) if f.startswith("groups-seen.json.unreadable-")])


class LeavingSoonStopsOnUnreadableState(LS.Base):
    def test_run_and_keep_stop(self):
        self.run_ls(apply=True)
        p = os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)
        with open(p) as fh:
            good = fh.read()
        with open(p, "w") as fh:
            fh.write(good[:len(good) // 2])                         # torn
        n = len(self.plex.writes)
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 2)
        self.assertIn("can't be read", out)
        self.assertEqual(len(self.plex.writes), n)                  # nothing taken out of (or put in) the collection
        with self.assertRaises(T.Abort):
            T.ls_keep(self.model(), "radarr", 1, "tmdb:101", "Alpha",
                      os.path.join(self.cfg["state_dir"], "journals", "actions-x.jsonl"))
        with open(p) as fh:
            self.assertEqual(fh.read(), good[:len(good) // 2])
        self.no_arr_writes()

    def test_keep_journals_attempt_then_ok(self):
        self.run_ls(apply=True)
        jpath = os.path.join(self.cfg["state_dir"], "journals", "actions-x.jsonl")
        T.ls_keep(self.model(), "radarr", 1, "tmdb:101", "Alpha", jpath)
        with open(jpath) as fh:
            self.assertEqual([json.loads(x)["phase"] for x in fh], ["attempt", "ok"])

    def test_keep_journals_an_error_when_the_state_cant_be_saved(self):
        self.run_ls(apply=True)
        jpath = os.path.join(self.cfg["state_dir"], "journals", "actions-x.jsonl")
        with mock.patch.object(T, "write_json_atomic", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(T.Abort):
                T.ls_keep(self.model(), "radarr", 1, "tmdb:101", "Alpha", jpath)
        with open(jpath) as fh:
            self.assertEqual([json.loads(x)["phase"] for x in fh], ["attempt", "error"])

    def test_mark_unmonitored_waits_for_a_running_leaving_soon(self):
        self.run_ls(apply=True)
        with T._run_lock(os.path.join(self.cfg["state_dir"], "leaving-soon.lock")) as mine:
            self.assertTrue(mine)
            with mock.patch.object(T.time, "sleep"), mock.patch.object(T.time, "monotonic",
                                                                         side_effect=[0, 0, 1000, 1000]), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                T.ls_mark_unmonitored(self.model(), "radarr", [{"key": "tmdb:101"}])
        self.assertIn("was not recorded", out.getvalue())
        self.assertNotIn("unmonitored_at", self.state()["instances"]["radarr"]["entries"].get("tmdb:101") or {})


class FullDisk(C.ServiceBase):
    """a full or read-only state disk is a problem on the page, not the end of the service"""
    def tearDown(self):
        S.STATE_WRITE_ERRORS.clear()
        super().tearDown()

    def test_log_and_save_failures_are_recorded_not_raised(self):
        svc = self.service(jobs={})
        tmp = self.tmp

        class OnlyMine(dict):
            """a server thread left from an earlier test must not write into what this test reads"""
            def __setitem__(self, path, why):
                if str(path).startswith(tmp):
                    super().__setitem__(path, why)
        mine = mock.patch.object(S, "STATE_WRITE_ERRORS", OnlyMine())
        mine.start()
        self.addCleanup(mine.stop)
        real_open = open

        def full(path, mode="r", *a, **k):
            if any(c in mode for c in "wax") and str(path).startswith(self.tmp):
                raise OSError(28, "No space left on device", path)
            return real_open(path, mode, *a, **k)
        with mock.patch("builtins.open", full):
            svc.log("drift").write("x\n")
            svc.save()
            svc.tick()                                            # no exception
        self.assertIn("state not writable", svc.problems)
        self.assertTrue(any("No space left" in v for v in S.STATE_WRITE_ERRORS.values()), S.STATE_WRITE_ERRORS)
        S.STATE_WRITE_ERRORS.clear()
        svc.log("drift").write("y\n")
        svc.tick()
        self.assertNotIn("state not writable", svc.problems)

    def test_a_file_written_rarely_stops_counting_once_the_disk_is_fine(self):
        """1.1.3 (U8-03): after a full disk was fixed, "can't save its own state" stayed until a restart (the recent
        fixes' save never said it worked again) or until that file's next write, days later"""
        svc = self.service(jobs={})
        svc.tick()
        S.STATE_WRITE_ERRORS.clear()
        real_open = open

        def full(path, mode="r", *a, **k):
            if any(c in mode for c in "wax+") and str(path).startswith(self.tmp):
                raise OSError(28, "No space left on device", path)
            return real_open(path, mode, *a, **k)
        with mock.patch("builtins.open", full):
            svc._recheck_save()
            svc.log("import-check").write("x\n")
            svc.request_stop()
            svc.tick()
            self.clock.advance(minutes=2)
            svc.tick()                                        # tried, and still full
            self.assertIn("state not writable", svc.problems)
            self.assertGreaterEqual(len(S.STATE_WRITE_ERRORS), 3)
            self.assertIn("full or read-only", S.disk_full_words(ValueError("x")))
        svc._recheck_save()                                   # a good save says so itself
        self.assertNotIn(svc.recheck_path, S.STATE_WRITE_ERRORS)
        self.clock.advance(minutes=2)
        svc.tick()                                            # the log and the stop file: nothing writes them again
        self.assertEqual(S.STATE_WRITE_ERRORS, {})
        self.assertNotIn("state not writable", svc.problems)
        self.assertFalse(os.path.exists(svc.stop_file), "the check never makes the file itself")
        self.assertEqual([f for d, _s, fs in os.walk(self.tmp) for f in fs if f == S.STATE_PROBE_NAME], [])

    def test_a_file_only_its_own_permissions_block_stays(self):
        p = os.path.join(self.tmp, "ro.json")
        with open(p, "w") as fh:
            fh.write("{}")
        os.chmod(p, 0o400)
        self.assertEqual(S.can_save_again(p), os.geteuid() == 0)      # root writes anything
        os.chmod(p, 0o600)
        self.assertTrue(S.can_save_again(p))
        self.assertEqual(_testenv.read(p), "{}")
        self.assertFalse(S.can_save_again(os.path.join(self.tmp, "gone", "x.log")))

    def test_an_old_failed_save_is_not_blamed_for_another_failure(self):
        S.note_write("/config/state/x.json", OSError(28, "No space left on device"))
        self.assertIn("full or read-only", S.disk_full_words(ValueError("x")))
        S.STATE_WRITE_AT["/config/state/x.json"] -= S.STATE_WRITE_RECENT + 1
        self.assertEqual(S.disk_full_words(ValueError("x")), "")

    def test_recover_after_error_reschedules(self):
        svc = self.service(jobs={"drift": {"every_hours": 2}})
        svc.running, svc.next["drift"] = "drift", None
        svc.recover_after_error()
        self.assertIsNone(svc.running)
        self.assertEqual(svc.next["drift"], self.clock() + datetime.timedelta(hours=2))

    def test_main_loop_survives_a_raising_tick(self):
        src = _testenv.service_source()
        i = src.index("    while svc.shutdown_at is None and not svc.signaled and not svc.restart_wanted:")
        self.assertIn("except Exception as e:", src[i:i + 400])


class CatchUp(unittest.TestCase):
    def test_at_job_missed_while_down_runs_once(self):
        now = datetime.datetime(2026, 12, 6, 9, 0)
        last = now - datetime.timedelta(days=2)
        self.assertEqual(S.next_run({"at": "03:30"}, now, last, catch_up=True), now)
        self.assertEqual(S.next_run({"at": "03:30"}, now, last), datetime.datetime(2026, 12, 7, 3, 30))
        ran = datetime.datetime(2026, 12, 6, 3, 31)
        self.assertEqual(S.next_run({"at": "03:30"}, now, ran, catch_up=True), datetime.datetime(2026, 12, 7, 3, 30))
        self.assertEqual(S.next_run({"at": "03:30"}, now, None, catch_up=True),
                         datetime.datetime(2026, 12, 7, 3, 30))            # never ran: no catch-up at first start
        sun = {"at": "06:45", "weekday": "sun"}
        now = datetime.datetime(2026, 12, 6, 9, 0)                        # a Sunday
        self.assertEqual(S.next_run(sun, now, now - datetime.timedelta(days=8), catch_up=True), now)
        self.assertEqual(S.next_run(sun, now, now - datetime.timedelta(hours=2), catch_up=True),
                         datetime.datetime(2026, 12, 13, 6, 45))

    def test_a_job_that_never_ran_counts_from_the_first_start(self):
        """1.2.10 (C12-1): a server off every Sunday morning never ran the weekly checks"""
        sun = {"at": "06:45", "weekday": "sun"}
        now = datetime.datetime(2026, 12, 6, 9, 0)                        # a Sunday
        week = datetime.timedelta(days=8)
        self.assertEqual(S.next_run(sun, now, None, True, now - week), now)
        self.assertEqual(S.next_run(sun, now, None, True, now), datetime.datetime(2026, 12, 13, 6, 45))
        self.assertEqual(S.next_run({"cron": "45 6 * * 0"}, now, None, True, now - week), now)      # 1.3.0: a cron line too
        self.assertEqual(S.next_run({"cron": "45 6 * * 0"}, now, None, True, now), datetime.datetime(2026, 12, 13, 6, 45))
        self.assertEqual(S.next_run({"every_hours": 6}, now, None, True, now), now)      # never ran: now, as before

    def test_a_cron_line_missed_while_down_runs_once(self):
        """1.3.0 (C12-3): as an "at" time does"""
        four, now = {"cron": "0 4 * * *"}, datetime.datetime(2027, 1, 5, 5, 0)
        old, nxt = datetime.datetime(2027, 1, 1, 4, 0, 9), datetime.datetime(2027, 1, 6, 4, 0)
        self.assertEqual(S.next_run(four, now, old, True), now)
        self.assertEqual(S.next_run(four, now, old), nxt)                 # not at the start: it keeps its times
        self.assertEqual(S.next_run(four, now, datetime.datetime(2027, 1, 5, 4, 0, 9), True), nxt)
        self.assertEqual(S.next_run(four, now, None, True), nxt)
        self.assertIsNone(S.next_run({"cron": "0 4 * *"}, now, old, True))

    def test_the_last_due_time_of_a_cron_line(self):
        """the quicker way back finds what a look at every minute finds"""
        def slow(f, at, days):
            t = at.replace(second=0, microsecond=0)
            for _ in range(days * 1440):
                if T._cron_match(f, t):
                    return t
                t -= datetime.timedelta(minutes=1)
        at = datetime.datetime(2027, 3, 2, 1, 7, 30)
        for line in ("0 4 * * *", "*/15 * * * *", "30 1,13 * * 1-5", "5 0 1 * *", "0 0 31 * *", "10 3 1 * 0", "59 23 28 2 *",
                     "7 1 * * *", "8 1 * * *", "0 5 */2 * 3"):
            f = T.cron_fields(line)
            for days in (1, 8, 32):
                self.assertEqual(T.cron_prev(f, at, days), slow(f, at, days), (line, days))

    def test_a_cron_line_can_be_overdue(self):
        """on work days at 4: Friday's run is the last one until Monday; a missed Monday shows on Tuesday"""
        def late(last, now):
            before = S.iso(S.cron_missed_before("0 4 * * 1-5", now))
            return S.job_overdue("audit", {"enabled": True, "last": S.iso(last), "every_h": None, "due_before": before}, now)
        d = datetime.datetime
        fri = d(2027, 1, 8, 4, 0, 5)
        self.assertFalse(late(fri, d(2027, 1, 10, 23, 0)))
        self.assertFalse(late(fri, d(2027, 1, 11, 12, 0)))
        self.assertTrue(late(fri, d(2027, 1, 12, 12, 0)))
        self.assertFalse(S.job_overdue("audit", {"enabled": True, "last": None, "due_before": S.iso(fri)}, fri))

    def test_writers_never_catch_up(self):
        for n in ("queue-clean", "leaving-soon", "plex-addedat", "repair-imports", "detect-deletions", "backup", "posters"):
            self.assertNotIn(n, S.CATCH_UP_JOBS)
        self.assertFalse(S.CATCH_UP_JOBS & set(S.CONFIG_HELD_WRITERS))
        self.assertLessEqual(S.CATCH_UP_JOBS, set(S.RUN_NOW))
        for n in S.CATCH_UP_JOBS:                # a job recheck_ok_job refuses is listed, and never caught up
            self.assertTrue(S.recheck_ok_job(n), n)

    def test_last_run_in_the_future_counts_as_now(self):
        now = datetime.datetime(2026, 12, 6, 12, 0)
        self.assertEqual(S.next_run({"every_hours": 0.5}, now, datetime.datetime(2027, 6, 1, 12, 0)),
                         now + datetime.timedelta(minutes=30))


class WeeklyCatchUp(C.ServiceBase):
    """1.2.10 (C12-1): the weekly reports missed during a stop run after the start, a minute apart, once"""
    JOBS = {"scorecard": {"at": "06:30", "weekday": "sun"}, "group-audit": {"at": "06:15", "weekday": "sun"},
            "detect-deletions": {"enabled": True, "at": "07:00", "weekday": "sun"},
            "backup": {"enabled": True, "at": "03:05", "weekday": "sun"}}
    WEEKLY = {"scorecard", "group-audit"}

    def due(self, svc):
        return {n: t for n, t in svc.recheck_due.items() if n in self.JOBS}

    def test_missed_ones_once_and_a_minute_apart(self):
        self.clock.t = datetime.datetime(2026, 12, 4, 12, 0)                    # a Friday: the first start
        svc = self.service(jobs=self.JOBS)
        self.assertEqual(self.due(svc), {})
        svc.save()
        self.clock.t = datetime.datetime(2026, 12, 7, 9, 0)                     # down over Sunday, never ran
        svc = self.service(jobs=self.JOBS)
        got = self.due(svc)
        self.assertEqual(set(got), self.WEEKLY)
        a, b = sorted(got.values())
        self.assertGreater(a, self.clock())
        self.assertEqual((b - a).total_seconds(), S.UPDATE_STAGGER)
        self.assertEqual(svc.next["scorecard"], datetime.datetime(2026, 12, 13, 6, 30))      # its own time stays
        self.clock.advance(minutes=5)
        for n in self.WEEKLY:
            svc.jobs[n]["last"] = S.iso(self.clock())
        svc.save()
        self.clock.advance(hours=1)
        self.assertEqual(self.due(self.service(jobs=self.JOBS)), {})            # it ran: not again


class InterruptedUndo(unittest.TestCase):
    """a move cut off between its attempt and ok lines still gets its Undo when the file did move"""
    def test_journal_rows_interrupted(self):
        d = tmpdir(self)
        j = T.Journal(os.path.join(d, "actions-20261208.jsonl"))
        a, b = {"batch": "q-1", "src": "/a", "dst": "/qa"}, {"batch": "q-1", "src": "/b", "dst": "/qb"}
        j.write("quarantine", "MOVE", "rename", None, phase="attempt", quarantine=a)
        j.write("quarantine", "MOVE", "rename", None, phase="ok", quarantine=a)
        j.write("quarantine", "MOVE", "rename", None, phase="attempt", quarantine=b)
        self.assertEqual([q for _, q in T.journal_rows(d, "quarantine")], [a])
        rows = T.journal_rows(d, "quarantine", interrupted=True)
        self.assertEqual([(e["phase"], q) for e, q in rows], [("ok", a), ("attempt", b)])

    def test_quarantine_moved(self):
        d = tmpdir(self)
        src, dst = os.path.join(d, "a.mkv"), os.path.join(d, "q", "a.mkv")
        os.makedirs(os.path.dirname(dst))
        open(dst, "w").close()
        self.assertTrue(T.quarantine_moved({"src": src, "dst": dst}))
        open(src, "w").close()
        self.assertFalse(T.quarantine_moved({"src": src, "dst": dst}))


class AtomicWrites(unittest.TestCase):
    def test_failed_write_keeps_the_old_file_and_no_temp(self):
        d = tmpdir(self)
        p = os.path.join(d, "x.json")
        T.write_json_atomic(p, {"a": 1})
        with self.assertRaises(TypeError):
            T.write_json_atomic(p, {"a": object()})
        with open(p) as fh:
            self.assertEqual(json.load(fh), {"a": 1})
        self.assertEqual(os.listdir(d), ["x.json"])
        with mock.patch.object(T.os, "fsync", side_effect=OSError(5, "EIO")):
            with self.assertRaises(OSError):
                T.write_text_atomic(p, "{}")
        self.assertEqual(os.listdir(d), ["x.json"])

    def test_reports_go_through_the_atomic_writer(self):
        src = _testenv.arrtool_source()
        for name in ('"mismatches.json"', '"groups-report.json"', '"rename-plan.json"', '"sweep-targets.csv"',
                     '"applied.json"'):
            at = [m.start() for m in re.finditer(re.escape(name), src)]
            self.assertTrue(at, name)
            for i in at:                            # every place that names it: open() may only read there (1.2.11)
                line = src[src.rindex("\n", 0, i) + 1:src.index("\n", i)]
                if "open(" in line:
                    self.assertNotRegex(line.split(name, 1)[1], r"""["'][rbt+]*[wax+][rbt+]*["']""", name)


class QueueCleanLock(unittest.TestCase):
    def test_second_run_is_refused(self):
        m = FakeModel(tmpdir(self))
        with T._run_lock(T.state_path(m, "queue-clean.lock")) as mine:
            self.assertTrue(mine)
            with mock.patch.object(T, "_cmd_queue_clean", lambda *a: self.fail("ran beside another run")):
                with self.assertRaises(T.Abort) as cm:
                    T.cmd_queue_clean(m, None)
        self.assertIn("running now", str(cm.exception))
        with mock.patch.object(T, "_cmd_queue_clean", lambda *a: 0):
            self.assertEqual(T.cmd_queue_clean(m, None), 0)


class OneServicePerStateDir(C.ServiceBase):
    def test_service_lock(self):
        d = tmpdir(self)
        a = S.take_service_lock(d)
        self.assertTrue(a)
        self.assertIsNone(S.take_service_lock(d))
        a.close()
        b = S.take_service_lock(d)
        self.assertTrue(b)
        b.close()

    def test_a_disk_without_file_locks_is_said_as_that_and_nothing_starts(self):
        import fcntl
        d = tmpdir(self)
        cfg = os.path.join(d, "instances.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump({"state_dir": d, "instances": {}}, fh)
        for err, words in ((errno.ENOLCK, "can't be locked"), (errno.EOPNOTSUPP, "can't be locked"),
                           (errno.EAGAIN, "another Optimizearr service"), (errno.EACCES, "another Optimizearr service")):
            with self.subTest(err=errno.errorcode[err]):
                out = io.StringIO()
                with mock.patch.object(fcntl, "flock", side_effect=OSError(err, os.strerror(err))), \
                        mock.patch.object(S.signal, "signal"), mock.patch.object(S, "hold_stop_signals"), \
                        mock.patch.object(S, "Service", lambda *a, **k: self.fail("started without the lock")), \
                        contextlib.redirect_stderr(out):
                    self.assertEqual(S.main(["--config", cfg]), 2)
                self.assertIn(words, out.getvalue())
                self.assertEqual("local disk" in out.getvalue(), words == "can't be locked")

    def test_a_stop_from_the_page_outlasts_a_restart(self):
        svc = self.service(jobs={"sweep": {"enabled": True}})
        svc.request_stop(by_user=True)
        svc2 = S.Service(self.cpath, runner=C.FakeRunner(), clock=self.clock, notifier=lambda *a: None)
        self.assertTrue(svc2.sweep["user_stopped"])
        svc2._sweep_maybe_start(self.clock())
        self.assertEqual(svc2.sweep["state"], "stopped")
        self.assertEqual(svc2.runner.spawned, [])

    def test_retention_keeps_journals_for_undo(self):
        with self.assertRaises(ValueError):
            S.service_config({"service": {"retention": {"journals_days": 7}}})
        self.assertEqual(S.service_config({"service": {"retention": {"journals_days": 30}}})["retention"]
                         ["journals_days"], 30)


class BackupCachesUnderThreads(unittest.TestCase):
    """code review round 2, items 1 and 8: the backup summary/detail caches are shared by request threads (their own
    lock, a value read once, eviction with pop), and apply_backup_name replaces apply_result instead of adding a key"""

    def backups(self, d, n):
        out = []
        for i in range(n):
            name = f"pre-apply-20261212-1000{i:02d}"
            p = os.path.join(d, name)
            os.makedirs(p, exist_ok=True)
            with open(os.path.join(p, "apply.log"), "w") as fh:
                fh.write(f"--- applying radarr ({i + 1} changes)\n")
            out.append({"name": name, "label": "pre-apply", "path": p})
        return out

    def test_many_threads_never_fail_and_each_gets_its_own_value(self):
        import threading
        d = tmpdir(self)
        bs = self.backups(d, 6)
        svc = types.SimpleNamespace()
        errors, stop = [], time.monotonic() + 1.5
        old = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        self.addCleanup(sys.setswitchinterval, old)

        def writer():                     # an Apply growing one backup's log: its key changes on every stat
            n = 0
            while time.monotonic() < stop:
                n += 1
                with open(os.path.join(bs[0]["path"], "apply.log"), "a") as fh:
                    fh.write("x\n")
                if n % 5 == 0:
                    time.sleep(0)

        def reader(k):
            try:
                while time.monotonic() < stop:
                    mine = [dict(x) for x in (bs[k % 6:] + bs[:k % 6])][: 3 + k % 4]
                    S.Service.with_backup_summaries(svc, mine)
                    for x in mine:
                        if "summary" not in x:
                            errors.append(("no summary", x["name"]))
            except Exception as e:        # a RuntimeError or KeyError from the cache is the bug
                errors.append(repr(e))
        ts = [threading.Thread(target=writer)] + [threading.Thread(target=reader, args=(k,)) for k in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(10)
        self.assertEqual(errors[:3], [])
        self.assertIsInstance(svc._backup_cache_lock, type(threading.Lock()))

    def test_a_value_evicted_meanwhile_is_still_this_calls_own(self):
        d = tmpdir(self)
        bs = self.backups(d, 2)
        svc = types.SimpleNamespace()

        def build(x):                     # another request evicts every key while this one reads the disk
            S.backup_cached(svc, "_c", [dict(bs[1])], "summary", lambda y: "other")
            return "mine"
        got = S.backup_cached(svc, "_c", [dict(bs[0])], "summary", build)
        self.assertEqual(got[0]["summary"], "mine")
        self.assertEqual(len(svc._c), 1)

    def test_the_caches_never_take_the_services_lock(self):
        src = _testenv.getsource(S.backup_cached)
        self.assertNotIn(".lock", src.replace("_backup_cache_lock", ""))
        self.assertIn("cache.pop(k, None)", src)
        self.assertNotIn("del cache[", src)

    def test_apply_backup_name_replaces_the_result_under_the_lock(self):
        d = tmpdir(self)
        self.backups(d, 1)
        ap = {"at": "2026-12-12T10:00:00", "rc": 0}
        lock = mock.MagicMock()
        svc = types.SimpleNamespace(apply_result=ap, lock=lock)
        svc.backups = lambda: [{"name": "pre-apply-20261212-100000", "label": "pre-apply",
                                "ts": "20261212-100000"}]
        self.assertEqual(S.Service.apply_backup_name(svc), "pre-apply-20261212-100000")
        self.assertNotIn("backup", ap)                       # the old dict, which save() may be walking, unchanged
        self.assertIsNot(svc.apply_result, ap)
        self.assertEqual(svc.apply_result, dict(ap, backup="pre-apply-20261212-100000"))
        lock.__enter__.assert_called()


if __name__ == "__main__":
    unittest.main()
