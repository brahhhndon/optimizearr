"""1.0.8 ship review, package G2: the code findings of the logic, writers and page reviews, each with a test that
failed before its fix.

Logic: S1 groups-report on a grab of a few MB (0.0 GB an hour, no log of 0); S2 a group row carries its members'
1.0.7 ids (no false "new to fix" after the upgrade), and a Hide under an old id still applies after the merge;
media_durations keeps the newest report per file; rank_moves_flat on a hand-edited file; fix_row_gb with a
thousands separator; Upgrades and To fix count the same flagged titles past ROW_CAP.
Writers: a one-library rank move whose library is gone, Read only, or now on another server; relabel-real on a
series with more than SUB_FILES_MAX files and a second press; Hide for good on a group row keeps its titles hidden;
relabel-real refusals (viewer, Report only, the 30-second double press), a PUT failing mid-batch, undo on a protected
library and on a file that is gone.
Page: N1 the Filed as fine heading order; N2 an unknown row id on a confirm page; N3 the width cookie's flags; N4 one
secret word list for the journal and the settings diff.
Offline; made-up titles and groups only. Run: python3 -m unittest discover -s tests -v"""
import datetime, glob, json, os, re, socket, sys, unittest
import urllib.error as urllib_error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402
import test_low_score_real as LR  # noqa: E402
import test_detect_apps as DA  # noqa: E402
import test_ux104_p18 as P18  # noqa: E402
from test_fixhub import wj  # noqa: E402

LIB = "radarr-disney"                      # a Managed Radarr in the test config
HIN = B1.HIN


def shipped():
    with open(S.IMAGE_TIERS, encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------------------------------------------------ logic
class S1TinyGrab(unittest.TestCase):
    NORMS = [{"tier": "t2", "res": 1080, "codec": "x264", "n": 5, "median": 4.0},
             {"tier": "t3", "res": 1080, "codec": "x264", "n": 5, "median": 2.0}]

    def test_a_few_mb_is_no_size(self):
        ev = T.grab_evidence("radarr", "radarr", "Some.Movie.2020.1080p.WEB-DL.x264-ZZTINY", 4_000_000, 60)
        self.assertIsNone(ev["gbh"])                                  # 0.0 GB/h is no size to compare
        # a hand-made 0.0 (an older snapshot) or a negative size never reaches a log
        for bad in (0.0, -1.0, True):
            e = dict(ev, gbh=bad)
            est = T.estimate_rank(shipped(), "ZZTINY", [e], {"radarr": self.NORMS})
            self.assertEqual(est["tier"], "t3")
        self.assertIsNone(T._nearest(0.0, [(4.0, "t2")]))
        self.assertIsNone(T._nearest(1.0, [(0.0, "t2")]))
        self.assertEqual(T._nearest(3.9, [(4.0, "t2"), (2.0, "t3")]), "t2")

    def test_x265_path_too(self):
        norms = {"radarr": [{"tier": "taoe", "res": 1080, "codec": "x265", "n": 5, "median": 3.0},
                            {"tier": "compact", "res": 1080, "codec": "x265", "n": 5, "median": 1.0}]}
        e = dict(T.grab_evidence("radarr", "radarr", "Film.2024.1080p.WEB-DL.x265-ZZTINY", 3e9, 60), gbh=0.0)
        self.assertEqual(T.estimate_rank(shipped(), "ZZTINY", [e], norms)["tier"], "mid")


class S1GroupsReport(RV.Base):
    def test_end_to_end_a_4_mb_grab_of_an_unranked_group(self):
        when = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        item = self.radarr.items[0]
        self.assertGreaterEqual(item.get("runtime") or 0, 60)
        self.radarr.history = [{"eventType": "grabbed", "date": when, "movieId": item["id"],
                                "sourceTitle": "Some.Movie.2020.1080p.WEB-DL.x264-ZZTINYGRP",
                                "data": {"size": "4000000"}}]
        self.sonarr.history = []
        os.makedirs(self.model.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.model.state_dir, "group-audit.json"),
                {"instances": {"radarr": {"rank_norms": S1TinyGrab.NORMS}}})
        rc, out = self.run_cmd(T.cmd_groups_report, days=30)           # raised math domain error before
        rep = RV.load(os.path.join(self.model.state_dir, "groups-report.json"))
        row = next(r for r in rep["groups"] if r["group"] == "ZZTINYGRP")
        self.assertEqual(row["estimate"]["tier"], "t3", out)
        self.assertIn("no size to compare", row["estimate"]["why"])


