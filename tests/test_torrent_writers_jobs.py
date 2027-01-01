"""The torrent writers and jobs: an rTorrent label Undo writes back the exact stored form, a torrent in two
clients keeps both copies' files in the cross-seed and quarantine checks, the arrs' own seed-goal rule per client
(Radarr's TransmissionBase.cs / Deluge.cs / RTorrent.cs), mover-pause and space-pause when one held client can't be
read, rTorrent's erase check on the confirm page and a press that stops part way, cache_map outside a client's paths,
the resume messages naming each client, and an Undo to a label outside qBittorrent's category pattern. Offline.
Run: python3 -m unittest discover -s tests -v"""
import argparse, io, json, os, shutil, sys, tempfile, time, unittest, xmlrpc.client
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_dl_writes as W  # noqa: E402
import test_mover_pause as G  # noqa: E402
import test_qbit_writes as QW  # noqa: E402

H1, H2, H3 = W.H1, W.H2, W.H3
DT = G.DT


class _Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


# ----------------------------------------------------------------- 1-1 rTorrent: a label stored in two forms
class FakeRtForms(W.FakeRt):
    """three torrents with one label: two store it URL-encoded (ruTorrent), one plain (the arr)"""

    def __init__(self):
        super().__init__(labels=("a", "b", "c"))
        self.raws = {"a": "radarr%20seeding", "b": "radarr%20seeding", "c": "radarr seeding"}


class RtLabelForms(_Tmp):
    def test_undo_writes_the_rarer_stored_form_as_is(self):
        f = FakeRtForms()
        w = T.RTorrentWriter(W.rt_client(f), W.journal(self.tmp), 20, category_ok=True)
        w.write("torrents/setCategory", {"hashes": f"{2:040x}", "category": "radarr seeding"}, {})
        self.assertEqual(f.writes[-1], ("d.custom1.set", (f"{2:040X}", "radarr seeding")))
        w.write("torrents/setCategory", {"hashes": f"{2:040x}", "category": "radarr%20seeding"}, {})
        self.assertEqual(f.writes[-1], ("d.custom1.set", (f"{2:040X}", "radarr%20seeding")))
        with self.assertRaises(T.QbitError):                  # never a label no torrent has
            w.write("torrents/setCategory", {"hashes": f"{2:040x}", "category": "radarr%20other"}, {})


# ----------------------------------------------------------------- 1-2 the erase settings can't be read
class FakeRtFault(W.FakeRt):
    def __init__(self, method):
        super().__init__()
        self.fault = method

    def __call__(self, req):
        _, method = xmlrpc.client.loads(req.data)
        if method == self.fault:
            return DL.FakeResp(xmlrpc.client.dumps(xmlrpc.client.Fault(-506, "Method not defined"),
                                                   methodresponse=True).encode())
        return super().__call__(req)


class RtEraseUnreadable(_Tmp):
    def test_a_fault_on_either_read_refuses_the_erase(self):
        for m in ("d.custom5", "method.get"):
            f = FakeRtFault(m)
            w = T.RTorrentWriter(W.rt_client(f), W.journal(self.tmp), 20)
            with self.assertRaises(T.QbitError) as e:
                w.write("torrents/delete", {"hashes": H1, "deleteFiles": "false"}, {})
            self.assertIn("can't be read", str(e.exception), m)
            self.assertEqual(f.writes, [], m)


# ----------------------------------------------------------------- 1-4 Transmission: only the one tag changes
class _OddList(list):
    def __contains__(self, x):                                 # says "not there" for a label it holds
        return False


class TrOneTag(_Tmp):
    def test_a_change_other_than_the_one_tag_is_refused(self):
        f = W.FakeTr({H1: {"labels": ["radarr", "x"]}})
        w = T.TransmissionWriter(W.tr_client(f), W.journal(self.tmp), 20)
        w._labels_now = lambda h: _OddList(["radarr", "x"])
        with self.assertRaises(PermissionError) as e:
            w.write("torrents/addTags", {"hashes": H1, "tags": "x"}, {})
        self.assertIn("other than the one tag", str(e.exception))
        self.assertEqual(f.writes, [])


