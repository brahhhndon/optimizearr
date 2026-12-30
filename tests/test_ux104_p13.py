"""1.0.4 UX, package P13: time zone, weekly report, Trends, Activity.

- 1.F1 / 1.30: zone_note() says the pages' times are UTC (no TZ set) and how to set TZ, on Status, Setup, About,
  Tasks, the Wanted calendar, the weekly report, Undo an apply and the quiet-hours fields; "" with a real zone.
  wanted_date files an episode's UTC air time on the local day the Calendar uses; a Radarr date stays its day.
  Backup and config-backup times name the zone; the arrs' backup table: whole days, MB, amber past 14 days, Check
  again back to /backups.
- Weekly report: 1.F48 read-only filter for past weeks; 1.F49 the upgrade count says its 30 days; 1.F50 "Disk full
  in", one share once, why there is no forecast; 1.F72 whole numbers; 1.F73 one heading, one x265 share; 3.F19 empty
  past week and "‹" stops at the first history week; 3.F35 job lines link, failing jobs to their log.
- 1.F19 Trends states its real history and has no forecast footnote before a forecast.
- Activity: 1.16 (+ext) one row per Apply from its backup's journal, linked to the backup and Restore…, the Undo
  filter lists it; backup rows reworded; Changes' link opens This tool's changes. 1.F74 the Library filter finds
  Applies and backups, hidden where nothing names a library. 7.19 undo words per action. 7.25 Settings saved (area),
  no doubled prefix, Overnight says it counts job runs. 7.F24 the HTTP call in a Details fold. 3.F20 one empty
  sentence per filter, webhooks with their setup link."""
import contextlib
import datetime
import json
import os
import re
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


@contextlib.contextmanager
def tz(name):
    """the process on another time zone for one block (time.tzset), put back after"""
    had, old = "TZ" in os.environ, os.environ.get("TZ")
    if name is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = name
    time.tzset()
    try:
        yield
    finally:
        if had:
            os.environ["TZ"] = old
        else:
            os.environ.pop("TZ", None)
        time.tzset()


def hist(inst, at, x265, cut, free):
    return {"instance": inst, "at": at, "codec": {"x265": x265, "x264": 100 - x265}, "misscored": 1,
            "cutoff_unmet": cut, "files": 100, "free_bytes": free}


class Zone(unittest.TestCase):
    def test_note_on_utc_and_gone_with_a_zone(self):
        for z in ("UTC", "Etc/UTC", "", ":UTC"):
            with tz(z):
                self.assertTrue(S.zone_is_utc(), z)
                n = S.zone_note()
                self.assertIn("are in UTC", n)
                self.assertIn("Settings → Date and Time", n)
                self.assertIn("Quiet hours are in UTC", S.zone_note("Quiet hours"))
                # one fact a line, the steps a numbered list (the same as Status' card)
                self.assertIn("<ol><li>Settings → Date and Time", n)
                self.assertIn(S.ZONE_STEPS_HTML, S.zone_card())
                self.assertIn("<summary>Set your time zone</summary>", n)
        with tz("America/New_York"):
            self.assertFalse(S.zone_is_utc())
            self.assertEqual(S.zone_note(), "")
            self.assertIn(S.zone_name(), ("EST", "EDT"))
        with tz("Europe/London"):                       # a real zone, even on a winter day at offset 0
            self.assertEqual(S.zone_note(), "")

    def test_when_text_names_the_zone_only_when_asked(self):
        with tz("UTC"):
            h = S.when_text("2026-12-14T00:51:00", zone=True)
            self.assertIn("<time title='2026-12-14 00:51 UTC'>", h)
            self.assertIn("<time title='2026-12-14 00:51'>", S.when_text("2026-12-14T00:51:00"))

    def test_wanted_date_and_calendar_agree(self):
        _testenv.fix_clock(self, S, lambda: datetime.datetime(2026, 12, 14, 12))          # that year, in winter
        ep = {"date": "2026-12-15T01:00:00Z", "ep_id": 5, "season": 1, "episode": 2}   # Monday 8 pm in New York
        mv = {"date": "2026-12-15T00:00:00Z", "kind": "digital"}                        # Radarr: a day, not a time
        with tz("America/New_York"):
            self.assertEqual(S._cal_day(ep), "2026-12-14")
            self.assertIn(">Dec 14</time>", S.wanted_date(ep))
            self.assertIn("2026-12-14 20:00 EST", S.wanted_date(ep))
            self.assertEqual(S._cal_day(mv), "2026-12-15")              # never a day early west of UTC
            self.assertIn(">Dec 15</time>", S.wanted_date(mv))
            cal = S._calendar_html([("sonarr", "sonarr", dict(ep, title="Show", item=1))], "/wanted", {},
                                   today="2026-12-14")
            self.assertIn("Monday 14 December", cal)
            self.assertIn("<p class=mut>Times in EST, 24-hour clock.</p>", cal)          # said once, above the table
            self.assertIn("<th>release</th>", cal)
            self.assertNotIn("are in UTC", cal)
        with tz("UTC"):
            self.assertIn(">Dec 15</time>", S.wanted_date(ep))
            self.assertEqual(S.wanted_date("2002-09-20"), "<time title='2002-09-20'>Sep 20 2002</time>")
            cal = S._calendar_html([("sonarr", "sonarr", dict(ep, title="Show", item=1))], "/wanted", {})
            self.assertIn("Air times and days here are in UTC", cal)

    def test_overnight_and_quiet_hours_read_local_time(self):
        t = datetime.datetime(2026, 12, 14, 21, 0)
        a, b = S.overnight_window(t)
        self.assertEqual((a, b), (datetime.datetime(2026, 12, 13, 20, 0), datetime.datetime(2026, 12, 14, 8, 0)))
        self.assertTrue(S.arrtool.in_quiet_hours("22:00-07:00", datetime.datetime(2026, 12, 14, 23, 0)))
        self.assertIn("local time", S.arrtool.in_quiet_hours.__doc__)

    def test_about_names_the_zone(self):
        with tz("UTC"):
            h = S.render_about({"now": "2026-12-14T02:10:00", "versions": {}}, {})
            self.assertIn("Dec 14 02:10 UTC (no zone set, or TZ is not a zone name)", h)
            self.assertIn("are in UTC", h)
        with tz("America/New_York"):
            h = S.render_about({"now": "2026-12-14T02:10:00", "versions": {}}, {})
            self.assertRegex(h, r"Dec 14 02:10 E[SD]T<")
            self.assertNotIn("are in UTC", h)

    def test_template_and_install_doc_say_the_same(self):
        root = os.path.dirname(HERE)
        with open(os.path.join(root, "unraid", "optimizearr.xml")) as fh:
            xml = fh.read()
        self.assertNotIn("Blank: Unraid passes its own", xml)
        # 1.0.7: no TZ entry (an empty one gave TZ=, so UTC); Unraid passes its own zone to a template without one
        self.assertNotIn('Target="TZ"', xml)
        self.assertIn("Settings → Date and Time", xml)
        with open(os.path.join(root, "docs", "install.md")) as fh:
            doc = fh.read()
        self.assertIn("### Time zone", doc)
        self.assertIn("Settings → Date and Time", doc)
        with open(os.path.join(root, "Dockerfile")) as fh:
            self.assertIn("TZ=UTC", fh.read())              # the image default stays


