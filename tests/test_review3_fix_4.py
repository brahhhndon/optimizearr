"""Round 3 screenshot review, words (section D): Profiles' top block, Setup's summary, second names, units, jargon,
long text, Changes' sentence, Activity's counts. Offline, made-up names."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def src(name):
    return _testenv.service_source() + _testenv.arrtool_source() if name == "all" else _testenv.service_source()


class Base(unittest.TestCase):
    """assertions that never print the whole source on a failure"""
    def assertIn(self, a, b, msg=None):
        if a not in b:
            self.fail(f"missing: {a[:120]!r}")

    def assertNotIn(self, a, b, msg=None):
        if a in b:
            self.fail(f"found: {a[:120]!r}")


class D1Profiles(Base):
    def test_no_fragments_and_the_counting_rule_is_one_sentence(self):
        s = src("service")
        self.assertNotIn("The button names it.", s)
        self.assertNotIn("They are in {plural(profs_n", s)
        self.assertIn("Everything else already matches.</span>", s)
        self.assertNotIn("Changes counts {plural(", s)          # review 4 (A1): the counting rule is gone


class D2Setup(Base):
    ST = {"checklist": [["page password", True, ""], ["config edited", False, "x"],
                        ["sweep enabled", False, "y"], ["x264 text required", False, "z"]],
          "setup_na": {"sweep enabled": "not here"}, "jobs": {}}

    def test_three_lines_and_no_step_number_in_the_summary(self):
        h = S.render_setup(self.ST)
        self.assertIn("<span class=ln>1 of 3 steps done.</span>", h)
        self.assertIn("<span class=ln>Next: <a", h)
        self.assertIn("<span class=ln>1 more step is not needed here (not in the 3).</span>", h)
        self.assertNotIn("Next: step", h)
        self.assertNotIn("?.", h)

    def test_the_alerts_step_says_optional_once(self):
        self.assertEqual(S.SETUP_STEPS["phone alerts"][0], "Get alerts on your phone")


class D4SecondNames(Base):
    def test_keep_it_fixed_everywhere(self):
        self.assertNotIn("Keep this fixed", src("all"))

    def test_wanted_says_checked(self):
        h = S.wanted_fresh_html("2026-12-18T10:00:00", "/wanted?fresh=1")
        self.assertIn("Checked ", h)
        self.assertNotIn(">Read ", h)

    def test_organize_kind_column_names_both_ranks_alike(self):
        self.assertEqual(S.ORGANIZE_KIND_WORDS["rank"], "x265 rank")
        self.assertEqual(S.ORGANIZE_KIND_WORDS["x264"], "x264 rank")


class D5D6Words(Base):
    def test_score_columns_say_points(self):
        s = src("service")
        self.assertIn('sort_th("score (points)"', s)
        self.assertIn('sort_th("Score change (points)"', s)
        self.assertIn("<th class=num>score (points)</th>", s)
        # 1.1.5: said over the Ladder's per-profile table
        self.assertIn("A bold score differs from Standard's. A bold 0 gives no points for that rank.", s)

    def test_last_night_not_overnight(self):
        self.assertIn(("overnight", "Last night"), S.HISTORY_KINDS)
        self.assertIn("Last night", S.TOOLBAR_LINK_HINTS)

    def test_trends_says_below_your_quality(self):
        # review 6 (F1-14): the quality cutoff by name, and Organize's score-cutoff count said apart
        self.assertIn("files still below the quality cutoff (Cutoff unmet in Radarr and Sonarr)", S.CUTOFF_UNMET_LINE)
        self.assertIn("The Ladder counts something else: files below a score cutoff.", S.CUTOFF_UNMET_LINE)

    def test_job_label_and_help_words(self):
        self.assertEqual(S.job_label("arr-settings")[0], "Radarr and Sonarr settings snapshot")
        s = src("service")
        self.assertNotIn("takes only renames", s)
        self.assertNotIn("they need the page's script", s)
        self.assertNotIn("From the scorecard", s)

    def test_about_time_uses_the_pages_date_form(self):
        self.assertEqual(S.about_time("2026-12-18T14:31:00"), "Dec 18 14:31")
        self.assertEqual(S.state_db_words({"ok": True, "wal": True, "fts": True}), "SQLite database (write-ahead log)")


class D7LongText(Base):
    def test_lane_off_and_status_difference_in_plain_words(self):
        self.assertEqual(S.SWEEP_LANE_OFF, "off until you set a daily limit")
        rep = {"at": "2026-12-18T06:00:00", "lanes": {"x264": {"per_day": 20, "today": 14}}}
        line = S.lanes_count_note(rep, rep["lanes"], {"sweep_day": {"searches": 22}})
        self.assertIn("Status says 22 searches: it counts searches in the 24 h before now, so the two can differ.", line)

    def test_schedule_intro_is_two_sentences(self):
        i = S.SETTINGS_TAB_LEAD["schedule"]
        self.assertIn("Jobs that only read are safe to leave on.", i)
        self.assertNotIn("; ", i)
        # live review (system-22): which jobs change things and that turning one on asks first is said once, in the
        # card under the one-line lead, never twice
        self.assertNotIn("asks first", i)
        h = S.render_config_tab("schedule", {"jobs": {}, "blocks": {}}, True)
        self.assertIn("torrent jobs under Downloads", h)
        self.assertEqual(h.count("asks first"), 1)


class D8D9(Base):
    def test_changes_sentence_reads_plainly(self):
        OWN = [{"name": "Mine", "to": "x265 SEV", "how": "renamed", "same": "differs", "diff": ["only yours: a"]}]
        h = S.own_replaced_html({"libraries": [{"instance": "lib-a", "own": OWN}]})
        self.assertNotIn("One it deletes is", h)
        self.assertIn("If the plan deletes one of yours, the tool's format takes its place.", h)

    def test_activity_tab_counts_are_the_rows_under_them(self):
        ev = [{"kind": "write", "journal": "j1", "at": "2026-12-18T10:00:00", "what": f"x{i}", "result": "ok"} for i in range(40)]
        ev.append({"kind": "write", "journal": "j2", "at": "2026-12-18T09:00:00", "what": "y", "result": "ok"})
        h = S.render_history(ev, "")
        self.assertNotIn("<span class=c>41</span>", h)
        self.assertIn("<span class=c>2</span>", h)


if __name__ == "__main__":
    unittest.main()
