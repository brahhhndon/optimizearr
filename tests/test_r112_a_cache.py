"""1.1.2 batch A: the ladder pages' caches. Organize in halves ("now" keyed on the snapshot and the files the Model
reads, never pending.json nor the Apps check; "after" on the staged edits that can change that library), each view
kind its own least-recently-used list (never clear()), one computation per key (single flight), which formats a file
matches kept apart from its score (a staged score or place is a sum), a staged change that changes matching counted
in the file-count worker (view["counting"]), the Builder kept per library, and the page cache's key that no longer
moves with the minute or every log line. Call counts, never wall times (a shared machine)."""
import collections
import json
import os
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
import test_changes as CH  # noqa: E402

GROUPS = ["eSev", "SEV", "QxR", "SAMPA", "Tigole", "TAoE", "MeGusta", "ZZTOP", "NTb", "Prof", "Sartre", "UTR"]


def movie(i, group, profile="1080p", codec="x265"):
    return {"title": f"Movie {i}", "year": 2000 + i % 20, "season": None, "group": group,
            "size": (2 + i % 7) * 1024 ** 3, "res": 2160 if i % 5 == 0 else 1080, "profile": profile,
            "name": f"Movie.{i}.{2000 + i % 20}.1080p.BluRay.{codec}-{group}.mkv", "codec": codec, "item": i}


def show(i, group, profile="1080p"):
    return dict(movie(i, group, profile), title=f"Show {i}", season=1 + i % 3,
                name=f"Show.{i}.S0{1 + i % 3}E01.1080p.WEB.x265-{group}.mkv")


def old_scores(model, name, files):
    """ladder_file_scores as 1.1.1 worked it out (every file evaluated against every format): the reference"""
    b = T.Builder(model, name)
    R = b.build()
    cfs = T.prepare_cfs(R["cfs"].values())
    app = (model.inst(name) or {}).get("app")
    out = []
    for f in files[:T.LADDER_FILES_MAX]:
        prof = str(f.get("profile") or "")
        names = T.evaluate(cfs, f["name"], app, filename=T.stored_file_name(f), group=f["group"],
                           size_gib=f["size"] / 1024 ** 3, release_type=1, resolution=f.get("res") or 1080)
        out.append((T.ladder_row_label(names, R), T._whatif_score(b, R, names, prof), prof))
    return out


class Base(CH.Base):
    def setUp(self):
        super().setUp()
        self.files = {"radarr": [movie(i, GROUPS[i % len(GROUPS)], "1080p" if i % 3 else "Keep 1080p",
                                       "x264" if i % 4 == 0 else "x265") for i in range(60)],
                      "sonarr": [show(i, GROUPS[(i * 5) % len(GROUPS)]) for i in range(40)],
                      "radarr-disney": [movie(i, GROUPS[(i * 7) % len(GROUPS)]) for i in range(20)],
                      "sonarr-kids": [show(i, GROUPS[(i * 3) % len(GROUPS)]) for i in range(20)]}
        T.write_snapshot(types.SimpleNamespace(state_dir=self.svc.state_dir), "snapshot-files.json.gz",
                         {n: {"files": f} for n, f in self.files.items()})

    def counting(self, name):
        """a counting wrapper around one of svc's methods: (calls list)"""
        real = getattr(self.svc, name)
        calls = []

        def wrap(*a, **k):
            calls.append(a)
            return real(*a, **k)
        setattr(self.svc, name, wrap)
        return calls

    def expect(self, v, lib, model_after=None):
        """the view's counts equal a full 1.1.1 pass over the snapshot, now and after"""
        files = self.files[lib]
        now = old_scores(self.svc.load_model(), lib, files)
        aft = old_scores(model_after, lib, files) if model_after is not None else None
        c = collections.Counter(lb for lb, _, _ in now)
        ca = collections.Counter(lb for lb, _, _ in aft) if aft is not None else None
        for r in v["rows"]:
            self.assertEqual(r["files"], c.get(r["cf"], 0), r["cf"])
            if ca is not None:
                self.assertEqual(r["files_after"], ca.get(r["cf"], 0), r["cf"])
        for cu in v["cutoffs"]:
            self.assertEqual(cu["below"], sum(1 for _, sc, pr in now if pr in cu["profiles"] and sc < cu["arr"]))
            if aft is not None:
                lim = cu["after"] if cu["after"] is not None else cu["arr"]
                self.assertEqual(cu["below_after"], sum(1 for _, sc, pr in aft if pr in cu["profiles"] and sc < lim))
        self.assertEqual(v["files_total"], len(now))


