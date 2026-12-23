"""1.0.4 UX, package P25: Apps links, folds and fix confirms.

- 3.16 "details ↓" (and the summary's library links) open the library's fold (?open=…#i-…) and land under the sticky
  header (scroll-padding), the fold highlighted as the target.
- 3.20 "Changed from this page" is always there, with "Nothing changed from this page yet".
- 2.10 a setting changed since the last run is a neutral "new" pill, not amber.
- 3.18 Download clients: "Open qBittorrent ↗" where its address is known; whether the client's buttons are on or off,
  with a link to its card.
- 3.19 a library answering with an error of its own: "Open <name>'s logs ↗" (the config's url, else the address the
  app check tried it at) and Check again, which comes back to Apps.
- 3.26 (+ext) one ext_link helper: the matrix cells, Help's README and docs, the Apprise link, About's issue links.
- 3.F37 4K coverage titles link their title pages, "and N more", thousands separators.
- 3.F38 Lidarr's Allowed Hosts entry links the app like the others (other_arr_read keeps the app's address).
- 7.20 archived copies: "answers · nothing to do" and one line on how a copy becomes archived.
- 7.F14 the Prowlarr section never shows the container's name as a label.
- 7.27 the fix confirm's column is "where in the app" and its button repeats the action."""
import http.client
import json
import os
import re
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "radarr-4k": {"app": "radarr", "mode": "protect"}}


def rep_with(**kw):
    r = {"at": "2026-12-01T10:00:00", "instances": {
        "radarr": {"app": "radarr", "version": "5.0", "ui": "http://radarr:7878", "health": [], "findings": [
            {"sev": "warn", "check": "propers", "msg": "Propers and Repacks is preferAndUpgrade"}]},
        "sonarr": {"app": "sonarr", "version": "4.0", "ui": "http://sonarr:8989", "health": [], "findings": []}},
        "drift": [], "prowlarr": None, "unreachable": []}
    r.update(kw)
    return S.clean_report("fleet", r)


class ExtLink(unittest.TestCase):
    """3.26"""

    def test_attributes_and_arrow(self):
        self.assertEqual(S.ext_link("https://example.org/a?b=1&c=2", "Docs"),
                         "<a href='https://example.org/a?b=1&amp;c=2' target=_blank rel='noopener noreferrer'>"
                         "Docs ↗</a>")

    def test_words_escaped_html_kept(self):
        self.assertIn(">&lt;b&gt; ↗</a>", S.ext_link("http://x", "<b>"))
        self.assertIn("><b>x</b> ↗</a>", S.ext_link("http://x", S.Html("<b>x</b>")))

    def test_not_http_is_words_only(self):
        self.assertEqual(S.ext_link("javascript:alert(1)", "x"), "x")
        self.assertEqual(S.ext_link("", "x"), "x")

    def test_matrix_cells_open_a_new_tab(self):
        rep = {"instances": {
            "radarr": {"app": "radarr", "ui": "http://radarr:7878", "matrix": {"rssSyncInterval": 60},
                       "findings": []},
            "radarr-b": {"app": "radarr", "ui": "http://rb:7878", "matrix": {"rssSyncInterval": 15}, "findings": []},
            "radarr-c": {"app": "radarr", "ui": "http://rc:7878", "matrix": {"rssSyncInterval": 15},
                         "findings": []}}}
        h = S.render_matrix(rep)
        links = re.findall(r"<a [^>]*href='http://radarr:7878/[^']*'[^>]*>", h)
        self.assertTrue(links)
        for a in links:
            self.assertIn("target=_blank", a)
            self.assertIn("rel='noopener noreferrer'", a)

    def test_help_apprise_and_about(self):
        h = S.render_help()
        self.assertIn(f"href='{S.REPO_URL}#readme' target=_blank rel='noopener noreferrer'>README ↗</a>", h)
        self.assertIn("target=_blank rel='noopener noreferrer'>docs folder ↗</a>", h)
        about = S.render_about({}, {})
        self.assertIn("Open an issue on GitHub ↗</a>", about)
        self.assertIn("Buy Me a Coffee ↗</a>", about)

    def test_upgrade_search_guide_link(self):
        self.assertIn("/blob/main/docs/upgrade-search.md' target=_blank rel='noopener noreferrer'>"
                      "the upgrade search guide ↗</a>", S.LANE_SHARES_FOLD)

    def test_apprise_link_on_notifications(self):
        st, page = get(DEMO.port, "/settings?tab=notifications")
        self.assertEqual(st, 200)
        self.assertIn("href='https://github.com/caronc/apprise-api' target=_blank rel='noopener noreferrer'>"
                      "Apprise API ↗</a>", page)

    def test_no_same_tab_outside_link_on_apps(self):
        st, page = get(DEMO.port, "/apps")
        for a in re.findall(r"<a [^>]*href='https?://[^>]*>", page):
            self.assertIn("target=_blank", a, a)


