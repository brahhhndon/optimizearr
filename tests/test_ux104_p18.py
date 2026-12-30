"""1.0.4 UX, package P18: Changes page and Profiles.

- 1.17: "What Apply printed" shows only the last run; an earlier run is its own closed fold, after it.
- 1.19: with 0 changes the Estimate is "what the upgrade search is looking for with today's scores"; plurals; upgrades off
  links Profiles; How much space? links its section; the small-sample paragraph is folded.
- 1.20: a plan's note lines are sentences; a library with notes says "no changes · 1 thing held back"; held-back
  Keep / Efficient moves are a warning at the top with where the lists are fixed.
- 1.21 / 1.F79: the top line is neutral while something below waits; the card names the next step, says "your
  settings file is updated", and never shows who or from where; "Nothing to apply" once.
- 1.F61: step 3 is ✓ when the last Apply passed its check and a newer plan finds nothing.
- 7.16: no ↑ Apply pointer while Apply is off (the refusal itself: test_ux104_p18_apply.py).
- 2.15: a format group's band spans the whole row on a wide screen.
- Profiles: 1.F13 / 7.6 Set by Optimizearr; 1.F12 language per profile and counted; 1.F54 Radarr's release profiles;
  1.F77 the min unit; 6.18 stop managing only when managed, a quality placeholder with current sizes; 2.F18 "not
  managed" once; 5.F10 Lidarr's About and toolbar."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def changes():
    st, h = get(DEMO.port, "/changes")
    assert st == 200, st
    return h


TWO_RUNS = ["", "===== 2026-12-13 10:00:00 arrtool apply plan-a.json", "backup written to /state/pre-apply-a",
            "  FAIL sonarr: score 'x265 SEV' reads 0, expected 4700", "POST-APPLY CHECKS FAILED",
            "restore with: python3 arrtool.py restore /state/pre-apply-a --apply --understood", "",
            "===== 2026-12-14 10:00:00 arrtool apply plan-b.json", "backup written to /state/pre-apply-b",
            "APPLY: done", "", "===== 2026-12-14 10:01:00 arrtool verify", "VERIFY PASSED"]


class ApplyLog(unittest.TestCase):
    """1.17"""

    def test_only_the_last_run_is_what_apply_printed(self):
        run, earlier = S.apply_log_runs(TWO_RUNS)
        self.assertEqual(run[0], "===== 2026-12-14 10:00:00 arrtool apply plan-b.json")
        self.assertIn("VERIFY PASSED", run)                       # the check after it stays with it
        self.assertIn("POST-APPLY CHECKS FAILED", earlier)
        self.assertEqual(S.apply_log_runs(TWO_RUNS[7:]), (TWO_RUNS[7:], []))
        self.assertEqual(S.apply_log_runs(["APPLY: done"]), (["APPLY: done"], []))

    def test_card_then_this_run_then_the_earlier_one_folded(self):
        ap = {"at": "2026-12-14T10:00:00", "rc": 0, "verify_rc": 0, "by": "password login, confirmed, 10.0.0.9",
              "summary": "APPLY: done", "log": TWO_RUNS}
        h = S.render_apply_state(ap)
        m = re.search(r"<summary>What Apply printed, line by line \(last 60\)</summary><pre>(.*?)</pre>", h, re.S)
        self.assertNotIn("FAILED", m.group(1))
        self.assertNotIn("restore with", m.group(1))
        self.assertIn("<summary>An earlier Apply (failed)</summary>", h)
        self.assertLess(h.index("Applied and checked"), h.index("restore with"))
        self.assertLess(h.index("What Apply printed"), h.index("An earlier Apply"))
        self.assertNotIn("10.0.0.9", h)                            # who and from where stay in the log
        self.assertNotIn("password login", h)

    def test_big_demo_folds_the_earlier_failed_run(self):
        h = changes()
        self.assertIn("<summary>An earlier Apply (failed)</summary>", h)
        pre = re.search(r"What Apply printed, line by line \(last 60\)</summary><pre>(.*?)</pre>", h, re.S).group(1)
        self.assertNotIn("POST-APPLY CHECKS FAILED", pre)
        self.assertNotIn("--understood", pre)


class Estimate(unittest.TestCase):
    """1.19"""

    SIM = {"files_at": None, "notes": [], "instances": {"radarr": {
        "files": 9, "mix": [], "ranked_x265": 2, "noup_files": 4,
        "lanes": {"x264": {"files": 1, "size_gb": 10.0, "est_saved_gb": None}}}}}

    def test_nothing_planned_says_todays_scores(self):
        h = S.render_simulate(self.SIM, nothing=True)
        self.assertIn("<b>Estimate</b>: what the upgrade search is looking for with today's scores, per library", h)
        self.assertIn("with the scores that are live now (this plan changes none of them)", h)
        self.assertNotIn("what this plan would do", h)
        self.assertIn("what this plan would do", S.render_simulate(self.SIM))

    def test_plural_links_and_fold(self):
        h = S.render_simulate(self.SIM)
        self.assertIn("1 x264 file could upgrade", h)
        self.assertNotIn("1 x264 files", h)
        self.assertIn("<a href='/profiles?lib=radarr#lib-radarr'>profiles with upgrades off</a>", h)
        self.assertIn("#how-much-space' target=_blank rel=noopener>How much space? ↗</a>", h)
        self.assertIn("<details class=planlib><summary>Why unknown?</summary>", h)

    def test_the_size_is_an_upper_limit(self):
        """1.3.0 (X10-2): most searches find nothing, so never "would upgrade, about 3.2 TB smaller\""""
        def head(files, saved, size):
            sim = {"instances": {"a": {"mix": [], "lanes": {"x264": {"files": files, "size_gb": size, "est_saved_gb": saved}}}}}
            return text(S.render_simulate(sim))
        self.assertIn("524 x264 files could upgrade. Up to about 3.2 TB smaller if each found a copy", head(524, 3200.0, 9000.0))
        self.assertIn("1 x264 file could upgrade. About 5.0 GB larger if it found a copy", head(1, -5.0, 9.0))
        self.assertIn("2 x264 files could upgrade. About the same size if each found a copy", head(2, 0.1, 9.0))

    def test_big_demo_title(self):
        self.assertIn("what the upgrade search is looking for with today's scores", text(changes()))


