"""Clearing a title's request in Seerr: only DELETE /api/v1/request/<id> and
DELETE /api/v1/media/<id>, the key in a header and never in the journal, offered after a Leaving Soon delete and for a
title Leaving Soon unmonitored. Offline: a fake Seerr on 127.0.0.1.
Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import ls_fakes as F  # noqa: E402

NOW, DAY = F.NOW, F.DAY


class SeerrBase(F.LsBase):
    def setUp(self):
        super().setUp()
        self.fs = F.FakeSeerr()
        self.fsrv = F.FakeSeerrServer(self.fs)
        self.addCleanup(self.fsrv.close)
        self.cfg["seerr"] = {"url": self.fsrv.url, "api_key_env": "SEERR_API_KEY"}
        self.write_cfg()
        # Alpha (tmdb 101) has two requests (one media item 31); someone else's movie has one; Show One has one
        self.fs.requests = [
            {"id": 1, "type": "movie", "media": {"id": 31, "mediaType": "movie", "tmdbId": 101}},
            {"id": 2, "type": "movie", "media": {"id": 32, "mediaType": "movie", "tmdbId": 999}},
            {"id": 3, "type": "movie", "media": {"id": 31, "mediaType": "movie", "tmdbId": 101}},
            {"id": 4, "type": "tv", "media": {"id": 41, "mediaType": "tv", "tvdbId": 501, "tmdbId": 9501}}]
        self.fs.media = {("movie", 101): {"id": 31, "tmdbId": 101}, ("tv", 9501): {"id": 41, "tmdbId": 9501}}

    def seerr_writes(self):
        return [c for c in self.fs.calls if c[0] != "GET"]


class Shapes(SeerrBase):
    def test_only_request_and_media_deletes(self):
        j = T._LsDeleteJournal(os.path.join(self.tmp, "j"), "x", {})
        conf = self.cfg["seerr"]
        for m, p in (("DELETE", "/api/v1/media/31/file"), ("DELETE", "/api/v1/request/1/approve"),
                     ("POST", "/api/v1/request/1"), ("PUT", "/api/v1/media/31"), ("DELETE", "/api/v1/user/1"),
                     ("DELETE", "/api/v1/request/abc"), ("DELETE", "/api/v1/request/1?x=1")):
            with self.assertRaises(T.Abort, msg=p):
                T.seerr_write(conf, j, m, p)
        self.assertEqual(self.fs.calls, [])
        self.assertEqual(T.seerr_write(conf, j, "DELETE", "/api/v1/request/1"), "ok")
        self.assertEqual(T.seerr_write(conf, j, "DELETE", "/api/v1/request/1"), "404")
        self.assertEqual(T.seerr_write(conf, j, "DELETE", "/api/v1/media/31"), "ok")
        self.assertEqual(self.fs.keys, {F.SEERR_KEY})

    def test_no_key_no_write(self):
        os.environ.pop("SEERR_API_KEY")
        j = T._LsDeleteJournal(os.path.join(self.tmp, "j"), "x", {})
        with self.assertRaises(T.Abort):
            T.seerr_write(self.cfg["seerr"], j, "DELETE", "/api/v1/request/1")
        self.assertEqual(self.fs.calls, [])


class AfterDelete(SeerrBase):
    def test_requests_then_media_and_the_journal_has_no_key(self):
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertTrue(res["preview"]["seerr"])
        self.assertEqual(self.seerr_writes(), [])
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True, seerr_clear=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.seerr_writes(), [("DELETE", "/api/v1/request/1"), ("DELETE", "/api/v1/request/3"),
                                               ("DELETE", "/api/v1/media/31")])
        self.assertEqual([r["id"] for r in self.fs.requests], [2, 4])                 # someone else's stays
        self.assertIn("Seerr: cleared 2 request(s) and 1 media entry for Alpha", res["message"])
        rows = self.journal()
        seerr_rows = [r for r in rows if r.get("instance") == "seerr" or "/api/v1/" in str(r.get("path"))]
        self.assertEqual(len(seerr_rows), 6)                                         # attempt + ok, three times
        text = json.dumps(rows)
        self.assertNotIn(F.SEERR_KEY, text)
        self.assertNotIn(F.ARR_KEY, text)

    def test_not_asked_not_cleared(self):
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.seerr_writes(), [])

    def test_series_matched_by_tvdb(self):
        rc, res, _ = self.ls_delete("sonarr:tvdb:501", understood=True, seerr_clear=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.seerr_writes(), [("DELETE", "/api/v1/request/4"), ("DELETE", "/api/v1/media/41")])

    def on_disk(self, root, i=9):
        """Alpha in another library, with a storage folder for both and each file at its place (1.3.2: else Leaving Soon keeps the title)"""
        for d in ("/movies/Alpha", root + "/Alpha"):
            os.makedirs(self.tmp + "/disk" + d, exist_ok=True)
            with open(self.tmp + "/disk" + d + "/Alpha.mkv", "w") as fh:
                fh.write("x" * 9)
        self.cfg["storage"] = {"path_map": {x: self.tmp + "/disk" + x for x in ("/movies", root)}}
        self.write_cfg()
        self.radarr.items[0]["movieFile"] = {"id": 10, "path": "/movies/Alpha/Alpha.mkv", "size": 9}
        return dict(F.movie(i, "Alpha", 101), path=root + "/Alpha", movieFile={"id": 90, "path": root + "/Alpha/Alpha.mkv", "size": 9})

    def test_another_library_still_has_it(self):
        # the 4K library keeps Alpha: its request and Seerr's one entry for both stay
        self.fs.requests[0]["is4k"], self.fs.requests[2]["is4k"] = False, True
        self.others["radarr-4k"].items = [self.on_disk("/uhd")]
        rc, res, _ = self.ls_delete("radarr:tmdb:101", preview=True)
        self.assertEqual(res["preview"]["rows"][0]["elsewhere"], ["radarr-4k"])
        rc, res, _ = self.ls_delete("radarr:tmdb:101", understood=True, seerr_clear=True)
        self.assertEqual(self.seerr_writes(), [("DELETE", "/api/v1/request/1")])
        self.assertIn("its entry stays, radarr-4k may still have the title", res["message"])

    def test_deleted_from_both_libraries_is_held_by_neither(self):
        self.cfg["leaving_soon"]["libraries"]["radarr-disney"] = {"section": "Movies", "watched_more_than_days": 365}
        self.write_cfg()
        two = self.others["radarr-disney"]
        two.roots, two.items = [{"path": "/disney"}], [self.on_disk("/disney")]
        self.entries["radarr-disney"] = {"tmdb:101": dict(self.entries["radarr"]["tmdb:101"], id=9)}
        self.save_state()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", "radarr-disney:tmdb:101", understood=True, seerr_clear=True)
        self.assertEqual((rc, len(self.deletes(self.radarr)), len(self.deletes(two))), (0, 1, 1), res)
        self.assertIn(("DELETE", "/api/v1/media/31"), self.seerr_writes())
        self.assertNotIn("may still have the title", res["message"])

    def test_the_confirm_says_what_stays(self):
        self.fs.requests[0]["is4k"], self.fs.requests[2]["is4k"] = False, True
        self.others["radarr-4k"].items = [dict(F.movie(9, "Alpha", 101), path="/uhd/Alpha")]
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.save_state()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", seerr_only=True, preview=True)
        self.assertEqual((res["preview"]["requests"], res["preview"]["media"]), (1, 0))
        page = S.render_ls_delete_confirm("seerr", res["preview"], ["radarr:tmdb:101"], True)
        self.assertIn("radarr-4k may still have the title", page)
        self.assertNotIn("media entr", page)

    def test_a_refused_delete_clears_nothing(self):
        self.save_state(held={"radarr": {"tmdb:101": {"at": NOW, "keep": True, "why": "Keep"}}})
        rc, _, _ = self.ls_delete("radarr:tmdb:101", understood=True, seerr_clear=True)
        self.assertEqual(rc, 2)
        self.assertEqual(self.seerr_writes(), [])


class A404(SeerrBase):
    """Seerr answers a request's delete with 404 for any failure of its own (1.1.8): it is read once more"""

    def clear(self):
        sc = T.SideClient("Seerr", self.cfg["seerr"], header="X-Api-Key")
        return T.seerr_clear(self.model(), "radarr", {"tmdbId": 101}, "Alpha", os.path.join(self.tmp, "j"), sc=sc)

    def model(self):
        class M:
            c = self.cfg
        return M

    def test_still_there_is_not_cleared(self):
        self.fs.fail_delete = {1}
        with self.assertRaisesRegex(RuntimeError, "request 1 was not cleared: Seerr answered 404 and still has it"):
            self.clear()
        self.assertEqual(self.seerr_writes(), [("DELETE", "/api/v1/request/1")])          # nothing sent again

    def test_really_gone_is_said(self):
        listed = [dict(r) for r in self.fs.requests]
        real = self.fs.handle

        def handle(method, path, q, key):
            if method == "GET" and path == "/api/v1/request":             # request 1 went between the list and the delete
                self.fs.requests = listed
                out = real(method, path, q, key)
                self.fs.requests = [r for r in listed if r["id"] != 1]
                return out
            return real(method, path, q, key)
        self.fs.handle = handle
        self.assertIn("(1 already gone)", self.clear())

    def test_unreadable_after_it_says_look(self):
        real = self.fs.handle
        self.fs.fail_delete = {1}
        self.fs.handle = lambda m, p, q, k: (503, {}) if (m, p) == ("GET", "/api/v1/request/1") else real(m, p, q, k)
        with self.assertRaisesRegex(RuntimeError, "request 1 may still be there"):
            self.clear()


