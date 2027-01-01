"""1.2.9: pages and checks read each thing once, and only what they need. Counts of reads, never seconds. Offline."""
import contextlib, datetime, gzip, io, json, os, shutil, sys, tempfile, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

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
        seen, real = [], json.loads
        with mock.patch.object(json, "loads", lambda x, *a, **kw: (seen.append(x), real(x, *a, **kw))[1]):
            got = S.sweep_day_counts(d, NOW)
        self.assertEqual((got["searches"], got["hour"], got["lanes"]), (48, 2, {"x264": 48}))
        self.assertLess(len(seen), 200)

    def test_a_history_that_cant_be_read_is_not_zero(self):
        """1.3.1 (P6): no file yet is 0; one that can't be read, or a damaged row of that day, is not known"""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p, none = os.path.join(d, "sweep-history.jsonl"), {"searches": None, "grabs": None, "hour": None, "lanes": None}
        self.assertEqual(S.sweep_day_counts(d, NOW)["searches"], 0)
        row = lambda h: json.dumps({"at": S.iso(NOW - datetime.timedelta(hours=h)), "lane": "x264", "result": "searched"}) + "\n"   # noqa: E731

        def got(text):
            with open(p, "w") as fh:
                fh.write(text)
            return S.sweep_day_counts(d, NOW)
        self.assertEqual(got(row(30) + row(2))["searches"], 1)
        self.assertEqual(got("damaged\n" + row(30) + row(2))["searches"], 1)            # older than the day: no matter
        self.assertEqual(got(row(30) + row(2) + '{"at": "20')["searches"], 1)            # a line being written right now
        self.assertEqual(got(row(30) + "\0\0\0\n" + row(2)), none)
        self.assertEqual(got(row(30) + row(3).replace(S.iso(NOW)[:4], "x", 1) + row(2)), none)
        os.remove(p)
        os.mkdir(p)
        self.assertEqual(S.sweep_day_counts(d, NOW), none)

    def test_the_pages_say_not_known(self):
        st = {"sweep": {"enabled": True, "state": "running", "reason": ""}, "sweep_day": {"searches": None, "lanes": None}, "jobs": {}, "guards": []}
        self.assertIn("<td class=num>not known</td>", S.render_sweep_task(st))
        self.assertIn("can't be counted", S.render_sweep_block(st))
        self.assertIn("searches in 24 h: not known", S.status_tiles(st))


class Storage(unittest.TestCase):
    """P1-1: what Space hogs works out from the file list stays with that list, and goes with it"""
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}

    def setUp(self):
        self.svc = type("V", (), {"_storage_files_read": S.Service._storage_files_read})()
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


