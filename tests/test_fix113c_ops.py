"""1.1.3, third live review: the disk forecast after a jump, Run all's results, jobs whose findings are counted
elsewhere, torrents only qBittorrent has, queue cleaning's rows in Activity, the upgrade search's counts and pauses,
strikes that start again, Status' ready plan and its line for one check. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_recheck as R  # noqa: E402
from test_trends_alerts import hist_line  # noqa: E402

DAY, TB = 86400, 1e12


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))


def fall(start, per_day, n, at=0):
    """n nightly readings that lose per_day each"""
    return [(at + i * DAY, start - i * per_day) for i in range(n)]


class ForecastAfterAJump(unittest.TestCase):
    """OPS-1"""
    OLD = fall(10 * TB, 0.2 * TB, 20)                                  # 20 nights, 0.2 TB a day

    def added(self, n, per_day=0.2 * TB, by=12 * TB):
        return self.OLD + fall(self.OLD[-1][1] + by, per_day, n, at=20 * DAY)

    def test_a_disk_added_keeps_the_pace_from_before_it(self):
        fc = S.disk_forecast(self.added(1))
        self.assertEqual(fc["pace"], "before")
        self.assertAlmostEqual(fc["days"], (6.2 + 12) / 0.2, delta=0.2)            # today's free space, the old pace
        # the old way: one line through the jump, years or nothing
        wrong = S.forecast_days(self.added(1))
        self.assertTrue(wrong is None or wrong > 2 * fc["days"])

    def test_its_own_days_once_there_are_enough(self):
        self.assertEqual(S.disk_forecast(self.added(2))["pace"], "before")
        self.assertEqual(S.disk_forecast(self.added(6, per_day=0.4 * TB))["pace"], "before")      # 1.1.8: a week of them
        fc = S.disk_forecast(self.added(7, per_day=0.4 * TB))
        self.assertEqual(fc["pace"], "after")
        self.assertAlmostEqual(fc["days"], (18.2 - 2.4) / 0.4, delta=0.2)

    def test_a_big_clean_up_counts_too(self):
        fc = S.disk_forecast(self.added(1, by=3 * TB))
        self.assertEqual((fc["pace"], fc["days"]), ("before", 46.0))

    def test_a_disk_that_fills_is_never_hidden(self):
        fc = S.disk_forecast(self.OLD)
        self.assertEqual((fc["pace"], fc["jump"], fc["days"]), ("recent", None, 31.0))
        # small nightly ups and downs, and a small clean-up, are no jump
        wobble = [(t, y + (0.1 * TB if i % 3 == 0 else 0)) for i, (t, y) in enumerate(self.OLD)]
        self.assertEqual(S.disk_forecast(wobble)["pace"], "recent")
        # after a jump the disk still fills: under six months stays amber
        v = {"days_left": S.disk_forecast(self.added(1))["days"], "pace": "before", "jump": 20 * DAY}
        self.assertLess(v["days_left"], 180)

    def test_no_forecast_from_too_little(self):
        self.assertIsNone(S.disk_forecast(fall(5 * TB, 0.1 * TB, 2)))
        self.assertIsNone(S.disk_forecast(fall(1 * TB, 0.1 * TB, 2) + fall(9 * TB, 0.1 * TB, 1, at=2 * DAY)))

    def test_a_week_of_nights_or_three_over_two_weeks(self):
        """N7-1 (1.1.8): the first nights swing too much; several readings in one night are one"""
        self.assertIsNone(S.disk_forecast(fall(5 * TB, 0.1 * TB, 6)))
        self.assertEqual(S.disk_forecast(fall(5 * TB, 0.1 * TB, 7))["days"], 44.0)
        self.assertIsNone(S.disk_forecast([(t / 24, y) for t, y in fall(5 * TB, 0.1 * TB, 40)]))
        weekly = [(7 * t, y) for t, y in fall(5 * TB, 0.7 * TB, 3)]
        self.assertEqual(S.disk_forecast(weekly)["days"], 36.0)
        self.assertIsNone(S.disk_forecast(weekly[:2]))

    def test_the_size_of_the_disk_changed(self):
        """1.1.8: a disk added or removed is no trend, in either direction, with or without the total size"""
        old = fall(10 * TB, 0.2 * TB, 20)
        for by, kind in ((12 * TB, "up"), (-5 * TB, "down")):
            new = fall(old[-1][1] + by, 0.2 * TB, 3, at=20 * DAY)
            days = round(new[-1][1] / (0.2 * TB), 1)
            fc = S.disk_forecast(old + new)
            self.assertEqual((fc["pace"], fc["kind"], fc["days"]), ("before", kind, days))
            sized = [(t, y, 40 * TB) for t, y in old] + [(t, y, 40 * TB + by) for t, y in new]
            fc = S.disk_forecast(sized)
            self.assertEqual((fc["pace"], fc["kind"], fc["days"]), ("before", "size", days))
            self.assertIn("total size changed", S.pace_long(fc))
        # a small disk added, too little to stand out in the free space, still shows in the total
        still = [(i * DAY, 5 * TB, 10 * TB) for i in range(4)]
        self.assertEqual(S.disk_breaks(still + [(4 * DAY, 5.15 * TB, 10.2 * TB)]), [(4, "size")])
        # with one total on both sides, a big drop is real use: it stays in the line
        used = [(t, y, 40 * TB) for t, y in old + fall(old[-1][1] - 5 * TB, 0.2 * TB, 3, at=20 * DAY)]
        self.assertEqual(S.disk_forecast(used)["pace"], "recent")

    def test_a_night_without_the_total_hides_no_disk(self):
        """R3-4: the last known total counts; with the same one on both sides of the gap a drop is real use"""
        old = [(t, y, 40 * TB) for t, y in fall(10 * TB, 0.02 * TB, 8)]
        gone = old + [(8 * DAY, 9.6 * TB, None), (9 * DAY, 9.58 * TB, 36 * TB), (10 * DAY, 9.56 * TB, 36 * TB)]
        self.assertEqual(S.disk_breaks(gone), [(9, "size")])
        self.assertEqual(S.disk_breaks(old + [(8 * DAY, 5 * TB, None), (9 * DAY, 4.98 * TB, 40 * TB)]), [])

    def test_the_alert_is_never_later_than_in_1_1_7(self):
        """R3-1: the night of the first alert (under 14 days), night by night; 1.1.7's own nights beside it"""
        G = 1e9

        def rows(*parts):                                             # (first, a night, nights, total)
            out = []
            for first, per, n, tot in parts:
                out += [(first * G - per * G * i, tot and tot * G) for i in range(n)]
            return [(i * DAY, f, t) for i, (f, t) in enumerate(out)]

        def first(pts):
            for n in range(1, len(pts) + 1):
                ds = [x["days"] for x in (S.disk_forecast(pts[:n]), S.early_forecast(pts[:n])) if x]
                if any(d is not None and d < 14 for d in ds):
                    return n
        T_ = 20000
        for name, pts, old in (
                ("slow fill", rows((2000, 60, 40, T_)), 21),
                ("fast after a clean-up", rows((1500, 20, 20, T_), (3000, 500, 7, T_)), 23),
                ("a new setup", rows((1000, 180, 6, T_)), 3),
                ("a disk added", rows((1500, 20, 20, T_), (5100, 600, 9, 24000)), 23),
                ("use speeds up, no totals", rows((1500, 15, 20, None), (1100, 150, 8, None)), 26),
                ("missing nights", [p for i, p in enumerate(rows((2000, 60, 34, T_))) if i % 4 == 0], 6)):
            self.assertEqual(first(pts), old, name)
        # a disk removed: 1.1.7 read the step as use. The total says it isn't, and the nights after it count at once
        self.assertIsNone(first(rows((9000, 20, 20, T_), (4600, 20, 20, 16000))))
        self.assertEqual(first(rows((9000, 20, 20, T_), (4600, 500, 10, 16000))), 23)             # 1.1.7: 25

    def test_two_big_writes_are_use_and_one_disk_removed_is_not(self):
        """1.1.9 (RCC-1): a quiet pool's total stands still to the byte, then two big writes elsewhere take from it and from
        the free space alike. The price, taken on purpose: two disks really removed within the readings look the same"""
        def rows(*at):                                               # own use of 10 GB a night; 1.6 TB gone on each of these nights
            return [(i * DAY, 4 * TB - 0.01 * TB * i - 1.6 * TB * sum(i >= n for n in at),
                     20 * TB - 1.6 * TB * sum(i >= n for n in at)) for i in range(16)]
        two, one = rows(8, 13), rows(8)
        self.assertEqual(S.disk_breaks(two), [])
        self.assertLess(S.early_forecast(two)["days"], 14)
        self.assertEqual(S.disk_breaks(one), [(8, "size")])
        for n in range(3, len(one) + 1):
            for f in (S.disk_forecast(one[:n]), S.early_forecast(one[:n])):
                self.assertTrue(f is None or f["days"] is None or f["days"] > 100, (n, f))
        # one disk removed and one added is still two clear steps
        self.assertEqual([k for _i, k in S.disk_breaks([(t, y, tot + (4 * TB if t >= 12 * DAY else 0)) for t, y, tot in one])],
                         ["size", "size"])

    def test_a_total_that_drifts_is_no_disk_removed(self):
        """RCB-1: a ZFS dataset's total falls with what other datasets write: 1.1.7's own nights, and use, not a size change"""
        for start, per, first in ((6000, 250, 12), (3000, 150, 8)):
            pts = [(i * DAY, (start - per * i) * 1e9, (start + 500 - per * i) * 1e9) for i in range(first)]
            self.assertEqual(S.disk_breaks(pts), [])
            self.assertLess(S.early_forecast(pts)["days"], 14)
            self.assertGreaterEqual(S.early_forecast(pts[:-1])["days"], 14)
        # quiet nights that move the total a little, then one big write: no clear step either, so use
        pts = [(i * DAY, (5000 - i * 0.01) * 1e9, (8000 - i * 0.01) * 1e9) for i in range(6)] + [(6 * DAY, 3.5 * TB, 6.5 * TB)]
        self.assertEqual(S.disk_breaks(pts), [])
        self.assertEqual(S.early_forecast(pts)["days"], S._early_rule([p[:2] for p in pts])["days"])
        # a disk's total stands still: there one step is a disk removed, also with a missing total beside it
        old = [(i * DAY, (9000 - 20 * i) * 1e9, 20 * TB) for i in range(8)]
        for gap in ([], [(8 * DAY, 4.8 * TB, None)]):
            pts = old + gap + [(9 * DAY, 4.78 * TB, 16 * TB), (10 * DAY, 4.76 * TB, 16 * TB)]
            self.assertGreater(S.early_forecast(pts)["days"], 200)

    def test_words(self):
        self.assertIn("(early estimate, from 3 nights)", S.pace_words({"pace": "after", "nights": 3}))
        self.assertNotIn("early", S.pace_words({"pace": "recent", "nights": 26}))
        self.assertEqual(S.pace_words({"pace": "recent"}), "at this rate")
        self.assertEqual(S.pace_words({}), "at this rate")                          # a row from an older version
        self.assertIn("before", S.pace_words({"pace": "before"}))
        self.assertIn("a disk was added, or a lot was cleaned up", S.pace_long({"pace": "before", "jump": 20 * DAY}))
        self.assertEqual(S.pace_long({"pace": "recent", "jump": None}), "")


