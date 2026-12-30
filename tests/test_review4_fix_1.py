"""1.1.0 screenshot review, round 4 (review4-fix-1: B1 to B9, the desktop layout). To fix's What to do at a section's
top is one look (the tinted box) whether the whole section shares it or it heads the first group, a group's select
link says "Select these N" and the section's "Select all N in this section" counts what it ticks, a band repeats no
first sentence an earlier band said (4K HDR), and every row's own box has one right edge; one disabled-button look
(the Plex card's off button is dashed like every other); Trends' metric picker is the segmented control; the page
head's buttons hold their icon and label in the middle; row buttons and tick boxes sit on the first line; a series'
episode table keeps its File cell on one line and Search at the right; narrow columns get room (Profiles, a title's
Audio, Queue's Why); the Upgrades timeline lines up, Leaving Soon's removed table is full width, Tasks' pill is the
short "Only reads"; Templates' Stage buttons are one size and the TRaSH score keeps clear of the next column. The CSS
is in ui/css/30-review4-desktop.css: the rules are checked here, the look in a browser (measured at 1280 and 1440)."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_ux106_c import row  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "30-review4-desktop.css"))
CSS27 = _testenv.read(os.path.join(ROOT, "ui", "css", "27-review3-visual.css"))


def section(html, area):
    s = html[html.index(f"id='{area}'"):]
    return s[:s.index("</section>")]


class Wiring(unittest.TestCase):
    def test_the_file_is_served_and_uses_tokens_only(self):
        self.assertIn("30-review4-desktop.css", S.css_files())
        self.assertIn("table.fixt tr:first-child+tr.grp div.bgrp{", S.CSS)
        self.assertNotRegex(CSS, r"#[0-9a-fA-F]{3,8}\b|rgba?\(")         # colors are tokens
        self.assertNotIn("--violet", CSS)


class ToFixWhatToDo(unittest.TestCase):
    """B1"""
    ROWS = [row("hdr", "A", fix="Shared advice."), row("hdr", "B", fix="Shared advice."),
            row("hdr", "C", fix="Other advice."), row("hdr", "D", fix="Other advice.")]

    def test_the_first_band_is_the_section_top_box(self):
        # the table's first row (after its hidden head) is the first group's What to do: drawn as the .howto box,
        # with no rule above it; a later band stays a sub-heading row with its rule
        self.assertIn("table.fixt tr:first-child+tr.grp>td{padding:0 0 10px;border-top:0;background:transparent}", CSS)
        box = CSS.split("table.fixt tr:first-child+tr.grp div.bgrp{", 1)[1].split("}", 1)[0]
        self.assertIn("background:var(--surf2)", box)
        self.assertIn("border-left:3px solid var(--line2)", box)
        self.assertIn("padding:8px 12px", box)
        h = S.render_fix(self.ROWS, area="hdr")
        t = h[h.index("<table class='cards fixt'>"):]
        # the head row, then the first band: the selector's shape on the page
        self.assertRegex(t, r"^<table class='cards fixt'><tr><th class=pk>.*?</tr><tr class=grp>")

    def test_a_group_selects_these_n_and_the_section_counts_all(self):
        h = S.render_fix(self.ROWS, area="hdr")
        self.assertEqual(h.count(">Select these 2</a>"), 2)
        self.assertNotIn("in this group", h)
        sec = section(h, "hdr")
        ticks = len(re.findall(r"<input type=checkbox form=bh-hdr ", sec))
        self.assertEqual(ticks, 4)
        self.assertIn("aria-label='Select all 4 in this section: 4K HDR'>Select all 4 in this section</a>", sec)

    def test_one_row_keeps_the_plain_words(self):
        h = S.hide_form("/fix", "/fix?area=x#x", False, area="x", n=1)
        self.assertIn(">Select all in this section</a>", h)
        self.assertIn(">Select all 7 in this section</a>", S.hide_form("/fix", "/fix?area=x#x", False, area="x", n=7))
        self.assertIn(">Clear the ticks</a>", S.hide_form("/fix", "/fix?area=x#x", True, area="x", n=7))

    def test_a_band_never_repeats_an_earlier_bands_first_sentence(self):
        said = set()
        a = S.hdr_fix(["labeled 2160p but the video is 1920x800: not a 4K file"])
        b = S.hdr_fix(["labeled 2160p but the video is 1920x1040: not a 4K file"],
                      blocked="this library may rename files and nothing else")
        self.assertEqual(S.band_words(a, said), a)
        self.assertTrue(b.startswith("Use Interactive Search for a real 4K copy"))
        self.assertEqual(S.band_words(b, said), b)       # 1.1.3 (FIX-9): each starts with its own action
        c = a.split(". ")[0] + ". Another reason."
        self.assertEqual(S.band_words(c, said), "Another reason.")
        # a band whose only sentence was said is kept whole (never empty)
        self.assertEqual(S.band_words("Radarr/Sonarr counts this smaller video as 4K.", said),
                         "Radarr/Sonarr counts this smaller video as 4K.")
        rows = [row("hdr", t, fix=a) for t in ("A", "B")] + [row("hdr", t, fix=b) for t in ("C", "D")]
        h = S.render_fix(rows, area="hdr")
        self.assertEqual(h.count("Radarr/Sonarr counts this smaller video as 4K."), 1)
        self.assertIn("Set to 1080p… isn&#x27;t offered here", h)

    def test_a_band_repeats_a_warning(self):
        """1.2.1: the look before a delete was left out where an earlier band had asked for it"""
        for s in ("Compare it in your player.", "Once the torrent stops seeding, remove it in the torrent client.",
                  "Optimizearr can't check that the files of b are on the disk: open the title there first.",
                  "Don't delete a whole copy: some of these files are one file.", "If you still watch it, monitor season 2.",
                  "Keep one copy: delete the other in its app."):
            said = {s}
            self.assertEqual(S.band_words(s + " Then the rest.", said), s + " Then the rest.")
        self.assertEqual(S.band_words("Press Set to… and it asks first. The rest.", {"Press Set to… and it asks first."}), "The rest.")

    def test_a_rows_own_box_has_one_right_edge(self):
        self.assertIn("table.fixt :is(div.fxone,div.fxadv){box-sizing:border-box;max-width:min(100%,36rem)}", CSS)


class OneOffLook(unittest.TestCase):
    """B2: the Plex card's off button has the dashed look every off button has"""
    def test_no_solid_dimmed_override(self):
        self.assertNotIn("section.msempty div.pline.offbtn>button[disabled]", CSS27)
        self.assertNotIn("offbtn", CSS)
        self.assertIn("button[disabled]:not(.zz):not(.zz),button[disabled]:not(.zz):not(.zz):hover{opacity:1;"
                      "background:transparent;border-style:dashed;", S.CSS)
        self.assertIn("<div class='pline offbtn'><button type=button disabled>", S.turn_on_off_html(2))


