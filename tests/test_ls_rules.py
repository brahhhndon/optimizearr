"""Leaving Soon's extra library rules (read-only, optional): disk_tiers, keep_tags, skip_favorites
(Jellyfin/Emby), skip_requested_days / skip_requesters (Seerr), per_season. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from unittest import mock  # noqa: F401  (unittest.mock below)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import ls_fakes as F  # noqa: E402

NOW, DAY = F.NOW, F.DAY
LIB = {"watched_more_than_days": 365, "never_played_added_more_than_days": 400}


def plex_row(rk, last=None, added=None):
    return {"rk": rk, "last": last, "played": bool(last), "added": added or NOW - 900 * DAY}


class Judge(F.LsBase):
    def judge(self, app, it, plex, lib=None, extra=None, seerr=None):
        return T.ls_judge(self.model(), app, app, it, {1: "1080p"}, dict(lib or LIB), plex, {}, seerr, NOW, 400,
                          extra)


def iso_at(days):
    return F.iso(NOW - days * DAY)


def came(kind, days, item, reason=None, **kw):
    """one row of the arr's history"""
    return dict({"eventType": kind, "date": iso_at(days), "data": {"reason": reason} if reason else {}}, **item, **kw)


class FileCame(Judge):
    """"never played, added N days ago" and the tag schedules count from the first file, not from the day the title
    was added: it can wait for years. An upgrade doesn't start the days again"""
    PLEX = {"tmdb:101": plex_row("11"), "tvdb:501": plex_row("51")}

    def ask(self, app, it, lib=None):
        cli = F.FakeClient(self.radarr if app == "radarr" else self.sonarr, app)
        extra = {"file_came": T.ls_file_came(cli, app), "tag_names": {1: "kids"}}
        return self.judge(app, it, self.PLEX, lib=lib, extra=extra)

    def test_movie(self):
        it = dict(F.movie(1, "Alpha", 101), added=iso_at(900), movieFile={"id": 5, "dateAdded": iso_at(1)})
        self.radarr.history = [came("grabbed", 1, {"movieId": 1}), came("downloadFolderImported", 1, {"movieId": 1})]
        for lib in ({"never_played_added_more_than_days": 400}, {"tag_schedules": {"kids": 30}}):
            res = self.ask("radarr", dict(it, tags=[1]), lib)
            self.assertFalse(res[0], res)
            self.assertIn("its file came 1 d ago", res[1])
        # an upgrade yesterday of a copy that came 800 days ago
        self.radarr.history = [came("downloadFolderImported", 800, {"movieId": 1}),
                               came("movieFileDeleted", 1, {"movieId": 1}, "Upgrade"),
                               came("downloadFolderImported", 1, {"movieId": 1})]
        res = self.ask("radarr", it)
        self.assertTrue(res[0], res)
        self.assertIn("added 800 d ago", res[1])
        # deleted by hand and downloaded again: it was gone in between
        self.radarr.history[1]["data"]["reason"] = "Manual"
        self.assertFalse(self.ask("radarr", it)[0])

    def test_min_age_days_and_an_unread_history(self):
        it = dict(F.movie(1, "Alpha", 101), movieFile={"id": 5, "dateAdded": iso_at(40)})
        plex = {"tmdb:101": plex_row("11", last=NOW - 800 * DAY)}
        cli = F.FakeClient(self.radarr, "radarr")
        lib = {"watched_more_than_days": 365, "min_age_days": 60}
        self.radarr.history = [came("downloadFolderImported", 40, {"movieId": 1})]
        res = self.judge("radarr", it, plex, lib=lib, extra={"file_came": T.ls_file_came(cli, "radarr")})
        self.assertEqual(res[:2], (False, "its file came 40 d ago (min_age_days 60)"))

        def down(*a):
            raise RuntimeError("HTTP 500")
        cli._send = down
        res = self.judge("radarr", it, plex, lib=lib, extra={"file_came": T.ls_file_came(cli, "radarr")})
        self.assertFalse(res[0])
        self.assertIn("could not be read", res[1])

    def test_series_each_episode_on_its_own(self):
        it = F.series(1, "Show One", 501, {1: (2, True)})
        self.sonarr.files = [{"id": 70, "seriesId": 1, "seasonNumber": 1, "dateAdded": iso_at(700)},
                             {"id": 71, "seriesId": 1, "seasonNumber": 1, "dateAdded": iso_at(2)}]
        self.sonarr.episodes = [{"id": 900 + k, "seriesId": 1, "seasonNumber": 1, "episodeFileId": 70 + k}
                                for k in (0, 1)]
        up = [came("downloadFolderImported", 650, {"seriesId": 1}, episodeId=901),
              came("episodeFileDeleted", 2, {"seriesId": 1}, "Upgrade", episodeId=901),
              came("downloadFolderImported", 2, {"seriesId": 1}, episodeId=901)]
        self.sonarr.history = up
        self.assertIn("added 650 d ago", self.ask("sonarr", it)[1])
        self.sonarr.history = up[2:]                              # a new episode came two days ago
        self.assertFalse(self.ask("sonarr", it)[0])


