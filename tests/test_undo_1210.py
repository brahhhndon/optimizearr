"""1.2.10: Keep it fixed and the owner's own Undo, a label run that stops at a read, an Undo of a record that has another
name now, and Monitor's answer when the number is another title. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_apps_buttons as AB  # noqa: E402
import test_keep_fixed as KF  # noqa: E402
import test_low_score_real as LR  # noqa: E402
import test_p6_remux_label as RM  # noqa: E402
import test_res_label as RL  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def only_own(cls):
    """a class that borrows a parent's fixture runs only its own tests"""
    for b in cls.__mro__[1:]:
        for k in vars(b):
            if k.startswith("test_") and k not in vars(cls):
                setattr(cls, k, None)
    return cls


def failing_read(at, words="HTTP 503 for GET /moviefile"):
    """_reslabel_read that fails at the call with this number (1 is the first)"""
    orig, calls = T._reslabel_read, []

    def read(cli, app, fid):
        calls.append(fid)
        if len(calls) == at:
            raise RuntimeError(words)
        return orig(cli, app, fid)
    return mock.patch.object(T, "_reslabel_read", read)


@only_own
class PriorityPutBack(KF.Priorities):
    def rows(self, *fixes):
        jd = os.path.join(self.tmp, "journals")
        os.makedirs(jd, exist_ok=True)
        with open(os.path.join(jd, "actions-20261201.jsonl"), "w") as fh:
            for i, f in enumerate(fixes):
                fh.write(json.dumps({"at": f"2026-12-01T10:00:0{i}", "phase": "ok", "fix": dict(
                    {"do": "indexer-priority", "instance": "", "target": 5, "name": "Slow", "field": "priority"}, **f)}) + "\n")

    def slow(self):
        rep = self.run_kf()
        return [r for r in rep["switches"]["indexer_priorities"]["rows"] if r["id"] == 5][0]

    def test_an_undo_of_the_suggested_button_stays(self):
        self.rows({"via": "indexer-suggested", "before": 25, "after": 50}, {"before": 50, "after": 25})
        r = self.slow()
        self.assertEqual((r["state"], self.prowlarr.records["/indexer/5"]["priority"]), ("left", 25))
        self.assertIn("put back or set from this page", r["why"])
        self.assertEqual(self.prowlarr.records["/indexer/6"]["priority"], 22)            # the other one goes on
        # and after the journals were cleared by age
        jd = os.path.join(self.tmp, "journals")
        for f in os.listdir(jd):
            os.remove(os.path.join(jd, f))
        st = T.kf_load(self.model)
        st["switches"]["indexer_priorities"]["last_write"] = ""
        T.kf_save(self.model, st)
        r = self.slow()
        self.assertEqual((r["state"], r["why"]), ("left", "put back or set from this page: left alone"))
        self.assertFalse(T.kf_load(self.model)["switches"]["indexer_priorities"]["reverts"].get("Prowlarr"))

    def test_the_buttons_and_the_switchs_own_steps_go_on(self):
        for via in ("indexer-suggested", "keep-fixed"):
            self.prowlarr.records["/indexer/5"]["priority"] = 25
            self.rows({"via": via, "before": 20, "after": 25})
            self.assertFalse(T.kf_priority_yours(os.path.join(self.tmp, "journals"), 5, 25), via)
        self.assertEqual(self.slow()["state"], "set")

    def test_an_older_press_whose_value_is_gone_doesnt_count(self):
        self.rows({"before": 25, "after": 50})
        self.assertFalse(T.kf_priority_yours(os.path.join(self.tmp, "journals"), 5, 25))


