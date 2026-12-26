"""The site map (batch 10): about 20 sidebar links, hubs with tabs, one copy of each subject, and every old address
still working (a redirect or an alias, with its query), so bookmarks and the fix links in messages keep landing.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_access_and_bundle as AB  # noqa: E402

# every page address the sidebar or a tab row had before the site map, with the query forms they were linked with
OLD_ROUTES = (
    "/", "/fix", "/fix/review?area=queue", "/queue", "/changes", "/backups", "/wanted", "/upgrades", "/search", "/why-not",
    "/mismatches", "/naming", "/storage", "/trends", "/report/weekly", "/tiers", "/tiers?lib=radarr", "/tiers?q=QxR", "/tiers?sug=all",
    "/tiers?at=legacy", "/tiers/organize", "/preferences", "/preferences?lib=radarr", "/styles", "/what-if", "/explain", "/trash",
    "/dict", "/profiles", "/templates", "/plex", "/media", "/leaving-soon", "/setup", "/wizard", "/fleet",
    "/scorecard", "/system/tasks", "/system/logs", "/system/about", "/activity", "/activity-log", "/history",
    "/help", "/settings",
    "/fleet?msg=0123456789ab", "/scorecard?sort=grabs&dir=desc", "/history?kind=write", "/activity-log?kind=undo",
    "/plex?msg=0123456789ab",
    "/settings?tab=keys", "/settings?tab=login", "/settings?tab=libraries", "/settings?tab=schedule",
    "/settings?tab=notifications", "/settings?tab=integrations", "/settings?tab=general", "/settings?tab=backups",
    "/settings?tab=backups&diff=instances-20261201-010101.json",
    "/settings?tab=integrations&open=queue_clean", "/settings?tab=integrations&open=leaving_soon",
    "/settings?tab=integrations&open=plex", "/settings?tab=keys#webhooks",
)


def _path(u):
    return u.split("#", 1)[0]


class Sidebar(unittest.TestCase):
    def test_about_twenty_links_in_the_site_maps_groups(self):
        self.assertEqual(len(S.NAV), 20)       # 1.1.5: Ranks went into the Ladder, Preferences became Styles
        self.assertEqual([u for u, _ in S.NAV_MAIN], ["/", "/fix", "/queue", "/changes"])
        groups = {g: [u for u, _ in links] for g, links in S.NAV_MORE}
        self.assertEqual(groups, {
            "Library": ["/wanted", "/upgrades", "/mismatches", "/storage", "/trends"],
            "Ranks and profiles": ["/ladder", "/styles/about", "/profiles"],
            "Media server": ["/media", "/leaving-soon"],
            "System": ["/setup", "/apps", "/indexers", "/system/tasks", "/activity"]})
        self.assertEqual(S.NAV_END, (("/settings", "Settings"),))

    def test_hubs_and_their_tabs(self):
        tabs = {hub: [u for u, _ in t] for hub, _, t in S.HUB_TABS}
        self.assertEqual(tabs["/changes"], ["/changes", "/backups", "/undo"])
        self.assertEqual(tabs["/upgrades"], ["/upgrades", "/search"])
        self.assertEqual(tabs["/mismatches"], ["/mismatches", "/naming", "/language"])
        self.assertEqual(tabs["/trends"], ["/trends", "/report/weekly"])
        self.assertEqual(tabs["/ladder"], ["/ladder", "/ladder?tab=groups", "/ladder?tab=own", "/what-if", "/explain",
                                           "/trash"])
        self.assertEqual([u for u, _ in S.SUB_TABS["/trash"][1]], ["/trash", "/dict", "/templates"])
        self.assertEqual(tabs["/styles/about"], ["/styles/about", "/styles"])
        self.assertEqual(tabs["/profiles"], ["/profiles", "/profiles/lidarr"])
        self.assertEqual(tabs["/media"], ["/media?server=plex", "/media?server=jellyfin", "/media?server=emby"])
        self.assertEqual(tabs["/setup"], ["/setup", "/wizard", "/setup/recommended"])
        self.assertEqual(tabs["/system/tasks"], ["/system/tasks", "/system/logs", "/system/about"])
        # an off-sidebar page marks its parent
        self.assertIn("<a href='/fix' aria-current=page>", S.nav_html("/fix/review"))
        self.assertIn("<a href='/changes' aria-current=page>", S.nav_html("/backups"))
        self.assertIn("<a href='/changes' aria-current=page>", S.nav_html("/undo"))
        self.assertIn("<a href='/upgrades' aria-current=page>", S.nav_html("/search"))
        for u in ("/what-if", "/explain", "/trash", "/dict", "/templates"):
            self.assertIn("<a href='/ladder' aria-current=page>", S.nav_html(u), u)
        self.assertIn("<a href='/styles/about' aria-current=page>", S.nav_html("/styles"))

    def test_settings_tabs(self):
        self.assertIn(("rules", "Rules"), S.SETTINGS_TABS)
        self.assertNotIn("backups", dict(S.SETTINGS_TABS))
        self.assertEqual(S.settings_moved({"tab": "backups"}), "/settings?tab=general#config-backups")
        self.assertEqual(S.settings_moved({"tab": "backups", "diff": "instances-1.json"}),
                         "/settings?tab=general&diff=instances-1.json#diff")
        self.assertEqual(S.settings_moved({"tab": "integrations", "open": "queue_clean"}),
                         "/settings?tab=rules&open=queue_clean#int-queue_clean")
        self.assertIsNone(S.settings_moved({"tab": "integrations", "open": "plex"}))
        self.assertIsNone(S.settings_moved({"tab": "general"}))
        # a value that isn't plain is dropped, never put in the Location
        self.assertEqual(S.settings_moved({"tab": "backups", "msg": "a\r\nSet-Cookie: x"}),
                         "/settings?tab=general#config-backups")


class Summary(unittest.TestCase):
    def test_status_is_a_summary(self):
        # 1.1.2: a real wait (the service clears waiting_on when the search runs again): its reason and its check
        st = {"jobs": {}, "sweep": {"state": "waiting", "reason": "parity: parity check is running",
                                    "waiting_on": "parity"}, "guards": [], "disk": [
            {"location": "radarr root folder", "free_bytes": 1e12, "total_bytes": 2e12}]}
        h = S.render(st)
        for gone in ("id=sweep", "id=disk", "id=audit", ">Stop upgrade search</button>"):
            self.assertNotIn(gone, h)
        self.assertIn("href='/search#safety'", h)                            # waiting: one line to its checks
        self.assertEqual(S.RECENT_UPGRADES_SHOWN, 5)                       # 1.0.8 B27: five, not three

    def test_upgrade_search_is_one_page(self):
        st = {"jobs": {}, "sweep": {"state": "running"}, "guards": []}
        h = S.render_search({"at": "x"}, st=st, activity={"days": 30, "libraries": {
            "radarr": {"searches": 4, "grabbed": 1, "remaining": 2}}})
        for part in ("id=sweep", "id=safety", "id=why-not", "id=searches-30d", "action='/why-not'"):
            self.assertIn(part, h)
        self.assertLess(h.index("id=sweep"), h.index("id=why-not"))
        self.assertLess(h.index("id=why-not"), h.index("id=searches-30d"))

    def test_undo_an_apply_and_the_undo_filter(self):
        h = S.render_backups([], arr_backups="<section id=arr-backups></section>")
        # 1.1.2 (R13-F4): the tab's own name, the hub a crumb before it, as every tabbed page
        self.assertIn("<span class=hubc>Changes to apply<span class=crsep aria-hidden=true> › </span><span class=sr>: "
                      "</span></span>Undo an apply</h1>", h)
        self.assertIn("id=arr-backups", h)
        # 1.1.2 (decision 13): All undos goes to the one Undo list
        self.assertIn("href='/undo'", h)
        self.assertIn(("undo", "Undo"), S.HISTORY_KINDS)


class OldAddresses(AB.PageBase):
    def get(self, ck, u, hops=0):
        code, body, h = self.req("GET", _path(u), self.html(ck))
        if code in (301, 302, 303) and hops < 3:
            loc = h.get("Location") or ""
            self.assertTrue(loc.startswith("/") and not loc.startswith("//"), (u, loc))
            return self.get(ck, loc, hops + 1)
        return code, body.decode("utf-8", "replace")

    def test_every_old_route_lands_on_a_page(self):
        self.start()
        ck = self.set_password()
        for u in OLD_ROUTES:
            code, body = self.get(ck, u)
            self.assertEqual(code, 200, u)
            self.assertIn("<main", body, u)

    def test_every_whitelisted_fix_link_lands_on_a_page(self):
        self.start()
        ck = self.set_password()
        links = set()
        links |= {v[1] for v in S.ALERT_FIX.values()}
        links |= {v[0] for v in S.FLASH_FIXES.values()}
        links |= {u for u in S.FIX_GO if u not in ("/title",)}
        links |= set(S.SETUP_STEP_PAGE.values())
        links |= {v[0] for v in S.NOT_FOUND_GUESS.values()}
        links |= {u for tools in S.PAGE_TOOLS.values() for u, *_ in tools}
        links |= {u for _, _, tabs in S.HUB_TABS for u, _ in tabs} | {u for u, *_ in S.hub_pages()}
        links |= {u for u, _ in S.NAV} | set(S.PAGE_PATH.values()) | {v[0] for v in S.TITLE_FROM.values()}
        links |= set(S.PAGE_ALIASES)
        for card in S.ERROR_APP_CARD.values():
            links.add(f"/settings?tab=integrations&open={card}#int-{card}")
        tabs = set(dict(S.SETTINGS_TABS))
        only_sometimes = {"/apps#unreachable"}           # the anchor is there only while an app is down
        for u in sorted(links):
            self.assertTrue(u.startswith("/"), u)
            code, body = self.get(ck, u)
            self.assertEqual(code, 200, u)
            # an unknown tab= or view= falls back to a default page with 200: check the link names a real one
            sp = urllib.parse.urlsplit(u)
            q = dict(urllib.parse.parse_qsl(sp.query))
            if sp.path == "/settings" and q.get("tab"):
                self.assertIn(q["tab"], tabs, u)
            for k in ("view", "area", "kind", "server", "tab"):
                if q.get(k):
                    self.assertIn(q[k], body, f"{u}: {k}={q[k]} is not on the page it lands on")
            if sp.fragment and u not in only_sometimes:
                self.assertRegex(body, r"id=['\"]?%s['\"\s>]" % re.escape(sp.fragment), u)

    def test_redirects_keep_the_query(self):
        self.start()
        ck = self.set_password()
        for old, to in (("/fleet?msg=0123456789ab", "/apps?msg=0123456789ab"),
                        ("/scorecard?sort=grabs&dir=desc", "/indexers?sort=grabs&dir=desc"),
                        ("/history?kind=write", "/activity?kind=write"),
                        ("/plex", "/media?server=plex"),
                        ("/why-not", "/search#why-not"),
                        ("/settings?tab=integrations&open=leaving_soon",
                         "/settings?tab=rules&open=leaving_soon#int-leaving_soon")):
            code, _, h = self.req("GET", old, self.html(ck))
            self.assertIn(code, (301, 302, 303), old)
            got = urllib.parse.urlsplit(h.get("Location"))
            want = urllib.parse.urlsplit(to)
            self.assertEqual((got.path, sorted(urllib.parse.parse_qsl(got.query)), got.fragment),
                             (want.path, sorted(urllib.parse.parse_qsl(want.query)), want.fragment), old)

    def test_no_post_route_changed_path(self):
        # the page's POSTs keep their paths: a form saved in a browser tab before the update still posts
        for name, p in (("ACT_POST", "/act"), ("UNDO_POST", "/undo/run"), ("RESTORE_POST", "/backups/restore"),
                        ("CONFIG_POST", "/settings/config"), ("ROLLBACK_POST", "/settings/rollback"),
                        ("WEBHOOK_POST", "/settings/webhook"), ("BULK_POST", "/changes/overlay-bulk"),
                        ("APPLY_POST", "/changes/apply"), ("LS_DELETE_POST", "/leaving-soon/delete"),
                        ("SETUP_HIDE_POST", "/status/hide-setup"), ("WIZARD_POST", "/wizard")):
            self.assertEqual(getattr(S, name), p, name)
        src = _testenv.service_source()
        for p in ("/jobs/run", "/api/stop-sweep"):
            self.assertIn(f'"{p}"', src, p)


if __name__ == "__main__":
    unittest.main()
