"""Status: one ordered list (Broken now, To decide, Plan and apply), every alert reaching it with its own
fix, one number per thing. Offline, made-up names.

Status says each thing once, and the sidebar, tabs and headings use the same words: the
verdict line and its chips, tiles that don't stretch, Setup on one line, the short Recent upgrades, the folded safety
checks, the audit's age, the About chip, page headings, toolbars and the header. Offline.

1.1.3, second live review: Status, Last night, Weekly report, To fix's to decide line, Tasks and Apps' Prowlarr notes.
Offline.

1.1.2 live review (core area): the upgrade search has one state and one list of the checks that say wait on every
page (Status' tile, its line, the sidebar and header, Setup, Settings → General, Tasks, Upgrade search), and an
indexer reason is never cut mid-word. Offline, made-up names.

1.1.2 live review (core area, second pass): the findings the first pass left (core-5's fold, core-6's one Stage
style, core-7's Suggestions head, core-10's one primary per Queue row, core-11's Queue columns, core-14's To fix row
width, core-15's tabs and counts, core-16's Often-watched list, core-17's arrow, core-19's Undo filter, core-20's
one select bar, core-21's banner). Offline, made-up names.

1.1.2 live review (third pass): the items the second pass left. To fix's Audio language section counts one number
(core-4), every Stage: Keep this copy button is outlined (core-6), a tab's chips are a short jump row with "+N more"
and its lead names no list again (core-7), Changes says "out of date" once with one Run plan again and folds an
applied plan (core-8), "Still found after the fix" is one short line (core-14), Apps has one Change history and a
jump row of the sections with something to look at (system-4, system-2), and /mismatches' Actions column fits its
button. Offline, made-up names.

Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, re, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
ROOT = os.path.dirname(HERE)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _csscheck import sentence  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402
import test_recheck as R  # noqa: E402
from test_trends_alerts import hist_line  # noqa: E402
from test_ux106_c import row as row_row  # noqa: E402
from test_ux_changes_settings import changes_cs  # noqa: E402
from test_ux_changes_settings import CHOICES  # noqa: E402
from test_ux_changes_settings import PLAN_LIB  # noqa: E402


# ---- was test_status_list.py

DOWN = "<urlopen error [Errno 111] Connection refused>"


def st(**kw):
    base = {"jobs": {}, "to_fix": {}, "pending_changes": 0, "problems": [], "fleet": None, "sweep": {}, "strip": {}}
    base.update(kw)
    return base


def fleet(**kw):
    f = {"at": "2026-12-10T09:00:00", "rows": [], "unreachable": [], "connect_errors": {}, "clients_down": [],
         "prowlarr": None, "cloudflare": None}
    f.update(kw)
    return f


class Words(unittest.TestCase):
    def test_plain_error(self):
        self.assertEqual(S.plain_error(f"audit exited with code 2: ABORT: cleantree: {DOWN}"),
                         "cleantree: connection refused")
        self.assertEqual(S.plain_error("ABORT: cleantree: HTTP Error 401: Unauthorized"),
                         "cleantree: HTTP 401 unauthorized")
        self.assertEqual(S.plain_error("FLEET: 2 libraries, 1 download client down"), "2 libraries, 1 download client down")
        self.assertTrue(S.looks_like_bug("audit exited with code 2: KeyError: 'qualityProfileId'"))
        self.assertFalse(S.looks_like_bug(f"ABORT: Plex: {DOWN}"))

    def test_verify_reason_names_the_library(self):
        lines = ["  [FAIL] x", "  FAIL  cleantree: Some.Release-GRP", "VERIFY FAILED - the sweep is locked."]
        self.assertEqual(S.verify_reason(lines, "VERIFY FAILED - the sweep is locked."),
                         "cleantree: 1 test release didn't score as expected")
        self.assertEqual(S.verify_reason([], "cleantree: 2 formats differ."), "cleantree: 2 formats differ")
        self.assertTrue(S.LOG_ERROR_RX.search("         formats: ['a']  missing: ['b']  unexpected: ['a']"))

    def test_job_pill_in_words(self):
        pill = S.job_pill("plex-check", {"rc": 2, "fails": 3})[1]
        self.assertIn(">failed 3 times in a row<", pill)
        self.assertNotIn("exit 2)", pill)


class OneList(unittest.TestCase):
    def test_broken_first_then_decide_then_plan(self):
        s = st(jobs={"audit": {"enabled": True, "rc": 2, "fails": 1, "summary": "KeyError: 'x'"}},
               to_fix={"misscored": 3, "newgroups": 1, "hdr": 2, "storage": 1}, pending_changes=2)
        h = S.needs_you_html(s)
        # 1.1.2 (decision 6): each count a link; to decide counts lists (newgroups, hdr, storage)
        self.assertIn("<b><a class=vlk href='/fix?tab=problems#problem'><span class=nw><em>1</em> broken now</span>"
                      "</a></b> <span class=vsub><span class=nw><span class=vdot>· </span><a class=vlk "
                      "href='/fix?tab=problems'>3 more problems</a></span> <span class=nw><span class=vdot>· </span>"
                      "<a class=vlk href='/fix?tab=suggestions#to-decide'>3 lists to decide</a></span> <span class=nw>"
                      "<span class=vdot>· </span><a class=vlk href='/changes#plan'>2 changes staged</a></span></span>",
                      h)
        self.assertLess(h.index("Broken now"), h.index("Plan and apply"))
        self.assertIn("a bug, not a setting", h)
        old, S.JOB_INFO_FN = S.JOB_INFO_FN, lambda n: {"run_now": True}
        try:
            self.assertIn("name='job' value='audit'", S.needs_you_html(s))               # its own Run again
        finally:
            S.JOB_INFO_FN = old
        self.assertNotIn("All good", h)

    def test_all_good_only_when_empty(self):
        h = S.needs_you_html(st(jobs={"audit": {"enabled": True, "rc": 0}}))
        self.assertIn("All good.", h)
        self.assertNotIn("All good", S.needs_you_html(st(jobs={"audit": {"enabled": True, "rc": 0}},
                                                          to_fix={"storage": 1})))

    NOW = "2026-12-20T10:00:00"

    def ran(self, hours, every=24.0, **kw):
        at = datetime.datetime.fromisoformat(self.NOW) - datetime.timedelta(hours=hours or 0)
        return dict({"enabled": True, "rc": 0, "every_h": every, "last": at.isoformat()}, **kw)

    def test_missed_runs_are_not_all_good(self):
        """1.2.10 (X1-1): "All good" after a week in which no check ran"""
        five = ("audit", "fleet", "drift", "import-check", "trash-watch")
        s = st(now=self.NOW, jobs={n: self.ran(168) for n in five})
        h = S.needs_you_html(s)
        self.assertNotIn("All good", h)
        self.assertIn("Nothing is broken, but 5 jobs missed their runs", h)
        self.assertEqual(h.count("show=missed"), 1)
        self.assertNotIn("role=status", h)                      # only the all-clear card is read out by itself
        tiles = "".join(S.status_tiles(s))
        self.assertIn("5 jobs late", tiles)                     # jobs are counted, not the runs each one missed
        self.assertNotIn("all OK", tiles)
        rows = [(0, 0, n, j, "ok", "") for n, j in s["jobs"].items()]
        self.assertEqual(sum(S.tasks_filter_ok("missed", x, True, None, self.NOW) for x in rows), 5)       # the link's list
        for j, missed in ((self.ran(47), False), (self.ran(49), True), (self.ran(47, every=1.0), False),
                          (self.ran(13 * 24, every=168.0), False), (self.ran(15 * 24, every=168.0), True),
                          (self.ran(168, every=None), False), (self.ran(168, enabled=False), False),
                          (self.ran(168, queued=True), False), (self.ran(168, due_again=True), False),
                          (dict(self.ran(168), last=None), False),
                          (self.ran(168, sched_at="2026-12-20T08:00:00"), False),           # turned back on just now
                          (self.ran(168, sched_at="2026-12-17T08:00:00"), True)):
            with self.subTest(j=j):
                s = st(now=self.NOW, jobs={"audit": self.ran(1), "drift": j})
                self.assertEqual(S.missed_runs(s), ["drift"] if missed else [])
                self.assertEqual("All good" in S.needs_you_html(s), not missed)
        s = st(now=self.NOW, configured=[], jobs={"audit": self.ran(1), "plex-check": self.ran(168)})
        self.assertIn("All good", S.needs_you_html(s))          # it waits for its app
        both = S.needs_you_html(st(now=self.NOW, to_fix={"misscored": 3}, jobs={n: self.ran(168) for n in five}))
        self.assertIn("3 problems", re.sub("<[^>]+>", "", both))
        self.assertEqual(both.count("missed their runs"), 1)

    def test_a_search_held_for_over_a_day_is_not_all_good(self):
        """1.2.10 (X1-1)"""
        def page(hours=30, held=26, **sw):
            since = (datetime.datetime.fromisoformat(self.NOW) - datetime.timedelta(hours=held)).isoformat()
            sw = dict({"held_since": since}, **sw)
            at = datetime.datetime.fromisoformat(self.NOW) - datetime.timedelta(hours=hours or 0)
            sw = dict({"enabled": True, "state": "stopped", "blocked": "verify passed for a different tool/data/config"}, **sw)
            return S.needs_you_html(st(now=self.NOW, jobs={"audit": self.ran(1)}, sweep=sw,
                                       recent_searches=[{"at": at.isoformat()}] if hours else []))
        h = page()
        self.assertNotIn("All good", h)
        self.assertIn("there was no upgrade search for 30 hours", h)
        self.assertIn("href='/search'", h)
        self.assertNotIn("held for", h)
        self.assertIn("there was no upgrade search yet", page(hours=None))                       # it never searched
        self.assertIn("there was no upgrade search for over a day", page(hours=None, done=3))
        mover = {"state": "waiting", "blocked": "", "reason": "mover is running", "waiting_on": "mover"}
        # another check a minute ago took over: the hold itself is old
        self.assertIn("for 5 days", page(120, waiting_since="2026-12-20T09:59:00", **mover))
        for ok in (page(hours=20), page(enabled=False), page(120, state="waiting", blocked="", reason="restarts at 06:00"),
                   page(120, held=1, **mover), page(hours=None, held=1), page(120, held_since=None), page(stop_requested=True)):
            self.assertIn("All good", ok)
        with mock.patch.object(S, "REPORT_ONLY_FN", lambda: True):
            self.assertIn("All good", page())
        cut = st(now=self.NOW, jobs={"audit": self.ran(168)}, press_cut=[{"name": "Replace file", "at": self.NOW}])
        h = S.needs_you_html(cut)                               # 1.2.9's cut-off press stays in the list
        self.assertIn("Nothing is broken, but 1 job missed its runs", h)
        self.assertIn("Replace file", h)

    def test_one_app_down_is_one_row(self):
        probs = [{"key": "verify failed", "since": "2026-12-10T09:00:00",
                  "msg": f"Config check failed: ABORT: cleantree-anime: cannot reach it: {DOWN}"},
                 {"key": "fleet problems", "since": "2026-12-10T09:00:00", "msg": "FLEET: 2 libraries, 1 not reachable"}]
        s = st(problems=probs, fleet=fleet(unreachable=["cleantree-anime", "cleantree"],
                                           connect_errors={"cleantree-anime": DOWN,
                                                           "cleantree": "HTTP Error 401: Unauthorized"}))
        broken = S.status_lists(s)[0]
        self.assertEqual(len(broken), 1)       # 1.3.0 (X1-3): one row for every app that can't be read, the problems under it
        self.assertIn("<b>2 apps can't be read</b>: cleantree-anime, cleantree", broken[0])
        self.assertIn("cleantree-anime isn&#x27;t answering", broken[0])
        self.assertIn("Failed because of them too: <span class=chip>Config check</span>", broken[0])
        self.assertIn(f"value='{S.RECHECK_APPS}'", broken[0])
        self.assertIn("cleantree refused its key", broken[0])                            # not "not reachable"
        self.assertIn("Check the key on Settings → Keys", broken[0])
        self.assertNotIn("urlopen", "".join(broken))
        self.assertIn("refused its key", S.unreachable_links(["cleantree"], {"cleantree": "HTTP 401"}))

    def test_client_down_and_failed_apply_and_full_disk(self):
        s = st(fleet=fleet(clients_down=[{"client": "qBittorrent", "error": DOWN}]),
               apply_failed="APPLY FAILED: 1 of 5 changes failed",
               guards=[{"guard": "cache", "state": "wait", "detail": "cache is 96% full"},
                       {"guard": "parity", "state": "wait", "detail": "parity check is running"}],
               jobs={"queue-clean": {"enabled": True, "rc": 2, "summary": f"ABORT: qBittorrent: {DOWN}"}})
        broken = "".join(S.status_lists(s)[0])
        self.assertIn("qBittorrent isn&#x27;t answering", broken)
        self.assertIn("Failed because of it too: <span class=chip>Queue cleaning</span>", broken)
        self.assertNotIn("<b>Queue cleaning failed</b>", broken)                         # said once
        self.assertIn("<b>Apply failed</b>: <span class=errp>1 of 5 changes failed", broken)
        # review 6 (F2 5): To fix's pair, a button that acts, then a link that goes
        self.assertIn("action='/changes/plan'><button class='small'>Run plan again</button></form> <a class='btn small' "
                      "href='/changes#plan'>Changes →</a>", broken)
        self.assertIn("cache is 96% full", broken)
        # 1.1.2: an upgrade search that is on and waits (one that is off says "off" in its tile, never "waiting")
        page = S.render(dict(s, sweep={"enabled": True, "state": "waiting", "reason": "parity: parity check is running",
                                       "waiting_on": "parity", "waiting_since": "2026-12-10T09:00:00"}))
        self.assertIn("The upgrade search is waiting since", page)
        self.assertIn("parity check is running", page)

    def test_notification_footer_only_with_a_target(self):
        p = [{"key": "verify failed", "since": "2026-12-10T09:00:00", "msg": "x"}]
        self.assertIn("No notifications are set up", S.needs_you_html(st(problems=p)))
        self.assertIn("Each open problem was pushed once", S.needs_you_html(st(problems=p, notify_on=True)))

    def test_setup_banner_says_the_app_is_down(self):
        s = st(fleet=fleet(unreachable=["cleantree"]), checklist=[["every library reachable", False, ""]],
               setup_na={}, sweep={})
        # no cause in the setup line (a refused key isn't an app that is down): Broken now's row says it
        self.assertIn("cleantree can't be read: its row is under Broken now.", S.render(s))


class Tiles(unittest.TestCase):
    def test_upgrade_search_tile_color_and_count(self):
        h = S.status_tiles(st(sweep={"enabled": True, "state": "waiting", "waiting_on": "parity"},
                              sweep_day={"searches": 22}, strip={"searches_today": 25}))
        self.assertIn("<a class='tile warn' href='/search#sweep'", h)
        self.assertIn("on parity", h)
        h = S.status_tiles(st(sweep={"enabled": True, "state": "running"}, sweep_day={"searches": 22},
                              strip={"searches_today": 25}))
        self.assertIn("22 searches in 24 h", h)                     # Tasks' number, not the state file's
        h = S.status_tiles(st(sweep={"enabled": True, "state": "running", "blocked": "verify failed"}))
        self.assertIn("<a class='tile bad' href='/search#sweep'", h)

    def test_tasks_tile_names_jobs_in_words(self):
        h = S.status_tiles(st(jobs={"verify": {"enabled": True, "rc": 2}, "plex-check": {"enabled": True, "rc": 2}}))
        self.assertIn("Config check", h)
        self.assertNotIn("verify, plex-check", h)

    def test_apps_tile_counts_what_apps_lists(self):
        rep = {"at": "x", "unreachable": [], "instances": {"cleantree": {"app": "radarr", "findings": [
            {"sev": "warn", "check": "propers", "msg": "m"}]}},
               "prowlarr": {"indexer_health": {"rows": [{"name": "Orbit", "enable": True, "failed_queries": 14,
                                                         "queries": 100, "flags": ["SLOW"]}]}},
               "download_clients": [{"client": "qBittorrent", "ok": False, "error": DOWN}]}
        probs, bad, ix = S.apps_look(rep, {})
        # the library and the client: one count (M28: flagged indexers are Indexers' own count, not Apps')
        self.assertEqual(len(probs), 2)
        self.assertTrue(bad)
        self.assertEqual(ix, S.indexers_to_look(rep))
        h = S.status_tiles(st(fleet=S.fleet_summary(rep), apps_look=(probs, bad, ix)))
        # 1.1.2 (R04-10): the big number is Apps' own (its heading and sidebar badge); the indexer stays on its line
        self.assertIn(f"<b>{len(probs)} to look at</b>", h)
        self.assertEqual(S.summary_look(S.fleet_summary(rep))[2], ix)       # the same indexer count without the report
        if ix:
            self.assertIn("1 indexer to look at", h)


class Service(C.ServiceBase):
    def test_repeat_alert_updates_the_message(self):
        svc = self.service(jobs={})
        svc.alert("verify failed", "first cause")
        svc.alert("verify failed", "second cause")
        self.assertEqual(svc.problems["verify failed"]["msg"], "second cause")
        self.assertEqual(self.sent.count("Optimizearr: Config check failed"), 1)                # not pushed again

    def test_problem_rows_run_their_own_job(self):
        svc = self.service(jobs={})
        svc.alert("verify failed", "Config check failed: x. The upgrade search waits until it passes.")
        it = next(i for i in svc.fix_items() if i["area"] == "problem")
        self.assertEqual(it["run"], "verify")
        self.assertNotIn("Open Read", it["fix"])
        self.assertNotIn("problem", S.FIX_CHECK)                                          # no fleet Check again
        self.assertEqual(S.problem_job("job failed: plex-check"), "plex-check")
        self.assertIsNone(S.problem_job("sweep stopped on an error"))

    def test_recheck_apps_queues_the_checks_that_failed(self):
        svc = self.service(jobs={"fleet": {"every_hours": 6}})
        svc.jobs["verify"] = {"rc": 2, "summary": "x"}
        self.assertIn("Config check", svc.recheck_apps())
        self.assertIn("fleet", svc.queue)
        self.assertIn("verify", svc.queue)
        self.assertNotIn("drift", svc.queue)

    def test_failed_apply_reaches_status_until_a_check_passes(self):
        svc = self.service(jobs={})
        svc.apply_result = {"at": "2026-12-10T09:00:00", "rc": 1, "summary": "APPLY FAILED: 1 of 5 changes failed"}
        self.assertEqual(svc.apply_failed(), "APPLY FAILED: 1 of 5 changes failed")
        svc.jobs["verify"] = {"last": "2026-12-10T10:00:00", "rc": 0}
        self.assertIsNone(svc.apply_failed())

    def test_tasks_badge_and_no_setup_in_system(self):
        svc = self.service(jobs={"audit": {"every_hours": 24}})
        svc.jobs["audit"] = {"rc": 2, "summary": "x"}
        # 1.0.9 (16): its words name the job it counts
        self.assertEqual(svc.nav_state()["badges"].get("/system/tasks"), (1, "bad", "1 job failing: Library audit",
                                                                         "/system/tasks#job-audit"))

    def test_would_be_removed_downloads_reach_to_fix(self):
        svc = self.service(jobs={})
        I.wjson(os.path.join(svc.state_dir, "queue-clean.json"), {"applied": False, "rows": [
            {"instance": "radarr", "downloadId": "A1", "title": "CleanTree", "category": "stalled",
             "waiting": "strike 3 of 3", "protocol": "torrent"},
            {"instance": "radarr", "downloadId": "A2", "title": "CleanFake", "category": "fake", "act": True},
            {"instance": "radarr", "downloadId": "A3", "title": "CleanWait", "category": "stalled",
             "waiting": "strike 1 of 3"}]})
        rows = [i for i in svc.fix_items() if i["area"] == "queue"]
        self.assertEqual(sorted(r["what"] for r in rows), ["CleanFake", "CleanTree"])
        self.assertIn("it only reports for now", rows[0]["fix"])

    def test_connect_errors_kept_in_the_fleet_report(self):
        import inspect
        self.assertIn('"connect_errors"', inspect.getsource(T.cmd_fleet))
        fs = S.fleet_summary({"at": "x", "unreachable": ["cleantree"], "instances": {},
                              "connect_errors": {"cleantree": "HTTP Error 401: Unauthorized"}})
        self.assertEqual(fs["connect_errors"], {"cleantree": "HTTP Error 401: Unauthorized"})


class Pages(unittest.TestCase):
    def test_log_says_what_to_do(self):
        h = S.log_what_to_do("verify", ["===== run", "  FAIL  cleantree: x", "VERIFY FAILED - the sweep is locked."])
        self.assertIn("What to do:", h)
        self.assertIn("/changes#plan", h)
        h = S.log_what_to_do("plex-check", ["===== run", f"ABORT: Plex: {DOWN}"])
        self.assertIn("is it running?", h)
        self.assertEqual(S.log_what_to_do("audit", ["===== run", "AUDIT: 0 failures"]), "")

    def test_qbit_note_is_one_sentence(self):
        h = S.render_queue({"at": "2026-12-10T09:00:00", "rows": [],
                            "qbit": {"configured": True, "ok": False, "why": DOWN}}, None, None)
        self.assertIn("qBittorrent was not read (connection refused): stall strikes are frozen", h)
        self.assertNotIn("urlopen", h)

    def test_new_groups_heading_counts_like_status(self):
        self.assertEqual(S.head_n([{"staged": "t2"}, {}]), "1 to do, 1 staged")
        self.assertEqual(S.head_n([{}, {}]), "2")


# ---- was test_status_labels.py

def status(**kw):
    st = {"jobs": {}, "sweep": {"enabled": True, "state": "running", "reason": "", "searches": [],
                                "stop_requested": False, "waiting_on": None, "waiting_since": None},
          "guards": [], "audit": None, "groups": None, "versions": {"tool": "1.0.0", "data_version": "x"},
          "to_fix": {}, "pending_changes": 0}
    st.update(kw)
    return st


class Verdict(unittest.TestCase):
    def test_all_good(self):
        h = S.needs_you_html(status(sweep_day={"grabs": 5, "searches": 40}, strip={"saved_gb_30d": 350.8}))
        self.assertIn("<section class='needs hero ok allclear' role=status><svg class=ac", h)      # S3
        self.assertIn("<div class=hmain><p class=verdict><b>All good.</b>", h)
        self.assertIn("5 grabs in 24 h · 350.8 GB saved in 30 days (change in free space: not known, "
                      "Recycle Bins: not known)", h)
        self.assertNotIn("class=chips", h)
        self.assertIn("Nothing is waiting for you.", S.needs_you_html(status()))

    def test_one_ordered_list(self):
        # Problems (the sidebar badge's number), then To decide (To fix's
        # Suggestions and Storage ideas, the same counts), then one Plan and apply step
        h = S.needs_you_html(status(to_fix={"queue": 2, "misscored": 1, "newgroups": 2, "hdr": 3}, pending_changes=1))
        self.assertIn("<section class='needs hero warn haslist'>", h)
        # 1.1.2 (decision 6): one line of counts, each a link; to decide counts lists (newgroups, hdr)
        self.assertIn("<b><a class=vlk href='/fix?tab=problems'><span class=nw><em>3</em> problems</span></a></b> "
                      "<span class=vsub><span class=nw><span class=vdot>· </span><a class=vlk "
                      "href='/fix?tab=suggestions#to-decide'>2 lists to decide</a></span> <span class=nw><span class=vdot>· "
                      "</span><a class=vlk href='/changes#plan'>1 change staged</a></span>", h)
        self.assertNotIn("Nothing is broken", h)                     # only when Problems is 0
        self.assertNotIn("<a href='/fix?area=queue'>Downloads that need you</a>", h)
        self.assertNotIn("<a href='/fix?tab=suggestions'>Suggestions</a>", h)
        # review 7 (2): To fix's own order (fix_area_rank): the lists that wait on a decision first, then by count
        # problems first, the staged changes last, named for what they do (never "press Apply" for a caretaker)
        self.assertLess(h.index("problems"), h.index("to decide"))
        self.assertLess(h.index("to decide"), h.index("Plan and apply"))
        ideas = S.needs_you_html(status(to_fix={"hdr": 3}))
        self.assertIn("<span class=nw><em>1</em> list to decide</span></a></b> <span class=vsub>Nothing is broken.", ideas)
        self.assertIn("<li class=th>Next step</li>", h)                   # 1.1.2: the problems are To fix's list
        one = S.needs_you_html(status(pending_changes=1))
        self.assertIn("<section class='needs hero info haslist'>", one)
        self.assertIn("<b><span class=nw><em>1 change</em> staged</span></b>", one)
        self.assertNotIn("All good", one)
        self.assertNotIn("class=gauge", one)                          # no x265 share known: no gauge

    def test_the_x265_share_is_a_tile(self):
        # 1.0.8 (F4): the share is a tile like the others, not the hero's gauge; said once
        h = S.needs_you_html(status(pending_changes=1, strip={"x265_pct": 75.0}))
        self.assertNotIn("x265 share", h)
        self.assertNotIn("class='gauge", h)
        self.assertEqual(S.status_tiles(status(strip={"x265_pct": 75.0})).count("<span>x265 share</span><b>75%</b>"), 1)

    def test_said_once(self):
        st = status(to_fix={"queue": 2}, pending_changes=2, strip={"queue_needs_you": 2})
        page = S.render(st)
        tiles = S.status_tiles(st)
        for gone in (">Problems<", ">Changes to apply<", ">Downloads waiting<"):
            self.assertNotIn(gone, tiles)
        self.assertNotIn("<section class=bad>", page)                      # the old problems strip
        self.assertNotIn("Unknown release groups", page)                   # a chip now, on To fix
        self.assertEqual(page.count("class='needs hero"), 1)


class Tiles_status_labels(unittest.TestCase):
    def test_apps_warning_is_short_with_the_message_on_hover(self):
        msg = "Propers and Repacks is 'preferAndUpgrade' while a Repack/Proper format carries a score"
        st = status(fleet={"rows": [{"instance": "sonarr-anime", "health_errors": [], "danger": 0, "warn": 1,
                                     "warn_msgs": [msg]}], "unreachable": []})
        h = S.status_tiles(st).replace("\xa0", " ")  # no-break spaces in a tile line (review 3, A2) read as spaces
        self.assertIn("<span>sonarr-anime: 1 warning</span>", h)
        self.assertIn(S._e('sonarr-anime: ' + msg) + "'", h)                    # the message is the hover text
        # two lines at most, never the whole row stretched; six tiles fit a laptop row; the value takes its color
        self.assertIn("a.tile span:last-child{display:-webkit-box;-webkit-line-clamp:2", S.CSS)
        self.assertIn("minmax(170px,1fr)", S.CSS)
        self.assertIn("a.tile.ok b{color:var(--ok)}", S.CSS)

    def test_stop_requested_says_stopping(self):
        st = status()
        st["sweep"]["stop_requested"] = True
        self.assertIn("<b>stopping</b><span>after this batch</span>", S.status_tiles(st))
        page = S.render_search(None, st=st)                                  # its own page: Upgrade search
        # E33: the restart is said first, then how to keep it off
        self.assertIn("Stop requested. The upgrade search starts again after the next nightly config check passes.", page)
        self.assertIn("To keep it off: <a href='/settings?tab=schedule&amp;open=sweep#job-sweep'>Schedule</a>", page)
        self.assertIn("<span class='pill p-find'>stopping</span>", page)


class Sections(unittest.TestCase):
    def test_setup_is_one_line_with_hide(self):
        page = S.render(status(checklist=[("page password", True), ("config edited", False)]))
        # the next step's own page, and Setup beside it
        # the hero's Next step line says it once; Hide sits on that line (no separate setup banner)
        self.assertIn("<div class=nsrow><p class=nextstep><b>Next step:</b> <a href='/settings?tab=libraries'>Tell "
                      "it about your libraries →</a>", page)
        self.assertIn("(Setup: 1 of 2 done)", page)
        self.assertIn(f"action='{S.SETUP_HIDE_POST}'><button class=small title='Hidden, it comes back", page)
        self.assertNotIn("setup1", page)
        self.assertEqual(page.count(S.SETUP_HIDE_POST), 1)
        self.assertNotIn("id=sweep", page)                                   # the search's block: /search

    def test_recent_upgrades_shows_five(self):
        rows = [{"title": f"T{i}", "instance": "radarr", "date": "2026-12-04T08:00:00Z", "codec": "x265"}
                for i in range(12)]
        h = S.render_recent_upgrades(rows, "2026-12-04T12:00:00", limit=5)
        self.assertEqual(h.count("<tr>") - 1, 5)
        self.assertIn("<span class=nw>7 more ·</span> <a class=nw href='/upgrades'>All upgrades →</a>", h)
        self.assertIn("<section id=recent>", h)
        self.assertIn("#recent tr:nth-child(n+5){display:none}", S.CSS)      # 3 rows on a phone
        self.assertEqual(S.render_recent_upgrades(rows).count("<tr>") - 1, 12)   # Upgrades-style callers: all

    def test_safety_checks_one_line_when_all_ok(self):
        guards = [{"guard": "cache", "state": "ok", "detail": "41% used"},
                  {"guard": "queue", "state": "ok", "detail": "9/25"}]
        h = S.render_safety(guards, {})
        self.assertIn("<details><summary><b>Safety checks:</b> <span class=ok>Cache OK (41% used) · Queue OK (9/25)"
                      "</span>", h)
        self.assertIn("<th>waits when</th>", h)
        self.assertIn("the cache is filling up", h)
        guards[1]["state"] = "wait"
        h = S.render_safety(guards, {})
        self.assertIn("<h2>Safety checks</h2>", h)
        self.assertNotIn("<details>", h)

    def test_audit_line(self):
        a = {"file": "audit-20261209-040712.md", "libraries": {
            "radarr": {"misscored": 11, "titles": 4, "protected": False},
            "radarr-4k": {"misscored": None, "titles": None, "protected": True}}}
        h = S.render_status_audit(a)
        self.assertNotIn(">audit-20261209", h)                             # its age, the file name on hover
        self.assertIn("<time title='2026-12-09 04:07'>", h)
        self.assertIn("radarr-4k <span class=mut>(Read only: not checked)</span>", h)
        self.assertIn(">11 mis-scored files</a>", h)
        self.assertNotIn("codec mix on Trends", h)                         # it shows on Trends itself
        self.assertIn("No audit yet", S.render_status_audit(None))
        self.assertIn("Run the audit now", S.render_status_audit(None, {"run_now": True}))

    def test_sweep_progress_bar(self):
        h = S.sweep_progress_html({"targets": 147, "done": 101, "remaining": 46})
        self.assertIn("<span class=dbar role=img aria-label='69% searched'>", h)
        self.assertNotIn("at this pace", h)                    # 1.2.10: the lead says it, by kind (sweep_finish_words)


class Labels(unittest.TestCase):
    def test_headings_match_the_sidebar(self):
        self.assertIn("<h1>Changes to apply</h1>", S.page("Changes", ""))
        self.assertIn("<title>Changes to apply · Optimizearr</title>", S.page("Changes", ""))
        self.assertIn("<h1>Mis-scored files</h1>", S.page("Mismatches", ""))
        # 1.1.2 (R13-F4): a hub's tab page is headed by the tab's own name, its hub a small crumb before it
        self.assertIn("<h1><span class=hubc>Ladder<span class=crsep aria-hidden=true> › </span><span class=sr>: </span>"
                      "</span>TRaSH and Dictionarry</h1>", S.page("Other guides", ""))
        self.assertIn("<title>TRaSH and Dictionarry · Ladder · Optimizearr</title>", S.page("Other guides", ""))
        self.assertIn("</span>Upgrade search</h1>", S.page("Search", ""))
        self.assertIn(">Weekly report</a>", S.hub_tabs("Trends"))
        self.assertIn("aria-label='Tasks and logs pages'", S.hub_tabs("Tasks"))
        self.assertIn("<a href='/system/tasks'>Tasks and logs</a>", S.nav_html())
        homes = [u for _, _, tabs in S.HUB_TABS for u, _ in tabs if u == "/explain"]
        self.assertEqual(homes, ["/explain"])                                # one home: a tab of Ranks
        self.assertNotIn("/explain", {u for u, _ in S.NAV})

    def test_about_chip_sits_by_the_heading(self):
        p = S.page("To fix", "")
        self.assertRegex(p, r"<div class=toolbar><h1>To fix</h1><details class=intro><summary><b>About this page"
                            r"</b></summary><div class=aboutp><p class=lead>")
        self.assertNotIn("class=intro", S.page("About", ""))
        self.assertNotIn("class=intro", S.page("Help", ""))
        self.assertIn("class=intro", S.page("Naming fix", ""))

    def test_header_footer_and_toolbars(self):
        p = S.page("Status", "")
        self.assertNotIn("href='/system/tasks' title='Tasks'", p)          # Tasks is in the sidebar
        self.assertIn("placeholder='Jump to a page or title'", p)
        self.assertIn(f"<span class=ver>Optimizearr {S.arrtool.VERSION} · <a href='/system/about'>About</a>", p)
        self.assertIn("href='/activity?kind=overnight'", p)
        self.assertNotIn("Settings", S.PAGE_TOOLS)
        self.assertIn(".toolbar .tb form.tba>button{color:var(--link)}", S.CSS)
        self.assertIn("min-width:4.5em", S.CSS)
        self.assertIn("clock", S.UI_ICONS)

    def test_sweep_pill_is_still_and_opens_its_section(self):
        h = S.running_html("upgrade search")
        self.assertIn("href='/search#sweep'", h)
        self.assertNotIn("runbar", h)
        self.assertIn("runbar", S.running_html("verify"))

    def test_to_fix_empty_tabs_say_zero_in_gray(self):
        # 1.1.2 live review core-15: the bar never gains or loses a tab; an empty one says 0 in gray
        h = S.render_fix([])
        self.assertIn("href='/fix?tab=problems'", h)                       # its all-clear
        self.assertIn("Storage ideas<span class=sr> </span><span class='c zero'>0</span>", h)
        self.assertIn("New<span class=sr> </span><span class='c zero'>0</span>", h)

    def test_find_hides_pages_with_nothing(self):
        h = S.render_find("dune", [], [("Queue", "/queue?q=dune", 0)], {}, ([], 0), audit_at="2026-12-01")
        self.assertNotIn("On other pages", h)
        self.assertNotIn("<h2>To fix", h)
        self.assertIn("<b>dune</b> isn't in the last library audit", h)
        self.assertIn("It&#x27;s not in the queue and nothing on To fix.", h)
        self.assertIn("Why hasn't <b>Dune</b>", h)


class Sidebar(unittest.TestCase):
    def test_labels_stay_on_one_line(self):
        self.assertIn("nav .links a{white-space:nowrap}", S.CSS)
        self.assertIn("nav summary.gp{font-size:14px;font-weight:500}", S.CSS)
        self.assertIn("content:'Close ✕'", S.CSS)                         # the phone menu says Close when open

    def test_apps_badge_counts_warnings(self):
        nav = S.nav_html("/", 0, {"/apps": (2, "warn")})
        self.assertRegex(nav, r"Apps <span class='n warn' title='2 things to look at on Apps'>")


# ---- was test_fix113b_status.py

def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))


class RerunAfterARulesChange(R.Base):
    """STATUS-1"""

    def write_state(self, tool, ver, jobs, **kw):
        """a server whose state a build named `tool` wrote, its results made by `ver`"""
        st = dict({"tool_version": tool, "ver_changed_at": "2026-12-01T04:00:00",
                   "jobs": {n: {"last": "2026-12-01T03:00:00", "rc": 0, "summary": "x", "ver": ver,
                                **({"rev": S.RESULTS_REV} if ver == T.VERSION else {})} for n in jobs}}, **kw)
        with open(os.path.join(self.cfg["state_dir"], "service.json"), "w") as fh:
            json.dump(st, fh)

    def start(self):
        return S.Service(self.cpath, runner=self.runner, clock=self.clock, notifier=lambda *a: None)

    def drop_due(self):
        with open(os.path.join(self.cfg["state_dir"], S.RECHECK_FILE), "w") as fh:
            json.dump({"due": {}}, fh)

    def test_a_build_with_the_same_version_name_queues_them_once(self):
        self.write_state(T.VERSION, "1.1.2", ("fleet", "audit", "scorecard", "queue-clean"))
        svc = self.start()
        due = sorted(svc.recheck_due.items(), key=lambda x: x[1])
        self.assertEqual([n for n, _ in due], ["fleet", "audit", "scorecard"])       # never a writer
        self.assertEqual([(t - self.clock()).total_seconds() for _, t in due], [60, 120, 180])
        # a restart keeps what is still due, at its time, and queues nothing anew
        again = self.start()
        self.assertEqual({n: S.iso(t) for n, t in again.recheck_due.items()}, {n: S.iso(t) for n, t in due})
        # a restart after they were handed on (the results still old) never queues them again
        self.drop_due()
        self.assertEqual(self.start().recheck_due, {})
        self.assertEqual(self.start().recheck_due, {})

    def test_the_next_rules_change_queues_them_again(self):
        self.write_state(T.VERSION, "1.1.2", ("audit",), rerun_for={"rules": "1.0.8", "jobs": ["audit"]})
        self.assertEqual(list(self.start().recheck_due), ["audit"])

    def test_current_results_off_jobs_and_safe_mode_queue_nothing(self):
        self.write_state(T.VERSION, T.VERSION, ("audit", "fleet"))
        self.assertEqual(self.start().recheck_due, {})
        cfg = json.loads(json.dumps(self.cfg))
        cfg.setdefault("service", {}).setdefault("jobs", {})["audit"] = {"enabled": False}
        C.I.wjson(self.cpath, cfg)
        self.write_state(T.VERSION, "1.1.2", ("audit", "fleet"))
        self.assertEqual(list(self.start().recheck_due), ["fleet"])

    def test_an_odd_record_is_no_crash(self):
        for odd in (7, [], {"rules": S.RESULTS_REV, "jobs": "audit"}, {"jobs": [1, "nope"]}):
            self.write_state(T.VERSION, "1.1.2", ("audit",), rerun_for=odd)
            self.drop_due()
            self.assertEqual(list(self.start().recheck_due), ["audit"], odd)

    def test_by_themselves_only_while_queued(self):
        self.write_state(T.VERSION, "1.1.2", ("fleet", "audit"))
        svc = self.start()
        au = svc.after_update()
        self.assertEqual(sorted(au["due"]), ["audit", "fleet"])
        self.assertTrue(svc.status()["jobs"]["audit"]["due_again"])
        svc.recheck_due.clear()
        au = svc.after_update()
        self.assertEqual(au["due"], [])
        h = text(S.after_update_html(au))
        self.assertNotIn("themselves", h)
        self.assertIn("at its next time on Tasks", h)

    def test_the_words(self):
        au = {"version": "1.1.3", "old": 3, "old_jobs": [[n, "update"] for n in ("audit", "fleet", "scorecard")]}
        self.assertIn("They run again by themselves, a minute apart. Or now, one after another:",
                      text(S.after_update_html(dict(au, due=["audit", "fleet", "scorecard"]))))
        self.assertIn("1 of the 3 runs again by itself in the next minutes, the others at their next time on Tasks.",
                      text(S.after_update_html(dict(au, due=["audit"]))))
        self.assertNotIn("themselves", text(S.after_update_html(au)))
        self.assertIn("It runs again by itself. Or now:", text(S.after_update_html(
            {"version": "1.1.3", "old": 1, "old_jobs": [["audit", "update"]], "due": ["audit"]})))

    def test_the_update_notice_says_what_acts_differently(self):
        """U3-6: at most three lines, each with its page, in the closed line; none for a version without any, nor when the
        checks run again for another reason"""
        lines = {"9.9.9": tuple((f"Made up {i}.", f"/activity?page={i}", "Activity") for i in range(1, 6))}
        old = [[n, "update"] for n in ("audit", "fleet", "scorecard")]
        au = {"version": "9.9.9", "plan": False, "old": 3, "new": [], "old_jobs": old, "due": []}
        with mock.patch.dict(S.ACTS_DIFFERENTLY, lines):
            h = S.after_update_html(au, jobs={})
            self.assertTrue(h.startswith("<details "))
            self.assertNotIn("Made up", h[:h.index("</summary>")])
            self.assertEqual(h.count("Made up"), 3)
            self.assertIn("<li>Made up 1. <a class=nw href='/activity?page=1'>Activity →</a></li>", h)
            self.assertIn("<summary>What acts differently</summary>", S.after_update_html(dict(au, plan=True), jobs={}))
            self.assertNotIn("Made up", S.after_update_html(dict(au, old_jobs=[[n, "settings"] for n, _ in old]), jobs={}))
            self.assertNotIn("Made up", S.after_update_html(dict(au, version="9.9.8"), jobs={}))
            self.assertIn("<summary>New in 9.9.9</summary>", S.render_about({"versions": {"tool": "9.9.9"}}, {}))
        for v, rows in S.ACTS_DIFFERENTLY.items():
            self.assertRegex(v, r"^\d+\.\d+\.\d+\Z")
            self.assertLessEqual(len(rows), S.ACTS_MAX)
            for what, href, _name in rows:
                self.assertTrue(href.startswith("/") and len(what) <= 110, what)

    def test_the_update_notice_is_closed_with_nothing_to_press(self):
        """1.2.10 (backlog 115): an open amber card pushed the news down after every update, asking for nothing"""
        names = ["audit", "fleet", "scorecard"]
        au = {"version": "1.1.3", "plan": False, "old": 3, "new": [], "old_jobs": [[n, "update"] for n in names]}

        def fold(**kw):
            h = S.after_update_html(dict(au, **kw), jobs={})
            self.assertTrue(h.startswith("<details class='sc oldfold' id=after-update><summary><b>Updated to 1.1.3</b>"), h[:200])
            self.assertIn(S.UPDATE_RUN_LABEL, h)                # the list and its button are inside
            self.assertNotIn("small pri", h)
            return text(h[:h.index("</summary>")])
        self.assertIn("3 checks run again by themselves. Nothing to press here.", fold(due=names))
        self.assertIn("3 checks run again at their next time on Tasks. Nothing to press here.", fold(due=[]))
        self.assertIn("3 checks run again, some at their next time on Tasks.", fold(due=["audit"]))
        self.assertIn("3 checks run again by themselves, then a plan.", fold(due=names, plan=True, coming=True))
        for kw in ({"plan": True}, {"plan": True, "coming": True, "planned": 4}):          # a plan or an Apply waits
            h = S.after_update_html(dict(au, due=names, **kw), jobs={})
            self.assertTrue(h.startswith("<section class='warn afterup' id=after-update>"), h[:200])
            self.assertIn("href='/changes'", h)

    def test_the_older_lists_line(self):
        names = ("import-check", "audit", "upgrade-report", "hdr-audit", "group-audit")
        tf = {"import": 5, "misscored": 5, "loops": 18, "hdr": 3, "norms": 4}

        def line(**kw):
            jobs = {n: dict({"rc": 0, "old": True, "summary": "x", "enabled": True, "run_now": True}, **kw) for n in names}
            return text(S.needs_you_html({"jobs": jobs, "to_fix": tf}))
        self.assertNotIn("themselves", line())
        self.assertIn("counted once their checks run again", line())
        self.assertIn("checked again by themselves, then counted", line(due_again=True))
        self.assertIn("checked again by themselves, then counted", line(queued=True))


class AnUpdatesChanges(C.ServiceBase):
    """1.1.6 (C8-2, S2-1, S3-1, S3-2, S3-4, S5-3): an update's own changes, not applied yet, on every page: amber, the
    version named, the first step first, both locks said. arrtool proves it (test_file_marker_gate.AnUpdateIsSaid); the
    service reads its line"""
    SAID = "Optimizearr 9.9.9 has 42 changes to apply in 7 libraries"
    VERIFY = ["  wait  radarr: live differs from desired (6 change(s)); only this version's own changes, run plan + apply",
              f"VERIFY WAITING - the sweep is locked until you apply: {SAID}. Next: plan, then apply"]
    DRIFT = ["  by library: radarr waits for Apply", f"DRIFT WAITING - nobody edited anything: {SAID}. Next: plan, then apply"]

    def updated(self):
        svc = self.service(jobs={"sweep": {"enabled": True}, "verify": {"at": "03:30"}, "drift": {"every_hours": 6},
                                 "queue-clean": {"enabled": True, "apply": True}})
        svc.run_job("verify")
        self.assertIsNone(svc.queue_apply_hold())
        self.run_both(svc)
        return svc

    def run_both(self, svc):
        self.runner.rcs.update(verify=1, drift=1)
        self.runner.lines = {"verify": self.VERIFY, "drift": self.DRIFT}
        for n in ("verify", "drift"):
            self.clock.advance(hours=1)
            svc.run_job(n)
        svc._sweep_maybe_start(self.clock())

    @staticmethod
    def words(h):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))

    @staticmethod
    def broken(svc):
        svc._broken_now_memo = None
        b = svc.broken_now()
        return b["red"], b["amber"]

    def test_one_alert_at_normal_level_and_no_open_problem(self):
        svc = self.updated()
        self.run_both(svc)
        self.assertEqual(self.sent, ["Optimizearr: This version has changes to apply"])      # once a version
        self.assertEqual(svc.alert_level(S.UPDATE_ALERT), "low")
        self.assertEqual(svc.problems, {})                                                   # no reminders
        self.runner.lines["verify"] = [x.replace("9.9.9", "9.9.10") for x in self.VERIFY]
        self.clock.advance(hours=30)
        svc.run_job("verify")
        self.assertEqual(len(self.sent), 2)

    def test_the_locks_hold_and_say_why(self):
        svc = self.updated()
        self.assertIsNone(svc.sweep["proc"])
        self.assertIn("Held until you apply this version's changes",
                      S.sweep_reason_words(svc.sweep["state"], svc.sweep["reason"])[1])
        self.assertEqual(svc.queue_apply_hold(), f"removals paused: {self.SAID}. Run plan on Changes, then press Apply. They "
                                                 "start again once the config check passes")
        self.assertEqual(svc.not_upgrade_libs(), {"radarr": "update"})

    def test_tasks_says_the_step_whole(self):                 # R4-6
        line = "VERIFY WAITING - Optimizearr 9.9.9 has 42 changes to apply in 7 libraries"
        self.assertEqual(S.setup_waiting(line), "update")
        self.assertIn("Run plan on Changes, then press Apply.</div>", S.job_result_html(line))

    def test_status_and_to_fix_say_it_once_in_amber(self):
        svc = self.updated()
        h = S.render(svc.status())
        red, amber = self.broken(svc)
        self.assertEqual((len(red), len(amber)), (0, 1))
        t = self.words(h)
        self.assertEqual(t.count("Optimizearr 9.9.9 has changes to apply"), 1)
        self.assertIn("nobody edited Radarr or Sonarr", t)
        self.assertIn("The upgrade search stays locked and queue removals stay paused", t)
        self.assertIn("action='/changes/plan'", h)
        self.assertNotIn("Config check failed", t)
        self.assertNotIn("Stopped itself", t)
        it, = [i for i in svc.fix_items() if i["area"] == "problem"]
        self.assertEqual(it["what"], "Optimizearr 9.9.9 has changes to apply")
        with mock.patch.object(S, "PLAN_READY_FN", lambda: True):                            # the plan is made: Apply is next
            self.assertIn("Read the plan on", self.words(S.render(svc.status())))
            self.assertNotIn("action='/changes/plan'", "".join(self.broken(svc)[1]))

    def test_a_pass_ends_it(self):
        svc = self.updated()
        self.runner.rcs, self.runner.lines = {}, {}
        self.clock.advance(hours=1)
        svc.run_job("verify")
        self.assertEqual(svc.problems_now(), {})
        self.assertIsNone(svc.queue_apply_hold())

    def test_setup_stays_done_and_about_keeps_the_time(self):
        svc = self.updated()
        st = svc.status()
        self.assertTrue(dict((k, ok) for k, ok, _ in st["checklist"])["VERIFY PASSED"])
        self.assertIn("id=setup-update", S.render_setup(st))
        about = self.words(S.render_about(st, {}))
        self.assertNotRegex(about, r"Last config check passed\s+never")
        self.assertIn(self.SAID, about)
        # a check that failed: still set up, and About says it failed
        self.runner.lines["verify"] = ["  FAIL  radarr: live differs from desired (1 change(s)); run plan + apply first",
                                       "VERIFY FAILED - the sweep stays locked."]
        svc.run_job("verify")
        st = svc.status()
        self.assertTrue(dict((k, ok) for k, ok, _ in st["checklist"])["VERIFY PASSED"])
        self.assertNotIn("id=setup-update", S.render_setup(st))
        self.assertIn("the last one failed", self.words(S.render_about(st, {})))

    def test_tasks_shows_changes_to_apply_not_an_error(self):
        svc = self.updated()
        for n in ("verify", "drift"):
            kind, pill = S.job_pill(n, svc.jobs[n])
            self.assertEqual(kind, "findings")
            self.assertIn("p-find", pill)
            self.assertIn(">changes to apply<", pill)
            self.assertEqual(S.job_findings_link(n, kind, None, svc.jobs[n]["summary"]), "")
            self.assertFalse(svc.jobs[n].get("fails"))

    def test_a_hand_edit_stays_red_and_high(self):
        svc = self.updated()
        self.runner.lines = {"verify": ["  FAIL  radarr: live differs from desired (1 change(s)); run plan + apply first",
                                        "VERIFY FAILED - the sweep stays locked."],
                             "drift": ["DRIFT:", "  radarr: 1 difference(s) from desired state"]}
        for n in ("verify", "drift"):
            self.clock.advance(hours=1)
            svc.run_job(n)
        self.assertEqual(svc.alert_level("verify failed"), "high")
        self.assertIn("verify failed", svc.problems)
        self.assertNotIn(S.UPDATE_ALERT, svc.problems_now())
        red, amber = self.broken(svc)
        self.assertEqual((len(red), len(amber)), (1, 0))
        t = self.words("".join(red))
        self.assertIn("Run plan on Changes , then press Apply", t)                    # S3-1: no plan Apply would take
        hold = svc.queue_apply_hold()                                                # S2-1: the reason, not "no check yet"
        self.assertIn("removals paused: the last config check failed", hold)
        self.assertIn("radarr", hold)
        self.assertNotIn("no passing config check yet", hold)

    EDITS = ["  by library: radarr found edits, sonarr waits for Apply", "DRIFT:", "  radarr: 1 difference(s) from desired state"]

    def run_one(self, svc, name, rc, lines):
        self.runner.rcs[name], self.runner.lines = rc, dict(getattr(self.runner, "lines", None) or {}, **{name: lines})
        self.clock.advance(hours=1)
        svc.run_job(name)

    def test_the_check_for_edits_never_ends_a_failed_config_check(self):
        """R2-2: drift tests no release names, so it can't know that failure is over"""
        svc = self.service(jobs={"verify": {"at": "03:30"}, "drift": {"every_hours": 6}})
        self.run_one(svc, "verify", 1, ["  [FAIL] Movie.2020.1080p.BluRay.x264-DON", "VERIFY FAILED - the sweep stays locked."])
        self.run_one(svc, "drift", 1, self.DRIFT)
        self.assertIn("verify failed", svc.problems)
        self.assertEqual(self.sent, ["Optimizearr: Config check failed"])
        self.assertNotIn(S.UPDATE_ALERT, svc.problems_now())
        self.run_one(svc, "verify", 1, self.VERIFY)                  # its own check says it is over
        self.assertEqual(svc.problems, {})
        self.assertIn(S.UPDATE_ALERT, svc.problems_now())
        self.assertIn("Optimizearr: This version has changes to apply", self.sent)

    def test_edits_found_after_the_update_are_said_in_red(self):
        """R2-3: never "nobody edited Radarr or Sonarr" beside a newer check that found edits"""
        svc = self.updated()
        self.run_one(svc, "drift", 1, self.EDITS)
        self.assertNotIn(S.UPDATE_ALERT, svc.problems_now())
        red, amber = self.broken(svc)
        self.assertEqual((len(red), len(amber)), (1, 0))
        t = self.words(S.render(svc.status()))
        self.assertNotIn("nobody edited", t)
        self.assertIn("Edits in Radarr or Sonarr", self.words("".join(red)))
        self.assertIn("removals paused", svc.queue_apply_hold())
        ids = [(it["area"], it["id"]) for it in svc.fix_items()]     # counted once: by its area's rows
        self.assertTrue([a for a, _i in ids if a == "drift"], ids)
        self.assertFalse([i for _a, i in ids if S.EDITS_ALERT in i], ids)
        self.assertEqual(svc.problems, {})                           # the row follows the checks: nothing to close
        self.run_one(svc, "drift", 1, self.DRIFT)                    # put back by hand: only the update again
        self.assertEqual(list(svc.problems_now()), [S.UPDATE_ALERT])
        self.run_one(svc, "drift", 1, ["DRIFT:", "  radarr: not reachable"])      # no answer is no edit
        self.assertEqual(list(svc.problems_now()), [S.UPDATE_ALERT])

    def test_the_removals_really_wait_when_the_check_for_edits_finds_the_update_first(self):
        """R2-4: the last config check, from before the update, still says passed"""
        svc = self.service(jobs={"verify": {"at": "03:30"}, "drift": {"every_hours": 6}, "queue-clean": {"enabled": True, "apply": True}})
        self.run_one(svc, "verify", 0, ["VERIFY PASSED"])
        self.assertIsNone(svc.queue_apply_hold())
        self.run_one(svc, "drift", 1, self.DRIFT)
        self.assertIn("queue removals stay paused", self.words(S.render(svc.status())))
        self.assertIn(f"removals paused: {self.SAID}", svc.queue_apply_hold())
        self.run_one(svc, "verify", 0, ["VERIFY PASSED"])            # after the Apply
        self.assertIsNone(svc.queue_apply_hold())
        self.assertEqual(svc.problems_now(), {})

    def test_the_removals_stay_paused_until_a_check_passes(self):
        """the check for edits found the update first; what it finds later (an edit, a library that is away, no result at
        all) says nothing about the Apply, so the hold stays"""
        svc = self.service(jobs={"verify": {"at": "03:30"}, "drift": {"every_hours": 6}, "queue-clean": {"enabled": True, "apply": True}})
        self.run_one(svc, "verify", 0, ["VERIFY PASSED"])
        self.run_one(svc, "drift", 1, self.DRIFT)
        away = ["DRIFT:", "  radarr: not reachable"]
        for rc, lines, key in ((1, self.EDITS, S.EDITS_ALERT), (1, away, S.UPDATE_ALERT), (99, ["no result"], S.UPDATE_ALERT),
                               (1, self.EDITS, S.EDITS_ALERT)):
            self.run_one(svc, "drift", rc, lines)
            self.assertIn("removals paused", str(svc.queue_apply_hold()), lines)
            rows = svc.problems_now()
            self.assertIn(key, rows, lines)
            self.assertEqual(len({S.EDITS_ALERT, S.UPDATE_ALERT} & set(rows)), 1, lines)     # one of the two, never both
        self.run_one(svc, "drift", 0, ["no drift"])                  # applied, and nothing differs
        self.assertIsNone(svc.queue_apply_hold())
        self.run_one(svc, "drift", 1, self.DRIFT)
        self.run_one(svc, "verify", 0, ["VERIFY PASSED"])
        self.run_one(svc, "drift", 1, self.EDITS)                    # an edit after the Apply: no update waits any more
        self.assertIsNone(svc._update_line())
        self.assertNotIn(S.EDITS_ALERT, svc.problems_now())

    def test_no_check_ever_passed_keeps_its_own_words(self):
        svc = self.service(jobs={"queue-clean": {"enabled": True, "apply": True}})
        self.assertIn("no passing config check yet", svc.queue_apply_hold())


