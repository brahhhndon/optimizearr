"""Bazarr (sub-audit), Seerr (requests-audit) and SABnzbd (usenet-audit): read-only checks against fakes. Offline.
Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402


class FakeSide:
    """a GET-only fake: answers by path (a dict, or a callable of the params). It has no write method at all."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def get(self, path, **params):
        self.calls.append((path, params))
        key = path if path != "/api" else "/api:" + params.get("mode", "")
        a = self.answers.get(key)
        if isinstance(a, Exception):
            raise a
        return copy.deepcopy(a(params) if callable(a) else a)


def mi(audio, subs="", codec="x265"):
    return {"videoCodec": codec, "audioCodec": "EAC3", "audioLanguages": audio, "subtitles": subs, "runTime": "1:40:00"}


class Base(RV.Base):
    def setUp(self):
        super().setUp()
        self.writes = []
        for mem in (self.radarr, self.sonarr, self.disney):
            for verb in ("post", "put", "delete"):
                setattr(mem, verb, lambda *a, _v=verb, **k: self.writes.append((_v, a)))
        self.addCleanup(lambda: self.assertEqual(self.writes, [], "Read only commands must not write"))


# ---------------------------------------------------------------- sub-audit
class SubAudit(Base):
    def setUp(self):
        super().setUp()
        self.radarr.items += [
            {"id": 21, "title": "Parasite", "year": 2019, "qualityProfileId": 1, "monitored": True, "tmdbId": 496243,
             "originalLanguage": {"name": "Korean"}},
            {"id": 22, "title": "Oldboy", "year": 2003, "qualityProfileId": 1, "monitored": True,
             "originalLanguage": {"name": "Korean"}},
            {"id": 23, "title": "Amelie", "year": 2001, "qualityProfileId": 1, "monitored": True,
             "originalLanguage": {"name": "French"}},
            {"id": 24, "title": "Mystery", "year": 2001, "qualityProfileId": 1, "monitored": True,
             "originalLanguage": {"name": "Korean"}}]
        self.radarr.files += [
            {"id": 121, "movieId": 21, "size": 5e9, "mediaInfo": mi("kor")},
            {"id": 122, "movieId": 22, "size": 5e9, "mediaInfo": mi("kor", "eng/kor")},
            {"id": 123, "movieId": 23, "size": 5e9, "mediaInfo": mi("fre")},
            {"id": 124, "movieId": 24, "size": 5e9, "mediaInfo": mi("")}]
        for f in self.radarr.files[:3]:
            f["mediaInfo"]["audioLanguages"] = "eng"
        self.model.c["bazarr"] = [{"name": "bazarr", "url": "http://bazarr:6767", "api_key_env": "BZ_TEST",
                                   "instances": ["radarr", "sonarr"]}]
        self.bz = FakeSide({
            "/api/movies": {"data": [{"radarrId": 23, "subtitles": [
                {"code2": "en", "code3": "eng", "name": "English", "path": "/movies/Amelie.en.srt"}]},
                {"radarrId": 22, "subtitles": [{"code2": "en", "name": "English", "path": None}]}], "total": 2},
            "/api/movies/wanted": {"data": [], "total": 3}, "/api/episodes/wanted": {"data": [], "total": 0},
            "/api/system/health": {"data": [{"object": "Sonarr", "issue": "cannot connect"}]},
            "/api/providers": {"data": [{"name": "opensubtitlescom", "status": "Throttled", "retry": "1 hour"}]},
            "/api/episodes": {"data": []}})

    def test_bazarrs_empty_allowed_hosts_is_a_note(self):
        self.bz.base = "http://bazarr:6767"
        warn = "Host name checking disabled. Add the host names you use"
        self.bz.answers["/api/system/health"]["data"].append({"object": "Security", "issue": warn})
        b = self.audit()["bazarr"]["bazarr"]
        self.assertEqual(b["health"], ["Sonarr: cannot connect"])
        self.assertEqual(b["notes"][0], "Security: " + warn)
        self.assertIn("include bazarr:", b["notes"][1])

    def audit(self, **kw):
        return T.sub_audit(self.model, {k: v for k, v in self.clients.items() if k in ("radarr", "sonarr")},
                           make_bazarr=kw.get("make", lambda conf: self.bz))

    def test_radarr_embedded_sidecar_and_missing(self):
        r = self.audit()["instances"]["radarr"]
        self.assertEqual((r["need"], r["embedded"], r["sidecar"]), (4, 1, 1), r)
        self.assertEqual(sorted(x["title"] for x in r["missing"]), ["Mystery", "Parasite"])
        mystery = next(x for x in r["missing"] if x["title"] == "Mystery")
        self.assertEqual(mystery["audio"], "Korean")              # no audio language: the original language decides

    def test_a_dub_of_an_english_title_is_marked_for_replacing(self):
        self.radarr.items.append({"id": 25, "title": "Dumbo", "year": 1941, "qualityProfileId": 1, "monitored": True,
                                  "titleSlug": "dumbo-1941", "originalLanguage": {"name": "English"}})
        self.radarr.files.append({"id": 125, "movieId": 25, "size": 5e9, "mediaInfo": mi("fre")})
        r = self.audit()["instances"]["radarr"]
        dumbo = next(x for x in r["missing"] if x["title"] == "Dumbo")
        self.assertEqual((dumbo["dub"], dumbo["original"], dumbo["slug"]), (True, "English", "dumbo-1941"))
        parasite = next(x for x in r["missing"] if x["title"] == "Parasite")
        self.assertEqual((parasite["dub"], parasite["original"]), (False, "Korean"))   # a foreign original: subtitles

    def test_english_audio_and_unknown_original_are_not_flagged(self):
        r = self.audit()["instances"]["radarr"]
        self.assertNotIn("Fast Five", [x["title"] for x in r["missing"]])
        self.assertIsNone(T.needs_subs({"mediaInfo": mi("und")}, {"originalLanguage": {"name": "Unknown"}}, ["English"]))
        self.assertIsNone(T.needs_subs({"mediaInfo": mi("eng/kor")}, {}, ["English"]))
        self.assertEqual(T.needs_subs({"mediaInfo": mi("kor")}, {}, ["Korean", "English"]), None)

    def test_region_codes_and_any_are_not_flagged(self):
        # live: "Sweetpea S2: audio en-gb" was listed as needing English subtitles; Arthur's "any" too
        self.assertIsNone(T.needs_subs({"mediaInfo": mi("en-gb")}, {}, ["English"]))
        self.assertIsNone(T.needs_subs({"mediaInfo": mi("en")}, {}, ["English"]))
        self.assertIsNone(T.needs_subs({"mediaInfo": mi("any")}, {"originalLanguage": {"name": "English"}}, ["English"]))
        self.assertEqual(T.needs_subs({"mediaInfo": mi("ko-kr")}, {}, ["English"]), "ko-kr")

    def test_subtitle_streams_first(self):
        m = {"subtitleStreams": [{"language": "eng"}, {"language": ""}], "subtitles": "fre"}
        self.assertEqual(T.subtitle_langs(m), ["eng"])
        self.assertEqual(T.subtitle_langs({"subtitles": "eng / kor"}), ["eng", "kor"])

    def test_a_forced_track_is_not_a_subtitle_for_the_film(self):
        one = {"subtitleStreams": [{"language": "eng", "forced": True}, {"language": "kor"}]}
        self.assertEqual(T.subtitle_langs(one), ["kor"])
        # the arr's flat list doesn't say; the file check's own read of the tracks does
        self.assertEqual(T.subtitle_langs({"subtitles": "eng/kor"}, {"subs": [{"lang": "eng", "forced": True},
                                                                              {"lang": "kor", "forced": False}]}), ["kor"])
        self.bz.answers["/api/movies"]["data"][0]["subtitles"][0]["forced"] = True
        self.radarr.files[-3]["mediaInfo"].update(subtitleStreams=[{"language": "eng", "forced": True}])
        r = self.audit()["instances"]["radarr"]
        self.assertEqual((r["embedded"], r["sidecar"]), (0, 0), r)
        self.assertEqual(sorted(x["title"] for x in r["missing"]), ["Amelie", "Mystery", "Oldboy", "Parasite"])
        # the write gate stays as careful as it was: such a file is not called one with no subtitle
        self.assertIsNone(T.nosub_problem({"mediaInfo": dict(mi("kor"), **one)}, {"originalLanguage": {
            "name": "Korean"}}, ["English"]))

    def test_the_arrs_names_for_a_language_variant_are_known(self):
        for name, tag in (("Portuguese (Brazil)", "por"), ("Spanish (Latino)", "spa")):
            self.assertIsNone(T.needs_subs({"mediaInfo": mi(tag)}, {}, [name]), name)
            self.assertIsNone(T.language_problem({"mediaInfo": mi(tag)}, {"originalLanguage": {"name": "English"}},
                                                 [name]), name)
        self.assertEqual(T.unknown_languages(["Portuguese (Brazil)", "spanish", "swa", "Klingonish"]), ["Klingonish"])

    def test_a_library_that_is_down_keeps_its_last_results_and_is_named(self):
        old = {"at": "2026-12-20T06:50:00", "instances": {"sonarr": {"languages": ["English"], "checked": 9, "need": 2,
               "embedded": 0, "sidecar": 0, "bazarr": None, "note": None,
               "missing": [{"title": "Old Show", "year": 2001, "files": 2, "audio": "kor", "subs": "none", "seasons": [1]}]}}}
        p = T.state_path(self.model, "sub-audit.json")
        T.write_json_atomic(p, old)
        self.model.c.pop("bazarr")
        self.clients.pop("sonarr")
        self.model.unreachable_ro, self.model.connect_errors = ["sonarr"], {"sonarr": "HTTP 401"}
        rc, out = self.run_cmd(T.cmd_sub_audit, show=40)
        with open(p) as fh:
            rep = json.load(fh)
        self.assertEqual((rc, rep["not_read"], rep["unread"]), (1, ["sonarr"], {"sonarr": "HTTP 401"}))
        self.assertEqual(rep["instances"]["sonarr"]["kept_at"], old["at"])
        self.assertEqual(rep["instances"]["sonarr"]["missing"][0]["title"], "Old Show")
        self.assertIn("1 library not read (sonarr)", out.strip().splitlines()[-1])
        # still down at the next run: the date stays the one of the last good read
        self.run_cmd(T.cmd_sub_audit, show=40)
        with open(p) as fh:
            self.assertEqual(json.load(fh)["instances"]["sonarr"]["kept_at"], old["at"])

    def test_per_instance_languages(self):
        self.model.c["sub_audit"] = {"languages": ["English"], "instances": {"radarr": ["Korean", "English"]}}
        r = self.audit()["instances"]["radarr"]
        self.assertEqual([x["title"] for x in r["missing"]], [])
        self.assertEqual(r["need"], 1)                             # only Amelie (French) now

    def test_bazarr_findings_and_unread_bazarr(self):
        rep = self.audit()
        b = rep["bazarr"]["bazarr"]
        self.assertEqual((b["wanted_movies"], b["health"], b["providers"][0]["status"]),
                         (3, ["Sonarr: cannot connect"], "Throttled"))

        def boom(conf):
            raise RuntimeError("environment variable BZ_TEST (the Bazarr API key) is not set")
        rep = self.audit(make=boom)
        self.assertIn("not set", rep["bazarr"]["bazarr"]["error"])
        r = rep["instances"]["radarr"]
        self.assertEqual(r["sidecar"], 0)
        self.assertIn("external subtitles are not counted", r["note"])

    def test_sonarr_episodes_and_sidecars(self):
        show = next(s for s in self.sonarr.items if s["title"] == "Silo")
        show["originalLanguage"] = {"name": "Korean"}
        self.sonarr.files += [
            {"id": 61, "seriesId": 3, "seasonNumber": 1, "size": 1e9, "mediaInfo": mi("kor")},
            {"id": 62, "seriesId": 3, "seasonNumber": 1, "size": 1e9, "mediaInfo": mi("kor")}]
        self.sonarr.episodes = [{"id": 701, "seriesId": 3, "seasonNumber": 1, "episodeFileId": 61},
                                {"id": 702, "seriesId": 3, "seasonNumber": 1, "episodeFileId": 62}]
        self.bz.answers["/api/episodes"] = lambda p: {"data": [{"sonarrEpisodeId": 701, "subtitles": [
            {"code3": "eng", "name": "English", "path": "/tv/x.en.srt"}]}]} if p.get("seriesid[]") == 3 else {"data": []}
        r = self.audit()["instances"]["sonarr"]
        silo = next(x for x in r["missing"] if x["title"] == "Silo")
        self.assertEqual((silo["files"], silo["seasons"], r["sidecar"]), (1, [1], 1))

    def test_one_library_that_cant_be_read_doesnt_stop_the_audit(self):
        real = self.sonarr.get

        def get(path):
            if path.startswith("/series"):
                raise RuntimeError("HTTP 500 on /series")
            return real(path)
        self.sonarr.get = get
        rep = self.audit()
        self.assertIn("not read", rep["instances"]["sonarr"]["note"])
        self.assertTrue(rep["instances"]["radarr"]["missing"])

    def test_command_output_and_rc(self):
        os.environ["BZ_TEST"] = "bazarr-test-key-123"
        self.addCleanup(os.environ.pop, "BZ_TEST", None)
        orig = T.SideClient.get
        T.SideClient.get = lambda s, path, **p: self.bz.get(path, **p)
        self.addCleanup(setattr, T.SideClient, "get", orig)
        rc, out = self.run_cmd(T.cmd_sub_audit, show=40)
        self.assertEqual(rc, 1)
        for s in ("NO SUBS  Parasite (2019): audio kor", "PROVIDER opensubtitlescom: Throttled", "SUB AUDIT:"):
            self.assertIn(s, out)
        self.assertNotIn("bazarr-test-key-123", out)
        self.assertTrue(os.path.exists(T.state_path(self.model, "sub-audit.json")))


