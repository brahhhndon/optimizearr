"""Round 26, Batch G: the Library pages (Wanted, Storage, Mis-scored files, a title, Upgrades, Trends, Upgrade search).

G1/G6/G12-G14 are in test_ux104_p07.py (Mis-scored files), G5/G11 in test_ux104_p17.py, G8 in test_library_pages.py;
this file holds the rest: Storage's count line and copies, the title page's calm rows, Stop skipping and No file on
disk, Trends' one audit age, Wanted's calendar and freshness, and Upgrade search's safety line and time left."""
import datetime, os, re, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "radarr-b": {"app": "radarr", "mode": "tiered"}}


def text(h):
    import html as _h
    return " ".join(_h.unescape(re.sub(r"<[^>]+>", "", str(h))).replace("\xa0", " ").split())


def f(lib, i, size, app="radarr", title=None, path=None, season=None, tmdb=None):
    return {"lib": lib, "app": app, "item": i, "file": 1000 + i, "title": title or f"Film {i}", "year": 2020,
            "size": size, "hours": 2.0, "codec": "x265", "quality": "Bluray-1080p", "season": season,
            "tmdb": tmdb, "path": path or f"/media/{lib}/Film {i}.mkv"}


class StorageCounts(unittest.TestCase):
    """G2: one sentence, one unit"""

    def test_hidden_rows_say_showing_n_of_total(self):
        rows, files = [f("radarr", 1, 961e9)], [f("radarr", 1, 961e9), f("radarr-ro", 2, 409e9)]
        self.assertEqual(text(S.storage_count_words(rows, files, "file", "1 file")),
                         "Showing 1 of 2 files (961 GB of 1.37 TB)")
        self.assertEqual(text(S.storage_count_words(files, files, "file", "2 files")), "2 files, 1.37 TB")
        self.assertEqual(text(S.storage_count_words(rows, files, "season", "1 movie")), "1 movie, 961 GB")

    def test_page_line(self):
        libs = dict(LIBS, **{"radarr-ro": {"app": "radarr", "mode": "protect"}})
        files = [f("radarr", 1, 961e9), f("radarr-ro", 2, 409e9)]
        h = S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": files}, "libs": libs, "ov": {}}, {})
        t = text(h)
        self.assertIn("Showing 1 of 2 files (961 GB of 1.37 TB). 1 file in Read only libraries hidden: show them. "
                      "From the storage report,", t)


class HogEpisodes(unittest.TestCase):
    """G17: an episode file's row names its episode; the phone card's labels share one column"""

    def test_episode_in_the_title(self):
        r = f("sonarr", 7, 6e9, app="sonarr", title="The Last of Us", season=2,
              path="/tv/The Last of Us/Season 2/The.Last.of.Us.S02E05.2160p.WEB.x265-GRP.mkv")
        self.assertEqual(S._row_title(r, True), "The Last of Us · S02E05")
        self.assertEqual(S._row_title(r), "The Last of Us S02")                 # each season: the season
        self.assertEqual(S._row_title(dict(r, path="/tv/x/episode.mkv"), True), "The Last of Us S02")
        self.assertEqual(S._row_title(f("radarr", 1, 1e9), True), "Film 1 (2020)")
        h = S._storage_hogs({"files": {"at": "x", "files": [r]}, "libs": LIBS, "ov": {}}, {})
        self.assertIn(">The Last of Us · S02E05</a>", h)

    def test_phone_card_labels(self):
        self.assertIn("table.hogs.cards td.sc{display:grid;width:auto!important;grid-template-columns:34% 1fr;",
                      S.CSS)


