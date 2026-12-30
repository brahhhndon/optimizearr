"""Page gates (docs/write-gates.md): Relabel… on To fix "Release group stored wrong" rows (a dry run, a danger
confirm whose tick box the service and arrtool both check, a cap, journal first), TRaSH "I disagree on purpose" and
Un-acknowledge (staged config edits), the reused qBittorrent and indexer-priority gates in their new places, the
Dictionarry tab's Stage buttons, and Leaving Soon's read-only "Why is it in, or not?". Made-up names only."""
import glob, json, os, re, subprocess, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_decisions as D  # noqa: E402

PW = "correct horse battery"
HASH = "ab" * 20


def write_report(svc, kind, data):
    os.makedirs(svc.state_dir, exist_ok=True)
    with open(os.path.join(svc.state_dir, S.REPORTS[kind]), "w") as fh:
        json.dump(data, fh)


def group_audit(lib="radarr", stored="10bit-Silence", found="Silence"):
    return {"at": "2026-12-09T10:00:00", "instances": {lib: {"app": "radarr", "rows": [
        {"title": "CleanTree", "file": f"CleanTree (2020) 1080p x265-{found}.mkv", "stored": stored, "found": found,
         "list": "x265 qxr", "fix": "relabel-groups (group_relabel)", "why": f"stored as {stored}"}]}}}


