"""Search by the owner's own scores (own_score, 1.2.0): which libraries it may look at, the counts, and every rule that
stops the same release from coming in again and again. Offline.
Run: python3 -m unittest discover -s tests -v"""
import copy, hashlib, inspect, io, json, os, sys, time, unittest, urllib.parse
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

NOW = 1_790_000_000
DAY = 86400


RV_quiet = lambda: redirect_stdout(io.StringIO())  # noqa: E731


def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class OwnArr:
    """a Radarr or Sonarr with what this kind reads; every write is recorded"""

    def __init__(self, app, items=(), files=(), profiles=None, episodes=(), history=()):
        self.app, self.items, self.files, self.history = app, list(items), list(files), list(history)
        self.profiles = profiles or [profile()]
        self.episodes, self.sent, self.reads, self.parse, self.version = list(episodes), [], [], {}, "6.0.0"
        self.formats = [{"id": 1, "name": "Good group"}]
        std = "{Movie Title} {Release Group}" if app == "radarr" else "{Series Title} {Release Group}"
        self.naming = {"renameMovies": True, "renameEpisodes": True, "standardMovieFormat": std,
                       "standardEpisodeFormat": std + " {MediaInfo VideoCodec}", "animeEpisodeFormat": std,
                       "dailyEpisodeFormat": std}

    def get(self, path):
        self.reads.append(path)
        u = urllib.parse.urlparse(path)
        p, q = u.path, urllib.parse.parse_qs(u.query)
        if p in ("/movie", "/series"):
            return copy.deepcopy(self.items)
        if p.rsplit("/", 1)[0] in ("/movie", "/series"):
            it = next(copy.deepcopy(it) for it in self.items if str(it["id"]) == p.rsplit("/", 1)[1])
            return dict(it, movieFile=next((f for f in self.files if f.get("movieId") == it["id"]), None))
        if p == "/moviefile":
            ids = {int(x) for x in q.get("movieId", [])}
            return [copy.deepcopy(f) for f in self.files if f.get("movieId") in ids]
        if p == "/episodefile":
            return [copy.deepcopy(f) for f in self.files if f.get("seriesId") == int(q["seriesId"][0])]
        if p == "/episode":
            return [copy.deepcopy(e) for e in self.episodes if e.get("seriesId") == int(q["seriesId"][0])]
        if p == "/history/since":
            kinds, since = q.get("eventType") or [""], q.get("date", [""])[0]
            return [copy.deepcopy(h) for h in self.history if h["date"] >= since and kinds[0] in ("", h["eventType"])]
        if p == "/parse":
            got = self.parse[q["title"][0]]
            if isinstance(got, Exception):
                raise got
            return got
        if p.startswith("/wanted/"):
            return {"totalRecords": 0, "records": []}
        if p == "/config/naming" and isinstance(self.naming, Exception):
            raise self.naming
        return copy.deepcopy({"/qualityprofile": self.profiles, "/tag": [], "/config/naming": self.naming,
                              "/customformat": self.formats}[p])

    def post(self, path, body=None):
        self.sent.append((path, copy.deepcopy(body)))
        return {"id": len(self.sent)}


def profile(pid=1, until=10000, good=1700, **kw):
    return dict({"id": pid, "name": "Mine", "upgradeAllowed": True, "cutoffFormatScore": until, "items": [],
                 "minUpgradeFormatScore": 1, "formatItems": [{"name": "Good group", "score": good}]}, **kw)


def movie(i, pid=1, **kw):
    return dict({"id": i, "title": f"Plain Title {i}", "year": 2001, "qualityProfileId": pid, "monitored": True,
                 "hasFile": True, "tags": []}, **kw)


def mfile(i, score, at=NOW - 400 * DAY, **kw):
    return dict({"id": 100 + i, "movieId": i, "customFormatScore": score, "customFormats": [], "size": 4e9,
                 "relativePath": f"Plain Title {i}.mkv", "dateAdded": iso(at)}, **kw)


def grab(i, score, at=NOW - 400 * DAY, source="Rss", item="movieId", fid=None, release=None, import_score=None):
    """the history of one file: the grab's row and the import's, whose name (the download client's) lacks the group"""
    dl, rel = f"DL{i}-{at}", release or f"Plain.Title.{i}-GRP"
    base = {item: i, "downloadId": dl, "sourceTitle": rel}
    n = int(at) % 10 ** 6 * 1000 + i * 2
    return [dict(base, id=n, eventType="grabbed", date=iso(at - 60),
                 data={"customFormatScore": str(score), "releaseSource": source}),
            dict(base, id=n + 1, eventType="downloadFolderImported", date=iso(at), sourceTitle=f"Plain.Title.{i}",
                 data={"customFormatScore": str(score if import_score is None else import_score),
                       "fileId": str(fid or 100 + i)})]