class Copies(unittest.TestCase):
    """G7: the suggested copy is marked and only its button is red; no pair listed twice"""

    def page(self, q=None):
        files = [f("radarr", 1, 12.8e9, title="Wild Frontier", tmdb=5),
                 f("radarr-b", 2, 9.4e9, title="Wild Frontier", tmdb=5)]
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            return S._storage_copies({"files": {"files": files, "at": "x"}, "libs": LIBS, "arrs": {}},
                                     q or {"open": "cp-radarr-5"})

    def test_suggested_copy(self):
        h = self.page()
        self.assertIn("<span class='pill p-note'>smaller: 9.4\xa0GB back</span>", h)
        self.assertEqual(h.count("<span class='pill p-note'>smaller:"), 1)
        btns = re.findall(r"<button class='([^']*)'[^>]*>Delete this copy…</button>", h)
        self.assertEqual(sorted(btns), ["small del", "small del"])            # H2: every delete is red; the pill marks the suggestion
        self.assertIn("The radarr-b copy: 9.4\xa0GB back", h)
        self.assertNotIn("Delete the radarr-b copy", h)                      # a fact, not a button's words

    def test_one_list_per_width(self):
        self.assertIn("@media (max-width:760px)", S.CSS)
        self.assertIn("table.cpsum{display:none}", S.CSS)
        self.assertIn("section.fold.copies:not(:has(>details[open])){display:none}", S.CSS)


class TitlePage(unittest.TestCase):
    def movie(self, **kw):
        r = {"instance": "radarr", "id": 31, "app": "radarr", "title": "Heat", "year": 1995, "files": [],
             "files_total": 0, "size": 0, "cutoff": "Bluray-1080p", "cutoff_score": 5600, "monitored": True,
             "history": [{"event": "downloadFolderImported", "date": datetime.datetime.now().isoformat(),
                          "release": ""}]}
        r.update(kw)
        return r

    def test_no_file_on_disk_leads(self):
        h = S.render_title(self.movie(), {}, libs=LIBS)
        t = text(h)
        # G9 (round 26 check): with an import logged, the lead says both in one sentence
        self.assertIn("but no file is on disk", t)
        self.assertNotIn("Imported a new copy", t)
        self.assertNotIn("0 GB on disk", t)
        self.assertNotIn("0 files", t)
        self.assertNotIn("the answer at the top of the page", t)

    def test_an_import_with_no_file_says_both_and_the_next_step(self):
        # G9 (round 26 check): never "Imported a new copy 3 h ago. Nothing to do." beside Missing
        h = S.render_title(self.movie(), {}, libs=LIBS)
        lead = text(re.search(r"<p class='pans tverdict'>.*?</p>", h).group(0))
        self.assertRegex(lead, r"^Radarr logged an import .+, but no file is on disk: Rescan files reads the "
                               r"folder again\.$")
        self.assertNotIn("Nothing to do", lead)
        self.assertIn(">Rescan files<", h)
        # no import lately: the plain missing sentence, still never "Nothing to do."
        lead = text(re.search(r"<p class='pans tverdict'>.*?</p>", S.render_title(self.movie(history=[]), {},
                                                                                     libs=LIBS)).group(0))
        self.assertEqual(lead, "No file on disk: Radarr and the upgrade search look for it.")

    def test_history_dash_for_empty_cells(self):
        row = S.title_history_row({"event": "grabbed", "date": "2026-12-01T00:00:00"}, "radarr")
        self.assertEqual(row.count("<span class=mut>-</span>"), 3)

    def test_queue_explain_is_a_word(self):
        h = S.queue_explain_words({"release": "Arrival.2016.1080p.x265-SEV", "instance": "radarr"})
        self.assertIn("<a class=xpl ", h)                                # M20: a plain link, not a button
        self.assertIn(">Explain</a>", h)
        self.assertNotIn("class=ib", h)
        self.assertEqual(S.queue_explain_words({}), "")

    def test_stop_skipping_beside_its_pill(self):
        ctx = {"search": [{"list": "snoozed", "key": "sonarr:9:1", "next": 1893456000}]}
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            h = S.title_skip_pill(ctx, "sonarr", 9, LIBS, "sonarr", "Dark", "/title?lib=sonarr&id=9")
        self.assertIn("Season 1: skipped in upgrade search", h)
        self.assertIn("name='do' value='unsnooze'", h)
        self.assertIn(">Stop skipping</button>", h)
        self.assertNotIn("in its Skip in upgrade search menu", h)
        self.assertNotIn("<button", S.title_skip_pill(ctx, "sonarr", 9))        # no libs: the pill alone

    def test_calm_rows_where_the_upgrade_search_works(self):
        eps = [{"id": 100 + n, "season": 1, "episode": n, "title": f"E{n}", "air": "2020-01-01", "monitored": True,
                "has_file": True, "cutoff_unmet": True} for n in (1, 2)]
        res = {"instance": "sonarr", "id": 9, "app": "sonarr", "title": "Dark", "episodes": eps, "upgrades": True,
               "monitored": True, "seasons": [{"season": 1, "monitored": True, "episodes": 2, "files": 2}]}
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", LIBS)
        self.assertNotIn("eps-cut", h)
        self.assertIn("<span class=mut title='The upgrade search works on these by itself'>2 not at target yet</span>",
                      h)
        # the season is skipped: only a press moves it on, so amber
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", LIBS, {"sonarr:9:1"})
        self.assertEqual(h.count("class=eps-cut"), 2)
        self.assertIn("<b class=warn>2 not at target yet</b>", h)
        # a read-only library: the upgrade search doesn't search it
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", {"sonarr": {"app": "sonarr", "mode": "protect"}})
        self.assertEqual(h.count("class=eps-cut"), 2)


