"""The screenshot demo (docs/screenshots/make.py) is hermetic: every page button answers from memory. A crawl presses
the buttons of the main pages (and the confirm page each one shows) while any new process or any connection other
than to the demo's own server fails the test; Run plan finishes with a current plan, Apply and Check again finish,
and the jobs' summaries agree with the report files the demo wrote."""
import html.parser
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402
import service as S  # noqa: E402

PAGES = ["/", "/fix", "/queue", "/changes", "/apps", "/indexers", "/search", "/naming", "/upgrades", "/mismatches",
         "/storage", "/leaving-soon", "/title?lib=radarr&id=5", "/title?lib=sonarr&id=103", "/backups", "/tasks",
         "/media?server=plex"] + [f"/settings?tab={t}" for t in ("libraries", "schedule", "notifications",
                                                                 "integrations", "rules", "general", "keys", "login",
                                                                 "import")]
SKIP_ACTIONS = ("/logout", "/login")          # the demo is logged in; logging out ends the crawl's own session


class Forms(html.parser.HTMLParser):
    """every POST form of a page: (action, [(name, value)]) with its hidden inputs, the first option of each select,
    ticked boxes, text values, and the name/value of its first submit button"""
    def __init__(self):
        super().__init__()
        self.forms, self.cur, self.sel = [], None, None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "form" and (a.get("method") or "").lower() == "post":
            self.cur = [a.get("action") or "", [], False]
        elif self.cur is None:
            return
        elif tag == "input" and a.get("name"):
            ty = (a.get("type") or "text").lower()
            if ty in ("checkbox", "radio"):
                if "checked" in a or a.get("name") == "understood":
                    self.cur[1].append((a["name"], a.get("value") or "on"))
            elif ty == "submit":
                if not self.cur[2]:
                    self.cur[1].append((a["name"], a.get("value") or ""))
                    self.cur[2] = True
            elif ty != "file":
                self.cur[1].append((a["name"], a.get("value") or ""))
        elif tag == "button" and (a.get("type") or "submit") == "submit":
            if not self.cur[2] and a.get("name"):
                self.cur[1].append((a["name"], a.get("value") or ""))
            self.cur[2] = True
        elif tag == "select" and a.get("name"):
            self.sel = a["name"]
        elif tag == "option" and self.sel:
            self.cur[1].append((self.sel, a.get("value") or ""))
            self.sel = None

    def handle_endtag(self, tag):
        if tag == "form" and self.cur is not None:
            self.forms.append((self.cur[0], self.cur[1]))
            self.cur = None
        elif tag == "select":
            self.sel = None


