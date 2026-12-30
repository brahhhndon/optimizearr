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
from _csscheck import sentence  # noqa: E402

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
        self.assertIn("<div class=sc-block id=look>", S.apps_summary_html([("i-x", "x: 1 warning")], {"instances": {}}))


class ApplyStateNextSteps(unittest.TestCase):
    """item 17: what to do after an Apply that failed or whose check found something, each its own block"""

    def test_failed_apply_reads_then_undo_apart(self):
        h = S.render_apply_state({"at": "2026-12-10T10:05:00", "rc": 1, "verify_rc": 1,
                                  "verify_summary": "VERIFY FAILED - x. Why: y", "summary": "STOPPED on lib-a: HTTP 400"})
        self.assertNotIn("fixline", h)
        card = h[:h.index("<details")]
        self.assertIn("<div class=sc-block><p>Read what Apply printed below, then the <a href='/system/logs?job=verify"
                      "&amp;level=error'>config check log</a>.</p></div><p class=sc-quiet>To put an app back as it was, "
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
                            r"instances-x\.json <time[^>]*>[^<]*</time>\)\.</p><p>Run plan to see where Radarr and Sonarr and "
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
        tail = h[h.index("<span class='fixline mut vnames'>Failed:"):]
        # 1.0.10: the jobs as chips on their own line, then one line each
        self.assertIn("Failed: <span class=chip>", tail)
        self.assertEqual(tail.count("<span class='fixline mut'>"), 2 if "Fix the cause first" in tail else 1)
        self.assertIn("Each one's Run again is on <a href='/system/tasks'>Tasks</a>.</span>", tail)

    def test_also_failing_two_lines(self):
        h = S._also_failing([{"key": "verify failed"}])
        self.assertEqual(h, "<span class='fixline mut vnames'>Failed because of it too: <span class=chip>Config check"
                            "</span></span><span class='fixline mut'>Check apps again runs them again.</span>")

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
        # saved, grew, then the link to the files that grew on its own line (1.0.10, 32)
        self.assertEqual(h.count("<p>"), 3)
        self.assertIn("<p><a href='/upgrades?show=grew&amp;lib=radarr#titles'>See the files that grew →</a></p>", h)
        self.assertEqual(h.count("<p class=mut>"), 2)
        self.assertNotIn(". Replacements", h)


class TasksTally(unittest.TestCase):
    """the Tasks tally: "N jobs on", then one state a line naming its jobs, linked to the filter that shows them"""

    def test_one_state_a_line_with_names_and_filter_links(self):
        jobs = {"audit": {"enabled": True, "rc": 1, "summary": "boom", "fails": 1},
                "verify": {"enabled": True, "rc": 1, "summary": "boom", "fails": 1},
                "fleet": {"enabled": True, "rc": 0, "summary": "ok"},
                "posters": {"enabled": True}}
        h = sentence(S.render_jobs(jobs, None, log_links=True))
        m = re.search(r"<div class='sc jtally'><p class=mut data-count-on='4'>4 jobs on</p>"
                      r"<details class=tcounts><summary>How they went</summary><ul class='sc-facts mut'>(.*?)</ul></details></div>", h)
        lis = re.findall(r"<li>(.*?)</li>", m.group(1))
        self.assertEqual(lis[0], "2 failing: " + S.job_label("audit")[0] + ", " + S.job_label("verify")[0]
                         + ". <a href='/system/tasks?show=failed'>Show them</a>")
        self.assertEqual(lis[1:], ["1 OK", "1 not run yet"])
        # E34: what "jobs on", All, Writers, Off and the Run all number count, in the fold under the tally
        for words in ("Jobs on: the jobs that run on their schedule. All counts every job, on or off.",
                      "Writers: the jobs that can change something.", "so its number is smaller"):
            self.assertIn(words, h)

    def test_names_stop_at_the_cap_and_a_state_with_no_filter_is_not_linked(self):
        on = [(0, i, f"j{i}", {}, "held", "") for i in range(10)]
        lines = [sentence(x) for x in S.tasks_tally_lines(on, {"held": 10})]
        self.assertEqual(lines, ["10 held: j0, j1, j2, j3, j4, j5, j6, j7 and 2 more"])
        one = [sentence(x) for x in S.tasks_tally_lines([(0, 0, "x", {}, "findings", "")], {"findings": 1})]
        self.assertEqual(one, ["1 with findings: x. <a href='/system/tasks?show=findings'>Show it</a>"])
        self.assertEqual(S.tasks_tally_lines([], {}), [])


class RemainingRunOnLines(unittest.TestCase):
    """1.0.9: the last packed lines, one fact a line (the words unchanged)"""

    def test_apply_failed_is_three_red_card_lines(self):
        ap = {"at": "2026-12-08T03:00:00", "rc": 1, "summary": "APPLY FAILED: radarr: PUT /customformat/12: HTTP 500"}
        h = S.apply_failed_html(ap)
        self.assertEqual(h.count("<p>"), 3)
        self.assertIn("</p><p>What was changed before the error is still in Radarr.</p><p>Read the log in Radarr", h)
        joined = re.sub(r"<[^>]+>", "", h.replace("</p><p>", " "))
        self.assertIn(S.apply_failed_words(ap)[0].split(": ", 1)[1], joined)

    def test_confirm_lists_untouched_libraries_as_chips(self):
        cfg = {"instances": {"radarr": {"mode": "tiered"}, "radarr-4k": {"mode": "protect"},
                             "sonarr": {"mode": "addon"}}}
        h = S.apply_confirm_text({"plan": ""}, {"libraries": [{"instance": "radarr", "changes": 1}]}, cfg)
        self.assertIn("<p><b>Nothing to change:</b></p><ul class=sc-chips><li><span class=chip>sonarr (", h)
        self.assertIn("<p><b>Read only, never changed:</b></p>" + S.sc_chips(["radarr-4k"]), h)

    def test_status_apply_failed_row_two_lines_and_each_found_thing(self):
        lis = S.status_lists({"apply_failed": "POST-APPLY CHECKS FAILED: - lib-a: one; - lib-b: two", "jobs": {}})[0]
        row = lis[0]
        self.assertIn("found 2 things:</span><span class=fixline>lib-a: one.</span><span class=fixline>lib-b: two."
                      "</span>", row)
        self.assertIn("<code>POST-APPLY CHECKS FAILED: - lib-a: one; - lib-b: two</code>", row)
        self.assertIn("<span class=fixline>Some changes may have gone through and others not.</span>"
                      "<span class=fixline>Run plan again: it lists what is still different.</span>", row)

    def test_restore_confirm_uses_the_lines_form(self):
        src = _testenv.service_source()
        rx = r"<p class='warn rcnote'>\" \+ restore_config_note\(.{0,240}?lines=True\)"
        self.assertRegex(src, re.compile(rx, re.S))

    def test_upgrades_window_splits_upgrades_and_other_replacements(self):
        sp = {"7": {"sized": 3, "saved": 5e9, "up": {"sized": 2, "saved": 4e9}, "other": {"sized": 1, "saved": 1e9}}}
        h = S.upgrade_space_html({"space": sp}, "radarr")
        self.assertIn("<p class=mut>7 days:<span class=fixline>2 upgrades saved 4.0 GB.</span><span class=fixline>"
                      "1 other replacement (a lower, the same or an unknown score) saved 1.0 GB.</span></p>", h)
        self.assertNotIn("; ", h)

    def test_whatif_files_and_grabs_apart(self):
        r = {"moves": [], "files_at": None, "grabs_at": None, "notes": [], "instances": {"radarr": {
            "files": [], "grabs": [], "counts": {"files_up": 1, "files_down": 0, "files_checked": 3, "grabs_up": 0,
                                                 "grabs_down": 0, "grabs_checked": 2}}}}
        h = S.render_whatif(r, ["qxr", "none"], "Zed", "qxr")
        self.assertRegex(h, r"involving the group<span class=fixline>Grabs: .* of 2</span></p>")
        self.assertNotIn(" · Grabs", h)

    def test_queue_notes_each_a_line(self):
        rep = {"at": "x", "applied": False, "settings": {}, "safety_stop": [], "rows": [
            {"instance": "radarr", "queue_id": 1, "downloadId": "D1", "title": "Some Movie", "release": "r",
             "category": "unpacking", "detail": "waiting to unpack", "strikes": 1, "act": False, "waiting": "",
             "unpack_waited": "waited 25 h to be unpacked", "score_gap": "the file scores 3, the release scored 9"}]}
        h = S.render_queue(S.clean_report("queue", rep), None, "cmd")
        self.assertIn("<div class='mut qnote'>the file scores 3, the release scored 9</div>"
                      "<div class='mut qnote'>waited 25 h to be unpacked</div>", h)
        self.assertNotIn("unpack · ", h)

    def test_title_facts_one_a_line(self):
        res = {"instance": "radarr", "id": 5, "app": "radarr", "title": "OakTree", "size": 2e9, "files_total": 1,
               "files": [{"id": 1, "score": 10}], "cutoff": "Bluray-1080p", "upgrades": False}
        h = S.render_title(res, {}, [], {"radarr": {"app": "radarr"}}, {})
        m = re.search(r"<p class=tfacts>(.*?)</p>", h)
        self.assertEqual(m.group(1).split("<br>")[0], S.size_text(2e9) + " on disk · 1 file")
        # 1.1.1: upgrades off (a Keep copy) has no goal line, only "Upgrades off"
        self.assertNotIn("Upgrade until", m.group(1))
        self.assertEqual(m.group(1).split("<br>")[-1], "Upgrades off")

    def test_cloudflare_stats_one_fact_a_line(self):
        src = _testenv.service_source()
        self.assertIn("<ul class='sc-facts cfstats'><li>Cookie hit rate", src)
        self.assertIn("<span class=fixline>Is the cache container running?</span><span class=fixline>The Apps check",
                      src.replace('"\n                        "', ""))


if __name__ == "__main__":
    unittest.main()
