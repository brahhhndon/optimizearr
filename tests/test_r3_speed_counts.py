"""1.1.2 round 3: plain pages stay quick while Organize counts files. The cause found: the file counts' matching ran
in the page's own process (the warm-up after a start, after every audit and plan, and the Ladder count worker), so it
held Python's lock (the GIL) and every request waited behind it; each file a request opened or stat'ed then waited
its turn again. Now the matching is a read-only arrtool run of its own (`ladder-matches --out`), a GET works out the
page cache's key once (not once per cached value), reads each report file once and each job log only when it
changed. Call counts, never wall times (a shared machine).
Run: python3 -m unittest tests.test_r3_speed_counts -v"""
import http.client
import json
import os
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_r112_a_cache as A  # noqa: E402


class ArrtoolRunner:
    """the real Runner's run for the file counts (a real arrtool process), recording each run's name and argv"""
    def __init__(self):
        self.ran = []
        self.real = S.Runner([sys.executable, S.ARRTOOL])

    def run(self, name, args, log, should_abort=lambda: False):
        self.ran.append((name, list(args)))
        return self.real.run(name, args, log, should_abort)


class ByArrtool(A.Base):
    """the file counts as the real install makes them: the worker's matching is an arrtool run, never this process"""
    def setUp(self):
        super().setUp()
        self.svc.ladder_bg_inline = False
        self.runner = ArrtoolRunner()
        self.svc.runner = self.runner
        self.svc._ladder_by_arrtool = lambda: True
        self.queued = []
        self.svc._ladder_bg = lambda key, work: self.queued.append((key, work))

    def run_worker(self):
        while self.queued:
            self.queued.pop(0)[1]()

    def test_the_live_counts_are_matched_by_an_arrtool_run(self):
        with mock.patch("arrtool.ladder_file_matches", side_effect=AssertionError("matched in the page process")), \
                mock.patch.object(self.svc, "_files_snapshot", side_effect=AssertionError("snapshot read here")):
            v = self.svc.organizer_view("radarr")            # cold: the ladder at once, the counts queued
            self.assertTrue(v["now_counting"])
            self.run_worker()
        self.assertEqual([r[0] for r in self.runner.ran], ["file-counts"])
        argv = self.runner.ran[0][1]
        self.assertIn("ladder-matches", argv)
        self.assertIn("--library=radarr", argv)
        self.assertFalse(any(a.startswith("--apply") or a in ("--understood", "--confirmed") for a in argv))
        v = self.svc.organizer_view("radarr")
        self.assertFalse(v["now_counting"])
        self.expect(v, "radarr")                             # the same counts as a full pass in this process

    def test_a_staged_matching_change_is_counted_by_an_arrtool_run(self):
        self.svc.organizer_view("radarr")
        self.run_worker()
        self.svc.stage({"kind": "move", "group": "SEV", "tier": "qxr", "instance": "radarr"})
        with mock.patch("arrtool.ladder_file_matches", side_effect=AssertionError("matched in the page process")):
            v = self.svc.organizer_view("radarr")
            self.assertTrue(v["counting"])
            self.run_worker()
        self.assertEqual([r[0] for r in self.runner.ran], ["file-counts", "file-counts"])
        staged = self.runner.ran[1][1]
        self.assertTrue(any(a.startswith("--prior=") for a in staged))          # only the changed formats again
        cfg = staged[staged.index("--config") + 1]
        self.assertNotEqual(cfg, self.svc.config_path)        # the staged config, in a temp folder of its own
        self.assertFalse(os.path.exists(os.path.dirname(cfg)))                    # removed after the run
        v = self.svc.organizer_view("radarr")
        self.assertFalse(v["counting"])
        self.expect(v, "radarr", self.svc._organizer_staged()[0])

    def test_a_failed_run_is_said_not_retried_at_once(self):
        self.svc.runner = types.SimpleNamespace(run=lambda name, args, log, should_abort=None: (2, ["STOP: no"]))
        self.svc._ladder_bg = S.Service._ladder_bg.__get__(self.svc)
        self.svc.ladder_bg_inline = True                     # the worker's run right here
        with self.assertRaises(RuntimeError) as cm:
            self.svc._ladder_matches_run("radarr", "fp")
        self.assertIn("exit 2", str(cm.exception))


