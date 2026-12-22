"""1.1.2 (backlog 74 part 2, the owner's call 2026-12-20): Audio language's "English is in the file, just not first"
files with a REAL release group get relabel-real's gate, as its own reason "not-first": Managed libraries only, the same
writer switch (sub_audit.low_score_real_groups), red confirm with its tick box, cap, journal kind and undo as the
Dubbed rows. Nothing else widens: Read only (rename-only too) and add-on libraries, Keep copies, legacy labels and
every other row kind stay refused, in arrtool and in the service.
Offline (MemArr and fakes). Made-up titles only."""
import glob, json, os, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
import test_low_score_real as L  # noqa: E402
import test_ux106_g as G  # noqa: E402
from test_fixhub import wj  # noqa: E402

LABEL = "LEGACYREPLACE"
NF = "radarr:12:not-first:Silence"       # Hacksaw Ridge (G.Command): English original, hin/eng, group Silence


@L.only_own_tests
class Command(G.Command):
    """relabel-real --file LIB:FILE:not-first:GROUP on MemArr"""

    def args(self, **kw):
        return dict({"file": None, "max": T.REALLOW_MAX, "page": True, "apply": False, "understood": False,
                     "undo": None, "only": None}, **kw)

    def on(self):
        self.model.c["sub_audit"] = {"low_score_real_groups": True}

    def run_real(self, **kw):
        kw.setdefault("file", [NF])
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(**kw))
        return rc, self.last(out)

    def test_the_reason_is_its_own_on_the_real_gate_only(self):
        self.assertIn("not-first", T.REALLOW_REASONS)
        spec = T.REPLABEL_REASON_TABLE["not-first"]
        self.assertEqual((spec["gate"], spec["area"], spec["labels"], spec["keep_fixed"]),
                         ("relabel-real", "language", (), False))
        self.assertNotIn("not-first", T.REPLABEL_REASONS)               # never the legacy gate's
        self.assertNotIn("not-first", T.REPLABEL_KEEP_FIXED)            # never Keep it fixed
        self.assertFalse(T.REPLABEL_FILE_RX.match("radarr:12:LEGACY264:not-first"))
        self.assertTrue(T.REALLOW_FILE_RX.match(NF))

    def test_a_managed_library_file_is_accepted_and_journaled_with_its_reason(self):
        self.plan_apply()
        rc, res = self.run_real()                                       # the dry run: reads only
        self.assertEqual(rc, 0, res)
        self.assertEqual([(r["file"], r["reason"], r["from"], r["to"]) for r in res["rows"]],
                         [(12, "not-first", "Silence", LABEL)])
        self.assertIn("first audio track is hin", res["rows"][0]["problem"])
        self.assertEqual(self.writes(), [])
        self.on()
        rc, res = self.run_real(apply=True, understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual([r.get("result") for r in res["rows"]], ["set"])
        self.assertEqual(self.file(12)["releaseGroup"], LABEL)
        self.assertEqual(self.radarr.writes, [("PUT", "/moviefile/12")])     # the group alone: no search, no delete
        with open(os.path.join(self.model.state_dir, "journals", res["journal"])) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"])
        self.assertEqual((rows[0]["kind"], rows[0]["reason"], rows[0]["old"]),
                         (T.REALLOW_KIND, "not-first", {"releaseGroup": "Silence"}))
        # the same undo as the Dubbed rows: the old group back exactly
        j = os.path.join(self.model.state_dir, "journals", res["journal"])
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(undo=j, apply=True, understood=True))
        self.assertEqual(self.file(12)["releaseGroup"], "Silence")
        self.assertIn("release group (radarr; not-first)", out)

    def test_the_problem_is_read_again(self):
        self.plan_apply()
        self.file(12)["mediaInfo"]["audioLanguages"] = "eng/hin"            # English first now: nothing to do
        rc, res = self.run_real()
        self.assertEqual((res["rows"], res["refused"][0]["code"]), ([], "problem-gone"))
        self.file(12)["mediaInfo"]["audioLanguages"] = "hin"                # no English at all: not this reason
        self.assertEqual(self.run_real()[1]["refused"][0]["code"], "problem-gone")

    def test_read_only_rename_only_add_on_and_keep_are_refused(self):
        for lib, word in (("radarr-archive", "protected"), ("radarr-4k", "protected"), ("sonarr-4k", "add-on")):
            with self.assertRaises(T.Abort, msg=lib) as e:
                self.run_real(file=[f"{lib}:12:not-first:Silence"])
            self.assertIn(word, str(e.exception))
        self.plan_apply()
        mv = next(x for x in self.radarr.items if x["id"] == 2)
        prof = next(p for p in self.radarr.profiles if p["id"] == mv["qualityProfileId"])
        prof["upgradeAllowed"] = False                                   # a Keep copy: refused, as the Dubbed rows
        self.on()
        rc, res = self.run_real(apply=True, understood=True)
        self.assertEqual((res["rows"], res["refused"][0]["code"]), ([], "keep"))
        self.assertEqual(self.writes(), [])

    def test_other_row_kinds_and_legacy_labels_stay_refused(self):
        for bad in ("radarr:11:not-first:LEGACY264", f"radarr:12:not-first:{LABEL}", "radarr:12:first-track:Silence",
                    "radarr:12:no-language:Silence", "radarr:12:small:Silence", "radarr:12:not-first",
                    "radarr:12:Not-First:Silence", "radarr:12:not-first:Silence\n"):
            with self.assertRaises(T.Abort, msg=bad):
                self.run_real(file=[bad])
        self.assertEqual(self.writes(), [])

    def test_the_switch_the_tick_box_and_the_cap(self):
        self.plan_apply()
        with self.assertRaises(T.Abort) as e:                           # the switch off
            self.run_real(apply=True, understood=True)
        self.assertIn("sub_audit.low_score_real_groups", str(e.exception))
        self.on()
        with self.assertRaises(T.Abort) as e:                           # the tick box
            self.run_real(apply=True)
        self.assertIn("--understood", str(e.exception))
        with self.assertRaises(T.Abort):                                # more than the cap a press
            self.run_real(file=[f"radarr:{i}:not-first:Silence" for i in range(1, T.REALLOW_MAX + 2)])
        hin = G.hin_eng(self.file(13))                                   # a second real-group file, not first
        hin["releaseGroup"] = "OtherGrp"
        rc, res = self.run_real(apply=True, understood=True, max=1, file=[NF, "radarr:13:not-first:OtherGrp"])
        self.assertEqual((len(res["rows"]), res["more"]), (1, 1))
        self.assertEqual(len(self.radarr.writes), 1)
        self.assertEqual(self.writes()[0], ("PUT", "/moviefile/12"))


