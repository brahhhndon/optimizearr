"""Keep it fixed (1.0.7): the standing approvals. Each switch is off by default, turned on only through its red danger
confirm (a tick box the service checks; arrtool acts only on a switch the config sets to exactly true), applies the
same fix as the single button through that button's own gate, capped a run, journaled first with the single fix's
Undo, never fights a value someone else set (two in a row stand it down for that library), and shows a dry run.
Offline fakes only. Run: python3 -m unittest discover -s tests -v"""
import copy, datetime, io, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AB  # noqa: E402

ROOT = os.path.dirname(HERE)


def kargs(apply=False):
    return type("A", (), {"apply": apply, "only": None})()


class KFBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = {"instances": {"rad": {"app": "radarr", "mode": "tiered"},
                                  "ro": {"app": "radarr", "mode": "protect"}}, "keep_fixed": {}}
        self.model = AB.FakeModel(self.cfg, self.tmp)
        self.rad = AB.FakeApp("radarr", "rad", False, {
            "/indexer/3": AB.indexer(3, "A (Prowlarr)"), "/indexer/4": AB.indexer(4, "B (Prowlarr)"),
            "/indexer/9": AB.indexer(9, "Nzb", protocol="usenet"),
            "/delayprofile/1": {"id": 1, "preferredProtocol": "usenet", "enableUsenet": True, "enableTorrent": True,
                                "tags": [], "order": 2147483647},
            "/downloadclient": [{"id": 1, "protocol": "torrent", "enable": True}]})
        self.prowlarr = AB.FakeApp(records={"/indexer/5": AB.indexer(5, "Slow", priority=25),
                                            "/indexer/6": AB.indexer(6, "Fast", priority=25)})
        self.connected = []
        self.files = {"fake_4k_labels": [], "audio_language": []}
        self.file_calls = []

    def _get_list(self, orig):
        app = self.rad

        def send(method, path, data):
            if method == "GET" and path == "/delayprofile":
                return [copy.deepcopy(v) for k, v in sorted(app.records.items()) if k.startswith("/delayprofile/")]
            return orig(method, path, data)
        return send

    def fake_files(self, kind):
        def run(model, ns):
            self.file_calls.append((kind, list(ns.file or []), ns.apply, ns.understood, ns.max))
            rows = self.files[kind]
            if ns.file:
                specs = set(ns.file)
                out = []
                for r in rows:
                    spec = (f"{r['library']}:{r['file']}:{r['from_id']}:{r['video']}" if kind == "fake_4k_labels" else
                            f"{r['library']}:{r['file']}:{r['from']}:no-language")
                    if spec in specs:
                        out.append(dict(r, result="set") if ns.apply else r)
                rows = out[:ns.max]
            print(json.dumps({"ok": True, "rows": rows, "refused": [], "journal": "res-label-1.jsonl"}))
            return 0
        return run

    def run_kf(self, apply=True):
        self.rad._send = self._get_list(AB.FakeApp._send.__get__(self.rad))
        clients = {"rad": (self.rad, "radarr", "5.0")}

        def conn(model, only=None, **k):
            self.connected.append(list(only or []))
            return {n: clients[n] for n in only or [] if n in clients}
        out = io.StringIO()
        with mock.patch.object(T, "connect", conn), \
                mock.patch.object(T, "prowlarr_act_client", lambda model: self.prowlarr), \
                mock.patch.object(T, "banner", lambda *a, **k: None), \
                mock.patch.object(T, "cmd_fix_resolution_label", self.fake_files("fake_4k_labels")), \
                mock.patch.object(T, "cmd_relabel_replace", self.fake_files("audio_language")), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_keep_fixed(self.model, kargs(apply))
        self.out = out.getvalue()
        self.assertNotIn(AB.APIKEY, self.out)
        with open(os.path.join(self.tmp, T.KEEP_FIXED_REPORT)) as fh:
            return json.load(fh)

    def journal(self):
        d = os.path.join(self.tmp, "journals")
        text = ""
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            with open(os.path.join(d, f)) as fh:
                text += fh.read()
        self.assertNotIn(AB.APIKEY, text)
        self.assertNotIn(AB.COOKIE, text)
        return [json.loads(x) for x in text.splitlines()]

    def reject(self, i):
        return T.fix_get(self.rad.records[f"/indexer/{i}"], "fields." + T.REJECT_BLOCKLISTED_FIELD)[1]


class OffByDefault(KFBase):
    def test_nothing_written_while_off(self):
        rep = self.run_kf(apply=True)
        self.assertEqual(self.rad.sent, [])
        self.assertEqual(self.prowlarr.sent, [])
        self.assertEqual(self.journal(), [])
        e = rep["switches"]["reject_blocklisted"]
        self.assertFalse(e["on"])
        # the dry run: what it would do, read only
        self.assertEqual(sorted((r["id"], r["state"]) for r in e["rows"]), [(3, "would"), (4, "would")])
        self.assertEqual([r["state"] for r in rep["switches"]["prefer_torrent"]["rows"]], ["would"])
        self.assertIn("KEEP IT FIXED: 0 switches on", self.out)
        self.assertNotIn("KEEP FIXED DONE", self.out)

    def test_only_exactly_true_turns_one_on(self):
        for v in ("true", 1, "yes", None):
            self.assertFalse(T.keep_fixed_on({"keep_fixed": {"reject_blocklisted": v}}, "reject_blocklisted"))
        self.assertTrue(T.keep_fixed_on({"keep_fixed": {"reject_blocklisted": True}}, "reject_blocklisted"))
        self.assertFalse(T.keep_fixed_on({"keep_fixed": {"nope": True}}, "nope"))
        self.assertEqual(T.keep_fixed_conf_errors({"keep_fixed": {"reject_blocklisted": "true"}}),
                         ["keep_fixed.reject_blocklisted must be true or false"])
        self.assertTrue(T.keep_fixed_conf_errors({"keep_fixed": {"other": True}}))
        self.assertEqual(T.keep_fixed_conf_errors({"keep_fixed": {s: False for s in T.KEEP_FIXED_SWITCHES}}), [])

    def test_dry_run_never_writes_even_when_on(self):
        self.cfg["keep_fixed"] = {s: True for s in T.KEEP_FIXED_SWITCHES}
        self.run_kf(apply=False)
        self.assertEqual(self.rad.sent, [])
        self.assertEqual(self.journal(), [])

    def test_read_only_libraries_are_never_read_for_a_change(self):
        self.cfg["keep_fixed"] = {"reject_blocklisted": True}
        self.run_kf()
        self.assertTrue(all("ro" not in c for c in self.connected))
        self.assertEqual(T.kf_libraries(self.model), ["rad"])


