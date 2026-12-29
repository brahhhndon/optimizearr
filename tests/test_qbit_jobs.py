"""qbit-category's scheduled writer (report only, the switch,
the re-read right before each send, the cap, the journal), space-pause's free-space reading and its other branches
(off with nothing held, gone or started by hand, refused starts and stops, max_per_run, the resume button), and
qbit-signals' no-hardlink signal and lookup cap. Offline.
Run: python3 -m unittest discover -s tests -v"""
import glob, json, os, shutil, sys, tempfile, time, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_mover_pause as G7  # noqa: E402
import test_torrent_signals as B5  # noqa: E402

H1, H2, H3, H4 = QW.H1, QW.H2, QW.H3, QW.H4
DT = B5.DT
quiet = B5.quiet


def journal_rows(state_dir):
    rows = []
    for p in glob.glob(os.path.join(state_dir, "journals", "*.jsonl")):
        with open(p, encoding="utf-8") as fh:
            rows += [json.loads(x) for x in fh if x.strip()]
    return rows


class FakeQbCat(G7.FakeQb):
    """G7's fake qBittorrent plus torrents/categories (or a failing read of it) and an optional fresh answer for
    torrents/info?hashes= (the re-read right before the send)"""

    def __init__(self, torrents, cats=None, fresh=None, **kw):
        super().__init__(torrents, **kw)
        self.cats = {"radarr-seeding": {"name": "radarr-seeding", "savePath": ""}} if cats is None else cats
        self.fresh = fresh

    def __call__(self, req):
        u = urllib.parse.urlsplit(req.full_url)
        path = u.path.split("/api/v2/", 1)[1]
        q = dict(urllib.parse.parse_qsl(u.query))
        if path == "torrents/categories":
            if self.cats == "fail":
                raise DL.http_error(req, 500)
            return DL.FakeResp(self.cats)
        if path == "torrents/info" and "hashes" in q and self.fresh is not None:
            return DL.FakeResp(self.fresh)
        return super().__call__(req)


class CategoryRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.c = {"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True, "category_moves": {
            "enabled": True, "rules": [{"from": "radarr", "to": "radarr-seeding"}]}}}
        self.m = G7.Model(self.c, self.tmp)
        done = dict(completion_on=time.time() - 7200, auto_tmm=False)
        self.ts = [QW.tor(H1, **done)]
        self.done = done
        p = mock.patch.object(T, "shared_payload_reason", lambda t, s: "")
        p.start()
        self.addCleanup(p.stop)

    def run_(self, apply, fake=None, ts=None):
        self.fake = fake or FakeQbCat(ts or self.ts)
        snap = {"ok": True, "torrents": {t["hash"]: t for t in (ts or self.ts)},
                "clients": {"qbit": QW.qb_client(self.fake)}}
        return quiet(T.qbit_category_run, self.m, apply, snap=snap, tracked=frozenset())

    def test_rules_in_a_circle_move_nothing_and_say_why(self):
        """1.2.6: each run would move the same torrents again"""
        def rule(a, b, *trackers):
            return dict({"from": a, "to": b}, **({"trackers": list(trackers)} if trackers else {}))
        two, back = [rule("radarr", "seed"), rule("seed", "radarr")], rule("radarr-seeding", "radarr")
        for rules, way in ((two, "radarr → seed → radarr"),
                           ([rule("a", "b"), rule("b", "c"), rule("c", "a"), rule("radarr", "a")], "a → b → c → a"),
                           # a tail before the circle, and a circle for the torrents of one tracker only
                           ([rule("a", "b"), rule("b", "c"), rule("c", "b")], "b → c → b"),
                           ([rule("a", "b"), rule("b", "a", "one.example")], "a → b → a"),
                           ([rule("a", "b", "example"), rule("b", "a", "one.example")], "a → b → a")):
            self.assertEqual(T.category_moves_circle(rules), way, rules)
        for rules in ([], [rule("a", "b"), rule("b", "c"), rule("x", "c")],
                      [rule("a", "b", "one.example"), rule("b", "a", "two.example")],      # no torrent has both
                      [rule("a", "b"), rule("b", "c", "one.example"), rule("b", "d"), rule("c", "e")], None, ["x", {}]):
            self.assertEqual(T.category_moves_circle(rules), "", rules)
        self.c["qbit_writes"]["category_moves"]["rules"].append(back)
        self.assertEqual(T.qbit_writes_conf_errors(self.c), [])                 # saved already: nothing else stops on it
        for apply in (True, False):
            rc, out = self.run_(apply)
            self.assertEqual((rc, self.fake.posts), (0, []), out)
            self.assertIn("nothing was moved: the rules go in a circle (radarr → radarr-seeding → radarr)", out)

    def test_report_only_sends_nothing(self):
        rc, out = self.run_(False)
        self.assertEqual(rc, 0)
        self.assertEqual(self.fake.posts, [])
        self.assertIn("would move 1 torrent", out)

    def test_apply_off_refuses(self):
        self.c["qbit_writes"]["category_moves"]["enabled"] = False
        with self.assertRaises(T.Abort):
            self.run_(True)
        self.assertEqual(self.fake.posts if hasattr(self, "fake") else [], [])
        self.c["qbit_writes"]["category_moves"]["enabled"] = True
        self.c["qbit_writes"]["enabled"] = False                  # the master switch off counts too
        with self.assertRaises(T.Abort):
            self.run_(True)

    def test_moves_one_and_journals(self):
        rc, out = self.run_(True)
        self.assertEqual([p[:2] for p in self.fake.posts],
                         [("torrents/setCategory", {"hashes": H1, "category": "radarr-seeding"})])
        self.assertIn("moved 1 torrent", out)
        self.assertIn("Undo id: qb", out)
        batch = out.split("Undo id: ")[1].split()[0].rstrip(";")
        ok = [r for r in journal_rows(self.tmp) if r.get("phase") == "ok"]
        self.assertEqual(len(ok), 1)
        self.assertEqual(ok[0]["qbit"]["do"], "qbit-category-move")
        self.assertEqual(ok[0]["qbit"]["category_before"], "radarr")
        self.assertEqual(ok[0]["qbit"]["batch"], batch)
        att = [r for r in journal_rows(self.tmp) if r.get("phase") == "attempt"]
        self.assertEqual(len(att), 1)                             # journaled before the send

    def test_rechecked_before_send(self):
        fake = FakeQbCat(self.ts, fresh=[QW.tor(H1, category="other", **self.done)])
        rc, out = self.run_(True, fake=fake)
        self.assertEqual(fake.posts, [])
        self.assertIn("1 not moved", out)
        self.assertIn("changed since it was read", out)

    def test_recheck_finds_a_cross_seed(self):
        calls = iter(["", "another torrent shares its files (cross-seed)"])
        with mock.patch.object(T, "category_move_block", lambda t, s, to: next(calls)):
            rc, out = self.run_(True)
        self.assertEqual(self.fake.posts, [])
        self.assertIn("1 not moved", out)
        self.assertIn("cross-seed", out)

    def test_recheck_unreadable(self):
        fake = FakeQbCat(self.ts, fresh=[])                       # the torrent is gone on the re-read
        rc, out = self.run_(True, fake=fake)
        self.assertEqual(fake.posts, [])
        self.assertIn("can't be read again", out)

    def test_cap(self):
        ts = [QW.tor(h, added_on=100 + i, **self.done) for i, h in enumerate((H1, H2, H3))]
        self.c["qbit_writes"]["max_per_confirm"] = 2
        rc, out = self.run_(True, ts=ts)
        self.assertEqual(len(self.fake.posts), 2)
        self.assertIn("(1 more next run", out)

    def test_categories_unreadable(self):
        rc, out = self.run_(True, fake=FakeQbCat(self.ts, cats="fail"))
        self.assertEqual(self.fake.posts, [])
        self.assertIn("LEAVE", out)
        self.assertIn("categories can't be read", out)
        self.assertIn("no finished torrent to move now", out)

    def test_no_rules(self):
        self.c["qbit_writes"]["category_moves"]["rules"] = []
        self.c["qbit_writes"]["category_moves"]["enabled"] = False
        rc, out = quiet(T.qbit_category_run, self.m, False, snap={"ok": True})
        self.assertIn("no rules", out)

    def test_client_unreadable_dies(self):
        with self.assertRaises(T.Abort):
            quiet(T.qbit_category_run, self.m, True, snap={"ok": False, "why": "down"}, tracked=frozenset())


