"""qBittorrent writes: the exact shapes QbitWriter takes, the journal (before the
request, never the cookie or password), off by default, caps, the done-seeding / unregistered / skip-files / tag
rules, deleteFiles only for payloads nothing else uses (cross-seeds and hardlinks keep their files), undo, and the
page's confirm with its tick box. Offline: a fake opener, temp folders with real hardlinks.
Run: python3 -m unittest discover -s tests -v"""
import argparse, io, json, os, re, shutil, subprocess, sys, tempfile, time, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402

H1, H2, H3, H4 = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
SID, PW = "SIDsecret123456", "qb-password-9876"


class FakeQbHttp:
    """qBittorrent's Web API behind urllib: login sets a cookie, GETs answer from canned data, POSTs are recorded"""

    def __init__(self, files=None, trackers=None, prefs=None, fail_write=None):
        self.files, self.trackers, self.prefs = files or {}, trackers or {}, prefs or {}
        self.posts, self.fail_write, self.journal_at_send = [], fail_write, []
        self.journal_path = None

    def __call__(self, req):
        u = urllib.parse.urlsplit(req.full_url)
        path = u.path.split("/api/v2/", 1)[1]
        q = dict(urllib.parse.parse_qsl(u.query))
        if path == "auth/login":
            return DL.FakeResp(b"Ok.", {"Set-Cookie": f"SID={SID}; HttpOnly"})
        if req.get_method() == "POST":
            if self.journal_path:                  # what the journal held when the request went out
                with open(self.journal_path) as fh:
                    self.journal_at_send.append([json.loads(x)["phase"] for x in fh])
            self.posts.append((path, dict(urllib.parse.parse_qsl(req.data.decode())), req.headers.get("Cookie")))
            if self.fail_write:
                raise DL.http_error(req, self.fail_write)
            return DL.FakeResp(b"")
        if path == "app/preferences":
            return DL.FakeResp(self.prefs)
        if path == "torrents/files":
            return DL.FakeResp(self.files.get(q.get("hash"), []))
        if path == "torrents/trackers":
            return DL.FakeResp(self.trackers.get(q.get("hash"), []))
        return DL.FakeResp([])


def qb_client(fake, user=True):
    return T.QbitClient("http://qb:8080", user="admin" if user else None, password=PW if user else None,
                        api_key=None if user else "K", opener=DL.FakeOpener(fake))


def tor(h, **kw):
    t = {"hash": h, "name": f"T {h[:4]}", "state": "stalledUP", "progress": 1.0, "category": "radarr",
         "tracker": "https://tracker.example.org:443/announce", "size": 4e9, "ratio": 2.5, "seeding_time": 3600,
         "ratio_limit": -2, "seeding_time_limit": -2, "save_path": "/data/torrents", "tags": "",
         "content_path": f"/data/torrents/T {h[:4]}", "private": False, "added_on": 100}
    t.update(kw)
    return t


class FakeArr:
    """one Radarr for the library check: its root folder and files, GET only"""

    def __init__(self, root="/movies", movies=(), files=()):
        self.root, self.movies, self.files = root, list(movies), list(files)

    def get(self, path):
        if path.startswith("/queue"):
            return {"records": [], "totalRecords": 0}
        if path == "/system/status":
            return {"startTime": "2020-01-01T00:00:00Z"}
        if path == "/movie":
            return self.movies
        if path.startswith("/moviefile"):
            return self.files
        if path == "/rootfolder":
            return [{"path": self.root}]
        return {} if path.startswith("/config") else []


def model(**blocks):
    m = T.Model(config_path=I.CONFIG, need_overlay=False)
    m.c.update(blocks)
    return m


class Shapes(unittest.TestCase):
    def test_each_shape_allowed(self):
        ok = [("torrents/delete", {"hashes": H1, "deleteFiles": "false"}),
              ("torrents/delete", {"hashes": f"{H1}|{H2}", "deleteFiles": "true"}),
              ("torrents/filePrio", {"hash": H1, "id": "0|3", "priority": "0"}),
              ("torrents/addTags", {"hashes": H1, "tags": "obsolete"}),
              ("torrents/removeTags", {"hashes": H1, "tags": "tracker.example.org"}),
              ("torrents/recheck", {"hashes": H1})]
        for path, params in ok:
            self.assertEqual(T.qbit_write_refusal(path, params, 20), "", (path, params))

    def test_everything_else_refused(self):
        bad = [("torrents/setCategory", {"hashes": H1, "category": ""}), ("torrents/setCategory", {"hashes": H1, "category": "a/../b"}),
               ("torrents/setCategory", {"hashes": "all", "category": "x"}), ("app/setPreferences", {"json": "{}"}),
               ("torrents/add", {"urls": "magnet:"}), ("torrents/delete", {"hashes": "all", "deleteFiles": "true"}),
               ("torrents/delete", {"hashes": H1}), ("torrents/delete", {"hashes": H1, "deleteFiles": "yes"}),
               ("torrents/delete", {"hashes": H1, "deleteFiles": "false", "extra": "1"}),
               ("torrents/delete", {"hashes": f"{H1}|{H1}", "deleteFiles": "false"}),
               ("torrents/recheck", {"hashes": f"{H1}|{H2}"}), ("torrents/filePrio", {"hash": H1, "id": "x",
                                                                                       "priority": "0"}),
               ("torrents/filePrio", {"hash": H1, "id": "1", "priority": "3"}),
               ("torrents/addTags", {"hashes": H1, "tags": "a,b,c,d,e,f"}),
               ("torrents/addTags", {"hashes": H1, "tags": "bad\ntag"}),
               ("torrents/addTags", {"hashes": "ZZ", "tags": "x"}),
               ("torrents/delete", {"hashes": 1, "deleteFiles": "false"})]
        for path, params in bad:
            self.assertTrue(T.qbit_write_refusal(path, params, 20), (path, params))

    def test_cap(self):
        hs = "|".join(f"{i:040x}" for i in range(3))
        self.assertIn("more torrents", T.qbit_write_refusal("torrents/delete", {"hashes": hs, "deleteFiles": "false"}, 2))
        hs = "|".join(f"{i:040x}" for i in range(101))
        self.assertIn("more torrents", T.qbit_write_refusal("torrents/delete", {"hashes": hs, "deleteFiles": "false"},
                                                            1000))     # the hard max holds whatever the cap says

    def test_reads_stay_read_only(self):
        qb = qb_client(FakeQbHttp())
        for p in ("torrents/delete", "torrents/addTags", "torrents/recheck"):
            with self.assertRaises(PermissionError):
                qb.get(p)


