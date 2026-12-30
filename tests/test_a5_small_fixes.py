"""1.0.8 package A5: small page fixes. A summary row that links to its Filed as fine titles, Storage's one-line path with
a fold and a pager that jumps (above and below), Legacy labels' and Media snapshot's tables, Upgrades' rank arrow on one
line, Queue's Grab loops header, the one-library note on What if and Ranks, the unpicked rank list that is no error.
Offline; made-up names. Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_ux_fix_queue_wanted import LIBS  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402


class FirstTipLink(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_the_summary_row_links_to_its_titles(self):
        rows = [{"title": f"Made Up Night {k}", "year": 1990 + k, "item_id": 20 + k, "file_id": 30 + k,
                 "file": f"n{k}.mkv", "orig": "English",
                 "problems": ["first audio track is hin (hin/eng); players start with it"]} for k in range(3)]
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": rows}}})
        svc = self.service(jobs={})
        items = svc.fix_items()
        tip = [i for i in items if i["id"].startswith("language:-:first-tip:")]
        self.assertEqual(len(tip), 1)                                   # the row id is unchanged
        h = S.render_fix(items, area="language")
        # 1.0.8 B1: the titles are the group row's own fold, opened by its link (CSS :target), not Filed as fine
        gan = S.row_id("grp", tip[0]["id"])
        self.assertIn(f"href='#{gan}'", h)
        self.assertIn(f"<tbody class=grp id='{gan}'>", h)
        self.assertIn("See the 3 titles", h)
        self.assertIn("3 titles: English is in the file, just not first", h)
        self.assertNotIn("Filed as fine (3)", h)


class Pager(unittest.TestCase):
    def test_numbers_around_the_page_and_the_ends(self):
        p = S.pager(lambda n: f"/x?page={n}", 6, 375)
        self.assertIn("<span class=at>Page 6 of 375</span>", p)
        for n in (1, 4, 5, 7, 8, 375):
            self.assertIn(f"href='/x?page={n}' title='Page {n}'", p)
        self.assertIn("<span class='pn cur' aria-current=page>6</span>", p)
        self.assertEqual(p.count("class='pn gap'"), 2)
        self.assertNotIn("href='/x?page=100'", p)

    def test_a_short_list_lists_every_page(self):
        p = S.pager(lambda n: f"/x?page={n}", 1, 3)
        self.assertIn("href='/x?page=2' title='Page 2'", p)
        self.assertIn("href='/x?page=3' title='Page 3'", p)
        self.assertNotIn("gap", p)


class Tables(unittest.TestCase):
    def test_snapshot_rows_right_align_with_separators_and_mark_the_difference(self):
        same = S.snapshot_row({"title": "Made Up Movies", "type": "movie", "seen": 12220, "remembered": 12220})
        self.assertIn("<td class=num>12,220</td><td class=num>12,220</td>", same)
        self.assertNotIn("snapdiff", same)
        diff = S.snapshot_row({"title": "Made Up Movies", "type": "movie", "seen": 12222, "remembered": 12220})
        self.assertIn("class=snapdiff", diff)
        self.assertIn(">-2</span>", diff)
        self.assertIn("table.snapt :is(th,td).num{text-align:right}", S.CSS)

    def test_css_rules_that_keep_tables_in_their_cards(self):
        for rule in ("section.legacy form.lgpick{display:grid", "#titles .tmove{flex-wrap:nowrap",
                     "form.stagepick select:user-invalid{", "table.hogs td.act .ovb{display:flex;flex-direction:column",
                     "div.pager span.pn.cur{"):
            self.assertIn(rule, S.CSS)

    def test_grab_loops_header_and_a_row_without_a_button(self):
        loops = [{"instance": "radarr", "key": "7", "title": "Harbor Lights", "grabs": 4, "imported": 0,
                  "why": [["failed import", 3]], "releases": ["Harbor.Lights.2001.1080p-GRP"]},
                 {"instance": "sonarr", "key": "8", "title": "Quiet Pines", "grabs": 4, "imported": 0, "episodes": "S01E02",
                  "why": [["failed import", 3]], "releases": ["Quiet.Pines.S01.1080p-GRP"]}]
        import test_ux_fix_queue_wanted as Q
        h = S.render_queue(Q.Queue("rep").rep(grab_loops=loops), "report only", "cmd", libs=LIBS)
        self.assertIn("<div class=mut>S01E02 · sonarr · ", h)
        self.assertIn("<th class='act gl-a'>Actions</th>", h)      # 1.1.2 (R22-05): only when a row has one
        # 1.3.0 (M7-3): the series row no longer says the search is for movies only
        self.assertNotIn("movies only", h)
        self.assertIn("&amp;season=1#season-1'>Search it on its title page →</a>", h)

    def test_grab_loops_say_their_shared_recommendation_once(self):
        # live re-check core-13: the chip and the section have one name; a hint the rows share is said once on top
        hint = "Marked failed by another tool: let one tool clean the queue."
        loops = [{"instance": "radarr", "key": str(k), "title": f"T{k}", "grabs": 4, "imported": 0, "hint": hint,
                  "why": [["marked failed by another tool or by hand", 5]], "releases": ["a"]} for k in (1, 2, 3)]
        loops.append({"instance": "radarr", "key": "9", "title": "Odd", "grabs": 3, "imported": 0,
                      "hint": "Its own advice.", "why": [["failed import", 3]], "releases": ["b"]})
        import test_ux_fix_queue_wanted as Q
        h = S.render_queue(Q.Queue("rep").rep(grab_loops=loops), "report only", "cmd", libs=LIBS)
        self.assertEqual(h.count("Marked failed by another tool: let one tool clean the queue."), 1)
        self.assertIn("<b>Recommendation</b> (for the rows below):", h)
        self.assertIn("Its own advice.", h)
        self.assertIn("Titles in a grab loop", h)
        self.assertNotIn(">Grab loops<", h)


class OneLibraryNote(unittest.TestCase):
    def test_what_if_and_ranks_say_how_to_change_one_library(self):
        self.assertIn("To change one library only, override the rank's score on", S.ONE_LIBRARY_RANK_NOTE)
        self.assertIn("It moves every group in that rank.", S.ONE_LIBRARY_RANK_NOTE)
        h = S.whatif_form(["t1"], "", "", "")
        self.assertIn("To change one library only", h)

    def test_own_radarr_note_on_what_if_ranks_and_the_stage_row(self):
        self.assertIn("its own Radarr", S.OWN_ARR_NOTE)
        self.assertIn("A library here is one whole Radarr or Sonarr", S.whatif_form(["t1"], "", "", ""))


DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)


def tearDownModule():
    DEMO.close()


class Pages(unittest.TestCase):
    def test_storage_path_is_one_line_with_a_fold_and_the_pager_is_above_the_table(self):
        st, h = get(DEMO.port, "/storage?view=hogs")
        self.assertEqual(st, 200)
        self.assertIn("<details class='mut hp'><summary title='", h)
        self.assertIn("<div class=hpfull>", h)
        self.assertNotIn("<div class='mut hp'", h)
        self.assertEqual(h.count("class=pager"), 2)
        self.assertLess(h.index("class=pager"), h.index("<table class='cards hogs'"))

    def test_the_studio_note_is_on_what_if_alone(self):
        st, h = get(DEMO.port, "/ladder?tab=groups")
        self.assertEqual(st, 200)
        # B12 (1.1.0 review): printed once, on What if under More about this
        self.assertNotIn("A library here is one whole Radarr or Sonarr", h)
        st, w = get(DEMO.port, "/what-if")
        self.assertEqual(st, 200)
        fold = w[w.index("<summary>More about this</summary>"):]
        self.assertIn("A library here is one whole Radarr or Sonarr", fold[:fold.index("</details>")])
        self.assertEqual(w.count("A library here is one whole Radarr or Sonarr"), 1)

    def test_media_snapshot_table_has_its_class(self):
        st, h = get(DEMO.port, "/media")
        if "<h2>Snapshot</h2>" in h:
            self.assertIn("<table class=snapt>", h)


if __name__ == "__main__":
    unittest.main()
