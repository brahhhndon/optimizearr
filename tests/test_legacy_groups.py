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


SAFE_NAME = NOW_NAME.replace("LEGACY265", "Vialle")
SCORES = {"LEGACY265": 1500, "": 1000, "Vialle": 1700, "NAN0": 1200, "Rezzo": 2100}
FMT = "{Movie Title} ({Release Year}) [{Quality Full}][{MediaInfo VideoCodec}]{-Release Group}"


class Live(RV.Base):
    """Radarr as the write sees it: a rename preview and a rename that follow each file's stored group, scores by group,
    and every write through the client's own gate. Two titles, both sure: Vialle (safe) and NAN0 (scores lower)"""

    def setUp(self):
        super().setUp()
        r = self.radarr
        r.items = [{"id": i, "title": t, "year": 2011, "qualityProfileId": 1, "monitored": True, "runtime": 100, "tmdbId": 500 + i}
                   for i, t in ((1, "Paper Lantern"), (2, "Tin Harbor"))]
        two = NOW_NAME.replace("Paper Lantern", "Tin Harbor")
        r.files = [legacy_file(sceneName=REL + "Vialle"),
                   legacy_file(id=72, movieId=2, relativePath=two, path="/m/y/" + two, sceneName="Tin.Harbor.2011.1080p.BluRay.x265-NAN0")]
        r.history, r.queue = [], []
        r.profiles[0].update(id=1, cutoffFormatScore=2000)
        r.naming = {"id": 1, "renameMovies": True, "standardMovieFormat": FMT}
        r.legacy_group, r.protect, r.safe_actions = None, False, False
        self.odd_name = self.no_parse = self.rename_fails = self.dead_rename = False
        self.scores, self.sent = dict(SCORES), []
        self.real = r.get, r.put, r.post
        for k, fn in (("get", self.get), ("put", self.put), ("post", self.post)):
            p = mock.patch.object(r, k, fn)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(T, "LEGACY_RELABEL_WAIT_S", 0), mock.patch.object(T.time, "sleep", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)
        self.assertEqual(self.run_cmd(T.cmd_legacy_groups, minutes=5, again=False, only=["radarr"])[0], 0)

    def run_cmd(self, fn, **kw):
        self.radarr.write_block = None             # a run makes clients of its own: a look's block ends with the look
        return super().run_cmd(fn, **kw)

    def new_name(self, f):
        stem = f["relativePath"].rsplit("-", 1)[0]
        g = f.get("releaseGroup") or ""
        return stem + (" odd" if self.odd_name and g == "Vialle" else "") + (f"-{g}" if g else "") + ".mkv"

    def get(self, path):
        if path.startswith("/rename?movieId="):
            return [{"movieId": f["movieId"], "movieFileId": f["id"], "existingPath": f["relativePath"], "newPath": self.new_name(f)}
                    for f in self.radarr.files if f["movieId"] == int(path.split("=")[1]) and self.new_name(f) != f["relativePath"]]
        if path.startswith("/parse?title="):
            name = T.urllib.parse.unquote(path.split("=", 1)[1])
            i = 1 if name.startswith("Paper") else 2
            return {} if self.no_parse else {"movie": {"id": i}, "customFormatScore": SCORES[name.rsplit("-", 1)[1]]}
        got = self.real[0](path)
        if path.startswith("/moviefile/"):
            got["customFormatScore"] = self.scores.get(got.get("releaseGroup") or "", 0)
            got.pop("customFormats", None)
        return got

    def gate(self, method, path, body):
        self.assertTrue(T.Client._legacy_group_write(self.radarr, method, path, body), (method, path))
        self.sent.append((method, path, body.get("releaseGroup") if method == "PUT" else body["files"]))

    def put(self, path, body):
        self.gate("PUT", path, body)
        return self.real[1](path, body)

    def post(self, path, body):
        self.gate("POST", path, body)
        if self.dead_rename:
            raise KeyboardInterrupt
        if not self.rename_fails:
            for f in self.radarr.files:
                if f["id"] in body["files"]:
                    f["relativePath"] = self.new_name(f)
        return self.real[2](path, body)

    def relabel(self, **kw):
        a = dict({"library": "radarr", "list": "safe", "files": None, "undo": None, "page": True, "understood": False,
                  "checked": False, "apply": False}, **kw)
        rc, out = self.run_cmd(T.cmd_legacy_relabel, **a)
        try:
            return rc, json.loads(out.strip().splitlines()[-1]), out
        except (ValueError, IndexError):
            return rc, None, out

    def go(self, **kw):
        return self.relabel(**dict({"apply": True, "understood": True, "files": "71"}, **kw))

    def stop(self, words, **kw):
        """refused before anything is sent"""
        try:
            _rc, _d, out = self.relabel(**kw)
        except T.Abort as e:
            out = str(e)
        self.assertIn(words, out)
        self.assertEqual(self.sent, [])

    def file(self, i=71):
        return next(f for f in self.radarr.files if f["id"] == i)

    def report(self):
        with open(os.path.join(self.model.state_dir, T.LEGACY_GROUPS_REPORT)) as fh:
            return {r["file"]: r for r in json.load(fh)["instances"]["radarr"]["rows"]}

    def journal(self, d=None):
        p = os.path.join(self.model.state_dir, "journals")
        names = [d["journal"]] if d else sorted(f for f in os.listdir(p) if f.startswith("legacy-group-"))
        return os.path.join(p, names[-1])

    def as_it_was(self, i=71):
        self.assertEqual((self.file(i)["releaseGroup"], self.file(i)["relativePath"]),
                         ("LEGACY265", NOW_NAME if i == 71 else NOW_NAME.replace("Paper Lantern", "Tin Harbor")))
        self.assertIsNone(self.radarr.legacy_group)
        self.assertIsNone(T.sweep_lock_holder(self.model))


