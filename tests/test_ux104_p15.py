"""1.0.4 UX, package P15: the Indexers page.

- 1.7 / 1.F4 the lead counts what was checked: enabled indexers that work normally, the ones turned off (and how many
  can't work: definition gone, linked to Apps), enabled ones whose grabs seldom import, suggested priorities waiting
  (linked to #suggested); never "nothing to do here" while any of these is left. Disabled till gray when it's off.
- 1.F3 / 1.F35 each table names its source and time; flags from one source (the Apps check's table); "queries (incl.
  RSS)"; failures as a count with its %; "grabs the arrs recorded" vs "grabs Prowlarr counted"; whole days.
- 1.F30 the scorecard's backoff time through _when, marked "as of the scorecard"; dropped when the Apps check is shown.
- 1.F31 "⚠ failing" only with the failing flag. 1.F32 empty values sort last both ways. 1.F33 codec tags and cut-off
  pieces of a group's name are left out, and the page says so. 1.F34 "1 of 13 shown" and the bulk button covers all.
- 2.F3 the suggested priority in a neutral color, header "(lower is tried first)". 2.F11 the groups' imported OK %
  colored and named like the indexer table. 2.F17 in-step sync rows folded into one line of names.
- 3.F24 the buttons are named only when a row has them. 3.F36 "Fakes on To fix" only while there are fake-senders.
  7.F15 the Cleanuparr note sits with the release groups' table."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text as _text  # noqa: E402


def text(page):
    """the page's text with no space before punctuation (the helper puts one where a tag ended)"""
    return re.sub(r" ([).,:;])", r"\1", _text(page))


def at(h, name):
    """where a table cell holding exactly name starts (cardified or not)"""
    m = re.search(r">" + re.escape(name) + r"</(?:div|td)>", h)
    return m.start() if m else -1


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def fleet(rows, at=None, sync=None):
    pr = {"indexer_health": {"days": 30.0, "rows": rows}}
    if sync is not None:
        pr["sync"] = sync
    return {"at": at, "prowlarr": pr} if at else {"prowlarr": pr}


ON = {"name": "Good", "id": 1, "enable": True, "queries": 100, "rss_queries": 10, "failed_queries": 0, "grabs": 5}


class Lead(unittest.TestCase):
    def test_big_demo_counts_what_was_checked(self):
        t = text(get(DEMO.port, "/indexers")[1])
        self.assertIn("2 indexers need a look", t)
        self.assertIn("6 other enabled indexers work normally", t)
        self.assertIn("5 indexers are turned off in Prowlarr (2 can't work: their definition is gone, see Apps)", t)
        self.assertNotIn("nothing to do here", t)
        self.assertNotIn("All 13 indexers work normally", t)
        page = get(DEMO.port, "/indexers")[1]
        self.assertIn("see <a href='/apps?psev=info#prowlarr'>Apps</a>", page)

    def test_off_and_no_definition_are_counted_not_all_clear(self):
        rows = [dict(ON), dict(ON, name="Two", id=2),
                {"name": "Gone", "id": 3, "enable": False, "no_definition": True},
                {"name": "Old", "id": 4, "enable": False}]
        lead = S.indexers_lead(None, fleet(rows))
        self.assertIn("<b>2 enabled indexers work normally</b>", lead)
        self.assertIn("2 indexers are turned off in Prowlarr (1 can't work: its definition is gone", lead)
        self.assertNotIn("All 4", lead)
        # nothing off, nothing low, nothing waiting: the all-clear
        self.assertIn("<b>All 2 indexers work normally</b>: nothing to do here.",
                      S.indexers_lead(None, fleet([dict(ON), dict(ON, name="Two", id=2)])))

    def test_low_import_share_and_waiting_suggestions_are_never_nothing_to_do(self):
        rep = {"at": "2026-12-13T10:00:00", "indexers": [
            {"indexer": "Good", "success": 90, "priority": 25, "suggest": 10},
            {"indexer": "Poor", "success": 35, "priority": 25, "suggest": 40}],
               "indexer_health": {"rows": [{"name": "Good", "id": 1, "enable": True},
                                           {"name": "Poor", "id": 2, "enable": True}]}}
        lead = S.indexers_lead(rep, fleet([dict(ON), dict(ON, name="Poor", id=2)]))
        self.assertNotIn("nothing to do here", lead)
        self.assertIn("<b class=bad>Poor</b> is enabled, but only 35% of its grabs import.", lead)
        self.assertIn("<b>1 indexer works normally</b>", lead)
        self.assertIn("<a href='#suggested'>2 suggested priorities</a> are waiting", lead)
        # the anchor it links to is on the page
        self.assertIn("id=suggested", S.render_scorecard(rep, fleet=fleet([dict(ON), dict(ON, name="Poor", id=2)])))

    def test_disabled_till_is_gray_when_turned_off(self):
        rows = [{"name": "Was", "id": 5, "enable": False, "disabled_till": "2026-12-13T06:35:17Z"},
                {"name": "Now", "id": 6, "enable": True, "disabled_till": "2026-12-13T06:35:17Z", "flags": ["DISABLED"]}]
        h = S.render_fleet_indexers(fleet(rows))
        was = h[h.index("<tr id=r-ix-5>"):]
        now = h[h.index("<tr id=r-ix-6>"):]
        self.assertIn("<td><div class=mut>off until ", was[:was.index("</tr>")])
        self.assertIn("backed off by Prowlarr</b><div class=bad>off until ", now[:now.index("</tr>")])
        # 1.3.0: a flag on the row that has it, no column
        self.assertNotIn("disabled till", h)
        self.assertNotIn("off until", S.render_fleet_indexers(fleet([dict(rows[0], disabled_till=None), dict(rows[1], disabled_till=None)])))


