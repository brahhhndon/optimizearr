"""1.2.9: how a search ended, four cases that were judged wrong (the same torrent grabbed again, a season whose downloads
come in over days, a failed download's name on the row, a title that left the app), and backlog 136: a file at its
profile's until score but under the quality its profile wants is searched in the cutoff lane. Made-up data, offline.
Run: python3 -m unittest tests.test_results_129 -v"""
import copy, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_sweep_batch_checks as B  # noqa: E402
import test_sweep_guards as G  # noqa: E402
import test_why_not as W  # noqa: E402

H, D = 3600, 86400
X = "Example.1080p.BluRay.x265-"


class _Results(B.SearchResults):
    """only its fixture: the tests of SearchResults run in their own module"""


for _n in [n for n in dir(B.SearchResults) if n.startswith("test_")]:
    setattr(_Results, _n, None)


class Ends(_Results):
    def came(self, arr, at, i, dl, rel, score=4700, path=None, eps=()):
        gone = "movieFileDeleted" if arr is self.ra else "episodeFileDeleted"
        arr.ev(gone, at, i, None, f"/old/{path or i}.mkv", 25, 6, *([eps] if eps else []), reason="Upgrade")
        arr.ev("downloadFolderImported", at + 1, i, dl, rel, score, 5, *([eps] if eps else []),
               importedPath=f"/new/{path or i}")

    def test_the_same_torrent_grabbed_again_counts_for_the_later_search(self):
        t = self.search("radarr", 1)
        self.ra.ev("grabbed", t, 1, "HASH0001AAAAAAAA", X + "Prof", 4700, 5)
        self.assertEqual(self.settle(5 * D)[1][1, ""]["result"], "lost")
        first = self.rows()[-1]["at"]
        t = self.search("radarr", 1, at=8 * D)
        self.ra.ev("grabbed", t, 1, "HASH0001AAAAAAAA", X + "Prof", 4700, 5)
        self.came(self.ra, t + H, 1, "HASH0001AAAAAAAA", X + "Prof")
        self.settle(8 * D + 3 * H)
        self.settle(9 * D)                                    # the first one, looked at again, keeps its own end
        ends = {r["at"] == first: r["result"] for r in self.rows()}
        self.assertEqual(ends, {True: "lost", False: "better"})

    def test_one_download_of_two_titles_still_counts_once(self):
        """another title's search is no later search of the same one"""
        t = self.search("radarr", 1)
        self.ra.ev("grabbed", t, 1, "PACK0001AAAAAAAA", X + "Prof", 4700, 5)
        self.settle(2 * H)
        t = self.search("radarr", 2, at=3 * H)
        self.ra.ev("grabbed", t, 2, "PACK0001AAAAAAAA", X + "Prof", 4700, 5)
        r = self.settle(6 * H)[1][2, ""]
        self.assertEqual((r["result"], r["why"]), ("unknown", "its download counts for another search"))

    def test_the_row_names_the_release_that_came_in(self):
        t = self.search("radarr", 2)
        self.ra.ev("grabbed", t, 2, "bad00001", X + "First", 4700, 9)
        self.ra.ev("downloadFailed", t + H, 2, "bad00001", X + "First")
        self.ra.ev("grabbed", t + H + 60, 2, "good0002", X + "Second", 4200, 3)
        self.came(self.ra, t + 2 * H, 2, "good0002", X + "Second", 4200)
        r = self.settle(5 * H)[1][2, ""]
        self.assertEqual((r["result"], r["release"], r["score"], r["failed"]), ("better", X + "Second", 4200, 1))

    def test_a_season_is_looked_at_until_its_last_download_is_in(self):
        t = self.search("sonarr", 20, 1)
        for e in range(1, 5):
            self.so.ev("grabbed", t, 20, f"ep{e:06d}", f"Example.S01E{e:02d}.x265-Prof", 4900, 1, [(1, e)])
        self.came(self.so, t + H, 20, "ep000001", "Example.S01E01.x265-Prof", 4900, "e1", [(1, 1)])
        r = self.settle(D)[1][20, 1]
        self.assertEqual((r["files"], r["left"]), (1, 3))
        for e in range(2, 5):
            self.came(self.so, t + 3 * D + e * H, 20, f"ep{e:06d}", f"Example.S01E{e:02d}.x265-Prof", 4900, f"e{e}", [(1, e)])
        r = self.settle(4 * D)[1][20, 1]
        self.assertEqual((r["files"], r.get("left")), (4, None))
        have = {"result": "better", "left": 1}
        self.assertTrue(T.result_open(have, 13 * D, True))
        self.assertFalse(T.result_open(have, 15 * D, True))                     # a download that never comes ends too
        self.assertFalse(T.result_open({"result": "better"}, 3 * D, True))      # all in: two days, as before

    def test_a_better_file_that_comes_late_still_clears_the_rest(self):
        t = self.search("sonarr", 21, 1, lane="cf_score", was=3000)
        for e, sc in ((1, 2000), (2, 4900)):
            self.so.ev("grabbed", t, 21, f"two{e:05d}", f"Example.S01E{e:02d}.x265-Prof", sc, 1, [(1, e)])
        self.so.ev("downloadFolderImported", t + H, 21, "two00001", "Example.S01E01.x265-Prof", 2000, 1, [(1, 1)],
                   importedPath="/tv/1")
        meta = {"sonarr:21:1": {"pending": self.t0, "lane": "cf_score", "streak": 2, "next": self.t0 + 40 * D}}
        self.assertEqual(self.settle(D)[1][21, 1]["result"], "other")
        T.settle_snoozes(self.model, meta, {}, self.t0 + D)
        self.assertEqual(meta["sonarr:21:1"]["pending"], self.t0)
        self.so.ev("downloadFolderImported", t + 3 * D, 21, "two00002", "Example.S01E02.x265-Prof", 4900, 1, [(1, 2)],
                   importedPath="/tv/2")
        self.assertEqual(self.settle(4 * D)[1][21, 1]["result"], "better")
        T.settle_snoozes(self.model, meta, {}, self.t0 + 4 * D)
        self.assertEqual((meta["sonarr:21:1"]["streak"], meta["sonarr:21:1"]["next"]), (0, 0))

    def test_a_title_that_left_the_app_keeps_what_was_known(self):
        t = self.search("radarr", 3)
        self.ra.ev("grabbed", t, 3, "dl000003", X + "Prof", 4700, 5)
        self.came(self.ra, t + H, 3, "dl000003", X + "Prof")
        was = self.settle(6 * H)[1][3, ""]
        self.assertEqual(was["result"], "better")
        self.ra.history[:] = []
        n, r = self.settle(30 * H)
        self.assertEqual((n, r[3, ""]), (0, was))


