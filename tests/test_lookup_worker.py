"""1.1.2: the page's lookups (a title page, Explain, Why not, a Wanted page) go to one long-lived, read-only
`arrtool.py lookup-worker` process (owner-approved 2026-12-21), so each one no longer pays Python's start and
arrtool's import. These tests hold what makes that safe: the worker answers ONLY its fixed read list with checked
fields (every other command, field and shape is refused and never run), its answers are byte for byte what the
one-shot run prints, one worker serves many lookups, and it is started again when the config, the saved keys or the
code change, after LOOKUP_WORKER_MAX requests or its idle time. A worker that can't answer falls back to the
one-shot run. Real arrtool processes against a fake Radarr and Sonarr (tests/_fakearr.py).
Run: python3 -m unittest tests.test_lookup_worker -v"""
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import _fakearr as F  # noqa: E402
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

ENVS = ("FAKEARR_RADARR_API_KEY", "FAKEARR_SONARR_API_KEY")


def untimed(x):
    """an answer without title-info's own timings ("reads": 1.1.3, for the slow-page log): two runs never take the
    same time, everything else must be the same"""
    if isinstance(x, tuple):
        return x[0], untimed(x[1])
    if isinstance(x, dict):
        return {k: v for k, v in x.items() if k != "reads"}
    if isinstance(x, str) and '"reads": {' in x:
        return "\n".join(json.dumps(untimed(json.loads(li))) if li.startswith("{") else li for li in x.splitlines())
    return x


def sub_commands():
    """every command name arrtool's command line knows"""
    ap = T.cli_parser()
    act = next(a for a in ap._actions if a.__class__.__name__ == "_SubParsersAction")
    return sorted(act.choices)


