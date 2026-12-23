"""1.1.3, third live review, Problems (PROB-1 to PROB-13, OPS-2): what the tool's own low score does to the upgrade
search's guards and to the rows that list a file, which "replaced with worse" titles really need the owner, and grab
loops said where a title is. For each row this takes off a count, a real case that still counts. Offline; made-up
titles only."""
import datetime, json, os, re, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
import test_low_score_real as L  # noqa: E402
import test_ux106_g as G  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY  # noqa: E402

LABEL = "LEGACYREPLACE"
GONE = "audio is hin; wanted English"
LONG = "Allow an upgrade…"


def at(days=0.0):
    return (datetime.datetime.now().astimezone() - datetime.timedelta(days=days)).isoformat(timespec="seconds")


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


def link(days, release, score, was=None, **kw):
    """one import of a chain"""
    ch = "new" if was is None else "up" if score > was else "same" if score == was else "down"
    return dict({"date": at(days), "release": release, "score": score, "old_score": was, "change": ch, "by": "arr",
                 "tier": "(no rank)", "old_tier": "(no rank)", "old": "" if was is None else "Old.Copy-AAA.mkv"}, **kw)


def title(*chain, flags=("score went down",), item=7, **kw):
    return dict({"title": "Made Up Harbor", "item": item, "key": item, "season": None, "flags": list(flags),
                 "imports": len(chain), "gap": 100, "managed": True, "chain": list(chain)}, **kw)


class Drift(unittest.TestCase):
    """PROB-1: the low score's own drop is no score drift; every other drop, and every other guard, still holds"""
    ADDED = "2026-11-14T10:00:00Z"
    REL = "Made.Up.Harbor.2016.1080p.BluRay.x265-QxR"

    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        cls.lib = "radarr"

    def hold(self, group, score, grabbed):
        f = {"id": 5, "relativePath": f"{self.REL}.mkv", "sceneName": self.REL, "customFormatScore": score,
             "customFormats": [], "dateAdded": self.ADDED, "size": 4 * 1024 ** 3, "releaseGroup": group,
             "quality": {"quality": {"resolution": 1080}}, "mediaInfo": {"videoCodec": "x265", "resolution": "1920x1080"}}
        rec = {"id": 1, "eventType": "downloadFolderImported", "movieId": 7, "date": self.ADDED, "sourceTitle": self.REL,
               "downloadId": "d1", "data": {"fileId": "5", "customFormatScore": str(grabbed)}}
        idx = T.provenance_index(T.provenance_update({}, [rec], "radarr", time.time()))
        ctx = {"sw": {}, "prov": idx, "compact_names": set(),
               "label_cost": lambda g, _r, _p: 1700 if T.tool_set_label(self.model, g["releaseGroup"]) else 0}
        return dict(T.hold_reasons({}, [f], [f], [f], {"cutoffFormatScore": 9000, "formatItems": []}, "p", ctx, "radarr", 7))

    def test_only_the_labels_own_drop_is_left_out(self):
        self.assertNotIn("drift", self.hold(LABEL, 100, 1800))           # held before the fix
        self.assertIn("drift", self.hold("QxR", 100, 1800))              # any other file: still held
        w = self.hold(LABEL, 100, 3800)                                  # fell by more than the label makes: still held
        self.assertIn("left out", w["drift"])
        self.assertIn("1,800", w["drift"])

    def test_the_cost_is_worked_out_from_the_library_and_is_0_for_every_other_file(self):
        cost = T.label_cost_reader(self.model, self.lib, "radarr")
        rel, pname = "Made.Up.Harbor.2016.1080p.BluRay.x264-CtrlHD", "HD"
        f = {"relativePath": f"{rel}.mkv", "size": 9 * 1024 ** 3, "releaseGroup": LABEL,
             "quality": {"quality": {"resolution": 1080}}}
        self.assertGreater(cost(f, rel, pname), 500)
        self.assertEqual(cost(dict(f, releaseGroup="CtrlHD"), rel, pname), 0)
        self.assertEqual(cost(dict(f, relativePath="Made Up Harbor.mkv"), None, pname), 0)     # no group known
        with mock.patch.object(type(self.model), "protected", lambda self, n: True):
            self.assertEqual(T.label_cost_reader(self.model, self.lib, "radarr")(f, rel, pname), 0)

    def test_docs(self):
        for doc in ("write-gates.md", "commands.md"):
            with open(os.path.join(os.path.dirname(HERE), "docs", doc), encoding="utf-8") as fh:
                self.assertIn("the drop the low score itself makes", re.sub(r"\s+", " ", fh.read()), doc)


