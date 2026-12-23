"""1.1.3, third live review, MEDIA: files no app has, joined films, empty files, requests still airing, held rows.
Each count that went down has a real case here that still counts. Offline; made-up titles and folders only."""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402
import test_side_services as SS  # noqa: E402
import test_storage_audit as SA  # noqa: E402
from test_decisions import FakePlex, FakeRadarr, pm  # noqa: E402
from test_fixhub import wj  # noqa: E402

MB = SA.MB


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(h)))


class Page(C.ServiceBase):
    def rows(self, area, **reports):
        svc = self.svc = self.service(jobs={})
        for k, v in reports.items():
            wj(svc.state_dir, k.replace("_", "-") + ".json", v)
        return [i for i in svc.fix_items() if i["area"] == area]


# ------------------------------------------------------------------ MEDIA-1, 4, 12
class Joined(unittest.TestCase):
    def check(self, movies, items, prev=()):
        m = type("M", (), {"c": {}, "state_dir": None})()
        arr = FakeRadarr([{"id": i, "title": t, "year": y, "tmdbId": tm, "path": os.path.dirname(p),
                           "movieFile": {"path": p, "dateAdded": "2026-11-01T00:00:00Z", "size": sz}}
                          for i, t, y, tm, p, sz in movies])
        return T.plex_check(m, {"radarr": (arr, "radarr", "6")}, FakePlex(items), {"path_map": {"/media": "/data/media"}},
                            list(prev))[0]

    A = (1, "Harbor Lights", 2001, 11, "/data/media/movies/Harbor Lights (2001)/a.mkv", 9)
    B = (2, "Harbour Nights", 2009, 22, "/data/media/movies/Harbour Nights (2009)/b.mkv", 9)

    def test_two_films_joined_and_a_file_no_app_has(self):
        f = [x[4].replace("/data", "", 1) for x in (self.A, self.B)]
        two = self.check([self.A, self.B], [pm("Harbor Lights", f)])["duplicates"][0]
        self.assertEqual(([t["title"] for t in two["titles"]], two["loose"]), (["Harbor Lights", "Harbour Nights"], 0))
        one = self.check([self.A], [pm("Harbor Lights", f)])["duplicates"][0]
        self.assertEqual(([t["title"] for t in one["titles"]], one["loose"]), (["Harbor Lights"], 1))
        for plex in (True, False):
            what, fix = S.ms_versions_words(two, "Plex", plex)
            self.assertIn("joined 2 different films into one: Harbor Lights (2001) and Harbour Nights (2009)", what)
            self.assertIn("delete neither", fix)
            self.assertIn("Split Apart, then Fix Match" if plex else "Identify", fix)
        for r in (one, {"files": f}, {"titles": [], "loose": 2}):       # a file no app has; an older report; no app at all
            self.assertNotRegex(S.ms_versions_words(r, "Plex", True)[1], r"(?i)\bdelete (it|the other|the one)")
        # one film in two libraries: the only case where a delete is named, in the app and not in Plex
        same = dict(two, titles=two["titles"][:1])
        self.assertIn("delete the one you don't want in Radarr/Sonarr, not in Plex", S.ms_versions_words(same, "Plex", True)[1])

    def test_watched_in_one_library_is_not_lost(self):
        a, b = (pm("Harbor Lights", [f"/media/movies/{x}.mkv"], viewed=v, rk=k) for x, v, k in (("a", True, 1), ("b", False, 2)))
        b["Guid"] = a["Guid"]                                          # the 1080p and the 4K copy of one film
        self.assertEqual(self.check([self.A], [a, b], ["tmdb://1"])["watched_lost"], [])
        a["viewCount"] = 0                                             # neither is watched now: lost, once
        r = self.check([self.A], [a, b], ["tmdb://1"])
        self.assertEqual((len(r["watched_lost"]), r["counts"]["watched_lost"]), (1, 1))

    def test_an_empty_file_keeps_its_size(self):
        self.assertEqual(self.check([self.A[:5] + (0,)], [])["missing"][0]["size"], 0)


