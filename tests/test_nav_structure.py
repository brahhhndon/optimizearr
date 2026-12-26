"""Navigation after the UX review: Changes to apply at the top level, Activity log and Arr settings backups under System,
Help in the header only, Settings' tab row and Libraries tab, Setup in the sidebar with its progress, a Naming hub,
Explain a release in the sidebar, address aliases, a title page's way back, Weekly's week pager, Wanted's default,
and Status' Needs you box with a setup banner the owner can hide"""
import copy, datetime, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_access_and_bundle as AB  # noqa: E402


class Sidebar(unittest.TestCase):
    def test_changes_to_apply_is_top_level(self):
        self.assertIn(("/changes", "Changes to apply"), S.NAV_MAIN)
        self.assertNotIn("/activity", [u for u, _ in S.NAV_MAIN])
        nav = S.nav_html("/changes", 0, {"/changes": (2, "warn")})
        self.assertIn("<a href='/changes' aria-current=page>Changes to apply <span class='n warn' title='2 changes "
                      "staged, not applied yet'><span aria-hidden=true>2</span>", nav)

    def test_system_hub_and_help(self):
        tabs = S.hub_tabs("Logs")
        self.assertEqual(re.findall(r"href='([^']+)'", tabs), ["/system/tasks", "/system/logs", "/system/about"])
        self.assertEqual(S.hub_tabs("Activity log"), "")                  # its own sidebar link now
        self.assertIn(("/activity", "Activity log"), S.NAV)
        # the snapshots before Apply are Changes' second tab
        self.assertIn("<a href='/backups' aria-current=page>Undo an apply</a>", S.hub_tabs("Undo an apply"))
        self.assertEqual(re.findall(r"href='([^']+)'", S.hub_tabs("Changes")), ["/changes", "/backups", "/undo"])
        self.assertEqual(S.hub_tabs("Help"), "")
        self.assertIn("href='/help'", S.HEADER_LINKS)
        # 1.0.7: Queue has one more tab, Strikes
        self.assertEqual(re.findall(r"href='([^']+)'", S.hub_tabs("Queue")), ["/queue", "/queue/strikes"])

    def test_naming_hub_and_upgrades_hub(self):
        self.assertEqual(re.findall(r"href='([^']+)'", S.hub_tabs("Upgrades")), ["/upgrades", "/search"])
        self.assertEqual(re.findall(r"href='([^']+)'", S.hub_tabs("Naming fix")), ["/mismatches", "/naming", "/language"])
        self.assertIn("<a href='/mismatches'>Mis-scored files</a>", S.nav_html())    # the sidebar says the page's name
        self.assertIn(">Upgrade search</a>", S.hub_tabs("Upgrades"))
        self.assertIn("<a href='/search' aria-current=page>", S.hub_tabs("Why not"))   # a Why not answer: its tab
        # Explain a release is a tab of the Ladder (1.1.5); the other guides are one tab, with a second row of their own
        row = ["/ladder", "/ladder?tab=groups", "/ladder?tab=own", "/what-if", "/explain", "/trash"]
        self.assertEqual(re.findall(r"href='([^']+)'", S.hub_tabs("Explain a release")), row)
        d = S.hub_tabs("Dictionarry lists")
        self.assertEqual(re.findall(r"href='([^']+)'", d), row + ["/trash", "/dict", "/templates"])
        self.assertEqual(re.findall(r"href='([^']+)' aria-current=page", d), ["/trash", "/dict"])

    def test_setup_badge(self):
        nav = S.nav_html("/", 0, {"setup": (9, 10)})
        # progress is gray, not amber: it isn't a problem
        self.assertIn("<a href='/setup'>Setup <span class='n mut' title='9 of 10 setup steps done'><span class=ring "
                      "style='--p:90' aria-hidden=true></span>9/10</span></a>",
                      nav)
        # setup progress is not a problem: the closed System group doesn't add it to its badge
        self.assertNotIn("System <span", nav)
        self.assertNotIn("System <span", S.nav_html("/", 0, {"setup": (9, 10), "setup_hidden": True}))
        # a failing job: Tasks and logs gets a red badge, and System adds up exactly what it holds
        nav = S.nav_html("/", 0, {"setup": (9, 10), "/system/tasks": (1, "bad"), "/indexers": (1, "warn")})
        self.assertIn("Tasks and logs <span class='n bad' title='1 job failing'>", nav)
        # 1.0.9 (16): the closed group's hover says which pages its sum adds up
        # owner, 2026-12-19: the red number counts the red badges only, the amber one named after "Also:"
        self.assertIn("System <span class='n bad' title='1 in System to look at: 1 job failing. Also: 1 indexer to look "
                      "at'>", nav)
        done = S.nav_html("/", 0, {"setup": (10, 10)})
        self.assertIn("<a href='/setup'>Setup</a>", done)
        self.assertNotIn("9/10", S.nav_html("/", 0, {"setup": ("9'", 10)}))

    def test_off_pages_say_so(self):
        old = S.NAV_OFF_FN
        S.NAV_OFF_FN = lambda: {"/media": "no media server is set up", "/leaving-soon": "Leaving Soon is off"}
        try:
            nav = S.nav_html("/")
        finally:
            S.NAV_OFF_FN = old
        # a small gray word a phone shows too (the full reason is the hover text)
        self.assertIn("Media servers <span class=offw>not set up</span></a>", nav)
        self.assertIn("Leaving Soon <span class=offw>off</span></a>", nav)

    def test_toolbar_skips_what_the_tab_row_shows(self):
        tb = S.toolbar_links("Upgrades")
        self.assertNotIn("/search", tb)
        self.assertNotIn("/why-not", tb)
        self.assertIn("href='/settings?tab=libraries#find'", S.toolbar_links("Apps"))
        self.assertEqual(S.hub_paths("Search"), frozenset({"/upgrades", "/search"}))
        self.assertEqual(S.hub_paths("Status"), frozenset())

    def test_wanted_and_gear_links(self):
        body = S.nav_fill(S.page("Status", ""), "/", 0, {"wanted": "radarr-4k"})
        self.assertIn("<a href='/wanted?lib=radarr-4k'", body)
        self.assertIn("<a href='/settings?tab=libraries' title='Settings' aria-label='Settings'",
                      body)                                     # the gear is named Settings; the href picks the tab
        evil = S.nav_fill(S.page("Status", ""), "/", 0, {"wanted": "x'><b"})
        self.assertIn("<a href='/wanted'", evil)
        self.assertIn("<a href='/settings?tab=libraries' title='Settings'", evil)


