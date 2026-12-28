"""1.0.7: To fix → Encodes the arr holds as Remux → Fix the label… (docs/write-gates.md, "Fix a Remux label from To
fix"): repair-quality's own write for the files of the To fix rows, behind a dry run and a confirm with a tick box
(checked by the service and arrtool), a cap per press in both, each file read again right before, a journal first and
the page's Undo this run… (repair-quality --undo --page). Offline (MemArr). Made-up titles only."""
import copy, glob, json, os, re, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_decisions as D  # noqa: E402
from test_res_label import rq, qdefs, RADARR_Q, BR1080, RMX1080, REV  # noqa: E402


def remux_file(name):
    return {"quality": {"quality": dict(RMX1080), "revision": dict(REV)},
            "mediaInfo": {"videoCodec": "x265", "audioCodec": "DTS", "runTime": "1:50:00", "resolution": "1920x800"},
            "sceneName": name.replace(".mkv", ""), "relativePath": name}


class Command(unittest.TestCase):
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        I.Integration.setUp(self)
        self.radarr.qdefs = qdefs(RADARR_Q)
        self.file(12).update(remux_file("Made.Up.Ride.2011.1080p.BluRay.x265-GRP.mkv"))
        self.file(13).update(remux_file("Made.Up.Walk.2002.1080p.BluRay.x265-GRP.mkv"))

    def file(self, fid):
        return next(x for x in self.radarr.files if x["id"] == fid)

    def args(self, **kw):
        return dict({"file": None, "max": T.REMUX_LABEL_MAX, "page": True, "apply": False, "understood": False,
                     "undo": None, "only": None}, **kw)

    def last(self, out):
        return json.loads(out.strip().splitlines()[-1])

    def test_dry_run_then_apply_needs_understood_then_sets_and_renames(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(file=["radarr:12:Bluray-1080p"]))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertEqual([(r["file"], r["quality"], r["to"]) for r in res["rows"]],
                         [(12, "Remux-1080p", "Bluray-1080p")])
        self.assertEqual(self.radarr.writes, [])
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_repair_quality, **self.args(file=["radarr:12:Bluray-1080p"], apply=True))
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.radarr.writes, [])
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(file=["radarr:12:Bluray-1080p"], apply=True,
                                                                 understood=True))
        res = self.last(out)
        self.assertTrue(res["ok"], out)
        self.assertEqual(self.file(12)["quality"]["quality"]["name"], "Bluray-1080p")
        self.assertEqual(self.file(12)["quality"]["revision"], REV)
        self.assertEqual(self.file(13)["quality"]["quality"], RMX1080)          # not pressed: untouched
        self.assertEqual([w for w in self.radarr.writes], [("PUT", "/moviefile/editor"), ("POST", "/command")])
        self.assertTrue(res["journal"].startswith("quality-"))
        with open(os.path.join(self.model.state_dir, "journals", res["journal"])) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows][:2], ["attempt", "ok"])
        self.assertNotIn("mediaInfo", json.dumps(rows))
        # the page's Undo this run…: a JSON dry run, then --apply with the tick box
        j = os.path.join(self.model.state_dir, "journals", res["journal"])
        self.assertEqual(S.undo_spec(res["journal"])["argv"], ["repair-quality", "--undo"])
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(undo=j))
        u = self.last(out)
        self.assertEqual(len(u["rows"]), 1)
        self.assertEqual((u["rows"][0]["from"], u["rows"][0]["to"]), ("Bluray-1080p", "Remux-1080p"))
        self.assertEqual(len(self.radarr.writes), n)
        with self.assertRaises(T.Abort):
            self.run_cmd(T.cmd_repair_quality, **self.args(undo=j, apply=True))
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(undo=j, apply=True, understood=True))
        self.assertTrue(self.last(out)["ok"])
        self.assertEqual(self.file(12)["quality"]["quality"]["name"], "Remux-1080p")
        self.assertIsNone(S.undo_spec(os.path.basename(glob.glob(os.path.join(
            self.model.state_dir, "journals", "quality-undo-*.jsonl"))[0])))

    def test_changed_since_and_the_cap_and_bad_arguments(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(file=["radarr:12:WEBDL-1080p"], apply=True,
                                                                 understood=True))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertIn("changed since the audit", res["refused"][0]["why"])
        self.assertEqual(self.radarr.writes, [])
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(
            file=["radarr:12:Bluray-1080p", "radarr:13:Bluray-1080p"], max=1))
        res = self.last(out)
        self.assertEqual((len(res["rows"]), res["more"]), (1, 1))
        with mock.patch.object(T, "REMUX_LABEL_MAX", 1):
            with self.assertRaises(T.Abort):
                self.run_cmd(T.cmd_repair_quality, **self.args(
                    file=["radarr:12:Bluray-1080p", "radarr:13:Bluray-1080p"]))
        for bad in ("radarr:12", "radarr:12:Remux-1080p", "../x:12:Bluray-1080p", "radarr:0:Bluray-1080p",
                    "nope:12:Bluray-1080p", "radarr:12:Bluray-1080p --apply"):
            with self.assertRaises(T.Abort, msg=bad):
                self.run_cmd(T.cmd_repair_quality, **self.args(file=[bad]))

    def test_read_only_library_is_refused_and_says_why(self):
        self.disney.qdefs = qdefs(RADARR_Q)
        self.disney.items = [{"id": 9, "title": "Made Up Shelf", "year": 2002, "qualityProfileId": 1}]
        self.disney.files = [dict(remux_file("Made.Up.Shelf.2002.1080p.BluRay.x265-GRP.mkv"), id=91, movieId=9)]
        rc, out = self.run_cmd(T.cmd_repair_quality, **self.args(file=["radarr-archive:91:Bluray-1080p"], apply=True,
                                                                 understood=True))
        res = self.last(out)
        self.assertEqual(res["rows"], [])
        self.assertIn("report only", res["refused"][0]["why"])
        self.assertEqual(self.disney.writes, [])


