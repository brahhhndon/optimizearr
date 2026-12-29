"""1.0.4 UX, package P28: Settings → Notifications, General and Import.

Notifications: 6.1 the add-target form shows only its type's fields (the hide rules win); 5.F1 What gets sent; 3.15 the
next step after adding (a link to the variable's row on Keys); 7.F4 friendly names and a Sends column; 6.12 / 7.F9
one-sentence confirms; 7.F10 Send test names the target (the demo answers with a note); 6.13 the digest preview wraps;
5.F7 Muted alerts with an empty log; 6.F10 the weekly report's day and time; 6.F16 blank address says no links.
General: 6.9 the theme confirm names what changed; 6.11 / 6.F8 Connection help and local-only fields; 6.F7 a refused
Local save comes back with the method kept; 2.F15 the release check box above its help.
Import: 6.3 / 6.F6 value and note together; 6.5 blank tool menu, old result folded under an error; 6.6 intro from
IMPORT_SOURCES; 6.14 grid and field names; 7.F13 no null in the tables.
Offline: a real page server on 127.0.0.1, temp folders, made-up names only."""
import copy
import os
import re
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_settings_config as SCF  # noqa: E402
from _csscheck import css_winner  # noqa: E402

GRID = ("form:not(.inline):not(.find):not(.filters)>label:has(>input:not([type=checkbox]):not([type=radio])"
        ":not([type=hidden]),>select,>textarea)")
FIELDS = ("f-url", "f-token", "f-user", "f-chat", "f-urls", "f-embed")
# the fields each type shows (what its hide rules leave)
SHOWS = {"ntfy": {"f-url", "f-token"}, "discord": {"f-url", "f-embed"}, "apprise": {"f-url", "f-urls"},
         "webhook": {"f-url"}, "gotify": {"f-url", "f-token"}, "pushover": {"f-token", "f-user"},
         "telegram": {"f-token", "f-chat"}, "slack": {"f-url"}}


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


class AddTargetFields(unittest.TestCase):
    def test_every_hide_rule_beats_the_grid_rule(self):
        hide = re.findall(r"(form\.addtarget:has\(option\[value=\w+\]:checked\) label\.f-\w+)\{display:none!important\}",
                          S.CSS)
        self.assertEqual(len(hide), sum(len(FIELDS) - len(v) for v in SHOWS.values()))
        for sel in hide:
            with self.subTest(sel=sel):
                self.assertEqual(css_winner(sel, GRID, "display"), sel)

    def test_each_type_shows_only_its_fields(self):
        for kind, shows in SHOWS.items():
            hidden = {f for f in FIELDS
                      if f"form.addtarget:has(option[value={kind}]:checked) label.{f}{{display:none!important}}" in S.CSS}
            with self.subTest(kind=kind):
                self.assertEqual(set(FIELDS) - hidden, shows)

    def test_old_browsers_show_every_field(self):
        self.assertTrue(re.search(r"@supports selector\(:has\(\*\)\)\{[^@]*form\.addtarget:has", S.CSS))


