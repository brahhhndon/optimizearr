"""1.1.1: the upgrade search never makes a library worse than the owner chose. The until score in every lane (a hard
skip, never b = min(b, cutoff)), custom tiers in the best tier, the guards (block-scored, hand-picked, score drift,
compact collection, history not read), the cutoff lane's guards, spent lanes parked (not dropped) in a long CLI run,
and sweep --preview's search order and held counts (printed and in state/sweep-preview.json). Offline.
Run: python3 -m unittest tests.test_sweep_guards -v"""
import collections, io, json, os, sys, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_sweep_batch_checks as SB  # noqa: E402

SW = {"skip_keep": True, "skip_specials": True}
ADDED = "2026-11-14T10:00:00Z"


def iso(ts):
    return T.utc_from_ts(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def grab(hid, item, dl, score, source, date="2026-11-14T09:00:00Z", app="radarr"):
    r = {"id": hid, "eventType": "grabbed", "date": date, "downloadId": dl,
         "data": {"customFormatScore": str(score), "releaseSource": source}}
    r["movieId" if app == "radarr" else "seriesId"] = item
    return r


def imported(hid, item, dl, score=None, date=ADDED, app="radarr", episode=None):
    r = {"id": hid, "eventType": "downloadFolderImported", "date": date, "downloadId": dl,
         "data": {} if score is None else {"customFormatScore": str(score)}}
    r["movieId" if app == "radarr" else "seriesId"] = item
    if episode:
        r["episodeId"] = episode
    return r


class _Radarr(RV.Base):
    """the fixture's Radarr: Fast Five (1, x264) and Barbershop (3, x264) on '1080p', Hacksaw Ridge (2, x265) on the
    Lossless copy. Prof 5200 is the best tier; the until score is the fixture's 5600 unless a test sets it"""

    def setUp(self):
        super().setUp()
        self.R = T.Builder(self.model, "radarr").build()
        self.compact = self.R["tier_cf"]["compact"]
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                if fi["name"] == "x265 Prof":
                    fi["score"] = 5200
                if fi["name"] == self.compact:
                    fi["score"] = 600
        orig = self.radarr._scored_file
        # a file a test gave formats keeps them (MemArr would score it by the arr's formats)
        self.radarr._scored_file = lambda f: f if "customFormats" in f else orig(f)

    def movie_x265(self, mid, score, formats=(), group="Silence", added=ADDED):
        """movie mid's file becomes an x265 file scoring `score`, carrying `formats`"""
        f = next(f for f in self.radarr.files if f["movieId"] == mid)
        f.update(customFormatScore=score, customFormats=[{"name": n} for n in formats], releaseGroup=group,
                 dateAdded=added, mediaInfo=dict(f["mediaInfo"], videoCodec="x265"))
        return f

    def rows(self, **sw):
        return T.sweep_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW, **sw))

    def row(self, mid, **sw):
        rs = [r for r in self.rows(**sw) if r["id"] == mid]
        self.assertEqual(len(rs), 1, rs)
        return rs[0]


# ---------------------------------------------------------------- A5: the until score, custom tiers
class UntilScore(_Radarr):
    def test_cf_score_at_or_above_the_until_score_is_held(self):
        self.radarr.profiles[0]["cutoffFormatScore"] = 2200
        self.movie_x265(3, 2300)
        r = self.row(3)
        self.assertEqual((r["lane"], r["guard"]), ("cf_score", "until"))
        self.assertIn("until score (2,200)", r["guard_why"])
        self.assertTrue(T.plan_skip(r, {}, {}, set(), set(), SW, time.time()).startswith("held: "))

    def test_under_the_until_score_keeps_its_full_gain(self):
        """the trap: b = min(b, cutoff) would make 2200 - 1800 = 400, under the 500 minimum gain, and drop it"""
        self.radarr.profiles[0]["cutoffFormatScore"] = 2200
        self.movie_x265(3, 1800)
        r = self.row(3)
        self.assertEqual((r["lane"], r["gain"]), ("cf_score", 3400))
        self.assertNotIn("guard", r)

    def test_x264_lane_honors_the_until_score(self):
        self.radarr.profiles[0]["cutoffFormatScore"] = 1900
        f = next(f for f in self.radarr.files if f["movieId"] == 1)
        f.update(customFormatScore=1990)
        r = self.row(1)
        self.assertEqual((r["lane"], r["guard"]), ("x264", "until"))
        f.update(customFormatScore=1800)
        self.assertNotIn("guard", self.row(1))

    def test_best_tier_counts_custom_tiers(self):
        R = dict(self.R, custom_cf=["My rank"])
        prof = {"formatItems": [{"name": "x265 Prof", "score": 5200}, {"name": "My rank", "score": 6000}]}
        self.assertEqual(T._tier_best(prof, T.best_tier_names(R)), 6000)
        self.assertEqual(T._tier_best(prof, set(R["tier_cf"].values())), 5200)


