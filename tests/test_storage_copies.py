"""The dated copies of storage-audit's file list (1.2.0, arrtool_parts/storage.py keep_storage_copy and
service_parts/09_storage_copies.py). Offline: MemArr fakes, a temp state folder, a real page server on 127.0.0.1.
Run: python3 -m unittest discover -s tests -v"""
import datetime, errno, gzip, io, json, os, re, sys, tempfile, types, unittest, zipfile
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_storage_audit as SA  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

START = datetime.datetime(2026, 1, 4, 7, 15)
TITLE = "Quarry Lane"


class Copies(unittest.TestCase):
    """keep_storage_copy itself, one week after the other"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.sd = d.name
        self.model = types.SimpleNamespace(state_dir=self.sd, c={"instances": {"movies": {}, "tv": {}}})
        self.at = START
        p = mock.patch.object(T, "now", lambda: self.at)
        p.start()
        self.addCleanup(p.stop)

    def check(self, days=7, **libs):
        """one storage check: the list, then its copy"""
        self.at += datetime.timedelta(days=days)
        T.write_storage_files(self.model, [{"lib": n, "title": TITLE} for n in libs], libs)
        return T.keep_storage_copy(self.model, libs)

    def names(self, kept=None):
        return [c["name"] for c in T.storage_copies(self.sd) if kept is None or c["kept"] is kept]

    def path(self, *p):
        return os.path.join(self.sd, T.STORAGE_COPIES_DIR, *p)

    def test_a_copy_is_the_list_itself(self):
        self.check(movies=3)
        c, = T.storage_copies(self.sd)
        self.assertEqual((c["name"], c["at"], c["kept"]), ("file-list-20260111-071500.json.gz", "2026-01-11T07:15:00", False))
        with open(os.path.join(self.sd, T.STORAGE_FILES), "rb") as fh:
            data = fh.read()
        self.assertEqual(T.read_storage_copy(self.sd, c["name"]), data)
        self.assertEqual(c["size"], len(data))
        self.assertEqual(json.loads(gzip.decompress(data))["files"], [{"lib": "movies", "title": TITLE}])
        self.assertEqual(os.listdir(self.path()), [c["name"]])                       # no temporary file left

    def test_two_checks_on_one_day_or_in_one_second_keep_both(self):
        self.check(movies=3)
        self.check(days=0.1, movies=4)
        self.check(days=0, movies=5)
        self.assertEqual(len(self.names()), 3)
        self.assertEqual([T.storage_copy_libs(self.sd, n)["movies"] for n in self.names()], [5, 4, 3])

    def test_the_ninth_ordinary_copy_removes_the_oldest(self):
        for _ in range(8):
            self.check(movies=3)
        eight = self.names()
        self.assertEqual(len(eight), 8)
        self.check(movies=3)
        self.assertEqual(self.names()[1:], eight[:-1])

    def test_checks_again_in_one_week_push_out_no_other_week(self):
        for n in range(8):
            self.check(movies=100 + n)
        weeks = self.names()
        for i in range(20):
            self.check(days=0.2, movies=107)                # four days of them, over a Monday too
            self.assertLessEqual(set(weeks), set(self.names()), i)
            self.assertLessEqual(len(self.names()), 9)
        newest = self.names()[0]
        self.check(days=3, movies=107)                      # the next weekly check: the oldest week goes, and the extra one
        self.assertEqual(self.names()[1:], weeks[:-1])
        self.assertNotIn(newest, self.names())

    def test_checks_again_stay_while_there_is_room(self):
        self.check(movies=3)
        first = self.names()[0]
        for _ in range(7):
            self.check(days=0.1, movies=3)
        eight = self.names()
        self.assertEqual(len(eight), 8)
        self.check(days=0.1, movies=3)
        self.assertEqual(self.names()[1:], eight[:-2] + [first])                    # the oldest extra one went

    def test_a_copy_kept_for_good_still_counts_as_its_week(self):
        self.check(movies=100)
        self.check(days=4, movies=10)                       # the first is kept for good; this one is no week's
        extra, = self.names(kept=False)
        self.check(days=3, movies=10)
        sunday = self.names()[0]
        for _ in range(9):
            self.check(days=0.1, movies=10)
        self.assertNotIn(extra, self.names())
        self.assertIn(sunday, self.names())
        self.assertEqual((len(self.names(kept=False)), len(self.names(kept=True))), (8, 1))

    def test_twenty_lost_files_keep_the_copy_before_and_nineteen_do_not(self):
        self.check(movies=100)
        before = self.names()[0]
        self.assertEqual(self.check(movies=81), [])
        self.assertEqual(self.names(kept=True), [])
        before = self.names()[0]
        notes = self.check(movies=61)
        self.assertEqual(self.names(kept=True), [before.replace(".json.gz", "-kept.json.gz")])
        self.assertIn("movies has 20 fewer files", notes[0])
        self.assertEqual(self.check(movies=61), [])                                  # said and kept once
        for _ in range(20):
            self.check(movies=61)
        self.assertEqual(len(self.names(kept=True)), 1)
        self.assertEqual(len(self.names(kept=False)), 8)

    def test_an_unread_library_is_no_loss_and_its_last_copy_waits(self):
        self.check(movies=100, tv=50)
        full = self.names()[0]
        for _ in range(12):
            self.assertEqual(self.check(tv=50), [])
        self.assertIn(full, self.names(kept=False))
        self.assertEqual(len(self.names()), 9)
        self.check(movies=10, tv=50)                                                 # read again: now it is a loss
        self.assertEqual(self.names(kept=True), [full.replace(".json.gz", "-kept.json.gz")])

    def test_a_library_taken_out_of_the_config_is_no_loss(self):
        self.check(movies=100, tv=50)
        del self.model.c["instances"]["tv"]
        for _ in range(9):
            self.assertEqual(self.check(movies=100), [])
        self.assertEqual(self.names(kept=True), [])
        self.assertEqual(len(self.names()), 8)

    def test_at_most_twelve_are_kept_and_none_is_removed(self):
        for i in range(12):
            self.check(movies=100)
            self.check(movies=10)
        kept = self.names(kept=True)
        self.assertEqual(len(kept), 12)
        self.check(movies=100)
        notes = self.check(movies=10)
        self.assertIn("12 copies are kept for good already", notes[0])
        for _ in range(9):
            self.check(movies=10)
        self.assertEqual(self.names(kept=True), kept)

    def test_only_its_own_names_are_removed_and_never_through_a_link(self):
        os.mkdir(self.path())
        outside = os.path.join(self.sd, "outside.json.gz")
        for p in (outside, self.path("notes.txt"), self.path("file-list-20200101-000000.json.gz.bak"),
                  self.path("file-list-20200101-000000.json.gz\n"), self.path("file-list-20209901-000000.json.gz")):
            with open(p, "w") as fh:
                fh.write("x")
        os.symlink(outside, self.path("file-list-20200102-000000.json.gz"))
        there = set(os.listdir(self.path()))
        for _ in range(12):
            self.check(movies=3)
        self.assertLessEqual(there, set(os.listdir(self.path())))
        self.assertEqual(len(self.names()), 8)
        self.assertIsNone(T.read_storage_copy(self.sd, "file-list-20200102-000000.json.gz"))
        with open(outside) as fh:
            self.assertEqual(fh.read(), "x")

    def test_a_folder_that_is_a_link_is_refused(self):
        with tempfile.TemporaryDirectory() as other:
            for i in range(9):
                with open(os.path.join(other, f"file-list-2020010{i + 1}-000000.json.gz"), "w"):
                    pass
            os.symlink(other, self.path())
            with self.assertRaises(OSError):
                self.check(movies=3)
            self.assertEqual(self.names(), [])
            self.assertEqual(len(os.listdir(other)), 9)

    def test_a_broken_copy_is_no_loss(self):
        self.check(movies=100)
        with open(self.path(self.names()[0]), "wb") as fh:
            fh.write(b"\x1f\x8bnot a gzip file")
        self.assertEqual(self.check(movies=1), [])
        with open(self.path(self.names()[0]), "r+b") as fh:                          # cut short by a full disk
            fh.truncate(30)
        self.assertEqual(self.check(movies=1), [])

    def test_a_library_name_with_quotes_is_read_back(self):
        odd = 'a", "files": [ ü'
        self.check(**{odd: 7})
        self.assertEqual(T.storage_copy_libs(self.sd, self.names()[0]), {odd: 7})

    def test_a_full_disk_leaves_the_older_copies_and_no_half_file(self):
        for _ in range(8):
            self.check(movies=100)
        eight = self.names()
        with mock.patch.object(T.os, "fsync", side_effect=OSError(errno.ENOSPC, "No space left on device")), \
                self.assertRaises(OSError):
            self.check(movies=100)
        self.assertEqual(self.names(), eight)
        self.assertEqual(sorted(os.listdir(self.path())), sorted(eight))

    def test_retention_never_touches_them(self):
        self.check(movies=100)
        self.check(movies=1)
        gone = S.retention_plan(self.sd, dict(S.RETENTION_DEFAULT, backups_keep=1),
                                START + datetime.timedelta(days=5000))
        self.assertEqual(gone, [])
        self.assertEqual(len(self.names()), 2)


class Audit(SA.StorageBase):
    """the weekly check makes them, and nothing about them can fail it"""

    def copies(self):
        return T.storage_copies(self.model.state_dir)

    def test_the_check_keeps_one_with_each_librarys_count(self):
        _, out, _ = self.audit()
        c, = self.copies()
        libs = T.storage_copy_libs(self.model.state_dir, c["name"])
        self.assertEqual(libs["radarr"], len(self.radarr.files))
        self.assertEqual(libs["sonarr"], len(self.sonarr.files))
        self.assertNotIn("dated copy", out)

    def test_a_library_that_is_not_read_is_left_out(self):
        self.audit()
        with mock.patch.object(self.radarr, "get", side_effect=RuntimeError("down")):
            _, out, _ = self.audit()
        self.assertNotIn("radarr", T.storage_copy_libs(self.model.state_dir, self.copies()[0]["name"]))
        self.assertFalse(any(c["kept"] for c in self.copies()), out)

    def test_an_error_there_never_fails_the_check(self):
        rc = self.audit()[0]
        for e in (OSError(errno.ENOSPC, "No space left on device"), ValueError("odd")):
            with mock.patch.object(T, "keep_storage_copy", side_effect=e):
                got, out, rep = self.audit()
            self.assertEqual(got, rc)
            self.assertIn("no dated copy of the file list kept", out)
            self.assertIn("STORAGE AUDIT:", out)
            self.assertTrue(rep["space"])
        self.assertEqual(len(self.copies()), 1)

    def test_a_check_of_some_libraries_makes_none(self):
        with redirect_stdout(io.StringIO()):
            self.run_cmd(T.cmd_storage_audit, only=["radarr"])
        self.assertIsNotNone(T.read_storage_files(self.model.state_dir))
        self.assertEqual(self.copies(), [])


class Page(VR.Base):
    def fill(self):
        model = types.SimpleNamespace(state_dir=self.svc.state_dir, c={"instances": {"movies": {}}})
        os.makedirs(self.svc.state_dir, exist_ok=True)
        for n in (100, 5):
            T.write_storage_files(model, [{"lib": "movies", "title": TITLE}], {"movies": n})
            T.keep_storage_copy(model, {"movies": n})
        return T.storage_copies(self.svc.state_dir)

    def test_the_download_is_for_the_owners_login_and_takes_only_names_from_the_list(self):
        self.go(token_for="post")                       # the pages are open, this download is not
        ck = self.set_password()
        vck = self.viewer_login(ck)
        new, old = self.fill()
        for c in (new, old):
            url = S.STORAGE_COPY_PATH + "?name=" + c["name"]
            code, body, h = self.req("GET", url, ck)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(gzip.decompress(body))["files"][0]["title"], TITLE)
            self.assertIn(f'filename="optimizearr-{c["name"]}"', h["Content-Disposition"])
            self.assertEqual(self.req("GET", url)[0], 401)
            code, body, _ = self.req("GET", url, vck)
            self.assertEqual(code, 403)
            self.assertNotIn(b"\x1f\x8b", body)
        with open(os.path.join(self.svc.state_dir, "other.json.gz"), "w") as fh:
            fh.write("x")
        for bad in ("", "?name=", "?name=..%2Fother.json.gz", "?name=..%2Fstorage-files.json.gz", "?name=other.json.gz",
                    "?name=file-list-20200101-000000.json.gz", "?name=" + old["name"] + "%0A",
                    "?name=.%2F" + old["name"]):
            self.assertEqual(self.req("GET", S.STORAGE_COPY_PATH + bad, ck)[0], 404, bad)

    def test_space_hogs_lists_them(self):
        self.go()
        self.assertNotIn("file-list-copies", self.req("GET", "/storage?view=hogs")[1].decode())
        new, _old = self.fill()
        page = self.req("GET", "/storage?view=hogs")[1].decode()
        self.assertIn(f"/storage/copy?name={new['name']}", page)
        self.assertNotIn("file-list-copies", self.req("GET", "/storage?view=copies")[1].decode())

    def test_the_list(self):
        self.go()
        self.assertEqual(S.storage_copies_html([]), "")
        copies = self.fill()
        h = S.storage_copies_html(copies)
        self.assertEqual(re.findall(r"href='([^']+)'", h), [
            f"/storage/copy?name={c['name']}" + v for c in copies for v in ("", "&amp;view=gone")])
        self.assertEqual(h.count("kept for good: files were gone after it"), 1)
        self.assertIn("2 copies, 1 kept for good", h)
        self.assertIn("<td>1 KB</td>", h)
        self.assertEqual(S.storage_copy_size(1949000), "1.9 MB")
        for no in ("<form", "<button", "<input"):
            self.assertNotIn(no, h)

    def test_the_support_bundle_has_none(self):
        self.go()
        copies = self.fill()
        for titles in (False, True):
            with zipfile.ZipFile(io.BytesIO(self.svc.support_bundle(titles)[1])) as z:
                for n in z.namelist():
                    self.assertNotIn("file-list-", n)
                    self.assertNotIn(TITLE.encode(), z.read(n), n)
                    self.assertNotIn(copies[0]["name"].encode(), z.read(n), n)


def movie(item, tmdb=None, title=None, file=None, gb=5, lib="movies"):
    return {"lib": lib, "app": "radarr", "item": item, "tmdb": tmdb, "title": title or f"Movie {item}", "year": 2001, "season": None,
            "file": file or item, "size": gb * 10 ** 9, "path": f"/m/{title or item}.mkv"}


def episode(item, season, name, tvdb=None, gb=1, lib="tv"):
    return {"lib": lib, "app": "sonarr", "item": item, "tvdb": tvdb or 9000 + item, "title": f"Show {item}", "year": 2002, "season": season,
            "file": 1, "size": gb * 10 ** 9, "path": f"/t/Show {item}/{name}.mkv"}


def listing(files, *libs, at="2026-01-04T07:15:00"):
    return {"at": at, "files": files, "libs": {n: sum(f["lib"] == n for f in files) for n in libs or {f["lib"] for f in files}}}


def gone(then, now, *libs):
    """[(title, season, then, now)] and the whole answer"""
    d = T.storage_gone(listing(then, *libs), listing(now, *libs))
    return [(r["title"], r["season"], r["then"], r["now"]) for r in d["rows"]], d


class GoneSince(unittest.TestCase):
    """1.2.7 (I4-2): which titles and seasons have fewer files than an older list"""

    def test_exactly_the_gone_ones_among_many_replaced(self):
        then = [movie(n, 100 + n) for n in range(1, 3001)]
        now = [dict(m, file=m["file"] + (9000 if m["item"] <= 1200 else 0), size=1) for m in then if m["item"] <= 2880]
        rows, d = gone(then, now)
        self.assertEqual(sorted(r[0] for r in rows), sorted(f"Movie {n}" for n in range(2881, 3001)))
        self.assertEqual(d["libs"], {"movies": [120, 120]})

    def test_one_season_of_a_show(self):
        then = [episode(1, s, f"S0{s}E0{e}") for s in (0, 1, 2) for e in range(1, 7)] + [episode(2, 1, "S01E01")]
        now = [r for r in then if r["season"] != 1 or r["item"] == 2 or r["path"].endswith(("E05.mkv", "E06.mkv"))]
        rows, d = gone(then, now)
        self.assertEqual(rows, [("Show 1", 1, 6, 2)])
        self.assertEqual((d["libs"], d["rows"][0]["size_then"], d["rows"][0]["size_now"]), ({"tv": [4, 1]}, 6 * 10 ** 9, 2 * 10 ** 9))

    def test_two_episodes_in_one_file(self):
        two, one = [episode(1, 1, "S01E01"), episode(1, 1, "S01E02")], [episode(1, 1, "S01E01-E02")]
        self.assertEqual(gone(two, one)[0], [])                              # nothing is lost
        self.assertEqual(gone(one, two)[0], [])
        self.assertEqual(gone(two, [episode(1, 1, "S01E01")])[0], [("Show 1", 1, 2, 1)])
        self.assertEqual(gone(one, [])[0], [])                               # no library in the current list
        self.assertEqual(gone(one, [], "tv")[0], [("Show 1", 1, 1, 0)])
        self.assertEqual(gone([episode(1, 1, "x"), episode(1, 1, "y")], one)[0], [("Show 1", 1, 2, 1)])     # names that say nothing

    def test_a_library_that_was_not_read_is_never_gone(self):
        a, b = [movie(1), episode(1, 1, "S01E01")], [movie(1)]
        d = gone(a, b)[1]
        self.assertEqual((d["rows"], d["not_now"], d["not_then"], list(d["libs"])), ([], ["tv"], [], ["movies"]))
        d = gone(b, a)[1]
        self.assertEqual((d["rows"], d["not_now"], d["not_then"]), ([], [], ["tv"]))
        old = dict(listing(b), libs=None)                                    # a current list from an older check names none
        self.assertEqual(T.storage_gone(listing(a), old)["not_now"], ["tv"])

    def test_a_list_that_was_cut_short_is_not_compared(self):
        d = T.storage_gone(listing([movie(1), movie(2)]), dict(listing([movie(1)]), libs={"movies": 2}))
        self.assertEqual((d["rows"], d["part"], d["libs"]), ([], ["movies"], {}))

    def test_an_app_that_was_built_new(self):
        then = [movie(1, 11, "A"), movie(2, 12, "B"), movie(3, 13, "C"), movie(4, None, "D")]
        now = [movie(1, 12, "B"), movie(2, 11, "A"), movie(4, None, "E")]    # other ids, C and D are gone
        self.assertEqual(sorted(r[0] for r in gone(then, now)[0]), ["C", "D"])
        self.assertEqual(gone([movie(1, 11, "A")], [movie(1, 99, "A")])[0], [])       # one title, its TMDB id put right
        self.assertEqual(gone([movie(1, 11, "A")], [movie(1, 11, "A: The Film")])[0], [])       # renamed: found by its TMDB id

    def test_a_file_the_check_did_not_find_is_not_there(self):
        """1.3.2 (gone-6): Radarr still lists it, and the storage check looked for it and didn't find it"""
        lost = dict(movie(1), gone="gone")
        rows, d = gone([movie(1), movie(2)], [lost, movie(2)])
        self.assertEqual((rows, d["libs"], d["missing"], d["part"]), ([("Movie 1", None, 1, 0)], {"movies": [1, 1]}, {"movies": 1}, []))
        self.assertEqual(d["rows"][0]["size_now"], 0)
        self.assertEqual(gone([lost], [lost])[0], [])                        # not there then either: nothing is lost since
        self.assertEqual(gone([lost], [movie(1)])[0], [])
        for unsure in ("unread", "cut", "alike", "half", True, ["gone"]):    # it couldn't judge these
            rows, d = gone([movie(1)], [dict(movie(1), gone=unsure)])
            self.assertEqual((rows, d["missing"]), ([], {}))

    def test_an_episode_file_that_was_not_found_holds_no_episode(self):
        two = [episode(1, 1, "S01E01"), episode(1, 1, "S01E02")]
        self.assertEqual(gone(two, [dict(episode(1, 1, "S01E01-E02"), gone="gone")])[0], [("Show 1", 1, 2, 0)])

    def test_a_size_no_file_can_have_adds_nothing(self):
        """1.3.2 (gone-7): only a hand edit writes one; the page stopped with an error"""
        for bad in (10 ** 400, float("inf"), float("nan"), -5, "x", None):
            d = gone([dict(movie(1), size=bad), movie(2)], [], "movies")[1]
            self.assertEqual(sorted(r["size_then"] for r in d["rows"]), [0, 5 * 10 ** 9])

    def test_the_largest_loss_first(self):
        then = [movie(1, gb=9), movie(2, gb=50)] + [episode(1, 1, f"S01E0{n}") for n in (1, 2, 3)]
        self.assertEqual([r[0] for r in gone(then, [], "movies", "tv")[0]], ["Show 1", "Movie 2", "Movie 1"])