# ----------------------------------------------------------------- 1-3, 2-4 the buttons
class Act(W.Act):
    def test_undo_across_two_clients_one_switched_off(self):             # 1-3
        files = lambda h: [{"name": "M/m.mkv", "size": 9e9, "priority": 1},  # noqa: E731
                           {"name": "M/sample.mkv", "size": 10, "priority": 1}]
        self.cls["transmission"].files = files
        self.cls["deluge"].files = lambda h: [{"name": "M/m.mkv", "size": 9e9, "priority": 4},
                                              {"name": "M/sample.mkv", "size": 10, "priority": 4}]
        snap = self.snap(W.row(H1, "transmission", progress=0.5), W.row(H2, "deluge", progress=0.5))
        self.act("qbit-skip-files", f"{H1},{H2}", snap)
        batch = self.out[-1]["batch"]
        self.de.prios[H2] = [4, 0]
        self.m.c["transmission"]["writes"] = False
        n_tr = len(self.tr.writes)
        self.act("qbit-undo", batch, snap)
        self.assertEqual(self.de.writes[-1], ("core.set_torrent_options", [[H2], {"file_priorities": [4, 4]}]))
        self.assertEqual(len(self.tr.writes), n_tr)
        self.assertIn("Transmission's writes are off", self.out[-1]["message"])
        self.assertIn("undid", self.out[-1]["message"])

    def test_rtorrent_erase_check_on_the_confirm_page(self):           # 2-4
        self.rt.erased["erasedata0"] = "d.open= ; branch=d.custom5=,..."
        snap = self.snap(W.row(H1, "transmission"), W.row(H3, "rtorrent"))
        self.act("qbit-remove-done", f"{H1},{H3}", snap, preview=True)
        rows = {r["hash"]: r for r in self.out[-1]["preview"]["rows"]}
        self.assertTrue(rows[H1]["ok"])
        self.assertFalse(rows[H3]["ok"])
        self.assertIn("rTorrent", rows[H3]["why"])
        self.assertEqual(self.rt.writes, [])

    def test_a_refusal_at_send_stops_and_says_what_went(self):          # 2-4
        class Flip(W.FakeRt):                   # safe when the confirm reads it, an unknown handler at the send
            n = 0

            def __call__(self, req):
                _, method = xmlrpc.client.loads(req.data)
                if method == "method.get":
                    Flip.n += 1
                    if Flip.n > 1:
                        self.erased = dict(self.erased, x="execute=rm,-rf,--,$d.base_path=")
                return super().__call__(req)
        self.rt = Flip()
        self.cls["rtorrent"] = W.rt_client(self.rt)
        snap = self.snap(W.row(H1, "transmission"), W.row(H3, "rtorrent"), W.row(H2, "deluge"))
        self.act("qbit-remove-done", f"{H1},{H3},{H2}", snap)
        res = self.out[-1]
        self.assertFalse(res["ok"])
        self.assertIn("stopped at", res["message"])
        self.assertIn("1 torrent done before it", res["message"])
        self.assertIn("2 torrents not sent", res["message"])
        self.assertEqual(self.tr.writes[0][:2], ("torrent-remove", {"ids": [H1], "delete-local-data": False}))
        self.assertEqual(self.rt.writes, [])
        self.assertEqual(self.de.writes, [])


# ----------------------------------------------------------------- 2-1 a torrent in two clients
class Copies(_Tmp):
    def snap(self):
        root = self.tmp
        for d in ("q/Movie", "t/Movie"):
            os.makedirs(f"{root}/{d}")
        for d, x in (("q", "x"), ("t", "y")):
            with open(f"{root}/{d}/Movie/m.mkv", "w") as fh:
                fh.write(x)

        class R:
            def __init__(self, ts):
                self.ts = ts

            def get(self, p, **k):
                return {"app/version": "1", "transfer/info": {"connection_status": "connected"},
                        "torrents/info": self.ts}[p]

            def unfinished_folder(self):
                return ""
        qb = R([{"hash": H1, "name": "Movie", "save_path": "/q", "content_path": "/q/Movie", "progress": 1,
                 "private": False}])
        tr = R([{"hash": H1, "name": "Movie", "save_path": "/t", "content_path": "/t/Movie", "progress": 1,
                 "private": False},
                {"hash": H2, "name": "Movie", "save_path": "/t", "content_path": "/t/Movie", "progress": 1,
                 "private": False}])

        class M:
            c = {"qbit": {"url": "http://x", "path_map": {"/q": root + "/q"}},
                 "transmission": {"url": "http://y", "path_map": {"/t": root + "/t"}, "torrent_roots": [root + "/t"]}}
        return T.qbit_snapshot(M(), {}, qb=qb, readers={"transmission": tr})

    def test_the_second_clients_copy_counts_as_a_user_of_its_files(self):
        snap = self.snap()
        self.assertEqual(snap["torrents"][H1]["also_in"], ["transmission"])
        self.assertEqual([c["content_path"] for c in snap["copies"][H1]], ["/t/Movie"])
        why = T.shared_payload_reason(snap["torrents"][H2], snap)
        self.assertIn("cross-seeded", why)
        self.assertEqual(sorted(h for h, _ in T.torrent_rows_all(snap)), [H1, H1, H2])

    def test_quarantine_references_hold_every_copy(self):
        snap = self.snap()
        rest = dict(snap, torrents={H1: snap["torrents"][H1]})          # H2 being removed
        with mock.patch.object(T, "_storage_conf", lambda m: {"path_map": {}}):
            refs, why = T.quarantine_references(type("M", (), {"c": {}})(), {}, rest)
        self.assertEqual(why, "")
        self.assertIn(os.path.join(self.tmp, "t", "Movie"), refs)