class PlexRows(Page):
    REP = {"at": "2026-12-20T10:00:00", "machine": "abc123def456", "counts": {}, "sections": [],
           "unmatched": [{"section": "Movies", "title": "Odd Concert", "year": 2012, "rk": "77"}],
           "duplicates": [{"section": "Movies", "title": "Harbor Lights", "rk": "78", "files": ["/m/a.mkv", "/m/b.mkv"],
                           "titles": [{"title": "Harbor Lights", "year": 2001}, {"title": "Harbour Nights", "year": 2009}],
                           "loose": 0}],
           "missing": [{"instance": "radarr", "title": "Harbor Lights", "year": 2001, "path": "/m/a.mkv", "id": 1, "size": 0},
                       {"instance": "radarr", "title": "Harbour Nights", "year": 2009, "path": "/m/b.mkv", "id": 2, "size": 5}]}

    def test_buttons_and_advice(self):
        svc = self.service(jobs={})
        svc.cfg["plex"] = {"url": "http://plex.test:32400", "token_env": "X"}
        wj(svc.state_dir, "plex-check.json", self.REP)
        its = {i["what"] + i["detail"][:12]: i for i in svc.fix_items() if i["area"] == "plex"}
        self.assertEqual(len(its), 4)
        for k, i in its.items():
            if "unmatched" in i["detail"] or "joined" in i["detail"]:
                self.assertFalse(i.get("acts"), k)
                self.assertRegex(dict(i["ext"])["Open in Plex"],
                                 r"^http://plex\.test:32400/web/index\.html#!/server/abc123def456/details\?key=%2Flibrary%2Fmetadata%2F7[78]\Z")
        empty, = [i for i in its.values() if "0 bytes" in i["detail"]]
        self.assertIn("Replace file…", empty["fix"])
        full, = [i for i in its.values() if "/m/b.mkv" in i["detail"]]
        self.assertNotIn("empty", full["detail"])

    def test_no_server_id_no_link(self):
        for m in (None, "", "a/b\n", "x'\"><"):
            self.assertIsNone(S.plex_web_item_url("http://p:1", m))
        self.assertIsNone(S.plex_web_item_url("javascript:1", "abc123def456"))


# ------------------------------------------------------------------ MEDIA-2
class Empty(RV.Base):
    def f(self, fid, size, name="Example Sitcom - S01E{:02d}.mkv", season=1, mi=None):
        return {"id": fid, "seriesId": 2, "seasonNumber": season, "size": size, "relativePath": name.format(fid),
                "path": "/data/media/tv/Example Sitcom/" + name.format(fid), "quality": {"quality": {"resolution": 720}},
                "dateAdded": "2026-11-01T00:00:00Z", **({"mediaInfo": mi} if mi else {})}

    def test_what_is_empty_and_what_is_not(self):
        bad = T.empty_file(self.f(1, 0), 0)
        self.assertIn("0 bytes", bad)
        self.assertIn("can't be the whole thing", T.empty_file(self.f(1, 900_000), 45))
        for f, mins in ((self.f(1, 900_000, "Show - sample.mkv"), 45), (self.f(1, 900_000, "Making of - featurette.mkv"), 45),
                        (self.f(1, 900_000, season=0), 45), (self.f(1, 900_000), 5), (self.f(1, 900_000), None),
                        (self.f(1, 90_000_000), 45), (self.f(1, 900_000, mi={"videoCodec": "x264"}), 45),
                        (self.f(1, None), 45)):
            self.assertIsNone(T.empty_file(f, mins), f)

    def test_the_import_check_lists_it_with_replace_file(self):
        self.sonarr.files[:] = [self.f(21, 0), self.f(22, 0, season=0), self.f(23, 700 * MB)]
        rc, out = self.run_cmd(T.cmd_import_check, days=0)
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.model.state_dir, "import-check.json")) as fh:
            rows = json.load(fh)["instances"]["sonarr"]["rows"]
        self.assertEqual([r["file_id"] for r in rows], [21, 22])
        self.assertEqual(S.import_problem_kind(rows[0]["problems"])[1], "Empty or far too small")
        self.assertEqual(min(S.IMPORT_KIND_RANK.values()), S.IMPORT_KIND_RANK["Empty or far too small"])
        self.assertEqual(set(S.IMPORT_KIND_RANK), set(S.IMPORT_KIND_CODE))
        self.assertEqual(len(S.IMPORT_PROBLEM_FIX), len(S.IMPORT_PROBLEM_KINDS))


