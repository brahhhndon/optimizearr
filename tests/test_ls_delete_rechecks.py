"""Leaving Soon: the re-checks inside ls_delete_one, after the confirm and right before the
DELETE (record changed, seasons, played since, monitored again, last play unreadable), ls_last_played_now's
Jellyfin/Emby read, and ls_compute_extra filling the property rules from Plex (and refusing them on Jellyfin/Emby)
plus ls_prop_refusal's fail-closed answers. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import ls_fakes as F  # noqa: E402

DAY, NOW = F.DAY, F.NOW


class RecheckBeforeSend(F.LsBase):
    """each refusal fires inside ls_delete_one: the candidate pass let the title through, then something changed
    before the send. Nothing is deleted and the run says why."""

    def run_with(self, before=None, **kw):
        real = T.ls_delete_one

        def hook(model, conf, r, clients, comps, *a):
            if before:
                before(r, clients, comps)
            return real(model, conf, r, clients, comps, *a)
        with mock.patch.object(T, "ls_delete_one", hook):
            return self.ls_delete("radarr:tmdb:101", understood=True, **kw)

    def refused(self, rc, msg, want):
        self.assertEqual(rc, 2, msg)
        self.assertIn(want, msg)
        self.assertNotIn("Deleted 1", msg)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_the_arrs_record_changed(self):
        def change(r, clients, comps):
            self.radarr.items[0]["tmdbId"] = 999
        rc, msg, _ = self.run_with(change)
        self.refused(rc, msg, "Alpha: Radarr/Sonarr's record changed; not deleted")

    def test_last_play_cannot_be_read_again(self):
        with mock.patch.object(T, "ls_last_played_now", side_effect=RuntimeError("Plex down")):
            rc, msg, _ = self.run_with()
        self.refused(rc, msg, "Alpha: its last play could not be read again (Plex down); not deleted")

    def test_the_last_read_asks_for_the_item_as_listed_now(self):
        self.entry("radarr", "tmdb:101", 1, "999")                  # it entered under an id that is gone since
        self.save_state()
        self.plex.collections["890"]["members"] = ["11", "12", "13", "14"]       # the collection holds the item as listed now
        with mock.patch.object(T, "ls_last_played_now", return_value=None) as read:
            rc, msg, _ = self.run_with()
        self.assertEqual(rc, 0, msg)
        self.assertEqual(read.call_args[0][4], "11")

    def test_played_since_it_entered_read_again(self):
        with mock.patch.object(T, "ls_last_played_now", return_value=NOW - DAY):
            rc, msg, _ = self.run_with()
        self.refused(rc, msg, "played since it entered Leaving Soon (read again just now); not deleted")

    TAUT = {"url": "http://tautulli.invalid", "api_key_env": "TAUTULLI_API_KEY"}

    def tautulli(self, rows, n="sonarr"):
        """Tautulli holds these plays; Plex's own last play of the show stays unknown (only other people watched it)"""
        self.cfg["tautulli"] = dict(self.TAUT)
        self.cfg["leaving_soon"]["libraries"][n] = {
            "section": "TV Shows" if n == "sonarr" else "Movies", "never_played_added_more_than_days": 365}
        self.write_cfg()
        self.plex.show(51, "Show One", 501)
        old = {"media_type": "movie", "title": "Old", "year": 1950, "date": NOW - 3000 * DAY, "watched_status": 1}

        def read(conf, days, now_ts, extra=None):
            hit = [r for r in rows + [old] if all(str(r.get(k)) == str(v) for k, v in (extra or {}).items()
                                                  if k.endswith("rating_key"))]
            yield sorted(hit, key=lambda r: r["date"], reverse=(extra or {}).get("order_dir") != "asc")
        p = mock.patch.object(T, "_tautulli_rows", read)
        p.start()
        self.addCleanup(p.stop)
        self.watch = T.tautulli_watch_stats(self.TAUT, 400, NOW)

    def play(self, days, title="Show One"):
        return {"media_type": "episode", "grandparent_title": title, "grandparent_rating_key": 51, "rating_key": 5101,
                "parent_media_index": 1, "media_index": 1, "date": NOW - days * DAY, "stopped": NOW - days * DAY,
                "watched_status": 1}

    def movie_play(self, **kw):
        return dict({"media_type": "movie", "title": "Alpha", "year": 2001, "rating_key": 11, "date": NOW - 3600 * 2,
                     "stopped": NOW - 3600, "watched_status": 0, "percent_complete": 40}, **kw)

    def test_a_play_stopped_halfway_an_hour_ago_keeps_it(self):
        # by someone Plex's own date doesn't show, and after the plays were cached
        for kw in ({}, {"watched_status": 0.5}, {"stopped": None}, {"date": None, "stopped": None}):
            self.tautulli([self.movie_play(**kw)] if kw.get("date", 1) else [], "radarr")
            self.cfg["leaving_soon"]["libraries"]["radarr"] = {"section": "Movies", "watched_more_than_days": 365}
            self.write_cfg()
            self.watch = {T._watch_key("movie", "Alpha", 2001): {"last": NOW - 800 * DAY, "plays": 1}}
            if not kw.get("date", 1):                                # a row with no date at all counts as now
                with mock.patch.object(T, "_tautulli_rows", lambda *a: iter([[self.movie_play(**kw)]])):  # noqa: B023
                    rc, msg, _ = self.run_with()
            else:
                rc, msg, _ = self.run_with()
            self.refused(rc, msg, "played since it entered Leaving Soon (read again just now)")

    def test_an_empty_first_page_that_says_there_are_plays_refuses(self):
        self.cfg["tautulli"] = dict(self.TAUT)
        self.write_cfg()

        def answer(url, timeout=None):
            q = T.urllib.parse.parse_qs(url.partition("?")[2])
            d = {"recordsFiltered": 3, "data": []} if "rating_key" in q else {"recordsFiltered": 0, "data": []}
            return F.io.BytesIO(F.json.dumps({"response": {"result": "success", "data": d}}).encode())
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "0123456789abcdef"}), \
                mock.patch.object(T._SIDE_OPENER, "open", answer):
            rc, msg, _ = self.run_with()
        self.refused(rc, msg, "its last play could not be read again (Tautulli: its history stopped at 0 of 3 plays)")

    def test_the_delete_reads_the_plays_past_the_cache(self):
        seen = []
        real = T._ls_recheck
        with mock.patch.object(T, "_ls_recheck", lambda *a: seen.append(a[-1]) or real(*a)):
            self.ls_delete("radarr:tmdb:101", preview=True)
            self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(seen, [False, True])
        self.cfg["tautulli"] = dict(self.TAUT)
        self.write_cfg()
        m, reads = self.model(), []
        with mock.patch.object(T, "tautulli_watch_stats", lambda *a: reads.append(1) or {"k": {"last": len(reads)}}):
            for fresh, n in ((False, 1), (False, 1), (True, 2), (False, 2)):
                w = T._leaving_soon_inputs(m, T.leaving_soon_conf(m), ["radarr"], NOW, fresh)[0]
                self.assertEqual(w["k"]["last"], n)

    def test_playing_now_keeps_it(self):
        self.plex.sessions = [{"ratingKey": "12", "type": "movie"}]              # another movie
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(len(res["preview"]["rows"]), 1)
        self.plex.sessions.append({"ratingKey": "11", "type": "movie", "viewOffset": 5000})
        rc, msg, _ = self.run_with()
        self.refused(rc, msg, "played since it entered Leaving Soon (read again just now)")
        real = self.plex.handle
        self.plex.handle = lambda m, p, q, t: (500, {}) if p == "/status/sessions" else real(m, p, q, t)
        rc, msg, _ = self.run_with()
        self.refused(rc, msg, "its last play could not be read again")

    def test_a_show_the_arr_names_differently_was_still_played(self):
        # Sonarr's "Show One (US)", Plex's and Tautulli's "Show One": three plays by others a month ago
        self.sonarr.items[0]["title"] = "Show One (US)"
        self.tautulli([self.play(d) for d in (30, 31, 32)])
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        self.assertEqual(res["preview"]["rows"], [])
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), msg)
        # nobody played it: it goes
        self.tautulli([])
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(len(self.deletes(self.sonarr)), 1, msg)

    def test_a_play_under_another_name_never_counts_as_watched(self):
        # Tautulli keeps an old play by the show's Plex item: a rebuilt library may have given that id to another title
        self.sonarr.items[0]["title"] = "Another Show"
        self.tautulli([self.play(d) for d in (100, 101, 102)])
        self.cfg["leaving_soon"]["libraries"]["sonarr"] = {"section": "TV Shows", "watched_more_than_days": 60}
        self.write_cfg()
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), msg)
        self.sonarr.items[0]["title"] = "Show One"                           # its own name: watched, long ago
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(len(self.deletes(self.sonarr)), 1, msg)

    def test_a_play_only_the_last_read_finds_is_judged_too(self):
        # before it entered, so "played since" doesn't catch it, and well inside the rule's days
        self.tautulli([self.play(30)])
        self.watch = {}
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual((rc, self.deletes(self.sonarr)), (2, []), msg)
        self.assertIn("no longer matches the rules", msg)

    def test_nothing_is_never_played_while_the_history_is_younger_than_the_rule(self):
        self.tautulli([])
        with mock.patch.object(T, "_tautulli_rows", lambda *a: iter([[self.play(100, "Other")]])):
            rc, res, _ = self.ls_delete("sonarr:tvdb:501", preview=True)
        self.assertEqual(res["preview"]["rows"], [])
        self.assertIn("watch history starts", res["preview"]["refused"][0]["why"])

    def test_played_since_from_the_judge_again(self):
        real_judge, real_one = T.ls_judge, T.ls_delete_one

        def judge(model, n, app, it, *a):
            res = real_judge(model, n, app, it, *a)
            a[-1]["_last"]["tmdb:101"] = NOW - DAY               # the judge's own read now finds a play
            return res

        def one(*a):                                             # only the judge inside ls_delete_one sees it
            with mock.patch.object(T, "ls_judge", judge):
                return real_one(*a)
        with mock.patch.object(T, "ls_delete_one", one):
            rc, msg, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.refused(rc, msg, "Alpha: played since it entered Leaving Soon; not deleted")

    def test_monitored_again_after_leaving_soon_unmonitored_it(self):
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored")
        self.save_state()
        self.assertTrue(self.radarr.items[0]["monitored"])
        rc, msg, _ = self.run_with()
        self.refused(rc, msg, "Alpha: monitored again since Leaving Soon unmonitored it; not deleted")

    def test_seasons_no_longer_match(self):
        def other_season(r, clients, comps):
            r["seasons"], r["season_sizes"] = [9], {9: "size:unknown"}     # the season ticked is no longer a candidate's
        rc, msg, _ = self.run_with(other_season)
        self.refused(rc, msg, "Alpha: its seasons no longer match; not deleted")

    def test_control_unchanged_deletes(self):
        rc, res, _ = self.run_with()
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.deletes(self.radarr), [("DELETE", "/movie/1?deleteFiles=true&addImportExclusion=false")])