class FreeSpace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def qb(self, answer):
        class F(QW.FakeQbHttp):
            def __call__(s, req):
                path = urllib.parse.urlsplit(req.full_url).path.split("/api/v2/", 1)[1]
                if path == "sync/maindata":
                    if answer == "fail":
                        raise DL.http_error(req, 500)
                    return DL.FakeResp(answer)
                return super().__call__(req)
        return QW.qb_client(F())

    def test_path_statvfs(self):
        gb, where = T.space_free_gb(None, path=self.tmp)
        self.assertIsInstance(gb, float)
        self.assertGreaterEqual(gb, 0)
        self.assertEqual(where, self.tmp)

    def test_path_unreadable(self):
        with mock.patch.object(T.os, "statvfs", side_effect=OSError(2, "No such file")):
            gb, why = T.space_free_gb(None, path="/nope")
        self.assertIsNone(gb)
        self.assertIn("can't be read here", why)

    def test_qbit_reports_bytes(self):
        gb, where = T.space_free_gb(self.qb({"server_state": {"free_space_on_disk": 5e10}}))
        self.assertEqual(gb, 50.0)
        self.assertIn("default save path", where)

    def test_qbit_fail_closed(self):
        for ans in ({"server_state": {"free_space_on_disk": -1}}, {"server_state": {}}, {}, "fail",
                    {"server_state": {"free_space_on_disk": "x"}}):
            gb, why = T.space_free_gb(self.qb(ans))
            self.assertIsNone(gb, ans)
            self.assertTrue(why, ans)


