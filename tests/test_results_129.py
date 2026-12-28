"""1.2.9: how a search ended, four cases that were judged wrong (the same torrent grabbed again, a season whose downloads
come in over days, a failed download's name on the row, a title that left the app), and backlog 136: a file at its
profile's until score but under the quality its profile wants is searched in the cutoff lane. Made-up data, offline.
Run: python3 -m unittest tests.test_results_129 -v"""
import copy, io, os, sys, time, unittest
from contextlib import redirect_stdout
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

    def test_a_download_on_its_way_ends_once_its_title_left_the_app(self):
        t = self.search("radarr", 3)
        self.ra.ev("grabbed", t, 3, "dl000003", X + "Prof", 4700, 5)
        self.assertEqual(self.settle(6 * H)[1][3, ""]["result"], "coming")
        self.ra.history[:] = []
        self.assertEqual(self.settle((T.COMING_DAYS - 1) * D)[1][3, ""]["result"], "coming")
        r = self.settle((T.COMING_DAYS + 1) * D)[1][3, ""]
        self.assertEqual((r["result"], r["why"], r["release"]), ("unknown", "its title left the app", X + "Prof"))
        self.assertEqual(self.settle((T.COMING_DAYS + 2) * D)[0], 0)            # and isn't looked at again

    def test_one_torrent_of_two_seasons_is_not_known_for_the_second(self):
        """it was grabbed long before too: that first time must not hide that the second search grabbed it"""
        t = self.search("sonarr", 20, 1)
        self.so.ev("grabbed", t, 20, "PACK0001AAAAAAAA", "Example.S01-S02.x265-Prof", 4900, 1, [(1, 1), (2, 1)])
        self.settle(2 * H)
        t = self.search("sonarr", 20, 2, at=8 * D)
        self.so.ev("grabbed", t, 20, "PACK0001AAAAAAAA", "Example.S01-S02.x265-Prof", 4900, 1, [(1, 1), (2, 1)])
        r = self.settle(8 * D + 3 * H)[1][20, 2]
        self.assertEqual((r["result"], r.get("why")), ("unknown", "its download counts for another search"))


class UntilGivesWay(G._Radarr):
    """Barbershop (3) scores at its profile's until score, and its quality is under the profile's"""

    def setUp(self):
        super().setUp()
        self.radarr.profiles[0]["cutoffFormatScore"] = 2200
        self.f = self.movie_x265(3, 2300)
        self.f["mediaInfo"]["videoDynamicRangeType"] = ""            # read by the app: SDR, and its sound is AC3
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

    def test_lossless_sound_or_hdr_stays_held_and_says_why(self):
        end = "It is under the quality its profile wants, but a better quality could replace its "
        for mi, words in (({"audioCodec": "TrueHD Atmos"}, "lossless sound (TrueHD Atmos)"),
                          ({"audioCodec": "DTS-HD MA"}, "lossless sound (DTS-HD MA)"),
                          ({"audioStreams": [{"codec": "AAC"}, {"codec": "FLAC"}]}, "lossless sound (FLAC)"),
                          ({"videoDynamicRangeType": "HDR10"}, "HDR"), ({"videoDynamicRange": "HDR"}, "HDR"),
                          ({"audioCodec": "PCM", "videoDynamicRangeType": "DV"}, "lossless sound (PCM) and HDR"),
                          ({"audioCodec": None}, "sound or picture, which isn't known yet"),
                          ({"videoDynamicRangeType": None}, "sound or picture, which isn't known yet")):
            was = dict(self.f["mediaInfo"])
            self.f["mediaInfo"].update(mi)
            ((lane, skip, guard),) = self.plan()
            self.f["mediaInfo"] = was
            self.assertEqual((lane, guard), ("cf_score", "until"), mi)
            self.assertTrue(skip.startswith("held: its file scores 2,300, at or above its profile's until score (2,200). "), skip)
            self.assertTrue(skip.endswith(end + words), skip)
        for mi in ({"audioCodec": "EAC3 Atmos"}, {"audioCodec": "DTS"}, {"videoDynamicRange": "SDR"}):     # neither of them
            self.f["mediaInfo"].update(mi)
            self.assertEqual(self.plan(), [("cutoff", "", None)], mi)

    def test_at_the_wanted_quality_the_words_stay(self):
        self.f["mediaInfo"]["audioCodec"] = "TrueHD"
        self.radarr.wanted_cutoff_records = []
        ((_lane, skip, _guard),) = self.plan()
        self.assertTrue(skip.endswith("(2,200): Radarr/Sonarr won't upgrade it"), skip)

    def test_a_file_that_was_not_seen_is_not_let_through(self):
        self.radarr.wanted_cutoff_records = [{"id": 3, "title": "Barbershop", "qualityProfileId": 1}]
        self.assertEqual([x[2] for x in self.plan()], ["until"])

    def test_a_skip_and_a_rest_still_count(self):
        meta = {"radarr:3:": {"next": time.time() + 9 * D, "streak": 3}}
        ((lane, skip, _g),) = self.plan(meta)
        self.assertEqual(lane, "cutoff")
        self.assertIn("resting until", skip)

    def test_an_x264_file_and_an_x265_file_alike(self):
        self.assertEqual(T.file_codec(self.f), "x265")
        self.assertEqual(self.plan(), [("cutoff", "", None)])
        self.f["mediaInfo"] = dict(self.f["mediaInfo"], videoCodec="x264")
        self.f["releaseGroup"] = "NTb"
        self.assertEqual(T.file_codec(self.f), "x264")
        self.assertEqual(self.plan(), [("cutoff", "", None)])

    def test_a_season_keeps_the_search_for_its_missing_episodes(self):
        base = {"instance": "sonarr", "app": "sonarr", "id": 7, "season": 1}
        rows = [dict(base, lane="x264", guard="until", files=[1]), dict(base, lane="cutoff", file_ids=[1], under=[1]),
                dict(base, lane="missing", missing=[{"id": 5}])]
        left, gone = T.until_gives_way(copy.deepcopy(rows), {})
        self.assertEqual(([r["lane"] for r in left], gone), (["cutoff", "missing"], {"sonarr:7:1"}))
        with mock.patch.object(T, "search_by_episode", lambda r: r.update(by_episode=True)):
            got = [lane for lane, _r, _off in T._plan_rows(copy.deepcopy(rows), {})]
        self.assertEqual(got, ["cutoff", "missing"])


