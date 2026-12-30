"""1.1.2, batch H: the jump box's index, the page headings, links that keep the library, the header's held pill and
the other navigation and layout rules (no demo server: page() and the CSS as served)."""
import json
import os
import re
import sys
import unittest
from unittest import mock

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
        for u, t, _name in S.hub_pages():
            self.assertIn(u, hrefs, t)
            # a tab is found by its own name: the label ends with it ("Ladder › Groups")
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
        self.assertIn("/undo", [h for _t, h in S.jump_match("undo")])
        self.assertEqual(S.jump_match("all undos")[0][1], "/undo")
        # 1.1.5: the names of the pages that moved into the Ladder and Styles still find them
        for q, u in (("ranks", "/ladder"), ("preferences", "/styles/about"), ("what if", "/what-if"),
                     ("explain", "/explain"), ("templates", "/templates"), ("legacy labels", "/ladder?tab=own")):
            self.assertIn(u, [h for _t, h in S.jump_match(q)], q)

    def test_the_box_answers_a_need_not_only_a_name(self):
        """1.1.10: "stop everything" found nothing, and Find asked why the title Stop Everything wasn't upgraded"""
        for q, u in (("stop everything", "/settings?tab=general#report-only"), ("pause everything", "/settings?tab=general#report-only"),
                     ("stop", "/settings?tab=general#report-only"), ("why not", "/search#why-not"),
                     ("not upgraded", "/search#why-not"), ("last night", "/activity?kind=overnight"),
                     ("overnight", "/activity?kind=overnight"), ("manual import", "/queue"), ("worse", "/upgrades"),
                     ("downgraded", "/upgrades"), ("free space", "/storage"), ("recycle bin", "/storage"),
                     ("space saved", "/storage"), ("duplicates", "/fix"), ("broken files", "/fix"), ("errors", "/fix"),
                     ("updates", "/system/about"), ("changelog", "/system/about"), ("dark mode", "/settings?tab=general#theme")):
            got = [h for _t, h in S.jump_match(q)]
            self.assertIn(u, got, q)
            if "report-only" in u:
                self.assertEqual(got[0], u, q)
        h = S.render_find("stop everything", [], [], titles=([], 0), pages_=S.jump_match("stop everything"))
        self.assertLess(h.index("Pause all changes"), h.index("Looking for a title?"))
        self.assertIn("<h2>Why not</h2>", S.render_find("paper lantern", [], [], titles=([], 0), pages_=[]))

    def test_the_phones_sheet_has_find_first(self):
        """1.1.10: a plain link, so it works with script off; the theme switch stays in the header (decided 2026-12-18)"""
        links = S.nav_html("/", 3).split("<div class=links>", 1)[1]
        self.assertTrue(links.startswith("<div class=mtools><a class=mfind href='/find'>Find a page or title</a></div>"))
        self.assertTrue(css_has_rule("nav .mtools", "display"))
        self.assertTrue(css_has_rule("header.top .hl a[href='/help']", "display", media="(max-width:47.9375em)"))
        self.assertIn("<form class=findbig method=get action='/find' role=search><input type=search name=q", S.render_find("", [], []))

    def test_index_is_served_once_by_hash_not_inline(self):
        data, h = S.jump_bytes()
        self.assertRegex(h, r"\A[0-9a-f]{12}\Z")
        self.assertEqual(json.loads(data.decode()), S.jump_index())
        self.assertLess(len(data), 20000)
        page = S.page("Status", "")
        self.assertIn(f"<form class=find method=get action='/find' role=search data-jump={h}>", page)
        self.assertNotIn("Settings › Quarantine", page)            # the index itself never rides in the page
        self.assertEqual(S.JUMP_PATH, "/ui/api/jump")

    def test_field_names_are_a_file_of_their_own(self):
        """1.2.10 (X4-1): read after the index, which names its hash"""
        data, h = S.jump_fields_bytes()
        self.assertRegex(h, r"\A[0-9a-f]{12}\Z")
        self.assertEqual(S.jump_index()["x"], h)
        self.assertEqual(json.loads(data.decode()), S.jump_fields())
        self.assertLess(len(data), 10000)
        cards = [u for u, _f in S.jump_fields()]
        self.assertEqual(len(cards), len(set(cards)))
        self.assertEqual(set(cards) - {u for _l, u, _w in S.jump_index()["p"]} - {S.schedule_url(j) for j, _t in S.jump_index()["j"]},
                         set(), "a card that the index doesn't have")
        self.assertNotIn("Grace period", S.page("Status", ""))

    def test_the_words_open_the_same_place_in_find_and_in_the_script(self):
        """1.2.10 (X4-1): dev/js/test/power-jump.test.mjs reads the same table"""
        with open(os.path.join(HERE, "jump_words.json"), encoding="utf-8") as fh:
            t = json.load(fh)
        for q, href in t["first"]:
            self.assertEqual((S.jump_match(q) or [("", "")])[0][1], href, q)
        # 1.3.0 (U3-1): ordinary phrases, and titles no page may answer for
        for q, href in t["everyday"]:
            self.assertIn(href, [h for _l, h in S.jump_match(q)], q)
        for q in t["no_page"]:
            self.assertEqual(S.jump_match(q), [], q)
        small = re.search(r'SMALL_WORDS = Object\.freeze\(\s*"([a-z ]+)"', _src("ui/js/lib/power-jump.mjs")).group(1)
        self.assertEqual(set(small.split()), set(S.JUMP_SMALL))
        ix = S.jump_index()
        for part, whole in ((t["p"], ix["p"]), (t["j"], ix["j"]), (t["fields"], S.jump_fields())):
            self.assertEqual([x for x in part if x not in whole], [], "jump_words.json has an old copy of these")

    def test_a_card_found_by_a_setting_names_it(self):
        self.assertEqual(S.jump_match("grace period"), [("Settings › Leaving Soon rules · Grace period (days)",
                                                         "/settings?tab=rules&open=leaving_soon#leaving_soon-grace_days")])
        self.assertEqual(S.jump_match("quarantine")[0][0], "Settings › Quarantine")          # by its own name: as it was
        self.assertEqual(S.jump_match("stop")[0][0], "Settings › Pause all changes")               # a setting comes last
        for q in ("keep seeding", "days", "timeout", "stop"):
            got = [h for _t, h in S.jump_match(q, 50)]
            self.assertEqual(len(got), len(set(got)), q)                                     # no place twice

    def test_without_the_names_the_box_works_as_before(self):
        with mock.patch.object(S, "_JUMP_CACHE", {}), mock.patch.object(S, "jump_fields", side_effect=KeyError("x")):
            self.assertEqual(S.jump_fields_bytes(), (b"", ""))
            self.assertEqual(S.jump_index()["x"], "")

    def test_script_reads_the_index_through_net(self):
        js = _src("ui/js/lib/power-jump.mjs")
        self.assertIn('getJSON("/ui/api/jump"', js)
        self.assertIn(f'getJSON("{S.JUMP_FIELDS_PATH}"', js)
        self.assertNotIn("fetch(", js)
        self.assertNotIn("innerHTML", js)


