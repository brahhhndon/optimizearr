"""1.2.6, F2-1 and F8-5: which copy of a title kept in two libraries can go. One rule (arrtool.copies_rule), written into
the storage report and read by To fix, its "GB to free" and Storage → Copies side by side. Made-up titles, no network."""
import html
import os
import re
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_fixhub as FH  # noqa: E402

AT = "2026-12-20T03:00:00"
GB = 10 ** 9


def movie(size, score=100, q="Bluray-1080p", res="1920x1080", fid=1):
    return {"id": fid, "size": int(size * GB), "relativePath": f"Quarry Lane ({q}).mkv", "customFormatScore": score,
            "quality": {"quality": {"name": q, "resolution": 1080}}, "mediaInfo": {"resolution": res, "videoCodec": "x264"}}


def per(app="radarr", _points=None, **libs):
    """{library: [files]} as the storage check reads them. _points: {library: its copies_points mark}, else all alike"""
    key = "tmdbId" if app == "radarr" else "tvdbId"
    return {n.replace("_", "-"): {"app": app, "error": None, "items": [{"id": 1, "title": "Quarry Lane", "year": 2015, key: 77}],
                                  "files": [({"id": 1, "title": "Quarry Lane", "year": 2015, key: 77, "path": "/media/" + n,
                                              "points": (_points or {}).get(n.replace("_", "-"), "same")}, f) for f in fs]}
            for n, fs in libs.items()}


def episodes(first, *eps):
    return [{"id": first + e, "size": int(gb * GB), "seasonNumber": 1, "relativePath": f"Season 1/Quarry Lane - S01E{e:02d}.mkv",
             "customFormatScore": 5} for e, gb in eps]


