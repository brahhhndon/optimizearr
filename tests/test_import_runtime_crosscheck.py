"""1.0.8 (backlog 12/50): import-check's "shorter than expected" uses what the product already has before it flags a
file: the episode's own runtime when the arr keeps one, integrity-scan's ffprobe duration of the same file, and the
media server's duration from the last plex-check / media-check. A second measurement that reads the file full length
files the row under Filed as fine with a note, never hides it. Read-only: no write to an arr or a media server."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_decisions as D  # noqa: E402
import test_container as C  # noqa: E402
import test_media_servers as MS  # noqa: E402
from test_fixhub import wj  # noqa: E402


def short_file(fid=21, runtime="10:12", added="2026-11-01T00:00:00Z", size=1.0e9, path=None):
    return {"id": fid, "seriesId": 2, "seasonNumber": 1, "size": size, "dateAdded": added,
            "path": path or f"/data/media/tv/Example Sitcom/Season 1/Example Sitcom - S01E{fid:02d}.mkv",
            "relativePath": f"Season 1/Example Sitcom - S01E{fid:02d}.mkv",
            "quality": {"quality": {"resolution": 720}},
            "mediaInfo": {"videoCodec": "x264", "audioCodec": "AAC", "audioChannels": 2, "runTime": runtime}}


class Helpers(unittest.TestCase):
    def test_clock_words(self):
        self.assertEqual(T.clock_words(1290), "21:30")
        self.assertEqual(T.clock_words(3723), "1:02:03")

    def test_episode_runtime(self):
        f = {"id": 7}
        self.assertEqual(T.episode_runtime([{"episodeFileId": 7, "runtime": 11}], f), 11)
        # a double episode: both runtimes
        self.assertEqual(T.episode_runtime([{"episodeFileId": 7, "runtime": 11}, {"episodeFileId": 7, "runtime": 12},
                                            {"episodeFileId": 8, "runtime": 40}], f), 23)
        self.assertIsNone(T.episode_runtime([{"episodeFileId": 7, "runtime": 0}], f))      # none kept
        self.assertIsNone(T.episode_runtime([{"episodeFileId": 7}], f))                    # an older arr
        self.assertIsNone(T.episode_runtime([{"episodeFileId": 7, "runtime": True}], f))
        self.assertIsNone(T.episode_runtime([], f))

    def test_measured_full_length(self):
        f = short_file()
        note = T.measured_full_length(f, 22, 1290.0, None)
        self.assertIn("The integrity scan measured 21:30", note)
        self.assertIn("Radarr/Sonarr's stored runtime (10 min) looks wrong", note)
        self.assertIsNone(T.measured_full_length(f, 22, 600.0, None))            # measured short too: a real problem
        at_after = T.parse_utc("2026-11-02T00:00:00Z")
        at_before = T.parse_utc("2026-10-01T00:00:00Z")
        self.assertIn("Plex reads 21:30", T.measured_full_length(f, 22, None, (1290.0, "Plex", at_after)))
        # a media server report older than the file: it read the file before this one, so it says nothing
        self.assertIsNone(T.measured_full_length(f, 22, None, (1290.0, "Plex", at_before)))
        self.assertIsNone(T.measured_full_length(f, 22, None, (600.0, "Plex", at_after)))
        # the same file measured short by ffprobe: the media server can't overrule it
        self.assertIsNone(T.measured_full_length(f, 22, 600.0, (1290.0, "Plex", at_after)))
        self.assertIsNone(T.measured_full_length(f, 0, 1290.0, None))


class ImportCheckCrossCheck(RV.Base):
    def setUp(self):
        super().setUp()
        self.sonarr.files[:] = [short_file(21), short_file(22, "22:00"), short_file(23, "21:40")]

    def report(self):
        with open(os.path.join(self.model.state_dir, "import-check.json")) as fh:
            return json.load(fh)["instances"]["sonarr"]

    def test_flagged_without_a_second_measurement(self):
        rc, out = self.run_cmd(T.cmd_import_check, days=0)
        self.assertEqual(rc, 0, out)
        rep = self.report()
        self.assertEqual([r["file_id"] for r in rep["rows"]], [21])
        self.assertIn("runs 10 min, expected about 22", rep["rows"][0]["problems"][0])
        self.assertEqual(rep["filed"], [])

    def test_episode_runtime_is_the_expected_length(self):
        # the arr keeps 11 min for this episode: a 10 min file is not cut short
        self.sonarr.episodes = [{"id": 1, "seriesId": 2, "episodeFileId": 21, "runtime": 11},
                                {"id": 2, "seriesId": 2, "episodeFileId": 22, "runtime": 22}]
        self.run_cmd(T.cmd_import_check, days=0)
        rep = self.report()
        self.assertEqual(rep["rows"], [])
        self.assertEqual(self.sonarr.writes, [])

    def test_episode_record_without_runtime_keeps_the_series_runtime(self):
        self.sonarr.episodes = [{"id": 1, "seriesId": 2, "episodeFileId": 21}]
        self.run_cmd(T.cmd_import_check, days=0)
        self.assertEqual([r["file_id"] for r in self.report()["rows"]], [21])

    def test_integrity_duration_files_it_as_fine(self):
        self.model.c = dict(self.model.c, storage={"path_map": {"/data/media": "/local/media"}})
        os.makedirs(self.model.state_dir, exist_ok=True)
        lp = "/local/media/tv/Example Sitcom/Season 1/Example Sitcom - S01E21.mkv"
        T.write_json_atomic(os.path.join(self.model.state_dir, T.INTEGRITY_CACHE),
                            {lp: {"key": f"{int(1.0e9)}:1", "ok": True, "duration": 1290.0}})
        # the size key is the arr's size as stored: an int-valued float in the fake
        self.sonarr.files[0]["size"] = int(1.0e9)
        self.run_cmd(T.cmd_import_check, days=0)
        rep = self.report()
        self.assertEqual(rep["rows"], [])
        self.assertEqual(len(rep["filed"]), 1)
        self.assertIn("The integrity scan measured 21:30", rep["filed"][0]["note"])
        self.assertIn("runs 10 min", rep["filed"][0]["problem"])

    def test_media_server_duration_files_it_as_fine(self):
        os.makedirs(self.model.state_dir, exist_ok=True)
        T.write_json_atomic(os.path.join(self.model.state_dir, "plex-check.json"),
                            {"at": "2026-12-01T00:00:00", "durations": {short_file(21)["path"]: 1290.0}})
        self.run_cmd(T.cmd_import_check, days=0)
        rep = self.report()
        self.assertEqual(rep["rows"], [])
        self.assertIn("Plex reads 21:30; Radarr/Sonarr's stored runtime (10 min) looks wrong", rep["filed"][0]["note"])

    def test_jellyfin_duration_from_media_check(self):
        os.makedirs(self.model.state_dir, exist_ok=True)
        T.write_json_atomic(os.path.join(self.model.state_dir, "media-check.json"), {"servers": {"jellyfin": {
            "label": "Jellyfin", "at": "2026-12-01T00:00:00", "durations": {short_file(21)["path"]: 1300.0}}}})
        self.run_cmd(T.cmd_import_check, days=0)
        self.assertIn("Jellyfin reads 21:40", self.report()["filed"][0]["note"])

    def test_other_problems_stay_a_row(self):
        self.sonarr.files[0]["mediaInfo"].update(audioCodec="", audioChannels=0)
        os.makedirs(self.model.state_dir, exist_ok=True)
        T.write_json_atomic(os.path.join(self.model.state_dir, "plex-check.json"),
                            {"at": "2026-12-01T00:00:00", "durations": {short_file(21)["path"]: 1290.0}})
        self.run_cmd(T.cmd_import_check, days=0)
        rep = self.report()
        self.assertEqual(rep["rows"][0]["problems"], ["no audio track"])
        self.assertEqual(len(rep["filed"]), 1)          # the runtime part is said under Filed as fine


class PlexKeepsDurations(unittest.TestCase):
    def test_plex_check_keeps_the_duration_of_suspect_files_only(self):
        arr = D.FakeRadarr([
            {"id": 1, "title": "M1", "year": 2020, "runtime": 120,
             "movieFile": {"path": "/data/media/movies/A/a.mkv", "dateAdded": "2026-11-01T00:00:00Z",
                           "mediaInfo": {"runTime": "0:20:00"}}},
            {"id": 2, "title": "M2", "year": 2020, "runtime": 120,
             "movieFile": {"path": "/data/media/movies/B/b.mkv", "dateAdded": "2026-11-01T00:00:00Z",
                           "mediaInfo": {"runTime": "2:00:00"}}}])
        a = D.pm("A", ["/media/movies/A/a.mkv"], rk=1)
        a["Media"][0]["Part"][0]["duration"] = 7_200_000
        b = D.pm("B", ["/media/movies/B/b.mkv"], rk=2)
        b["duration"] = 7_200_000
        rep, _ = T.plex_check(None, {"radarr": (arr, "radarr", "6")}, D.FakePlex([a, b]), D.PlexCheck.CONF, [])
        self.assertEqual(rep["durations"], {"/data/media/movies/A/a.mkv": 7200.0})

    def test_ms_secs(self):
        self.assertEqual(T._ms_secs(1_290_000, 1000), 1290.0)
        self.assertEqual(T._ms_secs(12_900_000_000, 1e7), 1290.0)
        self.assertIsNone(T._ms_secs(None, 1000))
        self.assertIsNone(T._ms_secs(True, 1000))
        self.assertIsNone(T._ms_secs(0, 1000))


class JellyfinKeepsDurations(MS.Base):
    def test_media_check_keeps_run_time_ticks_of_suspect_files(self):
        self.radarr.items = [{"id": 1, "title": "Alpha", "year": 1999, "tmdbId": 100, "runtime": 120},
                             {"id": 2, "title": "Bravo", "year": 2001, "tmdbId": 200, "runtime": 120}]
        self.radarr.files = [{"id": 11, "movieId": 1, "path": "/data/media/movies/Alpha/Alpha.mkv",
                              "dateAdded": "2020-01-01T00:00:00Z", "mediaInfo": {"runTime": "0:20:00"}},
                             {"id": 12, "movieId": 2, "path": "/data/media/movies/Bravo/Bravo.mkv",
                              "dateAdded": "2020-01-01T00:00:00Z", "mediaInfo": {"runTime": "2:00:00"}}]
        a = self.ms.movie(1, "Alpha", 100, MS.NOW - 300 * MS.DAY)
        b = self.ms.movie(2, "Bravo", 200, MS.NOW - 300 * MS.DAY)
        self.ms.items[a]["RunTimeTicks"] = 7200 * 10 ** 7
        self.ms.items[b]["RunTimeTicks"] = 7200 * 10 ** 7
        self.run_cmd("media-check")
        with open(os.path.join(self.cfg["state_dir"], T.MS_CHECK_REPORT)) as fh:
            jf = json.load(fh)["servers"]["jellyfin"]
        self.assertEqual(jf["durations"], {"/data/media/movies/Alpha/Alpha.mkv": 7200.0})
        self.assertEqual(self.ms.writes, [])


class ToFixFiledAsFine(unittest.TestCase):
    def test_filed_rows(self):
        ic = {"instances": {"sonarr": {"rows": [], "filed": [
            {"title": "Example Sitcom", "season": 1, "file": "x.mkv", "item_id": 2, "file_id": 21,
             "problem": "runs 10 min, expected about 22 (cut short, or a sample)",
             "note": "Plex reads 21:30; Radarr/Sonarr's stored runtime (10 min) looks wrong. Rescan files on its title "
                     "page updates it."},
            {"title": "No note", "file_id": 22, "note": ""}, "junk"]}, "bad": "x"}}
        rows = S.import_filed_rows(ic)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["ident"], "21:runtime")
        self.assertTrue(r["filed"].startswith("Plex reads 21:30"))
        self.assertEqual(r["igroup"], "Shorter than expected")
        self.assertEqual(S.import_filed_rows(None), [])


class ToFixPage(C.ServiceBase):
    def test_filed_row_shows_in_the_fold_and_is_not_counted(self):
        svc = self.service(jobs={})
        wj(self.cfg["state_dir"], "import-check.json", {"instances": {"sonarr": {"rows": [], "filed": [
            {"title": "Made Up Toons", "year": 1995, "season": 1, "file": "t.mkv", "item_id": 40, "file_id": 101,
             "problem": "runs 10 min, expected about 22 (cut short, or a sample)",
             "note": "Plex reads 21:30; Radarr/Sonarr's stored runtime (10 min) looks wrong. Rescan files on its title "
                     "page updates it."}]}}})
        rows = [i for i in svc.fix_items() if i["area"] == "import"]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["info"])
        self.assertFalse(svc.fix_counts().get("import"))
        h = S.render_fix(svc.fix_items(), area="import")
        self.assertIn("Filed as fine (1)", h)
        self.assertIn("Plex reads 21:30; Radarr/Sonarr&#x27;s stored runtime", h)


if __name__ == "__main__":
    unittest.main()
