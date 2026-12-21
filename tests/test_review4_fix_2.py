"""1.1.0 screenshot review, round 4 (review4-fix-2: A2, A5, B10, C1-C7). Phone tabs never split a word; the phone
shots lay out at 390 px with no scroll bar strip; fold titles hang their second line; Tasks' filter is one scrolling
row; Organize's legacy rows keep their buttons on the files line; Trends' toggles and key are tighter; tap targets;
the light off switch's edge; the running dot's name; and the small items (inline labels, the private-trackers pair,
About's tick label, To fix's pill strip, Apps' note link, Copies side by side, Suggested ranks' Stage, the stray
staging line, Organize's "today" pill). The CSS is in ui/css/31-review4-phone.css and ui/css/light/review4.css: the
rules are checked here, the look in a browser."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)
CSS = _testenv.read(os.path.join(ROOT, "ui", "css", "31-review4-phone.css"))
LIGHT = _testenv.read(os.path.join(ROOT, "ui", "css", "light", "review4.css"))
MAKE = _testenv.read(os.path.join(ROOT, "docs", "screenshots", "make.py"))
FOLDS = ":is(details:not([class]),details.hfold,details.hcmd,details.jmore,details.chainmore,details.slog)"


class Served(unittest.TestCase):
    def test_both_files_are_served(self):
        self.assertIn("31-review4-phone.css", S.css_files())
        self.assertIn("/*@light review4*/", CSS)
        # the light rules land in the served sheet, scoped to the light theme
        self.assertIn("--swoff:var(--btnb)", S.CSS)
        self.assertNotIn("/*@light review4*/", S.CSS)

    def test_served_after_the_rules_they_change(self):
        # the short tab row's min-width:0 (part 11) comes first, so this file's min-content wins
        self.assertLess(S.CSS.index("flex:1 1 auto;min-width:0;white-space:normal;padding-inline:6px"),
                        S.CSS.index("min-width:min-content;overflow-wrap:normal;word-break:normal"))
        # the 22 px tick box (part 5) before the 24 px one
        self.assertLess(S.CSS.index("input[type=checkbox],input[type=radio]{width:22px;height:22px}"),
                        S.CSS.index("input:is([type=checkbox],[type=radio]):not(.sw){width:24px;height:24px}"))

    def test_no_color_literal(self):
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", re.sub(r"/\*\*.*?\*/", "", CSS, flags=re.S)))
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", re.sub(r"/\*\*.*?\*/", "", LIGHT, flags=re.S)))


class PhoneTabs(unittest.TestCase):
    def test_a_tab_never_splits_a_word(self):
        self.assertIn(":is(div.tabs,div.hub):not(:has(>a:nth-child(4)))>a{min-width:min-content;overflow-wrap:normal;"
                      "word-break:normal;hyphens:none}", CSS)
        self.assertIn("div.qf.kinds>a{overflow-wrap:normal;word-break:normal;hyphens:none}", CSS)


class PhoneShots(unittest.TestCase):
    def test_the_phone_is_the_page_at_390(self):
        # the page itself, emulated as a phone: no 390 px iframe whose page kept a scroll bar's 15 px
        self.assertIn('("mobile.png", "/fix", 800, "dark", 390)', MAKE)
        self.assertIn('"mobile": w < PHONE_MAX', MAKE)
        self.assertIn("PHONE_MAX = 761", MAKE)
        self.assertNotIn("__phone", MAKE)
        self.assertNotIn("<iframe", MAKE)
        self.assertNotIn("X-Frame-Options", MAKE)

    def test_every_shot_is_driven(self):
        body = MAKE[MAKE.index("def shoot(svc"):MAKE.index("def main(")]
        self.assertIn("sizes = shoot_driven(port, out, path, h, w, steps, tries)", body)
        self.assertNotIn("--screenshot=", body)


class Folds(unittest.TestCase):
    def test_hanging_indent(self):
        self.assertIn(FOLDS + ">summary:not(:has(h2,h3)){padding-left:16px;text-indent:-16px}", CSS)
        self.assertIn(FOLDS + ">summary:not(:has(h2,h3))>*{text-indent:0}", CSS)
        # a later padding shorthand on one of them keeps the indent's room
        self.assertIn("details.pfold+details:not([class])>summary:not(:has(h2,h3)){padding-left:16px}", CSS)


class TasksFilter(unittest.TestCase):
    def test_one_scrolling_row(self):
        sel = "div.qf:not(.sortp):not(.kinds):has(>a[href^='/system/tasks'])"
        self.assertIn(sel + "{flex-wrap:nowrap;overflow-x:auto;", CSS)
        self.assertIn(sel + ">*{flex:none}", CSS)
        self.assertIn(sel + ">a[aria-current]:nth-child(n+4){order:-1}", CSS)

    def test_the_filter_links_start_with_the_tasks_path(self):
        h = S.quick_filters([("All 3", S.page_url("/system/tasks", show=""), ""),
                             ("Off 1", S.page_url("/system/tasks", show="off"), "off")], "")
        self.assertEqual(re.findall(r"href='([^']*)'", h)[0][:13], "/system/tasks")
        self.assertTrue(all(x.startswith("/system/tasks") for x in re.findall(r"href='([^']*)'", h)))


class OrganizeRow(unittest.TestCase):
    def test_buttons_on_the_files_line(self):
        sel = ("html.js section.ladder.organize table.cards tr[data-move]:not(.cutrow):has(form.lgpick.folded)"
               ":not(:has(td.act a))")
        self.assertIn(sel + "{grid-template-columns:minmax(0,1fr) auto auto;grid-template-areas:'name name score' "
                      "'kind files act'}", CSS)
        self.assertIn(sel + ">td.act .btnrow{flex-wrap:nowrap;justify-content:flex-end}", CSS)

    def test_today_pill(self):
        c = {"arr": 4800, "apply": 2200, "read": True, "differs": True, "profiles": ["HD"], "files": 0}
        row = S._org_cut_row(c)
        # review 5 (B6): the pill right after the score, as the ghost line's "after Apply"
        self.assertIn("<span class=cutl><b>Upgrades stop at 4,800</b></span> <span class='pill p-mut'>today</span>"
                      "<span class=cutl> · profile “HD”</span>", row)
        self.assertNotIn("today</span>", S._org_cut_row(dict(c, differs=False)))
        self.assertNotIn("today</span>", S._org_cut_row(dict(c, read=False)))
        self.assertIn("section.organize tr.cutrow:not(.ghost) .pill{margin-left:4px;vertical-align:1px}", CSS)


class TrendsPhone(unittest.TestCase):
    def test_one_row_of_metrics_and_a_close_key(self):
        self.assertIn("html.js .tchart .tcbar:not(.tclegs){flex-wrap:nowrap}", CSS)
        self.assertIn("html.js .tchart .tcbar:not(.tclegs)>button{flex:1 1 0;min-width:0;white-space:normal;", CSS)
        self.assertIn("html.js .tchart .tcbar.tclegs>button.tcleg{height:auto;min-height:32px;padding-block:2px}", CSS)


class TapTargets(unittest.TestCase):
    def test_tick_boxes_and_link_pairs(self):
        self.assertIn("@media (pointer:coarse),(max-width:760px){input:is([type=checkbox],[type=radio]):not(.sw)"
                      "{width:24px;height:24px}}", CSS)
        self.assertIn("div.jlog a,section#job-sweep td.nw>a,span.nw>a[href^='/system/logs'],"
                      "p.mut>a[aria-label^='Download this list'],ul.alist a{padding:6px 3px}", CSS)

    def test_the_links_carry_those_marks(self):
        self.assertIn("<p class=mut>Download this list: <a href=", S.export_links("/storage/export"))
        self.assertIn("aria-label='Download this list as CSV'", S.export_links("/storage/export"))


class LightSwitch(unittest.TestCase):
    def test_off_track_edge(self):
        self.assertIn(":root{--swoff:var(--btnb)}", LIGHT)
        self.assertIn("input[type=checkbox].sw:not(:checked){border-color:var(--swoff)}", LIGHT)
        # the light button edge it borrows is at least 3:1 on white
        base = _testenv.read(os.path.join(ROOT, "ui", "css", "light", "base.css"))
        hexv = re.search(r"--btnb:(#[0-9a-f]{6})", base).group(1)

        def lum(h):
            c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
        self.assertGreaterEqual(1.05 / (lum(hexv) + 0.05), 3.0)


class RunningDot(unittest.TestCase):
    def test_the_name_is_the_pill_words(self):
        for job in ("upgrade search", "audit"):
            sp = S.running_spec(job)
            self.assertEqual(sp["a"], sp["t"])
        h = S.running_html("upgrade search")
        self.assertIn("aria-label='Searching for upgrades'>Searching for upgrades</a>", h)


class SmallItems(unittest.TestCase):
    def test_inline_labels(self):
        self.assertIn("> <span class=wlab>season</span> <input type=number name=season", S.why_not_form())
        self.assertIn("form.whyf>span.wlab{margin-inline:4px}", CSS)
        self.assertIn("form.whatif>span.wto{margin-inline:4px}", CSS)

    def test_private_trackers_pair(self):
        self.assertIn("div.btnrow:has(>a.nw[href='/setup'])>a,section#trackers p>a{font-size:13px}", CSS)

    def test_about_tick_label_is_one_item(self):
        # one grid item beside the tick box (11-phone-round26.css puts each child on its own row)
        self.assertIn("type=checkbox name=titles> <span>Include library titles <span title='overlay.json'>(and your "
                      "Keep / Efficient lists)</span></span></label>", S.support_bundle_html(True))

    def test_section_pills_one_row_when_sticky(self):
        self.assertIn("@media (min-width:1024px) and (min-height:501px){div.sidx{flex-wrap:nowrap;overflow-x:auto;"
                      "scrollbar-width:thin}", CSS)

    def test_apps_note_is_a_plain_link(self):
        h = S.apps_look_words([{"sev": "info", "check": "x"}], "#i-radarr")
        self.assertEqual(h, "<a href='#i-radarr'>1 note ↓</a>")

    def test_suggested_stage_names_its_rank(self):
        rows = [{"group": "NovaEnc", "tier": "t3", "source": "trash", "grabs": 4}]
        h = S.suggested_ranks_html(rows, ladder="radarr")              # 1.1.2: staged on the Ladder
        self.assertIn(f">Stage: {S.tier_word('t3')}</button>", h)
        self.assertIn(f">Stage: {S.tier_word('t3')} on the Ladder →</a>", S.suggested_ranks_html(rows))
        self.assertNotIn(">Stage</button>", h)

    def test_staging_line_left_off_on_suggestions(self):
        kw = dict(ov={"radarr": ["Keep"]}, stageable=["radarr"], area="hdr")
        note = "Staging changes nothing in Radarr and Sonarr until you Apply on Changes."
        self.assertIn(note, S.hide_form("/fix", "/fix#hdr", False, **kw))
        self.assertNotIn(note, S.hide_form("/fix", "/fix#hdr", False, stage_note=False, **kw))
        src = _testenv.service_source()
        self.assertIn('stage_note=bool(area) or tab != "suggestions"))', src)


def frow(lib, item, fid, title, size, tmdb, res="1920x1080", quality="Bluray-1080p"):
    return {"lib": lib, "app": "radarr", "item": item, "file": fid, "title": title, "size": size, "tmdb": tmdb,
            "res": res, "quality": quality, "path": f"/media/{lib}/{title}/{title}.mkv"}


class Copies(unittest.TestCase):
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-4k": {"app": "radarr", "mode": "protect"},
            "radarr-kids": {"app": "radarr", "mode": "tiered"}}
    PAIRS = [frow("radarr", 1, 11, "Quiet Orchard", 9e9, 101),
             frow("radarr-4k", 5, 51, "Quiet Orchard", 40e9, 101, res="3840x2160", quality="Bluray-2160p"),
             frow("radarr", 2, 12, "Amber Field", 8e9, 102),
             frow("radarr-4k", 6, 61, "Amber Field", 30e9, 102, res="3840x2160", quality="Bluray-2160p")]
    SAME = [frow("radarr", 3, 13, "Low Tide", 8e9, 103), frow("radarr-kids", 7, 71, "Low Tide", 6e9, 103)]

    def page(self, files, q):
        h = S._storage_copies({"files": {"files": files, "at": "2026-12-18T00:00:00Z"}, "libs": self.LIBS,
                               "arrs": {}}, q)
        return re.search(r"<section class=cpsumc><table class=cpsum>.*?</table></section>", h, re.S).group(0)

    def test_only_pairs_no_repeated_column(self):
        t = self.page(self.PAIRS, {"show4k": "1"})
        self.assertNotIn("Smaller copy", t)
        self.assertNotIn(S.COPIES_PAIR_WORDS, t)
        self.assertEqual(t.count("<td>"), 2 * 2)                            # title and copies, each row

    def test_a_same_resolution_copy_keeps_the_column(self):
        t = self.page(self.PAIRS + self.SAME, {"show4k": "1"})
        self.assertIn("Smaller copy", t)
        self.assertEqual(t.count(S.COPIES_PAIR_WORDS), 2)
        self.assertIn("The radarr-kids copy", t)

    def test_card_css(self):
        self.assertIn("section.cpsumc>table.cpsum{margin:0}", CSS)
        self.assertIn("@media (max-width:760px){section.cpsumc{display:none}}", CSS)


if __name__ == "__main__":
    unittest.main()