@L.only_own_tests
class DryRunHolds(G.Command):
    """PROB-1: the dry run of the press says which files a guard would still hold"""
    NF = "radarr:12:not-first:Silence"

    def run_real(self):
        rc, out = self.run_cmd(T.cmd_relabel_real, file=[self.NF], max=T.REALLOW_MAX, page=True, apply=False,
                               understood=False, undo=None, only=None)
        self.assertEqual(rc, 0)
        return self.last(out)["rows"][0]

    def test_unknown_none_and_held(self):
        self.plan_apply()
        self.assertIsNone(self.run_real()["held"])                       # the history was never read: not known
        for holds, want in (([], []), ([["handpicked", "its file was picked by hand"]],) * 2):
            with mock.patch.object(T, "label_holds_reader", lambda *a, _h=holds: lambda f, it: _h):
                self.assertEqual(self.run_real()["held"], want)
        self.assertEqual(self.writes(), [])


class ConfirmNamesHeld(unittest.TestCase):
    ROW = {"library": "radarr", "file": 31, "item": 21, "title": "Made Up Night (2001)", "name": "Made.Up.Night.mkv",
           "from": "FLUX", "to": LABEL, "reason": "not-first", "problem": "first audio track is hin (hin/eng)"}

    def test_both_confirms(self):
        rows = [dict(self.ROW, held=[["handpicked", "its file was picked by hand (sweep.respect_handpicked)"]]),
                dict(self.ROW, file=32, title="Made Up Day (2002)", held=[]), dict(self.ROW, file=33, held=None)]
        h = S.label_held_html(rows)
        self.assertIn("would still hold 1 file", text(h))
        self.assertIn("Made Up Night (2001)", h)
        self.assertNotIn("Made Up Day", h)
        self.assertIn("Its file was picked by hand.", h)
        self.assertIn(LONG, h)
        self.assertIn("isn't known yet", h)
        self.assertEqual(S.label_held_html([dict(self.ROW), dict(self.ROW, held=[])]), "")
        blocked = S.label_held_html([dict(self.ROW, held=[["blocked", "x"]])])
        self.assertNotIn(LONG, blocked)                                  # no press lifts it: never advised
        p = {"ids": ["x"], "rows": rows, "refused": [], "left": 0, "more": 0, "needs_plan": [], "format": "f",
             "label": LABEL, "switch_on": True, "summary": []}
        self.assertIn("would still hold 1 file", text(S.render_realow_confirm(p)))
        self.assertIn("would still hold 1 file", text(S.render_replabel_confirm(p)))


