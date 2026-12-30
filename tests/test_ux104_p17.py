"""1.0.4 UX, package P17: the Upgrades page.

- 1.12: Upgrade search counts "better copies grabbed", Upgrades "upgrades imported (within N days of a search)"; each
  page links the other with one line on why the numbers differ.
- 1.31: Latest imports says how many imports Optimizearr keeps and that every import is in the arr's History; the
  download line says it holds the kept rows.
- 1.F7 / 7.F17: "Replaced with worse, or back and forth" (To fix's name) with a count per kind (going back and forth,
  replaced with a lower-scoring copy); counts agree in number ("1 earlier import", "grew the library").
- 1.F37: with a text search the totals are left out: "Showing imports matching ...: N".
- 1.F38: the space lines say "replacements"; the real upgrades are counted apart from the rest (arrtool.space_saved).
- 1.F39: every import that replaced a file says "replaced <rank> <score>"; an unknown old score is "?" with a key.
- 7.F16: the rank moves fold explains "→" and "no rank".
- 3.4: kinds of search through SWEEP_LANE_WORDS; the suggestion has no dead link and says the shares are in the config
  file (folded).
- 3.F12: a "Per library" heading; the summary table's names (and Upgrade search's) open that library's fold.
- 3.F13: About this page names what the page has. 3.F14: the toolbar's To fix link is not called "Looping titles".
- 7.F18: the download in plain values (upgrade / downgrade / unknown, local times, looping yes / no).
- 2.F8: on a phone the summary table is hidden (the lead has the totals) and a chain has no label column.
- Review fixes: the kept note with a library picked (the view the library links open); a search's count with a When or
  Kind pill matches the list; the links into the section name it as the page does; an "other" flagged title is never
  called an x264 swap; the Config file fold pairs each key with its name; a library the report lacks is said so; the
  demo counts its looping titles' imports."""
import csv
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def chain(*kinds):
    """a flagged title's chain: "up", "down", "same", "?" (old score unknown), "new\""""
    out = []
    for i, k in enumerate(kinds):
        c = {"date": f"2026-12-0{i + 1}T10:00:00", "tier": "x265 Prof", "score": 5200, "change": k,
             "release": f"Glass.Harbor.2019.x265-R{i}"}
        if k in ("up", "down", "same"):
            c.update(old=f"Glass.Harbor.2019.x264-O{i}", old_tier="(no rank)" if k == "up" else "x264 Tier 1",
                     old_score={"up": 0, "down": 9000, "same": 5200}[k])
        elif k == "?":
            c.update(old=f"Glass.Harbor.2019.x264-O{i}")
        out.append(c)
    return out


def report(flagged=(), lanes=None, space=None, recent=None, insts=1):
    r = {"app": "radarr", "imports": 41, "counts": {"up": 29, "down": 1, "same": 3, "new": 8},
         "score_gain": 1000, "flagged": list(flagged), "recent": recent or [],
         "space": space or {}, "moves": [["x264 Tier 1 -> x265 Prof", 9], ["(no rank) -> x265 SEV", 2]]}
    if lanes:
        r["sweep"] = {"searches": 400, "upgrades": 20, "yield_days": 3, "lanes": lanes}
    out = {"at": "2026-12-04T09:00:00", "days": 30, "instances": {"radarr": r}}
    if insts > 1:
        out["instances"]["sonarr"] = {"app": "sonarr", "imports": 5, "counts": {"up": 2}}
    return out


def loop(title="Glass Harbor", kinds=("up", "down", "same"), flags=None, item=25):
    return {"title": title, "item": item, "key": item,
            "flags": flags if flags is not None else ["imported 3 times in 30 days", "score went down"],
            "chain": chain(*kinds)}


