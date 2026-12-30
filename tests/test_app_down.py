"""1.2.7 (U8-2, U8-3): a library that doesn't answer is one problem: one push when it stops, one when it is back, and the
jobs that failed on it run again once (never one that writes, never a search)"""
import datetime, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

READS = ("audit", "groups-report", "upgrade-report", "import-check", "hdr-audit", "group-audit", "search-report", "scorecard",
         "integrity-scan")
WRITES = ("repair-imports", "leaving-soon")
SUNDAY = datetime.datetime(2026, 12, 6)
KEY = S.APP_DOWN_ALERT


class Night(C.ServiceBase):
    """a service on a fake clock and a runner that answers as arrtool does while libraries are away"""

    def start(self, jobs, libs=("radarr", "sonarr")):
        self.away, self.ran, self.pushes, self.other = {}, [], [], {}
        self.clock.t = SUNDAY
        test = self

        class Runner(C.FakeRunner):
            def run(self, name, args, log, should_abort=lambda: False):
                test.ran.append((name, list(args)))
                return test.answer(name)
        self.cfg["instances"] = {n: self.cfg["instances"][n] for n in libs}
        svc = self.service(jobs=jobs)
        self.runner = svc.runner = Runner()
        svc.notifier = lambda t, m: "weekly report" in t or "digest" in t or self.pushes.append((t.replace("Optimizearr: ", ""), m))
        svc.config_unedited = lambda: False
        svc.jobs_wait_setup = lambda: False
        self.svc, self.libs = svc, libs
        return svc

    def down(self):
        now = self.clock()
        return [n for n in self.libs if any(a <= now < b for a, b in self.away.get(n, ()))]

    def answer(self, name):
        down = self.down()
        if name in self.other:
            return self.other[name]
        if name == "fleet":
            p = os.path.join(self.svc.state_dir, "fleet.json")
            os.makedirs(self.svc.state_dir, exist_ok=True)
            old = (S.arrtool.read_json_quiet(p) or {}).get("unreachable") or []
            I.wjson(p, {"at": S.iso(self.clock()), "rows": [], "unreachable": down, "new": [],
                        "connect_errors": dict.fromkeys(down, "connection refused")})
            first = [n for n in down if n not in old]
            return 0, [f"NOT ANSWERING: {n} | {n.title()} | {S.iso(self.clock())} | connection refused"
                       for n in down if n in old] + ["LOOK AGAIN: " + ", ".join(first)] * bool(first) + [
                f"FLEET: 0 danger, 0 warning(s), 0 health error(s) on {len(self.libs) - len(down)} instance(s), 0 new"
                + (f"; {len(down)} not reachable" if down else "")]
        if not down:
            return 0, ["VERIFY PASSED - sweep unlocked" if name == "verify" else "done"]
        if name == "verify":
            return 1, [f"  FAIL  {n}: configured but not reachable" for n in down] + [
                f"VERIFY FAILED - the sweep is locked. Why: {down[0]}: configured but not reachable"]
        if name == "drift":
            return 1, ["DRIFT: " + "; ".join(f"{n}: configured but not reachable" for n in down)]
        if len(down) == len(self.libs):
            return 2, [f"STOP: no library answered ({', '.join(down)}): nothing was checked, the last results are kept"]
        return 0, ["  note: configured but not reachable: " + ", ".join(f"{n} (connection refused)" for n in down)] + [
            "done" + (f"; {len(down)} library not read ({', '.join(down)}): the last results are kept" if name in READS else "")]

    def until(self, hour, minute=0, day=0):
        end = SUNDAY + datetime.timedelta(days=day, hours=hour, minutes=minute)
        while self.clock() < end:
            self.svc.tick()
            self.clock.advance(minutes=2)

    def stop(self, a, b, *libs):
        at = lambda x: SUNDAY + datetime.timedelta(hours=x)                      # noqa: E731
        for n in libs or self.libs:
            self.away.setdefault(n, []).append((at(a), at(b)))

    def night(self):
        jobs = {"verify": {"at": "03:30"}, "drift": {"at": "06:00"}, "fleet": {"every_hours": 6}}
        jobs.update({n: {"at": f"04:{5 * i:02d}", "enabled": True} for i, n in enumerate(READS + WRITES)})
        return jobs

    def said(self, start):
        return [m for t, m in self.pushes if t.startswith(start)]


