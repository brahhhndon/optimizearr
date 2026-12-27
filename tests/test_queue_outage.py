"""1.2.3 (I1-1, S12-1): time in which nothing could download is no strike and no hours, and nothing is removed while it isn't
clear whether the internet was up; a download that is truly stuck is still removed"""
import os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_dl_clients as D  # noqa: E402
import test_features as F  # noqa: E402
import test_qbit_queue as Q  # noqa: E402

DEAD = {"state": "stalledDL", "num_seeds": 0, "num_leechs": 0, "dlspeed": 0, "upspeed": 0}
GOOD = {"state": "downloading", "num_seeds": 4, "num_leechs": 1, "dlspeed": 9e6, "upspeed": 0}
SEEDS = {"state": "stalledUP", "progress": 1, "num_seeds": 0, "num_leechs": 1, "dlspeed": 0, "upspeed": 0}


class Outage(RV.Base):
    """a run every 30 minutes with the default strikes (3) and hours (6)"""

    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        self.cfg, self.strikes, self.at = T.queue_clean_settings(self.model), {}, time.time()

    def rec(self, i, **kw):
        return F.qrec(i, f"M.{i}.1080p.x264-G", **dict({"downloadId": f"H{i}", "sizeleft": 5e9, "downloadClient": "c"}, **kw))

    def run_(self, torrents, queue=None, maindata=None, **readers):
        """one run -> {queue id: row}. torrents: {number: its state in qBittorrent}"""
        self.radarr.queue = queue or [self.rec(i) for i in torrents]
        qb = Q.FakeQb([Q.torrent(f"h{i}", **t) for i, t in torrents.items()])
        qb.maindata = maindata or {}
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, qb, readers=readers)
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", self.cfg, self.strikes, self.at, {"snap": snap})
        self.strikes = T.strikes_kept(self.strikes, self.at, {"radarr"})
        self.at += 1800
        return {r["queue_id"]: r for r in rows}

    def hours_until_removed(self, i, *a, most=60, **kw):
        for k in range(most):
            if (self.run_(*a, **kw).get(i) or {}).get("act"):
                return k / 2
        return None

    def test_an_outage_marks_nothing_and_counts_no_time(self):
        down = {i: DEAD for i in range(1, 7)}
        for _ in range(48):
            rows = self.run_(down)
            self.assertEqual([(r["act"], r["strikes"]) for r in rows.values()], [(False, 0)] * 6)
        self.assertIn("the internet or its VPN may be down", rows[1]["held"])
        rows = self.run_({**{i: GOOD for i in range(1, 6)}, 6: DEAD})       # back: five go on, one is really stuck
        self.assertEqual({i: (r["strikes"], r["act"]) for i, r in rows.items()}, {6: (1, False)})
        self.assertEqual(self.hours_until_removed(6, {1: GOOD, 6: DEAD}), 5.5)    # 6 h after the line was back

    def test_the_outage_is_left_out_of_a_count_that_had_begun(self):
        up, down = {1: GOOD, 2: DEAD}, {1: DEAD, 2: DEAD}
        for _ in range(10):
            row = self.run_(up)[2]
        self.assertEqual((row["strikes"], row["act"]), (10, False))             # 4.5 h
        for _ in range(20):
            self.assertFalse(self.run_(down)[2]["act"])
        self.assertEqual(self.hours_until_removed(2, up), 1.5)

    def test_a_stuck_one_goes_as_before_while_anything_in_its_client_has_a_peer(self):
        for other in (GOOD, SEEDS, dict(DEAD, num_seeds=1), dict(SEEDS, num_leechs=0, upspeed=900)):
            self.strikes = {}
            self.assertEqual(self.hours_until_removed(1, {1: DEAD, 2: other}, [self.rec(1)]), 6, other)

    def test_alone_it_is_listed_and_kept(self):
        self.assertIsNone(self.hours_until_removed(1, {1: DEAD}))
        self.assertIn("has a peer or any speed", self.run_({1: DEAD})[1]["held"])

    def test_a_paused_session(self):
        paused = {"server_state": {"session_state": True}}
        self.assertIsNone(self.hours_until_removed(1, {1: DEAD, 2: dict(SEEDS, num_leechs=0)}, maindata=paused))
        self.assertIn("qBittorrent's session is paused", self.run_({1: DEAD}, maindata=paused)[1]["held"])
        for odd in ({"server_state": None}, {"server_state": {"session_state": "no"}}, []):
            self.assertIn("may be down", self.run_({1: DEAD}, maindata=odd)[1]["held"])

    def test_transmission_and_one_client_never_speaks_for_another(self):
        self.model.c["transmission"] = {"url": "http://tr:9091"}
        t = dict(D.TR_TORRENTS[0], hashString="a" * 40, status=4, percentDone=0.4, leftUntilDone=5 * 10 ** 9,
                 totalSize=8 * 10 ** 9, rateDownload=0, rateUpload=0, peersSendingToUs=0)
        q = [self.rec(1, downloadId="A" * 40)]
        self.assertIsNone(self.hours_until_removed(1, {2: GOOD}, q, transmission=D.transmission([t])[0]))
        self.assertIn("Transmission", self.run_({2: GOOD}, q, transmission=D.transmission([t])[0])[1]["held"])
        other = dict(t, hashString="b" * 40, rateUpload=5000)
        self.assertEqual(self.hours_until_removed(1, {2: GOOD}, q, transmission=D.transmission([t, other])[0]), 6)

    def test_without_a_torrent_client_on_settings(self):
        del self.model.c["qbit"]
        stuck = self.rec(1, status="warning", errorMessage="The download is stalled with no connections")
        news = self.rec(3, protocol="usenet", downloadClient="sab", timeleft="00:10:00")
        self.assertIsNone(self.hours_until_removed(1, {}, [stuck, news]))         # Usenet says nothing about torrents' VPN
        self.assertIsNone(self.hours_until_removed(1, {}, [stuck, self.rec(2, timeleft="00:00:00")]))
        self.assertEqual(self.hours_until_removed(1, {}, [stuck, self.rec(2, timeleft="00:10:00")]), 6)

    def test_a_slow_usenet_download(self):
        self.model.c["queue_clean"] = {"categories": {"slow": True}, "slow_min_kbps": 100}
        self.cfg = T.queue_clean_settings(self.model)
        q = [self.rec(1, protocol="usenet", timeleft="00:00:00")]
        self.assertIsNone(self.hours_until_removed(1, {}, q))                    # nothing comes in at all
        q[0]["timeleft"] = "9.00:00:00"                                         # it crawls: the line is up
        self.assertIsNotNone(self.hours_until_removed(1, {}, q))

    def test_a_fast_one_isnt_slow_because_of_the_outage(self):
        self.model.c["queue_clean"] = {"categories": {"slow": True}, "slow_min_kbps": 100}
        self.cfg = T.queue_clean_settings(self.model)
        for out in (9, 10):                                     # the last measurement ends in the outage or with it
            self.strikes, left = {}, 90e9
            for k in range(4 + out + 4):
                up = not 4 <= k < 4 + out
                rows = self.run_({}, [self.rec(1, protocol="usenet", size=99e9, sizeleft=left,
                                               timeleft="05:00:00" if up else "00:00:00")])
                self.assertEqual((rows.get(1) or {}).get("strikes", 0), 0, (out, k, rows))
                left -= 9e9 if up and k != 3 else 0


if __name__ == "__main__":
    unittest.main()
