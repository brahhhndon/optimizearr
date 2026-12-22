"""`docs/screenshots/make.py --unraid --big`: a real-sized Unraid install for review screenshots and page tests. Every
page answers on it, in both states, without a process or an outside connection; the default demo (the README's)
is unchanged by the new flags; Changes and Apps say how many read-only libraries they leave out (8.2); the default
demo's skipped titles have names, and the one it can't name is worded plainly, its button not repeating the season
(8.4)."""
import datetime
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import REAL_CONNECT, M, S, big_demo, get, plain_names, text  # noqa: E402
from test_demo_hermetic import LINT_EXTRA, PAGES  # noqa: E402
from _csscheck import first_number  # noqa: E402

APPLIED = STAGED = None
READ_ONLY = ["radarr-4k", "radarr-docs", "sonarr-4k", "sonarr-kids"]
DEFAULT = {}        # what the default demo looked like, taken before the big demos are served
SERVED = {}         # the default demo's pages, served before the big demos
FIFO = {}           # two demos closed first-in first-out: what the process looked like after each close


def _default_shape(**kw):
    tmp = tempfile.mkdtemp()
    try:
        svc = M.build(tmp, **kw)
        with open(svc.config_path) as fh:
            cfg = json.loads(fh.read().replace(tmp, "TMP"))
        S.TITLE_NAME_FN = svc.title_name
        keys = [r["key"] for r in M.T.read_json_quiet(os.path.join(svc.state_dir, "search-report.json"))["snoozed"]]
        return {"cfg": cfg, "fleet": sorted(svc.report("fleet")["instances"]), "jobs": svc.jobs,
                "files": len(M.ALL_FILES), "ui": sorted(M.UI), "edits": len(svc.changes_status()["edits"]),
                "labels": [S.search_key_label(k) for k in keys],
                "menus": [S.snooze_menu(S.key_snooze(k, svc.libs(), True), "/search") for k in keys],
                "unknown": M.SNOOZED_UNKNOWN,
                "usage": json.loads(M.demo_explain([sys.executable, "arrtool.py", "profile-usage", "--names",
                                                    "radarr,sonarr"]).stdout)}
    finally:
        shutil.rmtree(tmp, True)


def _default_served():
    """the README demo served: its /search page, and the To fix rows of two upgrade-search give-ups (one the audit
    lists, one it doesn't)"""
    with big_demo(state=None, unraid=False, big=False) as d:
        SERVED["search"] = get(d.port, "/search")[1]
        svc, report = d.svc, d.svc.report

        def with_give_ups(name):
            r = report(name)
            if name == "search":
                r = dict(r or {}, give_up=[{"key": "sonarr:950:1", "streak": 5, "next": 0},
                                           {"key": "sonarr:101:4", "streak": 5, "next": 0}])
            return r
        svc.report = with_give_ups
        SERVED["fix"] = {i["id"]: i["what"] for i in svc.fix_items() if str(i.get("id")).startswith("search:")}


def _closed_out_of_order():
    """two demos, the first closed first: the second keeps its TZ, hooks and tables until it closes too, then the
    process is as it was before either"""
    tz, hook = os.environ.get("TZ"), S.NOW_PLAYING_FN

    def sentinel(*a, **k):
        return None
    os.environ["TZ"] = "America/New_York"
    time.tzset()
    S.NOW_PLAYING_FN = sentinel
    try:
        first = big_demo(state=None, unraid=True, big=False)
        try:
            second = big_demo(state=None, unraid=True, big=False)
        except BaseException:
            first.close()
            raise
        first.close()
        FIFO["after_first"] = (os.environ.get("TZ"), S.NOW_PLAYING_FN is sentinel, M.VARIANT["unraid"],
                               get(second.port, "/system/tasks")[0])
        second.close()
        FIFO["after_both"] = (os.environ.get("TZ"), S.NOW_PLAYING_FN is sentinel, M.VARIANT["unraid"],
                              socket.socket.connect is REAL_CONNECT)
    finally:
        if tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = tz
        time.tzset()
        S.NOW_PLAYING_FN = hook


def setUpModule():
    global APPLIED, STAGED
    _default_served()
    _closed_out_of_order()
    hooks = {k: v for k, v in vars(S).items() if k.endswith("_FN") and k.isupper()}
    try:
        # the README demo: with no flags, with the flags off, and after the tables were set for a big build
        DEFAULT["plain"] = _default_shape()
        DEFAULT["flags_off"] = _default_shape(unraid=False, big=False, state=None)
        M.reset_variant(unraid=True, big=True)
        M.big_files()
        DEFAULT["after_big"] = _default_shape()
    finally:
        for k, v in hooks.items():
            setattr(S, k, v)
    APPLIED = big_demo("applied")
    try:
        STAGED = big_demo("staged")
    except BaseException:
        APPLIED.close()
        raise


def tearDownModule():
    for d in (STAGED, APPLIED):
        if d is not None:
            d.close()


def clean_words():
    path = os.environ.get("OPTIMIZEARR_CLEAN_WORDS") or os.path.join(os.path.dirname(HERE), "private",
                                                                     "clean-tree-words.txt")
    if not os.path.isfile(path):
        return [], []
    words, allow = [], []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            (allow if line.lower().startswith("allow:") else words).append(
                line[6:].strip().lower() if line.lower().startswith("allow:") else line.lower())
    return words, allow


class EveryPageAnswers(unittest.TestCase):
    @staticmethod
    def pages():
        # /tasks is an old address (404 on every demo): Tasks is /system/tasks; and one generated title page
        lib, item = sorted(k for k in M.BIG_INDEX if k[0] == "sonarr-docs")[0]
        return list(dict.fromkeys([p for p in PAGES if p != "/tasks"] + LINT_EXTRA +
                                  ["/system/tasks", "/backups", f"/title?lib={lib}&id={item}"]))

    def crawl(self, demo):
        bad = []
        for page in self.pages():
            st, body = get(demo.port, page)
            if st != 200 or "Traceback" in body or "This page failed" in body:
                bad.append((page, st))
        return bad

    def test_every_page_answers_in_both_states(self):
        for name, demo in (("applied", APPLIED), ("staged", STAGED)):
            with self.subTest(state=name):
                self.assertEqual(self.crawl(demo), [])
                self.assertEqual(demo.spawned, [])
                self.assertEqual(demo.dialed, [])

    def test_no_owner_words_on_any_page(self):
        # the contributor's own list when there is one (OPTIMIZEARR_CLEAN_WORDS), and always the shapes no demo may
        # show: a real-looking container name and the home-network range the demo's made-up address isn't in
        words, allow = clean_words()
        words = words + ["binhex", "192.168.0."]
        hits = []
        for name, demo in (("applied", APPLIED), ("staged", STAGED)):
            for page in self.pages():
                st, body = get(demo.port, page)
                low = body.lower()
                for a in allow:
                    low = low.replace(a, "")
                hits += [(name, page, w) for w in words if w in low]
        self.assertEqual(hits, [])


