"""1.0.8 package C2: the low score for files with a REAL release group (backlog 3, 4, 43, 44, 45, 56; Fable's
building block 8).

1. relabel-real (docs/write-gates.md, "Give a file with a real release group a low score"): its own gate beside
   relabel-replace (legacy labels only, unchanged): --file only, two reasons (dubbed, no-subtitle), off until the
   owner's writer switch sub_audit.low_score_real_groups, --apply only with --understood, a cap, each file read again
   right before its write, journaled first in its own kind, an undo that puts the old group back exactly, protect and
   add-on libraries refused.
2. Building block 8: one helper (tool_set_label) keeps the label from being flagged or undone: group-audit, Relabel…,
   repair-names, relabel-groups and audit; renames keep a labeled file's name (act rename, repair-quality and its
   undo, repair-imports).
3. The page: the To fix rows' button (after the row's first action), why a row has none (N16), which check listed it
   (N3), the red confirm with the release it came from (N5), the no-subtitle warning (N4), the switch proposed, never
   on; the Settings switch.
Offline (MemArr and fakes). Made-up titles only."""
import copy, glob, inspect, json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_side_services as SS  # noqa: E402
import test_title_commands as TC  # noqa: E402
import test_ux106_g as G  # noqa: E402

LABEL = "LEGACYREPLACE"
ROOT = os.path.dirname(HERE)


def only_own_tests(cls):
    """a test class that borrows a parent's fixture runs only its own tests"""
    own = set(vars(cls))
    for name in dir(cls):
        if name.startswith("test") and name not in own:
            setattr(cls, name, None)
    return cls