class Marked(B1.Base):
    """PROB-2, 9, 10: the rows of files with the low score"""

    def build(self, on=True, group=LABEL, rep_at=None, holds=(), meta=None, seasons=(1,)):
        wj(self.state, "import-check.json", {"at": rep_at or at(), "instances": {
            "sonarr": {"app": "sonarr", "rows": [B1.lrow(600 + s, 60, "Made Up Show", GONE, group, season=s)
                                                 for s in seasons]},
            "radarr": {"app": "radarr", "rows": [B1.lrow(501, 50, "Made Up Film", GONE, group)]}}})
        wj(self.state, T.SWEEP_PREVIEW_FILE, {"at": at(), "rows": [dict(
            {"instance": n, "id": i, "season": sn, "guard": g, "why": w, "holds": [[g, w]], "files_fp": "fp1", "files_n": 1,
             "files_names": ["x.mkv"], "title": "x"}) for n, i, sn, g, w in holds]})
        if meta:
            wj(self.state, "sweep-meta.json", meta)
        svc = self.service(jobs={})
        with mock.patch.object(type(svc), "sweep_job_on", lambda self: on):
            return svc, {i["id"]: i for i in svc._fix_items_build()}
    HAND = "its file was picked by hand; the upgrade search never replaces it"
    MOV = "language:radarr:t:50:audio"
    TV = "language:sonarr:t:60:audio"

    def test_a_held_file_is_never_told_to_wait(self):
        _s, by = self.build(holds=[("radarr", 50, "", "handpicked", self.HAND)])
        r = by[self.MOV]
        self.assertFalse(r.get("info"))                                  # counts: nothing replaces it by itself
        self.assertNotIn("Nothing to do", r["fix"])
        self.assertIn("picked by hand", r["fix"])
        self.assertIn(LONG, r["fix"])
        self.assertEqual(r["acts"][0]["do"], "sweep-allow")
        self.assertTrue(by[self.TV].get("info"))                         # not held: waits, and isn't counted
        self.assertTrue(by[self.TV]["fix"].startswith("Nothing to do here"))

    def test_any_held_season_counts_and_an_until_row_holds_nothing(self):
        _s, by = self.build(seasons=(1, 2), holds=[("sonarr", 60, 2, "drift", "scored 1,800, now 0"),
                                                   ("radarr", 50, "", "until", "at its until score")])
        self.assertFalse(by[self.TV].get("info"))
        self.assertTrue(by[self.MOV].get("info"))

    def test_a_guard_no_press_lifts(self):
        _s, by = self.build(holds=[("radarr", 50, "", "blocked", "a block format")])
        self.assertFalse(by[self.MOV].get("info"))
        self.assertNotIn(LONG, by[self.MOV]["fix"])

    def test_the_press_marks_its_rows_at_once(self):
        d = os.path.join(self.state, "journals")
        os.makedirs(d, exist_ok=True)

        def journal(name, when, group):
            with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
                for ph in ("attempt", "ok"):
                    fh.write(json.dumps({"at": when, "instance": "radarr", "phase": ph, "path": "/moviefile/501",
                                         "body": {"releaseGroup": group}}) + "\n")
        rep = at(0.2)
        _s, by = self.build(group="FLUX", rep_at=rep)
        self.assertFalse(by[self.MOV].get("info"))
        journal("replace-real-20261222-100000.jsonl", at(0.1), LABEL)
        _s, by = self.build(group="FLUX", rep_at=rep)
        self.assertTrue(by[self.MOV].get("info"), by[self.MOV]["fix"])
        self.assertFalse(by[self.TV].get("info"))                        # not pressed: still to do
        journal("replace-real-undo-20261222-110000.jsonl", at(0.05), "FLUX")
        _s, by = self.build(group="FLUX", rep_at=rep)
        self.assertFalse(by[self.MOV].get("info"))                       # the Undo takes it off again
        os.remove(os.path.join(d, "replace-real-undo-20261222-110000.jsonl"))
        _s, by = self.build(group="FLUX", rep_at=at(0.01))               # the check has read it since: its own word
        self.assertFalse(by[self.MOV].get("info"))

    def test_the_press_runs_the_import_check_again(self):
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "19_ui_extras.py"), encoding="utf-8") as fh:
            self.assertIn('"realow": (("sub-audit", "import-check"), "")', fh.read())

    def test_scores_the_same_is_not_said_of_a_marked_file(self):
        self.assertIn("language_marked", T.FIX_CANT)
        self.assertNotIn("scores the same", T.FIX_CANT["language_marked"])