class RejectBlocklisted(KFBase):
    def setUp(self):
        super().setUp()
        self.cfg["keep_fixed"] = {"reject_blocklisted": True}

    def test_sets_through_the_single_fix_gate_journaled_with_undo(self):
        rep = self.run_kf()
        self.assertIs(self.reject(3), True)
        self.assertIs(self.reject(4), True)
        self.assertEqual(T.fix_get(self.rad.records["/indexer/3"], "fields.apiKey")[1], AB.APIKEY)   # nothing else
        self.assertEqual([x[0] for x in self.rad.sent], ["PUT", "PUT"])
        rows = self.journal()
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok", "attempt", "ok"])
        fx = rows[1]["fix"]
        self.assertEqual((fx["do"], fx["via"], fx["instance"], fx["target"], fx["before"], fx["after"]),
                         ("indexer-reject-blocklisted", "keep-fixed", "rad", 3, False, True))
        self.assertTrue(rows[1]["what"].startswith("Keep it fixed: rad:"))
        self.assertIn("KEEP FIXED DONE: turned on Reject Blocklisted Torrent Hashes for 2 indexers in rad", self.out)
        self.assertEqual(rep["switches"]["reject_blocklisted"]["counts"]["set"], 2)
        # its Undo is the single fix's own: the old value is the latest journaled before
        self.assertEqual(T.fix_journaled_before(os.path.join(self.tmp, "journals"), "indexer-reject-blocklisted",
                                                "rad", 3), (True, False))
        # the next run has nothing to do
        self.rad.sent.clear()
        self.run_kf()
        self.assertEqual(self.rad.sent, [])

    def test_a_refused_indexer_is_named_and_the_rest_go_on(self):
        """C3-1: the app tests an enabled indexer before it saves it; one it refuses never keeps the others waiting"""
        self.rad.fail_test = {3}
        rep = self.run_kf()
        self.assertEqual((self.reject(3), self.reject(4)), (False, True))
        rows = {r["id"]: r for r in rep["switches"]["reject_blocklisted"]["rows"]}
        self.assertEqual({k: r["state"] for k, r in rows.items() if k in (3, 4)}, {3: "error", 4: "set"})
        self.assertIn("rad tested it and refused the save: Unable to connect", rows[3]["why"])
        self.assertNotIn("site.example", json.dumps(rep))
        self.assertEqual(list(T.kf_load(self.model)["switches"]["reject_blocklisted"]["items"]), ["rad:4"])
        self.rad.fail_test = set()                                  # it answers again: the next run sets it
        self.run_kf()
        self.assertIs(self.reject(3), True)

    def test_the_gate_refuses_another_field(self):
        self.rad.safe_actions = True
        self.rad.fix_writes = [{"kind": "field", "method": "PUT", "path": "/indexer/3", "read": "/indexer/3",
                                "field": "fields." + T.REJECT_BLOCKLISTED_FIELD, "value": True}]
        rec = self.rad.get("/indexer/3")
        with self.assertRaises(T.Abort):
            self.rad.put("/indexer/3", dict(T.fix_set(rec, "fields." + T.REJECT_BLOCKLISTED_FIELD, True), priority=1))

    def test_no_answer_keeps_what_was_set_and_goes_on(self):
        # the second indexer's change times out: the first one stays recorded as this switch's own (so a revert of it
        # counts), the report is written and the other switches run
        self.cfg["keep_fixed"]["prefer_torrent"] = True
        orig = AB.FakeApp._send.__get__(self.rad)
        def lost(method, path, data):
            if (method, path) in self.lose:
                raise TimeoutError("timed out")
            return orig(method, path, data)
        self.lose = {("PUT", "/indexer/4")}
        with mock.patch.object(AB.FakeApp, "_send", lambda s, *a: lost(*a) if s is self.rad else None):
            rep = self.run_kf()
        e = rep["switches"]["reject_blocklisted"]
        self.assertEqual({r["id"]: r["state"] for r in e["rows"]}, {3: "set", 4: "error"})
        self.assertEqual(list(T.kf_load(self.model)["switches"]["reject_blocklisted"]["items"]), ["rad:3"])
        self.assertEqual(self.rad.records["/delayprofile/1"]["preferredProtocol"], "torrent")
        # an app that doesn't answer the read is a row, not a crash
        self.lose = {("GET", "/indexer")}
        with mock.patch.object(AB.FakeApp, "_send", lambda s, *a: lost(*a) if s is self.rad else None):
            rep = self.run_kf()
        self.assertEqual(rep["switches"]["reject_blocklisted"]["rows"][0]["state"], "error")

    def test_no_answer_to_the_look_after_a_write_is_still_set(self):
        # the app took the change and only the read back timed out: it is this switch's own, so a later change by hand
        # is left alone
        orig = AB.FakeApp._send.__get__(self.rad)

        def lost(method, path, data):
            if (method, path) == ("GET", "/indexer/3") and any(x[:2] == ("PUT", path) for x in self.rad.sent):
                raise TimeoutError("timed out")
            return orig(method, path, data)
        with mock.patch.object(AB.FakeApp, "_send", lambda s, *a: lost(*a) if s is self.rad else None):
            rep = self.run_kf()
        self.assertEqual({r["id"]: r["state"] for r in rep["switches"]["reject_blocklisted"]["rows"]}, {3: "set", 4: "set"})
        self.rad.records["/indexer/3"] = AB.indexer(3, "A (Prowlarr)")
        self.rad.sent.clear()
        rep = self.run_kf()
        self.assertEqual(rep["switches"]["reject_blocklisted"]["rows"][0]["state"], "left")
        self.assertEqual((self.rad.sent, self.reject(3)), ([], False))

    def test_a_crash_in_a_later_switch_keeps_what_the_first_set(self):
        self.cfg["keep_fixed"]["prefer_torrent"] = True
        with mock.patch.object(T, "kf_prefer_torrent", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_kf()
        self.assertEqual(sorted(T.kf_load(self.model)["switches"]["reject_blocklisted"]["items"]), ["rad:3", "rad:4"])

    def test_cap_per_run(self):
        for i in range(10, 70):
            self.rad.records[f"/indexer/{i}"] = AB.indexer(i, f"X{i}")
        rep = self.run_kf()
        c = rep["switches"]["reject_blocklisted"]["counts"]
        self.assertEqual(c["set"], T.KEEP_FIXED_CAPS["reject_blocklisted"])
        self.assertEqual(c["over"], 62 - T.KEEP_FIXED_CAPS["reject_blocklisted"])
        self.assertEqual(sum(1 for x in self.rad.sent if x[0] == "PUT"), 50)

    def test_changed_back_is_left_alone_and_two_stand_it_down(self):
        self.run_kf()
        # a Prowlarr sync turns both off again
        for i in (3, 4):
            self.rad.records[f"/indexer/{i}"] = AB.indexer(i, f"{'AB'[i - 3]} (Prowlarr)")
        self.rad.sent.clear()
        rep = self.run_kf()
        self.assertEqual(self.rad.sent, [])                                   # never fought
        rows = rep["switches"]["reject_blocklisted"]["rows"]
        self.assertTrue(all(r["state"] == "left" and "Prowlarr's sync set it back" in r["why"] for r in rows))
        self.assertEqual(rep["switches"]["reject_blocklisted"]["stood_down"], ["rad"])
        self.assertIn("KEEP FIXED STOOD DOWN: Reject Blocklisted Torrent Hashes in rad", self.out)
        self.assertIn("Turn it on in Prowlarr", self.out)                  # not "off and on again": that would fight it
        self.assertNotIn("off and on again", self.out)
        # a new indexer in a stood-down library: left alone too
        self.rad.records["/indexer/12"] = AB.indexer(12, "New")
        rep = self.run_kf()
        self.assertEqual(self.rad.sent, [])
        new = [r for r in rep["switches"]["reject_blocklisted"]["rows"] if r["id"] == 12][0]
        self.assertEqual(new["state"], "left")
        self.assertIn("stopped for this library", new["why"])
        # turned off, then on again: it starts again (the two it set and saw changed stay left alone)
        self.cfg["keep_fixed"]["reject_blocklisted"] = False
        self.run_kf()
        self.cfg["keep_fixed"]["reject_blocklisted"] = True
        rep = self.run_kf()
        self.assertIs(self.reject(12), True)
        self.assertIs(self.reject(3), False)

    def test_an_indexer_added_by_hand_is_never_blamed_on_prowlarr(self):
        for i in (3, 4):
            self.rad.records[f"/indexer/{i}"] = AB.indexer(i, f"Own {i}")
        self.run_kf()
        for i in (3, 4):
            self.rad.records[f"/indexer/{i}"] = AB.indexer(i, f"Own {i}")
        rows = self.run_kf()["switches"]["reject_blocklisted"]["rows"]
        self.assertTrue(all("changed by someone else" in r["why"] for r in rows), rows)
        self.assertNotIn("Prowlarr", self.out)
        self.assertIn("off and on again", self.out)

    def test_one_revert_does_not_stand_down(self):
        self.run_kf()
        self.rad.records["/indexer/3"] = AB.indexer(3, "A (Prowlarr)")
        rep = self.run_kf()
        self.assertEqual(rep["switches"]["reject_blocklisted"]["stood_down"], [])

    def test_a_record_that_cant_be_read_stops_the_run(self):
        """1.2.10 (C15-1): taken as empty, it set again what the owner changed back, and wrote over the file"""
        path = os.path.join(self.tmp, T.KEEP_FIXED_STATE)
        for text in ('{"broken', "[]"):
            with open(path, "w") as fh:
                fh.write(text)
            with self.assertRaises(T.Abort) as cm:
                self.run_kf()
            self.assertIn("move it aside to start fresh", str(cm.exception))
            self.assertEqual((self.rad.sent, _testenv.read(path)), ([], text))
        os.remove(path)                                                         # none yet: a first run
        self.run_kf()
        self.assertTrue(self.rad.sent)

    def test_a_journal_that_cant_be_read_stops_the_switch(self):
        jd = os.path.join(self.tmp, "journals")
        os.makedirs(os.path.join(jd, "actions-20261210.jsonl"))                 # a folder: opening it fails
        rep = self.run_kf()
        self.assertEqual(self.rad.sent, [])
        self.assertIn("actions-20261210.jsonl can't be read", rep["switches"]["reject_blocklisted"]["note"])

    def test_an_undo_from_the_page_is_left_alone(self):
        jd = os.path.join(self.tmp, "journals")
        os.makedirs(jd)
        with open(os.path.join(jd, "actions-20261201.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": "2026-12-01T10:00:00", "phase": "ok", "fix": {
                "do": "indexer-reject-blocklisted", "instance": "rad", "target": 3, "before": True,
                "after": False}}) + "\n")
        rep = self.run_kf()
        r3 = [r for r in rep["switches"]["reject_blocklisted"]["rows"] if r["id"] == 3][0]
        self.assertEqual(r3["state"], "left")
        self.assertIs(self.reject(3), False)
        self.assertIs(self.reject(4), True)