class DetailsOpenTheFold(unittest.TestCase):
    """3.16"""

    def test_details_link_carries_open(self):
        h = S.render_fleet(rep_with(), None, LIBS)
        self.assertIn("<a class=nw href='/apps?open=radarr#i-radarr'>", h)      # 1.0.8 C3: the check's name links the fold

    def test_open_lib_opens_a_quiet_fold(self):
        h = S.render_fleet(rep_with(), None, LIBS)
        self.assertIn("<details class=fleetlib id='i-radarr'>", h)            # a warning only: starts closed
        h = S.render_fleet(rep_with(), None, LIBS, open_lib="radarr")
        self.assertIn("<details class=fleetlib id='i-radarr' open>", h)

    def test_fragment_is_encoded(self):
        self.assertEqual(S.fleet_lib_href("radarr-4k"), "/apps?open=radarr-4k#i-radarr-4k")
        self.assertEqual(S.fleet_lib_href("my lib#2"), "/apps?open=my+lib%232#i-my%20lib%232")

    def test_summary_links_open_too(self):
        h = S.fleet_summary_table([("i-radarr", "radarr: 1 warning")], {})
        self.assertIn("href='/apps?open=radarr#i-radarr'", h)

    def test_lands_below_the_sticky_header(self):
        self.assertIn("html{scroll-padding-top:132px}", S.CSS)
        self.assertIn("details.fleetlib:target", S.CSS)

    def test_served_page_opens_it(self):
        st, page = get(DEMO.port, "/apps?open=sonarr-docs")
        self.assertEqual(st, 200)
        self.assertIn("<details class=fleetlib id='i-sonarr-docs' open>", page)
        st, page = get(DEMO.port, "/apps")
        self.assertIn("<details class=fleetlib id='i-sonarr-docs'>", page)
        self.assertIn("href='/apps?open=sonarr-docs#i-sonarr-docs'>", page)


class ChangedFromThisPage(unittest.TestCase):
    """3.20"""

    def test_always_there(self):
        h = S.render_fix_recent([])
        self.assertIn("<section id=changed><h2>Changed from this page</h2>", h)
        self.assertIn("Nothing changed from this page yet", h)
        h = S.render_fleet(rep_with(), None, LIBS, recent=[])
        # live review system-4: one Change history fold (closed when empty) holds Changed from this page
        self.assertIn("id='changed'><details><summary><h2>Change history", h)
        self.assertIn("<h3>Changed from this page", h)
        self.assertIn("Nothing changed from this page yet", h)

    def test_confirm_links_it(self):
        t = S.fix_confirm_text({"do": "mm-propers", "instance": "radarr"},
                               {"rows": [{"name": "Media Management", "setting": "Propers and Repacks",
                                          "before": "preferAndUpgrade", "after": "doNotPrefer"}]})
        self.assertIn("<a href='/apps#changed'>Changed from this page</a>", t.slots["undo"])