# ---------------------------------------------------------------- config + client
class SideConfig(unittest.TestCase):
    def test_config_errors(self):
        c = {"instances": {"radarr": {}}}
        self.assertEqual(T.side_conf_errors(dict(c, bazarr={"url": "http://b:6767", "api_key_env": "K",
                                                             "instances": ["radarr"]})), [])
        self.assertTrue(T.side_conf_errors(dict(c, bazarr={"url": "http://b:6767", "api_key_env": "K",
                                                            "instances": ["nope"]})))
        self.assertTrue(T.side_conf_errors(dict(c, bazarr={"url": "http://b", "api_key": "secret"})))
        self.assertTrue(T.side_conf_errors(dict(c, seerr={"url": "seerr:5055", "api_key_env": "K"})))
        self.assertTrue(T.side_conf_errors(dict(c, sab={"url": "http://s", "api_key_env": "K", "apikey": "x"})))
        self.assertTrue(T.side_conf_errors(dict(c, sub_audit={"languages": "English"})))
        self.assertEqual(T.side_conf_errors(dict(c, sab={"url": "http://s:8080", "api_key_env": "K",
                                                          "path_map": {"/downloads": "/data/usenet"}})), [])

    def test_key_comes_from_the_environment_only(self):
        os.environ.pop("NO_SUCH_KEY_VAR", None)
        with self.assertRaises(RuntimeError) as cm:
            T.SideClient("Seerr", {"url": "http://seerr:5055", "api_key_env": "NO_SUCH_KEY_VAR"})
        self.assertIn("NO_SUCH_KEY_VAR", str(cm.exception))

    def test_header_query_and_redirect(self):
        os.environ["SIDE_TEST_KEY"] = "side-test-key-0001"
        self.addCleanup(os.environ.pop, "SIDE_TEST_KEY", None)
        seen = []

        class R:
            def __init__(self, req):
                seen.append(req)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            body = b'{"ok": 1}'

            def read(self, n=-1):
                return self.body if n < 0 else self.body[:n]
        orig = T._SIDE_OPENER.open
        T._SIDE_OPENER.open = lambda req, timeout=None: R(req)
        self.addCleanup(setattr, T._SIDE_OPENER, "open", orig)
        sc = T.SideClient("Seerr", {"url": "http://seerr:5055/", "api_key_env": "SIDE_TEST_KEY"}, header="X-Api-Key")
        self.assertEqual(sc.get("/api/v1/request", take=1), {"ok": 1})
        self.assertEqual(sc.get_obj("/api/v1/request", take=1), {"ok": 1})
        R.body = b'[1, 2]'                                   # a list where an object belongs: an error, not a crash
        with self.assertRaisesRegex(RuntimeError, "JSON object"):
            sc.get_obj("/api/v1/request")
        old_max = T.SIDE_READ_MAX
        T.SIDE_READ_MAX = 4
        self.addCleanup(setattr, T, "SIDE_READ_MAX", old_max)
        R.body = b'{"a": "long answer"}'
        with self.assertRaisesRegex(RuntimeError, "over"):
            sc.get("/api/v1/request")
        T.SIDE_READ_MAX = old_max
        R.body = b'{"ok": 1}'
        self.assertEqual(seen[-1].get_method(), "GET")
        self.assertNotIn("side-test-key", seen[-1].full_url)
        self.assertEqual(seen[-1].get_header("X-api-key"), "side-test-key-0001")
        sab = T.SideClient("SABnzbd", {"url": "http://sab:8080", "api_key_env": "SIDE_TEST_KEY"}, query="apikey")
        sab.get("/api", mode="queue")
        self.assertIn("apikey=side-test-key-0001", seen[-1].full_url)
        self.assertEqual(T.redact("x side-test-key-0001 y"), "x [redacted] y")
        req = T.urllib.request.Request("http://seerr:5055/api", headers={"X-Api-Key": "k"})
        with self.assertRaises(T.urllib.error.HTTPError):
            T._SideRedirect().redirect_request(req, None, 302, "Found", {}, "http://elsewhere/x")
        self.assertFalse(hasattr(sc, "post") or hasattr(sc, "put") or hasattr(sc, "delete"))


