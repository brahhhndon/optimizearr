"""1.2.10: space-pause and mover-pause remember a torrent somebody started, a client whose address changed, and Deluge's
half-done batch. Offline, made-up torrents.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, shutil, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_dl_clients as DL  # noqa: E402
import test_dl_writes as DW  # noqa: E402
import test_mover_pause as MP  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_torrent_signals as TS  # noqa: E402

H1, H2, H3 = QW.H1, QW.H2, QW.H3
DT = datetime.datetime
quiet = TS.quiet


def sent(fake, what):
    return sorted(h for p, d, _ in fake.posts if p == f"torrents/{what}" for h in d["hashes"].split("|"))


class Space(unittest.TestCase):
    setUp = TS.SpacePause.setUp

    def run_(self, gb, minute=0, apply=True, url="http://qb:8080"):
        cl = T.QbitClient(url, api_key="K", opener=DL.FakeOpener(self.fake))
        return quiet(T.space_pause_run, self.m, apply, qb=cl, free=(gb, "test"),
                     when=DT(2026, 12, 10, 12, 0) + datetime.timedelta(minutes=minute))

    def held(self):
        with open(os.path.join(self.tmp, T.SPACE_PAUSE_STATE), encoding="utf-8") as fh:
            return json.load(fh)["paused"]

    def button(self, preview=False, url="http://qb:8080"):
        got = {}
        T.act_space_resume(self.m, mock.Mock(target="space", preview=preview), os.path.join(self.tmp, "j.jsonl"),
                           lambda **kw: got.update(kw), qb=T.QbitClient(url, api_key="K", opener=DL.FakeOpener(self.fake)))
        return got

    def by_hand(self):
        """H1 is stopped by the job, started by hand, and seen running by a later run"""
        self.run_(10)
        self.fake.torrents[H1]["state"] = "downloading"
        self.fake.posts.clear()
        return self.run_(40, 15)[1]


class StartedByHand(Space):
    """H2-1: started by hand, then stopped by hand: not the job's to start"""
    def test_it_isnt_started_again(self):
        self.by_hand()
        self.fake.torrents[H1]["state"] = "stoppedDL"
        rc, out = self.run_(150, 30)
        self.assertEqual((rc, sent(self.fake, "start")), (0, [H2]))
        self.assertIn("1 torrent no longer held", out)
        self.assertEqual(self.held(), {})

    def test_it_isnt_stopped_again_while_space_is_low(self):
        self.by_hand()
        out = self.run_(40, 30)[1]
        self.assertEqual(self.fake.posts, [])
        self.assertIn("holding 1 torrent", out)
        self.assertIn("no other torrent is downloading; 1 torrent left alone (started by hand)", out)

    def test_the_button_leaves_it_alone_too(self):
        self.by_hand()
        self.fake.torrents[H1]["state"] = "stoppedDL"
        rows = {r["hash"]: r for r in self.button(preview=True)["preview"]["rows"]}
        self.assertEqual([rows[h]["ok"] for h in (H1, H2)], [False, True])
        self.assertIn("started by hand since", rows[H1]["why"])
        self.button()
        self.assertEqual(sent(self.fake, "start"), [H2])

    def test_a_client_that_needs_a_moment_to_stop_isnt_by_hand(self):
        self.run_(10)
        self.fake.torrents[H1]["state"] = "downloading"
        self.run_(40, 1)
        self.assertNotIn("by_hand", self.held()[H1])
        self.fake.torrents[H1]["state"] = "stoppedDL"
        self.fake.posts.clear()
        self.run_(150, 15)
        self.assertEqual(sent(self.fake, "start"), [H1, H2])

    def test_a_stop_without_an_answer_is_said_and_not_by_hand(self):
        self.fake.fail_write = 504
        self.run_(10)
        self.fake.fail_write = None
        for h in (H1, H2):
            self.fake.torrents[h]["state"] = "downloading"
        self.assertNotIn("holding", self.run_(70, 15)[1])                  # between the levels: nothing to ask yet
        self.assertFalse(any(v.get("by_hand") for v in self.held().values()))

    def test_one_that_goes_on_after_its_stop_is_said(self):
        self.run_(10)
        for h in (H1, H2):
            self.fake.torrents[h]["state"] = "downloading"
        self.fake.posts.clear()
        out = self.run_(10, 1)[1]
        self.assertIn("2 torrents still downloading although a stop was sent: look in qBittorrent", out)
        self.assertEqual(self.fake.posts, [])

    def test_a_dry_run_marks_nothing(self):
        self.run_(10)
        self.fake.torrents[H1]["state"] = "downloading"
        self.run_(40, 15, apply=False)
        self.assertNotIn("by_hand", self.held()[H1])


