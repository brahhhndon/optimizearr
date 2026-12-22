"""1.1.3 (U1-03, A2): Replace file… searches for exactly the episodes it deleted, never only their season (Sonarr's season
search skips episodes that aren't monitored), or deletes nothing when it can't be sure they are searched for; and its confirm page says
when nothing will look for the title after that one search (not monitored, or the arr stops monitoring it once the
file is gone) instead of promising it on Wanted. Offline.
Run: PYTHONPATH=tests python3 -m unittest test_replace_one_episode"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_title_commands as P2  # noqa: E402

FILE = {"id": 7, "seriesId": 12, "seasonNumber": 25, "relativePath": "Season 25/Show.S25E21.mkv", "path": "/t/x.mkv"}
EP = {"id": 70, "seriesId": 12, "episodeFileId": 7, "seasonNumber": 25, "episodeNumber": 21,
      "monitored": True}
EP2 = dict(EP, id=71, episodeNumber=22)
EPISODE = ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [70]})
BOTH = ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [70, 71]})
SEASON = ("POST", "/command", {"name": "SeasonSearch", "seriesId": 12, "seasonNumber": 25})


class Act(SC.Act):
    def tv(self, eps, series=True, mm=None, season=None):
        return P2.client("sonarr", records={
            "/episode?seriesId=12&seasonNumber=25": season,
            "/episodefile/7": FILE, "/episode?episodeFileId=7": eps,
            "/series/12": {"id": 12, "title": "Show", "path": "/t", "monitored": series, "seasons": []},
            "/config/mediamanagement": dict({"recycleBin": "/bin", "autoUnmonitorPreviouslyDownloadedEpisodes": False},
                                            **(mm or {}))})

    def press(self, tv, **kw):
        return self.run_act({"tv": (tv, "sonarr", "4.0")}, do="delete-file", instance="tv", file=7, after="search", **kw)

    def test_one_episode_is_searched_alone(self):
        tv = self.tv([EP])
        self.press(tv)
        self.assertEqual(P2.writes(tv), [("DELETE", "/episodefile/7", None), EPISODE])
        order = [x[:2] for x in tv.sent]              # asked before the delete: afterwards no episode names the file
        self.assertLess(order.index(("GET", "/episode?episodeFileId=7")), order.index(("DELETE", "/episodefile/7")))

    UNKNOWN = (None, [], {"error": "x"},                                      # not answered plainly
               [dict(EP, seriesId=13)], [dict(EP, episodeFileId=8)],          # another series' or file's episode
               [EP, dict(EP, id=71, episodeFileId=0)])                        # an arr that ignores episodeFileId

    def test_a_double_episode_is_searched_by_both_ids_monitored_or_not(self):
        on = {"autoUnmonitorPreviouslyDownloadedEpisodes": True}
        off = dict(EP, monitored=False), dict(EP2, monitored=False)
        for eps, series, mm in (([EP, EP2], True, None), (list(off), True, None), ([EP, off[1]], True, None),
                                ([EP, EP2], False, None), ([EP2, EP], True, on)):
            for kw in ({}, {"blocklist": False}):
                tv = self.tv(eps, series, mm)
                res = self.press(tv, **kw)
                self.assertEqual(P2.writes(tv), [("DELETE", "/episodefile/7", None), BOTH], (eps, series, mm))
                self.assertIn("a new copy of S25E21 and S25E22", res["message"])
            order = [x[:2] for x in tv.sent]
            self.assertLess(order.index(("GET", "/episode?episodeFileId=7")),
                            order.index(("DELETE", "/episodefile/7")))

    def test_episodes_not_known_searches_the_season_only_when_it_cant_skip_one(self):
        for eps in self.UNKNOWN:
            tv = self.tv(eps, season=[EP, EP2])
            res = self.press(tv)
            self.assertEqual(P2.writes(tv), [("DELETE", "/episodefile/7", None), SEASON], eps)
            self.assertIn("in all of season 25", res["message"])

    def test_episodes_not_known_deletes_nothing_when_the_season_search_could_skip_one(self):
        on = {"autoUnmonitorPreviouslyDownloadedEpisodes": True}
        whole = [EP, EP2]
        for eps in self.UNKNOWN:
            for series, mm, season in ((True, None, [EP, dict(EP2, monitored=False)]), (False, None, whole),
                                       (True, on, whole), (True, {"autoUnmonitorPreviouslyDownloadedEpisodes": None},
                                                           whole), (True, None, None), (True, None, []),
                                       (True, None, [EP, "x"]), (True, None, {"error": "x"})):
                tv = self.tv(eps, series, mm, season)
                with self.assertRaises(T.Abort) as cm:
                    self.press(tv)
                self.assertIn("Sonarr didn't say which episodes this file holds", str(cm.exception))
                self.assertIn("Nothing was deleted", str(cm.exception))
                self.assertEqual(P2.writes(tv), [], (eps, series, mm, season))
                self.assertIn("didn't say", self.press(tv, preview=True)["preview"]["refused"])

    def test_more_episodes_than_the_cap(self):
        many = [dict(EP, id=100 + i, episodeNumber=i) for i in range(1, T.FILE_SEARCH_MAX + 2)]
        tv = self.tv(many[:-1])
        self.press(tv)
        self.assertEqual(P2.writes(tv)[1][2]["episodeIds"], [e["id"] for e in many[:-1]])
        tv = self.tv(many)                                         # all monitored: the season search can't skip one
        self.press(tv)
        self.assertEqual(P2.writes(tv), [("DELETE", "/episodefile/7", None), SEASON])
        tv = self.tv(many[:-1] + [dict(many[-1], monitored=False)])
        with self.assertRaises(T.Abort) as cm:
            self.press(tv)
        self.assertIn("this file holds 11 episodes".capitalize(), str(cm.exception))
        self.assertEqual(P2.writes(tv), [])

    def test_the_preview_names_what_is_searched(self):
        for eps, season, want in (([EP], None, ("episodes", ["S25E21"])), ([EP2, EP], None, ("episodes",
                                  ["S25E21", "S25E22"])), (None, [EP], ("season", []))):
            tv = self.tv(eps, season=season)
            pv = self.press(tv, preview=True)["preview"]
            self.assertEqual((pv["search"], pv["episodes"]), want)
            self.assertIsNone(pv["refused"])
            self.assertEqual(P2.writes(tv), [])

    def test_the_preview_says_whether_anything_looks_for_it_afterwards(self):
        on = {"autoUnmonitorPreviouslyDownloadedEpisodes": True}
        for eps, series, mm, want in (([EP], True, None, None), ([dict(EP, monitored=False)], True, None, "episode"),
                                      ([EP], False, None, "series"), ([EP], True, on, "setting"), (None, True, None, None),
                                      ([EP, EP2], True, None, None), ([EP, dict(EP2, monitored=False)], True, None, "some"),
                                      ([dict(EP, monitored=False), dict(EP2, monitored=False)], True, None, "episode")):
            tv = self.tv(eps, series, mm)
            pv = self.press(tv, preview=True)["preview"]
            self.assertEqual((pv["unmonitored"], pv["one_episode"]), (want, bool(eps) and len(eps) == 1), (eps, series, mm))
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


class Gate(unittest.TestCase):
    """Client._file_search_write: only the one bound search, only after that file's own delete, once"""
    BODY = {"name": "EpisodeSearch", "episodeIds": [70, 71]}

    def cli(self, app="sonarr", body=None, file_id=7, delete=True):
        c = P2.client(app)
        c.file_search = {"file": file_id, "body": body or self.BODY}
        c.delete_file = "/episodefile/7"
        if delete:
            c.delete("/episodefile/7")
        return c

    def refused(self, c, body, path="/command"):
        n = len(P2.writes(c))
        with self.assertRaises(T.Abort, msg=body):
            c.post(path, body)
        self.assertEqual(len(P2.writes(c)), n)

    def test_the_bound_search_once(self):
        c = self.cli()
        c.post("/command", dict(self.BODY))
        self.refused(c, dict(self.BODY))

    def test_never_before_the_delete_nor_after_another_files(self):
        self.refused(self.cli(delete=False), self.BODY)
        self.refused(self.cli(file_id=8), self.BODY)

    def test_a_failed_delete_lets_nothing_through(self):
        c = self.cli(delete=False)
        with mock.patch.object(c, "_send", side_effect=RuntimeError("HTTP 500")), self.assertRaises(RuntimeError):
            c.delete("/episodefile/7")
        self.refused(c, self.BODY)

    def test_never_another_body(self):
        for bad in ({"name": "EpisodeSearch", "episodeIds": [70, 72]}, {"name": "EpisodeSearch", "episodeIds": [71, 70]},
                    dict(self.BODY, seriesId=12), {"name": "EpisodeSearch", "episodeIds": [70, 71, 72]}):
            self.refused(self.cli(), bad)
        for ids in ([70, 70], [70, "71"], [70, True], [70, -1], [70, 0], [70, 2 ** 31], list(range(1, 12))):
            body = {"name": "EpisodeSearch", "episodeIds": ids}
            self.refused(self.cli(body=body), body)                # not even when it was bound
        self.refused(self.cli(), self.BODY, path="/release")

    def test_not_bound_stays_one_id(self):
        c = P2.client("sonarr")
        c.delete_file = "/episodefile/7"
        c.delete("/episodefile/7")
        self.refused(c, self.BODY)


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

    def test_several_episodes_are_named_and_a_season_is_said(self):
        two = {"search": "episodes", "episodes": ["S25E21", "S25E22"], "season": 25}
        for f in (self.F, dict(self.F, do="replace-corrupt")):
            flat = S.confirm_flat(S.act_confirm_text(f, dict(two, unmonitored="episode")))
            self.assertIn("searches for a new copy of the 2 episodes in it: S25E21 and S25E22.", flat)
            self.assertIn("These episodes aren't monitored.", flat)
            self.assertIn("nothing looks for them again and they aren't on Wanted", flat)
            flat = S.confirm_flat(S.act_confirm_text(f, dict(two, unmonitored="some")))
            self.assertIn("Not every episode in this file is monitored.", flat)
            flat = S.confirm_flat(S.act_confirm_text(f, {"search": "season", "episodes": [], "season": 25}))
            self.assertIn("searches all of season 25 for a new copy.", flat)


if __name__ == "__main__":
    unittest.main()
