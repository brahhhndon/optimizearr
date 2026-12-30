"""Every alert's fix is reachable from where it shows, and a button
brings you back where you were. Offline, made-up names only.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402

SRC = _testenv.service_source()
LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def write_report(svc, kind, data):
    os.makedirs(svc.state_dir, exist_ok=True)
    with open(os.path.join(svc.state_dir, S.REPORTS[kind]), "w") as fh:
        json.dump(data, fh)


class Auth(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: "password"

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth


def fleet(rows):
    return {"at": "2026-12-10T03:00:00", "instances": {}, "prowlarr": {"health": [], "findings": [],
            "indexer_health": {"days": 7, "rows": rows}}}


class IndexerHealth(Auth):
    ROWS = [{"name": "OrbitIdx", "id": 7, "enable": True, "priority": 20, "flags": ["SLOW", "FAILING"],
             "failed_queries": 14, "queries": 40},
            {"name": "CalmIdx", "id": 8, "enable": True, "priority": 25, "flags": [], "queries": 10}]

    def test_flagged_row_gets_the_apps_buttons_same_gates(self):
        h = S.render_fleet_indexers(fleet(self.ROWS))
        for do in ("prowlarr-retest", "indexer-priority", "indexer-disable"):
            self.assertIn(f"name='do' value='{do}'", h)
        self.assertEqual(h.count("name='target' value='7'"), 3)
        self.assertNotIn("name='target' value='8'", h)                    # a healthy row has none
        self.assertIn("name=back value='/indexers#r-ix-7'", h)
        self.assertIn("<tr id=r-ix-7>", h)
        self.assertEqual(S.act_back("/indexers#r-ix-7"), "/indexers#r-ix-7")

    def test_buttons_follow_fleet_acts_rules(self):
        at50 = dict(self.ROWS[0], priority=T.INDEXER_LOW_PRIORITY, flags=["SLOW"], enable=False)
        self.assertEqual([a["do"] for a in S.indexer_health_acts(at50)], [])     # lowest already, and off
        self.assertEqual(S.indexer_health_acts(dict(self.ROWS[0], id=True)), [])  # never a bool for an id

    def test_counted_on_the_apps_badge_and_summary_link(self):
        rep = fleet(self.ROWS)
        self.assertEqual(S.fleet_summary(rep)["prowlarr"]["indexers"], 1)
        # M28: flagged indexers are Indexers' own count: not an Apps row, but an amber link in Apps' summary
        probs = S._fleet_problems(rep, {})
        self.assertNotIn(("/indexers#health", "1 indexer to look at"), probs)
        self.assertEqual(S.apps_look(rep, {})[2], 1)
        h = S.render_fleet(rep)
        self.assertNotIn("<a href='/indexers#health'>Indexers</a></td>", h)
        self.assertIn("<a class='warn nw' href='/indexers#health'>1 indexer to look at</a>", h)


class StoredTwice(D.HttpBase):
    def test_no_dead_end_link_and_says_why(self):
        self.start()
        write_report(self.svc, "storage", {"fs": {"not_linked": [
            {"instance": "radarr", "path": "/m/movies/CleanTree (2020)/CleanTree.mkv",
             "torrent": "/m/torrents/movies/CleanTree.2020.1080p-Grp/CleanTree.mkv", "gb": 4.0}]}})
        self.svc.cfg["qbit"] = {"url": "http://127.0.0.1:9"}
        self.svc.cfg["qbit_writes"] = {"enabled": True}
        row = next(x for x in self.svc.fix_items() if x["area"] == "storage")
        self.assertIsNone(row.get("link"))
        self.assertIn("still seeding", row["fix"])                  # said once, in What to do
        self.assertNotIn("torrents area", row["fix"])


class NewGroupAndFakes(D.HttpBase):
    def test_new_group_row_stages_in_place(self):
        self.start()
        write_report(self.svc, "groups", {"new": ["QuietTree"], "groups": [{"group": "QuietTree"}]})
        row = next(x for x in self.svc.fix_items() if x["area"] == "newgroups")
        self.assertEqual(row["stage"]["fields"], {"group": "QuietTree"})
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.fix_actions(row)
        finally:
            S.PAGE_AUTH_FN = lambda: None
        # 1.1.2 (the owner's decision of 2026-12-21): the rank is picked and staged on the Ladder, filled in there
        self.assertNotIn("action='/changes/move'", h)
        self.assertIn("href='/ladder?group=QuietTree#lmove'", h)
        self.assertIn("Pick its rank on the Ladder →", h)

    def test_fakes_row_no_longer_points_at_indexers_for_staging(self):
        self.start()
        write_report(self.svc, "scorecard", {"lq_candidates": [{"group": "FakeTree", "why": "3 fakes"}]})
        row = next(x for x in self.svc.fix_items() if x["area"] == "lqcand")
        self.assertNotIn("Indexers page", row["fix"])
        self.assertEqual(row["stage"]["fields"], {"group": "FakeTree", "tier": "lq"})


class LogNextStep(unittest.TestCase):
    def test_failed_verify_and_unreachable_say_what_to_do(self):
        h = S.log_next_steps("verify", ["2026-12-10 03:00 FAIL radarr: CF 'x265 Prof' score 5200 expected 5000"])
        self.assertIn("href='/changes#plan'", h)
        h = S.log_next_steps("fleet", ["Not found / not reachable: sonarr"])
        self.assertIn("href='/settings?tab=libraries#lib-sonarr'", h)
        self.assertEqual(S.log_next_steps("audit", ["all fine"]), "")

    def test_failing_counter_and_tasks_tile_open_the_same_job(self):
        jobs = {"verify": {"enabled": True, "rc": 2, "last": "2026-12-10T03:00:00"},
                "groups-report": {"enabled": True, "rc": 2, "last": "2026-12-10T03:00:00"}}
        self.assertEqual(S.job_pill("groups-report", jobs["groups-report"])[0], "failed")
        h = S.status_tiles({"jobs": jobs, "strip": {}})
        # 1.0.10 (16): two failing: the tile opens Tasks showing just the failing jobs, as the sidebar counter does
        self.assertIn("href='/system/tasks?show=failed#jobs'", h)
        # one failing: both open that job's own row
        h = S.status_tiles({"jobs": {"groups-report": jobs["groups-report"]}, "strip": {}})
        self.assertIn("href='/system/tasks#job-groups-report'", h)


class EmptyPageWords(unittest.TestCase):
    def test_no_tail_for_a_missing_button(self):
        o_info, o_staged, o_auth = S.JOB_INFO_FN, S.STAGED_FN, S.PAGE_AUTH_FN
        S.JOB_INFO_FN = lambda j: {"enabled": False}
        S.STAGED_FN = lambda: True
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.empty_state("No integrity scan yet", "x", "integrity-scan", "/storage?view=integrity")
        finally:
            S.JOB_INFO_FN, S.STAGED_FN, S.PAGE_AUTH_FN = o_info, o_staged, o_auth
        if "waits until the staged change" in h:
            self.assertNotIn("saves it as on", h)
        self.assertIn("/settings?tab=schedule&amp;open=integrity-scan#job-integrity-scan", h)


class Loops(unittest.TestCase):
    def test_anchor_and_words(self):
        src = SRC
        self.assertIn('grabs = page_url("/upgrades", lib=n, q=tname) + "#needs"', src)
        self.assertIn('link=grabs,', src)
        self.assertNotIn("takes no Keep entry); ", src)


class MisScoredRename(D.HttpBase):
    MM = {"at": "x", "instances": {"radarr": {"counts": {"scores_as_x264": 2, "no_tier_match": 1}, "rows": [
        {"cause": "scores_as_x264", "title": "CleanTree", "item": 5, "name": "n", "group": "g", "tier": "t"},
        {"cause": "scores_as_x264", "title": "OakTree", "item": 6, "name": "n", "group": "g", "tier": "t"},
        {"cause": "no_tier_match", "title": "ElmTree", "item": 7, "name": "n", "group": "g", "tier": "t"}]}}}

    def test_row_gets_rename_selected_with_its_titles(self):
        self.start()
        write_report(self.svc, "mismatches", self.MM)
        rows = [x for x in self.svc.fix_items() if x["area"] == "misscored"]
        r = next(x for x in rows if x["id"].endswith("scores_as_x264"))
        self.assertEqual(r["rename"], ["radarr|5|", "radarr|6|"])
        self.assertNotIn("rename", next(x for x in rows if x["id"].endswith("no_tier_match")))
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.fix_actions(r, back="/fix?area=misscored#r-fix-x")
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn(f"action='{S.BULK_RENAME_POST}'><input type=hidden name=sel value='radarr|5|'>", h)
        self.assertIn("name=back value='/fix?area=misscored#r-fix-x'", h)
        self.assertIn("Rename these 2 titles…", h)

    def test_mismatches_buttons_keep_the_filter(self):
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.render_mismatches(self.MM, lambda *a: [], q={"lib": "radarr", "kind": "scores_as_x264"},
                                    libs={"radarr": {"app": "radarr"}})
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn("name=back value='/mismatches?lib=radarr&amp;kind=scores_as_x264'>", h)
        self.assertNotIn("name=back value='/mismatches'>", h)
        self.assertEqual(S.act_back("/mismatches?lib=radarr&kind=scores_as_x264"),
                         "/mismatches?lib=radarr&kind=scores_as_x264")


class CommandOnce(unittest.TestCase):
    def test_same_command_printed_once(self):
        mm = {"at": "x", "instances": {"sonarr": {"counts": {"no_release_name": 1, "name_lacks_group": 1}, "rows": [
            {"cause": "no_release_name", "title": "A", "item": 5, "season": 1, "name": "n", "group": "g"},
            {"cause": "name_lacks_group", "title": "B", "item": 6, "season": 1, "name": "n", "group": "g"}]}}}
        h = S.render_mismatches(mm, lambda n, c, rows: [(f"cap {c}", "arrtool.py repair-names --only sonarr")],
                                libs={})
        self.assertEqual(h.count("repair-names --only sonarr"), 1)


class Filters(unittest.TestCase):
    def test_backs_with_filters_are_accepted_and_plain(self):
        for b in ("/fix?lib=sonarr&tab=problems", "/fix?lib=sonarr&area=queue#r-fix-ab12",
                  "/queue?lib=sonarr&proto=torrent", "/queue?q=slow%20horses&lib=sonarr#r-q-1"):
            self.assertEqual(S.act_back(b), b, b)
        for b in ("/fix?lib=sonarr&tab=nope", "/queue?proto=ftp", "/queue?lib=a\r\nX: y", "/mismatches?q=<x>"):
            self.assertNotEqual(S.act_back(b), b, b)

    def test_fix_lib_page_buttons_come_back_to_that_library(self):
        items = [{"id": "import:sonarr:77", "area": "import", "library": "sonarr", "what": "Heat", "detail": "",
                  "fix": "x", "cmd": None, "link": None, "overlay": None, "ignored": False,
                  "acts": [{"do": "refresh", "instance": "sonarr", "item": "5", "label": "Refresh"}]}]
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.render_fix(items, libs=LIBS, lib="sonarr")
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn("name=back value='/fix?lib=sonarr&amp;tab=problems#r-fix-", h)

    def queue(self):
        row = {"instance": "sonarr", "downloadId": "D1", "queue_id": 1, "seriesId": 5, "title": "Slow Tree",
               "release": "Slow.Tree.S01.1080p.x264-GRP", "protocol": "torrent", "category": "stalled", "detail": "x"}
        return {"at": "2026-12-09T03:00:00", "rows": [row, dict(row, downloadId="D2", category="needs_you")],
                "normal": [], "grab_loops": [],
                "delayed": [{"instance": "sonarr", "queue_id": 9, "title": "Other Tree", "release": "Other.Tree",
                             "protocol": "usenet", "status": "delay"}]}

    def test_chip_opens_its_fold_and_buttons_keep_the_filter(self):
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.render_queue(self.queue(), "report only", "cmd", libs=LIBS, q={"lib": "sonarr", "open": "stalled"})
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn("href='/queue?lib=sonarr&amp;show=stuck'", h)            # 1.3.0: the buttons filter the one list
        self.assertIn("id='q-stalled'><details open>", h)
        self.assertIn("name=back value='/queue?lib=sonarr&amp;open=stalled#r-q-", h)  # the back URL keeps the open fold too

    def test_delay_group_takes_the_search(self):
        rep, _ = S.filter_queue(self.queue(), {"q": "slow tree"})
        self.assertEqual(rep["delayed"], [])
        rep, _ = S.filter_queue(self.queue(), {"q": "other"})
        self.assertEqual(len(rep["delayed"]), 1)
        rep, _ = S.filter_queue(self.queue(), {"kind": "stalled"})
        self.assertEqual(rep["delayed"], [])


class Overnight(unittest.TestCase):
    def test_upgrade_search_night_is_listed(self):
        now = datetime.datetime(2026, 12, 10, 8, 0)
        start, _ = S.overnight_window(now)
        at = (start + datetime.timedelta(hours=2)).isoformat(timespec="seconds")
        srch = [{"at": at, "instance": "radarr", "title": "OakTree", "season": "", "item": 5, "result": "grabbed",
                 "release": "OakTree.2020.x265-GRP"},
                {"at": at, "instance": "radarr", "title": "ElmTree", "season": "", "item": 6, "result": "nothing"}]
        rows, _, _ = S.overnight_events([], {}, [], now, srch)
        self.assertEqual(rows[0]["what"], "Upgrade search: 2 titles searched, 1 grabbed")
        self.assertTrue(any(r.get("item") == 5 and r["result"].startswith("grabbed") for r in rows))
        self.assertIn("<a href='/search#searches'>", S.history_what(rows[0], LIBS))
        night = S.overnight_events([], {}, [], now, srch)
        h = S.render_history([], "overnight", now=now, libs=LIBS, overnight=night)   # its rows carry no "bad"
        self.assertIn("Upgrade search: 2 titles searched, 1 grabbed</a>", h)

    def test_overnight_count_is_built_on_every_tab(self):
        src = SRC
        body = src.split('if path == "/activity":', 1)[1].split("if path ==", 1)[0]
        self.assertNotIn('if q.get("kind") == "overnight"', body)


class TitleWayBack(unittest.TestCase):
    def test_crumb_lands_on_the_row(self):
        self.assertEqual(S.title_back("fix-misscored", row="r-fix-ab12"), ("/fix?area=misscored#r-fix-ab12", "To fix"))
        self.assertEqual(S.title_back("fix-nope"), None)
        self.assertEqual(S.title_back("fix", row="r-x\r\n"), ("/fix", "To fix"))
        self.assertEqual(S.title_from_referer("/fix?area=queue"), "fix-queue")
        self.assertEqual(S.title_from_referer("/queue"), "queue")

    def test_buttons_keep_from_row_and_why(self):
        b = "/title?lib=radarr&id=5&from=fix-misscored&row=r-fix-ab12&why=1"
        self.assertEqual(S.act_back(b), b)
        self.assertEqual(S.act_back("/title?lib=radarr&id=5&from=X&why=1"), "/fix")
        res = {"instance": "radarr", "id": 5, "app": "radarr", "title": "OakTree", "files": []}
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.render_title(res, {}, [], {"radarr": {"app": "radarr"}}, {},
                               came=("/fix?area=misscored#r-fix-ab12", "To fix", S.title_from_q("fix-misscored",
                                                                                                "r-fix-ab12", True)))
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn("name=back value='/title?lib=radarr&amp;id=5&amp;from=fix-misscored&amp;row=r-fix-ab12&amp;why=1'",
                      h)
        self.assertIn("href='/fix?area=misscored#r-fix-ab12'>‹ To fix</a>", h)
        self.assertNotIn("why=1&amp;why=1", h)


class TasksAnchors(unittest.TestCase):
    def test_off_job_links_its_schedule_row(self):
        h = S.render_jobs({"plex-check": {"enabled": False}}, "2026-12-10T08:00:00")
        self.assertIn("href='/settings?tab=schedule&amp;open=plex-check#job-plex-check'", h)


class TitlePage(unittest.TestCase):
    def test_skip_shows_from_the_live_state(self):
        ctx = {"search": [{"key": "radarr:5:", "list": "snoozed", "next": T.SNOOZE_FOREVER}]}
        self.assertIn("skipped in upgrade search for good", S.title_skip_pill(ctx, "radarr", 5))
        self.assertEqual(S.title_skip_pill({}, "radarr", 5), "")

    def test_goal_words_and_gauge(self):
        res = {"app": "radarr", "cutoff": "Bluray-1080p", "cutoff_score": 5600, "files": [{"score": 5200}]}
        self.assertEqual(S.title_goal_words(res), "upgrade until Bluray-1080p · score target 5,600 (this file: 5,200)")
        self.assertEqual(S.title_ladder_gauge(res), "")                  # a movie: the verdict line says it
        ser = {"app": "sonarr", "cutoff": "WEB 1080p", "cutoff_score": 5600,
               "episodes": [{"has_file": True}, {"has_file": True, "cutoff_unmet": True}]}
        self.assertEqual(S.title_goal_words(ser), "upgrade until WEB 1080p")      # no score known: none is claimed
        scored = {**ser, "episodes": [{"has_file": True, "score": 5600},
                                      {"has_file": True, "score": 4800, "cutoff_unmet": True}]}
        self.assertIn("score target 5,600 · 1 of 2", S.title_goal_words(scored))
        g = S.title_ladder_gauge(ser)
        self.assertIn("aria-label='50% 1 of 2 at target'", g)   # read as one line (no file scores known)
        self.assertIn(">1 of 2</text>", g)                            # drawn on two: inside the arc, then below it
        self.assertIn("y=112 class=gl>at target</text>", g)

    def test_missing_season_opens_first(self):
        res = {"app": "sonarr", "instance": "sonarr", "id": 5, "title": "Sev Tree",
               "seasons": [{"season": 1, "monitored": True}, {"season": 2, "monitored": True}],
               "episodes": [{"id": 1, "season": 1, "episode": 1, "monitored": True, "has_file": False,
                             "air": "2020-01-01"},
                            {"id": 2, "season": 2, "episode": 1, "monitored": True, "has_file": True,
                             "cutoff_unmet": True, "air": "2021-01-01"}]}
        h = S.render_seasons(res, "/title?lib=sonarr&id=5", {"sonarr": {"app": "sonarr"}})
        self.assertIn("id='season-1' open>", h)
        self.assertIn("id='season-2' open>", h)                    # the first only below cutoff opens too
        self.assertIn("/why-not?title=Sev%20Tree&amp;season=1", h)

    def test_queue_row_and_leaving_soon_link(self):
        res = {"instance": "radarr", "id": 5, "app": "radarr", "title": "OakTree", "files": []}
        ctx = {"queue": [{"instance": "radarr", "movieId": 5, "release": "OakTree.2020.1080p.x264-GRP",
                          "category": "stalled", "queue_id": 3, "protocol": "torrent", "score": 1920,
                          "tier": "x264 Tier 1"}],
               "ls_why": "arrtool.py leaving-soon --title OakTree --only radarr"}
        h = S.render_title(res, ctx, [], {"radarr": {"app": "radarr"}}, {})
        self.assertIn(">1,920</span>", h)     # review 8 (5): a score has no plus
        self.assertIn("x264 Tier 1</span>", h)
        self.assertIn("/explain?title=OakTree.2020.1080p.x264-GRP", h)
        self.assertIn("href='/leaving-soon?why=OakTree&amp;lib=radarr#why'", h)

    def test_why_not_words(self):
        self.assertEqual([S.ordinal(n) for n in (1, 2, 3, 11, 12, 41)], ["1st", "2nd", "3rd", "11th", "12th", "41st"])
        t = {"title": "OakTree", "instance": "radarr", "id": 5, "verdict": "held", "file": "f.mkv",
             "profile_best": 2500, "targets": [{"lane": "x264", "min_tier": "t2", "skip": "searched recently",
                                                "plan": {"position": 41, "eligible": 300, "at": "2026-12-10 13:46"}}]}
        h = S.why_not_card(t, {}, {}, "/search", buttons=False)
        self.assertIn("41st in line of 300", h)
        self.assertIn("the best-ranked group scores 2,500 in this profile", h)
        self.assertNotIn("tier t2", h)


class SkipLive(D.HttpBase):
    def test_title_context_reads_the_live_snooze(self):
        self.start()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "sweep-meta.json"), "w") as fh:
            json.dump({"radarr:5:": {"manual": "forever", "next": T.SNOOZE_FOREVER, "lane": "x264"},
                       "radarr:6:": {"manual": "30", "next": 1}}, fh)
        ctx = self.svc.title_context("radarr", 5, "OakTree")
        self.assertEqual([(r["key"], r["list"]) for r in ctx["search"]], [("radarr:5:", "snoozed")])
        self.assertEqual(self.svc.title_context("radarr", 6, "ElmTree")["search"], [])     # its snooze has passed

    def test_title_context_has_the_download_that_goes_fine(self):
        """1.2.8 (M1-1): with the time of the check it comes from; another title's isn't there"""
        self.start()
        rows = [{"instance": "radarr", "movieId": k, "queue_id": 10 + k, "downloadId": f"D{k}", "status": "downloading",
                 "title": "OakTree", "release": "OakTree.2020.1080p-GRP", "protocol": "torrent"} for k in (5, 6)]
        rep = {"at": "2026-12-28T00:00:00", "rows": [], "delayed": [], "normal": rows}
        real = self.svc.report
        with mock.patch.object(self.svc, "report", lambda kind, *a, **k: rep if kind == "queue" else real(kind, *a, **k)):
            ctx = self.svc.title_context("radarr", 5, "OakTree")
        self.assertEqual([r["queue_id"] for r in ctx["queue"]], [15])
        self.assertEqual(ctx["report_at"]["queue"], rep["at"])


class SetupBanner(unittest.TestCase):
    def test_warning_reaches_status(self):
        cl = [("naming fixed", True), ("x264 text required", False), ("sweep enabled", True)]
        self.assertIn("grab x264 without x264 in the name", S.setup_sweep_warning(cl))
        self.assertEqual(S.setup_sweep_warning([("sweep enabled", False), ("x264 text required", False)]), "")


class StagedCount(unittest.TestCase):
    def test_heading_counts_staged_apart(self):
        items = [{"id": f"newgroups:-:{g}", "area": "newgroups", "library": None, "what": g, "detail": "",
                  "fix": "x", "cmd": None, "link": None, "overlay": None, "ignored": False}
                 for g in ("a", "b")]
        items[1]["staged"] = "x264 Tier 2"
        h = S.render_fix(items, "newgroups")
        self.assertIn("<span class=mut>(1 to do, 1 staged)</span>", h)


class Pages(unittest.TestCase):
    def test_backup_rows_lead_to_restore(self):
        e = {"at": "x", "kind": "backup", "what": "20261210-030000", "href": "/backups#snapshots"}
        self.assertIn("<a href='/backups#snapshots'>Restore… on Undo an apply</a>", S.history_what(e, {}))

    def test_queue_note_names_the_rules_once(self):
        row = {"instance": "radarr", "downloadId": "D1", "queue_id": 1, "movieId": 5, "title": "Film",
               "release": "Film.x265-GRP", "protocol": "torrent", "category": "fake", "detail": "x", "act": True}
        S.PAGE_AUTH_FN = lambda: "pw"
        try:
            h = S.render_queue({"at": "x", "rows": [row], "normal": [], "delayed": [], "grab_loops": []},
                               "report only", "cmd", libs=LIBS,
                               bulk_off=S.QUEUE_RULES_UNSAVED)
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn("To remove every flagged download in one press, save the <a", h)
        self.assertEqual(h.count("Queue cleaning rules</a> once (the defaults are fine)"), 1)
        self.assertNotIn("queue_clean rules", h)


class ActLandsOnResult(unittest.TestCase):
    def test_flash_to_drops_the_row_fragment(self):
        # 1.1.2 (R18-05): the row's id rides along as &row= (the banner's Back to the row, the keys' next row)
        self.assertEqual(S.flash_to("/fix?tab=problems#r-fix-ab", "msg", "k"), "/fix?tab=problems&row=r-fix-ab&msg=k#msg")
        src = SRC
        act = src.split("    def _act_post(self", 1)[1].split("\n    def _act_wait_page", 1)[0]
        self.assertNotIn('back_with(back, "msg"', act)
        self.assertNotIn('back_with(back, "error"', act)


if __name__ == "__main__":
    unittest.main()
