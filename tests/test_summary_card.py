"""1.0.9 items 5 and 7: one summary card pattern (a headline, each fact on its own line, the amber note apart,
names as chips, optional notes quiet, a quiet footer) for Applied and checked and the Apps summary. Item 17: the same
for the rest of the run-on result lines (the last Apply's next steps, a rolled-back config, the last plan, the Apply
confirm's counts, Status' grouped rows, a roll back's message, Upgrades' space lines)"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

AP = {"at": "2026-12-14T19:51:00", "rc": 0, "verify_rc": 0, "backup": "pre-apply-20261214-195100",
      "promoted": ["instances.json"]}


class AppliedCardFacts(unittest.TestCase):
    def test_each_fact_has_its_own_line(self):
        h = S.apply_card(AP, ("Next thing", "/x"), ["lib-a", "lib-b"])
        lis = re.findall(r"<li>(.*?)</li>", h)
        self.assertEqual(len(lis), 4, lis)
        self.assertIn("the formats and scores are live in lib-a and lib-b.", lis[0])
        self.assertEqual(lis[1], "The config check passed.")
        self.assertEqual(lis[2], "No file was touched.")
        self.assertEqual(lis[3], "Your settings file is updated.")
        self.assertIn("<p class=sc-quiet>Undo: Restore…", h)
        self.assertIn("<p class=sc-actions><a class='btn small nav' href='/x'>Next: Next thing →</a></p>", h)
        self.assertNotIn("sc-warn", h)

    def test_the_amber_note_is_its_own_block(self):
        h = S.apply_card(dict(AP, config_changed=True), ())
        self.assertRegex(h, r"</ul><p class=sc-warn>The settings changed since that check, so the upgrade search "
                            r"waits for the next one\.</p>")
        self.assertLess(h.index("sc-warn"), h.index("sc-quiet"))
        self.assertLess(h.index("sc-quiet"), h.index("sc-actions"))


class ApplyStateLines(unittest.TestCase):
    def test_last_apply_facts_are_separate_lines(self):
        ap = dict(AP, summary="APPLIED: x", verify_rc=1, verify_summary="VERIFY FAILED - x. Why: 2 formats differ")
        h = S.render_apply_state(ap)
        lis = re.findall(r"<li>(.*?)</li>", h)
        self.assertTrue(lis[0].startswith("Last Apply "), lis)
        self.assertTrue(lis[1].startswith("The config check "), lis)
        self.assertEqual(lis[2], "Your settings file is updated.")


class AppsSummaryPieces(unittest.TestCase):
    def test_chips_are_a_list_and_capped(self):
        h = S.sc_chips(["a", "<b>"] + [f"n{i}" for i in range(12)])
        self.assertEqual(h.count("<li>"), 13)
        self.assertIn("<span class=chip>&lt;b&gt;</span>", h)
        self.assertIn("and 2 more", h)

    def test_readonly_note_in_apps_is_a_block_of_short_lines(self):
        h = S.readonly_note_html(["x", "y"], "apps")
        self.assertTrue(h.startswith("<div class=sc-block id=readonly-count>"))
        self.assertEqual(h.count("<p"), 4)             # what it is, never changes, fix buttons, how to change the type
        self.assertEqual(h.count("<li>"), 2)

    def test_footer_and_quiet_note_are_their_own_classes(self):
        self.assertIn("class=sc-foot", S.FLEET_DISK_LINK)
        self.assertEqual(S.apps_summary_html([], {}), "")
        self.assertIn("<div class=sc-block>", S.apps_summary_html([("i-x", "x: 1 warning")], {"instances": {}}))


class ApplyStateNextSteps(unittest.TestCase):
    """item 17: what to do after an Apply that failed or whose check found something, each its own block"""

    def test_failed_apply_reads_then_undo_apart(self):
        h = S.render_apply_state({"at": "2026-12-10T10:05:00", "rc": 1, "verify_rc": 1,
                                  "verify_summary": "VERIFY FAILED - x. Why: y", "summary": "STOPPED on lib-a: HTTP 400"})
        self.assertNotIn("fixline", h)
        card = h[:h.index("<details")]
        self.assertIn("<div class=sc-block><p>Read what Apply printed below, then the <a href='/system/logs?job=verify"
                      "&amp;level=error'>config check log</a>.</p></div><p class=sc-quiet>To put an arr back as it was, "
                      "<a href='/backups'>Undo an apply</a> has Restore…</p></div>", card)

    def test_check_found_lists_each_thing_and_the_button_is_apart(self):
        h = S.render_apply_state({"at": "2026-12-10T10:05:00", "rc": 1,
                                  "summary": "POST-APPLY CHECKS FAILED: - lib-a: one; - lib-b: two"})
        self.assertIn("Applied, but a check after it found 2 things:<ul class=sc-sub><li>lib-a: one.</li>"
                      "<li>lib-b: two.</li></ul>", h)
        self.assertIn("<div class=sc-actions><form class=inline method=post action='/changes/plan'>", h)
        self.assertLess(h.index("sc-quiet"), h.index("sc-actions"))
        self.assertNotIn("fixline", h)
        self.assertEqual(S.apply_check_items("POST-APPLY CHECKS FAILED"), [])
        # the sentence elsewhere (Status, the confirm) is unchanged
        self.assertEqual(S.apply_words("POST-APPLY CHECKS FAILED: - a; - b"),
                         "Applied, but a check after it found 2 things: a; b. Run plan again to see whether they're "
                         "still there.")

    def test_rolled_back_is_the_amber_block_of_short_lines(self):
        h = S.render_apply_state({"at": "2026-12-10T01:00:00", "rc": 0, "verify_rc": 0,
                                  "rolled_back": {"name": "instances-x.json", "at": "2026-12-10T02:00:00"}})
        self.assertRegex(h, r"</ul><div class=sc-warn><p>The config changed after this Apply \(rolled back to "
                            r"instances-x\.json <time[^>]*>[^<]*</time>\)\.</p><p>Run plan to see where the arrs and "
                            r"the config differ\.</p></div></div>\Z")
        self.assertNotIn("<p class=warn>", h)


class PlanResultLines(unittest.TestCase):
    def test_when_and_result_then_each_count(self):
        h = S.plan_result_html({"at": "2026-12-10T01:00:00", "rc": 0}, "7 changes planned in 2 libraries; "
                               "1 format delete", "<span class='pill p-ok'>current</span>")
        lis = re.findall(r"<li>(.*?)</li>", h)
        self.assertEqual(len(lis), 3, lis)
        self.assertRegex(lis[0], r"^Last plan <time[^>]*>[^<]*</time>: <b class=ok>ok</b> <span class='pill p-ok'>"
                                 r"current</span>\Z")
        self.assertEqual(lis[1:], ["7 changes planned in 2 libraries.", "1 format delete."])

    def test_a_failed_plan_keeps_its_line(self):
        h = S.plan_result_html({"at": "2026-12-10T01:00:00", "rc": 2, "summary": "plan failed: radarr: HTTP 401"},
                               busy=True)
        self.assertIn("Previous plan", h)
        self.assertIn("<b class=bad>failed</b></li><li>", h)
        self.assertIn("HTTP 401", h)


class ConfirmCountsNames(unittest.TestCase):
    def test_renamed_and_updated_each_a_line_of_chips(self):
        h = S.apply_confirm_counts([{"instance": "radarr", "changes": 3, "summary": {"updated": 1, "adopted": 1},
                                     "renamed_names": ["A → B"], "updated_names": [f"F{i}" for i in range(8)]}])
        self.assertTrue(h.startswith("<div class=sc><ul class='sc-facts plancounts'><li><b>radarr</b>: 1 format renamed, "
                                     "1 format updated<div class=sc-names>Renamed: "), h)
        self.assertEqual(h.count("class=sc-names"), 2)
        self.assertIn("<span class=chip>and 2 more</span>", h)
        self.assertNotIn(". Updated:", h)


class StatusRowLines(unittest.TestCase):
    def test_same_cause_says_each_thing_on_its_line(self):
        h = S._same_cause_html("radarr: HTTP 401 Unauthorized", ["audit", "verify"])
        tail = h[h.index("<span class='fixline mut'>Failed:"):]
        self.assertEqual(tail.count("<span class='fixline mut'>"), 3 if "Fix the cause first" in tail else 2)
        self.assertIn("Each one's Run again is on <a href='/system/tasks'>Tasks</a>.</span>", tail)

    def test_also_failing_two_lines(self):
        h = S._also_failing([{"key": "verify failed"}])
        self.assertEqual(h, "<span class='fixline mut'>Config check failed because of it too.</span>"
                            "<span class='fixline mut'>Check again runs them again.</span>")

    def test_restore_note_as_lines_says_the_same_words(self):
        for after in (True, False):
            plain = S.restore_config_note(["instances-x.json"], after)
            lines = S.restore_config_note(["instances-x.json"], after, lines=True)
            self.assertEqual(lines.count("<span class=fixline>"), 3)
            self.assertEqual(re.sub(r"</span><span class=fixline>", " ", lines)[len("<span class=fixline>"):-7], plain)


class FlashLines(unittest.TestCase):
    def test_a_note_with_line_breaks_is_one_paragraph_a_line(self):
        h = S.flash_html("Rolled back to x.\nThe config it replaced is y; roll back to that one to undo.")
        self.assertIn("<p>Rolled back to x.</p><p>The config it replaced is y; roll back to that one to undo.</p>", h)
        self.assertIn("<section class=ok id=msg role=status tabindex=-1><p>One line &lt;b&gt;</p></section>",
                      S.flash_html("One line <b>"))


class UpgradeSpaceLines(unittest.TestCase):
    def test_saved_grew_and_each_window_apart(self):
        sp = {"7": {"sized": 3, "saved": 5_000_000_000, "grew": 1, "grew_bytes": 1e9},
              "30": {"sized": 5, "saved": -2_000_000_000, "grew": 2, "grew_bytes": 3e9}}
        h = S.upgrade_space_html({"space": sp}, "radarr")
        self.assertEqual(h.count("<p>"), 2)
        self.assertEqual(h.count("<p class=mut>"), 2)
        self.assertNotIn(". Replacements", h)


if __name__ == "__main__":
    unittest.main()
