"""Display details: local times, codec headings, the settings matrix's even
splits, Prowlarr's all-clear line, Space hogs and button sizes. Offline.
Run: python3 -m unittest tests.test_display -v"""
import datetime, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


class Times(unittest.TestCase):
    def test_arr_utc_time_shows_local(self):
        utc = datetime.datetime(2026, 12, 8, 3, 14, 15, tzinfo=datetime.timezone.utc)
        want = f"<time title='{utc.astimezone().strftime('%Y-%m-%d %H:%M')}'>"   # relative words, the full date on hover
        self.assertTrue(S._when("2026-12-08T03:14:15Z").startswith(want))
        self.assertTrue(S._when("2026-12-08T03:14:15.1234567Z").startswith(want))   # .NET's 7 fraction digits

    def test_local_and_non_times_unchanged(self):
        self.assertTrue(S._when("2026-12-08T09:30:00").startswith("<time title='2026-12-08 09:30'>"))
        self.assertEqual(S._when("soon"), "soon")
        self.assertEqual(S._when(None), "")
        self.assertEqual(S._when("<b>"), "&lt;b&gt;")

    def test_local_dt_fraction_lengths(self):
        for frac in ("1", "12", "123", "1234", "12345", "123456", "1234567"):
            self.assertIsNotNone(S.local_dt(f"2026-12-08T03:14:15.{frac}+00:00"), frac)


class CodecHeadings(unittest.TestCase):
    def test_codec_heading_keeps_small_x(self):
        html = S.page("T", "<table><tr><th class=num><a href='/x'>x265</a></th><th>x264 share</th><th>codec</th>"
                           "</tr><tr><td>x265</td><td>1</td><td>2</td></tr></table>")
        self.assertIn("<a href='/x'><span class=nc>x265</span></a>", html)
        self.assertIn("<th><span class=nc>x264</span> share</th>", html)
        self.assertIn("data-label='x265'", html.replace('"', "'"))            # the phone card's label stays plain
        self.assertNotIn("<td><span class=nc>", html)
        self.assertIn("th .nc{display:inline-block}", S.CSS)


class Matrix(unittest.TestCase):
    def test_even_split_on_a_setting_is_flagged(self):
        rep = {"instances": {
            "sonarr": {"app": "sonarr", "matrix": {"downloadPropersAndRepacks": "doNotPrefer", "roots": "/a"}},
            "sonarr-anime": {"app": "sonarr", "matrix": {"downloadPropersAndRepacks": "preferAndUpgrade",
                                                          "roots": "/b"}}}}
        html = S.render_matrix(rep)
        table, phone = html.split("<div class=mxphone>", 1)
        flagged = table.split("<details class=hmore>", 1)[0]                  # the flagged columns, before Every setting
        # both sides marked and named, neither amber (no check flags either), roots not flagged (1.0.4, 2.5)
        self.assertEqual(flagged.count("sonarr and sonarr-anime differ on this"), 2)
        self.assertEqual(phone.count("sonarr and sonarr-anime differ on this"), 2)    # the phone cards say the same
        self.assertNotIn("class='warn", flagged)
        self.assertIn("0 cells differ from their kind's majority.<br>2 where libraries of a kind split evenly.", html)
        self.assertIn("<table class=matrix>", html)

    def test_majority_still_wins_over_a_split(self):
        base = {"downloadPropersAndRepacks": "doNotPrefer"}
        rep = {"instances": {n: {"app": "radarr", "matrix": dict(base)} for n in ("a", "b")}}
        rep["instances"]["c"] = {"app": "radarr", "matrix": {"downloadPropersAndRepacks": "preferAndUpgrade"}}
        html = S.render_matrix(rep)
        self.assertIn("1 cell differs from their kind's majority.", html)
        self.assertNotIn("disagree on this", html)


