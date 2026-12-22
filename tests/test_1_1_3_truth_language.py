"""1.1.3 R-02: the import check's false language warnings: commentaries, a named language, subtitle files beside the
video, a mistyped "cpe", and the track that plays first. Offline; made-up titles only."""
import json, os, shutil, subprocess, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

EN, KO = {"originalLanguage": {"name": "English"}}, {"originalLanguage": {"name": "Korean"}}


def f(langs, subs="", scene="", **kw):
    return dict({"id": 1, "movieId": 1, "size": 1, "relativePath": "Film (2001).mkv", "path": "/data/m/Film (2001).mkv",
                 "sceneName": scene, "mediaInfo": {"audioLanguages": langs, "audioCodec": "AAC", "audioChannels": 2,
                                                   "subtitles": subs, "runTime": "1:40:00"}}, **kw)


def au(lang, default=0, title=""):
    return {"codec_type": "audio", "tags": {"language": lang, "title": title}, "disposition": {"default": default}}


def probe(*streams):
    return {"format": {"duration": "6000"}, "streams": list(streams)}


class Words(unittest.TestCase):
    def test_a_commentary_is_not_the_wanted_language(self):
        tr = T.stream_tracks(probe(au("arc", 1), au("eng", title="Commentary 1"), au("eng", title="Cast commentary")))
        self.assertEqual([a.get("comment") for a in tr["audio"]], [None, True, True])
        g = T.without_commentary(f("arc/eng/eng", "eng"), tr)
        self.assertEqual(T.audio_info(g["mediaInfo"])["languages"], ["arc"])
        self.assertIsNone(T.language_problem(g, EN, default_lang=T.default_audio_lang(tr)))    # the film as made
        same = f("kor/eng")
        self.assertIs(T.without_commentary(same, T.stream_tracks(probe(au("kor", 1), au("eng")))), same)

    def test_a_language_name_alone_is_not_a_dub(self):
        self.assertIsNone(T.language_problem(f("nno", "eng", "Film.2025.1080p.BluRay.x265.EAC3.5.1.Norwegian-GRP"), EN))
        for x in (f("nno", "eng", "Film.2025.Norwegian.DUBBED-GRP"), f("nno", "", "Film.2025.Norwegian-GRP"),
                  f("nno/ger", "eng", "Film.2025.Norwegian-GRP")):
            self.assertIn("audio is nno", T.language_problem(x, EN))

    def test_a_creole_tag_is_a_wrong_tag(self):
        p = T.language_problem(f("cpe"), EN)
        self.assertEqual(S.lang_problem_words(p)[0], "tag")
        self.assertIn("probably a wrong tag for English", p)
        self.assertIsNone(T.language_problem(f("cpe/eng"), EN))
        self.assertIn("audio is cpe", T.language_problem(f("cpe", "", "Film.DUBBED-GRP"), KO, wanted=("Korean",)))
        self.assertIsNone(T.needs_subs(f("cpe"), EN, ["English"]))

    def test_the_first_track_is_only_the_one_that_plays_when_known(self):
        p = T.language_problem(f("rus/eng"), EN)
        self.assertIn("which one plays first was not checked", p)
        kind, words, who = S.lang_problem_words(p)
        self.assertEqual((kind, who), ("first", "English"))
        self.assertIn("which one plays first not checked", words)
        self.assertIn("Russian", S.lang_text_words(p))
        self.assertIn("players start with it", T.language_problem(f("rus/eng", _tracks_known=True), EN))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "m"))
        with open(os.path.join(self.tmp, "m", "Film (2001).mkv"), "wb") as fh:
            fh.truncate(2 * 10 ** 9)               # sparse: an empty file is a problem of its own (1.1.3)
        self.calls, self.streams = [], []

    def check(self, file, item=EN, exe="ffprobe", parity=""):
        m = types.SimpleNamespace(c={"storage": {"path_map": {"/data": self.tmp}}}, state_dir=self.tmp,
                                  inst=lambda n: {}, data_version="x")
        file = dict(file, size=os.path.getsize(os.path.join(self.tmp, "m", "Film (2001).mkv")))
        arr = types.SimpleNamespace(get=lambda p: [dict(item, id=1, title="Film", year=2001, runtime=100, movieFile=file)])

        def run(args, **kw):
            self.calls.append(args[-1])
            return subprocess.CompletedProcess(args, 0, json.dumps(probe(*self.streams)), "")
        real = T.flagged_prober
        with mock.patch.object(T, "banner"), mock.patch.object(T, "connect", lambda *a: {"radarr": (arr, "radarr", "5")}), \
                mock.patch.object(T, "media_durations", lambda m_: {}), \
                mock.patch.object(T, "storage_parity_running", lambda m_: parity), \
                mock.patch.object(T, "flagged_prober", lambda m_: real(m_, exe=exe, run=run) if exe else
                                  (lambda it, f_: None, lambda: None)), mock.patch("builtins.print"):
            T.cmd_import_check(m, types.SimpleNamespace(only=None, days=0))
        with open(os.path.join(self.tmp, "import-check.json")) as fh:
            rows = json.load(fh)["instances"]["radarr"]["rows"]
        return [p for r in rows for p in r["problems"]]

    def test_the_default_flag_is_read_before_a_row_is_listed_and_once(self):
        self.streams = [au("tha"), au("eng", 1)]
        for _ in range(2):
            self.assertEqual(self.check(f("tha/eng")), [])
        self.assertEqual(len(self.calls), 1)
        self.streams = [au("tha"), au("eng")]
        with open(os.path.join(self.tmp, "m", "Film (2001).mkv"), "w") as fh:
            fh.write("xx")                                                          # another file: read again
        self.assertIn("players start with it", self.check(f("tha/eng"))[-1])

    def test_a_good_file_is_never_read_and_a_parity_check_holds_it_off(self):
        self.assertEqual(self.check(f("eng")), [])
        self.assertIn("not checked", self.check(f("tha/eng"), parity="parity check running")[0])
        self.assertIn("not checked", self.check(f("tha/eng"), exe=None)[0])
        self.assertEqual(self.calls, [])

    def test_a_subtitle_file_beside_the_video_counts(self):
        self.streams = [au("ita", 1)]
        self.assertIn("audio is ita", self.check(f("ita"))[0])
        open(os.path.join(self.tmp, "m", "Film (2001).en.srt"), "w").close()
        self.assertEqual(self.check(f("ita")), [])

    def test_the_buttons_judge_a_file_the_same_way(self):
        self.streams = [au("sot", 1), au("eng", title="Commentary")]
        self.assertEqual(self.check(f("sot/eng", "eng")), [])
        m = types.SimpleNamespace(c={"storage": {"path_map": {"/data": self.tmp}}}, state_dir=self.tmp)
        x = dict(f("sot/eng", "eng"), size=2 * 10 ** 9)
        g, dl = T.audio_facts(m)(EN, x)
        self.assertEqual(dl, "sot")
        self.assertIsNone(T.audio_order_problem(g, EN, default_lang=dl))
        self.assertNotIn("_side_subs", x)                                             # the arr's own record is untouched


if __name__ == "__main__":
    unittest.main()