@only_own_tests
class Command(G.Command):
    """relabel-real on MemArr: Hacksaw Ridge (2) is an English-original film whose file (12, group Silence) is a
    French dub; a Korean-original film (4, file 14, group MadeUpGrp) has Korean audio and no subtitle"""
    DUB = "radarr:12:dubbed:Silence"
    SUB = "radarr:14:no-subtitle:MadeUpGrp"

    def setUp(self):
        super().setUp()
        self.file(12)["mediaInfo"]["audioLanguages"] = "fre"
        self.file(12)["relativePath"] = "Hacksaw Ridge (2016)/Hacksaw.Ridge.2016.1080p.x265-Silence.mkv"
        self.radarr.items.append({"id": 4, "title": "Made Up Seoul", "year": 2019, "qualityProfileId": 1,
                                  "monitored": True, "runtime": 120, "originalLanguage": {"name": "Korean"}})
        self.radarr.files.append({"id": 14, "movieId": 4, "size": 5e9, "releaseGroup": "MadeUpGrp",
                                  "relativePath": "Made Up Seoul (2019)/Made.Up.Seoul.2019.x265-MadeUpGrp.mkv",
                                  "mediaInfo": I.mi("x265", "AAC") | {"audioLanguages": "kor"}})

    def args(self, **kw):
        return dict({"file": None, "max": T.REALLOW_MAX, "page": True, "apply": False, "understood": False,
                     "undo": None, "only": None}, **kw)

    def on(self):
        self.model.c["sub_audit"] = {"low_score_real_groups": True}

    def run_real(self, **kw):
        kw.setdefault("file", [self.DUB])
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(**kw))
        return rc, self.last(out)

    def journal_rows(self, name):
        with open(os.path.join(self.model.state_dir, "journals", name)) as fh:
            return [json.loads(x) for x in fh]

    def test_off_by_default_dry_run_reads_apply_refused(self):
        self.assertFalse(T.realow_on(self.model))
        self.assertFalse(T.realow_on({}))
        self.assertFalse(T.realow_on({"sub_audit": {"low_score_real_groups": "true"}}))     # true only, never "true"
        self.plan_apply()
        rc, res = self.run_real()
        self.assertEqual([(r["file"], r["reason"], r["from"], r["to"]) for r in res["rows"]],
                         [(12, "dubbed", "Silence", LABEL)])
        self.assertIn("original English, but the audio is fre", res["rows"][0]["problem"])
        self.assertFalse(res["switch_on"])
        with self.assertRaises(T.Abort) as e:
            self.run_real(apply=True, understood=True)
        self.assertIn("is off", str(e.exception))
        self.assertIn("sub_audit.low_score_real_groups", str(e.exception))
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.file(12)["releaseGroup"], "Silence")

    def test_apply_needs_understood_before_anything(self):
        self.on()
        with self.assertRaises(T.Abort) as e:
            self.run_real(apply=True)
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.writes(), [])

    def test_apply_changes_the_group_alone_and_journals_before_the_send(self):
        self.plan_apply()
        self.on()
        before = copy.deepcopy(self.file(12))
        seen = []
        real_put = self.radarr.put

        def put(path, body):
            # the attempt row is on disk before the arr is asked
            js = glob.glob(os.path.join(self.model.state_dir, "journals", "replace-real-*.jsonl"))
            if js:
                with open(js[0]) as fh:
                    seen.append([json.loads(x)["phase"] for x in fh])
            else:
                seen.append(None)
            return real_put(path, body)
        with mock.patch.object(self.radarr, "put", put):
            rc, res = self.run_real(apply=True, understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(seen, [["attempt"]])
        self.assertEqual([r.get("result") for r in res["rows"]], ["set"])
        f = self.file(12)
        self.assertEqual(f["releaseGroup"], LABEL)
        for k in ("quality", "sceneName", "relativePath", "mediaInfo", "size"):
            self.assertEqual(f.get(k), before.get(k), k)
        self.assertEqual(self.radarr.writes, [("PUT", "/moviefile/12")])     # no search, no delete, no rename
        self.assertTrue(res["journal"].startswith("replace-real-"))
        rows = self.journal_rows(res["journal"])
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        r = rows[0]
        self.assertEqual((r["instance"], r["file"], r["kind"], r["body"], r["old"], r["reason"]),
                         ("radarr", 12, T.REALLOW_KIND, {"releaseGroup": LABEL}, {"releaseGroup": "Silence"},
                          "dubbed"))
        for word in ("mediaInfo", "relativePath", "sceneName", "movieId", "quality"):
            self.assertNotIn(word, json.dumps(rows))                              # never the record

    def test_undo_puts_the_old_group_back_exactly(self):
        self.plan_apply()
        self.on()
        rc, res = self.run_real(apply=True, understood=True, file=[self.DUB, self.SUB])
        self.assertEqual(sorted(r["file"] for r in res["rows"] if r.get("result") == "set"), [12, 14])
        j = os.path.join(self.model.state_dir, "journals", res["journal"])
        self.file(14)["releaseGroup"] = "OtherGrp"                              # upgraded since: left alone
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(undo=j))     # the page's dry run
        u = self.last(out)
        self.assertEqual(u["rows"], [{"title": "Hacksaw Ridge (2016)", "change": "release group (radarr; dubbed)",
                                      "from": LABEL, "to": "Silence"}])
        self.assertEqual(len(self.radarr.writes), n)
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_relabel_real, **self.args(undo=j, apply=True))
        mv = next(m for m in self.radarr.items if m["id"] == self.file(12)["movieId"])        # 1.3.0 (C14-2): another title's now
        with mock.patch.dict(mv, title="Another Movie", tmdbId=999):
            rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(undo=j, apply=True, understood=True))
        self.assertEqual((self.last(out)["rows"], len(self.radarr.writes)), ([], n))
        self.assertIn("left alone: that number is Another Movie", out)
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(undo=j, apply=True, understood=True))
        u = self.last(out)
        self.assertTrue(u["ok"] and u["apply"], u)
        self.assertEqual(self.file(12)["releaseGroup"], "Silence")                # exactly the stored group
        self.assertEqual(self.file(14)["releaseGroup"], "OtherGrp")
        self.assertIn("1 left alone (their label changed since)", " ".join(u["summary"]))
        undo_j = glob.glob(os.path.join(self.model.state_dir, "journals", "replace-real-undo-*.jsonl"))
        self.assertEqual(len(undo_j), 1)
        self.assertEqual(self.journal_rows(os.path.basename(undo_j[0]))[0]["kind"], "replace-real-undo")
        # the page names the journal and offers Undo this run…; an undo's own journal never
        name = os.path.basename(j)
        self.assertEqual(S.undo_spec(name)["argv"], ["relabel-real", "--undo"])
        self.assertIsNone(S.undo_spec(os.path.basename(undo_j[0])))
        self.assertIsNone(S.undo_spec("../" + name))
        self.assertEqual(S.journal_undo(name, j), ["relabel-real", "--undo", j])
        self.assertIsNone(S.journal_undo(os.path.basename(undo_j[0]), undo_j[0]))
        self.assertTrue(S.journal_words(name).startswith("Low score for a new copy (release group)"))
        # relabel-replace's undo never reads this journal (only back to a legacy label there)
        rc, out = self.run_cmd(T.cmd_relabel_replace, **dict(G.Command.args(self), undo=j))
        self.assertEqual(self.last(out)["rows"], [])

    def test_both_jobs_share_one_write_and_one_undo_with_their_own_kind_cap_and_groups(self):
        """1.3.1 (I7-1): relabel-replace and relabel-real differ only in what each hands to the shared loops"""
        self.plan_apply()
        self.on()
        G.hin_eng(self.file(11))
        legacy = dict(G.Command.args(self), apply=True, understood=True)
        for cmd, args, fid, kind, cap, takes, never in (
                (T.cmd_relabel_replace, dict(legacy, file=["radarr:11:LEGACY264:first-track"]), 11, "replace-label", 200, "LEGACY264", "Silence"),
                (T.cmd_relabel_real, self.args(file=[self.DUB], apply=True, understood=True), 12, "replace-real", 200, "Silence", "LEGACY264")):
            with mock.patch.object(T, "low_label_write", wraps=T.low_label_write) as write, \
                    mock.patch.object(T, "low_label_undo", wraps=T.low_label_undo) as undo:
                res = self.last(self.run_cmd(cmd, **args)[1])
                self.assertEqual([(c.args[3], [r["file"] for r in c.args[4]], c.args[-1]) for c in write.call_args_list],
                                 [("radarr", [fid], kind)])
                self.assertEqual({r["kind"] for r in self.journal_rows(res["journal"])}, {kind})
                j = os.path.join(self.model.state_dir, "journals", res["journal"])
                self.run_cmd(cmd, **dict(args, file=None, undo=j))
            (_model, _args, k, most, from_ok), = [c.args for c in undo.call_args_list]
            self.assertEqual((k, most, bool(from_ok(takes)), bool(from_ok(never)), bool(from_ok(LABEL))), (kind, cap, True, False, False))
            self.assertEqual(self.file(fid)["releaseGroup"], takes)
        self.assertEqual((T.REPLABEL_MAX, T.REALLOW_MAX, T.REALLOW_UNDO_MAX), (200, 50, 200))

    def test_the_cap(self):
        with self.assertRaises(T.Abort):
            self.run_real(file=[f"radarr:{i}:dubbed:Silence" for i in range(1, T.REALLOW_MAX + 2)])
        self.plan_apply()
        self.on()
        self.file(14)["mediaInfo"]["audioLanguages"] = "kor"
        rc, res = self.run_real(apply=True, understood=True, max=1, file=[self.DUB, self.SUB])
        self.assertEqual((len(res["rows"]), res["more"]), (1, 1))
        self.assertEqual(len(self.radarr.writes), 1)
        self.assertIn("1 more than this press's cap of 1", " ".join(res["summary"]))

    def test_each_file_is_read_again_right_before_its_write(self):
        self.plan_apply()
        self.on()
        # the group the check saw differs now
        rc, res = self.run_real(apply=True, understood=True, file=["radarr:12:dubbed:OtherGrp"])
        self.assertEqual((res["rows"], res["refused"][0]["code"]), ([], "changed"))
        # an upgrade lands between the list and the write
        orig, calls = T._reslabel_read, []

        def read(cli, app, fid):
            calls.append(fid)
            if len(calls) == 2:
                self.file(fid)["releaseGroup"] = "NewGrp"
            return orig(cli, app, fid)
        with mock.patch.object(T, "_reslabel_read", read):
            rc, res = self.run_real(apply=True, understood=True)
        self.assertEqual(res["rows"][0]["result"], "changed")
        self.assertEqual(self.writes(), [])
        self.file(12)["releaseGroup"] = "Silence"
        # the audio was fixed meanwhile (English now): its problem is gone
        calls.clear()

        def read2(cli, app, fid):
            calls.append(fid)
            if len(calls) == 2:
                self.file(fid)["mediaInfo"]["audioLanguages"] = "eng"
            return orig(cli, app, fid)
        with mock.patch.object(T, "_reslabel_read", read2):
            rc, res = self.run_real(apply=True, understood=True)
        self.assertEqual(res["rows"][0]["result"], "changed")
        self.assertEqual(self.writes(), [])
        # the switch went off between the press and the run: refused before anything is read
        self.model.c["sub_audit"] = {}
        with self.assertRaises(T.Abort):
            self.run_real(apply=True, understood=True)

    def test_every_refusal(self):
        # bad --file values: a legacy label, the low score itself, another reason, no group, a path, a newline
        for bad in ("radarr:12:dubbed:LEGACY264", f"radarr:12:dubbed:{LABEL}", "radarr:12:first-track:Silence",
                    "radarr:12:dubbed", "radarr:12:dubbed:", "../x:12:dubbed:Silence", "radarr:0:dubbed:Silence",
                    "radarr:12:dubbed:Silence\n", "radarr:12:dubbed:Sil ence", "radarr:12:small:Silence"):
            with self.assertRaises(T.Abort, msg=bad):
                self.run_real(file=[bad])
        with self.assertRaises(T.Abort) as e:                     # never a whole-library scan
            self.run_real(file=[])
        self.assertIn("never looks through a whole library", str(e.exception))
        for lib, word in (("radarr-archive", "protected"), ("sonarr-4k", "add-on"), ("nope", "not a Radarr")):
            with self.assertRaises(T.Abort, msg=lib) as e:
                self.run_real(file=[f"{lib}:12:dubbed:Silence"])
            self.assertIn(word, str(e.exception))
        # left as they are, with a code the page maps to a next step
        self.plan_apply()
        keep_cfs, keep_profs = copy.deepcopy(self.radarr.cfs), copy.deepcopy(self.radarr.profiles)
        gone = {c["id"] for c in self.radarr.cfs if c["name"] == G.FMT}
        self.radarr.cfs = [c for c in self.radarr.cfs if c["id"] not in gone]
        for p in self.radarr.profiles:
            p["formatItems"] = [fi for fi in p.get("formatItems") or [] if fi.get("format") not in gone]
        rc, res = self.run_real()
        self.assertEqual(res["needs_plan"], ["radarr"])                 # the plan not applied: no format yet
        self.assertEqual(res["refused"][0]["code"], "needs-plan")
        self.radarr.cfs, self.radarr.profiles = keep_cfs, keep_profs
        mv = next(x for x in self.radarr.items if x["id"] == 2)
        mv["monitored"] = False
        self.assertEqual(self.run_real()[1]["refused"][0]["code"], "title-unmonitored")
        mv["monitored"] = True
        prof = next(p for p in self.radarr.profiles if p["id"] == mv["qualityProfileId"])
        prof["upgradeAllowed"] = False
        self.assertEqual(self.run_real()[1]["refused"][0]["code"], "keep")
        prof["upgradeAllowed"] = True
        self.file(12)["quality"] = {"quality": {"id": 30, "name": "Remux-1080p", "resolution": 1080}}
        self.assertEqual(self.run_real()[1]["refused"][0]["code"], "remux")
        self.file(12).pop("quality")
        orig = T._reslabel_read
        with mock.patch.object(T, "_reslabel_read", lambda c, a, fid: dict(orig(c, a, fid), customFormatScore=0)):
            x = self.run_real()[1]["refused"][0]
        self.assertEqual(x["code"], "already-low")                     # scores under the low one already
        self.assertIn("replaces it as it is", x["why"])
        self.file(12)["mediaInfo"]["audioLanguages"] = "eng"
        self.assertEqual(self.run_real()[1]["refused"][0]["code"], "problem-gone")
        self.assertEqual(self.writes(), [])

    def test_no_subtitle_reason_and_bazarr(self):
        self.plan_apply()
        rc, res = self.run_real(file=[self.SUB])
        self.assertEqual([r["reason"] for r in res["rows"]], ["no-subtitle"])
        self.assertIn("no subtitle in English", res["rows"][0]["problem"])
        # an embedded English subtitle: nothing to do
        self.file(14)["mediaInfo"]["subtitles"] = "eng"
        self.assertEqual(self.run_real(file=[self.SUB])[1]["refused"][0]["code"], "problem-gone")
        self.file(14)["mediaInfo"]["subtitles"] = ""
        # an external one Bazarr found since: nothing to do; Bazarr unreadable: left as it is (fail closed)
        self.model.c["bazarr"] = [{"name": "bazarr", "url": "http://bazarr:6767", "api_key_env": "BZ_TEST",
                                   "instances": ["radarr"]}]
        bz = SS.FakeSide({"/api/movies": {"data": [{"radarrId": 4, "subtitles": [
            {"code2": "en", "code3": "eng", "name": "English", "path": "/m/x.en.srt"}]}]}})
        with mock.patch.object(T, "REALLOW_BAZARR", lambda conf: bz):
            x = self.run_real(file=[self.SUB])[1]["refused"][0]
        self.assertEqual(x["code"], "problem-gone")
        self.assertIn("has an external subtitle in a language you want now", x["why"])
        self.assertEqual(bz.calls[0], ("/api/movies", {"radarrid[]": 4}))
        bad = SS.FakeSide({"/api/movies": RuntimeError("HTTP 500")})
        with mock.patch.object(T, "REALLOW_BAZARR", lambda conf: bad):
            x = self.run_real(file=[self.SUB])[1]["refused"][0]
        self.assertEqual(x["code"], "bazarr-unread")
        # a dub is a dub whatever its subtitles
        self.file(12)["mediaInfo"]["subtitles"] = "eng"
        self.assertEqual([r["file"] for r in self.run_real()[1]["rows"]], [12])

    def test_n5_the_release_it_came_from(self):
        self.plan_apply()
        path = "/movies/Hacksaw Ridge (2016)/Hacksaw.Ridge.2016.1080p.x265-Silence.mkv"
        self.file(12)["path"] = path
        hist = [{"eventType": "grabbed", "movieId": 2, "downloadId": "ABC", "date": "2026-01-01T00:00:00Z",
                 "sourceTitle": "Hacksaw.Ridge.2016.FRENCH.1080p.x265-Silence", "data": {"protocol": "torrent"}},
                {"eventType": "downloadFolderImported", "movieId": 2, "downloadId": "ABC",
                 "date": "2026-01-01T01:00:00Z", "data": {"importedPath": path}}]
        real = self.radarr.get

        def get(p):
            if p.startswith("/history/movie?movieId=2"):
                return copy.deepcopy(hist)
            return real(p)
        with mock.patch.object(self.radarr, "get", get):
            row = self.run_real()[1]["rows"][0]
            self.assertEqual((row["grab"], row["grab_blocked"]),
                             ("Hacksaw.Ridge.2016.FRENCH.1080p.x265-Silence", False))
            hist.append({"eventType": "downloadFailed", "movieId": 2, "downloadId": "ABC"})
            self.assertTrue(self.run_real()[1]["rows"][0]["grab_blocked"])
        self.assertEqual(self.writes(), [])                   # the history read writes nothing

    def test_keep_it_fixed_and_the_legacy_gate_never_take_these_reasons(self):
        self.assertEqual(T.REALLOW_REASONS, ("dubbed", "no-subtitle", "not-first"))
        for r in T.REALLOW_REASONS:
            self.assertNotIn(r, T.REPLABEL_REASONS)
            self.assertNotIn(r, T.REPLABEL_KEEP_FIXED)
            self.assertNotIn(r, T.REPLABEL_FILE_RX.pattern)
            self.assertFalse(T.REPLABEL_REASON_TABLE[r]["keep_fixed"])
        self.assertNotIn("cmd_relabel_real", inspect.getsource(T.kf_files))
        self.assertNotIn("relabel-real", S.RUN_NOW)
        self.assertNotIn("relabel-real", S.JOB_ARGS)
        self.assertTrue(T.REALLOW_FILE_RX.pattern.endswith("\\Z"))
        self.assertTrue(T.REALLOW_GROUP_RX.pattern.endswith("\\Z"))


