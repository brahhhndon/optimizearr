"""1.1.3 (U1-03): Replace file… searches for the one episode it deleted, not its whole season, and its confirm page says
when nothing will look for the title after that one search (not monitored, or the arr stops monitoring it once the
file is gone) instead of promising it on Wanted. Offline.
Run: PYTHONPATH=tests python3 -m unittest test_replace_one_episode"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_title_commands as P2  # noqa: E402

FILE = {"id": 7, "seriesId": 12, "seasonNumber": 25, "relativePath": "Season 25/Show.S25E21.mkv", "path": "/t/x.mkv"}
EP = {"id": 70, "seriesId": 12, "episodeFileId": 7, "seasonNumber": 25, "monitored": True}
EPISODE = ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [70]})
SEASON = ("POST", "/command", {"name": "SeasonSearch", "seriesId": 12, "seasonNumber": 25})


class Act(SC.Act):
    def tv(self, eps, series=True, mm=None):
        return P2.client("sonarr", records={
            "/episodefile/7": FILE, "/episode?episodeFileId=7": eps,
            "/series/12": {"id": 12, "title": "Show", "path": "/t", "monitored": series, "seasons": []},
            "/config/mediamanagement": dict({"recycleBin": "/bin"}, **(mm or {}))})

    def press(self, tv, **kw):
        return self.run_act({"tv": (tv, "sonarr", "4.0")}, do="delete-file", instance="tv", file=7, after="search", **kw)

    def test_one_episode_is_searched_alone(self):
        tv = self.tv([EP])
        self.press(tv)
        self.assertEqual(P2.writes(tv), [("DELETE", "/episodefile/7", None), EPISODE])
        order = [x[:2] for x in tv.sent]              # asked before the delete: afterwards no episode names the file
        self.assertLess(order.index(("GET", "/episode?episodeFileId=7")), order.index(("DELETE", "/episodefile/7")))

    def test_anything_else_searches_the_season_as_before(self):
        for eps in ([EP, dict(EP, id=71)],            # a file of two episodes
                    None, [], {"error": "x"},         # not answered plainly
                    [dict(EP, seriesId=13)], [dict(EP, episodeFileId=8)],     # another series' or file's episode
                    [EP, dict(EP, id=71, episodeFileId=0)]):                  # an arr that ignores episodeFileId
            tv = self.tv(eps)
            self.press(tv)
            self.assertEqual(P2.writes(tv), [("DELETE", "/episodefile/7", None), SEASON], eps)

    def test_the_preview_says_whether_anything_looks_for_it_afterwards(self):
        on = {"autoUnmonitorPreviouslyDownloadedEpisodes": True}
        for eps, series, mm, want in (([EP], True, None, None), ([dict(EP, monitored=False)], True, None, "episode"),
                                      ([EP], False, None, "series"), ([EP], True, on, "setting"), (None, True, None, None)):
            tv = self.tv(eps, series, mm)
            pv = self.press(tv, preview=True)["preview"]
            self.assertEqual((pv["unmonitored"], pv["one_episode"]), (want, bool(eps)), (eps, series, mm))
            self.assertEqual(P2.writes(tv), [])

    def test_a_movie(self):
        for mon, mm, want in ((True, {}, None), (False, {}, "movie"),
                              (True, {"autoUnmonitorPreviouslyDownloadedMovies": True}, "setting")):
            c = P2.client("radarr", records={
                "/moviefile/7": {"id": 7, "movieId": 12, "relativePath": "M.mkv", "path": "/m/M.mkv"},
                "/movie/12": {"id": 12, "title": "M", "path": "/m", "monitored": mon},
                "/config/mediamanagement": dict({"recycleBin": "/bin"}, **mm)})
            pv = self.run_act({"kr": (c, "radarr", "5.0")}, do="delete-file", file=7, after="search",
                              preview=True)["preview"]
            self.assertEqual((pv["unmonitored"], pv["one_episode"]), (want, False))


class Words(unittest.TestCase):
    F = {"do": "delete-file", "instance": "tv", "item": "12", "title": "Show", "file": "7", "after": "search",
         "path": "/t/Show.S25E21.mkv"}

    def test_monitored_stays_on_wanted(self):
        for pv in (None, {"unmonitored": None}, {"unmonitored": "something new"}):
            h = str(S.act_confirm_text(self.F, pv))
            self.assertIn("it stays missing (it shows on Wanted) until a copy turns up", h)

    def test_not_monitored_never_promises_wanted(self):
        for k, words in (("episode", "This episode isn't monitored."), ("series", "This series isn't monitored."),
                         ("movie", "This movie isn't monitored."), ("setting", "stops monitoring a title when its file")):
            h = str(S.act_confirm_text(self.F, {"unmonitored": k, "one_episode": True}))
            self.assertIn(words, h)
            self.assertIn("nothing looks for it again and it isn't on Wanted", h)
            self.assertNotIn("it shows on Wanted", h)
            self.assertIn("Interactive Search instead", h)
            self.assertIn("searches for a new copy of this one episode.", S.confirm_flat(
                S.act_confirm_text(self.F, {"unmonitored": k, "one_episode": True})))


if __name__ == "__main__":
    unittest.main()