class DemoPagesSayTheZone(unittest.TestCase):
    """the big demo runs on UTC, as a container with no TZ does: each page names it once"""

    def test_pages(self):
        for path in ("/", "/setup", "/system/about", "/system/tasks", "/wanted?all=1&tab=calendar",
                     "/report/weekly", "/backups", "/settings?tab=notifications", "/settings?tab=schedule"):
            st, h = get(DEMO.port, path)
            self.assertEqual(st, 200, path)
            # Status and Notifications carry it as the amber "Times are in UTC" card with its steps (round 26, A11)
            self.assertEqual(h.count("class='mut zone'") + h.count("<section class=warn id=tz>"), 1, path)
            self.assertIn("Settings → Date and Time", text(h), path)

    def test_status_note_is_not_a_problem(self):
        _, h = get(DEMO.port, "/")
        self.assertNotIn("are in UTC", h.split("class='mut zone'")[0][-400:].replace("zone", ""))
        self.assertNotIn("time zone", " ".join(re.findall(r"class=(?:warn|bad)[^>]*>([^<]*)", h)).lower())


class Backups(unittest.TestCase):
    def test_arr_backup_table(self):
        rep = {"at": "2026-12-14T03:00:00", "instances": {
            "radarr": {"backup": "radarr_backup.zip", "ok": True, "made": "2025-10-01T19:13:12", "size": 2_400_000,
                       "age_days": 443.7, "result": []},
            "sonarr": {"backup": "sonarr_backup.zip", "ok": True, "made": "2026-12-10T19:13:12",
                       "size": 1_500_000_000, "age_days": 3.5, "result": []}}}
        job = {"enabled": True}
        with tz("UTC"):
            h = S.render_backup_check(rep, job)
        self.assertIn("2.4 MB", h)
        self.assertNotIn("0 GB", h)
        self.assertRegex(h, r"1\.5\sGB")
        self.assertNotIn("443.7", h)
        self.assertNotIn("3.5 days", h)
        self.assertIn("The newest backup is 443 days old", h)
        self.assertIn("<td class=warn>reads back fine", h)                   # old: amber, never a green OK
        self.assertIn("<td class=ok>reads back fine", h)
        self.assertIn(" UTC'>", h)
        seen = []
        with mock.patch.object(S, "run_now_cell", lambda *a: seen.append(a) or ""):
            S.render_backup_check(rep, job)
        self.assertEqual(seen[-1][2:], ("/backups", "Check again"))       # back to /backups, not /apps
        self.assertEqual(S.backup_size_text(0.4e6), "0.4 MB")
        self.assertEqual(S.backup_size_text(25e6), "25 MB")

    def test_backup_and_config_times_name_the_zone(self):
        x = {"name": "pre-apply-20261214-005100", "label": "pre-apply", "ts": "20261214-005100",
             "at": "2026-12-14 00:51:00", "instances": ["radarr"], "path": "/nonexistent"}
        with tz("UTC"):
            self.assertIn("00:51 UTC'", S.backup_title(x))
            h = S.render_backups([x])
            self.assertIn("2026-12-14 00:51 UTC", h)
            self.assertIn("Backup times are in UTC", h)
            c = S.render_config_backups([{"name": "instances-20261214-005100.json", "at": "2026-12-14T00:51:00",
                                          "size": 900}])
            self.assertIn("<time title='2026-12-14 00:51 UTC'>", c)