class S2GroupRows(B1.Base):
    def report(self, rows):
        wj(self.state, "import-check.json", {"at": "2026-12-15T10:00:00", "instances": {"radarr": {
            "app": "radarr", "rows": rows}}})

    def legacy(self):
        return [B1.lrow(501, 50, "Made Up Ride", HIN, "LEGACY265"), B1.lrow(502, 51, "Made Up Walk", HIN, "LEGACY264")]

    def test_a_group_of_rows_seen_under_their_1_0_7_ids_is_not_new(self):
        svc = self.service(jobs={})
        self.report(self.legacy())
        svc.fix_seen = {"ids": ["language:radarr:501", "language:radarr:502"], "at": "2026-12-01T00:00:00"}
        g = next(i for i in svc.fix_items() if i.get("members"))
        self.assertEqual(g["id"], "language:radarr:first-legacy:English")
        self.assertEqual(g["was"], ["language:radarr:501", "language:radarr:502"])
        self.assertFalse(g["new"])
        self.assertEqual(svc.fix_scan("import-check"), [])
        self.assertEqual(self.sent, [])

    def test_hides_under_old_ids_after_the_merge(self):
        svc = self.service(jobs={})
        self.report(self.legacy() + [B1.lrow(503, 52, "Made Up Swim", HIN, "LEGACY265")])
        svc.ignored.update({"language:radarr:501": "forever", "language:radarr:502": "forever"})
        lang = {i["id"]: i for i in svc.fix_items() if i["area"] == "language"}
        for k in (50, 51):
            self.assertTrue(lang[f"language:radarr:t:{k}:first"]["ignored"])
        self.assertTrue(lang["language:radarr:t:52:first"].get("gate"))
        self.assertFalse(any(i.get("members") for i in lang.values()))     # one left: no group of one
        self.assertEqual(svc.fix_counts().get("language"), 1)

    def test_a_loop_hidden_under_its_title_stays_hidden(self):
        svc = self.service(jobs={})
        wj(self.state, S.REPORTS["upgrades"], {"at": "2026-12-15T10:00:00", "days": 30, "instances": {"radarr": {
            "app": "radarr", "flagged": [{"title": "Made Up Loop", "item": 7, "flags": ["imported 4 times"],
                                          "chain": []}]}}})
        row = next(i for i in svc.fix_items() if i["area"] == "loops")
        self.assertEqual(row["id"], "loops:radarr:radarr:7")
        old = row["was"][0]
        svc.ignored[old] = "forever"
        row = next(i for i in svc.fix_items() if i["area"] == "loops")
        self.assertTrue(row["ignored"])
        self.assertNotIn(old, svc.ignored)


