"""1.0.4 UX, package P07: Mis-scored files and the Naming fix.

- 1.10: one count source (mismatch_counts): Status, To fix and Mis-scored files say "N files in M groups", and the big
  demo's five pages (Status, To fix, Mis-scored files, Tasks, Trends) agree on the number of files.
- 1.F9 / 1.F10 / 1.F68 / 3.F32: a library filter says "Showing <lib> only · show all" and "N of TOTAL"; "Not checked"
  comes from the unfiltered report and the library modes, never names a managed library; a read-only library says it
  is not checked and is the option picked in the menu; an empty list says it once, with no downloads; the import
  links keep the library.
- 1.F69: sorting by group sorts the titles inside each group.
- 4.5 / 3.F3: no_tier_match is not a naming cause; the lead is built from the causes present; with an audit from
  before the last Apply, Check again is the first button; a name that already carries group and codec has no
  Rename…; "no stored release name" says in plain words that its repair is command line only.
- 7.5 / 7.F21 / 7.F20: rank names, "no rank format matched (score N from other formats)", one name per cause, the
  bulk bar's cap sits with its button.
- 4.F9: "Select the first 10" ticks no more than one Rename selected… takes.
- 4.F8: the Rename… confirms warn when the naming format isn't set and when a new name drops the group or codec.
- 4.F10: Naming step 1 lists the libraries covered and left out (rename-plan says which and why).
- 1.F16 / 4.F25 / 3.F18 / 7.F5 / 4.F7: the format step is kept on disk (rename-format.json) so the steps never go
  backwards; a queued step grays the buttons and the run box shows only that step; the pilot's search link opens the
  media server; the Set-the-format confirm shows example names and its undo is the old format, journaled first."""
import json
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_access_and_bundle as A  # noqa: E402
import test_adversarial as RV  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "radarr-uhd": {"app": "radarr", "mode": "protect"}, "sonarr-new": {"app": "sonarr", "mode": "tiered"}}


def text(h):
    h = re.sub(r"<[^>]+>", " ", str(h))
    import html as _h
    return " ".join(_h.unescape(h).split())


def row(cause, title, item, group="SEV", name=None, season=None, tier="x265 SEV", score=0):
    return {"cause": cause, "title": title, "item": item, "group": group, "tier": tier, "season": season,
            "name": name or f"{title.replace(' ', '.')}.1080p.BluRay.x265-{group}", "x264_formats": [],
            "score": score, "monitored": True}


def report():
    rad = [row("no_tier_match", f"Movie {i}", 100 + i) for i in range(3)]
    rad.append(row("scores_as_x264", "Plain Movie", 200, name="Plain.Movie.1080p.BluRay-SEV"))
    son = [row("no_release_name", "Show A", 300, season=1), row("no_release_name", "Show A", 300, season=1)]
    return {"at": "2026-12-01T00:00:00+00:00", "instances": {
        "radarr": {"app": "radarr", "counts": {"no_tier_match": 3, "scores_as_x264": 1}, "rows": rad},
        # the report keeps 500 rows a library: the counts say how many files there are
        "sonarr": {"app": "sonarr", "counts": {"no_release_name": 7}, "rows": son}}}


class Counts(unittest.TestCase):
    """1.10"""
    def test_files_and_groups_from_the_counts(self):
        c = S.mismatch_counts(report(), LIBS)
        self.assertEqual((c["files"], c["groups"]), (11, 3))
        self.assertEqual(c["libs"], {"radarr": 4, "sonarr": 7})
        self.assertEqual(S.mismatch_count_words(c), "11 files in 3 groups")
        self.assertEqual(c["unchecked"], {"radarr-uhd": "read_only", "sonarr-new": "not_audited"})

    def test_rows_beyond_the_counts_are_never_dropped(self):
        mm = report()
        mm["instances"]["radarr"]["counts"] = {}
        self.assertEqual(S.mismatch_counts(mm)["libs"]["radarr"], 4)
        self.assertEqual(S.mismatch_counts({})["files"], 0)
        self.assertEqual(S.mismatch_counts({"instances": {"x": "junk"}})["files"], 0)

    def test_status_says_files_in_groups_beside_to_fix_rows(self):
        st = {"to_fix": {"misscored": 3}, "misscored": S.mismatch_counts(report(), LIBS)}
        _, probs, _, _, _ = S.status_lists(st)
        self.assertIn("11 files in 3 groups", "".join(probs))


