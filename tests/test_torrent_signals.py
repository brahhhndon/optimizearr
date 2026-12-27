"""Torrent signals and the new writes of build 5: qbit-signals (tags only, counted runs, the outage hold),
space-pause (stops only downloading torrents, starts only what it stopped, off = start them), qbit-category
(setCategory only with category_ok, never in a queue, a missing category or a shared payload), queue_clean
strike_rules / ignore_clients / quiet_hours, Force import (copy mode only; a Usenet download only when its client's
Remove Completed is known off), the "why isn't this hardlinked?" reasons, and the page's wiring. Offline.
Run: python3 -m unittest discover -s tests -v"""
import argparse, datetime, io, json, os, shutil, sys, tempfile, time, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_mover_pause as G7  # noqa: E402
import test_features as F  # noqa: E402
import test_qbit_queue as P2  # noqa: E402
import test_adversarial as RV  # noqa: E402

H1, H2, H3, H4 = QW.H1, QW.H2, QW.H3, QW.H4
DT = datetime.datetime


def quiet(fn, *a, **kw):
    out = io.StringIO()
    with mock.patch.object(sys, "stdout", out):
        rc = fn(*a, **kw)
    return rc, out.getvalue()


class FakeQbDL(G7.FakeQb):
    """G7's fake qBittorrent, where a stopped download reads stoppedDL and a started one downloading"""

    def __call__(self, req):
        r = super().__call__(req)
        path = urllib.parse.urlsplit(req.full_url).path.split("/api/v2/", 1)[1]
        if req.get_method() == "POST" and not self.fail_write:
            for h in dict(urllib.parse.parse_qsl(req.data.decode())).get("hashes", "").split("|"):
                t = self.torrents.get(h)
                if t is not None and (t.get("progress") or 0) < 1:
                    t["state"] = "stoppedDL" if path in ("torrents/stop", "torrents/pause") else "downloading"
        return r


class SpacePause(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.c = {"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True, "space_pause": {
            "enabled": True, "pause_below_gb": 50, "resume_above_gb": 100}}}
        self.m = G7.Model(self.c, self.tmp)
        self.fake = FakeQbDL([QW.tor(H1, state="downloading", progress=0.2),
                              QW.tor(H2, state="stalledDL", progress=0.5),
                              QW.tor(H3),                                                   # seeding: never
                              QW.tor(H4, state="downloading", progress=0.1, save_path="/data/usenet/complete")])

    def run_(self, gb, apply=True):
        return quiet(T.space_pause_run, self.m, apply, qb=QW.qb_client(self.fake), free=(gb, "test"),
                     when=DT(2026, 12, 10, 12, 0))

    def test_off_by_default(self):
        self.assertFalse(T.space_pause_conf({})["enabled"])
        self.assertIn("resume_above_gb", " ".join(T.space_pause_conf_errors({"pause_below_gb": 100,
                                                                             "resume_above_gb": 50})))

    def test_dry_run_sends_nothing(self):
        rc, out = self.run_(10, apply=False)
        self.assertEqual(self.fake.posts, [])
        self.assertIn("would stop 2 downloading torrents", out)

    def test_stops_downloads_then_starts_exactly_those(self):
        rc, out = self.run_(10)
        self.assertEqual(rc, 0)
        stopped = {h for p, d, _ in self.fake.posts if p == "torrents/stop" for h in d["hashes"].split("|")}
        self.assertEqual(stopped, {H1, H2})                       # never the seeding one, never one under usenet
        with open(os.path.join(self.tmp, T.SPACE_PAUSE_STATE)) as fh:
            self.assertEqual(set(json.load(fh)["paused"]), {H1, H2})
        self.fake.posts.clear()
        rc, out = self.run_(70)                                    # between the two levels: hold
        self.assertEqual(self.fake.posts, [])
        self.fake.torrents[H3]["state"] = "stoppedUP"              # stopped by hand: not this job's
        rc, out = self.run_(150)
        started = {h for p, d, _ in self.fake.posts if p == "torrents/start" for h in d["hashes"].split("|")}
        self.assertEqual(started, {H1, H2})
        self.assertIn("SPACE PAUSE: started 2 torrents again", out)

    def test_turned_off_starts_what_it_holds(self):
        self.run_(10)
        self.c["qbit_writes"]["space_pause"]["enabled"] = False
        self.fake.posts.clear()
        rc, out = self.run_(10)                                    # still low, but off: start them
        self.assertEqual({p for p, _, _ in self.fake.posts}, {"torrents/start"})

    def test_one_in_error_stays_held_and_a_finished_one_goes(self):
        self.run_(10)
        self.fake.torrents[H1]["state"] = "error"
        self.fake.torrents[H2].update(state="stoppedUP", progress=1)
        rc, out = self.run_(150)
        with open(os.path.join(self.tmp, T.SPACE_PAUSE_STATE)) as fh:
            self.assertEqual(list(json.load(fh)["paused"]), [H1])
        self.assertIn("can't be started yet", out)
        # the button leaves it held too, and says so
        got = {}
        T.act_space_resume(self.m, type("A", (), {"target": "space", "preview": False})(), os.path.join(self.tmp, "j.jsonl"),
                           lambda **k: got.update(k), qb=QW.qb_client(self.fake))
        self.assertIn("1 can't be started yet", got["message"])
        self.fake.torrents[H1]["state"] = "stoppedDL"
        self.run_(150)
        self.assertEqual(self.fake.posts[-1][:2], ("torrents/start", {"hashes": H1}))

    def test_writes_off_holds_with_an_alert(self):
        self.run_(10)
        self.c["qbit_writes"]["enabled"] = False
        rc, out = self.run_(150)
        self.assertEqual(rc, 1)
        self.assertIn("SPACE PAUSE RESUME HELD", out)

    def test_stop_and_start_need_pause_ok(self):
        w = T.QbitWriter(QW.qb_client(self.fake), T._ActJournal(os.path.join(self.tmp, "j.jsonl"), "t"), 20)
        with self.assertRaises(PermissionError):
            w.write("torrents/stop", {"hashes": H1}, {})
        self.assertEqual(self.fake.posts, [])


