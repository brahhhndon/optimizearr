"""1.1.0 screenshot review, round 7 (review7-fix: items 1-17 of the combined list): words that say the same thing
the same way on every page, one problem order for Status and To fix, the counts a page sums, and a demo that tells
one story (each title the same file on every page). Checked on the demo (docs/screenshots/make.py, served in this
process: tests/_bigdemo.py) and on the functions behind it."""
import glob, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMOS = {}
PAGES = {}
KINDS = {"normal": {}, "broken": {"broken": True}, "empty": {"empty": True}}


def setUpModule():
    for k, kw in KINDS.items():
        DEMOS[k] = big_demo(state=None, unraid=False, big=False, **kw)


def tearDownModule():
    for d in DEMOS.values():
        d.close()


def page(path, kind="normal"):
    key = (path, kind)
    if key not in PAGES:
        st, h = get(DEMOS[kind].port, path)
        assert st == 200, (path, kind, st)
        PAGES[key] = h
    return PAGES[key]


def source(*globs):
    out = ""
    for g in globs:
        for f in sorted(glob.glob(os.path.join(ROOT, g))):
            with open(f, encoding="utf-8") as fh:
                out += fh.read()
    return out


class TasksHeading(unittest.TestCase):
    """1: Tasks' group heading counted the jobs on while the same group's off jobs sat below without a word"""

    def test_demo(self):
        h = page("/system/tasks?show=all")                 # 1.1.2 (F1-08): every job
        self.assertIn("jobs on · 5 more off below", h)


class OneProblemOrder(unittest.TestCase):
    """2: Status' To decide tiles and To fix's Suggestions sorted by count on one page and by rank on the other"""

    def test_rank_function(self):
        counts = {"misscored": 9, "queue": 1}
        self.assertEqual(S.fix_area_rank("storage", "queue", counts), S.fix_area_rank("storage", "queue", {}))
        # a count never moves a problem area: the same order with any counts
        a = sorted(counts, key=lambda x: S.fix_area_rank("problems", x, counts))
        self.assertEqual(a, sorted(counts, key=lambda x: S.fix_area_rank("problems", x, {"misscored": 1,
                                                                                         "queue": 99})))

    def test_status_uses_it(self):
        self.assertIn("fix_area_rank(t, x[0], dict(areas), old_dec)", source("service_parts/07_help_tasks.py"))
        self.assertNotIn("key=lambda x: -x[1]", source("service_parts/22_report_words.py"))


class LeadNames(unittest.TestCase):
    """7: To fix's headline listed "replaced with worse, or back and forth (1)", which read as two items"""

    def test_no_comma_inside_a_name(self):
        # 1.1.2 (F1-11): the Problems lead says the count only (the section index names the areas)
        self.assertNotIn("worse, or back and forth (", S.fix_tab_lead("problems", {"loops": 1}, S.FIX_TABS["problems"][1]))
        # live review core-7: the Suggestions lead says the count only too (the chips name the lists)
        lead = S.fix_tab_lead("suggestions", {"search": 2, "setup": 3}, S.FIX_TABS["suggestions"][1])
        self.assertIn("<b>5 suggestions</b>, none of them urgent.</span>", lead)
        self.assertNotIn("searched again", lead)
        for a, words in S.FIX_AREA_LEAD_WORDS.items():
            self.assertIn(",", S.FIX_AREAS[a])
            self.assertNotIn(",", words)
        self.assertEqual({a for a, v in S.FIX_AREAS.items() if "," in v}, set(S.FIX_AREA_LEAD_WORDS))


class StateNotWritable(unittest.TestCase):
    """3: "can't save its own state" pointed at Storage (the media disks); it is /config's disk: About says it"""

    def test_broken_status(self):
        h = page("/", "broken")
        i = h.find("save its own state")
        self.assertGreater(i, 0)
        part = h[i:i + 2500]
        self.assertIn("This is the disk your /config folder is on, not your media disk. Free some space on it (or "
                      "fix its permissions), then try again.", part)
        self.assertIn("href='/system/about'>About →</a>", part)
        self.assertNotIn("href='/storage'", part[:part.find("</li>")])


