"""Look and words: Settings → Keys on one line, the Queue's action column, one count style, one control
for Interactive Search, To fix's header, one heading rule for tabbed pages, one width for confirm and result cards,
the phone (anchors under the sticky bar, toolbar words, forms), Find listing a title once, and one name per thing
(Skip in upgrade search, Rank, Keep / Hold out, Looping titles) with Help entries for the jargon left.
Made-up names only (CleanTree). Run: python3 -m unittest discover -s tests -v"""
import datetime, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_title_page as P3  # noqa: E402
from test_layout_responsive import media  # noqa: E402
from test_ui import Server, wj  # noqa: E402

CSS = S.css_bytes()[0].decode()
SRC = _testenv.service_source()


class Look(unittest.TestCase):
    def test_keys_names_and_state_never_break(self):
        wide = media(CSS, "min-width:761px")
        self.assertIn("table.keyst .kmore code,table.keyst td.kaddr code{white-space:nowrap}", wide)
        self.assertEqual(S.KEY_STATE["saved"][1], "saved")
        when = (datetime.datetime.now() - datetime.timedelta(days=41)).isoformat()
        self.assertIn(">41 d ago</time>", S.when_text(when, short=True))
        self.assertIn(">41 days ago</time>", S.when_text(when))

    def test_phone_anchor_lands_below_the_sticky_bar(self):
        self.assertIn("html{scroll-padding-top:64px}", media(CSS, "max-width:760px"))
        self.assertNotIn("html{scroll-padding-top:12px}", CSS)

    def test_queue_actions_have_a_column_wide_enough(self):
        self.assertIn("col.qc-act{width:290px}", CSS)
        self.assertNotIn("col.qc-act{width:22%}", CSS)

    def test_one_count_style_for_section_headings(self):
        row = {"instance": "radarr", "queue_id": 1, "downloadId": "D1", "title": "CleanTree", "release": "r",
               "category": "needs_you", "detail": "d", "act": False}
        h = S.render_queue(S.clean_report("queue", {"at": "2026-12-04T09:00:00", "rows": [row], "normal": [],
                                                    "delayed": [dict(row, downloadId="D2", category=None)]}),
                           None, "cmd")
        self.assertIn("Needs you <span class=mut>(1)</span>", h)
        self.assertIn("Waiting on a delay profile <span class=mut>(1)</span>", h)
        self.assertNotRegex(h, r"<h2>[^<]* · \d")
        # the jump chip starts with the same words as its section
        self.assertIn(">Waiting on a delay profile <b>1</b></a>", h)

    def test_to_fix_actions_header_over_the_buttons(self):
        self.assertIn("table:has(td.act.fx) th.act{text-align:right}", CSS)
        self.assertIn("td.act.fx div.mrow.inl button.small{min-height:32px", CSS)

    def test_one_width_for_confirm_and_result_cards(self):
        self.assertIn(".dlg{max-width:760px;", CSS)
        self.assertNotIn(".dlg:has(table){max-width:1000px}", CSS)
        self.assertIn(".dlg-h{text-wrap:balance}", CSS)
        self.assertEqual(S.act_wait_name({"do": "delete-file", "after": "search"}), "Replace file")


class TitleToolbar(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_interactive_search_is_one_control(self):
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}
        movie = S.render_title(P3.TITLE, {}, [], libs)
        series = S.render_title(P3.SERIES, {}, [], libs)
        tb = lambda h: h[h.find("<div class=tb"):h.find("</div>", h.find("<div class=tb"))]  # noqa: E731
        self.assertIn("aria-label='Interactive Search'>Interactive Search<span class=wt> (1–2 min)</span></button>",
                      tb(movie))
        # a series has no white link called Interactive Search among the blue buttons: a "Seasons ↓" jump after the
        # divider, next to Why not
        self.assertNotIn(">Interactive Search</a>", tb(series))
        self.assertRegex(tb(series), r"<i></i><a href='#seasons'[^>]*>Seasons ↓</a><a [^>]*>Why no upgrade\?</a>")
        self.assertIn("/ui/unmonitor.svg", tb(series))                    # an outline icon, like the rest
        self.assertIn("unmonitor", S.UI_ICONS)

    def test_narrow_phone_keeps_the_toolbar_words(self):
        narrow = media(CSS, "max-width:400px")
        self.assertNotIn("font-size:0", narrow)
        self.assertIn(".toolbar .tb a,.toolbar .tb form.tba>button{font-size:11px", narrow)

    def test_phone_forms_stack_label_over_field(self):
        phone = media(CSS, "max-width:760px")
        self.assertIn("form:not(.inline):not(.find):not(.filters){--lw:-16px}", phone)
        self.assertIn("{grid-template-columns:minmax(0,1fr);row-gap:4px}", phone)


