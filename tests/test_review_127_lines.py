"""1.2.7: lines of the release that no test held: each of them could go, or be turned around, and every test passed.
Offline; made-up names only. Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_app_down as A  # noqa: E402
import test_disk_steady as D  # noqa: E402
import test_ls_notices as N  # noqa: E402
import test_own_score as OS  # noqa: E402
import test_push_retry as P  # noqa: E402
import test_title_truth as TT  # noqa: E402
from test_ux104_p11 import movie  # noqa: E402

DAY = datetime.timedelta(days=1)


class WhichFailures(A.Night):
    """what counts as "app not answering", and what still has an alert of its own"""
    DOWN = "Radarr or Sonarr isn't answering"

    def test_a_writers_first_failure_is_said(self):
        """a run of Leaving Soon that failed and has no second look: nothing else would tell"""
        svc = self.start({"leaving-soon": {"at": "04:00", "enabled": True}, "verify": {"enabled": False}, "fleet": {"enabled": False}})
        self.stop(0, 9)
        svc.run_job("leaving-soon")
        self.assertEqual(len(self.pushes), 1, self.pushes)
        self.assertIn("Leaving Soon", self.pushes[0][0])
        self.assertNotIn(A.KEY, svc.problems)

    def test_a_check_whose_own_problem_is_open_opens_no_second_one(self):
        svc = self.start(self.night())
        self.other = {"verify": (1, ["  FAIL  sonarr: X", "VERIFY FAILED - the sweep is locked. Why: sonarr: X"])}
        svc.run_job("verify")
        self.assertEqual(list(svc.problems), ["verify failed"])
        n, self.other = len(self.pushes), {}
        self.stop(0, 9)
        svc.run_job("verify")
        svc.run_job("verify")
        self.assertEqual((list(svc.problems), len(self.pushes)), (["verify failed"], n))

    def test_a_library_nothing_reads_any_more_leaves_the_problem(self):
        svc = self.start({"fleet": {"every_hours": 6}, "verify": {"at": "03:30"}})
        self.stop(0, 60)
        self.until(4)
        self.assertEqual(svc.problems[A.KEY]["libs"], ["radarr", "sonarr"])
        with mock.patch.object(svc, "_lib_watched", lambda n: n == "sonarr"):
            svc._settle_problems()
        self.assertEqual(svc.problems[A.KEY]["libs"], ["sonarr"])
        self.assertNotIn("radarr", svc.problems[A.KEY]["msg"])

    def test_a_run_for_one_library_says_nothing_of_the_others(self):
        """after an Apply the audit reads only what changed: sonarr wasn't asked"""
        svc = self.start({"fleet": {"every_hours": 6}, "verify": {"at": "03:30"}, "audit": {"at": "23:00"}})
        self.stop(0, 60, "sonarr")
        self.until(4)
        self.assertEqual(svc.problems[A.KEY]["libs"], ["sonarr"])
        self.other = {"audit": (0, ["done"])}
        svc.run_scope = {"audit": ["radarr"]}
        svc.run_job("audit")
        self.assertEqual(svc.problems[A.KEY]["libs"], ["sonarr"])


class AfterApply(A.Night):
    """the config check that follows an Apply"""

    def test_one_that_passes_ends_the_problem(self):
        svc = self.start({"verify": {"at": "03:30"}})
        self.stop(0, 1)
        svc.run_job("verify")
        svc.run_job("verify")
        self.assertIn(A.KEY, svc.problems)
        self.clock.t += 2 * datetime.timedelta(hours=1)
        svc._record_verify(self.clock(), 0, ["VERIFY PASSED - sweep unlocked"])
        self.assertEqual(svc.problems, {})
        self.assertEqual([t.startswith("fixed") for t, _m in self.pushes], [False, True])

    def test_it_records_who_was_away(self):
        svc = self.start({"verify": {"at": "03:30"}})
        self.stop(0, 1, "radarr")
        svc._record_verify(self.clock(), *self.answer("verify"))
        self.assertEqual(svc.jobs["verify"]["lib_down"]["libs"], ["radarr"])
        svc._record_verify(self.clock(), 1, ["  FAIL  sonarr: X", "VERIFY FAILED - the sweep is locked. Why: sonarr: X"])
        self.assertNotIn("lib_down", svc.jobs["verify"])                   # it answered: another fault