class Standing(unittest.TestCase):
    """PROB-3, 5, 7, 11: what is no problem, each beside the real one it must not hide"""
    A, B, C = "Made.Up.Harbor.1080p.x265-AAA", "Made.Up.Harbor.1080p.x265-BBB", "Made.Up.Harbor.1080p.x265-CCC"

    def test_a_low_import_score_waits_for_the_audit(self):
        it = title(link(0.2, self.A, 0, 1800, grab_score=2200))
        self.assertEqual(T.loop_standing(it), "waiting")
        for real in (dict(it, managed=False),                            # no audit scores it
                     title(link(9, self.A, 0, 1800, grab_score=2200)),   # waited long enough
                     title(link(0.2, self.A, 0, 1800, grab_score=900)),  # the release itself was worse
                     dict(it, now_score=0)):                             # the audit did score it low
            self.assertIsNone(T.loop_standing(real))

    def test_settled_and_a_real_loop(self):
        fl = ("imported 3 times in 30 days",)
        ch = (link(20, self.A, 1000, 900), link(15, self.B, 900, 1000), link(10, self.C, 2000, 900))
        self.assertEqual(T.loop_standing(title(*ch, flags=fl, now_score=2000)), "settled")
        self.assertIsNone(T.loop_standing(title(*ch, flags=fl, now_score=500)))              # worse than it had
        self.assertIsNone(T.loop_standing(title(*ch[:2], link(1, self.C, 2000, 900), flags=fl, now_score=2000)))
        back = ch[:2] + (link(10, self.A, 1000, 900),)                                       # A came back: a loop
        self.assertIsNone(T.loop_standing(title(*back, flags=fl, now_score=1000)))

    def test_the_same_release_again_and_a_real_loss_before_it(self):
        same = link(10, self.A, -500, 0, old=self.A + ".mkv", size=1000, old_size=1000)
        self.assertEqual(T.loop_standing(title(same, now_score=0)), "same")
        self.assertIsNone(T.loop_standing(title(dict(same, old_size=3000), now_score=-500)))     # another file
        self.assertIsNone(T.loop_standing(title(link(12, self.B, 1800), same, now_score=0)))    # a better copy lost

    def test_a_marked_file_is_no_loss_and_a_real_loss_is(self):
        it = title(link(10, self.A, 100, 1800), now_score=1850)
        self.assertEqual(T.loop_standing(dict(it, now_marked=True)), "marked")
        self.assertIsNone(T.loop_standing(dict(it, now_score=100)))
        # a marked title that is a loop is still one
        loop = title(link(9, self.A, 900, 1000), link(6, self.B, 1000, 900), link(4, self.A, 900, 1000),
                     flags=("imported 3 times in 30 days",), now_score=900, now_marked=True)
        self.assertIsNone(T.loop_standing(loop))

    def test_the_same_release_that_keeps_coming_back_says_why(self):
        it = title(link(12, self.A, 1850, 1350, grab_score=1850), link(5, self.A, 1850, 1350, grab_score=1850),
                   flags=("imported 3 times in 30 days",), now_score=1350, now_file=self.A + ".mp4",
                   now_own=[["Not an MP4", -500]])
        self.assertIsNone(T.loop_standing(it))                           # PROB-6: still counts
        w = S.loop_again_words(S.loop_chain_pick(it))
        self.assertIn(".mp4 file scores 500 less than its name", w)
        self.assertIn("your own format “Not an MP4” takes 500 off", w.replace("−", "-"))
        self.assertIn("Skip it in the upgrade search", w)
        self.assertEqual(S.loop_again_words(S.loop_chain_pick(dict(it, now_score=1850))), "")

    def test_the_audit_scores_a_marked_file_by_its_own_group(self):
        model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        name = "Made.Up.Harbor.2016.1080p.BluRay.x265-QxR"

        def judged(group):
            it = title(link(10, name, 100, 1800))
            T.flagged_now_scores(model, "radarr", "radarr", [it], {"at": at(), "instances": {"radarr": {
                "app": "radarr", "read_at": at(), "unsure": [], "files": [{
                    "item": 7, "title": "x", "name": name, "file": name + ".mkv", "group": group, "size": 4 * 1024 ** 3,
                    "res": 1080, "codec": "x265", "profile": "", "season": None}]}}})
            return it
        a, b = judged(LABEL), judged("QxR")
        self.assertTrue(a["now_marked"])
        self.assertNotIn("now_marked", b)
        self.assertEqual(a["now_score"], b["now_score"])

    def test_an_older_report_still_renders(self):
        old = title(link(10, self.A, 1000, 1800))
        for k in ("gap", "managed"):
            old.pop(k)
        self.assertIsNone(T.loop_standing(old))
        self.assertEqual(S.loop_kind(old["flags"], S.loop_chain_pick(old)), "down")


