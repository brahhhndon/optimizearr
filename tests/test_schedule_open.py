"""A link to one job on Settings → Schedule opens that job's group (open=, checked against the jobs) and no other;
without it every group stays folded. Offline. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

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
        with open(S.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("tab=schedule#job-", src)
        self.assertEqual(len(re.findall(r"tab=schedule&open=", src)), 1)       # only schedule_url builds one


class Page(SC.Base):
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
