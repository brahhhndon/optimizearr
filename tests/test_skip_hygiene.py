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
    ("test_first_run_setup.py", "no word list here"),
    ("test_ink_arc.py", "a font is bundled"),
    ("test_import.py", "needs Python 3.11+"),
    ("test_layout_check.py", "no Chrome here"),
    ("test_import.py", "this Python reads databases from bytes"),
}
SKIP_RX = re.compile(r"""(skipTest|skipIf|skipUnless|unittest\.skip|SkipTest)\b""")
REASON_RX = re.compile(r"""["']([^"']+)["']\s*\)\s*:?\s*$""")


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

    def test_allowed_list_is_not_stale(self):
        seen = {(f, why) for f, why, _ in self.found()}
        self.assertEqual(sorted(ALLOWED - seen), [])


if __name__ == "__main__":
    unittest.main()
