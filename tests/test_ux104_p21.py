"""1.0.4 UX, package P21: the Storage pages.

- 1.15: the integrity view after a run that checked nothing says "Nothing checked yet" (no zeros, no config keys), and
  "Folders are set now: the next run will check" once they are.
- 1.F41: a season or title row with more than one codec shows "mixed", not "codec unknown".
- 1.F42: a series' Folder on Copies is the series folder, also for "{Series} Season N" folders.
- 1.F43: the Space hogs headline tells the x264 the upgrade search covers (Managed libraries) from the rest.
- 1.F44: the storage log and Copies count 4K copies by one rule (arrtool.storage_4k_pairs / storage_rows_uhd).
- 1.F71: "Each season" counts movies as movies, not seasons; a series row without a season number says so.
- 3.F4: Copies promises the Sonarr link only when a row has one; without a slug it links the library's address.
- 3.16 (+ext): a title in the Copies summary opens its fold (?open=…#cp-…).
- 7.F22: "Why some rows have no button" is a full sentence.
- 2.17: Disk space names the cache pool, says why libraries share a row and which have no reading, and its footer is
  the color thresholds.
- 2.F5: the libraries with no Stage: Efficient button are one muted line, their reasons folded.
- 3.2, 3.22, 5.10, 5.11: Storage → Quarantine says when quarantine is off, folds its help, shows the existing Move
  back… button beside each dated folder (the same form as To fix's), and says truthfully where Empty expired… is
  turned on; the confirms link Move back… and name no config key; the Settings card says what quarantine is, has a
  normal button and "Fill in Folders first"."""
import os
import re
import sys
import tempfile
import shutil
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "radarr-ro": {"app": "radarr", "mode": "protect"},
        "radarr-b": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"},
        "sonarr-b": {"app": "sonarr", "mode": "tiered"}}


def mv(i, lib="radarr", **kw):
    return dict({"lib": lib, "app": "radarr", "item": i, "title": f"Quiet Orchard {i}", "year": 2020, "size": 9e9,
                 "hours": 2.0, "codec": "x264", "quality": "Bluray-1080p", "path": f"/m/{lib}/Q{i}/q.mkv"}, **kw)


def ep(i, season, lib="sonarr", **kw):
    return dict({"lib": lib, "app": "sonarr", "item": 7, "title": "Lantern Bay", "year": 2014, "season": season,
                 "size": 2e9, "hours": 1.0, "codec": "x265", "quality": "WEBDL-1080p", "tvdb": 4242,
                 "path": f"/tv/{lib}/Lantern Bay (2014)/Lantern Bay Season {season}/e{i}.mkv"}, **kw)


# ---------------------------------------------------------------- 1.15 integrity
class Integrity(unittest.TestCase):
    REP = {"at": "2026-12-13T10:00:00", "ffprobe": True, "skipped": "no storage.path_map", "failures": []}

    def test_nothing_checked_yet_no_zeros_no_keys(self):
        h = S._storage_integrity({"integrity": self.REP, "folders_set": False}, {})
        w = words(h)
        self.assertIn("Nothing checked yet.", w)
        self.assertIn("didn't know where Radarr and Sonarr's folders are", S.html.unescape(w))
        self.assertIn("Settings → General", w)
        self.assertNotIn("0 fail", w)
        self.assertNotIn("0 files fail", w)
        for key in ("path_map", "integrity_scan.files_per_run", "files_per_run"):
            self.assertNotIn(key, h)                                   # not in the text, nor in a tooltip
        self.assertIn("class=warn", h)

    def test_unknown_skip_reason_shown_as_written(self):
        h = S._storage_integrity({"integrity": {"at": "x", "skipped": "some new reason"}}, {})
        self.assertIn("The last run did nothing: some new reason.", words(h))

    def test_folders_set_since(self):
        h = S._storage_integrity({"integrity": self.REP, "folders_set": True}, {})
        self.assertIn("Folders are set now: the next run will check.", words(h))
        self.assertNotIn("class=warn", h)

    def test_a_run_that_checked_keeps_its_numbers(self):
        rep = {"at": "x", "per_library": {"radarr": {"files": 10, "checked": 4}}, "failures": [], "left": 6}
        w = words(S._storage_integrity({"integrity": rep}, {}))
        self.assertNotIn("Nothing checked yet", w)
        self.assertIn("6 left for later runs", w)

    def test_big_demo(self):
        st, h = get(DEMO.port, "/storage?view=integrity")
        w = text(h)
        self.assertEqual(st, 200)
        self.assertIn("Nothing checked yet.", w)
        self.assertIn("Folders are set now: the next run will check.", w)
        self.assertNotIn("0 files fail", w)