class NewSeason(Judge):
    """watched long ago, then something new came: 30 days out, counted from the season's first episode, so a weekly
    show isn't kept for good"""
    PLEX = {"tvdb:501": plex_row("51", last=NOW - 800 * DAY), "tmdb:101": plex_row("11", last=NOW - 800 * DAY)}
    WATCHED = {"watched_more_than_days": 365}

    def show(self, weeks, first=700):
        """season 1 long ago; season 2 with an episode a week, the last one today. weeks: how long ago it began"""
        self.sonarr.files = [{"id": 70, "seriesId": 1, "seasonNumber": 1, "dateAdded": iso_at(first)}] + [
            {"id": 80 + w, "seriesId": 1, "seasonNumber": 2, "dateAdded": iso_at(7 * w)} for w in range(weeks + 1)]
        self.sonarr.episodes = [{"id": 900 + f["id"], "seriesId": 1, "seasonNumber": f["seasonNumber"],
                                 "episodeFileId": f["id"]} for f in self.sonarr.files]
        self.sonarr.history = [{"seriesId": 1, "episodeId": 900 + f["id"], "eventType": "downloadFolderImported",
                                "date": f["dateAdded"], "data": {}} for f in self.sonarr.files]
        return F.series(1, "Show One", 501, {1: (1, True), 2: (weeks + 1, True)})

    def ask(self, app, it, data=None):
        cli = F.FakeClient(self.radarr if app == "radarr" else self.sonarr, app)
        extra = {"file_came": T.ls_file_came(cli, app)}
        if data:
            extra.update(season_data=lambda it, p: data, _seasons={}, _last={})
        return self.judge(app, it, self.PLEX, lib=self.WATCHED, extra=extra), extra

    def test_a_new_season_keeps_a_show_watched_long_ago(self):
        (ok, why, _), _ = self.ask("sonarr", self.show(1))
        self.assertFalse(ok)
        self.assertIn("a new season came 7 d ago (stays out for 30 d)", why)

    def test_a_weekly_show_is_not_kept_for_good(self):
        (ok, why, _), _ = self.ask("sonarr", self.show(5))            # began 35 days ago, an episode came today
        self.assertTrue(ok, why)

    def test_an_upgraded_season_is_not_a_new_one(self):
        it = self.show(0)
        self.sonarr.history = [came("downloadFolderImported", 600, {"seriesId": 1}, episodeId=980),
                               came("episodeFileDeleted", 0, {"seriesId": 1}, "Upgrade", episodeId=980),
                               came("downloadFolderImported", 0, {"seriesId": 1}, episodeId=980)]
        self.assertTrue(self.ask("sonarr", it)[0][0])
        self.sonarr.history[1]["data"]["reason"] = "Manual"           # it was gone, and came back today
        self.assertFalse(self.ask("sonarr", it)[0][0])

    def test_an_unread_history_keeps_it(self):
        it = self.show(1)
        real = self.sonarr.handle

        def handle(method, path, body):
            if path.startswith("/history"):
                raise RuntimeError("GET: HTTP 500")
            return real(method, path, body)
        self.sonarr.handle = handle
        (ok, why, _), _ = self.ask("sonarr", it)
        self.assertFalse(ok)
        self.assertIn("could not be read", why)

    def test_a_movie_whose_file_came_again(self):
        it = dict(F.movie(1, "Alpha", 101), movieFile={"id": 5, "dateAdded": iso_at(3)})
        self.radarr.history = [came("downloadFolderImported", 3, {"movieId": 1})]
        self.assertIn("its file came 3 d ago", self.ask("radarr", it)[0][1])
        it["movieFile"]["dateAdded"] = iso_at(31)
        self.radarr.history = [came("downloadFolderImported", 31, {"movieId": 1})]
        self.assertTrue(self.ask("radarr", it)[0][0])

    def test_per_season_each_season_has_its_own_days(self):
        old = {"added": NOW - 700 * DAY, "last": NOW - 800 * DAY, "played": True}
        data = {1: old, 2: dict(old, added=NOW)}                      # season 2 watched elsewhere before it came back
        (ok, why, _), extra = self.ask("sonarr", self.show(1), data)
        self.assertTrue(ok, why)
        self.assertEqual(extra["_seasons"]["tvdb:501"], [1])
        (ok, why, _), extra = self.ask("sonarr", self.show(5), data)
        self.assertEqual(extra["_seasons"]["tvdb:501"], [1, 2])


    def test_per_season_an_unread_history_start_keeps_the_series(self):
        def since():
            raise RuntimeError("Tautulli: HTTP 500")
        cli = F.FakeClient(self.sonarr, "sonarr")
        extra = {"file_came": T.ls_file_came(cli, "sonarr"), "history_since": since, "_seasons": {}, "_last": {},
                 "season_data": lambda it, p: {1: {"added": NOW - 700 * DAY}, 2: {"added": NOW - 700 * DAY}}}
        ok, why, _ = self.judge("sonarr", self.show(1), self.PLEX, extra=extra)
        self.assertFalse(ok)
        self.assertIn("could not be read (Tautulli: HTTP 500)", why)


