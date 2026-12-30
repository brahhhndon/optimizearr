"""1.1.2, the owner's decision 13 of 2026-12-21: one Undo list (/undo), newest first, each row its existing undo's
own button (a confirm page first) or "No undo" said plainly; "Undo this Apply…" on the Apply card and the Apply
result, the Restore gate's own form for the backup that Apply took first. Nothing here is a new write.
Offline; made-up names only. Run: python3 -m unittest tests.test_undo_list -v"""
import datetime
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_ladder_editor as LE  # noqa: E402

BK = "pre-apply-20261220-101010"


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))


def forms(h, action):
    return re.findall(r"<form\b[^>]*action='" + re.escape(action) + r"'[^>]*>.*?</form>", h, re.S)


class UndoList(LE.Pages):
    def seed(self):
        sd = self.svc.state_dir
        # an Apply's backup, its journal saying it changed radarr
        os.makedirs(os.path.join(sd, BK))
        with open(os.path.join(sd, BK, "radarr.json"), "w") as fh:
            json.dump({}, fh)
        with open(os.path.join(sd, BK, "journal.jsonl"), "w") as fh:
            fh.write(json.dumps({"at": "2026-12-20T10:10:12", "method": "PUT", "instance": "radarr",
                                 "path": "/api/v3/customformat/1", "phase": "ok"}) + "\n")
        jd = os.path.join(sd, "journals")
        os.makedirs(jd, exist_ok=True)
        # a run with its own Undo this run… (Set to 1080p…), and one with no undo (a queue removal)
        for name, at in (("res-label-20261221-090000.jsonl", "2026-12-21T09:00:00"),
                         ("queue-clean-20261219-080000.jsonl", "2026-12-19T08:00:05")):
            with open(os.path.join(jd, name), "w") as fh:
                fh.write(json.dumps({"at": at, "method": "PUT", "instance": "radarr",
                                     "path": "/api/v3/moviefile/editor", "phase": "ok"}) + "\n")
        # a config backup a Settings save kept
        cb = os.path.join(sd, "config-backups")
        os.makedirs(cb, exist_ok=True)
        with open(os.path.join(cb, "instances-20261218-070000.json"), "w") as fh:
            json.dump({}, fh)

    def test_every_undo_in_one_list_newest_first(self):
        self.seed()
        code, body, _ = self.req("GET", "/undo")
        h = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("All undos</h1>", h)
        t = text(h)
        # each kind, with what it undoes
        self.assertIn("Apply: 1 change in radarr", t)
        self.assertIn(text(S.journal_html("res-label-20261221-090000.jsonl")), t)
        # the Apply's undo is the Restore gate's own form (its dry run and danger confirm come first)
        rs = forms(h, S.RESTORE_POST)
        self.assertEqual(len(rs), 1, rs)
        self.assertIn(f"name=backup value='{BK}'", rs[0])
        self.assertIn("name=instance value='radarr'", rs[0])
        self.assertIn("Undo this Apply…", rs[0])
        self.assertNotIn("confirmed", rs[0])
        # the run's undo is its Undo this run… (UNDO_POST, a dry run on a danger confirm first)
        us = forms(h, S.UNDO_POST)
        self.assertEqual(len(us), 1, us)
        self.assertIn("name=journal value='res-label-20261221-090000.jsonl'", us[0])
        self.assertNotIn("confirmed", us[0])
        # a run with no undo says so plainly
        self.assertIn("No undo: a download removed from the queue stays removed.", t)       # live review core-19
        self.assertNotIn("None:", t)
        self.assertIn("what happened", t)
        # the config save's Roll back… (its own confirm page)
        cf = forms(h, S.ROLLBACK_POST)
        self.assertEqual(len(cf), 1)
        self.assertIn("name='backup' value='instances-20261218-070000.json'", cf[0])
        # newest first: the run (12-21), the Apply (12-20), the queue removal (12-19), the config save (12-18)
        order = [h.index(x) for x in ("res-label-20261221-090000.jsonl", f"value='{BK}'",
                                      "queue-clean-20261219-080000.jsonl", "instances-20261218-070000.json")]
        self.assertEqual(order, sorted(order))
        # nothing on the page is a confirm itself: every form is a first press
        self.assertNotIn("name=confirmed", h)
        self.assertNotIn("name=understood", h)

    def test_a_run_longer_than_is_read_says_at_least(self):
        self.seed()
        p = os.path.join(self.svc.state_dir, "journals", "res-label-20261221-090000.jsonl")
        with open(p) as fh:
            line = fh.read()
        for n, words in ((1000, "(1,000 changes)"), (1001, "(at least 1,000 changes)")):
            with open(p, "w") as fh:
                fh.write(line * n)
            self.assertIn(words, text(self.req("GET", "/undo")[1].decode()))

    def test_staged_changes_turn_roll_back_off(self):
        self.seed()
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        h = self.req("GET", "/undo")[1].decode()
        self.assertEqual(forms(h, S.ROLLBACK_POST), [])
        self.assertIn("Off while Changes holds staged edits", h)

    def test_empty(self):
        h = self.req("GET", "/undo")[1].decode()
        self.assertIn("Nothing to undo", text(h))

    def test_apps_and_to_fix_undos_are_their_own_buttons(self):
        rows = [{"at": "2026-12-21T08:00:00", "what": "radarr: Reject Blocklisted off → on", "do": "mm-propers",
                 "instance": "radarr", "undo": {"do": "mm-propers", "instance": "radarr", "value": "false",
                                                "label": "Undo…"}},
                {"at": "2026-12-21T07:00:00", "what": "radarr: a change", "why": "not read back: look in the app"}]
        items = [{"what": "Changed from this page: tagged", "detail": "2 torrents", "area": "torrents",
                  "acts": [{"do": "qbit-undo", "target": "qb20261221063000abcd", "label": "Undo…"}]},
                 {"what": "Quarantined 3 files", "detail": "1.2 GB", "area": "storage",
                  "acts": [{"do": "quarantine-undo", "target": "qr20261220053000abcd", "label": "Move back…"}]}]
        self.svc.fix_recent = lambda days=7: rows
        auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True                    # a page password is set: the buttons are live
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", auth))
        self.svc.fix_items = lambda *a, **k: items
        got = S.undo_list_rows(self.svc)
        kinds = [r["kind"] for r in got]
        self.assertEqual(kinds, ["Apps fix", "Apps fix", "Torrents", "Quarantine"])
        h = S.render_undo_list(got)
        acts = forms(h, "/act")
        self.assertEqual(len(acts), 3)
        self.assertTrue(any("value='qbit-undo'" in f and "name=back value='/undo'" in f for f in acts))
        self.assertTrue(any("value='quarantine-undo'" in f and "name=back value='/undo'" in f for f in acts))
        self.assertIn("No undo: not read back: look in the app", text(h))

    def test_a_button_pressed_here_comes_back_here(self):
        """U3-4 (1.3.0): Cancel, a refusal and the result go to the Undo list, with its Type filter"""
        self.assertEqual(S.UNDO_BACKS, {"/undo"} | {f"/undo?type={k}" for k, _w, _f in S.UNDO_TYPES})
        self.assertEqual([S.act_back(b) for b in ("/undo", "/undo?type=fix", "/undo?type=x", "/undo#x")],
                         ["/undo", "/undo?type=fix", "/fix", "/fix"])
        self.seed()
        self.svc.fix_recent = lambda days=7: [
            {"at": "2026-12-20T12:00:00", "do": "stop-checking", "instance": "radarr", "what": "stopped", "undo":
             {"form": "config", "section": "stop_checking_undo", "instance": "radarr", "backup": "x", "label": "Undo…"}}]
        h = self.req("GET", "/undo?type=button")[1].decode()
        for action in (S.RESTORE_POST, S.UNDO_POST, S.ROLLBACK_POST, S.CONFIG_POST):
            got = forms(h, action)
            self.assertTrue(got, action)
            for f in got:
                self.assertRegex(f, r"name='?back'? value='/undo\?type=button'", action)
        page_ = dict(self.origin, **LE.HTML)
        for path, form in ((S.RESTORE_POST, {"backup": "nope", "instance": "radarr"}),
                           (S.ROLLBACK_POST, {"backup": "nope"})):
            for back, want in (("/undo?type=apply", "/undo?type=apply&error="), ("https://x.example/", None)):
                code, _b, hd = self.req("POST", path, dict(form, back=back), page_)
                self.assertEqual(code, 303, path)
                to = hd.getheader("Location")
                self.assertTrue(to.startswith(want or "/") and "x.example" not in to, to)

    def test_old_entry_points_link_here(self):
        self.assertIn("href='/undo'", S.ALL_UNDOS)
        self.assertEqual(S.PAGE_TOOLS["Undo an apply"][0][0], "/undo")
        h = self.req("GET", "/activity?kind=undo")[1].decode()
        self.assertIn("<a href='/undo'>Every undo in one list → All undos</a>", h)