class PlanNotes(unittest.TestCase):
    """1.20"""

    def test_notes_become_sentences(self):
        items = S.plan_note_items([
            "2 overlay titles not found live (deleted or renamed): A Film (1999), B Film (1965)",
            "OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles, so no title leaves "
            "Efficient/Keep this run. Fix overlay.json (or run overlay-pin) and re-plan.",
            "not deleted (decisions.delete_unmanaged_formats is off): 1 format(s) the tool doesn't use: 'Old One'",
            "kept (keep_formats): 'Mine'", "Read only: no changes planned", "!! something odd"])
        self.assertEqual([k for k, _ in items], ["held", "held", "info", "warn"])
        self.assertTrue(items[0][1].startswith("Moves out of Keep or Efficient are held back: 2 titles on its Keep / "
                                               "Efficient lists were not found in the library (deleted or renamed): "
                                               "A Film (1999), B Film (1965)."))
        self.assertIn("1 format this tool doesn't use was left in place, because deleting unused formats is off: "
                      "Old One.", items[1][1])
        self.assertEqual(items[2][1], "Kept scored, as you chose: Mine.")
        self.assertEqual(items[3][1], "Something odd.")
        for _, t in items:
            self.assertNotIn("OUTBOUND", t)
            self.assertNotIn("decisions.", t)
        # what is held back is named, never only counted
        self.assertEqual(S.plan_note_counts(items), " · held back: moves out of Keep or Efficient; 1 unused format "
                                                    "not deleted · 1 warning · 1 note")

    def test_big_demo_held_back_at_the_top_and_in_the_library(self):
        h = changes()
        top = h[:h.index("<section id=staged")]
        self.assertIn("<h3>Held back until you fix it</h3>", top)
        self.assertIn("<b>radarr</b>: Moves out of Keep or Efficient are held back:</span><span class=ln>2 titles",
                      top)                                  # what, why: a line each
        self.assertIn("<b>To fix it:</b> correct your Keep / Efficient lists", top)                 # what to do
        self.assertIn("<a href='#plan'>run plan again</a>", top)
        fold = top[top.index("<summary>Where the lists are, and the command line</summary>"):]
        self.assertIn("href='/system/about'", fold)                # where the lists are kept, folded
        self.assertIn("overlay-pin", fold)
        self.assertNotIn("OUTBOUND MOVES SUPPRESSED", top)
        self.assertIn("<b>radarr</b> · no changes · held back: moves out of Keep or Efficient</summary>", h)
        lib = h.split("<b>radarr</b> · no changes · held back: moves out of Keep or Efficient</summary>")[1].split(
            "</details>")[0]
        self.assertIn("<ul class=plannotes><li><span class=ln>Moves out of Keep or Efficient are held back", lib)


