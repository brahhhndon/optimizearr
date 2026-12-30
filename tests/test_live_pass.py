"""Fixes from the read-only pass on a live server (2026-12-09): every_arr_client and stale appdata folders"""
import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402


class Fake:
    def __init__(self, base):
        self.base = base

    def get(self, path):
        return {"totalRecords": 0, "records": []}


class EveryArrClient(unittest.TestCase):
    """discovery on the owner's server found an archived copy of Sonarr's appdata (its config.xml names the live
    port, with an old key: 401) and Bookshelf (a Readarr fork, API v1): either made every_arr_client None, so every
    check needing all the arrs failed closed for good"""

    def setUp(self):
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c["instances"] = {k: v for k, v in self.m.c["instances"].items() if k in ("radarr", "sonarr")}
        self.clients = {"radarr": (Fake("http://h:7878/api/v3"), "radarr", "6"),
                        "sonarr": (Fake("http://h:8989/api/v3"), "sonarr", "4")}
        self.answers = {}             # (base, key) -> status dict; anything else raises (401 / 404)

    def probe(self, base, key, n):
        if (base, key) not in self.answers:
            raise T.ArrError(f"HTTP 401 {n}") if hasattr(T, "ArrError") else RuntimeError(f"HTTP 401 {n}")
        return self.answers[(base, key)]

    def run_it(self, disc):
        with mock.patch.object(T, "discover", lambda model: disc), \
                mock.patch.object(T, "_probe_status", self.probe), \
                mock.patch.object(T, "connect_lidarr", lambda model, only=None, missed=None, every=False: {}):
            return T.every_arr_client(self.m, self.clients)

    def base_disc(self):
        return {"radarr": ("http://h:7878/api/v3", "k1"), "sonarr": ("http://h:8989/api/v3", "k2")}

    def test_archived_copy_of_a_live_arr_is_skipped(self):
        disc = dict(self.base_disc(), **{"_archive-20250101_sonarr-1": ("http://h:8989/api/v3", "old")})
        got = self.run_it(disc)
        self.assertEqual(sorted(got), ["radarr", "sonarr"])

    def test_archived_folder_at_its_own_address_is_skipped_too(self):
        disc = dict(self.base_disc(), **{"_archive-20250101_radarr-x": ("http://h:7999/api/v3", "old")})
        self.assertEqual(sorted(self.run_it(disc)), ["radarr", "sonarr"])

    def test_archive_named_in_the_config_is_still_checked(self):
        self.m.c["instances"]["_archive-radarr"] = dict(self.m.c["instances"]["radarr"], mode="protect")
        disc = dict(self.base_disc(), **{"_archive-radarr": ("http://h:7999/api/v3", "old")})
        self.assertIsNone(self.run_it(disc))                 # configured and unreachable: unknown

    def test_stale_copy_at_the_same_address_as_a_working_one(self):
        # neither is configured nor connected: the one whose key answers stands for the address
        self.clients = {}
        self.m.c["instances"] = {}
        disc = {"binhex-sonarr": ("http://h:8989/api/v3", "k2"), "binhex-sonarr-old": ("http://h:8989/api/v3", "old")}
        self.answers[("http://h:8989/api/v3", "k2")] = {"appName": "Sonarr", "version": "4.0.20"}
        got = self.run_it(disc)
        self.assertEqual(sorted(got), ["binhex-sonarr"])
        self.assertTrue(got["binhex-sonarr"][0].protect)

    def test_an_answer_that_names_no_app_is_unknown(self):
        """a 200 with nothing in it: that library's queue isn't read, so it can't be ruled out either"""
        disc = dict(self.base_disc(), **{"radarr-4k": ("http://h:7979/api/v3", "k3")})
        for st in ({}, {"version": "5"}):
            self.answers[("http://h:7979/api/v3", "k3")] = st
            self.assertIsNone(self.run_it(disc), st)
        self.answers[("http://h:7979/api/v3", "k3")] = {"appName": "Radarr", "version": "5"}
        self.assertIn("radarr-4k", self.run_it(disc))

    def test_nothing_at_an_address_answers_is_unknown(self):
        self.clients = {}
        self.m.c["instances"] = {}
        disc = {"binhex-sonarr": ("http://h:8989/api/v3", "k2"), "binhex-sonarr-old": ("http://h:8989/api/v3", "old")}
        self.assertIsNone(self.run_it(disc))

    def test_bookshelf_is_read_as_readarr_over_api_v1(self):
        disc = dict(self.base_disc(), bookshelf=("http://h:8787/api/v3", "kb"))
        self.answers[("http://h:8787/api/v1", "kb")] = {"appName": "Readarr", "version": "0.4.18"}
        got = self.run_it(disc)
        self.assertEqual(got["bookshelf"][1], "readarr")
        self.assertEqual(got["bookshelf"][0].base, "http://h:8787/api/v1")
        self.assertTrue(got["bookshelf"][0].protect)          # read only: its writes are refused anyway
        self.assertTrue(T.version_gate(None, "readarr", "0.4.18")[0])      # every write refused

    def test_an_unreachable_unknown_arr_still_fails_closed(self):
        disc = dict(self.base_disc(), **{"binhex-radarr-music": ("http://h:7879/api/v3", "km")})
        self.assertIsNone(self.run_it(disc))

    def test_readarr_remove_completed_counts(self):
        class Dc(Fake):
            def __init__(self, base, rc):
                super().__init__(base)
                self.rc = rc

            def get(self, path):
                return [{"implementation": "QBittorrent", "enable": True, "removeCompletedDownloads": self.rc}]
        allc = {"radarr": (Dc("http://h:7878/api/v3", False), "radarr", "6"),
                "bookshelf": (Dc("http://h:8787/api/v1", True), "readarr", "0.4")}
        with mock.patch.object(T, "every_arr_client", lambda model, c, **k: allc):
            self.assertIs(T.arrs_remove_completed(self.m), True)

    def test_archived_folder_rule_is_narrow(self):
        for n in ("_archive-20250101_sonarr-1", "_archived_radarr", "archive-sonarr", "_old-radarr"):
            self.assertTrue(T._archived_folder(n), n)
        for n in ("binhex-sonarr", "sonarr-archive", "radarr-archives-4k", "oldies-radarr", "binhex-radarr-old"):
            self.assertFalse(T._archived_folder(n), n)

    def test_url_key(self):
        self.assertEqual(T._url_key("http://H:8989/api/v3"), T._url_key("http://h:8989/api/v1"))
        self.assertNotEqual(T._url_key("http://h:8989/api/v3"), T._url_key("http://h:8989/sonarr/api/v3"))


if __name__ == "__main__":
    unittest.main()
