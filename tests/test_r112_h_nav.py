"""1.1.2, batch H: the jump box's index, the page headings, links that keep the library, the header's held pill and
the other navigation and layout rules (no demo server: page() and the CSS as served)."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _csscheck import css_has_rule  # noqa: E402


def _src(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class JumpIndex(unittest.TestCase):
    def test_every_page_and_tab_is_in_the_index(self):
        ix = S.jump_index()
        hrefs = {h: label for label, h, _w in ix["p"]}
        for u, t in S.NAV:
            # Settings is its tabs (below), each found by name
            self.assertIn(u if u != "/settings" else "/settings?tab=libraries", hrefs, t)
        for _, name, tabs in S.HUB_TABS:
            for u, t in tabs:
                self.assertIn(u, hrefs, t)
                # a tab is found by its own name: the label ends with it ("Ranks › Organize")
                self.assertTrue(hrefs[u] == t or hrefs[u].endswith(f" › {t}"), (u, hrefs[u]))
        for k, t in S.SETTINGS_TABS:
            self.assertEqual(hrefs[f"/settings?tab={k}"], f"Settings › {t}")
        for t, u, _w in S.JUMP_SETTINGS:
            self.assertEqual(hrefs[u], f"Settings › {t}")
        self.assertEqual(len(hrefs), len(ix["p"]), "one entry per address")

    def test_jobs_ranks_and_groups(self):
        ix = S.jump_index()
        jobs = dict(ix["j"])
        self.assertEqual(jobs.get("verify"), S.job_label("verify")[0])
        self.assertTrue(all(S.schedule_job_known(n) for n in jobs))
        self.assertIn("Tigole", ix["g"].split())
        self.assertTrue(all(re.fullmatch(r"[\w.&+-]{1,40}", g) for g in ix["g"].split()))
        self.assertTrue(any("x265" in r for r in ix["r"]))

    def test_keywords_find_what_people_call_a_page(self):
        words = {h: w for _l, h, w in S.jump_index()["p"]}
        self.assertIn("handpicked", words["/search"])
        self.assertIn("delay", words["/profiles"])
        self.assertIn("strikes", words["/settings?tab=rules&open=queue_clean#int-queue_clean"])

    def test_index_is_served_once_by_hash_not_inline(self):
        data, h = S.jump_bytes()
        self.assertRegex(h, r"\A[0-9a-f]{12}\Z")
        self.assertEqual(json.loads(data.decode()), S.jump_index())
        self.assertLess(len(data), 20000)
        page = S.page("Status", "")
        self.assertIn(f"<form class=find method=get action='/find' role=search data-jump={h}>", page)
        self.assertNotIn("Settings › Quarantine", page)            # the index itself never rides in the page
        self.assertEqual(S.JUMP_PATH, "/ui/api/jump")

    def test_script_reads_the_index_through_net(self):
        js = _src("ui/js/lib/power-jump.mjs")
        self.assertIn('getJSON("/ui/api/jump"', js)
        self.assertNotIn("fetch(", js)
        self.assertNotIn("innerHTML", js)


class Headings(unittest.TestCase):
    def test_every_hub_tab_is_headed_by_its_own_name(self):
        for _, name, tabs in S.HUB_TABS:
            for u, t in tabs:
                page = S.page(t, "", current=u)
                h1 = re.search(r"<h1>(.*?)</h1>", page).group(1)
                words = re.sub(r"<[^>]+>", "", re.sub(r"<span class=crsep.*?</span>|<span class=sr>.*?</span>", "", h1))
                self.assertTrue(words.endswith(t), (u, h1))
                if t != name:
                    self.assertIn(f"<span class=hubc>{S._e(name)}<span class=crsep aria-hidden=true> › </span>", h1)
                    self.assertIn(f"<title>{S._e(t)} · {S._e(name)} · Optimizearr</title>", page)
                else:
                    self.assertNotIn("hubc", h1)

    def test_settings_tabs_name_the_tab(self):
        page = S.render_settings([], True, tab="rules")
        self.assertIn("</span></span>Rules</h1>", page)
        self.assertIn("<title>Rules · Settings · Optimizearr</title>", page)

    def test_first_tabs_carry_the_hub_name(self):
        firsts = {name: tabs[0][1] for _, name, tabs in S.HUB_TABS}
        for name in ("Changes to apply", "Mis-scored files", "Setup", "Tasks and logs"):
            if name in firsts:
                self.assertEqual(firsts[name], name)

    def test_running_pill_names_the_job(self):
        h = S.running_html("verify")
        self.assertIn(f"Running: {S.job_label('verify')[0]}", h)
        self.assertNotIn("Running: verify<", h)


class KeepTheLibrary(unittest.TestCase):
    def tearDown(self):
        S.PAGE_PREFS.lib = None

    def test_links_between_library_pages_keep_lib(self):
        S.PAGE_PREFS.lib = "sonarr"
        tabs = S.hub_tabs("Organize", "/tiers/organize")
        self.assertIn("href='/tiers?lib=sonarr'", tabs)
        self.assertIn("href='/what-if?lib=sonarr'", tabs)
        self.assertIn("href='/explain'", tabs)                        # reads no library: plain
        nav = S.nav_html("/tiers/organize")
        self.assertIn("href='/preferences?lib=sonarr'", nav)
        self.assertIn("href='/ladder?lib=sonarr'", nav)
        self.assertIn("href='/queue'", nav)
        # from a page that shows no one library, the links stay plain
        self.assertNotIn("?lib=", S.nav_html("/queue"))

    def test_lib_must_be_a_library_name(self):
        self.assertEqual(S.request_lib("lib=sonarr-4k"), "sonarr-4k")
        for bad in ("lib=%3Cx%3E", "lib=a%20b", "lib=", "x=1", "lib=a'b"):
            self.assertIsNone(S.request_lib(bad), bad)
        S.PAGE_PREFS.lib = "<x>"
        self.assertIsNone(S.page_lib())
        self.assertEqual(S.lib_href("/tiers", "/tiers/organize"), "/tiers")

    def test_no_lib_plain_links(self):
        S.PAGE_PREFS.lib = None
        self.assertIn("href='/tiers'", S.hub_tabs("Organize", "/tiers/organize"))


class Css(unittest.TestCase):
    def test_held_pill_rule_is_inside_the_narrow_media_query(self):
        self.assertTrue(css_has_rule("header.top a.pill.heldpill+.hl", "margin-left", media="(max-width:1023px)"))
        self.assertFalse(css_has_rule("header.top a.pill.heldpill+.hl", "margin-left"))
        self.assertTrue(css_has_rule("header.top a.pill.heldpill", "display", media="(min-width:1024px)"))

    def test_width_button_shows_only_where_full_width_changes_something(self):
        cap = int(re.search(r"\.content\{[^}]*max-width:(\d+)px", S.CSS).group(1))
        side = int(re.search(r"--sidew:(\d+)px", S.CSS).group(1))
        self.assertTrue(css_has_rule("header.top .hl form.wdt", "display", media=f"(max-width:{cap + side}px)"))

    def test_tasks_took_column_is_not_display_none(self):
        for m in ("(min-width:761px) and (max-width:1279px)", "(min-width:1280px) and (max-width:1399px)"):
            self.assertTrue(css_has_rule("table.tasks:not(.toff) :is(th,td):nth-child(4)", "width", media=m), m)
            self.assertFalse(css_has_rule("table.tasks:not(.toff) :is(th,td):nth-child(4)", "display", media=m), m)

    def test_old_rows_are_not_faded(self):
        self.assertFalse(css_has_rule(".old", "opacity"))
        self.assertTrue(css_has_rule(".old", "color"))

    def test_confirm_footer_sticks(self):
        self.assertTrue(css_has_rule(".dlg>.dlg-f", "position"))
        self.assertIn(".dlg>.dlg-f{position:sticky;bottom:0", S.CSS)

    def test_sidebar_badges_end_at_one_edge(self):
        self.assertTrue(css_has_rule("nav summary.gp>:is(.n,.nsp)", "order"))

    def test_rank_pill_wraps_in_a_cell(self):
        self.assertTrue(css_has_rule("td .tier", "white-space"))


class Script(unittest.TestCase):
    def test_busy_buttons_keep_focus(self):
        for f in ("ui/js/lib/quick-theme.mjs", "ui/js/lib/quick-header.mjs"):
            js = _src(f)
            self.assertNotIn("disabled = true", js, f)
            self.assertIn('"aria-disabled"', js, f)

    def test_confirm_closes_on_back(self):
        js = _src("ui/js/lib/dialog-confirm.mjs")
        for ev in ("hashchange", "popstate"):
            self.assertIn(f'addEventListener("{ev}"', js)
            self.assertIn(f'removeEventListener("{ev}"', js)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_jump_matching(self):
        code = (
            "import {indexEntries,matchEntries,firstPick,bareLabel} from './ui/js/lib/power-jump.mjs';"
            "const ix={p:[['Ranks › Organize','/tiers/organize','order'],['Undo an apply','/backups','restore'],"
            "['Settings › Quarantine','/settings?tab=general#quarantine','expire']],j:[['verify','Config check']],"
            "g:'Tigole QxR',r:['x265 Tier 1']};const e=indexEntries(ix);"
            "const one=matchEntries(e,'organ',6);const g=matchEntries(e,'tigole',6);"
            "console.log(JSON.stringify({one:one.map(x=>x.href),g:g.map(x=>x.href),q:matchEntries(e,'quaran',6)"
            ".map(x=>x.href),pick:firstPick(one.length,0),b:bareLabel('To fix 9')}));")
        out = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, capture_output=True, text=True,
                             timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        r = json.loads(out.stdout)
        self.assertEqual(r["one"], ["/tiers/organize"])
        self.assertEqual(r["pick"], 0)
        self.assertTrue(r["g"] and r["g"][0].startswith("/tiers?q=Tigole"), r["g"])
        self.assertEqual(r["q"][0], "/settings?tab=general#quarantine")
        self.assertEqual(r["b"], "To fix")


if __name__ == "__main__":
    unittest.main()
