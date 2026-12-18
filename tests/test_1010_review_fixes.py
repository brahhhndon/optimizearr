"""1.0.10 bug check: a To fix row that lists its libraries one a line still shows the exact error under them (as
Status → Broken now does), and the blocklist report says how many more removed indexers there are past 12. Offline."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402


def problem_item(lines, detail):
    return {"id": "problem:-:verify failed", "area": "problem", "library": None, "what": "Config check failed",
            "detail": detail, "fix": "Review the plan on Changes and press Apply….", "cmd": None, "link": "/",
            "overlay": None, "ignored": False, "lines": lines}


class ExactErrorUnderLines(unittest.TestCase):
    def test_a_row_with_lines_keeps_its_exact_error(self):
        i = problem_item(["lib-a doesn't match the plan yet: 2 changes not applied.",
                          "lib-b doesn't match the plan yet: 1 change not applied."],
                         "lib-a and lib-b don't match the plan yet. The exact error: VERIFY FAILED (2 libraries)")
        h = S.render_fix([i], area="problem")
        self.assertIn("lib-b doesn&#x27;t match the plan yet", h)
        self.assertIn("VERIFY FAILED (2 libraries)", h)
        self.assertLess(h.index("lib-b doesn&#x27;t match"), h.index("VERIFY FAILED (2 libraries)"))   # under the lines
        self.assertNotIn("match the plan yet. The exact", h)     # the plain words stay replaced by the lines

    def test_a_row_without_an_exact_error_adds_nothing(self):
        h = S.render_fix([problem_item(["one.", "two."], "plain words only")], area="problem")
        self.assertNotIn("The exact error", h)


class GoneIndexersCount(unittest.TestCase):
    def test_more_than_twelve_removed_indexers_say_how_many_more(self):
        gone = {f"Gone{k:02d}": 20 - k for k in range(15)}
        rep = {"at": "2026-12-13T08:00:00", "instances": {"radarr": {
            "count": sum(gone.values()), "by_reason": [["Manually marked as failed", sum(gone.values())]],
            "by_indexer": [[k, v] for k, v in gone.items()], "indexer_gone": gone}}}
        h = S.render_blocklist_report(rep, {"enabled": True})
        self.assertIn("Gone11 9", h)
        self.assertNotIn("Gone12 8</span>", h.split("<td class=mut>")[0])
        self.assertIn("and 3 more", h)


if __name__ == "__main__":
    unittest.main()
