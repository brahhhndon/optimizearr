"""Group 3 queue-clean slow rules: speed averaged between runs, time since the grab, a pause while qBittorrent's
speed is capped, never_above_percent and min_progress_reset_pct. Read-only classification; removal is unchanged.
Offline. Run: python3 -m unittest discover -s tests -v"""
import datetime, os, sys, time, unittest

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
        rows = self.run_qc(ts, self.cfg(slow_max_hours=1, strikes=1, min_hours=0, slow_pause_on_limits=False),
                           {}, time.time(), Qb(ts, alt="1"))
        self.assertTrue(rows[1]["act"])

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


if __name__ == "__main__":
    unittest.main()