# ---------------------------------------------------------------- the guards
class Guards(_Radarr):
    def test_block_scored_file_is_held(self):
        for fi in self.radarr.profiles[0]["formatItems"]:
            if fi["name"] == "x265 fallback":
                fi["score"] = -10000
        self.movie_x265(3, 600, ["x265 fallback"])
        self.assertEqual(self.row(3)["guard"], "blocked")
        self.assertNotIn("guard", self.row(3, respect_blocked=False))

    def test_a_block_scored_sdtv_dvd_or_xvid_file_is_not_held(self):
        """live preview 2026-12-19: SDTV/DVD XviD documentaries were held as 'maybe a false match'; the arr's own
        quality or the codec in the name makes the block certain, so the upgrade search may replace them"""
        for fi in self.radarr.profiles[0]["formatItems"]:
            if fi["name"] == "x265 fallback":
                fi["score"] = -10000
        f = self.movie_x265(3, 600, ["x265 fallback"])
        sd = {"quality": {"quality": {"id": 1, "name": "SDTV", "source": "tv", "resolution": 480}}}
        f.update(sd)
        self.assertNotIn("guard", self.row(3))
        f.update(quality={"quality": {"id": 2, "name": "DVD", "source": "dvd", "resolution": 480}})
        self.assertNotIn("guard", self.row(3))
        f.update(quality={"quality": {"id": 4, "name": "HDTV-720p", "source": "tv", "resolution": 720}},
                 relativePath="Katt Williams 9 Lives (2008) [SDTV][XviD].avi")
        self.assertNotIn("guard", self.row(3))
        f.update(relativePath="Hypnotic (2021) DVO Sub Rus [HDTV-720p][x264].mkv")   # a name match: maybe false
        self.assertEqual(self.row(3)["guard"], "blocked")

    def test_a_file_blocked_only_by_a_name_match_is_not_held(self):
        """owner's call 2026-12-20: a low-quality group (alfaHD) or a dub tag is the owner's to replace; a file that
        also carries a block the owner may have chosen (3D, Extras) is still held"""
        for fi in self.radarr.profiles[0]["formatItems"]:
            if fi["name"] == "x265 fallback":
                fi["score"] = -10000
        self.radarr.profiles[0]["formatItems"] += [{"format": 9001, "name": "LQ", "score": -10000},
                                                    {"format": 9002, "name": "Foreign dub (RU/UA)", "score": -10000},
                                                    {"format": 9003, "name": "3D (block)", "score": -10000}]
        f = self.movie_x265(3, 600, ["LQ"])
        self.assertNotIn("guard", self.row(3))
        f["customFormats"] = [{"id": 9002, "name": "Foreign dub (RU/UA)"}]
        self.assertNotIn("guard", self.row(3))
        f["customFormats"] = [{"id": 9001, "name": "LQ"}, {"id": 9003, "name": "3D (block)"}]
        self.assertEqual(self.row(3)["guard"], "blocked")
        f["customFormats"] = [{"id": 1, "name": "x265 fallback"}]
        self.assertEqual(self.row(3)["guard"], "blocked")

    def test_name_match_block(self):
        ps = {"LQ": -10000, "3D (block)": -10000, "Audio description": -10000, "x265 QxR": 3700}
        cf = lambda *n: {"customFormats": [{"name": x} for x in n]}  # noqa: E731
        self.assertTrue(T.name_match_block(cf("LQ", "x265 QxR"), ps))
        self.assertTrue(T.name_match_block(cf("Audio description"), ps))
        self.assertFalse(T.name_match_block(cf("LQ", "3D (block)"), ps))
        self.assertFalse(T.name_match_block(cf("x265 QxR"), ps))       # no block at all
        self.assertFalse(T.name_match_block({"customFormatScore": -10000}, ps))

    def test_certain_lq(self):
        q = lambda src, res: {"quality": {"quality": {"source": src, "resolution": res}}}  # noqa: E731
        self.assertTrue(T.certain_lq(q("television", 480)))         # Sonarr's SDTV
        self.assertFalse(T.certain_lq(q("television", 1080)))       # Sonarr's HDTV-1080p
        self.assertFalse(T.certain_lq(q("bluray", 576)))
        self.assertFalse(T.certain_lq(q("dvd", 0)))                 # no resolution: can't tell
        self.assertTrue(T.certain_lq({"sceneName": "Crude.2009.DVDRip.XviD-GRP"}))
        self.assertTrue(T.certain_lq({"relativePath": "Show_S01E01_DivX.avi"}))
        self.assertFalse(T.certain_lq({"relativePath": "Movie.Xvideo.2020.mkv"}))
        self.assertFalse(T.certain_lq({}))

    def test_interactive_search_is_hand_picked(self):
        self.movie_x265(3, 600)
        self.radarr.history = [grab(1, 3, "ABC", 600, "InteractiveSearch"), imported(2, 3, "abc")]
        r = self.row(3)
        self.assertEqual(r["guard"], "handpicked")
        self.assertIn("Interactive Search", r["guard_why"])
        self.assertNotIn("guard", self.row(3, respect_handpicked=False))

    def test_automatic_and_sweep_grabs_are_not_hand_picked(self):
        self.movie_x265(3, 600)
        for src in ("Rss", "Search", "UserInvokedSearch", "ReleasePush"):
            self.radarr.history = [grab(1, 3, "ABC", 600, src), imported(2, 3, "ABC")]
            try:
                os.remove(os.path.join(self.model.state_dir, T.PROV_FILE))      # read again from the start
            except FileNotFoundError:
                pass
            self.assertNotIn("guard", self.row(3), src)

    def test_manual_import_is_hand_picked(self):
        self.movie_x265(3, 600)
        self.radarr.history = [imported(2, 3, None)]
        r = self.row(3)
        self.assertEqual(r["guard"], "handpicked")
        self.assertIn("imported by hand", r["guard_why"])

    def test_an_import_of_another_file_does_not_count(self):
        """the import must be the current file's: dateAdded within PROV_MATCH_SECONDS of the import"""
        self.movie_x265(3, 600, added="2026-12-01T10:00:00Z")
        self.radarr.history = [grab(1, 3, "ABC", 600, "InteractiveSearch"), imported(2, 3, "ABC")]
        self.assertNotIn("guard", self.row(3))

    def test_score_drift_past_one_tier_step_is_held(self):
        """the UTR Tigole re-posts: grabbed at 3760, 650 now"""
        self.movie_x265(3, 650)
        self.radarr.history = [grab(1, 3, "ABC", 3760, "UserInvokedSearch"), imported(2, 3, "ABC", 650)]
        r = self.row(3)
        self.assertEqual(r["guard"], "drift")
        self.assertIn("scored 650 at its import, its release 3,760 at the grab", r["guard_why"])
        self.assertNotIn("guard", self.row(3, respect_score_drift=False))

    def test_a_small_drift_is_not_held(self):
        self.movie_x265(3, 650)
        self.radarr.history = [grab(1, 3, "ABC", 1100, "Rss"), imported(2, 3, "ABC")]
        self.assertNotIn("guard", self.row(3))

    def test_a_drop_from_an_unranked_grab_is_not_held(self):
        """live preview 2026-12-19: unknown x264 files grabbed at 0-630 that score about -525 now are no choice to
        keep: only a file grabbed at DRIFT_FROM_MIN or more is held"""
        self.movie_x265(3, -525)
        self.radarr.history = [grab(1, 3, "ABC", 25, "Rss"), imported(2, 3, "ABC")]
        self.assertNotIn("guard", self.row(3))

    def test_a_legacy_label_is_never_a_compact_collection(self):
        """live preview 2026-12-19: LEGACYREPLACE files (the owner's "replace me") were held as a compact group"""
        self.movie_x265(3, 700, [self.compact], group="LEGACYREPLACE")
        self.assertNotIn("guard", self.row(3))

    def test_compact_collection_on_a_standard_profile(self):
        self.movie_x265(3, 600, [self.compact], group="Edge2020")
        r = self.row(3)
        self.assertEqual(r["guard"], "compact")
        self.assertIn("edge2020", r["guard_why"])
        self.assertNotIn("guard", self.row(3, respect_compact_collections=False))

    def test_a_one_file_compact_movie_grabbed_automatically_is_not_held(self):
        """live preview 2026-12-19: a movie has one file, so it is always "100% one compact group"; one the arr or the
        upgrade search grabbed by itself is no choice to keep"""
        self.movie_x265(3, 600, [self.compact], group="NeoNoir")
        for src in ("Rss", "UserInvokedSearch"):
            self.radarr.history = [grab(1, 3, "ABC", 600, src), imported(2, 3, "ABC")]
            try:
                os.remove(os.path.join(self.model.state_dir, T.PROV_FILE))      # read again from the start
            except FileNotFoundError:
                pass
            self.assertNotIn("guard", self.row(3), src)

    def test_a_one_file_compact_movie_picked_by_hand_or_unknown_is_held(self):
        self.movie_x265(3, 600, [self.compact], group="NeoNoir")
        self.radarr.history = [grab(1, 3, "ABC", 600, "InteractiveSearch"), imported(2, 3, "ABC")]
        r = self.row(3, respect_handpicked=False)              # the compact guard alone still holds it
        self.assertEqual(r["guard"], "compact")
        os.remove(os.path.join(self.model.state_dir, T.PROV_FILE))
        self.radarr.history = []                               # no grab matched: can't tell, so held
        self.assertEqual(self.row(3)["guard"], "compact")
        os.remove(os.path.join(self.model.state_dir, T.PROV_FILE))
        self.radarr.history = [grab(1, 3, "ABC", 600, "Unknown"), imported(2, 3, "ABC")]
        self.assertEqual(self.row(3)["guard"], "compact")

    def test_compact_on_a_variant_profile_is_not_held(self):
        self.radarr.items[2]["qualityProfileId"] = 2           # Barbershop on '1080p · Lossless'
        self.movie_x265(3, 600, [self.compact], group="Edge2020")
        self.assertNotIn("guard", self.row(3))

    def test_history_not_read_holds_the_targets(self):
        self.movie_x265(3, 600)
        real = self.radarr.get

        def get(path):
            if path.startswith("/history"):
                raise RuntimeError("HTTP 500")
            return real(path)
        with mock.patch.object(self.radarr, "get", get), redirect_stdout(io.StringIO()) as out:
            r = self.row(3)
        self.assertEqual(r["guard"], "unread")
        self.assertIn("held until it can be read", out.getvalue())
        with mock.patch.object(self.radarr, "get", get), redirect_stdout(io.StringIO()):
            self.assertNotIn("guard", self.row(3, respect_handpicked=False, respect_score_drift=False))

    def test_the_cache_is_read_incrementally_and_answers_when_history_fails(self):
        self.movie_x265(3, 600)
        self.radarr.history = [grab(1, 3, "ABC", 600, "InteractiveSearch"), imported(2, 3, "ABC")]
        self.assertEqual(self.row(3)["guard"], "handpicked")
        with open(os.path.join(self.model.state_dir, T.PROV_FILE)) as fh:
            cache = json.load(fh)["instances"]["radarr"]
        self.assertEqual(cache["imports"]["2"][3], "InteractiveSearch")
        calls = []
        real = self.radarr.get

        def get(path):
            if path.startswith("/history"):
                calls.append(path)
                raise RuntimeError("HTTP 500")
            return real(path)
        with mock.patch.object(self.radarr, "get", get), redirect_stdout(io.StringIO()):
            self.assertEqual(self.row(3)["guard"], "handpicked")      # the cache answers, stale
        self.assertNotIn("1970", calls[0])                            # since the last read, not from the start

    def test_guard_keys_are_checked_and_known(self):
        for k in T.SWEEP_GUARD_KEYS.values():
            self.assertIn(k, T.KNOWN_SWEEP_KEYS)
        self.assertEqual(T.sweep_guards_on({}), {g: True for g in T.SWEEP_GUARD_KEYS})


