"""Trends, summary, metrics, activity. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402


def hist_line(inst, at, x265, x264, mis, cut, free):
    return {"at": at, "instance": inst, "app": "radarr", "files": x265 + x264, "bytes": 1e12,
            "codec": {"x265": x265, "x264": x264}, "misscored": mis, "cutoff_unmet": cut, "missing": 1,
            "free_bytes": free}


class Helpers(unittest.TestCase):
    def test_sparks_and_forecast(self):
        self.assertIn("<polyline", S.spark_svg([1, 3, 2], "x"))
        self.assertIn("-", S.spark_svg([1], "x"))
        day = 86400
        self.assertEqual(S.forecast_days([(0, 100.0), (day, 90.0), (2 * day, 80.0), (3 * day, 70.0)]), 7.0)
        self.assertIsNone(S.forecast_days([(0, 100.0), (day, 110.0), (2 * day, 120.0)]))       # growing
        self.assertIsNone(S.forecast_days([(0, 100.0), (60, 90.0), (120, 80.0)]))               # too short a span

    def test_x265_share(self):
        self.assertEqual(S.x265_share({"codec": {"x265": 3, "x264": 1}}), 75.0)
        self.assertIsNone(S.x265_share({"codec": {}}))


class ServicePages(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def write_history(self):
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        now = datetime.datetime.now()
        with open(os.path.join(d, f"{now:%Y-%m}.jsonl"), "w") as fh:
            for i in range(-3, 5):
                at = (now - datetime.timedelta(days=5 - i)).isoformat(timespec="seconds")
                for n in ("radarr", "sonarr"):
                    fh.write(json.dumps(hist_line(n, at, 50 + i * 5, 50 - i * 5, 10 - i, 100 - i, 5e12 - i * 1e11))
                             + "\n")
            fh.write("not json\n")

    def test_summary_metrics_trends(self):
        svc = self.service(jobs={})
        self.write_history()
        with open(os.path.join(self.state, "verified.json"), "w") as fh:
            json.dump({"at": S.iso(svc.clock())}, fh)
        s = svc.summary()
        self.assertTrue(s["ok"])
        self.assertEqual(s["x265_pct"], 70.0)
        # docs/dashboards.md's table names every field, and no other
        with open(os.path.join(os.path.dirname(HERE), "docs", "dashboards.md"), encoding="utf-8") as fh:
            table = fh.read().split("## What `/api/summary` returns")[1].split("\n## ")[0]
        self.assertEqual({x.split("`")[1] for x in table.splitlines() if x.startswith("| `")}, set(s))
        self.assertEqual(s["misscored"], 12)
        self.assertEqual({x["name"] for x in s["libraries"]}, {"radarr", "sonarr"})
        self.assertTrue(all(x["days_left"] for x in s["libraries"]))
        met = svc.metrics()
        self.assertIn('optimizearr_x265_ratio{library="radarr"} 0.7', met)
        self.assertIn("optimizearr_up 1", met)
        self.assertIn("# TYPE optimizearr_misscored gauge", met)
        page = S.render_trends(*S.trends(self.state))
        self.assertIn("<polyline", page)
        self.assertIn("(one share for every library)", page)
        self.assertIn("weeks left", page)

    def test_summary_without_history(self):
        svc = self.service(jobs={})
        s = svc.summary()
        self.assertFalse(s["ok"])
        self.assertEqual(s["libraries"], [])
        self.assertIn("No history yet", S.render_trends({}, []))

    def test_activity(self):
        svc = self.service(jobs={})
        d = os.path.join(self.state, "journals")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "labels-20261205-010101.jsonl"), "w") as fh:
            for r in ({"at": "2026-12-05T01:01:01", "instance": "radarr", "method": "PUT", "path": "/moviefile/1",
                       "phase": "attempt"},
                      {"at": "2026-12-05T01:01:02", "instance": "radarr", "method": "PUT", "path": "/moviefile/1",
                       "phase": "ok"},
                      {"at": "2026-12-05T01:01:03", "instance": "radarr", "method": "PUT", "path": "/moviefile/2",
                       "phase": "attempt"}):
                fh.write(json.dumps(r) + "\n")
        os.makedirs(os.path.join(self.state, "backup-20261205-010000"))
        rows, files = S.journal_rows(self.state)
        self.assertEqual(files[0]["unknown"], 1)
        self.assertIn("backup-20261205-010000", S.backup_dirs(self.state))


class Alerts(C.ServiceBase):
    """alert levels, reminders, resolved pushes, quiet hours, digest; alert targets."""

    def svc_with(self, notify=None):
        self.cfg["notify"] = notify or {}
        svc = self.service()
        self.got = []
        svc.notifier = lambda t, m, level=None, key=None: self.got.append((t, level))
        return svc

    def test_high_alert_reminds_then_resolves(self):
        svc = self.svc_with()
        self.assertTrue(svc.alert("verify failed", "x"))
        self.clock.advance(hours=23)
        self.assertFalse(svc.alert("verify failed", "x"))
        self.clock.advance(hours=2)
        self.assertTrue(svc.alert("verify failed", "x"))                 # 24 h reminder
        self.clock.advance(hours=24)
        self.assertFalse(svc.alert("verify failed", "x"))
        self.clock.advance(hours=24)
        self.assertTrue(svc.alert("verify failed", "x"))                 # 72 h reminder
        self.clock.advance(hours=48)
        self.assertFalse(svc.alert("verify failed", "x"))                # then digest only
        self.assertTrue(svc.resolve("verify failed", "verify passed"))
        self.assertFalse(svc.resolve("verify failed"))
        self.assertEqual([lv for _, lv in self.got], ["high", "high", "high", "resolved"])
        self.assertIn(": fixed: ", self.got[-1][0])
        self.assertEqual(svc.problems, {})

    def test_verify_pass_resolves_and_job_crash_twice_is_high(self):
        svc = self.svc_with()
        svc.jobs["drift"] = {"fails": 2}                                  # counted before the alert is raised
        self.assertEqual(svc.alert_level("job failed: drift"), "high")
        svc.jobs["drift"] = {"fails": 1}
        self.assertEqual(svc.alert_level("job failed: drift"), "low")
        self.assertEqual(svc.alert_level("drift found"), "digest")
        svc.cfg["notify"] = {"levels": {"drift found": "low", "verify failed": "digest"}}
        self.assertEqual(svc.alert_level("drift found"), "low")
        self.assertEqual(svc.alert_level("verify failed"), "high")      # can't be lowered
        svc.cfg["notify"] = {}
        svc.config_unedited = lambda: False
        self.runner.rcs["verify"] = 2
        svc.run_job("verify")
        self.assertIn("verify failed", svc.problems)
        self.runner.rcs["verify"] = 0
        svc.run_job("verify")
        self.assertNotIn("verify failed", svc.problems)
        self.assertEqual(self.got[-1][1], "resolved")

    def test_quiet_hours_hold_low_but_not_high_and_digest_sends_once(self):
        svc = self.svc_with({"quiet_hours": "00:00-23:59", "digest_at": "08:00"})
        svc.alert("new release groups", "Foo")
        svc.alert("drift found", "radarr: 2 formats")
        svc.alert("verify failed", "x")
        self.assertEqual([lv for _, lv in self.got], ["high"])
        self.assertEqual({d["key"] for d in svc.digest}, {"new release groups", "drift found"})
        svc.cfg["notify"]["quiet_hours"] = ""
        svc.last_digest = None
        now = self.clock().replace(hour=9)
        svc._maybe_digest(now)
        self.assertIn("daily digest: 2 updates", self.got[-1][0])
        n = len(self.got)
        svc._maybe_digest(now)
        self.assertEqual(len(self.got), n)
        self.assertEqual(svc.digest, [])

    def test_with_the_digest_off_nothing_piles_up_and_a_removed_fake_is_still_said(self):
        """1.3.0: a file Optimizearr deleted by itself has its own notification, also in quiet hours with no digest to wait for"""
        svc = self.svc_with({"quiet_hours": "00:00-23:59", "digest_at": "off"})
        svc.alert("new release groups", "Foo")
        svc.alert("fake removed", "Film A S01E01")
        svc.alert("fake removed", "Film B S01E01")
        self.assertEqual(len(self.got), 2)
        self.assertEqual({d["key"] for d in svc.digest}, {"new release groups"})
        svc._maybe_digest(self.clock())
        self.assertEqual((svc.digest, len(self.got)), ([], 2))
        svc.cfg["notify"]["digest_at"] = "08:00"                          # with a digest it waits, as any low alert does
        svc.alert("fake removed", "Film C S01E01")
        self.assertEqual((len(self.got), [d["key"] for d in svc.digest]), (2, ["fake removed"]))

    def test_a_digest_due_in_quiet_hours_goes_out_as_they_end(self):
        """1.1.6: with 22:00-07:00 and a digest at 23:00 it was never sent: at 07:00 today's 23:00 is still to come"""
        svc = self.svc_with({"quiet_hours": "22:00-07:00", "digest_at": "23:00"})
        day = self.clock().replace(hour=0, minute=0, second=0, microsecond=0)
        at = lambda d, h, m=0: day + datetime.timedelta(days=d, hours=h, minutes=m)   # noqa: E731
        sent = []

        def run(d, h, m=0):
            n = len(self.got)
            svc.digest = svc.digest or [{"at": S.iso(at(d, h)), "key": "drift found", "msg": "x"}]
            svc._maybe_digest(at(d, h, m))
            if len(self.got) > n:
                sent.append((d, h, m))
        svc.last_digest = S.iso(at(0, 7))
        for d in (0, 1):
            for h in range(24):
                for m in (0, 30):
                    if (d, h, m) > (0, 7, 0):
                        run(d, h, m)
        self.assertEqual(sent, [(1, 7, 0)])
        # a time outside quiet hours is never sent before it comes
        svc.cfg["notify"]["digest_at"] = "08:00"
        svc.last_digest = S.iso(at(0, 8))
        sent.clear()
        run(1, 7, 30)
        run(1, 8)
        self.assertEqual(sent, [(1, 8, 0)])

    def test_state_survives_restart(self):
        svc = self.svc_with()
        svc.alert("fleet problems", "x")
        svc.alert("drift found", "y")
        again = self.service()
        self.assertIn("fleet problems", again.problems)
        self.assertEqual([d["key"] for d in again.digest], ["drift found"])
        self.assertEqual(again.status()["problems"][0]["key"], "fleet problems")
        self.assertEqual(again.summary()["open_problems"], ["fleet problems"])

    def test_disk_forecast_alerts_and_resolves(self):
        svc = self.svc_with()
        with mock.patch.object(S, "trends", return_value=({"radarr": {"days_left": 9.0}}, [])):
            svc.disk_check()
        self.assertIn("disk running out", svc.problems)
        with mock.patch.object(S, "trends", return_value=({"radarr": {"days_left": 90.0}}, [])):
            svc.disk_check()
        self.assertNotIn("disk running out", svc.problems)