class OwnBase(RV.Base):
    LIB = "radarr-own"

    def setUp(self):
        super().setUp()
        self.model.c["instances"][self.LIB] = {"app": "radarr", "mode": "addon"}
        self.model.c["instances"]["sonarr-own"] = {"app": "sonarr", "mode": "addon"}
        self.model.c["sweep"] = {}

    def lib(self, arr, name=None):
        if arr is not getattr(self, "last_arr", arr) and os.path.exists(T.state_path(self.model, T.PROV_FILE)):
            os.remove(T.state_path(self.model, T.PROV_FILE))         # another library's history: nothing kept
        self.last_arr = arr
        return {name or (self.LIB if arr.app == "radarr" else "sonarr-own"): (arr, arr.app, arr.version)}

    def report(self, arr, sw=None, meta=None, name=None):
        rep = T.own_score_report(self.model, self.lib(arr, name), sw or {}, meta or {}, NOW)
        self.assertEqual(arr.sent, [])                  # counting searches nothing
        return rep

    def one(self, arr, under=1600, meta=None):
        """the count for one number"""
        n = next(iter(self.lib(arr)))
        return self.report(arr, {"own_score_under": {n: under}}, meta)[n]["mine"]


# ---------------------------------------------------------------- the counts
class Counts(OwnBase):
    def arr(self, scores=(0, 100, 900, 1500, 1700, 1700), **kw):
        n = len(scores)
        return OwnArr("radarr", [movie(i) for i in range(1, n + 1)], [mfile(i, s) for i, s in enumerate(scores, 1)],
                      history=[r for i, s in enumerate(scores, 1) for r in grab(i, s)], **kw)

    def test_files_under_the_number(self):
        c = self.one(self.arr())
        self.assertEqual((c["files"], c["held"], c["searches"]), (4, 0, 4))
        self.assertEqual({t["title"] for t in c["titles"]}, {f"Plain Title {i}" for i in range(1, 5)})

    def test_only_libraries_that_keep_their_own_formats(self):
        arr = self.arr()
        self.assertEqual(self.report(arr, name="radarr"), {})                                   # Managed
        self.assertEqual(self.report(arr, name="radarr-archive"), {})                           # Read only, not listed
        self.model.c["sweep"] = sw = {"protected_libraries": ["radarr-archive"]}
        self.assertEqual(list(self.report(arr, sw, name="radarr-archive")), ["radarr-archive"])

    def test_the_round_numbers_come_from_the_library(self):
        for scale in (1, 10, 1000):
            s = [x * scale for x in (0, 10, 20, 50, 50, 80, 100, 120, 160, 170)]
            steps = T.own_score_steps(s)
            self.assertTrue(2 <= len(steps) <= 4, steps)
            under = [sum(x < n for x in s) for n in steps]
            self.assertEqual(under, sorted(set(under)))
            self.assertTrue(all(n == int(float(f"{n:.2g}")) for n in steps), steps)             # round ones
        self.assertEqual(T.own_score_steps([]), [])
        self.assertEqual(len(T.own_score_steps([0, 0, 0])), 1)
        self.assertEqual(len(T.own_score_steps([-9500])), 1)

    def test_a_count_shows_its_own_titles(self):
        v = self.report(self.arr())[self.LIB]
        low = v["steps"][0]
        self.assertLess(low["files"], 4)
        self.assertEqual(len(low["titles"]), low["searches"])
        self.assertNotIn("Plain Title 5", json.dumps(low))

    def test_names_without_the_release_group_hold_all_and_still_count(self):
        for naming in ({"renameMovies": True, "standardMovieFormat": "{Movie Title}"}, RuntimeError("HTTP 500"), None,
                       {"renameMovies": False, "standardMovieFormat": "{Movie Title} {Release Group}"}):
            arr = self.arr()
            arr.naming = naming
            c = self.one(arr)
            self.assertEqual((c["files"], c["held"], c["why"], c["searches"]), (4, 4, {"names": 4}, 0), naming)
        arr.naming = {"renameMovies": True, "standardMovieFormat": "{Movie Title}{-Release Group}"}
        self.assertEqual(self.one(arr)["held"], 0)

    def test_an_anime_series_goes_by_its_own_file_names(self):
        arr = OwnArr("sonarr", [dict(movie(1), seriesType="anime", seasons=[{"seasonNumber": 1, "monitored": True}])],
                     [dict(mfile(1, 0), seriesId=1, seasonNumber=1)], history=grab(1, 0, item="seriesId"))
        self.assertEqual(self.one(arr)["held"], 0)
        arr.naming["animeEpisodeFormat"] = "{Series Title}"
        self.assertEqual(self.one(arr)["why"], {"names": 1})

    def test_the_number_must_be_reachable(self):
        self.assertEqual(self.one(self.arr(profiles=[profile(until=1599)]))["why"], {"number": 4})
        self.assertEqual(self.one(self.arr(profiles=[profile(until=1600)]))["why"], {})
        self.assertEqual(self.one(self.arr(profiles=[profile(good=0)]))["why"], {"no_scores": 4})
        self.assertEqual(self.one(self.arr(profiles=[profile(upgradeAllowed=False)]))["why"], {"upgrades_off": 4})

    def test_a_release_that_scored_higher_is_held_at_any_scale(self):
        for low, high, under in ((0, 1, 100), (90, 95, 100), (9000, 9400, 10000), (0, 10000, 9000)):
            arr = OwnArr("radarr", [movie(1)], [mfile(1, low)], history=grab(1, high))
            arr.parse["Plain.Title.1-GRP"] = {"movie": {"id": 1}, "customFormatScore": high}
            self.assertEqual(self.one(arr, under)["why"], {"grabbed": 1}, (low, high))
            arr.parse["Plain.Title.1-GRP"] = {"movie": {"id": 1}, "customFormatScore": low}
            arr.formats[0]["name"] = f"Changed {low}"         # the owner changed scores: asked again
            want = {"drift": 1} if high - low > 500 else {}   # today's own guard stays as it is
            self.assertEqual(self.one(arr, under)["why"], want, (low, high))

    def test_the_grabbed_name_counts_not_the_download_clients(self):
        """seen on a real Radarr: the client's name lacks the group, so it scores as low as the file"""
        arr = OwnArr("radarr", [movie(1)], [mfile(1, 0)], history=grab(1, 20, import_score=0))
        arr.parse = {"Plain.Title.1": {"movie": {"id": 1}, "customFormatScore": 0},
                     "Plain.Title.1-GRP": {"movie": {"id": 1}, "customFormatScore": 20}}
        self.assertEqual(self.one(arr)["why"], {"grabbed": 1})
        # a history kept by an older version has no grabbed name: it is read again from the start
        path = T.state_path(self.model, T.PROV_FILE)
        with open(path) as fh:
            old = json.load(fh)
        for c in old["instances"].values():
            c["read"], c["read_to"] = 2, iso(NOW)
            c["imports"] = {k: v[:7] for k, v in c["imports"].items()}
            c["grabs"] = {k: v[:3] for k, v in c["grabs"].items()}
        T.write_json_atomic(path, old)
        self.assertEqual(self.one(arr)["why"], {"grabbed": 1})
        arr.parse["Plain.Title.1-GRP"]["customFormatScore"] = 0
        arr.formats[0]["name"] = "Changed"
        self.assertEqual(self.one(arr)["why"], {})

    def test_an_answer_that_says_nothing_holds(self):
        arr = OwnArr("radarr", [movie(1)], [mfile(1, 10)], history=grab(1, 20))
        for ans in (RuntimeError("HTTP 500"), {}, [], {"customFormatScore": 0}, {"movie": {"id": 2}, "customFormatScore": 0},
                    {"movie": {"id": 1}}):
            arr.parse["Plain.Title.1-GRP"] = ans
            self.assertEqual(self.one(arr)["why"], {"grabbed": 1}, ans)
        arr.parse["Plain.Title.1-GRP"] = {"movie": {"id": 1}, "customFormatScore": 10}
        self.assertEqual(self.one(arr)["why"], {})
        n = len(arr.reads)
        self.assertEqual(self.one(arr)["why"], {})
        self.assertFalse([p for p in arr.reads[n:] if p.startswith("/parse")])                  # kept

    def test_names_are_asked_for_a_few_at_a_time(self):
        arr = OwnArr("radarr", [movie(i) for i in range(1, 6)], [mfile(i, 10) for i in range(1, 6)],
                     history=[r for i in range(1, 6) for r in grab(i, 20)])
        arr.parse = {f"Plain.Title.{i}-GRP": {"movie": {"id": i}, "customFormatScore": 10} for i in range(1, 6)}
        with mock.patch("arrtool.OWN_PARSE_MAX", 2):
            v = self.one(arr)
            self.assertEqual((v["held"], v["searches"]), (3, 2))
            self.assertEqual(self.one(arr)["held"], 1)

    def test_an_unread_history_holds_also_with_the_guards_off(self):
        arr = self.arr()
        arr.history = {"message": "no"}
        n = self.LIB
        with mock.patch("arrtool.history_since", side_effect=RuntimeError("HTTP 500")):
            sw = {"own_score_under": {n: 1600}, "respect_handpicked": False, "respect_score_drift": False}
            self.assertEqual(self.report(arr, sw)[n]["mine"]["why"], {"unread": 4})

    def test_the_other_guards_stay_on(self):
        arr = OwnArr("radarr", [movie(1)], [mfile(1, 0)], history=grab(1, 0, source="InteractiveSearch"))
        self.assertEqual(self.one(arr)["why"], {"handpicked": 1})

    def test_unmonitored_tagged_and_keep_titles_are_left_out(self):
        arr = OwnArr("radarr", [movie(1, monitored=False), movie(2, pid=2), movie(3)],
                     [mfile(i, 0) for i in (1, 2, 3)], profiles=[profile(), profile(2, name="HD · Keep")])
        n = self.LIB
        for skip in (True, False):                      # 1.3.0: a Keep copy with upgrades on, also with skip_keep off
            c = self.report(arr, {"skip_keep": skip, "own_score_under": {n: 1600}})[n]["mine"]
            self.assertEqual([t["id"] for t in c["titles"]], [3], skip)

    def test_a_library_that_does_not_answer_is_said_never_a_zero(self):
        arr = self.arr()
        arr.items = None
        self.assertIn("error", self.report(arr)[self.LIB])

    def test_how_long_a_round_takes(self):
        self.assertIn("about 9 days at 5 a day", T.own_score_round_words(41, 5))
        self.assertIn("about 1 day at 50 a day", T.own_score_round_words(41, 50))
        self.assertIn("It is off", T.own_score_round_words(41, 0))