class HideGroup(B1.Base):
    """writers nice 3: Hide for good on a group row stores its titles too"""

    def report(self, rows):
        wj(self.state, "import-check.json", {"at": "2026-12-15T10:00:00", "instances": {"radarr": {
            "app": "radarr", "rows": rows}}})

    def test_group_hide_survives_the_group_breaking_up(self):
        svc = self.service(jobs={})
        three = [B1.lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265"), B1.lrow(1012, 12, "Made Up Walk", HIN, "LEGACY264"),
                 B1.lrow(1013, 13, "Made Up Hop", HIN, "LEGACY265")]
        self.report(three)
        gid = "language:radarr:first-legacy:English"
        svc.ignore_fix(gid, "forever")
        for m in ("language:radarr:t:11:first", "language:radarr:t:12:first", "language:radarr:t:13:first"):
            self.assertEqual(svc.ignored.get(m), "forever")
        g = next(i for i in svc.fix_items() if i["id"] == gid)
        self.assertTrue(g["ignored"])
        self.assertEqual(len(g["members"]), 3)                          # still one hidden group, not 3 rows
        self.assertNotIn("language", svc.fix_counts())
        # two titles were fixed: the group breaks up, the last title stays hidden
        self.report(three[2:])
        lang = [i for i in svc.fix_items() if i["area"] == "language"]
        self.assertEqual([(i["id"], i["ignored"]) for i in lang], [("language:radarr:t:13:first", True)])
        # a title that joins later is never hidden unseen
        self.report(three + [B1.lrow(1014, 14, "Made Up Skip", HIN, "LEGACY264")])
        lang = {i["id"]: i for i in svc.fix_items() if i["area"] == "language"}
        self.assertTrue(lang[gid]["ignored"])
        self.assertFalse(lang["language:radarr:t:14:first"]["ignored"])
        self.assertFalse(lang["language:radarr:t:14:first"].get("grouped"))
        # Show again on the group brings its titles back too
        svc.ignore_fix(gid, "0")
        self.assertFalse(any(k.startswith("language:radarr:") for k in svc.ignored))

    def test_bulk_hide_of_a_group_row(self):
        svc = self.service(jobs={})
        self.report([B1.lrow(1011, 11, "Made Up Ride", HIN, "LEGACY265"),
                     B1.lrow(1012, 12, "Made Up Walk", HIN, "LEGACY264")])
        self.assertEqual(svc.ignore_fix_bulk(["language:radarr:first-legacy:English"], "30"), 1)
        until = svc.ignored["language:radarr:first-legacy:English"]
        self.assertEqual(svc.ignored["language:radarr:t:11:first"], until)
        self.assertEqual(svc.ignored["language:radarr:t:12:first"], until)


class MediaDurations(unittest.TestCase):
    def test_the_newest_report_wins(self):
        st = os.path.join(I.tempfile.mkdtemp(), "state")
        m = type("M", (), {"state_dir": st, "c": {"state_dir": st}})()
        wj(st, "plex-check.json", {"at": "2026-12-01T10:00:00", "durations": {"/m/a.mkv": 900, "/m/b.mkv": 100}})
        wj(st, T.MS_CHECK_REPORT, {"servers": {"jf": {"at": "2026-12-10T10:00:00", "label": "Jellyfin",
                                                       "durations": {"/m/a.mkv": 2640}}}})
        with mock.patch.object(T, "state_path", lambda model, *p: os.path.join(st, *p)):
            got = T.media_durations(m)
        self.assertEqual(got["/m/a.mkv"][:2], (2640.0, "Jellyfin"))
        self.assertEqual(got["/m/b.mkv"][:2], (100.0, "Plex"))
        f = {"dateAdded": "2026-12-05T00:00:00Z", "mediaInfo": {"runTime": "0:15:00"}}
        self.assertIn("Jellyfin reads", T.measured_full_length(f, 45, None, got["/m/a.mkv"]))


class RankMovesFlat(unittest.TestCase):
    def test_a_hand_edited_file_never_crashes(self):
        for doc in ({"schema": 1, "moves": ["x"]}, {"schema": 2, "moves": {}, "libraries": ["x"]}, None, ["x"],
                    {"schema": 1, "moves": "x"}):
            self.assertEqual(T.rank_moves_flat(doc), {})
            self.assertEqual(S.moves_by_label(doc), {})
        with self.assertRaises(T.Abort):                                 # still refused for every write
            T.check_rank_moves({"schema": 1, "moves": ["x"]})


class FixRowGb(unittest.TestCase):
    def test_thousands_separator(self):
        self.assertEqual(S.fix_row_gb({"id": "a:b:c", "detail": "2 files, 1,234.5 GB · x"}), 1234.5)
        self.assertEqual(S.fix_row_gb({"id": "a:b:c", "detail": "3 files, 10.9 GB"}), 10.9)
        self.assertEqual(S.fix_row_gb({"id": "storage:r:dup:1", "detail": "12,000 GB and 2 GB"}), 2.0)
        self.assertIsNone(S.fix_row_gb({"id": "a:b:c", "detail": "no size"}))


