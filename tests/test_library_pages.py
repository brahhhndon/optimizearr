"""The Library pages (Upgrades, Mismatches, Naming fix, Storage, Trends, Weekly, Explain, title
pages, Find). Made-up names only."""
import datetime
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}
NOW = datetime.datetime(2026, 12, 4, 12, 0, 0)


def upgrades(flagged=True, saved=-30_000_000_000, sweep=None):
    chain = [{"date": "2026-11-26", "tier": "x265 Tier 2", "score": 3700, "release": "Glass.Harbor.2019.x265-AAA",
              "change": "up"},
             {"date": "2026-12-02", "tier": "x264 Tier 1", "score": 1800, "release": "Glass.Harbor.2019.x264-BBB",
              "change": "down", "old_tier": "x265 Tier 2", "old_score": 3700, "old": "Glass.Harbor.2019.x265-AAA"}]
    r = {"app": "radarr", "imports": 41, "counts": {"up": 29, "down": 1, "same": 3, "new": 8}, "score_gain": 58000,
         "space": {"30": {"sized": 10, "saved": saved, "grew": 1, "grew_bytes": 7_100_000_000}},
         "recent": [{"title": "Glass Harbor", "item": 25, "date": "2026-12-02T08:00:00Z", "change": "down",
                     "release": "Glass.Harbor.2019.x264-BBB", "score": 1800, "old_score": 3700, "size": 12e9,
                     "old_size": 5e9},
                    {"title": "Paper Moons", "item": 26, "date": "2026-12-01T08:00:00Z", "change": "up",
                     "release": "Paper.Moons.2013.x265-AAA", "score": 3700, "old_score": 1800, "size": 4e9,
                     "old_size": 10.4e9}]}
    if flagged:
        r["flagged"] = [{"title": "Glass Harbor", "item": 25, "key": 25, "flags": ["score went down"], "chain": chain}]
    if sweep:
        r["sweep"] = sweep
    return {"at": "2026-12-04T09:00:00", "days": 30, "instances": {"radarr": r, "sonarr": {"app": "sonarr",
                                                                                           "imports": 0}}}