class Lead(unittest.TestCase):
    """1.10, 1.F9, 1.F10, 1.F68, 4.5"""
    def page(self, q=None, applied_at=None, libs=LIBS):
        q = q or {}
        full = report()
        mm, bar = S.filter_mismatches(full, q, libs)
        return S.render_mismatches(mm, lambda n, c, r: [], None, bar, q, libs, applied_at=applied_at, full=full)

    def test_unfiltered_counts_files_in_groups_and_names_only_unchecked_libraries(self):
        t = text(self.page())
        self.assertIn("11 files in 3 groups score wrong", t)
        # mismatches-head (round 26): one line, the audit's age first, each unchecked library with why
        self.assertRegex(t, r"From the audit [^·]+ · not checked: radarr-uhd \(Read only\), sonarr-new \(not in the "
                            r"last audit\)\.")
        self.assertNotIn("from the audit", t)
        for n in ("radarr", "sonarr"):
            self.assertNotRegex(t, rf"not checked:[^.]*\b{n}\b [,.]")

    def test_a_filtered_library_says_so_and_never_calls_the_others_unchecked(self):
        h = self.page({"lib": "sonarr"})
        t = text(h)
        # one line names the filter, with its show all (never a second "Showing sonarr only" line above it)
        # live review (library-13): the shared notice names the filter, the lead the count; the libraries the
        # audit doesn't check are still named (never the ones filtered out)
        self.assertIn("Showing sonarr only · Show every library Showing 7 of the 11 mis-scored files .", t)
        self.assertEqual(t.count("Showing sonarr only"), 1)
        self.assertIn("not checked: radarr-uhd (Read only), sonarr-new (not in the last audit).", t)
        self.assertNotIn("radarr (", t.split("not checked:")[1].split(".")[0])
        self.assertIn("href='/mismatches?lib='", h)              # show all clears the remembered library too

    def test_a_read_only_library_is_not_checked_and_picked_in_the_menu(self):
        h = self.page({"lib": "radarr-uhd"})
        t = text(h)
        self.assertIn("radarr-uhd is not checked (Read only)", t)
        self.assertNotIn("every file there scores", t)
        self.assertIn("<option value='radarr-uhd' selected>", h)

    def test_an_empty_library_says_it_once_with_no_downloads(self):
        mm = report()
        mm["instances"]["sonarr-new"] = {"app": "sonarr", "counts": {}, "rows": []}
        q = {"lib": "sonarr-new"}
        f, bar = S.filter_mismatches(mm, q, LIBS)
        h = S.render_mismatches(f, lambda n, c, r: [], None, bar, q, LIBS, applied_at="2026-12-02T00:00:00+00:00",
                                full=mm)
        t = text(h)
        self.assertEqual(t.count("No mis-scored files"), 1)
        self.assertIn("before the last Apply", t)
        self.assertNotIn("Download this list", t)

    def test_naming_causes_leave_out_no_tier_match(self):
        self.assertNotIn("no_tier_match", S.MISMATCH_NAMING_CAUSES)
        self.assertEqual(set(S.MISMATCH_NAMING_CAUSES), {"scores_as_x264", "name_lacks_group"})

    def test_the_lead_names_the_causes_present(self):
        t = text(self.page({"lib": "sonarr"}))
        self.assertIn("no stored release name", t)
        self.assertNotIn("lack the codec or the release group in the name", t)
        t = text(self.page())
        self.assertIn("1 file lacks the codec or the release group in the name", t)
        self.assertIn("3 files already carry the codec and the group but matched no rank", t)

    def test_check_again_comes_first_when_the_audit_predates_the_apply(self):
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"run_now": True}):
            h = self.page(applied_at="2026-12-02T00:00:00+00:00")
        first_btn = re.search(r"<button[^>]*>([^<]*)</button>", h.split("<main", 1)[-1] if "<main" in h else h)
        self.assertEqual(first_btn.group(1), "Check again")
        self.assertLess(h.index(">Check again</button>"), h.index("score wrong"))
        self.assertIn("This list is from before the last Apply", text(h))
        # G14: the banner says it once; the lead's bullet and the section's text don't repeat it
        self.assertNotIn("Check again first", text(h))
        # G1 (round 26): the no-rank section still names the next step and each row has Explain
        self.assertIn("Press Check again above. A row still here after that has a group ranked only for another "
                      "source or resolution: Explain on the row shows which.", text(h))
        self.assertEqual(text(h).count("before the last Apply"), 1)

    def test_rename_is_hidden_where_the_name_has_group_and_codec(self):
        h = self.page({"lib": "radarr"})
        self.assertNotIn("Movie 0 for Rename", h)
        plain = h[h.index("id=200'>Plain Movie"):]
        self.assertIn(">Rename…</button>", plain[:plain.index("</tr>")])   # lacks the codec: Rename… stays
        self.assertTrue(S.name_has_group_codec(row("no_tier_match", "X", 1)))
        self.assertFalse(S.name_has_group_codec(row("x", "X", 1, name="X.1080p.HEVC-OTHER")))
        self.assertFalse(S.name_has_group_codec(row("x", "X", 1, name="X.1080p-SEV")))

    def test_no_stored_release_name_says_the_next_step(self):
        # G1: a plain next step (replace it from its title page, or leave it), the title page one press away, the
        # command line folded; never "this page has no button for it"
        h = self.page({"lib": "sonarr"})
        t = text(h)
        # said once (review 6, F2 3): the heading names it, the gray line under it only the rest (review 7, 8)
        self.assertIn("No stored release name Typical of season-pack imports: it scores from the file name only.", t)
        self.assertNotIn("No stored release name (typical of season-pack imports)", t)
        self.assertNotIn("Sonarr has no release name for these", t)
        self.assertIn("open the title and use Replace file… in the season's files list (or Search season). Or leave them: they still play fine", t)
        self.assertIn("replace a file from its title page, or leave it (it still plays fine)", t)
        self.assertNotIn("this page has no button for it", t)
        self.assertNotIn("command line only", t)
        self.assertIn(">Open the title →</a>", h)
        self.assertIn("href='/title?lib=sonarr&amp;id=300' aria-label='Open Show A S01'", h)
        radarr = S.no_release_name_words("Radarr", [row("no_release_name", "Film", 1)])
        self.assertIn("open the title and use Replace file… on its file", text(radarr))
        # names that lack the codec or group: Rename… on the row, and no "leave them" for a rename can fix them
        lacks = S.no_release_name_words("Sonarr", [row("no_release_name", "Show", 1, name="Show.S01-SEV")])
        self.assertIn("Rename… on the row adds them", text(lacks))
        self.assertNotIn("leave them", text(lacks))

    def test_rank_names_are_short_with_their_groups_on_hover(self):
        x = row("no_tier_match", "X", 1, tier="t5")
        with mock.patch.object(S, "tier_word", lambda t: "x265 Tier 5 (TAoE, NAN0, SQS, Vialle)"), \
                mock.patch.object(S, "tiers_data", lambda: {"x265_tiers": {"t5": {}}}):
            h = S.mismatch_now_should(x)
        self.assertIn("<b class=nw title='x265 Tier 5 (TAoE, NAN0, SQS, Vialle)'>x265 Tier 5</b>", h)

    def test_tables_line_up_and_drop_an_empty_tick_column(self):
        h = self.page({"lib": "radarr"})
        self.assertIn(S.MM_COLS_NOSEL, h)                         # M19: one tickable row: no bulk bar, no tick column
        h = self.page({"lib": "radarr", "kind": "no_tier_match"})
        self.assertIn(S.MM_COLS_NOSEL, h)                         # no row has one: no tick-box column
        self.assertNotIn("<th class=sel>", h)
        self.assertIn("col.mm-file{width:50%}", S.CSS)

    def test_the_import_links_keep_the_library(self):
        ic = {"at": "2026-12-01T00:00:00+00:00", "instances": {"sonarr": {"checked": 4, "rows": [
            {"title": "A", "problems": ["no audio track"]},
            {"title": "B", "problems": ["audio is French, not English"]}]}}}
        h = S.render_import_check(ic, "sonarr")
        self.assertIn("/fix?area=language&amp;lib=sonarr", h)
        self.assertIn("/fix?area=import&amp;lib=sonarr", h)
        self.assertEqual(S.render_import_check(ic, "radarr"), "")   # never another library's count under a filter
        self.assertIn("/fix?area=language'", S.render_import_check(ic))


