"""1.1.0 screenshot review, round 2 (review2-fix-3: items 5, 9, 10, 13, 18 and four of 19). The Status Tasks tile
names whole jobs ("+6 more", never a name cut mid-word) in amber like Apps' "to look at", and the tiles fill their
last row; the theme switch's words name a theme; the phone's running dot has a kind, a shape and a name; To fix says
"checked … Check again" in each section's heading row, What to do as one band and Select all on its own line; the
formats map folds the formats the plan leaves alone and says one score once; Profiles, Tasks, Torrent jobs and What
if read shorter. The CSS is in ui/css/26-review2-header.css: the rules are checked here, the look in a browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_fix_page import JobInfo, row  # noqa: E402
from test_wizard_ladder_map import CFG, PD, lib, text  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "26-review2-header.css"))


def tasks_tile(tiles):
    return re.search(r"<a class='tile [^']*' href='/system/tasks[^']*'[^>]*><span>Tasks</span>.*?</a>", tiles).group(0)


def tile_line(t):
    # a short name is kept on one line with no-break spaces (review 3, A2): read as plain spaces here
    return S.html.unescape(re.search(r"</b><span>([^<]*)</span></a>", t).group(1)).replace("\u00a0", " ")


class TasksTile(unittest.TestCase):
    FOUND = {"enabled": True, "rc": 1, "fails": 0, "summary": "DRIFT: 2 libraries out of step"}
    JOBS = ("drift", "fleet", "groups-report", "upgrade-report", "plex-check", "storage-audit", "integrity-scan",
            "hygiene-audit")

    def jobs(self):
        out = {"verify": {"enabled": True, "rc": 0, "summary": "ok"}}
        for n in self.JOBS:
            out[n] = dict(self.FOUND, summary=S.REPORT_HEADS[n] + " 2 libraries out of step")   # each its own headline
        return {n: j for n, j in out.items() if S.job_pill(n, j)[0] in ("ok", "findings")}

    def test_whole_names_and_a_count_of_the_rest(self):
        jobs = self.jobs()
        found = [n for n in jobs if S.job_pill(n, jobs[n])[0] == "findings"]
        self.assertGreater(len(found), 3)
        t = tasks_tile(S.status_tiles({"jobs": jobs, "strip": {}}))
        line = tile_line(t)
        self.assertNotIn("…", line)                                         # never cut on the server
        self.assertLessEqual(len(line), S.TILE_SUB_MAX + len(max((S.job_label(n)[0] for n in found), key=len)))
        self.assertRegex(line, r"^\d+ (reports|jobs) on · found by: ")
        self.assertRegex(line, r" \+\d+ more\Z")
        named = line.split(": ", 1)[1].rsplit(" +", 1)[0].split(", ")
        for nm in named:
            self.assertIn(nm, [S.job_label(n)[0] for n in found])          # each a whole name
        self.assertIn("title='With findings: ", t)                         # all of them on hover

    def test_findings_are_amber_like_apps(self):
        t = tasks_tile(S.status_tiles({"jobs": self.jobs(), "strip": {}}))
        self.assertIn("<a class='tile warn' ", t)

    def test_fit_names(self):
        self.assertEqual(S.fit_names("", ["a", "b"]), "a, b")
        self.assertEqual(S.fit_names("x: ", ["aaaa", "bbbb", "cccc"], cap=16), "x: aaaa +2\u00a0more")
        self.assertEqual(S.fit_names("lead · with: ", ["a" * 50], cap=20), "lead · with: " + "a" * 50)   # whole
        self.assertEqual(S.fit_names("", ["a" * 50, "b"], cap=20), "a" * 50 + " +1\u00a0more")
        self.assertEqual(S.fit_names("6 jobs scheduled: ", []), "6 jobs scheduled")

    def test_the_scheduled_line_is_whole_names_too(self):
        jobs = {n: {"enabled": True, "rc": 0, "last": "2026-12-10T03:00:00", "summary": "ok"}
                for n in ("audit", "verify", "fleet", "drift", "groups", "upgrades")}
        line = tile_line(tasks_tile(S.status_tiles({"jobs": jobs, "strip": {}})))
        self.assertNotIn("…", line)
        self.assertTrue(line.startswith("6 reports on: "), line)

    def test_tiles_fill_their_last_row(self):
        self.assertIn("@media (min-width:47.5625em){.tiles{display:flex;flex-wrap:wrap}", CSS)
        self.assertIn(".tiles>a.tile{flex:1 1 max(190px,calc((100% - 42px) / 4));min-width:0}", CSS)
        self.assertIn("26-review2-header.css", S.css_files())


class ThemeSwitch(unittest.TestCase):
    def test_never_a_bare_settings_word(self):
        for now in ("dark", "light", "auto", "settings"):
            for st in (None, "dark", "light", "auto"):
                h = S.theme_switch_html(now, "/", st)
                w = re.search(r"<span class=thw>([^<]*)</span>", h).group(1)
                self.assertTrue(w.startswith("Theme: "), w)
                self.assertEqual(w, S.theme_short(now, st))

    def test_settings_note_names_the_word_the_switch_shows(self):
        n = S.theme_cookie_note("light")
        self.assertIn("press that switch until it shows (Settings)", n)


class RunningDot(unittest.TestCase):
    def test_kind_and_name(self):
        h = S.running_html("upgrade search")
        self.assertIn("class='pill p-mut runpill rp-search'", h)
        self.assertIn("aria-label='Searching for upgrades'", h)          # the pill's words (review 4, C7)
        h = S.running_html("audit")
        self.assertIn("runpill rp-job'", h)
        self.assertIn("aria-label='Running: ", h)
        self.assertEqual(S.running_spec("audit")["k"], "job")

    def test_the_script_draws_the_same(self):
        js = _testenv.read(os.path.join(ROOT, "ui", "js", "lib", "live-nav.mjs"))
        self.assertIn('const kind = r.k === "search" || r.k === "job" ? ` rp-${r.k}` : "";', js)
        self.assertIn('a.setAttribute("aria-label", r.a);', js)

    def test_color_and_shape_on_a_phone(self):
        self.assertIn("header.top a.pill.runpill.rp-search{--c:var(--sok)}", CSS)
        self.assertIn("header.top a.pill.runpill.rp-job{--c:var(--ssky)}", CSS)
        self.assertIn("clip-path:polygon(15% 0,100% 50%,15% 100%)", CSS)

    def test_about_i_has_no_ring(self):
        self.assertIn(".toolbar details.intro,.toolbar>details.intro[open]>summary{border-color:transparent;"
                      "background:transparent;box-shadow:none}", CSS)


class ToFix(unittest.TestCase):
    def test_check_in_the_heading_row_with_a_shared_advice_box(self):
        rows = [row("hdr", f"T{n}") for n in range(3)]
        with JobInfo():
            html = S.render_fix(rows, area="hdr")
        box = re.search(r"<div class=howto>.*?</div></div>", html).group(0)
        self.assertNotIn("checked", box)
        self.assertNotIn("Check again", box)
        self.assertRegex(html, r"</h2> <span class='fxsum mut fxsumb'><span class=mut>checked .*?>Check again"
                               r"</button></span></summary>")
        self.assertIn("<form id=fxchk-hdr class=fxchkf method=post action='/jobs/run'>", html)
        self.assertEqual(html.count(">Check again</button>"), 1)

    def test_select_all_on_its_own_line(self):
        rows = [row("hdr", f"T{n}") for n in range(3)]
        with JobInfo():
            html = S.render_fix(rows, area="hdr")
        # review 4 (B1): it counts the rows it ticks
        self.assertRegex(html, r"<span class=bsall><a href='[^']*select_all=hdr[^']*' aria-label='Select all 3 in "
                               r"this section: [^']*'>Select all 3 in this section</a></span>(?:</span>)?</form>")
        self.assertIn("form.bulk span.bsall{display:block;", CSS)

    def test_what_to_do_one_band_style(self):
        self.assertIn(".howto{display:block;width:auto;max-width:none;", CSS)
        self.assertIn("border-left:3px solid var(--line2)", CSS)
        self.assertIn("table.fixt :is(div.fxone,div.fxadv){", CSS)


class FormatsMap(unittest.TestCase):
    def test_kept_rows_fold_after_the_changes(self):
        h = S.render_wizard_map(PD, CFG, plan_rc=0)
        self.assertIn("<details class=wsame><summary>1 format kept, no change", h)
        self.assertLess(h.index("x265 Sev"), h.index("<details class=wsame>"))
        self.assertIn("<tr><td>LQ</td><td><span class=wsl>HD-1080p: -10,000</span></td></tr>", h)

    def test_one_score_said_once(self):
        self.assertEqual(S.wiz_map_scores([["1080p", -10000, -10000], ["1080p · Keep", -10000, -10000],
                                           ["1080p · Efficient", -10000, -10000]]), ["-10,000 in all 3 profiles"])
        self.assertEqual(S.wiz_map_scores([["a", 1, 2], ["b", 1, 2]]), ["1 → 2 in both profiles"])
        self.assertEqual(S.wiz_map_scores([["a", 1, 1], ["b", 2, 2]]), ["a: 1", "b: 2"])

    def test_only_kept_formats_open_their_fold(self):
        m = lib()["map"]
        m = dict(m, formats=[f for f in m["formats"] if f["fate"] == "ladder"])
        h = S.render_wizard_map({"libraries": [lib(map=m)]}, CFG, plan_rc=0)
        self.assertIn("<details class=wsame open>", h)
        self.assertNotIn("<th>What the plan does</th>", h)

    def test_tab_title_is_the_heading(self):
        h = S.render_wizard_map(PD, CFG, plan_rc=0)
        self.assertIn(f"<title>{S.SETUP_MAP_WORDS} · ", h)
        self.assertIn(S.SETUP_MAP_WORDS, text(h))


class Shorter(unittest.TestCase):
    def test_profiles_room_is_one_fold(self):
        h = S.own_room_html({"room": 20, "used": 3850, "left": -3830, "plan": True,
                             "formats": [{"name": "PMTP", "score": 2800, "from": "arr"}]})
        self.assertEqual(h.count("<details"), 1)
        self.assertIn("<summary>What the room is and which formats use it</summary>", h)

    def test_profiles_staging_help_is_inside_its_fold(self):
        lb = {"instance": "radarr", "app": "radarr", "live": {}, "want": {}}
        h = S.profile_forms(lb)
        self.assertRegex(h, r"^<details id='lib-radarr-form'><summary>Stage a profile setting</summary>.*?<ul class=help><li>Each form "
                            r"changes one setting in your config\.")
        self.assertNotIn("under each library", h)

    def test_tasks_row_is_three_lines(self):
        jlog = "<div class=jlog><a href='/system/logs?job=fleet'>log</a></div>"
        h = S.task_name_html("fleet", jlog)
        self.assertIn("<div class='mut jdesc cut'>", h)
        self.assertRegex(h, r"<div class=jfoot><details class=jmore><summary>More</summary>.*</details><div class=jlog>")
        self.assertIn("table.tasks .jdesc.cut{display:-webkit-box;-webkit-line-clamp:1;", CSS)

    def test_torrent_jobs_in_short_lines(self):
        h = S.render_torrent_jobs({"switches": {}})
        self.assertNotIn(S._e(S.MOVER_SCRIPT_WORDS), h)
        self.assertIn("<li>Each needs its job on Settings → Schedule.</li>", h)
        more = re.search(r"<details class=hmore><summary>More about this</summary>.*?</details>", h).group(0)
        for x in S.MOVER_SCRIPT_LINES:
            self.assertIn(S._e(x), more)
        for x in S.MOVER_SCRIPT_LINES:
            self.assertNotIn("; ", x)

    def test_what_if_says_it_only_reads(self):
        self.assertIn(S.WHATIF_READ_ONLY, S.whatif_form({"t1": "x265 Tier 1"}))
        card = S._ladder_move({"library": "radarr", "move": {"tier": "", "tiers": ["t1"], "now": None, "group": "", "one": None,
                                                             "libs": ["radarr"], "groups": []}})
        self.assertIn("<b>What would change</b> only reads", card)


if __name__ == "__main__":
    unittest.main()
