"""Raw command output on the page (round 18, package H): the restore confirm, Leaving Soon's why, the Logs page and
the plan folds say what the output means first and keep every raw line in a fold."""
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean
import service as S  # noqa: E402

DRY = ("Optimizearr 1.0.2  restore\ntool /app/arrtool.py sha 3f2a\n\n===== radarr: 14 custom-format change(s) to restore; "
       "profiles, size floors, naming, settings\n  WARNING: sizes are not restored on Sonarr 4\n\n"
       "dry run (add --apply). Variant profiles created after the backup are left in place, unused.")


def outside_details(html):
    return re.sub(r"<details.*?</details>", "", html, flags=re.S)


class RestoreWords(unittest.TestCase):
    def test_sentence_with_count_before_pre_and_pre_folded(self):
        h = S.restore_dry_run_html(DRY, "radarr")
        self.assertLess(h.index("14 custom formats"), h.index("<pre>"))
        self.assertNotIn("<pre>", outside_details(h))
        self.assertIn("sizes are not restored on Sonarr 4", outside_details(h))
        self.assertIn("what you are ticking that you read", h)
        self.assertIn("=====", h)                                   # the raw text is kept

    def test_refused_dry_run_starts_plain(self):
        h = S.restore_refused_html("STOP: radarr did not answer", "radarr")
        self.assertIn("Nothing was restored", h)
        self.assertNotIn("<pre>STOP", outside_details(h))
        self.assertIn("STOP: radarr did not answer", h)


class WhyRows(unittest.TestCase):
    LINES = ["", "## Heat (1995) in radarr: not picked: watched 12 days ago",
             "  ok   older than 90 days: added 2023-01-04", "  STOP not watched in 60 days: last play 2026-11-30",
             "  held out: taken out of the collection",
             "LEAVING SOON TITLE: 1 title(s) match 'Heat'. Nothing was written."]

    def test_rows_and_no_bare_stop(self):
        h = S.ls_why_rows(self.LINES)
        self.assertIn("<h3>Heat (1995), radarr: not in Leaving Soon, because watched 12 days ago</h3>", h)
        self.assertIn("this is the rule that keeps it out", h)
        self.assertIn("1 title matches. Nothing was changed.", h)
        self.assertNotIn("STOP", outside_details(h))
        self.assertIn("STOP not watched", h)                        # the raw lines stay in the fold


class LogsPage(unittest.TestCase):
    def test_legend_and_last_result(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "logs"))
            with open(os.path.join(d, "logs", "verify.log"), "w") as fh:
                fh.write("===== run\n[ok  ] a\n")
            h = S.render_logs(d, "verify", jobs={"verify": {"rc": 0, "summary": "all 12 releases scored", "last":
                                                            "2026-12-12T01:00:00"}})
            self.assertIn("How to read this log", h)
            self.assertIn("[FAIL]", h)
            self.assertIn("Last result:", h)
            self.assertIn("All 12 releases scored", h)


class PlanFolds(unittest.TestCase):
    def test_plan_text_key(self):
        h = S.render_plan_rows({"rows": [], "text": "CREATE CF x"})
        self.assertIn("SIZE FLOOR = a quality", h)
        self.assertIn("<pre>CREATE CF x</pre>", h)

    def test_page_write_output_label(self):
        h = S.page_write_html({"at": 1, "rc": 0, "kind": "restore", "summary": "x", "lines": ["a"]})
        self.assertIn("This step's output, as the command printed it", h)


if __name__ == "__main__":
    unittest.main()
