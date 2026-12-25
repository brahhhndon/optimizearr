"""A Managed library's writes go through the real Client._req (1.1.8): the fixed list of them (MANAGED_WRITES), and the
commands that send them (import-as, queue-review, queue-clean, apply's deletes; the rest of the fake-backed command
tests go through it by test_integration.gated). Offline.
Run: python3 -m unittest discover -s tests -v"""
import glob, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402

CUT = T.UnclearAnswer("DELETE /queue/1: the answer is cut short or can't be read")


class TheList(unittest.TestCase):
    def client(self, app="radarr"):
        c = T.Client("http://x.invalid", "k", app, app, False, retry_waits=[])
        c.sent = []
        c._send = lambda m, p, d: c.sent.append((m, p))
        return c

    def test_what_no_command_sends_is_refused_and_nothing_goes(self):
        bad = [("radarr", "DELETE", "/moviefile/123", None), ("radarr", "DELETE", "/movie/1?deleteFiles=true", None),
               ("radarr", "DELETE", "/movie/1", None), ("sonarr", "DELETE", "/series/1?deleteFiles=true", None),
               ("sonarr", "DELETE", "/episodefile/5", None), ("radarr", "PUT", "/config/host/1", {"id": 1}),
               ("radarr", "POST", "/system/shutdown", None), ("radarr", "POST", "/system/restart", None),
               ("radarr", "PUT", "/config/naming/../host/1", {"id": 1}), ("radarr", "PUT", "/config/naming/1\n", {}),
               ("radarr", "PUT", "/config/naming/2", {"id": 1}), ("radarr", "DELETE", "/delayprofile/1", None),
               ("radarr", "DELETE", "/downloadclient/1", None), ("radarr", "PUT", "/indexer/1", {"id": 1}),
               ("radarr", "PUT", "/movie/editor", {"movieIds": [1], "deleteFiles": True}),
               ("radarr", "PUT", "/movie/editor", {"movieIds": [1], "qualityProfileId": 2, "deleteFiles": True}),
               ("radarr", "PUT", "/movie/editor", {"movieIds": [1], "monitored": True}),
               ("radarr", "PUT", "/movie/editor", {"movieIds": [], "qualityProfileId": 2}),
               ("radarr", "DELETE", "/movie/editor", {"movieIds": [1], "deleteFiles": True}),
               ("radarr", "PUT", "/movie/1", {"id": 1}), ("radarr", "PUT", "/series/1", {"id": 1}),
               ("radarr", "POST", "/command", {"name": "Backup"}), ("radarr", "POST", "/command", None),
               ("sonarr", "POST", "/command", {"name": "MoviesSearch", "movieIds": [1]}),
               ("radarr", "POST", "/command", {"name": "ManualImport", "importMode": "move", "files": []}),
               ("radarr", "POST", "/command", {"name": "ManualImport", "importMode": "auto", "files": []}),
               ("radarr", "DELETE", "/queue/1", None), ("radarr", "DELETE", "/queue/bulk", {"ids": [1]}),
               ("radarr", "DELETE", "/queue/1?removeFromClient=true&blocklist=false", None),
               ("radarr", "POST", "/movie", {"title": "x"}), ("radarr", "PATCH", "/customformat/1", {})]
        for app, method, path, body in bad:
            with self.subTest(path=path, body=body):
                c = self.client(app)
                with self.assertRaisesRegex(T.Abort, "BLOCKED"):
                    c._req(method, path, body)
                self.assertEqual(c.sent, [])

    def test_what_the_commands_send_passes(self):
        for app, method, path, body in (
                ("radarr", "DELETE", "/customformat/3", None), ("sonarr", "DELETE", "/qualityprofile/3", None),
                ("radarr", "PUT", "/movie/editor", {"movieIds": [1, 2], "monitored": False}),
                ("sonarr", "PUT", "/series/editor", {"seriesIds": [1], "qualityProfileId": 4}),
                ("sonarr", "PUT", "/series/3", {"id": 3, "seasons": []}),
                ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": [5], "quality": {
                    "quality": {"id": 3, "name": "WEBDL-1080p", "source": "webdl", "resolution": 1080,
                                "modifier": "none"}, "revision": {"version": 1, "real": 0, "isRepack": False}}}),
                ("radarr", "POST", "/delayprofile", {"order": 1}), ("sonarr", "PUT", "/releaseprofile/2", {"id": 2}),
                ("radarr", "POST", "/release", {"guid": "g", "indexerId": 1}),
                ("sonarr", "POST", "/command", {"name": "EpisodeSearch", "episodeIds": [1]}),
                ("sonarr", "DELETE", "/queue/4?removeFromClient=true&blocklist=true&skipRedownload=false"
                                     "&changeCategory=false", None),
                ("radarr", "POST", "/command", {"name": "ManualImport", "importMode": "copy", "files": []})):
            c = self.client(app)
            c._req(method, path, body)
            self.assertEqual(c.sent, [(method, path)])