# ----------------------------------------------------------------- 2-2 the arrs' seed-goal rule per client
class SeedRules(unittest.TestCase):
    PREFS = {"max_ratio_enabled": False, "max_ratio": 2.0, "max_seeding_time_enabled": False,
             "max_inactive_seeding_time_enabled": True, "max_inactive_seeding_time": 30}

    def tr(self, **kw):
        t = {"client_kind": "transmission", "ratio": 0.2, "seeding_time": 10 * 86400, "last_activity": time.time() - 60,
             "ratio_limit": -1, "seeding_time_limit": -1, "inactive_seeding_time_limit": -1, "progress": 1}
        t.update(kw)
        return t

    def test_transmission_idle_rules(self):
        now = time.time()
        # session idle limit on (mode 0): stopped is enough, however recently it was active
        self.assertIs(T.arr_seed_limit_reached(self.tr(inactive_seeding_time_limit=-2), self.PREFS, now), True)
        self.assertIs(T.arr_seed_limit_reached(self.tr(inactive_seeding_time_limit=-2),
                                               dict(self.PREFS, max_inactive_seeding_time_enabled=False), now), False)
        # its own idle limit (mode 1): total seeding time against it
        self.assertIs(T.arr_seed_limit_reached(self.tr(inactive_seeding_time_limit=30), self.PREFS, now), True)
        self.assertIs(T.arr_seed_limit_reached(self.tr(inactive_seeding_time_limit=30, seeding_time=600),
                                               self.PREFS, now), False)
        self.assertIs(T.arr_seed_limit_reached(self.tr(), self.PREFS, now), False)       # mode 2: never
        # qBittorrent's rule said "not yet" for both (idle time, not seeding time)
        self.assertIs(T.qb_seed_limit_reached(self.tr(inactive_seeding_time_limit=30), self.PREFS, now), False)

    def test_transmission_ratio_and_unknown(self):
        now = time.time()
        self.assertIs(T.arr_seed_limit_reached(self.tr(ratio_limit=0.2), self.PREFS, now), True)
        self.assertIs(T.arr_seed_limit_reached(self.tr(ratio_limit=-2), dict(self.PREFS, max_ratio_enabled=True,
                                                                                  max_ratio=0.1), now), True)
        for t, p in ((self.tr(ratio_limit=-2), None), (self.tr(inactive_seeding_time_limit=-2), None),
                     (self.tr(ratio_limit=None), self.PREFS), (self.tr(inactive_seeding_time_limit=30,
                                                                       seeding_time=None), self.PREFS)):
            self.assertIsNone(T.arr_seed_limit_reached(t, p, now))

    def test_deluge_and_rtorrent(self):
        de = {"client_kind": "deluge", "ratio": 1.6, "ratio_limit": 1.5}
        self.assertIs(T.arr_seed_limit_reached(de, {}, 0), True)
        self.assertIs(T.arr_seed_limit_reached(dict(de, ratio=1.0), {}, 0), False)
        self.assertIs(T.arr_seed_limit_reached(dict(de, ratio_limit=-1), {}, 0), False)
        self.assertIsNone(T.arr_seed_limit_reached(dict(de, ratio_limit=None), {}, 0))
        self.assertIsNone(T.arr_seed_limit_reached({"client_kind": "rtorrent", "progress": 1}, None, 0))
        self.assertIs(T.arr_seed_limit_reached({"client_kind": "rtorrent", "progress": 0.5}, None, 0), False)
        self.assertIsNone(T.arr_seed_limit_reached({"client_kind": "other"}, {}, 0))

    def test_unlimit_undo_refused_when_its_old_idle_limit_is_already_past(self):
        t = self.tr(ratio_limit=-1, inactive_seeding_time_limit=-1)
        before = {"ratio_limit": -1, "seeding_time_limit": -1, "inactive_seeding_time_limit": 30}
        self.assertTrue(T.qbit_unlimit_undo_refusal(t, before, self.PREFS, False))
        before["inactive_seeding_time_limit"] = 100000
        self.assertEqual(T.qbit_unlimit_undo_refusal(t, before, self.PREFS, False), "")


