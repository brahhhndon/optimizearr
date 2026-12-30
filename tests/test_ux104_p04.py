"""1.0.4 UX, package P04: Settings → Keys rows and the key fields on Integrations cards.

- 4.F1: Save and test keeps a working key: when a new key fails its test and one was in use before, the entry saved
  before is put back (and its last test with it); with none before, the new one stays and says it failed.
- 4.10: a key set in the container has no field, only Test and where to change it; save_key refuses it.
- 2.7: the state says saved · works (tested …) / saved · not tested yet / last test failed; cards have Test.
- 5.19: qBittorrent, SABnzbd and NZBGet cards show the Apps check's last word; NZBGet gets Test the connection.
- 3.F8: Save and test and Test on a card come back to that card, the answer naming the service.
- 5.4: on a local connection each library has a grayed row: its key is read from the app.
- 6.7 / 6.8 / 6.15 / 6.16: where to find each key, the variable under More, the leftover keys' app guessed from their
  names, labels as "Radarr API key (library: radarr-4k)", a client's rows under one heading.
- 6.F1 / 6.F2 / 7.F7 / 4.F32 / 7.21: a notification secret is saved, never "tested"; an empty field is refused by the
  service's name and back at its row; flashes lead with the service; Remove… names what reads the key; the lead.
- 4.10 in the wizard: a key set in the container has no field on step 5 either, and is refused at its row there.
- 4.F1: a busy key test saves nothing (refused before the save; a test that can't run undoes it).
- 6.4 / 2.F14: the card's secret field keeps its height; on a wide screen every key field has one width."""
import json
import os
import re
import subprocess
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
import test_decisions as D  # noqa: E402
from _csscheck import css_winner  # noqa: E402

PW = "correct horse battery"
OLD = "seerr-old-working-key-0123456789"
NEW = "seerr-new-typo-key-9876543210"

DEMO = None


def demo_get(path):
    from _bigdemo import get
    return get(DEMO.port, path)


def cfg(**extra):
    c = {"seerr": {"url": "http://seerr:5055", "api_key_env": "SEERR_API_KEY"},
         "plex": {"url": "http://plex:32400"},
         "qbit": {"url": "http://qb:8080", "api_key_env": "QBIT_API_KEY", "user_env": "QBIT_USER",
                  "pass_env": "QBIT_PASSWORD"},
         "notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL"}]},
         "connection": {"method": "local"}, "instances": {"radarr": {"app": "radarr", "url": "http://r"}}}
    c.update(extra)
    return c


def row_of(html_, env):
    """one key's table row (a served page's rows carry more attributes after the id)"""
    i = html_.rindex("<tr", 0, html_.index(f"id='key-{env}'"))
    return html_[i:].split("</tr>")[0]