class NoAnswer(Space):
    """1.2.11 (V2-1): a stop that never arrived is sent again at the next run"""
    def lost(self, *arrived):
        self.fake.fail_write = 504
        self.run_(10)
        self.fake.fail_write = None
        for h in (H1, H2):
            self.fake.torrents[h]["state"] = "stoppedDL" if h in arrived else "downloading"
        self.fake.posts.clear()

    def test_it_is_sent_again_once_a_run(self):
        self.lost()
        self.assertEqual({v["sent"] for v in self.held().values()}, {False})
        rc, out = self.run_(8, 15)
        self.assertEqual((rc, sent(self.fake, "stop"), len(self.fake.posts)), (0, sorted([H1, H2]), 1))
        self.assertIn("SPACE PAUSE: stopped 2 downloading torrents", out)
        self.assertEqual({v["sent"] for v in self.held().values()}, {True})
        self.fake.posts.clear()
        self.run_(8, 30)
        self.assertEqual(self.fake.posts, [])
        self.run_(150, 45)
        self.assertEqual((sent(self.fake, "start"), self.held()), (sorted([H1, H2]), {}))

    def test_a_run_cut_off_at_the_send(self):
        with mock.patch.object(T, "_pause_send", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_(10)
        self.assertEqual(self.fake.posts, [])
        self.run_(8, 15)
        self.assertEqual(sent(self.fake, "stop"), sorted([H1, H2]))

    def test_one_started_by_hand_after_it_arrived_is_left_alone(self):
        self.lost(H1, H2)
        self.run_(40, 15)                                   # seen standing still: the stop did arrive
        self.fake.torrents[H1]["state"] = "downloading"
        self.fake.posts.clear()
        out = self.run_(8, 30)[1]
        self.assertEqual(self.fake.posts, [])
        self.assertIn("1 torrent left alone (started by hand)", out)

    def test_what_it_leaves_alone_otherwise_it_leaves_alone_now(self):
        self.lost()
        self.fake.torrents[H1]["state"] = "forcedDL"
        with open(os.path.join(self.tmp, T.SPACE_PAUSE_STATE), encoding="utf-8") as fh:
            st = json.load(fh)
        del st["paused"][H2]["sent"]                         # from before 1.2.7
        T.write_json_atomic(os.path.join(self.tmp, T.SPACE_PAUSE_STATE), st)
        self.run_(8, 15)
        self.assertEqual(self.fake.posts, [])

    def test_a_refusal_the_limit_and_a_dry_run(self):
        self.lost()
        self.assertIn("would stop 2 downloading torrents", self.run_(8, 15, apply=False)[1])
        self.assertEqual(self.fake.posts, [])
        self.c["qbit_writes"]["space_pause"]["max_per_run"] = 1
        self.run_(8, 15)
        self.assertEqual(len(sent(self.fake, "stop")), 1)
        self.fake.fail_write = 403
        self.run_(8, 30)
        self.assertEqual([v["sent"] for v in self.held().values()], [True])      # the refused one isn't held


class LongGap(Space):
    """1.2.11 (J3-2): after over a week without a run, what it held waits for a press"""
    DAY = 24 * 60

    def test_nothing_starts_by_itself_then_nor_at_the_next_run(self):
        self.run_(10)
        self.fake.posts.clear()
        for minute, gb in ((30 * self.DAY, 150), (30 * self.DAY + 15, 150), (30 * self.DAY + 30, 70), (30 * self.DAY + 45, 150)):
            rc, out = self.run_(gb, minute)
            self.assertEqual((rc, self.fake.posts), (1 if gb == 150 else 0, []))
            if gb == 150:
                self.assertRegex(out, r"(?m)^SPACE PAUSE RESUME HELD: 2 torrents this job stopped stay stopped: it didn't run for over 7 days")
            else:
                self.assertIn("holding 2 torrents: 70 GB free, held before over 7 days without a run: To fix starts them", out)
        self.assertTrue(all(r["ok"] for r in self.button(preview=True)["preview"]["rows"]))
        self.button()
        self.assertEqual((sent(self.fake, "start"), self.held()), (sorted([H1, H2]), {}))

    def test_space_still_low_after_the_gap_and_new_ones(self):
        self.run_(10)
        self.fake.torrents[H3].update(state="downloading", progress=0.1)
        self.fake.posts.clear()
        self.run_(10, 30 * self.DAY)
        self.assertEqual(sent(self.fake, "stop"), [H3])
        rc, _ = self.run_(150, 30 * self.DAY + 15)
        self.assertEqual((rc, sent(self.fake, "start"), sorted(self.held())), (1, [H3], sorted([H1, H2])))

    def test_one_started_by_hand_or_gone_is_let_go(self):
        self.run_(10)
        self.run_(70, 30 * self.DAY)
        self.fake.torrents[H1]["state"] = "downloading"
        del self.fake.torrents[H2]
        self.fake.posts.clear()
        self.assertEqual((self.run_(150, 30 * self.DAY + 15)[0], self.held(), self.fake.posts), (0, {}, []))

    def test_no_gap(self):
        """held for 30 days with a run every 15 minutes, a week exactly, no time of the last run, one in the future"""
        p = os.path.join(self.tmp, T.SPACE_PAUSE_STATE)
        late = 30 * self.DAY
        for last in ((DT(2026, 12, 10, 12, 0) + datetime.timedelta(minutes=late - 15)).isoformat(),
                     (DT(2026, 12, 10, 12, 0) + datetime.timedelta(minutes=late - 7 * self.DAY)).isoformat(),
                     None, "2031-01-01T00:00:00", 5):
            with self.subTest(last):
                for h in (H1, H2):
                    self.fake.torrents[h]["state"] = "downloading"
                self.run_(10)
                with open(p, encoding="utf-8") as fh:
                    st = json.load(fh)
                st["last"] = {"at": last}
                T.write_json_atomic(p, st)
                self.fake.posts.clear()
                self.assertEqual((self.run_(150, late)[0], sent(self.fake, "start"), self.held()), (0, sorted([H1, H2]), {}))

    def test_turned_off_it_starts_them(self):
        self.run_(10)
        self.run_(150, 30 * self.DAY)
        self.c["qbit_writes"]["space_pause"]["enabled"] = False
        self.fake.posts.clear()
        self.assertEqual((self.run_(10, 30 * self.DAY + 15)[0], sent(self.fake, "start")), (0, sorted([H1, H2])))

    def test_a_new_stop_ends_the_mark_once_it_goes_through(self):
        self.fake.fail_write = 504
        self.run_(10)
        self.fake.torrents[H1]["state"] = self.fake.torrents[H2]["state"] = "downloading"
        self.run_(10, 30 * self.DAY)                                      # no answer again
        self.assertEqual({v.get("gap") for v in self.held().values()}, {True})
        self.fake.fail_write = None
        self.fake.torrents[H1]["state"] = self.fake.torrents[H2]["state"] = "downloading"
        self.run_(10, 30 * self.DAY + 15)
        self.assertFalse(any("gap" in v for v in self.held().values()))
        self.fake.posts.clear()
        self.run_(150, 30 * self.DAY + 30)
        self.assertEqual(sent(self.fake, "start"), sorted([H1, H2]))


class Address(Space):
    """W5-1: the client's address changed: its stopped torrents aren't "gone" """
    NEW = "http://other:8080"

    def moved(self):
        self.run_(10)
        self.fake.posts.clear()
        self.old = dict(self.fake.torrents)
        self.fake.torrents.clear()
        return self.run_(150, 15, url=self.NEW)

    def test_they_stay_held_and_it_is_said(self):
        rc, out = self.moved()
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"(?m)^SPACE PAUSE RESUME HELD: 2 torrents .* the address of qBittorrent changed since")
        self.assertNotIn("no longer held", out)
        self.assertEqual(sorted(self.held()), sorted([H1, H2]))
        self.assertNotIn("qb:8080", json.dumps(self.held()))              # a fingerprint, never the address

    def test_the_old_address_again_starts_them(self):
        self.moved()
        self.fake.torrents.update(self.old)
        rc, _out = self.run_(150, 30)
        self.assertEqual((rc, sent(self.fake, "start"), self.held()), (0, sorted([H1, H2]), {}))

    def test_the_same_torrents_at_a_new_address_are_started(self):
        self.run_(10)
        self.fake.posts.clear()
        rc, _out = self.run_(150, 15, url=self.NEW)
        self.assertEqual((rc, sent(self.fake, "start"), self.held()), (0, sorted([H1, H2]), {}))

    def test_the_button_takes_them_off_the_list(self):
        self.moved()
        rows = self.button(preview=True, url=self.NEW)["preview"]["rows"]
        self.assertTrue(rows and all(not r["ok"] and "address changed since" in r["why"] for r in rows))
        self.assertIn("2 no longer held: the address of qBittorrent changed", self.button(url=self.NEW)["message"])
        self.assertEqual((self.held(), sent(self.fake, "start")), ({}, []))

    def test_a_gone_one_at_the_same_address_is_dropped(self):
        self.run_(10)
        del self.fake.torrents[H1]
        self.run_(150, 15)
        self.assertEqual(self.held(), {})

    def test_an_entry_from_before_the_update_is_as_before(self):
        self.run_(10)
        p = os.path.join(self.tmp, T.SPACE_PAUSE_STATE)
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
        for v in st["paused"].values():
            del v["server"]
        T.write_json_atomic(p, st)
        self.fake.torrents.clear()
        rc, out = self.run_(150, 15, url=self.NEW)
        self.assertEqual((rc, self.held()), (0, {}))
        self.assertIn("2 torrents no longer held", out)


