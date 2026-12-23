"""1.1.0 PR 5, the page script's quick wins (ui/js/lib/quick-*.mjs): the server side they read, and the promises they
make. The modules' own logic has node:test tests in dev/js/test/quick.test.mjs; the scan in test_page_script covers
them too. With script off nothing here changes what a page does.
Run: python3 -m unittest tests.test_quick_wins -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

QUICK = ("lib/quick-table.mjs", "lib/quick-forms.mjs", "lib/quick-bulk.mjs", "lib/quick-menus.mjs",
         "lib/quick-header.mjs", "lib/quick-copy.mjs")


SRC = _testenv.service_source()


def js(name):
    with open(os.path.join(ROOT, "ui", "js", name), encoding="utf-8") as fh:
        return fh.read()


def css(name):
    with open(os.path.join(S.CSS_DIR, name), encoding="utf-8") as fh:
        return fh.read()


class Modules(unittest.TestCase):
    def test_each_module_is_served_and_imported_once(self):
        app = js("app.mjs")
        for n in QUICK:
            self.assertIn(n, S.JS_FILES)
            self.assertEqual(app.count(f'import "./{n}";'), 1, n)
            self.assertRegex(f"/ui/js/0123456789ab/{n}", S.JS_PATH_RX)

    def test_module_names_stay_plain(self):
        for bad in ("lib/quick--x.mjs", "lib/-x.mjs", "lib/x-.mjs", "lib/../x.mjs", "lib/Quick-x.mjs", "a/b/c.mjs",
                    "lib/quick.x.mjs", "lib/quick_x.mjs", "lib//x.mjs"):
            self.assertIsNone(S.JS_PATH_RX.match(f"/ui/js/0123456789ab/{bad}"), bad)

    def test_no_module_posts_but_through_net_and_only_page_width(self):
        # PR 5 adds no route to JS_POSTS: the header's width switch uses the one PR 4 allowed (PR 7's routes are
        # checked in tests/test_page_script.py and tests/test_fewer_page_loads.py)
        self.assertIn(S.WIDTH_POST, S.JS_POSTS)
        for n in QUICK:
            src = js(n)
            self.assertNotIn("fetch(", src, n)
            uses = re.findall(r"\bpostForm\(", src)
            self.assertEqual(len(uses), 1 if n == "lib/quick-header.mjs" else 0, n)
        self.assertIn(f'export const WIDTH_PATH = "{S.WIDTH_POST}";', js("lib/quick-header.mjs"))

    def test_selects_open_get_forms_only(self):
        # every list filter form the selects apply on change is a GET (a POST never sends on a change)
        src = js("lib/quick-forms.mjs")
        self.assertIn('export const AUTO_GO = "form.filters, form.wsel";', src)
        self.assertIn('form.method !== "get"', src)
        src = SRC
        tags = [t for t in re.findall(r"<form\b[^>]*>", src) if re.search(r"class=['\"]?[^>]*\b(?:filters|wsel)\b", t)]
        self.assertGreater(len(tags), 5)
        for t in tags:
            self.assertIn("method=get", t, t)

    def test_unsaved_warning_covers_settings_and_the_wizard(self):
        self.assertEqual(S.WIZARD_POST, "/wizard")
        self.assertIn("(?:settings|wizard)", js("lib/quick-forms.mjs"))

    def test_flash_flags_are_the_ones_the_page_reads(self):
        self.assertIn('Object.freeze(["msg", "error", "note"])', js("lib/quick-menus.mjs"))
        src = SRC
        self.assertIn('for k in ("msg", "error"):', src)
        self.assertIn('q.get("note")', src)
        self.assertIn("class=fxc", S.FLASH_CLOSE)

    def test_the_menus_and_pop_ups_script_closes_exist(self):
        src = SRC
        for cls in ("class=rmr", "class=mtog", "<details class=intro>"):
            self.assertIn(cls, src, cls)
        m = js("lib/quick-menus.mjs")
        self.assertIn('export const MENU_BOXES = "input.rmr, input.mtog";', m)
        self.assertIn('export const POPUPS = ".toolbar details.intro";', m)

    def test_copy_is_for_commands_and_paths(self):
        self.assertIn('export const COPYABLE = "code.cmd, div.path";', js("lib/quick-copy.mjs"))
        src = SRC
        self.assertIn("<code class=cmd>", src)
        self.assertIn("<div class=path>", src)


class CssOnlyWithScript(unittest.TestCase):
    def test_every_rule_is_for_script_only(self):
        text = re.sub(r"/\*\*.*?\*/", "", css("16-js-quick.css"), flags=re.S)
        sels = []
        for block in re.findall(r"([^{}]+)\{[^{}]*\}", re.sub(r"@media[^{]*\{", "", text)):
            sels += [s.strip() for s in block.split(",") if s.strip()]
        self.assertTrue(sels)
        for s in sels:
            self.assertTrue(s.startswith("html.js ") or "qk-" in s, s)

    def test_it_is_served(self):
        self.assertIn("16-js-quick.css", S.css_files())
        self.assertIn("html.js tr.qk-off{display:none}", S.CSS)


class NotifyTargetFields(unittest.TestCase):
    def test_types_follow_the_server_tables(self):
        self.assertEqual(S.target_field_types("f-chat"), ("telegram",))
        self.assertEqual(S.target_field_types("f-embed"), ("discord",))
        self.assertEqual(set(S.target_field_types("f-url")), set(S.NOTIFY_TYPES) - set(S.TARGET_NO_URL))
        for cls, var in (("f-token", "token_env"), ("f-user", "user_env"), ("f-urls", "urls_env")):
            self.assertEqual({t for t in S.NOTIFY_TYPES if var in S.TARGET_TYPE_VARS.get(t, ())},
                             set(S.target_field_types(cls)), cls)

    def test_types_match_what_the_stylesheet_hides(self):
        # the CSS hides a field for each type it isn't for; script leaves out the same fields when sending
        hidden = {}
        for t, cls in re.findall(r"form\.addtarget:has\(option\[value=(\w+)\]:checked\) label\.(f-[a-z]+)", S.CSS):
            hidden.setdefault(cls, set()).add(t)
        self.assertEqual(set(hidden), {"f-chat", "f-embed", "f-url", "f-token", "f-user", "f-urls"})
        for cls, types in hidden.items():
            self.assertEqual(set(S.NOTIFY_TYPES) - types, set(S.target_field_types(cls)), cls)

    def test_the_server_still_refuses_or_ignores_other_types_fields(self):
        cfg = {"notify": {"targets": []}}
        # a chat id on a Discord target: refused, as before (script leaves it out, the server doesn't rely on it)
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "notify_add", "type": "discord", "chat_id": "-100123"}, cfg)
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "notify_add", "type": "discord", "token_env": "X_TOKEN"}, cfg)
        # embeds on a non-Discord target: ignored, as before
        mutate, _ = S.config_mutation({"section": "notify_add", "type": "ntfy", "embeds": "on"}, cfg)
        c = {"notify": {"targets": []}}
        mutate(c)
        self.assertNotIn("embeds", c["notify"]["targets"][0])


class LeavingSoonBar(unittest.TestCase):
    def test_ticks_carry_their_size_and_the_button_its_cap(self):
        rep = {"at": "2026-12-08T02:45:00", "mode": "apply", "libraries": [
            {"instance": "radarr", "section": "Movies", "added": [], "removed": [], "in": [], "waiting": [],
             "failed": [], "skipped": {}, "past_grace": [
                 {"key": f"tmdb:{100 + i}", "id": i + 1, "title": f"T{i}", "status": "in", "deadline": 1,
                  "size": 4e9 + i, "path": f"/movies/T{i} (2001)/T{i}.mkv", "reason": "not played", "ok": True,
                  "why": ""} for i in range(3)]}]}
        d = {"now": "2026-12-08T09:00:00", "enabled": True, "last_run": S.clean_ls_report(rep),
             "delete": {"enabled": True, "max_per_batch": 7}, "auth": True}
        h = S.render_ls_past_grace(d, {"radarr": {"app": "radarr", "mode": "tiered"}})
        self.assertEqual(h.count("form=lsdel name=sel"), 3)
        self.assertIn("class=bsel data-bytes=4000000000 ", h)
        self.assertIn("class=bsel data-bytes=4000000002 ", h)
        self.assertIn("<button class=danger data-cap=7>Delete ticked…</button>", h)


class BulkCaps(unittest.TestCase):
    """the bar's script reads each button's cap from data-cap or the "at most N" its tip says"""
    CAP_RX = re.compile(r"(?i)\bat most ([\d,]{1,9})\b")

    def test_the_script_reads_the_same_words(self):
        self.assertIn(r"/\bat most ([\d,]{1,9})\b/i", js("lib/quick-bulk.mjs"))

    def test_hide_and_stage_buttons_say_their_caps(self):
        h = S.hide_form("/fix", "/fix?tab=problems", False, ov={"radarr": ["Keep"]}, stageable=("radarr",))
        btns = re.findall(r"<button[^>]*>", h)
        self.assertGreaterEqual(len(btns), 3)
        for b in btns:
            m = self.CAP_RX.search(b)
            self.assertTrue(m, b)
        self.assertIn(f"At most {S.BULK_HIDE_MAX} rows", h)
        self.assertIn(f"At most {S.BULK_MAX} titles", h)

    def test_every_bulk_tip_that_counts_a_press_names_its_cap(self):
        src = SRC
        tips = re.findall(r"[^\n]*a press\)'[^\n]*", src)     # then ">", or 1.1.3's data-kind
        self.assertGreater(len(tips), 3)
        for t in tips:
            self.assertRegex(t, r"(?i)at most \{", t)
        for spec in S.FIX_BULK_ACTS.values():
            self.assertIsInstance(spec["max"], int)


if __name__ == "__main__":
    unittest.main()
