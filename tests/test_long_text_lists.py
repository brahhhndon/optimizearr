"""Long lists said as lists, not run-on lines: the Apps summary is a headline plus one row per app (not reachable
first, the rest folded past a few), a finding that names a run of things lists them, and the same on Status' Apps
tile, Indexers' Prowlarr sync and Storage. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

GONE = "_archive-20261205_binhex-sonarr-1"


def probs(n):
    return ([("unreachable", "not reachable: " + GONE)]
            + [(f"i-lib{i}", f"lib{i}: {i + 1} warnings") for i in range(n)]
            + [("i-bad", "bad: 2 problems"), ("/indexers#health", "2 indexers to look at")])


class AppsSummary(unittest.TestCase):
    def test_one_row_per_app_unreachable_then_problems_first(self):
        h = S.fleet_summary_table(probs(3), {"unreachable": [GONE], "connect_errors": {GONE: "its appdata folder is gone (deleted or archived)"}})
        rows = re.findall(r"<tr><td><a href='([^']+)'>([^<]+)</a></td><td class=(\w+)>([^<]*)</td></tr>", h)
        self.assertEqual([r[1] for r in rows[:2]], [GONE, "bad"])
        self.assertEqual(rows[0], ("#unreachable", GONE, "bad", "appdata folder gone"))
        self.assertIn(("/apps?open=lib0#i-lib0", "lib0", "warn", "1 warnings"), rows)
        self.assertIn(("/indexers#health", "Indexers", "warn", "2 indexers to look at"), rows)
        self.assertNotIn(" · ", h)

    def test_past_the_first_rows_the_rest_fold(self):
        h = S.fleet_summary_table(probs(12), {"unreachable": [GONE]})
        head, _, rest = h.partition("<details")
        self.assertEqual(head.count("<tr><td>"), S.FLEET_SUMMARY_SHOWN)
        self.assertIn(f"<summary>{12 + 3 - S.FLEET_SUMMARY_SHOWN} more <span class=warn>(warnings)</span></summary>", rest)

    def test_nothing_to_look_at_is_no_table(self):
        self.assertEqual(S.fleet_summary_table([], {}), "")


class FindingLists(unittest.TestCase):
    def test_a_run_of_names_is_a_list(self):
        h = S.finding_msg_html("Indexers unavailable due to failures: A (Prowlarr), B (Prowlarr, x), C, D")
        self.assertEqual(h, "Indexers unavailable due to failures:<ul class=alist><li>A (Prowlarr)</li>"
                            "<li>B (Prowlarr, x)</li><li>C</li><li>D</li></ul>")

    def test_a_short_or_plain_message_stays_a_line(self):
        for m in ("Unable to communicate with qBittorrent. Connection refused", "Indexers down: A, B, C",
                  "tag 'x' is used by nothing", "ab: a, b, c, d"):
            self.assertNotIn("<ul", S.finding_msg_html(m))
        self.assertEqual(S.finding_msg_html("<b> x: a, <i>, c, d"),
                         "&lt;b&gt; x:<ul class=alist><li>a</li><li>&lt;i&gt;</li><li>c</li><li>d</li></ul>")


class OtherPages(unittest.TestCase):
    def test_the_status_apps_tile_counts_libraries_not_reachable(self):
        fl = {"unreachable": [GONE, "other"], "rows": []}
        self.assertEqual(S.apps_tile_words(("unreachable", "x"), "", fl), "2 libraries couldn't be read")
        w = S.apps_tile_words(("i-a", "binhex-radarr-classics: 2 problems, 3 warnings and more"), "", fl)
        self.assertTrue(w.endswith("…") and len(w) <= 41 and " " not in w[-2:], w)

    def test_a_shared_disk_folds_its_libraries(self):
        rows = S.disk_rows([], {f"lib{i}": 5e12 for i in range(5)})
        self.assertEqual([(r["location"], len(r["libs"])) for r in rows], [("root folders of 5 libraries", 5)])
        self.assertEqual(S.disk_rows([], {"a": 5e12, "b": 5e12})[0]["location"], "a, b root folders")
        r = rows[0]
        h = S.disk_location_html(r)
        self.assertTrue(h.startswith("<details class=hmore><summary>root folders of 5 libraries</summary>"))
        self.assertEqual(h.count("<li>"), 5)
        self.assertEqual(S.disk_location_html({"location": "a, b root folders"}), "a, b root folders")