class Trends(unittest.TestCase):
    """G2 tile, G3 one audit age"""

    def lib(self):
        now = datetime.datetime.now().isoformat()
        return {"files": 30, "x265_now": 60, "misscored_now": 1, "cutoff_now": 7, "misscored": [1, 1],
                "cutoff_unmet": [1, 1], "free_now": None, "free": [], "days_left": None, "codec": {}, "at": now,
                "first": now}

    def test_tiles_and_one_age(self):
        h = S.render_trends({"radarr": self.lib(), "sonarr": self.lib()}, [], read_only=["radarr-4k"])
        self.assertIn("<b>2</b><small>scored · 1 Read only</small>", h)
        # live review (library-8): each headline count says its source and age, so "as of" is beside the Files and
        # Below your quality tiles and in the source note too; still one age, the same everywhere on the page
        self.assertEqual(len(set(re.findall(r"as of ([^)<]+)", h))), 1)
        self.assertRegex(h, r"<span>Files</span><b>60</b><small>[^<]*as of ")
        self.assertRegex(h, r"<span>Below your quality</span><b>14</b><small>[^<]*as of ")
        self.assertRegex(h, r"<h2>Per library <span class=mut>\([^)]*as of [^)]*\)</span></h2>")

    def test_audit_age_from_the_mis_scored_report(self):
        a = {"file": "audit-20261201-010000.md", "libraries": {"radarr": {"misscored": 1, "protected": False}}}
        at = (datetime.datetime.now() - datetime.timedelta(hours=10)).isoformat(timespec="seconds")
        self.assertIn("10 h ago", text(S.render_status_audit(a, at=at)))
        self.assertNotIn("10 h ago", text(S.render_status_audit(a)))

    def test_a_library_not_in_the_mismatch_report_is_not_called_clean(self):
        # trends-audit-contradiction (round 26 check): the same words as Mis-scored files, left out of the count
        a = {"file": "audit-20261201-010000.md", "libraries": {
            "radarr": {"misscored": 2, "protected": False}, "sonarr": {"misscored": 1, "protected": False},
            "radarr-b": {"misscored": 0, "protected": False}, "sonarr-4k": {"misscored": 0, "protected": False}}}
        t = text(S.render_status_audit(a, unchecked={"sonarr-4k": "not_audited"}))
        self.assertIn("sonarr-4k (not in the last audit)", t)
        self.assertNotIn("sonarr-4k: none mis-scored", t)
        self.assertIn("3 mis-scored files in 2 libraries", t)
        # code review 2 (10): the libraries read with none, and the one not read, are said apart (was "of the 3
        # libraries it read")
        self.assertIn("2 more libraries: radarr-b with none mis-scored, sonarr-4k not checked", t)