class Relabel(Live):
    def test_the_lists_say_which_file_scores_lower_afterwards(self):
        r = self.report()
        self.assertEqual([(r[i]["list"], r[i]["score"], r[i]["after"], r[i]["until"]) for i in (71, 72)],
                         [("safe", 1500, 1700, 2000), ("lower", 1500, 1200, 2000)])

    def test_every_lower_score_is_on_the_list_of_its_own(self):
        f = dict(legacy_file(), customFormatScore=2500)
        with mock.patch.dict(SCORES, {"Rezzo": 2100}):
            for until, gone in ((2000, False), (2100, False), (2200, True)):       # also when it still reaches the until score
                s = T.legacy_scores(self.radarr, {"id": 1}, f, "Rezzo", until)
                self.assertEqual((s["list"], T.legacy_replaceable(s)), ("lower", gone), until)
            s = T.legacy_scores(self.radarr, {"id": 1}, dict(f, customFormatScore=2100), "Rezzo", 2200)
            self.assertEqual((s["list"], T.legacy_replaceable(s)), ("safe", False))

    def test_no_score_is_unknown_and_never_offered(self):
        self.no_parse = True
        self.run_cmd(T.cmd_legacy_groups, minutes=5, again=True, only=["radarr"])
        self.assertEqual({r["list"] for r in self.report().values()}, {"unknown"})
        self.assertEqual(self.go()[1]["rows"], [])
        self.assertEqual(self.sent, [])
        # and another title's answer is no answer
        self.no_parse = False
        self.assertIsNone(T.legacy_score_after(self.radarr, {"id": 9}, legacy_file(), "Vialle")[0])

    def test_a_dry_run_sends_nothing(self):
        rc, d, _out = self.relabel()
        self.assertEqual((rc, [(x["file"], x["from"], x["to"], x["new"]) for x in d["rows"]]),
                         (0, [(71, "LEGACY265", "Vialle", SAFE_NAME)]))
        self.assertEqual((self.sent, d["journal"], d["first"]), ([], None, None))

    def test_label_then_name_and_nothing_else(self):
        rc, d, out = self.go()
        self.assertEqual((rc, d["ok"]), (0, True), out)
        self.assertEqual(self.sent, [("PUT", "/moviefile/71", "Vialle"), ("POST", "/command", [71])])
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", SAFE_NAME))
        self.assertNotIn(71, self.report())
        self.assertEqual(T.last_report(self.model, T.LEGACY_RELABEL_PILOT)["radarr"]["title"], "Paper Lantern")
        rows = T.undo_journal(self.journal(d))
        self.assertEqual({r["kind"] for r in rows}, {"legacy-group"})
        put = next(r for r in rows if r["method"] == "PUT" and r["phase"] == "ok")
        self.assertEqual((put["title"], put["tmdb"], put["body"], put["old"]),
                         ("Paper Lantern (2011)", 501, {"releaseGroup": "Vialle"}, {"releaseGroup": "LEGACY265"}))
        self.assertNotIn("SECRETKEY", _testenv.read(self.journal(d)))
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])

    def test_the_tick_the_list_and_the_ids_are_needed(self):
        self.stop("--understood", apply=True, files="71")
        self.stop("name the files", apply=True, understood=True, list="lower")
        self.stop("--files is 1 to 200", apply=True, understood=True, files=",".join(str(i) for i in range(1, 202)))
        self.stop("--files is 1 to 200", apply=True, understood=True, files="71;72")
        self.stop("is protected (Read only)", library="radarr-archive", apply=True, understood=True, files="71")
        self.stop("not a Radarr or Sonarr", library="nowhere", apply=True, understood=True, files="71")

    def test_a_file_is_only_taken_from_its_own_list(self):
        d = self.go(files="71,72")[1]
        self.assertEqual([r["file"] for r in d["rows"]], [71])
        self.assertEqual([r["file"] for r in d["refused"]], [72])
        self.assertEqual(self.file(72)["releaseGroup"], "LEGACY265")

    def test_the_first_press_takes_one_title_and_the_next_needs_a_look(self):
        self.radarr.files[1].update(sceneName="Tin.Harbor.2011.1080p.BluRay.x265-Vialle")
        self.run_cmd(T.cmd_legacy_groups, minutes=5, again=True, only=["radarr"])
        d = self.go(files="71,72")[1]
        self.assertEqual((len(d["rows"]), d["more"]), (1, 1))
        self.as_it_was(72)
        self.sent.clear()
        self.stop("--checked", apply=True, understood=True, files="72")
        self.assertEqual(len(self.go(files="72", checked=True)[1]["rows"]), 1)
        self.assertEqual(self.file(72)["releaseGroup"], "Vialle")

    def test_a_library_that_does_not_name_the_group_is_refused(self):
        for bad, words in (({"renameMovies": False}, "doesn't rename files"),
                           ({"standardMovieFormat": FMT + " x"}, "doesn't end in the release group"),
                           ({"standardMovieFormat": "{Movie Title}"}, "doesn't end in the release group")):
            with mock.patch.dict(self.radarr.naming, bad):
                self.stop(words, apply=True, understood=True, files="71")

    def test_a_drop_that_still_reaches_until_is_refused_on_the_normal_list(self):
        """found safe, but the file's score went up since: the press refuses it there, and its own list takes it"""
        with mock.patch.dict(self.scores, {"LEGACY265": 2500}), mock.patch.dict(SCORES, {"Vialle": 2100}):
            d = self.go()[1]
            self.assertEqual((d["rows"], self.sent), ([], []))
            self.assertIn("its score would drop", d["refused"][0]["why"])
            self.scores["Vialle"] = 2100
            d = self.go(list="lower")[1]
        self.assertEqual([(r["result"], r["until"]) for r in d["rows"]], [("done", 2000)])

    def test_a_file_that_changed_since_the_look_is_left_alone(self):
        for k, v in (("size", 1), ("releaseGroup", "Other"), ("relativePath", "x-LEGACY265.mkv")):
            with mock.patch.dict(self.file(), {k: v}):
                d = self.go()[1]
                self.assertEqual((d["rows"], len(d["refused"]), self.sent), ([], 1, []), k)

    def test_a_download_a_waiting_rename_or_a_busy_app_leaves_the_title(self):
        self.radarr.queue = [{"id": 1, "movieId": 1, "status": "downloading"}]
        self.assertIn("in the queue", self.go()[1]["refused"][0]["why"])
        self.radarr.queue = []
        real = self.new_name
        with mock.patch.object(self, "new_name", lambda f: "Other " + real(f)):
            self.assertIn("another rename", self.go()[1]["refused"][0]["why"])
        for c in ("MoviesSearch", "MissingMoviesSearch", "RenameFiles", "RssSync"):
            self.radarr.command_list = [{"name": c, "status": "started"}]
            rc, d, _o = self.go()
            self.assertEqual((rc, d["ok"]), (1, False), c)
            self.assertIn("busy", d["summary"][-1])
        self.radarr.command_list = [{"name": "MoviesSearch", "status": "completed"}]
        lock = T.take_sweep_lock(T.state_path(self.model, "sweep.lock"), str)
        try:
            self.assertIn("the upgrade search", self.go()[1]["summary"][-1])
        finally:
            lock.release()
        self.assertEqual(self.sent, [])
        self.as_it_was()

    def back(self, words):
        rc, d, out = self.go()
        self.assertEqual((rc, d["ok"]), (1, False), out)
        self.assertIn(words, d["summary"][-1])
        self.assertIn("its old label and name again", d["summary"][-1])
        self.as_it_was()
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])
        self.assertEqual(self.report()[71]["list"], "unknown")          # never offered again as it was
        self.assertEqual(T.last_report(self.model, T.LEGACY_RELABEL_PILOT), {})

    def test_another_new_name_is_put_back_and_never_renamed(self):
        self.odd_name = True
        self.back("another name than the old one")
        self.assertEqual([m for m, _p, _b in self.sent], ["PUT", "PUT"])

    def test_a_rename_that_did_nothing_is_put_back(self):
        self.rename_fails = True
        self.back("doesn't have its new name")

    def test_a_rename_still_at_work_is_never_crossed_by_a_put_back(self):
        """the app took too long to answer, and renames on: the title stays open, and Finish it does the rest"""
        def late(*_a):
            self.radarr.command_list = [{"name": "RenameFiles", "status": "started"}]
            T.die("command RenameFiles did not finish in 900s")
        with mock.patch.object(T, "wait_command", late):
            rc, d, out = self.go()
        self.assertEqual((rc, d["ok"]), (1, False), out)
        self.assertIn("still renaming", d["summary"][-1])
        self.assertEqual([m for m, _p, _b in self.sent], ["PUT", "POST"])
        self.assertEqual(len(T.legacy_open_titles(self.model.state_dir)), 1)
        self.radarr.command_list = []
        self.assertEqual(self.relabel(finish=True, library=None, apply=True, understood=True)[0], 0)
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", SAFE_NAME))
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])

    def test_report_only_stops_it_before_a_word_is_written(self):
        was = self.report()
        with mock.patch.dict(T.REPORT_ONLY, {"on": True}):
            for kw in ({}, {"finish": True}, {"undo": "legacy-group-20260101-000000.jsonl"}):
                self.stop("Report only is on", apply=True, understood=True, files="71", **kw)
        self.assertEqual(self.report(), was)
        self.assertFalse([f for _d, _s, fs in os.walk(self.model.state_dir) for f in fs if f.startswith("legacy-group-")])

    def test_the_look_cannot_write(self):
        """every client of a look refuses a write, whatever would ask for one"""
        self.run_cmd(T.cmd_legacy_groups, minutes=5, again=True, only=["radarr"])
        self.assertEqual(self.radarr.write_block, "legacy-groups only reads")

    def test_a_lower_score_than_said_is_put_back_with_its_name(self):
        self.scores["Vialle"] = 1400
        self.back("its score is 1400 now")
        self.assertEqual([m for m, _p, _b in self.sent], ["PUT", "POST", "PUT", "POST"])

    def test_a_stop_after_one_title_leaves_the_rest_alone(self):
        self.radarr.files[1].update(sceneName="Tin.Harbor.2011.1080p.BluRay.x265-Vialle")
        self.run_cmd(T.cmd_legacy_groups, minutes=5, again=True, only=["radarr"])
        T.write_json_atomic(T.state_path(self.model, T.LEGACY_RELABEL_PILOT), {"radarr": {"title": "x"}})
        self.odd_name = True
        self.go(files="71,72", checked=True)
        self.assertEqual({p for _m, p, _b in self.sent}, {"/moviefile/71"})

    def test_what_cannot_be_put_back_is_named(self):
        self.odd_name, real, k = True, self.put, []

        def put(path, body):
            k.append(1)
            if len(k) > 1:
                raise RuntimeError("PUT: HTTP 500 no")
            return real(path, body)
        with mock.patch.object(self.radarr, "put", put):
            d = self.go()[1]
        self.assertIn("Not put back: " + NOW_NAME, d["summary"][-1])
        self.assertEqual(len(T.legacy_open_titles(self.model.state_dir)), 1)       # and the next run tries again
        self.odd_name = False
        self.assertIn("it is finished now", self.go()[1]["summary"][0])

    def test_a_second_press_never_undoes_what_the_first_just_finished(self):
        """the second press has the title too, and waits for the lock while the first finishes it"""
        real, first = T._legacy_lock, []

        def lock(model, cli):
            if not first:
                first.append(None)
                first[0] = self.go()[1]
            return real(model, cli)
        with mock.patch.object(T, "_legacy_lock", lock):
            d = self.go()[1]
        self.assertTrue(first[0]["ok"])
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", SAFE_NAME))
        self.assertEqual([m for m, _p, _b in self.sent], ["PUT", "POST"])
        self.assertIn("a file of it was changed since the list", [r["why"] for r in d["refused"]])

    def cut(self):
        self.dead_rename = True
        with self.assertRaises(KeyboardInterrupt):
            self.go()
        self.dead_rename = False
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", NOW_NAME))
        self.assertEqual([(o["library"], o["title"], len(o["files"])) for o in T.legacy_open_titles(self.model.state_dir)],
                         [("radarr", "Paper Lantern", 1)])

    def test_a_run_that_was_cut_off_is_finished_first(self):
        self.cut()
        self.assertIn("was cut off", self.relabel()[1]["summary"][-1])            # a dry run only says it
        self.assertEqual(self.file()["relativePath"], NOW_NAME)
        d = self.go(files="72", list="lower")[1]
        self.assertIn("it is finished now", d["summary"][0])
        self.assertEqual((self.file()["relativePath"], self.file(72)["releaseGroup"]), (SAFE_NAME, "NAN0"))
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])

    def test_a_run_that_was_cut_off_is_put_back_when_it_cannot_be_finished(self):
        self.cut()
        self.odd_name = True
        self.assertIn("put back as it was", self.go(files="72", list="lower")[1]["summary"][0])
        self.as_it_was()
        self.assertEqual(self.file(72)["releaseGroup"], "NAN0")

    def test_nothing_new_starts_while_a_cut_off_title_is_open(self):
        self.cut()
        self.sent.clear()
        self.radarr.command_list = [{"name": "MoviesSearch", "status": "started"}]
        self.stop("nothing new was started", apply=True, understood=True, files="72", list="lower")

    def test_a_damaged_line_is_never_taken_for_nothing_left_open(self):
        self.cut()
        p = self.journal()
        with open(p) as fh:
            text = fh.read()
        for bad, unread in ((text.replace('"method": "PLAN"', '"method" "PLAN"', 1), True), (text + '{"at": "2026-12-01T00:00:00", "inst', False)):
            with open(p, "w") as fh:
                fh.write(bad)
            self.assertEqual([bool(o.get("unread")) for o in T.legacy_open_titles(self.model.state_dir)], [unread])

    def test_a_title_left_open_elsewhere_holds_up_only_its_own_library(self):
        self.cut()
        said = []
        self.assertEqual(len(T.legacy_finish_open(self.model, {}, said.append, needs={"radarr"})), 1)
        self.assertEqual(T.legacy_finish_open(self.model, {}, said.append, needs={"radarr-4k"}), [])
        self.assertIn("doesn't answer now). It is finished later", said[-1])

    def open_elsewhere(self, needs="radarr-4k"):
        said, was = [], len(self.sent)
        bad = T.legacy_finish_open(self.model, {"radarr": (self.radarr, "radarr", None)}, said.append, needs={needs})
        return bad, " ".join(said), len(self.sent) - was

    def test_a_title_left_open_elsewhere_waits_while_its_app_is_busy_or_answers_with_an_error(self):
        self.cut()

        def broken(*_a):
            raise RuntimeError("GET: HTTP 500 no")
        for where, stand_in, why in (("_legacy_busy", lambda _c: "RssSync", "the app is busy (RssSync)"), ("_legacy_busy", broken, "HTTP 500"),
                                     ("_legacy_files", broken, "HTTP 500"), ("_legacy_waiting", broken, "HTTP 500")):
            with mock.patch.object(T, where, stand_in):
                bad, said, sent = self.open_elsewhere()
                self.assertEqual((bad, sent), ([], 0), why)
                self.assertIn(why, said)
                self.assertIn("It is finished later", said)
                bad = self.open_elsewhere(needs="radarr")[0]                      # its own library still waits for it
                self.assertIn(why, " ".join(bad))
            self.assertEqual(len(T.legacy_open_titles(self.model.state_dir)), 1, why)
        self.assertEqual(self.open_elsewhere()[2], 1)                             # idle again: it is finished on the way
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])

    def test_a_title_elsewhere_that_was_just_written_to_without_an_answer_still_stops_the_run(self):
        self.cut()
        self.odd_name = True
        with mock.patch.object(self.radarr, "put", side_effect=RuntimeError("PUT: HTTP 500 no")):
            bad = self.open_elsewhere()[0]
        self.assertEqual(len(bad), 1)
        self.assertIn("Paper Lantern (radarr)", bad[0])

    def test_a_damaged_journal_stops_every_run_and_says_what_to_do(self):
        d = self.go()[1]
        p = self.journal(d)
        with open(p, "a") as fh:
            fh.write("\0\0\0\n")
        self.sent.clear()
        for kw in ({"files": "72", "list": "lower", "checked": True}, {"finish": True, "library": None}):
            try:
                said = " ".join((self.go(**kw)[1] or {}).get("summary") or [])
            except T.Abort as e:
                said = str(e)
            for w in (d["journal"], "(Paper Lantern (radarr))", "move that journal out of the journals folder"):
                self.assertIn(w, said)
        self.assertEqual(self.sent, [])
        os.rename(p, os.path.join(self.model.state_dir, d["journal"]))            # what it says to do ends it
        self.assertTrue(self.go(files="72", list="lower", checked=True)[1]["ok"])

    def test_the_clean_up_keeps_the_journal_of_an_open_title(self):
        import datetime
        import service as S
        self.cut()
        p = os.path.join(self.model.state_dir, "journals", "legacy-group-20200101-000000.jsonl")
        os.rename(self.journal(), p)
        now, ret = datetime.datetime(2026, 12, 30), {"backups_keep": 5, "journals_days": 30, "audits_days": 30, "plans_days": 30}
        self.assertNotIn(p, S.retention_plan(self.model.state_dir, ret, now))
        os.rename(p, p.replace("legacy-group", "labels"))
        self.assertIn(p.replace("legacy-group", "labels"), S.retention_plan(self.model.state_dir, ret, now))

    # ---- undo
    def undo(self, d, **kw):
        return self.relabel(**dict({"library": None, "undo": self.journal(d), "apply": True, "understood": True}, **kw))

    def test_undo_puts_back_the_label_and_the_name(self):
        d = self.go()[1]
        u = self.undo(d, apply=False, understood=False)[1]
        self.assertEqual([(x["title"], x["from"], x["to"]) for x in u["rows"]], [("Paper Lantern", "Vialle", "LEGACY265")])
        self.assertEqual(self.file()["releaseGroup"], "Vialle")
        rc, u, out = self.undo(d)
        self.assertEqual((rc, u["ok"]), (0, True), out)
        self.as_it_was()
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])
        self.assertEqual(self.undo(d)[1]["rows"], [])                             # a second undo finds nothing

    def test_undo_leaves_a_file_that_changed_alone_and_names_it(self):
        d = self.go()[1]
        self.sent.clear()
        for k, v in (("size", 7), ("releaseGroup", "Other"), ("relativePath", "z.mkv"), ("dateAdded", "2099-01-01T00:00:00Z")):
            with mock.patch.dict(self.file(), {k: v}):
                u = self.undo(d)[1]
            self.assertIn("1 left alone: " + NOW_NAME, " ".join(u["summary"]), k)
        self.assertEqual(self.sent, [])

    def test_undo_sends_nothing_while_the_app_renames_no_files(self):
        d = self.go()[1]
        self.sent.clear()
        self.radarr.naming["renameMovies"] = False
        rc, u, out = self.undo(d)
        self.assertEqual((rc, u["ok"]), (1, False), out)
        self.assertIn("Set Rename files and the naming format", " ".join(u["summary"]))
        self.assertEqual(self.sent, [])
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])
        with self.assertRaises(T.Abort) as e:
            self.go(files="72", list="lower", checked=True)
        self.assertNotIn("an earlier run", str(e.exception))                       # its own refusal, not this title's
        self.radarr.naming["renameMovies"] = True
        self.assertTrue(self.undo(d)[1]["ok"])
        self.as_it_was()

    def test_undo_with_another_naming_format_leaves_nothing_half_done(self):
        """only the app's own preview shows it, once the old label is there: the new label goes back beside the new name"""
        d, real = self.go()[1], self.new_name
        self.new_name = lambda f: ("Other " if f["releaseGroup"] == "LEGACY265" else "") + real(f)
        rc, u, out = self.undo(d)
        self.assertEqual((rc, u["ok"]), (1, False), out)
        self.assertIn("it keeps its new label and name", " ".join(u["summary"]))
        self.assertIn("Set Rename files and the naming format", " ".join(u["summary"]))
        self.assertEqual(u["rows"], [])                                           # none is shown as put back
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", SAFE_NAME))
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])
        self.new_name = real
        self.assertTrue(self.go(files="72", list="lower", checked=True)[1]["ok"])               # no other run is held up
        self.assertTrue(self.undo(d)[1]["ok"])
        self.as_it_was()

    def test_a_press_put_back_after_the_naming_changed_can_be_undone_once_it_is_back(self):
        """the score is lower than said, and the naming format changed just then: the old name can't come back"""
        real, post = self.new_name, self.radarr.post

        def changes(path, body):
            r = post(path, body)
            self.scores["Vialle"] = 1
            self.new_name = lambda f: ("Other " if f["releaseGroup"] == "LEGACY265" else "") + real(f)
            return r
        with mock.patch.object(self.radarr, "post", changes):
            rc, d, out = self.go()
        self.assertEqual((rc, d["ok"]), (1, False), out)
        self.assertIn("it keeps its new label and name", d["summary"][-1])
        self.assertIn("back as it was, then undo this run (Activity log → Undo)", d["summary"][-1])
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", SAFE_NAME))
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])
        self.new_name = real
        self.assertEqual(len(self.undo(d, apply=False, understood=False)[1]["rows"]), 1)
        rc, u, out = self.undo(d)
        self.assertEqual((rc, u["ok"], len(u["rows"])), (0, True, 1), out)
        self.as_it_was()

    def test_an_undo_that_was_cut_off_holds_up_nothing_after_the_naming_changed(self):
        d = self.go()[1]
        self.dead_rename = True
        with self.assertRaises(KeyboardInterrupt):
            self.undo(d)
        self.dead_rename = False
        self.assertEqual(len(T.legacy_open_titles(self.model.state_dir)), 1)
        self.radarr.naming["renameMovies"], real = False, self.new_name
        self.new_name = lambda f: f["relativePath"]
        self.assertEqual(self.relabel(library=None, finish=True, apply=True, understood=True)[0], 0)
        self.assertEqual((self.file()["releaseGroup"], self.file()["relativePath"]), ("Vialle", SAFE_NAME))
        self.assertEqual(T.legacy_open_titles(self.model.state_dir), [])
        self.radarr.naming["renameMovies"], self.new_name = True, real
        self.assertTrue(self.undo(d)[1]["ok"])
        self.as_it_was()

    def test_an_undo_without_an_answer_says_so(self):
        d = self.go()[1]
        self.sent.clear()
        with mock.patch.object(T, "_legacy_busy", side_effect=RuntimeError("GET /command: no answer")):
            rc, u, out = self.undo(d)
        self.assertEqual((rc, u["ok"], self.sent), (1, False, []), out)
        self.assertIn("stopped: Paper Lantern", " ".join(u["summary"]))
        with mock.patch.object(self.radarr, "put", side_effect=RuntimeError("PUT: HTTP 500 no")):
            rc, u, out = self.undo(d)
        self.assertEqual((rc, u["ok"], u["rows"]), (1, False, []), out)

    def test_undo_is_not_ok_while_its_library_does_not_answer_or_is_read_only(self):
        d = self.go()[1]
        self.sent.clear()
        for where, stand_in, why in (("connect", {}, "radarr doesn't answer now"),
                                     ("legacy_library_refusal", "radarr is protected (Read only)", "Read only")):
            with mock.patch.object(T, where, return_value=stand_in):
                rc, u, out = self.undo(d)
                self.assertTrue(self.undo(d, apply=False, understood=False)[1]["ok"], where)          # a dry run only says it
            self.assertEqual((rc, u["ok"], u["rows"], self.sent), (1, False, [], []), out)
            self.assertIn(why, " ".join(u["summary"]))
        self.assertTrue(self.undo(d)[1]["ok"])
        self.as_it_was()

    def test_undo_names_the_lines_it_left_out(self):
        d = self.go()[1]
        p = self.journal(d)
        with open(p) as fh:
            lines = fh.read().splitlines(True)
        i = next(i for i, x in enumerate(lines) if '"result": "done"' in x)
        lines[i] = lines[i][:-20] + "\n"
        lines.append(json.dumps({"at": "2099-01-01T00:00:00", "instance": "radarr", "method": "PUT", "path": "/moviefile/9", "phase": "attempt"}) + "\n")
        with open(p, "w") as fh:
            fh.writelines(lines)
        said = " ".join(self.undo(d, apply=False, understood=False)[1]["summary"])
        self.assertIn(f"the journal's line {i + 1} is cut off", said)
        self.assertIn("may have been applied: radarr PUT /moviefile/9", said)

    def test_undo_of_a_run_from_before_a_rebuild_says_that(self):
        d = self.go()[1]
        T.write_json_atomic(T.state_path(self.model, T.LIBRARY_IDS), {"instances": {"radarr": {
            "app": "radarr", "at": "2099-01-01T00:00:00", "ids": {"1": 9},
            "rebuilt": {"at": "2099-01-01T00:00:00", "moved": 3, "of": 3, "skips": {}}}}})
        self.sent.clear()
        self.stop("from before the rebuild of its library", library=None, undo=self.journal(d), apply=True, understood=True)

    def test_undo_labels_refuses_this_journal(self):
        d = self.go()[1]
        for page in (False, True):
            with self.assertRaises(T.Abort) as e:
                self.run_cmd(T.cmd_undo_labels, journal=self.journal(d), apply=True, page=page, understood=True)
            self.assertIn("legacy-relabel --undo", str(e.exception))
        self.assertEqual(self.file()["releaseGroup"], "Vialle")

    def test_undo_takes_only_its_own_journal_and_its_tick(self):
        p = os.path.join(self.model.state_dir, "journals", "labels-20260101-000000.jsonl")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(json.dumps({"instance": "radarr", "method": "PUT", "path": "/moviefile/71", "phase": "ok"}) + "\n")
        self.stop("isn't a legacy-relabel run", library=None, undo=p, apply=True, understood=True)
        self.stop("needs --understood", library=None, undo=p, apply=True)


