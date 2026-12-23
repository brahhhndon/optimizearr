"""tools/check_unraid_template.py, the release step that compares the Unraid template people install with this repo's
(1.1.3, S-01: the published one was still 1.0.4's). Offline: the download is a fake."""
import contextlib
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_unraid_template as C  # noqa: E402


class Check(unittest.TestCase):
    def go(self, get):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            return C.main(get), out.getvalue() + err.getvalue()

    def test_same_different_and_unreadable(self):
        ours, asked = _testenv.read(C.TEMPLATE), []
        rc, words = self.go(lambda u: asked.append(u) or ours.replace("\n", "\r\n"))
        self.assertEqual((rc, asked), (0, [C.URL]), words)        # this also holds the template to the address read
        old = '  <Config Name="Old field" Target="1" Type="Port"/>\n</Container>'
        rc, words = self.go(lambda u: ours.replace("</Container>", old))
        self.assertEqual(rc, 1)
        self.assertIn('-  <Config Name="Old field"', words)

        def down(u):
            raise OSError("no route")
        rc, words = self.go(down)
        self.assertEqual(rc, 2)                                   # not readable is never "the same"
        self.assertIn("no route", words)

    def test_it_is_a_release_step(self):
        self.assertIn("python3 tools/check_unraid_template.py", _testenv.read(os.path.join(ROOT, "CONTRIBUTING.md")))


if __name__ == "__main__":
    unittest.main()