class Commands(unittest.TestCase):
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        I.Integration.setUp(self)

    def rows(self, pattern):
        out = []
        for f in sorted(glob.glob(os.path.join(self.model.state_dir, "**", pattern), recursive=True)):   # by the second in its name
            with open(f) as fh:
                out += [json.loads(x) for x in fh if x.strip()]
        return out

    def fails(self, e):
        """the arr's answer to every write is e"""
        def say(method, path):
            self.sent.append((method, path))
            raise e
        self.sent = []
        I.gated(self.radarr, "radarr").answer = say

    def test_import_as(self):
        plan = ([{"file": "a.mkv", "size": 1, "quality": "x", "episodes": "",
                  "entry": {"path": "/d/a.mkv", "movieId": 1, "downloadId": "D"}}], [], "Alpha")
        args = dict(instance="radarr", download="D", movie_id=1, series_id=None, apply=True)
        with mock.patch.object(T, "import_as_plan", lambda *a, **k: plan):
            rc, out = self.run_cmd(T.cmd_import_as, **args)
            self.assertEqual((rc, self.radarr.commands[-1]["name"]), (0, "ManualImport"), out)
            for e, phase, words in (
                    (RuntimeError("POST /command: HTTP 400 no"), "error", "was not accepted"),
                    (RuntimeError("POST /command: HTTP 502"), "unknown", "may or may not have started"),
                    (CUT, "unknown", "may or may not have started"),
                    (T.BadAnswer("POST /command: a login page"), "error", "was not accepted")):
                self.fails(e)
                with self.assertRaisesRegex(T.Abort, words):
                    self.run_cmd(T.cmd_import_as, **args)
                self.assertEqual(self.rows("import-as-*.jsonl")[-1]["phase"], phase, e)
                self.assertEqual(len(self.sent), 1)

    def queue(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'"),
                             dict(F.blocked(2, "Caution: Found executable file with extension: '.exe'"))]

    def test_queue_clean(self):
        self.queue()
        rc, out = self.run_cmd(T.cmd_queue_clean, apply=True)
        self.assertEqual([p[:9] for m, p in self.radarr.writes if m == "DELETE"], ["/queue/1?", "/queue/2?"], out)
        for e, phase, sent in ((RuntimeError("DELETE /queue/1: HTTP 500"), "error", 2),
                               (RuntimeError("DELETE /queue/1: HTTP 504"), "unknown", 1), (CUT, "unknown", 1)):
            self.queue()
            self.fails(e)
            rc, out = self.run_cmd(T.cmd_queue_clean, apply=True)
            self.assertEqual(len(self.sent), sent, out)               # no clear answer: nothing more this run
            self.assertEqual(self.rows("queue-clean-*.jsonl")[-1]["phase"], phase)
            self.assertEqual("may or may not have been removed" in out, phase == "unknown", out)

    def test_queue_review_removes_through_the_gate(self):
        self.queue()
        row = {"instance": "radarr", "queue_id": 1, "downloadId": "D1", "title": "Alpha", "release": "Alpha.x264",
               "episodes": 1, "policy": "Standard", "why": ["worse"], "protocol": "usenet", "indexer": "i",
               "client": "c"}
        with mock.patch.object(T, "queue_review", lambda *a, **k: [dict(row)] if a[1] == "radarr" else []):
            rc, out = self.run_cmd(T.cmd_queue_review, apply=True)
            self.assertEqual(rc, 0, out)
            self.assertIn(("DELETE", "/queue/1?removeFromClient=false&blocklist=false&skipRedownload=true"
                                     "&changeCategory=false"), self.radarr.writes)
            rows = self.rows("queue-2*.jsonl")
            self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
            self.fails(CUT)
            rc, out = self.run_cmd(T.cmd_queue_review, apply=True)
        self.assertEqual(rc, 1)
        self.assertIn("may or may not have been removed", out)

    def test_apply_deletes_formats_and_profiles_through_the_gate(self):
        cli = I.gated(self.radarr, "radarr")
        cid = cli.post("/customformat", {"name": "Old one", "specifications": [
            T.spec("x", "ReleaseTitleSpecification", "x")]})["id"]
        pid = cli.post("/qualityprofile", dict(self.radarr.profiles[0], name="Old profile"))["id"]
        cli.delete(f"/customformat/{cid}")
        cli.delete(f"/qualityprofile/{pid}")
        self.assertNotIn("Old profile", [p["name"] for p in self.radarr.profiles])
        with self.assertRaisesRegex(T.Abort, "BLOCKED"):               # and what apply never sends doesn't pass
            cli.delete("/moviefile/11")


if __name__ == "__main__":
    unittest.main()
