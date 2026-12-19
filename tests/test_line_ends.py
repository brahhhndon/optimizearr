"""Code review 2, Fable 3 (1.1.0): a clone with Windows line ends (Git for Windows' core.autocrlf) must not be
refused as a mismatched copy. .gitattributes checks every text file out with LF, and arrtool's parts hash reads CRLF
as LF (the same code: Python reads both the same). Offline.
Run: python3 -m unittest tests.test_line_ends -v"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402


class LineEnds(unittest.TestCase):
    def test_gitattributes_keeps_text_lf(self):
        with open(os.path.join(ROOT, ".gitattributes")) as fh:
            rules = {tuple(x.split()) for x in fh.read().splitlines() if x.strip() and not x.startswith("#")}
        for pat in ("*.py", "*.mjs", "*.css", "*.json", "*.md", "*.sh", "Dockerfile"):
            self.assertIn((pat, "text", "eol=lf"), rules, pat)
        for pat in ("*.png", "*.jpg", "*.woff2"):
            self.assertIn((pat, "binary"), rules, pat)

    def test_a_crlf_copy_of_the_parts_has_the_same_sha(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        files = []
        for p in T.PART_FILES:
            with open(p, "rb") as fh:
                data = fh.read()
            self.assertNotIn(b"\r", data, p)              # the parts themselves are LF
            q = os.path.join(tmp, os.path.basename(p))
            with open(q, "wb") as fh:
                fh.write(data.replace(b"\n", b"\r\n"))
            files.append(q)
        with mock.patch.object(T, "PART_FILES", tuple(files)):
            self.assertEqual(T.parts_sha256(), T.PARTS_SHA256)
            # a real change still changes the sha
            with open(files[0], "ab") as fh:
                fh.write(b"# x\r\n")
            self.assertNotEqual(T.parts_sha256(), T.PARTS_SHA256)


if __name__ == "__main__":
    unittest.main()