# ------------------------------------------------------------------ MEDIA-3, 9
class SecondCopy(unittest.TestCase):
    def test_only_a_proven_copy_is_second(self):
        tv = "/tv/Harbor/Season 1/"
        kept = [tv + "Harbor - S01E01 - Pilot [WEB].mkv", tv + "Harbor - S01E02 - Tide [WEB].mkv", tv + "Harbor - S00E03 - Reel.mkv"]
        for name, want in (("Harbor - S01E02 - Tide.mkv", True), ("Harbor - S01E01 - Pilot.mkv", False), ("harbor.2001.s01e01.720p.mkv", True), ("harbor.s01e01.720p.mkv", False),
                           ("Harbor - S01E01E02 - Pilot + Tide.mkv", False), ("harbor.2001.s01e01e02.mkv", True),
                           ("Harbor - S01E01 - Another Story.mkv", False), ("harbor.S01E02E03.mkv", False),
                           ("harbor.S01E01-03.mkv", False), ("Harbor - S00E03 - Reel.avi", True), ("harbor.s00e03.mkv", False),
                           ("Harbor making of.mkv", False)):
            self.assertEqual(bool(T.second_copy_of(tv + name, kept, False, "Harbor", 2001)), want, name)
        mv = "/m/The Harbor (2001)/"
        for name, want in (("The.Harbor.2001.1080p.mkv", True), ("The Harbor (1974).mkv", False), ("The Harbor cd1.mkv", False),
                           ("Bonus Reel.mkv", False), ("The Harbor (2001) Part 2.mkv", False)):
            self.assertEqual(bool(T.second_copy_of(mv + name, [mv + "The Harbor (2001) [x265].mkv"], True, "The Harbor", 2001)),
                             want, name)
        self.assertIsNone(T.second_copy_of(mv + "The Harbor.mkv", [], True, "The Harbor", 2001))

    def test_season_folders(self):
        for p, want in (("/tv/Show (2001)/Show Season 4/x.mkv", "/tv/Show (2001)"), ("/tv/Show/Show Specials/x.mkv", "/tv/Show"),
                        ("/tv/Show/Season 1/x.mkv", "/tv/Show"), ("/movies/Open Season 2006/x.mkv", "/movies/Open Season 2006"),
                        ("/tv/Comedy Specials/x.mkv", "/tv/Comedy Specials")):
            self.assertEqual((T.title_folder(p), S.title_folder(p)), (want, want))


