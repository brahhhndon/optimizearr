"""The per-search checks inside a sweep batch (hourly and daily caps mid-batch, already
downloading, a protected library's missing file, a failed search, the snooze streak) and the sweep's cross-seed
trigger call, plus the read-only cross-seed-trigger command.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import datetime, io, json, os, random, sys, threading, time, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_runtime_resilience as R3  # noqa: E402
import test_sweep_extras as B5  # noqa: E402
import test_decisions as D  # noqa: E402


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

    def test_a_hold_for_a_name_that_is_no_library_is_said_and_stops_nothing(self):
        """1.2.10: a library renamed by hand in the config file"""
        out = self.sweep(hold_hdr={"radarr-old": True}, hold_lossless={"radarr-old": True})
        self.assertEqual(self.calls, ["radarr:3:", "radarr:1:"], out)
        self.assertEqual(out.count("is set for radarr-old, which is no library in the config"), 1, out)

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
        def queued(clients, failed=None, stuck=()):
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


class KindsTakeTurns(_Sweep):
    """1.3.0 (F6-4): a run starts with the kind searched longest ago, and the preview file shows the same order"""

    def test_the_run_and_its_preview_go_by_it(self):
        def two(p):
            rows = [r for rs in p.values() for r in rs]
            for lane in p:
                p[lane] = []
            p["x264"] = [dict(rows[0], id=1000 + i, lane="x264", skip="", guard=None, hot=False) for i in range(3)]
            p["missing"] = [dict(rows[0], id=2000 + i, lane="missing", skip="", guard=None, hot=False) for i in range(3)]
        with open(os.path.join(self.model.state_dir, "sweep-meta.json"), "w") as fh:
            json.dump({"radarr:900:": {"lane": "x264", "last": time.time() - 90000}}, fh)
        with mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(T, "lossless_now", lambda *a: ""):
            out = self.sweep(plan_hook=two, max_searches_per_day=1)
        self.assertEqual(self.calls, ["radarr:2000:"], out)
        with open(os.path.join(self.model.state_dir, T.SWEEP_PREVIEW_FILE)) as fh:
            self.assertEqual([r["id"] for r in json.load(fh)["first"]][:2], [2000, 1000])


class RetryAfterRelease(_Sweep):
    """1.3.0 (F6-2): recent_release_retry works during a long run with a backlog, inside every limit"""
    RETRY = {"hours": 24, "every_hours": 2, "max_per_day": 20}

    def run_hours(self, hours, out_at=2.5, on_read=None, **sw):
        """400 x264 files to search, and a movie that comes out out_at hours after the start -> [(hours in, id, lane)]"""
        start = time.time()
        clock, sent = [start], []
        self.radarr.wanted_missing_records = []
        real = T.wanted_targets
        self.reads = []

        def pause(s, _stop):
            clock[0] += s + 0.1

        def wanted(model, clients, sw_, lane, prov=None):
            if lane == "missing":
                h = (clock[0] - start) / H
                self.reads.append(h)
                self.radarr.wanted_missing_records = [] if h < out_at else [
                    {"id": 700, "title": "Made Up New", "isAvailable": True, "digitalRelease": _iso(start + out_at * H)}]
                if on_read:
                    on_read(h)
            return real(model, clients, sw_, lane, prov)

        def search(model, cli, app, r, near, recheck=None):
            sent.append(((clock[0] - start) / H, r["id"], r["lane"]))
            return "searched", None, True

        def plan(*a, **kw):
            p = real_plan(*a, **kw)
            base = next(r for rs in p.values() for r in rs)
            p["x264"] = [dict(base, id=1000 + i, lane="x264", skip="", guard=None, path=None, title=f"Made Up {i}")
                         for i in range(400)]
            return p
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **dict(
            {"max_searches_per_hour": 20, "max_searches_per_day": 0, "lanes": {"missing": 10}, "repair_imports": False,
             "recent_release_retry": self.RETRY}, **sw))
        self.ready()
        real_plan = T.sweep_plan
        with mock.patch.object(T, "search_target", search), mock.patch.object(T, "sweep_plan", plan), \
                mock.patch.object(T, "wanted_targets", wanted), mock.patch.object(T, "files_changed", lambda *a: ""), \
                mock.patch.object(T, "lossless_now", lambda *a: ""), mock.patch.object(T, "nap", pause), \
                mock.patch.object(T, "sweep_guards", CostlySearches.only_caps), \
                mock.patch.object(time, "time", lambda: clock[0]), mock.patch.object(T, "running_timer", lambda: clock[0]):
            rc, self.out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=900, max_batches=hours * 4)
        self.assertEqual(rc, 0, self.out[-2000:])
        for t, _i, _l in sent:
            self.assertLessEqual(sum(t - 1 < x <= t for x, _j, _k in sent), 20)
        return sent

    def test_a_release_that_comes_out_during_the_run_is_searched_again_and_again(self):
        sent = self.run_hours(14)
        at = [t for t, i, _l in sent if i == 700]
        self.assertGreaterEqual(len(at), 4, self.out[-3000:])
        self.assertLess(at[0], 2.5 + 1.6)                                       # the next hourly read, and first in its batch
        self.assertTrue(all(b - a >= 2 for a, b in zip(at, at[1:])), at)
        x = [i for _t, i, lane in sent if lane == "x264"]
        self.assertEqual(x, [1000 + i for i in range(len(x))])                  # the others: in their order, none twice
        self.assertGreater(len(x), 200)
        self.assertLess(len(self.reads), 16)

    def test_the_missing_share_holds_for_them_too(self):
        sent = self.run_hours(14, lanes={"missing": 2})
        self.assertEqual(len([1 for _t, i, _l in sent if i == 700]), 2)

    def test_off_reads_the_list_once(self):
        self.assertFalse([1 for _t, i, _l in self.run_hours(6, recent_release_retry=None) if i == 700])
        self.assertEqual(len(self.reads), 1)

    def test_a_list_or_history_that_cant_be_read_keeps_the_old_one(self):
        def fail(h):
            if h > 0.5:
                raise RuntimeError("down")
        sent = self.run_hours(4, on_read=fail)
        self.assertIn("missing list not read again: down", self.out)
        self.assertGreater(len(sent), 60)
        real, n = T.recent_grabs, []

        def grabs(clients, days, failed=None):
            n.append(1)
            if len(n) > 1:
                failed.add("radarr")
            return real({}, days, failed)
        with mock.patch.object(T, "recent_grabs", grabs):
            self.assertFalse([1 for _t, i, _l in self.run_hours(6) if i == 700])
        self.assertGreater(len(n), 3)

    def test_what_the_list_read_again_leaves_out_and_puts_first(self):
        t = time.time()
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, recent_release_retry=self.RETRY)
        rec = lambda i, h: {"id": i, "title": f"Made Up {i}", "isAvailable": True, "digitalRelease": _iso(t - h * H)}  # noqa: E731
        self.radarr.wanted_missing_records = [rec(701, 900), rec(702, 90), rec(703, 5), rec(704, 6), rec(705, 7), rec(706, 3)]
        old = {"instance": "sonarr", "app": "sonarr", "id": 9, "season": 1, "lane": "missing", "title": "Kept", "released": None,
               "last_search": None, "missing": [], "episodes": [1, 2, 3], "reason": "", "skip": "", "gbh": 0, "gain": 0}
        plan = {"x264": [{"instance": "radarr", "app": "radarr", "id": 705, "season": "", "lane": "x264", "skip": ""}],
                "missing": [old]}
        state = {"radarr:704:": t - 3 * H, "radarr:706:": t - H, T.OLDEST_KEY: t - H}
        self.assertTrue(T.missing_again(self.model, self.clients, self.model.c["sweep"], {}, state, plan, {"radarr", "sonarr"}))
        self.assertEqual([r["id"] for r in plan["missing"] if not r["skip"]], [703, 704, 702, 701, 9])
        self.assertIn("searched in the last", next(r["skip"] for r in plan["missing"] if r["id"] == 706))     # too soon
        plan["missing"] = [old]                                                 # a library that isn't this run's is left out
        T.missing_again(self.model, self.clients, self.model.c["sweep"], {}, state, plan, {"sonarr"})
        self.assertEqual([r["id"] for r in plan["missing"]], [9])


class OldestMissing(_Sweep):
    def test_its_search_takes_the_place_for_today(self):
        """1.3.0 (F6-7): only when it was really sent"""
        def one(oldest):
            def hook(p):
                rows = [r for rs in p.values() for r in rs]
                for lane in p:
                    p[lane] = []
                p["missing"] = [dict(rows[0], id=2000 + oldest, lane="missing", skip="", guard=None, oldest=oldest)]
            return hook
        for oldest in (False, True):
            with self.subTest(oldest), mock.patch.object(T, "files_changed", lambda *a: ""), \
                    mock.patch.object(T, "lossless_now", lambda *a: ""):
                out = self.sweep(plan_hook=one(oldest))
                with open(self.st_path) as fh:
                    self.assertEqual(T.OLDEST_KEY in json.load(fh), oldest, out)
        self.assertEqual(self.calls, ["radarr:2000:", "radarr:2001:"])


class SameReleaseAgain(_Sweep):
    """1.3.0 (opt-1002): with a minimum rank, the release a movie's file came from isn't grabbed again"""
    HAS, NEW = "Fast.Five.2011.1080p.BluRay.x265-Tigole", "Fast.Five.2011.1080p.BluRay.x265.r2-Tigole"

    def test_only_when_the_record_names_exactly_this_file(self):
        class Cli:
            def __init__(self, offers):
                self.sent, self.offers = [], offers

            def get(self, path):
                return self.offers

            def post(self, path, body):
                self.sent.append(body["guid"])
        offer = lambda t, sc: {"title": t, "customFormatScore": sc, "approved": True, "guid": t, "indexerId": 1}  # noqa: E731
        both = [offer(self.HAS, 3000), offer(self.NEW, 2900)]
        r = {"instance": "radarr", "id": 1, "season": "", "file_ids": [40]}
        for row, ids, want in (([1, 5, 9, "Search", 40, "x", 9, self.HAS], [40], None),
                               ([1, 5, 9, "Search", 41, "x", 9, self.HAS], [40], self.HAS),          # another file's row
                               ([1, 5, 9, "Search", None, "x", 9, self.HAS], [40], self.HAS),        # an old row: no file id
                               ([1, 5, 9, "manual", 40, self.HAS, 9, None], [40], self.HAS),         # not known as grabbed
                               ([2, 5, 9, "Search", 40, "x", 9, self.HAS], [40], self.HAS),          # another movie's
                               ([1, 5, 9, "Search", 40, "x", 9, self.HAS], [], self.HAS),            # no file
                               ([1, 5, 9, "Search", 40, "x", 9, self.HAS], None, self.HAS)):
            with self.subTest(row=row, ids=ids):
                T.write_json_atomic(T.state_path(self.model, T.PROV_FILE), {
                    "schema": 1, "instances": {"radarr": {"app": "radarr", "imports": {"7": row}}}})
                cli = Cli(both)
                self.assertEqual(T.search_min_tier(self.model, cli, "radarr", dict(r, file_ids=ids), "tigole"), want)
                self.assertEqual(cli.sent, [want] if want else [])                 # never the next lower one instead
        for row, want in ((dict(r, lane="missing", season=1), self.HAS), (dict(r, season=1, files=[40], season_files=[40, 41]), self.HAS),
                          (dict(r, season=1, files=[40], season_files=[40]), None)):
            T.write_json_atomic(T.state_path(self.model, T.PROV_FILE), {"schema": 1, "instances": {"radarr": {
                "app": "radarr", "imports": {"7": [1, 5, 9, "Search", 40, "x", 9, self.HAS]}}}})
            self.assertEqual(T.search_min_tier(self.model, Cli(both), "radarr", row, "tigole"), want, row)
        better = Cli([offer(self.NEW, 3100)] + both[:1])                # a higher one is taken as before
        self.assertEqual(T.search_min_tier(self.model, better, "radarr", dict(r), "tigole"), self.NEW)

    def test_a_movie_the_note_and_the_page_say_why(self):
        self.model.dec["sweep_min_tier"] = "tigole"
        T.write_json_atomic(T.state_path(self.model, T.PROV_FILE), {"schema": 1, "instances": {"radarr": {
            "app": "radarr", "imports": {"7": [1, 5, 9, "Search", 40, "x", 9, self.HAS]}}}})
        row = lambda t, sc: {"title": t, "customFormatScore": sc, "approved": True, "guid": t, "indexerId": 1}  # noqa: E731
        sent, r = [], {"instance": "radarr", "id": 1, "season": "", "title": "Fast Five", "lane": "x264", "file_ids": [40], "score": 9}
        cli = SimpleNamespace(get=lambda p: [row(self.HAS, 3000), row(self.NEW, 2900)], post=lambda p, b: sent.append(b))
        note, grabbed, pending = T.search_target(self.model, cli, "radarr", r, {})
        self.assertEqual((note, grabbed, pending, sent), (f"nothing grabbed: {T.SAME_RELEASE_WORDS}", None, False, []))
        T.log_search(self.model, r, "radarr", "nothing")
        (h,) = T.load_sweep_history(T.state_path(self.model, "sweep-history.jsonl"))
        end = T.search_end(dict(T.search_result(self.model, h, None, [], time.time(), {}, 0), at=h["at"]))
        self.assertEqual(S.search_end_words(end), "nothing grabbed: the best release is the one its file came from")
        cli.get = lambda p: []                                          # the next time nothing is there: not said again
        self.assertEqual(T.search_target(self.model, cli, "radarr", r, {})[0], "nothing at the minimum rank")
        T.log_search(self.model, r, "radarr", "nothing")
        self.assertNotIn("same", T.load_sweep_history(T.state_path(self.model, "sweep-history.jsonl"))[-1])


class ClearedAfterTheAudit(_Sweep):
    """1.3.0 (S11-6): what is kept of titles a library no longer lists, only when it answered"""
    ITEMS = [{"id": 1}, {"id": 5}, {"id": 9}]

    def setUp(self):
        super().setUp()
        self.t = time.time()
        old = self.t - 60 * 86400
        self.meta = {"_data_sha": self.model.tool_info().get("data_sha"), "radarr:1:": {"last": old},
                     "radarr:2:": {"last": old, "streak": 2},
                     "radarr:12:": {"last": old}, "sonarr:2:1": {"last": old}, "radarr:3:": {"last": self.t - 5 * 86400}}
        for i, kw in enumerate(({"manual": "forever", "next": T.SNOOZE_FOREVER}, {"was_skipped": ["7", 1]}, {"allow": {"guards": ["until"]}},
                                {"own": {"rounds": 1}}, {"loop_rest": "x"}, {"fix_rest": 1}, {"pending": 5}, {"hot_last": self.t})):
            self.meta[f"radarr:2:{100 + i}"] = dict({"last": old}, **kw)
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"), self.meta)
        row = lambda i: [i, 5, 9, "Search", 40 + i, "x", 9, "y"]  # noqa: E731
        T.write_json_atomic(T.state_path(self.model, T.PROV_FILE), {"schema": 1, "instances": {
            n: {"app": n, "read": 1, "read_to": "2026-01-01T00:00:00Z", "imports": {str(i): row(i) for i in (1, 2, 12)}} for n in ("radarr", "sonarr")}})
        self.posters = os.path.join(self.model.state_dir, T.POSTER_DIR, "radarr")
        os.makedirs(self.posters)
        for f, days in (("1.jpg", 60), ("2.jpg", 60), ("2.miss", 60), ("3.jpg", 5), ("12.jpg", 60), ("note.txt", 60)):
            p = os.path.join(self.posters, f)
            open(p, "w").close()
            os.utime(p, (self.t - days * 86400,) * 2)

    def left(self):
        with open(T.state_path(self.model, "sweep-meta.json")) as fh:
            meta = json.load(fh)
        return (set(self.meta) - set(meta), {n: sorted(c["imports"], key=int) for n, c in T.load_provenance(self.model).items()},
                sorted(os.listdir(self.posters)))

    WHOLE = (set(), {"radarr": ["1", "2", "12"], "sonarr": ["1", "2", "12"]}, ["1.jpg", "12.jpg", "2.jpg", "2.miss", "3.jpg", "note.txt"])
    CLEARED = ({"radarr:2:"}, {"radarr": ["1", "12"], "sonarr": ["1", "2", "12"]}, ["1.jpg", "12.jpg", "3.jpg", "note.txt"])

    def test_only_what_nothing_reads(self):
        rep = []
        for none in ([], None, [None], [{"id": "x"}]):
            T.drop_unlisted(self.model, "radarr", none, rep)
        self.assertEqual((self.left(), rep), (self.WHOLE, []))
        T.drop_unlisted(self.model, "radarr", self.ITEMS, rep)
        self.assertEqual(self.left(), self.CLEARED)
        self.assertEqual(rep, ["- cleared from this tool's own state, for titles no longer in the library: "
                               "1 import, 1 row of the upgrade search, 2 posters"])
        T.drop_unlisted(self.model, "radarr", self.ITEMS, rep)
        self.assertEqual(len(rep), 1)                                   # nothing left: nothing written, nothing said

    def test_a_running_search_takes_it_in_and_a_skip_pressed_since_stays(self):
        def busy(_held):
            raise AssertionError
        lock = T.take_sweep_lock(T.state_path(self.model, "sweep.lock"), busy)
        try:
            T.drop_unlisted(self.model, "radarr", self.ITEMS, [])
            self.assertEqual(self.left()[0], set())                     # its file: only the search writes it now
            meta = T.load_meta(self.model)
            T.take_sweep_inbox(self.model, meta)
            self.assertEqual(self.left(), self.CLEARED)
        finally:
            lock.release()
        meta = {"radarr:2:": {"manual": "7", "next": self.t + 9e5}, "radarr:4:": {"last": 5}}
        T.sweep_change_apply(meta, {"key": "", "gone": ["radarr:2:", "radarr:4:", "radarr:8:"]})
        self.assertEqual(list(meta), ["radarr:2:"])

    def test_a_history_read_meanwhile_loses_nothing(self):
        """the search reads its history now: what it learned is written, and the cleaning waits for the next audit"""
        rec = {"id": 77, "eventType": "downloadFolderImported", "date": "2026-02-01T00:00:00Z", "movieId": 5, "downloadId": "x",
               "sourceTitle": "New", "customFormatScore": 5, "data": {"fileId": "50"}}

        def history(cli, since, kinds, **kw):
            T.drop_unlisted(self.model, "radarr", self.ITEMS, [])      # the audit, between the search's read and its write
            self.assertEqual(self.left()[1]["radarr"], ["1", "2", "12"])
            return [rec]
        with mock.patch.object(T, "history_since", history):
            T.read_provenance(self.model, {"radarr": (None, "radarr")}, {}, always=True)
        now_ = self.left()[1]["radarr"]
        self.assertIn("2", now_)
        T.drop_unlisted(self.model, "radarr", self.ITEMS, [])
        self.assertEqual(self.left()[1]["radarr"], [k for k in now_ if k != "2"])
        self.assertGreater(len(now_), 3)                                # the new import is there, before and after

    def test_the_audit_does_it_and_never_stops_for_it(self):
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"), dict(self.meta, **{"radarr:0:": {"last": 5}}))
        rc, out = self.run_cmd(T.cmd_audit, only=None)
        self.assertEqual(rc, 0, out[-900:])
        self.assertIn("for titles no longer in the library: 1 row of the upgrade search", out)
        with open(T.state_path(self.model, "sweep-meta.json"), "w") as fh:
            fh.write("{broken")
        T.write_json_atomic(T.state_path(self.model, "sweep-provenance.json"), {"instances": {"radarr": {"imports": {"1": [0, 1]}}}})
        with mock.patch.object(T, "load_provenance", side_effect=RuntimeError("disk")):
            rc, out = self.run_cmd(T.cmd_audit, only=None)
        self.assertEqual(rc, 0, out[-900:])
        self.assertIn("what is kept of removed titles was not cleared: disk", out)


class ClockRanAhead(_Sweep):
    """1.3.0 (S9-6): searches stamped days ahead by a clock that is right again"""
    def day(self, start, hours, stamps, meta=None):
        """a start every hour from `start`, as the service does -> the hours it searched at"""
        self.seed_state(0)
        with open(self.st_path, "w") as fh:
            json.dump(stamps, fh)
        if meta:
            T.save_meta(self.model, meta)
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, max_searches_per_day=20, lanes={"x264": 2})
        self.ready()
        at = []
        for h in range(hours):
            before = len(self.calls)
            with mock.patch.object(T.time, "time", lambda _h=h: start + _h * 3600), \
                    mock.patch.object(T, "running_timer", lambda _h=h: start + _h * 3600), \
                    mock.patch.object(T, "search_target", self.search), \
                    mock.patch.object(T, "sweep_guards", lambda *a: ""), mock.patch.object(T, "settle_results_quietly", lambda *a, **k: None):
                rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1)
            self.assertEqual(rc, 0, out)
            at += [h] * (len(self.calls) - before)
        return at

    def test_the_daily_limit_is_free_a_day_later_and_not_before(self):
        t = time.time()
        got = self.day(t, 27, {f"radarr:{900 + i}:": t + 3 * 86400 for i in range(20)})
        self.assertEqual(got, [25, 25])                      # the first start's now + 24 h; neither at once nor after 96 h

    def test_a_kinds_daily_share_too(self):
        t = time.time()
        ahead = t + 3 * 86400
        got = self.day(t, 27, {}, {"radarr:900:": {"lane": "x264", "last": ahead, "earlier": [[ahead - 60, "x264", False]]}})
        self.assertEqual(got, [25, 25])

    def test_only_stamps_ahead_are_changed(self):
        state = {"radarr:1:": 50.0, "radarr:2:": 500.0, "radarr:2:@500.000#1": 500.0, "_wait:radarr:3:": 900.0}
        meta = {"radarr:2:": {"last": 500.0, "hot_last": 500.0, "next": 900, "earlier": [[40.0, "x264", False], [400.0, "x264", True]]},
                "_data_sha": "x"}
        self.assertTrue(T.stamps_to_now(state, meta, 100.0))
        self.assertEqual(state, {"radarr:1:": 50.0, "radarr:2:": 100.0, "radarr:2:@500.000#1": 100.0, "_wait:radarr:3:": 900.0})
        self.assertEqual(meta["radarr:2:"], {"last": 100.0, "hot_last": 100.0, "next": 900,
                                             "earlier": [[40.0, "x264", False], [100.0, "x264", True]]})
        self.assertFalse(T.stamps_to_now(state, meta, 100.0))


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

    def movie(self, **change):
        """a plan_hook: Barbershop is changed in Radarr once the list is made"""
        return lambda _plan: next(m for m in self.radarr.items if m["id"] == 3).update(change)

    def test_a_movie_unmonitored_after_the_plan_is_not_searched(self):
        out = self.sweep(plan_hook=self.movie(monitored=False))
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("not searched, it is no longer monitored: radarr Barbershop", out)

    def test_nor_one_whose_files_were_not_listed(self):
        def hook(plan):
            self.movie(monitored=False)(plan)
            for r in (r for rs in plan.values() for r in rs):
                r["file_ids"] = None
        out = self.sweep(plan_hook=hook)
        self.assertEqual(self.calls, ["radarr:1:"], out)

    def test_nor_one_tagged_to_be_left_out_since(self):
        real = self.radarr.get
        with mock.patch.object(self.radarr, "get", lambda p: [{"id": 5, "label": "leave"}] if p == "/tag" else real(p)):
            out = self.sweep(plan_hook=self.movie(tags=[5]), exclude_tags=["leave"])
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("not searched, it has a tag in sweep.exclude_tags: radarr Barbershop", out)

    def test_nor_one_in_a_keep_profile_since(self):
        def hook(plan):
            self.radarr.profiles.append(dict(self.radarr.profiles[0], id=77, name="1080p · Keep"))
            self.movie(qualityProfileId=77)(plan)
        out = self.sweep(plan_hook=hook, skip_keep=True)
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("not searched, its profile is '1080p · Keep' now: radarr Barbershop", out)

    def test_nor_one_in_a_keep_profile_with_upgrades_on_while_skip_keep_is_off(self):
        """1.3.0 (opt-1000)"""
        def hook(plan):
            self.radarr.profiles.append(dict(self.radarr.profiles[0], id=77, name="1080p · Keep", upgradeAllowed=True))
            self.movie(qualityProfileId=77)(plan)
        out = self.sweep(plan_hook=hook, skip_keep=False)
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("not searched, its profile is '1080p · Keep' now: radarr Barbershop", out)

    def test_nor_one_whose_profile_allows_no_upgrades_since(self):
        """1.3.0 (opt-168): the title moved into such a profile, or its own had them turned off; a missing file is still searched"""
        def moved(_plan, lane=None):
            self.radarr.profiles.append(dict(self.radarr.profiles[0], id=77, name="As it is", upgradeAllowed=False))
            self.movie(qualityProfileId=77)(_plan)
            for r in (r for rs in _plan.values() for r in rs):
                r["lane"] = lane or r["lane"]
        out = self.sweep(plan_hook=moved, skip_keep=False)
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("not searched, its profile 'As it is' allows no upgrades now: radarr Barbershop", out)
        os.remove(self.st_path)
        self.calls.clear()
        self.radarr.profiles = [p for p in self.radarr.profiles if p["id"] != 77]
        self.movie(qualityProfileId=1)(None)
        out = self.sweep(plan_hook=lambda p: moved(p, "missing"), skip_keep=False)
        self.assertEqual(sorted(self.calls), ["radarr:1:", "radarr:3:"], out)

    def test_what_the_app_says_is_read_for_each_and_our_own_formats_once(self):
        """1.3.0 (opt-168): Builder.build() once per library and run, the title and the profiles live"""
        n, reads, real, get = [], [], T.Builder.build, self.radarr.get

        def build(b, *a, **kw):
            n.append(b.name)
            return real(b, *a, **kw)

        def hook(_plan):
            n.clear()
            reads.clear()
        with mock.patch.object(T.Builder, "build", build), \
                mock.patch.object(self.radarr, "get", lambda p: reads.append(p) or get(p)):
            out = self.sweep(plan_hook=hook, repair_imports=False)
        self.assertEqual(self.calls, ["radarr:3:", "radarr:1:"], out)
        self.assertLessEqual(n.count("radarr"), 2, n)              # one is the start's own check (formats_gone)
        for i in (1, 3):
            self.assertGreaterEqual(reads.count(f"/movie/{i}"), 2)
        self.assertGreaterEqual(reads.count("/qualityprofile"), 2)

    def test_nor_one_in_a_profile_on_its_way_out(self):
        """1.2.8 (L2-5, H3-1): put into one that delete_profiles names since the list was made; Keep has no part in it"""
        def hook(plan):
            self.radarr.profiles.append(dict(self.radarr.profiles[0], id=77, name="Old one"))
            self.movie(qualityProfileId=77)(plan)
        self.model.c["instances"]["radarr"]["delete_profiles"] = ["Old one"]
        out = self.sweep(plan_hook=hook, skip_keep=False)
        self.assertEqual(self.calls, ["radarr:1:"], out)
        self.assertIn("not searched, its profile 'Old one' is in the library's delete_profiles", out)

    def sonarr_row(self, **change):
        series = {"id": 1, "monitored": True, "tags": [], "qualityProfileId": 4, "seasons": [{"seasonNumber": 1, "monitored": True}]}
        eps = [{"id": i, "seasonNumber": 1, "monitored": True} for i in (1, 2, 3)]
        r = dict({"instance": "sonarr", "app": "sonarr", "id": 1, "season": 1, "lane": "missing", "episodes": [1, 2],
                  "file_ids": None}, **change)

        def get(p):
            if isinstance(p, str) and p in answers:
                if isinstance(answers[p], Exception):
                    raise answers[p]
                return answers[p]
            raise RuntimeError("HTTP 404")
        answers = {"/series/1": series, "/episode?seriesId=1": eps,
                   "/qualityprofile": [{"id": 4, "name": "HD", "upgradeAllowed": True}]}
        cli = SimpleNamespace(get=get)
        return r, series, eps, answers, lambda: T.files_changed(self.model, cli, "sonarr", r)

    def test_sonarr_the_series_the_season_and_the_episodes(self):
        self.model.c["sweep"] = {}
        r, series, eps, _a, why = self.sonarr_row()
        self.assertEqual((why(), r["episodes"]), ("", [1, 2]))
        eps[0]["monitored"] = False                                  # one of two: only the other is searched
        self.assertEqual((why(), r["episodes"]), ("", [2]))
        eps[1]["monitored"] = False
        self.assertEqual(why(), "its episodes are no longer monitored")
        series["monitored"] = False
        self.assertEqual(why(), "it is no longer monitored")
        r, series, eps, _a, why = self.sonarr_row(episodes=[1, 2, 3])        # a season search stays one
        eps[0]["monitored"] = False
        self.assertEqual((why(), r["episodes"]), ("", [1, 2, 3]))
        for e in eps:
            e["monitored"] = False
        self.assertEqual(why(), "its episodes are no longer monitored")
        r, series, eps, _a, why = self.sonarr_row(lane="x264", episodes=None)
        self.assertEqual(why(), "")
        series["seasons"][0]["monitored"] = False
        self.assertEqual(why(), "its season is no longer monitored")

    def test_sonarr_what_cannot_be_read_is_not_searched(self):
        self.model.c["sweep"] = {}
        for path, answer in (("/series/1", RuntimeError("HTTP 500")), ("/series/1", {"id": 2, "monitored": True}),
                             ("/episode?seriesId=1", RuntimeError("HTTP 500")), ("/episode?seriesId=1", None),
                             ("/qualityprofile", RuntimeError("HTTP 500")), ("/qualityprofile", [])):
            with self.subTest(path=path, answer=answer):
                _r, _s, _e, answers, why = self.sonarr_row()
                answers[path] = answer
                self.assertIn("can't be read again", why())
        self.model.c["sweep"] = {"exclude_tags": ["leave"]}
        self.assertIn("can't be read again", self.sonarr_row()[4]())          # its tags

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
        T.note_searches(st, "radarr:1:", t + 9 * 86400)               # nine days on: the old ones are gone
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
        self.assertEqual(cost(dict(r, episodes=[1, 2])), 2)           # by episode: no season search, one for each
        self.assertEqual(cost(dict(r, anime=False)), 1)
        self.sonarr.version = "5.0.0.1"
        self.assertEqual(cost(r), 1)

    def test_one_that_does_not_fit_lets_the_others_go_first(self):
        self.seed_state(2)
        with mock.patch.object(T, "search_cost", lambda m, c, a, r: 2 if r["id"] == 3 else 1):
            out = self.sweep(max_searches_per_day=3)
        self.assertEqual(self.calls, ["radarr:1:"], out)

    def test_but_not_when_that_would_delay_it(self):
        """it needs the whole limit: a search sent now would still count when the older one no longer does"""
        self.seed_state(1)
        with mock.patch.object(T, "search_cost", lambda m, c, a, r: 2 if r["id"] == 3 else 1):
            out = self.sweep(max_searches_per_day=2)
        self.assertEqual(self.calls, [], out)

    def test_one_that_costs_more_than_the_cap_still_gets_its_turn(self):
        with mock.patch.object(T, "search_cost", lambda m, c, a, r: 2):
            out = self.sweep(max_searches_per_day=1)
        self.assertEqual(self.calls, ["radarr:3:"], out)

    def test_a_timed_out_interactive_search_is_sent_once_and_counted(self):
        sent = []

        class Slow(T.Client):
            def _send(self, method, path, data, drop=()):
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
            def _send(self, m, path, data, drop=()):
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
        with mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(T, "lossless_now", lambda *a: ""):
            out = self.sweep(search=search, plan_hook=five, lanes={"missing": 20})
        self.assertEqual((len(tries), self.counted()), (3, 3), out)
        self.assertIn("3 searches in a row got no clear answer; ending this run", out)
        self.assertNotIn(T.SWEEP_NOTHING_LEFT, out)


class CostlySearches(_Sweep):
    """a season that costs several searches gets its turn in a long list, over simulated hours, within every limit"""

    def run_hours(self, hours, heavy, at=40, change=None, unread=(), nap=None, begin=0, max_batches=None, **sw):
        """heavy: {id: episodes} of pack-first seasons, at place 41 on -> (what was sent: [(seconds in, id, cost)], output).
        at: another place; change(rows): edits the list; unread: libraries whose queue can't be read; nap(seconds in):
        called at each pause; begin: seconds after now that it starts"""
        start = time.time() + begin
        clock, sent = [start], []

        def pause(s, _stop):
            clock[0] += s + 0.1
            if nap:
                nap(clock[0] - start)
        real_cost = T.search_cost

        def search(model, cli, app, r, near, recheck=None):
            r["pack_first_episodes_sent"] = bool(r.get("pack_first"))
            sent.append((clock[0] - start, r["id"], real_cost(model, cli, app, r)))
            return "searched", False, True

        def plan_hook(p):
            base = next(r for rs in p.values() for r in rs)
            for lane in p:
                p[lane] = []
            row = lambda i: dict(base, id=i, lane="x264", skip="", guard=None, hot=False, path=None, title=f"Made Up {i}")
            rows = [row(1000 + i) for i in range(400)]
            rows[at:at] = [dict(row(i), instance="sonarr", app="sonarr", season=1,
                                pack_first={"files": [1], "flagged": [2], "episodes": list(range(n)), "numbers": []})
                           for i, n in heavy.items()]
            if change:
                change(rows)
            for r in rows:
                p[r["lane"]].append(r)
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, **dict(
            {"max_searches_per_hour": 20, "max_searches_per_day": 0, "lanes": {}, "repair_imports": False}, **sw))
        self.ready()
        real_plan = T.sweep_plan

        def plan(*a, **kw):
            p = real_plan(*a, **kw)
            plan_hook(p)
            return p
        with mock.patch.object(T, "search_target", search), mock.patch.object(T, "sweep_plan", plan), \
                mock.patch.object(T, "files_changed", lambda *a: ""), mock.patch.object(
                    T, "lossless_now", lambda *a: ""), mock.patch.object(          # the made-up titles aren't in the arr
                    T, "queued_targets", lambda clients, failed, stuck=(): failed.update(unread) or set()), \
                mock.patch.object(T, "sweep_guards", self.only_caps), mock.patch.object(T, "nap", pause), \
                mock.patch.object(time, "time", lambda: clock[0]), mock.patch.object(T, "running_timer", lambda: clock[0]):
            rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=900, max_batches=max_batches or hours * 4)
        self.assertEqual(rc, 0, out[-2000:])
        return sent, out

    @staticmethod
    def only_caps(model, clients, sw, state=None, when=None):
        room, words = T.cap_room(state, sw, 1, when)
        return words if room == "full" else None

    def assert_within(self, sent, cap, span):
        for t, _i, _c in sent:
            self.assertLessEqual(sum(c for t2, _i2, c in sent if t - span < t2 <= t), cap, t)

    def test_every_season_that_fits_the_hour_gets_its_turn(self):
        for episodes in (1, 2, 4, 5, 8, 19):
            with self.subTest(episodes):
                if os.path.exists(self.st_path):
                    os.remove(self.st_path)
                sent, out = self.run_hours(8, {7: episodes})
                at = [t for t, i, _c in sent if i == 7]
                self.assertEqual(len(at), 1, out[-3000:])                          # searched, and once
                self.assertLess(at[0], 2 * 3600 + 3 * 3600)                        # its place comes after two hours
                self.assert_within(sent, 20, 3600)
                self.assertGreater(len([1 for t, _i, _c in sent if t > at[0]]), 20)          # and the others go on

    def test_several_of_them_take_turns(self):
        sent, _out = self.run_hours(12, {7: 9, 8: 9, 9: 9, 10: 1})
        self.assertEqual({i for _t, i, _c in sent if i < 100}, {7, 8, 9, 10})
        self.assert_within(sent, 20, 3600)

    def test_a_daily_limit_holds_too(self):
        sent, _out = self.run_hours(60, {7: 11}, max_searches_per_hour=0, max_searches_per_day=50)
        self.assertIn(7, {i for _t, i, _c in sent})
        self.assert_within(sent, 50, 86400)

    def first(self, **change):
        """change for run_hours: the first row (title 7) gets these fields"""
        return lambda rows: rows[0].update(change)

    def held_nobody(self, sent, out):
        self.assertNotIn(7, [i for _t, i, _c in sent], out[-2000:])
        self.assertNotIn("Made Up 7 1: goes", out)
        self.assertNotIn("costs ", out)
        self.assertNotIn("waiting: room", out)
        self.assertGreaterEqual(sum(c for t, _i, c in sent if t < 3600), 10)         # every place the hour had left

    def test_one_that_may_not_be_searched_today_makes_nobody_wait(self):
        """98: a spent daily share, a spent retry limit and an unreadable queue are asked before its cost"""
        t = time.time()
        T.save_meta(self.model, {"radarr:900:": {"last": t - 7200, "lane": "cutoff", "hot_last": t - 7200}})
        def share(rows):                                  # the last search of its kind today goes right before it, in one batch
            rows[0]["lane"] = "cutoff"
            rows.insert(0, dict(rows[1], id=999, lane="cutoff"))
        for name, kw in (("share", {"change": share, "lanes": {"cutoff": 2}}),
                         ("retry", {"change": self.first(hot=t + 9e6), "recent_release_retry": {"days": 3, "max_per_day": 1}}),
                         ("queue", {"unread": ("sonarr",)})):
            with self.subTest(name):
                if os.path.exists(self.st_path):
                    os.remove(self.st_path)
                self.seed_state(10)
                self.held_nobody(*self.run_hours(3, {7: 12}, at=0, **kw))

    def test_the_others_use_what_the_costly_ones_cannot(self):
        """97: 30 titles at 13 searches stood side by side: 7 of 20 an hour unused, and nothing behind them moved"""
        sent, out = self.run_hours(24, {i: 12 for i in range(30)}, at=0)
        by_hour = [[(i, c) for t, i, c in sent if n * 3600 - 1 <= t < (n + 1) * 3600 - 1] for n in range(24)]
        for n, went in enumerate(by_hour):
            self.assertGreaterEqual(sum(c for _i, c in went), 19, (n, out[-1500:]))
            self.assertTrue([i for i, _c in went if i >= 1000], n)
            self.assertEqual(len([i for i, _c in went if i < 1000]), 1, n)                # and one of them each hour, as before
        self.assert_within(sent, 20, 3600)

    def test_costly_ones_go_in_their_order_within_an_hour_each(self):
        cost = {1: 10, 2: 14, 3: 6, 4: 19, 5: 3, 6: 20}
        sent, _out = self.run_hours(12, {i: c - 1 for i, c in cost.items()}, at=0)
        at = {i: t for t, i, _c in sent if i < 1000}
        self.assertEqual(set(at), set(cost))
        for a, b in ((1, 2), (2, 4), (4, 6)):                                       # the ones that had to wait
            self.assertLessEqual(at[b] - at[a], 3600 + 900, (a, b))                   # a window and one pause
        self.assert_within(sent, 20, 3600)

    def test_two_days_within_both_limits(self):
        sent, _out = self.run_hours(48, {i: 4 + i for i in range(12)}, at=30, max_searches_per_day=150)
        self.assert_within(sent, 20, 3600)
        self.assert_within(sent, 150, 86400)
        self.assertEqual([i for _t, i, _c in sent if i < 1000], list(range(12)))
        self.assertGreaterEqual(sum(c for t, _i, c in sent if t < 86400), 140)
        self.assertGreater(len([i for t, i, _c in sent if i >= 1000 and t >= 86400]), 20)

    def test_a_costly_one_of_another_kind_keeps_the_last_search_of_its_kind(self):
        """the held one's kind has two searches left today: a small one of that kind takes the first, never the last"""
        def cutoff(rows):
            rows[:] = [dict(r, lane="cutoff") for r in rows[:3]]
        self.seed_state(10)
        # 1.3.0 (M6-4): without the extra searches, which take the third title once both are gone
        sent, out = self.run_hours(3, {7: 12}, at=0, change=cutoff, lanes={"cutoff": 2}, extra_searches_per_day=0)
        self.assertEqual([i for _t, i, _c in sent], [1000, 7], out[-2000:])

    def test_a_stop_while_it_waits_and_a_new_run_go_on_from_there(self):
        self.seed_state(19)
        stop = os.path.join(self.model.state_dir, "sweep.stop")

        def nap(t):
            if t > 1500:
                open(stop, "w").close()
        first, out = self.run_hours(8, {7: 18}, at=0, nap=nap)
        self.assertIn("stop file found; ending cleanly", out)
        self.assertFalse(os.path.exists(stop))
        self.assertEqual([i for _t, i, _c in first if i < 1000], [])
        second, out = self.run_hours(4, {7: 18}, at=0, begin=1900)                    # a new run, in the same wait
        t7 = next(t for t, i, _c in second if i == 7)
        self.assertLessEqual(1900 + t7, 3600 + 900)                                   # as if it had never stopped
        self.assert_within([(t, i, c) for t, i, c in first] + [(t + 1900, i, c) for t, i, c in second], 20, 3600)

    def test_an_update_during_a_wait_passes_no_limit(self):
        """1.2.3: an update ends the run, and the next one starts when the update's plan is made (minutes) or an hour
        after the update: the searches sent before it still count, and the costly one gets its turn"""
        for begin in (1900, 1500 + 3600 + 60):
            with self.subTest(begin):
                if os.path.exists(self.st_path):
                    os.remove(self.st_path)
                self.seed_state(19)
                stop = os.path.join(self.model.state_dir, "sweep.stop")
                first, _ = self.run_hours(8, {7: 18}, at=0, nap=lambda t, stop=stop: t > 1500 and open(stop, "w").close())
                second, out = self.run_hours(4, {7: 18}, at=0, begin=begin)
                self.assertIn(7, [i for _t, i, _c in second], out[-2000:])
                self.assertTrue([i for _t, i, _c in second if i >= 1000])
                with open(self.st_path, encoding="utf-8") as fh:            # every search on record, the 19 before it too
                    at = sorted(v for k, v in json.load(fh).items() if not k.startswith("_") and isinstance(v, (int, float)))
                self.assertEqual(len(at), 19 + sum(c for _t, _i, c in first + second))
                self.assertLessEqual(max(sum(t - 3600 < u <= t for u in at) for t in at), 20)

    def test_a_start_every_hour_does_not_begin_the_wait_again(self):
        """1.2.3 review: a limit of 100 a day and one that costs 40: it goes, however often the search starts again"""
        t = time.time()
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(self.st_path, "w") as fh:
            json.dump({f"radarr:{100 + i}:": t - 86400 + 864 * i + 60 for i in range(100)}, fh)
        sent = []
        for hour in range(40):
            got, _out = self.run_hours(1, {7: 39}, at=0, begin=hour * 3600, max_searches_per_hour=0, max_searches_per_day=100)
            sent += [(t_ + hour * 3600, i, c) for t_, i, c in got]
            with open(self.st_path, encoding="utf-8") as fh:
                state = json.load(fh)
            at = [v for k, v in state.items() if not k.startswith("_")]
            self.assertLessEqual(max(sum(u - 86400 < v <= u for v in at) for u in at), 100)          # the day before too
            if 7 in [i for _t, i, _c in got]:
                break
            self.assertIn(T.SWEEP_WAIT_KEY + "sonarr:7:1", state)
        self.assertEqual([c for _t, i, c in sent if i == 7], [40])
        self.assertTrue([i for _t, i, _c in sent if i >= 1000])                       # small ones went meanwhile
        self.assertNotIn(T.SWEEP_WAIT_KEY + "sonarr:7:1", state)                      # and its wait is over

    def test_the_kept_start_of_a_wait_and_a_clock_that_jumps(self):
        st = {"radarr:1:": 5000.0}
        self.assertEqual([T.wait_began(st, "a", t) for t in (10_000, 13_000)], [10_000, 10_000])
        self.assertEqual(T.wait_began(st, "a", 9_000), 9_000)                         # it was ahead: begins now, never later
        self.assertEqual(T.wait_began(st, "b", 9_500), 9_500)
        late = 9_100 + T.SWEEP_WAIT_KEPT
        self.assertEqual(T.wait_began(st, "a", late), late)                           # an old one is from a wait before
        self.assertEqual(st, {"radarr:1:": 5000.0, "_wait:a": late, "_wait:b": 9_500})
        self.assertEqual((T.searches_today(st, 10_000), T.searches_last_hour(st, 10_000)), (1, 0))        # no search
        with open(self.st_path, "w") as fh:
            json.dump(st, fh)
        self.assertEqual(T.load_sweep_state(self.st_path), st)                        # numbers only: older versions read it too

    def test_max_batches_ends_a_wait_too(self):
        self.seed_state(19)
        sent, out = self.run_hours(1, {7: 19}, at=0, max_batches=2)
        self.assertEqual(sent, [], out)
        self.assertEqual(out.count("the others wait for sonarr Made Up 7"), 2)
        self.assertIn("sweep run finished", out)

    def test_the_costly_one_never_waits_longer_than_before(self):
        """may_go, over made-up days: a small one asks each minute. The costly one goes no later than under the rule
        before (others go freely for an hour, then all wait), within the hour for an hourly limit, and no cap is passed"""
        rnd, day0, went = random.Random(97), 1_800_000_000, 0
        for turn in range(60):
            hour, day = ((20, 0), (20, 60), (0, 40), (12, 90))[turn % 4]
            sw = {"max_searches_per_hour": hour, "max_searches_per_day": day}
            past = {}
            for at in sorted(day0 - rnd.randrange(1, 86400) for _ in range(rnd.choice((30, 200)))):
                if T.cap_room(past, sw, 1, at)[0] == "ok":
                    past[f"radarr:{len(past)}:"] = at
            for i in range(rnd.randrange(12)):                                      # and some right before
                if T.cap_room(past, sw, 1, day0)[0] == "ok":
                    past[f"radarr:{len(past)}:"] = day0 - 1
            held, waited = rnd.randrange(2, min(c for c in (hour, day) if c) + 1), {}
            for rule in ("before", "now"):
                state = dict(past)
                for m in range(1600):
                    at = day0 + m * 60
                    if T.cap_room(state, sw, held, at)[0] == "ok":
                        break
                    if (T.may_go(state, sw, 1, held, day0, at) if rule == "now" else
                            T.cap_room(state, sw, 1, at) if m < 60 else ("wait", ""))[0] == "ok":
                        state[f"radarr:n{m}:"] = at
                        went += rule == "now"
                    for cap, used in ((hour, T.searches_last_hour(state, at)), (day, T.searches_today(state, at))):
                        self.assertTrue(not cap or used <= cap, (sw, used))
                waited[rule] = m
            self.assertLessEqual(waited["now"], waited["before"], (sw, held))
            if not day:
                self.assertLessEqual(waited["now"], 61, (sw, held))
        self.assertGreater(went, 100)

    def test_a_full_day_behind_it_lets_small_ones_go_too(self):
        """a daily limit used evenly all day: room frees one search at a time, and not all of it goes to the costly ones"""
        t = time.time()
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(self.st_path, "w") as fh:
            json.dump({f"radarr:{100 + i}:": t - 86400 + 576 * i + 60 for i in range(150)}, fh)
        sent, _out = self.run_hours(20, {i: 12 for i in range(10)}, at=0, max_searches_per_day=150)
        small = [t_ for t_, i, _c in sent if i >= 1000]
        self.assertTrue(small)                                                       # before: none in these 20 hours
        self.assertLess(small[0], 3600)
        self.assertGreater(len(small), 15)
        self.assertGreater(len(sent) - len(small), 4)
        self.assertLess(next(t_ for t_, i, _c in sent if i == 0), 4 * 3600)

    def test_while_it_waits_the_reason_is_said(self):
        _sent, out = self.run_hours(8, {7: 17})
        self.assertIn("costs 18 searches", out)
        self.assertGreater(out.count("the others wait for sonarr Made Up 7"), 1)          # several batches, one spell
        self.assertIn("goes first in the next batch", out)
        self.assertRegex(out, r"waiting: room for 18 searches at once, \d+ searches in the last hour \(limit 20\)")
        self.assertIn("(limit 20), for sonarr Made Up 7 1\n", out)                      # named, and the page reads it
        with open(os.path.join(self.model.state_dir, "sweep-history.jsonl")) as fh:
            held = [r for r in map(json.loads, fh) if r.get("guard") == T.SWEEP_HOLD_GUARD]
        self.assertEqual([S.sweep_hold_words(r) for r in held], ["room for one big search"])

    def test_one_over_a_whole_limit_is_left_out_and_said_and_holds_up_nobody(self):
        sent, out = self.run_hours(8, {7: 30})
        plain, _out = self.run_hours(8, {})
        self.assertNotIn(7, {i for _t, i, _c in sent})
        self.assertGreaterEqual(len(sent), 100)
        self.assert_within(sent, 20, 3600)
        self.assertEqual(out.count("costs 31 searches at once, more than your limit of 20 an hour"), 1)
        self.assertNotIn("waiting: room", out)
        self.assertTrue(plain)

    def test_the_report_names_what_was_left_out(self):
        self.run_hours(8, {7: 30})
        with open(os.path.join(self.model.state_dir, T.SWEEP_PREVIEW_FILE)) as fh:
            d = json.load(fh)
        self.assertEqual([(r["id"], r["cls"]) for r in d["over"]], [(7, "over your limit")])
        self.assertEqual((d["skipped"], d["lanes"]["x264"]["waiting"]), ({"over your limit": 1}, 400))
        h = S.sweep_over_titles(S.sweep_plan_view(d), {})
        self.assertIn("Not searched: over your limit (1)", h)
        self.assertIn("Raise the limit, or search it yourself.", h)
        for v in (None, "x", 5, {"a": 1}, [None, "x", 1], [{}], [{"title": [1], "skip": [2], "season": "x", "id": {}}]):
            S.sweep_over_titles(S.sweep_plan_view(dict(d, over=v)), {})
        self.assertEqual(S.sweep_over_titles(None, {}), "")

    def test_a_title_already_downloading_makes_nobody_wait(self):
        self.seed_state(1)
        self.radarr.queue = [{"id": 501, "movieId": 3, "title": "Barbershop.2002.1080p", "status": "downloading",
                              "downloadId": "ABC", "protocol": "torrent"}]
        with mock.patch.object(T, "search_cost", lambda m, c, a, r: 2 if r["id"] == 3 else 1):
            out = self.sweep(max_searches_per_hour=2)
        self.assertIn("already downloading: radarr Barbershop", out)
        self.assertNotIn("costs 2 searches", out)

    def test_cap_room(self):
        t = time.time()
        st = lambda n: {f"radarr:{i}:": t - 5 for i in range(n)}
        sw = {"max_searches_per_hour": 20, "max_searches_per_day": 30}
        for used, cost, want in ((0, 20, "ok"), (14, 6, "ok"), (15, 6, "aside"), (20, 6, "full"), (0, 25, "ok"), (1, 21, "over"),
                                 (1, 31, "over"), (20, 31, "full")):
            self.assertEqual(T.cap_room(st(used), sw, cost)[0], want, (used, cost))
        sw = {"max_searches_per_hour": 30, "max_searches_per_day": 20}            # over the day, only short in the hour
        self.assertEqual(T.cap_room(st(15), sw, 25), ("over", "more than your limit of 20 a day"))

    def test_why_not_says_it_too(self):
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, max_searches_per_hour=20)
        self.seed_state(1)
        with mock.patch.object(T, "search_cost", lambda *a: 26):
            res = T.why_not(self.model, {"radarr": self.clients["radarr"]}, "Barbershop")
        self.assertTrue(res["titles"][0]["verdict"].startswith("waiting: costs 26 searches at once, more than your limit of 20"),
                        res["titles"][0]["verdict"])

    def test_the_page_says_what_it_waits_for(self):
        word, plain, _d = S.sweep_reason_words("waiting", "room for 9 searches at once, 15 searches in the last hour (limit 20)")
        self.assertEqual(word, "making room")
        self.assertIn("one title that costs 9 searches: 15 of 20 searches an hour are used", plain)
        raw = "room for 9 searches at once, 15 searches in the last 24 h (limit 20), for sonarr The Full Cache (Queue) 1"
        word, plain, _d = S.sweep_reason_words("waiting", raw)
        self.assertEqual(word, "making room")
        self.assertIn("Making room for sonarr The Full Cache (Queue) 1, which costs 9 searches: 15 of 20 searches a day", plain)
        self.assertIn("Smaller searches go on meanwhile when there is room beside it.", plain)
        self.assertEqual(S.guard_of(raw), T.SWEEP_HOLD_GUARD)                       # not the cache or queue check