class UpgradeSearchRuns(LE.Pages):
    """live review core-19: an upgrade search run's journal (sweep-…) holds only searches, refreshes and grabs, so
    undo-labels would put nothing back: no button, no command, "No undo" said plainly. Its import repairs and quality
    fixes keep their own undo"""

    def seed(self):
        jd = os.path.join(self.svc.state_dir, "journals")
        os.makedirs(jd, exist_ok=True)
        rows = {"sweep-20261221-115300.jsonl": [
                    {"at": "2026-12-21T11:53:01", "method": "POST", "instance": "radarr", "path": "/api/v3/command",
                     "body": {"name": "MoviesSearch", "movieIds": [1]}, "old": None, "phase": "attempt"},
                    {"at": "2026-12-21T13:40:00", "method": "POST", "instance": "radarr", "path": "/api/v3/command",
                     "body": None, "old": None, "phase": "ok"}],
                "sweep-repairs-20261221.jsonl": [
                    {"at": "2026-12-21T11:54:00", "method": "PUT", "instance": "radarr",
                     "path": "/api/v3/moviefile/7", "body": {"releaseGroup": "QxR"}, "old": {"releaseGroup": None},
                     "phase": "ok"}],
                "replace-label-20261220-232100.jsonl": [
                    {"at": "2026-12-20T23:21:00", "method": "PUT", "instance": "radarr",
                     "path": "/api/v3/moviefile/8", "body": {"releaseGroup": "LEGACYREPLACE"},
                     "old": {"releaseGroup": "LEGACY264"}, "phase": "ok"}]}
        for name, rs in rows.items():
            with open(os.path.join(jd, name), "w") as fh:
                fh.write("".join(json.dumps(r) + "\n" for r in rs))

    def test_no_undo_for_searches(self):
        _testenv.fix_clock(self, S, lambda: datetime.datetime(2026, 12, 22, 12))          # the day after the run: under 14 days
        self.assertIsNone(S.journal_undo("sweep-20261221-115300.jsonl", "/x/sweep-20261221-115300.jsonl"))
        self.assertEqual(S.journal_undo("sweep-repairs-20261221.jsonl", "/x/j")[0], "undo-labels")
        self.assertEqual(S.journal_undo("sweep-quality-20261221.jsonl", "/x/j")[0], "repair-quality")
        self.seed()
        got = {r["what"].split("</span>")[0]: r for r in S.undo_list_rows(self.svc) if r["kind"] == "Run"}
        sw = next(r for k, r in got.items() if "sweep-20261221-115300" in k)
        # 1.1.2 (the owner's approval of 2026-12-21): no queue check covers the run, so Undo this search run… shows
        # (its dry run decides); it is a GET to its own confirm, never undo-labels
        self.assertIn(f"action='{S.SEARCH_UNDO_PATH}'", sw["undo"])
        self.assertIn("method=get", sw["undo"])
        self.assertIn("Undo this search run…", sw["undo"])
        self.assertNotIn("undo-labels", sw["undo"])
        self.assertIn("Searches for better copies", sw["what"])
        # its time is its last write (as the Activity log says), not the file name's start
        self.assertEqual(sw["at"], "2026-12-21T13:40:00")
        rep = next(r for k, r in got.items() if "sweep-repairs" in k)
        self.assertIn(f"action='{S.UNDO_POST}'", rep["undo"])            # 1.3.0 (M7-2): a button, no command
        # the Activity log's Undo filter no longer lists the search run as undoable
        h = self.req("GET", "/activity?kind=undo")[1].decode()
        self.assertNotIn("undo-labels " + os.path.join(self.svc.state_dir, "journals", "sweep-20261221-115300"), h)

    def test_low_score_run_is_explained(self):
        self.seed()
        h = self.req("GET", "/undo")[1].decode()
        t = text(h)
        self.assertIn("Low score for a new copy, Dec 20 23:21", t)
        self.assertIn("Files given a low score so the upgrade search replaces them (To fix → Let the upgrade search "
                      "replace…). Undo gives them their old label back.", t)

    def test_config_save_words(self):
        w = S.config_note_words
        self.assertEqual(w("Before a save: Schedule, 1 change"), "Schedule settings saved (1 change)")
        self.assertEqual(w("Before an Apply: Libraries, 2 changes"), "Settings changed by an Apply: Libraries "
                                                                       "(2 changes)")
        self.assertEqual(w("Before a save: Schedule, Libraries, 3 changes"), "Settings saved: Schedule, Libraries "
                                                                              "(3 changes)")
        self.assertEqual(w("Before a roll back: Schedule, 1 change"), "Settings rolled back: Schedule (1 change)")
        self.assertEqual(w("Before an Apply"), "Settings changed by an Apply")
        self.assertEqual(w(None), "Settings saved")
        self.assertEqual(w("Before a save: no setting changed"), "Settings saved (no setting changed)")

    def test_header_link_names_the_backups_page(self):
        self.assertEqual(S.PAGE_TOOLS["Undo"][0][:2], ("/backups", "Radarr/Sonarr backups"))


