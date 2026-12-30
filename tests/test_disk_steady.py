"""1.2.7 (M5-1): a disk that regular clean-ups keep steady gets a quiet notice, not the alert; any doubt is the alert.
Offline. Run: python3 -m unittest discover -s tests -v"""
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_fix113c_ops as F  # noqa: E402

G, DAY, TOTAL = 10 ** 9, 86400, 20000 * 10 ** 9


def saw(nights, per=14, top=2000, use=100, back=None, stop=None):
    """nightly free GB: `use` a night, and every `per` nights a clean-up back to `top` (back(k): to that much at the k-th).
    stop: no clean-up from this night on"""
    out, free = [], top
    for n in range(nights):
        if n and n % per == 0 and (stop is None or n < stop):
            free = back(n // per) if back else top
        elif n:
            free -= use
        out.append(free)
    return out


def points(frees, total=TOTAL):
    return [(i * DAY, None if f is None else f * G, total) for i, f in enumerate(frees)]


def arrtool_jumps(frees):
    return S.arrtool.free_jumps([p[:2] for p in points(frees)])


def steady(pts, now=None):
    return S.disk_steady(pts, pts[-1][0] + 60 if now is None else now)


class Rule(unittest.TestCase):
    def test_steady_clean_ups(self):
        self.assertEqual(steady(points(saw(29))), {"n": 2, "low": 700 * G})
        self.assertEqual(steady(points(saw(30, 7, 1200))), {"n": 4, "low": 600 * G})
        self.assertTrue(steady(points(saw(31, 10, 1500))))

    def test_rising_low_points_are_fine_and_falling_ones_are_not(self):
        self.assertTrue(steady(points(saw(29, 7, back=lambda k: 2000 + 100 * k))))
        self.assertIsNone(steady(points(saw(29, 7, back=lambda k: 2000 - 150 * k))))
        # one low point a little lower holds; a slow slide over the month doesn't
        self.assertTrue(steady(points(saw(29, 7, back=lambda k: 1980 if k == 2 else 2000))))
        self.assertIsNone(steady(points(saw(29, 7, back=lambda k: 2000 - 30 * k))))

    def test_a_clean_up_that_stops(self):
        frees = saw(60, 7, 1200, stop=28)
        self.assertTrue(steady(points(frees[:28])))                  # the night it is due: 600 GB, as always
        self.assertIsNone(steady(points(frees[:29])))                # the night after: under every low point
        slow = [2000 - 20 * (n % 7) if n < 21 else 2000 - 2 * (n - 21) for n in range(40)]       # little is used since
        self.assertTrue(steady(points(slow[:29])))
        self.assertIsNone(steady(points(slow[:33])))                 # but none for 11 nights, where 7 was the longest

    def test_too_little_to_go_by(self):
        self.assertIsNone(steady(points(saw(27))))                   # one clean-up
        two = [2000, 1980, 1960, 1940, 1500] * 2 + [2000, 1980]      # two, in 12 nights
        self.assertEqual(arrtool_jumps(two), [5, 10])
        self.assertIsNone(steady(points(two)))
        self.assertTrue(steady(points(two + [1960, 1940])))          # and in 14
        self.assertIsNone(steady(points([2000 - 100 * n for n in range(18)])))

    def test_a_gap_in_the_readings(self):
        pts = points(saw(29, 7))                                     # plenty of room: only the gap speaks against it
        self.assertTrue(steady(pts))
        for bad in (pts[:10] + [(10 * DAY, None, TOTAL)] + pts[11:],
                    pts[:10] + [(10 * DAY, pts[10][1], None)] + pts[11:]):
            self.assertIsNone(steady(bad))
        # one night an app was away, in the middle or the one of a clean-up; never two, on their own or in a row
        for n in (10, 14):
            self.assertTrue(steady(pts[:n] + pts[n + 1:]), n)
        self.assertIsNone(steady(pts[:10] + pts[12:]))
        self.assertIsNone(steady(pts[:10] + pts[11:16] + pts[17:]))
        # what went over it counts as one night: 1.9 times the worst one, and room for three of the worst one only
        near = points(saw(29, 7, 1000))
        self.assertTrue(steady(near))
        self.assertIsNone(steady(near[:10] + [(t, f + 10 * G, o) for t, f, o in near[11:14]] + near[14:]))
        # and not when more went over it than two nights like the worst one could use, nor when two nights in a row are
        # missing: here nothing else speaks against it
        def second(free):
            return pts[:7] + [(n * DAY, f * G, TOTAL) for n, f in free.items()] + pts[14:]
        self.assertTrue(steady(second({7: 2000, 8: 1900, 10: 1700, 11: 1600, 12: 1500, 13: 1400})))
        self.assertIsNone(steady(second({7: 2000, 8: 1900, 10: 1650, 11: 1570, 12: 1490, 13: 1400})))
        self.assertIsNone(steady(second({7: 2000, 8: 1900, 11: 1700, 12: 1560, 13: 1460})))
        self.assertTrue(steady(pts))
        self.assertIsNone(steady(pts, now=pts[-1][0] + 2 * DAY))     # nothing read since

    def test_another_size_is_no_clean_up(self):
        pts = points(saw(29, 7, 1200))
        self.assertIsNone(steady(pts[:14] + [(t, f, TOTAL + 600 * G) for t, f, _t in pts[14:]]))
        self.assertTrue(steady([(t, f, TOTAL + i) for i, (t, f, _t) in enumerate(pts)]))         # a few bytes

    def test_near_the_nearly_full_line(self):
        self.assertTrue(steady(points(saw(29, 7, 960))))             # 360 GB at the lowest, the line is 50
        self.assertIsNone(steady(points(saw(29, 7, 940))))           # 340: three more nights leave 40
        self.assertTrue(steady(points(saw(29, 14, 1760))))           # 460
        self.assertIsNone(steady(points(saw(29, 14, 1560))))         # 260: the loud alert would come two nights before it is full

    def test_a_clean_up_over_two_nights_is_one(self):
        frees = saw(42, 14, 2000, 40)                                # 1480 GB before each
        for n in (14, 28):
            frees[n], frees[n + 1] = 1740, 2000
        self.assertEqual(arrtool_jumps(frees), [14, 15, 28, 29])
        self.assertEqual(steady(points(frees)), {"n": 2, "low": 1480 * G})


class Alert(F.OneForecastEverywhere):
    """the real disk_check, night by night"""

    def pushes(self, frees, total=TOTAL, **kw):
        return self.nights(len(frees), lambda n: [("radarr", None if frees[n] is None else frees[n] * G, total)], **kw)

    def levels(self, got, after=0):
        return [(n, lv) for n, _k, lv, _m in got if n >= after]

    def test_steady_clean_ups_give_a_quiet_notice(self):
        got = self.pushes(saw(91))
        loud = [n for n, _k, lv, _m in got if lv == "high"]
        self.assertTrue(loud and all(n < 28 for n in loud), loud)    # until two clean-ups are seen
        notes = [(n, lv, m) for n, k, lv, m in got if k == S.DISK_STEADY_ALERT]
        self.assertEqual([lv for _n, lv, _m in notes], ["low"] * len(notes))
        self.assertTrue(1 <= len(notes) <= 3, notes)
        self.assertRegex(notes[0][2], r"^radarr: about \d+ days left without your next clean-up\. If a clean-up is missed")
        self.assertNotIn(S.DISK_ALERT, self.svc.problems)

    def test_the_loud_alert_comes_when_the_clean_ups_stop(self):
        got = self.pushes(saw(80, 7, 1200, stop=63))
        self.assertEqual([x for x in self.levels(got, 30) if x[1] == "high"][0], (63, "high"))
        said = next(m for n, _k, lv, m in got if n == 63 and lv == "high")
        self.assertNotIn("without your next clean-up", said)

    def test_a_missing_night_is_the_loud_alert(self):
        frees = saw(60, 7, 1300)                                     # room for more than three nights, the gap's two in one too
        frees[50] = None
        got = self.pushes(frees)
        self.assertEqual([n for n, lv in self.levels(got, 30) if lv == "high"][:1], [50])

    def test_nearly_full_is_loud(self):
        got = self.pushes(saw(60, 7, 1200, stop=None)[:55] + [40] * 3)
        near = [(n, k, lv) for n, k, lv, _m in got if n >= 30 and lv == "high"]
        self.assertEqual(near[0][0], 55)
        F._testenv.new_history(self.cfg["state_dir"])
        self.svc.problems.clear()
        steady_low = self.pushes([100 - 10 * (n % 7) for n in range(40)])        # its low point is under the line
        self.assertFalse([k for _n, k, _l, _m in steady_low if k == S.DISK_STEADY_ALERT])
        self.assertIn(S.DISK_ALERT, self.svc.problems)

    def test_nearly_full_wins_over_steady(self):
        """a disk that is both is said loudly, and not in the notice's words"""
        real = S.trends

        def both(*a, **kw):
            libs, shared = real(*a, **kw)
            for v in libs.values():
                v["low"] = v["low"] or bool(v["steady"])
            return libs, shared
        with F.mock.patch.object(S, "trends", both):
            got = self.pushes(saw(40, 7, 1200))
        self.assertFalse([k for _n, k, _l, _m in got if k == S.DISK_STEADY_ALERT])
        self.assertIn(S.DISK_ALERT, self.svc.problems)
        self.assertNotIn("without your next clean-up", str(self.svc.problems[S.DISK_ALERT]))

    def test_a_borrowed_size_is_no_proof(self):
        """a library that gives no size borrows it from one with the same free space: its own disk's isn't known"""
        self.nights(28, lambda n: [("radarr", saw(28, 7, 1200)[n] * G, TOTAL), ("sonarr", saw(28, 7, 1200)[n] * G, None)])
        libs, _ = S.trends(self.cfg["state_dir"], now=self.clock() + datetime.timedelta(days=27))
        self.assertEqual([(bool(libs[n]["lent"]), bool(libs[n]["steady"])) for n in ("radarr", "sonarr")], [(False, True), (True, False)])

    def test_the_real_push_isnt_followed_by_the_notice(self):
        """the "fixed" message says it already, so the notice waits its 30 days"""
        def each(_n):
            p = self.svc.problems.get(S.DISK_ALERT)
            if p:
                p["sent_to"] = ["ntfy"]
        got = self.pushes(saw(40, 7, 1200), each=each)
        end = next(n for n, _k, lv, _m in got if lv == "resolved")
        self.assertLess(end, 39)                                     # nights were left in which it could have come
        self.assertEqual(set(self.svc.disk_steady_told), {"radarr"})
        self.assertFalse([n for n, k, _l, _m in got if k == S.DISK_STEADY_ALERT and n < end + 30], got)

    def test_an_open_alert_ends_in_true_words(self):
        got = self.pushes(saw(40, 7, 1200))
        end = [m for _n, _k, lv, m in got if lv == "resolved"]
        self.assertTrue(end and "Your clean-ups keep the space steady" in end[-1], got)

    def test_two_disks_are_a_sentence_each(self):
        a, b = saw(75, 7, 1200), saw(75, 7, 1000, 80)
        got = self.nights(75, lambda n: [("radarr", a[n] * G, TOTAL), ("sonarr", b[n] * G, 2 * TOTAL)])
        two = r"radarr: about \d+ days left without your next clean-up\. sonarr: about \d+ days left without your next clean-up"
        self.assertRegex([m for _n, _k, lv, m in got if lv == "resolved"][-1], r"^No disk is nearly full\. " + two + r"\. Your clean-ups keep the space steady; it had been open")
        self.assertRegex([m for _n, k, _l, m in got if k == S.DISK_STEADY_ALERT][-1], "^" + two + r"\. If a clean-up is missed")

    def test_a_forecast_that_swings_around_the_limit_is_one_alert(self):
        """1001d: over the limit, but not clearly, the alert stays open and says nothing; clearly over, it ends once"""
        real, days = S.trends, [13.5, 14.5, 13.6, 15, 13.7, 17, 13.5, 17.4, 18, 18, 14.5, 13.5]

        def swing(*a, **kw):
            libs, shared = real(*a, **kw)
            libs["radarr"].update(early=None, steady=None, judged=True, low=False, pace="recent", days_left=float(days[self.night]))
            return libs, shared
        with F.mock.patch.object(S, "trends", swing):
            got = self.pushes([1500] * len(days))
        self.assertEqual([(n, lv) for n, lv in self.levels(got) if n not in (2, 4)],       # 2 and 4: the reminders
                         [(0, "high"), (8, "resolved"), (11, "high")])

    def test_mutes(self):
        self.mute(S.DISK_STEADY_ALERT)
        got = self.pushes(saw(60))
        self.assertTrue([k for _n, k, lv, _m in got if k == S.DISK_ALERT and lv == "high"])      # the loud one still comes
        self.assertFalse([k for _n, k, _l, _m in got if k == S.DISK_STEADY_ALERT])
        self.mute(S.DISK_ALERT)
        self.assertTrue(self.svc.muted(S.DISK_STEADY_ALERT))
        self.assertIn("still sent", S.mute_confirm(S.DISK_STEADY_ALERT, "7"))

    def test_the_pages_say_it(self):
        self.fresh([f * G for f in saw(28, 7, 1200)], total=TOTAL)
        libs, shared = self.svc.trends()
        for h in (S.render_trends(libs, shared), S.status_tiles(self.svc.status()), S.render_weekly(self.svc.weekly_data())):
            self.assertRegex(h, "about [0-9]+ days( left|,) without your next clean-up")
        self.assertIn("before each of the last 3 it still had at least 600", F.text(S.render_trends(libs, shared)).replace("\xa0", " "))


# only this file's tests: the inherited ones run in test_fix113c_ops
for _n in dir(F.OneForecastEverywhere):
    if _n.startswith("test_"):
        setattr(Alert, _n, None)

if __name__ == "__main__":
    unittest.main()