class TheBigInstall(unittest.TestCase):
    def test_twelve_libraries_four_read_only(self):
        inst = APPLIED.svc.cfg["instances"]
        self.assertEqual(sum(1 for c in inst.values() if c["app"] == "radarr"), 6)
        self.assertEqual(sum(1 for c in inst.values() if c["app"] == "sonarr"), 6)
        self.assertEqual(sorted(n for n, c in inst.items() if c["mode"] == "protect"), READ_ONLY)
        self.assertEqual(S.readonly_libraries(APPLIED.svc.libs()), READ_ONLY)
        fl = APPLIED.svc.report("fleet")
        self.assertIn("lidarr", fl["instances"])
        # the archived Readarr is an old copy: out of the live apps, in the archived list (1.0.4, 1.F28)
        self.assertNotIn(M.BIG_ARCHIVE, fl["instances"])
        self.assertIn(M.BIG_ARCHIVE, fl["archived"])
        for n, v in fl["instances"].items():
            if n != M.BIG_ARCHIVE:
                self.assertIn("AllowedHostsCheck", [h["source"] for h in v["health"]], n)
        self.assertIn("AllowedHostsCheck", [h["source"] for h in fl["prowlarr"]["health"]])
        # current versions the write gate takes (Radarr 6, Sonarr 4)
        model = APPLIED.svc.load_model()
        for app in ("radarr", "sonarr"):
            self.assertIsNone(M.T.version_gate(model, app, M.BIG_VERSIONS[app])[0])

    def test_scale_and_the_4k_pairs(self):
        files = M.ALL_FILES
        movies = sum(1 for r in files if r["app"] == "radarr")
        eps = sum(1 for r in files if r["app"] == "sonarr")
        self.assertGreater(movies, 2800)
        self.assertGreater(eps, 8500)
        hd = {r["title"] for r in files if r["lib"] == "radarr"}
        uhd = {r["title"] for r in files if r["lib"] == "radarr-4k"}
        self.assertGreater(len(hd & uhd), 400)

    def test_unraid_connection_and_guards(self):
        con = APPLIED.svc.cfg["connection"]
        self.assertEqual(con["method"], "local")
        self.assertNotIn("mover_pid", con)
        self.assertTrue(os.path.isfile(os.path.join(con["appdata"], "radarr", "config.xml")))
        self.assertEqual(os.environ.get("TZ"), "UTC")
        g = {x["guard"]: x["state"] for x in APPLIED.svc._guards()[0]}
        self.assertEqual((g["cache"], g["mover"], g["parity"], g["queue"]), ("ok", "wait", "ok", "ok"))
        for path in ("/search", "/setup", "/settings?tab=general"):
            _, page = get(APPLIED.port, path)
            self.assertNotIn(APPLIED.tmp, page, path)           # the temp folder never shows (/host/appdata)

    def test_keys_has_no_radarr_or_sonarr_rows_on_unraid(self):
        _, page = get(APPLIED.port, "/settings?tab=keys")
        self.assertNotIn("RADARR", page)
        self.assertNotIn("SONARR", page)
        self.assertIn("read from each app's own settings", text(page))

    def test_options_off_as_a_new_owner_has_them(self):
        cfg = APPLIED.svc.cfg
        self.assertFalse(cfg["leaving_soon"]["enabled"])
        self.assertNotIn("queue_clean", cfg)
        self.assertEqual(cfg["plex"]["sections"], [])
        self.assertFalse((cfg.get("quarantine") or {}).get("enabled"))
        self.assertFalse(any(v for k, v in cfg["notify"].items() if not k.startswith("_")))

    def test_applied_state(self):
        svc = APPLIED.svc
        cs = svc.changes_status()
        self.assertEqual(cs["edits"], [])
        self.assertEqual(S.plan_freshness(cs, cs["plan"])[0], "current")
        self.assertEqual((cs["apply"]["rc"], cs["apply"]["verify_rc"]), (0, 0))
        self.assertEqual(sum(1 for b in svc.backups() if b["label"] == "pre-apply"), 2)
        log = "\n".join(cs["apply"]["log"])
        self.assertEqual(log.count("arrtool apply"), 2)
        self.assertLess(log.index("POST-APPLY CHECKS FAILED"), log.index("APPLY: done"))
        self.assertTrue(S.plan_has_nothing(cs["plan_details"], cs["plan"]))

    def test_staged_state(self):
        cs = STAGED.svc.changes_status()
        self.assertEqual(len(cs["edits"]), 2)
        self.assertEqual(S.plan_freshness(cs, cs["plan"])[0], "current")

    def test_staged_plan_names_one_set_of_libraries(self):
        # round 26 (L1): the staged plan covers every Managed library and no Read only one, and its log, counts and
        # folds are made from it, so Changes says one number and one list of libraries
        pr = STAGED.svc.plan_result
        with open(pr["file"]) as fh:
            plan = json.load(fh)
        with open(STAGED.svc.config_path) as fh:
            insts = json.load(fh)["instances"]
        managed = sorted(n for n, c in insts.items() if c.get("mode") == "tiered")
        self.assertEqual(sorted(plan["instances"]), managed)
        self.assertFalse(set(plan["instances"]) & set(READ_ONLY))
        total = sum(M.T.count_ops(v["ops"]) for v in plan["instances"].values())
        self.assertTrue(pr["changes"].startswith(f"{total} change(s) planned across {len(managed)} instance(s)"))
        with open(os.path.join(STAGED.svc.state_dir, "logs", "plan.log")) as fh:
            log = fh.read()
        for n in READ_ONLY:
            self.assertIn(f"{n} (Read only)", log)
            self.assertNotIn(f"===== {n} ", log)
        for n in managed:
            self.assertIn(f"===== {n} (", log)
        words = text(get(STAGED.port, "/changes")[1])
        self.assertIn(f"Apply will make {total} changes in {len(managed)} libraries", words)
        # step 2 counts it the same way (round 26 E/F: plan_total_words, "planned in")
        # 1.0.9 item 17: the result and the count each on a line of their own
        self.assertIn(f"{total} changes planned in {len(managed)} libraries.", words)

    def test_results_from_an_older_version(self):
        svc = APPLIED.svc
        j = svc.jobs["hygiene-audit"]
        self.assertEqual((j["rc"], j["fails"], j["summary"]), (1, 3, "HYGIENE AUDIT: 11 findings"))
        self.assertNotIn("runs", j)                             # 1.0.1 kept no run list
        self.assertIn("job failed: hygiene-audit", svc.problems)
        self.assertLess(abs((svc.next["hygiene-audit"] - M.NOW).total_seconds() - 6 * 86400), 3600)
        # make_old_results on its own, on any Service
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        other = S.Service.__new__(S.Service)
        other.state_dir, other.jobs, other.problems, other.next = tmp, {}, {}, {}
        M.make_old_results(other)
        self.assertEqual(other.jobs["hygiene-audit"]["fails"], 3)
        self.assertTrue(os.path.isfile(os.path.join(tmp, M.T.HYGIENE_REPORT)))

    def test_big_title_pages_answer_from_memory(self):
        lib, item = next(k for k in M.BIG_INDEX if k[0] == "sonarr-docs")
        st, page = get(APPLIED.port, f"/title?lib={lib}&id={item}")
        self.assertEqual(st, 200)
        self.assertIn(M.BIG_INDEX[(lib, item)]["title"], text(page))
        st, page = get(APPLIED.port, "/title?lib=radarr-kids&id=999999")
        self.assertEqual(st, 502)                               # not found, answered from memory
        self.assertIn("no title with id 999999", text(page))
        self.assertEqual(APPLIED.dialed, [])

    def test_area_hooks_are_laid_out(self):
        for area in ("fleet", "prowlarr", "tasks", "fix", "wanted", "title", "upgrades", "search", "storage", "media",
                     "settings", "changes", "activity"):
            self.assertTrue(callable(getattr(M, f"big_{area}")), area)


