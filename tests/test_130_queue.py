"""1.3.0, lane queue: true reasons for a torrent that stays, clean names, no false regrets, torrents given up on after
give_up_days, and the ones queue cleaning left behind. Offline, on the adversarial
tests' fake Radarr and Sonarr. Run: python3 -m unittest tests.test_130_queue"""
import datetime, io, json, os, re, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_features as F  # noqa: E402
import test_left_behind as LB  # noqa: E402
import test_qbit_queue as Q  # noqa: E402
import test_queue_slow_rules as SR  # noqa: E402

REP = {"at": "2026-12-27T10:00:00", "rows": [], "normal": [], "delayed": [], "grab_loops": []}


class TrueReasons(LB.Folders):
    """Q1: "its files aren't readable here" was said of a torrent that has no file yet"""

    def why(self, **kw):
        s = self.snap()
        t = dict(s["torrents"]["e1"], **kw)
        s["torrents"]["e1"] = t
        return T.queue_clean_shared_reason(t, s, 0, {})

    def add_empty(self):
        self.torrents["e1"] = Q.torrent("e1", private=False, progress=0, completed=0, downloaded=0, uploaded=0, state="stalledDL",
                                        name="Quiet.Film", save_path="/data/movies", download_path="/data/incomplete",
                                        content_path="/data/incomplete/Quiet.Film")

    def test_nothing_downloaded_and_nothing_proves_the_folder(self):
        self.add_empty()
        self.assertEqual(self.why(), T.EMPTY_UNPROVEN_WORDS)
        self.assertIn("nothing is downloaded yet, and no other torrent here", S.keep_in_client_words(self.why()))
        self.assertEqual(self.why(downloaded=5), T.NOT_HERE_WORDS)           # it had data: really not found here
        self.assertEqual(self.why(completed=None), T.NOT_HERE_WORDS)

    def test_the_folder_is_right_and_something_is_there(self):
        self.add_empty()
        with mock.patch.object(T, "_map_proven", lambda *a: True):
            self.file("incomplete/Quiet.Film.!qB", "x")
            self.assertNotIn("readable", self.why())
            os.unlink(os.path.join(self.t, "incomplete/Quiet.Film.!qB"))
            self.assertEqual(self.why(state="checkingDL"), T.EMPTY_WORDS)

    def test_other_callers_keep_their_words(self):
        self.add_empty()
        s = self.snap()
        self.assertEqual(T.removal_shared_reason(s["torrents"]["e1"], s), T.NOT_HERE_WORDS)


class TakenOff(unittest.TestCase):
    """Q2 and Q3: what queue cleaning's removal did, and why, on the row of a torrent it left in the client"""
    OFF = {"at": "2026-12-27T09:00:00", "by": "queue-clean", "left": True, "why": "private torrent", "category": "stalled",
           "instance": "radarr", "detail": "", "blocked": False, "searched": False}

    def row(self, off=None, **kw):
        return dict({"name": "Quiet.Film.2020-GRP", "category": "movies", "state": "downloading", "progress": 0.4,
                     "took_off": dict(self.OFF, **(off or {}))}, **kw)

    def test_a_real_video_is_not_under_fakes(self):
        bad = {"category": "malware", "detail": "blocked file(s) in the torrent: setup.exe"}
        x = self.row(bad, video=True)
        self.assertEqual(S.qb_only_group(x), "left")
        self.assertIn("off the queue as malware because of setup.exe", S.qb_left_words(x))
        self.assertIn("Radarr won't import it by itself", S.qb_left_words(x))
        for y in (self.row(bad), self.row(bad, video=False), self.row(bad, video=True, left_kind="nofile")):
            self.assertEqual(S.qb_only_group(y), "fake")

    def test_not_blocklisted_and_not_searched_is_said(self):
        self.assertIn("It isn't blocklisted, and no new search started", S.qb_left_words(self.row()))
        self.assertIn("It was blocklisted and searched again", S.qb_left_words(self.row({"blocked": True, "searched": True})))
        old = {k: v for k, v in self.OFF.items() if k not in ("blocked", "searched", "detail")}
        self.assertNotIn("blocklisted", S.qb_left_words(dict(self.row(), took_off=old)))       # an older report says nothing

    def test_which_torrents_are_read(self):
        asked = []

        class Qb:
            def get(self, path, hash):  # noqa: A002
                asked.append(hash)
                if hash == "c":
                    raise T.QbitError("no answer")
                return [{"name": "A/film.mkv", "size": 9e9, "priority": 1 if hash == "a" else 0}, {"name": "A/x.exe", "size": 5}]
        rows = [dict(self.row({"category": c}), hash=h) for h, c in (("a", "malware"), ("b", "fake"), ("c", "malware"), ("d", "stalled"))]
        rows.append({"hash": "e", "took_off": None})
        model = types.SimpleNamespace(c={}, d={})
        rules = {"video": ["mkv"], "sample_mb": 100}
        with mock.patch.object(T, "content_rules", lambda m: rules):
            T.left_videos(model, {"client": Qb()}, rows, {x["hash"]: {"hash": x["hash"]} for x in rows})
        self.assertEqual([x.get("video") for x in rows], [True, False, None, None, None])
        self.assertEqual(asked, ["a", "b", "c"])


class Ends(F.QueueClean):
    """Q3: each row says what its removal does besides"""

    def test_a_kept_torrent_is_neither_blocklisted_nor_searched(self):
        base = {"queue_id": 1, "category": "stalled", "protocol": "torrent", "indexer": "I", "client": "c"}
        cfg = T.queue_clean_settings(self.model)
        for kept, failed, want in ((None, True, (True, True, True)), ("private torrent", True, (False, False, False)),
                                   ("private torrent", False, (False, True, True)), ("private torrent", None, (False, False, False))):
            r = dict(base, keep_in_client=kept)
            e = T.queue_ends(r, cfg, {"c": failed})
            self.assertEqual((e["client"], e["block"], e["search"]), want, (kept, failed))
            self.assertNotIn("not_blocklisted", r)                           # the row itself isn't touched
        self.assertIsNone(T.queue_ends(dict(base, category="slow_client"), cfg, {}))


class ByHand(F.QueueClean):
    def test_the_journal_says_who_confirmed_a_removal(self):
        """both ways: left_behind takes only a row that says no"""
        exe = "Caution: Found executable file with extension: '.exe'"
        for picked in (False, True):
            self.radarr.queue = [F.blocked(1, exe, downloadId="H7")]
            kw = {}
            if picked:
                _rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, preview=True, only_ids=None, max=None, understood=False)
                ids = [x["id"] for x in json.loads(out.strip().splitlines()[-1])["preview"]]
                kw = {"preview": False, "only_ids": ",".join(ids), "max": len(ids), "understood": True}
            shutil.rmtree(T.state_path(self.model, "journals"), True)
            self.run_cmd(T.cmd_queue_clean, apply=True, **kw)
            self.assertEqual([x["by_hand"] for x in T.queue_clean_removals(self.model)], [picked])