class LastNight(C.ServiceBase):
    """STATUS-2"""
    NOON = datetime.datetime(2026, 12, 22, 13, 0)

    def runs(self, every, hours, bad=(), kind="ok"):
        """a job's (night, dots) after running every `every` minutes for `hours` hours from 20:00"""
        night, dots, t0 = None, [], datetime.datetime(2026, 12, 21, 20, 0)
        for i in range(int(hours * 60 / every)):
            t = t0 + datetime.timedelta(minutes=every * i)
            run = {"at": t.isoformat(timespec="seconds"), "rc": 2 if i in bad else 0, "kind": "failed" if i in bad else kind}
            night = S.night_add(night, run, dots)
            dots = (dots + [run])[-S.JOB_RUNS_KEPT:]
        return {"night": night, "runs": dots, "last": dots[-1]["at"], "summary": "ok"}

    def test_a_failed_hourly_run_is_still_there_at_lunch(self):
        rows, _a, _b = S.fold_night_runs(S.overnight_events([], {"plex-addedat": self.runs(60, 17, bad=(9,))}, [], self.NOON))
        self.assertEqual([(r["bad"], r["at"]) for r in rows if r["bad"]], [(True, "2026-12-22T05:00:00")])
        ok = [r for r in rows if not r["bad"]]
        self.assertEqual(len(ok), 1)
        self.assertIn(": 12 runs worked", ok[0]["what"])                     # 20:00 to 08:00 is 13, one failed
        self.assertEqual(ok[0]["result"], "last 08:00")
        h = S.render_history([], "overnight", overnight=(rows, _a, _b))
        self.assertIn("failed (exit 2)", h)

    def test_a_job_every_15_minutes_is_listed_the_next_evening(self):
        rows, _a, _b = S.overnight_events([], {"mover-pause": self.runs(15, 26)}, [],
                                          datetime.datetime(2026, 12, 22, 22, 0))
        self.assertEqual([r["what"].split(": ")[1] for r in rows], ["49 runs, all worked"])

    def test_bounded(self):
        n = 5 * 24 * 12
        j = self.runs(5, 24 * 5, bad=range(n))
        self.assertEqual(len(j["night"]), S.NIGHTS_KEPT)
        for rec in j["night"].values():
            self.assertLessEqual(len(rec["failed"]), S.NIGHT_FAILED_KEPT)
        self.assertLess(len(json.dumps(j["night"])), 4000)
        rows, _a, _b = S.overnight_events([], {"audit": j}, [], datetime.datetime(2026, 12, 26, 13, 0))
        self.assertEqual(len(rows), S.NIGHT_FAILED_KEPT)
        self.assertIn(f"and {145 - S.NIGHT_FAILED_KEPT} earlier runs failed too", rows[-1]["what"])

    def test_day_runs_and_odd_state(self):
        self.assertEqual(S.night_add(None, {"at": "2026-12-22T12:00:00", "kind": "ok"}), {})
        self.assertIsNone(S.night_of("2026-12-22T08:01:00"))
        self.assertEqual(S.night_of("2026-12-22T08:00:00"), "2026-12-21")
        self.assertEqual(S.night_of("2026-12-22T20:00:00"), "2026-12-22")
        for odd in (5, {"2026-12-21": 3}, {"2026-12-21": {"n": {"ok": 4}, "failed": []}}):
            self.assertEqual(S.night_add(odd, {"at": "2026-12-21T23:00:00", "kind": "ok"}),
                             {"2026-12-21": {"n": {"ok": [1, "2026-12-21T23:00:00"]}, "failed": []}})
            S.overnight_events([], {"audit": {"night": odd}}, [], self.NOON)

    def test_the_runs_before_the_first_record_count(self):
        dots = [{"at": f"2026-12-21T2{h}:00:00", "rc": 0, "kind": "ok"} for h in (0, 1, 2)]
        n = S.night_add(None, {"at": "2026-12-21T23:00:00", "rc": 0, "kind": "ok"}, dots)
        self.assertEqual(n["2026-12-21"]["n"]["ok"][0], 4)

    def test_a_run_keeps_it_and_the_job_view_leaves_it_out(self):
        svc = self.service(jobs={})
        svc.clock = lambda: datetime.datetime(2026, 12, 21, 23, 30)
        svc.run_job("audit")
        self.assertIn("2026-12-21", svc.jobs["audit"]["night"])
        self.assertNotIn("night", svc.status()["jobs"]["audit"])