class Prowlarr(unittest.TestCase):
    def test_clear_prowlarr_says_so(self):
        h = S.render_fleet({"instances": {}, "prowlarr": {"name": "prowlarr", "health": [], "findings": []}}, None, {})
        self.assertIn("Prowlarr's own checks are clear", h)
        h = S.render_fleet({"instances": {}, "prowlarr": {"name": "prowlarr", "error": "HTTP 401"}}, None, {})
        self.assertNotIn("checks are clear", h)


class SmallButtons(unittest.TestCase):          # was a second "Layout", which the later one hid: it never ran
    def test_small_buttons_and_fix_column(self):
        self.assertIn("button.small,form.small button", S.CSS)
        self.assertIn("table:has(td.act.fx) th.act{width:260px", S.CSS)
        self.assertIn("table.hogs td.q{white-space:nowrap}", S.CSS)


# ---------------------------------------------------------------------------------------------- visual pass
import subprocess  # noqa: E402
from unittest import mock  # noqa: E402
import arrtool as T  # noqa: E402
import test_decisions as D  # noqa: E402
import test_settings as TS  # noqa: E402


class ConfirmBeforeRemove(D.HttpBase):
    """Settings' key Remove and webhook Remove / Rotate go through a danger confirm, as the viewer token's Remove"""
    def start(self, token=None, **service):
        super().start(token, **service)
        self.svc.cfg.update(TS.cfg())
        self.svc.key_runner = lambda args: subprocess.CompletedProcess(args, 0, "TEST KEY: OK x\n", "")
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)

    def login(self):
        code, _, h = self.req("POST", "/settings/password", dict(self.origin, Accept="text/html"),
                              {"code": self.svc.setup_code(), "new": TS.PW, "again": TS.PW})
        self.assertEqual(code, 303)
        return dict(self.origin, Cookie=h["Set-Cookie"].split(";")[0])

    def test_key_remove_asks_first(self):
        self.start()
        ck = self.login()
        self.req("POST", "/settings/key", ck, {"env": "SEERR_API_KEY", "value": TS.KEY})
        page = self.req("GET", "/settings?tab=keys", ck)[1].decode()
        self.assertRegex(page, "<button class='small del' aria-label='Remove the saved [^']*…'>Remove…</button>")
        code, body, _ = self.req("POST", "/settings/remove", dict(ck, Accept="text/html"), {"env": "SEERR_API_KEY"})
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("dlg-warn", body)                     # 1.0.6 H1: the amber confirm (it can be saved again)
        self.assertRegex(body, "<button class='amber'>Remove the [^<]*</button>")
        self.assertIn("name=confirmed value=1", body)
        tok = _testenv.ctok(body)
        # K25: said once (Undo: none), and Cancel goes back to the key's row on Keys
        self.assertNotIn("This can&#x27;t be undone.", body)
        self.assertNotIn("This can't be undone.", body)
        self.assertIn("href='/settings?tab=keys#key-SEERR_API_KEY'>Cancel, back to Settings → Keys</a>", body)
        self.assertNotIn(TS.KEY, body)
        self.assertIn("SEERR_API_KEY", T.read_secrets(self.svc.secrets_path).get("keys"))   # nothing removed yet
        self.assertEqual(self.req("POST", "/settings/remove", ck, {"env": "SEERR_API_KEY"})[0], 400)   # API: no confirm
        self.assertIn("SEERR_API_KEY", T.read_secrets(self.svc.secrets_path).get("keys"))
        self.assertEqual(self.req("POST", "/settings/remove", {}, {"env": "SEERR_API_KEY", "confirmed": "1"})[0], 403)
        code, _, h = self.req("POST", "/settings/remove", dict(ck, Accept="text/html"),
                              {"env": "SEERR_API_KEY", "confirmed": "1", "ctok": tok})
        self.assertEqual(code, 303)
        self.assertNotIn("SEERR_API_KEY", T.read_secrets(self.svc.secrets_path).get("keys") or {})
        # a name that isn't saved is refused before any confirm page
        code, _, h = self.req("POST", "/settings/remove", dict(ck, Accept="text/html"), {"env": "<x>"})
        self.assertIn("error=", h["Location"])

    def test_webhook_remove_and_rotate_ask_first(self):
        self.start()
        ck = self.login()
        html = dict(ck, Accept="text/html")
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, html, {"source": "radarr", "action": "create"})[0], 200)
        hooks = lambda: (T.read_secrets(self.svc.secrets_path).get("webhooks") or {})   # noqa: E731
        before = json_dump(hooks())
        page = self.req("GET", "/settings?tab=integrations", ck)[1].decode()        # Webhooks: on Integrations
        self.assertIn(">Rotate…</button>", page)
        self.assertIn("<button class='del' aria-label='Remove the Radarr webhook…'>Remove…</button>", page)
        toks = {}
        for action, label, tone, cls in (("remove", "Remove the Radarr webhook", "dlg-bad", "danger"),
                                         ("rotate", "Make a new Radarr URL", "dlg-warn", "amber")):   # 1.0.6 H1
            code, body, _ = self.req("POST", S.WEBHOOK_POST, html, {"source": "radarr", "action": action})
            body = body.decode()
            self.assertEqual(code, 200)
            self.assertIn(tone, body)
            self.assertIn(f"<button class='{cls}'>{label}</button>", body)
            self.assertNotIn("/api/webhooks/radarr/", body)                     # no new URL made yet
            self.assertEqual(json_dump(hooks()), before, action)               # nothing changed yet
            self.assertEqual(self.req("POST", S.WEBHOOK_POST, ck, {"source": "radarr", "action": action})[0], 400)
            self.assertEqual(json_dump(hooks()), before, action)
            toks[action] = _testenv.ctok(body)
        code, body, _ = self.req("POST", S.WEBHOOK_POST, html, {"source": "radarr", "action": "rotate",
                                                                 "confirmed": "1", "ctok": toks["rotate"]})
        self.assertIn("/api/webhooks/radarr/", body.decode())
        self.assertNotEqual(json_dump(hooks()), before)
        code, _, h = self.req("POST", S.WEBHOOK_POST, html, {"source": "radarr", "action": "remove", "confirmed": "1",
                                                              "ctok": toks["remove"]})
        self.assertEqual(code, 303)
        self.assertNotIn("radarr", hooks())
        self.assertEqual(self.req("POST", S.WEBHOOK_POST, html, {"source": "nzbget", "action": "remove"})[2]
                         .get("Location", "").count("error="), 1)