class OneBuild(C.ServiceBase):
    """P5-1 and P5-3: To fix's list is built once for everyone who asks, and never kept as newer than it is"""

    def setUp(self):
        super().setUp()
        self.svc = self.service()
        self.svc.page_cache = True
        self.file = os.path.join(self.svc.state_dir, "fleet.json")
        self.put("old")
        self.addCleanup(S.Service.page_request_end)

    def put(self, word):
        with open(self.file + ".tmp", "w") as fh:
            fh.write(word)
        os.replace(self.file + ".tmp", self.file)

    def read(self):
        with open(self.file) as fh:
            return fh.read()

    def test_two_at_once_build_it_once(self):
        built, inside, go = [], threading.Event(), threading.Event()

        def build():
            built.append(1)
            inside.set()
            go.wait(20)
            return "list"
        got = []
        ts = [threading.Thread(target=lambda: got.append(self.svc.page_memo("x", build)), daemon=True) for _ in range(4)]
        ts[0].start()
        self.assertTrue(inside.wait(20))
        waits, real = [], threading.Event.wait

        def wait(ev, timeout=None):                     # each of the other three says that it waits for the first
            if timeout == S.PAGE_BUILD_WAIT:
                waits.append(1)
                if len(waits) == 3:
                    go.set()
            return real(ev, timeout)
        with mock.patch.object(threading.Event, "wait", wait):
            for t in ts[1:]:
                t.start()
            for t in ts:
                t.join(30)
        self.assertEqual((got, len(built)), (["list"] * 4, 1))

    def test_a_build_that_fails_is_not_the_others_answer(self):
        def bad():
            raise OSError("no")
        with self.assertRaises(OSError):
            self.svc.page_memo("x", bad)
        got = []                                         # another request, another thread: it must not wait for the failed one
        t = threading.Thread(target=lambda: got.append(self.svc.page_memo("x", lambda: "good")), daemon=True)
        t.start()
        t.join(20)
        self.assertEqual(got, ["good"])

    def test_a_half_written_file_changes_nothing(self):
        built = []
        self.svc.page_memo("x", lambda: built.append(1))
        with open(os.path.join(self.svc.state_dir, "fleet.json.123.tmp"), "w") as fh:
            fh.write("half")
        self.svc.page_memo("x", lambda: built.append(1))
        self.assertEqual(len(built), 1)

    def test_what_was_read_before_a_change_is_not_kept_as_new(self):
        """a page read a report, a job then wrote a newer one, and only then the page asked for To fix's list"""
        for first in ("once", "history"):
            self.put("old")
            S.Service.page_request_begin()
            if first == "once":
                read = lambda: self.svc._req_once(("r", self.file), self.read)         # noqa: E731
            else:
                read = lambda: S._PAGE_REQ.memo.setdefault("history", {}).setdefault("k", self.read())   # noqa: E731
            read()
            self.put("new " + first)
            self.svc.page_memo("list", read)
            S.Service.page_request_end()
            S.Service.page_request_begin()
            self.assertEqual(self.svc.page_memo("list", read), "new " + first)
            S.Service.page_request_end()

    def test_a_page_that_takes_long_builds_it_once(self):
        built = []
        with mock.patch.object(S, "PAGE_CACHE_MAX_AGE", -1):                     # everything is too old at once
            for want in (1, 2):                                                  # and the next request makes its own
                S.Service.page_request_begin()
                for _ in range(3):
                    self.svc.page_memo("slow", lambda: built.append(1) or "x")
                S.Service.page_request_end()
                self.assertEqual(len(built), want)

    def test_a_slow_answer_does_not_replace_a_newer_one(self):
        def slow():
            was = self.read()
            self.put("new")
            t = threading.Thread(target=lambda: self.svc.page_memo("x", self.read), daemon=True)
            with mock.patch.object(S, "PAGE_BUILD_WAIT", 0):          # the newer request doesn't wait for this one
                t.start()
                t.join(20)
            return was
        self.svc.page_memo("x", slow)
        built = []
        self.assertEqual(self.svc.page_memo("x", lambda: built.append(1)), "new")
        self.assertEqual(built, [])