class Page(D.HttpBase):
    """a real page server on 127.0.0.1, a logged-in owner, a fake key test (pass or fail as set)"""

    def setUp(self):
        super().setUp()
        self.start()
        self.svc.cfg.update(cfg())
        self.runs, self.passes = [], True

        def fake(args):
            self.runs.append(list(args))
            if self.passes:
                return subprocess.CompletedProcess(args, 0, "  OK     Seerr API key: Seerr answered\n"
                                                            "TEST KEY: OK SEERR_API_KEY\n", "")
            return subprocess.CompletedProcess(args, 1, "  FAILED Seerr API key: Seerr refused the key. Copy it "
                                                        "again. (HTTP 401)\nTEST KEY: FAILED SEERR_API_KEY\n", "")
        self.svc.key_runner = fake
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        code, _, h = self.req("POST", "/settings/password", self.html(),
                              {"code": self.svc.setup_code(), "new": PW, "again": PW})
        self.ck = {"Cookie": h["Set-Cookie"].split(";")[0]}

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def post(self, path, form):
        return self.req("POST", path, self.html(self.ck), form)

    def words(self, h):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h.get("Location") or "").query)
        return str(self.svc.flash.get((q.get("error") or q.get("msg") or [""])[0], ""))

    def stored(self, env):
        return (T.read_secrets(self.svc.secrets_path).get("keys") or {}).get(env)

    def logs(self):
        out = ""
        d = os.path.join(self.svc.state_dir, "logs")
        for f in os.listdir(d):
            with open(os.path.join(d, f)) as fh:
                out += fh.read()
        return out

    # ---------------------------------------------------------------- 4.F1, 7.F7
    def test_a_failed_new_key_puts_the_working_one_back(self):
        code, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD})
        self.assertEqual(code, 303)
        self.assertTrue(self.words(h).startswith("Seerr API key saved and tested."), self.words(h))
        self.assertTrue(h["Location"].endswith("#key-SEERR_API_KEY"))
        before = dict(self.stored("SEERR_API_KEY"))
        test_before = self.svc.key_test_result("SEERR_API_KEY")
        self.assertTrue(test_before["ok"])
        self.passes = False
        code, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": NEW})
        w = self.words(h)
        self.assertIn("Not saved: the new Seerr API key failed its test, so your old one is still in use.", w)
        self.assertIn("If Seerr was just down, try again when it's up.", w)
        self.assertIn("#key-SEERR_API_KEY", h["Location"])
        # the store, not the page: the entry saved before is back exactly as it was
        self.assertEqual(self.stored("SEERR_API_KEY"), before)
        self.assertEqual(self.svc.key_test_result("SEERR_API_KEY"), test_before)   # its own last test, not the new one's
        self.assertEqual(len(self.runs), 2)                                         # it was tested
        self.assertNotIn(NEW, self.logs())
        self.assertNotIn(OLD, self.logs())
        self.assertNotIn(NEW, w)
        self.assertIn("SEERR_API_KEY: the new key failed its test, so the one saved before was put back", self.logs())
        page = self.req("GET", "/settings?tab=keys", self.ck)[1].decode()
        self.assertIn("works", row_of(page, "SEERR_API_KEY"))

    def test_with_no_key_before_a_failing_one_stays_and_says_so(self):
        self.passes = False
        code, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": NEW})
        self.assertIn("Seerr API key saved, but it failed its test.", self.words(h))
        self.assertEqual(self.stored("SEERR_API_KEY")["value"], NEW)
        self.assertFalse(self.svc.key_test_result("SEERR_API_KEY")["ok"])
        page = self.req("GET", "/settings?tab=keys", self.ck)[1].decode()
        self.assertIn("last test failed", row_of(page, "SEERR_API_KEY"))

    def test_a_key_saved_for_another_address_is_not_put_back(self):
        """the old entry wasn't in use (its address changed): putting it back would not keep a working key"""
        self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD})
        self.svc.cfg["seerr"]["url"] = "http://seerr-new:5055"
        self.passes = False
        _, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": NEW})
        self.assertEqual(self.stored("SEERR_API_KEY")["value"], NEW)
        self.assertNotIn("Not saved", self.words(h))

    def test_the_wizard_step5_field_keeps_the_working_key_too(self):
        self.svc.save_key("SEERR_API_KEY", OLD)
        self.passes = False
        ok, lines, kept, tested = self.svc.save_and_test_key("SEERR_API_KEY", NEW)
        self.assertEqual((ok, kept, tested), (False, True, True))
        self.assertEqual(self.stored("SEERR_API_KEY")["value"], OLD)
        # the step's own field (cfgkey~: an app already in the config) goes the same way, and says so at its row
        saved, errs, _w = self.svc.wizard_step_keys({"cfgkey~SEERR_API_KEY": NEW}, {"apps": {}})
        self.assertEqual(saved, [])
        self.assertTrue(errs["SEERR_API_KEY"].startswith("Not saved: its test failed, so the key saved before is "
                                                         "still in use."), errs)
        self.assertEqual(self.stored("SEERR_API_KEY")["value"], OLD)

    def test_a_busy_test_saves_nothing(self):
        """4.F1: another key test running (another row, the wizard, a second tab): the new key is refused before it
        is saved, so the working one stays; and a test that can't run puts the store back as it was"""
        self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD})
        before = dict(self.stored("SEERR_API_KEY"))
        self.assertTrue(self.svc.key_test_lock.acquire(blocking=False))
        try:
            _, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": NEW})
        finally:
            self.svc.key_test_lock.release()
        self.assertIn("a test is running. Nothing was saved or tested", self.words(h))
        self.assertEqual(self.stored("SEERR_API_KEY"), before)
        # the lock taken between the check and the test (or the runner failing): the save is undone
        real = self.svc.test_key

        def busy(env, *a, **k):
            raise ValueError(S.KEY_TEST_BUSY)
        self.svc.test_key = busy
        try:
            with self.assertRaisesRegex(ValueError, "Nothing was saved"):
                self.svc.save_and_test_key("SEERR_API_KEY", NEW)
            self.assertEqual(self.stored("SEERR_API_KEY"), before)
            # with no key before, the untested one isn't left behind either
            with self.assertRaises(ValueError):
                self.svc.save_and_test_key("PLEX_TOKEN", "plex-token-0123456789")
            self.assertIsNone(self.stored("PLEX_TOKEN"))
        finally:
            self.svc.test_key = real
        self.assertIn("SEERR_API_KEY: its test couldn't run, so the save was undone", self.logs())
        self.assertNotIn(NEW, self.logs())

    def test_the_wizard_refuses_a_key_set_in_the_container(self):
        """4.10 in the wizard: a picked app's key set in the container is refused at its row (it used to crash step
        5), and its field is the container's words, not a paste box"""
        d = {"apps": {"tautulli": "http://t:8181"}}
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": "k" * 32}):
            saved, errs, _w = self.svc.wizard_step_keys({"appkey~TAUTULLI_API_KEY": "x" * 32}, d)
            self.assertEqual(saved, [])
            self.assertTrue(errs["TAUTULLI_API_KEY"].startswith("Tautulli API key is set in the container, which "
                                                                "wins over a key saved here"), errs)
            with self.assertRaisesRegex(ValueError, "is set in the container"):
                self.svc.wizard_app_key("TAUTULLI_API_KEY", "x" * 32, d)
            self.assertIsNone(self.stored("TAUTULLI_API_KEY"))
            row = next(r for r in self.svc.wizard_app_slots(d) if r["env"] == "TAUTULLI_API_KEY")
        self.assertEqual(row["state"], "env")
        f = S.wiz_key_field(row, S.WIZ_ROW_KEY_PREFIX["pick"])
        self.assertNotIn("<input", f)
        self.assertNotIn("type a new one to replace it", f)
        self.assertIn("Set in the container (Unraid: Docker → Optimizearr → Edit → TAUTULLI_API_KEY). Change or "
                      "clear it there", f)
        self.assertIn("from the container&#x27;s variable", f)
        # a saved one still gets its field
        self.assertIn("name='appkey~TAUTULLI_API_KEY'", S.wiz_key_field(dict(row, state="saved"), "appkey~"))

    # ---------------------------------------------------------------- 3.F8
    def test_a_cards_save_and_test_comes_back_to_the_card(self):
        code, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD, "card": "seerr"})
        self.assertEqual(code, 303)
        loc = h["Location"]
        self.assertTrue(loc.startswith("/settings?tab=integrations&open=seerr&msg="), loc)
        self.assertTrue(loc.endswith("#int-seerr"))
        self.assertTrue(self.words(h).startswith("Seerr API key saved and tested."))
        code, _, h = self.post("/settings/test", {"env": "SEERR_API_KEY", "card": "seerr"})
        self.assertTrue(h["Location"].startswith("/settings?tab=integrations&open=seerr&msg="))
        # a card name that isn't a card is ignored: back to Keys
        _, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD, "card": "/evil"})
        self.assertTrue(h["Location"].startswith("/settings?tab=keys&msg="), h["Location"])
        # a refusal from a card goes back to the card too
        _, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": "", "card": "seerr"})
        self.assertIn("&open=seerr&error=", h["Location"])

    # ---------------------------------------------------------------- 6.F2
    def test_an_empty_field_is_refused_by_name_back_at_its_row(self):
        code, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": ""})
        self.assertEqual(code, 303)
        self.assertEqual(self.words(h), "Paste the Seerr API key first.")
        self.assertTrue(h["Location"].endswith("#key-SEERR_API_KEY"), h["Location"])
        self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD})
        _, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": "  "})
        self.assertEqual(self.words(h), "Paste the Seerr API key first. To check the saved one, press Test.")
        self.assertEqual(self.stored("SEERR_API_KEY")["value"], OLD)
        page = self.req("GET", "/settings?tab=keys", self.ck)[1].decode()
        self.assertIn("required maxlength=512", row_of(page, "SEERR_API_KEY"))

    # ---------------------------------------------------------------- 6.F1
    def test_a_notification_url_is_saved_not_tested(self):
        page = self.req("GET", "/settings?tab=keys", self.ck)[1].decode()
        r = row_of(page, "NTFY_URL")
        self.assertIn("placeholder='paste the URL'", r)
        self.assertIn(">Save</button>", r)
        self.assertNotIn("Save and test", r)
        self.assertNotIn("action='/settings/test'", r)
        _, _, h = self.post("/settings/key", {"env": "NTFY_URL", "value": "https://ntfy.example/made-up-topic"})
        w = self.words(h)
        self.assertTrue(w.startswith("Notifications: ntfy URL saved. Nothing was sent to test it"), w)
        self.assertNotIn("works", w)
        self.assertEqual(self.runs, [])                                   # no test ran
        page = self.req("GET", "/settings?tab=keys", self.ck)[1].decode()
        r = row_of(page, "NTFY_URL")
        self.assertIn("not tested here: Send test on Notifications sends one", r)
        self.assertIn("href='/settings?tab=notifications#notify-targets'", r)
        self.assertIn("Notifications → Send test", S.FLASH_FIXES["notify_test"][1])
        _, _, h = self.post("/settings/test", {"env": "NTFY_URL"})
        self.assertIn("isn't tested here: press Send test", self.words(h))

    # ---------------------------------------------------------------- 4.10
    def test_a_key_set_in_the_container_has_no_field(self):
        with mock.patch.dict(os.environ, {"SEERR_API_KEY": "k" * 32}):
            page = self.req("GET", "/settings?tab=keys", self.ck)[1].decode()
            r = row_of(page, "SEERR_API_KEY")
            self.assertNotIn("type=password", r)
            self.assertNotIn("Save and test", r)
            self.assertIn("Set in the container (Unraid: Docker → Optimizearr → Edit → SEERR_API_KEY). Change or "
                          "clear it there", r)
            self.assertIn("action='/settings/test'", r)
            self.assertIn("set in the container", r)
            with self.assertRaisesRegex(ValueError, "is set in the container, which wins"):
                self.svc.save_key("SEERR_API_KEY", OLD)
            _, _, h = self.post("/settings/key", {"env": "SEERR_API_KEY", "value": OLD})
            self.assertIn("change or clear it there", self.words(h))
            self.assertIsNone(self.stored("SEERR_API_KEY"))
            card = S._integration_card("seerr", self.svc.cfg["seerr"], None, None,
                                       keys=[r_ for r_ in self.svc.key_rows() if r_["kind"] == "seerr"])
        self.assertNotIn("type=password", card.split("class=keyforms")[1])
        self.assertIn("Change or clear it there", card)

    # ---------------------------------------------------------------- 4.F32, 7.F7
    def test_remove_names_what_reads_the_key_and_the_flash_names_the_service(self):
        self.svc.save_key("PLEX_TOKEN", "plex-token-0123456789")
        code, body, _ = self.post("/settings/remove", {"env": "PLEX_TOKEN"})
        b = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("What reads it, and stops working until a key is saved again:", b)
        self.assertIn("the Plex check job", b.replace("&#x27;", "'"))
        self.assertIn("Leaving Soon", b)
        self.assertNotIn("Jobs that need it fail", b)
        _, _, h = self.post("/settings/remove", {"env": "PLEX_TOKEN", "confirmed": "1", "ctok": _testenv.ctok(body)})
        self.assertEqual(self.words(h), "Plex token removed from the saved keys.")
        # one reader: no "1 things", and the list is below the sentence
        self.svc.cfg["bazarr"] = {"url": "http://bz:6767", "api_key_env": "BAZARR_API_KEY"}
        self.svc.save_key("BAZARR_API_KEY", "bazarr-key-0123456789")
        b = self.post("/settings/remove", {"env": "BAZARR_API_KEY"})[1].decode()
        self.assertIn("Everything listed below stops working until you save it here again or set the variable on "
                      "the container.", b)
        self.assertNotIn("things listed", b)
        self.assertNotIn("Nothing reads it", b)

    def test_every_key_kind_names_what_reads_it(self):
        """4.F32: Remove… never says "Nothing reads it" for a key the config names (cross-seed, Unpackerr too)"""
        c = {"plex": {"url": "http://p"}, "tautulli": {"url": "http://t", "api_key_env": "TAUTULLI_API_KEY"},
             "jellyfin": {"url": "http://j"}, "emby": {"url": "http://e"},
             "seerr": {"url": "http://s", "api_key_env": "SEERR_API_KEY"},
             "bazarr": {"url": "http://b", "api_key_env": "BAZARR_API_KEY"},
             "sab": {"url": "http://sab", "api_key_env": "SAB_API_KEY"},
             "qbit": {"url": "http://q", "api_key_env": "QBIT_API_KEY"},
             "transmission": {"url": "http://tr", "user_env": "TR_USER", "pass_env": "TR_PASSWORD"},
             "deluge": {"url": "http://d", "pass_env": "DELUGE_PASSWORD"},
             "rtorrent": {"url": "http://rt", "pass_env": "RT_PASSWORD"},
             "nzbget": {"url": "http://n", "pass_env": "NZBGET_PASSWORD"},
             "notify": {"targets": [{"type": "ntfy", "url_env": "NTFY_URL"}]},
             "cross_seed": {"url": "http://x:2468", "api_key_env": "CROSS_SEED_API_KEY"},
             "unpackerr": {"url": "http://u:5656", "api_key_env": "UNPACKERR_API_KEY"},
             "prowlarr": {"url": "http://pr", "api_key_env": "PROWLARR_API_KEY"},
             "connection": {"method": "static"},
             "instances": {"radarr": {"app": "radarr", "url": "http://r", "api_key_env": "RADARR_API_KEY"}}}
        self.svc.cfg = c
        slots = T.secret_slots(c)
        kinds = {s_["kind"] for s_ in slots}
        self.assertTrue({"cross_seed", "unpackerr", "arr", "prowlarr", "notify", "plex"} <= kinds, kinds)
        for s_ in slots:
            self.assertTrue(self.svc.key_uses(s_["env"]), s_)
        self.assertIn("the cross-seed search after an upgrade (when it is turned on)",
                      self.svc.key_uses("CROSS_SEED_API_KEY"))
        self.assertIn("queue cleaning's wait while Unpackerr is still unpacking", self.svc.key_uses("UNPACKERR_API_KEY"))
        self.svc.save_key("CROSS_SEED_API_KEY", "cross-seed-key-0123456789")
        b = self.post("/settings/remove", {"env": "CROSS_SEED_API_KEY"})[1].decode()
        self.assertNotIn("Nothing reads it", b)
        self.assertIn("cross-seed search after an upgrade", b)