def lrow(fid, item, title, group, problem="first audio track is hin (hin/eng); players start with it", **kw):
    return dict({"title": title, "year": 2001, "item_id": item, "file_id": fid, "file": f"{title}.mkv",
                 "orig": "English", "group": group, "problems": [problem]}, **kw)


class PageRows(B1.Base):
    """the service's side: realow_rows, the To fix rows and the group, the bulk bar, realow_argv"""

    def ic(self, **libs):
        wj(self.state, "import-check.json", {"instances": {n: {"rows": rows} for n, rows in libs.items()}})

    def svc(self):
        svc = self.service(jobs={})
        svc.auth_on = lambda: True
        return svc

    def test_managed_rows_get_the_button_read_only_and_add_on_do_not(self):
        self.ic(**{"radarr": [lrow(31, 21, "Made Up Night", "FLUX")],
                   "radarr-4k": [lrow(32, 22, "Made Up Day", "FLUX")],
                   "radarr-archive": [lrow(33, 23, "Made Up Dawn", "FLUX")],
                   "sonarr-4k": [lrow(34, 24, "Made Up Dusk", "FLUX")]})
        svc = self.svc()
        rows = svc.realow_rows()
        self.assertEqual(rows["language:radarr:t:21:first"]["files"], [(31, "not-first", "FLUX")])
        self.assertTrue(rows["language:radarr:t:21:first"]["ok"])
        for n in ("radarr-4k", "radarr-archive", "sonarr-4k"):
            r = next(v for k, v in rows.items() if k.startswith(f"language:{n}:"))
            self.assertFalse(r["ok"], n)
        by = {i["id"]: i for i in svc.fix_items() if i["area"] == "language"}
        it = by["language:radarr:t:21:first"]
        self.assertEqual(it["gate"], {"action": S.REALLOW_POST, "fields": {"id": "language:radarr:t:21:first"},
                                      "cls": "", "label": "Let the upgrade search find a copy with English first…"})
        self.assertIn("downloads a whole new copy", it["fix"])
        self.assertIn("may have English second too", it["fix"])
        for k, v in by.items():
            if not k.startswith(("language:radarr:", "language:-:first-tip:")):     # the group row: its own test
                self.assertNotEqual((v.get("gate") or {}).get("action"), S.REALLOW_POST, k)

    def test_other_language_rows_and_legacy_files_are_not_offered(self):
        self.ic(radarr=[lrow(41, 51, "Made Up Legacy", "LEGACY264"),                # its own (legacy) button
                        lrow(42, 52, "Made Up Missing", "FLUX", problem="audio is hin; wanted English"),
                        lrow(43, 53, "Made Up NoGroup", ""),
                        lrow(44, 54, "Made Up Tag", "FLUX",
                             problem='audio is tagged hin, and "Hindi" is a word in the title: probably a wrong tag, '
                                     'not a dub')])
        svc = self.svc()
        rows = svc.realow_rows()
        self.assertFalse([k for k in rows if k.startswith("language:")], rows)
        by = {i["id"]: i for i in svc.fix_items() if i["area"] == "language"}
        self.assertEqual(by["language:radarr:t:51:first"]["gate"]["action"], S.REPLABEL_POST)
        for k in ("language:radarr:t:52:audio", "language:radarr:t:53:first", "language:radarr:t:54:tag"):
            self.assertNotEqual((by[k].get("gate") or {}).get("action"), S.REALLOW_POST, k)

    def test_the_group_row_the_argv_and_the_bulk_bar(self):
        self.ic(**{"radarr": [lrow(60 + k, 70 + k, f"Made Up Night {k}", "FLUX") for k in range(3)],
                   "radarr-archive": [lrow(80, 90, "Made Up Kept", "FLUX")]})
        svc = self.svc()
        items = svc.fix_items()
        tip = next(i for i in items if i["id"].startswith("language:-:first-tip:"))
        self.assertEqual(tip["gate"]["action"], S.REALLOW_POST)
        self.assertEqual(tip["gate"]["fields"], {"id": tip["id"]})
        # 1.1.2 live review (core-4): 3 of the group's 4 titles can (one is in a Read only library): said as such
        self.assertEqual(tip["gate"]["label"], "Find copies with English first for 3 of these 4…")
        ids = svc.fix_group_members([tip["id"]])
        self.assertEqual(len(ids), 4)
        argv, left, over = svc.realow_argv(ids)
        self.assertEqual(argv[:3], ["relabel-real", "--page", f"--max={S.REALLOW_MAX}"])
        self.assertEqual(sorted(argv[3:]), [f"--file=radarr:{60 + k}:not-first:FLUX" for k in range(3)])
        self.assertEqual((left, over), (1, 0))                              # the Read only one, said why
        self.assertIn(("radarr-archive", "this library is Read only, so this page doesn't change its files"),
                      svc.realow_left_why(ids))
        # the confirmed press writes only what its confirm listed
        argv, _, over = svc.realow_argv(ids, only={"radarr:60:not-first:FLUX"})
        self.assertEqual((argv[3:], over), (["--file=radarr:60:not-first:FLUX"], 2))
        # the legacy button refuses them and names theirs
        with self.assertRaises(ValueError) as e:
            svc.replabel_argv(ids)
        self.assertIn(S.FIRST_TIP_OWN_BUTTON, str(e.exception))
        # the Audio language bar: the button and its cap
        lang = [i for i in items if i["area"] == "language"]
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            bar = S.fix_bulk_extra("language", lang)
        self.assertIn(f"formaction='{S.REALLOW_POST}'", bar)
        self.assertIn(S.REALLOW_LANG_BULK, bar)
        self.assertIn(("files for a new copy with the language first", S.REALLOW_MAX), S.fix_bulk_caps("language", lang))

    def test_the_service_checks_the_tick_box_and_the_switch(self):
        self.ic(radarr=[lrow(31, 21, "Made Up Night", "FLUX")])
        svc = self.svc()
        ids = ["language:radarr:t:21:first"]
        with self.assertRaises(ValueError) as e:
            svc.realow_apply(ids, {}, ["radarr:31:not-first:FLUX"])
        self.assertIn(S.REALLOW_UNDERSTOOD, str(e.exception))
        with self.assertRaises(ValueError) as e:
            svc.realow_apply(ids, {"understood": "1"}, ["radarr:31:not-first:FLUX"])
        self.assertIn("is off", str(e.exception))
        svc.cfg = dict(svc.cfg, sub_audit={"low_score_real_groups": True})
        ran = []

        def run(args, timeout):
            ran.append(args)
            out = {"ok": True, "rows": [{"library": "radarr", "file": 31, "reason": "not-first", "from": "FLUX",
                                         "to": LABEL, "result": "set"}], "refused": [], "more": 0,
                   "needs_plan": [], "summary": ["1 file", "1 relabeled"], "journal": "replace-real-20261221-101010.jsonl"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        svc.act_runner = run
        with self.assertRaises(ValueError):                                  # a list the confirm didn't make
            svc.realow_apply(ids, {"understood": "1"}, ["radarr:31:first-track:FLUX"])
        res = svc.realow_apply(ids, {"understood": "1"}, ["radarr:31:not-first:FLUX"])
        self.assertTrue(res["ok"], res)
        a = ran[-1][ran[-1].index("relabel-real"):]
        self.assertEqual(a, ["relabel-real", "--page", f"--max={S.REALLOW_MAX}", "--file=radarr:31:not-first:FLUX",
                             "--apply", "--understood"])


class Confirm(unittest.TestCase):
    ROW = {"library": "radarr", "file": 31, "item": 21, "title": "Made Up Night (2001)", "name": "Made.Up.Night.mkv",
           "from": "FLUX", "to": LABEL, "reason": "not-first",
           "problem": "first audio track is hin (hin/eng); players start with it"}

    def p(self, **kw):
        return dict({"ids": ["language:radarr:t:21:first"], "rows": [dict(self.ROW)], "refused": [], "left": 0,
                     "more": 0, "needs_plan": [], "format": "Legacy import (replace)", "label": LABEL,
                     "switch_on": True, "summary": []}, **kw)

    def test_the_red_confirm_says_what_happens(self):
        h = S.render_realow_confirm(self.p())
        self.assertIn("dlg-bad", h)                                         # the danger confirm
        self.assertIn("name=understood value=1 required>", h)               # its tick box
        self.assertIn(f"At most {S.REALLOW_MAX} files a press", h)          # the cap
        self.assertIn("This downloads a whole new copy to get the language you want first", h)
        self.assertIn("may have it second too", h)
        self.assertIn("Listed by the import check", h)
        self.assertIn("the import check looks at the new copy again", h)
        self.assertIn("Undo can't bring it back", h)                        # none for a file already replaced
        self.assertIn("Undo this run…", h)
        self.assertIn("name=file value='radarr:31:not-first:FLUX'", h)
        self.assertIn("href='/fix?area=language'", h)                       # Cancel goes back to Audio language
        self.assertNotIn("This downloads a whole new copy", S.render_realow_confirm(L.Confirm.p(L.Confirm())))

    def test_docs(self):
        root = os.path.dirname(HERE)
        with open(os.path.join(root, "docs", "write-gates.md"), encoding="utf-8") as fh:
            self.assertIn("not-first", fh.read())
        with open(os.path.join(root, "CHANGELOG.md"), encoding="utf-8") as fh:
            text = fh.read()
        # 1.1.2's own section (it was the top one; an Unreleased heading may sit above it now)
        self.assertIn("not-first", text.split("## Version 1.1.2 ", 1)[1].split("\n## ", 1)[0])


if __name__ == "__main__":
    unittest.main()
