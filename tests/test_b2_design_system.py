"""1.0.8 package B2: the design system and wayfinding. Button roles in one stylesheet block, color with one meaning
each, the section pills (To fix, and the long pages page() gives them to), the bulk bar's CSS count, Read more on long
advice, Status as triage (Review N problems, the x265 share and Disk tiles) and the sidebar's foot. Offline.
Run: python3 -m unittest discover -s tests -v

About the CSS-string assertions in this file: they pin whole rules of the shipped stylesheet on purpose. They protect
the design system's promises (one block that says what each button role looks like, color that means one thing)
against a later edit or merge that drops or rewords a rule, and a failure means "read the rule you changed", not "the
layout is broken". The real guard of the layout is tools/layout_check.py (Chrome, run before a release, and by
test_layout_check where Chrome exists); when you change a rule on purpose, update the string after layout_check
passes."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_status_page import status  # noqa: E402


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


def b2_css():
    """the B2 block of the stylesheet (the last word on every rule it names)"""
    return S.CSS[S.CSS.index("button.pri.rowpri,table:not(.fixt) td :is(button.pri,a.btn.pri){background:var(--btn)"):]


class SectionIndex(unittest.TestCase):
    def test_pills_counts_current_zero_and_top(self):
        h = S.section_index([("/a#x", "Mis-scored files", 3, True, True), ("/a#y", "Audio <language>", 0, False, True),
                             ("/a#z", "Tags", "2 notes", False, False), ("#w", "Where", None, False, False)], "Here")
        self.assertTrue(h.startswith("<div class=sidx role=navigation aria-label='Here'>"))
        self.assertIn("<a class='sp cur hot' href='/a#x' aria-current=true>Mis-scored files <b class=c>3</b></a>", h)
        # an empty section is quiet (never "hot"), and every word is escaped
        self.assertIn("<a class='sp z' href='/a#y'>Audio &lt;language&gt; <b class=c>0</b></a>", h)
        self.assertIn("<a class='sp' href='/a#z'>Tags <span class=c>2 notes</span></a>", h)
        self.assertIn("<a class='sp' href='#w'>Where</a>", h)
        self.assertTrue(h.endswith("<a class='sp top' href='#top'>Top ↑</a></div>"))
        self.assertEqual(S.section_index([]), "")

    def test_counts_take_thousands_separators(self):
        self.assertIn("<b class=c>1,234</b>", S.section_index([("#a", "A", 1234, False, False)]))

    def test_auto_index_reads_the_sections(self):
        body = ("<section id=one><h2>One <span class=mut>(1,204)</span></h2></section>"
                "<section class=fold id='two'><details open><summary><h2>Two</h2></summary></details></section>"
                "<section><h2>No id</h2></section><section id=three><p>no heading</p></section>"
                "<section id=four><h2>Four &amp; more</h2></section>")
        h = S.auto_section_index("Apps", body)
        self.assertIn("<a class='sp' href='#one'>One <b class=c>1,204</b></a>", h)
        self.assertIn("href='#two'>Two</a>", h)
        self.assertIn("href='#four'>Four &amp; more</a>", h)
        self.assertNotIn("No id", h)
        self.assertNotIn("#three", h)
        self.assertEqual(S.auto_section_index("Status", body), "")         # a page that isn't listed
        self.assertEqual(S.auto_section_index("Settings", body), "")       # Settings needs four
        self.assertEqual(S.auto_section_index("Apps", body + S.section_index([("#a", "A", 1, 0, 0)])), "")

    def test_page_puts_the_row_above_the_first_card(self):
        body = "<p class=lead>x</p>" + "".join(f"<section id=s{i}><h2>S{i}</h2></section>" for i in range(3))
        h = S.page("Apps", body)
        self.assertEqual(h.count("class=sidx"), 1)
        self.assertLess(h.index("<p class=lead>"), h.index("class=sidx"))
        self.assertLess(h.index("class=sidx"), h.index("<section id=s0>"))
        self.assertNotIn("class=sidx", S.page("Status", body))

    def test_help_gets_the_row(self):
        h = S.render_help()
        self.assertIn("<a class='sp' href='#where'>Where is what</a>", h)
        self.assertIn("href='#words'>Words, A–Z</a>", h)


class FixPills(unittest.TestCase):
    def test_the_tab_row_jumps_in_page_with_the_heading_counts(self):
        rows = [row("queue", "A"), row("queue", "B"), row("misscored", "C")]
        h = S.render_fix(rows, tab="problems")
        self.assertNotIn("class=arealinks", h)
        self.assertIn("<div class=sidx role=navigation aria-label='Problems: sections'>", h)
        # each pill's count is its section's (the heading's), and it opens a folded section (at=) on this page
        self.assertIn("<a class='sp hot' href='/fix?tab=problems&amp;at=queue#queue'>Downloads that need you "
                      "<b class=c>2</b></a>", h)
        self.assertIn("href='/fix?tab=problems&amp;at=misscored#misscored'>Mis-scored files <b class=c>1</b></a>", h)

    def test_suggestions_counts_are_not_amber_and_an_area_page_links_out(self):
        h = S.render_fix([row("hdr", "A"), row("newgroups", "B")], tab="suggestions")
        self.assertIn("<a class='sp' href='/fix?tab=suggestions&amp;at=hdr#hdr'>4K HDR <b class=c>1</b></a>", h)
        one = S.render_fix([row("hdr", "A"), row("newgroups", "B")], area="hdr")
        self.assertIn("<a class='sp cur' href='/fix?area=hdr' aria-current=true>4K HDR", one)
        self.assertIn("<a class='sp' href='/fix?area=newgroups'>", one)


class BulkBar(unittest.TestCase):
    def test_the_bar_counts_the_ticks_in_css(self):
        h = S.render_fix([row("hdr", "A"), row("hdr", "B", "radarr-4k")], area="hdr")
        # the count is read out too (no aria-hidden): "N ticked:" is the bar's first words once a row is ticked
        self.assertIn("<span class=tkn></span><span class='mut tksel'>Selected in this section:</span>", h)
        self.assertIn("<span class='mut tkoff'>Tick rows first. </span>", h)
        css = b2_css()
        self.assertIn("section:has(form.bulk){counter-reset:tk}section:has(form.bulk) input.bsel:checked"
                      "{counter-increment:tk}", css)
        self.assertIn("section:has(input.bsel:checked) form.bulk span.tkn::before{content:counter(tk) ' ticked'}", css)
        # the faded buttons while nothing is ticked are the bar's earlier rule, still in place
        self.assertIn("section.fold:not(:has(input.bsel:checked)) form.bulk.stick button:not(.whole){opacity:.5;"
                      "pointer-events:none}", S.CSS)


class ReadMore(unittest.TestCase):
    def test_short_advice_shows_whole(self):
        self.assertEqual(S.read_more("Do the thing."), "")
        self.assertEqual(S.read_more("One. Two. " + "x" * 300), "")          # two sentences: shown whole

    def test_long_advice_gets_its_switch(self):
        long_ = "First sentence here. Second one follows. Third says more. " * 6
        a, b = S.read_more(long_), S.read_more(long_)
        self.assertRegex(a, r"^<input type=checkbox class=rmt id=rmo-\d+ aria-label='Read the whole advice'>"
                            r"<label class=rml for=rmo-\d+ aria-hidden=true>Read more</label>$")
        self.assertNotEqual(re.search(r"id=(rmo-\d+)", a).group(1), re.search(r"id=(rmo-\d+)", b).group(1))
        css = b2_css()
        self.assertIn(":is(p,div.fxone):has(+input.rmt:not(:checked)){display:-webkit-box;-webkit-line-clamp:3;", css)
        self.assertNotIn("max-width:75ch", css)               # round 18: never a 75ch column

    def test_a_folded_advice_keeps_its_links_out_of_the_fold(self):
        long_ = ("First sentence here. Second one follows, see Settings → Rules. Third says more. " * 4)
        h = S.fix_advice_block(long_, "<p><b>What to do:</b> ", "</p>")
        folded, _, rest = h.partition("<input type=checkbox class=rmt")
        self.assertNotIn("<a ", folded)                              # nothing to Tab to inside the clamp
        self.assertIn("Settings → Rules", folded)
        self.assertIn("<div class='mut rmgo'>Go to: <a href='", rest)
        # short advice: no fold, its link stays in the words
        self.assertIn("<a href=", S.fix_advice_block("See Settings → Rules.", "<p>", "</p>"))
        self.assertIn("-webkit-box-orient:vertical;overflow:clip}", S.CSS)

    def test_long_advice_shows_its_first_sentence_and_the_steps_behind_read_more(self):
        # the owner's call (1.0.10): advice over ADVICE_STEPS_LONG keeps rows short, its steps folded in a <details>
        t = "Start with the queue. " + " ".join(f"Step {i} says what to do, see Settings → Rules." for i in range(12))
        self.assertGreater(len(t), S.ADVICE_STEPS_LONG)
        h = S.fix_advice_block(t, "<p><b>What to do:</b> ", "</p>")
        self.assertTrue(h.startswith("<div class=fxp><b>What to do:</b> Start with the queue.<details class=fxmore>"
                                     "<summary>Read more <span class=mut>(12 steps)</span></summary><ul class=fxsteps>"))
        self.assertTrue(h.endswith("</ul></details></div>"))
        self.assertIn("<a href=", h)                                   # links stay in the steps (hidden while closed)
        self.assertNotIn("class=rmt", h)
        r = S.fix_advice_block(t, "<div class=fxone><b>What to do:</b> ", "</div>")
        self.assertTrue(r.startswith("<div class=fxone><b>What to do:</b> Start") and r.endswith("</details></div>"))
        self.assertIn("details.fxmore>summary{", S.CSS)

    def test_three_sentences_read_as_a_first_line_and_steps(self):
        t = "Queue cleaning would remove these. Remove… on the row takes one out. For a torrent, see Settings → Rules."
        h = str(S.advice_steps_html(t))
        self.assertTrue(h.startswith("Queue cleaning would remove these.<ul class=fxsteps><li>Remove… on the row"))
        self.assertEqual(h.count("<li>"), 2)
        self.assertIn("<a href=", h)                                   # its Settings place still a link
        self.assertEqual(str(S.advice_steps_html("One. Two.")), "One. Two.")
        # a <p> block becomes a div (a list can't sit in a <p>)
        self.assertTrue(S.fix_advice_block(t, "<p><b>What to do:</b> ", "</p>").startswith(
            "<div class=fxp><b>What to do:</b> Queue cleaning"))
        # script off: the bulk bar sticks to the window's foot ticked or not on a wide window; on a phone only while
        # ticked. With script (1.1.0 review A2) it sticks only while ticked on every width
        self.assertEqual(S.CSS.count("form.bulk.stick{position:static"), 2)
        self.assertIn("html.js section.fold:not(:has(input.bsel:checked)) form.bulk.stick{position:static;", S.CSS)
        self.assertIn("@media (max-width:47.5em){section:not(:has(input.bsel:checked)) form.bulk.stick{position:static}",
                      S.CSS)

    def test_a_long_shared_advice_box_carries_it(self):
        long_ = "First sentence here. Second one follows. Third says more. " * 6
        h = S.render_fix([row("hdr", "A", fix=long_), row("hdr", "B", "radarr-4k", fix=long_)], area="hdr")
        # 1.1.2 (F5-10): its first sentence, the rest behind one More (a <details>: no script)
        self.assertRegex(h, r"<div class=howto><div><div class=fxp><b>What to do:</b> First sentence here\. <details "
                            r"class=fxmore><summary>More")


class Roles(unittest.TestCase):
    def test_one_block_sets_the_roles(self):
        css = b2_css()
        # a row's main action is a plain outline button (never the green tonal one), More is quiet
        self.assertIn("button.pri.rowpri,table:not(.fixt) td :is(button.pri,a.btn.pri){background:var(--btn);"
                      "color:var(--hi);border-color:var(--btnb)", css)
        self.assertIn(":is(button,a.btn).q:not([disabled]),label.rmb{background:transparent;border-color:transparent;",
                      css)
        # filled red only on a confirm page
        self.assertIn("button.danger{background:transparent;color:var(--bad);border-color:var(--bad)}", css)
        self.assertIn(":is(.dlg-f,.dlg) button.danger,:is(.dlg-f,.dlg) button.danger:hover{background:var(--bad);", css)
        # a button that is off is dashed and gray, not only faded
        self.assertIn("button[disabled]:not(.zz):not(.zz),button[disabled]:not(.zz):not(.zz):hover{opacity:1;"
                      "background:transparent;border-style:dashed;", css)
        # a link to another page is never filled
        self.assertIn("a.btn:not(.pri):not(.del):not(.amber):not(.danger):not(.ib):not(.q){background:transparent;"
                      "color:var(--link);", css)

    def test_run_now_and_check_again_are_quiet(self):
        h = S.run_now_cell("audit", {"run_now": True}, "/fix", "Check again", "small")
        self.assertIn("<button class='small q' aria-label='Check again: ", h)
        self.assertIn("<button class='q'", S.run_now_cell("audit", {"run_now": True}))

    def test_turning_the_cloudflare_cache_off_is_not_green(self):
        self.assertIn("<button class='small sec'>Turn the Cloudflare cache off…</button>", _testenv.service_source())


class Color(unittest.TestCase):
    def test_problems_amber_to_decide_gray(self):
        css = b2_css()
        self.assertIn("ol.todo>li.prob{border-left-color:var(--amber)}ol.todo>li.th.prob{color:var(--warn)}", css)
        self.assertIn("ol.todo>li.dec{border-left-color:var(--line2)}", css)
        self.assertNotIn("var(--violet)", css)

    def test_warning_paragraphs_are_text_with_an_amber_bar(self):
        self.assertIn(":is(section,.content,details,.dlg-b,form)>:is(p,div).warn{color:var(--text);border-left:3px "
                      "solid var(--amber);", b2_css())

    def test_x264_ranks_never_the_warning_amber(self):
        root = S.CSS[S.CSS.index(":root{"):]
        root = root[:root.index("}")]
        toks = dict(re.findall(r"--([\w-]+):([^;]+)", root))
        for r in ("x1", "x2", "x3", "tlq"):
            self.assertNotIn(toks[r], (toks["amber"], toks["warn"], toks["bad"]), r)
        self.assertEqual(toks["tbad"], "var(--tlq)")


class StatusTriage(unittest.TestCase):
    def test_review_button_leads_and_the_gauge_left_the_hero(self):
        h = S.needs_you_html(status(to_fix={"queue": 2, "misscored": 1, "hdr": 3}, strip={"x265_pct": 75.0}))
        # 1.1.2 (decision 6): the verdict's counts are the links (one line), no button row under them
        self.assertIn("<a class=vlk href='/fix?tab=problems'><span class=nw><em>3</em> problems</span></a>", h)
        self.assertIn("<a class=vlk href='/fix?tab=suggestions#to-decide'>1 list to decide</a>", h)
        self.assertNotIn("class=hgo", h)
        self.assertNotIn("class='gauge", h)
        ideas = S.needs_you_html(status(to_fix={"hdr": 3}))
        self.assertIn("<a class=vlk href='/fix?tab=suggestions#to-decide'><span class=nw><em>1</em> list to decide</span>",
                      ideas)
        self.assertNotIn("Review", ideas)
        self.assertNotIn("class=hgo", S.needs_you_html(status()))

    def test_x265_share_and_disk_tiles(self):
        t = S.status_tiles(status(strip={"x265_pct": 75.0}, disk_left={"lib": "radarr", "free": 2.5e12, "days": 30}))
        self.assertIn("<a class='tile ' href='/trends'><span>x265 share</span><b>75%</b><span>of your files</span></a>",
                      t)
        self.assertIn("<a class='tile warn' href='/trends' title='radarr: the library whose disk fills first, at the "
                      "last 30 days&#x27; rate'><span>Disk</span><b>2.5\xa0TB free</b><span>about 4 weeks left at this "
                      "rate</span></a>", t)
        calm = S.status_tiles(status(disk_left={"lib": "radarr", "free": 9e12, "days": None}))
        self.assertIn("<span>Disk</span><b>9\xa0TB free</b><span>not filling up</span>", calm)
        self.assertNotIn("Disk", S.status_tiles(status()))

    def test_disk_left_picks_the_first_to_fill(self):
        libs = {"a": {"free_now": 5e12, "days_left": 90}, "b": {"free_now": 9e12, "days_left": 20},
                "c": {"free_now": 1e12, "days_left": None}}
        self.assertEqual(S.disk_left(libs), {"lib": "b", "free": 9e12, "days": 20})
        self.assertEqual(S.disk_left({"c": {"free_now": 1e12, "days_left": None},
                                      "d": {"free_now": 3e12, "days_left": None}}), {"lib": "c", "free": 1e12,
                                                                                     "days": None})
        self.assertIsNone(S.disk_left({"e": {"free_now": None}}))
        self.assertIsNone(S.disk_left({}))

    def test_a_long_tile_line_is_cut_at_a_word(self):
        st = status(jobs={"verify": {"rc": 1, "summary": "the nightly config check could not read the library "
                                                          "because the key is missing from the settings page"}})
        t = S.status_tiles(st)
        m = re.search(r"<span>Config check</span><b>failed</b><span>([^<]*)</span>", t)
        self.assertTrue(m.group(1).endswith("…"), m.group(1))
        self.assertLessEqual(len(m.group(1)), S.TILE_SUB_MAX + 1)
        self.assertFalse(m.group(1)[:-1].endswith(" "))


class SidebarFoot(unittest.TestCase):
    def test_three_lines_each_a_link_with_words(self):
        h = S.nav_foot({"sweep": "running", "report_only": True, "disk": {"lib": "a", "free": 2e12, "days": 20}})
        self.assertIn("<a href='/search#sweep'><i class='dot ok' aria-hidden=true></i>Upgrade search: running</a>", h)
        self.assertIn("<a href='/settings?tab=general#report-only' class=ron><i class='dot warn' aria-hidden=true></i>"
                      "Pause all changes: on</a>", h)
        self.assertIn("<a href='/trends'><i class='dot warn' aria-hidden=true></i>Disk: 2\xa0TB free, about 3 weeks "
                      "left</a>", h)
        quiet = S.nav_foot({"sweep": "off", "report_only": False, "disk": {"free": 9e12, "days": None}})
        self.assertIn("<i class='dot ' aria-hidden=true></i>Upgrade search: off", quiet)
        self.assertIn("Pause all changes: off</a>", quiet)
        self.assertIn("Disk: 9\xa0TB free</a>", quiet)
        self.assertEqual(S.nav_foot(None), "")
        self.assertEqual(S.nav_foot({}), "")

    def test_the_sidebar_carries_it(self):
        h = S.nav_html("/", badges={"foot": {"sweep": "waiting"}})
        self.assertIn("</div><div class=nfoot aria-label='At a glance' role=group><a href='/search#sweep'>", h)
        self.assertTrue(h.endswith("</div></nav>"))
        self.assertNotIn("nfoot", S.nav_html("/"))


if __name__ == "__main__":
    unittest.main()
