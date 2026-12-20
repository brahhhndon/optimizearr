"""1.1.1 morning check (2026-12-20) on the live test build: the qBittorrent jobs' own stop line names qBittorrent, and
a Radarr health message sent as its untranslated key reads (and groups) as Sonarr's words. Offline.
Run: python3 -m unittest tests.test_morning_1_1_1"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


class TorrentStopNamesTheClient(unittest.TestCase):
    def test_tag_dead_stop_names_qbittorrent(self):
        ew = S.error_words("STOP: the torrent clients not readable (qBittorrent app/version: timed out): nothing was "
                           "sent")
        self.assertEqual(ew.kind, "timeout")
        self.assertIn("qBittorrent", ew.said)

    def test_torrent_check_line_still_names_it(self):
        ew = S.error_words("STOP: qBittorrent not read: qBittorrent app/version: timed out")
        self.assertIn("qBittorrent", ew.said)


class HealthRawKey(unittest.TestCase):
    def test_raw_key_becomes_words(self):
        self.assertEqual(S.health_message("DownloadClientStatusCheckAllClientMessage"),
                         "All download clients are unavailable due to failures")
        self.assertEqual(S.health_message("Unable to communicate with qBittorrent."),
                         "Unable to communicate with qBittorrent.")
        self.assertEqual(S.health_message(None), "")


class AppliedThenUpdated(unittest.TestCase):
    """the test build's Changes page showed "Applied and checked · The config check passed" after a new image, while
    the config check failed and the sidebar said the plan was out of date"""

    def cs(self, moved):
        pl = {"at": "2026-12-19T22:50:00", "rc": 0, "edits": [], "tool_moved": moved}
        return {"plan": pl, "edits": [], "apply": {"at": "2026-12-19T22:51:00", "rc": 0, "verify_rc": 0,
                                                   "plan": "2026-12-19T22:50:00"}}, pl

    def test_applied_plan_is_stale_after_an_update(self):
        cs, pl = self.cs("Optimizearr was updated after this plan was made")
        f = S.plan_freshness(cs, pl)
        self.assertEqual(f[0], "stale")
        self.assertIn("run plan again", f[2])

    def test_applied_plan_with_no_update_is_still_applied(self):
        cs, pl = self.cs("")
        self.assertEqual(S.plan_freshness(cs, pl)[0], "applied")


if __name__ == "__main__":
    unittest.main()
