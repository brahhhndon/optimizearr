"""Round 26, Batch H: Ranks and media (Ranks, Profiles, Dictionarry, Templates, Media servers, Leaving Soon).

H1 Ranks says bold once; H2 the Dictionarry tab has an About chip and a toolbar (every Ranks / Profiles / Media hub tab
has an intro); H3 Profiles' staging forms are a grid; H4 the compare table on a phone; H5 the matching settings fold;
H7 the Profiles headers; H8 upgrades already on; H9 the "N more" chip; H10 Ranks phone cards; H11 Leaving Soon's
reasons and rules in one set of words; H12 its Last run ending; H13 the Turn delete on confirm; H14 the Templates views;
H15 the Lidarr intro; H6 the Plex date fix card.
Offline: made-up names only."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool  # noqa: E402
import service as S  # noqa: E402
from _csscheck import css_has_rule  # noqa: E402

PHONE = "(max-width:760px)"


def ladder(n_groups=3):
    return {"library": "radarr", "libraries": ["radarr"], "variants": ["Lossless", "Keep"], "own": ["Lossless", "Keep"],
            "profiles": ["HD"], "notes": {}, "sole": {},
            "rows": [{"tier": "x265 Prof", "cf": "x265 Prof", "kind": "x265",
                      "groups": [f"Grp{i}" for i in range(n_groups)],
                      "scores": {"Standard": 5200, "Lossless": 5200, "Keep": 4000}}]}


class RanksLadder(unittest.TestCase):
    def test_h1_bold_said_once_above(self):
        h = S.render_tiers(ladder())
        self.assertEqual(h.count("Bold marks a score that differs from Standard."), 1)
        self.assertNotIn("Bold: the variant", h)
        self.assertNotIn("Amber marks", h)
        self.assertIn("class='num sc diff'", h)

    def test_h9_more_chip_flows_in_the_row(self):
        h = S.render_tiers(ladder(S.LADDER_CHIPS + 5))
        self.assertIn("<details class=more><summary><span class=mc>5 more</span><span class=mo>fewer</span>"
                      "</summary></details>", h)
        # the extra chips are the fold's siblings in the same .chips row, not inside it
        after = h.split("</summary></details>", 1)[1].split("</div>", 1)[0]
        self.assertIn(f">Grp{S.LADDER_CHIPS + 4}</a>", after)
        self.assertTrue(css_has_rule(".chips>details.more:not([open])~*", "display"))
        self.assertTrue(css_has_rule(".chips>details.more[open]", "order"))
        self.assertTrue(css_has_rule(".chips>details.more>summary", "min-height", media=PHONE))

    def test_h10_phone_scores_one_line(self):
        h = S.render_tiers(ladder())
        self.assertIn("<section class='ladder fold'>", h)              # 1.1.2: the matrix folds
        self.assertIn("data-k='Standard' title='Standard: HD'", h)
        self.assertIn("data-k='Keep'", h)
        self.assertEqual(h.count(" class=lfull><div class=v>"), 2)
        self.assertTrue(css_has_rule("section.ladder table.cards td.sc~td.sc::before", "content", media=PHONE))
        self.assertTrue(css_has_rule("section.ladder table.cards td::before", "display", media=PHONE))


class HubIntros(unittest.TestCase):
    def test_h2_dictionarry_has_about_and_toolbar(self):
        self.assertIn("Dictionarry lists", S.PAGE_INTRO)
        self.assertIn(("/changes", "Changes", "changes"), S.PAGE_TOOLS["Dictionarry lists"])
        h = S.render_dict(None)
        self.assertIn("<details class=intro>", h)
        self.assertIn("Where Dictionarry&#x27;s release-group lists differ", h)

    def test_h2_every_ranks_profiles_media_tab_has_an_intro(self):
        for hub, _name, tabs in S.HUB_TABS:
            if hub not in ("/tiers", "/profiles", "/media"):
                continue
            for path, label in tabs:
                titles = [t for t, p in S.HUB_TITLE_PATH.items() if p == path]
                if path == "/media?server=emby":           # served by the Jellyfin / Emby page
                    titles = ["Jellyfin / Emby"]
                self.assertTrue(any(t in S.PAGE_INTRO for t in titles), (path, label, titles))


def prof_lib(**kw):
    lb = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False, "lang_any": False,
          "score_profiles": ["HD"],
          "live": {"quality": [{"name": "HD", "cutoff": "Bluray-1080p", "upgrades": True, "language": "Original",
                                "allowed": [["Bluray-1080p"]], "min_score": 0, "until_score": 5600,
                                "min_upgrade": 100}],
                   "delay": [{"tags": [], "torrent_delay": 60, "usenet_delay": 0, "order": 1,
                              "preferred_protocol": "usenet", "bypass_if_highest_quality": True}],
                   "sizes": [{"quality": "Bluray-1080p", "min": 5, "preferred": 95, "max": 100}]},
          "want": {"delay_profiles": [{"tags": [], "torrent_delay": 120, "usenet_delay": 0,
                                       "preferred_protocol": "usenet", "bypass_if_highest_quality": True}]}}
    lb.update(kw)
    return lb


class Profiles(unittest.TestCase):
    def test_h3_forms_are_a_grid(self):
        h = S.profile_forms(prof_lib(lang_any=True))
        # the Quality size form also carries an id (1.1.0: the suggested preferred size links to it)
        self.assertEqual(len(re.findall(r"<form (?:id='qs-[^']*' )?class='frow pstage' ", h)), 3)
        self.assertNotIn("class=frow method", h)
        self.assertIn("<label class='fl row'>Quality<select name=quality", h)
        self.assertIn("<label class='fl row'>Language<span class='mut lnls'>", h)      # r6 checks: one profile a line
        self.assertTrue(css_has_rule("form.frow.pstage>.ctl", "grid-template-columns"))
        self.assertTrue(css_has_rule("form.frow.pstage .ctl>label.fl .ex", "display"))
        self.assertTrue(css_has_rule("form.frow.pstage>.ctl", "grid-template-columns", media=PHONE))
        # never the poster's .pst class (a 46 px box)
        self.assertNotIn("frow pst'", h)

    def test_h4_phone_labels_and_amber_inset(self):
        self.assertTrue(css_has_rule("table.cmp td.chg", "padding-left", media=PHONE))
        self.assertTrue(css_has_rule("table.cmp tr:not(.ent) td:nth-child(2)::before", "content", media=PHONE))
        self.assertTrue(css_has_rule("table.cmp tr:not(.ent) td:nth-child(3)::before", "content", media=PHONE))
        self.assertIn("content:'After Apply '", S.CSS)

    def test_h5_fold_shows_only_the_matching_rows(self):
        h = S.profile_compare(prof_lib())
        short, fold = h.split("<details class='hmore cmpm'>", 1)
        self.assertIn("Torrent delay", short)
        self.assertNotIn("Torrent delay", fold)
        self.assertIn("Usenet delay", fold)
        self.assertNotIn("Usenet delay", short)
        self.assertIn("All 4 settings it sets (3 already match)</summary>", fold)
        self.assertIn("Delay profile <b>default (no tags)</b>", fold)          # its heading comes with it
        self.assertNotIn("Every setting it sets", h)
        self.assertTrue(css_has_rule("table.cmp", "table-layout"))

    def test_h5_all_match_says_so(self):
        lb = prof_lib(want={"delay_profiles": [{"tags": [], "torrent_delay": 60}]})
        h = S.profile_compare(lb)
        self.assertIn("The one setting it sets (it already matches)", h)
        self.assertNotIn("<table class=cmp>", h.split("<details", 1)[0])

    def test_h7_headers_keep_their_words_together(self):
        # 1.0.7: from 1400 px, so a 1280 px window with the side menu open keeps the auto layout (no 6 px column)
        self.assertTrue(css_has_rule("table.pft tr:first-child>th.num", "white-space", media="(min-width:1400px)"))
        self.assertTrue(css_has_rule("table.pft th.pfa", "width", media="(min-width:1400px)"))

    def test_h8_upgrades_already_on(self):
        lb = prof_lib(lang_any=True)
        cell = S.tool_sets_cell(lb, lb["live"]["quality"][0])
        self.assertIn("scores and language <span class=nw>on Apply</span> (upgrades already on)", cell)
        lb["live"]["quality"][0]["upgrades"] = False
        self.assertIn("scores, upgrades and language <span class=nw>on Apply</span></span>", S.tool_sets_cell(lb, lb["live"]["quality"][0]))

    def test_h15_lidarr_intro_matches_its_toolbar(self):
        what, todo = S.PAGE_INTRO["Lidarr"]
        self.assertIn("once it is on (Settings → Schedule). While it is on, a Check again button shows", todo)
        self.assertNotIn("Check again reads them now (", todo)


class Templates(unittest.TestCase):
    def test_h14_views_spaced_and_one_height(self):
        # 1.0.6 §9.2: the segmented bar (div.qf, one height from its own rules), spaced 12 px above the view
        self.assertIn("<div class='qf ttabs' aria-label='Template kinds'>", S.templates_tabs(""))
        self.assertTrue(css_has_rule("div.qf.ttabs", "margin"))


class PlexCard(unittest.TestCase):
    def jobs(self, snap, fix):
        return {"plex-snapshot": {"enabled": snap, "last": "2026-12-14T10:00:00"}, "plex-addedat": {"enabled": fix},
                "plex-check": {"enabled": True, "cadence": "daily"}}

    def test_h6_turn_on_step_once_in_the_card(self):
        h = S.render_plex({"configured": True, "jobs": self.jobs(False, False)})
        lead = h.split("<section", 1)[0]
        self.assertIn("How to turn it on is under Plex date fix, below", lead)
        self.assertNotIn("turn on its dates snapshot", lead)
        card = h.split("<h2>Plex date fix</h2>", 1)[1].split("</section>", 1)[0]
        self.assertIn("Turn on <a href='" + S.schedule_href("plex-snapshot") + "'>the dates snapshot</a> first, then "
                      "<a href='" + S.schedule_href("plex-addedat") + "'>the date fix</a>", card)
        self.assertEqual(h.count("Settings → Schedule)"), 0)                 # the Jobs fold doesn't say it again
        self.assertIn("but saved nothing yet. Its nightly runs are off.", card)
        self.assertNotIn("No saved snapshot is listed yet", h)

    def test_h6_check_reads_only_said_once(self):
        h = S.render_plex({"configured": True, "jobs": self.jobs(True, False)})
        self.assertNotIn("only reads</div>", h)
        self.assertIn("&nbsp;·&nbsp;daily</div>", h)

    def test_h6_lead_keeps_the_link_without_the_card(self):
        # a snapshot on file: no card, so the lead says how
        d = {"configured": True, "jobs": self.jobs(True, False), "snapshot": {"at": "2026-12-14T10:00:00", "items": 3,
                                                                             "sections": []}}
        lead = S.render_plex(d).split("<section", 1)[0]
        self.assertIn(S.schedule_href("plex-addedat"), lead)


LS_RULES = {"radarr": {"exclude_played_within_days": 90, "min_age_days": 365, "tag_schedules": {"kids-temp": 30}}}


class LeavingSoon(unittest.TestCase):
    def test_h11_reasons_in_the_rules_words(self):
        r = LS_RULES["radarr"]
        self.assertEqual(S.ls_skip_words("played 12 d ago", r), "played in the last 3 months")
        self.assertEqual(S.ls_skip_words("played within 90 days", r), "played in the last 3 months")
        self.assertEqual(S.ls_skip_words("added 40 d ago (min_age_days 365)", r), "added in the last 1 year")
        self.assertEqual(S.ls_skip_words("added under 365 days ago", r), "added in the last 1 year")
        self.assertEqual(S.ls_skip_words("in Keep", r), "Keep this copy or a Keep profile")
        self.assertEqual(S.ls_skip_words("no rule matches", r), "no rule matches")
        self.assertEqual(S.ls_skip_words("played 12 d ago", {}), "played 12 d ago")     # no rule: as it is

    def test_h11_tag_schedule_sentence(self):
        line = S.ls_rule_line("tag_schedules", {"kids-temp": 30})
        self.assertEqual(line, "Tagged <b>kids-temp</b>, added over <b>30 days</b> ago → goes in")
        self.assertIn("Added in the last <b>1 year</b>", S.ls_rule_line("min_age_days", 365))

    def test_h11_episodes_plural(self):
        src = _testenv.arrtool_source()
        self.assertNotIn("episode(s) kept", src)

    def test_h12_title_year_and_hint(self):
        self.assertEqual(S.ls_title_year({"title": "Example", "year": 2000}), "Example (2000)")
        self.assertEqual(S.ls_title_year({"title": "Example (2000)", "year": 2000}), "Example (2000)")
        self.assertEqual(S.ls_title_year({"title": "Example"}), "Example")
        self.assertNotIn(" <span class=mut>Tick", S.bulk_form("b", {"radarr": ["Keep"]}, {"radarr"}, "/x"))
        # the cap is the bar's caps line's alone (Per press, at most: 50 to stage), never said twice
        self.assertEqual(S.bulk_hint_words(), "Tick titles to stage them together. Nothing changes in Radarr and Sonarr until "
                                              "you plan and Apply on Changes.")
        self.assertNotIn(str(S.BULK_MAX), S.bulk_hint_words())
        self.assertNotIn("Tick titles", S.bulk_form("b", {"radarr": ["Keep"]}, {"radarr"}, "/x", hint=False))

    def test_h13_turn_delete_on_confirm(self):
        cfg = {"leaving_soon": {"libraries": {"radarr": {}}}, "instances": {"radarr": {"app": "radarr"}}}
        t = S.ls_delete_confirm_text("on", cfg, {})
        self.assertIn("<b>Undo:</b> Turn deleting off on Leaving Soon at any time.</p>", t)
        self.assertNotIn("Files already deleted come back", t)
        self.assertIn("Delete ticked…", t)
        self.assertNotIn("ticked...", t)
        self.assertLess(t.index("Recycle Bin, as the Apps check last read it"), t.index("<summary>Details</summary>"))


class Round26Check(unittest.TestCase):
    """the round 26 check of the new screenshots (ranks-media): the items left after Batch H"""

    def test_h15_lidarr_link_on_one_line(self):
        h = S.render_lidarr_report(None, {"enabled": False})
        self.assertIn("<a class=nw href='" + S.schedule_href("lidarr-report") + "'>Settings → Schedule</a>", h)

    def test_a7_grayed_turn_on_is_gray_everywhere(self):
        h = S.turn_on_off_html(2)
        self.assertNotIn("pri", h.split("</button>", 1)[0])
        self.assertTrue(css_has_rule("div.offbtn button[disabled]", "background"))

    def plex_nosec(self, **kw):
        d = {"configured": True, "sections_set": False,
             "jobs": {"plex-snapshot": {"enabled": False}, "plex-addedat": {"enabled": False}},
             "plex_check": {"at": "2026-12-14T10:00:00", "counts": {}, "instances": {
                 "radarr": {"files": 3, "in_plex_roots": False}, "sonarr": {"files": 2, "in_plex_roots": False}}}}
        d.update(kw)
        return S.render_plex(d)

    def test_h6_big_no_library_picked_said_once_in_the_card(self):
        h = self.plex_nosec()
        lead = h.split("class=pans>", 1)[1].split("</p>", 1)[0]
        self.assertNotIn("picked", lead)
        self.assertNotIn("Tick them", lead)
        self.assertNotIn("settings?tab=schedule", lead)                  # the card owns the Schedule step
        self.assertIn("How to turn it on is under Plex date fix, below", lead)
        card = h.split("<section class=msempty>", 1)[1].split("</section>", 1)[0]
        self.assertIn("Pick them on <a class=nw href='" + S._e(S.PLEX_SECTIONS_HREF)
                      + "'>Settings → Integrations → Plex</a>", card)
        self.assertNotIn("the card", card)                               # "the card" read as this card
        self.assertNotIn("see above", card)
        self.assertLess(card.index("is picked yet"), card.index("open=plex-snapshot"))
        self.assertEqual(h.count("is picked yet"), 1)

    def test_h6_big_check_note_link_in_link_style(self):
        h = self.plex_nosec()
        # the warning words amber, the link outside them: p.warn would turn the link amber and underlined
        self.assertIn("so they were not checked (–):</span> set Folders on <a href=", h)
        self.assertNotIn("<p class=warn>No Plex library covers", h)

    def test_pstage_phone_fields_full_width(self):
        self.assertTrue(css_has_rule("form.frow.pstage .ctl>label.fl>textarea", "width", media=PHONE))
        self.assertTrue(css_has_rule("form.frow.pstage .ctl>label.fl.row>input", "width", media=PHONE))

    def test_tiers_rank_column_fixed_width(self):
        self.assertTrue(css_has_rule("section.ladder table.cards td:nth-child(2)", "width", media="(min-width:761px)"))

    def test_tiers_phone_dot_ends_the_score_before(self):
        self.assertTrue(css_has_rule("section.ladder table.cards td.sc:has(+td.sc)::after", "content", media=PHONE))
        self.assertNotIn("content:'· ' attr(data-k)", S.CSS)

    def test_span_chip_phone_height(self):
        self.assertIn("a.chip,span.chip{min-height:40px", S.CSS)

    def test_a12_crumbs(self):
        d = ladder()
        d["others"] = ["Efficient"]
        out = S.ladder_other_variants(d, ["Efficient"], {})
        self.assertIn("<a class=nw href='/settings?tab=libraries'>Settings → Libraries</a>", out)
        h = S.job_name_html("plex-snapshot", "nightly")
        self.assertIn("&nbsp;·&nbsp;nightly</div>", h)
        self.assertNotIn(" · nightly", h)

    def test_suggested_cell_no_prefix_and_staged_pill(self):
        self.assertEqual(S.suggested_rank_words("t2", "TRaSH"), "x264 Tier 2 (TRaSH)")
        self.assertEqual(S.suggested_rank_words("t9", "TRaSH"), "")
        rows = [{"group": "PixelGrp", "tier": "t2", "source": "TRaSH", "grabs": 6, "staged": "t2"},
                {"group": "OtherGrp", "tier": "t3", "source": "TRaSH", "grabs": 2}]
        h = S.suggested_ranks_html(rows)
        self.assertNotIn("<td>suggested: ", h)
        self.assertIn("<td>x264 Tier 2 (TRaSH)</td>", h)
        self.assertIn("<span class='pill p-ok'>Staged: ", h)

    def test_ls_why_column_room(self):
        self.assertIn("col.ls-t{width:22%}", S.CSS)

    def test_ls_order_labels_short(self):
        self.assertTrue(all(len(w) <= len("Order: grace deadline") for _, w in S.LS_SORT_WORDS))

    def test_ls_per_season_said_once(self):
        x = {"rule": "per season: never_played_added_more_than_days, watched_more_than_days",
             "reason": "S1 not played, added 1460 d ago; S2 last played 790 d ago (per season; rule: over 730 d / never "
                       "played over 365 d); the newest 2 episodes kept (S3)"}
        h = S.ls_rule_cell(x)
        self.assertEqual(h.count("per season"), 1)
        self.assertIn("(rule: over 2 years", h)
        self.assertNotIn("episode(s) kept", open(os.path.join(os.path.dirname(HERE), "docs", "screenshots", "make.py"),
                                            encoding="utf-8").read())

    def test_profiles_fold_label_and_alignment(self):
        self.assertTrue(css_has_rule("details.cmpm table.cmp tr:not(.ent) td:nth-child(3)::before", "content",
                                     media=PHONE))
        self.assertTrue(css_has_rule("details.hmore.cmpm>summary", "padding-left"))
        self.assertTrue(css_has_rule("details.pfold>summary", "display"))

    def test_empty_card_commands_left_aligned(self):
        self.assertTrue(css_has_rule("section.empty pre", "text-align"))
        self.assertTrue(css_has_rule("section.empty code.cmd", "text-align"))

    def test_tiers_standard_not_bold(self):
        h = S.render_tiers(ladder())
        self.assertNotIn("<b>5,200</b>", h)
        self.assertIn("class='num sc diff'", h)                          # Keep differs: bold by td.sc.diff


if __name__ == "__main__":
    unittest.main()
