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
        self.assertEqual(re.findall(r"href='([^']+)'", h), [f"/storage/copy?name={c['name']}" for c in copies])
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


if __name__ == "__main__":
    unittest.main()