class Upgrades(unittest.TestCase):
    def page(self, **kw):
        return S.render_upgrades(upgrades(**kw), "", None, LIBS, "", "", {}, NOW)

    def test_needs_a_look_comes_first(self):
        h = self.page()
        self.assertIn("<h2>Replaced with worse, or back and forth</h2>", h)
        self.assertLess(h.index("id=needs"), h.index("id=titles"))
        self.assertLess(h.index("id=titles"), h.index("id='u-radarr'"))
        self.assertIn("<span class='pill lab'>radarr</span>", h)
        self.assertIn("<tr id='r-u-radarr-25", h)                                     # one row per title
        self.assertIn("class='urow f-bad'", h)
        # with two libraries the per-library numbers start folded
        self.assertIn("<section class='fold' id='u-radarr'><details><summary>", h)
        self.assertNotIn("id=needs", self.page(flagged=False))

    def test_chain_releases_link_to_explain(self):
        h = self.page()
        self.assertIn("href='/explain?from=upgrades&amp;title=Glass.Harbor.2019.x264-BBB&amp;instance=radarr'", h)
        self.assertEqual(h.count(">Explain both</a>"), 1)                                   # one Explain per title
        self.assertIn("titles=Glass.Harbor.2019.x265-AAA%0AGlass.Harbor.2019.x264-BBB", h)
        self.assertIn("<span class=mut>Before</span>", h)                       # 1.1.2: Before / Now

    def test_minus_signs_and_size_color(self):
        h = self.page()
        self.assertIn("<span class=bad>−1,900</span>", h)
        self.assertIn("<span class=sgrow>+7 GB</span>", h)                   # the file grew (slate, as its bar)
        self.assertIn("<span class=ok>−6.4 GB</span>", h)                      # smaller is good
        self.assertNotIn(">-1,900<", h)
        self.assertEqual(S.gb_signed(-1.5), "−1.5 GB")
        self.assertEqual(S.gb_signed(-6.4), "−6.4 GB")          # review 6: as Status writes it
        self.assertEqual(S.gb_signed(0.04), "+0.04 GB")
        self.assertEqual(S.gb_signed(1234.56), "+1,234.6 GB")
        self.assertEqual(S.bytes_signed(-2_000_000_000), "−2.0 GB")

    def test_heading_follows_the_filter_and_explains_the_gap(self):
        h = self.page()
        self.assertIn("<h2>Latest imports <span class=mut>(2 of 41 in 30 days)</span></h2>", h)   # the gap, in the heading
        self.assertIn("<div class='qf sub' role=navigation aria-label='Kind'>", h)
        self.assertIn("<h2>Files that grew <span class=mut>(1)</span></h2>", S.render_upgrade_titles(upgrades(), {"show": "grew"}, LIBS, NOW))

    def test_downgrade_row_has_a_button(self):
        h = S.render_upgrade_titles(upgrades(), {}, LIBS, NOW)
        row = h[h.index("Glass Harbor"):h.index("Paper Moons")]
        self.assertIn("Interactive Search", row)
        self.assertIn("Replaced with worse, or back and forth ↑", row)

    def test_space_grew_is_said_plainly(self):
        h = self.page()
        self.assertIn("<b class=warn>grew</b> the library by <b class=warn>30.0 GB</b>", h)
        self.assertIn("href='/upgrades?show=grew&amp;lib=radarr#titles'", h)
        self.assertIn("Space saved by replacements: <b class=ok>12.0 GB</b>", self.page(saved=12_000_000_000))

    def test_what_brought_the_upgrades_is_said(self):
        rep = upgrades()
        said = lambda: S.render_upgrades(rep, "", None, LIBS, "", "", {}, NOW)       # noqa: E731
        self.assertNotIn("by RSS", said())                                             # a report from before 1.3.0
        rep["instances"]["radarr"]["up_by"] = {"rss": 20, "search": 6, "hand": 3, "other": 0}
        self.assertIn("<p class=mut>Upgrades in 30 days: 20 by RSS, 6 by searches, 3 by hand.</p>", said())
        rep["instances"]["radarr"]["up_by"]["other"] = 1200
        self.assertIn("3 by hand, 1,200 not known.</p>", said())
        rep["instances"]["radarr"]["up_by"] = {"rss": 0, "search": 0, "hand": 0, "other": 9}
        self.assertNotIn("by RSS", said())                                             # nothing known: no line

    def test_tiles_and_lanes(self):
        h = self.page(sweep={"searches": 400, "upgrades": 20, "saved": 5_000_000_000,
                             "lanes": {"cutoff": {"searches": 300, "earned": 3, "worked": 3, "rate": 0.01, "suggest": "slow it down"}}})
        self.assertIn("per upgrade", h)
        self.assertNotIn("total score gained", h)
        self.assertIn("title='re-imported at the same score: a repack or proper'", h)
        self.assertIn("<b class=ok>→ 20</b> upgrades imported (5%)", h)
        self.assertIn(">Cutoff unmet<", h)
        self.assertNotIn("<td>cutoff</td>", h)          # the key only in the Config file fold
        # the suggestion in words, with no link to a setting the page doesn't have (shares are in the config file)
        self.assertIn("give this kind fewer searches a day", h)
        self.assertNotIn("slow it down", h)
        # 1.0.5: the only link is to the fix kinds' fields, which Schedule has (not to the upgrade kinds' shares)
        self.assertIn("kinds on <a href='/settings?tab=schedule&amp;open=sweep#job-sweep'>", h)
        self.assertIn("<code>sweep.lanes</code>", h)

    def test_labels_and_intro(self):
        self.assertEqual(S.VARIANT_WORDS["Efficient"], "Efficient")
        self.assertIn("replaced or added", S.PAGE_INTRO["Upgrades"][0])


def mm():
    return {"at": "2026-12-04T04:00:00", "instances": {
        "radarr": {"app": "radarr", "counts": {"scores_as_x264": 2}, "reencode_suspects": 0, "reencode": [],
                   "rows": [{"cause": "scores_as_x264", "title": "Glass Harbor", "item": 25, "group": "AAA",
                             "tier": "x265 Tier 5", "name": "Glass.Harbor.mkv", "x264_formats": ["x264 Tier 1"],
                             "score": 1800},
                            {"cause": "scores_as_x264", "title": "Paper Moons", "item": 26, "group": "AAA",
                             "tier": "x265 Tier 5", "name": "Paper.Moons.mkv", "x264_formats": [], "score": 0},
                            {"cause": "name_lacks_group", "title": "Iron Lantern", "item": 27, "group": "",
                             "tier": "x265 Tier 2", "name": "Iron.Lantern.mkv"}]},
        "sonarr": {"app": "sonarr", "counts": {}, "rows": [], "reencode_suspects": 0, "reencode": []}}}