class Weekly(C.ServiceBase):
    """STATUS-3, STATUS-4"""

    def test_since_last_week_is_against_the_number_its_page_shows(self):
        svc = self.service(jobs={})
        now = datetime.datetime(2026, 12, 22, 14, 0)                       # a Tuesday
        d = os.path.join(self.cfg["state_dir"], "history")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "2026-12.jsonl"), "w") as fh:
            for day, cut in ((14, 730), (15, 721), (18, 790), (20, 823), (22, 807)):
                fh.write(json.dumps(hist_line("radarr", f"2026-12-{day}T03:00:00", 60, 40, 3, cut, 5e12)) + "\n")
        v = svc.weekly_data(now)["libraries"]["radarr"]
        before = svc.weekly_past(1, now)["libraries"]["radarr"]
        self.assertEqual((v["cutoff_now"], v["cutoff_7d"], before["cutoff_now"]), (807, 823, 823))
        self.assertIsNone(v["cutoff_eta_days"])                            # up over 7 days: no pace to clear at
        self.assertIn("\u221216 since last week", text(S.render_weekly(svc.weekly_data(now))))

    def test_old_problem_lists_say_so_everywhere(self):
        svc = self.service(jobs={})
        fixc = {"loops": 10, "language": 3, "hdr": 2}
        old = ("upgrade-report", S.fix_check_job("language", lambda n: {}))
        with mock.patch.object(type(svc), "fix_counts", lambda self_, items=None: dict(fixc)), \
                mock.patch.object(type(svc), "problem_split_now", lambda self_: None), \
                mock.patch.object(type(svc), "result_is_old", lambda self_, n: n in old):
            w = svc.weekly_data()
        for a in ("loops", "language"):
            self.assertIn(f"{S.FIX_AREAS[a]}: {fixc[a]} (from before the update, not counted)", w["needs_you"])
        self.assertEqual(w["needs_split"]["problems"], 0)
        self.assertIn("0 problems", text(S.render_weekly(dict(
            w, needs_split=None, libraries={"radarr": {"x265_now": 50.0, "cutoff_now": 3, "files": 9}}))))
        self.assertNotIn("Problems 13", svc.weekly_message(w)[1])


