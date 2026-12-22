"""Status: one ordered list (Broken now, To decide, Plan and apply), every alert reaching it with its own
fix, one number per thing. Offline, made-up names. Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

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

    def test_one_app_down_is_one_row(self):
        probs = [{"key": "verify failed", "since": "2026-12-10T09:00:00",
                  "msg": f"Config check failed: ABORT: cleantree-anime: cannot reach it: {DOWN}"},
                 {"key": "fleet problems", "since": "2026-12-10T09:00:00", "msg": "FLEET: 2 libraries, 1 not reachable"}]
        s = st(problems=probs, fleet=fleet(unreachable=["cleantree-anime", "cleantree"],
                                           connect_errors={"cleantree-anime": DOWN,
                                                           "cleantree": "HTTP Error 401: Unauthorized"}))
        broken = S.status_lists(s)[0]
        self.assertEqual(len(broken), 2)                       # one row per library, the two problems under them
        self.assertIn("cleantree-anime isn&#x27;t answering", broken[0])
        self.assertIn("Failed because of it too: <span class=chip>Config check</span>", broken[0])
        self.assertIn(f"value='{S.RECHECK_APPS}'", broken[0])
        self.assertIn("cleantree refused its key", broken[1])                            # not "not reachable"
        self.assertIn("Check the key on Settings → Keys", broken[1])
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


if __name__ == "__main__":
    unittest.main()
