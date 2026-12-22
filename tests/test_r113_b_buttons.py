"""1.1.3, buttons and confirms: a row the page hid leaves the screen at every width (U5-01), an Undo's confirm says what
the undo does (U2-02), and the page can take out Leaving Soon rules for libraries that don't exist (U2-01).
Offline. Run: PYTHONPATH=tests python3 -m unittest test_r113_b_buttons"""
import copy
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import layout_check as L  # noqa: E402
import make as M  # noqa: E402
import service as S  # noqa: E402


class HiddenRows(unittest.TestCase):
    RULE = "html.js tr.qk-off,tr[hidden],li[hidden]{display:none!important}"

    def test_a_hidden_row_beats_every_card_rule(self):
        self.assertIn(self.RULE, S.CSS)
        self.assertGreater(S.CSS.index(self.RULE), S.CSS.index("table.cards tr:has("))
        # no later rule with !important gives a row a display again
        for sel in re.findall(r"([^{}]*)\{[^{}]*display:(?!none)[a-z-]+\s*!important", S.CSS):
            self.assertNotRegex(sel, r"\btr\b[^ ]*\s*(,|$)")

    def test_hide_shuts_the_rows_menu(self):
        with open(os.path.join(ROOT, "ui", "js", "lib", "dialog-inplace.mjs"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertEqual(js.count("takeOff(row);"), 2)                    # one row's Hide, and the bar's
        self.assertEqual(js.count("row.hidden = true"), 1)               # only inside takeOff

    def test_the_layout_check_looks_at_390_and_768(self):
        seen = []

        class Chrome:
            def viewport(self, w):
                seen.append(w)

            def evaluate(self, js):
                return [{"sel": "tr of table.cards", "how": "hidden", "text": "A row"}]
        found = L.hidden_rows(Chrome(), 390)
        self.assertEqual([(f["rule"], f["width"]) for f in found], [("hidden", 390), ("hidden", 768)])
        self.assertEqual(seen, [768, 390])                               # and the width goes back
        self.assertEqual(L.hidden_rows(Chrome(), 1280), [])


class UndoConfirms(unittest.TestCase):
    UNDO = {"indexer-disable": "true", "indexer-priority": "25", "indexer-reject-blocklisted": "false",
            "mm-propers": "preferAndUpgrade", "mm-episode-title": "always"}

    def form(self, do, value=None):
        f = {"do": do, "instance": "sonarr", "target": "3"}
        return dict(f, value=value) if value else f

    def page(self, do, value=None):
        f = self.form(do, value)
        p = M.demo_preview(do, ["--instance=sonarr"] + ([f"--value={value}"] if value else []))
        return S.confirm_flat(S.fix_confirm_text(f, p)), p

    def test_every_fix_has_undo_words(self):
        # delay-protocol: its button names the protocol to prefer each time, so the same words fit
        self.assertEqual(set(S.FIX_WHAT) - set(S.FIX_UNDO_WHAT), {"delay-protocol"})
        self.assertEqual(set(self.UNDO) | {"cutoff-score", "proxy-host", "delay-protocol"}, set(S.FIX_WHAT))

    def test_an_undo_never_says_what_the_fix_does(self):
        for do, value in self.UNDO.items():
            with self.subTest(do=do):
                fix, _ = self.page(do)
                undo, p = self.page(do, value)
                self.assertIn(S._e(S.FIX_WHAT[do][0]), fix)
                self.assertNotIn(S._e(S.FIX_WHAT[do][0]), undo)
                self.assertIn(S._e(S.FIX_UNDO_WHAT[do][0].split("{")[0][:60]), undo)
                self.assertNotIn("puts the old value back", undo)        # this press is that
                self.assertIn("puts the old value back", fix)
                self.assertNotIn("{after}", undo)
                self.assertNotEqual(p["rows"][0]["after"], T.FIX_FIELD_ACTIONS[do][2])   # the demo honors --value

    def test_the_computed_fixes(self):
        for do, value, after in (("cutoff-score", "10000", 10000), ("proxy-host", "http://solver:8191/",
                                                                     "http://solver:8191/")):
            p = {"rows": [{"id": 1, "name": "HD", "setting": "x", "before": "now", "after": after}]}
            fix, undo = (S.confirm_flat(S.fix_confirm_text(self.form(do, v), p)) for v in (None, value))
            self.assertIn(S._e(S.FIX_WHAT[do][0]), fix)
            self.assertNotIn(S._e(S.FIX_WHAT[do][0]), undo)
            self.assertNotIn("puts the old value back", undo)
        self.assertIn("scores 10000 again", S.confirm_flat(S.fix_confirm_text(
            self.form("cutoff-score", "10000"), {"rows": [{"name": "HD", "setting": "x", "before": 5000,
                                                           "after": 10000}]})).replace("10,000", "10000"))

    def test_prefer_usenet_says_the_same_either_way(self):
        t, p = self.page("delay-protocol", "usenet")
        self.assertEqual((p["rows"][0]["before"], p["rows"][0]["after"]), ("torrent", "usenet"))
        self.assertIn(S._e(S.FIX_WHAT["delay-protocol"][0]), t)
        self.assertIn("puts the old value back", t)


class StrayLeavingSoonLibraries(unittest.TestCase):
    CFG = {"instances": {"movies": {"app": "radarr", "mode": "tiered", "url": "http://a"},
                         "kids": {"app": "radarr", "mode": "protect", "url": "http://b"}},
           "plex": {"url": "http://plex:32400", "sections": ["Movies"]},
           "leaving_soon": {"enabled": False, "grace_days": 21, "libraries": {
               "movies": {"section": "Movies", "server": "plex", "watched_more_than_days": 400},
               "kids": {"section": "Kids", "watched_more_than_days": 400},
               "radarr": {"section": "Movies", "watched_more_than_days": 730},
               "sonarr": {"section": "TV Shows", "watched_more_than_days": 730}}}}
    FORM = {"sec~movies": "Movies", "srv~movies": "plex", "wm~movies": "400"}

    def save(self, form):
        cfg = copy.deepcopy(self.CFG)
        mutate, what = S.ls_libraries_mutation(dict(self.FORM, **form), copy.deepcopy(cfg))
        mutate(cfg)
        return cfg, what

    def test_only_names_that_are_no_library(self):
        self.assertEqual(S.ls_stray_libraries(self.CFG), ["radarr", "sonarr"])      # never kids: it exists
        self.assertEqual(S.ls_stray_libraries({}), [])

    def test_the_page_offers_to_take_each_out(self):
        v = {"blocks": {"plex": self.CFG["plex"]}, "ls_libs": S.ls_library_rows(self.CFG),
             "ls_stray": S.ls_stray_libraries(self.CFG)}
        h = S.ls_libraries_html(v)
        self.assertIn("rules for 2 libraries you don't have", h)
        self.assertIn("name='stray~radarr'", h)
        self.assertNotIn("stray~kids", h)
        self.assertNotIn("stray~", S.ls_libraries_html(dict(v, ls_stray=[])))

    def test_a_tick_takes_out_that_entry_and_nothing_else(self):
        cfg, what = self.save({"stray~radarr": "1"})
        want = copy.deepcopy(self.CFG)
        del want["leaving_soon"]["libraries"]["radarr"]
        self.assertEqual(cfg, want)                 # still off, grace days, kids and sonarr as they were
        self.assertIn("radarr: its rules taken out", what)

    def test_a_forged_name_of_a_real_library_is_ignored(self):
        with self.assertRaises(S.NothingToSave):
            self.save({"stray~kids": "1", "stray~movies": "1"})

    def test_after_it_leaving_soon_passes_the_check(self):
        cfg, _ = self.save({"stray~radarr": "1", "stray~sonarr": "1"})
        del cfg["leaving_soon"]["libraries"]["kids"]        # a Read only one has its own refusal, not this one
        cfg["leaving_soon"]["enabled"] = True
        self.assertEqual(T.leaving_soon_conf_errors(cfg), [])

    def test_the_refusal_says_where_to_take_it_out(self):
        cfg = copy.deepcopy(self.CFG)
        cfg["leaving_soon"]["enabled"] = True
        errs = [e for e in T.leaving_soon_conf_errors(cfg) if "'radarr'" in e]
        t = S.config_refusal_words(errs[0])
        self.assertIn("there is no library called radarr", t)
        self.assertIn("Settings → Rules → Leaving Soon → Libraries", t)


if __name__ == "__main__":
    unittest.main()
