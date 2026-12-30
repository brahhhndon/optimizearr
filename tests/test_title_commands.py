"""More safe commands (episode search and releases, queue Grab now,
Unblock, Rename one title, Plex refresh and date-added fix for one item, NZBGet resume, Leaving Soon Keep, Snooze /
Unsnooze) and the Queue page's fresh state. Offline: the arr client's gates, cmd_act against fakes, the sweep and
Leaving Soon state, and the page's /act route with a fake runner.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_leaving_soon as LS  # noqa: E402
import test_plex_addedat as PA  # noqa: E402


def client(app="radarr", protect=True, records=None):
    """a page client (safe_actions) whose GETs answer from records and whose writes are recorded"""
    c = T.Client("http://arr/api/v3", "k", app, "lib", protect, retry_waits=[])
    c.safe_actions = True
    c.sent = []
    recs = records or {}

    def send(m, p, d):
        c.sent.append((m, p, json.loads(d) if d else None))
        if m == "GET":
            for k, v in recs.items():
                if p == k or (k.endswith("*") and p.startswith(k[:-1])):
                    return json.loads(json.dumps(v))
            return None
        return {}
    c._send = send
    return c


def writes(c):
    return [x for x in c.sent if x[0] != "GET"]


class Gates(unittest.TestCase):
    def test_episode_search_one_episode_only(self):
        c = client("sonarr")
        c.post("/command", {"name": "EpisodeSearch", "episodeIds": [77]})
        for bad in ({"name": "EpisodeSearch", "episodeIds": [77, 78]}, {"name": "EpisodeSearch", "episodeIds": []},
                    {"name": "EpisodeSearch", "episodeIds": [77], "seriesId": 3},
                    {"name": "EpisodeSearch", "episodeIds": ["77"]}, {"name": "EpisodeSearch", "episodeIds": 77}):
            with self.assertRaises(T.Abort, msg=bad):
                c.post("/command", bad)
        with self.assertRaises(T.Abort):                       # a Sonarr command, not Radarr's
            client("radarr").post("/command", {"name": "EpisodeSearch", "episodeIds": [1]})
        self.assertEqual(writes(c), [("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [77]})])

    def test_queue_grab_only_the_path_cmd_act_named(self):
        c = client(protect=False)
        with self.assertRaises(T.Abort):
            c.post("/queue/grab/9", None)                      # nothing named yet, even on a tiered library
        c.queue_grab = "/queue/grab/9"
        c.post("/queue/grab/9", None)
        for p, b in (("/queue/grab/10", None), ("/queue/grab/bulk", {"ids": [9, 10]}), ("/queue/grab/9", {"x": 1}),
                     ("/queue/9", None)):
            with self.assertRaises(T.Abort, msg=p):
                c.post(p, b)
        with self.assertRaises(T.Abort):
            c.delete("/queue/grab/9")
        self.assertEqual(writes(c), [("POST", "/queue/grab/9", None)])

    def test_unblock_one_entry_only(self):
        c = client()
        with self.assertRaises(T.Abort):
            c.delete("/blocklist/5")
        c.unblock = "/blocklist/5"
        c.delete("/blocklist/5")
        for bad in ("/blocklist/6", "/blocklist/bulk", "/blocklist/5?x=1", "/blocklist"):
            with self.assertRaises(T.Abort, msg=bad):
                c.delete(bad)
        self.assertEqual(writes(c), [("DELETE", "/blocklist/5", None)])

    def test_rename_exactly_the_previewed_body(self):
        c = client(protect=False)
        body = {"name": "RenameFiles", "movieId": 12, "files": [7, 8]}
        with self.assertRaises(T.Abort):
            c.post("/command", body)                            # cmd_act set nothing
        c.rename_cmd = dict(body)
        with self.assertRaises(T.Abort):
            c.post("/command", body)                            # not a library whose files may be renamed
        c.rename_ok = True
        c.post("/command", body)
        for bad in ({"name": "RenameFiles", "movieId": 12, "files": [7]},
                    {"name": "RenameFiles", "movieId": 12, "files": [7, 8], "x": 1},
                    {"name": "RenameFiles", "movieId": 13, "files": [7, 8]},
                    {"name": "RenameMovie", "movieIds": [12]}):
            with self.assertRaises(T.Abort, msg=bad):
                c.post("/command", bad)
        for bad in ({"name": "RenameFiles", "movieId": 12, "files": []},
                    {"name": "RenameFiles", "movieId": 12, "files": [7, 7]},
                    {"name": "RenameFiles", "seriesId": 12, "files": [7]}):
            c.rename_cmd = bad                                  # even if cmd_act built it wrong
            with self.assertRaises(T.Abort, msg=bad):
                c.post("/command", bad)
        self.assertEqual(len(writes(c)), 1)

    def test_usenet_rules_and_other_writes_still_refused(self):
        c = client(records={"/queue/details": [{"id": 3, "protocol": "usenet"}]})
        c.queue_grab, c.unblock = "/queue/grab/9", "/blocklist/5"
        tail = "&skipRedownload=false&changeCategory=false"
        for bad in ("/queue/3?removeFromClient=true&blocklist=false" + tail,
                    "/queue/3?removeFromClient=false&blocklist=true" + tail, "/movie/1", "/moviefile/1"):
            with self.assertRaises(T.Abort, msg=bad):
                c.delete(bad)
        for p, b in (("/command", {"name": "MissingMoviesSearch"}), ("/command", {"name": "RenameMovie",
                                                                                     "movieIds": [1]}),
                     ("/config/naming", {"x": 1})):
            with self.assertRaises(T.Abort):
                c.post(p, b)


class FakeModel(SC.FakeModel):
    def protected(self, n):
        cfg = self.inst(n)
        return cfg is None or cfg.get("mode") == "protect"

    def rename_ok(self, n):
        cfg = self.inst(n)
        return cfg is not None and (not self.protected(n) or cfg.get("rename") is True)

    def tool_info(self):
        return {"data_sha": "sha1"}


def act_args(**kw):
    a = dict(do="search", instance="kr", item=12, season=None, title="Parasite", guid=None, indexer=None, release=None,
             queue=None, blocklist=False, file=None, after=None, episode=None, blk=None, files=None, rk=None,
             section=None, days=None, key=None, preview=False)
    a.update(kw)
    return type("A", (), a)()


class Act(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = FakeModel({"instances": {"kr": {"app": "radarr", "mode": "protect"},
                                              "kr4k": {"app": "radarr", "mode": "protect", "rename": True},
                                              "tv": {"app": "sonarr", "mode": "protect"},
                                              "rad": {"app": "radarr", "mode": "tiered"}},
                                "nzbget": {"url": "http://ng:6789", "user_env": "NG_USER", "pass_env": "NG_PASS"}},
                               self.tmp)

    def run_act(self, clients=None, **kw):
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: clients or {}), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model, act_args(**kw))
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def journal(self):
        d = os.path.join(self.tmp, "journals")
        rows = []
        for f in sorted(os.listdir(d)):
            with open(os.path.join(d, f)) as fh:
                rows += [dict(json.loads(x), _file=f) for x in fh]
        return rows

    def test_episode_search_and_releases(self):
        c = client("sonarr", records={"/episode/77": {"id": 77, "seriesId": 12, "seasonNumber": 1, "episodeNumber": 2},
                                      "/release?episodeId=77": [{"guid": "g1", "indexerId": 2, "title": "S.S01E02"}]})
        res = self.run_act({"tv": (c, "sonarr", "4.0")}, do="episode-search", instance="tv", episode=77, title="Show")
        self.assertIn("S01E02", res["message"])
        self.assertEqual(writes(c), [("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [77]})])
        self.assertEqual(self.journal()[-1]["what"], "Search: Show S01E02")
        res = self.run_act({"tv": (c, "sonarr", "4.0")}, do="episode-releases", instance="tv", episode=77)
        self.assertEqual(res["releases"][0]["guid"], "g1")
        self.assertEqual(len(writes(c)), 1)                            # releases only reads
        with self.assertRaises(T.Abort):                               # another series' episode
            self.run_act({"tv": (c, "sonarr", "4.0")}, do="episode-search", instance="tv", episode=77, item=13)
        with self.assertRaises(T.Abort):                               # a movie library
            self.run_act({"kr": (client(), "radarr", "5.0")}, do="episode-search", episode=77)

    def mem_client(self, mem):
        """a page client (with its gates) in front of a MemArr"""
        c = T.Client("http://arr/api/v3", "k", mem.app, "tv", True, retry_waits=[])
        c.safe_actions, c.sent = True, []

        def send(m, p, d):
            c.sent.append((m, p, json.loads(d) if d else None))
            return {"GET": lambda: mem.get(p), "POST": lambda: mem.post(p, json.loads(d) if d else None),
                    "DELETE": lambda: mem.delete(p)}[m]()
        c._send = send
        return c

    def test_sonarr5_pending_ids_differ_between_queue_and_details(self):
        # Sonarr 5: the paged /queue (the ids the page shows, and DELETE /queue/{id}) has one record per episode,
        # "pending-{id}-ep{episode}"; /queue/details and POST /queue/grab/{id} use "pending-{id}"
        def mem():
            return T.MemArr("sonarr", version="5.0.0", queue=[
                {"id": 7, "seriesId": 12, "status": "delay", "protocol": "usenet", "episodeIds": [101, 102],
                 "title": "Show.S01E01E02.1080p.WEB-DL.x265-GRP"}])
        m = mem()
        paged = [r["id"] for r in T.queue_read(m, "sonarr")["records"]]
        self.assertEqual(len(paged), 2)
        self.assertNotIn(7, paged)
        self.assertEqual([r["id"] for r in m.get("/queue/details?seriesId=12")], [7])
        with self.assertRaises(RuntimeError):
            m.post(f"/queue/grab/{paged[0]}", None)                      # the paged id is not the grab id
        with self.assertRaises(RuntimeError):
            m.delete("/queue/7?removeFromClient=false&blocklist=false")  # nor the details id the delete id
        # Grab now from the page's (paged) id posts the details id
        m = mem()
        c = self.mem_client(m)
        res = self.run_act({"tv": (c, "sonarr", "5.0")}, do="queue-grab", instance="tv", queue=paged[0], title="Show")
        self.assertIn("Show.S01E01E02", res["message"])
        self.assertEqual(writes(c), [("POST", "/queue/grab/7", None)])
        self.assertEqual(m.grabbed, [7])
        # Remove from the page's (paged) id deletes that id
        m = mem()
        c = self.mem_client(m)
        res = self.run_act({"tv": (c, "sonarr", "5.0")}, do="queue-remove", instance="tv", queue=paged[1],
                           title="Show")
        self.assertIn("removed", res["message"])
        self.assertEqual(writes(c)[0][1], f"/queue/{paged[1]}?removeFromClient=false&blocklist=false"
                                          "&skipRedownload=false&changeCategory=false")
        self.assertEqual(m.queue, [])

    def test_grab_refuses_a_delayed_release_it_cannot_match(self):
        rec = {"id": 10007101, "seriesId": 12, "status": "delay", "title": "Show.S01E01"}
        twins = [{"id": 7, "seriesId": 12, "status": "delay", "title": "Show.S01E01"},
                 {"id": 8, "seriesId": 12, "status": "delay", "title": "Show.S01E01"}]
        for details in ([], twins):
            c = client("sonarr", records={"/queue/details?seriesId=12": details,
                                          "/queue?*": {"totalRecords": 1, "records": [rec]}})
            with self.assertRaises(T.Abort):
                self.run_act({"tv": (c, "sonarr", "5.0")}, do="queue-grab", instance="tv", queue=10007101)
            self.assertEqual(writes(c), [])

    def test_queue_grab_checks_title_and_delay(self):
        rec = {"id": 9, "movieId": 12, "status": "delay", "title": "Parasite.2019"}
        recs = {"/queue/details?movieId=12": [rec]}
        c = client(records=recs)
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="queue-grab", queue=9)
        self.assertIn("Parasite.2019", res["message"])
        self.assertEqual(writes(c), [("POST", "/queue/grab/9", None)])
        self.assertIn("Grab now: Parasite: Parasite.2019", self.journal()[-1]["what"])
        rec["status"] = "downloading"
        with self.assertRaises(T.Abort):
            self.run_act({"kr": (client(records=recs), "radarr", "5.0")}, do="queue-grab", queue=9)
        rec.update(status="pending", movieId=13)
        with self.assertRaises(T.Abort):
            self.run_act({"kr": (client(records=recs), "radarr", "5.0")}, do="queue-grab", queue=9)

    def test_unblock_preview_apply_and_search(self):
        rec = {"id": 5, "movieId": 12, "sourceTitle": "Parasite.2019.x265-GRP", "date": "2026-12-01T10:00:00Z",
               "message": "Stalled", "indexer": "idx", "protocol": "torrent"}
        c = client(records={"/blocklist?*": {"records": [rec]}})
        res = self.run_act({"kr": (c, "radarr", "5.0")}, do="unblock", blk=5, preview=True)
        self.assertEqual(res["preview"]["release"], "Parasite.2019.x265-GRP")
        self.assertEqual(writes(c), [])
        self.assertIn("movieIds=12", c.sent[0][1])
        self.run_act({"kr": (c, "radarr", "5.0")}, do="unblock", blk=5, after="search")
        self.assertEqual(writes(c), [("DELETE", "/blocklist/5", None),
                                     ("POST", "/command", {"name": "MoviesSearch", "movieIds": [12]})])
        self.assertIn("Unblock + search: Parasite: Parasite.2019.x265-GRP", self.journal()[-1]["what"])
        for kw in ({"blk": 6}, {"blk": 5, "item": 13}):               # not on its list, another title
            with self.assertRaises(T.Abort, msg=kw):
                self.run_act({"kr": (client(records={"/blocklist?*": {"records": [rec]}}), "radarr", "5.0")},
                             do="unblock", **kw)
        tv = client("sonarr", records={"/blocklist?*": {"records": [dict(rec, movieId=None, seriesId=12,
                                                                         episodeIds=[70])]}})
        self.run_act({"tv": (tv, "sonarr", "4.0")}, do="unblock", instance="tv", blk=5, after="search")
        self.assertEqual(writes(tv)[-1], ("POST", "/command", {"name": "EpisodeSearch", "episodeIds": [70]}))

    def test_rename_preview_then_exact_files(self):
        prev = [{"movieId": 12, "movieFileId": 7, "existingPath": "Old.mkv", "newPath": "New x265-GRP.mkv"}]
        c = client(protect=False, records={"/rename?movieId=12": prev})
        res = self.run_act({"rad": (c, "radarr", "5.0")}, do="rename", instance="rad", preview=True)
        self.assertEqual(res["preview"]["files"], [{"file": 7, "old": "Old.mkv", "new": "New x265-GRP.mkv"}])
        self.run_act({"rad": (c, "radarr", "5.0")}, do="rename", instance="rad", files="7")
        self.assertEqual(writes(c), [("POST", "/command", {"name": "RenameFiles", "movieId": 12, "files": [7]})])
        key = res["preview"]["key"]
        other = [dict(prev[0], newPath="Something Else.mkv")]           # 1.3.0: the naming changed since the page
        for now, sends in ((prev, 1), (other, 0)):
            c = client(protect=False, records={"/rename?movieId=12": now})
            with contextlib.nullcontext() if sends else self.assertRaises(T.Abort):
                self.run_act({"rad": (c, "radarr", "5.0")}, do="rename", instance="rad", files="7", key=key)
            self.assertEqual(len(writes(c)), sends)
        for files in ("7,8", "8", "", "7,x"):                           # not what the preview listed
            with self.assertRaises(T.Abort, msg=files):
                self.run_act({"rad": (client(protect=False, records={"/rename?movieId=12": prev}), "radarr", "5.0")},
                             do="rename", instance="rad", files=files)
        many = [dict(prev[0], movieFileId=i) for i in range(1, 22)]     # 1.3.0 (X11-1): 21 files need the tick box
        ids = ",".join(str(i) for i in range(1, 22))
        c5 = client(records={"/rename?movieId=12": many})
        with self.assertRaises(T.Abort) as e:
            self.run_act({"rad": (c5, "radarr", "5.0")}, do="rename", instance="rad", files=ids)
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(writes(c5), [])
        self.run_act({"rad": (c5, "radarr", "5.0")}, do="rename", instance="rad", files=ids, understood=True)
        self.assertEqual(len(writes(c5)), 1)
        with self.assertRaises(T.Abort):                                # protected, no "rename": true
            self.run_act({"kr": (client(records={"/rename?movieId=12": prev}), "radarr", "5.0")}, do="rename",
                         files="7")
        c4 = client(records={"/rename?movieId=12": prev})               # protected with "rename": true: allowed
        self.run_act({"kr4k": (c4, "radarr", "5.0")}, do="rename", instance="kr4k", files="7")
        self.assertEqual(len(writes(c4)), 1)

    def test_preview_only_for_preview_commands(self):
        with self.assertRaises(T.Abort):
            self.run_act({"kr": (client(), "radarr", "5.0")}, do="search", preview=True)

    def test_nzbget_resume(self):
        seen = []

        class R:
            def __init__(self, body): self.body = body
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return self.body

        answer = [b'{"result": true}']

        def opener(req, timeout=None):
            seen.append((req.get_method(), req.full_url, json.loads(req.data), dict(req.header_items())))
            return R(answer[0])
        with mock.patch.dict(os.environ, {"NG_USER": "nzbget", "NG_PASS": "ng-secret-pass-123"}), \
                mock.patch.object(T._SIDE_OPENER, "open", opener):
            res = self.run_act(do="nzbget-resume", instance=None, item=None)
            self.assertEqual(res["message"], "NZBGet resumed")
            answer[0] = b'{"result": false}'
            with self.assertRaises(T.Abort):
                self.run_act(do="nzbget-resume", instance=None, item=None)
        m, url, body, hdr = seen[0]
        self.assertEqual((m, url), ("POST", "http://ng:6789/jsonrpc"))
        self.assertEqual(body["method"], "resumedownload")
        self.assertTrue(hdr["Authorization"].startswith("Basic "))
        text = json.dumps(self.journal())
        self.assertNotIn("ng-secret", text)
        self.assertIn("Resume NZBGet", text)
        j = T.Journal(os.path.join(self.tmp, "j.jsonl"))
        for path, params in (("/jsonrpc", {"method": "shutdown"}), ("/jsonrpc", {"method": "config"}),
                             ("/jsonrpc", {"method": "resumedownload", "x": 1}), ("/api", {"method": "resumedownload"})):
            with self.assertRaises(T.Abort):
                T.side_action("NZBGet", self.model.c["nzbget"], None, None, path, params, j, "nzbget")


class Snooze(Act):
    def meta(self):
        with open(os.path.join(self.tmp, "sweep-meta.json")) as fh:
            return json.load(fh)

    def test_snooze_forever_and_unsnooze(self):
        res = self.run_act(do="snooze", instance="tv", item=3, season=2, title="Show", days="forever")
        self.assertIn("until you press Stop skipping", res["message"])
        m = self.meta()["tv:3:2"]
        self.assertEqual((m["next"], m["manual"]), (T.SNOOZE_FOREVER, "forever"))
        r = {"instance": "tv", "id": 3, "season": 2, "lane": "x264"}
        self.assertIn("skipped by you", T.plan_skip(r, self.meta(), {}, set(), set(), {}, time.time()))
        # a tier-data change wakes the sweep's own snoozes, never the owner's
        meta = self.meta()
        meta["tv:4:1"] = {"next": time.time() + 99999, "streak": 4}
        T.save_meta(self.model, meta)
        self.model.tool_info = lambda: {"data_sha": "sha2"}
        m2 = T.load_meta(self.model)
        self.assertEqual(m2["tv:3:2"]["next"], T.SNOOZE_FOREVER)
        self.assertEqual(m2["tv:4:1"]["next"], 0)
        # a grab never resets it either
        m2["tv:3:2"]["pending"] = time.time() - 7200
        _testenv.result_row(self.model, "tv:3:2", m2["tv:3:2"]["pending"], "better")
        T.settle_snoozes(self.model, m2, {})
        self.assertEqual(m2["tv:3:2"]["next"], T.SNOOZE_FOREVER)
        T.save_meta(self.model, m2)
        self.run_act(do="unsnooze", instance="tv", item=3, season=2, title="Show")
        self.assertEqual(self.meta()["tv:3:2"]["next"], 0)
        self.assertNotIn("manual", self.meta()["tv:3:2"])
        whats = [r["what"] for r in self.journal()]
        self.assertIn("Snooze forever: Show", whats)
        self.assertIn("Unsnooze: Show", whats)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "sweep.lock")))

    def test_snooze_days_and_shape(self):
        self.run_act(do="snooze", item=12, days="30")
        self.assertAlmostEqual(self.meta()["kr:12:"]["next"], time.time() + 30 * 86400, delta=60)
        for kw in ({"season": 1}, {"instance": "tv", "item": 3}, {"days": "365"}):
            with self.assertRaises(T.Abort, msg=kw):
                self.run_act(**dict({"do": "snooze", "item": 12, "days": "7"}, **kw))
        with self.assertRaises(T.Abort):
            self.run_act(do="unsnooze", item=99)                       # not snoozed

    def test_waits_in_the_inbox_while_the_sweep_holds_its_lock(self):
        lock = os.path.join(self.tmp, "sweep.lock")
        with open(lock, "w") as fh:
            fh.write(str(os.getpid()))                                  # a live process holds it
        res = self.run_act(do="snooze", item=12, days="7")
        self.assertIn("The upgrade search is running", res["message"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "sweep-meta.json")))      # the search's own file
        with open(os.path.join(self.tmp, T.SWEEP_INBOX_FILE)) as fh:
            self.assertEqual([json.loads(x)["key"] for x in fh], ["kr:12:"])
        self.assertTrue(os.path.exists(lock))                           # never someone else's lock removed
        with open(lock, "w") as fh:
            fh.write("999999")                                          # a dead pid: a stale lock
        self.run_act(do="snooze", item=13, days="7")
        self.assertEqual({"kr:12:", "kr:13:"} & set(self.meta()), {"kr:12:", "kr:13:"})      # the one that waited too


class LeavingSoonKeep(LS.Base):
    def keep(self, key="tmdb:101", item=1):
        jpath = os.path.join(self.cfg["state_dir"], "journals", "actions-x.jsonl")
        return T.ls_keep(self.model(), "radarr", item, key, "Alpha", jpath)

    def test_keep_holds_out_and_takes_it_out_at_the_next_run(self):
        self.run_ls(apply=True)
        self.assertIn("11", self.plex.members("Leaving Soon", "1"))
        n = len(self.plex.writes)
        msg = self.keep()
        self.assertIn("held out", msg)
        self.assertEqual(len(self.plex.writes), n)                      # the button itself writes no Plex
        self.assertTrue(self.state()["instances"]["radarr"]["held"]["tmdb:101"]["keep"])
        rc, out = self.run_ls(apply=True)
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))
        self.run_ls(apply=True)                                         # never added back
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))
        st = self.state()
        st["instances"]["radarr"]["held"]["tmdb:101"]["at"] = 1        # a keep hold does not expire with time
        LS.I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        self.run_ls(apply=True)
        self.assertNotIn("11", self.plex.members("Leaving Soon", "1"))
        self.no_arr_writes()
        with open(os.path.join(self.cfg["state_dir"], "journals", "actions-x.jsonl")) as fh:
            self.assertIn("Leaving Soon Keep: Alpha", fh.read())

    def test_never_offered_for_unmonitoring_and_ends_once_in_keep(self):
        self.run_ls(apply=True)
        st = self.state()
        st["instances"]["radarr"]["entries"]["tmdb:101"]["deadline"] = LS.NOW - LS.DAY
        LS.I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        self.keep()
        live = {"items": self.radarr.get("/movie")}
        self.assertEqual(T.leaving_soon_unmonitor(self.model(), "radarr", "radarr", live)[0], [])
        LS.I.wjson(self.overlay, {"schema": 1, "instances": {"radarr": {"variants": {
            "Keep": [{"title": "Alpha", "year": 2001, "tmdbId": 101}]}}}})
        self.run_ls(apply=True)
        self.assertNotIn("tmdb:101", self.state()["instances"]["radarr"]["held"])    # Keep does the job now

    def test_refusals(self):
        self.run_ls(apply=True)
        for kw in ({"key": "tmdb:999"}, {"item": 2}, {"key": "imdb:tt1"}):
            with self.assertRaises(T.Abort, msg=kw):
                self.keep(**kw)


class PlexOne(PA.Movies):
    def setUp(self):
        super().setUp()
        plex, orig = self.plex, self.plex.handle

        def handle(method, path, q, token):
            parts = path.strip("/").split("/")
            if method == "PUT" and len(parts) == 4 and parts[:2] == ["library", "metadata"] and parts[3] == "refresh":
                plex.refreshed = getattr(plex, "refreshed", []) + [parts[2]]
                return 200, {}
            code, body = orig(method, path, q, token)
            if method == "GET" and len(parts) == 3 and parts[:2] == ["library", "metadata"] and code == 200:
                body["MediaContainer"]["Metadata"][0]["librarySectionID"] = plex.items[parts[2]]["_section"]
            return code, body
        self.plex.handle = handle
        self.plex.movie(5, 51, "Elsewhere", PA.NOW, tmdb=555)          # a section plex.sections doesn't list
        self.jdir = os.path.join(self.cfg["state_dir"], "journals")

    def act(self, **kw):
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: self.clients()), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model(), act_args(instance=None, item=None, **kw))
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def test_refresh_one_item_in_a_listed_section(self):
        res = self.act(do="plex-refresh", rk="11")
        self.assertIn("refreshing Alpha", res["message"])
        self.assertEqual(self.plex.refreshed, ["11"])
        with self.assertRaises(T.Abort):
            self.act(do="plex-refresh", rk="51")
        self.assertEqual(self.plex.refreshed, ["11"])
        with self.assertRaises(RuntimeError):
            T.PlexClient(self.cfg["plex"]).put("/library/metadata/11/delete")
        self.no_arr_writes()

    def test_fix_date_dry_run_then_apply_journaled_for_undo(self):
        res = self.act(do="plex-fix-date", rk="11", section="1", preview=True)
        self.assertEqual((res["preview"]["new"], res["preview"]["source"]), (PA.NOW - 300 * PA.DAY, "snapshot"))
        self.assertEqual(self.plex.puts, [])
        res = self.act(do="plex-fix-date", rk="11", section="1")
        self.assertIn("put back", res["message"])
        self.assertEqual(self.plex.added(11), PA.NOW - 300 * PA.DAY)
        self.assertTrue(self.plex.locked(11))
        self.assertEqual([p["id"] for p in self.plex.puts], ["11"])    # that item only (Charlie stays)
        js = [f for f in os.listdir(self.jdir) if S.ADDEDAT_JOURNAL_RX.match(f)]
        self.assertEqual(len(js), 1)
        with open(os.path.join(self.jdir, js[0])) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertTrue(all(r["what"] == "Put the date back (Plex): Alpha (1999)" for r in rows))
        rc, out = self.run_cmd("plex-addedat", undo=os.path.join(self.jdir, js[0]), apply=True)
        self.assertEqual(self.plex.added(11), PA.NOW - PA.DAY + 120)    # the usual undo puts it back
        with self.assertRaises(T.Abort):                                  # never later than Plex: nothing to do now
            self.act(do="plex-fix-date", rk="21", section="1")
        self.no_arr_writes()


for _n in dir(PA.Movies):                  # Movies' library, without running its tests again here
    if _n.startswith("test_") and _n not in PlexOne.__dict__:
        setattr(PlexOne, _n, None)


class Page(SC.Page):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "protect"},
                                     "tv": {"app": "sonarr", "mode": "protect"},
                                     "rad": {"app": "radarr", "mode": "tiered"},
                                     "kr4k": {"app": "radarr", "mode": "protect", "rename": True}}
        self.svc.cfg["plex"] = {"url": "http://plex:32400", "sections": ["Movies"]}
        self.svc.cfg["nzbget"] = {"url": "http://ng:6789", "user_env": "U", "pass_env": "P"}

    def test_act_args(self):
        self.start()
        ok = [({"do": "episode-search", "instance": "tv", "item": "3", "episode": "77"}, "--episode=77"),
              ({"do": "queue-grab", "instance": "kr", "item": "3", "queue": "9"}, "--queue=9"),
              ({"do": "unblock", "instance": "kr", "item": "3", "blk": "5", "after": "search"}, "--after=search"),
              ({"do": "rename", "instance": "kr4k", "item": "3", "files": "7,8"}, "--files=7,8"),
              ({"do": "plex-refresh", "rk": "11"}, "--rk=11"),
              ({"do": "plex-fix-date", "rk": "11", "section": "1"}, "--section=1"),
              ({"do": "nzbget-resume"}, "--do=nzbget-resume"),
              ({"do": "snooze", "instance": "tv", "item": "3", "season": "2", "days": "forever"}, "--days=forever"),
              ({"do": "unsnooze", "instance": "kr", "item": "3"}, "--do=unsnooze"),
              ({"do": "ls-keep", "instance": "rad", "item": "3", "key": "tmdb:101"}, "--key=tmdb:101")]
        for f, want in ok:
            args, _ = self.svc.act_args(f)
            self.assertIn(want, args, f)
        bad = [{"do": "episode-search", "instance": "kr", "item": "3", "episode": "77"},      # Radarr
               {"do": "episode-search", "instance": "tv", "item": "3", "episode": "7,8"},
               {"do": "queue-grab", "instance": "kr", "item": "3"},
               {"do": "unblock", "instance": "kr", "item": "3", "blk": "5", "after": "unmonitor"},
               {"do": "unblock", "instance": "kr", "item": "3", "blk": "1;2"},
               {"do": "rename", "instance": "kr", "item": "3"},                                  # protected
               {"do": "rename", "instance": "kr4k", "item": "3", "files": "7,x"},
               {"do": "rename", "instance": "kr4k", "item": "3", "season": "1"},
               {"do": "plex-refresh", "rk": "../1"}, {"do": "plex-fix-date", "rk": "11"},
               {"do": "snooze", "instance": "tv", "item": "3", "days": "7"},                     # no season
               {"do": "snooze", "instance": "kr", "item": "3", "days": "365"},
               {"do": "snooze", "instance": "kr", "item": "3", "season": "1", "days": "7"},
               {"do": "ls-keep", "instance": "rad", "item": "3", "key": "imdb:tt1"}]
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                self.svc.act_args(f)
        self.svc.cfg.pop("nzbget")
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "nzbget-resume"})

    def test_unblock_confirm_page_has_two_buttons(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "preview": {"release": "Parasite.2019.x265-GRP", "date": "2026-12-01T10:00:00Z",
                                                  "message": "Stalled <b>", "indexer": "idx", "protocol": "torrent"}})
        form = {"do": "unblock", "instance": "kr", "item": "12", "blk": "5", "title": "Parasite", "back": "/queue"}
        code, body, _ = self.req("POST", "/act", self.html(ck), form)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Parasite.2019.x265-GRP", re.sub(r"<wbr>|</?span[^>]*>", "", page))
        self.assertIn("Stalled &lt;b&gt;", page)
        self.assertIn(">Unblock this release<", page)
        self.assertIn(">Unblock and search<", page)
        self.assertIn("name='after' value='search'", page)
        self.assertEqual(self.ran[-1][-1], "--preview")
        self.fake_runner()
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", after="search"))
        self.assertEqual(code, 303)
        self.assertIn("--blk=5", self.ran[-1])
        self.assertIn("--after=search", self.ran[-1])
        self.assertNotIn("--preview", self.ran[-1])

    def test_rename_confirm_carries_the_previewed_files(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "preview": {"files": [{"file": 7, "old": "Old.mkv", "new": "New.mkv"},
                                                            {"file": 8, "old": "Old2.mkv", "new": "New2.mkv"}]}})
        form = {"do": "rename", "instance": "kr4k", "item": "12", "title": "Parasite", "files": "666",
                "back": "/mismatches"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("Rename 2 files of Parasite?", page)
        self.assertIn("New2.mkv", page.replace("<wbr>", ""))
        self.assertIn("name='files' value='7,8'", page)                 # from the preview, not the form
        self.assertNotIn("--files=666", " ".join(self.ran[-1]))
        key = re.search(r"name='key' value='([0-9a-f]{16})'", page).group(1)
        n = len(self.ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", files="7,8"))
        self.assertIn("error=", h["Location"])                            # without the names the page showed: nothing is sent
        self.assertEqual(len(self.ran), n)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", files="7,8", key=key))
        self.assertIn(f"--key={key}", self.ran[-1])
        self.assertEqual((code, h["Location"].split("?")[0]), (303, "/mismatches"))
        self.assertIn("--files=7,8", self.ran[-1])
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, instance="kr"))    # protected, no rename
        self.assertIn("error=", h["Location"])
        self.fake_runner({"ok": True, "preview": {"files": []}})
        code, _, h = self.req("POST", "/act", self.html(ck), form)
        self.assertIn("error=", h["Location"])                            # nothing to rename
        n = len(self.ran)
        self.assertEqual(self.req("POST", "/act", self.origin | ck, dict(form, confirmed="1", files=""))[0], 400)
        self.assertEqual(len(self.ran), n)

    def test_plex_fix_date_confirm_and_refusal(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "preview": {"title": "Alpha (1999)", "section": "Movies", "instance": "radarr",
                                                  "upgraded": 1764000000, "old": 1764000100, "new": 1700000000,
                                                  "source": "snapshot"}})
        form = {"do": "plex-fix-date", "rk": "11", "section": "1", "title": "Alpha (1999)", "back": "/plex"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("Put the date added of Alpha (1999) back?", page)
        self.assertIn(">Put the date added back<", page)
        self.fake_runner(rc=2)
        code, _, h = self.req("POST", "/act", self.html(ck), form)
        self.assertTrue(h["Location"].startswith("/plex?error="))

    def test_queue_acted_marks_and_grab_now(self):
        self.start()
        ck = self.set_password()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        rep = {"at": "2026-12-01T08:00:00", "applied": False, "settings": {}, "rows": [
            {"instance": "kr", "queue_id": 9, "downloadId": "abc", "title": "Parasite", "release": "Parasite.2019.mkv",
             "protocol": "torrent", "category": "stalled", "detail": "", "movieId": 12, "act": False,
             "waiting": ""}],
            "delayed": [{"instance": "kr", "queue_id": 10, "title": "Heat", "release": "Heat.1995.x265-GRP",
                         "protocol": "usenet", "status": "delay", "movieId": 13}]}
        with open(os.path.join(self.svc.state_dir, "queue-clean.json"), "w") as fh:
            json.dump(rep, fh)
        page = self.req("GET", "/queue", ck)[1].decode()
        self.assertIn(">Grab now<", page)
        self.assertIn("name='do' value='queue-grab'", page)
        self.assertIn("/explain?title=Parasite.2019.mkv", page)          # Explain on queue rows
        self.assertIn("value='queue-remove'", page)
        # Remove… opens the standard Confirm page: its h1, browser tab and no Queue tabs or About fold
        conf = self.req("POST", "/act", self.html(ck), {"do": "queue-remove", "instance": "kr", "item": "12",
                                                        "queue": "9", "back": "/queue"})[1].decode()
        self.assertIn("<h1>Confirm</h1>", conf)
        self.assertIn("<title>Remove this download and delete its downloaded files? · Optimizearr</title>", conf)
        self.assertNotIn("<h1>Queue</h1>", conf)
        self.assertIn(S._e(S.QUEUE_REMOVE_FILES_UNDERSTOOD), conf)       # 8a: a torrent's Remove… has a tick box
        _, _, h = self.req("POST", "/act", self.html(ck), {"do": "queue-remove", "instance": "kr", "item": "12",
                                                           "queue": "9", "confirmed": "1", "back": "/queue"})
        self.assertIn("error=", h["Location"])                               # unticked: refused, nothing ran
        self.req("POST", "/act", self.html(ck), {"do": "queue-remove", "instance": "kr", "item": "12", "queue": "9",
                                                 "confirmed": "1", "understood": "1", "back": "/queue"})
        self.req("POST", "/act", self.html(ck), {"do": "queue-grab", "instance": "kr", "item": "13", "queue": "10",
                                                 "back": "/queue"})
        page = self.req("GET", "/queue", ck)[1].decode()
        self.assertIn("removed just now", page)
        self.assertIn("grabbed just now", page)
        self.assertNotIn("value='queue-remove'", page)
        self.assertNotIn(">Grab now<", page)

    def test_ls_keep_stages_keep(self):
        self.start()
        ck = self.set_password()
        self.fake_runner({"ok": True, "message": "Alpha is held out"})
        staged = []
        self.svc.safe_overlay_choices = lambda: {"rad": ["Keep", "Efficient"]}
        self.svc.stage = lambda e: staged.append(e) or [e]
        res = self.svc.act({"do": "ls-keep", "instance": "rad", "item": "1", "key": "tmdb:101", "title": "Alpha",
                            "year": "2001"})
        self.assertIn("Staged as Keep", res["message"])
        self.assertEqual(staged[0]["variant"], "Keep")
        self.assertEqual((staged[0]["instance"], staged[0]["item"]), ("rad", "1"))


for _n in dir(SC.Page):                   # the base page tests run in test_safe_commands
    if _n.startswith("test_") and _n not in Page.__dict__:
        setattr(Page, _n, None)


class Render(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def test_snooze_menu(self):
        libs = {"tv": {"app": "sonarr", "mode": "protect"}, "kr": {"app": "radarr", "mode": "protect"}}
        t = S.key_snooze("tv:3:2", libs)
        html = S.snooze_menu(t, "/search")
        for d in ("7", "30", "90", "forever"):
            self.assertIn(f"name='days' value='{d}'", html)
        self.assertIn("class=rmr", html)                                 # a row menu, with a Close inside
        self.assertIn(">Skip in upgrade search:</span>", html)
        self.assertIn(">Close ✕</label>", html)
        self.assertNotIn("<details", html)
        self.assertIn(">Stop skipping<", S.snooze_menu(S.key_snooze("kr:12:", libs, True), "/search"))
        self.assertIsNone(S.key_snooze("tv:3:", libs))                   # a series target needs its season
        self.assertIsNone(S.key_snooze("other:3:1", libs))

    def test_upgrade_rows_get_episode_buttons(self):
        libs = {"tv": {"app": "sonarr", "mode": "protect"}}
        r = {"key": 77, "item": 3, "season": 2, "title": "Show S02E05"}
        acts = S.upgrade_acts("tv", "sonarr", r, libs)
        # 1.1.2 (68): no loop flag, a one-time drop: the plain search first, then Interactive Search
        self.assertEqual([(a["do"], a["episode"]) for a in acts], [("episode-search", "77"),
                                                                   ("episode-releases", "77")])
        self.assertEqual(S.upgrade_snooze("tv", "sonarr", r, libs)["season"], "2")

    def test_nzbget_paused_row(self):
        svc = mock.Mock()
        items = []
        svc.cfg = {"nzbget": {"url": "http://ng"}, "sab": {"url": "http://sab"}}
        svc.report = lambda k: {"findings": [{"kind": "paused", "text": "NZBGet is paused"},
                                             {"kind": "paused", "text": "SABnzbd is paused"}]} if k == "usenet" else {}
        S.Service._side_fix_items(svc, lambda *a, **k: items.append((a, k)))
        acts = [k["acts"][0]["do"] for a, k in items]
        self.assertEqual(acts, ["nzbget-resume", "sab-resume"])

    def test_history_shows_page_date_fixes(self):
        rows = [{"journal": "plex-addedat-20261207-100000.jsonl", "at": "2026-12-07T10:00:01", "instance": "plex",
                 "method": "PUT", "path": "/library/sections/1/all", "phase": "ok", "error": "",
                 "what": "Fix date added: Alpha (1999)"}]
        ev = S.history_events(rows, [], [], [])
        self.assertEqual((ev[0]["kind"], ev[0]["what"]), ("command", "plex: Fix date added: Alpha (1999)"))
        self.assertEqual(S.journal_undo("plex-addedat-20261207-100000.jsonl", "/x")[:2], ["plex-addedat", "--undo"])

    def test_leaving_soon_and_plex_rows_have_buttons(self):
        d = {"now": "2026-12-07T10:00:00", "enabled": True, "collection": "Leaving Soon", "grace_days": 14,
             "unmonitor": True, "job": {}, "last_run": {"at": "2026-12-07T09:00:00", "mode": "apply", "libraries": [
                 {"instance": "rad", "section": "Movies", "in": [{"title": "Alpha", "year": 2001, "entered": 1,
                                                                  "deadline": 2, "reason": "r", "due": False,
                                                                  "key": "tmdb:101", "id": 1}],
                  "added": [], "removed": [], "waiting": 0, "failed": [], "skipped": {}}]}}
        html = S.render_leaving_soon(d, {"rad": {"app": "radarr", "mode": "tiered"}})
        self.assertIn("name='do' value='ls-keep'", html)
        self.assertIn("name='key' value='tmdb:101'", html)
        self.assertNotIn("ls-keep", S.render_leaving_soon(d, {}))
        p = {"now": "2026-12-07T10:00:00", "configured": True, "last_run": {
            "at": "x", "mode": "dry run", "rows": [{"title": "Alpha", "rk": "11", "section_key": "1",
                                                   "result": "would put back"}], "sections": [], "skipped": {}}}
        html = S.render_plex(p)
        self.assertIn("name='do' value='plex-fix-date'", html)
        self.assertIn("name='do' value='plex-refresh'", html)

    def test_mismatch_rename_once_per_title_and_never_protected_without_rename(self):
        mm = {"at": "x", "instances": {"rad": {"counts": {"name_lacks_group": 2}, "rows": [
            {"cause": "name_lacks_group", "title": "Heat", "season": "", "item": 4, "name": "a"},
            {"cause": "name_lacks_group", "title": "Heat", "season": "", "item": 4, "name": "b"}]}}}
        html = S.render_mismatches(mm, lambda *a: [], libs={"rad": {"app": "radarr", "mode": "tiered"}})
        self.assertEqual(html.count("name='do' value='rename'"), 1)
        html = S.render_mismatches(mm, lambda *a: [], libs={"rad": {"app": "radarr", "mode": "protect"}})
        self.assertNotIn("value='rename'", html)


if __name__ == "__main__":
    unittest.main()