class GonePage(VR.Base):
    def lists(self, then, now, libs=("movies",)):
        sd = self.svc.state_dir
        os.makedirs(sd, exist_ok=True)
        model = types.SimpleNamespace(state_dir=sd, c={"instances": {"movies": {}, "tv": {}}})
        S.STORAGE_GONE_LAST.clear()
        for k, rows in enumerate((then, now)):
            with mock.patch.object(T, "now", lambda k=k: START + datetime.timedelta(days=7 * k)):
                T.write_storage_files(model, rows, listing(rows, *libs)["libs"])
                T.keep_storage_copy(model, listing(rows, *libs)["libs"])
        return sorted(T.storage_copies(sd), key=lambda c: c["at"])

    def ask(self, name, ck=None, **q):
        return self.req("GET", S.page_url(S.STORAGE_COPY_PATH, name=name, view="gone", **q), ck)

    def test_only_the_owners_login(self):
        self.go(token_for="post")
        ck = self.set_password()
        vck = self.viewer_login(ck)
        old, _new = self.lists([movie(1, title=TITLE)], [])
        for q in ({}, {"fmt": "csv"}, {"fmt": "json"}):
            code, body, _ = self.ask(old["name"], ck, **q)
            self.assertEqual((code, TITLE.encode() in body), (200, True))
            for who, want in ((None, 401), (vck, 403)):
                code, body, _ = self.ask(old["name"], who, **q)
                self.assertEqual((code, TITLE.encode() in body), (want, False))
        for bad in ("", "../storage-files.json.gz", "file-list-20200101-000000.json.gz"):
            self.assertEqual(self.ask(bad, ck)[0], 404)

    def page(self, name, **q):
        with mock.patch.object(S, "page", lambda title, body, **kw: body):
            return S.render_storage_gone(next(c for c in T.storage_copies(self.svc.state_dir) if c["name"] == name),
                                         S.storage_gone_read(self.svc.state_dir, name), q)

    def test_the_page(self):
        self.go()
        old, new = self.lists([movie(n, gb=n) for n in range(1, 121)] + [episode(1, 0, "S00E01")], [movie(1)], ("movies", "tv"))
        h = self.page(old["name"])
        self.assertIn("<b>movies</b>: 119 titles have fewer files, 119 in all. Files added elsewhere aren't counted.", h)
        self.assertIn("<b>tv</b>: 1 title has fewer files, 1 in all.", h)
        self.assertEqual(h.count("<tr><td>"), 50)
        self.assertLess(h.index("Movie 120 "), h.index("Movie 119 "))
        self.assertIn("page=3", h)
        last = self.page(old["name"], page="99")
        self.assertEqual(last.count("<tr><td>"), 20)
        self.assertIn("Specials", last)
        for no in ("<form", "<button", "<input"):
            self.assertNotIn(no, h)
        self.assertIn("renamed when the list has no TMDB or TVDB id for it, or episodes moved to another season, look the same as lost ones", h)
        self.assertIn("This copy is the current list itself", self.page(new["name"]))

    def test_what_was_not_compared_is_said(self):
        self.go()
        old, _ = self.lists([movie(1), movie(2)], [movie(1), movie(2)])
        self.assertIn("No title has fewer files in movies.", self.page(old["name"]))
        c = {"at": "2026-01-04T07:15:00", "name": "x"}
        h = S.render_storage_gone(c, {"rows": [], "libs": {}, "not_now": ["tv"], "not_then": ["kids"], "part": ["big"], "now_at": "2026-01-11T07:15:00"}, {})
        for w in ("tv (not read for the current list", "kids (not read on 2026-01-04", "big (too large for the list"):
            self.assertIn(w, h)
        self.assertNotIn("fewer files", h)

    def test_files_the_check_did_not_find_are_said(self):
        """1.3.2 (gone-6), from the files on the disk: the mark is read from the list, also by the page's own copy of it"""
        self.go()
        old, _ = self.lists([movie(1), movie(2)], [dict(movie(1), gone="gone"), movie(2)])
        for held in (None, self.svc.storage_files):
            S.STORAGE_GONE_LAST.clear()
            self.assertEqual(S.storage_gone_read(self.svc.state_dir, old["name"], held)["libs"], {"movies": [1, 1]})
        h = self.page(old["name"])
        self.assertIn("<b>Counted as not there:</b> 1 file of movies that Radarr or Sonarr still lists, but the storage check didn't find", h)
        self.assertIn("a double episode that was split in two, can hide a lost one", h)
        self.assertNotIn("Counted as not there", S.render_storage_gone({"at": "2026-01-04T07:15:00", "name": "x"}, dict(
            T.storage_gone(listing([movie(1)]), listing([movie(1)])), now_at="2026-01-11T07:15:00"), {}))

    def test_episodes_filed_in_another_season_are_not_called_fewer_files_of_the_library(self):
        """1.2.7 (gone-2): 24 files before and 24 after; it said "tv has 12 fewer files" """
        self.go()
        old, _ = self.lists([episode(1, 1, f"S01E{n:02d}") for n in range(1, 25)],
                            [episode(1, 1 if n < 13 else 2, f"S0{1 if n < 13 else 2}E{n:02d}") for n in range(1, 25)], ("tv",))
        h = self.page(old["name"])
        self.assertIn("<b>tv</b>: 1 title has fewer files, 12 in all. Files added elsewhere aren't counted.", h)
        self.assertIn("or episodes moved to another season, look the same as lost ones", h)

    def test_a_copy_or_a_list_that_cannot_be_used(self):
        self.go()
        old, new = self.lists([movie(1)], [])
        sd = self.svc.state_dir
        at = os.path.join(sd, T.STORAGE_COPIES_DIR, old["name"])
        with open(at, "rb") as fh:
            data = fh.read()
        for bad in (data[:40], b"x", b"", gzip.compress(b"[]"), gzip.compress(b'{"files": 1}'), gzip.compress(b"[" * 200000)):
            with open(at, "wb") as fh:
                fh.write(bad)
            self.assertIn("can't be read", S.storage_gone_read(sd, old["name"])["why"])
            self.assertEqual(self.ask(old["name"], fmt="csv")[0], 409)
        with open(at, "wb") as fh:
            fh.write(data)
        self.assertTrue(S.storage_gone_read(sd, old["name"])["rows"])          # a failed read isn't kept
        with open(os.path.join(sd, T.STORAGE_FILES), "rb") as fh:
            now_ = fh.read()
        S.STORAGE_GONE_LAST.clear()
        with open(os.path.join(sd, T.STORAGE_FILES), "wb") as fh:
            fh.write(gzip.compress(b"[" * 200000))                             # 1.3.2 (gone-7): so deep that the reader gives up
        self.assertIn("current file list can't be read", S.storage_gone_read(sd, old["name"])["why"])
        self.assertEqual(self.ask(old["name"])[0], 200)
        with open(os.path.join(sd, T.STORAGE_FILES), "wb") as fh:
            fh.write(now_)
        self.assertTrue(S.storage_gone_read(sd, old["name"])["rows"])
        with mock.patch.object(T, "read_storage_files", side_effect=AssertionError("read again")):
            self.assertTrue(S.storage_gone_read(sd, old["name"])["rows"])      # the last answer is
        with mock.patch.object(T, "now", lambda: START - datetime.timedelta(days=9)):
            T.write_storage_files(types.SimpleNamespace(state_dir=sd), [], {"movies": 0})
        self.assertIn("older than this copy", S.storage_gone_read(sd, old["name"])["why"])
        os.remove(os.path.join(sd, T.STORAGE_FILES))
        self.assertIn("no current file list", S.storage_gone_read(sd, old["name"])["why"])

    def test_a_second_comparison_waits_a_few_seconds_only(self):
        self.go()
        old, _new = self.lists([movie(1)], [])
        with mock.patch.object(S, "STORAGE_GONE_WAIT", 0.05), S.STORAGE_GONE_LOCK:
            self.assertEqual(S.storage_gone_read(self.svc.state_dir, old["name"])["why"],
                             "A comparison is running. Try again in a minute.")
            self.assertEqual(self.ask(old["name"], fmt="csv")[0], 409)
        self.assertLessEqual(S.STORAGE_GONE_WAIT, 10)
        self.assertTrue(S.storage_gone_read(self.svc.state_dir, old["name"])["rows"])      # and the lock is free again after each
        self.assertTrue(S.STORAGE_GONE_LOCK.acquire(timeout=0))
        S.STORAGE_GONE_LOCK.release()

    def test_a_list_that_could_not_be_read_once_is_read_again(self):
        """1.2.11 (saved-3)"""
        self.go()
        self.lists([movie(1)], [movie(1)])
        self.svc._storage_files_cache = None
        with mock.patch.object(T, "read_storage_files", return_value=None):
            self.assertIsNone(self.svc.storage_files())
        got = self.svc.storage_files()
        self.assertEqual(len(got["files"]), 1)
        self.assertIs(self.svc.storage_files(), got)                                 # a good read is kept

    def test_the_comparison_never_holds_a_whole_list_twice(self):
        """1.2.8 (gone-1): the lists are read with only the fields it needs, and the Storage page's own list is used while it is held"""
        self.go()
        old, _ = self.lists([episode(1, 1, "S01E01"), episode(1, 1, "S01E02"), dict(movie(1), codec="x265")],
                            [episode(1, 1, "S01E01-E02")], ("movies", "tv"))
        sd = self.svc.state_dir
        rows = T.storage_copy_files(sd, old["name"])["files"]
        self.assertEqual({k for r in rows for k in r} - set(T.STORAGE_GONE_KEEP), {"path"})
        self.assertEqual({r["path"] for r in rows if r["lib"] == "tv"}, {"S01E01.mkv", "S01E02.mkv"})
        self.assertIs(rows[0]["title"], rows[1]["title"])
        want = S.storage_gone_read(sd, old["name"])
        self.assertEqual((want["libs"], len(want["rows"])), ({"movies": [1, 1], "tv": [0, 0]}, 1))
        self.assertIsNone(self.svc.storage_files_held())
        S.STORAGE_GONE_LAST.clear()
        self.svc.storage_files()
        with mock.patch.object(T, "read_storage_files", side_effect=AssertionError("read again")):
            self.assertEqual(self.ask(old["name"])[0], 200)
        self.assertEqual(S.STORAGE_GONE_LAST["got"], want)
        with mock.patch.object(T, "now", lambda: START + datetime.timedelta(days=30)):
            T.write_storage_files(types.SimpleNamespace(state_dir=sd), [], {"movies": 0, "tv": 0})
        self.assertIsNone(self.svc.storage_files_held())                     # the file changed: the held list is an old one

    def test_the_csv_runs_no_formula_and_the_page_is_escaped(self):
        self.go()
        old, _ = self.lists([movie(1, title="=HYPERLINK(1)"), movie(2, title="<img src=x>")], [])
        body = self.ask(old["name"], fmt="csv")[1].decode()
        self.assertTrue(body.startswith("library,title,year,season,files_then,files_now,bytes_then,bytes_now\r\n"))
        self.assertIn("movies,'=HYPERLINK(1),2001,,1,0,5000000000,0", body)
        self.assertNotIn("<img", self.page(old["name"]))


if __name__ == "__main__":
    unittest.main()
