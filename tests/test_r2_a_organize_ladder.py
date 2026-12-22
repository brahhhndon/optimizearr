"""Round 2 batch A: Organize and the Ladder never match files in the page request (a cold library shows the ladder at
once and the file-count worker counts; the last counts meanwhile; the page updates by itself), the worker survives a
failing count and a failing log write and the page says the count failed, the counting words on the files cells and
the cutoff lines, the Ladder's cache through _view_cached and its counts from Organize's worker, the in-place answer
carries the staged count, Edit on Ladder links land on a row that exists, a Set to the same score is refused, and the
rank routes queue the plan. Offline, made-up names. Call counts, never wall times (a shared machine).
Run: python3 -m unittest tests.test_r2_a_organize_ladder -v"""
import json
import os
import re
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
import test_r112_a_cache as AC  # noqa: E402

HTML = {"Accept": "text/html"}
FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
JS = dict(FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})


def wait_idle(svc, secs=20):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if getattr(svc, "_ladder_bg_thread", None) is None and svc.ladder_bg_running is None:
            return True
        time.sleep(0.02)
    return False


class ColdLoad(AC.Base):
    """S12-O1: organizer_view never calls ladder_file_matches on the request thread"""

    def test_a_cold_library_shows_the_ladder_and_counts_in_the_worker(self):
        self.svc.ladder_bg_inline = False
        queued = []
        self.svc._ladder_bg = lambda key, work: queued.append((key, work))
        main = threading.current_thread()
        on_main = []
        real = T.ladder_file_matches

        def spy(*a, **k):
            on_main.append(threading.current_thread() is main)
            return real(*a, **k)
        with mock.patch("arrtool.ladder_file_matches", side_effect=spy):
            v = self.svc.organizer_view("radarr")
            self.assertEqual(on_main, [])                    # nothing matched in the request
            self.assertTrue(v["counting"])
            self.assertTrue(v["now_counting"])
            self.assertFalse(v["now_stale"])
            self.assertTrue(v["rows"])                       # the ladder itself is there at once
            h = S.render_organizer(v)
            self.assertIn("Counting the files on each rank (a few seconds). This page updates by itself.", h)
            self.assertIn("<meta http-equiv=refresh content=5>", h.replace("<noscript>", ""))
            self.assertIn("Counting the files below the score where upgrades stop (", h)
            self.assertNotIn("No file counts yet", h)
            self.assertEqual([k[0] for k, _ in queued], ["organize-now"])
            queued[0][1]()                                   # the worker's run
        v = self.svc.organizer_view("radarr")
        self.assertFalse(v["counting"])
        self.assertFalse(v["now_counting"])
        self.expect(v, "radarr")
        self.assertNotIn("http-equiv=refresh", S.render_organizer(v))

    def test_a_new_snapshot_shows_the_last_counts_meanwhile(self):
        self.svc.organizer_view("radarr")                    # inline (fake runner): counted
        T.write_snapshot(types.SimpleNamespace(state_dir=self.svc.state_dir), "snapshot-files.json.gz",
                         {n: {"files": f[:10]} for n, f in self.files.items()})
        snap = os.path.join(self.svc.state_dir, "snapshot-files.json.gz")
        os.utime(snap, (time.time() + 5, time.time() + 5))
        self.svc.ladder_bg_inline = False
        self.svc._ladder_bg = lambda key, work: None
        with mock.patch("arrtool.ladder_file_matches", side_effect=AssertionError("matched in the request")):
            v = self.svc.organizer_view("radarr")
        self.assertTrue(v["now_counting"])
        self.assertTrue(v["now_stale"])
        self.assertEqual(v["files_total"], len(self.files["radarr"]))     # the last count, shown meanwhile
        self.assertIn("are from the last count", S.render_organizer(v))

    def test_same_snapshot_new_formats_match_only_the_changed_ones(self):
        self.svc.organizer_view("radarr")
        c = self.live_cfg()
        c["instances"]["radarr"].setdefault("score_overrides", {})["av1"] = -700     # a score: same definitions
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        got = []
        real = T.ladder_file_matches
        with mock.patch("arrtool.ladder_file_matches", side_effect=lambda *a, **k: (got.append(k.get("prior")),
                                                                                       real(*a, **k))[1]):
            self.svc.organizer_view("radarr")
        self.assertEqual(got, [])                            # the same definitions: the kept matches stand

    def test_warm_after_a_start_waits_for_the_main_loop(self):
        calls = []
        self.svc.organize_warm = lambda: calls.append(1)
        timers = []
        with mock.patch("threading.Timer", side_effect=lambda s, fn: timers.append(fn) or
                        types.SimpleNamespace(daemon=False, start=lambda: None)):
            born = time.monotonic()
            self.svc.last_tick = born
            self.svc.organize_warm_start(born, 2)
            timers.pop()()                                   # no tick yet: looks again
            self.assertEqual(calls, [])
            self.svc.last_tick = born + 30                   # the main loop ticked
            timers.pop()()
        self.assertEqual(calls, [1])                         # the snapshot exists: warmed