class NewPill(unittest.TestCase):
    """2.10"""

    def test_neutral_pill(self):
        rep = {"at": "2026-12-01T10:00:00", "recent_days": 7, "instances": {"radarr": {
            "changes": [{"at": "2026-12-01T09:00:00"}],
            "recent": [{"at": "2026-12-01T09:00:00", "section": "indexers", "what": "added", "name": "X"}]}}}
        h = S.render_settings_changes(rep)
        self.assertIn("<span class='pill p-mut' title='changed since the last settings check'>new</span>", h)
        self.assertNotIn("class=warn", h)


class Clients(unittest.TestCase):
    """3.18"""

    REP = {"download_clients": [
        {"kind": "qbit", "client": "qBittorrent", "ok": True, "connection": "connected", "queue": 1},
        {"kind": "sab", "client": "SABnzbd", "ok": True, "connection": "idle", "queue": 0}]}

    def test_open_link_and_buttons_off(self):
        cfg = {"qbit": {"url": "http://qb:8080"}, "sab": {"url": "http://sab:8080"}}
        h = S.render_fleet_clients(self.REP, cfg)
        self.assertIn("<a href='http://qb:8080' target=_blank rel='noopener noreferrer'>Open qBittorrent ↗</a>", h)
        self.assertIn("qBittorrent: its buttons are <b>off</b>", h)
        self.assertIn("<a href='/settings?tab=integrations&amp;open=qbit#int-qbit'>qBittorrent's card</a>", h)
        self.assertIn("SABnzbd: this tool only reads it", h)
        self.assertNotIn("Read only. Fix a client in its own UI.", h)

    def test_buttons_on(self):
        cfg = {"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True}}
        h = S.render_fleet_clients(self.REP, cfg)
        self.assertIn("qBittorrent: its buttons are <b>on</b>", h)

    def test_no_address_no_open_link(self):
        h = S.render_fleet_clients(self.REP, {"qbit": {}})
        self.assertNotIn("Open qBittorrent", h)
        self.assertIn("qBittorrent's card", h)

    def test_demo(self):
        st, page = get(DEMO.port, "/apps")
        self.assertIn("Open qBittorrent ↗</a>", page)
        self.assertIn("qBittorrent: its buttons are off", text(page))


class AppError(unittest.TestCase):
    """3.19"""

    def test_logs_link_and_check_again(self):
        rep = rep_with(unreachable=["sonarr-anime"],
                       connect_errors={"sonarr-anime": "GET /system/status: HTTP 500 Internal Server Error"})
        cfg = {"instances": {"sonarr-anime": {"app": "sonarr", "url": "http://anime:8989/api/v3"}}}
        h = S.render_fleet(rep, None, dict(LIBS, **{"sonarr-anime": {"app": "sonarr", "mode": "tiered"}}), cfg=cfg)
        box = h[h.index("id=unreachable"):]
        box = box[:box.index("</section>")]
        self.assertIn("<a href='http://anime:8989/system/logs/files' target=_blank rel='noopener noreferrer'>"
                      "Open sonarr-anime&#x27;s logs ↗</a>", box)
        self.assertIn("value='recheck-apps'", box)
        self.assertIn(">Check apps again</button>", box)          # review 6 (F2 5): one name
        # its way back is a plain /apps: /jobs/run takes only a page address, a #fragment would land on Tasks
        self.assertIn("name='back' value='/apps'", box)
        self.assertNotIn("#unreachable", box)

    def test_only_for_an_app_error(self):
        cfg = {"instances": {"x": {"url": "http://x:1"}}}
        self.assertEqual(S.unread_logs_link("x", "connection refused", cfg), "")
        self.assertEqual(S.unread_logs_link("x", "HTTP 500 internal server error", {}), "")
        self.assertIn("Open x&#x27;s logs", S.unread_logs_link("x", "HTTP 500 internal server error", cfg))
        self.assertEqual(S.unread_logs_link("x", "HTTP 500", {"instances": {"x": {"url": "file:///etc"}}}), "")


class AppErrorAddress(unittest.TestCase):
    """3.19 on an Unraid connection: the config has no url, so the logs link takes the address the app check tried the
    library at (the fleet report's unreachable_ui)"""

    def test_report_address_when_the_config_has_none(self):
        cfg = {"instances": {"x": {"app": "sonarr"}}}
        self.assertEqual(S.unread_logs_link("x", "HTTP 500 internal server error", cfg), "")
        h = S.unread_logs_link("x", "HTTP 500 internal server error", cfg, "http://10.0.0.5:8989/")
        self.assertIn("href='http://10.0.0.5:8989/system/logs/files'", h)
        # the config's own url wins; a report address that isn't http(s) is never a link
        cfg2 = {"instances": {"x": {"url": "http://conf:8989/api/v3"}}}
        self.assertIn("href='http://conf:8989/system/logs/files'",
                      S.unread_logs_link("x", "HTTP 500 internal server error", cfg2, "http://other:1"))
        self.assertEqual(S.unread_logs_link("x", "HTTP 500 internal server error", cfg, "javascript:x"), "")

    def test_render_fleet_reads_it(self):
        rep = rep_with(unreachable=["sonarr-anime"], unreachable_ui={"sonarr-anime": "http://anime:8989"},
                       connect_errors={"sonarr-anime": "GET /system/status: HTTP 500 Internal Server Error"})
        h = S.render_fleet(rep, None, dict(LIBS, **{"sonarr-anime": {"app": "sonarr", "mode": "tiered"}}),
                           cfg={"instances": {"sonarr-anime": {"app": "sonarr"}}})
        self.assertIn("href='http://anime:8989/system/logs/files'", h)


class FleetKeepsTheAddress(RV.Base):
    """3.19: doctor --fleet writes where it tried each library it couldn't read (only those, only http(s))"""

    def test_unreachable_ui(self):
        def fake_connect(model, *a, **k):
            model.connect_urls = {"sonarr": "http://s:8989", "radarr": "http://r:7878", "odd": "file:///x"}
            model.connect_errors = {"sonarr": "HTTP 500 Internal Server Error", "odd": "HTTP 500"}
            model.unreachable = ["sonarr"]
            return {}
        with mock.patch.object(T, "connect", fake_connect), mock.patch.object(T, "discover", lambda m: {}), \
                mock.patch.object(T, "prowlarr_client", lambda model, disc: (None, "none")), \
                mock.patch.object(T, "indexer_health", lambda *a, **k: {"rows": [], "days": 7}):
            self.run_cmd(T.cmd_fleet)
        with open(T.state_path(self.model, "fleet.json")) as fh:
            rep = json.load(fh)
        self.assertEqual(rep["unreachable_ui"], {"sonarr": "http://s:8989"})


class AppErrorServed(unittest.TestCase):
    """3.19 on the served page: the broken big demo has a library answering HTTP 500; its Check again comes back to
    Apps, not Tasks"""

    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo(broken=True)

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def box(self):
        st, page = get(self.demo.port, "/apps")
        self.assertEqual(st, 200)
        box = page[page.index("id=unreachable"):]
        return box[:box.index("</section>")]

    def test_logs_link_and_check_again(self):
        box = self.box()
        self.assertIn("Answered with an error", text(box))
        self.assertRegex(box, r"<a href='http://[^']+/system/logs/files' target=_blank rel='noopener noreferrer'>"
                              r"Open <bdi class=libn>sonarr-anime</bdi>&#x27;s logs ↗</a>")
        self.assertIn(">Check apps again</button>", box)          # review 6 (F2 5): one name

    def test_check_again_comes_back_to_apps(self):
        box = self.box()
        form = box[box.index("<form", box.index("class=pline")):]
        form = form[:form.index("</form>")]
        fields = dict(re.findall(r"<input type=hidden name='([^']+)' value='([^']*)'", form))
        self.assertEqual(fields.get("job"), "recheck-apps")
        self.assertEqual(fields.get("back"), "/apps")
        c = http.client.HTTPConnection("127.0.0.1", self.demo.port, timeout=120)
        try:
            c.request("POST", "/jobs/run", urllib.parse.urlencode(fields),
                      {"Accept": "text/html", "Origin": f"http://127.0.0.1:{self.demo.port}",
                       "Content-Type": "application/x-www-form-urlencoded"})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.status, 303)
            self.assertTrue(r.getheader("Location", "").startswith("/apps?"), r.getheader("Location"))
        finally:
            c.close()


