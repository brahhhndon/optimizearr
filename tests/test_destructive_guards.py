"""Guards on the destructive and bulk buttons: Remove with files only for payloads
in a torrent download folder and not in the library, per-season unmonitors never widen, integrity-scan's "couldn't
check" and its time limit, the strike freeze, quarantine fails closed and never overwrites, Leaving Soon's delete
re-checks each title right before it, Seerr clear's tick box, strict back URLs, tracker hosts only, poster writes
that can fail, and detect-deletions retrying a failed Refresh. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, shutil, socket, stat, subprocess, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import ls_fakes as F  # noqa: E402
import test_ls_delete as LD  # noqa: E402
import test_qbit_queue as P2  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_queue_rules as QR  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_features as FT  # noqa: E402

H1, H2 = QW.H1, QW.H2
DAY, NOW = F.DAY, F.NOW


def _no_inherited_tests(cls, *bases):
    """run only this class's own tests (the base classes' tests run in their own modules)"""
    for b in bases:
        for name in dir(b):
            if name.startswith("test") and name not in cls.__dict__:
                setattr(cls, name, None)
    return cls


# ------------------------------------------------------------------------------------------------ 1. Remove with files
class QbitLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tdir = os.path.join(self.tmp, "torrents")
        self.lib = os.path.join(self.tmp, "movies")
        self.usenet = os.path.join(self.tmp, "nzb")
        for d in (self.tdir, self.lib, self.usenet):
            os.makedirs(d)
        self.m = QW.model(qbit={"url": "http://qb:8080", "path_map": {"/data": self.tmp}},
                          storage={"path_map": {"/movies": self.lib}})
        self.m.c["instances"] = {"radarr": dict(self.m.c["instances"]["radarr"])}
        self.arr = QW.FakeArr()
        self.qb = QW.qb_client(QW.FakeQbHttp(prefs={"save_path": "/data/torrents"}))

    def put(self, d, name):
        p = os.path.join(d, name)
        with open(p, "w") as fh:
            fh.write("x" * 100)
        return p

    def snap(self, *ts):
        return {"configured": True, "ok": True, "torrents": {t["hash"]: t for t in ts},
                "clients": {"qbit": self.qb}, "path_maps": {"qbit": {"/data": self.tmp}}, "torrent_roots": [],
                "label": "qBittorrent", "arr_clients": {}}

    def check(self, t, full=True):
        snap = self.snap(t)
        lib = T.qbit_library_guard(self.m, {"radarr": (self.arr, "radarr", "6")}, snap, full)
        return T.qbit_files_ok(t, snap, lib)

    def test_alone_in_the_torrent_folder_may_go(self):
        self.put(self.tdir, "T aaaa")
        self.assertEqual(self.check(QW.tor(H1, save_path="/data/torrents", content_path="/data/torrents/T aaaa")),
                         (True, ""))

    def test_seeding_from_the_library_folder_keeps_its_files(self):
        self.put(self.lib, "Movie.mkv")                       # one link only: the old check let it go
        ok, why = self.check(QW.tor(H1, save_path="/data/movies", content_path="/data/movies/Movie.mkv"))
        self.assertFalse(ok)
        self.assertIn("root folder", why)

    def test_outside_every_known_download_folder_keeps_its_files(self):
        os.makedirs(os.path.join(self.tmp, "elsewhere"))
        self.put(os.path.join(self.tmp, "elsewhere"), "X")
        ok, why = self.check(QW.tor(H1, save_path="/data/elsewhere", content_path="/data/elsewhere/X"))
        self.assertFalse(ok)
        self.assertIn("not inside a known torrent download folder", why)

    def test_a_file_an_arr_lists_keeps_its_files(self):
        self.put(self.tdir, "T aaaa")
        self.arr.movies = [{"id": 1, "hasFile": True, "path": "/movies/x"}]
        # an arr file mapped straight into the torrent folder (an import that points at the torrent's own file)
        self.m.c["storage"]["path_map"] = {"/movies": self.lib, "/dl": self.tdir}
        self.arr.files = [{"movieId": 1, "path": "/dl/T aaaa"}]
        ok, why = self.check(QW.tor(H1, save_path="/data/torrents", content_path="/data/torrents/T aaaa"))
        self.assertFalse(ok)
        self.assertIn("an app lists", why)

    def test_symlinks_keep_their_files(self):
        d = os.path.join(self.tdir, "T aaaa")
        os.makedirs(d)
        os.symlink(self.put(self.lib, "Movie.mkv"), os.path.join(d, "Movie.mkv"))
        ok, why = self.check(QW.tor(H1, save_path="/data/torrents", content_path="/data/torrents/T aaaa"))
        self.assertFalse(ok)
        self.assertIn("symlink", why)

    def test_sab_folders_and_a_library_check_that_cannot_run_fail_closed(self):
        self.put(self.usenet, "N")
        self.m.c["sab"] = {"url": "http://sab", "path_map": {"/downloads": self.usenet}}
        self.qb = QW.qb_client(QW.FakeQbHttp(prefs={"save_path": "/data/nzb"}))
        ok, why = self.check(QW.tor(H1, save_path="/data/nzb", content_path="/data/nzb/N"))
        self.assertFalse(ok)
        self.assertIn("Usenet", why)
        self.put(self.tdir, "T aaaa")
        t = QW.tor(H1, save_path="/data/torrents", content_path="/data/torrents/T aaaa")
        del self.m.c["storage"]
        self.assertIn("library check couldn't run", self.check(t)[1])
        self.m.c["storage"] = {"path_map": {"/elsewhere": self.lib}}         # the arr's root folder isn't mapped
        self.assertIn("outside storage.path_map", self.check(t)[1])
        self.m.c["storage"] = {"path_map": {"/movies": self.lib}}
        self.m.c["instances"]["sonarr"] = {"app": "sonarr", "url": "http://s", "api_key_env": "X"}
        self.assertIn("could not be read", self.check(t)[1])                 # an arr not read
        self.assertIn("library check couldn't run", T.qbit_files_ok(t, self.snap(t), None)[1])

    def test_tag_obsolete_refuses_a_payload_in_the_library(self):
        self.put(self.lib, "Movie.mkv")
        t = QW.tor(H1, save_path="/data/movies", content_path="/data/movies/Movie.mkv")
        snap = self.snap(t)
        cl = {"radarr": (self.arr, "radarr", "6")}
        ctx = {"tracked": set(), "conf": T.qbit_writes_conf(self.m), "qb": self.qb,
               "lib": T.qbit_library_guard(self.m, cl, snap, True)}
        ok, why, _ = T.qbit_check("qbit-tag-obsolete", t, snap, ctx)
        self.assertFalse(ok)
        self.assertIn("root folder", why)
        ok, why, _ = T.qbit_check("qbit-tag-obsolete", t, snap, dict(ctx, lib=None))
        self.assertFalse(ok)                                                 # no library check: refused


# ------------------------------------------------------------------------------------------------ 2. per-season unmonitor
class UnmonitorNow(unittest.TestCase):
    def test_seasons_planned_but_whole_title_offered_is_refused(self):
        self.assertIsNone(T.ls_unmonitor_now({"id": 1, "seasons": [1]}, {1: {"id": 1}}))
        self.assertEqual(T.ls_unmonitor_now({"id": 1}, {1: {"id": 1}}), {"id": 1})


# ------------------------------------------------------------------------------------------------ 3. integrity-scan
class Integrity(unittest.TestCase):
    def per(self, tmp, n):
        files = []
        for i in range(n):
            p = os.path.join(tmp, f"m{i}.mkv")
            with open(p, "w") as fh:
                fh.write("x")
            files.append(({"id": i + 1, "title": f"M{i}"}, {"id": i + 1, "path": f"/m/m{i}.mkv"}))
        return {"radarr": {"app": "radarr", "files": files}}

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_args_decoding_and_kinds(self):
        seen = []

        def run(args, **kw):
            seen.append((args, kw))
            return subprocess.CompletedProcess(args, 0, '{"format": {"duration": "9"}}', "")
        T.ffprobe_file("ffprobe", "/x.mkv", 60, run=run)
        self.assertEqual(seen[0][0][:5], ["ffprobe", "-v", "error", "-protocol_whitelist", "file"])
        self.assertEqual(seen[0][1].get("errors"), "replace")
        self.assertEqual(set(T.INTEGRITY_FAIL_KINDS), {"zero_duration", "decode_errors"})

    def test_non_utf8_stderr_does_not_crash(self):
        exe = os.path.join(self.tmp, "ffprobe")
        with open(exe, "w") as fh:
            fh.write("#!/bin/sh\nprintf '\\377\\376 bad bytes\\n' >&2\necho '{\"format\": {\"duration\": \"5\"}}'\n")
        os.chmod(exe, os.stat(exe).st_mode | stat.S_IEXEC)
        res = T.ffprobe_file(exe, "/x.mkv", 30)
        self.assertEqual(res["kind"], "decode_errors")
        self.assertIn("bad bytes", res["error"])

    def test_timeouts_are_not_failures_and_not_cached(self):
        def slow(args, **kw):
            raise subprocess.TimeoutExpired(args, kw.get("timeout"))
        rep, cache = T.integrity_scan(self.per(self.tmp, 2), {"/m": self.tmp}, {}, "ffprobe",
                                      dict(T.INTEGRITY_DEFAULTS), slow)
        self.assertEqual(rep["failures"], [])
        self.assertEqual([x["kind"] for x in rep["unchecked"]], ["timeout", "timeout"])
        self.assertEqual(cache, {})
        # an old cache entry that says probe_failed is not trusted either: probed again
        old = {os.path.join(self.tmp, "m0.mkv"): {"ok": False, "kind": "probe_failed", "key": "x"}}
        rep, cache = T.integrity_scan(self.per(self.tmp, 1), {"/m": self.tmp}, old, "ffprobe",
                                      dict(T.INTEGRITY_DEFAULTS), slow)
        self.assertEqual(rep["scanned"], 1)

    def test_saved_as_it_goes_and_stops_before_the_deadline(self):
        ok = lambda args, **kw: subprocess.CompletedProcess(args, 0, '{"format": {"duration": "9"}}', "")  # noqa
        # the cache is written once a minute, not every few files (each write is the whole cache)
        saves, secs = [], iter(range(0, 10000, 10))
        rep, cache = T.integrity_scan(self.per(self.tmp, 45), {"/m": self.tmp}, {}, "ffprobe",
                                      dict(T.INTEGRITY_DEFAULTS), ok, save=lambda c: saves.append(len(c)),
                                      clock=lambda: next(secs))
        self.assertTrue(2 <= len(saves) <= 8 and saves[0] < 20, saves)
        self.assertEqual(saves, sorted(set(saves)))
        ticks = iter(range(100))
        rep, cache = T.integrity_scan(self.per(self.tmp, 10), {"/m": self.tmp}, {}, "ffprobe",
                                      dict(T.INTEGRITY_DEFAULTS), ok, deadline=3, clock=lambda: next(ticks))
        self.assertEqual(rep["scanned"], 3)
        self.assertTrue(rep["stopped_early"])
        self.assertEqual(rep["left"], 7)
        self.assertTrue(T.integrity_conf_errors({"integrity_scan": {"max_minutes": 0}}))
        self.assertEqual(T.integrity_conf_errors({"integrity_scan": {"max_minutes": 30}}), [])


# ------------------------------------------------------------------------------------------------ 4. strike freeze
class Freeze(QR.Rules):
    def test_metadata_stuck_and_low_availability_freeze(self):
        self.assertIn("metadata_stuck", T.QUEUE_FREEZE_CATEGORIES)
        self.assertIn("low_availability", T.QUEUE_FREEZE_CATEGORIES)
        self.radarr.queue = [FT.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        ts = [P2.torrent("h1", state="metaDL", has_metadata=False, progress=0)]
        cfg = self.cfg(categories={"metadata_stuck": True}, strikes=1, min_hours=0)
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, P2.FakeQb(ts, conn="firewalled"))
        st = {}
        rows = {r["queue_id"]: r for r in T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, st,
                                                         time.time(), {"snap": snap})}
        self.assertEqual(rows[1]["category"], "metadata_stuck")
        self.assertIn("strikes frozen", rows[1]["held"])
        self.assertFalse(rows[1]["act"])

    def test_low_availability_off_lets_policy_decide(self):
        self.radarr.queue = [FT.qrec(1, "M.1.1080p.x264-G", downloadId="H1")]
        ts = [P2.torrent("h1", state="downloading", availability=0.4)]
        cfg = self.cfg(categories={"policy": True})
        with mock.patch.object(T, "queue_review", lambda *a: [{"downloadId": "H1", "why": ["not wanted"]}]):
            rows, _ = self.run_qc(ts, cfg)
        self.assertEqual(rows[1]["category"], "policy")
        self.assertIn("availability", rows[1]["low_availability"])
        rows, _ = self.run_qc(ts, self.cfg())
        self.assertEqual(rows[1]["category"], "low_availability")             # nothing else: still reported


_no_inherited_tests(Freeze, QR.Rules)


# ------------------------------------------------------------------------------------------------ 5. quarantine
class Quarantine(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_an_arr_file_outside_the_path_map_fails_closed(self):
        m = QW.model(storage={"path_map": {"/movies": self.tmp}})
        m.c["instances"] = {"radarr": dict(m.c["instances"]["radarr"])}
        arr = QW.FakeArr(movies=[{"id": 1, "hasFile": True, "path": "/elsewhere/M"}],
                         files=[{"movieId": 1, "path": "/elsewhere/M/M.mkv"}])
        refs, why = T.quarantine_references(m, {"radarr": (arr, "radarr", "6")}, {"configured": False})
        self.assertIsNone(refs)
        self.assertIn("outside storage.path_map", why)

    def test_the_move_never_replaces_what_is_there(self):
        src = os.path.join(self.tmp, "a.mkv")
        dst = os.path.join(self.tmp, T.QUARANTINE_DIR, "20261208", "a.mkv")
        with open(src, "w") as fh:
            fh.write("src")
        os.makedirs(os.path.dirname(dst))
        with open(dst, "w") as fh:
            fh.write("already here")
        j = T._ActJournal(os.path.join(self.tmp, "j", "actions-20261208.jsonl"), "t")
        row = {"src": src, "dst": dst, "size": 3, "mtime": 0}
        real = os.path.lexists
        with mock.patch.object(T.os.path, "lexists", lambda p: False if p == dst else real(p)):   # the race
            res = T.quarantine_move(row, j, "qr1")
        self.assertIsNot(res, True)
        with open(dst) as fh:
            self.assertEqual(fh.read(), "already here")
        self.assertTrue(os.path.exists(src))
        os.unlink(dst)
        self.assertIs(T.quarantine_move(row, j, "qr1"), True)
        self.assertFalse(os.path.exists(src))
        with open(dst) as fh:
            self.assertEqual(fh.read(), "src")

    def test_quarantined_files_are_never_candidates_again(self):
        m = QW.model()
        m.state_dir = os.path.join(self.tmp, "state")
        os.makedirs(m.state_dir)
        q = f"/host/media/{T.QUARANTINE_DIR}/20261208/x.mkv"
        with open(os.path.join(m.state_dir, "storage-audit.json"), "w") as fh:
            json.dump({"fs": {"untracked": [{"path": q}, {"path": "/host/media/y.mkv"}]}}, fh)
        with open(os.path.join(m.state_dir, "torrent-audit.json"), "w") as fh:
            json.dump({"orphans": [{"path": q}]}, fh)
        self.assertEqual([c["path"] for c in T.quarantine_candidates(m).values()], ["/host/media/y.mkv"])
        root = os.path.join(self.tmp, "torrents")
        os.makedirs(os.path.join(root, T.QUARANTINE_DIR))
        snap = {"torrents": {}}
        rep = T.torrent_audit(snap, {}, [root], min_age_days=0, check_links=False)
        self.assertEqual(rep["orphans"], [])


# ------------------------------------------------------------------------------------------------ 6. Leaving Soon delete
class LsDelete(F.LsBase):
    def test_state_and_last_play_read_again_before_each_title(self):
        st_path = os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)

        def meanwhile(it):
            with open(st_path) as fh:
                st = json.load(fh)
            st["instances"]["radarr"]["held"]["tmdb:102"] = {"at": NOW, "keep": True, "why": "Keep"}
            with open(st_path, "w") as fh:
                json.dump(st, fh)
            self.plex.items["13"]["lastViewedAt"] = NOW - 60                 # Charlie played just now
        self.radarr.on_get["/movie/1"] = meanwhile
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", "radarr:tmdb:103", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.deletes(self.radarr), [("DELETE", "/movie/1?deleteFiles=true&addImportExclusion=false")])
        self.assertIn("kept", res["message"])
        self.assertIn("read again just now", res["message"])
        st = self.state()["instances"]["radarr"]
        self.assertTrue(st["entries"]["tmdb:101"]["deleted_at"])
        self.assertTrue(st["held"]["tmdb:102"]["keep"])                     # the Keep set meanwhile is not lost

    def test_one_title_timing_out_does_not_stop_the_batch(self):
        real = self.radarr.handle

        def handle(method, path, body):
            if method == "DELETE" and path.startswith("/movie/1?"):
                raise socket.timeout("timed out")
            return real(method, path, body)
        self.radarr.handle = handle
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertIn("FAILED 1", res["message"])
        self.assertEqual([x["title"] for x in self.radarr.items], ["Alpha", "Charlie", "Delta"])

    def test_folder_checks_before_deleting_files(self):
        self.radarr.items[0]["path"] = "/movies"                              # the root folder itself
        self.radarr.items[1]["path"] = "/other/Bravo"                         # outside every root folder
        self.radarr.items[2]["path"] = "/movies/usenet/Charlie"               # a Usenet folder
        rc, msg, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", "radarr:tmdb:103", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("is (or holds) a root folder", msg)
        self.assertIn("not inside one of Radarr/Sonarr's root folders", msg)
        self.assertIn("Usenet", msg)
        self.assertEqual(self.deletes(self.radarr), [])

    def test_sab_folders_count_as_usenet(self):
        cli = type("C", (), {"get": lambda self, p: [{"path": "/movies"}]})()
        m = self.model()
        m.c["sab"] = {"url": "http://sab", "path_map": {"/downloads": "/movies/dl"}}
        self.assertIn("Usenet", T.ls_delete_path_refusal(m, cli, {"path": "/movies/dl/X"}))
        self.assertEqual(T.ls_delete_path_refusal(m, cli, {"path": "/movies/X"}), "")

    def test_monitored_again_is_refused(self):
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.save_state()
        rc, msg, _ = self.ls_delete("radarr:tmdb:101", understood=True)        # the arr monitors it (again)
        self.assertEqual(rc, 2)
        self.assertIn("monitored again", msg)
        self.assertEqual(self.deletes(self.radarr), [])


class LsDeleteSeasons(LD.PerSeason):
    def test_an_odd_answer_about_the_files_is_no_deleted_season(self):
        """1.2.7: null, {} or a message in place of the file list, from any of the reads on: no file goes, none is recorded"""
        real, first = self.sonarr.handle, copy.deepcopy((self.sonarr.files, self.sonarr.items, self.sonarr.episodes))
        for odd in (None, {}, {"message": "x"}):
            for k in range(1, 9):                                    # the 7th is the read of the delete itself
                self.save_state()
                asked = []

                def handle(method, path, body, odd=odd, k=k, asked=asked):
                    if method == "GET" and path.startswith("/episodefile?"):
                        asked.append(path)
                        if len(asked) >= k:
                            return odd
                    return real(method, path, body)
                self.sonarr.handle = handle
                gone = len(self.deletes(self.sonarr))
                self.ls_delete("sonarr:tvdb:501", understood=True)
                e = self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]
                if len(self.deletes(self.sonarr)) != gone:
                    break                                            # every read before the delete was tried
                self.assertFalse(e.get("deleted_seasons"), (odd, k))
            self.assertGreater(k, 7)
            self.sonarr.files, self.sonarr.items, self.sonarr.episodes = copy.deepcopy(first)

    def test_a_failed_episode_delete_still_unmonitors_and_records(self):
        real = self.sonarr.handle

        def handle(method, path, body):
            if method == "DELETE" and path == "/episodefile/71":
                raise RuntimeError("DELETE /episodefile/71: HTTP 500")
            return real(method, path, body)
        self.sonarr.handle = handle
        rc, msg, _ = self.ls_delete("sonarr:tvdb:501", understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("HTTP 500", msg)
        s = self.sonarr.items[0]
        self.assertEqual({x["seasonNumber"]: x["monitored"] for x in s["seasons"]}, {1: False, 2: True})
        e = self.state()["instances"]["sonarr"]["entries"]["tvdb:501"]
        self.assertEqual(e["partly_deleted_seasons"], [1])
        self.assertEqual(e["deleted_files"], 1)
        self.assertNotIn("deleted_at", e)


_no_inherited_tests(LsDeleteSeasons, LD.PerSeason)


# ------------------------------------------------------------------------------------------------ 7. Seerr clear
class SeerrOnly(F.LsBase):
    def setUp(self):
        super().setUp()
        self.cfg["seerr"] = {"url": "http://seerr.invalid", "api_key_env": "SEERR_API_KEY"}
        self.write_cfg()

    def test_needs_its_tick_box_and_never_for_season_entries(self):
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.entry("sonarr", "tvdb:501", 1, "51", status="unmonitored", unmonitored_at=NOW - DAY, seasons=[1])
        self.save_state()
        rc, why, _ = self.ls_delete("radarr:tmdb:101", seerr_only=True)
        self.assertEqual(rc, 2)
        self.assertIn(T.LS_SEERR_UNDERSTOOD, why)
        rc, why, _ = self.ls_delete("sonarr:tvdb:501", seerr_only=True, understood=True)
        self.assertEqual(rc, 2)
        self.assertIn("only some seasons", why)


# ------------------------------------------------------------------------------------------------ 9. tracker text
class Tracker(unittest.TestCase):
    def test_host_only_and_messages_without_urls(self):
        t = {"hash": H1, "tracker": "https://tr.example.org:443/a/PASSKEY123/announce?x=1"}
        self.assertEqual(T.qbit_summary(t)["tracker"], "tr.example.org")
        self.assertEqual(T.qbit_summary({"tracker": "tr.example.org/PASSKEY"})["tracker"], "tr.example.org")
        self.assertEqual(T.qbit_summary({"tracker": "x" * 300})["tracker"], "")
        self.assertEqual(T.qbit_summary({"tracker": None})["tracker"], "")
        cl = type("Q", (), {"get": lambda self, p, **k: [{"url": "https://t/announce", "status": 4,
                                                           "msg": "Unregistered torrent: see https://t/x?pk=SECRET1"}]})()
        msg = T.qbit_unregistered(cl, H1)
        self.assertIn("Unregistered", msg)
        self.assertNotIn("SECRET1", msg)
        self.assertNotIn("https://", msg)


# ------------------------------------------------------------------------------------------------ 10. posters
class Poster(unittest.TestCase):
    def test_a_failed_write_is_not_a_crash(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = QW.model()
        m.state_dir = tmp
        with open(os.path.join(tmp, "posters"), "w") as fh:                  # a file where the folder goes
            fh.write("x")
        with mock.patch.object(T, "_poster_get", lambda cli, item: b"\xff\xd8\xff" + b"0" * 100):
            self.assertFalse(T.cache_poster(m, "radarr", None, 5))
        self.assertEqual(sorted(os.listdir(tmp)), ["posters"])


# ------------------------------------------------------------------------------------------------ 11. detect-deletions
class Detect(F.LsBase):
    def failed_refresh(self):
        run = lambda: self.run_cmd(T.cmd_detect_deletions, only=["radarr"], refresh=True)   # noqa: E731
        run()
        self.radarr.items[1]["hasFile"] = False
        real = self.radarr.handle

        def down(method, path, body):
            if method == "POST":
                raise RuntimeError(f"POST /command: HTTP {self.code}")
            return real(method, path, body)
        self.radarr.handle = down
        rc, _, out = run()
        self.assertEqual(rc, 1, out)
        self.radarr.handle = real
        run()
        return out

    def test_a_refused_refresh_is_tried_again(self):
        self.code = 500
        self.failed_refresh()
        self.assertEqual(self.radarr.commands, [{"name": "RefreshMovie", "movieIds": [2]}])

    def test_a_refresh_with_no_clear_answer_is_not_sent_again(self):
        self.code = 503
        self.failed_refresh()
        self.assertEqual(self.radarr.commands, [])


# ------------------------------------------------------------------------------------------------ 3, 7, 8 on the page
class Page(SC.Page):
    def test_back_urls_refuse_a_trailing_newline(self):
        for b in ("/queue#r-abc\n", "/wanted?lib=x\n", "/title?lib=x&id=3\n", "/fleet#prowlarr\n",
                  "/fix/review?area=queue&i=1\n", "/why-not?title=a\n"):
            self.assertEqual(S.act_back(b), "/fix", repr(b))
        self.assertEqual(S.act_back("/queue#r-abc"), "/queue#r-abc")
        self.assertEqual(S.act_back("/wanted?lib=x"), "/wanted?lib=x")

    def test_seerr_confirm_pages(self):
        page = S.render_ls_delete_confirm("seerr", {"title": "Alpha", "requests": 1, "media": 1},
                                          ["radarr:tmdb:101"], True)
        self.assertIn("name=understood value=1 required", page)
        page = S.render_ls_delete_confirm("delete", {"rows": [{"title": "Alpha", "size": 1e9}], "recycle": {"r": "/b"}},
                                          ["radarr:tmdb:101"], True)
        self.assertIn("name=seerr value=1>", page)
        self.assertNotIn("name=seerr value=1 checked", page)
        self.start()
        with self.assertRaises(ValueError):
            self.svc.ls_delete(["ls-delete", "--seerr-only", "--sel=radarr:tmdb:101"], {})

    def test_couldnt_check_rows_have_no_delete_button(self):
        self.start()
        rep = {"failures": [{"instance": "kr", "item": 12, "file": 7, "app": "radarr", "title": "Parasite",
                             "path": "/m/P.mkv", "kind": "decode_errors", "error": "bad"}],
               "unchecked": [{"instance": "kr", "item": 13, "file": 8, "app": "radarr", "title": "Okja",
                              "path": "/m/O.mkv", "kind": "timeout", "error": "slow"},
                             {"instance": "kr", "item": 14, "file": 9, "app": "radarr", "title": "Mother",
                              "path": "/m/M.mkv", "kind": "probe_failed", "error": "no"}]}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "integrity-scan.json"), "w") as fh:
            json.dump(rep, fh)
        rows = [i for i in self.svc.fix_items() if i["area"] == "decode"]
        self.assertEqual(len(rows), 3)
        dels = [a for i in rows for a in i.get("acts") or [] if a["do"] == "delete-file"]
        self.assertEqual([a["file"] for a in dels], ["7"])
        self.assertEqual(sum("couldn't check" in json.dumps(i) for i in rows), 2)


_no_inherited_tests(Page, SC.Page)


if __name__ == "__main__":
    unittest.main()
