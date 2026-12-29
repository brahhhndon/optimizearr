"""1.0.6 UI/UX round, package A: confirms, buttons and color grammar.

- H1: Discard staged changes…, Remove a saved key, a webhook's and the viewer token's Rotate… are amber confirms (no
  new tick box); Remove a webhook stays red.
- H2: every Delete this copy… on Copies side by side has the red outline (no neutral variant).
- H3: the wizard's step 2 says a library that can't be read, or a key refused, in red.
- H10 / R1: Log out everywhere… asks first (amber, the same POST); link buttons end in → and are never filled green;
  Use all N recommendations is secondary.
- P2-1 / L3: a file delete's confirm shows the bin (discard.svg, not the TRaSH book); an amber confirm a warning sign.
- M11: To fix advice links its Settings places; Broken now's Run plan again is neutral; the state error is one line.
- M14: a one-file confirm's tick box says "this file".
- M19: a Mis-scored library with one title to rename has no bulk bar (the note is blue, one full stop).
- M20: Explain is a link in a title page's Files table and queue rows.
- M28: Indexers has its own amber badge; Apps' summary colors only the failing count red.
- §9.2: read-only helpers (Look for apps, Read the file, Check again, Open the title) are not filled green;
  Templates' views are the segmented bar.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_display as TD  # noqa: E402
import test_settings as TS  # noqa: E402

SRC = _testenv.service_source()
CSS = S.CSS


class Served(TD.ConfirmBeforeRemove):
    def test_h10_log_out_everywhere_asks_first_then_logs_out(self):
        self.start()
        ck = self.login()
        html = dict(ck, Accept="text/html")
        login = self.req("GET", "/settings?tab=login", ck)[1].decode()
        self.assertIn(">Log out everywhere…</button>", login)
        code, body, _ = self.req("POST", "/logout", html)
        body = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("class='dlg dlg-warn'", body)                       # amber, no tick box
        self.assertNotIn("name=understood", body)
        self.assertIn("action='/logout'", body)
        self.assertIn("name=confirmed value=1", body)
        self.assertIn("<button class='amber'>Log out everywhere</button>", body)
        self.assertIn("Cancel, back to Settings → Login", body)
        # still logged in: the confirm changed nothing
        self.assertEqual(self.req("GET", "/settings?tab=login", ck)[0], 200)
        code, _, h = self.req("POST", "/logout", html, {"confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertEqual(h["Location"], "/login?out=1")
        self.assertEqual(self.req("POST", "/jobs/run", ck, {"job": "audit"})[0], 401)

    def test_h10_logout_without_a_browser_stays_one_post(self):
        self.start()
        ck = self.login()
        self.assertEqual(self.req("POST", "/logout", ck)[0], 303)             # an API caller: as before

    def test_h1_key_remove_is_amber(self):
        self.start()
        ck = self.login()
        self.req("POST", "/settings/key", ck, {"env": "SEERR_API_KEY", "value": TS.KEY})
        body = self.req("POST", "/settings/remove", dict(ck, Accept="text/html"), {"env": "SEERR_API_KEY"})[1].decode()
        self.assertIn("class='dlg dlg-warn'", body)
        self.assertNotIn("name=understood", body)


class H1Tones(unittest.TestCase):
    def test_viewer_rotate_is_amber_remove_red(self):
        self.assertEqual(S.viewer_confirm("token-rotate", {})[3], "warn")
        self.assertIs(S.viewer_confirm("token-remove", {})[3], True)

    def test_discard_and_webhook_rotate_in_source(self):
        self.assertIn('"Discard staged changes", bk or "/changes", tone="warn")', SRC)
        self.assertIn('tone=None if action == "remove" else "warn"', SRC)

    def test_logout_confirm_page(self):
        h = S.logout_confirm_page()
        self.assertIn("dlg-warn", h)
        self.assertIn("What stays as it is:", h)
        self.assertNotIn("understood", h)


class H2CopiesDelete(unittest.TestCase):
    def test_no_neutral_delete_this_copy(self):
        self.assertNotIn('{} if n in smaller else {"neutral": True}', SRC)
        a = {"do": "delete-file", "instance": "radarr", "item": "1", "file": "2", "label": "Delete this copy…"}
        old = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True
        try:
            self.assertIn("class='small del'", S.act_form(a, "/storage", "small"))
        finally:
            S.PAGE_AUTH_FN = old


class H3WizardRed(unittest.TestCase):
    def test_unreachable_and_refused_are_red(self):
        h = S.wiz_reach_html("radarr-4k", "connection refused")
        self.assertIn("<span class='pill p-bad'>", h)
        self.assertNotIn("p-warn", h)
        self.assertEqual(S.WIZ_KEY_PILL["refused"][0], "p-bad")
        self.assertEqual(S.WIZ_KEY_PILL["unset"][0], "p-warn")              # needed: needs you, amber


class Icons(unittest.TestCase):
    def test_p2_1_bin_and_l3_warning(self):
        self.assertIn(".dlg-bad.dlg-del{--ic:url(/ui/discard.svg)}", CSS)
        self.assertNotIn("/ui/trash.svg)}", CSS.split(".dlg-bad{")[1][:200])
        self.assertIn(".dlg-warn{--c:var(--amber);--ic:url(/ui/warning.svg)}", CSS)
        self.assertIn("M7 7l1 13h8l1-13", S.UI_ICONS["discard"])           # a bin, not the TRaSH book


class NavButtons(unittest.TestCase):
    def test_r1_no_green_link_buttons(self):
        # one exception, approved by the owner on 2026-12-22 (1.1.3, B5): the Ladder's next step once a plan is ready
        ready = "<a class='btn pri' href='/changes'>Review and Apply"
        self.assertEqual(SRC.count(ready), 1)
        self.assertNotIn("<a class='btn pri'", SRC.replace(ready, ""))
        self.assertNotIn("<a class='btn small pri'", SRC)

    def test_r1_nav_words(self):
        self.assertEqual(S.nav_words("Its log"), "Its log →")
        self.assertEqual(S.nav_words("Settings → Schedule"), "Settings → Schedule")
        self.assertEqual(S.nav_words("Open in Radarr ↗"), "Open in Radarr ↗")
        self.assertEqual(S.nav_words("Send test…"), "Send test…")
        self.assertIn(">Its log →</a>", S.alert_fix_html("verify failed"))

    def test_h10_fix_addresses_and_pause(self):
        h = S.setup_action("every library reachable", {"jobs": {}})
        self.assertIn("<a class=btn href='/settings?tab=libraries'>Fix addresses →</a>", h)
        self.assertIn(">Pause the upgrade \"\n            \"search →</a>", SRC)

    def test_h10_use_all_recommendations_secondary(self):
        h = S.fmt_bulk_button(None, 7)
        self.assertIn("<button class='small'", h)
        self.assertNotIn("pri", h)


class M11Fix(unittest.TestCase):
    def test_settings_places_are_links(self):
        h = S.fix_advice_html("Look at Queue; raise the limit on Settings → Rules → Queue cleaning rules only if so. "
                              "Check the key on Settings → Keys.")
        self.assertIn("<a href='/settings?tab=rules&amp;open=queue_clean#int-queue_clean'>Settings → Rules → Queue "
                      "cleaning rules</a>", h)
        self.assertIn("<a href='/settings?tab=keys'>Settings → Keys</a>", h)
        # a place inside a link already there is left alone
        self.assertEqual(S.settings_links_sub("<a href='/x'>Settings → Keys</a>"), "<a href='/x'>Settings → Keys</a>")

    def test_state_error_is_one_line(self):
        msg = ("The service can't write /config/state/service.json (Errno 30: Read-only file system). Free space on "
               "the disk that holds /config, or fix its permissions (PUID/PGID). Jobs keep running, but their logs "
               "and results may be lost; writers stop on their own journal writes.")
        h = S.error_html(S.problem_words("state not writable", msg))
        self.assertIn("<small class=errd>The exact error: <code>The service can&#x27;t write", h)
        self.assertNotIn("<details class=errd>", h)

    def test_run_plan_again_is_neutral_on_broken_now(self):
        self.assertIn('"small" if out or i.get("area") == "problem" else "pri rowpri"', SRC)


class M14OneFile(unittest.TestCase):
    def test_singular(self):
        self.assertEqual(S.reslabel_check_words(1), "I read the list: set the quality label of this file")
        self.assertEqual(S.reslabel_check_words(2), S.RESLABEL_UNDERSTOOD)
        self.assertIn("of this file", S.one_file_words(S.arrtool.RELABEL_UNDERSTOOD, 1))


class M19BulkBar(unittest.TestCase):
    def test_one_title_has_no_bulk_bar(self):
        self.assertIn("anyt = last_tick is not None and len(seen) >= 2", SRC)
        self.assertIn("if len(seen) >= 2 and not anyt:", SRC)
        self.assertNotIn("....", S.BULK_RENAME_NONE)


class M20Explain(unittest.TestCase):
    def test_explain_is_a_link(self):
        h = S.queue_explain_words({"release": "A.2016.1080p.BluRay.x265-SEV", "instance": "radarr"})
        self.assertTrue(h.startswith("<a class=xpl href='/explain?"), h)
        self.assertNotIn("btn", h)


class M28Indexers(unittest.TestCase):
    def test_indexers_badge_is_its_own(self):
        nav = S.nav_html("/apps", 0, {"/apps": (3, "bad"), "/indexers": (1, "warn")})
        self.assertIn("<span class='n warn' title='1 indexer to look at'>", nav)
        # owner, 2026-12-19: the red sum counts the red badges only; the amber Indexers 1 is named, not added
        self.assertIn("title='3 in System to look at: 3 things to look at on Apps. Also: 1 indexer to look at'", nav)

    def test_only_the_failing_count_is_red(self):
        import test_daily_pages_wording as DW
        h = S.render_fleet(DW.fleet_rep())
        self.assertIn("<span class=bad>3 couldn't be read</span>".replace("'", "&#x27;"), h.replace("'", "&#x27;"))
        self.assertIn("· <a href='#look'>3 things to look at ↓</a></span>", h)       # a link to the list (1.0.10)
        self.assertNotIn("<span class=bad>3 things", h)


class ReadOnlyHelpers(unittest.TestCase):
    def test_look_for_apps_and_read_the_file_not_green(self):
        self.assertIn("<a class=btn href='/settings?tab=integrations&amp;detect=1'>Look for apps</a>", SRC)
        self.assertIn("<button type=submit>Read the file</button>", SRC)
        self.assertIn('run_now_cell("audit", aj, "/mismatches", "Check again", "")', SRC)

    def test_review_card_link_stays_secondary(self):
        self.assertNotIn('re.sub(r"^<a class=btn ", "<a class=\'btn pri\' "', SRC)

    def test_templates_segmented_bar(self):
        h = S.templates_tabs("formats")
        self.assertTrue(h.startswith("<div class='qf ttabs'"))
        self.assertIn("<a href='/templates?show=formats' aria-current=page>Custom formats</a>", h)
        self.assertNotIn("chip", h)

    def test_template_filters_are_segmented_bars(self):
        # the library/source/app (1.3.0: the library first) and app/kind filters are segmented bars, not green-filled chips
        for n in ("Library", "Source"):
            self.assertIn(f"\"<div class=qf aria-label='{n}'>\" + \"\".join(", SRC)
        self.assertIn("<div class=qfs><div class=qf aria-label='App'>", SRC)
        self.assertNotIn("<p class=chips>\" + \"\".join(chip(lb, sv", SRC)


if __name__ == "__main__":
    unittest.main()
