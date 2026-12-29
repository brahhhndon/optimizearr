"""Group 3 sweep features: include/exclude tags, a release grace period, approved Seerr requests first, the missing
and cutoff lanes on add-on libraries, and imports per search for each lane. Offline.
Run: python3 -m unittest discover -s tests -v"""
import io, os, sys, time, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

SW = {"skip_keep": True, "skip_specials": True}


def iso(days_ago):
    return T.utc_from_ts(time.time() - days_ago * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")


def movie(i, tags=(), **kw):
    return dict({"id": i, "title": f"Plain Title {i}", "isAvailable": True, "tags": list(tags), "tmdbId": 100 + i}, **kw)


class Quiet:
    def __enter__(self):
        self.buf = io.StringIO()
        self._r = redirect_stdout(self.buf)
        self._r.__enter__()
        return self.buf

    def __exit__(self, *a):
        return self._r.__exit__(*a)


class Tags(RV.Base):
    def setUp(self):
        super().setUp()
        self.radarr.tag = [{"id": 1, "label": "NoSearch"}, {"id": 2, "label": "kids"}]
        self.radarr.wanted_missing_records = [movie(1), movie(2, [1]), movie(3, [2]), movie(4, [1, 2])]

    def ids(self, sw):
        with Quiet():
            return sorted(r["id"] for r in T.wanted_targets(self.model, {"radarr": self.clients["radarr"]},
                                                              dict(SW, **sw), "missing"))

    def test_none_set_searches_all(self):
        self.assertEqual(self.ids({}), [1, 2, 3, 4])

    def test_exclude_label_any_case(self):
        self.assertEqual(self.ids({"exclude_tags": ["nosearch"]}), [1, 3])

    def test_include_only(self):
        self.assertEqual(self.ids({"include_tags": ["KIDS"]}), [3, 4])

    def test_exclude_wins_over_include(self):
        self.assertEqual(self.ids({"include_tags": ["kids"], "exclude_tags": ["nosearch"]}), [3])

    def test_unknown_include_label_searches_nothing(self):
        self.assertEqual(self.ids({"include_tags": ["nope"]}), [])

    def test_unreadable_tags_skip_the_library(self):
        orig = self.radarr.get

        def get(path, _o=orig):
            if path == "/tag":
                raise OSError("down")
            return _o(path)
        self.radarr.get = get
        with Quiet() as buf:
            rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]},
                                    dict(SW, exclude_tags=["nosearch"]), "missing")
        self.assertEqual(rows, [])
        self.assertIn("tags were not read", buf.getvalue())

    def test_tags_not_read_when_unset(self):
        calls = []
        orig = self.radarr.get

        def get(path, _o=orig):
            calls.append(path)
            return _o(path)
        self.radarr.get = get
        self.ids({})
        self.assertNotIn("/tag", calls)

    def test_tag_skip(self):
        self.assertEqual(T.tag_skip([1], (None, {1})), "it has a tag in sweep.exclude_tags")
        self.assertIn("none of the tags", T.tag_skip([], ({2}, set())))
        self.assertEqual(T.tag_skip([2], ({2}, set())), "")

    def test_item_targets_notes_the_tag(self):
        self.radarr.items[0]["tags"] = [1]
        ctx = T.sweep_context(self.model, "radarr", self.radarr, "radarr", dict(SW, exclude_tags=["nosearch"]),
                              self.radarr.items)
        notes = []
        rows, _ = T.item_targets(self.model, "radarr", self.radarr, "radarr", self.radarr.items[0], ctx, notes)
        self.assertEqual(rows, [])
        self.assertIn("it has a tag in sweep.exclude_tags", notes)


class Grace(RV.Base):
    def test_movie_released_recently_waits(self):
        self.radarr.wanted_missing_records = [movie(1, digitalRelease=iso(2)), movie(2, digitalRelease=iso(30)),
                                              movie(3, inCinemas=iso(1)), movie(4)]
        with Quiet() as buf:
            rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]},
                                    dict(SW, release_grace_days=7), "missing")
        self.assertEqual(sorted(r["id"] for r in rows), [2, 4])
        self.assertIn("2 record(s) released in the last 7 day(s)", buf.getvalue())

    def test_first_of_digital_and_physical(self):
        rec = {"digitalRelease": iso(20), "physicalRelease": iso(1), "inCinemas": iso(1)}
        self.assertLess(T.release_ts(rec, "radarr"), time.time() - 19 * 86400)

    def test_cutoff_lane_ignores_grace(self):
        self.radarr.wanted_cutoff_records = [movie(1, digitalRelease=iso(1))]
        with Quiet():
            rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]},
                                    dict(SW, release_grace_days=7), "cutoff")
        self.assertEqual([r["id"] for r in rows], [1])

    def test_episode_air_date(self):
        self.assertIsNone(T.release_ts({}, "sonarr"))
        self.assertTrue(T.release_ts({"airDateUtc": iso(3)}, "sonarr"))