class UndoThisApply(unittest.TestCase):
    AP = {"at": "2026-12-20T10:10:10", "rc": 0, "verify_rc": 0, "backup": BK, "summary": "APPLY OK"}

    def test_on_the_apply_card(self):
        card = S.apply_card(dict(self.AP), (), ["radarr", "sonarr"])
        # core-19: two libraries or more get one Undo this Apply… that opens the library picker (a GET)
        self.assertEqual(forms(card, S.RESTORE_POST), [])
        self.assertIn(f"href='/undo/apply?backup={BK}'>Undo this Apply…</a>", card)
        self.assertIn("href='/undo'", card)
        one = S.apply_card(dict(self.AP), (), ["radarr"])
        self.assertIn(">Undo this Apply…</button>", one)

    def test_on_the_apply_result(self):
        # a failed check after the writes: the result card (not the all-clear one) has it too
        ap = dict(self.AP, verify_rc=1, verify_summary="VERIFY FAILED: x")
        h = S.render_apply_state(ap, libs=["radarr"])
        fs = forms(h, S.RESTORE_POST)
        self.assertEqual(len(fs), 1)
        self.assertIn(">Undo this Apply…</button>", fs[0])

    def test_none_without_a_backup_or_while_running(self):
        self.assertEqual(S.apply_undo_line({"at": "x", "rc": 0}), "")
        self.assertEqual(S.apply_undo_line(dict(self.AP, running=True), ["radarr"]), "")
        self.assertEqual(S.apply_undo_line(dict(self.AP, backup="../x"), ["radarr"]), "")
        # no library named: the link to its backup on Undo an apply, where each library has Restore…
        self.assertIn(f"href='/backups?show={BK}#b-{BK}'>Undo this Apply…</a>", S.apply_undo_line(dict(self.AP)))


if __name__ == "__main__":
    unittest.main()
