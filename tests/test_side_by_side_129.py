"""1.2.9 (P3-1, P3-4): Why not and the Apps check send their reads ahead, each once. The answers stay the same. Offline."""
import collections, json, os, sys, threading, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402


class Counted:
    """a made-up app that counts what it is asked, and can hold one kind of question until others came too"""

    def __init__(self, mem, seen):
        self.__dict__.update(_mem=mem, _seen=seen)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._mem, name)

    def get(self, path):
        self._seen.append(path)
        return self._mem.get(path)


class ReadOnce(unittest.TestCase):
    def client(self, answers, **kw):
        """answers: {path: a list of what each ask gets; an exception is raised}"""
        got = []

        def get(path):
            got.append(path)
            a = answers[path].pop(0)
            if isinstance(a, BaseException):
                raise a
            return a
        c = types.SimpleNamespace(get=get, timeout=20, retry_waits=[], **kw)
        return T._ReadOnce(c), c, got

    def test_an_early_answer_is_the_answer(self):
        cli, _c, got = self.client({"/a": [[1]], "/b": [[2]]})
        cli.ahead(T.ReadAhead(2), "/a", "/a")
        self.assertEqual((cli.get("/a"), cli.get("/a"), cli.get("/b")), ([1], [1], [2]))
        self.assertEqual(sorted(got), ["/a", "/b"])

    def test_a_failed_early_read_is_that_reads_error(self):
        cli, _c, got = self.client({"/a": [RuntimeError("HTTP 500"), [1]]})
        cli.ahead(T.ReadAhead(1), "/a")
        with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
            cli.get("/a")
        self.assertEqual(got, ["/a"])                    # a page someone waits on: not asked twice for one answer
        self.assertEqual(cli.get("/a"), [1])             # the next one asks, as it did before

    def test_a_background_run_still_tries_again(self):
        cli, c, got = self.client({"/a": [TimeoutError("slow"), [1]]})
        c.retry_waits = [15]
        cli.ahead(T.ReadAhead(1), "/a")
        self.assertEqual((cli.get("/a"), got), ([1], ["/a", "/a"]))
        self.assertEqual(c.retry_waits, [15])

    def test_an_app_that_gives_no_answer_is_asked_ahead_once(self):
        cli, _c, got = self.client({p: [ConnectionError("gone")] for p in ("/a", "/b", "/c")})
        cli.ahead(T.ReadAhead(1), "/a", "/b", "/c")
        for p in ("/a", "/b", "/c"):
            self.assertRaises(ConnectionError, cli.get, p)
        self.assertEqual(got, ["/a"])

    def test_a_long_queue_keeps_its_longer_wait(self):
        waits, rows = [], [{"id": i} for i in range(2500)]

        class App:
            timeout = 20

            def get(self, path):
                waits.append(self.timeout)
                n = int(path.split("pageSize=")[1].split("&")[0])
                return {"totalRecords": len(rows), "records": rows[:n]}
        app = App()
        self.assertEqual(len(T.queue_read(T._ReadOnce(app), "radarr")["records"]), 2500)
        self.assertEqual(waits[0], 20)
        self.assertGreater(waits[1], 20)
        self.assertEqual(app.timeout, 20)

    def test_never_more_than_it_says_and_nothing_after_close(self):
        pool, lock, now, most, go = T.ReadAhead(3), threading.Lock(), [0], [0], threading.Event()

        def work():
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            go.wait(20)
            with lock:
                now[0] -= 1
        first = [pool.submit(work) for _ in range(3)]
        late = [pool.submit(work) for _ in range(5)]
        pool.close()
        go.set()
        for f in first:
            f.result(20)
        self.assertLessEqual(most[0], 3)
        self.assertTrue(first[0].done())
        self.assertFalse(any(f.done() for f in late))


    def test_at_most_so_many_for_one_app(self):
        """1.3.0: the Apps check sent one app four reads at once. Every job still runs, and no thread is left over"""
        pool, lock, now, most, done = T.ReadAhead(4, 2), threading.Lock(), collections.Counter(), collections.Counter(), []

        def work(app):
            with lock:
                now[app] += 1
                now["all"] += 1
                for k in (app, "all"):
                    most[k] = max(most[k], now[k])
            time.sleep(0.01)
            with lock:
                now[app] -= 1
                now["all"] -= 1
                done.append(app)
        jobs = [pool.submit(work, a, who=a) for a in ["one"] * 9 + ["two"] * 5 + ["three"]]
        for f in jobs:
            f.result(20)
        self.assertEqual(collections.Counter(done), {"one": 9, "two": 5, "three": 1})
        self.assertEqual((most["one"], most["two"]), (2, 2))
        self.assertIn(most["all"], (3, 4))
        for _ in range(200):
            if not pool.running:
                break
            time.sleep(0.01)
        self.assertEqual(pool.running, 0)
        alone = T.ReadAhead(3)                                    # no limit for each: as before
        self.assertEqual(alone.each, 3)

    def test_the_apps_check_sends_one_app_two(self):
        self.assertEqual(T.FLEET_AT_ONCE_EACH, 2)
        made, real = [], T.ReadAhead
        with mock.patch.object(T, "ReadAhead", lambda *a: made.append(a) or real(*a)), \
                mock.patch.object(T, "connect", lambda *a: {}), mock.patch.object(T, "banner", lambda *a: None), \
                mock.patch.object(T, "discover", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            T.cmd_fleet(types.SimpleNamespace(c={}, state_dir="/nowhere"), types.SimpleNamespace(only=None))
        self.assertEqual(made, [(T.FLEET_AT_ONCE, 2)])


class WhyNot(RV.Base):
    """its reads go out side by side, each once, and the answer is the same"""

    def setUp(self):
        super().setUp()
        self.model.c["sweep"] = {"skip_keep": True, "skip_specials": True}

    def test_each_read_once(self):
        for title in ("Fast Five", "e"):
            seen = {n: [] for n in self.clients}
            with mock.patch.object(T, "WHY_NOT_MAX", 99):
                T.why_not(self.model, {n: (Counted(c[0], seen[n]), *c[1:]) for n, c in self.clients.items()}, title)
            self.assertTrue(all(seen.values()))
            twice = {n: [p for p, k in collections.Counter(s).items() if k > 1] for n, s in seen.items()}
            self.assertEqual(twice, {n: [] for n in seen}, title)

    def test_whole_lists_a_few_at_once_and_the_others_let_go(self):
        """1.3.0: with many libraries only LISTS_AT_ONCE lists are read at a time, and one without a match is gone before
        the next is read, not when its turn comes: this lookup held them all"""
        lock, made, now, most, held = threading.Lock(), [], [0], [0], []
        many = {f"radarr{i}": self.clients["radarr"] for i in range(12)}
        self.model.c["instances"].update({n: dict(self.model.c["instances"]["radarr"]) for n in many})

        class Slow(Counted):
            def get(self, path):
                if path != "/movie":
                    return super().get(path)
                with lock:
                    now[0] += 1
                    most[0] = max(most[0], now[0])
                    held.append(sum("/movie" in c._got for c in made))
                time.sleep(0.02)
                with lock:
                    now[0] -= 1
                return super().get(path)
        real = T._ReadOnce
        with mock.patch.object(T, "_ReadOnce", type("R", (real,), {"__init__": lambda s, c: (
                real.__init__(s, c), made.append(s))[0]})):
            r = T.why_not(self.model, {n: (Slow(c[0], []), *c[1:]) for n, c in many.items()}, "No Such Title")
        self.assertEqual((r["errors"], r["titles"], len(held)), ([], [], 12))
        self.assertLessEqual(most[0], T.LISTS_AT_ONCE)
        self.assertGreater(most[0], 1)
        self.assertLess(max(held), T.LISTS_AT_ONCE)

    def test_every_library_is_asked_at_once(self):
        self.assertLessEqual(len(self.clients), T.LISTS_AT_ONCE)
        met = threading.Barrier(len(self.clients))

        class Waits(Counted):
            def get(self, path):
                if path in ("/movie", "/series"):
                    met.wait(20)                          # breaks (and the read fails) when they are asked in turn
                return super().get(path)
        r = T.why_not(self.model, {n: (Waits(c[0], []), *c[1:]) for n, c in self.clients.items()}, "Fast Five")
        self.assertEqual((r["errors"], len(r["titles"])), ([], 1))

    def test_a_list_with_no_match_is_let_go(self):
        made, real = [], T._ReadOnce
        with mock.patch.object(T, "_ReadOnce", lambda c: made.append(real(c)) or made[-1]):
            r = T.why_not(self.model, self.clients, "Fast Five")
        self.assertEqual([t["instance"] for t in r["titles"]], ["radarr"])
        self.assertEqual([p for c in made for p in c._got if p in ("/movie", "/series")], ["/movie"])

    def test_the_same_as_one_after_another(self):
        now = 1_800_000_000
        with mock.patch.object(T, "WHY_NOT_MAX", 99):
            new = T.why_not(self.model, self.clients, "e", now_ts=now)
            old = T._why_not(self.model, self.clients, "e", now_ts=now)
        self.assertGreater(len(new["titles"]), 3)
        self.assertEqual(json.dumps(new, sort_keys=True), json.dumps(old, sort_keys=True))


class Connect(unittest.TestCase):
    """the first question to each library"""
    DISC = {f"lib{i}": (f"http://h{i}/api/v3", "k") for i in range(4)}

    def ask(self, page, client, only=None):
        with mock.patch.object(T, "interactive", lambda: page), mock.patch.object(T, "Client", client), \
                mock.patch.object(T, "lib_skipped", lambda m, n, app=None: n == "lib3"):
            return {n: f() for n, f in T.probe_libraries(None, only, self.DISC, []).items()}

    def test_side_by_side_for_a_page(self):
        met = threading.Barrier(3)

        class C:
            def __init__(self, base, *a, **kw):
                self.base = base

            def get(self, path):
                met.wait(20)
                return self.base
        self.assertEqual(self.ask(True, C), {n: b for n, (b, _k) in self.DISC.items() if n != "lib3"})

    def test_a_background_run_asks_one_after_another(self):
        me = threading.get_ident()

        class C:
            def __init__(self, *a, **kw):
                pass

            def get(self, path):
                return threading.get_ident() == me
        self.assertEqual(self.ask(False, C, ["lib0", "lib2"]), {"lib0": True, "lib2": True})


class AppsCheck(RV.Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(T, "discover", lambda m: {})
        p.start()
        self.addCleanup(p.stop)

    def run_counted(self):
        seen = {n: [] for n in self.clients}
        real = dict(self.clients)
        clients = {n: (Counted(c[0], seen[n]), *c[1:]) for n, c in real.items()}
        with mock.patch.object(T, "connect", lambda *a, **kw: clients):
            self.run_cmd(T.cmd_fleet)
        with open(T.state_path(self.model, "fleet.json")) as fh:
            return seen, json.load(fh)

    def test_each_read_once(self):
        seen, rep = self.run_counted()
        self.assertEqual({n: [p for p, k in collections.Counter(s).items() if k > 1] for n, s in seen.items()},
                         {n: [] for n in seen})
        self.assertEqual(set(rep["instances"]) & set(seen), set(seen))

    def test_nothing_is_asked_that_was_not_asked_before(self):
        ahead, _rep = self.run_counted()
        with mock.patch.object(T._ReadOnce, "ahead", lambda *a: None):
            before, _rep = self.run_counted()
        for n in before:
            self.assertGreater(len(before[n]), 20)
            self.assertEqual(sorted(ahead[n]), sorted(before[n]), n)


if __name__ == "__main__":
    unittest.main()