class Words(unittest.TestCase):
    """1.12: one name per measure, and each page links the other"""

    def test_search_counts_grabs_and_links_upgrades(self):
        sw = {"days": 30, "libraries": {"radarr": {"searches": 40, "grabbed": 10, "remaining": 5}}}
        h = S.render_sweep_activity(sw)
        self.assertIn("better copies grabbed", h)
        self.assertIn("grabbed per search", h)
        self.assertNotIn("upgrades found", h)
        self.assertIn("href='/upgrades#per-library'", h)
        self.assertIn("so its number differs", h)
        self.assertIn("href='/upgrades?lib=radarr#u-radarr'", h)            # 3.F12: that library's fold, open

    def test_upgrades_counts_imports_and_links_search(self):
        h = S.render_upgrades(report(lanes={"x264": {"searches": 10, "earned": 1, "rate": 0.1}}))
        self.assertIn("upgrades imported (5%)", h)
        self.assertIn("when it arrived within 3 days of one of its searches", h)
        self.assertIn("<a href='/search#searches-30d'>Upgrade search</a> counts better copies grabbed instead", h)
        # G5: the legends are said once, above the libraries (never once in each library's fold)
        self.assertEqual(h.count("Better / worse: the new file scores higher"), 1)
        self.assertEqual(h.count("counts better copies grabbed instead"), 1)
        self.assertLess(h.index("<div class=ulegend>"), h.index("id='" + S.upgrade_lib_anchor("radarr") + "'"))
        # G11: the searches tile says its window
        self.assertIn("upgrade searches (33 days)", h)
        # an older report has no yield_days: "a few days"
        rep = report(lanes={"x264": {"searches": 10, "earned": 1, "rate": 0.1}})
        del rep["instances"]["radarr"]["sweep"]["yield_days"]
        self.assertIn("within a few days of one of its searches", S.render_upgrades(rep))


class LatestImports(unittest.TestCase):
    """1.31"""

    def test_heading_names_where_the_rest_are(self):
        rec = [{"title": "Glass Harbor", "date": "2026-12-03T10:00:00", "release": "Glass.Harbor.x265-A", "change": "up"}]
        h = S.render_upgrade_titles(report(recent=rec), {}, None)
        self.assertIn("Latest imports <span class=mut>(1 of 41 in 30 days)</span>", h)
        self.assertIn(f"newest {T.UPGRADE_RECENT_KEEP} imports", h)
        self.assertIn("Activity → History", h)

    def test_a_filter_says_it_looks_through_the_kept_imports_only(self):
        """1.3.0 (F5-3): "Replaced with worse (3)" while the library's count said 18"""
        rec = [{"title": "Glass Harbor", "date": "2026-12-03T10:00:00", "release": "Glass.Harbor.x265-A", "change": "down"}]
        rep = report(recent=rec)
        rep["instances"]["radarr"]["counts"] = {"down": 18}
        rep["instances"]["radarr"]["flagged"] = [{"title": "Glass Harbor", "flags": ["score went down"]}]
        t = text(S.render_upgrade_titles(rep, {"show": "down"}, None))
        self.assertIn("Replaced with worse (1)", t)
        self.assertIn("Found in the newest 1 of 41 imports in 30 days", t)
        self.assertIn("In all 41, 18 scored lower. The titles to look at are under", t)
        for q in ({"within": "7d"}, {"q": "glass"}, {"show": "grew"}):
            t = text(S.render_upgrade_titles(rep, q, None))
            self.assertIn("Found in the newest 1 of 41 imports", t, q)
            self.assertNotIn("scored lower", t, q)
        rep["instances"]["radarr"]["imports"] = 1                        # nothing left out: nothing to say
        self.assertNotIn("Found in the newest", S.render_upgrade_titles(rep, {"show": "down"}, None))

    def test_download_line_says_it_holds_the_kept_rows(self):
        rec = [{"title": f"T{i}", "date": "2026-12-03T10:00:00", "release": f"R{i}", "change": "up"}
               for i in range(S.ROW_CAP + 3)]
        # 1.1.2 (F4-01): the page holds its first 25 rows and one Show all; Show all holds ROW_CAP
        self.assertIn(f"Show all {S.ROW_CAP} →", S.render_upgrade_titles(report(recent=rec), {}, None))
        h = S.render_upgrade_titles(report(recent=rec), {"all": "1"}, None)
        self.assertIn(f"This list holds {S.ROW_CAP} of the {S.ROW_CAP + 3} · all {S.ROW_CAP + 3} are in the download", h)
        self.assertIn("not every import in Radarr/Sonarr", h)
        self.assertNotIn("the download has every row", h)