class Regrets(F.QueueClean):
    """Q5: the same release that came later is no regret"""
    A = "Quiet.Pines.S01.1080p.BluRay.EAC3.5.1.x265-GRP"

    def ask(self, release, score, final, final_score, **kw):
        row = dict({"at": "2026-12-20T10:00:00", "instance": "sonarr", "seriesId": 1, "title": "M", "category": "stalled",
                    "release": release, "score": score, "downloadId": "AA"}, **kw)
        self.sonarr.history = [{"eventType": "downloadFolderImported", "date": "2026-12-22T10:00:00Z", "seriesId": 1, "downloadId": "BB",
                                "episode": {"seasonNumber": 1, "episodeNumber": 1},
                                "sourceTitle": final, "data": {"customFormatScore": str(final_score)}}]
        with mock.patch.object(T, "queue_clean_removals", lambda *a, **k: [row]):
            self.run_cmd(T.cmd_removal_regret)
        with open(T.state_path(self.model, "removal-regret.json")) as fh:
            self.rep = json.load(fh)
        got = self.rep["instances"]["sonarr"]["rows"][0]
        return got["regret"], got.get("same")

    def test_the_same_release(self):
        same, real = (False, True), (True, None)
        s = T.Builder(self.model, "sonarr").build()["scores"]
        sound, pack = s["Audio surround"], s["Season pack (prefer)"]
        self.assertTrue(sound > 0 and pack > 0)
        quiet = self.A.replace("EAC3.5.1.", "")
        one = quiet.replace("S01", "S01E01")
        for final, less, want in ((self.A, 40, same), (self.A.replace(".", " "), 40, same), (quiet, sound, same), (one, sound + pack, same),
                                  (self.A.replace("S01", "S01E01"), pack, same), (quiet, sound + 1, real), (quiet, pack, real),
                                  (quiet.replace("GRP", "OTHER"), sound, real), (quiet.replace("1080p", "720p"), sound, real),
                                  (quiet.replace("BluRay", "WEB-DL"), sound, real)):
            self.assertEqual(self.ask(self.A, 3800, final, 3800 - less), want, (final, less))
        self.assertEqual(self.ask(self.A, 3800, "Other-X", 100, downloadId="bb"), same)       # the very same download

    def test_the_report_says_how_many_removals_there_were(self):
        """1.3.2 (gone-8): it keeps the rows of the last 300 only"""
        row = {"at": "2026-12-20T10:00:00", "instance": "sonarr", "seriesId": 1, "title": "M", "category": "stalled", "release": self.A,
               "score": 1, "downloadId": "AA"}
        for n, said in ((300, ""), (301, "Counted here: the last 300 of 301 removals of sonarr.")):
            with mock.patch.object(T, "queue_clean_removals", lambda *a, n=n, **k: [dict(row) for _ in range(n)]):
                self.run_cmd(T.cmd_removal_regret)
            with open(T.state_path(self.model, "removal-regret.json")) as fh:
                rep = json.load(fh)
            self.assertEqual((len(rep["instances"]["sonarr"]["rows"]), rep["instances"]["sonarr"]["total"]), (300, n))
            h = S.render_removal_regret(rep)
            self.assertIn(said or "300 removed", h)
            self.assertEqual("Counted here" in h, bool(said))

    def test_the_page_counts_it(self):
        self.ask(self.A, 3800, self.A, 3790)
        h = S.render_removal_regret(self.rep)
        self.assertIn("1 of them the same release again", h)
        self.assertNotIn("scored higher than what came in later.</b>", h)


class CleanNames(unittest.TestCase):
    """Q6: decoded for the page alone, and escaped again"""

    def test_names(self):
        for raw, want in (("Don&#039;t.Look-GRP", "Don&#x27;t.Look-GRP"), ("Caf&egrave;-GRP", "Cafè-GRP"),
                          ("&lt;script&gt;x-GRP", "&lt;script&gt;x-GRP"), ("<b>x-GRP", "&lt;b&gt;x-GRP")):
            for h in (S.queue_rel_html(raw), S.render_queue(dict(REP, qb_only=[{"name": raw}]), None, "cmd")):
                h = h.replace("<wbr>", "").replace("<span class=nwg>", "").replace("</span>", "").replace("&#39;", "&#x27;")
                self.assertIn(want, h, raw)
                self.assertNotIn("<script>x", h)
                self.assertNotIn("&amp;#039;", h)

    def test_the_report_keeps_the_name_as_it_came(self):
        row = {"release": "Don&#039;t.Look-GRP"}
        S.queue_rel_html(row["release"])
        self.assertEqual(row, {"release": "Don&#039;t.Look-GRP"})