class UntilGivesWay(G._Radarr):
    """Barbershop (3) scores at its profile's until score, and its quality is under the profile's"""

    def setUp(self):
        super().setUp()
        self.radarr.profiles[0]["cutoffFormatScore"] = 2200
        self.f = self.movie_x265(3, 2300)
        self.radarr.wanted_cutoff_records = [{"id": 3, "title": "Barbershop", "qualityProfileId": 1,
                                              "movieFile": {"id": self.f["id"]}}]

    def plan(self, meta=None, **sw):
        p = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW, **sw), meta or {}, {})
        return [(lane, r["skip"], r.get("guard")) for lane, rs in p.items() for r in rs if r["id"] == 3]

    def test_it_is_searched_in_the_cutoff_lane(self):
        self.assertEqual(self.plan(), [("cutoff", "", None)])

    def test_the_daily_limit_of_that_lane_stays(self):
        self.assertEqual(T.sweep_lanes({})["cutoff"], 2)

    def test_at_the_wanted_quality_it_is_held_as_before(self):
        self.radarr.wanted_cutoff_records = []
        ((lane, skip, guard),) = self.plan()
        self.assertEqual((lane, guard), ("cf_score", "until"))
        self.assertTrue(skip.startswith("held: "))

    def test_with_the_cutoff_lane_off_it_is_held_as_before(self):
        ((lane, _skip, guard),) = self.plan(lanes={"cutoff": 0})
        self.assertEqual((lane, guard), ("cf_score", "until"))

    def test_a_hand_picked_file_is_left_alone(self):
        self.radarr.history = [G.grab(1, 3, "ABC", 2300, "InteractiveSearch"), G.imported(2, 3, "ABC")]
        ((lane, skip, guard),) = self.plan()
        self.assertEqual((lane, guard), ("cutoff", "handpicked"))
        self.assertTrue(skip.startswith("held: "))

    def test_a_file_that_was_not_seen_is_not_let_through(self):
        self.radarr.wanted_cutoff_records = [{"id": 3, "title": "Barbershop", "qualityProfileId": 1}]
        self.assertEqual([x[2] for x in self.plan()], ["until"])

    def test_a_skip_and_a_rest_still_count(self):
        meta = {"radarr:3:": {"next": time.time() + 9 * D, "streak": 3}}
        ((lane, skip, _g),) = self.plan(meta)
        self.assertEqual(lane, "cutoff")
        self.assertIn("resting until", skip)

    def test_a_season_keeps_the_search_for_its_missing_episodes(self):
        base = {"instance": "sonarr", "app": "sonarr", "id": 7, "season": 1}
        rows = [dict(base, lane="x264", guard="until"), dict(base, lane="cutoff", file_ids=[1]),
                dict(base, lane="missing", missing=[{"id": 5}])]
        left, gone = T.until_gives_way(copy.deepcopy(rows), {})
        self.assertEqual(([r["lane"] for r in left], gone), (["cutoff", "missing"], {"sonarr:7:1"}))
        with mock.patch.object(T, "search_by_episode", lambda r: r.update(by_episode=True)):
            got = [lane for lane, _r, _off in T._plan_rows(copy.deepcopy(rows), {})]
        self.assertEqual(got, ["cutoff", "missing"])