class OnePush(Night):
    def test_a_report_that_left_a_library_out_says_nothing_of_it(self):
        """both were away and radarr is back: a report without a "not read" line of its own went on with it alone"""
        svc = self.start({"arr-settings": {"at": "03:10", "enabled": True}, "verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.stop(3, 11, "radarr")
        self.stop(3, 60, "sonarr")
        self.until(23)
        self.assertEqual(svc.problems[KEY]["libs"], ["sonarr"])
        self.assertEqual([t for t, _m in self.pushes if t.startswith("fixed")], [])
        self.assertEqual(svc.jobs["arr-settings"]["rc"], 0)
        noted = ["  note: configured but not reachable: sonarr (timed out)"]
        self.assertEqual(svc._libs_answered("arr-settings", 0, {}, noted, ["radarr", "sonarr"]), {"radarr"})
        self.assertEqual(svc._libs_answered("storage-audit", 0, {}, ["  note: sonarr not read (boom): left out"], ["radarr", "sonarr"]), {"radarr"})

    def test_a_night_with_thirteen_jobs(self):
        self.start(self.night())
        self.stop(3.3, 7)
        self.until(6, 50)
        failed = {n for n, j in self.svc.jobs.items() if j.get("rc") not in (0, None)}
        self.assertGreaterEqual(len(failed - {"fleet"}), 12, failed)
        self.assertEqual([t for t, _m in self.pushes], ["Radarr or Sonarr isn't answering"])
        self.assertIn("radarr and sonarr haven't answered since Dec 6, 03:4", self.pushes[0][1])
        self.assertIn("Config check", self.pushes[0][1])
        self.assertEqual(set(self.svc.problems), {KEY})
        self.assertLessEqual(failed - {"fleet"}, set(self.svc.problems[KEY]["jobs"]))
        n = len(self.ran)
        self.until(14)
        self.assertEqual([t for t, _m in self.pushes[1:]], ["fixed: Radarr or Sonarr not answering"])
        back = self.pushes[1][1]
        self.assertIn("answer again", back)
        self.assertIn("Check for edits", back)                               # not the name of the list it fills
        self.assertIn("Library audit", back.partition("Running again now:")[2])
        self.assertNotIn("Leaving Soon", back.partition("Running again now:")[2].partition("At the next time:")[0])
        after = [x for x, _a in self.ran[n:]]
        for job in set(READS) - {"integrity-scan"}:
            self.assertEqual(after.count(job), 1, job)
        for job in WRITES + ("integrity-scan",):
            self.assertNotIn(job, after)
        self.assertEqual(set(self.svc.problems), set())

    def test_a_short_stop_says_nothing_new(self):
        """one job that found nobody home, and its second look ten minutes later worked"""
        self.start({"audit": {"at": "04:00"}, "fleet": {"every_hours": 6}, "verify": {"at": "03:30"}})
        self.stop(3.95, 4.1)
        self.until(5)
        self.assertEqual(self.pushes, [])
        self.assertEqual([n for n, _a in self.ran].count("audit"), 2)

    def test_down_again_within_the_hour(self):
        self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.stop(3.4, 3.8)                                # the config check at 03:30 and its look at 03:40, not at 04:00
        self.stop(4.1, 6)
        self.until(4, 2)
        self.assertEqual(len(self.pushes), 2)
        self.svc.next["verify"] = self.clock() + datetime.timedelta(minutes=10)
        self.until(8)
        self.assertEqual([t.startswith("fixed") for t, _m in self.pushes], [False, True, False, True])

    def test_two_apps_that_come_back_apart(self):
        svc = self.start({"verify": {"at": "03:30"}, "audit": {"at": "03:40"}, "fleet": {"every_hours": 6}})
        self.stop(3.4, 3.9, "radarr")
        self.stop(3.4, 9, "sonarr")
        self.until(3, 55)
        self.assertEqual(len(self.pushes), 1)
        self.until(6, 30)                                  # the Apps check at 06:00 finds radarr back
        self.assertEqual(svc.problems[KEY]["libs"], ["sonarr"])
        self.assertNotIn("radarr", svc.problems[KEY]["msg"])
        self.assertEqual(len(self.pushes), 1)
        self.until(12, 30)
        self.assertEqual([t.startswith("fixed") for t, _m in self.pushes], [False, True])

    def test_a_second_app_is_news(self):
        self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.stop(3.4, 9, "radarr")
        self.stop(3.75, 9, "sonarr")
        self.until(4, 5)
        self.assertEqual(len(self.said("Radarr or Sonarr isn't answering")), 2)
        self.assertIn("radarr and sonarr", self.pushes[1][1])

    def test_the_apps_check_alone(self):
        svc = self.start({"fleet": {"every_hours": 6}, "verify": {"enabled": False}})
        self.stop(5, 11)
        self.until(6, 30)
        self.assertEqual(len(self.pushes), 1)
        self.assertIn("Radarr is not answering", self.pushes[0][1])
        self.assertNotIn("fleet problems", svc.problems)
        self.until(12, 30)
        self.assertEqual([t.startswith("fixed") for t, _m in self.pushes], [False, True])


FOLDER = (2, ["STOP: the config names a folder that isn't there"])


class ItEnds(Night):
    """with the Apps check off too: the first good read of the library ends the problem"""

    def only(self, *on):
        jobs = {n: {"enabled": False} for n in S.JOB_ORDER}
        return dict(jobs, **{n: {"at": at, "enabled": True} for n, at in on})

    def test_after_a_failure_for_another_reason(self):
        for job, other in (("audit", FOLDER), ("scorecard", FOLDER), ("scorecard", (124, ["still reading"]))):
            with self.subTest(job=job, other=other):
                svc = self.start(self.only((job, "04:00")))
                self.stop(3.9, 4.5)
                self.until(5)
                self.assertEqual(svc.problems[KEY]["libs"], ["radarr", "sonarr"])
                self.other = {job: other}
                self.until(5, day=1)
                self.assertIn(KEY, svc.problems)               # that run says nothing about the app
                self.other = {}
                self.until(5, day=2)
                self.assertEqual(set(svc.problems), set())
                self.assertIn("answer again", self.said("fixed: Radarr or Sonarr not answering")[0])
                self.assertFalse(svc.jobs[job].get("unanswered"))

    def test_the_next_good_read_by_another_check(self):
        """the job that failed isn't due until tomorrow; one that reads every library worked an hour later"""
        svc = self.start(self.only(("audit", "04:00"), ("groups-report", "05:00")))
        self.stop(3.9, 4.5)
        self.until(4, 58)
        self.assertIn(KEY, svc.problems)
        self.until(5, 10)
        self.assertNotIn(KEY, svc.problems)

    def test_a_good_read_of_the_others_ends_nothing(self):
        svc = self.start(self.only(("audit", "04:00"), ("groups-report", "05:00")))
        self.stop(3.9, 9)
        self.until(4, 58)
        self.other = {"groups-report": (0, ["GROUPS REPORT: no new groups; 1 library not read (radarr): the last results are kept"])}
        self.until(5, 5)
        self.assertEqual(svc.problems[KEY]["libs"], ["radarr", "sonarr"])

    def test_a_config_check_that_finds_a_fault_has_read_them(self):
        bad = "sonarr: Some.Title.S01E01.1080p.WEB-DL.x265-X"
        said = f"VERIFY FAILED - the sweep is locked. Why: {bad}"
        for lines, rc, want in (([f"  FAIL  {bad}", said], 1, False), ([f"  FAIL  {bad}", said], 124, True),
                                ([f"  FAIL  {bad}", "  FAIL  radarr: configured but not reachable", said], 1, True)):
            with self.subTest(lines=lines, rc=rc):
                svc = self.start(self.night())
                svc.problems.clear()
                svc.jobs.clear()
                self.stop(0, 9)
                svc.run_job("verify")
                svc.run_job("verify")
                self.assertIn(KEY, svc.problems)
                self.other = {"verify": (rc, lines)}
                svc.run_job("verify")
                self.assertEqual(KEY in svc.problems, want)

    def test_check_for_edits_vouches_only_for_what_it_read(self):
        svc = self.start(self.night())
        self.stop(0, 9)
        svc.run_job("verify")
        svc.run_job("verify")
        svc.run_job("drift")
        self.other = {"drift": (1, ["  by library: radarr not reachable, sonarr found edits",
                                    "DRIFT: radarr: configured but not reachable; sonarr: 1 format differs"])}
        svc.run_job("drift")
        self.assertEqual(svc.problems[KEY]["libs"], ["radarr"])
        self.assertEqual(svc.jobs["drift"]["unanswered"], ["radarr"])

    def test_when_every_check_that_reads_it_is_turned_off(self):
        svc = self.start(self.only(("audit", "04:00")))
        self.stop(3.9, 4.5)
        self.until(5)
        self.assertIn(KEY, svc.problems)
        svc.svc["jobs"]["audit"]["enabled"] = False
        svc._settle_problems()
        self.assertNotIn(KEY, svc.problems)
        self.assertIn("turned off", self.pushes[-1][1])
        self.assertNotIn("again", self.pushes[-1][1])


class TheSecondLook(Night):
    """the config check that got no answer looks again ten minutes later, and only then says it"""

    def test_a_short_restart_says_nothing(self):
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}, "leaving-soon": {"at": "03:32", "enabled": True},
                          "audit": {"at": "03:34", "enabled": True}})
        self.stop(3.49, 3.6)
        self.until(3, 38)
        self.assertTrue(svc.sweep["blocked"])                  # the search waits all the same
        self.assertEqual(svc.jobs["leaving-soon"]["rc"], 2)
        self.assertEqual(self.pushes, [])
        self.until(8)
        self.assertEqual(svc.problems, {})
        self.assertFalse(svc.sweep["blocked"])
        self.assertEqual(svc.jobs["audit"]["rc"], 0)
        # Leaving Soon writes, so it doesn't run again by itself: its usual low alert says that it failed, and nothing else
        self.assertEqual([t for t, _m in self.pushes], ["Leaving Soon sync failed"])
        self.assertIn("no library answered", self.pushes[0][1])
        self.assertEqual(sum(n == "leaving-soon" for n, _a in self.ran), 1)

    def test_what_had_its_own_alert_has_no_second_one(self):
        svc = self.start({"leaving-soon": {"at": "03:32", "enabled": True}})
        for held, want in ((False, []), (True, ["Leaving Soon sync failed"])):
            svc.jobs["leaving-soon"] = {"rc": 2, "summary": "STOP: no library answered (radarr)",
                                        "lib_down": {"libs": ["radarr"], "at": S.iso(self.clock()), "held": held}}
            svc._libs_back(self.clock(), ["radarr"])
            self.assertEqual([t for t, _m in self.pushes], want)
        svc._libs_back(self.clock(), ["radarr"])
        self.assertEqual(len(self.pushes), 1)
        svc.jobs["audit"] = dict(svc.jobs["leaving-soon"], lib_down={"libs": ["radarr"], "at": S.iso(self.clock()), "held": True})
        svc.queue.append("audit")                              # it only reads, and runs again already
        svc._libs_back(self.clock(), ["radarr"])
        self.assertEqual(len(self.pushes), 1)

    def test_a_short_restart_with_only_checks_says_nothing(self):
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}, "audit": {"at": "03:34", "enabled": True}})
        self.stop(3.49, 3.6)
        self.until(8)
        self.assertEqual((self.pushes, svc.problems), ([], {}))

    def test_a_job_the_one_alert_named_has_no_second_one(self):
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}, "leaving-soon": {"at": "03:32", "enabled": True}})
        self.stop(3.4, 5)
        self.until(12)
        self.assertEqual(svc.problems, {})
        self.assertIn("Leaving Soon", self.pushes[0][1])
        self.assertNotIn("Leaving Soon sync failed", [t for t, _m in self.pushes])

    def test_still_away_is_one_push(self):
        self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}, "leaving-soon": {"at": "03:32", "enabled": True}})
        self.stop(3.4, 9)
        self.until(3, 38)
        self.assertEqual(self.pushes, [])
        self.until(3, 50)
        self.assertEqual([t for t, _m in self.pushes], ["Radarr or Sonarr isn't answering"])
        self.assertIn("Leaving Soon", self.pushes[0][1])

    def test_a_second_look_that_never_came(self):
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"enabled": False}})
        self.stop(3.4, 99)
        self.until(3, 34)
        self.assertEqual(self.pushes, [])
        svc.recheck_due.clear()                                # stopped before it, and its list lost
        self.until(3, 40, day=1)
        self.assertEqual(len(self.said("Radarr or Sonarr isn't answering")), 1)

    def test_without_a_second_look_it_is_said_at_once(self):
        svc = self.start(self.night())
        self.stop(0, 9)
        svc._recheck_on = lambda n: False
        svc.run_job("verify")
        self.assertIn(KEY, svc.problems)

    def test_the_first_look_survives_a_restart(self):
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}})
        self.stop(3.4, 9)
        self.until(3, 34)
        with open(os.path.join(svc.state_dir, "service.json"), encoding="utf-8") as fh:
            st = json.load(fh)["jobs"]["verify"]
        self.assertEqual((st["away"]["tries"], st["lib_down"]["libs"]), (1, ["radarr", "sonarr"]))