@only_own
class KeepFixedStopped(KF.Files):
    def test_a_stopped_run_records_what_was_set(self):
        self.cfg["keep_fixed"] = {"fake_4k_labels": True}
        self.files["fake_4k_labels"].append(dict(self.files["fake_4k_labels"][0], file=12, name="b.mkv"))
        real = self.fake_files

        def fake(kind):
            run = real(kind)

            def stopped(model, ns):
                if not ns.apply:
                    return run(model, ns)
                rows = self.files[kind]
                print(json.dumps({"ok": False, "rows": [dict(rows[0], result="set"), rows[1]], "journal": "res-label-1.jsonl"}))
                return 1
            return stopped
        with mock.patch.object(self, "fake_files", fake):
            rep = self.run_kf()
        rows = {r["id"]: r for r in rep["switches"]["fake_4k_labels"]["rows"]}
        self.assertEqual((rows[11]["state"], rows[12]["state"]), ("set", "error"))
        self.assertIn("not sent", rows[12]["why"])
        self.assertEqual(list(T.kf_load(self.model)["switches"]["fake_4k_labels"]["items"]), ["rad:11"])

    def test_a_library_is_recorded_before_the_next_one(self):
        rows = [{"library": n, "id": i, "spec": f"{n}:{i}:18:1920x800", "state": "would"} for n, i in (("a", 1), ("b", 2))]

        def call(fn, model, **kw):
            if kw["file"][0].startswith("b:"):
                raise RuntimeError("HTTP 503")
            return {"ok": True, "rows": [{"library": "a", "file": 1, "result": "set", "to_id": 3}], "journal": "j"}
        sst = {"items": {}}
        with mock.patch.object(T, "_kf_call", call), self.assertRaises(RuntimeError):
            T.kf_files_apply(None, "fake_4k_labels", rows, sst, T.now())
        self.assertEqual((list(sst["items"]), rows[0]["state"], rows[1]["state"]), (["a:1"], "set", "would"))

    def test_a_refusal_stops_its_own_library_only_and_says_so(self):
        rows = [{"library": n, "id": i, "spec": f"{n}:{i}:18:1920x800", "state": "would"} for n, i in (("a", 1), ("a", 2), ("b", 3))]

        def call(fn, model, **kw):
            if kw["file"][0].startswith("a:"):
                return {"ok": False, "rows": [{"library": "a", "file": 1, "result": "error"}, {"library": "a", "file": 2}]}
            return {"ok": True, "rows": [{"library": "b", "file": 3, "result": "set", "to_id": 3}], "journal": "j"}
        with mock.patch.object(T, "_kf_call", call):
            T.kf_files_apply(None, "fake_4k_labels", rows, {"items": {}}, T.now())
        self.assertEqual([r["state"] for r in rows], ["error", "error", "set"])
        self.assertIn("This library stopped here; any other library went on", rows[0]["why"])
        self.assertIn("this library stopped before it", rows[1]["why"])


@only_own
class LabelRunStops(RL.Command):
    def test_a_failed_read_keeps_the_report(self):
        f = self.file(12)
        self.file(13).update({k: json.loads(json.dumps(f[k])) for k in ("quality", "mediaInfo")})
        with failing_read(4):                            # two for the list, one before the first write, then this one
            rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
                apply=True, understood=True, file=["radarr:12:19:1920x800", "radarr:13:19:1920x800"]))
        res = self.last(out)
        self.assertEqual((rc, res["ok"], [r.get("result") for r in res["rows"]]), (1, False, ["set", None]))
        self.assertIn("couldn't be read, so nothing was sent for it", " ".join(res["summary"]))
        self.assertNotIn("may or may not", " ".join(res["summary"]))
        self.assertTrue(res["journal"])

    def test_no_answer_and_then_a_library_that_cant_be_read(self):
        """nothing confirmed as set, but something was sent: the report stays"""
        real = T.connect

        def two(model, only=None, **kw):
            got = real(model, ["radarr"], **kw)
            return dict(got, zz=got["radarr"])
        self.model.c["instances"]["zz"] = dict(self.model.c["instances"]["radarr"])
        with mock.patch.object(T, "connect", two), failing_read(3), mock.patch.object(
                T, "journaled_write", side_effect=TimeoutError("no answer")):
            rc, out = self.run_cmd(T.cmd_fix_resolution_label, **self.args(
                apply=True, understood=True, file=["radarr:12:19:1920x800", "zz:12:19:1920x800"]))
        res = self.last(out)
        self.assertEqual((rc, res["ok"], [r.get("result") for r in res["rows"]]), (1, False, ["error"]))


@only_own
class RealGroupRunStops(LR.Command):
    def test_a_failed_read_keeps_the_report(self):
        self.plan_apply()
        self.on()
        with failing_read(4):
            rc, res = self.run_real(apply=True, understood=True, file=[self.DUB, self.SUB])
        self.assertEqual((rc, res["ok"], [r.get("result") for r in res["rows"]]), (1, False, ["set", None]))
        self.assertIn("couldn't be read, so nothing was sent for it", " ".join(res["summary"]))


@only_own
class RemuxRunStops(RM.Command):
    def test_a_failed_read_keeps_the_report_and_renames_what_was_set(self):
        cls, orig, seen = type(self.radarr), type(self.radarr).get, []

        def get(me, path, *a, **k):
            if path.startswith("/moviefile/"):
                seen.append(path)
                if len(seen) == 4:
                    raise RuntimeError("HTTP 503 for GET /moviefile")
            return orig(me, path, *a, **k)
        with mock.patch.object(cls, "get", get):
            rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(
                file=["radarr:12:Bluray-1080p", "radarr:13:Bluray-1080p"], apply=True, understood=True))
        res = self.last(out)
        self.assertEqual((rc, res["ok"]), (1, False), out)
        self.assertIn("1 set to their quality and renamed; 1 not set", " ".join(res["summary"]))
        self.assertIn("couldn't be read, so nothing was sent for it", " ".join(res["summary"]))
        self.assertEqual(self.file(12)["quality"]["quality"]["name"], "Bluray-1080p")