class Mover(unittest.TestCase):
    """the same two in mover-pause"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.m = MP.Model({"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True, "mover_pause": {
            "enabled": True, "cache_map": {"/data/torrents": "/mnt/cache/t"}}}}, self.tmp)
        self.fake = MP.FakeQb([QW.tor(h, content_path=f"/data/torrents/{h[:4]}") for h in (H1, H2)])

    def run_(self, hour, minute, mover="idle", url="http://qb:8080"):
        return quiet(T.mover_pause_run, self.m, True, qb=T.QbitClient(url, api_key="K", opener=DL.FakeOpener(self.fake)),
                     when=DT(2026, 12, 9, hour, minute), sched=MP.SCHED, mover=(mover, ""), on_cache=set,
                     remove_completed=lambda m: False)

    def held(self):
        with open(os.path.join(self.tmp, T.MOVER_PAUSE_STATE), encoding="utf-8") as fh:
            return json.load(fh)["paused"]

    def test_started_and_stopped_by_hand(self):
        self.run_(2, 50)
        self.assertEqual(sorted(self.held()), sorted([H1, H2]))
        self.fake.torrents[H1]["state"] = "uploading"
        self.run_(3, 5, "running")
        self.fake.torrents[H1]["state"] = "stoppedUP"
        self.fake.posts.clear()
        self.run_(4, 0)
        self.assertEqual((sent(self.fake, "start"), self.held()), ([H2], {}))

    def test_another_address(self):
        self.run_(2, 50)
        self.fake.torrents.clear()
        rc, out = self.run_(4, 0, url="http://other:8080")
        self.assertEqual((rc, sorted(self.held())), (1, sorted([H1, H2])))
        self.assertIn("MOVER PAUSE RESUME HELD: 2 torrents", out)

    def test_after_a_month_off_it_starts_them_at_once(self):
        """space pause's gap (J3-2) isn't for these: a seeding torrent left stopped can be removed with its files"""
        self.run_(2, 50)
        p = os.path.join(self.tmp, T.MOVER_PAUSE_STATE)
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
        st["last"] = dict(st.get("last") or {}, at="2026-11-09T04:00:00")
        T.write_json_atomic(p, st)
        self.fake.posts.clear()
        self.run_(4, 0)
        self.assertEqual(sent(self.fake, "start"), sorted([H1, H2]))


    def test_one_left_from_another_night_doesnt_start_tonights(self):
        """the oldest one is past max_pause_hours for good: only itself, never the ones stopped tonight"""
        self.run_(2, 50)
        p = os.path.join(self.tmp, T.MOVER_PAUSE_STATE)
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
        st["paused"][H3] = {"at": "2026-12-08T02:50:00", "name": "Old", "sent": True, "server": "0123456789ab"}
        T.write_json_atomic(p, st)
        self.fake.posts.clear()
        rc, out = self.run_(3, 5, "running")
        self.assertEqual((rc, sent(self.fake, "start"), sorted(self.held())), (1, [], sorted([H1, H2, H3])))
        self.assertIn("MOVER PAUSE RESUME HELD: 1 torrent", out)
        self.run_(4, 0)
        self.assertEqual((sent(self.fake, "start"), list(self.held())), (sorted([H1, H2]), [H3]))

    def test_past_the_limit_only_the_late_ones_start(self):
        self.run_(2, 50)
        p = os.path.join(self.tmp, T.MOVER_PAUSE_STATE)
        with open(p, encoding="utf-8") as fh:
            st = json.load(fh)
        st["paused"][H1]["at"] = "2026-12-08T02:50:00"
        T.write_json_atomic(p, st)
        self.fake.posts.clear()
        self.run_(3, 5, "running")
        self.assertEqual((sent(self.fake, "start"), list(self.held())), ([H1], [H2]))


class NoAnswerInABatch(unittest.TestCase):
    """one call a torrent: the one without an answer is unsure, not sent"""
    def test_it_is_named(self):
        class W:
            def write(self, path, params, summ):
                raise T.TorrentPartialError("partly sent", hashes=[H1, H2], unsure=[H2])
        rows, unsure = {h: {"name": h[:4]} for h in (H1, H2, H3)}, []
        got = T._mover_send(W(), "torrents/start", [H1, H2, H3], "mover-resume", rows, "b", unsure=unsure)
        self.assertEqual((got, unsure), (([H1], [H3]), [H2]))
        self.assertEqual(T._mover_send(W(), "torrents/start", [H1, H2, H3], "x", rows, "b"), ([H1, H2], [H3]))

    def test_the_writer_names_it(self):
        t = DW._Tmp()
        t.setUp()
        self.addCleanup(t.doCleanups)
        w = T.DelugeWriter(DW.de_client(DW.FakeDe()), DW.journal(t.tmp), 20, pause_ok=True)
        real, calls = w.send, []

        def send(m, a):
            calls.append(m)
            if len(calls) == 2:
                raise T.TorrentUnprovenError("no answer")
            return real(m, a)
        with mock.patch.object(w, "send", send), self.assertRaises(T.TorrentPartialError) as e:
            w.write("torrents/start", {"hashes": f"{H1}|{H2}|{H3}"}, {"hashes": [H1, H2, H3]})
        self.assertEqual((e.exception.hashes, e.exception.unsure), ({H1, H2}, {H2}))


class OrderlyDe(DW.FakeDe):
    """Deluge 2: pauses one after the other, and an error at a hash it doesn't have ends the call"""
    def __init__(self, rows):
        super().__init__()
        self.rows = rows

    def __call__(self, req):
        b = json.loads(req.data)
        if b["method"] in ("core.pause_torrent", "core.resume_torrent"):
            have = {r["hash"]: r for r in self.rows}
            for h in b["params"][0]:
                if h not in have:
                    return DL.FakeResp({"id": b["id"], "result": None, "error": {"message": f"KeyError: {h}", "code": 4}})
                have[h]["state"] = "pausedDL" if b["method"] == "core.pause_torrent" else "downloading"
        return super().__call__(req)