class Headings(unittest.TestCase):
    def test_a_tabbed_page_is_headed_by_its_hub(self):
        # 1.1.2 (R13-F4): a hub's tab is headed by its own name, the hub a small crumb before it (a hub's first tab,
        # named as the hub, has no crumb)
        for title, hub in (("Search", "Upgrades"), ("Explain a release", "Ranks"), ("About", "Tasks and logs"),
                           ("Naming fix", "Mis-scored files"), ("Logs", "Tasks and logs"), ("Rank ladder", "Ranks")):
            h = S.page(title, "<p>x</p>")
            self.assertRegex(h, rf"<h1>(<span class=hubc>{re.escape(hub)}<span class=crsep aria-hidden=true> › </span>"
                                rf"<span class=sr>: </span></span>[^<]+|{re.escape(hub)})</h1>", title)
        self.assertIn("<title>Upgrade search · Upgrades · Optimizearr</title>", S.page("Search", ""))
        self.assertIn("<h1>CleanTree (2020)</h1>", S.page("Search", "", h1="CleanTree (2020)"))   # an own h1 stays

    def test_about_is_headed_about(self):
        """/system/about's h1 is its tab's name, About and support (the footer, Help and Keys say About); its tabs
        stay"""
        h = S.render_about({"versions": {}}, {})
        self.assertIn("<h1>About and support</h1>", h)
        self.assertNotIn("<h1>Tasks and logs</h1>", h)
        self.assertIn("aria-label='Tasks and logs pages'", h)
        self.assertIn("<title>About and support · Optimizearr</title>", h)

    def test_settings_heading_is_settings(self):
        self.assertNotIn('title = f"Settings · ', SRC)
        self.assertNotIn("h1=title, doc_title=doc", SRC)


class FindOnce(C.ServiceBase):
    def test_a_title_in_the_audit_is_not_listed_again_by_name(self):
        svc = self.service(jobs={})
        wj(os.path.join(svc.state_dir, "queue-clean.json"), {"rows": [
            {"instance": "radarr", "downloadId": "a", "title": "CleanTree (2016)", "category": "stalled"}]})
        self.assertEqual([t["title"] for t in svc.find_other_titles("cleantree")], ["CleanTree (2016)"])
        skip = {("radarr", 7), ("radarr", S.find_name_key("CleanTree"))}
        self.assertEqual(svc.find_other_titles("cleantree", skip), [])
        self.assertEqual(S.find_name_key("CleanTree (2016) "), "cleantree")