class DemoIsHermetic(unittest.TestCase):
    BROKEN = False                              # DemoIsHermeticBroken runs every test again with --broken

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svc = M.build(self.tmp, broken=self.BROKEN)
        srv = M.serve(self.svc, 0)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.port = srv.server_address[1]
        import threading
        self.stop = threading.Event()
        threading.Thread(target=M.demo_worker, args=(self.svc, self.stop), daemon=True).start()
        self.addCleanup(self.stop.set)
        self.spawned, self.dialled = [], []
        own = ("127.0.0.1", self.port)
        real_connect = socket.socket.connect

        def connect(sock, addr):
            if tuple(addr[:2]) != own:
                self.dialled.append(addr)
                raise OSError("the demo must not open a connection")
            return real_connect(sock, addr)

        def popen(*a, **k):
            self.spawned.append(a[0] if a else k.get("args"))
            raise OSError("the demo must not start a process")
        for p in (mock.patch.object(socket.socket, "connect", connect),
                  mock.patch.object(subprocess.Popen, "__init__", popen),
                  mock.patch.object(os, "system", popen)):
            p.start()
            self.addCleanup(p.stop)

    def req(self, path, data=None):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        url = f"http://127.0.0.1:{self.port}{path}"
        hd = {"Accept": "text/html"}
        if data is not None:
            hd["Origin"] = f"http://127.0.0.1:{self.port}"
        r = urllib.request.Request(url, data=None if data is None else urllib.parse.urlencode(data).encode(),
                                   headers=hd)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(r, timeout=60) as x:
                return x.status, x.headers, x.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode(errors="replace")

    def forms(self, body):
        p = Forms()
        p.feed(body)
        return p.forms

    def test_every_button_answers_from_memory(self):
        seen, pressed, bad = set(), 0, []
        for page in PAGES:
            st, _, body = self.req(page)
            self.assertLess(st, 500, page)
            for action, fields in self.forms(body):
                if not action.startswith("/") or action.startswith(SKIP_ACTIONS):
                    continue
                key = (action, tuple(sorted((k, v) for k, v in fields if k not in ("back", "csrf"))))
                if key in seen:
                    continue
                seen.add(key)
                pressed += 1
                self.svc.act_at.clear()           # the buttons' rate limit would answer for most of them
                self.svc.act_times.clear()
                st, hd, body2 = self.req(action, fields)
                if st >= 500:
                    bad.append((page, action, dict(fields), st))
                    continue
                # a confirm page: press its own button too (the tick box ticked), once
                for a2, f2 in self.forms(body2) if st == 200 else []:
                    if a2 == action and any(k == "confirmed" for k, _ in f2):
                        st2, _, _ = self.req(a2, f2)
                        if st2 >= 500:
                            bad.append((page, a2, dict(f2), st2))
                        break
        self.assertGreater(pressed, 40)
        self.assertEqual(bad, [])
        for _ in range(100):                      # Run plan, Apply, Run now: the demo's worker drains the queue
            if not self.svc.queue and not self.svc.running:
                break
            time.sleep(0.05)
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.dialled, [])

    def test_run_plan_and_apply_finish(self):
        self.svc.queue.append("plan")
        for _ in range(100):
            if self.svc.queue or self.svc.running:
                time.sleep(0.05)
        pr = self.svc.plan_result
        self.assertEqual(pr["rc"], 0)
        self.assertTrue(os.path.exists(pr["file"]))
        cs = {"edits": self.svc.pending_edits(), "simulate": self.svc.simulate()}
        self.assertEqual(S.plan_freshness(cs, pr)[0], "current")
        self.svc.queue_apply(pr["at"], "admin")
        for _ in range(100):
            if self.svc.queue or self.svc.running:
                time.sleep(0.05)
        self.assertEqual(self.svc.apply_result["rc"], 0)
        self.assertEqual(self.svc.apply_result["verify_rc"], 0)
        self.assertEqual(self.svc.pending_edits(), [])          # promoted: nothing staged any more
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.dialled, [])

    def test_check_again_and_previews_come_back(self):
        self.svc.run_now("drift")
        for _ in range(100):
            if self.svc.queue or self.svc.running:
                time.sleep(0.05)
        self.assertEqual(self.svc.jobs["drift"]["summary"], "no drift")
        prev, rc = self.svc.act_preview({"do": "rename", "instance": "radarr", "item": "12"})
        self.assertEqual(rc, 0)
        self.assertTrue(prev["files"])
        self.assertEqual(self.svc.test_key("RADARR_API_KEY")[0], True)
        self.assertEqual(self.spawned, [])

    def test_job_summaries_agree_with_the_reports(self):
        j = self.svc.jobs
        mm = self.svc.mismatches()["instances"]
        rows = sum(len(v["rows"]) for v in mm.values())
        self.assertTrue(j["audit"]["summary"].startswith(f"AUDIT: {rows} mis-scored files"), j["audit"]["summary"])
        st, _, body = self.req("/search")
        self.assertNotIn("No search report yet", body)
        self.assertIn("SEARCH REPORT: 6 snoozed", j["search-report"]["summary"])
        # a static connection: cache, mover and parity can't run, and no page says they passed
        g = {x["guard"]: x["state"] for x in M.guards()}
        self.assertEqual((g["cache"], g["mover"], g["parity"], g["queue"]), ("n/a", "n/a", "n/a", "ok"))

    def test_queue_explain_links_answer(self):
        """every Explain link on Queue (/explain?title=…&instance=…) renders the answer, never the failed page"""
        import re
        _, _, body = self.req("/queue")
        links = sorted(set(re.findall(r"href='(/explain\?title=[^']+)'", body)))
        self.assertTrue(links)
        for href in links:
            st, _, page = self.req(href.replace("&amp;", "&"))
            self.assertEqual(st, 200, href)
            self.assertNotIn("This page failed", page)
            self.assertIn("Radarr/Sonarr says", page)
        # the offline shape (no "live": this tool's own scoring only) renders too, saying the arr wasn't asked
        h = S.render_explain({"title": "A.2016.x265-SEV", "instances": [{"instance": "radarr", "app": "radarr",
                              "expected": {"formats": ["x265 Sev"], "score": 4860, "tier": "x265 Sev"}}]},
                             "A.2016.x265-SEV", "radarr", ["radarr"])
        self.assertIn("not asked", h)
        self.assertIn("x265 Sev", h)

    def test_shots_never_wait_for_icons(self):
        """the icons are inlined in the demo's pages and stylesheet, so a headless shot can't beat them, and
        shoot() keeps rendering a page until two renders agree"""
        import re
        st, hd, body = self.req("/settings?tab=keys")
        self.assertEqual(st, 200)
        self.assertNotRegex(body, r"url\(/ui/[\w-]+\.svg\)")
        self.assertIn("img-src 'self' data:", hd.get("Content-Security-Policy", ""))
        css = re.search(r"href='?(/ui/site\.[0-9a-f]{12}\.css)", body).group(1)
        st, _, sheet = self.req(css)
        self.assertEqual(st, 200)
        self.assertNotRegex(sheet, r"url\(/ui/[\w-]+\.svg\)")
        self.assertIn("url(data:image/svg+xml;base64,", sheet)
        self.assertNotIn("img-src 'self' data:", S.CSP)                       # the real page is unchanged
        self.assertTrue(M.steady([100000, 100500]))
        self.assertFalse(M.steady([100000, 97000]))                            # a render that lost icons

    def test_the_theme_switch_is_honoured(self):
        st, _, _ = self.req("/__theme?t=light")
        self.assertEqual(st, 204)
        _, _, body = self.req("/")
        self.assertIn("data-theme=light", body.replace('"', "").replace("'", ""))
        self.req("/__theme?t=dark")
        _, _, body = self.req("/")
        self.assertIn("data-theme=dark", body.replace('"', "").replace("'", ""))


