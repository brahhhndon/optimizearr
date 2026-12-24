"""Group 3 read-only reports: integrity-scan probes new imports first and follows the replacement of a bad file;
delete confirms say the space they really free (hardlinks); Remove unregistered waits and holds for a tracker outage;
usenet-audit's dead-post report; the "new season won't be grabbed" check; the arr settings snapshot never keeps a
secret and lists what changed. Offline. Run: python3 -m unittest discover -s tests -v"""
import argparse, contextlib, io, json, os, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402

OK = lambda args, **kw: subprocess.CompletedProcess(args, 0, '{"format": {"duration": "9"}}', "")  # noqa: E731
BAD = lambda args, **kw: subprocess.CompletedProcess(args, 0, '{"format": {"duration": "9"}}', "broken")  # noqa


def touch(p, data="x" * 64, mtime=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        fh.write(data)
    if mtime:
        os.utime(p, (mtime, mtime))
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.state_dir = os.path.join(self.tmp, "state")
        os.makedirs(self.m.state_dir)


# ------------------------------------------------------------------------------------------- 21. integrity-scan
class IntegrityOrder(Base):
    def test_newest_imports_are_probed_first(self):
        for i, age in enumerate((5, 1, 3)):                    # m1 is the newest file, m0 the oldest
            touch(os.path.join(self.tmp, "m", f"m{i}.mkv"), mtime=time.time() - age * 86400)
        per = {"r": {"app": "radarr", "files": [({"id": i + 1, "title": f"M{i}"},
                                                 {"id": i + 1, "path": f"/d/m{i}.mkv"}) for i in range(3)]}}
        seen = []

        def run(args, **kw):
            seen.append(os.path.basename(args[-1]))
            return OK(args)
        T.integrity_scan(per, {"/d": os.path.join(self.tmp, "m")}, {}, "ffprobe",
                         dict(T.INTEGRITY_DEFAULTS, files_per_run=2), run)
        self.assertEqual(seen, ["m1.mkv", "m2.mkv"])
        # the arr's dateAdded wins over the file's time
        per["r"]["files"][0][1]["dateAdded"] = "2099-01-01T00:00:00Z"
        seen.clear()
        T.integrity_scan(per, {"/d": os.path.join(self.tmp, "m")}, {}, "ffprobe",
                         dict(T.INTEGRITY_DEFAULTS, files_per_run=1), run)
        self.assertEqual(seen, ["m0.mkv"])

    def test_the_replacement_of_a_deleted_bad_file_is_followed(self):
        d = os.path.join(self.tmp, "m")
        bad = touch(os.path.join(d, "Film.2019.mkv"))
        per = {"r": {"app": "radarr", "files": [({"id": 7, "title": "Film"}, {"id": 70, "path": "/d/Film.2019.mkv"})]}}
        fail = lambda args, **kw: subprocess.CompletedProcess(args, 0, '{"format": {"duration": "0"}}', "")  # noqa
        rep, cache = T.integrity_scan(per, {"/d": d}, {}, "ffprobe", dict(T.INTEGRITY_DEFAULTS), fail)
        self.assertEqual(rep["failures"][0]["kind"], "zero_duration")
        self.assertEqual(cache[bad]["ref"]["item"], 7)              # who it belonged to is cached with a failure
        # Delete the file and search: the bad copy is gone, no file yet -> a follow-up starts
        os.remove(bad)
        empty = {"r": {"app": "radarr", "files": []}}
        idx = {}
        rep2, cache2 = T.integrity_scan(empty, {"/d": d}, cache, "ffprobe", dict(T.INTEGRITY_DEFAULTS), OK, index=idx)
        waiting, done = T.integrity_followups(cache, cache2, idx, {"r"}, {}, time.time() - 5)
        self.assertEqual(list(waiting), ["r|7|"])
        self.assertEqual(done, [])
        # the new copy arrives and fails too: probed first, and said plainly
        touch(os.path.join(d, "Film.2019.REPACK.mkv"))
        touch(os.path.join(d, "Other.mkv"))
        per2 = {"r": {"app": "radarr", "files": [
            ({"id": 9, "title": "Other"}, {"id": 90, "path": "/d/Other.mkv"}),
            ({"id": 7, "title": "Film"}, {"id": 71, "path": "/d/Film.2019.REPACK.mkv"})]}}
        idx = {}
        seen = []

        def run(args, **kw):
            seen.append(os.path.basename(args[-1]))
            return fail(args)
        rep3, cache3 = T.integrity_scan(per2, {"/d": d}, cache2, "ffprobe",
                                        dict(T.INTEGRITY_DEFAULTS, files_per_run=1), run, followups=waiting, index=idx)
        self.assertEqual(seen, ["Film.2019.REPACK.mkv"])
        waiting2, done2 = T.integrity_followups(cache2, cache3, idx, {"r"}, waiting, time.time())
        self.assertEqual(waiting2, {})
        self.assertEqual([x["result"] for x in done2], ["fails too"])

    def test_only_the_same_episode_added_since_counts_as_the_replacement(self):
        d = os.path.join(self.tmp, "m")
        bad = os.path.join(d, "Show.S01E01.mkv")
        old = {bad: {"ok": False, "kind": "zero_duration", "at": 1000,
                     "ref": {"instance": "s", "item": 7, "season": 1, "title": "Show"}}}

        def follow(name, added, at=3000):
            new = {os.path.join(d, name): {"ok": True, "at": at}}
            return T.integrity_followups(old, new, {os.path.join(d, name): ("s|7|1", added)}, {"s"}, {}, 2000)
        # another episode of the season, and one that was there all along, say nothing about it
        self.assertEqual(follow("Show.S01E08.mkv", 1500)[1], [])
        self.assertEqual(follow("Episode eight.mkv", 500)[1], [])
        self.assertEqual([x["result"] for x in follow("Show.S01E01.REPACK.mkv", 1500)[1]], ["ok"])
        self.assertEqual([x["result"] for x in follow("Show.S01E01E02.mkv", 1500)[1]], ["ok"])

    def test_a_folder_that_is_not_there_loses_nothing(self):
        d = os.path.join(self.tmp, "m")
        per = {"r": {"app": "radarr", "files": []}}
        for i in range(4):
            touch(os.path.join(d, f"m{i}.mkv"))
            per["r"]["files"].append(({"id": i + 1, "title": f"M{i}"}, {"id": i + 1, "path": f"/d/m{i}.mkv"}))

        def run(args, **kw):
            return subprocess.CompletedProcess(args, 0, '{"format": {"duration": "%s"}}' % (0 if os.path.basename(args[-1]) == "m1.mkv" else 9), "")
        rep, cache = T.integrity_scan(per, {"/d": d}, {}, "ffprobe", dict(T.INTEGRITY_DEFAULTS), run)
        self.assertEqual(len(rep["failures"]), 1)
        os.rename(d, d + "-away")
        idx = {}
        rep2, cache2 = T.integrity_scan(per, {"/d": d}, cache, "ffprobe", dict(T.INTEGRITY_DEFAULTS), run, index=idx)
        self.assertEqual((sorted(cache2), len(rep2["failures"]), rep2["scanned"]), (sorted(cache), 1, 0))
        self.assertIn("folder not readable", " ".join(rep2["notes"]))
        self.assertEqual(T.integrity_followups(cache, cache2, idx, {"r"}, {}, time.time()), ({}, []))

    def test_a_follow_up_with_no_replacement_ends(self):
        prev = {"r|7|": {"instance": "r", "item": 7, "since": int(time.time()) - 40 * 86400, "title": "Film"}}
        waiting, done = T.integrity_followups({}, {}, {}, {"r"}, prev, time.time())
        self.assertEqual(waiting, {})
        self.assertEqual(done[0]["result"], "no replacement arrived")
        waiting, done = T.integrity_followups({}, {}, {}, set(), prev, time.time())   # library not read: kept
        self.assertEqual(list(waiting), ["r|7|"])

    def test_the_import_webhook_queues_it_only_when_it_is_on(self):
        self.assertIn("integrity-scan", S.WEBHOOK_JOBS)
        self.assertNotIn("integrity-scan", S.WEBHOOK_WRITERS)
        self.assertIn("integrity-scan", S._ARR_HOOK["Download"])
        self.assertIn("integrity-scan", S.RUN_NOW)
        self.assertIs(S.DEFAULTS["jobs"]["integrity-scan"]["enabled"], False)


# ------------------------------------------------------------------------------------------- 22. space freed
class SpaceFreed(Base):
    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp, "media")
        self.m.c["storage"] = {"path_map": {"/data": self.root}}

    def test_hardlinked_files_free_nothing(self):
        film = touch(os.path.join(self.root, "movies", "Film (2019)", "film.mkv"), "x" * 1000)
        touch(os.path.join(self.root, "movies", "Film (2019)", "film.srt"), "x" * 10)
        os.makedirs(os.path.join(self.root, "torrents"))
        os.link(film, os.path.join(self.root, "torrents", "film.mkv"))     # the torrent copy still seeding
        sf = T.space_freed(self.m, ["/data/movies/Film (2019)"])
        self.assertEqual((sf["size"], sf["frees"], sf["held"], sf["held_files"]), (1010, 10, 1000, 1))
        self.assertIsNone(sf["unknown"])
        words = T.space_freed_words(sf, "/recycle")
        self.assertIn("stays on disk", words)
        self.assertIn("Recycle Bin", words)
        self.assertEqual(T.space_freed(self.m, ["/data/movies/Film (2019)/film.srt"])["frees"], 10)

    def test_unknown_rather_than_a_guess(self):
        self.assertTrue(T.space_freed(self.m, ["/elsewhere/x.mkv"])["unknown"])
        self.assertTrue(T.space_freed(self.m, ["/data/movies/missing.mkv"])["unknown"])
        self.assertTrue(T.space_freed(self.m, ["/data/usenet/complete/x.mkv"])["unknown"])   # never looked at
        del self.m.c["storage"]
        self.assertIn("storage.path_map", T.space_freed(self.m, ["/data/x.mkv"])["unknown"])
        self.assertIn("unknown", T.space_freed_words({"unknown": "why"}))

    def test_folders_past_the_cap_are_unknown(self):
        for i in range(5):
            touch(os.path.join(self.root, "tv", "Show", f"e{i}.mkv"))
        self.assertTrue(T.space_freed(self.m, ["/data/tv/Show"], max_files=3)["unknown"])

    def test_confirm_pages_show_it(self):
        page = S.confirm_flat(S.act_confirm_text({"do": "delete-file", "instance": "r", "title": "Film", "path": "f.mkv"},
                                  {"freed_words": "Frees 1.0 GB of 1.0 GB."}))
        self.assertIn("Frees 1.0 GB of 1.0 GB.", page)
        self.assertNotIn("Frees", S.confirm_flat(S.act_confirm_text({"do": "delete-file", "instance": "r", "title": "F"}, None)))
        p = {"rows": [{"instance": "r", "title": "Film", "size": 10, "path": "/data/x"}], "recycle": {"r": ""},
             "total": 10, "freed": {"size": 10, "frees": 0, "held": 10, "held_files": 1, "unknown": None}}
        self.assertIn("stays on disk", S.render_ls_delete_confirm("delete", p, ["r|tmdb:1"], False))