class DiskTiers(Judge):
    TIERS = [[5, 15], [10, 30], [20, 60]]

    def test_the_tightest_tier_that_applies(self):
        lib = dict(LIB, disk_tiers=self.TIERS)
        for pct, want in ((3, 15), (7, 30), (15, 60), (25, 365), (None, 365)):
            notes = []
            self.assertEqual(T.ls_disk_tier_lib(lib, pct, notes)["watched_more_than_days"], want, pct)
        notes = []
        T.ls_disk_tier_lib(lib, 7, notes)
        self.assertIn("7% free is below 10%", notes[0])
        # never longer than the library's own rule
        self.assertEqual(T.ls_disk_tier_lib(dict(lib, watched_more_than_days=10), 3, [])["watched_more_than_days"], 10)

    def test_free_space_from_the_arr(self):
        self.radarr.roots = [{"path": "/data/movies"}]
        self.radarr.disks = [{"path": "/", "totalSpace": 100, "freeSpace": 90},
                             {"path": "/data", "totalSpace": 1000, "freeSpace": 70}]
        cli = F.FakeClient(self.radarr, "radarr")
        self.assertEqual(T.ls_free_pct(cli), 7.0)                               # the longest matching disk
        lib, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", None, None, {},
                                        dict(LIB, disk_tiers=self.TIERS), NOW, items=[])
        self.assertEqual(lib["watched_more_than_days"], 30)
        self.assertEqual(extra["free_pct"], 7.0)
        # a title played 100 d ago now matches; it didn't under the 365-day rule
        it = F.movie(1, "Alpha", 101)
        plex = {"tmdb:101": plex_row("11", last=NOW - 100 * DAY)}
        self.assertFalse(self.judge("radarr", it, plex)[0])
        self.assertTrue(self.judge("radarr", it, plex, lib=lib, extra=extra)[0])
        self.radarr.disks = []
        lib, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", None, None, {},
                                        dict(LIB, disk_tiers=self.TIERS), NOW, items=[])
        self.assertEqual(lib["watched_more_than_days"], 365)
        self.assertIn("free space unknown", extra["notes"][0])