class MoverSeedRule(unittest.TestCase):
    def test_a_transmission_torrent_the_arr_would_remove_is_left_seeding(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        c = {"transmission": {"url": "http://tr:9091", "writes": True},
             "qbit_writes": {"mover_pause": {"enabled": True, "cache_map": {"/data/torrents": "/mnt/cache/t"}}}}
        m = G.Model(c, tmp)
        fake = W.FakeTr()
        cl = W.tr_client(fake)
        row = dict(QW.tor(H1), client_kind="transmission", inactive_seeding_time_limit=30, ratio_limit=-1,
                   seeding_time=10 * 86400, last_activity=time.time() - 60)
        cl.get = lambda path, **kw: [row] if path == "torrents/info" else {}
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            T.mover_pause_run(m, True, when=DT(2026, 12, 9, 2, 50), sched=G.SCHED, mover=("idle", ""),
                              on_cache=lambda ps: set(ps), remove_completed=lambda m: True,
                              readers={"transmission": cl})
        self.assertEqual(fake.writes, [], out.getvalue())
        self.assertIn("left seeding: past its seed goal", out.getvalue())


# ----------------------------------------------------------------- 2-3 one held client can't be read
class HeldUnreadable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.c = {"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True, "mover_pause": {
            "enabled": True, "cache_map": {"/data/torrents": "/mnt/cache/t"}}}}
        self.m = G.Model(self.c, self.tmp)
        self.fake = G.FakeQb([QW.tor(H1, state="pausedUP"), QW.tor(H3)])
        st = {"paused": {H1: {"at": "2026-12-09T02:50:00", "name": "a", "sent": True},
                         H2: {"at": "2026-12-09T02:50:00", "name": "b", "sent": True, "client": "transmission"}},
              "window": "2026-12-09T03:00"}
        T.write_json_atomic(T.state_path(self.m, T.MOVER_PAUSE_STATE), st)

    def held(self):
        with open(T.state_path(self.m, T.MOVER_PAUSE_STATE)) as fh:
            return sorted(json.load(fh)["paused"])

    def run_(self, when):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            rc = T.mover_pause_run(self.m, True, qb=QW.qb_client(self.fake), when=when, sched=G.SCHED,
                                   mover=("idle", ""), on_cache=lambda ps: set(ps), remove_completed=lambda m: False)
        return rc, out.getvalue()

    def test_the_others_are_started_and_its_own_stay_held(self):
        for when in (DT(2026, 12, 9, 3, 30), DT(2026, 12, 9, 23, 0)):     # mover done; past max_pause_hours
            rc, out = self.run_(when)
            self.assertEqual(rc, 1, out)
            self.assertIn("MOVER PAUSE RESUME HELD: 1 torrent", out)
            self.assertIn("Transmission", out)
            self.assertEqual(self.held(), [H2])
        self.assertEqual([(p[0], p[1]["hashes"]) for p in self.fake.posts], [("torrents/start", H1)])

    def test_nothing_is_stopped_while_a_client_is_unread(self):
        rc, out = self.run_(DT(2026, 12, 10, 2, 50))                     # inside the next lead time
        self.assertIn("nothing stopped", out)
        self.assertFalse(any(p[0] == "torrents/stop" for p in self.fake.posts), self.fake.posts)

    def test_start_them_now(self):
        got = {}
        args = argparse.Namespace(target="mover", preview=True)
        T.act_mover_resume(self.m, args, os.path.join(self.tmp, "j.jsonl"), lambda **k: got.update(k),
                           qb=QW.qb_client(self.fake))
        rows = {r["hash"]: r for r in got["preview"]["rows"]}
        self.assertTrue(rows[H1]["ok"])
        self.assertIn("can't be read now", rows[H2]["why"])
        args.preview = False
        T.act_mover_resume(self.m, args, os.path.join(self.tmp, "j.jsonl"), lambda **k: got.update(k),
                           qb=QW.qb_client(self.fake))
        self.assertIn("started 1 torrent", got["message"])
        self.assertIn("1 left held", got["message"])
        self.assertEqual(self.held(), [H2])

    def test_space_pause_the_same(self):
        self.c["qbit_writes"]["space_pause"] = {"enabled": True, "pause_below_gb": 10, "resume_above_gb": 20}
        os.remove(T.state_path(self.m, T.MOVER_PAUSE_STATE))
        T.write_json_atomic(T.state_path(self.m, T.SPACE_PAUSE_STATE), {"paused": {
            H1: {"at": "2026-12-09T02:50:00", "name": "a", "sent": True},
            H2: {"at": "2026-12-09T02:50:00", "name": "b", "sent": True, "client": "transmission"}}})
        self.fake.torrents[H1]["state"] = "pausedDL"
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            rc = T.space_pause_run(self.m, True, qb=QW.qb_client(self.fake), free=(25.0, "/d"))
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("SPACE PAUSE RESUME HELD: 1 torrent", out.getvalue())
        with open(T.state_path(self.m, T.SPACE_PAUSE_STATE)) as fh:
            self.assertEqual(sorted(json.load(fh)["paused"]), [H2])