class Weekly(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def write_history(self, now, rows):
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        for inst, back, x265, cut, free in rows:
            at = now - datetime.timedelta(days=back)
            with open(os.path.join(d, f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(hist(inst, at.isoformat(timespec="seconds"), x265, cut, free)) + "\n")

    def test_past_weeks_leave_read_only_out_too(self):
        svc = self.service(jobs={})
        now = svc.clock()
        self.write_history(now, [(n, b, 50, 10, 5e12) for n in ("radarr", "sonarr") for b in (10, 9, 8, 1)])
        with mock.patch.object(S, "read_only_libs", lambda cfg: (["sonarr"], ["radarr"])):
            past = svc.weekly_past(1)
            cur = svc.weekly_data()
        self.assertEqual(list(past["libraries"]), ["radarr"])
        self.assertEqual(list(cur["libraries"]), ["radarr"])
        self.assertEqual(past["not_checked"], ["sonarr"])

    def test_counts_links_and_one_share(self):
        svc = self.service(jobs={})
        now = svc.clock()
        self.write_history(now, [(n, b, x, c, 5e12 - b * 1e10) for n in ("radarr", "sonarr")
                                 for b, x, c in ((30, 40, 200), (27, 50, 180), (13, 55, 165), (8, 60, 150), (0, 70, 148))])
        with open(os.path.join(self.state, "upgrades.json"), "w") as fh:
            json.dump({"days": 30, "instances": {"radarr": {"counts": {"up": 2870}}}}, fh)
        w = svc.weekly_data()
        self.assertIn("2,870 upgrades in 30 days", w["headline"])           # 1.F49: never read as this week's
        self.assertTrue(any(x.startswith("upgrades imported in 30 days") for x in w["robots"]))
        self.assertEqual(len(w["robots"]), len(w["robot_links"]))
        h = S.render_weekly(w)
        # 1.1.2 (R19-12): the h1 says the current week is still running; R2-E (S07-10): the browser tab says the same
        self.assertEqual(h.count("Week of"), 0)
        self.assertEqual(h.count("This week so far ("), 2)
        self.assertIn("2,870 better", " ".join(w["robots"]))
        self.assertNotIn("<h2>Week of", h)
        self.assertIn("(one share for every library).</p>", h)                # one share: a line, not a column
        self.assertNotIn("<th>Disk full in</th>", h)
        self.assertIn(">\u22122 · about", h)                              # 1.F72: whole numbers; a true minus
        self.assertNotIn("-2.0", h)
        self.assertNotIn("+0.0", h)
        # one x265 share: the gauge says the same number as the headline, to one decimal
        self.assertIn(f">{w['x265_pct']}%<", h)
        self.assertNotIn("<span>x265 share</span>", h)
        self.assertIn("in 30 days", h)
        self.assertRegex(h, r"<li>Titles searched [^<]*: <a href='/search'>")     # 3.F35: only the count a link
        self.assertIn("<h2>What the jobs did</h2>", h)

    def test_the_old_share_is_weighed_by_the_files_of_then(self):
        """F1-8: 100 of 200 files were x265; a library of x264 then grew by a thousand files"""
        libs = {"a": {"x265_now": 100.0, "x265_4w": 100.0, "files": 100, "files_4w": 100},
                "b": {"x265_now": 0.0, "x265_4w": 0.0, "files": 1100, "files_4w": 100}}
        self.assertEqual(S.x265_share_change(libs), (50.0, -41.7))
        del libs["b"]["files_4w"]
        self.assertEqual(S.x265_share_change(libs), (8.3, 0.0))              # not known then: by today's, as before
        svc = self.service(jobs={})
        self.write_history(svc.clock(), [("radarr", 28, 40, 200, 5e12), ("radarr", 0, 70, 148, 5e12)])
        self.assertGreater(svc.weekly_data()["libraries"]["radarr"]["files_4w"], 0)

    def test_the_weeks_own_upgrades(self):
        """F1-5: the headline, the tile and the jobs line count 7 days, with 30 days beside them"""
        svc = self.service(jobs={})
        self.write_history(svc.clock(), [("radarr", 0, 70, 148, 5e12)])

        def report(**week):
            with open(os.path.join(self.state, "upgrades.json"), "w") as fh:
                json.dump({"days": 30, "instances": {"radarr": {"counts": {"up": 2870, "new": 40}, **week},
                                                     "sonarr": {"counts": {"up": 8}, "counts_7d": {"up": 2}}}}, fh)
            return svc.weekly_data()
        w = report(counts_7d={"up": 61, "new": 5})
        self.assertIn(" · 63 upgrades in 7 days · ", w["headline"])
        self.assertIn("upgrades imported in 7 days: 63 better, 5 new (in 30 days 2,878 better, 40 new)", w["robots"])
        h = S.render_weekly(w)
        self.assertIn("<span>Upgrades, 7 days</span><b>63</b><small>better copies imported; 2,878 in 30 days</small>", h)
        self.assertIn("<b>0</b>", S.render_weekly(report(counts_7d={}) | {"upgrades_7d": {"up": 0}}))
        w = report()                                              # one library's report is from before the week's count
        self.assertIn("2,878 upgrades in 30 days", w["headline"])
        self.assertIn("<span>Upgrades, 30 days</span><b>2,878</b>", S.render_weekly(w))

    def test_one_share_forecast_once_and_why_none(self):
        lv = {n: {"x265_now": 50.0, "x265_4w": None, "cutoff_now": 5, "cutoff_7d": None, "days_left": None,
                  "free": 5e12, "files": 10, "history_ok": False} for n in ("a", "b")}
        h = S.render_weekly({"week": "2026-W50", "headline": "", "libraries": lv, "needs_you": [], "robots": []})
        self.assertEqual(h.count("not enough history yet</b>"), 1)
        self.assertIn(">Disk: <b>not enough history yet</b>", h)               # F1-8: never "Disk full in not enough"
        timed = {n: dict(v, days_left=40.0, pace="recent") for n, v in lv.items()}
        self.assertIn(">Disk full in <b>about", S.render_weekly({"week": "2026-W50", "libraries": timed, "needs_you": [], "robots": []}))
        self.assertNotIn("<th>Disk full in</th>", h)
        self.assertIn(S.FORECAST_WAIT_DISK, h)
        lv["b"] = dict(lv["b"], free=4e12, history_ok=True)
        h = S.render_weekly({"week": "2026-W50", "headline": "", "libraries": lv, "needs_you": [], "robots": []})
        self.assertIn("<th>Disk full in</th>", h)
        self.assertIn(">not filling up</div>", h)

    def test_failing_job_links_its_log(self):
        svc = self.service(jobs={"audit": {"enabled": True}})
        with mock.patch.object(S, "job_failing", lambda n, j: n == "audit"), \
                mock.patch.object(svc, "jobs_now", lambda: {"audit": {"rc": 1, "last": "2026-12-14T03:00:00"}}):
            w = svc.weekly_data()
        i = next(i for i, x in enumerate(w["robots"]) if x.startswith("failed last time"))
        self.assertIn("job=audit", w["robot_links"][i])
        h = S.render_weekly(w)
        self.assertIn("<li class=bad>Failed last time: <a href='/system/logs?job=audit'>Library audit</a>", h)

    def test_empty_past_week_and_pager_stops(self):
        svc = self.service(jobs={})
        now = svc.clock()
        self.write_history(now, [("radarr", b, 50, 10, 5e12) for b in (3, 2, 1, 0)])
        back = S.history_weeks_back(self.state, now)
        self.assertIn(back, (0, 1))
        self.assertIsNone(S.history_weeks_back(os.path.join(self.tmp, "none"), now))
        old = svc.weekly_past(5)
        h = S.render_weekly(old, 5)
        self.assertIn("No audit history for this week yet", h)
        self.assertNotIn("weeks_ago=6", h)                                # no "‹" past the first history week
        self.assertNotIn("weeks_ago=1'>‹", S.weekly_pager(0, "2026-W50", 0))
        self.assertIn("weeks_ago=1'>‹", S.weekly_pager(0, "2026-W50", 1))
        self.assertNotIn("weeks_ago=2'>‹", S.weekly_pager(1, "2026-W50", 1))


class Trends(unittest.TestCase):
    def lib(self, first, days_left=None):
        return {"files": 10, "x265_now": 50, "misscored_now": 1, "misscored": [1, 1], "cutoff_now": 1,
                "cutoff_unmet": [1, 1], "free_now": None, "free": [], "days_left": days_left, "codec": {},
                "at": "2026-12-14T03:00:00", "first": first}

    def test_real_span_and_no_forecast_note_before_one(self):
        now = datetime.datetime(2026, 12, 14, 12, 0)
        self.assertEqual(S.trends_span({"a": self.lib("2026-12-09T03:00:00")}, now),
                         ("history since Dec 9, 5 days", "since Dec 9"))
        self.assertEqual(S.trends_span({"a": self.lib("2026-08-01T03:00:00")}, now),
                         ("90 days of history", "last 90 days"))
        h = S.render_trends({"a": self.lib((datetime.datetime.now() - datetime.timedelta(days=5)).isoformat())}, [])
        self.assertNotIn("90 days", h)
        self.assertIn("since ", h)
        self.assertNotIn("Forecasts are a straight line", h)
        self.assertIn("appears after about 2 weeks", h)
        h = S.render_trends({"a": self.lib((datetime.datetime.now() - datetime.timedelta(days=20)).isoformat(),
                                           days_left=300)}, [])
        self.assertIn("Forecasts are a straight line", h)

    def test_trends_series_carry_their_first_point(self):
        import tempfile
        import shutil
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, "history"))
            now = datetime.datetime.now()
            with open(os.path.join(d, "history", f"{now:%Y-%m}.jsonl"), "w") as fh:
                for back in (2, 1, 0):
                    at = (now - datetime.timedelta(days=back, hours=1)).isoformat(timespec="seconds")
                    fh.write(json.dumps(hist("radarr", at, 50, 1, 5e12)) + "\n")
            libs, _ = S.trends(d, 90)
            self.assertTrue(libs["radarr"]["first"] < libs["radarr"]["at"])
        finally:
            shutil.rmtree(d)