# ---------------------------------------------------------------- the search
def show(files, eps=1, **kw):
    """one monitored series, and its episodes: `eps` for each file, numbered 1000 + ..."""
    seasons = sorted({f["seasonNumber"] for f in files})
    it = dict(movie(1), seasons=[{"seasonNumber": s, "monitored": True} for s in seasons], tvdbId=5, **kw)
    out = []
    for f in files:
        for _ in range(eps):
            out.append({"id": 1000 + len(out), "seriesId": 1, "seasonNumber": f["seasonNumber"], "monitored": True,
                        "hasFile": True, "episodeFileId": f["id"], "airDateUtc": iso(NOW - 900 * DAY)})
    return [it], out


def efile(i, score, sn=1):
    return dict(mfile(i, score, NOW - (400 + i) * DAY), seriesId=1, seasonNumber=sn, movieId=None)


class Search(OwnBase):
    LIBS = {"radarr": "radarr-own", "sonarr": "sonarr-own"}

    def sw(self, arr, under=1600, lanes=5, **kw):
        return dict({"own_score_under": {next(iter(self.lib(arr))): under}, "lanes": {"own_score": lanes}}, **kw)

    def plan_(self, arr, sw=None, meta=None, now_ts=NOW, include_off=False, name=None):
        with RV_quiet():
            plan = T.sweep_plan(self.model, self.lib(arr, name), self.sw(arr) if sw is None else sw, meta if meta is not None else {}, {},
                                now_ts=now_ts, include_off=include_off)
        self.assertEqual(arr.sent, [])
        return plan

    def own(self, arr, *a, **kw):
        return self.plan_(arr, *a, **kw).get("own_score") or []

    def movies(self, scores, **kw):
        return OwnArr("radarr", [movie(i) for i in range(1, len(scores) + 1)],
                      [mfile(i, s) for i, s in enumerate(scores, 1)],
                      history=[r for i, s in enumerate(scores, 1) for r in grab(i, s)], **kw)

    def season(self, scores, grabbed=None, eps=1, **kw):
        files = [efile(i, s) for i, s in enumerate(scores, 1)]
        items, episodes = show(files, eps, **kw)
        hist = []
        for i, s in enumerate(scores, 1):
            hist += grab(1, (grabbed or {}).get(i, s), at=NOW - (400 + i) * DAY, item="seriesId", fid=100 + i,
                         release=f"Plain.S01E0{i}-GRP")
        return OwnArr("sonarr", items, files, episodes=episodes, history=hist)

    def test_the_lowest_score_first_and_only_under_the_number(self):
        rows = self.own(self.movies([900, 1600, 0, 1599]))
        self.assertEqual([(r["id"], r["score"], r["skip"]) for r in rows], [(3, 0, ""), (1, 900, ""), (4, 1599, "")])

    def test_a_profile_on_its_way_out_is_left_alone(self):
        """1.2.11 (L6-8): L2-5 in this search, both apps"""
        for arr in (self.movies([0]), self.season([0])):
            inst = self.model.c["instances"][next(iter(self.lib(arr)))]
            self.assertEqual([r["id"] for r in self.own(arr)], [1], arr.app)
            inst["delete_profiles"] = ["Mine"]
            self.assertEqual(self.own(arr), [], arr.app)
            inst["delete_profiles"] = ["Another"]
            self.assertEqual([r["id"] for r in self.own(arr)], [1], arr.app)

    def test_a_number_and_a_daily_limit_are_both_needed(self):
        arr = self.movies([0])
        n = self.LIB
        for sw in ({}, {"own_score_under": {n: 1600}}, {"own_score_under": {n: 1600}, "lanes": {"own_score": 0}},
                   {"own_score_under": {n: 1600}, "lanes": {"own_score": None}}, {"lanes": {"own_score": 5}}):
            self.assertEqual(self.own(arr, sw), [], sw)
        off = self.own(arr, {"own_score_under": {n: 1600}}, include_off=True)         # the preview lists it as off
        self.assertTrue(off[0]["skip"].startswith("off until"))
        self.assertNotIn("own_score", self.plan_(arr, {"lanes": {"own_score": 5}}, include_off=True))

    def test_no_daily_limit_is_refused_and_means_off(self):
        with self.assertRaisesRegex(T.Abort, "always needs a number"):
            T.sweep_extras_check({"sweep": {"lanes": {"own_score": None}}})
        T.sweep_extras_check({"sweep": {"lanes": {"own_score": 5, "x264": None}}})
        self.assertEqual(T.sweep_lanes({"lanes": {"own_score": None}})["own_score"], 0)
        self.assertIsNone(T.sweep_lanes({"lanes": {"x264": None}})["x264"])
        self.assertIn("It is off", T.own_score_round_words(41, None))
        sw = {"lanes": {"own_score": None, "language": None}}
        self.assertEqual((S.sweep_lane_now(sw, "own_score"), S.sweep_lane_now(sw, "language")), (0, None))
        h = S.own_score_cell(sw, libs=[self.LIB])
        self.assertIn("Blank or 0: off.", h)
        self.assertNotIn("no daily limit", h)

    def test_a_search_by_episode_costs_one_for_each(self):
        arr = self.season([0, 0])
        r = self.own(arr)[0]
        self.assertEqual((len(r["episodes"]), T.search_cost(self.model, arr, "sonarr", r)), (2, 2))
        self.assertEqual(T.search_cost(self.model, arr, "sonarr", dict(r, episodes=r["episodes"][:1])), 1)

    def test_never_a_managed_or_an_unlisted_read_only_library(self):
        arr = self.movies([0])
        for name, prot, want in (("radarr", [], []), ("radarr-archive", [], []),
                                 ("radarr-archive", ["radarr-archive"], [1])):
            self.model.c["sweep"] = sw = {"own_score_under": {name: 1600}, "lanes": {"own_score": 5},
                                          "protected_libraries": prot}
            with RV_quiet():
                rows = T.own_score_targets(self.model, self.lib(arr, name), sw, {}, None, NOW)
            self.assertEqual([r["id"] for r in rows], want, (name, prot))

    def test_todays_kinds_plan_the_same_as_before(self):
        clients = {k: v for k, v in self.clients.items()}
        with RV_quiet():
            a = T.sweep_plan(self.model, clients, {}, {}, {}, now_ts=NOW)
            b = T.sweep_plan(self.model, clients, {"own_score_under": {"radarr": 9999}, "lanes": {"own_score": 5}}, {}, {},
                             now_ts=NOW)
        self.assertNotIn("own_score", a)
        self.assertEqual(b.pop("own_score"), [])
        self.assertEqual(a, b)

    def test_a_held_file_is_listed_with_its_reason(self):
        arr = OwnArr("radarr", [movie(1)], [mfile(1, 0)], history=grab(1, 900))
        r = self.own(arr)[0]
        self.assertEqual(r["guard"], "grabbed")
        self.assertIn("the same release would come in again", r["skip"])
        arr.naming["standardMovieFormat"] = "{Movie Title}"
        self.assertEqual(self.own(arr), [])                         # a whole library's reason: no row a file

    def test_two_episodes_by_id_more_as_a_season(self):
        two = self.own(self.season([0, 0, 1700, 1700]))[0]
        self.assertEqual(two["episodes"], [1000, 1001])
        arr = self.season([0, 0, 0, 1700])
        r = self.own(arr)[0]
        self.assertEqual(r["episodes"], [1000, 1001, 1002])
        with RV_quiet():
            T.search_target(self.model, arr, "sonarr", r, {})
            T.search_target(self.model, arr, "sonarr", two, {})
        self.assertEqual([b for _p, b in arr.sent], [{"name": "SeasonSearch", "seriesId": 1, "seasonNumber": 1},
                                                     {"name": "EpisodeSearch", "episodeIds": [1000, 1001]}])

    def test_a_season_with_a_held_file_is_never_searched_whole(self):
        """a season search would bring the held file's release in again"""
        arr = self.season([0, 0, 0, 0], grabbed={4: 900})
        arr.episodes[0]["lastSearchTime"] = iso(NOW - 40 * DAY)
        r = self.own(arr)[0]
        self.assertEqual((r["episodes"], r.get("guard")), ([1001, 1002], None))         # the longest ago first
        self.assertNotIn(1003, r["episodes"])
        arr = self.season([0, 0, 0, 1700], grabbed={4: 9000})      # also a held file above the number
        self.assertEqual(len(self.own(arr)[0]["episodes"]), 2)

    def test_an_unmonitored_episode_is_never_searched(self):
        arr = self.season([0, 0])
        arr.episodes[0]["monitored"] = False
        self.assertEqual(self.own(arr)[0]["episodes"], [1001])
        arr.episodes[1]["monitored"] = False
        self.assertEqual(self.own(arr), [])

    def test_an_anime_season_costs_a_search_an_episode(self):
        arr = self.season([0, 0, 0, 0], seriesType="anime")
        arr.version = "4.0.20"
        self.assertEqual(T.search_cost(self.model, arr, "sonarr", self.own(arr)[0]), 5)

    def test_a_held_row_leaves_the_fix_kinds_their_turn(self):
        arr = OwnArr("radarr", [movie(1)], [mfile(1, 0)], history=grab(1, 900))
        fix = {"instance": self.LIB, "app": "radarr", "id": 1, "title": "Plain Title 1", "season": "", "lane": "badfile",
               "gain": 0, "gbh": 0, "score": 0, "last_search": None, "path": None, "reason": "x", "file_ids": [101]}
        sw = self.sw(arr)
        sw["lanes"]["badfile"] = 2
        with mock.patch("arrtool.fix_lane_targets", return_value=([fix], [])):
            self.assertEqual([r["id"] for r in self.plan_(arr, sw)["badfile"]], [1])

    # ------------------------------------------------ rounds (rule 4) and a file's first search (rule 3)
    def searched(self, arr, meta, now_ts):
        """a plan, then what the sweep keeps after its first row's search went out"""
        r = self.own(arr, meta=meta, now_ts=now_ts)[0]
        self.assertEqual(r["skip"], "")
        T.own_score_note(meta.setdefault(T.season_key(r), {}), r, now_ts)
        return r

    def came(self, arr, i, score, at, fid):
        """another copy came in, scoring what its release scored"""
        arr.files = [f for f in arr.files if f["movieId"] != i] + [mfile(i, score, at, id=fid)]
        arr.history += grab(i, score, at, fid=fid)

    def test_two_rounds_without_gain_stop_it_until_the_owner_lets_it(self):
        arr, meta, key = self.movies([100]), {}, f"{self.LIB}:1:"
        self.searched(arr, meta, NOW)
        self.came(arr, 1, 100, NOW + DAY, 501)
        t = NOW + 40 * DAY
        r = self.own(arr, meta=meta, now_ts=t)[0]
        self.assertEqual((r["guard"], meta[key]["own"]["rounds"]), ("gained", 1))
        self.assertIn("rests until", r["skip"])
        t += 91 * DAY
        self.searched(arr, meta, t)                                                  # 90 days later: once more
        self.came(arr, 1, 90, t + DAY, 502)
        t += 40 * DAY
        r = self.own(arr, meta=meta, now_ts=t)[0]
        self.assertIn("off until you press Stop skipping", r["skip"])
        self.assertEqual(self.own(arr, meta=meta, now_ts=t + 4000 * DAY)[0]["guard"], "gained")
        T.sweep_change_apply(meta, {"key": key, "set": {"next": 0}, "wake": True, "wake_own": True})
        self.assertEqual(self.own(arr, meta=meta, now_ts=t)[0]["skip"], "")

    def test_a_round_that_gained_starts_the_count_again(self):
        arr, meta, key = self.movies([100]), {}, f"{self.LIB}:1:"
        self.searched(arr, meta, NOW)
        meta[key]["own"]["rounds"] = 1
        self.came(arr, 1, 101, NOW + DAY, 501)
        self.assertEqual(self.own(arr, meta=meta, now_ts=NOW + 40 * DAY)[0]["skip"], "")
        self.assertEqual(meta[key]["own"]["rounds"], 0)

    def test_a_search_still_open_or_that_brought_nothing_is_no_round(self):
        arr, meta, key = self.movies([100]), {}, f"{self.LIB}:1:"
        self.searched(arr, meta, NOW)
        self.own(arr, meta=meta, now_ts=NOW + 40 * DAY)
        self.assertNotIn("rounds", meta[key]["own"])
        self.came(arr, 1, 100, NOW + DAY, 501)
        meta[key]["pending"] = NOW
        self.own(arr, meta=meta, now_ts=NOW + 40 * DAY)
        self.assertNotIn("rounds", meta[key]["own"])

    def test_a_file_with_no_history_gets_one_search(self):
        arr, meta = self.movies([100]), {}
        arr.history = []
        r = self.searched(arr, meta, NOW)
        self.assertEqual(r["own_once"], [101])
        r = self.own(arr, meta=meta, now_ts=NOW + 400 * DAY)[0]
        self.assertEqual(r["guard"], "once")
        self.came(arr, 1, 200, NOW + DAY, 501)                                       # its next copy has a history
        self.assertEqual(self.own(arr, meta=meta, now_ts=NOW + 400 * DAY)[0]["skip"], "")

    # ------------------------------------------------ the run
    def run_sweep(self, scores, lanes=5, arr=None, **kw):
        arr = self.disney = arr or self.movies(scores, **kw)
        arr.version = "6.4.4"
        self.clients["radarr-archive"] = (arr, "radarr", "6.4.4")
        self.model.c["sweep"] = {"protected_libraries": ["radarr-archive"], "own_score_under": {"radarr-archive": 1600},
                                 "lanes": {"own_score": lanes, "cutoff": 0, "missing": 0}, "repair_imports": False}
        with mock.patch("arrtool.sweep_guards", return_value=""), mock.patch("arrtool.queued_targets", return_value=set()), \
                mock.patch("arrtool.repair_quality_recent", return_value=(0, 0)):
            rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, only=["radarr-archive"])
        self.assertEqual(rc, 0, out)
        return arr, out

    def test_the_run_sends_only_the_search_and_keeps_what_it_searched(self):
        arr, out = self.run_sweep([1700, 40])
        self.assertEqual(arr.sent, [("/command", {"name": "MoviesSearch", "movieIds": [2]})], out)
        meta = T.load_meta(self.model)
        self.assertEqual(meta["radarr-archive:2:"]["own"]["files"], {"": [102, 40]})
        self.assertEqual(T.lane_count_today(meta, "own_score"), 1)

    def test_a_round_without_gain_is_kept_when_nothing_is_searched(self):
        """seen on a real Radarr: it was judged again at each run, so its 90 days never ended"""
        arr, _out = self.run_sweep([40])
        meta = T.load_meta(self.model)
        meta["radarr-archive:1:"]["pending"] = None
        T.save_meta(self.model, meta)
        self.came(arr, 1, 40, time.time() - 5, 501)
        arr.sent = []
        self.run_sweep(None, arr=arr)
        own = T.load_meta(self.model)["radarr-archive:1:"]["own"]
        self.assertEqual((arr.sent, own["rounds"]), ([], 1))
        with mock.patch("arrtool.OWN_REST_DAYS", 1):
            self.run_sweep(None, arr=arr)
        self.assertEqual(T.load_meta(self.model)["radarr-archive:1:"]["own"]["next"], own["next"])

    def test_the_daily_limit_holds_the_run(self):
        self.assertEqual(len(self.run_sweep([0, 1, 2, 3], lanes=2)[0].sent), 2)
        T.save_meta(self.model, {})
        self.assertEqual(self.run_sweep([0, 1, 2, 3], lanes=0)[0].sent, [])

    def test_the_run_checks_the_library_again_before_each_search(self):
        real, keep = T.sweep_plan, {}

        def plan(*args, **kw):
            """a plan with rows for a library that lost its number since"""
            out = real(*args, **kw)
            keep["rows"] = [r for r in out["own_score"] if not r["skip"]]
            args[2]["own_score_under"] = {}
            return out
        with mock.patch("arrtool.sweep_plan", plan):
            arr, _out = self.run_sweep([40])
        self.assertEqual(len(keep["rows"]), 1)
        self.assertEqual(arr.sent, [])

    def test_a_search_that_brought_a_lower_file_is_not_an_upgrade(self):
        arr = self.movies([100])
        h = {"id": 1, "season": "", "was": 100}
        self.assertFalse(T.own_score_gained(arr, "radarr", h))
        arr.files[0]["customFormatScore"] = 101
        self.assertTrue(T.own_score_gained(arr, "radarr", h))
        arr.files = None
        self.assertFalse(T.own_score_gained(arr, "radarr", h))

    def test_why_not_says_it(self):
        arr = self.movies([40])
        arr.version = "6.4.4"
        n = "radarr-archive"
        self.model.c["sweep"] = {"protected_libraries": [n], "own_score_under": {n: 1600}, "lanes": {"own_score": 5}}
        with RV_quiet():
            t = T.why_not(self.model, {n: (arr, "radarr", "6.4.4")}, "Plain Title 1", now_ts=NOW)["titles"][0]
        self.assertIn("files that score under your number (1,600)", t["verdict"])
        self.assertIn("scores 40, under your number 1,600: it waits for its turn", t["notes"])
        self.assertIn("your number (1,600)", S.why_off_list_words(t))

    def test_the_searched_requests_are_the_read_only_librarys_own(self):
        """the gate that lets a Read only library search is unchanged: no command this kind sends needs more"""
        got = hashlib.sha256(inspect.getsource(T.Client._sweep_search_write).encode()).hexdigest()[:16]
        self.assertEqual(got, "4b27a68c7127533f")