class DecideLine(unittest.TestCase):
    """STATUS-5"""
    COUNTS = {"newgroups": 2, "hdr": 1, "held": 1, "storage": 3}

    def test_the_lists_are_named_and_linked(self):
        h = S.fix_decide_line(self.COUNTS, old=("newgroups",))
        self.assertIn("<b>3 lists to decide</b>", h)
        for a, t in (("hdr", "suggestions"), ("held", "suggestions"), ("storage", "storage")):
            self.assertIn(f"<a href='/fix?tab={t}&amp;at={a}#{a}'>{S._e(S.FIX_AREAS[a])}</a>", h)
        self.assertNotIn("at=newgroups", h)

    def test_old_lists_come_after_the_counted_ones(self):
        for tab, areas in (("suggestions", ("newgroups", "hdr", "held")), ("problems", ("queue", "loops", "language")),
                           ("storage", S.FIX_TABS["storage"][1])):
            counts = {a: 5 for a in areas}
            first = sorted(areas, key=lambda a: S.fix_area_rank(tab, a, counts))[0]
            self.assertEqual(sorted(areas, key=lambda a: S.fix_area_rank(tab, a, counts, (first,)))[-1], first, tab)

    def test_old_lists_start_closed(self):
        def row(area, i):
            return {"id": f"{area}:{i}", "area": area, "what": f"Made Up {i}", "detail": "d", "fix": "f", "library": "radarr",
                    "ignored": False}
        job = S.fix_check_job("newgroups", lambda n: {})
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"old": n == job, "rc": 0}):
            h = S.render_fix([row("newgroups", 1), row("hdr", 2)], tab="suggestions")
        self.assertRegex(h, r"id='hdr'><details open>")
        self.assertRegex(h, r"id='newgroups'><details><summary>")
        self.assertLess(h.index("id='hdr'"), h.index("id='newgroups'"))