class Mismatches(unittest.TestCase):
    def cmds(self, n, cause, rows):
        return [("repair:", "arrtool repair-names --only " + n)]

    def test_scores_as_now_and_should(self):
        h = S.render_mismatches(mm(), self.cmds, libs=LIBS)
        self.assertIn("scores as now → should", h)
        self.assertIn("x264 Tier 1 (+1,800)</span> → <b class=nw>x265 Tier 5</b>", h)
        self.assertIn("no rank format matched (score 0)</span> → <b class=nw>x265 Tier 5</b>", h)

    def test_a_cause_the_counts_leave_out_still_shows(self):
        h = S.render_mismatches(mm(), self.cmds, libs=LIBS)
        self.assertIn("Iron Lantern", h)

    def test_naming_link_and_one_folded_command_line(self):
        h = S.render_mismatches(mm(), self.cmds, libs=LIBS)
        self.assertIn("<a href='/naming'>Naming fix</a>", h)
        self.assertEqual(h.count("<summary>Command line</summary>"), 1)
        self.assertEqual(h.count("repair-names --only radarr"), 1)
        self.assertNotIn("The naming fix, step by step", h)

    def test_empty_library_is_one_green_line(self):
        h = S.render_mismatches(mm(), self.cmds, libs=LIBS)
        self.assertIn("<p class=ok>No mis-scored files in sonarr ✓</p>", h)
        self.assertNotIn("<h2>sonarr", h)
        self.assertNotIn("re-encode suspect", h)                  # only when there are some

    def test_largest_cause_opens_and_sort_opens_one_library(self):
        h = S.render_mismatches(mm(), self.cmds, libs=LIBS)
        self.assertIn("<details class=mmcause open><summary><b>2</b> ·", h)
        two = mm()
        two["instances"]["sonarr"] = dict(two["instances"]["radarr"])
        h = S.render_mismatches(two, self.cmds, q={"sort": "file", "open": "sonarr"}, libs=LIBS)
        self.assertEqual(h.count("<details open><summary><h2>"), 1)

    def test_cap_note(self):
        big = mm()
        big["instances"]["radarr"]["counts"] = {"scores_as_x264": 900}
        h = S.render_mismatches(big, self.cmds, libs=LIBS)
        self.assertIn("The first 2 of 900", h)

    def test_tick_box_in_its_own_column(self):
        S.PAGE_AUTH_FN = lambda: "password"
        try:
            h = S.render_mismatches(mm(), self.cmds, libs=LIBS)
        finally:
            S.PAGE_AUTH_FN = lambda: None
        self.assertIn("class=sel><div class=v><input type=checkbox", h)

    def test_rename_confirm_footers_match(self):
        self.assertIn("<b>Undo:</b> none by button", S.confirm_flat(S.bulk_rename_confirm_text([(("radarr", 25, None), "Glass Harbor",
                                                                             [{"old": "a", "new": "b"}])], [])))
        self.assertIn("<details class=rnfold open>", S.confirm_flat(S.bulk_rename_confirm_text(
            [(("radarr", 25, None), "Glass Harbor", [{"old": "a", "new": "b"}]),
             (("radarr", 26, None), "Paper Moons", [{"old": "c", "new": "d"}])], [])))


def naming(**kw):
    st = {"plan": {"made": "2026-12-04T10:00:00", "naming": {}}, "order": [{"title": "Glass Harbor",
                                                                            "instance": "radarr"}],
          "pilots": {}, "checked": {}, "pilot_ok": [], "pending_format": {"radarr": {
              "standardMovieFormat": ["{Movie Title} ({Release Year})",
                                      "{Movie Title} ({Release Year}) [{MediaInfo VideoCodec}]-{Release Group}"]}},
          "run": {}, "auth_on": True}
    st.update(kw)
    return st


