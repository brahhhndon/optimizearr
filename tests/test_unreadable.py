"""1.2.6: a folder that can't be read is never taken for an empty one: the two removals of queue cleaning that look at the
disk (C: it never got a byte, D: below the limit), the torrent check, the storage check and the Quarantine page.
Run: python3 -m unittest tests.test_unreadable"""
import errno, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_left_behind as LB  # noqa: E402
import test_qbit_queue as Q  # noqa: E402

ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


class Breaks:
    """folders that can't be read, each way a disk does it"""

    def close(self, p, mode):
        """mode: 0 can't be opened at all; 0o444 its names can be listed, nothing in it can be looked at; 0o111 the other
        way round"""
        if ROOT:
            self.skipTest("root reads everything")
        was = os.stat(p).st_mode & 0o777
        os.chmod(p, mode)
        self.addCleanup(lambda: os.path.isdir(p) and os.chmod(p, was))
        return lambda: os.chmod(p, was)

    def breaks_halfway(self, folder, after=1):
        """the disk fails while this folder is listed, after so many names"""
        real, me = os.scandir, os.path.normpath(folder)

        class Half:
            def __init__(self, it):
                self.it, self.n = it, 0

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.it.close()

            def __iter__(self):
                return self

            def __next__(self):
                if self.n >= after:
                    raise OSError(errno.EIO, "Input/output error", me)
                self.n += 1
                return next(self.it)

            def close(self):
                self.it.close()

        def scandir(p="."):
            it = real(p)
            return Half(it) if isinstance(p, str) and os.path.normpath(p) == me else it
        return mock.patch.object(os, "scandir", scandir)


class NeverGotAByte(Breaks, LB.Folders):
    """C: nothing by its name on the disk"""
    proof, stays = LB.NeverGotAByte.proof, LB.NeverGotAByte.stays

    def setUp(self):
        super().setUp()
        self.proof()
        self.add()
        self.assertEqual(self.ask(), ("", "empty"))

    def test_a_folder_it_could_be_in(self):
        self.file("incomplete/Half.mkv.!qB")
        for d in ("movies", "incomplete"):
            for mode in (0, 0o444, 0o111):
                back = self.close(os.path.join(self.t, d), mode)
                self.assertIsNone(self.ask()[1], (d, oct(mode)))
                back()
        self.assertEqual(self.ask()[1], "empty")

    def test_a_subfolder_of_its_own_or_of_another(self):
        other = os.path.dirname(self.file("movies/Other/Sub/x.mkv"))
        for mode in (0, 0o444):
            for p in (other, os.path.dirname(other)):
                back = self.close(p, mode)
                self.assertIsNone(self.ask()[1], (p, oct(mode)))
                back()
        own = os.path.dirname(self.file("incomplete/Film.mkv/x.mkv"))
        self.close(own, 0)
        self.assertIsNone(self.ask()[1])

    def test_a_read_error_halfway(self):
        self.file("movies/Other/a.mkv")
        self.file("movies/Other/b.mkv")
        for d in ("movies", "movies/Other"):
            with self.breaks_halfway(os.path.join(self.t, d)):
                self.assertIsNone(self.ask()[1], d)

    def test_a_mount_that_is_gone(self):
        import shutil
        gone = os.path.join(self.t, "incomplete")
        self.add("e2", name="Half.mkv", progress=0.5, completed=5, downloaded=5)
        half = self.file("incomplete/Half.mkv.!qB")
        self.assertEqual(self.ask(), ("", "empty"))
        os.remove(half)                                       # its mount is gone, and the bare folder under it is left
        self.stays()
        self.torrents["e2"].update(progress=0, completed=0, downloaded=0)       # never got a byte either: it proves nothing
        self.assertEqual(self.ask(), ("", "empty"))
        os.rmdir(gone)
        self.stays()
        os.makedirs(gone)
        shutil.rmtree(os.path.join(self.t, "movies"))
        os.makedirs(os.path.join(self.t, "movies"))
        self.stays()


class UnfinishedFolder(Breaks, LB.Folders):
    """D: a season's folder below the limit"""

    def setUp(self):
        super().setUp()
        self.own = os.path.dirname(self.file("incomplete/Show/Sub/a.mkv.!qB"))
        self.file("incomplete/Show/b.mkv.!qB")
        self.other = os.path.dirname(self.file("movies/Other/Sub/x.mkv"))
        self.add(name="Show", progress=0.2, completed=5, downloaded=5)
        self.assertEqual(self.ask(limit=50), ("", "unfinished"))

    def ask(self, limit=0):
        s, clean = self.snap(), {"limit": limit}
        why = T.torrent_keep_reason("I", s["torrents"]["e1"], s, {"private_indexers": {}, "queue_owners": {}}, dict, clean=clean)
        return why, clean.get("exception")

    def kept(self, *what):
        why, used = self.ask(limit=50)
        self.assertNotEqual(why, "", what)
        self.assertIsNone(used, what)

    def test_its_own_and_every_other_folder(self):
        for p in (self.own, os.path.dirname(self.own), self.other, os.path.dirname(self.other),
                  os.path.join(self.t, "incomplete"), os.path.join(self.t, "movies")):
            for mode in (0, 0o444):
                back = self.close(p, mode)
                self.kept(p, oct(mode))
                back()
        self.assertEqual(self.ask(limit=50), ("", "unfinished"))

    def test_a_second_link_that_cannot_be_looked_at(self):
        """a file of it is somebody else's too: with its names readable and their details not, it looked like no file"""
        os.link(os.path.join(self.own, "a.mkv.!qB"), os.path.join(self.other, "theirs.mkv"))
        self.kept("linked")
        for p in (self.own, self.other):
            back = self.close(p, 0o444)
            self.kept(p)
            back()

    def test_a_read_error_halfway(self):
        for p in (self.own, os.path.dirname(self.own), self.other, os.path.join(self.t, "movies")):
            with self.breaks_halfway(p, 0):
                self.kept(p)

    def test_a_file_gone_since_it_was_listed_is_no_error(self):
        real = os.lstat

        def lstat(p, **kw):
            if str(p).endswith("x.mkv"):
                raise FileNotFoundError(errno.ENOENT, "gone", p)
            return real(p, **kw)
        with mock.patch.object(os, "lstat", lstat):
            self.assertEqual(self.ask(limit=50), ("", "unfinished"))

    def test_a_mount_that_is_gone(self):
        for d in ("incomplete", "movies"):
            p = os.path.join(self.t, d)
            os.rename(p, p + ".away")
            self.kept(d)
            os.rename(p + ".away", p)


if __name__ == "__main__":
    unittest.main()