def json_dump(x):
    import json
    return json.dumps(x, sort_keys=True)


class Buttons(unittest.TestCase):
    def test_one_compact_size_in_action_rows(self):
        self.assertIn("height:28px;padding:0 10px;font-size:12px", S.CSS)
        for sel in (".revnav button", "form.bulk button", ".ssn-acts button", "td.act button", "a.btn",
                    "details.hide>summary"):
            self.assertIn(sel, S.CSS)
        self.assertIn(":is(.acts,.ssn-acts,.revnav,form.bulk,td.act) :is(input:not([type=checkbox])", S.CSS)

    def test_open_menu_floats_and_the_row_stays(self):
        self.assertIn("details.hide,details.hide[open]{display:inline-block", S.CSS)
        self.assertIn("details.hide[open]>div{position:absolute", S.CSS)
        self.assertIn("section:has(details.hide[open]){overflow:visible}", S.CSS)
        self.assertNotIn("details.hide[open]{display:block}details", S.CSS.split("visual pass")[1])
        self.assertNotIn("▾", S.snooze_menu({"instance": "r", "item": 1, "season": "", "title": "x"}, "/upgrades"))

    def test_post_form_class_on_the_button(self):
        f = S.post_form("/x", {"a": 1}, "Go", "pri")
        self.assertIn("<form class=inline method=post", f)
        self.assertIn("<button class='pri'>Go</button>", f)
        self.assertIn("<button>Go</button>", S.post_form("/x", {}, "Go"))

    def test_primary_per_action(self):
        self.assertIn("<button class=pri>Apply…</button>", S.render_apply_form({}, {"at": "2026-12-08T12:50:00"}))
        fix = S.fix_actions({"area": "queue", "library": "", "link": "/queue", "acts": [
            {"do": "releases", "label": "Interactive Search", "instance": "radarr", "item": 1}]})
        self.assertIn("<a class=btn href='/queue'>", fix)
        self.assertNotIn("class='pri'", fix)

    def test_danger_buttons_are_quiet_red(self):
        self.assertIn("button.del,a.btn.del{color:var(--bad)", S.CSS)
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            b = S.act_form({"do": "delete-file", "label": "Delete file…", "instance": "radarr", "item": 1}, "/fix")
            self.assertIn("class='del'", b)
            self.assertNotIn("del", S.act_form({"do": "search", "label": "Search", "instance": "radarr", "item": 1},
                                               "/fix").replace("model", ""))

    def test_light_theme_outlines_and_menu(self):
        light = S.CSS.split("html[data-theme=light]{", 1)[1]
        self.assertIn("--btnb:#7b8794", light)          # 3:1 on white (WCAG 1.4.11; test_ink_arc checks the ratio)
        self.assertIn("--inb:#7b8794", light)
        self.assertIn("--ok:#0f7f4b", light)
        self.assertIn("--warn:#a15c00", light)
        self.assertIn("details.hide[open]>div{position:static;margin-top:4px;background:var(--panel2);\n"
                      "border:1px solid var(--line2)", S.CSS)       # the menu's edge is a token in both themes


