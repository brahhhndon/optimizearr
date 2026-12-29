"""Group 7 gates: mover-pause (stop seeding torrents on the cache before the Unraid mover, start exactly those after:
the stop/start shapes, cron, the schedule, the cap, off by default, the failed-start alert, Resume them…) and Delete
the file + "also blocklist the release" (POST /history/failed/<id>: torrent grabs only, never Usenet, refusals,
the exact gate, the confirm's tick box). Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, io, json, os, shutil, sys, tempfile, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_changes as CH  # noqa: E402

H1, H2, H3, H4 = QW.H1, QW.H2, QW.H3, QW.H4
DT = datetime.datetime


class FakeQb(QW.FakeQbHttp):
    """qBittorrent with torrents/info and a WebAPI version; stop/start change the torrents' state"""

    def __init__(self, torrents, webapi="2.11.2", **kw):
        super().__init__(**kw)
        self.torrents, self.webapi = {t["hash"]: t for t in torrents}, webapi

    def __call__(self, req):
        u = urllib.parse.urlsplit(req.full_url)
        path = u.path.split("/api/v2/", 1)[1]
        if path == "app/webapiVersion":
            return DL.FakeResp(self.webapi.encode())
        if path == "torrents/info":
            return DL.FakeResp(list(self.torrents.values()))
        r = super().__call__(req)
        if req.get_method() == "POST" and not self.fail_write:
            hs = dict(urllib.parse.parse_qsl(req.data.decode())).get("hashes", "").split("|")
            for h in hs:
                if h in self.torrents and path in ("torrents/stop", "torrents/pause"):
                    self.torrents[h]["state"] = "stoppedUP" if path == "torrents/stop" else "pausedUP"
                elif h in self.torrents and path in ("torrents/start", "torrents/resume"):
                    self.torrents[h]["state"] = "stalledUP"
        return r


class Model:
    def __init__(self, c, state_dir):
        self.c, self.state_dir = c, state_dir


SCHED = (T.cron_fields("0 3 * * *"), "0 3 * * *", "")


class Shapes(unittest.TestCase):
    def test_stop_and_start_only_hashes_and_only_for_mover_pause(self):
        for p in ("torrents/stop", "torrents/start", "torrents/pause", "torrents/resume"):
            self.assertFalse(T.qbit_write_refusal(p, {"hashes": H1}, 20))
            self.assertTrue(T.qbit_write_refusal(p, {"hashes": H1, "deleteFiles": "true"}, 20))
            self.assertTrue(T.qbit_write_refusal(p, {"hashes": "all"}, 20))
            self.assertTrue(T.qbit_write_refusal(p, {"hash": H1}, 20))
        fake = FakeQb([])
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        w = T.QbitWriter(QW.qb_client(fake), T._ActJournal(os.path.join(tmp, "j.jsonl"), "x"), 20)
        with self.assertRaises(PermissionError):                  # the page's writers can't stop or start
            w.write("torrents/stop", {"hashes": H1}, {})
        self.assertEqual(fake.posts, [])
        T.QbitWriter(QW.qb_client(fake), T._ActJournal(os.path.join(tmp, "j.jsonl"), "x"), 20,
                     pause_ok=True).write("torrents/stop", {"hashes": H1}, {})
        self.assertEqual([p[0] for p in fake.posts], ["torrents/stop"])

    def test_version_picks_the_endpoint(self):
        self.assertEqual(T.qb_pause_paths("2.11.2"), ("torrents/stop", "torrents/start"))
        self.assertEqual(T.qb_pause_paths("2.9.3"), ("torrents/pause", "torrents/resume"))
        self.assertIsNone(T.qb_pause_paths("<html>"))