class Headings(unittest.TestCase):
    def test_every_hub_tab_is_headed_by_its_own_name(self):
        for hub, name, _tabs in S.HUB_TABS:
            for u, t, _row in S.hub_pages(hub):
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
        tabs = S.hub_tabs("What if", "/what-if")                    # 1.1.2: Organize is the Ladder
        self.assertIn("href='/ladder?lib=sonarr'", tabs)
        self.assertIn("href='/ladder?lib=sonarr&amp;tab=groups'", tabs)
        self.assertIn("href='/ladder?lib=sonarr&amp;tab=groups' aria-current=page", tabs)   # 1.3.0: What if goes with Groups
        self.assertNotIn("/what-if", tabs)
        self.assertIn("href='/explain'", tabs)                        # reads no library: plain
        nav = S.nav_html("/what-if")
        self.assertIn("href='/styles/about?lib=sonarr'", nav)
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
        self.assertEqual(S.lib_href("/ladder", "/what-if"), "/ladder")

    def test_no_lib_plain_links(self):
        S.PAGE_PREFS.lib = None
        self.assertIn("href='/ladder'", S.hub_tabs("What if", "/what-if"))


class Css(unittest.TestCase):
    def test_held_pill_rule_is_inside_the_narrow_media_query(self):
        self.assertTrue(css_has_rule("header.top a.pill.heldpill+.hl", "margin-left", media="(max-width:63.9375em)"))
        self.assertFalse(css_has_rule("header.top a.pill.heldpill+.hl", "margin-left"))
        self.assertTrue(css_has_rule("header.top a.pill.heldpill", "display", media="(min-width:64em)"))

    def test_width_button_shows_only_where_full_width_changes_something(self):
        cap = int(re.search(r"\.content\{[^}]*max-width:(\d+)px", S.CSS).group(1))
        side = int(re.search(r"--sidew:(\d+)px", S.CSS).group(1))
        self.assertTrue(css_has_rule("header.top .hl form.wdt", "display", media=f"(max-width:{cap + side}px)"))

    def test_tasks_took_column_is_not_display_none(self):
        for m in ("(min-width:47.5625em) and (max-width:79.9375em)", "(min-width:80em) and (max-width:87.4375em)"):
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

    # the jump box's matching (ui/js/lib/power-jump.mjs) is a node:test in dev/js/test/power-jump.test.mjs, run by
    # the CI js job: never a skip here when node is missing


if __name__ == "__main__":
    unittest.main()