class SpacePauseMore(unittest.TestCase):
    """B5's SpacePause fixture (not its tests), plus the branches it doesn't reach"""
    setUp = B5.SpacePause.setUp
    run_ = B5.SpacePause.run_

    def state(self):
        with open(os.path.join(self.tmp, T.SPACE_PAUSE_STATE)) as fh:
            return json.load(fh)

    def test_free_unknown_holds(self):
        self.run_(10)
        self.fake.posts.clear()
        rc, out = quiet(T.space_pause_run, self.m, True, qb=QW.qb_client(self.fake),
                        free=(None, "statvfs failed"), when=DT(2026, 12, 10, 12, 0))
        self.assertEqual(rc, 0)
        self.assertEqual(self.fake.posts, [])
        self.assertIn("holding 2 torrents: free space can't be read", out)
        self.assertEqual(set(self.state()["paused"]), {H1, H2})

    def test_off_and_nothing_held_returns_early(self):
        self.c["qbit_writes"]["space_pause"]["enabled"] = False
        rc, out = self.run_(10)
        self.assertEqual(rc, 0)
        self.assertEqual(self.fake.posts, [])
        self.assertIn("off (qbit_writes.space_pause.enabled); nothing held", out)
        self.assertIn("nothing held", self.state()["last"]["message"])

    def test_resume_refused_keeps_them_held(self):
        self.run_(10)
        self.fake.fail_write = 500
        rc, out = self.run_(150)
        self.assertEqual(rc, 1)
        self.assertTrue(out.splitlines()[1].startswith("SPACE PAUSE RESUME FAILED"), out)
        self.assertEqual(set(self.state()["paused"]), {H1, H2})

    def test_gone_or_started_by_hand_dropped(self):
        self.run_(10)
        del self.fake.torrents[H1]                                # gone
        rc, out = self.run_(150)
        self.assertEqual(rc, 0)
        self.assertIn("1 torrent no longer held", out)
        self.assertIn("started 1 torrent again", out)
        self.assertEqual(self.state()["paused"], {})
        self.run_(10)
        self.fake.torrents[H2]["state"] = "downloading"           # started by hand
        self.fake.posts.clear()
        rc, out = self.run_(150)
        self.assertIn("1 torrent no longer held", out)
        self.assertEqual([p for p, _, _ in self.fake.posts], [])
        self.assertEqual(self.state()["paused"], {})

    def test_refused_stop_not_held(self):
        self.fake.fail_write = 500
        rc, out = self.run_(10)
        self.assertIn("qBittorrent refused 2", out)
        self.assertEqual(self.state()["paused"], {})

    def test_max_per_run(self):
        self.c["qbit_writes"]["space_pause"]["max_per_run"] = 1
        rc, out = self.run_(10)
        stopped = {h for p, d, _ in self.fake.posts if p == "torrents/stop" for h in d["hashes"].split("|")}
        self.assertEqual(len(stopped), 1)
        self.assertIn("1 more past max_per_run", out)
        rc, out = self.run_(10, apply=False)
        self.assertIn("would stop 1 downloading torrent", out)    # the other one is held already

    def test_below_floor_nothing_downloading(self):
        for t in self.fake.torrents.values():
            t["progress"] = 1.0
            t["state"] = "stalledUP"
        rc, out = self.run_(10)
        self.assertEqual(self.fake.posts, [])
        self.assertIn("below 50 GB, and no torrent is downloading", out)

    def resume(self, preview=False):
        out = {}

        def cb(**kw):
            out.update(kw)
            return 0
        args = mock.Mock(target="space", preview=preview)
        T.act_space_resume(self.m, args, os.path.join(self.tmp, "j.jsonl"), cb, qb=QW.qb_client(self.fake))
        return out

    def test_resume_button(self):
        self.run_(10)
        self.fake.torrents[H2]["state"] = "downloading"
        pv = self.resume(preview=True)
        rows = {r["hash"]: r for r in pv["preview"]["rows"]}
        self.assertTrue(rows[H1]["ok"])
        self.assertFalse(rows[H2]["ok"])
        self.assertIn("not stopped now", rows[H2]["why"])
        self.fake.posts.clear()
        res = self.resume()
        self.assertEqual([(p, d["hashes"]) for p, d, _ in self.fake.posts], [("torrents/start", H1)])
        self.assertIn("started 1 torrent", res["message"])
        self.assertIn("1 no longer held", res["message"])
        with self.assertRaises(T.Abort):                          # nothing held now
            self.resume()

    def test_resume_button_refused(self):
        self.run_(10)
        self.fake.fail_write = 500
        res = self.resume()
        self.assertIn("qBittorrent refused 2", res["message"])
        self.assertEqual(set(self.state()["paused"]), {H1, H2})

    def test_resume_button_while_running(self):
        self.run_(10)
        with mock.patch.object(T, "_run_lock") as lk:
            lk.return_value.__enter__.return_value = False
            with self.assertRaises(T.Abort) as cm:
                self.resume()
        self.assertIn("running now", str(cm.exception))
        with self.assertRaises(T.Abort):
            T.act_space_resume(self.m, mock.Mock(target="mover"), "j", lambda **kw: 0)