class Cron(unittest.TestCase):
    def test_parse_and_next(self):
        f = T.cron_fields("40 3 * * *")
        self.assertEqual(T.cron_next(f, DT(2026, 12, 9, 3, 0)), DT(2026, 12, 9, 3, 40))
        self.assertEqual(T.cron_next(f, DT(2026, 12, 9, 3, 40)), DT(2026, 12, 10, 3, 40))
        self.assertEqual(T.cron_prev(f, DT(2026, 12, 9, 3, 50)), DT(2026, 12, 9, 3, 40))
        f = T.cron_fields("0 */6 * * 1-5")
        self.assertEqual(T.cron_next(f, DT(2026, 12, 12, 1, 0)), DT(2026, 12, 14, 0, 0))   # Sat -> Mon
        for bad in ("", "* * * *", "61 * * * *", "@daily", "0 3 * * MON", "1-0 * * * *", "*/0 * * * *", None):
            self.assertIsNone(T.cron_fields(bad), bad)

    def test_config_errors(self):
        e = T.qbit_writes_conf_errors({"qbit": {"url": "http://q"}, "qbit_writes": {"mover_pause": {
            "enabled": "yes", "schedule": "nope", "lead_minutes": 0, "cache_map": {"rel": "/x"}, "bogus": 1}}})
        txt = " ".join(e)
        for w in ("bogus", "enabled", "schedule", "lead_minutes", "cache_map"):
            self.assertIn(w, txt)
        self.assertEqual(T.qbit_writes_conf_errors({"qbit": {"url": "http://q"}, "qbit_writes": {"mover_pause": {
            "enabled": True, "schedule": "0 3 * * *", "cache_map": {"/data": "/mnt/cache/data"}}}}), [])

    def test_off_by_default(self):
        self.assertFalse(T.mover_pause_conf({})["enabled"])
        self.assertFalse(T.mover_pause_conf({"qbit_writes": {"mover_pause": {"enabled": True}}})["enabled"])
        self.assertFalse(S.DEFAULTS["jobs"]["mover-pause"]["enabled"])
        for lst in (S.RUN_NOW, S.WEBHOOK_JOBS):
            self.assertNotIn("mover-pause", lst)
        self.assertIn("mover-pause", S.TURN_ON_NEVER)