MM = {"at": "2026-12-14T10:00:00", "instances": {
    "radarr": {"counts": {}, "rows": [], "remux": [
        {"instance": "radarr", "title": "Made Up Ride (2011)", "item": 7, "file": 12, "name": "Made.Up.Ride.mkv",
         "quality": "Remux-1080p", "to": "Bluray-1080p", "why": ["the video was encoded with x265"]},
        {"instance": "radarr", "title": "Made Up Walk (2002)", "item": 8, "file": 13, "name": "Made.Up.Walk.mkv",
         "quality": "Remux-1080p", "to": "Bluray-1080p", "why": ["the video was encoded with x265"]}]},
    "radarr-archive": {"counts": {}, "rows": [], "remux": [
        {"instance": "radarr-archive", "title": "Made Up Shelf (2002)", "item": 9, "file": 91, "name": "Shelf.mkv",
         "quality": "Remux-1080p", "to": "Bluray-1080p", "why": ["x"]}]}}}


class Page(D.HttpBase):
    PW = "correct horse battery"
    ROW = "mislabeled-remux:radarr:12"

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "mismatches.json"), "w") as fh:
            json.dump(MM, fh)
        self.ran = []
        self.out = {"ok": True, "rows": [{"library": "radarr", "file": 12, "title": "Made Up Ride (2011)",
                                          "name": "Made.Up.Ride.mkv", "quality": "Remux-1080p", "to": "Bluray-1080p",
                                          "why": "the video was encoded with x265"}],
                    "refused": [], "more": 0, "summary": ["1 file(s) held as Remux that are encodes can be fixed"],
                    "journal": None}

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else dict(self.out, journal="quality-20261214-101010.jsonl",
                                                              summary=self.out["summary"] + ["1 set"])
            return subprocess.CompletedProcess(args, 0, "banner\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": self.PW, "again": self.PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def argv(self, n):
        a = self.ran[n]
        return a[a.index("repair-quality"):]

    def test_rows_buttons_and_the_library_rule(self):
        self.start()
        rows = self.svc.remuxlabel_rows()
        self.assertEqual((rows[self.ROW]["files"], rows[self.ROW]["ok"]), ([(12, "Bluray-1080p")], True))
        ro = rows["mislabeled-remux:radarr-archive:91"]
        self.assertFalse(ro["ok"])
        self.assertIn("To allow Fix the label… here", ro["why"])
        items = {i["id"]: i for i in self.svc.fix_items() if i["area"] == "mislabeled-remux"}
        S.PAGE_AUTH_FN = lambda: True
        self.assertIn(f"action='{S.REMUX_POST}'", S.fix_actions(items[self.ROW], back="/fix"))
        self.assertIn("Fix the label…", S.fix_actions(items[self.ROW], back="/fix"))
        self.assertNotIn(S.REMUX_POST, S.fix_actions(items["mislabeled-remux:radarr-archive:91"], back="/fix"))
        self.assertIn("To allow Fix the label… here", items["mislabeled-remux:radarr-archive:91"]["fix"])
        h = S.render_fix(list(items.values()), area="mislabeled-remux")
        self.assertIn(f"formaction='{S.REMUX_POST}'", h)
        self.assertIn("Fix the ticked labels…", h)

    def test_dry_run_then_confirmed_with_fixed_arguments(self):
        self.start()
        ck = self.login()
        code, body, _ = self.req("POST", S.REMUX_POST, self.html(ck), {"id": self.ROW})
        body = body.decode()
        self.assertEqual(code, 200, body)
        want = ["repair-quality", "--page", f"--max={S.REMUX_LABEL_MAX}", "--file=radarr:12:Bluray-1080p"]
        self.assertEqual(self.argv(0), want)
        self.assertIn("<span class=nw>Remux-1080p</span> → <b class=nw>Bluray-1080p</b>", body)
        self.assertIn(S._e(S.one_file_words(S.REMUX_LABEL_UNDERSTOOD, 1)), body)
        self.assertIn("repair-quality --undo", body)
        code, _, h = self.req("POST", S.REMUX_POST, self.html(ck), {"id": self.ROW, "confirmed": "1"})
        self.assertIn("error=", h["Location"])                                # no tick box: refused
        self.assertEqual(len(self.ran), 1)
        code, _, h = self.req("POST", S.REMUX_POST, self.html(ck), {"id": self.ROW, "confirmed": "1",
                                                                    "understood": "1", "file": "radarr:12:Bluray-1080p"})
        self.assertEqual(code, 303)
        self.assertEqual(self.argv(1), want + ["--apply", "--understood"])
        msg = list(self.svc.flash.values())[-1]
        self.assertIn("Undo: Undo this run… on Activity log → Undo", msg)

    def test_the_press_sets_only_the_files_the_page_listed(self):
        """1.2.8 (confirms-3): the other ticked row was shown as left alone, so it isn't in the press"""
        self.start()
        ck = self.login()
        two = [("id", self.ROW), ("id", "mislabeled-remux:radarr:13")]
        self.out["refused"] = [{"library": "radarr", "file": 13, "title": "Made Up Walk", "why": "changed since the audit"}]
        page = self.req("POST", S.REMUX_POST, self.html(ck), two)[1].decode()
        self.assertEqual(len([a for a in self.ran[0] if a.startswith("--file=")]), 2)
        self.assertEqual(re.findall(r"name=file value='([^']*)'", page), ["radarr:12:Bluray-1080p"])
        ok = [("confirmed", "1"), ("understood", "1")]
        for files in ([], ["x"], ["radarr:12:Bluray-1080p\nx"], ["radarr:12:WEBDL-1080p"]):
            h = self.req("POST", S.REMUX_POST, self.html(ck), two + ok + [("file", v) for v in files])[2]
            self.assertIn("error=", h["Location"], files)
        self.assertEqual(len(self.ran), 1)
        self.req("POST", S.REMUX_POST, self.html(ck), two + ok + [("file", "radarr:12:Bluray-1080p")])
        self.assertEqual([a for a in self.ran[1] if a.startswith("--file=")], ["--file=radarr:12:Bluray-1080p"])

    def test_refusals_and_cap(self):
        self.start()
        code, _, h = self.req("POST", S.REMUX_POST, self.html(), {"id": self.ROW})     # no password yet
        self.assertIn("error=", h["Location"])
        ck = self.login()
        for row in ("mislabeled-remux:radarr-archive:91", "mislabeled-remux:radarr:99", self.ROW + " --apply", ""):
            code, _, h = self.req("POST", S.REMUX_POST, self.html(ck), {"id": row})
            self.assertIn("error=", h["Location"], row)
        self.assertEqual(self.req("POST", S.REMUX_POST, dict(ck, Accept="text/html"), {"id": self.ROW})[0], 403)
        self.assertEqual(self.ran, [])
        with mock.patch.object(S, "REMUX_LABEL_MAX", 1):
            argv, left, over = self.svc.remuxlabel_argv([self.ROW, "mislabeled-remux:radarr:13"])
        self.assertEqual([a for a in argv if a.startswith("--file=")], ["--file=radarr:12:Bluray-1080p"])
        self.assertEqual((left, over), (0, 1))

    def test_never_a_job(self):
        self.assertNotIn("repair-quality", json.dumps(S.JOB_ARGS))
        for k in S.RUN_NOW:
            self.assertNotIn("repair-quality", str(k))


if __name__ == "__main__":
    unittest.main()