class Gate(unittest.TestCase):
    """while it is bound, the client sends one title's group and rename, and nothing else"""

    def client(self, protect=False, **t):
        cli = T.Client("http://127.0.0.1:9", "k" * 32, "radarr", "radarr", protect, retry_waits=[])
        self.sent, rec = [], {"id": 71, "releaseGroup": "LEGACY265", "quality": {"q": 1}}

        def send(method, path, data):
            if method == "GET":
                return dict(rec)
            self.sent.append((method, path))
            return {}
        cli._send = send
        cli.legacy_group = dict({"item": 1, "files": {71: ("LEGACY265", "Vialle"), 72: ()}}, **t)
        return cli, rec

    def test_only_the_bound_writes_pass(self):
        cli, rec = self.client()
        cli.put("/moviefile/71", dict(rec, releaseGroup="Vialle"))
        cli.post("/command", {"name": "RenameFiles", "movieId": 1, "files": [71, 72]})
        self.assertEqual(len(self.sent), 2)
        for m, p, b in (("PUT", "/moviefile/71", dict(rec, releaseGroup="Other")),
                        ("PUT", "/moviefile/71", dict(rec, releaseGroup="Vialle", quality={"q": 2})),
                        ("PUT", "/moviefile/72", dict(rec, id=72, releaseGroup="Vialle")),
                        ("PUT", "/moviefile/73", dict(rec, id=73, releaseGroup="Vialle")),
                        ("PUT", "/moviefile/71\n", dict(rec, releaseGroup="Vialle")),
                        ("PUT", "/movie/editor", {"movieIds": [1], "monitored": False}),
                        ("POST", "/command", {"name": "RenameFiles", "movieId": 2, "files": [71]}),
                        ("POST", "/command", {"name": "RenameFiles", "movieId": 1, "files": [71, 73]}),
                        ("POST", "/command", {"name": "RenameFiles", "movieId": 1, "files": []}),
                        ("POST", "/command", {"name": "RenameFiles", "files": [71]}),
                        ("POST", "/command", {"name": "MoviesSearch", "movieIds": [1]}),
                        ("DELETE", "/moviefile/71", None)):
            with self.assertRaises(T.Abort, msg=(m, p, b)):
                cli._req(m, p, b)
        self.assertEqual(len(self.sent), 2)

    def test_report_only_takes_none_of_it(self):
        cli, rec = self.client()
        with mock.patch.dict(T.REPORT_ONLY, {"on": True}), self.assertRaises(T.Abort):
            cli.put("/moviefile/71", dict(rec, releaseGroup="Vialle"))
        self.assertEqual(self.sent, [])

    def test_a_read_only_library_takes_none_of_it(self):
        cli, rec = self.client(protect=True)
        with self.assertRaises(T.Abort):
            cli.put("/moviefile/71", dict(rec, releaseGroup="Vialle"))
        self.assertEqual(self.sent, [])


class Names(unittest.TestCase):
    def test_only_the_group_changes(self):
        n = T.legacy_new_name
        self.assertEqual(n("S 1/a [x265]-LEGACY265.mkv", "LEGACY265", "Vialle"), "S 1/a [x265]-Vialle.mkv")
        self.assertEqual(n("a [x265].mkv", "", "Vialle"), "a [x265]-Vialle.mkv")
        self.assertIsNone(n("a [x265]-Other.mkv", "LEGACY265", "Vialle"))
        self.assertIsNone(n("a [x265]-Other.mkv", "", "Vialle"))
        self.assertIsNone(n("", "", "Vialle"))


if __name__ == "__main__":
    unittest.main()
