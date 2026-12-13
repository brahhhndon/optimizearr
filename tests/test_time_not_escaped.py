"""A time is HTML (<time title=…>): wrapping it in _e again shows the tag as text, as "Plan is running … started
<time title='…'>just now</time>" did. The pages that showed it, and a scan of the source for the pattern."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

HTML_TIME = ("when_text",)


class TimeNotEscaped(unittest.TestCase):
    def test_a_running_plan_shows_its_start_as_a_time(self):
        h = S.render_changes(changes_cs(plan={"running": True, "started": "2026-12-13T18:06:00"}), CHOICES)
        self.assertIn("Plan is running (read-only on Radarr/Sonarr) · started <time title=", h)
        self.assertNotIn("&lt;time", h)

    def test_the_deleted_file_check_heading_shows_a_time(self):
        h = S.render_detect_deletions({"at": "2026-12-13T18:06:00", "mode": "report", "instances": {}})
        self.assertIn("Deleted file check <span class=mut><time title=", h)
        self.assertNotIn("&lt;time", h)

    def test_no_time_is_escaped_twice_in_the_source(self):
        with open(os.path.join(os.path.dirname(HERE), "service.py"), encoding="utf-8") as fh:
            src = fh.read().split("\n")
        bad = []
        for i, line in enumerate(src):
            for f in HTML_TIME:
                if re.search(r"_e\([^()]*\b" + f + r"\(", line):
                    bad.append((i + 1, line.strip()))
                m = re.match(r"\s*(\w+)\s*=.*\b" + f + r"\(", line)
                if m:
                    for j in range(i + 1, min(i + 25, len(src))):
                        if re.search(r"_e\(\s*" + m.group(1) + r"\b", src[j]):
                            bad.append((j + 1, src[j].strip()))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