class SameKind(type):
    def __instancecheck__(cls, x):
        return isinstance(x, cls.__mro__[1])


def service_datetime(clock):
    """the datetime module as the service sees it, with "now" and "today" read from the test's own clock: a call without
    now= would read the machine's, so the test would fail once its fixed dates are too old for a window"""
    class Moment(datetime.datetime, metaclass=SameKind):
        @classmethod
        def now(cls, tz=None):
            return clock().astimezone(tz) if tz else clock()

        today = now

    class Day(datetime.date, metaclass=SameKind):
        @classmethod
        def today(cls):
            return clock().date()
    return types.SimpleNamespace(**dict(vars(datetime), datetime=Moment, date=Day))


class OneForecastEverywhere(R.Base):
    """OPS-1: the pages, the alert, /api/summary; OPS-12: the backlog's pace"""

    def setUp(self):
        super().setUp()
        fixed = mock.patch.object(S, "datetime", service_datetime(lambda: self.clock()))
        fixed.start()
        self.addCleanup(fixed.stop)

    def write(self, free, cut=None, lib="radarr", total=None):
        now = self.clock()
        n = len(free)
        os.makedirs(os.path.join(self.cfg["state_dir"], "history"), exist_ok=True)
        for i, f in enumerate(free):
            at = now - datetime.timedelta(days=n - 1 - i, minutes=1)
            with open(os.path.join(self.cfg["state_dir"], "history", f"{at:%Y-%m}.jsonl"), "a") as fh:
                fh.write(json.dumps(dict(hist_line(lib, S.iso(at), 50, 50, 0, cut[i] if cut else 5, f),
                                         total_bytes=total[i] if isinstance(total, list) else total)) + "\n")

    def test_the_alert_after_a_jump(self):
        self.write([2.4 * TB - 0.1 * TB * i for i in range(22)] + [1.2 * TB])     # 0.3 TB left, then 0.9 TB more
        with mock.patch.object(self.svc, "alert") as al:
            self.svc.disk_check()
        self.assertEqual(al.call_args[0][0], "disk running out")
        self.assertIn("about 12 days left", al.call_args[0][1])
        self.assertIn("the pace from before that", al.call_args[0][1])
        libs = {x["name"]: x for x in self.svc.summary()["libraries"]}
        self.assertEqual((libs["radarr"]["days_left"], libs["radarr"]["days_left_pace"]), (12.0, "before"))
        week = S.weekly_numbers(self.cfg["state_dir"], self.clock())["radarr"]
        self.assertEqual((week["days_left"], week["pace"]), (12.0, "before"))

    def test_the_alert_with_no_jump(self):
        self.write([3.0 * TB - 0.1 * TB * i for i in range(22)])
        with mock.patch.object(self.svc, "alert") as al:
            self.svc.disk_check()
        self.assertIn("about 9 days left", al.call_args[0][1])
        self.assertNotIn("jumped", al.call_args[0][1])

    def said(self):
        return (self.svc.problems.get("disk running out") or {}).get("msg", "")

    def fresh(self, free, cut=None, total=None):
        _testenv.new_history(self.cfg["state_dir"])
        self.write(free, cut, total=total)
        self.svc._nav_disk = None
        self.svc.disk_check()

    def test_alert_and_pages_say_the_early_estimate(self):
        """R3-1: three nights: the alert comes, and every page says the same days and that it is early"""
        self.fresh([1.0 * TB, 0.82 * TB, 0.64 * TB])
        early = "at this rate (early estimate, from 3 nights)"
        self.assertIn(f"radarr: about 4 days left {early}", self.said())
        libs, shared = self.svc.trends()
        self.assertEqual((libs["radarr"]["days_left"], libs["radarr"]["early"]["days"]), (None, 3.6))
        for h in (S.render_trends(libs, shared), S.status_tiles(self.svc.status()), S.render_weekly(self.svc.weekly_data())):
            self.assertRegex(h, "about 4 days( left|,) " + re.escape(early))
            self.assertNotIn("no forecast yet", h)
        x = self.svc.summary()["libraries"][0]
        self.assertEqual((x["days_left"], x["days_left_early"]), (None, 3.6))
        self.assertIn('optimizearr_disk_days_left_early{library="radarr"} 3.6', self.svc.metrics())
        lead, lines = S.problem_lines("disk running out", None, self.said().replace("radarr: about", "tv: about 9 days left "
                                      "at this rate; radarr: about", 1))
        self.assertEqual([n for n, _w in lines], ["tv", "radarr"])

    def test_an_open_alert_outlives_missing_readings(self):
        """R3-1: too few readings, or none, never say the disk is fine; enough of them, or the library gone, do"""
        self.fresh([1.0 * TB, 0.82 * TB, 0.64 * TB])
        for free in ([0.5 * TB], [0.5 * TB, 0.45 * TB], []):
            self.fresh(free)
            self.assertTrue(self.said(), free)
        del self.svc.problems["disk running out"]["libs"]            # opened by 1.1.7: its text names the library
        self.fresh([0.5 * TB])
        self.assertTrue(self.said())
        self.fresh([5 * TB] * 3)
        self.assertFalse(self.said())
        self.fresh([1.0 * TB, 0.82 * TB, 0.64 * TB])
        self.assertTrue(self.said())
        with mock.patch.object(self.svc, "history_libs", return_value={"sonarr"}):
            self.svc.disk_check()
        self.assertFalse(self.said())

    def test_a_disk_nearly_full_needs_no_trend(self):
        """R3-1: from its free space alone, on the first night; it ends only well above the line"""
        self.fresh([45e9], total=TB)
        self.assertIn("radarr: 45\xa0GB free, nearly full. Free some space", self.said())
        self.assertIn("nearly full", S.status_tiles(self.svc.status()))
        trends = S.render_trends(*self.svc.trends())
        self.assertIn("nearly full", trends)
        self.assertIn("45\xa0GB<br>", trends)                         # not "0.0 TB"
        two = self.said().replace("radarr: ", "tv: about 2 days left at this rate; radarr: ", 1)
        self.assertEqual([n for n, _w in S.problem_lines("disk running out", None, two)[1]], ["tv", "radarr"])
        self.assertEqual(S.DISK_NAMES_RX.findall(two), ["tv", "radarr"])
        self.fresh([60e9] * 4, total=TB)
        self.assertIn("nearly full", self.said())
        self.fresh([90e9] * 4, total=TB)
        self.assertFalse(self.said())
        self.assertFalse(S.disk_low(45e9, 500e9))                    # a small disk: 5% of it is the line
        self.assertTrue(S.disk_low(20e9, 500e9))
        self.assertFalse(S.disk_low(None, TB))

    def test_a_missing_total_makes_nothing_nearly_full(self):
        """RCB-3: the last known total counts; with none at all only a disk that surely is nearly full"""
        self.fresh([45e9] * 5, total=[200e9] * 4 + [None])           # 22% free
        self.assertFalse(self.said())
        self.fresh([45e9] * 5)
        self.assertFalse(self.said())
        self.fresh([45e9] * 5, total=[TB] * 4 + [None])
        self.assertIn("nearly full", self.said())
        self.fresh([90e9] * 5, total=TB)
        self.assertFalse(self.said())
        self.fresh([5.49e9])                                         # a real Sonarr that lists only "/": no total
        self.assertIn("nearly full", self.said())
        self.fresh([5.49e9, 16e9])
        self.assertFalse(self.said())
        self.fresh([2 * TB, 45e9])                                   # it had 2 TB free, so it is no small disk
        self.assertIn("nearly full", self.said())

    def test_nearly_full_waits_for_a_reading_and_ends_at_the_first_with_room(self):
        """RCB-4, RCB-5"""
        self.fresh([45e9] * 5, total=TB)
        self.fresh([45e9] * 5 + [None], total=TB)                    # the root folder reports no free space
        self.assertTrue(self.said())
        self.fresh([45e9] * 5 + [None, 3 * TB], total=4 * TB)
        self.assertFalse(self.said())
        self.fresh([45e9], total=TB)
        self.assertTrue(self.said())
        self.fresh([45e9, 0.5 * TB], total=TB)                       # a new setup: two readings, no forecast yet
        self.assertFalse(self.said())

    def test_a_library_the_open_alert_did_not_name_is_pushed(self):
        """RCB-2: one always nearly full never silences another; one already named isn't pushed again, but for the reminders"""
        now, told, night = self.clock(), [], 0
        with mock.patch.object(self.svc, "history_libs", return_value={"radarr", "sonarr"}), \
                mock.patch.object(self.svc, "_send", side_effect=lambda _t, m, lv, *_a: told.append((night, lv, m))), \
                mock.patch.object(self, "clock", side_effect=lambda: now + datetime.timedelta(days=night)), \
                mock.patch.object(self.svc, "clock", side_effect=lambda: now + datetime.timedelta(days=night)):
            for night in range(26):
                self.write([45e9], total=TB)
                self.write([(2000 - 60 * night) * 1e9], lib="sonarr", total=9 * TB)
                self.svc.disk_check()
        self.assertEqual([n for n, _l, _m in told], [0, 1, 3, 20])
        self.assertIn("sonarr: about 13 days left", told[-1][2])
        self.assertEqual({lv for _n, lv, _m in told}, {"high"})

    def nights(self, n, rows, each=None):
        """n nights: rows(night) -> [(library, free, total)], then the check. -> the pushes [(night, key, level, text)],
        the "fixed" ones too; a muted one never gets here"""
        start, got, self.night = self.clock(), [], 0
        self.svc.notifier = lambda title, msg, level=None, key=None: got.append((self.night, key, level, msg))
        at = lambda: start + datetime.timedelta(days=self.night)                                   # noqa: E731
        with mock.patch.object(self.svc, "history_libs", return_value={"radarr", "sonarr"}), \
                mock.patch.object(self, "clock", side_effect=at), mock.patch.object(self.svc, "clock", side_effect=at):
            for self.night in range(n):
                for lib, free, total in rows(self.night):
                    self.write([free], lib=lib, total=total)
                if each:
                    each(self.night)
                self.svc.disk_check()
        return got

    def mute(self, key):
        self.svc._save_mutes({key: {"until": None, "at": "2026-01-01T00:00:00"}})

    def test_one_that_goes_and_comes_back_is_no_news_for_a_week(self):
        """1.1.9 (RCC-2): and no library's first push is later"""
        back = {2, 3, 5, 6, 12, 13}                                  # the nights sonarr has little room; radarr always
        real = S.trends

        def odd(*a, **kw):
            libs, shared = real(*a, **kw)
            libs["sonarr"].update(early=None, judged=True, low=False, days_left=10.0 if self.night in back else 90.0, pace="recent")
            return libs, shared
        with mock.patch.object(S, "trends", odd):
            got = self.nights(16, lambda _n: [("radarr", 45e9, TB), ("sonarr", 5 * TB, 9 * TB)])
        self.assertEqual([n for n, *_ in got], [0, 1, 2, 3, 12])      # 1 and 3: the reminders. Not on night 5
        self.assertIn("sonarr: about 10 days left", got[2][3])

    def swings(self, days):
        """radarr nearly full throughout; days(night) -> sonarr's days left, "near" or None (fine) -> its nights of news"""
        real = S.trends

        def odd(*a, **kw):
            libs, shared = real(*a, **kw)
            d = days(self.night)
            libs["sonarr"].update(early=None, judged=True, low=d == "near", pace="recent", days_left=d if isinstance(
                d, (int, float)) else 90.0)
            return libs, shared
        with mock.patch.object(S, "trends", odd):
            got = self.nights(24, lambda _n: [("radarr", 45e9, TB), ("sonarr", 5 * TB, 9 * TB)])
        return [n for n, *_ in got if n not in (0, 1, 3)]            # not the first push and its reminders

    def test_one_that_comes_back_worse_is_news(self):
        """R1-1: the 7 days hold back only the same news, and only for 7 days"""
        for name, days, want in (
                ("fewer days", lambda n: 5.0 if n in (4, 5) else 1.0 if n >= 7 else None, [4, 7]),
                ("days after nearly full", lambda n: "near" if n in (6, 7) else 2.0 if n >= 9 else None, [6, 9]),
                ("two weeks after nearly full", lambda n: "near" if n in (6, 7) else 13.0 if n >= 9 else None, [6, 9]),
                ("under a week", lambda n: 7.4 if n == 6 else 6.6 if n >= 8 else None, [6, 8]),
                ("under a week again", lambda n: 5.0 if n in (6, 8, 9) else None, [6, 8]),
                ("a night's noise", lambda n: 10.0 if n == 6 else 9.2 if n in (8, 10) else None, [6]),
                ("milder", lambda n: 9.0 if n == 6 else 11.0 if n == 8 else None, [6]),
                ("nearly full after two weeks left", lambda n: 12.0 if n == 6 else "near" if n >= 9 else None, [6, 9]),
                ("the same, still there after the week", lambda n: 10.0 if n == 6 or n >= 8 else None, [6, 13]),
                ("the same, then worse", lambda n: 12.0 if n == 6 or n in (8, 9) else 8.0 if n >= 10 else None, [6, 10])):
            with self.subTest(name):
                _testenv.new_history(self.cfg["state_dir"])
                self.svc.problems.clear()
                self.assertEqual(self.swings(days), want)

    def test_a_library_without_a_total_takes_its_disks(self):
        """1.1.9 (RCC-3): a disk removed under two libraries, one of which never lists it"""
        gone = lambda n: 9 * TB - 0.02 * TB * n - (4.4 * TB if n >= 12 else 0)                     # noqa: E731
        for near, says in ((1e9, False), (0.4 * TB, True)):          # the same disk, and one that only looks a bit like it
            _testenv.new_history(self.cfg["state_dir"])
            self.svc.problems.clear()
            self.nights(16, lambda n: [("radarr", gone(n), 20 * TB if n < 12 else 16 * TB), ("sonarr", gone(n) - near, None)])
            libs = S.trends(self.cfg["state_dir"], now=self.clock() + datetime.timedelta(days=15))[0]
            self.assertEqual(libs["sonarr"]["total_now"], None if says else 16 * TB)
            same = [S.forecast_shown(libs[n])["days_left"] for n in ("radarr", "sonarr")]
            self.assertEqual(abs(same[0] - same[1]) > 5, says, same)

    def test_a_total_is_borrowed_only_from_the_same_disk(self):
        a = [(i * DAY, 5 * TB - i * 1e10, 10 * TB if i else None) for i in range(5)]
        b = [(t + 600, y - 1e9, None) for t, y, _x in a]
        self.assertEqual([p[2] for p in T.borrow_totals({"a": a, "b": b})["b"]], [None] + [10 * TB] * 4)
        for name, other in (("one night apart", b[:3] + [(b[3][0], 1 * TB, None)] + b[4:]), ("two nights", b[-2:]),
                            ("not its last night", b + [(5 * DAY, 4.9 * TB, None)]),
                            ("read at another time", [(t + 8 * 3600, y, None) for t, y, _x in b])):
            self.assertTrue(all(p[2] is None for p in T.borrow_totals({"a": a, "b": other})["b"]), name)
        # two disks can have as much free, and keep it: only changes together tell one disk (or the very same number)
        still = {"a": [(i * DAY, 505e9, TB) for i in range(5)], "b": [(i * DAY, 503e9, None) for i in range(5)]}
        self.assertTrue(all(p[2] is None for p in T.borrow_totals(still)["b"]))
        still["b"] = [(t, 505e9, None) for t, _y, _x in still["b"]]
        self.assertEqual({p[2] for p in T.borrow_totals(still)["b"]}, {TB})
        apart = {"a": [(i * DAY, 505e9 - 1e9 * i, TB) for i in range(5)], "b": [(i * DAY, 503e9 + 5e8 * (i % 2), None) for i in range(5)]}
        self.assertTrue(all(p[2] is None for p in T.borrow_totals(apart)["b"]))
        small = {"a": [(i * DAY, 4e9 - 1e8 * i, 100e9) for i in range(5)], "b": [(i * DAY, 8e9 - 1e8 * i, None) for i in range(5)]}
        self.assertTrue(all(p[2] is None for p in T.borrow_totals(small)["b"]))
        own = [(t, y, 7 * TB) for t, y, _x in b]
        self.assertEqual(T.borrow_totals({"a": a, "b": own})["b"], own)      # its own total is never replaced

    def test_a_borrowed_total_never_hides_nearly_full(self):
        """R1-6: 8 GB free beside a small full disk; and even on the same disk its own line stays"""
        for other in (lambda n: 4e9, lambda n: 8e9 - 1e8 * n):
            _testenv.new_history(self.cfg["state_dir"])
            self.nights(5, lambda n: [("radarr", other(n), 100e9), ("sonarr", 8e9 - 1e8 * n, None)])       # noqa: B023
            libs = S.trends(self.cfg["state_dir"], now=self.clock() + datetime.timedelta(days=4))[0]
            self.assertTrue(libs["sonarr"]["low"])
        self.assertEqual((libs["sonarr"]["total_now"], libs["radarr"]["low"]), (100e9, False))
        self.assertFalse(S.disk_room(12e9, 100e9, lent=True))
        self.assertTrue(S.disk_room(12e9, 100e9))

    def test_pages_say_nearly_full_with_the_weeks_left(self):
        """1.1.9 (RCC-4): as the alert does, and as long as it does"""
        def pages():
            libs, shared = self.svc.trends()
            week = S.render_weekly(self.svc.weekly_data())
            foot = [r["t"] for r in S.nav_foot_rows({"disk": self.svc.disk_left_cached()})][-1]
            self.assertEqual("nearly full" in foot, "nearly full" in week, foot)
            return S.render_trends(libs, shared), S.status_tiles(self.svc.status()), week
        self.fresh([(45 + 0.9 * (9 - i)) * 1e9 for i in range(10)], total=TB)        # 45 GB, 7 weeks at this rate
        self.assertIn("nearly full. Free some space", self.said())
        for h in pages():
            self.assertRegex(h, r"nearly full( now)?, about 7 weeks")
        self.fresh([(60 + 0.9 * (9 - i)) * 1e9 for i in range(10)], total=TB)        # over the line, under 1.5 times it
        self.assertIn("nearly full", self.said())
        for h in pages():
            self.assertRegex(h, r"nearly full( now)?, about \d+ weeks")
        self.fresh([(90 + 0.9 * (9 - i)) * 1e9 for i in range(10)], total=TB)
        self.assertFalse(self.said())
        for h in pages():
            self.assertNotIn("nearly full", h)
        self.fresh([(45 + 9 * (9 - i)) * 1e9 for i in range(10)], total=TB)          # days are the news under two weeks
        self.assertIn("about 5 days left", self.said())
        for h in pages():
            self.assertNotIn("nearly full", h)

    def filling(self, n):
        return [("radarr", 45e9, TB), ("sonarr", (2000 - 60 * n) * 1e9, 9 * TB)]

    def test_nearly_full_has_a_mute_of_its_own(self):
        self.mute(S.DISK_LOW_ALERT)
        got = self.nights(26, self.filling)
        self.assertEqual([(n, k) for n, k, *_ in got], [(20, S.DISK_ALERT)])         # the forecast, on its own night
        self.assertIn("sonarr: about 13 days left", got[0][3])
        self.assertNotIn("radarr", got[0][3])                         # what is muted isn't in it; Status still says it
        self.assertIn("radarr: 45\xa0GB free, nearly full", self.said())
        log = [r["result"] for r in self.svc.notify_log() if r["key"] == S.DISK_LOW_ALERT]
        self.assertEqual(log, ["muted"] * 3)                          # it opened, and two reminders

    def test_a_muted_nearly_full_disk_still_gets_its_forecast(self):
        self.mute(S.DISK_LOW_ALERT)
        got = self.nights(22, lambda n: [("radarr", 48e9 - (max(0, n - 10) * 4e9), TB)])
        self.assertEqual([k for _n, k, *_ in got][:1], [S.DISK_ALERT])
        self.assertIn("days left", got[0][3])

    def test_the_old_mute_covers_what_it_covered(self):
        self.mute(S.DISK_ALERT)
        self.assertEqual(self.nights(26, self.filling), [])
        self.assertTrue(self.svc.muted(S.DISK_LOW_ALERT))
        row = {"at": "2026-12-20T01:00:00", "target": "ntfy", "key": S.DISK_LOW_ALERT, "level": "high", "result": "HTTP 200"}
        self.assertIn("Mute…</button>", S.render_notify_log([row], {}))
        self.assertNotIn("Mute…</button>", S.render_notify_log([row], self.svc.mutes()))
        self.assertIn("Disk nearly full", S.mute_confirm(S.DISK_ALERT, "7"))
        self.assertIn("still sent", S.mute_confirm(S.DISK_LOW_ALERT, "7"))

    def test_nearly_full_alone_is_named_so_and_fixed_so(self):
        got = self.nights(5, lambda n: [("radarr", 45e9 if n < 4 else 0.5 * TB, TB)])
        self.assertEqual([(n, k, lv) for n, k, lv, _m in got], [(0, S.DISK_LOW_ALERT, "high"), (1, S.DISK_LOW_ALERT, "high"),
                                                               (3, S.DISK_LOW_ALERT, "high"), (4, S.DISK_LOW_ALERT, "resolved")])
        self.assertEqual(S.alert_title(S.DISK_LOW_ALERT), "Disk nearly full")
        self.svc.cfg["notify"] = {"levels": {S.DISK_ALERT: "digest"}}                # notify.levels covers both, as before
        self.assertEqual(self.svc.alert_level(S.DISK_LOW_ALERT), "digest")

    def test_the_digest_leaves_a_muted_nearly_full_out_and_keeps_a_forecast(self):
        self.mute(S.DISK_LOW_ALERT)
        self.nights(2, lambda n: [("radarr", 45e9, TB)])
        self.assertEqual(self.svc._digest_parts([], self.svc.problems)[1], {})
        self.svc.problems.clear()
        self.nights(26, self.filling)
        self.assertEqual(list(self.svc._digest_parts([], self.svc.problems)[1]), [S.DISK_ALERT])

    def test_an_alert_open_since_before_the_update_goes_on(self):
        """no second push for a disk it named, and its "fixed" as before"""
        self.svc.problems[S.DISK_ALERT] = {"since": S.iso(self.clock() - datetime.timedelta(days=9)), "reminders": 2, "sent_to": [],
                                           "msg": "radarr: 45\xa0GB free, nearly full. Free some space", "libs": ["radarr"],
                                           "full": ["radarr"]}
        got = self.nights(4, lambda n: [("radarr", 45e9 if n < 3 else 0.5 * TB, TB)])
        self.assertEqual([(n, k, lv) for n, k, lv, _m in got], [(3, S.DISK_ALERT, "resolved")])

    def test_a_big_disk_added_ends_the_alert(self):
        self.write([3.0 * TB - 0.1 * TB * i for i in range(22)] + [20 * TB])
        with mock.patch.object(self.svc, "alert") as al:
            self.svc.disk_check()
        al.assert_not_called()