class PageFollowsTheSearch(_Sweep):
    """the service reads the sweep's own lines: a search ends what the page says it waits for"""

    def told(self, note):
        """the page's state after each line a real run prints when the search answers `note`, from "limit reached" on"""
        out = self.sweep(search=lambda model, cli, app, r, near: (note, "grabbed" in note, True))
        svc = SimpleNamespace(clock=datetime.datetime.now, lock=threading.Lock(), sweep={
            "wait_guard": "20 searches in the last hour", "wait_since": datetime.datetime.now(), "state": "waiting",
            "reason": "20 searches in the last hour (limit 20)", "searches": []})
        states = []
        for line in out.splitlines():
            S.Service.on_sweep_line(svc, line)
            states.append((svc.sweep["state"], svc.sweep["wait_guard"]))
        return svc.sweep, states, out

    def test_every_answer_ends_the_wait(self):
        for note in ("searched", "nothing at the minimum rank", "grabbed Made.Up.2002.1080p.BluRay.x265-Group",
                     "pack-first: no season pack; searched 2 unflagged episode(s)", "grabbed season pack Made.Up.S01.1080p"):
            with self.subTest(note):
                for f in (self.st_path, T.state_path(self.model, "sweep-meta.json")):
                    if os.path.exists(f):
                        os.remove(f)
                sw, states, out = self.told(note)
                self.assertEqual((sw["state"], sw["reason"], sw["wait_guard"], sw["wait_since"]), ("running", "", None, None), out)
                self.assertEqual(len(sw["searches"]), 2, out)
                self.assertEqual(states[0][0], "waiting")                       # not before the first search

    def test_other_lines_leave_it_waiting(self):
        self.radarr.queue = [{"id": 500 + i, "movieId": i, "title": "x", "status": "downloading", "downloadId": f"A{i}",
                              "protocol": "torrent"} for i in (1, 3)]
        sw, _states, out = self.told("searched")
        self.assertIn("already downloading", out)
        self.assertEqual((sw["state"], sw["searches"]), ("waiting", []), out)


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