@only_own_tests
class ToolLabel(G.Command):
    """building block 8: tool_set_label in the five places"""

    def test_the_helper(self):
        self.assertTrue(T.tool_set_label(self.model, LABEL))
        self.assertTrue(T.tool_set_label(self.model, " legacyreplace "))
        for g in ("", None, "LEGACY264", "Silence", "LEGACYREPLACE2"):
            self.assertFalse(T.tool_set_label(self.model, g), g)
        self.assertEqual(S.TOOL_LABELS, (T.replace_label(self.model)[1],))     # the page knows the same label
        self.assertTrue(T.rename_held_label(self.model, LABEL))

    def test_group_audit(self):
        f = {"id": 9, "releaseGroup": LABEL, "relativePath": "Made Up (2001)/Made.Up.2001.1080p.x265-QxR.mkv"}
        rows, empty = T.group_audit_rows(self.model, "radarr", [], [({"title": "Made Up"}, f)])
        self.assertEqual((rows, empty), ([], 0))
        rows, _ = T.group_audit_rows(self.model, "radarr", [], [({"title": "Made Up"}, dict(f, releaseGroup="X"))])
        self.assertEqual(len(rows), 1)                          # without the label: "stored wrong", as before

    def test_relabel_files_and_the_page_rows(self):
        a = dict(library="radarr", stored=LABEL, found="QxR", page=True, max=10, apply=False, understood=False)
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_relabel_files, **a)
        self.assertIn("on purpose", str(e.exception))
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}
        rep = {"instances": {"radarr": {"rows": [{"stored": LABEL, "found": "QxR"}, {"stored": "", "found": "QxR"}]}}}
        with mock.patch.object(S.Service, "report", lambda self, k: rep if k == "group-audit" else {}):
            self.assertEqual(list(svc.relabel_rows()), ["group:radarr:>QxR"])

    def test_repair_names(self):
        m = {"group": LABEL, "sceneName": "", "file_id": 12, "item_id": 2, "title": "Hacksaw Ridge", "path": "x.mkv",
             "tier": "t1"}
        with mock.patch.object(T, "misscored_files", lambda *a, **k: [dict(m)]):
            rc, out = self.run_cmd(T.cmd_repair_names, apply=True, overwrite=True)
        self.assertRegex(out, r"0 file\(s\) repaired; [1-9]\d* skipped")        # one per tiered library read
        self.assertEqual(self.writes(), [])

    def test_relabel_groups(self):
        with mock.patch.object(type(self.model), "relabel_map", lambda self, n: {LABEL: "QxR"} if n == "radarr"
                               else {}):
            self.file(12)["releaseGroup"] = LABEL
            rc, out = self.run_cmd(T.cmd_relabel_groups, apply=True)
        self.assertIn("SKIPPED", out)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.file(12)["releaseGroup"], LABEL)

    def test_audit_never_counts_it_as_mis_scored(self):
        self.file(12)["releaseGroup"] = LABEL
        with mock.patch.object(T, "file_misscored", lambda model, tiers, f: (True, ("t1",), set())):
            mis = T.misscored_files(self.model, "radarr", self.radarr, "radarr")
        self.assertNotIn(12, [m["file_id"] for m in mis])
        self.assertIn(11, [m["file_id"] for m in mis])          # the others are judged as before