class Coverage(unittest.TestCase):
    """3.F37"""

    def test_arrtool_keeps_the_ids(self):
        a = [{"tmdbId": 1, "id": 11, "title": "B", "hasFile": True}, {"tmdbId": 2, "id": 12, "title": "A",
                                                                     "hasFile": True}]
        c = T.coverage("radarr", a, [])
        self.assertEqual((c["only_4k_titles"], c["only_4k_ids"]), (["A", "B"], [12, 11]))

    def test_links_more_and_separators(self):
        c = {"uhd": "radarr-4k", "hd": "radarr", "only_4k": 2, "only_4k_titles": ["A (2001)", "B (2002)"],
             "only_4k_ids": [5, None], "only_hd": 12345, "only_hd_titles": ["C (2003)"], "only_hd_ids": [7]}
        h = S.render_matrix({"instances": {"radarr": {"app": "radarr", "matrix": {}}}, "coverage": [c]}, LIBS)
        self.assertIn("<a class=tl href='/title?lib=radarr-4k&amp;id=5'>A (2001)</a></span><span class=ln>B (2002)"
                      "</span>", h)                         # one title a line (1.0.10)
        self.assertIn("<a class=tl href='/title?lib=radarr&amp;id=7'>C (2003)</a></span><span class=ln><span class=mut>"
                      "and 12,344 more</span></span>", h)
        self.assertIn("<td><b>12,345</b><div", h)

    def test_old_report_plain(self):
        c = {"uhd": "radarr-4k", "hd": "radarr", "only_4k": 1, "only_4k_titles": ["A"], "only_hd": 0,
             "only_hd_titles": []}
        self.assertEqual(S.coverage_titles_html(c, "4k", "radarr-4k", 12, LIBS), "<span class=ln>A</span>")

    def test_demo(self):
        st, page = get(DEMO.port, "/apps")
        sec = page[page.index("id='coverage'"):]
        self.assertRegex(sec, r"<a class=tl href='/title\?lib=radarr&amp;id=\d+'>")
        self.assertIn("more</span>", sec)

    def test_demo_4k_side_links_too(self):
        st, page = get(DEMO.port, "/apps")
        sec = page[page.index("id='coverage'"):]
        m = re.search(r"<a class=tl href='(/title\?lib=radarr-4k&amp;id=\d+)'>([^<]+)</a>", sec)
        self.assertTrue(m, "no 4K-only title links its title page")
        st, tp = get(DEMO.port, m.group(1).replace("&amp;", "&"))
        self.assertEqual(st, 200)
        self.assertIn(m.group(2).rsplit(" (", 1)[0], text(tp))