class SeerrFirst(unittest.TestCase):
    def test_requested_rows_move_up_stably(self):
        rows = [{"app": "radarr", "tmdb": 1, "t": "a"}, {"app": "radarr", "tmdb": 2, "t": "b"},
                {"app": "sonarr", "tvdb": 9, "t": "c"}, {"app": "sonarr", "tmdb": 7, "t": "d"}]
        out = T.requested_first(rows, {("movie", 2), ("tv", 9), ("tvtmdb", 7)})
        self.assertEqual([r["t"] for r in out], ["b", "c", "d", "a"])
        self.assertTrue(out[0]["requested"])

    def test_no_seerr_keeps_order(self):
        rows = [{"app": "radarr", "tmdb": 1}, {"app": "radarr", "tmdb": 2}]
        self.assertEqual(T.requested_first(rows, None), rows)

    def test_unconfigured_or_unreadable_is_none(self):
        m = type("M", (), {"c": {}})()
        self.assertIsNone(T.seerr_approved(m))
        m.c = {"seerr": {"url": "http://127.0.0.1:9", "api_key_env": "NO_SUCH_KEY_ENV_G3B", "timeout": 1}}
        with Quiet():
            self.assertIsNone(T.seerr_approved(m))

    def test_only_approved(self):
        reqs = [{"status": 2, "type": "movie", "media": {"tmdbId": 5}},
                {"status": 1, "type": "movie", "media": {"tmdbId": 6}},
                {"status": 2, "type": "tv", "media": {"tvdbId": 8, "tmdbId": 80}}]
        orig = T.seerr_requests, T.SideClient
        T.seerr_requests = lambda sc, days, now_ts=None: reqs
        T.SideClient = lambda *a, **k: object()
        try:
            got = T.seerr_approved(type("M", (), {"c": {"seerr": {"url": "x"}}})())
        finally:
            T.seerr_requests, T.SideClient = orig
        self.assertEqual(got, {("movie", 5), ("tv", 8), ("tvtmdb", 80)})


class AddonLanes(RV.Base):
    def test_addon_library_gets_missing(self):
        self.model.c["instances"]["radarr"]["mode"] = "addon"
        self.radarr.wanted_missing_records = [movie(1)]
        with Quiet():
            rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW), "missing")
        self.assertEqual([r["id"] for r in rows], [1])

    def test_protect_never(self):
        orig = self.model.protected
        self.model.protected = lambda n: True
        try:
            self.radarr.wanted_missing_records = [movie(1)]
            with Quiet():
                rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW), "missing")
        finally:
            self.model.protected = orig
        self.assertEqual(rows, [])

    def test_addon_gets_no_x264_lane(self):
        self.model.c["instances"]["radarr"]["mode"] = "addon"
        with Quiet():
            rows = T.sweep_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW))
        self.assertEqual(rows, [])


class LaneYield(unittest.TestCase):
    def test_per_lane_counts_and_suggestion(self):
        hist = [{"instance": "r", "id": i, "season": "", "lane": "missing", "at": "2026-01-01T00:00:00"}
                for i in range(60)]
        hist += [{"instance": "r", "id": 1000 + i, "season": "", "lane": "x264", "at": "2026-01-01T00:00:00",
                  "result": "grabbed"} for i in range(5)]
        rows = [{"change": "new", "instance": "r", "item": 1000 + i, "season": "", "date": "2026-01-02T00:00:00"}
                for i in range(5)]
        y = T.sweep_yield(rows, hist)
        self.assertEqual(y["lanes"]["missing"]["searches"], 60)
        self.assertEqual(y["lanes"]["missing"]["earned"], 0)
        self.assertIn("lower this lane's cap", y["lanes"]["missing"]["suggest"])
        self.assertEqual(y["lanes"]["x264"]["earned"], 5)
        self.assertEqual(y["lanes"]["x264"]["suggest"], "")            # under 50 searches: says nothing

    def test_what_the_rss_feed_brought_is_not_the_searchs(self):
        """1.3.0 (M3-1): every import in the days after a search was counted for it"""
        hist = [{"instance": "r", "id": 1, "season": "", "lane": "x264", "at": "2026-01-01T00:00:00", "result": "searched"},
                {"instance": "r", "id": 2, "season": "", "lane": "x264", "at": "2026-01-01T00:00:00", "result": "grabbed"}]

        def rows(src, item=1):
            r = {"change": "up", "instance": "r", "item": item, "key": item, "season": "", "date": "2026-01-02T00:00:00Z",
                 "old_size": 9e9, "size": 2e9}
            return [dict(r, source=src) if src else r]
        for item, src, n in ((1, None, 1), (1, "Search", 1), (1, "UserInvokedSearch", 1), (1, "Rss", 0), (1, "InteractiveSearch", 0),
                             (2, "InteractiveSearch", 1), (2, "Rss", 0), (2, None, 1)):
            y = T.sweep_yield(rows(src, item), hist)
            self.assertEqual((y["upgrades"], y["lanes"]["x264"]["worked"], y["saved"]), (n, n, n * 7e9), (item, src))
        many = rows("Rss") + rows("Search") + rows("InteractiveSearch", 2) + rows("InteractiveSearch", 3) + rows(None) + rows("ReleasePush")
        self.assertEqual(T.upgrades_by(many, T.sweep_yield(many, hist)["earned"][1:2]), {"rss": 1, "search": 2, "hand": 1, "other": 2})

    def test_good_lane(self):
        self.assertIn("raise its cap", T.lane_suggestion({"searches": 50, "worked": 20}))

    def test_a_season_search_counts_once(self):
        # one season search that brought 20 episodes in is 1 search that worked, never 20
        hist = [{"instance": "s", "id": i, "season": 1, "lane": "cutoff", "at": "2026-01-01T00:00:00"} for i in range(60)]
        rows = [{"change": "up", "instance": "s", "item": 0, "season": 1, "key": e, "date": "2026-01-02T00:00:00",
                 "old_size": 2e9, "size": 1e9} for e in range(20)]
        v = T.sweep_yield(rows, hist)["lanes"]["cutoff"]
        self.assertEqual((v["searches"], v["earned"], v["worked"]), (60, 20, 1))
        self.assertIn("lower this lane's cap", v["suggest"])
        self.assertIn("led to an import", S.lane_suggest_words(v))
        self.assertEqual(S.lane_suggest_words({k: x for k, x in v.items() if k != "worked"}), "")     # an older report


if __name__ == "__main__":
    unittest.main()
