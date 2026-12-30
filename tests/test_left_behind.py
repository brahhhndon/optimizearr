"""1.2.6: downloads left behind in the torrent client (backlog 125 to 127). A stuck torrent that must stay in its client
stays in the app's queue too. Offline, on the adversarial tests' fake Radarr and Sonarr.
Run: python3 -m unittest tests.test_left_behind"""
import contextlib, io, json, os, shutil, sys, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_container as C  # noqa: E402
import test_dl_clients as DC  # noqa: E402
import test_features as F  # noqa: E402
import test_qbit_queue as Q  # noqa: E402

NONE_SHARED = mock.patch.object(T, "removal_shared_reason", lambda t, snap, **kw: "")      # known to share its files with none

HAS_FILE = {"title": "M", "runtime": 120, "hasFile": True}                      # an upgrade: only those stay in the queue


class Base(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}
        self.model.c["queue_clean"] = {"strikes": 2, "min_hours": 0}
        self.t = time.time()
        p = mock.patch.object(T.time, "time", lambda: self.t)
        p.start()
        self.addCleanup(p.stop)
        self.dcs([{"name": "c", "removeFailedDownloads": True}])
        self.radarr.queue = [self.stalled(1)]

    def dcs(self, dcs):
        self.radarr.download_clients = dcs

    def stalled(self, i, **kw):
        return F.qrec(i, f"M.{i}.1080p.x264-G", **dict({"status": "warning", "movie": HAS_FILE, "downloadId": f"H{i}", "downloadClient": "c",
                      "errorMessage": "The download is stalled with no connections", "size": 8e9, "sizeleft": 5e9}, **kw))

    def qb(self, **kw):
        # another torrent of this client moves: the line is up, and a stall counts
        return Q.FakeQb([Q.torrent("h1", **dict({"state": "stalledDL", "private": True}, **kw)),
                         Q.torrent("h99", category="other")], prefs={"temp_path_enabled": False})

    def run_qc(self, qb, strikes, cfg=None, **ctx):
        self.t += 3600
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, qb)
        ctx = dict({"snap": snap, "private_indexers": {}, "queue_owners": {}, "clients": {"radarr": 1}}, **ctx)
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", dict(T.queue_clean_settings(self.model), **(cfg or {})),
                             strikes, self.t, ctx)
        return {r["queue_id"]: r for r in T.queue_hold_staying(rows)}        # as a run does

    def row(self, runs=3, cfg=None, **kw):
        st = {}
        for _ in range(runs):
            rows = self.run_qc(self.qb(**kw), st, cfg)
        return rows.get(1), st


class StaysInTheQueue(Base):
    """B"""

    def test_a_stuck_torrent_that_must_stay_in_its_client_stays_in_the_queue(self):
        r, _ = self.row()
        self.assertEqual((r["category"], r["keep_in_client"], r["act"], r["waiting"]), ("stalled", "private torrent", False, ""))
        self.assertEqual((r["held"], r["stays"], r["stays_over"]), (T.QUEUE_STAYS_WORDS, True, True))
        # before its strikes run out it says so too, and never when it would go
        r, _ = self.row(runs=1)
        self.assertEqual((r["held"], r["stays_over"], r["strikes"]), (T.QUEUE_STAYS_WORDS, False, 1))

    def test_every_stuck_category(self):
        on = {"categories": dict(T.QUEUE_CLEAN_DEFAULTS["categories"], metadata_stuck=True, low_availability=True, slow=True),
              "metadata_stuck_hours": 0, "low_availability_hours": 0, "slow_days": 1}
        r, _ = self.row(cfg=on, state="metaDL", has_metadata=False, progress=0.0)
        self.assertEqual((r["category"], r["act"], r["held"]), ("metadata_stuck", False, T.QUEUE_STAYS_WORDS))
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", downloadClient="c", movie=HAS_FILE, sizeleft=5e9)]
        r, _ = self.row(cfg=on, state="downloading", availability=0.4)
        self.assertEqual((r["category"], r["act"], r["held"]), ("low_availability", False, T.QUEUE_STAYS_WORDS))
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", downloadClient="c", movie=HAS_FILE, sizeleft=5e9,
                                    timeleft="9.00:00:00")]
        r, _ = self.row(runs=6, cfg=on, state="downloading")
        self.assertEqual((r["category"], r["act"], r["held"]), ("slow", False, T.QUEUE_STAYS_WORDS))

    def test_a_check_that_is_not_done_yet_holds_it_for_this_run(self):
        """1.2.7: off the queue but still in its client, no run would look at it again"""
        late = f"cross-seed check incomplete (3 file lists {T.KEEP_LATE}"
        row = {"act": True, "category": "stalled", "waiting": "", "keep_in_client": late}
        got = T.queue_hold_staying([dict(row), dict(row, category="malware"), dict(row, keep_in_client="private torrent"),
                                    dict(row, held="x"), dict(row, act=False, waiting="1 strike")])
        self.assertEqual([r["act"] for r in got], [False, True, True, True, False])
        self.assertIn("the next run goes on with it", got[0]["held"])
        self.assertEqual((got[3]["held"], got[4]["waiting"], got[4].get("held")), ("x", "1 strike", None))

    def test_what_goes_as_before(self):
        with NONE_SHARED:
            r, _ = self.row(private=False)                               # it may leave its client: gone from both
        self.assertEqual((r["act"], r.get("held"), r.get("stays")), (True, None, None))
        self.dcs([{"name": "c", "removeFailedDownloads": False}])         # blocklisted all the same: another is searched
        r, _ = self.row()
        self.assertEqual((r["act"], r["keep_in_client"], r.get("stays")), (True, "private torrent", None))
        self.assertIn("removeFromClient=false&blocklist=true", T.queue_delete_path(
            dict(r), T.queue_clean_settings(self.model), {"c": False}))
        self.dcs([{"name": "c", "removeFailedDownloads": True}])
        for cfg in ({"remove_from_client": False}, {"keep_in_client_indexers": ["PublicIdx"]}):
            r, _ = self.row(cfg=cfg)                                     # the owner's choice: they only leave the queue
            self.assertEqual((r["act"], r.get("stays")), (True, None), cfg)
        r, _ = self.row(state="stalledUP", progress=1.0)
        self.assertFalse((r or {}).get("stays"))                         # finished: not this rule's
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'", downloadId="H1",
                                       downloadClient="c")]
        r, _ = self.row()
        self.assertEqual((r["category"], r["act"], r.get("stays")), ("malware", True, None))

    def test_only_an_upgrade_stays(self):
        """while it waits in the queue the app takes no equal release: a title with no file goes, as before 1.2.6"""
        for has, stays in ((True, True), (False, None), (None, None)):
            m = {"title": "M", "runtime": 120} if has is None else dict(HAS_FILE, hasFile=has)
            self.radarr.queue = [self.stalled(1, movie=m)]
            r, _ = self.row()
            self.assertEqual((r["category"], r["act"], r.get("stays"), r["keep_in_client"]),
                             ("stalled", not stays, stays, "private torrent"), has)
            if not stays:
                self.assertIn("removeFromClient=false&blocklist=false", T.queue_delete_path(
                    dict(r), T.queue_clean_settings(self.model), {"c": True}))
        row = {"category": "stalled", "keep_in_client": "x", "indexer": "I", "instance": "sonarr", "client": "c"}
        cfg, t = T.queue_clean_settings(self.model), {"progress": 0.5}
        ep = lambda f: {"episode": {} if f is None else {"hasFile": f}}  # noqa: E731
        for fs, stays in (((True,), True), ((True, True, True), True), ((True, False, True), False), ((False,), False),
                          ((True, None), False), ((None,), False)):
            kind = T.queue_upgrade_kind("sonarr", [ep(f) for f in fs])
            self.assertIs(T.queue_stays_too(row, t, cfg, self.radarr, {}, kind), stays, fs)

    def test_text_as_progress_does_not_end_the_run(self):
        for v in ("0.5", None):
            r, _ = self.row(progress=v, private=False)
            self.assertEqual((r["keep_in_client"], r["act"], r["stays"]), ("its progress is unknown", False, True), v)

    def test_unknown_remove_failed_stays(self):
        with mock.patch.object(T, "_safe_get", lambda cli, path, default=None: default):
            r, _ = self.row()
        self.assertEqual((r["act"], r["stays"]), (False, True))

    def test_no_more_strikes_once_it_has_them_all(self):
        """a download that waits for weeks: neither its count nor its log grows"""
        st, slog = {}, {}
        for _ in range(12):
            rows = self.run_qc(self.qb(), st, strike_log=slog)
        self.assertEqual((rows[1]["strikes"], st["radarr:H1:stalled"]["count"]), (2, 2))
        self.assertEqual(len(slog["radarr:H1"]["log"]), 2)
        self.assertTrue(rows[1]["stays_over"])
        # more strikes asked for since: it counts on up to them
        for _ in range(5):
            rows = self.run_qc(self.qb(), st, {"strikes": 4}, strike_log=slog)
        self.assertEqual(rows[1]["strikes"], 4)

    def test_it_goes_at_once_when_nothing_keeps_it_any_more(self):
        st = {}
        for _ in range(4):
            self.run_qc(self.qb(), st)
        with NONE_SHARED:
            rows = self.run_qc(self.qb(private=False), st)
        self.assertEqual((rows[1]["act"], rows[1].get("held")), (True, None))

    def test_progress_starts_its_strikes_again(self):
        st = {}
        for _ in range(4):
            self.run_qc(self.qb(), st)
        self.radarr.queue[0]["sizeleft"] = 4e9
        self.assertEqual(self.run_qc(self.qb(), st)[1]["strikes"], 1)
        self.assertEqual(self.run_qc(self.qb(), st)[1]["strikes"], 2)

    def test_another_hold_keeps_its_own_words(self):
        r, _ = self.row(cfg={"never_above_percent": 30})
        self.assertIn("at or over your 30% limit", r["held"])
        self.assertTrue(r["stays"])
        self.assertFalse(r.get("stays_over"))                            # it would not have been taken off either