class PreferTorrent(KFBase):
    def setUp(self):
        super().setUp()
        self.cfg["keep_fixed"] = {"prefer_torrent": True}

    def test_sets_torrent_while_no_usenet_client(self):
        self.run_kf()
        self.assertEqual(self.rad.records["/delayprofile/1"]["preferredProtocol"], "torrent")
        fx = [r for r in self.journal() if r["phase"] == "ok"][0]["fix"]
        self.assertEqual((fx["do"], fx["via"], fx["before"], fx["after"]), ("delay-protocol", "keep-fixed",
                                                                            "usenet", "torrent"))

    def test_any_usenet_client_leaves_it(self):
        self.rad.records["/downloadclient"].append({"id": 2, "protocol": "usenet", "enable": False})
        rep = self.run_kf()
        self.assertEqual(self.rad.sent, [])
        self.assertIn("Usenet download client", rep["switches"]["prefer_torrent"]["rows"][0]["why"])


class Priorities(KFBase):
    def setUp(self):
        super().setUp()
        self.cfg["keep_fixed"] = {"indexer_priorities": True}
        with open(os.path.join(self.tmp, "scorecard.json"), "w") as fh:
            json.dump({"at": "2026-12-13T06:30:00",
                       "indexer_health": {"rows": [{"id": 5, "name": "Slow"}, {"id": 6, "name": "Fast"}]},
                       "indexers": [{"indexer": "Slow", "priority": 25, "suggest": 50},
                                    {"indexer": "Fast", "priority": 25, "suggest": 22}]}, fh)

    def test_steps_at_most_five_weekly(self):
        rep = self.run_kf()
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 30)
        self.assertEqual(self.prowlarr.records["/indexer/6"]["priority"], 22)
        oks = [r["fix"] for r in self.journal() if r["phase"] == "ok"]
        self.assertTrue(all(f["do"] == "indexer-priority" and f["via"] == "keep-fixed" and f["instance"] == ""
                            for f in oks))
        self.assertEqual(rep["switches"]["indexer_priorities"]["counts"]["set"], 2)
        # the next run in the same week waits
        self.prowlarr.sent.clear()
        rep = self.run_kf()
        self.assertEqual(self.prowlarr.sent, [])
        self.assertIn("weekly", rep["switches"]["indexer_priorities"]["note"])

    def test_a_refused_indexer_doesnt_stop_or_use_up_the_week(self):
        self.prowlarr.fail_test = {5, 6}
        rep = self.run_kf()
        self.assertEqual(rep["switches"]["indexer_priorities"]["counts"].get("set", 0), 0)
        self.assertFalse(T.kf_load(self.model)["switches"]["indexer_priorities"].get("last_write"))
        self.prowlarr.fail_test = {5}
        self.run_kf()
        self.assertEqual([self.prowlarr.records[f"/indexer/{i}"]["priority"] for i in (5, 6)], [25, 22])
        self.assertTrue(T.kf_load(self.model)["switches"]["indexer_priorities"].get("last_write"))

    def test_set_by_hand_since_is_left_alone(self):
        self.run_kf()
        st = T.kf_load(self.model)
        st["switches"]["indexer_priorities"]["last_write"] = "2026-01-01T00:00:00"
        T.kf_save(self.model, st)
        self.prowlarr.records["/indexer/5"]["priority"] = 40           # the owner, in Prowlarr
        self.prowlarr.sent.clear()
        rep = self.run_kf()
        r5 = [r for r in rep["switches"]["indexer_priorities"]["rows"] if r["id"] == 5][0]
        self.assertEqual(r5["state"], "left")
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 40)
        self.assertNotIn(("PUT", "/indexer/5"), [(m, p) for m, p, _b in self.prowlarr.sent])


