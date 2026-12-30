"""1.0.7 fix pass 2: Set all stays pressable with nothing ticked, Report only first wherever the upgrade search's reason
is said, Use recommended's words, Filed as fine's grouped seasons, the Prowlarr proxy named once and its card's
buttons inside the card, Look for apps naming what it counted, and the README's open Leaving Soon rules. Offline.
Made-up names only. Run: python3 -m unittest discover -s tests"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


class SetAllNeedsNoTick(unittest.TestCase):
    """1: Set all N to 1080p… acts on the whole list, so the nothing-ticked rule doesn't gray it out"""
    def test_css_exempts_whole_list_buttons(self):
        self.assertIn("section.fold:not(:has(input.bsel:checked)) form.bulk.stick button:not(.whole){opacity:.5;"
                      "pointer-events:none}", S.CSS)
        self.assertNotIn("form.bulk.stick button{opacity:.5", S.CSS)

    def test_set_all_buttons_carry_the_class(self):
        old = S.PAGE_AUTH_FN
        self.addCleanup(setattr, S, "PAGE_AUTH_FN", old)
        items = [{"reslabel": [1080, 1], "gate": {"action": S.RESLABEL_POST}} for _ in range(2)]
        S.PAGE_AUTH_FN = lambda: True
        b = S.reslabel_bulk_button(items)
        self.assertIn("<button class=whole formaction=", b)
        self.assertIn("Set all 2 to 1080p…", b)
        # the ticked-rows button stays grayed until a row is ticked
        self.assertIn("<button formaction='" + S.RESLABEL_POST + "' title='Sets the quality label of the ticked", b)
        S.PAGE_AUTH_FN = lambda: None
        self.assertIn("<button class=whole disabled", S.reslabel_bulk_button(items))


class ReportOnlyNamedFirst(unittest.TestCase):
    """2: with Report only on, the Status tile, Tasks, Upgrade search, Safety checks and the setup card name it first,
    even when the search last waited on a check that isn't set up"""
    SW = {"enabled": True, "state": "waiting", "reason": "mover: cannot check the mover (connection.mover_pid is not set)",
          "waiting_on": None}

    def setUp(self):
        old = S.REPORT_ONLY_FN
        self.addCleanup(setattr, S, "REPORT_ONLY_FN", old)
        S.REPORT_ONLY_FN = lambda: True

    def tile(self, sw):
        h = S.status_tiles({"sweep": sw, "strip": {}, "jobs": {}})
        m = re.search(r"<a class='tile [^']*' href='/search#sweep'[^>]*><span>Upgrade search</span><b>([^<]*)</b>"
                      r"<span>([^<]*)</span>", h)
        self.assertIsNotNone(m, h)
        return m.group(1), m.group(2)

    def test_status_tile(self):
        self.assertEqual(self.tile(self.SW), ("paused", "All changes are paused"))
        self.assertEqual(self.tile(dict(self.SW, state="error", blocked="VERIFY FAILED: x")),
                         ("paused", "All changes are paused"))
        S.REPORT_ONLY_FN = lambda: False
        word, sub = self.tile(self.SW)
        self.assertEqual(word, "waiting")
        self.assertIn("mover check: not set up", sub)

    def test_off_stays_off(self):
        word, sub = self.tile(dict(self.SW, enabled=False, state="off"))
        self.assertEqual(word, "off")
        self.assertFalse(S.sweep_report_only_now(dict(self.SW, stop_requested=True)))

    def test_tasks_row(self):
        h = S.render_sweep_task({"sweep": dict(self.SW, reason="")})
        self.assertIn(">paused</b>", h)
        self.assertIn("All changes are paused", h)
        self.assertIn("<td>when writers are back on</td>", h)
        self.assertNotIn("once that check is set up", h)

    def test_upgrade_search_block(self):
        h = S.render_sweep_block({"sweep": self.SW})
        self.assertIn("href='/settings?tab=general#report-only'", h)
        self.assertNotIn("Stop upgrade search</button>", h)
        self.assertNotIn("Set up the mover check", h)

    def test_safety_table_and_setup_card(self):
        h = S.render_safety([], dict(self.SW, waiting_on="mover", waiting_since=None))
        self.assertIn("upgrade search paused: all changes are paused", h)
        self.assertNotIn("upgrade search waiting on", h)
        c = S.guard_gaps_card([{"guard": "mover"}], report_only=True)
        self.assertIn("<h2>Not set up: the mover check</h2>", c)
        self.assertLess(c.index("paused first by Pause all changes"), c.index("<ol"))
        self.assertIn("The upgrade search is waiting for the mover check", S.guard_gaps_card([{"guard": "mover"}]))