# ---------------------------------------------------------------- who may set it
class Switches(OwnBase):
    def test_the_config_check(self):
        for bad in ([], {"radarr-4k": "1600"}, {"radarr-4k": 1.5}, {"radarr-4k": True}, {"a/b": 1}, {"radarr-4k": 10 ** 7}):
            with self.assertRaisesRegex(T.Abort, "own_score_under"):
                T.own_score_check({"own_score_under": bad})
        T.own_score_check({"own_score_under": {"radarr-4k": 1600, "_why": "mine", "anime": -50}})
        self.assertIn("own_score_under", T.KNOWN_SWEEP_KEYS)
        self.assertEqual(T.sweep_lanes({})["own_score"], 0)

    def test_an_import_and_use_recommended_never_set_it(self):
        with self.assertRaises(AssertionError):
            T.ImportResult("huntarr", self.model).put("sweep", "lanes", {"missing": 2, "own_score": 1}, "x")
        with self.assertRaises(AssertionError):
            T.ImportResult("huntarr", self.model).put("sweep", "own_score_under", {"radarr-own": 1}, "x")
        rep = {"fix_lanes": {L: {"targets": 9} for L in T.FIX_LANES}, "own_score": {"a": {"steps": [{"under": 5, "files": 9}]}}}
        self.assertEqual(set(S.lanes_recommended(rep, {})), set(T.FIX_LANES))
        self.assertNotIn("own_score", S.SWEEP_FIX_LANES)

    CFG = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-own": {"app": "radarr", "mode": "addon"},
                         "sonarr-ro": {"app": "sonarr", "mode": "protect"}, "listed": {"app": "sonarr", "mode": "protect"}},
           "sweep": {"protected_libraries": ["listed"]}, "service": {"jobs": {"sweep": {"enabled": True}}}}

    def test_the_schedule_fields(self):
        self.assertEqual(S.own_score_libraries(self.CFG), ["listed", "radarr-own"])
        f = {"os_shown": "1", "ln_shown": "1", "os_radarr-own": "1600", "os_listed": "", "os_radarr": "5", "ln_own_score": "3",
             "en_sweep": "on"}
        self.assertEqual(S.sweep_pace_form(f, self.CFG), {"own_score_under": {"radarr-own": 1600}})
        self.assertEqual(S.sweep_lanes_form(f, self.CFG), {"own_score": 3})
        self.assertEqual([k for k, _ in S.schedule_turning_on(f, self.CFG)], ["sweep.own_score_under", "sweep.lanes.own_score"])
        for bad in ("1.5", "x", "1,600", "99999999", "1600\n1"):
            with self.assertRaises(S.ScheduleFieldError):
                S.sweep_pace_form(dict(f, **{"os_radarr-own": bad}), self.CFG)

    def test_more_files_asks_first_fewer_does_not(self):
        cfg = copy.deepcopy(self.CFG)
        cfg["sweep"].update(own_score_under={"radarr-own": 1000, "_why": "mine"}, lanes={"own_score": 3})
        f = {"os_shown": "1", "ln_shown": "1", "ln_own_score": "3", "en_sweep": "on"}
        keys = lambda v: [k for k, _ in S.schedule_turning_on(dict(f, **{"os_radarr-own": v}), cfg)]  # noqa: E731
        self.assertEqual((keys("1001"), keys("1000"), keys("999"), keys("")), (["sweep.own_score_under"], [], [], []))
        self.assertEqual(S.sweep_pace_form(dict(f, **{"os_radarr-own": ""}), cfg), {"own_score_under": {"_why": "mine"}})
        # a form without the fields (no library it may search, an older page) leaves both as they are
        self.assertEqual((S.sweep_pace_form({"ln_shown": "1"}, cfg), S.sweep_lanes_form({"ln_shown": "1"}, cfg)), ({}, {}))

    def test_a_roll_back_that_turns_it_on_asks_too(self):
        new = copy.deepcopy(self.CFG)
        new["sweep"].update(own_score_under={"radarr-own": 1000}, lanes={"own_score": 3})
        self.assertEqual([k for k, _l, _d in S.writers_turned_on(self.CFG, new)],
                         ["sweep.own_score_under", "sweep.lanes.own_score"])
        self.assertEqual(S.writers_turned_on(new, self.CFG), [])
        h = S.schedule_danger_text([(k, x) for k, x, _d in S.writers_turned_on(self.CFG, new)])
        self.assertIn("except the ones you listed", h)
        self.assertIn("nothing is deleted", h)

    def test_the_cell_shows_the_counts_beside_the_number(self):
        rep = {"own_score": {"radarr-own": {"steps": [{"under": 500, "files": 41, "held": 2, "searches": 39}], "mine": None}}}
        h = S.sweep_pace_cell(self.CFG["sweep"], None, {"own_libs": ["radarr-own"], "counts": rep})
        self.assertIn("name='os_radarr-own'", h)
        self.assertIn("under 500: 41 files, 2 held", h)
        self.assertNotIn("os_shown", S.sweep_pace_cell({}, None, {"own_libs": []}))
        self.assertIn("radarr-own: search files that score under 1,000",
                      S.schedule_saved_words({}, {"sweep": {"own_score_under": {"radarr-own": 1000}}}))
        self.assertEqual(S.config_key_name("sweep.own_score_under.radarr-own"),
                         "Upgrade search: search files that score under, in radarr-own")


class Page(OwnBase):
    def test_the_section_says_the_counts_and_escapes(self):
        arr = OwnArr("radarr", [movie(1, title="<b>Plain</b>"), movie(2)], [mfile(1, 0), mfile(2, 1700)],
                     history=grab(1, 0) + grab(2, 1700, source="InteractiveSearch"))
        rep = {"at": "2026-12-25T05:45:00", "lanes": {}, "own_score": self.report(arr)}
        h = S.render_own_scores(rep)
        self.assertIn("&lt;b&gt;Plain", h)
        self.assertNotIn("<b>Plain", h)
        self.assertNotIn("<form", h)
        self.assertIn("id=own-scores", S.render_search(rep))

    def test_an_older_or_damaged_report_shows_nothing(self):
        for own in (None, [], {}, "x"):
            self.assertEqual(S.render_own_scores({"own_score": own}), "")
        for v in ({"error": "HTTP 500"}, {}, {"steps": 3}, {"steps": [None, {"under": "x"}, {"under": 1, "why": 4, "titles": 2}]}):
            S.render_own_scores({"lanes": [], "own_score": {"a": v}})


if __name__ == "__main__":
    unittest.main()