# ------------------------------------------------------------------ arrtool relabel-files
class RelabelFilesArrtool(RV.Base):
    def setUp(self):
        super().setUp()
        for f in self.radarr.files:
            if f["id"] == 12:
                f.update(releaseGroup="10bit-Silence", relativePath="Hacksaw Ridge (2016) x265-Silence.mkv")
            if f["id"] == 13:
                f.update(releaseGroup="10bit-Silence", relativePath="Barbershop (2002) x265-Silence.mkv")

    def args(self, **kw):
        return dict({"library": "radarr", "stored": "10bit-Silence", "found": "Silence", "max": T.RELABEL_MAX,
                     "page": True, "apply": False, "understood": False}, **kw)

    def groups(self):
        return {f["id"]: f.get("releaseGroup") for f in self.radarr.files}

    def last(self, out):
        return json.loads(out.strip().splitlines()[-1])

    def test_dry_run_lists_every_file_and_writes_nothing(self):
        before = self.groups()
        rc, out = self.run_cmd(T.cmd_relabel_files, **self.args())
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertEqual([r["to"] for r in res["rows"]], ["Silence", "Silence"])
        self.assertEqual({r["from"] for r in res["rows"]}, {"10bit-Silence"})
        self.assertIsNone(res["journal"])
        self.assertEqual(self.groups(), before)
        self.assertEqual(glob.glob(os.path.join(self.model.state_dir, "journals", "labels-*")), [])

    def test_apply_needs_understood(self):
        before = self.groups()
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_relabel_files, **self.args(apply=True))
        self.assertIn("--understood", str(e.exception))
        self.assertEqual(self.groups(), before)

    def test_apply_relabels_journals_first_and_undoes(self):
        rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertEqual(self.groups()[12], "Silence")
        self.assertEqual(self.groups()[13], "Silence")
        self.assertEqual(self.groups()[11], "LEGACY264")          # not stored that way: untouched
        j = os.path.join(self.model.state_dir, "journals", res["journal"])
        with open(j) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows[:2]], ["attempt", "ok"])
        self.assertEqual(rows[0]["old"], {"releaseGroup": "10bit-Silence"})
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.groups()[12], "10bit-Silence")

    def test_a_file_gone_since_the_dry_run_is_counted_and_the_rest_go_on(self):
        orig = T.write_label

        def write(cli, app, journal, n, f, new, old, _it=None):
            if f["id"] == 12:                   # upgraded since the confirm page: the arr answers 404 for this id
                self.radarr.files = [x for x in self.radarr.files if x["id"] != 12]
            return orig(cli, app, journal, n, f, new, old)
        with mock.patch.object(T, "write_label", write):
            rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True))
        self.assertEqual(rc, 0, out)
        res = self.last(out)
        self.assertTrue(res["ok"])
        self.assertTrue(res["journal"])
        self.assertIn("1 relabeled; 1 no longer exist", "; ".join(res["summary"]))
        self.assertEqual(self.groups()[13], "Silence")

    def test_a_refusal_stops_and_still_names_the_journal(self):
        orig = self.radarr.put

        def put(p, b):
            if p == "/moviefile/13":
                raise RuntimeError("PUT /moviefile/13: HTTP 400 refused")
            return orig(p, b)
        self.radarr.put = put
        rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True))
        self.assertEqual(rc, 1, out)
        res = self.last(out)                    # the page still gets its JSON line, with the journal to undo from
        self.assertFalse(res["ok"])
        self.assertTrue(res["journal"].startswith("labels-"))
        self.assertIn("stopped: Radarr/Sonarr refused", "; ".join(res["summary"]))
        self.assertEqual(self.groups()[12], "Silence")
        self.assertEqual(self.groups()[13], "10bit-Silence")
        with open(os.path.join(self.model.state_dir, "journals", res["journal"])) as fh:
            phases = [json.loads(x)["phase"] for x in fh]
        self.assertEqual(phases, ["attempt", "ok", "attempt", "error"])

    def test_cap_counts_the_rest(self):
        # arrtool holds its own cap whatever --max asks (the page's cap is checked in the service): with the cap at 1
        # and two matching files, a huge --max still lists one and counts the other
        real = T.RELABEL_MAX
        T.RELABEL_MAX = 1
        try:
            rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(max=10 ** 6))
        finally:
            T.RELABEL_MAX = real
        self.assertEqual((len(self.last(out)["rows"]), self.last(out)["more"]), (1, 1))
        rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(max=1, apply=True, understood=True))
        res = self.last(out)
        self.assertEqual(len(res["rows"]), 1)
        self.assertEqual(res["more"], 1)
        self.assertEqual(sorted(self.groups()[i] for i in (12, 13)), ["10bit-Silence", "Silence"])

    def test_only_the_files_the_page_listed(self):
        """1.2.8 (confirms-4): one that matches since the page isn't changed, and one that no longer matches is counted"""
        rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True, files="12,99"))
        self.assertEqual(rc, 0, out)
        self.assertEqual((self.groups()[12], self.groups()[13]), ("Silence", "10bit-Silence"))
        self.assertIn("1 relabeled; 1 left out (changed or gone since the list)", "; ".join(self.last(out)["summary"]))
        for bad in ("", "x", "12,", "0", "12\n", ",".join(str(i) for i in range(1, T.RELABEL_MAX + 2))):
            with self.assertRaises(T.Abort, msg=bad):
                self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True, files=bad))
        self.assertEqual(self.groups()[13], "10bit-Silence")

    def test_refusals(self):
        before = self.groups()
        for kw in ({"library": "radarr-archive"}, {"library": "nope"}, {"found": "NotAGroupAnywhere"},
                   {"found": "-x"}, {"stored": "Silence"}, {"stored": "a\nb"}):
            with self.assertRaises(T.Abort, msg=kw):
                self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True, **kw))
        self.assertEqual(self.groups(), before)

    def test_a_file_changed_since_is_left_alone(self):
        orig = T.write_label

        def changed(cli, app, journal, n, f, new, old, _it=None):
            next(x for x in self.radarr.files if x["id"] == f["id"])["releaseGroup"] = "SomeoneElse"
            return orig(cli, app, journal, n, f, new, old)
        with mock.patch.object(T, "write_label", changed):
            rc, out = self.run_cmd(T.cmd_relabel_files, **self.args(apply=True, understood=True))
        self.assertEqual(self.last(out)["rows"], [])
        self.assertEqual({self.groups()[12], self.groups()[13]}, {"SomeoneElse"})