class Files(KFBase):
    def setUp(self):
        super().setUp()
        self.files["fake_4k_labels"] = [
            {"library": "rad", "file": 11, "title": "Old (2001)", "name": "a.mkv", "from": "WEBDL-2160p",
             "from_id": 18, "to": "WEBDL-1080p", "to_id": 3, "video": "1920x800"}]
        self.files["audio_language"] = [
            {"library": "rad", "file": 21, "title": "Native (2010)", "name": "n.mkv", "from": "LEGACY264",
             "to": "LEGACYREPLACE", "original": "English"},
            {"library": "rad", "file": 22, "title": "Foreign (2011)", "name": "f.mkv", "from": "LEGACY264",
             "to": "LEGACYREPLACE", "original": "French"}]

    def fixed_drop_out(self):
        """the fake arr: a file the switch set no longer shows in the single fix's dry run"""
        done = {(c[0], spec) for c in self.file_calls if c[2] for spec in c[1]}
        for kind in self.files:
            self.files[kind] = [r for r in self.files[kind] if (kind, (
                f"{r['library']}:{r['file']}:{r['from_id']}:{r['video']}" if kind == "fake_4k_labels" else
                f"{r['library']}:{r['file']}:{r['from']}:no-language")) not in done]

    def again(self):
        """the next day's run (the file switches read every file at most about once a day)"""
        st = T.kf_load(self.model)
        for s_ in ("fake_4k_labels", "audio_language"):
            st["switches"][s_]["files_at"] = ""
        T.kf_save(self.model, st)
        self.file_calls.clear()
        self.day = getattr(self, "day", 0) + 1
        later = T.now() + datetime.timedelta(days=self.day)
        with mock.patch.object(T, "now", lambda: later):
            return self.run_kf()

    def test_files_there_when_turned_on_are_fixed_too(self):
        self.cfg["keep_fixed"] = {"fake_4k_labels": True, "audio_language": True}
        rep = self.run_kf()
        applied = [c for c in self.file_calls if c[2]]
        self.assertEqual(applied, [("fake_4k_labels", ["rad:11:18:1920x800"], True, True, 25),
                                   ("audio_language", ["rad:21:LEGACY264:no-language"], True, True, 50)])
        self.assertEqual([r["state"] for r in rep["switches"]["fake_4k_labels"]["rows"]], ["set"])
        foreign = [r for r in rep["switches"]["audio_language"]["rows"] if r["id"] == 22][0]
        self.assertEqual(foreign["state"], "left")                  # the original-language rule still holds
        self.assertIn("French", foreign["why"])
        self.assertIn("KEEP FIXED DONE:", self.out)

    def test_read_only_library_is_never_listed(self):
        self.cfg["keep_fixed"] = {"fake_4k_labels": True}
        self.run_kf()
        self.assertTrue(self.connected and all("ro" not in c for c in self.connected))

    def test_off_dry_run_counts_every_file_and_writes_nothing(self):
        self.files["fake_4k_labels"] = [
            {"library": "rad", "file": 100 + i, "title": f"T{i}", "name": f"{i}.mkv", "from": "WEBDL-2160p",
             "from_id": 18, "to": "WEBDL-1080p", "to_id": 3, "video": "1920x800"} for i in range(30)]
        rep = self.run_kf()
        self.assertEqual([c for c in self.file_calls if c[2]], [])
        c = rep["switches"]["fake_4k_labels"]["counts"]
        self.assertEqual((c["would"], c["over"], c["old"]), (25, 5, 0))
        self.assertEqual(S.keep_fixed_backlog(rep["switches"]["fake_4k_labels"]), 30)

    def test_cap_works_through_them_oldest_found_first_across_runs(self):
        self.cfg["keep_fixed"] = {"fake_4k_labels": True}
        self.files["fake_4k_labels"] = [
            {"library": "rad", "file": 200 - i, "title": f"T{i}", "name": f"{i}.mkv", "from": "WEBDL-2160p",
             "from_id": 18, "to": "WEBDL-1080p", "to_id": 3, "video": "1920x800"} for i in range(60)]
        rep = self.run_kf()
        first = [c for c in self.file_calls if c[2]][0][1]
        self.assertEqual(len(first), T.KEEP_FIXED_CAPS["fake_4k_labels"])
        self.assertEqual(first[0], "rad:141:18:1920x800")              # lowest file id first on a first run
        c = rep["switches"]["fake_4k_labels"]["counts"]
        self.assertEqual((c["set"], c["over"]), (25, 35))
        self.fixed_drop_out()
        # a file found later waits for the ones found before it, whatever its id
        self.files["fake_4k_labels"].append(
            {"library": "rad", "file": 5, "title": "New", "name": "new.mkv", "from": "WEBDL-2160p", "from_id": 18,
             "to": "WEBDL-1080p", "to_id": 3, "video": "1920x1080"})
        rep = self.again()
        second = [c for c in self.file_calls if c[2]][0][1]
        self.assertEqual(len(second), 25)
        self.assertNotIn("rad:5:18:1920x1080", second)
        self.assertFalse(set(first) & set(second))
        self.fixed_drop_out()
        rep = self.again()
        third = [c for c in self.file_calls if c[2]][0][1]
        self.assertEqual(len(third), 11)                                 # the last 10 old ones, then the new one
        self.assertEqual(third[-1], "rad:5:18:1920x1080")
        self.fixed_drop_out()
        rep = self.again()
        self.assertEqual([c for c in self.file_calls if c[2]], [])        # done: nothing left
        self.assertEqual(T.kf_load(self.model)["switches"]["fake_4k_labels"]["found"], {})

    def test_a_leftover_baseline_is_ignored(self):
        # a 1.0.7 build before this listed the files there when the switch went on: they are fixed now too
        os.makedirs(self.tmp, exist_ok=True)
        with open(os.path.join(self.tmp, T.KEEP_FIXED_STATE), "w") as fh:
            json.dump({"switches": {"fake_4k_labels": {"baseline": ["rad:11"], "items": {}},
                                    "audio_language": {"baseline": ["rad:21", "rad:22"]}}}, fh)
        self.cfg["keep_fixed"] = {"fake_4k_labels": True, "audio_language": True}
        self.run_kf()
        applied = sorted(spec for c in self.file_calls if c[2] for spec in c[1])
        self.assertEqual(applied, ["rad:11:18:1920x800", "rad:21:LEGACY264:no-language"])
        with open(os.path.join(self.tmp, T.KEEP_FIXED_STATE)) as fh:
            self.assertNotIn("baseline", fh.read())                     # dropped at the save

    def new_files(self):
        self.cfg["keep_fixed"] = {"fake_4k_labels": True, "audio_language": True}
        self.run_kf()
        self.fixed_drop_out()
        self.files["fake_4k_labels"].append(
            {"library": "rad", "file": 12, "title": "New (2024)", "name": "b.mkv", "from": "WEBDL-2160p",
             "from_id": 18, "to": "WEBDL-1080p", "to_id": 3, "video": "1920x1080"})
        self.files["audio_language"] += [
            {"library": "rad", "file": 23, "title": "New native", "name": "x.mkv", "from": "LEGACY264",
             "to": "LEGACYREPLACE", "original": "English"},
            {"library": "rad", "file": 24, "title": "New foreign", "name": "y.mkv", "from": "LEGACY264",
             "to": "LEGACYREPLACE", "original": "Japanese"}]
        return self.again()

    def test_new_ones_get_the_single_fix_with_its_cap(self):
        rep = self.new_files()
        applied = [c for c in self.file_calls if c[2]]
        self.assertEqual(applied, [("fake_4k_labels", ["rad:12:18:1920x1080"], True, True, 25),
                                   ("audio_language", ["rad:23:LEGACY264:no-language"], True, True, 50)])
        foreign = [r for r in rep["switches"]["audio_language"]["rows"] if r["id"] == 24][0]
        self.assertEqual(foreign["state"], "left")
        self.assertIn("Japanese", foreign["why"])
        self.assertIn("KEEP FIXED DONE:", self.out)

    def test_a_label_put_back_is_left_alone(self):
        self.new_files()
        self.files["fake_4k_labels"].append(            # file 12, set by the switch, listed at 2160p again
            {"library": "rad", "file": 12, "title": "New (2024)", "name": "b.mkv", "from": "WEBDL-2160p",
             "from_id": 18, "to": "WEBDL-1080p", "to_id": 3, "video": "1920x1080"})
        rep = self.again()
        r12 = [r for r in rep["switches"]["fake_4k_labels"]["rows"] if r["id"] == 12][0]
        self.assertEqual(r12["state"], "left")
        self.assertEqual([c for c in self.file_calls if c[2] and c[0] == "fake_4k_labels"], [])

    def test_files_of_a_run_that_was_cut_off_are_known_from_its_journal(self):
        """1.3.0 (171b): the restart came before the switch's own record; then the owner pressed Undo this run…"""
        self.cfg["keep_fixed"] = {"fake_4k_labels": True, "audio_language": True}
        for name, kind, fid, phase in (("res-label-20261201-100000.jsonl", T.RESLABEL_KIND, 11, "ok"),
                                       ("replace-label-20261201-100000.jsonl", T.REPLABEL_KIND, 21, "error")):
            j = T.Journal(os.path.join(self.tmp, "journals", name))
            j.write("rad", "PUT", "/x", {}, {}, phase=phase, file=fid, kind=kind)
        rep = self.run_kf()
        self.assertEqual([c[0] for c in self.file_calls if c[2]], ["audio_language"])     # a refused write set nothing
        r11 = [r for r in rep["switches"]["fake_4k_labels"]["rows"] if r["id"] == 11][0]
        self.assertEqual((r11["state"], r11["why"]), ("left", "put back by someone else since it was set: left alone"))
        st = T.kf_load(self.model)["switches"]["fake_4k_labels"]
        self.assertEqual((sorted(st["items"]), st["reverts"].get("rad") or 0), (["rad:11"], 0))   # not a stand-down's count
        rep = self.again()
        self.assertEqual([c for c in self.file_calls if c[2] and c[0] == "fake_4k_labels"], [])

    def test_card_and_confirm_say_the_count(self):
        self.files["fake_4k_labels"] = [
            {"library": "rad", "file": 100 + i, "title": f"T{i}", "name": f"{i}.mkv", "from": "WEBDL-2160p",
             "from_id": 18, "to": "WEBDL-1080p", "to_id": 3, "video": "1920x800"} for i in range(6)]
        self.run_kf()
        n = S.keep_fixed_backlog_of(self.tmp, "fake_4k_labels")
        self.assertEqual(n, 6)
        self.assertIsNone(S.keep_fixed_backlog_of(self.tmp, "prefer_torrent"))
        on = S.writer_switch_confirm_text("keep_fixed.fake_4k_labels", "on", {}, backlog=n)
        self.assertIn("6 files now, then new ones as they arrive, at most 25 a run", on)
        self.assertNotIn("take", on.split("Files it would change")[1].split("</p>")[0])
        big = S.writer_switch_confirm_text("keep_fixed.audio_language", "on", {}, backlog=120)
        self.assertIn("120 files now, then new ones as they arrive, at most 50 a run, so the 120 there now take 3 runs",
                      big)
        self.assertIn("the files there now as well as new ones",
                      S.writer_switch_confirm_text("keep_fixed.fake_4k_labels", "on", {}))
        self.assertNotIn("Files it would change", S.writer_switch_confirm_text("keep_fixed.prefer_torrent", "on", {}))
        rep = S.keep_fixed_view(type("Svc", (), {"state_dir": self.tmp})(), {})
        h = S.render_keep_fixed({"keep_fixed": rep, "switches": {}})
        self.assertIn("Turned on, it changes 6 files now, then new ones as they arrive, at most 25 a run.", h)


