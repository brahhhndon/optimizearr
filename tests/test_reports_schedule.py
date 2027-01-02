"""1.0.5: three read-only reports on the Schedule, with their results on the page. load-report (each library's RSS
load, the idle ones) on Indexers; blocklist-report (the blocklist by reason) and removal-regret (queue-cleaning
removals better than what came in later) on Queue. Weekly, off until the owner turns them on; Run now works; nothing
is changed by any of them.
Run: python3 -m unittest discover -s tests -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

JOBS = ("load-report", "blocklist-report", "removal-regret")
DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def sched(jobs):
    return S.render_config_tab("schedule", {"jobs": jobs, "instances": {}, "modes": {}, "ladders": []}, True)


def row(h, n):
    m = re.search(r"<tr\b[^>]*\bid='job-" + re.escape(n) + r"'>.*?</tr>", h, re.S)
    return m.group(0) if m else ""


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


LOAD = {"at": "2026-12-13T08:00:00", "instances": {
    "radarr": {"app": "radarr", "monitored": 1200, "rss_interval": 15, "rss_indexers": 4, "rss_calls_per_day": 384,
               "grabs_30d": 0, "idle": True},
    "sonarr": {"app": "sonarr", "monitored": 300, "rss_interval": 0, "rss_indexers": 2, "rss_calls_per_day": 0,
               "grabs_30d": 0, "idle": False},
    "sonarr-anime": {"app": "sonarr", "monitored": 90, "rss_interval": 30, "rss_indexers": 3, "rss_calls_per_day": 144,
                     "grabs_30d": 12, "idle": False}}}
BLOCK = {"at": "2026-12-13T08:00:00", "instances": {"radarr": {
    "count": 20, "by_reason": [["queue-clean: stalled", 12], ["Manually marked as failed", 8]],
    "by_indexer": [["TorrentHub", 16], ["OldTracker", 4]], "indexer_gone": {"OldTracker": 4},
    "stalled_good_tier": [{"release": "Arrival.2016.1080p.BluRay.x265-SEV", "tier": "Tier 1", "id": 5, "item": 3}]}}}
REGRET = {"at": "2026-12-13T08:00:00", "removals": 3, "instances": {"radarr": {
    "rows": [{"at": "2026-12-01T10:00:00", "title": "Arrival", "release": "Arrival.2016.1080p.BluRay.x265-SEV",
              "category": "stalled", "indexer": "TorrentHub", "score": 1800, "final": "Arrival.2016.WEB.x264-NTb",
              "final_score": 600, "regret": True},
             {"at": "2026-12-02T10:00:00", "title": "Heat", "release": "Heat.1995.WEB.x264-FAKE", "category": "fake",
              "indexer": "Orbit", "score": 100, "final": "Heat.1995.BluRay.x265-TAoE", "final_score": 1900,
              "regret": False}],
    "regrets": 1, "hours_to_removal_median": {"TorrentHub": 26.4, "Orbit": 0.5}}}}


class Jobs(unittest.TestCase):
    def test_read_only_jobs_on_the_schedule_and_run_now(self):
        for n in JOBS:
            self.assertIn(n, S.JOB_ORDER)
            self.assertIn(n, S.RUN_NOW)
            self.assertEqual(S.JOB_ARGS[n], [n])
            self.assertNotIn("--apply", S.JOB_ARGS[n])
            self.assertNotIn(n, S.CONFIG_HELD_WRITERS)
            self.assertNotIn(n, S.SCHEDULE_RECOMMENDED)
            self.assertTrue(S.turn_on_ok(n), n)

    def test_weekly_and_off_by_default(self):
        for n in JOBS:
            spec = S.DEFAULTS["jobs"][n]
            self.assertIs(spec["enabled"], False, n)
            self.assertEqual(spec["weekday"], "sun", n)

    def test_a_new_config_turns_them_on(self):
        # 1.0.7: the example (what the first start writes) turns them on; a config that doesn't name them keeps off
        import json
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json")) as fh:
            ex = json.load(fh)
        for n in JOBS:
            spec = S.service_config(ex)["jobs"][n]
            self.assertIs(spec["enabled"], True, n)
            self.assertEqual((spec["at"], spec["weekday"]), (S.DEFAULTS["jobs"][n]["at"], "sun"), n)
            self.assertIs(S.service_config({})["jobs"][n]["enabled"], False, n)
            self.assertRegex(spec["at"], r"^\d\d:\d\d\Z")
            self.assertNotIn("every_hours", spec)

    def test_schedule_groups(self):
        self.assertEqual(S.schedule_group("load-report"), "Library reports")      # with the indexer scorecard
        self.assertEqual(S.schedule_group("blocklist-report"), "Downloads")       # with the other download checks
        self.assertEqual(S.schedule_group("removal-regret"), "Downloads")

    def test_reports_read_the_files_arrtool_writes(self):
        self.assertEqual(S.REPORTS["load"], "load-report.json")
        self.assertEqual(S.REPORTS["blocklist"], "blocklist-report.json")
        self.assertEqual(S.REPORTS["regret"], "removal-regret.json")

    def test_findings_only_when_there_is_something_to_do(self):
        self.assertEqual(S.report_findings("load-report", "LOAD REPORT: 512 RSS calls/day; 2 idle libraries"),
                         "/indexers#rss-load")
        self.assertIsNone(S.report_findings("load-report", "LOAD REPORT: 512 RSS calls/day; 0 idle libraries"))
        self.assertEqual(S.report_findings("blocklist-report", "BLOCKLIST REPORT: 40 entries on 2 libraries; 2 "
                                           "good-tier stall(s)"), "/queue#q-blrep")
        self.assertEqual(S.report_findings("blocklist-report", "BLOCKLIST REPORT: 40 entries on 2 libraries; 2 "
                                           "good-tier stalled or slow"), "/queue#q-blrep")
        self.assertIsNone(S.report_findings("blocklist-report", "BLOCKLIST REPORT: 40 entries on 2 libraries; 0 "
                                            "good-tier stall(s)"))
        self.assertEqual(S.report_findings("removal-regret", "REMOVAL REGRET: 2 of 9 removal(s) scored above what "
                                           "came in later"), "/queue#q-regret")
        self.assertIsNone(S.report_findings("removal-regret", "REMOVAL REGRET: 0 of 9 removal(s) scored above"))


class ScheduleRows(unittest.TestCase):
    def test_rows_say_reads_only_and_link_their_results_once(self):
        h = sched({n: dict(S.DEFAULTS["jobs"][n]) for n in JOBS})
        for n, href in (("load-report", "/indexers#rss-load"), ("blocklist-report", "/queue#q-blrep"),
                        ("removal-regret", "/queue#q-regret")):
            r = row(h, n)
            self.assertTrue(r, n)
            self.assertIn("Only reads.", r)
            self.assertEqual(S.SCHEDULE_RESULTS_PAGE[n], href)
            self.assertEqual(r.count(f"href='{S._e(href)}'"), 1, n)
            self.assertNotIn("[[", r)
            self.assertNotIn(" checked", re.search(r"<input type=checkbox (?:class=sw )?name='en_[^']+'[^>]*>", r).group(0))
        self.assertIn("turn RSS off in Radarr/Sonarr", S.job_label("load-report")[1])
        self.assertIn("Unblocking is yours to do", S.job_label("blocklist-report")[1])
        self.assertIn("loosen a rule", S.job_label("removal-regret")[1])

    def test_turned_on_it_stays_on(self):
        r = row(sched({"load-report": {"enabled": True, "at": "07:55", "weekday": "sun"}}), "load-report")
        self.assertIn("name='en_load-report' checked", r)


class LoadView(unittest.TestCase):
    def test_idle_library_says_what_to_do(self):
        h = S.render_load_report(LOAD, {"enabled": True})
        t = words(h)
        self.assertIn("id=rss-load", h)
        self.assertIn("1 library grabbed nothing in 30 days", t)
        self.assertIn("RSS Sync Interval 0", t)
        self.assertIn("Idle: turn RSS off in Radarr/Sonarr", t)
        self.assertIn("RSS is off", t)                   # sonarr: no grabs, but RSS is off already: not idle
        self.assertIn("every 15 min", t)
        self.assertNotIn("<form", h)                     # no button: nothing changes from here

    def test_never_ran_and_nothing_read(self):
        self.assertEqual(S.render_load_report(None, None), "")
        h = S.render_load_report(None, {"enabled": False})
        self.assertIn("No RSS load report yet.", words(h))
        self.assertIn("It only reads.", h)
        self.assertNotIn("<table", h)
        h = S.render_load_report({"at": "2026-12-13T08:00:00", "instances": {}}, {})
        self.assertIn("No library could be read on that run", h)
        self.assertNotIn("<table", h)
        h = S.render_load_report({"at": "x", "instances": {"r": dict(LOAD["instances"]["sonarr-anime"])}}, {})
        self.assertIn("No library is idle", h)

    def test_escaped(self):
        bad = "<script>x</script>"
        h = S.render_load_report({"at": bad, "instances": {bad: dict(LOAD["instances"]["radarr"],
                                                                      rss_interval=bad)}}, {})
        self.assertNotIn("<script>", h)
        self.assertIn("&lt;script&gt;", h)


class BlocklistView(unittest.TestCase):
    def test_by_reason_gone_indexer_and_stalls(self):
        h = S.render_blocklist_report(BLOCK, {"enabled": True})
        t = words(h)
        self.assertIn("id='q-blrep'", h)
        self.assertIn("<details><summary>", h)          # 1.0.8 A15: information only, folded
        self.assertIn("Queue cleaning: stalled", t)
        self.assertIn("Manually marked as failed", t)
        # A16: one table; the removed indexer in its column, what it means said once
        self.assertIn("4 entries came from indexers you removed", t)
        self.assertIn("OldTracker 4", t)
        self.assertIn("1 good release is blocked only because the download stalled or was slow", t)
        self.assertIn("href='#q-blocklisted'", h)
        self.assertIn("Unblocking is your call", t)
        self.assertNotIn("<form", h)

    def test_empty_states(self):
        self.assertEqual(S.render_blocklist_report(None, None), "")
        h = S.render_blocklist_report(None, {"enabled": False})
        self.assertIn("No blocklist report yet.", words(h))           # A7: no odd capital
        h = S.render_blocklist_report({"at": "x", "instances": {"radarr": {"count": 0, "by_reason": []}}}, {})
        self.assertIn("nothing is blocked", h)
        self.assertNotIn("<table", h)
        h = S.render_blocklist_report({"at": "x", "instances": {}}, {})
        self.assertIn("No library's blocklist could be read", h)
        h = S.render_blocklist_report({"at": "x", "instances": {"radarr": {
            "count": 2, "by_reason": [["Manually marked as failed", 2]], "by_indexer": []}}}, {})
        self.assertIn("None of these were blocked by queue cleaning", h)

    def test_escaped(self):
        bad = "<img src=x>"
        h = S.render_blocklist_report({"at": bad, "instances": {bad: {
            "count": 1, "by_reason": [[bad, 1]], "by_indexer": [[bad, 1]], "indexer_gone": {bad: 1}}}}, {})
        self.assertNotIn("<img", h)


class RegretView(unittest.TestCase):
    def test_regrets_listed_with_what_to_do(self):
        h = S.render_removal_regret(REGRET, {"enabled": True})
        t = words(h)
        self.assertIn("id='q-regret'", h)
        self.assertIn("1 removal of 2 scored higher than what came in later", t)
        self.assertIn("Most were removed as stalled", t)
        self.assertIn(f"href='{S._e(S.SCHEDULE_LINKS['qrules'])}'", h)
        self.assertIn("Arrival", t)
        self.assertNotIn(">Heat<", h)                    # not a regret: not in the list
        self.assertIn("Hours from grab to removal, by indexer", t)
        self.assertIn("26.4", t)
        self.assertNotIn("<form", h)

    def reasons(self, *libs, at="2026-12-20T08:00:00", **more):
        """the lines of the report's reasons. libs: each one's rows"""
        inst = {f"lib{k}": dict({"rows": rows}, **more) for k, rows in enumerate(libs)}
        h = S.render_removal_regret({"at": at, "removals": sum(map(len, libs)), "instances": inst}, {})
        return [re.sub(r"<[^>]+>", "", x) for x in re.findall(r"<li>(.*?)</li>", h)], words(h)

    @staticmethod
    def row(day, category="stalled", **kw):
        return dict({"at": f"2026-12-{day:02d}T08:00:00", "category": category, "movieId": 1, "release": "A.2001.WEB", "score": 100}, **kw)

    def test_what_came_after_by_reason(self):
        """1.2.7 (I4-3): the regrets had no base: how many removals that reason had, and what came of the others"""
        got = {"final": "A.2001.BluRay", "final_score": 200, "regret": False}
        worse = dict(got, final_score=50, regret=True)
        rows = [self.row(1, **got)] * 3 + [self.row(2, **worse)] + [self.row(6), self.row(5)] + [self.row(7)] * 2 + [
            self.row(3, "not_upgrade", **dict(got, final_score=None))]
        lines, t = self.reasons(rows[:4], rows[4:])                          # two libraries, one line a reason
        self.assertEqual(lines, ["Stalled: 8 removed. 4 got a copy later, 1 of them a worse one. 2 where nothing new came in 14 days or more. "
                                 "2 too new to say.",
                                 "Not upgrade: 1 removed. 1 got a copy later, 1 with no known score."])
        self.assertNotIn("%", " ".join(lines))
        self.assertNotIn("because", " ".join(lines))
        self.assertNotIn("Counted here", t)
        no_loss = "Nothing new is no loss when the title already had a file."
        self.assertIn(no_loss, t)
        self.assertNotIn(no_loss, self.reasons(rows[:4])[1])                 # nothing to explain

    def test_a_share_from_20_removals_on(self):
        got = {"final": "A", "final_score": 200, "regret": False}
        self.assertIn("1 got a copy later.", self.reasons([self.row(1, **got)] + [self.row(1)] * 18)[0][0])
        self.assertIn("1 got a copy later (5%).", self.reasons([self.row(1, **got)] + [self.row(1)] * 19)[0][0])

    def test_what_nothing_can_be_matched_to_is_no_nothing(self):
        show = {"movieId": None, "seriesId": 4}
        rows = [self.row(1, release="Show.2026.12.01.WEB", **show), self.row(1, release="Show.S01E02.WEB", **show),
                self.row(1, release="Show.S01.WEB", **show), self.row(1, at="?"), self.row(1, at=None),
                self.row(1, movieId=None), self.row(1, movieId=0)]
        self.assertEqual(self.reasons(rows)[0], ["Stalled: 7 removed. 2 where nothing new came in 14 days or more. "
                                                 "5 can't be told (no time, no title, or no episode in the name)."])

    def test_a_kept_library_is_as_old_as_its_own_reading(self):
        self.assertIn("1 too new to say", self.reasons([self.row(1)], kept_at="2026-12-10T08:00:00")[0][0])
        self.assertIn("1 where nothing new came", self.reasons([self.row(1)])[0][0])

    def test_the_300_rows_and_odd_ones(self):
        lines, t = self.reasons([self.row(1)] * 300, [self.row(1)] * 299)
        self.assertIn("Counted here: at most the last 300 removals of lib0.", t)     # a report from before 1.3.2 doesn't say how many
        self.assertIn("Stalled: 599 removed.", lines[0])
        lines, _ = self.reasons([None, "x", {}, {"category": ["a"]}, self.row(1, None)])
        self.assertEqual(sum(int(re.search(r": (\d+) removed", x).group(1)) for x in lines), 3)

    def test_exactly_300_removals_are_all_of_them(self):
        """1.3.2 (gone-8): the page said only the last 300 were counted, with none left out"""
        self.assertNotIn("Counted here", self.reasons([self.row(1)] * 300, total=300)[1])
        self.assertIn("Counted here: the last 300 of 1,412 removals of lib0.", self.reasons([self.row(1)] * 300, total=1412)[1])

    def test_rows_that_are_no_list_are_no_page_error(self):
        """1.3.2 (gone-7)"""
        for bad in (5, "x", {"a": 1}, True):
            t = words(S.render_removal_regret({"at": "x", "removals": 1, "instances": {"radarr": {"rows": bad}}}, {}))
            self.assertIn("removed 1 download, but no library's history could be read", t)

    def test_no_regrets(self):
        rep = {"at": "x", "removals": 1, "instances": {"radarr": {"rows": [REGRET["instances"]["radarr"]["rows"][1]],
                                                                  "regrets": 0}}}
        h = S.render_removal_regret(rep, {})
        self.assertIn("None of the 1 removal with a later copy scored higher", words(h))

    def test_empty_states(self):
        self.assertEqual(S.render_removal_regret(None, None), "")
        h = S.render_removal_regret(None, {"enabled": False})
        self.assertIn("No removal regret report yet.", words(h))
        h = S.render_removal_regret({"at": "x", "removals": 0, "instances": {}}, {})
        self.assertIn("Queue cleaning had removed nothing as of the last check, so there was nothing to compare", words(h))
        self.assertNotIn("<table", h)
        h = S.render_removal_regret({"at": "x", "removals": 4, "instances": {}}, {})
        self.assertIn("no library's history could be read", h)

    def test_escaped(self):
        bad = "<b onmouseover=x>"
        r = dict(REGRET["instances"]["radarr"]["rows"][0], title=bad, release=bad, category=bad, final=bad)
        h = S.render_removal_regret({"at": bad, "removals": 1, "instances": {bad: {
            "rows": [r], "hours_to_removal_median": {bad: 1}}}}, {})
        self.assertNotIn("<b onmouseover", h)


class OnThePages(unittest.TestCase):
    """the big demo's last Sunday runs, on the pages they belong to"""

    def test_indexers_shows_rss_load(self):
        st, h = get(DEMO.port, "/indexers")
        self.assertEqual(st, 200)
        self.assertIn("<section id=rss-load>", h)
        self.assertIn("grabbed nothing in 30 days", text(h))

    def test_queue_shows_both(self):
        st, h = get(DEMO.port, "/queue")
        self.assertEqual(st, 200)
        self.assertIn("id='q-blrep'", h)
        self.assertIn("id='q-regret'", h)
        self.assertIn("scored higher than what came in later", text(h))
        self.assertLess(h.index("id='q-blrep'"), h.index("id='q-regret'"))

    def test_schedule_rows_on_the_live_page(self):
        st, h = get(DEMO.port, "/settings?tab=schedule")
        self.assertEqual(st, 200)
        for n in JOBS:
            self.assertTrue(row(h, n), n)
        for p in ("/indexers#rss-load", "/queue#q-blrep", "/queue#q-regret"):
            self.assertIn(f"href='{S._e(p)}'", h)


if __name__ == "__main__":
    unittest.main()
