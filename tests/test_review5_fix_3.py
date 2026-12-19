"""Review round 5, section C (words): "the arr" and "write" are gone from page text, Setup names its skipped step
once, "What to do:" is said once per section, the run-on headlines are one fact a line, and the cryptic lines are
plain. Each check reads the demo's rendered pages or the page source, so a new hit fails here."""
import ast
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import big_demo, get, text  # noqa: E402

ROOT = os.path.dirname(HERE)
PAGES = ["/", "/fix", "/fix?area=misscored", "/queue", "/changes", "/upgrades", "/search", "/indexers", "/apps",
         "/setup", "/help", "/system/about", "/trends", "/media", "/profiles", "/tiers", "/tiers/organize",
         "/settings?tab=schedule", "/settings?tab=integrations", "/settings?tab=libraries", "/system/tasks",
         "/storage", "/mismatches", "/leaving-soon", "/wanted", "/title?lib=radarr&id=5"]
# "the arr" and its kin: page text says Radarr/Sonarr, Radarr and Sonarr, or the app
ARR_RX = re.compile(r"\b(the|this|each|every|any|your|its|an|no) arrs?\b|\barr's\b|\barrs'", re.I)
# write words: the page says change(d), set, save or record. Kept, each with its reason:
#  - "another tool is probably writing this library": arrtool's drift line, quoted as the tool prints it
#  - "backup written to": the apply log's own line, shown on Changes as arrtool prints it
#  - "write-ahead log": SQLite's own name for its journal mode, on About's State database line (with
#    OPTIMIZEARR_STATE_DB=1)
WRITE_RX = re.compile(r"\b(writes?|written|wrote|writing)\b", re.I)
WRITE_KEPT = ("another tool is probably writing", "backup written to", "(write-ahead log)")

DEMO = None
RENDERED = {}


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)
    for p in PAGES:
        st, h = get(DEMO.port, p)
        if st == 200:
            RENDERED[p] = (h, text(h[h.find("<main"):h.rfind("</main>")] if "<main" in h else h))


def tearDownModule():
    DEMO.close()


def hits(rx, kept=()):
    out = []
    for p, (_h, t) in RENDERED.items():
        for m in rx.finditer(t):
            ctx = t[max(0, m.start() - 40):m.end() + 40]
            if not any(k in ctx for k in kept):
                out.append((p, ctx))
    return out


class RenderedWords(unittest.TestCase):
    def test_the_demo_pages_rendered(self):
        self.assertGreaterEqual(len(RENDERED), 20, sorted(RENDERED))

    def test_no_the_arr_in_visible_text(self):
        self.assertEqual(hits(ARR_RX), [])

    def test_no_write_words_in_visible_text(self):
        self.assertEqual(hits(WRITE_RX, WRITE_KEPT), [])

    def test_the_cleaned_pages_have_no_semicolon_joins(self):
        # the pages round 5 named: every sentence stands alone
        for p in ("/indexers", "/system/about", "/trends", "/help", "/media"):
            t = RENDERED[p][1]
            self.assertNotIn("; ", t, (p, t[max(0, t.find("; ") - 80):t.find("; ") + 80]))


def string_constants(path):
    """every string constant of a page source file that is not a docstring (a docstring is the first statement of a
    module, class or function)"""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    doc = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            b = n.body
            if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) and isinstance(
                    b[0].value.value, str):
                doc.add(id(b[0].value))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc:
            yield n.lineno, n.value