class NamingFix(unittest.TestCase):
    def test_stepper_marks_done_and_now(self):
        h = S.render_naming(naming())
        self.assertIn("<section class='step st-done'>", h)
        self.assertIn("<section class='step st-now'><h2><span class=stn aria-hidden=true>2</span>Set the naming format", h)
        self.assertIn("st-later", h)
        self.assertNotIn("1. Preview the renames (only reads)", h)            # the intro no longer lists the steps

    def test_format_set_is_shown_as_done(self):
        h = S.render_naming(naming(run={"kind": "rename-format", "rc": 0, "at": "2026-12-04T11:00:00"}))
        self.assertNotIn("Set the format…", h)
        self.assertIn("preview again to re-check", h)

    def test_running_preview_says_so_in_step_one(self):
        h = S.render_naming(naming(run={"queued": True, "queued_kind": "rename-plan"}))
        self.assertIn("Preview running…", h)
        self.assertEqual(S.PAGE_WRITE_WHAT["rename-plan"], "Preview the renames")

    def test_sweep_running_is_said_before_the_press(self):
        h = S.render_naming(naming(sweep_busy=True))
        self.assertIn("The upgrade search is running: steps 2–4 wait", h)
        self.assertIn("disabled>Set the format…", h)

    def test_diff_is_a_table_with_the_added_part_marked(self):
        h = S.render_naming(naming())
        self.assertIn("<th scope=row>Movie file name</th>", h)
        self.assertIn("<ins> [{MediaInfo VideoCodec}]-{Release Group}</ins>", h)

    def test_pilot_suggestion_and_undo_link(self):
        st = naming()
        self.assertNotIn("(suggested) Glass Harbor", S.render_naming(st))        # step 2 first, when a format is pending
        st["run"] = {"kind": "rename-format", "rc": 0, "at": "2099-01-01T00:00:00"}
        self.assertIn("(suggested) Glass Harbor", S.render_naming(st))
        # the undo is the old format (journaled first), not a backup that isn't taken
        self.assertNotIn("<a href='/backups'>", S.naming_confirm_text("rename-format", naming(), {}))
        self.assertIn("Set it back to:", S.naming_confirm_text("rename-format", naming(), {}))


def hog(i, lib="radarr"):
    return {"lib": lib, "app": "radarr", "item": i, "title": f"Quiet Orchard {i}", "year": 2020, "size": 9e9,
            "hours": 2.0, "codec": "x264", "quality": "Bluray-1080p", "path": f"/media/movies/Quiet Orchard {i}.mkv"}


class Storage(unittest.TestCase):
    def test_shared_reason_said_once_and_no_empty_actions_column(self):
        d = {"files": {"at": "2026-12-01T00:00:00", "files": [hog(i) for i in range(1, 6)]}, "libs": LIBS, "ov": {}}
        h = S._storage_hogs(d, {})
        self.assertEqual(h.count("Stage: Efficient button.</b>"), 1)                   # said once, open
        self.assertIn("<b>No row here has a Stage: Efficient button.</b>", h)       # review 5: none here has one
        self.assertIn("<a href='/settings?tab=libraries#lib-radarr'>Tick Efficient on Settings →</a>", h)
        self.assertIn("A better-ranked file stays, however big", h)
        self.assertNotIn("<th class=act>", h)

    def test_buttons_keep_the_actions_column(self):
        d = {"files": {"at": "x", "files": [hog(1)]}, "libs": LIBS, "ov": {"radarr": ["Efficient"]}}
        self.assertIn("<th class=act>", S._storage_hogs(d, {}))

    def test_help_folds_and_default_page(self):
        d = {"files": {"at": "x", "files": [hog(i) for i in range(1, 40)]}, "libs": LIBS, "ov": {}}
        h = S._storage_hogs(d, {})
        self.assertIn("<details class=hfold><summary>About this list</summary>", h)
        self.assertEqual(S.STORAGE_PAGE, 25)
        self.assertIn("All libraries", h)

    def test_hogs_become_cards_on_phones(self):
        out = S.cardify("<table class=hogs><tr><th>title</th><th>size</th></tr><tr><td>a</td><td>b</td></tr></table>")
        self.assertIn("<table class='cards hogs'>", out)
        self.assertIn("data-label='Size'", out)

    def test_quarantine_without_roots_says_so_first(self):
        h = S._storage_quarantine({"quarantine": {"conf": {"expire_days": 30}}}, {})
        # optional: the calm dashed card with one link, never an amber needs-you box
        self.assertTrue(h.startswith("<section class=empty>"))
        self.assertNotIn("class=warn", h)
        self.assertIn("Quarantine keeps files this tool removes for 30 days so a mistake can be undone.", h)
        self.assertEqual(h.count("<a class=btn href='/settings?tab=general#folders'>"
                                     "Set up quarantine →</a>"), 1)
        self.assertNotIn("expired", h)