@only_own_tests
class Renames(TC.Act):
    """a file with the low score keeps its name at every rename (N15 / building block 8)"""
    run_act = TC.Act.run_act

    def setUp(self):
        super().setUp()
        self.model.d = {"legacy_labels": {"legacyreplace": ["Legacy import (replace)", LABEL]}}

    def test_act_rename_previews_and_sends_without_it(self):
        prev = [{"movieId": 12, "movieFileId": 7, "existingPath": "Old.mkv", "newPath": "New x265-GRP.mkv"},
                {"movieId": 12, "movieFileId": 8, "existingPath": "Dub.mkv", "newPath": f"New x265-{LABEL}.mkv"}]
        recs = {"/rename?movieId=12": prev, "/moviefile?movieId=12": [{"id": 7, "releaseGroup": "GRP"},
                                                                     {"id": 8, "releaseGroup": LABEL}]}
        c = TC.client(protect=False, records=recs)
        res = self.run_act({"rad": (c, "radarr", "5.0")}, do="rename", instance="rad", preview=True)
        self.assertEqual([x["file"] for x in res["preview"]["files"]], [7])
        self.assertEqual([x["file"] for x in res["preview"]["held"]], [8])
        self.assertIn("given the low score on purpose", res["preview"]["held"][0]["why"])
        with self.assertRaises(T.Abort):                         # the held file is never part of the rename
            self.run_act({"rad": (TC.client(protect=False, records=recs), "radarr", "5.0")}, do="rename",
                         instance="rad", files="7,8")
        self.run_act({"rad": (c, "radarr", "5.0")}, do="rename", instance="rad", files="7")
        self.assertEqual(TC.writes(c), [("POST", "/command", {"name": "RenameFiles", "movieId": 12, "files": [7]})])
        # the confirm page says why the file keeps its name
        h = str(S.act_confirm_text({"do": "rename", "instance": "rad", "item": "12", "title": "Made Up"},
                                   res["preview"]))
        self.assertIn("keeps its name", h)
        self.assertIn("<li>Dub.<wbr>mkv</li>", h)

    def test_the_other_renames_go_through_one_helper(self):
        recs = {"/moviefile?movieId=12": [{"id": 7, "releaseGroup": "GRP"}, {"id": 8, "releaseGroup": LABEL}]}
        c = TC.client(protect=False, records=recs)
        said = []
        self.assertEqual(T.rename_keep_held(self.model, c, "radarr", 12, {7, 8}, said.append), {7})
        self.assertIn("keep their names", said[0])
        self.assertEqual(T.rename_keep_held(self.model, c, "radarr", 12, set(), said.append), set())
        for fn in (T.repair_quality_write, T.repair_quality_undo, T.repair_recent_imports):
            self.assertIn("rename_keep_held(", inspect.getsource(fn), fn.__name__)


