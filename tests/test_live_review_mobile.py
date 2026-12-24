"""Live review of 2026-12-21, phone and tablet (findings-mobile): the More menu, the phone header, To fix, Queue,
Upgrade search, Tasks and Latest imports on a small screen.

- mobile-5: Tasks' run-history dots stay round on a phone (the jlog links' 44 px rule no longer catches them).
- mobile-6, 17: To fix's Review one by one under the tabs on a phone, the fold's label without a third count, the tabs
  wrap so a fourth one shows.
- mobile-7: the Before / Now pair says a score once, with one minus sign, and what a change is counted from.
- mobile-8, 9, 16: Queue's words agree, its client lists have chips, the filters fold on a phone, a grab loop's
  releases are a list, Recent strikes names the release and says why a count is past its limit, kept-in-client
  and metaDL in plain words.
- mobile-11: the search report's fold says the report's age; the bar counts titles this round.
- mobile-12, 13, 19: the More menu below 1024 px leaves out the bar's four pages, has a backdrop, never moves the
  page, its badge is a dot, its chevrons line up, and More lights on a page that isn't in the bar.
- mobile-14: a phone's header is one 48 px row that scrolls away; the bare search dot is left out.
- mobile-15: Latest imports' bar legend hides with the bars; "(same size)" is always gray; a library name never
  breaks at its hyphens.
- mobile-18: the Ladder's file count says the audit's time in the app's words.
- mobile-20: a safety check that isn't waiting is one short line on a phone; the load report's RSS calls have a comma.
Run: python3 -m unittest tests.test_live_review_mobile"""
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

ROOT = os.path.dirname(HERE)


def css_file(name):
    with open(os.path.join(ROOT, "ui", "css", name)) as fh:
        return fh.read()


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class RunDots(unittest.TestCase):
    def test_the_dots_are_fixed_circles_and_the_touch_rule_skips_them(self):
        css = S.CSS
        self.assertIn("table.tasks div.jlog a:not(.rdot){display:inline-flex;align-items:center;min-height:44px", css)
        self.assertNotIn("table.tasks div.jlog a{display:inline-flex", css)
        self.assertIn(".rdots>.rdot{flex:none;align-self:center;aspect-ratio:1;min-height:0;padding:0}", css)


class MoreMenu(unittest.TestCase):
    def test_the_backdrop_is_the_tick_box_label_after_the_menu_button(self):
        h = S.nav_html("/")
        # the menu button stays right after the tick box (01-base's input.mtog:focus-visible+label.mbtn)
        self.assertIn("class=mtog aria-label='More: show the whole menu'><label for=navt class=mbtn>Menu</label>"
                      "<label for=navt class=mback aria-hidden=true></label><div class=links>", h)

    def test_more_lights_on_a_page_outside_the_bar(self):
        for cur in ("/ladder", "/search", "/system/tasks", "/settings?tab=general"):
            self.assertIn("class='pb pmore pi-more here'", S.nav_bar_html(cur), cur)
        for cur in ("/", "/fix", "/queue", "/changes", None):
            self.assertIn("class='pb pmore pi-more'", S.nav_bar_html(cur), cur)

    def test_the_css(self):
        css = css_file("66-nav-bar.css")
        tablet = css[css.index("nav label.mback{display:none}"):]
        self.assertIn("nav .links>a{display:none}", tablet)        # Status, To fix, Queue, Changes: in the bar
        self.assertIn("nav input.mtog:checked~label.mback{display:block;position:fixed;inset:0;z-index:39", tablet)
        self.assertIn("nav .pbar label.pmore.here{color:var(--sideacc)", tablet)
        self.assertRegex(tablet, r"nav \.pbar label\.pmore>\.n\{[^}]*font-size:0")     # a dot, not a bare number
        self.assertIn("nav input.mtog{position:fixed;pointer-events:none}", tablet)    # opening it never scrolls
        self.assertIn("nav .pbar{box-sizing:border-box;height:calc(64px + env(safe-area-inset-bottom,0px))}", tablet)
        self.assertIn("nav input.mtog:checked~label.mback{left:var(--railw)}", tablet)         # the rail stays usable
        # the tick box still never display:none below 1024 px (test_decide_once_nav_bar)
        self.assertNotRegex(css, r"input\.mtog\{[^}]*display:none")