class GiveUp(SR.WholeRuns):
    """D, the owner's yes of 2026-12-29: a stalled torrent over "Leave alone past" goes after give_up_days without a new byte.
    The whole command, every 30 minutes"""
    DAY = 48                                    # runs a day

    def setUp(self):
        super().setUp()
        self.rec.update(status="warning", errorMessage="The download is stalled with no connections", sizeleft=4e8, size=8e9,
                        added="2025-01-01T00:00:00Z")
        self.tor = {"state": "stalledDL", "private": False}
        self.shared = ""
        p = mock.patch.object(T, "queue_clean_shared_reason", lambda t, snap, limit=0, clean=None: self.shared)
        p.start()
        self.addCleanup(p.stop)
        self.conf(slow=False, never_above_percent=90)

    def torrents(self):
        return [Q.torrent("h1", **dict({"progress": 1 - self.rec["sizeleft"] / 8e9, "amount_left": self.rec["sizeleft"]}, **self.tor)),
                Q.torrent("h99", category="other")]              # another one moves: the line is up

    def days(self, d, **kw):
        self.go(int(d * self.DAY), kbps=0, **kw)
        return bool(self.gone)

    def test_three_days_is_the_default(self):
        self.assertEqual(T.QUEUE_CLEAN_DEFAULTS["give_up_days"], 3)
        self.assertFalse(self.days(2.9))
        r = self.rows[0]
        self.assertIn("95% done, at or over your 90% limit", r["held"])
        self.assertEqual(r["give_up_at"], T.utc_from_ts(self.T0 + 3 * 86400).isoformat(timespec="seconds") + "Z")
        self.assertTrue(self.days(0.3))
        self.assertIn("removeFromClient=true&blocklist=true&skipRedownload=false", self.gone[0])
        self.assertEqual(self.rows[0]["gave_up"]["days"], 3)

    def test_never(self):
        for qc in ({"never_above_percent": 90, "give_up_days": 0}, {"never_above_percent": 90, "categories": {"stalled": False}}):
            self.conf(slow=False)
            self.model.c["queue_clean"].update(qc)
            self.assertFalse(self.days(4), qc)
            self.assertNotIn("give_up_at", self.rows[0])
        self.conf(slow=False)                                # without the limit it goes by its strikes alone, as before
        self.go(1, kbps=0)
        self.assertNotIn("give_up_at", (self.rows or [{}])[0])

    def test_one_byte_starts_the_days_again(self):
        self.assertFalse(self.days(2.9))
        self.rec["sizeleft"] -= 1
        self.assertFalse(self.days(2.9))
        self.assertTrue(self.days(0.3))

    def test_slow_progress_under_one_percent_a_check_counts(self):
        self.model.c["queue_clean"]["min_progress_reset_pct"] = 1

        def less(i):
            self.rec["sizeleft"] -= 1000
        self.assertFalse(self.days(5, each=less))

    def test_bytes_lost_in_a_recheck_are_no_progress(self):
        self.assertFalse(self.days(1.5))
        self.rec["sizeleft"] = 5e8
        self.assertFalse(self.days(0.5))
        self.rec["sizeleft"] = 4e8
        self.assertFalse(self.days(0.9))
        self.assertTrue(self.days(0.3))

    def test_time_nobody_could_tell_does_not_count(self):
        self.assertFalse(self.days(2))
        self.qb_kw = {"conn": "disconnected"}
        self.assertFalse(self.days(4))
        self.qb_kw = {}
        self.assertFalse(self.days(0.9))
        self.assertTrue(self.days(0.3))

    def test_a_long_gap_does_not_count(self):
        self.assertFalse(self.days(1))
        self.at += 5 * 86400
        self.assertFalse(self.days(1.8))
        self.assertTrue(self.days(0.4))

    def test_checks_over_six_hours_apart_say_nothing(self):
        self.model.c.setdefault("service", {}).setdefault("jobs", {})["queue-clean"] = {"every_hours": 8}
        self.assertEqual(self.go(20, kbps=0, step=8 * 3600), 0)
        self.assertFalse(self.gone)

    def test_never_by_the_past_and_never_a_whole_or_a_slow_one(self):
        self.days(0.1)                                       # added long ago: the days start at the first check
        self.assertFalse(self.gone)
        for change in ({"progress": 1, "state": "stalledUP"}, {"state": "downloading"}, {"state": "stoppedDL"}):
            self.tor = dict({"private": False}, **change)
            self.assertFalse(self.days(4), change)

    def test_a_torrent_that_must_stay_stays_in_the_queue(self):
        for tor, shared, qc in (({"private": True}, "", {}), ({"private": None}, "", {}), ({}, "cross-seeded: Other uses the same files", {}),
                                ({}, "", {"remove_from_client": False}), ({}, "", {"keep_in_client_indexers": [self.rec.get("indexer") or "I"]}),
                                ({}, "", {"ignore": {"categories": ["movies"]}})):
            with self.subTest(tor=tor, shared=shared, qc=qc):
                self.conf(slow=False, never_above_percent=90, **qc)
                self.rec["indexer"] = self.rec.get("indexer") or "I"
                self.tor, self.shared = dict({"state": "stalledDL", "private": False}, **tor), shared
                self.assertFalse(self.days(4))
                self.assertTrue(self.rows[0]["held"])
                self.assertNotIn("gave_up", self.rows[0])

    def test_it_moved_right_before(self):
        self.assertFalse(self.days(2.9))
        cfg, r = T.queue_clean_settings(self.model), None
        self.go(12, kbps=0)
        self.assertTrue(self.gone)
        r = dict(self.rows[0])
        ctx = {"private_indexers": {}, "queue_owners": {}}
        with mock.patch.object(T, "wrong_client_reason", lambda *a: ""):
            ask = lambda: T.queue_still_goes(self.model, {}, r, cfg, ctx)  # noqa: E731
            self.assertEqual(ask(), "")
            self.rec["sizeleft"] -= 1
            self.assertIn("moved again", ask())
            self.rec["sizeleft"] += 1
            self.tor["state"] = "downloading"
            self.assertIn("moved again", ask())
            self.tor["state"] = "stalledDL"
            self.shared = "cross-seeded: Other uses the same files"
            self.assertIn("cross-seeded", ask())

    def test_settings(self):
        for bad in (-1, 366, "3", True):
            self.model.c["queue_clean"]["give_up_days"] = bad
            with self.assertRaises(T.Abort):
                T.queue_clean_settings(self.model)


H1 = "a1" * 20


class WriteQb(SR.Qb):
    """a qBittorrent that can be written to through the real QbitWriter: what was posted is in Left.sent"""
    base, api_key, user, password, timeout, opener, sid, sid_name = "http://qb:8080/api/v2/", "k" * 32, "", "", 1, None, None, "SID"