class Rows(unittest.TestCase):
    """1.F69, 7.5, 7.F21, 7.F20, 4.F9"""
    def test_group_sort_then_title(self):
        rows = [row("x", "Zed", 1, group="AAA"), row("x", "Alpha", 2, group="BBB"), row("x", "Beta", 3, group="AAA")]
        got = [r["title"] for r in sorted(rows, key=S.MISMATCH_SORTS["group"])]
        self.assertEqual(got, ["Beta", "Zed", "Alpha"])

    def test_rank_names_and_no_rank_words(self):
        h = S.mismatch_now_should(dict(row("no_tier_match", "X", 1, tier="sev"), score=4400))
        self.assertIn("no rank format matched (score 4,400 from other formats)", text(h))
        self.assertIn("x265 SEV", text(h))
        self.assertNotIn("→ sev", text(h))
        self.assertIn("(score 0)", text(S.mismatch_now_should(row("x", "X", 1))))
        x = dict(row("scores_as_x264", "X", 1), x264_formats=["x264 Tier 1"], score=1000)
        self.assertIn("x264 Tier 1 (+1,000)", text(S.mismatch_now_should(x)))
        self.assertEqual(S.group_display_name("sev"), "SEV")
        self.assertEqual(S.group_display_name("NotAGroupX"), "NotAGroupX")

    def test_one_name_per_cause(self):
        self.assertEqual(S.MISMATCH_CAUSE_SHORT["no_tier_match"], S.FILTER_WORDS["no_tier_match"].lower()[:1]
                         + S.FILTER_WORDS["no_tier_match"][1:])
        self.assertNotIn("tier", T.MISMATCH_CAUSES["no_tier_match"])
        full = report()
        h = S.render_mismatches(full, lambda n, c, r: [], None, "", {"lib": "radarr"}, LIBS, full=full)
        self.assertIn("· x265 file matches no rank</summary>", h)

    def test_the_cap_sits_with_its_button(self):
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            h = S.bulk_rename_form("/mismatches", False, "f1", "radarr")
        self.assertRegex(h, r"<span class=nw><button[^>]*>Rename selected…</button> <span class='mut cap'>up to 10 "
                            r"titles ·</span><span class='mut nohint'>tick titles to rename</span> <span class=mut>"
                            r"<a [^>]*>Select the first 10</a></span></span></form>")
        # bulk-bar-placement (round 26): Select all (n) sits inside the nowrap span with the button
        # the cap hides while nothing is ticked; the button stays, grayed, with "tick titles to rename"
        self.assertIn("section.fold:not(:has(input.bsel:checked)) form.bulk.stick span.cap{display:none}", S.CSS)
        self.assertIn("section.fold:not(:has(input.bsel:checked)) form.bulk.stick button:not(.whole){opacity:.5;"
                      "pointer-events:none}", S.CSS)
        self.assertIn("section.fold:has(input.bsel:checked) form.bulk.stick span.nohint{display:none}", S.CSS)
        self.assertNotIn("form.bulk.stick button{display:none}", S.CSS)
        self.assertIn("Select the first 10", h)
        self.assertNotIn("Select all in this section", h)
        # G6: ten or fewer titles: Select all (n); none: no select link at all
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            self.assertIn(">Select all (3)</a>", S.bulk_rename_form("/mismatches", False, "f1", "radarr", 3))
            self.assertIn(">Select the first 10</a>", S.bulk_rename_form("/mismatches", False, "f1", "radarr", 11))
            none = S.bulk_rename_form("/mismatches", False, "f1", "radarr", 0)
        self.assertNotIn("Select", none.replace("Selected in this section", ""))
        self.assertEqual(S.BULK_RENAME_NONE, "Tick at least one title, then press Rename selected.")

    def test_select_the_first_10_ticks_ten(self):
        rad = [row("scores_as_x264", f"Film {i}", 10 + i, name=f"Film.{i}.1080p-SEV") for i in range(15)]
        mm = {"at": "2026-12-01T00:00:00+00:00", "instances": {"radarr": {"app": "radarr", "counts": {
            "scores_as_x264": 15}, "rows": rad}}}
        q = {"select_all": "radarr"}
        h = S.render_mismatches(mm, lambda n, c, r: [], None, "", q, LIBS, full=mm)
        self.assertEqual(h.count("title='Select for Rename selected…' checked>"), S.BULK_RENAME_MAX)
        self.assertEqual(h.count("class=bsel "), 15)


