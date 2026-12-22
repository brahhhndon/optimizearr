"""1.0.8 test review M14: page helpers that only ever ran inside a whole page: Looping titles' Was / Now pair, verdict
and signed score change (1.0.9 item 10), the steps said once, a journal row's title, the Keys row's buttons, an Activity run's result words,
the new-group estimate check, Changes' profiles note and the legacy-label "no button" sentence. Each on odd input:
nothing raises, nothing is echoed unescaped. Offline."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class Chain(unittest.TestCase):
    FULL = {"date": "2026-12-10T00:00:00", "tier": "LQ", "score": 1950, "change": "down", "old_tier": "no rank",
            "old_score": 2000, "old": "/a/b/old<x>.mkv"}

    def test_the_pair_names_both_scores_the_change_and_only_the_file_name_escaped(self):
        h = S.loop_pair_html(self.FULL)
        self.assertIn("<span class=wnl>Before</span>", h)                     # 1.1.2 (R04-3): Before / Now everywhere
        self.assertIn("<b class=wnsc>2,000</b>", h)
        self.assertIn("<b class=wnsc>1,950</b>", h)
        self.assertIn(">−50</span>", h)                                       # the change, signed
        self.assertIn("old&lt;x&gt;.<wbr>mkv", h)
        self.assertNotIn("/a/b", h)                                           # the folder is never shown
        self.assertNotIn("<x>", h)

    def test_each_direction_has_its_signed_number_and_an_unknown_one_a_question_mark(self):
        for change, sc, mark in (("down", 1950, "−50"), ("up", 2500, "+500"), ("same", 2000, "±0")):
            self.assertIn(mark, S.score_change_html(dict(self.FULL, change=change, score=sc)), change)
        self.assertIn(">?</b>", S.score_change_html(dict(self.FULL, change="?", old_score=None)))
        self.assertIn(">new</span>", S.score_change_html({"change": "new", "score": 5}))
        self.assertEqual(S.score_change_html({"score": 5}), "")
        self.assertEqual(S.score_change_html(None), "")

    def test_odd_values_never_raise(self):
        for c in (None, 5, "x", [], {}, {"score": "x", "old_score": None, "old": "a.mkv"}, {"score": True},
                  {"date": "garbage", "tier": "<b>"}, {"old_score": "?", "old_tier": ""}):
            h = S.loop_pair_html(c)
            self.assertIsInstance(h, str)
            self.assertNotIn("<b>", h)
            self.assertIsInstance(S.loop_verdict(["<b>"], c), str)
            self.assertNotIn("<b>", S.loop_verdict(["<b>"], c))
        self.assertEqual(S.loop_pair_html(None), "")
        self.assertEqual(S.loop_pair_html(5), "")

    def test_the_verdict_says_the_kind_in_plain_words(self):
        self.assertIn("lower-scoring copy", S.loop_verdict(["score went down"], self.FULL))
        self.assertIn("x265 by x264", S.loop_verdict(["score went down", "x265 replaced by x264"], self.FULL))
        self.assertIn("Going back and forth: imported 3 times", S.loop_verdict(["imported 3 times in 30 days"], {}))
        self.assertTrue(S.loop_verdict(["score went down"], dict(self.FULL, legacy=True)).startswith("Probably fine"))
        self.assertEqual(S.loop_kind(["imported 3 times"], dict(self.FULL, legacy=True)), "loop")   # a loop stays one

    def test_the_row_item_fills_the_first_button_unless_a_legacy_label(self):
        row = {"detail": "score went down", "library": "radarr", "chain": dict(self.FULL, release="new.x264-GRP"),
               "acts": [{"do": "releases", "label": "Interactive Search"}]}
        i, h = S.loop_row_item(row)
        self.assertEqual(i["detail"], "")
        self.assertTrue(i["acts"][0]["pri"])
        self.assertNotIn("pri", row["acts"][0])                              # the row itself is left alone
        self.assertIn("class=wasnow", h)
        self.assertIn("Explain both", h)
        i, h = S.loop_row_item(dict(row, chain=dict(self.FULL, legacy=True)))
        self.assertNotIn("pri", i["acts"][0])
        self.assertIn("Probably fine", h)
        self.assertEqual(S.loop_row_item({"detail": "x"}), ({"detail": "x"}, ""))

    def test_the_looping_search_is_the_quiet_row_primary(self):
        # one_primary makes every row's pri a rowpri; 1.0.9 review (M9): a Looping row's stays that quiet style too
        self.assertNotIn("table.fixt tr:has(div.lrow) button.pri.rowpri{background:var(--pri);", S.CSS)
        # and Upgrades' list around the red-barred cards has no amber frame
        src = _testenv.getsource(S)
        self.assertNotIn("<section id=needs class=warn>", src)

    def test_one_explain_per_title(self):
        it = {"chain": [{"release": "a"}, {"release": "b"}, {"release": "c"}]}
        self.assertIn("Explain the 4 releases", S.loop_explain_link(it, {"old": "old.mkv"}, "radarr"))
        self.assertIn("Explain both", S.loop_explain_link({"chain": [{"release": "a"}]}, {"old": "o"}))
        self.assertIn(">Explain</a>", S.loop_explain_link({"chain": [{"release": "a"}]}, {}))
        self.assertEqual(S.loop_explain_link({}, {}), "")

    def test_chain_replaced_legacy(self):
        for c, want in (({"old": "LEGACY265"}, True), ({"old_tier": "LEGACY264HQ"}, True), ({"old": "Edge2020"}, False),
                        ({"old_tier": "no rank"}, False), ({}, False), (None, False), (5, False), ("LEGACY264", False)):
            self.assertIs(S.chain_replaced_legacy(c), want, c)

    def test_steps_are_said_once_in_the_first_rows_words_and_junk_is_skipped(self):
        rows = [{"steps": [("A", "/a", ": one")]}, {"steps": [("A", "/a2", ": two"), None, [], "s", 5]},
                {"steps": None}, {}]
        self.assertEqual(S.loop_steps_once(rows), [("A", "/a", ": one")])
        self.assertEqual(S.loop_steps_once([]), [])

    def test_the_keep_profile_step_names_every_library_once(self):
        step = ("Settings → Libraries", "/settings?tab=libraries", ": x")
        rows = [{"library": f"lib{i}", "steps": [step]} for i in (1, 2, 2, 3)]
        out = S.loop_steps_once(rows)
        self.assertEqual(len(out), 1)
        self.assertIn("lib1, lib2, lib3", out[0][2])
        many = [{"library": f"l{i}", "steps": [step]} for i in range(9)]
        self.assertIn("and 3 more", S.loop_steps_once(many)[0][2])


class JournalTitle(unittest.TestCase):
    def test_title_then_body_name_else_empty(self):
        self.assertEqual(S.journal_row_title({"title": "  Film  "}), "Film")
        self.assertEqual(S.journal_row_title({"body": {"name": "Prof"}}), "Prof")
        self.assertEqual(S.journal_row_title({"title": "A", "body": {"name": "B"}}), "A")
        for r in ({}, {"title": 5}, {"title": None}, {"body": 5}, {"body": {"name": 5}}, {"body": []}):
            self.assertEqual(S.journal_row_title(r), "", r)

    def test_it_is_cut_and_never_a_key(self):
        self.assertEqual(len(S.journal_row_title({"title": "x" * 500})), 200)
        t = S.journal_row_title({"title": "apikey=abcdef0123456789abcdef0123456789"})
        self.assertNotIn("abcdef0123456789abcdef0123456789", t)


class KeyRows(unittest.TestCase):
    R = {"env": "RADARR_API_KEY", "state": "saved", "kind": "radarr"}

    def test_buttons_follow_the_state(self):
        self.assertEqual(S.key_row_test({"state": "missing", "env": "X"}), "")
        self.assertEqual(S.key_row_test({}), "")
        self.assertIn(">Test</button>", S.key_row_test(self.R))
        self.assertIn(">Test</button>", S.key_row_test(dict(self.R, state="env")))
        self.assertEqual(S.key_row_remove(dict(self.R, state="env")), "")                # set in the container: no Remove
        self.assertEqual(S.key_row_remove({"state": "missing"}), "")
        self.assertIn(">Remove…</button>", S.key_row_remove(self.R))
        self.assertIn(">Remove…</button>", S.key_row_remove(dict(self.R, state="moved")))

    def test_every_key_button_posts_only_the_variable_name(self):
        for fn in (S.key_row_test, S.key_row_remove):
            h = fn(self.R)
            self.assertIn("name='env' value='RADARR_API_KEY'", h)
            self.assertEqual(h.count("<input"), 1)                                       # nothing else rides along
            self.assertNotIn("value='http", h)

    def test_the_field_is_a_password_box_that_never_holds_the_value(self):
        h = S.key_row_acts(dict(self.R, state="missing"))
        self.assertIn("type=password", h)
        self.assertIn("autocomplete=off", h)
        self.assertNotIn("value=''", h.replace("name=env value='RADARR_API_KEY'", ""))
        self.assertIn("Save and test", h)
        env = S.key_row_acts(dict(self.R, state="env"))
        self.assertNotIn("type=password", env)                                          # a container key is not edited here
        self.assertIn("Test", env)

    def test_split_keeps_only_the_field(self):
        h = S.key_row_acts(dict(self.R, state="missing"), split=True)
        self.assertIn("type=password", h)
        self.assertNotIn(">Test<", h)
        self.assertNotIn("Remove", h)
        self.assertEqual(S.key_row_acts(dict(self.R, state="env"), split=True), "")

    def test_an_env_name_with_markup_is_escaped(self):
        h = S.key_row_acts({"env": "A'><img src=x>", "state": "saved", "kind": "radarr"})
        self.assertNotIn("<img", h)


class RunResult(unittest.TestCase):
    def test_all_ok(self):
        h = S.history_run_result([{"result": "ok"}, {"result": "ok"}])
        self.assertIn("OK", h)
        self.assertIn("all of them", h)

    def test_counts_by_kind_and_the_ok_remainder(self):
        h = S.history_run_result([{"result": "error (HTTP 500)"}, {"result": "ok"}, {"result": "attempt only"},
                                  {"result": "unknown"}, {"result": "error"}])
        self.assertIn("2 failed", h)
        self.assertIn("1 without an answer", h)
        self.assertIn("1 attempt only", h)
        self.assertIn("1 OK", h)
        self.assertNotIn("all of them", h)

    def test_odd_input(self):
        for es in ([{}], [{"result": None}], [{"result": 5}], [{"result": "<b>weird</b>"}]):
            h = S.history_run_result(es)
            self.assertIsInstance(h, str)
            self.assertNotIn("<b>", h)


class NewGroupEstimate(unittest.TestCase):
    def test_checked(self):
        ok = {"estimate": {"basis": "3 grabs", "tier": "mid"}}
        self.assertEqual(S.new_group_estimate("ZZNEW", ok), ok["estimate"])
        self.assertEqual(S.new_group_estimate("ZZNEW", {"estimate": {"basis": "x", "tier": None}})["basis"], "x")
        for d in (None, {}, [], "x", {"estimate": None}, {"estimate": []}, {"estimate": {"basis": 5}},
                  {"estimate": {"tier": "mid"}}, {"estimate": {"basis": "x", "tier": "not-a-rank"}},
                  {"estimate": {"basis": "x", "tier": ["mid"]}}):
            try:
                self.assertIsNone(S.new_group_estimate("ZZNEW", d), d)
            except TypeError:
                self.fail(f"raised on {d!r}")                                              # an odd report is never a crash

    def test_a_group_a_rank_holds_has_no_estimate(self):
        self.assertIsNone(S.new_group_estimate("Edge2020", {"estimate": {"basis": "x", "tier": "mid"}}))
        for g in (None, 5, "", ["x"]):
            S.new_group_estimate(g, {"estimate": {"basis": "x", "tier": "mid"}})


class ProfilesNote(unittest.TestCase):
    def test_empty_and_odd(self):
        for cs in (None, {}, [], {"profiles": None}, {"profiles": 5}, {"profiles": {}}, {"profiles": {"n": "x"}}):
            self.assertEqual(S.changes_profiles_note(cs), "", cs)

    def test_a_newer_plan_says_to_check_profiles_again(self):
        cs = {"profiles": {"n": 5, "libs": 2, "at": "2026-12-16T01:00:00",
                           "plan": {"at": "2026-12-16T02:00:00", "nothing": True}}}
        h = S.changes_profiles_note(cs)
        self.assertIn("id=profiles-vs-plan", h)
        self.assertIn("Profiles match your config (checked by the plan", h)     # R2-D (S10-13): one sentence


class NoButton(unittest.TestCase):
    def test_sentence(self):
        self.assertIn("button here: a Read only library.", S.replabel_no_button("a Read only library"))
        self.assertIn("this library is not changed here", S.replabel_no_button(None))
        self.assertTrue(S.replabel_no_button("x").startswith(" No Let the upgrade search replace…"))


if __name__ == "__main__":
    unittest.main()
