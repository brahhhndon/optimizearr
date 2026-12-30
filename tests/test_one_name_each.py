"""1.3.0 (U6-5): one name for one thing on the pages. "Report only" is a job's mode and never the switch that stops every
writer (Pause all changes); "cutoff" is a quality and never a score (upgrade until score); Keep, Efficient and Lossless are
styles, never variants, per-title copies or exceptions. Config keys, commands and log lines keep their names. Offline.
Run: python3 -m unittest tests.test_one_name_each -v"""
import ast
import glob
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# old words -> the few strings that may still hold them, as patterns
OLD = {
    r"Report only (?:is|was|off|on)\b|[Tt]urn report only|\bReport only:": (
        r"Report only: (?:ON|OFF) \(",                       # the service log's line of the save
        r"\AReport only is on \(Settings → General\)\Z",     # the search's stored state; the page says _SWEEP_PAUSE_REASONS
        r"\A Report only is on: \Z"),                        # a job's log line
    r"[Cc]utoff scores?\b|[Ss]core cutoff|[Tt]arget score|score target": (
        r"\bquality profiles upgrade until score cutoff score\b",     # the search box still finds the old word
        r": Upgrade until score \(cutoff score before 1\.3\.0\)\."),       # Help names the old word beside the new one
    r"[Pp]er-title (?:cop|exception)|\b(?:Keep|Efficient|Lossless) variant|Keep ?/ ?Efficient (?:lists?|copies)": (
        r"\bpreferences prefer taste per-title copies variants\b",       # the search box still finds the old word
        r"Before 1\.3\.0 the pages also called them variants or per-title copies\.",      # Help, the same
        r"\Ais a Keep variant\Z"),                                       # reads the upgrade search's own words
}


def page_strings():
    """(file, line, text) of every string in the page's code that isn't a docstring"""
    for p in sorted(glob.glob(os.path.join(ROOT, "service_parts", "*.py"))):
        with open(p, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                yield os.path.basename(p), n.lineno, n.value


class OneNameEach(unittest.TestCase):
    def test_no_page_text_uses_an_old_name(self):
        bad, used = [], set()
        for f, line, text in page_strings():
            for old, fine in OLD.items():
                if re.search(old, text):
                    ok = [x for x in fine if re.search(x, text)]
                    used.update(ok)
                    if not ok:
                        bad.append(f"{f}:{line}: {text[:120]!r}")
        self.assertEqual(bad, [])
        self.assertEqual({x for fine in OLD.values() for x in fine} - used, set(), "an exception nothing needs any more")

    def test_help_keeps_the_two_meanings_apart(self):
        g = dict(S.GLOSSARY)
        self.assertIn("A job that lists", g["Report only"])
        self.assertIn("Pause all changes", g["Report only"])
        self.assertIn("nothing is changed, sent or deleted", g["Pause all changes"])
        self.assertIn("The quality at which", g["Cutoff"])
        self.assertIn("Upgrade until score", g["Cutoff"])
        self.assertFalse([t for t in g if re.search(r"(?i)variant|exception|per-title", t)])
        self.assertIn("styles", S.GLOSSARY_IDS)
        for term, old in (("Pause all changes", "report only"), ("Cutoff", "cutoff score before 1.3.0"),
                          ("Styles (Standard, Efficient, Lossless, Keep)", "variants or per-title copies")):
            self.assertIn(old, g[term])                 # someone who knows the old name finds the new one

    def test_the_search_box_finds_the_new_and_the_old_name(self):
        for q in ("report only", "pause all changes", "stop everything"):
            self.assertEqual(S.jump_match(q)[0][1], "/settings?tab=general#report-only", q)

    def test_a_gates_refusal_is_said_by_the_switchs_name(self):
        for what in ("PUT /movie/1 on radarr", "qBittorrent torrents/delete", "a quarantine move"):
            said = S.stop_line_words(f"STOP: BLOCKED: {what}: {T.REPORT_ONLY_WORDS}")
            self.assertEqual(said, "All changes are paused (Settings → General). Nothing was sent.", what)
        rep = {"libraries": {"radarr": {"state": "held", "off": ["X"], "words": T.REPORT_ONLY_WORDS}}, "at": T.now().isoformat()}
        for page in (S.render_indexer_retest(rep), " ".join(S.indexer_retest_lines(rep))):
            self.assertIn("ll changes are paused (Settings → General)", page)
            self.assertNotIn("Report only", page)

    def test_the_pause_says_what_goes_on(self):
        """it holds this tool's writers: not the alerts, the reads, Interactive Search or what the apps do by themselves"""
        self.assertIn("releases", S.ACT_READS)
        for text in (S.render_report_only_switch({"report_only": True}, True), S.report_only_confirm_text("on"),
                     dict(S.GLOSSARY)["Pause all changes"]):
            for w in ("Alerts", "checks that only read", "Interactive Search", "still run", "Radarr, Sonarr and your download clients"):
                self.assertIn(w, text)

    def test_the_switch_its_banner_and_its_notice_say_what_stops(self):
        card = S.render_report_only_switch({"report_only": False}, True)
        self.assertIn("<h2>Pause all changes ", card)
        self.assertIn("Pause all changes…</button>", card)
        self.assertIn("href='/help#pause-all-changes'", card)
        on = S.report_only_confirm_text("on")
        for w in ("No writer sends anything", "the upgrade search waits", "is refused", "Turn writers back on here"):
            self.assertIn(w, re.sub(r"\s+", " ", on))
        self.assertIn("All changes are paused:</b> no writer sends anything", S.REPORT_ONLY_BANNER)
        self.assertIn("nothing is changed, sent or deleted", S.ALERT_DO[S.REPORT_ONLY_ALERT].lower())


if __name__ == "__main__":
    unittest.main()