def sub_rep(lib="radarr", **row):
    r = {"title": "Made Up Dub", "year": 2001, "id": 5, "audio": "fre", "files": 1, "seasons": [], "subs": "none",
         "original": "English", "dub": True, "file_rows": [{"file_id": 51, "group": "MadeUpGrp", "season": None}]}
    r.update(row)
    return {"instances": {lib: {"app": "radarr", "bazarr": "bazarr", "missing": [r]}}}


class PageRows(unittest.TestCase):
    """To fix: the button, where it sits, and why a row has none"""

    def items(self, rep, cfg=None):
        svc = S.Service.__new__(S.Service)
        svc.cfg = cfg if cfg is not None else {"instances": {"radarr": {"app": "radarr", "mode": "tiered"},
                                                              "radarr-4k": {"app": "radarr", "mode": "protect"}}}
        items = []

        def add(area, lib, ident, what, detail="", fix="", **kw):
            items.append(dict({"id": f"{area}:{lib}:{ident}", "area": area, "library": lib, "what": what,
                               "fix": fix}, **{k: v for k, v in kw.items() if v}))
            return items[-1]
        with mock.patch.object(S.Service, "report", lambda self, k: rep if k == "subs" else {}), \
                mock.patch.object(S.Service, "_interactive", lambda self, n, i, t, s: [
                    {"do": "releases", "instance": n, "item": str(i), "title": t, "label": "Interactive Search"}]), \
                mock.patch.object(S.Service, "_act_ok", lambda self, n: True), \
                mock.patch.object(S.Service, "_subscore_fix_items", lambda self, *a: None), \
                mock.patch.object(S.Service, "_hygiene_fix_items", lambda self, *a: None), \
                mock.patch.object(S.Service, "_settings_fix_items", lambda self, *a: None):
            svc._side_fix_items(add)
            rows = svc.realow_rows()
        return {i["id"]: i for i in items}, rows, svc

    def test_dubbed_row_gets_the_button_and_says_which_check(self):
        by, rows, _ = self.items(sub_rep())
        it = by["dubbed:radarr:5"]
        self.assertEqual(it["gate"], {"action": S.REALLOW_POST, "fields": {"id": "dubbed:radarr:5"}, "cls": "",
                                      "after": True, "label": "Let the upgrade search replace the dub…"})
        self.assertEqual(it["why"][0], S.SUB_CHECK_LINE)                         # N3
        self.assertIn("Off until you turn it on", it["fix"])
        self.assertEqual(rows["dubbed:radarr:5"]["files"], [(51, "dubbed", "MadeUpGrp")])

    def test_subs_row_keeps_search_subtitles_first(self):
        rep = sub_rep(dub=False, original="Korean", audio="kor")
        by, rows, _ = self.items(rep)
        it = by["subs:radarr:5"]
        self.assertEqual(it["gate"]["label"], "Let the upgrade search try another copy…")
        self.assertIn("may have none either", it["fix"])                         # N4
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S.fix_actions(it, back="/fix?area=subs")
        first = h.index("Search subtitles")
        self.assertLess(first, h.index("try another copy"))
        self.assertEqual(rows["subs:radarr:5"]["files"], [(51, "no-subtitle", "MadeUpGrp")])

    def test_no_button_with_a_reason(self):
        # N16: a read-only library
        by, rows, _ = self.items(sub_rep("radarr-4k"))
        it = by["dubbed:radarr-4k:5"]
        self.assertNotIn("gate", it)
        self.assertIn("No Let the upgrade search replace… button here: this library is Read only", it["fix"])
        # a legacy-labeled file (its own button lives on Audio language) or no group: no button, no N16 line
        by, rows, _ = self.items(sub_rep(file_rows=[{"file_id": 51, "group": "LEGACY264", "season": None},
                                                     {"file_id": 52, "group": "", "season": None}]))
        self.assertNotIn("gate", by["dubbed:radarr:5"])
        self.assertEqual(rows["dubbed:radarr:5"]["other"], 2)
        self.assertFalse(rows["dubbed:radarr:5"]["ok"])
        # a report from before 1.0.8: says so
        r = sub_rep()
        del r["instances"]["radarr"]["missing"][0]["file_rows"]
        by, rows, _ = self.items(r)
        self.assertIn(S.SUB_FILES_OLD, by["dubbed:radarr:5"]["why"])
        self.assertEqual(rows, {})
        # a foreign original from an older report that couldn't tell (no "dub"): nothing
        r = sub_rep()
        r["instances"]["radarr"]["missing"][0].pop("dub")
        self.assertEqual(self.items(r)[1], {})

    def test_argv_is_fixed_and_from_the_report(self):
        rep = sub_rep()
        rep["instances"]["radarr"]["missing"][0]["file_rows"] = [
            {"file_id": 50 + i, "group": "MadeUpGrp", "season": None} for i in range(S.REALLOW_MAX + 3)]
        _, _, svc = self.items(rep)
        with mock.patch.object(S.Service, "report", lambda self, k: rep if k == "subs" else {}), \
                mock.patch.object(S.Service, "auth_on", lambda self: True), \
                mock.patch.object(T, "SUB_FILES_MAX", 100):
            argv, left, over = svc.realow_argv(["dubbed:radarr:5", "dubbed:radarr:5", "evil:x:1"])
            self.assertEqual(argv[:3], ["relabel-real", "--page", f"--max={S.REALLOW_MAX}"])
            self.assertEqual(argv[3], "--file=radarr:50:dubbed:MadeUpGrp")
            self.assertEqual((len(argv) - 3, left, over), (S.REALLOW_MAX, 1, 3))
            # the confirmed press writes only what the confirm listed
            argv, _, over = svc.realow_argv(["dubbed:radarr:5"], only={"radarr:51:dubbed:MadeUpGrp"})
            self.assertEqual(argv[3:], ["--file=radarr:51:dubbed:MadeUpGrp"])
            with self.assertRaises(ValueError):
                svc.realow_argv(["dubbed:radarr:5"], only={"radarr:999:dubbed:MadeUpGrp"})
        with mock.patch.object(S.Service, "report", lambda self, k: rep if k == "subs" else {}), \
                mock.patch.object(S.Service, "auth_on", lambda self: False):
            with self.assertRaises(ValueError):
                svc.realow_argv(["dubbed:radarr:5"])