class ReportOnlyNoWaitAlert(unittest.TestCase):
    """2: no "waited on the mover check" notification while Report only stops the search"""
    def test_poll_skips_the_wait_alert(self):
        import datetime
        alerts = []

        class P:
            def poll(self):
                return None
        now = datetime.datetime(2026, 12, 16, 12, 0)
        fake = type("Svc", (), {})()
        fake.sweep = {"proc": P(), "wait_guard": "mover", "wait_since": now - datetime.timedelta(days=2),
                      "reason": "mover is running"}
        fake.alert = lambda *a: alerts.append(a)
        fake.report_only_on = lambda: True
        S.Service._sweep_poll(fake, now)
        self.assertEqual(alerts, [])
        fake.report_only_on = lambda: False
        S.Service._sweep_poll(fake, now)
        self.assertEqual(len(alerts), 1)


class IdleSearchWaits(unittest.TestCase):
    """a run that found nothing left to search is started again after an hour, not after sweep.pause"""
    def test_restart(self):
        import datetime
        now = datetime.datetime(2026, 12, 16, 12, 0)
        for last, wait in ((S.arrtool.SWEEP_NOTHING_LEFT, 3600), ("sweep run finished", 900)):
            fake = type("Svc", (), {"sweep_pause": 900, "stop_file": "/nonexistent/stop", "save": lambda s: None})()
            proc = type("P", (), {"poll": lambda s: 0, "lines": ["  " + last, "sweep run finished"]})()
            fake.sweep = {"proc": proc, "wait_guard": None, "wait_since": None, "user_stopped": False}
            S.Service._sweep_poll(fake, now)
            self.assertEqual((fake.sweep["restart_at"] - now).total_seconds(), wait)


class UseRecommendedWords(unittest.TestCase):
    """3: "Broken files: off", never "Broken files off a day"; three dots, not four"""
    def test_words(self):
        w = S.lanes_recommended_words({"language": 2, "hdr": 0, "badfile": 0})
        self.assertEqual(w, ["Wrong audio language: 2 a day", "4K HDR fix: off", "Broken files: off"])

    def test_cell(self):
        h = S.sweep_lanes_cell({}, lanes={"rec": {"language": 2, "hdr": 0, "badfile": 5}})
        self.assertIn("Broken files: 5 a day", h)
        self.assertIn("4K HDR fix: off", h)
        self.assertNotIn(" off a day", h)
        self.assertNotIn("….", h)
        self.assertIn("press Save schedule…</div>", h)


class FiledGroupedSeasons(unittest.TestCase):
    """4: a row of several seasons says why for the series; one season is laid out like the grouped rows"""
    def row(self, name, s, n, run):
        return {"what": f"{name} S0{s} · {n} episodes", "library": "sonarr", "ref": ["sonarr", 7],
                "filed": S.FILED_SHORT_SEASON.format(n=n, run=run)}

    def test_grouped_row_speaks_for_the_series(self):
        rows = [self.row("Made Up Show", k, 7, "19 to 25 min") for k in (1, 2, 3)]
        h = S.filed_fold(rows)
        self.assertIn("All 21 episodes of these 3 seasons run 19 to 25 min: Sonarr&#x27;s runtime for this series "
                      "is probably wrong, not the files.", h)
        self.assertNotIn("of this season", h)

    def test_runs_combine(self):
        rows = [self.row("Made Up Show", 1, 6, "about 22 min"), self.row("Made Up Show", 2, 8, "18 to 24 min")]
        self.assertIn("All 14 episodes of these 2 seasons run 18 to 24 min", S.filed_fold(rows))

    def test_one_season_has_the_same_shape(self):
        h = S.filed_fold([self.row("Made Up Other", 2, 9, "about 25 min")])
        self.assertIn("<td>Made Up Other <span class=mut>S02 · 9 episodes</span></td>", h)
        self.assertIn("All 9 episodes of this season run about 25 min", h)

    def test_other_reasons_unchanged(self):
        rows = [{"what": "Made Up Film (2001)", "library": "radarr", "filed": "Original audio."}]
        self.assertIn("Original audio.", S.filed_fold(rows))