class TopAndCard(unittest.TestCase):
    """1.21, 1.F79, 1.F61"""

    def test_top_line_neutral_while_formats_wait(self):
        h = changes()
        # one answer, not green while something is held back; the optional formats are one line under it, no ⚠
        self.assertIn(f"<h2 class='answer plain'>{S.NOTHING_ELSE_TO_APPLY}</h2><div class=optline><p><a "
                      "href='/changes?at=formats#formats'>6 of your own formats (not made by Optimizearr) to keep or "
                      "stop scoring ↓</a>", h)
        self.assertNotIn("answer ok", h)
        self.assertNotIn("marked ⚠", h)

    def test_nothing_to_apply_said_once(self):
        t = text(changes())
        self.assertEqual(t.count(S.NOTHING_ELSE_TO_APPLY), 1)
        self.assertNotIn("Nothing to apply", t)

    def test_step_3_done_after_a_passed_apply(self):
        self.assertIn("<span class=stn aria-hidden=true>✓</span><span class=sr>3. </span>Apply", changes())

    def test_card_names_the_step_and_hides_who(self):
        h = changes()
        card = h[h.index("<b class=ach>Applied and checked</b>"):]
        card = card[:card.index("</div></div>")]
        self.assertNotIn("(admin)", card)
        self.assertNotIn("Setup's next step", card)
        self.assertRegex(card, r"class='btn small nav' href='[^']+'>Next: [^<]+ →</a>")
        ap = {"at": "2026-12-14T10:00:00", "rc": 0, "verify_rc": 0, "by": "x", "promoted": ["instances.json"]}
        c = S.apply_card(ap, ("Turn on the upgrade search", "/search"))
        self.assertIn("Your settings file is updated.", c)
        self.assertNotIn("instances.json", c)
        self.assertEqual(S.promoted_words(["instances.json", "rank-moves.json"], cap=False),
                         "your settings file and your rank moves are updated")


class ApplyPointer(unittest.TestCase):
    """7.16"""

    def test_no_pointer_to_apply_while_it_is_off(self):
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
        lib = {"instance": "radarr", "changes": 2, "text": "x", "rows": [("Format a", "add it (new)")],
               "summary": {"created": 1, "adopted": 0, "updated": 1, "deleted": 0, "profiles": 0, "moves": 0,
                           "other": 0}}
        pd = {"libraries": [lib], "foreign": [], "deletes": []}
        on = S.render_changes(changes_cs(plan=pl, plan_details=pd, apply_command="arrtool apply p.json"), CHOICES)
        self.assertIn("what it changes ↑</a>", on)                     # step 3's own Apply… (round 26)
        self.assertEqual(on.count("<button class=pri>Apply…</button>"), 1)   # 1.0.6 V1: one filled Apply
        off = S.render_changes(changes_cs(plan=pl, plan_details=pd, apply_command="arrtool apply p.json",
                                          apply_block="a settings file changed after this plan was made: run plan "
                                                      "again, then Apply"), CHOICES)
        self.assertNotIn("what it changes ↑</a>", off)
        self.assertNotIn("<button class=pri>Apply…</button>", off)
        self.assertIn("Apply from the page is off", off)


class Bands(unittest.TestCase):
    """2.15"""

    def test_group_band_spans_the_row_on_a_wide_screen(self):
        self.assertIn("@media (min-width:47.5625em){table.cards tr.tsub th{display:table-cell}}", S.CSS)
        self.assertLess(S.CSS.index("table.cards tr.tsub th{display:block}"),
                        S.CSS.index("@media (min-width:47.5625em){table.cards tr.tsub th{display:table-cell}}"))


def scored_lib(**kw):
    lb = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False, "lang_any": True,
          "score_profiles": ["HD"],
          "live": {"quality": [{"name": "HD", "cutoff": "Bluray-1080p", "upgrades": False, "language": "Original",
                                "allowed": [["Bluray-1080p"]], "min_score": 0, "until_score": 5600, "min_upgrade": 100},
                               {"name": "HD · Keep", "cutoff": "Bluray-1080p", "upgrades": False, "language": "Any",
                                "allowed": [["Bluray-1080p"]]},
                               {"name": "Other", "cutoff": "Bluray-1080p", "upgrades": False,
                                "language": "English", "allowed": [["Bluray-1080p"]]}],
                   "delay": [{"tags": [], "torrent_delay": 120, "usenet_delay": 0, "order": 1}],
                   "sizes": [{"quality": "Bluray-1080p", "min": 5, "preferred": 95, "max": 100}]},
          "want": {}}
    lb.update(kw)
    return lb