class RenameConfirm(unittest.TestCase):
    """4.F8"""
    files = [{"file": 1, "old": "Film.2001.1080p.BluRay.x265-SEV.mkv", "new": "Film (2001) Bluray-1080p.mkv"},
             {"file": 2, "old": "Other.mkv", "new": "Other (2002) [x265]-SEV.mkv"}]

    def test_losses_are_named(self):
        self.assertEqual(S.rename_losses(*[self.files[0][k] for k in ("old", "new")]),
                         ["the release group (SEV)", "the codec (x265)"])
        self.assertEqual(S.rename_losses("a.x265-SEV.mkv", "b [x265]-SEV.mkv"), [])

    def test_single_rename_warns_before_the_table(self):
        f = {"do": "rename", "instance": "radarr", "item": "1", "title": "Film"}
        t = S.confirm_flat(S.act_confirm_text(f, {"files": self.files}, naming_todo=True))
        self.assertIn("naming format doesn't carry the codec and the release group yet", t)
        self.assertIn("href='/naming'", t)
        self.assertIn("1 new name loses what Radarr/Sonarr scores by", text(t))
        self.assertLess(t.index("loses"), t.index("<table>"))
        t = S.confirm_flat(S.act_confirm_text(f, {"files": self.files[1:]}, naming_todo=False))
        self.assertNotIn("class=warn", t)

    def test_bulk_confirm_warns_for_the_library(self):
        done = [(("radarr", "1", ""), "Film", self.files)]
        t = S.confirm_flat(S.bulk_rename_confirm_text(done, [], ["radarr"]))
        self.assertIn("The naming format of radarr doesn't carry", t)
        self.assertIn("loses the release group (SEV) and the codec (x265)", text(t))


