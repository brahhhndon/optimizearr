"""4.15, Radarr half: Radarr 7 media info (audioStreams[]) and import scoring on the renamed file name.
Offline. Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

R7_MI = {  # shape of a Radarr 7.0.3 movieFile.mediaInfo (flat fields kept, filled from the primary stream)
    "audioCodec": "TrueHD Atmos", "audioChannels": 7.1, "audioLanguages": "English/French", "audioStreamCount": 3,
    "audioStreams": [
        {"codec": "TrueHD Atmos", "channels": 7.1, "language": "English"},
        {"codec": "", "channels": 0, "language": ""},                       # placeholder seen live
        {"codec": "AC3", "channels": 5.1, "language": "French"}],
    "subtitleStreams": [{"language": "English"}],
    "videoCodec": "x265"}


class AudioInfo(unittest.TestCase):
    def test_streams_first_and_placeholders_skipped(self):
        self.assertEqual(T.audio_info(R7_MI), {"codec": "TrueHD Atmos", "channels": 7.1,
                                               "languages": ["english", "french"], "tracks": 2})

    def test_only_placeholders_reads_as_no_audio(self):
        a = T.audio_info({"audioStreams": [{"codec": "", "channels": 0}]})
        self.assertEqual((a["codec"], a["channels"], a["tracks"]), ("", 0, 0))

    def test_flat_fields_on_radarr6(self):
        a = T.audio_info({"audioCodec": "DTS", "audioChannels": 5.1, "audioLanguages": "English / Japanese"})
        self.assertEqual(a, {"codec": "DTS", "channels": 5.1, "languages": ["english", "japanese"], "tracks": 1})

    def test_missing_channels_is_not_silence(self):
        self.assertIsNone(T.audio_info({"audioCodec": "AAC"})["channels"])
        self.assertEqual(T.audio_info(None)["tracks"], 0)

    def test_file_problems_reads_the_streams(self):
        f = {"mediaInfo": {"audioStreams": [{"codec": "", "channels": 0}], "audioCodec": "", "audioChannels": 0,
                           "videoCodec": "x264"}, "size": 5 * 2**30}
        self.assertTrue(any("no audio" in p for p in T.file_problems(f, 0, "radarr")))
        f["mediaInfo"]["audioStreams"] = R7_MI["audioStreams"]
        self.assertFalse(any("no audio" in p for p in T.file_problems(f, 0, "radarr")))


class RenamedScoring(unittest.TestCase):
    def test_which_versions_score_the_renamed_name(self):
        self.assertTrue(T.scores_renamed_name("radarr", "7.0.3.10918"))
        self.assertFalse(T.scores_renamed_name("radarr", "6.4.4"))
        self.assertFalse(T.scores_renamed_name("sonarr", "4.0.20"))
        self.assertTrue(T.scores_renamed_name("sonarr", "5.0.0"))
        self.assertFalse(T.scores_renamed_name("radarr", None))

    def test_rename_rows_report_lost_formats(self):
        scene = "Movie.2020.1080p.NF.WEB-DL.DDP5.1.H.264-NTb"
        parse = {
            scene: {"movie": {"id": 1}, "customFormatScore": 1800,
                    "customFormats": [{"name": "NF"}, {"name": "Audio surround"}, {"name": "WEB Tier 01"}]},
            "Movie (2020) [WEBDL-1080p]-NTb": {"movie": {"id": 1}, "customFormatScore": 1700,
                                               "customFormats": [{"name": "WEB Tier 01"}]},
            "Other (2019) [Bluray-1080p]-FraMeSToR": {"movie": {"id": 2}, "customFormatScore": 2000,
                                                      "customFormats": []},
            "Other.2019.1080p.BluRay.x264-FraMeSToR": {"movie": {"id": 2}, "customFormatScore": 2000,
                                                       "customFormats": []},
        }

        class Cli:
            def get(self, p):
                if p == "/movie":
                    return [
                        {"title": "Movie", "movieFile": {"sceneName": scene, "dateAdded": "2026-12-02",
                                                         "relativePath": "Movie (2020) [WEBDL-1080p]-NTb.mkv"}},
                        {"title": "Other", "movieFile": {"sceneName": "Other.2019.1080p.BluRay.x264-FraMeSToR",
                                                         "dateAdded": "2026-12-01",
                                                         "relativePath": "Other (2019) [Bluray-1080p]-FraMeSToR.mkv"}},
                        {"title": "Unparsed", "movieFile": {"sceneName": "zzz", "dateAdded": "2026-11-01",
                                                            "relativePath": "Unparsed.mkv"}},
                        {"title": "No scene", "movieFile": {"relativePath": "x.mkv"}}]
                import urllib.parse
                return parse.get(urllib.parse.unquote(p.split("title=", 1)[1]), {})

        rows, checked = T.rename_score_rows(Cli(), "radarr")
        self.assertEqual(checked, 2)                           # the unparsed title is skipped, not counted
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["title"], r["scene_score"], r["renamed_score"], r["lost"]),
                         ("Movie", 1800, 1700, ["Audio surround", "NF"]))


if __name__ == "__main__":
    unittest.main()