# ------------------------------------------------------------------------------------------- 23. unregistered
class Unregistered(unittest.TestCase):
    def test_outage_by_share_and_a_minimum(self):
        scan = {"hosts": {"t.example": {"unreg": 2, "working": 3}, "u.example": {"unreg": 1, "working": 9},
                          "v.example": {"unreg": 2, "working": 0}}}
        held = T.qbit_unreg_outages(scan, 0.3)
        self.assertIn("t.example", held)                      # 2 of 5 > 30%
        self.assertNotIn("u.example", held)                   # 1 of 10
        self.assertNotIn("v.example", held)                   # 2 torrents only: too few to call it an outage
        self.assertIn("outage", held["t.example"])

    def test_conf_checks(self):
        self.assertEqual(T.qbit_writes_conf({})["unregistered_wait_hours"], 24)
        self.assertFalse(T.qbit_writes_conf_errors({"qbit_writes": {"unregistered_wait_hours": 0,
                                                                    "unregistered_outage_share": 1}}))
        for bad in ({"unregistered_wait_hours": -1}, {"unregistered_wait_hours": "24"},
                    {"unregistered_outage_share": 0}, {"unregistered_outage_share": 2}):
            self.assertTrue(T.qbit_writes_conf_errors({"qbit_writes": bad}), bad)

    def test_check_holds_for_an_outage_and_waits(self):
        class Qb:
            def get(self, path, **kw):
                return [{"url": "https://t.example/a", "status": 4, "msg": "Unregistered torrent"}]
        h = "a" * 40
        t = {"hash": h, "name": "T"}
        ctx = {"qb": Qb(), "tracked": set(), "unreg_outage": {"t.example": "tracker outage likely"},
               "unreg_seen": {h: int(time.time()) - 48 * 3600}, "unreg_wait_hours": 24}
        ok, why, _ = T.qbit_check("qbit-remove-unreg", t, {}, ctx)
        self.assertFalse(ok)
        self.assertIn("outage", why)
        ctx["unreg_outage"] = {}
        self.assertTrue(T.qbit_check("qbit-remove-unreg", t, {}, ctx)[0])
        ctx["unreg_seen"] = {h: int(time.time()) - 3600}
        ok, why, _ = T.qbit_check("qbit-remove-unreg", t, {}, ctx)
        self.assertFalse(ok)
        self.assertIn("unregistered_wait_hours", why)