class NamingScope(unittest.TestCase):
    """4.F10"""
    def test_step_one_lists_covered_and_left_out(self):
        rp = {"libraries": ["radarr", "sonarr"], "skipped": {"radarr-uhd": "read_only", "sonarr-kids": "not_primary"}}
        t = text(S.naming_scope_html(rp))
        self.assertIn("Covers 2 libraries: radarr, sonarr.", t)
        self.assertIn("Read only (file names left as they are): radarr-uhd", t)
        self.assertIn("not marked as your main Movies or TV library: sonarr-kids", t)
        self.assertEqual(S.naming_scope_html({}), "")

    def test_mis_scored_files_no_longer_says_the_naming_fix_does_them_all(self):
        full = report()
        h = S.render_mismatches(full, lambda n, c, r: [], None, "", {}, LIBS, full=full)
        self.assertNotIn("does them all", h)
        self.assertNotIn("every file at once", S.MISMATCH_FIX_DEFAULT + "".join(S.MISMATCH_CAUSE_FIX.values()))


class RenamePlanScope(RV.Base):
    """4.F10 and 4.F7 in arrtool: rename-plan says which libraries it left out and why, and set-format keeps the old
    format (after journaling it)"""
    def test_plan_lists_skipped_libraries_and_hashes(self):
        rc, out = self.run_cmd(T.cmd_rename_plan, all_instances=False)
        self.assertEqual(rc, 0, out)
        rp = T.read_json_quiet(os.path.join(self.model.state_dir, "rename-plan.json"))
        self.assertIn("radarr", rp["hash"])
        sk = rp["skipped"]
        for n, c in self.model.c["instances"].items():
            if n in rp["naming"]:
                continue
            if n in sk:
                self.assertEqual(sk[n], "read_only" if not self.model.rename_ok(n) else "not_primary", n)

    def test_set_format_records_the_old_format_after_the_journal(self):
        rc, out = self.run_cmd(T.cmd_rename_apply, apply=True, set_format=True, pilot=None, limit=None, pause=0,
                               all_instances=True)
        self.assertEqual(rc, 0, out)
        rec = T.read_json_quiet(os.path.join(self.model.state_dir, T.RENAME_FORMAT))
        self.assertTrue(rec)
        for n, r in rec.items():
            self.assertEqual(len(r["hash"]), 16)
            self.assertTrue(all(isinstance(v, str) for v in r["old"].values()))
        # the same hash rename-plan writes: the Naming fix keeps step 2 done
        self.run_cmd(T.cmd_rename_plan, all_instances=True)
        rp = T.read_json_quiet(os.path.join(self.model.state_dir, "rename-plan.json"))
        for n in rec:
            if n in rp["hash"]:
                self.assertEqual(rp["hash"][n], rec[n]["hash"])