class Wanted(unittest.TestCase):
    """G18"""

    def test_calendar_all_future(self):
        tomorrow = (datetime.date.today() + datetime.timedelta(days=2)).isoformat()
        r = {"title": "Slow Horses", "item": 1, "date": tomorrow + "T01:48:00Z", "air": tomorrow + "T01:48:00Z"}
        with mock.patch.object(S, "zone_name", lambda: "EST"), mock.patch.object(S, "zone_is_utc", lambda: False):
            cal = S._calendar_html([("sonarr", "sonarr", r)], "/wanted", LIBS)
        self.assertIn("<p class=mut>Times in EST, 24-hour clock. None of these is out yet, so they have no Search buttons.</p>", cal)
        self.assertNotIn("not out yet", cal)
        self.assertIn("<th>release</th>", cal)
        # G18-regression (round 26 check): no empty actions column, so the rows run as wide as the day bands
        self.assertNotIn("<th class=act>", cal)
        self.assertNotIn("class='act fx'", cal)
        self.assertIn("<td colspan=2>", cal)
        self.assertNotIn("colspan=3", cal)

    def test_one_freshness_sentence(self):
        at = (datetime.datetime.now() - datetime.timedelta(minutes=4)).isoformat(timespec="seconds")
        h = S.wanted_fresh_html(at, "/wanted?lib=radarr&fresh=1")
        self.assertIn("Checked ", text(h))
        self.assertIn("(Check again).", text(h))
        self.assertNotIn("Nothing here changes anything", h)
        self.assertNotIn("reused for", text(h))


class Search(unittest.TestCase):
    """G19"""

    def test_need_unraid_is_gray(self):
        guards = [{"guard": "queue", "state": "ok", "detail": "9 downloads (limit 25)"}] + [
            {"guard": g, "state": "n/a", "detail": "static connection: can't run here"} for g in ("cache", "mover",
                                                                                                  "parity")]
        h = S.render_safety(guards, {})
        self.assertIn("<span class=mut>· 3 not running (cache, mover, parity): a static connection can't run them</span>", h)   # review 6 (F1-15)
        self.assertNotIn("not running", h.split("<span class=ok>")[1].split("</span>")[0] + "</span>")

    def test_time_left_once(self):
        sw = {"targets": 147, "done": 101, "remaining": 46}
        self.assertIn("left at this pace", S.sweep_progress_html(sw, {"searches": 24}))
        self.assertNotIn("left at this pace", S.sweep_progress_html(sw, {"searches": 24}, eta=False))


