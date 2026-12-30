"""Code review 2, Fable 4 (1.1.0): the page script is served only when every module in JS_FILES was read. A copy
missing one module would get the script tag and the script CSP, its import would fail, no module would run, and a
page whose reload lives in the script (Working…, Changes while Apply runs) would never reload. With one missing, pages
load no script and keep their plain refresh. Offline.
Run: python3 -m unittest tests.test_js_bundle_whole -v"""
import os
import re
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


def module(name):
    with open(os.path.join(S.JS_DIR, *name.split("/")), "rb") as fh:
        return fh.read()


class OneFile(unittest.TestCase):
    """1.3.0: a page asks for one script file; every module it needs is inside, whole but for its comments"""

    def setUp(self):
        self.one = S.js_bundle()["files"][S.JS_ENTRY].decode()
        self.names = re.findall(r"(?m)^// (\S+\.mjs)$", self.one)

    def test_every_module_the_entry_needs_is_in_it_once(self):
        need, todo = set(), [S.JS_ENTRY]
        while todo:
            n = todo.pop()
            if n not in need:
                need.add(n)
                todo += [os.path.normpath(os.path.join(os.path.dirname(n), x))
                         for x in re.findall(r"""(?m)(?:^import|from) ?"([^"]+)";""", module(n).decode())]
        self.assertGreater(len(need), 20)
        self.assertEqual(sorted(self.names), sorted(need))
        self.assertEqual(self.names[0], "lib/mark-js.mjs")       # the page's "has script" mark comes first
        self.assertEqual(self.names[-1], S.JS_ENTRY)

    def test_every_export_is_still_there(self):
        for n in self.names:
            want = re.findall(r"(?m)^export (?:async )?(?:const|class|function\*?) (\w+)", module(n).decode())
            got = re.search(rf"(?m)^\$m\[\"{re.escape(n)}\"\] = {{ (.*) }};$", self.one).group(1)
            self.assertEqual([x for x in got.split(", ") if x], want, n)
        self.assertNotRegex(self.one, r"(?m)^\s*(?:import|export)\b")

    def test_only_comments_are_left_out(self):
        for n in self.names:
            src = module(n).decode()
            keep, at = S.js_plain(src), 0
            self.assertNotIn("/**\n", keep, n)
            for line in src.splitlines(True):                      # what is served, line for line, and what isn't
                if keep.startswith(line, at):
                    at += len(line)
                else:
                    self.assertRegex(line, r"^\s*(?://|/?\*|.*\*/$)", n)
            self.assertEqual(at, len(keep), n)

    def test_a_form_it_does_not_read_is_never_guessed_at(self):
        ok = {"app.mjs": b'import { a as b } from "./lib/x.mjs";\nb();\n', "lib/x.mjs": b"export function a() {}\n"}
        self.assertIn(b'const { a: b } = $m["lib/x.mjs"];', S.js_joined(ok, "app.mjs"))
        for name, bad in (("lib/x.mjs", b"export default 1;\n"), ("lib/x.mjs", b"function a() {}\nexport { a };\n"),
                          ("lib/x.mjs", b"export let a = 1;\n"), ("lib/x.mjs", b"export const c = 1;\n"),
                          ("lib/x.mjs", b'import "../app.mjs";\nexport function a() {}\n'),
                          ("app.mjs", b'import * as x from "./lib/x.mjs";\n'), ("app.mjs", b'import "./lib/gone.mjs";\n'),
                          ("app.mjs", b'import("./lib/x.mjs");\n')):
            self.assertIsNone(S.js_joined({**ok, name: bad}, "app.mjs"), bad)
        text = "const t = `\n// not a comment\n`;\n"
        self.assertEqual(S.js_plain(text), text)


if __name__ == "__main__":
    unittest.main()