SW = G.SW


class WhyNotSaysTheSame(W.WhyNot):
    def test_a_file_under_the_wanted_quality_is_due(self):
        self.radarr.profiles[0]["cutoffFormatScore"] = 1
        f = next(f for f in self.radarr.files if f["movieId"] == 1)
        f["customFormatScore"] = 1990
        m = next(m for m in self.radarr.items if m["id"] == 1)
        t = self.one("Fast Five")
        self.assertIn("until score", t["verdict"])
        m["movieFile"] = dict(m.get("movieFile") or {}, id=f["id"], qualityCutoffNotMet=True)
        t = self.one("Fast Five")
        self.assertEqual([(x["lane"], x["skip"]) for x in t["targets"]], [("cutoff", "")])
        self.assertFalse([x for x in t["notes"] if "until score" in x])


for _n in [n for n in dir(W.WhyNot) if n.startswith("test_")]:
    setattr(WhyNotSaysTheSame, _n, None)


class TitlePage(unittest.TestCase):
    def test_the_verdict_says_the_search_still_looks(self):
        res = {"app": "radarr", "mode": "tiered", "monitored": True, "cutoff_score": 2200, "profile_best": 5200,
               "cutoff": "Bluray-1080p", "has_file": True,
               "files": [{"score": 2300, "codec": "x264", "cutoff_unmet": True}],
               "search": {"rows": [{"lane": "cutoff", "skip": ""}], "left": []}}
        words = " ".join(S.title_state(res, {})["words"])
        self.assertIn("reaches its target (2,200), but its quality is under Bluray-1080p", words)
        self.assertIn("the upgrade search still looks for a better release", words)


del _Results                                                  # a base only: not a test class of this module

if __name__ == "__main__":
    unittest.main()