class Schedule(unittest.TestCase):
    def test_reads_unraid_share_cfg(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "share.cfg")
        with open(p, "w") as fh:
            fh.write('shareCacheEnabled="yes"\nshareMoverSchedule="40 3 * * *"\n')
        m = Model({"connection": {"method": "local", "share_cfg": p}}, tmp)
        f, text, why = T.mover_schedule(m, T.mover_pause_conf({}))
        self.assertEqual((text, why), ("40 3 * * *", ""))
        m.c["connection"] = {"method": "static"}
        self.assertIsNone(T.mover_schedule(m, T.mover_pause_conf({}))[0])            # can't read: nothing
        self.assertEqual(T.mover_schedule(m, {"schedule": "5 4 * * *"})[1], "5 4 * * *")
        with mock.patch.object(T, "ssh_run", lambda model, cmd: None):
            m.c["connection"] = {"method": "ssh-discovery"}
            self.assertIsNone(T.mover_schedule(m, T.mover_pause_conf({}))[0])

    def test_cache_map(self):
        cm = {"/data/torrents": "/mnt/cache/t", "/data": "/mnt/cache/d"}
        self.assertEqual(T.mover_cache_path("/data/torrents/A b", cm), "/mnt/cache/t/A b")
        self.assertEqual(T.mover_cache_path("/data/x", cm), "/mnt/cache/d/x")
        self.assertIsNone(T.mover_cache_path("/datax/y", cm))
        self.assertIsNone(T.mover_cache_path("/other/y", cm))


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.c = {"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True, "mover_pause": {
            "enabled": True, "cache_map": {"/data/torrents": "/mnt/cache/t"}, "max_per_run": 2}}}
        self.m = Model(self.c, self.tmp)
        self.fake = FakeQb([QW.tor(H1), QW.tor(H2, state="uploading"), QW.tor(H3, state="forcedUP"),
                            QW.tor(H4, state="downloading", progress=0.5)])

    def run_(self, when, mover="idle", apply=True, on=None, fake=None, rc_on=False):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            rc = T.mover_pause_run(self.m, apply, qb=QW.qb_client(fake or self.fake), when=when, sched=SCHED,
                                   mover=(mover, ""), on_cache=on or (lambda ps: set(ps)),
                                   remove_completed=lambda m: rc_on)
        return rc, out.getvalue()

    def state(self):
        with open(os.path.join(self.tmp, T.MOVER_PAUSE_STATE)) as fh:
            return json.load(fh)

    def test_a_mover_start_without_a_look_is_said(self):
        """1.3.0 (F19-5): with 5 minutes of lead, a run at 02:50 and one at 03:05 both miss the start at 03:00"""
        self.c["qbit_writes"]["mover_pause"]["lead_minutes"] = 5
        self.run_(DT(2026, 12, 9, 2, 50))
        rc, out = self.run_(DT(2026, 12, 9, 3, 5))
        self.assertIn("the mover's start at Wed 03:00 passed without a look, so nothing was stopped for it: the run before it "
                      "was at 02:50", out)
        self.assertEqual((rc, self.fake.posts), (0, []))
        self.assertNotIn("without a look", self.run_(DT(2026, 12, 9, 3, 20))[1])       # said once
        self.run_(DT(2026, 12, 10, 2, 56))                                             # a look inside the lead time
        self.assertNotIn("without a look", self.run_(DT(2026, 12, 10, 3, 11))[1])

    def test_stops_seeding_on_cache_then_starts_them_after(self):
        rc, out = self.run_(DT(2026, 12, 9, 1, 0))                    # far from 03:00: nothing
        self.assertEqual(self.fake.posts, [])
        rc, out = self.run_(DT(2026, 12, 9, 2, 50))                   # in the lead time
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.fake.posts[0][0], "torrents/stop")
        self.assertEqual(sorted(self.fake.posts[0][1]["hashes"].split("|")), [H1, H2])   # never forced/downloading
        self.assertEqual(sorted(self.state()["paused"]), [H1, H2])
        self.run_(DT(2026, 12, 9, 2, 55))                             # same window: not again
        self.assertEqual(len(self.fake.posts), 1)
        self.run_(DT(2026, 12, 9, 3, 10), mover="running")            # the mover runs: hold
        self.assertEqual(len(self.fake.posts), 1)
        self.fake.torrents[H2]["state"] = "stalledUP"                 # someone started H2 by hand: dropped
        rc, out = self.run_(DT(2026, 12, 9, 3, 30))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.fake.posts[-1][0], "torrents/start")
        self.assertEqual(self.fake.posts[-1][1]["hashes"], H1)        # only what it stopped and is still stopped
        self.assertEqual(self.state()["paused"], {})
        j = _testenv.read(os.path.join(self.tmp, "journals", os.listdir(os.path.join(self.tmp, "journals"))[0]))
        self.assertNotIn(QW.PW, j)
        self.assertIn('"attempt"', j)

    def test_the_client_is_asked_only_when_there_is_something_to_do(self):
        asked = []
        real = T.mover_pause_qbit
        with mock.patch.object(T, "mover_pause_qbit", lambda *a, **k: asked.append(1) or real(*a, **k)):
            def look(*a, **k):
                asked.clear()
                rc, out = self.run_(*a, **k)
                self.assertEqual(rc, 0, out)
                return len(asked)
            self.assertEqual([look(DT(2026, 12, 9, h, 0)) for h in range(4, 24)], [0] * 20)      # all day: not once
            self.assertEqual(look(DT(2026, 12, 9, 12, 0), apply=False), 1)      # a dry run by hand still looks
            self.assertEqual(look(DT(2026, 12, 10, 2, 50), mover="running"), 0)
            self.assertEqual(look(DT(2026, 12, 10, 2, 50)), 1)                  # near the mover's start
            self.assertEqual(sorted(self.state()["paused"]), [H1, H2])
            self.assertEqual(look(DT(2026, 12, 10, 9, 0)), 1)                   # it holds some, whatever the hour
            self.assertEqual(self.state()["paused"], {})

    def test_cap_and_cache_and_usenet(self):
        self.c["qbit_writes"]["mover_pause"]["max_per_run"] = 1
        self.run_(DT(2026, 12, 9, 2, 50), on=lambda ps: {p for p in ps if "T aaaa" in p})
        self.assertEqual(self.fake.posts[0][1]["hashes"], H1)
        self.assertEqual(list(self.state()["paused"]), [H1])
        fake = FakeQb([QW.tor(H1, content_path="/data/torrents/usenet/x")])
        self.m.c["qbit_writes"]["mover_pause"]["cache_map"] = {"/data/torrents": "/mnt/cache/t"}
        shutil.rmtree(self.tmp)
        os.makedirs(self.tmp)
        self.run_(DT(2026, 12, 9, 2, 50), fake=fake)
        self.assertEqual(fake.posts, [])
        # the cache can't be told: nothing
        fake2 = FakeQb([QW.tor(H2)])
        self.run_(DT(2026, 12, 10, 2, 50), fake=fake2, on=lambda ps: None)
        self.assertEqual(fake2.posts, [])

    def test_nothing_when_off_unknown_mover_or_old_qbit(self):
        self.run_(DT(2026, 12, 9, 2, 50), mover="unknown")
        self.run_(DT(2026, 12, 9, 2, 50), mover="running")
        self.assertEqual(self.fake.posts, [])
        self.c["qbit_writes"]["mover_pause"]["enabled"] = False
        self.run_(DT(2026, 12, 9, 2, 50))
        self.assertEqual(self.fake.posts, [])
        rc, out = self.run_(DT(2026, 12, 9, 2, 50), apply=False)      # the dry run says it, sends nothing
        self.assertIn("would stop 2 seeding torrents", out)
        self.assertEqual(self.fake.posts, [])
        self.c["qbit_writes"]["mover_pause"]["enabled"] = True
        old = FakeQb([QW.tor(H1)], webapi="2.9.3")
        self.run_(DT(2026, 12, 9, 2, 50), fake=old)
        self.assertEqual(old.posts[0][0], "torrents/pause")

    def test_failed_start_is_an_alert_and_kept(self):
        self.run_(DT(2026, 12, 9, 2, 50))
        bad = FakeQb(list(self.fake.torrents.values()), fail_write=500)
        rc, out = self.run_(DT(2026, 12, 9, 3, 30), fake=bad)
        self.assertEqual(rc, 1)
        self.assertIn("MOVER PAUSE RESUME FAILED", out)
        self.assertEqual(sorted(self.state()["paused"]), [H1, H2])
        # qbit_writes turned off: held, said, never sent
        self.c["qbit_writes"]["enabled"] = False
        rc, out = self.run_(DT(2026, 12, 9, 3, 40))
        self.assertEqual(rc, 1)
        self.assertIn("MOVER PAUSE RESUME HELD", out)
        self.assertEqual(sorted(self.state()["paused"]), [H1, H2])

    def test_overdue_starts_whatever_the_mover_says(self):
        self.run_(DT(2026, 12, 9, 2, 50))
        n = len(self.fake.posts)
        self.run_(DT(2026, 12, 9, 6, 0), mover="unknown")
        self.assertEqual(len(self.fake.posts), n)
        self.run_(DT(2026, 12, 9, 11, 0), mover="running")            # past max_pause_hours (8)
        self.assertEqual(self.fake.posts[-1][0], "torrents/start")

    def test_seed_goal_met_left_seeding_unless_remove_completed_is_off(self):
        prefs = {"max_ratio_enabled": True, "max_ratio": 2.0, "max_seeding_time_enabled": False}
        fake = FakeQb([QW.tor(H1, ratio=2.5), QW.tor(H2, ratio=1.0)], prefs=prefs)
        for rc_on in (True, None):                                    # on, or can't be told: H1 stays seeding
            shutil.rmtree(self.tmp)
            os.makedirs(self.tmp)
            fake.posts.clear()
            rc, out = self.run_(DT(2026, 12, 9, 2, 50), fake=fake, rc_on=rc_on)
            self.assertEqual(fake.posts[0][1]["hashes"], H2, out)
            self.assertIn("1 torrent left seeding: past its seed goal", out)
            self.assertIn("Remove Completed on" if rc_on else "can't be read on every app", out)
            fake.torrents[H2]["state"] = "stalledUP"
        shutil.rmtree(self.tmp)
        os.makedirs(self.tmp)
        fake.posts.clear()
        self.run_(DT(2026, 12, 9, 2, 50), fake=fake, rc_on=False)    # every arr has it off: both stop
        self.assertEqual(sorted(fake.posts[0][1]["hashes"].split("|")), [H1, H2])
        # no torrent past its goal: the arrs are never asked
        fake3 = FakeQb([QW.tor(H3, ratio=1.0)], prefs=prefs)
        asked = []
        shutil.rmtree(self.tmp)
        os.makedirs(self.tmp)
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            T.mover_pause_run(self.m, True, qb=QW.qb_client(fake3), when=DT(2026, 12, 9, 2, 50), sched=SCHED,
                              mover=("idle", ""), on_cache=lambda ps: set(ps),
                              remove_completed=lambda m: asked.append(1) or True)
        self.assertEqual(asked, [])
        self.assertEqual(fake3.posts[0][1]["hashes"], H3)

    def test_one_being_checked_or_in_error_is_not_forgotten(self):
        self.run_(DT(2026, 12, 9, 2, 50))
        self.fake.torrents[H1]["state"] = "missingFiles"
        self.fake.torrents[H2]["state"] = "checkingResumeData"
        rc, out = self.run_(DT(2026, 12, 9, 3, 30))
        self.assertEqual((rc, sorted(self.state()["paused"])), (0, [H1, H2]), out)
        self.assertIn("can't be started yet", out)
        self.fake.torrents[H2]["state"] = "stoppedUP"                 # checked: started as usual
        self.run_(DT(2026, 12, 9, 3, 45))
        self.assertEqual(self.fake.posts[-1][:2], ("torrents/start", {"hashes": H2}))
        self.assertEqual(list(self.state()["paused"]), [H1])
        rc, out = self.run_(DT(2026, 12, 9, 11, 0))                   # past max_pause_hours: someone has to look
        self.assertEqual((rc, list(self.state()["paused"])), (1, [H1]))
        self.assertIn("MOVER PAUSE RESUME HELD: 1 torrent", out)

    def test_a_gateway_error_is_no_refusal(self):
        # a proxy's 504 may come after qBittorrent stopped them: they stay held, and are started after the mover
        lost = FakeQb(list(self.fake.torrents.values()), fail_write=504)
        rc, out = self.run_(DT(2026, 12, 9, 2, 50), fake=lost)
        self.assertEqual({h: v["sent"] for h, v in self.state()["paused"].items()}, {H1: False, H2: False})
        self.assertIn("no answer for 2", out)
        self.assertNotIn("refused", out)
        for h in (H1, H2):
            self.fake.torrents[h]["state"] = "stoppedUP"
        # nor is one to a start an answer: held until qBittorrent shows them running
        rc, out = self.run_(DT(2026, 12, 9, 3, 30), fake=lost)
        self.assertEqual(sorted(self.state()["paused"]), [H1, H2])
        self.run_(DT(2026, 12, 9, 3, 45))
        self.assertEqual(self.fake.posts[-1][0], "torrents/start")
        self.assertEqual(self.state()["paused"], {})

    def test_the_idle_limit_runs_on_while_stopped(self):
        def ts(*a):
            return DT(*a).timestamp()
        prefs = {"max_ratio_enabled": False, "max_seeding_time_enabled": False,
                 "max_inactive_seeding_time_enabled": True, "max_inactive_seeding_time": 60}
        # stopped at 02:50 for a mover at 03:00. H1 was last active 02:10: its 60 idle minutes end at 03:10, so it
        # isn't stopped. H2 (02:45) reaches them at 03:45: stopped, and started again before that
        fake = FakeQb([QW.tor(H1, last_activity=ts(2026, 12, 9, 2, 10)), QW.tor(H2, last_activity=ts(2026, 12, 9, 2, 45))],
                      prefs=prefs)
        rc, out = self.run_(DT(2026, 12, 9, 2, 50), fake=fake, rc_on=True)
        self.assertEqual(fake.posts[-1][1]["hashes"], H2, out)
        self.run_(DT(2026, 12, 9, 3, 15), fake=fake, mover="running", rc_on=True)
        self.assertEqual(len(fake.posts), 1)
        self.run_(DT(2026, 12, 9, 3, 30), fake=fake, mover="running", rc_on=False)     # no arr would remove it
        self.assertEqual(len(fake.posts), 1)
        rc, out = self.run_(DT(2026, 12, 9, 3, 30), fake=fake, mover="running", rc_on=True)
        self.assertEqual((rc, fake.posts[-1][:2]), (0, ("torrents/start", {"hashes": H2})), out)
        self.assertEqual(self.state()["paused"], {})

    def test_an_idle_limit_that_cant_be_read_now_is_the_one_read_at_the_stop(self):
        def ts(*a):
            return DT(*a).timestamp()
        prefs = {"max_ratio_enabled": False, "max_seeding_time_enabled": False, "web_ui_password": "x" * 9,
                 "max_inactive_seeding_time_enabled": True, "max_inactive_seeding_time": 60}
        fake = FakeQb([QW.tor(H2, last_activity=ts(2026, 12, 9, 2, 45))], prefs=prefs)        # 60 idle minutes: 03:45
        self.run_(DT(2026, 12, 9, 2, 50), fake=fake, rc_on=True)
        self.assertEqual(list(self.state()["paused"]), [H2])
        self.assertNotIn("web_ui_password", json.dumps(self.state()))
        with mock.patch.object(T, "_seed_prefs", lambda cls: {k: None for k in cls}):
            self.run_(DT(2026, 12, 9, 3, 15), fake=fake, mover="running", rc_on=True)
            self.assertEqual(len(fake.posts), 1)                      # far from its limit: the mover still has it
            st = self.state()
            limits = st.pop("limits")
            with open(os.path.join(self.tmp, T.MOVER_PAUSE_STATE), "w") as fh:
                json.dump(st, fh)
            rc, out = self.run_(DT(2026, 12, 9, 3, 15), fake=fake, mover="running", apply=False, rc_on=True)
            self.assertIn("their seeding limits can't be read", out)         # never knew them: says so
            with open(os.path.join(self.tmp, T.MOVER_PAUSE_STATE), "w") as fh:
                json.dump(dict(st, limits=limits), fh)
            rc, out = self.run_(DT(2026, 12, 9, 3, 30), fake=fake, mover="running", rc_on=True)
            self.assertEqual(fake.posts[-1][0], "torrents/start", out)

    def test_one_a_recheck_left_incomplete_is_let_go_not_started(self):
        self.run_(DT(2026, 12, 9, 2, 50))
        self.fake.torrents[H1]["state"] = "stoppedDL"
        rc, out = self.run_(DT(2026, 12, 9, 3, 30))
        self.assertEqual((rc, self.fake.posts[-1][:2]), (0, ("torrents/start", {"hashes": H2})), out)
        self.assertEqual(self.state()["paused"], {})
        self.assertIn("stopped with pieces missing, so not started", out)

    def test_resume_button(self):
        self.run_(DT(2026, 12, 9, 2, 50))
        got = {}
        args = type("A", (), {"target": "mover", "preview": True})()
        T.act_mover_resume(self.m, args, os.path.join(self.tmp, "j.jsonl"), lambda **k: got.update(k),
                           qb=QW.qb_client(self.fake))
        self.assertEqual(len(got["preview"]["rows"]), 2)
        args.preview = False
        T.act_mover_resume(self.m, args, os.path.join(self.tmp, "j.jsonl"), lambda **k: got.update(k),
                           qb=QW.qb_client(self.fake))
        self.assertEqual(self.fake.posts[-1][0], "torrents/start")
        self.assertEqual(self.state()["paused"], {})
        with self.assertRaises(T.Abort):
            T.act_mover_resume(self.m, type("A", (), {"target": "x"})(), "j", lambda **k: None)