class Writer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.jpath = os.path.join(self.tmp, "journals", "actions-20261208.jsonl")

    def test_journal_before_send_and_no_cookie_or_password(self):
        fake = FakeQbHttp()
        fake.journal_path = self.jpath
        w = T.QbitWriter(qb_client(fake), T._ActJournal(self.jpath, "test"), 20)
        w.write("torrents/addTags", {"hashes": H1, "tags": "obsolete"}, T.qbit_summary(tor(H1)))
        self.assertEqual(fake.journal_at_send, [["attempt"]])           # journaled before the request went out
        self.assertEqual(fake.posts[0][2], f"SID={SID}")                # the cookie is used
        with open(self.jpath) as fh:
            text = fh.read()
        self.assertNotIn(SID, text)
        self.assertNotIn(PW, text)
        rows = [json.loads(x) for x in text.splitlines()]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["qbit"]["tracker"], "tracker.example.org")
        self.assertEqual(set(rows[0]["qbit"]), {"hash", "name", "category", "tracker", "size"})

    def test_refused_shape_sends_and_journals_nothing(self):
        fake = FakeQbHttp()
        w = T.QbitWriter(qb_client(fake), T._ActJournal(self.jpath, "test"), 20)
        with self.assertRaises(PermissionError):
            w.write("torrents/setCategory", {"hashes": H1, "category": "x"}, {})
        self.assertEqual(fake.posts, [])
        self.assertFalse(os.path.exists(self.jpath))

    def test_error_is_journaled(self):
        fake = FakeQbHttp(fail_write=409)
        w = T.QbitWriter(qb_client(fake, user=False), T._ActJournal(self.jpath, "test"), 20)
        with self.assertRaises(T.QbitError):
            w.write("torrents/recheck", {"hashes": H1}, T.qbit_summary(tor(H1)))
        with open(self.jpath) as fh:
            self.assertEqual([json.loads(x)["phase"] for x in fh], ["attempt", "error"])


class Rules(unittest.TestCase):
    def test_share_goal(self):
        glob = {"ratio": 2.0, "minutes": None}
        self.assertEqual(T.qbit_share_goal(tor(H1), glob), (2.0, None))                  # -2: the global one
        self.assertEqual(T.qbit_share_goal(tor(H1, ratio_limit=1.0), glob), (1.0, None))
        self.assertEqual(T.qbit_share_goal(tor(H1, ratio_limit=-1), glob), (None, None))  # the torrent says none
        self.assertEqual(T.qbit_share_goal(tor(H1, max_ratio=3.0, seeding_time_limit=60), glob), (3.0, 60))
        self.assertEqual(T.qbit_seed_done(tor(H1), glob), "")
        self.assertIn("ratio", T.qbit_seed_done(tor(H1, ratio=1.0), glob))
        self.assertIn("no seed goal", T.qbit_seed_done(tor(H1), {}))
        self.assertEqual(T.qbit_seed_done(tor(H1, ratio=0, seeding_time_limit=30, seeding_time=1800), {}), "")
        self.assertEqual(T.qbit_seed_done(tor(H1, progress=0.5), glob), "not finished")

    def test_skip_ids(self):
        files = [{"index": 0, "name": "Movie/Movie.mkv", "size": 4e9, "priority": 1},
                 {"index": 1, "name": "Movie/Sample/movie-sample.mkv", "size": 50e6, "priority": 1},
                 {"index": 2, "name": "Movie/movie.nfo", "size": 1e3, "priority": 1},
                 {"index": 3, "name": "Movie/Screens/1.png", "size": 1e5, "priority": 6},
                 {"index": 4, "name": "Movie/old.txt", "size": 1e3, "priority": 0}]
        self.assertEqual(T.qbit_skip_ids(files, T.QBIT_SKIP_PATTERNS),
                         [(1, 1, "Movie/Sample/movie-sample.mkv"), (2, 1, "Movie/movie.nfo"), (3, 6, "Movie/Screens/1.png")])
        # a big video whose name says "sample" is never skipped, and never every wanted file
        big = [{"index": 0, "name": "The Sample (2020)/The.Sample.2020.mkv", "size": 4e9, "priority": 1}]
        self.assertEqual(T.qbit_skip_ids(big, T.QBIT_SKIP_PATTERNS), [])
        only = [{"index": 0, "name": "x.nfo", "size": 10, "priority": 1}]
        self.assertEqual(T.qbit_skip_ids(only, T.QBIT_SKIP_PATTERNS), [])

    def test_conf_off_by_default(self):
        m = model(qbit={"url": "http://qb:8080"})
        self.assertFalse(T.qbit_writes_conf(m)["enabled"])
        m.c["qbit_writes"] = {"enabled": True}
        self.assertTrue(T.qbit_writes_conf(m)["enabled"])
        self.assertEqual(T.qbit_writes_conf(m)["max_per_confirm"], 20)
        self.assertFalse(T.qbit_writes_conf({"qbit_writes": {"enabled": True}})["enabled"])     # no qbit block
        self.assertIn("qbit_writes.max_per_confirm", " ".join(T.qbit_writes_conf_errors(
            {"qbit_writes": {"max_per_confirm": 101}})))
        self.assertTrue(T.qbit_writes_conf_errors({"qbit_writes": {"enabled": "yes"}}))
        self.assertTrue(T.qbit_writes_conf_errors({"qbit_writes": {"delete_all": True}}))


