"""Undo this run… on Plex, Jellyfin/Emby, Leaving Soon and the Activity log (docs/write-gates.md, "Undo a
media-server run"): a dry run builds a danger confirm; the tick box is checked by the service and by arrtool; the
journal is named by its file name, which must be in the service's own journals folder."""
import glob, json, os, re, subprocess, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_leaving_soon as LS  # noqa: E402
import test_media_servers as MS  # noqa: E402
import test_plex_addedat as P  # noqa: E402

PW = "correct horse battery"
PLEX_J = "plex-addedat-20261201-101010.jsonl"
LS_J = "leaving-soon-20261202-101010.jsonl"
JF_J = "jellyfin-addedat-20261203-101010.jsonl"


def dry(rows=2, more=0):
    return {"ok": True, "apply": False, "busy": False, "more": more, "summary": ["2 item(s) would be restored"],
            "rows": [{"title": f"Made Up {i}", "change": "Plex date added", "from": "Dec 1", "to": "Mar 3"}
                     for i in range(rows)]}


class Specs(unittest.TestCase):
    def test_only_a_runs_own_journal(self):
        self.assertEqual(S.undo_spec(PLEX_J)["argv"], ["plex-addedat", "--undo"])
        self.assertEqual(S.undo_spec(LS_J)["back"], "/leaving-soon")
        self.assertEqual(S.undo_spec(JF_J)["argv"], ["media-addedat", "--server=jellyfin", "--undo"])
        for bad in ("plex-addedat-undo-20261201-101010.jsonl", "leaving-soon-undo-20261201-101010.jsonl",
                    "../plex-addedat-20261201-101010.jsonl", "/x/" + PLEX_J, PLEX_J + "\n", "queue-20261201.jsonl",
                    "scenenames-20261201-101010.jsonl", ""):
            self.assertIsNone(S.undo_spec(bad), bad)

    def test_never_a_job_or_a_webhook(self):
        for k in list(S.RUN_NOW) + list(getattr(S, "WEBHOOK_JOBS", ())):
            self.assertNotIn("undo", str(k))

    def test_button_needs_a_password(self):
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("disabled", S.undo_button(PLEX_J))
        S.PAGE_AUTH_FN = lambda: True
        try:
            b = S.undo_button(PLEX_J)
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn(f"action='{S.UNDO_POST}'", b)
        self.assertNotIn("disabled", b)
        self.assertEqual(S.undo_button("scenenames-20261201-101010.jsonl"), "")

    def test_confirm_lists_changes_and_says_the_undo_of_the_undo(self):
        p = dict(dry(3, more=4), journal=PLEX_J, label="Plex dates added", back="/plex")
        h = S.render_undo_confirm(p)
        self.assertIn("dlg-bad", h)
        self.assertEqual(h.count("<b>Made Up"), 3)
        self.assertIn("4 more are not listed", h)
        self.assertIn("put back 7 changes", h)
        self.assertIn("<b>Undo:</b> none by button", h)
        self.assertIn(S._e(S.UNDO_UNDERSTOOD), h)
        self.assertIn(f"name=journal value='{PLEX_J}'", h)


