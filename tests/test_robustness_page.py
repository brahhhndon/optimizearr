"""robustness and page checks"""
import datetime, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_trends_alerts import hist_line  # noqa: E402


def write_days(d, now, days, files_of=lambda back: 1000):
    h = os.path.join(d, "history")
    os.makedirs(h, exist_ok=True)
    for back in days:
        at = now - datetime.timedelta(days=back)
        line = hist_line("radarr", at.isoformat(timespec="seconds"), 60, 40, 3, 100 + back, 5e12)
        line["files"] = files_of(back)
        with open(os.path.join(h, f"{at:%Y-%m}.jsonl"), "a") as fh:
            fh.write(json.dumps(line) + "\n")


class Weekly(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.now = datetime.datetime(2026, 12, 10, 12, 0, 0)

    def test_short_history_has_no_four_week_number_and_no_crash(self):
        write_days(self.d, self.now, range(0, 10))
        n = S.weekly_numbers(self.d, self.now)["radarr"]
        self.assertIsNone(n["x265_4w"])
        self.assertEqual(n["x265_now"], 60.0)

    def test_a_past_week_uses_its_own_numbers_not_todays(self):
        write_days(self.d, self.now, range(0, 60), files_of=lambda back: 1000 - back)
        n = S.weekly_numbers(self.d, self.now - datetime.timedelta(weeks=2))["radarr"]
        self.assertEqual(n["files"], 986)                                  # 14 days back, not today's 1000
        self.assertEqual(n["cutoff_now"], 114)


class PartialRows(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: True
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_mismatches_row_with_no_title(self):
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}}
        row = {"title": None, "item": 5, "cause": "naming", "name": "x.mkv", "group": "G", "tier": "t1"}
        mm = {"at": "x", "instances": {"radarr": {"counts": {"naming": 1}, "rows": [row]}}}
        h = S.render_mismatches(mm, lambda *a: [], libs=libs, q={})
        self.assertIn("(no title)", h)

    def test_queue_bulk_confirm_never_posts_a_row_without_an_id(self):
        h = S.render_queue_bulk_confirm({"rows": [{}, {"id": 7, "title": "CleanTree"}], "n": 1})
        self.assertIn("name=id value='7'", h)
        self.assertEqual(h.count("name=id value="), 1)


if __name__ == "__main__":
    unittest.main()
