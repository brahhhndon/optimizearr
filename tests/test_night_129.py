"""1.2.9: Last night holds the whole night, says why it had no search, and Status says it in one sentence. Offline."""
import datetime, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_round26_activity_setup import NIGHT_NOW, night_of_rows  # noqa: E402
from test_status_page import status  # noqa: E402


def text(h):
    return re.sub("<[^>]+>", "", h)


class TheReportAfterTheNight(C.ServiceBase):
    """F1-1: files that came in from 05:00 to 08:00 were in no Last night"""

    def alone(self, svc):
        """no other job is due: a tick runs one job"""
        svc.next.update({k: datetime.datetime(2026, 12, 30) for k, at in svc.next.items() if at is not None and k != "upgrade-report"})

    def ran(self, *times, spec=None, at=(5, 0)):
        """the upgrade report's runs, ticking at each of these times of 5 December"""
        self.clock.t = datetime.datetime(2026, 12, 4, 22, 0)
        svc = self.svc = self.service({"upgrade-report": spec or {"at": "05:00"}})
        svc.jobs["upgrade-report"] = {"last": "2026-12-04T05:00:00", "rc": 0}
        svc.next["upgrade-report"] = datetime.datetime(2026, 12, 5, *at)
        self.alone(svc)
        got = []
        for h, m in times:
            self.clock.t = datetime.datetime(2026, 12, 5, h, m)
            before = len(self.runner.calls)
            svc.tick()
            got += [f"{h:02d}:{m:02d}"] * self.runner.calls[before:].count("upgrade-report")
        return got

    def test_it_reads_once_more_after_the_night(self):
        self.assertEqual(self.ran((5, 0), (7, 0), (8, 0), (8, 5), (8, 6), (12, 0), (21, 0)), ["05:00", "08:05"])
        self.assertEqual(self.svc.next["upgrade-report"], datetime.datetime(2026, 12, 6, 5, 0))     # its own time stays

    def test_not_a_report_that_is_off(self):
        self.assertEqual(self.ran((5, 0), (6, 0)), ["05:00"])                       # it ran in the night, its next is tomorrow
        self.svc.svc["jobs"]["upgrade-report"] = dict(self.svc.job_spec("upgrade-report"), enabled=False)
        before = len(self.runner.calls)
        for m in (5, 6):
            self.clock.t = datetime.datetime(2026, 12, 5, 8, m)
            self.svc.tick()
        self.assertNotIn("upgrade-report", self.runner.calls[before:])

    def test_not_one_that_already_ran_after_the_night(self):
        self.assertEqual(self.ran((8, 30), (9, 0), (10, 0), spec={"at": "08:30"}, at=(8, 30)), ["08:30"])

    def test_not_one_that_runs_again_today(self):
        self.assertEqual(self.ran((5, 0), (8, 5), (10, 0), spec={"every_hours": 6}), ["05:00"])

    def test_not_after_a_night_it_did_not_run_in(self):
        self.clock.t = datetime.datetime(2026, 12, 5, 7, 0)
        svc = self.service({"upgrade-report": {"at": "05:00", "weekday": "sun"}})
        svc.jobs["upgrade-report"] = {"last": "2026-11-29T05:00:00", "rc": 0}
        svc.next["upgrade-report"] = datetime.datetime(2026, 12, 6, 5, 0)
        self.alone(svc)
        self.clock.t = datetime.datetime(2026, 12, 5, 8, 30)
        svc.tick()
        self.assertEqual(self.runner.calls, [])


class ANightWithoutASearch(unittest.TestCase):
    """F1-4: "looked for nothing" while the search was held read as "nothing left to look for" """

    def search(self, word, **kw):
        _ev, night = night_of_rows(searches=kw.get("searches", []))
        return S.night_lines(night[0], lambda k: "/x", reads={"search": word}, filtered=kw.get("filtered", False))[1]

    def test_it_says_that_it_is_held(self):
        self.assertEqual(text(self.search("held")), "The search looked for no title. It is held now (Upgrade search →)")
        self.assertIn("href='/search#sweep'", self.search("held"))
        self.assertIn("It is off now", self.search("off"))

    def test_only_then(self):
        # "for nothing" reads as "nothing left to look for", whatever it does now; "waiting" could be a plain pause
        for word in ("running", "waiting", "stopping", None):
            self.assertEqual(self.search(word), "The search looked for no title", word)
        self.assertEqual(self.search("held", filtered=True), "No search matches the filter")
        one = [{"at": "2026-12-15T01:30:00", "result": "nothing", "instance": "sonarr", "title": "Dark"}]
        self.assertEqual(self.search("held", searches=one), "The search looked for 1 title and grabbed none")


