"""Changes to apply at a glance (1.0.5): one answer at the top for each state, only the libraries that change, the
formats this tool didn't build as a calm optional list (recommended button first in every row, no ⚠, no amber),
what the plan holds back named with its fix, finished or empty steps folded to one line, and every form the page
posts still there with the same fields. Wording and layout only: no rule, gate or POST changed. Made-up names only.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402
import test_changes_summary as CS  # noqa: E402
import test_format_choices_clear as FC  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

PL = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
NONE_PD = {"libraries": [CS.lib("binhex-radarr", changes=0, created=0, adopted=0, updated=0, profiles=0),
                         CS.lib("binhex-sonarr", changes=0, created=0, adopted=0, updated=0, profiles=0)],
           "foreign": FC.SIX, "deletes": []}
HELD = ["2 overlay titles not found live (deleted or renamed): A Film (1999), B Film (1965)",
        "OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles, so no title leaves "
        "Efficient/Keep this run. Fix overlay.json (or run overlay-pin) and re-plan."]
GOOD_APPLY = {"at": "2026-12-10T09:50:00", "plan": "2026-12-10T09:45:00", "rc": 0, "verify_rc": 0, "by": "page",
              "backup": "pre-apply-20261210-095000", "verify_summary": "VERIFY PASSED"}


def render(**kw):
    return S.render_changes(changes_cs(**kw), CHOICES)


def top(h):
    return h[:h.index("<section id=staged")]


def answers(h):
    return re.findall(r"<h2 class='answer[^']*'[^>]*>(?:<span class=anstick aria-hidden=true>✓</span>)?(.*?)</h2>", top(h))


def nothing_page(notes=(), **kw):
    pd = dict(NONE_PD, libraries=[dict(NONE_PD["libraries"][0], notes=list(notes)), NONE_PD["libraries"][1]])
    return render(plan=dict(PL), plan_details=pd, simulate={"notes": [], "instances": {}}, apply_command="a", **kw)


def forms(h):
    """every form on the page as (action, its field names)"""
    out = set()
    for m in re.finditer(r"<form\b([^>]*)>(.*?)</form>", h, re.S):
        a = re.search(r"action='([^']*)'", m.group(1))
        out.add((a.group(1) if a else "?", tuple(sorted(set(re.findall(r"name='?([\w-]+)", m.group(2)))))))
    return out


class OneAnswer(unittest.TestCase):
    def test_each_state_has_one_answer_at_the_top(self):
        states = {
            "everything applied": (nothing_page(apply=dict(GOOD_APPLY)), S.NOTHING_TO_APPLY),
            "changes ready": (CS.page(), "Apply will make 52 changes in 2 libraries: review them, then press Apply."),
            "no plan yet": (render(), "No plan yet: run plan to see what Optimizearr would change in Radarr and "
                                      "Sonarr (only reads)."),
            "plan failed": (render(plan={"at": PL["at"], "rc": 1, "edits": []}),
                            "The last plan failed: read what it printed under 2. Plan, then run it again."),
            "plan running": (render(plan=dict(PL, running=True), plan_details=CS.PD),
                             f"Planning (only reads Radarr and Sonarr): {S.RELOADS_WHEN_DONE}."),
            "out of date": (render(plan=dict(PL, stale=True, config_moved=True), plan_details=CS.PD,
                                   apply_command="a"), "Plan is out of date: the settings changed after this plan. "
                                                       "Run plan again. Apply waits for a plan that holds them."),
            "apply running": (FC.page(apply={"running": True, "started": PL["at"]}),
                              f"Apply is running: {S.RELOADS_WHEN_DONE}.")}
        for name, (h, want) in states.items():
            with self.subTest(name):
                self.assertEqual(answers(h), [want])

    def test_after_a_good_apply_the_card_is_the_answer(self):
        h = CS.BeforeAndAfterApply().applied(("Fix the file names", "/naming"))
        self.assertEqual(answers(h), [])
        self.assertEqual(top(h).count("Applied and checked"), 1)

    def test_everything_applied_is_green_only_when_nothing_is_held(self):
        self.assertIn(f"<h2 class='answer ok'><span class=anstick aria-hidden=true>✓</span>{S.NOTHING_TO_APPLY}",
                      nothing_page())
        self.assertIn(f"<h2 class='answer plain'>{S.NOTHING_ELSE_TO_APPLY}</h2>", nothing_page(HELD))

    def test_at_most_one_line_under_the_answer(self):
        h = top(nothing_page(HELD))
        after = h[h.index("</h2>") + 5:]
        # 1.1.2 (S10-13, S01-1): "your own formats (not made by Optimizearr)", with the one Use all N on the line
        self.assertTrue(after.startswith("<div class=optline><p><a href='/changes?at=formats#formats'>6 of your own "
                                         "formats (not made by Optimizearr) to keep or stop scoring ↓</a>"), after[:200])
        self.assertIn("Use all 6 recommendations</button></form></div><div class=heldmoves", after)
        self.assertEqual(h.count("class=optline"), 1)


class OnlyWhatChanges(unittest.TestCase):
    def test_unchanged_libraries_are_not_rows(self):
        h = CS.page()
        tab = h[h.index("applytab"):]
        tab = tab[:tab.index("</table>")]
        self.assertIn("<b>binhex-radarr</b>", tab)
        self.assertNotIn("binhex-radarr-docs", tab)
        self.assertNotIn("nothing changes", tab)
        self.assertIn("Nothing changes in the other 1 managed library:</p>" + S.sc_chips(["binhex-radarr-docs"]), h)

    def test_no_table_when_nothing_changes(self):
        h = nothing_page()
        self.assertNotIn("class=applytab", h)
        self.assertNotIn("What Apply changes</h3>", h)
        self.assertNotIn("<button class=pri>Apply…", h)


class OptionalFormats(unittest.TestCase):
    def block(self, h):
        b = h[h.index("<div class=fmtblock id=formats>"):]
        return b[:b.index("</table>")]

    def test_the_buttons_keep_one_order_and_the_recommended_is_marked(self):
        """G1 S10: Keep | Stop scoring in every row (the columns line up); the recommended one is the bold button"""
        seven = FC.SIX + [{"instance": "lib-a", "name": "HD Bluray Tier 02", "profiles": [["1080p", 1650]],
                           "kind": "groups", "conds": ["release group Basalt"]}]
        h = FC.page(pd=dict(FC.SIXPD, foreign=seven))
        by = S.fmt_by_library({"foreign": seven})
        fs = [f for n in by for f in by[n]]                  # the rows' order: by library, as the plan lists them
        rows = re.findall(r"<tr id='fmt-[^']*'>(.*?)</tr>", h, re.S)
        self.assertEqual(len(rows), len(seven))
        recs = [S.fmt_recommend(f)[0] for f in fs]
        self.assertIn("keep", recs)
        self.assertIn("zero", recs)                          # both kinds, so the order is really checked
        for row, f, rec in zip(rows, fs, recs):
            with self.subTest(f["name"]):
                buttons = re.findall(r"<input type=hidden name='choice' value='(\w+)'><button class='([^']*)'", row)
                self.assertEqual([c for c, _ in buttons], ["keep", "zero"])
                self.assertEqual(dict(buttons)[rec], "small pri rowpri fkrec")      # the recommended one (quiet)
                self.assertEqual([cls for c, cls in buttons if c != rec], ["small"])
                self.assertNotIn("fkrecp", row)                            # no tag beside it any more

    def test_staged_rows_keep_the_order_and_mark_the_recommended_under_change(self):
        f = FC.SIX[0]
        rec = S.fmt_recommend(f)[0]
        h = FC.page([FC.keep(f["instance"], f["name"], "later" if rec != "later" else "keep")])
        row = h[h.index(f"<b>{f['name']}</b>"):]
        row = row[:row.index("</tr>")]
        buttons = re.findall(r"name='choice' value='(\w+)'><button class='([^']*)'", row)
        self.assertIn((rec, "small pri rowpri fkrec"), buttons)
        self.assertEqual([c for c, _ in buttons], [c for c in S.FMTKEEP_WORDS if c in dict(buttons)])

    def test_no_warning_marks_or_amber(self):
        for h in (FC.page(), nothing_page(HELD)):
            b = self.block(h)
            self.assertNotIn("⚠", b)
            self.assertNotIn("warn", b)
            self.assertNotIn("not decided: the plan leaves it", b)
        self.assertNotIn("Look at these first", FC.page())

    def test_says_once_that_leaving_them_is_safe(self):
        b = self.block(FC.page())
        self.assertEqual(b.count("Leaving them is safe:"), 1)
        self.assertIn("the plan keeps them as they are", b)

    def test_a_row_is_name_sentence_library_score_and_details(self):
        h = FC.page()
        row = h[h.index("<tr id='fmt-lib-c-0'>"):]
        row = row[:row.index("</tr>")]
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        self.assertEqual(len(cells), 4)
        self.assertIn("<b>PMTP - Islanders</b><span class=fkrec>It only applies to titles matching", cells[0])
        self.assertIn(">lib-c<", cells[1])
        self.assertIn("2,800", cells[2])
        self.assertNotIn("+2,800", cells[2])
        self.assertIn("<details class=fkdet><summary>Details</summary>", cells[0])
        self.assertLess(cells[0].index("<summary>Details</summary>"), cells[0].index("title matches Islanders"))

    def test_one_use_all_button(self):
        h = FC.page()
        self.assertEqual(h.count("name='all' value='recommended'"), 1)
        self.assertIn(">Use all 6 recommendations</button>", h)
        self.assertIn(">Use the recommendation</button>", S.fmt_bulk_button(None, 1))


class HeldBack(unittest.TestCase):
    def test_held_back_says_what_why_and_the_fix(self):
        h = top(nothing_page(HELD))
        held = h[h.index("<div class=heldmoves"):]
        # what, why and until when: a line each (1.0.10)
        self.assertIn("<span class=ln><b>binhex-radarr</b>: Moves out of Keep or Efficient are held back:</span>"
                      "<span class=ln>2 titles on its Keep / Efficient lists were not found in the library (deleted or "
                      "renamed): A Film (1999), B Film (1965).</span>", held)
        self.assertIn("<b>To fix it:</b>", held)
        self.assertIn("<a href='#plan'>run plan again</a>", held)
        self.assertNotIn("⚠", held)
        fold = held[held.index("<details class=hfold>"):]
        self.assertIn("<code>overlay.json</code>", fold)
        self.assertIn("python3 arrtool.py overlay-pin", fold)

    def test_a_library_fold_names_what_is_held(self):
        h = nothing_page(HELD)
        self.assertIn("<b>binhex-radarr</b> · no changes · held back: moves out of Keep or Efficient</summary>", h)
        self.assertNotIn("thing held back", h)

    def test_each_kind_has_a_short_name(self):
        for t, want in (("Moves out of Keep are held back: x.", "moves out of Keep"),
                        ("2 formats this tool doesn't use were left in place, because …", "2 unused formats not deleted"),
                        ("Left in place, because its conditions aren't …: A.", "a format of yours not deleted"),
                        ("HD-1080p is under the floor, so it was not raised.", "a size floor not raised"),
                        ("Something new the plan said: x", "something new the plan said")):
            self.assertEqual(S.held_short(t), want)


class Steps(unittest.TestCase):
    def test_finished_and_empty_steps_fold_to_one_line(self):
        h = nothing_page(apply=dict(GOOD_APPLY))
        self.assertIn("<section id=staged class='fold step stepfold st-past'><details><summary>", h)
        self.assertIn("<span class=stepsum>Nothing staged · Add a change</span>", h)
        self.assertIn("<section id=plan class='fold step stepfold st-done'><!--nofold--><details><summary>", h)
        self.assertRegex(h, r"<span class=stepsum>run <time[^>]*>[^<]*</time>, nothing to change</span>")
        self.assertIn("<section id=apply class='fold step stepfold st-done'><details><summary>", h)
        self.assertRegex(h, r"<span class=stepsum>applied <time[^>]*>[^<]*</time> and checked · Undo: <a "
                            r"href='/backups'>Undo an apply</a></span>")
        for sid in ("staged", "plan", "apply"):
            sec = h[h.index(f"<section id={sid}"):]
            sec = sec[:sec.index("</section>")]
            self.assertNotIn("<details open>", sec[:sec.index("<summary>") + 1])

    def test_the_printed_output_earlier_apply_and_read_only_stay_folded(self):
        ap = dict(GOOD_APPLY, log=["===== 2026-12-09 10:00:00 arrtool apply", "POST-APPLY CHECKS FAILED",
                                   "===== 2026-12-10 09:50:00 arrtool apply", "APPLY: done"])
        h = nothing_page(apply=ap, read_only=["binhex-radarr-4k", "binhex-sonarr-4k"])
        self.assertIn("<summary>What Apply printed, line by line (last 60)</summary>", h)
        self.assertIn("<details class=earlierapply><summary>An earlier Apply (failed)</summary>", h)
        self.assertIn("<details class='planlib rofold'><summary>2 Read only libraries left out</summary>", h)
        self.assertIn("<li><span class=chip>binhex-radarr-4k</span></li><li><span class=chip>binhex-sonarr-4k</span>"
                      "</li>", h)                           # the names as chips (1.0.10)
        # with a table at the top, its last line says how many are left out and links to the note
        h = CS.page(read_only=["binhex-radarr-4k", "binhex-sonarr-4k"])
        self.assertIn("<p class=mut>2 Read only libraries are left out: <a href='#readonly'>why ↓</a></p>", top(h))
        self.assertEqual(h.count("id=readonly"), 1)

    def test_steps_that_need_the_owner_stay_open(self):
        e = {"kind": "move", "group": "CleanTree", "tier": "t1"}
        cases = {"staged changes": (render(edits=[e], describe=["x"]), "staged"),
                 "changes to apply": (CS.page(), "plan"),
                 "out of date": (render(plan=dict(PL, stale=True, config_moved=True), plan_details=CS.PD,
                                        apply_command="a"), "plan"),
                 "failed apply": (nothing_page(apply=dict(GOOD_APPLY, rc=1, summary="STOP: boom")), "apply"),
                 "no plan yet": (render(), "plan"),
                 "plan failed": (render(plan={"at": PL["at"], "rc": 1, "edits": []}), "plan")}
        for name, (h, sid) in cases.items():
            with self.subTest(name):
                self.assertRegex(h, rf"<section id={sid} class='step [\w-]+'>")
                self.assertNotIn(f"<section id={sid} class='fold step", h)


class SameForms(unittest.TestCase):
    """the layout moved; what each button posts did not (the per-library Use the recommendations went: the page's
    one bulk button covers every library, and the endpoint still takes an instance, tested in
    test_format_choices_clear)"""
    # 1.1.2: a group's rank is staged on the Ladder only (Changes links there), so no /changes/move form here
    BASE = {("/changes/decision", ("enabled", "key")),
            ("/changes/plan", ()), ("/changes/score", ("instance", "key", "value")), ("/find", ("q",))}

    def test_every_form_with_its_fields(self):
        pd = dict(CS.PD, deletes=[{"instance": "binhex-radarr", "name": "Old", "why": "x", "scored": ["HD"]}])
        fc = {("/changes/format-choice", ("all",)), ("/changes/format-choice", ("choice", "instance", "name"))}
        staged = {("/changes/discard", ()), ("/changes/remove", ("digest", "index"))}   # overnight review 11: + digest
        cases = {
            "ready": (CS.page(), {("/changes/apply", ("plan",))} | fc),
            "six formats": (FC.page(), {("/changes/apply", ("plan",))} | fc),
            "choices staged after the plan": (FC.page([FC.keep("lib-c", "PMTP - Islanders")]), fc | staged),
            "other staged change": (FC.page([{"kind": "move", "group": "X", "tier": "t1"}]), fc | staged),
            "applied": (CS.BeforeAndAfterApply().applied(("Fix", "/naming")), set()),
            "format deletes": (S.render_changes(changes_cs(plan=dict(PL), plan_details=pd, simulate=CS.SIM,
                                                           apply_command="a"), CHOICES),
                               {("/changes/apply", ("ack", "plan"))} | fc),
            "no plan": (render(), set()),
            "plan failed": (render(plan={"at": PL["at"], "rc": 1, "edits": []}), set()),
            "no snapshot": (S.render_changes(changes_cs(plan=dict(PL), plan_details=dict(CS.PD, foreign=[]),
                                                        simulate=dict(CS.SIM, notes=["no snapshot yet: run audit"]),
                                                        apply_command="a"), CHOICES),
                            {("/changes/apply", ("plan",)), ("/changes/format-choice", ("choice", "instance", "name")),
                             ("/jobs/run", ("back", "job"))})}
        for name, (h, extra) in cases.items():
            with self.subTest(name):
                self.assertEqual(forms(h), self.BASE | extra)

    def test_no_script_and_every_answer_escaped(self):
        h = S.answer_html("<b>x</b> & y", "warn")
        self.assertIn("&lt;b&gt;x&lt;/b&gt; &amp; y", h)
        assert_scripts_ok(self, CS.page())


if __name__ == "__main__":
    unittest.main()