class ProfilesPage(unittest.TestCase):
    def test_set_by_optimizearr_column(self):
        """1.F13 / 7.6"""
        h = S.render_profiles({"libraries": [scored_lib()]})
        self.assertIn("<th>Set by Optimizearr</th>", h)
        self.assertNotIn("<th>Managed</th>", h)
        self.assertIn("scores, upgrades and language <span class=nw>on Apply</span>", h)
        # the Keep copy: its language is Any already (H8: said as such, not as a change)
        self.assertIn("scores <span class=nw>on Apply</span> (language already Any, upgrades stay off)", h)
        self.assertNotIn("not managed", h)
        self.assertIn("Apply still sets the format scores in HD, HD · Keep (the scored profiles), with upgrades on "
                      "(not in a Keep copy) and the language Any", h)
        self.assertNotIn("the tool leaves its cutoff, upgrades", h)

    def test_language_reflects_each_profile_and_counts(self):
        """1.F12"""
        lb = scored_lib()
        self.assertEqual(S.profile_lang_words(lb, lb["live"]["quality"][0]), "Original → Any on Apply")
        self.assertEqual(S.profile_lang_words(lb, lb["live"]["quality"][2]), "English")          # not scored
        form = S.profile_forms(lb)
        # r6 checks: one profile a line, then the rule (a sentence of them ran to five lines on a phone)
        self.assertIn("<span class='mut lnls'><span class=lnl>HD: Original now, Apply sets Any</span><span class=lnl>"
                      "HD · Keep: Any already</span><span class=lnl>Set by Optimizearr in the scored profiles", form)
        self.assertEqual(S.profile_tool_changes(lb), [("HD", "Upgrades", "no", "yes"), ("HD", "Language",
                                                                                         "Original", "Any")])
        self.assertEqual(S.profile_differs(lb), 2)
        lead = S.profiles_lead([lb])
        self.assertIn("2 settings in 1 library will change on the next Apply", lead)
        self.assertIn("radarr HD: language Original → Any", lead)
        # upgrade_allowed set by the owner: Apply leaves upgrades to the config
        own = scored_lib(want={"quality_profiles": {"HD": {"upgrade_allowed": False}}})
        self.assertEqual([x[1] for x in S.profile_tool_changes(own)], ["Language"])
        # a library that isn't Managed: nothing set on its own
        self.assertEqual(S.profile_tool_changes(scored_lib(mode="addon")), [])

    def test_lead_when_nothing_changes(self):
        lb = scored_lib(lang_any=False, live={"quality": [{"name": "HD", "upgrades": True, "allowed": []}]})
        self.assertIn("The next Apply changes no profile setting", S.profiles_lead([lb]))

    def test_release_profiles_words(self):
        """1.F54"""
        rad = S.render_profiles({"libraries": [scored_lib()]})
        self.assertIn("<h3>Release profiles</h3><p class=mut>Read here only for Sonarr libraries. Radarr's are not read or "
                      "changed", rad)     # review 8 (13): its own heading
        son = S.render_profiles({"libraries": [scored_lib(app="sonarr", instance="sonarr")]})
        self.assertIn("No release profiles. None is needed: Optimizearr scores releases with custom formats.", son)

    def test_delay_unit_in_the_table(self):
        """1.F77"""
        lb = scored_lib(want={"delay_profiles": [{"tags": [], "torrent_delay": 60}]})
        h = S.profile_compare(lb)
        self.assertIn("<td class=f>Torrent delay</td><td class=''>120 min</td>", h)
        self.assertIn("<td class=chg>60 min <span class='pill p-warn'>after Apply</span></td>", h)

    def test_stage_form_ticks_and_quality_picker(self):
        """6.18"""
        f = S.profile_forms(scored_lib())
        self.assertNotIn("stop managing it", f)
        self.assertIn("<option value='' selected disabled>pick a quality…</option>", f)
        self.assertIn("<option value='Bluray-1080p'>Bluray-1080p (now 5 / 95 / 100)</option>", f)
        self.assertNotIn("set by Managed", f)
        f2 = S.profile_forms(scored_lib(want={"delay_profiles": [{"tags": [], "torrent_delay": 60}]}))
        self.assertEqual(f2.count("stop managing it"), 1)                                  # the delay form only
        with self.assertRaisesRegex(ValueError, "pick a quality"):
            S.profile_form_edit({"section": "sizes", "instance": "radarr", "quality": "", "min": "5"})

    def test_sizes_not_managed_once(self):
        """2.F18"""
        rows = [{"quality": f"Q{i}", "min": 1, "preferred": 2, "max": 3} for i in range(30)]
        h = S.quality_sizes_html({"sizes": rows}, {})
        self.assertNotIn("not managed", h)
        self.assertNotIn("Your config</th>", h)
        self.assertEqual(h.count("Your config sets none of these sizes."), 1)
        h2 = S.quality_sizes_html({"sizes": rows}, {"quality_sizes": {"Q1": {"min": 4}}})
        self.assertIn("<th>Your config</th>", h2)
        self.assertIn("A dash under Your config", h2)
        self.assertNotIn("not managed", h2)

    def test_big_demo_profiles(self):
        st, h = get(DEMO.port, "/profiles")
        self.assertEqual(st, 200)
        t = text(h)
        self.assertIn("Set by Optimizearr", t)
        self.assertNotIn("not managed", t)
        self.assertIn("radarr 1080p: language Original → Any", t)
        self.assertNotIn("Any, set by Managed", t)