class Sources(unittest.TestCase):
    def test_each_table_names_its_source_and_time_in_the_big_demo(self):
        t = text(get(DEMO.port, "/indexers")[1])
        self.assertRegex(t, r"From the Apps check, \d+ h ago: Prowlarr's own counts for the last 30 days")
        self.assertIn("From the last Indexers report, counted 19 h ago:", t)
        self.assertRegex(t, r"\d+ grabs Radarr and Sonarr recorded in the last 30 days")
        self.assertNotIn("30.0 days", t)
        self.assertIn("grabs Prowlarr counted", t)
        self.assertRegex(t, r"\d+ \(\d+ failed\)")      # Prowlarr's grabs, and how many failed
        self.assertIn("queries (including RSS)", t)
        # the fold's flags and backoff are left to the newer Apps check's table: one source for them
        self.assertIn("Flags and backoffs are in the table above, from the newer Apps check.", t)
        self.assertNotRegex(t, r"until \d{4}-\d\d-\d\dT")
        self.assertIn("2,650 (27%)", t)          # Orbit NZB: count and share in the Apps check's table
        self.assertIn("2,570 (27%)", t)          # and in the scorecard's older copy: the same share
        self.assertNotIn("(28%)", t)
        self.assertIn("9,640", t)                # counts beside it with the same separator
        self.assertNotIn(">9640<", get(DEMO.port, "/indexers")[1])

    def test_failures_count_and_share(self):
        self.assertEqual(S.ix_fail_cell(15, 5870), "15 (under 1%)")
        self.assertEqual(S.ix_fail_cell(2950, 2883), "2,950 (100%)")
        self.assertEqual(S.ix_fail_cell(0, 0), "0")
        self.assertEqual(S.whole_days(30.0), "30")

    def test_scorecard_alone_marks_its_backoff_as_of_then(self):
        rep = {"at": "2026-12-13T10:00:00", "days": 30.0, "grabs": 3, "indexers": [],
               "indexer_health": {"days": 30, "slow_ms": 3000, "fail_share": 0.2, "rows": [
                   {"name": "Slowpoke", "enable": True, "queries": 50, "rss_queries": 50, "failed_queries": 40,
                    "flags": ["DISABLED", "FAILING"], "disabled_till": "2026-12-13T06:35:17Z"}]}}
        h = S.render_scorecard(rep)
        self.assertNotIn("2026-12-13T06:35:17Z<", h)
        self.assertIn(", as of the scorecard</span>", h)
        self.assertIn("<time", h[h.index("Slowpoke"):])
        self.assertIn("40 (40%)", h)


