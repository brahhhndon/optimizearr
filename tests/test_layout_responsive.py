"""Layout on wide screens, tablets and phones, one primary per view, keyboard row menus, the
Changes steps and the fold fade. Made-up names only (CleanTree). Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_title_page as P3  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

CSS = S.CSS


def media(css, query):
    """the text of every @media block with exactly this query, joined"""
    out, i = [], 0
    head = f"@media ({query}){{"
    while True:
        i = css.find(head, i)
        if i < 0:
            return "".join(out)
        j, depth = i + len(head), 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        out.append(css[i + len(head):j - 1])
        i = j


class FoldFade(unittest.TestCase):
    def test_a_fold_fades_only_when_opened_never_on_page_load(self):
        # an animation on details[open] replayed for every fold open at load (sidebar groups too); a transition runs
        # only on a change of state, so a fold rendered open appears at once
        self.assertNotIn("details[open]>:not(summary){animation", CSS)
        self.assertNotIn("ia-rise", CSS)
        motion = media(CSS, "prefers-reduced-motion:no-preference")
        # 1.0.6: from 82% over .12 s (at 0 a fold looked see-through mid-fade)
        self.assertIn("details::details-content{opacity:.82}", motion)
        self.assertIn("details[open]::details-content{opacity:1;transition:opacity .12s", motion)
        # only inside the no-preference block: off under prefers-reduced-motion
        self.assertEqual(CSS.count("details::details-content{opacity:.82}"),
                         motion.count("details::details-content{opacity:.82}"))
        self.assertIn("@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;"
                      "transition:none!important}}", CSS)


class WideScreens(unittest.TestCase):
    def test_queue_actions_wrap_inside_the_card_and_line_up_right(self):
        wide = media(CSS, "min-width:80em")
        self.assertIn("table:has(>colgroup.qcols) td.act.fx{min-width:0}", wide)
        self.assertIn("table:has(>colgroup.qcols) td.act.fx .acts{flex-wrap:wrap;justify-content:flex-end}", wide)
        self.assertIn("td.act.fx>.v>.acts{justify-content:flex-end}", wide)     # cards tables wrap cells in div.v

    def test_to_fix_tables_fill_their_card_and_hide_stays_on_one_line(self):
        self.assertNotIn("table.fixt{max-width:1400px}", CSS)
        self.assertIn("div.mrow.inl{flex-wrap:nowrap;white-space:nowrap}div.mrow.inl>span.mut{flex-basis:auto;white-space:nowrap}", CSS)

    def test_head_toolbar_and_footer_end_where_the_content_ends(self):
        big = media(CSS, "min-width:100em")
        self.assertIn("header.top,.toolbar{padding-right:max(20px,calc(100% - 1580px))}", big)
        self.assertIn("body>footer{max-width:1560px}", big)

    def test_episode_table_codes_dates_whole_and_no_empty_monitored_column(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        libs = {"sonarr": {"app": "sonarr", "mode": "tiered"}}
        ep = {"id": 101, "season": 1, "episode": 1, "title": "CleanTree", "air": "2020-01-17", "monitored": True,
              "has_file": False, "cutoff_unmet": False}
        h = S.render_title(dict(P3.SERIES, episodes=[ep]), {}, [], libs)
        self.assertIn("<table class='cards eps'>", h)                       # still a card per row on a phone
        self.assertIn("<div class=v>S01E01</div>", h)
        self.assertRegex(h, r"<td data-label='Episode' class=nw>")
        self.assertRegex(h, r"<td data-label='Air date' class='nw epa'>")
        self.assertNotIn("<th>monitored</th>", h)                            # every episode monitored
        h2 = S.render_title(dict(P3.SERIES, episodes=[ep, dict(ep, id=102, episode=2, monitored=False)]), {}, [], libs)
        self.assertIn("<th>monitored</th>", h2)
        self.assertIn("table.eps td.act.fx,table.eps th.act{width:1%;min-width:0}", CSS)
        # one Search season per season: the tonal row primary, never a filled button per season
        self.assertNotRegex(h, r"<button class='pri'[^>]*>Search season")
        self.assertRegex(h, r"<button class='pri rowpri'[^>]*>Search season")


class OnePrimary(unittest.TestCase):
    def test_row_buttons_are_tonal_and_an_empty_state_steps_back(self):
        self.assertIn("table:not(.fixt) td :is(button.pri,a.btn.pri){background:color-mix(in srgb,var(--accent) 12%,"
                      "var(--surf))", CSS)
        self.assertIn("main:has(form:not(.inline):not(.find):not(.filters):not(.frow)>button) section.empty "
                      "button:not([disabled]){\nbackground:var(--btn)", CSS)

    def test_stale_plan_shows_run_plan_again_once_as_primary(self):
        edits = [{"kind": "move", "group": "CleanTree", "tier": "t1"}]
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": [], "stale": True}
        h = S.render_changes(changes_cs(edits=edits, describe=["x"], plan=pl, apply_command="arrtool apply p"),
                             CHOICES)
        self.assertEqual(len(re.findall(r"<button class='?pri'?>Run plan again", h)), 1)
        # live review core-8: the page's one Run plan again is the stepper card's; step 3 points up to it
        self.assertEqual(h.count(">Run plan again</button>"), 1)
        self.assertNotIn(">Run plan again</button>", h.split("<section id=apply", 1)[1])
        # step 3 holds a live warning: never dimmed as "later"
        self.assertRegex(h, r"<section id=apply class='step st-open'>")
        self.assertEqual(h.split("<section id=apply", 1)[1].count("Run plan again, at the top"), 1)
        self.assertEqual(h.count("Plan is out of date:"), 1)                   # said once: the answer at the top

    def test_an_empty_apply_step_is_still_dimmed(self):
        h = S.render_changes(changes_cs(), CHOICES)
        # empty: one line, closed, and still dimmed
        self.assertIn("<section id=apply class='fold step stepfold st-later'>", h)
        self.assertIn("<span class=stepsum>waits for a plan</span>", h)


class AfterApply(unittest.TestCase):
    PL = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": [{"kind": "move", "group": "CleanTree", "tier": "t1"}]}

    def cs(self, **ap):
        apply = dict({"at": "2026-12-10T10:05:00", "plan": self.PL["at"], "rc": 0, "verify_rc": 0}, **ap)
        # a successful promote empties the staged changes: the plan no longer matches them
        return changes_cs(plan=dict(self.PL), apply=apply, apply_command="arrtool apply p")

    def test_applied_and_verify_passed_until_the_next_plan(self):
        h = S.render_changes(self.cs(), CHOICES)
        self.assertNotIn("Plan is out of date", h)
        self.assertNotIn("out of date</span>", h)
        self.assertIn("<span class='pill p-ok'>applied</span>", h)
        self.assertIn("Applied and checked", h)
        self.assertIn("applied already", h)
        self.assertIn("<section id=apply class='fold step stepfold st-done'>", h)   # done: one line
        self.assertNotIn("Apply…</button>", h)
        self.assertNotIn("Apply anyway", h)

    def test_applied_with_verify_failed_says_so(self):
        h = S.render_changes(self.cs(verify_rc=1), CHOICES)
        self.assertNotIn("Plan is out of date", h)
        self.assertIn("The config check", h)
        self.assertIn("failed", h)
        self.assertIn("<section id=apply class='step st-open'>", h)

    def test_a_failed_apply_another_plan_or_new_staging_is_not_applied(self):
        self.assertNotEqual(S.plan_freshness(self.cs(rc=1), self.PL)[0], "applied")
        self.assertNotEqual(S.plan_freshness(self.cs(plan="2026-12-09T09:00:00"), self.PL)[0], "applied")
        new = changes_cs(plan=dict(self.PL), apply=self.cs()["apply"],
                         edits=[{"kind": "move", "group": "OtherTree", "tier": "t1"}])
        self.assertNotEqual(S.plan_freshness(new, self.PL)[0], "applied")
        # the Apply itself still refuses this plan (the service's own check, unchanged)
        self.assertTrue(S.apply_refused_plan(self.cs()))


class Tablets(unittest.TestCase):
    def test_sidebar_folds_into_the_menu_below_1024(self):
        tab = media(CSS, "max-width:63.9375em")
        self.assertIn("body{padding-left:0}nav{position:sticky;", tab)
        self.assertIn("nav .links{display:none;", tab)
        self.assertIn("nav input.mtog:checked~.links{display:block}", tab)
        self.assertIn("nav input.mtog:checked~label.mbtn{font-size:0}", tab)
        self.assertNotIn("body{padding-left:0}", media(CSS, "max-width:47.5em"))
        # the Menu button keeps the ink band's colors in both themes
        self.assertIn("border:1px solid var(--sideline2);background:transparent;\nborder-radius:4px;"
                      "color:var(--sidehi)", tab)


class Phones(unittest.TestCase):
    def test_bulk_confirm_release_wraps(self):
        self.assertIn(".dlg-b div.rel{white-space:normal;overflow-wrap:anywhere;max-width:none}", CSS)
        self.assertNotIn("div.rel{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:46ch}", CSS)
        self.assertIn(".dlg .dlg-b table div.rel{white-space:normal;overflow:visible", CSS)

    def test_cards_first_cell_never_shrinks_the_column(self):
        self.assertNotIn("table.cards td:first-child{overflow-wrap:anywhere}", CSS)
        self.assertIn("table.cards td:first-child{overflow-wrap:break-word}", CSS)

    def test_history_bar_targets_ticks_and_gauge(self):
        ph = media(CSS, "max-width:47.5em")
        self.assertIn("table.cards tr[class^=ev-] td:first-child{padding-left:8px}", ph)
        self.assertIn("nav div.sub>a,div.qf>a,div.tabs a,a.chip,span.chip{min-height:40px", ph)
        self.assertIn("header.top .hl a{width:40px;height:40px}", ph)
        self.assertNotIn("header.top .hl a{width:34px", CSS)
        self.assertIn(".gauge .gl{font-size:12px}", ph)
        self.assertIn("label.tick>input,input.bsel{flex:none}", CSS)

    def test_review_page_has_its_own_about(self):
        self.assertIn("Review", S.PAGE_INTRO)
        self.assertIn("one card at a time", S.intro_html("Review"))


class States(unittest.TestCase):
    def test_login_error_has_no_focus_ring(self):
        # A19: a message banner is not ringed for good; only a jumped-to section, or the banner reached by keyboard
        self.assertIn("section:target:not(#msg),section#msg:focus-visible{box-shadow", CSS)
        self.assertNotIn(",#msg{box-shadow", CSS)
        self.assertNotIn("section#msg{box-shadow", CSS)

    def test_red_confirm_warning_sign_bin_only_for_deletes_and_place_kept(self):
        undo = S.render_confirm("Confirm", "<h2>Undo this run?</h2>", "/act", {"do": "undo"}, "Undo this run",
                                "/activity?kind=undo", danger=True)
        self.assertIn("<section class='dlg dlg-bad' ", undo)
        self.assertIn(".dlg-bad{--c:var(--bad);--ic:url(/ui/warning.svg)}.dlg-bad.dlg-del{--ic:url(/ui/discard.svg)}",
                      CSS)
        self.assertIn("warning", S.UI_ICONS)
        dele = S.render_confirm("Confirm", "<h2>Delete CleanTree?</h2>", "/act", {"do": "delete-file"},
                                "Delete the file", "/title?lib=radarr&id=1", danger=True)
        self.assertIn("<section class='dlg dlg-bad dlg-del' ", dele)
        # 1.3.0 (X11-2): the bin is a fact of the action, never of the button's words
        def sign(f, preview, label, **kw):
            return "dlg-del" in S.render_confirm("Confirm", "<h2>x</h2>", "/act", f, label, "/fix", danger=True,
                                                 deletes=S.act_deletes_files(f, preview), **kw)
        for f, p, label in (({"do": "delete-file", "after": "search"}, {}, "Replace file"),
                            ({"do": "queue-remove"}, {"protocol": "torrent"}, "Remove and delete its files"),
                            ({"do": "qbit-remove-done-files"}, {"quarantine": False}, "Remove"),
                            ({"do": "replace-corrupt"}, None, "x"), ({"do": "remove-fake"}, None, "x"),
                            ({"do": "quarantine-expire"}, None, "x"),
                            ({"do": "force-import"}, {"files": [{"replaces": [{"id": 1}]}]}, "Import 1 file")):
            self.assertTrue(sign(f, p, label), f)
        for f, p, label in (({"do": "queue-remove"}, {"protocol": "usenet"}, "Delete it"),
                            ({"do": "qbit-remove-done-files"}, {"quarantine": True}, "Remove with files"),
                            ({"do": "quarantine"}, {}, "Move"), ({"do": "indexer-delete"}, {}, "Delete the indexer"),
                            ({"do": "force-import"}, {"files": [{"replaces": []}]}, "Import 1 file")):
            self.assertFalse(sign(f, p, label), f)
        self.assertRegex(undo, r"<a [^>]*href='/activity'[^>]*aria-current=page")   # the sidebar keeps its place

    def test_tab_counts_read_apart(self):
        h = S.render_fix([], area=None)
        self.assertRegex(h, r"Problems<span class=sr> </span><span class=(c|'c zero')>")   # core-15: 0 in gray

    def test_changes_writer_pills_and_waiting_chips_are_amber(self):
        h = S.render_settings([], "password", tab="schedule")
        self.assertNotIn("p-bad'>changes things", h)
        self.assertIn("<span class='pill p-warn'>changes things</span>", h)
        self.assertIn("a.hot{border-color:var(--warn)}", CSS)

    def test_release_names_break_at_dots(self):
        self.assertEqual(S.release_name("CleanTree.2020.1080p-Grp"),
                         "<code class=rel>CleanTree.<wbr>2020.<wbr>1080p<span class='grp lt-tunk'>-Grp</span></code>")

    def test_numbers_only_get_tabular_figures(self):
        self.assertNotIn("table,.tiles,a.tile,meter,.dbar,.bar{font-variant-numeric:tabular-nums}", CSS)
        self.assertIn("td.lib,td :is(.pill.lab,a.tl,code,.path){font-variant-numeric:normal}", CSS)

    def test_settings_tabs_are_one_rail_on_a_phone(self):
        # 1.0.6 (R6): no wrapped rows of tabs (the current tab's line floated between them): one row that scrolls
        self.assertNotIn("div.hub[aria-label='Settings pages']{flex-wrap:wrap}", CSS)
        self.assertIn(":is(div.tabs,div.hub){display:flex;flex-wrap:nowrap;", CSS)


if __name__ == "__main__":
    unittest.main()