class ReadOnlyLibrariesSaid(unittest.TestCase):
    """8.2: Changes lists only the libraries it can change; it and Apps say how many read-only ones are left out"""

    def test_changes_names_the_read_only_count(self):
        _, page = get(APPLIED.port, "/changes")
        t = text(page)
        # what, the names as chips, then each fact a line (1.0.10: never one sentence)
        self.assertIn("4 libraries are set to Read only and left out:", t)
        for n in READ_ONLY:
            self.assertIn(f"<li><span class=chip><bdi class=libn>{n}</bdi></span></li>", page)
        self.assertIn("Optimizearr never changes their formats, profiles or scores.", t)
        self.assertIn("To have Optimizearr manage one, change its type from Read only on Settings → Libraries", t)
        # nothing to apply: no table, so the count is the fold's name in step 2 (the note inside it)
        self.assertIn("<details class='planlib rofold'><summary>4 Read only libraries left out</summary>", page)
        self.assertNotIn("read-only librar", t)
        self.assertEqual(page.count("id=readonly"), 1)
        for n in READ_ONLY:                                     # and the plan's libraries leave them out
            self.assertNotIn(f"<b>{n}</b> · ", plain_names(page))

    def test_apps_says_the_same_about_its_count(self):
        _, page = get(APPLIED.port, "/apps")
        t = text(page)
        self.assertIn("4 Radarr/Sonarr libraries among them are Read only:", t)
        self.assertIn("Optimizearr never changes their formats, profiles or scores, so Changes leaves "
                      "them out.", t)
        self.assertIn("The fix buttons on this page still work on them (each asks first).", t)
        # the names are chips (a list), not a sentence
        for n in ("radarr-4k", "radarr-docs", "sonarr-4k", "sonarr-kids"):
            self.assertIn(f"<li><span class=chip><bdi class=libn>{n}</bdi></span></li>", page)
        # the fix buttons write to these libraries too: the line never says they aren't written
        note = text(re.search(r"<div class=sc-block id=readonly-count>.*?</div>", page, re.S).group(0))
        self.assertNotIn("never changed", note)

    def test_the_note_in_words(self):
        self.assertEqual(S.readonly_note_html([]), "")
        one = text(S.readonly_note_html(["radarr-4k"]))
        self.assertTrue(one.startswith("1 library is set to Read only and left out: radarr-4k Optimizearr never "
                                       "changes its formats"), one)          # the name a chip (1.0.10)
        self.assertIn("change its type from Read only on Settings → Libraries", one)
        one_app = text(S.readonly_note_html(["radarr-4k"], "apps"))
        self.assertTrue(one_app.startswith("1 Radarr/Sonarr library among them is Read only:"), one_app)
        self.assertIn("<ul class=sc-chips><li><span class=chip>radarr-4k</span></li></ul>",
                      S.readonly_note_html(["radarr-4k"], "apps"))
        self.assertIn("still work on it (each asks first)", one_app)
        many = text(S.readonly_note_html([f"lib{i}" for i in range(14)], "apps"))
        self.assertIn("lib11", many)
        self.assertIn("and 2 more", many)
        self.assertNotIn("lib12", many)
        self.assertIn("&lt;b&gt;", S.readonly_note_html(["<b>"]))
        libs = {"a": {"app": "radarr", "mode": "protect"}, "b": {"app": "sonarr", "mode": "tiered"},
                "_archive-x": {"app": "radarr", "mode": "protect"}, "c": {"app": "radarr", "mode": "protect",
                                                                         "archived": True}}
        self.assertEqual(S.readonly_libraries(libs), ["a"])
        cs = dict(APPLIED.svc.changes_status(), read_only=["a"])
        page = text(S.render_changes(cs, {}))
        self.assertIn("1 library is set to Read only and left out: a ", page)
        self.assertIn("1 Read only library left out", page)


class DefaultDemoUnchanged(unittest.TestCase):
    """the README demo is the same with the new flags off, and after a big build's tables were set"""

    def test_same_with_no_flags(self):
        def same(d):
            return (d["cfg"], d["fleet"], sorted(d["jobs"]), d["files"], d["ui"], d["edits"], d["labels"])
        self.assertEqual(same(DEFAULT["plain"]), same(DEFAULT["flags_off"]))
        self.assertEqual(same(DEFAULT["plain"]), same(DEFAULT["after_big"]))
        d = DEFAULT["plain"]
        five = ["radarr", "radarr-4k", "sonarr", "sonarr-4k", "sonarr-anime"]
        self.assertEqual(sorted(d["cfg"]["instances"]), five)
        self.assertEqual(d["fleet"], five)
        self.assertEqual(d["ui"], five)
        self.assertEqual(d["cfg"]["connection"], {"method": "static", "host": "192.168.1.10"})
        self.assertTrue(d["cfg"]["leaving_soon"]["enabled"])
        self.assertNotEqual((d["jobs"].get("hygiene-audit") or {}).get("fails"), 3)
        self.assertLess(d["files"], 1000)
        self.assertEqual(d["edits"], 2)                         # still mid-review
        # the setup wizard's profiles step answers in the README demo too
        self.assertEqual(sorted(d["usage"]["libraries"]), ["radarr", "sonarr"])
        self.assertTrue(all(v["error"] is None and v["profiles"] for v in d["usage"]["libraries"].values()))

    def test_state_is_checked(self):
        tmp = os.path.join(tempfile.gettempdir(), "optimizearr-never-made")
        with self.assertRaises(ValueError):
            M.build(tmp, state="other")
        self.assertFalse(os.path.exists(tmp))                   # refused before anything is made