H = 3600


def _iso(t):
    return T.utc_from_ts(t).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Arr(T.MemArr):
    """MemArr that keeps its commands as the real one does (their start and end; 404 once forgotten)"""
    clock = 0

    def post(self, path, body):
        out = super().post(path, body)
        if path == "/command":
            self.table = getattr(self, "table", {})
            self.table[out["id"]] = {"id": out["id"], "name": body["name"], "status": "completed",
                                     "started": _iso(self.clock + 20), "ended": _iso(self.clock + 95)}
        return out

    def get(self, path):
        self.reads = getattr(self, "reads", []) + [path]
        if path in getattr(self, "say", {}):
            v = self.say[path]
            if isinstance(v, Exception):
                raise v
            return v
        if path.startswith("/history/since") and getattr(self, "hist", None) is not None:
            if isinstance(self.hist, Exception):
                raise self.hist
            return self.hist
        if path.startswith("/command/"):
            c = getattr(self, "table", {}).get(int(path.rsplit("/", 1)[1]))
            if not c:
                raise RuntimeError(f"GET {path}: HTTP 404 not found")
            return dict(c)
        return super().get(path)

    def ev(self, kind, t, item, dl, title, score=None, gb=None, eps=((None, None),), src="Search", **data):
        for sn, e in eps:
            d = dict(data, **({"releaseSource": src} if kind == "grabbed" and src else {}))
            if score is not None:
                d["customFormatScore"] = str(score)
            if gb:
                d["size"] = str(int(gb * 1e9))
            r = {"id": self.nid(), "eventType": kind, "date": _iso(t), "downloadId": dl, "sourceTitle": title, "data": d}
            r.update({"movieId": item} if self.app == "radarr" else
                     {"seriesId": item, "episodeId": sn * 100 + e, "episode": {"seasonNumber": sn, "episodeNumber": e}})
            self.history.append(r)