class Activity(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def backup(self, name, journal, insts=("radarr", "sonarr")):
        p = os.path.join(self.tmp, name)
        os.makedirs(p)
        for i in insts:
            with open(os.path.join(p, f"{i}.json"), "w") as fh:
                fh.write("{}")
        with open(os.path.join(p, "journal.jsonl"), "w") as fh:
            for r in journal:
                fh.write(json.dumps(r) + "\n")
        return p

    def test_apply_row_from_its_backup_journal(self):
        j = [{"at": "2026-12-14T10:00:01", "instance": "radarr", "method": "PUT", "path": "/api/v3/customformat/1",
              "phase": "attempt"},
             {"at": "2026-12-14T10:00:01", "instance": "radarr", "method": "PUT", "path": "/api/v3/customformat/1",
              "phase": "ok"},
             {"at": "2026-12-14T10:00:02", "instance": "sonarr", "method": "POST", "path": "/api/v3/customformat",
              "phase": "ok"},
             {"at": "2026-12-14T10:00:03", "instance": "sonarr", "method": "PUT", "path": "/api/v3/qualityprofile/2",
              "phase": "error", "error": "400"}]
        self.backup("pre-apply-20261214-100000", j)
        self.assertEqual(S.backup_run_detail(os.path.join(self.tmp, "pre-apply-20261214-100000")),
                         {"changes": 2, "libraries": ["radarr", "sonarr"], "failed": 1, "unknown": 0})
        svc = mock.Mock(state_dir=self.tmp)
        svc.backups = lambda: S.Service.backups(svc)
        bs = S.Service.activity_backups(svc)
        ev = S.history_events([], bs, [], ["instances-20261214-090000.json"], {"radarr": {}, "sonarr": {}},
                              {"instances-20261214-090000.json": "Before a save: Schedule, 2 changes"})
        kinds = [e["kind"] for e in ev]
        self.assertEqual(kinds[:2], ["apply", "backup"])                  # the Apply first, its backup under it
        a = ev[0]
        self.assertEqual(a["what"], "Apply: 2 changes in radarr, sonarr")
        self.assertEqual(a["result"], "1 write failed")
        self.assertTrue(a["bad"])
        self.assertEqual(ev[1]["what"], "Backup taken before the Apply")
        h = S.render_history(ev, libs={"radarr": {}, "sonarr": {}})
        self.assertIn("Applies<span class=sr> </span><span class=c>1</span>", h)
        self.assertIn("href='/backups?show=pre-apply-20261214-100000#b-pre-apply-20261214-100000'>Its backup and "
                      "Restore…</a>", h)
        self.assertIn("title='pre-apply-20261214-100000'", h)            # the folder name only on hover
        self.assertIn("Settings saved (Schedule, 2 changes)", h)
        self.assertNotIn("old copy: instances", h)
        # the Undo filter lists the restorable Apply
        u = S.render_history(ev, "undo", libs={"radarr": {}, "sonarr": {}})
        self.assertIn("Undo<span class=sr> </span><span class=c>1</span>", u)
        self.assertIn("Restore… on Undo an apply</a>", u)
        self.assertNotIn("Nothing to undo", u)
        # 1.F74: the Library filter finds the Apply and its backup by the libraries they hold
        f = S.render_history(ev, lib="sonarr", libs={"radarr": {}, "sonarr": {}})
        self.assertIn("Apply: 2 changes", f)
        self.assertIn("Backup taken before the Apply", f)
        self.assertNotIn("Settings saved", f)
        self.assertIn("Only entries about sonarr", f)
        # no Library select where nothing names one
        c = S.render_history(ev, "config", libs={"radarr": {}, "sonarr": {}})
        self.assertNotIn("name=lib", c)

    def test_changes_link_opens_this_tools_changes(self):
        src = _testenv.service_source()
        self.assertIn('"Changes": (("/what-if", "What if", "what-if"), ("/activity", "Activity log", "activity"))', src)

    def test_doubled_prefix_and_call_in_details(self):
        rows = [{"journal": "actions-20261214.jsonl", "at": "2026-12-14T10:00:00", "instance": "prowlarr",
                 "method": "PUT", "path": "/api/v1/indexer/4", "phase": "ok", "error": "",
                 "what": "prowlarr: Prowlarr: Harbor: Enabled on → off", "item": None},
                {"journal": "leaving-soon-20261214-100000.jsonl", "at": "2026-12-14T09:00:00", "instance": "plex",
                 "method": "PUT", "path": "/library/collections/1/items", "phase": "ok", "error": "", "what": "",
                 "item": None}]
        ev = S.history_events(rows, [], [], [])
        self.assertEqual(ev[0]["what"], "prowlarr: Harbor: Enabled on → off")
        h = S.render_history(ev, files=[{"journal": "actions-20261214.jsonl", "path": "/x/actions-20261214.jsonl",
                                         "rows": 1, "unknown": 0}], cmd=lambda a: " ".join(a))
        # Round 26 J19: a plain line first, then the call
        self.assertIn("<details class='mut call'><summary>Details</summary><p class=cwords>Changed the Leaving Soon "
                      "collection in Plex</p><code>PUT /library/collections/1/items", h)
        self.assertNotIn("title='PUT /library", h)
        # 7.19: the journal's undo in words for what it did
        self.assertIn("change it back in Prowlarr", h)
        self.assertNotIn("no undo (removals", h)

    def test_undo_words(self):
        self.assertIn("stays removed", S.journal_undo_words("queue-20261214-100000.jsonl"))
        self.assertIn("This was an undo", S.journal_undo_words("leaving-soon-undo-20261214-100000.jsonl"))
        self.assertIn("only asked Radarr/Sonarr to look", S.journal_undo_words(
            "actions-20261214.jsonl", [{"jcall": "POST /api/v3/command"}]))
        self.assertIn("title's page", S.journal_undo_words("actions-20261214.jsonl",
                                                           [{"jcall": "PUT /api/v3/movie/7"}]))
        self.assertIn("by hand", S.journal_undo_words("actions-20261214.jsonl", []))

    def test_each_empty_filter_says_its_own(self):
        seen = set()
        for k, _ in S.HISTORY_KINDS:
            if k in ("undo", "overnight"):
                continue
            h = S.render_history([], k)
            m = re.search(r"<section class=empty><h2>([^<]*)</h2>", h)
            self.assertTrue(m, k)
            seen.add(m.group(1))
        self.assertEqual(len(seen), len([k for k, _ in S.HISTORY_KINDS if k not in ("undo", "overnight")]))
        w = S.render_history([], "webhook")
        self.assertIn("href='/settings?tab=integrations#webhooks'", w)
        self.assertIn("Nothing yet", S.render_history([]))

    def test_overnight_says_it_counts_job_runs(self):
        start, end = datetime.datetime(2026, 12, 13, 20), datetime.datetime(2026, 12, 14, 8)
        h = S.render_history([], "overnight", overnight=([], start, end))
        self.assertIn("All entries holds these rows too, and the runs that failed at other hours", h)                 # 1.1.2 (R19-10)
        self.assertIn("Nothing last night", h)


class DemoActivity(unittest.TestCase):
    def test_last_nights_numbers_over_http(self):
        """1.2.0, item 9: the page counts what it reads, and only= reaches the list"""
        st, h = get(DEMO.port, "/activity?kind=overnight")
        self.assertEqual(st, 200)
        self.assertIn(": what this list holds</summary>", h)
        for bad in ("zzz", "%3Cb%3E"):
            self.assertEqual(get(DEMO.port, "/activity?kind=overnight&only=" + bad)[0], 200)
            self.assertNotIn("one number", get(DEMO.port, "/activity?kind=overnight&only=" + bad)[1])
        for k in S.NIGHT_ONLY:
            # with a text, so the filter bar is there at any hour of the day the test runs
            st, one = get(DEMO.port, "/activity?kind=overnight&q=zzz&only=" + k)
            self.assertEqual((st, f"name='only' value='{k}'" in one), (200, True), k)

    def test_demo_applies_show(self):
        st, h = get(DEMO.port, "/activity")
        self.assertEqual(st, 200)
        t = text(h)
        self.assertIn("Apply: ", t)
        self.assertIn("Its backup and Restore…", t)
        self.assertNotIn("arr settings saved", t)
        st, h = get(DEMO.port, "/activity?kind=undo")
        self.assertIn("Restore… on Undo an apply", text(h))


class ReviewFixes(C.ServiceBase):
    """the P13 review's findings: past weeks to their Sunday, undo words by resource, one count per Apply, Apply
    config notes, a mistyped TZ, no free-space reading, one day count in the arr backup table"""
    state = property(lambda self: self.cfg["state_dir"])

    def write_at(self, rows):
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        for inst, at, free in rows:
            r = hist(inst, at.isoformat(timespec="seconds"), 50, 10, free)
            with open(os.path.join(d, f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(r) + "\n")

    def test_first_point_later_in_its_week_than_today(self):
        now = datetime.datetime(2026, 12, 14, 9, 0)                    # a Monday morning
        first = datetime.datetime(2026, 11, 27, 3, 0)                  # a Friday, 3 weeks back
        self.write_at([("radarr", first + datetime.timedelta(days=i), 5e12) for i in range(0, 18)])
        svc = self.service(jobs={})
        back = S.history_weeks_back(self.state, now)
        self.assertEqual(back, 3)
        for k in range(1, back + 1):
            d = svc.weekly_past(k, now)
            self.assertTrue(d["libraries"], k)                          # every week "‹" offers has numbers
            self.assertNotIn("No audit history for this week yet", S.render_weekly(d, k))
        self.assertEqual(svc.weekly_past(3, now)["at"], "2026-11-29T23:59:59")   # that week's Sunday
        self.assertNotIn("weeks_ago=4", S.render_weekly(svc.weekly_past(3, now), 3))
        self.assertFalse(svc.weekly_past(4, now)["libraries"])

    def test_read_only_week_is_not_empty_and_not_counted(self):
        now = datetime.datetime(2026, 12, 14, 9, 0)
        self.write_at([("sonarr", datetime.datetime(2026, 11, 24, 3), 5e12),
                       ("radarr", datetime.datetime(2026, 12, 8, 3), 5e12)])
        svc = self.service(jobs={})
        with mock.patch.object(S, "read_only_libs", lambda cfg: (["sonarr"], ["radarr"])):
            d = svc.weekly_past(3, now)
            self.assertEqual(d["weeks_back"], 1)                        # sonarr's week isn't one "‹" leads to
        self.assertTrue(d["only_read_only"])
        h = S.render_weekly(d, 3)
        self.assertNotIn("No audit history for this week yet", h)
        self.assertIn("Not checked: sonarr (Read only)", h)
        self.assertEqual(S.history_weeks_back(self.state, now), 3)

    def test_no_free_space_reading(self):
        now = datetime.datetime(2026, 12, 14, 9, 0)
        self.write_at([("radarr", now - datetime.timedelta(days=b), None) for b in (6, 4, 2, 0)])
        v = S.weekly_numbers(self.state, now)["radarr"]
        self.assertFalse(v["history_ok"])
        self.assertEqual(S._weekly_disk(v), "no free-space reading")
        self.assertEqual(S._weekly_disk({"free": 5e12, "history_ok": True}), "not filling up")
        self.assertEqual(S._weekly_disk({"free": 5e12, "history_ok": False}), "not enough history yet")


class UndoWordsByResource(unittest.TestCase):
    def words(self, call, what=""):
        return S.journal_undo_words("actions-20261214.jsonl", [{"jcall": call, "what": what}])

    def test_resource_not_substring(self):
        self.assertEqual(S.undo_resource("/api/v3/moviefile/editor?x=1"), "moviefile/editor")
        for call in ("PUT /api/v3/moviefile/editor", "PUT /api/v3/moviefile/12", "PUT /api/v3/episodefile/3"):
            w = self.words(call)
            self.assertIn("quality or language", w, call)
            self.assertNotIn("monitor", w.lower(), call)
        self.assertIn("can't be put back", self.words("DELETE /api/v3/moviefile/12"))
        w = self.words("DELETE /api/v3/movie/7?deleteFiles=true")
        self.assertIn("A title removed from Radarr/Sonarr", w)
        self.assertIn("Exclusions", self.words("POST /api/v3/importlistexclusion"))
        self.assertIn("Exclusions", self.words("POST /api/v3/exclusions"))
        self.assertIn("blocklist", self.words("POST /api/v3/history/failed/9"))
        self.assertIn("taken off Radarr/Sonarr's blocklist", self.words("DELETE /api/v3/blocklist/9"))
        self.assertIn("held download", self.words("POST /api/v3/queue/grab/4"))
        self.assertIn("stays removed", self.words("DELETE /api/v3/queue/4"))
        self.assertIn("change it back in Prowlarr", self.words("PUT /api/v1/indexer/4"))
        self.assertIn("torrent client", self.words("POST /api/v2/torrents/pause"))

    def test_title_put_says_monitor_only_when_the_row_does(self):
        self.assertIn("Monitor… or Unmonitor…", self.words("PUT /api/v3/movie/editor", "radarr: Unmonitor 3 movies"))
        w = self.words("PUT /api/v3/series/7", "sonarr: Quality profile HD → UHD")
        self.assertNotIn("monitor", w.lower())
        self.assertIn("title's page", w)

    def test_cross_seed_words_are_reached(self):
        self.assertIsNone(S.journal_undo("cross-seed-20261214.jsonl", "/x"))
        self.assertIn("only asked cross-seed", S.journal_undo_words("cross-seed-20261214.jsonl"))


class OneCountPerApply(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def test_activity_and_undo_heading_agree(self):
        name = "pre-apply-20261214-100000"
        p = os.path.join(self.tmp, name)
        os.makedirs(p)
        with open(os.path.join(p, "radarr.json"), "w") as fh:
            fh.write("{}")
        with open(os.path.join(p, "apply.log"), "w") as fh:
            fh.write("--- applying radarr (122 changes)\n--- applying sonarr (0 changes)\n")
        with open(os.path.join(p, "journal.jsonl"), "w") as fh:
            for i in range(3):
                fh.write(json.dumps({"at": "2026-12-14T10:00:01", "instance": "radarr", "method": "PUT",
                                     "path": "/api/v3/movie/editor", "phase": "ok"}) + "\n")
            fh.write(json.dumps({"at": "2026-12-14T10:00:02", "instance": "radarr", "method": "PUT",
                                 "path": "/api/v3/movie/editor", "phase": "error", "error": "500"}) + "\n")
        self.assertEqual(S.backup_run_summary(p), {"changes": 122, "libraries": 1})
        self.assertEqual(S.backup_run_detail(p), {"changes": 122, "libraries": ["radarr"], "failed": 1, "unknown": 0})
        svc = mock.Mock(state_dir=self.tmp)
        svc.backups = lambda: S.Service.backups(svc)
        ev = S.history_events([], S.Service.activity_backups(svc), [], [])
        self.assertEqual(ev[0]["what"], "Apply: 122 changes in radarr")
        self.assertEqual(ev[0]["result"], "1 write failed")
        x = dict(S.Service.backups(svc)[0], summary=S.backup_run_summary(p))
        self.assertIn("122 changes in 1 library", S.backup_title(x))

    def test_journal_only_and_none(self):
        p = os.path.join(self.tmp, "x")
        os.makedirs(p)
        self.assertIsNone(S.backup_run_summary(p))
        self.assertIsNone(S.backup_run_detail(p))
        with open(os.path.join(p, "journal.jsonl"), "w") as fh:
            fh.write(json.dumps({"instance": "radarr", "method": "POST", "path": "/api/v3/customformat",
                                 "phase": "ok"}) + "\n")
        self.assertEqual(S.backup_run_summary(p), {"changes": 1, "libraries": 1})
        self.assertEqual(S.backup_run_detail(p)["changes"], 1)


class ConfigApplyNote(unittest.TestCase):
    def test_apply_prefix(self):
        c1, c2 = "instances-20261214-090000.json", "instances-20261214-080000.json"
        ev = S.history_events([], [], [], [c1, c2], None, {c1: "Before an Apply: Upgrade search, 1 change",
                                                           c2: "Before an Apply"})
        whats = [e["what"] for e in ev]
        self.assertIn("Settings changed by an Apply (Upgrade search, 1 change)", whats)
        self.assertIn("Settings changed by an Apply", whats)
        self.assertFalse(any("Before an" in w for w in whats))


class MistypedZone(unittest.TestCase):
    def test_typo_falls_back_to_utc_and_says_so(self):
        # the C library's own fallback: these hosts (the image, CI, a Mac) all have a zoneinfo folder
        self.assertTrue(any(os.path.isdir(d) for d in S.ZONEINFO_DIRS))
        for z in ("Nope/Zone", "New_York"):
            with tz(z):
                self.assertTrue(S.zone_is_utc(), z)
                self.assertIn("none set, or TZ isn't a zone name", S.zone_note())
        with tz("Europe/London"):                                       # a real zone, offset 0 in winter
            self.assertFalse(S.zone_is_utc())
        with tz("America/New_York"):
            self.assertFalse(S.zone_is_utc())
        self.assertFalse(S.tz_name_missing("EST5EDT,M3.2.0,M11.1.0"))  # a POSIX rule, not a name
        self.assertFalse(S.tz_name_missing("../etc/passwd"))
        with mock.patch.object(S, "ZONEINFO_DIRS", ("/nonexistent-zoneinfo",)):
            self.assertFalse(S.tz_name_missing("Nope/Zone"))           # nothing to tell by: never claimed


class ArrBackupOneDayCount(unittest.TestCase):
    def test_cell_and_amber_line_agree(self):
        _testenv.fix_clock(self, S, lambda: datetime.datetime(2026, 12, 14, 12))      # else "checked 15 days ago" from Dec 29
        rep = {"at": "2026-12-14T03:00:00", "instances": {
            "radarr": {"backup": "r.zip", "ok": True, "made": "2026-11-29T12:00:00", "size": 2_000_000,
                       "age_days": 14.6, "result": []}}}
        with tz("UTC"):
            h = S.render_backup_check(rep, None)
        self.assertIn(">14 days ago</time>", h)
        self.assertIn("The newest backup is 14 days old", h)
        self.assertNotIn("15 days", h)
        self.assertIn("<time title='2026-11-29 12:00 UTC'>", h)


if __name__ == "__main__":
    unittest.main()