# --------------------------------------------------------------------------- the allowlist, in this process
class Allowlist(unittest.TestCase):
    LIBS = {"radarr", "sonarr"}

    def refused(self, req):
        with self.assertRaises(T.Abort, msg=req) as cm:
            T.lookup_worker_args(req, self.LIBS)
        self.assertTrue(str(cm.exception).startswith("refused:"), str(cm.exception))

    def test_every_other_command_is_refused(self):
        names = sub_commands()
        self.assertIn("apply", names)
        self.assertIn("act", names)
        self.assertIn("lookup-worker", names)
        others = [n for n in names if n not in T.LOOKUP_WORKER_CMDS]
        self.assertGreater(len(others), 60)
        for n in others + ["", "APPLY", "title-info ", "title_info", "explain;apply", "../apply", None, 7, True,
                           ["title-info"], {"cmd": "title-info"}]:
            # with the fields of each allowed command too: no field set makes another command run
            for fields in ({}, {"instance": "radarr", "item": 7}, {"title": "x"}, {"planfile": "x"},
                           {"instance": "radarr", "page": 1, "sort": "newest"}):
                self.refused(dict(fields, cmd=n, id=1))

    def test_the_allowed_list_is_only_reads(self):
        self.assertEqual(set(T.LOOKUP_WORKER_CMDS), {"title-info", "explain", "why-not", "wanted"})
        self.assertEqual(set(T.LOOKUP_WORKER_FIELDS), set(T.LOOKUP_WORKER_CMDS))

    def test_unknown_missing_and_badly_typed_fields_are_refused(self):
        good = {"title-info": {"instance": "radarr", "item": 7}, "explain": {"title": "A.Release-GRP"},
                "why-not": {"title": "Heat"}, "wanted": {"instance": "radarr", "page": 1, "sort": "newest"}}
        for cmd, fields in good.items():
            T.lookup_worker_args(dict(fields, cmd=cmd, id=1), self.LIBS)     # the good shape is taken
            for extra in ("apply", "config", "data", "overlay", "rank_moves", "only", "exclude", "argv", "args",
                          "understood", "confirmed", "url", "host", "state_dir", "out", "cmd2"):
                self.refused(dict(fields, cmd=cmd, id=1, **{extra: True}))
            for k in fields:
                self.refused({kk: v for kk, v in dict(fields, cmd=cmd, id=1).items() if kk != k})
            self.refused(dict(fields, cmd=cmd))                               # no id
            for bad_id in ("1", None, True, -1, 1.5):
                self.refused(dict(fields, cmd=cmd, id=bad_id))
        for item in ("7", 7.0, True, 0, -7, 10 ** 9, None, [7]):
            self.refused({"cmd": "title-info", "id": 1, "instance": "radarr", "item": item})
        for inst in ("lidarr", "../radarr", "radarr ", "", None, 1, ["radarr"]):
            self.refused({"cmd": "title-info", "id": 1, "instance": inst, "item": 7})
            self.refused({"cmd": "wanted", "id": 1, "instance": inst, "page": 1, "sort": "newest"})
            self.refused({"cmd": "explain", "id": 1, "title": "x", "instance": inst})
        self.refused({"cmd": "title-info", "id": 1, "instance": "radarr", "item": 7, "why_not": "yes"})
        for title in ("", " x", "x ", "a\nb", "a\x00b", "a\tb", "x" * 301, None, 5, ["x"]):
            self.refused({"cmd": "explain", "id": 1, "title": title})
        self.refused({"cmd": "why-not", "id": 1, "title": "x" * 201})
        for season in ("1", -1, 1000, True, 1.0):
            self.refused({"cmd": "why-not", "id": 1, "title": "Heat", "season": season})
        self.refused({"cmd": "explain", "id": 1, "title": "x", "app": "lidarr"})
        self.refused({"cmd": "explain", "id": 1, "title": "x", "app": "radarr", "instance": "radarr"})
        for page in (0, -1, "1", True, T.WANTED_PAGES_MAX + 1):
            self.refused({"cmd": "wanted", "id": 1, "instance": "radarr", "page": page, "sort": "newest"})
        for sort in ("NEWEST", "random", None, 1):
            self.refused({"cmd": "wanted", "id": 1, "instance": "radarr", "page": 1, "sort": sort})
        self.refused({"cmd": "wanted", "id": 1, "instance": "radarr", "page": 1, "sort": "newest", "collections": 1})
        for not_obj in (None, [], "title-info", 7):
            self.refused(not_obj)

    def test_a_title_is_never_read_as_an_option(self):
        ns = T.lookup_worker_args({"cmd": "explain", "id": 1, "title": "--config=/etc/passwd --apply"}, self.LIBS)
        self.assertEqual(ns.title, ["--config=/etc/passwd --apply"])
        self.assertIsNone(ns.config)
        ns = T.lookup_worker_args({"cmd": "why-not", "id": 1, "title": "-x"}, self.LIBS)
        self.assertEqual(ns.title, "-x")

    def test_each_namespace_is_what_the_command_line_gives(self):
        """drift guard: the worker builds each namespace by hand; it must carry every field the command line gives
        that command (a new option would otherwise be missing in the worker's run)"""
        ap = T.cli_parser()
        cases = [({"cmd": "title-info", "instance": "radarr", "item": 7, "why_not": True},
                  ["title-info", "--instance=radarr", "--item=7", "--why-not"]),
                 ({"cmd": "explain", "title": "A-GRP", "instance": "radarr"},
                  ["explain", "--title=A-GRP", "--json", "--only", "radarr"]),
                 ({"cmd": "explain", "title": "A-GRP", "app": "sonarr"}, ["explain", "--title=A-GRP", "--json",
                                                                         "--app", "sonarr"]),
                 ({"cmd": "why-not", "title": "Heat", "season": 2}, ["why-not", "--title=Heat", "--json",
                                                                    "--season", "2"]),
                 ({"cmd": "wanted", "instance": "radarr", "page": 3, "sort": "title"},
                  ["wanted", "--instance=radarr", "--page=3", "--sort=title", "--no-collections"]),
                 ({"cmd": "wanted", "instance": "radarr", "page": 1, "sort": "newest", "collections": True},
                  ["wanted", "--instance=radarr", "--page=1", "--sort=newest"])]
        for req, argv in cases:
            self.assertEqual(vars(T.lookup_worker_args(dict(req, id=1), self.LIBS)), vars(ap.parse_args(argv)), argv)

    def test_a_refused_request_never_runs(self):
        with mock.patch.object(T, "run_parsed", side_effect=AssertionError("ran")), \
                mock.patch.object(T, "lookup_worker_libraries", return_value=self.LIBS):
            for req in ({"cmd": "apply", "id": 1, "planfile": "p"}, {"cmd": "act", "id": 2},
                        {"cmd": "title-info", "id": 3, "instance": "radarr", "item": 7, "apply": True}):
                ans = T.lookup_worker_answer(None, req, {})
                self.assertEqual(set(ans), {"id", "error"})
                self.assertTrue(ans["error"].startswith("refused:"))