class CutoffLane(_Radarr):
    def test_cutoff_lane_rows_are_guarded(self):
        self.movie_x265(2, 600)
        self.radarr.wanted_cutoff_records = [{"id": 2, "title": "Hacksaw Ridge", "qualityProfileId": 2,
                                              "movieFile": {"id": 12}}]
        self.radarr.history = [grab(1, 2, "ABC", 600, "InteractiveSearch"), imported(2, 2, "ABC")]
        rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW), "cutoff")
        self.assertEqual([(r["id"], r.get("guard")) for r in rows], [(2, "handpicked")])
        rows = T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW, respect_handpicked=False),
                                "cutoff")
        self.assertEqual([r.get("guard") for r in rows], [None])


# ---------------------------------------------------------------- Sonarr seasons
class FakeSonarr:
    def __init__(self, files, history=()):
        self.files, self.history = files, list(history)

    def get(self, path):
        if path.startswith("/episodefile"):
            return [dict(f) for f in self.files]
        if path.startswith("/history/since"):
            return [r for r in self.history if path.split("eventType=")[1] == r["eventType"]]
        raise KeyError(path)


def ep(fid, sn, score, group, formats=(), codec="x265", added=ADDED):
    return {"id": fid, "seasonNumber": sn, "customFormatScore": score, "releaseGroup": group, "size": 1e9,
            "customFormats": [{"name": n} for n in formats], "dateAdded": added,
            "mediaInfo": {"videoCodec": codec, "audioCodec": "AAC", "runTime": "0:45:00"},
            "path": f"/tv/S{sn}/{fid}.mkv"}