class Confirm(unittest.TestCase):
    ROW = {"library": "radarr", "file": 51, "item": 5, "title": "Made Up Dub (2001)", "name": "Made.Up.Dub.mkv",
           "from": "MadeUpGrp", "to": LABEL, "reason": "dubbed", "problem": "original English, but the audio is fre"}

    def p(self, **kw):
        return dict({"ids": ["dubbed:radarr:5"], "rows": [dict(self.ROW)], "refused": [], "left": 0, "more": 0,
                     "needs_plan": [], "format": "Legacy import (replace)", "label": LABEL, "switch_on": True,
                     "summary": []}, **kw)

    def test_the_red_confirm_lists_everything(self):
        h = S.render_realow_confirm(self.p())
        self.assertIn("Let the upgrade search replace 1 file?", h)
        self.assertIn("dlg-bad", h)                                      # a danger confirm
        # the tick box, with the count (the owner's "I checked the list" words)
        self.assertIn("name=understood value=1 required> I checked the list and the warnings: give this file the low "
                      "score, so the upgrade search replaces it</label>", h)
        self.assertNotIn("type=password", h)
        h3 = S.render_realow_confirm(self.p(rows=[dict(self.ROW, file=k) for k in (51, 52, 53)]))
        self.assertIn("> I checked the list and the warnings: give these 3 files the low score, so the upgrade search "
                      "replaces them</label>", h3)
        self.assertIn(">Give 3 files the low score</button>", h3)
        self.assertEqual(S.realow_check(2), S.REALLOW_UNDERSTOOD.replace("these files", "these 2 files"))
        self.assertIn("Give 1 file the low score", h)
        self.assertIn("MadeUpGrp</span> → <b class=nw>LEGACYREPLACE", h)  # before → after
        self.assertIn(f"At most {S.REALLOW_MAX} files a press", h)        # the cap
        self.assertIn("deletes, moves, renames and searches nothing", h)  # nothing deleted now
        self.assertIn("downloads a new copy", h)                         # downloads later
        self.assertIn("Undo this run…", h)
        self.assertIn("puts its old release group back", h)
        self.assertIn("Listed by the subtitle check", h)                 # N3
        self.assertIn("name=file value='radarr:51:dubbed:MadeUpGrp'", h)
        self.assertIn("href='/fix?area=dubbed'", h)                      # Cancel goes back to the row's area

    def test_off_proposes_the_switch_and_has_no_button(self):
        h = S.render_realow_confirm(self.p(switch_on=False))
        self.assertIn("This button is off", h)
        self.assertIn("/settings?tab=rules&amp;open=sub_audit", h.replace("&open", "&amp;open"))
        self.assertNotIn(S.REALLOW_UNDERSTOOD, h)
        self.assertNotIn("the low score</button>", h)
        # 1.1.3: no question without a button: the heading says what is first, and a link beside Back opens it
        self.assertIn("Turn this on first (1 file can be replaced)", h)
        self.assertNotIn("replace 1 file?", h)
        self.assertRegex(h, r"dlg-alt' href='/settings\?tab=rules&amp;open=sub_audit#int-sub_audit'>Open its switch on "
                            "Settings</a>")
        self.assertNotIn("dlg-alt", S.render_realow_confirm(self.p()))
        h = S.render_realow_confirm(self.p(switch_on=False, needs_plan=["radarr"]))
        self.assertIn("href='/changes#plan'>Open Changes to apply</a>", h)

    def test_plan_first(self):
        h = S.render_realow_confirm(self.p(needs_plan=["radarr"], rows=[]))
        self.assertIn("Apply the plan first", h)
        self.assertNotIn(S.REALLOW_UNDERSTOOD, h)

    def test_n5_the_same_release_can_come_back(self):
        h = S.render_realow_confirm(self.p(rows=[dict(self.ROW, grab="Made.Up.Dub.FRENCH.x265-MadeUpGrp",
                                                      grab_blocked=False)]))
        self.assertIn("The same release can come back", h)
        self.assertIn("Made.Up.Dub.FRENCH.x265-MadeUpGrp", h.replace("<wbr>", "").replace("<span class=nwg>", ""))
        self.assertNotIn("Came from <span class=nw>", h)                  # a long release name wraps (1.1.3)
        self.assertIn("href='/fix?area=loops'", h)
        self.assertIn("Replaced with worse, or back and forth", h)
        h = S.render_realow_confirm(self.p(rows=[dict(self.ROW, grab="X", grab_blocked=True)]))
        self.assertNotIn("The same release can come back", h)
        self.assertIn("blocklisted", h)

    def test_n4_no_subtitle_warning(self):
        h = S.render_realow_confirm(self.p(ids=["subs:radarr:5"], rows=[dict(self.ROW, reason="no-subtitle")]))
        self.assertIn("The new copy may have no subtitles either", h)
        self.assertIn("Search subtitles (Bazarr) is the fix that downloads nothing", h)
        self.assertNotIn("may have no subtitles either", S.render_realow_confirm(self.p()))

    def test_left_as_they_are_say_why(self):
        h = S.render_realow_confirm(self.p(rows=[], refused=[dict(self.ROW, code="title-unmonitored",
                                                                  why="the title isn't monitored")],
                                           left=1, left_why=[("radarr-4k", "this library is Read only")]))
        self.assertIn("Monitor this title…", h)
        self.assertIn("this library is Read only", h)