class WhatGetsSent(unittest.TestCase):
    def tab(self, nt=None, **v):
        return S.render_config_tab("notifications", dict({"notify": nt or {}}, **v), True)

    def test_list_names_every_kind_of_message(self):
        h = self.tab({"digest_at": "07:30", "quiet_hours": "22:00-07:00"})
        w = words(h[h.index("id=what-sent"):h.index("<h2>When and how")])
        for bit in ("High alerts", "Low alerts", "Resolved", "Daily digest", "Weekly report", "24 hours", "72 hours",
                    "07:30", "22:00-07:00", "Sunday at 09:00", "can't be muted"):
            self.assertIn(bit, w)
        self.assertLess(h.index("id=what-sent"), h.index("<h2>When and how"))

    def test_level_and_quiet_hours_link_to_it(self):
        h = self.tab()
        self.assertEqual(h.count("href='#what-sent'"), 2)
        self.assertIn("<label>Send <select name=min_level>", h)

    def test_weekly_day_and_time_are_fields(self):
        """1.3.0 (F17-8): they were in the config file only"""
        self.assertEqual(S.weekly_when_words(None), "Sunday at 09:00")
        self.assertEqual(S.weekly_when_words("Mon 8:30"), "Monday at 08:30")
        self.assertEqual(S.weekly_when_words("Fri 25:00"), "")
        h = self.tab({"weekly_at": "Wed 18:05"})
        self.assertIn("Wednesday at 18:05", h)
        self.assertIn("weekly_at", h)                                   # its key, on hover
        self.assertIn("<option value=wed selected>Wednesday</option>", h)
        self.assertIn("<input name=weekly_time value='18:05'", h)
        self.assertLess(h.index("name=weekly_day"), h.index("</form>", h.index("name=digest_at")))    # the same form
        self.assertIn("not sent", S.weekly_when_html("someday"))
        self.assertNotIn("not sent", S.weekly_when_html(None))

    def test_the_digest_can_be_turned_off(self):
        """1.3.0 (F17-8)"""
        self.assertIn("name=digest_on checked", self.tab())
        h = self.tab({"digest_at": "off"})
        self.assertNotIn("name=digest_on checked", h)
        self.assertIn("<input name=digest_at value='08:00'", h)
        self.assertIn("Daily digest: off:", words(h))

        def save(cfg, **f):
            f = dict({"section": "notify", "digest_shown": "1", "digest_on": "on", "digest_at": "08:00", "weekly_day": "sun",
                      "weekly_time": "09:00"}, **f)
            S.config_mutation({k: v for k, v in f.items() if v is not None}, cfg)[0](cfg)
            return cfg.get("notify")
        self.assertIsNone(save({}))                                              # untouched: nothing written
        self.assertEqual(save({}, digest_on=None), {"digest_at": "off"})
        self.assertEqual(save({"notify": {"digest_at": "off"}}), {"digest_at": "08:00"})
        self.assertEqual(save({"notify": {"digest_at": "off"}}, digest_on=None), {"digest_at": "off"})
        self.assertEqual(save({}, weekly_day="mon", weekly_time="830"), {"weekly_at": "Mon 08:30"})
        self.assertEqual(save({"notify": {"weekly_at": "someday"}}, weekly_day="", weekly_time=""), {"weekly_at": "someday"})
        self.assertEqual(save({"notify": {"digest_at": "07:00"}}, digest_shown=None, digest_on=None, digest_at=""),
                         {"digest_at": "07:00"})                                 # a form without the tick: as before
        for bad in ({"digest_at": ""}, {"weekly_day": "xyz"}, {"weekly_time": "25:00"}, {"weekly_day": ""}):
            with self.assertRaises(ValueError, msg=bad):
                save({}, **bad)
        # the sender: off sends nothing, whatever waits
        sent = []
        svc = mock.Mock(cfg={"notify": {"digest_at": "off"}}, last_digest=None, quiet=lambda t: False, send_digest=sent.append)
        S.Service._maybe_digest(svc, S.datetime.datetime(2026, 12, 20, 23, 0))
        self.assertEqual(sent, [])
        svc.cfg = {}
        S.Service._maybe_digest(svc, S.datetime.datetime(2026, 12, 20, 23, 0))
        self.assertEqual(len(sent), 1)

    def test_blank_address_says_no_links(self):
        self.assertIn("notifications then carry no links", self.tab())
        self.assertNotIn("carry no links", self.tab({"base_url": "http://192.168.1.10:8484"}))


