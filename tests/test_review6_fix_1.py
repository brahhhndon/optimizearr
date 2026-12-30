"""1.1.0 screenshot review, round 6 (review6-fix-1: F1, numbers and states, of the combined list): one page must not
contradict another. The score thresholds Apply sets (Organize's "after Apply" cutoff) on Profiles too; the sidebar's
upgrade search held, not error; the phone's To fix count; every Broken now row on To fix; the Tasks and Schedule job
counts; and the rest of F1. Checked on the demo (docs/screenshots/make.py, served in this process: tests/_bigdemo.py)
and on the functions behind it."""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402
from _csscheck import sentence  # noqa: E402

DEMO = BROKEN = None
PAGES = {}


def setUpModule():
    global DEMO, BROKEN
    DEMO = big_demo(state=None, unraid=False, big=False)
    BROKEN = big_demo(state=None, unraid=False, big=False, broken=True)


def tearDownModule():
    for d in (DEMO, BROKEN):
        if d:
            d.close()


def page(path, broken=False):
    key = (path, broken)
    if key not in PAGES:
        st, h = get((BROKEN if broken else DEMO).port, path)
        assert st == 200, (path, st)
        PAGES[key] = h
    return PAGES[key]


class Thresholds(unittest.TestCase):
    """1: Organize said the next Apply sets radarr's 1080p · Efficient cutoff 4,800 → 2,200 (true: arrtool's
    profile_target sets the Efficient copy's own cutoff); Profiles showed 4,800 and didn't count it"""

    def test_one_function_for_both_pages(self):
        variants = {"Efficient": {"thresholds": {"cutoffFormatScore": 2200}}, "Keep": None}
        th = {"minFormatScore": -1000, "cutoffFormatScore": 5600, "minUpgradeFormatScore": 100}
        self.assertEqual(S.profile_apply_thresholds(th, variants, "1080p · Efficient")["cutoffFormatScore"], 2200)
        self.assertEqual(S.profile_apply_thresholds(th, variants, "1080p")["cutoffFormatScore"], 5600)
        self.assertEqual(S.profile_apply_thresholds(th, variants, "1080p · Keep"), th)
        self.assertEqual(S.profile_apply_thresholds(None, None, "x"), {})

    def test_threshold_changes_only_in_a_scored_profile(self):
        lb = {"mode": "tiered", "score_profiles": ["1080p"], "thresholds": {"cutoffFormatScore": 5600,
                                                                          "minFormatScore": -1000},
              "variants": {"Efficient": {"thresholds": {"cutoffFormatScore": 2200}}}}
        eff = {"name": "1080p · Efficient", "until_score": 4800, "min_score": -1000}
        self.assertEqual(S.profile_threshold_changes(lb, eff), [(2200, "until_score", "Upgrade until score")])
        self.assertEqual(S.profile_threshold_changes(lb, {"name": "1080p", "until_score": 5600, "min_score": 0}),
                         [(-1000, "min_score", "Min score")])
        self.assertEqual(S.profile_threshold_changes(dict(lb, mode="protect"), eff), [])
        self.assertEqual(S.profile_threshold_changes({k: v for k, v in lb.items() if k != "thresholds"}, eff), [])
        lb["live"] = {"quality": [eff]}
        self.assertIn(("1080p · Efficient", "Upgrade until score", "4,800", "2,200"), S.profile_tool_changes(lb))

    def test_profiles_says_what_organize_says(self):
        org, prof = page("/ladder?lib=radarr"), page("/profiles")      # 1.1.2: Organize is the Ladder
        self.assertIn("4,800 today → 2,200 after Apply", text(org))       # ranks-3: the Ladder's profile table
        self.assertIn("radarr 1080p · Efficient: upgrade until score 4,800 → 2,200", text(prof))
        self.assertIn("data-label='Upgrade until score' class=num data-count-after='2200'><div class=v>4,800"
                      "<div class=mut>→ 2,200 on Apply</div>", prof)
        # 1.1.1: upgrades stop at QxR, so the demo's 1080p, Keep and Lossless (5,600) move to 4,100 too (1.2.10; 3,700 before)
        self.assertIn("radarr 1080p: upgrade until score 5,600 → 4,100", text(prof))
        self.assertIn("<section id='lib-radarr' class=fold data-count-settings='7' data-count-entries='5'>", prof)
        self.assertIn("radarr Radarr · Managed · 7 settings change on the next Apply", text(prof))