class Left(SR.WholeRuns):
    """B, the owner's yes of 2026-12-29: a stalled torrent queue cleaning had to leave in qBittorrent. The whole command,
    every 30 minutes, with the real write gates of both apps"""

    def setUp(self):
        super().setUp()
        self.sent, self.answer = [], b"Ok."
        real, me = T.qbit_snapshot, self
        self.tor = {"state": "stalledDL", "progress": 0.2, "amount_left": 6e9}
        self.more, self.shared, self.exception = [], "", "unfinished"
        self.radarr.download_clients = [{"name": "c", "implementation": "QBittorrent", "enable": True, "removeFailedDownloads": True, "fields": [
            {"name": "host", "value": "qb"}, {"name": "port", "value": 8080}, {"name": "movieCategory", "value": "movies"}]}]
        self.radarr.queue = []
        self.radarr.safe_actions, self.radarr.retry_waits, self.radarr.journal = False, [], None      # as a real Client has them
        self.hist = [{"id": 9, "eventType": "grabbed", "downloadId": H1.upper(), "movieId": 1, "date": "2025-12-16T00:00:00Z"},
                     {"id": 10, "eventType": "downloadIgnored", "downloadId": H1.upper(), "movieId": 1, "date": "2025-12-17T00:00:00Z"}]
        self.title, self.owners = {"id": 1, "title": "Quiet Film", "monitored": True, "qualityProfileId": 1}, {}
        get = self.radarr.get

        def read(path):
            if "/history?" in path and "downloadId=" in path:
                self.assertIn(f"downloadId={H1.upper()}", path)
                return {"records": list(self.hist), "totalRecords": len(self.hist)}
            return dict(self.title) if path == "/movie/1" else get(path)

        def shared(t, snap, limit=0, used=None):
            if not self.shared and used is not None:
                used["exception"] = self.exception
            return self.shared

        def answer(w, path, body):
            self.sent.append(("qbit", path, body.decode()))
            if isinstance(self.answer, Exception):
                raise self.answer
            return io.BytesIO(self.answer)
        self.app_answer = None

        def app(method, path):
            self.sent.append(("radarr", method, path))
            if self.app_answer:
                raise self.app_answer
        self.gate = app
        # the base class counts deletes in the queue here: the real one again, behind the gates
        for tgt, name, v in ((T, "qbit_snapshot", lambda m, c, qb=None: _SNAP(m, c, WriteQb(me.torrents(), **me.qb_kw))),
                             (T, "queue_clean_shared_reason", shared), (self.radarr, "get", read), (T.QbitWriter, "_open", answer),
                             (T, "queue_id_owners", lambda m, c, **k: self.owners)):
            p = mock.patch.object(tgt, name, v)
            p.start()
            self.addCleanup(p.stop)
        self.assertIsNot(real, _SNAP)
        self.conf(slow=False, never_above_percent=90, remove_left_behind=True)
        self.took_off()

    def torrents(self):
        return [Q.torrent(H1, **dict({"private": False, "added_on": self.T0 - 86400, "name": "Quiet.Film.2020-GRP"}, **self.tor)),
                Q.torrent("h99", category="other")] + self.more

    def took_off(self, at=-7200, name="queue-clean-20251217-000000.jsonl", path="removeFromClient=false&blocklist=false&skipRedownload=false", **kw):
        old = dict({"title": "Quiet Film", "release": "Quiet.Film.2020-GRP", "category": "stalled", "movieId": 1, "downloadId": H1.upper(),
                    "indexer": "PublicIdx", "client": "c", "keep_in_client": "Prowlarr not readable", "by_hand": False}, **kw)
        self.journal(name, {"at": T.datetime.datetime.fromtimestamp(self.T0 + at).isoformat(), "instance": "radarr", "method": "DELETE",
                            "path": f"/queue/5?{path}&changeCategory=false", "old": old, "phase": "ok"})

    def journal(self, name, row):
        d = T.state_path(self.model, "journals")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name), "a") as fh:
            fh.write(json.dumps(row) + "\n")

    def runs(self, n=14, apply=True, step=1800, **kw):
        """-> what the report says of the torrent after the last run"""
        for _ in range(n):
            rc, self.out = self.run_cmd(T.cmd_queue_clean, apply=apply, **kw)
            self.at += step
            if self.radarr.queue == [] and getattr(self.radarr, "_gated", None):
                self.radarr.answer = self.gate
        self.rep = T.read_json_quiet(T.state_path(self.model, "queue-clean.json"))
        return next((x.get("left") for x in self.rep.get("qb_only") or [] if x.get("hash") == H1), None)

    def rows(self, path):
        d, out = T.state_path(self.model, "journals"), []
        for f in sorted(os.listdir(d)):
            with open(os.path.join(d, f)) as fh:
                out += [r for r in map(json.loads, fh) if path in r["path"]]
        return out

    BOTH = [("qbit", "torrents/delete", f"hashes={H1}&deleteFiles=true"), ("radarr", "POST", "/history/failed/9")]

    def test_it_goes_after_all_its_strikes_and_hours_again(self):
        x = self.runs(12)                                    # 5.5 hours since the first look
        self.assertEqual((self.sent, x["act"], x["waiting"]), ([], False, "strike 12/3, 5/6 h"))
        x = self.runs(1)
        self.assertEqual(self.sent, self.BOTH)
        self.assertEqual((x["removed"], x["blocked"]), (True, True))
        self.assertIn("removed with its data, blocklisted and searched again", self.out)
        self.assertEqual([r["phase"] for r in self.rows("torrents/delete")], ["attempt", "ok"])
        self.assertEqual([r["phase"] for r in self.rows("/history/failed/9")], ["attempt", "ok"])
        self.assertEqual(self.rows("torrents/delete")[0]["qbit"]["title"], "Quiet Film")
        self.runs(16)                                        # still listed by the client: never sent twice
        self.assertEqual(self.sent, self.BOTH)

    def test_off_sends_nothing(self):
        self.assertIs(T.QUEUE_CLEAN_DEFAULTS["remove_left_behind"], False)
        for kw in ({"never_above_percent": 90}, {"remove_left_behind": True}, {"never_above_percent": 90, "remove_left_behind": True,
                   "remove_from_client": False}, {"never_above_percent": 90, "remove_left_behind": True, "categories": {"stalled": False}}):
            self.conf(slow=False)
            self.model.c["queue_clean"].update(kw)
            self.assertIsNone(self.runs(), kw)
            self.assertEqual(self.sent, [], kw)
        self.conf(slow=False, never_above_percent=90, remove_left_behind=True)
        x = self.runs(14, apply=False)                       # a run that only reports
        self.assertEqual((x["act"], self.sent), (True, []))
        with self.assertRaises(T.Abort):
            self.conf(slow=False, remove_left_behind="yes")
            T.queue_clean_settings(self.model)

    def test_only_what_queue_cleaning_itself_left_as_stalled(self):
        for i, kw in enumerate(({"category": "malware"}, {"category": "slow"}, {"by_hand": True}, {"at": -2 * 86400},
                                {"path": "removeFromClient=true&blocklist=true&skipRedownload=false"})):
            with self.subTest(kw):
                self.fresh()
                self.took_off(**kw)
                self.assertIsNone(self.runs())
                self.assertEqual(self.sent, [])
        self.fresh()
        self.took_off()
        self.journal("actions-20251217.jsonl", {"at": T.datetime.datetime.fromtimestamp(self.T0 - 60).isoformat(), "method": "DELETE", "phase": "ok",
                                                "path": "/queue/5?removeFromClient=false", "downloadId": H1.upper(), "what": "Remove from queue"})
        self.assertIsNone(self.runs())                       # somebody took it off again, by hand
        self.assertEqual(self.sent, [])

    def fresh(self):
        shutil.rmtree(T.state_path(self.model, "journals"), True)
        T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"), {})
        self.sent.clear()

    def test_one_from_before_by_hand_was_noted_stays(self):
        self.fresh()
        self.took_off(by_hand=None)
        x = self.runs(20)
        self.assertIn("before version 1.3.0", x["held"])
        self.assertEqual((x["act"], self.sent), (False, []))

    def test_the_switch_says_that_older_ones_stay(self):
        k = "queue_clean.remove_left_behind"
        for t in (S.RULE_SWITCH_WORDS[k][0], str(S.rule_switch_confirm_text(k, "on", {}))):
            self.assertRegex(t, r"What a version before 1\.3\.0 left there stays")

    def test_a_journal_of_the_page_that_cannot_be_opened(self):
        """what somebody took off by hand is in there: nothing goes until it can be read"""
        os.makedirs(T.state_path(self.model, "journals", "actions-20251217.jsonl"))
        self.assertIsNone(self.runs(20))
        self.assertIn("left behind in qBittorrent: not checked", self.out)
        self.assertEqual(self.sent, [])
        os.rmdir(T.state_path(self.model, "journals", "actions-20251217.jsonl"))
        self.runs(20)
        self.assertEqual(self.sent, self.BOTH)

    def test_a_queue_that_was_not_read_whole(self):
        with mock.patch.object(T, "queue_truncated", lambda q: "too long"):
            self.assertIn("not every queue was read whole", self.runs(20)["held"])
        self.assertEqual(self.sent, [])

    def test_a_read_only_library(self):
        real = self.model.protected
        with mock.patch.object(self.model, "protected", lambda n: n == "radarr" or real(n)):
            self.assertIn("Read only library: report only", self.runs(20)["held"])
        self.assertEqual(self.sent, [])

    def test_a_damaged_strikes_file_starts_the_count_again(self):
        self.runs(10)
        with open(T.state_path(self.model, "queue-strikes.json"), "w") as fh:
            fh.write('{"~left:qbit')
        self.assertEqual(self.runs(1)["strikes"], 1)
        self.runs(10)
        self.assertEqual(self.sent, [])

    def test_a_damaged_report_removes_nothing_sooner(self):
        self.runs(10)
        with open(T.state_path(self.model, "queue-clean.json"), "w") as fh:
            fh.write('{"rows": [')
        self.assertEqual((self.runs(1)["strikes"], self.sent), (11, []))

    def test_what_keeps_it(self):
        """each reason alone; then without it, it goes"""
        tor, conf = dict(self.tor), dict(self.model.c["queue_clean"])
        cases = [({"state": "downloading"}, {}, {}), ({"state": "metaDL"}, {}, {}), ({"state": "checkingDL"}, {}, {}), ({"state": "stoppedDL"}, {}, {}),
                 ({"progress": 1, "state": "stalledUP", "amount_left": 0}, {}, {}), ({"progress": 0.9}, {}, {}), ({"progress": None}, {}, {}),
                 ({"amount_left": None}, {}, {}), ({"private": True}, {}, {}), ({"private": None}, {}, {}), ({"category": "elsewhere"}, {}, {}),
                 ({}, {"shared": "cross-seeded: Other uses the same files"}, {}), ({}, {"shared": "its files are in a Usenet folder"}, {}),
                 ({}, {"exception": None}, {}), ({}, {"owners": None}, {}), ({}, {"owners": {H1: {"sonarr"}}}, {}),
                 ({}, {"owners": {H1: {"radarr"}}}, {}), ({}, {"qb_kw": {"conn": "disconnected"}}, {}), ({}, {"qb_kw": {"fail": True}}, {}),
                 ({}, {}, {"keep_in_client_indexers": ["PublicIdx"]}), ({}, {}, {"ignore": {"categories": ["movies"]}}),
                 ({}, {}, {"ignore_clients": ["c"]}), ({}, {}, {"ignore_above_gb": 1}), ({}, {}, {"stall_min_days": 400}),
                 ({}, {}, {"quiet_hours": "00:00-23:59"}), ({}, {}, {"strikes": 40}),
                 ({}, {}, {"strike_rules": [{"name": "u", "applies_to": "upgrade", "strikes": 40}]})]
        for t, me, qc in cases:
            with self.subTest(t=t, me=me, qc=qc):
                self.fresh()
                self.took_off()
                was = {k: getattr(self, k) for k in me}
                self.tor = dict(tor, **t)
                self.model.c["queue_clean"] = dict(conf, **qc)
                for k, v in me.items():
                    setattr(self, k, v)
                x = self.runs(15)
                self.assertEqual(self.sent, [])
                self.assertFalse(x and x["act"], x)
                for k, v in was.items():
                    setattr(self, k, v)
        self.tor, self.model.c["queue_clean"] = tor, conf
        self.runs(15)
        self.assertEqual(self.sent, self.BOTH)

    def test_prowlarr_says_its_indexer_is_private_or_does_not_answer(self):
        for p in ({"private_indexers": {"PublicIdx": "private"}}, {"prowlarr_down": True}):
            self.fresh()
            self.took_off()
            with mock.patch.object(T, "prowlarr_privacy", lambda m: p):
                self.assertIn("rowlarr", self.runs(15)["held"])
            self.assertEqual(self.sent, [])

    def test_progress_and_time_nobody_could_tell(self):
        self.runs(10)
        self.tor["amount_left"] -= 1                         # it moved: all over again
        self.assertEqual(self.runs(12)["waiting"], "strike 12/3, 5/6 h")
        self.qb_kw = {"conn": "disconnected"}
        self.runs(20)
        self.qb_kw = {}
        self.runs(1)
        self.assertEqual(self.sent, [])
        self.runs(2)
        self.assertEqual(self.sent, self.BOTH)

    def test_it_changed_right_before(self):
        def change(k, v):
            def ask(*a):
                was = dict(self.tor), self.shared, self.owners
                self.tor, self.shared, self.owners = dict(self.tor, **v) if k == "tor" else self.tor, v if k == "shared" else "", \
                    v if k == "owners" else self.owners
                try:
                    return still(*a)
                finally:
                    self.tor, self.shared, self.owners = was
            return ask
        still = T.left_still_goes
        for k, v in (("tor", {"amount_left": 5e9}), ("tor", {"state": "downloading"}), ("tor", {"private": True}), ("tor", {"hash": "h2"}),
                     ("shared", "cross-seeded: Other uses the same files"), ("owners", {H1: {"sonarr"}}), ("owners", None)):
            with self.subTest(v=v), mock.patch.object(T, "left_still_goes", change(k, v)):
                self.fresh()
                self.took_off()
                x = self.runs(14)
                self.assertEqual(self.sent, [])
                self.assertTrue(x["held"])

    def test_no_clear_answer_to_the_delete(self):
        self.answer = TimeoutError("too slow")
        x = self.runs(14)
        self.assertEqual((self.sent, x["held"][:39]), (self.BOTH[:1], "its removal was sent before, and it isn"))
        self.assertEqual([r["phase"] for r in self.rows("torrents/delete")], ["attempt", "unknown"])
        self.assertEqual(self.rows("/history/failed"), [])
        self.answer = b"Ok."
        self.runs(20)
        self.assertEqual(self.sent, self.BOTH[:1])

    def test_a_refused_delete_marks_nothing_and_is_tried_again(self):
        self.answer = b"<html>login</html>"
        x = self.runs(13)
        self.assertEqual((self.sent, x["removed"] if "removed" in x else None), (self.BOTH[:1], None))
        self.assertTrue(x["error"])
        self.answer = b"Ok."
        self.runs(1)
        self.assertEqual(self.sent, self.BOTH[:1] + self.BOTH)

    def test_the_failed_mark_is_sent_once_whatever_the_answer(self):
        for e, words in ((T.BadAnswer("a login page"), "refused it"), (ConnectionError("cut"), "look at its Blocklist")):
            self.fresh()
            self.took_off()
            self.app_answer = e
            x = self.runs(13)
            self.assertIn(words, x["not_blocked"])
            self.assertTrue(x["removed"])
            self.runs(16)
            self.assertEqual(self.sent, self.BOTH)

    def test_when_nothing_is_marked_failed(self):
        """the app would search again at once, and can't be told not to: so it is left out, and the row says why"""
        hist, title = list(self.hist), dict(self.title)
        imported = {"id": 11, "eventType": "downloadFolderImported", "downloadId": H1.upper(), "movieId": 1, "date": "2025-12-17T00:00:00Z"}
        for me, qc, words in (({"hist": []}, {}, "grab can't be told"), ({"hist": hist + [dict(hist[0], id=12, movieId=2)]}, {}, "grab can't be told"),
                              ({"hist": hist + [imported]}, {}, "imported already"),
                              ({"hist": hist + [dict(imported, eventType="downloadFailed")]}, {}, "failed or was imported"),
                              ({"title": dict(title, monitored=False)}, {}, "isn't monitored"), ({"title": dict(title, id=2)}, {}, "isn't monitored"),
                              ({}, {"grab_loop_max": 1}, "grabs without an import")):
            with self.subTest(words=words, me=me):
                self.fresh()
                self.took_off()
                for k, v in dict({"hist": hist, "title": title}, **me).items():
                    setattr(self, k, v)
                self.conf(slow=False, never_above_percent=90, remove_left_behind=True, **qc)
                loop = {"1": {"failed": 1, "title": "Quiet Film", "grabs": 1, "imported": 0}}
                with mock.patch.object(T, "grab_loops", lambda *a, **k: {i: dict(v) for i, v in loop.items()} if qc else {}):
                    x = self.runs(13)
                self.assertEqual(self.sent, self.BOTH[:1])
                self.assertIn(words, x["not_blocked"])
        self.hist, self.title = hist, title
        for kw, words in (({"path": "removeFromClient=false&blocklist=true&skipRedownload=false"}, "blocklisted when it left"),
                          ({"movieId": None}, "which title")):
            self.fresh()
            self.took_off(**kw)
            self.assertIn(words, self.runs(13)["not_blocked"])
            self.assertEqual(self.sent, self.BOTH[:1])
        self.fresh()
        self.took_off()
        with mock.patch.object(T, "leaving_profile", lambda lib, name: "its profile is being deleted"):
            self.model.c["instances"]["radarr"]["delete_profiles"] = ["Old"]
            self.assertIn("being deleted", self.runs(13)["not_blocked"])
        self.assertEqual(self.sent, self.BOTH[:1])

    def test_the_cap_and_the_stop_are_shared(self):
        self.conf(slow=False, never_above_percent=90, remove_left_behind=True, max_removals=1)
        with mock.patch.object(T, "left_strikes", lambda c, t: (1, 0)):
            self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'", downloadId="H7")]
            x = self.runs(1, apply=False)
            self.assertIn("safety stop: 2 removals", x["held"])
            self.radarr.queue += [F.blocked(2, "Caution: Found executable file with extension: '.exe'", downloadId="H8")]
            x = self.runs(1)
        self.assertIn("safety stop held", x["held"])
        self.assertEqual((self.sent, self.gone), ([], []))

    def test_health_look_preview_and_a_picked_list(self):
        with mock.patch.object(T, "left_strikes", lambda c, t: (1, 0)):
            with mock.patch.object(T, "dl_unhealthy", lambda c: "qbit: down"):
                self.assertIn("unhealthy", self.runs(1)["held"])
            self.runs(1, look=True, apply=False)
            for kw in ({"preview": True, "apply": False}, {"only": ["radarr"]}):
                self.run_cmd(T.cmd_queue_clean, **dict({"apply": True}, **kw))
            self.assertEqual(self.sent, [])
            with mock.patch.object(T, "report_only_gate", side_effect=T.Abort("report only")), self.assertRaises(T.Abort):
                self.runs(1)
            self.assertEqual(self.sent, [])


