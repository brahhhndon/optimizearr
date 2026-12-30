"""1.0.6 UI/UX round, package D: Library, Queue, Changes, Setup, the wizard and Explain.

- H6: the Disk space note fits its form (one line: "are counted once", a table: "share a row"); the Efficient fold
  names the libraries it is about.
- H7: Space hogs' phone card keeps the file's name; the phone's sorted pill shows its direction.
- M15: Changes' answer says the staged changes are in the plan, so its count and the sidebar's agree.
- M16: the Apply confirm says Renamed (yours, taken over) apart from Updated.
- M17: Explain's form and the wizard's Add one by hand have left-aligned labels in a short column.
- M18: a key field whose key is saved says so in its placeholder.
- M21: Wanted: Check again in the toolbar, a lead for Calendar and Collection gaps, each library tab's count.
- L2: the wizard stepper's connector, its blue helper cards, "Without them, it scans nothing.", the key store words.
- L5: Queue's Why capitalized, Explain's rank not said twice, Why not's Stage words and missing-episode count,
  Setup's count sentence.
- L7: "(see Diagnostics)" links to the card; file pills fit a phone line; the sweep bar over its words on a phone.
- L8: "Clear", "To fix", "Changes to apply has N staged changes", ffprobe explained, the 24-hour clock, Trends'
  not-audited library, the Copies summary dot.
- R2: Changes' summary strip with an early Apply… (the same form, endpoint and confirm page) and the per-library
  table folded.
- R7: Upgrades' looping card has its own buttons (the same ones as To fix); the calendar groups one release in
  several libraries.
- R8: a season's other buttons fold on a phone; Copies side by side stacks one library under the other on a phone.
- 9.3: Mis-scored says the rename boilerplate in full once, then a short line.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import S, big_demo, get, text  # noqa: E402

DEMO = BIG = None


def setUpModule():
    global DEMO, BIG
    DEMO = big_demo(state=None, unraid=False, big=False)
    BIG = big_demo(state="staged")


def tearDownModule():
    BIG.close()
    DEMO.close()


def page(d, path):
    st, h = get(d.port, path)
    assert st == 200, (path, st)
    return h


class H6DiskNote(unittest.TestCase):
    def test_line_form_says_counted_once(self):
        rows = [{"names": ["radarr", "sonarr"]}]
        self.assertIn("are counted once.", S.disk_rows_note(rows, table=False))
        self.assertNotIn("share a row", S.disk_rows_note(rows, table=False))
        self.assertIn("share a row.", S.disk_rows_note(rows))

    def test_efficient_fold_names_its_libraries(self):
        h = page(DEMO, "/storage?view=hogs")
        # 1.0.6 H6, then review 5: the title is true for the view (no row here has the button), the libraries named inside
        # review 6 (F1-9): the demo's radarr has an Efficient copy, so only sonarr-4k's rows lack the button: the one
        # library's line names it (several libraries: their names, each one's reason folded under them)
        # review 7 (12): a statement, then its reason as its own sentence
        self.assertIn("<p class=mut><b><bdi class=libn>sonarr-4k</bdi> rows have no Stage: Efficient button.</b> "
                      "Nothing to stage here: <bdi class=libn>sonarr-4k</bdi> is a 4K library", h)
        self.assertNotIn("No row here has a Stage: Efficient button", h)
        libs = {"radarr-4k": {"app": "radarr", "mode": "tiered"}, "sonarr-4k": {"app": "sonarr", "mode": "tiered"}}
        f = S.efficient_missing_html(["radarr-4k", "sonarr-4k"], libs, {})
        self.assertRegex(f, r"Why rows in <span class=nw>[\w-]+</span> and <span class=nw>[\w-]+</span> have no "
                            r"Stage: Efficient button<")
        self.assertRegex(f, r"<details class='hfold effmiss'><summary>.*?</summary><ul class=alist><li><b>[\w-]+</b>: ")
        self.assertIn("are counted once.", h)


class H7Hogs(unittest.TestCase):
    def test_phone_card_keeps_the_file_name(self):
        h = page(DEMO, "/storage?view=hogs")
        self.assertIn("<div class='mut hpb'>Interstellar.<wbr>2014.<wbr>1080p.<wbr>BluRay.<wbr>x264<span class=nwg>-CtrlHD.mkv"
                      "</span></div>", h)      # review5-crowding: wrap_name, breaks between parts only
        self.assertIn("div.hpb{display:none}", S.CSS)
        self.assertIn("table.hogs.cards div.hpb{display:block", S.CSS)

    def test_sorted_pill_shows_direction(self):
        head = "<a class='srt desc' href='/x?sort=size'>Size</a><a class='srt' href='/x?sort=t'>Title</a>"
        out = S.sort_pills(head)
        self.assertIn("Size <span aria-hidden=true>▼</span></a>", out)
        self.assertIn(">Title</a>", out)
        self.assertIn("▲", S.sort_pills("<a class='srt asc' href='/x'>Size</a>"))


class M15StagedCount(unittest.TestCase):
    def test_answer_counts_the_staged(self):
        pd = {"libraries": [{"changes": 3}, {"changes": 2}]}
        self.assertEqual(S.changes_ready_words(pd, {}, 2),
                         "Apply will make 5 changes in 2 libraries: review them, then press Apply. This plan "
                         "includes your 2 staged changes.")
        self.assertNotIn("staged", S.changes_ready_words(pd, {}, 0))
        self.assertIn("This plan includes your 1 staged change.", S.changes_ready_words(pd, {}, 1))

    def test_big_demo_says_it(self):
        self.assertIn("This plan includes your 2 staged changes.", text(page(BIG, "/changes")))


class M16RenamedUpdated(unittest.TestCase):
    def test_confirm_lines_split(self):
        libs = [{"instance": "radarr", "changes": 3, "summary": {"formats_updated": 1, "formats_renamed": 2},
                 "renamed_names": ["x265 Sev → x265 SEV"], "updated_names": ["x264 Tier 2"]}]
        out = S.apply_confirm_counts(libs)
        # 1.0.9 item 17: Renamed and Updated each on a line of their own, the names as chips
        self.assertIn("<div class=sc-names>Renamed: <ul class=sc-chips><li><span class=chip>x265 Sev → x265 SEV</span>"
                      "</li></ul></div><div class=sc-names>Updated: <ul class=sc-chips><li><span class=chip>x264 Tier 2"
                      "</span>", out)

    def test_big_demo_confirm(self):
        st, h = get(BIG.port, "/changes/apply", {"plan": BIG.svc.changes_status()["plan"]["at"]})
        self.assertEqual(st, 200)
        self.assertIn("Renamed: ", h)
        self.assertIn("Updated: <ul class=sc-chips><li><span class=chip>x264 Tier 2</span>", h)


class M17Forms(unittest.TestCase):
    def test_explain_and_add_by_hand(self):
        self.assertIn("<form method=get action='/explain' class=lfl>", page(DEMO, "/explain"))
        self.assertIn("class=lfl", page(DEMO, "/wizard?step=2"))
        self.assertIn("form.lfl{--lw:130px}", S.CSS)
        self.assertRegex(S.CSS, r"form\.lfl:not\(\.inline\)[^{]*\{text-align:left\}")


class M18Placeholders(unittest.TestCase):
    def test_saved_key_placeholder(self):
        self.assertEqual(S.wiz_key_placeholder({"state": "saved"}), S.WIZ_KEY_SAVED_PLACEHOLDER)
        self.assertEqual(S.wiz_key_placeholder({"state": "saved"}, user=True), S.WIZ_USER_SAVED_PLACEHOLDER)
        self.assertEqual(S.wiz_key_placeholder({"state": "unset"}), S.WIZ_KEY_PLACEHOLDER)
        self.assertIn(f"placeholder='{S.WIZ_KEY_SAVED_PLACEHOLDER}'", page(DEMO, "/wizard?step=2"))
        self.assertLessEqual(len(S.WIZ_KEY_SAVED_PLACEHOLDER), 24)     # fits the field, not cut off


class M21Wanted(unittest.TestCase):
    def test_check_again_in_the_toolbar(self):
        h = page(DEMO, "/wanted")
        self.assertRegex(h, r"fresh=1'[^>]*>.{0,400}Check again</")
        self.assertNotIn("(Check again)", text(h))
        self.assertIn("Checked ", text(h))

    def test_library_tabs_count(self):
        h = re.sub(r"</?bdi[^>]*>", "", page(DEMO, "/wanted?tab=calendar"))
        self.assertRegex(h, r"radarr<span class=sr> </span><span class=c>\d+</span>")
        self.assertIn("div.hub.wtabs .c{", S.CSS)

    def test_leads_per_tab(self):
        self.assertIn("in the next 14 days", text(page(DEMO, "/wanted?tab=calendar")))
        self.assertIn("releases", S.wanted_lead(0, 0, 2, tab="calendar", n_tab=3))
        self.assertIn("collection", S.wanted_lead(0, 0, 2, tab="gaps", n_tab=3).lower())


class L2Wizard(unittest.TestCase):
    def test_css(self):
        self.assertIn("ol.wsteps li.done+li.cur::before{background:linear-gradient(to right,var(--accent) 50%,"
                      "var(--line2) 50%)}", S.CSS)
        self.assertIn(".findpanel{border-left-color:var(--info)}", S.CSS)

    def test_words(self):
        h = page(DEMO, "/wizard?step=2")
        self.assertIn("this page's <span title='secrets.json, next to the config'>key store</span>", h)
        self.assertNotIn("<code>secrets.json</code>", h)
        self.assertIn("Without them, it scans nothing.", " ".join(str(v) for v in S.WIZ_JOB_NEEDS.values()))


class L5Wording(unittest.TestCase):
    def test_why_case(self):
        self.assertEqual(S.why_case("far too small"), "Far too small")
        self.assertEqual(S.why_case("x265 file"), "x265 file")

    def test_missing_episode_count(self):
        self.assertEqual(S.why_not_missing_count({"lane": "missing", "episodes": [1, 2, 3]}), 3)
        self.assertEqual(S.why_not_missing_count({"lane": "missing", "reason": "season 2 (4 episode(s))"}), 4)
        self.assertEqual(S.why_not_missing_count({"lane": "cutoff", "episodes": [1]}), 0)

    def test_stage_words(self):
        self.assertIn("Stage buttons wait on Changes to apply.", S.why_not_form())


class L7Links(unittest.TestCase):
    def test_diagnostics_link(self):
        self.assertEqual(S.diag_link("held (see Diagnostics)."), "held (see <a href='#diag'>Diagnostics</a>).")

    def test_css(self):
        self.assertIn("section.seasons .fp .pill{padding-inline:4px;font-size:11px}", S.CSS)
        self.assertIn("p.swprog>.dbar{display:block;width:100%", S.CSS)


class L8Words(unittest.TestCase):
    def test_toolbar_and_off_note(self):
        self.assertIn("To fix", [x[1] for x in S.PAGE_TOOLS["Upgrades"]])
        self.assertNotIn("On To fix", [x[1] for x in S.PAGE_TOOLS["Upgrades"]])
        self.assertIn("waits, until the 2 staged changes on <a href='/changes'>Changes to apply</a> are applied or discarded", S.turn_on_off_html(2))

    def test_clear_capitalized(self):
        import inspect
        src = _testenv.getsource(S)
        self.assertNotIn(">clear</a>", src)

    def test_calendar_clock(self):
        t = text(page(DEMO, "/wanted?tab=calendar"))
        # 1.0.6 V8: the zone is explained once (the UTC note), then only the clock
        self.assertIn("24-hour clock.", t)
        self.assertNotIn("Times in UTC", t)

    def test_trends_not_audited(self):
        h = page(DEMO, "/trends")
        self.assertRegex(h, r"data-label='Mis-scored' data-stk><div class=v><span class=mut>– not in the last audit</span>")

    def test_copies_dot(self):
        h = page(BIG, "/storage?view=copies")
        self.assertIn("<span class='mut cph'><span class=cpsep>· </span>", h)
        self.assertIn("section.fold.copies span.cpsep{display:none}", S.CSS)


class R2ApplyStrip(unittest.TestCase):
    def test_strip_and_fold(self):
        h = page(BIG, "/changes")
        strip = re.search(r"<div class=applystrip>(.*?)</div></div>", h, re.S)
        self.assertTrue(strip)
        # the same form as the bar's own Apply…: same endpoint, same one field, so the same confirm page and gate
        self.assertRegex(strip.group(1), r"<form method=post action='/changes/apply' class='applyform inline'>"
                                         r"<input type=hidden name=plan value='[^']+'><button class=pri>Apply…"
                                         r"</button></form>")
        self.assertIn("a confirm page comes next", strip.group(1))
        self.assertIn("<details class='hfold applyfold'", h)
        self.assertIn("What Apply changes, library by library", h)
        self.assertLess(h.index("applystrip"), h.index("applyfold"))
        # one filled green Apply… at the top: the box's own is plain while the strip has the primary one (step 3 at
        # the bottom keeps its own, as before)
        top = h[:h.index("<section id=apply")]
        self.assertEqual(top.count("<button class=pri>Apply…</button>"), 1)
        # 1.0.6 V1: the box under the table keeps its sentence, not a second Apply…; step 3's is secondary
        self.assertNotIn("<button>Apply…</button>", top)
        self.assertIn("<div class=mut><p>Apply the plan:</p><ol class=alist><li>Backups first.</li>", top)   # review 6: numbered
        self.assertEqual(h.count("<button class=pri>Apply…</button>"), 1)
        self.assertEqual(top.count("a confirm page comes next"), 1)

    def test_strip_apply_reaches_the_same_confirm(self):
        at = re.search(r"class=applystrip>.*?name=plan value='([^']+)'", page(BIG, "/changes"), re.S).group(1)
        st, h = get(BIG.port, "/changes/apply", {"plan": at})
        self.assertEqual(st, 200)
        self.assertIn("Apply 25 changes to 8 libraries?", h)          # with the profile settings (review 4, A1); review 6: sonarr's Keep copy

    def test_strip_reads_first_when_warned(self):
        o = S.render_apply_form
        S.render_apply_form = lambda cs, pl, short=False: "<form><button class=pri>Apply…</button></form>"
        try:
            pd = {"libraries": [{"instance": "radarr", "changes": 1}]}
            warned = S.apply_strip_html({}, {"at": "x"}, pd, {}, n_warn=1)
            plain = S.apply_strip_html({}, {"at": "x"}, pd, {}, n_warn=0)
            deletes = S.apply_strip_html({}, {"at": "x"}, dict(pd, deletes=[{}]), {}, n_warn=0)
        finally:
            S.render_apply_form = o
        self.assertIn("<a class=btn href='#applygo'>Read first, then Apply ↓</a>", warned)
        self.assertNotIn("<form", warned)
        self.assertIn("Read first, then Apply", deletes)
        self.assertIn("<button class=pri>Apply…</button>", plain)


class R7Upgrades(unittest.TestCase):
    def test_looping_card_has_buttons(self):
        h = page(DEMO, "/upgrades")
        card = re.search(r"<div class='acts uacts'>(.*?)</td>", h, re.S)
        self.assertTrue(card)
        self.assertIn("action='/act'", card.group(1))
        self.assertIn("name=back value='/upgrades#", card.group(1))
        self.assertRegex(h, r"More ways to fix (it|them) on To fix →")

    def test_calendar_groups_libraries(self):
        h = re.sub(r"</?bdi[^>]*>", "", page(DEMO, "/wanted?tab=calendar"))
        self.assertRegex(h, r"<div class=callibs><span class='pill lab'>sonarr[^<]*</span> <span class='pill lab'>"
                            r"sonarr[^<]*</span>")


class R8Seasons(unittest.TestCase):
    def test_season_fold(self):
        h = page(DEMO, "/title?lib=sonarr&id=103")
        self.assertRegex(h, r"<details class=ssn-more><summary>Season \d+ actions</summary><div class=ssn-mb>")
        self.assertIn("@supports selector(::details-content){@media (min-width:47.5625em){details.ssn-more{display:"
                      "contents}", S.CSS)

    def test_copies_stack(self):
        h = page(BIG, "/storage?view=copies")
        self.assertIn("<td data-l='Size'>", h)
        self.assertIn("table.sbs td::before{content:attr(data-l)", S.CSS)


class S93Mismatches(unittest.TestCase):
    def test_rename_said_once(self):
        h = page(DEMO, "/mismatches")
        self.assertEqual(h.count("Rename… on a row shows the new names and asks first"), 1)
        self.assertIn("Renaming fixes this one too (Rename… on a row, or the", h)     # review 8 (9): a group of one


if __name__ == "__main__":
    unittest.main()