class TierStays(F.LsBase):
    """1.3.0 (F13-6): a title in by a disk tier, while free space moves around that tier's line"""

    def setUp(self):
        super().setUp()
        lib = self.cfg["leaving_soon"]["libraries"]["radarr"]
        lib["disk_tiers"] = [[10, 30]]
        self.write_cfg()
        self.plex.items["11"]["lastViewedAt"] = NOW - 100 * DAY             # Alpha matches only below 10 % free
        self.entries["radarr"] = {}
        self.save_state()

    def sync(self, free):
        self.radarr.disks = [] if free is None else [{"path": "/movies", "totalSpace": 1000, "freeSpace": free * 10}]
        rc, _res, out = self.run_cmd(T.cmd_leaving_soon, apply=True, show=0, undo=None, title=None)
        self.assertEqual(rc, 0, out)
        self.out = out
        return self.state()["instances"]["radarr"]["entries"].get("tmdb:101") or {}

    def test_it_stays_with_its_date_until_free_space_is_clearly_over_the_line(self):
        e = self.sync(9.9)
        self.assertEqual((e["status"], e["tier"], e.get("tier_wait")), ("in", [10.0, 30.0], None))
        date = e["deadline"]
        for free in (10.1, None, 11.9):
            e = self.sync(free)
            self.assertEqual((e["status"], e["deadline"], e.get("tier_wait")), ("in", date, True), free)
            self.assertIn("1 title matched, in whole or for some seasons, only while the disk was fuller", self.out)
            self.assertIn("11", self.plex.members("Leaving Soon", "1"))
        e = self.sync(9.9)
        self.assertEqual((e["deadline"], "tier_wait" in e), (date, False))
        self.assertEqual(self.sync(12)["status"], "removed")
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))

    def test_nothing_of_it_is_unmonitored_or_deleted_meanwhile(self):
        self.sync(9.9)
        for free, offered in ((10.1, ["tmdb:102"]), (None, ["tmdb:102"]), (9.9, ["tmdb:101", "tmdb:102"])):
            self.sync(free)
            st = self.state()
            for k in ("tmdb:101", "tmdb:102"):
                st["instances"]["radarr"]["entries"][k].update(entered=NOW - 20 * DAY, deadline=NOW - 6 * DAY)
            F.I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
            rows, notes = T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", {"items": self.radarr.items})
            self.assertEqual((sorted(r["key"] for r in rows), notes), (offered, []), free)
            _rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", preview=True)
            self.assertEqual(sorted(r["key"] for r in res["preview"]["rows"]), offered, free)
            if len(offered) == 1:
                self.assertIn("only by the disk tier it entered under", res["preview"]["refused"][0]["why"])

    def test_a_play_still_takes_it_out(self):
        self.sync(9.9)
        self.plex.items["11"]["lastViewedAt"] = int(F.time.time()) + 5
        self.assertEqual(self.sync(10.1)["status"], "removed")

    def test_which_tier_an_entry_is_judged_by(self):
        lib = {"disk_tiers": [[5, 15], [10, 30]]}
        for e, pct, want in (({"tier": [10, 30]}, 9, (10, 30)), ({"tier": [10, 30]}, 11.9, (10, 30)), ({"tier": [10, 30]}, 12, None),
                             ({"tier": [10, 30]}, None, (10, 30)), ({"tier": [20, 60]}, 9, None), ({"tier": None}, None, None),
                             ({}, None, (5, 15)), ({}, 11, None)):
            self.assertEqual(T.ls_entry_tier(lib, e, pct), want, (e, pct))

    def test_of_a_show_kept_by_season_only_the_seasons_of_the_tier_wait(self):
        lib, e = {"disk_tiers": [[10, 30]], "watched_more_than_days": 365}, {"tier": [10, 30], "seasons": [1, 2]}
        judge = lambda it, rules, ex: (rules["watched_more_than_days"] == 30, "r", 1)                       # noqa: E731
        row = lambda k, it, r, sk, ex: {"key": k, "seasons": [1, 2], "last": 5}                             # noqa: E731
        got = T.ls_tier_stays(judge, lib, {"tvdb:1": (e, {}, {"seasons": [1], "last": 9})}, {"free_pct": 10.5}, {}, row)
        self.assertEqual(got, {"tvdb:1": {"key": "tvdb:1", "seasons": [1, 2], "last": 9, "wait": [2]}})
        self.assertEqual(T.ls_tier_stays(judge, lib, {"tvdb:1": (e, {}, {"seasons": [1, 2], "last": 9})}, {"free_pct": 10.5}, {}, row), {})


class KeepTags(Judge):
    def test_default_keep_and_custom_tags(self):
        self.radarr.tags = [{"id": 1, "label": "Keep"}, {"id": 2, "label": "kids"}, {"id": 3, "label": "forever"}]
        cli = F.FakeClient(self.radarr, "radarr")
        plex = {"tmdb:101": plex_row("11", last=NOW - 800 * DAY)}
        for lib, tags, ok in (({}, [1], False), ({}, [2], True), ({"keep_tags": ["forever"]}, [3], False),
                              ({"keep_tags": ["forever"]}, [1], True), ({"keep_tags": []}, [1], True)):
            it = F.movie(1, "Alpha", 101, tags=tags)
            lib2, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", None, None, {}, dict(LIB, **lib),
                                             NOW, items=[it])
            res = self.judge("radarr", it, plex, lib=lib2, extra=extra)
            self.assertEqual(res[0], ok, (lib, tags, res))
            if not ok:
                self.assertIn("tagged", res[1])

    def test_a_tag_without_a_name_keeps_the_title(self):
        cli = F.FakeClient(self.radarr, "radarr")
        plex = {"tmdb:101": plex_row("11", last=NOW - 800 * DAY)}
        it = F.movie(1, "Alpha", 101, tags=[2, 5])
        for tags in ([], [{"id": 2, "label": "kids"}], [{"id": 2, "label": "kids"}, {"id": 5}], {"message": "x"}):
            self.radarr.tags = tags
            lib, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", None, None, {}, dict(LIB), NOW, items=[it])
            ok, why, _ = self.judge("radarr", it, plex, lib=lib, extra=extra)
            self.assertFalse(ok, tags)
            self.assertIn("a keep tag can't be ruled out", why)
        lib, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", None, None, {}, dict(LIB, keep_tags=[]),
                                        NOW, items=[it])
        self.assertTrue(self.judge("radarr", it, plex, lib=lib, extra=extra)[0])       # keep tags turned off

    def test_tags_are_read_only_when_a_title_has_tags(self):
        cli = F.FakeClient(self.radarr, "radarr")
        T.ls_compute_extra(self.model(), "radarr", cli, "radarr", None, None, {}, dict(LIB), NOW,
                           items=[F.movie(1, "Alpha", 101)])
        self.assertNotIn(("GET", "/tag"), self.radarr.calls)