class UpgradesPastTheCap(unittest.TestCase):
    def test_counts_agree_past_row_cap(self):
        n = S.ROW_CAP + 5
        rep = {"at": "2026-12-15T10:00:00", "days": 30, "instances": {"radarr": {"app": "radarr", "flagged": [
            {"title": f"Made Up {k}", "item": k + 1, "key": f"radarr:{k + 1}", "flags": ["imported 3 times"],
             "chain": []} for k in range(n)]}}}
        self.assertEqual(sum(S.upgrade_flag_counts(rep["instances"]).values()), n)
        self.assertEqual(len(S.upgrade_flagged(rep["instances"]["radarr"])), n)        # To fix's set
        h = S.render_upgrades(rep, q={})
        # 1.1.2 (F4-01): every title counted, a few listed, the rest one link away on To fix
        self.assertIn(f"<b>{n:,}</b> in the report", h)
        self.assertIn(f"All {n:,} on To fix →", h)
        self.assertNotIn(f"Made Up {n - 1}<", h)


# ---------------------------------------------------------------------------------------------------------- writers
class RankMovesInactive(unittest.TestCase):
    def doc(self, ic):
        d = T.new_rank_moves()
        T.set_rank_move(d, shipped(), "Edge2020", "qxr", library=LIB, where=T.library_where(ic))
        return d

    def test_the_fingerprint(self):
        ic = {"app": "radarr", "mode": "tiered", "url": "http://radarr-disney:7878"}
        w = T.library_where(ic)
        self.assertRegex(w, r"^[0-9a-f]{12}\Z")
        self.assertEqual(w, T.library_where(dict(ic, url="http://RADARR-disney:7878/")))
        self.assertNotEqual(w, T.library_where(dict(ic, url="http://other-box:7878")))
        self.assertNotIn("radarr-disney:7878", json.dumps(T.rank_moves_to_save(self.doc(ic))))   # never the address
        d = self.doc(ic)
        self.assertEqual(d["libraries"][LIB]["Edge2020"]["where"], w)
        self.assertEqual(T.check_rank_moves(json.loads(json.dumps(T.rank_moves_to_save(d))))["libraries"], d["libraries"])
        bad = json.loads(json.dumps(T.rank_moves_to_save(d)))
        bad["libraries"][LIB]["Edge2020"]["where"] = "../x"
        with self.assertRaises(T.Abort):
            T.check_rank_moves(bad)

    def test_rows_say_gone_read_only_or_another_server(self):
        ic = {"app": "radarr", "mode": "tiered", "url": "http://radarr-disney:7878"}
        d = self.doc(ic)
        row, = T.rank_moves_rows(shipped(), d, {LIB: ic})
        self.assertIsNone(row["inactive"])
        self.assertFalse(row["unused"])
        row, = T.rank_moves_rows(shipped(), d, {})
        self.assertEqual(row["inactive"][0], "gone")
        self.assertTrue(row["unused"])
        row, = T.rank_moves_rows(shipped(), d, {LIB: dict(ic, mode="protect")})
        self.assertEqual(row["inactive"], ["unmanaged", f"{LIB} is Read only, so its ranks are never planned"])
        row, = T.rank_moves_rows(shipped(), d, {LIB: dict(ic, url="http://other-box:7878")})
        self.assertEqual(row["inactive"][0], "moved")
        # a move from before the fingerprint follows the name, as it did
        old = T.new_rank_moves()
        T.set_rank_move(old, shipped(), "Edge2020", "qxr", library=LIB)
        self.assertNotIn("where", old["libraries"][LIB]["Edge2020"])
        row, = T.rank_moves_rows(shipped(), old, {LIB: dict(ic, url="http://other-box:7878")})
        self.assertIsNone(row["inactive"])

    def test_panel_has_no_refused_button_for_a_gone_library(self):
        ic = {"app": "radarr", "mode": "tiered", "url": "http://radarr-disney:7878"}
        rows = T.rank_moves_rows(shipped(), self.doc(ic), {})
        html = S.ranks_in_use_html("moves", [], moves={"rows": rows, "error": None, "file": True})
        self.assertIn("not active: there is no library named radarr-disney in the config", html)
        self.assertIn("Roll back…", html)
        self.assertNotIn("Stage: every library", html.split("not active")[0].rsplit("<tr>", 1)[-1] +
                         html.split("not active")[1].split("</tr>")[0])
        self.assertNotIn("/changes/move", html)
        rows = T.rank_moves_rows(shipped(), self.doc(ic), {LIB: dict(ic, url="http://other-box:7878")})
        html = S.ranks_in_use_html("moves", [], moves={"rows": rows, "error": None, "file": True})
        self.assertIn("now points to another server", html)
        # a Managed library: the way back works there (1.1.2: a link to the Ladder, which stages it)
        self.assertIn("tier=shipped", html)