class ServiceSide(unittest.TestCase):
    """the switches on the page: red confirm, writer-switch lists, write-gates.md, Roll back's words, the job"""
    def test_every_switch_is_a_page_writer_switch(self):
        for s in T.KEEP_FIXED_SWITCHES:
            key = f"keep_fixed.{s}"
            self.assertIn(key, S.PAGE_SWITCHES)
            card, _lbl, word, tick = S.PAGE_SWITCHES[key]
            self.assertEqual(card, "keep_fixed")
            self.assertTrue(word.endswith("on…") and tick.startswith("I understand"))
            self.assertIn(("keep_fixed", s), S.WRITER_SWITCH_KEYS)
            self.assertIn(("keep_fixed", s), S.ROLLBACK_SWITCH_WORDS)
            self.assertFalse(S.page_switch_on({}, key))

    def test_write_gates_lists_them(self):
        with open(os.path.join(ROOT, "docs", "write-gates.md")) as fh:
            g = fh.read()
        self.assertIn("## Keep it fixed", g)
        for s in T.KEEP_FIXED_SWITCHES:
            self.assertIn(f"keep_fixed.{s}", g)

    def test_turning_on_is_a_red_confirm_and_off_is_plain(self):
        c = {"instances": {}}
        for s in T.KEEP_FIXED_SWITCHES:
            sw = f"keep_fixed.{s}"
            on = S.writer_switch_confirm_text(sw, "on", c)
            self.assertIn("Undo", on)
            self.assertIn(str(T.KEEP_FIXED_CAPS[s]), on)
            off = S.writer_switch_confirm_text(sw, "off", c)
            self.assertNotEqual(on, off)
            m, _w = S.config_mutation({"section": "writer_switch", "switch": sw, "enabled": "on"}, c)
            m(c)
            self.assertIs(c["keep_fixed"][s], True)
            self.assertEqual([k for k, *_ in S.writers_turned_on({}, c) if k == sw], [sw])

    def test_job_is_never_run_now_and_applies_only_with_a_switch_on(self):
        self.assertNotIn("keep-fixed", S.RUN_NOW)
        self.assertNotIn("keep-fixed", S.WEBHOOK_JOBS)
        self.assertEqual(S.JOB_ARGS["keep-fixed"], ["keep-fixed"])
        self.assertIsNotNone(S.keep_fixed_apply_hold({}, None))
        self.assertIsNotNone(S.keep_fixed_apply_hold({"keep_fixed": {"reject_blocklisted": "true"}}, None))
        self.assertIsNone(S.keep_fixed_apply_hold({"keep_fixed": {"reject_blocklisted": True}}, None))
        self.assertIsNotNone(S.keep_fixed_apply_hold({"keep_fixed": {"reject_blocklisted": True}}, "broken"))
        # date_fix_libraries is the service's own config change: on alone, the job needs no --apply
        self.assertIsNotNone(S.keep_fixed_apply_hold({"keep_fixed": {"date_fix_libraries": True}}, None))



