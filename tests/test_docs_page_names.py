"""The docs and the in-app help name pages the way the sidebar does since the site map (#63), and docs/write-gates.md
lists every small page write and every writer switch AGENTS.md must name.
Run: python3 -m unittest discover -s tests -v"""
import glob, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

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
        for old in ("TRaSH compare (Profiles)", "(Changes page)", "the Backups page lists", "Ranks → Organize",
                    "Ladder (preview)", "href='/tiers/organize'"):
            self.assertNotIn(old, src)
        self.assertIn("TRaSH compare (Ranks)", src)


class WriteGatesComplete(unittest.TestCase):
    def setUp(self):
        self.gates = _read("docs", "write-gates.md")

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

    def test_agents_names_the_category_and_quarantine_switches(self):
        agents = _read("AGENTS.md")
        rule8 = agents.split("8. **The owner presses every button.**", 1)[1].split("\n## ", 1)[0]
        for key in ("queue_clean.change_category", "qbit_writes.remove_files_to_quarantine"):
            self.assertIn(f"`{key}`", rule8)

    def test_agents_rule8_and_the_writer_switch_lists_agree(self):
        """AGENTS.md rule 8 names every switch in service.WRITER_SWITCH_KEYS (by its dotted name, a `block.part.*`
        wildcard, or a bare key name it lists, such as `allow_protected`), every dotted switch rule 8 names is in
        WRITER_SWITCH_KEYS (the Schedule's jobs, sweep.repair_quality and sweep.skip_file_only have their own checks), and Roll back's
        words cover exactly the same switches"""
        rule8 = _read("AGENTS.md").split("8. **The owner presses every button.**", 1)[1].split("\n## ", 1)[0]
        named = set(re.findall(r"`([a-z_][a-z0-9_.*-]*)`", rule8))
        keys = {f"{b}.{k}" for b, k in S.WRITER_SWITCH_KEYS}
        for key in sorted(keys):
            parts = key.split(".")
            bare = parts[-1] in named and parts[-1] != "enabled"     # "a job's `enabled`" doesn't name a block's
            ok = key in named or bare or any(
                n.endswith(".*") and key.startswith(n[:-1]) for n in named)
            self.assertTrue(ok, f"AGENTS.md rule 8 doesn't name the writer switch {key}")
        # sweep.skip_file_only (1.0.10) is no writer: it only makes the upgrade search skip titles (the Schedule's tick)
        # service.fetch_metadata_gate and service.confirm_dialog (1.1.0) are page security settings, not writer switches:
        # rule 8 names them so an agent never loosens or sets them
        # the upgrade search's fix lanes (sweep.lanes.<lane>, searches a day) are writers like sweep.repair_quality, with
        # their own checks: a number, not a switch, so the Schedule's danger confirm (sweep_lanes_turning_on) and Roll
        # back's (writers_turned_on) read them apart from WRITER_SWITCH_KEYS, and an import never proposes one
        # the upgrade search's guards (1.1.1) are on unless set to false: turning one off is the owner's (rule 8 says
        # never set one false), and no page field writes them
        own_checks = {"sweep.repair_quality", "sweep.skip_file_only", "service.fetch_metadata_gate",
                      "sweep.respect_handpicked", "sweep.respect_score_drift", "sweep.respect_compact_collections",
                      "sweep.respect_blocked",
                      "service.confirm_dialog", "sweep.lanes.language", "sweep.lanes.hdr", "sweep.lanes.badfile"}
        for n in sorted(named):
            if "." not in n or n.startswith("service.jobs.") or n in own_checks:
                continue
            if n.endswith(".*"):
                self.assertTrue(any(k.startswith(n[:-1]) for k in keys), n)
            else:
                self.assertIn(n, keys, f"AGENTS.md rule 8 names {n}, but WRITER_SWITCH_KEYS doesn't list it")
        self.assertEqual(set(S.ROLLBACK_SWITCH_WORDS), set(S.WRITER_SWITCH_KEYS))
        # each fix lane rule 8 names is one the page knows, and each has its danger confirm's words
        for L in S.SWEEP_FIX_LANES:
            self.assertIn(f"sweep.lanes.{L}", named)
            self.assertIn(f"sweep.lanes.{L}", S.SCHEDULE_WRITER_DOES)


if __name__ == "__main__":
    unittest.main()