class SonarrSeasons(unittest.TestCase):
    def setUp(self):
        self.model = mock.MagicMock()
        self.cut = 5600
        self.prof = {"id": 1, "name": "1080p", "cutoffFormatScore": self.cut, "minFormatScore": -1000,
                     "formatItems": [{"name": "x265 Prof", "score": 5200}, {"name": "x265 Tier 8 compact", "score": 600},
                                     {"name": "Blocked", "score": -10000}]}
        self.series = {"id": 7, "title": "Show", "monitored": True, "qualityProfileId": 1, "runtime": 45,
                       "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]}

    def targets(self, files, history=(), prov="read", **sw):
        cli = FakeSonarr(files, history)
        ctx = {"lanes": T.sweep_lanes({}), "min_gain": 500, "sw": dict(SW, **sw), "tier_names": {"x265 Prof"},
               "pfull": {1: self.prof}, "profs": {1: self.prof["name"]}, "best": {1: 5200}, "mscore": {},
               "compact_names": {"x265 Tier 8 compact"}}
        if prov == "read":
            c = T.provenance_update({"app": "sonarr"}, list(history), "sonarr", time.time())
            ctx["prov"] = T.provenance_index(c)
        else:
            ctx["prov"] = prov
        notes = []
        with mock.patch.object(T, "library_model", lambda m, n: m), \
                mock.patch.object(T, "file_misscored", lambda m, t, f: (False, None, set())):
            rows, _ = T._item_targets(self.model, "sonarr", cli, "sonarr", self.series, ctx, notes)
        return {r["season"]: r for r in rows}, notes

    def test_fragmented_season_at_the_until_score_is_held_and_never_negative(self):
        files = [ep(1, 1, 5700, "a"), ep(2, 1, 5800, "b"), ep(3, 1, 5900, "c")]
        rows, _ = self.targets(files)
        self.assertEqual(rows[1]["guard"], "until")
        self.assertEqual(rows[1]["gain"], 0)                    # 5200 - 5700 would be negative

    def test_fragmented_season_above_the_best_tier_shows_no_negative_gain(self):
        files = [ep(1, 1, 5300, "a"), ep(2, 1, 5400, "b"), ep(3, 1, 5500, "c")]
        rows, _ = self.targets(files)
        self.assertEqual(rows[1]["gain"], 0)
        self.assertNotIn("guard", rows[1])

    def test_one_hand_picked_episode_holds_its_season_only(self):
        files = [ep(1, 1, 650, "megusta"), ep(2, 1, 650, "megusta"), ep(3, 2, 650, "megusta"),
                 ep(4, 2, 1990, "LEGACY264", codec="x264")]
        hist = [grab(1, 7, "D1", 650, "InteractiveSearch", app="sonarr"),
                imported(2, 7, "D1", app="sonarr", episode=11)]
        files[1]["dateAdded"] = ADDED
        files[0]["dateAdded"] = files[2]["dateAdded"] = files[3]["dateAdded"] = "2026-01-01T00:00:00Z"
        rows, notes = self.targets(files, hist)
        self.assertEqual(rows[1]["guard"], "handpicked")
        self.assertNotIn("guard", rows[2])
        self.assertTrue(any(x.startswith("season 1: held:") for x in notes), notes)

    def test_mostly_one_compact_group_holds_the_whole_series(self):
        files = [ep(i, 1 + i % 2, 600, "Edge2020", ["x265 Tier 8 compact"]) for i in range(1, 9)] + \
            [ep(20, 2, 1990, "LEGACY264", codec="x264")]
        rows, _ = self.targets(files)
        self.assertEqual({sn: r.get("guard") for sn, r in rows.items()}, {1: "compact", 2: "compact"})
        rows, _ = self.targets(files, respect_compact_collections=False)
        self.assertEqual({sn: r.get("guard") for sn, r in rows.items()}, {1: None, 2: None})

    def test_a_small_season_grabbed_by_the_search_is_not_held(self):
        """a season of two compact episodes in a series with no other files: the upgrade search's own grab is let
        go; a manual import of one of them still holds it"""
        files = [ep(1, 1, 600, "KONTRAST", ["x265 Tier 8 compact"]), ep(2, 1, 600, "KONTRAST", ["x265 Tier 8 compact"])]
        hist = [grab(1, 7, "A", 600, "UserInvokedSearch", app="sonarr"), imported(2, 7, "A", app="sonarr")]
        rows, _ = self.targets(files, history=hist)
        self.assertNotIn("guard", rows[1])
        hist = [grab(1, 7, "A", 600, "UserInvokedSearch", app="sonarr"), imported(2, 7, None, app="sonarr")]
        rows, _ = self.targets(files, history=hist, respect_handpicked=False)
        self.assertEqual(rows[1].get("guard"), "compact")

    def test_mixed_compact_groups_are_not_a_collection(self):
        files = [ep(1, 1, 600, "Edge2020", ["x265 Tier 8 compact"]), ep(2, 1, 600, "Vyndros", ["x265 Tier 8 compact"]),
                 ep(3, 1, 600, "KONTRAST", ["x265 Tier 8 compact"])]
        rows, _ = self.targets(files)
        self.assertNotIn("guard", rows[1])

    def test_a_blocked_episode_holds_its_season(self):
        files = [ep(1, 1, 650, "megusta"), ep(2, 1, -9350, "megusta", ["Blocked"])]
        rows, _ = self.targets(files)
        self.assertEqual(rows[1]["guard"], "blocked")
        self.assertIn("'Blocked' (-10,000)", rows[1]["guard_why"])

    def test_history_not_read(self):
        rows, _ = self.targets([ep(1, 1, 650, "megusta")], prov=None)
        self.assertEqual(rows[1]["guard"], "unread")


class Provenance(unittest.TestCase):
    def test_grab_and_import_fold_in(self):
        now = T._iso_ts("2026-11-20T00:00:00Z")
        c = T.provenance_update({}, [imported(2, 5, "ab"), grab(1, 5, "AB", 3760, "Search")], "radarr", now)
        self.assertEqual(c["imports"]["2"][:4], [5, T._iso_ts(ADDED), 3760, "Search"])
        c = T.provenance_update(c, [imported(3, 5, "", 400, date="2026-11-15T00:00:00Z")], "radarr", now)
        self.assertEqual(c["imports"]["3"][2:4], [400, "manual"])
        idx = T.provenance_index(c)
        self.assertEqual(T.file_provenance(idx, 5, {"dateAdded": "2026-11-14T10:03:00Z"})[2], "Search")
        self.assertIsNone(T.file_provenance(idx, 5, {"dateAdded": "2026-11-14T12:00:00Z"}))
        # an old grab whose import never came is let go
        later = now + (T.PROV_GRAB_KEEP_DAYS + 1) * 86400
        self.assertEqual(T.provenance_update(c, [], "radarr", later)["grabs"], {})

    def test_text_scores_and_odd_values(self):
        self.assertEqual((T._hist_int("3760"), T._hist_int(" 12 "), T._hist_int("x"), T._hist_int(True)),
                         (3760, 12, None, None))


# ---------------------------------------------------------------- the preview and its JSON
class Preview(_Radarr):
    def test_preview_counts_and_json(self):
        next(f for f in self.radarr.files if f["movieId"] == 1)["mediaInfo"]["audioCodec"] = "AC3"  # lossy sound: a lossless one waits for its Lossless copy (1.2.7)
        self.movie_x265(3, 650)
        self.radarr.history = [grab(1, 3, "ABC", 3760, "Search"), imported(2, 3, "ABC")]
        plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW), {}, {})
        buf = io.StringIO()
        with redirect_stdout(buf):
            T.print_guard_summary(plan, 10)
        out = buf.getvalue()
        self.assertIn("== searched first: 1 eligible", out)
        self.assertIn("held by the guards: 1 (scored lower than when it was grabbed 1)", out)
        self.assertIn("Barbershop", out)
        path = T.write_sweep_preview(self.model, plan, preview=True)
        with open(path) as fh:
            d = json.load(fh)
        self.assertEqual((d["held"], d["eligible"], d["preview"]), ({"drift": 1}, 1, True))
        self.assertEqual([(r["id"], r["guard"], r["cls"]) for r in d["rows"]], [(3, "drift", "drift")])
        self.assertEqual([r["id"] for r in d["first"]], [1])
        self.assertNotIn("path", json.dumps(d))

    def test_skip_classes(self):
        self.assertEqual(T.skip_class({"skip": "searched in the last 30 days"}), "searched recently")
        self.assertEqual(T.skip_class({"skip": "x", "guard": "compact"}), "compact")
        self.assertEqual(T.skip_class({"skip": "x", "file_only_skip": True}), "file-only")
        self.assertEqual(T.skip_class({"skip": "something new"}), "other")

    def test_cli_preview_writes_the_json_and_sends_nothing(self):
        self.movie_x265(3, 650)
        self.radarr.history = [grab(1, 3, "ABC", 3760, "Search"), imported(2, 3, "ABC")]
        self.model.c["sweep"] = dict(SW)
        rc, out = self.run_cmd(T.cmd_sweep, apply=False, preview=10, probe=None, batch=None, pause=None,
                               max_batches=None)
        self.assertEqual(rc, 0, out)
        self.assertIn("held by the guards: 1", out)
        self.assertTrue(os.path.exists(os.path.join(self.model.state_dir, T.SWEEP_PREVIEW_FILE)))
        self.assertFalse([w for w in self.radarr.writes if w[0] != "GET"])