class Matches(Base):
    """match once, sum many: the same numbers as every file evaluated against every format"""

    def test_live_counts_equal_the_full_pass(self):
        m = self.svc.load_model()
        for lib in ("radarr", "sonarr"):
            with self.subTest(lib=lib):
                self.assertEqual(T.ladder_file_scores(m, lib, self.files[lib]), old_scores(m, lib, self.files[lib]))
                self.expect(self.svc.organizer_view(lib), lib)

    def test_a_place_and_a_score_override_are_a_sum(self):
        self.svc.organizer_view("radarr")
        with mock.patch("arrtool.ladder_file_matches", side_effect=T.ladder_file_matches) as lfm:
            self.svc.stage_rank_place("sev", "radarr", "down")
            v = self.svc.organizer_view("radarr")
            self.assertEqual(lfm.call_count, 0)              # no file evaluated again: a sum over the kept matches
            self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "1234"})
            v = self.svc.organizer_view("radarr")
            self.assertEqual(lfm.call_count, 0)
        self.assertFalse(v["counting"])
        staged, _ = self.svc._organizer_staged()
        self.assertTrue(any(r.get("after") != r.get("score") for r in v["rows"] if r["kind"] == "rank"))
        self.expect(v, "radarr", staged)

    def test_a_group_move_is_matched_again_never_summed(self):
        self.svc.organizer_view("radarr")
        self.svc.stage({"kind": "move", "group": "SEV", "tier": "qxr", "instance": "radarr"})
        staged, _ = self.svc._organizer_staged()
        live = self.svc._built(self.svc.load_model(), "radarr")[1]
        self.assertNotEqual(T._formats_fingerprint(live, "radarr"),
                            T._formats_fingerprint(T.Builder(staged, "radarr").build(), "radarr"))
        with mock.patch("arrtool.ladder_file_matches", side_effect=T.ladder_file_matches) as lfm:
            v = self.svc.organizer_view("radarr")            # a fake runner: the worker's pass runs right here
            self.assertEqual(lfm.call_count, 1)
        self.assertFalse(v["counting"])
        self.expect(v, "radarr", staged)

    def test_only_the_changed_formats_are_matched_again(self):
        m = self.svc.load_model()
        self.svc.stage({"kind": "move", "group": "SEV", "tier": "qxr", "instance": "radarr"})
        staged, _ = self.svc._organizer_staged()
        files = self.files["radarr"]
        prior = T.ladder_file_matches(m, "radarr", files)
        b = T.Builder(staged, "radarr")
        R = b.build()
        seen = []
        real = T.prepare_cfs

        def spy(cfs):
            cfs = list(cfs)
            seen.append([c["name"] for c in cfs])
            return real(cfs)
        with mock.patch("arrtool.prepare_cfs", side_effect=spy):
            got = T.ladder_file_matches(staged, "radarr", files, built=(b, R), prior=prior)
        self.assertLess(len(seen[0]), len(R["cfs"]) // 2)     # a few formats, not all of them
        self.assertEqual(T.ladder_file_sums(b, R, got), old_scores(staged, "radarr", files))


class Halves(Base):
    def test_a_stage_in_one_library_leaves_the_other_and_its_own_now(self):
        for lib in ("radarr", "sonarr"):
            self.svc.organizer_view(lib)
        now = self.counting("_organizer_now")
        after = self.counting("_organizer_after")
        self.svc.stage_rank_place("sev", "radarr", "down")
        self.svc.organizer_view("radarr")
        self.svc.organizer_view("sonarr")
        self.assertEqual(now, [])                            # neither library's live half is worked out again
        self.assertEqual(sorted(a[0] for a in after), ["radarr", "sonarr"])
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "1234"})
        self.svc.organizer_view("radarr")
        self.svc.organizer_view("sonarr")
        self.assertEqual(now, [])
        self.assertEqual(sorted(a[0] for a in after), ["radarr", "radarr", "sonarr"])   # sonarr's stays

    def test_the_apps_check_is_read_on_every_load_but_never_keys_the_cache(self):
        self.svc.organizer_view("radarr")
        now = self.counting("_organizer_now")
        with open(os.path.join(self.svc.state_dir, S.REPORTS["fleet"]), "w") as fh:
            json.dump({"at": "2026-12-21 09:00", "instances": {}}, fh)
        self.assertEqual(self.svc.organizer_view("radarr")["fleet_at"], "2026-12-21 09:00")
        self.assertEqual(now, [])

    def test_a_new_snapshot_counts_again(self):
        self.svc.organizer_view("radarr")
        self.files["radarr"] = self.files["radarr"][:10]
        time.sleep(0.01)
        T.write_snapshot(types.SimpleNamespace(state_dir=self.svc.state_dir), "snapshot-files.json.gz",
                         {n: {"files": f} for n, f in self.files.items()})
        os.utime(os.path.join(self.svc.state_dir, "snapshot-files.json.gz"), (time.time() + 5, time.time() + 5))
        v = self.svc.organizer_view("radarr")
        self.assertEqual(v["files_total"], 10)
        self.expect(v, "radarr")


