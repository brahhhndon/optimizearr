"""Undo this run… for Relabel… and the upgrade search's two repair jobs (1.3.0, M7-2; docs/write-gates.md, "Undo a
media-server run"): undo-labels --page and repair-quality --undo --page, old values only, every refusal. Made-up names."""
import glob, json, os, re, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_undo_gates as UG  # noqa: E402

LAB = "labels-20261209-101010.jsonl"
REP = "sweep-repairs-20261209.jsonl"
QUA = "sweep-quality-20261209.jsonl"


class PageUndo(RV.Base):
    """arrtool undo-labels --page"""
    def setUp(self):
        super().setUp()
        for i, name in ((12, "Quiet Harbor (2016) x265-Silence.mkv"), (13, "Paper Lanterns (2002) x265-Silence.mkv")):
            self.file(i).update(releaseGroup="10bit-Silence", relativePath=name)

    def file(self, i):
        return next(f for f in self.radarr.files if f["id"] == i)

    def groups(self):
        return {f["id"]: f.get("releaseGroup") for f in self.radarr.files}

    def relabel(self):
        rc, out = self.run_cmd(T.cmd_relabel_files, library="radarr", stored="10bit-Silence", found="Silence",
                               max=T.RELABEL_MAX, page=True, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        return os.path.join(self.model.state_dir, "journals", json.loads(out.strip().splitlines()[-1])["journal"])

    def undo(self, j, **kw):
        rc, out = self.run_cmd(T.cmd_undo_labels, **dict({"journal": j, "page": True, "apply": False, "understood": False}, **kw))
        return rc, json.loads(out.strip().splitlines()[-1])

    def own(self):
        return glob.glob(os.path.join(self.model.state_dir, "journals", "labels-undo-*.jsonl"))

    def write(self, rows, name=REP):
        path = os.path.join(self.model.state_dir, "journals", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def row(self, i=12, old="10bit-Silence", new="Silence", **kw):
        return dict({"at": "2026-12-09T10:10:10", "instance": "radarr", "method": "PUT", "path": f"/moviefile/{i}",
                     "body": {"releaseGroup": new}, "old": {"releaseGroup": old}, "phase": "ok"}, **kw)

    def test_a_library_that_is_gone_or_down_is_counted_and_the_rest_goes_on(self):
        self.file(12).update(releaseGroup="Silence")
        j = self.write([self.row(), self.row(70, instance="old-radarr"), self.row(70, instance="old-radarr"), self.row(71, instance="old-radarr")])
        for apply in (False, True):
            rc, res = self.undo(j, apply=apply, understood=apply)
            self.assertEqual((rc, res["ok"], len(res["rows"])), (0, True, 1), res)
            self.assertIn("1 file(s) ", res["summary"][-1])
            self.assertIn("; 2 skipped in old-radarr (no longer in the config)", res["summary"][-1])
        self.assertEqual(self.groups()[12], "10bit-Silence")
        # nothing answers: refused as a whole, as before
        with mock.patch.object(T, "connect", side_effect=T.Abort("not found / not reachable: old-radarr")):
            rc, res = self.undo(self.write([self.row(70, instance="old-radarr")], "sweep-repairs-20261210.jsonl"))
        self.assertEqual((rc, res["ok"]), (1, False))
        self.assertIn("old-radarr", res["summary"][-1])

    def test_one_that_is_down_is_named_as_that(self):
        real = T.connect

        def connect(model, only=None, **kw):
            if "sonarr" in only:
                T.die("not found / not reachable: sonarr (connection refused)")
            return real(model, only, **kw)
        rows = [self.row(), self.row(70, instance="sonarr", path="/episodefile/70")]
        q = [dict(self.row(instance="sonarr", path="/episodefile/editor"), body={"episodeFileIds": [i]}) for i in (4, 5)]
        with mock.patch.object(T, "connect", connect):
            self.assertEqual(T.undo_connect(self.model, rows)[1], "; 1 skipped in sonarr (it can't be reached)")
            self.assertEqual(T.undo_connect(self.model, rows + q)[1], "; 3 skipped in sonarr (it can't be reached)")

    def test_dry_run_lists_then_apply_puts_the_old_groups_back(self):
        before = self.groups()
        j = self.relabel()
        after = self.groups()
        rc, res = self.undo(j)
        self.assertEqual((rc, res["ok"], res["apply"], len(res["rows"])), (0, True, False, 2), res)
        self.assertEqual({(r["change"], r["from"], r["to"]) for r in res["rows"]},
                         {("release group (radarr)", "Silence", "10bit-Silence")})
        self.assertEqual(self.groups(), after)                          # the dry run wrote nothing
        self.assertEqual(self.own(), [])
        sent = len(self.radarr.writes)
        rc, res = self.undo(j, apply=True, understood=True)
        self.assertEqual((rc, res["ok"]), (0, True), res)
        self.assertEqual(self.groups(), before)
        self.assertEqual({m for m, _ in self.radarr.writes[sent:]}, {"PUT"})      # no rename, no search
        with open(self.own()[0]) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"] * 2)
        for r in rows:
            self.assertEqual((r["body"], r["old"]), ({"releaseGroup": "10bit-Silence"}, {"releaseGroup": "Silence"}))
            self.assertEqual(r["undo_of"], os.path.basename(j))
        rc, res = self.undo(j)                                          # a second press finds nothing
        self.assertEqual(res["rows"], [])
        self.assertIn("2 left alone (their group changed since)", res["summary"][-1])

    def test_apply_needs_understood_and_reads_nothing_first(self):
        j = self.relabel()
        after = self.groups()
        with mock.patch.object(T, "undo_journal", side_effect=AssertionError("read")), self.assertRaises(T.Abort) as e:
            self.undo(j, apply=True)
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.groups(), after)

    def test_a_group_changed_since_and_a_file_that_is_gone_stay(self):
        j = self.relabel()
        self.file(12)["releaseGroup"] = "Other"
        self.radarr.files = [f for f in self.radarr.files if f["id"] != 13]
        rc, res = self.undo(j, apply=True, understood=True)
        self.assertEqual((rc, res["rows"]), (0, []))
        self.assertIn("1 left alone (their group changed since); 1 no longer exist", res["summary"][-1])
        self.assertEqual(self.file(12)["releaseGroup"], "Other")

    def test_another_title_under_the_number_stays(self):
        j = self.relabel()
        self.file(12)["dateAdded"] = "2099-01-01T00:00:00Z"
        rc, res = self.undo(j, apply=True, understood=True)
        self.assertEqual(len(res["rows"]), 1)
        self.assertEqual(self.file(12)["releaseGroup"], "Silence")

    def test_only_release_groups_of_applied_rows(self):
        """another field, another path, a refused or unanswered attempt, a naming change: never sent back by the page"""
        self.file(12)["releaseGroup"] = "Silence"
        r = self.row
        bad = [r(old=None) | {"old": {"releaseGroup": "x", "sceneName": "y"}}, r(path="/config/naming/1"), r(phase="attempt"),
               r(phase="error"), r(path="/moviefile/12/../13"), r(method="POST"), r() | {"old": None},
               r(path="/episodefile/12"), r() | {"body": {"releaseGroup": "Silence", "quality": {}}}]
        for x in bad:
            sent = len(self.radarr.writes)
            rc, res = self.undo(self.write([x]), apply=True, understood=True)
            self.assertEqual((res["rows"], len(self.radarr.writes)), ([], sent), x)

    def test_a_days_journal_holds_a_file_twice(self):
        self.file(12)["releaseGroup"] = "Silence"
        j = self.write([self.row(old=""), self.row(old="")])
        rc, res = self.undo(j)
        self.assertEqual([(r["from"], r["to"]) for r in res["rows"]], [("Silence", "(none)")])
        rc, res = self.undo(j, apply=True, understood=True)
        self.assertEqual((len(res["rows"]), self.file(12)["releaseGroup"]), (1, ""))

    def test_the_cap(self):
        j = self.relabel()
        with mock.patch.object(T, "RELABEL_MAX", 1):
            rc, res = self.undo(j, apply=True, understood=True)
            self.assertEqual(len(res["rows"]), 1)
            self.assertIn("1 more past this run's cap of 1: undo again for them", res["summary"][-1])
            rc, res = self.undo(j, apply=True, understood=True)          # the next press takes the next one
            self.assertEqual(len(res["rows"]), 1)
        self.assertEqual({self.groups()[i] for i in (12, 13)}, {"10bit-Silence"})

    def test_a_library_that_is_read_only_now(self):
        j = self.relabel()
        self.model.c["instances"]["radarr"]["mode"] = "protect"
        rc, res = self.undo(j, apply=True, understood=True)
        self.assertEqual(res["rows"], [])
        self.assertIn("2 left as they are (the library is Read only now)", res["summary"][-1])
        self.assertEqual(self.groups()[12], "Silence")

    def test_a_refusal_stops_and_says_what_was_done(self):
        j = self.relabel()
        real, n = T.journaled_write, []

        def write(*a, **k):
            n.append(1)
            if len(n) == 2:
                raise RuntimeError("PUT /moviefile/12: HTTP 400")
            return real(*a, **k)
        with mock.patch.object(T, "journaled_write", write):
            rc, res = self.undo(j, apply=True, understood=True)
        self.assertEqual((rc, res["ok"], len(res["rows"])), (1, False, 1))
        self.assertIn("stopped: ", " ".join(res["summary"]))
        self.assertIn("1 file(s) put back", res["summary"][-1])

    def test_the_command_line_is_unchanged(self):
        j = self.relabel()
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=j, apply=True)
        self.assertIn("2 record(s) restored", out)
        self.assertNotIn('"rows"', out)
        self.assertEqual(self.own(), [])


