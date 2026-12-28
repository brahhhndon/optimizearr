"""1.2.9: pages and checks read each thing once, and only what they need. Counts of reads, never seconds. Offline."""
import datetime, gzip, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

NOW = datetime.datetime(2026, 12, 27, 12, 0)


class History(unittest.TestCase):
    """P1-2: Trends' history: a month that ended before the window isn't opened, one request reads a month once"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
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
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "sweep-history.jsonl"), "w") as fh:
            for k in range(2000, 0, -1):
                t = NOW - datetime.timedelta(minutes=30 * k)
                fh.write(json.dumps({"at": S.iso(t), "instance": "radarr", "id": k, "title": "T", "lane": "x264", "result": "searched"}) + "\n")
        seen, real = [], S.local_dt
        with mock.patch.object(S, "local_dt", lambda x: (seen.append(x), real(x))[1]):
            got = S.sweep_day_counts(d, NOW)
        self.assertEqual((got["searches"], got["hour"], got["lanes"]), (48, 2, {"x264": 48}))
        self.assertLess(len(seen), 200)


class Storage(unittest.TestCase):
    """P1-1: what Space hogs works out from the file list stays with that list, and goes with it"""
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}

    def setUp(self):
        self.svc = type("V", (), {})()
        self.svc.state_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.svc.state_dir, True)
        self.write(6)

    def write(self, n, at="2026-12-20T04:00:00"):
        rows = [{"lib": ("radarr", "sonarr")[k % 2], "app": ("radarr", "sonarr")[k % 2], "item": k + 1, "title": f"Example {k}",
                 "year": 2000, "season": 1, "path": f"/m/{k}.mkv", "codec": ("x265", "x264")[k % 3 == 0], "quality": "WEBDL-1080p",
                 "size": (k + 1) * 10 ** 9, "hours": 2} for k in range(n)]
        with gzip.open(os.path.join(self.svc.state_dir, T.STORAGE_FILES), "wt") as fh:
            json.dump({"at": at, "files": rows, "libs": None}, fh)

    def files(self):
        return S.Service.storage_files(self.svc)["files"]

    def page(self, files, q=None):
        """what the page works out from the list -> (its answers, how often each part was worked out)"""
        n, fns = {}, ("_storage_hog_rows", "_space_bars", "_storage_per_lib")

        def counted(name):
            real = getattr(S, name)
            return lambda *a: (n.update({name: n.get(name, 0) + 1}), real(*a))[1]
        with mock.patch.multiple(S, **{f: counted(f) for f in fns}):
            got = S.storage_hog_rows(files, q or {}, self.LIBS)
            out = (got, S.space_bars(files), S.storage_hogs_summary(files, self.LIBS),
                   S.storage_count_words(got[0], files, "file", "n"))
        return out, n

    def test_a_second_load_works_nothing_out_again(self):
        a, n = self.page(self.files())
        self.assertEqual(n, {"_storage_hog_rows": 1, "_space_bars": 1, "_storage_per_lib": 1})
        b, n = self.page(self.files())
        self.assertEqual((a, n), (b, {}))

    def test_a_new_list_is_worked_out_again(self):
        self.page(self.files())
        self.write(8, "2026-12-27T04:00:00")
        (got, *_), n = self.page(self.files())
        self.assertEqual((len(got[0]), n["_storage_hog_rows"]), (8, 1))

    def test_a_list_without_a_deleted_file_is_its_own(self):
        """after Delete this copy the page gets a shorter, plain list: never the kept answers"""
        files = self.files()
        self.page(files)
        (got, bars, *_), _n = self.page([r for r in files if r["item"] != 6])
        self.assertEqual((len(got[0]), sum(b["files"] for b in bars)), (5, 5))

    def test_each_filter_has_its_own_answer_and_few_are_kept(self):
        files = self.files()
        for q in ({}, {"lib": "radarr"}, {"by": "title"}, {"by": "season"}, {"sort": "title"}, {"q": "Example 3"}, {"show": "x264"}):
            kept = self.page(files, q)[0][0]
            self.assertEqual(kept, self.page(list(files), q)[0][0], q)
        self.assertLessEqual(sum(isinstance(k, tuple) for k in files.kept), S.HOG_KEPT)


if __name__ == "__main__":
    unittest.main()