class SkippedTitlesHaveNames(unittest.TestCase):
    """8.4: the default demo's skipped titles are real series; the one id the last audit doesn't list is worded
    plainly, and its Stop skipping button says the season once"""

    def test_search_rows(self):
        labels = DEFAULT["plain"]["labels"]
        self.assertIn("Breaking Bad (2008) · season 4", labels)
        self.assertEqual(sum(1 for x in labels if "not in the last audit" in x), 1)
        self.assertIn("a title not in the last audit (sonarr, id 950) · season 1", labels)
        for menu in DEFAULT["plain"]["menus"]:
            aria = re.search(r"aria-label='([^']*)'", menu).group(1)
            self.assertTrue(aria.startswith("Stop skipping: "), aria)
            self.assertEqual(aria.count("season"), 1, aria)

    def test_search_page_row(self):
        # the served /search row: the title and its Stop skipping button each say the season once
        page = SERVED["search"]
        row = re.search(r"<tr role=row id='r-s-sonarr-950-1-[0-9a-f]+'>.*?</tr>", page, re.S).group(0)
        self.assertEqual(text(row).count("season 1"), 1, text(row))
        self.assertIn("a title not in the last audit (sonarr, id 950) · season 1", text(row))
        aria = re.search(r"aria-label='([^']*)'", row).group(1)
        self.assertEqual(aria, "Stop skipping: a title not in the last audit (sonarr, id 950) · season 1")

    def test_to_fix_names_it_the_same(self):
        # the upgrade search's give-ups on To fix: the same words as /search for the title the audit doesn't list
        fix = SERVED["fix"]
        self.assertEqual(fix["search:-:sonarr:950:1"], "a title not in the last audit (sonarr, id 950) S01")
        self.assertEqual(fix["search:-:sonarr:101:4"], "Breaking Bad (2008) S04")
        self.assertEqual(S.unknown_title_name("sonarr", 950), "a title not in the last audit (sonarr, id 950)")
        self.assertTrue(S.search_key_label("sonarr:950:1").startswith(S.unknown_title_name("sonarr", "950")))

    def test_a_title_named_with_its_season_keeps_one(self):
        t = {"instance": "sonarr", "item": "7", "season": "2", "title": "Show (2001) · season 2", "snoozed": True}
        self.assertIn("aria-label='Stop skipping: Show (2001) · season 2'", S.snooze_menu(t, "/search"))
        t["title"] = "Show (2001)"
        self.assertIn("aria-label='Stop skipping: Show (2001) season 2'", S.snooze_menu(t, "/search"))

    def test_unknown_id_answers_not_found(self):
        with self.assertRaises(RuntimeError):
            M.title_info(*DEFAULT["plain"]["unknown"])
        self.assertEqual(M.title_info("sonarr", 101)["title"], "Breaking Bad")


class DemosCloseInAnyOrder(unittest.TestCase):
    """tests/_bigdemo.py: closing the first of two live demos leaves the second's TZ, page hooks and tables alone;
    closing the last one puts back what was there before the first"""

    def test_first_in_first_out(self):
        self.assertEqual(FIFO["after_first"], ("UTC", False, True, 200))
        self.assertEqual(FIFO["after_both"], ("America/New_York", True, False, True))   # the patches are off too


class TheMoverLineIsArrtools(unittest.TestCase):
    def test_demo_mover_detail_is_what_arrtool_says(self):
        mover = next(g for g in M.unraid_guards() if g["guard"] == "mover")
        self.assertEqual(mover, next(g for g in M.T.local_guards({}, {}) if g["guard"] == "mover"))
        self.assertEqual(mover["state"], "wait")


def _rd(name):
    return M.T.read_json_quiet(os.path.join(APPLIED.svc.state_dir, name)) or {}


