"""Stored times after the container's time zone changes (TZ empty, so UTC, then America/New_York): a time written
before the change reads in the zone it was written in, so a past run never shows as "in 46 min" and the "from before
the last Apply" comparison still holds. Offline. Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, shutil, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

UTC = datetime.timezone.utc
NY = "America/New_York"


def have_zone(name):
    try:
        import zoneinfo
        zoneinfo.ZoneInfo(name)
        return True
    except Exception:                                  # noqa: BLE001
        return False


class ZoneChange(unittest.TestCase):
    def setUp(self):
        # the image and CI have tzset and the zone files: a missing one fails here, never a quiet skip
        self.assertTrue(hasattr(time, "tzset") and have_zone(NY), "needs time.tzset and the America/New_York zone")
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.change = datetime.datetime.now(UTC).replace(microsecond=0) - datetime.timedelta(hours=2)
        self.set_tz("UTC")
        T.zone_history_init(self.d, record=True, at=self.change - datetime.timedelta(days=30))
        self.set_tz(NY)
        T.zone_history_init(self.d, record=True, at=self.change)

    def set_tz(self, tz):
        os.environ["TZ"] = tz
        time.tzset()

    def utc_naive(self, u):
        """how a 1.0.6 container with TZ empty wrote the moment u"""
        return u.replace(tzinfo=None).isoformat(timespec="seconds")

    def local_naive(self, u):
        return u.astimezone().replace(tzinfo=None)

    def test_list_records_each_zone_once(self):
        T.zone_history_init(self.d, record=True)
        with open(os.path.join(self.d, T.ZONE_HISTORY)) as fh:
            zones = json.load(fh)["zones"]
        self.assertEqual([z["tz"] for z in zones], ["UTC", NY])

    def test_run_before_the_change_reads_in_its_own_zone(self):
        ran = self.change - datetime.timedelta(minutes=50)     # 22:04 UTC, written as 22:04 with no zone
        got = S.local_dt(self.utc_naive(ran))
        self.assertEqual(got, self.local_naive(ran))
        self.assertEqual(S.parse_iso(self.utc_naive(ran)), self.local_naive(ran))
        now = datetime.datetime.now()
        self.assertTrue(S.rel_time(self.utc_naive(ran), now).endswith(" ago"))
        cell = S.when_cell(self.utc_naive(ran), now)
        self.assertNotIn("in ", cell)
        self.assertIn("ago", cell)

    def test_times_written_after_the_change_are_unchanged(self):
        ran = self.change + datetime.timedelta(minutes=30)
        s = self.local_naive(ran).isoformat(timespec="seconds")
        self.assertEqual(S.local_dt(s), self.local_naive(ran))
        nxt = self.local_naive(datetime.datetime.now(UTC) + datetime.timedelta(hours=10)).replace(microsecond=0)
        self.assertEqual(S.local_dt(nxt.isoformat()), nxt)              # a next run stays where it is
        self.assertTrue(S.rel_time(nxt.isoformat(), datetime.datetime.now(), future=True).startswith("in "))

    def test_times_with_a_zone_and_dates_are_untouched(self):
        self.assertEqual(S.local_dt("2026-12-06"), datetime.datetime(2026, 12, 6))
        z = datetime.datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
        self.assertEqual(S.local_dt("2026-12-06T12:00:00Z"), z.astimezone().replace(tzinfo=None))

    def test_before_the_last_apply_still_holds(self):
        """the Apply's check ran after the change, the report before it: the report is older (it was "newer" by
        reading its UTC time as New York time)"""
        report = self.utc_naive(self.change - datetime.timedelta(hours=1))
        verify = self.local_naive(self.change + datetime.timedelta(minutes=20)).isoformat(timespec="seconds")
        self.assertLess(S.parse_iso(report), S.parse_iso(verify))

    def test_one_zone_changes_nothing(self):
        d2 = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d2, True)
        T.zone_history_init(d2, record=True)
        s = "2026-12-06T12:00:00"
        self.assertEqual(S.local_dt(s), datetime.datetime(2026, 12, 6, 12, 0))


class ZoneListShapes(unittest.TestCase):
    def test_a_list_of_another_shape_reads_as_none(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for bad in (5, "x", [], {"zones": 5}, {"zones": "ab"}, {"zones": [1, {"since": 3}, {"since": "nope"}]},
                    {"zones": [{"since": "2026-01-01T00:00:00+00:00", "tz": 7, "names": 3, "offset": 10 ** 9},
                               {"since": "2026-06-01T00:00:00+00:00", "tz": None, "names": "x", "offset": True}]}):
            with open(os.path.join(d, T.ZONE_HISTORY), "w") as fh:
                json.dump(bad, fh)
            T.zone_history_init(d)
            self.assertIsInstance(S.local_dt("2026-12-06T12:00:00"), datetime.datetime)
            T.zone_history_init(d, record=True)          # a broken list is replaced, never a crash


class PastTimes(unittest.TestCase):
    """a run or a check is never "in …", whatever the stored time says"""
    now = datetime.datetime(2026, 12, 6, 12, 0)

    def test_checked_and_last_run(self):
        ahead = "2026-12-06T16:00:00"
        self.assertEqual(S.rel_time(ahead, self.now), "today 16:00")
        self.assertNotIn("in ", S.when_text(ahead, self.now))
        self.assertNotIn("in 4", S.when_cell(ahead, self.now))
        self.assertNotIn("in 4", S.when_rel_html(ahead, self.now))

    def test_an_age_ahead_of_now_is_just_now(self):
        self.assertEqual(S.hours_ago_words(-4.5), "just now")
        self.assertEqual(S.hours_ago_words(3), "3 h ago")

    def test_next_runs_still_say_in(self):
        ahead = "2026-12-06T16:00:00"
        self.assertIn("in 4 h", S.when_cell(ahead, self.now, future=True))
        self.assertIn("in 4 h", S.when_text(ahead, self.now, future=True))



class EmptyNetDate(unittest.TestCase):
    """1.3.0 (C9-2): an app's empty .NET date is no date; west of UTC it raised, and the whole page with it"""

    def test_it_is_no_date_in_any_zone(self):
        was = os.environ.get("TZ")

        def back():
            os.environ.pop("TZ", None) if was is None else os.environ.__setitem__("TZ", was)
            time.tzset()
        self.addCleanup(back)
        for tz in ("America/New_York", "UTC", "Europe/Berlin"):
            os.environ["TZ"] = tz
            time.tzset()
            for s in ("0001-01-01T00:00:00Z", "0001-01-01T00:00:00", "0001-01-01", "9999-12-31T23:59:59-11:00"):
                got = S.local_dt(s)
                self.assertTrue(got is None or s[0] == "9", (tz, s, got))
            self.assertIsNone(S.arrtool._iso_ts("0001-01-01T00:00:00Z"))
            self.assertIsNone(S.arrtool._iso_ts("0001-01-01T00:00:00+05:00"))


if __name__ == "__main__":
    unittest.main()