class SettingsTabs(unittest.TestCase):
    VIEW = {"instances": {"radarr": "http://radarr:7878"}, "static": True, "ladders": ["standard"],
            "modes": {"radarr": {"mode": "protect", "app": "radarr", "score_profiles": ["HD-1080p"]}},
            "allowed_hosts": ["media.example"]}

    def test_libraries_tab_holds_the_libraries(self):
        lib = S.render_settings([], True, tab="libraries", view=self.VIEW)
        self.assertIn("name='mode_radarr'", lib)
        self.assertIn("<input type=hidden name=tab value=libraries>", lib)
        self.assertIn("<section id=find>", lib)
        self.assertNotIn("name=allowed_hosts", lib)
        gen = S.render_settings([], True, tab="general", view=self.VIEW)
        self.assertIn("name=allowed_hosts", gen)
        self.assertNotIn("name='mode_radarr'", gen)
        self.assertNotIn("<section id=find>", gen)
        self.assertIn("<title>Libraries · Settings · Optimizearr</title>", lib)

    def test_libraries_save_keeps_the_host_names(self):
        cfg = {"service": {"allowed_hosts": ["media.example"]},
               "instances": {"radarr": {"app": "radarr", "mode": "protect", "url": "http://radarr:7878"}},
               "ladders": {"standard": []}}
        mutate, _ = S.config_mutation({"section": "general", "tab": "libraries", "mode_radarr": "tiered:standard",
                                       "url_radarr": "http://radarr:7878"}, cfg)
        c = copy.deepcopy(cfg)
        mutate(c)
        self.assertEqual(c["service"]["allowed_hosts"], ["media.example"])
        self.assertEqual(c["instances"]["radarr"]["mode"], "tiered")
        mutate, _ = S.config_mutation({"section": "general", "allowed_hosts": ""}, cfg)
        c = copy.deepcopy(cfg)
        mutate(c)
        self.assertNotIn("allowed_hosts", c.get("service") or {})     # General's own form still clears them

    def test_setup_steps_link_their_pages(self):
        st = {"checklist": [["page password", True, ""], ["config edited", False, "x"]], "jobs": {}}
        html = S.render_setup(st)
        self.assertIn("<a href='/settings?tab=login'>Set a page password</a>", html)
        self.assertIn("<a href='/settings?tab=libraries'>Tell it about your libraries</a>", html)
        self.assertEqual(set(S.SETUP_STEP_PAGE), set(S.SETUP_STEPS))