class RunAllResults(R.Base):
    """OPS-3"""

    def test_found_something_is_not_failed_and_a_crash_is(self):
        self.svc.run_all(S.RUN_ALL_CHECKS)
        names = [r["job"] for r in self.svc.run_batch_view()["jobs"]]
        got = {"fleet": {"rc": 1, "summary": "FLEET: 0 danger(s), 2 warning(s)"}, "audit": {"rc": 1, "summary": "boom"},
               "verify": {"rc": 124, "summary": "timed out after 60 min"}}
        self.assertLessEqual(set(got), set(names))
        self.svc.queue.clear()
        for n in names:
            self.svc.jobs[n] = dict({"last": S.iso(self.clock()), "duration": 1}, **got.get(n, {"rc": 0, "summary": "ok"}))
        st = {r["job"]: r["state"] for r in self.svc.run_batch_view()["jobs"]}
        self.assertEqual((st["fleet"], st["audit"], st["verify"]), ("findings", "failed", "failed"))
        self.assertIn(">findings</span>", S.run_queue_html([], self.svc.run_batch_view()))

    def test_the_script_knows_every_state(self):
        with open(os.path.join(os.path.dirname(HERE), "ui", "js", "lib", "live-tasks.mjs"), encoding="utf-8") as f:
            js = f.read()
        for s in set(S.BATCH_STATE_OF.values()):
            self.assertIn(s, S.BATCH_PILLS)
            self.assertRegex(js, r"['\"]?%s['\"]?:" % re.escape(s))