class Rows(unittest.TestCase):
    def test_failing_mark_only_with_the_failing_flag(self):
        rows = [dict(ON, name="Quiet", id=7, flags=["ZERO-YIELD"], failed_queries=15, queries=5000),
                dict(ON, name="Broken", id=8, flags=["FAILING"], failed_queries=900, queries=1000)]
        h = S.render_fleet_indexers(fleet(rows))
        quiet = h[h.index("<tr id=r-ix-7>"):]
        quiet = quiet[:quiet.index("</tr>")]
        broken = h[h.index("<tr id=r-ix-8>"):]
        broken = broken[:broken.index("</tr>")]
        self.assertNotIn("failing: ", quiet)
        self.assertNotIn("⚠", quiet)
        self.assertIn("failing: </span>900", broken)

    def test_empty_values_sort_last_both_ways(self):
        rep = {"at": "2026-12-13T10:00:00", "days": 30, "grabs": 9, "indexers": [
            {"indexer": "Aa", "success": None, "grabs": 1}, {"indexer": "Bb", "success": 50, "grabs": 4},
            {"indexer": "Cc", "success": 90, "grabs": 4}],
               "groups": [{"group": "Nothing", "success": None, "grabs": 1}, {"group": "Bad", "success": 20, "grabs": 5},
                          {"group": "Good", "success": 95, "grabs": 5}]}
        for d in ("asc", "desc"):
            h = S.render_scorecard(rep, "ok", d)
            self.assertLess(-1, at(h, "Bb"))
            self.assertLess(at(h, "Bb"), at(h, "Aa"))
            self.assertLess(at(h, "Cc"), at(h, "Aa"))
            g = S.render_scorecard(rep, "gok", d)
            g = g[g.index("id=groups"):]
            self.assertLess(-1, at(g, "Bad"))
            self.assertLess(at(g, "Bad"), at(g, "Nothing"))
            self.assertLess(at(g, "Good"), at(g, "Nothing"))
        asc = S.render_scorecard(rep, "ok", "asc")
        self.assertLess(at(asc, "Bb"), at(asc, "Cc"))

    def test_group_fragments_and_tags_are_left_out_and_said(self):
        keep, cut = S.scorecard_groups_split([{"group": g, "grabs": 1} for g in (
            "C", "Cas", "CasS", "CasSt", "CasStu", "CasStudio", "x265", "DDP5", "AAC2", "H", "NTb", "FLUX")])
        # the tiers' aliases (CasSt, CasStu) fold into their group's row; the unknown pieces are left out
        self.assertEqual([r["group"] for r in keep], ["CasStudio", "NTb", "FLUX"])
        self.assertEqual(keep[0]["grabs"], 3)
        self.assertEqual(keep[0]["also"], ["CasSt", "CasStu"])
        self.assertEqual([n for n, _ in cut], ["C", "Cas", "CasS", "x265", "DDP5", "AAC2", "H"])
        t = text(get(DEMO.port, "/indexers")[1])
        groups = t[t.index("Release groups"):]
        self.assertIn("Northlight", groups)
        table = groups[:groups.index("names from release titles")]       # the table, not the list of left-out names
        for frag in (" Nort ", " Nor ", " x265 60", " DDP5 ", " H "):
            self.assertNotIn(frag, table.replace("\n", " "))
        self.assertRegex(groups, r"\d+ names from release titles that couldn't be read as a group .* are left out: "
                                 r"\d+ grabs are not in the table\. Show them")
        # the names themselves are on the page as text, not only in a hover
        page = get(DEMO.port, "/indexers")[1]
        names = page[page.index("are not in the table"):]
        self.assertIn("Nort (1)", names[:names.index("</details>")])

    def test_filter_says_how_many_are_shown_and_the_button_covers_all(self):
        page = get(DEMO.port, "/indexers?q=orbit")[1]
        t = text(page)
        self.assertIn("1 of 13 indexers shown", t)
        self.assertIn("1 of 8 indexers shown.", t)
        self.assertIn("Set the suggested priorities (4)", t)
        self.assertIn("sets all 4 suggestions, also the ones the filter hides", t)
        self.assertNotIn("filter hides", text(get(DEMO.port, "/indexers")[1]))


