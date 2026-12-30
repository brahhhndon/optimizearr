"""docs/write-gates.md, "What page script may send", is the one list of the routes script may post to and of the owner's
approval of each (1.3.0, I10-6): it equals JS_POSTS, and AGENTS.md and CONTRIBUTING.md link to it. Offline.
Run: python3 -m unittest tests.test_script_approvals -v"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def doc(*path):
    return _testenv.read(os.path.join(ROOT, *path))


class WhatScriptMaySend(unittest.TestCase):
    """I10-6: the approvals were told in three places, each with other routes"""
    LINK = "(docs/write-gates.md#what-page-script-may-send)"

    def rows(self):
        part = doc("docs", "write-gates.md").split("\n### What page script may send\n", 1)[1].split("\n#", 1)[0]
        return re.findall(r"(?m)^\| `(/[^`]+)` \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", part)

    def test_one_row_for_each_route_with_its_approval(self):
        rows = self.rows()
        self.assertEqual(sorted(r[0] for r in rows), sorted(S.JS_POSTS))
        for path, what, reaches, approved in rows:
            self.assertTrue(what.strip(), path)
            if path == "/fix/ignore-bulk":          # this one row: its Undo has no yes on record, and the row says so
                self.assertIn("; the Undo of a Hide selected: date not recorded", approved)
                approved = approved.replace("; the Undo of a Hide selected: date not recorded", "")
            self.assertRegex(approved, r"\A20\d\d-\d\d-\d\d(, 20\d\d-\d\d-\d\d)*"
                             r"(; [A-Z][^|;]*: 20\d\d-\d\d-\d\d)?\Z", path)
            self.assertEqual(reaches == "**Radarr or Sonarr**", path in S.JS_APP_WRITES, path)
            self.assertEqual(reaches == "Staged", path.startswith("/changes/"), path)

    def test_the_other_places_link_to_it_and_keep_no_list(self):
        agents = doc("AGENTS.md").split("- **Page script (1.1.0):**", 1)[1].split("\n## ", 1)[0]
        contributing = doc("CONTRIBUTING.md").split("\n## Page script\n", 1)[1].split("\n## ", 1)[0]
        for name, text in (("AGENTS.md", agents), ("CONTRIBUTING.md", contributing)):
            self.assertIn(self.LINK, text, name)
            self.assertNotRegex(text, r"(?i)approved by the owner on", name)
        gates = doc("docs", "write-gates.md").split("\n### What page script may send\n", 1)[0]
        self.assertNotIn("staging only: Unstage", gates)
        self.assertNotIn("decision 4 list", gates)

    def test_the_rule_itself_stays_in_agents_md(self):
        rule = re.sub(r"\s+", " ", doc("AGENTS.md").split("- **Page script (1.1.0):**", 1)[1].split("\n## ", 1)[0])
        for words in ("which binds like this file: read [What page script may send]", "except Grab", "in a reviewed change, one item at a time", "/act itself never joins",
                      "a command that has a confirm page, and any other write to an app, a client, a file or the config, never joins",
                      "`/changes/rank-order` stays a form the owner submits after its preview, never in `JS_POSTS`"):
            self.assertIn(words, rule)


if __name__ == "__main__":
    unittest.main()