class Service(CH.Base):
    def test_failed_start_is_a_high_alert_resolved_once_started(self):
        self.assertEqual(S.ALERT_LEVELS["mover pause: torrents still stopped"], "high")
        self.svc.svc["jobs"]["mover-pause"] = {"enabled": True, "every_hours": 0.25}
        self.runner.lines = {"mover-pause": ["mover-pause: on; mover idle; 2 torrents held",
                                             "MOVER PAUSE RESUME FAILED: qBittorrent refused to start 2 torrents"]}
        self.runner.rcs["mover-pause"] = 1
        self.svc.run_job("mover-pause")
        self.assertTrue(any(S.alert_title("mover pause: torrents still stopped") in x for x in self.sent),
                        self.sent)
        self.assertFalse(any(S.alert_title("job failed: mover-pause") in x for x in self.sent), self.sent)
        self.assertIn("mover pause: torrents still stopped", self.svc.alerts)
        self.runner.lines["mover-pause"] = ["mover-pause: on; mover idle; 2 torrents held",
                                            "MOVER PAUSE: started 2 torrents again (the mover is done)"]
        self.runner.rcs["mover-pause"] = 0
        self.svc.run_job("mover-pause")
        self.assertNotIn("mover pause: torrents still stopped", self.svc.alerts)


