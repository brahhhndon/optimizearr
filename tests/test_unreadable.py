"""1.2.6: a folder that can't be read is never taken for an empty one: the two removals of queue cleaning that look at the
disk (C: it never got a byte, D: below the limit), the torrent check, the storage check and the Quarantine page.
Run: python3 -m unittest tests.test_unreadable"""
import contextlib, datetime, errno, io, json, os, shutil, sys, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_dl_clients as DC  # noqa: E402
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
        gone = os.path.join(self.t, "incomplete")
        self.add("e2", name="Half.mkv", progress=0.5, completed=5, downloaded=5)
        half = self.file("incomplete/Half.mkv.!qB")
        self.assertEqual(self.ask(), ("", "empty"))
        os.remove(half)                                       # its mount is gone, and the bare folder under it is left
        self.stays()
        self.torrents["e2"].update(progress=0, completed=0, downloaded=0)       # never got a byte either: it proves nothing
        self.assertEqual(self.ask(), ("", "empty"))
        self.only_its_own_word()
        os.rmdir(gone)
        self.stays()
        os.makedirs(gone)
        shutil.rmtree(os.path.join(self.t, "movies"))
        os.makedirs(os.path.join(self.t, "movies"))
        self.stays()


    def only_its_own_word(self):
        """no other torrent has data in that folder, so an empty one and the bare folder of a gone mount look the same: then
        only qBittorrent's word is left. It must say 0 bytes over its whole life, and be neither checking nor waiting for a
        check"""
        t = self.torrents["e1"]
        for k in ("downloaded", "uploaded", "completed", "progress"):
            for v in (1, None):
                with mock.patch.dict(t, {k: v}):
                    self.assertIsNone(self.ask()[1], (k, v))
        for state in ("checkingDL", "checkingUP", "checkingResumeData", "queuedForChecking", "allocating", "moving", "error",
                      "missingFiles", "unknown", "", None):
            with mock.patch.dict(t, {"state": state}):
                self.assertIsNone(self.ask()[1], state)
        self.assertEqual(self.ask(), ("", "empty"))


class _Callers(Breaks, DC._Folders):
    """a torrent with one file and another one, asked as Remove…, Undo this search run, the category move and the buttons do"""

    def setUp(self):
        super().setUp()
        self.t = os.path.join(self.root, "t")
        for d in ("movies/Film", "other/Theirs"):
            os.makedirs(os.path.join(self.t, d))
        self.mine = os.path.join(self.t, "movies/Film/a.mkv")
        with open(self.mine, "w") as fh:
            fh.write("x")
        self.torrents["f1"] = Q.torrent("f1", private=False, auto_tmm=False, name="Film", save_path="/data/movies",
                                        content_path="/data/movies/Film")
        self.torrents["o1"] = Q.torrent("o1", private=False, name="Theirs", save_path="/data/other",
                                        content_path="/data/other/Theirs")
        self.lib = {"roots": set(), "files": set(), "why": ""}

    def every(self):
        """{who asks: why the files stay, "" when they may go}"""
        s, t = self.snap(), self.torrents["f1"]
        q = {"protocol": "torrent", "downloadId": "F1", "downloadClient": "qBittorrent"}
        with mock.patch.object(T, "qbit_snapshot", lambda *a, **k: self.snap()), \
                mock.patch.object(T, "wrong_client_reason", lambda *a, **k: ""), \
                mock.patch.object(T, "queue_id_owners", lambda *a, **k: {}):
            remove = T.queue_remove_keep(None, {}, q, "I")
            undo = T.queue_remove_keep(None, {}, q, "I", partial=False)
        with mock.patch.object(T, "qbit_library_refusal", lambda *a: ""):
            button = T.qbit_files_ok(t, s, None)
        return {"remove": remove[1], "undo": undo[1], "category": T.category_move_block(t, s, "done"), "button": button[1]}

    def all_keep(self, words):
        for who, why in self.every().items():
            self.assertIn(words, why, who)


class EveryOtherCaller(_Callers):
    """the released versions had it too: a folder whose names can be listed and whose files can't be looked at"""
    LISTED = 0o444

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.t, "other/Theirs/own.mkv"), "w") as fh:
            fh.write("its own")
        self.torrents["o1"].update(size=7, amount_left=0)          # 1.2.8: all it has is here, so its file list isn't asked for

    def test_alone_it_may_go(self):
        self.assertEqual(set(self.every().values()), {""})

    def test_a_second_link_in_a_folder_only_listed(self):
        os.link(self.mine, os.path.join(self.t, "other/Theirs/b.mkv"))
        self.all_keep("cross-seeded")
        back = self.close(os.path.join(self.t, "other/Theirs"), self.LISTED)
        self.all_keep("could not be read")
        back()

    def test_a_symlink_to_it_there(self):
        """the other torrent would lose its data: a symlink is no link of its own"""
        os.symlink(self.mine, os.path.join(self.t, "other/Theirs/b.mkv"))
        self.all_keep("cross-seeded")
        self.close(os.path.join(self.t, "other/Theirs"), self.LISTED)
        self.all_keep("could not be read")

    def test_a_torrent_under_a_usenet_folder(self):
        """that folder is walked on its own: a symlink there to this file, in a folder that is closed or only listed"""
        d = os.path.join(self.t, "usenet/complete/Theirs")
        os.makedirs(d)
        os.symlink(self.mine, os.path.join(d, "b.mkv"))
        self.torrents["o1"].update(save_path="/data/usenet/complete", content_path="/data/usenet/complete/Theirs")
        self.all_keep("cross-seeded: symlinked from")
        for p in (d, os.path.dirname(d)):
            for mode in (0, self.LISTED):
                back = self.close(p, mode)
                self.all_keep("could not be read")
                back()
        os.remove(os.path.join(d, "b.mkv"))
        with open(os.path.join(d, "own.mkv"), "w") as fh:
            fh.write("its own")
        self.assertEqual(set(self.every().values()), {""})

    def test_its_own_folder_only_listed(self):
        os.link(self.mine, os.path.join(self.t, "other/Theirs/b.mkv"))
        self.close(os.path.join(self.t, "movies/Film"), self.LISTED)
        for who, why in self.every().items():
            self.assertNotEqual(why, "", who)
        self.assertIsNone(T._payload_files(os.path.join(self.t, "movies/Film")))       # by itself too, whatever the folders' walk says