class Look(unittest.TestCase):
    def test_suggestion_is_neutral_and_the_header_says_lower_is_tried_first(self):
        page = get(DEMO.port, "/indexers")[1]
        self.assertIn("20 <b class=sugp>→ 40</b>", page)
        self.assertIn("25 <b class=sugp>→ 10</b>", page)
        self.assertNotIn("<b class=warn>→", page)
        self.assertIn(">Priority (lower is tried first)<", page)
        self.assertIn("b.sugp{color:var(--info)", S.CSS)

    def test_group_ok_is_colored_and_named_like_the_indexer_table(self):
        rep = {"days": 30, "grabs": 10, "indexers": [{"indexer": "X", "success": 90}],
               "groups": [{"group": "Bad", "success": 20, "grabs": 5}, {"group": "Good", "success": 95, "grabs": 5}]}
        h = S.render_scorecard(rep)
        self.assertRegex(h, r"sort=ok&amp;dir=\w+'[^>]*>Imported OK<")
        self.assertRegex(h, r"sort=gok&amp;dir=\w+#groups'[^>]*>Imported OK<")
        g = h[h.index("id=groups"):]
        self.assertRegex(g, r"class='num bad'>(?:<div class=v>)?20%")
        self.assertRegex(g, r"class='num ok'>(?:<div class=v>)?95%")

    def test_in_step_sync_rows_fold_into_one_line(self):
        sync = [{"arr": f"lib{i}", "state": "ok"} for i in range(11)] + \
            [{"arr": "odd", "state": "drift", "missing": ["IdxB"]}, {"arr": "far", "state": "no app"},
             {"arr": "far2", "state": "no app"}]
        h = S.render_prowlarr_sync(fleet([], sync=sync))
        self.assertIn("<details class=syncok><summary>11 libraries in step with Prowlarr</summary>", h)
        table = h[h.index("<table>"):h.index("</table>")]
        self.assertIn("odd", table)
        self.assertLess(h.index("</table>"), h.index("<details class=syncok>"))    # the rows that differ come first
        self.assertNotIn("lib3", table)
        self.assertNotIn("far", table)
        self.assertIn("Prowlarr has no app for these 2 libraries (add them in Prowlarr → Settings → Apps, or ignore "
                      "this if their indexers are set by hand): <b class=warn>far, far2</b>.", h)
        self.assertNotIn("(each)", h)
        one = S.render_prowlarr_sync(fleet([], sync=sync[:12] + [{"arr": "far", "state": "no app"}]))
        self.assertIn("<b class=warn>far</b>: Prowlarr has no app for this library", one)
        alone = S.render_prowlarr_sync(fleet([], sync=sync[:3]))
        self.assertIn("All 3 libraries in step with Prowlarr", alone)
        self.assertNotIn("<table>", alone)
        t = text(get(DEMO.port, "/indexers")[1])
        self.assertIn("8 libraries in step with Prowlarr", t)
        self.assertNotIn("All 8 libraries", t)          # four more have no app: not all of them


class ReviewFixes(unittest.TestCase):
    def test_low_share_says_enabled_only_when_the_apps_check_does(self):
        rep = {"indexers": [{"indexer": "Gone", "success": 0, "resolved": 9},
                            {"indexer": "A", "success": 90, "resolved": 9}]}
        lead = S.indexers_lead(rep, fleet([dict(ON, name="A")]))
        self.assertNotIn("Gone</b> is enabled", lead)
        self.assertIn("Only 0% of <b class=bad>Gone</b>'s grabs import.", lead)
        # no Apps check at all: nothing backs "enabled" either
        self.assertIn("Only 0% of <b class=bad>Gone</b>'s grabs import.", S.indexers_lead(rep, None))
        both = S.indexers_lead(rep, fleet([dict(ON, name="A"), dict(ON, name="Gone", id=2)]))
        self.assertIn("<b class=bad>Gone</b> is enabled, but only 0% of its grabs import.", both)

    def test_one_failed_grab_is_too_few_to_name(self):
        rep = {"indexers": [{"indexer": "Good", "success": 0, "resolved": 1}]}
        lead = S.indexers_lead(rep, fleet([dict(ON)]))
        self.assertNotIn("grabs import", lead)
        self.assertIn("nothing to do here", lead)
        enough = {"indexers": [{"indexer": "Good", "success": 0, "resolved": S.arrtool.SCORE_MIN_GRABS}]}
        self.assertIn("only 0% of its grabs import", S.indexers_lead(enough, fleet([dict(ON)])))

    def test_none_enabled_is_said_once(self):
        lead = S.indexers_lead(None, fleet([{"name": "Off", "id": 1, "enable": False},
                                            {"name": "Gone", "id": 2, "enable": False, "no_definition": True}]))
        self.assertIn("<b>None of the 2 indexers is enabled in Prowlarr</b>.", lead)
        self.assertNotIn("turned off in Prowlarr (", lead)
        self.assertIn("1 indexer can't work: its definition is gone", lead)
        one = S.indexers_lead(None, fleet([{"name": "Off", "id": 1, "enable": False}]))
        self.assertIn("<b>The 1 indexer is turned off in Prowlarr</b>.", one)
        self.assertEqual(one.count("turned off"), 1)

    def test_buttons_sentence_agrees_in_number_and_a_true_share_is_not_printed(self):
        rows = [dict(ON, name="Aa", id=1, flags=["FAILING"]), dict(ON, name="Bb", id=2, flags=["FAILING"])]
        lead = S.indexers_lead({"indexers": [{"indexer": "Aa", "success": True}]}, fleet(rows))
        self.assertIn("<b>Aa</b> fails many of its searches.</span><span class=ln><b>Bb</b> fails many of its searches.", lead)
        self.assertNotIn("True%", lead)
        # the lead names the indexers; the rows' buttons explain themselves, so no sentence about them
        self.assertNotIn("buttons", lead)
        self.assertNotIn("buttons", S.indexers_lead(None, fleet(rows[:1])))
        self.assertNotIn("buttons", S.indexers_lead(None, fleet([{"name": "Cc", "enable": True,
                                                                  "flags": ["FAILING"]}])))

    def test_flags_stay_with_the_scorecard_when_the_apps_check_has_no_rows(self):
        rep = {"at": "2026-12-13T10:00:00", "days": 30, "grabs": 1, "indexers": [],
               "indexer_health": {"days": 30, "slow_ms": 3000, "fail_share": 0.2, "rows": [
                   {"name": "Slowpoke", "enable": True, "queries": 50, "rss_queries": 50, "failed_queries": 40,
                    "flags": ["FAILING"], "disabled_till": "2026-12-13T06:35:17Z"}]}}
        err = {"prowlarr": {"indexer_health": {"error": "HTTP 500", "rows": []}}}
        h = S.render_scorecard(rep, fleet=err)
        self.assertIn("HTTP 500", h)
        self.assertNotIn("Flags and backoffs are in the table above", h)
        self.assertIn("<th>flags</th>", h)
        self.assertIn("failing</b>", h[h.index("Slowpoke"):])
        self.assertIn(", as of the scorecard</span>", h)
        # with real rows above, they are left to that table
        h = S.render_scorecard(rep, fleet=fleet([dict(ON)]))
        self.assertIn("Flags and backoffs are in the table above", h)
        self.assertNotIn("as of the scorecard</span>", h)

    def test_known_short_groups_are_kept_and_fragments_need_fewer_grabs(self):
        g = lambda n, c: {"group": n, "grabs": c}            # noqa: E731
        keep, cut = S.scorecard_groups_split([g("EDGE2020", 3), g("PSA", 2), g("PSArips", 9), g("CM", 4),
                                              g("Foo", 1), g("FooBar", 5), g("Zed", 8), g("ZedLong", 2)])
        kept = [r["group"] for r in keep]
        self.assertIn("PSA", kept)                 # the tiers know it: never left out
        self.assertIn("CM", kept)                  # a two-letter name is not a fragment by itself
        self.assertIn("Zed", kept)                 # more grabs than the longer name: a group of its own
        self.assertEqual(cut, [("Foo", 1)])
        self.assertTrue(S.group_is_known("CasSt"))
        self.assertEqual(S.group_alias_of("CasSt"), "CasStudio")
        self.assertEqual(S.group_alias_of("CasStudio"), "")