class ToFix(SC.Page):
    def test_resume_button_only_while_something_is_held(self):
        self.start()
        self.svc.cfg["qbit"] = {"url": "http://qb:8080"}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        self.assertFalse([i for i in self.svc.fix_items() if "mover" in i["id"]])
        with open(os.path.join(self.svc.state_dir, T.MOVER_PAUSE_STATE), "w") as fh:
            json.dump({"paused": {H1: {"at": "2026-12-09T02:50:00", "name": "A"}}}, fh)
        items = [i for i in self.svc.fix_items() if i["area"] == "torrents" and "mover" in i["id"]]
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0].get("acts"))                            # qbit_writes off: no button
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        items = [i for i in self.svc.fix_items() if i["area"] == "torrents" and "mover" in i["id"]]
        self.assertEqual([(a["do"], a["target"]) for a in items[0]["acts"]], [("qbit-mover-resume", "mover")])
        self.assertIn("--target=mover", self.svc._client_act_args({"target": "mover"}, "qbit-mover-resume")[0])
        with self.assertRaises(ValueError):
            self.svc._client_act_args({"target": H1}, "qbit-mover-resume")


GRAB_T = {"id": 41, "eventType": "grabbed", "movieId": 12, "downloadId": "ABC123", "date": "2026-12-01T10:00:00Z",
          "sourceTitle": "Parasite.2019.1080p.BluRay.x265-GRP", "data": {"protocol": "2", "indexer": "Tracker"}}
