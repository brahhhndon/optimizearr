"""1.0.8 package E3: sorting, filtering and the list pages. To fix's Sort pill (A2), Storage ideas biggest saving first
with the quarantine-off note once (A6), Suggestions' summary and open sections by size and decision (A9), TRaSH rows
naming the rank with their page first (A13), Queue's Blocklist folded and said once (A15, A16), Wanted's series kept
together and empty libraries quieted (A18, A19), one "Showing N of M" wording (A20), Upgrades' key first, Skip under
More and the per-library figures (A21, A23, A25), Seerr approval rows (A29), the To fix toolbar order (A30), Changes'
changed libraries first (B17), Trends' free space and mis-scored once (B12, B29), Profiles folded (B13), Ranks ties
(B20), Media's no-op run and section list (B23), Status' recent upgrades (B27) and Mis-scored files' empty state (B28).
Offline; made-up titles. Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}


def it(area, ident, what, detail="", fix="Do the thing.", lib="radarr", **kw):
    d = {"id": f"{area}:{lib or '-'}:{ident}", "area": area, "library": lib, "what": what, "detail": detail,
         "fix": fix, "cmd": None, "link": None, "overlay": None, "ignored": False}
    d.update(kw)
    return d


def order(html, *names):
    return [html.index(n) for n in names]


class FixSort(unittest.TestCase):
    STORE = [it("storage", "a", "Alpha Folder", "1 file, 0.1 GB · not in any app"),
             it("storage", "b", "Bravo Folder", "3 files, 10.9 GB · not in any app"),
             it("storage", "c", "Charlie Folder", "2 files, 4.0 GB · not in any app")]

    def test_storage_ideas_start_at_the_biggest_saving_with_the_bands_kept(self):
        h = S.render_fix(self.STORE, tab="storage", libs=LIBS)
        a, b, c = order(h, "Bravo Folder", "Charlie Folder", "Alpha Folder")
        self.assertLess(a, b)
        self.assertLess(b, c)
        # the shared advice is said once (a band), not on every row
        self.assertEqual(h.count("Do the thing."), 1)
        self.assertIn("aria-current=page>Biggest saving</a>", h)

    def test_the_sort_pill_is_plain_links_from_a_fixed_list(self):
        h = S.render_fix(self.STORE, tab="storage", libs=LIBS)
        bar = re.search(r"<div class='qf sub fxsort'.*?</div>", h).group(0)
        self.assertIn("href='/fix?tab=storage&amp;sort=suggested'", bar)
        self.assertIn("href='/fix?tab=storage&amp;sort=what'", bar)
        self.assertIn("href='/fix?tab=storage'", bar)            # the default is left out of its URL
        self.assertNotIn("sort=library", bar)                    # one library: no Library order
        self.assertNotIn("<form", bar)
        # an unknown sort is the tab's default, never an error
        self.assertIn("aria-current=page>Biggest saving</a>",
                      S.render_fix(self.STORE, tab="storage", libs=LIBS, sort="x;drop"))

    def test_title_order_and_suggested_order(self):
        h = S.render_fix(self.STORE, tab="storage", libs=LIBS, sort="what")
        self.assertLess(*order(h, "Alpha Folder", "Bravo Folder"))
        self.assertIn("aria-current=page>Title A–Z</a>", h)
        h2 = S.render_fix(self.STORE, tab="storage", libs=LIBS, sort="suggested")
        self.assertLess(*order(h2, "Alpha Folder", "Bravo Folder"))

    def test_problems_tab_has_no_size_order_without_sizes(self):
        rows = [it("queue", "1", "One Download"), it("queue", "2", "Two Download", lib="sonarr")]
        h = S.render_fix(rows, tab="problems", libs=LIBS)
        bar = re.search(r"<div class='qf sub fxsort'.*?</div>", h).group(0)
        self.assertNotIn("Biggest saving", bar)
        self.assertIn("sort=library", bar)                       # two libraries: Library is offered
        self.assertIn("aria-current=page>Suggested order</a>", bar)

    def test_row_gb_counts_a_duplicates_smaller_copy(self):
        self.assertEqual(S.fix_row_gb({"id": "storage:r:dup:x", "detail": "two copies, 8.0 GB and 2.5 GB"}), 2.5)
        self.assertIsNone(S.fix_row_gb({"id": "x", "detail": "no size here"}))

    def test_quarantine_off_said_once_at_the_top(self):
        rows = [it("storage", k, f"Folder {k}", f"1 file, {n} GB · not in any app{S.STORAGE_QOFF}")
                for k, n in (("a", 1), ("b", 2), ("c", 3))]
        h = S.render_fix(rows, tab="storage", libs=LIBS)
        self.assertNotIn("No Quarantine… button", h)
        self.assertEqual(h.count("Quarantine is off, so files not in any app"), 1)

    def test_summary_comes_before_review_and_check_all_on_every_tab(self):
        rows = [it("storage", str(k), f"Folder {k}", f"1 file, {k} GB") for k in range(1, 8)]
        h = S.render_fix(rows, tab="storage", libs=LIBS)
        self.assertLess(h.index("class=pans"), h.index("Review all 7 one by one"))

    def test_show_all_link_says_how_many_are_shown(self):
        rows = [it("queue", str(k), f"Download {k}") for k in range(S.FIX_PREVIEW + 4)]
        h = S.render_fix(rows, tab="problems", libs=LIBS)
        # 1.1.2 (R04-8): in the heading's own unit (to do)
        self.assertIn(f"Showing {S.FIX_PREVIEW} of {S.FIX_PREVIEW + 4} to do · <a href='/fix?area=queue'>All "
                      f"{S.FIX_PREVIEW + 4} →</a>", h)


class SuggestionsOrder(unittest.TestCase):
    def test_summary_names_the_biggest_and_decisions_open_first(self):
        rows = ([it("hdr", str(k), f"HDR title {k}") for k in range(9)]
                + [it("size", str(k), f"Small encode {k}") for k in range(30)]
                + [it("newgroups", "g1", "NEWGRP"), it("trash", "t1", "TGRP"), it("tags", "x", "unused tag"),
                   it("search", "s", "Searched title"), it("plex", "p", "Plex row")])
        lead = S.fix_tab_lead("suggestions", {"hdr": 9, "size": 30, "newgroups": 1, "trash": 1, "tags": 1,
                                              "search": 1, "plex": 1}, S.FIX_TABS["suggestions"][1])
        # review 6 (F1-10): the lists waiting on a decision first, as the chips and sections are (live review
        # core-7: the lead says the count only, the chips name the lists)
        self.assertIn("44 suggestions", lead)
        h = S.render_fix(rows, tab="suggestions", libs=LIBS)
        self.assertLess(h.index("at=newgroups#newgroups"), h.index("at=size#size"))
        # the decisions first, and open; the bulk information lists folded
        self.assertLess(h.index("id='newgroups'"), h.index("id='size'"))
        self.assertRegex(h, r"id='newgroups'><details open>")
        self.assertRegex(h, r"id='size'><details>")
        self.assertRegex(h, r"id='hdr'><details>")

    def test_rank_named_in_a_trash_note(self):
        r = {"note": "TRaSH lists it as LQ; your tiers rank it", "ours": ["x264 list t2"]}
        self.assertTrue(S.rank_named_note(r).startswith("TRaSH lists it as LQ; your tiers rank it "))
        self.assertNotEqual(S.rank_named_note(r), r["note"])
        self.assertEqual(S.rank_named_note({"note": "in no list of yours", "ours": []}), "in no list of yours")

    def test_a_link_first_row_has_its_page_as_the_first_button(self):
        row = it("trash", "conflict:g", "GRP", "TRaSH lists it as LQ", link="/trash?open=t-conflict#t-conflict",
                 go="Open on the TRaSH page", link_first=True,
                 stage={"action": S.TRASH_ACK_POST, "fields": {"key": "conflict:grp", "on": "1"},
                        "label": "I disagree on purpose"})
        acts = S.fix_actions(row, back="/fix?area=trash")
        self.assertLess(acts.index("Open on the TRaSH page"), acts.index("I disagree on purpose"))


class NoteRows(unittest.TestCase):
    def test_a_note_row_has_no_tick_box(self):
        rows = [it("requests", "unreleased", "3 requests aren't released yet", info=True),
                it("requests", "9", "Made Up Film (2026)", "waiting for approval in Seerr",
                   fix=S.REQUEST_APPROVAL_FIX, ext=[("Open in Seerr", "http://seerr.local/requests")])]
        h = S.render_fix(rows, area="requests", libs=LIBS)
        note_row = re.search(r"<tr id='[^']*unreleased[^']*'.*?</tr>", h, re.S).group(0)
        self.assertEqual(note_row.count("type=checkbox"), 1)        # only its More menu's, no tick box
        self.assertIn("Open in Seerr ↗", h)
        self.assertIn("Approve it or decline it in Seerr", h)


class QueueBlocklist(unittest.TestCase):
    REP = {"at": "2026-12-10T03:00:00", "instances": {
        "radarr": {"count": 40, "by_reason": [["Manually marked as failed", 30], ["queue-clean: stalled", 10]],
                   "indexer_gone": {"Gone Indexer": 12, "Old Indexer": 3}, "by_indexer": [["Live Indexer", 25]]},
        "sonarr": {"count": 5, "by_reason": [["Manually marked as failed", 5]],
                   "indexer_gone": {"Gone Indexer": 2}}}}

    def test_one_table_and_the_removed_indexer_sentence_once(self):
        h = S.render_blocklist_report(self.REP)
        self.assertEqual(h.count("still block those releases"), 1)
        self.assertIn("17 entries came from indexers you removed", h)
        self.assertEqual(h.count("<table"), 1)
        self.assertIn("<span class=ln>Gone Indexer 12</span><span class=ln>Old Indexer 3</span>", h)  # a line each
        self.assertIn("<details><summary>", h)                  # folded: information only
        self.assertNotIn("<details open>", h)
        self.assertIn("(45 blocked · 17 from indexers you removed)", h)


class Wanted(unittest.TestCase):
    def ep(self, item, title, season, ep, date):
        return ("sonarr", "sonarr", {"item": item, "title": title, "season": season, "episode": ep, "ep_id": 1000 + ep,
                                     "date": date})

    def test_a_series_stays_one_group_under_newest_first(self):
        items = [self.ep(1, "Show One", 4, 8, "2026-12-10"), self.ep(2, "Show Two", 1, 2, "2026-12-09"),
                 self.ep(1, "Show One", 4, 7, "2026-12-08"), self.ep(2, "Show Two", 1, 1, "2026-12-07"),
                 ("radarr", "radarr", {"item": 9, "title": "A Film", "date": "2026-12-06"})]
        out = S.wanted_series_together(items)
        self.assertEqual([x[2]["title"] for x in out], ["Show One", "Show One", "Show Two", "Show Two", "A Film"])
        h = S._wanted_rows_html(items, "/wanted?lib=sonarr", {"sonarr": {"app": "sonarr"}})
        self.assertEqual(h.count(">Show One<"), 1)                 # one heading row for the series (a tick names it too)
        self.assertEqual(h.count("Search season 4"), 1)


class Upgrades(unittest.TestCase):
    def test_key_before_the_rows(self):
        rep = {"at": "2026-12-15T03:00:00", "days": 30, "instances": {"radarr": {
            "app": "radarr", "imports": 3, "counts": {"down": 1, "up": 2},
            "flagged": [{"title": "Made Up Film", "item": 5, "flags": ["replaced with a lower-scoring copy"],
                         "chain": [{"date": "2026-12-01", "score": 100, "tier": "x264 Tier 1"},
                                   {"date": "2026-12-02", "score": 50, "old_score": 100, "change": "down",
                                    "tier": "x264 Tier 2"}]}],
            "rows": []}}}
        h = S.render_upgrades(rep, libs={"radarr": {"app": "radarr"}}, skipped=set())
        sec = h[h.index("id=needs"):]
        # 1.1.2 (F4-01): one compact row a title, its one button; Skip, Keep and Hide are To fix's (one link away)
        self.assertIn("Made Up Film", sec)
        acts = re.search(r"<div class='acts uacts'>(.*?)</td>", sec, re.S).group(1)
        self.assertNotIn("Skip in upgrade search", acts)
        self.assertIn("/fix?area=loops", sec)

    def test_summary_table_puts_downgrades_first_and_quiets_empty_libraries(self):
        insts = {"aaa": {"imports": 0, "counts": {}}, "bbb": {"imports": 5, "counts": {"up": 4, "down": 1}},
                 "ccc": {"imports": 9, "counts": {"up": 9}}}
        h = S.upgrades_summary_html({"days": 30, "at": "2026-12-15T03:00:00"}, insts, 0)
        self.assertLess(*order(h, ">bbb<", ">ccc<"))
        self.assertLess(*order(h, ">ccc<", ">aaa<"))
        self.assertIn("<tr class=mut><td><a href='/upgrades?lib=aaa", h)

    def test_list_that_stops_short_says_showing(self):
        self.assertIn("Showing 5 of 21", S.fix_more_line(5, 21, "/fix?area=queue", "on its own page"))


class ChangesTrendsProfilesRanks(unittest.TestCase):
    def test_plan_lib_changes(self):
        self.assertTrue(S.plan_lib_changes({"changes": 2}))
        self.assertFalse(S.plan_lib_changes({"changes": 0, "summary": {}}))
        self.assertTrue(S.plan_lib_changes({"summary": {"profiles": 1}}))

    def lib(self, free, mis=0):
        return {"x265": [50], "misscored": [mis], "codec": {}, "burn": None, "cutoff_unmet": [3], "free": [free],
                "files": 10, "x265_now": 50, "misscored_now": mis, "cutoff_now": 3, "missing_now": 0,
                "free_now": free, "at": "2026-12-15T03:00:00", "first": "2026-12-01T03:00:00", "days_left": None,
                "bytes": 1}

    def test_trends_same_free_space_once_and_no_misscored_column_when_none(self):
        h = S.render_trends({"a": self.lib(9e12), "b": self.lib(9e12)}, [])
        self.assertIn("the same for every library", h)
        self.assertNotIn("<th>free space</th>", h)
        self.assertNotIn("<th>mis-scored</th>", h)
        self.assertIn("No mis-scored files</span> in any library checked", h)
        h2 = S.render_trends({"a": self.lib(9e12, 2), "b": self.lib(5e12)}, [])
        self.assertIn("<th>mis-scored</th>", h2)
        self.assertIn("<th>free space</th>", h2)

    def test_status_audit_one_line_when_nothing_is_misscored(self):
        a = {"file": "audit.json", "libraries": {"a": {"protected": False, "misscored": 0},
                                                 "b": {"protected": False, "misscored": 0},
                                                 "c": {"protected": True, "misscored": None}}}
        h = S.render_status_audit(a)
        self.assertIn("0 mis-scored</span> in all 2 libraries it checked; 1 not checked", h)
        self.assertNotIn("none mis-scored</span></li><li>", h.split("<details")[0])

    def test_media_section_map_lists_unlinked_once(self):
        h = S.media_section_map_html([{"title": "Films", "instances": ["radarr"]}, {"title": "Odd", "instances": []},
                                      {"title": "Odder", "instances": []}])
        self.assertIn("<li>Films ← radarr</li>", h)
        self.assertIn("Not linked to a library: Odd, Odder.", h)
        self.assertNotIn("← none", h)


class RecentUpgradesAndMismatches(unittest.TestCase):
    def test_recent_upgrades_shows_five_and_explains_the_bar(self):
        rows = [{"title": f"T{k}", "instance": "radarr", "date": "2026-12-15T01:00:00", "size_gb": 2.0,
                 "size_delta_gb": -1.0, "codec": "x264", "old_codec": "x265", "score": 10, "score_delta": 5}
                for k in range(8)]
        h = S.render_recent_upgrades(rows, limit=S.RECENT_UPGRADES_SHOWN)
        self.assertEqual(S.RECENT_UPGRADES_SHOWN, 5)
        self.assertIn("3 more ·", h)
        self.assertIn("The bar beside a size", h)
        self.assertIn("class=warn title='an x265 file replaced by an x264 one", h)


if __name__ == "__main__":
    unittest.main()