class Specs(unittest.TestCase):
    def test_which_journals(self):
        for name, argv, job in ((LAB, ["undo-labels"], "relabel-files"), (REP, ["undo-labels"], "sweep"),
                                (QUA, ["repair-quality", "--undo"], "sweep")):
            sp = S.undo_spec(name)
            self.assertEqual((sp["argv"], sp["job"]), (argv, job))
            for bad in ("../" + name, name + "\n", name.replace(".jsonl", ".json")):
                self.assertIsNone(S.undo_spec(bad), bad)
        for bad in ("labels-undo-20261209-101010.jsonl", "sweep-20261209-101010.jsonl", "scenenames-20261209-101010.jsonl",
                    "rename-20261209-101010.jsonl", "sweep-repairs.jsonl", "labels-20261209.jsonl"):
            self.assertIsNone(S.undo_spec(bad), bad)
        self.assertIsNone(S.journal_undo("labels-undo-20261209-101010.jsonl", "/x"))     # an undo has no undo
        self.assertIn("Relabel files undo", S.journal_words("labels-undo-20261209-101010.jsonl"))

    def test_the_confirm_says_what_comes_after(self):
        said = {n: S.render_undo_confirm(dict(UG.dry(1), journal=n, label="x", back="/activity"))
                for n in (LAB, REP, QUA)}
        self.assertIn("/fix?area=group", said[LAB])
        self.assertIn("can set a group again", said[REP])
        self.assertIn("renames the files back", said[QUA])
        for h in said.values():
            self.assertIn("dlg-bad", h)
            self.assertNotIn("(held)", h)

    def test_relabels_own_confirm_names_the_button(self):
        h = S.render_relabel_confirm({"library": "radarr", "stored": "", "found": "Silence", "row": "r",
                                      "rows": [{"id": 1, "title": "Quiet Harbor", "file": "x.mkv", "to": "Silence"}]})
        self.assertIn("Undo this run…", h)
        self.assertNotIn("not from the page", h)