# ----------------------------------------------------------------- 2-5 cache_map and another client's paths
class CacheMapOtherClient(unittest.TestCase):
    def test_a_client_outside_cache_map_is_said(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        c = {"qbit": {"url": "http://qb:8080"}, "transmission": {"url": "http://tr:9091", "writes": True},
             "qbit_writes": {"enabled": True, "mover_pause": {"enabled": True,
                                                              "cache_map": {"/data/torrents": "/mnt/cache/t"}}}}
        m = G.Model(c, tmp)
        qb = G.FakeQb([QW.tor(H1, ratio=0.1)])
        cl = W.tr_client(W.FakeTr())
        cl.get = lambda path, **kw: [dict(QW.tor(H2, ratio_limit=-1), client_kind="transmission",
                                          content_path="/downloads/T bbbb", inactive_seeding_time_limit=-1)] \
            if path == "torrents/info" else {}
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            T.mover_pause_run(m, True, qb=QW.qb_client(qb), when=DT(2026, 12, 9, 2, 50), sched=G.SCHED,
                              mover=("idle", ""), on_cache=lambda ps: set(ps), remove_completed=lambda m: False,
                              readers={"transmission": cl})
        self.assertIn("none of Transmission's 1 seeding torrent is under a cache_map folder", out.getvalue())
        self.assertTrue(out.getvalue().splitlines()[1].startswith("MOVER PAUSE: stopped 1"), out.getvalue())


# ----------------------------------------------------------------- 2-6 the messages name the client
class Words(unittest.TestCase):
    def test_each_client_named(self):
        rows = {H1: {}, H2: {"client_kind": "deluge"}}
        self.assertEqual(T.pause_clients_words([H1], rows), "qBittorrent")
        self.assertEqual(T.pause_clients_words([H2, H1], rows), "qBittorrent + Deluge")
        self.assertEqual(T.pause_clients_words([H3], rows, {H3: {"client": "rtorrent"}}), "rTorrent")
        msg = T._resume_left_words(rows, {}, [H2], [], set(), {})
        self.assertIn("Deluge refused 1", msg)
        self.assertNotIn("qBittorrent", msg)


# ----------------------------------------------------------------- 2-7 an Undo to a label qBittorrent wouldn't take
class LabelUndo(_Tmp):
    def test_rtorrent_label_with_parentheses_is_no_missing_category(self):
        self.assertTrue(T.torrent_label_ok("rtorrent", "TV (HD)", "TV%20%28HD%29"))
        self.assertFalse(T.torrent_label_ok("qbit", "TV (HD)"))
        self.assertFalse(T.torrent_label_ok("deluge", "TV (HD)"))
        jdir = os.path.join(self.tmp, "journals")
        os.makedirs(jdir)
        b = "qb20261211120000abcd"
        q = {"do": "qbit-category-move", "batch": b, "hash": H3, "name": "N", "client": "rtorrent",
             "category_before": "TV (HD)", "category_before_raw": "TV%20%28HD%29", "category_to": "radarr"}
        with open(os.path.join(jdir, "actions-20261211.jsonl"), "w") as fh:
            fh.write(json.dumps({"phase": "ok", "qbit": q}) + "\n")
        snap = {"ok": True, "torrents": {H3: W.row(H3, "rtorrent", category="radarr")},
                "clients": {"rtorrent": W.rt_client(W.FakeRt(labels=("radarr", "TV (HD)")))}, "path_maps": {}}
        got = {}
        T._qbit_undo(snap, None, os.path.join(jdir, "actions-20261211.jsonl"), b, True, lambda **k: got.update(k),
                     "qb20261211120001abcd", kinds=("rtorrent",))
        why = got["preview"]["rows"][0]["why"]
        self.assertNotIn("no category before", why)


if __name__ == "__main__":
    unittest.main()