class TitleBack(unittest.TestCase):
    def test_from_and_referer(self):
        self.assertEqual(S.title_back("fix"), ("/fix", "To fix"))
        self.assertIsNone(S.title_back("fix\n"))
        self.assertIsNone(S.title_back("nope"))
        self.assertEqual(S.title_back(None, "http://h:8484/fix?area=queue&lib=radarr", "h:8484"),
                         ("/fix?area=queue&lib=radarr", "To fix"))
        self.assertEqual(S.title_back(None, "http://h:8484/fix?x='><script>", "h:8484"), ("/fix", "To fix"))
        self.assertIsNone(S.title_back(None, "http://evil.example/fix", "h:8484"))
        self.assertIsNone(S.title_back(None, "http://h:8484/settings", "h:8484"))

    def test_rendered(self):
        res = {"instance": "radarr", "id": 7, "app": "radarr", "title": "Heat", "year": 1995}
        html = S.render_title(res, came=("/fix?area=queue", "To fix"))
        # the library by name, its disk use on Storage said as such (no dead "Library" word)
        self.assertIn("<p class=crumb><a href='/fix?area=queue'>‹ To fix</a> · <span class=mut>radarr (<a "
                      "href='/storage?lib=radarr' title='radarr on Storage'>disk use →</a>) › Heat (1995)</span></p>",
                      html)
        self.assertIn("<p class=crumb><span class=mut>radarr (<a href='/storage?lib=", S.render_title(res))
        self.assertNotIn("Library ›", html)


class Weekly(unittest.TestCase):
    def test_pager_and_tabs(self):
        self.assertIn("href='/report/weekly?weeks_ago=1'>‹ the week before", S.weekly_pager(0))
        self.assertNotIn("this week", S.weekly_pager(0))
        self.assertIn("href='/report/weekly'>this week ›", S.weekly_pager(1))
        self.assertIn("weeks_ago=2'>the week after", S.weekly_pager(3))
        # with the week known, each link names its dates
        self.assertIn("weeks_ago=1'>‹ Nov 30 – Dec 6</a>", S.weekly_pager(0, "2026-W50"))
        self.assertIn("href='/report/weekly'>Dec 14–20 ›", S.weekly_pager(1, "2026-W50"))
        self.assertEqual(S.week_label("2026-W50"), "Dec 7–13")
        self.assertEqual(S.week_label("2026-W01"), "Dec 29 – Jan 4")
        self.assertEqual(S.week_label("nope"), "nope")
        self.assertNotIn("weeks_ago=13", S.weekly_pager(12))
        self.assertTrue(S.WEEKS_AGO_RX.match("12"))
        self.assertIsNone(S.WEEKS_AGO_RX.match("13"))
        self.assertIsNone(S.WEEKS_AGO_RX.match("0"))
        html = S.render_weekly({"week": "2026-W40", "headline": "", "libraries": {}, "past": True}, 2)
        self.assertIn("aria-label='Trends pages'", html)                 # the Trends tab row stays
        self.assertIn("<h1>Week of Sep 28 – Oct 4</h1>", html)
        self.assertIn("<title>Week of Sep 28 – Oct 4 · Optimizearr</title>", html)
        self.assertIn(">‹ Sep 21–27</a>", html)
        self.assertIn(">Oct 5–11 ›</a>", html)
        self.assertNotIn("What the robots did", html)