class CountedOnce(unittest.TestCase):
    """OPS-6"""

    def test_what_another_number_holds(self):
        f = S.findings_counted
        audit = {"summary": "3 mis-scored files"}
        self.assertEqual(f("audit", audit, {a: {"todo": 3, "rows": 3} for a in S.findings_areas("audit")}), "fix")
        self.assertEqual(f("audit", audit, {a: {"todo": 0, "rows": 3} for a in S.findings_areas("audit")}), "settled")
        self.assertEqual(f("fleet", {"summary": "2 warnings"}, {}, apps=2), "apps")
        self.assertEqual(f("scorecard", {"summary": "1 flagged Prowlarr indexer(s)"}, {}, indexers=1), "indexers")

    def test_what_nothing_else_counts_still_counts(self):
        f = S.findings_counted
        self.assertIsNone(f("audit", {"summary": "3 mis-scored files"}, {}))        # To fix can't be read
        self.assertIsNone(f("fleet", {"summary": "2 warnings"}, {}))
        self.assertIsNone(f("scorecard", {"summary": "1 flagged Prowlarr indexer(s)"}, {}))
        self.assertIsNone(f("queue-clean", {"summary": "4 flagged"}, {a: {"todo": 3, "rows": 3} for a in S.FIX_AREAS}))
        j = {"rc": 1, "last": "2026-12-20T03:00:00", "summary": "FLEET: 0 danger(s), 2 warning(s)", "enabled": True}
        self.assertEqual(S.job_pill("fleet", j)[0], "findings")
        kind, html = S.job_pill("fleet", dict(j, counted="apps"))
        self.assertEqual(kind, "counted")
        self.assertIn(">done</a>", html)
        # never for a job that failed
        bad = {"rc": 1, "last": "2026-12-20T03:00:00", "summary": "boom", "enabled": True, "counted": "fix"}
        self.assertEqual(S.job_pill("fleet", bad)[0], "failed")