# ---------------------------------------------------------------- requests-audit
def req(i, kind, tmdb, status=2, media_status=3, created="2026-12-01T10:00:00.000Z", tvdb=None, seasons=(),
        is4k=False):
    return {"id": i, "type": kind, "status": status, "createdAt": created, "is4k": is4k,
            "requestedBy": {"displayName": "Sam"}, "seasons": [{"seasonNumber": s} for s in seasons],
            "media": {"tmdbId": tmdb, "tvdbId": tvdb, "status": media_status, "mediaType": kind}}


class RequestsAudit(Base):
    def setUp(self):
        super().setUp()
        self.model.c["sweep"] = {"skip_keep": True, "skip_specials": True}
        for i, m in enumerate(self.radarr.items):
            m["tmdbId"] = 1000 + m["id"]
        self.radarr.items.append({"id": 30, "title": "Wanted Film", "year": 2026, "qualityProfileId": 1,
                                  "monitored": True, "tmdbId": 1030, "isAvailable": True})
        self.radarr.items.append({"id": 31, "title": "Ignored Film", "year": 2026, "qualityProfileId": 1,
                                  "monitored": False, "tmdbId": 1031})
        self.reqs = [
            req(1, "movie", 1030), req(2, "movie", 1001), req(3, "movie", 1031), req(4, "movie", 999),
            req(5, "movie", 1002, status=1), req(6, "movie", 1003, status=4), req(7, "movie", 1002, status=3),
            req(8, "movie", 1002, media_status=5), req(9, "movie", 1002, status=5),
            req(10, "movie", 1002, created="2020-01-01T00:00:00.000Z")]
        self.sc = FakeSide({"/api/v1/request": lambda p: {"pageInfo": {"results": len(self.reqs)},
                                                          "results": self.reqs[p["skip"]:p["skip"] + p["take"]]},
                            "/api/v1/movie/999": {"title": "Not Added Film", "releaseDate": "2025-05-01"}})

    def audit(self):
        return T.requests_audit(self.model, {k: v for k, v in self.clients.items() if k in ("radarr", "sonarr")},
                                self.sc, days=60, now_ts=time.mktime((2026, 12, 6, 12, 0, 0, 0, 0, -1)))

    def test_a_film_not_released_yet_is_no_work_in_a_read_only_library_too(self):
        """1.1.6 (S4-3)"""
        next(m for m in self.radarr.items if m["id"] == 30)["isAvailable"] = False
        for mode in ("tiered", "protect"):
            self.model.c["instances"]["radarr"]["mode"] = mode
            b = {r["id"]: r for r in self.audit()["requests"]}
            self.assertIn("not released yet", b[1]["blocker"], mode)
            self.assertTrue(S.REQUEST_UNRELEASED_RX.search(b[1]["blocker"]))
            self.assertIn("isn't monitored", b[3]["blocker"])

    def test_one_blocker_per_open_request(self):
        rows = {r["id"]: r for r in self.audit()["requests"]}
        self.assertEqual(sorted(rows), [1, 2, 3, 4, 5, 6])          # declined, completed, available and old: left out
        self.assertIn("due in the missing lane", rows[1]["blocker"])
        self.assertIn("has the file; your media server hasn't shown it", rows[2]["blocker"])
        self.model.c["jellyfin"] = {"url": "http://jellyfin:8096"}
        self.assertIn("Jellyfin hasn't shown it", {r["id"]: r for r in self.audit()["requests"]}[2]["blocker"])
        self.assertIn("isn't monitored", rows[3]["blocker"])
        self.assertIn("no Radarr has it", rows[4]["blocker"])
        self.assertEqual((rows[4]["title"], rows[4]["year"]), ("Not Added Film", "2025"))
        self.assertEqual(rows[5]["blocker"], "waiting for approval in Seerr")
        self.assertIn("request failed", rows[6]["blocker"])
        self.assertEqual(rows[1]["requested_by"], "Sam")

    def test_one_title_that_cant_be_explained_doesnt_stop_the_audit(self):
        orig = T.why_not

        def boom(*a, **k):
            raise RuntimeError("HTTP 500 on /episodefile")
        T.why_not = boom
        try:
            rows = {r["id"]: r for r in self.audit()["requests"]}
        finally:
            T.why_not = orig
        self.assertIn("could not be read", rows[1]["blocker"])
        self.assertEqual(rows[5]["blocker"], "waiting for approval in Seerr")

    def test_a_radarr_that_is_down_makes_no_request_look_lost(self):
        self.model.unreachable = ["radarr-x"]
        self.model.c["instances"]["radarr-x"] = {"app": "radarr", "mode": "tiers"}
        rep = self.audit()
        r4 = next(r for r in rep["requests"] if r["id"] == 4)
        self.assertEqual((r4["note"], rep["not_read"]), ("unread", ["radarr-x"]))
        self.assertIn("radarr-x", r4["blocker"])
        self.assertNotIn("was removed", r4["blocker"])

    def test_a_request_is_judged_by_the_library_that_has_the_file(self):
        # the first library by name has the film unmonitored, another one has its file
        other = copy.deepcopy(self.radarr)
        other.items = [dict(next(m for m in self.radarr.items if m["id"] == 1), tmdbId=1031, title="Ignored Film")]
        self.clients["radarr-z"] = (other,) + tuple(self.clients["radarr"][1:])
        self.model.c["instances"]["radarr-z"] = dict(self.model.c["instances"]["radarr"])
        self.reqs = [req(3, "movie", 1031)]
        rep = T.requests_audit(self.model, {k: self.clients[k] for k in ("radarr", "radarr-z")}, self.sc, days=60,
                               now_ts=time.mktime((2026, 12, 6, 12, 0, 0, 0, 0, -1)))
        self.assertIn("radarr-z has the file", rep["requests"][0]["blocker"])

    def test_series_with_every_season_on_disk(self):
        show = next(s for s in self.sonarr.items if s["title"] == "Silo")
        show.update(tvdbId=555, seasons=[{"seasonNumber": 1, "monitored": True,
                                          "statistics": {"episodeFileCount": 10, "episodeCount": 10}}])
        self.reqs = [req(20, "tv", 77, tvdb=555, seasons=[1], media_status=4)]
        rows = self.audit()["requests"]
        self.assertIn("has every requested season", rows[0]["blocker"])

    def test_command_without_seerr_block(self):
        self.model.c.pop("seerr", None)
        rc, out = self.run_cmd(T.cmd_requests_audit, days=0)
        self.assertEqual(rc, 0)                                     # not set up: nothing to do (the job stays green)
        self.assertIn("needs a seerr block", out)