class TargetTable(unittest.TestCase):
    NT = {"targets": [{"type": "discord", "url_env": "P_DISCORD", "min_level": "low"},
                      {"type": "ntfy", "url_env": "P_NTFY", "min_level": "high"},
                      {"type": "ntfy", "url_env": "P_HOUSE", "only": ["leaving soon"]},
                      {"type": "gotify", "url_env": "P_GOT", "requester": "Sam"}]}

    def test_friendly_names_and_sends_column(self):
        h = S.render_config_tab("notifications", {"notify": self.NT}, True)
        self.assertIn("<th>Sends</th>", h)
        self.assertIn("<th>Type</th>", h)
        w = words(h)
        for bit in ("Discord", "Everything", "High alerts only", "Leaving Soon only, for the household",
                    "Only the Leaving Soon notice for Sam"):
            self.assertIn(bit, w)
        self.assertNotIn("<td>discord</td>", h)
        self.assertNotIn("<td>low</td>", h)
        self.assertIn("aria-label='Send test to the Discord target'", h)
        self.assertIn("aria-label='Remove… the Discord target'", h)
        self.assertIn("href='/settings?tab=keys#key-P_DISCORD'", h)      # the row, not the top of Keys

    def test_words_for_confirms(self):
        self.assertEqual(S.target_words(self.NT["targets"][1]),
                         "ntfy notification target that sends high alerts only")
        self.assertEqual(S.target_words(self.NT["targets"][0]), "Discord notification target that sends everything")
        self.assertIn("Sam", S.target_sends_words(self.NT["targets"][3]))


class AfterAdding(unittest.TestCase):
    def test_next_step_links_the_variable_row(self):
        msg, fix = S.notify_added_words({"type": "discord", "url_env": "DISCORD_URL"})
        self.assertEqual(msg, "Added. Next: paste your Discord webhook URL on Keys →")
        self.assertEqual(fix, "key:DISCORD_URL")
        t = S.flash_text(msg, fix)
        self.assertEqual(t.fix, "key:DISCORD_URL")
        self.assertIn("href='/settings?tab=keys#key-DISCORD_URL'", S.flash_html(t))

    def test_only_a_variable_name_makes_a_link(self):
        t = S.flash_text("x", "key:../evil")
        self.assertNotIn("key:", t.fix)
        t = S.flash_text("x", "key:lower")
        self.assertNotIn("key:", t.fix)
        msg, fix = S.notify_added_words({"type": "pushover", "token_env": "PO_TOKEN", "user_env": "PO_USER"})
        self.assertEqual(fix, "key:PO_TOKEN")
        self.assertIn("Pushover token", msg)
        self.assertIn("another value follows", msg)
        self.assertIn("same kind of target again", S.SAVE_CONFIRM_DOES["notify_remove"])     # 1.0.6 R3
        self.assertIn("at most once a day per alert", S.what_sent_html({}))
        msg, fix = S.notify_added_words({"type": "telegram"})
        self.assertEqual(fix, "notify_test")


class ServedConfirms(SCF.Base):
    def text_of(self, form, confirmed=False):
        code, body, h = self.save(form, confirmed)
        return code, body.decode() if isinstance(body, bytes) else body, h

    def test_add_confirm_is_one_sentence_and_undo_is_remove(self):
        code, body, _ = self.text_of({"section": "notify_add", "type": "discord", "url_env": "DISCORD_URL",
                                      "min_level": "low"})
        self.assertEqual(code, 200)
        w = words(body)
        self.assertIn("A Discord notification target will be added.", w)
        self.assertNotIn("{&#x27;", body)                                # no Python dict
        self.assertNotIn("&#x27;type&#x27;: &#x27;discord&#x27;, &#x27;min_level", body.split("Details")[0])
        self.assertIn("press Remove… on its row", w)
        self.assertIn("Its URL is a secret, so it is never saved in the settings file.", w)

    def test_add_then_the_flash_says_next_and_links_keys(self):
        code, _, h = self.save({"section": "notify_add", "type": "discord", "url_env": "DISCORD_URL",
                                "min_level": "low"})
        self.assertEqual(code, 303)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(h["Location"]).query)
        t = self.svc.flash[q["msg"][0]]
        self.assertEqual(str(t), "Added. Next: paste your Discord webhook URL on Keys →")
        page = self.req("GET", h["Location"], self.ck)[1].decode()
        self.assertIn("href='/settings?tab=keys#key-DISCORD_URL'", page)
        self.assertIn("Discord", words(page))

    def test_remove_confirm_is_a_full_sentence_and_keeps_the_keys_said(self):
        self.save({"section": "notify_add", "type": "discord", "url_env": "DISCORD_URL", "min_level": "high"})
        _, body, _ = self.text_of({"section": "notify_remove", "index": "0"})
        w = words(body)
        self.assertIn("Optimizearr stops sending to the Discord notification target that sends high alerts only.", w)
        self.assertIn("stays there", w)
        self.assertIn("Settings → Keys", w)
        self.assertIn("The Discord notification target that sends high alerts only will be removed.", w)
        self.assertIn("add it again", w)