# ------------------------------------------------------------------------------------------- 24. dead posts
class DeadPosts(unittest.TestCase):
    def test_missing_articles_and_nzbget_health(self):
        snap = {"queue": {"slots": [{"filename": "A", "mb": "1000", "mbmissing": "250", "status": "Queued"},
                                    {"filename": "B", "mb": "1000", "mbmissing": "1", "status": "Queued"},
                                    {"filename": "C", "health": 800, "critical_health": 900}]}}
        out, _ = T.usenet_dead_posts(snap, "SABnzbd", {})
        texts = " | ".join(f["text"] for f in out)
        self.assertIn("A is missing 25%", texts)
        self.assertNotIn("B is", texts)
        self.assertIn("C health 80.0%", texts)
        self.assertTrue(all(f["kind"] == "dead_post" for f in out))

    def test_the_head_job_not_moving(self):
        now = 1_000_000.0
        snap = {"queue": {"paused": False, "slots": [{"filename": "A", "nzo_id": "n1", "mbleft": "500",
                                                      "status": "Downloading"}]}}
        out, keep = T.usenet_dead_posts(snap, "SABnzbd", {}, now)
        self.assertEqual(out, [])
        self.assertEqual(keep["n1"]["mbleft"], 500.0)
        out, keep2 = T.usenet_dead_posts(snap, "SABnzbd", keep, now + 30 * 60)       # too soon to say
        self.assertEqual(out, [])
        self.assertEqual(keep2, keep)
        out, _ = T.usenet_dead_posts(snap, "SABnzbd", keep, now + 50 * 60)
        self.assertEqual([f["kind"] for f in out], ["stalled_post"])
        moving = {"queue": {"slots": [dict(snap["queue"]["slots"][0], mbleft="100")]}}
        self.assertEqual(T.usenet_dead_posts(moving, "SABnzbd", keep, now + 50 * 60)[0], [])
        paused = {"queue": dict(snap["queue"], paused=True)}
        self.assertEqual(T.usenet_dead_posts(paused, "SABnzbd", keep, now + 50 * 60)[0], [])

    def test_abort_hopeless_jobs_setting(self):
        self.assertIn("fail_hopeless_jobs", T.SAB_MISC_KEEP)
        out, _ = T.usenet_dead_posts({"queue": {}, "settings": {"fail_hopeless_jobs": "0"}}, "SABnzbd", {})
        self.assertEqual([f["kind"] for f in out], ["setting"])
        self.assertEqual(T.usenet_dead_posts({"queue": {}, "settings": {"fail_hopeless_jobs": "1"}}, "SABnzbd",
                                             {})[0], [])