_SNAP = T.qbit_snapshot


class LeftGates(unittest.TestCase):
    """both gates take the one bound write, once, and nothing else"""

    def writer(self, left=H1):
        sent, rows = [], []
        w = T.QbitWriter(WriteQb([]), types.SimpleNamespace(write=lambda *a, **k: rows.append(k["phase"])), 5, left_ok=left)
        w._open = lambda path, body: sent.append(path) or io.BytesIO(b"Ok.")
        return w, sent, rows

    def test_qbittorrent(self):
        good = {"hashes": H1, "deleteFiles": "true"}
        for path, p in (("torrents/delete", dict(good, hashes="b2" * 20)), ("torrents/delete", dict(good, deleteFiles="false")),
                        ("torrents/delete", dict(good, hashes=f"{H1}|{'b2' * 20}")), ("torrents/delete", dict(good, hashes="all")),
                        ("torrents/recheck", {"hashes": H1}), ("torrents/stop", {"hashes": H1}), ("torrents/addTags", {"hashes": H1, "tags": "x"})):
            w, sent, rows = self.writer()
            with self.assertRaises(PermissionError):
                w.write(path, p, {})
            with self.assertRaises(PermissionError):         # used up
                w.write("torrents/delete", good, {})
            self.assertEqual((sent, rows), ([], []))
        w, sent, rows = self.writer()
        w.write("torrents/delete", good, {})
        with self.assertRaises(PermissionError):
            w.write("torrents/delete", good, {})
        self.assertEqual((sent, rows), (["torrents/delete"], ["attempt", "ok"]))

    def client(self, app="radarr", protect=False, safe=True):
        c = T.Client("http://x", "k", app, app, protect, retry_waits=[])
        c.safe_actions, c.left_failed, sent = safe, {"path": "/history/failed/9"}, []
        c._send = lambda *a: sent.append(a[:2])
        return c, sent

    def test_the_app(self):
        for m, path, body in (("POST", "/history/failed/8", None), ("POST", "/history/failed/9", {}), ("DELETE", "/history/failed/9", None),
                              ("POST", "/command", {"name": "RefreshMonitoredDownloads"}), ("DELETE", "/queue/1?removeFromClient=true", None),
                              ("POST", "/history/failed/9?x=1", None)):
            c, sent = self.client()
            with self.assertRaises(T.Abort):
                c._req(m, path, body)
            self.assertEqual(sent, [])
        for kw in ({"protect": True}, {"safe": False}, {"app": "lidarr"}):
            c, sent = self.client(**kw)
            with self.assertRaises(T.Abort):
                c.post("/history/failed/9", None)
            self.assertEqual(sent, [])
        c, sent = self.client()
        c.left_failed = {"path": "/movie/1"}
        with self.assertRaises(T.Abort):
            c.post("/movie/1", None)
        c, sent = self.client()
        c.post("/history/failed/9", None)
        with self.assertRaises(T.Abort):
            c.post("/history/failed/9", None)
        self.assertEqual(sent, [("POST", "/history/failed/9")])