class FakeMS(T.MediaServerClient):
    """a Jellyfin with users and their played items, no network"""

    def __init__(self, items, conf=None, kind="jellyfin"):
        self.kind, self.label, self.conf = kind, T.MS_LABEL[kind], conf or {}
        self.items, self.calls, self.sessions = items, [], []

    def get(self, path, **kw):
        assert path == "/Sessions", path
        return self.sessions

    def users(self):
        return [{"Id": "u1"}, {"Id": "u2"}]

    def user_items(self, uid, **kw):
        self.calls.append((uid, kw))
        return [dict({"Id": "abc123"}, **x) for x in self.items.get(uid, [])]


class LastPlayedJellyfin(unittest.TestCase):
    def setUp(self):
        self.model = type("M", (), {"c": {"jellyfin": {"url": "http://ms"}}})()
        self.conf = {"libraries": {"radarr": {"server": "jellyfin"}, "sonarr": {"server": "jellyfin"}}}

    def last(self, ms, app="radarr", seasons=None):
        with mock.patch.object(T, "ls_client", lambda model, srv: ms):
            return T.ls_last_played_now(self.model, self.conf, app, app, "abc123", seasons, 365, NOW)

    def test_a_users_play_after_entered_refuses_the_delete(self):
        played = NOW - DAY
        ms = FakeMS({"u2": [{"UserData": {"Played": True, "LastPlayedDate": F.iso(played)}}]})
        got = self.last(ms)
        self.assertEqual(got, played)                            # its own date, not "now"
        self.assertGreater(got, NOW - 20 * DAY)                  # after the entry: ls_delete_one refuses
        self.assertEqual(ms.calls[0][1]["Ids"], "abc123")

    def test_played_with_no_date_counts_now_and_unplayed_is_none(self):
        self.assertEqual(self.last(FakeMS({"u1": [{"UserData": {"PlayCount": 2}}]})), NOW)
        self.assertIsNone(self.last(FakeMS({"u1": [{"UserData": {"Played": False}}]})))

    def test_playing_now_counts_as_now(self):
        # Jellyfin 12.4 leaves the date of something watched before as it is until the play is past its first minutes
        # (SessionManager.OnPlaybackStart), so the sessions are asked too
        old = {"Played": True, "PlayCount": 3, "LastPlayedDate": F.iso(NOW - 900 * DAY)}
        for kind in ("jellyfin", "emby"):
            ms = FakeMS({"u1": [{"UserData": old}]}, kind=kind)
            ms.sessions = [{"UserId": "u9"}, {"NowPlayingItem": {"Id": "other", "SeriesId": "abc123"}}]
            self.assertEqual(self.last(ms), NOW - 900 * DAY)
            ms.sessions.append({"NowPlayingItem": {"Id": "abc123"}})
            self.assertEqual(self.last(ms), NOW)
            ms = FakeMS({"u1": [{"ParentIndexNumber": 1, "UserData": old}]}, kind=kind)
            for season, want in ((2, NOW - 900 * DAY), (1, NOW), (None, NOW)):
                ms.sessions = [{"NowPlayingItem": {"Id": "e", "SeriesId": "abc123", "ParentIndexNumber": season}}]
                self.assertEqual(self.last(ms, "sonarr", seasons=[1]), want, season)
            ms.sessions = {}
            with self.assertRaises(RuntimeError):
                self.last(ms, "sonarr", seasons=[1])

    def test_per_season_reads_only_those_seasons(self):
        ms = FakeMS({"u1": [{"ParentIndexNumber": 1, "UserData": {"Played": True}},
                            {"ParentIndexNumber": 2, "UserData": {"Played": False}}]})
        self.assertIsNone(self.last(ms, "sonarr", seasons=[2]))
        self.assertEqual(self.last(ms, "sonarr", seasons=[1]), NOW)
        self.assertEqual(ms.calls[0][1]["ParentId"], "abc123")

    def test_watch_history_off_still_reads_the_plays(self):
        # watch_history is the watch audit's switch: no play read here would be "not played"
        ms = FakeMS({"u1": [{"UserData": {"Played": True}}]}, conf={"watch_history": False})
        self.assertEqual(self.last(ms), NOW)

    def test_an_item_nobodys_list_holds_is_unknown(self):
        # an upgraded movie gets a new item id: the old one answers 200 with no items (Jellyfin 12.4; Emby's read is
        # the same code)
        for kind in ("jellyfin", "emby"):
            for items in ({}, {"u1": [{"Id": "another", "UserData": {"Played": False}}]}, {"u1": [{"Name": "x"}]}):
                with self.assertRaises(RuntimeError, msg=items):
                    self.last(FakeMS(items, kind=kind))

    def test_a_season_the_server_numbers_otherwise_is_unknown(self):
        eps = [{"ParentIndexNumber": 2011, "UserData": {"Played": True}}, {"UserData": {"Played": True}},
               {"ParentIndexNumber": 1, "LocationType": "Virtual", "UserData": {"Played": False}}]
        with self.assertRaises(RuntimeError) as cm:
            self.last(FakeMS({"u1": eps}), "sonarr", seasons=[1])
        self.assertIn("doesn't list season 1", str(cm.exception))

    def test_plex_the_same(self):
        self.conf = {"libraries": {n: {"server": "plex"} for n in ("radarr", "sonarr")}}

        def ask(answer, **kw):
            pc = type("Pc", (), {"get": lambda self, path, **q: {"size": 0} if path == "/status/sessions" else answer})()
            return self.last(pc, **kw)
        self.assertIsNone(ask({"Metadata": [{"ratingKey": "abc123"}]}))
        for answer in ({}, {"size": 0, "Metadata": []}, {"Metadata": [{"viewCount": 1}]}):
            with self.assertRaises(RuntimeError, msg=answer):
                ask(answer)
        self.assertIsNone(ask({"Metadata": [{"index": 1}]}, app="sonarr", seasons=[1]))
        for answer in ({}, {"size": 0}, {"Metadata": [{"index": 2011, "lastViewedAt": NOW}]},
                       {"Metadata": [{"index": 1, "viewedLeafCount": 3}]}):
            with self.assertRaises(RuntimeError, msg=answer):
                ask(answer, app="sonarr", seasons=[1])

    def test_plex_playing_a_season_now(self):
        self.conf = {"libraries": {"sonarr": {"server": "plex"}}}
        for season, want in ((2, None), (1, NOW), (None, NOW)):
            now = [{"grandparentRatingKey": "abc123", "ratingKey": "9", "parentIndex": season}]
            pc = type("Pc", (), {"get": lambda self, path, **q: {  # noqa: B023
                "Metadata": now if path == "/status/sessions" else [{"index": 1}]}})()  # noqa: B023
            self.assertEqual(self.last(pc, "sonarr", seasons=[1]), want, season)

    def test_unknown_item_raises(self):
        with self.assertRaises(RuntimeError):
            T.ls_last_played_now(self.model, self.conf, "radarr", "radarr", "", None, 365, NOW)