class DemoIsHermeticBroken(DemoIsHermetic):
    """--broken: the same crawl, with libraries down, failed jobs and open problems; still no process, no connection,
    and every page of the sitemap answers"""
    BROKEN = True

    def test_every_page_answers_200(self):
        import re
        _, _, home = self.req("/")
        nav = {h.split("#")[0] for h in re.findall(r"href='?(/[A-Za-z0-9/_?=&;.-]*)", home)
               if not h.startswith(("/logout", "/ui/", "/img/", "/api/", "/webhook", "/__", "/export"))
               and not h.endswith((".png", ".svg", ".css", ".ico", ".woff2", ".json", ".txt", ".zip"))}
        pages = [p.replace("&amp;", "&") for p in PAGES if p != "/tasks"] + \
            ["/system/tasks", "/system/logs?job=verify", "/system/logs?job=scorecard", "/activity"] + sorted(nav)
        self.assertGreater(len(set(pages)), 30)
        for page in dict.fromkeys(pages):
            st, _, body = self.req(page)
            self.assertEqual(st, 200, page)
            self.assertNotIn("This page failed", body, page)

    def test_it_is_broken(self):
        _, _, status = self.req("/")
        self.assertIn("refused the connection", status)           # the flash on load, by the normal flash path
        self.assertIn("class=bad", status.replace("'", ""))
        for lib in ("radarr-4k", "sonarr-4k", "sonarr-anime"):
            self.assertIn(lib, status)
        self.assertEqual(self.svc.jobs["verify"]["rc"], 1)
        self.assertEqual(self.svc.jobs["trash-watch"]["rc"], 124)
        # two jobs stopped by the down library: said with its row, and on Tasks named for it, never "Refused" taken
        # for an app
        self.assertIn("4K HDR check and Edits in the arrs failed because of it too", status)
        _, _, tasks = self.req("/system/tasks")
        for page in (status, tasks):
            self.assertNotIn("Refused isn", page)
            self.assertNotIn("lib-Refused", page)
        self.assertIn("radarr-4k isn&#x27;t answering", tasks)
        self.assertIn("verify failed", self.svc.problems)
        self.assertIn("state not writable", self.svc.problems)
        self.assertTrue(self.svc.sweep["blocked"])
        self.assertTrue(self.svc.apply_failed())
        self.assertTrue(self.svc.notify_log())
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.dialled, [])


class DemoStaysWhole(unittest.TestCase):
    def test_the_readme_demo_has_nothing_broken(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        svc = M.build(tmp)
        self.assertFalse(getattr(svc, "broken_demo", False))
        self.assertEqual(svc.problems_now(), {})
        self.assertFalse(svc.apply_failed())


if __name__ == "__main__":
    unittest.main()