class TasksAndTiles(unittest.TestCase):
    """STATUS-6, PHONE-8, STATUS-7, STATUS-9"""

    def test_a_long_list_is_one_closed_fold_after_the_buttons(self):
        olds = [(n, "update") for n in S.JOB_ORDER[:9]]
        h = S.run_all_row({"old": 9, "checks": 12, "old_jobs": olds})
        self.assertLess(h.index("Run all out of date (9)"), h.index("<details>"))
        self.assertEqual(h.count("from before the update"), 1)
        self.assertIn("The 9 checks <span class=mut>out of date: from before the update</span></summary>", h)
        mixed = S.run_all_row({"old": 9, "checks": 12, "old_jobs": olds[:8] + [(olds[8][0], "apply")]})
        self.assertIn("<summary>The 9 checks</summary>", mixed)
        self.assertIn("out of date: from before the last Apply", mixed)

    def test_the_jobs_card_links_a_long_list(self):
        jobs = {n: {"rc": 0, "enabled": True, "old": True, "ood": "update", "summary": "ok", "last": "2026-12-22T03:00:00"}
                for n in S.RUN_NOW[:8]}
        h = S.render_jobs(jobs, "2026-12-22T12:00:00", log_links=True, old_n=8, view=("", "", ""))
        self.assertIn("8 out of date, of the 8 jobs on: <a href='/system/tasks?show=ood#jobs'>show them</a>.", sentence(h))

    def test_apps_tile_goes_where_its_number_is(self):
        def href(probs):
            fl = {"rows": [{"instance": a[2:], "app": "radarr", "version": "5", "health_errors": [], "health_warnings": 1,
                            "danger": 0, "warn": 0, "warn_msgs": [], "warn_checks": []} for a, _ in probs],
                  "unreachable": [], "prowlarr": None, "cloudflare": None}
            h = S.status_tiles({"fleet": fl, "apps_look": (probs, False, 0), "jobs": {}, "strip": {}})
            return re.search(r"<a class='tile warn' href='(/apps[^']*)'", h).group(1)
        self.assertEqual(href([("i-films", "films: 1 warning")]), "/apps?open=films#i-films")
        self.assertEqual(href([("i-films", "films: 1 warning"), ("i-shows", "shows: 1 warning")]), "/apps#look")