class FakeMs(T.MediaServerClient):
    def __init__(self, favs):
        self.favs = favs

    def users(self):
        return [{"Id": "u1"}, {"Id": "u2"}]

    def user_items(self, uid, **q):
        return self.favs.get(uid, [])


class Favorites(Judge):
    def test_jellyfin_emby_favorites(self):
        ms = FakeMs({"u1": [{"Id": "m1", "Type": "Movie", "UserData": {"IsFavorite": True}}],
                     "u2": [{"Id": "e9", "Type": "Episode", "SeriesId": "s5", "UserData": {"IsFavorite": True}},
                            {"Id": "m2", "Type": "Movie", "UserData": {"IsFavorite": False}}]})
        self.assertEqual(T.ms_favorites(ms, {"type": "movie", "key": "lib"}), {"m1", "e9"})
        self.assertEqual(T.ms_favorites(ms, {"type": "show", "key": "lib"}), {"m1", "s5"})
        cli = F.FakeClient(self.radarr, "radarr")
        lib, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", ms, {"type": "movie", "key": "lib"}, {},
                                        dict(LIB, skip_favorites=True), NOW, items=[])
        self.assertEqual(extra["favorites"], {"m1", "e9"})
        it = F.movie(1, "Alpha", 101)
        self.assertEqual(self.judge("radarr", it, {"tmdb:101": plex_row("m1", last=NOW - 800 * DAY)},
                                    extra=extra)[1], "a user's favorite")
        self.assertTrue(self.judge("radarr", it, {"tmdb:101": plex_row("m3", last=NOW - 800 * DAY)}, extra=extra)[0])

    def test_plex_gets_a_note(self):
        cli = F.FakeClient(self.radarr, "radarr")
        _, extra = T.ls_compute_extra(self.model(), "radarr", cli, "radarr", object(), None, {},
                                      dict(LIB, skip_favorites=True), NOW, items=[])
        self.assertNotIn("favorites", extra)
        self.assertIn("Jellyfin/Emby favorites only", extra["notes"][0])


class SeerrRules(Judge):
    def test_aliases_and_the_judge(self):
        lib = T.ls_lib_aliases(dict(LIB, skip_requested_days=30, skip_requesters=["Kid"]))
        self.assertEqual(lib["not_requested_within_days"], 30)
        self.assertIn("Kid", lib["keep_requested_by"])
        # the existing names win when both are set
        self.assertEqual(T.ls_lib_aliases({"skip_requested_days": 30, "not_requested_within_days": 9})
                         ["not_requested_within_days"], 9)
        it = F.movie(1, "Alpha", 101)
        plex = {"tmdb:101": plex_row("11", last=NOW - 800 * DAY)}
        seerr = {"movie": {101: {"last": NOW - 10 * DAY, "by": {"kid"}}}}
        with unittest.mock.patch.object(T, "_ls_seerr", lambda s, app, it: (s or {}).get("movie", {}).get(
                it.get("tmdbId"))):
            self.assertIn("requested by someone whose requests stay", self.judge("radarr", it, plex, lib=lib, seerr=seerr)[1])
            lib2 = T.ls_lib_aliases(dict(LIB, skip_requested_days=30))
            self.assertIn("requested in Seerr 10 d ago", self.judge("radarr", it, plex, lib=lib2, seerr=seerr)[1])
            self.assertTrue(self.judge("radarr", it, plex, lib=dict(LIB), seerr=seerr)[0])


