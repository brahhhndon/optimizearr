"""A link to one job on Settings → Schedule opens that job's group (open=, checked against the jobs) and no other;
without it every group stays folded. Offline. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import datetime, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as SC  # noqa: E402


def groups(body):
    """each Schedule group's HTML, from its <details class=sched…> to the next one"""
    parts = re.split(r"(?=<details class=sched[ >])", body)[1:]
    return parts


class Helper(unittest.TestCase):
    def test_known_job_gets_open_and_fragment(self):
        self.assertEqual(S.schedule_url("sweep"), "/settings?tab=schedule&open=sweep#job-sweep")
        self.assertEqual(S.schedule_href("audit"), "/settings?tab=schedule&amp;open=audit#job-audit")

    def test_unknown_or_odd_name_gets_the_tab(self):
        for bad in ("nonsense", "", None, "audit'><b>", "AUDIT", "audit\n", "x" * 60):
            with self.subTest(bad=bad):
                self.assertEqual(S.schedule_url(bad), "/settings?tab=schedule")

    def test_no_literal_job_link_left(self):
        src = _testenv.service_source()
        self.assertNotIn("tab=schedule#job-", src)
        self.assertEqual(len(re.findall(r"tab=schedule&open=", src)), 1)       # only schedule_url builds one


class Typed(unittest.TestCase):
    """1.2.10 (F17-1): a time typed beside a button that isn't picked was dropped without a word"""
    CFG = {"service": {"jobs": {"audit": {"at": "05:00", "weekday": "mon"}, "drift": {"every_hours": 2}}}}

    def form(self, **over):
        f = {"section": "schedule", "en_audit": "on", "kind_audit": "at", "at_audit": "05:00", "wd_audit": "mon",
             "every_audit": "6", "unit_audit": "hours", "cron_audit": "",
             "en_drift": "on", "kind_drift": "every", "at_drift": "04:00", "wd_drift": "", "every_drift": "2",
             "unit_drift": "hours", "cron_drift": ""}
        return dict(f, **over)

    def refused(self, **over):
        with self.assertRaises(S.ScheduleFieldError) as cm:
            S.config_mutation(self.form(**over), self.CFG)
        return cm.exception

    def test_a_field_typed_beside_another_button_is_refused(self):
        e = self.refused(cron_audit="0 5 * * 2")
        self.assertEqual(e.job, "audit")
        for w in ("\u201ccron\u201d to 0 5 * * 2", "Pick it, or put the field back to empty."):
            self.assertIn(w, str(e))
        self.assertIn("back to 6.", str(self.refused(every_audit="12")))
        self.assertIn("back to hours.", str(self.refused(unit_audit="minutes")))
        self.assertIn("back to 04:00.", str(self.refused(at_drift="03:30")))
        self.assertIn("back to every day.", str(self.refused(wd_drift="tue")))

    def test_it_is_refused_beside_another_jobs_change_too(self):
        self.assertEqual(self.refused(cron_audit="0 5 * * 2", every_drift="3").job, "audit")

    def test_an_untouched_or_emptied_field_is_not_typed(self):
        for over in ({}, {"every_audit": ""}, {"cron_audit": "  "}):
            c = json.loads(json.dumps(self.CFG))
            S.config_mutation(self.form(**over), c)[0](c)
            jobs = c["service"]["jobs"]              # the other jobs' boxes aren't in this short form, so they read as off
            self.assertEqual({n: jobs[n] for n in ("audit", "drift")}, self.CFG["service"]["jobs"], over)

    def test_the_picked_field_saves(self):
        c = json.loads(json.dumps(self.CFG))
        S.config_mutation(self.form(kind_audit="cron", cron_audit="0 5 * * 2"), c)[0](c)
        self.assertEqual(c["service"]["jobs"]["audit"], {"cron": "0 5 * * 2"})

    def test_a_time_without_its_colon(self):
        """1.2.10 (X5-1): the iPhone's number pad has no colon"""
        for typed in ("0330", "330", "03:30"):
            self.assertEqual(S.schedule_timing("audit", {"kind_audit": "at", "at_audit": typed}), {"at": "03:30"})
        for bad in ("2400", "0370", "12", "33000", "\u0663\u0663\u0660"):
            with self.assertRaises(S.ScheduleFieldError, msg=bad):
                S.schedule_timing("audit", {"kind_audit": "at", "at_audit": bad})
        self.assertIn("03:30", S.schedule_preview("audit", {"kind": "at", "at": "0330"},
                                                  datetime.datetime(2026, 12, 8, 1, 0))["words"])
        c = json.loads(json.dumps(self.CFG))                                   # "0400" is the drawn 04:00: no change
        S.config_mutation(self.form(at_audit="0500", at_drift="0400"), c)[0](c)
        jobs = c["service"]["jobs"]
        self.assertEqual({n: jobs[n] for n in ("audit", "drift")}, self.CFG["service"]["jobs"])

    def test_the_live_preview_says_nothing_of_it(self):
        self.assertEqual(S.schedule_timing("audit", self.form(cron_audit="0 5 * * 2")), {"at": "05:00", "weekday": "mon"})


class Page(SC.Base):
    def test_a_refused_save_knows_the_saved_value(self):
        typed = {"schedule": {"kind_audit": "at", "at_audit": "05:00", "cron_audit": "0 5 * * 2"}}
        jobs = {"audit": {"at": "05:00"}}
        h = S.render_config_tab("schedule", {"jobs": jobs, "typed": typed}, "password")
        self.assertRegex(h, r"name='cron_audit' value='0 5 \* \* 2'[^>]* data-saved=''")
        self.assertNotRegex(h, r"name='at_audit'[^>]*data-saved")
        self.assertNotIn("data-saved", S.render_config_tab("schedule", {"jobs": jobs}, "password"))

    def get(self, q):
        code, body = self.req("GET", "/settings?tab=schedule" + q, self.ck)[:2]
        self.assertEqual(code, 200)
        return body.decode()

    def test_open_opens_the_one_group_holding_the_job(self):
        for job in ("audit", "sweep"):
            with self.subTest(job=job):
                opened = [g for g in groups(self.get("&open=" + job)) if g.startswith("<details class=sched open>")]
                self.assertEqual(len(opened), 1)
                self.assertIn(f"id='job-{job}'", opened[0])

    def test_no_open_or_a_wrong_one_opens_none(self):
        for q in ("", "&open=nonsense", "&open=audit%27%3E", "&open=leaving_soon"):
            with self.subTest(q=q):
                body = self.get(q)
                # only a group with a recommended job off opens by itself (P27 5.F2); here, Core checks
                opened = [g for g in groups(body) if g.startswith("<details class=sched open>")]
                self.assertTrue(all(re.search(r"recommended jobs? off:", g.split("</summary>")[0]) for g in opened), q)
                self.assertIn("<details class=sched>", body)


if __name__ == "__main__":
    unittest.main()