class Walk(SA.StorageBase):
    def test_each_file_says_if_another_copy_is_kept(self):
        mv = os.path.join(self.md, "media", "movies")
        SA.mk(os.path.join(mv, "Fast Five (2011)", "Fast Five (2011).mkv"), 90 * MB)
        two = SA.mk(os.path.join(mv, "Fast Five (2011)", "Fast.Five.2011.old.mkv"), 60 * MB)
        os.link(two, os.path.join(self.tmp, "seeding.mkv"))
        SA.mk(os.path.join(mv, "Hacksaw Ridge (2016)", "Hacksaw.Ridge.2016.old.mkv"), 60 * MB)      # the kept one is a 2 MB stub
        SA.mk(os.path.join(mv, "Stray (1999)", "Stray.1999.mkv"), 60 * MB)
        _rc, out, rep = self.audit()
        got = {os.path.basename(r["path"]): (r["why"], r.get("owner"), r.get("linked"), r.get("kept")) for r in rep["fs"]["untracked"]}
        self.assertEqual(got, {"Fast.Five.2011.old.mkv": ("second", "radarr", True, "Fast Five (2011).mkv"),
                               "Hacksaw.Ridge.2016.old.mkv": ("not-matched", "radarr", None, None),
                               "Stray.1999.mkv": ("no-title", None, None, None)})
        self.assertIn("1 second copy (0.1 GB), 2 maybe the only copy", out)


class Strays(Page):
    def fs(self, *rows):
        return {"at": "2026-12-20T10:00:00", "duplicates": [], "fs": {"ran": True, "not_linked": [], "untracked": [
            dict({"path": p, "gb": 10.0, "instances": ["radarr"], "age_days": 9}, **kw) for p, kw in rows]}}

    OWN = {"owner": "radarr", "owner_id": 1}

    def test_only_a_second_copy_is_space_to_free(self):
        rows = self.rows("storage", storage_audit=self.fs(
            ("/media/movies/Harbor (2001)/old.mkv", dict(self.OWN, why="second", kept="new.mkv", kept_files=["/k"])),
            ("/media/movies/Harbor (2001)/odd.mkv", dict(self.OWN, why="not-matched")),
            ("/media/movies/Twice (2002)/seeding.mkv", dict(self.OWN, why="second", kept="t.mkv", kept_files=["/k"], linked=True)),
            ("/media/movies/Lost (1999)/only.mkv", {"why": "no-title"})))
        by = {(i["what"], i["kind"]): i for i in rows}
        self.assertEqual(len(by), 4)
        self.assertEqual({k: v["free_gb"] for k, v in by.items()}, {
            ("Harbor (2001)", "second copy"): 10.0, ("Harbor (2001)", "not matched"): 0, ("Twice (2002)", "second copy"): 0,
            ("Lost (1999)", "not in any app"): 0})
        for (_t, k), i in by.items():
            if k == "second copy":
                self.assertIn("Kept: ", i["why"][0])
                continue
            self.assertIn("may be your only copy", i["detail"])
            self.assertIn("Don't delete", i["fix"])
            self.assertNotIn("quarantine", str(i.get("acts")))
        self.assertIn("up to about 10 GB to free", text(S.storage_ideas_head(rows, rows)[0]))
        self.assertEqual(len({i["id"] for i in rows}), 4)
        self.assertTrue(S.render_fix(rows, tab="storage"))

    def test_add_only_where_no_title_has_the_folder(self):
        def adds(why, **kw):
            i, = self.rows("storage", storage_audit=self.fs(("/media/movies/Lost (1999)/only.mkv", dict(kw, why=why))))
            return [a["do"] for a in i.get("acts") or [] if a["do"] == "add-title"]
        self.assertEqual(adds("no-title"), ["add-title"])
        self.assertEqual((adds("not-matched", **self.OWN), adds("second", kept="x.mkv", kept_files=["/k"], **self.OWN)), ([], []))

    def test_an_older_report_never_says_delete(self):
        i, = self.rows("storage", storage_audit=self.fs(("/media/movies/Lost (1999)/only.mkv", {})))
        self.assertIn("this check didn't look for another one", i["detail"])
        self.assertIn("Press Check again first", i["fix"])
        self.assertEqual((i["free_gb"], i.get("acts")), (0, None))
        # what the media server's check knows of it is said; its "second" was never proven
        for why, want in (("no-title", "no Radarr/Sonarr title has this folder"), ("second", "didn't look")):
            px = {"at": "2026-12-20T10:00:00", "counts": {}, "unmanaged": [{"section": "M", "title": "Lost", "why": why,
                  "count": 1, "files": ["/media/movies/Lost (1999)/only.mkv"]}]}
            i, = self.rows("storage", plex_check=px, storage_audit=self.fs(("/media/movies/Lost (1999)/only.mkv", {})))
            self.assertIn(want, i["detail"])

    def test_one_list(self):
        def un(files, count):
            px = {"at": "2026-12-20T10:00:00", "counts": {}, "unmanaged": [{"section": "M", "title": "Lost", "why": "no-title",
                  "count": count, "files": files}]}
            return self.rows("unmanaged", plex_check=px, storage_audit=self.fs(
                ("/media/movies/Lost (1999)/only.mkv", {"why": "no-title"})))
        self.assertEqual(un(["/media/movies/Lost (1999)/only.mkv"], 1), [])
        i, = un(["/media/movies/Lost (1999)/only.mkv", "/media/movies/Lost (1999)/short.mkv"], 2)     # the other still counts
        self.assertIn("1 file:", i["detail"])
        self.assertEqual(i["files"], ["/media/movies/Lost (1999)/short.mkv"])

    def test_a_hidden_row_stays_hidden_when_its_file_turns_out_second(self):
        svc = self.service(jobs={})
        wj(svc.state_dir, "storage-audit.json", self.fs(("/media/movies/Harbor (2001)/old.mkv", {})))
        a, = [i for i in svc.fix_items() if i["area"] == "storage"]
        svc.ignored[a["id"]] = "forever"
        wj(svc.state_dir, "storage-audit.json", self.fs(("/media/movies/Harbor (2001)/old.mkv", dict(self.OWN, why="second", kept="n", kept_files=["/k"]))))
        b, = [i for i in svc.fix_items() if i["area"] == "storage"]
        self.assertNotEqual(a["id"], b["id"])
        self.assertTrue(b["ignored"])


