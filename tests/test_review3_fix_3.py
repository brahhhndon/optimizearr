"""1.1.0 screenshot review, round 3 (review3-fix-3: A2, A5, B4, B5, B7, B9, B10, C13, C16, C17, C18, C20). The Status
Apps tile says whole phrases then "+N more" and keeps a short name on one line; the light shots save their theme the
way Settings shows it; Status' tile rows share one grid; Tasks' Findings pill is amber and its writers filter says
what the section says; Changes' recommended choice looks like its neighbor; Apps puts its warning first; Templates'
Stage is outlined; one staged pill; Report only has no "?" beside its own link; the Trends chart's key, colors and
bottom line; the light amber pill's words darker; the README shots' crops. The CSS is in ui/css/29-review3-pages.css
and ui/css/light/review3.css: the rules are checked here, the look in a browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "29-review3-pages.css"))
LIGHT = _testenv.read(os.path.join(ROOT, "ui", "css", "light", "review3.css"))
NB = " "


def apps_tile(st):
    t = S.status_tiles(st)
    return re.search(r"<a class='tile [^']*' href='/apps[^']*'[^>]*>.*?</a>", t).group(0)


def tile_line(t):
    return S.html.unescape(re.search(r"</b><span>([^<]*)</span></a>", t).group(1))


class AppsTile(unittest.TestCase):
    FL = {"rows": [{"instance": "sonarr-anime", "warn": 1, "warn_checks": [
        "Propers and repacks (re-releases that fix a flaw)"], "health_errors": 0, "danger": 0, "health_warnings": 0}],
        "unreachable": []}

    def st(self, ix=1):
        return {"fleet": self.FL, "apps_look": ([("i-sonarr-anime", "sonarr-anime: 1 warning")], False, ix),
                "jobs": {}, "strip": {}}

    def test_whole_phrases_never_cut(self):
        line = tile_line(apps_tile(self.st()))
        self.assertNotIn("…", line)
        self.assertEqual(line.replace(NB, " "), "sonarr-anime: propers and repacks, 1 indexer to look at")   # review 8 (7)
        self.assertIn(f"1{NB}indexer{NB}to{NB}look{NB}at", line)         # a short phrase never breaks

    def test_a_phrase_that_does_not_fit_is_counted(self):
        self.assertEqual(S.fit_names("", ["a" * 40, "b" * 20], sep=" · "), "a" * 40 + f" +1{NB}more")

    def test_the_hover_says_everything(self):
        t = apps_tile(self.st())
        self.assertIn("title='sonarr-anime: 1 warning · 1 indexer to look at'", t)

    def test_one_check_is_said_whole_without_its_gloss(self):
        self.assertEqual(S.apps_tile_words(("i-a", "x"), "a-very-long-library-name: propers and repacks (fix)", {}),
                         "a-very-long-library-name: propers and repacks")


class TasksTileNames(unittest.TestCase):
    def test_a_short_name_is_one_unbroken_line(self):
        self.assertEqual(S.fit_names("with: ", ["Apps check", "Library audit"], cap=20),
                         f"with: Apps{NB}check +1{NB}more")
        long = "x" * 10 + " " + "y" * 20
        self.assertEqual(S.fit_names("", [long]), long)                  # a long one may still wrap


class ThemeShots(unittest.TestCase):
    def test_the_shot_theme_is_saved_where_settings_reads_it(self):
        import make as M

        class Svc:
            svc = {"ui_theme": "dark"}
            cfg = {"instances": {}}
        s = Svc()
        M.set_theme(s, "light")
        self.assertEqual(s.svc["ui_theme"], "light")
        self.assertEqual(s.cfg["service"]["ui_theme"], "light")
        self.assertEqual(S.service_config(s.cfg)["ui_theme"], "light")      # what Settings → General shows
        M.set_theme(s, "dark")
        self.assertEqual(S.service_config(s.cfg)["ui_theme"], "dark")
        self.assertNotIn("ui_theme", s.cfg["service"])

    def test_every_theme_switch_in_the_script_goes_through_it(self):
        src = _testenv.read(os.path.join(ROOT, "docs", "screenshots", "make.py"))
        self.assertNotRegex(src, r"\.svc\[\"ui_theme\"\] = (?!theme\n)")
        self.assertEqual(len(re.findall(r"set_theme\(", src)), 4)       # def, /__theme, each shot, back to dark

    def test_readme_crops(self):
        import make as M
        shots = {x[0]: x for x in M.SHOTS}
        self.assertEqual(shots["fix.png"][4], 1280)
        self.assertIn(("at", "p.lstatus"), shots["ladder-drag.png"])
        self.assertIn(("at", "section:has(> section.tchart)"), shots["trends-chart.png"])


class TileGrid(unittest.TestCase):
    def test_status_tiles_one_grid(self):
        self.assertIn("@media (min-width:68.75em){.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}", CSS)
        self.assertIn(".tiles>a.tile:last-child:nth-child(4n+1){grid-column:1/-1}", CSS)
        self.assertIn(".tiles>a.tile:nth-last-child(2):nth-child(4n+1),.tiles>a.tile:last-child:nth-child(4n+2),"
                      ".tiles>a.tile:last-child:nth-child(4n+3){grid-column:span 2}", CSS)
        self.assertIn("29-review3-pages.css", S.css_files())
        # served after part 26's flex rows, so the grid wins
        self.assertLess(S.CSS.index(".tiles>a.tile{flex:1 1 max(190px"), S.CSS.index(".tiles{display:grid;grid-"
                                                                                       "template-columns:repeat(2"))

    def classes(self, n):
        rows = S.todo_row_widths([f"<li class='dec prob'><span>{i}</span></li>" for i in range(n)])
        return [re.match(r"<li class='([^']*)'>", r).group(1) for r in rows]

    def test_problems_tiles_are_one_cell_each(self):
        # review 6 (F3 10): no last tile stretched over two cells; two in all still share the row
        self.assertEqual(self.classes(5), ["dec prob"] * 5)
        self.assertEqual(self.classes(8), ["dec prob"] * 8)
        self.assertEqual(self.classes(2), ["dec prob w3", "dec prob w3"])
        self.assertEqual(self.classes(4), ["dec prob"] * 4)
        self.assertEqual(self.classes(1), ["dec prob w6 w2"])
        self.assertNotIn("li.dec.w4", S.CSS)


class Tasks(unittest.TestCase):
    def test_findings_pill_is_amber(self):
        kind, pill = S.job_pill("audit", {"rc": 0, "summary": "AUDIT: 3 mis-scored files"}, {})
        if kind != "findings":
            kind, pill = S._job_pill("x", {"rc": 1, "summary": "found 2"}, 1, {"x": 1})
        self.assertEqual(kind, "findings")
        self.assertIn("<a class='pill p-warn' href=", pill)

    def test_writers_filter_says_what_the_section_says(self):
        self.assertIn(("writers", S.SCHEDULE_WRITERS_GROUP), S.TASKS_SHOW_WORDS)
        self.assertFalse("Writers (change things)" in _testenv.service_source())


class Changes(unittest.TestCase):
    def test_recommended_button_is_neutral(self):
        self.assertIn("table.fmttab td button.pri.rowpri.fkrec{color:var(--hi);border-color:var(--btnb)}", CSS)
        self.assertLess(S.CSS.index("table.fmttab td button.pri.rowpri.fkrec,table.fmttab td button.pri.rowpri"
                                    ".fkrec:hover{color:var(--accent)"),
                        S.CSS.index("table.fmttab td button.pri.rowpri.fkrec{color:var(--hi)"))
        self.assertFalse("outlined in green" in _testenv.service_source())
        b = S.fmtkeep_buttons("radarr", "X", "later", ["keep", "zero"], first="keep")
        self.assertIn(">Keep it scored as it is</button><span class=fkrecb>(recommended)</span>", b)

    def test_buttons_side_by_side(self):
        self.assertIn("table.fmttab col.c-act{width:38%}", CSS)


class Apps(unittest.TestCase):
    def test_warning_first_read_only_after(self):
        rep = {"at": "2026-12-16T03:00:00", "instances": {"radarr-4k": {}, "sonarr-anime": {}},
               "unreachable": ["prowlarr"],
               "rows": [{"instance": "sonarr-anime", "app": "sonarr", "warn": 1, "warn_checks": ["propers"],
                         "health_errors": 0, "danger": 0, "health_warnings": 0}]}
        libs = {"radarr-4k": {"app": "radarr", "mode": "protect"}, "sonarr-anime": {"app": "sonarr"}}
        page = S.render_fleet(rep, libs=libs)
        summ = page[page.index("id=summary"):]
        summ = summ[:summ.index("</section>")]
        self.assertIn("id=look", summ)
        # 1.1.2 (F5-5): the Read only note is a note, in the folded Notes section at the bottom of the page
        self.assertNotIn("id=readonly-count", summ)
        self.assertLess(page.index("id=summary"), page.index("id=readonly-count"))
        self.assertLess(page.index("id='apps-notes'"), page.index("id=readonly-count"))

    def test_recommendation_line_has_room(self):
        recs = {"shown": [{"name": "X", "key": "x", "seen": True}]}
        self.assertIn("<p class='mut recsum'>", S.rec_summary_html(recs))
        self.assertIn("section.fleetsum p.recsum{margin:14px 0 0}", CSS)


class Templates(unittest.TestCase):
    def test_stage_is_outlined(self):
        src = "".join(_testenv.getsource(f) for f in (S.render_trash_formats, S.render_trash_sizes))
        self.assertFalse("<button>Stage" in src)
        self.assertGreaterEqual(src.count("<button class=stg>Stage"), 3)
        self.assertIn("form.ctl:not(.inline):not(.find):not(.filters):not(.frow)>button.stg{background:var(--btn);"
                      "border-color:var(--btnb);color:var(--hi)}", CSS)


class StagedPills(unittest.TestCase):
    def test_one_look(self):
        rows = [{"group": "PixelGrp", "tier": "t2", "source": "TRaSH", "grabs": 6, "staged": "t2"}]
        self.assertIn("<span class='pill p-ok'>Staged: ", S.suggested_ranks_html(rows, lib="radarr"))
        src = _testenv.service_source()
        self.assertIn("is applied'>Staged: move ", src)
        self.assertFalse("'>staged: move to" in src)


class ReportOnly(unittest.TestCase):
    def test_no_question_mark_beside_its_link(self):
        for on in (False, True):
            h = S.render_report_only_switch({"report_only": on}, True)
            self.assertIn("What the pause does", h)
            self.assertNotIn("<details", h)
            # 1.3.0: the third is the reminder's (I5-6), the fourth says what still runs (U6-5)
            self.assertEqual(h.count("class='mut ronote'"), 4)
            self.assertEqual(h.count(S.PAUSE_STILL_RUNS), 1)
            self.assertIn("A reminder is one notice on the day you pick. It never turns a writer back on.", h)


class Trends(unittest.TestCase):
    JS = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "power-trends.mjs"))

    def test_no_two_blues(self):
        self.assertIn("html.js .tcl.c3,html.js .tcleg.c3{stroke:var(--x264);border-left-color:var(--x264)}", CSS)
        self.assertLess(S.CSS.index("html.js .tcl.c3,html.js .tcleg.c3{stroke:var(--link)"),
                        S.CSS.index("html.js .tcl.c3,html.js .tcleg.c3{stroke:var(--x264)"))
        self.assertNotIn("var(--violet)", CSS)

    def test_key_chips_not_a_second_picker(self):
        self.assertIn('legend.className = "tcbar tclegs";', self.JS)
        self.assertIn("html.js .tchart .tcbar.tclegs>button.tcleg[aria-pressed=false]{color:var(--mut);"
                      "text-decoration:line-through}", CSS)

    def test_no_bottom_grid_line(self):
        self.assertIn("for (const y of [PAD, H / 2]) {", self.JS)

    def test_the_free_space_sparkline_leaves_with_the_chart(self):
        h = S.render_trends({"a": {"x265_now": 50, "misscored_now": 1, "cutoff_now": 1, "files": 2,
                                   "free_now": 5e12, "free": [5e12, 4e12], "misscored": [1, 1],
                                   "cutoff_unmet": [1, 1], "days_left": None},
                             "b": {"x265_now": 50, "misscored_now": 1, "cutoff_now": 1, "files": 2,
                                   "free_now": 5e12, "free": [5e12, 4e12], "misscored": [1, 1],
                                   "cutoff_unmet": [1, 1], "days_left": None}}, [["a", "b"]])
        self.assertIn("<p class=fsone>Free space", h)
        self.assertIn("html.js section:has(section.tchart) p.fsone>:is(br,svg.spark){display:none}", CSS)


class LightPill(unittest.TestCase):
    def test_amber_pill_words_darker_in_light(self):
        self.assertIn(":root{--warnpill:#7a4500}", LIGHT)
        self.assertIn(".pill.p-warn,.pill.p-find{--c:var(--warnpill)}", LIGHT)
        self.assertIn("html[data-theme=light]{--warnpill:#7a4500}", S.CSS)
        self.assertNotRegex(CSS, r"#[0-9a-fA-F]{3,8}\b")                 # tokens only outside :root


if __name__ == "__main__":
    unittest.main()