IMP_T = {"id": 42, "eventType": "downloadFolderImported", "movieId": 12, "downloadId": "ABC123",
         "date": "2026-12-01T11:00:00Z", "data": {"importedPath": "/movies/Parasite (2019)/Parasite.mkv"}}
FILE = {"id": 7, "movieId": 12, "relativePath": "Parasite.mkv", "path": "/movies/Parasite (2019)/Parasite.mkv",
        "dateAdded": "2026-12-01T11:00:00Z"}


class Blocklist(SC.Act):
    def arr(self, hist):
        recs = {"/moviefile/7": FILE, "/movie/12": {"id": 12, "title": "Parasite", "monitored": True},
                "/config/mediamanagement": {"recycleBin": "/data/.recycle"}, "/history/movie?movieId=12": hist}
        c = SC.client(safe=False)
        c._send = lambda m, p, d: c.sent.append((m, p, json.loads(d) if d else None)) or \
            (json.loads(json.dumps(recs.get(p))) if m == "GET" else {})
        return c

    def writes(self, c):
        return [x[:2] for x in c.sent if x[0] != "GET"]

    def test_torrent_grab_is_blocklisted_between_delete_and_search(self):
        c = self.arr([GRAB_T, IMP_T])
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search", blocklist=True)
        self.assertTrue(res["ok"])
        self.assertIn("blocklisted Parasite.2019", res["message"])
        self.assertEqual(self.writes(c), [("DELETE", "/moviefile/7"), ("POST", "/history/failed/41"),
                                          ("POST", "/command")])
        self.assertIsNone([x for x in c.sent if x[1] == "/history/failed/41"][0][2])
        phases = [(r["path"], r["phase"]) for r in self.journal()]
        self.assertIn(("/history/failed/41", "attempt"), phases)        # journaled first

    def test_a_failed_blocklist_after_the_delete_says_nothing_was_searched(self):
        c = self.arr([GRAB_T, IMP_T])
        send = c._send

        def fails(m, p, d):
            if p.startswith("/history/failed"):
                raise RuntimeError(f"POST {p}: HTTP 500 Internal Server Error")
            return send(m, p, d)
        c._send = fails
        with self.assertRaises(T.Abort) as cm:
            self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search", blocklist=True)
        self.assertEqual(self.writes(c), [("DELETE", "/moviefile/7")])       # no search: it could bring the release back
        self.assertIn("nothing was searched", str(cm.exception))
        self.assertIn("nothing was searched", S.act_said_parts(str(cm.exception))[0])

    def test_a_search_with_no_answer_after_the_delete_is_not_denied(self):
        c = self.arr([GRAB_T, IMP_T])
        send = c._send

        def silent(m, p, d):
            if (m, p) == ("POST", "/command"):
                raise TimeoutError("timed out")
            return send(m, p, d)
        c._send = silent
        with self.assertRaises(T.Abort) as cm:
            self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search", blocklist=True)
        said = str(cm.exception)
        self.assertIn("the file was deleted", said)
        self.assertIn("may or may not", said)
        self.assertNotIn("nothing was searched", said)

    def refused(self, hist, why, **kw):
        c = self.arr(hist)
        with self.assertRaises(T.Abort) as cm:
            self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7,
                         **dict(dict(after="search", blocklist=True), **kw))
        self.assertIn(why, str(cm.exception))
        self.assertEqual(self.writes(c), [])                             # nothing deleted either

    def test_refusals(self):
        usenet = dict(GRAB_T, data={"protocol": "1"})
        self.refused([usenet, IMP_T], "Usenet")
        sab = [dict(GRAB_T, downloadId="SABnzbd_nzo_1"), dict(IMP_T, downloadId="SABnzbd_nzo_1")]
        self.refused(sab, "Usenet")
        self.refused([dict(GRAB_T, data={})], "isn't in Radarr/Sonarr's history")            # no import
        self.refused([IMP_T], "grab of this file's release isn't")                       # no grab
        self.refused([dict(GRAB_T, movieId=99), IMP_T], "grab of this file's release isn't")   # another title's
        self.refused([GRAB_T, IMP_T, {"eventType": "downloadFailed", "downloadId": "ABC123", "movieId": 12}],
                     "marked failed already")
        self.refused([dict(GRAB_T, data={"indexer": "x"}), IMP_T], "torrent")             # protocol unknown
        self.refused([GRAB_T, IMP_T], "only with --after search", after="unmonitor")
        two = [GRAB_T, IMP_T, dict(IMP_T, id=43, downloadId="OTHER")]
        self.refused(two, "more than one download")

    def test_preview_offers_it_only_for_a_torrent(self):
        c = self.arr([GRAB_T, IMP_T])
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search", preview=True)
        self.assertTrue(res["preview"]["blocklist"]["ok"])
        self.assertIn("freed", res["preview"])              # one preview: the space it frees too (two had drifted)
        self.assertTrue(res["preview"]["freed_words"])
        self.assertEqual(self.writes(c), [])
        c = self.arr([dict(GRAB_T, data={"protocol": "1"}), IMP_T])
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search", preview=True)
        self.assertFalse(res["preview"]["blocklist"]["ok"])

    def test_sonarr_episode_file(self):
        c = SC.client("sonarr", safe=False)
        recs = {"/episodefile/7": {"id": 7, "seriesId": 12, "seasonNumber": 1, "path": "/tv/S/S01E01.mkv"},
                "/episode?seriesId=12": [{"id": 101, "episodeFileId": 7}, {"id": 102, "episodeFileId": 8}],
                "/history/series?seriesId=12": [
                    {"id": 51, "eventType": 1, "seriesId": 12, "episodeId": 101, "downloadId": "X1",
                     "data": {"protocol": "2"}, "sourceTitle": "S.S01E01"},
                    {"id": 52, "eventType": 3, "seriesId": 12, "episodeId": 101, "downloadId": "X1",
                     "data": {"importedPath": "/tv/S/S01E01.mkv"}}]}
        c._send = lambda m, p, d: (json.loads(json.dumps(recs.get(p))) if m == "GET" else {})
        g = T.blocklist_release_check(c, "sonarr", 12, recs["/episodefile/7"])
        self.assertEqual((g["ok"], g["history_id"]), (True, 51))