# ---------------------------------------------------------------- 1.F41, 1.F71 Space hogs rows
class HogRows(unittest.TestCase):
    def test_mixed_codecs(self):
        files = [ep(1, 1), ep(2, 1, codec="x264"), ep(3, 2)]
        h = S._storage_hogs({"files": {"at": "x", "files": files}, "libs": LIBS, "ov": {}}, {"by": "season"})
        self.assertIn(">mixed</span>", h)
        self.assertNotIn("codec unknown", h)
        self.assertEqual(S.codec_pill(None), "<span class='pill p-mut'>codec unknown</span>")   # really unknown
        rows = S.storage_rollup([dict(r, size=r["size"], hours=1.0) for r in (ep(1, 1, codec=None),)], "season")
        self.assertIsNone(rows[0]["codec"])
        self.assertFalse(rows[0]["mixed"])

    def test_all_shows_500_rows_a_page_and_names_the_csv(self):
        """1.1.3 (C-02): "all" built every row in one page (44,000 files: 112 MB)"""
        d = {"files": {"at": "x", "files": [mv(i) for i in range(1, 1202)]}, "libs": LIBS, "ov": {}}
        for page, n in (("", 500), ("2", 500), ("3", 201)):
            h = S._storage_hogs(d, {"per": "all", "page": page})
            self.assertEqual(h.count("<tr") - 1, n, page)
            self.assertIn(f"Page {page or 1} of 3", h)
            self.assertIn("One page shows 500 rows at most, and the page numbers go through the rest. The CSV has every "
                          "row (1,201).", words(h))
            self.assertIn("per=all", h)
        h = S._storage_hogs(dict(d, files={"at": "x", "files": d["files"]["files"][:500]}), {"per": "all"})
        self.assertEqual(h.count("<tr") - 1, 500)
        self.assertNotIn("rows at most", h)

    def test_demo_has_a_mixed_row(self):
        st, h = get(DEMO.port, "/storage?by=title&ro=1&per=all")
        self.assertIn(">mixed</span>", h)

    def test_each_season_counts_movies_as_movies(self):
        files = [ep(1, 1), ep(2, 2), mv(1), mv(2), mv(3)]
        h = S._storage_hogs({"files": {"at": "x", "files": files}, "libs": LIBS, "ov": {}}, {"by": "season"})
        self.assertIn("2 seasons and 3 movies,", words(h))
        self.assertIn("Lantern Bay S01", h)
        h = S._storage_hogs({"files": {"at": "x", "files": [mv(1)]}, "libs": LIBS, "ov": {}}, {"by": "season"})
        self.assertIn("1 movie,", words(h))
        self.assertNotIn("season,", words(h))
        # a series row whose files have no season number says so
        h = S._storage_hogs({"files": {"at": "x", "files": [ep(1, None)]}, "libs": LIBS, "ov": {}}, {"by": "season"})
        self.assertIn("season not in the storage report", h)

    def test_big_demo_season_count(self):
        st, h = get(DEMO.port, "/storage?by=season&ro=1")
        self.assertRegex(text(h), r"[\d,]+ seasons and [\d,]+ movies,")


# ---------------------------------------------------------------- 1.F43 headline
class Headline(unittest.TestCase):
    def test_only_searched_x264_is_promised(self):
        files = [mv(1, size=10e9), mv(2, lib="radarr-ro", size=5e9), mv(3, codec="x265", size=1e9)]
        w = S.html.unescape(words(S.storage_hogs_summary(files, LIBS)))
        self.assertIn("15 GB of it is x264: 10 GB in libraries the upgrade search covers, and 5 GB in "
                      "libraries it doesn't search", w)
        w = words(S.storage_hogs_summary([mv(1)], LIBS))
        self.assertIn("of it is x264, in libraries the upgrade search covers", w)
        w = S.html.unescape(words(S.storage_hogs_summary([mv(2, lib="radarr-ro")], LIBS)))
        self.assertIn("in libraries the upgrade search doesn't search", w)
        self.assertNotIn("shrinks", w)
        self.assertNotIn("shrinks", words(S.storage_hogs_summary([mv(1)])))      # libraries unknown: no promise
        self.assertFalse(S.storage_search_covers({"a": {"mode": "addon"}}, "a"))

    def test_big_demo(self):
        st, h = get(DEMO.port, "/storage")
        self.assertRegex(S.html.unescape(text(h)), r"[\d.]+ [GT]B in libraries the upgrade search covers, and "
                                                   r"[\d.]+ [GT]B in libraries it doesn't search")