class GoneMount(_Callers):
    """1.2.7: the files of another torrent are missing here, as when their mount is gone; it may use this one's files through
    a symlink that nobody sees then"""
    MISSING = "the files of Theirs are missing here"

    def setUp(self):
        super().setUp()
        self.lists = {"o1": [{"name": "Theirs/b.mkv", "size": 1}], "f1": [{"name": "Film/a.mkv", "size": 1}]}
        self.qb = Q.FakeQb(files=self.lists)
        self.torrents["o1"]["progress"] = self.torrents["f1"]["progress"] = 1
        self.where, self.memory = os.path.join(self.t, "other"), os.path.join(self.root, "sizes.json")
        os.symlink(self.mine, os.path.join(self.where, "Theirs/b.mkv"))
        self.all_keep("cross-seeded: symlinked from")

    def snap(self):
        return dict(super().snap(), client=self.qb, away_sizes=lambda: self.memory)

    def gone(self):
        shutil.rmtree(self.where)
        os.makedirs(self.where)

    def goes(self):
        self.assertEqual(set(self.every().values()), {""})

    def forget(self):
        if os.path.exists(self.memory):
            os.remove(self.memory)

    def asked(self):
        got = [c[1]["hash"] for c in self.qb.calls if c[0] == "torrents/files"]
        self.qb.calls.clear()
        return got

    def many(self, n=400, size=1000):
        """as many torrents whose files were cleaned up while they stayed in the client"""
        for i in range(n):
            self.torrents[f"g{i}"] = Q.torrent(f"g{i}", private=False, name=f"Gone {i}", save_path="/data/other", progress=1,
                                               content_path=f"/data/other/Gone {i}")
            self.lists[f"g{i}"] = [{"name": f"Gone {i}/x.mkv", "size": size + i}]

    def test_its_files_are_missing(self):
        self.gone()
        self.all_keep(self.MISSING)
        os.makedirs(os.path.join(self.where, "Theirs/Sub"))              # its own folder is left, with no file in it
        self.all_keep(self.MISSING)
        open(os.path.join(self.where, "Theirs/.DS_Store"), "w").close()
        self.all_keep(self.MISSING)
        shutil.rmtree(self.where)                                        # not even the folder
        self.all_keep("is not readable here")

    def test_the_bare_mount_point_is_not_quite_empty(self):
        self.gone()
        open(os.path.join(self.where, ".DS_Store"), "w").close()
        self.all_keep(self.MISSING)
        os.makedirs(os.path.join(self.where, "tv"))
        self.all_keep(self.MISSING)
        with open(os.path.join(self.where, "new.mkv"), "w") as fh:       # a download that came after the mount went
            fh.write("new")
        self.all_keep(self.MISSING)

    def test_a_link_that_leads_nowhere(self):
        """the torrent's own path is a symlink into the mount that is gone"""
        self.gone()
        os.symlink("/nowhere/at/all", os.path.join(self.where, "Theirs"))
        self.all_keep(self.MISSING)

    def test_one_that_is_not_complete(self):
        self.gone()
        for kw in ({"progress": 0.98}, {"progress": None}, {"progress": 0, "state": "missingFiles"}, {"progress": 0, "state": "error"},
                   {"progress": 0, "state": "stoppedDL"}, {"progress": 0, "state": "checkingUP"}, {"progress": 0.01, "state": "stalledDL"}):
            with mock.patch.dict(self.torrents["o1"], kw):
                self.all_keep(self.MISSING)

    def test_one_that_has_nothing_keeps_nothing(self):
        self.gone()
        for state in ("downloading", "stalledDL", "forcedDL", "queuedDL"):
            with mock.patch.dict(self.torrents["o1"], progress=0, state=state):
                self.goes()
        with mock.patch.dict(self.torrents["o1"], progress=None, has_metadata=False):
            self.goes()
        for state in ("metaDL", "forcedMetaDL"):                 # a magnet link, from a client that sends no has_metadata
            for progress in (0, None):
                with mock.patch.dict(self.torrents["o1"], progress=progress, state=state):
                    self.torrents["o1"].pop("has_metadata", None)
                    self.goes()
            with mock.patch.dict(self.torrents["o1"], progress=0.5, state=state):
                self.all_keep(self.MISSING)                      # it says both: not known to have nothing

    def test_one_that_started_over_at_nothing(self):
        """1.2.10: its client checked it while the disk was away. What it did before is still said"""
        self.gone()
        for state in ("downloading", "stalledDL", "forcedDL", "queuedDL"):
            for said in ({"uploaded": 9}, {"downloaded": 9}, {"seeding_time": 60}, {"completion_on": time.time() - 9999}):
                with mock.patch.dict(self.torrents["o1"], dict(said, progress=0, state=state)):
                    self.all_keep(self.MISSING)
        for said in ({"uploaded": 0}, {"downloaded": None}, {"seeding_time": True}, {"completion_on": -1}, {"completion_on": 4294967295}):
            with mock.patch.dict(self.torrents["o1"], dict(said, progress=0, state="stalledDL")):
                self.goes()
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 5}]
        self.forget()
        with mock.patch.dict(self.torrents["o1"], uploaded=9, progress=0, state="stalledDL"):
            self.goes()                                                  # no file of this one's size: it keeps nothing

    def test_one_that_started_over_and_has_something_here(self):
        """1.2.10: the old files are under the mount that is away. New pieces under their names, or an .nfo, are no sign of them"""
        self.gone()
        o = self.torrents["o1"]
        o.update(size=1000, state="downloading")
        nfo = self.write("Theirs/info.nfo", 20)
        for piece in (None, "Theirs/b.mkv.!qB", "Theirs/b.mkv"):
            p = self.write(piece, 1) if piece else None
            for progress, left in ((0, 1000), (0.3, 700), (None, None)):
                for said in ({"seeding_time": 60}, {"completion_on": time.time() - 9999}):
                    with mock.patch.dict(o, dict(said, progress=progress, amount_left=left)):
                        self.all_keep(self.MISSING)
            with mock.patch.dict(o, progress=0, amount_left=1000, uploaded=9):
                self.all_keep(self.MISSING)
            if p:
                os.remove(p)
        self.write("Theirs/b.mkv", 1)
        with mock.patch.dict(o, progress=0.02, amount_left=980, downloaded=20, uploaded=9):
            self.goes()                                                  # never finished: an ordinary download, and it is here
        o.update(progress=1, amount_left=0, size=21, seeding_time=60)    # finished again: its files here are its files
        self.goes()
        os.remove(nfo)

    def test_an_unfinished_one_counts_with_its_full_size(self):
        """1.2.10: 1 of its 1,000 bytes is here, and the other torrent lists the file of 1,000"""
        self.gone()
        f = self.torrents["f1"]
        self.lists.update(f1=[{"name": "Film/a.mkv", "size": 1000}], o1=[{"name": "Theirs/b.mkv", "size": 1000}])
        for progress in (0.001, None):
            f["progress"] = progress
            self.all_keep(self.MISSING)
        self.assertEqual(self.asked().count("f1"), 6)                    # once in each snapshot
        f["progress"] = 1                                                # finished: its size here is the size
        self.goes()
        self.assertEqual(self.asked(), [])
        f["progress"] = 0.5
        self.lists["f1"] = [{"name": "Film/a.mkv", "size": 999}, {"name": "Film/none.txt", "size": 0}]
        self.lists["o1"].append({"name": "Theirs/none.txt", "size": 0})  # an empty file says nothing
        self.forget()
        self.goes()
        with mock.patch.object(T, "AWAY_SECONDS", 0):
            self.all_keep(T.KEEP_LATE)
        self.qb.fail = True                                              # the other's list is remembered, its own isn't
        self.all_keep("the file list of Film couldn't be read just now)")
        self.qb.fail = False
        for bad in ([], [{"name": "Film/a.mkv"}], None):
            self.lists["f1"] = bad
            self.all_keep("its own file list gives no sizes")
        self.torrents = {k: v for k, v in self.torrents.items() if k == "f1"}
        self.qb.calls.clear()
        self.goes()                                                      # nobody's files are missing: nothing to ask
        self.assertEqual(self.asked(), [])

    def test_an_unfinished_one_beside_one_with_some_files_here(self):
        self.gone()
        self.torrents["f1"]["progress"] = 0.5
        self.torrents["o1"].update(size=5000, amount_left=0)
        self.write("Theirs/info.nfo")
        self.lists.update(f1=[{"name": "Film/a.mkv", "size": 1000}], o1=[{"name": "Theirs/b.mkv", "size": 1000}])
        self.all_keep(self.MISSING)
        self.write("Theirs/b.mkv", 5)
        self.goes()

    def test_one_whose_files_are_here_keeps_nothing(self):
        """another size or not is no matter then: the walk sees every link. An unfinished file has its own ending"""
        self.gone()
        for name in ("Theirs", "Theirs.!qB"):
            with open(os.path.join(self.where, name), "w") as fh:
                fh.write("y")
            self.goes()
            self.assertEqual(self.asked(), [])
            os.remove(os.path.join(self.where, name))

    def in_transmission(self):
        """the other torrent is in Transmission, which writes X.mkv.part until the file is done"""
        real = self.snap

        def snap():
            s = real()
            s["path_maps"] = dict(s["path_maps"], transmission=s["path_maps"]["qbit"])
            s["clients"] = dict(s.get("clients") or {}, qbit=self.qb, transmission=self.qb)
            return s
        self.torrents["o1"].update(client_kind="transmission", progress=0.5, state="downloading", size=2, amount_left=1)
        p = mock.patch.object(self, "snap", snap)
        p.start()
        self.addCleanup(p.stop)

    def test_transmissions_unfinished_file_is_here(self):
        """1.3.0 (168a, the owner's yes of 2026-12-29): a .part beside it held back a finished torrent of the same size"""
        self.gone()
        self.in_transmission()
        self.all_keep(self.MISSING)
        for content, name in (("/data/other/b.mkv", "b.mkv.part"),               # its one file; a folder's; one with no folder
                              ("/data/other/Theirs", "Theirs/b.mkv.part"), ("/data/other", "Theirs/b.mkv.part")):
            with self.subTest(content):
                self.forget()
                self.lists["o1"] = [{"name": name[:-len(".part")], "size": 1}]
                self.torrents["o1"].update(content_path=content, amount_left=0 if content.endswith("Theirs") else 1)
                p = self.write(name, 1)
                self.goes()
                with mock.patch.dict(self.torrents["o1"], client_kind="qbit"):  # not that client's ending: it stays
                    if not content.endswith("Theirs"):
                        self.all_keep(self.MISSING)
                os.remove(p)
                self.all_keep(self.MISSING)
                os.link(self.mine, p)                                            # seen now, and so are its links
                self.all_keep("cross-seeded")
                os.remove(p)
                os.symlink(self.mine, p)
                self.all_keep("cross-seeded")
                os.remove(p)
                os.symlink("/nowhere/at/all", p)                                 # leads nowhere: not here
                self.all_keep(self.MISSING)
                os.remove(p)

    def test_a_file_list_nobody_can_read(self):
        self.gone()
        for bad in ([], [{"name": "Theirs/b.mkv"}], [{"name": "Theirs/b.mkv", "size": "1"}], None, ["x"]):
            self.lists["o1"] = bad
            self.all_keep(self.MISSING)
            self.assertFalse(os.path.exists(self.memory))
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 5}]
        self.goes()
        self.forget()
        self.qb.fail = True
        self.all_keep("the file list of Theirs couldn't be read just now)")
        self.qb.fail = False
        self.goes()                                                      # nothing of it is remembered: asked again

    def test_a_list_that_fails_once_holds_the_row_and_stops_no_other(self):
        """off the queue now, the torrent would stay in its client for good: no run looks at it again"""
        self.gone()
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 700}]
        self.many(2)
        real = self.qb.get

        def once(path, **kw):
            got = real(path, **kw)
            if path == "torrents/files" and kw["hash"] == "o1":
                raise T.QbitError("timed out")
            return got
        s = self.snap()
        with mock.patch.object(self.qb, "get", once):
            why = T.shared_payload_reason(self.torrents["f1"], s)
            self.assertEqual(sorted(self.asked()), ["g0", "g1", "o1"])
            self.assertEqual(T.shared_payload_reason(self.torrents["f1"], s), why)
            self.assertEqual(self.asked(), [])                           # once a snapshot
            self.lists["g1"] = [{"name": "Gone 1/x.mkv", "size": 1}]     # a list that does tell comes before it
            self.forget()
            self.assertIn("the files of Gone 1 are missing here", T.shared_payload_reason(self.torrents["f1"], self.snap()))
        self.assertTrue(why.endswith(T.KEEP_UNREAD), why)
        row = {"act": True, "category": "stalled", "waiting": "", "keep_in_client": why}
        held, bad = T.queue_hold_staying([dict(row), dict(row, category="malware")])
        self.assertEqual((held["act"], bad["act"], bad.get("held")), (False, True, None))
        self.assertIn("the next run asks for it again", held["held"])

    def test_files_that_are_missing_on_purpose_keep_nothing(self):
        """a new category, or one whose files were cleaned up; also beside others that are still there"""
        self.gone()
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 700}, {"name": "Theirs/b.nfo", "size": 0}]
        self.many()
        self.goes()
        self.forget()
        with open(os.path.join(self.where, "else.mkv"), "w") as fh:
            fh.write("x")
        self.goes()
        self.torrents = {k: v for k, v in self.torrents.items() if k == "f1"}
        self.goes()

    # 1.2.8: a torrent with only some of its files here, or that has no folder of its own
    def write(self, name, n=3):
        p = os.path.join(self.where, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write("n" * n)
        return p

    def test_a_torrent_without_a_folder_of_its_own(self):
        """its path is the save folder, and a download that came later lies there: that says nothing about its own files"""
        self.gone()
        o = self.torrents["o1"]
        o.update(content_path="/data/other")
        new = self.write("new.mkv")
        self.all_keep(self.MISSING)
        for own in ("Theirs/b.mkv", "Theirs/b.mkv.!qB"):
            p = self.write(own)
            self.goes()
            os.remove(p)
        for f in ({"priority": 0}, {"progress": 0}, {"size": 5}):         # one it doesn't want, has nothing of, or of another size
            self.lists["o1"] = [dict({"name": "Theirs/b.mkv", "size": 1}, **f)]
            self.forget()
            self.goes()
        os.remove(new)
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 1}]
        self.forget()
        self.all_keep(self.MISSING)

    def test_its_own_folder_holds_some_other_file(self):
        self.gone()
        o = self.torrents["o1"]
        o.update(size=1000, amount_left=0)
        self.write("Theirs/info.nfo", 20)
        self.all_keep(self.MISSING)
        with mock.patch.dict(o, amount_left=990):                          # it has 10 bytes, and 20 are here
            self.goes()
        for k in ("size", "amount_left"):
            for v in (None, "1", True):
                with mock.patch.dict(o, {k: v}):
                    self.all_keep(self.MISSING)
        os.symlink("/nowhere/at/all", os.path.join(self.where, "Theirs/b.mkv"))
        self.all_keep(self.MISSING)
        os.remove(os.path.join(self.where, "Theirs/b.mkv"))
        self.write("Theirs/b.mkv", 1)
        self.goes()

    def test_one_with_all_its_bytes_here_is_not_asked(self):
        self.gone()
        self.torrents["o1"].update(size=3, amount_left=0)
        self.write("Theirs/x.mkv", 3)
        self.goes()
        self.assertEqual(self.asked(), [])

    def test_a_client_that_calls_the_folder_something_else(self):
        """the list's first folder is the torrent's name in the client, and its folder here was renamed"""
        self.gone()
        self.torrents["o1"].update(content_path="/data/other/Renamed", size=1000, amount_left=0)
        self.write("Renamed/info.nfo")
        self.all_keep(self.MISSING)
        self.write("Renamed/b.mkv", 1)
        self.goes()

    def test_kept_names_are_asked_again_before_they_keep_anything(self):
        self.gone()
        self.torrents["o1"].update(size=1000, amount_left=0)
        self.write("Theirs/info.nfo")
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 700}]
        self.goes()
        self.assertEqual(self.asked(), ["o1"])                             # three snapshots, one read
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 1}]
        self.forget()
        self.all_keep(self.MISSING)
        self.assertEqual(self.asked(), ["o1"] * 3)                         # what would keep it is asked for in each snapshot
        s = self.snap()
        for _ in range(3):
            self.assertIn(self.MISSING, T.shared_payload_reason(self.torrents["f1"], s))
        self.assertEqual(self.asked(), ["o1"])                             # and once in it
        self.write("Theirs/c.mkv", 1)                                      # the client renamed the file since
        self.lists["o1"] = [{"name": "Theirs/c.mkv", "size": 1}]
        self.goes()
        self.lists["o1"] = [{"name": "Theirs/d.mkv", "size": 1}]
        self.forget()
        self.all_keep(self.MISSING)
        with mock.patch.object(T, "AWAY_SECONDS", 0):
            self.all_keep(T.KEEP_LATE)
        self.qb.fail = True
        self.all_keep(T.KEEP_UNREAD)
        self.qb.fail = False
        for bad in ('{"qbit": {"o1": [1]}}', '{"qbit": {"o1": [["", 1]]}}', '{"qbit": {"o1": [["x", "1"]]}}', '{"qbit": {"o1": [["x"]]}}'):
            with open(self.memory, "w") as fh:
                fh.write(bad)
            self.all_keep(self.MISSING)
        for bad in ([], [{"name": "", "size": 5}], [{"size": 5}], [{"name": "Theirs/b.mkv"}], None):
            self.lists["o1"] = bad
            self.forget()
            self.all_keep(self.MISSING)

    def test_each_list_is_read_once(self):
        self.gone()
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 700}]
        s = dict(self.snap(), away_sizes=None)
        for _ in range(3):
            self.assertEqual(T.shared_payload_reason(self.torrents["f1"], s), "")
        self.assertEqual(self.asked(), ["o1"])
        self.goes()                                                      # four snapshots, and what the first read is kept
        self.assertEqual(self.asked(), ["o1"])
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 1}]
        self.forget()
        self.all_keep(self.MISSING)
        self.asked()
        self.all_keep(self.MISSING)                                      # a remembered size keeps it as a read one does
        self.assertEqual(self.asked(), [])

    def test_a_memory_that_is_damaged_is_not_believed(self):
        self.gone()
        for bad in ("{", "[]", '{"qbit": 1}', '{"qbit": {"o1": []}}', '{"qbit": {"o1": ["5"]}}', '{"qbit": {"o1": 5}}', '{"other": {"o1": [5]}}'):
            with open(self.memory, "w") as fh:
                fh.write(bad)
            self.all_keep(self.MISSING)
        with mock.patch.object(T, "write_json_atomic", side_effect=OSError("full")):
            self.forget()
            self.all_keep(self.MISSING)

    def test_a_slow_client_is_done_after_a_few_snapshots(self):
        """a second for each list: the time runs out, the torrent stays for now, and the next snapshot goes on from there"""
        self.gone()
        self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 700}]
        self.many(49)
        clock, real = [0.0], self.qb.get

        def slow(path, **kw):
            clock[0] += path == "torrents/files"
            return real(path, **kw)
        self.qb.get = slow
        with mock.patch.object(T.time, "monotonic", lambda: clock[0]):
            for left in (30, 10):
                s = self.snap()
                why = f"cross-seed check incomplete ({left} file lists not read yet)"
                for _ in range(3):                                       # the time is the snapshot's, not each torrent's
                    self.assertEqual(T.shared_payload_reason(self.torrents["f1"], s), why)
                self.assertEqual(len(self.asked()), T.AWAY_SECONDS)
            self.assertEqual(T.shared_payload_reason(self.torrents["f1"], self.snap()), "")
            self.assertEqual(len(self.asked()), 10)
            self.lists["o1"] = [{"name": "Theirs/b.mkv", "size": 1}]     # found among the last ones: it stays
            self.forget()
            self.torrents["o1"] = self.torrents.pop("o1")
            self.assertIn("not read yet", T.shared_payload_reason(self.torrents["f1"], self.snap()))
            self.assertIn("not read yet", T.shared_payload_reason(self.torrents["f1"], self.snap()))
            self.assertIn(self.MISSING, T.shared_payload_reason(self.torrents["f1"], self.snap()))