class KeptWithALibrary(unittest.TestCase):
    """1.31 on /upgrades?lib=X: the library links (summary table, Upgrade search) open this view"""

    def test_library_filter_keeps_the_kept_note(self):
        rec = [{"title": "Glass Harbor", "date": "2026-12-03T10:00:00", "release": "Glass.Harbor.x265-A", "change": "up"}]
        rep = report(recent=rec, insts=2)
        q = {"lib": "radarr"}
        h = S.render_upgrades(S.filter_upgrades(rep, q)[0], q=q)
        # radarr's own 41 imports, not the 46 of both libraries
        self.assertIn("Latest imports <span class=mut>(1 of 41 in 30 days)</span>", h)
        self.assertIn("Activity → History", h)
        # a time pill or a text search: the plain heading (the count is no longer the kept sample)
        self.assertNotIn("Latest imports", S.render_upgrade_titles(rep, {"lib": "radarr", "within": "7d"}))

    def test_a_library_the_report_lacks_is_named(self):
        q = {"lib": "radarr-classics"}
        h = S.render_upgrades(S.filter_upgrades(report(), q)[0], q=q)
        self.assertIn("No upgrade report for radarr-classics yet.", h)
        self.assertNotIn("Nothing for you to do", h)
        self.assertIn("<a href='/upgrades'>All libraries</a>", h)


class Flagged(unittest.TestCase):
    """1.F7 / 7.F17 / 1.F39"""

    def test_heading_and_two_counts(self):
        fl = [loop("A", ("up", "down", "same"), item=1)] + \
             [loop(f"D{i}", ("up", "down"), ["score went down"], item=10 + i) for i in range(15)]
        h = S.render_upgrades(report(fl))
        self.assertIn("<h2>Replaced with worse, or back and forth</h2><p class=ulead><b>16</b> in the report", h)
        self.assertIn("1 going back and forth, 15 replaced with a lower-scoring copy", h)
        self.assertNotIn("keeps going back", h)
        self.assertNotIn("Looping titles <span", h)
        lead = S.upgrades_summary_html(report(fl), report(fl)["instances"], 16)
        self.assertIn("16 titles to look at: 1 going back and forth, 15 replaced with a lower-scoring copy", lead)

    def test_kind_of_a_flagged_title(self):
        self.assertEqual(S.upgrade_flag_kind(loop()), "loop")
        self.assertEqual(S.upgrade_flag_kind(loop(kinds=("up", "down"), flags=["score went down"])), "down")
        self.assertEqual(S.upgrade_flag_kind(loop(kinds=("up", "same"), flags=["x265 replaced by x264"])), "x264")
        # a steady climb is no loop, even when an older report says "imported N times"
        climb = {"flags": ["imported 3 times in 30 days"], "chain": [{"score": 1}, {"score": 2}, {"score": 3}]}
        self.assertEqual(S.upgrade_flag_kind(climb), "other")
        # only the x264 flag is called an x264 swap; anything else is plain "other"
        self.assertEqual(S.upgrade_flag_words({"x264": 2, "other": 1}),
                         "2 x265 copies replaced by x264, 1 other title")

    def test_links_into_the_section_name_it(self):
        self.assertEqual(S.UPGRADE_FIND_LABEL, "Upgrades (replaced with worse, or back and forth)")
        self.assertIn(S.UPGRADE_FIND_LABEL, S.FIND_NONE_WORDS)
        self.assertEqual(S.ALERT_FIX["upgrade loops"][0], S.UPGRADE_LOOP_HEAD)
        self.assertTrue(S.ALERT_FIX["upgrade loops"][1].startswith("/upgrades"))

    def test_every_replacing_import_says_its_score_change(self):
        h = S.upgrade_chain_html(loop(kinds=("up", "down", "same", "?")), "radarr")
        self.assertIn("<span class='ok sdel'", h)                                 # an up import: a green +number
        self.assertIn("<span class='bad sdel'", h)
        self.assertIn("<b class='mut sdel' title='the score of the file it replaced is not on record'>?</b>", h)
        self.assertNotIn("Explain", h)                                            # one Explain per card, not per line
        self.assertIn("<summary>1 earlier import</summary>", h)                   # 7.F17: one import, no s
        self.assertIn("<summary>2 earlier imports</summary>",
                      S.upgrade_chain_html(loop(kinds=("up", "down", "same", "?", "up")), "radarr"))
        # 1.1.2 (F4-01): the chain and its key are on To fix's row; Upgrades' row keeps its one Explain
        page = S.render_upgrades(report([loop()]))
        self.assertEqual(page.count(">Explain the 3 releases</a>") + page.count(">Explain the 4 releases</a>"), 1)

    def test_one_library_grew_the_library(self):
        sp = {"30": {"sized": 2, "saved": -3_000_000_000, "grew": 1, "grew_bytes": 4e9}}
        rep = report(space=sp)
        h = S.upgrades_summary_html(rep, rep["instances"], 0)
        self.assertIn("Replacements grew the library by 3.0 GB", h)
        rep2 = report(space=sp, insts=2)
        self.assertIn("grew the libraries by", S.upgrades_summary_html(rep2, rep2["instances"], 0))