class TrendsPicker(unittest.TestCase):
    """B3"""
    def test_segmented_track(self):
        self.assertIn("html.js .tchart .tcbar:not(.tclegs){display:inline-flex;", CSS)
        track = CSS.split("html.js .tchart .tcbar:not(.tclegs){display:inline-flex;", 1)[1].split("}", 1)[0]
        self.assertIn("background:var(--surf2);border:1px solid var(--line);border-radius:12px", track)
        on = CSS.split("html.js .tchart .tcbar:not(.tclegs)>button[aria-pressed=true]{", 1)[1].split("}", 1)[0]
        self.assertIn("box-shadow:0 0 0 1px var(--accent)", on)
        opt = CSS.split("html.js .tchart .tcbar:not(.tclegs)>button:is([aria-pressed]){", 1)[1].split("}", 1)[0]
        self.assertIn("border:0;", opt)              # never the dashed off look
        self.assertNotIn("dashed", CSS.split("/** B3", 1)[1].split("/** B4", 1)[0].split("*/", 1)[1])
        # the series key keeps its own look (tclegs)
        self.assertIn("html.js .tchart .tcbar.tclegs>button.tcleg[aria-pressed=false]", S.CSS)


class HeadButtons(unittest.TestCase):
    """B4"""
    def test_icon_and_label_centered(self):
        self.assertIn("@media (min-width:47.5625em){.toolbar .tb form.tba>button,.toolbar .tb form.tba>button:has(.wt),"
                      ".toolbar .tb a.tbact{\njustify-content:center;padding-top:0;padding-bottom:0}", CSS)


