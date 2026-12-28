"""The docs and the in-app help name pages the way the sidebar does since the site map (#63), and docs/write-gates.md
lists every small page write and every writer switch AGENTS.md rule 8 is about.
Run: python3 -m unittest discover -s tests -v"""
import glob, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from test_docs_links import slug  # noqa: E402

# page names the site map retired: History is the Activity log, Backups is Undo an apply, Search is Upgrade search,
# Dictionarry is a Ranks tab, About sits under Tasks and logs, Move back… is on To fix → Storage ideas, the Tier
# ladder is the Rank ladder, and `/fleet` is the Apps page. ("Activity → History" is the arr's own page and stays.)
RETIRED = (
    r"(?<!Activity → )\bHistory (?:lists|records|shows|under)\b", r"\b(?:in|on) History\b", r"\*\*History\*\* page",
    r"\bon Backups\b", r"\bBackups page\b", r"\bBackups → Restore", r"To fix → Quarantine", r"`/dict`, a Profiles tab",
    r"System → About\b", r"\bChanges page\b", r"\bPlex page\b", r"\bform on Search\b", r"\*\*Search\*\* page",
    r"TRaSH page\b", r"\bTier ladder\b", r"\bSearch page\b", r"`/fleet`",
    # the wizard's tab is Setup wizard; Status shows "Config check: passed", never the CLI's VERIFY PASSED
    r"\*\*Guided setup\*\*", r"(?:wait for|Watch for|must say|once|until) `?\*{0,2}VERIFY PASSED",
    # To fix areas the words sweep renamed (code review round 2, item 10)
    r"Encodes the arr holds as Remux", r"\bArr settings changed\b",
    # 1.1.2 (the owner's decision 1 of 2026-12-21): Organize is part of the Ladder, which is no preview any more
    r"Ranks → Organize\b", r"`/tiers/organize`\)? shows", r"Ladder \(preview\)", r"1\.1\.2, \*\*preview\*\*",
)


def _docs():
    top = [os.path.join(ROOT, n) for n in ("README.md", "AGENTS.md", "CONTRIBUTING.md")]
    for p in top + sorted(glob.glob(os.path.join(ROOT, "docs", "*.md"))):
        with open(p, encoding="utf-8") as fh:
            yield os.path.relpath(p, ROOT), fh.read()


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class DocsPageNames(unittest.TestCase):
    def test_docs_use_the_sidebar_names(self):
        bad = [f"{name}: {m.group(0)!r}" for name, text in _docs() for rx in RETIRED for m in re.finditer(rx, text)]
        self.assertEqual(bad, [])

    def test_docs_name_the_to_fix_areas_by_their_page_titles(self):
        areas = dict(S.FIX_AREAS)
        for area, docs in (("mislabeled-remux", ("write-gates.md", "status-page.md", "commands.md")),
                           ("settings", ("status-page.md",))):
            for d in docs:
                self.assertIn(areas[area], _read("docs", d), d)

    def test_help_and_messages_use_the_sidebar_names(self):
        src = _testenv.service_source()
        for old in ("TRaSH compare (Profiles)", "TRaSH compare (Ranks)", "(Changes page)", "the Backups page lists", "Ranks → Organize",
                    "Ladder (preview)", "href='/tiers/organize'"):
            self.assertNotIn(old, src)
        self.assertIn("TRaSH compare (Ladder → Other guides)", src)