class Worker(CH.Base):
    """S11-08: a failing count or a failing log write leaves a worker that starts again"""

    def setUp(self):
        super().setUp()
        self.svc.ladder_bg_inline = False

    def test_a_work_that_raises(self):
        self.svc._ladder_bg("bad", lambda: 1 / 0)
        self.assertTrue(wait_idle(self.svc))
        self.assertIsNone(getattr(self.svc, "_ladder_bg_thread", None))
        self.assertIn("division", self.svc.ladder_bg_failed_why("bad"))
        ran = []
        self.svc._ladder_bg("bad", lambda: ran.append("again"))      # failed a moment ago: not queued again
        self.svc._ladder_bg("good", lambda: ran.append("good"))
        self.assertTrue(wait_idle(self.svc))
        self.assertEqual(ran, ["good"])
        self.svc.ladder_bg_failed["bad"] = (time.monotonic() - 999, "old")
        self.svc._ladder_bg("bad", lambda: ran.append("again"))      # past LADDER_BG_FAIL_KEEP: tried again
        self.assertTrue(wait_idle(self.svc))
        self.assertEqual(ran, ["good", "again"])

    def test_a_log_write_that_raises(self):
        def broken(*a, **k):
            raise OSError("disk full")
        self.svc.log = lambda name: types.SimpleNamespace(write=broken)
        self.svc._ladder_bg("bad", lambda: 1 / 0)
        self.assertTrue(wait_idle(self.svc))
        self.assertIsNone(getattr(self.svc, "_ladder_bg_thread", None))
        ran = []
        self.svc._ladder_bg("next", lambda: ran.append(1))
        self.assertTrue(wait_idle(self.svc))
        self.assertEqual(ran, [1])

    def test_the_page_says_the_count_failed(self):
        v = dict(self.svc.organizer_view("radarr"), count_error="<b>boom</b>", counting=False)
        h = S.render_organizer(v)
        self.assertIn("File counts failed: &lt;b&gt;boom&lt;/b&gt;", h)
        self.assertNotIn("http-equiv=refresh", h)


class Words(unittest.TestCase):
    """S04-R2-03, S12-R3: while counting, the live count stays and only the after side waits"""

    def test_files_cell_and_cut_line(self):
        r = {"files": 208, "files_after": None}
        self.assertTrue(S._org_files_cell(r, counting=True).startswith("208 → <span class=mut"))
        self.assertIn("…", S._org_files_cell(r, counting=True))
        self.assertEqual(S._org_files_cell(r, now_pending=True).count("…"), 1)
        c = {"arr": 3700, "profiles": ["HD"], "read": True, "files": 10, "below": 4, "below_after": None}
        h = S._org_cut_row(c, lib="radarr", counting=True)
        self.assertIn("4 of 10 files are below the score where upgrades stop (3,700) now.", h)
        self.assertIn("With the staged changes: counting…", h)
        self.assertNotIn("counting…", S._org_cut_row(c, lib="radarr"))

    def test_staged_note(self):
        h = S.organize_staged_html("radarr", 2, ["x"], counting=True)
        self.assertIn("Counting the files after the staged changes (a few seconds). This page updates by itself.", h)
        self.assertIn("<span class=stgn>2 changes</span>", h)