PLAN = {"made": "2026-12-09T10:00:00", "libraries": ["sonarr", "radarr"], "skipped": {"radarr-uhd": "read_only"},
        "hash": {"sonarr": "aaaaaaaaaaaaaaaa", "radarr": "bbbbbbbbbbbbbbbb"},
        "naming": {"sonarr": {"standardEpisodeFormat": ["{Series Title} {Quality Full}", "{Series Title} [x265]-G"]},
                   "radarr": {"standardMovieFormat": ["{Movie Title} {Quality Full}", "{Movie Title} [x265]-G"]}},
        "order": [{"instance": "sonarr", "id": 1, "title": "Silo", "monitored": True},
                  {"instance": "radarr", "id": 2, "title": "Dune", "monitored": True}]}


def naming_st(**kw):
    st = {"plan": PLAN, "order": PLAN["order"], "pilots": {}, "checked": {}, "pilot_ok": [],
          "pending_format": PLAN["naming"], "format_set": [], "format_old": {}, "format_at": {}, "ms_search": [],
          "run": {}, "auth_on": True, "sweep_busy": False}
    st.update(kw)
    return st


class NamingSteps(unittest.TestCase):
    """1.F16, 4.F25, 3.F18, 7.F5, 4.F7"""
    def test_steps_never_go_backwards_after_the_pilot(self):
        old = {"sonarr": {"standardEpisodeFormat": "{Series Title} {Quality Full}"},
               "radarr": {"standardMovieFormat": "{Movie Title} {Quality Full}"}}
        st = naming_st(format_set=["radarr", "sonarr"], format_old=old,
                       format_at={"sonarr": "2026-12-09T11:00:00"},
                       pilots={"sonarr": {"hash": "aaaaaaaaaaaaaaaa", "title": "Silo", "at": "2026-12-09T12:00:00"}},
                       run={"kind": "rename-pilot", "rc": 0, "at": "2026-12-09T12:00:00"})
        h = S.render_naming(st)
        t = text(h)
        self.assertIn("Set the naming format (done)", t)
        self.assertNotIn("Set the format…", h)
        # the second library's pilot can still run: the picker is there
        self.assertIn("name=i aria-label='Title to rename first'", h)
        self.assertIn("Dune (radarr)", t)
        self.assertIn("Undo: set it back to the old format", t)
        self.assertIn("{Movie Title} {Quality Full}", t)

    def test_the_smallest_title_is_the_suggested_pilot(self):
        """1.3.0 (F7-8): the first one could be a show of hundreds of files"""
        order = [{"instance": "sonarr", "id": 1, "title": "Long Show", "monitored": True, "files": 240},
                 {"instance": "sonarr", "id": 2, "title": "Off Air", "monitored": False, "files": 1},
                 {"instance": "sonarr", "id": 3, "title": "Short Show", "monitored": True, "files": 6}]
        h = S.render_naming(naming_st(order=order, pending_format={}))
        self.assertIn("<option value=2>(suggested) Short Show (sonarr, 6 files)</option><option value=0>Long Show", h)
        self.assertEqual(h.count("(suggested)"), 1)

    def test_a_cut_list_of_files_says_so(self):
        for n, said in ((50, False), (51, True)):
            t = S.naming_confirm_text("rename-pilot", naming_st(), {"i": 0, "files": [{"old": "a", "new": "b"}] * n})
            self.assertEqual(t.count("<td class=rnow>"), 50)
            self.assertEqual("50 of 51 files listed; all of them are renamed." in t, said)

    def test_one_library_set_lets_its_pilot_run(self):
        h = S.render_naming(naming_st(format_set=["sonarr"]))
        self.assertIn("Silo (sonarr)", text(h))
        self.assertNotIn("Dune (radarr)", text(h))
        self.assertIn("Set the format…", h)                      # radarr still waits for step 2

    def test_state_reads_the_format_record(self):
        with tempfile.TemporaryDirectory() as sd:
            with open(os.path.join(sd, "rename-plan.json"), "w") as fh:
                json.dump(PLAN, fh)
            with open(os.path.join(sd, T.RENAME_FORMAT), "w") as fh:
                json.dump({"sonarr": {"hash": "aaaaaaaaaaaaaaaa", "at": "2026-12-09T10:30:00",
                                      "old": {"standardEpisodeFormat": "o"}},
                           "radarr": {"hash": "stale-hash-xxxxx", "at": "2026-12-09T10:30:00", "old": {}}}, fh)
            svc = types.SimpleNamespace(state_dir=sd, cfg={"instances": {"sonarr": {"app": "sonarr"},
                                                                         "radarr": {"app": "radarr"}},
                                                           "plex": {"url": "http://plex.local:32400"}},
                                        page_write_state=lambda: {}, auth_on=lambda: True,
                                        sweep_alive=lambda: False, sweep_lock_held=lambda: False)
            svc.ms_search_bases = lambda: S.Service.ms_search_bases(svc)
            svc.naming_state = lambda: S.Service.naming_state(svc)
            st = S.Service.naming_state(svc)
            self.assertEqual(st["format_set"], ["sonarr"])
            self.assertEqual(st["format_old"], {"sonarr": {"standardEpisodeFormat": "o"}})
            self.assertEqual(st["ms_search"], [("Plex", "http://plex.local:32400")])
            self.assertFalse(S.Service.naming_format_todo(svc, "sonarr"))
            self.assertTrue(S.Service.naming_format_todo(svc, "radarr"))
            self.assertIsNone(S.Service.naming_format_todo(svc, "radarr-uhd"))

    def test_a_queued_step_grays_the_buttons_and_shows_only_itself(self):
        run = {"kind": "rename-plan", "rc": 0, "at": "2026-12-09T09:00:00", "lines": ["old output line"],
               "summary": "RENAME PLAN: 2 titles", "queued": True, "queued_kind": "rename-format"}
        h = S.render_naming(naming_st(run=run))
        self.assertIn("is queued", h)
        self.assertNotIn("old output line", h)
        for b in re.findall(r"<button[^>]*>", h.split("class='step", 1)[1]):
            self.assertIn("disabled", b)

    def test_pilot_find_opens_the_media_server(self):
        h = S.pilot_find_html("Silo", [("Plex", "http://plex.local:32400")])
        self.assertIn("href='http://plex.local:32400/web/index.html#!/search?query=Silo' target=_blank rel=noopener", h)
        self.assertIn("↗", h)
        self.assertNotIn("/find", h)
        self.assertIn("Search for Silo in Plex, Jellyfin or Emby", text(S.pilot_find_html("Silo", [])))
        h = S.render_naming(naming_st(format_set=["sonarr", "radarr"], ms_search=[("Jellyfin", "http://jf.local")],
                                      pilots={"sonarr": {"hash": "h", "title": "Silo", "at": "2026-12-09T12:00:00"}}))
        self.assertIn("http://jf.local/web/#/search.html?query=Silo", h)

    def test_set_format_confirm_shows_examples_and_the_old_format_as_undo(self):
        t = S.naming_confirm_text("rename-format", naming_st(), {})
        self.assertIn("<table class=nex>", t)                    # the example names
        self.assertIn("token by token", t)
        self.assertIn("Set it back to:", t)
        self.assertIn("{Series Title} {Quality Full}", t)
        self.assertNotIn("/backups", t)
        self.assertNotIn("backup taken", t)
        for kind, meta in (("rename-pilot", {"i": 0, "files": []}), ("rename-batch", {"limit": 10})):
            self.assertNotIn("/backups", S.naming_confirm_text(kind, naming_st(pilot_ok=["sonarr"]), meta))

    def test_header_has_no_backup_undo_link(self):
        self.assertNotIn("/backups", " ".join(x[0] for x in S.PAGE_TOOLS["Naming fix"]))


