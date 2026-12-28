"""build5 integration review: replace-corrupt refuses protect mode, space-pause's Resume them…, the Force import
journal and cap, and the unpackerr.url check"""
import json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_mover_pause as G7  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_replace_corrupt as RP  # noqa: E402
import test_torrent_signals as BT  # noqa: E402

H1, H2, H3 = G7.H1, G7.H2, G7.H3


class ReplaceCorruptProtect(unittest.TestCase):
    def test_protected_library_refused_in_the_gate(self):
        c = RP.fake_client("radarr", {})
        c.safe_actions = True
        c.protect = True
        c.replace_corrupt = {"delete": "/moviefile/7", "search": {"name": "MoviesSearch", "movieIds": [12]},
                             "step": 0}
        with self.assertRaises(T.Abort):
            c.delete("/moviefile/7")
        self.assertEqual([x for x in c.sent if x[0] != "GET"], [])


class SpaceResume(unittest.TestCase):
    setUp = BT.SpacePause.setUp                 # its fake qBittorrent and config, without running its tests again
    run_ = BT.SpacePause.run_

    def act(self, preview):
        got = {}
        a = type("A", (), {"target": "space", "preview": preview})()
        T.act_space_resume(self.m, a, os.path.join(self.tmp, "j.jsonl"), lambda **k: got.update(k),
                           qb=QW.qb_client(self.fake))
        return got

    def test_resume_starts_only_what_it_holds_and_journals(self):
        self.run_(10)                                                   # stops H1, H2
        self.fake.torrents[H3]["state"] = "stoppedUP"                   # stopped by hand: not this job's
        self.fake.posts.clear()
        got = self.act(True)
        self.assertEqual(len(got["preview"]["rows"]), 2)
        self.assertEqual(self.fake.posts, [])                           # the preview sends nothing
        got = self.act(False)
        started = {h for p, d, _ in self.fake.posts if p == "torrents/start" for h in d["hashes"].split("|")}
        self.assertEqual(started, {H1, H2})
        self.assertEqual({p for p, _, _ in self.fake.posts}, {"torrents/start"})
        with open(os.path.join(self.tmp, T.SPACE_PAUSE_STATE)) as fh:
            self.assertEqual(json.load(fh)["paused"], {})
        with open(os.path.join(self.tmp, "j.jsonl")) as fh:
            phases = [json.loads(x).get("phase") for x in fh]
        self.assertIn("attempt", phases)
        self.assertIn("ok", phases)
        with self.assertRaises(T.Abort):
            self.act(False)                                             # nothing held now
        with self.assertRaises(T.Abort):
            T.act_space_resume(self.m, type("A", (), {"target": "mover"})(), "j", lambda **k: None)

    def test_in_qbit_actions_not_danger(self):
        self.assertIn("qbit-space-resume", T.QBIT_ACTIONS)
        self.assertNotIn("qbit-space-resume", T.DANGER_ACTIONS)
        self.assertIn("qbit-space-resume", S.CONFIRM_ACTS)


