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
from ladder_facts import Ladder, lacks, read  # noqa: E402

HTML = {"Accept": "text/html"}
FETCH = {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "same-origin", "Sec-Fetch-Dest": "empty"}
JS = dict(FETCH, **{S.SCRIPT_HEADER: "1", "Accept": "application/json"})


def refreshes(page):
    """how often the page asks for itself again (seconds; [] = never)"""
    return [int(n.get("content")) for n in read(page).all("meta", http_equiv="refresh")]


def ladder_rows(html):
    """table rows on their own, as a Ladder (a browser drops a <tr> outside a table)"""
    return Ladder(f"<table data-oa=ladder>{html}</table>")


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
            self.assertEqual(refreshes(h), [S.ORGANIZE_REFRESH_S])
            self.assertEqual(lacks(read(h).text, "Counting the files on each rank", "This page updates by itself",
                                   "Counting the files below the score where upgrades stop"), [])
            self.assertEqual(lacks(read(h).text, "No file counts yet"), ["No file counts yet"])
            self.assertEqual([k[0] for k, _ in queued], ["organize-now"])
            queued[0][1]()                                   # the worker's run
        v = self.svc.organizer_view("radarr")
        self.assertFalse(v["counting"])
        self.assertFalse(v["now_counting"])
        self.expect(v, "radarr")
        self.assertEqual(refreshes(S.render_organizer(v)), [])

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
        self.assertEqual(lacks(read(S.render_organizer(v)).text, "from the last count"), [])     # and it says so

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
        self.assertEqual(lacks(self.svc.ladder_bg_failed_why("bad"), "division"), [])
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
        self.assertEqual(lacks(read(h).text, "File counts failed", "<b>boom</b>"), [])      # its text, never markup
        self.assertEqual(refreshes(h), [])


