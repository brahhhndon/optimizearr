"""legacy-groups (1.3.0): the real release group of files with a legacy label, or none, from Radarr and Sonarr's own
records. The rule and every reason to leave a file open, and the scan: only reads, goes on where it stopped, and keeps
no history row (a grab's row holds download links with keys). Made-up titles only.
Run: python3 -m unittest tests.test_legacy_groups -v"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402

ADDED = "2025-03-01T10:00:00Z"
BEFORE, AFTER = "2025-02-01T10:00:00Z", "2025-04-01T10:00:00Z"
NOW_NAME = "Paper Lantern (2011) [Bluray-1080p][x265]-LEGACY265.mkv"
SECRET = "http://indexer.test/dl/1?apikey=SECRETKEY0123456789"


def media(codec="x265", res="1920x1040"):
    return {"videoCodec": codec, "audioCodec": "EAC3", "runTime": "1:40:00", "resolution": res}


def legacy_file(**kw):
    return dict({"id": 71, "movieId": 1, "size": 5_000_000_000, "releaseGroup": "LEGACY265", "dateAdded": ADDED,
                 "relativePath": NOW_NAME, "path": "/m/Paper Lantern (2011)/" + NOW_NAME, "mediaInfo": media()}, **kw)


def renamed(old, new=NOW_NAME, date=AFTER, **kw):
    return dict({"id": 900, "movieId": 1, "eventType": "movieFileRenamed", "date": date, "sourceTitle": "/m/x/" + old,
                 "data": {"sourceRelativePath": old, "sourcePath": "/m/x/" + old, "relativePath": new, "path": "/m/x/" + new}}, **kw)


def imported(title, file="71", did="ABC", **kw):
    return dict({"id": 901, "movieId": 1, "eventType": "downloadFolderImported", "date": ADDED, "sourceTitle": title,
                 "downloadId": did, "data": {"fileId": file, "droppedPath": "/d/x/video.mkv", "importedPath": "/m/x/" + NOW_NAME}}, **kw)


def grabbed(title, did="ABC", **kw):
    return dict({"id": 902, "movieId": 1, "eventType": "grabbed", "date": BEFORE, "sourceTitle": title, "downloadId": did,
                 "data": {"downloadUrl": SECRET, "guid": SECRET, "indexer": "Example"}}, **kw)


REL = "Paper.Lantern.2011.1080p.BluRay.x265-"


class Rule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=I.CONFIG, overlay_path=os.path.join(I.ROOT, "nothing.json"))

    def judge(self, f=None, rows=(), words=("Paper Lantern",)):
        f = f or legacy_file()
        hist = T.legacy_clean_history(list(rows), "radarr", 1).get(None, [])
        return T.legacy_group_verdict(self.model, f, hist, words)

    def sure(self, group, clue, *a, known=True, **kw):
        self.assertEqual(self.judge(*a, **kw), {"group": group, "clue": clue, "known": known})

    def open(self, why, *a, **kw):
        self.assertEqual(self.judge(*a, **kw), {"why": why})

    # ---- each kind of record alone
    def test_the_scene_name(self):
        self.sure("Vialle", "scene", legacy_file(sceneName=REL + "Vialle"))

    def test_the_original_path_and_its_folder(self):
        self.sure("Vialle", "original", legacy_file(originalFilePath=REL + "Vialle/0a1b2c.mkv"))
        self.sure("Vialle", "original", legacy_file(originalFilePath="0a1b2c/" + REL + "Vialle.mkv"))

    def test_the_import_of_this_file_and_its_grab(self):
        self.sure("Vialle", "import", rows=[imported(REL + "Vialle")])
        self.sure("Vialle", "grab", rows=[imported("0a1b2c"), grabbed(REL + "Vialle")])

    def test_the_old_name_before_a_rename(self):
        self.sure("Celdra", "rename", rows=[renamed("Paper Lantern (2011) (1080p BluRay x265 10bit AAC 5.1 Celdra).mkv")])

    def test_two_renames_in_a_row_lead_back_to_the_first_name(self):
        mid = "Paper Lantern (2011) [x265].mkv"
        self.sure("Vialle", "rename", rows=[renamed(mid), renamed(REL + "Vialle.mkv", new=mid)])

    def test_a_file_with_no_group_stored_gets_the_same_checks(self):
        self.sure("Vialle", "scene", legacy_file(releaseGroup="", sceneName=REL + "Vialle"))

    # ---- the record must be this very file's
    def test_an_import_of_another_file_is_no_proof(self):
        self.open("none", rows=[imported(REL + "Vialle", file="70")])

    def test_an_import_without_a_file_id_needs_this_files_name(self):
        old = imported(REL + "Vialle", file=None)
        self.sure("Vialle", "import", rows=[old])
        old["data"]["importedPath"] = "/m/x/another.mkv"
        self.open("none", rows=[old])

    def test_a_grab_of_another_download_is_no_proof(self):
        self.open("none", rows=[imported("0a1b2c"), grabbed(REL + "Vialle", did="OTHER")])
        self.open("none", rows=[imported("0a1b2c", did=""), grabbed(REL + "Vialle", did="")])
        self.open("none", rows=[grabbed(REL + "Vialle")])

    def test_a_rename_before_the_file_was_added_was_another_file(self):
        self.open("none", rows=[renamed(REL + "Vialle.mkv", date=BEFORE)])

    def test_a_rename_counts_only_when_both_dates_are_known(self):
        row = renamed(REL + "Vialle.mkv")
        self.open("none", legacy_file(dateAdded=None), rows=[row])
        self.open("none", rows=[dict(row, date=None)])

    def test_a_rename_that_does_not_lead_to_this_files_name_is_no_proof(self):
        self.open("none", rows=[renamed(REL + "Vialle.mkv", new="Paper Lantern (2011) other cut.mkv")])
        row = renamed(REL + "Vialle.mkv")
        row["data"].pop("path"), row["data"].pop("relativePath")
        self.open("none", rows=[row])

    def test_another_titles_rows_are_not_read(self):
        self.open("none", rows=[renamed(REL + "Vialle.mkv", movieId=2)])

    # ---- the name must fit the video
    def test_another_codec_or_resolution_is_another_video(self):
        self.open("misfit", legacy_file(sceneName="Paper.Lantern.2011.1080p.BluRay.x264-Vialle"))
        self.open("misfit", legacy_file(sceneName="Paper.Lantern.2011.720p.BluRay.x265-Vialle"))

    def test_a_video_that_was_not_measured_proves_nothing(self):
        self.open("misfit", legacy_file(sceneName=REL + "Vialle", mediaInfo=None))
        self.open("misfit", legacy_file(sceneName=REL + "Vialle", mediaInfo={"videoCodec": "x265"}))

    def test_a_name_that_says_nothing_of_the_video_proves_nothing(self):
        self.open("misfit", legacy_file(sceneName="Paper.Lantern.2011-Vialle"))

    def test_small_resolutions_are_one_class(self):
        for said in ("480p", "576p"):
            self.sure("Vialle", "scene", legacy_file(sceneName=f"Paper.Lantern.2011.{said}.DVDRip.x265-Vialle",
                                                     mediaInfo=media(res="720x404")))

    def test_a_misfit_does_not_spoil_a_record_that_fits(self):
        self.sure("Vialle", "import", legacy_file(sceneName="Paper.Lantern.2011.720p.x264-SPARKS"), rows=[imported(REL + "Vialle")])

    # ---- words that are no group
    def test_words_that_are_no_group(self):
        for tail in ("BluRay.x265-EtHD", "BluRay.x265-NoGroup", "BluRay.x265-NOGRP", "x265.WEB-DL", "x265.Blu-Ray", "x265.DTS-HD",
                     "x265-LEGACY265", "x265-Lantern", "x265-2011", "WEB-DL.x265", "x265-1080p", "x265-Some.Words"):
            with self.subTest(tail):
                self.open("none", legacy_file(sceneName="Paper.Lantern.2011.1080p." + tail))

    def test_a_piece_of_the_episodes_title_is_no_group(self):
        name = "Tin Harbor - S01E02 - D-Stabilized 1080p x265 -Stabilized"
        self.open("none", legacy_file(sceneName=name), words=("Tin Harbor", "D-Stabilized"))
        self.sure("Stabilized", "scene", legacy_file(sceneName=name), words=("Tin Harbor",), known=False)

    def test_repost_tags_come_off(self):
        for tag in ("[rartv]", "[TGx]", "-Obfuscated", "-xpost", ".mkv", "[TGx].mkv"):
            with self.subTest(tag):
                self.sure("Vialle", "scene", legacy_file(sceneName=REL + "Vialle" + tag))

    def test_the_encoder_before_the_tag_of_its_group(self):
        self.sure("Ainz", "scene", legacy_file(sceneName="Paper Lantern (2011) (1080p NF Webrip x265 10bit EAC3 5.1 - Ainz)[TAoE]"))
        self.sure("QxR", "scene", legacy_file(sceneName="Paper Lantern (2011) (1080p BluRay x265 10bit AAC 5.1) [QxR]"))

    # ---- names that differ
    def test_records_that_name_different_groups_are_never_sure(self):
        self.open("differ", legacy_file(sceneName=REL + "Vialle"), rows=[imported(REL + "NAN0")])
        self.open("differ", legacy_file(sceneName=REL + "Vialle"), rows=[imported(REL + "Unheard")])

    def test_one_crew_is_one_group_and_the_last_record_spells_it(self):
        self.sure("Celdra", "import", legacy_file(sceneName=REL + "QxR"), rows=[imported(REL + "Celdra")])

    def test_kira_and_KIRA_are_two_groups(self):
        self.open("differ", legacy_file(sceneName=REL + "Kira"), rows=[imported(REL + "KIRA")])
        self.sure("kira", "scene", legacy_file(sceneName=REL + "kira"), known=False)

    # ---- how it is spelled, and which may be offered
    def test_the_tier_data_spells_it(self):
        self.sure("Vialle", "scene", legacy_file(sceneName=REL + "VIALLE"))
        self.sure("D-Z0N3", "scene", legacy_file(sceneName="Paper.Lantern.2011.1080p.BluRay.x264-D-Z0N3",
                                                 releaseGroup="LEGACY264", mediaInfo=media("x264")))

    def test_a_second_spelling_stays_and_is_the_same_group(self):
        f = legacy_file(sceneName="Paper.Lantern.2011.1080p.BluRay.x264-YTS.MX", releaseGroup="LEGACY264", mediaInfo=media("x264"))
        self.sure("YTS.MX", "scene", f)
        self.sure("YTS", "import", f, rows=[imported("Paper.Lantern.2011.1080p.BluRay.x264-YTS")])

    def test_a_group_no_list_knows_is_shown_only(self):
        self.sure("Unheard", "scene", legacy_file(sceneName=REL + "Unheard"), known=False)

    def test_the_low_score_set_on_purpose_is_never_looked_at(self):
        self.assertFalse(T.legacy_label_file(self.model, {"releaseGroup": "LEGACYREPLACE"}))
        self.assertFalse(T.legacy_label_file(self.model, {"releaseGroup": "Vialle"}))
        for g in ("LEGACY264", "LEGACY264HQ", "LEGACY264LO", "LEGACY265", "", None):
            self.assertTrue(T.legacy_label_file(self.model, {"releaseGroup": g}), g)


class Scan(RV.Base):
    def setUp(self):
        super().setUp()
        self.radarr.items = [{"id": i, "title": t, "year": 2011, "qualityProfileId": 1, "monitored": True, "runtime": 100}
                             for i, t in ((1, "Paper Lantern"), (2, "Tin Harbor"), (3, "Copper Mile"))]
        self.radarr.files = [legacy_file(), legacy_file(id=72, movieId=2, sceneName="Tin.Harbor.2011.1080p.BluRay.x265-Vialle"),
                             legacy_file(id=73, movieId=3, releaseGroup="LEGACYREPLACE", sceneName=REL + "Vialle")]
        self.radarr.history = [imported(REL + "NAN0"), grabbed(REL + "NAN0")]
        self.sonarr.files = [{"id": 81, "seriesId": 1, "seasonNumber": 1, "size": 9, "releaseGroup": "", "dateAdded": ADDED,
                              "relativePath": "Season 1/a.mkv", "mediaInfo": media()}]
        self.sonarr.episodes = [{"id": 5, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 1, "episodeFileId": 81, "title": "One"},
                                {"id": 6, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 2, "episodeFileId": 0, "title": "Two"}]
        row = imported("Example.Keep.Show.S01.1080p.WEB.x265-Vialle", file="81", seriesId=1, episodeId=5)
        self.sonarr.history = [row, dict(row, id=7, episodeId=6, sourceTitle="Example.Keep.Show.S01E02.1080p.WEB.x265-NAN0")]

    def scan(self, **kw):
        rc, out = self.run_cmd(T.cmd_legacy_groups, **dict({"minutes": 5, "again": False}, **kw))
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.model.state_dir, T.LEGACY_GROUPS_REPORT)) as fh:
            return json.load(fh), out

    def test_it_finds_both_apps_and_only_reads(self):
        rep, out = self.scan()
        r, s = rep["instances"]["radarr"], rep["instances"]["sonarr"]
        self.assertEqual([(x["file"], x["from"], x["to"], x["clue"], x["known"]) for x in r["rows"]],
                         [(71, "LEGACY265", "NAN0", "grab", True), (72, "LEGACY265", "Vialle", "scene", True)])
        self.assertEqual((r["files"], r["todo"], r["done"]), (2, 0, True))
        self.assertEqual([(x["file"], x["from"], x["to"], x["season"]) for x in s["rows"]], [(81, "", "Vialle", 1)])
        self.assertEqual(self.radarr.writes + self.sonarr.writes, [])
        self.assertIn("LEGACY GROUPS: 3 of 3", out)

    def test_no_history_row_and_no_key_reaches_the_report_or_the_output(self):
        self.scan()
        text = out = ""
        for dp, _d, fs in os.walk(self.model.state_dir):
            for f in fs:
                with open(os.path.join(dp, f), encoding="utf-8", errors="replace") as fh:
                    text += fh.read()
        _rep, out = self.scan(again=True)
        for word in ("SECRETKEY", "downloadUrl", "guid", "droppedPath", "indexer.test", "downloadId"):
            self.assertNotIn(word, text + out)
        rows = T.legacy_clean_history([grabbed(REL + "NAN0")], "radarr", 1)[None]
        self.assertEqual(set(rows[0]), {"kind", "at", "title", "download"})

    def test_a_read_only_library_is_left_out(self):
        self.disney.items = [dict(self.radarr.items[0])]
        self.disney.files = [legacy_file(sceneName=REL + "Vialle")]
        self.assertTrue(self.model.protected("radarr-archive"))
        self.assertNotIn("radarr-archive", self.scan()[0]["instances"])

    def reads(self):
        """the titles whose history a scan reads"""
        got, real = [], self.radarr.get

        def get(path):
            if path.startswith("/history/movie"):
                got.append(int(path.split("=")[1]))
            return real(path)
        return got, mock.patch.object(self.radarr, "get", get)

    def test_it_stops_and_goes_on(self):
        clock = iter([0.0] + [0.0, 0.0] + [10_000.0] * 50)
        with mock.patch.object(T.time, "monotonic", lambda: next(clock)):
            rep, out = self.scan(only=["radarr"])
        r = rep["instances"]["radarr"]
        self.assertEqual((len(r["rows"]), r["todo"], r["done"], r["stopped"]), (1, 1, False, "time"))
        self.assertIn("run it again to go on", out)
        got, p = self.reads()
        with p:
            r = self.scan(only=["radarr"])[0]["instances"]["radarr"]
        self.assertEqual(got, [2])                    # the first title's answer is known
        self.assertEqual((len(r["rows"]), r["todo"], r["done"]), (2, 0, True))

    def test_a_file_that_changed_is_read_again_and_one_that_is_gone_is_dropped(self):
        self.scan(only=["radarr"])
        self.radarr.files[0]["size"] += 1
        self.radarr.files[1]["releaseGroup"] = "Vialle"
        got, p = self.reads()
        with p:
            r = self.scan(only=["radarr"])[0]["instances"]["radarr"]
        self.assertEqual(got, [1])
        self.assertEqual([x["file"] for x in r["rows"]], [71])

    def test_a_title_that_was_not_read_is_not_an_answer(self):
        self.radarr.files[0]["sceneName"] = REL + "NAN0"
        real = self.radarr.get

        def get(path):
            if path == "/history/movie?movieId=1":
                raise RuntimeError("GET /history/movie: HTTP 500 ")
            return real(path)
        with mock.patch.object(self.radarr, "get", get):
            r = self.scan(only=["radarr"])[0]["instances"]["radarr"]
        self.assertEqual((r["not_read"], r["todo"], r["done"]), (1, 1, False))
        self.assertNotIn("71", r["seen"])
        self.assertEqual([x["file"] for x in r["rows"]], [72])
        self.assertEqual(len(self.scan(only=["radarr"])[0]["instances"]["radarr"]["rows"]), 2)

    def test_it_stops_when_the_app_stops_answering(self):
        real = self.radarr.get
        self.radarr.items = [dict(self.radarr.items[0], id=i) for i in range(1, 10)]
        self.radarr.files = [legacy_file(id=100 + i, movieId=i) for i in range(1, 10)]
        asked = []

        def get(path):
            if path.startswith("/history"):
                asked.append(path)
                raise ConnectionError("no answer")
            return real(path)
        with mock.patch.object(self.radarr, "get", get):
            r = self.scan(only=["radarr"])[0]["instances"]["radarr"]
        self.assertEqual((len(asked), r["stopped"], r["todo"]), (T.LEGACY_GROUPS_FAILS, "no answer", 9))

    def test_a_library_that_cannot_be_read_keeps_what_was_known(self):
        self.scan()
        real = self.radarr.get

        def get(path):
            if path == "/movie":
                raise ConnectionError("no answer")
            return real(path)
        with mock.patch.object(self.radarr, "get", get):
            r = self.scan()[0]["instances"]["radarr"]
        self.assertEqual((len(r["rows"]), r["done"], r["stopped"]), (2, False, "no answer"))


if __name__ == "__main__":
    unittest.main()