class SourceWords(unittest.TestCase):
    """the page text that no demo page reaches is checked in the source"""
    def parts(self):
        d = os.path.join(ROOT, "service_parts")
        return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".py")]

    def test_no_the_arr_in_a_page_string(self):
        # kept: a regex or a test of arrtool's own text (r"\bthe arr\b" in 09_changes.py reads arrtool's output)
        rx = re.compile(r"\b(the|this|each|every|any|your|its|an|no) arrs?\b|\barr's\b|\barrs'")
        bad = []   # '#arrs' is an anchor name, not words
        for p in self.parts():
            for ln, s in string_constants(p):
                if rx.search(s) and "\\b" not in s and "(?:" not in s and "#arrs" not in s:
                    bad.append((os.path.basename(p), ln, s[:80]))
        self.assertEqual(bad, [])

    def test_no_write_word_in_a_page_string(self):
        rx = re.compile(r"\b(writes?|written|wrote|writing)\b")
        # kept: arrtool lines the page quotes or parses, SQLite's write-ahead log, read/write mount modes, the
        # writer-switch terms that AGENTS.md and docs/write-gates.md define, and the step keys of APPLY_STEPS
        ok = re.compile(r"another tool is probably writing|backup written to|BLOCKED before any write|write-ahead|"
                        r"[Rr]ead/[Ww]rite|read-write|\bwritable\b|[Ww]riters?\b|write-gates|\\b|\(\?:")
        # code review 2 (7): the exact list, each with its reason (keyed by file and the string's start, not its line)
        kept = {
            # a file system error (errno 13) in the words the OS uses: read or write is what failed
            ("05_nav_style_script.py", "no permission to read or write "),
            ("05_nav_style_script.py", "Optimizearr can't read or write "),
            # APPLY_STEPS / PLAN_STEPS: step keys the Changes page and the apply log match on
            ("09_changes.py", "check what was written"),
            ("09_changes.py", "write the plan file"),
            # an element id (the qBittorrent writer switch, a writes key), not words
            ("14_settings.py", "<div class=wswitch id='sw-qbit-writes-"),
            # the container log at first start (a file was written to disk), never page text
            ("21_server.py", "): writing the generic example instead."),
            ("21_server.py", "No config found: wrote "),
            ("23_main.py", "setup code not written: "),
        }
        bad, seen = [], set()
        for p in self.parts():
            for ln, s in string_constants(p):
                if rx.search(s) and not ok.search(s) and " " in s and len(s) > 14:
                    key = next((k for k in kept if k[0] == os.path.basename(p) and s.startswith(k[1])), None)
                    if key:
                        seen.add(key)
                    else:
                        bad.append((os.path.basename(p), ln, s[:90]))
        self.assertEqual(bad, [])
        self.assertEqual(kept - seen, set(), "a kept entry no longer matches: take it out")

    def test_no_the_arr_in_an_arrtool_string(self):
        # code review 2 (7): arrtool's output strings (shown on the page as job results, plans and errors) say
        # Radarr/Sonarr too. Docstrings and comments are not scanned (string_constants); a regex is kept
        rx = re.compile(r"\b(the|this|each|every|any|your|its|an|no) arrs?\b|\barr's\b|\barrs'")
        d = os.path.join(ROOT, "arrtool_parts")
        files = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".py")]
        self.assertGreater(len(files), 5)
        kept = set()     # (file, the string's start) with a reason, none today
        bad = []
        for p in files:
            for ln, s in string_constants(p):
                if rx.search(s) and "\\b" not in s and "(?:" not in s and \
                        not any(k[0] == os.path.basename(p) and s.startswith(k[1]) for k in kept):
                    bad.append((os.path.basename(p), ln, s[:80]))
        self.assertEqual(bad, [])


class SetupSkippedStep(unittest.TestCase):
    """the owner's two names (2026-12-18) replaced round 5's one: tests/test_setup_two_names.py checks them"""
    def test_the_old_one_name_words_are_gone(self):
        t = RENDERED["/setup"][1]
        self.assertNotIn("isn't needed", t)
        self.assertNotIn("aren't needed", t)
        with open(os.path.join(ROOT, "service_parts", "07_help_tasks.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn(" · Optional (", src)          # no longer one fold for both kinds


class WhatToDoOnce(unittest.TestCase):
    def test_a_to_fix_section_says_what_to_do_once(self):
        html = RENDERED["/fix"][0]
        sections = re.split(r"<h2", html)
        said = [s.count("<b>What to do:</b>") for s in sections]
        self.assertTrue(any(said), "no What to do: on /fix at all")
        self.assertLessEqual(max(said), 1, said)


class RunOnHeadlines(unittest.TestCase):
    def test_media_servers_lead_is_one_fact_a_line(self):
        html = RENDERED["/media"][0]
        self.assertGreaterEqual(html.count("<span class=ln>"), 3)

    def test_upgrade_search_headline_is_lines(self):
        html = RENDERED["/search"][0]
        self.assertGreaterEqual(html.count("<span class=ln>"), 2)
        with open(os.path.join(HERE, "test_no_semicolon_walls.py"), encoding="utf-8") as fh:
            self.assertNotIn("search_summary_html", fh.read())

    def test_indexers_opening_is_lines(self):
        html = RENDERED["/indexers"][0]
        self.assertRegex(html, r"<p class=ixlead><span class=ln>")


class CrypticLines(unittest.TestCase):
    def test_wizard_map_names_the_plan(self):
        # review 5 fix 2 owns this line; review 6 (F2 9): "The plan changes it: the group PixelForge joins it."
        with open(os.path.join(ROOT, "service_parts", "08_setup_wizard.py"), encoding="utf-8") as fh:
            self.assertIn("The plan changes it: {why}.", fh.read())

    def test_organize_says_old_score_to_new_score(self):
        t = RENDERED["/tiers/organize"][1]
        # review 6 (F1-11): radarr's one staged change is a group move: no score changes, so no arrow is promised
        self.assertIn("No score on this ladder changes, so no row shows an arrow.", t)

    def test_no_sample_legend(self):
        t = RENDERED["/tiers"][1]
        self.assertIn("No sample means no example file in your library.", t)

    def test_schedule_waiting_jobs_line(self):
        t = RENDERED["/settings?tab=schedule"][1]
        self.assertRegex(t, r"\d+ of \d+ jobs are ticked but wait for an app you haven't set up")

    def test_changes_apply_the_plan_is_a_list(self):
        html = RENDERED["/changes"][0]
        # code review 2 (9): the demo has a plan to apply, so the list is checked every run
        self.assertIn("Apply the plan:", html)
        self.assertRegex(html, r"Apply the plan:</p><ol class=alist><li>Backups first")   # review 6: numbered


if __name__ == "__main__":
    unittest.main()