class WriteGatesComplete(unittest.TestCase):
    def setUp(self):
        self.gates = _read("docs", "write-gates.md")

    def test_the_index_links_every_section_once(self):
        """an ordinary change is made with only its own sections read, so none may be missing from the index
        (tests/test_docs_links.py checks that each link leads to a heading)"""
        index = self.gates.split("\n## Index\n", 1)[1].split("\n## ", 1)[0]
        heads = [h for h in re.findall(r"(?m)^##+ (.+)$", self.gates) if h != "Index"]
        self.assertEqual(re.findall(r"\]\(#([^)]+)\)", index), [slug(h) for h in heads])

    def test_every_settings_post_and_setup_hide_is_listed(self):
        for path in tuple(S.SETTINGS_POSTS) + (S.SETUP_HIDE_POST,):
            if path == S.CONFIG_POST:
                continue
            self.assertRegex(self.gates, r"`(?:POST )?" + re.escape(path) + r"[`,]", path)

    def test_overlay_pin_and_the_rules_tab_are_listed(self):
        self.assertIn("**overlay-pin** (`--apply`)", self.gates)
        self.assertRegex(self.gates, r"A config save \([^)]*\bRules\b")

    def test_danger_confirm_list_names_every_danger_page(self):
        sec = self.gates.split("## Danger confirms", 1)[1].split("\n## ", 1)[0]
        for name in ("Schedule", "Remove the N flagged", "Undo this run…", "Relabel…", "Discard staged changes…", "Restore…",
                     "Rotate…"):
            self.assertIn(name, sec, name)

    def test_protected_library_category_move_is_documented(self):
        self.assertRegex(self.gates, r"allows only the one queue\s+`DELETE` shape, and the bound post-import category move")

    def test_the_writer_switch_section_and_the_code_lists_agree(self):
        """docs/write-gates.md, "Writer switches", names every switch in the code's lists by its dotted name, and
        names nothing the code doesn't list but the six with their own checks. Roll back's words cover the same ones"""
        named = set(re.findall(r"`((?:[a-z_]+\.)[a-z0-9_.-]+|report_only|home_look)`",
                               self.gates.split("\n## Writer switches\n", 1)[1].split("\n## ", 1)[0]))
        code = {f"{b}.{k}" for b, k in S.WRITER_SWITCH_KEYS} | \
            {f"service.jobs.{j}.enabled" for j in S.SCHEDULE_WRITERS} | \
            {f"service.jobs.{j}.apply" for j in S.APPLY_JOBS} | \
            {f"sweep.lanes.{k}" for k in S.SWEEP_SET_LANES} | {"sweep.own_score_under"} | \
            {f"sweep.{k}" for k in S.arrtool.SWEEP_GUARD_KEYS.values()}
        # three names the config check refuses (test_docs_sync allows no such dotted key in a doc): said in words there
        refused = ["leaving_soon.allow_protected", "queue_clean.allow_protected", "queue_clean.apply"]
        self.assertEqual(sorted(code - named), refused, "in the code's lists, not in docs/write-gates.md")
        self.assertEqual(named - code, set(self.OWN_CHECKS))
        self.assertEqual(set(S.ROLLBACK_SWITCH_WORDS), set(S.WRITER_SWITCH_KEYS))
        for k in S.SWEEP_SET_LANES:                      # each fix lane, and own_score, has its danger confirm's words
            self.assertIn(f"sweep.lanes.{k}", S.SCHEDULE_WRITER_DOES)

    # switches in none of the code's lists: sweep.skip_file_only is no writer (it only skips titles), the two
    # service.* ones and home_look (kept in secrets.json) are the page's security settings, and Roll back's confirm reads the other two on their own
    OWN_CHECKS = ("home_look", "report_only", "service.confirm_dialog", "service.fetch_metadata_gate", "sweep.hold_hdr",
                  "sweep.hold_lossless", "sweep.repair_quality",
                  "sweep.skip_file_only")

    def test_agents_rule8_points_at_every_list_and_names_the_rest(self):
        """AGENTS.md rule 8 is a principle and the names of the code's lists: each list it names exists in the file it
        gives, and a switch in no list is named in the rule itself"""
        rule8 = _read("AGENTS.md").split("8. **The owner presses every button.**", 1)[1].split("\n## ", 1)[0]
        flat = re.sub(r"\s+", " ", rule8)
        for name, path in (("WRITER_SWITCH_KEYS", "service_parts/14_settings.py"),
                           ("SCHEDULE_WRITERS", "service_parts/17_media_servers.py"),
                           ("APPLY_JOBS", "service_parts/01_helpers.py"),
                           ("SWEEP_SET_LANES", "service_parts/10_queue_storage.py"),
                           ("SWEEP_GUARD_KEYS", "arrtool_parts/sweep.py")):
            self.assertRegex(flat, rf"`{name}` \({re.escape(path)}")
            self.assertRegex(_read(*path.split("/")), rf"(?m)^{name} = ")
        for key in self.OWN_CHECKS:
            self.assertIn(f"`{key}`", rule8)
        for say in ("never turns a writer on or a guard off", "never presses a page button", "ticks a tick box",
                    "never runs script in the page", "when unsure, it is one"):
            self.assertIn(say, flat)


if __name__ == "__main__":
    unittest.main()