# ---------------------------------------------------------------- a spent lane is parked, not dropped
class MissingSeasonGuarded(RV.Base):
    """a season with 3+ missing episodes gets a season search, and Sonarr then also takes a pack that scores above the
    files it has: with a file a guard holds, only missing episodes are searched, by id"""

    def rows(self, files):
        self.sonarr.items = [{"id": 1, "title": "Example Show", "year": 2020, "monitored": True, "qualityProfileId": 1,
                              "seasons": [{"seasonNumber": 1, "monitored": True}]}]
        self.sonarr.files = files
        series = {"title": "Example Show", "qualityProfileId": 1, "seriesType": "anime"}
        self.sonarr.wanted_missing_records = [
            {"id": 100 + i, "seriesId": 1, "seasonNumber": 1, "episodeNumber": i, "series": series,
             "lastSearchTime": f"2026-0{9 - i}-01T00:00:00Z", "airDateUtc": "2026-01-01T00:00:00Z"} for i in range(4, 8)]
        self.sonarr.history = [imported(1, 1, None, app="sonarr", episode=11)]
        (r,) = T.wanted_targets(self.model, {"sonarr": self.clients["sonarr"]}, dict(SW), "missing")
        return r

    FILE = {"id": 31, "seriesId": 1, "seasonNumber": 1, "size": 1e9, "releaseGroup": "NTb", "dateAdded": ADDED,
            "customFormatScore": 100, "relativePath": "Season 01/e1.mkv"}

    def test_by_episode_when_a_guard_holds_its_files(self):
        r = self.rows([dict(self.FILE)])
        self.assertFalse(T.season_search(r))
        self.assertEqual(r["episodes"], [106, 107])               # the two searched longest ago
        self.assertNotIn("guard", r)                              # searched, not held
        self.assertEqual((r["file_ids"], r["anime"]), ([31], True))

    def test_a_season_with_no_files_keeps_its_season_search(self):
        r = self.rows([])
        self.assertTrue(T.season_search(r))
        self.assertEqual(len(r["episodes"]), 4)