class Lru(Base):
    def test_every_library_and_three_views_then_the_first_is_still_a_hit(self):
        libs = self.svc.organizer_libs()
        self.assertGreaterEqual(len(libs), 4)
        self.svc.organizer_view(libs[0])
        now = self.counting("_organizer_now")
        for lib in libs:
            self.svc.organizer_view(lib)
            self.svc.preferences_view(lib)
            self.svc.tier_ladder(lib)
        self.svc.stage_rank_place("sev", "radarr", "down")       # staged halves too: more entries, no clear()
        for lib in libs:
            self.svc.organizer_view(lib)
        n = len(now)
        self.svc.organizer_view(libs[0])
        self.assertEqual(len(now), n)                          # still cached
        self.assertEqual(n, len(libs) - 1)
        for kind, lru in self.svc.view_lru.items():
            self.assertLessEqual(len(lru), self.svc._view_lru_keep(kind), kind)

    def test_a_new_stamp_replaces_the_entry(self):
        for i in range(5):
            self.svc._view_cached("organize-now", "radarr", ("stamp", i), lambda i=i: {"i": i})
        self.assertEqual(list(self.svc.view_lru["organize-now"].values()), [(("stamp", 4), {"i": 4})])

    def test_least_recently_used_goes_first(self):
        keep = self.svc._view_lru_keep("ranks")
        for i in range(keep):
            self.svc._view_cached("ranks", f"lib{i}", 1, lambda: [i])
        self.svc._view_cached("ranks", "lib0", 1, lambda: self.fail("lib0 is cached"))
        self.svc._view_cached("ranks", "new", 1, lambda: ["new"])
        lru = self.svc.view_lru["ranks"]
        self.assertIn(("ranks", "lib0"), lru)
        self.assertNotIn(("ranks", "lib1"), lru)
        self.assertEqual(len(lru), keep)


class SingleFlight(Base):
    def test_two_requests_for_one_key_build_it_once(self):
        go, started, builds = threading.Event(), threading.Event(), []

        def build():
            builds.append(1)
            started.set()
            go.wait(10)
            return {"v": 1}
        out = []
        t1 = threading.Thread(target=lambda: out.append(self.svc._view_cached("organize-now", "radarr", 1, build)))
        t1.start()
        started.wait(10)
        t2 = threading.Thread(target=lambda: out.append(self.svc._view_cached("organize-now", "radarr", 1, build)))
        t2.start()
        # another key never waits on it, and the lock is free while it builds
        self.assertEqual(self.svc._view_cached("organize-now", "sonarr", 1, lambda: {"v": 2}), {"v": 2})
        self.assertTrue(self.svc.whatif_lock.acquire(timeout=1))
        self.svc.whatif_lock.release()
        go.set()
        t1.join(10)
        t2.join(10)
        self.assertEqual(builds, [1])
        self.assertEqual(out, [{"v": 1}, {"v": 1}])

    def test_a_failed_build_leaves_nothing_and_the_next_request_builds(self):
        with self.assertRaises(KeyError):
            self.svc._view_cached("organize-now", "radarr", 1, lambda: {}["x"])
        self.assertEqual(self.svc._view_cached("organize-now", "radarr", 1, lambda: {"v": 3}), {"v": 3})
        self.assertEqual(self.svc.view_inflight, {})

    def test_nothing_is_worked_out_under_the_lock(self):
        def free():
            self.assertTrue(self.svc.whatif_lock.acquire(blocking=False), "whatif_lock held while computing")
            self.svc.whatif_lock.release()
        rows, wi = S.tier_ladder_rows, T.what_if
        with mock.patch.object(S, "tier_ladder_rows", side_effect=lambda *a: (free(), rows(*a))[1]) as tl:
            self.svc.tier_ladder("radarr")
            self.svc.tier_ladder("radarr")
        self.assertEqual(tl.call_count, 1)
        with mock.patch("arrtool.what_if", side_effect=lambda *a, **k: (free(), wi(*a, **k))[1]) as w:
            self.svc.what_if("SEV", "qxr")
            self.svc.what_if("SEV", "qxr")
        self.assertEqual(w.call_count, 1)


