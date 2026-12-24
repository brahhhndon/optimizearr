"""1.1.2 round 2, batch F: Organize's card breakpoint, stale rows, the section chips, the jump box's first pick, wide
tables between a phone and a wide screen, and a few alignments. Offline: the stylesheets as text, render functions
and the page script's source; made-up names only."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def css(name):
    with open(os.path.join(ROOT, "ui", "css", name), encoding="utf-8") as f:
        return f.read()


def js(rel):
    with open(os.path.join(ROOT, "ui", "js", rel), encoding="utf-8") as f:
        return f.read()


class OrganizeBreakpoint(unittest.TestCase):
    """S04-R2-01, S09-01: Organize keeps its table rows down to about 720 px of card (its narrowest width is about
    700 px), not 900 px: a 1024 or 1100 px window no longer gets cards twice as tall"""

    def setUp(self):
        self.c = css("47-r112-e.css")

    def test_organize_cards_start_at_720_px_of_its_own_card(self):
        self.assertIn("section.organize{container-name:rkorg}", self.c)
        self.assertIn("@container rkorg (max-width:720px){", self.c)
        self.assertNotIn("@container rkorg (max-width:900px){\n  :is(section.organize", self.c)

    def test_ranks_wider_tables_keep_900(self):
        # the score matrix and legacy labels (Ranks) are wider than Organize's table
        self.assertIn("@container rkwide (max-width:900px){", self.c)
        self.assertNotIn("@container (max-width:900px)", self.c)

    def test_between_the_cards_and_900_kind_gives_up_its_170_px(self):
        band = self.c.split("@container rkorg (max-width:900px){", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("section.ladder.organize table.cards :is(th,td):nth-child(2){width:auto;min-width:0}", band)

    def test_every_card_cell_uses_one_track(self):
        # 09-ladder-profiles gives Kind 170 px (section.ladder table.cards td:nth-child(2)): the card resets it with
        # a selector at least as specific, in both card blocks
        rule = "section:is(.organize,.ladder,.legacy) table.cards td:nth-child(n){width:auto;min-width:0}"
        self.assertEqual(self.c.count(rule), 2)


class StaleRows(unittest.TestCase):
    """S09-02: a stale row is muted words and a bar, never faded with opacity (its amber note faded with it)"""

    def test_no_opacity_on_stale_rows(self):
        c = css("44-r112-b.css")
        for rule in re.findall(r"tr\.stale[^{]*\{[^}]*\}", c):
            self.assertNotIn("opacity", rule)
        self.assertIn("tr.stale>td{color:var(--mut)}", c)
        self.assertIn("tr.stale>td:first-child{box-shadow:inset 3px 0 0 var(--line2)}", c)
        self.assertIn("tr.stale .stnote{display:block;color:var(--warn);font-size:12.5px}", c)


class SectionChips(unittest.TestCase):
    """S10-04: a chip never reads a heading cut at 40 letters"""

    def test_legacy_labels_chip_has_its_count_as_a_badge(self):
        h = ("Legacy labels <span class=mut>· 5 labels · placed on the Ladder</span>")
        self.assertEqual(S.sidx_label(h), ("Legacy labels", 5))

    def test_a_count_in_parentheses_still_wins(self):
        self.assertEqual(S.sidx_label("Suggested ranks (18)"), ("Suggested ranks", 18))

    def test_a_muted_part_without_a_leading_number_is_no_badge(self):
        self.assertEqual(S.sidx_label("Upgrades <span class=mut>· checked 2 h ago</span>"), ("Upgrades", None))

    def test_a_long_heading_is_cut_at_a_word(self):
        text, n = S.sidx_label("A very long heading that keeps on going and going past forty letters")
        self.assertEqual(text, "A very long heading that keeps on going…")
        self.assertIsNone(n)

    def test_a_heading_s_muted_words_and_count(self):
        body = ("<section id=legacy class='legacy fold'><details><summary><h2>Legacy labels <span class=mut>· 5 labels"
                " · placed on the Ladder</span></h2></summary></details></section>"
                "<section id=suggested-ranks><h2>Suggested ranks (18)</h2></section>"
                "<section id=ranks-in-use><h2>Ranks in use</h2></section>")
        h = S.auto_section_index(next(t for t, n in S.INDEX_PAGES.items() if n <= 3), body)
        self.assertIn(">Legacy labels <b class=c>5</b></a>", h)
        self.assertNotIn("placed on the", h)


class JumpFirstPick(unittest.TestCase):
    """S12-R4, S08-05: before Find answers, Enter opens a page only when its name is exactly what was typed"""

    def setUp(self):
        self.s = js("lib/power-jump.mjs")

    def test_first_pick_waits_for_find(self):
        self.assertIn("export function firstPick(pages, others, settled = true, exact = false) {", self.s)
        self.assertIn("return settled || exact ? 0 : -1;", self.s)
        self.assertIn("export function exactLabel(e, q) {", self.s)

    def test_the_null_phase_is_not_settled_and_a_failed_find_is(self):
        self.assertIn("draw(q, null, q.length < 2);", self.s)
        self.assertIn("draw(q, found && Array.isArray(found.titles) ? found : null, true);", self.s)
        catch = self.s.split("} catch {", 1)[1].split("\n  }\n", 1)[0]
        self.assertIn("draw(q, null, true);", catch)
        self.assertIn("pick(firstPick(hits.length, n - hits.length, settled, hits.length === 1 && exactLabel(hits[0], q)));",
                      self.s)


class WideTables(unittest.TestCase):
    """S09-06, S04-R2-13: Indexers, Profiles, Queue and Apps' wide tables fit their card between 761 and 1,280 px"""

    def setUp(self):
        self.c = css("56-r2-f.css")

    def test_each_table_has_its_own_container_and_threshold(self):
        for name, sel, width in (("ixh", "section#health", 900), ("pfq", "section.fold:has(table.pft th.pfa)", 900),
                                 ("rss", "section#rss-load", 820), ("qrg", "section#q-regret", 820),
                                 ("mx", "section#matrix", 990)):
            self.assertIn(f"{sel}{{container:{name}/inline-size}}", self.c)
            self.assertIn(f"@container {name} (max-width:{width}px){{", self.c)

    def test_profile_names_never_break_mid_word_in_the_cards(self):
        block = self.c.split("@container pfq (max-width:900px){", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("overflow-wrap:normal", block)
        self.assertNotIn("break-all", self.c)

    def test_queue_names_wrap(self):
        self.assertIn("section#q-regret table :is(td.lib,td .mut.small){overflow-wrap:anywhere}", self.c)

    def test_matrix_shows_the_phone_cards_where_the_grid_cannot_fit(self):
        block = self.c.split("@container mx (max-width:990px){", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("section#matrix div.mxphone{display:block}", block)


class Alignments(unittest.TestCase):
    def test_phone_switches_and_legend_buttons_are_44_px(self):
        c = css("50-r112-h.css")
        self.assertIn("label:has(>input.sw){display:inline-flex;align-items:center;min-height:44px}", c)
        self.assertNotIn("label.nw:has(>input.sw)", c)
        self.assertIn("button.tcleg{min-height:44px}", c)

    def test_interactive_search_sits_in_the_phone_grid(self):
        c = css("50-r112-h.css")
        self.assertIn(".toolbar .tb:has(>:nth-child(6))>form.tba>button:has(>.wt){margin:0;", c)
        self.assertIn(".toolbar .tb:has(>:nth-child(6))>form>button>.wt{flex-basis:100%", c)

    def test_tasks_actions_column_gives_room_to_result(self):
        c = css("56-r2-f.css")
        self.assertIn("@media (min-width:761px) and (max-width:1279px){table.tasks:not(.toff) th:nth-child(6)"
                      "{width:100px}}", c)
        self.assertIn("table.tasks div.jlog>span.rdots{white-space:nowrap}", c)

    def test_status_old_row_button_ends_at_the_edge(self):
        self.assertIn("@media (min-width:1024px){ol.todo>li.old>.tda{justify-content:flex-end}}", css("56-r2-f.css"))

    def test_to_fix_checked_time_on_one_line(self):
        self.assertIn("section>details>summary>.fxsum>span.mut{white-space:nowrap}", css("56-r2-f.css"))

    def test_only_the_brand_bar_sticks_under_1024(self):
        c = css("56-r2-f.css")
        self.assertIn("@media (min-width:761px) and (max-width:1023px){.toolbar{position:relative;top:auto}}", c)
        self.assertNotIn("form.bulk", re.sub(r"/\*\*.*?\*/", "", c, flags=re.S))

    def test_new_file_has_no_color_literal(self):
        c = re.sub(r"/\*\*.*?\*/", "", css("56-r2-f.css"), flags=re.S)
        self.assertNotRegex(c, r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")


class Words(unittest.TestCase):
    def test_find_without_an_audit_does_not_say_nothing_needs_you(self):
        h = S.render_find("dune", [], [("Queue", "/queue?q=dune", 0)], {}, None)
        self.assertNotIn("Nothing about", h)
        # as the handler calls it with no audit yet: find_titles answers ([], 0), audit_at is None
        h = S.render_find("dune", [], [("Queue", "/queue?q=dune", 0)], {}, ([], 0), None, None)
        self.assertNotIn("Nothing about", h)
        self.assertIn("Optimizearr hasn&#x27;t read your libraries yet", h.replace("'", "&#x27;"))
        self.assertIn("/system/tasks#job-audit", h)

    def test_find_with_an_audit_keeps_its_sentence(self):
        h = S.render_find("dune", [], [("Queue", "/queue?q=dune", 0)], {}, ([], 0), audit_at="2026-12-01")
        self.assertIn("<b>dune</b> isn't in the last library audit", h)

    def test_to_fix_about_names_the_hide_buttons(self):
        with open(os.path.join(ROOT, "service_parts", "05_nav_style_script.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("Hide 30 days or Hide for good puts away a row you've decided", src)
        self.assertNotIn("Hide this row puts away", src)

    def test_four_k_lines_said_once_per_library_set(self):
        import test_ux104_p29 as P29
        h = S.render_config_tab("libraries", P29.view(), True)
        self.assertEqual(h.count("<b>films-4k</b>: "), 1)
        self.assertIn("<b>films-4k</b>: " + S._e(S.WIZ_4K_NO_MANAGED + " " + S.FOURK_ROW_NOTES[1]), h)


if __name__ == "__main__":
    unittest.main()