class Words(unittest.TestCase):
    def test_summary_text(self):
        self.assertEqual(S.summary_text("GROUPS REPORT: 2 new group(s): a, b"), "2 new groups: a, b")
        self.assertEqual(S.summary_text("VERIFY PASSED"), "Config check passed")
        self.assertEqual(S.summary_text("OK LEAVING SOON: 4 in the collection"), "4 in the collection")
        self.assertEqual(S.summary_text("TRASH WATCH: matches"), "Matches")
        self.assertEqual(S.summary_text("1 search(es); 1 file(s)"), "1 search. 1 file")
        self.assertEqual(S.summary_text("x265 47%"), "x265 47%")
        self.assertEqual(S.summary_text("apply refuses"), "Apply refuses")
        self.assertEqual(S.summary_text("5 change(s) planned across 3 instance(s); 0 format delete(s)"),
                         "5 changes planned across 3 libraries. 0 format deletes")
        self.assertEqual(S.summary_text("VERIFY PASSED - sweep unlocked for this exact tool/data/config."),
                         "Config check passed: the upgrade search may run.")
        self.assertEqual(S.summary_text("VERIFY FAILED - the sweep is locked. Why: radarr: not reachable"),
                         "Config check failed: the upgrade search waits. Why: radarr: not reachable")
        self.assertEqual(S.summary_text("1 instance(s)"), "1 library")
        self.assertEqual(S.summary_text("2 instances"), "2 libraries")

    def test_an_open_row_menu_is_not_clipped_by_its_section(self):
        # sections scroll sideways (overflow-x:auto), which would cut off a row's More menu below the section's edge
        self.assertIn("section:has(input.rmr:checked){overflow:visible}", S.CSS)

    def test_every_pill_class_has_a_rule(self):
        # a pill class with no CSS is white text on the panel: invisible in the light theme
        used = set(re.findall(r"pill p-([a-z]+)", _testenv.service_source()))
        used |= {"usenet", "torrent"}                                   # proto_pill's p-{usenet|torrent}
        for c in sorted(used):
            self.assertRegex(S.CSS, r"\.p-%s[{,]" % c, c)

    def test_dates_have_no_t_and_a_year(self):
        about = S.render_about({"versions": {"tool": "1.0.0", "tool_sha": "abc"}, "verify_passed": "2026-12-08T02:24:00",
                                "now": "2026-12-08T13:00:00"}, {})
        self.assertIn("<th>Optimizearr</th><td>1.0.0</td>", about)                # the sha is in the fold
        self.assertIn("<li>Optimizearr: abc</li>", about)
        self.assertIn("2026-12-08 02:24", about)
        self.assertNotIn("2026-12-08T", about)
        cell = S.when_cell("2026-12-08T12:50:00", datetime.datetime(2026, 12, 8, 13, 0))
        self.assertIn("<span class=when title='2026-12-08 12:50'>today 12:50</span>", cell)
        self.assertIn(".when{white-space:nowrap}", S.CSS.replace("td.lib,th.lib,", ""))

    def test_thousands(self):
        self.assertIn(">2,700</span>", S.score_pill(2700))     # review 8 (5): a score has no plus
        self.assertEqual(S._cell(10000), "10,000")

    def test_hide_labels_and_snooze_tooltip(self):
        html = S.render_fix([{"id": "a", "area": "group", "what": "X", "library": "", "detail": "", "fix": "f",
                              "ignored": False}])
        self.assertIn(">Hide 30 days</button>", html)                      # the verb in the button
        self.assertIn(">Hide this row:</span>", html)                      # inline in More, never a popup in it
        self.assertIn(">Hide for good</button>", html)
        self.assertIn("name='days' value='forever'", html)                  # the server's fields stay
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            m = S.snooze_menu({"instance": "r", "item": 1, "season": "", "title": "x"}, "/upgrades")
        self.assertIn("until you press Stop skipping", m)

    def test_queue_headings_capitalized_once(self):
        row = {"instance": "radarr", "queue_id": 1, "downloadId": "D1", "title": "Some Movie", "release": "r",
               "detail": "x", "strikes": 0, "act": False, "waiting": ""}
        rep = {"at": "x", "applied": False, "settings": {}, "safety_stop": [], "rows": [
            dict(row, category="needs_you"), dict(row, queue_id=2, downloadId="D2", category="unpacking")]}
        html = S.render_queue(S.clean_report("queue", rep), None, "cmd")
        self.assertIn("Needs you <span class=mut>(1)</span>", html)
        self.assertIn("Waiting to unpack <span class=mut>(1)</span>", html)
        self.assertIn("<p class=mut><span class=ln>Radarr/Sonarr needs a decision (manual import). Never removed automatically.</span>", html)
        self.assertNotIn("never removed: decide", html)
        self.assertNotIn("never removed and no strikes", html)

    def test_general_and_prowlarr_words(self):
        self.assertIn("Other host names", S.render_config_tab("general", {}, "password"))


class Layout(unittest.TestCase):
    def test_phone_cards_and_row_headers(self):
        self.assertIn("table.cards td{width:auto!important;white-space:normal!important}", S.CSS)
        self.assertIn("tr:has(td)>th{border-bottom:0;border-top:1px solid var(--line);width:200px}", S.CSS)
        self.assertIn("details:not(.hide):not(.pop):not(.intro):not(.more):not(.grp):not(.ssn)>summary{list-style:none}",
                      S.CSS)

    def test_library_cells_never_break(self):
        html = S.page("T", "<table><tr><th>library</th><th>n</th></tr><tr><td>radarr-4k</td><td>1</td></tr></table>")
        self.assertIn("class=lib><div class=v>radarr-4k", html)

    def test_poster_tick_box_beside_the_poster(self):
        self.assertTrue(S.with_poster("sonarr", 1, "Ted", "t", "<input class=bsel>").startswith(
            "<div class=tw><input class=bsel>"))


if __name__ == "__main__":
    unittest.main()
