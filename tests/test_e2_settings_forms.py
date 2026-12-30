"""1.0.8 (E2): Settings, Help and Leaving Soon forms. One card's Save sends only that card's fields and says so
("Saves this card only", "Saved at 14:05"); General's Theme and Page width are one card with one Save; Report only
leads General; Keys folds the libraries' own keys into one row, Test beside the state and Remove… in More; the
Schedule's folds name what is off; Webhooks' Create waits as a link; Libraries' Read only and 4K rows; Torrent jobs'
switches as one list; Notifications' empty sections one line; Help's words under letter headings; glossary links;
Leaving Soon's step 2 a button with its red confirm (B31); one Settings nav at a time (C11).
Offline: made-up data, a real page server on 127.0.0.1 for the flows."""
import datetime, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402


def forms(h):
    return [m.group(0) for m in S._CONFIG_FORM_RX.finditer(h)]


class CardSaves(unittest.TestCase):
    """C5: every card is its own form; the save row says so where a tab has more than one"""

    def test_marks_only_with_two_or_more_save_rows(self):
        one = ("<form method=post action='/settings/config'><input type=hidden name=section value=notify>"
               "<div class=saverow><button>Save…</button></div></form>")
        self.assertEqual(S.card_save_marks(one, "notifications"), one)
        two = one + one.replace("value=notify", "value=notify_add")
        got = S.card_save_marks(two, "notifications")
        self.assertEqual(got.count("<span class='mut cardonly'>Saves this card only</span>"), 2)

    def test_saved_at_on_the_card_that_was_saved(self):
        now = datetime.datetime(2026, 12, 16, 15, 0)
        h = ("<form method=post action='/settings/config'><input type=hidden name=section value=general>"
             "<div class=saverow><button>Save general…</button></div></form>"
             "<form method=post action='/settings/config'><input type=hidden name=section value=connection>"
             "<div class=saverow><button>Save connection…</button></div></form>")
        got = S.card_save_marks(h, "general", {"general:general:": "2026-12-16T14:05:09"}, now)
        a, b = forms(got)
        self.assertIn("<span class='ok cardsaved' role=status>Saved at 14:05</span>", a)
        self.assertNotIn("cardsaved", b)
        other_day = S.card_save_marks(h, "general", {"general:general:": "2026-12-03T09:30:00"}, now)
        self.assertIn("Saved 3 Dec, 09:30", other_day)
        # a key the page and the save agree on: the tab, the section and the block, switch or library
        self.assertEqual(S.card_save_key({"section": "integration", "block": "plex"}, "integrations"),
                         "integrations:integration:plex")
        self.assertEqual(S.card_save_key({"section": "writer_switch", "switch": "x.y"}, "rules"), "rules:writer_switch:x.y")

    def test_each_general_card_posts_only_its_own_section(self):
        v = {"report_only": False, "ui_theme": "dark", "allowed_hosts": [], "method": "static"}
        h = S.render_config_tab("general", v, True)
        fs = [f for f in forms(h) if "<div class=saverow>" in f]
        self.assertGreaterEqual(len(fs), 3)
        for f in fs:
            self.assertEqual(f.count("name=section value="), 1, f[:200])     # one section a form, never two
            self.assertIn("Saves this card only", f)
        self.assertEqual(h.count("<form"), h.count("</form>"))