class SearchStart(unittest.TestCase):
    """P7-2: a start of the upgrade search that finds nothing new leaves its big files as they are"""
    DAY = 86400

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.model = type("M", (), {"state_dir": self.dir, "c": {}, "protected": lambda s, n: False,
                                    "inst": lambda s, n: {"mode": "tiered", "app": "radarr"}})()
        self.now = time.time()
        self.asked, self.recs, self.down = [], [self.rec(1, "grabbed", 2), self.rec(2, "downloadFolderImported", 1)], False
        self.wrote = []
        real = T.write_text_atomic
        for p in (mock.patch.object(T, "history_since", self.since), mock.patch.object(T, "sweep_protected", lambda m, sw: set()),
                  mock.patch.object(T, "write_text_atomic", lambda p, t: (self.wrote.append(os.path.basename(p)), real(p, t))[1])):
            p.start()
            self.addCleanup(p.stop)

    def rec(self, i, kind, ago):
        return {"id": i, "eventType": kind, "movieId": 7, "downloadId": "ab", "sourceTitle": "Example",
                "date": T.utc_from_ts(self.now - ago * self.DAY).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "data": {"customFormatScore": "100", "releaseSource": "Rss", "fileId": str(i)}}

    def since(self, cli, since, kinds, **kw):
        self.asked.append(since)
        if self.down:
            raise OSError("down")
        return [r for r in self.recs if r["date"] >= since]

    def read(self, later=0):
        self.wrote.clear()
        return T.read_provenance(self.model, {"radarr": (None, "radarr", "5")}, {}, now_ts=self.now + later)

    def read_to(self):
        return T._iso_ts(T.load_provenance(self.model)["radarr"]["read_to"])

    def test_nothing_new_writes_only_how_far_it_read(self):
        a = self.read()
        self.assertEqual(self.wrote, [T.PROV_FILE])
        b = self.read(3600)
        self.assertEqual((b, self.wrote), (a, [T.PROV_READ_FILE]))
        self.assertAlmostEqual(self.read_to(), self.now + 3600, delta=1)       # as if the big file had been written
        self.recs.append(self.rec(3, "downloadFolderImported", 0))
        self.assertNotEqual(self.read(7200), a)
        self.assertEqual(self.wrote, [T.PROV_FILE])
        self.assertAlmostEqual(self.read_to(), self.now + 7200, delta=1)

    def test_a_file_put_back_is_read_on_from_its_own_time(self):
        """an older copy put back hasn't read as far as the small file says: nothing in between may be lost"""
        self.read()
        p = os.path.join(self.dir, T.PROV_FILE)
        with open(p) as fh:
            old = fh.read()
        self.recs.append(self.rec(3, "downloadFolderImported", 0))
        self.read(10 * self.DAY)
        self.read(11 * self.DAY)
        with open(p, "w") as fh:
            fh.write(old)
        self.assertAlmostEqual(self.read_to(), self.now, delta=1)
        self.assertIn(3, [r[2 + 1] for r in self.read(12 * self.DAY)["radarr"]["7"]])

    def test_a_clock_that_ran_ahead(self):
        """its date must not win over the right one: a file picked by hand meanwhile would never be learned, so never held"""
        self.read()
        self.recs.append(self.rec(3, "downloadFolderImported", 0))
        self.read(30 * self.DAY)                                     # wrong by a month, and written with something new
        self.read(self.DAY)
        self.assertEqual(self.wrote, [T.PROV_FILE])
        self.assertAlmostEqual(self.read_to(), self.now + self.DAY, delta=1)
        self.recs.append(self.rec(4, "downloadFolderImported", -10))              # ten days from now
        for day in (11, 31, 32):
            self.assertIn(4, [r[3] for r in self.read(day * self.DAY)["radarr"]["7"]], day)

    def test_a_damaged_small_file_and_an_app_that_is_down(self):
        self.read()
        for bad in ("{", "[]", '{"of": 1}', '{"of": null, "read_to": 5}'):
            with open(os.path.join(self.dir, T.PROV_READ_FILE), "w") as fh:
                fh.write(bad)
            self.assertAlmostEqual(self.read_to(), self.now, delta=1)
        self.down = True
        self.assertTrue(self.read(self.DAY)["radarr"])
        self.assertEqual(self.wrote, [])
        self.assertAlmostEqual(self.read_to(), self.now, delta=1)              # not read, so not said to be

    def test_the_same_target_list_gets_only_its_time(self):
        row = {"instance": "radarr", "app": "radarr", "id": 1, "title": "Example, the second \u00e9", "season": "", "gbh": 2,
               "lane": "x264", "gain": 5, "reason": "x", "skip": ""}
        p = T.write_sweep_targets(self.model, {"x264": [row]})
        os.utime(p, (1, 1))
        self.wrote.clear()
        T.write_sweep_targets(self.model, {"x264": [row]})
        self.assertEqual(self.wrote, [])
        self.assertGreater(os.path.getmtime(p), self.now - 60)                   # the pages say when it was made
        T.write_sweep_targets(self.model, {"x264": [dict(row, skip="held")]})
        self.assertEqual(self.wrote, ["sweep-targets.csv"])

    def test_the_search_history_is_cut_once_a_day_not_at_each_start(self):
        p = os.path.join(self.dir, "sweep-history.jsonl")

        def put(*days, tail=""):
            with open(p, "w") as fh:
                for d in days:
                    fh.write(json.dumps({"at": T.utc_from_ts(self.now - d * self.DAY).strftime("%Y-%m-%dT%H:%M:%SZ"), "id": d}) + "\n")
                fh.write(tail)
            self.wrote.clear()
            T.prune_sweep_history(self.model)
            with open(p) as fh:
                return self.wrote != [], [json.loads(x)["id"] for x in fh]
        n = T.SWEEP_HISTORY_DAYS
        self.assertEqual(put(n - 1, 1), (False, [n - 1, 1]))
        self.assertEqual(put(n + .5, 1), (False, [n + .5, 1]))
        self.assertEqual([r["id"] for r in T.load_sweep_history(p)], [1])          # a reader never sees it
        self.assertEqual(put(n + 1.5, n + .5, 1), (True, [1]))
        self.assertEqual(put(1, tail="{half\n"), (True, [1]))


