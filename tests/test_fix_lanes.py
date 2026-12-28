"""The upgrade search's fix lanes (language, hdr, badfile): targets from the import check's and hdr-audit's reports and
the files' own custom formats, protected libraries left out, off (0) by default, the untagged wrong-language file
listed (never searched), the bad-file lane's same-release and two-empty-searches rest, the config check of
sweep.lanes, the search report and page words, and that nothing in these lanes can delete. Offline.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, copy, inspect, io, json, os, re, sys, time, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402

SW = {"skip_keep": True, "skip_specials": True}


class FixArr:
    """a Radarr or Sonarr with just what the fix lanes read; every write is recorded (and a test checks there are
    none but searches)"""

    def __init__(self, app, items, files, profiles, episodes=()):
        self.app, self.items, self.files, self.profiles = app, items, files, profiles
        self.episodes, self.sent, self.reads = list(episodes), [], []

    def get(self, path):
        self.reads.append(path)
        u = urllib.parse.urlparse(path)
        p, q = u.path, urllib.parse.parse_qs(u.query)
        if p in ("/movie", "/series"):
            return copy.deepcopy(self.items)
        if p.rsplit("/", 1)[0] in ("/movie", "/series"):
            return next((copy.deepcopy(it) for it in self.items if str(it["id"]) == p.rsplit("/", 1)[1]), None)
        if p == "/qualityprofile":
            return copy.deepcopy(self.profiles)
        if p == "/tag":
            return []
        if p == "/moviefile":
            ids = {int(x) for x in q.get("movieId", [])}
            return [copy.deepcopy(f) for f in self.files if f.get("movieId") in ids]
        if p == "/episodefile":
            return [copy.deepcopy(f) for f in self.files if f.get("seriesId") == int(q["seriesId"][0])]
        if p == "/episode":
            return [copy.deepcopy(e) for e in self.episodes if e.get("seriesId") == int(q["seriesId"][0])]
        if p == "/config/naming":
            return {"standardEpisodeFormat": "{Series Title} {VideoCodec} {Release Group}"}
        if p.startswith("/wanted/"):
            return {"totalRecords": 0, "records": []}
        raise KeyError(path)

    def post(self, path, body=None):
        self.sent.append(("POST", path, copy.deepcopy(body)))
        return {}

    def put(self, path, body=None):
        self.sent.append(("PUT", path, copy.deepcopy(body)))
        return {}

    def delete(self, path, body=None):
        self.sent.append(("DELETE", path, body))
        return {}


def profile(model, n, pid=1, res=1080, extra=(), name="HD", **kw):
    tier = sorted(set(T.Builder(model, n).build()["tier_cf"].values()))[0]
    fi = [{"name": tier, "score": 3000}, {"name": "Not original language", "score": -10000},
          {"name": "Dual audio (extra language)", "score": -3000}] + [{"name": a, "score": b} for a, b in extra]
    return dict({"id": pid, "name": name, "upgradeAllowed": True, "cutoffFormatScore": 5600,
                 "minUpgradeFormatScore": 100, "items": [{"allowed": True, "quality": {"resolution": res}}],
                 "formatItems": fi}, **kw)


HDR4K = (("DV Boost", 1000), ("HDR", 500), ("HDR10+ Boost", 100), ("DV (w/o HDR fallback)", -10000),
         ("SDR (no WEBDL)", -10000))


def movie(i, title, pid=1):
    return {"id": i, "title": title, "year": 2001, "qualityProfileId": pid, "monitored": True, "hasFile": True,
            "tmdbId": 1000 + i}


def mfile(fid, mid, cfs=(), score=0, **kw):
    return dict({"id": fid, "movieId": mid, "size": 4e9, "relativePath": f"Movie {mid}.mkv",
                 "customFormats": [{"name": c} for c in cfs], "customFormatScore": score}, **kw)


class FixBase(RV.Base):
    def test_a_lookup_of_one_title_never_reads_the_whole_library(self):
        """1.1.10: "Why no upgrade?" waited for every movie of the library to show one"""
        pid = profile(self.model, "radarr")
        arr = FixArr("radarr", [movie(1, "Oak Tree"), movie(2, "Elm Tree")],
                     [mfile(11, 1, ["Not original language"], -10000), mfile(12, 2, ["Not original language"], -10000)], [pid])
        full, _ = T.fix_lane_targets(self.model, {"radarr": (arr, "radarr", "5")}, self.model.c.get("sweep") or {}, {})
        self.assertIn("/movie", arr.reads)
        arr.reads.clear()
        one, _ = T.fix_lane_targets(self.model, {"radarr": (arr, "radarr", "5")}, self.model.c.get("sweep") or {}, {},
                                    only=("radarr", 1))
        self.assertEqual(one, [r for r in full if r["id"] == 1])
        self.assertTrue(one)
        self.assertIn("/movie/1", arr.reads)
        self.assertNotIn("/movie", arr.reads)

    def write_reports(self, ic=None, ha=None):
        if ic is not None:
            T.write_json_atomic(T.state_path(self.model, "import-check.json"),
                                {"at": "2026-12-14T05:15:00", "days": 0, "instances": ic})
        if ha is not None:
            T.write_json_atomic(T.state_path(self.model, "hdr-audit.json"), {"at": "2026-12-14T06:00:00",
                                                                               "instances": ha})

    def on_its_way_out(self, arr, lane):
        """what a fix search takes and lists once the library's delete_profiles names the profile its titles use"""
        inst = self.model.c["instances"][arr.app]
        inst["delete_profiles"] = ["HD"]
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                got = T.fix_lane_targets(self.model, {arr.app: (arr, arr.app, "5")}, dict(SW), {}, [lane])
        finally:
            del inst["delete_profiles"]
        self.assertIn(f"{arr.app}: fix lanes: ", out.getvalue())
        self.assertIn("not searched: the library's delete_profiles names their profile", out.getvalue())
        return got

    def ic_row(self, item, fid, problems, season=None, title="T"):
        return {"title": title, "year": 2001, "season": season, "file": f"f{fid}.mkv", "item_id": item, "file_id": fid,
                "problems": problems}