def trend_libs(days_left=400):
    v = {"files": 10, "x265_now": 60.0, "x265": [50, 60], "codec": {"x265": 6, "x264": 4}, "misscored_now": 2,
         "misscored": [3, 2], "cutoff_now": 0, "cutoff_unmet": [4, 0], "burn": {"from": 4, "to": 0, "days": 13},
         "free_now": 7.9e12, "free": [8e12, 7.9e12], "days_left": days_left}
    return {"radarr": dict(v), "sonarr": dict(v)}


class TrendsWeekly(unittest.TestCase):
    def test_one_share_once_and_far_forecast_shown(self):
        h = S.render_trends(trend_libs(), [["radarr", "sonarr"]])
        self.assertIn("Free space <span class=mut>(one share for every library)</span>", h)
        self.assertNotIn("<th>free space</th>", h)
        self.assertIn("<div class=mut>", h[h.index("one share for every library"):h.index("<table")])
        self.assertIn("left at this rate", h)
        # 1.0.8 B12: the very same free space in every library is said once too, even with no share named
        self.assertIn("the same for every library", S.render_trends(trend_libs(), []))
        two = dict(trend_libs(), sonarr=dict(trend_libs()["sonarr"], free_now=5e12, free=[6e12, 5e12]))
        self.assertIn("<th>free space</th>", S.render_trends(two, []))

    def test_zero_below_cutoff_is_good_news(self):
        self.assertEqual(S.burn_text({"from": 4, "to": 0, "days": 13}), "<div class=ok>nothing below your quality ✓</div>")

    def test_upgrade_search_links_and_hit_rate(self):
        sw = {"days": 30, "libraries": {"radarr": {"searches": 40, "grabbed": 10, "remaining": 5}}}
        self.assertNotIn("href='/upgrades?lib=radarr'", S.render_trends(trend_libs(), [], sw))   # one copy: /search
        h = S.render_search(None, activity=sw)
        self.assertIn("href='/upgrades?lib=radarr#u-radarr'", h)      # that library's fold, open
        self.assertIn(">25%<", h)
        self.assertIn("<a href='/upgrades#per-library'>Upgrades</a> counts the imports within", h)  # library-2 wording

    def test_week_names(self):
        self.assertEqual(S.week_label("2026-W50"), "Dec 7–13")
        self.assertEqual(S.week_label("2026-W49"), "Nov 30 – Dec 6")
        self.assertEqual(S.week_label("<x>"), "<x>")

    def test_needs_you_rows_link_to_their_area(self):
        area = next(iter(S.FIX_AREAS))
        h = S.render_weekly({"week": "2026-W50", "headline": "", "libraries": {}, "needs_you": ["Thing: 2"],
                             "needs_areas": [area], "robots": []})
        self.assertIn(f"#{area}'>Thing: 2</a>", h)

    def test_the_weekly_foot_is_no_wall_of_text(self):
        """the layout check allows 220 characters in one block; with both forecasts still to come it was 286"""
        h = S.render_weekly({"week": "2026-W50", "headline": "", "needs_you": [], "needs_areas": [], "robots": [],
                             "libraries": {"radarr": {"free": 5e12}}})
        foot = h[h.index("<section class=mut>"):]
        blocks = re.findall(r"<p>(.*?)</p>", foot)
        self.assertEqual(len(blocks), 2)
        self.assertLessEqual(max(map(len, blocks)), 220)


def explain_res(tier="", mismatch=None):
    return {"instances": [{"instance": "radarr", "app": "radarr", "parsed_group": "PixelForge",
                           "live": {"formats": ["x264 Tier 1"], "score": 70},
                           "expected": {"formats": [], "score": 70, "tier": tier, "scores": {"x264 Tier 1": 70}},
                           "mismatch": mismatch or []}]}


