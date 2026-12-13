"""Broken imports: an episode is "cut short" only when it is short against its series and its own season (a show
whose episodes all run shorter than the series says isn't flagged one by one); To fix groups the rows by the kind
of problem, each kind with its own advice."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


def ep(i, season, mins, size=400_000_000):
    return {"id": i, "seasonNumber": season, "size": size, "relativePath": f"Show - S{season:02d}E{i:02d}.mkv",
            "quality": {"quality": {"resolution": 720}},
            "mediaInfo": {"runTime": f"{mins}:00", "audioCodec": "AAC", "audioChannels": 2}}


class SeasonRuntime(unittest.TestCase):
    def test_a_season_of_short_episodes_is_not_cut_short(self):
        show = {"id": 1, "runtime": 22}
        pairs = [(show, ep(i, 7, 7)) for i in range(1, 7)] + [(show, ep(10 + i, 8, 22)) for i in range(4)] + \
            [(show, ep(20, 8, 6))]
        self.assertEqual(T.season_runtimes(pairs)[(1, 7)], 7)
        seasons = T.season_files(pairs)
        self.assertEqual(T.file_problems(pairs[0][1], 22, "sonarr", *T.season_typical(seasons[(1, 7)], pairs[0][1])),
                         [])
        # one short episode in a season of full-length ones still is
        self.assertIn("cut short", T.file_problems(pairs[-1][1], 22, "sonarr",
                                                   *T.season_typical(seasons[(1, 8)], pairs[-1][1]))[0])
        # too few files to know the season: the series' runtime alone, as before
        self.assertIn("cut short", T.file_problems(ep(1, 9, 7), 22, "sonarr", None)[0])


    def test_the_file_itself_is_not_its_season(self):
        # three files, two cut short: each is judged against the other two, so the median of all three (short)
        # doesn't hide them
        show = {"id": 1, "runtime": 22}
        pairs = [(show, ep(1, 1, 22)), (show, ep(2, 1, 5)), (show, ep(3, 1, 6))]
        self.assertEqual(T.season_runtimes(pairs)[(1, 1)], 6)            # the old median: both looked typical
        seasons = T.season_files(pairs)
        self.assertEqual(T.season_typical(seasons[(1, 1)], pairs[1][1])[0], 14)       # 22 and 6, not itself
        for _it, f in pairs[1:]:
            self.assertIn("cut short", T.file_problems(f, 22, "sonarr", *T.season_typical(seasons[(1, 1)], f))[0])
        self.assertEqual(T.file_problems(pairs[0][1], 22, "sonarr", *T.season_typical(seasons[(1, 1)], pairs[0][1])),
                         [])
        # one other episode is too few to know the season
        self.assertEqual(T.season_typical(seasons[(1, 1)][:2], pairs[0][1]), (None, None))


def hevc_ep(i, mb, res="1920x1080"):
    return {"id": i, "seasonNumber": 1, "size": mb * 1_000_000, "relativePath": f"Anime - S01E{i:02d}.mkv",
            "quality": {"quality": {"resolution": 1080}},
            "mediaInfo": {"runTime": "24:00", "audioCodec": "AAC", "audioChannels": 2, "videoCodec": "x265",
                          "resolution": res}}


class SmallBitrate(unittest.TestCase):
    def judge(self, pairs):
        seasons = T.season_files(pairs)
        return {f["id"]: T.file_problems(f, 24, "sonarr", *T.season_typical(seasons[(1, 1)], f)) for _i, f in pairs}

    def test_a_compact_hevc_season_flags_none_and_the_odd_one_out_is_flagged(self):
        show = {"id": 1, "runtime": 24}
        season = [(show, hevc_ep(i, 150)) for i in range(1, 9)]
        self.assertEqual([p for p in self.judge(season).values() if p], [])
        # 120 MB / 24 min is 0.67 Mbit/s, under the 1080p floor: a whole season like it is still fine
        small = [(show, hevc_ep(i, 120)) for i in range(1, 9)]
        self.assertEqual([p for p in self.judge(small).values() if p], [])
        got = self.judge(season + [(show, hevc_ep(20, 30))])
        self.assertEqual([k for k, v in got.items() if v], [20])
        self.assertIn("small for 1080p, maybe too small: play a minute of it", got[20][0])

    def test_measured_resolution_and_the_hevc_movie_floor(self):
        mi = {"runTime": "2:00:00", "audioCodec": "EAC3", "audioChannels": 6, "resolution": "1280x720"}
        f = {"id": 1, "size": 500e6, "quality": {"quality": {"resolution": 1080}}, "mediaInfo": dict(mi)}  # 0.56
        # labelled 1080p but measured 720p: the 1080p floor doesn't apply (the label is its own problem)
        self.assertFalse(any("Mbit/s" in p for p in T.file_problems(f, 120, "radarr")))
        hd = dict(f, mediaInfo=dict(mi, resolution="1920x800"))
        self.assertTrue(any("Mbit/s" in p for p in T.file_problems(hd, 120, "radarr")))       # x264: under 0.8
        hevc = dict(f, mediaInfo=dict(mi, resolution="1920x800", videoCodec="x265"))
        self.assertEqual(T.file_problems(hevc, 120, "radarr"), [])                          # HEVC movie: 0.5


class Groups(unittest.TestCase):
    def test_each_kind_has_its_own_advice(self):
        short = S.import_problem_fix(["runs 7 min, expected about 22 (cut short, or a sample)"])
        thin = S.import_problem_fix(["0.30 Mbit/s overall: small for 1080p, maybe too small: play a minute of it"])
        self.assertNotEqual(short, thin)
        self.assertIn("play it to the end", short)
        self.assertIn("blocky", thin)
        self.assertEqual(S.import_problem_fix(["something new"]), S.IMPORT_FIX_DEFAULT)


if __name__ == "__main__":
    unittest.main()