class HowEachSearchEnded(D.HttpBase):
    """1.2.4 (I4-1, I4-4): a title's page, Why not and Last searches say how a search ended; a number on Upgrades opens its
    searches. Made-up titles"""
    ENDS = [      # (what the row says, the words)
        (dict(result="better", gb=2.4, gb_was=6.1, release="Example.x265-Prof"), "better copy, 6.1 GB became 2.4 GB"),
        (dict(result="better", gb=7.5, gb_was=6.1), "better copy, 6.1 GB became 7.5 GB"),
        (dict(result="better", gb=2.4), "a better or first copy came in, 2.4 GB"),
        (dict(result="better", gb=0.0), "a better or first copy came in"),
        (dict(result="better", files=1, gb=2.4, gb_was=6.1, grabs=2, failed=1), "better copy, 6.1 GB became 2.4 GB"),
        # never one step: a season with nine first copies, a movie upgraded twice (two files; one file under one name)
        (dict(result="better", files=10, gb=20, gb_was=3), "better copies came in: 10 files, 20 GB; they replaced 3 GB"),
        (dict(result="better", files=2, gb=5.4, gb_was=9.1, grabs=2), "better copies came in: 2 files, 5.4 GB; they replaced 9.1 GB"),
        (dict(result="better", files=1, gb=2.4, gb_was=9.1, grabs=2), "a better or first copy came in, 2.4 GB"),
        (dict(result="better", files=9, gb=20), "better or first copies came in: 9 files, 20 GB"),
        (dict(result="better", files=9), "better or first copies came in: 9 files"),
        (dict(result="other", gb=2.4), "a copy came in, but no better"),
        (dict(result="other", gb=2.4, gb_was=9.1, up=True), "a better copy came in, still x264: 9.1 GB became 2.4 GB"),
        (dict(result="lost", failed=1), "grabbed, but the download failed"),
        (dict(result="lost"), "grabbed, but nothing came in for 4 days"),
        (dict(result="coming"), "grabbed, still on its way"),
        (dict(result="nothing"), "nothing grabbed"),
        (dict(result="nothing", why="the best release is the one its file came from"),
         "nothing grabbed: the best release is the one its file came from"),
        (dict(result="unknown", why="the library wasn't reached"), "no known result: the library didn't answer"),
        (dict(result="unknown", why="something <new>"), "no known result: something <new>"),
        (dict(result="unknown"), "no known result"),
        (None, "asked Radarr/Sonarr to search")]

    def setUp(self):
        super().setUp()
        self.now = time.time()
        self.start()
        self.dir = self.svc.state_dir

    def at(self, days, secs=0):
        return T.utc_from_ts(self.now - days * 86400 + secs).strftime("%Y-%m-%dT%H:%M:%SZ")

    def put(self, name, rows, mode="w"):
        with open(os.path.join(self.dir, name), mode) as fh:
            fh.writelines((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in rows)

    def hist(self, i, days, season="", **kw):
        return dict({"at": self.at(days), "instance": "radarr", "app": "radarr", "id": i, "season": season,
                     "title": f"Example {i}", "lane": "x264", "result": "searched"}, **kw)

    def ended(self, h, **kw):
        return dict({k: h[k] for k in ("at", "instance", "app", "id", "season", "title", "lane")}, **kw)

    def page(self, path):
        code, body, _h = self.req("GET", path)
        self.assertEqual(code, 200)
        return body.decode().replace("\xa0", " ")                       # a size and its unit stay on one line

    def test_every_ending_in_the_same_words_everywhere(self):
        hs = [self.hist(i, 8 - i / 10) for i in range(1, len(self.ENDS) + 1)]
        self.put("sweep-history.jsonl", hs)
        self.put(T.RESULTS_FILE, [self.ended(h, **e) for h, (e, _w) in zip(hs, self.ENDS) if e])
        rows = S.recent_searches(self.dir, 50, ended=True)
        status = S.render_recent_searches(rows)
        for r, (e, want) in zip(reversed(rows), self.ENDS):
            with self.subTest(want=want):
                self.assertEqual("ended" in r, bool(e))
                h = {"at": r["at"], "result": "searched", "release": None, **({"ended": r["ended"]} if e else {})}
                card = S.why_not_card({"title": "Example", "id": 1, "instance": "radarr", "app": "radarr", "targets": [
                    {"lane": "x264", "season": "", "history": [h]}]}, {}, {}, "/search")
                for page in (status, card):
                    self.assertIn(S._e(want) + (" <span class=mut>Example.x265-Prof</span>" if e and e.get("release") else "<"),
                                  page.replace("\xa0", " "))             # a size and its unit stay on one line
        st = self.svc.status()["recent_searches"]
        self.assertEqual(st[0]["result"], "searched")                    # the old fields stay as they were
        self.assertEqual(st[1]["ended"], {"result": "unknown"})

    def test_a_grab_whose_end_is_not_known(self):
        new, old, own = self.hist(1, 8), self.hist(2, 10), self.hist(3, 1, result="grabbed", release="Rel-GRP")
        self.put("sweep-history.jsonl", [old, new, own])
        self.put(T.RESULTS_FILE, [self.ended(old, result="coming"), self.ended(new, result="coming"),
                                  self.ended(own, result="unknown", why="the library wasn't reached")])
        h = S.render_recent_searches(S.recent_searches(self.dir, ended=True))
        for want in ("<td>grabbed, no known result: the library didn&#x27;t answer <span class=mut>Rel-GRP<",
                     "<td>grabbed, still on its way<", "<td>grabbed, not known if it came in<"):
            self.assertEqual(h.count(want), 1, want)
        h = self.page("/upgrades?lib=radarr&found=coming")
        self.assertLess(h.index(">still on its way<"), h.index(">not known if it came in<"))

    def test_a_season_that_is_no_number(self):
        self.put("sweep-history.jsonl", [self.hist(1, 1, "\u00b2"), self.hist(2, 1, 3)])
        h = S.render_recent_searches(S.recent_searches(self.dir, ended=True))
        self.assertIn("Example 2 S03", h)
        self.assertNotIn("Example 1 S", h)
        self.page("/search")

    def test_a_kind_of_search_this_version_does_not_know(self):
        self.put(T.RESULTS_FILE, [self.ended(self.hist(1, 2, lane="later"), result="lost"), self.ended(self.hist(2, 2), result="lost")])
        h = self.page("/upgrades?lib=radarr&found=lost&lane=later")
        self.assertIn("(1)", h)
        self.assertNotIn("Example 2", h)
        h = self.page("/upgrades?lib=radarr&found=lost&lane=%3Cb%3E")
        self.assertIn("None now.", h)
        self.assertNotIn("<b>", h[h.index("id=found"):])

    def test_which_row_belongs_to_which_search(self):
        a, b, c = self.hist(1, 3), self.hist(1, 2.5), self.hist(1, 2)
        s0, s1 = (self.hist(5, 1, sn, instance="sonarr", app="sonarr") for sn in (0, 1))
        self.put("sweep-history.jsonl", [a, b, c, s0, s1])
        self.put(T.RESULTS_FILE, [self.ended(a, result="coming"), self.ended(b, result="nothing"), self.ended(a, result="lost"),
                                  self.ended(s0, result="other"), self.ended(s1, result="better"), '{"at": "2026-12-0'])
        rows = S.recent_searches(self.dir, ended=True)
        self.assertEqual([(r.get("ended") or {}).get("result") for r in rows], ["better", "other", None, "nothing", "lost"])
        self.assertEqual([r["season"] for r in rows[:2]], ["1", "0"])
        self.assertIn("Example 5 S00", S.render_recent_searches(rows))

    def test_no_file_or_an_odd_one(self):
        h = self.hist(1, 1)
        self.put("sweep-history.jsonl", [h])
        self.assertNotIn("ended", S.recent_searches(self.dir, ended=True)[0])
        for odd in ([], ["", "x", "[]", "null", "3"], [self.ended(h, result=x) for x in (None, 3, [], {}, "zzz")],
                    [dict(self.ended(h, result="lost"), **{k: v}) for k, v in (
                        ("at", 5), ("instance", []), ("id", "1"), ("id", True), ("season", {}))]):
            with self.subTest(odd=str(odd)[:60]):
                self.put(T.RESULTS_FILE, odd)
                self.assertNotIn("ended", S.recent_searches(self.dir, ended=True)[0])
                self.page("/upgrades?lib=radarr&found=lost")
        for k, vs in {"why": (3, [], None), "release": (3, {}, ""), "gb": ("2", True, -1, None, [], float("nan"), 1e99),
                      "gb_was": ("2", True, -1), "failed": ("1", True, 0, [])}.items():
            for v in vs:
                with self.subTest(field=k, value=str(v)):
                    self.put(T.RESULTS_FILE, [self.ended(h, result="lost", **{k: v})])
                    self.assertEqual(S.recent_searches(self.dir, ended=True)[0]["ended"], {"result": "lost"})
                    self.assertIn("(1)", self.page("/upgrades?lib=radarr&found=lost"))

    def test_status_reads_only_the_end_of_a_long_file(self):
        h = self.hist(1, 1)
        self.put("sweep-history.jsonl", [h])
        self.put(T.RESULTS_FILE, [self.ended(self.hist(2, 90), result="lost")] * 20_000 + [self.ended(h, result="nothing")])
        path, got = os.path.join(self.dir, T.RESULTS_FILE), []
        self.assertGreater(os.path.getsize(path), 8 * T.RESULTS_TAIL)

        class Counted(io.BufferedReader):
            def readline(self, *a):                                  # a loop over the file comes through here too
                got.append(super().readline(*a))
                return got[-1]
        real = open
        with mock.patch.object(T, "open", lambda p, *a, **k: Counted(io.FileIO(p)) if p == path else real(p, *a, **k),
                               create=True):
            rows = S.recent_searches(self.dir, ended=True)
        self.assertEqual(rows[0]["ended"], {"result": "nothing"})
        self.assertTrue(got)
        self.assertLessEqual(sum(map(len, got)), T.RESULTS_TAIL)

    def test_the_other_readers_of_the_history_ask_for_no_ending(self):
        self.put("sweep-history.jsonl", [self.hist(1, 0.1)])
        with mock.patch.object(T, "search_ends", side_effect=AssertionError("read")):
            self.assertEqual(S.sweep_day_counts(self.dir, S.local_dt(self.at(0)))["searches"], 1)
            self.page("/activity")

    def report(self, **n):
        counts = dict(dict.fromkeys(T.RESULT_WORDS + ("x265",), 0), **n)
        return {"at": "2026-12-24T10:00:00", "results": {"days": 90, "since": "2026-12-01T10:00:00Z", "kinds": {"x264": counts}}}

    def test_each_number_opens_its_own_searches(self):
        for n in (dict(better=1, lost=2, unknown=3), dict(better=50, lost=2, nothing=7, coming=1, unknown=3),
                  dict(better=50, other=4, lost=2, nothing=7, coming=1, unknown=3)):
            h = S.found_html(self.report(**n), "radarr")
            few = "coming" not in n
            for w in T.RESULT_WORDS:
                with self.subTest(word=w, few=few):
                    link = "/upgrades?lib=radarr&amp;found=" + w + ("" if few or w in ("coming", "unknown") else "&amp;lane=x264")
                    self.assertEqual(f"<a href='{link}'>{n.get(w)}</a>" in h, w in n)
                    if w not in n:
                        self.assertNotIn(f"found={w}", h)
            self.assertNotIn("<a", S.found_html(self.report(**n)))
        # and the page itself passes the library on
        h = S.render_upgrades({"at": "2026-12-24T10:00:00", "days": 30, "instances": {"radarr": dict(
            self.report(lost=2), app="radarr", imports=1, counts={"up": 1})}})
        self.assertIn("found=lost'>2</a>", h)

    def test_the_list(self):
        lost, again, good = self.hist(1, 9), self.hist(1, 8, lane="cf_score"), self.hist(1, 5)
        other, old = self.hist(2, 7, title="<b>Odd</b>"), self.hist(3, 91)
        tv = [self.hist(1, 6, sn, instance="sonarr", app="sonarr") for sn in (1, 2)]
        before = self.hist(2, 8)
        self.put(T.RESULTS_FILE, [
            self.ended(lost, result="coming"), self.ended(before, result="better"), self.ended(lost, result="lost", release="Rel.<i>-GRP", failed=1),
            self.ended(again, result="lost"), self.ended(other, result="lost"), self.ended(old, result="lost"),
            self.ended(good, result="better", files=1, gb=2.4, gb_was=6.1), self.ended(tv[0], result="lost"),
            self.ended(dict(tv[1], at=self.at(1)), result="better")])
        h = self.page("/upgrades?lib=radarr&found=lost")
        self.assertIn("(3)", h)
        self.assertLess(h.index("&lt;b&gt;Odd&lt;/b&gt;"), h.index("Rel.&lt;i&gt;-GRP"))      # newest first
        self.assertIn("href='/title?lib=radarr&amp;id=1", h)
        self.assertEqual((h.count("solved since"), h.count("no later search did")), (2, 1))     # one before it solves nothing
        self.assertEqual((h.count("the download failed"), h.count("not in after 4 days")), (1, 2))
        self.assertIn("Also holds downloads that take longer than 4 days", h)
        self.assertIn("(1)", self.page("/upgrades?lib=radarr&found=lost&lane=cf_score"))
        self.assertIn("6.1 GB became 2.4 GB", self.page("/upgrades?lib=radarr&found=better"))
        self.assertIn("None now.", self.page("/upgrades?lib=radarr&found=nothing"))
        h = self.page("/upgrades?lib=sonarr&found=lost")
        self.assertIn("Example 1 S01", h)
        self.assertNotIn("solved since", h)                                          # another season's better copy
        self.assertNotIn("<form", h[h.index("id=found"):h.index("</section>", h.index("id=found"))])       # a list to read
        for odd in ("lib=radarr&found=zzz", "lib=nope&found=lost", "found=lost", "lib=radarr&found="):
            with self.subTest(odd=odd):
                self.assertNotIn("id=found>", self.page("/upgrades?" + odd))

    def test_fifty_a_page(self):
        self.put(T.RESULTS_FILE, [self.ended(self.hist(i, 1 + i / 100), result="nothing") for i in range(1, 52)])
        for p, n in (("", 50), ("&page=2", 1), ("&page=99", 1), ("&page=x", 50), ("&page=-3", 50)):
            with self.subTest(page=p):
                h = self.page("/upgrades?lib=radarr&found=nothing" + p)
                self.assertEqual(h.count("href='/title?"), n)
                self.assertIn("(51)", h)
                self.assertIn("Page %d of 2" % (1 if n == 50 else 2), h)
        self.assertIn("found=nothing&amp;page=2", self.page("/upgrades?lib=radarr&found=nothing"))

    def test_it_asks_no_app(self):
        h = self.hist(1, 1)
        self.put("sweep-history.jsonl", [h])
        self.put(T.RESULTS_FILE, [self.ended(h, result="lost")])
        with mock.patch.object(T.Client, "get", side_effect=AssertionError("asked")), \
                mock.patch.object(S.subprocess, "Popen", side_effect=AssertionError("ran")):
            self.page("/upgrades?lib=radarr&found=lost")
            S.recent_searches(self.dir, ended=True)


class SearchResults(RV.Base):
    """state/search-results.jsonl: what each search ended with, tied to its own command"""

    def setUp(self):
        super().setUp()
        self.t0 = float(int(time.time() - 9 * 86400))
        self.ra, self.so = _Arr("radarr", version="6.0.0"), _Arr("sonarr", version="4.0.0")
        self.ra.history, self.so.history = [], []
        self.cl = {"radarr": (self.ra, "radarr", "6.0.0"), "sonarr": (self.so, "sonarr", "4.0.0")}
        self.path = os.path.join(self.model.state_dir, T.RESULTS_FILE)

    def search(self, app, i, season="", lane="x264", was=25, at=0, result="searched", release=None, cmd=True, **row):
        """one search of a title, sent and noted as the upgrade search does, `at` seconds after t0"""
        cli = self.cl[app][0]
        cli.clock = self.t0 + at
        r = dict({"instance": app, "id": i, "title": "Example", "season": season, "lane": lane, "score": was,
                  "episodes": None, "reason": lane}, **row)
        if result == "searched":
            T.search_target(self.model, cli, app, r, {})
        if not cmd:
            r["cmd"] = None
        with mock.patch.object(T, "utcnow", lambda: T.utc_from_ts(cli.clock)):
            T.log_search(self.model, r, app, result, release)
        return cli.clock + 60

    def rows(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path) as fh:
            return [json.loads(x) for x in fh if x.strip()]

    def settle(self, dt, clients=None, daily=True, **kw):
        n = T.settle_results(self.model, self.cl if clients is None else clients, daily=daily,
                             now_ts=self.t0 + dt, **kw)
        have, _ = T.load_results(self.model)
        return n, {(k[1], k[2]): v for k, v in have.items()}

    def test_each_search_gets_its_own_result(self):
        ra, so, x265 = self.ra, self.so, "Example.1080p.BluRay.x265-Prof"
        t = self.search("radarr", 1)
        ra.ev("grabbed", t, 1, "AAAAAAAA00000001", x265, 4700, 5)
        ra.ev("movieFileDeleted", t + H, 1, None, "/movies/old.mkv", 25, 4, reason="Upgrade")
        ra.ev("downloadFolderImported", t + H + 1, 1, "AAAAAAAA00000001", x265, 4700, 5, importedPath="/m/1")
        t = self.search("radarr", 2, at=200)                                 # an x264 file again
        ra.ev("grabbed", t, 2, "b2", "Example.1080p.WEB-DL.H.264-GRP", 30, 6)
        ra.ev("downloadFolderImported", t + H, 2, "b2", "Example.1080p.WEB-DL.H.264-GRP", 30, 6, importedPath="/m/2")
        self.search("radarr", 3, at=400)                                     # nothing
        t = self.search("radarr", 4, at=600)                                 # its only download failed
        ra.ev("grabbed", t, 4, "d4", x265, 4700, 7)
        ra.ev("downloadFailed", t + 2 * H, 4, "d4", x265)
        t = self.search("radarr", 5, at=800)                                 # never came
        ra.ev("grabbed", t, 5, "e5", x265, 4700, 7)
        t = self.search("radarr", 6, at=1000, lane="missing", was=None)      # held back by a delay profile
        ra.ev("grabbed", t + 9 * H, 6, "f6", x265, 3900, 4)
        ra.ev("downloadFolderImported", t + 10 * H, 6, "f6", x265, 3900, 4, importedPath="/m/6")
        t = self.search("radarr", 7, at=1200)                                # another's grab: RSS, a pick by hand
        ra.ev("grabbed", t, 7, "g7", x265, 4700, 3, src="Rss")
        ra.ev("grabbed", t, 7, "h7", x265, 4700, 3, src="InteractiveSearch")
        eps = [(1, e) for e in range(1, 11)]
        t = self.search("sonarr", 20, 1, at=1400)                            # a season pack
        so.ev("grabbed", t, 20, "p20", "Example.S01.1080p.x265-Prof", 4900, 14, eps)
        for sn, e in eps:
            so.ev("episodeFileDeleted", t + H + e, 20, None, f"/tv/S01E{e:02d}.mkv", 25, 2, [(sn, e)], reason="Upgrade")
            so.ev("downloadFolderImported", t + H + e, 20, "p20", "Example.S01.1080p.x265-Prof", 4900, 1.4, [(sn, e)],
                  importedPath=f"/t/{e}")
        _n, r = self.settle(5 * 86400)
        self.assertEqual({k[0]: v["result"] for k, v in r.items()},
                         {1: "better", 2: "other", 3: "nothing", 4: "lost", 5: "lost", 6: "better", 7: "nothing",
                          20: "better"})
        self.assertEqual((r[1, ""]["dl"], r[1, ""]["gb"], r[1, ""]["gb_was"], r[1, ""]["score"], r[1, ""]["tie"]),
                         (["00000001"], 5.0, 4.0, 4700, "command"))
        self.assertEqual((r[6, ""]["tie"], r[4, ""]["failed"]), ("later", 1))
        self.assertEqual((r[20, 1]["files"], r[20, 1]["x265"], r[20, 1]["gb_was"], r[20, 1]["grabs"]), (10, 10, 20.0, 1))

    def test_a_better_x264_copy_is_not_called_no_better(self):
        """1.3.0 (C1-4): the x264 lane looks for x265, so the count stays "other"; the row says that the copy is better"""
        ra, x264 = self.ra, "Example.1080p.WEB-DL.H.264-GRP"
        cases = ((1, 25, 30, x264, True, True), (2, 30, 30, x264, True, False), (3, 40, 30, x264, True, False),
                 (4, None, 30, x264, True, False), (5, 25, 30, x264, False, False),
                 (6, 25, 30, "Example.1080p.AV1-GRP", True, False))
        for i, was, score, rel, replaced, _up in cases:
            t = self.search("radarr", i, was=was, at=i * 200)
            ra.ev("grabbed", t, i, f"d{i}", rel, score, 6)
            if replaced:
                ra.ev("movieFileDeleted", t + H, i, None, "/movies/old.mkv", 25, 4, reason="Upgrade")
            ra.ev("downloadFolderImported", t + H + 1, i, f"d{i}", rel, score, 6, importedPath=f"/m/{i}")
        _n, r = self.settle(5 * 86400)
        for i, _w, _s, _r, _d, up in cases:
            with self.subTest(i):
                self.assertEqual((r[i, ""]["result"], T.search_end(r[i, ""]).get("up", False)), ("other", up))

    def test_a_result_changes_as_its_download_does(self):
        t = self.search("radarr", 1)
        self.ra.ev("grabbed", t, 1, "a1", "Example.1080p.x265-Prof", 4700, 5)
        self.assertEqual(self.settle(2 * H)[1][1, ""]["result"], "coming")
        self.assertEqual(self.settle(3 * H)[0], 0)                            # nothing new: nothing written
        self.assertEqual(self.settle(5 * 86400)[1][1, ""]["result"], "lost")
        self.ra.ev("downloadFolderImported", t + 6 * 86400, 1, "a1", "Example.1080p.x265-Prof", 4700, 5, importedPath="/m")
        self.assertEqual(self.settle(7 * 86400)[1][1, ""]["result"], "better")
        self.assertEqual(len(self.rows()), 3)
        self.assertEqual(sum(p.startswith("/command/") for p in self.ra.reads), 1)      # its end is kept: asked once

    def test_no_answer_or_an_odd_one_is_unknown_never_nothing(self):
        self.search("radarr", 1)
        cid = next(iter(self.ra.table))
        for kind, odd in (("cmd", OSError("down")), ("cmd", None), ("cmd", []), ("cmd", {}),
                          ("cmd", {"id": cid + 1, "status": "completed"}), ("cmd", {"id": cid, "status": 3}),
                          ("cmd", {"id": cid, "status": "completed"}),
                          ("cmd", {"id": cid, "status": "failed", "started": _iso(self.t0), "ended": _iso(self.t0 + 9)}),
                          ("cmd", {"id": cid, "status": "completed", "result": "unsuccessful",
                                   "started": _iso(self.t0), "ended": _iso(self.t0 + 9)}),
                          ("hist", OSError("down")), ("hist", {}), ("hist", {"records": None}), ("hist", "x"),
                          ("hist", [None])):
            with self.subTest(kind=kind, odd=str(odd)):
                if os.path.exists(self.path):
                    os.remove(self.path)
                self.ra.say = {f"/command/{cid}": odd} if kind == "cmd" else {}
                self.ra.hist = odd if kind == "hist" else None
                _n, r = self.settle(2 * H)
                self.assertEqual(r[1, ""]["result"], "unknown")
                self.assertTrue(r[1, ""]["why"])
        self.ra.say, self.ra.hist = {}, None                                 # answered later: the row is put right
        self.assertEqual(self.settle(3 * H)[1][1, ""]["result"], "nothing")

    def test_one_command_that_fails_is_not_the_whole_library(self):
        for i in range(1, 5):
            self.search("radarr", i, at=i * 10)
        bad = min(self.ra.table)
        for err, words in ((RuntimeError(f"GET /command/{bad}: HTTP 500 oops"), {1: "unknown", 2: "nothing"}),
                           (RuntimeError(f"GET /command/{bad}: HTTP 503 down"), {1: "unknown", 2: "unknown"}),
                           (ConnectionError("reset"), {1: "unknown", 2: "unknown"})):
            with self.subTest(err=str(err)):
                if os.path.exists(self.path):
                    os.remove(self.path)
                self.ra.say, self.ra.reads = {f"/command/{bad}": err}, []
                hs = T.load_sweep_history(T.state_path(self.model, "sweep-history.jsonl"))
                rows = T._result_rows(self.model, "radarr", self.cl["radarr"], hs, {},
                                      {T.result_key(h): float("inf") for h in hs}, self.t0 + 2 * H)
                got = {r["id"]: r["result"] for r in rows}
                self.assertEqual({1: got[1], 2: got[2]}, words)
                self.assertEqual(got[2], got[4])
                self.assertEqual(sum(p.startswith("/command/") for p in self.ra.reads), 4 if got[2] == "nothing" else 1)

    def test_the_daily_report_looks_at_the_newest_too(self):
        self.search("radarr", 1)
        self.assertEqual(self.settle(1800, daily=False), (0, {}))
        self.assertEqual(self.settle(1800)[1][1, ""]["result"], "nothing")   # tomorrow its command is forgotten

    def test_a_command_the_arr_forgot_or_never_numbered(self):
        t = self.search("radarr", 1)
        self.search("radarr", 2, at=200, cmd=False)
        self.search("radarr", 3, at=400)
        self.ra.ev("grabbed", t, 1, "a1", "Example.1080p.x265-Prof", 4700, 5)
        self.ra.table = {}
        _n, r = self.settle(3 * 86400)
        self.assertEqual({k[0]: (v["result"], v["tie"]) for k, v in r.items()},
                         {1: ("coming", "time"), 2: ("unknown", "time"), 3: ("unknown", "time")})

    def test_a_search_that_still_runs_waits_a_day(self):
        self.search("radarr", 1)
        next(iter(self.ra.table.values())).update(status="started", ended=None)
        self.assertEqual(self.settle(2 * H), (0, {}))
        self.assertEqual(self.settle(25 * H)[1][1, ""]["result"], "unknown")

    def test_a_grab_that_cannot_be_told_apart(self):
        t = self.search("radarr", 1)
        self.ra.ev("grabbed", t, 1, "", "Example.1080p.x265-Prof", 4700, 5)
        self.assertEqual(self.settle(2 * H)[1][1, ""]["result"], "unknown")

    def test_one_download_counts_for_one_search(self):
        both = [(1, 1), (2, 1)]
        t = self.search("sonarr", 30, 1)
        self.search("sonarr", 30, 2, at=10)
        self.so.ev("grabbed", t, 30, "SABnzbd_nzo_aaaaaaaa", "Example.S01-S02.x265-Prof", 4900, 9, both)
        _n, r = self.settle(2 * H)
        self.assertEqual((r[30, 1]["result"], r[30, 2]["result"]), ("coming", "unknown"))
        self.assertEqual(r[30, 2]["why"], "its download counts for another search")
        self.assertEqual(r[30, 1]["dl"], ["aaaaaaaa"])                       # the last 8: SABnzbd's all start alike

    def test_a_pack_that_came_for_another_search(self):
        """what the season without the pack says: unknown when both searches ran as it was grabbed, also once it is in;
        nothing when its own search was over by then"""
        both, name = [(1, 1), (2, 1)], "Example.S01-S02.x265-Prof"
        for i, apart, words in ((40, 10, "unknown"), (41, 1000, "nothing")):
            with self.subTest(apart=apart):
                self.search("sonarr", i, 1, at=i * 5000)
                t = self.search("sonarr", i, 2, at=i * 5000 + apart)
                if apart == 1000:                                            # grabbed in the first search's time alone
                    t -= apart
                self.so.ev("grabbed", t, i, f"pack{i}aaaa", name, 4900, 9, both)
                self.assertEqual(self.settle(i * 5000 + 2 * H)[1][i, 2]["result"], words)
                self.so.ev("downloadFolderImported", t + 3 * H, i, f"pack{i}aaaa", name, 4900, 9, both, importedPath="/t")
                r = self.settle(i * 5000 + 5 * H)[1]
                self.assertEqual((r[i, 1]["result"], r[i, 2]["result"]), ("better", words))
                self.assertEqual("why" in r[i, 2], words == "unknown")

    def test_the_searches_own_pick(self):
        name = "Example.1080p.BluRay.x265-Prof"
        self.search("radarr", 1, result="grabbed", release=name)
        self.ra.ev("grabbed", self.t0 - 5, 1, "a1", name, 4700, 5, src="InteractiveSearch")
        self.search("radarr", 2, at=200, result="nothing")
        self.search("radarr", 3, at=400, result="nothing", answered=False)
        _n, r = self.settle(2 * H)
        self.assertEqual([r[i, ""]["result"] for i in (1, 2, 3)], ["coming", "nothing", "unknown"])

    def test_an_answer_that_is_no_list_of_releases(self):
        r = {}
        self.ra.say = {"/release?movieId=1": {"error": "x"}}
        T.release_search(self.ra, "/release?movieId=1", r)
        self.assertIs(r["answered"], False)

    def test_a_library_not_reached(self):
        self.search("radarr", 1)
        self.assertEqual(self.settle(2 * H, clients={}), (0, {}))            # --only another library
        self.assertEqual(self.settle(2 * H, clients={}, absent=True)[1][1, ""]["result"], "unknown")
        self.assertEqual(self.settle(3 * H)[1][1, ""]["result"], "nothing")

    def test_the_file_survives_a_cut_line_and_stays_small(self):
        self.search("radarr", 1)
        self.settle(2 * H)
        with open(self.path, "a") as fh:
            fh.write('{"at": "2026-12-01T00:0')                               # a hard stop in mid-write
        self.search("radarr", 2, at=200)
        _n, r = self.settle(3 * H)
        self.assertEqual({k[0] for k in r}, {1, 2})
        old = dict(self.rows_ok()[0], at="2020-01-01T00:00:00Z")
        with open(self.path, "a") as fh:
            fh.write((json.dumps(old) + "\n") * 300)
        self.search("radarr", 3, at=400)
        self.settle(4 * H)
        self.assertEqual(sorted(x["id"] for x in self.rows()), [1, 2, 3])     # rewritten: only what counts
        with mock.patch.object(T, "RESULTS_MAX", 2):
            with open(self.path, "a") as fh:
                fh.write("x\n" * 200)
            self.search("radarr", 4, at=600)
            self.settle(5 * H)
        self.assertEqual(sorted(x["id"] for x in self.rows()), [3, 4])

    def rows_ok(self):
        return list(T.load_results(self.model)[0].values())

    def test_no_other_reader_sees_the_rows(self):
        self.search("radarr", 1)
        hist = T.load_sweep_history(T.state_path(self.model, "sweep-history.jsonl"))
        self.settle(2 * H)
        self.assertEqual(T.load_sweep_history(T.state_path(self.model, "sweep-history.jsonl")), hist)
        self.assertEqual(len(hist), 1)
        root = os.path.dirname(HERE)
        for d in ("service_parts", "."):
            for f in os.listdir(os.path.join(root, d)):
                if f.endswith(".py") and (d != "." or f in ("service.py", "statedb.py")):
                    with open(os.path.join(root, d, f), encoding="utf-8") as fh:
                        self.assertNotIn("search-results", fh.read(), f)      # pages ask arrtool's two readers

    def test_what_it_reads(self):
        """one read a search, once, and three a library each time (four once a file came); no write, no indexer"""
        for i in range(1, 11):
            self.search("radarr", i, at=i * 10)
        sent, self.ra.reads = len(self.ra.writes), []
        self.settle(2 * H, daily=False)
        self.assertEqual((sum(p.startswith("/command/") for p in self.ra.reads), len(self.ra.reads)), (10, 13))
        self.ra.reads = []
        self.settle(5 * H, daily=False)                                      # the running search asks no second time
        self.assertEqual((self.ra.reads, len(self.ra.writes)), ([], sent))

    def test_a_fault_never_ends_the_run_but_a_refused_write_does(self):
        out = io.StringIO()
        with mock.patch.object(T, "settle_results", side_effect=ValueError("x")), redirect_stdout(out):
            self.assertEqual(T.settle_results_quietly(self.model, {}), 0)
        self.assertIn("search results not written", out.getvalue())
        with mock.patch.object(T, "settle_results", side_effect=T.Abort("no")), self.assertRaises(T.Abort):
            T.settle_results_quietly(self.model, {})


    # ---- 1.1.9: the rest counter follows the row (settle_snoozes), and the counts the pages show
    def counted(self, dt, m=None, streak=2, **sw):
        """radarr:1's sweep-meta.json entry once the search at t0 is `dt` seconds old"""
        m = m if m is not None else {"lane": "x264", "pending": self.t0, "streak": streak}
        self.settle(dt)
        T.settle_snoozes(self.model, {"radarr:1:": m}, dict({"snooze_after": 9}, **sw), now_ts=self.t0 + dt)
        return m

    def test_a_download_that_fails_later_is_no_find(self):
        t = self.search("radarr", 1)
        self.ra.ev("grabbed", t, 1, "a1", "Example.1080p.x265-Prof", 4700, 5)
        m = self.counted(2 * H)
        self.assertEqual((m["streak"], m["pending"]), (2, self.t0))           # downloading: neither yet
        self.ra.ev("downloadFailed", t + 5 * H, 1, "a1", "Example.1080p.x265-Prof")
        self.assertEqual(self.counted(86400, m)["streak"], 3)                 # lost: one more
        self.assertEqual(self.counted(2 * 86400, m)["streak"], 3)             # once a search
        self.ra.ev("grabbed", t + 9, 1, "a2", "Example.1080p.x265-Prof", 4700, 5)
        self.ra.ev("downloadFolderImported", t + 3 * 86400, 1, "a2", "Example.1080p.x265-Prof", 4700, 5, importedPath="/m")
        m["next"] = self.t0 + 60 * 86400
        self.counted(4 * 86400, m)
        self.assertEqual((m["streak"], m["next"], m["pending"]), (0, 0, None))    # it came in after all

    def test_what_each_result_does_to_the_counter(self):
        for i, (result, want, waits) in enumerate((("nothing", 3, True), ("lost", 3, True), ("better", 0, False),
                                                   ("other", 2, False), ("coming", 2, True), ("unknown", 2, True))):
            key, t = f"radarr:{50 + i}:", self.t0
            _testenv.result_row(self.model, key, t, result, lane="x264")
            meta = {key: {"lane": "x264", "pending": t, "streak": 2}}
            T.settle_snoozes(self.model, meta, {"snooze_after": 9}, now_ts=t + 2 * H)
            self.assertEqual((meta[key]["streak"], bool(meta[key]["pending"])), (want, waits), result)
            T.settle_snoozes(self.model, meta, {"snooze_after": 9}, now_ts=t + 16 * 86400)
            self.assertEqual((meta[key]["streak"], meta[key]["pending"], "counted" in meta[key]), (want, None, False), result)

    def test_only_its_own_searchs_row_counts(self):
        t = self.t0
        _testenv.result_row(self.model, "radarr:1:", t - 5 * H, "nothing", lane="x264")       # the search before
        _testenv.result_row(self.model, "radarr:1:", t, "nothing", lane="missing")            # another kind's
        _testenv.result_row(self.model, "radarr:2:", t, "nothing", lane="x264")               # another title's
        self.assertEqual(self.counted(2 * H)["streak"], 2)

    def test_a_last_result_still_counts_after_a_long_pause(self):
        """the search was off for weeks: the daily report wrote the row, the rest runs from the search"""
        _testenv.result_row(self.model, "radarr:1:", self.t0, "nothing", lane="x264")
        meta = {"radarr:1:": {"lane": "x264", "pending": self.t0, "streak": 2}}
        now = self.t0 + 40 * 86400
        T.settle_snoozes(self.model, meta, {"snooze_after": 3, "snooze_days": 7}, now_ts=now)
        self.assertEqual((meta["radarr:1:"]["streak"], meta["radarr:1:"]["next"], meta["radarr:1:"]["pending"]),
                         (3, self.t0 + 7 * 86400, None))
        meta = {"radarr:2:": {"lane": "x264", "pending": self.t0, "streak": 2}}          # no row: not known, no count
        T.settle_snoozes(self.model, meta, {"snooze_after": 3}, now_ts=now)
        self.assertEqual((meta["radarr:2:"]["streak"], meta["radarr:2:"]["pending"]), (2, None))

    def test_a_looping_titles_rest_stands_when_its_copy_came_in(self):
        _testenv.result_row(self.model, "radarr:1:", self.t0, "better", lane="x264")
        nxt = self.t0 + 60 * 86400
        m = self.counted(2 * H, {"lane": "x264", "pending": self.t0, "streak": 2, "next": nxt, "loop_rest": "2 swaps"})
        self.assertEqual((m["streak"], m["next"]), (0, nxt))

    def test_the_counts_the_pages_show(self):
        ts = self.t0
        for i, (r, more) in enumerate([("better", {"x265": 1, "files": 1}), ("better", {"x265": 0}), ("other", {}),
                                       ("lost", {}), ("nothing", {}), ("nothing", {}), ("coming", {}), ("unknown", {})]):
            _testenv.result_row(self.model, f"radarr:{i}:", ts + i, r, lane="x264" if i else "missing", **more)
        _testenv.result_row(self.model, "radarr:4:", ts + 4, "better", lane="x264", x265=2)     # its newer row counts
        _testenv.result_row(self.model, "sonarr:4:1", ts, "nothing", lane="x264")
        _testenv.result_row(self.model, "radarr:99:", ts - 200 * 86400, "nothing", lane="x264")   # too long ago
        got = T.search_results_by_library(self.model)
        self.assertEqual(sorted(got), ["radarr", "sonarr"])
        self.assertEqual(got["radarr"]["since"], T.utc_from_ts(ts).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertEqual(T.found_counts(got["radarr"]), {"nothing": 1, "coming": 1, "better": 3, "other": 1, "lost": 1,
                                                        "unknown": 1, "x265": 2, "judged": 6})
        self.assertEqual(T.found_counts(got["radarr"], ("x264",))["judged"], 5)
        self.assertIsNone(T.found_counts(None))


class ResultsOfARun(_Sweep):
    def test_a_grab_by_the_search_itself_waits_for_its_download(self):
        """a minimum-rank search's grab: no find until the file is in"""
        key = "radarr:3:"
        T.save_meta(self.model, {"_data_sha": self.model.tool_info().get("data_sha"), key: {"streak": 1}})
        self.sweep(search=lambda *a: ("grabbed x", "Barbershop.x265-GRP", False))
        m = T.load_meta(self.model)[key]
        self.assertEqual(m["streak"], 1)
        self.assertTrue(m["pending"])

    def test_the_counter_is_settled_while_the_search_waits(self):
        t, key = time.time() - 2 * H, "radarr:3:"
        T.save_meta(self.model, {"_data_sha": self.model.tool_info().get("data_sha"),
                                 key: {"lane": "x264", "pending": t, "streak": 1}})

        def stop(*_a, **_k):
            open(os.path.join(self.model.state_dir, "sweep.stop"), "w").close()

        def rows(*_a, **_k):                            # the results come during the run: 3 hours on, its second look
            looks.append(time.time())
            if len(looks) == 2:
                _testenv.result_row(self.model, key, t, "nothing", lane="x264")
        looks, real = [], T.load_sweep_state
        old = lambda *a, **k: dict(real(*a, **k), _results_day=time.time())        # noqa: E731  today's look is done
        with mock.patch.object(T, "sweep_guards", lambda *a: "queue: 99 downloads"), mock.patch.object(T, "nap", stop), \
                mock.patch.object(T, "RESULTS_EVERY", 0), mock.patch.object(T, "load_sweep_state", old), \
                mock.patch.object(T, "settle_results_quietly", rows):
            self.sweep()
        self.assertEqual(len(looks), 2)
        self.assertEqual((self.calls, T.load_meta(self.model)[key]["streak"]), ([], 2))

    def pend(self, t, **m):
        T.save_meta(self.model, {"_data_sha": self.model.tool_info().get("data_sha"),
                                 "radarr:3:": dict({"lane": "x264", "pending": t}, **m)})

    def test_a_result_that_is_there_at_the_start_rests_the_title_before_the_list_is_made(self):
        self.pend(time.time() - 4 * 86400)
        self.sweep(snooze_after=1, recheck_days=1)
        self.assertIn("radarr:3:", self.calls)              # no result: it is searched
        self.calls.clear()
        os.remove(self.st_path)
        t = time.time() - 4 * 86400
        self.pend(t)
        _testenv.result_row(self.model, "radarr:3:", t, "nothing", lane="x264")
        self.sweep(snooze_after=1, recheck_days=1)
        self.assertNotIn("radarr:3:", self.calls)

    def test_an_answer_that_made_no_sense_adds_nothing(self):
        for answered, want in ((False, 1), (True, 2)):
            self.pend(None, streak=1)
            if os.path.exists(self.st_path):
                os.remove(self.st_path)

            def search(model, cli, app, r, near, a=answered):
                r["answered"] = a
                return "nothing at the minimum rank", None, False
            self.sweep(search=search)
            self.assertEqual(T.load_meta(self.model)["radarr:3:"]["streak"], want, answered)

    def test_a_probes_answer_that_made_no_sense_adds_nothing(self):
        for answered, want in ((False, 1), (True, 2)):
            T.save_meta(self.model, {"_data_sha": self.model.tool_info().get("data_sha"),
                                     "radarr:3:": {"lane": "x264", "streak": 1}})
            if os.path.exists(self.st_path):
                os.remove(self.st_path)
            asked = []

            def probe(model, cli, app, r, near, a=answered):
                asked.append(T.target_key(r))
                r["answered"] = a
                return {"found": 0, "approved": 0, "beats": False}
            self.ready()
            with mock.patch.object(T, "probe_target", probe):
                rc, out = self.run_cmd(T.cmd_sweep, apply=False, probe=5, batch=5, pause=None, max_batches=1)
            self.assertEqual(rc, 0, out)
            self.assertIn("radarr:3:", asked)
            self.assertEqual(T.load_meta(self.model)["radarr:3:"]["streak"], want, answered)

    def test_the_search_itself_looks_again_at_a_download_on_its_way_once_a_day(self):
        """with the Upgrade report off: a grab still downloading at the first look, in or lost by a later one"""
        t = float(int(time.time() - 6 * 86400))
        os.makedirs(self.model.state_dir, exist_ok=True)
        h = {"at": T.utc_from_ts(t).strftime("%Y-%m-%dT%H:%M:%SZ"), "instance": "radarr", "app": "radarr", "id": 3,
             "season": "", "lane": "x264", "result": "searched", "cmd": 77, "title": "Example"}
        with open(os.path.join(self.model.state_dir, "sweep-history.jsonl"), "w") as fh:
            fh.write(json.dumps(h) + "\n")
        looks = []
        with mock.patch.object(T, "result_records", lambda *a: looks.append(a) or []):
            for result, day, want in (("coming", 0, 1), ("coming", time.time() - 3600, 0), ("lost", 0, 1)):
                looks.clear()
                _testenv.result_row(self.model, "radarr:3:", t, result, lane="x264", win=["completed", t, t + 60])
                with open(self.st_path, "w") as fh:
                    json.dump({"_results_day": day}, fh)
                self.sweep()
                self.assertEqual(len(looks), want, (result, day))

    def test_the_upgrade_report_stores_the_counts_and_reads_the_rows_once(self):
        _testenv.result_row(self.model, "radarr:3:", time.time() - 9 * 86400, "nothing", lane="x264")
        with mock.patch.object(T, "load_results", side_effect=T.load_results) as lr:
            rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=2, json=False, only=None)
        self.assertEqual(rc, 0, out)
        self.assertEqual(sum(c.args[1:2] == (T.RESULTS_SHOW_DAYS,) for c in lr.call_args_list), 1)
        insts = T.load_json(T.state_path(self.model, "upgrades.json"), "x")["instances"]
        self.assertEqual(T.found_counts(insts["radarr"]["results"])["nothing"], 1)
        self.assertEqual(T.found_counts(insts["sonarr"]["results"])["judged"], 0)
        self.assertEqual(insts["radarr"]["x265_swaps"], {"days": 30, "files": 0, "unsized": 0, "old_bytes": 0, "new_bytes": 0})
        self.assertIn("1 nothing grabbed", out)
        self.assertIn("no rate under 50 known results", out)

    def history(self):
        with open(os.path.join(self.model.state_dir, "sweep-history.jsonl")) as fh:
            return [json.loads(x) for x in fh]

    def test_a_search_keeps_its_commands_number_and_the_old_score(self):
        self.sweep(search=T.search_target)
        rows = [r for r in self.history() if r.get("result") == "searched"]
        self.assertTrue(rows)
        for r in rows:
            self.assertIsInstance(r["cmd"], int)
            self.assertIn("was", r)

    def test_a_search_with_no_clear_answer_is_in_the_history(self):
        def search(model, cli, app, r, near):
            r["asked"] = True
            raise RuntimeError("timed out")
        self.sweep(search=search)
        self.assertEqual({(r["result"], r["cmd"]) for r in self.history()}, {("searched", None)})

    def test_results_are_settled_while_the_search_waits(self):
        got = []

        def stop(*_a, **_k):
            open(os.path.join(self.model.state_dir, "sweep.stop"), "w").close()
        with mock.patch.object(T, "sweep_guards", lambda *a: "queue: 99 downloads"), mock.patch.object(T, "nap", stop), \
                mock.patch.object(T, "settle_results", lambda *a, **k: got.append(k) or 0):
            self.sweep()
        self.assertEqual((self.calls, got), ([], [{"daily": True}]))          # held: no search, the results still

    def test_results_are_settled_with_nothing_left_to_search(self):
        for hook in (lambda p: [rs.clear() for rs in p.values()], None):
            got = []
            st = os.path.join(self.model.state_dir, "sweep-state.json")
            if os.path.exists(st):
                os.remove(st)
            spent = (lambda meta, lane, when=None: 0) if hook else (lambda meta, lane, when=None: 99)
            with mock.patch.object(T, "settle_results", lambda *a, **k: got.append(k) or 0), \
                    mock.patch.object(T, "lane_count_today", spent):
                for _ in range(2):                          # the service starts such a run every hour: one look a day
                    self.sweep(plan_hook=hook, lanes={"x264": 1, "cf_score": 1, "cutoff": 1, "missing": 1})
            self.assertEqual((self.calls, got), ([], [{"daily": True}]), "no target" if hook else "every lane spent")

    def two_season_pack(self):
        """whole runs: the sweep searches both seasons of a show, whose commands overlap, and a movie; one pack holding
        both seasons is grabbed meanwhile. Then the daily report"""
        so, ra = _Arr("sonarr", version="4.0.20"), _Arr("radarr", version="6.4.4")
        so.__dict__.update({k: v for k, v in self.sonarr.__dict__.items()})
        ra.__dict__.update({k: v for k, v in self.radarr.__dict__.items()})
        so.clock = ra.clock = time.time()
        so.history, ra.history = [], []
        so.items.append({"id": 9, "title": "Pack Show", "year": 2020, "monitored": True, "qualityProfileId": 1,
                         "seasons": [{"seasonNumber": n, "monitored": True} for n in (1, 2)]})
        so.wanted_missing_records = [
            {"id": sn * 100 + e, "seriesId": 9, "seasonNumber": sn, "episodeNumber": e, "airDateUtc": "2020-01-01T00:00:00Z",
             "series": {"title": "Pack Show", "qualityProfileId": 1}} for sn in (1, 2) for e in (1, 2, 3)]
        so.episodes = list(getattr(so, "episodes", [])) + [dict(e, monitored=True) for e in so.wanted_missing_records]
        self.sonarr, self.radarr = so, ra
        self.clients.update(sonarr=(so, "sonarr", "4.0.20"), radarr=(ra, "radarr", "6.4.4"))
        self.sweep(search=T.search_target)
        so.ev("grabbed", so.clock + 60, 9, "SABnzbd_nzo_pack0001", "Pack.Show.S01-S02.1080p.x265-Prof", 4900, 20,
              [(sn, e) for sn in (1, 2) for e in (1, 2, 3)])
        rc, out = self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=2, json=False, only=None)
        self.assertEqual(rc, 0, out)
        return so, list(T.load_results(self.model)[0].values())

    def test_overlapping_searches_whole_run(self):
        so, rows = self.two_season_pack()
        cmds = [c for c in so.commands if c.get("seriesId") == 9]
        self.assertEqual(sorted((c["name"], c["seasonNumber"]) for c in cmds), [("SeasonSearch", 1), ("SeasonSearch", 2)])
        show = [r for r in rows if r["instance"] == "sonarr" and r["id"] == 9]
        self.assertEqual(sorted(r["result"] for r in show), ["coming", "unknown"], rows)      # one download, one search
        self.assertEqual([r["dl"] for r in show if r["result"] == "coming"], [["pack0001"]])
        self.assertEqual({r["result"] for r in rows if r["instance"] == "radarr"}, {"nothing"})

    def test_the_daily_report_settles_them_with_the_search_off(self):
        got = []
        with mock.patch.object(T, "settle_results", lambda *a, **k: got.append(k) or 0):
            self.run_cmd(T.cmd_upgrade_report, days=30, loop_min=2, json=False, only=None)
        self.assertEqual(got, [{"daily": True, "absent": True}])


if __name__ == "__main__":
    unittest.main()