class Explain(unittest.TestCase):
    def test_verdict_and_pills(self):
        h = S.render_explain(explain_res(), "Glass.Harbor.2019.x264-PixelForge", "radarr", ["radarr"])
        self.assertIn("<p class=verdict>Scores <b class=vscore>+70</b> · no rank matched", h)
        self.assertIn("<span class='pill lab'>x264 Tier 1</span>", h)

    def test_a_format_named_with_its_groups_keeps_the_list_out_of_the_pill(self):
        # r7-checks-fix: "x265 Tier 5 (TAoE, NAN0, SQS, Vialle)" was a 2-line pill at 390px; the list is plain text
        long_ = "x265 Tier 5 (TAoE, NAN0, SQS, Vialle)"
        r = explain_res()
        r["instances"][0]["live"]["formats"] = [long_]
        r["instances"][0]["expected"]["scores"] = {long_: 70}
        h = S.render_explain(r, "Arrival.2016.1080p.BluRay.x265-TAoE", "radarr", ["radarr"])
        self.assertEqual(h.count("<span class='pill lab'>x265 Tier 5</span> <span class=mut>(TAoE, NAN0, SQS, "
                                 "Vialle)</span>"), 2)
        self.assertNotRegex(h, r"class='pill lab'>[^<]*\(")
        self.assertEqual(S.format_pill("x264 Tier 1"), "<span class='pill lab'>x264 Tier 1</span>")
        self.assertEqual(S.format_pill("<b> (x)"), "<span class='pill lab'>&lt;b&gt;</span> <span class=mut>(x)</span>")

    def test_new_group_links_to_what_if(self):
        h = S.render_explain(explain_res(), "Glass.Harbor.2019.x264-PixelForge", "radarr", ["radarr"])
        self.assertIn("href='/what-if?group=PixelForge'", h)
        self.assertNotIn("/what-if?group", S.render_explain(explain_res("x265 Tier 2"), "t", "radarr", ["radarr"]))

    def test_mismatch_links_changes(self):
        h = S.render_explain(explain_res(mismatch=["x264 Tier 1"]), "t", "radarr", ["radarr"])
        self.assertIn("href='/changes'>Changes to apply →</a>", h)

    def test_answer_before_the_folded_batch_form(self):
        h = S.render_explain(explain_res(), "t", "radarr", ["radarr"])
        self.assertLess(h.index("class=verdict"), h.index("<summary>Several at once</summary>"))
        self.assertIn("aria-label='How to explain'", h)
        self.assertIn("aria-label='How to explain'", S.render_sandbox(None, "", "", None, []))

    def test_fixtures_only_with_dev(self):
        b = {"results": [], "fixtures": {"a": 1}}
        self.assertNotIn("For contributors", S.render_explain(None, "", None, [], batch=b))
        self.assertIn("For contributors", S.render_explain(None, "", None, [], batch=b, dev=True))


def movie(**kw):
    r = {"instance": "radarr", "id": 25, "app": "radarr", "title": "Glass Harbor", "year": 2019, "tmdbId": 98,
         "history": [{"date": "2026-12-04T09:00:00Z", "event": "downloadFolderImported", "release": "Glass.Harbor.x264-BBB",
                      "score": 1800}]}
    r.update(kw)
    return r


def series():
    eps = [{"id": 100 + i, "season": s, "episode": i, "title": f"Part {i}", "has_file": True, "monitored": True,
            "air": "2020-01-01", "cutoff_unmet": s == 1} for s in (1, 2) for i in (1, 2)]
    return {"instance": "sonarr", "id": 9, "app": "sonarr", "title": "Lantern Bay", "episodes": eps,
            "seasons": [{"season": 1, "monitored": True, "episodes": 2, "files": 2},
                        {"season": 2, "monitored": True, "episodes": 2, "files": 2}]}


class TitlePage(unittest.TestCase):
    def test_mis_scored_title_says_so(self):
        ctx = {"mismatch": [{"cause": "scores_as_x264", "item": 25, "tier": "x265 Tier 5",
                             "x264_formats": ["x264 Tier 1"], "score": 1800}]}
        h = S.render_title(movie(), ctx, libs=LIBS)
        self.assertIn("<b>Scores wrong:</b>", h)
        self.assertIn("x264 Tier 1 (+1,800)</span> → <b class=nw>x265 Tier 5</b>", h)
        self.assertIn("<a href='/naming'>Naming fix →</a>", h)
        self.assertNotIn("Scores wrong", S.render_title(movie(), {}, libs=LIBS))

    def test_history_in_words_and_ids_named(self):
        h = S.render_title(movie(), {}, libs=LIBS)
        self.assertIn(">Imported<", h)
        self.assertNotIn(">downloadFolderImported<", h)
        self.assertIn("<tr class='ev-ok'>", h)
        self.assertIn("TMDB 98", h)
        self.assertNotIn("tmdbId", h)
        self.assertIn("aria-label='Explain Glass.Harbor.x264-BBB'", h)

    def test_episode_rows_show_only_what_differs(self):
        h = S.render_seasons(series(), "/title?lib=sonarr&id=9", LIBS)
        self.assertNotIn(">has file<", h)
        # below cutoff in a Managed library: the upgrade search works on it, so the row is calm gray, not amber
        self.assertNotIn("class=eps-cut", h)
        self.assertIn("<span class=mut>not at target yet</span>", h)
        self.assertIn("class=eps-cut", S.render_seasons(series(), "/title?lib=sonarr&id=9"))   # nothing searches it
        self.assertNotIn("<details class=ssn id='season-2' open>", h)          # only one season with work opens
        self.assertIn("<details class=ssn id='season-1' open>", h)
        s2 = series()
        for e in s2["episodes"]:
            e["cutoff_unmet"] = True
        h2 = S.render_seasons(s2, "/x", LIBS)
        self.assertIn("<details class=ssn id='season-2' open>", h2)             # the newest one
        self.assertNotIn("<details class=ssn id='season-1' open>", h2)