class Counting(Base):
    def test_a_matching_change_shows_the_ladder_at_once_then_the_counts(self):
        self.svc.organizer_view("radarr")
        self.svc.ladder_bg_inline = False
        queued = []
        self.svc._ladder_bg = lambda key, work: queued.append((key, work))
        self.svc.stage({"kind": "move", "group": "SEV", "tier": "qxr", "instance": "radarr"})
        with mock.patch("arrtool.ladder_file_matches", side_effect=T.ladder_file_matches) as lfm:
            v = self.svc.organizer_view("radarr")
            self.assertEqual(lfm.call_count, 0)              # nothing matched in the request
        self.assertTrue(v["counting"])
        self.assertTrue(v["staged"])
        self.assertTrue(all(r["files_after"] is None for r in v["rows"]))
        self.assertTrue(all(c["below_after"] is None for c in v["cutoffs"]))
        self.assertTrue(any(r["files"] for r in v["rows"]))
        h = S.render_organizer(v)                            # the page draws it as with no staged counts
        self.assertIn("Upgrades stop at", h)
        self.assertEqual(len(queued), 1)
        self.svc.organizer_view("radarr")
        self.assertEqual(len(queued), 2)                     # the worker skips a key queued already (_ladder_bg)
        queued[0][1]()                                       # the worker's run
        v = self.svc.organizer_view("radarr")
        self.assertFalse(v["counting"])
        self.expect(v, "radarr", self.svc._organizer_staged()[0])

    def test_the_worker_runs_each_key_once_and_says_so(self):
        self.svc.ladder_bg_inline = False
        go, ran = threading.Event(), []

        def work():
            ran.append(1)
            self.assertIn("Organize file counts", self.svc.busy_now())
            go.wait(10)
        self.svc._ladder_bg("k", work)
        self.svc._ladder_bg("k", work)
        time.sleep(0.2)
        self.svc._ladder_bg("k", work)                       # running: not queued again
        go.set()
        for _ in range(100):
            if self.svc.ladder_bg_running is None and getattr(self.svc, "_ladder_bg_thread", None) is None:
                break
            time.sleep(0.05)
        self.assertEqual(ran, [1])
        self.assertNotIn("Organize file counts", self.svc.busy_now())

    def test_a_warm_after_an_audit_only_with_the_real_runner(self):
        queued = []
        self.svc._ladder_bg = lambda key, work: queued.append(key)
        self.svc.organize_warm()                             # a fake runner: nothing in the background
        self.assertEqual(queued, [])
        self.svc.ladder_bg_inline = False
        self.svc.organize_warm()
        self.assertEqual(sorted(k[1] for k in queued), sorted(self.svc.organizer_libs()))


class Builds(Base):
    def test_profiles_builds_each_library_once(self):
        real = T.Builder
        with mock.patch("arrtool.Builder", side_effect=real) as B:
            self.svc.profiles_page()
            first = B.call_count
            self.assertGreater(first, 0)
            self.svc.profiles_page()
            self.svc.changes_status()
            self.svc.own_format_rooms(["radarr", "sonarr"])
            self.assertEqual(B.call_count, first)
        with open(self.cpath, "a") as fh:                    # the config changed: built again
            fh.write("\n")
        os.utime(self.cpath, (time.time() + 5, time.time() + 5))
        with mock.patch("arrtool.Builder", side_effect=real) as B:
            self.svc.profiles_page()
            self.assertGreater(B.call_count, 0)

    def test_profiles_page_is_a_page_memo(self):
        self.svc.page_cache = True
        calls = self.counting("_profiles_page_build")
        a = self.svc.profiles_page()
        a["libraries"].append("mine")
        b = self.svc.profiles_page()
        self.assertEqual(len(calls), 1)
        self.assertNotIn("mine", b["libraries"])
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "qxr", "value": "1234"})   # pending/
        self.svc.profiles_page()
        self.assertEqual(len(calls), 2)


class PageKey(Base):
    def test_a_log_line_moves_the_key_once_a_step_and_the_minute_never(self):
        logs = os.path.join(self.svc.state_dir, "logs")
        p = os.path.join(logs, "fleet.log")
        step = S.Service.PAGE_LOG_STEP_NS
        t0 = (time.time_ns() // step) * step
        with open(p, "w") as fh:
            fh.write("one\n")
        os.utime(p, ns=(t0, t0))
        k = self.svc.page_state_key()
        with open(p, "a") as fh:
            fh.write("two\n")
        os.utime(p, ns=(t0 + step // 2, t0 + step // 2))
        self.assertEqual(self.svc.page_state_key(), k)       # the same step: a line more is not a new key
        self.clock.advance(minutes=1)
        self.assertEqual(self.svc.page_state_key(), k)
        os.utime(p, ns=(t0 + step, t0 + step))
        self.assertNotEqual(self.svc.page_state_key(), k)


if __name__ == "__main__":
    unittest.main()