# --------------------------------------------------------------------------- real processes, a fake Radarr/Sonarr
class Live(unittest.TestCase):
    def setUp(self):
        self.radarr, self.sonarr = F.FakeArr("radarr"), F.FakeArr("sonarr")
        self.addCleanup(self.radarr.stop)
        self.addCleanup(self.sonarr.stop)
        self.root = F.tempdir()
        self.cpath = F.static_config(self.root, self.radarr.url, self.sonarr.url)
        for e in ENVS:
            os.environ[e] = F.KEY
        self.svc = S.Service(self.cpath, runner=C.FakeRunner(), clock=C.Clock(), notifier=lambda *a: None)
        self.svc._lookup_by_worker = lambda: True        # the real runner's setting, without its warm-up jobs
        self.addCleanup(self.svc.lookup_worker_stop)

    def worker(self):
        return self.svc.lookup_worker()

    def config(self):
        with open(self.cpath) as fh:
            return json.load(fh)

    def one_shot(self, args):
        return S.Service._run_explain(args)

    def args(self, *a):
        return [sys.executable, S.ARRTOOL] + self.svc.flags() + list(a)


class Protocol(Live):
    """the worker process itself"""

    def start(self, flags=None):
        p = subprocess.Popen([sys.executable, S.ARRTOOL_MAIN] + (flags or self.svc.flags()) + ["lookup-worker"],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             cwd=os.path.dirname(HERE))
        def end():
            if p.poll() is None:
                p.kill()
            p.wait(5)
            for f in (p.stdin, p.stdout, p.stderr):
                try:
                    f.close()
                except OSError:
                    pass
        self.addCleanup(end)
        return p

    def ask(self, p, line):
        p.stdin.write(line + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    def test_every_write_command_is_refused_by_the_process_and_nothing_is_read(self):
        p = self.start()
        for i, n in enumerate([n for n in sub_commands() if n not in T.LOOKUP_WORKER_CMDS] + ["nope"]):
            ans = self.ask(p, json.dumps({"cmd": n, "id": i, "instance": "radarr", "item": 7}))
            self.assertEqual(ans["id"], i)
            self.assertNotIn("rc", ans)
            self.assertTrue(ans["error"].startswith("refused:"), ans)
        for bad in ("not json", "[1, 2]", "null", '"title-info"'):
            ans = self.ask(p, bad)
            self.assertEqual(ans, {"id": None, "error": "refused: a request is one JSON object"})
        ans = self.ask(p, json.dumps({"cmd": "title-info", "id": 99, "instance": "radarr", "item": 7, "x": 1}))
        self.assertIn("error", ans)
        self.assertEqual(self.radarr.hits + self.sonarr.hits, [])         # nothing was run
        # a good request on the same worker still works after the refusals
        ans = self.ask(p, json.dumps({"cmd": "title-info", "id": 100, "instance": "radarr", "item": 7}))
        self.assertEqual(ans["rc"], 0, ans)
        self.assertEqual(json.loads(ans["stdout"])["id"], 7)

    def test_a_line_too_long_ends_the_worker(self):
        p = self.start()
        ans = self.ask(p, json.dumps({"cmd": "explain", "id": 1, "title": "x" * (T.LOOKUP_WORKER_LINE_MAX + 10)}))
        self.assertEqual(ans["error"], "refused: a request line is too long")
        self.assertEqual(p.wait(10), 2)

    def test_it_ends_when_its_stdin_closes_and_when_idle(self):
        p = self.start()
        p.stdin.close()
        self.assertEqual(p.wait(10), 0)
        code = ("import sys, arrtool; arrtool.LOOKUP_WORKER_IDLE = 0.5; "
                f"sys.exit(arrtool.main({self.svc.flags() + ['lookup-worker']!r}))")
        t = time.monotonic()
        q = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             cwd=os.path.dirname(HERE))
        self.addCleanup(lambda: (q.poll() is None and q.kill(), q.wait(5), q.stdin.close(), q.stdout.close()))
        self.assertEqual(q.wait(20), 0)
        self.assertLess(time.monotonic() - t, 20)

    def test_it_starts_with_no_key_in_its_environment(self):
        """a key saved on Settings is read per request, never kept in the worker's environment between requests"""
        for e in ENVS:
            os.environ.pop(e, None)
        with open(os.path.join(self.root, "secrets.json"), "w") as fh:
            json.dump({"keys": {e: {"value": F.KEY, "urls": T.slot_urls(self.config(), e)}
                                for e in ENVS}}, fh)
        p = self.start()
        ans = self.ask(p, json.dumps({"cmd": "title-info", "id": 1, "instance": "radarr", "item": 7}))
        self.assertEqual(ans["rc"], 0, ans)
        os.remove(os.path.join(self.root, "secrets.json"))     # removed: the next request has no key
        ans = self.ask(p, json.dumps({"cmd": "title-info", "id": 2, "instance": "radarr", "item": 7}))
        self.assertEqual(ans["rc"], 2, ans)
        self.assertIn("FAKEARR_RADARR_API_KEY", ans["stderr"])
        self.assertNotIn(F.KEY, json.dumps(ans))