class LogsAgreeWithTasks(R.Base):
    """STATUS-9"""

    def test_out_of_date_not_findings(self):
        d = os.path.join(self.cfg["state_dir"], "logs")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "media-check.log"), "w") as fh:
            fh.write("x\n")
        self.svc.jobs["media-check"] = {"last": "2026-12-01T03:00:00", "rc": 1, "ver": "1.1.2",
                                      "summary": S.REPORT_HEADS["media-check"] + " 3 files"}
        self.svc.ver_changed_at = "2026-12-02T03:00:00"
        view = self.svc.job_runs()
        self.assertEqual(S.job_pill("media-check", view["media-check"])[0], "old")
        self.assertIn("out of date</span>", S.render_logs(self.cfg["state_dir"], jobs=view))
        self.assertIn("jobs=self.service.mark_counted(self.service.job_runs())", _testenv.getsource(S.Handler))


class ProwlarrNotes(unittest.TestCase):
    """STATUS-8, STATUS-10, APPS-7"""

    def rep(self, *health):
        return {"at": "2026-12-22T12:00:00", "instances": {}, "prowlarr": {"health": list(health), "findings": []}}

    def test_an_update_that_is_out_is_a_note(self):
        h = {"source": "UpdateCheck", "type": "warning", "message": "New update is available: v9.9.9"}
        rep = self.rep(h)
        row = S.prowlarr_display_rows(rep["prowlarr"])[0]
        self.assertEqual((row["sev"], row["check"]), ("info", "an update is available"))
        self.assertNotIn("can't", row["means"])
        self.assertEqual(S._fleet_problems(rep, {}), [])
        bad = S.prowlarr_display_rows(self.rep(dict(h, type="error", message="Cannot install update"))["prowlarr"])[0]
        self.assertEqual((bad["sev"], bad["check"]), ("error", "an update can't be installed"))

    def test_the_filter_it_opens_on_says_what_it_hides(self):
        rep = self.rep({"source": "UpdateCheck", "type": "warning", "message": "New update is available: v9.9.9"},
                       {"source": "ProxyCheck", "type": "warning", "message": "no proxy"})
        h = S.render_fleet(rep)
        self.assertIn("1 note hidden: <a href='/apps?psev=all#prowlarr'>show it</a>", h)
        self.assertNotIn("v9.9.9", h)
        h = S.render_fleet(rep, view={"psev": "info"})
        self.assertIn("v9.9.9", h)
        self.assertNotIn("note hidden", h)

    def test_indexers_links_to_the_notes(self):
        c = {"off": 3, "nodef": 2, "low": []}
        for off_said in (False, True):
            self.assertIn("<a href='/apps?psev=info#prowlarr'>Apps</a>", S.indexers_lead_tail(c, off_said=off_said))


# ---- was test_live_review_core.py

IDX = ("radarr-kids: 3 of 5 indexers unavailable after failures (IndexA, IndexB, IndexC)")


PARITY = {"guard": "parity", "state": "wait", "detail": "parity check is running"}


def st_live_review_core(**kw):
    base = {"jobs": {"verify": {"enabled": True, "rc": 0, "run_now": True}}, "to_fix": {}, "pending_changes": 0,
            "problems": [], "fleet": None, "sweep": {}, "strip": {}, "now": "2026-12-21T00:10:00",
            "verify_passed": "2026-12-20T03:30:00"}
    base.update(kw)
    return base


def both():
    """the live case: the search's own line names the indexers, Status' reading of parity says wait too"""
    return st_live_review_core(sweep={"enabled": True, "state": "waiting", "reason": IDX, "waiting_on": S.guard_of(IDX),
                     "waiting_since": "2026-12-21T00:08:00"}, guards=[PARITY])


class OneSearchState(unittest.TestCase):
    def test_indexer_reason_is_its_own_check_never_cut(self):
        self.assertEqual(S.guard_of(IDX), "indexers")
        self.assertEqual(S.guard_of("cannot read radarr indexers (timeout)"), "indexers")
        self.assertEqual(S.guard_of("parity: parity check is running"), "parity")
        long_ = "some new check nobody named yet says the library is not ready"
        self.assertTrue(long_.startswith(S.guard_of(long_)) and not S.guard_of(long_).endswith(" "))
        self.assertEqual(len(S.guard_of(long_).split()), len(S.guard_of(long_)[:40].split()))

    def test_every_check_that_says_wait_is_named_once_own_first(self):
        wl = S.sweep_wait_list(both())
        self.assertEqual([k for k, _t, _s in wl], ["indexers", "parity"])
        self.assertIn("(IndexA, IndexB, IndexC)", wl[0][1])
        self.assertEqual(wl[0][2], "radarr-kids's indexers")
        sn = S.sweep_now(both())
        said = " ".join(sn["reasons"])
        self.assertIn("3 of 5 indexers unavailable after failures", said)
        self.assertIn("It also waits on: parity check is running.", said)
        self.assertEqual(sn["wait_sub"], "on radarr-kids's indexers +1 more")
        # the same check read twice (the search's own line and Status' reading) is one
        s2 = st_live_review_core(sweep={"enabled": True, "state": "waiting", "reason": "parity: parity check is running",
                       "waiting_on": "parity"}, guards=[PARITY])
        self.assertEqual(len(S.sweep_wait_list(s2)), 1)

    def test_tile_line_and_safety_table_agree(self):
        s = both()
        tiles = "".join(S.status_tiles(s))
        self.assertIn("<b>waiting</b><span>on radarr-kids&#x27;s indexers +1 more</span>", tiles)
        self.assertNotIn("indexers un<", tiles)
        page = S.render(s)
        self.assertIn("parity check is running", page)
        self.assertIn("3 of 5 indexers unavailable after failures", page)
        self.assertEqual(page.count("id=swnow"), 1)
        table = S.render_safety([PARITY], s["sweep"])
        self.assertIn("<td>indexers</td>", table)                    # a row of its own, its reason whole
        self.assertIn("(IndexA, IndexB, IndexC)", table)
        self.assertIn("upgrade search waiting on radarr-kids&#x27;s indexers since", table)
        self.assertNotIn("indexers un ", table)

    def test_a_check_not_set_up_is_named_once(self):
        h = S.render_safety([], {"waiting_on": True, "waiting_since": "2026-12-20T10:00:00", "reason":
                                 "mover: cannot check the mover (no path set): connection.mover_pid is not set"})
        self.assertIn("upgrade search waiting on the mover check since", h)
        self.assertNotIn("waiting on waiting", h)

    def test_never_searching_while_a_check_says_wait(self):
        s = st_live_review_core(sweep={"enabled": True, "state": "running", "reason": ""}, guards=[PARITY],
               sweep_day={"searches": 49})
        sn = S.sweep_now(s)
        self.assertEqual(sn["word"], "waiting on a safety check")
        self.assertTrue(sn["by_itself"])
        self.assertEqual(sn["plain"], "Waiting on the parity check: parity check is running.")
        tiles = "".join(S.status_tiles(s))
        self.assertIn("<b>waiting</b><span>on parity</span>", tiles)
        self.assertNotIn("searching", tiles)
        self.assertIn("The upgrade search is waiting: parity check is running.", S.render(s))
        self.assertIn("Waiting on the parity check", S.search_summary_html(s, {}))
        self.assertIn("Waiting on the parity check", S.render_sweep_task(s))
        # nothing says wait: searching, as before
        s0 = st_live_review_core(sweep={"enabled": True, "state": "running", "reason": ""}, guards=[], sweep_day={"searches": 49})
        self.assertEqual(S.sweep_now(s0)["word"], "searching")

    def test_a_held_wait_names_each_check_once(self):
        s = both()
        s["verify_stale"] = ["tool"]
        sn = S.sweep_now(s)
        said = " ".join(sn["reasons"])
        self.assertEqual(sn["shown"], "held")
        self.assertEqual(said.count("3 of 5 indexers"), 1)
        self.assertIn("It is also waiting on: parity check is running.", said)

    def test_setup_and_general_name_the_same_reasons(self):
        s = both()
        self.assertEqual(S.setup_wait_words(s, [PARITY]),
                         ["radarr-kids: 3 of 5 indexers unavailable after failures (IndexA, IndexB, IndexC)",
                          "parity check is running"])
        h = S.sweep_waits_now_html({"sweep_waits": [t for _k, t, _s in S.sweep_wait_list(s)]})
        self.assertIn("The upgrade search waits now on: radarr-kids: 3 of 5", h)
        self.assertIn(" · parity check is running.", h)                 # one fact apart, never "; " (semicolon walls)
        self.assertEqual(S.sweep_waits_now_html({}), "")


class DiskClearIsParity(unittest.TestCase):
    """live re-check 2026-12-21: with parity and free disk space both holding the search, the parity guard's reading
    "disk clear is running …" was put down to the free disk space check (it starts with "disk "): Tasks named free
    disk space, Status parity, Setup said the reason twice and the library's Upgrade search headline blamed free disk
    space. Each check is named with its own reason on every page"""
    CLEAR = "disk clear is running (a new disk is being cleared)"
    DISK = {"guard": "disk", "state": "wait", "detail": "disk /mnt/disk3 is 97% full (limit 95%)"}

    def case(self):
        par = {"guard": "parity", "state": "wait", "detail": self.CLEAR}
        return st_live_review_core(sweep={"enabled": True, "state": "waiting", "reason": self.CLEAR,
                         "waiting_on": S.guard_of(self.CLEAR), "waiting_since": "2026-12-21T00:08:00"},
                  guards=[par, self.DISK]), par

    def test_each_reading_is_its_own_check(self):
        for r in (self.CLEAR, "disk rebuild is running", "parity sync is running",
                  "parity sync or disk rebuild is running", "parity check is running", "parity: " + self.CLEAR):
            self.assertEqual(S.guard_of(r), "parity", r)
        self.assertEqual(S.guard_of(self.DISK["detail"]), "disk")
        self.assertEqual(S.guard_of("cannot read disk /mnt/x: gone"), "disk")
        self.assertEqual(S.guard_of("disk: disk /mnt/x is 99% full"), "disk")

    def test_every_page_names_parity_with_its_reason(self):
        s, par = self.case()
        word, plain, _d = S.sweep_reason_words("waiting", self.CLEAR)
        self.assertEqual(plain, "Waiting on the parity check: disk clear is running (a new disk is being cleared).")
        self.assertNotIn("free disk space", plain)
        sn = S.sweep_now(s)
        self.assertEqual(sn["wait_sub"], "on parity")
        self.assertEqual([k for k, _t, _s in sn["wait_list"]], ["parity"])
        for html in (S.render_sweep_task(s), S.search_summary_html(s, {}), "".join(S.status_tiles(s))):
            self.assertNotIn("free disk space check", html)
        self.assertIn("Waiting on the parity check", S.render_sweep_task(s))
        self.assertIn("Waiting on the parity check", S.search_summary_html(s, {}))
        self.assertIn("<b>waiting</b><span>on parity</span>", "".join(S.status_tiles(s)))

    def test_setup_says_each_reason_once(self):
        s, par = self.case()
        said = S.setup_wait_words(s, [par, self.DISK])
        self.assertEqual(said.count(self.CLEAR), 1)
        self.assertEqual(said, [self.CLEAR, self.DISK["detail"]])     # the full disk is named with its own reason


class OldPlanNote(unittest.TestCase):
    def test_an_old_plans_overlay_note_is_one_paragraph_without_the_file_name(self):
        # live re-check core-21: a plan made before the fix kept the old words, which the page split into bullets
        old = ("129 titles stay in the Keep/Efficient profile Sonarr has them in, though overlay.json doesn't list "
               "them: the overlay only adds. To move one back, set its profile in Sonarr, or list it under "
               "\"Standard\" in overlay.json.")
        items = S.plan_note_items([old])
        self.assertEqual(len(items), 1)
        h = S.plan_notes_html(items)
        self.assertNotIn("overlay.json", h)
        self.assertNotIn("fxlines", h)                      # never split into a list
        self.assertIn("129 titles stay in the Keep/Efficient profile Sonarr has them in because", h)
        self.assertIn("To move one back change its profile in Sonarr.", h)


