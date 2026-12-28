"""1.1.0 screenshot review, round 3 (review3-fix-2: B1, B2, B6, B8, B11, C14, C15, C21). To fix's mid-list What to
do is a sub-heading row with its Select all at its right, and row buttons sit at the top of their rows; narrow
columns stop wrapping (Queue's Why, Upgrade search's kinds and limits, Profiles' "on Apply", the title page's Files);
the formats map marks the Steps tab, says "Choose on Changes →", lines its tables up and words a score-only change
right; Storage says one fact a line, a short Stage: Efficient and the hubs' tabs; Wanted's headline comes first and
its footnote last; the phone's sort rows, short rows and Queue's Needs you help. The CSS is in
ui/css/28-review3-layout.css: the rules are checked here, the look in a browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_ux106_c import row  # noqa: E402
from test_ux_tables_phones import LIBS, qrow  # noqa: E402
from test_wizard_ladder_map import CFG, PD, lib  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "28-review3-layout.css"))


class Wiring(unittest.TestCase):
    def test_the_file_is_served_and_uses_tokens_only(self):
        self.assertIn("28-review3-layout.css", S.css_files())
        self.assertIn("div.wctl{", S.CSS)
        self.assertNotRegex(CSS, r"#[0-9a-fA-F]{3,8}\b|rgba?\(")         # colors are tokens
        self.assertNotIn("--violet", CSS)


class ToFixShapes(unittest.TestCase):
    def test_a_band_is_a_sub_heading_row_with_select_all_at_its_right(self):
        rows = [row("hdr", "A", fix="Shared advice."), row("hdr", "B", fix="Shared advice."),
                row("hdr", "C", fix="Other advice."), row("hdr", "D", fix="Other advice.")]
        h = S.render_fix(rows, area="hdr")
        bands = re.findall(r"<tr class=grp>.*?</tr>", h, re.S)
        self.assertEqual(len(bands), 2)
        self.assertIn("<b>What to do:</b>", bands[0])       # review 5 (C4): said once per section
        self.assertNotIn("<b>What to do:</b>", bands[1])
        for b in bands:
            # its words, then the group's Select all as the last thing in the row (the same place every time)
            self.assertRegex(b, r"<div class=bgrp><div class=bgtx>(?:<b>What to do:</b> )?[^<]*</div><a class=bsel-g "
                                r"[^>]*>Select these 2</a></div>")
        self.assertIn("table.fixt tr.grp>td{background:transparent;border-left:0;", CSS)
        self.assertIn("justify-content:space-between", CSS.split("table.fixt tr.grp div.bgrp{", 1)[1][:120])
        self.assertIn("form.bulk span.bsall{text-align:right}", CSS)

    def test_row_boxes_are_full_width_and_buttons_top(self):
        self.assertIn("table.fixt :is(div.fxone,div.fxadv){max-width:none}", CSS)
        self.assertIn("table.fixt td.act.fx,table.tfiles td.act.fx{vertical-align:top}", CSS)


class NarrowColumns(unittest.TestCase):
    def test_fake_row_has_remove_more_and_explain(self):
        cell = S.queue_act_cell(qrow(3, "fake"), LIBS, None, "q-y")
        before, _, menu = cell.partition("class=rmenu")
        self.assertIn("Remove…", before)
        self.assertNotIn("Remove and blocklist…", before)
        self.assertIn("Remove and blocklist…", menu)
        self.assertIn("Explain", cell)
        wide = CSS.split("@media (min-width:1280px){col.qc-dl", 1)[1][:80]
        self.assertIn("col.qc-act{width:300px}", wide)

    def test_lanes_and_files_and_profiles(self):
        self.assertIn("section#lanes table td:first-child span[title]{white-space:nowrap}", CSS)
        self.assertIn("section#lanes table td:last-child{white-space:nowrap}", CSS)
        self.assertIn("table.tfiles td.act.fx,table.tfiles:has(td.act.fx) th.act{width:1%;min-width:0}", CSS)
        src = _testenv.getsource(S.tool_sets_cell)
        self.assertIn("<span class=nw>on Apply</span>", src)          # never a lone "Apply" on its own line


class FormatsMap(unittest.TestCase):
    def test_steps_tab_short_links_and_fixed_columns(self):
        h = S.render_wizard_map(PD, CFG, plan_rc=0)
        hub = re.search(r"<div class=hub role=navigation aria-label='Setup pages'>.*?</div>", h).group(0)
        self.assertIn("<a href='/setup' aria-current=page>Setup</a>", hub)      # 1.1.2: the hub's first tab is named as the hub
        self.assertNotIn("<a href='/wizard' aria-current=page>", hub)
        self.assertIn(">Choose on Changes →</a>", h)
        self.assertNotIn(">Keep it scored as it is, or Stop scoring it, on Changes</a>", h)
        self.assertIn("title='Keep it scored as it is, or Stop scoring it'", h)
        self.assertIn("<colgroup class=wmcols><col class=wm-f><col class=wm-s><col class=wm-d><col class=wm-c>"
                      "</colgroup>", h)
        self.assertIn("table.wmap:has(>colgroup.wmcols){table-layout:fixed;width:100%}", CSS)

    def test_a_ladder_format_whose_score_changes_says_so(self):
        same = {"name": "LQ", "scores": [["HD-1080p", -10000, -10000]], "fate": "ladder"}
        moved = {"name": "x265 Tier 8", "scores": [["1080p", 600, 800]], "fate": "ladder"}
        self.assertEqual(S.wiz_map_fate(same), ("Kept", "Already the ladder's. No change."))
        word, t = S.wiz_map_fate(moved)
        self.assertEqual(word, "Kept")
        self.assertNotIn("No change", t)
        self.assertEqual(t, "The format is already the ladder's. Only its score in the profiles changes.")   # review 8 (8)
        m = dict(lib()["map"], formats=[moved])
        h = S.render_wizard_map({"libraries": [lib(map=m)]}, CFG, plan_rc=0)
        self.assertIn("1080p: 600 → 800", h)
        self.assertNotIn("No change.", h)


class Storage(unittest.TestCase):
    def test_headline_one_fact_a_line(self):
        files = [{"size": 10e9, "codec": "x264", "lib": "a"}, {"size": 5e9, "codec": "x265", "lib": "b"}]
        h = S.storage_hogs_summary(files, {"a": {"mode": "tiered"}, "b": {"mode": "protect"}})
        self.assertNotIn("; ", S.html.unescape(re.sub(r"<[^>]+>", "", h)))
        self.assertEqual(h.count("<br>"), 3)                            # 1.2.11: what upgrades saved has its own line
        self.assertRegex(h, r"</b> \(1 file in Read only libraries, which Trends doesn't count\)\.<br>10.GB of it is "
                            r"x264[^<]*\.<br>To free space now")
        # without x264: the total and the two links are three lines
        h = S.storage_hogs_summary([{"size": 5e9, "codec": "x265"}])
        self.assertEqual(h.count("<br>"), 2)

    def test_short_button_said_once(self):
        ov = {"radarr": ["Keep", "Efficient"]}
        b = S.overlay_buttons(ov, "radarr", 7, "Oak Tree", 2020, short=True)
        self.assertIn(">Stage: Efficient</button>", b)
        self.assertIn(">Stage: Keep this copy</button>", b)
        self.assertNotIn("prefer smaller", b)
        self.assertIn("Stage: Efficient (prefer smaller)", S.overlay_buttons(ov, "radarr", 7, "Oak Tree", 2020))

    def test_tabs_and_library_names(self):
        h = S.render_storage({"view": "quarantine"}, {})
        self.assertIn("<div class=hub role=navigation aria-label='Storage views'>", h)
        self.assertNotIn("<div class=tabs><a href='/storage", h)
        libs = {"radarr": {"mode": "tiered"}, "sonarr-4k": {"mode": "tiered"}}
        f = S.efficient_missing_html(["radarr", "sonarr-4k"], libs, {})
        self.assertIn("<span class=nw>sonarr-4k</span>", f)
        self.assertIn("table.hogs.cards td.q{display:grid;grid-template-columns:34% 1fr;column-gap:3%", CSS)


class Wanted(unittest.TestCase):
    def test_headline_first_controls_one_row_footnote_last(self):
        a = {"app": "radarr", "at": "2026-12-18T10:00:00", "missing": {"total": 1, "rows": [
            {"title": "Oak Tree", "year": 2020, "id": 1}]}, "cutoff": {"total": 0, "rows": []}, "calendar": []}
        z = {"app": "radarr", "at": "2026-12-18T10:00:00", "missing": {"total": 0, "rows": []},
             "cutoff": {"total": 0, "rows": []}, "calendar": []}
        h = S.render_wanted(None, None, ["radarr", "radarr-4k"], every=[("radarr", a), ("radarr-4k", z)])
        lead = h.index("class=pans")
        ctl = h.index("<div class=wctl>")
        self.assertLess(lead, ctl)
        self.assertRegex(h, r"<div class=wctl><div class='qf sub' role=navigation aria-label='Wanted lists'>.*?"
                            r"</div><div class='qf")                       # the list switch, then Sort, one row
        self.assertLess(h.index(" id=missing"), h.index("class='mut wzero'"))


class PhoneRows(unittest.TestCase):
    def test_sort_rows_and_short_rows(self):
        self.assertIn("div.qf>span.sdef{font-size:12.5px;font-weight:600;", CSS)
        self.assertIn("@media (max-width:760px){div.qf.sortp{flex-wrap:nowrap;overflow-x:auto;", CSS)
        self.assertIn(".toolbar .tb:not(:has(>:nth-child(5))){flex-wrap:wrap;", CSS)
        self.assertIn("html.js .tchart .tcbar{flex-wrap:wrap;", CSS)

    def test_queue_needs_you_usenet_why_is_folded(self):
        rep = S.clean_report("queue", {"at": "2026-12-09T03:00:00", "rows": [qrow(1, "needs_you", protocol="usenet")],
                                       "normal": [], "delayed": []})
        h = S.render_queue(rep, "report only", "cmd", libs=LIBS)
        part = h[h.index("id='q-needs_you'"):]
        intro = part[part.index("<p class=mut>"):]
        self.assertNotIn("Remove Completed", intro[:intro.index("</p>")])
        self.assertIn("<details class='hmore qusnet'><summary>Why a Usenet download has no Import…</summary>", part)


class HogsScoreHeader(unittest.TestCase):
    def test_score_points_header_may_wrap(self):
        self.assertIn("table.cards.hogs th.num:last-child{white-space:normal}", CSS)


if __name__ == "__main__":
    unittest.main()
