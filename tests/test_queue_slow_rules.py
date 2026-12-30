"""Group 3 queue-clean slow rules: speed averaged between runs, time since the grab, a pause while qBittorrent's
speed is capped, never_above_percent and min_progress_reset_pct. Read-only classification; removal is unchanged.
Offline. Run: python3 -m unittest discover -s tests -v"""
import datetime, glob, json, os, re, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_qbit_queue as P2  # noqa: E402
import test_adversarial as RV  # noqa: E402


class Qb(P2.FakeQb):
    def __init__(self, torrents, alt="0", speed=0, limit=0, **kw):
        super().__init__(torrents, **kw)
        self.alt, self.speed, self.limit = alt, speed, limit

    def get(self, path, **params):
        if path == "transfer/speedLimitsMode":
            return self.alt
        if path == "transfer/info":
            return {"connection_status": self.conn, "up_rate_limit": 0, "dl_info_speed": self.speed,
                    "dl_rate_limit": self.limit}
        return super().get(path, **params)


class SlowRules(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}

    def cfg(self, **qc):
        qc.setdefault("categories", {"slow": True, "stalled": True})
        self.model.c["queue_clean"] = qc
        return T.queue_clean_settings(self.model)

    def run_qc(self, torrents, cfg, st, at, qb=None):
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, qb or Qb(torrents))
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, st, at, {"snap": snap})
        return {r["queue_id"]: r for r in rows}

    def test_speed_averaged_between_runs(self):
        cfg = self.cfg(slow_min_kbps=100, slow_window_minutes=60, strikes=1, min_hours=0)
        ts = [P2.torrent("h1", progress=0.1)]
        st, t0 = {}, time.time()
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", sizeleft=8e9)]
        self.assertEqual(self.run_qc(ts, cfg, st, t0), {})                    # first sight: a baseline only
        self.radarr.queue[0]["sizeleft"] = 8e9 - 50 * 1024 * 1800                # 50 KB/s for 30 min: too soon
        self.assertEqual(self.run_qc(ts, cfg, st, t0 + 1800), {})
        self.radarr.queue[0]["sizeleft"] = 8e9 - 50 * 1024 * 3600                # 50 KB/s over an hour
        rows = self.run_qc(ts, cfg, st, t0 + 3600)
        self.assertEqual(rows[1]["category"], "slow")
        self.assertIn("KB/s over 60 min", rows[1]["detail"])
        self.assertTrue(rows[1]["act"])

    def test_fast_enough_is_left(self):
        cfg = self.cfg(slow_min_kbps=100, slow_window_minutes=60, strikes=1, min_hours=0)
        ts, st, t0 = [P2.torrent("h1")], {}, time.time()
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", sizeleft=8e9)]
        self.run_qc(ts, cfg, st, t0)
        self.radarr.queue[0]["sizeleft"] = 8e9 - 500 * 1024 * 3600
        self.assertEqual(self.run_qc(ts, cfg, st, t0 + 3600), {})

    def test_rate_baseline_forgotten_when_gone(self):
        cfg = self.cfg(slow_min_kbps=100)
        st = {"radarr:H9:rate": {"left": 1, "at": 0, "seen": 0}}
        self.radarr.queue = []
        self.run_qc([], cfg, st, time.time())
        T.queue_clean_settings(self.model)
        # queue_clean itself leaves pruning to cmd_queue_clean; the key has no "seen" for this run
        self.assertNotEqual(st["radarr:H9:rate"]["seen"], time.time())

    def test_slow_max_hours(self):
        cfg = self.cfg(slow_max_hours=48, strikes=1, min_hours=0)
        added = (datetime.datetime.utcnow() - datetime.timedelta(hours=50)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", added=added, sizeleft=4e9)]
        rows = self.run_qc([P2.torrent("h1")], cfg, {}, time.time())
        self.assertEqual(rows[1]["category"], "slow")
        self.assertIn("after it was grabbed", rows[1]["detail"])

    def test_paused_while_alt_speed_on(self):
        cfg = self.cfg(slow_max_hours=1, strikes=1, min_hours=0)
        added = (datetime.datetime.utcnow() - datetime.timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", added=added, sizeleft=4e9)]
        ts = [P2.torrent("h1")]
        rows = self.run_qc(ts, cfg, {}, time.time(), Qb(ts, alt="1"))
        self.assertFalse(rows[1]["act"])
        self.assertIn("alternate speed", rows[1]["held"])
        rows = self.run_qc(ts, cfg, {}, time.time(), Qb(ts, speed=900 * 1024, limit=1000 * 1024))
        self.assertIn("of its 1000 KB/s limit", rows[1]["held"])
        cfg, st, t0 = self.cfg(slow_max_hours=1, strikes=1, min_hours=0, slow_pause_on_limits=False), {}, time.time()
        self.assertFalse(self.run_qc(ts, cfg, st, t0, Qb(ts, alt="1"))[1]["act"])       # its speed isn't measured yet
        self.assertTrue(self.run_qc(ts, cfg, st, t0 + 3600, Qb(ts, alt="1"))[1]["act"])

    def test_alt_speed_unknown_runs_as_before(self):
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, P2.FakeQb([]))
        self.assertIsNone(snap.get("alt_speed"))
        self.assertEqual(T.slow_paused({"slow_pause_on_limits": True}, snap), "")

    def test_never_above_percent(self):
        cfg = self.cfg(never_above_percent=95, strikes=1, min_hours=0)
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", status="stalled")]
        ts = [P2.torrent("h1", state="stalledDL", progress=0.97)]
        rows = self.run_qc(ts, cfg, {}, time.time())
        self.assertEqual(rows[1]["category"], "stalled")
        self.assertFalse(rows[1]["act"])
        self.assertIn("97% done", rows[1]["held"])

    def test_min_progress_reset(self):
        cfg = self.cfg(min_progress_reset_pct=5, strikes=5, min_hours=0)
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", status="stalled", sizeleft=4e9)]
        ts, st, t0 = [P2.torrent("h1", state="stalledDL")], {}, time.time()
        self.run_qc(ts, cfg, st, t0)
        self.radarr.queue[0]["sizeleft"] = 4e9 - 1e6                    # a trickle: under 5% of 8 GB
        rows = self.run_qc(ts, cfg, st, t0 + 60)
        self.assertEqual(rows[1]["strikes"], 2)
        self.radarr.queue[0]["sizeleft"] = 3e9                          # a real move: resets
        rows = self.run_qc(ts, cfg, st, t0 + 120)
        self.assertEqual(rows[1]["strikes"], 1)

    def test_any_progress_resets_by_default(self):
        cfg = self.cfg(strikes=5, min_hours=0)
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", status="stalled", sizeleft=4e9)]
        ts, st, t0 = [P2.torrent("h1", state="stalledDL")], {}, time.time()
        self.run_qc(ts, cfg, st, t0)
        self.radarr.queue[0]["sizeleft"] = 4e9 - 1e6
        self.assertEqual(self.run_qc(ts, cfg, st, t0 + 60)[1]["strikes"], 1)

    def test_settings_validated(self):
        self.model.c["queue_clean"] = {"never_above_percent": 150}
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(self.model)
        self.model.c["queue_clean"] = {"slow_pause_on_limits": "yes"}
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(self.model)

    def test_download_percent(self):
        self.assertEqual(T.download_percent({"progress": 0.5}, {}), 50)
        self.assertEqual(T.download_percent(None, {"size": 100, "sizeleft": 25}), 75)
        self.assertIsNone(T.download_percent(None, {}))


class WholeRuns(RV.Base):
    """1.1.8: the slow rules through the whole queue-clean --apply command, a run each 30 minutes as the job's own
    schedule, with the default strikes and hours: a slow download reaches its strikes and goes, one that is fast enough
    or nearly done never does, and every guard still stops it."""
    T0 = 1766000000.0
    MB = 1048576

    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        T.write_json_atomic(T.state_path(self.model, "verified.json"), {
            "desired_hash": T.desired_hash(self.model), "instances": sorted(self.model.c["instances"])})
        self.at, self.gone, self.qb_kw = self.T0, [], {}
        real = T.qbit_snapshot
        for tgt, name, v in ((T, "qbit_snapshot", lambda m, c, qb=None: real(m, c, Qb(self.torrents(), **self.qb_kw))),
                             (T, "prowlarr_privacy", lambda m: {"private_indexers": {}}),
                             (T, "queue_id_owners", lambda m, c, **k: {}), (T.time, "time", lambda: self.at),
                             (self.radarr, "delete", self.gone.append), (self.sonarr, "delete", self.gone.append),
                             (self.disney, "delete", self.gone.append)):
            p = mock.patch.object(tgt, name, v)
            p.start()
            self.addCleanup(p.stop)
        self.rec = F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", sizeleft=7e9, status="downloading",
                          added=T.utc_from_ts(self.T0).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.radarr.queue = [self.rec]
        self.tor = {}

    def torrents(self):
        return [P2.torrent("h1", **dict({"progress": 1 - (self.rec["sizeleft"] or 0) / 8e9}, **self.tor))]

    def conf(self, slow=True, **kw):
        # only the slow switch and its rule: strikes (3), hours (6) and the window (60 min) stay the defaults
        self.model.c["queue_clean"] = dict({"categories": {"slow": slow}}, **kw)

    def go(self, runs, kbps=5, step=1800, each=None, **kw):
        """runs of the command; kbps: the download's speed between them. -> the highest strike seen"""
        top = 0
        for i in range(runs):
            if each:
                each(i)
            rc, self.out = self.run_cmd(T.cmd_queue_clean, apply=True, **kw)
            self.assertEqual(rc, 0, self.out)
            self.rows = T.read_json_quiet(T.state_path(self.model, "queue-clean.json"))["rows"]
            top = max([top] + [r["strikes"] for r in self.rows if r["category"] == "slow"])
            if self.gone:
                return top
            self.at += step
            v = kbps(i) if callable(kbps) else kbps
            for q in self.radarr.queue + self.sonarr.queue:
                if q.get("sizeleft") is not None:
                    q["sizeleft"] = max(0, q["sizeleft"] - v * 1024 * step)
        return top

    def strikes(self):
        with open(T.state_path(self.model, "queue-strikes.json")) as fh:
            return json.load(fh)

    RULES = {"slow_min_kbps": 100, "slow_max_hours": 24, "slow_days": 2}

    def rule(self, k):
        self.conf(**{k: self.RULES[k]})
        self.rec["timeleft"] = "9.00:00:00" if k == "slow_days" else "00:10:00"

    def test_each_slow_rule_reaches_its_strikes_on_the_defaults(self):
        for k in self.RULES:
            with self.subTest(k):
                self.gone.clear()
                self.at, self.rec["sizeleft"] = self.T0, 7e9
                T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
                self.rule(k)
                self.go(80)
                self.assertEqual(len(self.gone), 1, self.rows)
                self.assertGreaterEqual(self.at - self.T0, (24 + 6 if k == "slow_max_hours" else 6) * 3600)
                self.assertGreaterEqual(self.rows[0]["strikes"], 3)
                # not blocklisted, and kept in the client: nothing here proves no other torrent shares its files
                self.assertIn("removeFromClient=false&blocklist=false", self.gone[0])

    def test_off_by_default_and_with_the_switch_off(self):
        for c in (None, {"categories": {"slow": False}, "slow_min_kbps": 100, "slow_max_hours": 1, "slow_days": 1}):
            self.model.c.pop("queue_clean", None)
            if c:
                self.model.c["queue_clean"] = c
            self.rec.update(sizeleft=7e9, timeleft="9.00:00:00")
            self.go(60)
            self.assertEqual(self.gone, [])

    def test_a_fast_enough_download_is_never_removed(self):
        for k, kbps in (("slow_min_kbps", 150), ("slow_max_hours", 90), ("slow_days", 60)):
            with self.subTest(k):
                self.rec["size"] = 4e11
                self.rec["sizeleft"] = 7e9 if k != "slow_min_kbps" else 3.9e11
                self.tor = {"progress": 0.5}
                self.at = self.T0 + 30 * 3600                      # already past slow_max_hours
                self.rule(k)
                self.go(40, kbps)
                self.assertEqual((self.gone, [r for r in self.rows if r["act"]]), ([], []))

    def test_a_good_hour_takes_every_strike_back(self):
        self.rule("slow_min_kbps")
        self.rec.update(size=8e10, sizeleft=7e10)
        self.tor = {"progress": 0.2}
        self.assertLess(self.go(60, lambda i: 400 if i % 6 in (4, 5) else 5), 3)
        self.assertEqual(self.gone, [])

    def test_one_that_speeds_up_after_its_strikes_is_not_removed(self):
        # its strikes are full at hour 3, its 6 hours are not: from hour 5 on it is fast
        self.rule("slow_min_kbps")
        self.rec.update(size=8e10, sizeleft=7e10)
        self.tor = {"progress": 0.2}
        self.assertGreaterEqual(self.go(30, lambda i: 5 if i < 13 else 500), 3)
        self.assertEqual(self.gone, [])

    def test_full_strikes_wait_while_it_is_fast_between_two_measurements(self):
        # its hours are full half an hour after a slow measurement, and it has been fast since
        self.conf(slow_min_kbps=100, min_hours=5.5)
        self.rec.update(size=8e10, sizeleft=7e10)
        self.tor = {"progress": 0.2}
        self.go(14, lambda i: 5 if i < 12 else 500)
        self.assertEqual((self.gone, self.rows[0]["waiting"]), ([], "measuring speed again"))
        self.go(6, 500)
        self.assertEqual(self.gone, [])

    def test_nearly_done_is_left_to_finish(self):
        for left, kbps in ((8e9 * .04, 0.5), (90 * self.MB, 20)):   # 96% done; or done in under 2 hours at its speed
            self.rule("slow_min_kbps")
            self.rec["sizeleft"] = left
            self.go(16 if kbps < 1 else 3, kbps)
            self.assertEqual(self.gone, [])

    def test_unknown_always_keeps(self):
        self.rule("slow_min_kbps")
        self.rec["sizeleft"] = None                                 # no bytes left known: no speed
        self.tor = {"progress": 0.3}
        self.go(30)
        self.assertEqual(self.gone, [])
        self.rec.update(sizeleft=7e9, size=None)                    # how far along it is isn't known
        self.tor = {"progress": None}
        self.go(30)
        self.assertEqual(self.gone, [])
        self.assertIn("isn't known", self.rows[0]["held"])

    def test_a_long_gap_is_not_measured(self):
        self.rule("slow_min_kbps")
        self.assertEqual(self.go(30, 5, step=12 * 3600), 0)          # each run starts anew
        self.assertEqual(self.gone, [])
        self.model.c["service"] = {"jobs": {"queue-clean": {"every_hours": 12}}}     # the owner's own schedule
        self.rec["sizeleft"] = 7e9
        self.go(6, 5, step=12 * 3600)
        self.assertEqual(len(self.gone), 1)

    def test_the_guards_still_stop_a_slow_download(self):
        t = "udp://t"
        many = [F.qrec(i, f"M.{i}.1080p.x264-G", downloadId=f"X{i}", sizeleft=7e9, timeleft="9.00:00:00")
                for i in range(2, 5)]
        cases = {"ignored tracker": ({"ignore": {"trackers": ["t"]}}, {"tracker": t}, {}),
                 "ignored client": ({"ignore_clients": ["qb"]}, {}, {}),
                 "client not readable": ({}, {}, {"fail": True}),
                 "client firewalled": ({}, {}, {"conn": "firewalled"}),
                 "speed cap": ({}, {}, {"alt": "1"}),
                 "over ignore_above_gb": ({"ignore_above_gb": 5}, {}, {}),
                 "never_above_percent": ({"never_above_percent": 10}, {}, {}),
                 "quiet hours": ({"quiet_hours": "00:00-23:59"}, {}, {}),
                 "a strike rule of its own": ({"strike_rules": [{"privacy": "public", "strikes": 99}]}, {}, {}),
                 "progress over the owner's percent": ({"min_progress_reset_pct": 1}, {}, {}),
                 "switched off": ({"slow": False}, {}, {})}
        for name, (qc, tor, kw) in cases.items():
            with self.subTest(name):
                T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
                self.at, self.tor, self.qb_kw = self.T0, tor, kw
                self.rec.update(sizeleft=7e9, downloadClient="qb", size=8e9)
                self.conf(slow_min_kbps=100, **qc)
                self.go(30, 25 if "percent" in name and "progress" in name else 5)
                self.assertEqual(self.gone, [], self.rows)
        with self.subTest("max_removals"):
            self.tor, self.qb_kw, self.at = {}, {}, self.T0
            self.conf(slow_min_kbps=100, max_removals=3)
            self.radarr.queue = [self.rec] + many
            self.rec["sizeleft"] = 7e9
            stops = 0
            for _ in range(20):
                rc, _out = self.run_cmd(T.cmd_queue_clean, apply=True)
                stops, self.at = stops + rc, self.at + 1800
            self.assertGreater(stops, 0)
            self.assertEqual(self.gone, [])

    def test_kept_in_the_client_when_private_or_shared(self):
        for tor in ({"private": True}, {"private": None}, {}):                # {}: no proof that no other shares its files
            self.gone.clear()
            T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
            self.at, self.tor = self.T0, tor
            self.rec["sizeleft"] = 7e9
            self.rule("slow_min_kbps")
            self.go(30)
            self.assertEqual(len(self.gone), 1)
            self.assertIn("removeFromClient=false&blocklist=false", self.gone[0])

    def test_usenet_only_leaves_the_queue(self):
        self.rec["protocol"] = "usenet"
        self.rule("slow_min_kbps")
        self.go(30)
        self.assertIn("removeFromClient=false&blocklist=false", self.gone[0])

    def test_a_read_only_library_only_reports(self):
        self.disney.queue, self.radarr.queue = [self.rec], []
        self.rule("slow_min_kbps")
        self.rec["added"] = None
        for _ in range(30):
            self.run_cmd(T.cmd_queue_clean, apply=True)
            self.at += 1800
        rows = T.read_json_quiet(T.state_path(self.model, "queue-clean.json"))["rows"]
        self.assertEqual(self.gone, [])
        self.assertEqual([(r["report_only"], r["act"]) for r in rows], [(True, False)])

    def test_a_season_packs_speed_is_judged_once(self):
        pack = [F.qrec(i, "Show.S01.1080p.x264-G", downloadId="H1", sizeleft=6e9, movieId=None, movie=None, seriesId=1,
                       size=8e9, episodeId=i, series={"title": "Show", "runtime": 45},
                       episode={"seasonNumber": 1, "episodeNumber": i}) for i in range(1, 11)]
        self.assertEqual(T.slow_left(pack), 6e9)
        self.assertEqual(T.slow_left([dict(pack[0], sizeleft=1), dict(pack[1], sizeleft=2)]), 3)     # the faster reading
        self.assertIsNone(T.slow_left([pack[0], dict(pack[1], sizeleft=None)]))
        self.radarr.queue, self.sonarr.queue = [], pack
        self.tor = {"progress": 0.25}
        self.rule("slow_min_kbps")
        self.go(30, 20)
        self.assertEqual(len(self.gone), 1, self.rows)

    def test_stalled_in_between_keeps_the_slow_strikes(self):
        self.rule("slow_min_kbps")
        self.go(5)
        n = self.strikes()["radarr:H1:slow"]["count"]
        self.rec["status"] = "stalled"
        self.tor = {"state": "stalledDL"}
        self.go(1)
        self.assertEqual(self.strikes()["radarr:H1:slow"]["count"], n)
        self.assertEqual(self.gone, [])

    # ------------------------------------------------------------ G2-4: an app that is down
    def down(self, name, runs, step=1800):
        c = self.clients.pop(name)
        self.go(runs, 0, step)
        self.clients[name] = c

    def stalled(self):
        self.conf(slow=False)
        self.rec["status"] = "stalled"
        self.tor = {"state": "stalledDL", "progress": 0.1}

    def test_an_app_that_was_down_keeps_its_strikes(self):
        self.stalled()
        self.go(2, 0)
        self.down("radarr", 1)
        self.assertEqual(self.strikes()["radarr:H1:stalled"]["count"], 2)
        self.go(1, 0)
        s = self.strikes()["radarr:H1:stalled"]
        self.assertEqual(s["count"], 3)
        self.assertNotIn("unread", s)
        with open(T.state_path(self.model, "queue-strike-log.json")) as fh:
            self.assertEqual(len(json.load(fh)["radarr:H1"]["log"]), 3)

    def test_the_time_it_was_down_is_not_time_seen_stuck(self):
        self.stalled()
        self.go(4, 0)
        self.down("radarr", 2, step=8 * 3600)
        self.go(1, 0)
        self.assertEqual(self.gone, [])                            # 5 strikes, and still under 6 hours seen
        self.go(12, 0)
        self.assertEqual(len(self.gone), 1)

    def outage(self, how, hours):
        """a time nobody could look, of one kind; the runs go on where this tool ran"""
        if how == "off":
            self.at += hours * 3600
            return
        if how == "client":
            self.qb_kw = {"fail": True}
            self.go(int(hours * 2), 0)
            self.qb_kw = {}
            return
        real = T.queue_read
        with mock.patch.object(T, "queue_read", side_effect=RuntimeError("HTTP 500")):
            for _ in range(int(hours * 2)):
                with self.assertRaises(RuntimeError):
                    self.run_cmd(T.cmd_queue_clean, apply=True)
                self.at += 1800
        self.assertIs(T.queue_read, real)

    def test_no_kind_of_time_unseen_counts_toward_the_hours(self):
        for how, hours in (("queue", 8), ("queue", 0.5), ("client", 8), ("off", 8), ("off", 72)):
            for looks in (1, 2, 4):
                with self.subTest(how=how, hours=hours, looks=looks):
                    T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
                    self.gone.clear()
                    self.stalled()
                    self.go(looks, 0)
                    self.outage(how, hours)
                    back = self.at
                    self.go(30, 0)
                    self.assertEqual(len(self.gone), 1)           # it still goes, once seen stuck for 6 hours
                    seen = (looks - 1) * 0.5 + (self.at - back) / 3600
                    self.assertGreaterEqual(seen, 6)
                    self.assertLessEqual(seen, 7)

    def test_a_slower_schedule_outside_the_config_still_counts(self):
        self.stalled()
        self.go(6, 0, step=5 * 3600)
        self.assertEqual(len(self.gone), 1)

    def test_one_outage_is_no_pace_for_the_next(self):
        """RCA-6: 8 hours off, one look, 19 hours off: neither counts"""
        self.stalled()
        self.go(2, 0)
        self.at += 8 * 3600
        self.go(1, 0)
        self.at += 19 * 3600
        self.go(2, 0)
        self.assertEqual(self.gone, [])

    def test_a_nightly_run_with_one_by_hand_after_it_still_counts(self):
        self.stalled()
        for _ in range(8):
            self.go(1, 0, step=3600)
            if not self.gone:
                self.go(1, 0, step=23 * 3600)
        self.assertEqual(len(self.gone), 1)

    def test_a_client_unreadable_every_second_run_keeps_it(self):
        """RCA-6: strikes but no hours; it goes once runs in a row can look"""
        self.stalled()
        for k in range(60):
            self.qb_kw = {"fail": True} if k % 2 else {}
            self.go(1, 0)
        self.assertEqual(self.gone, [])
        self.qb_kw = {}
        self.go(14, 0)
        self.assertEqual(len(self.gone), 1)

    def test_every_kind_of_schedule_reaches_a_slow_download(self):
        """RCA-2: the job's own time or cron says how far apart two runs may be"""
        for spec, hours in (({"at": "03:00"}, 24), ({"at": "03:00", "weekday": "sun"}, 168), ({"cron": "0 */6 * * *"}, 6),
                            ({"cron": "0 */3 * * *"}, 3), ({"cron": "0 3 * * *"}, 24), ({"cron": "0 3 1 * *"}, 720),
                            ({"every_hours": 6}, 6)):
            for k in self.RULES:
                with self.subTest(spec=spec, rule=k):
                    T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
                    self.gone.clear()
                    self.at = time.mktime((2026, 11, 1, 3, 0, 0, 0, 0, -1))
                    self.rec.update(size=8e10, sizeleft=7e10)
                    self.tor = {"progress": 0.2}
                    self.rule(k)
                    self.model.c["service"] = {"jobs": {"queue-clean": spec}}
                    self.go(12 if hours < 24 else 6, 0.5, step=hours * 3600)
                    self.assertEqual(len(self.gone), 1)

    def test_a_cron_that_runs_often_allows_no_long_gap(self):
        at = time.mktime((2026, 12, 9, 12, 7, 0, 0, 0, -1))
        for spec, hours in (({"cron": "*/30 * * * *"}, 0.5), ({"cron": "0 9,12 * * *"}, 3), ({"cron": "0 12 * * *"}, 24),
                            ({"cron": "0 12 * * *", "every_hours": 0.5}, 24), ({"at": "03:00", "every_hours": 1}, 24),
                            ({"cron": "nonsense"}, 0.5), ({}, 0.5)):
            self.model.c["service"] = {"jobs": {"queue-clean": spec}}
            self.assertEqual(T.queue_every(self.model, at), hours * 3600, spec)

    def test_a_speed_cap_is_no_time_seen_slow(self):
        self.rule("slow_min_kbps")
        self.go(5)
        self.qb_kw = {"alt": "1"}
        self.go(16)
        self.qb_kw = {}
        self.go(4)
        self.assertEqual(self.gone, [])

    def test_a_changed_limit_is_asked_at_once(self):
        """R2-3: minutes after a slow measurement, a lower limit is what counts"""
        self.rec.update(size=8e10, sizeleft=7e10)
        self.tor = {"progress": 0.2}
        self.conf(slow_min_kbps=500, quiet_hours="00:00-23:59")
        self.go(14, 300)
        self.go(1, 0, step=300)                                    # its last run measured 300 KB/s, 5 minutes ago
        self.assertGreaterEqual(self.rows[0]["strikes"], 3)
        for limit, gone in ((50, 0), (500, 1)):
            self.conf(slow_min_kbps=limit)
            self.go(1, 0, step=60)
            self.assertEqual(len(self.gone), gone, limit)

    def test_no_config_names_in_the_words_queue_shows(self):
        cases = ({"slow_min_kbps": 100}, {"slow_max_hours": 1}, {"slow_days": 2}, {"slow_min_kbps": 100, "never_above_percent": 5},
                 {"slow_min_kbps": 100, "ignore_above_gb": 5}, {"slow_min_kbps": 100, "quiet_hours": "00:00-23:59"},
                 {"slow_min_kbps": 100, "ignore": {"trackers": ["t"]}}, {"slow_min_kbps": 100, "ignore_clients": ["qb"]},
                 {"stall_min_days": 7})
        self.tor = {"tracker": "udp://t"}
        for c in cases:
            with self.subTest(c):
                T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
                self.rec.update(sizeleft=7e9, timeleft="9.00:00:00" if "slow_days" in c else "00:10:00", downloadClient="qb",
                                status="stalled" if "stall_min_days" in c else "downloading")
                self.tor["state"] = "stalledDL" if "stall_min_days" in c else "downloading"
                self.conf(strikes=9, **c)
                self.go(5)
                self.assertTrue(self.rows)
                for r in self.rows:
                    self.assertNotIn("_", f"{r['detail']} {r.get('held') or ''} {r['waiting']}")

    def test_one_gone_from_a_queue_that_was_read_is_forgotten(self):
        self.stalled()
        self.go(2, 0)
        self.radarr.queue = []
        self.go(1, 0)
        self.assertEqual(self.strikes(), {})

    def test_strikes_of_an_unread_library_last_seven_days(self):
        self.stalled()
        self.go(2, 0)
        self.down("radarr", 1, step=6 * 86400)
        self.assertIn("radarr:H1:stalled", self.strikes())
        self.down("radarr", 2, step=86400)
        self.assertNotIn("radarr:H1:stalled", self.strikes())

    # ------------------------------------------------------------ G8-3: a torrent the client stopped with an error
    def test_a_torrent_in_error_is_reported_and_never_removed(self):
        self.model.c["queue_clean"] = {"strikes": 1, "min_hours": 0, "slow_max_hours": 1, "categories": {
            k: k != "policy" for k in T.QUEUE_CLEAN_DEFAULTS["categories"]}}
        self.tor = {"state": "error", "availability": 0.1, "progress": 0.1}
        for status in ("downloading", "warning", "stalled"):
            self.rec["status"] = status
            self.go(4, 0)
            self.assertEqual([(r["category"], r["act"]) for r in self.rows], [("client_error", False)], status)
        self.assertEqual(self.gone, [])

    def test_its_message_is_kept_without_a_key_wherever_it_is_cut(self):
        self.model.c["queue_clean"] = {"strikes": 1, "min_hours": 0}
        self.tor = {"state": "error", "availability": 0.1, "progress": 0.1}
        key = "9f3a71c4e8b25d60a7f41c93e6d80b52"
        for pad in range(90, 200, 3):
            self.rec.update(status="warning", errorMessage=f"{'w' * pad} tracker.example/{key}/announce said no")
            self.go(1, 0)
            self.assertEqual([r["category"] for r in self.rows], ["client_error"])
            self.assertIn("stopped it with an error: www", self.rows[0]["detail"])
            with open(T.state_path(self.model, "queue-clean.json"), encoding="utf-8") as fh:
                kept = fh.read() + self.out
            # the run's first lines name the program, its data, the config and their checksums, and the test's folder has a random
            # name: any of these can hold four of the key's signs by chance
            kept, heads = re.subn(r"(?m)^  (?:tool|data|config) .* sha [0-9a-f]{12,64}\b", "", kept)
            self.assertGreaterEqual(heads, 3)
            kept = kept.replace(os.path.dirname(os.path.dirname(T.state_path(self.model, "x"))), "")
            self.assertNotIn(tempfile.gettempdir(), kept)
            self.assertEqual([key[i:i + 4] for i in range(29) if key[i:i + 4] in kept], [], pad)

    # ------------------------------------------------------------ N11-2: what the removals brought
    def test_what_the_removals_brought_is_counted(self):
        def journal(dl, blocklist, skip="false"):
            path = f"/queue/1?removeFromClient=false&blocklist={blocklist}&skipRedownload={skip}&changeCategory=false"
            return json.dumps({"at": at, "instance": "radarr", "method": "DELETE", "path": path, "phase": "ok",
                               "old": {"downloadId": dl, "title": "M", "category": "stalled"}})
        at = T.now().isoformat(timespec="seconds")
        jd = T.state_path(self.model, "journals")
        os.makedirs(jd, exist_ok=True)
        with open(os.path.join(jd, "queue-clean-20251217-000000.jsonl"), "w") as fh:
            fh.write("\n".join([journal("a", "true"), journal("b", "true"), journal("c", "true"), journal("d", "false"),
                                journal("e", "true", "true")]))
        self.assertEqual(T.removal_outcome(self.model, {"radarr": {"A": "2999-01-01T00:00:00Z", "B": ""}}, 7),
                         {"days": 7, "removed": 5, "searched": 3, "brought": 1, "unknown": 1})
        r = T.queue_preview_row({"path": "/queue/1?removeFromClient=false&blocklist=false&skipRedownload=false"
                                         "&changeCategory=false"})
        self.assertFalse(r["search"])                              # no blocklist: the app starts no search

    # ------------------------------------------------------------ 1.1.9 (backlog 86): blocklisted and searched again
    AGAIN, NO_NEW, LEAVES = ("blocklist=true&skipRedownload=false", "blocklist=true&skipRedownload=true",
                             "removeFromClient=false&blocklist=false")

    def answers(self, name="radarr", remove_failed=False, imported=(), history=True):
        """the library's download client with Remove Failed as told, and its own import history: [(id, when)]"""
        cli, app = getattr(self, name), "radarr" if name == "radarr" else "sonarr"
        k = "movieId" if app == "radarr" else "episodeId"
        get = type(cli).get

        def fake(path, *a, **kw):
            if path == "/downloadclient":
                return [{"name": "", "removeFailedDownloads": remove_failed}]
            if path.startswith(("/history/movie?", "/history/series?")):
                if not history:
                    raise RuntimeError("HTTP 500")
                return [{"eventType": "downloadFolderImported", k: i, "date": d} for i, d in imported]
            return get(cli, path, *a, **kw)
        p = mock.patch.object(cli, "get", fake)
        p.start()
        self.addCleanup(p.stop)

    def one(self, **tor):
        self.gone.clear()
        T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
        self.at, self.tor = self.T0, tor
        self.rec["sizeleft"] = 7e9
        self.go(30)
        self.assertEqual(len(self.gone), 1, self.rows)
        return self.gone[0]

    def test_a_slow_torrent_is_blocklisted_and_searched_again(self):
        with mock.patch.object(T, "removal_shared_reason", lambda t, snap, clean=None: ""):       # known to share its files with none
            for sets, want in (({}, self.AGAIN), ({"slow_blocklist": False}, "removeFromClient=true&blocklist=false")):
                self.conf(slow_min_kbps=100, **sets)
                self.assertIn(want, self.one())
                self.assertIn("removeFromClient=true", self.gone[0])
                self.assertIn(" (blocklisted, searched again)" if not sets else " (not blocklisted, no new search)", self.out)

    def test_one_that_stays_is_blocklisted_only_with_remove_failed_off(self):
        self.conf(slow_min_kbps=100)
        for tor in ({"private": True}, {}):
            for rf, want in ((False, "removeFromClient=false&" + self.AGAIN), (True, self.LEAVES), (None, self.LEAVES)):
                with self.subTest(tor=tor, remove_failed=rf):
                    self.answers(remove_failed=rf)
                    self.assertIn(want, self.one(**tor))
        self.rec.update(protocol="usenet", timeleft="9.00:00:00")   # never, whatever Remove Failed says
        self.answers()
        self.assertIn(self.LEAVES, self.one())

    def forget(self):
        for f in glob.glob(T.state_path(self.model, "journals", "*")):
            os.remove(f)
        for f in ("queue-strikes.json", "queue-slow.json"):
            T.write_json_atomic(T.state_path(self.model, f), {})

    def slow_for_ever(self, name, grabs, n, sets):
        """every release is slow: as soon as one is removed the next is grabbed. grabs(i) -> the i-th one's queue records.
        -> what each removal asked for"""
        cli, asked = getattr(self, name), []
        self.radarr.queue, self.sonarr.queue, self.tor = [], [], {}
        for i in range(n):
            self.gone.clear()
            cli.queue = grabs(i)
            for r in cli.queue:
                r.update(downloadId="H1", sizeleft=7e9, status="downloading", indexer=f"Idx{i}",
                         added=T.utc_from_ts(self.at).strftime("%Y-%m-%dT%H:%M:%SZ"))
            self.rec = cli.queue[0]
            self.conf(**sets)
            self.go(500, 0.01, step=4 * 3600)
            self.assertEqual(len(self.gone), 1, self.rows)
            asked.append(self.AGAIN in self.gone[0])
            self.assertIn("&blocklist=true", self.gone[0])          # always blocklisted, searched again or not
        return asked

    def ep(self, i, eps):
        return [F.qrec(100 * i + e, f"Show.S01.{i}.1080p.x264-G", movieId=None, movie=None, seriesId=1, episodeId=e, size=8e9,
                       series={"title": "Show", "runtime": 45}, episode={"seasonNumber": 1, "episodeNumber": e}) for e in eps]

    def movie(self, i):
        return [F.qrec(i + 1, f"M.{i}.1080p.x264-G", size=8e9)]

    def test_no_loop_when_every_release_is_slow(self):
        """each takes days to go, so three never fit in grab_loop_days: this count is its own, over 30 days or more"""
        clock = mock.patch.object(T, "now", lambda: T.datetime.datetime.fromtimestamp(self.at))
        clock.start()
        self.addCleanup(clock.stop)
        self.model.c["service"] = {"jobs": {"queue-clean": {"every_hours": 4}}}
        packs = ([1, 2, 3], [2], [1, 2, 3, 4], [2, 3], [2])
        for name, grabs in (("radarr", self.movie), ("sonarr", lambda i: self.ep(i, [2])),
                            ("sonarr", lambda i: self.ep(i, packs[i]))):
            for hours in (72, 240):
                with self.subTest(name, hours=hours):
                    self.forget()
                    self.at = self.T0
                    self.answers(name)
                    self.assertEqual(self.slow_for_ever(name, grabs, 5, {"slow_max_hours": hours}),
                                     [True, True, True, False, False])
                    self.assertIn("3 slow downloads removed without an import in", self.rows[0]["no_research"])
                    self.assertIn("(blocklisted, no new search)", self.out)

    def test_the_limit_holds_when_the_rules_wait_longer(self):
        """R1-2: a rule's own hours, many strikes, journals already deleted, and an app that gives no clear answer"""
        clock = mock.patch.object(T, "now", lambda: T.datetime.datetime.fromtimestamp(self.at))
        clock.start()
        self.addCleanup(clock.stop)
        self.model.c["service"] = {"jobs": {"queue-clean": {"every_hours": 4}}}
        self.answers()
        speed = {"slow_min_kbps": 100}

        def gone_after_30_days(_i):
            for f in glob.glob(T.state_path(self.model, "journals", "*")):
                with open(f) as fh:
                    if T.datetime.datetime.fromisoformat(json.loads(fh.readline())["at"]).timestamp() < self.at - 30 * 86400:
                        os.remove(f)

        def no_answer(path):
            self.gone.append(path)
            raise TimeoutError("timed out")
        go = self.go
        for name, sets, each, delete in (
                ("a rule's hours", dict(speed, strike_rules=[{"privacy": "any", "strikes": 3, "min_hours": 336}]), None, None),
                ("strikes", dict(speed, strikes=12, slow_window_minutes=1440), None, None),
                ("journals", {"slow_max_hours": 240}, gone_after_30_days, None), ("no answer", {"slow_max_hours": 72}, None, no_answer)):
            with self.subTest(name):
                self.forget()
                self.at = self.T0
                with mock.patch.object(self.radarr, "delete", delete or self.gone.append), \
                        mock.patch.object(self, "go", lambda *a, **kw: go(*a, each=each, **kw)):      # noqa: B023
                    self.assertEqual(self.slow_for_ever("radarr", self.movie, 7, sets), [True] * 3 + [False] * 4)

    def test_an_odd_limit_or_saved_row_ends_no_run(self):
        """RC1-3, RC1-4: a hand-written grab_loop_max, and rows of queue-slow.json nobody can use"""
        self.model.c["queue_clean"] = {"grab_loop_max": 999999, "slow_max_hours": 240}
        days = T.slow_loop_days(T.queue_clean_settings(self.model))
        at = T.utc_from_ts(T.time.time() - 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
        T.write_json_atomic(T.state_path(self.model, "queue-slow.json"), {"radarr": [
            [at, [1], ["g"]], [at, [[1]], "g"], [at, [{}], "h"], [at, [1], None], [at, [7], "good"]]})
        self.assertEqual(T.slow_searched(self.model, days), {"radarr": [[at, [7], "good"]]})

    def test_an_import_starts_the_count_again_and_other_titles_have_their_own(self):
        past = [(f"2026-01-0{d}T00:00:00Z", [1, 2], "") for d in (1, 2, 3)]
        self.model.c["queue_clean"] = {}
        cfg = T.queue_clean_settings(self.model)

        def why(imported=(), eps=(2,), history=True):
            self.answers("sonarr", imported=imported, history=history)
            return T.slow_loop_reason(self.sonarr, "sonarr", self.ep(1, eps), cfg, past, 30)
        self.assertIn("3 slow downloads", why())
        self.assertIn("3 slow downloads", why(history=False))       # can't be read: no import is known
        self.assertIn("3 slow downloads", why([(1, "2026-01-02T12:00:00Z")]))              # another episode's
        self.assertIn("3 slow downloads", why([(2, "2025-12-31T12:00:00Z")]))              # from before them
        self.assertEqual(why([(2, "2026-01-02T12:00:00Z")]), "")
        self.assertEqual(why(eps=(3,)), "")
        self.assertIn("3 slow downloads", why(eps=(3, 2)))

    def test_only_removals_that_searched_count(self):
        def line(path, cat="slow", at=None, phase="ok"):
            return json.dumps({"at": at or T.now().isoformat(timespec="seconds"), "instance": "radarr", "method": "DELETE",
                               "path": "/queue/1?removeFromClient=false&" + path, "phase": phase,
                               "old": {"category": cat, "loop_ids": [1]}})
        jd = T.state_path(self.model, "journals")
        os.makedirs(jd, exist_ok=True)
        with open(os.path.join(jd, "queue-clean-20251217-000000.jsonl"), "w") as fh:
            fh.write("\n".join([line(self.AGAIN), line(self.NO_NEW), line("blocklist=false&skipRedownload=false"),
                                line(self.AGAIN, "stalled"), line(self.AGAIN, at="2020-01-01T00:00:00"),
                                line(self.AGAIN, phase="error")]))
        self.model.c["queue_clean"] = {}
        self.assertEqual([x for _at, x, _g in T.slow_searched(self.model, 30)["radarr"]], [[1]])

    def test_a_removal_with_no_clear_answer_counts_once_a_grab(self):
        """R1-2 d: the app may have searched. Tried again for the same grab, it is still one"""
        def line(phase, added, path=self.AGAIN):
            return json.dumps({"at": T.now().isoformat(timespec="seconds"), "instance": "radarr", "method": "DELETE",
                               "path": "/queue/1?" + path, "phase": phase,
                               "old": {"category": "slow", "loop_ids": [1], "downloadId": "H", "added": added}})
        jd = T.state_path(self.model, "journals")
        os.makedirs(jd, exist_ok=True)
        with open(os.path.join(jd, "queue-clean-20251217-000000.jsonl"), "w") as fh:
            fh.write("\n".join([line("attempt", "a"), line("unknown", "a"), line("attempt", "a"), line("ok", "a"),
                                line("attempt", "b"), line("unknown", "b"), line("attempt", "c"), line("error", "c"),
                                line("attempt", "d", self.NO_NEW), line("unknown", "d", self.NO_NEW), line("attempt", "e")]))
        self.assertEqual(sorted(g for _at, _x, g in T.slow_searched(self.model, 30)["radarr"]), ["H a", "H b", "H e"])
        self.assertEqual(len(T.queue_clean_removals(self.model)), 1)       # every other count: only what is known

    def test_the_setting_is_checked_and_on_by_default(self):
        self.model.c["queue_clean"] = {}
        self.assertIs(T.queue_clean_settings(self.model)["slow_blocklist"], True)
        self.assertFalse(T.queue_clean_settings(self.model)["categories"]["slow"])
        self.model.c["queue_clean"] = {"slow_blocklist": "no"}
        with self.assertRaises(T.Abort):
            T.queue_clean_settings(self.model)


if __name__ == "__main__":
    unittest.main()
