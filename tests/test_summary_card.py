"""1.0.9 items 5 and 7: one summary card pattern (a headline, each fact on its own line, the amber note apart,
names as chips, optional notes quiet, a quiet footer) for Applied and checked and the Apps summary"""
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


if __name__ == "__main__":
    unittest.main()