# ---------------------------------------------------------------- usenet-audit
NOW = 2_000_000_000


class UsenetAudit(unittest.TestCase):
    def snap(self, **kw):
        s = {"ok": True, "version": "4.4.0", "settings": {"direct_unpack": 1}, "warnings": [],
             "queue": {"status": "Downloading", "paused": False, "slots": [], "diskspace1": "500.5"}, "history": []}
        s.update(kw)
        return s

    def kinds(self, found):
        return [f["kind"] for f in found]

    def test_clean_snapshot_has_no_findings(self):
        self.assertEqual(T.usenet_findings(self.snap(), [], set(), now_ts=NOW), [])

    def test_paused_failed_busy_and_warnings(self):
        q = {"status": "Paused", "paused": True, "pause_int": "15", "diskspace1": "2.1",
             "slots": [{"status": "Paused", "filename": "Show.S01E01"}]}
        hist = [{"status": "Failed", "fail_message": "Aborted, cannot be completed - 12 articles missing"},
                {"status": "Failed", "fail_message": "Aborted, cannot be completed - 40 articles missing"},
                {"status": "Repairing", "name": "Movie.2024"}]
        found = T.usenet_findings(self.snap(queue=q, history=hist, warnings=["Server x: login failed"],
                                            settings={"direct_unpack": 0}), [], set(), now_ts=NOW)
        k = self.kinds(found)
        for want in ("paused", "item_paused", "failed", "post_processing", "warning", "setting"):
            self.assertIn(want, k)
        self.assertIn("2.1 GB free", found[0]["text"])
        self.assertIn("resumes in 15 min", found[0]["text"])
        self.assertIn("2 failed download(s)", next(f["text"] for f in found if f["kind"] == "failed"))

    def test_a_failed_download_s_address_is_masked_before_its_digits_go(self):
        hist = [{"status": "Failed", "fail_message": "Fetching https://ix.example/get/made9up8key failed"}]
        text = next(f["text"] for f in T.usenet_findings(self.snap(history=hist), [], set(), now_ts=NOW) if f["kind"] == "failed")
        self.assertIn("ix.example/[address hidden]", text)
        self.assertNotIn("made", text)

    def test_completed_but_not_imported(self):
        h = [{"status": "Completed", "nzo_id": "SABnzbd_nzo_a", "name": "A", "category": "tv",
              "completed": NOW - 10 * 3600, "storage": "/downloads/complete/tv/A"},
             {"status": "Completed", "nzo_id": "SABnzbd_nzo_b", "name": "B", "category": "tv",
              "completed": NOW - 10 * 3600},
             {"status": "Completed", "nzo_id": "SABnzbd_nzo_c", "name": "C", "category": "tv",
              "completed": NOW - 3600},
             {"status": "Completed", "nzo_id": "SABnzbd_nzo_d", "name": "D", "category": "Default",
              "completed": NOW - 10 * 3600}]
        found = T.usenet_findings(self.snap(history=h), [], {"SABnzbd_nzo_b"}, now_ts=NOW)
        self.assertEqual([f["text"].split(": ")[-1] for f in found], ["A [tv]"])   # B imported, C young, D no category
        self.assertEqual(T.usenet_findings(self.snap(history=h), [], set(), now_ts=NOW, all_read=False), [])
        pm = {"/downloads": "/mnt/usenet"}
        found = T.usenet_findings(self.snap(history=h), [], {"SABnzbd_nzo_b"}, pm, now_ts=NOW,
                                  exists=lambda p: False)
        self.assertEqual(found, [])                                 # gone from complete/: nothing to report
        found = T.usenet_findings(self.snap(history=h), [], {"SABnzbd_nzo_b"}, pm, now_ts=NOW,
                                  exists=lambda p: p == "/mnt/usenet/complete/tv/A")
        self.assertIn("still in complete/", found[0]["text"])

    def test_not_imported_says_its_size_and_who_took_it_off_the_queue(self):
        h = [{"status": "Completed", "nzo_id": f"SABnzbd_nzo_{k}", "name": k, "category": "tv", "bytes": 14e9,
              "completed": NOW - 10 * 3600} for k in ("A", "B")]
        a, b = T.usenet_findings(self.snap(history=h), [], set(), now_ts=NOW, removed={"sabnzbd_nzo_a": "not_upgrade"})
        self.assertEqual((a.get("removed"), b.get("removed")), ("not_upgrade", None))
        self.assertIn("14.0 GB", b["text"])

    def test_arr_rows_stuck_on_import(self):
        rows = [{"instance": "sonarr", "title": "Show.S01", "protocol": "usenet", "trackedDownloadState": "importBlocked",
                 "trackedDownloadStatus": "warning", "statusMessages": [{"messages": ["No files found"]}]},
                {"instance": "sonarr", "title": "Fine", "protocol": "usenet", "trackedDownloadState": "downloading",
                 "trackedDownloadStatus": "ok"}]
        found = T.usenet_findings(self.snap(), rows, set(), now_ts=NOW)
        self.assertEqual(self.kinds(found), ["arr_stuck"])
        self.assertIn("No files found", found[0]["text"])

    @staticmethod
    def sab_config(p):
        """SABnzbd's get_config: the whole section without a keyword (its keys too), one item with one"""
        misc = {"api_key": "SECRET", "nzb_key": "SECRET2", "password": "SECRET3", "direct_unpack": 1, "complete_dir": "/c"}
        kw = p.get("keyword")
        if not kw:
            return {"config": {"misc": misc}}
        return {"config": {"misc": {kw: misc[kw]}}} if kw in misc else {}

    def test_snapshot_keeps_only_allowlisted_settings(self):
        sab = FakeSide({"/api:version": {"version": "4.4.0"}, "/api:queue": {"queue": {"slots": []}},
                        "/api:history": {"history": {"slots": [{"status": "Completed", "completed": time.time()}]}},
                        "/api:warnings": {"warnings": [{"text": "w1"}]},
                        "/api:get_config": self.sab_config})
        s = T.sab_snapshot(sab)
        self.assertEqual(s["settings"], {"direct_unpack": 1, "complete_dir": "/c"})
        self.assertNotIn("SECRET", repr(s))
        cfg_calls = [c[1] for c in sab.calls if c[1].get("mode") == "get_config"]
        self.assertTrue(cfg_calls)
        self.assertTrue(all(c.get("keyword") in T.SAB_MISC_KEEP for c in cfg_calls), cfg_calls)   # never the section
        self.assertEqual(s["warnings"], ["w1"])
        self.assertTrue(all(c[1].get("output") == "json" for c in sab.calls))
        s = T.sab_snapshot(FakeSide({"/api:version": RuntimeError("SABnzbd: HTTP 403 on /api")}))
        self.assertFalse(s["ok"])

    def test_sweep_guard(self):
        m = type("M", (), {"c": {"sab": {"url": "http://s:8080", "api_key_env": "K"}}})()
        paused = lambda c: FakeSide({"/api:queue": {"queue": {"paused": True}}})
        self.assertEqual(T.sab_guard(m, {}, paused), "SABnzbd is paused")
        self.assertIsNone(T.sab_guard(m, {"sab_guard": False}, paused))
        self.assertIsNone(T.sab_guard(m, {}, lambda c: FakeSide({"/api:queue": {"queue": {"paused": False}}})))

        def boom(c):
            raise RuntimeError("down")
        self.assertIn("can't be read", T.sab_guard(m, {}, boom))   # unreadable: fails closed like every guard
        # a wrong key: SABnzbd answers 200 with an error, which is not an empty queue
        bad = lambda c: FakeSide({"/api:queue": {"status": False, "error": "API Key Incorrect"}})
        self.assertIn("API Key Incorrect", T.sab_guard(m, {}, bad))
        snap = T.sab_snapshot(FakeSide({"/api:version": {"status": False, "error": "API Key Incorrect"}}))
        self.assertFalse(snap["ok"])
        self.assertIsNone(T.sab_guard(type("M", (), {"c": {}})(), {}, paused))


