"""Search by the owner's own scores (own_score, 1.2.0): which libraries it may look at, the counts, and every rule that
stops the same release from coming in again and again. Offline.
Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, time, unittest, urllib.parse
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
            return copy.deepcopy(self.history)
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
    """the history of one file: the grab's row and the import's"""
    dl, rel = f"DL{i}-{at}", release or f"Plain.Title.{i}-GRP"
    base = {item: i, "downloadId": dl, "sourceTitle": rel}
    n = int(at) % 10 ** 6 * 1000 + i * 2
    return [dict(base, id=n, eventType="grabbed", date=iso(at - 60),
                 data={"customFormatScore": str(score), "releaseSource": source}),
            dict(base, id=n + 1, eventType="downloadFolderImported", date=iso(at),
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
        c = self.report(arr, {"skip_keep": True, "own_score_under": {n: 1600}})[n]["mine"]
        self.assertEqual([t["id"] for t in c["titles"]], [3])

    def test_a_library_that_does_not_answer_is_said_never_a_zero(self):
        arr = self.arr()
        arr.items = None
        self.assertIn("error", self.report(arr)[self.LIB])

    def test_how_long_a_round_takes(self):
        self.assertIn("about 9 days at 5 a day", T.own_score_round_words(41, 5))
        self.assertIn("about 1 day at 50 a day", T.own_score_round_words(41, 50))
        self.assertIn("It is off", T.own_score_round_words(41, 0))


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