class Category(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_set_category_needs_category_ok(self):
        fake = QW.FakeQbHttp()
        w = T.QbitWriter(QW.qb_client(fake), T._ActJournal(os.path.join(self.tmp, "j.jsonl"), "t"), 20)
        with self.assertRaises(PermissionError):
            w.write("torrents/setCategory", {"hashes": H1, "category": "radarr-seeding"}, {})
        w = T.QbitWriter(QW.qb_client(fake), T._ActJournal(os.path.join(self.tmp, "j.jsonl"), "t"), 20,
                         category_ok=True)
        w.write("torrents/setCategory", {"hashes": H1, "category": "radarr-seeding"}, {"hash": H1})
        self.assertEqual(fake.posts[0][:2], ("torrents/setCategory", {"hashes": H1, "category": "radarr-seeding"}))
        for bad in ({"hashes": H1, "category": ""}, {"hashes": H1, "category": "../x"},
                    {"hashes": H1, "category": "x", "savePath": "/"}):
            self.assertTrue(T.qbit_write_refusal("torrents/setCategory", bad, 20), bad)

    def plan(self, ts, tracked=frozenset(), cats=None, shared=""):
        conf = T.category_moves_conf({"qbit_writes": {"category_moves": {
            "enabled": True, "rules": [{"from": "radarr", "to": "radarr-seeding"}]}}})
        snap = {"ok": True, "torrents": {t["hash"]: t for t in ts}, "clients": {}}
        with mock.patch.object(T, "shared_payload_reason", lambda t, s: shared):
            return T.category_moves_plan(snap, conf, tracked, {"radarr-seeding": {}} if cats is None else cats,
                                         time.time())

    def test_plan_refusals(self):
        done = dict(completion_on=time.time() - 7200, auto_tmm=False)
        rows = self.plan([QW.tor(H1, **done)])
        self.assertTrue(rows[0]["ok"], rows)
        self.assertFalse(self.plan([QW.tor(H1, **done)], tracked={H1})[0]["ok"])            # still in a queue
        self.assertFalse(self.plan([QW.tor(H1, **done)], tracked=None)[0]["ok"])            # queues unread
        self.assertIn("no category", self.plan([QW.tor(H1, **done)], cats={})[0]["why"])  # never made
        self.assertFalse(self.plan([QW.tor(H1, progress=0.5, **done)])[0]["ok"])
        self.assertFalse(self.plan([QW.tor(H1, completion_on=time.time() - 60, auto_tmm=False)])[0]["ok"])
        xs = self.plan([QW.tor(H1, **done)], shared="another torrent shares its files (cross-seed)")
        self.assertFalse(xs[0]["ok"])                                                       # a cross-seed keeps it
        self.assertIn("cross-seed", xs[0]["why"])
        self.assertEqual(self.plan([QW.tor(H1, category="sonarr", **done)]), [])            # no rule: not listed

    def test_off_by_default(self):
        self.assertFalse(T.category_moves_conf({})["enabled"])
        self.assertTrue(T.category_moves_conf_errors({"rules": [{"from": "a"}]}))


class Signals(unittest.TestCase):
    def sconf(self, **kw):
        return T.signals_conf({"qbit_writes": {"signals": dict({"nohl_tag": ""}, **kw)}})

    def scan(self, ts, trackers, seen, sconf=None):
        fake = QW.FakeQbHttp(trackers=trackers)
        snap = {"ok": True, "torrents": {t["hash"]: t for t in ts}}
        return T.qbit_signals_scan(snap, QW.qb_client(fake), sconf or self.sconf(), seen, time.time())

    def test_dead_needs_checks_runs(self):
        ts = [QW.tor(H1, state="stalledDL", progress=0.3, num_seeds=0, availability=0.4)]
        seen = {}
        for n in (1, 2, 3):
            rows, _ = self.scan(ts, {}, seen)
            self.assertEqual((rows[0]["signal"], rows[0]["count"], rows[0]["ready"]), ("dead", n, n >= 3))
        ts[0]["num_seeds"] = 2                                     # alive again: the count starts over
        rows, _ = self.scan(ts, {}, seen)
        self.assertEqual((rows, seen), ([], {}))

    def test_unregistered_outage_tags_nothing(self):
        unreg = [{"url": "https://t.example/a", "status": 4, "msg": "Torrent not registered with this tracker"}]
        ts = [QW.tor(h, tracker="") for h in (H1, H2, H3)]
        rows, notes = self.scan(ts, {H1: unreg, H2: unreg, H3: unreg}, {})
        self.assertEqual(rows, [])
        self.assertTrue(any("outage" in x for x in notes))

    def test_tracker_error(self):
        err = [{"url": "https://t.example/a", "status": 4, "msg": "timed out"}]
        rows, _ = self.scan([QW.tor(H1, tracker="")], {H1: err}, {}, self.sconf(checks=1))
        self.assertEqual((rows[0]["signal"], rows[0]["tag"], rows[0]["ready"]), ("tracker_error", "issue", True))

    def test_a_named_tracker_that_fails_is_listed_never_tagged(self):
        # qBittorrent 5.1+ names a torrent's tracker whether it works or not
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = G7.Model({"qbit": {"url": "http://q"}, "qbit_writes": {"enabled": True, "signals": {"checks": 1,
                                                                                                "nohl_tag": ""}}}, tmp)
        fake = QW.FakeQbHttp(trackers={H1: [{"url": "https://tracker.example.org/a", "status": 4, "msg": "timed out"}]})
        snap = {"ok": True, "torrents": {H1: QW.tor(H1)}, "clients": {"qbit": QW.qb_client(fake)}}
        rc, out = quiet(T.qbit_signals_run, m, True, snap=snap)
        self.assertEqual(fake.posts, [])
        self.assertIn("1 tracker error", out)
        self.assertIn(T.SIGNAL_NAMED_HOLD, out)

    def test_one_not_looked_at_keeps_its_count(self):
        seen = {H3: {"dead": 2}}
        ts = [QW.tor(h, tracker="") for h in (H1, H2, H3)]
        with mock.patch.object(T, "tracker_lookups", return_value=([ts[0]], {H2, H3}, H1)):
            self.scan(ts, {}, seen)
        self.assertEqual(seen, {H3: {"dead": 2}})

    def test_report_only_without_apply_and_tags_with_it(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = G7.Model({"qbit": {"url": "http://q"}, "qbit_writes": {"enabled": True, "signals": {"checks": 1,
                                                                                                "nohl_tag": ""}}}, tmp)
        fake = QW.FakeQbHttp()
        ts = {H1: QW.tor(H1, state="stalledDL", progress=0.3, num_seeds=0, availability=0.4)}
        snap = {"ok": True, "torrents": ts, "clients": {"qbit": QW.qb_client(fake)}}
        rc, out = quiet(T.qbit_signals_run, m, False, snap=snap)
        self.assertEqual(fake.posts, [])
        self.assertIn("would tag 1 torrent", out)
        rc, out = quiet(T.qbit_signals_run, m, True, snap=snap)
        self.assertEqual([p[:2] for p in fake.posts], [("torrents/addTags", {"hashes": H1, "tags": "dead"})])
        self.assertIn("qbit-tag-signal", T.QBIT_UNDOABLE)
        m.c["qbit_writes"]["enabled"] = False
        with self.assertRaises(T.Abort):
            quiet(T.qbit_signals_run, m, True, snap=snap)


class QueueRules(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["qbit"] = {"url": "http://qb:8080"}

    def cfg(self, **qc):
        self.model.c["queue_clean"] = qc
        return T.queue_clean_settings(self.model)

    def run_qc(self, torrents, cfg, strikes):
        snap = T.qbit_snapshot(self.model, {"radarr": (self.radarr, "radarr", "6.4.4")}, P2.FakeQb(torrents))
        rows = T.queue_clean(self.model, "radarr", self.radarr, "radarr", cfg, strikes, time.time(), {"snap": snap})
        return {r["queue_id"]: r for r in rows}

    def test_strike_rule_by_privacy(self):
        self.radarr.queue = [P2.QueueClassify.stalled(self, 1), P2.QueueClassify.stalled(self, 2)]
        self.radarr.queue[1]["downloadId"] = "H2"
        cfg = self.cfg(strikes=1, min_hours=0, strike_rules=[{"name": "private", "privacy": "private",
                                                                "strikes": 3}])
        ts = [P2.torrent("h1", state="stalledDL", private=True), P2.torrent("h2", state="stalledDL", private=False)]
        st = {}
        rows = self.run_qc(ts, cfg, st)
        self.assertFalse(rows[1]["act"])                           # private: 3 strikes
        self.assertEqual(rows[1].get("strike_rule"), "private")
        self.assertTrue(rows[2]["act"])                            # public: the default 1

    def test_strike_rule_matching(self):
        cfg = self.cfg(strike_rules=[{"privacy": "public", "applies_to": "upgrade", "strikes": 2},
                                     {"strikes": 9, "categories": ["slow"]}])
        self.assertEqual(T.queue_strike_rule(cfg, "stalled", {"private": False}, "torrent", "upgrade")["strikes"], 2)
        self.assertIsNone(T.queue_strike_rule(cfg, "stalled", {}, "torrent", "upgrade"))   # unknown: private
        self.assertIsNone(T.queue_strike_rule(cfg, "stalled", {"private": False}, "torrent", ""))
        self.assertEqual(T.queue_strike_rule(cfg, "slow", None, "usenet", "")["strikes"], 9)  # Usenet: "any" only
        for bad in ([{"strikes": 0}], [{"strikes": 2, "privacy": "x"}], [{"strikes": 2, "oops": 1}],
                    [{"strikes": 2, "categories": ["malware"]}], "x"):
            with self.assertRaises(T.Abort):
                self.cfg(strike_rules=bad)

    def test_ignore_clients(self):
        self.radarr.queue = [F.blocked(1, "Caution: Found executable file with extension: '.exe'", downloadId="H1",
                                       downloadClient="qBittorrent Manual"),
                             F.blocked(2, "Caution: Found executable file with extension: '.exe'", downloadId="H2",
                                       downloadClient="qBittorrent")]
        cfg = self.cfg(ignore_clients=["qbittorrent manual"])
        rows = self.run_qc([P2.torrent("h1"), P2.torrent("h2")], cfg, {})
        self.assertFalse(rows[1]["act"])
        self.assertIn("ignored: download client qBittorrent Manual", rows[1]["held"])
        self.assertTrue(rows[2]["act"])

    def test_quiet_hours(self):
        self.assertEqual(self.cfg(quiet_hours="23:00-07:00")["quiet_hours"], "23:00-07:00")
        for bad in ("23-7", "25:00-07:00", 5):
            with self.assertRaises(T.Abort):
                self.cfg(quiet_hours=bad)
        self.assertTrue(T.in_quiet_hours("23:00-07:00", DT(2026, 12, 10, 2, 0)))
        self.assertFalse(T.in_quiet_hours("23:00-07:00", DT(2026, 12, 10, 12, 0)))


class FakeArrCli:
    """a Radarr for Force import: the queue record, its download clients, /manualimport; POSTs go through the real
    Client gate (_confirmed_write) and are recorded"""

    def __init__(self, protocol="usenet", remove_completed=True, client="SABnzbd", rejections=None, size=2e9,
                 clients_fail=False, held=(), recycle=""):
        self.held, self.recycle = list(held), recycle          # the movie's files now; the Recycle Bin (None: unreadable)
        self.app, self.protect, self.force_import, self.posts = "radarr", False, None, []
        self.rec = {"id": 7, "movieId": 1, "downloadId": "SABnzbd_nzo_abc", "protocol": protocol,
                    "downloadClient": client, "title": "Movie.2020.1080p.WEB.x265-GRP"}
        self.dcs = [{"name": "SABnzbd", "removeCompletedDownloads": remove_completed},
                    {"name": "qBittorrent", "removeCompletedDownloads": True}]
        self.clients_fail = clients_fail
        self.items = [{"path": "/data/usenet/complete/Movie/movie.mkv", "relativePath": "movie.mkv",
                       "folderName": "Movie", "size": size, "quality": {"quality": {"name": "WEBDL-1080p"}},
                       "languages": [], "releaseGroup": "GRP", "indexerFlags": 0, "movie": {"id": 1},
                       "rejections": rejections if rejections is not None else [{"reason": "Sample"}]}]

    def get(self, path):
        if path.startswith("/queue/details"):
            return [self.rec]
        if path == "/downloadclient":
            if self.clients_fail:
                raise RuntimeError("HTTP 500")
            return self.dcs
        if path.startswith("/manualimport"):
            return self.items
        if path == "/movie/1":
            return {"id": 1, "movieFileId": self.held[0]["id"] if self.held else 0}
        if path == "/moviefile?movieId=1":
            return self.held
        if path == "/config/mediamanagement":
            return {"recycleBin": self.recycle} if self.recycle is not None else {}
        return []

    def post(self, path, body):
        self.posts.append((path, body))
        return {"id": 1}


class ForceImport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.model = mock.Mock(protected=lambda n: False)

    def act(self, cli, **kw):
        a = argparse.Namespace(instance="radarr", queue=7, item=1, preview=False, understood=False, key=None)
        for k, v in kw.items():
            setattr(a, k, v)
        got = []
        T.act_force_import(self.model, a, cli, "radarr", "Movie (2020)", os.path.join(self.tmp, "j.jsonl"),
                           lambda **o: got.append(o))
        return got[0] if got else None

    def test_usenet_refused_unless_remove_completed_is_known_off(self):
        for kw in ({"remove_completed": True}, {"remove_completed": None}, {"clients_fail": True},
                   {"client": "Another SAB"}, {"protocol": ""}):
            cli = FakeArrCli(**kw)
            with self.assertRaises(T.Abort, msg=kw) as e:
                self.act(cli, preview=True)
            self.assertIn("Remove Completed", str(e.exception))
            self.assertEqual(cli.posts, [])
        cli = FakeArrCli(remove_completed=False)
        p = self.act(cli, preview=True)["preview"]
        self.act(cli, understood=True, key=p["key"])
        self.assertEqual(len(cli.posts), 1)
        self.assertEqual(cli.posts[0][1]["importMode"], "copy")
        self.assertEqual(cli.force_import, cli.posts[0][1])

    def test_torrent_needs_tick_and_key(self):
        cli = FakeArrCli(protocol="torrent")
        p = self.act(cli, preview=True)["preview"]
        self.assertEqual([f["file"] for f in p["files"]], ["movie.mkv"])
        with self.assertRaises(T.Abort):
            self.act(cli, key=p["key"])                            # no tick
        with self.assertRaises(T.Abort):
            self.act(cli, understood=True, key="0" * 16)           # the files changed
        self.assertEqual(cli.posts, [])
        self.act(cli, understood=True, key=p["key"])
        self.assertEqual(cli.posts[0][0], "/command")

    def test_refusals(self):
        with self.assertRaises(T.Abort):                           # a small "sample" is a real one
            self.act(FakeArrCli(protocol="torrent", size=50e6), preview=True)
        with self.assertRaises(T.Abort):                           # another rejection too
            self.act(FakeArrCli(protocol="torrent", rejections=[{"reason": "Sample"}, {"reason": "NotAnUpgrade"}]),
                     preview=True)
        self.model = mock.Mock(protected=lambda n: True)
        with self.assertRaises(T.Abort):
            self.act(FakeArrCli(protocol="torrent"), preview=True)

    HELD = {"id": 5, "relativePath": "Movie.good.mkv", "size": 8e9, "quality": {"quality": {"name": "Bluray-1080p"}}}
    BY_ID = [{"reason": "Found matching movie via grab history, but release was matched to movie by ID"}]

    def test_a_sample_never_replaces_a_file(self):
        """1.2.1: a real Radarr deletes the current file, then copies the new one in, and says "Unable to determine if file is
        a sample" of a broken download of any size, "Sample" of one that is too short"""
        for reason in ("Sample", "Unable to determine if file is a sample"):
            cli = FakeArrCli(protocol="torrent", rejections=[{"reason": reason}], held=[self.HELD], recycle="/bin")
            for kw in ({"preview": True}, {"understood": True, "key": "0" * 16}):
                with self.assertRaises(T.Abort) as e:
                    self.act(cli, **kw)
                self.assertIn("would replace Movie.good.mkv", str(e.exception))
            self.assertEqual(cli.posts, [])
            cli.held = []                                          # no file yet: as before
            p = self.act(cli, preview=True)["preview"]
            self.assertEqual((p["files"][0]["replaces"], p["recycle"]), ([], None))
            self.act(cli, understood=True, key=p["key"])
            self.assertEqual(len(cli.posts), 1)

    def test_a_file_it_replaces_is_named_and_held_to(self):
        cli = FakeArrCli(protocol="torrent", rejections=self.BY_ID, held=[self.HELD], recycle="/bin")
        p = self.act(cli, preview=True)["preview"]
        self.assertEqual([(x["file"], x["quality"]) for x in p["files"][0]["replaces"]], [("Movie.good.mkv", "Bluray-1080p")])
        self.assertEqual(p["recycle"], "/bin")
        for change in ({"held": [dict(self.HELD, id=6, relativePath="Movie.better.mkv")]}, {"recycle": ""}):
            was = {k: getattr(cli, k) for k in change}
            vars(cli).update(change)                               # another file, or no Recycle Bin, since the preview
            with self.assertRaises(T.Abort) as e:
                self.act(cli, understood=True, key=p["key"])
            self.assertIn("changed since you looked", str(e.exception))
            vars(cli).update(was)
        self.assertEqual(cli.posts, [])
        self.act(cli, understood=True, key=p["key"])
        self.assertEqual(len(cli.posts), 1)

    def test_two_files_for_the_same_film_are_left_out(self):
        """1.2.1: Radarr imports them one at a time, and the second deletes the first"""
        cli = FakeArrCli(protocol="torrent")
        cli.items.append(dict(cli.items[0], path="/data/b.mkv", relativePath="b.mkv"))
        with self.assertRaisesRegex(T.Abort, "same film or episode"):
            self.act(cli, preview=True)
        cli.items[1]["size"] = 50e6                                # a real sample beside it: the film goes in as before
        p = self.act(cli, preview=True)["preview"]
        self.assertEqual([x["file"] for x in p["files"]], ["movie.mkv"])
        cli.items[0]["size"] = 3e9                                 # the file grew since
        with self.assertRaisesRegex(T.Abort, "changed since you looked"):
            self.act(cli, understood=True, key=p["key"])
        self.assertEqual(cli.posts, [])

    def test_an_unread_current_file_stops_it(self):
        for path, answer in (("/movie/1", []), ("/moviefile?movieId=1", {"message": "x"}), ("/moviefile?movieId=1", None),
                             ("/movie/1", RuntimeError("HTTP 500"))):
            cli = FakeArrCli(protocol="torrent", rejections=self.BY_ID)
            real = cli.get

            def get(p, path=path, answer=answer, real=real):
                if p == path and isinstance(answer, Exception):
                    raise answer
                return answer if p == path else real(p)
            cli.get = get
            with self.assertRaises(T.Abort) as e:
                self.act(cli, preview=True)
            self.assertIn("current file can't be read", str(e.exception))
        # the movie names a file its list doesn't have: still a file
        cli = FakeArrCli(protocol="torrent", held=[self.HELD])
        real = cli.get
        cli.get = lambda p: [] if p.startswith("/moviefile") else real(p)
        with self.assertRaisesRegex(T.Abort, "would replace"):
            self.act(cli, preview=True)

    def test_body_gate_copy_only(self):
        f = {"path": "/d/m.mkv", "folderName": "", "downloadId": "X", "quality": {}, "languages": [],
             "releaseGroup": "", "indexerFlags": 0, "movieId": 1}
        ok = {"name": "ManualImport", "importMode": "copy", "files": [f]}
        self.assertTrue(T.force_import_body_ok("radarr", ok))
        for mode in ("move", "auto", "Move", None):
            self.assertFalse(T.force_import_body_ok("radarr", dict(ok, importMode=mode)), mode)
        self.assertFalse(T.force_import_body_ok("radarr", dict(ok, files=[dict(f, deleteFiles=True)])))
        self.assertFalse(T.force_import_body_ok("radarr", dict(ok, files=[f, dict(f, downloadId="Y")])))
        self.assertFalse(T.force_import_body_ok("radarr", dict(ok, files=[f] * (T.FORCE_IMPORT_MAX + 1))))
        cli = T.Client("http://r", "k", "radarr", "radarr", False)
        self.assertFalse(cli._force_import_ok(ok))                 # not set by act_force_import
        cli.force_import = ok
        self.assertTrue(cli._force_import_ok(ok))
        self.assertFalse(cli._force_import_ok(dict(ok, importMode="move")))
        cli.protect = True
        self.assertFalse(cli._force_import_ok(ok))


class HardlinkWhy(unittest.TestCase):
    def st(self, dev=1, mtime=1000.0):
        return mock.Mock(st_dev=dev, st_mtime=mtime)

    def why(self, imp, copy_on=True, a=None, b=None, row=None):
        sts = {"/lib/m.mkv": a or self.st(), "/dl/torrents/M/m.mkv": b or self.st()}
        row = row or {"path": "/lib/m.mkv", "torrent": "/dl/torrents/M/m.mkv"}
        return T.hardlink_reason(row, "/movies/M/m.mkv", imp, copy_on, lst=lambda p: sts[p])[0]

    def test_codes(self):
        imp = {"date": "1970-01-01T00:16:40Z", "data": {"droppedPath": "/data/torrents/M/m.mkv",
                                                        "importedPath": "/data/movies/M/m.mkv"}}
        self.assertEqual(self.why(imp, a=self.st(dev=2)), "fs")
        self.assertEqual(self.why(imp, copy_on=False), "copy_mode")
        self.assertEqual(self.why(dict(imp, data={"droppedPath": "/downloads/M/m.mkv",
                                                  "importedPath": "/movies/M/m.mkv"})), "mounts")
        self.assertEqual(self.why(dict(imp, data={"droppedPath": "/data/usenet/complete/M/m.mkv",
                                                  "importedPath": "/data/movies/M/m.mkv"})), "usenet")
        self.assertEqual(self.why(dict(imp, data={"droppedPath": "/data/torrents/Other/x.mkv",
                                                  "importedPath": "/data/movies/M/m.mkv"})), "other_download")
        self.assertEqual(self.why(imp, a=self.st(mtime=1000.0 + 7200)), "rewritten")
        self.assertEqual(self.why(imp, b=self.st(mtime=1000.0 + 7200)), "torrent_rewritten")
        self.assertEqual(self.why(None), "no_history")
        self.assertEqual(self.why(imp), "unknown")

    def test_an_import_is_found_after_a_rename(self):
        # imported under its release name, renamed since: the reason is the import's, not "no history"
        def rec(n, **data):
            return {"movieId": n, "date": "1970-01-01T00:16:40Z",
                    "data": dict({"droppedPath": "/data/torrents/Other/rel.mkv",
                                  "importedPath": f"/data/movies/M/rel-{n}.mkv"}, **data)}

        def why(recs, f):
            cli = mock.Mock(get=lambda p: {"records": recs} if p.startswith("/history") else {"copyUsingHardlinks": True})
            rows = [{"instance": "radarr", "path": "/lib/M/m.mkv", "torrent": "/dl/torrents/M/m.mkv"}]
            it = {"id": 7, "path": "/movies/M"}
            per = {"radarr": {"app": "radarr", "files": [(it, dict(f, id=70, path="/movies/M/m.mkv"))]}}
            T.hardlink_reasons(rows, per, {"radarr": (cli,)}, {"/movies": "/lib"}, lst=lambda p: self.st())
            return rows[0]["why_code"]
        self.assertEqual(why([rec(8, fileId="70")], {}), "other_download")
        self.assertEqual(why([rec(8)], {"originalFilePath": "Rel/rel.mkv"}), "other_download")
        self.assertEqual(why([rec(7)], {}), "other_download")
        self.assertEqual(why([rec(8)], {}), "no_history")

    def test_page_shows_the_reason_escaped(self):
        rs = [{"why": "<b>x</b>"}, {"why": "<b>x</b>"}, {"why": "other"}]
        txt = S.hardlink_why_text(rs)
        self.assertIn("<b>x</b>", txt)                             # a plain string: add() escapes it
        self.assertIn("2 of 3 files", txt)
        self.assertEqual(S.hardlink_why_text([{}]), "")


class Wiring(unittest.TestCase):
    def test_jobs_off_and_never_run_now(self):
        for n in ("qbit-signals", "qbit-category", "space-pause"):
            self.assertFalse(S.DEFAULTS["jobs"][n]["enabled"], n)
            self.assertNotIn(n, S.RUN_NOW)
            self.assertNotIn(n, S.WEBHOOK_JOBS)
            self.assertIn(n, S.CONFIG_HELD_WRITERS)
            self.assertIn(n, S.TURN_ON_NEVER)
            self.assertFalse(S.turn_on_ok(n))
        self.assertIn("space-pause", S.SCHEDULE_WRITERS)
        self.assertEqual(S.JOB_ARGS["qbit-signals"], ["qbit-signals"])        # --apply comes from the hold only
        self.assertEqual(S.JOB_ARGS["qbit-category"], ["qbit-category"])
        for n in ("qbit-signals", "qbit-category"):
            self.assertIn(n, S.APPLY_JOBS)
            self.assertFalse(S.DEFAULTS["jobs"][n]["apply"])
        for k in (("qbit_writes", "space_pause.enabled"), ("qbit_writes", "category_moves.enabled")):
            self.assertIn(k, S.WRITER_SWITCH_KEYS)
            self.assertIn(k, S.ROLLBACK_SWITCH_WORDS)

    def test_force_import_button_and_args(self):
        libs = {"radarr": {"app": "radarr", "mode": "managed"}, "kids": {"app": "radarr", "mode": "protect"}}
        r = {"instance": "radarr", "title": "M", "movieId": 1, "queue_id": 7, "force_import": True}
        acts = S.queue_acts(r, libs)
        self.assertIn("force-import", [a["do"] for a in acts])
        self.assertNotIn("force-import", [a["do"] for a in S.queue_acts(dict(r, instance="kids"), libs)])
        self.assertNotIn("force-import", [a["do"] for a in S.queue_acts(dict(r, force_import=False), libs)])
        self.assertIn("force-import", arrtool_lists())
        self.assertIn("force-import", S.CONFIRM_ACTS)

    def test_confirm_text_escapes_and_says_copy(self):
        p = {"target": "<i>M</i>", "files": [{"file": "<script>", "size": 2e9, "quality": "WEBDL-1080p",
                                              "blocked": "Sample"}], "left_out": [{"file": "a", "why": "<b>"}]}
        h = S.confirm_flat(S.force_import_confirm_text({"instance": "radarr"}, p))
        self.assertNotIn("<script>", h)
        self.assertNotIn("<i>M", h)
        self.assertIn("Copy mode", h)
        self.assertIn("Undo:</b> none", h)


def arrtool_lists():
    return T.DANGER_ACTIONS + T.SAFE_ACTIONS + T.CONFIRM_ACTIONS + T.PREVIEW_ACTIONS


if __name__ == "__main__":
    unittest.main()