class TheBigDemoHasRealStates(unittest.TestCase):
    """the big demo's data (8.3): the states a real install's pages meet, in the shapes arrtool writes, and one story
    across Tasks, the reports and the pages"""

    def test_tasks_say_what_a_real_night_says(self):
        jobs = APPLIED.svc.jobs
        self.assertEqual(jobs["fleet"]["rc"], 0)
        self.assertIn("22 warning(s), 1 health error(s)", jobs["fleet"]["summary"])   # V17: + a cutoff score
        self.assertEqual((jobs["upgrade-report"]["rc"], jobs["upgrade-report"]["summary"]),
                         (0, "UPGRADE REPORT: 18 title(s) looping or downgraded, 0 new"))
        self.assertEqual(jobs["drift"]["rc"], 1)
        self.assertIn("radarr: 48 difference(s) from desired state", jobs["drift"]["summary"])
        # no Plex library is picked in the big demo: the snapshot's run says so in arrtool's fixed line (P20, 1.5)
        self.assertEqual(jobs["plex-snapshot"]["rc"], 0)
        self.assertTrue(S._NEEDS_SECTIONS_RX.match(jobs["plex-snapshot"]["summary"]))
        self.assertIn("needs a sab block", jobs["usenet-audit"]["summary"])
        self.assertEqual(jobs["integrity-scan"]["rc"], 2)       # needs a setting it has had since: Folders is set
        self.assertTrue(APPLIED.svc.cfg["storage"]["path_map"])
        self.assertEqual(_rd("scorecard.json").get("lq_candidates"), [])

    def test_logs_are_long_and_older_than_the_dots(self):
        sd = APPLIED.svc.state_dir
        with open(os.path.join(sd, "logs", "verify.log")) as fh:
            vlog = fh.read()
        # the newest run, from its dated ===== line (a library's own ===== line is inside the run)
        heads = [m.start() for m in re.finditer(r"^===== \d{4}-", vlog, re.M)]
        self.assertGreater(vlog[heads[-1]:].count("\n"), 400)
        self.assertEqual(len(APPLIED.svc.jobs["audit"]["runs"]), S.JOB_RUNS_KEPT)
        with open(os.path.join(sd, "logs", "audit.log")) as fh:
            self.assertEqual(fh.read().count("===== "), 2)         # rotated: two of its seven runs

    def test_job_summaries_agree_with_their_reports(self):
        jobs = APPLIED.svc.jobs
        mm = _rd("mismatches.json")["instances"]
        rows = [r for v in mm.values() for r in v["rows"]]
        self.assertIn(f"AUDIT: {len(rows)} mis-scored", jobs["audit"]["summary"])
        ic = sum(len(v["rows"]) for v in _rd("import-check.json")["instances"].values())
        self.assertEqual(jobs["import-check"]["summary"], f"IMPORT CHECK: {ic} suspect file(s)")
        self.assertIn(f"{len(_rd('groups-report.json')['new'])} new group(s)", jobs["groups-report"]["summary"])
        st = _rd("storage-audit.json")
        self.assertIn(f"{len(st['duplicates'])} duplicate(s), {len(st['copies_4k'])} 4K copies",
                      jobs["storage-audit"]["summary"])
        loops = sum(len(v["flagged"]) for v in _rd("upgrades.json")["instances"].values())
        self.assertIn(f"{loops} title(s)", jobs["upgrade-report"]["summary"])
        self.assertIn(f"{len(_rd('requests-audit.json')['requests'])} open request(s)",
                      jobs["requests-audit"]["summary"])
        # the verify job ran at the Apply's own time (Changes reads the same run)
        t = S.parse_iso(jobs["verify"]["last"])
        self.assertLess(abs((M.NOW - t).total_seconds() - 50 * 60), 120)

    def test_prowlarr_reads_like_a_real_one(self):
        p = APPLIED.svc.report("fleet")["prowlarr"]
        self.assertEqual(len(M.BIG_INDEXERS), 13)
        self.assertEqual(sum(1 for x in M.BIG_INDEXERS if not x[2]), 5)
        errs = [h for h in p["health"] if h.get("type") == "error"]
        self.assertEqual(len(errs), 1)
        self.assertTrue(all(n in errs[0]["message"] for n in M.BIG_NODEF))
        checks = collections_counter(f["check"] for f in p["findings"])
        self.assertEqual(checks["prowlarr-tags"], 8)
        _, page = get(APPLIED.port, "/indexers")
        self.assertIn("Harborline", text(page))
        # the page's own write, journaled: Harborline turned off after the Apps check
        jd = os.path.join(APPLIED.svc.state_dir, "journals")
        rows = []
        for f in os.listdir(jd):
            with open(os.path.join(jd, f)) as fh:
                rows += [json.loads(x) for x in fh]
        self.assertTrue(any(r.get("what") == "Prowlarr: Harborline: Enabled on \u2192 off" and r.get("phase") == "ok"
                            for r in rows))
        _, page = get(APPLIED.port, "/activity")
        self.assertIn("Harborline: Enabled on \u2192 off", text(page))

    def test_siblings_split_with_no_majority(self):
        fl = APPLIED.svc.report("fleet")
        long_ = [d for d in fl["drift"] if any(len(str(v)) > 150 for v in d["outliers"].values()) or
                 len(str(d["majority"])) > 150]
        self.assertTrue(long_)
        d = next(x for x in fl["drift"] if x["key"] == "standardMovieFormat")
        self.assertIsNone(d["majority"])                        # a tie: no majority
        self.assertTrue(d["split"])
        self.assertEqual(sorted(collections_counter(d["outliers"].values()).values()), [1, 2, 2])
        self.assertNotIn("radarr-4k", d["outliers"])           # compared with 4K libraries only, as the matrix does
        t = text(get(APPLIED.port, "/apps")[1])
        self.assertIn("Settings that differ between siblings (1)", t)
        self.assertIn("Movie file name format No majority", t)
        self.assertNotIn("split evenly", t.split("Settings that differ between siblings", 1)[1][:400])   # 2/2/1

    def test_apps_page_shows_each_fleet_state(self):
        t = text(get(APPLIED.port, "/apps")[1])
        # a finding ending in a (reason) clause
        # (1.0.10: the names one a line, the reason a line of its own after them)
        self.assertIn("Meridian Torrents A removed release can come straight back under another name.", t)
        # folder names with commas in them
        self.assertIn("5 folders in the root folders that no title owns", t)
        self.assertIn("Crimson, Harbor (2004)", t)
        # qBittorrent with stalled torrents, SABnzbd with downloads in post-processing (unpacking)
        # the version without its "v", as the others; what it is doing worked out from its own counts
        self.assertIn("qBittorrent 5.1.2 connected downloading 37 9 4 -", t)
        self.assertIn("SABnzbd 4.5.2 connected downloading 6 4 - 3", t)
        # a 4K library with ten titles that have no 1080p copy
        self.assertRegex(t, r"radarr-4k \u2194 radarr 10 The ")

    def test_scorecard_is_old_and_suggests_eight(self):
        sc = _rd("scorecard.json")
        self.assertEqual(sum(1 for r in sc["indexers"] if r.get("suggest") is not None), 8)
        t = S.parse_iso(APPLIED.svc.jobs["scorecard"]["last"])
        self.assertAlmostEqual((M.NOW - t).total_seconds() / 3600, 19, delta=0.1)
        orbit = next(r for r in sc["indexers"] if r["indexer"] == "Orbit NZB")
        self.assertLessEqual(orbit["success"], 40)
        # no grab carries Optimizearr's own labels: they are given to files after import
        self.assertFalse(any(S.is_legacy_group(g["group"]) for g in sc["groups"]))
        page = text(get(APPLIED.port, "/indexers")[1])
        self.assertIn("Orbit NZB fails many of its searches and is slow to answer and only 32% of its grabs import",
                      page)
        self.assertIn("Set the suggested priorities (7)", page)   # 8 suggested; DriftNZB is off in Prowlarr
        self.assertIn("Harborline", page)

    def test_to_fix_has_every_kind_of_row(self):
        mm = _rd("mismatches.json")["instances"]
        self.assertEqual((len(mm["radarr"]["rows"]), len(mm["sonarr"]["rows"])), (121, 226))
        self.assertEqual(sum(1 for r in mm["sonarr"]["rows"] if r["cause"] == "no_release_name"), 206)
        self.assertEqual(len(mm["radarr"]["remux"]), 2)
        ic = _rd("import-check.json")["instances"]
        probs = [p for v in ic.values() for r in v["rows"] for p in r["problems"]]
        self.assertGreaterEqual(sum(1 for p in probs if p.startswith("runs 25 min, expected about 120")), 9)
        self.assertEqual(sum(1 for p in probs if "Mbit/s overall" in p), 50)
        self.assertEqual(sum(1 for p in probs if p.startswith("no runtime")), 1)
        self.assertEqual(sum(1 for p in probs if p.startswith(("first audio track", "audio is"))), 24)
        self.assertEqual(sum(1 for r in _rd("watch-audit.json")["rows"] if r["kind"] == "keep"), 169)
        req = _rd("requests-audit.json")["requests"]
        self.assertEqual((len(req), sum(1 for r in req if "not released yet" in (r.get("blocker") or ""))), (25, 24))
        fl = [f for v in _rd("upgrades.json")["instances"].values() for f in v["flagged"]]
        self.assertEqual((len(fl), sum(1 for f in fl if f["imports"] == 2)), (18, 15))
        self.assertEqual(len(_rd("group-audit.json")["instances"]["sonarr"]["size_outliers"]), 5)

    def test_v17_states(self):
        # the review's states the layout check needs: each renders in the big demo
        t = text(get(APPLIED.port, "/settings?tab=integrations")[1])
        self.assertIn("Turn on the Cloudflare cache with Byparr…", t)
        self.assertIn("Other apps on this server", t)
        self.assertIn("Point Prowlarr's proxy here…", text(get(APPLIED.port, "/indexers")[1]))
        self.assertIn("exists ✓", text(get(APPLIED.port, "/settings?tab=rules")[1]))
        self.assertIn("Set it to what the formats reach…", text(get(APPLIED.port, "/apps")[1]))
        self.assertIn("LQ, blocked is picked for you", text(get(APPLIED.port, "/fix?area=newgroups")[1]))
        self.assertIn("Passed, but something changed since (an update, the rank data or your settings)",  # R2 S05-05
                      text(get(APPLIED.port, "/system/tasks")[1]))

    def test_fix_the_label_has_a_dry_run(self):
        # V18: the demo answers repair-quality --page, so Fix the label… shows its confirm, not "nothing to fix"
        rows = APPLIED.svc.remuxlabel_rows()
        ids = [k for k, r in rows.items() if r["ok"]][:1]
        self.assertTrue(ids)
        res = APPLIED.svc.remuxlabel_preview(ids)
        self.assertEqual(len(res["rows"]), 1)
        self.assertIn("Remux", res["rows"][0]["quality"])

    def test_to_fix_pages_show_each_kind_of_row(self):
        def area(a):
            return text(get(APPLIED.port, f"/fix?area={a}")[1])
        t = area("import")
        self.assertIn("All 9 episodes of this season run about 25 min", t)   # the short season, one row (1.2; V13: once)
        self.assertIn("Mbit/s overall: small for 1080p", t)                  # low bitrates
        self.assertIn("no runtime: the file may be unreadable", t)           # the unreadable file
        t = area("language")
        # 1.0.7: the 3 "English is in the file, just not first" titles share one tip row; 1.0.8: a group row with
        # them in its fold, and the 9 legacy-labeled ones one group row with one button (22 rows before)
        self.assertIn("Audio language (14)", t)
        self.assertIn("3 titles: English is in the file, just not first", t)
        self.assertIn("9 titles: English is in the file, just not first", t)
        self.assertIn("Let the upgrade search replace these 9…", t)
        self.assertNotIn("Filed as fine (3)", t)
        # language names, repeats collapsed (1.0.4, 7.24)
        self.assertIn("the first audio track is Spanish (tracks: Spanish, English)", t)
        self.assertIn("audio is French, German, Italian, +9 more: no English track", t)
        t = area("dubbed")
        # the radarr title Audio language lists too is a note here, not counted twice (1.0.4, 1.F40)
        self.assertIn("Dubbed: not in the original language (2 to do, 1 note)", t)
        self.assertRegex(t, r"\(S1, S2, S3\) sonarr · original English, but the audio is Italian, 27 files")
        t = area("subs")
        self.assertRegex(t, r"\(Specials, S1\) sonarr · original Japanese")    # a Specials (season 0) row
        t = area("newgroups")
        # the report holds tokens a name split leaves; the page leaves them out (1.0.4, 4.15)
        self.assertIn("New release groups to place (4)", t)             # V17: + an AI dub
        for token in ("x265", "HEVC", "GERMAN", "DDP5", "AAC2"):
            self.assertIn(token, [g for g in _rd("groups-report.json")["new"]])
        self.assertNotIn("e.g. Some.Title.2023.1080p.WEB-DL.HEVC.x265-HEVC", t)
        # the 24 not released yet are one line, not counted (1.0.4, 4.F23)
        self.assertIn("Requests not in your media server yet (1 to do, 1 note)", area("requests"))
        # 1.0.8 (A14): a season's 5 episodes are one group row (7 rows before)
        t = area("size")
        self.assertIn("Encodes far smaller than their group's norm (3)", t)
        self.assertIn("S02 · 5 episodes", t)
        # 169 Keep ideas in two libraries with no Keep: one line each (1.0.4, 4.11)
        self.assertIn("Often-watched titles to protect (0 to do, 2 notes)", area("keep"))
        # one of the 18 was replaced by a newer import since the scan: said apart, never in the count (P0, A8)
        self.assertIn("Replaced with worse, or back and forth (17 to do, 1 resolved since the scan)",
                      area("loops"))
        t = area("mislabeled-remux")
        self.assertIn("Encodes Radarr/Sonarr holds as Remux (2)", t)

    def test_suggested_ranks_eighteen_seventeen_never_grabbed(self):
        rows = APPLIED.svc.rank_suggestions()
        self.assertEqual((len(rows), sum(1 for r in rows if not r.get("grabs"))), (18, 17))
        kg = _rd("known-groups.json")["groups"]
        self.assertTrue(all(e.get("source") == "Dictionarry" and e.get("list") for v in kg.values() for e in v))
        self.assertIn("Suggested ranks (18)", text(get(APPLIED.port, "/ladder?sug=all")[1]))   # ranks-19: the Ladder's list

    def test_remux_rows_name_their_own_file(self):
        """each Encodes held as Remux row's reasons name its own group and release (arrtool's remux_row)"""
        for x in _rd("mismatches.json")["instances"]["radarr"]["remux"]:
            g = x["name"][:-4].rsplit("-", 1)[-1]
            self.assertTrue(any(w.startswith(f"{g} is an x265 encoder") for w in x["why"]), x)
            for w in x["why"]:
                m = re.match(r"(\w+) is an x265 encoder", w)
                self.assertTrue(m is None or m.group(1) == g, x)
                if w.startswith("the release name doesn't say Remux: "):
                    self.assertEqual(w.split(": ", 1)[1], x["name"][:-4])
        t = text(get(APPLIED.port, "/fix?area=mislabeled-remux")[1])
        for x in _rd("mismatches.json")["instances"]["radarr"]["remux"]:
            self.assertIn(x["title"], t)

    def test_upgrades_search_and_storage(self):
        up = _rd("upgrades.json")["instances"]
        # the 18 looping titles' 39 imports are in radarr's counts: 15 + 3 downgrades, 2 same, 1 unknown
        self.assertEqual(sum(v["imports"] for v in up.values()), 3147)
        self.assertEqual(sum(v["counts"].get("up", 0) for v in up.values()), 2888)
        self.assertEqual(up["radarr"]["counts"].get("down"), 18)
        self.assertAlmostEqual(sum(v["space"]["30"]["saved"] for v in up.values()) / 1e9, 7162.2, delta=0.05)
        # every upgrade shrank its file (the total is spread over them, never one row made to grow); a larger
        # repack at the same score grew its file
        self.assertTrue(all(r["old_size"] > r["size"] for v in up.values() for r in v["recent"]
                            if r.get("old_size") and r["change"] == "up"))
        t = text(get(APPLIED.port, "/upgrades")[1])
        self.assertIn("3,147 imports, 2,888 of them upgrades. Replacements saved 7.16 TB", t)
        self.assertIn("3,147 in 30 days", t)
        # the Downgrades filter lists the downgrades among the kept newest imports
        self.assertIn("Replaced with worse (3)", text(get(APPLIED.port, "/upgrades?show=down")[1]))
        self.assertNotIn("of them grew a file", t)
        sr = _rd("search-report.json")
        self.assertEqual(len(sr["budget"]["indexers"]), 8)
        self.assertIsNone(sr["budget"]["wait"])
        with open(os.path.join(APPLIED.svc.state_dir, "sweep-history.jsonl")) as fh:
            hist = [json.loads(x) for x in fh]
        self.assertEqual({h["lane"] for h in hist if "lane" in h}, {"x264", "cf_score"})
        self.assertTrue(any("quiet hours" in str(h.get("wait")) for h in hist))
        t = text(get(APPLIED.port, "/search")[1])
        self.assertIn("Paused by the quiet hours check on 10 days", t)
        # the caps table: the history's own counts, Now's number (1.1.3, C-03), not the hours-old report's
        self.assertIn("Searches in the last hour 0 no hourly cap config file", t)
        self.assertIn("0 searches in the last 24 h", t)
        self.assertIn("Searches in the last 24 h 0 no overall cap", t)
        self.assertIn("NZBVault 720 1000 a day (72% used)", t)                            # near its daily limit
        st = _rd("storage-audit.json")
        self.assertEqual(len(st["copies_4k"]), 866)
        self.assertEqual(len(st["duplicates"]), 2)
        self.assertEqual(min(c["gb"] for d in st["duplicates"] for c in d["copies"]), 1.8)
        st_page = get(APPLIED.port, "/storage")[1]
        self.assertIn("files in Read only libraries hidden", text(st_page))
        self.assertIn("radarr-classics", text(st_page))
    def test_backups_compare_with_hard_cases(self):
        svc = APPLIED.svc
        bs = [b for b in svc.backups() if b["label"] == "pre-apply"]
        lib = [n for n, c in svc.cfg["instances"].items() if c.get("mode") not in ("protect",)
               and c.get("app") in ("radarr", "sonarr")]                # make.py's order
        old, new = bs[-1]["name"], bs[0]["name"]
        d = svc.backup_compare(old, new, lib[0])["diff"]
        # renamed only in its capital letters: one "renamed" change, not a removed and an added format (1.F78)
        self.assertEqual((d["formats"]["added"], d["formats"]["removed"]), ([], []))
        self.assertEqual(d["formats"]["renamed"], [["x265 sev", "x265 SEV"]])
        self.assertEqual(len(d["profiles"]["changed"][0]["scores"]), 45)
        with self.assertRaises(ValueError):                    # in the older backup only
            svc.backup_compare(old, new, lib[-1])
        st, page = get(APPLIED.port, f"/backups?a={old}&b={new}&instance={lib[0]}")
        self.assertEqual(st, 200)

    def test_trends_and_weekly_are_new(self):
        days = {r["at"][:10] for r in S.load_history(APPLIED.svc.state_dir, 90, M.NOW)}
        self.assertEqual(len(days), 5)
        self.assertEqual(len(os.listdir(os.path.join(APPLIED.svc.state_dir, "reports"))), 1)
        # every Trends line is at one of the audit's runs, so never later than now, whatever the hour of the build
        runs = {S.parse_iso(r["at"]) for r in APPLIED.svc.jobs["audit"]["runs"]}
        for r in S.load_history(APPLIED.svc.state_dir, 90, M.NOW):
            self.assertIn(S.parse_iso(r["at"]), runs)
            self.assertLessEqual(S.parse_iso(r["at"]), S.parse_iso(M.at()))
        # the audit's report file is named from the audit job's own last run, as arrtool names it
        last = S.parse_iso(APPLIED.svc.jobs["audit"]["last"])
        md = [f for f in os.listdir(APPLIED.svc.state_dir) if re.match(r"^audit-\d{8}-\d{6}\.md\Z", f)]
        self.assertEqual(md, [f"audit-{last:%Y%m%d-%H%M%S}.md"])
        t = text(get(APPLIED.port, "/trends")[1])
        self.assertIn("Library audit 10 h ago : 349 mis-scored files in 3 libraries", t)
        self.assertIn("Files 9,355 in the scored libraries", t)

    def test_wizard_profiles_step_answers(self):
        svc = APPLIED.svc
        res = svc.profile_usage(["radarr", "sonarr", "nope"], fresh=True)
        self.assertIsNone(res["libraries"]["radarr"]["error"])
        self.assertGreater(res["libraries"]["radarr"]["profiles"][0]["titles"], 1000)
        self.assertTrue(res["libraries"]["nope"]["error"])
        svc.profile_usage(["radarr", "sonarr"], fresh=True)              # what Read the profiles leaves cached
        t = text(get(APPLIED.port, "/wizard?step=4")[1])
        n = res["libraries"]["radarr"]["profiles"][0]["titles"]
        self.assertIn(f"radarr · Radarr · Managed 1080p {n:,} titles", t)            # Round 26 J16

    def test_changes_plan_has_notes_and_undecided_formats(self):
        t = text(get(APPLIED.port, "/changes")[1])
        self.assertIn("note: OUTBOUND MOVES SUPPRESSED (Efficient/Keep): the overlay has unresolved titles", t)
        self.assertIn("2 overlay titles not found live (deleted or renamed)", t)
        self.assertIn("0 of 6 decided", t)
        self.assertIn("6 of your own formats (not made by Optimizearr) to keep or stop scoring", t)
        cs = APPLIED.svc.changes_status()
        self.assertTrue(S.plan_has_nothing(cs["plan_details"], cs["plan"]))     # still nothing to apply
        self.assertEqual(sum(len(v) for v in S.fmt_undecided(cs["plan_details"]).values()), 6)
        with open(os.path.join(APPLIED.svc.state_dir, "logs", "plan.log")) as fh:
            self.assertIn("    note: OUTBOUND MOVES SUPPRESSED", fh.read())


