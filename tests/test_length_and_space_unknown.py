"""What isn't known is said, and nothing is done on a guess (1.2.6 review, F3-3 and F19-2): a small download of a title
with no length on record is only reported, and a space pause that can't tell the free space says so and isn't set up.
Offline.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_features as F  # noqa: E402
import test_dl_writes as DW  # noqa: E402
import test_queue_slow_rules as QS  # noqa: E402

MB = 1048576


class Model:
    d = {"size_floor": {"min": 20}}
    c = {}


def small(size=200 * MB, **item):
    return F.qrec(1, "Short.2020.1080p.WEB-DL.x264-GRP", size=size, movie=dict({"title": "Short"}, **item))


class LengthUnknown(unittest.TestCase):
    def cat(self, rs, app="radarr"):
        return T.classify_download(Model, app, rs, T.QUEUE_CLEAN_DEFAULTS)

    def test_a_guess_is_never_said_as_a_fact(self):
        for item in ({"runtime": 0}, {}, {"runtime": None}, {"runtime": "x"}, {"runtime": True}):
            with self.subTest(item=item):
                self.assertEqual(self.cat([small(**item)]), ("fake", "200 MB, little for a film, but length unknown"))
        ep = dict(F.qrec(1, "Show.S01E01.1080p.WEB-DL.x264-GRP", size=90 * MB, movie=None), series={"title": "Show"})
        self.assertEqual(self.cat([ep], "sonarr"), ("fake", "90 MB, little for an episode, but length unknown"))
        self.assertEqual(self.cat([ep, dict(ep, id=2)], "sonarr"), ("fake", "90 MB, little for 2 episodes, but length unknown"))

    def test_a_known_length_as_before(self):
        self.assertEqual(self.cat([small(runtime=100)]), ("fake", "200 MB for 1 x 100 min (2.0 MB/min)"))
        self.assertEqual(self.cat([small(runtime=9)]), (None, ""))
        self.assertEqual(self.cat([small(size=8e9)]), (None, ""))


def borrowed(test, case):
    """another file's set-up case, cleaned up with this test"""
    case.setUp()
    test.addCleanup(case.doCleanups)
    return case


class LengthUnknownStays(unittest.TestCase):
    """the whole queue-clean job, with removing on"""

    def setUp(self):
        self.w = borrowed(self, QS.WholeRuns())

    def rows_after(self, runs, **movie):
        self.w.rec.update(size=200 * MB, sizeleft=100 * MB, movie=dict({"title": "Short"}, **movie))
        self.w.go(runs)
        return T.read_json_quiet(T.state_path(self.w.model, "queue-clean.json"))["rows"]

    def test_never_removed_and_no_strike(self):
        rows = self.rows_after(30, runtime=0)
        self.assertEqual(self.w.gone, [])
        self.assertEqual([(r["category"], r["act"], r["strikes"]) for r in rows], [("fake", False, 0)])
        self.assertIn("doesn't know how long it is", rows[0]["held"])
        self.assertIn("length unknown", rows[0]["detail"])

    def test_a_known_length_is_still_removed(self):
        self.rows_after(30, runtime=100)
        self.assertEqual(len(self.w.gone), 1)


if __name__ == "__main__":
    unittest.main()