class OrganizeProfiles(unittest.TestCase):
    """4 and 9: a cutoff line named "1080p, 1080p · Lossless" (a name holds " · ") and said "Radarr/Sonarr has" in a
    library whose app the page knows"""

    def test_names_quoted(self):
        self.assertEqual(S._org_who({"profiles": ["HD"]}), "profile “HD”")
        self.assertEqual(S._org_who({"profiles": ["A", "B · Keep"]}), "profiles “A” and “B · Keep”")
        self.assertEqual(S._org_who({"profiles": ["A", "B", "C", "D", "E"]}),
                         "profiles “A”, “B”, “C”, “D” and 1 more")
        self.assertEqual(S._org_who({"profiles": []}), "every profile this library scores")

    def test_demo(self):
        # 1.1.2 (the owner's decision 1 of 2026-12-21): Organize is the Ladder, whose cutoff lines say the same
        h = page("/ladder?lib=radarr")
        # review 8 (4): the name's own " · " held to its words (no line break inside the quotes)
        self.assertIn(">profile “1080p&nbsp;·&nbsp;Efficient”", h)
        # ranks-3 (1.1.2): the profiles' table: the name in quotes, the copy in its own column
        self.assertIn("<tr><td>“1080p · Efficient”</td><td><span class='pill p-mut'>Efficient copy</span></td><td "
                      "class=num data-label='upgrades stop at'><b>4,800</b> today → <b>2,200</b> after Apply</td>", h)
        self.assertNotIn("Radarr/Sonarr has", h)
        # 1.1.2 (R02-8): the next step right in the staged box; 1.1.3 (B5): this demo's plan is done, so it is Apply's
        self.assertRegex(h, r"<a class='btn pri' href='/changes'>Review and Apply →</a> <span class=mut>\d+ changes in the apps<")
        self.assertIn("action='/changes/plan'><button class=pri>Run plan</button>", S.staged_run_plan_html())


class SameScoreWords(unittest.TestCase):
    """5: Changes said "+2,800 in all 3" and the formats map "600 → 800 in all 3" of a library with more profiles"""

    def test_words(self):
        self.assertEqual(S.same_score_words(800, 3), "800 in all 3 profiles")
        self.assertEqual(S.same_score_words(800, 2), "800 in both profiles")
        self.assertEqual(S.same_score_words(800, 2, 3), "800 in 2 of 3 profiles")
        self.assertEqual(S.fmt_scores_words([["HD", 2800], ["4K", 2800]], 3),
                         ("2,800 in 2 of 3 profiles", "HD: 2,800; 4K: 2,800"))
        self.assertEqual(S.fmt_scores_words([["HD", 2800], ["4K", -50]]), ("HD: 2,800; 4K: -50",) * 2)

    def test_demo(self):
        self.assertIn(">2,800 in all 3 profiles<", page("/changes"))
        self.assertNotIn("+2,800", page("/changes"))
        m = page("/wizard?map=1")
        self.assertIn("600 → 800 in all 3 profiles", m)
        self.assertIn("<b>Kept</b><br>The format is already the ladder&#x27;s. Only its score in the profiles changes.", m)


class ErrorTail(unittest.TestCase):
    """6: a named library's down row repeated its name ("sonarr-4k · sonarr-4k may want …")"""

    def test_broken_fix(self):
        # 1.1.2 (R04-1): To fix's Broken now is Status' own row: the name said once
        h = page("/fix", "broken")
        self.assertIn("<b><bdi class=libn>sonarr-4k</bdi> refused its key</b>. Or a proxy in front of it wants its own login.", h)
        self.assertNotIn("sonarr-4k · sonarr-4k", h)
        self.assertEqual(set(S.ERROR_TAIL_ALONE), {"key", "login"})


class TimedOut(unittest.TestCase):
    """11: a job stopped at its time limit said "see its log"; what to do is raise the limit"""

    def test_broken_fix(self):
        h = page("/fix", "broken")
        self.assertIn("TRaSH compare took longer than 30 minutes and was stopped. Its log shows how far it got.", h)
        # 1.1.2 (R04-1): Status' own row, the same advice
        self.assertIn("A large library may need a longer time limit: set it in the job&#x27;s Change fold on "
                      "Settings → Schedule.", h)


class Mismatches(unittest.TestCase):
    """8: Mis-scored's cause fold for season packs said the cause again in other words"""

    def test_demo(self):
        self.assertIn("<p class=mut>Typical of season-pack imports: it scores from the file name only.</p>",
                      page("/mismatches"))


class EfficientMissing(unittest.TestCase):
    """12: "Why sonarr-4k rows have no Stage: Efficient button: …" read like a heading and its answer"""

    def test_demo(self):
        h = page("/storage")
        self.assertIn("<b><bdi class=libn>sonarr-4k</bdi> rows have no Stage: Efficient button.</b> Nothing to stage here: "
                      "<bdi class=libn>sonarr-4k</bdi> is a 4K library", h)
        self.assertNotIn("Why sonarr-4k rows", h)


class HelpWords(unittest.TestCase):
    """13: Help said "Radarr/Sonarr" on two rows and "Radarr and Sonarr" on the others, for the same meaning"""

    def test_demo(self):
        h = page("/help")
        self.assertIn("<dd>Downloads Radarr and Sonarr are waiting on or stuck with", h)
        self.assertIn("<dd>Radarr and Sonarr&#x27;s missing and cutoff-unmet lists", h)
        dl = h[h.find("<dl"):h.find("</dl>")]
        self.assertNotIn("Radarr/Sonarr", dl)