class BigTitlePagesAgree(unittest.TestCase):
    """the big demo's special title pages tell one story: the file, its history and the audit agree"""

    def test_special_titles_are_not_mis_scored(self):
        mm = _rd("mismatches.json")["instances"]
        listed = {(n, r["item"]) for n, v in mm.items() for r in v["rows"]}
        for key in (M.BIG_TITLE_UNREACHABLE, M.BIG_TITLE_ANNOUNCED, M.BIG_TITLE_HISTORY, M.BIG_TITLE_AT_CUTOFF):
            self.assertNotIn(key, listed)
            t = text(get(APPLIED.port, f"/title?lib={key[0]}&id={key[1]}")[1])
            self.assertNotIn("Scores wrong", t, key)

    def test_mis_scored_rows_are_about_their_own_file(self):
        files = {(r["lib"], r["item"]): r for r in M.ALL_FILES}
        mm = _rd("mismatches.json")["instances"]
        for r in mm["radarr"]["rows"]:
            f = files[("radarr", r["item"])]
            self.assertEqual(r["name"], os.path.basename(f["path"])[:-4])
            self.assertTrue(f["path"].endswith(f"-{r['group']}.mkv"))

    def test_unreachable_chain_ends_in_the_file(self):
        key = M.BIG_TITLE_UNREACHABLE
        res = M.title_info(*key)
        f = res["files"][0]
        imports = [h for h in res["history"] if h["event"] == "downloadFolderImported"]
        self.assertEqual((imports[0]["release"], imports[0]["score"]), (f["scene"], f["score"]))
        self.assertEqual([h["score"] for h in imports], sorted((h["score"] for h in imports), reverse=True))
        t = text(get(APPLIED.port, f"/title?lib={key[0]}&id={key[1]}")[1])
        # its target is above the most its profile can give: the page says so once, with Profiles (1.26)
        self.assertIn("(target 9,000). The most its profile can give a release is 5,700", t)

    def test_history_is_newest_first_and_tells_one_story(self):
        res = M.title_info(*M.BIG_TITLE_HISTORY)
        h = res["history"]
        dates = [datetime.datetime.fromisoformat(x["date"]) for x in h]
        self.assertEqual(dates, sorted(dates, reverse=True))
        ev = [x["event"] for x in h]
        self.assertEqual(ev[:4], ["movieFileRenamed", "downloadFolderImported", "movieFileDeleted", "grabbed"])
        imp, dele = h[1], h[2]
        self.assertEqual(h[0]["release"][:-4], imp["release"])                   # the new file renamed
        older = [x for x in h[3:] if x["event"] == "downloadFolderImported"][0]
        self.assertEqual(dele["release"], older["release"])                      # the earlier import deleted
        self.assertLess(dates[2], dates[1])                                      # deleted just before the import

    def test_cutoff_series_has_no_file_from_the_future(self):
        res = M.title_info(*M.BIG_TITLE_AT_CUTOFF)
        today = M.NOW.date().isoformat()
        self.assertTrue(all(e["air"] <= today for e in res["episodes"] if e["has_file"]))
        seasons = sorted({e["season"] for e in res["episodes"]})
        firsts = [min(e["air"] for e in res["episodes"] if e["season"] == s) for s in seasons]
        self.assertTrue(all(int(b[:4]) - int(a[:4]) <= 1 for a, b in zip(firsts, firsts[1:])))


