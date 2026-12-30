"""1.0.4 UX, package P31: color, phone layout and Help.

2.2 amber means "needs you" only (Findings has its own neutral blue pill, Ranks' "differs" is bold, selected chips and
Setup's "next" take the accent color, x264 bars and growth are gray); 2.F2 the phone-only Sort pills are hidden on a
wide screen and wrap on a phone; 2.F13 the Checksums fold reads; 2.F16 Wanted's library tabs fold into a select on a
phone; 3.F6 Help's "Where is what" lists every sidebar page; 3.F29 a glossary link's entry is highlighted;
7.F1 the upgrade search states Help lists are the ones the pages show, Held has one meaning; 7.F2 entries for the
Naming fix, Quality profile, Remux, Writers, Dictionarry and hardlinks; 7.F3 the upgrade search is defined with its
four kinds; 7.F8 the mover moves files.
Offline: made-up names only."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402
from _csscheck import css_has_rule, css_winner  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def gloss(term):
    return dict(S.GLOSSARY)[term]


class AmberMeansNeedsYou(unittest.TestCase):
    def test_2_2_findings_pill_is_not_the_needs_setup_pill(self):
        # review 3 (C17): amber (p-warn) like Status' Tasks tile for the same state; never p-find (needs setup, held)
        kind, pill = S.job_pill("audit", {"rc": 0, "summary": "AUDIT: 3 mis-scored files"}, {})
        if kind != "findings":
            kind, pill = S._job_pill("x", {"rc": 1, "summary": "found 2"}, 1, {"x": 1})
        self.assertEqual(kind, "findings")
        self.assertIn("pill p-warn", pill)
        self.assertNotIn("p-find", pill)

    def test_2_2_needs_setup_and_held_stay_amber(self):
        self.assertIn("p-find", S.job_pill("audit", {"rc": 0, "summary": "HELD: queue is full"})[1])
        j = {"rc": 2, "summary": "audit needs a radarr api key"}
        if S.needs_setup(j):
            self.assertIn("p-find", S.job_pill("audit", j)[1])

    def test_2_2_the_note_pill_has_a_color_that_is_not_amber(self):
        self.assertTrue(css_has_rule(".p-note", "background"))
        self.assertIn(".pill.p-note{--c:var(--link)}", S.CSS)

    def test_2_2_x264_is_gray_not_amber(self):
        self.assertNotIn("--x264:#e8a33a", S.CSS)
        self.assertNotIn("--x264:#9a5b00", S.CSS)
        self.assertIn("--x264:#a9b4c3", S.CSS)

    def test_2_2_selected_chip_is_the_accent_color(self):
        self.assertIn("a.chip.on{background:var(--accent);border-color:var(--accent);color:var(--onfill)}", S.CSS)

    def test_2_2_ranks_difference_is_bold_not_amber(self):
        d = {"library": "radarr", "libraries": ["radarr"], "variants": ["Efficient"], "own": ["Efficient"],
             "profiles": ["HD"], "notes": {}, "sole": {},
             "rows": [{"tier": "x265 Prof", "cf": "x265 Prof", "kind": "x265", "groups": ["Alpha"],
                       "scores": {"Standard": 100, "Efficient": 0}},
                      {"tier": "x265 Good", "cf": "x265 Good", "kind": "x265", "groups": ["Beta"],
                       "scores": {"Standard": 50, "Efficient": 50}}]}
        h = S._ladder_scores({"library": "radarr", "scores": d})          # 1.1.5: the Ladder's score per profile
        self.assertIn("<td class=num>100</td><td class=num><b>0</b></td>", h)
        self.assertIn("<td class=num>50</td><td class=num>50</td>", h)
        self.assertNotIn("warn", h)
        self.assertEqual(h.count("differs from Standard"), 1)               # said once, and it says bold (not amber)
        self.assertNotIn("Amber", h)

    def test_2_2_setup_next_pill_is_not_amber(self):
        h = get(DEMO.port, "/setup")[1]
        # Round 26 J18: the step marked next is the one that needs you now, so amber (p-warn), never p-find
        self.assertRegex(h, r"<span class='pill p-warn'>next</span>")
        self.assertNotRegex(h, r"p-find'>next")

    def test_2_2_growth_bars_are_gray(self):
        self.assertIn(".sbar.up>span{background:var(--x264)}", S.CSS)
        self.assertEqual(css_winner(".sbar.up>span", ".sbar.up>span", "background"), ".sbar.up>span")

    def test_2_2_tasks_page_findings_are_amber_on_the_big_demo(self):
        h = get(DEMO.port, "/system/tasks")[1]
        self.assertRegex(h, r"<a class='pill p-warn' href='[^']*'>Findings</a>")     # review 3 (C17)
        self.assertNotRegex(h, r"p-find'[^>]*>Findings")

    def test_2_2_no_amber_pill_on_a_neutral_state_in_the_big_demo(self):
        # what is left amber on these pages is a state that needs the owner: a missing setting, a held job, a wait
        for path in ("/ladder?scores=1", "/ladder?tab=own", "/trends", "/templates", "/setup"):
            h = get(DEMO.port, path)[1]
            for m in re.finditer(r"class='pill p-find'[^>]*>([^<]+)<", h):
                self.assertNotIn(m.group(1).strip().lower(), ("next", "findings", "ok", "done"), path)


class NeutralStatesAreGray(unittest.TestCase):
    def test_2_2_read_only_and_plain_waits_are_not_amber_on_the_big_demo(self):
        prof = get(DEMO.port, "/profiles")[1]
        self.assertNotRegex(prof, r"pill p-find'[^>]*>[Rr]ead only")
        # ranks-19 (1.1.2): the per-library "Read only" pill repeated the heading, so it is gone; none is amber
        q = get(DEMO.port, "/queue")[1]
        self.assertNotRegex(q, r"pill p-find'[^>]*>waiting to unpack")
        self.assertRegex(q, r"pill p-find'[^>]*>strike 2 of 3")      # a strike is a warning: it stays amber
        row = next(x for x in q.split("<tr ") if ">strike 2 of 3<" in x)
        self.assertEqual(row.lower().count("strike 2 of 3"), 1)      # 1.3.0: the sentence beside it doesn't say it again
        self.assertIn("if nothing comes in. Blocklisted and searched again. Removals are off.",
                      row.replace("</div><div class='qnext'>", " "))         # each sentence on a line of its own


class PhoneLayout(unittest.TestCase):
    def test_2_f2_sort_pills_hidden_on_wide_screens(self):
        self.assertEqual(css_winner("div.sortp", "div.qf", "display"), "div.sortp")

    def test_2_f2_sort_pills_show_on_a_phone(self):
        self.assertEqual(css_winner("div.sortp", "div.qf", "display", media="(max-width:47.5em)"), "div.sortp")
        self.assertIn("div.qf.sortp{flex-wrap:wrap;overflow-x:visible}", S.CSS)     # never cut off at 375px

    def test_2_f13_checksums_fold_is_readable(self):
        h = S.render_about({"versions": {"tool": "1.0.4", "tool_sha": "abc", "data_sha": "def", "config_sha": "123"}},
                           {})
        self.assertIn("<ul class=cksum>", h)
        self.assertIn("details.hmore>ul.cksum{margin:6px 0;padding-left:18px;color:var(--text)", S.CSS)
        self.assertNotIn("<ul class=mut><li>Optimizearr:", h)

    def test_2_f16_wanted_libraries_fold_into_a_select(self):
        h = get(DEMO.port, "/wanted?lib=radarr")[1]
        self.assertRegex(h, r"<div class='hub wtabs( wmany)?'")
        self.assertIn("<form class=wsel method=get action='/wanted'>", h)
        self.assertRegex(h, r"<select name=lib>.*<option value=''>All libraries</option>.*<option value='radarr' selected>")
        self.assertIn("div.hub.wtabs{display:none}", S.CSS)
        self.assertIn("form.wsel{display:none}", S.CSS)

    def test_2_f16_the_select_keeps_the_sort(self):
        h = get(DEMO.port, "/wanted?lib=radarr&sort=oldest")[1]
        form = re.search(r"<form class=wsel.*?</form>", h, re.S)
        self.assertTrue(form)
        if "oldest" in S.WANTED_SORT_LABELS:
            self.assertIn("name=sort value='oldest'", form.group(0))

    def test_2_f16_one_library_has_no_select(self):
        h = S.render_wanted(None, None, ["radarr"])
        self.assertNotIn("form class=wsel", h)

    def test_2_f16_every_library_view_selects_all(self):
        h = get(DEMO.port, "/wanted?all=1")[1]
        self.assertRegex(h, r"<option value='' selected>All libraries</option>")


class HelpPage(unittest.TestCase):
    def test_3_f6_where_is_what_lists_every_sidebar_page(self):
        rows = {u: (n, d) for n, u, d in S.HELP_WHERE}
        every = [u for u, _ in S.NAV_MAIN] + [u for _, items in S.NAV_MORE for u, _ in items]
        for u in every:
            self.assertIn(u, rows, u)
        self.assertIn(S.SETTINGS_LANDING_HREF, rows)
        for n, u, d in S.HELP_WHERE:
            self.assertTrue(d.strip(), f"{u} has no sentence")
        self.assertEqual(rows["/setup"][0], "Setup (under System)")
        h = get(DEMO.port, "/help")[1]
        for u in every:
            self.assertIn(f"<dt><a href='{u}'>", h)

    def test_3_f29_a_glossary_entry_has_a_target_style(self):
        self.assertIn("dl.gloss dt:target", S.CSS)
        self.assertIn("dl.gloss dt:target+dd", S.CSS)
        h = get(DEMO.port, "/help")[1]
        self.assertIn("<dt id='upgrade-search'>", h)

    def test_7_f1_upgrade_search_states_match_the_pages(self):
        text_ = gloss("Upgrade search states")
        for word in ("Searching", "Between runs", "Quiet hours", "Limit reached", "Waiting on a safety check", "Paused",
                     "Held", "Stopped by you", "Off"):
            self.assertIn(word + ":", text_)
        # every state word the pages use is in the list
        for st, raw in (("running", ""), ("off", ""), ("paused", "nightly verify"), ("stopped", "ended cleanly"),
                        ("waiting", "restarts at 04:00"), ("waiting", "quiet hours (01:00 - 06:00)"),
                        ("error", "verify failed (exit 1)")):
            word = S.sweep_reason_words(st, raw)[0]
            self.assertIn(word.split(" ")[0].lower(), text_.lower(), word)
        self.assertNotIn("Waiting: between batches", text_)
        for word in ("Finishing its batch", "Stopped on an error"):
            self.assertIn(word + ":", text_)
        # the words _sweep_state's labels start with are all in the list
        for st, raw in (("stopping", ""), ("stopping", "verify"), ("error", "")):
            self.assertIn(S.sweep_reason_words(st, raw)[1].split(" ")[0].lower(), text_.lower())
        self.assertEqual(S.CSS.count("div.sortp{display:none}"), 1)

    def test_7_f1_held_has_one_meaning(self):
        held = gloss("Held")
        self.assertIn("job", held)
        self.assertIn("upgrade search", held)
        self.assertIn("config check", held)

    def test_7_f2_entries_for_the_missing_words(self):
        for term in ("Naming fix", "Quality profile", "Remux", "Writers", "Dictionarry", "Hardlink"):
            self.assertIn(term, dict(S.GLOSSARY), term)
            self.assertIn(S.gloss_id(term), S.GLOSSARY_IDS)
        self.assertIn("seeding", gloss("Hardlink"))
        self.assertNotIn("not being seeded", gloss("Hardlink"))

    def test_7_f3_upgrade_search_is_defined_with_its_kinds(self):
        d = gloss("Upgrade search")
        for kind in ("missing", "x264", "best rank", "cutoff"):
            self.assertIn(kind, d)
        self.assertNotIn("titles below their cutoff", d)

    def test_7_f8_the_mover_moves_files(self):
        d = gloss("Mover and parity")
        self.assertIn("mover moves", d)
        self.assertNotIn("copies", d)


if __name__ == "__main__":
    unittest.main()