class Command(A.Base):
    def test_ladder_matches_writes_what_the_page_would_match(self):
        model = self.svc.load_model()
        b = T.Builder(model, "sonarr")
        R = b.build()
        want = T.ladder_file_matches(model, "sonarr", self.files["sonarr"], built=(b, R))
        out = os.path.join(self.svc.state_dir, "m.json")
        r = subprocess.run([sys.executable, S.ARRTOOL] + self.svc.flags() +
                           ["ladder-matches", "--library=sonarr", f"--out={out}", f"--state-dir={self.svc.state_dir}"],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out) as fh:
            got = T.ladder_matches_from_json(json.load(fh))
        self.assertEqual((got["fp"], got["sets"], got["files"], got["specs"]),
                         (want["fp"], want["sets"], want["files"], want["specs"]))

    def test_the_json_shape_round_trips_and_refuses_another(self):
        m = {"fp": "x", "specs": {"A": "[]"}, "app": "radarr", "sets": [frozenset({"A", "B"}), frozenset()],
             "files": [(0, "1080p"), (1, "")], "of": 2}
        back = T.ladder_matches_from_json(json.loads(json.dumps(T.ladder_matches_to_json(m))))
        self.assertEqual(back, m)
        for bad in ({}, {"sets": [], "files": [[0, "p"]], "specs": {}}, {"sets": ["a"], "files": [], "specs": {}},
                    {"sets": [[]], "files": [[True, "p"]], "specs": {}}):
            with self.assertRaises(ValueError):
                T.ladder_matches_from_json(bad)

    def test_it_is_listed_as_read_only(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "commands.md")) as fh:
            row = next(x for x in fh if x.startswith("| `ladder-matches "))
        self.assertIn("Reads (offline)", row)


class Worker(A.Base):
    def test_a_queue_left_without_a_worker_starts_one_again(self):
        self.svc.ladder_bg_inline = False
        ran = []
        with self.svc._view_lock():
            self.svc.ladder_bg_queue["k"] = lambda: ran.append("k")      # stranded: no worker
            self.svc._ladder_bg_thread = None
        self.svc._ladder_bg("k", lambda: ran.append("again"))
        for _ in range(100):
            if ran:
                break
            time.sleep(0.02)
        self.assertEqual(ran, ["k"])

    def test_a_key_queued_as_the_worker_ends_is_counted(self):
        self.svc.ladder_bg_inline = False
        ran, go = [], threading.Event()

        def first():
            ran.append(1)
            go.wait(5)
        self.svc._ladder_bg("a", first)
        time.sleep(0.05)
        go.set()
        for i in range(30):                                  # keys arriving while the worker winds down
            self.svc._ladder_bg(("b", i), lambda i=i: ran.append(("b", i)))
            time.sleep(0.003)
        for _ in range(200):
            with self.svc._view_lock():
                idle = self.svc._ladder_bg_thread is None and not self.svc.ladder_bg_queue
            if idle and len(ran) == 31:
                break
            time.sleep(0.02)
        self.assertEqual(len(ran), 31)                       # none dropped
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "02_service.py")) as fh:
            self.assertNotIn("q.clear()", fh.read())         # a queued key is never thrown away


class OncePerRequest(A.Base):
    def scans(self):
        n = [0]
        real = os.scandir

        def counted(p):
            n[0] += 1
            return real(p)
        return n, mock.patch("os.scandir", side_effect=counted)

    def test_page_state_key_is_worked_out_once_a_get(self):
        n, p = self.scans()
        with p:
            self.svc.page_state_key()
            one = n[0]
            self.assertGreater(one, 0)
            S.Service.page_request_begin()
            try:
                keys = {self.svc.page_state_key() for _ in range(5)}
                self.assertEqual(n[0], 2 * one)              # once for the request, not five times
                self.assertEqual(len(keys), 1)
                self.svc.page_changed()                      # a change the request made itself: worked out again
                self.assertNotIn(self.svc.page_state_key(), keys)
                self.assertEqual(n[0], 3 * one)
            finally:
                S.Service.page_request_end()
            self.svc.page_state_key()
            self.svc.page_state_key()
            self.assertEqual(n[0], 5 * one)                  # outside a request: every time, as before

    def test_reports_and_the_config_check_once_a_get(self):
        with open(os.path.join(self.svc.state_dir, S.REPORTS["queue"]), "w") as fh:
            json.dump({"at": "2026-12-21T04:00:00", "rows": []}, fh)
        opened = []
        real = S.Service._read_text
        with mock.patch.object(S.Service, "_read_text", side_effect=lambda p: (opened.append(p), real(p))[1]), \
                mock.patch("os.stat", side_effect=os.stat) as st:
            S.Service.page_request_begin()
            try:
                for _ in range(4):
                    self.svc.report("queue")
                    self.svc.verify_stale()
                stats = st.call_count
                self.svc.report("queue")["rows"].append("changed by one caller")
                self.assertEqual(self.svc.report("queue")["rows"], [])     # each caller its own copy
            finally:
                S.Service.page_request_end()
            self.assertEqual(len(opened), 1)
            self.svc.report("queue")
            self.svc.report("queue")
        self.assertEqual(len(opened), 3)                     # after the request: read each time again
        self.assertLessEqual(stats, 6)                       # verify_stale's five stats, once

    def test_a_get_through_the_server_works_the_key_out_once(self):
        self.svc.page_cache = True
        srv = S.make_server(self.svc, 0, "127.0.0.1")
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]

        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            c.request("GET", path, headers={"Host": f"127.0.0.1:{port}"})
            r = c.getresponse()
            r.read()
            c.close()
            return r.status
        get("/")
        calls, scans = [], []
        real_key, real_scan = S.Service.page_state_key, os.scandir
        sd = os.path.abspath(self.svc.state_dir)
        with mock.patch.object(S.Service, "page_state_key", autospec=True,
                               side_effect=lambda s: (calls.append(1), real_key(s))[1]), \
                mock.patch("os.scandir", side_effect=lambda p: (scans.append(1) if os.path.abspath(p) == sd
                                                                else None, real_scan(p))[1]):
            for path in ("/", "/fix", "/changes"):
                calls.clear()
                scans.clear()
                self.assertEqual(get(path), 200, path)
                self.assertGreaterEqual(len(calls), 2, path)    # the page asks for the key more than once...
                self.assertEqual(len(scans), 1, path)           # ...and the state folder is scanned once


