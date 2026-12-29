"""1.3.0, lane changes, part 1: the plan, Apply and the command line"""
import argparse
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_format_owners as FO  # noqa: E402


class Help(unittest.TestCase):
    """U9-1"""

    def test_every_command_says_what_it_does(self):
        sub = next(a for a in T.cli_parser()._actions if isinstance(a, argparse._SubParsersAction))
        said = {a.dest: a.help or "" for a in sub._choices_actions}
        self.assertEqual([n for n in sub.choices if len(said.get(n, "").strip()) < 20], [])

    def test_help_opens_with_the_tool_not_with_one_part(self):
        self.assertTrue(T.__doc__.strip().startswith("arrtool.py - one fail-closed tool"), T.__doc__[:80])
        self.assertIn("arrtool.py - one fail-closed tool", T.cli_parser().format_help())


class Gateway(unittest.TestCase):
    """169d"""

    def test_a_proxys_page_is_not_another_app(self):
        for code in (502, 503, 504):
            err = f"GET /system/status: HTTP {code} <html><head><title>{code} Gateway</title></head></html>"
            self.assertEqual(T.connect_error_words(err), "the app is starting up, or a proxy in front of it can't reach it "
                                                         f"(HTTP {code}): wait a minute")
        self.assertIn("something else answers on that port (its page title: qBittorrent)",
                      T.connect_error_words("GET /system/status: HTTP 404 <title>qBittorrent</title>"))
        self.assertIn("something else answers", T.connect_error_words("GET /x: HTTP 200 <html>a 504 in its text</html>"))


if __name__ == "__main__":
    unittest.main()
