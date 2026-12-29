"""Tree hygiene: a test may skip only for a known reason. A gate test that quietly turns into a skip when the thing
it tests breaks shows up as `OK (skipped=N)`, and nobody looks; a new skip has to be added here on purpose."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)

# (file, reason) pairs: each is about the machine running the tests, never about the code under test
ALLOWED = {
    ("test_corpus.py", "not fetched: python3 tools/import_corpus.py dictionarry"),
    ("test_first_run.py", "root writes anywhere"),
    # 1.2.6: closes folders with chmod, which root walks through. As any other user every one of them runs
    ("test_unreadable.py", "root reads everything"),
    ("test_first_run_setup.py", "no word list here"),
    ("test_ink_arc.py", "a font is bundled"),
    ("test_layout_check.py", "no Chrome here"),
    ("test_fix113b_phone.py", "no Chrome here"),
    ("test_fix113d_look.py", "no Chrome here"),
    ("test_page_script_live.py", "no Chrome here"),
    # 1.1.2: a wall-time measurement on purpose, run by hand (never asserted on a shared machine)
    ("test_lookup_worker.py", "timing: OPTIMIZEARR_TIME_LOOKUPS=N runs it"),
}
SKIP_RX = re.compile(r"""(skipTest|skipIf|skipUnless|unittest\.skip|SkipTest)\b""")
REASON_RX = re.compile(r"""["']([^"']+)["']\s*\)\s*:?\s*$""")
# the page script's node:test files (dev/js/test, run by the CI js job): no skip, todo or only at all. A skipped or
# todo case passes in `npm test`, and only= quietly drops the rest under --test-only
JS_TEST_DIR = os.path.join(os.path.dirname(HERE), "dev", "js", "test")
JS_SKIP_RX = re.compile(r"""\b(?:test|it|describe|suite)\.(?:skip|todo|only)\b|\b(?:skip|todo|only)\s*:\s*(?:true|['"`])"""
                        r"""|\bt\.(?:skip|todo|runOnly)\(""")


class Skips(unittest.TestCase):
    def found(self):
        out = []
        for name in sorted(os.listdir(HERE)):
            if not (name.startswith("test_") and name.endswith(".py")) or name == os.path.basename(__file__):
                continue
            for n, line in enumerate(_testenv.read(os.path.join(HERE, name)).splitlines(), 1):
                if not SKIP_RX.search(line) or line.lstrip().startswith("#"):
                    continue
                m = REASON_RX.search(line)
                out.append((name, m.group(1) if m else line.strip(), n))
        return out

    def test_only_known_skips(self):
        found = self.found()
        bad = [f"{f}:{n}: {why}" for f, why, n in found if (f, why) not in ALLOWED]
        self.assertEqual(bad, [], "a new skip: make the test fail instead, or add it to ALLOWED on purpose")

    def js_found(self):
        out = []
        for d, _, names in os.walk(JS_TEST_DIR):
            for name in sorted(names):
                if not name.endswith((".mjs", ".js", ".cjs")):
                    continue
                path = os.path.join(d, name)
                for n, line in enumerate(_testenv.read(path).splitlines(), 1):
                    if JS_SKIP_RX.search(line) and not line.lstrip().startswith("//"):
                        out.append(f"{os.path.relpath(path, JS_TEST_DIR)}:{n}: {line.strip()}")
        return out

    def test_no_skips_in_the_js_tests(self):
        self.assertTrue(os.path.isdir(JS_TEST_DIR))
        self.assertTrue([n for n in os.listdir(JS_TEST_DIR) if n.endswith(".test.mjs")])   # the scan reads them
        self.assertEqual(self.js_found(), [], "a skipped, todo or only JS test: make it pass or fail instead")

    def test_the_js_scan_sees_a_skip(self):
        for bad in ('test.skip("x", () => {});', 'it.todo("x");', 'describe.only("x", () => {});',
                    'test("x", { skip: true }, () => {});', 'test("x", { todo: "later" }, () => {});',
                    "t.skip('why');", "t.todo();", 'test("x", { only: true }, () => {});'):
            self.assertTrue(JS_SKIP_RX.search(bad), bad)
        for good in ('assert.deepEqual(parseLines("x"), { lines: [], skipped: true });',
                     'test("a pulse is taken only in the shape the server sends", () => {});'):
            self.assertIsNone(JS_SKIP_RX.search(good), good)

    def test_allowed_list_is_not_stale(self):
        seen = {(f, why) for f, why, _ in self.found()}
        self.assertEqual(sorted(ALLOWED - seen), [])



class MainGuardLast(unittest.TestCase):
    """code review 2 (9): `if __name__ == "__main__": unittest.main()` is a test file's last statement. In the
    middle, a run of the file as a script (python3 tests/test_x.py) stops there and the classes after it never run"""

    @staticmethod
    def misplaced(src):
        import ast
        body = ast.parse(src).body
        at = [i for i, n in enumerate(body) if isinstance(n, ast.If) and "'__main__'" in ast.dump(n.test)]
        return bool(at) and at != [len(body) - 1]

    def test_every_test_file(self):
        bad = []
        for f in sorted(os.listdir(HERE)):
            if f.endswith(".py"):
                with open(os.path.join(HERE, f), encoding="utf-8") as fh:
                    if self.misplaced(fh.read()):
                        bad.append(f)
        self.assertEqual(bad, [])

    def test_the_scan_sees_a_guard_in_the_middle(self):
        guard = 'if __name__ == "__main__":\n    unittest.main()\n'
        self.assertTrue(self.misplaced(guard + "class A:\n    pass\n"))
        self.assertFalse(self.misplaced("class A:\n    pass\n" + guard))
        self.assertFalse(self.misplaced("class A:\n    pass\n"))


if __name__ == "__main__":
    unittest.main()