class Logs(A.Base):
    def test_status_reads_a_job_log_only_when_it_changed(self):
        d = os.path.join(self.svc.state_dir, "logs")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "audit.log"), "w") as fh:
            fh.write("AUDIT: one\n")
        with mock.patch.object(S, "tail", side_effect=S.tail) as t:
            self.svc.status()
            first = t.call_count
            self.svc.status()
            self.assertEqual(t.call_count, first)            # nothing changed: no log read again
            with open(os.path.join(d, "audit.log"), "a") as fh:
                fh.write("AUDIT: two, a longer line\n")
            st = self.svc.status()
            self.assertEqual(t.call_count, first + 1)
        self.assertIn("AUDIT: two, a longer line", st["jobs"]["audit"]["log"])

    def test_the_log_stream_is_never_a_slow_page(self):
        svc = self.svc
        for path, logged in (("/ui/api/log-stream?job=audit", False), ("/ui/api/pulse", True)):
            h = types.SimpleNamespace(path=path, command="GET", service=svc)
            S.Handler._log_slow(h, 59.0)
            try:
                with open(os.path.join(svc.state_dir, "logs", "service.log")) as fh:
                    text = fh.read()
            except OSError:
                text = ""
            self.assertEqual(path.split("?")[0] in text, logged, path)


class Extras(A.Base):
    def test_an_unmatched_download_is_named_by_its_release(self):
        with open(os.path.join(self.svc.state_dir, S.REPORTS["queue"]), "w") as fh:
            json.dump({"at": "2026-12-21T04:00:00", "rows": [
                {"instance": "radarr", "category": "needs_you", "title": None, "release": "Some.Release.2025-GRP",
                 "downloadId": "d1", "detail": "unknown movie"},
                {"instance": "radarr", "category": "needs_you", "title": "?", "downloadId": "d2", "detail": "x"}]}, fh)
        items = [i for i in self.svc.fix_items() if i["area"] == "queue"]
        whats = sorted(i["what"] for i in items)
        self.assertEqual(whats, ["Some.Release.2025-GRP", "Unmatched download"])

    def test_a_page_command_forgets_the_title_page_answer(self):
        self.svc._lookup_cache = {("title", "radarr", 5, False): (0, {}), ("title", "radarr", 6, False): (0, {}),
                                  ("why", "x"): (0, {})}
        ok = types.SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "message": "sent"}) + "\n", stderr="")
        self.svc.act_runner = lambda *a, **k: ok
        with mock.patch.object(self.svc, "act_args", return_value=(["act", "--do=search"], "k")):
            self.svc.act({"do": "search", "instance": "radarr", "item": "5"})
        self.assertEqual(sorted(self.svc._lookup_cache), [("title", "radarr", 6, False)])
        self.svc._lookup_cache = {("title", "radarr", 5, False): (0, {})}
        read = next(iter(S.ACT_READS))
        with mock.patch.object(self.svc, "act_args", return_value=(["act", f"--do={read}"], "k2")):
            try:
                self.svc.act({"do": read, "instance": "radarr", "item": "5"})
            except (RuntimeError, ValueError):
                pass
        self.assertIn(("title", "radarr", 5, False), self.svc._lookup_cache)   # a read forgets nothing


if __name__ == "__main__":
    unittest.main()
