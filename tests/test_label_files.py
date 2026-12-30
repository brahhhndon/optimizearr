"""1.3.0, the last fixes (opt-G-1): one command for the four label jobs, --help with the page's own commands apart
(I6-8). Offline.
Run: python3 -m unittest tests.test_label_files -v"""
import argparse
import contextlib
import io
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

JOBS = {"small": ("relabel-lo", "cmd_relabel_lo"), "high-bitrate": ("relabel-hq", "cmd_relabel_hq"),
        "no-group": ("label-imports", "cmd_label_imports"), "title-piece": ("label-fragments", "cmd_label_fragments")}


def doc(*path):
    return _testenv.read(os.path.join(ROOT, *path))


def commands():
    return next(a for a in T.cli_parser()._actions if isinstance(a, argparse._SubParsersAction))


class LabelFiles(unittest.TestCase):
    """I6-8"""

    def ran(self, *argv):
        """the label jobs this command line runs, each with whether it may write (or the exit code of a refused one)"""
        got = []
        with contextlib.ExitStack() as st:
            for _, fn in JOBS.values():
                st.enter_context(mock.patch.object(T, fn, lambda model, args, fn=fn: got.append((fn, args.apply, args.only)) or 0))
            for name in ("Model", "apply_saved_keys", "lib_filter"):
                st.enter_context(mock.patch.object(T, name, mock.MagicMock()))
            st.enter_context(contextlib.redirect_stdout(io.StringIO()))
            st.enter_context(contextlib.redirect_stderr(io.StringIO()))
            try:
                T.main(list(argv))
            except SystemExit as e:
                if e.code:
                    return e.code
        return got

    def test_the_new_name_and_the_old_one_run_the_same_job(self):
        self.assertEqual({k: v[0] for k, v in T.LABEL_KINDS.items()}, {k: v[0] for k, v in JOBS.items()})
        for kind, (old, fn) in JOBS.items():
            for more, may_write in ((["--only", "radarr"], False), (["--only", "radarr", "--apply"], True)):
                with self.subTest(kind=kind, apply=may_write):
                    want = [(fn, may_write, ["radarr"])]
                    self.assertEqual(self.ran("label-files", kind, *more), want)
                    self.assertEqual(self.ran(old, *more), want)

    def test_it_never_guesses_which_files(self):
        for argv in (["label-files"], ["label-files", "--apply"], ["label-files", "all", "--apply"],
                     ["label-files", "small", "no-group", "--apply"]):
            self.assertEqual(self.ran(*argv), 2, argv)

    def test_help_lists_the_pages_own_commands_last(self):
        said = [a.dest for a in commands()._choices_actions]
        old, own = said.index("older names, which still work:"), said.index("run by the page itself, never needed by hand:")
        self.assertEqual(sorted(said[old + 1:own]), sorted(v[0] for v in JOBS.values()))
        self.assertEqual(sorted(said[own + 1:]), sorted(T.PAGE_ONLY_COMMANDS))
        self.assertIn("label-files", said[:old])
        self.assertEqual(sorted(set(said) - {said[old], said[own]}), sorted(commands().choices))      # none is lost
        self.assertEqual(len(said), len(commands().choices) + 2)

    def test_the_docs_name_the_same_page_commands(self):
        part = doc("docs", "commands.md").split("The status page runs eleven more", 1)[1]
        named = {c for line in re.findall(r"(?m)^- (`[^\n]*)", part) for c in re.findall(r"`([a-z-]+)", line.split(":", 1)[0])}
        self.assertEqual(sorted(set(T.PAGE_ONLY_COMMANDS) - named), [])
        self.assertEqual(len(T.PAGE_ONLY_COMMANDS), 11)


if __name__ == "__main__":
    unittest.main()
