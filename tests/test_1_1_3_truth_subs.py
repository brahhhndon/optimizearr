"""1.1.3 J-01: "no subtitle in your language" is said only when the subtitle files beside the video were looked at.
Offline; made-up titles and folders only."""
import os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402

KOR = {"audioLanguages": "kor", "audioCodec": "AAC", "audioChannels": 2, "subtitles": ""}


class Arr:
    def __init__(self, items, files):
        self.items, self.files = items, files

    def get(self, p):
        if p in ("/movie", "/series"):
            return self.items
        if p.startswith("/moviefile?") or p.startswith("/episodefile?"):
            return self.files
        return []


class Bz:
    def __init__(self, movies):
        self.movies = movies

    def get(self, p, **kw):
        return {"data": self.movies, "total": len(self.movies)} if p == "/api/movies" else {"data": []}


def model(tmp, **c):
    m = type("M", (), {})()
    m.state_dir = tmp
    m.c = dict({"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}}, **c)
    return m


class Disk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def put(self, *names):
        for n in names:
            p = os.path.join(self.tmp, n)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").close()

    def series(self, n):
        it = {"id": 5, "title": "Harbor Street", "year": 2020, "originalLanguage": {"name": "Korean"}}
        fs = [{"id": 50 + e, "seriesId": 5, "seasonNumber": 1, "path": f"/data/tv/Harbor/S01E0{e}.mkv",
               "mediaInfo": KOR} for e in range(1, n + 1)]
        return Arr([it], fs)

    def run_sonarr(self, n=3, **c):
        m = model(self.tmp, **c)
        return T.sub_audit(m, {"sonarr": (self.series(n), "sonarr", "4")})["instances"]["sonarr"]

    def test_files_beside_the_video_clear_a_series_without_a_bazarr(self):
        self.put("tv/Harbor/S01E01.mkv", "tv/Harbor/S01E01.en.srt", "tv/Harbor/S01E02.mkv", "tv/Harbor/S01E02.eng.sdh.srt",
                 "tv/Harbor/S01E03.mkv", "tv/Harbor/S01E03.en-US.hi.ass")
        r = self.run_sonarr(storage={"path_map": {"/data": self.tmp}})
        self.assertEqual((r["sidecar"], r["missing"], r["side_unchecked"]), (3, [], 0))

    def test_only_the_episode_with_none_stays(self):
        self.put("tv/Harbor/S01E01.mkv", "tv/Harbor/S01E01.en.srt", "tv/Harbor/S01E02.mkv", "tv/Harbor/S01E02.ko.srt",
                 "tv/Harbor/S01E02.srt")
        r = self.run_sonarr(2, storage={"path_map": {"/data": self.tmp}})
        self.assertEqual([(x["files"], x["side_unchecked"], x["file_rows"][0]["file_id"]) for x in r["missing"]],
                         [(1, 0, 52)])

    def test_a_folder_that_cant_be_read_is_not_checked(self):
        for c in ({}, {"storage": {"path_map": {"/data": self.tmp}}}, {"storage": {"path_map": {"/other": self.tmp}}}):
            r = self.run_sonarr(2, **c)               # no folder setting, no such folder, another folder
            self.assertEqual((r["missing"][0]["files"], r["missing"][0]["side_unchecked"]), (2, 2), c)

    def test_a_movie_folder_with_one_video_and_never_a_usenet_folder(self):
        self.put("m/Film (2001)/Film (2001) 1080p.mkv", "m/Film (2001)/Film (2001).English.srt",
                 "usenet/complete/F.mkv", "usenet/complete/F.en.srt", "m/Two/A.mkv", "m/Two/B.mkv", "m/Two/B.en.srt")
        look = T.side_sub_reader(model(self.tmp, storage={"path_map": {"/data": self.tmp}}))
        self.assertEqual(look({}, {"movieId": 1, "path": "/data/m/Film (2001)/Film (2001) 1080p.mkv"}), {"english"})
        self.assertIsNone(look({}, {"movieId": 1, "path": "/data/usenet/complete/F.mkv"}))
        self.assertEqual(look({}, {"movieId": 1, "path": "/data/m/Two/A.mkv"}), set())

    def test_hi_alone_is_hindi(self):
        """1.3.0 (F12-7): beside a language it is "hearing impaired" """
        self.put("m/A.mkv", "m/A.hi.srt", "m/B.mkv", "m/B.en.hi.srt", "m/C.mkv", "m/C.hi.forced.srt", "m/D.mkv", "m/D.sdh.srt")
        look = T.side_sub_reader(model(self.tmp, storage={"path_map": {"/data": self.tmp}}))
        got = [look({}, {"movieId": 1, "path": f"/data/m/{x}.mkv"}) for x in "ABCD"]
        self.assertEqual(got, [{"hi"}, {"en"}, set(), set()])
        self.assertTrue(T._lang_hit(got[0], T._lang_set(["Hindi"])))
        self.assertFalse(T._lang_hit(got[0], T._lang_set(["English"])))

    def test_a_forced_only_file_is_no_subtitle_for_the_whole_film(self):
        self.put("tv/Harbor/S01E01.mkv", "tv/Harbor/S01E01.en.forced.srt", "tv/Harbor/S01E02.mkv",
                 "tv/Harbor/S01E02.en.forced.srt", "tv/Harbor/S01E02.en.srt")
        r = self.run_sonarr(2, storage={"path_map": {"/data": self.tmp}})
        self.assertEqual([x["file_rows"][0]["file_id"] for x in r["missing"]], [51])

    def test_the_low_score_button_sees_them_too(self):
        self.put("m/A.mkv", "m/A.en.srt")
        m = model(self.tmp, storage={"path_map": {"/data": self.tmp}})
        self.assertTrue(T.realow_sidecar(m, "radarr", "radarr", {"id": 1}, {"movieId": 1, "path": "/data/m/A.mkv"},
                                         T._lang_set(["English"]), {}))


class Bazarr(unittest.TestCase):
    BZ = {"url": "http://b:6767", "api_key_env": "BZ_TEST"}

    def test_a_block_that_names_no_library(self):
        one = {"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}, "bazarr": dict(self.BZ)}
        self.assertEqual(T.bazarr_serves(one, T.bazarr_confs(one)[0]), (["radarr", "sonarr"], True))
        self.assertEqual(T.bazarr_for(one, "radarr")["name"], "bazarr")
        two = dict(one, instances=dict(one["instances"], other={"app": "radarr"}))
        self.assertEqual(T.bazarr_serves(two, T.bazarr_confs(two)[0]), (["sonarr"], True))
        self.assertIsNone(T.bazarr_for(two, "radarr"))
        many = dict(one, bazarr=[dict(self.BZ, name="bazarr"), dict(self.BZ, name="bazarr2", instances=["sonarr"])])
        self.assertIsNone(T.bazarr_for(many, "radarr"))
        self.assertEqual(T.bazarr_for(many, "sonarr")["name"], "bazarr2")

    def audit(self, rows):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        arr = Arr([{"id": 7, "title": "Quiet Pier", "year": 2004, "hasFile": True, "originalLanguage": {"name": "Korean"}}],
                  [{"id": 70, "movieId": 7, "path": "/x/Q.mkv", "mediaInfo": KOR}])
        return T.sub_audit(model(tmp, bazarr=dict(self.BZ)), {"radarr": (arr, "radarr", "5")},
                           make_bazarr=lambda conf: Bz(rows))["instances"]["radarr"]

    def test_it_is_read_only_when_its_titles_are_this_library_s(self):
        en = [{"code2": "en", "path": "/x/Q.en.srt"}]
        r = self.audit([{"radarrId": 7, "title": "Quiet Pier", "subtitles": en}])
        self.assertEqual((r["bazarr"], r["sidecar"], r["missing"]), ("bazarr", 1, []))
        r = self.audit([{"radarrId": 7, "title": "Some Other Film", "subtitles": en}])     # another Radarr's ids
        self.assertEqual((r["bazarr"], r["sidecar"], r["missing"][0]["side_unchecked"]), (None, 0, 1))


class Page(C.ServiceBase):
    def rows(self, **kw):
        svc = self.service(jobs={})
        row = dict({"title": "Harbor Street", "year": 2020, "id": 5, "audio": "kor", "files": 3, "seasons": [1],
                    "subs": "none", "original": "Korean", "dub": False}, **kw)
        wj(svc.state_dir, "sub-audit.json", {"at": "x", "instances": {"radarr": {
            "app": "radarr", "bazarr": None, "missing": [row]}}})
        return svc, [i for i in svc.fix_items() if i["area"] == "subs"]

    def test_unchecked_is_said_and_not_counted(self):
        for kw in ({}, {"side_unchecked": 3}):                      # an older report, and this version's
            svc, (it,) = self.rows(**kw)
            self.assertIn("subtitle files beside the video were not checked", it["detail"])
            self.assertIn("Look in its folder first", it["fix"])
            self.assertEqual(svc.fix_counts().get("subs", 0), 0)

    def test_the_weekly_report_and_to_fix_ask_the_same(self):
        self.assertEqual(S.subs_unchecked({}, {"files": 4}), 4)                       # a 1.1.2 report, no Bazarr
        self.assertEqual(S.subs_unchecked({"bazarr": "bazarr"}, {"files": 4}), 0)
        self.assertEqual(S.subs_unchecked({}, {"files": 4, "side_unchecked": 1}), 1)

    def test_a_library_the_checks_could_not_read_is_named_not_counted(self):
        svc = self.service(jobs={})
        down = {"at": "x", "not_read": ["radarr"], "unread": {"radarr": "HTTP 401"}}
        wj(svc.state_dir, "sub-audit.json", dict(down, instances={}))
        wj(svc.state_dir, "usenet-audit.json", dict(down, findings=[]))
        wj(svc.state_dir, "requests-audit.json", dict(down, requests=[
            {"id": 4, "title": "Harbor Street", "instances": [], "note": "unread", "blocker": "not known: radarr "
             "couldn't be read, and no other Radarr has it"}]))
        its = svc.fix_items()
        for area in ("subs", "requests", "usenet"):
            self.assertTrue([i for i in its if i["area"] == area and "radarr wasn't read" in i["what"]], area)
            self.assertEqual(svc.fix_counts().get(area, 0), 0, area)

    def test_an_unknown_language_is_refused_on_save(self):
        S.integration_mutation({"block": "sub_audit", "languages": "Portuguese (Brazil)"}, {})
        with self.assertRaisesRegex(ValueError, "Klingonish"):
            S.integration_mutation({"block": "sub_audit", "languages": "English\nKlingonish"}, {})

    def test_checked_and_none_there_counts(self):
        svc, (it,) = self.rows(side_unchecked=0)
        self.assertIn("no subtitle file beside the video", it["detail"])
        self.assertEqual(svc.fix_counts()["subs"], 1)


if __name__ == "__main__":
    unittest.main()