class ConfErrors(unittest.TestCase):
    def errs(self, lib=None, **top):
        c = {"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}},
             "leaving_soon": {"enabled": True, "libraries": {"radarr": lib or {}}}}
        c.update(top)
        return " ".join(T.ls_feature_conf_errors(c))

    def test_shapes(self):
        self.assertEqual(self.errs({"disk_tiers": [[5, 15], [10, 30]], "keep_tags": ["keep"], "skip_favorites": True}),
                         "")
        self.assertIn("disk_tiers", self.errs({"disk_tiers": [[150, 15]]}))
        self.assertIn("disk_tiers", self.errs({"disk_tiers": [5, 15]}))
        self.assertIn("keep_tags", self.errs({"keep_tags": "keep"}))
        self.assertIn("skip_favorites", self.errs({"skip_favorites": "yes"}))
        self.assertIn("per_season is for a Sonarr", self.errs({"per_season": True}))
        self.assertIn("no seerr block", self.errs({"skip_requesters": ["x"]}))
        self.assertIn("skip_requested_days", self.errs({"skip_requested_days": -1}))
        self.assertIn("unknown leaving_soon.delete", " ".join(T.ls_feature_conf_errors(
            {"leaving_soon": {"delete": {"enabeld": True}}})))
        self.assertIn("unknown detect_deletions", self.errs(detect_deletions={"every": 1}))
        self.assertIn("max_per_run", self.errs(detect_deletions={"max_per_run": 0}))
        self.assertEqual(self.errs(detect_deletions={"max_per_run": 5}), "")