class LidarrTab(unittest.TestCase):
    """5.F10"""

    def test_about_and_toolbar_like_its_neighbors(self):
        st, h = get(DEMO.port, "/profiles/lidarr")
        self.assertEqual(st, 200)
        self.assertIn("<details class=intro><summary><b>About this page</b></summary>", h)
        self.assertIn("It only reads: Optimizearr never changes Lidarr.", h)
        self.assertIn("<div class=tb>", h)
        self.assertIn("href='/system/logs?job=lidarr-report'", h)
        self.assertEqual(S.PAGE_ACTIONS["Lidarr"], (("job", "lidarr-report", "Check again", "refresh"),))
        self.assertIn("lidarr-report", S.RUN_NOW)                   # a read-only job, as every toolbar action


class ReviewFixes(unittest.TestCase):
    """the review of P18: a profile scored by its format scores, a Sonarr profile's empty language, the held-moves
    words, the earlier-Apply fold, one wording for the count, the compare column, the lead, Stop managing when only
    staged, the promote refusal, a cut title list"""

    def unlisted(self, **kw):
        lb = scored_lib(score_profiles=[], **kw)
        lb["live"]["quality"][2]["scored"] = 5          # "Other": carries format scores, not in score_profiles
        return lb

    def test_a_profile_already_scored_is_scored(self):
        """1.F13 / 7.6, 1.F12: arrtool's plan scores a profile that carries format scores; upgrades only for
        score_profiles"""
        lb = self.unlisted()
        p = lb["live"]["quality"][2]
        self.assertEqual(S.profile_tool_sets(lb, p), {"scored": True, "upgrades": False, "language": True})
        self.assertIn("scores and language <span class=nw>on Apply</span>", S.tool_sets_cell(lb, p))
        self.assertNotIn("leaves this profile as it is", S.tool_sets_cell(lb, p))
        self.assertEqual(S.profile_tool_changes(lb), [("Other", "Language", "English", "Any")])
        h = S.render_profiles({"libraries": [lb]})
        self.assertIn("Apply still sets the format scores in Other (the scored profile), with the language Any.", h)
        self.assertNotIn("the tool leaves its cutoff, upgrades", h)
        # Read only or add-on: scores alone never make it scored
        self.assertFalse(S.profile_tool_sets(self.unlisted(mode="addon"), p)["scored"])

    def test_an_empty_language_is_never_set(self):
        """a Sonarr profile (or a Radarr one with no language name) reads as "": no language to set"""
        lb = {"mode": "tiered", "score_profiles": ["HD"], "lang_any": True,
              "live": {"quality": [{"name": "HD", "upgrades": True, "language": ""}]}}
        self.assertEqual(S.profile_tool_changes(lb), [])
        self.assertEqual(S.profile_tool_sets(lb, lb["live"]["quality"][0]),
                         {"scored": True, "upgrades": True, "language": False})
        son = scored_lib(app="sonarr", instance="sonarr", live={"quality": [
            {"name": "HD", "upgrades": True, "language": "", "allowed": []}]})
        # H8: upgrades are on already: said so, not as something Apply changes
        self.assertIn("scores <span class=nw>on Apply</span> (upgrades already on)", S.tool_sets_cell(son, son["live"]["quality"][0]))

    def test_held_moves_words(self):
        """1.20: no control that isn't there; deleted or renamed titles are fixed by hand or pinned"""
        pd = {"libraries": [{"instance": "radarr", "notes": [
            "2 overlay titles not found live (deleted or renamed): A Film (1999), B Film (1965) ...",
            "OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles, so no title leaves "
            "Efficient/Keep this run. Fix overlay.json (or run overlay-pin) and re-plan."]}]}
        h = S.held_moves_html(pd)
        self.assertNotIn("off it", h)
        self.assertIn("A title that was deleted or renamed has no page here: take it out of <code>overlay.json</code>"
                      " or correct it there by hand (or pin it with overlay-pin, below), then Run plan again.", h)
        self.assertIn("A Film (1999), B Film (1965) and more.</span><span class='ln mut'>Until that is fixed", h)
        self.assertNotIn(" .... ", h)

    def test_earlier_fold_restore_words_only_with_a_restore_line(self):
        self.assertIn("Its restore line would undo", S.earlier_apply_fold(TWO_RUNS[:7]))
        plain = S.earlier_apply_fold(["===== 2026-12-13 10:00:00 arrtool apply plan-a.json", "APPLY: done"])
        self.assertIn("Printed before the Apply above, so it says nothing about it.</p>", plain)
        self.assertNotIn("restore", plain)

    def test_one_wording_for_the_count(self):
        h = S.render_profiles({"libraries": [scored_lib(), scored_lib(instance="radarr4k")]})
        # 1.1.2 (F1-01): the chips pick the one library shown
        self.assertIn("<a class='chip on' href='/profiles?lib=radarr#lib-radarr' aria-current=page>radarr "
                      "<span class='pill p-warn'>2 settings</span></a>", h)
        self.assertNotIn(" differ</span></a>", h)

    def test_compare_column_names_optimizearr_for_its_own_rows(self):
        lb = scored_lib(staged={"delay_profiles": [{"tags": [], "torrent_delay": 30}]})
        h = S.profile_compare(lb)
        self.assertIn("<th>In Radarr now</th><th>Your config or Optimizearr</th><th>Staged</th>", h)
        self.assertIn("<td>Upgrades</td><td>no</td><td class=chg>yes <span class='pill p-warn'>after Apply</span>"
                      "</td><td></td></tr>", h.replace("<td class=f>", "<td>"))
        plain = S.profile_compare(scored_lib(score_profiles=[], want={"delay_profiles": [{"tags": [],
                                                                                           "torrent_delay": 60}]}))
        self.assertIn("<th>In Radarr now</th><th>Your config</th>", plain)

    def test_lead_names_upgrades_and_language_only_when_set(self):
        none = scored_lib(score_profiles=[], live={"quality": [{"name": "HD", "upgrades": False, "allowed": []}]})
        lead = S.profiles_lead([none])
        self.assertIn("The next Apply changes no profile setting</b>: the settings your config names match. Their", lead)
        self.assertNotIn("upgrades", lead)
        up = scored_lib(lang_any=False, live={"quality": [{"name": "HD", "upgrades": True, "allowed": []}]})
        self.assertIn("the scored profiles already have the upgrades Optimizearr sets.", S.profiles_lead([up]))

    def test_stop_managing_a_staged_only_setting(self):
        """6.18: a setting only staged can be un-staged from its form; the bullet only when some form offers it"""
        lb = scored_lib(staged={"quality_sizes": {"Bluray-1080p": {"min": 4}}})
        self.assertEqual(S.profile_forms(lb).count("stop managing it"), 1)
        self.assertIn("Stop managing hands the setting back", S.render_profiles({"libraries": [lb]}))
        self.assertNotIn("Stop managing hands the setting back", S.render_profiles({"libraries": [scored_lib()]}))

    def test_promote_refusal_has_no_guess(self):
        import inspect
        self.assertNotIn("edited by hand?", inspect.getsource(S.Service.run_apply))

    def test_apply_log_doc_says_where_the_check_is(self):
        self.assertNotIn("config check after it included", S.apply_log_runs.__doc__)
        with open(os.path.join(os.path.dirname(HERE), "docs", "status-page.md"), encoding="utf-8") as fh:
            self.assertNotIn("holds only\n   the last Apply (and its config check)", fh.read())


if __name__ == "__main__":
    unittest.main()
