"""Review 5, section A: pages that disagree or mislead. Each test puts the two places side by side (the screenshot
demo, docs/screenshots/make.py, as shot: staged, not --big) and checks they say one thing.

- A1 Indexers: one recommended number per indexer. A health row whose indexer Set the suggested priorities… covers
  names that number and has no Set priority to 50 (lowest)… (neither gate's value changes; Apps keeps its button).
- A2 Tasks: a writer in report mode wears "Reports only for now", never "Only reads".
- A3 Downloads that need you: To fix says how its count splits into Queue's groups; a Needs you row leads with Open in
  Radarr ↗ as on Queue, its Remove… under More.
- A4 The same format change is "updated" on Changes and on the formats map.
- A5 Profiles says why Changes counts more profiles than it lists settings (format scores).
- A6 Trends: the fold names the libraries; the footnote names the column; the table's leave-outs are "Not in the
  table".
- A7 About runs no script on purpose (the support bundle form, the owner's decision 6): its search box keeps the
  plain words, and render_about says why."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402


def setUpModule():
    global DEMO, PAGES
    DEMO = big_demo(state="staged", big=False)
    PAGES = {}


def tearDownModule():
    DEMO.close()


def page(path):
    if path not in PAGES:
        st, h = get(DEMO.port, path)
        assert st == 200, (path, st)
        PAGES[path] = h
    return PAGES[path]


def row_of(h, rid):
    i = h.index(f"<tr id={rid}>") if f"<tr id={rid}>" in h else h.index(f"id='{rid}'")
    return h[i:h.index("</tr>", i)]


class A1IndexersOneNumber(unittest.TestCase):
    def test_demo_health_row_names_the_suggestion_not_50(self):
        h = page("/indexers")
        rep = DEMO.svc.report("scorecard")
        sug = S.scorecard_suggested_numbers(rep)
        self.assertIn("Orbit NZB", sug)                       # the demo's slow indexer, 20 → 30
        health = h[h.index("id=health>"):h.index("<section id=sync>")]
        # the scorecard's number and the health row's line are the same number
        self.assertIn(f"Suggested priority: {sug['Orbit NZB']}. <a href='#suggested'>", health)
        self.assertNotIn("Set priority to 50 (lowest)…", health)
        self.assertIn(f"<b class=sugp>→ {sug['Orbit NZB']}</b>", h)
        self.assertIn(f"Set the suggested priorities ({len(sug)})…", h)
        self.assertIn("id=suggested", h)
        # no button anywhere on the page sets Orbit NZB to 50
        self.assertNotRegex(h, r"<button[^>]*>Set priority to 50")

    def test_without_the_batch_the_row_keeps_its_button(self):
        r = {"id": 4, "name": "Orbit NZB", "enable": True, "flags": ["SLOW"], "priority": 20, "queries": 10}
        rep = {"prowlarr": {"indexer_health": {"days": 7, "rows": [r]}}}
        h = S.render_fleet_indexers(rep)
        self.assertIn("Set priority to 50 (lowest)…", h)
        self.assertNotIn("Suggested priority", h)
        h2 = S.render_fleet_indexers(rep, None, {"Orbit NZB": 30})
        self.assertNotIn("Set priority to 50 (lowest)…", h2)
        self.assertIn("Suggested priority: 30.", h2)
        self.assertIn("Disable…", h2)                          # the row's other buttons stay
        # an indexer the batch doesn't cover keeps its 50
        self.assertIn("Set priority to 50 (lowest)…", S.render_fleet_indexers(rep, None, {"Other": 10}))

    def test_the_gate_value_and_apps_are_unchanged(self):
        a = S.fleet_acts("prowlarr", "prowlarr", {"key": "indexer-slow", "ref": {"indexer": 4, "priority": 20}})
        self.assertIn({"do": "indexer-priority", "target": "4", "label": "Set priority to 50 (lowest)…"}, a)
        self.assertEqual(S.arrtool.INDEXER_LOW_PRIORITY, 50)

    def test_write_gates_says_the_presence_rule(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "write-gates.md"), encoding="utf-8") as fh:
            wg = " ".join(fh.read().split())
        self.assertIn("A row whose indexer **Set the suggested priorities…** also sets has no **Set priority to 50 "
                      "(lowest)…** there", wg)


class A2WritersNeverOnlyReads(unittest.TestCase):
    def test_badge(self):
        for why in ("its writing switch is off", "all changes are paused", "not set up yet"):
            b = S.job_badge_html("queue-clean", {"writes": False, "writes_off": why})
            self.assertNotIn("Only reads", b)
            self.assertIn(">Reports only for now</span>", b)
            self.assertIn("p-off jbadge", b)
            self.assertIn(f"title='Reports only for now: {why}.'", b)
        self.assertIn(">Only reads</span>", S.job_badge_html("audit", {}))

    def test_tasks_page_no_writer_wears_only_reads(self):
        h = page("/system/tasks")
        ids = re.findall(r"id='job-([a-z0-9-]+)'", h)
        writers = [n for n in ids if S.job_write_state(n, DEMO.svc.cfg)[0] is not None]
        self.assertIn("queue-clean", writers)
        self.assertIn("keep-fixed", writers)
        for n in writers:
            self.assertNotIn(">Only reads</span>", row_of(h, f"job-{n}"), n)
        off = [n for n in writers if S.job_write_state(n, DEMO.svc.cfg)[0] is False]
        self.assertTrue(off)
        for n in off:
            self.assertIn(">Reports only for now</span>", row_of(h, f"job-{n}"), n)


class A3DownloadsAgree(unittest.TestCase):
    def test_to_fix_count_splits_into_queues_groups(self):
        fx = page("/fix")
        head = re.search(r"id='queue'><details[^>]*><summary><h2>Downloads that need you <span class=mut>\((\d+)\)", fx)
        self.assertTrue(head)
        n = int(head.group(1))
        sec = fx[head.start():fx.index("</section>", head.start())]
        m = re.search(r"On <a href='/queue'>Queue</a> these are in (\d+) groups: (.*?)\.</p>", sec)
        self.assertTrue(m, sec[:600])
        parts = dict((g, int(k)) for k, g in re.findall(r"(\d+) under ([A-Z][a-z ]+?)(?:,|$)", m.group(2)))
        self.assertEqual(sum(parts.values()), n)
        # Queue's own lead says the same numbers for those groups
        q = text(page("/queue"))
        lead = re.search(r"\d+ downloads: (.*?)\.", q).group(1)
        self.assertIn(f"{parts['Needs you']} need you", lead)
        self.assertIn(f"{parts['Fake']} fake", lead)

    def test_prisoners_leads_with_the_same_button_on_both_pages(self):
        fx = page("/fix")
        i = fx.index(">Prisoners<")
        acts = fx[fx.index("class=acts>", i):]
        first = re.match(r"class=acts>(<a [^>]*>[^<]*</a>|<form.*?</form>)", acts).group(1)
        self.assertIn("Open in Radarr ↗", first)
        self.assertNotIn("Remove…", first)
        # Remove… is still there, under More
        more = acts[:acts.index("</td>")]
        self.assertIn("Remove…", more)
        self.assertLess(more.index("class=rmb"), more.index("Remove…"))
        q = page("/queue")
        j = q.index(">Prisoners<")
        qrow = q[j:q.index("</tr>", j)]
        self.assertLess(qrow.index("Open in Radarr ↗"), qrow.index("Remove…"))


class A4OneNameForTheChange(unittest.TestCase):
    def test_changes_and_the_map_say_updated(self):
        ch = text(page("/changes"))
        self.assertIn("1 updated", ch)
        mp = page("/wizard?map=1")
        self.assertIn("1 format: updated", text(mp))
        self.assertIn("Already the ladder's format. The plan changes it: the group PixelForge joins it", text(mp))
        self.assertNotIn("Replaced", text(mp))
        self.assertEqual(S.WIZ_MAP_FATES["replaced"][0], "Updated")
        self.assertIn("Updated", S.WIZ_MAP_ORDER)


class A5ProfilesAndChanges(unittest.TestCase):
    def changes_profiles(self):
        h = page("/changes")
        out = {}
        for lib, pr in re.findall(r"<div class=v><b>([^<]+)</b></div></td><td role=cell data-label='Formats'>"
                                  r"<div class=v>[^<]*</div></td><td role=cell data-label='Profiles'><div class=v>"
                                  r"(\d+) profiles?</div>", h):
            out[lib] = int(pr)
        return out

    def test_profiles_says_why_changes_counts_more(self):
        cp = self.changes_profiles()
        # review 6 (F1-9): sonarr's Keep and Efficient copies are in the demo too: 3 profiles scored
        self.assertEqual(cp.get("sonarr"), 3)
        pt = text(page("/profiles"))
        self.assertIn("On Changes, sonarr shows 3 profiles: that also counts profiles whose format scores change, "
                      "and scores are listed there, not here.", pt)
        # radarr's settings land in the same 2 profiles: no line for it
        self.assertNotIn("On Changes, radarr shows", pt)
        # every count the line gives is Changes' own
        found = re.findall(r"On Changes, (\S+) shows (\d+) profiles?:", pt)
        self.assertTrue(found)
        for lib, k in found:
            self.assertEqual(int(k), cp.get(lib), lib)

    def test_score_lines_rule(self):
        diffs = [("sonarr", ("Quality profile", "1080p", "Qualities", "a", "b")),
                 ("sonarr", ("Delay profile", "default", "Torrent delay", "120", "60"))]
        self.assertEqual(S.profiles_score_lines(diffs, {"sonarr": 1}), [])
        self.assertEqual(len(S.profiles_score_lines(diffs, {"sonarr": 2})), 1)
        self.assertEqual(S.profiles_score_lines(diffs, None), [])


class A6TrendsCounts(unittest.TestCase):
    def test_trends_names_its_libraries_and_column(self):
        h = page("/trends")
        t = text(h)
        self.assertIn("3 more libraries: sonarr-anime with none mis-scored, sonarr-4k and radarr-4k not checked", t)
        self.assertIn("The line under each Below your quality count compares today", t)
        self.assertNotIn("cutoff count", t)
        self.assertIn("Not in the table: radarr-4k (Read only).", t)
        # the tile's scored count is the table's rows
        tile = int(re.search(r"<span>Libraries</span><b>(\d+)</b>", h).group(1))
        tab = h[h.index("data-oa=trends"):]
        tab = tab[:tab.index("</table>")]
        self.assertEqual(len(re.findall(r"<tr[^>]* id='lib-", tab)), tile)

    def test_audit_names(self):
        self.assertEqual(S.audit_names(["a"], 1), "a")
        self.assertEqual(S.audit_names(["a", "b"], 2), "a and b")
        self.assertEqual(S.audit_names(["a", "b", "c"], 3), "a, b and c")
        self.assertEqual(S.audit_names(["a", "b", "c", "d"], 4), "4")


class A7AboutNoScript(unittest.TestCase):
    def test_about_runs_no_script_and_says_so(self):
        h = page("/system/about")
        self.assertNotIn("<script", h)
        self.assertIn("action='/settings/bundle'", h)          # why: the support bundle form (NO_SCRIPT_RX)
        self.assertIn("placeholder='Jump to a page or title'", h)
        self.assertIn("decision 6", S.render_about.__doc__)



class StorageFoldNoRowHere(unittest.TestCase):
    """review 5 (owner, 2026-12-18): when no row on the view has Stage: Efficient, the fold's title says so"""
    LIBS = {"radarr": {"mode": "tiered", "type": "movies"}, "sonarr-4k": {"mode": "tiered", "type": "series"}}

    def test_no_row_here(self):
        h = S.efficient_missing_html(["radarr", "sonarr-4k"], self.LIBS, {}, none_here=True)
        self.assertIn("<summary>Why no row here has a Stage: Efficient button</summary>", h)
        self.assertIn("<b>radarr</b>", h)                        # each library's reason and link stay
        one = S.efficient_missing_html(["radarr"], self.LIBS, {}, none_here=True)
        self.assertIn("<b>No row here has a Stage: Efficient button.</b>", one)

    def test_some_rows_have_it_keeps_the_names(self):
        h = S.efficient_missing_html(["radarr", "sonarr-4k"], self.LIBS, {})
        self.assertIn("Why rows in ", h)
        self.assertNotIn("no row here", h)

if __name__ == "__main__":
    unittest.main()