class DelugeBatch(DW._Tmp):
    """H6-2: one torrent of a batch is gone: those paused before it are held, and started again"""
    def test_the_ones_before_it_are_remembered(self):
        m = MP.Model({"deluge": {"url": "http://deluge:8112", "writes": True}, "qbit_writes": {"space_pause": {
            "enabled": True, "pause_below_gb": 10, "resume_above_gb": 20}}}, self.tmp)
        rows = [{"hash": h, "name": n, "state": "downloading", "progress": 0.5, "save_path": "/d"}
                for h, n in ((H1, "A"), (H2, "B"), (H3, "C"))]
        de = OrderlyDe([rows[0], rows[2]])                      # B is gone between the read and the stop
        cl = DW.de_client(de)
        cl.get = lambda path, **kw: rows if path == "torrents/info" else {}

        def run(gb):
            return quiet(T.space_pause_run, m, True, free=(gb, "/d"), readers={"deluge": cl})
        run(5.0)
        self.assertEqual([r["state"] for r in rows], ["pausedDL", "downloading", "downloading"])
        self.assertEqual(list(T.space_pause_load(m)["paused"]), [H1])
        del rows[1]
        run(25.0)
        self.assertEqual(rows[0]["state"], "downloading")
        self.assertEqual(T.space_pause_load(m)["paused"], {})