class LatestImports(unittest.TestCase):
    def test_arrow_starts_the_target_line_and_the_legend_is_one_line(self):
        # live re-check core-17
        h = S.tier_move("x264 Tier 2", "x265 Tier 1")
        self.assertRegex(h, r"^<span class=tmove><span class='?[^>]*>.*?</span><span class=nw><span class=tarr "
                            r"aria-hidden=true>→</span>")
        self.assertTrue(h.endswith("</span></span></span>"))
        rows = [{"title": "T", "instance": "r", "date": "2026-12-21T03:00:00", "size_gb": 1.2, "size_delta_gb": -2.0,
                 "codec": "x265", "score": 1840, "score_delta": 90}]
        r = S.render_recent_upgrades(rows)
        key = r[r.index("<span class=sbkey>"):]
        key = key[:key.index("</span></span>") + 14]
        self.assertEqual(key.count("<span class=ln>"), 1)


class SidebarAndHeader(C.ServiceBase):
    def test_foot_and_pill_follow_the_last_reading(self):
        svc = self.service({"sweep": {"enabled": True}})
        svc.sweep.update(enabled=True, state="running", reason="")
        svc._guards_cache = (time.monotonic(), ([PARITY], None))
        self.assertEqual(svc.nav_foot_state()["sweep"], "waiting")
        self.assertNotEqual(svc._nav_state_build().get("running"), "upgrade search")
        # an old reading says nothing about now
        svc._guards_cache = (time.monotonic() - S.GUARDS_SIDEBAR_MAX_S - 5, ([PARITY], None))
        self.assertEqual(svc.nav_foot_state()["sweep"], "running")
        self.assertEqual(svc._nav_state_build().get("running"), "upgrade search")
        # a wait a stale config check holds is "held" there, as Status' tile says
        svc.sweep.update(state="waiting", reason="parity: parity check is running")
        svc.verify_stale = lambda: ("tool",)
        self.assertEqual(svc.nav_foot_state()["sweep"], "held")


class ChangesBadgeAndPage(unittest.TestCase):
    def test_a_step_is_a_mark_not_a_count(self):
        words = "1 step to do: the plan is out of date, so run plan and Apply"
        b = {"/changes": (1, "warn", words, "/changes")}
        sp = S.nav_badge_spec("/changes", None, b)
        self.assertEqual(sp["n"], "!")
        self.assertEqual(sp["w"], words)
        self.assertIn("<span aria-hidden=true>!</span>", S.nav_badge_html(sp))
        self.assertIn(">!</span>", S.nav_bar_badge_html(S.nav_bar_spec("/changes", None, b)))
        # staged changes stay a count
        b2 = {"/changes": (2, "warn", "2 changes staged, not applied yet", "/changes")}
        self.assertEqual(S.nav_badge_spec("/changes", None, b2)["n"], 2)

    def test_last_plan_is_never_ok_beside_out_of_date(self):
        pill = "<span class='pill p-warn'>out of date</span>"
        h = S.plan_result_html({"at": "2026-12-20T07:00:00", "rc": 0}, "", pill)
        self.assertNotIn(">ok<", h)
        self.assertIn("out of date", h)
        self.assertIn(">ok<", S.plan_result_html({"at": "2026-12-20T07:00:00", "rc": 0}, "",
                                                 "<span class='pill p-ok'>current</span>"))

    def test_apply_line_after_an_update_says_when_not_what_to_do_again(self):
        w = S.stale_after_update_words({"tool_moved": "Optimizearr's code changed (still version x)"},
                                       {"at": "2026-12-20T07:00:00", "rc": 0})
        self.assertIn("before Optimizearr&#x27;s code changed.", w)
        self.assertNotIn("run plan again", w)


class RecheckLine(unittest.TestCase):
    def test_the_row_names_its_own_check(self):
        st_ = {"state": "after", "job": "import-check", "ran": "2026-12-21T05:15:00"}
        # live review core-14: the check's name is the line's hover title (the visible line is short)
        self.assertIn("title='The audio language check, part of the Broken file check, ran again at 05:15",
                      S.recheck_fix_line(st_, "language"))
        self.assertIn("Broken file check ran again at 05:15", S.recheck_fix_line(st_, "import"))


class QueueAndImports(unittest.TestCase):
    def test_strikes_in_words(self):
        self.assertEqual(S.queue_wait_words("strike 7/3, 3/6 h"),
                         "7 strikes (limit 3 reached), stuck 3 of the 6 h it needs")
        self.assertEqual(S.queue_wait_words("strike 1/3, 0/0 h; active 0.2 d ago"),
                         "1 strike (limit 3), stuck 0 of the 0 h it needs; active 0.2 d ago")
        self.assertEqual(S.queue_wait_words(""), "")
        self.assertEqual(S.strike_count_words({"strikes": 7, "strikes_need": 3}), "7 <span class=mut>(limit 3)</span>")

    def test_release_names_break_at_dots(self):
        self.assertEqual(S.rel_wbr("A.B-C"), "A.<wbr>B-<wbr>C")
        self.assertNotIn("<script", S.rel_wbr("<script>.x"))

    def test_same_size_is_gray(self):
        self.assertEqual(S.size_delta_cls(-0.01), "mut")
        self.assertEqual(S.size_delta_cls(-2.0), "ok")
        self.assertEqual(S.size_delta_cls(2.0), "sgrow")


# ---- was test_live_review_core2.py