class InDocker(Night):
    """a stopped container's name can't be found on Docker's network"""
    LINE = "STOP: not found / not reachable: radarr (name not found); sonarr (name not found)"

    def test_one_alert_while_it_is_known_to_be_away(self):
        svc = self.start({"verify": {"at": "03:30"}, "fleet": {"every_hours": 6}, "leaving-soon": {"at": "04:00", "enabled": True}})
        self.stop(3.4, 40)
        self.other = {"leaving-soon": (2, [self.LINE])}
        self.until(5, day=1)
        self.assertEqual({t.replace("still open: ", "") for t, _m in self.pushes}, {"Radarr or Sonarr isn't answering"})
        self.assertEqual(svc.jobs["leaving-soon"]["lib_down"]["libs"], ["radarr", "sonarr"])
        self.assertIn("leaving-soon", svc.problems[KEY]["jobs"])

    def test_alone_it_can_be_a_wrong_address(self):
        svc = self.start(self.night())
        self.other = {"leaving-soon": (2, [self.LINE])}
        svc.run_job("leaving-soon")
        svc.run_job("leaving-soon")
        self.assertNotIn(KEY, svc.problems)
        self.assertTrue(self.pushes)

    def test_every_library_of_the_line(self):
        libs = ["radarr", "sonarr", "sonarr-anime"]
        nf = "STOP: not found / not reachable: "
        for summ, known, want in (
                ("radarr (connection refused); sonarr-anime (connection refused)", (), ["radarr", "sonarr-anime"]),
                ("radarr (name not found); sonarr (connection refused)", ("radarr",), ["radarr", "sonarr"]),
                ("radarr (name not found); sonarr (connection refused)", ("sonarr",), []),
                ("radarr (name not found) (--app radarr leaves out the other app)", ("radarr",), ["radarr"]),
                ("radarr (name not found)", (), []),
                ("radarr (connection refused); sonarr (timed out)", (), []),
                ("radarr (connection refused); sonarr (Sonarr refused the key (HTTP 401): copy it again)", ("sonarr",), [])):
            self.assertEqual(S.job_down_libs("audit", 2, nf + summ, [], libs, known), want, summ)