class Page(unittest.TestCase):
    def view(self, on=(), rows=None):
        return {"blocks": {}, "switches": {f"keep_fixed.{k}": k in on for k in T.KEEP_FIXED_SWITCHES},
                "keep_fixed": {"at": "2026-12-15T10:00:00", "switches": {
                    "reject_blocklisted": {"on": "reject_blocklisted" in on, "rows": rows or [], "stood_down": ["rad"],
                                           "note": ""}}}}

    def test_rules_tab_has_the_card_with_each_switch_and_its_dry_run(self):
        rows = [{"library": "rad", "name": "<script>x</script>", "before": False, "after": True, "state": "would",
                 "why": ""}]
        h = S.render_integration_forms(self.view(rows=rows), rules=True)
        self.assertIn("id='int-keep_fixed'", h)
        for k in T.KEEP_FIXED_SWITCHES:
            self.assertIn(f"id='sw-keep_fixed-{k}'", h)
        self.assertEqual(h.count("Turn on…"), len(T.KEEP_FIXED_SWITCHES))
        self.assertIn("Dry run: 1 would change", h)
        self.assertNotIn("<script>x", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIn("Stopped for rad", h)

    def test_an_on_switch_says_what_it_does_and_offers_turn_off(self):
        h = S.render_integration_forms(self.view(on=("prefer_torrent",)), rules=True)
        self.assertIn("1 on", h)
        self.assertIn("Turn off…", h)

    def test_keep_this_fixed_links(self):
        libs = {"rad": {"app": "radarr", "mode": "tiered"}}
        rows = S.fleet_rows("arr", "rad", [{"key": "indexer-blocklist", "ref": {"indexers": [3]}},
                                          {"key": "delay-profile", "ref": {"delay": 1, "to": "torrent"}},
                                          {"key": "propers"}], "", "radarr", libs)
        self.assertEqual(rows[0]["link"], (S.keep_fixed_href("reject_blocklisted"), "Keep it fixed"))
        self.assertEqual(rows[1]["link"], (S.keep_fixed_href("prefer_torrent"), "Keep it fixed"))
        self.assertNotIn("link", rows[2])
        self.assertTrue(S.keep_fixed_href("x").startswith("/settings?tab=rules"))
        self.assertEqual(S.with_keep_fixed("", "fake_4k_labels"), "")
        self.assertIn("Keep it fixed", S.with_keep_fixed("<button>b</button>", "fake_4k_labels"))
        # a Read only library has no button, so no link either
        self.assertNotIn("link", S.fleet_rows("arr", "rad", [{"key": "indexer-blocklist", "ref": {"indexers": [3]}}],
                                              "", "radarr", libs, read_only=True)[0])

    def test_form_goes_back_to_its_switch(self):
        self.assertEqual(S.settings_form_back({"section": "writer_switch", "switch": "keep_fixed.prefer_torrent"},
                                              "rules"),
                         "/settings?tab=rules&open=keep_fixed#sw-keep_fixed-prefer_torrent")

    def test_job_words_and_group(self):
        self.assertEqual(S.job_label("keep-fixed")[0], "Keep it fixed")
        self.assertEqual(S.schedule_group("keep-fixed"), S.SCHEDULE_WRITERS_GROUP)
        self.assertIn("keep-fixed", S.CONFIG_HELD_WRITERS)


class DateFix(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.write_check(["Movies", "TV"])
        self.cfg = {"plex": {"url": "http://plex", "sections": ["Movies"]}, "keep_fixed": {}}

    def write_check(self, fed):
        secs = [{"title": t, "type": "movie", "key": str(i), "roots": [f"/m/{t}"]} for i, t in
                enumerate(["Movies", "TV", "Kids"])]
        with open(os.path.join(self.tmp, "plex-check.json"), "w") as fh:
            json.dump({"sections": secs, "instances": {f"a{i}": {"roots": [f"/m/{t}"]} for i, t in enumerate(fed)}},
                      fh)

    def svc(self):
        test = self

        class Svc:
            state_dir = self.tmp
            cfg = self.cfg
            saved = []

            def report_only_on(self):
                return S.arrtool.report_only_conf_on(test.cfg)

            def save_config(self, mutate, what):
                mutate(test.cfg)
                self.saved.append(what)
                return "instances-1.json"

            def log(self, _n):
                return io.StringIO()
        return Svc()

    def test_off_never_changes_the_config(self):
        sv = self.svc()
        words, _ = S.Service.keep_fixed_date_fix(sv, S.datetime.datetime(2026, 12, 15, 10))
        self.assertEqual((words, sv.saved, self.cfg["plex"]["sections"]), ("", [], ["Movies"]))
        rows = S.keep_fixed_view(sv, self.cfg)["switches"]["date_fix_libraries"]["rows"]
        self.assertEqual([(r["id"], r["state"]) for r in rows], [("TV", "old")])

    def test_baseline_then_newly_fed_is_added_journaled_and_a_removal_is_left_alone(self):
        self.cfg["keep_fixed"]["date_fix_libraries"] = True
        sv = self.svc()
        t = S.datetime.datetime(2026, 12, 15, 10)
        self.assertEqual(S.Service.keep_fixed_date_fix(sv, t)[0], "")          # TV unticked when turned on: yours
        self.write_check(["Movies", "TV", "Kids"])                             # Kids is newly fed
        words, _ = S.Service.keep_fixed_date_fix(sv, t)
        self.assertIn("Kids", words)
        self.assertEqual(self.cfg["plex"]["sections"], ["Movies", "Kids"])
        with open(os.path.join(self.tmp, "journals", "keep-fixed-20261215.jsonl")) as fh:
            phases = [json.loads(x)["phase"] for x in fh]
        self.assertEqual(phases, ["attempt", "ok"])
        # the owner unticks it: never added again
        self.cfg["plex"]["sections"] = ["Movies"]
        sv.saved.clear()
        words, stood = S.Service.keep_fixed_date_fix(sv, t)
        self.assertEqual((words, sv.saved, self.cfg["plex"]["sections"]), ("", [], ["Movies"]))

    def test_report_only_never_saves_the_config(self):
        self.cfg["keep_fixed"]["date_fix_libraries"] = True
        sv = self.svc()
        t = S.datetime.datetime(2026, 12, 15, 10)
        S.Service.keep_fixed_date_fix(sv, t)                                   # baseline
        self.write_check(["Movies", "TV", "Kids"])
        self.cfg["report_only"] = {"enabled": True}
        words, _ = S.Service.keep_fixed_date_fix(sv, t)
        self.assertEqual((words, sv.saved, self.cfg["plex"]["sections"]), ("", [], ["Movies"]))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "journals", "keep-fixed-20261215.jsonl")))
        rows = S.keep_fixed_view(sv, self.cfg)["switches"]["date_fix_libraries"]["rows"]
        self.assertIn(("Kids", "would"), [(r["id"], r["state"]) for r in rows])

    def test_a_server_with_none_chosen_is_left_to_the_owner(self):
        self.cfg["plex"]["sections"] = []
        self.cfg["keep_fixed"]["date_fix_libraries"] = True
        self.assertEqual(S.date_fix_candidates(self.cfg, S.media_known_libraries(self.tmp)), [])

    def test_the_notice_is_one_a_run_with_every_change(self):
        got = []

        class Stub:
            def keep_fixed_date_fix(self, end):
                return "added Kids to the plex date fix's libraries", []

            def alert(self, key, msg, level=None):
                got.append((key, msg, level))

            def log(self, n):
                return io.StringIO()
        S.Service.keep_fixed_after(Stub(), ["KEEP FIXED STOOD DOWN: Fake 4K labels in rad: x",
                                            "KEEP FIXED DONE: turned on Reject Blocklisted Torrent Hashes for 2 "
                                            "indexers in rad", "KEEP IT FIXED: 1 switch on"],
                                   S.datetime.datetime(2026, 12, 15))
        self.assertEqual([g[0] for g in got], ["keep fixed stood down", "keep fixed"])
        self.assertIn("2 indexers in rad; added Kids", got[1][1])
        self.assertEqual(got[1][2], "low")
        self.assertIn("keep fixed", S.EVERY_RUN_ALERTS)