class WholeRun(Base):
    """B through the command: nothing is sent, nothing is moved, nobody is told, and the search goes on"""

    def go(self, qb=None, **kw):
        self.t += 3600
        with mock.patch.object(T, "qbit_client", lambda *a, **k: (qb or self.qb(), "")), \
                mock.patch.object(T, "prowlarr_privacy", lambda m: {"private_indexers": {}}):
            return self.run_cmd(T.cmd_queue_clean, **dict({"apply": True, "hold_not_upgrade": ""}, **kw))

    def report(self):
        with open(T.state_path(self.model, "queue-clean.json")) as fh:
            return json.load(fh)

    def runs(self, n=3, **kw):
        out = ""
        for _ in range(n):
            out += str(self.go(**kw))
        return out

    def test_nothing_is_sent_and_nobody_is_told(self):
        self.model.c["queue_clean"].update(change_category=True, max_removals=1)
        self.dcs([{"name": "c", "removeFailedDownloads": True, "fields": [
            {"name": "movieCategory", "value": "movies"}, {"name": "movieImportedCategory", "value": "movies-done"}]}])
        self.radarr.queue = [self.stalled(i) for i in (1, 2, 3)]
        qb = Q.FakeQb([Q.torrent(f"h{i}", state="stalledDL", private=True) for i in (1, 2, 3)] + [Q.torrent("h99")])
        with mock.patch.object(self.radarr, "delete", side_effect=AssertionError("a held download was sent")):
            out = self.runs(5, qb=qb)
        self.assertNotIn("SAFETY STOP", out)
        self.assertNotIn("GRAB LOOP NEW", out)
        rep = self.report()
        self.assertEqual([(r["held"], r["act"], r.get("moved_category")) for r in rep["rows"]],
                         [(T.QUEUE_STAYS_WORDS, False, None)] * 3)
        self.assertEqual(rep["safety_stop"], [])

    def test_the_bulk_confirm_leaves_it_out_and_the_owners_own_remove_works(self):
        self.runs()
        self.assertIn('"preview": []', str(self.go(apply=False, preview=True)))
        r = self.report()["rows"][0]
        acts = S.queue_acts(r, {"radarr": {"app": "radarr"}}, {})
        self.assertIn("Remove…", [a["label"] for a in acts])

    def test_it_blocks_neither_the_search_nor_a_better_release(self):
        clients = {"radarr": (self.radarr, "radarr", "6.4.4")}
        self.runs()
        self.assertEqual(T.queue_stuck_ids(self.model), {("radarr", "h1")})
        self.assertEqual(T.queued_targets(clients), {("radarr", 1, "")})
        self.assertEqual(T.queued_targets(clients, stuck=T.queue_stuck_ids(self.model)), set())
        # a second download of the same title, one that moves, does count
        self.radarr.queue.append(F.moving(2))
        self.assertEqual(T.queued_targets(clients, stuck=T.queue_stuck_ids(self.model)), {("radarr", 1, "")})

    def test_the_queue_guard_leaves_out_only_what_would_have_gone(self):
        self.runs()
        many = [F.moving(i) for i in range(10, 35)]
        self.radarr.queue += many
        cli = types.SimpleNamespace(get=lambda p: {"totalCount": len(self.radarr.queue)})
        sw = {"max_queue": 25, "indexer_guard": False, "health_guard": False, "command_guard": False, "root_free_guard": False,
              "pool_guard": False}
        with mock.patch.object(T, "queue_read", lambda *a, **k: {"records": self.radarr.queue, "totalRecords": len(self.radarr.queue)}), \
                mock.patch.object(T, "host_guards", lambda *a: []), mock.patch.object(T, "sab_guard", lambda *a: None), \
                mock.patch.object(T, "budget_guard", lambda *a: None), mock.patch.object(T, "cloudflare_guard", lambda *a: None):
            ask = lambda: T.sweep_guards(self.model, {"radarr": (cli, "radarr", "6.4.4")}, sw)  # noqa: E731
            self.assertIsNone(ask())                                     # 26 in the queue, one of them stuck
            self.radarr.queue.append(F.moving(40))
            self.assertIn("26 downloads queued", ask())

    def test_only_while_queue_cleaning_removes(self):
        self.runs(apply=False)
        self.assertTrue(self.report()["rows"][0]["stays_over"])
        self.assertEqual(T.queue_stuck_ids(self.model), set())           # report only: they were never taken off
        self.runs(1)
        self.go(apply=False, look=True)
        self.assertEqual(len(T.queue_stuck_ids(self.model)), 1)          # a look says what the last run said
        self.assertEqual(T.queue_stuck_ids(self.model, self.t + 25 * 3600), set())      # an old report says nothing
        self.runs(1, apply=False)
        self.go(apply=False, look=True)
        self.assertEqual(T.queue_stuck_ids(self.model), set())

    def test_the_page_says_it_stays_in_both(self):
        self.runs()
        r = self.report()["rows"][0]
        w = S.strike_stays(r, self.report()["settings"])
        self.assertIn("Stays in the queue too", w)
        self.assertNotIn("Only leaves the queue", w)
        self.assertIn("stays in the queue until it finishes", S.strike_when(r, None))