class Served(VR.Base):
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_c5_save_says_which_card_and_the_card_says_when(self):
        self.go()
        ck = self.set_password()
        form = {"section": "general", "ui_theme": "light", "update_check_shown": "1", "allowed_hosts": ""}
        page = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("name=confirmed value=1", page)
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertNotIn("Set-Cookie", h)                       # no page width in the form: no cookie
        self.assertEqual(self.live()["service"]["ui_theme"], "light")
        tab = self.req("GET", h["Location"].split("#")[0], self.html(ck))[1].decode()
        self.assertIn("Only the General card was saved; other cards are as they were.", tab)
        gen = [f for f in forms(tab) if "name=section value=general" in f][0]
        self.assertRegex(gen, r"<span class='ok cardsaved' role=status>Saved at \d\d:\d\d</span>")
        conn = [f for f in forms(tab) if "name=section value=connection" in f][0]
        self.assertNotIn("cardsaved", conn)

    def test_c20_page_width_is_a_field_of_the_general_card(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=general", self.html(ck))[1].decode()
        gen = [f for f in forms(tab) if "name=section value=general" in f][0]
        self.assertIn("<select name=width>", gen)
        self.assertIn("<select name=ui_theme>", gen)
        self.assertNotIn("id=page-width-card", tab)               # no card of its own, no Set button
        self.assertNotIn("<button>Set</button>", tab)
        before = _testenv.read(self.svc.config_path)
        # only the width changed: set at once (it is no config), no confirm page, the config untouched
        form = {"section": "general", "ui_theme": "dark", "update_check_shown": "1", "allowed_hosts": "",
                "width": "full"}
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        self.assertEqual(code, 303)
        self.assertIn("oa_wide=1", h["Set-Cookie"])
        self.assertIn("SameSite=Strict", h["Set-Cookie"])
        self.assertIn("msg=", h["Location"])
        self.assertEqual(_testenv.read(self.svc.config_path), before)
        # the same width again: nothing to set, nothing to save
        wide = self.html(dict(ck, Cookie=ck["Cookie"] + "; oa_wide=1"))
        code, body, h = self.req("POST", S.CONFIG_POST, wide, form)
        self.assertNotIn("Set-Cookie", h)
        # width and theme: the confirm page sets no cookie; the confirmed save sets it with its answer
        both = dict(form, ui_theme="light", width="normal")
        code, body, h = self.req("POST", S.CONFIG_POST, wide, both)
        self.assertEqual(code, 200)
        self.assertNotIn("Set-Cookie", h)
        self.assertNotIn("name=width value", body.decode().split("<form", 1)[0])
        code, _, h = self.req("POST", S.CONFIG_POST, wide, dict(both, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertIn("oa_wide=; ", h["Set-Cookie"])
        self.assertEqual(self.live()["service"]["ui_theme"], "light")
        self.assertNotIn("width", json.dumps(self.live().get("service") or {}))
        # anything but normal or full is refused, nothing saved
        code, _, h = self.req("POST", S.CONFIG_POST, wide, dict(form, width="huge"))
        self.assertIn("error=", h["Location"])
        self.assertNotIn("Set-Cookie", h)

    def test_c19_report_only_leads_general(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=general", self.html(ck))[1].decode()
        self.assertLess(tab.index("id=report-only"), tab.index("id=general-card"))
        self.assertIn("<h2>Pause all changes <span class='pill p-ok'>off: writers send as usual</span></h2>", tab)
        self.assertIn("href='/help#pause-all-changes'", tab)

    def test_b31_leaving_soon_switch_from_its_steps(self):
        self.go()
        ck = self.set_password()
        page = self.req("GET", "/leaving-soon", self.html(ck))[1].decode()
        steps = page[page.index("id=ls-steps"):page.index("</ol>", page.index("id=ls-steps"))]
        self.assertNotIn("config file", steps)
        # no library yet: the config check would refuse it, so step 2 waits for step 1 (and a refusal says so)
        self.assertNotIn("Turn Leaving Soon on…</button>", steps)
        self.assertIn("Its button appears here once step 1 has a library.", steps)
        form = {"section": "writer_switch", "switch": "leaving_soon.enabled", "enabled": "on", "from": "leaving-soon"}
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        self.assertTrue(h["Location"].startswith("/leaving-soon?error="), h["Location"])
        self.assertIsNot((self.live().get("leaving_soon") or {}).get("enabled"), True)
        # with a library set, the button and its red confirm
        c = self.live()
        c["leaving_soon"] = {"libraries": {"radarr": {"section": "Movies", "watched_more_than_days": 365}}}
        c["plex"] = {"url": "http://plex.example:32400", "token_env": "PLEX_TOKEN"}
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        # (the page's own view of the libraries comes from its job's state; the steps themselves:)
        steps = S.ls_off_steps({"libraries": ["radarr"], "auth": True})
        self.assertIn("name='from' value='leaving-soon'><button class='small amber'>Turn Leaving Soon on…</button>",
                      steps)
        self.assertNotIn("Turn Leaving Soon on…</button>", S.ls_off_steps({"libraries": ["radarr"], "auth": False}))
        body = self.req("POST", S.CONFIG_POST, self.html(ck), form)[1].decode()
        self.assertIn("class='dlg dlg-bad'", body)                       # the red confirm
        self.assertIn("name=understood value=1 required", body)          # with its tick box
        self.assertIn(">Turn Leaving Soon on?</h2>", body)
        self.assertIn("Deleting has its own button", S.RULE_SWITCH_WORDS["leaving_soon.enabled"][0])
        self.assertIn("href='/leaving-soon#ls-steps'", body)             # Cancel goes back to the steps
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertTrue(h["Location"].startswith("/leaving-soon?error="), h["Location"])     # no tick: refused
        self.assertIsNot((self.live().get("leaving_soon") or {}).get("enabled"), True)
        _, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), _testenv.with_ctok(
            self.req, S.CONFIG_POST, self.html(ck), dict(form, confirmed="1", understood="1")))
        self.assertTrue(h["Location"].startswith("/leaving-soon?msg="), h["Location"])       # back to its page
        self.assertIs(self.live()["leaving_soon"]["enabled"], True)
        self.assertEqual(self.live()["leaving_soon"]["libraries"]["radarr"]["section"], "Movies")

    def test_b31_switch_sets_only_its_key(self):
        cfg = {"leaving_soon": {"grace_days": 9, "libraries": {"radarr": {"section": "Movies"}}}}
        mut, _ = S.writer_switch_mutation({"switch": "leaving_soon.enabled", "enabled": "on"}, cfg)
        c = json.loads(json.dumps(cfg))
        mut(c)
        self.assertEqual(c["leaving_soon"], {"grace_days": 9, "libraries": {"radarr": {"section": "Movies"}},
                                             "enabled": True})
        self.assertIn(("leaving_soon", "enabled"), S.WRITER_SWITCH_KEYS)
        self.assertIn("leaving_soon.enabled", S.PAGE_SWITCHES)
        off = S.writer_switch_confirm_text("leaving_soon.enabled", "off", cfg)
        self.assertIn("Turn Leaving Soon off?</h2>", off)
        on = S.writer_switch_confirm_text("leaving_soon.enabled", "on", cfg)
        self.assertIn("after the grace period (9 days)", on.lower())
        self.assertIn("Nothing is deleted", on)
        self.assertEqual(S.settings_form_back({"section": "writer_switch", "switch": "leaving_soon.enabled",
                                               "from": "leaving-soon"}, "rules"), "/leaving-soon#ls-steps")
        self.assertIn("int-leaving_soon", S.settings_form_back({"section": "writer_switch",
                                                                "switch": "leaving_soon.enabled"}, "rules"))
        # its card on Settings → Rules shows the same switch
        card = S._integration_card("leaving_soon", {"libraries": {"radarr": {"section": "Movies"}}}, None, None,
                                   switches={"leaving_soon.enabled": False}, rule_on="off")
        self.assertIn("name='switch' value='leaving_soon.enabled'", card)
        self.assertIn("Turn Leaving Soon on…", card)


class Pages(unittest.TestCase):
    def test_c9_c15_keys(self):
        rows = [{"env": "PLEX_TOKEN", "labels": ["Plex token"], "urls": ["http://x:32400"], "state": "saved",
                 "saved": "2026-12-01T10:00:00Z", "kind": "plex"}]
        view = {"static": False, "modes": {"radarr": {"app": "radarr"}, "radarr-4k": {"app": "radarr"},
                                           "sonarr": {"app": "sonarr"}}}
        h = S.render_key_table(rows, "password", view)
        self.assertEqual(h.count("<tr class=klocal"), 1)                  # one row for the libraries' keys
        self.assertIn("3 Radarr and Sonarr keys: read from each app's own settings on this server", S._u(h)
                      if hasattr(S, "_u") else h.replace("&#x27;", "'"))
        self.assertIn("<li id='key-local-radarr-4k'>", h)
        self.assertLess(h.index("id='key-PLEX_TOKEN'"), h.index("id=key-local"))   # the row needing input first
        row = h[h.index("id='key-PLEX_TOKEN'"):h.index("</tr>", h.index("id='key-PLEX_TOKEN'"))]
        more = row[row.index("<details class=kmore>"):row.index("</details>", row.index("<details class=kmore>"))]
        self.assertIn(">Remove…</button>", more)                           # Remove… quiet, in More
        kst = row[row.index("kst'>"):]
        self.assertLess(kst.index(">Test</button>"), kst.index("</td>"))    # Test beside the state
        acts = row[row.index("<td class=act>"):]
        self.assertNotIn(">Remove…</button>", acts)
        self.assertIn("Save and test", acts)
        self.assertIn("table.keyst tr.klocal>td{grid-column:1/-1}", S.CSS)

    def test_c18_schedule_names_what_is_off(self):
        v = {"jobs": {"audit": {"enabled": False}, "fleet": {"enabled": True}}, "blocks": {}}
        h = S.render_config_tab("schedule", v, True)
        sums = re.findall(r"<span class='mut scnt'[^>]*>([^<]*)</span>", h)
        self.assertTrue(any("off:" in s and "Library audit" in s for s in sums), sums)
        self.assertIn("details.sched>summary>b{color:var(--hi)}", S.CSS)

    def test_c22_webhook_create_waits_as_a_link(self):
        h = S.render_webhooks([{"source": "jellyfin", "label": "Jellyfin", "set": False, "ready": False,
                                "count": 0}], "password")
        self.assertNotIn("<button disabled", h)
        self.assertIn("Set up Jellyfin →</a>", h)

    def test_c25_torrent_switches_one_list_labels_over_fields(self):
        h = S.render_torrent_jobs({"switches": {"qbit_writes.mover_pause.enabled": True}})
        self.assertIn("<table class=swlist>", h)
        self.assertEqual(h.count("<tr class=wswitch"), 3)
        self.assertIn("<span class='pill p-ok'>On</span>", h)
        self.assertEqual(h.count("<span class='pill p-mut'>Off</span>"), 4)      # their rows, and the two new cards (F19-7)
        self.assertIn("class=stackform", h)
        self.assertIn("#int-torrent_jobs form.stackform>label{display:grid;grid-template-columns:minmax(0,560px)", S.CSS)

    def test_c29_notifications_empty_sections_are_one_line(self):
        pv = {"digest": {"title": "t", "body": ["a"]}, "weekly": None}
        none = S.render_notify_preview(pv, 0)
        self.assertIn("<details class=hfold><summary>Show what a target would get</summary>", none)
        self.assertNotIn("<details", S.render_notify_preview(pv, 1))
        log = S.render_notify_log([], {})
        self.assertNotIn("<ul class=help>", log)
        self.assertIn("No notifications sent yet.", log)

    def test_c13_cloudflare_off_is_not_the_save_row(self):
        src = _testenv.service_source()
        self.assertIn("<div class=btnrow><button class='small sec'>Turn the Cloudflare cache off…</button></div>", src)
        self.assertNotIn("<div class=saverow><button class=small>Turn the Cloudflare cache off…", src)

    def test_c30_config_backups_meaning_first_older_folded(self):
        rows = [{"name": f"instances-202612{d:02d}-101010.json", "at": f"2026-12-{d:02d}T10:10:10",
                 "summary": f"Before a save: General, {d} changes", "size": 900} for d in range(15, 7, -1)]
        h = S.render_config_backups(rows)
        self.assertIn("<th>what replaced it</th><th>taken</th>", h)
        self.assertNotIn("<th>backup</th>", h)
        self.assertIn("Before a save: General, 15 changes<div class='mut bkname'><code>instances-20261215", h)
        self.assertIn("<summary>Older backups (3)</summary>", h)
        self.assertNotIn("id=older-config-backups open", h)
        opened = S.render_config_backups(rows, {"name": rows[-1]["name"], "rows": []})
        self.assertIn("id=older-config-backups open", opened)

    def test_c27_help_letters(self):
        h = S.render_help()
        self.assertIn("<h3 class=glet id='g-a'>A</h3>", h)
        self.assertIn("<p class=gtop><a href='#words'>↑ Letters A–Z</a></p>", h)
        idx = S.help_index()
        self.assertEqual(len(re.findall(r"class=chip href='#g-|class='chip chipoff'", idx)), 26)
        self.assertIn("section#words dl.gloss dd{max-width:min(100%,96ch)}", S.CSS)
        for t, _ in S.GLOSSARY:                                       # every word still has its own anchor
            self.assertIn(f"<dt id='{S.gloss_id(t)}'>", h)

    def test_c28_terms_link_to_help(self):
        sched = S.render_config_tab("schedule", {"jobs": {}, "blocks": {}}, True)
        self.assertIn("<a class=gl href='/help#writers'", sched)
        self.assertIn("<a class=gl href='/help#findings'", sched)
        libs = S.render_config_tab("libraries", {"instances": {"radarr": ""}, "modes": {
            "radarr": {"app": "radarr", "mode": "protect", "kind": "protect"}}, "ladders": ["standard"]}, True)
        self.assertIn("<a class=gl href='/help#language-guards'", libs)
        self.assertIn("<a class=gl href='/help#read-only-and-managed'", libs)

    def test_c4_saving_words_and_types_before_the_rows(self):
        libs = S.render_config_tab("libraries", {"instances": {"radarr": ""}, "modes": {
            "radarr": {"app": "radarr", "mode": "tiered", "kind": "tiered"}}, "ladders": ["standard"]}, True)
        self.assertLess(libs.index("How saving works:"), libs.index("<table class=libs>"))
        self.assertLess(libs.index("<summary>What do these types do?</summary>"), libs.index("<table class=libs>"))
        self.assertIn("id=libraries-card", libs)
        self.assertIn(":is(section#libraries-card,section#schedule-card){overflow:visible}", S.CSS)
        self.assertIn("@media (max-width:47.5em){:is(section#libraries-card,section#schedule-card) form .saverow"
                      "{position:sticky;", S.CSS)
        self.assertIn("<span class=othl>Other profiles to score</span>", S.libraries_profiles_cell(
            "radarr", {"mode": "tiered", "score_profiles": []}, [{"name": "HD", "scored": 1}]))
        # F17: per-title copies are switches, as language guards is
        self.assertRegex(libs, r"name='vk~radarr~0' value='Keep' class=sw")

    def test_c11_one_settings_nav_and_a_wrapping_tab_row(self):
        self.assertIn("@media (min-width:64em){div.hub[aria-label='Settings pages']{display:none}}", S.CSS)
        self.assertIn("@media (max-width:63.9375em){div.hub[aria-label='Settings pages']{flex-wrap:wrap;", S.CSS)
        # the sidebar keeps the tabs (one link each), the page keeps its row for narrower windows
        nav = S.page("Settings", "", current="/settings?tab=keys")
        for k, _ in S.SETTINGS_TABS:
            self.assertIn(f"href='/settings?tab={k}'", nav)


if __name__ == "__main__":
    unittest.main()