# ------------------------------------------------------------------------------------------- 25. new seasons
class Seasons(unittest.TestCase):
    def series(self, **kw):
        return dict({"id": 1, "title": "Show", "titleSlug": "show", "monitored": True, "status": "continuing",
                     "monitorNewItems": "all", "seasons": [{"seasonNumber": 0, "monitored": False},
                                                           {"seasonNumber": 1, "monitored": True},
                                                           {"seasonNumber": 2, "monitored": True}]}, **kw)

    def test_rows(self):
        self.assertEqual(T.season_monitor_rows([self.series()]), [])
        r = T.season_monitor_rows([self.series(monitorNewItems="none")])
        self.assertIn("Monitor New Seasons", r[0]["why"])
        s = self.series()
        s["seasons"][2]["monitored"] = False
        r = T.season_monitor_rows([s])
        self.assertIn("season 2", r[0]["why"])
        self.assertEqual(r[0]["slug"], "show")
        self.assertEqual(T.season_monitor_rows([self.series(status="ended", monitorNewItems="none")]), [])
        self.assertEqual(T.season_monitor_rows([self.series(monitored=False, monitorNewItems="none")]), [])

    def test_ranked_by_plays(self):
        a, b = self.series(id=1, title="Aaa", monitorNewItems="none"), self.series(id=2, title="Bbb",
                                                                                   monitorNewItems="none")
        stats = {T._watch_key("show", "Bbb"): {"plays": 9, "last": 5}}
        self.assertEqual([r["title"] for r in T.season_monitor_rows([a, b], stats)], ["Bbb", "Aaa"])