class UndoService(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.jd = os.path.join(self.svc.state_dir, "journals")
        os.makedirs(self.jd, exist_ok=True)
        for n in (PLEX_J, LS_J):
            with open(os.path.join(self.jd, n), "w") as fh:
                fh.write("{}\n")
        self.ran, self.out = [], dry()

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else dict(self.out, apply=True, summary=["2 item(s) restored"])
            return subprocess.CompletedProcess(args, 0, "log line\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    def test_off_without_a_password(self):
        self.start()
        code, _, h = self.req("POST", S.UNDO_POST, self.html(), {"journal": PLEX_J})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_dry_run_then_confirmed_undo_with_fixed_arguments(self):
        self.start()
        ck = self.login()
        code, body, _ = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": PLEX_J})
        body = body.decode()
        self.assertEqual(code, 200, body)
        path = os.path.join(self.jd, PLEX_J)
        self.assertEqual(self.ran[0][-4:], ["plex-addedat", "--undo", path, "--page"])   # the dry run: no --apply
        self.assertNotIn("--apply", self.ran[0])
        self.assertIn("dlg-bad", body)
        self.assertIn("Made Up 1", body)
        code, _, h = self.req("POST", S.UNDO_POST, self.html(ck),
                              {"journal": PLEX_J, "confirmed": "1", "understood": "1"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/media?server=plex&msg="), h["Location"])
        self.assertEqual(self.ran[1][-6:], ["plex-addedat", "--undo", path, "--page", "--apply", "--understood"])
        self.assertIn("2 item(s) restored", list(self.svc.flash.values())[-1])

    def test_confirmed_needs_the_tick_box(self):
        self.start()
        ck = self.login()
        code, _, h = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": LS_J, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/leaving-soon?error="), h["Location"])
        self.assertEqual(self.ran, [])

    def test_a_journal_not_in_the_folder_or_a_path_is_refused(self):
        self.start()
        ck = self.login()
        for name in ("plex-addedat-20990101-000000.jsonl", "../journals/" + PLEX_J, os.path.join(self.jd, PLEX_J),
                     "scenenames-20261201-101010.jsonl"):
            for extra in ({}, {"confirmed": "1", "understood": "1"}):
                code, _, h = self.req("POST", S.UNDO_POST, self.html(ck), dict(extra, journal=name))
                self.assertEqual(code, 303, name)
                self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_nothing_to_undo_and_a_busy_job(self):
        self.start()
        ck = self.login()
        self.out = dict(dry(0), summary=["0 item(s) would be restored; 2 left alone (changed since)"])
        h = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": PLEX_J})[2]
        # A3: nothing to put back is a blue note on the page, not a red error, and has no "Undo this run:" prefix
        self.assertIn("note=", h["Location"])
        self.assertNotIn("error=", h["Location"])
        said = list(self.svc.flash.values())[-1]
        self.assertTrue(said.startswith("Nothing to put back: 0 item(s) would be restored"), said)
        self.assertNotIn("Undo this run:", said)
        self.out = dict(dry(), ok=False, busy=True)
        h = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": PLEX_J})[2]
        self.assertIn("error=", h["Location"])
        self.assertIn("another run", list(self.svc.flash.values())[-1])
        self.svc.running = "leaving-soon"
        before = len(self.ran)
        h = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": LS_J})[2]
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(self.ran), before)

    def test_set_to_1080p_journal_has_the_same_gate(self):
        # 1.0.5: a Set to 1080p… run's journal goes through the same dry run, danger confirm and tick box
        j = "res-label-20261214-101010.jsonl"
        self.start()
        with open(os.path.join(self.jd, j), "w") as fh:
            fh.write("{}\n")
        ck = self.login()
        self.out = dict(dry(1), rows=[{"title": "Made Up", "change": "quality label (radarr)",
                                       "from": "Bluray-1080p", "to": "Bluray-2160p"}])
        code, body, _ = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": j, "back": "/activity"})
        body = body.decode()
        self.assertEqual(code, 200, body)
        path = os.path.join(self.jd, j)
        self.assertEqual(self.ran[0][-4:], ["fix-resolution-label", "--undo", path, "--page"])
        self.assertIn("dlg-bad", body)
        self.assertIn("Bluray-1080p → Bluray-2160p", body)
        code, _, h = self.req("POST", S.UNDO_POST, self.html(ck), {"journal": j, "back": "/activity", "confirmed": "1"})
        self.assertIn("error=", h["Location"])                          # no tick box: refused, nothing run
        self.assertEqual(len(self.ran), 1)
        code, _, h = self.req("POST", S.UNDO_POST, self.html(ck),
                              {"journal": j, "back": "/activity", "confirmed": "1", "understood": "1"})
        self.assertTrue(h["Location"].startswith("/activity?msg="), h["Location"])
        self.assertEqual(self.ran[1][-6:], ["fix-resolution-label", "--undo", path, "--page", "--apply",
                                            "--understood"])

    def test_cross_origin_refused(self):
        self.start()
        ck = self.login()
        self.assertEqual(self.req("POST", S.UNDO_POST, dict(ck, Accept="text/html"), {"journal": PLEX_J})[0], 403)
        self.assertEqual(self.ran, [])


class ArrtoolPage(P.Movies):
    """arrtool's side: --page prints the rows; --page --apply refuses without --understood"""
    def journal(self):
        self.run_cmd("plex-addedat", apply=True)
        return glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-2*.jsonl"))[0]

    def test_page_dry_run_lists_rows_and_writes_nothing(self):
        j = self.journal()
        before = self.plex.added(11)
        rc, out = self.run_cmd("plex-addedat", undo=j, page=True)
        self.assertEqual(rc, 0, out)
        res = json.loads(out.strip().splitlines()[-1])
        self.assertFalse(res["apply"])
        self.assertEqual({r["change"] for r in res["rows"]}, {"Plex date added"})
        self.assertEqual(len(res["rows"]), 2)
        self.assertEqual(self.plex.added(11), before)
        self.assertEqual(glob.glob(os.path.join(self.cfg["state_dir"], "journals", "plex-addedat-undo-*")), [])

    def test_page_apply_needs_understood(self):
        j = self.journal()
        before = self.plex.added(11)
        with self.assertRaises(T.Abort) as e:
            self.run_cmd("plex-addedat", undo=j, page=True, apply=True)
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.plex.added(11), before)
        rc, out = self.run_cmd("plex-addedat", undo=j, page=True, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        res = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(res["ok"] and res["apply"])
        self.assertNotEqual(self.plex.added(11), before)

    def test_the_plain_cli_is_unchanged(self):
        j = self.journal()
        rc, out = self.run_cmd("plex-addedat", undo=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertNotIn('"rows"', out)


class MediaPage(MS.AddedAt):
    def test_page_dry_run_lists_the_jellyfin_date(self):
        self.run_cmd("media-addedat", apply=True)
        j = glob.glob(os.path.join(self.cfg["state_dir"], "journals", f"{self.KIND}-addedat-2*.jsonl"))[0]
        writes = len(self.ms.writes)
        rc, out = self.run_cmd("media-addedat", undo=j, page=True)
        res = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(rc, 0, out)
        self.assertEqual([r["change"] for r in res["rows"]], ["Jellyfin date added"])
        self.assertEqual(len(self.ms.writes), writes)                    # the dry run writes nothing
        rc, out = self.run_cmd("media-addedat", undo=j, page=True, apply=True)
        self.assertEqual(rc, 2, out)                                      # no --understood: refused
        self.assertEqual(len(self.ms.writes), writes)


class LeavingSoonPage(LS.Sync):
    def test_page_dry_run_lists_what_leaves_the_collection(self):
        self.run_ls(apply=True)
        j = glob.glob(os.path.join(self.cfg["state_dir"], "journals", "leaving-soon-2*.jsonl"))[0]
        rc, out = self.run_ls(undo=j, page=True)
        res = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(res["rows"])
        self.assertEqual({r["to"] for r in res["rows"]}, {"taken out (held out)"})
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        rc, out = self.run_ls(undo=j, page=True, apply=True)
        self.assertEqual(rc, 2)
        self.assertIn("--understood", out)
        rc, out = self.run_ls(undo=j, page=True, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), set())


def load_tests(loader, tests, pattern):
    """only this module's own tests (ArrtoolPage borrows Movies' setUp, not its tests)"""
    suite = unittest.TestSuite()
    for cls in (Specs, UndoService, ArrtoolPage, MediaPage, LeavingSoonPage):
        names = [n for n in loader.getTestCaseNames(cls) if n in cls.__dict__]
        suite.addTests(cls(n) for n in names)
    return suite


if __name__ == "__main__":
    unittest.main()
