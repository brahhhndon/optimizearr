"""1.2.7, what the last review found in the alerts: a night an app was away, a target that was away twice, the level of the
quiet disk notice, and Leaving Soon's message to a household. Offline; made-up names only.
Run: python3 -m unittest discover -s tests -v"""
import datetime, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_disk_steady as D  # noqa: E402
import test_push_retry as P  # noqa: E402

KEY = P.KEY


class AwayTwice(P.Base):
    """a target that got the alert hears that it ended, also when the problem came back in between"""

    def test_the_fixed_one_waited(self):
        self.svc.alert(KEY, "x")
        self.down["pr_two"] = 500
        self.svc.resolve(KEY, "passed")
        self.svc.alert(KEY, "x again")
        self.down.clear()
        self.got.clear()
        self.svc.resolve(KEY, "passed")
        self.assertEqual(self.hosts("resolved"), ["pr_one", "pr_two"])

    def test_the_fixed_one_was_on_its_way(self):
        self.svc.alert(KEY, "x")
        self.down["pr_two"] = 500

        def back():
            self.during = None
            t = P.threading.Thread(target=self.svc.alert, args=(KEY, "x again"))
            t.start()
            t.join(10)
        self.during = lambda: self.asked[-1] == "pr_two" and back()
        self.svc.resolve(KEY, "passed")
        self.assertIn(KEY, self.svc.problems)
        self.down.clear()
        self.got.clear()
        self.svc.resolve(KEY, "passed")
        self.assertEqual(self.hosts("resolved"), ["pr_one", "pr_two"])

    def test_one_that_never_had_the_alert_hears_nothing(self):
        self.down["pr_two"] = 500
        self.svc.alert(KEY, "x")
        self.svc.resolve(KEY, "passed")
        self.svc.alert(KEY, "x again")
        self.down.clear()
        self.svc.resolve(KEY, "passed")
        self.assertNotIn("pr_two", self.hosts("resolved"))


class Levels(P.Base):
    def test_the_disk_alerts_level_never_raises_the_quiet_notice(self):
        for level, want in (("high", "low"), ("low", "low"), ("digest", "digest")):
            self.svc.cfg["notify"]["levels"] = {S.DISK_ALERT: level}
            self.assertEqual(self.svc.alert_level(S.DISK_STEADY_ALERT, "low"), want, level)
            self.assertEqual(self.svc.alert_level(S.DISK_LOW_ALERT, "high"), level)
        self.svc.cfg["notify"]["levels"] = {S.DISK_STEADY_ALERT: "high"}       # its own level is the owner's word
        self.assertEqual(self.svc.alert_level(S.DISK_STEADY_ALERT, "low"), "high")


class Household(P.Base):
    def test_two_runs_a_little_under_a_day_apart_are_both_sent(self):
        self.svc.cfg["notify"]["targets"] = [{"type": "webhook", "url_env": "PR_HOME", "details": True, "only": ["leaving soon"]}]
        for tag in ("NEW", "DUE", "SHRINK"):
            with self.subTest(tag):
                self.got.clear()
                self.svc.leaving_soon_notices([f"LEAVING SOON {tag}: Quiet Harbor"])
                self.clock.t += datetime.timedelta(hours=23, minutes=59)
                self.svc.leaving_soon_notices([f"LEAVING SOON {tag}: Second Harbor"])
                self.assertEqual(len(self.got), 2, self.got)
                self.assertIn("Second Harbor", self.got[1][3])


class DiskWhileAway(D.Alert):
    """a clean-up every week, 1,300 GB at the most, and nights on which radarr isn't there to be read"""

    def away(self, gone, frees=None, end=60):
        frees = frees or D.saw(end, 7, 1300)

        def each(n):
            if n in gone:
                self.svc.problems[S.APP_DOWN_ALERT] = {"since": S.iso(self.clock()), "reminders": 0, "msg": "x", "libs": ["radarr"]}
            else:
                self.svc.problems.pop(S.APP_DOWN_ALERT, None)
        got = self.nights(end, lambda n: [] if n in gone else [("radarr", frees[n] * D.G, D.TOTAL)], each=each)
        return [n for n, k, lv, _m in got if lv == "high" and n >= 30]

    def test_no_alert_while_its_app_is_away(self):
        """an old number is no news: the "not answering" problem says it"""
        got = self.away({50, 51, 52})
        self.assertFalse({50, 51, 52} & set(got), got)

    def test_one_missed_night_is_no_alert(self):
        for n in (50, 49):                                           # in the middle, and the night of a clean-up
            with self.subTest(n):
                self.fresh_start()
                self.assertEqual(self.away({n}), [])

    def test_two_missed_nights_are_loud_once_it_is_back(self):
        self.assertEqual(self.away({50, 51})[:1], [52])

    def test_a_nearly_full_disk_is_loud_all_the_same(self):
        frees = D.saw(60, 7, 1300)
        frees[49] = 40
        self.assertIn(49, self.away({50, 51}, frees))
        self.fresh_start()
        self.svc.problems[S.APP_DOWN_ALERT] = {"since": S.iso(self.clock()), "reminders": 0, "msg": "x", "libs": ["radarr"]}
        self.write([40 * D.G], total=D.TOTAL)
        self.svc.disk_check()
        self.assertIn(S.DISK_ALERT, self.svc.problems)

    def fresh_start(self):
        _testenv.new_history(self.cfg["state_dir"])
        for d in (self.svc.problems, self.svc.alerts, self.svc.alert_said, self.svc.disk_steady_told):
            d.clear()


for _n in dir(D.Alert):                 # those run in their own file
    if _n.startswith("test_"):
        setattr(DiskWhileAway, _n, None)

if __name__ == "__main__":
    unittest.main()
