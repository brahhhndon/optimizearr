"""Docs that must agree with the code: docs/tiers.md's generated tables and every score it names, and every config
key the docs write in backticks (e.g. `service.jobs.sweep.enabled`) must be one the config check accepts.
Run from the tool folder:  python3 -m unittest tests.test_docs_sync -v"""
import glob, json, os, re, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

# what the next release says (changes/) is held to the same words as what is out
CHANGELOGS = [os.path.join(ROOT, "CHANGELOG.md")] + sorted(glob.glob(os.path.join(ROOT, "changes", "*.md")))
DOCS = [os.path.join(ROOT, f) for f in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "SECURITY.md")] + \
    sorted(glob.glob(os.path.join(ROOT, "docs", "*.md")))
SCHEMA = _testenv.load_json(os.path.join(ROOT, "config", "schema", "instances.schema.json"))
DATA = _testenv.load_json(os.path.join(ROOT, "data", "tiers.json"))
TIERS_MD = _testenv.read(os.path.join(ROOT, "docs", "tiers.md"))


class TiersDoc(unittest.TestCase):
    def test_generated_parts_are_current(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gen_docs.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_tier_samples_are_current(self):
        # data/tier-samples.json (the Rank ladder's Explain samples, shipped in the image) follows tests/fixtures.json
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gen_samples.py"), "--check"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_x265_table_lists_the_datas_groups(self):
        """N2-4: YAWNTiC moved to Tier 5 in the data and stayed in Tier 6 here"""
        rows = dict(re.findall(r"^\| `([a-z0-9]+)` \| x265 [^|]+\| \d+ \| ([^|]+) \|", TIERS_MD, re.M))
        self.assertEqual(set(rows), set(DATA["x265_tiers"]))
        for k, t in DATA["x265_tiers"].items():
            if not t.get("trusted_groups"):
                self.assertEqual(sorted(x.strip() for x in rows[k].split(",")), sorted(t["names"]), k)

    def test_every_score_row_matches_the_data(self):
        rows = re.findall(r"^\| `([a-z0-9_]+)` \| ([−+-]?\d+) \|", TIERS_MD, re.M)
        self.assertTrue(rows)
        for k, v in rows:
            if k in DATA["scores"]:
                self.assertEqual(int(v.replace("−", "-").lstrip("+")), DATA["scores"][k], k)

    def test_every_score_key_is_documented(self):
        # keys shown as a tier or a label rather than as a `key` row, each with the sentence that states its score
        shown = {"t1": r"x264 Tier 1 \| (\d+)", "t2": r"x264 Tier 2 \| (\d+)", "t3": r"x264 Tier 3 \| (\d+)",
                 "large264": r"\*\*Large x264\*\* scores (\d+)", "legacy264": r"`LEGACY264` scores (\d+)",
                 "legacy264lo": r"`LEGACY264LO` scores (\d+)", "legacy265": r"`LEGACY265` scores (\d+)",
                 "legacy264hq": r"`LEGACY264HQ` scores (\d+)", "legacy_remux": r"files score (\d+) \(`legacy_remux`\)",
                 "legacyreplace": r"`LEGACYREPLACE` scores (\d+)"}
        missing = []
        for k, v in DATA["scores"].items():
            if k.startswith("_") or not isinstance(v, int):
                continue
            if k in shown:
                m = re.search(shown[k], TIERS_MD)
                self.assertTrue(m, f"{k}: '{shown[k]}' not in docs/tiers.md")
                self.assertEqual(int(m.group(1)), v, k)
            elif f"`{k}`" not in TIERS_MD:
                missing.append(k)
        # hevc_webdl_untouched's score is the decision's own setting (config/instances.example.json)
        self.assertEqual(sorted(set(missing) - {"hevc_webdl_untouched"}), [], "score keys not in docs/tiers.md")

    def test_guard_scores_quoted_outside_tiers_md_are_current(self):
        """docs/diagnostics.md and docs/FAQ.md quote the language-guard scores in prose; they drifted once
        (diagnostics said -2000 after dual_extra became -3000)"""
        diag = _testenv.read(os.path.join(ROOT, "docs", "diagnostics.md"))
        faq = _testenv.read(os.path.join(ROOT, "docs", "FAQ.md"))
        s = DATA["scores"]
        self.assertIn(f"scores {s['not_original']} or {s['dual_extra']} ({s['dual_extra_addon']} on an addon library)",
                      diag)
        self.assertIn(f"`Dual audio (extra language)` ({s['dual_extra']})", faq)


# dotted names in the docs that start like a config key but aren't one
NOT_CONFIG = {"sweep.stop",                       # the sweep's stop file in the state folder (docs/install.md)
              "service.type", "service.cfcache"}  # Helm values (docs/kubernetes.md)


def _resolve(node, parts):
    """walk a dotted key through the schema; True when the config check would accept it"""
    for i, p in enumerate(parts):
        if "$ref" in node:
            node = SCHEMA["$defs"][node["$ref"].split("/")[-1]]
        if "oneOf" in node:
            node = node["oneOf"][0]              # one block or a list of it (several servers): the block's keys
        props = node.get("properties")
        if props is None:
            add = node.get("additionalProperties")
            if isinstance(add, dict) and add:
                node = add                       # a map ({name: ...}): any name
                continue
            return True                          # described as "any value": deeper keys aren't checked here
        if p not in props:
            return node.get("additionalProperties") is not False   # an open object takes keys the schema doesn't list
        node = props[p]
    return True


def _open_blocks():
    """the blocks the schema leaves open ({"type": "object"}): the keys arrtool's own config check accepts in each,
    by dotted prefix ("*" is any name, such as a library)"""
    return {
        ("queue_clean",): set(T.QUEUE_CLEAN_DEFAULTS),
        ("queue_clean", "categories"): set(T.QUEUE_CLEAN_DEFAULTS["categories"]),
        ("queue_clean", "ignore"): set(T.QUEUE_IGNORE_KEYS),
        ("queue_clean", "strikes"): {"default"} | set(T.QUEUE_CATEGORIES),
        ("qbit_writes",): set(T.QBIT_WRITES_DEFAULTS),
        ("qbit_writes", "signals"): set(T.SIGNALS_DEFAULTS),
        ("qbit_writes", "space_pause"): set(T.SPACE_PAUSE_DEFAULTS),
        ("qbit_writes", "mover_pause"): set(T.MOVER_PAUSE_DEFAULTS),
        ("qbit_writes", "category_moves"): set(T.CATEGORY_MOVES_DEFAULTS),
        ("leaving_soon",): set(T.LEAVING_SOON_KEYS),
        ("leaving_soon", "delete"): set(T.LS_DELETE_DEFAULTS),
        ("leaving_soon", "plex_promote"): set(T.LS_PROMOTE_KEYS),
        ("leaving_soon", "efficient_first"): set(T.LS_EFFICIENT_FIRST_DEFAULTS),
        ("leaving_soon", "libraries", "*"): set(T.LEAVING_SOON_LIB_KEYS),
        ("quarantine",): set(T.QUARANTINE_DEFAULTS),
        ("integrity_scan",): set(T.INTEGRITY_DEFAULTS),
        ("cross_seed",): set(T.CROSS_SEED_KEYS),
        ("unpackerr",): set(T.UNPACKERR_KEYS),
    }


def _open_ok(parts, blocks=None):
    """a dotted key under an open block: each part after the longest known prefix must be a key arrtool knows"""
    blocks = _open_blocks() if blocks is None else blocks
    for n in range(len(parts) - 1, 0, -1):
        for pre, keys in blocks.items():
            if len(pre) == n and all(a == "*" or a == b for a, b in zip(pre, parts)):
                return parts[n] in keys
    return True


class ConfigKeysInDocs(unittest.TestCase):
    def test_backticked_keys_exist(self):
        top = set(SCHEMA["properties"])
        inst = SCHEMA["$defs"]["instance"]
        blocks = _open_blocks()
        bad = []
        for path in DOCS:
            text = _testenv.read(path)
            for key in sorted(set(re.findall(r"`([a-z_]+(?:\.[a-z0-9_-]+)+)`", text))):
                if key in NOT_CONFIG or re.search(r"\.(py|json|jsonl|md|ya?ml|xml|sh|svg|png)\Z", key):
                    continue
                parts = key.split(".")
                if parts[0] in top:
                    ok = _resolve(SCHEMA, parts) and _open_ok(parts, blocks)
                elif parts[0] in inst.get("properties", {}) and parts[0] not in ("url", "app"):
                    ok = _resolve(inst, parts)
                else:
                    continue                     # not a config key (a file name, a Helm value, an API method)
                if not ok:
                    bad.append(f"{os.path.relpath(path, ROOT)}: `{key}`")
        self.assertEqual(bad, [], "config keys the config check would refuse")

    def test_the_resolver_catches_a_bad_key(self):
        self.assertFalse(_resolve(SCHEMA, ["sweep", "enabled"]))
        self.assertTrue(_resolve(SCHEMA, ["connection", "host"]))          # connection is an open object
        self.assertTrue(_resolve(SCHEMA, ["service", "jobs", "sweep", "enabled"]))
        self.assertTrue(_resolve(SCHEMA["$defs"]["instance"], ["features", "language_guards"]))
        self.assertFalse(_resolve(SCHEMA["$defs"]["instance"], ["features", "language_guard"]))
        # open blocks: a misspelled nested key is caught against arrtool's own key sets
        self.assertFalse(_open_ok(["queue_clean", "strike_rule"]))
        self.assertTrue(_open_ok(["queue_clean", "strike_rules"]))
        self.assertFalse(_open_ok(["qbit_writes", "signals", "nohl_tags"]))
        self.assertFalse(_open_ok(["leaving_soon", "libraries", "movies", "watched_more_then_days"]))
        self.assertTrue(_open_ok(["leaving_soon", "libraries", "movies", "watched_more_than_days"]))
        self.assertFalse(_open_ok(["leaving_soon", "plex_promote", "homes"]))



class StatusPageDoc(unittest.TestCase):
    def test_missed_runs_list_is_the_catch_up_set(self):
        """docs/status-page.md names exactly the jobs that run once at start after a missed time"""
        import service as S
        doc = _testenv.read(os.path.join(ROOT, "docs", "status-page.md"))
        lines = doc.splitlines()
        i = next(k for k, x in enumerate(lines) if x.startswith("- **Missed runs:**"))
        # the bullet's own text, wrapped over its lines (up to the next bullet or sub-bullet)
        para = [lines[i]]
        for x in lines[i + 1:]:
            if not x.startswith("  ") or x.lstrip().startswith("- "):
                break
            para.append(x.strip())
        named = " ".join(para).split(" run once when")[0]
        for n in S.CATCH_UP_JOBS:
            self.assertIn(n, named, n)
        for n in ("detect-deletions", "queue-clean", "leaving-soon", "backup", "profile-templates"):
            self.assertNotIn(n, S.CATCH_UP_JOBS)
            self.assertNotIn(n, re.split(r"[ ,]+", named))

    def test_readme_block_scores_match_the_data(self):
        readme = _testenv.read(os.path.join(ROOT, "README.md"))
        self.assertEqual(DATA["scores"]["hdr_block"], -20000)
        self.assertIn("HDR/DV on 1080p is −20000", readme)
        self.assertNotIn("Blocks score −10000, so", readme)


class _Captured(Exception):
    pass


def _subcommands():
    """arrtool's subcommands, from the parser main() builds (stopped before it parses anything)"""
    import argparse
    from unittest import mock
    got = {}

    def grab(self, *a, **k):
        got["p"] = self
        raise _Captured

    with mock.patch.object(argparse.ArgumentParser, "parse_args", grab):
        try:
            T.main(["doctor"])
        except _Captured:
            pass
    return next(a.choices for a in got["p"]._actions if isinstance(a, argparse._SubParsersAction))


class ReadmeNumbers(unittest.TestCase):
    """the counts the README states, against the code and data/tiers.json"""
    readme = _testenv.read(os.path.join(ROOT, "README.md"))

    def test_cli_command_count_and_json_flag(self):
        subs = _subcommands()
        m = re.search(r"(\d+) CLI commands, each with `--only <library>` \(and `--json` on ([^)]*)\)", self.readme)
        self.assertTrue(m, "README's CLI command sentence")
        self.assertEqual(int(m.group(1)), len(subs))
        with_json = sorted(n for n, sp in subs.items() if any("--json" in x.option_strings for x in sp._actions))
        self.assertEqual(sorted(re.split(r", | and ", m.group(2))), with_json)
        self.assertTrue(all(any("--only" in x.option_strings for x in sp._actions) for sp in subs.values()))

    def test_x265_and_blocked_group_counts(self):
        sc = DATA["scores"]
        x264_floor = min(sc["t1"], sc["t2"], sc["t3"])
        above = below = 0
        for t in (v for v in DATA["x265_tiers"].values() if isinstance(v, dict)):
            key = {8: "prof", 7: "sev", 6: "sartre", 5: "qxr", 4: "taoe", 3: "tigole"}.get(t["rank"])
            if key:
                score = sc[key]
            elif t["rank"] == 2:
                score = sc["mid"]
            else:                                   # rank 1 (compact, MeGusta) and 0 (fallback)
                score = max(sc["compact"], sc["megusta"], sc["fallback"])
            above, below = (above + 1, below) if score > x264_floor else (above, below + 1)
        words = {4: "four", 9: "Nine"}
        self.assertIn(f"{words[above]} x265 formats", self.readme)
        self.assertIn(f"{words[below]} small-file x265 formats sit below", self.readme)
        groups = {g.lower() for v in DATA["x264_groups"].values() if isinstance(v, list) for g in v}
        self.assertLess(abs(len(groups) - 230), 10, "README says about 230 x264 groups")
        self.assertLess(abs(len(DATA["lq_groups"]) - 90), 10, "README says about 90 blocked groups")
        self.assertLess(abs(len(DATA["lq_soft"]) - 110), 10, "README says about 110 more lose a few points")
        self.assertLess(abs(len(DATA["lq_title"]) - 30), 5, "README says about 30 fake-title patterns")
        self.assertEqual(sc["lq_soft"], -25)

    def test_mutation_kill_count(self):
        """the README's mutation-kill count is the test functions in tests/test_mutation_kills*.py"""
        n = sum(len(re.findall(r"^    def test", _testenv.read(f), re.M))
                for f in glob.glob(os.path.join(HERE, "test_mutation_kills*.py")))
        m = re.search(r"(\d+) mutation-&#8288;kill tests", self.readme)
        self.assertTrue(m, "README's mutation-kill sentence")
        self.assertEqual(int(m.group(1)), n)


class DownloadClientDocs(unittest.TestCase):
    """the docs name every client's read methods and writes switch, and no longer call
    Transmission, Deluge and rTorrent read only"""
    dl = _testenv.read(os.path.join(ROOT, "docs", "download-clients.md"))

    def test_every_read_method_is_listed(self):
        section = self.dl.split('## What "only reads" means in code', 1)[1].split("\n## ", 1)[0]
        for cls in (T.TransmissionClient, T.DelugeClient, T.RTorrentClient, T.NzbgetClient):
            for method in sorted(cls.READ_METHODS):
                self.assertIn(f"`{method}`", section, f"{cls.__name__}: {method}")

    def test_each_torrent_switch_is_named(self):
        status = _testenv.read(os.path.join(ROOT, "docs", "status-page.md"))
        for key in ("qbit_writes.enabled", "transmission.writes", "deluge.writes", "rtorrent.writes"):
            self.assertIn(f"`{key}`", status)
        example = _testenv.load_json(os.path.join(ROOT, "config", "instances.example.json"))
        for kind in ("transmission", "deluge", "rtorrent"):
            self.assertIn('"writes": true', example[f"_{kind}_example"]["_about"], kind)

    def test_no_doc_calls_the_other_torrent_clients_read_only(self):
        stale = ("torrent clients other than\nqBittorrent", "torrent clients other than qBittorrent",
                 "tested against fakes only (qBittorrent", "They stay Read only", "Torrent clients it writes to | qBittorrent |",
                 "the three in the middle are Read only")
        for path in DOCS + CHANGELOGS:
            text = _testenv.read(path)
            for phrase in stale:
                self.assertNotIn(phrase, text, os.path.relpath(path, ROOT))

    def test_the_jobs_name_every_clients_switch(self):
        """the torrent jobs run on any client's switch (qbit_writes_conf()["any"]), not qbit_writes.enabled alone"""
        conf = T.qbit_writes_conf({"transmission": {"url": "http://t:9091", "writes": True}})
        self.assertTrue(conf["any"])
        self.assertFalse(conf["enabled"])
        for path in ("download-clients.md", "commands.md"):
            text = re.sub(r"\s+", " ", _testenv.read(os.path.join(ROOT, "docs", path)))
            for bad in ("needs `qbit_writes.enabled`", "until `service.jobs.qbit-signals.apply` and `qbit_writes.enabled`",
                        "`qbit_writes.category_moves.enabled`, `qbit_writes.enabled` and",
                        "`category_moves.enabled`, `qbit_writes.enabled` and",
                        "It is off until all three are on: `qbit_writes.enabled`"):
                self.assertNotIn(bad, text, path)


class PageLabelsInDocs(unittest.TestCase):
    """a bold button, tab or pill name quoted in docs/status-page.md (Status, and System: Tasks and Activity) must be
    text the page's own code can show, so a renamed label fails here instead of staying stale in the docs (the
    words sweep once left "Written by jobs" and "Check for edits in the arrs" behind). Narrow on purpose"""

    # bold phrases in those sections that are not a label on the page, each with the reason
    NOT_LABELS = {
        "The verdict line": "a description term, not a label",
        "The list": "a description term",
        "Tiles": "a description term",
        "A safety check that isn't set up": "a description term",
        "Open <library>'s logs ↗": "built from a library name",
        "Turned off in Prowlarr (N)": "a count is added to the label",
        "Tasks and logs → Tasks": "a menu path: the page's tab names are checked one by one",
        "Tasks and logs → Logs": "a menu path",
        "Time zone": "a description term for the setting's line",
        "Sort and filter (1.0.8)": "a version note follows the label",
        "Re-checks by themselves": "a description term",
        "Fixed just now: checking again…": "built from a state in code",
        "Missed runs": "a description term",
    }

    def test_quoted_labels_exist_in_the_page_code(self):
        src = _testenv.service_source()
        lines = _testenv.read(os.path.join(ROOT, "docs", "status-page.md")).splitlines()
        wanted, grab = [], False
        for ln in lines:
            if ln.startswith("## "):
                grab = ln in ("## Status", "## System")
            if not grab:
                continue
            for m in re.finditer(r"\*\*([^*\n]+?)\*\*", ln):
                name = m.group(1).strip().rstrip(":").strip()
                if name not in self.NOT_LABELS:
                    wanted.append(name)
        self.assertGreater(len(wanted), 30)
        missing = []
        for name in wanted:
            base = re.split(r" \(N\)", name)[0].rstrip("…").strip()
            if base not in src and name not in src:
                missing.append(name)
        self.assertEqual(missing, [], "a label the docs quote that no page code can show: rename it in the docs "
                         "(or in NOT_LABELS with a reason)")

    def test_the_allowlist_has_no_stale_entries(self):
        doc = _testenv.read(os.path.join(ROOT, "docs", "status-page.md"))
        for name in self.NOT_LABELS:
            self.assertIn("**" + name, doc, name)

    def test_old_names_are_gone(self):
        for f in [os.path.join(ROOT, "docs", x) for x in ("status-page.md", "install.md")] + CHANGELOGS:
            text = _testenv.read(f)
            for old in ("Written by jobs", "Check for edits in the arrs", "Host /var/run (read-only)"):
                self.assertNotIn(old, text, f)


class ChangelogPolishFold(unittest.TestCase):
    def test_1_1_0_polish_sits_in_a_closed_fold(self):
        """owner, 2026-12-19: every Polish line kept, under a closed "More small fixes" fold that GitHub's release
        page renders (blank lines around the markdown inside, no `open`)"""
        text = _testenv.read(os.path.join(ROOT, "CHANGELOG.md"))
        sect = text[text.index("## Version 1.1.0"):text.index("## Version 1.0.10")]
        head = "**Polish**\n\n<details>\n<summary>More small fixes</summary>\n\n- "
        self.assertEqual(sect.count(head), 1)
        fold = sect[sect.index(head):sect.index("</details>")]
        self.assertGreater(fold.count("\n- "), 20)
        self.assertNotIn("\n**", fold[2:])                  # the fold holds the Polish list only
        self.assertIn("\n\n</details>\n\n**", sect)
        self.assertEqual(sect.count("<details"), 1)
        self.assertEqual(sect.count("</details>"), 1)


class GoingBack(unittest.TestCase):
    """docs/install.md, Going back a version: every setting 1.2.12 didn't know (tried on its own code) is in its two rows"""
    WHOLE = ("sweep.extra_searches_per_day", "sweep.max_gb_per_week", "sweep.wait_while_watching", "service.jobs.early-fakes",
             "service.jobs.legacy-groups", "integrity_scan.recheck_per_run", "report_only.until", "watch_audit.variant_rules", "ended",
             "codec", "added_before")
    QUEUE = ("queue_clean.remove_imported_fakes", "queue_clean.remove_left_behind", "queue_clean.give_up_days")

    def test_the_rows_for_1_2_12(self):
        doc = _testenv.read(os.path.join(ROOT, "docs", "install.md"))
        rows = [x for x in doc.splitlines() if x.startswith("| 1.2.12")]
        self.assertEqual(len(rows), 2)
        for row, keys in zip(rows, (self.WHOLE, self.QUEUE)):
            for k in keys:
                self.assertIn(f"`{k}`", row)
        self.assertIn("only when its queue cleaning runs", rows[1])


class SecurityRoutesCount(unittest.TestCase):
    def test_security_md_counts_the_script_routes(self):
        import service as S
        sec = re.sub(r"\s+", " ", _testenv.read(os.path.join(ROOT, "SECURITY.md")))
        m = re.search(r"short fixed list of (\d+) routes", sec)
        self.assertTrue(m, "SECURITY.md names the number of JS_POSTS routes")
        self.assertEqual(int(m.group(1)), len(S.JS_POSTS))
        # and lists each one
        for route in S.JS_POSTS:
            self.assertIn("`" + route + "`", sec, route)


if __name__ == "__main__":
    unittest.main()
