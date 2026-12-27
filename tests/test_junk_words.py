"""F3-2 of the 1.2.6 review: a word in a release's own name ("Password.2022", "The.Sample.2022") made a finished download
that only waited a "failed import", which queue cleaning may remove. Junk is what Radarr or Sonarr says about a file, or a
sample's file name. "Locked file, try again later" is the arrs' own text (their DownloadedMovieImportService). Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

LOCKED = "Locked file, try again later"


def rec(release, *files, **kw):
    """a finished download the arr didn't import: files are (file name, message, ...)"""
    r = {"id": 1, "downloadId": "H1", "title": release, "status": "completed", "protocol": "torrent", "size": 8e9,
         "trackedDownloadState": "importBlocked", "trackedDownloadStatus": "warning", "movieId": 5,
         "movie": {"title": "Film", "runtime": 100}, "outputPath": f"/dl/radarr/{release}",
         "statusMessages": [{"title": f, "messages": list(m)} for f, *m in files]}
    return dict(r, **kw)


class Model:
    d = {"size_floor": {"min": 20}}
    c = {}


def category(r, unpack=True):
    return T.classify_download(Model, "radarr", [r], T.QUEUE_CLEAN_DEFAULTS, unpack=unpack)[0]


class NamesAreNotMessages(unittest.TestCase):
    NAMES = ("Password.2022.1080p.WEB-DL.x264-G", "The.Sample.2022.1080p.WEB-DL.x264-G", "Corrupt.2022.1080p.WEB-DL.x264-G",
             "Archive.2020.1080p.WEB-DL.x264-G", "Encrypted.2021.1080p.WEB-DL.x264-G", "Locked.2022.1080p.WEB-DL.x264-G",
             "Other.2022.1080p.WEB-DL.x264-G")

    def test_one_that_only_waits_is_never_a_failed_import(self):
        for name in self.NAMES:
            for said in (LOCKED, "Unable to parse file", "Something new it says"):
                with self.subTest(name=name, said=said):
                    self.assertEqual(category(rec(name, (f"{name}.mkv", said))), "needs_you")

    def test_a_message_that_quotes_the_name(self):
        for name in self.NAMES:
            r = rec(name, (name, f"Import failed, path does not exist or is not accessible by Radarr: /dl/radarr/{name}"))
            with self.subTest(name=name):
                self.assertEqual(category(r), "needs_you")

    def test_a_line_without_messages(self):
        self.assertEqual(category(rec("Password.2022-G", ("Password.2022-G.mkv",))), "needs_you")
        self.assertEqual(category(rec("Password.2022-G", ("No files found are eligible for import",))), "failed_import")

    def test_an_archive_with_such_a_name_still_waits_to_be_unpacked(self):
        r = rec("Corrupt.2022-G", ("Corrupt.2022-G.rar", "Found archive file, might need to be extracted"))
        self.assertEqual(category(r), "unpacking")
        self.assertEqual(category(r, unpack=False), "failed_import")

    def test_beside_a_file_that_is_no_upgrade(self):
        no = ("Password.2022.2160p-G.mkv", "Not an upgrade for existing movie file(s)")
        self.assertEqual(category(rec("Password.2022-G", no)), "not_upgrade")
        self.assertEqual(category(rec("Password.2022-G", no, ("Password.2022.1080p-G.mkv", "Something new it says"))), "needs_you")


class RealJunkStaysJunk(unittest.TestCase):
    def test_what_the_arr_says(self):
        for said in ("Sample", "No audio tracks detected", "Found archive file, might need to be extracted",
                     "No files found are eligible for import in /dl/radarr/Film.2022-G", "Not a valid video file"):
            with self.subTest(said=said):
                self.assertEqual(category(rec("Film.2022-G", ("Film.2022-G.mkv", said)), unpack=False), "failed_import")

    def test_a_samples_file_name(self):
        for f in ("film-sample.mkv", "sample.mkv", "Film.2022-G.sample.mp4"):
            self.assertEqual(category(rec("Film.2022-G", (f, "Unable to parse file"))), "failed_import", f)
        for f in ("The.Sample.2022-G.mkv", "sampler.mkv", "x_sample.mkv"):     # after a _ it never counted: it stays
            self.assertEqual(category(rec("Film.2022-G", (f, "Unable to parse file"))), "needs_you", f)

    def test_the_clients_own_error(self):
        r = rec("Film.2022-G", errorMessage="Unpacking failed, archive requires a password")
        self.assertEqual(category(r), "failed_import")


class LockedFile(unittest.TestCase):
    def test_the_reason_is_known(self):
        rj = [{"reason": LOCKED, "type": "temporary"}]
        self.assertEqual(T.import_reason_name(rj[0]), "FileLocked")
        self.assertEqual(T.import_verdict([{"rejections": rj}])[:2], ("needs_you", "import rejected: FileLocked"))


if __name__ == "__main__":
    unittest.main()