class Service(UG.UndoService):
    def test_dry_run_tick_and_fixed_arguments(self):
        self.start()
        self.svc.sweep_alive = lambda: False                            # start() has the upgrade search running
        ck = self.login()
        for name, argv in ((LAB, ["undo-labels"]), (REP, ["undo-labels"]), (QUA, ["repair-quality", "--undo"])):
            self.ran.clear()
            path = os.path.join(self.jd, name)
            with open(path, "w") as fh:
                fh.write("{}\n")
            code, body, _ = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": name, "back": "/activity"})
            self.assertEqual((code, "dlg-bad" in body.decode()), (200, True))
            self.assertEqual(self.ran[0][-len(argv) - 2:], argv + [path, "--page"])
            code, _, h = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": name, "back": "/activity", "confirmed": "1"})
            self.assertIn("error=", h["Location"])                      # no tick: refused, nothing run
            self.assertEqual(len(self.ran), 1)
            code, _, h = self.req("POST", S.UNDO_POST, self.html(ck),
                                  {"journal": name, "back": "/activity", "confirmed": "1", "understood": "1"})
            self.assertTrue(h["Location"].startswith("/activity?msg="), h["Location"])
            self.assertEqual(self.ran[1][-len(argv) - 4:], argv + [path, "--page", "--apply", "--understood"])

    def test_not_while_the_search_writes_its_journal(self):
        self.start()
        ck = self.login()
        for name in (REP, QUA):
            with open(os.path.join(self.jd, name), "w") as fh:
                fh.write("{}\n")
            # the page's own search, and one started on the command line (it holds arrtool's lock)
            for how in ({"sweep_alive": lambda: True}, {"sweep_lock_held": lambda: 4242}):
                for more in ({}, {"confirmed": "1", "understood": "1"}):
                    with mock.patch.multiple(self.svc, **how):
                        _, _, h = self.req("POST", S.UNDO_POST, self.html(ck), dict({"journal": name}, **more))
                    self.assertIn("error=", h["Location"])
                    self.assertIn("stop it on Upgrade search first", list(self.svc.flash.values())[-1])
        self.assertEqual(self.ran, [])

    def test_the_list_of_undos_has_the_button(self):
        self.start()
        self.login()
        for name in (LAB, REP, QUA, "labels-undo-20261209-111111.jsonl"):
            with open(os.path.join(self.jd, name), "w") as fh:
                fh.write(json.dumps({"at": "2026-12-09T10:10:10", "instance": "radarr", "method": "PUT", "path": "/moviefile/1",
                                     "body": {"releaseGroup": "A"}, "old": {"releaseGroup": "B"}, "phase": "ok"}) + "\n")
        got = {m: r for r in S.undo_list_rows(self.svc) if r["kind"] == "Run"
               for m in re.findall(r"[a-z-]+-\d{8}(?:-\d{6})?\.jsonl", r["what"])[:1]}
        for name in (LAB, REP, QUA):
            self.assertTrue(got[name]["has"], name)
            self.assertIn(f"value='{name}'", got[name]["undo"])
        self.assertFalse(got["labels-undo-20261209-111111.jsonl"]["has"])


def load_tests(loader, tests, pattern):
    """only this module's own tests (Service borrows UndoService's setUp, not its tests)"""
    suite = unittest.TestSuite()
    for cls in (PageUndo, Specs, Service):
        suite.addTests(cls(n) for n in loader.getTestCaseNames(cls) if n in cls.__dict__)
    return suite


if __name__ == "__main__":
    unittest.main()