class RowsAndColumns(unittest.TestCase):
    def test_b5_first_line(self):
        self.assertIn("@media (min-width:47.5625em){table.cards td.act.fx{vertical-align:top}", CSS)
        self.assertIn("table.lsin div.tw>input.bsel{align-self:flex-start;margin-top:2px}", CSS)

    def test_b6_episodes(self):
        self.assertIn("table.eps:has(td.act.fx button .wt) :is(th.act,td.act.fx){width:1%;min-width:0}", CSS)
        self.assertIn("table.eps div.fp{flex-wrap:nowrap}", CSS)
        self.assertIn("table.eps td.act.fx .acts{justify-content:flex-end;margin-block:-6px}", CSS)

    def test_b7_profiles_set_by_is_two_lines(self):
        src = _testenv.getsource(S.tool_sets_cell)
        self.assertIn('f" ({cell})"', src)       # review 5 (C7): "scores and language on Apply (your settings ↓)"
        self.assertNotIn('"<br>"', src)
        self.assertIn("table.pft:has(th.pfa) tr:first-child>th:nth-child(6){width:8.75rem;white-space:nowrap}", CSS)

    def test_b7_audio_and_queue(self):
        self.assertIn("table.tfiles td[data-label=Audio] div.v>div.mut::before{content:\" · \"}", CSS)
        self.assertIn("grid-template-columns:minmax(0,1.7fr)\nminmax(0,.8fr) minmax(0,2.6fr) minmax(0,1.1fr)", CSS)
        self.assertIn("@media (min-width:80em){col.qc-dl{width:17%}col.qc-st{width:13em}}", CSS)

    def test_b8_timeline_leaving_soon_tasks(self):
        self.assertIn("ol.chain span.cwhen{display:inline-block;min-width:7em}", CSS)
        self.assertIn("table.lsout{width:100%}", CSS)
        self.assertIn("table.tasks:not(.toff) th:nth-child(1){width:32%}", CSS)
        self.assertIn("@media (max-width:47.5em){table.tasks span.jbadge[data-why]::after{content:\" (\" "
                      "attr(data-why) \")\"}}", CSS)

    def test_b8_tasks_pill_is_short_and_says_why_in_more(self):
        j = {"writes": False, "writes_off": "all changes are paused"}
        b = S.job_badge_html("queue-clean", j)
        self.assertIn(">Reports only for now</span>", b)            # review 5 (A2)
        self.assertIn("title='Reports only for now: all changes are paused.'", b)
        self.assertIn("data-why='all changes are paused'", b)
        jlog = "<div class=jlog><a href='/system/logs?job=queue-clean'>log</a></div>"
        h = S.task_name_html("queue-clean", jlog, j)
        self.assertIn("<details class=jmore><summary>More</summary><div class=mut>Reports only for now: all changes are "
                      "paused."
                      "</div><div class=mut>", h)
        # a writer that changes things, and a job that only ever reads, say nothing more
        self.assertNotIn("Reports only for now", S.task_name_html("queue-clean", jlog, {"writes": True}))
        self.assertNotIn("Reports only for now", S.task_name_html("audit", jlog, {}))

    def test_b9_templates(self):
        self.assertIn("table.tfmt td form.ctl>button.stg{height:auto;min-height:32px;padding:6px 14px;font-size:14px;"
                      "line-height:1.3}", CSS)
        self.assertIn("@media (min-width:47.5625em){table.tfmt tr>:nth-child(2){padding-right:28px}}", CSS)


if __name__ == "__main__":
    unittest.main()
