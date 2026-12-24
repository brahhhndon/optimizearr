"""1.0.9 review: the page's own words (About this page, Help's Where is what, the glossary) and the docs name the new
parts (Running and queued, Recommendations, the To fix bulk bar, Probably fine, Organize, your own ranks), and the
docs say the bulk caps as the code has them. Offline."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class PageWords(unittest.TestCase):
    def test_page_intro(self):
        tasks = " ".join(S.PAGE_INTRO["Tasks"])
        self.assertIn("Running and queued", tasks)
        self.assertIn("Run new and out of date checks", tasks)
        self.assertIn("Recommendations", " ".join(S.PAGE_INTRO["Apps"]))
        fix = " ".join(S.PAGE_INTRO["To fix"])
        for w in ("Search the ticked…", "Unmonitor the ticked…", "Skip the ticked for 30 days…", "asks first"):
            self.assertIn(w, fix)
        self.assertIn("Probably fine", " ".join(S.PAGE_INTRO["Upgrades"]))

    def test_help_where(self):
        self.assertIn("release group", S.HELP_PAGE_WORDS["/ladder"])
        self.assertIn("Recommendations", S.HELP_PAGE_WORDS["/apps"])
        self.assertIn("running and queued", S.HELP_PAGE_WORDS["/system/tasks"])

    def test_glossary_and_page_gloss(self):
        g = dict(S.GLOSSARY)
        for term in ("Recommendation", "Your own rank", "Organize"):
            self.assertIn(term, g)
        self.assertIn("no rank", g["Your own rank"])
        heads = set(re.findall(r"^## (.+)$", _read("docs", "glossary.md"), re.M))
        self.assertTrue({"Recommendation", "Your own rank", "Organize"} <= heads)
        self.assertIn(("recommendation", "recommendation"), S.PAGE_GLOSS["Apps"])
        self.assertIn(("your own rank", "your-own-rank"), S.PAGE_GLOSS["Ladder"])
        for title in ("Apps", "Ladder", "What if"):
            for _, gid in S.PAGE_GLOSS[title]:
                self.assertIn(gid, S.GLOSSARY_IDS, (title, gid))
        self.assertIn("href='/help#your-own-rank'", S.intro_html("Ladder"))
        for term, gid in (("level", "level"), ("stop line", "stop-line"), ("zone", "zone")):          # the Ladder's words
            self.assertIn((term, gid), S.PAGE_GLOSS["Ladder"])
            self.assertIn(f"href='/help#{gid}'", S.intro_html("Ladder"))


class Docs(unittest.TestCase):
    def test_write_gates_bulk_cap_wording(self):
        wg = _read("docs", "write-gates.md")
        self.assertNotIn("refuses a command with no bulk form or a\n  press past", wg)
        self.assertIn("the service counts the press", wg)
        self.assertIn("can only check the count it is given", wg)
        self.assertIn("| 40 (the page sends at most 40 commands in 10 minutes", wg)
        self.assertIn('its groups stay on "no rank"', wg)

    def test_caps_in_the_docs_match_the_code(self):
        self.assertEqual(T.BULK_ACT_MAX["snooze"], 40)
        self.assertEqual(T.BULK_ACT_MAX["snooze-series"], 40)
        self.assertNotIn("50 skips", _read("docs", "status-page.md"))
        self.assertIn("40 skips", _read("docs", "status-page.md"))
        safety = _read("docs", "safety.md")
        self.assertIn("**To fix's bulk commands.**", safety)
        self.assertIn("40 skips", safety)
        self.assertIn("checked again right before it is sent", safety)
        up = _read("docs", "upgrade-search.md")
        self.assertIn("**Skip the ticked for 30 days…**", up)
        self.assertIn("At most 40 a press", up)

    def test_tiers_doc_says_groups_stay_on_no_rank(self):
        self.assertIn('Removing a rank leaves its groups on "no rank"', _read("docs", "tiers.md"))

    def test_status_page_doc(self):
        doc = _read("docs", "status-page.md")
        # 1.1.2 (F4-01): the Before / Now pair is described once, on To fix's rows; Upgrades' short rows point there
        self.assertEqual(doc.count("a *Before* / *Now* pair in two aligned columns"), 1)
        self.assertIn("**All N on To fix →** opens the whole list", doc)
        # no very long prose lines (tables, the one quoted command and the Missed runs line, which test_docs_sync
        # reads as one line, stay as they are)
        for n, line in enumerate(doc.split("\n"), 1):
            if not line.lstrip().startswith(("|", ">", "- **Missed runs:**")):
                self.assertLessEqual(len(line), 160, n)


if __name__ == "__main__":
    unittest.main()