# ------------------------------------------------------------------ the page's Relabel… gate
class RelabelPage(D.HttpBase):
    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        write_report(self.svc, "group-audit", {"at": "2026-12-09T10:00:00", "instances": dict(
            group_audit()["instances"], **group_audit("radarr-archive")["instances"],
            **{"made-up-lib": group_audit()["instances"]["radarr"]})})
        self.ran = []
        self.out = {"ok": True, "rows": [{"id": 12, "title": "CleanTree (2020)", "file": "CleanTree x265-Silence.mkv",
                                          "from": "10bit-Silence", "to": "Silence"}], "more": 3,
                    "summary": ["radarr: 4 file(s)"], "journal": None}

        def run(args, timeout):
            self.ran.append(args)
            out = self.out if "--apply" not in args else dict(self.out, journal="labels-20261209-101010.jsonl")
            return subprocess.CompletedProcess(args, 0, "banner\n" + json.dumps(out) + "\n", "")
        self.svc.act_runner = run

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def login(self):
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.assertEqual(code, 303)
        return {"Cookie": h["Set-Cookie"].split(";")[0]}

    ROW = "group:radarr:10bit-Silence>Silence"

    def test_rows_come_from_the_report_and_skip_protected_and_unknown_libraries(self):
        self.start()
        self.assertEqual(self.svc.relabel_rows(), {self.ROW: ("radarr", "10bit-Silence", "Silence")})

    def test_off_without_a_password(self):
        self.start()
        code, _, h = self.req("POST", S.RELABEL_POST, self.html(), {"row": self.ROW})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_dry_run_then_confirmed_with_fixed_arguments(self):
        self.start()
        ck = self.login()
        code, body, _ = self.req("POST", S.RELABEL_POST, self.html(ck), {"row": self.ROW})
        body = body.decode()
        self.assertEqual(code, 200, body)
        want = ["relabel-files", "--library=radarr", "--stored=10bit-Silence", "--found=Silence", "--page",
                f"--max={S.RELABEL_MAX}"]
        self.assertEqual(self.ran[0][-6:], want)
        self.assertNotIn("--apply", self.ran[0])
        self.assertIn("dlg-warn", body)                            # 1.3.0 (X11-2): amber, the tick box stays
        self.assertIn("name=understood value=1 required", body)
        self.assertIn(S._e(S.one_file_words(S.RELABEL_UNDERSTOOD, 1)), body)
        self.assertIn("Fix the group of 1 file", body)             # 1.2.8: what it lists, never the 3 beyond the limit
        self.assertIn("3 more are not listed here: press again for them after this.", body)
        self.assertIn("name=files value='12'", body)
        self.assertIn("undo-labels", body)
        self.assertIn(f"name=row value='{S._e(self.ROW)}'", body)
        code, _, h = self.req("POST", S.RELABEL_POST, self.html(ck), {"row": self.ROW, "confirmed": "1",
                                                                      "understood": "1", "files": "12"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/fix?area=group&msg="), h["Location"])
        self.assertEqual(self.ran[1][-9:], want + ["--files=12", "--apply", "--understood"])
        self.assertIn("Undo this run… on Activity log → Undo", list(self.svc.flash.values())[-1])     # 1.3.0 (M7-2)

    def test_from_the_page_to_the_change(self):
        """1.2.8 (confirms-4, -9): the confirm's own fields, posted to the real command. A file that matches since stays"""
        self.start()
        ck = self.login()
        r = RelabelFilesArrtool("test_refusals")
        r.setUp()
        self.addCleanup(r.doCleanups)
        self.addCleanup(r.tearDown)
        late = next(f for f in r.radarr.files if f["id"] == 13)
        late["releaseGroup"] = "Silence"

        def run(args, timeout):
            o = T.cli_parser().parse_args(args[args.index("relabel-files"):])
            rc, out = r.run_cmd(T.cmd_relabel_files, **vars(o))
            return subprocess.CompletedProcess(args, rc, out, "")
        self.svc.act_runner = run
        page = self.req("POST", S.RELABEL_POST, self.html(ck), {"row": self.ROW})[1].decode()
        self.assertEqual(re.findall(r"name=files value='([^']*)'", page), ["12"])
        late["releaseGroup"] = "10bit-Silence"
        form = {"row": self.ROW, "confirmed": "1", "understood": "1", "files": "12"}
        self.assertIn("msg=", self.req("POST", S.RELABEL_POST, self.html(ck), form)[2]["Location"])
        self.assertEqual((r.groups()[12], r.groups()[13]), ("Silence", "10bit-Silence"))

    def test_a_press_without_the_pages_list_is_refused(self):
        self.start()
        ck = self.login()
        for files in ("", "x", "12,13", "12.", "12\n", ".".join("1" * 9 for _ in range(S.RELABEL_MAX + 1))):
            h = self.req("POST", S.RELABEL_POST, self.html(ck), {"row": self.ROW, "confirmed": "1", "understood": "1",
                                                                 "files": files})[2]
            self.assertIn("error=", h["Location"], files)
        self.assertEqual(self.ran, [])

    def test_confirmed_needs_the_tick_box(self):
        self.start()
        ck = self.login()
        code, _, h = self.req("POST", S.RELABEL_POST, self.html(ck), {"row": self.ROW, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_unknown_or_protected_rows_are_refused(self):
        self.start()
        ck = self.login()
        for row in ("group:radarr-archive:10bit-Silence>Silence", "group:made-up-lib:10bit-Silence>Silence",
                    "group:radarr:10bit-Silence>Other", "group:radarr:x>Silence --apply", ""):
            for extra in ({}, {"confirmed": "1", "understood": "1"}):
                code, _, h = self.req("POST", S.RELABEL_POST, self.html(ck), dict(extra, row=row))
                self.assertEqual(code, 303, row)
                self.assertIn("error=", h["Location"])
        self.assertEqual(self.ran, [])

    def test_cross_origin_refused(self):
        self.start()
        ck = self.login()
        self.assertEqual(self.req("POST", S.RELABEL_POST, dict(ck, Accept="text/html"), {"row": self.ROW})[0], 403)
        self.assertEqual(self.ran, [])

    def test_the_to_fix_row_carries_the_button(self):
        self.start()
        i = next(x for x in self.svc.fix_items() if x["id"] == self.ROW)
        self.assertEqual(i["gate"]["action"], S.RELABEL_POST)
        S.PAGE_AUTH_FN = lambda: True
        self.assertIn(f"action='{S.RELABEL_POST}'", S.fix_actions(i, back="/fix?area=group"))
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("disabled", S.fix_actions(i, back="/fix?area=group"))
        prot = [x for x in self.svc.fix_items() if x["id"].startswith("group:radarr-archive:")]
        self.assertTrue(prot and not prot[0].get("gate"))

    def test_never_a_job(self):
        for k in list(S.RUN_NOW) + list(S.JOB_ARGS):
            self.assertNotIn("relabel-files", str(k))
        self.assertNotIn("relabel-files", json.dumps(S.JOB_ARGS))


# ------------------------------------------------------------------ TRaSH: I disagree on purpose / Un-acknowledge
class TrashAck(D.HttpBase):
    def setUp(self):
        super().setUp()
        self.cfg["trash_watch"] = {"acknowledged": ["conflict:oldtree"]}

    def report(self):
        write_report(self.svc, "trash", {"at": "2026-12-09T10:00:00", "rows": [
            {"kind": "new_lq", "group": "CleanTree", "trash": ["lq"], "note": "TRaSH lists it as LQ"},
            {"kind": "conflict", "group": "OldTree", "trash": ["lq"], "ack": True}]})

    def test_ack_and_unack_stage_config_edits(self):
        self.start()
        self.report()
        self.svc.stage({"kind": "ack", "key": "new_lq:cleantree", "on": True})
        _, cfg = self.svc.materialize(self.svc.pending_edits())
        self.assertEqual(cfg["trash_watch"]["acknowledged"], ["conflict:oldtree", "new_lq:cleantree"])
        self.svc.stage({"kind": "ack", "key": "conflict:oldtree", "on": False})
        _, cfg = self.svc.materialize(self.svc.pending_edits())
        self.assertEqual(cfg["trash_watch"]["acknowledged"], ["new_lq:cleantree"])
        self.assertIn("TRaSH: stop listing new_lq:cleantree", " ".join(S.describe_edit(e)
                                                                       for e in self.svc.pending_edits()))

    def test_unknown_keys_refused(self):
        self.start()
        self.report()
        for e in ({"key": "new_lq:notlisted", "on": True}, {"key": "new_lq:cleantree", "on": False},
                  {"key": "conflict:oldtree", "on": True}, {"key": "", "on": True}):
            with self.assertRaises(ValueError, msg=e):
                self.svc.stage(dict(e, kind="ack"))
        self.assertEqual(self.svc.pending_edits(), [])

    def test_page_and_to_fix_buttons(self):
        self.start()
        self.report()
        h = S.render_guides(self.svc.report("trash"), None, sorted(self.svc.trash_ack_choices()[1]))
        self.assertIn(f"action='{S.TRASH_ACK_POST}'", h)
        self.assertIn("I disagree on purpose", h)
        self.assertIn("Acknowledged · 1", h)
        self.assertIn("Un-acknowledge", h)
        i = next(x for x in self.svc.fix_items() if x["area"] == "trash")
        self.assertEqual(i["stage"], {"action": S.TRASH_ACK_POST, "fields": {"key": "new_lq:cleantree", "on": "1"},
                                      "label": "I disagree on purpose"})

    def test_the_post_stages_and_goes_back_to_trash(self):
        self.start()
        self.report()
        code, _, h = self.req("POST", S.TRASH_ACK_POST, dict(self.origin, Accept="text/html"),
                              {"key": "new_lq:cleantree", "on": "1"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/trash?msg="), h["Location"])
        self.assertEqual(self.svc.pending_edits(), [{"kind": "ack", "key": "new_lq:cleantree", "on": True}])


# ------------------------------------------------------------------ reused gates in new places
class ReusedGates(D.HttpBase):
    def test_stored_twice_gets_the_qbit_remove_gate_only_when_on(self):
        self.start()
        write_report(self.svc, "storage", {"fs": {"not_linked": [
            {"instance": "radarr", "path": "/m/movies/CleanTree (2020)/CleanTree.mkv",
             "torrent": "/m/torrents/movies/CleanTree.2020.1080p-Grp/CleanTree.mkv", "gb": 4.0}]}})
        write_report(self.svc, "torrents", {"qbit_candidates": {"done_seeding": [
            {"hash": HASH, "name": "CleanTree.2020.1080p-Grp", "files_ok": True},
            {"hash": "cd" * 20, "name": "Unrelated", "files_ok": True}]}})
        row = next(x for x in self.svc.fix_items() if x["area"] == "storage")
        self.assertIsNone(row.get("link"))                      # no link to an empty torrents area
        self.assertIn("No Remove… button: qBittorrent's buttons are off", row["fix"])   # once, in What to do
        self.assertNotIn("No Remove…", row["detail"])
        self.assertFalse(row.get("acts"))
        self.svc.cfg["qbit"] = {"url": "http://127.0.0.1:9"}
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        row = next(x for x in self.svc.fix_items() if x["area"] == "storage")
        self.assertEqual([(a["do"], a["target"]) for a in row["acts"]],
                         [("qbit-remove-done", HASH), ("qbit-remove-done-files", HASH)])

    def test_stored_twice_never_matches_a_category_or_root_folder(self):
        # torrents named like the folders above the copy (a category, the download root, a season folder) are not
        # this row's torrent, whatever their name: only the copy's file or the folder right above it counts
        self.start()
        self.svc.cfg["qbit"] = {"url": "http://127.0.0.1:9"}
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        write_report(self.svc, "storage", {"fs": {"not_linked": [
            {"instance": "radarr", "path": "/m/movies/CleanTree (2020)/CleanTree.mkv",
             "torrent": "/data/torrents/movies/CleanTree.2020.1080p-Grp/CleanTree.mkv", "gb": 4.0},
            {"instance": "radarr", "path": "/m/movies/OldTree (2019)/OldTree.2019.mkv",
             "torrent": "/data/torrents/complete/OldTree.2019.mkv", "gb": 3.0}]}})
        write_report(self.svc, "torrents", {"qbit_candidates": {"done_seeding": [
            {"hash": "ab" * 20, "name": "movies", "files_ok": True},
            {"hash": "cd" * 20, "name": "torrents", "files_ok": True},
            {"hash": "ef" * 20, "name": "complete", "files_ok": True},
            {"hash": "12" * 20, "name": "data", "files_ok": True}]}})
        rows = [x for x in self.svc.fix_items() if x["area"] == "storage"]
        self.assertTrue(rows)
        self.assertFalse(any(r.get("acts") for r in rows))
        # a one-file torrent still matches by its file name
        write_report(self.svc, "torrents", {"qbit_candidates": {"done_seeding": [
            {"hash": HASH, "name": "OldTree.2019.mkv", "files_ok": False},
            {"hash": "ef" * 20, "name": "complete", "category": "complete", "files_ok": True}]}})
        acts = [a for r in self.svc.fix_items() if r["area"] == "storage" for a in r.get("acts") or []]
        self.assertEqual([(a["do"], a["target"]) for a in acts], [("qbit-remove-done", HASH)])

    def test_review_all_buttons_come_back_to_the_card(self):
        self.assertEqual(S.act_back("/fix/review?area=all&i=3"), "/fix/review?area=all&i=3")
        self.assertEqual(S.act_back("/fix/review?area=nope&i=3"), "/fix")

    def test_indexers_rows_with_a_suggestion_get_set_it_to_50(self):
        rep = {"grabs": 10, "days": 30, "at": "x", "indexers": [
            {"indexer": "MadeUpIdx", "grabs": 9, "priority": 25, "suggest": 40},
            {"indexer": "OtherIdx", "grabs": 9, "priority": 25, "suggest": 10}],
            "indexer_health": {"rows": [{"name": "MadeUpIdx", "id": 7}, {"name": "OtherIdx", "id": 8}]}}
        S.PAGE_AUTH_FN = lambda: True
        try:
            h = S.render_scorecard(rep)
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertEqual(h.count("Set priority to 50 (lowest)…</button>"), 1)         # the gate's one value, said
        self.assertIn("name='target' value='7'", h)
        self.assertIn("name='do' value='indexer-priority'", h)
        self.assertEqual(S.act_back("/scorecard"), "/scorecard")

    def test_dictionarry_tab_and_to_fix_stage(self):
        self.start()
        write_report(self.svc, "dict", {"at": "2026-12-09", "rows": [
            {"kind": "dict_banned_ranked", "group": "CleanTree", "note": "Dictionarry bans it", "ours": ["t2"]},
            {"kind": "dict_tier_lq", "group": "OldTree", "note": "Dictionarry tiers it"}]})
        code, body, _ = self.req("GET", "/dict")
        body = body.decode()
        self.assertEqual(code, 200)
        # 1.1.2: each row links to the Ladder's Move a release group, filled in (staged there only)
        self.assertIn("href='/ladder?group=CleanTree&amp;tier=lq#lmove'", body)
        self.assertIn("href='/ladder?group=OldTree&amp;tier=none#lmove'", body)
        # 1.3.0 (I6-5): one page for both guides, at both addresses, each row labeled with its guide
        self.assertIn("<a href='/trash' aria-current=page>TRaSH and Dictionarry</a>", body)
        self.assertNotIn("href='/dict'>", body)
        write_report(self.svc, "trash", {"at": "2026-12-09T10:00:00", "rows": [
            {"kind": "new_lq", "group": "CleanTree", "trash": ["lq"], "note": "TRaSH lists it as LQ"}]})
        for path, first in (("/trash", "TRaSH"), ("/dict", "Dictionarry")):
            code, body, _ = self.req("GET", path)
            body = body.decode()
            self.assertEqual(code, 200)
            self.assertEqual(re.search(r"Tree <span class='pill p-mut'>(\w+)</span>", body)[1], first)
            self.assertIn("OldTree <span class='pill p-mut'>Dictionarry</span>", body)
            self.assertIn("<span class='pill p-mut'>TRaSH</span>", body)
            self.assertEqual(body.count("aria-current=page>Ladder</a>"), 1)
        st = [x.get("stage") for x in self.svc.fix_items() if x["area"] == "dict"]
        self.assertEqual(st[0], {"action": "/changes/move", "fields": {"group": "CleanTree", "tier": "lq"},
                                 "label": "Stage: block this group"})


# ------------------------------------------------------------------ Leaving Soon: Why is it in, or not?
class LsWhy(D.HttpBase):
    def setUp(self):
        super().setUp()
        self.cfg["leaving_soon"] = {"enabled": False, "libraries": {"radarr": {"section": "Movies",
                                                                               "watched_more_than_days": 365}}}

    def start(self, token=None, **service):
        super().start(token, **service)
        self.ran = []

        def run(args):
            self.ran.append(args)
            return subprocess.CompletedProcess(args, 0, "banner\n\n## CleanTree (2020) in radarr: not picked: "
                                               "watched\n  STOP watched: 3 days ago\nLEAVING SOON TITLE: 1 title(s) "
                                               "match 'CleanTree'. Nothing was changed.\n", "")
        self.svc.explain_runner = run

    def test_argv_is_fixed_and_read_only(self):
        self.start()
        lines = self.svc.ls_why("-CleanTree --apply", "radarr")
        self.assertEqual(self.ran[0][-4:], ["leaving-soon", "--title=-CleanTree --apply", "--only", "radarr"])
        self.assertNotIn("--apply", self.ran[0][:-3])
        self.assertTrue(lines[0].startswith("## CleanTree"))

    def test_bad_input_refused(self):
        self.start()
        for t, lib in (("", "radarr"), ("x" * 121, "radarr"), ("a\nb", "radarr"), ("CleanTree", "sonarr"),
                       ("CleanTree", "../x")):
            with self.assertRaises(ValueError):
                self.svc.ls_why(t, lib)
        self.assertEqual(self.ran, [])

    def test_the_page_shows_the_form_and_the_answer(self):
        self.start()
        body = self.req("GET", "/leaving-soon")[1].decode()
        self.assertIn("Why is it in, or not?", body)
        self.assertEqual(self.ran, [])
        body = self.req("GET", "/leaving-soon?why=CleanTree&lib=radarr")[1].decode()
        self.assertIn("STOP watched: 3 days ago", body)
        assert_scripts_ok(self, body)
        body = self.req("GET", "/leaving-soon?why=%3Cb%3E&lib=nope")[1].decode()
        self.assertIn("library: one of the Leaving Soon libraries", body)
        self.assertNotIn("<b>'", body)

    def test_not_a_job(self):
        self.assertFalse([k for k in S.RUN_NOW if "leaving" in str(k)])


if __name__ == "__main__":
    unittest.main()