class WantedApp:
    """a made-up Radarr: its first list waits until every other library's was asked too"""
    write_block = None

    def __init__(self, met):
        self.met, self.lock, self.open, self.most = met, threading.Lock(), 0, 0

    def get(self, path):
        with self.lock:
            self.open += 1
            self.most = max(self.most, self.open)
        try:
            if "/wanted/missing" in path:
                self.met.wait(20)                # breaks (and the read fails) when they are asked one after another
            return [] if "/calendar" in path or "/qualityprofile" in path else {"totalRecords": 3, "records": []}
        finally:
            with self.lock:
                self.open -= 1


class Wanted(unittest.TestCase):
    """P3-3: Wanted reads its libraries side by side; one that is down stays on its own"""

    def test_side_by_side(self):
        libs = ["radarr", "radarr-4k", "radarr-kids", "down", "wrong"]
        met = threading.Barrier(3)
        apps = {n: WantedApp(met) for n in libs[:3]}

        def connect(m, only):
            m.connect_urls = {only[0]: "x"}
            if only[0] == "down":
                T.die("down: not reachable")
            if only[0] == "wrong":
                raise ValueError("odd")
            return {only[0]: (apps[only[0]], "radarr", "6")}
        model = type("M", (), {"c": {"instances": {}}, "inst": lambda s, n: {"app": "radarr"}})()
        args = type("A", (), {"all": True, "libs": ",".join(libs), "no_collections": True})()
        said = io.StringIO()
        with mock.patch.object(T, "connect", connect), contextlib.redirect_stdout(said):
            self.assertEqual(T.cmd_wanted(model, args), 0)
        got = json.loads(said.getvalue().splitlines()[-1])["libraries"]
        self.assertEqual(list(got), libs)
        for n in libs[:3]:
            self.assertEqual((got[n]["missing"]["total"], got[n]["cutoff"]["total"], got[n]["errors"]), (3, 3, []))
            self.assertLessEqual(apps[n].most, 2)
        self.assertEqual((got["down"]["error"], got["wrong"]["error"]), ("down: not reachable", "ValueError: odd"))
        self.assertFalse(hasattr(model, "connect_urls"))                      # each read had a model of its own

    def test_two_at_once_when_each_looks_the_server_over(self):
        """ssh-discovery: every library opens a session and searches the folders"""
        now, most, lock = [0], [0], threading.Lock()

        def read(m, n, *a):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            time.sleep(0.02)
            with lock:
                now[0] -= 1
            return {"instance": n}
        model = type("M", (), {"c": {"instances": {}, "connection": {"method": "ssh-discovery"}}, "inst": lambda s, n: {"app": "radarr"}})()
        args = type("A", (), {"all": True, "libs": ",".join(f"radarr-{i}" for i in range(8)), "no_collections": True})()
        with mock.patch.object(T, "wanted_read", read), contextlib.redirect_stdout(io.StringIO()):
            T.cmd_wanted(model, args)
        self.assertEqual(most[0], 2)


if __name__ == "__main__":
    unittest.main()
