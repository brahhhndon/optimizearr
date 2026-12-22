"""The demo's score memo (1.1.3, CI speed): make.py keeps each format match for its exact inputs, so the suite's many
demo builds in one process match each name once, and matches prepared formats (T.prepare_cfs). Every score is the one
plain T.evaluate gives, a changed format is another key, and a patched matcher (a test's spy) is never answered from
the memo."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402  the demo: made-up libraries in a temp folder, no arr, no network
import arrtool as T  # noqa: E402


class DemoScoreMemo(unittest.TestCase):
    def build(self):
        """every demo_scores answer of one README demo build, in order"""
        seen = []
        real = M.demo_scores

        def spy(lib, items, profile="1080p", release=False):
            out = real(lib, items, profile, release)
            seen.append(json.dumps([lib, [[str(x) for x in i] for i in items], profile, release, out]))
            return out
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.object(M, "demo_scores", spy):
            M.build(tmp)
        rows = json.dumps(M.ALL_FILES, sort_keys=True, default=str).replace(tmp, "TMP")
        return seen, rows

    def test_the_memo_gives_plain_evaluates_answers(self):
        real = T.evaluate
        calls = []

        def plain(*a, **k):
            calls.append(a[0])
            return real(*a, **k)
        M.EVAL_MEMO.clear()
        with mock.patch.object(T, "evaluate", plain):          # a patched matcher: no memo, the format list as is
            off, off_rows = self.build()
        self.assertTrue(calls)
        self.assertEqual(M.EVAL_MEMO, {})                       # neither read nor filled
        cold, cold_rows = self.build()
        self.assertTrue(M.EVAL_MEMO)
        warm, warm_rows = self.build()                          # answered from the memo
        self.assertTrue(off)
        self.assertEqual(off, cold)
        self.assertEqual(off, warm)
        self.assertEqual(off_rows, cold_rows)
        self.assertEqual(off_rows, warm_rows)

    def test_a_spy_sees_every_match_even_after_the_memo_is_warm(self):
        self.build()
        real = T.evaluate
        calls = []

        def spy(*a, **k):
            calls.append(a[1])
            return real(*a, **k)
        with mock.patch.object(T, "evaluate", spy):
            self.build()
        self.assertTrue(calls)

    def test_another_format_is_another_key(self):
        cfs = [{"name": "A", "specifications": [{"implementation": "ReleaseTitleSpecification", "negate": False,
                                                  "required": True, "fields": {"value": r"\bx265\b"}}]}]
        other = [dict(cfs[0], specifications=[dict(cfs[0]["specifications"][0], fields={"value": r"\bx264\b"})])]
        kw = {"group": "G", "size_gib": 1.0, "release_type": 1, "resolution": 1080}
        a = M._evaluate(cfs, T.prepare_cfs(cfs), M._cfs_sha(cfs), "Film.2020.1080p.x265-G", "radarr", None, kw)
        b = M._evaluate(other, T.prepare_cfs(other), M._cfs_sha(other), "Film.2020.1080p.x265-G", "radarr", None, kw)
        self.assertNotEqual(M._cfs_sha(cfs), M._cfs_sha(other))
        self.assertEqual((a, b), ({"A"}, set()))
        a.add("changed")                                        # a caller's copy: the memo keeps its own
        again = M._evaluate(cfs, T.prepare_cfs(cfs), M._cfs_sha(cfs), "Film.2020.1080p.x265-G", "radarr", None, kw)
        self.assertEqual(again, {"A"})


if __name__ == "__main__":
    unittest.main()