class Rule(FH.Hub):
    def both(self, p, shared=None):
        """the To fix row and the Copies page of one storage check"""
        dups, _ = T.storage_duplicates(p, None, shared)
        rows = T.storage_files_rows(p)
        for r in rows:
            if (shared or {}).get((r["lib"], r["file"])):
                r["shared"] = shared[(r["lib"], r["file"])]
        svc = self.service(jobs={})
        svc.cfg["instances"] = {n: {"app": d["app"], "mode": "tiered"} for n, d in p.items()}
        FH.wj(self.state, "storage-audit.json", {"at": AT, "duplicates": dups})
        items = svc.fix_items()
        row = next((i for i in items if i["area"] == "storage"), None)
        auth, S.PAGE_AUTH_FN = S.PAGE_AUTH_FN, lambda: True
        try:
            page = S._storage_copies({"files": {"files": rows, "at": AT}, "libs": svc.cfg["instances"], "arrs": {}}, {})
        finally:
            S.PAGE_AUTH_FN = auth
        head = S.storage_ideas_head([row], [row])[0] if row else ""
        return dups, row, html.unescape(page).replace("\xa0", " "), html.unescape(head)

    def buttons(self, row):
        auth, S.PAGE_AUTH_FN = S.PAGE_AUTH_FN, lambda: True
        try:
            return S.fix_actions(row)
        finally:
            S.PAGE_AUTH_FN = auth

    def deletes(self, row):
        self.assertTrue(all(a["fname"].endswith(".mkv") for a in row.get("acts") or [] if a["do"] == "delete-file"), row)
        return [a["instance"] for a in row.get("acts") or [] if a["do"] == "delete-file"]

    def test_a_film_with_two_titles_is_deleted_under_the_librarys_own(self):
        """1.2.8: arrtool compares the button's title with the app's: two Radarrs can show one film in two languages"""
        p = per(films=[movie(8, fid=1)], filme=[movie(4, fid=2)])
        for rec in p["filme"]["items"] + [it for it, _f in p["filme"]["files"]]:
            rec["title"] = "Steinbruchweg"
        acts = {a["instance"]: a for a in self.both(p)[1]["acts"] if a["do"] == "delete-file"}
        self.assertEqual({n: a["title"] for n, a in acts.items()},
                         {"films": "Quarry Lane (2015) in films", "filme": "Steinbruchweg (2015) in filme"})
        for n, live in (("films", "Quarry Lane"), ("filme", "Steinbruchweg")):
            self.assertEqual(T.not_that_title(live, acts[n]["title"], n), "")

    def named(self, page):
        """the libraries whose column head on Copies has the "can go" mark, with its words"""
        return re.findall(r"<th>(?:<a[^>]*>)?([\w-]+)(?:</a>)?<div><span class='pill p-note'>([^<]*)</span>", page)

    def test_the_first_button_is_for_the_copy_with_the_lower_score(self):
        """the better copy's library comes first by name, and it is the bigger one"""
        _d, row, page, head = self.both(per(radarr=[movie(10.4, 900)], radarr_classics=[movie(1.8, 100, "WEBDL-1080p")]))
        self.assertEqual(self.deletes(row), ["radarr-classics", "radarr"])
        self.assertIn("radarr (10.4 GB, Bluray-1080p, x264, score 900), radarr-classics (1.8 GB, WEBDL-1080p, x264, score 100)", row["detail"])
        self.assertIn("radarr-classics's copy is the one to go (the lower score): 1.8 GB back", row["detail"])
        self.assertEqual(self.named(page), [("radarr-classics", "lower score: 1.8 GB back")])
        self.assertIn("The radarr-classics copy: 1.8 GB back", page)
        self.assertIn("up to about 1.8 GB to free", head)

    def test_a_lower_score_goes_also_when_it_is_the_bigger_file(self):
        _d, row, page, head = self.both(per(radarr=[movie(30, 100)], radarr_classics=[movie(8, 900)]))
        self.assertEqual(self.deletes(row), ["radarr", "radarr-classics"])
        self.assertEqual(self.named(page), [("radarr", "lower score: 30.0 GB back")])
        self.assertIn("The radarr copy: 30.0 GB back", page)
        self.assertIn("up to about 30 GB to free", head)
        self.assertEqual(S.fix_row_gb(row), 30.0)

    def test_equal_scores_the_smaller_one_goes(self):
        _d, row, page, _h = self.both(per(radarr=[movie(10, 100)], radarr_classics=[movie(4, 100)]))
        self.assertEqual(self.deletes(row)[0], "radarr-classics")
        self.assertIn("(the same score, but smaller): 4.0 GB back", row["detail"])
        self.assertEqual(self.named(page), [("radarr-classics", "smaller: 4.0 GB back")])

    def test_what_is_not_known_names_no_copy(self):
        for a, b, why in ((movie(10, None), movie(4, 100), "a copy has no score"),
                          (movie(10, 100), movie(4, None), "a copy has no score"),
                          (movie(10, 100), dict(movie(4, 50, "Unknown", ""), quality={}), "resolution of a copy isn't known"),
                          (movie(10, 100), movie(4, 900, "WEBDL-720p", "1280x720"), "has the lower resolution")):
            dups, row, page, head = self.both(per(radarr=[a], radarr_classics=[b]))
            self.assertNotIn("the one to go", row["detail"], why)
            self.assertIn(why, row["detail"])
            self.assertEqual(self.named(page), [], why)
            self.assertIn("At least 4.0 GB back, but ", page)
            self.assertIn(why, page)
            self.assertIn("up to about 4 GB to free", head)
            self.assertFalse(any(c.get("goes") for c in dups[0]["copies"]), why)
            out = self.buttons(row)                      # no red button beside the row: Compare the copies, the rest under More
            self.assertTrue(out.startswith("<a class=btn href='/storage?view=copies"), out[:200])
            self.assertIn("class=rmenu", out[:out.index("delete-file")])

    def test_scores_by_other_points_name_no_copy(self):
        """after the review: the very same release has 2,860 on Best and 3,860 on Smallest files, and a library without this tool's
        formats lists every file at 0"""
        for points, a, b, why in (({"radarr": "best", "radarr-classics": "small"}, movie(10, 2860), movie(4, 3860), "don't give the same points"),
                                  ({"radarr": "best", "radarr-classics": ""}, movie(4, 2860), movie(10, 0), "don't give the same points"),
                                  ({"radarr": "", "radarr-classics": ""}, movie(10, 0), movie(4, 0), "give no points"),
                                  ({"radarr": None}, movie(10, 900), movie(4, 100), "didn't read how the libraries give points")):
            p = per(radarr=[a], radarr_classics=[b], _points=points)
            dups, row, page, head = self.both(p)
            self.assertNotIn("the one to go", row["detail"], why)
            self.assertIn(why, row["detail"])
            self.assertEqual(self.named(page), [], why)
            self.assertIn("At least 4.0 GB back, but ", page)
            self.assertIn("up to about 4 GB to free", head)
            self.assertFalse(any(c.get("goes") for c in dups[0]["copies"]), why)
            out = self.buttons(row)                      # no red button on the row: Compare the copies, the rest under More
            self.assertTrue(out.startswith("<a class=btn href='/storage?view=copies"), out[:200])
            self.assertIn("class=rmenu", out[:out.index("delete-file")])
            rule = T.copies_rule("radarr", next(iter(T.copies_by_title(T.storage_files_rows(p)).values())))
            self.assertEqual([r["size"] for rs, _own in rule["twice"].values() for r in rs], [4 * GB], why)   # Free up space's number

    def test_a_damaged_copy_goes_first(self):
        """1.2.8 (124): the copy with the better score didn't play in the last integrity scan"""
        bad = dict(movie(10.4, 900), bad=True)
        for good in (movie(1.8, 100, "WEBDL-1080p"), movie(1.8, None), movie(30, 100), movie(1.8, 100, "WEBDL-720p", "1280x720")):
            dups, row, page, head = self.both(per(radarr=[bad], radarr_classics=[good]))
            self.assertEqual(self.deletes(row), ["radarr", "radarr-classics"])
            self.assertIn("radarr's copy is the one to go (it failed the last integrity scan): 10.4 GB back", row["detail"])
            self.assertEqual(self.named(page), [("radarr", "damaged: 10.4 GB back")])
            self.assertIn("The radarr copy: 10.4 GB back", page)
            self.assertEqual([c["instance"] for c in dups[0]["copies"] if c.get("goes")], ["radarr"])
            self.assertEqual(S.fix_row_gb(row), 10.4)
        # both are damaged: none is named
        _d, row, page, _h = self.both(per(radarr=[bad], radarr_classics=[dict(movie(4, 100), bad=True)]))
        self.assertNotIn("the one to go", row["detail"])
        self.assertIn("every copy failed the last integrity scan", row["detail"])
        self.assertEqual(self.named(page), [])
        # of three, the two good ones are compared as before
        _d, row, page, _h = self.both(per(radarr=[bad], radarr_b=[movie(5, 200)], radarr_c=[movie(6, 100)]))
        self.assertEqual(self.deletes(row)[:2], ["radarr", "radarr-c"])
        self.assertEqual([n for n, _w in self.named(page)], ["radarr", "radarr-c"])

    def test_a_damaged_episode_is_no_copy_of_a_good_one(self):
        big, small = episodes(0, (1, 5), (2, 5)), episodes(10, (1, 2), (2, 2))
        # 1.2.8 (L4-2): the biggest stays, and its damaged episode is named: one bad file is no reason to delete nine good ones
        dups, row, page, _h = self.both(per("sonarr", sonarr=[big[0], dict(big[1], bad=True)], sonarr_b=small))
        back = {c["instance"]: c["back_gb"] for c in dups[0]["copies"]}
        self.assertEqual((back, dups[0]["kept"]), ({"sonarr": 0, "sonarr-b": 2.0}, ["sonarr"]))
        self.assertIn("Don't delete a whole copy yet. Damaged in sonarr: S01E02. A whole one is in sonarr-b.", row["fix"])
        self.assertNotIn("Delete the other", row["fix"])
        self.assertFalse(row.get("acts"))                                    # no Unmonitor for a whole library either
        self.assertIn("damaged: S01E02. Replace it first", page)
        # three libraries: one that holds every episode whole isn't the one to keep for that
        dups, row, _page, _h = self.both(per("sonarr", sonarr=[big[0], dict(big[1], bad=True)], sonarr_b=small, sonarr_c=episodes(20, (1, 1), (2, 1))))
        self.assertIn("A whole one is in sonarr-b and sonarr-c.", row["fix"])
        self.assertNotIn("Keep sonarr-b", row["fix"])
        # replaced: the ordinary words again
        dups, row, page, _h = self.both(per("sonarr", sonarr=big, sonarr_b=small))
        self.assertNotIn("replace", dups[0]["copies"][0])
        self.assertNotIn("amaged", row["fix"] + page.split("About this list")[0])
        dups, row, _page, _h = self.both(per("sonarr", sonarr=big, sonarr_b=[small[0], dict(small[1], bad=True)]))
        self.assertEqual({c["instance"]: c["back_gb"] for c in dups[0]["copies"]}, {"sonarr": 0, "sonarr-b": 4.0})
        # one damaged episode in each: the good ones stay on both sides
        dups, row, _page, _h = self.both(per("sonarr", sonarr=[big[0], dict(big[1], bad=True)], sonarr_b=[dict(small[0], bad=True), small[1]]))
        self.assertEqual({c["instance"]: c["back_gb"] for c in dups[0]["copies"]}, {"sonarr": 0, "sonarr-b": 2.0})
        self.assertEqual([c.get("only") for c in dups[0]["copies"]], ["season 1 (1 file)"] * 2)
        # one single episode, damaged in one of them: still a row, for the damaged one
        dups, row, _page, _h = self.both(per("sonarr", sonarr=[dict(big[0], bad=True)], sonarr_b=small[:1]))
        self.assertEqual({c["instance"]: c["back_gb"] for c in dups[0]["copies"]}, {"sonarr": 5.0, "sonarr-b": 0})

    def test_the_scan_marks_the_files(self):
        """by the file's path here, only while it is unchanged, and only with storage folders"""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        model = types.SimpleNamespace(state_dir=d, c={"storage": {"path_map": {"/media": d}}})
        p = per(radarr=[movie(10)], radarr_b=[movie(4)])
        at = os.path.join(d, "radarr", "Quarry Lane (Bluray-1080p).mkv")
        os.makedirs(os.path.dirname(at))
        with open(at, "wb") as fh:
            fh.write(b"x" * 9)
        st = os.stat(at)
        marks = lambda: [n for n, x in p.items() for _it, f in x["files"] if f.pop("bad", None)]          # noqa: E731
        for c, want in (({"ok": False, "kind": "decode_errors", "key": f"9:{int(st.st_mtime)}"}, ["radarr"]),
                        ({"ok": False, "kind": "decode_errors", "key": f"8:{int(st.st_mtime)}"}, []),
                        ({"ok": False, "kind": "error", "key": f"9:{int(st.st_mtime)}"}, []), ({"ok": True}, [])):
            FH.wj(d, T.INTEGRITY_CACHE, {os.path.realpath(at): c})
            T.storage_damaged(p, model)
            self.assertEqual(marks(), want, c)
        FH.wj(d, T.INTEGRITY_CACHE, {os.path.realpath(at): {"ok": False, "kind": "decode_errors", "key": f"9:{int(st.st_mtime)}"}})
        T.storage_damaged(p, types.SimpleNamespace(state_dir=d, c={}))
        self.assertEqual(marks(), [])
        T.storage_damaged(p, model)
        self.assertEqual([r["lib"] for r in T.storage_files_rows(p) if r.get("bad")], ["radarr"])

    def test_a_score_below_zero_is_a_score(self):
        _d, row, page, _h = self.both(per(radarr=[movie(10, -25)], radarr_classics=[movie(4, 4860)]))
        self.assertEqual(self.deletes(row)[0], "radarr")
        self.assertIn("score -25", row["detail"])
        self.assertEqual(self.named(page), [("radarr", "lower score: 10.0 GB back")])

    def test_the_mark_says_if_two_profiles_give_the_same_points(self):
        spec = {"name": "x", "implementation": "ReleaseTitleSpecification", "negate": False, "required": True, "fields": [{"name": "value", "value": "x265"}]}
        other = dict(spec, fields=[{"name": "value", "value": "x264"}])

        def mark(score, spec=spec, cid=5, name="A", cfs=None):
            got = {"/customformat": [{"id": cid, "name": name, "specifications": [spec]}] if cfs is None else cfs,
                   "/qualityprofile": [{"id": 2, "formatItems": [{"format": cid, "name": name, "score": score},
                                                                 {"format": 99, "name": "not scored", "score": 0}]}]}
            it = {"id": 1, "qualityProfileId": 2}
            T.copies_points(type("Cli", (), {"get": staticmethod(got.get)})(), "radarr", [it])
            return it.get("points")
        self.assertTrue(mark(100))
        self.assertEqual(mark(100), mark(100, cid=8, name="B"))          # the same condition under another number and name
        self.assertNotEqual(mark(100), mark(200))
        self.assertNotEqual(mark(100), mark(100, other))                 # the same name for something else
        self.assertEqual(mark(0), "")
        self.assertIsNone(mark(100, cfs=[]))                             # its format isn't in the list: not known
        self.assertIsNone(mark(100, cfs={"message": "no list"}))

    def test_a_named_copy_has_the_compare_link_and_its_delete_on_the_row(self):
        _d, row, page, _h = self.both(per(radarr=[movie(10, 900)], radarr_classics=[movie(4, 100)]))
        out = self.buttons(row)
        first = out[:out.index("class=rmenu")]
        self.assertIn("Compare the copies", first)
        self.assertIn("Delete radarr-classics", html.unescape(first))
        self.assertNotIn("Delete radarr's", html.unescape(first))
        fid = row["link"].split("#")[1]
        self.assertIn(f"id='{fid}'", page.replace('"', "'").replace(f"id={fid}", f"id='{fid}'"))

    def test_three_copies_free_all_but_the_one_to_keep(self):
        dups, row, page, head = self.both(per(a=[movie(10, 5)], b=[movie(9, 5)], c=[movie(8, 5)]))
        self.assertEqual(dups[0]["kept"], ["a"])
        self.assertEqual(self.deletes(row), ["b", "c", "a"])
        self.assertIn("up to about 17 GB to free", head)
        self.assertIn("The c, b copies: 17.0 GB back", page)

    def test_a_series_counts_only_what_both_hold(self):
        p = per("sonarr", sonarr=episodes(0, (1, 37), (2, 3)), sonarr_b=episodes(50, (2, 3), (3, 27)))
        _d, row, page, head = self.both(p)
        self.assertIn("Don't delete a whole copy", row["fix"])
        self.assertIn("up to about 3 GB to free", head)
        self.assertIn("3.0 GB is kept twice", page)

    def test_one_file_in_two_libraries_frees_nothing(self):
        two = {("a", 1): ["b"], ("b", 1): ["a"]}
        _d, row, _p, head = self.both(per(a=[movie(10)], b=[movie(10)]), two)
        self.assertEqual(self.deletes(row), [])
        self.assertNotIn("to free", head)
        # a separate third copy that is the better one: the shared two have no button, so nothing goes
        dups, row, page, head = self.both(per(a=[movie(4, 5)], b=[movie(4, 5)], c=[movie(9, 900)]), two)
        self.assertNotIn("the one to go", row["detail"])
        self.assertNotIn("to free", head)
        self.assertEqual(self.named(page), [])
        self.assertIn("Only the copy to keep is a file of its own", page)
        # and one that is the worse one is the only one to go
        dups, row, page, head = self.both(per(a=[movie(9, 900)], b=[movie(9, 900)], c=[movie(4, 5)]), two)
        self.assertEqual((self.deletes(row), self.named(page)), (["c"], [("c", "lower score: 4.0 GB back")]))
        self.assertIn("up to about 4 GB to free", head)

    def test_a_4k_file_in_an_hd_library_is_not_compared(self):
        _d, row, page, head = self.both(per(radarr=[movie(40, 900, "Bluray-2160p", "3840x2160")], radarr_classics=[movie(8, 100)]))
        self.assertIn("one is 4K and the other isn't: often kept on purpose", row["detail"])
        self.assertIn("show4k=1", row["link"])
        self.assertNotIn("to free", head)
        self.assertNotIn("kept twice at the same resolution</b>", page)

    def test_a_report_from_before_and_one_whose_copy_to_keep_is_gone(self):
        svc = self.service(jobs={})
        svc.cfg["instances"] = {n: {"app": "radarr", "mode": "tiered"} for n in ("a", "b", "c")}
        old = {"app": "radarr", "id": 77, "title": "Quarry Lane", "year": 2015,
               "copies": [{"instance": n, "gb": gb, "item": 1, "file": 1} for n, gb in (("a", 9.0), ("b", 4.0))]}
        FH.wj(self.state, "storage-audit.json", {"at": AT, "duplicates": [old]})
        row = next(i for i in svc.fix_items() if i["area"] == "storage")
        self.assertNotIn("the one to go", row["detail"])
        self.assertNotIn("free_gb", row)
        dups, _ = T.storage_duplicates(per(a=[movie(10, 900)], b=[movie(9, 5)], c=[movie(8, 4)]))
        FH.wj(self.state, "storage-audit.json", {"at": AT, "duplicates": dups})
        svc.deleted_since = lambda *_a: {("a", 1)}
        row = next(i for i in svc.fix_items() if i["area"] == "storage")
        self.assertNotIn("the one to go", row["detail"])
        self.assertEqual(self.deletes(row), ["b", "c"])
        self.assertNotIn("free_gb", row)


if __name__ == "__main__":
    unittest.main()