class StatusSaysLastNight(C.ServiceBase):
    """X1-2: one sentence in the green card, with Last night's numbers and links"""

    def said(self, now=NIGHT_NOW, reads=None, **kw):
        _ev, (rows, _start, end) = night_of_rows(now=now, **kw)
        return S.night_status_html(rows, reads or {}, end, now)

    def test_the_sentence(self):
        h = self.said()
        self.assertEqual(text(h), "Last night: 3 files came in: 2 upgraded, 1 imported. The search looked for 3 titles and "
                                  "grabbed 1. 1 job failed.")
        for k in ("files", "upgraded", "grabbed", "failed"):
            self.assertIn(f"/activity?kind=overnight&amp;only={k}'", h)

    def test_a_quiet_night(self):
        ok = {"queue": {"runs": [{"at": "2026-12-15T03:30:00", "rc": 0, "kind": "ok"}]}}
        self.assertEqual(text(self.said(imports=0, searches=[], jobs=ok, reads={"search": "held"})),
                         "Last night: no file came in. The search looked for no title. It is held now (Upgrade search →). "
                         "No job failed.")
        self.assertTrue(text(self.said(imports=0, searches=[], jobs={})).endswith(" No job ran."))

    def test_a_search_that_is_off_is_not_said_every_day(self):
        self.assertEqual(text(self.said(imports=0, searches=[], jobs={}, reads={"search": "off"})),
                         "Last night: no file came in. No job ran.")
        self.assertIn("The search looked for 3 titles", text(self.said(reads={"search": "off"})))      # turned off since

    def test_a_library_that_was_not_read_is_named(self):
        _ev, (rows, start, end) = night_of_rows(imports=0)
        rep = {"at": "2026-12-15T09:00:00", "instances": {"radarr": {"recent": []}, "son<arr": {"recent": [], "not_read": True}}}
        reads = S.night_reads("/none", rep, [], [], [], start, end)
        h = S.night_status_html(rows, reads, end, NIGHT_NOW)
        self.assertIn("no file came in <span class=mut>(the last upgrade report couldn't read son&lt;arr)</span>. ", h)
        del rep["instances"]["son<arr"]["not_read"]
        self.assertNotIn("unread", S.night_reads("/none", rep, [], [], [], start, end))

    def test_the_night_still_going(self):
        self.assertTrue(text(self.said(now=datetime.datetime(2026, 12, 15, 6, 30))).startswith("Last night so far: "))

    def test_nothing_known_says_nothing(self):
        self.assertEqual(S.night_status_html([], {"files_at": None}, NIGHT_NOW, NIGHT_NOW), "")

    def test_the_card(self):
        kw = {"sweep_day": {"grabs": 5}, "strip": {"saved_gb_30d": 350.8}}
        h = S.needs_you_html(status(last_night="<a href='/activity'>Last night</a>: x.", **kw))
        self.assertIn("<b>All good.</b> <span class=vsub><a href='/activity'>Last night</a>: x.</span>", h)
        self.assertNotIn("saved in 30 days", h)                     # its own tile says it
        self.assertIn("saved in 30 days", S.needs_you_html(status(**kw)))

    def test_the_service_makes_it_from_its_own_files(self):
        self.clock.t = datetime.datetime(2026, 12, 5, 9, 0)
        svc = self.service({})
        with open(os.path.join(svc.state_dir, "sweep-history.jsonl"), "w") as fh:
            for at in ("2026-12-04T12:00:00", "2026-12-05T01:00:00", "2026-12-05T02:00:00"):
                fh.write('{"at": "%s", "instance": "radarr", "id": 1, "title": "Dune", "result": "nothing"}\n' % at)
        self.assertIn("The search looked for 2 titles and grabbed none.", text(S.last_night_status(svc)))


if __name__ == "__main__":
    unittest.main()
