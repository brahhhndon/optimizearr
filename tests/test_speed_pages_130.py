"""1.3.0: the Storage list and Status' numbers are worked out once for every tab, and never shown as newer than they are.
Offline."""
import gc, json, os, sys, tempfile, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_viewer_rollback as OX  # noqa: E402


class StorageList(unittest.TestCase):
    def setUp(self):
        self.svc = S.Service.__new__(S.Service)
        self.svc.state_dir = self.make()
        with open(os.path.join(self.svc.state_dir, S.arrtool.STORAGE_FILES), "w") as fh:
            fh.write("{}")

    def make(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return d.name

    def test_two_tabs_read_the_list_once_and_the_collector_rests_meanwhile(self):
        reads, go = [], threading.Event()

        def read(sd):
            reads.append(gc.isenabled())
            go.wait(20)
            return {"at": "", "files": [{"lib": "movies", "size": 1, "hours": 1}], "libs": None}
        got = []
        with mock.patch.object(S.arrtool, "read_storage_files", read):
            tabs = [threading.Thread(target=lambda: got.append(self.svc.storage_files())) for _ in range(3)]
            for t in tabs:
                t.start()
            time.sleep(0.2)
            go.set()
            for t in tabs:
                t.join(20)
        self.assertEqual(reads, [False])
        self.assertTrue(gc.isenabled())
        self.assertEqual(len(got), 3)
        self.assertTrue(all(g is got[0] for g in got))

    def test_the_collector_runs_again_after_a_failed_read(self):
        with mock.patch.object(S.arrtool, "read_storage_files", side_effect=MemoryError), self.assertRaises(MemoryError):
            self.svc.storage_files()
        self.assertTrue(gc.isenabled())
        with mock.patch.object(S.arrtool, "read_storage_files", return_value=None):
            self.assertIsNone(self.svc.storage_files())              # and the next tab isn't held up


class StatusPage(OX.Base):
    def setUp(self):
        super().setUp()
        self.go()
        self.svc.page_cache = True
        st = S.statedb.get(self.svc.state_dir)                       # held open, as the service's start does (test_server_speed)
        if st is not None:
            self.addCleanup(st.close)
        self.built, real = [], self.svc.status

        def status():
            self.built.append(1)
            return real()
        p = mock.patch.object(self.svc, "status", status)
        p.start()
        self.addCleanup(p.stop)
        self.page()
        self.page()                                                   # the first look notes how far Setup is: that is news
        self.built.clear()

    def page(self):
        code, body, _ = self.req("GET", "/?stay=1", self.html())
        self.assertEqual(code, 200)
        return body.decode()

    def test_one_look_for_every_tab(self):
        self.page()
        self.page()
        self.assertEqual(self.built, [])

    def test_anything_new_is_shown_at_once(self):
        def job():
            with self.svc.lock:
                self.svc.jobs["audit"] = {"last": "2026-12-06T04:00:00", "rc": 1}

        def problem():
            with self.svc.lock:
                self.svc.problems["made-up"] = {"since": "2026-12-06T04:00:00", "msg": "A made-up problem"}

        def report():
            with open(os.path.join(self.svc.state_dir, "fleet.json"), "w") as fh:
                json.dump({"at": "2026-12-06T04:00:00", "instances": {}}, fh)

        def press():
            with S._PAGE_MEMO_LOCK:
                self.svc._page_gen = getattr(self.svc, "_page_gen", 0) + 1

        def estimate():                                               # an open page loads again when it starts (pulse_state)
            self.svc.simulate_running = not getattr(self.svc, "simulate_running", False)
        for change in (job, problem, report, press, estimate):
            self.built.clear()
            change()
            self.page()
            self.assertTrue(self.built, change.__name__)
            self.page()

    def test_it_is_never_older_than_every_other_kept_value(self):
        with mock.patch.object(S, "PAGE_CACHE_MAX_AGE", 0.05):
            time.sleep(0.1)
            self.page()
        self.assertTrue(self.built)

    def test_the_api_and_the_checks_before_a_write_read_for_themselves(self):
        for _ in range(2):
            self.built.clear()
            self.assertEqual(self.req("GET", "/api/status", self.html())[0], 200)
            self.assertTrue(self.built)
        users = [ln for f in _testenv.service_files() for ln in _testenv.read(f).splitlines() if '"status_page"' in ln]
        self.assertEqual(len(users), 1)

    def test_a_page_never_changes_the_kept_look(self):
        got = self.svc.page_memo("status_page", self.svc.status, S._page_copy)
        got["jobs"].clear()
        self.assertTrue(self.svc.page_memo("status_page", self.svc.status, S._page_copy)["jobs"])


if __name__ == "__main__":
    unittest.main()
