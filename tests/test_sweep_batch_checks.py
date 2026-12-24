"""The per-search checks inside a sweep batch (hourly and daily caps mid-batch, already
downloading, a protected library's missing file, a failed search, the snooze streak) and the sweep's cross-seed
trigger call, plus the read-only cross-seed-trigger command.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import io, json, os, sys, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_runtime_resilience as R3  # noqa: E402
import test_sweep_extras as B5  # noqa: E402


class _Sweep(R3.SweepBatch):
    """one sweep batch over the fixture's two radarr x264 targets: Barbershop (id 3) first, then Fast Five (id 1)"""
    test_a_stop_between_searches_and_each_search_saved = None      # runs in test_runtime_resilience, not twice

    def setUp(self):
        super().setUp()
        self.calls = []
        self.st_path = os.path.join(self.model.state_dir, "sweep-state.json")

    def search(self, model, cli, app, r, near):
        self.calls.append(T.target_key(r))
        return "searched", False, True

    def sweep(self, search=None, plan_hook=None, **sw):
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **sw)
        self.ready()                                    # plan/apply/verify after the config change (desired_hash)
        real_plan = T.sweep_plan

        def plan(*a, **kw):
            p = real_plan(*a, **kw)
            if plan_hook:
                plan_hook(p)
            return p
        with mock.patch.object(T, "search_target", search or self.search), mock.patch.object(T, "sweep_plan", plan):
            rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)
        self.assertEqual(rc, 0, out)
        return out

    def seed_state(self, n):
        os.makedirs(self.model.state_dir, exist_ok=True)
        t = time.time() - 60
        with open(self.st_path, "w") as fh:
            json.dump({f"radarr:{900 + i}:": t for i in range(n)}, fh)