class PerSeason(Judge):
    def show(self, s1_mon=True):
        return F.series(1, "Show One", 501, {0: (1, True), 1: (2, s1_mon), 2: (1, True)})

    def extra(self, data):
        return {"season_data": lambda it, p: data, "_seasons": {}, "_last": {}}

    def test_each_season_on_its_own(self):
        data = {0: {"added": NOW - 900 * DAY}, 1: {"added": NOW - 900 * DAY, "last": NOW - 800 * DAY, "played": True},
                2: {"added": NOW - 900 * DAY, "last": NOW - 10 * DAY, "played": True}}
        ex = self.extra(data)
        plex = {"tvdb:501": plex_row("51", last=NOW - 10 * DAY)}              # the show-level play is replaced
        ok, why, _ = self.judge("sonarr", self.show(), plex, extra=ex)
        self.assertTrue(ok, why)
        self.assertEqual(ex["_seasons"]["tvdb:501"], [1])                     # never season 0, not the played S2
        self.assertIn("S1 last played", why)
        # an unmonitored matching season: not offered (unless the delete asks, ignore_monitored)
        ex = self.extra(data)
        self.assertEqual(self.judge("sonarr", self.show(False), plex, extra=ex)[1], "not monitored")
        ex = dict(self.extra(data), ignore_monitored=True)
        self.assertTrue(self.judge("sonarr", self.show(False), plex, extra=ex)[0])
        # a never-played season added long ago matches by never_played_added_more_than_days
        ex = self.extra({1: {"added": NOW - 500 * DAY}, 2: {"added": NOW - 10 * DAY}})
        ok, why, _ = self.judge("sonarr", self.show(), {"tvdb:501": plex_row("51")}, extra=ex)
        self.assertTrue(ok, why)
        self.assertEqual(ex["_seasons"]["tvdb:501"], [1])

    def test_season_data_from_sonarr_and_plex(self):
        class Pc:
            def get(self, path, **q):
                assert path == "/library/metadata/51/children", path
                return {"Metadata": [{"index": 1, "lastViewedAt": NOW - 800 * DAY},
                                     {"index": 2, "viewedLeafCount": 0}]}
        d = T.ls_season_data(F.FakeClient(self.sonarr, "sonarr"), Pc(), self.sonarr.items[0], {"rk": "51"})
        self.assertEqual(d[1]["last"], NOW - 800 * DAY)
        self.assertTrue(d[1]["played"])
        self.assertFalse(d[2]["played"])
        self.assertTrue(d[1]["added"] and d[2]["added"])

    def season_pc(self, answer):
        return type("Pc", (), {"get": lambda self, path, **q: answer})()

    def judged(self, answer, lib=None, **extra):
        """Show One (seasons 1 and 2 with files) judged by season, Plex answering `answer` for its seasons"""
        cli, pc = F.FakeClient(self.sonarr, "sonarr"), self.season_pc(answer)
        ex = dict({"season_data": lambda it, p: T.ls_season_data(cli, pc, it, p), "_seasons": {}, "_last": {}}, **extra)
        return self.judge("sonarr", self.sonarr.items[0], {"tvdb:501": plex_row("51", last=NOW - 10 * DAY)}, lib=lib,
                          extra=ex) + (ex["_seasons"],)

    def test_a_season_plex_does_not_list_is_unknown_never_unplayed(self):
        self.sonarr.files = [dict(f, dateAdded=iso_at(700)) for f in self.sonarr.files]
        # Plex numbers them by year: someone watched "season 2011" ten days ago, which is Sonarr's season 1
        for answer, words in (
                ({"size": 2, "Metadata": [{"index": 2011, "lastViewedAt": NOW - 10 * DAY}, {"index": 2}]},
                 "Plex doesn't list season 1"),
                ({"size": 0}, "Plex doesn't list season 1"),
                ({"Metadata": [{"index": 1, "leafCount": 1}, {"index": 2, "leafCount": 1}]},
                 "Plex lists 1 of the 2 episodes in season 1")):
            ok, why, _, seasons = self.judged(answer)
            self.assertFalse(ok, answer)
            self.assertEqual(why, words + ", so its plays aren't known")
            self.assertEqual(seasons, {})
        # listed and never played: they still go in; Plex may list more episodes (a file holding two)
        ok, why, _, seasons = self.judged({"Metadata": [{"index": 1, "leafCount": 3}, {"index": 2, "leafCount": 1}]})
        self.assertTrue(ok, why)
        self.assertEqual(seasons, {"tvdb:501": [1, 2]})

    def test_an_answer_without_a_list_stops_the_run(self):
        for answer in ({}, {"size": 2}):
            with self.assertRaises(RuntimeError):
                self.judged(answer)

    def test_a_season_played_with_no_date_says_so(self):
        ok, why, _, _ = self.judged({"Metadata": [{"index": 1, "viewedLeafCount": 2}, {"index": 2, "viewCount": 1}]})
        self.assertFalse(ok)
        self.assertEqual(why, "no season matches: S1 played, date unknown; S2 played, date unknown")

    def test_a_young_history_says_why_no_season_matches(self):
        ok, why, _, _ = self.judged({"Metadata": [{"index": 1}, {"index": 2}]},
                                    history_since=lambda: (NOW - 10 * DAY, "Tautulli's watch history starts"))
        self.assertFalse(ok)
        self.assertIn("Tautulli's watch history starts", why)

    def test_unmonitor_only_those_seasons(self):
        cli = F.FakeClient(self.sonarr, "sonarr")
        cli.safe_actions = False
        cur = {1: self.sonarr.items[0]}
        T.execute_unmonitor_seasons(cli, cur, [{"id": 1, "title": "Show One", "seasons": [1]}], lambda *a: None)
        s = self.sonarr.items[0]
        self.assertTrue(s["monitored"])
        self.assertEqual({x["seasonNumber"]: x["monitored"] for x in s["seasons"]}, {1: False, 2: True})
        self.assertEqual([c for c in self.sonarr.calls if c[0] == "PUT"], [("PUT", "/series/1")])

    def test_unmonitor_seasons_reads_the_episodes_back(self):
        for cascade, ok in ((True, True), (False, False)):
            self.sonarr.episodes = [{"id": 1, "seriesId": 1, "seasonNumber": 1, "monitored": True},
                                    {"id": 2, "seriesId": 1, "seasonNumber": 2, "monitored": True}]
            self.sonarr.cascade = cascade
            self.sonarr.items[0]["seasons"][0]["monitored"] = True
            cli = F.FakeClient(self.sonarr, "sonarr")
            cli.safe_actions = False
            cur = {1: self.sonarr.items[0]}
            run = lambda: T.execute_unmonitor_seasons(  # noqa: E731
                cli, cur, [{"id": 1, "title": "Show One", "seasons": [1]}], lambda *a: None)
            if ok:
                run()
                self.assertEqual([e["monitored"] for e in self.sonarr.episodes], [False, True])
            else:
                with self.assertRaises(T.Abort):
                    run()

    def test_seasons_never_widen(self):
        e = {"seasons": [1]}
        T.ls_stay_seasons(e, {"seasons": [1, 2]})
        self.assertEqual(e["seasons"], [1])
        self.assertEqual(T.ls_unmonitor_now({"id": 1, "seasons": [1, 2]}, {1: {"seasons": [2]}}),
                         {"id": 1, "seasons": [2]})
        self.assertIsNone(T.ls_unmonitor_now({"id": 1, "seasons": [1]}, {1: {"seasons": [2]}}))


