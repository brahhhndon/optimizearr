"""The tree itself: no merge-conflict marker left in a tracked text file, and no Python name defined twice at the top
of a module or in one class (the second silently replaces the first: Settings' confirm once said "Nothing changes"
for a save that did change the config, and the Delete the file confirm lost one of its two previews).
Offline. Run: python3 -m unittest discover -s tests -v"""
import ast
import collections
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(HERE)
MARKER_RX = re.compile(r"^(<{7}|>{7})( |$)|^={7}$", re.M)
BINARY = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".gz", ".zip")


def tracked_files():
    """the files git tracks, or every file under the tree (but .git and private/) when git can't say"""
    try:
        r = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, timeout=30)
        if r.returncode == 0 and r.stdout:
            return [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]
    except (OSError, subprocess.SubprocessError):
        pass
    out = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in (".git", "private", "__pycache__", ".claude")]
        out += [os.path.relpath(os.path.join(d, f), ROOT) for f in files]
    return out


def duplicate_defs(source):
    """[(scope, name)] for every function or class defined twice at module level or in one class"""
    tree = ast.parse(source)
    out = []
    scopes = [("module", tree.body)] + [(n.name, n.body) for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    for scope, body in scopes:
        c = collections.Counter(n.name for n in body
                                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
        out += [(scope, k) for k, v in c.items() if v > 1]
    return out


class ConflictMarkers(unittest.TestCase):
    def test_no_tracked_text_file_holds_one(self):
        bad = []
        for rel in tracked_files():
            if rel.lower().endswith(BINARY):
                continue
            try:
                with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                    text = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            for m in MARKER_RX.finditer(text):
                bad.append(f"{rel}:{text.count(chr(10), 0, m.start()) + 1}")
        self.assertEqual(bad, [])

    def test_the_marker_check_catches_one(self):
        self.assertTrue(MARKER_RX.search("a\n>>>>>>> b0297e40\nb"))
        self.assertTrue(MARKER_RX.search("<<<<<<< HEAD\n"))
        self.assertTrue(MARKER_RX.search("x\n=======\ny"))
        self.assertFalse(MARKER_RX.search("Title\n=========\n"))          # a markdown underline is not one


class DuplicateDefinitions(unittest.TestCase):
    def test_no_name_is_defined_twice(self):
        bad = []
        for rel in tracked_files():
            if not rel.endswith(".py"):
                continue
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                bad += [(rel,) + d for d in duplicate_defs(fh.read())]
        self.assertEqual(bad, [])

    def test_the_check_catches_one(self):
        self.assertEqual(duplicate_defs("def a():\n pass\ndef a():\n pass\n"), [("module", "a")])
        self.assertEqual(duplicate_defs("class C:\n def m(s): pass\n def m(s): pass\n"), [("C", "m")])
        self.assertEqual(duplicate_defs("def a():\n pass\nclass C:\n def a(s): pass\n"), [])


if __name__ == "__main__":
    unittest.main()