# ------------------------------------------------------------------------------------------- 26. settings snapshot
SECRETS = ("hunter2-pass", "abcdef0123456789apikey", "tok3n-xyz", "bob-the-user", "https://discord.com/api/webhooks/1/s3cr3t",
           "zzzQUERYKEY", "cookie-value-1", "1234567890:chat")


class FakeArr:
    def __init__(self, dc_enable=True, version="5.1"):
        self.dc_enable, self.version = dc_enable, version

    def get(self, path):
        if path == "/downloadclient":
            return [{"id": 1, "name": "qBittorrent", "enable": self.dc_enable, "implementation": "QBittorrent",
                     "protocol": "torrent", "priority": 1, "tags": [],
                     "fields": [{"name": "host", "value": "qbit"}, {"name": "port", "value": 8080},
                                {"name": "username", "value": SECRETS[3]},
                                {"name": "password", "value": SECRETS[0], "privacy": "password"},
                                {"name": "movieCategory", "value": "radarr"},
                                {"name": "sessionCookie", "value": SECRETS[6]}]}]
        if path == "/indexer":
            return [{"id": 3, "name": "Tracker (Prowlarr)", "enableRss": True, "implementation": "Torznab",
                     "fields": [{"name": "baseUrl", "value": "http://prowlarr:9696/3/api?apikey=" + SECRETS[5]},
                                {"name": "apiKey", "value": SECRETS[1], "privacy": "apiKey"},
                                {"name": "categories", "value": [2000, 2040]}]}]
        if path == "/importlist":
            return []
        if path == "/notification":
            return [{"id": 4, "name": "Discord", "onGrab": True, "implementation": "Discord",
                     "fields": [{"name": "webHookUrl", "value": SECRETS[4]}, {"name": "token", "value": SECRETS[2]},
                                {"name": "chatId", "value": SECRETS[7]}, {"name": "url", "value": SECRETS[4]}]}]
        if path == "/rootfolder":
            return [{"id": 1, "path": "/data/movies", "accessible": True, "freeSpace": 123}]
        if path == "/remotepathmapping":
            return [{"id": 1, "host": "qbit", "remotePath": "/downloads/", "localPath": "/data/torrents/"}]
        if path == "/config/host":
            return {"port": 7878, "apiKey": SECRETS[1], "password": SECRETS[0], "username": SECRETS[3],
                    "authenticationMethod": "forms", "urlBase": "", "branch": "master", "proxyPassword": SECRETS[0]}
        raise RuntimeError(f"unexpected {path}")


