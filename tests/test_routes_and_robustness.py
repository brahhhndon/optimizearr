"""Routes and robustness: the /plex alias keeps its query, every Media servers tab's buttons come back to
that tab, links that went nowhere (Apps' disk space, Webhooks' set-up links), the sidebar and hub marks of /why-not
and /wizard, Python's own refusals carry the security headers, and a report with a wrong-typed value never takes a
page down."""
import glob
import json
import os
import random
import re
import shutil
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402  the demo: made-up libraries in a temp folder, no arr, no network
import service as S  # noqa: E402


class Demo(unittest.TestCase):
    """the screenshot demo's service, served on a free port"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = M.build(self.tmp)
        srv = M.serve(self.svc, 0)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]

    def get(self, path):
        """(status, headers, body) with redirects not followed"""
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        op = urllib.request.build_opener(NoRedirect)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"Accept": "text/html"})
        try:
            r = op.open(req, timeout=60)
            return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")


class PlexAlias(Demo):
    def test_the_alias_joins_its_query_with_an_ampersand(self):
        st, hd, _ = self.get("/plex?msg=0123456789ab")
        self.assertEqual(st, 301)
        self.assertEqual(hd["Location"], "/media?server=plex&msg=0123456789ab")
        st, hd, _ = self.get("/fleet?lib=radarr")               # a target with no query still takes ?
        self.assertEqual(hd["Location"], "/apps?lib=radarr")

    def test_a_plex_button_comes_back_to_the_plex_tab_with_its_banner(self):
        self.assertEqual(S.act_back("/media?server=plex"), "/media?server=plex")
        loc = S.flash_to(S.act_back("/media?server=plex"), "msg", "0123456789ab")
        self.assertEqual(loc, "/media?server=plex&msg=0123456789ab#msg")
        self.assertEqual(S.undo_spec("plex-addedat-20261210-010101.jsonl")["back"], "/media?server=plex")
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):     # buttons show only with a page password
            acts = S.plex_row_acts({"rk": "123", "title": "CleanTree", "result": "changed", "section_key": "1"})
        self.assertIn("value='/media?server=plex'", acts)
        self.assertNotIn("value='/plex'", acts)


class MediaTabBacks(unittest.TestCase):
    def test_jellyfin_and_emby_buttons_come_back_to_their_own_tab(self):
        for kind in ("jellyfin", "emby"):
            back = f"/media?server={kind}"
            html = S.render_media({"configured": True, "server": kind, "label": kind.title(), "jobs": {}})
            self.assertIn(f"name='back' value='{back}'", html)          # Turn on and run now… on the snapshot
            self.assertNotIn("name='back' value='/media'>", html)
            self.assertEqual(S.turn_on_back(back), back)
            self.assertEqual(S.act_back(back), back)
            with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
                rows = S.ms_row_acts(kind, {"rk": "0123456789abcdef0123456789abcdef", "title": "CleanTree",
                                            "section_key": "1", "result": "changed"})
            self.assertIn(f"value='{back}'", rows)
            self.assertNotIn("value='/media'>", rows)
            self.assertEqual(S.undo_spec(f"{kind}-addedat-20261210-010101.jsonl")["back"], back)
        self.assertEqual(S.turn_on_back("/media?server=other"), "/settings?tab=schedule")

    def test_the_toolbar_refresh_on_a_media_tab_names_that_tab(self):
        with mock.patch.object(S, "RUN_NOW", tuple(S.RUN_NOW) + ("media-check",)):
            html = S.page("Jellyfin / Emby", "", current="/media?server=emby")
        m = re.search(r"<input type=hidden name='job' value='media-check'><input type=hidden name='back' "
                      r"value='([^']*)'", html)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "/media?server=emby")


class Links(unittest.TestCase):
    def test_apps_disk_space_link_goes_to_storage(self):
        self.assertIn("href='/storage#disk'>Storage</a>", S.FLEET_DISK_LINK)

    def test_webhook_set_up_links_reach_a_real_card(self):
        hooks = [{"source": s, "label": S.WEBHOOK_LABELS[s], "set": False, "ready": False, "created": None,
                  "last": None, "count": 0, "event": None} for s in S.WEBHOOK_SOURCES]
        html = S.render_webhooks(hooks, "password")
        self.assertNotIn("#int-radarr", html)
        self.assertNotIn("#int-sonarr", html)
        self.assertIn("href='/settings?tab=libraries'>Set up Radarr →</a>", html)   # C22 (1.0.8)
        for s in ("tautulli", "seerr", "jellyfin", "emby"):
            self.assertIn(f"href='/settings?tab=integrations&amp;open={s}#int-{s}'", html, s)

    def test_why_not_lights_upgrades_and_the_wizard_its_own_tab(self):
        self.assertEqual(S.nav_link_of("/why-not"), "/upgrades")
        # the hub's tab row marks Setup wizard (the sidebar still lights Setup, its hub)
        self.assertIn("<a href='/wizard' aria-current=page>Setup wizard</a>", S.hub_tabs("Setup wizard", "/wizard"))
        src = _testenv.service_source()
        self.assertEqual(src.count('current="/wizard"'), 2)          # step pages, done page (the ladder map marks Steps: review 3)

    def test_config_backups_is_named_under_general(self):
        src = _testenv.service_source()
        for words in ("to a backup under Settings → General → Config backups",
                      '" on Settings → General → Config backups"', ">Settings → General → Config backups</a>"):
            self.assertIn(words, src)
        for old in ("under Settings → Config backups", "on Settings → Config backups", ">Settings → Config backups<"):
            self.assertNotIn(old, src)
        self.assertEqual(S.flash_text("roll back to a backup under Settings → General → Config backups").fix,
                         "config_backups")


class StdlibRefusalsCarryHeaders(unittest.TestCase):
    def setUp(self):
        srv = S.make_server(mock.Mock(), 0, "127.0.0.1")
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]

    def raw(self, data):
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(data)
            got = b""
            while True:
                b = s.recv(65536)
                if not b:
                    break
                got += b
        head, _, body = got.partition(b"\r\n\r\n")
        return head.decode("latin-1"), body

    def test_python_own_refusals_send_csp_and_no_html(self):
        cases = {"501": b"FOO / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n",
                 "414": b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n",
                 "431": b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Long: " + b"b" * 70000 + b"\r\n\r\n"}
        for code, data in cases.items():
            head, body = self.raw(data)
            self.assertTrue(head.startswith(f"HTTP/1.0 {code}") or head.startswith(f"HTTP/1.1 {code}"), head[:40])
            self.assertIn(f"Content-Security-Policy: {S.CSP}", head, code)
            self.assertIn("X-Content-Type-Options: nosniff", head, code)
            self.assertIn("X-Frame-Options: DENY", head, code)
            self.assertIn("Content-Type: text/plain", head, code)
            self.assertNotIn(b"<", body, code)

    def test_a_request_line_python_cannot_read_gets_no_html(self):
        head, body = self.raw(b"BAD\r\n\r\n")       # HTTP/0.9 style: 3.14 answers a status line, older ones didn't
        got = head.encode("latin-1") + body
        self.assertNotIn(b"<html", got.lower())
        self.assertRegex(got, rb"\A(?:HTTP/1\.[01] )?400 ")


# every page a wrong-typed report could reach: the sidebar's pages and the To fix and Media servers tabs
PAGES = sorted(S.NAV_PAGES - {"/explain"}) + ["/fix?tab=problems", "/fix?area=import", "/fix?area=misscored",
                                              "/why-not", "/media?server=plex", "/find?q=CleanTree"]
WRONG = [[], "x", 5, None, {"at": 5}, {"instances": {"radarr": []}}, {"rows": "x", "instances": []}]


def garble(x, rnd, rate):
    if isinstance(x, dict):
        return {k: (rnd.choice(WRONG) if rnd.random() < rate else garble(v, rnd, rate)) for k, v in x.items()}
    if isinstance(x, list):
        return [rnd.choice(WRONG) if rnd.random() < rate else garble(v, rnd, rate) for v in x]
    return x


WRONG_TYPED_PARTS = 6


class WrongTypedReports(Demo):
    def pages_ok(self, why):
        for p in PAGES:
            st, _, body = self.get(p)
            self.assertLess(st, 500, f"{p} with {why}: {body[:300]}")

    def edit(self, name, fn):
        path = os.path.join(self.svc.state_dir, name)
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        fn(d)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(d, fh)

    def test_the_five_values_that_took_pages_down(self):
        self.edit("sweep-state.json", lambda d: d.update({k: "x" for k in d if not k.startswith("_")}))
        self.edit("mismatches.json", lambda d: d["instances"].update({k: "x" for k in d["instances"]}))

        def ic(d):
            for v in d["instances"].values():
                for r in v.get("rows") or []:
                    r["item_id"] = {"a": 1}
        self.edit("import-check.json", ic)

        def up(d):
            for v in d["instances"].values():
                v["counts"] = 5
        self.edit("upgrades.json", up)

        def fl(d):
            for r in d["prowlarr"]["indexer_health"]["rows"]:
                r.update(flags=5, enable=True)
        self.edit("fleet.json", fl)
        self.pages_ok("the five known wrong types")
        st, _, _ = self.get("/report/weekly")
        self.assertEqual(st, 200)

    def wrong_typed(self, part):
        """one of WRONG_TYPED_PARTS shares of the reports, garbled three ways each. In parts because one test for all
        of them took up to 241 s in CI, near the watchdog's limit, and grew with every new report"""
        self.svc.page_cache = True      # as the running service has it; every garbled file is a new state, built anew
        sd = self.svc.state_dir
        names = sorted(os.path.relpath(f, sd) for f in glob.glob(os.path.join(sd, "**", "*.json"), recursive=True)
                       if os.path.basename(f) not in ("service.json", "secrets.json"))
        self.assertGreater(len(names), 8)
        keep = {n: _testenv.read(os.path.join(sd, n), encoding="utf-8") for n in names}
        for n in names[part::WRONG_TYPED_PARTS]:
            for seed in (1, 2, 3):
                d = json.loads(keep[n])
                with open(os.path.join(sd, n), "w", encoding="utf-8") as fh:
                    json.dump(garble(d, random.Random(seed), 0.25), fh)
                self.pages_ok(f"{n} garbled (seed {seed})")
            with open(os.path.join(sd, n), "w", encoding="utf-8") as fh:
                fh.write(keep[n])


for _part in range(WRONG_TYPED_PARTS):
    setattr(WrongTypedReports, f"test_each_report_with_wrong_typed_values_{_part + 1}",
            lambda self, part=_part: self.wrong_typed(part))


if __name__ == "__main__":
    unittest.main()