class Search(unittest.TestCase):
    """1.F37: a text search shows what it matched, never the whole server's totals"""

    def test_totals_hidden_while_searching(self):
        rec = [{"title": "Glass Harbor", "date": "2026-12-03T10:00:00", "release": "Glass.Harbor.x265-A",
                "change": "up"},
               {"title": "Paper Moons", "date": "2026-12-03T10:00:00", "release": "Paper.Moons.x265-A", "change": "up"}]
        rep = report([loop()], recent=rec, insts=2)
        q = {"q": "glass"}
        h = S.render_upgrades(S.filter_upgrades(rep, q)[0], q=q)
        self.assertIn("Showing imports matching “glass”: 1.", h)
        self.assertNotIn("with the filters below", h)
        self.assertIn("1 matching title is under", h)
        self.assertIn("Totals are left out while you search", h)
        self.assertNotIn("Last 30 days", h)
        self.assertNotIn("<table class=usum>", h)
        self.assertNotIn("id=per-library", h)
        self.assertNotIn("id='u-radarr'", h)
        # no filter: the totals and the per-library folds
        h = S.render_upgrades(rep)
        self.assertIn("Last 30 days: 46 imports, 31 of them upgrades", h)    # overnight review 14
        self.assertIn("id=per-library", h)


    def test_count_with_a_kind_or_time_pill_matches_the_list(self):
        rec = [{"title": "Glass Harbor", "date": "2026-12-03T10:00:00", "release": "Glass.Harbor.x265-A",
                "change": "up"},
               {"title": "Glass Harbor", "date": "2026-11-20T10:00:00", "release": "Glass.Harbor.x264-B",
                "change": "down", "score": 1, "old_score": 5}]
        rep = report(recent=rec)
        now = S.local_dt("2026-12-04T09:00:00")
        q = {"q": "glass", "show": "down"}
        h = S.render_upgrades(S.filter_upgrades(rep, q)[0], q=q, now=now)
        self.assertIn("Imports matching “glass”: 2; 1 with the filters below (replaced with worse).", h)
        self.assertIn("Replaced with worse <span class=mut>(1)</span>", h)
        q = {"q": "glass", "show": "down", "within": "24h"}
        h = S.render_upgrades(S.filter_upgrades(rep, q)[0], q=q, now=now)
        self.assertIn("Imports matching “glass”: 2; 0 with the filters below (replaced with worse, in the last 24 h).", h)
        self.assertIn("No import matches these filters", h)
        self.assertNotIn("Showing imports matching", h)