class UpgradeSearchHeld(unittest.TestCase):
    """2: a failed config check holds the upgrade search: the sidebar says held (amber), as Tasks does"""

    def test_foot_row(self):
        self.assertEqual(S.nav_foot_rows({"sweep": "held"})[0], {"h": "/search#sweep", "d": "warn",
                                                                 "t": "Upgrade search: held"})
        self.assertEqual(S.nav_foot_rows({"sweep": "error"})[0]["d"], "bad")

    def test_broken_demo(self):
        h = page("/", True)
        self.assertIn("<i class='dot warn' aria-hidden=true></i>Upgrade search: held</a>", h)
        self.assertNotIn("Upgrade search: error", h)
        # live review (f34072ec): the held search's reason is a row of its own under the state row
        t = text(page("/system/tasks", True))
        self.assertRegex(t, r"Upgrade search state .{0,80}\bheld today\b")
        self.assertIn("Upgrade search · log Held: the config check failed, so the upgrade search waits until it "
                      "passes.", t)


class PhoneFixCount(unittest.TestCase):
    """3: the phone's To fix count is the red broken-now count, never broken + more added up (22)"""

    def test_spec(self):
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": (11, 11)}),
                         {"n": 11, "c": "bad", "w": "11 broken now, 11 more problems"})
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": (0, 5)})["n"], 5)
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": (0, 0)}), None)

    def test_broken_demo(self):
        h = page("/", True)
        # owner, 2026-12-19: the demo's amber Broken now row counts with the more problems, never in the red count
        self.assertIn("<a class='mfix bad' href='/fix' title='7 broken now, 14 more problems'><span aria-hidden=true>"
                      "7</span>", h)


class BrokenNowWhole(unittest.TestCase):
    """4: To fix lists every Broken now row, as Status does (the cut one held the upgrade search)"""

    def test_broken_demo(self):
        t = text(page("/fix", True))
        # 13: Plex's key failure is one row now (its check leads, Leaving Soon's sync under it). 1.1.2 (R04-1):
        # Status' own list, 7 red rows (1.3.0: the three apps that can't be read are one), all shown; the amber
        # one (stopped itself) in its own section below
        self.assertIn("Broken now (7)", t)
        self.assertIn("Stopped itself, nothing removed (1)", t)
        self.assertIn("Config check failed", t)
        self.assertNotIn("Showing 7 of", t)
        # more than FIX_PREVIEW rows are never cut: Broken now is Status' whole list
        with open(os.path.join(ROOT, "service_parts", "06_status_fix.py"), encoding="utf-8") as fh:
            self.assertIn('cap = max(1, len(rows)) if a == "problem" else fix_page_size(a) if area else FIX_PREVIEW', fh.read())


class JobCounts(unittest.TestCase):
    """5: Tasks' Writers chip counts the jobs its Writers headings list; the upgrade search, a writer with its own
    card, is named where Tasks counts the writers; Status, Tasks and Schedule say one number of jobs on"""

    def test_tasks(self):
        t = text(page("/system/tasks?show=all"))          # 1.1.2 (F1-08): every job (no show= is Needs a look)
        # 1.3.0 (U2-6): without Unraid the mover's job isn't listed until it is on, has run or is set up
        self.assertIn("Writers: they change things 9 Off", t)
        self.assertIn("Writers: they change things · 4 jobs on · 5 more off below · the upgrade search has its own card above", t)
        self.assertIn("Writers: they change things · 5 jobs", t)
        self.assertIn("The upgrade search isn't counted in these: it has its own card. Settings → Schedule lists it "
                      "with the writers.", t)

    def test_writers_filter_counts_by_heading(self):
        x = (0, 0, "mover-pause", {}, "ok", "")
        self.assertTrue(S.tasks_filter_ok("writers", x, False))
        self.assertFalse(S.tasks_filter_ok("writers", x, False, set()))   # waits for its app: Needs an app first

    def test_jobs_on_agree(self):
        on = re.search(r"<p class=mut data-count-on='(\d+)'>(\d+) jobs on</p>", sentence(page("/system/tasks")))
        self.assertEqual(on.group(1), on.group(2))
        self.assertIn(f"data-count-on='{on.group(1)}'><span>Tasks</span>", page("/"))
        sched = page("/settings?tab=schedule")
        self.assertIn("<span class='mut scnt' data-count-on='5' data-count-jobs='11'>5 of 11 on", sched)     # early-fakes in, the mover's job out

    def test_the_movers_job_is_counted_once_it_is_on(self):
        # never fewer writers on the page than are on: turned on, the hidden job is back in the lists and the counts
        svc = DEMO.svc
        self.assertNotIn("job-mover-pause", page("/system/tasks?show=all"))
        # both copies of the setting a save writes: the running jobs' (Tasks) and the config's (Schedule)
        saved = svc.cfg.setdefault("service", {}).setdefault("jobs", {})
        with mock.patch.dict(svc.svc["jobs"]["mover-pause"], enabled=True), \
                mock.patch.dict(saved, {"mover-pause": {"enabled": True}}):
            tasks, sched = (get(DEMO.port, p)[1] for p in ("/system/tasks?show=all", "/settings?tab=schedule"))
        self.assertIn("id='job-mover-pause'", tasks)
        self.assertIn("Writers: they change things 10 ", text(tasks))
        self.assertNotIn("id='job-mover-pause' hidden", sched)
        self.assertRegex(sched, r"data-count-on='\d+' data-count-jobs='12'>")