# ---------------------------------------------------------------- 7.F22, 2.F5 reasons
class NoButtonReasons(unittest.TestCase):
    def test_full_sentences(self):
        self.assertEqual(S.hog_why_words("Read only library"), ("is a Read only library", "are Read only"))
        self.assertEqual(S.hog_why_words("Efficient isn't turned on")[0], "doesn't have Efficient turned on")
        self.assertEqual(S.hog_why_words("4K library: no Keep or Efficient copy")[1],
                         "are 4K libraries: no Keep or Efficient copy")
        files = [mv(1, lib="radarr-ro")]
        h = S._storage_hogs({"files": {"at": "x", "files": files}, "libs": LIBS, "ov": {}}, {"ro": "1"})
        self.assertIn("Why some rows have no button: <b>radarr-ro</b> is a Read only library.", h)

    def test_big_demo_sentence(self):
        st, h = get(DEMO.port, "/storage?by=season&ro=1")
        self.assertIn("Why some rows have no button: 2 libraries are Read only", text(h))
        self.assertNotIn("libraries Read only library", text(h))

    def test_one_muted_line_for_several_libraries(self):
        files = [mv(1), mv(2, lib="radarr-b")]
        h = S._storage_hogs({"files": {"at": "x", "files": files}, "libs": LIBS, "ov": {}}, {})
        self.assertEqual(h.count("Stage: Efficient button<"), 1)
        # A4 (round 26 check): the same "read more" fold as About this list, above the Download line
        # review 5: no row on this view has the button, so the title says so; each library stays named inside
        self.assertIn("<details class='hfold effmiss'><summary>Why no row here has a Stage: Efficient button</summary>", h)
        self.assertIn("<li><b>radarr</b>: ", h)
        self.assertIn("<li><b>radarr-b</b>: ", h)
        self.assertLess(h.index("effmiss"), h.index("Download this list"))
        self.assertLess(h.index("About this list"), h.index("effmiss"))
        self.assertNotIn("<p class=warn><b>No Stage", h)
        self.assertIn("<a href='/settings?tab=libraries#lib-radarr-b'>Tick Efficient on Settings →</a>", h)

    def test_big_demo_one_line(self):
        st, h = get(DEMO.port, "/storage")
        self.assertEqual(h.count("Stage: Efficient button<"), 1)
        self.assertNotIn("<p class=warn><b>No Stage", h)