class Words(unittest.TestCase):
    def test_buttons_named_only_when_a_row_has_them(self):
        quiet = S.render_fleet_indexers(fleet([dict(ON), {"name": "Off", "id": 2, "enable": False}]))
        self.assertNotIn("Retest…", quiet)
        self.assertNotIn("Disable…", quiet)
        self.assertIn("To change an indexer: Prowlarr → Indexers", quiet)
        one = S.render_fleet_indexers(fleet([dict(ON, name="Zero", id=3, flags=["ZERO-YIELD"])]))
        self.assertIn("Disable… on a row shows what it changes and asks first", one)
        self.assertNotIn("Retest…, ", one)
        self.assertIn("When the Apps check flags an indexer", S.PAGE_INTRO["Indexers"][1])

    def test_fakes_toolbar_link_only_with_fake_senders(self):
        page = get(DEMO.port, "/indexers")[1]
        tb = page[page.index("<div class=tb>"):]
        tb = tb[:tb.index("</div>")]
        self.assertNotIn("Fakes on To fix", tb)              # the big demo has no fake-senders
        rep = {"days": 30, "grabs": 5, "indexers": [], "lq_candidates": [{"group": "Spam", "why": "5 of 5"}]}
        h = S.render_scorecard(rep)
        tb = h[h.index("<div class=tb>"):]
        self.assertIn("Fakes on To fix", tb[:tb.index("</div>")])
        h = S.render_scorecard(None)
        self.assertNotIn("Fakes on To fix", h)

    def test_cleanuparr_note_sits_with_the_groups_table(self):
        rep = {"days": 30, "grabs": 5, "indexers": [], "groups": [{"group": "Good", "success": 95, "grabs": 5}]}
        h = S.render_scorecard(rep)
        g = h[h.index("id=groups"):]
        self.assertLess(g.index("Cleanuparr"), g.index("</details>"))
        self.assertNotIn("<section class=mut>Failures another tool", h)
        self.assertNotIn("Cleanuparr", S.render_scorecard({"days": 30, "grabs": 0, "indexers": []}))


if __name__ == "__main__":
    unittest.main()