class Batch(_Sweep):
    def test_hourly_cap_stops_mid_batch(self):
        self.seed_state(1)
        out = self.sweep(max_searches_per_hour=2)
        self.assertEqual(self.calls, ["radarr:3:"], out)               # one more search, then the cap
        self.assertIn("searches in the last hour (limit 2); the rest of this batch waits", out)

    def test_daily_cap_stops_mid_batch(self):
        self.seed_state(1)
        out = self.sweep(max_searches_per_day=2)
        self.assertEqual(self.calls, ["radarr:3:"], out)
        self.assertIn("searches in the last 24 h (limit 2); the rest of this batch waits", out)

    def test_already_downloading_is_not_searched(self):
        self.radarr.queue = [{"id": 501, "movieId": 3, "title": "Barbershop.2002.1080p", "status": "downloading",
                              "downloadId": "ABC", "protocol": "torrent"}]
        out = self.sweep()
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("already downloading: radarr Barbershop", out)

    def _gone(self, instance):
        lib = os.path.join(self.tmp, "lib")
        os.makedirs(lib, exist_ok=True)

        def hook(plan):
            for rs in plan.values():
                for r in rs:
                    if r["id"] == 3:
                        r["path"] = "/movies/Barbershop (2002)/Barbershop.mkv"     # not on disk here
                        r["instance"] = instance
        return hook, {"/movies": lib}

    def test_managed_library_file_gone_gets_one_refresh(self):
        hook, lpm = self._gone("radarr")
        before = len(self.radarr.commands)
        out = self.sweep(plan_hook=hook, library_path_map=lpm)
        self.assertEqual(self.calls, ["radarr:1:"], out)                # no search for the gone file
        new = self.radarr.commands[before:]
        self.assertEqual(new, [{"name": "RefreshMovie", "movieIds": [3]}], out)
        self.assertIn("file gone, refreshed instead: radarr Barbershop", out)

    def test_protected_library_file_gone_gets_no_refresh(self):
        hook, lpm = self._gone("radarr-archive")
        before_r, before_a = len(self.radarr.commands), len(self.disney.commands)
        out = self.sweep(plan_hook=hook, library_path_map=lpm, protected_libraries=["radarr-archive"])
        self.assertEqual(self.calls, ["radarr:1:"], out)                # the protected title: no search either
        self.assertEqual(self.disney.commands[before_a:], [], out)      # and never a Refresh
        self.assertEqual(self.radarr.commands[before_r:], [], out)
        self.assertIn("file gone, skipped (protected library, no refresh sent): radarr-archive Barbershop", out)

    def test_a_failed_search_goes_on_to_the_next(self):
        def search(model, cli, app, r, near):
            self.calls.append(T.target_key(r))
            if len(self.calls) == 1:
                raise RuntimeError("indexer timed out")
            return "searched", False, True
        out = self.sweep(search=search)
        self.assertEqual(self.calls, ["radarr:3:", "radarr:1:"], out)
        self.assertIn("search failed for Barbershop", out)
        self.assertIn("indexer timed out", out)
        with open(self.st_path) as fh:
            st = json.load(fh)
        self.assertNotIn("radarr:3:", st)                                # a failed search is not counted
        self.assertIn("radarr:1:", st)

    def test_nothing_found_builds_a_snooze_streak(self):
        def search(model, cli, app, r, near):
            self.calls.append(T.target_key(r))
            return "nothing better", False, False                     # a min-tier search: the answer is known now
        self.sweep(search=search, snooze_after=1, snooze_days=7)
        meta = T.load_meta(self.model)
        m = meta["radarr:3:"]
        self.assertEqual(m["streak"], 1)
        self.assertGreater(m["next"], time.time() + 6 * 86400)          # snoozed about a week
        self.assertLess(m["next"], time.time() + 8 * 86400)

    def test_an_unread_grab_history_searches_nothing(self):
        def recent(clients, days, failed=None):
            failed.add("radarr")
            return {}
        with mock.patch.object(T, "recent_grabs", recent):
            with self.assertRaisesRegex(T.Abort, "could not read the grab history of radarr"):
                self.sweep()
        self.assertEqual(self.calls, [])

    def test_an_unread_queue_searches_nothing(self):
        def queued(clients, failed=None):
            failed.add("radarr")
            return set()
        with mock.patch.object(T, "queued_targets", queued):
            self.sweep()
        self.assertEqual(self.calls, [])

    def test_each_search_is_saved_before_the_next(self):
        saved = []

        def search(model, cli, app, r, near):
            done = []
            if os.path.exists(self.st_path):
                with open(self.st_path) as fh:
                    done = sorted(k for k in json.load(fh) if k.startswith("radarr"))
            saved.append(done)
            self.calls.append(T.target_key(r))
            return "searched", False, True
        self.sweep(search=search)
        self.assertEqual(saved[1], [self.calls[0]])


class PlanGoesStale(_Sweep):
    """a run's list can be hours old: what changed since is read again right before each search"""

    def test_a_file_that_came_in_after_the_plan_is_not_searched(self):
        def picked(_plan):                              # Barbershop's file is swapped by hand once the list is made
            f = next(f for f in self.radarr.files if f["movieId"] == 3)
            f["id"] = 999
        out = self.sweep(plan_hook=picked)
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("files changed since this run's list was made: radarr Barbershop", out)
        with open(self.st_path) as fh:
            self.assertNotIn("radarr:3:", json.load(fh))              # not searched, not counted

    def test_files_that_cannot_be_read_again_are_not_searched(self):
        real = self.radarr.get

        def get(p):
            if p == "/movie/3":
                raise RuntimeError("HTTP 500")
            return real(p)
        with mock.patch.object(self.radarr, "get", get):
            out = self.sweep()
        self.assertEqual(self.calls, ["radarr:1:"], out)

    def test_a_skip_pressed_during_the_batch_counts(self):
        def search(model, cli, app, r, near):
            self.calls.append(T.target_key(r))
            T.sweep_snooze(self.model, "radarr", "radarr", 1, None, "forever", "Fast Five",
                           os.path.join(self.tmp, "actions.jsonl"))
            return "searched", False, True
        out = self.sweep(search=search)
        self.assertEqual(self.calls, ["radarr:3:"], out)
        self.assertIn("not searched, you skipped it: radarr Fast Five", out)
        self.assertEqual(T.load_meta(self.model)["radarr:1:"]["next"], T.SNOOZE_FOREVER)
        self.assertIn("radarr:3:", T.load_meta(self.model))           # and the run's own notes are kept