# ---------------------------------------------------------------- 1.F42, 3.F4, 3.16 Copies
class Copies(unittest.TestCase):
    def files(self, slug=True):
        out = []
        for lib in ("sonarr", "sonarr-b"):
            for i, s_ in enumerate((1, 2, 3)):
                r = ep(i, s_, lib=lib, path=f"/tv/{lib}/Lantern Bay (2014)/Lantern Bay Season {s_}/e{i}.mkv")
                if slug:
                    r["slug"] = "lantern-bay"
                out.append(r)
        return out

    def test_series_folder(self):
        # the shared season rule is unchanged (arrtool's twin must agree): "{Series} Season N" is Copies' own rule
        self.assertFalse(S._SEASON_DIR_RX.match("Lantern Bay Season 4"))
        self.assertTrue(S._SEASON_DIR_RX.match("Season 04"))
        self.assertFalse(S._SEASON_DIR_RX.match("Lantern Bay (2014)"))
        self.assertEqual(S.series_title_folder("/tv/Lantern Bay (2014)/Lantern Bay Season 4/e.mkv"),
                         "/tv/Lantern Bay (2014)")
        self.assertEqual(S.series_title_folder("/tv/Lantern Bay/Season 4/e.mkv"), "/tv/Lantern Bay")
        # a prefix that is not the parent's name is a title of its own
        self.assertEqual(S.series_title_folder("/tv/Open Season 2006/e.mkv"), "/tv/Open Season 2006")
        self.assertEqual(S.series_title_folder("/tv/Other/Lantern Bay Season 4/e.mkv"), "/tv/Other/Lantern Bay Season 4")
        # files under different folders: the folder most of them use, never a common parent
        rs = [{"path": "/tv/LB/odd/e1.mkv"}, {"path": "/tv/LB/other/e2.mkv"}, {"path": "/tv/LB/other/e3.mkv"}]
        self.assertEqual(S.series_folder(rs), "/tv/LB/other")
        rs = [{"path": "/mnt/a/tv/Show/Season 1/e1.mkv"}, {"path": "/mnt/b/tv/Show/Season 2/e2.mkv"}]
        self.assertEqual(S.series_folder(rs), "/mnt/a/tv/Show")

    def test_title_folder_still_agrees_with_arrtool(self):
        for p, want in (("/tv/Show/Show Season 5/x.mkv", "/tv/Show"),
                        ("/movies/Open Season 2006/f.mkv", "/movies/Open Season 2006"),
                        ("/movies/Open Season 2/f.mkv", "/movies/Open Season 2"),
                        ("/tv/Show/Season 5/x.mkv", "/tv/Show")):
            self.assertEqual(S.title_folder(p), want)
            self.assertEqual(T.title_folder(p), S.title_folder(p))

    def test_copies_folder_of_a_series_named_season_folders(self):
        h = S._storage_copies({"files": {"files": self.files(), "at": "x"}, "libs": LIBS, "arrs": {}}, {})
        self.assertIn("/<wbr>tv/<wbr>sonarr/<wbr>Lantern Bay (2014)</span>", h)
        self.assertNotIn("Lantern Bay Season 1</span>", h)

    def split(self, a, b):
        """(the Copies page, sonarr-b's pill) for a show with seasons a in sonarr and seasons b in sonarr-b"""
        rows = [{"lib": n, "app": "sonarr", "tvdb": 777, "item": i, "file": 1000 * i + 100 * s + e, "size": gb * 1e9,
                 "title": "Quarry Lane", "year": 2015, "season": s, "res": "1920x1080", "quality": "WEBDL-1080p",
                 "path": f"/tv/{n}/Quarry Lane/Season {s}/Quarry Lane - S{s:02d}E{e:02d}.mkv"}
                for n, i, ss, gb in (("sonarr", 1, a, 10), ("sonarr-b", 2, b, 4)) for s in ss for e in (1, 2)]
        libs = {n: {"app": "sonarr", "mode": "tiered"} for n in ("sonarr", "sonarr-b")}
        return S._storage_copies({"files": {"files": rows, "at": "x"}, "libs": libs, "arrs": {}}, {})

    def test_a_show_split_between_libraries_is_not_kept_twice(self):
        h = self.split((1, 2, 3), (4, 5))
        self.assertIn("No title is kept twice", h)
        self.assertIn("1 series is split between libraries", h)
        self.assertIn(S.COPIES_SPLIT_WORDS, h)
        self.assertNotIn("would free", h)
        self.assertNotIn("p-note'>smaller", h)

    def test_only_shared_episodes_count_and_the_rest_is_named(self):
        h = self.split((1, 2, 3), (3, 4))
        self.assertIn("<b>1 title kept twice at the same resolution</b>.<br>The second copies of their files take "
                      "about 8\u00a0GB", h)                                    # season 3, not season 4 too
        self.assertIn("smaller: 8.0\u00a0GB back", h)
        self.assertNotIn("Deleting the smaller copy", h)                    # not beside "don't delete the whole copy"
        self.assertIn("sonarr-b may be the only one with season 4 (2 files): don&#x27;t delete the whole copy", h)
        self.assertIn("16.0\u00a0GB back if the sonarr-b copy goes", self.split((1, 2, 3), (2, 3)))      # all of it shared

    def test_an_episode_the_biggest_copy_lacks_stops_the_whole_delete(self):
        """1.1.10 recheck N8: two smaller copies each hold episode 2, the biggest doesn't: deleting both loses it"""
        def g(*libs):
            return {"app": "sonarr", "copies": {f"sonarr-{k}": [
                {"season": 1, "size": size, "res": "1920x1080", "path": f"/tv/{k}/Quarry Lane - S01E{e:02d}.mkv"} for e in eps]
                for k, (size, eps) in enumerate(libs)}}
        h = S.copies_smaller_words(g((9e9, (1,)), (1e9, (1, 2)), (2e9, (1, 2))))
        self.assertIn("sonarr-1 may have episodes the biggest copy lacks", h)
        self.assertIn("don't delete the whole copy", h)
        self.assertIn("copies go", S.copies_smaller_words(g((9e9, (1, 2)), (1e9, (1, 2)), (2e9, (1, 2)))))

    def test_sonarr_link_promised_only_when_there(self):
        d = {"files": {"files": self.files(), "at": "x"}, "libs": LIBS, "arrs": {}}
        h = S._storage_copies(d, {})
        self.assertNotIn("Open in Sonarr ↗", h)
        self.assertNotIn("link on its row", h)
        arrs = {"sonarr": {"ui": "http://sonarr.example:8989", "app": "sonarr"},
                "sonarr-b": {"ui": "http://sonarr-b.example:8989", "app": "sonarr"}}
        h = S._storage_copies(dict(d, arrs=arrs), {})
        self.assertIn("(the Sonarr link on its row)", h)
        self.assertIn("http://sonarr.example:8989/series/lantern-bay", h)
        # an older storage report has no slug: the library's own address, said as such
        h = S._storage_copies(dict(d, files={"files": self.files(slug=False), "at": "x"}, arrs=arrs), {})
        self.assertIn("href='http://sonarr.example:8989/'", h)
        self.assertIn(">Open Sonarr ↗</a>", h)
        self.assertIn("target=_blank rel='noopener noreferrer'", h)

    def test_summary_link_opens_the_fold(self):
        d = {"files": {"files": self.files(), "at": "x"}, "libs": LIBS, "arrs": {}}
        h = S._storage_copies(d, {})
        self.assertIn("href='/storage?view=copies&amp;open=cp-sonarr-4242#cp-sonarr-4242'", h)
        self.assertIn("id='cp-sonarr-4242'><details><summary>", h)                  # closed until asked
        h = S._storage_copies(d, {"open": "cp-sonarr-4242"})
        self.assertIn("id='cp-sonarr-4242'><details open><summary>", h)

    def test_big_demo_summary_links(self):
        st, h = get(DEMO.port, "/storage?view=copies")
        m = re.search(r"<table class=cpsum>.*?</table>", h, re.S)
        links = re.findall(r"href='([^']+)'", m.group(0))
        fold = [x for x in links if "#cp-" in x]
        self.assertTrue(fold)
        for x in fold:
            self.assertIn("open=cp-", x)
        st, h2 = get(DEMO.port, S.html.unescape(fold[0]).split("#")[0])
        fid = fold[0].split("#")[1]
        self.assertIn(f"id='{fid}'><details open>", h2)