class UndoByName(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)

    def row(self, **fix):
        with open(os.path.join(self.dir, "actions-20261201.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": "2026-12-01T10:00:00", "phase": "ok", "fix": dict(
                {"do": "indexer-disable", "instance": "rad", "target": 3, "before": True, "after": False}, **fix)}) + "\n")

    def test_another_name_is_refused(self):
        self.row(name="A")
        ask = lambda name, v=True: T.fix_undo_refusal(self.dir, "indexer-disable", "rad", 3, v, "rad", name, "Enabled")  # noqa: E731
        self.assertEqual(ask("A"), ("", False))
        why, everything = ask("B")
        self.assertIn("This was changed on A. rad now calls it B, so it was renamed or it is another one. Nothing was sent.", why)
        self.assertFalse(everything)
        self.assertTrue(ask("A", False)[1])                          # not the old value: the whole press stops, as before
        self.row()                                                    # a row that holds no name: as before
        self.assertEqual(ask("B"), ("", False))


@only_own
class UndoOfAnApp(AB.ActFixBase):
    def test_the_buttons_undo_is_refused_and_sends_nothing(self):
        self.prowlarr.fail_test = set()
        self.run_act(do="indexer-priority", target="5")
        self.prowlarr.records["/indexer/5"]["name"] = "Another"
        self.prowlarr.sent.clear()
        with self.assertRaisesRegex(T.Abort, "Prowlarr now calls it Another, .* set Priority back to 25 in Prowlarr"):
            self.run_act(do="indexer-priority", target="5", value="25")
        self.assertEqual(self.prowlarr.sent, [])

    def test_an_undo_to_the_buttons_own_value_checks_too(self):
        with self.assertRaisesRegex(T.Abort, "not the old value"):
            self.run_act(do="indexer-priority", target="5", value="50")
        self.assertEqual(self.prowlarr.sent, [])

    def test_one_renamed_indexer_doesnt_refuse_the_others(self):
        do = "indexer-reject-blocklisted"
        self.run_act(do=do, instance="rad", target="3,4")
        self.rad.records["/indexer/3"]["name"] = "Another"
        self.assertIn("Not changed: Another", self.run_act(do=do, instance="rad", target="3,4", value="false", preview=True)[
            "preview"]["note"])
        res = self.run_act(do=do, instance="rad", target="3,4", value="false")
        self.assertEqual([r["name"] for r in res["refused"]], ["Another"])
        on = [T.fix_get(self.rad.records[f"/indexer/{i}"], "fields." + T.REJECT_BLOCKLISTED_FIELD)[1] for i in (3, 4)]
        self.assertEqual(on, [True, False])


@only_own
class MonitorNamesIt(SC.Act):
    def press(self, title):
        movie = {"id": 12, "title": "Made Up", "monitored": True, "qualityProfileId": 4, "path": "/m/X"}
        c = SC.client(safe=False)
        c._send = lambda m, p, d: json.loads(json.dumps(movie)) if m == "GET" else {}
        return self.run_act({"kr": (c, "radarr", "5.0")}, do="unmonitor", item=12, title=title)["message"]

    def test_the_title_there_now(self):
        self.assertEqual(self.press("Made Up (2001)"), "kr: Made Up (2001) is now unmonitored")
        self.assertIn("Made Up (the button said Other Film) is now unmonitored", self.press("Other Film"))
        self.assertIn("(that number is Made Up now)", self.journal()[-1]["what"])

    def test_a_longer_title_isnt_the_same_one(self):
        same = lambda live, label: T._same_row_title(live, label, "radarr")  # noqa: E731
        self.assertTrue(same("It", "It (2017)") and same("Made Up", "Made Up · S02E03") and same("Foo (2005)", "Foo (2005)"))
        self.assertFalse(same("It", "Italian Film (2017)") or same("Made Up", "Made Up Too"))

    def test_the_library_and_a_year_of_its_own(self):
        """Unmonitor in radarr… and Delete this copy… add the library; a title can end in a year itself"""
        same = lambda live, label: T._same_row_title(live, label, "radarr")  # noqa: E731
        for live, label in (("Made Up", "Made Up (1986) in radarr"), ("Made Up", "Made Up in radarr"),
                            ("Foo (2024)", "Foo (2024) S01"), ("Foo (2024)", "Foo (2024) S01 in radarr"),
                            ("Foo (2024)", "Foo (2024) (2024) S01E02"), ("Lost in radarr", "Lost in radarr")):
            self.assertTrue(same(live, label), label)
        self.assertFalse(same("Made Up", "Made Ups (1986) in radarr"))
        self.assertEqual(self.press("Made Up (2001) in kr"), "kr: Made Up (2001) in kr is now unmonitored")


if __name__ == "__main__":
    unittest.main()
