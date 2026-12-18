"""datetime.utcnow() and utcfromtimestamp() are deprecated from Python 3.12 (the container's Python) and printed
DeprecationWarnings into the job logs. The tool uses utcnow() / utc_from_ts(), which give the same naive UTC values.
Offline. Run: python3 -m unittest discover -s tests -v"""
import datetime, os, re, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402


class UtcHelpers(unittest.TestCase):
    def test_same_values_as_the_deprecated_calls(self):
        ts = 1765100000.5
        got = T.utc_from_ts(ts)
        self.assertIsNone(got.tzinfo)
        self.assertEqual(got, datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=ts))
        n = T.utcnow()
        self.assertIsNone(n.tzinfo)
        self.assertLess(abs((n - T.utc_from_ts(time.time())).total_seconds()), 5)

    def test_no_deprecated_calls_left(self):
        for f in ("arrtool.py", "service.py", "cfcache.py", "statedb.py"):
            code = _testenv.arrtool_source() if f == "arrtool.py" else _testenv.read(os.path.join(ROOT, f))
            self.assertIsNone(re.search(r"datetime\s*\.\s*(utcnow|utcfromtimestamp)\s*\(", code), f)


if __name__ == "__main__":
    unittest.main()