class Gate(unittest.TestCase):
    def test_only_the_one_mark_failed_path(self):
        c = SC.client()
        with self.assertRaises(T.Abort):
            c.post("/history/failed/41", None)
        c.history_failed = "/history/failed/41"
        for p, b in (("/history/failed/42", None), ("/history/failed/41", {"x": 1}), ("/history/failed/41/x", None)):
            with self.assertRaises(T.Abort, msg=p):
                c.post(p, b)
        c.post("/history/failed/41", None)
        c.history_failed = "/history/failed/41?x=1"
        with self.assertRaises(T.Abort):
            c.post("/history/failed/41?x=1", None)
        self.assertEqual([x[:2] for x in c.sent], [("POST", "/history/failed/41")])


class Page(unittest.TestCase):
    def test_tick_box_only_when_offered(self):
        self.assertEqual(S.delete_file_blocklist_box({"blocklist": {"ok": False, "why": "Usenet"}}), "")
        self.assertEqual(S.delete_file_blocklist_box(None), "")
        self.assertIn("name=blocklist value=1",
                      S.delete_file_blocklist_box({"blocklist": {"ok": True, "release": "R"}}))
        t = S.confirm_flat(S.act_confirm_text({"do": "delete-file", "title": "Heat", "instance": "radarr", "after": "search"},
                               {"blocklist": {"ok": True, "release": "Heat.<b>", "indexer": "T"}}))
        self.assertIn("Blocklist", json.dumps(t))
        self.assertIn("Heat.&lt;b&gt;", json.dumps(t))
        self.assertNotIn("Heat.<b>", json.dumps(t))

    def test_act_args(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"rad": {"app": "radarr", "mode": "tiered"}}}
        f = {"do": "delete-file", "instance": "rad", "item": "3", "title": "X", "file": "7", "fname": "X.mkv", "after": "search"}
        args, _ = svc.act_args(dict(f, blocklist="1"))
        self.assertIn("--blocklist", args)
        self.assertNotIn("--blocklist", svc.act_args(f)[0])
        for bad in (dict(f, blocklist="1", after="unmonitor"), dict(f, blocklist="yes")):
            with self.assertRaises(ValueError):
                svc.act_args(bad)


if __name__ == "__main__":
    unittest.main()
