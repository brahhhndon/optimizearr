"""Force import for Sonarr (series and episodes from the arr's own match, never
another series) and Replace corrupt file for Sonarr (DELETE /episodefile then SeasonSearch), the arr path in a Usenet
folder, a size mismatch, and a delete whose search then fails. Offline: fake arrs, temp state.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_torrent_signals as BT  # noqa: E402
import test_replace_corrupt as BR  # noqa: E402


class FakeSonarrCli(BT.FakeArrCli):
    """a Sonarr for Force import: series 4, its episodes 10 and 11, a torrent download"""

    def __init__(self, series_id=4, episodes=None, rejections=None, size=2e9, **kw):
        kw.setdefault("protocol", "torrent")
        super().__init__(rejections=rejections, size=size, **kw)
        self.app = "sonarr"
        self.rec = {"id": 7, "seriesId": 4, "downloadId": "ABCDEF0123", "protocol": kw["protocol"],
                    "downloadClient": "qBittorrent", "title": "Show.S01E01E02.1080p.WEB.x265-GRP"}
        eps = episodes if episodes is not None else [{"id": 10, "seasonNumber": 1, "episodeNumber": 1},
                                                     {"id": 11, "seasonNumber": 1, "episodeNumber": 2}]
        it = self.items[0]
        it.pop("movie")
        it.update(path="/data/torrents/Show/show.s01e01e02.mkv", relativePath="show.s01e01e02.mkv",
                  folderName="Show", series={"id": series_id}, episodes=eps)
        self.shows = [{"id": i, "seasonNumber": 1, "episodeNumber": i - 9, "episodeFileId": 0} for i in (10, 11, 12)]

    def get(self, path):
        if path == "/series/4":
            return {"id": 4}
        if path == "/episode?seriesId=4":
            return self.shows
        if path == "/episodefile?seriesId=4":
            return self.held
        return super().get(path)


class ForceImportSonarr(BT.ForceImport):
    def act(self, cli, **kw):
        import argparse
        a = argparse.Namespace(instance="sonarr", queue=7, item=4, preview=False, understood=False, key=None)
        for k, v in kw.items():
            setattr(a, k, v)
        got = []
        T.act_force_import(self.model, a, cli, "sonarr", "Show", os.path.join(self.tmp, "j.jsonl"),
                           lambda **o: got.append(o))
        return got[0] if got else None

    # the Radarr-only tests of the parent class don't apply here
    test_usenet_refused_unless_remove_completed_is_known_off = None
    test_torrent_needs_tick_and_key = None
    test_refusals = None
    test_body_gate_copy_only = None
    test_a_sample_never_replaces_a_file = None
    test_a_file_it_replaces_is_named_and_held_to = None
    test_an_unread_current_file_stops_it = None

    test_two_files_for_the_same_film_are_left_out = None

    def test_two_files_for_the_same_episode_are_left_out(self):
        cli = FakeSonarrCli()
        ep = [{"id": 12, "seasonNumber": 1, "episodeNumber": 3}]
        cli.items += [dict(cli.items[0], path="/d/b.mkv", relativePath="b.mkv", episodes=cli.items[0]["episodes"][:1]),
                      dict(cli.items[0], path="/d/c.mkv", relativePath="c.mkv", episodes=ep)]
        p = self.act(cli, preview=True)["preview"]                 # S01E01 twice: both stay out, S01E03 goes in
        self.assertEqual(([x["file"] for x in p["files"]], [x["file"] for x in p["left_out"]]),
                         (["c.mkv"], ["show.s01e01e02.mkv", "b.mkv"]))
        self.act(cli, understood=True, key=p["key"])
        self.assertEqual([x["path"] for x in cli.posts[0][1]["files"]], ["/d/c.mkv"])

    def test_only_a_file_of_the_same_episodes_counts(self):
        """1.2.1: Sonarr deletes the files of the episodes it imports, whole: S01E02's file here holds S01E03 too"""
        held = {"id": 5, "relativePath": "Season 1/show.good.mkv", "size": 3e9}
        cli = FakeSonarrCli(held=[held])
        cli.shows[2]["episodeFileId"] = 5                          # only S01E03 has a file: nothing is replaced
        self.assertEqual(self.act(cli, preview=True)["preview"]["files"][0]["replaces"], [])
        cli.shows[1]["episodeFileId"] = 5                          # S01E02 too
        with self.assertRaisesRegex(T.Abort, "would replace Season 1/show.good.mkv"):
            self.act(cli, preview=True)
        cli.items[0]["rejections"] = [{"reason": "Found matching series via grab history, but release was matched to series by ID"}]
        got = self.act(cli, preview=True)["preview"]["files"][0]["replaces"]
        self.assertEqual([(x["file"], x["episodes"]) for x in got], [("Season 1/show.good.mkv", "S01E02, S01E03")])
        cli.shows = cli.shows[:1]                                  # an episode it imports isn't in the show's list
        with self.assertRaisesRegex(T.Abort, "can't be read"):
            self.act(cli, preview=True)

    def test_imports_the_queue_series_episodes_in_copy_mode(self):
        cli = FakeSonarrCli()
        p = self.act(cli, preview=True)["preview"]
        self.assertEqual([(f["file"], f["episodes"]) for f in p["files"]], [("show.s01e01e02.mkv", "S01E01, S01E02")])
        self.assertEqual(cli.posts, [])
        self.act(cli, understood=True, key=p["key"])
        self.assertEqual(len(cli.posts), 1)
        path, body = cli.posts[0]
        self.assertEqual(path, "/command")
        self.assertEqual(body["importMode"], "copy")
        self.assertEqual(body["name"], "ManualImport")
        f = body["files"][0]
        self.assertEqual((f["seriesId"], f["episodeIds"], f["releaseType"], f["downloadId"]),
                         (4, [10, 11], "singleEpisode", "ABCDEF0123"))
        self.assertNotIn("movieId", f)
        self.assertTrue(T.force_import_body_ok("sonarr", body))
        real = T.Client("http://s", "k", "sonarr", "sonarr", False)
        real.force_import = body
        self.assertTrue(real._force_import_ok(body))

    def test_another_series_or_no_episodes_is_refused(self):
        for cli in (FakeSonarrCli(series_id=5), FakeSonarrCli(episodes=[])):
            with self.assertRaises(T.Abort) as e:
                self.act(cli, preview=True)
            self.assertIn("another series than the queue's", str(e.exception))
            self.assertEqual(cli.posts, [])

    def test_item_level_refusals(self):
        rec = {"seriesId": 4}
        it = FakeSonarrCli().items[0]
        f, why = T.force_import_item(dict(it, series={"id": 9}), "sonarr", rec)
        self.assertIsNone(f)
        self.assertIn("another series", why)
        f, why = T.force_import_item(dict(it, rejections=[], size=400e6), "sonarr", rec)
        self.assertIsNone(f)
        self.assertIn("nothing blocks it", why)
        f, why = T.force_import_item(it, "sonarr", rec)
        self.assertEqual(f["episodeIds"], [10, 11])

    def test_body_gate_needs_episode_ids(self):
        f = {"path": "/d/s.mkv", "folderName": "", "downloadId": "X", "quality": {}, "languages": [],
             "releaseGroup": "", "indexerFlags": 0, "seriesId": 4, "episodeIds": [10], "releaseType": "singleEpisode"}
        ok = {"name": "ManualImport", "importMode": "copy", "files": [f]}
        self.assertTrue(T.force_import_body_ok("sonarr", ok))
        no_eps = {k: v for k, v in f.items() if k != "episodeIds"}
        for bad in (no_eps, dict(f, episodeIds=[]), dict(f, episodeIds=["10"]), dict(f, seriesId=None),
                    dict(f, movieId=1)):
            self.assertFalse(T.force_import_body_ok("sonarr", dict(ok, files=[bad])), bad)
        self.assertFalse(T.force_import_body_ok("radarr", ok))      # a Sonarr body is never a Radarr one