class Pages(AB.PageBase):
    def test_aliases_redirect(self):
        self.start()
        ck = self.set_password()
        for alias, to in (("/fleet", "/apps"), ("/scorecard", "/indexers"), ("/activity-log", "/activity"),
                          ("/plex", "/media?server=plex")):
            code, _, h = self.req("GET", alias, self.html(ck))
            self.assertEqual((code, h.get("Location")), (301, to), alias)
        for page in ("/apps", "/indexers", "/media", "/media?server=plex", "/media?server=emby", "/profiles/lidarr"):
            self.assertEqual(self.req("GET", page, self.html(ck))[0], 200, page)
        code, _, h = self.req("GET", "/history?kind=write", self.html(ck))
        self.assertEqual(h.get("Location"), "/activity?kind=write")

    def test_status_needs_you_and_hiding_the_setup_banner(self):
        self.start()
        ck = self.set_password()
        body = self.req("GET", "/", self.html(ck))[1].decode()
        self.assertIn("<section class='needs hero ", body)
        self.assertIn("<p class=verdict", body)
        self.assertIn("<b>Next step:</b>", body)
        self.assertIn(f"action='{S.SETUP_HIDE_POST}'", body)
        code, _, h = self.req("POST", S.SETUP_HIDE_POST, self.html(ck), {})
        self.assertEqual(code, 303)
        self.assertRegex(h.get("Location"), r"^/\?msg=[0-9a-f]{12}#msg\Z")         # says it, and where Setup still is
        self.assertIn("Setup banner hidden. Setup is still under System → Setup.",
                      self.req("GET", h.get("Location").split("#")[0], self.html(ck))[1].decode())
        body = self.req("GET", "/", self.html(ck))[1].decode()
        self.assertNotIn(f"action='{S.SETUP_HIDE_POST}'", body)
        with open(os.path.join(self.svc.state_dir, S.SETUP_HIDE_FILE)) as fh:
            hidden = json.load(fh)["hidden_at"]
        with open(os.path.join(self.svc.state_dir, S.SETUP_HIDE_FILE), "w") as fh:
            json.dump({"hidden_at": [hidden[0] - 1, hidden[1]]}, fh)     # the progress moved: it shows again
        self.assertIn(f"action='{S.SETUP_HIDE_POST}'", self.req("GET", "/", self.html(ck))[1].decode())
        # cross-origin: refused like every other POST
        self.assertEqual(self.req("POST", S.SETUP_HIDE_POST, {"Accept": "text/html", "Cookie": ck["Cookie"],
                                                              "Origin": "http://evil.example"}, {})[0], 403)

    def test_settings_tabs_and_sidebar_setup(self):
        self.start()
        ck = self.set_password()
        self.req("GET", "/", self.html(ck))                     # Status builds the setup progress
        body = self.req("GET", "/settings?tab=libraries", self.html(ck))[1].decode()
        self.assertIn("<a href='/settings?tab=libraries' aria-current=page>Libraries</a>", body)
        self.assertRegex(body, r"<a href='/setup'>Setup <span class='n mut' title='\d+ of \d+ setup steps done'>")


if __name__ == "__main__":
    unittest.main()