class JobTurnedOn(unittest.TestCase):
    """the keep-fixed job off to on (Schedule, Roll back…) while a switch is on is a writer turning on: red confirm"""
    OFF = {"service": {"jobs": {"keep-fixed": {"enabled": False}}}}

    def test_schedule_save(self):
        cfg = copy.deepcopy(self.OFF)
        self.assertEqual(S.schedule_turning_on({"en_keep-fixed": "on"}, cfg), [])       # no switch on: reads only
        cfg["keep_fixed"] = {"prefer_torrent": True}
        got = S.schedule_turning_on({"en_keep-fixed": "on"}, cfg)
        self.assertEqual([k for k, _ in got], ["keep-fixed"])
        self.assertIn(S.KEEP_FIXED_JOB_DOES, S.schedule_danger_text(got))
        self.assertEqual(S.schedule_turning_on({}, cfg), [])                            # stays off
        self.assertEqual(S.schedule_turning_on({"en_keep-fixed": "on"}, {"keep_fixed": {"prefer_torrent": True}}),
                         [])                                                           # already on

    def test_roll_back(self):
        old = copy.deepcopy(self.OFF)
        old["keep_fixed"] = {"prefer_torrent": True}
        new = {"keep_fixed": {"prefer_torrent": True}}
        self.assertEqual([k for k, *_ in S.writers_turned_on(old, new)], ["keep-fixed"])
        self.assertEqual(S.writers_turned_on(self.OFF, {}), [])
        # the switch turns on too: listed once for the switch, once for the job
        self.assertEqual([k for k, *_ in S.writers_turned_on(self.OFF, new)],
                         ["keep_fixed.prefer_torrent", "keep-fixed"])