class Words(unittest.TestCase):
    def test_one_name_per_thing(self):
        terms = [t for t, _ in S.GLOSSARY]
        for t in ("Skip in upgrade search", "Release-group rank", S.LOOPS_NAME, "Keep this copy and Hold out (Leaving Soon)",
                  "x265 share", "Last night", "Interactive Search", "Delay profile", "Remove Failed",
                  "Staged changes"):
            self.assertIn(t, terms)
        self.assertFalse([t for t in terms if "snooze" in t.lower() or "(tier)" in t.lower()])
        self.assertNotIn("Tier ladder", SRC)
        # E29: one name for this idea on To fix, Status, Upgrades and Help
        self.assertEqual(S.FIX_AREAS["loops"], S.LOOPS_NAME)
        self.assertEqual(S.UPGRADE_LOOP_HEAD, S.LOOPS_NAME)
        self.assertEqual(S.ALERT_FIX["upgrade loops"][0], S.LOOPS_NAME)
        self.assertNotIn("Looping titles", SRC)
        for page_words in S.PAGE_GLOSS.values():
            for _, gid in page_words:
                self.assertIn(gid, S.GLOSSARY_IDS)
        self.assertIn("Before each Apply, a snapshot of each app&#x27;s settings is saved", S.render_help())

    def test_skip_in_upgrade_search_never_says_snooze_on_the_page(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        m = S.snooze_menu({"instance": "radarr", "item": "1", "season": "", "title": "CleanTree"}, "/upgrades")
        self.assertIn("Skip in upgrade search", m)
        self.assertNotRegex(re.sub(r"name='do' value='(un)?snooze'", "", m), r"(?i)snooz")
        self.assertNotIn("Snoozed <span", SRC)


class OvernightCount(C.ServiceBase):
    def test_the_overnight_count_is_the_same_on_every_view(self):
        svc = self.service(jobs={})
        start, _ = S.overnight_window(svc.clock())
        svc.jobs["verify"]["runs"] = [{"at": S.iso(start + datetime.timedelta(hours=1)), "kind": "ok", "rc": 0}]
        srv = Server(svc)
        try:
            counts = [re.search(r"Last night</span>.*?<span class=c>(\d+)</span>|>Last night<span class=sr> </span>"
                                r"<span class=c>(\d+)</span>", srv.req("GET", p)[1]) for p in
                      ("/activity", "/activity?kind=overnight")]
        finally:
            srv.close()
        self.assertTrue(all(counts), counts)
        self.assertEqual([m.group(m.lastindex) for m in counts], ["1", "1"])


class KeepAndDates(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_hold_out_says_why_in_visible_words(self):
        libs = {"radarr": {"app": "radarr"}}
        x = {"key": "tmdb:7", "id": 7, "title": "CleanTree", "year": 2020}
        hold = S.ls_keep_btn("radarr", x, libs, ov={"radarr": ()})
        self.assertIn(">Hold out (this run only)</button>", hold)
        self.assertIn("<div class='mut lsnote'>For now only: this library has no Keep profile", hold)
        keep = S.ls_keep_btn("radarr", x, libs, ov={"radarr": ("Keep",)})
        self.assertIn(">Stage: Keep this copy</button>", keep)
        self.assertNotIn("lsnote", keep)

    def test_a_keep_flash_links_to_changes(self):
        t = S.flash_text("CleanTree is held out of Leaving Soon. Staged as Keep this copy on Changes: plan and Apply it")
        self.assertIn("href='/changes'", S.flash_fix_html(t))

    def test_one_date_style(self):
        now = datetime.datetime.now()
        self.assertIn("<time title=", S._when(S.iso(now - datetime.timedelta(hours=5))))
        self.assertIn(">5 h ago</time>", S._when(S.iso(now - datetime.timedelta(hours=5))))
        self.assertEqual(S._when("not a time"), "not a time")
        ts = datetime.datetime(now.year, 12, 12, 12).timestamp()
        self.assertEqual(S._date(ts), "Dec 12")
        self.assertEqual(S._date(datetime.datetime(2002, 9, 20, 12).timestamp()), "Sep 20 2002")
        self.assertNotRegex(S._date(ts), r"\d{4}-\d\d")
        soon = (now + datetime.timedelta(days=2)).replace(hour=12).timestamp()
        self.assertRegex(S.ls_deadline(soon), r"^[A-Z][a-z]{2} \d{1,2}( \d{4})? \(in 2 days\)\Z")
        self.assertIn(">Sep 20 2002</time>", S.wanted_date("2002-09-20"))


class QueueWords(unittest.TestCase):
    def test_the_removal_box_is_one_sentence_and_its_reason_folds(self):
        row = {"instance": "radarr", "queue_id": 1, "downloadId": "D1", "title": "CleanTree", "release": "r",
               "category": "stalled", "detail": "d", "act": True}
        h = S.render_queue(S.clean_report("queue", {"at": "2026-12-04T09:00:00", "rows": [row], "normal": []}),
                           "report only", "cmd", bulk_off=S.QUEUE_RULES_UNSAVED, trackers="Do you use "
                           "private trackers? CleanTree")
        self.assertIn("Queue cleaning only reports: it removes nothing.", h)       # the answer line
        self.assertIn("<summary>About queue cleaning</summary>", h)               # the reason folds
        self.assertIn("a Remove the flagged downloads… button then appears here.", h)
        self.assertNotIn("To let the service remove them on its own runs", h)
        self.assertIn("<b>Private trackers?</b> List them so their torrents keep seeding.", h)


class LaterNits(unittest.TestCase):
    def test_wanted_library_tabs_are_a_hub_row_and_the_order_has_a_label(self):
        h = S.render_wanted(None, None, ["radarr", "sonarr"])
        self.assertIn("<div class='hub wtabs' role=navigation aria-label='Wanted libraries'>", h)
        self.assertNotIn("<div class=tabs>", h)
        self.assertIn("<span class=mut>Sort:</span>", S._wanted_sort_bar(lambda k: "/wanted", "newest"))

    def test_an_out_of_date_step_keeps_its_number(self):
        self.assertNotIn('else "!" if st == "st-stale"', SRC)

    def test_week_tiles_fill_the_row(self):
        self.assertIn(".wtiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr))", CSS)

    def test_icon_buttons_keep_their_word_on_a_touch_screen(self):
        touch = media(CSS, "hover:none")
        self.assertIn("button.ib::after,a.ib::after{content:attr(data-l)", touch)

    def test_an_unknown_recycle_bin_says_so(self):
        t = S.confirm_flat(S.act_confirm_text({"do": "delete-file", "instance": "radarr", "title": "CleanTree", "path": "c.mkv"}, None))
        self.assertIn("Couldn't read radarr's Recycle Bin setting just now.", t)
        self.assertNotIn("Radarr/Sonarr deletes it: into its", t)

    def test_stop_says_it_comes_back_and_where_to_turn_it_off(self):
        # E33: the restart said first, then how to keep it off
        self.assertIn("it starts again by itself after the \"\n                   \"next nightly config check passes.", SRC)
        self.assertIn("To keep it off, turn it off on <a href='/settings?tab=schedule'>", SRC)

    def test_leaving_soon_points_at_its_own_check_not_a_command(self):
        self.assertIn("<a href='#why'>Check one title ↓</a>", SRC)
        self.assertNotIn("Paste \"\n                           f\"<code>leaving-soon --title", SRC)

    def test_title_gauge_and_status_words(self):
        g = S.title_verdict_html({"app": "radarr", "cutoff_score": 5600, "files": [{"score": 5200}]})
        self.assertIn("Score 5,200 (target 5,600)", g)       # the score and the cutoff, in numbers
        self.assertIn("status: {_e(res['status'])}", SRC)

    def test_ranks_ladder_has_no_dash_for_a_missing_sample(self):
        d = {"library": "radarr", "libraries": ["radarr"], "variants": [], "rows": [
            {"tier": "lq", "cf": "LQ soft", "kind": "last resort", "groups": ["CleanTree"], "scores": {"Standard": 5}}]}
        h = S.render_tiers(d)
        self.assertIn("title='format: LQ soft'>LQ, blocked</span>", h)          # the kind once, no pill
        self.assertNotIn("<span class='pill p-mut'>last resort</span>", h)
        self.assertNotIn("No sample release for this format", h)


class RoundFourRest(unittest.TestCase):
    def test_arr_health_row_opens_the_arr_first(self):
        i = {"area": "health", "library": "radarr", "link": "/apps", "arr_path": "/system/status"}
        h = S.fix_actions(i, arrs={"radarr": {"ui": "http://radarr.test", "app": "radarr"}})
        self.assertLess(h.index("http://radarr.test/system/status"), h.index("href='/apps'"))
        self.assertIn("its System → Status page shows this message", SRC)

    def test_audio_language_advice_is_short_and_the_tool_route_is_advanced(self):
        self.assertLess(len(S.LANG_AUDIO_FIX.split()), 35)
        self.assertNotIn("MKVToolNix", S.LANG_AUDIO_FIX)
        self.assertIn("<summary>Advanced: the right track is in the file", S.fix_area_cmd("language"))

    def test_jargon_lines(self):
        self.assertIn("From the upgrade report: the newest import", SRC)    # R2-E (S10-15): the rows' own time
        self.assertNotIn("Writes only /config/pending/", SRC)
        ev = [{"at": "2026-12-03T10:00:00", "kind": "write", "what": "plex: changed the Leaving Soon collection",
               "result": "ok", "bad": False, "call": "PUT /library/collections/1/items"}]
        h = S.render_history(ev)
        # the call is in the row's closed Details fold, not a hover title nor a line of its own
        self.assertIn("<details class='mut call'><summary>Details</summary><p class=cwords>Changed the Leaving Soon "
                      "collection</p><code>PUT /library/collections/1/items</code>", h)   # Round 26 J19
        self.assertNotIn("<div class=mut>PUT", h)
        self.assertIn("<span class='pill p-ok'>OK</span>", h)          # one OK style

    def test_trends_tiles_say_which_point(self):
        libs = {"radarr": {"files": 10, "x265_now": 50, "misscored_now": 4, "misscored": [], "cutoff_now": 1,
                           "cutoff_unmet": [], "free_now": None, "free": [], "days_left": None, "codec": {},
                           "at": "2026-12-01T03:00:00"}}
        h = S.render_trends(libs, [])
        self.assertIn("as of Dec 1", h)
        self.assertNotIn("from the audit", h)

    def test_plex_empty_parts_are_one_card(self):
        h = S.render_plex({"configured": True, "jobs": {}}, None)
        self.assertEqual(h.count("<h2>Plex date fix</h2>"), 1)
        self.assertNotIn("<h2>Snapshot</h2>", h)
        self.assertNotIn("<h2>Undo</h2>", h)

    def test_tasks_log_link_is_inline_and_blue(self):
        h = S.render_jobs({"verify": {"enabled": True}}, None, log_links=True)
        self.assertNotIn("<a class=mut href='/system/logs?job=verify'>", h)
        # round 26 (A12): the dot, the link and its run dots one unit, so "·" never ends a line alone
        self.assertIn("&nbsp;<span class=nw>· <a href='/system/logs?job=verify' aria-label='Config check log'>log</a>", h)

    def test_explain_answer_comes_before_the_form(self):
        res = {"instances": [{"instance": "radarr", "parsed_group": "CleanTree", "live": {"score": 5, "formats": []}}]}
        h = S.render_explain(res, "CleanTree.2020.1080p", "radarr", ["radarr"])
        self.assertLess(h.index("<h2>radarr</h2>"), h.index("<input name=title"))

    def test_rename_back_keeps_the_filter(self):
        mm = {"instances": {"radarr": {"total": 1, "causes": {"naming": 1}, "rows": [
            {"title": "CleanTree", "cause": "naming", "name": "c.mkv", "group": "CT", "item": 3}]}}}
        was, S.PAGE_AUTH_FN = S.PAGE_AUTH_FN, lambda: True
        try:
            h = S.render_mismatches(mm, lambda *a: [], q={"kind": "naming", "lib": "radarr"},
                                    libs={"radarr": {"app": "radarr"}})
        finally:
            S.PAGE_AUTH_FN = was
        b = re.search(r"name=back value='([^']*)'", h)
        self.assertIsNotNone(b)
        back = b.group(1).replace("&amp;", "&")
        self.assertTrue(back.startswith("/mismatches?lib=radarr&kind=naming&open=radarr#s-mm-radarr-"), back)
        self.assertEqual(S.act_back(back), back)
        self.assertEqual(S.act_back(back + "<"), "/fix")

    def test_button_errors_name_the_button_and_title(self):
        f = {"do": "import", "instance": "radarr", "title": "CleanTree"}
        self.assertEqual(S.act_error_words(f, S.subprocess.TimeoutExpired("x", 1)),
                         "Import of CleanTree: radarr took too long to answer. The request was sent and may still "
                         "finish: check the Activity log before pressing it again.")
        g = {"do": "rename", "instance": "radarr", "title": "CleanTree", "label": "Rename…"}
        self.assertEqual(S.act_error_words(g, RuntimeError("not found / not reachable: radarr")),
                         "Rename of CleanTree: couldn't reach radarr. Check Apps.")

    def test_leaving_soon_help_names_the_button_shown(self):
        self.assertIn("Hold out (this run only) takes a title out of the collection for now", SRC)
        self.assertNotIn("Keep holds a title out of the collection now", SRC)


if __name__ == "__main__":
    unittest.main()