class SizeSum(unittest.TestCase):
    """14: Changes headlined "about 135 GB" over rows of 28 and 106: the total sums what the rows show"""

    def test_rounding(self):
        self.assertEqual(S.size_shown(27.6), 28.0)
        self.assertEqual(S.size_shown(106.4), 106.0)
        self.assertEqual(S.size_shown(0.44), 0.4)
        self.assertEqual(S.size_shown(1234), 1200.0)

    def test_demo(self):
        h = page("/changes")
        rows = [float(x) for x in re.findall(r"data-label='Space'(?: data-stk)?><div class=v>about ([\d.]+) GB smaller(?:<| in all:)", h)]
        head = re.search(r"<div class=applystrip><p>[^<]*<b>about ([\d.]+) GB smaller(?:</b>| in all:)", h)
        self.assertEqual(len(rows), 2)                      # 1.2.10: radarr's own total has two parts (x264, better releases)
        self.assertTrue(head)
        self.assertEqual(float(head.group(1)), sum(rows))


class WordPairs(unittest.TestCase):
    """15: one name each for the same thing: "Latest imports", "jobs on", "Plan and apply", "staged changes" """

    def test_demo(self):
        st = page("/")
        self.assertIn("Latest imports", st)
        self.assertIn("22 jobs on: ", st)
        for p in ("/", "/upgrades", "/system/tasks"):
            self.assertNotIn("Recent downloads and upgrades", page(p))
            self.assertNotIn(" scheduled · with findings", page(p))
        self.assertIn("<p>You have 2 staged changes on <a href='/changes'>Changes</a>. Saving here is fine.</p>"
                      "<p>Your staged changes stay as they are. If a plan was made before, Apply asks you to plan "
                      "again.</p>", page("/settings?tab=general"))

    def test_source(self):
        src = source("service_parts/*.py")
        for gone in ("Recent downloads and upgrades", "Plan and Apply on Changes", "Grab loops: titles",
                     "Radarr/Sonarr backup check"):
            self.assertNotIn(gone, src)


class Nits(unittest.TestCase):
    """16: the smaller ones"""

    def test_no_colon_before_a_block(self):
        self.assertEqual(S._lead_sep("<span class=vhead>x"), " ")
        self.assertEqual(S._lead_sep("plain words"), ": ")
        self.assertNotRegex(page("/fix", "broken"), r": <span class=vhead>")

    def test_delay_profile_after_apply(self):
        self.assertIn("<div class=v>60 min<div class=mut>→ 120 min on Apply</div></div>", page("/profiles"))

    def test_profiles_heading_dot_kept_with_its_words(self):
        self.assertIn("Radarr · Managed <span class=lchg><span class=nw><span class=ldot>· </span>7 settings</span> "
                      "change on the next Apply</span>", page("/profiles"))

    def test_takeover_second_fact_on_its_own_line(self):
        # 1.1.10: only a format the config adopts is taken over, so the demo's plan has none: the plan's own row, made here
        h = S.own_replaced_html({"libraries": [{"instance": "radarr", "own": [
            {"name": "x265 Mine", "to": "x265 SEV", "how": "renamed", "same": "differs",
             "diff": ["only yours: release group ONE"]}]}]}, {})
        self.assertIn("<span class=fkrec>Recommended: Let the tool take it over, unless you changed yours on purpose."
                      "</span><span class='mut fkcond'>Keep mine separate keeps yours as it is and also adds the "
                      "tool&#x27;s own format beside it, so a release that matches both is scored twice.</span>", h)

    def test_grab_loop_chip(self):
        self.assertIn("Titles in a grab loop", page("/queue"))

    def test_css(self):
        css = source("ui/css/37-review7.css")
        self.assertIn("p.ok+section#broken", css)
        self.assertIn("li.tdl", css)
        self.assertIn("td.act>div.v{text-align:right}", css)


class DemoStory(unittest.TestCase):
    """17: the demo told two stories of one title, and counts its lists didn't hold"""

    def test_wanted_lists_every_missing_one(self):
        h = page("/wanted")
        self.assertIn("Missing, every library <span class=mut>(4 titles · 11 episodes and movies)</span>", h)
        self.assertNotIn("newest 2 of 11", text(h))
        self.assertNotIn("Spirited Away", h[h.find("id=missing"):h.find("</section>", h.find("id=missing"))])

    def test_files_agree_with_their_story(self):
        st = page("/storage")
        self.assertIn("Gladiator.2000.Extended.1080p.BluRay.10bit-TAoE.mkv", st)
        self.assertIn("Edge.of.Tomorrow.2014.1080p.BluRay.x264-CtrlHD.mkv", st)
        up = page("/upgrades")
        self.assertNotIn("Interstellar", up)            # its file is still the x264 CtrlHD one Storage lists
        self.assertNotIn("Edge of Tomorrow", page("/fix?tab=suggestions"))

    def test_quality_run_fits_the_library(self):
        a = text(page("/activity"))
        self.assertIn("12 changes in radarr", a)
        self.assertNotIn("96 changes", a)

    def test_apply_before_the_map(self):
        self.assertIn("A plan was applied before", text(page("/wizard?map=1")))
        self.assertIn("Apply: 125 changes in radarr, sonarr", text(page("/activity")))

    def test_empty_demo_tiles(self):
        t = text(page("/", "empty"))
        self.assertIn("Apps all healthy", t)
        self.assertIn("Tasks all OK", t)


if __name__ == "__main__":
    unittest.main()