class ProxyNamedOnce(unittest.TestCase):
    """5: Prowlarr's proxy named FlareSolverr isn't "FlareSolverr proxy FlareSolverr"; the health table's buttons
    stay inside the card"""
    def test_words(self):
        self.assertEqual(T.prowlarr_proxy_words("FlareSolverr"), "Prowlarr's proxy FlareSolverr")
        self.assertEqual(T.prowlarr_proxy_words("My flaresolverr 2"), "Prowlarr's proxy My flaresolverr 2")
        self.assertEqual(T.prowlarr_proxy_words("Solver"), "Prowlarr's FlareSolverr proxy Solver")
        self.assertEqual(T.prowlarr_proxy_words(""), "Prowlarr's FlareSolverr proxy")

    def test_finding(self):
        class Cli:
            def get(self, path):
                return [{"id": 3, "name": "FlareSolverr", "implementation": "FlareSolverr",
                         "fields": [{"name": "host", "value": "http://solver:8191"}]}]
        old = T.cache_hosts
        self.addCleanup(setattr, T, "cache_hosts", old)
        T.cache_hosts = lambda model: ["http://cache:8191"]
        F = T.prowlarr_proxy_findings(Cli(), None)
        self.assertEqual(len(F), 1)
        msg = F[0]["msg"]
        self.assertTrue(msg.startswith("Prowlarr's proxy FlareSolverr sends to http://solver:8191"), msg)
        self.assertEqual(msg.count("FlareSolverr"), 1)

    def test_buttons_stay_in_the_card(self):
        self.assertIn("table:has(td.ixact) th{white-space:normal}", S.CSS)
        self.assertIn("@media (min-width:47.5625em) and (max-width:74.9375em){td.ixact{white-space:normal;width:auto}"
                      "td.ixact div.acts{flex-wrap:wrap}}", S.CSS)


class LookForAppsCount(unittest.TestCase):
    """6: the apps counted in "N apps found, not set up yet" are listed under it, each linked to its card"""
    def test_found_app_is_listed(self):
        d = {"available": True, "at": "2026-12-16T10:00:00", "apps": [
            {"block": "bazarr", "address": "http://bazarr:6767", "found": [{"address": "http://bazarr:6767"}],
             "folders": ["bazarr"], "configured": False},
            {"block": "emby", "address": None, "folders": ["emby"], "configured": False}]}
        h = S.render_detect_bar({"detected": d, "blocks": {}, "method": "local", "detect_host": None})
        self.assertIn("1 app found, not set up yet", h)
        self.assertIn("<a href='/settings?tab=integrations&amp;open=bazarr#int-bazarr'>Bazarr</a> <span class=mut>"
                      "(http://bazarr:6767)</span>", h)
        self.assertIn("Its card below has Use this address.", h)
        self.assertIn("1 folder found that didn&#x27;t answer", h)
        self.assertEqual(h.count("open=bazarr"), 1)