class Folders(DC._Folders):
    """a qBittorrent with a folder for unfinished files, real folders and real files"""

    def setUp(self):
        super().setUp()
        self.t = os.path.join(self.root, "t")
        for d in ("movies", "incomplete"):
            os.makedirs(os.path.join(self.t, d))
        self.prefs = {"temp_path_enabled": True, "temp_path": "/data/incomplete"}

    def add(self, h="e1", name="Film.mkv", at="incomplete", **kw):
        self.torrents[h] = dict(Q.torrent(h, private=False, progress=0, completed=0, downloaded=0, uploaded=0, state="stalledDL",
                                          name=name, save_path="/data/movies", download_path="/data/incomplete",
                                          content_path=f"/data/{at}/{name}"), **kw)
        return self.torrents[h]

    def file(self, rel, text="x", size=0):
        p = os.path.join(self.t, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(text)
        return p

    def snap(self, **kw):
        cl = Q.FakeQb(prefs=self.prefs)
        return dict(super().snap(), clients={"qbit": cl}, client=cl, **kw)

    def ask(self, h="e1", limit=0, snap=None):
        """(why it stays, which exception let it go), as queue cleaning asks; everybody else's answer never changes"""
        snap = snap or self.snap()
        t = snap["torrents"].get(h)
        clean, ctx = {"limit": limit}, {"private_indexers": {}, "queue_owners": {}}
        why = T.torrent_keep_reason("I", t, snap, ctx, dict, clean=clean)
        plain = T.torrent_keep_reason("I", t, snap, ctx, dict)
        if clean.get("exception"):
            self.assertNotEqual(plain, "")                   # Remove…, the Undo and the reports: as before
            self.assertNotEqual(T.shared_payload_reason(t, snap), "")
        return why, clean.get("exception")


class NeverGotAByte(Folders):
    """C, the owner's yes of 2026-12-27"""

    def setUp(self):
        super().setUp()
        self.proof()

    def proof(self, **kw):
        """another torrent of the same save path, found through path_map: the mapping is right"""
        self.file("movies/Done/done.mkv", "0123456789")
        self.torrents["ok"] = dict(Q.torrent("ok", private=False, progress=1, size=10, state="stalledUP", name="Done",
                                             save_path="/data/movies", content_path="/data/movies/Done"), **kw)

    def stays(self, words="nothing is downloaded yet", **kw):
        why, used = self.ask(**kw)
        self.assertIn(words, why)
        self.assertIsNone(used)

    def test_stalled_at_zero_with_no_file_goes(self):
        self.add()
        self.assertEqual(self.ask(), ("", "empty"))
        self.add(name="A.Season", at="incomplete/A.Season")                  # a folder with one file inside
        self.torrents["e1"]["content_path"] = "/data/incomplete/A.Season/A.S01E01.mkv"
        self.assertEqual(self.ask(), ("", "empty"))
        self.prefs = {"temp_path_enabled": False, "temp_path": "/data/incomplete"}
        self.add(at="movies", download_path="")
        self.assertEqual(self.ask(), ("", "empty"))

    def test_a_skipped_exe_that_says_finished_goes(self):
        """live, 2026-12-27: qBittorrent skipped the only file, so the torrent is "stoppedUP" at 0 %"""
        for state in ("stoppedUP", "pausedUP", "stalledUP"):
            self.add(name="Show.S06E06.exe", at="movies", state=state, size=0)
            self.assertEqual(self.ask(), ("", "empty"), state)
            self.add(name="Show.S06E06.exe", at="movies", state=state, size=5)      # it wants a file: not a skipped one
            self.assertIsNone(self.ask()[1])

    def test_a_cross_seed_on_a_wrong_path_map_stays(self):
        """it is on real files, not checked yet, so its bytes are 0 as well; the folder path_map names is here, and it is
        the wrong one: nothing of any torrent is found there"""
        self.add(at="movies", state="stalledDL")
        self.assertEqual(self.ask()[1], "empty")                             # the mapping is proven
        wrong = os.path.join(self.root, "wrong")
        os.makedirs(os.path.join(wrong, "movies"))
        os.makedirs(os.path.join(wrong, "incomplete"))
        s = self.snap()
        s["path_maps"]["qbit"] = {"/data": wrong}
        self.stays(snap=s)
        self.file("movies/Film.mkv")                                         # its real file, where the right one points
        self.stays(snap=dict(self.snap(), path_maps={"qbit": {"/data": wrong}}))

    def test_a_finished_torrent_proves_only_its_own_folder(self):
        """1.3.0 (the owner's yes of 2026-12-29): an unfinished one with data proves it too (ProvenByData)"""
        self.add()
        for kw in ({"progress": 0.9}, {"size": 11}, {"size": 0}, {"size": None}, {"save_path": "/data/other"},
                   {"content_path": "/data/movies/Gone"}, {"client_kind": "deluge"}):
            self.proof(**kw)
            s = self.snap()
            s["path_maps"]["deluge"] = s["path_maps"]["qbit"]
            self.assertIsNone(self.ask(snap=s)[1], kw)
        del self.torrents["ok"]
        self.stays()
        self.proof()                                                         # the unfinished folder has an entry of its own
        s = self.snap()
        s["path_maps"]["qbit"]["/data/incomplete"] = os.path.join(self.t, "incomplete")
        self.stays(snap=s)

    def test_one_that_waits_for_a_check_stays(self):
        for state in ("checkingDL", "checkingUP", "checkingResumeData", "stoppedDL", "pausedDL"):
            self.add(at="movies", state=state)
            self.stays()

    def test_one_whose_files_were_moved_away_or_imported_stays(self):
        """its folder is as empty, and a recheck puts it back at 0 %: only its whole life's bytes tell"""
        for kw in ({"downloaded": 9_300_000_000}, {"uploaded": 5}, {"downloaded": 9_300_000_000, "state": "stoppedUP", "size": 0},
                   {"progress": 1, "completed": 9_300_000_000, "downloaded": 9_300_000_000, "state": "stoppedUP"}):
            self.add(at="movies", **kw)
            why, used = self.ask()
            self.assertTrue(why, kw)
            self.assertIsNone(used, kw)

    def test_a_number_that_is_missing_or_odd_stays(self):
        for k in ("completed", "downloaded", "uploaded", "progress"):
            for v in (None, "0", False, 1, -1):
                self.add(**{k: v})
                why, used = self.ask()
                self.assertTrue(why and used is None, (k, v))
            t = self.add()
            del t[k]
            self.assertIsNone(self.ask()[1], k)

    def test_a_state_that_says_something_else_stays(self):
        for s in ("checkingDL", "checkingResumeData", "moving", "error", "missingFiles", "allocating", "unknown", "stoppedDL", None):
            self.add(state=s)
            self.stays()

    def test_anything_on_the_disk_keeps_it(self):
        for rel in ("incomplete/Film.mkv", "incomplete/Film.mkv.!qB", "movies/Film.mkv", "movies/Film.mkv.!qB",
                    "incomplete/Film.mkv.part", "movies/Film.mkv.part"):        # .part: another client's unfinished file (1.3.0)
            self.add()
            p = self.file(rel)
            self.assertIsNone(self.ask()[1], rel)
            os.unlink(p)
            os.symlink("/nowhere/at/all", p)                                 # a broken symlink is something
            self.assertIsNone(self.ask()[1], rel)
            os.unlink(p)
            self.assertEqual(self.ask()[1], "empty")

    def test_a_folder_that_is_not_here_keeps_it(self):
        self.add()
        os.rmdir(os.path.join(self.t, "incomplete"))
        self.stays()
        os.mkdir(os.path.join(self.t, "incomplete"))
        os.chmod(os.path.join(self.t, "incomplete"), 0)
        self.addCleanup(os.chmod, os.path.join(self.t, "incomplete"), 0o755)
        if not os.access(os.path.join(self.t, "incomplete"), os.R_OK):       # root reads everything
            self.assertIsNone(self.ask()[1])

    def test_preferences_that_do_not_say_keep_it(self):
        self.add()
        for p in ({}, {"temp_path_enabled": True}, {"temp_path_enabled": "yes", "temp_path": "/data/incomplete"}, None):
            self.prefs = p
            self.stays()
        self.prefs = {"temp_path_enabled": True, "temp_path": "/elsewhere"}           # not in the path_map
        self.stays()

    def test_every_other_check_wins(self):
        self.add()
        self.add("e2")                                                       # the same path
        self.stays("cross-seeded")
        self.torrents["e2"].update(name="Film.mkv", content_path="/data/incomplete/Film.mkv/inside.mkv")
        self.stays("cross-seeded")
        self.torrents["e2"] = Q.torrent("e2", name="B", save_path="/other", content_path="/other/B")
        self.stays("outside the path_map")
        del self.torrents["e2"]
        for kw, words in (({"private": True}, "private torrent"), ({"also_in": ["deluge"]}, "also in")):
            self.add(**kw)
            self.stays(words)
        self.add()
        s = self.snap()
        for ctx, words in (({"private_indexers": {"I": "private"}, "queue_owners": {}}, "private indexer"),
                           ({"queue_owners": {}}, "Prowlarr not readable"),
                           ({"private_indexers": {}, "queue_owners": None}, "")):
            why = T.torrent_keep_reason("I", s["torrents"]["e1"], s, ctx, dict, clean={"limit": 0})
            self.assertTrue(why)
            self.assertIn(words, why)
        for at in ("incomplete", "movies"):                                  # where it is now, and its save folder
            self.stays("library", snap=self.snap(library_roots=lambda at=at: (set(), {os.path.join(self.t, at)})))
            self.stays("library", snap=self.snap(library_roots=lambda at=at: ({"/data/" + at}, set())))
        self.stays("couldn't be read", snap=self.snap(library_roots=lambda: None))
        self.torrents["e1"]["content_path"] = ""                             # its name alone says too little
        self.stays()
        self.add()
        os.symlink(os.path.join(self.t, "incomplete", "Film.mkv"), os.path.join(self.t, "movies", "link.mkv"))
        self.assertIsNone(self.ask()[1])                                     # somebody points at where it would be

    def test_a_usenet_folder_wins(self):
        os.makedirs(os.path.join(self.t, "usenet", "complete"))
        self.add(save_path="/data/usenet/complete", content_path="/data/usenet/complete/Film.mkv", download_path="")
        self.stays("Usenet folder")

    def test_only_qbittorrent(self):
        for kind in ("transmission", "deluge", "rtorrent"):
            self.add(client_kind=kind)
            s = self.snap()
            s["path_maps"][kind] = s["path_maps"]["qbit"]
            self.assertIsNone(self.ask(snap=s)[1], kind)


class ProvenByData(NeverGotAByte):
    """1.3.0 (the owner's yes of 2026-12-29): no finished torrent is left there, and an unfinished one with data proves that
    the folder is the right one. Every test of the class above holds with that proof as well"""

    def proof(self, **kw):
        self.file("incomplete/Half/half.mkv.!qB", "0123456789")
        self.torrents["ok"] = dict(Q.torrent("ok", private=False, progress=0.5, size=20, completed=10, downloaded=10, state="stalledDL",
                                             name="Half", save_path="/data/movies", download_path="/data/incomplete",
                                             content_path="/data/incomplete/Half"), **kw)

    def test_a_folder_that_is_not_here_keeps_it(self):
        self.add()
        shutil.rmtree(os.path.join(self.t, "incomplete"))
        self.stays()

    def test_stalled_at_zero_with_no_file_goes(self):
        self.add()
        self.assertEqual(self.ask(), ("", "empty"))
        self.prefs = {"temp_path_enabled": False, "temp_path": "/data/incomplete"}
        self.add(at="movies", download_path="")                              # its save folder has no proof here
        self.stays()

    def test_a_finished_torrent_proves_only_its_own_folder(self):
        """here: what proves nothing"""
        self.add()
        self.assertEqual(self.ask(), ("", "empty"))
        for kw in ({"completed": 11}, {"completed": 0}, {"completed": None}, {"completed": "10"}, {"client_kind": "deluge"},
                   {"content_path": "/data/other/Half"}, {"content_path": "/data/incomplete/Gone"}, {"content_path": "/data/incomplete"},
                   *({"state": x} for x in ("checkingDL", "checkingResumeData", "moving", "error", "missingFiles", "metaDL", None))):
            self.proof(**kw)
            s = self.snap()
            s["path_maps"]["deluge"] = s["path_maps"]["qbit"]
            self.assertIsNone(self.ask(snap=s)[1], kw)
        self.proof()                                                         # the unfinished folder has an entry of its own
        s = self.snap()
        s["path_maps"]["qbit"]["/data/incomplete"] = os.path.join(self.t, "incomplete")
        self.stays(snap=s)
        del self.torrents["ok"]
        self.stays()

    def test_each_proof_alone(self):
        self.add()
        del self.torrents["ok"]
        self.stays()                                                         # nothing else there
        self.proof()
        self.assertEqual(self.ask(), ("", "empty"))                          # an unfinished one with data
        del self.torrents["ok"]
        NeverGotAByte.proof(self)
        self.assertEqual(self.ask(), ("", "empty"))                          # a finished one
        self.torrents["ok"]["save_path"] = "/data/other"
        self.torrents["ok"]["content_path"] = "/data/other/Done"
        self.stays()                                                         # a finished one of another folder

    def test_a_file_beside_the_folder_with_its_ending(self):
        self.add()
        self.file("incomplete/Half.mkv.!qB", "0123456789")
        self.proof(name="Half.mkv", content_path="/data/incomplete/Half.mkv")
        self.assertEqual(self.ask(), ("", "empty"))

    def test_data_that_is_missing_says_no(self):
        """with a proof beside it: in the folder for unfinished files, and in the save folder"""
        self.add()
        for at, size in (("incomplete", 5), ("movies", 5), ("movies", None)):
            self.torrents["m"] = Q.torrent("m", private=False, progress=0.5, completed=size, downloaded=5, state="stalledDL",
                                           name="Missing", save_path="/data/movies", content_path=f"/data/{at}/Missing")
            self.assertIsNone(self.ask()[1], (at, size))
        del self.torrents["m"]
        self.assertEqual(self.ask(), ("", "empty"))

    def test_an_empty_shell_on_the_disk_proves_nothing(self):
        """the size alone is there: a file somebody made room for"""
        self.add()
        with open(os.path.join(self.t, "incomplete/Half/half.mkv.!qB"), "wb") as fh:
            fh.truncate(1 << 20)
        real = os.lstat

        def lstat(p, *a, **k):
            s = real(p, *a, **k)
            if not str(p).endswith("half.mkv.!qB"):
                return s
            return types.SimpleNamespace(**{k: getattr(s, k) for k in dir(s) if k.startswith("st_")} | {"st_blocks": 0})
        with mock.patch.object(os, "lstat", lstat):
            self.assertIsNone(self.ask()[1])

    def test_two_file_systems(self):
        self.add()
        real, movies = os.stat, os.path.join(self.t, "movies")

        def stat(p, *a, **k):
            s = real(p, *a, **k)
            if os.path.normpath(str(p)) != movies:
                return s
            return types.SimpleNamespace(**{k: getattr(s, k) for k in dir(s) if k.startswith("st_")} | {"st_dev": s.st_dev + 1})
        with mock.patch.object(os, "stat", stat):
            self.assertIsNone(self.ask()[1])
        self.assertEqual(self.ask(), ("", "empty"))


class UnfinishedFolder(Folders):
    """D, the owner's yes of 2026-12-27: only with a limit set, and below it"""

    def part(self, pct=20.0, h="e1", **kw):
        self.file("incomplete/Film.mkv.!qB")
        return self.add(h, progress=pct / 100, completed=5, downloaded=5, **kw)

    def test_off_below_at_and_above_the_limit(self):
        for pct, limit, goes in ((20, 0, False), (99, 0, False), (49.9, 50, True), (50, 50, False), (50.1, 50, False),
                                 (99, 50, False), (0.1, 50, True)):
            self.part(pct)
            why, used = self.ask(limit=limit)
            self.assertEqual((why == "", used), (goes, "unfinished" if goes else None), (pct, limit))
            if not goes:
                self.assertIn("isn't in a known torrent download folder", why)

    def test_progress_that_is_not_known_stays(self):
        for v in (None, "0.2", True, float("nan")):
            self.part()["progress"] = v
            self.assertEqual(self.ask(limit=50), ("its progress is unknown", None), v)
        del self.torrents["e1"]["progress"]
        self.assertEqual(self.ask(limit=50), ("its progress is unknown", None))

    def test_unknown_progress_stays_in_its_own_folder_too(self):
        """before 1.2.6 it could go there, and its seed target wasn't asked"""
        self.file("movies/Film.mkv")
        for v in (None, "1", True):
            self.add(at="movies", completed=5, downloaded=5)["progress"] = v
            s = self.snap()
            for clean in (None, {"limit": 0}, {"limit": 50}):
                why = T.torrent_keep_reason("I", self.torrents["e1"], s, {"private_indexers": {}, "queue_owners": {}}, dict, clean=clean)
                self.assertEqual(why, "its progress is unknown", (v, clean))

    def test_a_folder_that_is_off_unread_unmapped_or_usenet_stays(self):
        self.part(download_path="")
        for p in ({"temp_path_enabled": False, "temp_path": "/data/incomplete"}, {}, None,
                  {"temp_path_enabled": True, "temp_path": "/elsewhere"}, {"temp_path_enabled": True, "temp_path": "/data/movies"}):
            self.prefs = p
            self.assertIsNone(self.ask(limit=50)[1], p)
        self.prefs = {"temp_path_enabled": True, "temp_path": "/data/incomplete"}
        self.assertEqual(self.ask(limit=50)[1], "unfinished")
        os.makedirs(os.path.join(self.t, "incomplete", "usenet"))            # it holds one
        self.assertIsNone(self.ask(limit=50)[1])

    def test_it_lies_in_a_usenet_folder(self):
        self.prefs["temp_path"] = "/data/usenet/incomplete"
        self.file("usenet/incomplete/Film.mkv.!qB")
        self.add(progress=0.2, completed=5, downloaded=5, download_path="/data/usenet/incomplete",
                 content_path="/data/usenet/incomplete/Film.mkv")
        why, used = self.ask(limit=50)
        self.assertIn("Usenet folder", why)
        self.assertIsNone(used)

    def test_without_a_limit_everything_unfinished_in_that_folder_stays(self):
        """live, 2026-12-27: a season's folder at 99.97 % went with no limit set; so did a single file with no .!qB"""
        self.file("incomplete/Season/S01E01.mkv")
        for name, pct in (("Season", 0.9997), ("Plain.mkv", 0.2)):
            if name == "Plain.mkv":
                self.file("incomplete/Plain.mkv")
            self.add(name=name, completed=5, downloaded=5)["progress"] = pct
            self.assertEqual(self.ask(), (T.UNFINISHED_WORDS, None))
            self.assertEqual(self.ask(limit=pct * 100), (T.UNFINISHED_WORDS, None))
            self.assertEqual(T.removal_shared_reason(self.torrents["e1"], self.snap()), "")       # Remove… is as before
            self.assertEqual(self.ask_plain(limit=99.99), ("", "unfinished"))
            self.stays_in_library()
            del self.torrents["e1"]["download_path"]
            self.prefs, was = {}, self.prefs                                 # which folder it is can't be told
            self.assertEqual(self.ask(), (T.UNFINISHED_WORDS, None))
            self.prefs = was

    def stays_in_library(self):
        s = self.snap(library_roots=lambda: (set(), {os.path.join(self.t, "movies")}))
        self.assertIn("library", T.queue_clean_shared_reason(self.torrents["e1"], s, 99.99, {}))

    def ask_plain(self, limit):
        s, used = self.snap(), {}
        return T.queue_clean_shared_reason(self.torrents["e1"], s, limit, used), used.get("exception")

    def test_one_in_its_own_save_folder_goes_as_before(self):
        self.file("movies/Season/S01E01.mkv")
        self.add(name="Season", at="movies", completed=5, downloaded=5)["progress"] = 0.4
        self.assertEqual(self.ask(), ("", None))

    def test_a_shared_file_stays(self):
        self.part()
        os.link(os.path.join(self.t, "incomplete", "Film.mkv.!qB"), os.path.join(self.t, "incomplete", "other"))
        why, used = self.ask(limit=50)
        self.assertIn("cross-seeded: hardlinked", why)
        self.assertIsNone(used)

    def test_the_category_move_and_the_buttons_never_see_it(self):
        self.part()
        s = self.snap()
        T.queue_clean_shared_reason(s["torrents"]["e1"], s, 50, {})
        self.assertNotIn(os.path.join(self.t, "incomplete"), T._xseed_state(s)["roots"])
        self.assertIn("aren't readable here", T.shared_payload_reason(s["torrents"]["e1"], s))


class Goes(Base):
    """C and D through queue cleaning's rows and its removal"""
    EMPTY = {"private": False, "progress": 0, "completed": 0, "downloaded": 0, "uploaded": 0}

    def reason(self, used):
        def why(t, snap, limit=0, clean=None):
            clean["exception"] = used
            return ""
        return mock.patch.object(T, "queue_clean_shared_reason", why)

    def test_the_limit_holds_in_every_stuck_category(self):
        on = {"categories": dict(T.QUEUE_CLEAN_DEFAULTS["categories"], low_availability=True), "low_availability_hours": 0}
        self.radarr.queue = [F.qrec(1, "M.1.1080p.x264-G", downloadId="H1", downloadClient="c", movie=HAS_FILE, sizeleft=5e9)]
        kw = {"private": False, "state": "downloading", "availability": 0.4, "progress": 0.99}
        with NONE_SHARED:
            r, _ = self.row(cfg=dict(on, never_above_percent=50), **kw)
            self.assertEqual((r["category"], r["act"], r["keep_in_client"]),
                             ("low_availability", False, "99% done, at or over your 50% limit"))
            r, _ = self.row(cfg=on, **kw)                    # no limit: as it was
            self.assertEqual((r["category"], r["act"], r.get("keep_in_client")), ("low_availability", True, None))

    def test_its_removal_is_todays_and_no_search_before_it_airs(self):
        with self.reason("empty"):
            r, _ = self.row(**self.EMPTY)
        self.assertEqual((r["act"], r["exception"]), (True, "empty"))
        self.assertEqual(T.queue_delete_path(dict(r), T.queue_clean_settings(self.model), {"c": True}),
                         "/queue/1?removeFromClient=true&blocklist=true&skipRedownload=false&changeCategory=false")
        now = time.time()
        air = lambda d: {"episode": {"airDateUtc": T.utc_from_ts(now + d * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")}}  # noqa: E731
        self.assertTrue(T.none_aired([air(1), air(5)], now))
        for rs in ([air(-1), air(5)], [air(5), {"episode": {}}], [{}], []):
            self.assertFalse(T.none_aired(rs, now), rs)

    def test_it_is_asked_again_right_before(self):
        cfg = T.queue_clean_settings(self.model)
        ctx = {"private_indexers": {}, "queue_owners": {}}
        clients = {"radarr": (self.radarr, "radarr", "6.4.4")}
        with self.reason("empty"):
            r, _ = self.row(**self.EMPTY)
        with mock.patch.object(T, "qbit_client", lambda *a, **k: (self.qb(**self.EMPTY), "")):
            with self.reason("empty"):
                self.assertEqual(T.queue_still_goes(self.model, clients, r, cfg, ctx), "")
            with self.reason("unfinished"):                  # bytes came in between
                self.assertIn("changed right before", T.queue_still_goes(self.model, clients, r, cfg, ctx))
            self.assertTrue(T.queue_still_goes(self.model, clients, r, cfg, ctx))
        with mock.patch.object(T, "qbit_snapshot", side_effect=OSError("gone")):
            self.assertIn("failed", T.queue_still_goes(self.model, clients, r, cfg, ctx))


class AskedAgain(WholeRun):
    def test_what_arrived_in_between_is_not_removed(self):
        first = [True]

        def why(t, snap, limit=0, clean=None):
            clean["exception"] = "empty"
            return "" if first[0] else "its files aren't readable here"

        def still(*a):
            return "its files aren't readable here"
        owners = mock.patch.object(T, "queue_owners_ctx", lambda *a, **k: {"queue_owners": {}, "queue_why": []})
        owners.start()
        self.addCleanup(owners.stop)
        with mock.patch.object(T, "queue_clean_shared_reason", why), mock.patch.object(T, "queue_still_goes", still), \
                mock.patch.object(self.radarr, "delete", side_effect=AssertionError("removed")):
            self.runs(4, qb=self.qb(private=False, progress=0))
        r = self.report()["rows"][0]
        self.assertEqual((r["act"], r["keep_in_client"], r.get("removed")), (False, "its files aren't readable here", None))
        self.assertIn("changed right before the removal", r["held"])
        with mock.patch.object(T, "queue_clean_shared_reason", why), mock.patch.object(T, "queue_still_goes", lambda *a: ""):
            self.go(qb=self.qb(private=False, progress=0))
        self.assertTrue(self.report()["rows"][0]["removed"])

    def test_after_five_minutes_of_checks_the_rest_wait_for_the_next_run(self):
        clock, asked = [0.0], []

        def still(model, clients, r, cfg, ctx):
            asked.append(r["downloadId"])
            clock[0] += 130
            return ""

        def why(t, snap, limit=0, clean=None):
            clean["exception"] = "empty"
            return ""
        self.radarr.queue = [self.stalled(i) for i in range(1, 6)]
        qb = Q.FakeQb([Q.torrent(f"h{i}", state="stalledDL", private=False, progress=0) for i in range(1, 6)] + [Q.torrent("h99")])
        with mock.patch.object(T, "queue_owners_ctx", lambda *a, **k: {"queue_owners": {}, "queue_why": []}), \
                mock.patch.object(T, "queue_clean_shared_reason", why), mock.patch.object(T, "queue_still_goes", still), \
                mock.patch.object(T.time, "monotonic", lambda: clock[0]):
            out = self.runs(2, qb=qb)
            rep = self.report()
            self.assertEqual(asked, ["H1", "H2", "H3"])                      # 130, 260, 390 s
            self.assertEqual([r.get("removed") for r in rep["rows"]], [True] * 3 + [None] * 2)
            self.assertEqual({(r["act"], r["held"]) for r in rep["rows"][3:]}, {(False, T.QUEUE_LATER_WORDS)})
            self.assertEqual(rep["later"], 2)
            self.assertIn("2 not removed in this run", out)
            self.assertIn("2 removals left for the next run", S.render_queue(rep, None, "cmd"))
            self.radarr.queue = self.radarr.queue[-2:]
            self.go(qb=qb)                                                   # a new run, a new five minutes
        self.assertEqual(asked[3:], ["H4", "H5"])
        self.assertEqual(self.report()["later"], 0)

    def test_after_five_minutes_the_pages_own_removal_says_what_to_press(self):
        """no run comes that removes the rest: Check now flags them again, and the button is back"""
        clock = [0.0]

        def still(*a):
            clock[0] += 400
            return ""

        def why(t, snap, limit=0, clean=None):
            clean["exception"] = "empty"
            return ""
        self.radarr.queue = [self.stalled(i) for i in (1, 2)]
        qb = Q.FakeQb([Q.torrent(f"h{i}", state="stalledDL", private=False, progress=0) for i in (1, 2)] + [Q.torrent("h99")])
        with mock.patch.object(T, "queue_owners_ctx", lambda *a, **k: {"queue_owners": {}, "queue_why": []}), \
                mock.patch.object(T, "queue_clean_shared_reason", why), mock.patch.object(T, "queue_still_goes", still), \
                mock.patch.object(T.time, "monotonic", lambda: clock[0]):
            self.runs(3, qb=qb, apply=False)
            rows = self.report()["rows"]
            self.assertEqual([r["act"] for r in rows], [True, True])
            ids = [f"{T.queue_row_id(r)}|{T.queue_does(r['path'])}" for r in rows]
            out = str(self.go(qb=qb, only_ids=",".join(ids), max=2, understood=True))
            rep = self.report()
            self.assertEqual([r.get("removed") for r in rep["rows"]], [True, None])
            self.assertEqual(rep["later"], 1)
            html = S.render_queue(rep, "report only", "cmd", bulk_off=None)
            for said in (out, rep["rows"][1]["held"], html):
                self.assertNotIn("next run: checking", said)
                self.assertNotIn("left for the next run", said)
                self.assertIn("Press Check now, then remove the rest", said)
            self.assertIn("Press Check now, then remove the rest", f"held: {rep['rows'][1]['held']}"[:80])   # what the page shows
            self.assertNotIn("id=remove-flagged", html)
            self.radarr.queue = self.radarr.queue[-1:]
            self.go(qb=qb, apply=False, look=True)                          # Check now
            rep = self.report()
            self.assertEqual(([r["act"] for r in rep["rows"]], rep["later"]), ([True], 0))
            self.assertIn("id=remove-flagged", S.render_queue(rep, "report only", "cmd", bulk_off=None))


class FinishedSince(Base):
    """A"""

    def setUp(self):
        super().setUp()
        self.journal("H1")
        self.done = Q.torrent("h1", progress=1.0, state="stalledUP", added_on=self.t - 9 * 86400)

    def journal(self, h, category="stalled", path="removeFromClient=false", at=None):
        d = T.state_path(self.model, "journals")
        os.makedirs(d, exist_ok=True)
        when = T.datetime.datetime.fromtimestamp(at or self.t - 86400).isoformat(timespec="seconds")
        with open(os.path.join(d, "queue-clean-20261220-010101.jsonl"), "a") as fh:
            fh.write(json.dumps({"at": when, "instance": "radarr", "method": "DELETE", "phase": "ok",
                                 "path": f"/queue/1?{path}&blocklist=false", "old": {
                                     "downloadId": h, "category": category, "title": "M", "keep_in_client": "x"}}) + "\n")

    def kinds(self, seen=(), clients=None, **kw):
        snap = {"torrents": {"h1": dict(self.done, **kw)}, "path_maps": {}}
        got = T.left_finished(self.model, snap, seen, {"radarr": (self.radarr, "radarr", "6")} if clients is None else clients)
        return {h: k for h, (_t, _w, k) in got.items()}

    def test_it_finished_after_it_was_taken_off(self):
        self.assertEqual(self.kinds(), {"h1": "finished"})
        self.assertEqual(self.kinds(progress=0.9), {})                   # still trying: the other list has it
        self.assertEqual(self.kinds(seen={"h1"}), {})                    # back in a queue
        self.assertEqual(self.kinds(added_on=self.t), {})                # added again later

    def test_imported_since_is_none_and_not_read_says_so(self):
        self.radarr.history = [{"id": 1, "downloadId": "H1", "eventType": "downloadFolderImported", "movieId": 1, "date": "2026-12-20T00:00:00Z"}]
        self.assertEqual(self.kinds(), {})
        self.assertEqual(self.kinds(clients={}), {"h1": "unread"})
        with mock.patch.object(self.radarr, "get", side_effect=OSError("down")):
            self.assertEqual(self.kinds(), {"h1": "unread"})

    def by_hand(self, app, grabbed, imports):
        """left_finished, where the app's history has these grabs of the download, and these imports with no id of it"""
        key, asked = "movieId" if app == "radarr" else "episodeId", []

        class Cli:
            def get(self, path):
                asked.append(path)
                if "/history/since" in path:
                    return [{"id": i, "eventType": "downloadFolderImported", key: x, "data": {"droppedPath": p},
                             "date": T.utc_from_ts(at).strftime("%Y-%m-%dT%H:%M:%SZ")} for i, (x, p, at) in enumerate(imports)]
                return {"records": [{"id": 90 + i, "eventType": "grabbed", key: x} for i, x in enumerate(grabbed)]}
        d = "/data/complete/tv"
        got = self.kinds(clients={"radarr": (Cli(), app, "6")}, name="Quiet Pines Season 1 S01 (1080p GRP)", save_path=d,
                         content_path=d + "/Quiet Pines Season 1 S01 (1080p GRP)")
        self.assertEqual(len(asked), 2)
        return got

    def test_a_manual_import_with_no_download_id_ends_it(self):
        """as his Sonarr and Radarr wrote three of them on 2026-12-27: no id, droppedPath under the torrent's folder"""
        now, gone = self.t - 3600, {"h1": "finished"}
        folder = "/media/torrents/complete/tv/Quiet Pines Season 1 S01 (1080p GRP)/"
        self.assertEqual(self.by_hand("sonarr", (1, 2, 3), [(1, folder + "Quiet Pines - S01E01.mkv", now)]), {})
        self.assertEqual(self.by_hand("radarr", (7,), [(7, "/elsewhere/other.mkv", now)]), {})       # its movie came since
        self.assertEqual(self.by_hand("sonarr", (1, 2), [(1, "/x/a.mkv", now), (2, "/x/b.mkv", now)]), {})
        self.assertEqual(self.by_hand("sonarr", (1, 2), [(1, "/x/a.mkv", now)]), gone)               # not all of it
        self.assertEqual(self.by_hand("sonarr", (1,), [(1, folder + "a.mkv", self.t - 5 * 86400)]), gone)     # before
        self.assertEqual(self.by_hand("radarr", (), [(8, "/x/a.mkv", now)]), gone)
        self.assertEqual(self.by_hand("radarr", (7,), []), gone)

    def test_a_single_file_by_its_own_name(self):
        t = dict(self.done, name="Rain.2024.mkv", content_path="/data/complete/movies/Rain.2024.mkv")
        was = {"at": T.datetime.datetime.fromtimestamp(self.t - 86400).isoformat(timespec="seconds")}
        r = {"date": T.utc_from_ts(self.t).strftime("%Y-%m-%dT%H:%M:%SZ"), "movieId": 5}
        for p, yes in (("/m/movies/Rain.2024.mkv", True), ("/m/movies/Rain.mkv", False), ("", False)):
            self.assertIs(T.imported_by_hand(t, was, "radarr", [], [dict(r, data={"droppedPath": p})]), yes, p)

    def test_what_seeds_on_purpose_is_none(self):
        shutil.rmtree(T.state_path(self.model, "journals"))
        self.assertEqual(self.kinds(), {})                               # nobody's record
        for cat, path in (("not_upgrade", "removeFromClient=false"), ("stalled", "removeFromClient=true")):
            self.journal("H1", cat, path)
            self.assertEqual(self.kinds(), {}, cat)
            shutil.rmtree(T.state_path(self.model, "journals"))

    def test_the_page_and_to_fix(self):
        off = {"at": "2026-12-26T10:00:00", "by": "queue-clean", "left": True, "why": "", "category": "stalled", "instance": "radarr"}
        row = {"name": "Quiet.Pines", "category": "movies", "state": "stalledUP", "progress": 1, "took_off": off}
        done = dict(row, left_kind="finished", library="radarr", folder="/data/complete/movies/Quiet.Pines")
        fake = dict(row, name="Old.Fake", took_off=dict(off, category="malware"))
        late = dict(row, name="Slow.Hills", progress=0.2, state="stalledDL")
        self.assertEqual([S.qb_only_group(x) for x in (done, dict(done, left_kind="unread"), dict(done, left_kind="nofile"), fake, late,
                                                       dict(row, took_off=None))], ["done", "unread", "fake", "fake", "left", ""])
        h = S.render_queue({"at": "2026-12-27T10:00:00", "rows": [], "normal": [], "delayed": [], "grab_loops": [],
                            "qb_only": [late, fake, done]}, None, "cmd")
        part = h.split("id='q-qb_only'", 1)[1]
        self.assertLess(part.index("never imported"), part.index("Fakes:"))
        self.assertLess(part.index("Fakes:"), part.index("unfinished"))
        self.assertIn("Manual Import", part)

    def test_check_now_keeps_what_a_library_said(self):
        old = {"name": "Quiet.Pines", "left_kind": "finished", "library": "radarr"}
        new = dict(old, left_kind="unread")
        prev = {"at": "x", "qb_only": [old]}
        rep = lambda: {"qb_only": [new], "queued_libs": [], "not_upgrade_held": {}, "safety_stop": []}  # noqa: E731
        self.assertEqual(T.queue_look_keep(prev, rep(), {"radarr"}, [])["qb_only"], [old])
        self.assertEqual(T.queue_look_keep(prev, rep(), {"sonarr"}, [])["qb_only"], [new])


class EarlyImport(unittest.TestCase):
    """E"""

    def rec(self, dropped, air="2026-12-30T01:00:00Z", at="2026-12-20T01:00:00Z", title="Quiet Pines"):
        return {"eventType": "downloadFolderImported", "date": at, "seriesId": 3, "episodeId": 7, "downloadId": "D1",
                "series": {"title": title}, "episode": {"airDateUtc": air, "seasonNumber": 6, "episodeNumber": 6},
                "data": {"droppedPath": dropped}}

    def test_only_an_unrelated_name(self):
        rel = "Quiet.Pines.S06E06.1080p.WEB.h264-GRP"
        got = T.early_import(self.rec("/data/tv/readme/readme.mkv"), rel)
        self.assertEqual((got["file"], got["days"], got["season"], got["episode"]), ("readme.mkv", 10.0, 6, 6))
        for f in ("Quiet.Pines.S06E06.mkv", "s06e06.mkv", "6x06.mkv", "e06.mkv", "606.mkv", "quiet pines.mkv", "x-GRP.mkv", ""):
            self.assertIsNone(T.early_import(self.rec("/data/tv/" + f), rel), f)
        for r in (self.rec("readme.mkv", air=None), self.rec("readme.mkv", at="2026-12-28T02:00:00Z"),
                  self.rec("readme.mkv", at="2027-01-05T00:00:00Z"), dict(self.rec("readme.mkv"), episode=None),
                  dict(self.rec("readme.mkv"), data=None)):
            self.assertIsNone(T.early_import(r, rel))
        self.assertIsNone(T.early_import(self.rec("readme.mkv"), ""))        # its grab isn't known

    REL = "Quiet.Pines.S06E06.The.Long.Night.1080p.AMZN.WEB-DL.DDP5.1.H.264-GRP"

    def fit(self, name, rel, series, **ep):
        return T.name_fits(name + ".mkv", rel, {"title": series}, [ep])

    def test_a_number_or_a_common_word_is_no_sign(self):
        """1.2.10: "1080", "264" and "web" are in nearly every release name, so these gave no row"""
        for f in ("readme", "readme1", "readme 6", "read me 2", "sample", "sample 2", "web", "web-dl", "1080p", "h264",
                  "WEB.h264.1080p", "AMZN.WEB-DL.DDP5.1.H.264", "x265.10bit", "video1", "movie 3", "new 2026 movie",
                  "Other.Film.2024.1080p.WEB.h264", "install codec 1", "00001", "12", "password 123", "setup2", "download"):
            got = T.early_import(self.rec("C:\\downloads\\x\\" + f + ".mkv"), self.REL)
            self.assertEqual((got or {}).get("file"), f + ".mkv", f)
            self.assertIsNone(T.early_import(self.rec(f + ".mkv"), ""), f)          # its grab isn't known

    def test_good_early_files_give_no_row(self):
        air = "2026-12-31T04:30:00Z"
        cases = [
            (self.REL, "Quiet Pines", {"seasonNumber": 6, "episodeNumber": 6}, (
                "Quiet.Pines.S06E06.1080p.WEB.h264-GRP", "s06e06", "6x06", "e06", "Episode 6", "606", "0606", "06", "6", "quiet pines",
                "quietpines606.1080p", "grp-quietpines.s06e06", "x-GRP", "The Long Night", "long.night.2160p.x265", "S06.Part.6.1080p",
                "Quiet.Pines.606.720p.HDTV.x264", "qp.s06e05e06")),
            ("Late.Desk.2026.12.30.Some.Guest.1080p.WEB.h264-GRP", "Late Desk", {
                "seasonNumber": 12, "episodeNumber": 70, "airDate": "2026-12-30", "airDateUtc": air}, (
                "late.desk.2026.12.30", "2026-12-30", "20261230", "261230", "1230", "Some.Guest.1080p")),
            ("[Subs] Blade Garden - 1071 (1080p) [ABCD1234]", "Blade Garden", {
                "seasonNumber": 21, "episodeNumber": 180, "absoluteEpisodeNumber": 1071}, (
                "[Subs] Blade Garden - 1071 (1080p) [ABCD1234]", "1071", "[Subs] 1071 [1080p]", "bg_1071_1080p_hevc_10bit")),
            ("[Subs] Blade Garden S2 - 05 [1080p]", "Blade Garden", {
                "seasonNumber": 1, "episodeNumber": 17, "absoluteEpisodeNumber": 17, "sceneSeasonNumber": 2, "sceneEpisodeNumber": 5}, (
                "05", "205", "17v2", "Ep05")),
            ("Quiet.Pines.S00E12.Behind.the.Pines.1080p.WEB.h264-GRP", "Quiet Pines", {"seasonNumber": 0, "episodeNumber": 12}, (
                "Quiet.Pines.S00E12", "Behind the Pines", "special 12", "12.1080p")),
            ("1923.S02E03.1080p.WEB.h264-GRP", "1923", {"seasonNumber": 2, "episodeNumber": 3}, ("1923.1080p.web", "1923.203", "203")),
            ("ER.S20E02.1080p.WEB.h264-GRP", "ER", {"seasonNumber": 20, "episodeNumber": 2}, ("er.web.h264", "er.2002", "2002.1080p")),
            ("9-1-1.S09E04.1080p.WEB.h264-GRP", "9-1-1", {"seasonNumber": 9, "episodeNumber": 4}, ("911.904", "9-1-1.web")),
            ("Web.Therapy.S01E02.1080p.WEB.h264-GRP", "Web Therapy", {"seasonNumber": 1, "episodeNumber": 2}, ("web.therapy", "web")),
            ("The.Who.Knows.S01E02.1080p.WEB-GRP", "The Who Knows", {"seasonNumber": 1, "episodeNumber": 2}, ("who.knows.1080p",)),
            ("Elan.Vital.S01E02.1080p.WEB-GRP", "\u00c9lan Vital", {"seasonNumber": 1, "episodeNumber": 2}, ("elan.vital",)),
            ("Titan.S01E05.1080p.WEB-GRP", "\u9032\u6483", {"seasonNumber": 1, "episodeNumber": 5}, ("\u9032\u6483 05",))]
        for rel, title, ep, names in cases:
            for f in names:
                self.assertEqual(self.fit(f, rel, title, **ep), "fits", (title, f))
        for f in ("a8f3c9d2e1b04f7788aa12", "kJ3hf82KslQ0pZx91mNb"):         # scrambled: it says nothing, so no row
            self.assertNotEqual(self.fit(f, self.REL, "Quiet Pines", seasonNumber=6, episodeNumber=6), "unrelated", f)
            self.assertIsNone(T.early_import(self.rec(f + ".mkv"), self.REL), f)
        self.assertEqual(self.fit("kJ3hf82KslQ0pZx91mNb", self.REL, "Quiet Pines"), "coded")

    def test_the_episodes_own_title_fits(self):
        """the release often leaves it out, and a file inside is named by it alone"""
        rel = "Quiet.Pines.S06E06.1080p.WEB.h264-GRP"
        ep = {"seasonNumber": 6, "episodeNumber": 6, "title": "The Long Night"}
        for f in ("The Long Night", "the.long.night.1080p", "thelongnight", "long_night-x265", "night.1080p"):
            self.assertEqual(self.fit(f, rel, "Quiet Pines", **ep), "fits", f)
            self.assertEqual(self.fit(f, rel, "Quiet Pines", seasonNumber=6, episodeNumber=6), "unrelated", f)
        self.assertEqual(self.fit("the 1080p", rel, "Quiet Pines", **ep), "unrelated")
        self.assertEqual(self.fit("part 99", rel, "Quiet Pines", **dict(ep, title="99")), "fits")
        self.assertEqual(self.fit("web", rel, "Quiet Pines", **dict(ep, title="The Web")), "unrelated")       # a tag says nothing
        for t in (None, "", 7, "\u9032\u6483"):
            self.assertEqual(self.fit("readme", rel, "Quiet Pines", **dict(ep, title=t)), "unrelated", t)

    def test_an_error_here_never_switches_the_grab_loops_off(self):
        """without them a removal searches again, however often the title failed"""
        grab = dict(self.rec(""), eventType="grabbed", sourceTitle=self.REL, id=1)
        recs = [grab, dict(self.rec("/data/readme.mkv"), id=2)]
        for i in range(3):
            recs += [dict(grab, id=10 + i, downloadId=f"F{i}", episodeId=9),
                     {"id": 20 + i, "eventType": "downloadFailed", "downloadId": f"F{i}", "seriesId": 3, "episodeId": 9,
                      "date": "2026-12-20T02:00:00Z", "data": {"message": "x"}}]

        class Cli:
            def get(self, path):
                return [r for r in recs if f"eventType={r['eventType']}" in path]
        now, early = T.parse_utc("2026-12-21T00:00:00Z"), []
        good = T.grab_loops(Cli(), "sonarr", now_ts=now, early=early)
        self.assertEqual((len(good), len(early)), (1, 1))
        early, said = [], io.StringIO()
        with mock.patch.object(T, "early_import", side_effect=TypeError("Quiet Pines")), contextlib.redirect_stdout(said):
            self.assertEqual(T.grab_loops(Cli(), "sonarr", now_ts=now, early=early), good)
        self.assertEqual(early, [])
        self.assertIn("couldn't be judged (TypeError)", said.getvalue())
        self.assertNotIn("Quiet", said.getvalue())

    def test_a_number_counts_only_when_it_is_the_episodes(self):
        for n, want in (("6", "fits"), ("606", "fits"), ("7", "unrelated"), ("1080", "unrelated"), ("2026", "unrelated")):
            self.assertEqual(self.fit(n, self.REL, "Quiet Pines", seasonNumber=6, episodeNumber=6), want, n)
        self.assertEqual(self.fit("1071", self.REL, "Quiet Pines", seasonNumber=6, episodeNumber=6), "unrelated")
        self.assertEqual(self.fit("2026", "Quiet.Pines.2026.S06E06.1080p.WEB-GRP", "Quiet Pines", seasonNumber=6, episodeNumber=6),
                         "unrelated")                       # the release's year is in any file of that year
        self.assertEqual(self.fit("x", self.REL, "", seasonNumber=None, episodeNumber=None), "unrelated")     # nothing known

    def test_from_the_same_history_as_the_grab_loops(self):
        grab = dict(self.rec(""), eventType="grabbed", sourceTitle="Quiet.Pines.S06E06.1080p.WEB.h264-GRP", id=1)
        imp = dict(self.rec("/data/readme.mkv"), id=2)

        class Cli:
            recs = [grab, imp]

            def get(self, path):
                return [r for r in self.recs if f"eventType={r['eventType']}" in path] if "includeEpisode=true" in path else []
        now = T.parse_utc("2026-12-21T00:00:00Z")
        early = []
        T.grab_loops(Cli(), "sonarr", now_ts=now, early=early)
        self.assertEqual([x["file"] for x in early], ["readme.mkv"])
        Cli.recs = [grab, imp, dict(imp, id=3, date="2026-12-20T05:00:00Z", data={"droppedPath": "/data/Quiet.Pines.S06E06.mkv"})]
        early = []
        T.grab_loops(Cli(), "sonarr", now_ts=now, early=early)
        self.assertEqual(early, [])                                          # replaced since
        for at, left in (("2026-12-20T09:00:00Z", 0), ("2026-12-20T01:00:00Z", 1)):     # at the import: the older file's
            Cli.recs = [grab, imp, {"id": 4, "eventType": "episodeFileDeleted", "episodeId": 7, "date": at}]
            Cli.get = lambda self, path: [r for r in self.recs if f"eventType={r['eventType']}" in path]
            early = []
            T.grab_loops(Cli(), "sonarr", now_ts=now, early=early)
            self.assertEqual(len(early), left)


class ToFix(C.ServiceBase):
    OFF = {"at": "2026-12-26T10:00:00", "by": "queue-clean", "left": True, "why": "", "category": "stalled", "instance": "radarr"}

    def rows(self, **rep):
        svc = self.service(jobs={})
        with open(os.path.join(svc.state_dir, "queue-clean.json"), "w") as fh:
            json.dump(dict({"at": "2026-12-27T10:00:00", "rows": []}, **rep), fh)
        return [i for i in svc.fix_items() if i["area"] == "queue"]

    def test_one_row_for_all_that_finished(self):
        x = {"name": "Quiet.Pines", "progress": 1, "took_off": self.OFF, "left_kind": "finished", "library": "radarr"}
        got = self.rows(qb_only=[x, dict(x, name="Slow.Hills"), dict(x, name="A.Fake", left_kind="nofile"),
                                 dict(x, name="Not.Read", left_kind="unread"), {"name": "Lost"}])
        self.assertEqual([(i["what"], i["detail"]) for i in got],
                         [("2 downloads finished in the download client but were never imported", "Quiet.Pines, Slow.Hills")])
        self.assertEqual(got[0]["link"], "/queue#q-qb_only")
        for bad in (None, {}, "x", [None, 3]):
            self.assertEqual(self.rows(qb_only=bad, early_imports=bad), [])

    def test_one_row_for_each_early_import(self):
        got = self.rows(early_imports=[{"title": "Quiet Pines", "seriesId": 3, "episodeId": 7, "season": 6, "episode": 6,
                                        "file": "readme.mkv", "release": "Quiet.Pines.S06E06-GRP", "days": 9.6,
                                        "instance": "sonarr"}])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["what"], "Quiet Pines S06E06")
        self.assertIn("before it airs, from a file called readme.mkv", got[0]["detail"])
        self.assertIn("Play it before you trust it", got[0]["fix"])
        self.assertIn("/title?", got[0]["link"])


if __name__ == "__main__":
    unittest.main()