class Rows(unittest.TestCase):
    ROW = {"env": "SEERR_API_KEY", "kind": "seerr", "labels": ["Seerr API key"], "urls": ["http://s"]}

    def test_the_state_says_whether_the_key_works(self):
        """2.7: green works (tested when), gray not tested yet, red last test failed"""
        now = S.datetime.datetime.now()
        t = (now - S.datetime.timedelta(hours=2)).isoformat()
        saved = dict(self.ROW, state="saved", saved=(now - S.datetime.timedelta(days=3)).isoformat())
        cls, w = S.key_pill(dict(saved, test={"at": t, "ok": True}))
        self.assertEqual(cls, "ok")
        self.assertIn("works (tested 2 h ago)", w)
        cls, w = S.key_pill(saved)
        self.assertEqual((cls, w.endswith("· not tested yet")), ("mut", True))
        cls, w = S.key_pill(dict(saved, test={"at": t, "ok": False}))
        self.assertEqual(cls, "bad")
        self.assertIn("last test failed", w)
        self.assertEqual(S.key_pill(dict(self.ROW, state="unset"))[0], "mut")

    def test_cards_have_a_plain_test_button(self):
        card = S._integration_card("seerr", {"url": "http://s", "api_key_env": "SEERR_API_KEY"}, None, None,
                                   keys=[dict(self.ROW, state="saved")])
        self.assertIn("action='/settings/test'", card)
        self.assertIn("name='card' value='seerr'", card)
        self.assertIn(">Test</button>", card)
        unset = S._integration_card("seerr", {"url": "http://s", "api_key_env": "SEERR_API_KEY"}, None, None,
                                    keys=[dict(self.ROW, state="unset")])
        self.assertNotIn("action='/settings/test'", unset)                # nothing saved: nothing to test

    def test_client_cards_show_the_apps_check(self):
        """5.19"""
        at = S.datetime.datetime.now().isoformat()
        ok = S._integration_card("qbit", {"url": "http://qb:8080"}, None, None,
                                 check={"ok": True, "at": at, "why": ""})
        self.assertIn("<span class='pill p-ok'", ok.split("</summary>")[0])
        self.assertIn(">Answered just now</span>", ok)
        bad = S._integration_card("sab", {"url": "http://sab", "api_key_env": "SAB_API_KEY"}, None, None,
                                  check={"ok": False, "at": at, "why": "not reachable"})
        self.assertIn("Last check failed", bad)
        self.assertIn("not reachable", bad)
        ng = S._integration_card("nzbget", {"url": "http://ng:6789"}, None, None)
        self.assertIn("Test the connection", ng)
        self.assertIn("nzbget", S.CLIENT_TEST_KINDS)

        class Svc:
            def report(self, n):
                return {"at": at, "download_clients": [{"kind": "qbit", "ok": True, "version": "v5"},
                                                       {"kind": "nzbget", "ok": False, "why": "HTTP 401"}]}
        self.assertEqual(set(S.client_checks(Svc())), {"qbit", "nzbget"})

    def test_local_libraries_get_grayed_rows(self):
        """5.4"""
        view = {"static": False, "modes": {"radarr-4k": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}}
        out = S.render_settings([], "password", tab="keys", view=view)
        self.assertIn("Read from Radarr&#x27;s own settings: nothing to paste ✓", out)
        self.assertIn("Sonarr API key (library: sonarr)", out)
        self.assertNotIn("Nothing needs a key yet", out)
        self.assertNotIn("klocal", S.render_settings([], "password", tab="keys", view={"static": True}))

    def test_ssh_grayed_rows_say_read_over_ssh(self):
        """5.4: "this server" only for a local connection"""
        view = {"static": False, "method": "ssh", "modes": {"radarr": {"app": "radarr"}}}
        out = S.render_key_table([], "password", view)
        self.assertIn("read over ssh", out)
        self.assertNotIn("found on this server", out)
        self.assertIn("found on this server", S.render_key_table([], "password", dict(view, method="local")))

    def test_container_words_show_with_no_page_login(self):
        row = dict(self.ROW, state="env", labels=["Seerr API key"])
        out = S.render_key_table([row], None, {"static": True})
        self.assertIn("Set in the container (Unraid: Docker → Optimizearr → Edit → SEERR_API_KEY)", out)
        self.assertNotIn("<form", out)
        withauth = S.render_key_table([row], "password", {"static": True})
        self.assertEqual(withauth.count("Set in the container"), 1)
        self.assertIn("action='/settings/test'", withauth)

    def test_a_deluge_user_name_gets_its_own_words(self):
        self.assertEqual(S.key_where_words({"kind": "deluge", "labels": ["Deluge user name"]}),
                         S.KEY_DELUGE_USER_WHERE)
        self.assertNotIn("password of Deluge", S.KEY_DELUGE_USER_WHERE)
        self.assertIn("password of Deluge", S.key_where_words({"kind": "deluge", "labels": ["Deluge password"]}))

    def test_where_to_find_each_key(self):
        """6.7"""
        self.assertIn("X-Plex-Token=", S.key_where_words({"kind": "plex", "labels": ["Plex token"]}))
        self.assertEqual(S.key_where_words({"kind": "tautulli", "labels": ["Tautulli API key"]}),
                         "In Tautulli: Settings → Web Interface → API Key.")
        self.assertEqual(S.key_where_words({"kind": "arr", "app": "sonarr", "labels": ["x"]}),
                         "In Sonarr: Settings → General → API Key.")
        self.assertIn("web page", S.key_where_words({"kind": "qbit", "labels": ["qBittorrent password"]}))
        self.assertEqual(S.key_where_words({"kind": "notify", "labels": ["Notifications: ntfy URL"]}), "")

    def test_the_variable_is_under_more_and_leftovers_name_their_app(self):
        """6.8"""
        out = S.render_settings([dict(self.ROW, state="saved")], "password", tab="keys",
                                view={"static": True, "unused_keys": [{"env": "RADARR_4K_API_KEY"}]})
        self.assertNotIn("<th>Variable</th><th>Address", out)
        r = row_of(out, "SEERR_API_KEY")
        self.assertIn("<details class=kmore><summary>More</summary><p>Variable: <code>SEERR_<wbr>API_<wbr>KEY</code>", r)
        self.assertIn("Radarr <span class=mut>(going by its name)</span>", out)
        self.assertEqual(S.key_app_guess("QBIT_PASSWORD"), "qBittorrent")
        self.assertIsNone(S.key_app_guess("MY_THING"))

    def test_labels_name_the_app_and_the_library(self):
        """6.15 (+ext): labels, and every reader of a label still finds the library"""
        c = {"connection": {"method": "static"},
             "instances": {"radarr-4k": {"app": "radarr", "url": "http://r", "api_key_env": "R4K_KEY"}},
             "bazarr": {"url": "http://b", "api_key_env": "BZ_KEY"}}
        labels = {s["env"]: s["label"] for s in T.secret_slots(c)}
        self.assertEqual(labels["R4K_KEY"], "Radarr API key (library: radarr-4k)")
        self.assertEqual(labels["BZ_KEY"], "Bazarr API key")
        two = dict(c, bazarr=[{"name": "bazarr", "url": "http://b", "api_key_env": "BZ_KEY"},
                              {"name": "kr", "url": "http://k", "api_key_env": "BZ2_KEY"}])
        self.assertEqual({s["env"]: s["label"] for s in T.secret_slots(two)}["BZ2_KEY"],
                         "Bazarr API key (server: kr)")
        self.assertEqual(T.slot_library(labels["R4K_KEY"]), "radarr-4k")
        self.assertEqual(T.slot_app({"kind": "arr", "label": labels["R4K_KEY"]})[0], "radarr-4k")
        self.assertEqual(S.key_row_scope({"kind": "arr", "labels": [labels["R4K_KEY"]]}), (None, "radarr-4k"))
        w = S.key_test_words(["OK     Radarr API key (library: radarr-4k): Radarr 5.2 answered",
                              "TEST KEY: OK R4K_KEY"])
        self.assertEqual(w, "Radarr API key (library: radarr-4k) works: Radarr 5.2 answered.")
        html_ = S.conn_test_html("Radarr API key (library: radarr-4k) failed the test: Radarr refused the key.")
        self.assertNotIn("library: radarr-4k", html_)
        self.assertIn("too short for an API key", S.short_key_words({"kind": "arr", "label": labels["R4K_KEY"],
                                                                     "app": "radarr"}))

    def test_a_clients_rows_are_grouped(self):
        """6.16"""
        rows = [{"env": e, "kind": "qbit", "labels": [f"qBittorrent {w}"], "urls": ["http://q"], "state": "unset"}
                for e, w in (("QBIT_API_KEY", "API key"), ("QBIT_USER", "user name"), ("QBIT_PASSWORD", "password"))]
        out = S.render_settings(rows, "password", tab="keys")
        self.assertEqual(out.count("<tr class=kgrp>"), 1)
        self.assertIn("qBittorrent: an API key, or its user name and password", out)
        self.assertLess(out.index("<tr class=kgrp>"), out.index("<tr id='key-QBIT_API_KEY'>"))
        self.assertIn("Only for qBittorrent 5.2 or later", row_of(out, "QBIT_API_KEY"))
        self.assertIn("placeholder='type the user name'", row_of(out, "QBIT_USER"))

    def test_the_keys_lead(self):
        """7.21"""
        self.assertIn("Save and test stores the key here and tries it once", S.SETTINGS_TAB_LEAD["keys"])
        self.assertNotIn("only tests it", S.SETTINGS_TAB_LEAD["keys"])

    def test_save_words_lead_with_the_service(self):
        """7.F7"""
        r = {"env": "PLEX_TOKEN", "kind": "plex", "labels": ["Plex token"]}
        w = S.key_save_words(r, True, ["OK     Plex token: Plex answered (3 libraries)", "TEST KEY: OK PLEX_TOKEN"],
                             False)
        self.assertEqual(w, "Plex token saved and tested. Plex answered (3 libraries)")
        self.assertNotIn("PLEX_TOKEN", w)