class AlertTargets(unittest.TestCase):
    def test_requests_per_type(self):
        self.addCleanup(os.environ.pop, "T57_TOKEN", None)
        os.environ["T57_TOKEN"] = "tok-secret-57"
        r = S.target_request({"type": "ntfy", "token_env": "T57_TOKEN"}, "https://ntfy.example/t", "T", "b",
                             "high", "k", "http://tower:8484")
        self.assertEqual(r.get_header("Priority"), "4")
        self.assertEqual(r.get_header("Click"), "http://tower:8484/")
        self.assertEqual(r.get_header("Authorization"), "Bearer tok-secret-57")
        r = S.target_request({"type": "apprise"}, "http://apprise:8000/notify", "T", "b", "resolved")
        self.assertEqual(json.loads(r.data)["type"], "success")
        r = S.target_request({"type": "discord"}, "https://discord.example/api/webhooks/1/x", "T", "b" * 3000, "low")
        d = json.loads(r.data)
        self.assertLessEqual(len(d["content"]), 2000)
        self.assertEqual(d["allowed_mentions"], {"parse": []})
        r = S.target_request({"type": "webhook"}, "http://h/hook", "T", "b", "low", "drift found")
        self.assertEqual(json.loads(r.data)["key"], "drift found")
        with self.assertRaises(ValueError):
            S.target_request({"type": "sms"}, "x", "T", "b", "low")

    def test_url_from_env_or_file_is_a_secret_and_public_body_has_no_detail(self):
        self.addCleanup(os.environ.pop, "T57_URL", None)
        os.environ["T57_URL"] = "https://discord.example/api/webhooks/123/very-secret-path"
        self.assertEqual(S.target_url({"url_env": "T57_URL"}), os.environ["T57_URL"])
        self.assertNotIn("very-secret-path", S.arrtool.redact("failed: " + os.environ["T57_URL"]))
        self.assertIsNone(S.target_url({"url_env": "T57_UNSET"}))
        body = S.public_body("Optimizearr: upgrade loops", "Movie Title (2001) looped 4 times", "low")
        self.assertNotIn("Movie", body)

    def test_targets_filtered_by_min_level(self):
        self.addCleanup(os.environ.pop, "T57_HOOK", None)
        os.environ["T57_HOOK"] = "http://hook.invalid/x"
        sent = []

        class Svc:
            cfg = {"notify": {"targets": [{"type": "webhook", "url_env": "T57_HOOK", "min_level": "high"},
                                          {"type": "webhook", "url_env": "T57_HOOK", "details": True}]}}

            def _post_target(self, t, url, title, msg, level, key):
                sent.append((t.get("min_level"), level))
        S.Service._ntfy(Svc(), "T", "m", "low", "k")
        S.Service._ntfy(Svc(), "T", "m", "high", "k")
        self.assertEqual(sent, [(None, "low"), ("high", "high"), (None, "high")])