class SameAnswers(Live):
    """the worker's answer is the one-shot run's, byte for byte (rc, stdout, stderr)"""

    def same(self, req, args, mask_at=False):
        one = self.one_shot(args)
        spawns = self.worker().spawns
        got = self.svc.lookup_run(req, args)
        self.assertLessEqual(self.worker().spawns - spawns, 1)
        self.assertIsNotNone(self.worker().p, "answered by the worker")
        outs = [one.stdout, got.stdout]
        if mask_at:
            outs = [json.dumps(dict(json.loads(o.strip().splitlines()[-1]), at=None)) for o in outs]
        outs = [untimed(o) for o in outs]
        self.assertEqual((one.returncode, one.stderr), (got.returncode, got.stderr), args)
        self.assertEqual(outs[0], outs[1], args)
        self.assertEqual(got.args, args)
        return got

    def test_title_info(self):
        r = self.same({"cmd": "title-info", "instance": "radarr", "item": 7},
                      self.args("title-info", "--instance=radarr", "--item=7"))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.same({"cmd": "title-info", "instance": "sonarr", "item": 9, "why_not": True},
                      self.args("title-info", "--instance=sonarr", "--item=9", "--why-not"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_title_info_stop_lines(self):
        r = self.same({"cmd": "title-info", "instance": "radarr", "item": 8},
                      self.args("title-info", "--instance=radarr", "--item=8"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("STOP: radarr: no movie with id 8", r.stderr)

    def test_explain_why_not_and_wanted(self):
        self.same({"cmd": "explain", "title": "Fake.Movie.2011.1080p.BluRay.x265-GRP", "instance": "radarr"},
                  self.args("explain", "--title=Fake.Movie.2011.1080p.BluRay.x265-GRP", "--json", "--only", "radarr"))
        self.same({"cmd": "explain", "title": "Fake.Show.S01E01.1080p.WEB.x265-GRP", "app": "sonarr"},
                  self.args("explain", "--title=Fake.Show.S01E01.1080p.WEB.x265-GRP", "--json", "--app", "sonarr"))
        self.same({"cmd": "explain", "title": "-starts.with.a.dash"},
                  self.args("explain", "--title=-starts.with.a.dash", "--json"))
        self.same({"cmd": "why-not", "title": "Fake Movie"}, self.args("why-not", "--title=Fake Movie", "--json"))
        self.same({"cmd": "why-not", "title": "Fake Show", "season": 1},
                  self.args("why-not", "--title=Fake Show", "--json", "--season", "1"))
        r = self.same({"cmd": "why-not", "title": "No Such Title"}, self.args("why-not", "--title=No Such Title",
                                                                              "--json"))
        self.assertEqual(r.returncode, 1)
        self.same({"cmd": "wanted", "instance": "radarr", "page": 1, "sort": "newest"},
                  self.args("wanted", "--instance=radarr", "--page=1", "--sort=newest", "--no-collections"), True)
        self.same({"cmd": "wanted", "instance": "radarr", "page": 1, "sort": "newest", "collections": True},
                  self.args("wanted", "--instance=radarr", "--page=1", "--sort=newest"), True)
        self.assertEqual(self.worker().spawns, 1)

    def test_an_unreachable_library_and_a_missing_key(self):
        self.sonarr.stop()
        r = self.same({"cmd": "title-info", "instance": "sonarr", "item": 9},
                      self.args("title-info", "--instance=sonarr", "--item=9"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("STOP:", r.stderr)
        os.environ.pop("FAKEARR_RADARR_API_KEY")
        self.svc.lookup_worker_stop()         # the service's environment changed (a test only): a new worker
        r = self.same({"cmd": "title-info", "instance": "radarr", "item": 7},
                      self.args("title-info", "--instance=radarr", "--item=7"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("FAKEARR_RADARR_API_KEY", r.stderr)


class Service(Live):
    """the page's own calls: one worker for many lookups, the same answers and errors as one-shot"""

    def both(self, fn):
        """fn() with the worker, then with service.lookup_worker off -> (worker answer, one-shot answer)"""
        def call():
            try:
                return ("ok", fn())
            except Exception as e:                        # noqa: BLE001
                return (type(e).__name__, str(e))
        self.svc._lookup_cache = None
        got = untimed(call())
        self.svc.svc["lookup_worker"] = False
        try:
            self.svc._lookup_cache = None
            one = untimed(call())
        finally:
            self.svc.svc["lookup_worker"] = True
        return got, one

    def test_n_lookups_one_spawn(self):
        with mock.patch.object(S.subprocess, "run", wraps=subprocess.run) as one_shot:
            for _ in range(3):
                self.assertEqual(self.svc.title_info("radarr", "7")["id"], 7)
                self.assertEqual(self.svc.title_info("sonarr", "9", why=True)["id"], 9)
                self.svc.explain("Fake.Movie.2011.1080p.BluRay.x265-GRP", instance="radarr")
                self.svc.why_not("Fake Show", 1)
                self.svc.wanted_cache.clear()
                self.svc.wanted("radarr", fresh=True)
        self.assertEqual(self.worker().spawns, 1)
        self.assertEqual(self.worker().count, 15)
        self.assertEqual(one_shot.call_count, 0, "no one-shot arrtool run")
        self.assertIn("/movie/7", self.radarr.hits)

    def test_service_answers_and_error_words_match(self):
        for fn in (lambda: self.svc.title_info("radarr", "7"), lambda: self.svc.title_info("sonarr", "9", True),
                   lambda: self.svc.title_info("radarr", "8"),
                   lambda: self.svc.explain("Fake.Movie.2011.1080p.BluRay.x265-GRP", instance="radarr"),
                   lambda: self.svc.explain("x" * 301), lambda: self.svc.explain("a\nb"),
                   lambda: self.svc.title_info("radarr", "07"), lambda: self.svc.title_info("lidarr", "7"),
                   lambda: self.svc.why_not("Fake Movie"), lambda: self.svc.why_not("x", season="x")):
            got, one = self.both(fn)
            self.assertEqual(got, one)
        got, one = self.both(lambda: self.svc.title_info("radarr", "8"))
        self.assertEqual(got[0], "RuntimeError")
        self.sonarr.stop()
        got, one = self.both(lambda: self.svc.title_info("sonarr", "9"))
        self.assertEqual(got, one)
        self.assertEqual(got[0], "RuntimeError")

    def test_a_config_overlay_or_saved_key_change_starts_a_new_worker(self):
        self.svc.title_info("radarr", "7")
        self.assertEqual(self.worker().spawns, 1)
        first = self.worker().p
        for f in (self.cpath, os.path.join(self.root, "overlay.json"), os.path.join(self.root, "secrets.json"),
                  os.path.join(self.root, T.RANK_MOVES_FILE)):
            spawns = self.worker().spawns
            if not os.path.exists(f):
                with open(f, "w") as fh:
                    json.dump({"schema": 1, "moves": {}} if f.endswith(T.RANK_MOVES_FILE) else {}, fh)
            else:
                st = os.stat(f)
                os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
            self.svc._lookup_cache = None
            self.svc.title_info("radarr", "7")
            self.assertEqual(self.worker().spawns, spawns + 1, f)
        self.assertIsNotNone(first.poll(), "the old worker ended")

    def test_a_key_saved_on_settings_is_used_on_the_next_lookup(self):
        os.environ.pop("FAKEARR_RADARR_API_KEY")
        self.svc.lookup_worker_stop()
        with self.assertRaises(RuntimeError) as cm:
            self.svc.title_info("radarr", "7")
        self.assertIn("FAKEARR_RADARR_API_KEY", str(cm.exception))
        c = self.config()
        with open(os.path.join(self.root, "secrets.json"), "w") as fh:
            json.dump({"keys": {"FAKEARR_RADARR_API_KEY": {"value": F.KEY,
                                                           "urls": T.slot_urls(c, "FAKEARR_RADARR_API_KEY")}}}, fh)
        self.assertEqual(self.svc.title_info("radarr", "7")["id"], 7)
        self.assertEqual(self.worker().spawns, 2)

    def test_code_changes_start_a_new_worker(self):
        files = S.lookup_worker_files(self.svc.config_path, self.svc.overlay_path, self.svc.moves_path,
                                      self.svc.data_path)
        for f in (S.ARRTOOL, S.ARRTOOL_MAIN, T.PART_FILES[0], T.PART_FILES[-1], self.svc.data_path,
                  os.path.join(os.path.dirname(self.cpath), "secrets.json")):
            self.assertIn(f, files)
        a = S.lookup_worker_stamp(["--config", "x"], [self.cpath])
        os.utime(self.cpath, ns=(0, os.stat(self.cpath).st_mtime_ns + 10 ** 9))
        self.assertNotEqual(a, S.lookup_worker_stamp(["--config", "x"], [self.cpath]))
        self.assertNotEqual(a, S.lookup_worker_stamp(["--config", "y"], [self.cpath]))

    def test_recycled_after_max_requests_and_when_idle(self):
        with mock.patch.object(S, "LOOKUP_WORKER_MAX", 2):
            for _ in range(5):
                self.svc._lookup_cache = None
                self.svc.title_info("radarr", "7")
        self.assertEqual(self.worker().spawns, 3)
        self.worker().last -= S.LOOKUP_WORKER_IDLE
        self.svc._lookup_cache = None
        self.svc.title_info("radarr", "7")
        self.assertEqual(self.worker().spawns, 4)

    def test_turned_off_runs_one_shot_and_ends_the_worker(self):
        self.svc.title_info("radarr", "7")
        p = self.worker().p
        self.svc.svc["lookup_worker"] = False
        self.svc._lookup_cache = None
        with mock.patch.object(S.subprocess, "run", wraps=subprocess.run) as one_shot:
            self.assertEqual(self.svc.title_info("radarr", "7")["id"], 7)
        self.assertEqual(one_shot.call_count, 1)
        self.assertIsNone(self.worker().p)
        self.assertIsNotNone(p.poll())
        self.assertEqual(self.worker().spawns, 1)

    def test_a_timeout_ends_the_worker(self):
        self.radarr.delay["/movie/7"] = 3
        with mock.patch.object(S, "LOOKUP_TIMEOUT", 0.5):
            with self.assertRaises(subprocess.TimeoutExpired):
                self.svc.title_info("radarr", "7")
        self.assertIsNone(self.worker().p)
        self.radarr.delay.clear()
        self.svc._lookup_cache = None
        self.assertEqual(self.svc.title_info("radarr", "7")["id"], 7)
        self.assertEqual(self.worker().spawns, 2)

    def test_a_broken_worker_falls_back_to_one_shot(self):
        for script in ("print('not json', flush=True); import time; time.sleep(30)",
                       "import sys; sys.exit(0)",
                       "import sys, json; sys.stdin.readline(); print(json.dumps({'id': 999, 'rc': 0, 'stdout': '', "
                       "'stderr': ''}), flush=True); import time; time.sleep(30)",
                       "import sys, json; sys.stdin.readline(); print(json.dumps({'id': 1, 'rc': '0', 'stdout': '', "
                       "'stderr': ''}), flush=True); import time; time.sleep(30)"):
            self.svc.lookup_worker_stop()
            w = self.svc._lookup_worker_obj = S.LookupWorker(
                popen=lambda argv, **kw: subprocess.Popen([sys.executable, "-c", script], **kw))
            self.svc._lookup_cache = None
            with mock.patch.object(S.subprocess, "run", wraps=subprocess.run) as one_shot:
                self.assertEqual(self.svc.title_info("radarr", "7")["id"], 7)
                self.assertEqual(one_shot.call_count, 1, script)
                self.assertIsNotNone(w.failed)
                self.assertIsNone(w.p)
                # not tried again at once for the same files: one-shot, no new worker
                self.svc._lookup_cache = None
                self.svc.title_info("radarr", "7")
                self.assertEqual((w.spawns, one_shot.call_count), (1, 2))

    def test_a_refused_request_runs_one_shot_and_keeps_the_worker(self):
        self.svc.title_info("radarr", "7")
        args = self.args("title-info", "--instance=radarr", "--item=7")
        with mock.patch.object(S.subprocess, "run", wraps=subprocess.run) as one_shot:
            r = self.svc.lookup_run({"cmd": "apply", "planfile": "x"}, args)
        self.assertEqual(one_shot.call_count, 1)
        self.assertEqual(r.returncode, 0)
        self.assertIsNotNone(self.worker().p)
        self.assertIsNone(self.worker().failed)

    def test_a_busy_worker_lets_the_other_read_run_one_shot(self):
        self.svc.title_info("radarr", "7")
        args = self.args("wanted", "--instance=radarr", "--page=1", "--sort=newest", "--no-collections")
        with self.worker().lock, mock.patch.object(S.subprocess, "run", wraps=subprocess.run) as one_shot:
            r = self.svc.lookup_run({"cmd": "wanted", "instance": "radarr", "page": 1, "sort": "newest"}, args)
        self.assertEqual((r.returncode, one_shot.call_count, self.worker().spawns), (0, 1, 1))

    def test_its_stderr_goes_to_the_service_log_redacted(self):
        key = "0123456789abcdef0123456789abcdef"
        w = self.svc._lookup_worker_obj = S.LookupWorker(
            self.svc._lookup_worker_log,
            popen=lambda argv, **kw: subprocess.Popen(
                [sys.executable, "-c", f"import sys; print('note: X-Api-Key: {key} here', file=sys.stderr)"], **kw))
        self.svc.title_info("radarr", "7")
        for _ in range(100):
            path = os.path.join(self.svc.state_dir, "logs", "service.log")
            log = ""
            if os.path.exists(path):
                with open(path) as fh:
                    log = fh.read()
            if "lookup worker:" in log:
                break
            time.sleep(0.05)
        self.assertIn("lookup worker: note: X-Api-Key: [redacted] here", log)
        self.assertNotIn(key, log)
        self.assertEqual(w.spawns, 1)

    def test_fixed_argv_cwd_and_no_shell(self):
        seen = []

        def popen(argv, **kw):
            seen.append((argv, kw))
            return subprocess.Popen(argv, **kw)
        self.svc._lookup_worker_obj = S.LookupWorker(popen=popen)
        self.svc.title_info("radarr", "7")
        argv, kw = seen[0]
        self.assertEqual(argv, S.launch_argv([sys.executable, S.ARRTOOL] + self.svc.flags() + ["lookup-worker"]))
        self.assertEqual(kw["cwd"], S.HERE)
        self.assertNotIn("shell", kw)
        self.assertEqual(kw["env"][T.INTERACTIVE_ENV], "1")
        self.assertIsNone(kw.get("shell"))

    def test_a_fake_runner_and_explain_runner_are_left_alone(self):
        svc = S.Service(self.cpath, runner=C.FakeRunner(), clock=C.Clock(), notifier=lambda *a: None)
        self.assertFalse(svc._lookup_by_worker())               # a test's or the demo's runner: one-shot fakes
        seen = []
        svc._lookup_by_worker = lambda: True
        svc.explain_runner = lambda args: (seen.append(args), subprocess.CompletedProcess(
            args, 0, json.dumps({"instance": "radarr", "id": 7}), ""))[1]
        self.assertEqual(svc.title_info("radarr", "7")["id"], 7)
        self.assertEqual(len(seen), 1)
        self.assertIsNone(getattr(svc, "_lookup_worker_obj", None))


@unittest.skipUnless(os.environ.get("OPTIMIZEARR_TIME_LOOKUPS"), "timing: OPTIMIZEARR_TIME_LOOKUPS=N runs it")
class Timing(Live):
    """N sequential title-info lookups, one-shot runs and then the worker (one start): wall times printed, nothing
    asserted on them (a shared machine). OPTIMIZEARR_TIME_LOOKUPS=20 python3 -m unittest tests.test_lookup_worker.Timing"""

    def test_time_title_info(self):
        n = max(1, int(os.environ["OPTIMIZEARR_TIME_LOOKUPS"]))
        res = {}
        for mode in (False, True):
            self.svc.svc["lookup_worker"] = mode
            t = time.monotonic()
            for i in range(n):
                self.svc.title_info("radarr" if i % 2 == 0 else "sonarr", "7" if i % 2 == 0 else "9")
            res[mode] = time.monotonic() - t
        print(f"\n{n} title-info lookups: one-shot {res[False]:.2f} s ({res[False] / n * 1000:.0f} ms each), "
              f"worker {res[True]:.2f} s ({res[True] / n * 1000:.0f} ms each, first one included), "
              f"{self.worker().spawns} worker start(s)")
        self.assertEqual(self.worker().spawns, 1)


class Config(unittest.TestCase):
    def test_service_lookup_worker_switch(self):
        self.assertIs(S.service_config({})["lookup_worker"], True)
        self.assertIs(S.service_config({"service": {"lookup_worker": False}})["lookup_worker"], False)
        for bad in ("false", 0, None, "off"):
            with self.assertRaisesRegex(ValueError, "lookup_worker"):
                S.service_config({"service": {"lookup_worker": bad}})
        self.assertIn("lookup_worker", S.SERVICE_KEYS)


if __name__ == "__main__":
    unittest.main()