class SendTest(C.ServiceBase):
    def test_names_the_target_by_its_display_name(self):
        self.cfg["notify"] = {"targets": [{"type": "discord", "url_env": "P28_URL"}]}
        os.environ["P28_URL"] = "http://127.0.0.1:9/hook"
        self.addCleanup(os.environ.pop, "P28_URL", None)
        svc = self.service()

        class R:
            status = 204

            def close(self):
                pass
        with mock.patch.object(S, "notify_open", lambda req: R()):
            self.assertEqual(svc.test_notify(0), "Test sent to the Discord target.")

    def test_the_demo_answers_with_a_note(self):
        import make
        DEMO0 = mock.Mock()
        DEMO0.cfg = {"notify": {"targets": [{"type": "discord"}]}}
        with mock.patch.object(make, "DEMO", [DEMO0]):
            msg = make.demo_test_notify(0)
            self.assertIn("Demo: no test was sent to the Discord target", msg)
            with self.assertRaises(ValueError):
                make.demo_test_notify(5)


class Preview(unittest.TestCase):
    def test_digest_wraps_and_lists_one_per_line(self):
        pv = {"digest": {"title": "t", "body": "Still open: One thing, Another thing, Third\n- Fixed: x"},
              "weekly": {"title": "w", "body": "- a"}}
        h = S.render_notify_preview(pv, 1)
        self.assertIn("<pre class=pv>", h)
        self.assertIn("Still open:\n  · One thing\n  · Another thing\n  · Third\n- Fixed: x", h)
        self.assertIn("white-space:pre-wrap", S.CSS.split("pre.pv{")[1].split("}")[0])
        self.assertIn("href='/report/weekly'", h)                       # the preview links the report
        self.assertEqual(S.preview_body_lines("plain"), "plain")

    def test_empty_log_still_shows_muted_and_the_always_sent_list(self):
        h = S.render_notify_log([], {}, sorted(S.ALWAYS_PUSH))
        self.assertIn("<h2>Muted alerts</h2>", h)
        self.assertIn("state not writable", h)
        self.assertIn("No notifications sent yet.", h)
        self.assertEqual(h.count("<section"), h.count("</section>"))