class CountsSearches(_Sweep):
    def test_a_second_search_of_one_title_in_a_day_counts(self):
        t, st, meta = time.time(), {}, {}
        for back, hot in ((7200, None), (3000, t + 9), (60, t + 9)):
            T.note_searches(st, "radarr:1:", t - back)
            T.note_turn(meta.setdefault("radarr:1:", {}), "missing", t - back, hot)
        self.assertEqual((T.searches_today(st), T.searches_last_hour(st)), (3, 2))
        self.assertEqual((T.lane_count_today(meta, "missing"), T.lane_count_today(meta, "x264")), (3, 0))
        self.assertEqual(T.hot_retries_today(meta), 2)
        self.assertEqual(st["radarr:1:"], t - 60)
        T.note_searches(st, "radarr:1:", t + 2 * 86400)               # two days on: the old ones are gone
        self.assertEqual(list(st), ["radarr:1:"])
        p = os.path.join(self.tmp, "s.json")
        T.write_json_atomic(p, dict(st, **{"radarr:1:@5.000": 5.0}))
        self.assertTrue(T.load_sweep_state(p))                        # still a file every version reads

    def test_an_anime_season_costs_its_episodes_on_sonarr_4(self):
        r = {"instance": "sonarr", "app": "sonarr", "id": 1, "season": 1, "lane": "cutoff", "anime": True,
             "episodes": [1, 2, 3, 4], "file_ids": [1]}
        aired, later = "2026-01-01T00:00:00Z", "2999-01-01T00:00:00Z"
        self.sonarr.episodes = [{"id": i, "seriesId": 1, "seasonNumber": s, "monitored": m, "airDateUtc": a}
                                for i, s, m, a in ((1, 1, True, aired), (2, 1, True, aired), (3, 1, False, aired),
                                                   (4, 1, True, later), (5, 2, True, aired))]
        cost = lambda row: T.search_cost(self.model, self.sonarr, "sonarr", dict(row))
        self.assertEqual(cost(r), 3)                                  # the season, and its two aired monitored ones
        self.assertEqual(cost(dict(r, episodes=[1, 2])), 1)           # by episode: no season search
        self.assertEqual(cost(dict(r, anime=False)), 1)
        self.sonarr.version = "5.0.0.1"
        self.assertEqual(cost(r), 1)

    def test_one_that_does_not_fit_lets_the_others_go_first(self):
        self.seed_state(1)
        with mock.patch.object(T, "search_cost", lambda m, c, a, r: 2 if r["id"] == 3 else 1):
            out = self.sweep(max_searches_per_day=2)
        self.assertEqual(self.calls, ["radarr:1:"], out)

    def test_one_that_costs_more_than_the_cap_still_gets_its_turn(self):
        with mock.patch.object(T, "search_cost", lambda m, c, a, r: 2):
            out = self.sweep(max_searches_per_day=1)
        self.assertEqual(self.calls, ["radarr:3:"], out)

    def test_a_timed_out_interactive_search_is_sent_once_and_counted(self):
        sent = []

        class Slow(T.Client):
            def _send(self, method, path, data):
                sent.append((path, self.timeout, list(self.retry_waits)))
                raise TimeoutError("timed out")
        cli = Slow("http://arr.example", "k", "radarr", "radarr", True)

        def search(model, c, app, r, near):
            self.calls.append(T.target_key(r))
            return T.search_min_tier(model, cli, app, r, "qxr", near)
        out = self.sweep(search=search)
        self.assertEqual([(p, w) for p, _t, w in sent], [("/release?movieId=3", []), ("/release?movieId=1", [])], out)
        self.assertTrue(cli.retry_waits)                              # only for that one call
        with open(self.st_path) as fh:
            self.assertEqual(T.searches_today(json.load(fh)), 2)

    def sent_with(self, answer, method="POST", **sw):
        """one batch where the arr took the search and `answer` (an exception, or bytes) came back -> (the /command
        POSTs sent, the run's output)"""
        sent = []

        class Arr(T.Client):
            def _send(self, m, path, data):
                sent.append((m, path))
                if isinstance(answer, BaseException):
                    raise answer
                return answer
        cli = Arr("http://arr.example", "k", "radarr", "radarr", False, retry_waits=[])
        real = T.search_target
        out = self.sweep(search=lambda model, c, app, r, near: real(model, cli, app, r, near), **sw)
        return [p for _m, p in sent], out

    def counted(self):
        if not os.path.exists(self.st_path):
            return 0
        with open(self.st_path) as fh:
            return T.searches_today(json.load(fh))

    def test_a_search_with_a_bad_answer_counts(self):
        """C4-2: the caps protect the indexers, and the arr took these searches"""
        for e in (RuntimeError("POST /command: HTTP 502 bad gateway"), RuntimeError("POST /command: HTTP 500 oops"),
                  TimeoutError("timed out"), ConnectionError("POST /command: IncompleteRead"),
                  RuntimeError(T.not_json_hint("POST", "/command", b'{"id": 5, "na'))):
            with self.subTest(str(e)):
                for f in (self.st_path, os.path.join(self.model.state_dir, "sweep-meta.json")):
                    if os.path.exists(f):
                        os.remove(f)
                sent, out = self.sent_with(e, max_searches_per_day=1)
                self.assertEqual((sent, self.counted()), (["/command"], 1), out)       # the cap of 1 holds
                self.assertIn("it was sent, so it counts", out)

    def test_a_search_that_never_arrived_does_not_count(self):
        for e in (RuntimeError("POST /command: HTTP 400 no"), RuntimeError("POST /command: HTTP 401 (wrong API key)"),
                  ConnectionRefusedError("refused"), T.urllib.error.URLError(T.socket.gaierror("no such host")),
                  T.urllib.error.URLError(OSError(T.errno.EHOSTUNREACH, "No route to host")),
                  T.urllib.error.URLError(OSError(T.errno.ENETUNREACH, "Network is unreachable"))):
            with self.subTest(str(e)):
                sent, out = self.sent_with(e)
                self.assertEqual((len(sent), self.counted()), (2, 0), out)

    def test_a_stop_while_a_search_is_out_counts_it(self):
        with self.assertRaises(T.Terminated):
            self.sent_with(T.Terminated("SIGTERM"))
        self.assertEqual(self.counted(), 1)

    def test_a_refused_grab_after_the_interactive_search_counts_it(self):
        def search(model, c, app, r, near):
            T.send_search(lambda: [], r)
            raise RuntimeError("POST /release: HTTP 404 gone")
        self.sweep(search=search)
        self.assertEqual(self.counted(), 2)

    def test_three_unclear_answers_in_a_row_end_the_run(self):
        tries = []

        def search(model, c, app, r, near):
            tries.append(r["id"])
            T.send_search(mock.Mock(side_effect=TimeoutError("timed out")), r)

        def five(p):
            rows = [r for rs in p.values() for r in rs]
            for lane in p:
                p[lane] = []
            p["missing"] = [dict(rows[0], id=1000 + i, lane="missing", skip="", guard=None, hot=False) for i in range(5)]
        with mock.patch.object(T, "files_changed", lambda *a: ""):
            out = self.sweep(search=search, plan_hook=five, lanes={"missing": 20})
        self.assertEqual((len(tries), self.counted()), (3, 3), out)
        self.assertIn("3 searches in a row got no clear answer; ending this run", out)
        self.assertNotIn(T.SWEEP_NOTHING_LEFT, out)