class RedirectSafety(unittest.TestCase):
    def test_no_https_downgrade(self):
        for cls in (T._SideRedirect, T._PlexRedirect):
            req = T.urllib.request.Request("https://h:8080/api", headers={"X-Api-Key": "k"})
            with self.assertRaises(T.urllib.error.HTTPError):
                cls().redirect_request(req, None, 302, "Found", {}, "http://h:8080/api")

    def test_odd_sab_warning(self):
        sab = FakeSide({"/api:version": {"version": "4"}, "/api:queue": {"queue": {}},
                        "/api:history": {"history": {"slots": []}},
                        "/api:warnings": {"warnings": [{"type": "x"}, None, "plain"]},
                        "/api:get_config": {"config": {"misc": {}}}})
        self.assertEqual(T.sab_snapshot(sab)["warnings"], ["", "plain"])


class RedirectEdges(unittest.TestCase):
    def test_non_http_redirect_refused(self):
        for cls in (T._SideRedirect, T._PlexRedirect):
            req = T.urllib.request.Request("http://h:8080/api", headers={"X-Api-Key": "k"})
            with self.assertRaises(T.urllib.error.HTTPError):
                cls().redirect_request(req, None, 302, "Found", {}, "ftp://h:8080/api")

    def test_healthy_bazarr_providers_are_not_findings(self):
        bz = FakeSide({"/api/providers": {"data": [{"name": "opensubtitlescom", "status": "Good", "retry": "-"},
                                                   {"name": "podnapisi", "status": "Throttled", "retry": "1h"}]},
                       "/api/movies/wanted": {"total": 0}, "/api/episodes/wanted": {"total": 0},
                       "/api/system/health": {"data": []}})
        self.assertEqual([p["name"] for p in T.bazarr_report(bz)["providers"]], ["podnapisi"])

    def test_seerr_4k_request_follows_status4k(self):
        r = {"is4k": True, "status": 2, "media": {"status": 5, "status4k": 3}}
        self.assertEqual(T._seerr_media_status(r), 3)
        now = 1_800_000_000
        rows = [r, {"status": 2, "createdAt": None, "media": {"status": 3}}]
        sc = FakeSide({"/api/v1/request": {"results": rows, "pageInfo": {"results": 2}}})
        self.assertEqual(len(T.seerr_requests(sc, 60, now)), 2)      # a null createdAt doesn't end the paging

    def test_regional_subtitle_tags_count(self):
        self.assertTrue(T._lang_hit(["en-us"], T._lang_set(["English"])))
        self.assertFalse(T._lang_hit(["ko-kr"], T._lang_set(["English"])))

    def test_bazarr_paging_without_total(self):
        pages = [{"data": [{"i": i} for i in range(1000)]}, {"data": [{"i": 1}]}]
        from unittest import mock
        bc = mock.Mock(get=mock.Mock(side_effect=pages))
        self.assertEqual(len(T._bazarr_paged(bc, "/api/movies")), 1001)

    def test_bazarr_paging_refuses_a_wrong_shape(self):
        for bad in ([{"i": 1}], "<html>", {"data": "x"}):              # these read as "no rows" before
            with self.assertRaises(RuntimeError, msg=repr(bad)):
                T._bazarr_paged(FakeSide({"/api/movies": bad}), "/api/movies")
        self.assertEqual(T._bazarr_paged(FakeSide({"/api/movies": None}), "/api/movies"), [])

    def test_nzo_id_case(self):
        snap = {"queue": {}, "history": [{"nzo_id": "SABnzbd_nzo_ABC", "status": "Completed", "completed": 1,
                                          "name": "x", "category": "tv"}], "warnings": [], "settings": {}}
        out = T.usenet_findings(snap, [], {"sabnzbd_nzo_abc"}, now_ts=1_800_000_000)
        self.assertFalse([f for f in out if "imported" in f["text"].lower() and "x" in f["text"]], out)