class LadderCache(CH.Base):
    """S03-01, S03-16: the Ladder's view through _view_cached (no clear-everything dict) and its counts Organize's"""

    def test_through_view_cached(self):
        self.assertFalse(hasattr(self.svc, "ladder_cache"))
        with mock.patch.object(S, "_ladder_compute", side_effect=S._ladder_compute) as lc:
            S.ladder_view(self.svc, "sonarr")
            S.ladder_view(self.svc, "sonarr")
            self.assertEqual(lc.call_count, 1)
            self.svc.stage_rank_place("qxr", "sonarr", "up")       # 1.1.2: ▲ swaps QxR and Sartre
            for _ in range(12):                              # many stages never wipe another library's entry
                S.ladder_view(self.svc, "sonarr")
            S.ladder_view(self.svc, "radarr")
            S.ladder_view(self.svc, "radarr")
            self.assertEqual(lc.call_count, 3)
        self.assertIn(("ladder", "radarr"), self.svc.view_lru["ladder"])
        self.assertIn(("ladder", "sonarr"), self.svc.view_lru["ladder"])

    def test_count_files_uses_organizes_worker(self):
        self.svc.ladder_bg_inline = False
        queued = []
        self.svc._ladder_bg = lambda key, work: queued.append(key)
        with mock.patch("arrtool.ladder_file_matches", side_effect=AssertionError("matched in the request")), \
                mock.patch("arrtool.ladder_file_scores", side_effect=AssertionError("scored in the request")):
            v = S.ladder_view(self.svc, "sonarr", count=True)
        self.assertTrue(queued)
        self.assertTrue(v["files"]["counting"])
        h = S.render_ladder(v)
        self.assertIn("This page updates by itself.", h)
        self.assertIn("http-equiv=refresh content=5", h)

    def test_after_counts_on_the_ladder(self):
        v = {"library": "sonarr", "files": {"labels": {"A": 5}, "after": {"A": None}, "staged": True,
                                            "counting": True, "cuts": {}}}
        self.assertIn("5 → <span class=mut", S._ladder_files_cell({"cf": "A"}, v))
        v["files"]["after"]["A"] = 3
        v["files"]["counting"] = False
        self.assertEqual(S._ladder_files_cell({"cf": "A"}, v), "5 → <b>3</b>")
        c = {"at": 3700, "arr": 3700, "profiles": ["HD"]}
        v["files"]["cuts"] = {(3700, ("HD",)): (4, None)}
        v["files"]["counting"] = True
        self.assertIn("with the staged changes: counting…", S._ladder_cut_row(c, v, 5))
        v["files"]["cuts"] = {(3700, ("HD",)): (4, 2)}
        v["files"]["counting"] = False
        # ranks-7 (1.1.2): what the count counts, said: the files in the profile the line names
        self.assertIn("4 files in this profile score below it today</span> · with the staged changes: 2",
                      S._ladder_cut_row(c, v, 5))


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def get(self, path):
        code, body, _ = self.req("GET", path)
        self.assertEqual(code, 200, path)
        return body.decode()

    def test_in_place_answer_carries_the_staged_count(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        # 1.1.2: ▼ swaps QxR with TAoE (1.1.3: one change, whatever ranks it shifts); Organize is the Ladder
        code, body, _ = self.req("POST", S.RANK_PLACE_POST, {"do": "down", "instance": "sonarr", "key": "qxr"},
                                 dict(self.origin, **JS))
        self.assertEqual(code, 200, body)
        a = json.loads(body)
        self.assertTrue(a["ok"])
        self.assertEqual(a["staged"], 2)
        self.assertEqual(a["row"], "lr-qxr")
        self.assertRegex(a["score"], r"^[\d,-]+ → [\d,-]+ staged\Z")
        self.assertIn("Planning now", a["message"])
        h = self.get("/ladder?lib=sonarr")
        self.assertIn("Staged <span class=lbadge>2</span>", h)
        self.assertIn("id='lr-qxr'", h)

    def test_edit_on_ladder_anchors_exist(self):
        for lib in [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") == "tiered"]:
            with self.subTest(lib=lib):
                ids = set(re.findall(r" id='([^']+)'", self.get(f"/ladder?lib={lib}")))
                for path in (f"/tiers?lib={lib}", f"/preferences?lib={lib}"):     # 1.1.2: Organize is the Ladder
                    h = self.get(path)
                    for want in re.findall(r"href='/ladder\?lib=" + re.escape(lib) + r"#([^']+)'", h):
                        self.assertIn(want, ids, path)

    def test_same_score_set_is_refused(self):
        cur = T.Builder(self.svc.load_model(), "sonarr").scores()["megusta"]
        with self.assertRaisesRegex(ValueError, f"Nothing staged: .* already scores {S.fmt_n(cur)}"):
            self.svc.stage_ladder_score("megusta", "sonarr", str(cur))
        self.assertEqual(self.svc.pending_edits(), [])
        self.assertIn("pattern='-?(?:[0-9]{1,4}|1[0-9]{4}|20000)?'", self.get("/ladder?lib=sonarr"))
        self.assertTrue(re.fullmatch(S.LADDER_SCORE_PATTERN, "-20000"))
        self.assertFalse(re.fullmatch(S.LADDER_SCORE_PATTERN, "20001"))

    def test_rank_routes_queue_the_plan(self):
        for path, body in ((S.RANK_PLACE_POST, {"do": "down", "instance": "sonarr", "key": "qxr"}),
                           (S.LEGACY_STEP_POST, {"do": "up", "instance": "sonarr", "key": "legacy264"}),
                           (S.LEGACY_POST, {"key": "legacy264", "instance": "sonarr", "place": "above:mid"})):
            with self.subTest(path=path):
                self.svc.queue[:] = []
                code, _, r = self.req("POST", path, body, dict(self.origin, **HTML))
                self.assertEqual(code, 303)
                self.assertIn("msg=", r.getheader("Location"), r.getheader("Location"))
                self.assertIn("plan", self.svc.queue)

    def test_a_refusal_shows_at_its_row(self):
        code, _, r = self.req("POST", "/changes/score", {"instance": "sonarr", "key": "megusta", "value": "x",
                                                         "back": "ladder"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertIn("row=megusta", loc)
        h = self.get(loc.split("#")[0])
        self.assertLess(h.index("id='lr-megusta'"), h.index("<tr class=lflash>"))
        self.assertIn("Score: a whole number", h[h.index("<tr class=lflash>"):])

    def test_place_words_name_no_file(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        w = S.describe_edit(self.svc.pending_edits()[0])
        self.assertNotIn("instances.json", w)
        self.assertNotIn("rank_places", w)

    def test_preferences_shows_a_staged_score(self):
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "800"})
        h = self.get("/preferences?lib=sonarr")
        row = re.search(r"<tr (?:role=row )?id='pr-megusta'.*?</tr>", h, re.S).group(0)
        self.assertIn("staged: your own score 800", row)
        self.assertIn("Unstage on the Ladder →", row)
        self.assertNotIn(S.RANK_PLACE_POST, row)


class TopPlace(CH.Base):
    def test_top_lower_than_now_is_said(self):
        c = self.live_cfg()
        c["instances"]["sonarr"]["score_overrides"] = {"megusta": 19000}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        m = self.svc.load_model()
        for k in ("sev", "prof", "qxr"):
            opts = S.rank_place_options(m, "sonarr", k)
            cur = T.Builder(m, "sonarr").scores().get(k)
            for t, w, sc in opts:
                if t == T.RANK_PLACE_TOP:
                    self.assertTrue(sc > cur or w == "top, lower than now", (k, sc, cur, w))


if __name__ == "__main__":
    unittest.main()