class ReplaceCorruptSonarr(BR.ReplaceCorrupt):
    """the Radarr fixture of test_replace_corrupt, turned into a Sonarr library with series 12, episode file 7"""
    EPS = [{"id": 71, "seriesId": 12, "episodeFileId": 7, "seasonNumber": 2, "episodeNumber": 4, "monitored": False},
           {"id": 70, "seriesId": 12, "episodeFileId": 7, "seasonNumber": 2, "episodeNumber": 3, "monitored": False}]

    def setUp(self):
        super().setUp()
        self.c["instances"]["rad"]["app"] = "sonarr"
        self.lp_sonarr()
        self.recs = {"/episodefile/7": {"id": 7, "seriesId": 12, "seasonNumber": 2,
                                        "path": "/data/movies/CleanTree (2020)/CleanTree.mkv",
                                        "relativePath": "CleanTree.mkv", "size": 1000},
                     "/series/12": {"id": 12, "title": "CleanTree", "path": "/data/movies/CleanTree (2020)"},
                     "/episode?episodeFileId=7": self.EPS,
                     "/config/mediamanagement": {"recycleBin": ""}}

    other = False                       # the second Sonarr library answers

    def test_a_file_another_library_lists_or_may_list_is_not_replaced(self):
        self.c["instances"]["kr"]["app"] = "sonarr"
        self.refused("kr couldn't be read")
        self.other = True
        self.kr = BR.fake_client("sonarr", {
            "/series": [{"id": 3, "title": "CleanTree", "path": "/data/movies/CleanTree (2020)"}],
            "/episodefile?seriesId=3": [dict(self.recs["/episodefile/7"], id=30, seriesId=3)]})
        self.refused("kr lists this same file")

    def lp_sonarr(self):
        with open(os.path.join(self.state, "integrity-scan.json")) as fh:
            rep = json.load(fh)
        for r in rep["failures"]:
            r["app"] = "sonarr"
        with open(os.path.join(self.state, "integrity-scan.json"), "w") as fh:
            json.dump(rep, fh)

    def run_act(self, cli, **kw):
        out = __import__("io").StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: {
                "rad": (cli, "sonarr", "4.0"), **({"kr": (self.kr, "sonarr", "4.0")} if self.other else {})}), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model, BR.args(**kw))
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def refused(self, why, **kw):
        c = BR.fake_client("sonarr", self.recs)
        with self.assertRaises(T.Abort) as cm:
            self.run_act(c, **kw)
        self.assertIn(why, str(cm.exception))
        self.assertEqual(self.writes(c), [])

    # Radarr-shaped tests of the parent class are run there; these are the Sonarr ones
    test_deletes_then_searches_and_journals_both_steps = None
    test_preview_reads_only = None
    test_refusals = None
    test_usenet_file_is_never_replaced = None
    test_arr_file_must_be_the_probed_one = None
    test_gate_allows_the_one_delete_then_the_one_search = None

    def test_deletes_episode_file_then_searches_its_episodes(self):
        c = BR.fake_client("sonarr", self.recs)
        pv = self.run_act(c, preview=True)["preview"]
        self.assertEqual((pv["search"], pv["episodes"], pv["unmonitored"]), ("episodes", ["S02E03", "S02E04"], "episode"))
        self.assertEqual(self.writes(c), [])
        res = self.run_act(c)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.writes(c), [("DELETE", "/episodefile/7", None),
                                          ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [70, 71]})])
        self.assertIn("a new copy of S02E03 and S02E04", res["message"])

    def test_episodes_not_read_and_the_season_could_skip_one_refused(self):
        self.recs["/episode?episodeFileId=7"] = []
        self.refused("skips episodes that aren't monitored")
        self.refused("skips episodes that aren't monitored", preview=True)

    def test_episodes_not_read_searches_the_season_when_all_of_it_is_monitored(self):
        self.recs.update({"/episode?episodeFileId=7": [], "/config/mediamanagement": {
            "recycleBin": "", "autoUnmonitorPreviouslyDownloadedEpisodes": False},
            "/episode?seriesId=12&seasonNumber=2": [dict(e, monitored=True) for e in self.EPS]})
        self.recs["/series/12"]["monitored"] = True
        c = BR.fake_client("sonarr", self.recs)
        res = self.run_act(c)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.writes(c), [("DELETE", "/episodefile/7", None),
                                          ("POST", "/command", {"name": "SeasonSearch", "seriesId": 12,
                                                                "seasonNumber": 2})])
        self.assertIn("in all of season 2", res["message"])
        self.assertIn("gone for good", res["message"])

    def test_no_season_refused_before_any_write(self):
        del self.recs["/episodefile/7"]["seasonNumber"]
        self.refused("no season number")

    def test_size_differs_refused(self):
        self.recs["/episodefile/7"]["size"] = 999
        self.refused("lists another size")

    def test_arr_path_in_usenet_folder_refused(self):
        self.recs["/episodefile/7"]["path"] = "/data/usenet/complete/CleanTree.mkv"
        self.refused("no usable path for that file (or it is in a Usenet folder)")

    def test_movie_file_path_never_for_sonarr(self):
        c = BR.fake_client("sonarr", self.recs)
        c.safe_actions = True
        c.replace_corrupt = {"delete": "/moviefile/7", "search": {"name": "SeasonSearch", "seriesId": 12,
                                                                   "seasonNumber": 2}, "step": 0}
        with self.assertRaises(T.Abort):
            c.delete("/moviefile/7")
        self.assertEqual(self.writes(c), [])

    def test_deleted_but_search_failed(self):
        c = BR.fake_client("sonarr", self.recs)
        orig = c._send

        def send(m, p, d):
            if m == "POST":
                c.sent.append((m, p, json.loads(d) if d else None))
                raise RuntimeError("HTTP 500 from the arr")
            return orig(m, p, d)
        c._send = send
        res = self.run_act(c)
        self.assertIs(res["ok"], False)
        self.assertIn("the search was not sent", res["message"])
        self.assertIn("search for it from its page", res["message"])
        self.assertEqual([x[:2] for x in self.writes(c)], [("DELETE", "/episodefile/7"), ("POST", "/command")])
        phases = [(r.get("method"), r.get("phase")) for r in self.journal()]
        self.assertIn(("DELETE", "ok"), phases)
        self.assertIn(("POST", "error"), phases)


if __name__ == "__main__":
    unittest.main()