class PlexPC:
    def get(self, path, **kw):
        if path.endswith("/label"):
            return {"Directory": [{"title": "Old", "key": "9"}]}
        if path == "/playlists":
            return {"Metadata": [{"ratingKey": "70"}]}
        return {"Metadata": [{"title": "Leaving Soon", "ratingKey": "50"}, {"title": "Kids", "ratingKey": "51"}]}

    def paged(self, path, **kw):
        return {"/library/sections/1/all": [{"ratingKey": "11"}], "/playlists/70/items": [{"ratingKey": "12"}],
                "/library/collections/51/children": [{"ratingKey": "13"}],
                "/library/collections/50/children": [{"ratingKey": "14"}]}.get(path, [])


class Cli:
    def __init__(self):
        self.calls = []

    def get(self, path, **kw):
        self.calls.append(path)
        if path == "/tag":
            return []
        if path.startswith("/episodefile"):
            return [{"quality": {"quality": {"resolution": 720}}}]
        raise RuntimeError(path)


class ComputeExtra(unittest.TestCase):
    SEC = {"key": "1", "type": "movie", "title": "Movies"}

    def model(self):
        return type("M", (), {"c": {"leaving_soon": {}}})()

    def extra(self, lib, pc=None, app="radarr", cli=None):
        return T.ls_compute_extra(self.model(), "radarr", cli or Cli(), app, pc or PlexPC(), self.SEC, {},
                                  dict(lib, keep_tags=[]), NOW)[1]

    def test_plex_fills_labels_playlists_and_other_collections(self):
        ex = self.extra({"labels_in": ["old"], "labels_not_in": ["new"], "skip_in_playlists": True,
                         "skip_in_collections": True})
        self.assertEqual(ex["labels"], {"old": {"11"}, "new": set()})
        self.assertEqual(ex["playlists"], {"12"})
        self.assertEqual(ex["collections"], {"13": "Kids"})           # its own Leaving Soon collection left out
        # and the rules then judge with them
        it = F.movie(1, "Alpha", 101)
        self.assertEqual(T.ls_prop_refusal("radarr", it, {"rk": "12"}, {"skip_in_playlists": True}, ex),
                         ("skip_in_playlists", "in a playlist"))
        self.assertEqual(T.ls_prop_refusal("radarr", it, {"rk": "13"}, {"skip_in_collections": True}, ex),
                         ("skip_in_collections", "in the collection Kids"))

    def test_jellyfin_reads_tags_playlists_and_collections_from_the_server(self):
        ms = FakeMS({})
        with mock.patch.object(T, "ms_ls_tags", return_value={"old": {"a1"}}) as tg, \
                mock.patch.object(T, "ms_ls_playlists", return_value={"b1"}) as pl, \
                mock.patch.object(T, "ms_ls_other_collections", return_value={"c1": "Kids"}) as co, \
                mock.patch.object(T, "ls_plex_labels", side_effect=AssertionError("Plex read")):
            ex = self.extra({"labels_in": ["old"], "skip_in_playlists": True, "skip_in_collections": True}, pc=ms)
        self.assertEqual(ex["labels"], {"old": {"a1"}})
        self.assertEqual(ex["playlists"], {"b1"})
        self.assertEqual(ex["collections"], {"c1": "Kids"})
        tg.assert_called_once_with(ms, self.SEC, ["old"])
        pl.assert_called_once_with(ms)
        self.assertEqual(co.call_args[0][1:], (True, "Leaving Soon"))         # its own collection left out

    def test_a_tag_read_failure_stops_the_run(self):
        class Bad(Cli):
            def get(self, path, **kw):
                raise RuntimeError("HTTP 500")
        with self.assertRaises(RuntimeError) as cm:
            T.ls_compute_extra(self.model(), "radarr", Bad(), "radarr", PlexPC(), self.SEC, {},
                               {"keep_tags": ["keep"]}, NOW)
        self.assertIn("its tags could not be read", str(cm.exception))

    def test_sonarr_episode_files_read_once_per_series(self):
        cli = Cli()
        ex = self.extra({"resolution_in": ["720p"]}, app="sonarr", cli=cli)
        sh = {"id": 4}
        self.assertEqual(ex["episode_files"](sh), [{"quality": {"quality": {"resolution": 720}}}])
        ex["episode_files"](sh)
        self.assertEqual([c for c in cli.calls if c.startswith("/episodefile")], ["/episodefile?seriesId=4"])


class PropRefusal(unittest.TestCase):
    IT = F.movie(1, "Alpha", 101)

    def why(self, lib, extra=None, it=None):
        return T.ls_prop_refusal("radarr", it or self.IT, {"rk": "11"}, lib, extra or {})

    def test_fail_closed_when_not_read(self):
        self.assertEqual(self.why({"skip_in_playlists": True}), ("skip_in_playlists", "the playlists were not read"))
        self.assertEqual(self.why({"skip_in_collections": True}),
                         ("skip_in_collections", "the other collections were not read"))
        self.assertEqual(self.why({"labels_in": ["old"]}), ("labels", "the media server's labels were not read"))

    def test_genres_and_rating(self):
        self.assertEqual(self.why({"genres_in": ["drama"]}), ("genres", "no genres known"))
        it = dict(self.IT, ratings={"tmdb": {"value": 5.5, "votes": 10}})
        self.assertEqual(self.why({"rating_above": 7}, it=it), ("rating_above", "tmdb rating 5.5, not above 7"))
        self.assertEqual(self.why({"rating_below": 7}, it=self.IT), ("rating", "no tmdb rating known"))
        self.assertIsNone(self.why({"rating_above": 5}, it=it))


if __name__ == "__main__":
    unittest.main()
