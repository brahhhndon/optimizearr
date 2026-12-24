"""Status says each thing once, and the sidebar, tabs and headings use the same words: the
verdict line and its chips, tiles that don't stretch, Setup on one line, the short Recent upgrades, the folded safety
checks, the audit's age, the About chip, page headings, toolbars and the header. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def status(**kw):
    st = {"jobs": {}, "sweep": {"enabled": True, "state": "running", "reason": "", "searches": [],
                                "stop_requested": False, "waiting_on": None, "waiting_since": None},
          "guards": [], "audit": None, "groups": None, "versions": {"tool": "1.0.0", "data_version": "x"},
          "to_fix": {}, "pending_changes": 0}
    st.update(kw)
    return st


class Verdict(unittest.TestCase):
    def test_all_good(self):
        h = S.needs_you_html(status(sweep_day={"grabs": 5, "searches": 40}, strip={"saved_gb_30d": 350.8}))
        self.assertIn("<section class='needs hero ok allclear' role=status><svg class=ac", h)      # S3
        self.assertIn("<div class=hmain><p class=verdict><b>All good.</b>", h)
        self.assertIn("5 grabs in 24 h · 350.8 GB saved in 30 days", h)
        self.assertNotIn("class=chips", h)
        self.assertIn("Nothing is waiting for you.", S.needs_you_html(status()))

    def test_one_ordered_list(self):
        # Problems (the sidebar badge's number), then To decide (To fix's
        # Suggestions and Storage ideas, the same counts), then one Plan and apply step
        h = S.needs_you_html(status(to_fix={"queue": 2, "misscored": 1, "newgroups": 2, "hdr": 3}, pending_changes=1))
        self.assertIn("<section class='needs hero warn haslist'>", h)
        # 1.1.2 (decision 6): one line of counts, each a link; to decide counts lists (newgroups, hdr)
        self.assertIn("<b><a class=vlk href='/fix?tab=problems'><span class=nw><em>3</em> problems</span></a></b> "
                      "<span class=vsub><span class=nw><span class=vdot>· </span><a class=vlk "
                      "href='/fix?tab=suggestions#to-decide'>2 lists to decide</a></span> <span class=nw><span class=vdot>· "
                      "</span><a class=vlk href='/changes#plan'>1 change staged</a></span>", h)
        self.assertNotIn("Nothing is broken", h)                     # only when Problems is 0
        self.assertNotIn("<a href='/fix?area=queue'>Downloads that need you</a>", h)
        self.assertNotIn("<a href='/fix?tab=suggestions'>Suggestions</a>", h)
        # review 7 (2): To fix's own order (fix_area_rank): the lists that wait on a decision first, then by count
        # problems first, the staged changes last, named for what they do (never "press Apply" for a caretaker)
        self.assertLess(h.index("problems"), h.index("to decide"))
        self.assertLess(h.index("to decide"), h.index("Plan and apply"))
        ideas = S.needs_you_html(status(to_fix={"hdr": 3}))
        self.assertIn("<span class=nw><em>1</em> list to decide</span></a></b> <span class=vsub>Nothing is broken.", ideas)
        self.assertIn("<li class=th>Next step</li>", h)                   # 1.1.2: the problems are To fix's list
        one = S.needs_you_html(status(pending_changes=1))
        self.assertIn("<section class='needs hero info haslist'>", one)
        self.assertIn("<b><span class=nw><em>1 change</em> staged</span></b>", one)
        self.assertNotIn("All good", one)
        self.assertNotIn("class=gauge", one)                          # no x265 share known: no gauge

    def test_the_x265_share_is_a_tile(self):
        # 1.0.8 (F4): the share is a tile like the others, not the hero's gauge; said once
        h = S.needs_you_html(status(pending_changes=1, strip={"x265_pct": 75.0}))
        self.assertNotIn("x265 share", h)
        self.assertNotIn("class='gauge", h)
        self.assertEqual(S.status_tiles(status(strip={"x265_pct": 75.0})).count("<span>x265 share</span><b>75%</b>"), 1)

    def test_said_once(self):
        st = status(to_fix={"queue": 2}, pending_changes=2, strip={"queue_needs_you": 2})
        page = S.render(st)
        tiles = S.status_tiles(st)
        for gone in (">Problems<", ">Changes to apply<", ">Downloads waiting<"):
            self.assertNotIn(gone, tiles)
        self.assertNotIn("<section class=bad>", page)                      # the old problems strip
        self.assertNotIn("Unknown release groups", page)                   # a chip now, on To fix
        self.assertEqual(page.count("class='needs hero"), 1)


class Tiles(unittest.TestCase):
    def test_apps_warning_is_short_with_the_message_on_hover(self):
        msg = "Propers and Repacks is 'preferAndUpgrade' while a Repack/Proper format carries a score"
        st = status(fleet={"rows": [{"instance": "sonarr-anime", "health_errors": [], "danger": 0, "warn": 1,
                                     "warn_msgs": [msg]}], "unreachable": []})
        h = S.status_tiles(st).replace("\xa0", " ")  # no-break spaces in a tile line (review 3, A2) read as spaces
        self.assertIn("<span>sonarr-anime: 1 warning</span>", h)
        self.assertIn(S._e('sonarr-anime: ' + msg) + "'", h)                    # the message is the hover text
        # two lines at most, never the whole row stretched; six tiles fit a laptop row; the value takes its color
        self.assertIn("a.tile span:last-child{display:-webkit-box;-webkit-line-clamp:2", S.CSS)
        self.assertIn("minmax(170px,1fr)", S.CSS)
        self.assertIn("a.tile.ok b{color:var(--ok)}", S.CSS)

    def test_stop_requested_says_stopping(self):
        st = status()
        st["sweep"]["stop_requested"] = True
        self.assertIn("<b>stopping</b><span>after this batch</span>", S.status_tiles(st))
        page = S.render_search(None, st=st)                                  # its own page: Upgrade search
        # E33: the restart is said first, then how to keep it off
        self.assertIn("Stop requested. The upgrade search starts again after the next nightly config check passes.", page)
        self.assertIn("To keep it off: <a href='/settings?tab=schedule&amp;open=sweep#job-sweep'>Schedule</a>", page)
        self.assertIn("<span class='pill p-find'>stopping</span>", page)


class Sections(unittest.TestCase):
    def test_setup_is_one_line_with_hide(self):
        page = S.render(status(checklist=[("page password", True), ("config edited", False)]))
        # the next step's own page, and Setup beside it
        # the hero's Next step line says it once; Hide sits on that line (no separate setup banner)
        self.assertIn("<div class=nsrow><p class=nextstep><b>Next step:</b> <a href='/settings?tab=libraries'>Tell "
                      "it about your libraries →</a>", page)
        self.assertIn("(Setup: 1 of 2 done)", page)
        self.assertIn(f"action='{S.SETUP_HIDE_POST}'><button class=small title='Hidden, it comes back", page)
        self.assertNotIn("setup1", page)
        self.assertEqual(page.count(S.SETUP_HIDE_POST), 1)
        self.assertNotIn("id=sweep", page)                                   # the search's block: /search

    def test_recent_upgrades_shows_five(self):
        rows = [{"title": f"T{i}", "instance": "radarr", "date": "2026-12-04T08:00:00Z", "codec": "x265"}
                for i in range(12)]
        h = S.render_recent_upgrades(rows, "2026-12-04T12:00:00", limit=5)
        self.assertEqual(h.count("<tr>") - 1, 5)
        self.assertIn("<span class=nw>7 more ·</span> <a class=nw href='/upgrades'>All upgrades →</a>", h)
        self.assertIn("<section id=recent>", h)
        self.assertIn("#recent tr:nth-child(n+5){display:none}", S.CSS)      # 3 rows on a phone
        self.assertEqual(S.render_recent_upgrades(rows).count("<tr>") - 1, 12)   # Upgrades-style callers: all

    def test_safety_checks_one_line_when_all_ok(self):
        guards = [{"guard": "cache", "state": "ok", "detail": "41% used"},
                  {"guard": "queue", "state": "ok", "detail": "9/25"}]
        h = S.render_safety(guards, {})
        self.assertIn("<details><summary><b>Safety checks:</b> <span class=ok>Cache OK (41% used) · Queue OK (9/25)"
                      "</span>", h)
        self.assertIn("<th>waits when</th>", h)
        self.assertIn("the cache is filling up", h)
        guards[1]["state"] = "wait"
        h = S.render_safety(guards, {})
        self.assertIn("<h2>Safety checks</h2>", h)
        self.assertNotIn("<details>", h)

    def test_audit_line(self):
        a = {"file": "audit-20261209-040712.md", "libraries": {
            "radarr": {"misscored": 11, "titles": 4, "protected": False},
            "radarr-4k": {"misscored": None, "titles": None, "protected": True}}}
        h = S.render_status_audit(a)
        self.assertNotIn(">audit-20261209", h)                             # its age, the file name on hover
        self.assertIn("<time title='2026-12-09 04:07'>", h)
        self.assertIn("radarr-4k <span class=mut>(Read only: not checked)</span>", h)
        self.assertIn(">11 mis-scored files</a>", h)
        self.assertNotIn("codec mix on Trends", h)                         # it shows on Trends itself
        self.assertIn("No audit yet", S.render_status_audit(None))
        self.assertIn("Run the audit now", S.render_status_audit(None, {"run_now": True}))

    def test_sweep_progress_bar_and_pace(self):
        h = S.sweep_progress_html({"targets": 147, "done": 101, "remaining": 46}, {"searches": 48})
        self.assertIn("<span class=dbar role=img aria-label='69% searched'>", h)
        self.assertIn("about 23 h left at this pace", h)


class Labels(unittest.TestCase):
    def test_headings_match_the_sidebar(self):
        self.assertIn("<h1>Changes to apply</h1>", S.page("Changes", ""))
        self.assertIn("<title>Changes to apply · Optimizearr</title>", S.page("Changes", ""))
        self.assertIn("<h1>Mis-scored files</h1>", S.page("Mismatches", ""))
        # 1.1.2 (R13-F4): a hub's tab page is headed by the tab's own name, its hub a small crumb before it
        self.assertIn("<h1><span class=hubc>Ladder<span class=crsep aria-hidden=true> › </span><span class=sr>: </span>"
                      "</span>TRaSH compare</h1>", S.page("TRaSH lists", ""))
        self.assertIn("<title>TRaSH compare · Ladder · Optimizearr</title>", S.page("TRaSH lists", ""))
        self.assertIn("</span>Upgrade search</h1>", S.page("Search", ""))
        self.assertIn(">Weekly report</a>", S.hub_tabs("Trends"))
        self.assertIn("aria-label='Tasks and logs pages'", S.hub_tabs("Tasks"))
        self.assertIn("<a href='/system/tasks'>Tasks and logs</a>", S.nav_html())
        homes = [u for _, _, tabs in S.HUB_TABS for u, _ in tabs if u == "/explain"]
        self.assertEqual(homes, ["/explain"])                                # one home: a tab of Ranks
        self.assertNotIn("/explain", {u for u, _ in S.NAV})

    def test_about_chip_sits_by_the_heading(self):
        p = S.page("To fix", "")
        self.assertRegex(p, r"<div class=toolbar><h1>To fix</h1><details class=intro><summary><b>About this page"
                            r"</b></summary><div class=aboutp><p class=lead>")
        self.assertNotIn("class=intro", S.page("About", ""))
        self.assertNotIn("class=intro", S.page("Help", ""))
        self.assertIn("class=intro", S.page("Naming fix", ""))

    def test_header_footer_and_toolbars(self):
        p = S.page("Status", "")
        self.assertNotIn("href='/system/tasks' title='Tasks'", p)          # Tasks is in the sidebar
        self.assertIn("placeholder='Jump to a page or title'", p)
        self.assertIn(f"<span class=ver>Optimizearr {S.arrtool.VERSION} · <a href='/system/about'>About</a>", p)
        self.assertIn("href='/activity?kind=overnight'", p)
        self.assertNotIn("Settings", S.PAGE_TOOLS)
        self.assertIn(".toolbar .tb form.tba>button{color:var(--link)}", S.CSS)
        self.assertIn("min-width:72px", S.CSS)
        self.assertIn("clock", S.UI_ICONS)

    def test_sweep_pill_is_still_and_opens_its_section(self):
        h = S.running_html("upgrade search")
        self.assertIn("href='/search#sweep'", h)
        self.assertNotIn("runbar", h)
        self.assertIn("runbar", S.running_html("verify"))

    def test_to_fix_empty_tabs_say_zero_in_gray(self):
        # 1.1.2 live review core-15: the bar never gains or loses a tab; an empty one says 0 in gray
        h = S.render_fix([])
        self.assertIn("href='/fix?tab=problems'", h)                       # its all-clear
        self.assertIn("Storage ideas<span class=sr> </span><span class='c zero'>0</span>", h)
        self.assertIn("New<span class=sr> </span><span class='c zero'>0</span>", h)

    def test_find_hides_pages_with_nothing(self):
        h = S.render_find("dune", [], [("Queue", "/queue?q=dune", 0)], {}, ([], 0), audit_at="2026-12-01")
        self.assertNotIn("On other pages", h)
        self.assertNotIn("<h2>To fix", h)
        self.assertIn("<b>dune</b> isn't in the last library audit", h)
        self.assertIn("It&#x27;s not in the queue and nothing on To fix.", h)
        self.assertIn("Why hasn't <b>Dune</b>", h)


class Sidebar(unittest.TestCase):
    def test_labels_stay_on_one_line(self):
        self.assertIn("nav .links a{white-space:nowrap}", S.CSS)
        self.assertIn("nav summary.gp{font-size:14px;font-weight:500}", S.CSS)
        self.assertIn("content:'Close ✕'", S.CSS)                         # the phone menu says Close when open

    def test_apps_badge_counts_warnings(self):
        nav = S.nav_html("/", 0, {"/apps": (2, "warn")})
        self.assertRegex(nav, r"Apps <span class='n warn' title='2 things to look at on Apps'>")


if __name__ == "__main__":
    unittest.main()