def src(name):
    with open(os.path.join(ROOT, "service_parts", name), encoding="utf-8") as f:
        return f.read()


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class BeforeNowOneNumberASide(unittest.TestCase):
    """core-5: both sides by this tool today; Radarr/Sonarr's score at the time is in the fold"""

    def test_the_arr_score_at_the_time_is_in_the_fold(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 1940,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        h = S.loop_pair_html(pick)
        pair, fold = h.split("<details", 1)
        self.assertIn("<b class=wnsc>2,000</b>", pair)
        self.assertNotIn("1,940 Radarr", pair)
        self.assertNotIn("at the time", pair)
        self.assertIn("Radarr/Sonarr scored the replaced copy 1,940 at the time", fold)

    def test_one_scorer_says_nothing_more(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 2000,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        self.assertNotIn("the replaced copy", S.loop_pair_html(pick))


class OneStageStyle(unittest.TestCase):
    """core-6: the Ladder link is outlined like every other Stage; the words name where each is staged"""

    def test_ladder_link_is_never_the_green_button(self):
        it = row("dict", "Fakers", None, stage={"action": "/changes/move", "fields": {"group": "Fakers", "tier": "lq"},
                                                "label": "Stage: block this group"})
        html = S.fix_actions(it)
        self.assertIn("class='btn' href='/ladder?group=Fakers&amp;tier=lq#lmove'", html)
        self.assertNotIn("pri", html.split("</a>", 1)[0])

    def test_what_to_do_names_the_ladder_and_why_trash_goes_elsewhere(self):
        s = src("02_service.py")
        self.assertNotIn("on the Dictionarry tab (then", s)
        self.assertIn("Stage the move on the Ladder", s)
        self.assertIn("it shows TRaSH's tier beside yours", s)


def css(name):
    with open(os.path.join(ROOT, "ui", "css", name), encoding="utf-8") as f:
        return f.read()


LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-documentaries": {"app": "radarr", "mode": "tiered"}}


def qrow(i, cat, **kw):
    return dict({"instance": "radarr-documentaries", "downloadId": f"D{i}", "queue_id": i, "movieId": i,
                 "title": f"Film {i}", "release": f"Film.{i}.1080p.x265-GRP", "protocol": "torrent", "category": cat,
                 "detail": "why"}, **kw)


def qrep(**kw):
    return dict({"at": "2026-12-09T03:00:00", "rows": [qrow(3, "stalled", act=True)], "normal": [], "delayed": [],
                 "grab_loops": []}, **kw)


class SuggestionsHead(unittest.TestCase):
    """core-7: no Review all for a tab over 100 rows; the closed lists under the chips are one short joined list"""

    def test_review_all_only_for_a_list_one_can_go_through(self):
        self.assertEqual(S.FIX_REVIEW_ALL_MAX, 100)
        self.assertIn("FIX_REVIEW_MIN <= tabs[tab] <= FIX_REVIEW_ALL_MAX", src("06_status_fix.py"))

    def test_closed_folds_are_short_rows(self):
        c = css("83-core-live2.css")
        self.assertIn("div.sidx~section.fold:has(>details:not([open])){padding-top:0;padding-bottom:0}", c)


class QueueRows(unittest.TestCase):
    """core-10: one action leads a row; core-11: a library breaks only after a dash, the client lists are one column"""

    def test_one_primary_the_rest_under_more(self):
        h = S.queue_act_cell(qrow(3, "stalled", act=True), LIBS, {}, "q3")
        lead, _, menu = h.partition("rmenu")
        self.assertIn(">Remove…</button>", lead)
        self.assertNotIn("keep the torrent", lead)
        self.assertIn("keep the torrent", menu)
        self.assertIn("Remove and blocklist…", menu)

    def test_library_stays_whole_while_it_fits(self):
        h = S.render_queue(qrep(), "report only", "cmd", libs=LIBS)
        self.assertIn("class=qlib><div class=v>radarr-documentaries", h)
        self.assertIn("table td.qlib{overflow-wrap:normal!important", css("83-core-live2.css"))

    def test_client_lists_name_where_under_the_name(self):
        h = S.render_queue(qrep(qb_only=[{"name": "Quiet.Pines.2020", "category": "bravo", "state": "metaDL"}]),
                           "report only", "cmd", libs=LIBS)
        part = h.split("id='q-qb_only'", 1)[1].split("</table>", 1)[0]
        self.assertIn("<div class='mut qwhere'>category bravo</div>", part)
        self.assertIn("Fetching its metadata", part)
        self.assertEqual(part.count("<th"), 3)


class ToFixRows(unittest.TestCase):
    """core-14: the text takes the spare width, the buttons keep their order when they wrap; core-15: one tab bar"""

    def test_row_css(self):
        c = css("83-core-live2.css")
        self.assertIn("table.fixt td.act.fx div.acts{flex-wrap:wrap-reverse}", c)
        self.assertIn("tr>td:not(.pk):not(.act):not([colspan]){width:100%}", c)

    def test_footer_names_what_it_leaves_out(self):
        rows = [{"area": "dubbed", "ignored": False}] * 3 + [{"area": "dubbed", "ignored": False, "info": True}] * 2 \
            + [{"area": "dubbed", "ignored": False, "staged": True}]
        w = S.fix_more_todo(rows[:1], rows, "/fix?area=dubbed")
        self.assertIn("Showing 1 of 3 to do (+1 staged, 2 notes)", w)
        self.assertEqual(S.head_n(rows), "3 to do, 1 staged, 2 notes")

    def test_every_tab_always(self):
        h = S.render_fix([])
        for t in ("problems", "suggestions", "storage", S.FIX_NEW_TAB):
            self.assertIn(f"href='/fix?tab={t}'", h)


class LatestImportsArrow(unittest.TestCase):
    """core-17: "x264 → x265" stays on one line"""

    def test_codec_change_never_breaks(self):
        h = S.render_recent_upgrades([{"title": "Film", "instance": "radarr", "date": "2026-12-20T03:00:00",
                                       "codec": "x265", "old_codec": "x264", "size_gb": 4.0, "score": 10}])
        self.assertIn("<span class=cdchg>x264 → x265</span>", h)
        self.assertIn("span.cdchg{white-space:nowrap}", css("83-core-live2.css"))


class UndoList(unittest.TestCase):
    """core-19: a Type filter (a GET, reads only), and one Undo this Apply… for an Apply of many libraries"""

    ROWS = [{"at": "2026-12-20T03:00:00", "kind": "Run", "what": "Upgrade search", "undo": "x", "has": False},
            {"at": "2026-12-19T03:00:00", "kind": "Config save", "what": "Settings saved", "undo": "<button>Roll "
             "back…</button>", "has": True},
            {"at": "2026-12-18T03:00:00", "kind": "Apply", "what": "Apply: 98 changes", "undo": "y", "has": True}]

    def test_type_filter(self):
        h = S.render_undo_list(self.ROWS)
        self.assertIn("aria-label='Type'", h)
        self.assertIn("href='/undo?type=config'>Config saves <b>1</b></a>", h)
        h = S.render_undo_list(self.ROWS, kind="apply")
        self.assertIn("Apply: 98 changes", h)
        self.assertNotIn("Settings saved", h)
        self.assertIn("href='/undo?type=apply' aria-current=page", h)
        # anything else shows every row
        self.assertIn("Settings saved", S.render_undo_list(self.ROWS, kind="x'><script>"))

    def test_one_apply_button_that_opens_the_library_picker(self):
        # the owner's approval of 2026-12-21: one Undo this Apply… a row; the library is picked on /undo/apply
        h = S.undo_apply_buttons("pre-apply-20261218-030000", ["radarr", "sonarr", "radarr-kids"])
        self.assertTrue(h.startswith("<a class='btn sm undopick' href='/undo/apply?backup=pre-apply-20261218-030000'>"
                                     "Undo this Apply…</a>"), h[:160])
        self.assertEqual(h.count("Undo this Apply"), 1)
        self.assertNotIn("<form", h)
        one = S.undo_apply_buttons("pre-apply-20261218-030000", ["radarr"])
        self.assertIn(f"action='{S.RESTORE_POST}'", one)


class OneBarAndBanner(unittest.TestCase):
    """core-20: one-line select bar and one chevron; core-21: no empty strip under Changes' banner"""

    def test_css(self):
        c = css("83-core-live2.css")
        self.assertIn("form.bulk.stick span.bsall{order:-2;margin:0}", c)
        self.assertIn("div.filed p.fsum a::before{content:''", c)
        self.assertIn("section.applysum>h2.answer:only-child{margin-bottom:-14px;border-bottom:0}", c)


class SearchHeldWords(unittest.TestCase):
    """/search: the held search's What to do for a score difference is two short sentences (a wall before)"""

    def test_short(self):
        _, p = S.held_todo("verify failed (VERIFY FAILED: 2 formats)")
        self.assertIn("Radarr/Sonarr's formats or scores differ from your config.", p)
        import re
        self.assertLess(len(re.sub(r"<[^>]+>", "", p)), 220)


# ---- was test_live_review_core3.py

CSS3 = _testenv.read(os.path.join(os.path.dirname(HERE), "ui", "css", "84-core-live3.css"))


def section(h, area):
    s = h[h.index(f"id='{area}'"):]
    return s[:s.index("</section>")]


def ago(minutes):
    return (datetime.datetime.now() - datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")


class AudioLanguageCounts(unittest.TestCase):
    """core-4: 3 season rows, one 25-title row and one more: the heading, the bar and the group say one number"""
    ROWS = ([row_row("language", f"Season {i}", fix="Season advice.") for i in range(3)]
            + [row_row("language", "25 titles", fix="Whole-library advice."), row_row("language", "Other", fix="Other.")])

    def test_a_tab_never_cuts_one_row(self):
        s = section(S.render_fix(self.ROWS, tab="problems"), "language")
        self.assertIn("<span class=mut>(5)</span>", s)
        self.assertEqual(s.count("<tr id='r-fix"), 5)
        self.assertNotIn("Showing 4 of 5", s)
        self.assertIn(">Select all 5 in this section</a>", s)
        self.assertIn(">Select these 3 of 5</a>", s)
        self.assertNotIn("on this page", s)

    def test_a_longer_section_still_cuts(self):
        rows = self.ROWS + [row_row("language", "Sixth", fix="Other.")]
        s = section(S.render_fix(rows, tab="problems"), "language")
        self.assertEqual(s.count("<tr id='r-fix"), S.FIX_PREVIEW)
        self.assertIn(f"Showing {S.FIX_PREVIEW} of 6 to do", s)

    def test_an_area_page_keeps_its_group_words(self):
        s = section(S.render_fix(self.ROWS, area="language"), "language")
        self.assertIn(">Select these 3</a>", s)


class OneStageStyle_live_review_core3(unittest.TestCase):
    """core-6"""

    def test_every_overlay_stage_button_is_outlined(self):
        self.assertIn("84-core-live3.css", S.css_files())
        self.assertIn("div.ovb button:not([disabled]):not(.pri):not(.del):not(.danger){background:transparent;"
                      "color:var(--link);", CSS3)
        h = S.overlay_buttons({"radarr": ["Keep"]}, "radarr", 7, "Harbor Lights", 1999, only="Keep") \
            if hasattr(S, "overlay_buttons") else ""
        if h:
            self.assertIn("<div class=ovb>", h)


class ToFixJumpRow(unittest.TestCase):
    """core-7: the chips past FIX_CHIPS_SHOWN fold behind "+N more"; the Suggestions lead names no list"""
    AREAS = ("newgroups", "hdr", "search", "lqcand", "size", "tags", "subs")

    def test_more_chips_fold(self):
        h = S.render_fix([row_row(a, f"T{a}", None) for a in self.AREAS], tab="suggestions")
        box = re.search(r"<div class=sidx.*?</div>", h, re.S).group(0)
        shown, _, folded = box.partition("<details class=spm>")
        self.assertEqual(len(re.findall(r"<a class='sp'", shown)), S.FIX_CHIPS_SHOWN)
        self.assertEqual(len(re.findall(r"<a class='sp'", folded)), len(self.AREAS) - S.FIX_CHIPS_SHOWN)
        self.assertIn(f"+{len(self.AREAS) - S.FIX_CHIPS_SHOWN} more</span>", folded)
        self.assertTrue(box.endswith("<a class='sp top' href='#top'>Top ↑</a></div>"))

    def test_one_chip_is_never_folded_alone(self):
        items = [(f"#a{i}", f"A{i}", i, False, False) for i in range(5)]
        self.assertNotIn("details", S.section_index(items[:4], more=items[4:]))
        self.assertIn("<details class=spm>", S.section_index(items[:3], more=items[3:]))

    def test_the_lead_says_the_count_only(self):
        lead = S.fix_tab_lead("suggestions", {"hdr": 5, "newgroups": 4}, S.FIX_TABS["suggestions"][1])
        self.assertIn("<b>9 suggestions</b>, none of them urgent.</span>", lead)
        self.assertNotIn("4K HDR", lead)

    def test_the_css(self):
        self.assertIn("div.sidx details.spm{display:contents}", CSS3)


class ChangesSaysItOnce(unittest.TestCase):
    """core-8, mobile-10: out of date in the stepper card with one Run plan again; the plan's line "(now out of
    date)"; the Apply's line without a second pill; an applied plan folded for reference"""

    def stale(self, applied=True):
        at = ago(120)
        pl = {"at": at, "rc": 0, "edits": [], "tool_moved": "Optimizearr was updated (1.1.1 → 1.1.2)", "stale": True}
        ap = {"at": ago(110), "rc": 0, "verify_rc": 0, "plan": at if applied else ago(300), "summary": "Done."}
        return changes_cs(plan=pl, apply=ap, plan_details={"libraries": [PLAN_LIB], "deletes": [], "foreign": []},
                          apply_command=None)          # a plan another version made: never applied as it is

    def test_one_run_plan_again(self):
        h = S.render_changes(self.stale(), CHOICES)
        self.assertEqual(h.count(">Run plan again</button>"), 1)
        self.assertIn("<div class=stepact>", h.split(">Run plan again</button>")[0])
        self.assertIn("(now out of date)</span>", h)
        self.assertNotIn("<span class='pill p-warn'>out of date</span>", h)
        self.assertNotIn("<b>Out of date:</b>", h)

    def test_the_applied_plan_folds(self):
        h = S.render_changes(self.stale(), CHOICES)
        self.assertIn("<details class='old prevplan refplan'><summary class=mut>The applied plan, for reference", h)
        fold = h.split("refplan'>", 1)[1]
        self.assertLess(fold.index("planlib"), fold.index("</section>"))
        self.assertNotIn("refplan", S.render_changes(self.stale(applied=False), CHOICES))

    def test_plan_line(self):
        pill = "<span class='pill p-warn'>out of date</span>"
        h = S.plan_result_html({"at": "2026-12-20T07:00:00", "rc": 0}, "", pill)
        self.assertRegex(h, r"Last plan <time[^>]*>[^<]*</time> <span class=warn>\(now out of date\)</span></li>")
        self.assertNotIn(">ok<", h)

    def test_plan_and_apply_ages_share_one_clock(self):
        # an Apply time in UTC ("Z") reads as the same age as the page's other times (local_dt first)
        at = (datetime.datetime.utcnow() - datetime.timedelta(hours=17, minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        w = S.plan_applied_words({"libraries": [PLAN_LIB]}, {"at": at})
        self.assertIn("17 h ago", w)
        self.assertIn(S.rel_time(S.local_dt(at), datetime.datetime.now()), S.when_text(at))


class StillFoundLine(unittest.TestCase):
    """core-14"""

    def test_one_short_line_the_detail_on_hover(self):
        st = {"state": "after", "job": "import-check", "ran": "2026-12-21T05:15:00"}
        h = S.recheck_fix_line(st, "language")
        vis = re.sub(r"<[^>]+>", "", re.sub(r"title='[^']*'", "", h))
        self.assertEqual(vis, "Still found after the fix · rechecked 05:15")
        self.assertIn("title='The audio language check, part of the Broken file check, ran again at 05:15 and found "
                      "it again.'", h)


class AppsOneHistory(unittest.TestCase):
    """system-4, system-2"""

    def rep(self):
        import test_live_review_system_apps as A
        return A.rep()

    def test_one_change_history(self):
        sets_ = S.render_settings_changes({"at": "2026-12-21T04:50:00", "recent_days": 7, "instances": {
            "radarr": {"app": "radarr", "recent": [], "changes": []}}})
        self.assertTrue(sets_.startswith(S.APPS_SETTINGS_HEAD))
        h = S.render_fleet(self.rep(), None, {}, recent=[], extra=[sets_])
        self.assertEqual(h.count("id='changed'"), 1)
        self.assertNotIn("<section id=arr-settings>", h)
        hist = h.split("id='changed'", 1)[1].split("</section>", 1)[0]
        self.assertIn("<h2>Change history", hist)
        self.assertIn("<h3>Changed from this page", hist)
        self.assertIn("<h3 id=arr-settings>Changed in the apps", hist)

    def test_jump_row(self):
        h = S.render_fleet(self.rep(), None, {})
        box = re.search(r"<div class=sidx.*?</div>", h, re.S).group(0)
        self.assertIn(">Radarr and Sonarr <span class=c>3 libraries</span></a>", box)
        self.assertIn("Prowlarr <span class=c>1 warning</span>", box)
        self.assertIn(">Change history</a>", box)          # one reference section: never folded alone
        self.assertNotIn("details", box)
        self.assertEqual(h.count("class=sidx"), 1)
        body = "".join(S.fold_section(i, t, "", c) for i, t, c in (
            ("arrs", "Radarr and Sonarr libraries", 12), ("matrix", "Settings matrix", None),
            ("coverage", "4K and 1080p coverage", None), ("changed", "Change history", None)))
        box = S.apps_section_index(body, set(), {"libs": 10})
        shown, _, folded = box.partition("<details class=spm>")
        self.assertIn("<span class=c>12 libraries</span>", shown)
        self.assertEqual(re.findall(r"href=.#([a-z]+).", folded.split("</details>")[0]),
                         ["matrix", "coverage", "changed"])


class MismatchesActions(unittest.TestCase):
    def test_the_actions_column_fits_its_button(self):
        self.assertIn("@media (min-width:47.5625em) and (max-width:79.9375em){table:has(>colgroup.mmcols) col.mm-act{width:132px}}", CSS3)


class MergeFollowUps(unittest.TestCase):
    """after the 1.1.2 merges: the Queue quotes an arr's own words in 12px at 1280 and up, so they fit Why's three
    lines; To fix's old-list warning on Edits in Radarr or Sonarr is short (it sits in div.hold, out of the shared
    advice's allowance); Undo this search run's flash lists its skips and failures with " · ", not "; " """

    def test_queue_arr_quote_fits_three_lines_at_1280(self):
        self.assertIn("@media (min-width:80em){table:has(>colgroup.qcols) td div.qsaid{font-size:12px}}", CSS3)

    def test_old_drift_list_warning_is_two_short_sentences(self):
        why = S.OLD_RESULT_WHY["apply"]
        self.assertEqual(why.count(". "), 1)
        p = f"{S.OLD_RESULT_WORDS['apply']}: {why} Check again makes it anew."
        self.assertLessEqual(len(p), 200, p)            # the layout check's wall is 220 characters
        self.assertIn("It ran before the last Apply", why)

    def test_search_undo_flash_has_no_semicolon_list(self):
        import inspect
        src = inspect.getsource(S.Service.search_undo)
        self.assertNotIn('"; ".join', src)
        self.assertEqual(src.count('" · ".join'), 2)


class HiddenHealthRow(C.ServiceBase):
    def test_a_hidden_health_row_leaves_the_open_problem_said(self):
        """1.1.6 (P2-9): with every row that says it hidden, the open problem has its own row on Status and To fix"""
        svc = self.service(jobs={"fleet": {"at": "04:00"}})
        os.makedirs(svc.state_dir, exist_ok=True)
        with open(os.path.join(svc.state_dir, "fleet.json"), "w") as fh:
            json.dump({"at": "2026-12-04T11:00:00", "instances": {"radarr": {"app": "radarr", "health": [], "findings": [
                {"sev": "danger", "check": "root-folder", "msg": "/a not reachable", "fix": "x"}]}}}, fh)
        self.runner.rcs["fleet"] = 1
        self.runner.lines = {"fleet": ["FLEET: 1 danger, 0 warning(s), 0 health error(s) on 2 library(ies), 1 new: "
                                       "radarr root-folder"]}
        svc.run_job("fleet")
        self.assertIn("fleet problems", svc.problems)
        rows = svc.fix_items()
        self.assertFalse([i for i in rows if i["id"] == "problem:-:fleet problems"])       # the health row says it
        for i in rows:
            if i["area"] == "health":
                svc.ignore_fix(i["id"], "forever")
        svc.page_changed()
        live = [i["id"] for i in svc.fix_items() if S.fix_row_live(i)]
        self.assertEqual(live, ["problem:-:fleet problems"])


if __name__ == "__main__":
    unittest.main()