class LegacyImportTag(unittest.TestCase):
    """8.3: Optimizearr's own labels carry the legacy import tag wherever a file's group is shown"""

    def test_legacy_files_earn_their_own_format_and_score(self):
        import json as _json
        with open(os.path.join(os.path.dirname(HERE), "data", "tiers.json")) as fh:
            d = _json.load(fh)
        for g, sc in M.LEGACY_SCORE.items():
            key = g.lower()
            self.assertEqual(sc, d["scores"][key], g)
            self.assertEqual(M.TIER_OF[g], d["legacy_labels"][key][0], g)
        legacy = [r for r in M.ALL_FILES if r["path"][:-4].rsplit("-", 1)[-1] in M.LEGACY_SCORE]
        self.assertTrue(legacy)
        for r in legacy:
            # the label's own score, plus what arrtool's other formats add to that file (x264 kept, size bands)
            self.assertGreaterEqual(r["score"], M.LEGACY_SCORE[r["path"][:-4].rsplit("-", 1)[-1]], r["path"])
            self.assertEqual(r["score"], M.demo_score(r["lib"], os.path.basename(r["path"]), r["size"], None),
                             r["path"])
        r = next(r for r in legacy if r["lib"] == "radarr" and r["path"].endswith("-LEGACY265.mkv"))
        f = M.title_info("radarr", r["item"])["files"][0]
        self.assertEqual(f["formats"][0], "Legacy import x265")
        t = text(get(APPLIED.port, f"/title?lib=radarr&id={r['item']}")[1])
        self.assertIn("Legacy import x265", t)
        self.assertIn("LEGACY265 legacy import", t)

    def test_mismatches_page_tags_the_re_encode_suspects(self):
        mm = _rd("mismatches.json")["instances"]["radarr"]
        self.assertEqual([x["group"] for x in mm["reencode"]], ["LEGACY264", "LEGACY264"])
        files = {(r["lib"], r["item"]): r for r in M.ALL_FILES}
        for x in mm["reencode"]:                                 # HEVC on disk under a name that says x264
            f = files[("radarr", x["item"])]
            self.assertEqual((f["codec"], os.path.basename(f["path"])), ("x265", x["name"]))
        page = get(APPLIED.port, "/mismatches")[1]
        sec = page[page.index("re-encode suspects</b>"):]
        sec = sec[:sec.index("</table>")]
        self.assertEqual(sec.count("href='/help#legacy-import'"), 2)
        self.assertIn("LEGACY264 legacy import", text(sec))

    def test_mis_scored_row_with_a_legacy_group_is_tagged(self):
        """the Mis-scored files group column renders through group_html (the audit itself never lists one of
        these labels: arrtool counts only groups with an x265 rank)"""
        mm = {"at": M.at(), "instances": {"radarr": {"app": "radarr", "counts": {"no_tier_match": 1}, "rows": [
            {"cause": "no_tier_match", "title": "A Title", "season": None, "item": 1, "group": "LEGACY265",
             "tier": "x265 SEV", "name": "A.Title.2001.1080p.BluRay.x265-LEGACY265", "x264_formats": [], "score": 0,
             "monitored": True}], "reencode": [], "remux": []}}}
        def cmds(*a):
            return []
        page = S.render_mismatches(mm, cmds, q={"open": "radarr"})
        self.assertIn("LEGACY265 <a class='pill p-mut lgtag' href='/help#legacy-import'", page)
        self.assertNotIn("LEGACY265 <a", S.render_mismatches(
            dict(mm, instances={"radarr": dict(mm["instances"]["radarr"], rows=[
                dict(mm["instances"]["radarr"]["rows"][0], group="NotLegacy")])}), cmds, q={"open": "radarr"}))

    def test_review_card_carries_the_tag(self):
        items = APPLIED.svc.fix_items()
        rows = S.fix_review_rows(items, "import")
        i = next(k for k, r in enumerate(rows) if r.get("legacy"))
        page = get(APPLIED.port, f"/fix/review?area=import&i={i}")[1]
        self.assertIn("href='/help#legacy-import'", page)
        j = next(k for k, r in enumerate(rows) if not r.get("legacy"))
        self.assertNotIn("legacy-import", get(APPLIED.port, f"/fix/review?area=import&i={j}")[1])

    def test_tag_wording_fits_every_label(self):
        tag = S.legacy_tag()
        self.assertIn("in place of a release group", tag)
        self.assertNotIn("because it had no release group", tag)     # wrong for LEGACY264HQ / LEGACY264LO


