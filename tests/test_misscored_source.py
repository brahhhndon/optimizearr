"""1.0.5: a ranked group's file from a source its ranks don't take is scored as meant, not mis-scored"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402


def f_(src, cfs=(), group="SARTRE"):
    return {"releaseGroup": group, "mediaInfo": {"videoCodec": "x265"},
            "quality": {"quality": {"source": src}}, "customFormats": [{"name": c} for c in cfs]}


class SourceOnlyRanks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=I.CONFIG, need_overlay=False)
        cls.tn = set(T.Builder(cls.model, sorted(cls.model.c["instances"])[0]).build()["tier_cf"].values())

    def test_sartre_dvd_upscale_is_not_misscored(self):
        bad, _tr, _x = T.file_misscored(self.model, self.tn, f_("dvd", ["AI upscale"]))
        self.assertFalse(bad)

    def test_sartre_bluray_without_its_rank_still_is(self):
        bad, _tr, _x = T.file_misscored(self.model, self.tn, f_("bluray"))
        self.assertTrue(bad)
        bad, _tr, _x = T.file_misscored(self.model, self.tn, f_("webdl"))
        self.assertTrue(bad)

    def test_unknown_source_keeps_the_old_check(self):
        self.assertTrue(T.group_ranked_for_source(self.model, "SARTRE", ""))
        self.assertTrue(T.group_ranked_for_source(self.model, "nobody-ranks-this", "dvd"))
        self.assertFalse(T.group_ranked_for_source(self.model, "Sartre", "dvd"))


class ForeignFilmInItsOwnLanguage(unittest.TestCase):
    """1.0.5: Emilia Pérez: TMDB says French, it is spoken in Spanish; a plain release is the film as made"""
    FR = {"originalLanguage": {"name": "French"}}

    def f(self, langs, name="Emilia Pérez (2024) [Bluray-1080p][x265]-LEGACY265.mkv", scene=""):
        return {"mediaInfo": {"audioLanguages": langs}, "relativePath": name, "sceneName": scene}

    def test_plain_release_in_another_foreign_language_is_fine(self):
        self.assertIsNone(T.language_problem(self.f("spa"), self.FR))

    def test_a_named_dub_still_shows(self):
        for scene in ("Film.2024.1080p.LATINO.x265-GRP", "Film.2024.SPANISH.1080p-GRP", "Film.2024.MULTi.1080p-GRP",
                      "Film.2024.1080p.SPA.DUB-GRP"):
            self.assertIn("audio is spa", T.language_problem(self.f("spa", scene=scene), self.FR), scene)

    def test_english_original_keeps_the_old_check(self):
        en = {"originalLanguage": {"name": "English"}}
        self.assertIn("audio is spa", T.language_problem(self.f("spa"), en))


class SubtitledForYou(unittest.TestCase):
    """1.0.5: Letters from Iwo Jima: TMDB says English, spoken in Japanese, the file has English subtitles"""
    EN = {"originalLanguage": {"name": "English"}}

    def f(self, subs, scene=""):
        return {"mediaInfo": {"audioLanguages": "jpn", "subtitles": subs}, "sceneName": scene,
                "relativePath": "Letters from Iwo Jima (2006) [Bluray-1080p][h265]-LEGACY265.mkv"}

    def test_english_subtitles_mean_the_film_as_made(self):
        self.assertIsNone(T.language_problem(self.f("eng/eng"), self.EN))

    def test_no_english_subtitles_still_shows(self):
        self.assertIn("audio is jpn", T.language_problem(self.f("jpn"), self.EN))
        self.assertIn("audio is jpn", T.language_problem(self.f(""), self.EN))

    def test_a_named_dub_with_english_subtitles_still_shows(self):
        self.assertIn("audio is jpn", T.language_problem(self.f("eng", "Film.2006.1080p.JAP.DUB-GRP"), self.EN))


class CopiesByMeasuredFrame(unittest.TestCase):
    """1.0.5: Cowboys & Aliens: 1920x800 labelled Bluray-2160p beside a real 3840x1606: an HD + 4K pair"""

    def test_measured_frame_beats_the_label(self):
        self.assertFalse(T.storage_rows_uhd([{"res": "1920x800", "quality": "Bluray-2160p"}]))
        self.assertTrue(T.storage_rows_uhd([{"res": "3840x1606", "quality": "Bluray-2160p"}]))
        self.assertTrue(T.storage_rows_uhd([{"res": "3840x2160", "quality": "Bluray-1080p"}]))

    def test_no_measurement_keeps_the_label(self):
        self.assertTrue(T.storage_rows_uhd([{"res": "2160p", "quality": "Bluray-2160p"}]))
        self.assertTrue(T.storage_rows_uhd([{"res": "", "quality": "WEBDL-2160p"}]))
        self.assertFalse(T.storage_rows_uhd([{"res": "", "quality": "WEBDL-1080p"}]))