class OneList(unittest.TestCase):
    """Q4: the Queue page is one list: every download once, what it does now, and what comes next with a time"""
    AT = datetime.datetime(2026, 12, 29, 17, 0)

    def row(self, i, cat="stalled", **kw):
        return dict({"instance": "radarr", "category": cat, "title": f"Film {i}", "release": f"Film.{i}.2020-GRP", "detail": "why it is here",
                     "protocol": "torrent", "queue_id": i, "movieId": i, "downloadId": f"D{i}", "client": "qBittorrent", "act": False,
                     "waiting": "", "strikes": 0, "strikes_need": 3, "hours_need": 0, "first_seen": "2026-12-29T16:30:00",
                     "qb": {"state": "stalledDL", "progress": 0, "num_seeds": 0}}, **kw)

    def ctx(self, hold=None, **kw):
        return dict({"hold": hold, "nxt": self.AT + datetime.timedelta(minutes=14), "every": 0.5, "at": self.AT.isoformat(), "now": self.AT,
                     "sets": {"never_above_percent": 90}}, **kw)

    def next(self, r, hold=None, **kw):
        return S.queue_next_words(r, self.ctx(hold, **kw))

    def test_next_says_when(self):
        go = {"client": True, "block": True, "search": True}
        two = self.row(1, waiting="strike 2/3, 0/0 h", strikes=2, ends=go)
        self.assertEqual(self.next(two), "Removed about 17:14 if nothing comes in. Blocklisted and searched again. Strike 2 of 3")
        self.assertEqual(self.next(dict(two, strikes=1)),
                         "Removed about 17:44 if nothing comes in. Blocklisted and searched again. Strike 1 of 3")
        # its strikes are there and its hours are not: the first run after them
        self.assertEqual(self.next(dict(two, strikes=7, hours_need=6)), "Removed about 22:44 if nothing comes in. Blocklisted and searched again")
        self.assertEqual(self.next(dict(two, strikes=7, hours_need=48)), "Removed about Dec 31 if nothing comes in. Blocklisted and searched again")
        act = self.row(1, act=True, strikes=3, ends=go)
        self.assertEqual(self.next(act), "Removed about 17:14. Blocklisted and searched again")
        self.assertEqual(self.next(dict(act, no_research="3 grabs without an import in 7 d", ends=dict(go, search=False))),
                         "Removed about 17:14. Blocklisted, not searched again (3 grabs without an import in 7 d)")
        # a schedule without a fixed gap: no time is made up
        self.assertIn("2 more strikes", self.next(dict(two, strikes=1), every=None))

    def test_next_with_removals_off_or_paused(self):
        act = self.row(1, act=True, ends={"client": True, "block": True, "search": True})
        self.assertEqual(self.next(act, "report only"), "Would be removed at the next check. Blocklisted and searched again. Removals are off")
        paused = "removals paused: the last config check failed"
        for r in (act, dict(act, act=False, waiting="strike 1/3"), dict(act, act=False, held="95% done", give_up_at="2027-01-01T17:00:00")):
            self.assertEqual(self.next(r, paused), S.REMOVALS_PAUSED)
        self.assertEqual(self.next(dict(act, act=False, held="quiet hours (23:00-07:00)")), "Stays for now: quiet hours (23:00-07:00)")

    def test_next_of_one_that_stays_in_its_client(self):
        r = self.row(1, act=True, keep_in_client="Prowlarr not readable", ends={"client": False, "block": False, "search": False})
        self.assertEqual(self.next(r), "Leaves Radarr's queue about 17:14 but stays in qBittorrent: Prowlarr not readable. "
                                       "Not blocklisted, not searched again")
        self.assertIn("Stays in the queue until it finishes", self.next(dict(r, stays=True)))
        u = self.row(1, "failed_import", act=True, protocol="usenet", client="SABnzbd", qb=None, ends={"client": False, "block": False, "search": False})
        self.assertEqual(self.next(u), "Leaves Radarr's queue about 17:14. Its files stay in SABnzbd. Not blocklisted, not searched again")

    def test_removed_from_the_queue_but_still_in_its_client(self):
        r = self.row(1, removed=True, keep_in_client="its tracker is private")
        for ends in ({}, {"ends": {"client": False, "block": False, "search": False}}):
            self.assertIn(" but stays in qBittorrent: its tracker is private", self.next(dict(r, **ends)))
        self.assertNotIn("stays", self.next(self.row(1, removed=True)))

    def test_next_over_the_limit(self):
        r = self.row(1, held="96% done, at or over your 90% limit", give_up_at="2027-01-01T17:00:00")
        self.assertEqual(self.next(r), "Removed about Jan 1 if nothing comes in: 96% done, over your 90% limit")
        self.assertEqual(self.next(dict(r, give_up_at=None)), "Stays for now: 96% done, at or over your 90% limit")

    def test_the_rest(self):
        for cat, kw, want in (("needs_you", {}, "Waits for you"), ("unpacking", {}, "Stays while it unpacks"), ("slow", {}, "Stays: removing this kind is off"),
                              ("will_resolve", {}, "Radarr imports it once the title is known"), (None, {}, "Nothing to do"),
                              ("stalled", {"report_only": True}, "Stays in a Read only library: queue cleaning only reports here")):
            self.assertEqual(self.next(self.row(1, cat, **kw)), want)
        self.assertEqual(self.next(self.row(1, None), new=True), "Looked at in the next check, about 17:14")
        left = {"client": "qBittorrent", "took_off": {"instance": "radarr"}}
        self.assertEqual(S.queue_left_next(left), "Radarr no longer waits for it. Remove it in qBittorrent if you don't want it")
        self.assertIn("strike 1 of 3", S.queue_left_next(dict(left, left={"waiting": "strike 1/3, 0/6 h", "strikes": 1, "strikes_need": 3})))
        self.assertEqual(S.queue_left_next(dict(left, left={"removed": True, "blocked": True})), "Removed with its data. Blocklisted and searched again")

    def test_now(self):
        self.assertEqual(S.queue_now_words(self.row(1)), "Stalled: nothing is coming in, 0%, no seeders")
        self.assertEqual(S.queue_now_words(self.row(1, qb={"state": "downloading", "progress": 0.999, "num_seeds": 3, "client": "Deluge"})),
                         "Downloading, 99%, 3 seeds (Deluge)")
        self.assertEqual(S.queue_now_words({"status": "queued", "qb": {"private": None}}), "Queued")

    def report(self):
        fine = lambda i, **kw: dict(self.row(i, None), status="downloading", size=9e9, left=3e9, timeleft="01:00:00", **kw)  # noqa: E731
        return {"at": self.AT.isoformat(), "rows": [self.row(1, "needs_you"), self.row(2, act=True), self.row(3, "slow"), self.row(4, "unpacking")],
                "normal": [fine(5, added="2026-12-20T00:00:00"), fine(6, added=(self.AT - datetime.timedelta(minutes=5)).isoformat())],
                "idle": [dict(fine(7), status="queued")], "delayed": [dict(self.row(8, None), status="delay")], "grab_loops": [],
                "qb_only": [{"name": "Film.9.2020-GRP", "hash": "h9", "category": "movies", "state": "stalledDL", "progress": 0.3, "client": "qBittorrent",
                             "took_off": {"at": "2026-12-28T10:00:00", "by": "queue-clean", "left": True, "category": "stalled", "instance": "radarr"}}]}

    def test_every_download_stands_there_once_and_the_sums_match(self):
        page = lambda q=None: S.render_queue(S.clean_report("queue", self.report()), None, "cmd", libs={}, q=q, sched=(None, 0.5))  # noqa: E731
        h = page()
        for i in range(1, 10):
            self.assertEqual(len(re.findall(rf"<tr\b(?:(?!</tr>).)*?Film[ .](?:<wbr>)?{i}\b", h, re.S)), 1, i)
        chips = dict(re.findall(r">([A-Z][a-z ]+) <b>(\d+)</b></a>", h.split("aria-label='Show'")[1].split("</div>")[0]))
        self.assertEqual(chips, {"All": "9", "Needs you": "1", "Stuck": "2", "Left behind": "1", "Downloading": "3", "Just added": "2"})
        order = [h.index(f"id='{x}'") for x in ("q-needs_you", "q-stalled", "q-slow", "q-qb_only", "q-normal", "q-idle", "q-unpacking", "q-new", "q-delayed")]
        self.assertEqual(order, sorted(order))
        seen = 0
        for g, n in (("needs", 1), ("stuck", 2), ("left", 1), ("downloading", 3), ("new", 2)):
            one = page({"show": g})
            got = {int(x) for x in re.findall(r"Film[ .](?:<wbr>)?(\d)", one)}
            self.assertEqual(len(got), n, g)
            seen += len(got)
        self.assertEqual(seen, 9)
        self.assertIn("Show all", S.render_queue(dict(self.report(), qb_only=[]), None, "cmd", q={"show": "left"}))
        self.assertEqual(S.render_queue(self.report(), None, "cmd", q={"show": "<b>"}).count("id='q-stalled'"), 1)

    def test_the_headline_counts_what_the_buttons_count(self):
        h = S.render_queue(self.report(), None, "cmd")
        self.assertIn("8 downloads: ", h)
        self.assertIn("1 not downloading now", h)
        self.assertIn("1 more is left behind in the download client.", h)

    def test_a_slow_one_says_what_saves_it(self):
        r = self.row(1, "slow", waiting="measuring speed again", strikes=4, ends={"client": True, "block": True, "search": True})
        self.assertEqual(self.next(r), "Removed about 17:14 if it is still slow. Blocklisted and searched again")

    def test_the_confirm_knows_a_queued_download(self):
        svc = types.SimpleNamespace(report=lambda k: {"idle": [self.row(7, None, qb={"private": True})]}, libs=lambda: {})
        self.assertEqual(S.Service.queue_protocol(svc, "radarr", 7), "torrent")
        self.assertTrue(S.Service.queue_row_context(svc, "radarr", 7)["private"])

    def test_a_calm_row_has_a_calm_button_and_its_result_lands_in_its_group(self):
        libs = {"radarr": {"app": "radarr", "mode": "score"}}
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            for sid in ("normal", "idle", "new"):
                h = S.render_queue(self.report(), None, "cmd", libs=libs, note="It is done.", q={"open": sid}, sched=(None, 0.5))
                part = h.split(f"id='q-{sid}'", 1)[1].split("</table>", 1)[0]
                self.assertIn("It is done.", part, sid)
                self.assertEqual(h.count("It is done."), 1, sid)
                self.assertIn(f"open={sid}", part)
                self.assertNotRegex(next(b for b in re.findall(r"<button[^>]*>[^<]*", part) if b.endswith(">Remove…")), r"class='[^']*\bdel\b")

    def test_a_damaged_report_still_opens(self):
        for i, change in enumerate(({"qb": -1}, {"qb": "x"}, {"ends": {"a": None}}, {"strikes_need": 10**15}, {"hours_need": 1e15})):
            rep = self.report()
            for r in rep["rows"] + rep["normal"]:
                r.update({"waiting": "strike 1/3", "act": False}, **change)
            with self.subTest(change):
                self.assertIn("Film 5", S.render_queue(S.clean_report("queue", rep), None, "cmd", sched=(datetime.datetime.now(), 0.5)))

    def test_a_report_that_cannot_be_read_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            svc = types.SimpleNamespace(state_dir=d, cfg={}, report=lambda k: S.Service.report(svc, k), _read_text=S.Service._read_text)
            bad = lambda: S.Service.queue_report_bad(svc)  # noqa: E731
            self.assertFalse(bad())                          # no check yet
            for text, want in (('{"rows": [', True), ("[]", True), ("", True), (json.dumps(self.report()), False)):
                with open(os.path.join(d, S.REPORTS["queue"]), "w") as fh:
                    fh.write(text)
                self.assertEqual(bad(), want, text[:20])
        for draw in (S.render_queue(None, None, "cmd", bad=True), S.render_queue_strikes(None, None, bad=True)):
            self.assertIn("The last queue check can&#x27;t be read", draw)
            self.assertNotIn("No queue check yet", draw)
        self.assertIn("No queue check yet", S.render_queue(None, None, "cmd"))

    def test_a_state_nobody_knows_says_so(self):
        self.assertEqual(S.queue_now_words({"status": "unknown"}), "State not known")
        self.assertEqual(S.queue_now_words({"qb": {"state": "unknown", "num_seeds": None}}), "Its client doesn't know its state")
        rep = self.report()
        rep["qb_only"][0].update(state=None)
        rep["idle"][0].update(status="downloadclientunavailable", qb={})
        h = S.render_queue(rep, None, "cmd")
        self.assertIn("State not known", h)
        self.assertIn("Its download client doesn&#x27;t answer", h)

    def test_what_the_list_leaves_out_is_said(self):
        self.assertIn("40 more downloads with nothing wrong found are not listed here.", S.render_queue(dict(self.report(), not_listed=40), None, "cmd"))
        self.assertNotIn("not listed here", S.render_queue(self.report(), None, "cmd"))
        ctx = {}
        self.assertEqual(sum(T.queue_list_room(ctx, "idle") and not ctx["idle"].append(1) for _ in range(305)), 300)
        self.assertEqual(ctx["not_listed"], 5)

    def test_an_older_report_still_opens(self):
        rep = self.report()
        for k in ("idle",):
            del rep[k]
        for r in rep["rows"] + rep["normal"]:
            for k in ("qb", "added", "ends"):
                r.pop(k, None)
        self.assertIn("Film 5", S.render_queue(rep, "report only", "cmd"))