class SearchRows(TT.Quiet):
    """the parts of the one answer that Why not, the plan and a title's page share"""

    def row(self, lane, **kw):
        return dict({"instance": "sonarr", "id": 1, "season": 1, "lane": lane, "reason": "x"}, **kw)

    def test_a_hold_of_a_kind_that_is_off_holds_nothing_else(self):
        eps = [{"id": i, "last": ""} for i in (1, 2)]
        for lanes, want in (({}, True), ({"cutoff": 0}, False)):
            rows = [self.row("cutoff", guard="handpicked"), self.row("missing", missing=list(eps))]
            list(T._plan_rows(rows, lanes))
            self.assertEqual(bool(rows[1].get("by_episode")), want, lanes)

    def test_only_the_unread_history_is_no_hold(self):
        r = self.row("x264", guard="unread", guard_why="u", holds=[["unread", "u"], ["handpicked", "h"]])
        T._not_unread(r)
        self.assertEqual((r["guard"], r["guard_why"], r["holds"]), ("handpicked", "h", [["handpicked", "h"]]))
        r = self.row("x264", guard="unread", guard_why="u", holds=[["unread", "u"]])
        T._not_unread(r)
        self.assertNotIn("guard", r)

    def test_the_later_of_two_rests(self):
        r = self.row("missing", by_episode=True)
        for a, b in ((100, 900), (900, 100)):
            self.assertEqual(T._row_rest(r, {T.target_key(r): {"streak": 3, "next": a}, T.season_key(r): {"next": b}}, 10), (3, 900))

    def test_what_isnt_a_reason_to_leave_it_out(self):
        keep = "season 2: not monitored in Sonarr"
        res = {"profile": "HD", "targets": [], "notes": [keep, "would be in the hdr lane, which is off (sweep.lanes.hdr is 0)",
                                                         "3 monitored episode(s) not aired yet (or with no air date), so not searched",
                                                         "the hdr lane won't search it: x"]}
        self.assertEqual(T.title_looks(res)["left"], [keep])

    def test_its_turn_comes_later(self):
        """these wait and are searched then, so the page still promises the search"""
        meta, now = {}, OS.NOW
        r = self.row("missing", season="")
        said = [T.plan_skip(r, meta, {}, {("sonarr", 1, "")}, set(), {}, now), T.retries_spent_words({}),
                "resting until Jan 5 (2 empty searches)", "searched in the last 30 days"]
        self.assertTrue(said[0].startswith("grabbed in the last"), said)
        for skip in said:
            res = {"app": "radarr", "search": {"rows": [{"lane": "missing", "season": "", "skip": skip}], "left": []}}
            self.assertEqual(len(S.search_look(res)["live"]), 1, skip)
        res["search"]["rows"][0]["skip"] = "held: hand-picked"
        self.assertEqual(S.search_look(res)["live"], [])

    def test_the_last_plans_guard_gives_way_to_a_search_that_is_live_now(self):
        res = movie(files=[{"score": 1300, "codec": "x264"}])
        held = {"held": [{"guard": "handpicked"}]}
        self.assertIn("holds it: hand-picked", TT.words(res, held))
        res["search"] = {"rows": [{"lane": "x264", "season": "", "skip": ""}], "left": []}
        w = TT.words(res, held)
        self.assertIn("still looks", w)
        self.assertNotIn("holds it", w)


class CantBeRead(TT.SameAnswer):
    def test_why_not_says_its_error_and_the_page_opens(self):
        with mock.patch.object(T, "why_not", side_effect=RuntimeError("boom")), OS.RV_quiet():
            with self.assertRaises(RuntimeError):                          # Why not was pressed: its own error
                T.title_info(self.model, "radarr", self.radarr, "radarr", 1, why=True)
            with mock.patch.object(sys, "stderr"):
                r = T.title_info(self.model, "radarr", self.radarr, "radarr", 1)
        self.assertEqual(r["search"], {"error": True})
        self.no_promise(TT.words(r))