class SeerrPaging(unittest.TestCase):
    """A reply without pageInfo read only the first 100 requests as if that were all of them"""

    def reqs(self, n):
        return [{"id": i, "type": "movie", "media": {"tmdbId": 1000 + i}, "createdAt": "2026-12-01T00:00:00.000Z",
                 "requestedBy": {"displayName": f"u{i}"}, "status": 2} for i in range(n)]

    def fake(self, rows, info=True):
        def page(p):
            out = {"results": rows[p["skip"]:p["skip"] + p["take"]]}
            if info:
                out["pageInfo"] = {"results": len(rows)}
            return out
        return FakeSide({"/api/v1/request": page})

    def test_without_page_info_every_page_is_read(self):
        rows = self.reqs(300)
        for info in (True, False):
            sc = self.fake(rows, info)
            self.assertEqual(len(T.ls_seerr_index(sc)), 300, info)
            self.assertEqual(len(sc.calls), 3 + (0 if info else 1), info)     # without it, one empty page ends it
        now = time.mktime((2026, 12, 6, 0, 0, 0, 0, 0, -1))
        self.assertEqual(len(T.seerr_requests(self.fake(rows, False), 60, now_ts=now)), 300)

    def test_a_wrong_shape_fails_closed_for_leaving_soon(self):
        for bad in ([], "<html>login</html>", {"results": "x"}, {"results": [1, 2]}):
            with self.assertRaises(RuntimeError, msg=repr(bad)):
                T.ls_seerr_index(FakeSide({"/api/v1/request": bad}))

    def test_a_seerr_that_ignores_skip_stops(self):
        rows = self.reqs(100)
        sc = FakeSide({"/api/v1/request": {"results": rows}})          # same full page forever, no pageInfo
        with self.assertRaises(RuntimeError):
            T.ls_seerr_index(sc, max_pages=5)
        self.assertEqual(len(sc.calls), 5)


if __name__ == "__main__":
    unittest.main()