class WhatStaysAsItWas(Night):
    def test_a_real_fault_has_its_own_alert(self):
        svc = self.start({"verify": {"at": "03:30"}, "audit": {"at": "04:00"}})
        self.other = {"verify": (1, ["  FAIL  sonarr: Some.Title.S01E01.1080p.WEB-DL.x265-X",
                                     "VERIFY FAILED - the sweep is locked. Why: sonarr: Some.Title.S01E01.1080p.WEB-DL.x265-X"]),
                      "audit": (2, ["STOP: the config names a folder that isn't there"])}
        for n in ("verify", "audit", "audit"):
            svc.run_job(n)
        self.assertEqual(set(svc.problems), {"verify failed", "job failed: audit"})
        self.assertFalse(S.down_mark(svc.jobs["verify"]) or S.down_mark(svc.jobs["audit"]))

    def test_what_is_muted_or_moved_goes_its_own_way(self):
        for cfg, mute, job, want in (({"levels": {KEY: "digest"}}, None, "verify", {"verify failed"}),
                                     ({}, KEY, "verify", {"verify failed"}),
                                     ({"levels": {"job failed": "digest"}}, None, "audit", set()),
                                     ({}, "job failed: audit", "audit", {"job failed: audit"})):
            with self.subTest(cfg=cfg, mute=mute, job=job):
                svc = self.start(self.night())
                svc.cfg["notify"] = cfg
                svc.mutes = lambda m=mute: {m: 1} if m else {}
                svc.problems.clear()
                self.stop(0, 9)
                svc.run_job(job)
                svc.run_job(job)
                self.assertEqual(set(svc.problems), want)

    def test_another_finding_of_the_apps_check_is_still_said(self):
        svc = self.start({"fleet": {"every_hours": 6}})
        p = os.path.join(svc.state_dir, "fleet.json")
        os.makedirs(svc.state_dir, exist_ok=True)
        down = "NOT ANSWERING: radarr | Radarr | 2026-12-06T00:00:00 | connection refused"
        for new, line, want in ((["radarr|unreachable|"], "1 new: radarr unreachable", {KEY}),
                                (["radarr|unreachable|", "sonarr|health|DiskSpaceCheck"], "2 new: radarr unreachable",
                                 {KEY, "fleet problems"})):
            I.wjson(p, {"at": S.iso(self.clock()), "unreachable": ["radarr"], "new": new})
            self.other = {"fleet": (1, [down, f"FLEET: 0 danger, 0 warning(s), {len(new) - 1} health error(s) on 1 "
                                              f"instance(s), {line}; 1 not reachable"])}
            svc.run_job("fleet")
            self.assertEqual(set(svc.problems), want)
        self.assertNotIn("not answering", svc.problems["fleet problems"]["msg"])
        # radarr away can't say the finding is gone
        I.wjson(p, {"at": S.iso(self.clock()), "unreachable": ["radarr"], "new": []})
        self.other = {"fleet": (0, [down, "FLEET: 0 danger, 0 warning(s), 0 health error(s) on 1 instance(s), 0 new; 1 not "
                                          "reachable"])}
        svc.run_job("fleet")
        self.assertIn("fleet problems", svc.problems)

    def test_a_library_that_was_taken_out_never_answers_again(self):
        svc = self.start(self.night())
        self.stop(0, 99, "radarr")
        svc.run_job("verify")
        svc.run_job("verify")
        self.assertIn(KEY, svc.problems)
        svc.cfg["instances"].pop("radarr")
        svc._settle_problems()
        self.assertNotIn(KEY, svc.problems)
        self.assertNotIn("again", self.pushes[-1][1])
        self.assertIn("no longer set up", self.pushes[-1][1])

    def test_which_failures_count(self):
        libs = ["radarr", "sonarr", "sonarr-anime"]
        for name, rc, summ, want in (
                ("audit", 2, "STOP: no library answered (sonarr-anime): nothing was checked", ["sonarr-anime"]),
                ("audit", 2, "STOP: not found / not reachable: radarr (connection refused)", ["radarr"]),
                ("audit", 1, "AUDIT: 3 file(s); 1 library not read (radarr): the last results are kept", []),
                ("audit", 2, "radarr: GET /api/v3/movie failed: timed out", []),
                ("audit", 2, "radarr refused its key (HTTP 401)", []),
                ("audit", 2, "radarr: GET /api/v3/movie failed: HTTP 504 Gateway Timeout", []),       # up, and slow
                ("audit", 124, "STOP: no library answered (radarr): x", []),
                ("audit", 0, "no library answered (radarr)", [])):
            self.assertEqual(S.job_down_libs(name, rc, summ, [summ], libs), want, summ)