# ------------------------------------------------------------------ MEDIA-5
class Requests(SS.RequestsAudit):
    def one(self, eps, media=3, stats=(0, 0)):
        show = next(s for s in self.sonarr.items if s["title"] == "Silo")
        show.update(tvdbId=555, seasons=[{"seasonNumber": 1, "monitored": True,
                                          "statistics": {"episodeFileCount": stats[0], "episodeCount": stats[1]}}])
        eps = [{"id": k, "seasonNumber": 1, "episodeNumber": k, "monitored": m, "hasFile": h, "airDateUtc": f"2026-{d}T00:00:00Z"}
               for k, (d, h, m) in enumerate(eps, 1)]
        real = self.sonarr.get
        self.sonarr.get = lambda p, *a, **k: eps if p.startswith("/episode?") else real(p, *a, **k)
        self.reqs = [SS.req(20, "tv", 77, tvdb=555, seasons=[1], media_status=media)]
        try:
            return self.audit()["requests"][0]
        finally:
            self.sonarr.get = real

    def test_airing_and_not_started_are_notes_the_rest_count(self):
        new = self.one([("12-20", False, True), ("12-27", False, True)])
        self.assertEqual(new["note"], "unaired")
        self.assertRegex(new["blocker"], r"no episode has aired yet; the next one airs 2026-12-(19|20)")
        self.assertTrue(S.REQUEST_UNRELEASED_RX.search(new["blocker"]))
        half = self.one([("12-01", True, True), ("12-20", False, True)], 4, (1, 1))
        self.assertEqual(half["note"], "airing")
        # still problems: an aired episode is missing, the rest isn't monitored, Plex shows nothing of what is there
        self.assertNotIn("note", self.one([("12-01", False, True), ("12-20", False, True)]))
        off = self.one([("12-01", True, True), ("12-20", False, False)], 4, (1, 1))
        self.assertNotIn("note", off)
        self.assertIn("1 episode still to come is not monitored", off["blocker"])
        self.assertIn("hasn't shown them", self.one([("12-01", True, True), ("12-20", False, True)], 3, (1, 1))["blocker"])


