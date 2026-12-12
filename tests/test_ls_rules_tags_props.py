"""Leaving Soon, build 5 rules: tag_schedules, keep_latest_episodes, favorites_users, the fixed properties (rating,
genres, labels, resolution, codec, playlists, collections), the rule name on rows, and the per-requester notice.
Offline."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import ls_fakes as F  # noqa: E402
import test_ls_more_rules as M  # noqa: E402

NOW, DAY = F.NOW, F.DAY


class Rules(M.Judge):
    def test_tag_schedule_adds_a_title_and_names_the_rule(self):
        it = F.movie(1, "Alpha", 101, tags=[5])
        extra = {"tag_names": {5: "7d"}}
        lib = {"watched_more_than_days": None, "never_played_added_more_than_days": None, "tag_schedules": {"7d": 7}}
        plex = {"tmdb:101": M.plex_row("11", last=NOW - 30 * DAY)}
        ok, why, _ = self.judge("radarr", it, lib, extra, plex=plex)
        self.assertTrue(ok, why)
        self.assertIn("tag schedule", why)
        self.assertEqual(extra["_rule"]["tmdb:101"], "tag_schedules: 7d")
        # exclusions still win: played within exclude_played_within_days
        ok, why, _ = self.judge("radarr", it, dict(lib, exclude_played_within_days=60), {"tag_names": {5: "7d"}},
                                plex=plex)
        self.assertFalse(ok)
        # an untagged title: no rule matches
        self.assertFalse(self.judge("radarr", F.movie(2, "Bravo", 102), lib, {"tag_names": {5: "7d"}},
                                    plex={"tmdb:102": M.plex_row("12", last=NOW - 30 * DAY)})[0])
        self.assertEqual(T.ls_tag_schedule({"tags": [5, 6]}, {"tag_schedules": {"7d": 7, "30d": 30}},
                                           {"tag_names": {5: "30d", 6: "7d"}}), ("7d", 7.0))

    def test_rule_name_for_the_play_rules(self):
        it = F.movie(1, "Alpha", 101)
        extra = {}
        self.assertTrue(self.judge("radarr", it, extra=extra)[0])
        self.assertEqual(extra["_rule"]["tmdb:101"], "watched_more_than_days")

    def test_keep_latest_seasons(self):
        sh = F.series(1, "Show One", 501, {1: (10, True), 2: (10, True), 3: (4, True)})
        self.assertEqual(T.ls_latest_seasons(sh, 3), {3})
        self.assertEqual(T.ls_latest_seasons(sh, 5), {2, 3})
        self.assertEqual(T.ls_latest_seasons(sh, None), set())
        data = {s: {"added": NOW - 800 * DAY} for s in (1, 2, 3)}
        extra = {"season_data": lambda it, p: data}
        lib = {"watched_more_than_days": None, "never_played_added_more_than_days": 400, "per_season": True,
               "keep_latest_episodes": 5}
        plex = {"tvdb:501": M.plex_row("21")}
        ok, why, _ = self.judge("sonarr", sh, lib, extra, plex=plex)
        self.assertTrue(ok, why)
        self.assertEqual(extra["_seasons"]["tvdb:501"], [1])
        self.assertIn("newest 5 episode", why)

    def test_properties(self):
        it = dict(F.movie(1, "Alpha", 101), ratings={"tmdb": {"value": 5.5, "votes": 10}, "imdb": {"value": 7.5,
                                                                                                    "votes": 9}},
                  genres=["Drama", "Comedy"],
                  movieFile={"quality": {"quality": {"resolution": 1080}}, "mediaInfo": {"videoCodec": "x264"}})
        j = lambda lib, extra=None: self.judge("radarr", it, lib, extra)          # noqa: E731
        self.assertTrue(j({"rating_below": 6})[0])
        self.assertIn("not below", j({"rating_below": 5})[1])
        self.assertTrue(j({"rating_above": 7, "rating_source": "imdb"})[0])
        self.assertIn("no metacritic rating", j({"rating_below": 50, "rating_source": "metacritic"})[1])
        self.assertTrue(j({"genres_in": ["drama"]})[0])
        self.assertIn("genres_not_in", j({"genres_not_in": ["Comedy"]})[1])
        self.assertTrue(j({"resolution_in": ["1080p"], "video_codec_in": ["h264"]})[0])
        self.assertIn("resolution_in", j({"resolution_in": ["2160p"]})[1])
        self.assertIn("video_codec_in", j({"video_codec_in": ["hevc"]})[1])
        self.assertIn("not read", j({"labels_in": ["old"]})[1])                   # fail closed
        self.assertTrue(j({"labels_in": ["old"]}, {"labels": {"old": {"11"}}})[0])
        self.assertIn("labels_not_in", j({"labels_not_in": ["old"]}, {"labels": {"old": {"11"}}})[1])
        self.assertIn("in a playlist", j({"skip_in_playlists": True}, {"playlists": {"11"}})[1])
        self.assertTrue(j({"skip_in_playlists": True}, {"playlists": set()})[0])
        self.assertIn("Kids", j({"skip_in_collections": True}, {"collections": {"11": "Kids"}})[1])
        nf = dict(it)
        nf.pop("movieFile")
        self.assertIn("not known", self.judge("radarr", nf, {"resolution_in": ["1080p"]})[1])

    def test_sonarr_files_read_once(self):
        sh = dict(F.series(1, "Show One", 501, {1: (2, True)}), ratings={"value": 8, "votes": 3})
        calls = []

        def files(it):
            calls.append(it["id"])
            return [{"quality": {"quality": {"resolution": 720}}, "mediaInfo": {"videoCodec": "HEVC"}}]
        plex = {"tvdb:501": M.plex_row("21", last=NOW - 800 * DAY)}
        ok, why, _ = self.judge("sonarr", sh, {"resolution_in": ["720p"], "rating_above": 7},
                                {"episode_files": files}, plex=plex)
        self.assertTrue(ok, why)
        self.assertEqual(T.ls_codec("HEVC"), "hevc")


class Favorites(unittest.TestCase):
    def test_only_listed_users(self):
        class MS:
            def users(self):
                return [{"Id": "u1", "Name": "Ann"}, {"Id": "u2", "Name": "Bo"}]

            def user_items(self, uid, **kw):
                return [{"Id": "m1" if uid == "u1" else "m2", "Type": "Movie", "UserData": {"IsFavorite": True}}]
        sec = {"type": "movie", "key": "lib"}
        self.assertEqual(T.ms_favorites(MS(), sec), {"m1", "m2"})
        self.assertEqual(T.ms_favorites(MS(), sec, ["ann"]), {"m1"})


class Plex(unittest.TestCase):
    def test_labels_playlists_collections(self):
        class PC:
            def get(self, path, **kw):
                if path.endswith("/label"):
                    return {"Directory": [{"title": "Old", "key": "9"}, {"title": "New", "key": "8"}]}
                if path == "/playlists":
                    return {"Metadata": [{"ratingKey": "70"}, {"ratingKey": "71", "smart": "1"}]}
                return {"Metadata": [{"title": "Leaving Soon", "ratingKey": "50"}, {"title": "Kids", "ratingKey": "51"}]}

            def paged(self, path, **kw):
                return {"/library/sections/1/all": [{"ratingKey": "11"}], "/playlists/70/items":
                        [{"ratingKey": "300", "grandparentRatingKey": "21"}, {"ratingKey": "12"}],
                        "/library/collections/51/children": [{"ratingKey": "13"}],
                        "/library/collections/50/children": [{"ratingKey": "14"}]}.get(path, [])
        sec = {"key": "1", "type": "movie", "title": "Movies"}
        self.assertEqual(T.ls_plex_labels(PC(), sec, ["old", "gone"]), {"old": {"11"}, "gone": set()})
        self.assertEqual(T.ls_plex_playlists(PC()), {"21", "12"})
        self.assertEqual(T.ls_plex_other_collections(PC(), sec, True, "Leaving Soon"), {"13": "Kids"})
        self.assertEqual(T.ls_plex_other_collections(PC(), sec, ["other"], "Leaving Soon"), {})


class Conf(M.ConfErrors):
    def test_new_keys(self):
        self.assertEqual(self.errs({"tag_schedules": {"7d": 7}, "rating_below": 6, "rating_source": "imdb",
                                    "genres_in": ["Drama"], "labels_not_in": ["keep"], "resolution_in": ["1080p"],
                                    "video_codec_in": ["x264"], "skip_in_playlists": True,
                                    "skip_in_collections": ["Kids"]}), "")
        self.assertEqual(self.errs({"per_season": True, "keep_latest_episodes": 10}, app="sonarr"), "")
        for lib, want in (({"tag_schedules": {"7d": 0}}, "tag_schedules"), ({"rating_source": "x"}, "rating_source"),
                          ({"resolution_in": ["4k"]}, "resolution_in"), ({"video_codec_in": ["foo"]}, "video_codec_in"),
                          ({"keep_latest_episodes": 3}, "keep_latest_episodes"),
                          ({"favorites_users": ["ann"]}, "needs skip_favorites"),
                          ({"skip_in_collections": "yes"}, "skip_in_collections")):
            self.assertIn(want, self.errs(lib), lib)
        # tag_schedules alone is a rule
        c = {"instances": {"radarr": {"app": "radarr"}}, "plex": {"url": "http://p"},
             "leaving_soon": {"enabled": True, "libraries": {"radarr": {"section": "Movies",
                                                                         "tag_schedules": {"7d": 7}}}}}
        self.assertNotIn("needs a rule", " ".join(T.leaving_soon_conf_errors(c)))
        # playlists, labels (tags) and other collections are read from Jellyfin and Emby too
        c["leaving_soon"]["libraries"]["radarr"].update(server="jellyfin", skip_in_playlists=True,
                                                        labels_in=["kids"], skip_in_collections=True)
        self.assertEqual(T.ls_feature_conf_errors(c), [])


class Requester(unittest.TestCase):
    def test_lines_per_configured_requester(self):
        conf = {"collection": "Leaving Soon"}
        items = {"tmdb:101": F.movie(1, "Alpha", 101), "tmdb:102": F.movie(2, "Bravo", 102)}
        seerr = {("movie", 101): {"last": 0, "by": {"ann", "ann@example.org"}},
                 ("movie", 102): {"last": 0, "by": {"bo"}}}
        report = {"radarr": {"added": [{"key": "tmdb:101", "title": "Alpha", "deadline": NOW + 14 * DAY}],
                             "due": [{"key": "tmdb:102", "title": "Bravo", "deadline": NOW + DAY}]}}
        comps = {"radarr": {"items": items, "app": "radarr"}}
        lines = T.ls_requester_lines(["Ann", "Bo", "Cy"], conf, report, comps, seerr)
        self.assertEqual(len(lines), 2)
        h = dict(lines)
        self.assertIn("Alpha", h[T._ls_user_hash("ann")])
        self.assertIn("Bravo", h[T._ls_user_hash("bo")])
        self.assertNotIn("ann", " ".join(h.values()).lower().replace("alpha", ""))   # no names in the text

    def test_target_routing(self):
        h = T._ls_user_hash("Ann")
        t = {"type": "ntfy", "requester": "ann"}
        self.assertTrue(S.target_takes(t, f"leaving soon: for {h}"))
        self.assertFalse(S.target_takes(t, "leaving soon: new"))
        self.assertFalse(S.target_takes(t, "verify failed"))
        self.assertFalse(S.target_takes({"type": "ntfy"}, f"leaving soon: for {h}"))
        self.assertFalse(S.target_takes({"type": "ntfy", "only": ["leaving soon"]}, f"leaving soon: for {h}"))
        self.assertTrue(S.target_takes({"type": "ntfy", "only": ["leaving soon"]}, "leaving soon: new"))
        self.assertTrue(S.target_takes({"type": "ntfy"}, "verify failed"))


class Page(unittest.TestCase):
    def test_rule_column_and_summary(self):
        rep = {"mode": "apply", "libraries": [{"instance": "radarr", "section": "Movies",
                                               "in": [{"title": "Alpha", "rule": "tag_schedules: <7d>", "reason": "r",
                                                       "entered": NOW, "deadline": NOW + DAY, "id": 1}]}]}
        lr = S.clean_ls_report(rep)
        self.assertEqual(lr["libraries"][0]["in"][0]["rule"], "tag_schedules: <7d>")
        html = S.render_leaving_soon({"enabled": True, "last_run": lr, "collection": "Leaving Soon",
                                      "rules": {"radarr": {"tag_schedules": {"7d": 7}, "genres_in": ["Drama"]}}})
        self.assertIn("tag_schedules: &lt;7d&gt;", html.replace("<wbr>", ""))
        self.assertIn("Rules per library", html)
        self.assertIn(S.LS_RULE_WORDS["genres_in"], html)


if __name__ == "__main__":
    unittest.main()