class Space(unittest.TestCase):
    """1.F38: replacements, with the real upgrades apart"""

    def test_space_saved_splits_upgrades_from_the_rest(self):
        now = T.utcnow()
        d = (now - __import__("datetime").timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
        rows = [{"date": d, "change": "up", "old_size": 10e9, "size": 4e9},
                {"date": d, "change": "down", "old_size": 3e9, "size": 5e9},
                {"date": d, "change": "same", "old_size": 2e9, "size": 2.5e9}]
        sp = T.space_saved(rows, [7], now)["7"]
        self.assertEqual((sp["saved"], sp["grew"], sp["sized"]), (3.5e9, 2, 3))
        self.assertEqual((sp["up"]["saved"], sp["up"]["grew"], sp["up"]["sized"]), (6e9, 0, 1))
        self.assertEqual((sp["other"]["saved"], sp["other"]["grew"], sp["other"]["sized"]), (-2.5e9, 2, 2))
        rep = report(space={"7": sp})
        h = S.render_upgrades(rep)
        self.assertIn("Space saved by replacements: <b class=ok>3.5 GB</b> (7 days)", h)
        self.assertIn("1 upgrade saved 6.0 GB", h)
        self.assertIn("2 other replacements (a lower, the same or an unknown score) grew 2.5 GB", h)
        self.assertNotIn("upgrades grew a file", h)

    def test_an_older_report_says_replacements(self):
        sp = {"30": {"sized": 4, "saved": 9_000_000_000, "grew": 2, "grew_bytes": 3e9}}
        h = S.render_upgrades(report(space=sp))
        self.assertIn("30 days: 2 replacements grew a file, +3.0 GB.", h)
        self.assertNotIn("upgrades grew a file", h)


class LanesAndMoves(unittest.TestCase):
    """3.4 / 7.F16"""

    def test_lane_words_and_no_dead_link(self):
        lanes = {"x264": {"searches": 300, "earned": 80, "worked": 80, "rate": 0.27, "suggest": "raise its cap"},
                 "cf_score": {"searches": 300, "earned": 2, "worked": 2, "rate": 0.0067, "suggest": "lower this lane's cap"}}
        h = S.render_upgrades(report(lanes=lanes))
        self.assertIn("x264 files</", h)
        self.assertIn("x265 below its best rank</", h)
        self.assertNotIn("<div class=v>cf_score<", h)
        self.assertNotIn("lane's cap", h)
        self.assertEqual(h.count("open=sweep#job-sweep"), 1)      # 1.0.5: only the fix kinds' fields, on Schedule
        self.assertIn("set in the config file", h)
        self.assertIn("<summary>Config file</summary>", h)
        # each key with the name the table uses, from the same dict
        for k, v in S.SWEEP_LANE_WORDS.items():
            self.assertIn(f"<code>{k}</code>: {S._e(v)}", h)
        self.assertIn("this kind earns its searches", h)
        self.assertEqual(S.lane_suggest_words({"suggest": "", "rate": 0.001}), "")
        self.assertEqual(S.lane_suggest_words({"suggest": "x", "rate": 0.1}), "")

    def test_rank_moves_explained(self):
        h = S.render_upgrades(report())
        self.assertIn("<summary>Rank moves (old → new)</summary>", h)
        self.assertIn("No rank: the release matched none of your ranks", h)
        self.assertIn(">x264 Tier 1 → x265 Prof</", h)
        self.assertIn(">no rank → x265 SEV</", h)
        self.assertNotIn("->", h.split("Rank moves", 1)[1].split("</details>", 1)[0])
        self.assertNotIn("(no rank)", h.split("Rank moves", 1)[1].split("</details>", 1)[0])


class LayoutAndLinks(unittest.TestCase):
    """3.F12 / 3.F13 / 3.F14 / 2.F8"""

    def test_per_library_heading_and_summary_links(self):
        rep = report(insts=2)
        h = S.render_upgrades(rep)
        self.assertIn("<h2 class=perlib id=per-library>Per library <span class=mut>(2)</span></h2>", h)
        self.assertLess(h.index("id=per-library"), h.index("id='u-radarr'"))
        self.assertIn("<a href='/upgrades?lib=sonarr#u-sonarr'>sonarr</a>", h)
        self.assertEqual(S.upgrade_lib_href("radarr 4k"), "/upgrades?lib=radarr%204k#u-radarr-4k")
        # one library alone: its fold is open
        one = report()
        self.assertIn("<section class='fold' id='u-radarr'><details open>", S.render_upgrades(one))

    def test_about_and_toolbar(self):
        what, todo = S.PAGE_INTRO["Upgrades"]
        self.assertNotIn("flagged", what + todo)
        self.assertNotIn("Keep this copy", what + todo)
        self.assertIn("Replaced with worse, or back and forth", todo)
        labels = [x[1] for x in S.PAGE_TOOLS["Upgrades"]]
        self.assertNotIn("Looping titles", labels)
        self.assertIn("To fix", labels)

    def test_phone_shows_the_totals_only(self):
        self.assertIn("@media (max-width:47.5em){table.usum{display:none}p.uphone{display:block}", S.CSS)
        self.assertIn("#needs table.cards td:nth-child(2)::before{display:none}", S.CSS)
        h = S.upgrades_summary_html(report(insts=2), report(insts=2)["instances"], 0)
        self.assertIn("<p class='mut uphone'><a href='#per-library'>Per library ↓</a></p>", h)


class Export(unittest.TestCase):
    """7.F18"""

    def test_plain_values_and_looping_flag(self):
        rec = [{"title": "Glass Harbor", "date": "2026-12-03T10:00:00Z", "release": "Glass.Harbor.x265-A",
                "change": "down", "item": 25, "score": 1800, "old_score": 3700, "tier": "x264 Tier 1",
                "old_tier": "(no rank)"},
               {"title": "Paper Moons", "date": "2026-12-03T11:00:00Z", "release": "Paper.Moons.x265-A", "change": "?",
                "item": 26},
               {"title": "Sea Fog", "date": "2026-12-02T11:00:00Z", "release": "Sea.Fog.x265-A", "change": "new",
                "item": 27}]
        rep = report([loop(item=25)], recent=rec)
        rows = S.upgrade_export_rows(S.upgrade_title_rows(rep, {})[0], rep)
        body, _ = S.export_body(rows, S.UPGRADE_EXPORT_COLS, "csv")
        got = list(csv.DictReader(io.StringIO(body)))
        self.assertEqual(list(got[0])[:4], ["library", "title", "imported_local", "change"])
        self.assertEqual(list(got[0])[-1], "looping")
        by = {r["title"]: r for r in got}
        self.assertEqual(by["Glass Harbor"]["change"], "downgrade")
        self.assertEqual(by["Paper Moons"]["change"], "unknown")
        self.assertEqual(by["Sea Fog"]["change"], "first copy")
        self.assertEqual(by["Glass Harbor"]["looping"], "yes")
        self.assertEqual(by["Paper Moons"]["looping"], "no")
        self.assertEqual(by["Glass Harbor"]["old_rank"], "no rank")
        self.assertRegex(by["Glass Harbor"]["imported_local"], r"^2026-12-0[23] \d\d:\d\d\Z")
        self.assertNotIn("T", by["Glass Harbor"]["imported_local"])

    def test_sonarr_rows_match_by_title(self):
        """an episode's looping flag comes from its title (a series id is every episode's)"""
        rep = {"at": "2026-12-04T09:00:00", "days": 30, "instances": {"sonarr": {
            "app": "sonarr", "imports": 2, "counts": {"down": 1, "up": 1},
            "flagged": [{"title": "Tide Line S01E02", "item": 7, "key": 7, "flags": ["score went down"],
                         "chain": chain("up", "down")}],
            "recent": [{"title": "Tide Line S01E02", "date": "2026-12-03T10:00:00Z", "release": "Tide.Line.S01E02-A",
                        "change": "down", "item": 7},
                       {"title": "Tide Line S01E03", "date": "2026-12-03T11:00:00Z", "release": "Tide.Line.S01E03-A",
                        "change": "up", "item": 7}]}}}
        by = {r["title"]: r["looping"] for r in S.upgrade_export_rows(S.upgrade_title_rows(rep, {})[0], rep)}
        self.assertEqual(by, {"Tide Line S01E02": "yes", "Tide Line S01E03": "no"})


class BigDemo(unittest.TestCase):
    """the states the demo used to hide: one-off downgrades among the loops, same-score swaps that grew a file, an
    unknown old score, no-rank moves, the lanes' kinds and many libraries"""

    def test_upgrades_page(self):
        st, page = get(DEMO.port, "/upgrades")
        self.assertEqual(st, 200)
        t = text(page)
        # R2-E (S07-03): the lead counts To fix's to-do rows, the resolved one said apart
        self.assertIn("17 titles to look at (1 more was resolved since the scan): 2 going back and forth, 15 replaced "
                      "with a lower-scoring copy", t)
        self.assertIn("All 17 on To fix", t)
        self.assertIn("17 files to do under Replaced with worse", t)
        self.assertIn("Replaced with worse, or back and forth", t)
        self.assertIn("18 in the report", t)                                # 1.1.2 (F4-05): To fix's number leads
        self.assertIn("other replacements (a lower, the same or an unknown score)", t)   # 1.F38
        self.assertIn("x264 files", t)                                     # 3.4
        self.assertIn("x265 below its best rank", t)
        self.assertNotIn("lane's cap", t)
        self.assertIn("no rank → x265", t)                                 # 7.F16
        self.assertIn("Per library (5)", t)                                # 3.F12
        self.assertIn("href='/upgrades?lib=radarr#u-radarr'", page)
        self.assertIn("Activity → History", t)                             # 1.31
        self.assertIn("score unknown", t)

    def test_search_and_export(self):
        t = text(get(DEMO.port, "/search")[1])
        self.assertIn("better copies grabbed", t)
        st, body = get(DEMO.port, "/upgrades/export?fmt=csv")
        self.assertEqual(st, 200)
        head = body.splitlines()[0]
        self.assertTrue(head.startswith("library,title,imported_local,change,"), head)
        self.assertTrue(head.endswith(",looping"), head)
        self.assertNotIn(",up,", body)
        t = text(get(DEMO.port, "/upgrades?q=Painted")[1])
        self.assertIn("Showing imports matching “Painted”", t)
        self.assertNotIn("Last 30 days", t)

    def test_export_with_a_search_keeps_the_looping_flag(self):
        """the download filtered by ?q= still reads looping from the whole report"""
        with open(os.path.join(DEMO.svc.state_dir, "upgrades.json")) as fh:
            rep = json.load(fh)
        title = rep["instances"]["radarr"]["flagged"][0]["title"]
        self.assertTrue(any(r["title"] == title for r in rep["instances"]["radarr"]["recent"]))
        st, body = get(DEMO.port, "/upgrades/export?fmt=csv&" + S.urllib.parse.urlencode({"q": title}))
        self.assertEqual(st, 200)
        got = [r for r in csv.DictReader(io.StringIO(body)) if r["title"] == title]
        self.assertTrue(got)
        self.assertTrue(all(r["looping"] == "yes" for r in got))

    def test_library_view_and_downgrades_agree(self):
        t = text(get(DEMO.port, "/upgrades?lib=radarr")[1])
        self.assertIn(f"newest {T.UPGRADE_RECENT_KEEP} imports", t)
        self.assertIn("Activity → History", t)
        with open(os.path.join(DEMO.svc.state_dir, "upgrades.json")) as fh:
            up = json.load(fh)["instances"]["radarr"]
        self.assertEqual(up["counts"]["down"], 18)                      # the 15 + 3 looping titles' downgrades
        self.assertEqual(len(up["recent"]), T.UPGRADE_RECENT_KEEP)
        self.assertIn("Replaced with worse (3)", text(get(DEMO.port, "/upgrades?show=down")[1]))
        self.assertIn("No upgrade report for radarr-classics yet",
                      text(get(DEMO.port, "/upgrades?lib=radarr-classics")[1]))


if __name__ == "__main__":
    unittest.main()