def collections_counter(it):
    import collections
    return collections.Counter(it)


class HeadlineNumbersAgree(unittest.TestCase):
    """1.0.4 final consistency pass (package P31): a headline number on one page is the number on the page it links to"""

    def page(self, path):
        return get(APPLIED.port, path)[1]

    def test_status_problems_are_the_to_fix_problems(self):
        status, fix = self.page("/"), self.page("/fix")
        n = first_number(status, "{n} problems")             # 1.0.5: the badge says Status' split, "230 problems"
        self.assertTrue(n)
        self.assertIn(f"class=nsp title='{n} problems'", status)
        self.assertEqual(n, first_number(fix, "Problems {n}"))
        self.assertEqual(n, first_number(fix, "{n} problems need you"))
        self.assertEqual(first_number(status, "{n} problems"), n)

    def test_status_decide_count_is_the_to_fix_suggestions_and_storage(self):
        # 1.1.2 (decision 6): each list counts once; To fix's Suggestions tab says the same number
        status, sug = self.page("/"), self.page("/fix?tab=suggestions")
        self.assertEqual(first_number(status, "{n} lists to decide"), first_number(sug, "{n} lists to decide"))
        self.assertIsNotNone(first_number(status, "{n} lists to decide"))

    def test_status_mis_scored_files_are_the_mismatches_page(self):
        # 1.1.2 (decision 6): Status no longer lists the areas; To fix's Mis-scored section says the files
        status, mis = self.page("/fix?area=misscored"), self.page("/mismatches")
        self.assertEqual(first_number(status, "{n} files in"), first_number(mis, "{n} files in"))
        self.assertEqual(first_number(status, "files in {n} groups"), first_number(mis, "files in {n} groups"))

    def test_status_apps_are_the_apps_page(self):
        status, apps = self.page("/"), self.page("/apps")
        self.assertEqual(first_number(status, "{n} things to look at on Apps"), first_number(apps, "{n} things to look at"))

    def test_status_space_saved_is_the_upgrades_page(self):
        status, up = self.page("/"), self.page("/upgrades")
        m = re.search(r"Space saved (\S+ \S+) in the last 30 days", text(status))
        self.assertTrue(m)
        self.assertIn(f"Replacements saved {m.group(1)}", text(up))

    def test_upgrades_headline_is_its_section(self):
        up = self.page("/upgrades")
        # R2-E (S07-03): the headline counts To fix's to-do rows, as the section's first number does
        self.assertEqual(first_number(up, "{n} titles to look at"),
                         first_number(up, "{n} to do"))

    def test_status_tasks_are_the_tasks_page(self):
        status, tasks = self.page("/"), self.page("/system/tasks")
        self.assertEqual(first_number(status, "{n} reports on"), first_number(tasks, "{n} jobs on"))


if __name__ == "__main__":
    unittest.main()