# ---------------------------------------------------------------- 1.F44 one 4K rule
class FourKRule(unittest.TestCase):
    def rows(self):
        a = [dict(mv(1), tmdb=11), dict(mv(1, lib="radarr-4k", res="3840x2160", quality="Remux-2160p"), tmdb=11)]
        # a 4K library holding a 1080p file next to the HD one: by the files, a same-resolution copy, not a pair
        b = [dict(mv(2), tmdb=12), dict(mv(2, lib="radarr-4k"), tmdb=12)]
        # three libraries (two HD + one 4K): a real duplicate, not a pair
        c = [dict(mv(3), tmdb=13), dict(mv(3, lib="radarr-b"), tmdb=13),
             dict(mv(3, lib="radarr-4k", res="3840x2160"), tmdb=13)]
        return a + b + c

    def test_log_and_page_agree(self):
        rows = self.rows()
        pairs = T.storage_4k_pairs(rows)
        self.assertEqual([p["id"] for p in pairs], [11])
        self.assertEqual(pairs[0]["uhd"], "radarr-4k")
        page_pairs = [g for g in S.storage_copies(rows) if S.copies_is_4k_pair(g)]
        self.assertEqual(len(page_pairs), len(pairs))
        self.assertTrue(T.storage_rows_uhd([{"quality": "WEBDL-2160p"}]))
        self.assertFalse(T.storage_rows_uhd([{"res": "1920x1080"}]))
        # no resolution or quality on any row: the library's own 4K setting (storage-audit keeps it as lib_4k)
        self.assertTrue(T.storage_rows_uhd([{"lib_4k": True}]))
        self.assertFalse(T.storage_rows_uhd([{"lib_4k": True, "res": "1920x1080"}]))
        self.assertFalse(T.storage_rows_uhd([{}]))
        d = [dict(mv(4), tmdb=14, res=None, quality=None), dict(mv(4, lib="radarr-4k"), tmdb=14, res=None,
                                                                quality=None, lib_4k=True)]
        self.assertEqual([p["id"] for p in T.storage_4k_pairs(d)], [14])
        self.assertEqual(len([g for g in S.storage_copies(d) if S.copies_is_4k_pair(g)]), 1)

    def test_big_demo_files_agree(self):
        sf = DEMO.svc.storage_files()
        n = len([g for g in S.storage_copies(sf["files"]) if S.copies_is_4k_pair(g)])
        self.assertEqual(len(T.storage_4k_pairs(sf["files"])), n)
        st, h = get(DEMO.port, "/storage?view=copies")
        self.assertIn(f"{n} pairs of an HD and a 4K copy", text(h))