class CleanEnds(_Sweep):
    def test_a_stop_during_the_first_reads_is_a_clean_end(self):
        self.ready()
        stop = os.path.join(self.model.state_dir, "sweep.stop")
        open(stop, "w").close()
        with mock.patch.object(T, "sweep_plan", side_effect=T.StopRequested("GET /movie: HTTP 502")):
            rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(stop))
        with mock.patch.object(T, "sweep_plan", side_effect=T.Terminated("SIGTERM")):
            with self.assertRaises(T.Terminated):
                self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)

    def test_a_run_says_when_nothing_is_left(self):
        out = self.sweep()
        self.assertIn(T.SWEEP_NOTHING_LEFT, out)
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)
        self.assertIn(T.SWEEP_NOTHING_LEFT, out)
        self.seed_state(0)
        os.remove(T.state_path(self.model, "sweep-meta.json"))
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=1, pause=None, max_batches=1)
        self.assertNotIn(T.SWEEP_NOTHING_LEFT, out)                   # one still waits for its turn


class SweepCrossSeed(_Sweep):
    def setUp(self):
        super().setUp()
        self.model.c["cross_seed"] = {"url": "http://cross-seed.example:2468", "api_key_env": "CROSS_SEED_API_KEY",
                                      "trigger_after_upgrade": True}
        self.seen = []

    def test_the_sweep_calls_the_trigger_with_apply(self):
        def xs(model, clients, state, apply, **kw):
            self.seen.append((sorted(clients), apply))
            return 0
        with mock.patch.object(T, "cross_seed_after_upgrade", xs):
            out = self.sweep()
        self.assertEqual(self.seen, [(["radarr", "radarr-archive", "sonarr"], True)], out)
        self.assertEqual(len(self.calls), 2, out)

    def test_a_failing_trigger_does_not_stop_the_sweep(self):
        with mock.patch.object(T, "cross_seed_after_upgrade", side_effect=RuntimeError("cross-seed down")):
            out = self.sweep()
        self.assertIn("cross-seed trigger skipped: cross-seed down", out)
        self.assertEqual(self.calls, ["radarr:3:", "radarr:1:"], out)  # the batch still searches

    def test_off_means_not_called(self):
        self.model.c["cross_seed"]["trigger_after_upgrade"] = False
        with mock.patch.object(T, "cross_seed_after_upgrade", side_effect=AssertionError("called")):
            self.sweep()
        self.assertEqual(len(self.calls), 2)