class Settings(Base):
    def test_no_secret_ever_lands_in_the_snapshot(self):
        snap = T.arr_settings_snapshot(FakeArr(), "5.1")
        blob = json.dumps(snap)
        for s in SECRETS:
            self.assertNotIn(s, blob)
        self.assertNotIn("apikey=", blob.lower())
        self.assertNotIn("/api/webhooks", blob)
        dc = snap["sections"]["download_clients"]["1"]
        self.assertEqual(dc["fields"]["password"], "(set)")
        self.assertEqual(dc["fields"]["host"], "qbit")
        self.assertEqual(dc["implementation"], "QBittorrent")
        self.assertEqual(snap["sections"]["indexers"]["3"]["fields"]["baseUrl"], "http://prowlarr:9696")
        self.assertEqual(snap["host"]["authenticationMethod"], "forms")
        self.assertNotIn("apiKey", snap["host"])
        self.assertNotIn("freeSpace", snap["sections"]["root_folders"]["1"])      # changes every run: left out

    def test_diff(self):
        a = T.arr_settings_snapshot(FakeArr(), "5.1")
        b = T.arr_settings_snapshot(FakeArr(dc_enable=False), "5.2")
        ch = T.arr_settings_diff(a, b)
        self.assertEqual([(c["section"], c["what"]) for c in ch], [("version", "updated"),
                                                                   ("Download client", "changed")])
        self.assertEqual(ch[1]["fields"], [["enable", True, False]])
        b["sections"].pop("indexers")                  # not read this time: never "removed"
        self.assertFalse([c for c in T.arr_settings_diff(a, b) if c["what"] == "removed"])

    def test_command_and_page(self):
        self.m.c["instances"] = {"r": {"app": "radarr", "mode": "protect"}}
        args = argparse.Namespace(only=None)
        with mock.patch.object(T, "connect", return_value={"r": (FakeArr(), "radarr", "5.1")}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_arr_settings(self.m, args), 0)           # first snapshot: nothing to compare
        with mock.patch.object(T, "connect", return_value={"r": (FakeArr(dc_enable=False), "radarr", "5.1")}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_arr_settings(self.m, args), 1)
        rep = T.read_json_quiet(os.path.join(self.m.state_dir, T.ARR_SETTINGS_REPORT))
        self.assertEqual(rep["instances"]["r"]["changes"][0]["what"], "changed")
        for f in os.listdir(os.path.join(self.m.state_dir, T.ARR_SETTINGS_DIR)):
            with open(os.path.join(self.m.state_dir, T.ARR_SETTINGS_DIR, f)) as fh:
                blob = fh.read()
            for s in SECRETS:
                self.assertNotIn(s, blob)
        self.assertIn("arr-settings", S.RUN_NOW)
        self.assertIn("arr-settings", S.FIX_SOURCES)

    def test_apps_section(self):
        rep = {"at": "2026-12-09T04:50:00", "recent_days": 7, "instances": {"r": {
            "changes": [{"at": 100, "section": "Indexer", "what": "added", "name": "<b>X</b>", "fields": []}],
            "recent": [{"at": 100, "section": "Indexer", "what": "added", "name": "<b>X</b>", "fields": []},
                       {"at": 50, "section": "Download client", "what": "changed", "name": "qB",
                        "fields": [["enable", True, False]]}]}}}
        html_ = S.render_settings_changes(rep)
        self.assertIn("&lt;b&gt;X", html_)
        self.assertNotIn("<b>X", html_)
        self.assertEqual(html_.count(">new</span>"), 1)            # a neutral pill (2.10)
        self.assertIn("Nothing changed", S.render_settings_changes({"instances": {"r": {"recent": []}}}))
        self.assertEqual(S.render_settings_changes(None), "")

    def test_conf(self):
        self.assertFalse(T.arr_settings_conf_errors({"arr_settings": {"keep_days": 10}}))
        self.assertTrue(T.arr_settings_conf_errors({"arr_settings": {"keep_days": 0}}))
        self.assertTrue(T.arr_settings_conf_errors({"arr_settings": {"nope": 1}}))
        self.assertIn("arr_settings", T.KNOWN_CONFIG_KEYS)


if __name__ == "__main__":
    unittest.main()
