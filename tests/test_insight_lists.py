"""1.3.0, the lists that only read: titles that had a better copy before (M2-5), shows nobody watches (I5-3), requested and
never played (I5-5), Leaving Soon's deleted titles that are back (I4-5), x265 beside x264 on each player (I5-2) and the files
that are hard to get again (I5-1). What isn't known is said, never counted. Offline: fake apps, made-up titles.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_watch_audit as WA  # noqa: E402
from test_free_space import DAY, GB, NOW, Arr, utc, words  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY  # noqa: E402

QXR, WEB = "Oak.Tree.2020.1080p.BluRay.x265-QxR", "Oak.Tree.2020.720p.HDTV.x264-LOL"


def model(tmp, **c):
    insts = {"films": {"app": "radarr", "mode": "tiered"}, "shows": {"app": "sonarr", "mode": "tiered"}}
    return types.SimpleNamespace(state_dir=tmp, c=dict({"instances": insts}, **c), o={}, inst=insts.get)


class Tmp(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = d.name


def row(day, change, score, old_score, release=WEB, old=QXR + ".mkv", **kw):
    return dict({"key": 1, "title": "Oak Tree", "item": 1, "season": None, "date": utc(day), "change": change, "score": score,
                 "old_score": old_score, "release": release, "old": old, "gap": 100}, **kw)


class BestCopies(unittest.TestCase):
    """M2-5"""
    def test_only_a_worse_import_starts_a_record_and_a_copy_as_good_ends_it(self):
        self.assertEqual(T.best_copies(None, [row(9, "up", 900, 100), row(8, "new", 5, None)])["titles"], {})
        k = T.best_copies(None, [row(5, "down", 100, 900)])
        self.assertEqual((k["titles"]["1"]["best_score"], k["titles"]["1"]["best"], k["upto"]), (900, QXR + ".mkv", utc(5)))
        k = T.best_copies(k, [row(5, "down", 100, 900), row(4, "up", 500, 100, release="mid", old=WEB)])
        self.assertEqual((k["titles"]["1"]["best_score"], k["titles"]["1"]["now"]), (900, "mid"))
        self.assertEqual(T.best_copies(k, [row(3, "up", 900, 500)])["titles"], {})

    def test_a_record_outlives_the_days_of_the_report(self):
        k = T.best_copies(None, [row(5, "down", 100, 900)])
        self.assertEqual(T.best_copies(json.loads(json.dumps(k)), []), k)

    def test_an_unknown_score_decides_nothing(self):
        self.assertEqual(T.best_copies(None, [row(5, "?", None, 900), row(4, "down", 1, None)] [:1])["titles"], {})

    def files(self, name=WEB, **kw):
        g = name.rpartition("-")[2]
        f = dict({"item": 1, "title": "Oak Tree", "name": name, "file": name + ".mkv", "group": g, "size": 2 * GB, "res": 1080,
                  "codec": "x265" if "x265" in name else "x264", "profile": "", "fid": 7, "added": utc(5)}, **kw)
        return {"at": datetime.datetime.now().isoformat(timespec="seconds"), "instances": {"radarr": {"app": "radarr", "files": [f]}}}

    def before(self, snap, kept=None, flagged=(), prov=None):
        m = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        kept = kept or T.best_copies(None, [row(5, "down", 100, 900)])["titles"]
        return T.best_before(m, "radarr", "radarr", kept, snap, list(flagged), prov)

    def test_both_copies_are_scored_by_todays_ladder(self):
        (r,), unknown, gone = self.before(self.files())
        self.assertEqual((r["best"], r["now"], unknown, gone), (QXR + ".mkv", WEB + ".mkv", 0, []))
        self.assertGreater(r["best_score"], r["now_score"])
        self.assertNotEqual(r["best_score"], 900)                        # the import's own score is of another day

    def test_the_owners_own_choices_and_a_flagged_title_stay_out(self):
        self.assertEqual(self.before(self.files(profile="1080p · Efficient"))[0], [])
        self.assertEqual(self.before(self.files(), flagged=[{"key": 1}])[0], [])
        kept = T.best_copies(None, [row(5, "down", 100, 900, source="InteractiveSearch")])["titles"]
        self.assertEqual(self.before(self.files(), kept)[0], [])
        ts = T._iso_ts(utc(5))
        self.assertEqual(self.before(self.files(), prov={"1": [[ts, 1, "manual", 7, None, None, None]]})[0], [])

    def test_a_file_as_good_as_the_best_is_no_row(self):
        self.assertEqual(self.before(self.files(QXR))[0], [])

    def test_what_cant_be_compared_is_counted(self):
        rows, unknown, _gone = self.before({"at": "2020-01-01T00:00:00", "instances": self.files()["instances"]})
        self.assertEqual((rows, unknown), ([], 1))
        self.assertEqual(self.before(None)[:2], ([], 1))


class Quiet(Tmp):
    """I5-3, I5-5 and the plays of M2-6"""
    def setUp(self):
        super().setUp()
        self.stats, self.since, self.seerr = {}, NOW - 800 * DAY, {"url": "http://s", "api_key_env": "X"}
        self.show = {"id": 1, "title": "Harbor", "year": 2012, "tvdbId": 88, "monitored": True, "status": "continuing", "added": utc(500),
                     "qualityProfileId": 1, "statistics": {"episodeFileCount": 2}, "titleSlug": "harbor", "nextAiring": utc(-3)}
        self.eps = [{"id": 1, "size": 3 * GB, "dateAdded": utc(60)}, {"id": 2, "size": 4 * GB, "dateAdded": utc(5)},
                    {"id": 3, "size": 9 * GB, "dateAdded": utc(400)}]
        self.film = {"id": 5, "title": "Quarry Lane", "year": 2015, "tmdbId": 77, "hasFile": True, "added": utc(700), "qualityProfileId": 2,
                     "movieFile": {"id": 9, "size": 8 * GB, "dateAdded": utc(690)}}
        item = [{"srv": "plex", "rk": "1", "last": None, "played": False}]
        self.plays = {"titles": {("sonarr", 88): item, ("radarr", 77): item}, "why": "", "names": ""}

    def go(self, days=800, seerr=None, asked=True):
        self.arrs = {"films": Arr({"/movie": [self.film], "/qualityprofile": [{"id": 2, "name": "1080p · Keep"}]}),
                     "shows": Arr({"/series": [self.show], "/qualityprofile": [{"id": 1, "name": "1080p"}],
                                   "/episodefile?seriesId=1": self.eps})}
        m = model(self.tmp, **({"seerr": self.seerr} if seerr is None else {}))
        with mock.patch.object(T, "SideClient"), mock.patch.object(T, "ls_seerr_index", side_effect=self.err or None, return_value={}), \
                mock.patch.object(T, "_ls_seerr", return_value={"x": 1} if asked else None):
            return T.quiet_titles(m, {"films": (self.arrs["films"], "radarr", "5"), "shows": (self.arrs["shows"], "sonarr", "4")},
                                  self.stats, days, NOW, self.since, plays=self.plays)
    err = None

    def played(self, kind, title, year, days_ago, plays=1):
        self.stats[T._watch_key(kind, title, year)] = {"last": int(NOW - days_ago * DAY), "plays": plays, "transcodes": 0}

    def test_a_show_that_downloads_and_nobody_watches(self):
        (r,) = self.go()["idle"]
        self.assertEqual((r["title"], r["bytes"], r["files"], r["last"], r["never"]), ("Harbor", 7 * GB, 2, None, True))
        self.assertEqual(r["next"], utc(-3)[:10])
        self.played("show", "Harbor", None, 100)
        self.assertEqual(self.go()["idle"][0]["last"], int(NOW - 100 * DAY))
        self.played("show", "Harbor", None, 20)                          # played since its new files came in
        self.assertEqual(self.go()["idle"], [])

    def test_a_show_that_waits_less_than_30_days_isnt_listed(self):
        self.eps = [dict(self.eps[1])]
        self.assertEqual(self.go()["idle"], [])
        self.eps = [dict(self.eps[0], dateAdded=utc(60))]
        for k, v in (("monitored", False), ("status", "ended")):
            self.show[k], was = v, self.show[k]
            self.assertEqual(self.go()["idle"], [], k)
            self.show[k] = was
        self.assertEqual(len(self.go()["idle"]), 1)

    def test_an_unknown_play_is_never_an_unplayed_title(self):
        self.plays["titles"] = {}
        r = self.go()
        self.assertEqual((r["idle"], r["looks"], r["asked"]["titles"], r["asked"]["unsure"], r["unsure"]), ([], {}, 0, 2, 1))
        self.plays["why"] = "Plex wasn't read"
        self.assertEqual((self.go()["why"], self.go()["idle"]), ("Plex wasn't read", []))

    def test_never_is_said_only_when_the_history_covers_the_titles_life(self):
        self.since = NOW - 300 * DAY
        r = self.go()
        self.assertFalse(r["idle"][0]["never"])
        self.assertEqual((r["since"], r["asked"]["titles"], r["asked"]["unsure"]), (utc(300)[:10], 0, 2))
        self.since = NOW - 20 * DAY                                       # too young to say anything of 90 days
        self.assertEqual(self.go()["idle"], [])

    def test_requested_titles_are_counted_without_a_name(self):
        r = self.go()
        self.assertEqual(r["asked"], {"titles": 2, "bytes": 24 * GB, "unsure": 0, "why": ""})
        self.assertEqual(self.go(asked=False)["asked"]["titles"], 0)
        self.assertEqual(self.go(seerr=False)["asked"]["why"], "off")
        self.err = RuntimeError("Seerr: HTTP 500")
        self.assertEqual(self.go()["asked"], {"titles": 0, "bytes": 0, "unsure": 0, "why": "Seerr: HTTP 500"})

    def test_the_choices_worth_a_look(self):
        self.assertEqual(self.go()["looks"], {"films": {"5": {"plays": 0, "last": None, "quiet": "never"}}})
        self.played("movie", "Quarry Lane", 2015, 100)
        self.assertEqual(self.go()["looks"], {})
        self.show["qualityProfileId"], self.plays["titles"] = 1, {}
        with mock.patch.object(T, "_overlay_variant", return_value="Efficient"):
            self.played("movie", "Quarry Lane", 2015, 100, plays=5)
            self.assertEqual(self.go()["looks"], {"films": {"5": {"plays": 5, "last": int(NOW - 100 * DAY)}}})

    def test_one_app_that_doesnt_answer_is_said(self):
        self.film = RuntimeError("down")
        real = Arr.get
        with mock.patch.object(Arr, "get", lambda s, p: real(s, p) if p != "/movie" else (_ for _ in ()).throw(RuntimeError("down"))):
            self.assertEqual(self.go()["not_read"], ["films"])


class CameBack(unittest.TestCase):
    """I4-5"""
    def test_back_needs_a_newer_file_in_the_same_library(self):
        gone = lambda d, t, **k: dict({"title": t, "year": 2010, "deleted": "title", "deleted_at": int(NOW - d * DAY)}, **k)     # noqa: E731
        st = {"instances": {"films": {"entries": {
            "tmdb:1": gone(50, "Back Again"), "tmdb:2": gone(50, "Still Gone"), "tmdb:3": gone(50, "Seasons", deleted="seasons"),
            "tmdb:4": gone(50, "In The Other One"), "tmdb:5": gone(0, "Just Now")}}, "old": {"entries": {"tmdb:1": gone(50, "No Audit")}}}}
        f = lambda i, d: {"tmdbId": i, "added": utc(d)}                   # noqa: E731
        snap = {"at": datetime.datetime.fromtimestamp(NOW - DAY).isoformat(), "instances": {
            "films": {"files": [f(1, 38), f(1, 2), f(2, 400), f(3, 1)]}, "other": {"files": [f(4, 3)]}}}
        r = T.ls_came_back(st, snap)
        self.assertEqual((r["deleted"], r["unsure"]), (5, 2))
        self.assertEqual([(x["title"], x["days"]) for x in r["back"]], [("Back Again", 12)])
        w = words(S.ls_came_back_html(r))
        self.assertIn("1 of 5 deleted titles is back in the library.", w)
        self.assertIn("Back Again (2010) (films, after 12 days)", w)
        self.assertNotIn("missed", w)
        self.assertEqual(S.ls_came_back_html(T.ls_came_back({}, snap)), "")
        self.assertEqual(T.ls_came_back(st, None)["unsure"], 5)


class Players(Tmp):
    """I5-2"""
    def go(self, rows, picture=True, **snap):
        m = model(self.tmp, tautulli={"url": "http://t", "api_key_env": "X"})
        f = lambda t, c, **k: dict({"title": t, "year": 2000, "season": None, "codec": c, "added": utc(100)}, **k)              # noqa: E731
        files = [f("New", "x265"), f("Old", "x264"), f("Mixed", "x264"), f("Mixed", "x265"), f("Fresh", "x265", added=utc(0))]
        self.asked = []

        def ask(_conf, i):
            self.asked.append(i)
            if picture is None:
                raise RuntimeError("no answer")
            return picture
        with mock.patch.object(T, "read_snapshot", return_value={"instances": {"films": {"files": files}}}), \
                mock.patch.object(T, "_tautulli_rows", return_value=iter([rows])), mock.patch.object(T, "tautulli_picture", ask):
            return T.player_codecs(m, {}, {}, 365, NOW)

    def plays(self, title, n, conv=0, product="Plex for Roku", platform="Roku", first=0):
        return [dict(WA.movie(title, 2000, 5, "transcode" if i < conv else "direct play"), row_id=first + i, product=product, platform=platform,
                     player="Somebody's TV") for i in range(n)]

    def test_x265_beside_x264_on_the_same_player(self):
        r = self.go(self.plays("New", 12, 3) + self.plays("Old", 10, 1, first=50))
        self.assertEqual(r["players"], [{"player": "Plex for Roku", "x265": [12, 3], "x264": [10, 1]}])
        w = words(S.players_html(r))
        self.assertIn("Plex for Roku 3 of 12 1 of 10", w)
        self.assertNotIn("Somebody", json.dumps(r))
        self.assertIn("Plex for Roku: 3 of 12 x265 plays, 1 of 10 x264 plays", words(S.players_html(r, short=True)))

    def test_converted_sound_is_not_the_picture(self):
        r = self.go(self.plays("New", 12, 12) + self.plays("Old", 10), picture=False)
        self.assertEqual(r["players"][0]["x265"], [12, 0])

    def test_silent_under_ten_plays_a_side(self):
        r = self.go(self.plays("New", 40, 9) + self.plays("Old", 9, 9, first=50))
        self.assertEqual((r["players"], r["waiting"], self.asked, S.players_html(r), S.players_html(r, short=True)), ([], 0, [], "", ""))

    def test_a_player_whose_conversions_arent_known_isnt_shown(self):
        r = self.go(self.plays("New", 12, 3) + self.plays("Old", 10), picture=None)
        self.assertEqual((r["players"], r["waiting"], len(self.asked)), ([], 1, 1))       # no answer: not asked again this run

    def test_what_was_answered_is_kept(self):
        rows = self.plays("New", 12, 3) + self.plays("Old", 10)
        self.go(rows)
        r = self.go(rows, picture=None)
        self.assertEqual((r["players"][0]["x265"], self.asked), ([12, 3], []))

    def test_only_a_play_of_the_file_that_is_there_counts(self):
        r = self.go(self.plays("New", 12) + self.plays("Old", 10) + self.plays("Mixed", 30, 9, first=90) + self.plays("Fresh", 30, 9, first=200))
        self.assertEqual(r["players"][0]["x265"], [12, 0])

    def test_without_tautulli_nothing_is_said(self):
        r = T.player_codecs(model(self.tmp), {}, {}, 365, NOW)
        self.assertEqual((r["players"], bool(r["why"]), S.players_html(r), T.player_lines(r)), ([], True, "", []))

    def test_an_episode_goes_by_its_season(self):
        f = lambda s, c: {"title": "Harbor", "season": s, "codec": c, "added": utc(100)}                   # noqa: E731
        got = T.played_codecs({"instances": {"shows": {"files": [f(1, "x265"), f(1, "x265"), f(2, "x264"), f(3, "x264"), f(3, "x265")]}}})
        k = T._watch_key("show", "Harbor")
        self.assertEqual({s: v[0] for (kk, s), v in got.items() if kk == k}, {1: "x265", 2: "x264"})


class HardToGet(unittest.TestCase):
    """I5-1"""
    def setUp(self):
        f = lambda i, prof="1080p": {"item": i, "fid": i * 10, "title": f"Film {i}", "season": None, "profile": prof, "added": utc(9)}    # noqa: E731
        self.snap = {"instances": {"films": {"files": [f(1), f(2), f(3), f(4, "1080p · Keep"), f(5, "1080p · Keep")]}}}
        self.files = {"at": utc(1), "files": [{"lib": "films", "file": i * 10, "size": GB, "path": f"/m/Film {i}.mkv"} for i in range(1, 5)]}
        src = lambda i, s: [[T._iso_ts(utc(9)), 1, s, i * 10, None, None, None]]                               # noqa: E731
        self.prov = {"films": {"1": src(1, "manual"), "2": src(2, "InteractiveSearch"), "3": src(3, "Search")}}

    def test_the_reasons_and_what_isnt_known(self):
        r = S.hard_to_get(self.snap, self.files, self.prov)
        self.assertEqual([(x["title"], x["why"]) for x in r["rows"]], [("Film 1", ["manual"]), ("Film 2", ["picked"]), ("Film 4", ["keep"])])
        self.assertEqual((r["unknown"], r["no_path"]), (2, 1))

    def test_the_page(self):
        d = {"view": "backup", "libs": {"films": {"app": "radarr"}}, "backup": S.hard_to_get(self.snap, self.files, self.prov)}
        h = S.render_storage(d, {"view": "backup"})
        w = words(h)
        for x in ("3 files, 3 GB.", "/m/Film 1.mkv", "imported by hand", "picked by hand in a search", "in Keep", "2 files with an unknown origin",
                  "whether a file's indexer is gone", "A search that found nothing doesn't put a file here"):
            self.assertIn(x, w)
        self.assertIn("/storage/copy?view=backup", h)
        self.assertNotIn("<form method=post", h.partition("<h2>Hard to get again")[2])
        none = {"view": "backup", "libs": {}, "backup": S.hard_to_get(dict(self.snap, instances={"films": {"files": []}}), self.files, {})}
        self.assertIn("No file is known to have been imported", words(S.render_storage(none, {})))
        self.assertIn("needs two reports", words(S.render_storage({"view": "backup", "libs": {}}, {})))


if __name__ == "__main__":
    unittest.main()