class TriggerCommand(unittest.TestCase):
    """arrtool cross-seed-trigger: read-only, lists what the sweep would send and sends nothing"""
    setUp = B5.CrossSeed.setUp                          # its history fixture, without running its tests twice
    model = B5.CrossSeed.model

    def run_it(self, model):
        os.makedirs(os.path.join(self.d, "state"), exist_ok=True)
        args = type("A", (), {"only": None})()
        buf = io.StringIO()
        with mock.patch.object(T, "connect", lambda m, only=None, **kw: self.clients), \
                mock.patch.object(T, "_read_sweep_state", lambda m: dict(self.state)), \
                mock.patch.object(T, "CrossSeedClient", side_effect=AssertionError("built a cross-seed client")), \
                mock.patch.object(T._SIDE_OPENER, "open", side_effect=AssertionError("sent")), \
                mock.patch.object(T, "banner", lambda *a, **k: None), \
                mock.patch.dict(os.environ, {"CROSS_SEED_API_KEY": "k" * 24}), redirect_stdout(buf):
            rc = T.cmd_cross_seed_trigger(model, args)
        return rc, buf.getvalue()

    def test_dry_run_lists_one_import_and_sends_nothing(self):
        rc, out = self.run_it(self.model(on=True))
        self.assertEqual(rc, 0, out)
        self.assertIn("CROSS-SEED TRIGGER (dry run): 1 import(s) the upgrade search caused", out)
        self.assertNotIn("the trigger is off", out)

    def test_dry_run_says_when_the_trigger_is_off(self):
        rc, out = self.run_it(self.model(on=False))
        self.assertEqual(rc, 0, out)
        self.assertIn("CROSS-SEED TRIGGER (dry run): 1 import(s)", out)
        self.assertIn("the trigger is off (cross_seed.trigger_after_upgrade)", out)


if __name__ == "__main__":
    unittest.main()