class LoopRows(B1.Base):
    """PROB-4, 8, 11 on To fix"""
    REL = "Made.Up.Harbor.1080p.x265-AAA"

    def rows(self, *items, rest=(), queue=None, on=True, holds=()):
        wj(self.state, "upgrades.json", {"at": at(), "days": 30, "instances": {"radarr": {"app": "radarr",
                                                                                      "flagged": list(items)}}})
        wj(self.state, S.REPORTS["queue"], {"at": at(), "grab_loops": queue or []})
        wj(self.state, T.SWEEP_PREVIEW_FILE, {"at": at(), "rows": [
            {"instance": "radarr", "id": 7, "season": "", "guard": g, "why": "picked by hand", "holds": [[g, "picked by hand"]],
             "files_fp": "f", "files_n": 1, "files_names": [], "title": "x"} for g in holds]})
        svc = self.service(jobs={})
        until = time.time() + 5 * 86400
        with mock.patch.object(type(svc), "loop_rested", lambda self: {k: until for k in rest}), \
                mock.patch.object(type(svc), "sweep_job_on", lambda self: on):
            return svc, [i for i in svc._fix_items_build() if i["area"] == "loops"]

    def keys(self, it):
        """the rest key of the title, as the page asks for it"""
        return ["radarr:7:"]

    def test_a_rest_hides_no_clear_loss(self):
        bad = title(link(5, self.REL, 1000, 2600), now_score=770)
        ok = title(link(5, self.REL, 1000, 2600), now_score=2590)
        svc, r = self.rows(bad, rest=self.keys(bad))
        self.assertFalse(r[0].get("filed"), r[0].get("filed"))
        h = text(S.render_fix(r, area="loops"))
        self.assertIn("Had a copy that scored 2,600, now 770", h)
        self.assertIn("Stop skipping", h)
        _s, r = self.rows(ok, rest=self.keys(ok))
        self.assertTrue(r[0].get("filed"))

    def test_a_grab_loop_is_said_first_and_a_search_isnt_the_button(self):
        bad = title(link(5, self.REL, 0, 1800), now_score=0)
        _s, r = self.rows(bad, queue=[{"instance": "radarr", "key": "7", "grabs": 23, "imported": 0, "hint": "Look first."}])
        h = text(S.render_fix(r, area="loops"))
        self.assertIn("23 grabs in the last 7 days, none imported", h)
        self.assertEqual([a["do"] for a in r[0]["acts"]], ["releases"])
        self.assertNotIn("rowpri", S.render_fix(r, area="loops").split("none imported")[1].split("</li>")[0])
        _s, r = self.rows(bad, queue=[{"instance": "radarr", "key": "8", "grabs": 23, "imported": 0}])
        self.assertNotIn("none imported", S.render_fix(r, area="loops"))                    # another title's

    def test_a_marked_file_is_filed_only_while_the_search_can_replace_it(self):
        it = title(link(5, self.REL, 100, 1800), now_score=1850, now_marked=True)
        self.assertTrue(self.rows(it)[1][0].get("filed"))
        held = self.rows(it, holds=("handpicked",))[1][0]
        self.assertFalse(held.get("filed"))
        h = text(S.render_fix([held], area="loops"))
        self.assertIn("won't replace it yet: picked by hand", h.replace("&#x27;", "'"))
        self.assertNotIn("at its normal pace", h)
        self.assertFalse(self.rows(it, on=False)[1][0].get("filed"))