class RequestRows(Page):
    def test_notes_are_not_counted(self):
        base = {"type": "tv", "year": 2026, "created": "2026-12-01", "instances": ["sonarr"]}
        rows = self.rows("requests", requests_audit={"at": "2026-12-20T10:00:00", "requests": [
            dict(base, id=1, title="Aa", note="airing", blocker="sonarr has every episode that has aired; the next one airs 2026-12-30"),
            dict(base, id=2, title="Bb", blocker="sonarr: not a sweep target: 7 monitored episode(s) not aired yet (or with no air "
                                                 "date), so not searched"),                             # an older report
            dict(base, id=3, title="Cc", blocker="sonarr has it but it isn't monitored")]})
        self.assertEqual([i["what"] for i in rows if S.fix_row_live(i)], ["Cc (2026)"])
        self.assertEqual(sorted(i["id"].rsplit(":", 1)[1] for i in rows if i.get("info")), ["airing", "unreleased"])


# ------------------------------------------------------------------ MEDIA-6
class Seasons(Page):
    def why(self, new="all", **st):
        s = {"id": 1, "title": "Show", "titleSlug": "show", "monitored": True, "status": "continuing", "monitorNewItems": new,
             "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": False, "statistics": st}]}
        return T.season_monitor_rows([s])

    def test_a_finished_season_is_not_missed(self):
        self.assertEqual(self.why(totalEpisodeCount=8, episodeFileCount=8), [])
        r, = self.why(totalEpisodeCount=8, episodeFileCount=5)
        self.assertIn("lacks 3 of its 8 episodes", r["why"])
        self.assertEqual(len(self.why()), 1)                                    # no numbers: still said
        self.assertEqual(len(self.why("none", totalEpisodeCount=8, episodeFileCount=8)), 1)    # new seasons are off: still said
        for r, want in ((r, "monitor season 2 on"), (self.why("none")[0], "set Monitor New Seasons to All on")):
            i, = self.rows("seasons", hygiene_audit={"at": "2026-12-20T10:00:00", "instances": {"sonarr": {"seasons": [r]}}})
            self.assertIn(want, i["fix"])