class Find(unittest.TestCase):
    HITS = [{"lib": "radarr", "item": 5, "title": "Lantern Bay", "year": 2020, "files": 3, "size": 9e9, "codec": "x265"},
            {"lib": "sonarr", "item": 6, "title": "Lantern Bay", "year": 2020, "files": 3, "size": 9e9, "codec": "x265"}]

    def test_box_keeps_the_search(self):
        h = S.render_find("lantern", [], [], LIBS, (self.HITS, 2))
        self.assertIn("name=q maxlength=300 value='lantern'", h)
        self.assertNotIn("value=", S.render_find("", [], [], LIBS).split("class=find")[1].split("</form>")[0])

    def test_why_not_per_title_and_side_by_side(self):
        h = S.render_find("lantern", [], [], LIBS, (self.HITS, 2))
        self.assertIn("/title?lib=radarr&amp;id=5&amp;why=1#whynot'>Why no upgrade?</a>", h)
        self.assertNotIn("/why-not?title=lantern", h)
        self.assertIn("side by side →", h)
        self.assertIn("files (audit)", h)
        self.assertIn("/why-not?title=zzz", S.render_find("zzz", [], [], LIBS, ([], 0), audit_at="2026-12-01"))

    def test_zero_match_pages_are_one_line(self):
        h = S.render_find("lantern", [], [("Queue", "/queue", 0), ("Mismatches", "/mismatches", 0)], LIBS, ([], 0),
                          audit_at="2026-12-01")
        self.assertIn("It&#x27;s not in the queue, not mis-scored and nothing on To fix.", h)

    def test_says_when_the_hit_is_in_the_details(self):
        item = {"ignored": False, "what": "Dark Water", "detail": "Dark.Water.x265-SEV.mkv", "library": "sonarr",
                "area": next(iter(S.FIX_AREAS))}
        self.assertIn("matched “SEV” in its details", S.render_find("sev", [item], [], LIBS, ([], 0)))  # quoted (1.37)


class CopiesSeries(unittest.TestCase):
    def test_a_series_pair_links_sonarr_and_promises_no_delete(self):
        def f(lib, size, ep):
            return {"lib": lib, "app": "sonarr", "tvdb": 7, "title": "Long Show", "year": 2010, "size": size,
                    "item": 3, "file": ep, "season": 1, "path": f"/tv/Long Show/S01E{ep:02d}.mkv", "slug": "long-show"}
        files = [f("sonarr", 2e9, e) for e in range(1, 4)] + [f("sonarr-b", 1e9, e) for e in range(1, 4)]
        libs = {"sonarr": {"app": "sonarr"}, "sonarr-b": {"app": "sonarr"}}
        arrs = {"sonarr-b": {"ui": "http://sonarr-b:8989", "app": "sonarr"}}
        h = S._storage_copies({"files": {"files": files, "at": "x"}, "libs": libs, "arrs": arrs}, {})
        self.assertIn("href='http://sonarr-b:8989/series/long-show'", h)
        self.assertIn("Open in Sonarr ↗", h)
        self.assertIn(">Open the title</a>", h)
        self.assertNotIn(">Delete the", h)
        self.assertNotIn("· Delete the", h)
        self.assertIn("back if the sonarr-b copy goes (a whole series is deleted in Sonarr)", h)
        self.assertIn(">What can go</a></th>", h)                                 # a sortable heading
        self.assertIn("A series' copy goes in Sonarr", h)


if __name__ == "__main__":
    unittest.main()