class IdleList(F.QueueClean):
    """a queued or paused download is in the report too; one that finished isn't"""

    def test_lists(self):
        self.radarr.queue = [F.qrec(i, "Film", status=st, trackedDownloadState=tr, downloadId=f"D{i}", protocol="torrent", added="2026-12-29T00:00:00Z")
                             for i, (st, tr) in enumerate((("downloading", "downloading"), ("queued", "downloading"), ("paused", "downloading"),
                                                           ("completed", "importPending")), 1)]
        self.run_cmd(T.cmd_queue_clean, apply=False)
        rep = T.read_json_quiet(T.state_path(self.model, "queue-clean.json"))
        self.assertEqual([[x["status"] for x in rep[k]] for k in ("normal", "idle")], [["downloading"], ["queued", "paused"]])
        self.assertEqual(rep["normal"][0]["added"], "2026-12-29T00:00:00Z")


# SR.WholeRuns brings its own tests along: they are run where they live
for _k in [k for k in dir(SR.WholeRuns) if k.startswith("test_")]:
    setattr(GiveUp, _k, None)
    setattr(Left, _k, None)
for _c in (Ends, ByHand, Regrets, IdleList):
    for _k in [k for k in dir(F.QueueClean) if k.startswith("test_")]:
        setattr(_c, _k, None)


if __name__ == "__main__":
    unittest.main()