class QueueCounts(unittest.TestCase):
    """6: a grab loop is a title, not a download: its chip says so, and the demo's queue check counts Queue's 14"""

    def test_queue(self):
        h = page("/queue")
        self.assertIn("Titles in a grab loop <b>1</b>", h)          # review 7 (16)
        self.assertIn("Titles grabbed 3 or more times in the last 7 days without an import. These are not downloads "
                      "in the queue now, so the count at the top leaves them out.", text(h))
        self.assertIn("14 downloads:", text(h))
        self.assertIn("Queue OK (14 of 25)", text(page("/search")))


class AppsToLookAt(unittest.TestCase):
    """7: Status' Apps tile counts what its line lists (an app's thing and a flagged indexer), as the side menu's
    Apps and Indexers badges and Apps' summary do"""

    def test_status_tile(self):
        h = page("/")
        # 1.1.2 (R04-10): the apps' own number on both (the flagged indexer is said on the tile's line)
        self.assertIn("data-count-look='1'><span>Apps</span><b>1 to look at</b>", h)
        self.assertIn("<p data-count-look='1'>", page("/apps"))


class PlacedGroups(unittest.TestCase):
    """8: a group an Apply placed after the new-groups check ran is filed as placed, never "to do" again"""

    def test_applied_demo(self):
        with big_demo(state="applied", unraid=False, big=False) as d:
            st, h = get(d.port, "/fix?tab=suggestions")
            t = text(h)
            self.assertIn("New release groups to place (1)", t)
            self.assertIn("PixelForge Placed in x264 Tier 2 by an Apply after this check ran. The next check leaves "
                          "it out.", t)
            self.assertEqual(d.svc.placed_groups().get("pixelforge"), "x264 Tier 2")
            st, h = get(d.port, "/")
            # 1.1.1: the demo's monitor review adds 6 Suggestions rows, its held-by-guards rows 4 more, the config
            # review 9 more
            # 1.1.2 (decision 6): each list counts once
            self.assertIn(S.decide_words(S.decide_count(d.svc.fix_counts())), text(h))


class ProfilesAgree(unittest.TestCase):
    """9: the demo's libraries have the copies their config asks for, so the Ladder's score table, Profiles and the plan's
    profiles agree; two profiles are both"""

    def test_both(self):
        self.assertEqual(S.wiz_map_scores([["a", 1, 1], ["b", 1, 1]]), ["1 in both profiles"])
        self.assertEqual(S.wiz_map_scores([["a", 1, 1], ["b", 1, 1], ["c", 1, 1]]), ["1 in all 3 profiles"])

    def test_demo(self):
        prof = text(page("/profiles"))
        for p in ("1080p · Keep", "1080p · Lossless", "1080p · Efficient"):
            self.assertIn(p, prof)
        cols = re.findall(r"<th[^>]*>(Standard|Efficient|Lossless|Keep)</th>", page("/ladder?scores=1"))
        self.assertEqual(cols, ["Standard", "Efficient", "Lossless", "Keep"])
        self.assertNotIn("in all 2 profiles", text(page("/wizard?map=1")))


class OneRowPerCause(unittest.TestCase):
    """13: one Plex key failure is one row on Status and on To fix, with its check's retry"""

    def test_status(self):
        t = text(page("/", True))
        self.assertIn("Plex check failed since 8 h ago : Plex refused its key.", t)
        self.assertIn("Failed because of it too: Leaving Soon sync It runs again at its next time once this is fixed. "
                      "Check Plex again", t)
        self.assertNotIn("Leaving Soon sync failed since", t)

    def test_fix(self):
        t = text(page("/fix", True))
        # 1.1.2 (R04-1): Broken now is Status' own row, its words and its "Failed because of it too" line
        self.assertRegex(t, r"Plex refused its key ?\. Or a proxy in front of it wants its own login\.")
        self.assertIn("The exact error: Plex could not be read", t)
        self.assertIn("Failed because of it too: Leaving Soon sync", t)
        self.assertNotIn("Leaving Soon sync failed Plex refused", t)

    def test_unit(self):
        probs = [{"key": "job failed: leaving-soon", "msg": "leaving-soon exited with code 1: LEAVING SOON: stopped, "
                  "nothing changed: GET /library/sections: HTTP 401 Unauthorized"},
                 {"key": "job failed: plex-check", "msg": "plex-check exited with code 2: STOP: Plex could not be "
                  "read: GET /library/sections: HTTP 401 Unauthorized"},
                 {"key": "job failed: scorecard", "msg": "scorecard exited with code 1: KeyError: 'indexerId'"}]
        self.assertEqual(S._same_app_fails(probs), [("job failed: plex-check", ["job failed: leaving-soon"])])
        self.assertEqual(S._same_app_fails(probs[:1] + probs[2:]), [])


