"""Python 3.14 is the floor (1.1.5): an older one is refused where a program starts, in one sentence and with exit 3,
before any part loads. The older Python is this one with another sys.version_info. Offline."""
import ast
import datetime
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

SENTENCE = "Optimizearr can't start: it needs Python 3.14 or newer, and this is Python 3.9.6"


def start(code, version=(3, 9, 6, "final", 0)):
    return subprocess.run([sys.executable, "-c", f"import runpy, sys\nsys.version_info = {version!r}\n{code}"], cwd=ROOT,
                          capture_output=True, text=True, timeout=120)


class OldPython(unittest.TestCase):
    def test_each_program_says_one_sentence_and_exits_3(self):
        for name in ("arrtool.py", "arrtool_main.py", "service.py"):
            r = start(f"sys.argv = [{name!r}, '--help']\nrunpy.run_path({name!r}, run_name='__main__')")
            self.assertEqual((r.returncode, r.stdout, r.stderr), (3, "", f"STOP: {SENTENCE}\n"), name)

    def test_an_import_is_refused_before_any_part_loads(self):
        for name in ("arrtool", "service"):
            r = start(f"try:\n    import {name}\nexcept ImportError as e:\n    print(e)\n"
                      "print(hasattr(sys.modules.get('arrtool'), 'cmd_doctor'), 'statedb' in sys.modules)")
            self.assertEqual(r.stdout.splitlines(), [SENTENCE, "False False"], (name, r.stderr))

    def test_the_floor_itself_and_newer_start(self):
        self.assertEqual(T.MIN_PYTHON, (3, 14))
        for v in ((3, 14, 0), (3, 15, 1), (4, 0, 0)):
            self.assertEqual(T.old_python(v), "", v)
        for v in ((3, 13, 9), (3, 9, 6), (2, 7, 18)):
            self.assertIn("needs Python 3.14 or newer", T.old_python(v), v)
        self.assertEqual(start("runpy.run_path('arrtool.py', run_name='x')", (3, 14, 0, "final", 0)).returncode, 0)

    def test_the_files_that_refuse_use_no_newer_syntax(self):
        # a newer syntax in one of them would be a SyntaxError on the old Python, before its own check runs
        for name in ("arrtool.py", "arrtool_main.py", "service.py", "statedb.py"):
            ast.parse(_testenv.read(os.path.join(ROOT, name)), name, feature_version=(3, 9))

    def test_every_place_names_the_same_python(self):
        want = "%d.%d" % T.MIN_PYTHON
        got = {name: re.findall(rx, _testenv.read(os.path.join(ROOT, *name.split("/")))) for name, rx in (
            ("Dockerfile", r"(?m)^FROM python:(\d+\.\d+)\.\d+-alpine"), ("docs/install.md", r"with Python (\d+\.\d+)"),
            (".github/workflows/image.yml", r'python: \["(\d+\.\d+)"\]'),
            (".github/workflows/layout.yml", r'python-version: "(\d+\.\d+)"'),
            (".github/workflows/webkit.yml", r'python-version: "(\d+\.\d+)"'))}
        self.assertEqual(got, {name: [want] for name in got})
        self.assertIn('target-version = "py%d%d"' % T.MIN_PYTHON, _testenv.read(os.path.join(ROOT, "ruff.toml")))
        self.assertIn("sys.version_info < (%d, %d)" % T.MIN_PYTHON, _testenv.read(_testenv.SERVICE_PY))


class ShownCommands(unittest.TestCase):
    def test_a_pasted_command_names_a_python_new_enough(self):
        svc = mock.Mock(spec=["exec_prefix"])
        for prefix, want in (("docker exec optimizearr", "python3"), ("", sys.executable)):
            svc.exec_prefix.return_value = prefix
            self.assertEqual(S.Service.shown_python(svc), want)


class Fractions(unittest.TestCase):
    def test_an_arrs_time_with_any_number_of_digits_is_read(self):
        # .NET writes up to 7 digits; fromisoformat takes them all since 3.11, so nothing pads or cuts them first
        base = S.local_dt("2026-12-07T10:00:59Z")
        self.assertIsNotNone(base)
        for digits, micro in (("1", 100000), ("12", 120000), ("123", 123000), ("123456", 123456), ("1234567", 123456)):
            self.assertEqual(S.local_dt(f"2026-12-07T10:00:59.{digits}Z") - base,
                             datetime.timedelta(microseconds=micro), digits)


if __name__ == "__main__":
    unittest.main()