class LidarrAllowedHosts(unittest.TestCase):
    """3.F38"""

    def test_other_arr_read_keeps_the_address(self):
        class C:
            def get(self, path):
                return {"appName": "Lidarr", "version": "2.0"} if path == "/system/status" else []
        r = T.other_arr_read("lidarr", "lidarr", "http://lidarr:8686/api/v3", "k", make_client=lambda *a: C())
        self.assertEqual(r["ui"], "http://lidarr:8686")

    def test_note_links_every_app(self):
        ah = {"source": "AllowedHostsCheck", "type": "warning", "message": "x"}
        rep = rep_with()
        rep["instances"]["lidarr"] = {"app": "lidarr", "ui": "http://lidarr:8686", "health": [ah], "findings": []}
        rep["instances"]["radarr"]["health"] = [ah]
        h = S.allowed_hosts_note(rep, LIBS)
        self.assertIn("<a href='http://lidarr:8686/settings/general' target=_blank rel='noopener noreferrer'>"
                      "lidarr ↗</a>", h)
        self.assertIn("radarr ↗</a>", h)

    def test_demo(self):
        st, page = get(DEMO.port, "/apps")
        self.assertRegex(page, r"href='http://[^']+/settings/general' target=_blank rel='noopener noreferrer'>"
                               r"lidarr ↗</a>")