class HistoryStart(Judge):
    """never played needs a history older than the rule; without Tautulli that is the oldest play the server has"""
    SEC = {"key": "1", "type": "movie", "title": "Movies"}

    def why(self, oldest, title="Alpha"):
        plex = {"tmdb:101": plex_row("11"), "tmdb:102": plex_row("12", last=oldest and NOW - oldest * DAY)}
        since = lambda: T.ls_oldest_play(object(), self.SEC, plex, NOW)  # noqa: E731
        return self.judge("radarr", F.movie(1, title, 101), plex, extra={"history_since": since})

    def test_plex_alone(self):
        ok, why, _ = self.why(100)
        self.assertFalse(ok)
        self.assertIn("the oldest play Plex has in this library is from", why)
        self.assertIn("no play in this library yet", self.why(None)[1])
        self.assertTrue(self.why(500)[0])

    def test_every_library_gets_one(self):
        for c in ({}, {"tautulli": {"url": "http://t"}}):
            m = type("M", (), {"c": dict({"leaving_soon": {}}, **c)})()
            with mock.patch.object(T, "watch_history_since", return_value=NOW - 9 * DAY):
                ex = T.ls_compute_extra(m, "radarr", None, "radarr", object(), self.SEC, {},
                                        dict(LIB, keep_tags=[]), NOW)[1]
                at, who = ex["history_since"]()
            self.assertEqual((at, "Tautulli" in who), (NOW - 9 * DAY, True) if c else (NOW, False))

    def test_started_with_no_date_is_not_never_played(self):
        self.assertTrue(T.plex_was_played({"viewOffset": 5}))
        self.assertTrue(T.plex_was_played({"viewedLeafCount": 1}))
        self.assertFalse(T.plex_was_played({"viewCount": 0, "leafCount": 9}))


class Example(unittest.TestCase):
    def test_the_example_config_is_valid(self):
        import json, tempfile
        import service as S
        root = os.path.dirname(HERE)
        with open(os.path.join(root, "config", "examples", "leaving-soon-delete.json")) as fh:
            ex = json.load(fh)
        with open(os.path.join(root, "config", "instances.example.json")) as fh:
            base = json.load(fh)
        base["leaving_soon"], base["detect_deletions"] = ex["leaving_soon"], ex["detect_deletions"]
        base["plex"] = {"url": "http://plex.invalid", "sections": ["Movies", "TV Shows"]}
        base["seerr"] = {"url": "http://seerr.invalid", "api_key_env": "SEERR_API_KEY"}
        self.assertEqual(T.ls_feature_conf_errors(base), [])
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(base, fh)
        self.addCleanup(os.unlink, fh.name)
        m = T.Model(config_path=fh.name, need_overlay=False)
        conf = T.leaving_soon_conf(m)
        self.assertFalse(conf["delete"]["enabled"])
        self.assertEqual(conf["delete"]["max_per_batch"], 10)
        self.assertEqual(conf["libraries"]["radarr"]["not_requested_within_days"], 60)
        self.assertEqual(T.detect_deletions_conf(m)["max_per_run"], 20)
        self.assertEqual(ex["service"]["jobs"]["detect-deletions"], S.DEFAULTS["jobs"]["detect-deletions"])


class FreeSpaceDisk(unittest.TestCase):
    """1.1.8: a real Sonarr left the library's mount out of /diskspace, and "/" was the container's own small disk"""
    OWN = {"path": "/", "freeSpace": 1_000_000_000, "totalSpace": 40_000_000_000}

    def free(self, root, disks):
        return T.ls_free_space(mock.Mock(get=lambda p: [root] if p == "/rootfolder" else disks))

    def test_the_containers_own_disk_is_not_the_librarys(self):
        self.assertIsNone(self.free({"path": "/data/tv", "freeSpace": 9_000_000_000_000}, [self.OWN]))
        self.assertIsNone(self.free({"path": "/data/tv"}, [self.OWN]))         # no word on its own free space

    def test_a_library_on_the_systems_disk_still_counts(self):
        self.assertEqual(self.free({"path": "/srv/tv", "freeSpace": 1_000_000_000}, [self.OWN]), (1_000_000_000, 40_000_000_000))
        data = {"path": "/data", "freeSpace": 5, "totalSpace": 100}
        self.assertEqual(self.free({"path": "/data/tv", "freeSpace": 5}, [self.OWN, data]), (5, 100))


if __name__ == "__main__":
    unittest.main()