class SpaceResumeToFix(SC.Page):
    def test_button_names_and_shows_only_with_writes_on(self):
        self.start()
        self.svc.cfg["qbit"] = {"url": "http://qb:8080"}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, T.SPACE_PAUSE_STATE), "w") as fh:
            json.dump({"paused": {H1: {"at": "2026-12-10T12:00:00", "name": "A"}}}, fh)

        def item():
            its = [i for i in self.svc.fix_items() if i["area"] == "torrents" and "space-pause" in i["id"]]
            self.assertEqual(len(its), 1)
            return its[0]
        job = lambda on: self.svc.svc["jobs"].update({"space-pause": {"enabled": on, "every_hours": 0.25}})      # noqa: E731
        job(True)
        self.assertFalse(item().get("acts"))                            # qbit_writes off: no button
        self.svc.cfg["qbit_writes"] = {"enabled": True, "space_pause": {"enabled": True}}
        it = item()
        self.assertEqual([(a["do"], a["target"]) for a in it["acts"]], [("qbit-space-resume", "space")])
        text = json.dumps(it, ensure_ascii=False)
        self.assertIn("Start the torrents paused for low space…", text)
        self.assertIn("starts them again once it is back above", text)

        # 1.2.11 (J3-2): held since before a week without a run: only the button starts those
        def held(*gaps, on=True, writes=True):
            self.svc.cfg["qbit_writes"] = {"enabled": writes, "space_pause": {"enabled": on}}
            with open(os.path.join(self.svc.state_dir, T.SPACE_PAUSE_STATE), "w") as fh:
                json.dump({"paused": {h: dict({"at": "2026-12-10T12:00:00", "name": "A"}, **({"gap": True} if g else {}))
                                      for h, g in zip((H1, H2, H3), gaps)}}, fh)
            return json.dumps(item(), ensure_ascii=False)
        off = "Pausing for low space is switched off: its next run starts them, whatever the free space."
        stays, no_job = "(turning its job off on Schedule leaves them stopped)", "The job that starts them again is off on Schedule."
        again, none = "starts them again once it is back above", "doesn't start these again: it didn't run for over 7 days"
        for text, yes, no in ((held(True, True), (none, "Start the torrents paused for low space…"), (again, stays)),
                              (held(True, False), (again, stays, "It doesn't start 1 of them", "since it stopped that one"), (none,)),
                              (held(False, False), (again,), (none, "doesn't start")),
                              (held(True, True, on=False), (off, stays), ("doesn't start", again)),
                              (held(False, on=False, writes=False), ("Start them in the torrent client",), (off, again, stays)),
                              (held(False), (again, stays), (off, no_job)),
                              (held(False, writes=False), ("Start them in the torrent client",), (again, stays)),
                              (held(True, False, writes=False), ("Start them in the torrent client",), (again, "doesn't start")),
                              (held(True, writes=False), (none, "Start them in the torrent client"), (again,))):
            self.assertRegex(text, '"fix": "(Free|Start) ')               # what to do comes first
            for x in yes:
                self.assertIn(x, text)
            for x in no:
                self.assertNotIn(x, text)
        job(False)                                                      # no run comes, whatever the switch says: only the button
        for on in (True, False):
            text = held(False, on=on)
            self.assertIn("Start the torrents paused for low space… starts them now. " + no_job, text)
            for x in (off, again, stays):
                self.assertNotIn(x, text)
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        with open(os.path.join(self.svc.state_dir, T.SPACE_PAUSE_STATE), "w") as fh:
            json.dump({"paused": {H1: {"at": "2026-12-10T12:00:00", "name": "A"}}}, fh)
        self.assertNotIn("its next run starts every one", text)
        # the page's one date style, never the raw ISO string
        self.assertNotIn("2026-12-10T12:00", it["detail"])
        self.assertRegex(it["detail"], r"^since (\d+ (min|h|days) ago|just now|yesterday|in .+|\d{4}-\d\d-\d\d \d\d:\d\d|"
                         r"(today|tomorrow|[A-Z][a-z]{2} \d{1,2}(?: \d{4})?) \d\d:\d\d)")
        self.assertEqual(self.svc._ago("not a time"), "?")
        self.assertIn("--target=space", self.svc._client_act_args({"target": "space"}, "qbit-space-resume")[0])
        with self.assertRaises(ValueError):
            self.svc._client_act_args({"target": H1}, "qbit-space-resume")


class ForceImportJournalAndCap(unittest.TestCase):
    def test_journal_keeps_ids_and_base_names_only(self):
        body = {"name": "ManualImport", "importMode": "copy", "files": [
            {"path": "/data/torrents/Show.S01/Show.S01E01.mkv", "seriesId": 4, "episodeIds": [10, 11],
             "downloadId": "ABC", "quality": {"quality": {"name": "x"}}, "languages": [{"id": 1}]}]}
        j = T._act_journal_body("POST", "/command", body)
        self.assertEqual(j["downloadId"], "ABC")
        self.assertEqual(j["files"], [{"file": "Show.S01E01.mkv", "seriesId": 4, "episodeIds": [10, 11]}])
        self.assertNotIn("/data/torrents", json.dumps(j))
        self.assertNotIn("quality", json.dumps(j["files"]))
        r = T._act_journal_body("POST", "/command", {"name": "ManualImport", "importMode": "copy", "files": [
            {"path": "/m/Movie (2020)/m.mkv", "movieId": 3, "downloadId": "D"}]})
        self.assertEqual(r["files"], [{"file": "m.mkv", "movieId": 3}])

    def test_service_refuses_more_than_the_cap(self):
        ok = {"files": [{"file": "a"}] * T.FORCE_IMPORT_MAX}
        S.force_import_check(ok)
        with self.assertRaises(ValueError):
            S.force_import_check({"files": [{"file": "a"}] * (T.FORCE_IMPORT_MAX + 1)})
        with self.assertRaises(ValueError):
            S.force_import_check({"files": []})


class UnpackerrUrl(unittest.TestCase):
    def test_url_is_one_value(self):
        T.sweep_extras_check({"unpackerr": {"url": "http://unpackerr:5656"}})
        for bad in ("http://unpackerr:5656\nx", "http://user:pw@unpackerr:5656", "http://unpackerr:5656 x"):
            with self.assertRaises(T.Abort):
                T.sweep_extras_check({"unpackerr": {"url": bad}})


if __name__ == "__main__":
    unittest.main()