class ConfirmTiming(unittest.TestCase):
    def test_the_jobs_real_timing(self):
        on = S.writer_switch_confirm_text("keep_fixed.prefer_torrent", "on", {})
        self.assertIn("From its next run (daily at 04:20)", on)
        self.assertNotIn("6 hours", on)
        c = {"service": {"jobs": {"keep-fixed": {"at": "02:10", "weekday": "sun"}}}}
        self.assertIn("every Sun at 02:10", S.writer_switch_confirm_text("keep_fixed.prefer_torrent", "on", c))
        self.assertIn("once a day", S.writer_switch_confirm_text("keep_fixed.fake_4k_labels", "on", {}))
        off = {"service": {"jobs": {"keep-fixed": {"enabled": False}}}}
        self.assertIn("its job is off", S.writer_switch_confirm_text("keep_fixed.prefer_torrent", "on", off))


class AgeAfterAZoneChange(unittest.TestCase):
    def test_a_future_stamp_reads_as_expired(self):
        t = T.datetime.datetime(2026, 12, 15, 10)
        self.assertEqual(T._kf_age_s("2026-12-15T09:00:00", t), 3600)
        self.assertIsNone(T._kf_age_s("2026-12-15T15:00:00", t))      # the clock went back: expired, never "wait"
        self.assertIsNone(T._kf_age_s("", t))
        self.assertIsNone(T._kf_age_s("2026-12-15T09:00:00+00:00", t))   # aware vs naive: unreadable, expired


class OddReport(unittest.TestCase):
    """a keep-fixed-report.json of another shape (a hand edit, an older run) never fails Settings → Rules"""
    def test_odd_shapes_render(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        sv = type("Svc", (), {"state_dir": tmp})()
        for rep in ([], 5, {"switches": 5}, {"at": 3, "switches": {"reject_blocklisted": {"rows": 5}}},
                    {"switches": {"reject_blocklisted": {"rows": [{"state": None}, {"state": "would"}, 3],
                                                         "stood_down": "ab", "note": 4}}}):
            with open(os.path.join(tmp, T.KEEP_FIXED_REPORT), "w") as fh:
                json.dump(rep, fh)
            v = S.keep_fixed_view(sv, {})
            h = S.render_keep_fixed({"keep_fixed": v, "switches": {}})
            self.assertIn("id='int-keep_fixed'", h)


class RecordedAndRechecked(unittest.TestCase):
    """W2: a run that changed something: the decisions log (auto) and each fix's own re-check"""
    def test_record(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(tmp, T.KEEP_FIXED_REPORT), "w") as fh:
            json.dump({"switches": {"prefer_torrent": {"on": True, "rows": [
                {"library": "rad", "id": 4, "name": "Default", "state": "set"},
                {"library": "rad", "id": 5, "name": "Other", "state": "would"}]}}}, fh)
        calls = []

        class Svc:
            state_dir = tmp

            def recheck_after(self, kind, key, scope=None, block=None, refs=None, **kw):
                calls.append((kind, key, scope or block, refs))
        end = S.datetime.datetime(2026, 12, 15, 4, 30)
        S.Service.keep_fixed_record(Svc(), "added Kids to the plex date fix's libraries", end)
        led, _ = S.decisions_read(tmp)
        self.assertEqual({k: v["state"] for k, v in led["items"].items()},
                         {"keepfixed:prefer_torrent": "auto", "keepfixed:date_fix_libraries": "auto"})
        self.assertIn("prefer torrents", led["items"]["keepfixed:prefer_torrent"]["what"])
        self.assertEqual(calls[0], ("act", "delay-protocol", None,
                                    [{"scope": "rad", "item": 4, "do": "delay-protocol"}]))
        self.assertEqual(calls[1][:3], ("section", "integration", "plex"))
        self.assertIn("(Keep it fixed)", S.render_decisions_log(led["log"]))
        for _sw, (do, _w) in S.KEEP_FIXED_RECHECK.items():
            self.assertIn(do, S.RECHECK_ACTS)


if __name__ == "__main__":
    unittest.main()