class TitlePage(unittest.TestCase):
    """PROB-3 and PROB-8 on a title's page"""

    def res(self, live):
        def h(d, ev, score):
            return {"event": ev, "date": at(d), "score": score, "release": "Made.Up.Harbor.1080p.x265-AAA"}
        return {"app": "radarr", "instance": "radarr", "history": [h(1, "imported", 0), h(9, "imported", 1800)],
                "files": [{"id": 1, "score": live}]}

    def test_the_live_score_decides(self):
        with mock.patch.object(S, "IMPORT_EVENTS", ("imported",)), \
                mock.patch.object(S, "title_replaced", lambda res, hist, i: (hist[1], None)):
            up = S.title_event_words(self.res(2200))
            self.assertIn("(score 1,800 → 2,200)", up)
            self.assertNotIn("lower", up)
            self.assertIn("Replaced by a lower-scoring copy", S.title_event_words(self.res(0)))     # a real drop

    def test_a_grab_loop_leads_and_nothing_to_do_is_gone(self):
        g = S.grab_loop_of({"grab_loops": [{"instance": "sonarr", "key": "9:41,42", "grabs": 12, "imported": 0}]},
                           "sonarr", "sonarr", 9, 42)
        self.assertEqual(g["grabs"], 12)
        self.assertIsNone(S.grab_loop_of({"grab_loops": [{"instance": "sonarr", "key": "9:41", "grabs": 12,
                                                          "imported": 0}]}, "sonarr", "sonarr", 9, 42))
        self.assertIsNone(S.grab_loop_of({"grab_loops": [{"instance": "sonarr", "key": "9:42", "grabs": 12,
                                                          "imported": 1}]}, "sonarr", "sonarr", 9, 42))
        with mock.patch.object(S, "title_state_tail", lambda *a: "Nothing to do."), \
                mock.patch.object(S, "title_event_words", lambda r: ""):
            h = S.title_verdict_html({"app": "sonarr", "instance": "sonarr"}, {"grab_loop": g},
                                     {"key": "ok", "words": "x", "needs": False})
        self.assertIn("none imported", h)
        self.assertNotIn("Nothing to do.", h)


class Words(unittest.TestCase):
    """PROB-12, 13"""

    def test_the_funnel_splits_scored_lower(self):
        h = text(S.upgrade_funnel_html(150, 150, 49, {"open": 13, "filed": 137}, split={"worse": 13, "gone": 51, "fine": 37}))
        self.assertNotIn("really worse", h)
        self.assertIn("101 scored lower: 13 still worse or looping, 51 with no file any more, 37 better now or no real drop",
                      h)

    def test_a_reencode_suspect_says_what_is_true_of_it(self):
        x = {"item": 5, "season": 6, "score": 0, "size": 200_000_000}
        h = text(S.reencode_now("sonarr", x, {"sonarr:5:6": [["drift", "w"]]}))
        self.assertIn("scores 0", h)
        self.assertIn("0.2 GB", h)
        self.assertIn("Held by the upgrade search (the whole season)", h)
        self.assertNotIn("Held", S.reencode_now("sonarr", x, {}))
        self.assertIn("not in this report", S.reencode_now("sonarr", {"item": 5}, {}))      # an older report
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "09_changes.py"), encoding="utf-8") as fh:
            self.assertNotIn("keeps trying to upgrade it", fh.read())

    def test_the_report_carries_score_and_size(self):
        f = {"title": "Made Up Show", "item": 5, "season": 6, "group": "X", "codec": "x265", "size": 9,
             "name": "Made.Up.Show.S06E06.1080p.WEB.h264-X", "arr_score": 0}
        r = T.mismatch_report("sonarr", "sonarr", [], [f, dict(f, codec="x264")])
        self.assertEqual([(x["score"], x["size"]) for x in r["reencode"]], [(0, 9)])


if __name__ == "__main__":
    unittest.main()
