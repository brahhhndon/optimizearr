"""words a first-time owner meets: the command line with no config, the --help of the first commands, the Safety
checks rows' state words, and the docs quoting the page and the version strings. Offline."""
import contextlib
import html
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class CommandLine(unittest.TestCase):
    def test_no_config_names_the_next_step(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(err):
            rc = T.main(["--config", "/nowhere-cleantree/instances.json", "doctor"])
        self.assertEqual(rc, 2)
        self.assertIn("instances.example.json", err.getvalue())
        self.assertIn("setup wizard", err.getvalue())

    def test_the_first_commands_say_what_they_do_and_when_they_write(self):
        for cmd, words in (("apply", "plan file"), ("verify", "It only reads"), ("sweep", "dry run unless --apply"),
                           ("restore", "dry run")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                T.main([cmd, "-h"])
            self.assertIn(words.lower(), " ".join(out.getvalue().split()).lower(), cmd)

    def test_the_static_note_is_not_repeated_on_each_guard(self):
        why = T.host_guards.__code__.co_consts
        self.assertFalse(any("a free-space floor works" in c for c in why if isinstance(c, str)))


class SafetyChecksRows(unittest.TestCase):
    def rows(self, state, detail=""):
        v = {"method": "local", "host_guards": S.host_guard_conf({"connection": {
            "method": "local", "cache_pool": "/h/c", "mover_pid": "/h/m", "mdstat": "/h/p"}}), "guard_state": {
            g: {"state": state, "detail": detail} for g in ("cache", "mover", "parity")}}
        return html.unescape(S.render_host_guards_form(v))

    def test_the_rows_use_the_pills_words(self):
        self.assertIn("says wait", self.rows("wait", "the mover is running"))
        self.assertIn("couldn't check, so the upgrade search waits", self.rows("error", "cannot read /host/cache"))
        self.assertNotIn("can't read it", self.rows("error", "cannot read /host/cache"))
        self.assertNotIn(">waiting", self.rows("wait", "x"))


class Docs(unittest.TestCase):
    def test_the_docs_quote_the_page(self):
        self.assertIn("Start the", doc("docs", "write-gates.md"))
        self.assertNotIn("Start them\n    now (space-pause)", doc("docs", "write-gates.md"))
        self.assertNotIn("Start them now", doc("docs", "download-clients.md"))
        self.assertNotIn("unreachable · 10 jobs failed", doc("docs", "status-page.md"))
        self.assertNotIn("at this rate", doc("docs", "status-page.md") + doc("docs", "trends.md"))
        self.assertIn("couldn't check", doc("docs", "diagnostics.md"))

    def test_version_strings_follow_the_tool(self):
        with open(os.path.join(ROOT, "dist", "profilarr", "pcd.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["version"], T.VERSION)
        for name in ("install.md", "install-truenas.md"):
            self.assertNotIn(":v1.0.0", doc("docs", name))
            self.assertNotIn("`v1.0.0`", doc("docs", name))

    def test_the_changelog_groups_stand_alone(self):
        lines = doc("CHANGELOG.md").split("\n")
        start = lines.index("## Version 1.0.2")
        end = lines.index("## Version 1.0.1")
        sect = lines[start:end]
        self.assertNotIn("round 18", "\n".join(sect))
        for i, ln in enumerate(sect):
            if ln and not ln.startswith(("-", " ", "#")) and i > 2 and sect[i - 1]:
                self.fail("a group line right under text: " + ln)
        self.assertIn("Fixes before release", sect)


if __name__ == "__main__":
    unittest.main()