# ---------------------------------------------------------------- 2.17 Disk space
class Disk(unittest.TestCase):
    def test_pool_named_libraries_explained_footer(self):
        g = [{"guard": "cache", "detail": "cache is 41% full, 900 GB free", "free_bytes": 900e9}]
        rows = S.disk_rows(g, {"radarr": 4e12, "sonarr": 4e12, "kids": 1e12}, "/mnt/cache_fast")
        self.assertEqual(rows[0]["location"], "cache pool /mnt/cache_fast")
        libs = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}, "kids": {"app": "radarr"},
                "docs": {"app": "radarr"}, "music": {"app": "lidarr"}}
        h = S.render_disk(rows, libs)
        w = words(h)
        self.assertIn("Green under 80% used, amber from 80%, red above 90%.", w)
        self.assertIn("share a row", w)
        self.assertIn("No free-space reading yet for docs: the next audit records it.", w)
        self.assertNotIn("music", w)                                     # not an audited library
        self.assertNotIn("no extra disk or arr call", w)
        self.assertEqual(S.disk_rows(g, {})[0]["location"], "cache pool")          # no name known
        # the ssh guard names the pool path itself
        g2 = [{"guard": "cache", "detail": "/mnt/cache 63% full, 370 GB free", "free_bytes": 370e9}]
        self.assertEqual(S.disk_rows(g2, {})[0]["location"], "cache pool /mnt/cache")

    def test_one_line_form_ends_its_sentence_before_the_note(self):
        rows = [{"location": "one share for 2 libraries", "free": 4e12, "names": ["radarr", "sonarr"]}]
        h = S.render_disk(rows, {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}})
        self.assertIn("(one share for 2 libraries)</span>. <span class=mut>Libraries whose root folders report", h)

    def test_service_names_the_pool_from_the_config(self):
        class B(C.ServiceBase):
            def runTest(self):
                pass
        b = B()
        b.setUp()
        try:
            svc = b.service(jobs={})
            svc.cfg["connection"] = {"method": "local", "cache_pool": "/mnt/cache_fast"}
            svc._guards_cache = (0, ([{"guard": "cache", "detail": "cache is 50% full, 9 GB free",
                                       "free_bytes": 9e9}], None))
            self.assertEqual(svc.disk_space()[0]["location"], "cache pool /mnt/cache_fast")
        finally:
            b.tearDown()

    def test_big_demo(self):
        get(DEMO.port, "/")
        st, h = get(DEMO.port, "/storage")
        w = text(h)
        self.assertIn("Green under 80% used, amber from 80%, red above 90%.", w)
        self.assertRegex(w, r"cache pool /\S+")