# ------------------------------------------------------------------ MEDIA-7, 8
class Held(Page):
    PROF = {"id": 1, "name": "HD", "cutoffFormatScore": 5600, "formatItems": [{"name": "Not original language", "score": -10000},
                                                                              {"name": "BR-DISK", "score": -10000}]}
    ITEM = {"id": 7, "originalLanguage": {"id": 21, "name": "Korean"}}

    def f(self, audio, *formats):
        return {"id": 1, "relativePath": "a.mkv", "customFormatScore": -7400, "mediaInfo": {"audioLanguages": audio, "audioCodec": "AAC"},
                "languages": [{"id": 1, "name": "English"}], "customFormats": [{"name": n} for n in formats or ("Not original language",)]}

    def test_the_audio_is_asked_and_the_guard_stays(self):
        x = T.false_language_block([self.f("kor/eng")], self.PROF, self.ITEM)
        self.assertEqual((x["orig"], x["audio"], x["stored"]), ("Korean", "kor/eng", ["English"]))
        for f, it in ((self.f("eng"), self.ITEM), (self.f(""), self.ITEM), (self.f("kor", "Not original language", "BR-DISK"), self.ITEM),
                      (self.f("kor"), {}), (self.f("kor"), None)):
            self.assertIsNone(T.false_language_block([f], self.PROF, it))
        r = {"season": ""}
        fs = [self.f("kor/eng")]
        T.hold_rows([r], lambda *_: None, (r, fs, fs, fs, self.PROF, "HD", {"sw": {}, "prov": {}, "compact_names": set(),
                                                                          "orig": {7: self.ITEM}}, "radarr", 7))
        self.assertEqual(r["guard"], "blocked")
        self.assertEqual(T._preview_row(r)["lang"], x)

    def held(self, *rows):
        return self.rows("held", sweep_preview={"at": "2026-12-20T10:00:00", "rows": [
            dict({"instance": "radarr", "app": "radarr", "id": k, "title": f"Film {k}", "season": "", "files_fp": "ab" * 8,
                  "files_n": 1, "files_names": ["a.mkv"]}, guard=r[0], why=r[1], holds=[[r[0], r[1]]], **(r[2] if len(r) > 2 else {}))
            for k, r in enumerate(rows, 1)]})

    DRIFT = ("drift", "its file scored 2,000 when it was grabbed and scores 0 now: the scores moved, not the file")
    HAND = ("handpicked", "its file was imported by hand")
    BLOCK = ("blocked", "its file carries 'Not original language' (-10,000)")

    def test_the_row_that_needs_you(self):
        rows = self.held(self.HAND, self.HAND, self.BLOCK + ({"lang": {"orig": "Korean", "audio": "kor", "stored": ["English"]}},),
                         self.BLOCK)
        mine, other = [i for i in rows if i["what"] == "Film 3"][0], [i for i in rows if i["what"] == "Film 4"][0]
        self.assertIn("It is a false match: the file's audio has Korean", mine["fix"])
        self.assertIn("Radarr has the file as English", mine["fix"])
        self.assertEqual(other["fix"], S.HELD_FIX_BLOCKED)
        self.assertEqual({i["what"] for i in S.fix_advice_order(rows)[:2]}, {"Film 3", "Film 4"})
        self.assertFalse(any(a["do"] == "sweep-allow" for a in mine.get("acts") or []))
        ctx = self.svc.title_context("radarr", 3, "Film 3")
        self.assertEqual([i["what"] for i in ctx["fix"]], ["Film 3"])
        st = S.title_state({"app": "radarr", "id": 3, "title": "Film 3", "monitored": True, "files": [{"score": -7400}],
                            "cutoff_score": 5600}, ctx)
        self.assertTrue(st["needs"], st)

    def test_the_line_counts_its_own_list(self):
        rows = self.held(self.DRIFT, self.HAND, self.DRIFT, self.BLOCK)
        h = S.render_fix(rows, area="held")
        self.assertIn("2 titles are held because the scores changed", text(h))
        href = re.search(r"href='([^']*)'>See just those", h).group(1)
        self.assertIn("area=held", href)
        q = S.urllib.parse.parse_qs(href.split("?")[1].replace("&amp;", "&"))["q"][0]
        only = S.row_filter(rows, S.filter_q(q), S.FIX_Q_FIELDS)
        self.assertEqual([i["what"] for i in only], ["Film 1", "Film 3"])
        self.assertIn("These 2 titles are held", text(S.render_fix(rows, area="held", q=q)))
        self.assertEqual(S.held_moved_line(self.held(self.HAND)), "")


# ------------------------------------------------------------------ MEDIA-10
class Gone(Page):
    def test_rows_about_a_title_the_app_no_longer_has(self):
        px = {"at": "2020-12-20T10:00:00", "counts": {}, "unmanaged": [
            {"section": "TV", "title": "Harbor", "why": "not-matched", "instance": "sonarr", "id": 9, "count": 2, "files": ["/t/a.mkv"]},
            {"section": "TV", "title": "Tides", "why": "not-matched", "instance": "sonarr", "id": 8, "count": 2, "files": ["/t/b.mkv"]}],
            "watched_lost": [{"instance": "sonarr", "title": "Harbor", "id": 9, "rk": "5"}]}
        self.rows("unmanaged", plex_check=px)
        self.svc.title_gone("sonarr", "9")

        def now():
            return {(i["area"], i["what"]): i for i in self.svc.fix_items() if i["area"] in ("unmanaged", "plex")}
        its = now()
        i = its[("unmanaged", "Harbor")]
        self.assertIsNone(i["link"])
        self.assertIn("Out of date: sonarr no longer has this title", i["detail"])
        self.assertIn("don't delete them", i["fix"])
        self.assertTrue(S.fix_row_live(i))                                      # its files are still there: still counted
        self.assertFalse(S.fix_row_live(its[("plex", "Harbor")]))
        self.assertIsNotNone(its[("unmanaged", "Tides")]["link"])
        self.svc.title_gone("sonarr", 9, False)
        self.assertNotIn("Out of date", now()[("unmanaged", "Harbor")]["detail"])
        self.svc.title_gone("sonarr", 9)
        wj(self.svc.state_dir, "plex-check.json", dict(px, at="2099-01-01T00:00:00"))      # a check since: as it says
        self.assertNotIn("Out of date", now()[("unmanaged", "Harbor")]["detail"])


