"""Round 4 screenshot review, words (section D1-D5): "; " joins split, one name for one thing, Radarr/Sonarr for "the
arr", long or dense texts shortened, jargon in the Activity and Ranks tables. Offline, made-up names."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def text(h):
    import re
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(h))).strip()


class SplitJoins(unittest.TestCase):
    def test_settings_intros_are_lines(self):
        for tab in ("schedule", "rules", "general"):
            h = S.settings_tab_lead(tab)
            self.assertIn("<span class=ln>", h)
            self.assertNotIn("; ", text(h))
        self.assertIn("Choose the theme and how Optimizearr finds your apps.", S.settings_tab_lead("general"))
        self.assertNotIn("Theme, how Optimizearr", S.settings_tab_lead("general"))

    def test_organize_cutoff_row_says_two_sentences(self):
        c = {"arr": 4800, "apply": 2200, "differs": True, "read": True, "profiles": ["HD"], "files": 10, "below": 4,
             "below_after": 6}
        h = text(S._org_cut_row(c))
        self.assertIn("Radarr/Sonarr has 4,800 today. The next Apply sets 2,200.", h)
        self.assertIn("With the staged changes applied: 6.", h)
        self.assertNotIn("; ", h)

    def test_profile_language_note(self):
        self.assertIn('" → Any on Apply"', _testenv.service_source())
        self.assertNotIn("; Apply sets Any", _testenv.service_source())

    def test_turn_on_note_is_two_sentences(self):
        h = text(S.turn_on_off_html(2))
        self.assertIn("until the 2 staged changes on Changes to apply are applied or discarded.", h)
        self.assertIn("Settings → Schedule works as usual.", h)
        self.assertNotIn(";", h)
        self.assertIn("is applied or discarded", text(S.turn_on_off_html(1)))

    def test_queue_meaning_is_sentences(self):
        s = _testenv.service_source()
        self.assertIn('split("; ")', s)
        self.assertIn('re.sub(r"\\bthe arr\\b", "Radarr/Sonarr", what)', s)

    def test_to_fix_headline_has_no_semicolon(self):
        areas = S.FIX_TABS["problems"][1]
        h = text(S.fix_tab_lead("problems", {"problem": 9, "queue": 4}, areas, split=(9, 7)))
        self.assertIn("Broken now comes first, as on Status .", h)       # 1.1.2 (F1-11): the count only
        self.assertNotIn(";", h)


class OneName(unittest.TestCase):
    def test_downloads_that_need_you(self):
        self.assertEqual(S.FIX_AREAS["queue"], "Downloads that need you")
        self.assertEqual(S.FIX_AREAS["drift"], "Edits in Radarr or Sonarr")

    def test_wizard_map_title_is_short(self):
        self.assertEqual(S.SETUP_MAP_WORDS, "Your formats and the ladder")

    def test_leaving_soon_one_year(self):
        self.assertEqual(S.ls_last_words(365), "1 year")
        self.assertEqual(S.ls_last_words(730), "2 years")
        self.assertIn("Added in the last <b>1 year</b>", S.ls_rule_line("min_age_days", 365))

    def test_no_developer_words(self):
        self.assertNotIn("fleet", dict(S.GLOSSARY)["Apps"])
        self.assertIn("Advanced: other web addresses for this page", S.render_config_tab("general", {}, "password"))


class RadarrSonarr(unittest.TestCase):
    def test_status_plan_line(self):
        s = _testenv.service_source()
        self.assertIn("The plan shows what each change would do in Radarr/Sonarr.", s)
        self.assertIn("Check for edits in Radarr or Sonarr", s)
        self.assertIn("Read from Radarr/Sonarr {when_text", s)

    def test_wanted_note_one_fact_a_line(self):
        self.assertIn("<br>Titles not out yet are listed last, without Search now.", str(S.WANTED_MISSING_WORDS))
        self.assertNotIn("folded", str(S.WANTED_MISSING_WORDS))


class Shorter(unittest.TestCase):
    def test_own_room_leads_with_the_verdict(self):
        h = S.own_room_html({"room": 20, "used": 3850, "left": -3830, "plan": True,
                             "formats": [{"name": "A", "score": 3850, "from": "arr"}]})
        self.assertIn("<b><span class='pill p-warn'>3,830 points over</span> the room for your own formats.</b>", h)
        self.assertIn("Used: 3,850 points", h)
        self.assertLess(h.index("points over"), h.index("Room for your own formats:"))
        self.assertIn("only in Radarr/Sonarr", h)

    def test_apply_steps_and_changes_words(self):
        self.assertNotIn("read-back", " ".join(S.APPLY_STEPS))
        self.assertIn("check what was written", S.APPLY_STEPS)
        s = _testenv.service_source()
        self.assertIn('[f"{took} renamed"]', s)
        self.assertNotIn("of its own renamed in", s)

    def test_indexer_words(self):
        s = _testenv.service_source()
        self.assertIn("queries (including RSS)", s)
        self.assertNotIn("Try it last", s)
        self.assertIn("suggested priority change", s)

    def test_mis_scored_rename_note_is_lines(self):
        s = _testenv.service_source()
        self.assertIn("<span class=ln>Renaming fixes {these}.</span>", s)     # review 8 (9): "this one" for one

    def test_organize_says_this_tool(self):
        self.assertNotIn("this version's ranks", _testenv.service_source())


class PlainWords(unittest.TestCase):
    def test_activity_type_column(self):
        self.assertEqual(S.HISTORY_TYPE_WORDS["write"], "change")
        e = {"at": "2026-12-01T10:00:00", "kind": "write", "result": "ok", "what": "x"}
        h = S.history_row_html(e, __import__("datetime").datetime(2026, 12, 2), {})
        self.assertIn("<td>change</td>", h)
        self.assertNotIn("<td>write</td>", h)

    def test_ranks_legend_explains_zero_and_no_sample(self):
        s = _testenv.service_source()
        self.assertIn("A bold 0 means no points there.", s)
        self.assertIn("“No sample” means the tool has no example release name for that format.", s)


if __name__ == "__main__":
    unittest.main()