class PhoneHeader(unittest.TestCase):
    def test_one_row_that_scrolls_away(self):
        css = css_file("79-mobile-live.css")
        ph = css[css.index("@media (max-width:767px){"):]
        self.assertIn("nav{position:static}", ph)
        self.assertIn("header.top{min-height:48px;margin-top:-48px", ph)
        self.assertIn("header.top a.pill.runpill{display:none}", ph)
        self.assertIn("nav a.brand{position:relative;z-index:6", ph)
        # a short row of page buttons loses its icons at 375 px, so it fits one row
        self.assertIn(".toolbar .tb:not(:has(>:nth-child(5)))>form>button::before{display:none}", css)


class ToFixOnAPhone(unittest.TestCase):
    rows = [row("queue", f"T{n}") for n in range(4)]

    def test_review_one_by_one_sits_under_the_tabs_outside_the_fold(self):
        h = S.render_fix(self.rows, tab="problems")
        self.assertIn("<p class=rvph><a class='btn rvall' href='/fix/review?area=all'>Review 4 one by one →</a></p>", h)
        fold_end = h.index("<div class=fxtools>")
        self.assertGreater(h.index("<p class=rvph>"), fold_end)
        self.assertGreater(h.index("<p class=rvph>"), h.index("Review all 4 one by one"))
        # a library or text filter leaves rows out: no review offered, as on a wide screen
        self.assertNotIn("class=rvph", S.render_fix(self.rows, tab="problems", q="T1"))

    def test_the_css(self):
        css = css_file("79-mobile-live.css")
        self.assertIn("p.rvph{display:none}", css)
        self.assertIn("div.fxtools p.rvall:has(>a.rvall){display:none}", css)
        self.assertIn("label.fxttl>span:first-child{display:none}", css)
        self.assertIn("div.tabs:has(+input.fxtt){flex-wrap:wrap;overflow:visible", css)


class BeforeNowPair(unittest.TestCase):
    def test_a_change_from_zero_is_not_the_score_again(self):
        h = S.loop_pair_html({"date": "2026-12-10T00:00:00", "tier": "LQ", "score": -10000, "change": "down",
                              "old_tier": "Tier 1", "old_score": 0, "old": "a.mkv"})
        self.assertIn("<b class=wnsc>−10,000</b>", h)
        self.assertNotIn("sdel", h)
        self.assertNotIn("-10,000", h)                                # one minus sign

    def test_a_change_counted_from_todays_score_says_so(self):
        pick = {"date": "2026-12-10T00:00:00", "tier": "x264 Tier 1", "score": 1940, "old_score": 1940,
                "now_score": 1940, "old_now_score": 2000, "by": "arr", "change": "down", "old": "a.mkv"}
        h = S.loop_pair_html(pick)
        self.assertIn("<b class=wnsc>2,000</b> <span class='mut wnat'>by this tool today</span>", h)  # Before shows today's score, so Now's −60 counts from it
        self.assertIn(">−60</span>", h)
        # counted from the score Before shows: no "vs"
        self.assertNotIn("wnvs", S.loop_pair_html(dict(pick, old_now_score=1940, now_score=1900)))

    def test_signed_score(self):
        self.assertEqual(S.signed_score(-9930), "−9,930")
        self.assertEqual(S.signed_score(25), "25")
        self.assertEqual(S.signed_score(0), "0")