# ---------------------------------------------------------------- 3.2, 3.22, 5.10, 5.11 quarantine
class QuarantinePage(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.qd = os.path.join(self.tmp, T.QUARANTINE_DIR, "20261210")
        os.makedirs(self.qd)
        with open(os.path.join(self.qd, "a.mkv"), "w") as fh:
            fh.write("x")

    def data(self, on=True, cleanup=False, undo=None):
        conf = {"enabled": on, "cleanup_enabled": cleanup, "expire_days": 30, "max_per_confirm": 20,
                "roots": [self.tmp]}
        folders = T.quarantine_inventory([self.tmp], (), __import__("datetime").date(2026, 12, 14), 30)
        return {"quarantine": {"conf": conf, "folders": folders, "undo": undo or {}}}

    def test_off_leads_and_folds(self):
        h = S._storage_quarantine(self.data(on=False), {})
        w = S.html.unescape(words(h))
        self.assertTrue(w.strip().startswith("Quarantine is off: turn it on on Settings → Rules"))
        self.assertIn("href='/settings?tab=rules&amp;open=quarantine#int-quarantine'", h)
        self.assertIn("<details class=hfold><summary>About the quarantine</summary>", h)
        self.assertIn("a holding folder for files no Radarr or Sonarr title uses", w)
        self.assertIn("off while quarantine is off", w)
        self.assertNotIn("quarantine-undo", h)
        self.assertNotIn("Files Quarantine… moved out", w)               # the awkward lead is gone

    def test_on_move_back_beside_its_folder_same_form_as_to_fix(self):
        undo = {"qr20261210101010abcd": {"files": 1, "bytes": 1, "dsts": [os.path.join(self.qd, "a.mkv")]},
                "qr20261201101010abcd": {"files": 1, "bytes": 1, "dsts": ["/elsewhere/x.mkv"]}}
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            h = S._storage_quarantine(self.data(undo=undo), {})
            fix = S.fix_actions({"acts": [{"do": "quarantine-undo", "target": "qr20261210101010abcd",
                                           "label": "Move back…"}], "area": "storage"}, {}, {},
                                  "/fix?tab=storage")
        self.assertIn("<b>Quarantine is on.</b>", h)
        self.assertNotIn("qr20261201101010abcd", h)                      # not this folder's move

        def form(x):
            m = re.search(r"<form class=inline method=post action='([^']+)'>(.*?)<button", x, re.S)
            return m.group(1), re.findall(r"name='(\w+)' value='([^']*)'", m.group(2))
        a1, f1 = form(h[h.index("qr20261210101010abcd") - 400:])
        a2, f2 = form(fix)
        self.assertEqual(a1, a2)
        self.assertEqual([k for k, _ in f1], [k for k, _ in f2])         # same hidden names
        self.assertEqual(dict(f1)["do"], "quarantine-undo")
        self.assertEqual(dict(f1)["target"], dict(f2)["target"])
        self.assertIn("<input type=hidden name=back value='/storage?view=quarantine'>", h)
        self.assertIn("<input type=hidden name=back value='/fix?tab=storage'>", fix)

    def test_folder_with_files_but_no_batch_says_by_hand(self):
        with mock.patch.object(S, "PAGE_AUTH_FN", lambda: True):
            w = words(S._storage_quarantine(self.data(undo={}), {}))
        self.assertIn("no Move back… for these files", w)
        self.assertIn("move them by hand", w)
        self.assertNotIn("nothing to move back", w)

    def test_empty_expired_said_truthfully(self):
        w = S.html.unescape(words(S._storage_quarantine(self.data(), {})))
        # 1.0.5 (D105): its switch is on Settings → Rules → Quarantine rules now
        self.assertIn("turn it on on Settings → Rules → Quarantine rules", w)
        self.assertNotIn("(quarantine.expire_days)", w)
        self.assertNotIn("(set in the config file)", w)
        w = S.html.unescape(words(S._storage_quarantine(self.data(cleanup=True), {})))
        self.assertIn("Empty expired… below deletes its files for good", w)

    def test_service_reads_undo_batches_only_while_on(self):
        class B(C.ServiceBase):
            def runTest(self):
                pass
        b = B()
        b.setUp()
        try:
            svc = b.service(jobs={})
            dst = os.path.join(self.qd, "a.mkv")
            batches = {"qr20261210101010abcd": [{"dst": dst, "size": 5, "src": "/m/a.mkv"}],
                       "qr20261209101010abcd": [{"dst": "/gone/b.mkv", "size": 5, "src": "/m/b.mkv"}]}
            with mock.patch.object(svc, "_undo_batches", lambda *a: batches):
                got = svc.quarantine_undo_batches()
                self.assertEqual(list(got), ["qr20261210101010abcd"])     # moved back by hand: nothing to undo
                self.assertEqual(got["qr20261210101010abcd"]["dsts"], [dst])
                svc.cfg["quarantine"] = {"enabled": False, "roots": [self.tmp]}
                self.assertEqual(svc.storage_page("quarantine")["quarantine"]["undo"], {})
                svc.cfg["quarantine"] = {"enabled": True, "roots": [self.tmp]}
                self.assertIn("qr20261210101010abcd", svc.storage_page("quarantine")["quarantine"]["undo"])
        finally:
            b.tearDown()

    def test_big_demo_off(self):
        st, h = get(DEMO.port, "/storage?view=quarantine")
        w = text(h)
        self.assertIn("Quarantine is off: turn it on on Settings → Rules", w)
        self.assertIn("<summary>About the quarantine</summary>", h)


class QuarantineConfirmsAndCard(unittest.TestCase):
    def test_the_page_says_one_thing_about_empty_expired(self):
        """1.2.6 (F8-7): one page said both "turn it on on Settings" and "only the config file turns it on\""""
        d = {"quarantine": {"folders": [{"root": "/media", "date": "20260101", "age_days": 90, "expired": True, "files": 1, "bytes": 5e9,
                                         "rows": [{"id": "a" * 16, "rel": "movies/x.mkv", "size": 5e9}]}],
                            "conf": {"enabled": True, "expire_days": 30, "max_per_confirm": 20, "roots": ["/media"]}}}
        h = S._storage_quarantine(d, {})
        w = S.html.unescape(words(h))
        self.assertIn("The Empty expired… button is off: turn it on on Settings → Rules → Quarantine rules", w)
        self.assertNotIn("no switch for it", w)
        self.assertNotIn("only the config file", w)
        self.assertEqual(h.count("href='/settings?tab=rules&amp;open=quarantine#int-quarantine'"), 3)

    def test_turn_on_confirm(self):
        c = S.quarantine_confirm_text("on", {"roots": ["/media"], "max_per_confirm": 20, "expire_days": 30})
        w = S.html.unescape(words(c + "".join(c.slots.values()) if hasattr(c, "slots") else c))
        self.assertIn("Move back… on To fix → Storage ideas (30 days)", w)
        self.assertIn("href='/fix?tab=storage'", c)
        self.assertNotIn("Undo on Storage → Quarantine", w)
        self.assertNotIn("a switch of its own", w)
        # 1.2.6 (F8-7): it has a switch; every place says where, and none says the opposite
        self.assertIn("is off until you turn it on on Settings → Rules → Quarantine rules", w)
        self.assertNotIn("config file", w)
        self.assertIn("a holding folder for files no Radarr or Sonarr title uses", w)

    def test_no_media_folder_links_folders_no_key(self):
        c = S.quarantine_confirm_text("on", {"roots": [], "max_per_confirm": 20})
        self.assertIn("href='/settings?tab=general#folders'", c)
        self.assertNotIn("quarantine.roots", c)

    def test_turn_off_confirm_is_truthful(self):
        c = S.quarantine_confirm_text("off", {})
        w = words(c)
        self.assertIn("so does Move back…", w)
        self.assertNotIn("Undo still moves them back", w)

    def test_settings_card(self):
        h = S.render_quarantine_switch({"quarantine": {"enabled": False, "roots": []}}, True)
        w = words(h)
        self.assertIn("a holding folder for files no Radarr or Sonarr title uses, so a removal can be undone", w)
        self.assertIn("Fill in Folders first", w)
        self.assertIn("href='/settings?tab=general#folders'", h)
        # G1 S11: the one amber on the card is the writer-switch button's shared style
        self.assertNotIn("amber", h.replace(f"<button class='{S.WRITER_ON_BTN}'>", ""))
        h = S.render_quarantine_switch({"quarantine": {"enabled": False, "roots": ["/media"]}}, True)
        self.assertNotIn("Fill in Folders first", h)
        self.assertIn("Turn quarantine on…", h)

    def test_to_fix_row_names_no_key(self):
        self.assertNotIn("quarantine.expire_days", S.quarantine_expire_words(30, False))
        self.assertIn("30 days", S.quarantine_expire_words(30, True))
        src = _testenv.service_source()
        self.assertNotIn("past quarantine.expire_days (asks first)", src)


if __name__ == "__main__":
    unittest.main()