class SignalsMore(unittest.TestCase):
    def sconf(self, **kw):
        return T.signals_conf({"qbit_writes": {"signals": kw}})

    def scan(self, ts, sconf, linked=False, lookups=T.SIGNALS_LOOKUPS, trackers=None):
        fake = QW.FakeQbHttp(trackers=trackers or {})
        snap = {"ok": True, "torrents": {t["hash"]: t for t in ts}}
        with mock.patch.object(T, "_xseed_state", lambda s: {}), \
                mock.patch.object(T, "_outside_link", lambda h, st: linked):
            return T.qbit_signals_scan(snap, QW.qb_client(fake), sconf, {}, time.time(), lookups=lookups)

    def test_nohl_tagged_once_old_enough(self):
        old = QW.tor(H1, completion_on=time.time() - 30 * 3600)
        rows, _ = self.scan([old], self.sconf())
        self.assertEqual([(r["signal"], r["tag"], r["ready"]) for r in rows], [("nohl", "noHL", True)])

    def test_nohl_waits_for_min_hours(self):
        fresh = QW.tor(H1, completion_on=time.time() - 3600)
        self.assertEqual(self.scan([fresh], self.sconf())[0], [])
        self.assertEqual(self.scan([fresh], self.sconf(nohl_min_hours=0))[0][0]["signal"], "nohl")

    def test_nohl_linked_or_unknown_never_tagged(self):
        old = QW.tor(H1, completion_on=time.time() - 30 * 3600)
        self.assertEqual(self.scan([old], self.sconf(), linked=True)[0], [])
        rows, notes = self.scan([old], self.sconf(), linked=None)
        self.assertEqual(rows, [])
        self.assertTrue(any("not checked for a hardlink" in x for x in notes), notes)

    def test_nohl_category_and_exclude_tag_filters(self):
        old = QW.tor(H1, completion_on=time.time() - 30 * 3600, category="radarr", tags="keep")
        self.assertEqual(self.scan([old], self.sconf(nohl_categories=["sonarr"]))[0], [])
        self.assertEqual(len(self.scan([old], self.sconf(nohl_categories=["Radarr"]))[0]), 1)
        self.assertEqual(self.scan([old], self.sconf(nohl_exclude_tags=["KEEP"]))[0], [])
        self.assertEqual(self.scan([QW.tor(H2, progress=0.5, completion_on=1)], self.sconf())[0], [])

    def test_lookup_cap(self):
        ts = [QW.tor(h, tracker="") for h in (H1, H2, H3)]
        rows, notes = self.scan(ts, self.sconf(nohl_tag=""), lookups=1)
        self.assertTrue(any("2 idle torrents not looked at this run" in x for x in notes), notes)

    def model(self, **sg):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        return G7.Model({"qbit": {"url": "http://q"}, "qbit_writes": {"enabled": True, "signals": dict(
            {"checks": 1, "nohl_tag": ""}, **sg)}}, tmp)

    def test_run_every_tag_empty(self):
        m = self.model(dead_tag="", tracker_error_tag="")
        rc, out = quiet(T.qbit_signals_run, m, True, snap={"ok": False})
        self.assertEqual(rc, 0)
        self.assertIn("every signal's tag is", out)

    def test_run_qbit_unreadable(self):
        with self.assertRaises(T.Abort):
            quiet(T.qbit_signals_run, self.model(), False, snap={"ok": False, "why": "down"})

    def test_run_tag_write_fails(self):
        m = self.model()
        fake = QW.FakeQbHttp(fail_write=500)
        ts = {H1: QW.tor(H1, state="stalledDL", progress=0.3, num_seeds=0, availability=0.4), H2: QW.tor(H2, num_seeds=1)}
        rc, out = quiet(T.qbit_signals_run, m, True, snap={"ok": True, "torrents": ts,
                                                           "clients": {"qbit": QW.qb_client(fake)}})
        self.assertEqual(rc, 0)
        self.assertIn("tagged 0 torrents", out)
        self.assertIn("1 failed", out)
        phases = [r["phase"] for r in journal_rows(m.state_dir)]
        self.assertEqual(phases, ["attempt", "error"])


if __name__ == "__main__":
    unittest.main()
