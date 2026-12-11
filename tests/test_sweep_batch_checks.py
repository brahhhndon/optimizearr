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