class CheckLibrary(unittest.TestCase):
    """Round 26 check (library): the items a check of new screenshots found still open"""

    @staticmethod
    def row(cause, title, item, group="SEV", name=None, season=None):
        return {"cause": cause, "title": title, "item": item, "group": group, "tier": "x265 SEV", "season": season,
                "name": name or f"{title.replace(' ', '.')}.1080p.BluRay.x265-{group}", "x264_formats": [],
                "score": 0, "monitored": True}

    def mm(self):
        son = [self.row("name_lacks_group", "Dark", 107, name="Dark.S01.1080p.x265", season=1),
               self.row("name_lacks_group", "Mindhunter", 109, name="Mindhunter.S02.1080p.x265", season=2),
               self.row("no_release_name", "Fargo", 108, season=2)]   # M19: two tickable rows, so the bulk bar shows
        rad = [self.row("no_tier_match", "Heat", 31)]
        return {"at": "2026-12-01T00:00:00+00:00", "instances": {
            "sonarr": {"app": "sonarr", "counts": {"name_lacks_group": 2, "no_release_name": 1}, "rows": son},
            "radarr": {"app": "radarr", "counts": {"no_tier_match": 1}, "rows": rad}}}

    def page(self, **kw):
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: "password"):
            return S.render_mismatches(self.mm(), lambda n, c, r: [], None, "", {}, LIBS, full=self.mm(), **kw)

    def card(self, h, lib):
        i = h.index(f"<h2>{lib} ")
        return h[i:h.index("</section>", i)]

    def test_g1_no_rank_rows_have_explain_and_a_next_step(self):
        h = self.page()
        rad = self.card(h, "radarr")
        self.assertIn("href='/explain?from=mismatches&amp;title=Heat.1080p.BluRay.x265-SEV&amp;instance=radarr'", rad)
        self.assertIn(">Explain</a>", rad)
        self.assertIn("ranked only for another source or resolution matches no rank here: Explain on the row shows "
                      "which.", text(rad))

    def test_g13_every_table_in_a_card_has_the_pick_column(self):
        son = self.card(self.page(), "sonarr")
        self.assertEqual(son.count("<table"), 2)
        self.assertEqual(son.count(S.MM_COLS), 2)
        self.assertNotIn(S.MM_COLS_NOSEL, son)
        self.assertEqual(son.count("<th class=sel>"), 2)

    def test_bulk_bar_follows_the_ticked_rows(self):
        son = self.card(self.page(), "sonarr")
        bar = son.index("<form id=")
        self.assertLess(son.index("Dark"), bar)
        self.assertLess(bar, son.index("No stored release name"))     # before the fold without tick boxes
        self.assertRegex(son, r"<span class=nw><button[^>]*>Rename selected…</button>.*?<span class=mut><a [^>]*>"
                              r"Select all \(2\)</a></span></span></form>")

    def test_sonarr_next_step_matches_the_bullet(self):
        t = text(self.card(self.page(), "sonarr"))
        self.assertIn("open the title and use Replace file… in the season's files list (or Search season)", t)
        self.assertNotIn("search its season for a new copy", t)

    def test_rename_confirm_names_the_library_in_what_happens(self):
        f = {"do": "rename", "instance": "radarr", "item": "17", "title": "Drive"}
        files = [{"file": 1, "old": "Drive.2011.1080p.BluRay.x265-Prof.mkv",
                  "new": "Drive (2011) [Bluray-1080p][x265]-Prof.mkv"}]
        t = S.act_confirm_text(f, {"files": files}, naming_todo=True)
        self.assertNotIn("In <b>radarr</b>.", t)
        self.assertIn("<p class=rnote>", t)
        self.assertEqual(t.slots["does"], "<b>radarr</b> renames these files on disk to its naming format.")
        self.assertNotIn("naming format doesn't carry", t)               # the After name has both
        self.assertIn(".dlg-b p.rnote{max-width:none}", S.CSS)
        t = S.act_confirm_text(f, {"files": [dict(files[0], new="Drive (2011) [Bluray-1080p].mkv")]},
                               naming_todo=True)
        self.assertIn("naming format doesn't carry", t)
        self.assertTrue(S.rename_name_complete("Drive (2011) [Bluray-1080p][x265]-Prof.mkv"))
        self.assertFalse(S.rename_name_complete("Drive (2011) [x265]-1080p.mkv"))

    def test_delete_confirm_keeps_the_quality_whole(self):
        with mock.patch.object(S, "COPIES_KEPT_FN", lambda *a: {"keeps": [("radarr-classics", "Bluray-1080p", 9.4e9)]}):
            h = S.copies_kept_html({"instance": "radarr", "item": 1, "file": 2})
        self.assertIn("<span class=nw>Bluray-1080p</span>", h)

    def test_copies_smaller_pill_is_blue_and_sizes_stay_whole(self):
        files = [f("radarr", 1, 12.8e9, tmdb=5), f("radarr-b", 2, 9.4e9, tmdb=5)]
        h = S._storage_copies({"files": {"at": "x", "files": files}, "libs": LIBS, "arrs": {}}, {})
        self.assertIn("<span class='pill p-note'>smaller:", h)
        self.assertNotIn("p-warn'>smaller", h)
        self.assertIn("<span class=nw>radarr 12.8", h)

    def test_phone_css(self):
        css = S.CSS
        for rule in ("div.qf.sub[aria-label='Wanted lists']:has(>a:nth-child(4)){display:grid;",
                     "form.filters.hogf{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))",
                     "div.strip.ustats>:last-child:nth-child(odd){grid-column:1/-1}",
                     "section.hero.hasg>:not(.pst):not(.gauge){grid-column:1/-1}",
                     "div.pline.offbtn>span.mut{display:block;max-width:100%}",
                     "form.filters[action='/mismatches']>select[name=kind]{flex:1 1 100%"):
            self.assertIn(rule, css)
        h = S._storage_hogs({"files": {"at": "x", "files": [f("radarr", 1, 9e9)]}, "libs": LIBS, "ov": {}}, {})
        self.assertIn("class='filters hogf'", h)
        self.assertNotIn("num m-hide", h)                       # Hours and GB/h show in the phone cards too


if __name__ == "__main__":
    unittest.main()