# ------------------------------------------------------------------ MEDIA-11, 13, 14
class Words(Page):
    def test_every_label_of_a_file_in_no_app_looks_the_same(self):
        for k in set(S.UNTRACKED_KIND.values()):
            self.assertIn("pill p-note", S.kind_tag({"kind": k, "area": "storage"}))

    def test_a_torrent_row_never_names_the_torrents_size(self):
        def rows(**kw):
            r = dict({"hash": "a" * 40, "name": "T", "size": 50 * 10 ** 9, "files": ["x.nfo"]}, **kw)
            return {i["id"].rsplit(":", 1)[1]: i["detail"] for i in self.rows("torrents", torrent_audit={
                "at": "2026-12-20T10:00:00", "qbit_candidates": {"skip_files": [r], "tag_tracker": [r], "obsolete": [r]}})}
        d = rows(skip_size=3_400_000)
        self.assertEqual((d["skip_files"], d["tag_tracker"], d["obsolete"]), ("The files to skip are 3.4 MB in all", "", "50.0 GB"))
        self.assertNotRegex(rows()["skip_files"], r"\d+(\.\d+)? (GB|MB)")

    def test_two_savings_in_one_sentence(self):
        rep = {"days": 30, "instances": {"a": {"sweep": {"saved": 6 * 10 ** 9}, "space": {"30": {"saved": 3 * 10 ** 12}}}}}
        self.assertEqual(S.upgrades_all_saved(rep), 3 * 10 ** 12)
        fs = [{"lib": "a", "app": "radarr", "size": int(30e9), "codec": "x264"}]
        libs = {"a": {"mode": "tiered"}}
        w = text(S.storage_hogs_summary(fs, libs, S.upgrade_search_saved(rep), S.upgrades_all_saved(rep)))
        self.assertIn("Replacements saved 3 TB in 30 days, net. Of that, 6 GB came from this app's own searches.", w)
        w = text(S.storage_hogs_summary(fs, libs, (6 * 10 ** 9, 7), 3 * 10 ** 12))      # another window: never one sentence
        self.assertNotIn("Replacements saved", w)

    def test_a_media_page_counts_what_its_link_lists(self):
        pc = {"at": "2026-12-20T10:00:00", "counts": {"missing": 1, "duplicates": 2, "unmanaged": 40}, "instances": {}}
        for h in (S.plex_lead({"plex_check": pc}, {}), S.media_lead({"label": "Jellyfin", "server": "jellyfin", "check": pc}, {})):
            self.assertIn("disagree on 3 items", text(h))
            self.assertRegex(h, r"40 files \w+ plays are in no app: <a href='/fix\?tab=storage'>")
        only = S.plex_lead({"plex_check": dict(pc, counts={"unmanaged": 4})}, {})
        self.assertIn("Plex, Radarr and Sonarr agree", text(only))
        self.assertIn("4 files Plex plays are in no app", text(only))
        self.assertNotIn("area=plex", S.ms_counts_line({"unmanaged": 4}, "Plex"))


if __name__ == "__main__":
    unittest.main()
