"""Round-2 UX, messages and errors: every error says what to do and links the exact place (from fixed lists, never
from a request), a button's result shows where it was pressed (with Undo where one exists), and error pages keep
the frame. Offline. Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as ST  # noqa: E402


class Flash(unittest.TestCase):
    def test_fix_link_only_from_the_whitelist(self):
        t = S.flash_text("refused", "config_backups")
        self.assertEqual(t.fix, "config_backups")
        self.assertEqual(S.flash_text("refused", "https://evil.example").fix, "")           # not a key: no link
        self.assertEqual(S.flash_text("refused", "schedule:audit").fix, "schedule:audit")
        self.assertEqual(S.flash_text("refused", "schedule:nosuchjob").fix, "")
        # the words name the place: the link is guessed from them, still from the list
        self.assertEqual(S.flash_text("off: no rules (Settings → Rules → Queue cleaning rules)").fix,
                         "queue_rules")
        self.assertEqual(S.flash_text("roll back to a backup under Settings → Config backups").fix, "config_backups")
        h = S.flash_html(err=S.flash_text("x <b>", "config_backups"))
        self.assertIn("<section class=bad id=msg role=alert", h)
        self.assertIn("x &lt;b&gt;", h)
        self.assertIn("<a class='btn small' href='/settings?tab=general#config-backups'>Config backups →</a>", h)
        self.assertIn("href='/settings?tab=schedule&amp;open=audit#job-audit'", S.flash_html(err=S.flash_text("x", "schedule:audit")))
        self.assertNotIn("<a", S.flash_html(err="plain words"))          # a plain str carries nothing

    def test_undo_has_one_shape(self):
        t = S.flash_text("Hidden", undo=("hide", "queue:radarr:1", "/fix?area=queue&sort=library"))
        h = S.flash_html(t)
        self.assertIn("<section class=ok id=msg role=status", h)
        self.assertIn("action='/fix/ignore'", h)
        self.assertIn("name='days' value='0'", h)
        self.assertIn("name='id' value='queue:radarr:1'", h)
        self.assertIn("name='back' value='/fix?area=queue&amp;sort=library'", h)
        self.assertIn("Undo: show it again", h)
        for bad in (("hide", "x", "https://evil.example/"), ("hide", "x", "/fix?area=nosuch"), ("delete", "x", "/fix"),
                    ("hide", "", "/fix?tab=problems"), ("hide", "x" * 401, "/fix?tab=problems"), "hide"):
            self.assertIsNone(S.flash_text("Hidden", undo=bad).undo, bad)

    def test_hide_back(self):
        for ok in ("/fix?area=queue", "/fix?tab=problems", "/fix?tab=new", "/fix?area=queue&ignored=1&sort=library&dir=desc&page=2"):
            self.assertEqual(S.hide_back(ok), ok)
        for bad in ("/fix?area=nosuch", "/fix?tab=x", "/fix?area=queue#x", "/fix?area=queue&page=0", "//evil",
                    "/fix?area=queue\r\nSet-Cookie: x", None):
            self.assertEqual(S.hide_back(bad), "/fix")

    def test_every_area_comes_back_to_itself(self):
        for a in S.FIX_AREAS:
            self.assertEqual(S.hide_back(f"/fix?area={a}"), f"/fix?area={a}")
            self.assertEqual(S.act_back(f"/fix/review?area={a}&i=1"), f"/fix/review?area={a}&i=1")
            if f"/fix?area={a}" in S.FIX_BACKS:
                self.assertEqual(S.act_back(f"/fix?lib=radarr&area={a}"), f"/fix?lib=radarr&area={a}")

    def test_config_check_link_works_on_a_filtered_tasks_page(self):
        self.assertIn("href='/system/tasks#job-verify'", S.sweep_why_row({"shown": ""}, "held", True))

    def test_run_now_words_on_tasks(self):
        self.assertNotIn("Watch it on Tasks", S.run_now_words("audit", "audit queued", "/system/tasks#jobs"))
        self.assertIn("Watch it on Tasks", S.run_now_words("audit", "audit queued", "/storage"))


class ErrorFix(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(S, "KEY_ENV_FN", lambda kind, name=None: {"radarr": "RADARR_API_KEY",
                                                                       "qbit": "QBIT_PASS"}.get(name or kind))
        p.start()
        self.addCleanup(p.stop)

    def test_refused_key_links_its_row(self):
        h = S.error_fix_html("HTTP 401 from radarr", lib="radarr")
        self.assertIn("HTTP 401 from radarr", h)
        self.assertIn("href='/settings?tab=keys#key-RADARR_API_KEY'", h)

    def test_no_answer_links_the_address(self):
        h = S.error_fix_html("<urlopen error [Errno 111] Connection refused>", lib="radarr")
        self.assertIn("The exact error: <code>connection refused</code>", h)  # urllib's wrapper off, the cause kept
        self.assertIn("href='/settings?tab=libraries#lib-radarr'", h)
        self.assertIn("is it running?", h)
        q = S.error_fix_html("timed out", "qbit")
        self.assertIn("href='/settings?tab=integrations&amp;open=qbit#int-qbit'", q)
        self.assertIn("href='/settings?tab=keys#key-QBIT_PASS'", q)

    def test_names_never_become_links(self):
        h = S.error_fix_html("timed out", "evil'><script>", "a'b")
        assert_scripts_ok(self, h)
        self.assertNotIn("a'b", h)
        self.assertIn("href='/settings?tab=libraries'", h)
        self.assertEqual(S.error_fix_html("something else"), "<span class=errp>something else</span>")
        self.assertIn("mapped into the container",
                      S.error_fix_html("[Errno 2] No such file or directory: '/host/x'"))

    def test_unreachable_links(self):
        h = S.unreachable_links(["radarr", "bad name<"])
        self.assertIn("radarr <span class=mut>(<a href='/settings?tab=libraries#lib-radarr'>check its address</a>", h)
        self.assertIn("href='/settings?tab=keys#key-RADARR_API_KEY'>key</a>", h)
        self.assertIn("bad name&lt;", h)
        self.assertNotIn("lib-bad", h)

    def test_open_problems_say_where_to_fix(self):
        self.assertEqual(S.alert_fix("verify failed")[1], "/system/logs?job=verify&level=error")
        self.assertEqual(S.alert_fix("job failed: audit")[1], "/system/logs?job=audit")
        self.assertEqual(S.alert_fix("job failed: ../x")[1], "")
        self.assertEqual(S.alert_fix("something new"), ("something new", "", ""))
        self.assertIn("href='/settings?tab=general#config-backups'", S.alert_fix_html("config unreadable"))


class Pages(unittest.TestCase):
    def test_bulk_off_link_names_the_place(self):
        self.assertIn("/settings?tab=login", S.bulk_off_link("set a page password first"))
        self.assertIn(S.PRIVATE_TRACKERS_HREF, S.bulk_off_link(S.QUEUE_RULES_UNSAVED))
        self.assertEqual(S.bulk_off_link(None), "")

    def test_not_found_hint(self):
        self.assertEqual(S.not_found_hint("/system"), ("/system/tasks", "Tasks"))
        self.assertEqual(S.not_found_hint("/fix/")[0], "/fix")
        self.assertEqual(S.not_found_hint("/QUARANTINE")[0], "/storage?view=quarantine")
        self.assertIsNone(S.not_found_hint("/nothing-like-it"))
        self.assertIsNone(S.not_found_hint("/<script>/"))

    def test_wanted_read_failure_says_why_and_try_again(self):
        h = S.render_wanted(None, "radarr", ["radarr", "sonarr"], err="timed out")
        self.assertIn("radarr took too long to answer", h)     # the library named, in words
        self.assertIn(">Try again</a>", h)
        self.assertIn("href='/wanted?lib=radarr'", h)
        self.assertEqual(h.count("role=alert"), 1)

    def test_wanted_errors_on_their_own_tab(self):
        d = {"app": "radarr", "at": "2026-12-09T10:00:00", "errors": ["cutoff: HTTP 503"],
             "missing": {"rows": [], "total": 0}, "cutoff": {"rows": [], "total": 0}, "calendar": []}
        self.assertNotIn("HTTP 503", S.render_wanted(d, "radarr", ["radarr"], tab="missing"))
        self.assertIn("HTTP 503", S.render_wanted(d, "radarr", ["radarr"], tab="cutoff"))

    def test_wanted_all_names_the_library_that_failed(self):
        ok = {"app": "sonarr", "missing": {"rows": [], "total": 3}, "cutoff": {"rows": [], "total": 0}}
        h = S.render_wanted(None, None, ["radarr", "sonarr"], every=[("radarr", "timed out"), ("sonarr", ok)])
        self.assertIn("radarr took too long to answer", h)     # the library named, in words
        self.assertIn("without radarr", h)
        self.assertIn("<a href='/wanted?lib=radarr'>radarr</a>", h)   # its tab, with no count (ux106 M21)

    def test_queue_paused_has_its_button(self):
        rep = {"at": "2026-12-09T10:00:00", "rows": [], "qbit": {"configured": True, "ok": False,
                                                                 "why": "connection refused"}}
        h = S.render_queue(rep, "removals paused: no passing config check yet (it runs nightly and right after "
                                "each Apply; or press Check config on Status)", "cmd")
        self.assertIn("removals are paused (why is below)", h)
        self.assertIn("value='verify'", h)
        self.assertIn("Check config now", h)
        self.assertIn("Test qBittorrent", h)
        self.assertIn("open=qbit#int-qbit", h)
        h = S.render_queue(dict(rep, qbit={}), "report only: nothing is removed until you turn it on", "cmd")
        self.assertIn("That run removed nothing. Removals turn on under <a", h)

    def test_media_not_set_up_is_short(self):
        h = S.render_media({"configured": False, "server": "jellyfin", "label": "Jellyfin",
                            "servers": {"jellyfin": False, "emby": False}})
        self.assertIn("isn't connected yet", h)
        self.assertNotIn("<h2>Jobs</h2>", h)
        self.assertNotIn("<h2>Jobs</h2>", S.render_plex({"configured": False}))

    def test_stale_snapshot_answers_instead_of_asking(self):
        off = S.snapshot_stale_html("plex-snapshot", {"enabled": False}, "plex")
        self.assertIn("is off", off)
        self.assertIn("href='/settings?tab=schedule&amp;open=plex-snapshot#job-plex-snapshot'", off)
        failed = S.snapshot_stale_html("plex-snapshot", {"enabled": True, "rc": 2, "summary": "HTTP 401"}, "plex")
        self.assertIn("the last run failed (HTTP 401)", failed)
        self.assertNotIn("?</p>", off + failed)

    def test_quarantine_without_roots(self):
        h = S._storage_quarantine({"quarantine": {"conf": {"roots": []}}}, {})
        self.assertIn("No quarantine yet", h)
        self.assertNotIn("expired", h)

    def test_status_open_problems_and_unreachable(self):
        st = {"problems": [{"key": "verify failed", "since": "2026-12-09T10:00:00", "msg": "x"}]}
        h = "<ul>" + "".join(f"<li>{S._e(S.alert_fix(p['key'])[0])}{S.alert_fix_html(p['key'])}</li>"
                             for p in st["problems"]) + "</ul>"
        self.assertIn("Config check failed <a class='btn small' href='/system/logs?job=verify&amp;level=error'>", h)


class Http(D.HttpBase):
    def html(self):
        return dict(self.origin, Accept="text/html")

    def test_404_in_the_frame_with_a_guess(self):
        self.start()
        code, body, _ = self.req("GET", "/system", {"Accept": "text/html"})
        self.assertEqual(code, 404)
        body = body.decode()
        self.assertIn("This address isn't a page here.", body)
        self.assertIn("Did you mean <a href='/system/tasks'>Tasks</a>?", body)
        self.assertIn("<nav", body)
        code, body, _ = self.req("GET", "/system", {})
        self.assertEqual(body, b"not found")                              # an API caller keeps the plain text

    def test_what_if_typo_keeps_the_form(self):
        self.start()
        code, body, _ = self.req("GET", "/what-if?group=Foo+Bar&tier=t1", {"Accept": "text/html"})
        self.assertEqual(code, 400)
        body = body.decode()
        self.assertIn("Can&#x27;t show this:", body)
        self.assertIn("value='Foo Bar'", body)
        self.assertIn("<form", body)

    def test_title_without_an_id(self):
        self.start()
        code, body, _ = self.req("GET", "/title?lib=radarr&id=abc", {"Accept": "text/html"})
        self.assertEqual(code, 400)
        self.assertIn(b"say which title to show", body)
        self.assertNotIn(b"invalid literal", body)

    def test_hide_comes_back_to_its_area_with_undo(self):
        self.start()
        items = [{"id": "queue:radarr:abc", "area": "queue", "library": "radarr", "what": "CleanTree", "fix": "x",
                  "ignored": False, "detail": ""}]
        with mock.patch.object(type(self.svc), "fix_items", lambda s: [dict(i, ignored=False) for i in items]):
            back = "/fix?area=queue&sort=library"
            code, _, h = self.req("POST", "/fix/ignore", self.html(),
                                  {"id": "queue:radarr:abc", "days": "30", "back": back})
            self.assertEqual(code, 303)
            loc = h["Location"]
            self.assertRegex(loc, r"^/fix\?area=queue&sort=library&msg=[0-9a-f]{12}&at=queue#msg\Z")
            body = self.req("GET", loc.split("#")[0], {"Accept": "text/html"})[1].decode()
        # the result sits inside the queue section (after its heading), not at the top, with Undo
        sec = body.index("<section class=fold id='queue'>")
        self.assertGreater(body.index("id=msg"), sec)
        self.assertIn("Hidden for 30 days", body)
        self.assertIn("Undo: show it again", body)
        self.assertEqual(body.count("id=msg"), 1)
        # a bad back falls back to the area's tab, never the request's text
        code, _, h = self.req("POST", "/fix/ignore", self.html(),
                              {"id": "queue:radarr:abc", "days": "0", "back": "https://evil.example/"})
        self.assertTrue(h["Location"].startswith("/fix?tab=problems&msg="), h["Location"])


class SettingsAnchors(ST.Page):
    def test_rows_have_anchors_and_a_refused_card_stays_open(self):
        self.start()
        ck = self.set_password()
        body = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        self.assertIn("id='job-audit'>", body)
        code, _, h = self.req("POST", "/settings/config", self.html(ck),
                              {"section": "integration", "block": "qbit", "url": "not a url", "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertRegex(h["Location"], r"^/settings\?tab=integrations&open=qbit&error=[0-9a-f]{12}#int-qbit\Z")
        body = self.req("GET", h["Location"].split("#")[0], self.html(ck))[1].decode()
        card = body[body.index("id='int-qbit'"):]
        self.assertTrue(card.startswith("id='int-qbit' open>"), card[:80])
        self.assertIn("<p class=bad>", card[:card.index("</details>")])


if __name__ == "__main__":
    unittest.main()