class SeerrOnly(SeerrBase):
    def test_for_a_title_leaving_soon_unmonitored(self):
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.save_state()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", seerr_only=True, preview=True)
        self.assertEqual(res["preview"]["requests"], 2)
        self.assertEqual(self.seerr_writes(), [])
        rc, res, _ = self.ls_delete("radarr:tmdb:101", seerr_only=True, understood=True)
        self.assertEqual(rc, 0, res)
        self.assertEqual(self.seerr_writes(), [("DELETE", "/api/v1/request/1"), ("DELETE", "/api/v1/request/3"),
                                               ("DELETE", "/api/v1/media/31")])
        self.assertEqual(self.deletes(self.radarr), [])                               # no arr write
        self.assertEqual([c for c in self.radarr.calls if c[0] != "GET"], [])

    def test_works_with_delete_off_but_not_for_titles_still_in(self):
        self.cfg["leaving_soon"]["delete"]["enabled"] = False
        self.write_cfg()
        rc, why, _ = self.ls_delete("radarr:tmdb:101", seerr_only=True)           # still "in": refused
        self.assertEqual(rc, 2)
        self.assertIn("unmonitored", why)
        self.entry("radarr", "tmdb:101", 1, "11", status="unmonitored", unmonitored_at=NOW - DAY)
        self.save_state()
        rc, res, _ = self.ls_delete("radarr:tmdb:101", seerr_only=True, understood=True)
        self.assertEqual(rc, 0, res)

    def test_owner_added_and_season_deletes_are_refused(self):
        self.entry("radarr", "tmdb:101", 1, "11", status="owner", unmonitored_at=NOW - DAY)
        self.entry("sonarr", "tvdb:501", 1, "51", status="unmonitored", deleted="seasons")
        self.save_state()
        self.assertEqual(self.ls_delete("radarr:tmdb:101", seerr_only=True)[0], 2)
        rc, why, _ = self.ls_delete("sonarr:tvdb:501", seerr_only=True)
        self.assertEqual(rc, 2)
        self.assertIn("some seasons", why)
        self.assertEqual(self.seerr_writes(), [])

    def test_one_at_a_time(self):
        rc, why, _ = self.ls_delete("radarr:tmdb:101", "radarr:tmdb:102", seerr_only=True)
        self.assertEqual(rc, 2)
        self.assertIn("one title at a time", why)


if __name__ == "__main__":
    unittest.main()