class Retention(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()
        self.now = datetime.datetime(2026, 12, 5, 12, 0)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.d, ignore_errors=True)

    def touch(self, *parts):
        p = os.path.join(self.d, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write("x")
        return p

    @staticmethod
    def ts(now, days):
        return f"{now - datetime.timedelta(days=days):%Y%m%d-%H%M%S}"

    def test_plan_keeps_recent_and_newest_and_oldest_backup_per_library(self):
        t = lambda d: self.ts(self.now, d)
        old_audit = self.touch(f"audit-{t(61)}.md")
        self.touch(f"audit-{t(59)}.md")
        old_plan = self.touch(f"plan-{t(31)}.json")
        self.touch(f"plan-{t(1)}.json")
        self.touch("verified.json")
        self.touch(f"tiers.old-{t(400)}.json")                          # not a name retention owns
        old_j = self.touch("journals", f"labels-{t(181)}.jsonl")
        self.touch("journals", f"queue-{t(10)}.jsonl")
        # 3 backups of radarr, one (oldest) that alone holds sonarr-kids
        b_kids = self.touch(f"pre-apply-{t(90)}", "sonarr-kids.json")
        b_first = self.touch(f"pre-apply-{t(80)}", "radarr.json")         # the one docs/install.md says to go back to
        b_old = self.touch(f"pre-apply-{t(70)}", "radarr.json")
        self.touch(f"pre-apply-{t(5)}", "radarr.json")
        self.touch(f"backup-{t(1)}", "radarr.json")
        plan = S.retention_plan(self.d, dict(S.RETENTION_DEFAULT, backups_keep=1), self.now)
        self.assertEqual(plan, sorted([old_audit, old_plan, old_j, os.path.dirname(b_old)]))
        self.assertNotIn(os.path.dirname(b_kids), plan)
        self.assertNotIn(os.path.dirname(b_first), plan)

    def test_a_journal_stays_while_its_file_is_in_the_quarantine(self):
        """1.3.0 (C1-3): without the record of its move Empty expired… never deletes a file"""
        media = os.path.join(self.d, "media")
        dst = os.path.join(media, S.arrtool.QUARANTINE_DIR, "2020-01-01", "m", "a.mkv")
        os.makedirs(os.path.dirname(dst))
        j = self.touch("journals", f"actions-{self.ts(self.now, 200)[:8]}.jsonl")
        with open(j, "w") as fh:
            fh.write("not json\n" + json.dumps({"phase": "ok", "quarantine": {"batch": "b", "src": media + "/m/a.mkv", "dst": dst}}) + "\n")

        def gone():
            return j in S.retention_plan(self.d, dict(S.RETENTION_DEFAULT), self.now)
        with open(dst, "w"):
            pass
        self.assertFalse(gone())
        os.remove(dst)
        self.assertTrue(gone())                                         # emptied or moved back: nothing needs it
        os.rename(media, media + "-away")
        self.assertFalse(gone())                                        # the disk isn't there: not known
        os.makedirs(media)
        self.assertFalse(gone())                                        # an empty mount point
        os.rmdir(media)
        os.rename(media + "-away", media)
        self.assertTrue(gone())
        if os.geteuid():
            os.chmod(j, 0)
            self.assertFalse(gone())
            os.chmod(j, 0o600)

    def test_a_row_of_backups_never_pushes_out_the_last_applys(self):
        t = lambda d: self.ts(self.now, d)
        for d in (5, 1):
            self.touch(f"pre-apply-{t(d)}", "radarr.json")
        self.touch(f"pre-apply-{t(30)}", "radarr.json")
        for i in range(25):
            self.touch(f"backup-{t(0.5 - i / 1000)}", "radarr.json")
        gone = [os.path.basename(p) for p in S.retention_plan(self.d, dict(S.RETENTION_DEFAULT), self.now)]
        self.assertEqual(len(gone), 5)
        self.assertEqual({g[:7] for g in gone}, {"backup-"})
        # and a library's own last Apply stays when another library was applied many times since
        for i in range(25):
            self.touch(f"pre-apply-{t(0.4 - i / 1000)}", "sonarr.json")
        gone = {os.path.basename(p) for p in S.retention_plan(self.d, dict(S.RETENTION_DEFAULT), self.now)}
        self.assertNotIn(f"pre-apply-{t(1)}", gone)                 # its newest
        self.assertNotIn(f"pre-apply-{t(30)}", gone)                # its oldest
        self.assertIn(f"pre-apply-{t(5)}", gone)

    def test_config_validation(self):
        self.assertIsNone(S.service_config({"service": {"retention": False}})["retention"])
        self.assertEqual(S.service_config({})["retention"], S.RETENTION_DEFAULT)
        with self.assertRaises(ValueError):
            S.service_config({"service": {"retention": {"audits_days": 1}}})
        with self.assertRaises(ValueError):
            S.service_config({"service": {"retention": {"logs_days": 30}}})


class HousekeepService(C.ServiceBase):
    def test_audit_job_runs_retention_and_logs(self):
        svc = self.service({"audit": {"every_hours": 24}})
        st = self.cfg["state_dir"]
        os.makedirs(st, exist_ok=True)
        old = os.path.join(st, f"audit-{svc.clock() - datetime.timedelta(days=90):%Y%m%d-%H%M%S}.md")
        with open(old, "w") as fh:
            fh.write("x")
        log = os.path.join(st, "logs", "service.log")
        svc.run_job("audit")                        # 1.2.11 (C2-3): the night before isn't known, so nothing goes, and the log says so
        self.assertTrue(os.path.exists(old))
        with open(log) as fh:
            text = fh.read()
        self.assertIn("retention: nothing removed tonight: the time of the last audit isn't known yet", text)
        self.assertNotIn("retention removed", text)
        svc.housekept = {"at": (svc.clock() - datetime.timedelta(days=1)).isoformat(timespec="seconds"), "gaps": [], "held": None}
        svc.run_job("audit")
        self.assertFalse(os.path.exists(old))
        with open(log) as fh:
            self.assertIn("retention removed 1", fh.read())
        self.assertIsNotNone(svc.status()["state_mb"])


class Weekly(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_past_weeks_with_short_history_never_fail(self):
        # history that starts three weeks ago: going back past it is "no numbers", never a crash
        svc = self.service(jobs={})
        now = svc.clock()
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        for back in (21, 14, 7, 0):
            at = now - datetime.timedelta(days=back)
            with open(os.path.join(d, f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(hist_line("radarr", at.isoformat(timespec="seconds"), 60, 40, 3, 100, 5e12)) + "\n")
        self.assertIsNone(S.x265_share(None))
        for ago in range(1, 13):
            S.render_weekly(svc.weekly_past(ago), ago)

    def test_weekly_numbers_page_file_and_push(self):
        svc = self.service(jobs={})
        now = svc.clock()
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        for back, x265, cut in ((30, 40, 200), (27, 50, 180), (13, 55, 165), (8, 60, 150), (0, 70, 120)):
            at = now - datetime.timedelta(days=back)
            with open(os.path.join(d, f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(hist_line("radarr", at.isoformat(timespec="seconds"), x265, 100 - x265, 3, cut,
                                              5e12 - back * 1e10)) + "\n")
        with open(os.path.join(self.state, "upgrades.json"), "w") as fh:
            json.dump({"instances": {"radarr": {"counts": {"up": 7, "down": 1}, "flagged": [{"key": 1}]}}}, fh)
        with open(os.path.join(self.state, "queue-clean.json"), "w") as fh:
            json.dump({"applied": False, "rows": [{"category": "needs_you"}, {"category": "stalled", "act": "remove"}]},
                      fh)
        w = svc.weekly_data()
        lib = w["libraries"]["radarr"]
        self.assertEqual((lib["x265_now"], lib["x265_4w"]), (70.0, 50.0))
        self.assertEqual((lib["cutoff_now"], lib["cutoff_7d"]), (120, 150))
        self.assertTrue(lib["cutoff_eta_days"] > 0)
        self.assertIn("+20.0 pts in 4 weeks", w["headline"])
        self.assertIn("7 upgrades", w["headline"])
        self.assertIn("Downloads that need you: 2", w["needs_you"])     # the one queue cleaning would remove too
        self.assertEqual(w["to_fix"].get("loops"), 1)
        self.assertTrue(any("would remove" in x and "stalled 1" in x for x in w["robots"]))
        html = S.render_weekly(w)
        self.assertIn("Needs you", html)
        got = []
        svc.notifier = lambda t, m, level=None, key=None: got.append((t, m, level))
        svc.cfg["notify"] = {"base_url": "http://tower:8484/"}
        svc.weekly_report(now)
        self.assertTrue(os.path.exists(os.path.join(self.state, "reports", f"{w['week']}.json")))
        self.assertEqual(got[0][2], "low")
        self.assertIn(f"http://tower:8484/report/weekly?week={w['week']}", got[0][1])
        self.kept(svc, w)

    def kept(self, svc, w):
        """F1-6: once the week is past, its page still says what needed the owner and what the jobs did, as it was then"""
        os.remove(os.path.join(self.state, "queue-clean.json"))
        self.clock.advance(days=7)
        past = svc.weekly_past(1)
        self.assertEqual((past["week"], past["needs_you"], past["robots"]), (w["week"], w["needs_you"], w["robots"]))
        html = S.render_weekly(past, 1)
        self.assertIn("<h2>Needed you</h2><ul>", html)
        self.assertIn("<li>Downloads that need you: 2</li>", html)            # no link: it leads to today's list
        self.assertIn("The rest is what this week&#x27;s report said".replace("&#x27;", "'"), html)
        self.assertNotIn("Downloads that need you", S.render_weekly(svc.weekly_data()))
        path = os.path.join(self.state, "reports", f"{w['week']}.json")
        for bad in ("", "[" * 100000, "[]", '{"week": "2026-W01"}', json.dumps(dict(w, needs_you="x")), json.dumps(dict(w, at=5))):
            with open(path, "w") as fh:
                fh.write(bad)
            self.assertIn("This week's report wasn't kept, or can't be read", S.render_weekly(svc.weekly_past(1), 1), bad[:40])
        with open(path, "w") as fh:
            json.dump(dict(w, needs_you=["<b>x", 5], to_fix={"a": "b"}, needs_split=[], upgrades=3, saved_7d="x"), fh)
        self.assertIn("&lt;b&gt;x", S.render_weekly(svc.weekly_past(1), 1))

    def test_a_week_reported_after_it_ended_says_when_that_was(self):
        """1.3.1 (P3): the report of Monday 09:00 about the week before said it was made on Sunday at 23:59"""
        svc = self.service(jobs={})
        now = svc.clock()
        mon = (now + datetime.timedelta(days=7 - now.weekday())).replace(hour=9, minute=0, second=0, microsecond=0)
        self.clock.advance(seconds=(mon - now).total_seconds())
        self.write(mon, [("radarr", 2, 60, 40, 5e12)])
        w = svc.weekly_report(mon, mon)
        sunday = mon - datetime.timedelta(hours=9, seconds=1)
        self.assertEqual((w["at"], w["made_at"]), (S.iso(sunday), S.iso(mon)))
        said = lambda: S.render_weekly(svc.weekly_past(1), 1)                                       # noqa: E731
        self.assertIn(f"what this week's report said on {S.when_plain(S.iso(mon))}.", said())
        self.assertNotIn("23:59", said())
        path = os.path.join(self.state, "reports", f"{w['week']}.json")
        with open(path, "w") as fh:
            json.dump({k: v for k, v in w.items() if k != "made_at"}, fh)                          # one that 1.3.0 kept
        self.assertIn("what this week's report said.", said())
        self.assertIn("<h2>Needed you</h2>", said())
        self.assertNotIn("23:59", said())

    def test_the_searches_of_a_week_are_not_known_when_their_list_cant_be_read(self):
        """1.3.1 (P6)"""
        svc = self.service(jobs={})
        line = lambda: next(x for x in svc.weekly_data()["robots"] if x.startswith("titles searched"))     # noqa: E731
        self.assertTrue(line().endswith("in 7 days: 0"), line())                                    # none yet
        for bad in ("{", "[]"):
            with open(os.path.join(self.state, "sweep-state.json"), "w") as fh:
                fh.write(bad)
            self.assertTrue(line().endswith("in 7 days: not known"), line())

    def write(self, now, rows):
        """rows: (library, days ago, x265 files, x264 files, free bytes)"""
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        for n, back, x265, x264, free in sorted(rows, key=lambda r: -r[1]):
            at = now - datetime.timedelta(days=back)
            with open(os.path.join(d, f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(hist_line(n, at.isoformat(timespec="seconds"), x265, x264, 4, 1, free)) + "\n")

    def test_a_report_sent_on_monday_is_about_the_week_that_ended(self):
        """1.3.0 (C12-2): it compared one night with the week just ended, under the new week's name"""
        self.clock.t = datetime.datetime(2026, 12, 7, 8, 30)                        # a Monday
        svc = self.service(jobs={})
        d = os.path.join(self.state, "history")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "2026-12.jsonl"), "w") as fh:
            for day, cut in ((29, 590), (6, 520), (7, 510)):
                at = f"2026-{'11' if day == 29 else '12'}-{day:02d}T05:00:00"
                fh.write(json.dumps(hist_line("radarr", at, 50, 50, 0, cut, 5e12)) + "\n")
        got = []
        svc.notifier = lambda t, m, level=None, key=None: got.append(m)
        for due, now, week, cuts in (("Mon 08:30", (7, 8, 30), "2026-W49", (520, 590)), ("Sun 09:00", (7, 8, 30), "2026-W49", (520, 590)),
                                     ("Sun 09:00", (6, 9, 0), "2026-W49", (520, 590)), ("Thu 09:00", (10, 9, 0), "2026-W50", (510, 520))):
            with self.subTest(due=due, now=now):
                self.clock.t = datetime.datetime(2026, 12, *now)
                svc.cfg["notify"] = {"base_url": "http://tower:8484", "weekly_at": due}
                svc.last_weekly = "2026-11-30T09:00:00"
                svc._maybe_weekly(self.clock.t)
                with open(os.path.join(self.state, "reports", f"{week}.json")) as fh:
                    v = json.load(fh)["libraries"]["radarr"]
                os.remove(fh.name)
                self.assertEqual((v["cutoff_now"], v["cutoff_7d"]), cuts)
                self.assertIn(f"/report/weekly?week={week}", got[-1])
        now = datetime.datetime(2026, 12, 7, 8, 30)
        self.assertEqual([S.weeks_since(w, now) for w in ("2026-W49", "2026-W50", "2026-W51", "2026-W48", "2025-W01", "2026-W99", "x", None)],
                         [1, 0, 0, 2, 0, 0, 0, 0])

    def test_a_library_added_since_is_no_drop(self):
        svc = self.service(jobs={})
        self.write(svc.clock(), [("radarr", 28, 80, 20, 5e12), ("radarr", 0, 80, 20, 5e12), ("sonarr", 0, 10, 90, 5e12)])
        w = svc.weekly_data()
        self.assertEqual((w["x265_pct"], w["x265_pct_4w"]), (45.0, 80.0))
        self.assertIn("+0.0 pts in 4 weeks", w["headline"])
        self.assertIn("+0.0 pts in 4 weeks", S.render_weekly(w))

    def test_a_removed_library_counts_nowhere(self):
        svc = self.service(jobs={})
        self.clock.t = datetime.datetime.now()
        self.write(self.clock(), [r for i in range(6) for r in (("radarr", i, 80, 20, 9e12),
                                                                ("gone", i + 1, 15, 85, 1e11 + i * 3e10))])
        s = svc.summary()
        self.assertEqual(([x["name"] for x in s["libraries"]], s["x265_pct"], s["misscored"]), (["radarr"], 80.0, 4))
        self.assertEqual(list(svc.weekly_data()["libraries"]), ["radarr"])
        svc.disk_check()
        self.assertNotIn("disk running out", svc.problems)

    def test_a_full_disk_is_no_disk_that_is_not_filling_up(self):
        v = {"days_left": 0.0, "free": 0, "history_ok": True}
        self.assertEqual(S._weekly_disk(v), S.disk_time(0.0))
        svc = self.service(jobs={})
        self.clock.t = datetime.datetime.now()
        self.write(self.clock(), [("radarr", i, 80, 20, i * 1e11) for i in range(8)])
        libs, shared = svc.trends()
        self.assertEqual(libs["radarr"]["days_left"], 0.0)
        self.assertIn(f"{S.disk_time(0.0)} left", S.render_trends(libs, shared))
        self.assertEqual(S.disk_left(libs)["days"], 0.0)

    def test_schedule_fires_once_a_week(self):
        svc = self.service(jobs={})
        calls = []
        svc.weekly_report = lambda now, due: calls.append(now)
        sun = datetime.datetime(2026, 12, 6, 8, 0)               # a Sunday
        svc.last_weekly = None
        svc._maybe_weekly(sun)                                     # fresh install: no report at once
        self.assertEqual(calls, [])
        svc._maybe_weekly(sun.replace(hour=9, minute=1))
        self.assertEqual(len(calls), 1)
        svc.last_weekly = S.iso(calls[0])
        svc._maybe_weekly(sun.replace(hour=12))
        svc._maybe_weekly(sun + datetime.timedelta(days=3))
        self.assertEqual(len(calls), 1)
        svc._maybe_weekly(sun + datetime.timedelta(days=7, hours=2))
        self.assertEqual(len(calls), 2)



class RemovedLibraryPages(D.HttpBase):
    def test_trends_and_a_past_week_leave_out_a_removed_library(self):
        self.start()
        lib = sorted(self.svc.cfg["instances"])[0]
        d = os.path.join(self.svc.state_dir, "history")
        os.makedirs(d, exist_ok=True)
        for back in range(20, -1, -1):
            at = self.svc.clock() - datetime.timedelta(days=back)
            with open(os.path.join(d, f"{at:%Y-%m}.jsonl"), "a") as fh:
                for n in (lib, "zzoldlib"):
                    fh.write(json.dumps(hist_line(n, at.isoformat(timespec="seconds"), 80, 20, 4, 1, 5e12)) + "\n")
        for path in ("/trends", "/report/weekly?weeks_ago=1"):
            code, body, _ = self.req("GET", path)
            self.assertEqual(code, 200, path)
            self.assertIn(lib, body.decode(), path)
            self.assertNotIn("zzoldlib", body.decode(), path)


class Routes(C.ServiceBase):
    def test_phase5_routes_answer(self):
        import http.client, threading
        svc = self.service({"drift": {"enabled": False}})
        srv = S.make_server(svc, 0, "127.0.0.1")
        _testenv.serve(srv)
        try:
            for path, ctype in (("/report/weekly", "text/html"), ("/api/weekly", "application/json"),
                                ("/trends", "text/html"), ("/activity", "text/html"),
                                ("/api/summary", "application/json"), ("/metrics", "text/plain")):
                c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
                c.request("GET", path)
                r = c.getresponse()
                r.read()
                c.close()
                self.assertEqual(r.status, 200, path)
                self.assertIn(ctype, r.getheader("Content-Type") or "", path)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