class FinishedOrFake(Breaks, LB.Base):
    """a download that finished after it was taken off a queue: a fake only when it is certain that nothing is there"""
    journal = LB.FinishedSince.journal

    def setUp(self):
        super().setUp()
        self.journal("H1")
        self.d = os.path.realpath(__import__("tempfile").mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.film, self.other = os.path.join(self.d, "Film.mkv"), os.path.join(self.d, "other.mkv")
        for p in (self.film, self.other):
            open(p, "w").close()

    def kind(self):
        t = Q.torrent("h1", progress=1.0, state="stalledUP", added_on=self.t - 9 * 86400, name="Film.mkv", save_path="/data",
                      content_path="/data/Film.mkv")
        snap = {"torrents": {"h1": t}, "path_maps": {"qbit": {"/data": self.d}}}
        return T.left_finished(self.model, snap, (), {"radarr": (self.radarr, "radarr", "6")})["h1"][2]

    def test_a_file_that_cannot_be_looked_at_is_there(self):
        self.assertEqual(self.kind(), "finished")
        for mode in (0, 0o444):
            back = self.close(self.d, mode)
            self.assertEqual(self.kind(), "finished", oct(mode))
            back()
        real = os.lstat

        def lstat(p, **kw):
            if p == self.film:
                raise OSError(errno.EIO, "Input/output error", p)
            return real(p, **kw)
        with mock.patch.object(os, "lstat", lstat):
            self.assertEqual(self.kind(), "finished")

    def test_gone_is_a_fake_unless_the_whole_folder_is_empty(self):
        os.remove(self.film)
        self.assertEqual(self.kind(), "nofile")
        back = self.close(self.d, 0o111)                      # not there, but what else is can't be told
        self.assertEqual(self.kind(), "finished")
        back()
        os.remove(self.other)                                 # the bare folder a gone mount leaves
        self.assertEqual(self.kind(), "finished")
        os.rmdir(self.d)
        self.assertEqual(self.kind(), "finished")


class LeavingSoonSecondLibrary(Breaks, unittest.TestCase):
    """two libraries on one folder, seen at two paths"""

    def setUp(self):
        self.d = os.path.realpath(__import__("tempfile").mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.top = os.path.join(self.d, "movies")
        self.own = os.path.join(self.top, "Film")
        os.makedirs(self.own)
        with open(os.path.join(self.own, "b.mkv"), "w") as fh:
            fh.write("x" * 9)
        os.symlink(self.top, os.path.join(self.d, "again"))
        # as a mount does it, not a symlink: two real paths, one folder
        real, again = os.path.realpath, os.path.join(self.d, "again")
        p = mock.patch.object(os.path, "realpath", lambda p, **k: p if str(p).startswith(again) else real(p, **k))
        p.start()
        self.addCleanup(p.stop)
        self.model = types.SimpleNamespace(c={"storage": {"path_map": {"/a": self.top, "/b": os.path.join(self.d, "again")}}})

    def ask(self, others=None):
        o = {"id": 3, "title": "Film", "path": "/b/Film", "hasFile": True, "movieFile": {"id": 1, "path": "/b/Film/b.mkv", "size": 9}}
        return T.folder_delete_refusal(self.model, "/a/Film", {"b": (None, "radarr", [o])} if others is None else others, [])

    def test_a_folder_that_cannot_be_looked_in(self):
        self.assertIn("in the same folder", self.ask())
        for p in (self.own, self.top):
            for mode in (0, 0o444):
                back = self.close(p, mode)
                self.assertNotEqual(self.ask(), "", (p, oct(mode)))
                if p == self.top:
                    self.assertEqual(self.ask({"b": (None, "radarr", [])}), "")       # no title there: nothing to protect
                back()

    def test_one_that_is_not_here_is_as_before(self):
        shutil.rmtree(self.own)
        o = {"id": 3, "title": "Else", "path": "/b/Else", "hasFile": False}
        self.assertEqual(self.ask({"b": (None, "radarr", [o])}), "")


class TorrentCheck(Breaks, unittest.TestCase):
    """C15-3"""

    def setUp(self):
        self.root = os.path.realpath(__import__("tempfile").mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        for p in ("a/Old/x.mkv", "a/setup.exe", "b/Old2/y.mkv"):
            self.put(p)
        self.dirs = [os.path.join(self.root, d) for d in "ab"]

    def put(self, rel):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write("x" * 10)
        return p

    def audit(self, roots=None, torrents=(), pm=None):
        snap = {"torrents": dict(torrents), "arr_clients": {}}
        return T.torrent_audit(snap, pm or {}, roots or self.dirs, min_age_days=0, max_orphan_share=1, check_links=False)

    def test_read_whole(self):
        r = self.audit()
        self.assertEqual((len(r["orphans"]), len(r["bait"]), r["unread"], r["unread_count"], r["roots"]), (3, 1, [], 0, self.dirs))

    def test_a_folder_that_cannot_be_listed(self):
        self.close(self.dirs[0], 0)
        r = self.audit()
        self.assertEqual((r["unread"], r["unread_count"], r["roots"]), ([self.dirs[0]], 1, [self.dirs[1]]))

    def test_listed_only_and_not_here(self):
        gone = os.path.join(self.root, "gone")
        self.close(self.dirs[0], 0o444)
        r = self.audit([*self.dirs, gone])
        self.assertEqual((set(r["unread"]), r["roots"]), ({self.dirs[0], gone}, [self.dirs[1]]))

    def test_a_subfolder(self):
        self.put("a/Old/Sub/setup.exe")
        sub = os.path.join(self.root, "a/Old/Sub")
        self.assertEqual(len(self.audit()["bait"]), 2)
        self.close(sub, 0)
        r = self.audit()
        self.assertEqual((r["unread"], len(r["bait"]), r["roots"]), ([sub], 1, self.dirs))
        self.assertEqual({os.path.basename(o["path"]): o.get("part") for o in r["orphans"]},
                         {"Old": True, "Old2": None, "setup.exe": None})

    def test_inside_a_torrents_own_folder(self):
        """it is nobody's leftover, so only the walk for dangerous names goes in"""
        self.close(os.path.join(self.root, "a/Old"), 0)
        own = {"h1": Q.torrent("h1", name="Old", save_path="/data/a", content_path="/data/a/Old")}
        r = self.audit(torrents=own, pm={"/data": self.root})
        self.assertEqual((r["unread"], {os.path.basename(o["path"]) for o in r["orphans"]}),
                         ([os.path.join(self.root, "a/Old")], {"Old2", "setup.exe"}))

    def test_a_listing_that_fails_once(self):
        real, me = os.listdir, self.dirs[0]

        def listdir(p="."):
            if p == me:
                raise OSError(errno.EIO, "Input/output error", p)
            return real(p)
        with mock.patch.object(os, "listdir", listdir):
            r = self.audit()
        self.assertEqual((r["unread"], r["roots"]), ([me], [self.dirs[1]]))

    def test_a_read_error_halfway(self):
        with self.breaks_halfway(os.path.join(self.root, "a/Old"), 0):
            self.assertEqual(self.audit()["unread"], [os.path.join(self.root, "a/Old")])

    def test_gone_while_it_looked_is_no_error(self):
        real = os.scandir

        def scandir(p="."):
            if str(p).endswith("/Old"):
                raise FileNotFoundError(errno.ENOENT, "gone", p)
            return real(p)
        with mock.patch.object(os, "scandir", scandir):
            self.assertEqual(self.audit()["unread"], [])


class TorrentCommand(TorrentCheck):
    test_read_whole = test_a_folder_that_cannot_be_listed = test_listed_only_and_not_here = test_a_subfolder = None
    test_inside_a_torrents_own_folder = test_a_listing_that_fails_once = test_a_read_error_halfway = None
    test_gone_while_it_looked_is_no_error = None

    def test_the_log_and_the_report_say_it(self):
        m = T.Model(config_path=LB.RV.I.CONFIG, need_overlay=False)
        m.state_dir = self.root
        snap = {"ok": True, "torrents": {}, "arr_clients": {}, "clients": {}}
        gone, out = os.path.join(self.root, "gone"), io.StringIO()
        with mock.patch.object(T, "torrent_block_confs", lambda *a: [("qbit", {"path_map": {"/data": self.root}, "torrent_roots": [gone]})]), \
                mock.patch.object(T, "connect", lambda *a, **k: {}), mock.patch.object(T, "qbit_snapshot", lambda *a, **k: snap), \
                mock.patch.object(T, "host_guards", lambda *a: []), mock.patch.object(T, "write_folder_detect", lambda *a: None), \
                contextlib.redirect_stdout(out):
            self.assertEqual(T.cmd_torrent_audit(m, types.SimpleNamespace(only=None)), 0)
        self.assertIn(f"1 folder couldn't be read: {gone}. What is in them is in no list below", out.getvalue())
        self.assertIn("1 folder not read. Nothing was changed.", out.getvalue())
        with open(os.path.join(self.root, "torrent-audit.json")) as fh:
            rep = json.load(fh)
        self.assertEqual((rep["unread"], rep["unread_count"], rep["roots"]), ([gone], 1, []))


class StorageCheck(TorrentCheck):
    """C15-2"""
    test_inside_a_torrents_own_folder = test_a_listing_that_fails_once = None

    def audit(self, **kw):
        rec = {"id": 1, "path": "/m/Kept", "title": "Kept", "year": 2020}
        f = {"id": 2, "path": "/m/Kept/kept.mkv", "size": 10}
        per = {"radarr": {"app": "radarr", "items": [rec], "files": [(rec, f)], "roots": ["/m"], "recycle_bin": "/bin", "error": None}}
        conf = {"path_map": {"/m": os.path.join(self.root, "m"), "/bin": os.path.join(self.root, "bin")},
                "torrent_roots": [os.path.join(self.root, "t")], "video_ext": (".mkv",), "max_files": 1000}
        with mock.patch.object(T, "STORAGE_MIN_BYTES", 1):
            return T.storage_fs_audit(per, conf)

    def setUp(self):
        super().setUp()
        self.kept, self.stray = self.put("m/Kept/kept.mkv"), self.put("m/Stray/stray.mkv")
        self.copy, self.old = self.put("t/Rel/kept.mkv"), self.put("bin/one/old.mkv")

    def counts(self, r):
        return len(r["untracked"]), len(r["not_linked"])

    def test_read_whole(self):
        r = self.audit()
        self.assertEqual((self.counts(r), r["unread"], r["unread_count"], r["notes"]), ((1, 1), [], 0, []))
        self.assertEqual((r["recycle_bins"]["radarr"]["files"], r["recycle_bins"]["radarr"].get("part")), (1, None))

    def test_a_folder_that_cannot_be_listed(self):
        for p, left in ((self.stray, (0, 1)), (self.kept, (1, 0)), (self.copy, (1, 0))):
            d = os.path.dirname(p)
            for mode in (0, 0o444):
                back = self.close(d, mode)
                r = self.audit()
                self.assertEqual((self.counts(r), r["unread"], r["unread_count"]), (left, [d], 1), (d, oct(mode)))
                self.assertIn(f"1 folder couldn't be read: {d}", r["notes"][0])
                back()

    def test_a_bin_file_counts_once_and_a_linked_one_apart(self):
        """1.3.0 (F8-4): two apps on one bin under two paths; a second name in the bin; a hardlink in the library"""
        big = lambda p: (os.truncate(self.put(p), 10**9), os.path.join(self.root, p))[1]      # noqa: E731  sparse: no room taken
        a, seed = big("bin/a.mkv"), big("m/Kept/seed.mkv")
        os.link(a, os.path.join(self.root, "bin", "one", "a again.mkv"))
        os.link(seed, os.path.join(self.root, "bin", "seed.mkv"))
        os.symlink(self.root, os.path.join(self.root, "again"))
        per = {n: {"app": "radarr", "items": [], "files": [], "roots": [], "recycle_bin": p, "error": None}
               for n, p in (("radarr", "/bin"), ("radarr-4k", "/other"))}
        conf = {"path_map": {"/bin": os.path.join(self.root, "bin"), "/other": os.path.join(self.root, "again", "bin")},
                "torrent_roots": [], "video_ext": (".mkv",), "max_files": 1000}
        r = T.storage_fs_audit(per, conf)
        self.assertEqual([(b["gb"], b["linked_gb"], b["files"]) for b in r["recycle_bins"].values()], [(1.0, 1.0, 4)] * 2)
        rep = {"at": "2026-12-27", "fs": dict(r, ran=True)}
        got = T.recycle_bins_total(rep)
        self.assertEqual((got["bytes"], got["linked"]), (10**9, 10**9))
        self.assertEqual(T.recycle_bins_total(rep, "radarr-4k")["bytes"], 10**9)          # its own, in full
        self.assertIn("emptying them won't free", T.recycle_bins_words(got))
        os.symlink(os.path.join(self.root, "bin"), os.path.join(self.root, "link"))
        conf["path_map"]["/other"] = os.path.join(self.root, "link")            # never walked, so not "0 GB"
        self.assertIn("not measured", T.storage_fs_audit(per, conf)["recycle_bins"]["radarr-4k"]["note"])
        old = {n: {"path": p, "gb": 1.0} for n, p in (("radarr", "/bin"), ("radarr-4k", "/bin"))}    # a report from before
        self.assertEqual(T.recycle_bins_total({"at": "2026-12-27", "fs": {"recycle_bins": old}})["bytes"], 10**9)

    def test_listed_only_and_not_here(self):
        """a Recycle Bin: not measured when nothing of it was read, "at least" when a part was"""
        self.close(os.path.dirname(self.old), 0)
        b = self.audit()["recycle_bins"]["radarr"]
        self.assertEqual(b["note"], "couldn't be read: not measured")
        self.assertEqual(T.recycle_bins_total({"at": "2026-12-27", "fs": {"recycle_bins": {"radarr": b}}})["missing"], ["radarr"])
        self.put("bin/two/other.mkv")
        b = self.audit()["recycle_bins"]["radarr"]
        self.assertEqual((b["files"], b["part"]), (1, True))
        self.assertTrue(T.recycle_bins_total({"at": "2026-12-27", "fs": {"recycle_bins": {"radarr": b}}})["part"])

    def test_a_subfolder(self):
        many = [os.path.dirname(self.put(f"m/N{i:02}/n.mkv")) for i in range(60)]
        for d in many:
            self.close(d, 0)
        r = self.audit()
        self.assertEqual((len(r["unread"]), r["unread_count"]), (T.UNREAD_MAX, 60))
        self.assertIn("and 55 more", r["notes"][0])

    def test_a_read_error_halfway(self):
        with self.breaks_halfway(os.path.join(self.root, "m"), 0):
            r = self.audit()
        self.assertEqual((r["unread"], self.counts(r)), ([os.path.join(self.root, "m")], (0, 0)))

    def test_gone_while_it_looked_is_no_error(self):
        real = os.lstat

        def lstat(p, **kw):
            if str(p).endswith("stray.mkv"):
                raise FileNotFoundError(errno.ENOENT, "gone", p)
            return real(p, **kw)
        with mock.patch.object(os, "lstat", lstat):
            self.assertEqual(self.audit()["unread"], [])


class Quarantine(TorrentCheck):
    """C15-4"""
    test_inside_a_torrents_own_folder = test_a_listing_that_fails_once = None

    def setUp(self):
        super().setUp()
        self.q = os.path.join(self.root, T.QUARANTINE_DIR)
        self.day = os.path.dirname(self.put(f"{T.QUARANTINE_DIR}/20261201/old.mkv"))

    def audit(self, roots=None):
        shut = []
        return T.quarantine_inventory(roots or [self.root], (), datetime.date(2026, 12, 27), 30, unread=shut), shut

    def page(self, roots=None):
        folders, shut = self.audit(roots)
        return S._storage_quarantine({"quarantine": {"conf": {"enabled": True, "roots": [self.root], "expire_days": 30},
                                                     "folders": folders, "unread": shut}}, {})

    def test_read_whole(self):
        fo, shut = self.audit()
        self.assertEqual((fo[0]["files"], fo[0].get("unread"), shut), (1, None, []))
        self.assertNotIn("couldn't be read", self.page())
        shutil.rmtree(self.day)
        self.assertIn("The quarantine is empty.", self.page())
        shutil.rmtree(self.q)
        self.assertIn("The quarantine is empty.", self.page())

    def test_a_folder_that_cannot_be_listed(self):
        for mode in (0, 0o444, 0o111):
            back = self.close(self.q, mode)
            fo, shut = self.audit()
            self.assertEqual((fo, shut), ([], [self.day if mode == 0o444 else self.q]), oct(mode))
            h = self.page()
            self.assertNotIn("The quarantine is empty.", h)
            self.assertIn("1 folder couldn't be read, so whether files wait there isn't known", h)
            back()

    def test_a_subfolder(self):
        for mode in (0, 0o444):
            back = self.close(self.day, mode)
            fo, shut = self.audit()
            self.assertEqual((fo[0]["files"], fo[0]["unread"], shut), (0, 1, [self.day]))
            h = self.page()
            self.assertIn("files that wait there aren't listed", h)
            self.assertNotIn("<span class=mut>empty</span>", h)
            back()

    def test_listed_only_and_not_here(self):
        gone = os.path.join(self.root, "gone")
        self.assertEqual(self.audit([gone]), ([], [gone]))
        self.assertNotIn("The quarantine is empty.", self.page([gone]))

    def test_a_read_error_halfway(self):
        with self.breaks_halfway(self.day, 0):
            self.assertEqual(self.audit()[1], [self.day])

    def test_gone_while_it_looked_is_no_error(self):
        with self.breaks_halfway(self.root, 0):                    # the media root itself is never listed
            self.assertEqual(self.audit()[1], [])

    def test_space_counts_neither_folder_as_read(self):
        """the quarantine's older folder name is looked at second: it can't take back what the first one said"""
        os.makedirs(os.path.join(self.root, T.QUARANTINE_DIRS[1], "20261201"))
        c = {"quarantine": {"enabled": True, "roots": [self.root]}}
        with mock.patch.object(T.os, "access", lambda p, m: self.q not in p):
            self.assertEqual(T.space_quarantine(c, self.root, datetime.date(2026, 12, 27))["unread"], [self.root])
        self.close(self.q, 0)
        got = T.space_quarantine({"quarantine": {"enabled": True, "roots": [self.root]}}, self.root, datetime.date(2026, 12, 27))
        self.assertEqual(got["unread"], [self.root])


class Pages(LB.C.ServiceBase):
    def test_storage_and_to_fix_say_it(self):
        fs = {"ran": True, "untracked": [], "not_linked": [], "unread": ["/host/media/<b>x"], "unread_count": 7}
        with mock.patch.object(S, "FOLDERS_FN", lambda: {"at": "2026-12-27T07:15:00", "fs": fs}):
            h = S.folders_note("/storage")
            self.assertIn("7 folders couldn't be read, so leftover files and files stored twice there aren't listed", h)
            self.assertIn("6 more", h)
            self.assertNotIn("<b>x", h)
            fs.update(ran=False, skipped="parity check running", kept_at="2026-12-20T07:15:00")
            self.assertIn("7 folders couldn't be read", S.folders_note("/storage"))
            fs.update(ran=True, unread=[], unread_count=0)
            self.assertEqual(S.folders_note("/storage"), "")
            del fs["unread"], fs["unread_count"]                    # a report from before 1.2.6
            self.assertEqual(S.folders_note("/storage"), "")

    def test_a_torrent_folder_on_to_fix(self):
        svc = self.service(jobs={})
        with mock.patch.object(svc, "report", lambda k, *a: {"unread": ["/t/a", "/t/b"], "unread_count": 2} if k == "torrents" else None):
            rows = [i for i in svc.fix_items() if i["id"].endswith("torrents-unread")]
        self.assertEqual([(r["what"], r.get("info"), r["files"]) for r in rows],
                         [("2 torrent folders couldn't be read", True, ["/t/a", "/t/b"])])
        self.assertEqual(S.FILES_NOUNS[rows[0]["files_noun"]], "folders")

    def test_queue_says_what_to_do_once(self):
        row = {"instance": "radarr", "app": "radarr", "category": "stalled", "title": "M", "protocol": "torrent", "act": True, "detail": "d"}
        inside = "Let the container&#x27;s user read it"
        for why in ("cross-seed check incomplete (/t/a b could not be read)", "cross-seed check incomplete (/t/a is not readable here)",
                    "cross-seed check incomplete (a torrent's folder under a usenet folder could not be read)",
                    "its files could not all be read, so a hardlinked cross-seed can't be ruled out"):
            rep = {"at": T.now().isoformat(), "applied": False,
                   "rows": [dict(row, queue_id=i, downloadId=f"D{i}", keep_in_client=why) for i in (1, 2)]}
            page = S.render_queue(rep, None, "")
            self.assertEqual(page.count(inside), 1, why)
            self.assertIn(f"href='{S.FOLDERS_HREF}'>Folders", page)
        rep["rows"] = [dict(row, queue_id=i, downloadId=f"D{i}", keep_in_client=f"cross-seed check incomplete ({n})")
                       for i, n in ((1, "1 file list not read yet"), (2, "30 file lists not read yet"))]
        page = S.render_queue(rep, None, "")
        self.assertEqual(page.count("the next check goes on from there"), 1)
        self.assertIn("They may use the same files.", page)
        unread = f"cross-seed check incomplete (the file list of Theirs {T.KEEP_UNREAD}"
        rep["rows"] = [dict(row, queue_id=i, downloadId=f"D{i}", keep_in_client=unread) for i in (1, 2)]
        page = S.render_queue(rep, None, "")
        self.assertEqual(page.count("It may use the same files. The next check asks for it again. If this stays, that torrent"), 1)
        self.assertIn("/settings?tab=integrations'>Integrations", page)
        why = "cross-seed check incomplete (the files of Theirs are missing here)"
        rep["rows"] = [dict(row, queue_id=i, downloadId=f"D{i}", keep_in_client=why) for i in (1, 2)]
        page = S.render_queue(rep, None, "")
        self.assertEqual(page.count("It may use the same files. If their disk or mount is away, bring it back"), 1)
        self.assertNotIn(inside, page)
        self.assertEqual(S.untold_client_help("Theirs has a file in Deluge that isn't here, the size of one of these, so a shared "
                                              "file can't be ruled out"), S.untold_client_help(why))
        self.assertIn(f"href='{S.FOLDERS_HREF}'>Folders", page)
        self.assertEqual(S.untold_client_help("cross-seed check incomplete (more than 9 files in the torrent folders)"), ("", ""))
        self.assertEqual(S.untold_client_help(T.NOT_HERE_WORDS), ("", ""))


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