class Notices(N.F.Base):
    entry = N.Run.entry
    stopped, dying = N.F.Sync.stopped, N.F.Sync.dying

    def test_any_stop_hands_over_what_was_finished(self):
        """the titles of the first library are in the collection, whatever ended the run at the second"""
        real = T.ls_find_collection

        def find(pc, sec, title):
            if sec["title"] == "TV Shows":
                raise T.Abort("two collections have that name")
            return real(pc, sec, title)
        with mock.patch.object(T, "ls_find_collection", find), mock.patch.object(T, "ls_hand_over", wraps=T.ls_hand_over) as hand:
            rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, hand.call_count), (2, 1), out)
        self.assertEqual(len(N.said(out, "NEW")), 1, out)
        self.assertEqual(N.said(self.run_ls(apply=True, only=["radarr"])[1], "NEW"), [])       # said once

    def test_a_title_taken_over_that_stays_is_said(self):
        """added by a run that was stopped, no longer a match, and Plex refuses to take it out: it is in, so it is said"""
        self.stopped("POST")
        (rk,) = self.plex.members("Leaving Soon", "1")
        self.plex.items[rk]["lastViewedAt"] = N.NOW - N.DAY
        st = self.state()
        for e in list(st["instances"].get("radarr", {}).get("entries", {})):
            st["instances"]["radarr"]["entries"].pop(e)                    # its save was lost: only the journal knows
        N.I.wjson(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE), st)
        with mock.patch.object(T, "_ls_remove", lambda *a, **k: False):
            out = self.run_ls(apply=True, only=["radarr"])[1]
        title = {"11": "Alpha", "12": "Bravo"}[rk]
        self.assertIn(title, " ".join(N.said(out, "NEW")), out)

    def test_an_undo_puts_a_title_back_as_said(self):
        self.run_ls(apply=True, only=["radarr"])
        self.entry(unsaid=True)
        self.plex.items["11"]["lastViewedAt"] = N.NOW - N.DAY
        self.run_ls(apply=True, only=["radarr"])
        d = os.path.join(self.cfg["state_dir"], "journals")
        last = sorted(f for f in os.listdir(d) if f.startswith("leaving-soon-2"))[-1]
        self.assertEqual(self.run_ls(undo=os.path.join(d, last), apply=True)[0], 0)
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:101"]
        self.assertEqual((e["status"], "unsaid" in e), ("in", False))

    def test_a_requester_isnt_told_that_watching_saves_a_tagged_title(self):
        comps = {"radarr": {"app": "radarr", "items": {"tmdb:101": N.F.movie(1, "Alpha", 101, 9)}}}
        seerr = {("movie", 101): {"last": 0, "by": {"ann"}}}
        conf = {"collection": "Leaving Soon", "libraries": {"radarr": {"tag_schedules": {"7d": 7}}}}
        for rule, want in (("tag_schedules: 7d", False), ("watched_more_than_days", True)):
            rep = {"radarr": {"entered": [{"key": "tmdb:101", "title": "Alpha", "deadline": N.NOW + 14 * N.DAY, "rule": rule}], "due": []}}
            ((_, text),) = T.ls_requester_lines(["Ann"], conf, rep, comps, seerr)
            self.assertIn("Alpha", text)
            self.assertEqual("is watched before that stays" in text, want, rule)


class QuietDisk(D.Alert):
    """the quiet notice about a disk that clean-ups keep steady"""

    def notes(self, got):
        return [n for n, k, _lv, _m in got if k == S.DISK_STEADY_ALERT]

    def test_it_is_remembered_after_a_restart(self):
        self.svc.disk_steady_told = {"radarr": "2026-12-01T00:00:00"}
        self.svc.save()
        self.assertEqual(S.Service(self.cpath, runner=self.runner, clock=self.clock).disk_steady_told, {"radarr": "2026-12-01T00:00:00"})

    def test_it_comes_again_after_its_days_and_not_before(self):
        n = self.notes(self.pushes(D.saw(100)))
        self.assertGreaterEqual(len(n), 2, n)
        self.assertTrue(all(b - a >= S.DISK_STEADY_DAYS for a, b in zip(n, n[1:], strict=False)), n)

    def test_a_muted_one_counts_as_not_told(self):
        """so the first night after the mute says it"""
        self.mute(S.DISK_STEADY_ALERT)
        self.pushes(D.saw(40))
        self.assertEqual(self.svc.disk_steady_told, {})

    def test_after_a_loud_alert_nobody_got_the_notice_comes(self):
        """no target took the loud push, so no "fixed" said it already"""
        got = self.pushes(D.saw(40, 7, 1200))
        end = next(n for n, _k, lv, _m in got if lv == "resolved")
        self.assertEqual(self.notes(got)[:1], [end])


class FixedWhileMuted(P.Base):
    def test_its_old_alert_no_longer_waits(self):
        self.down["pr_two"] = 500
        self.svc.alert(P.KEY, "x")
        self.assertEqual([w["level"] for w in self.svc.push_wait], ["high"])
        with mock.patch.object(self.svc, "muted", lambda k: True):
            self.svc.resolve(P.KEY, "ok")
        self.assertEqual([w for w in self.svc.push_wait if w["level"] == "high"], [])
        with open(self.svc.state_path, encoding="utf-8") as fh:
            self.assertEqual([w for w in json.load(fh)["push_wait"] if w["level"] == "high"], [])


# only this file's tests: the inherited ones run in their own files
for _c, _p in ((QuietDisk, D.Alert), (CantBeRead, TT.SameAnswer)):
    for _n in dir(_p):
        if _n.startswith("test_"):
            setattr(_c, _n, None)

if __name__ == "__main__":
    unittest.main()