class Words(unittest.TestCase):
    """S04-R2-03, S12-R3: while counting, the live count stays and only the after side waits"""

    def test_files_cell_and_cut_line(self):
        r = {"files": 208, "files_after": None}
        self.assertEqual(read(S._org_files_cell(r, counting=True)).text, "208 → … files")
        self.assertEqual(read(S._org_files_cell(r, now_pending=True)).text, "…")
        c = {"arr": 3700, "profiles": ["HD"], "read": True, "files": 10, "below": 4, "below_after": None}
        waits = "With the staged changes: counting…"
        self.assertEqual(lacks(read(S._org_cut_row(c, lib="radarr", counting=True)).text, "4 of 10 files", 3700, waits), [])
        self.assertEqual(lacks(read(S._org_cut_row(c, lib="radarr")).text, "4 of 10 files", 3700, "counting…"),
                         ["counting…"])

    def test_staged_note(self):
        self.assertEqual(lacks(read(S.organize_staged_html("radarr", 2, ["x"], counting=True)).text, "2 changes",
                               "Counting the files after the staged changes", "This page updates by itself"), [])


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
        self.assertTrue({("ladder", "radarr"), ("ladder", "sonarr")} <= set(self.svc.view_lru["ladder"]))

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
        self.assertEqual({r.counting for r in Ladder(h).rows}, {"now"})
        self.assertEqual(lacks(Ladder(h).section("files").text, "This page updates by itself"), [])
        self.assertEqual(refreshes(h), [S.ORGANIZE_REFRESH_S])

    def test_after_counts_on_the_ladder(self):
        v = {"library": "sonarr", "files": {"labels": {"A": 5}, "after": {"A": None}, "staged": True,
                                            "counting": True, "cuts": {}}}
        self.assertEqual(read(S._ladder_files_cell({"cf": "A"}, v)).text, "5 → …")
        v["files"]["after"]["A"] = 3
        v["files"]["counting"] = False
        self.assertEqual(read(S._ladder_files_cell({"cf": "A"}, v)).text, "5 → 3")
        c = {"at": 3700, "arr": 3700, "profiles": ["HD"]}
        v["files"]["cuts"] = {(3700, ("HD",)): (4, None)}
        v["files"]["counting"] = True
        cut, = ladder_rows(S._ladder_cut_row(c, v, 5)).lines
        self.assertEqual((cut.at, cut.profiles, cut.below, cut.below_after, cut.counting), (3700, ["HD"], 4, None, "after"))
        self.assertEqual(lacks(cut.text, "with the staged changes: counting…"), [])
        v["files"]["cuts"] = {(3700, ("HD",)): (4, 2)}
        v["files"]["counting"] = False
        # ranks-7 (1.1.2): what the count counts, said: the files in the profile the line names
        cut, = ladder_rows(S._ladder_cut_row(c, v, 5)).lines
        self.assertEqual((cut.below, cut.below_after, cut.counting), (4, 2, None))
        self.assertEqual(lacks(cut.text, "4 files in this profile", "with the staged changes: 2"), [])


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
        self.assertEqual(lacks(a["message"], "Planning now"), [])
        L = Ladder(self.get("/ladder?lib=sonarr"))
        self.assertEqual((len(L.staged_list), L.section("staged").get("data-count-staged")), (2, "2"))
        r = L.row("qxr")
        self.assertEqual((r.id, a["score"]), ("lr-qxr", f"{S.fmt_n(r.now)} → {S.fmt_n(r.score)} staged"))

    def test_edit_on_ladder_anchors_exist(self):
        for lib in [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") == "tiered"]:
            with self.subTest(lib=lib):
                ids = {n.get("id") for n in Ladder(self.get(f"/ladder?lib={lib}")).all(id=True)}
                for path in (f"/tiers?lib={lib}", f"/preferences?lib={lib}"):     # 1.1.2: Organize is the Ladder
                    want = {x.split("#", 1)[1] for x in read(self.get(path)).hrefs if x.startswith(f"/ladder?lib={lib}#")}
                    self.assertEqual(want - ids, set(), path)

    def test_same_score_set_is_refused(self):
        cur = T.Builder(self.svc.load_model(), "sonarr").scores()["megusta"]
        with self.assertRaisesRegex(ValueError, f"Nothing staged: .* already scores {S.fmt_n(cur)}"):
            self.svc.stage_ladder_score("megusta", "sonarr", str(cur))
        self.assertEqual(self.svc.pending_edits(), [])
        L = Ladder(self.get("/ladder?lib=sonarr"))
        self.assertEqual({f.labels["value"].get("pattern") for f in L.forms_to("/changes/score")},
                         {"-?(?:[0-9]{1,4}|1[0-9]{4}|20000)?"})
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
                self.assertRegex(r.getheader("Location"), r"[?&]msg=[0-9a-f]{12}")
                self.assertEqual(self.svc.queue.count("plan"), 1)

    def test_a_refusal_shows_at_its_row(self):
        code, _, r = self.req("POST", "/changes/score", {"instance": "sonarr", "key": "megusta", "value": "x",
                                                         "back": "ladder"}, dict(self.origin, **HTML))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertRegex(loc, r"[?&]row=megusta(&|#|\Z)")
        L = Ladder(self.get(loc.split("#")[0]))
        said, at = L.said
        self.assertEqual(at, "lr-megusta")
        self.assertIn("Score: a whole number", said)           # a refusal: its exact words
        # right under its row: before the next one
        order = [n.get("id") or n.get("data-flash") for n in L.tables[0].walk() if "data-kind" in n or "data-flash" in n]
        self.assertEqual(order[order.index("lr-megusta") + 1], "lr-megusta")

    def test_place_words_name_no_file(self):
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        w = S.describe_edit(self.svc.pending_edits()[0])
        self.assertEqual(lacks(w, "x265 MeGusta", "instances.json", "rank_places"), ["instances.json", "rank_places"])

    def test_preferences_shows_a_staged_score(self):
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "megusta", "value": "800"})
        row, = read(self.get("/preferences?lib=sonarr")).all(id="pr-megusta")
        self.assertEqual(lacks(row.text, "staged", "800"), [])
        self.assertEqual([a.href for a in row.links if "Unstage" in a.text], ["/ladder?lib=sonarr#lr-megusta"])
        self.assertEqual(row.forms, [])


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