class OnThePage(C.ServiceBase):
    """To fix and the alert don't count one that was started by hand"""
    def state(self, svc, name, **rows):
        with open(os.path.join(svc.state_dir, name), "w", encoding="utf-8") as fh:
            json.dump({"paused": {h: dict({"at": "2026-12-10T12:00:00", "name": n, "sent": True}, **kw)
                                  for h, (n, kw) in rows.items()}}, fh)

    def test_to_fix_and_the_alert(self):
        svc = self.service(jobs={})
        self.state(svc, T.SPACE_PAUSE_STATE, **{H1: ("Alpha", {"by_hand": True}), H2: ("Beta", {})})
        rows = []
        svc._torrent_job_fix_items(lambda *a, **kw: rows.append((a, kw)) or {})
        self.assertEqual([(a[3], kw["files"]) for a, kw in rows if a[2] == "space-pause"],
                         [("1 torrent stopped while free space was low", ["Beta"])])
        self.state(svc, T.SPACE_PAUSE_STATE, **{H1: ("Alpha", {"by_hand": True})})
        key = "space pause: torrents still stopped"
        svc.problems[key] = {"msg": "x", "at": S.iso(self.clock())}
        with mock.patch.object(svc, "_resolve") as done:
            svc._settle_space_pause(key)
        done.assert_called_once()


if __name__ == "__main__":
    unittest.main()
