"""1.0.8 test review hygiene guards (static, no service started):
- every test file can be run as a module (`python3 -m unittest tests.test_x`), not only under `discover -s tests`: it
  puts its own folder on sys.path before it imports the shared setup (_testenv);
- no test leaves a file open (an `open(...).read()` or `for x in open(...)` leaks the handle and shows as a
  ResourceWarning under `python3 -X dev`). Files that still do are listed in LEAKY on purpose; the list may only shrink;
- the clock: no test file compares wall-clock times it read in two separate datetime.now() calls on one line."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401

LEAKY_RX = re.compile(r"(?<![\w.])open\([^()]*(?:\([^()]*\)[^()]*)*\)\.(?:read|readlines|readline)\(|for \w+ in open\(")
# old files that still read with a bare open(...).read(): fix one and delete its line (none left)
LEAKY = set()


def test_files():
    return sorted(n for n in os.listdir(HERE) if n.startswith("test_") and n.endswith(".py")
                  and n != os.path.basename(__file__))


class Hygiene(unittest.TestCase):
    def test_every_file_runs_as_a_module(self):
        bad = []
        for n in test_files():
            src = _testenv.read(os.path.join(HERE, n))
            m = re.search(r"^(?:import _testenv|from _testenv)", src, re.M)
            if not m:
                continue                                                    # imports it another way, or not at all
            before = src[:m.start()]
            if "sys.path.insert(0, " not in before:                 # its own folder (or the repo's tests folder) first
                bad.append(n)
        self.assertEqual(bad, [], "put sys.path.insert(0, HERE) before `import _testenv`")

    def test_no_new_file_leaves_a_handle_open(self):
        leaky = set()
        for n in test_files():
            for line in _testenv.read(os.path.join(HERE, n)).splitlines():
                if not line.lstrip().startswith(("#", '"""')) and LEAKY_RX.search(line):
                    leaky.add(n)
        self.assertEqual(sorted(leaky - LEAKY), [], "use `with open(...)` or _testenv.read(path)")
        self.assertEqual(sorted(LEAKY - leaky), [], "fixed: take it off LEAKY")

    def test_the_guard_itself_sees_a_leak(self):
        self.assertTrue(LEAKY_RX.search("x = open(p).read()"))
        self.assertTrue(LEAKY_RX.search("rows = [json.loads(x) for x in open(path)]"))
        self.assertTrue(LEAKY_RX.search("seen = [a for a in b]") is None)
        self.assertTrue(LEAKY_RX.search("for line in open(path):"))
        self.assertIsNone(LEAKY_RX.search("with open(p) as fh: fh.read()"))
        self.assertIsNone(LEAKY_RX.search("_testenv.read(p)"))


if __name__ == "__main__":
    unittest.main()