class Queue(unittest.TestCase):
    def test_one_word_for_downloads_moving(self):
        by = {"stalled": [{"category": "stalled"}]}
        h = S.queue_summary_html({"normal": [{}, {}]}, by, None, False, False)
        self.assertIn("downloading normally", h)
        self.assertNotIn("moving normally", h)

    def test_the_filters_fold_on_a_phone(self):
        h = S.queue_filter_fold({}, "<form class=filters></form>")
        self.assertIn("<input type=checkbox id=qflt class=qflt aria-label='Show the filters'>", h)
        self.assertIn("Filter <span class=mut>(All)</span>", h)
        h = S.queue_filter_fold({"proto": "usenet", "lib": "radarr", "q": "<x>"}, "")
        self.assertIn("aria-label='Show the filters' checked>", h)            # open while a filter is on
        self.assertIn("(Usenet · radarr · “&lt;x&gt;”)", h)
        css = css_file("79-mobile-live.css")
        self.assertIn("input.qflt:not(:checked)~div.qfltw{display:none}", css)
        self.assertIn("ul.glrels{margin:0;padding-left:16px}ul.glrels>li+li{margin-top:8px}", css)

    def test_kept_in_the_client_in_plain_words(self):
        self.assertEqual(S.keep_in_client_words(
            "its files aren't readable here, so a hardlinked cross-seed can't be ruled out"),
            "can't check whether another torrent shares its files (its files aren't readable here)")
        self.assertEqual(S.keep_in_client_words("private tracker"), "private tracker")
        self.assertEqual(S.qb_state_words("metaDL"), "fetching its metadata")

    def test_recent_strikes_name_the_release_and_a_count_past_its_limit(self):
        now = datetime.datetime.now().timestamp()
        rows = [{"title": "Winchester", "instance": "radarr", "category": "stalled", "strikes": 7, "strikes_need": 3,
                 "release": f"Winchester.2018.1080p.BluRay.x264-GRP{k}", "waiting": "", "strike_log": [[now, "stalled", 7]]}
                for k in range(2)]
        h = S.render_strike_recent({"at": "2026-12-21T15:00:00", "rows": rows}, "report only")
        self.assertIn("-GRP0</span>", h)
        self.assertIn("-GRP1</span>", h)
        self.assertIn("7 <span class=mut>(limit 3)</span><br><span class='mut small'>never: removing this kind is off", h)


class UpgradeSearch(unittest.TestCase):
    def test_the_bar_counts_titles_this_round(self):
        h = S.sweep_progress_html({"targets": 5025, "done": 396, "remaining": 4629}, eta=False)
        self.assertIn("396 of 5,025 titles searched this round · 4,629 remaining", h)

    def test_a_check_that_isnt_waiting_is_marked_for_a_short_line(self):
        gs = [{"guard": "queue", "state": "ok", "detail": "8 downloads in the queues (limit 25)"},
              {"guard": "indexers", "state": "wait", "detail": "3 of 5 indexers unavailable"}]
        h = S.render_safety(gs, {})
        self.assertIn("<tr class=gok><td>queue</td>", h)
        self.assertIn("<tr><td>indexers</td>", h)
        self.assertIn("#safety table.cards tr.gok{display:flex", S.CSS)

    def test_the_load_report_line_has_a_thousands_comma(self):
        with open(os.path.join(ROOT, "arrtool_parts", "page_reads.py")) as fh:
            self.assertIn("for v in out['instances'].values()):,} RSS calls/day", fh.read())
        # the Tasks finding still reads the line with the comma in it
        self.assertEqual(S.report_findings("load-report", "LOAD REPORT: 6,696 RSS calls/day; 2 idle libraries"),
                         S.report_findings("load-report", "LOAD REPORT: 512 RSS calls/day; 2 idle libraries"))


class LatestImports(unittest.TestCase):
    def test_legend_name_and_same_size(self):
        rows = [{"title": "The Hawk", "instance": "binhex-sonarr-bravo", "date": "2026-12-21T04:00:00",
                 "size_gb": 1.2, "size_delta_gb": -0.01, "codec": "x264", "score": 1840, "score_delta": 90},
                {"title": "Below Deck", "instance": "binhex-sonarr-bravo", "date": "2026-12-21T03:00:00",
                 "size_gb": 1.2, "size_delta_gb": 0.01, "codec": "x264", "score": 1840, "score_delta": 90}]
        h = S.render_recent_upgrades(rows)
        self.assertEqual(h.count("<span class=mut>(same size)</span>"), 2)
        self.assertIn("<span class=nw>binhex-sonarr-bravo</span>", h)
        self.assertIn("<span class=sbkey><span class=ln>The bar beside a size", h)
        self.assertIn("#recent:has(table.cards) span.sbkey{display:none}", S.CSS)


class LadderWords(unittest.TestCase):
    def test_own_format_names_where_it_is_kept(self):
        self.assertEqual(S.ORGANIZE_OWN_ADD_FROM["kept"], "yours, kept scoring")  # Keep/Stop scoring live on the Ladder
        with open(os.path.join(ROOT, "service_parts", "24_ladder_editor.py")) as fh:
            src = fh.read()
        self.assertIn("(f\" ({when_text(fl['at'])})\" if fl.get(\"at\") else \"\")", src)
        self.assertNotRegex(src, re.escape("(f\" ({_e(fl['at'])})\""))


if __name__ == "__main__":
    unittest.main()