class RankMovesNewLibrary(unittest.TestCase):
    def test_a_new_library_under_the_old_name_does_not_pick_the_moves_up(self):
        tmp = I.tempfile.mkdtemp()
        self.addCleanup(I.shutil.rmtree, tmp, True)
        cfg = RV.load(I.CONFIG)
        ic = cfg["instances"][LIB]
        d = T.new_rank_moves()
        T.set_rank_move(d, shipped(), "Edge2020", "qxr", library=LIB, where=T.library_where(ic))
        moves = os.path.join(tmp, "rank-moves.json")
        I.wjson(moves, T.rank_moves_to_save(d))
        low = lambda names: {n.lower() for n in names}

        def model(c):
            p = os.path.join(tmp, "instances.json")
            I.wjson(p, c)
            return T.Model(config_path=p, overlay_path=os.path.join(tmp, "o.json"), moves_path=moves)
        m = model(cfg)
        self.assertIn("edge2020", low(m.d_for(LIB)["x265_tiers"]["qxr"]["names"]))
        cfg["instances"][LIB] = dict(ic, url="http://another-box:7878")
        m = model(cfg)
        self.assertEqual(m.library_moves(LIB), {})
        self.assertNotIn("edge2020", low(m.d_for(LIB)["x265_tiers"]["qxr"]["names"]))
        self.assertIn("another server", m.library_skipped[LIB][0][2])     # verify fails closed for it


class RankMovesPage(CH.Base):
    def test_staging_records_the_fingerprint_and_a_gone_library_is_said(self):
        self.svc.stage({"kind": "move", "group": "Edge2020", "tier": "qxr", "instance": LIB})
        with open(self.svc.pending_files()["rank-moves.json"]) as fh:
            doc = json.load(fh)
        self.assertEqual(doc["libraries"][LIB]["Edge2020"]["where"],
                         T.library_where(self.svc.cfg["instances"][LIB]))
        I.wjson(self.svc.moves_path, doc)
        self.svc.cfg["instances"].pop(LIB)
        row, = self.svc.rank_moves_view()["rows"]
        self.assertEqual(row["inactive"][0], "gone")


class RelabelRealMore(unittest.TestCase):
    """writers should-fix 2: a series with more files than the check lists"""

    def items(self, **row):
        return LR.PageRows.items(self, LR.sub_rep(**row))

    def test_the_row_says_how_many_more(self):
        by, rows, _ = self.items(files_more=12)
        self.assertEqual(rows["dubbed:radarr:5"]["more"], 12)
        self.assertIn("12 more files in this series will show after the next subtitle check", by["dubbed:radarr:5"]["fix"])
        by, _, _ = self.items()
        self.assertNotIn("more files in this series", by["dubbed:radarr:5"]["fix"])

    def test_the_confirm_page_says_it_too(self):
        h = S.render_realow_confirm(LR.Confirm("test_plan_first").p(series_more=3))
        self.assertIn("3 more files in this series will show after the next subtitle check", h)

    def test_a_second_press_is_refused_in_words(self):
        rep = LR.sub_rep(files_more=4)
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}
        out = {"ok": True, "rows": [], "more": 0, "needs_plan": [], "refused": [
            dict(LR.Confirm.ROW, from_=None, code="already", why="it already has the low score")]}
        with mock.patch.object(S.Service, "report", lambda self, k: rep if k == "subs" else {}), \
                mock.patch.object(S.Service, "auth_on", lambda self: True), \
                mock.patch.object(S.Service, "_undo_exec", lambda self, argv, t: out), \
                self.assertRaises(ValueError) as cm:
            svc.realow_preview(["dubbed:radarr:5"])
        msg = str(cm.exception)
        self.assertIn("already has the low score from an earlier press", msg)
        self.assertIn("4 more files in this series will show after the next subtitle check", msg)
        self.assertNotIn("release group changed", msg)

    def test_the_next_check_lists_the_files_still_to_do_first(self):
        files = [{"id": i, "releaseGroup": T.REPLABEL_LABEL if hasattr(T, "REPLABEL_LABEL") else "LEGACYREPLACE"}
                 for i in range(1, 4)] + [{"id": i, "releaseGroup": "MadeUpGrp"} for i in range(4, 6)]
        with mock.patch.object(T, "SUB_FILES_MAX", 2):
            ents, more = T.sub_file_entries(files, done_label="LEGACYREPLACE")
        self.assertEqual(([e["file_id"] for e in ents], more), ([4, 5], 3))