@only_own_tests
class Http(G.Page):
    """the gate over HTTP: logged in, same origin, the switch checked by the service too"""
    ROW = "dubbed:radarr:5"
    SPEC = "radarr:51:dubbed:MadeUpGrp"

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.svc.state_dir, S.REPORTS["subs"]), "w") as fh:
            json.dump(sub_rep(), fh)
        self.out = {"ok": True, "rows": [dict(Confirm.ROW)], "refused": [], "more": 0, "needs_plan": [],
                    "format": "Legacy import (replace)", "label": LABEL, "switch_on": False, "summary": ["1 file"],
                    "journal": None}

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else dict(
                self.out, rows=[dict(Confirm.ROW, result="set")], journal="replace-real-20261216-101010.jsonl")
            return subprocess.CompletedProcess(args, 0, "banner\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def argv(self, n):
        a = self.ran[n]
        return a[a.index("relabel-real"):]

    def press(self, ck, **f):
        return self.req("POST", S.REALLOW_POST, self.html(ck), dict({"id": self.ROW}, **f))

    def test_the_gate(self):
        self.assertIn(S.REALLOW_POST, S.FIX_GATES)
        self.assertIn(S.REALLOW_POST, S.REPORT_ONLY_POSTS)
        self.assertIn("realow-preview", S.ACT_READS)
        self.assertNotIn("realow", S.ACT_READS)
        self.assertEqual(S.REALLOW_MAX, T.REALLOW_MAX)
        self.assertEqual(S.REALLOW_UNDERSTOOD, T.REALLOW_UNDERSTOOD)
        self.assertTrue(S.REALLOW_JOURNAL_RX.pattern.endswith("\\Z"))
        # without a page password: refused, nothing runs
        code, _, h = self.req("POST", S.REALLOW_POST, self.html(), {"id": self.ROW})
        self.assertEqual(code, 303)
        self.assertEqual(self.ran, [])
        ck = self.login()
        code, body, _ = self.press(ck)
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertEqual(self.argv(0), ["relabel-real", "--page", f"--max={S.REALLOW_MAX}", f"--file={self.SPEC}"])
        self.assertIn("This button is off", body)                      # the switch is off: proposed, no button
        # confirmed without the tick box, then with it while the switch is off: refused, nothing more runs
        for extra in ({}, {"understood": "1"}):
            code, _, h = self.press(ck, confirmed="1", file=self.SPEC, **extra)
            self.assertEqual(code, 303)
            self.assertIn("error=", h["Location"])
        self.assertEqual(len(self.ran), 1)
        # the owner turned the switch on (by its own confirm; set here as the config file would hold it)
        self.svc.cfg = dict(self.svc.cfg, sub_audit={"low_score_real_groups": True})
        # switch on, confirmed=1 without the tick box (a bulk bar's press too): refused, nothing more runs
        for ids in ([self.ROW], [self.ROW, self.ROW.replace(":5", ":6")]):
            code, _, h = self.req("POST", S.REALLOW_POST, self.html(ck), [("id", i) for i in ids] +
                                  [("confirmed", "1"), ("file", self.SPEC)])
            self.assertEqual(code, 303)
            self.assertIn("error=", h["Location"])
        self.assertEqual(len(self.ran), 1)
        code, _, h = self.press(ck, confirmed="1", understood="1", file="radarr:52:dubbed:MadeUpGrp")
        self.assertEqual(code, 303)                                    # a file the confirm didn't list
        self.assertEqual(len(self.ran), 1)
        code, _, h = self.press(ck, confirmed="1", understood="1", file=self.SPEC)
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/fix?area=dubbed&msg="), h["Location"])
        self.assertEqual(self.argv(1), ["relabel-real", "--page", f"--max={S.REALLOW_MAX}", f"--file={self.SPEC}",
                                        "--apply", "--understood"])
        msg = list(self.svc.flash.values())[-1]
        self.assertIn("Replaced with worse, or back and forth", msg)
        self.assertIn("Undo this run…", msg)
        # cross-origin: refused before anything runs
        code, _, _ = self.req("POST", S.REALLOW_POST, dict(ck, Accept="text/html", Origin="http://evil.example"),
                              {"id": self.ROW})
        self.assertEqual(code, 403)
        self.assertEqual(len(self.ran), 2)


class Switch(unittest.TestCase):
    KEY = "sub_audit.low_score_real_groups"

    def test_a_writer_switch_off_by_default(self):
        self.assertIn(self.KEY, S.PAGE_SWITCHES)
        self.assertEqual(S.PAGE_SWITCHES[self.KEY][0], "sub_audit")
        self.assertIn(("sub_audit", "low_score_real_groups"), S.WRITER_SWITCH_KEYS)
        self.assertNotIn(("sub_audit", "low_score_real_groups"), S.WRITER_SWITCH_DEFAULT_ON)
        self.assertIn("low_score_real_groups", T.IMPORT_NEVER)
        self.assertFalse(S._switch_on({}, "sub_audit", "low_score_real_groups"))
        on = S.writer_switch_confirm_text(self.KEY, "on", {})
        self.assertIn("Nothing changes by turning this on", on)
        self.assertIn("never runs on a schedule", on)
        self.assertIn("Turn the low score for dubbed and unsubtitled files off?",
                      S.writer_switch_confirm_text(self.KEY, "off", {}))
        mutate, what = S.writer_switch_mutation({"switch": self.KEY, "enabled": "on"}, {"sub_audit": {"languages":
                                                                                                         ["English"]}})
        c = {"sub_audit": {"languages": ["English"]}}
        mutate(c)
        self.assertEqual(c, {"sub_audit": {"languages": ["English"], "low_score_real_groups": True}})
        olds = S.writers_turned_on({}, c)
        self.assertIn("sub_audit.low_score_real_groups", [k for k, *_ in olds] + [".".join(k) if isinstance(k, tuple)
                                                                                   else k for k, *_ in olds])

    def test_the_model_check(self):
        self.assertEqual(T.side_conf_errors({"sub_audit": {"low_score_real_groups": True}}), [])
        self.assertEqual(T.side_conf_errors({"sub_audit": {"low_score_real_groups": False}}), [])
        self.assertIn("sub_audit.low_score_real_groups must be true or false",
                      T.side_conf_errors({"sub_audit": {"low_score_real_groups": "yes"}}))

    def test_docs(self):
        with open(os.path.join(ROOT, "docs", "write-gates.md"), encoding="utf-8") as fh:
            wg = fh.read()
        for want in ("`/fix/replace-real`", "relabel-real", "replace-real-", "sub_audit.low_score_real_groups",
                     "tool_set_label", "REALLOW_MAX"):
            self.assertIn(want, wg)


if __name__ == "__main__":
    unittest.main()
