"""Changes, for a first-time owner: What Apply changes at the top (a line per library, the ⚠ to look at, what Apply
does and doesn't do, the next step with the one Apply… button), the estimate folded in ladder order with plain size
words, and the owner's choice for a format this tool didn't build (keep it scored, stop scoring it, decide later)
or one of the library's own the plan replaces (keep this one instead). Made-up names only.
Run from the tool folder: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_changes as TC  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402


def lib(n, changes=40, **sm):
    base = {"created": 7, "adopted": 3, "updated": 30, "deleted": 0, "profiles": 1, "moves": 0, "other": 0}
    base.update(sm)
    return {"instance": n, "changes": changes, "text": "x", "summary": base, "rows": [("Format a", "add it (new)")],
            "mode": "tiered", "upgrades_on": ["1080p"], "own": [{"name": "HD Bluray Tier 01", "to": "x264 Tier 1",
                                                                "how": "renamed"}]}


def lane(files, gb, est):
    return {"files": files, "size_gb": gb, "est_saved_gb": est}


SIM = {"files_at": "2026-12-10T02:00:00", "notes": [], "instances": {
    "binhex-radarr": {"mix": [{"tier": "(no rank)", "files": 1210, "median_gb": 9.1},
                              {"tier": "x264 Tier 1", "files": 640, "median_gb": 11.2, "score": 1800},
                              {"tier": "x265 Prof", "files": 310, "median_gb": 5.5, "score": 5200},
                              {"tier": "x264 Tier 2", "files": 280, "median_gb": 9.8, "score": 1450},
                              {"tier": "x265 SEV", "files": 250, "median_gb": 5.8, "score": 4700},
                              {"tier": "x265 QxR", "files": 160, "median_gb": 8.4, "score": 3700},
                              {"tier": "x264 Tier 3", "files": 133, "median_gb": 8.0, "score": 1100},
                              {"tier": "LQ", "files": 12, "median_gb": 2.0, "score": -10000}],
                      "lanes": {"x264": lane(2053, 19840.0, 5912.4), "cf_score": lane(410, 2600.0, -189.0)}},
    "binhex-radarr-music": {"mix": [{"tier": "x264 Tier 3", "files": 119, "median_gb": 6.2, "score": 1100}],
                            "lanes": {"x264": lane(119, 740.0, None)}}}}
PD = {"libraries": [lib("binhex-radarr"), lib("binhex-radarr-music", changes=12, updated=2),
                    lib("binhex-radarr-docs", changes=0, created=0, adopted=0, updated=0, profiles=0)],
      "foreign": [{"instance": "binhex-radarr", "name": "PMTP - Example", "profiles": [["1080p", 2800]]},
                  {"instance": "binhex-radarr", "name": "MP4", "profiles": [["1080p", -500]]}],
      "deletes": []}


def page(**kw):
    pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
    cs = changes_cs(plan=pl, plan_details=PD, simulate=SIM, apply_command="arrtool apply plan.json", **kw)
    return S.render_changes(cs, CHOICES)


class ImportThatActsAtOnce(unittest.TestCase):
    def test_the_staged_import_says_so_while_its_writer_is_on(self):
        """1.2.10 (J1-4)"""
        e = {"kind": "import", "id": "a" * 16, "source": "decluttarr", "blocks": {"queue_clean": {"strikes": 4}}, "instances": {}}
        said = "removals are on, so these rules act whenever it runs after Apply"
        for on, n in (([], 0), (["sweep"], 0), (["queue_clean", "sweep"], 1)):
            h = page(edits=[e], describe=[S.describe_edit(e)], files=["instances.json"], import_on=on)
            self.assertEqual(h.count(said), n, on)


class Words(unittest.TestCase):
    def test_estimate_size_words(self):
        self.assertEqual(S.est_saved_words(5912.4, 19840.0), "about 5.9 TB smaller")
        self.assertEqual(S.est_saved_words(512.3), "about 512 GB smaller")
        self.assertEqual(S.est_saved_words(-189.0, 2600.0), "about 189 GB larger")
        self.assertEqual(S.est_saved_words(-30.0, 2600.0), "about the same size")      # under 2% of 2.6 TB
        self.assertEqual(S.est_saved_words(0.4), "about the same size")
        self.assertEqual(S.est_saved_words(None), "unknown")
        self.assertEqual(S.size_words(2.13), "2.1 GB")
        for x in (5912.4, -189.0, 2.1, None):
            self.assertNotIn("~", S.est_saved_words(x))
            self.assertNotIn("-", S.est_saved_words(x))

    def test_ranks_in_ladder_order_without_no_rank(self):
        rows = S.sim_mix_rows(SIM["instances"]["binhex-radarr"]["mix"])
        self.assertEqual([r["tier"] for r in rows],
                         ["x265 Prof", "x265 SEV", "x265 QxR", "x264 Tier 1", "x264 Tier 2", "x264 Tier 3", "LQ"])
        self.assertEqual(T.ladder_key("(no rank)", 5, {"(no rank)": 9}), (1, 0, -5))

    def test_the_space_cell_gives_each_side_a_line(self):
        """1.2.10: the sum and both sides in one block stood on six lines of the narrow column"""
        self.assertEqual(S.space_cell_html("about 2 GB smaller in all: about 3 GB smaller from x264 files, about 1 GB larger from <b>"),
                         "about 2 GB smaller in all:<div>about 3 GB smaller from x264 files</div><div>about 1 GB larger from &lt;b&gt;</div>")
        self.assertEqual(S.space_cell_html("about 3 GB smaller from x264 files"), "about 3 GB smaller from x264 files")

    def test_library_row(self):
        c = S.apply_lib_cells(lib("binhex-radarr"), SIM["instances"]["binhex-radarr"])
        self.assertEqual(c, ("7 new, 3 renamed, 30 updated", "Upgrades Allowed turns on for 1080p",
                             "", "2,053 x264 files → x265, 410 files below their profile's upgrade until score",
                             # 1.1.3 (CHG-4): both ways, not only the saving
                             "about 5.7 TB smaller in all: about 5.9 TB smaller from x264 files, about 189 GB larger "
                             "from better releases for the others"))
        self.assertIsNone(S.apply_lib_cells(lib("x", changes=0), None))
        small = S.apply_lib_cells(dict(lib("x", changes=2, created=0, adopted=0, updated=1, profiles=0),
                                       upgrades_on=[]), None)
        self.assertEqual(small, ("1 updated", "", "", "", ""))

    def test_same_scores_say_how_many_profiles(self):
        # review 7 (5): the formats map's form: no plus sign, "name: score", "in all 3" or "2 of 4"
        self.assertEqual(S.fmt_scores_words([["1080p", 2800], ["1080p · Keep", 2800], ["1080p · Efficient", 2800]]),
                         ("2,800 in all 3 profiles", "1080p: 2,800; 1080p · Keep: 2,800; 1080p · Efficient: 2,800"))
        self.assertEqual(S.fmt_scores_words([["HD", -500], ["UHD", 300]]), ("HD: -500; UHD: 300",) * 2)
        self.assertEqual(S.fmt_scores_words([["HD-1080p", 2150]]), ("HD-1080p: 2,150",) * 2)
        # review 8 (8): one profile of several, in the "N of M profiles" form, the profile named
        self.assertEqual(S.fmt_scores_words([["1080p", 2150]], 4), ("2,150 in 1 of 4 profiles (1080p)",
                                                                     "1080p: 2,150"))
        self.assertEqual(S.wiz_map_scores([["1080p", 2150, 2150]], 4), ["2,150 in 1 of 4 profiles (1080p)"])
        self.assertEqual(S.wiz_map_scores([["1080p", 100, 0]], 3), ["100 → 0 in 1 of 3 profiles (1080p)"])
        self.assertEqual(S.wiz_map_scores([["1080p", 2150, 2150]]), ["1080p: 2,150"])
        self.assertEqual(S.fmt_scores_words([["a", -500], ["b", -500]], 4)[0], "-500 in 2 of 4 profiles")
        self.assertEqual(S.fmt_scores_words([["a", -500], ["b", -500]], 2)[0], "-500 in both profiles")
        self.assertEqual(S.wiz_map_scores([["a", -500, -500], ["b", -500, -500]], 4), ["-500 in 2 of 4 profiles"])


class Summary(unittest.TestCase):
    def test_summary_card_leads_the_page_with_the_one_apply(self):
        h = page()
        self.assertLess(h.index("<section class='applysum tone-go' id=summary><h2 class='answer' data-count-changes='52' "
                                "data-count-libraries='2' data-count-staged='0'>Apply will make 52 "
                                "changes in 2 libraries: review them, then press Apply.</h2>"), h.index("<section id=staged"))
        self.assertLess(h.index("<h3 class=applyhead>What Apply changes</h3>"), h.index("<section id=staged"))
        # the top's Apply… and step 3's copy of it (the same form, gate and confirm): the last step ends on it
        self.assertEqual(h.count("<button class=pri>Apply…</button>"), 1)   # 1.0.6 V1: step 3's is secondary
        # the optional formats are no longer counted: only the unusual-library note is marked
        self.assertLess(h.index("<p class=golook><b>1 thing above is marked ⚠: read it first.</b></p>"),
                        h.index("<button class=pri>Apply…</button>"))
        self.assertIn("a confirm page comes next · <a href='#summary' class=nw>what it changes ↑</a>", h)
        self.assertIn("No media file is deleted, moved or downloaded", h)
        self.assertIn("puts back each library's formats, quality, delay and release profiles, size limits, naming and media "
                      "management", h)    # 1.1.2 (R05-13)
        # a library where nothing changes is not a row: it is named once, under the table
        self.assertNotIn("<b>binhex-radarr-docs</b></div></td>", h)
        self.assertIn("Nothing changes in the other 1 managed library:</p>" + S.sc_chips(["binhex-radarr-docs"]), h)

    def test_unusual_library_note_links_settings(self):
        h = page()
        m = re.search(r"<b>binhex-radarr-music</b></div></td>.*?</tr><tr class=tnote><td data-span colspan=6>"
                      r"<div class=v><div class=warn>(.*?)</div></div></td></tr>", h)
        self.assertTrue(m, h[:200])
        self.assertIn("119 x264 files would become upgrade candidates", m.group(1))
        self.assertIn("href='/settings?tab=libraries#lib-binhex-radarr-music'", m.group(1))
        self.assertNotIn("concerts, music or sports", h.split("binhex-radarr-music")[0])

    def test_details_and_estimate_are_folded_with_plain_words(self):
        h = page()
        # 1.1.2 (R13-F14): with a few libraries changing, their lines are open in the Plan step
        self.assertIn("<details class=planlib open><summary><b>binhex-radarr</b> · 7 formats added", h)
        self.assertIn("<details class=estimate id=estimate><summary>", h)
        est = h[h.index("id=estimate"):]
        one = est[est.index("<b>binhex-radarr</b>"):est.index("<b>binhex-radarr-music</b>")]
        self.assertEqual(one.count("<table"), 1)                          # ranks and upgrades share one table
        self.assertEqual(re.findall(r"<tr><th[^>]*>(.*?)</th><th[^>]*>(.*?)</th><th[^>]*>(.*?)</th><th[^>]*>(.*?)"
                                    r"</th></tr>", one), [("Name", "Files", "Size", "Est. change")])
        self.assertEqual(re.findall(r"<tr class=tsub><th colspan=4>(.*?)</th></tr>", one),
                         ["Ranks, best first", "Would upgrade"])
        self.assertEqual(one.count(">x265 Prof</div></td>"), 1)
        self.assertIn("1 more rank</summary>", one)                       # 7 ranks: 6 shown, LQ folded
        self.assertNotIn("<td>(no rank)</td>", est)
        self.assertIn("files whose name has no release group", est)
        self.assertIn("<a href='/naming'>Naming fix</a>", est)
        self.assertIn("about 189 GB larger", est)
        self.assertNotIn("~", est)

    def test_foreign_formats_get_choices_and_the_recommended_bulk(self):
        h = page()
        # 1.1.2 (S01-1): the rows fold after step 3; the one Use all N is on the line under the answer
        warn = h[h.index("Optional: your own formats (not made by Optimizearr)"):]
        top = h[:h.index("<section id=staged")]
        self.assertIn("its points still add to or take away from this tool's rank scores", warn)
        for c, label, cls, rec in (("keep", "Keep it scored as it is", "small pri rowpri fkrec", " (recommended)"),
                                   ("zero", "Stop scoring it", "small", "")):
            self.assertIn(f"<input type=hidden name='name' value='PMTP - Example'><input type=hidden name='choice' "
                          f"value='{c}'><button class='{cls}' aria-label='{label}{rec}: PMTP - Example in "
                          f"binhex-radarr'>{label}</button>" + (f"<span class=fkrecb>{rec.strip()}</span>" if rec else ""),
                          warn)     # round 2: "(recommended)" in words, no tick; 1.1.2 (R09-4): beside the button
        self.assertNotIn("value='later'", warn)                           # the default needs no button
        self.assertIn("name='all' value='recommended'", top)
        self.assertNotIn("name='all' value='recommended'", warn)
        self.assertNotIn("Keep all of these", warn)
        self.assertIn(f"action='{S.FMTKEEP_POST}'", warn)
        own = h[h.index("Formats of yours this tool takes over"):]
        self.assertIn("Yours: <b>HD Bluray Tier 01</b> → becomes the tool's <b>x264 Tier 1</b>", own)
        self.assertIn(">Keep mine separate</button>", own)

    def test_format_buttons_wrap_inside_their_column(self):
        # cardify puts <div class=v> between the cell and .acts, so the CSS must reach .acts as a descendant
        self.assertIn("class='act fx'><div class=v><div class=acts>", page())
        # the recommended button is first in every row, so the buttons line up on the left
        self.assertIn("table.fmttab td.act.fx .acts{justify-content:flex-start;flex-wrap:wrap}", S.CSS)
        self.assertIn("table.cards.fmttab td.act.fx .acts{justify-content:flex-start}", S.CSS)
        self.assertNotIn("fmttab td.act.fx>", S.CSS)

    def test_a_staged_choice_shows_and_can_be_taken_back(self):
        e = {"kind": "fmtkeep", "instance": "binhex-radarr", "key": "PMTP - Example", "choice": "keep"}
        h = page(edits=[e], describe=[S.describe_edit(e)])
        row = h[h.index("<b>PMTP - Example</b>"):]
        row = row[:row.index("</tr>")]
        self.assertIn("Staged: keep it scored as it is", row)
        self.assertIn("<summary>Change…</summary>", row)
        self.assertIn("value='later'", row)                                # Unstage, under Change…
        self.assertIn(">Unstage</button>", row)
        self.assertNotIn("value='keep'", row)
        self.assertEqual(S.describe_edit(e), "binhex-radarr: keep PMTP - Example scored as it is "
                                             "(instances.json)")

    def test_deletes_sit_above_the_apply_that_asks_for_them(self):
        pd = dict(PD, deletes=[{"instance": "binhex-radarr", "name": "Old", "why": "x", "scored": ["HD"]}])
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
        h = S.render_changes(changes_cs(plan=pl, plan_details=pd, simulate=SIM, apply_command="a"), CHOICES)
        self.assertEqual(h.count("FORMAT DELETES: 1"), 1)
        self.assertLess(h.index("FORMAT DELETES: 1"), h.index("I read the 1 format delete above"))
        self.assertLess(h.index("I read the 1 format delete above"), h.index("<section id=staged"))

    def test_no_summary_while_a_plan_runs_or_after_apply(self):
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": [], "running": True}
        h = S.render_changes(changes_cs(plan=pl, plan_details=PD, simulate=SIM, apply_command="a"), CHOICES)
        self.assertNotIn("What Apply changes", h)
        pl = {"at": "2026-12-10T10:00:00", "rc": 1, "edits": []}
        h = S.render_changes(changes_cs(plan=pl, plan_details=PD, apply_command="a"), CHOICES)
        self.assertNotIn("What Apply changes", h)


class BeforeAndAfterApply(unittest.TestCase):
    PL = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
    NAMING = ("Fix the file names", "/naming")

    def applied(self, nxt=None, **ap):
        apply = dict({"at": "2026-12-10T10:05:00", "plan": self.PL["at"], "rc": 0, "verify_rc": 0, "by": "page",
                      "verify_summary": "VERIFY PASSED - sweep unlocked for this exact tool/data/config."}, **ap)
        cs = changes_cs(plan=dict(self.PL), plan_details=PD, simulate=SIM, apply=apply, apply_command="a")
        return S.render_changes(cs, CHOICES, nxt=nxt)

    def test_the_applied_card_leads_and_names_the_next_step(self):
        h = self.applied(self.NAMING)
        self.assertLess(h.index("Applied and checked"), h.index("<section id=staged"))
        self.assertEqual(h.count("Applied and checked"), 1)                 # step 3 keeps the plain line only
        self.assertIn("<a class='btn small nav' href='/naming'>Next: Fix the file names →</a>", h)
        self.assertIn("No file was touched.", h)
        self.assertIn("live in binhex-radarr and binhex-radarr-music", h)  # the libraries the plan wrote to
        self.assertNotIn("What Apply changes", h)
        self.assertIn("Setup is done", self.applied(()))
        self.assertNotIn("Applied and checked", self.applied(self.NAMING, verify_rc=1))

    def test_setup_next_step_is_the_first_open_needed_step(self):
        st = {"checklist": [["page password", True, ""], ["config edited", False, ""], ["naming fixed", False, ""]],
              "setup_na": {"config edited": "not needed"}}
        self.assertEqual(S.setup_next_step(st), ("Fix the file names", "/naming"))
        self.assertEqual(S.setup_next_step({"checklist": [["page password", True, ""]]}), ())

    def test_add_a_change_stays_folded_while_nothing_is_staged(self):
        # nothing staged: step 1 is one line, closed; opening it shows the forms as they are (no second fold)
        h = self.applied(self.NAMING)
        self.assertIn("<section id=staged class='fold step stepfold st-past'><details><summary><h2>", h)
        self.assertIn("<span class=stepsum>Nothing staged · Add a change</span></h2></summary>", h)
        step1 = h[h.index("<section id=staged"):h.index("<section id=plan")]
        self.assertIn("<h3>Add a change</h3>", step1)
        self.assertIn("<b>Move a group</b> <a href='/ladder?tab=groups#lmove'>on the Ladder →</a>", step1)   # 1.1.2: staged there
        e = {"kind": "move", "group": "CleanTree", "tier": "t1"}
        h = S.render_changes(changes_cs(edits=[e], describe=["x"], apply={"at": "2026-12-10T10:05:00", "rc": 0}),
                             CHOICES)
        self.assertIn("<h3>Add a change</h3>", h)

    def test_one_apply_bar_with_what_apply_does_folded(self):
        h = page()
        bar = h[h.index("<div class=applygo id=applygo>"):]
        self.assertLess(bar.index("<button class=pri>Apply…</button>"), bar.index("What Apply does and doesn't do"))
        self.assertIn("<details class=applyfacts><summary>", bar)
        self.assertNotIn("nextsteps", h)

    def test_the_page_says_config_check_not_verify(self):
        for h in (page(), self.applied(self.NAMING), self.applied(self.NAMING, verify_rc=1,
                  verify_summary="VERIFY FAILED - the sweep is locked. Why: 2 formats differ")):
            self.assertIsNone(re.search(r"(?<![=/])\bverify\b", h, re.I), re.findall(r".{40}verify.{40}", h, re.I))
        h = self.applied(self.NAMING, verify_rc=1, verify_summary="VERIFY FAILED - the sweep is locked. Why: 2 "
                         "formats differ")
        self.assertIn("The config check <span class='pill p-bad'>failed</span>: 2 formats differ", h)
        self.assertIn("→ config check", S.render_apply_state({"running": True}))

    def test_a_plan_with_nothing_to_apply_has_no_apply(self):
        pd = {"libraries": [lib("binhex-radarr", changes=0, created=0, adopted=0, updated=0, profiles=0)],
              "foreign": [], "deletes": []}
        h = S.render_changes(changes_cs(plan=dict(self.PL), plan_details=pd, apply_command="a"), CHOICES)
        self.assertIn("Everything is applied: Radarr and Sonarr match your settings.", h)
        self.assertNotIn("class=applytab", h)                             # no table when nothing changes
        self.assertNotIn("<button class=pri>Apply…", h)
        self.assertNotIn("nextsteps", h)
        self.assertNotIn("Or run it on the server", h)
        self.assertNotIn("What Apply does and doesn't do", h)
        # staged files still to copy in: Apply stays
        h = S.render_changes(changes_cs(plan=dict(self.PL, promote=True), plan_details=pd, apply_command="a"), CHOICES)
        self.assertIn("<button class=pri>Apply…", h)

    def test_no_snapshot_is_a_run_now_not_a_warning(self):
        pd = dict(PD, foreign=[])
        sim = dict(SIM, notes=["no snapshot yet: run audit first (it saves the file list this reads)"])
        h = S.render_changes(changes_cs(plan=dict(self.PL), plan_details=pd, simulate=sim, apply_command="a"), CHOICES)
        top = h[:h.index("<section id=staged")]
        self.assertIn("No estimate yet: it needs the Library audit's file list.", top)
        self.assertIn("action='/jobs/run'", top)
        self.assertIn("name='job' value='audit'", top)
        self.assertIn("name='back' value='/changes'", top)
        self.assertNotIn("no snapshot yet", h)
        self.assertIn("1 thing above is marked ⚠: read it first.", h)       # only the unusual-library note

    def test_rule_of_thumb_and_the_delete_table_lead(self):
        h = page()
        self.assertLess(h.index("<b>Keep it scored as it is</b>: its points"), h.index(">Keep it scored as it is</button><span class=fkrecb>(recommended)</span>"))
        self.assertIn("<b>Stop scoring it</b>: the plan sets it to 0 in those profiles", h)
        self.assertNotIn("<code>keep_formats</code>", h.replace("<wbr>", ""))   # no config keys in the page's words (round 26)
        d = S.render_format_deletes([{"instance": "r", "name": "Old", "why": "x", "scored": ["HD"]}])
        self.assertLess(d.index("lose their points"), d.index("<table>"))
        self.assertIn("<a href='/backups'>Undo an apply</a> puts them back", d)
        self.assertNotIn("(keep_formats)</span>", S.render_plan_summary(
            {"foreign": [{"instance": "r", "name": "X", "kept": True, "profiles": [["HD", 5]]}]}))


class GroupedTable(unittest.TestCase):
    def test_shared_columns_and_an_empty_column_left_out(self):
        h = S.grouped_table((("Name", False), ("Files", True), ("Size", True), ("Est. change", True)),
                            [("A", [["x", "1", "", ""]], ""), ("B", [["y", "2", "3 GB", ""]], "<i>more</i>")])
        self.assertEqual(h, "<table><tr><th>Name</th><th class=num>Files</th><th class=num>Size</th></tr>"
                            "<tr class=tsub><th colspan=3>A</th></tr><tr><td>x</td><td class=num>1</td>"
                            "<td class=num></td></tr><tr class=tsub><th colspan=3>B</th></tr><tr><td>y</td>"
                            "<td class=num>2</td><td class=num>3 GB</td></tr><tr><td colspan=3><i>more</i></td></tr>"
                            "</table>")


class Staging(TC.Base):
    def plan_names(self):
        return {"libraries": [{"instance": "radarr", "own": [{"name": "HD Bluray Tier 01", "how": "renamed"}]}],
                "foreign": [{"instance": "radarr", "name": "PMTP - Example", "profiles": [["HD", 2800]]}]}

    def test_choices_stage_into_keep_or_zero_formats(self):
        self.assertEqual(self.svc.cfg["instances"]["radarr"].get("mode"), "tiered")     # a Managed library
        with mock.patch.object(S.Service, "plan_details", lambda s: self.plan_names()):
            self.svc.stage({"kind": "fmtkeep", "instance": "radarr", "name": "PMTP - Example", "choice": "zero"})
            self.svc.stage({"kind": "fmtkeep", "instance": "radarr", "name": "HD Bluray Tier 01", "choice": "keep"})
            with open(self.svc.pending_files()["instances.json"]) as fh:
                ic = json.load(fh)["instances"]["radarr"]
            self.assertEqual(ic["zero_formats"], ["PMTP - Example"])
            self.assertEqual(ic["keep_formats"], ["HD Bluray Tier 01"])
            self.svc.stage({"kind": "fmtkeep", "instance": "radarr", "name": "PMTP - Example", "choice": "keep"})
            with open(self.svc.pending_files()["instances.json"]) as fh:
                ic = json.load(fh)["instances"]["radarr"]
            self.assertNotIn("zero_formats", ic)
            self.assertEqual(ic["keep_formats"], ["HD Bluray Tier 01", "PMTP - Example"])
            self.assertEqual(len(self.svc.pending_edits()), 2)          # one choice per format
            for bad in ({"instance": "radarr", "name": "Not in the plan", "choice": "keep"},
                        {"instance": "radarr", "name": "HD Bluray Tier 01", "choice": "zero"},   # own: keep only
                        {"instance": "radarr", "name": "PMTP - Example", "choice": "delete"},
                        {"instance": "radarr-4k", "name": "PMTP - Example", "choice": "keep"},
                        {"instance": "radarr", "name": "a\nb", "choice": "keep"}):
                with self.assertRaises(ValueError, msg=bad):
                    self.svc.stage(dict(bad, kind="fmtkeep"))
        self.assertEqual(self.runner.calls, [])                         # nothing ran, nothing reached an arr


class PlanHonorsChoices(RV.Base):
    def live_with(self, name, score):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        live = T.read_live(self.radarr, "radarr")
        live["cfs"].append({"id": 9999, "name": name, "specifications": []})
        for p in live["profiles"]:
            if any(fi["score"] for fi in p["formatItems"]):
                p["formatItems"].append({"format": 9999, "name": name, "score": score})
        return live

    def test_zero_formats_is_a_planned_score_and_keep_is_left_alone(self):
        live = self.live_with("PMTP - Example", 2800)
        self.model.c["instances"]["radarr"]["zero_formats"] = ["PMTP - Example"]
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        changes = [ch for p in ops["profile_update"] for ch in p["changes"]]
        self.assertIn("PMTP - Example: 2800 -> 0", changes)
        self.assertTrue(ops["foreign_scored"][0]["zeroed"])
        del self.model.c["instances"]["radarr"]["zero_formats"]
        self.model.c["instances"]["radarr"]["keep_formats"] = ["PMTP - Example"]
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertFalse([ch for p in ops["profile_update"] for ch in p["changes"] if ch.startswith("PMTP")])
        self.assertTrue(ops["foreign_scored"][0]["kept"])

    def test_zero_formats_never_touches_a_format_of_the_tools_own(self):
        live = self.live_with("Other", 100)
        own = next(iter(T.Builder(self.model, "radarr").build()["cfs"]))
        self.model.c["instances"]["radarr"]["zero_formats"] = [own]
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertFalse([ch for p in ops["profile_update"] for ch in p["changes"] if ch.endswith("-> 0") and
                          ch.startswith(own + ":")])

    def test_config_refuses_a_format_both_kept_and_zeroed(self):
        c = json.loads(json.dumps(self.model.c))
        c["instances"]["radarr"]["keep_formats"] = ["X"]
        c["instances"]["radarr"]["zero_formats"] = ["X"]
        p = os.path.join(self.tmp, "both.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        with self.assertRaises(T.Abort):
            T.Model(config_path=p)