SW = G.SW


class MixedSeason(G.HeldSeason):
    """an x264 episode at the until score and an x265 one in the same season: the cutoff lane's search would look for
    every episode under the wanted quality, so all of them must be files the until score held"""

    def lanes(self, under, x265=2, rich=None):
        """the season's episodes `under` are below the wanted quality; episode 2 is x265, 1 and 3 are x264"""
        self.sonarr.profiles[0]["cutoffFormatScore"] = 2200
        files = [dict(self.FILE, id=30 + i, customFormatScore=2300, customFormats=[], relativePath=f"Season 01/e{i}.mkv",
                      mediaInfo={"videoCodec": "x265" if i == x265 else "x264", "runTime": "24:00", "audioCodec": "AAC",
                                 "videoDynamicRange": "", **(rich or {}).get(i, {})},
                      releaseGroup="NTb", qualityCutoffNotMet=i in under) for i in (1, 2, 3)]
        self.show(files, missing=1, history=[r for i in (1, 2, 3) for r in (     # the search's own grabs: nobody picked them
            dict(G.grab(i, 1, f"DL{i}", 2300, "Search", app="sonarr"), episodeId=10 + i),
            G.imported(10 + i, 1, f"DL{i}", 2300, app="sonarr", episode=10 + i))])
        self.sonarr.wanted_missing_records = []
        self.sonarr._scored_file = lambda f: f
        series = {"title": "Example Show", "qualityProfileId": 1, "seriesType": "anime"}
        eps = [{"id": 10 + i, "seriesId": 1, "seasonNumber": 1, "episodeNumber": i, "episodeFileId": 30 + i, "hasFile": True,
                "monitored": True, "airDateUtc": "2020-01-01T00:00:00Z"} for i in (1, 2, 3)]
        self.sonarr.episodes = eps
        self.sonarr.wanted_cutoff_records = [dict(e, series=series) for e in eps if e["episodeNumber"] in under]
        plan = [(r["lane"], r.get("guard")) for r in self.plan(cutoff_season_search=True)]
        self.model.c["sweep"] = dict(SW)
        with redirect_stdout(io.StringIO()):
            res = T.why_not(self.model, {"sonarr": self.clients["sonarr"]}, "Example Show")
        why = [(t["lane"], t["skip"].startswith("held: ")) for t in res["titles"][0]["targets"]]
        self.assertEqual(why, [(lane, bool(g)) for lane, g in plan], res)         # Why not says the same
        return plan

    def test_every_file_under_the_quality_was_held(self):
        self.assertEqual(self.lanes((1, 3)), [("cutoff", None)])
        self.assertEqual(self.lanes((1,)), [("cutoff", None)])

    def test_a_season_with_lossless_sound_or_hdr_stays_held(self):
        for i, mi in ((1, {"audioCodec": "FLAC"}), (3, {"videoDynamicRange": "HDR"}), (2, {"audioCodec": "TrueHD Atmos"}),
                      (1, {"audioCodec": ""})):
            self.assertEqual(self.lanes((1, 3), rich={i: mi}), [("x264", "until")], (i, mi))

    def test_another_file_under_the_quality_keeps_it_held(self):
        self.assertEqual(self.lanes((1, 2)), [("x264", "until")])

    def test_a_file_that_is_not_known_keeps_it_held(self):
        rows = [dict(instance="sonarr", app="sonarr", id=7, season=1, lane="x264", guard="until", files=[1]),
                dict(instance="sonarr", app="sonarr", id=7, season=1, lane="cutoff", file_ids=[1], under=[1, None])]
        self.assertEqual(T.until_gives_way(rows, {}), (rows, set()))