class ReadmeRulesOpen(unittest.TestCase):
    """7: the README's Leaving Soon rules shot opens the rules fold (demo only; the page has no script)"""
    def test_demo_opens_the_fold(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
        import make  # noqa: E402
        shot = dict((f, p) for f, p, *_ in make.SHOTS)["leaving-soon-rules.png"]
        self.assertIn("__open=lsrules", shot)
        body = "<details class=lsrules><summary>Show the rules</summary></details>"
        self.assertIn("<details class=lsrules open>", make.demo_open(body, "/leaving-soon?__open=lsrules"))
        self.assertEqual(make.demo_open(body, "/leaving-soon"), body)
        self.assertEqual(make.demo_open(body, "/leaving-soon?__open=<x>"), body)


class SafetyChecksStayOneLine(unittest.TestCase):
    """1.3.0 (S2-3): the table opened under "waits while one says no" though every check said OK"""
    OK = [{"guard": "queue", "state": "ok", "detail": "9 downloads in the queues (limit 25)", "checked": "12:00:00"}]

    def test_a_wait_that_is_no_check(self):
        for why in ("quiet hours (01:00-07:00)", S.SWEEP_PLAN_FIRST):
            h = S.render_safety(self.OK, {"enabled": True, "state": "waiting", "reason": why, "waiting_on": why,
                                          "waiting_since": "2026-12-20T01:00:00"})
            self.assertIn("<details><summary><b>Safety checks:</b>", h, why)
            self.assertNotIn("waits while one says no", h)

    def test_a_check_that_says_no_stays_open(self):
        h = S.render_safety([dict(self.OK[0], state="wait")], {"enabled": True})
        self.assertIn("waits while one says no", h)
        h = S.render_safety(self.OK, {"enabled": True, "state": "waiting", "waiting_since": "2026-12-20T01:00:00",
                                      "reason": "indexers: 3 of 4 are backed off", "waiting_on": "indexers"})
        self.assertIn("waits while one says no", h)


class RisksAreNotRuledOut(unittest.TestCase):
    """1.3.0 (U6-4)"""

    def test_a_ban_and_lost_watch_history(self):
        src = "".join(d for _n, d in S.GLOSSARY)
        self.assertNotIn("don't ban you", src)
        self.assertIn("lower the risk of an indexer limit or ban", src)
        self.assertIn("usually keeps watch history: check it on the pilot", S.render_naming({"auth_on": True}))


class ASearchCanReplaceAFile(unittest.TestCase):
    """1.3.0 (X10-1): "None of those deletes anything" read as: my file is safe"""

    def test_help_and_read_only_say_so(self):
        self.assertIn("may download a better copy that replaces your file", dict(S.GLOSSARY)["Buttons (… asks first)"])
        self.assertIn("a better copy that replaces your file", S.render_help())
        self.assertIn("a better copy that replaces a file", S.KIND_DOES["protect"])


class IndexerPriority(unittest.TestCase):
    def test_a_low_priority_is_still_searched(self):
        """1.3.0 (X10-5)"""
        words = " ".join(S.PAGE_INTRO["Indexers"])
        self.assertIn("still searched, and only loses a tie", words)
        self.assertNotIn("after the others", words)


class NoUnraid(unittest.TestCase):
    """1.3.0 (U2-6): Unraid's rows on a server that isn't Unraid"""
    WHY = "static connection: it needs the local or ssh-discovery connection"

    def test_one_line_for_the_three_checks(self):
        g = [{"guard": x, "state": "n/a", "detail": self.WHY} for x in ("cache", "mover", "parity")]
        h = S.render_safety(g + [{"guard": "queue", "state": "wait", "detail": "30 downloads"}], {})
        self.assertEqual(h.count("needs Unraid: can't run here"), 1)
        self.assertIn("<td>cache, mover, parity</td>", h)

    def test_the_mover_job_is_listed_once_it_is_used(self):
        for want, args in ((True, (True, False, None, {})), (True, (True, False, None, {"_note": "x", "cache_map": {}})),
                           (False, (False, False, None, {})), (False, (True, True, None, {})),
                           (False, (True, False, "2026-12-20T01:00:00", {})), (False, (True, False, None, {"cache_map": {"/a": "/b"}}))):
            self.assertEqual(S.mover_job_hidden(*args), want, args)


if __name__ == "__main__":
    unittest.main()