def journal(d, name, rows):
    os.makedirs(os.path.join(d, "journals"), exist_ok=True)
    with open(os.path.join(d, "journals", name), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def removal(h, at, client="false", phase="ok", **old):
    return {"at": at, "instance": "sonarr", "method": "DELETE", "phase": phase,
            "path": f"/queue/7?removeFromClient={client}&blocklist=false&skipRedownload=true&changeCategory=false",
            "old": dict({"title": "Quiet Pines", "release": "Quiet.Pines.S04E06.1080p.WEB-GRP", "category": "stalled",
                         "detail": "no seeders", "indexer": "SomeIndexer (Prowlarr)", "seriesId": 12, "downloadId": h},
                        **old)}


class OnlyInQbittorrent(unittest.TestCase):
    """OPS-4"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.m = types.SimpleNamespace(state_dir=self.d, c={})

    def at(self, days):
        return (datetime.datetime.now() - datetime.timedelta(days=days)).isoformat(timespec="seconds")

    def test_who_took_it_off(self):
        now = time.time()
        journal(self.d, "queue-clean-20261220-010101.jsonl", [
            removal("AA", self.at(1), keep_in_client="private flag unknown"), removal("BB", self.at(1), client="true"),
            removal("CC", self.at(9)), removal("EE", self.at(1), phase="attempt"), removal("EE", self.at(1), phase="error")])
        journal(self.d, "actions-20261220.jsonl", [
            {"at": self.at(1), "phase": "ok", "method": "DELETE", "downloadId": "ff", "what": "Remove from queue, keep the "
             "torrent: sonarr: x", "path": "/queue/3?removeFromClient=false&blocklist=false"}])
        got = T.torrents_we_left(self.m, {h: {"added_on": now - 3 * DAY} for h in ("aa", "bb", "cc", "dd", "ee", "ff")})
        self.assertEqual(sorted(got), ["AA", "BB", "FF"])      # CC: added again since; DD: not ours; EE: never went through
        self.assertEqual((got["AA"]["left"], got["AA"]["why"], got["AA"]["by"]), (True, "private flag unknown", "queue-clean"))
        self.assertFalse(got["BB"]["left"])
        self.assertEqual(got["FF"]["by"], "page")

    def test_the_page_says_only_what_is_known(self):
        row = {"name": "Quiet.Pines.S04E06.1080p.WEB-GRP", "category": "tv", "state": "stalledDL", "progress": 0.2}
        rep = {"at": self.at(0), "rows": [], "normal": [], "delayed": [], "grab_loops": []}
        ours = dict(row, took_off={"at": self.at(0), "by": "queue-clean", "left": True, "why": "private flag unknown"})
        both = text(S.render_queue(dict(rep, qb_only=[ours, dict(row, name="Other.Film-GRP", took_off=None)]), None, "cmd"))
        self.assertIn("Queue cleaning took it off the queue", both)
        self.assertIn("left it in qBittorrent: private flag unknown", both)
        self.assertIn("something else did, or Radarr/Sonarr lost track", both)
        self.assertEqual(both.count("took it off the queue"), 1)
        # a report from before 1.1.3 blames nobody
        old = text(S.render_queue(dict(rep, qb_only=[row]), None, "cmd"))
        self.assertIn("so the next one says", old)
        self.assertNotIn("lost track", old)
        gone = S.qb_left_words(dict(row, took_off={"at": self.at(0), "by": "queue-clean", "left": False}))
        self.assertIn("asked for the torrent to go too, but qBittorrent still has it", gone)


class RemovalsInActivity(unittest.TestCase):
    """OPS-5"""

    def test_a_removal_names_its_title_reason_and_indexer(self):
        d = tempfile.mkdtemp()
        journal(d, "queue-clean-20261220-010101.jsonl", [
            removal("AA", "2026-12-20T01:01:01", client="true", category="malware", detail="blocked file(s): x.exe"),
            {"at": "2026-12-20T01:01:02", "instance": "sonarr", "method": "DELETE", "phase": "ok", "path": "/queue/8"},
            removal("BB", "2026-12-20T01:01:03", title=None)])
        rows = {r["at"][-2:]: r for r in S.journal_rows(d)[0]}
        r = rows["01"]
        self.assertEqual((r["title"], r["item"], r["alarm"]), ("Quiet Pines S04E06", 12, True))
        self.assertEqual(r["change"], "Queue cleaning's removal: malware (blocked file(s): x.exe), from SomeIndexer")
        for path, words in (("blocklist=true&skipRedownload=false", "; blocklisted and searched again"),
                            ("blocklist=true&skipRedownload=true", "; blocklisted"), ("blocklist=false&skipRedownload=false", "")):
            x = S.queue_removal_row("queue-clean-1.jsonl", {"method": "DELETE", "path": "/queue/1?removeFromClient=true&" + path,
                                                            "old": {"title": "M", "category": "slow", "movieId": 1}})
            self.assertEqual(x["change"], f"Queue cleaning's removal: {S.QC_WHY_WORDS['slow']}{words}")
        self.assertIn("02", rows)                                                     # an old row still renders
        self.assertFalse(rows["02"].get("alarm") or rows["03"].get("alarm"))

    def test_only_malware_and_fakes_open_the_run(self):
        base = {"at": "2026-12-20T01:01:01", "journal": "queue-clean-20261220-010101.jsonl", "result": "ok", "kind": "change",
                "lib": "sonarr", "title": "Quiet Pines S04E06", "doing": "x", "change": "y", "method": "DELETE", "path": "/queue/7"}
        now = datetime.datetime(2026, 12, 20, 9)
        self.assertIn("<details class=hrun open>", S.history_unit_html(("run", [dict(base, alarm=True), base]), now, {}))
        self.assertIn("<details class=hrun>", S.history_unit_html(("run", [base, base]), now, {}))


class SearchCounts(R.Base):
    """OPS-7, OPS-13"""

    def test_held_titles_are_not_waiting(self):
        held = "held: its files score 5200, at or above its profile's until score (5,200): Radarr/Sonarr won't upgrade it"
        rows = [(1, ""), (2, ""), (3, ""), (4, held), (5, "held: its file was picked by hand (Interactive Search)"),
                (6, "grabbed in the last 3 days"), (7, "searched in the last 30 days")]
        with open(os.path.join(self.cfg["state_dir"], "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\n")
            for i, skip in rows:
                fh.write(f'radarr,radarr,{i},Film,,1,x264,1,r,"{skip}"\n')
        with open(os.path.join(self.cfg["state_dir"], "sweep-state.json"), "w") as fh:
            json.dump({"radarr:1:": time.time()}, fh)
        p = self.svc.sweep_progress()
        self.assertEqual(p, {"targets": 7, "done": 2, "remaining": 2, "met": 1, "held": 1, "resting": 1})
        h = text(S.sweep_progress_html(p, {"searches": 48}))
        self.assertIn("2 of 4 titles searched this round · 2 remaining", h)
        self.assertIn("Not searched now: 3 more. 1 already score what their profile asks for, 1 held by its guards (see "
                      "why), 1 skipped for now.", h)
        self.assertNotIn("Not searched", S.sweep_progress_html({"targets": 5, "done": 5, "remaining": 0}))

    def test_a_held_seasons_missing_episodes_count_on_their_own(self):
        with open(os.path.join(self.cfg["state_dir"], "sweep-targets.csv"), "w") as fh:
            fh.write("instance,app,id,title,season,gbh,lane,gain,reason,skip\n"
                     "sonarr,sonarr,1,Show,1,1,cutoff,1,r,held: its file was picked by hand\n"
                     "sonarr,sonarr,1,Show,1,0,missing,0,r,\nsonarr,sonarr,1,Show,2,0,missing,0,r,\n")
        with open(os.path.join(self.cfg["state_dir"], "sweep-state.json"), "w") as fh:
            json.dump({"sonarr:1:1:missing": time.time()}, fh)
        p = self.svc.sweep_progress()
        self.assertEqual((p["done"], p["remaining"], p["held"]), (1, 1, 1))
        self.assertEqual(S.sweep_activity(self.cfg["state_dir"])["libraries"]["sonarr"]["remaining"], 1)

    def test_a_pause_names_its_reason(self):
        w = S.sweep_hold_words
        self.assertEqual(w({"guard": "radarr", "wait": "radarr: 4 of 7 indexers unavailable after failures (A (Prowlarr), "
                                                       "B (Prowlarr))"}), "radarr: 4 of 7 indexers unavailable after failures")
        self.assertEqual(w({"guard": "radarr", "wait": "radarr: 4 of 7 indexers unavailable after failures (A (Prowlarr), B (Pr"}),
                         "radarr: 4 of 7 indexers unavailable after failures")           # cut at 200 letters
        self.assertEqual(w({"guard": "mover is running", "wait": "mover is running"}), "mover is running")
        self.assertEqual(w({"guard": "radarr"}), "a check on radarr")
        h = text(S.render_sweep_activity({"days": 30, "libraries": {}, "held": {
            "2026-12-18": ["radarr: 4 of 7 indexers unavailable after failures", "mover is running"],
            "2026-12-19": ["radarr: 5 of 7 indexers unavailable after failures"]}}))
        self.assertIn("Paused: radarr: 4–5 of 7 indexers unavailable after failures, on 2 days", h)
        self.assertIn("Paused by the mover is running check on 1 day", h)


class StrikesThatStartAgain(unittest.TestCase):
    """OPS-8"""

    def row(self, ns, **kw):
        return dict({"title": "Quiet Pines", "instance": "sonarr", "category": "stalled", "strikes": ns[-1], "strikes_need": 3,
                     "strike_log": [[1000.0 * i, "stalled", n] for i, n in enumerate(ns)], "waiting": True}, **kw)

    def test_said_only_when_it_keeps_happening(self):
        self.assertEqual(S.strike_restarts(self.row([1, 1, 2, 1, 1])), 3)
        w = S.strike_restart_words(self.row([1, 1, 2, 1, 1]))
        self.assertIn("started again 3 times in the last 5 checks", w)
        self.assertEqual(S.strike_restart_words(self.row([1, 2, 1])), "")
        self.assertEqual(S.strike_restart_words(self.row([1, 1, 1, 1, 2, 3])), "")            # it has its strikes
        # a change of reason starts the count too, and is not progress
        r = self.row([1, 1, 1, 1])
        r["strike_log"] = [[1.0, "stalled", 1], [2.0, "slow", 1], [3.0, "stalled", 1], [4.0, "slow", 1]]
        self.assertEqual(S.strike_restarts(r), 0)
        self.assertEqual(S.strike_restarts({"strike_log": "x"}), 0)
        self.assertEqual(S.strike_restarts({}), 0)

    def test_both_pages_and_the_setting(self):
        rep = {"at": S.iso(datetime.datetime.now()), "rows": [self.row([1, 1, 1, 1], release="Quiet.Pines-GRP", queue_id=1,
                                                                       downloadId="A", protocol="torrent")]}
        for h in (S.render_queue_strikes(rep, None), S.render_queue(rep, None, "cmd")):
            self.assertIn("Its strikes started again 3 times in the last 4 checks", text(h))
        self.assertIn("min_progress_reset_pct", S.INTEGRATION_FIELD_GROUPS["queue_clean"][0][1])


class StatusSteps(R.Base):
    """OPS-9, OPS-10"""

    def test_a_ready_plan_says_what_apply_changes(self):
        edits = [{"kind": "x"}]
        self.svc.plan_result = {"at": S.iso(self.clock()), "rc": 0, "file": "p", "edits": edits}
        det = {"libraries": [{"instance": "a", "changes": 30}, {"instance": "b", "changes": 5}, {"instance": "c", "changes": 0}]}
        with mock.patch.object(self.svc, "pending_edits", return_value=edits), \
                mock.patch.object(self.svc, "plan_tool_moved", return_value=False), \
                mock.patch.object(self.svc, "plan_details", return_value=det):
            self.assertEqual(self.svc.plan_ready(), {"changes": 35, "libraries": 2})
            self.svc.plan_result["config_moved"] = True
            self.assertIsNone(self.svc.plan_ready())
            self.svc.plan_result = dict(self.svc.plan_result, config_moved=False, edits=[])
            self.assertIsNone(self.svc.plan_ready())                      # staged after the plan was made
        with mock.patch.object(S, "status_lists", return_value=([], [], [], {"decide": 0}, 1)):
            st = {"jobs": {}, "plan_ready": {"changes": 35, "libraries": 2}}
            h = S.needs_you_html(st)
            self.assertIn("The plan is ready: 1 staged change, 35 changes in 2 libraries.", text(h))
            self.assertIn("Read the plan →", h)
            h = S.needs_you_html(dict(st, plan_ready=None))
            self.assertIn("Plan and apply the 1 staged change", text(h))

    def test_one_check_is_a_line_and_three_are_the_card(self):
        au = {"version": "1.1.3", "plan": False, "old": 1, "new": [], "old_jobs": [("drift", "settings")], "due": [],
              "writers": ["queue-clean"]}
        jobs = {"drift": {"next": "2026-12-22T19:46:00", "run_now": True}}
        h = S.after_update_html(au, jobs=jobs, now="2026-12-22T17:40:00")
        self.assertIn("is out of date", h)
        self.assertIn("It runs today 19:46.", h)
        self.assertIn(">Run it now</button>", h)
        self.assertNotIn("<section", h)
        self.assertNotIn("change things", h)
        three = dict(au, old=3, old_jobs=[(n, "settings") for n in ("drift", "audit", "fleet")])
        self.assertIn("<section class='warn afterup'", S.after_update_html(three, jobs=jobs))
        self.assertIn("Run plan and Apply", S.after_update_html(dict(au, plan=True), jobs=jobs))   # never dropped


class RegretWords(unittest.TestCase):
    """OPS-11"""

    def rep(self, rows):
        return {"at": "2026-12-20T05:00:00", "removals": len(rows), "instances": {"radarr": {"rows": rows}}}

    def test_no_all_clear_without_anything_to_compare(self):
        h = text(S.render_removal_regret(self.rep([{"title": "A", "score": 100}] * 33)))
        self.assertIn("33 downloads removed. None can be compared yet", h)
        self.assertNotIn("scored higher than it", h)

    def test_the_all_clear_counts_only_the_compared(self):
        rows = [{"title": "A", "score": 100, "final": "A-GRP", "final_score": 200}, {"title": "B", "score": 100}]
        h = text(S.render_removal_regret(self.rep(rows)))
        self.assertIn("None of the 1 removal with a later copy scored higher", h)
        self.assertIn("1 more can't be compared yet", h)
        bad = dict(rows[0], regret=True, final_score=50)
        self.assertIn("1 removal of 2 scored higher", text(S.render_removal_regret(self.rep([bad, rows[1]]))))


if __name__ == "__main__":
    unittest.main()
