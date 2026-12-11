"""The arr queue as Radarr and Sonarr really serve it: no GET /queue/{id}, unmatched downloads only with the
includeUnknown flags, and a paged list. Every check that asks "is it still queued?" reads all of it, and fails
closed when it can't."""
import contextlib, io, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_adversarial as RV  # noqa: E402


def arr(app="radarr", queue=()):
    a = T.MemArr(app)
    a.queue = [dict(r) for r in queue]
    return a


class QueueRecord(unittest.TestCase):
    def test_there_is_no_get_by_id(self):
        a = arr(queue=[F.qrec(9, "Parasite.2019")])
        with self.assertRaises(KeyError):
            a.get("/queue/9")

    def test_read_from_details_by_title(self):
        a = arr(queue=[F.qrec(9, "Parasite.2019", movieId=12), F.qrec(10, "Other", movieId=13)])
        self.assertEqual(T.queue_record(a, 9, "radarr", 12)["title"], "Parasite.2019")
        self.assertIsNone(T.queue_record(a, 9, "radarr", 13))            # another title's record
        self.assertIsNone(T.queue_record(a, 11, "radarr", 12))
        self.assertEqual(T.queue_record(a, 10)["movieId"], 13)            # the whole queue: id only

    def test_sonarr_by_series(self):
        a = arr("sonarr", queue=[dict(F.qrec(4, "Show.S01E01"), seriesId=7, movieId=None)])
        self.assertEqual(T.queue_record(a, 4, "sonarr", 7)["id"], 4)
        self.assertIsNone(T.queue_record(a, 4, "sonarr", 8))


class QueueRead(unittest.TestCase):
    def test_unmatched_downloads_are_read(self):
        a = arr(queue=[F.qrec(1, "A"), dict(F.qrec(2, "Unmatched.2020"), movieId=None, movie=None)])
        self.assertEqual(len(a.get("/queue?page=1&pageSize=100")["records"]), 1)     # the arr's default
        self.assertEqual({r["id"] for r in T.queue_read(a, "radarr")["records"]}, {1, 2})

    def test_every_page_is_read(self):
        a = arr(queue=[F.qrec(i, f"M{i}", downloadId=f"D{i}") for i in range(1, 2501)])
        q = T.queue_read(a, "radarr")
        self.assertEqual(len(q["records"]), 2500)
        self.assertFalse(T.queue_truncated(q))

    def test_the_page_cap_reads_as_truncated(self):
        a = arr(queue=[F.qrec(i, f"M{i}") for i in range(1, 2501)])
        with mock.patch.object(T, "QUEUE_PAGES_MAX", 2):
            q = T.queue_read(a, "radarr")
            self.assertTrue(T.queue_truncated(q))
            self.assertIsNone(T.arr_queue_ids({"radarr": (a, "radarr", "5.0")}))
            failed = set()
            T.queued_targets({"radarr": (a, "radarr", "5.0")}, failed)
            self.assertEqual(failed, {"radarr"})

    def test_an_unmatched_download_counts_as_tracked(self):
        # qBittorrent's Remove with files asks "is an arr still waiting to import it?": an unmatched download is
        a = arr(queue=[dict(F.qrec(2, "Unmatched.2020", downloadId="ABCDEF"), movieId=None, movie=None)])
        tracked = T.arr_queue_ids({"radarr": (a, "radarr", "5.0")})
        self.assertIn("abcdef", tracked)
        ok, why, _ = T.qbit_check("qbit-remove-done", {"hash": "ABCDEF"}, {}, {"tracked": tracked})
        self.assertFalse(ok)
        self.assertIn("still has it in its queue", why)


class CutQueue(RV.Base):
    def setUp(self):
        RV.Base.setUp(self)
        self.model.c["queue_clean"] = {"min_hours": 0}
        T.write_json_atomic(T.state_path(self.model, "verified.json"), {"desired_hash": T.desired_hash(self.model)})

    run_clean = F.QueueClean.run_clean
    report = F.QueueClean.report

    def test_queue_clean_removes_nothing_from_a_cut_queue(self):
        self.radarr.queue = [F.blocked(i, "Caution: Found executable file with extension: '.exe'")
                             for i in range(1, 6)]
        with mock.patch.object(T, "QUEUE_PAGE", 2), mock.patch.object(T, "QUEUE_PAGES_MAX", 2):
            rc, out = self.run_clean(apply=True)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [], out)
        self.assertIn("more than this tool reads", out)
        self.assertTrue(all(r.get("held") and not r["act"] for r in self.report()["rows"]))
        rc, out = self.run_clean(apply=True)                                # read in full: removed
        self.assertEqual(len([w for w in self.radarr.writes if w[0] == "DELETE"]), 5, out)

    def test_queue_review_judges_nothing_from_a_cut_queue(self):
        self.radarr.queue = [F.qrec(i, f"M{i}") for i in range(1, 6)]
        with mock.patch.object(T, "QUEUE_PAGE", 2), mock.patch.object(T, "QUEUE_PAGES_MAX", 2), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(T.queue_review(self.model, "radarr", self.radarr, "radarr"), [])
        self.assertIn("nothing judged", out.getvalue())
        self.assertEqual(len(T.queue_review(self.model, "radarr", self.radarr, "radarr")), 5)


class SeedTargets(unittest.TestCase):
    snap = {"configured": True, "ok": True}
    ctx = {"private_indexers": {}}
    done = {"private": False, "progress": 1, "ratio": 0.1, "seeding_time": 60}

    def test_unreadable_indexers_keep_a_finished_torrent(self):
        class Down:
            def get(self, path):
                raise RuntimeError("HTTP 500")
        self.assertIsNone(T._seed_targets(Down()))
        why = T.torrent_keep_reason("Pub", self.done, self.snap, self.ctx, T.seed_targets_once(Down()))
        self.assertIn("seed target is unknown", why)

    def test_read_once_and_the_same_answer_every_time(self):
        calls = []

        class Up:
            def get(self, path):
                calls.append(path)
                return [{"name": "Pub", "fields": [{"name": "seedCriteria.seedRatio", "value": 1.0}]}]
        get = T.seed_targets_once(Up())
        self.assertEqual(get(), {"Pub": (1.0, None)})
        self.assertEqual(get(), {"Pub": (1.0, None)})        # a dict both times, not a list the second time
        self.assertEqual(calls, ["/indexer"])
        for _ in range(3):                                    # several finished torrents in one run
            self.assertEqual(T.torrent_keep_reason("Pub", self.done, self.snap, self.ctx, get),
                             "below the indexer's seed target")


class Addresses(unittest.TestCase):
    def test_api_path_added_once(self):
        for url in ("http://radarr:7878", "http://radarr:7878/", "http://radarr:7878/api/v3",
                    "http://radarr:7878/api/v3/", "http://radarr:7878/API/V3"):
            self.assertEqual(T.api_base(url), "http://radarr:7878/api/v3", url)
        self.assertEqual(T.api_base("http://h/radarr/api/v3"), "http://h/radarr/api/v3")

    def test_ipv6_hosts_in_brackets(self):
        self.assertEqual(T.url_host("fd00::10"), "[fd00::10]")
        self.assertEqual(T.url_host("[fd00::10]"), "[fd00::10]")
        self.assertEqual(T.url_host("192.168.1.10"), "192.168.1.10")
        self.assertEqual(T.url_host("tower.lan"), "tower.lan")


if __name__ == "__main__":
    unittest.main()
