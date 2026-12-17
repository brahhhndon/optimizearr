"""the Apps page's order and folds, the sitewide wrap rules, commands in advice, To fix row menus and bars"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # also for `python3 -m unittest tests.NAME`
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_apps_buttons as AB  # noqa: E402
import test_fixhub as H  # noqa: E402


def sections(h):
    """[(id, open?)] of every fold_section, in page order"""
    return [(m.group(1), bool(m.group(2))) for m in
            re.finditer(r"<section class='fold[^']*' id='([\w-]+)'><details( open)?>", h)]


class AppsOrder(unittest.TestCase):
    def rep(self):
        r = S.clean_report("fleet", AB.fleet_rep())
        r["download_clients"] = [{"client": "qBittorrent", "ok": True, "connection": "connected", "queue": 1}]
        r["prowlarr"]["indexer_health"] = {"days": 30, "rows": [
            {"name": "Good", "enable": True, "queries": 9, "flags": []},
            {"name": "Off", "enable": False, "flags": []},
            {"name": "Flaky", "enable": True, "disabled_till": "2026-12-08T01:00:00Z", "flags": ["FAILING"]}]}
        return r

    def test_order_folds_and_problems_open(self):
        h = S.render_fleet(self.rep(), [{"pool": "x"}], {"rad": {"app": "radarr", "mode": "protect"}}, [])
        ids = [i for i, _ in sections(h)]
        order = ["arrs", "matrix", "prowlarr", "clients"]
        got = [i for i in ids if i in order]
        self.assertEqual(got, sorted(got, key=order.index))
        self.assertLess(h.index("class='fleetsum sc'"), h.index("id='arrs'"))        # the summary strip first
        self.assertIn("href='#prowlarr'", h)                                     # a warning links to its section
        opened = dict(sections(h))
        self.assertTrue(opened["arrs"])
        self.assertTrue(opened["prowlarr"])                                      # an indexer to look at: open
        self.assertFalse(opened["clients"])                                      # a healthy client: closed
        self.assertFalse(opened.get("matrix", False))                           # secondary: closed
        # every section on the page folds: no plain <section><h2>
        self.assertNotRegex(h, r"<section(?: id=[^>]*)?><h2>")
        self.assertNotIn("<h2>Disk space</h2>", h)                               # on Status; a link here
        self.assertIn("href='/storage#disk'", h)

    def test_indexers_problems_first_rest_folded(self):
        h = S.render_fleet_indexers(self.rep())
        self.assertLess(h.index(">Flaky<"), h.index(">Good<"))
        self.assertIn("Show 2 more (working normally or turned off)", h)
        self.assertIn("<tbody class=more>", h)


class Wrap(unittest.TestCase):
    def test_text_wrap_rules(self):
        self.assertIn("text-wrap:pretty", S.CSS)
        self.assertIn("text-wrap:balance", S.CSS)
        self.assertNotIn("max-width:75ch", S.CSS)

    def test_commands_never_break_inside_a_token(self):
        h = S.fix_area_cmd("language")
        self.assertIn("<summary>Advanced: the right track is in the file", h)
        self.assertIn("<span class=arg>flag-default=0</span>", h)
        self.assertIn("mkvmerge -i FILE", h)
        self.assertIn("code.cmd .arg{white-space:nowrap}", S.CSS)
        self.assertNotIn("word-break:break-all;user-select:all", S.CSS)
        p = S.prose_html("add --apply, set queue_clean.apply in instances.json, e.g. this")
        for t in ("--apply", "queue_clean.apply", "instances.json"):
            self.assertIn(f"<code class=tok>{t}</code>", p)
        self.assertNotIn("<code class=tok>e.g</code>", p)

    def test_fold_chevrons_centered(self):
        self.assertIn("section.fold>details>summary{display:flex;align-items:center", S.CSS)


def fix_item(**k):
    return dict({"id": "loops:sonarr:k", "area": "loops", "library": "sonarr", "what": "Stick · S02E03", "detail": "d",
                 "fix": "f", "ignored": False,
                 "acts": [{"do": "search", "label": "Search episode"}, {"do": "refresh", "label": "Refresh"}],
                 "link": "/upgrades", "snooze": {"instance": "sonarr", "item": "4", "season": "2", "title": "Stick"},
                 "overlay": {"instance": "sonarr", "item": 4, "title": "Stick"}}, **k)


class RowMenus(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def page(self, n=2):
        items = [fix_item(id=f"loops:sonarr:{k}", what=f"T{k}") for k in range(n)]
        return S.render_fix(items, area="loops", ov={"sonarr": ["Keep", "Efficient"]},
                            arrs={"sonarr": {"ui": "http://s:8989", "app": "sonarr"}})

    def menus(self, h):
        return re.findall(r"<span class=rmp role=group.*?<label for=rm-[0-9a-f]{12} class=rmc>Close ✕</label></span>", h)

    def test_one_open_at_a_time_close_inside_no_nested_popup(self):
        h = self.page()
        ms = self.menus(h)
        self.assertEqual(len(ms), 2)
        # each menu is its own tick box (Tab reaches every More), its Close unticks that same box
        boxes = re.findall(r"<input type=checkbox id=(rm-[0-9a-f]{12}) class=rmr", h)
        self.assertEqual(len(boxes), 2)
        for b, m in zip(boxes, ms):
            self.assertIn(f"<label for={b} class=rmc>Close ✕</label>", m)
        self.assertNotIn("type=radio name=rowmenu", h)                         # no page-wide group, no hidden "none"
        self.assertNotIn("rm-none", h)
        # one shown at a time: focus inside one menu hides any other open one
        self.assertIn("body:has(span.rmenu:focus-within) span.rmenu:not(:focus-within)>input.rmr:checked~span.rmp"
                      "{display:none}", S.CSS)
        for m in ms:
            self.assertNotIn("<details", m)                                     # never a popup in a popup
            self.assertIn(">Hide this row:</span>", m)                         # More holds Hide
            self.assertIn(">Skip in upgrade search:</span>", m)
            self.assertIn(">Open in Sonarr ↗</a>", m)                          # words, never a bare icon
            for b in re.findall(r"<button[^>]*>(.*?)</button>", m):
                self.assertTrue(re.sub(r"<[^>]+>", "", b).strip(), m)          # every item has text
        self.assertNotIn("details class=hide", h)

    def test_one_tick_box_per_row_and_a_bar_per_section(self):
        h = self.page()
        self.assertEqual(len(re.findall(r"type=checkbox form=bh?[-\w]* ", h)), 2)        # one tick box a row
        self.assertEqual(h.count("type=checkbox form=bh-loops "), 2)
        self.assertEqual(h.count("<form id=bh-loops "), 1)
        self.assertIn("Selected in this section:", h)
        self.assertIn("select_all=loops", h)
        self.assertLess(h.index("<form id=bh-loops "), h.index("</section>", h.index("id='loops'")))

    def test_menu_above_the_bulk_bar(self):
        z = int(re.search(r"input\.rmr:checked~span\.rmp\{[^}]*z-index:(\d+)", S.CSS).group(1))
        bar = int(re.search(r"form\.bulk\.stick\{position:sticky;bottom:0;z-index:(\d+)", S.CSS).group(1))
        self.assertGreater(z, bar)

    def test_episode_title_names_its_season_once(self):
        self.assertEqual(S._title({"title": "Stick S02E03", "season": 2}), "Stick · S02E03")
        self.assertEqual(S._title({"title": "Stick", "season": 2}), "Stick S02")


class SectionBars(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = lambda: None

    def test_mismatches_bar_per_section(self):
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr2": {"app": "radarr", "mode": "tiered"}}
        row = {"title": "Heat", "item": 5, "cause": "naming", "name": "Heat.mkv", "group": "G", "tier": "t1"}
        two = [dict(row), dict(row, title="Ronin", item=6, name="Ronin.mkv")]      # M19: the bar needs 2 rows
        mm = {"at": "x", "instances": {n: {"counts": {"naming": 2}, "rows": [dict(r) for r in two]} for n in libs}}
        h = S.render_mismatches(mm, lambda *a: [], libs=libs, q={})
        for n in libs:
            fid = S.section_form_id("mm", n)
            self.assertEqual(h.count(f"<form id={fid} "), 1)
            self.assertEqual(h.count(f"type=checkbox form={fid} "), 2)              # names only its own rows
        self.assertEqual(h.count("Select all (2)"), 2)                           # two titles each: all of them
        one = S.render_mismatches(mm, lambda *a: [], libs=libs, q={"select_all": "radarr2"})
        ticked = re.findall(r"type=checkbox form=([\w-]+) [^>]* checked>", one)
        self.assertEqual(ticked, [S.section_form_id("mm", "radarr2")] * 2)            # Select all is per section


class OldSubAudit(H.Hub):
    def rows(self, row):
        H.wj(self.state, "sub-audit.json", {"instances": {"radarr": {"app": "radarr", "missing": [row]}}})
        return [i for i in self.service(jobs={}).fix_items() if i["area"] == "subs"]

    def test_old_report_is_not_advice(self):
        r = self.rows({"title": "Dumbo", "year": 1941, "id": 5, "audio": "fre", "files": 1, "seasons": [],
                       "subs": "none"})
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["fix"], S.SUBS_OLD_REPORT)
        self.assertIn("dub or foreign original? Check again to tell", r[0]["detail"])
        self.assertIn(S._e("couldn't tell a dub"), S.render_fix(r, area="subs"))

    def test_new_report_gives_advice(self):
        r = self.rows({"title": "Parasite", "year": 2019, "id": 21, "audio": "kor", "files": 1, "seasons": [],
                       "subs": "none", "original": "kor", "dub": False})
        self.assertEqual(len(r), 1)
        self.assertNotEqual(r[0]["fix"], S.SUBS_OLD_REPORT)
        self.assertIn("original kor", r[0]["detail"])


if __name__ == "__main__":
    unittest.main()