class HeldSeason(MissingSeasonGuarded):
    """a season a guard holds keeps its missing episodes' own turn in the missing lane, under every other rule, and
    the held file is still never searched"""
    test_by_episode_when_a_guard_holds_its_files = None
    test_a_season_with_no_files_keeps_its_season_search = None
    DAY = 86400
    KEY = "sonarr:1:1"

    def show(self, name=None, history=(), missing=4, **f):
        """the show's season 1: its own files on the cutoff lane, and `missing` missing episodes (104 on)"""
        self.rows([dict(self.FILE, **f)] if name is None else name)
        self.sonarr.wanted_missing_records = self.sonarr.wanted_missing_records[:missing]
        self.sonarr.wanted_cutoff_records = [
            {"id": 11, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 1, "episodeFileId": 31, "hasFile": True,
             "series": self.sonarr.wanted_missing_records[0]["series"]}]
        self.sonarr.history = list(history)
        cache = os.path.join(self.model.state_dir, "sweep-provenance.json")
        if os.path.exists(cache):                                     # what rows() read is another history
            os.remove(cache)

    def plan(self, meta=None, state=None, now_ts=None, clients=None, **sw):
        self.meta, self.state = {} if meta is None else meta, {} if state is None else state
        sw = dict(SW, **sw)
        with redirect_stdout(io.StringIO()):
            p = T.sweep_plan(self.model, clients or {"sonarr": self.clients["sonarr"]}, sw, self.meta, self.state,
                             recent=set(), now_ts=now_ts)
        return [r for rs in p.values() for r in rs if r["id"] == 1]

    def check(self, guard, **sw):
        """held in its own lane, and only missing episodes, one or two by id, in the missing lane"""
        rows = self.plan(**sw)
        held = [r for r in rows if r.get("guard")]
        self.assertEqual([r["guard"] for r in held], [guard], rows)
        self.assertTrue(held[0]["skip"].startswith("held: "))
        (m,) = [r for r in rows if r["lane"] == "missing"]
        self.assertEqual((m["skip"], m["episodes"], T.target_key(m)), ("", [106, 107], self.KEY + ":missing"))
        cli = self.clients["sonarr"][0]
        before = len(self.sonarr.commands)
        T.search_target(self.model, cli, "sonarr", m, {})
        self.assertEqual(self.sonarr.commands[before:], [{"name": "EpisodeSearch", "episodeIds": [106, 107]}])
        return m

    def test_respect_handpicked(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        self.check("handpicked")

    def test_respect_blocked(self):
        self.sonarr._scored_file = lambda f: f                  # the file keeps the score the test gave it
        self.show(customFormatScore=-10000, customFormats=[{"name": "3D", "id": 1}])
        self.check("blocked", respect_handpicked=False)

    def test_respect_score_drift(self):
        self.sonarr._scored_file = lambda f: f
        self.show(history=[grab(1, 1, "a", 3760, "Rss", app="sonarr"),
                           imported(2, 1, "a", 3760, app="sonarr", episode=11)], customFormatScore=100)
        self.check("drift")

    def test_respect_compact_collections(self):
        R = T.Builder(self.model, "sonarr").build()
        self.sonarr._scored_file = lambda f: f
        self.show(history=[], customFormats=[{"name": R["tier_cf"]["compact"], "id": 1}])
        self.check("compact")

    def test_a_guard_the_owner_turned_off_stays_off(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        rows = self.plan(respect_handpicked=False)
        self.assertEqual(len(rows), 1, rows)                            # one row, as before
        self.assertNotEqual(rows[0]["lane"], "missing")

    def test_a_protected_library_only_when_listed(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        self.model.inst("sonarr")["mode"] = "protect"
        self.assertEqual(self.plan(), [])
        self.check("handpicked", protected_libraries=["sonarr"])
        c = _testenv.offline_client("http://127.0.0.1:9", "k", "sonarr", "sonarr", True)
        c.sweep_search = True                                          # the gate as it is takes the search
        self.assertTrue(c._sweep_search_write("POST", "/command", self.sonarr.commands[-1]))

    def test_a_protected_library_whole_runs(self):
        """sweep --apply behind the real protected rule (test_integration.Guarded): not listed, then listed, three days"""
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        # as in a real Sonarr, the missing episodes exist and are monitored: 1.2.8 reads them right before the search
        self.sonarr.episodes = [{"id": i, "seriesId": 1, "seasonNumber": 1, "episodeNumber": i - 100, "monitored": True}
                                for i in range(104, 108)]
        self.model.inst("sonarr")["mode"] = "protect"
        t0, sent = time.time(), []

        def run(day):
            before = len(self.sonarr.writes), len(self.sonarr.commands)
            with mock.patch.object(T.time, "time", lambda: t0 + day * self.DAY), \
                    mock.patch.object(T, "running_timer", lambda: t0 + day * self.DAY):
                rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=5, pause=None, max_batches=1, only=["sonarr"])
            self.assertEqual(rc, 0, out)
            self.assertTrue(all(tuple(w[:2]) == ("POST", "/command") for w in self.sonarr.writes[before[0]:]), out)
            return self.sonarr.commands[before[1]:]
        self.model.c["sweep"] = dict(SW, protected_libraries=["sonarr"])
        for day in (0, 1.1, 2.2):
            sent.append(run(day))
        self.assertEqual(sent, [[{"name": "EpisodeSearch", "episodeIds": [106, 107]}],
                                [{"name": "EpisodeSearch", "episodeIds": [104, 105]}], []])
        self.model.c["sweep"] = dict(SW)                               # no longer listed: nothing at all
        T.write_json_atomic(T.state_path(self.model, "sweep-state.json"), {})
        with mock.patch.object(T, "load_json", lambda *a, **k: {"desired_hash": T.desired_hash(self.model)}):
            self.assertEqual(run(40), [])

    def test_a_probe_takes_the_episodes_turn(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        self.sonarr.releases = []
        self.model.c["sweep"] = dict(SW, snooze_after=1)
        before = len(self.sonarr.commands)
        with mock.patch.object(T, "interleave", lambda plan, *_a: [r for r in plan["missing"] if r["id"] == 1]):
            rc, out = self.run_cmd(T.cmd_sweep, apply=False, preview=None, probe=1, batch=None, pause=None, only=["sonarr"])
        self.assertEqual((rc, len(self.sonarr.commands)), (0, before), out)
        with open(os.path.join(self.model.state_dir, "sweep-meta.json")) as fh:
            meta = json.load(fh)
        e = meta[self.KEY + ":missing"]
        self.assertEqual((sorted(e["eps"]), e.get("streak") or 0, e.get("next") or 0), (["106", "107"], 0, 0))
        with open(os.path.join(self.model.state_dir, "sweep-state.json")) as fh:
            state = json.load(fh)
        (m,) = [r for r in self.plan(meta, state, time.time() + 1.1 * self.DAY) if r["lane"] == "missing"]
        self.assertEqual((m["skip"], m["episodes"]), ("", [104, 105]))

    def test_the_held_season_is_never_searched_whole(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        m = self.check("handpicked")
        m["episodes"] = [104, 105, 106, 107]
        self.assertFalse(T.season_search(m))

    def after(self, t, picked):
        """what a run saves once `picked` were searched at t"""
        T.note_searches(self.state, self.KEY + ":missing", t, 2)
        m = self.meta.setdefault(self.KEY + ":missing", {})
        T.note_turn(m, "missing", t, None)
        T.note_episodes(m, picked, t)
        m["pending"] = t

    def test_the_next_two_the_day_after_then_a_rest(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        t, meta, state, got = time.time(), {}, {}, []
        for day in (0, 0.5, 1.1, 2.2, 20, 30.5):
            (m,) = [r for r in self.plan(meta, state, t + day * self.DAY) if r["lane"] == "missing"]
            got.append(m["skip"] or m["episodes"])
            if not m["skip"]:
                self.after(t + day * self.DAY, m)
        self.assertEqual(got, [[106, 107], "searched in the last day: its next missing episodes wait a day",
                               [104, 105], "searched in the last 30 days", "searched in the last 30 days", [106, 107]])

    def test_the_seasons_own_search_counts_for_its_episodes(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        t = time.time()
        (m,) = [r for r in self.plan({}, {self.KEY: t - 5 * self.DAY}, t) if r["lane"] == "missing"]
        self.assertEqual(m["skip"], "searched in the last 30 days")

    def test_skips_and_rests_of_the_season_cover_them(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        t = time.time()
        for key, v, words in ((self.KEY, {"manual": "30", "next": t + 9 * self.DAY}, "skipped by you"),
                              (self.KEY, {"next": t + 9 * self.DAY, "loop_rest": "downgraded"}, "rested until"),
                              (self.KEY, {"next": t + 9 * self.DAY, "streak": 3}, "resting until"),
                              ("sonarr:1:" + str(T.SERIES_SKIP_SEASON), {"manual": "30", "next": t + 9 * self.DAY},
                               "whole series skipped")):
            (m,) = [r for r in self.plan({key: v}, {}, t) if r["lane"] == "missing"]
            self.assertIn(words, m["skip"], v)
            if v.get("manual"):                                       # also when it comes during the run
                self.assertTrue(T.owner_skips(self.meta, m), v)

    def test_a_first_empty_round_is_no_reason_to_rest(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        t = time.time() - 40 * self.DAY
        row = lambda at: _testenv.result_row(self.model, self.KEY + ":missing", at, "nothing", lane="missing")   # noqa: E731
        (m,) = [r for r in self.plan() if r["lane"] == "missing"]
        self.after(t, m)
        row(t)
        T.settle_snoozes(self.model, self.meta, {"snooze_after": 1}, now_ts=t + 7200)
        e = self.meta[self.KEY + ":missing"]
        self.assertEqual((e["counted"], e.get("streak") or 0), (t, 0))
        self.after(t + 9000, m)                                       # the same two again: now it counts
        row(t + 9000)
        T.settle_snoozes(self.model, self.meta, {"snooze_after": 1}, now_ts=t + 18000)
        self.assertEqual((e["counted"], e["streak"]), (t + 9000, 1))

    def test_stop_skipping_wakes_them(self):
        meta = {"_data_sha": self.model.tool_info().get("data_sha"), self.KEY + ":missing": {"next": time.time() + 9e5, "streak": 4, "eps": {"106": 5}}}
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(os.path.join(self.model.state_dir, "sweep-meta.json"), "w") as fh:
            json.dump(meta, fh)
        with redirect_stdout(io.StringIO()):
            T.sweep_snooze(self.model, "sonarr", "sonarr", 1, 1, None, "Example Show S01",
                           os.path.join(self.model.state_dir, "j.jsonl"))
        with open(os.path.join(self.model.state_dir, "sweep-meta.json")) as fh:
            e = json.load(fh)[self.KEY + ":missing"]
        self.assertEqual((e["next"], e["streak"], e["eps"]), (0, 0, {"106": 5}))

    def test_why_not_says_both(self):
        self.show(history=[imported(1, 1, None, app="sonarr", episode=11)])
        old = self.sonarr.wanted_missing_records
        self.sonarr.episodes = [dict(e, monitored=True, hasFile=False, episodeFileId=0) for e in old] + [
            {"id": 11, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 1, "monitored": True, "hasFile": True,
             "episodeFileId": 31, "airDateUtc": "2020-01-01T00:00:00Z", "qualityCutoffNotMet": True}]
        self.sonarr.files[0]["qualityCutoffNotMet"] = True
        with redirect_stdout(io.StringIO()):
            res = T.why_not(self.model, {"sonarr": self.clients["sonarr"]}, "Example Show")
        got = {t["lane"]: t["skip"] for t in res["titles"][0]["targets"]}
        self.assertEqual(got.get("missing"), "", res)
        self.assertTrue([v for k, v in got.items() if k != "missing" and v.startswith("held: ")], res)


class SpentLaneParked(SB._Sweep):
    def test_a_lane_spent_at_the_start_comes_back_when_its_window_frees(self):
        self.radarr.wanted_missing_records = [{"id": 9, "title": "Older", "isAvailable": True}]
        self.radarr.items.append({"id": 9, "title": "Older", "monitored": True, "qualityProfileId": 1})
        spent = {"x264": True}

        def count(meta, lane, when=None):
            return 1 if lane == "x264" and spent["x264"] else 0

        def search(model, cli, app, r, near):
            self.calls.append(T.target_key(r))
            spent["x264"] = False                    # the 24 h window moves on while the run goes
            return "searched", False, True
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, lanes={"x264": 1})
        self.ready()
        with mock.patch.object(T, "search_target", search), mock.patch.object(T, "lane_count_today", count), \
                mock.patch.object(T, "nap", lambda *a, **k: None):
            rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=1, pause=None, max_batches=3)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.calls[0], "radarr:9:", out)           # the missing lane went first
        self.assertIn("radarr:3:", self.calls[1:], out)             # x264 came back, not dropped


class GuardOffIsAWriterOn(unittest.TestCase):
    """1.1.1: a Roll back or import that sets a guard false gets the danger confirm; on, or left out, is quiet"""

    def test_guard_off_is_listed(self):
        import service as S
        for gk in ("respect_handpicked", "respect_score_drift", "respect_compact_collections", "respect_blocked"):
            got = [k for k, *_ in S.writers_turned_on({}, {"sweep": {gk: False}})]
            self.assertEqual(got, [f"sweep.{gk}"])
            self.assertEqual(S.writers_turned_on({"sweep": {gk: False}}, {}), [])
            self.assertEqual(S.writers_turned_on({}, {"sweep": {gk: True}}), [])


if __name__ == "__main__":
    unittest.main()
