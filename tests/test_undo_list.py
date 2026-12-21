"""1.1.2, the owner's decision 13 of 2026-12-21: one Undo list (/undo), newest first, each row its existing undo's
own button (a confirm page first) or "No undo" said plainly; "Undo this Apply…" on the Apply card and the Apply
result, the Restore gate's own form for the backup that Apply took first. Nothing here is a new write.
Offline; made-up names only. Run: python3 -m unittest tests.test_undo_list -v"""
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
        for name in ("res-label-20261221-090000.jsonl", "queue-clean-20261219-080000.jsonl"):
            with open(os.path.join(jd, name), "w") as fh:
                fh.write(json.dumps({"at": "2026-12-21T09:00:00", "method": "PUT", "instance": "radarr",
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
        self.assertIn("Undo</h1>", h)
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
        self.assertTrue(any("value='qbit-undo'" in f and "value='/fix?area=torrents'" in f for f in acts))
        self.assertTrue(any("value='quarantine-undo'" in f and "value='/fix?area=storage'" in f for f in acts))
        self.assertIn("No undo: not read back: look in the app", text(h))

    def test_old_entry_points_link_here(self):
        self.assertIn("href='/undo'", S.ALL_UNDOS)
        self.assertEqual(S.PAGE_TOOLS["Undo an apply"][0][0], "/undo")
        h = self.req("GET", "/activity?kind=undo")[1].decode()
        self.assertIn("<a href='/undo'>Every undo in one list → Undo</a>", h)


class UndoThisApply(unittest.TestCase):
    AP = {"at": "2026-12-20T10:10:10", "rc": 0, "verify_rc": 0, "backup": BK, "summary": "APPLY OK"}

    def test_on_the_apply_card(self):
        card = S.apply_card(dict(self.AP), (), ["radarr", "sonarr"])
        fs = forms(card, S.RESTORE_POST)
        self.assertEqual(len(fs), 2)
        self.assertIn("Undo this Apply in radarr…", fs[0])
        self.assertIn("Undo this Apply in sonarr…", fs[1])
        self.assertTrue(all(f"name=backup value='{BK}'" in f for f in fs))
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