class Act(unittest.TestCase):
    """act_qbit end to end against a fake qBittorrent and real folders"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tdir = os.path.join(self.tmp, "torrents")
        self.lib = os.path.join(self.tmp, "movies")
        os.makedirs(self.tdir)
        os.makedirs(self.lib)
        self.m = model(qbit={"url": "http://qb:8080", "user_env": "QBU", "pass_env": "QBP",
                             "path_map": {"/data/torrents": self.tdir}},
                       qbit_writes={"enabled": True, "max_per_confirm": 3},
                       storage={"path_map": {"/movies": self.lib}})
        self.m.c["instances"] = {"radarr": dict(self.m.c["instances"]["radarr"])}
        self.arr = FakeArr()
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.jpath = os.path.join(self.m.state_dir, "journals", "actions-20261208.jsonl")
        self.fake = FakeQbHttp(prefs={"max_ratio_enabled": True, "max_ratio": 2.0, "save_path": "/data/torrents"})
        self.qb = qb_client(self.fake)
        self.out = []

    def payload(self, name, link_to_lib=False):
        p = os.path.join(self.tdir, name)
        with open(p, "w") as fh:
            fh.write("x" * 100)
        if link_to_lib:
            os.link(p, os.path.join(self.lib, name))
        return p

    def snap(self, *ts):
        return {"configured": True, "ok": True, "torrents": {t["hash"]: t for t in ts}, "clients": {"qbit": self.qb},
                "path_maps": {"qbit": {"/data/torrents": self.tdir}}, "torrent_roots": [], "label": "qBittorrent",
                "arr_clients": {}}

    def act(self, do, target, snap, **kw):
        said = "d" if do in T.QBIT_DANGER_ACTIONS and not kw.get("preview") else None      # as the confirm page always sends it
        args = argparse.Namespace(do=do, target=target, preview=kw.pop("preview", False),
                                  understood=kw.pop("understood", False), keep_files=kw.pop("keep_files", said))
        return T.act_qbit(self.m, args, self.jpath, lambda **r: self.out.append(r), snap=snap,
                          clients=kw.pop("clients", {"radarr": (self.arr, "radarr", "6")}))

    def journal(self):
        with open(self.jpath) as fh:
            return [json.loads(x) for x in fh]

    def test_off_by_default(self):
        self.m.c.pop("qbit_writes")
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", H1, self.snap(tor(H1)))
        self.assertEqual(self.fake.posts, [])

    def test_remove_done_with_files_only_when_nothing_else_uses_them(self):
        self.payload("T aaaa")                                       # alone: may go with its files
        self.payload("T bbbb", link_to_lib=True)                    # imported (hardlinked): files stay
        self.payload("T cccc")                                       # cross-seeded by H4 (same content path)
        ts = [tor(H1), tor(H2, name="T bbbb", content_path="/data/torrents/T bbbb"), tor(H3, name="T cccc"),
              tor(H4, name="T cccc x", content_path="/data/torrents/T cccc", ratio=0.1)]
        snap = self.snap(*ts)
        self.act("qbit-remove-done-files", f"{H1},{H2},{H3}", snap, preview=True)
        rows = {r["hash"]: r for r in self.out[-1]["preview"]["rows"]}
        self.assertTrue(rows[H1]["delete_files"])
        self.assertFalse(rows[H2]["delete_files"])
        self.assertIn("hardlinked", rows[H2]["why"])
        self.assertFalse(rows[H3]["delete_files"])
        self.assertIn("cross-seeded", rows[H3]["why"])
        self.assertEqual(self.fake.posts, [])                       # a preview sends nothing
        with self.assertRaises(T.Abort):                            # the danger confirm's tick box
            self.act("qbit-remove-done-files", f"{H1},{H2},{H3}", snap)
        self.assertEqual(self.fake.posts, [])
        self.act("qbit-remove-done-files", f"{H1},{H2},{H3}", snap, understood=True)
        sent = {p[1]["hashes"]: p[1]["deleteFiles"] for p in self.fake.posts}
        self.assertEqual(sent, {H1: "true", H2: "false", H3: "false"})
        j = self.journal()
        self.assertEqual([r["phase"] for r in j], ["attempt", "ok"] * 3)
        self.assertNotIn(SID, json.dumps(j))
        self.assertNotIn(PW, json.dumps(j))

    def test_a_remove_with_no_clear_answer_is_never_called_not_sent(self):
        """1.1.8: the first torrent's delete went out and a proxy answered 504; the second was never sent"""
        for h in (H1, H2):
            self.payload(f"T {h[:4]}")
        for code, said, not_sent in ((504, True, 1), (409, False, 2)):
            self.fake.fail_write = code
            self.fake.posts.clear()
            self.act("qbit-remove-done-files", f"{H1},{H2}", self.snap(tor(H1), tor(H2)), understood=True)
            res = self.out[-1]
            self.assertEqual((res["ok"], len(self.fake.posts)), (False, 1))
            self.assertIn(f"{not_sent} torrent{'s' if not_sent > 1 else ''} not sent", res["message"])
            self.assertEqual("T aaaa may or may not have been removed: look in qBittorrent. If it was removed, its files "
                             "are deleted too" in res["message"], said, res["message"])
        self.act("qbit-recheck", H1, self.snap(tor(H1)))
        self.assertNotIn("may or may not", self.out[-1]["message"])

    def test_remove_done_refuses_not_done_and_queued(self):
        snap = self.snap(tor(H1, ratio=0.5), tor(H2))

        class Arr:
            def get(self, path):
                return {"records": [{"downloadId": H2.upper()}], "totalRecords": 1}
        with self.assertRaises(T.Abort):
            self.act("qbit-remove-done", f"{H1},{H2}", snap, clients={"radarr": (Arr(), "radarr", "6")})
        self.assertEqual(self.fake.posts, [])

        class Down:
            def get(self, path):
                raise RuntimeError("down")
        with self.assertRaises(T.Abort):                            # an arr's queue unknown: fail closed
            self.act("qbit-remove-done", H2, snap, clients={"radarr": (Down(), "radarr", "6")})

    def test_remove_unregistered(self):
        self.fake.trackers = {H1: [{"url": "https://t/announce", "status": 4, "msg": "Unregistered torrent"}],
                              H2: [{"url": "https://t/announce", "status": 2, "msg": ""}]}
        snap = self.snap(tor(H1), tor(H2))
        with self.assertRaises(T.Abort):            # first seen now: waits qbit_writes.unregistered_wait_hours
            self.act("qbit-remove-unreg", f"{H1},{H2}", snap)
        self.assertEqual(self.fake.posts, [])
        T.write_json_atomic(T.state_path(self.m, T.QBIT_UNREG_SEEN), {H1: int(time.time()) - 25 * 3600})
        self.act("qbit-remove-unreg", f"{H1},{H2}", snap)
        self.assertEqual([p[1] for p in self.fake.posts], [{"hashes": H1, "deleteFiles": "false"}])
        self.assertIn("1 left alone", self.out[-1]["message"])

    UNREG = [{"url": "https://t.example/announce", "status": 4, "msg": "Unregistered torrent"}]
    WORKS = [{"url": "https://t.example/announce", "status": 2, "msg": ""}]

    def idle(self, n):
        """n seeding torrents nobody downloads from, as qBittorrent 5.1 shows them: the tracker is always named"""
        hs = [f"{i:040x}" for i in range(1, n + 1)]
        self.fake.trackers = {h: self.WORKS for h in hs}
        return hs, [tor(h, tracker="https://t.example/announce") for h in hs]

    def test_unregistered_ones_are_found_among_many_idle_torrents(self):
        hs, ts = self.idle(12)
        bad = hs[9]
        self.fake.trackers[bad] = self.UNREG
        def scan(**kw):
            return T.qbit_unreg_scan(self.snap(*ts), self.qb, lookups=5, seen=T.qbit_unreg_load(self.m), **kw)
        # the reads go on where the last run stopped, so every torrent gets its turn
        runs = []
        for _ in range(3):
            s = scan()
            T.qbit_unreg_seen(self.m, s)
            runs.append(list(s["unreg"]))
        self.assertEqual(runs[:2], [[], [bad]])
        self.assertEqual(runs[2], [bad])                              # and one seen before is read every run
        os.remove(T.state_path(self.m, T.QBIT_UNREG_SEEN))
        self.assertEqual(list(scan(named=[bad])["unreg"]), [bad])     # a button's own torrents always are

    def test_the_client_says_whose_tracker_fails(self):
        # qBittorrent 5.2+ (sync/maindata): only those are read, whatever their state
        hs, ts = self.idle(3)
        self.fake.trackers[hs[2]] = self.UNREG
        ts[2]["state"] = "uploading"
        snap = self.snap(*ts)
        with mock.patch.object(self.qb, "get", wraps=self.qb.get) as get:
            get.side_effect = lambda p, **kw: {"torrents": {h: {"has_tracker_error": h == hs[2],
                                                               "has_other_announce_error": False} for h in hs}} \
                if p == "sync/maindata" else mock.DEFAULT
            s = T.qbit_unreg_scan(snap, self.qb)
            self.assertEqual([c.kwargs["hash"] for c in get.call_args_list if c.args[0] == "torrents/trackers"], [hs[2]])
        self.assertEqual((list(s["unreg"]), s["complete"]), ([hs[2]], True))

    def test_a_tracker_that_worked_again_starts_the_wait_over(self):
        hs, ts = self.idle(6)
        old = int(time.time()) - 25 * 3600
        T.write_json_atomic(T.state_path(self.m, T.QBIT_UNREG_SEEN), {hs[0]: old})
        s = T.qbit_unreg_scan(self.snap(*ts), self.qb, lookups=2, seen=T.qbit_unreg_load(self.m))
        self.assertFalse(s["complete"])                               # some weren't read, this one was
        self.assertNotIn(hs[0], T.qbit_unreg_seen(self.m, s))
        # one whose trackers can't be read keeps its time
        T.write_json_atomic(T.state_path(self.m, T.QBIT_UNREG_SEEN), {hs[0]: old})
        with mock.patch.object(self.qb, "get", side_effect=T.QbitError("down")):
            s = T.qbit_unreg_scan(self.snap(*ts), self.qb, seen=T.qbit_unreg_load(self.m))
        self.assertEqual(T.qbit_unreg_seen(self.m, s), {hs[0]: old})

    def test_an_unregistered_torrent_is_not_a_working_one(self):
        hs, ts = self.idle(5)
        for h in hs[:2]:
            self.fake.trackers[h] = self.UNREG
        s = T.qbit_unreg_scan(self.snap(*ts), self.qb)
        self.assertEqual(s["hosts"]["t.example"], {"unreg": 2, "working": 3, "unknown": 0})
        self.assertIn("2 of 5", T.qbit_unreg_outages(s, 0.3)["t.example"])

    def test_caps(self):
        snap = self.snap(tor(H1), tor(H2), tor(H3), tor(H4))
        with self.assertRaises(T.Abort):
            self.act("qbit-tag-obsolete", ",".join((H1, H2, H3, H4)), snap)       # max_per_confirm 3
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", f"{H1},{H2}", snap)                           # recheck: one torrent
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", "all", snap)
        self.assertEqual(self.fake.posts, [])

    def test_recheck_one(self):
        self.act("qbit-recheck", H1, self.snap(tor(H1)))
        self.assertEqual(self.fake.posts[0][:2], ("torrents/recheck", {"hashes": H1}))

    def test_tags_and_undo(self):
        self.payload("T aaaa")
        snap = self.snap(tor(H1), tor(H2, tags="tracker.example.org"))
        self.act("qbit-tag-tracker", f"{H1},{H2}", snap)
        self.assertEqual([p[1] for p in self.fake.posts], [{"hashes": H1, "tags": "tracker.example.org"}])
        batch = self.out[-1]["batch"]
        self.act("qbit-undo", batch, snap, preview=True)
        self.assertEqual(len(self.fake.posts), 1)
        self.act("qbit-undo", batch, snap)
        self.assertEqual(self.fake.posts[-1][:2], ("torrents/removeTags", {"hashes": H1, "tags": "tracker.example.org"}))
        with self.assertRaises(T.Abort):
            self.act("qbit-undo", batch, snap)                                    # once
        # obsolete: no library link
        self.act("qbit-tag-obsolete", H1, snap)
        self.assertEqual(self.fake.posts[-1][1], {"hashes": H1, "tags": "obsolete"})

    def test_an_undo_with_no_clear_answer_says_so(self):
        self.act("qbit-tag-tracker", H1, self.snap(tor(H1)))
        batch, said = self.out[-1]["batch"], "T aaaa (no clear answer, so it may be undone: "
        for code, unsure in ((504, True), (409, False)):
            self.fake.fail_write = code
            self.act("qbit-undo", batch, self.snap(tor(H1)))
            self.assertFalse(self.out[-1]["ok"])
            self.assertEqual(said in self.out[-1]["message"], unsure, self.out[-1]["message"])

    def test_an_undo_that_stops_half_way_can_go_on(self):
        snap = self.snap(tor(H1), tor(H2), tor(H3))
        self.act("qbit-tag-tracker", f"{H1},{H2},{H3}", snap)
        batch, n, write = self.out[-1]["batch"], len(self.fake.posts), T.QbitWriter.write

        def flaky(w, path, params, *a, **kw):
            if params["hashes"] == H2:
                raise T.QbitError("no answer")
            return write(w, path, params, *a, **kw)
        with mock.patch.object(T.QbitWriter, "write", flaky):
            self.act("qbit-undo", batch, snap)
        self.assertEqual([p[1]["hashes"] for p in self.fake.posts[n:]], [H1, H3])      # the others still go
        self.assertFalse(self.out[-1]["ok"])
        self.assertIn("T bbbb (no answer)", self.out[-1]["message"])
        svc = S.Service.__new__(S.Service)
        svc.clock = T.now
        jdir = os.path.dirname(self.jpath)
        self.assertEqual([r["hash"] for r in svc._undo_batches(jdir, "qbit", 14)[batch]], [H2])     # still offered
        self.act("qbit-undo", batch, snap)
        self.assertEqual([p[1]["hashes"] for p in self.fake.posts[n + 2:]], [H2])
        self.assertTrue(self.out[-1]["ok"])
        self.assertNotIn(batch, svc._undo_batches(jdir, "qbit", 14))
        with self.assertRaises(T.Abort):
            self.act("qbit-undo", batch, snap)

    def test_an_undo_of_two_writes_is_done_only_after_both(self):
        self.fake.files = {H1: [{"index": 0, "name": "M/M.mkv", "size": 4e9, "priority": 1},
                                {"index": 1, "name": "M/M.nfo", "size": 10, "priority": 1},
                                {"index": 2, "name": "M/sample.mkv", "size": 10, "priority": 6}]}
        snap = self.snap(tor(H1, progress=0.4))
        self.act("qbit-skip-files", H1, snap)
        batch, write = self.out[-1]["batch"], T.QbitWriter.write

        def flaky(w, path, params, *a, **kw):
            if params["priority"] == "6":
                raise T.QbitError("no answer")
            return write(w, path, params, *a, **kw)
        with mock.patch.object(T.QbitWriter, "write", flaky):
            self.act("qbit-undo", batch, snap)
        self.act("qbit-undo", batch, snap)
        self.assertEqual(self.fake.posts[-1][1], {"hash": H1, "id": "2", "priority": "6"})

    def test_obsolete_needs_no_library_link(self):
        self.payload("T aaaa", link_to_lib=True)
        with self.assertRaises(T.Abort):
            self.act("qbit-tag-obsolete", H1, self.snap(tor(H1)))

    def test_skip_files_and_undo(self):
        self.fake.files = {H1: [{"index": 0, "name": "M/M.mkv", "size": 4e9, "priority": 1},
                                {"index": 1, "name": "M/M.nfo", "size": 10, "priority": 1},
                                {"index": 2, "name": "M/sample.mkv", "size": 10, "priority": 6}]}
        snap = self.snap(tor(H1, progress=0.4))
        self.act("qbit-skip-files", H1, snap)
        self.assertEqual(self.fake.posts[-1][1], {"hash": H1, "id": "1|2", "priority": "0"})
        self.act("qbit-undo", self.out[-1]["batch"], snap)
        self.assertEqual([p[1] for p in self.fake.posts[-2:]],
                         [{"hash": H1, "id": "1", "priority": "1"}, {"hash": H1, "id": "2", "priority": "6"}])

    def test_other_clients_are_never_written(self):
        snap = self.snap(tor(H1, client_kind="transmission"))
        with self.assertRaises(T.Abort):
            self.act("qbit-recheck", H1, snap)
        self.assertEqual(self.fake.posts, [])


