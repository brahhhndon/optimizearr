"""Code review 2, Fable 4 (1.1.0): the page script is served only when every module in JS_FILES was read. A copy
missing one module would get the script tag and the script CSP, its import would fail, no module would run, and a
page whose reload lives in the script (Working…, Changes while Apply runs) would never reload. With one missing, pages
load no script and keep their plain refresh. Offline.
Run: python3 -m unittest tests.test_js_bundle_whole -v"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


class WholeOrNone(unittest.TestCase):
    def setUp(self):
        saved = dict(S._JS_CACHE)

        def put_back():
            S._JS_CACHE.clear()
            S._JS_CACHE.update(saved)
        self.addCleanup(put_back)
        S._JS_CACHE.clear()

    def test_every_module_read(self):
        b = S.js_bundle()
        self.assertEqual(sorted(b["files"]), sorted(S.JS_FILES))
        self.assertTrue(S.script_html())

    def test_one_module_missing_loads_none(self):
        with mock.patch.object(S, "JS_FILES", S.JS_FILES + ("lib/gone-away.mjs",)):
            b = S.js_bundle()
        self.assertEqual(b["files"], {})
        self.assertEqual(b["sri"], "")
        self.assertEqual(S.script_html(), "")
        h = S.page("Working…", "<p>x</p>", refresh=3)
        self.assertNotIn("<script", h)
        self.assertIn("<meta http-equiv=refresh content=3>", h)
        self.assertNotIn("<noscript>", h)


if __name__ == "__main__":
    unittest.main()