class NamingPageServed(A.PageBase):
    """1.F16 through the page: after Set the format and a pilot run, step 2 stays done"""
    def test_after_the_pilot_step_two_stays_done(self):
        self.start()
        self.svc.sweep_alive = lambda: False
        sd = self.svc.state_dir
        os.makedirs(sd, exist_ok=True)
        with open(os.path.join(sd, "rename-plan.json"), "w") as fh:
            json.dump(PLAN, fh)
        h = self.html(self.set_password())
        self.assertIn("Set the format…", self.req("GET", "/naming", h)[1].decode())
        with open(os.path.join(sd, T.RENAME_FORMAT), "w") as fh:
            json.dump({n: {"hash": PLAN["hash"][n], "at": "2026-12-09T11:00:00", "old": {}} for n in PLAN["hash"]}, fh)
        self.svc.page_write = {"kind": "rename-pilot", "rc": 0, "at": "2026-12-09T12:00:00"}
        body = self.req("GET", "/naming", h)[1].decode()
        self.assertNotIn("Set the format…", body)
        self.assertIn("Title to rename first", body)


class BigDemoAgrees(unittest.TestCase):
    """1.10 on the big demo: Status, To fix, Mis-scored files, Tasks and Trends count the same files"""
    @classmethod
    def setUpClass(cls):
        from _bigdemo import big_demo
        cls.demo = big_demo()

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def get(self, path):
        from _bigdemo import get, text as t
        st, page = get(self.demo.port, path)
        self.assertEqual(st, 200, path)
        return page, t(page)

    def test_five_pages_agree(self):
        mm = self.demo.svc.mismatches()
        c = S.mismatch_counts(mm, self.demo.svc.libs())
        n, words = c["files"], S.mismatch_count_words(c)
        self.assertGreater(n, 100)
        # 1.1.2 (decision 6): Status no longer lists the areas (its verdict links to To fix)
        self.assertIn(words, self.get("/fix?area=misscored")[1])
        self.assertIn(f"{words} score wrong", self.get("/mismatches")[1])
        self.assertIn(f"{n:,} mis-scored files", self.get("/system/tasks")[1])
        self.assertIn(f"Mis-scored {n:,}", self.get("/trends")[1])

    def test_managed_libraries_are_never_not_checked(self):
        _, t = self.get("/mismatches")
        m = re.search(r"not checked: ([^.]*)\.", t)
        self.assertTrue(m)
        for n in m.group(1).split(", "):
            self.assertTrue(n.endswith(" (Read only)"), n)
            self.assertEqual((self.demo.svc.libs()[n[:-len(" (Read only)")]] or {}).get("mode"), "protect", n)
        self.assertNotIn("not in the last audit", t)
        _, t = self.get("/mismatches?lib=sonarr")
        # live review (library-13): the shared library notice, and the read-only libraries still named
        self.assertRegex(t, r"Showing sonarr only · Show every library Showing [\d,]+ of the [\d,]+ mis-scored files")
        self.assertRegex(t, r"not checked: [^.]*\(Read only\)")
        self.get("/mismatches?lib=")                               # clear the remembered library

    def test_naming_step_one_lists_the_libraries(self):
        _, t = self.get("/naming")
        self.assertIn("Covers 2 libraries: radarr, sonarr.", t)
        self.assertIn("Left out", t)


if __name__ == "__main__":
    unittest.main()