@LR.only_own_tests
class RelabelRealCommand(LR.Command):
    def test_a_second_press_says_already(self):
        self.plan_apply()
        self.on()
        rc, res = self.run_real(apply=True, understood=True)
        self.assertEqual(res["rows"][0]["result"], "set")
        rc, res = self.run_real()                                       # the same list, pressed again
        self.assertEqual(res["rows"], [])
        self.assertEqual(res["refused"][0]["code"], "already")
        self.assertIn("already has the low score", res["refused"][0]["why"])

    def test_a_put_failing_mid_batch(self):
        self.plan_apply()
        self.on()
        real_put, calls = self.radarr.put, []

        def put(path, body):
            calls.append(path)
            if len(calls) == 2:
                raise RuntimeError("HTTP 500 made-up failure")
            return real_put(path, body)
        with mock.patch.object(self.radarr, "put", put):
            rc, res = self.run_real(apply=True, understood=True, file=[self.DUB, self.SUB])
        self.assertEqual(rc, 1)
        self.assertFalse(res["ok"])
        self.assertEqual(sorted(r.get("result") for r in res["rows"]), ["error", "set"])
        self.assertIn("stopped: Radarr/Sonarr refused a change", " ".join(res["summary"]))
        phases = [(r["file"], r["phase"]) for r in self.journal_rows(res["journal"])]
        first = calls[0].rsplit("/", 1)[1]
        second = calls[1].rsplit("/", 1)[1]
        self.assertEqual(phases, [(int(first), "attempt"), (int(first), "ok"), (int(second), "attempt"),
                                  (int(second), "error")])
        self.assertEqual(self.file(int(first))["releaseGroup"], LR.LABEL)  # not rolled back

    def test_undo_on_a_protected_library_and_a_gone_file(self):
        self.plan_apply()
        self.on()
        rc, res = self.run_real(apply=True, understood=True, file=[self.DUB, self.SUB])
        j = os.path.join(self.model.state_dir, "journals", res["journal"])
        self.radarr.files = [f for f in self.radarr.files if f["id"] != 14]      # replaced since: gone
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(undo=j, apply=True, understood=True))
        u = self.last(out)
        self.assertIn("1 no longer exist", " ".join(u["summary"]))
        self.assertEqual(self.file(12)["releaseGroup"], "Silence")
        # again, on a library made Read only since: nothing sent
        rc, res = self.run_real(apply=True, understood=True, file=["radarr:12:dubbed:Silence"])
        j = os.path.join(self.model.state_dir, "journals", res["journal"])
        self.model.c["instances"]["radarr"]["mode"] = "protect"
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_relabel_real, **self.args(undo=j, apply=True, understood=True))
        u = self.last(out)
        self.assertIn("left as they are (the library is Read only now)", " ".join(u["summary"]))
        self.assertEqual(len(self.radarr.writes), n)
        self.assertEqual(self.file(12)["releaseGroup"], LR.LABEL)


