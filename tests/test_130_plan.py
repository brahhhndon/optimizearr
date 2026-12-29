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


class LeftOut(FO.Case):
    """168e"""

    def apply(self, **changes):
        path, plan, _out = self.plan()
        plan.update(changes)
        T.write_json_atomic(path, plan)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True, confirm_demotions=True)
        self.assertEqual(rc, 0, out)
        return next(x for x in out.splitlines() if x.startswith("APPLY OK"))

    def two(self):
        sonarr = self.clients["sonarr"]
        self.arr({"x265 Prof": 3000})
        self.clients["sonarr"] = sonarr
        T.setup_done_mark(self.model, ["sonarr"])

    def test_a_library_nothing_was_planned_for_is_named(self):
        self.two()
        line = self.apply()
        self.assertIn(" Left out: radarr (nothing planned: see the plan). Next: ", line)
        self.assertIn("Left out: radarr (nothing planned: see the plan).", S.apply_words(line))
        self.assertIn("Left out: radarr (nothing planned: see the plan).", S.summary_text(line))
        self.assertNotIn("nothing is left to apply", S.summary_text(line))

    def test_a_library_that_did_not_answer_the_plan_is_named(self):
        line = self.apply(unread=["tv"])
        self.assertIn(" Left out: tv (it didn't answer when the plan was made). Next: ", line)

    def test_the_plan_keeps_who_did_not_answer(self):
        real = T.connect

        def connect(model, *a, **kw):
            out = real(model, *a, **kw)
            model.unreachable = ["tv"]
            return out
        with mock.patch.object(T, "connect", connect):
            self.assertEqual(self.plan()[1]["unread"], ["tv"])

    def test_nothing_left_out_says_nothing(self):
        self.assertNotIn("unread", self.plan()[1])
        self.assertNotIn("Left out", self.apply())

    def test_the_two_other_endings(self):
        left = " Left out: tv (nothing planned: see the plan)."
        kept = ("APPLY OK: invariants hold, and a re-plan only deletes 'Old one' (radarr), which the app kept." + left
                + " Next: take it off the library's delete_profiles")
        self.assertIn("didn't delete 'Old one' (radarr). Until", S.apply_words(kept))
        self.assertTrue(S.apply_words(kept).endswith(left), S.apply_words(kept))
        self.assertTrue(S.apply_words("APPLY OK (part 1 of 2: radarr): invariants hold." + left + " Next: x").endswith(left))


class Secrets(unittest.TestCase):
    """I8-3"""

    def test_a_secret_that_starts_another_one_hides_all_of_it(self):
        words = {"madeup-topic", "madeup-topic-and-the-rest", "madeup-topic-and"}
        with mock.patch.object(T, "_KNOWN_SECRETS", words):
            self.assertEqual(T.redact("sent to madeup-topic-and-the-rest"), "sent to [redacted]")


if __name__ == "__main__":
    unittest.main()