class ThePages(Night):
    def lists(self):
        self.svc._setup_progress_at = None
        return [S.html.unescape(S.re.sub(r"<[^>]+>", " ", r)) for r in S.status_lists(self.svc.status())[0]]

    def test_one_row_while_it_is_away_and_after(self):
        svc = self.start(self.night())
        self.stop(3.3, 7)
        self.until(4, 58)
        rows = [r for r in self.lists() if "answer" in r or "failed" in r]
        self.assertEqual(len(rows), 1, rows)                                 # before the Apps check has seen it
        self.assertIn("haven't answered since", rows[0])
        self.until(6, 50)
        rows = [r for r in self.lists() if "radarr" in r or "failed" in r]
        self.assertEqual(len([r for r in rows if "Library audit" in r]), 1, rows)
        self.assertIn("Once they answer, these run again by themselves:", " ".join(rows))
        self.assertIn("next time", " ".join(rows))                           # the ones that write
        self.assertEqual([i["what"] for i in svc.fix_items() if i["area"] == "problem"][:1], ["radarr isn't answering"])
        self.clock.t = SUNDAY + datetime.timedelta(hours=7, minutes=30)
        svc.run_job("fleet")
        rows = [r for r in self.lists() if "failed" in r]
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("were down", rows[0])
        self.assertIn("radarr and sonarr answer again.", rows[0])
        self.assertIn("Again by themselves now:", rows[0])
        self.assertIn("were down", " ".join(i["what"] for i in svc.fix_items() if i["area"] == "problem"))

    def test_the_state_survives_a_restart(self):
        svc = self.start(self.night())
        self.stop(3.3, 7)
        self.until(4, 58)
        svc.save()
        with open(os.path.join(svc.state_dir, "service.json"), encoding="utf-8") as fh:
            st = json.load(fh)
        self.assertEqual(st["problems"][KEY]["libs"], ["radarr", "sonarr"])
        self.assertEqual(st["jobs"]["audit"]["lib_down"]["libs"], ["radarr", "sonarr"])


if __name__ == "__main__":
    unittest.main()
