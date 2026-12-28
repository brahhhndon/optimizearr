"""1.2.9: pages and checks read each thing once, and only what they need. Counts of reads, never seconds. Offline."""
import datetime, json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

NOW = datetime.datetime(2026, 12, 27, 12, 0)


class History(unittest.TestCase):
    """P1-2: Trends' history: a month that ended before the window isn't opened, one request reads a month once"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        os.mkdir(os.path.join(self.dir, "history"))
        for ago in range(400, -1, -1):
            t = NOW - datetime.timedelta(days=ago)
            with open(os.path.join(self.dir, "history", f"{t:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps({"at": S.iso(t), "instance": "radarr", "files": ago, "codec": {"x265": 1}}) + "\n")
        self.addCleanup(setattr, S._PAGE_REQ, "memo", getattr(S._PAGE_REQ, "memo", None))
        S._PAGE_REQ.memo = None

    def reads(self, *days, memo=None):
        """the months read for these windows, in order"""
        seen, real = [], S._history_month
        S._PAGE_REQ.memo = memo
        with mock.patch.object(S, "_history_month", lambda d, f: (seen.append(f[:7]), real(d, f))[1]):
            rows = [S.load_history(self.dir, n, NOW) for n in days]
        S._PAGE_REQ.memo = None
        return seen, rows

    def test_only_the_months_needed(self):
        seen, (rows,) = self.reads(30)
        self.assertEqual(seen, ["2026-11", "2026-12"])
        self.assertEqual([r["files"] for r in rows], list(range(30, -1, -1)))

    def test_a_zone_at_the_edge_of_a_month_is_not_lost(self):
        """a line written as UTC on the 1st can be the month before here: the file before is opened too"""
        with open(os.path.join(self.dir, "history", "2026-11.jsonl"), "a") as fh:
            fh.write(json.dumps({"at": "2026-12-01T00:30:00", "instance": "edge"}) + "\n")
        _seen, (rows,) = self.reads(26.5)
        self.assertIn("edge", [r["instance"] for r in rows])

    def test_a_request_reads_a_month_once(self):
        seen, rows = self.reads(90, 30, 35, 98, memo={})
        self.assertEqual(sorted(seen), sorted(set(seen)))
        self.assertEqual([len(r) for r in rows], [91, 31, 36, 99])

    def test_what_one_reader_changes_the_next_does_not_see(self):
        _seen, (a, b) = self.reads(30, 30, memo={})
        a[0]["files"] = "changed"
        self.assertEqual(b[0]["files"], 30)


class Searches(unittest.TestCase):
    """P1-2: the 24-hour count stops at the first search older than a day"""

    def test_it_stops_there(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d, True)
        with open(os.path.join(d, "sweep-history.jsonl"), "w") as fh:
            for k in range(2000, 0, -1):
                t = NOW - datetime.timedelta(minutes=30 * k)
                fh.write(json.dumps({"at": S.iso(t), "instance": "radarr", "id": k, "title": "T", "lane": "x264", "result": "searched"}) + "\n")
        seen, real = [], S.local_dt
        with mock.patch.object(S, "local_dt", lambda x: (seen.append(x), real(x))[1]):
            got = S.sweep_day_counts(d, NOW)
        self.assertEqual((got["searches"], got["hour"], got["lanes"]), (48, 2, {"x264": 48}))
        self.assertLess(len(seen), 200)


if __name__ == "__main__":
    unittest.main()