class Archived(unittest.TestCase):
    """7.20"""

    def test_one_phrase_and_how(self):
        rep = rep_with(archived={"_archive-old": {"down": False}})
        h = S.render_fleet(rep, None, dict(LIBS, **{"_archive-old": {"app": "radarr", "archived": True}}))
        self.assertIn("_archive-old <span class=mut>· answers · nothing to do</span>", h)
        self.assertIn("A library is an archived copy when its name starts with _archive", h)
        self.assertIn("<a href='/settings?tab=libraries'>Settings → Libraries</a>", h)
        self.assertNotIn("· read</span>", h)
        self.assertNotIn("nothing wrong", h)

    def test_demo(self):
        st, page = get(DEMO.port, "/apps")
        self.assertIn("A library is an archived copy when", text(page))


class ProwlarrLabel(unittest.TestCase):
    """7.F14"""

    def test_container_name_is_not_a_label(self):
        ah = {"source": "AllowedHostsCheck", "type": "warning", "message": "x"}
        rep = rep_with(prowlarr={"name": "box-prowlarr_prowlarr", "ui": "http://p:9696", "health": [ah],
                                 "findings": []})
        h = S.render_fleet(rep, None, LIBS)
        self.assertNotIn("box-prowlarr_prowlarr", h)
        self.assertIn("<h2>Prowlarr", h)
        self.assertIn("Prowlarr ↗</a>", S.allowed_hosts_note(rep, LIBS))


class FixConfirm(unittest.TestCase):
    """7.27"""

    def conf(self, do, before, after, name="Media Management", setting="S"):
        return S.fix_confirm_text({"do": do, "instance": "radarr", "target": "3"},
                                  {"rows": [{"name": name, "setting": setting, "before": before, "after": after}]})

    def test_column_is_where_in_the_app(self):
        t = str(self.conf("mm-propers", "preferAndUpgrade", "doNotPrefer"))
        self.assertIn("<th>where in the app</th><th>setting</th>", t)
        self.assertNotIn("<th>record</th>", t)

    def test_button_repeats_the_action(self):
        # the row's button (fleet_acts) and the confirm's button say the same action
        for do, b, a, want in (("mm-propers", "preferAndUpgrade", "doNotPrefer", "Set Do not Prefer"),
                               ("mm-episode-title", "always", "bulkSeasonReleases", "Set Only for Bulk Season Releases"),
                               ("indexer-disable", True, False, "Disable it"),
                               ("indexer-reject-blocklisted", False, True, "Turn it on")):
            label = S.act_button_label({"do": do, "instance": "radarr"},
                                       {"rows": [{"name": "n", "setting": "s", "before": b, "after": a}]})
            self.assertEqual(label, want, do)
            self.assertEqual(S.FIX_CONFIRM_LABEL[do], want)
        libs = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}
        self.assertEqual(S.fleet_acts("arr", "radarr", {"key": "propers"}, libs)[0]["label"], "Set Do not Prefer…")
        self.assertEqual(S.fleet_acts("arr", "sonarr", {"key": "episode-title"}, libs)[0]["label"],
                         "Set Only for Bulk Season Releases…")


if __name__ == "__main__":
    unittest.main()