class OrderAndWords(unittest.TestCase):
    """10, 11, 12, 14, 15, 16"""

    def test_problem_order(self):
        # 10: Status' problem tiles in To fix's order (1.1.2, decision 6: Status has none; their order is
        # status_lists' and To fix's)
        f0 = page("/fix")
        names = re.findall(r"at=([a-z-]+)#[a-z-]+'>[^<]*<b class=c>", f0)
        self.assertEqual(names, sorted(names, key=S.problem_rank))
        self.assertEqual(names, ["queue", "loops", "misscored", "import", "language", "effrefuse"])
        # and To fix's Problems chips and sections in that order too
        f = page("/fix")
        chips = re.findall(r"at=([a-z-]+)#[a-z-]+'>[^<]*<b class=c>", f)
        self.assertEqual(chips, names)
        self.assertEqual([a for a in re.findall(r"<section class=fold id='([a-z-]+)'>", f) if a in names], names)

    def test_suggestions_headline(self):
        lead = text(S.fix_tab_lead("suggestions", {"hdr": 5, "newgroups": 1, "search": 1, "lqcand": 1},
                                   S.FIX_TABS["suggestions"][1]))
        # live review core-7: the count only; the chips under it name the lists, in fix_area_rank's order
        self.assertIn("8 suggestions , none of them urgent.", lead)
        self.assertNotIn("4K HDR", lead)

    def test_organize_arrows(self):
        # 1.1.2: Organize is the Ladder; a staged score shows "now N" under it there (test_ladder_editor)
        self.assertEqual(get(DEMO.port, "/tiers/organize")[0], 303)

    def test_empty_fix_says_when(self):
        with big_demo(state=None, unraid=False, big=False, empty=True) as d:
            h = get(d.port, "/fix")[1]
        # R04-4: the oldest and the newest check, never the newest alone
        self.assertRegex(h, r"<b class=ach>No problems right now\.</b><p><span class=ln>(Last checked|The checks ran "
                            r"between <time title='[^']+'>[^<]+</time> and) <time title='[^']+'>[^<]+</time>\.</span>")

    def test_empty_fix_with_stale_checks(self):
        old = S.JOB_INFO_FN
        try:
            S.JOB_INFO_FN = lambda n: {"last": "2026-12-19T01:00:00", "ood": n == "import-check",
                                       "enabled": True}
            when_, stale = S.fix_checked_state()
        finally:
            S.JOB_INFO_FN = old
        # review 7 (10): the time is the other checks', said so
        self.assertTrue(when_.startswith("The other checks last ran "))
        self.assertEqual(stale, [S.job_label("import-check")[0]])

    def test_upgrade_counts_named(self):
        # 14: each count by what it counts
        self.assertIn("Upgrades stop at", text(page("/ladder")))
        self.assertNotIn("upgrade candidate", page("/ladder"))
        self.assertIn("Below your quality: files still below the quality cutoff (Cutoff unmet in Radarr and Sonarr). "
                      "The Ladder counts something else: files below their upgrade until score.", text(page("/trends")))
        self.assertIn("titles whose file is still below the quality cutoff the profile wants. Radarr/Sonarr keeps looking "
                      "for an upgrade to them. The Ladder counts something else: files below their upgrade until score.",
                      text(page("/help")))
        self.assertNotIn("quality (and score) the profile wants", page("/help"))

    def test_static_guards_not_running(self):
        # 15
        self.assertIn("Queue OK (14 of 25) · 3 not running (cache, mover, parity): a static connection can't run "
                      "them", text(page("/search")))

    def test_upgrades_column(self):
        # 16: the column counts imports that scored lower (Edge of Tomorrow's one), not titles
        h = page("/upgrades")
        self.assertIn("class=num>scored lower</th>", h)
        self.assertNotIn("class=num>replaced with worse</th>", h)

    def test_no_double_brackets(self):
        # the words fixer's pattern: no area name holds brackets, so "(2)" is a heading's only one
        self.assertEqual([n for n in S.FIX_AREAS.values() if "(" in n], [])
        self.assertIn("Files that look broken · import check (2)", text(page("/fix")))


if __name__ == "__main__":
    unittest.main()