class Candidates(Act):
    def test_listed_for_the_page(self):
        self.payload("T aaaa")
        self.fake.trackers = {H2: [{"url": "https://t/announce", "status": 4, "msg": "torrent not found"}]}
        self.fake.files = {H2: [{"index": 0, "name": "T bbbb/b.mkv", "size": 5, "priority": 1}]}      # not here, and no file of H1's
        snap = self.snap(tor(H1), tor(H2, state="stalledUP", ratio=0.1, name="T bbbb",
                                       content_path="/data/torrents/T bbbb"))
        cl = {"radarr": (self.arr, "radarr", "6")}
        T.write_json_atomic(T.state_path(self.m, T.QBIT_UNREG_SEEN), {H2: int(time.time()) - 25 * 3600})
        c = T.qbit_candidates(snap, cl, T.qbit_writes_conf(self.m), lib=T.qbit_library_guard(self.m, cl, snap, False),
                              model=self.m)
        self.assertEqual([r["hash"] for r in c["done_seeding"]], [H1])
        self.assertTrue(c["done_seeding"][0]["files_ok"])
        self.assertEqual([r["hash"] for r in c["unregistered"]], [H2])
        self.assertEqual({r["hash"] for r in c["tag_tracker"]}, {H1, H2})


class Page(SC.Page):
    def setup_qbit(self, on=True):
        self.svc.cfg["qbit"] = {"url": "http://qb:8080"}
        if on:
            self.svc.cfg["qbit_writes"] = {"enabled": True, "max_per_confirm": 2}

    def test_off_refused_and_targets_checked(self):
        self.start()
        self.setup_qbit(on=False)
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "qbit-recheck", "target": H1})
        self.setup_qbit()
        self.assertEqual(self.svc.act_args({"do": "qbit-recheck", "target": H1})[0],
                         ["act", "--do=qbit-recheck", f"--target={H1}"])
        for t in (f"{H1},{H2}", "all", "x", ""):
            with self.assertRaises(ValueError):
                self.svc.act_args({"do": "qbit-recheck", "target": t})
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "qbit-tag-obsolete", "target": f"{H1},{H2},{H3}"})     # max_per_confirm 2
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "qbit-undo", "target": "../x"})

    def test_files_need_the_danger_confirm_and_tick_box(self):
        self.start()
        self.setup_qbit()
        ck = self.set_password()
        ran = []

        def run(args, timeout):
            ran.append(args)
            out = {"ok": True, "preview": {"rows": [{"hash": H1, "name": "Movie", "ok": True, "delete_files": True,
                                                     "category": "radarr", "tracker": "t", "size": 4e9}]}} \
                if "--preview" in args else {"ok": True, "message": "done"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run
        form = {"do": "qbit-remove-done-files", "target": H1, "back": "/fix?area=torrents"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("deleted for good", page)
        self.assertIn("name=understood value=1 required", page)
        self.assertIn("class='danger'", page)
        self.assertIn("files <b>deleted</b>", page)
        n = len(ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(ran), n)                              # refused without the tick: nothing ran
        # 1.2.8 (press-1): a confirm page from before the update says nothing about the files: refused, nothing ran
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", understood="1"))
        self.assertIn("error=", h["Location"])
        self.assertIn("Reload the page it came from", str(self.svc.flash[h["Location"].split("error=")[1][:12]]))
        self.assertEqual(len(ran), n)
        self.assertRegex(page, "name='?keep'? value='?d'?[ >]")
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", understood="1", keep="d"))
        self.assertIn("msg=", h["Location"])
        self.assertEqual(ran[-1][-5:], ["act", "--do=qbit-remove-done-files", f"--target={H1}", "--keep-files=d", "--understood"])

    def test_a_press_that_does_not_say_which_files_stay(self):
        """1.2.8 (press-1): the command itself refuses it too, before anything is read; a dry run needs no word"""
        a = Act("test_off_by_default")
        a.setUp()
        self.addCleanup(a.doCleanups)
        a.payload("T aaaa")
        a.act("qbit-remove-done-files", H1, a.snap(tor(H1)), preview=True)
        for none in (None, ""):
            with self.assertRaises(T.Abort) as e:
                a.act("qbit-remove-done-files", H1, a.snap(tor(H1)), understood=True, keep_files=none)
            self.assertIn("nothing was sent", str(e.exception))
        self.assertEqual(a.fake.posts, [])
        a.act("qbit-remove-done-files", H1, a.snap(tor(H1)), understood=True, keep_files="d")
        self.assertEqual([p[1]["deleteFiles"] for p in a.fake.posts], ["true"])

    def test_from_the_page_to_the_delete_files_it_said_stay_are_kept(self):
        """1.2.8 (confirms-1, -9): the confirm's own fields, posted to the real removal. By the press nothing holds the second
        torrent's files any more: the page said they stay, so only the torrent goes"""
        self.start()
        self.setup_qbit()
        ck = self.set_password()
        a = Act("test_off_by_default")
        a.setUp()
        self.addCleanup(a.doCleanups)
        a.payload("T aaaa")
        kept = a.payload("T bbbb", link_to_lib=True)

        def run(args, timeout):
            o = T.cli_parser().parse_args(args[args.index("act"):])
            a.act(o.do, o.target, a.snap(tor(H1), tor(H2, name="T bbbb", content_path="/data/torrents/T bbbb")),
                  preview=o.preview, understood=o.understood, keep_files=o.keep_files)
            return subprocess.CompletedProcess(args, 0, json.dumps(a.out[-1]) + "\n", "")
        self.svc.act_runner = run
        page = self.req("POST", "/act", self.html(ck), {"do": "qbit-remove-done-files", "target": f"{H1},{H2}",
                                                        "back": "/fix?area=torrents"})[1].decode()
        self.assertIn("Remove 2 torrents, delete the files of 1", page)
        self.assertIn("removed, files kept (hardlinked into the library", page)
        form = dict(re.findall(r"name='?([a-z]+)'? value='([^']*)'", page.split("<form", 1)[1]), confirmed="1", understood="1")
        self.assertEqual((form["target"], form["keep"]), (f"{H1},{H2}", "d," + H2[:12]))
        os.remove(os.path.join(a.lib, "T bbbb"))                    # its copy in the library is gone: this one is the last
        self.assertEqual(os.stat(kept).st_nlink, 1)
        code, _, h = self.req("POST", "/act", self.html(ck), form)
        self.assertIn("msg=", h["Location"])
        self.assertEqual({p[1]["hashes"]: p[1]["deleteFiles"] for p in a.fake.posts}, {H1: "true", H2: "false"})
        self.assertIn("1 kept its files because the confirm page said they stay", a.out[-1]["message"])

    def test_what_the_page_says_stays_is_checked(self):
        self.start()
        self.setup_qbit()
        both = {"do": "qbit-remove-done-files", "target": f"{H1},{H2}"}
        self.assertEqual(self.svc.act_args(dict(both, keep="d," + H2[:12]))[0][-1], f"--keep-files=d,{H2[:12]}")
        for bad in ("b", "1", H2, H2[:12], "d," + H2, "q,d", "d,", f"d,{H2[:12]},", f"d,{H2[:12]}\n", f"d,{H2[:12]} --x"):
            with self.assertRaises(ValueError, msg=bad):
                self.svc.act_args(dict(both, keep=bad))
        for do, raw in (("qbit-remove-done", "d," + H2[:12]), ("qbit-remove-done-files", "d," + H3[:12]), ("qbit-remove-done-files", "b"),
                        ("qbit-remove-done-files", H2[:12])):
            with self.assertRaises(T.Abort, msg=(do, raw)):
                T.qbit_keep_as_said(raw, do, [H1, H2])
        self.assertEqual(T.qbit_keep_as_said(None, "qbit-remove-done", [H1]), ())

    def test_torrent_only_removal_has_no_tick_box(self):
        self.start()
        self.setup_qbit()
        ck = self.set_password()
        self.svc.act_runner = lambda args, t: subprocess.CompletedProcess(args, 0, json.dumps(
            {"ok": True, "preview": {"rows": []}} if "--preview" in args else {"ok": True, "message": "ok"}) + "\n", "")
        page = self.req("POST", "/act", self.html(ck), {"do": "qbit-remove-done", "target": H1,
                                                        "back": "/fix?area=torrents"})[1].decode()
        self.assertNotIn("name=understood", page)
        self.assertIn("The downloaded files stay on the disk", page)

    def test_never_scheduled_or_run_now(self):
        for j, args in S.JOB_ARGS.items():
            self.assertFalse(any(a.startswith("--do=qbit") for a in args), j)
        for a in T.QBIT_ACTIONS + T.QUARANTINE_ACTIONS:
            self.assertNotIn(a, S.RUN_NOW)
            self.assertIn(a, S.CONFIRM_ACTS)
        self.assertEqual(set(T.CLIENT_DANGER_ACTIONS) - set(T.DANGER_ACTIONS), set())


class ToFix(SC.Page):
    def test_rows_and_buttons_from_torrent_audit(self):
        self.start()
        self.svc.cfg["qbit"] = {"url": "http://qb:8080"}
        rep = {"orphans": [], "qbit_candidates": {
            "done_seeding": [dict(T.qbit_summary(tor(H1)), files_ok=True), dict(T.qbit_summary(tor(H2)), files_ok=False)],
            "unregistered": [dict(T.qbit_summary(tor(H3)), files_ok=False, message="Unregistered torrent")],
            "skip_files": [], "tag_tracker": [], "obsolete": []}}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.svc.state_dir, "torrent-audit.json"), rep)
        items = [i for i in self.svc.fix_items() if i["area"] == "torrents"]
        self.assertEqual(len(items), 2)
        self.assertTrue(all(not i.get("acts") for i in items))       # writes off: no buttons
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        items = {i["id"]: i for i in self.svc.fix_items() if i["area"] == "torrents"}
        acts = items["torrents:-:done"]["acts"]
        self.assertEqual([a["do"] for a in acts], ["qbit-remove-done", "qbit-remove-done-files"])
        self.assertEqual(acts[0]["target"], f"{H1},{H2}")
        self.assertEqual(acts[1]["target"], H1)                       # only the one whose files may go
        self.assertEqual([a["do"] for a in next(i for k, i in items.items() if k.endswith(f":unreg:{H3}"))["acts"]],
                         ["qbit-recheck", "qbit-remove-unreg"])

    def test_a_file_left_behind_is_never_to_be_deleted_by_hand(self):
        """1.2.10 (K1): the button refuses what the row used to send to a delete by hand"""
        self.start()
        self.svc.cfg["quarantine"] = {"enabled": True}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        path = os.path.join(self.svc.state_dir, "torrent-audit.json")
        one = {"path": "/m/torrents/Rare.1999.mkv", "gb": 1, "age_days": 9, "file": True}
        named = "Radarr also sends torrents to Deluge, which isn't set up here"
        for more, doubt, end, acts in (({}, "", "first, then quarantine it: that can be undone.", True), ({"file": False}, "", "first.", False),
                                       ({"hardlinked": True}, "", "first.", False), ({}, named, "first.", False)):
            I.wjson(path, {"orphans": [dict(one, **more)], "orphans_doubt": doubt})
            row = next(i for i in self.svc.fix_items() if ":orphan:" in i["id"])
            self.assertEqual(row["fix"], "It may be left behind by a removed torrent. Check your torrent clients " + end)
            self.assertEqual((bool(row.get("acts")), named in row["detail"]), (acts, bool(doubt)))
        I.wjson(path, {"orphans": [], "orphans_untold": "Deluge's file lists couldn't be read"})
        row = next(i for i in self.svc.fix_items() if i["id"].endswith("orphans-untold"))
        self.assertTrue(row["info"])
        self.assertIn("Check that Deluge answers", row["fix"])
        self.assertIn("Deluge's file lists couldn't be read", row["detail"])
        I.wjson(path, {"orphans": [], "orphans_untold": "Deluge has no file list for Quarry Lane", "orphans_untold_torrent": "Quarry Lane"})
        row = next(i for i in self.svc.fix_items() if i["id"].endswith("orphans-untold"))
        self.assertIn("Look at that torrent in Deluge", row["fix"])

    def test_a_button_that_did_only_a_part_says_what_it_did(self):
        """1.2.10 (M1): "ok": false with a message is the tool's own answer, not a broken one. The owner has to know that a file
        was deleted, and which torrents were changed"""
        self.start()
        for f, said in (({"do": "quarantine-undo", "target": "q20261201120000ab12"}, "Nothing was moved back from the quarantine; not moved: a.mkv"),
                        ({"do": "qbit-recheck", "target": H3}, "qBittorrent: stopped at Quarry Lane (timed out): 1 torrent done before it. Undo id: qa1")):
            for answer, garbled in (({"ok": False, "message": said}, False), ({"ok": False}, True), ({"ok": False, "message": 5}, True), ([], True)):
                self.svc.act_at.clear()
                self.svc.act_runner = lambda args, t, a=answer, **kw: subprocess.CompletedProcess(args, 0, json.dumps(a) + "\n", "")
                with mock.patch.object(self.svc, "act_args", lambda f: (["act", f["do"]], f["do"])), \
                        mock.patch.object(self.svc, "recheck_after") as again, self.assertRaises(RuntimeError) as e:
                    self.svc.act(dict(f, understood="1", keep="files"))
                self.assertEqual([c.kwargs["refs"] for c in again.call_args_list], [] if garbled else [[]])  # checked, never "Fixed"
                shown = S.act_error_words(f, e.exception)
                self.assertEqual("couldn't read from its own tool" in shown, garbled, shown)
                self.assertEqual(said in shown, not garbled, shown)


if __name__ == "__main__":
    unittest.main()