for _n in [n for n in dir(G.HeldSeason) if n.startswith("test_")]:
    setattr(MixedSeason, _n, None)


class TwoADay(G._Radarr):
    def test_the_limit_of_two_a_day_holds(self):
        """three such films: the list gets no more than its two searches"""
        self.model.c["sweep"] = dict(SW, batch=5, pause=0)
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.run_cmd(T.cmd_verify)
        for p in self.radarr.profiles:                      # after the Apply, which sets the profiles' own
            p["cutoffFormatScore"] = 2200
        ids = sorted({f["movieId"] for f in self.radarr.files})[:3]
        self.radarr.wanted_cutoff_records = [
            {"id": i, "title": f"Film {i}", "qualityProfileId": 1, "movieFile": {"id": self.movie_x265(i, 2300)["id"]}} for i in ids]
        for f in self.radarr.files:
            f["mediaInfo"].update(audioCodec="AC3", videoDynamicRangeType="")
        self.assertEqual(len(ids), 3)
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, preview=None, probe=None, batch=5, pause=0, max_batches=3)
        sent = [c for c in self.radarr.commands if c.get("name") == "MoviesSearch"]
        self.assertEqual(sum(c["movieIds"][0] in ids for c in sent), 2, out)


class WhyNotSaysTheSame(W.WhyNot):
    def test_a_file_under_the_wanted_quality_is_due(self):
        self.radarr.profiles[0]["cutoffFormatScore"] = 1
        f = next(f for f in self.radarr.files if f["movieId"] == 1)
        f["customFormatScore"] = 1990
        f["mediaInfo"].update(audioCodec="AC3", videoDynamicRangeType="")
        t = self.one("Fast Five")
        self.assertIn("until score", t["verdict"])
        f["qualityCutoffNotMet"] = True
        t = self.one("Fast Five")
        self.assertEqual([(x["lane"], x["skip"]) for x in t["targets"]], [("cutoff", "")])
        self.assertFalse([x for x in t["notes"] if "until score" in x])
        f["mediaInfo"]["videoDynamicRangeType"] = "HDR10"             # Why not says the same as the search's own list
        t = self.one("Fast Five")
        why = ("its file scores 1,990, at or above its profile's until score (1). It is under the quality its profile wants, but "
               "a better quality could replace its HDR")
        self.assertEqual([(x["lane"], x["skip"]) for x in t["targets"]], [("x264", "held: " + why)])
        self.assertEqual([x for x in t["notes"] if "until score" in x], ["held: " + why])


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
        res["search"]["rows"] = [{"lane": "x264", "skip": "held: its file scores 2,300, at or above its profile's until score "
                                  "(2,200). It is under the quality its profile wants, but a better quality could replace its "
                                  "lossless sound (TrueHD)"}]
        words = " ".join(S.title_state(res, {})["words"])
        self.assertIn("a better quality could replace its lossless sound (TrueHD)", words)
        self.assertNotIn("still looks", words)


del _Results                                                  # a base only: not a test class of this module

if __name__ == "__main__":
    unittest.main()