class GeneralTab(SCF.Base):
    def test_theme_confirm_names_only_what_changed(self):
        before = self.file()
        _, body, _ = self.save({"section": "general", "allowed_hosts": "", "ui_theme": "light",
                                "update_check_shown": "1"}, False)
        w = words(body.decode())
        self.assertIn("the theme (dark (default) → light)", w)
        self.assertNotIn("host names", w)
        self.assertNotIn("update check", w)
        self.assertEqual(self.file(), before)

    def test_unchanged_general_form_changes_nothing(self):
        _, body, _ = self.save({"section": "general", "allowed_hosts": "", "ui_theme": "dark",
                                "update_check_shown": "1"}, False)
        self.assertIn("Nothing to save The form already matches the settings", words(body.decode()))

    def test_theme_save_still_passes_the_model_check(self):
        self.save({"section": "general", "allowed_hosts": "", "ui_theme": "light", "update_check_shown": "1"})
        self.assertEqual(self.file()["service"]["ui_theme"], "light")
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "general", "ui_theme": "purple"}, self.file())

    def test_connection_help_one_line_per_option_with_links(self):
        h = S.render_connection_form({"method": "static"})
        self.assertIn("<ul class=connhelp>", h)
        self.assertEqual(h.count("<li><b>"), 2)
        self.assertIn("href='/settings?tab=libraries'", h)
        self.assertIn("href='/settings?tab=keys'", h)
        self.assertIn("Your Unraid server's IP", h)
        self.assertNotIn("Server address (local)", h)

    def test_local_only_fields_hide_under_static(self):
        h = S.render_connection_form({"method": "static"})
        self.assertEqual(h.count("class=connlocal"), 2)
        self.assertIn("form.conn:has(option[value=static]:checked) label.connlocal{display:none!important}", S.CSS)
        sel = "form.conn:has(option[value=static]:checked) label.connlocal"
        self.assertEqual(css_winner(sel, GRID, "display"), sel)
        self.assertIn("<form class=conn ", h)

    def test_refused_local_save_keeps_the_method_and_says_why_at_the_field(self):
        code, _, h = self.save({"section": "connection", "conn_method": "local", "conn_host": "192.168.1.10",
                                "conn_appdata": ""})
        self.assertEqual(code, 303)
        loc = h["Location"]
        self.assertIn("tab=general", loc)
        self.assertIn("&typed=", loc)                   # kept on the server under an id, not in the address
        self.assertNotIn("conn_host", loc)
        self.assertTrue(loc.endswith("#connection"))
        page = self.req("GET", loc, self.ck)[1].decode()
        self.assertIn("<option value=local selected>", page)
        self.assertIn("value='192.168.1.10'", page)
        self.assertIn("id=conn-error", page)
        self.assertIn("Not saved:", words(page))
        self.assertIn("mount the appdata share", words(page))

    def test_kept_query_ignores_bad_values(self):
        self.assertEqual(S.connection_kept({"conn_method": "weird", "conn_host": "a b", "conn_appdata": "no"}), {})
        got = S.connection_kept({"conn_method": "local", "conn_appdata": "/host/appdata"}, "Nope. Because.")
        self.assertEqual(got["conn_method"], "local")
        self.assertEqual(got["conn_appdata"], "/host/appdata")
        self.assertIn("conn_error", got)
        self.assertEqual(S.connection_kept_values({"conn_method": "local", "conn_host": "bad host"}),
                         {"conn_method": "local"})

    def test_placeholder_is_not_a_value(self):
        h = S.render_connection_form({"method": "static"})
        # 6.2 (P30): no gray example in the field at all; the template's folder is named in the line under it
        self.assertNotIn("placeholder=", h)
        self.assertNotIn("value='/host/appdata'", h)
        self.assertIn("read-only at /host/appdata: type that", h)

    def test_release_check_box_is_above_its_help(self):
        h = S.render_config_tab("general", {}, True)
        i = h.index("Look for a new release once a day</label>")           # the label closes before the help
        self.assertIn("<p class='mut relhelp'>One request a day", h[i:i + 200])
        self.assertTrue(re.search(r"label\.tick\b", S.CSS))
        self.assertIn("p.relhelp{", S.CSS)


class ImportWords(unittest.TestCase):
    def test_value_and_note_together(self):
        f = S.import_line_words
        self.assertEqual(f({"value": 100, "note": "KB/s"}), "100 KB/s")
        self.assertEqual(f({"value": {"default": 3, "slow": 5}, "note": "per category"}),
                         "default 3, slow 5 (per category)")
        self.assertEqual(f({"value": "Keep", "note": ""}), "Keep")
        self.assertEqual(f({"value": None, "note": "the default"}), "the default")
        self.assertEqual(f({"value": True, "note": ""}), "on")
        self.assertEqual(f({"value": 7, "note": "the smallest one"}), "7 (the smallest one)")

    def test_lists_are_cut_with_and_n_more(self):
        self.assertEqual(S.import_value_words(list("abcdefghij")), "a, b, c, d, e, f and 4 more")
        self.assertEqual(S.import_value_words(None), "")
        self.assertNotIn("null", S.import_value_words({"a": None, "b": 1}))

    def test_part_lines_collapse_repeats_and_cut(self):
        mapped = [{"from": "same", "to": "sweep.max_queue", "value": 4, "note": ""}] * 14
        h = S.import_part_words("sweep", mapped)
        self.assertEqual(h.count("<li>"), 1)
        self.assertIn("(× 14)", h)
        many = [{"from": f"k{i}", "to": f"sweep.max_queue{i}", "value": i, "note": ""} for i in range(25)]
        h = S.import_part_words("sweep", many)
        self.assertEqual(h.count("<li>"), 20)
        self.assertIn("and 5 more settings", h)
        self.assertIn("<small class=mut>from k3</small>", h)

    def test_the_bare_unit_is_a_suffix_in_a_page_line(self):
        h = S.import_part_words("queue_clean", [{"from": "jobs.remove_slow.min_speed", "to": "queue_clean.slow_min_kbps",
                                                "value": 100, "note": "KB/s"}])
        self.assertIn("<b>100 KB/s</b>", h)
        self.assertIn("from jobs.remove_slow.min_speed", h.replace("<wbr>", ""))