@LR.only_own_tests
class RelabelRealHttp(LR.Http):
    def test_viewer_and_report_only_are_refused(self):
        ck = self.login()
        with mock.patch.object(S.Handler, "_role", lambda self: "viewer"):
            code, _, _ = self.press(ck)
        self.assertEqual(code, 403)
        with mock.patch.object(S.Service, "report_only_on", lambda self: True):
            code, body, _ = self.press(ck)
        self.assertEqual(code, 409)
        self.assertEqual(self.ran, [])

    def test_a_double_press_within_30_seconds(self):
        self.login()
        self.svc.cfg = dict(self.svc.cfg, sub_audit={"low_score_real_groups": True})
        f = {"understood": "1"}
        self.svc.realow_apply([self.ROW], f, shown=[self.SPEC])
        with self.assertRaises(BlockingIOError):
            self.svc.realow_apply([self.ROW], f, shown=[self.SPEC])
        self.assertEqual(sum(1 for a in self.ran if "--apply" in a), 1)


# ------------------------------------------------------------------------------------------------------------- page
class PageFindings(unittest.TestCase):
    def test_n1_filed_heading_is_an_h3_with_the_reasons_in_the_body(self):
        rows = [{"id": f"language:radarr:t:{k}:audio", "area": "language", "library": "radarr",
                 "what": f"Made Up Sword {k}", "filed": "A shared reason.", "info": True, "ignored": False}
                for k in range(3)]
        h = S.filed_fold(rows, None, "language")
        self.assertNotIn("<h4", h)
        self.assertIn("<h3 class=fwhy>3 titles, one reason</h3><p class=fwhyr>A shared reason.</p>", h)

    def test_n2_an_unknown_row_names_no_library_from_the_request(self):
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"radarr": {"app": "radarr", "mode": "tiered"}}}
        with mock.patch.object(S.Service, "report", lambda self, k: {}), \
                mock.patch.object(S.Service, "fix_items", lambda self: []):
            got = svc.realow_left_why(["dubbed:<b>evil</b>:1"])
            self.assertEqual(got, [("", S.ROW_GONE_WORDS)])
            self.assertEqual(svc.replabel_left_why(["language:<b>evil</b>:t:1:first"]), [("", S.ROW_GONE_WORDS)])
        h = S.replabel_left_html({"left": 1, "left_why": got})
        self.assertNotIn("evil", h)
        self.assertIn("this row is no longer on the page", h)

    def test_n3_the_width_cookie_is_http_only(self):
        for want in ("full", "normal"):
            c = S.width_cookie(want, https=True)
            self.assertIn("; HttpOnly", c)
            self.assertIn("SameSite=", c)
            self.assertIn("; Secure", c)

    def test_n4_one_secret_word_list(self):
        self.assertIs(S.JOURNAL_SECRET_KEY_RX, T._SETTINGS_SECRET_RX)
        for w in T.SECRET_FIELD_WORDS:
            self.assertTrue(T._SETTINGS_SECRET_RX.search(w), w)
        for k in ("webhookUrl", "username", "sessionId", "privateKey", "apiGuid", "recipientEmail"):
            self.assertEqual(S.journal_change_words({k: "new"}, {k: "old"}), "", k)
        self.assertEqual(S.journal_change_words({"monitored": True}, {"monitored": False}), "monitored: off → on")
        # a yes/no switch named for hashes is no secret, here as in the settings diff
        self.assertIn("→ on", S.journal_change_words({"rejectBlocklistedTorrentHashes": True},
                                                     {"rejectBlocklistedTorrentHashes": False}))


# ------------------------------------------------------------------------------------------------ robustness review
@LR.only_own_tests
class R1BadBytesInHistory(LR.G.Page):
    def test_trends_and_search_survive_a_half_written_title(self):
        ck = self.login()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        at = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
        with open(os.path.join(self.svc.state_dir, "sweep-history.jsonl"), "wb") as fh:
            fh.write(json.dumps({"at": at, "instance": "radarr", "title": "Made Up", "result": "grabbed"}).encode()
                     + b'\n{"title": "Am\xc3')
        rows = T.load_sweep_history(os.path.join(self.svc.state_dir, "sweep-history.jsonl"))
        self.assertEqual([r["title"] for r in rows], ["Made Up"])
        for url in ("/trends", "/search"):
            code, body, _ = self.req("GET", url, self.html(ck))
            self.assertEqual(code, 200, url)
            self.assertNotIn(b"This page failed", body)

    def test_queue_journal_with_bad_bytes(self):
        st = os.path.join(I.tempfile.mkdtemp(), "state")
        jd = os.path.join(st, "journals")
        os.makedirs(jd)
        at = T.now().isoformat()
        with open(os.path.join(jd, "queue-clean-20261216-101010.jsonl"), "wb") as fh:
            fh.write(json.dumps({"method": "DELETE", "at": at, "phase": "ok",
                                 "old": {"downloadId": "ABC", "category": "tv"}}).encode() + b"\n\xff\xfe[1]\n")
        m = type("M", (), {"state_dir": st, "c": {"state_dir": st}})()
        with mock.patch.object(T, "state_path", lambda model, *p: os.path.join(st, *p)):
            self.assertEqual(T.queue_removals(m, 30), {"abc": "tv"})