class Css(unittest.TestCase):
    def test_the_card_field_keeps_its_height(self):
        """6.4: the column label's flex basis no longer becomes the field's height"""
        self.assertEqual(css_winner("div.keyforms form.keyform input[type=password]",
                                    "form.keyform input[type=password]", "flex"),
                         "div.keyforms form.keyform input[type=password]")
        self.assertEqual(css_winner("div.keyforms form.keyform input[type=password]", "form.keyform label>input",
                                    "flex"), "div.keyforms form.keyform input[type=password]")

    def test_key_fields_have_one_width_on_a_wide_screen(self):
        """2.F14"""
        sel = "table.keyst td.act .acts>form.keyform input[type=password]"
        self.assertEqual(css_winner(sel, "td.act .acts>form.keyform input[type=password]", "flex",
                                    media="(min-width:87.5625em)"), sel)


class BigDemo(unittest.TestCase):
    """built for this class only: while a demo is live no test may open a connection (the page tests above do)"""

    @classmethod
    def setUpClass(cls):
        global DEMO
        from _bigdemo import big_demo
        DEMO = big_demo()

    @classmethod
    def tearDownClass(cls):
        global DEMO
        if DEMO:
            DEMO.close()
            DEMO = None

    def test_keys_page_states(self):
        st, page = demo_get("/settings?tab=keys")
        self.assertEqual(st, 200)
        self.assertIn("works (tested 2 h ago)", page)
        # K3: never tested, but the Apps check (or the Usenet check) read SABnzbd with it since: it works, said by
        # the job that read it last
        self.assertRegex(row_of(page, "SAB_API_KEY"), r"· works \((Apps|Usenet) check read it ")
        self.assertIn("class='ok kst'", row_of(page, "SAB_API_KEY"))
        self.assertIn("last test failed", row_of(page, "TAUTULLI_API_KEY"))
        self.assertIn("nothing to paste ✓", page)                     # 5.4: the local connection's libraries
        self.assertIn("Tautulli <span class=mut>(going by its name)</span>", page)

    def test_client_cards_show_the_apps_check(self):
        st, page = demo_get("/settings?tab=integrations")
        qb = page[page.index("id='int-qbit'"):].split("</summary>")[0]
        self.assertIn(">Answered", qb)


if __name__ == "__main__":
    unittest.main()