class ImportPage(unittest.TestCase):
    REC = {"id": "a" * 16, "at": "2026-12-10T10:00:00", "source": "decluttarr", "result": {
        "proposal": {"blocks": {"sweep": {"max_queue": 4}, "queue_clean": {"slow_min_kbps": 100}}, "instances": {}},
        "mapped": [{"from": "q", "to": "sweep.max_queue", "value": 4, "note": ""},
                   {"from": "jobs.remove_slow.min_speed", "to": "queue_clean.slow_min_kbps", "value": 100,
                    "note": "KB/s"},
                   {"from": "dry_run", "to": "(the default)", "value": None, "note": "kept"}],
        "unmapped": [{"from": "z", "value": None, "why": "w"}], "dropped": [], "warnings": [], "blockers": []}}

    def page(self, **v):
        return S.render_import_tab(dict({"import": copy.deepcopy(self.REC), "import_libs": {}}, **v), True)

    def test_intro_is_built_from_the_sources_the_menu_lists(self):
        lead = S.import_intro_lead()
        for k in T.IMPORT_SOURCES:
            self.assertIn(T.IMPORT_LABEL[k], lead)
        h = self.page()
        menu = h[h.index("name=source"):h.index("</select>", h.index("name=source"))]
        self.assertEqual(menu.count("<option value='") - 1, len(T.IMPORT_SOURCES))     # the blank one first

    def test_menu_starts_blank_even_after_a_read(self):
        h = self.page()
        menu = h[h.index("name=source"):h.index("</select>", h.index("name=source"))]
        self.assertIn("<option value='' selected>Pick the tool", menu)
        self.assertNotIn("' selected>Decluttarr", menu)

    def test_old_result_folded_under_an_error(self):
        plain = self.page()
        self.assertNotIn("oldimport", plain)
        h = self.page(import_error=True)
        self.assertIn("<details class=oldimport>", h)
        self.assertLess(h.index("name=source"), h.index("<details class=oldimport>"))
        self.assertEqual(h.count("<section"), h.count("</section>"))
        self.assertIn("What Decluttarr's file maps to", h)

    def test_lines_are_plain_settings_with_the_key_small(self):
        h = self.page()
        self.assertIn("<b>100 KB/s</b>", h)
        self.assertIn("<small class=mut>from jobs.remove_slow.min_speed</small>", h.replace("<wbr>", ""))
        self.assertNotIn("<code class=mut>sweep</code>", h)                # no config block name leading the row
        self.assertIn("Upgrade search", h)
        self.assertIn("the search itself stays off", h)

    def test_which_libraries_uses_the_grid_and_clear_names(self):
        h = self.page()
        self.assertIn("<details class=implibs>", h)
        self.assertIn("Plex/Jellyfin movies library", h)
        self.assertIn("Plex/Jellyfin TV library", h)
        self.assertIn("Only for a Maintainerr or Janitorr file", h)
        self.assertNotIn("pick for me", h)
        self.assertNotIn("Movies library name in the media server", h)
        self.assertIn("details.implibs>label{display:grid", S.CSS)

    def test_no_null_and_no_default_as_a_value(self):
        h = self.page()
        self.assertNotIn(">null<", h)
        self.assertNotIn("(the default)", h)
        self.assertIn("left at its default", h)


if __name__ == "__main__":
    unittest.main()