class R2to4Anchors(unittest.TestCase):
    def test_search_links_a_library_fold_only_when_upgrades_has_it(self):
        sw = {"days": 30, "upgrade_libs": ["radarr"], "libraries": {
            "radarr": {"searches": 3, "grabbed": 1, "remaining": None},
            "sonarr-kids": {"searches": 2, "grabbed": 0, "remaining": None}}}
        h = S.render_sweep_activity(sw)
        self.assertIn(S.upgrade_lib_anchor("radarr"), h)
        self.assertNotIn(S.upgrade_lib_anchor("sonarr-kids"), h)
        self.assertIn("<td>sonarr-kids</td>", h)

    def test_search_has_its_lanes_place_before_the_first_report(self):
        h = S.render_search(None, {}, {})
        self.assertIn("<section id=lanes>", h)

    def test_schedule_links_a_run_only_when_the_log_shows_it(self):
        last = "2026-12-16T03:00:05"
        a = S.run_anchor(last)
        j = {"last": last, "rc": 0}
        self.assertIn(f"#{a}", S.schedule_run_line("verify", j, True, shown={a}))
        h = S.schedule_run_line("verify", j, True, shown=set())
        self.assertNotIn("#run-", h)
        self.assertIn("/system/logs?job=verify", h)
        self.assertIn(f"#{a}", S.schedule_run_line("verify", j, True))          # no list: as before


class R5ProfilesUnits(unittest.TestCase):
    def test_both_pages_say_what_they_count(self):
        lead = S.profiles_lead([P18.scored_lib()])
        self.assertIn("2 settings in 1 library will change on the next Apply", lead)
        self.assertNotIn("Changes counts", lead)          # review 4 (A1): each page names its own unit instead
        self.assertIn("counts each profile once, however many of its settings", S.PLAN_PROFILES_UNIT)
        self.assertIn("Profiles lists each setting", S.PLAN_PROFILES_UNIT)


class R6DetectBounded(unittest.TestCase):
    def test_an_unreachable_host_is_asked_once(self):
        calls = []

        def get(url):
            calls.append(url)
            raise urllib_error.URLError(socket.timeout("timed out"))
        rows = T.detect_apps(DA.model(), folders=["sabnzbd", "bazarr", "bazarr-two"], get=get, candidates=[])
        self.assertEqual({r["block"] for r in rows}, {"sab", "bazarr"})           # the folders, no address
        self.assertTrue(all(r["address"] is None for r in rows))
        # one timeout per host (a few in flight at once), not one per port and path
        self.assertLessEqual(len(calls), 8, calls)
        self.assertTrue(T.detect_host_unreachable(urllib_error.URLError(socket.timeout("timed out"))))
        self.assertFalse(T.detect_host_unreachable(OSError("connection refused")))

    def test_a_library_that_does_not_answer_is_asked_once_and_side_by_side(self):
        asked = []

        def read(n, path):
            asked.append((n, path))
            raise RuntimeError("radarr: timed out")
        m = DA.model(instances={"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}})
        self.assertEqual(T.detect_arr_candidates(m, read=read), [])
        self.assertEqual(sorted(asked), [("radarr", "/notification"), ("sonarr", "/notification")])
        self.assertLessEqual(T.DETECT_TIMEOUT, 2)


if __name__ == "__main__":
    unittest.main()