# ---------------------------------------------------------------- language
class LanguageLane(FixBase):
    def setUp(self):
        super().setUp()
        p = profile(self.model, "radarr")
        self.arr = FixArr("radarr", [movie(1, "Tagged Dub"), movie(2, "Untagged Dub"), movie(3, "Clean")],
                          [mfile(11, 1, ["Not original language"], -9000), mfile(12, 2, [], 0),
                           mfile(13, 3, [], 3000)], [p])
        self.write_reports(ic={"radarr": {"app": "radarr", "rows": [
            self.ic_row(2, 12, ["audio is rus; wanted English"], title="Untagged Dub")]}})

    def test_a_profile_on_its_way_out_is_left_alone(self):
        """1.2.11 (L6-8): L2-5 in this search; Sonarr's, HDR's and the bad files' are asked in their own tests"""
        self.assertEqual(self.on_its_way_out(self.arr, "language"), ([], []))

    def test_tagged_file_is_searched_untagged_one_listed(self):
        rows, listed = T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {},
                                          ["language"])
        self.assertEqual([(r["title"], r["lane"], r["gain"]) for r in rows], [("Tagged Dub", "language", 10000)])
        self.assertIn("Not original language", rows[0]["reason"])
        self.assertEqual([(x["title"], x["lane"]) for x in listed], [("Untagged Dub", "language")])
        self.assertIn("its name doesn't say the language", listed[0]["reason"])
        self.assertIn("Replace file", listed[0]["reason"])
        self.assertEqual(self.arr.sent, [])                    # read-only

    def test_plan_searches_only_the_tagged_one(self):
        # cf_score off: with it on, a file this far below its profile's best is that lane's (it comes first)
        sw = dict(SW, lanes={"language": 3, "cf_score": 0})
        listed = []
        plan = T.sweep_plan(self.model, {"radarr": (self.arr, "radarr", "6")}, sw, {}, {}, listed=listed)
        todo = [r for r in T.interleave(plan) if r["lane"] == "language"]
        self.assertEqual([r["title"] for r in todo], ["Tagged Dub"])
        self.assertTrue(any(x["title"] == "Untagged Dub" for x in listed))
        note, grabbed, pending = T.search_target(self.model, self.arr, "radarr", todo[0], {})
        self.assertEqual(self.arr.sent, [("POST", "/command", {"name": "MoviesSearch", "movieIds": [1]})])
        self.assertTrue(pending)

    def test_audio_language_problem_clears_is_never_searched(self):
        # its name scores a language guard, but the audio the arr read passes language_problem() (English audio in an
        # English film): never searched, and a stale import-check finding for it isn't listed either
        mi = {"audioLanguages": "eng", "audioCodec": "AAC", "audioChannels": 2}
        self.arr.files[0]["mediaInfo"] = dict(mi)
        self.arr.files[1]["mediaInfo"] = dict(mi)
        self.arr.items[0]["originalLanguage"] = self.arr.items[1]["originalLanguage"] = {"name": "English"}
        self.assertIsNone(T.language_problem(self.arr.files[0], self.arr.items[0]))
        rows, listed = T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {},
                                          ["language"])
        self.assertEqual((rows, listed), ([], []))
        # the same file with Russian-only audio is searched
        self.arr.files[0]["mediaInfo"]["audioLanguages"] = "rus"
        rows, _ = T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {}, ["language"])
        self.assertEqual([r["title"] for r in rows], ["Tagged Dub"])

    def test_guard_scored_zero_is_listed_not_searched(self):
        for fi in self.arr.profiles[0]["formatItems"]:
            if fi["name"] == "Not original language":
                fi["score"] = 0
        self.arr.files[1]["customFormats"] = [{"name": "Not original language"}]
        rows, listed = T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {},
                                          ["language"])
        self.assertEqual(rows, [])
        self.assertTrue(any("scores the language guards 0" in x["reason"] for x in listed), listed)

    def test_upgrades_off_or_unmonitored_never_searched(self):
        self.arr.profiles[0]["upgradeAllowed"] = False
        rows, listed = T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {},
                                          ["language"])
        self.assertEqual(rows, [])
        self.assertTrue(any("upgrades turned off" in x["reason"] for x in listed))
        self.arr.profiles[0]["upgradeAllowed"] = True
        for m in self.arr.items:
            m["monitored"] = False
        self.assertEqual(T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {},
                                            ["language"])[0], [])

    def test_lane_exclude_tags_leave_it_out(self):
        self.arr.items[0]["tags"] = [7]
        self.arr.get = (lambda orig: (lambda path: [{"id": 7, "label": "nofix"}] if path == "/tag" else orig(path)))(
            self.arr.get)
        rows, _ = T.fix_lane_targets(self.model, {"radarr": (self.arr, "radarr", "6")},
                                     dict(SW, lane_exclude_tags={"language": ["nofix"]}), {}, ["language"])
        self.assertEqual(rows, [])

    def test_sonarr_episode_or_season_search(self):
        p = profile(self.model, "sonarr")
        series = [{"id": 5, "title": "Dubbed Show", "year": 2010, "qualityProfileId": 1, "monitored": True,
                   "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]}]
        files = [{"id": 100 + k, "seriesId": 5, "seasonNumber": 1 if k < 3 else 2, "size": 1e9,
                  "relativePath": f"S{k}.mkv", "customFormats": [{"name": "Dual audio (extra language)"}],
                  "customFormatScore": -3000} for k in range(4)]
        eps = [{"id": 500 + k, "seriesId": 5, "episodeFileId": 100 + k, "monitored": True} for k in range(4)]
        arr = FixArr("sonarr", series, files, [p], eps)
        rows, _ = T.fix_lane_targets(self.model, {"sonarr": (arr, "sonarr", "4")}, dict(SW), {}, ["language"])
        by = {r["season"]: r for r in rows}
        self.assertEqual(self.on_its_way_out(arr, "language"), ([], []))
        self.assertEqual(by[1]["episodes"], [500, 501, 502])
        self.assertEqual(by[2]["episodes"], [503])
        T.search_target(self.model, arr, "sonarr", by[1], {})
        T.search_target(self.model, arr, "sonarr", by[2], {})
        self.assertEqual([b for _, _, b in arr.sent], [{"name": "SeasonSearch", "seriesId": 5, "seasonNumber": 1},
                                                        {"name": "EpisodeSearch", "episodeIds": [503]}])


# ---------------------------------------------------------------- off by default, protected libraries
class OffAndProtected(FixBase):
    def setUp(self):
        super().setUp()
        p = profile(self.model, "radarr")
        self.arr = FixArr("radarr", [movie(1, "Tagged Dub")], [mfile(11, 1, ["Not original language"], -9000)], [p])
        self.write_reports(ic={"radarr": {"app": "radarr", "rows": [
            self.ic_row(1, 11, ["no audio track"])]}})

    def test_default_zero_reads_nothing_searches_nothing(self):
        self.assertEqual({L: T.sweep_lanes({})[L] for L in T.FIX_LANES}, {"language": 0, "hdr": 0, "badfile": 0})
        calls, orig = [], T.fix_lane_targets
        T.fix_lane_targets = lambda *a, **k: calls.append(a) or orig(*a, **k)
        try:
            plan = T.sweep_plan(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW), {}, {})
        finally:
            T.fix_lane_targets = orig
        self.assertEqual(calls, [])                            # an off lane reads nothing
        self.assertFalse(set(plan) & set(T.FIX_LANES))
        self.assertFalse([r for r in T.interleave(plan) if r["lane"] in T.FIX_LANES])
        self.assertEqual(self.arr.sent, [])

    def test_preview_shows_off_lanes_but_skips_every_row(self):
        plan = T.sweep_plan(self.model, {"radarr": (self.arr, "radarr", "6")}, dict(SW, lanes={"cf_score": 0}), {}, {},
                            include_off=True)
        self.assertEqual([r["title"] for r in plan["language"]], ["Tagged Dub"])
        self.assertTrue(all(r["skip"].startswith("off until you set a daily limit") for L in T.FIX_LANES
                            for r in plan.get(L, [])))
        self.assertFalse([r for r in T.interleave(plan) if r["lane"] in T.FIX_LANES])

    def test_protected_library_never_gets_a_fix_lane(self):
        arch = FixArr("radarr", copy.deepcopy(self.arr.items), copy.deepcopy(self.arr.files),
                      copy.deepcopy(self.arr.profiles))
        self.write_reports(ic={"radarr-archive": {"app": "radarr", "rows": [self.ic_row(1, 11, ["no audio track"])]}})
        self.assertTrue(self.model.protected("radarr-archive"))
        sw = dict(SW, lanes={L: 5 for L in T.FIX_LANES}, protected_libraries=["radarr-archive"])
        rows, listed = T.fix_lane_targets(self.model, {"radarr-archive": (arch, "radarr", "6")}, sw, {})
        self.assertEqual((rows, listed), ([], []))
        self.assertEqual(arch.reads, [])
        plan = T.sweep_plan(self.model, {"radarr-archive": (arch, "radarr", "6")}, sw, {}, {})
        self.assertFalse([r for rs in plan.values() for r in rs if r["lane"] in T.FIX_LANES])

    def test_protected_client_refuses_a_fix_lane_search_shape_it_doesnt_know(self):
        # the gate a protected library's client has: the sweep's three search shapes only, nothing else
        c = T.Client.__new__(T.Client)
        c.app, c.sweep_search = "radarr", True
        self.assertTrue(c._sweep_search_write("POST", "/command", {"name": "MoviesSearch", "movieIds": [1]}))
        self.assertFalse(c._sweep_search_write("DELETE", "/moviefile/11", None))
        self.assertFalse(c._sweep_search_write("POST", "/command", {"name": "RefreshMovie", "movieIds": [1]}))


# ---------------------------------------------------------------- hdr
class HdrLane(FixBase):
    def test_4k_profile_scoring_hdr_higher_only(self):
        p4 = profile(self.model, "radarr", pid=2, res=2160, extra=HDR4K, name="UHD")
        p1 = profile(self.model, "radarr", pid=1, res=1080, extra=HDR4K)
        p3 = profile(self.model, "radarr", pid=3, res=2160, name="UHD no HDR")
        arr = FixArr("radarr", [movie(1, "DV Only", 2), movie(2, "Wrong Profile", 1), movie(3, "No HDR Scores", 3),
                                movie(4, "Fine HDR", 2)],
                     [mfile(11, 1, ["DV (w/o HDR fallback)", "DV Boost"], -6000), mfile(12, 2, [], 3000),
                      mfile(13, 3, [], 3000), mfile(14, 4, ["DV Boost", "HDR", "HDR10+ Boost"], 4600)], [p1, p4, p3])
        dv = "Dolby Vision with no HDR10 fallback: wrong colors on players without DV"
        self.write_reports(ha={"radarr": {"app": "radarr", "rows": [
            self.ic_row(1, 11, [dv]), self.ic_row(2, 12, ["SDR at 2160p: an HDR release likely exists"]),
            self.ic_row(3, 13, ["SDR at 2160p: an HDR release likely exists"]),
            self.ic_row(4, 14, ["x: TRaSH lists it for generated (not studio) dynamic HDR"])]}})
        rows, listed = T.fix_lane_targets(self.model, {"radarr": (arr, "radarr", "6")}, dict(SW), {}, ["hdr"])
        self.assertEqual([(r["title"], r["gain"]) for r in rows], [("DV Only", 1600 - (-9000))])
        why = {x["title"]: x["reason"] for x in listed}
        self.assertIn("doesn't reach 2160p", why["Wrong Profile"])
        self.assertIn("scores no HDR release higher", why["No HDR Scores"])
        self.assertIn("scores no HDR release higher", why["Fine HDR"])


# ---------------------------------------------------------------- badfile
class BadFileLane(FixBase):
    def setUp(self):
        super().setUp()
        p = profile(self.model, "radarr")
        self.arr = FixArr("radarr", [movie(1, "Broken"), movie(2, "Broken But Top")],
                          [mfile(11, 1, [], 3000, qualityCutoffNotMet=True, sceneName="Broken.2001.1080p-GRP",
                                 releaseGroup="GRP", size=1234),
                           mfile(12, 2, [], 3000, qualityCutoffNotMet=False)], [p])
        self.write_reports(ic={"radarr": {"app": "radarr", "rows": [
            self.ic_row(1, 11, ["no audio track"], title="Broken"),
            self.ic_row(2, 12, ["runs 20 min, expected about 120 (cut short, or a sample)"], title="Broken But Top"),
            self.ic_row(2, 12, ["audio is rus; wanted English"])]}})
        self.clients = {"radarr": (self.arr, "radarr", "6")}

    def test_targets_and_cant(self):
        rows, listed = T.fix_lane_targets(self.model, self.clients, dict(SW), {}, ["badfile"])
        self.assertEqual([r["title"] for r in rows], ["Broken"])
        self.assertEqual(self.on_its_way_out(self.arr, "badfile"), ([], []))
        self.assertEqual(rows[0]["release"][0]["scene"], "Broken.2001.1080p-GRP")
        self.assertEqual([x["title"] for x in listed], ["Broken But Top"])
        self.assertIn("won't grab another copy", listed[0]["reason"])

    def test_same_release_back_rests_90_days(self):
        rows, _ = T.fix_lane_targets(self.model, self.clients, dict(SW), {}, ["badfile"])
        key = T.target_key(rows[0])
        meta = {key: {"lane": "badfile", "last": time.time() - 86400, "bad": rows[0]["release"]}}
        # the grab came in: a new file id, the same release
        self.arr.files[0].update(id=99)
        now = time.time()
        rows2, listed = T.fix_lane_targets(self.model, self.clients, dict(SW), meta, ["badfile"], now)
        self.assertAlmostEqual(meta[key]["next"], now + 90 * 86400, delta=5)
        self.assertEqual(meta[key]["fix_rest"], "the same release came back")
        self.assertTrue(any(x.get("rested") and "use Replace file" in x["reason"] for x in listed), listed)
        self.assertIn("resting until", T.plan_skip(dict(rows[0]), meta, {}, None, set(), dict(SW), now))

    def test_a_different_release_does_not_rest(self):
        rows, _ = T.fix_lane_targets(self.model, self.clients, dict(SW), {}, ["badfile"])
        key = T.target_key(rows[0])
        meta = {key: {"lane": "badfile", "bad": rows[0]["release"]}}
        self.arr.files[0].update(id=99, sceneName="Broken.2001.1080p-OTHER", releaseGroup="OTHER", size=999)
        T.fix_lane_targets(self.model, self.clients, dict(SW), meta, ["badfile"])
        self.assertFalse(meta[key].get("next"))

    def test_two_empty_searches_rest_90_days(self):
        t, sw = 1_000_000, {"snooze_after": 3}
        m = {"lane": "badfile"}
        T.bump_streak(m, sw, t)
        self.assertFalse(m.get("next"))
        T.bump_streak(m, sw, t)
        self.assertEqual((m["next"], m["fix_rest"]), (t + 90 * 86400, "2 empty searches"))
        other = {"lane": "cf_score"}
        T.bump_streak(other, sw, t)
        T.bump_streak(other, sw, t)
        self.assertFalse(other.get("next"))                    # the other lanes keep snooze_after (3)
        # settle_snoozes: a search whose result is "nothing" counts as empty the same way
        meta = {"radarr:1:": {"lane": "badfile", "streak": 1, "pending": t - 7200}}
        _testenv.result_row(self.model, "radarr:1:", t - 7200, "nothing", lane="badfile")
        T.settle_snoozes(self.model, meta, sw, now_ts=t)
        self.assertEqual(meta["radarr:1:"]["fix_rest"], "2 empty searches")

    def test_rank_data_change_keeps_the_rest(self):
        meta = {"_data_sha": "old", "radarr:1:": {"lane": "badfile", "streak": 2, "next": time.time() + 86400 * 80,
                                                  "fix_rest": "2 empty searches"},
                "radarr:2:": {"lane": "cf_score", "streak": 3, "next": time.time() + 86400}}
        T.save_meta(self.model, meta)
        m = T.load_meta(self.model)
        self.assertGreater(m["radarr:1:"]["next"], time.time())
        self.assertEqual(m["radarr:2:"]["next"], 0)


# ---------------------------------------------------------------- config, report, page, no deletes
class ConfigReportPage(FixBase):
    def test_lanes_config_check(self):
        T.sweep_extras_check({"sweep": {"lanes": {"language": 3, "hdr": None, "badfile": 0, "_why": "x"}}})
        for bad in ({"language": -1}, {"bogus": 2}, {"hdr": 1.5}, {"badfile": True}, {"x264": 99999}):
            with self.assertRaises(T.Abort):
                T.sweep_extras_check({"sweep": {"lanes": bad}})

    def test_search_report_and_page(self):
        p = profile(self.model, "radarr")
        arr = FixArr("radarr", [movie(1, "Tagged Dub"), movie(2, "Untagged Dub")],
                     [mfile(11, 1, ["Not original language"], -9000), mfile(12, 2, [], 0)], [p])
        self.clients = {"radarr": (arr, "radarr", "6")}
        self.write_reports(ic={"radarr": {"app": "radarr", "rows": [
            self.ic_row(2, 12, ["audio is rus; wanted English"], title="Untagged Dub")]}})
        rep = T.fix_lane_report(self.model, dict(SW), {})
        self.assertEqual(rep["language"]["targets"], 1)
        self.assertEqual(rep["language"]["rows"][0]["skip"], T.LANE_OFF_WORDS.format(lane="language"))
        self.assertEqual(rep["language"]["cant"][0]["title"], "Untagged Dub")
        self.assertEqual(arr.sent, [])
        full = {"at": "2026-12-14T05:45:00", "lanes": {L: {"per_day": T.sweep_lanes({}).get(L), "today": 0}
                                                         for L in T.LANE_ORDER}, "fix_lanes": rep}
        html = S.render_search(S.clean_report("search", full), libs={"radarr": {"app": "radarr"}})
        self.assertIn("Wrong audio language", html)
        self.assertIn("off until you set a daily limit", html)
        self.assertIn("its name doesn&#x27;t say the language", html.replace("&#39;", "&#x27;"))
        self.assertIn("/title?lib=radarr&amp;id=2", html.replace("&amp;", "&").replace("&", "&amp;"))
        self.assertIn("Fix", html)

    def test_no_delete_in_the_fix_lanes(self):
        for fn in (T.fix_lane_targets, T._fix_library, T._fix_item, T.fix_lane_report, T.bump_streak,
                   T.release_mark, T.same_release, T.profile_max_res, T._fix_findings):
            src = inspect.getsource(fn)
            for bad in ("deleteFiles", "DELETE", ".delete(", "blocklist", ".post(", ".put(", "removeFromClient"):
                self.assertNotIn(bad, src, f"{fn.__name__} has {bad}")
        # the run loop sends a fix-lane target only through search_target (MoviesSearch / EpisodeSearch / SeasonSearch)
        st = inspect.getsource(T.search_target)
        self.assertNotIn("delete", st.lower())
        self.assertFalse(re.search(r"\b(?:DELETE|deleteFiles)\b", inspect.getsource(T.sweep_plan)))


if __name__ == "__main__":
    unittest.main()
