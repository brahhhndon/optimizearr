"""storage-audit: duplicates across instances, space by codec and variant, and the read-only file-system checks
(untracked files, missing hardlinks, recycle bins). Offline: MemArr fakes and real small files in a temp folder.
Run: python3 -m unittest discover -s tests -v"""
import copy, io, json, os, re, sys, time, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

MB = 1000 * 1000
DAY = 86400


def other_mount(real, seen):
    """the folder real also shows at seen, through another file system: its files have another device and inode there"""
    def fake(st):
        def look(p, *a, **k):
            if not str(p).startswith(seen):
                return st(p, *a, **k)
            s = st(real + str(p)[len(seen):], *a, **k)
            return os.stat_result([s.st_mode, s.st_ino + 1, 77, *s[3:]])
        return look
    return mock.patch.multiple(os, stat=fake(os.stat), lstat=fake(os.lstat))        # 1.2.8: os.path.lexists asks lstat


def mk(path, size, mtime=None, sparse=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        if sparse:
            fh.truncate(size)              # sparse: a "60 MB" file costs nothing on disk
        else:
            fh.write(b"x" * size)
    if mtime:
        os.utime(path, (mtime, mtime))
    return path


def tree(root):
    out = []
    for d, dirs, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            st = os.lstat(p)
            out.append((p, st.st_size, st.st_mtime, st.st_nlink))
    return sorted(out)


class StorageBase(RV.Base):
    """the integration fixture (radarr, sonarr, radarr-archive) plus a radarr-4k, with real files under a temp
    'data' folder that the arrs call /data"""

    def setUp(self):
        RV.Base.setUp(self)
        self.md = os.path.join(self.tmp, "data")
        lib = "/data/media/movies"
        for mv, tmdb in zip(self.radarr.items, (51497, 324786, 20283)):
            mv["tmdbId"] = tmdb
            mv["path"] = f"{lib}/{mv['title']} ({mv['year']})"
        for f in self.radarr.files:
            mv = next(m for m in self.radarr.items if m["id"] == f["movieId"])
            f["relativePath"] = f"{mv['title']} ({mv['year']}).mkv"
            f["path"] = f"{mv['path']}/{f['relativePath']}"
            mk(os.path.join(self.md, f["path"][len("/data/"):]), int(f["size"]))
        self.radarr.rootfolder = [{"path": lib}]
        for s, tvdb in zip(self.sonarr.items, (1001, 1002, 1003)):
            s["tvdbId"] = tvdb
            s["path"] = f"/data/media/tv/{s['title']}"
        for f in self.sonarr.files:
            s = next(x for x in self.sonarr.items if x["id"] == f["seriesId"])
            f["path"] = f"{s['path']}/{f['relativePath']}"
            mk(os.path.join(self.md, f["path"][len("/data/"):]), int(f["size"]))
        self.sonarr.rootfolder = [{"path": "/data/media/tv"}]
        # radarr-4k: Fast Five again (expected), protected
        self.r4k = T.MemArr("radarr", [], [], [], version="6.4.4",
                            items=[{"id": 1, "title": "Fast Five", "year": 2011, "tmdbId": 51497, "qualityProfileId": 1,
                                    "path": "/data/media/movies-4k/Fast Five (2011)"}],
                            files=[{"id": 1, "movieId": 1, "size": 40e9, "mediaInfo": I.mi("x265", "TrueHD"),
                                    "path": "/data/media/movies-4k/Fast Five (2011)/Fast Five (2011).mkv"}])
        mk(os.path.join(self.md, "media/movies-4k/Fast Five (2011)/Fast Five (2011).mkv"), 40 * 10 ** 9)
        self.clients["radarr-4k"] = (self.r4k, "radarr", "6.4.4")
        self.model.c["storage"] = {"path_map": {"/data": self.md}}
        self._host_guards = T.host_guards

    def tearDown(self):
        T.host_guards = self._host_guards
        RV.Base.tearDown(self)

    def audit(self):
        rc, out = self.run_cmd(T.cmd_storage_audit)
        with open(os.path.join(self.model.state_dir, "storage-audit.json")) as fh:
            return rc, out, json.load(fh)


class Duplicates(StorageBase):
    def test_4k_copy_is_not_a_duplicate(self):
        rc, out, rep = self.audit()
        self.assertEqual(rep["duplicates"], [])
        self.assertEqual([(c["title"], sorted(x["instance"] for x in c["copies"])) for c in rep["copies_4k"]],
                         [("Fast Five", ["radarr", "radarr-4k"])])
        self.assertEqual(rep["copies_4k"][0]["gb_4k"], 40.0)
        self.assertEqual(rc, 0, out)
        self.assertIn("4K COPIES (1, expected)", out)

    def test_same_movie_in_two_hd_libraries_is_a_duplicate(self):
        # radarr-archive is protected: read anyway
        self.disney.items = [{"id": 9, "title": "Hacksaw Ridge", "year": 2016, "tmdbId": 324786, "qualityProfileId": 1,
                              "path": "/data/media/archive/Hacksaw Ridge (2016)"}]
        self.disney.files = [{"id": 90, "movieId": 9, "size": 5e9, "mediaInfo": I.mi("x264", "AC3"),
                              "path": "/data/media/archive/Hacksaw Ridge (2016)/Hacksaw Ridge (2016).mkv"}]
        mk(os.path.join(self.md, "media/archive/Hacksaw Ridge (2016)/Hacksaw Ridge (2016).mkv"), 5 * 10 ** 9)
        # a movie with no file in the second library uses no disk: not a duplicate
        self.disney.items.append({"id": 10, "title": "Barbershop", "year": 2002, "tmdbId": 20283, "qualityProfileId": 1})
        rc, out, rep = self.audit()
        self.assertEqual(rc, 1, out)
        self.assertEqual(len(rep["duplicates"]), 1)
        d = rep["duplicates"][0]
        self.assertEqual((d["title"], d["id"]), ("Hacksaw Ridge", 324786))
        self.assertEqual({c["instance"]: c["gb"] for c in d["copies"]}, {"radarr": 9.0, "radarr-archive": 5.0})
        self.assertTrue(all(c["path"] for c in d["copies"]))
        self.assertIn("DUPLICATES (1)", out)

    def test_one_file_in_two_libraries_is_no_second_copy(self):
        f = next(x for x in self.radarr.files if x["movieId"] == self.radarr.items[1]["id"])
        self.disney.items = [dict(self.radarr.items[1], id=9)]
        self.disney.files = [dict(f, id=90, movieId=9)]
        rc, out, rep = self.audit()
        d = rep["duplicates"][0]
        self.assertTrue(d["one_file"])
        self.assertEqual((d["gb"], [c["shared"] for c in d["copies"]]), (9.0, [["radarr-archive"], ["radarr"]]))
        self.assertIn("no second copy", out)
        rows = [r for r in T.read_storage_files(self.model.state_dir)["files"] if r.get("shared")]
        self.assertEqual(sorted((r["lib"], r["shared"]) for r in rows),
                         [("radarr", ["radarr-archive"]), ("radarr-archive", ["radarr"])])

    def test_a_file_that_is_gone_from_the_disk_is_no_copy(self):
        """review of 1.2.1: both Sonarrs list the episode, one of them long after its file went"""
        sep = {"id": 5, "title": "Example Keep Show", "year": 2002, "tvdbId": 1001, "qualityProfileId": 1, "path": "/data/media/b/Keep"}
        name = os.path.basename(next(f["relativePath"] for f in self.sonarr.files if f["seriesId"] == 1))
        self.clients["sonarr-kids"] = (T.MemArr("sonarr", [], [], [], version="4.0.20", items=[sep], files=[
            {"id": 50, "seriesId": 5, "seasonNumber": 1, "size": 2e9, "relativePath": name}]), "sonarr", "4.0.20")
        self.disney.items = [{"id": 9, "title": "Hacksaw Ridge", "year": 2016, "tmdbId": 324786, "qualityProfileId": 1,
                              "path": "/data/media/archive/Hacksaw"}]
        self.disney.files = [{"id": 90, "movieId": 9, "size": 5e9, "path": "/data/media/archive/Hacksaw/Hacksaw.mkv"}]

        n_ = next(f["id"] for f in self.sonarr.files if f["seriesId"] == 1)
        held = {f["id"]: k for k, f in enumerate((f for f in self.sonarr.files if f["seriesId"] == 1), 1)}
        self.sonarr.episodes = [{"seriesId": 1, "seasonNumber": 1, "episodeNumber": k, "episodeFileId": i} for i, k in held.items()]
        self.clients["sonarr-kids"][0].episodes = [{"seriesId": 5, "seasonNumber": 1, "episodeNumber": held[n_], "episodeFileId": 50}]

        def rows(k):
            return sorted(r["lib"] for r in T.read_storage_files(self.model.state_dir)["files"] if r.get(k))
        rc, out, rep = self.audit()
        self.assertEqual((rep["duplicates"], rc), ([], 0))
        self.assertIn("not found in the storage folders, so not counted as a copy: radarr-archive 1 file(s), sonarr-kids 1 file(s)", out)
        self.assertEqual((rows("gone"), rows("unchecked")), (["radarr-archive", "sonarr-kids"], []))
        # they are there, but empty or cut short: no copies either
        for size in (0, MB):
            mk(os.path.join(self.md, "media/b/Keep", name), size)
            mk(os.path.join(self.md, "media/archive/Hacksaw/Hacksaw.mkv"), size)
            rc, out, rep = self.audit()
            self.assertEqual((rep["duplicates"], rc), ([], 0))
            self.assertIn("empty or not the size its app gives, so not counted as a copy: radarr-archive 1 file(s), sonarr-kids 1", out)
            self.assertEqual((rows("gone"), rows("unchecked")), (["radarr-archive", "sonarr-kids"], []))
        # the files are there: two real second copies, checked
        mk(os.path.join(self.md, "media/b/Keep", name), 2 * 10 ** 9)
        mk(os.path.join(self.md, "media/archive/Hacksaw/Hacksaw.mkv"), 5 * 10 ** 9)
        _, out, rep = self.audit()
        self.assertEqual([(d["id"], [c.get("unchecked") for c in d["copies"]]) for d in rep["duplicates"]],
                         [(324786, [None, None]), (1001, [None, None])])
        self.assertNotIn("not found in the storage folders", out)
        # only one of the two has a storage folder: nobody can look whether they are one file, whatever the names are
        self.clients["sonarr-kids"][0].items[0]["path"] = "/elsewhere/Keep"
        for other in (name, name.replace(".mkv", ".WEB.mkv")):
            self.clients["sonarr-kids"][0].files[0]["relativePath"] = other
            _, out, rep = self.audit()
            self.assertEqual([d["id"] for d in rep["duplicates"]], [324786])
            self.assertIn("(set the other's under Settings → General → Folders), so not counted as a copy: sonarr 2 file(s), sonarr-kids 1 file(s)", out)
            rs = T.read_storage_files(self.model.state_dir)["files"]
            self.assertEqual(S.copies_left_out_words(rs), "3 files not counted as a copy here: 3 of a title where only one library has a "
                                                          "storage folder (set the other's under Settings → General → Folders).")
        self.assertEqual(S.copies_left_out_words([{"gone": True}, {}, {"gone": "cut"}]),       # an older list says no reason
                         "2 files not counted as a copy here: 1 not found in the storage folders, 1 empty or not the size its app gives.")
        # none has one: both still named, and they say nobody looked
        self.model.c.pop("storage")
        _, _, rep = self.audit()
        self.assertEqual([[c.get("unchecked") for c in d["copies"]] for d in rep["duplicates"]], [[True, True]] * 2)

    def test_one_file_seen_through_two_file_systems_is_no_second_copy(self):
        """such as /mnt/user and /mnt/disk1: another device and inode for the same file"""
        f = next(x for x in self.radarr.files if x["movieId"] == self.radarr.items[1]["id"])
        self.disney.items = [dict(self.radarr.items[1], id=9)]
        self.disney.files = [dict(f, id=90, movieId=9, path="/disk1/" + f["path"][len("/data/"):])]
        self.model.c["storage"]["path_map"]["/disk1"] = os.path.realpath(self.md) + "-disk1"
        with other_mount(os.path.realpath(self.md), os.path.realpath(self.md) + "-disk1"):
            rc, out, rep = self.audit()
        self.assertEqual(rep["duplicates"], [])
        self.assertIn("seen through a second mount, so not counted as a copy: radarr 1 file(s), radarr-archive 1 file(s)", out)
        groups = S.storage_copies(T.read_storage_files(self.model.state_dir)["files"])
        self.assertNotIn(self.radarr.items[1]["tmdbId"], [g["id"] for g in groups])

    def test_whose_files_were_not_found(self):
        """1.2.10 (102)"""
        def rows(lib, *gone, tmdb=1):
            return [{"lib": lib, "app": "radarr", "tmdb": tmdb + i, **({"gone": g} if g else {})} for i, g in enumerate(gone)]
        a = rows("radarr", "", "")
        self.assertEqual(S.copies_left_out_words(a + rows("radarr-b", "gone", "gone")),
                         "2 files not counted as a copy here: 2 not found in the storage folders (radarr-b 2 of 2). "
                         "Is the storage folder of radarr-b mounted, or was the file deleted? Check, then run the Storage check again.")
        one = S.copies_left_out_words(a + rows("radarr-b", "gone", ""))
        self.assertIn("(radarr-b 1 of 2)", one)
        self.assertNotIn("mounted", one)
        # its files of a title that no other library has don't count, found or not
        self.assertEqual(S.copies_left_out_words(a + rows("radarr-b", "gone", "") + rows("radarr-b", "", "", tmdb=50)), one)
        self.assertNotIn("mounted", S.copies_left_out_words(a + rows("radarr-b", "cut", "unread")))

    def test_two_files_shared_in_pairs_are_not_one_file(self):
        def per(*libs):
            return {n: {"app": "radarr", "items": [{"id": 1, "title": "Quarry Lane", "year": 2015, "tmdbId": 77}],
                        "files": [({"id": 1}, {"id": 1, "size": 9e9, "relativePath": "q.mkv"})]} for n in libs}
        pairs = {(a, 1): [b] for a, b in ("ab", "ba", "cd", "dc")}
        (d,), _ = T.storage_duplicates(per(*"abcd"), None, pairs)
        self.assertNotIn("one_file", d)
        self.assertEqual(d["gb"], 18.0)                       # two files, each once (1.2.10)
        mixed = per(*"abc")
        mixed["c"]["files"][0][1]["size"] = 8e9
        (m,), _ = T.storage_duplicates(mixed, None, pairs)
        self.assertEqual(([c["gb"] for c in m["copies"]], m["gb"]), ([9.0, 9.0, 8.0], 17.0))
        self.assertFalse(any("whole" in c for c in d["copies"]))
        (d,), _ = T.storage_duplicates(per(*"ab"), None, pairs)
        self.assertEqual((d["one_file"], d["gb"]), (True, 9.0))
        (d,), _ = T.storage_duplicates(per(*"abc"), None, {(x, 1): sorted(set("abc") - {x}) for x in "abc"})
        self.assertTrue(d["one_file"])

    def test_same_series_by_tvdb(self):
        self.sonarr4 = T.MemArr("sonarr", [], [], [], version="4.0.20",
                                items=[{"id": 5, "title": "Example Keep Show", "year": 2002, "tvdbId": 1001,
                                        "qualityProfileId": 1, "path": "/x/Example Keep Show"}],
                                files=[{"id": 50, "seriesId": 5, "seasonNumber": 1, "size": 2e9, "relativePath": os.path.basename(next(
                                    f["relativePath"] for f in self.sonarr.files if f["seriesId"] == 1))}])
        self.clients["sonarr-kids"] = (self.sonarr4, "sonarr", "4.0.20")
        self.sonarr.episodes = [{"seriesId": 1, "seasonNumber": 1, "episodeNumber": 1, "episodeFileId": next(
            f["id"] for f in self.sonarr.files if f["seriesId"] == 1)}]
        self.sonarr4.episodes = [dict(self.sonarr.episodes[0], seriesId=5, episodeFileId=50)]
        self.model.c.pop("storage")                                  # with folders for one of them, neither is a copy
        rc, out, rep = self.audit()
        self.assertEqual([(d["app"], d["id"]) for d in rep["duplicates"]], [("sonarr", 1001)])
        self.assertEqual(rc, 1)
        # 1.2.8: a Sonarr that doesn't tell the episodes: nobody knows, so nothing is a second copy
        get = self.sonarr4.get
        for bad in (RuntimeError("down"), {"message": "x"}, []):
            def answer(p, *a, bad=bad, **k):
                if not p.startswith("/episode?"):
                    return get(p, *a, **k)
                if isinstance(bad, Exception):
                    raise bad
                return bad
            with mock.patch.object(self.sonarr4, "get", answer):
                rc, out, rep = self.audit()
            self.assertEqual((rep["duplicates"], rc), ([], 0), bad)
            self.assertEqual("sonarr-kids didn't say which episodes the files of 1 series hold" in out, bad != [], bad)
            self.assertEqual([r["eps"] for r in T.read_storage_files(self.model.state_dir)["files"] if r["lib"] == "sonarr-kids"], [[]])

    def test_sonarr_says_which_episodes_a_file_holds(self):
        """1.2.8 (101): "S01E01 Folge2" holds episode 2 too, and its name says so to nobody. The copy that lacks it is no reason
        to let the file go, on any of the three pages"""
        def names(a, b, held):
            """a, b: the two libraries' file names; held: {(library, file number): its episodes}"""
            per, clients = {}, {}
            for n, i, fs in (("tv", 1, a), ("kids", 2, b)):
                it = {"id": i, "title": "Quarry Lane", "year": 2015, "tvdbId": 777, "path": f"/{n}/Quarry Lane"}
                per[n] = {"app": "sonarr", "error": None, "items": [it], "files": [
                    (it, {"id": k, "size": 9 * MB, "seasonNumber": 1, "relativePath": f"Season 1/{x}.mkv"}) for k, x in enumerate(fs, 1)]}
                arr = T.MemArr("sonarr", [], [], [], version="4.0.20", items=[it], files=[])
                arr.episodes = [{"seriesId": i, "seasonNumber": 1, "episodeNumber": e, "episodeFileId": k}
                                for (lib, k), es in held.items() if lib == n for e in es]
                clients[n] = (arr, "sonarr", "4")
            self.assertEqual(T.storage_episodes(per, clients), {})
            rows = T.storage_files_rows(per)
            by = next(iter(T.copies_by_title(json.loads(json.dumps(rows))).values()))        # as it is saved and read again
            return T.storage_duplicates(per)[0], sum(len(rs) for rs, _own in T.copies_rule("sonarr", by)["twice"].values())
        for x in ("S01E01 Folge2", "S01E01 Part2", "S01E01 pt2", "S01E01 und zwei", "S01E01"):
            got = names([x], ["S01E01"], {("tv", 1): (1, 2), ("kids", 1): (1,)})
            self.assertEqual([c.get("only") for d in got[0] for c in d["copies"]] or got[0], [], x)
        self.assertEqual(names(["S01E01 Folge2"], ["S01E01 Folge2"], {("tv", 1): (1, 2), ("kids", 1): (1, 2)})[1], 1)
        d, n = names(["S01E01"], ["S01E01"], {("tv", 1): (1,), ("kids", 1): (1,)})
        self.assertEqual((len(d), n), (1, 1))
        d, n = names(["S01E01"], ["S01E01"], {("tv", 1): (1,), ("kids", 1): (2,)})
        self.assertEqual((d, n), ([], 0))
        self.assertEqual(names(["S01E01"], ["S01E01"], {("tv", 1): (1,)}), ([], 0))       # the other Sonarr named none for its file
        # what Sonarr says never makes a copy of a name that says something else
        d, n = names(["S01E01 und 02"], ["S01E01"], {("tv", 1): (1,), ("kids", 1): (1,)})
        self.assertEqual((d, n), ([], 1))                    # only the plain one is held by the other, never the file that may hold more
        self.assertEqual(names(["S01E01", "S01E02"], ["S01E01-E02"], {("tv", 1): (1,), ("tv", 2): (2,), ("kids", 1): (1, 2)})[1], 1)      # the smaller one goes

    def test_the_check_itself_looks_for_damaged_files(self):
        """1.2.8 (124): through the command, not the function alone"""
        with mock.patch.object(T, "storage_damaged") as marks:
            self.audit()
        self.assertEqual(marks.call_count, 1)
        self.assertIn("radarr", marks.call_args.args[0])

    def test_only_a_series_kept_twice_costs_a_read(self):
        asked = []
        per = {n: {"app": "sonarr", "error": None, "items": [], "files": [
            ({"id": i, "tvdbId": i if i < 3 else 10000 * k + i}, {"id": i, "size": 1}) for i in range(1, 2001)]} for k, n in enumerate(("a", "b"), 1)}
        arr = mock.Mock(get=lambda p: asked.append(p) or [])
        T.storage_episodes(per, {n: (arr, "sonarr", "4") for n in per})
        self.assertEqual(sorted(asked), ["/episode?seriesId=1"] * 2 + ["/episode?seriesId=2"] * 2)
        # 1.2.8 (L4-7): one that hangs is asked once; an error for one series says nothing of the next
        for err, n in ((TimeoutError("timed out"), 1), (RuntimeError("GET /episode: HTTP 500"), 2)):
            arr = mock.Mock(get=mock.Mock(side_effect=err))
            self.assertEqual(T.storage_episodes(per, {n: (arr, "sonarr", "4") for n in per}), {"a": ["?"] * 2, "b": ["?"] * 2})
            self.assertEqual(arr.get.call_count, 2 * n, err)
            self.assertEqual({tuple(f["eps"]) for d in per.values() for it, f in d["files"] if "eps" in f}, {()})

    def test_a_series_split_between_libraries_is_no_duplicate(self):
        def per(a, b):
            return {n: {"app": "sonarr", "items": [{"id": 1, "title": "Quarry Lane", "year": 2015, "tvdbId": 777}],
                        "files": [({"id": 1}, {"id": k, "size": 1e9, "seasonNumber": s, "relativePath":
                                               f"Season {s}/Quarry Lane - S{s:02d}E{e:02d}{x}.mkv"})
                                  for k, (s, e, x) in enumerate(eps)]} for n, eps in (("sonarr", a), ("sonarr-b", b))}
        one, two = [(1, 1, ""), (1, 2, "")], [(2, 1, ""), (2, 2, "")]
        self.assertEqual(T.storage_duplicates(per(one, two)), ([], []))
        (d,), _ = T.storage_duplicates(per(one, one[1:] + two))
        self.assertEqual([c.get("only") for c in d["copies"]], ["season 1 (1 file)", "season 2 (2 files)"])
        self.assertNotIn("names", d["copies"][0])
        # a double episode against its two single files is the same episodes
        (d,), _ = T.storage_duplicates(per(one, [(1, 1, "-E02")]))
        self.assertEqual([c.get("only") for c in d["copies"]], [None, None])

    STYLES = ("S01E01-02-03", "S01E01.S01E02.S01E03", "S01E01E02E03", "S01E01-E02-E03", "S01E01-03", "S01E01-E03",
              "S01E01 - E03", "s01e01-e02-e03", "S01E01-S01E03", "S01E01 - S01E03", "S01E01+E02+E03", "S01E01 & E02 & E03", "S01E01+02+03")

    def test_every_multi_episode_name_style_of_sonarr_is_read_whole(self):
        """1.1.10: three of the six styles were read as episode 1 only, so To fix could advise deleting the one file that
        held episodes 2 and 3. Every reader of episode names gives the same answer"""
        three = {(1, 1), (1, 2), (1, 3)}
        for x in self.STYLES:
            n = f"Quarry Lane (2015) - {x} - Dawn WEBDL-1080p.mkv"
            self.assertEqual(T.name_episodes(n), (1, [1, 2, 3]), x)
            self.assertEqual(T._episodes_named("/tv/a/" + n), three, x)
            self.assertEqual(T._name_episodes("/tv/a/" + n), three, x)
            self.assertEqual(T.files_kept_twice([(1, n)], [(1, "Quarry Lane - S01E01.mkv")]), [False], x)
            self.assertEqual(T.files_kept_twice([(1, n)], [(1, f"S01E0{e}.mkv") for e in (1, 2, 3)]), [True], x)

    def test_other_numbers_in_a_name_are_not_episodes(self):
        for x, want in (("S01E05-720p.mkv", (1, [5])), ("S01E05-10bit.mkv", (1, [5])), ("S01E05-480.mkv", (1, [5])),
                        ("S01E05 - 24 Hours 1080p.mkv", (1, [5])), ("S01E05-1080p-x265.mkv", (1, [5])),
                        ("S2012E05-E06.mkv", (2012, [5, 6])), ("S01E03E01.mkv", (1, [1, 3])),
                        ("S01E01-10.Things.I.Hate.1080p.mkv", (1, list(range(1, 11)))), ("S01E01-10.1080p.WEB.mkv", (1, list(range(1, 11)))),
                        ("Movie.2019.1080p.mkv", None), ("", None), (None, None)):
            self.assertEqual(T.name_episodes(x), want, x)
        self.assertEqual(T.files_kept_twice([(1, "S01E10.S02E01.mkv")], [(1, "S01E10.mkv")]), [False])

    def test_a_long_range_is_never_its_first_episode_only(self):
        """1.1.10 recheck N1: any word after the range, even the extension, made it episode 1, so the only copy of the
        others looked kept twice"""
        for x, last in (("Show.S01E01-12.mkv", 12), ("Show.S01E01-08.mp4", 8), ("Show - S01E01-12 Pilot.mkv", 12),
                        ("Show.S01E01-12.iNTERNAL.1080p.mkv", 12), ("Show.S01E01-12.EXTENDED.1080p.mkv", 12),
                        ("Show - S01E01-12.mkv", 12)):
            self.assertEqual(T.name_episodes(x), (1, list(range(1, last + 1))), x)
            self.assertEqual(T.files_kept_twice([(1, x)], [(1, "Show - S01E01.mkv")]), [False], x)

    def test_a_number_that_may_begin_the_title_proves_no_other_episode(self):
        """finding 14, the other way round: episode 1, "10 Things...", doesn't hold episode 5"""
        other = [(1, "Show.S01E01-10.Things.I.Hate.1080p.mkv")]
        self.assertEqual(T.files_kept_twice([(1, "S01E01.mkv"), (1, "S01E05.mkv")], other), [True, False])
        self.assertEqual(T.files_kept_twice([(1, "S01E05.mkv")], [(1, "Show.S01E01-10.mkv")]), [True])

    def test_no_copy_is_called_a_duplicate_when_it_alone_holds_an_episode(self):
        def per(kids):
            return {n: {"app": "sonarr", "items": [{"id": 1, "title": "Quarry Lane", "year": 2015, "tvdbId": 777,
                                                    "path": f"/{n}/Quarry Lane"}],
                        "files": [({"id": 1}, {"id": i, "size": 9 * MB, "seasonNumber": 1, "relativePath": f"Season 1/{x}.mkv"})
                                  for i, x in enumerate(v, 1)]}
                    for n, v in (("tv", ["S01E01", "S01E04"]), ("kids", [kids]))}
        for x in self.STYLES:
            self.assertEqual(T.storage_duplicates(per(x))[0], [], x)
        self.assertEqual(len(T.storage_duplicates(per("S01E01"))[0]), 1)       # a real duplicate is still named

    TITLED = ("S01E05 - Dawn 24",)
    ONE_MORE = ("S01E01 und 02", "S01E01 et 02", "S01E01 y 02", "S01E01 Pilot + 02 Two", "S01E01 Pilot 02", "S01E01.und.02",
                "S01E01_und_02", "S01E01 (Pilot + 02 Two)", "S01E01 und 02v2", "1x01 und 02", "S01E01 Pilot, 02 1080p",
                "S01E01 2019 und 02")

    # joined on where the title isn't read: after a technical word, in a bracket, or without a space
    JOINED = ("S01E01 1080p und 02", "S01E01 DVD + 02", "S01E01 [und 02]", "S01E01 {+02}", "S01E01 und02", "S01E01 und 02a",
              "S01E01 Pilot WEB-DL & 02", "S01E01 [1080p] et 02", "S01E01 720p +02v2")

    def test_a_number_joined_on_anywhere_may_be_one_more_episode(self):
        lone = [(1, "Quarry Lane - S01E01.mkv")]
        for ext in (".mkv", ""):
            for x in self.JOINED:
                n = f"Quarry Lane - {x}{ext}"
                self.assertEqual(T.files_kept_twice([(1, n)], lone), [False], x)
                self.assertEqual(T.files_kept_twice([(1, n)], [(1, "S01E01E02.mkv")]), [False], x)
            for x in ("DD+ 5.1", "DDP+5.1", "HDR10+ 10bit", "DDP5.1 Atmos DV HDR10+ H 265", "1080p+DV", "WEB-DL DD+ 7.1 x265",
                      "[HDR10+][EAC3 5.1]"):
                self.assertEqual(T.files_kept_twice([(1, f"Quarry Lane - S01E01 {x}{ext}")], lone), [True], x)

    def test_the_signs_in_a_title_count(self):
        """review of 1.2.1: "Chapter 9 (2)" was the same title as "Chapter 9 (1)\""""
        n = "Quarry Lane - S02E01 - {} [WEBDL-1080p].mkv".format
        for a, b in (("Chapter 9 (2)", "Chapter 9 (1)"), ("Pilot 02-04", "Pilot 02 04"), ("Chapter 9 [+02]", "Chapter 9"),
                     ("Pilot 02/04", "Pilot 02-04")):
            for x, y in ((a, b), (b, a)):
                self.assertEqual(T.files_kept_twice([(2, n(x))], [(2, n(y))]), [False], (x, y))
        for a in ("Chapter 9", "Pilot 02-04", "Chapter 9 (2)"):
            self.assertEqual(T.files_kept_twice([(2, n(a))], [(2, n(a).replace("1080p", "720p"))]), [True], a)

    def test_only_a_file_of_the_apps_own_season_is_the_same_episode(self):
        """review of 1.2.1: one app has "S01E13" in season 2, the other in season 1: two different episodes"""
        one = "Quarry Lane - S01E13{}.mkv".format
        for x in ("", " - Chapter 9"):
            self.assertEqual(T.files_kept_twice([(2, one(x))], [(1, one(x))]), [False])
            self.assertEqual(T.files_kept_twice([(2, one(x))], [(2, one(x)), (1, one(x))]), [True])

    def test_a_number_in_the_title_may_be_one_more_episode(self):
        """1.2.1: "S01E01 und 02" was read as episode 1 alone, so it looked kept twice beside a lone S01E01. Names with and
        without an extension (a release's ends in ".02")"""
        lone = [(1, "Quarry Lane - S01E01.mkv")]
        for ext in (".mkv", ""):
            for x in self.ONE_MORE + ("S01E01-E02 und 03",):
                self.assertEqual(T.files_kept_twice([(1, f"Quarry Lane - {x}{ext}")], lone + [(1, "S01E02.mkv")][:x.count("-E02")]),
                                 [False], x)
            for x in ("S01E01 1080p", "S01E01 2019", "S01E01 DD5.1", "S01E01 DDP 5.1 H 264", "S01E01 10bit", "S01E01 10 bit",
                      "S01E01 1080p-GRP2", "S01E01 Pilot (1)", "S01E01 Pilot (Part 2)", "S01E01 Pilot Part 1",
                      "S01E01 WEB-DL 5.1", "S01E01 Pilot (2019) [Bluray-1080p][DTS 5.1][x265]-G4"):
                self.assertEqual(T.files_kept_twice([(1, f"Quarry Lane - {x}{ext}")], lone), [True], x)
        self.assertEqual(T.files_kept_twice([(1, "S01E1000 und 1001.mkv")], [(1, "S01E1000.mkv")]), [False])

    def test_the_same_title_with_a_number_is_still_a_second_copy(self):
        mine = [(2, "Quarry Lane - S02E01 - Chapter 9 [WEBDL-1080p]-ONE.mkv")]
        for other, want in (("Quarry.Lane.S02E01.Chapter.9.720p.WEB.x264-TWO.mp4", True), ("Quarry Lane - S02E01.mkv", False),
                            ("Quarry Lane - S02E01 - Chapter 10.mkv", False), ("Quarry Lane - S02E02 - Chapter 9.mkv", False),
                            ("Quarry Lane - S02E01 - Chapter.mkv", False), ("Quarry Lane - S02E01 - Chapter + 9.mkv", False)):
            self.assertEqual(T.files_kept_twice(mine, [(2, other)]), [want], other)

    def test_no_reader_offers_more_for_a_name_that_may_hold_one_more(self):
        """1.2.1: each reader whose answer can lead to a delete, a move or a removal"""
        def lib(n, names):
            return {"app": "sonarr", "items": [{"id": 1, "title": "Quarry Lane", "year": 2015, "tvdbId": 777, "path": f"/{n}/Quarry Lane"}],
                    "files": [({"id": 1}, {"id": i, "size": 9 * MB, "seasonNumber": 1, "relativePath": f"Season 1/{x}"})
                              for i, x in enumerate(names, 1)]}
        old = {"instance": "tv", "item": 1, "season": 1, "title": "Quarry Lane", "old_path": "/x/S01E02.mkv"}
        for x in self.ONE_MORE + self.JOINED:
            n, one = f"Quarry Lane (2015) - {x}.mkv", "Quarry Lane (2015) - S01E01.mkv"
            # To fix and Storage: the library with the longer file is never the one that can go
            for d in T.storage_duplicates({"tv": lib("tv", [n]), "kids": lib("kids", [one])})[0]:
                self.assertEqual([c.get("only") for c in d["copies"] if c["instance"] == "tv"], ["season 1 (1 file)"], x)
            # Quarantine: no second copy
            self.assertIsNone(T.second_copy_of(f"/tv/Quarry Lane/{n}", [f"/tv/Quarry Lane/{one}"], False, "Quarry Lane", 2015), x)
            # the episodes it surely holds stay as they were: the queue, import and integrity readers
            self.assertEqual(T.name_episodes(n), (1, [1]), x)
            self.assertEqual(T._episodes_named(n), {(1, 1)}, x)
            self.assertFalse(T._file_holds_episode(n, 1, 2), x)
            self.assertEqual(T.integrity_followups({}, {f"/x/{n}": {"ok": True, "at": 9}}, {f"/x/{n}": ("tv|1|1", 9)}, {"tv"},
                                                   {"tv|1|1": dict(old, since=1, failed_at=1)}, 10)[1], [], x)

    def forms(self):
        # a name's form -> (every episode of season 1 the file may hold, or None: not known; the ones it surely holds)
        ONE, FIVE, RANGE = frozenset({1}), frozenset({5}), frozenset(range(1, 11))
        return {
            **{x: (frozenset({1, 2, 3}),) * 2 for x in self.STYLES + ("1x01-1x02-1x03", "1x01-03", "1x01x02x03", "1x01-x03",
                                                                 "1x01.1x02.1x03")},
            **{x: (frozenset({e}),) * 2 for e in (1, 5) for x in (f"S01E0{e}", f"s01e0{e}", f"S01.E0{e}", f"1x0{e}", f"1X0{e}")},
            **{x: (FIVE, FIVE) for x in ("S01E05.1080p.WEB.x264-GRP", "S01E05-720p", "S01E05 [2160p][10bit]", "S01E05.4K",
                                         "S01E05-10bit", "S01E05 (2019)", "S01E05v2", "1x05.x264-GRP",
                                         "1x05 [1920x1080]", "1x05.720p.DD5.1x265")},
            **{x: (RANGE, RANGE) for x in ("S01E01-10", "S01E01-E10", "S01E01-10.1080p.WEB", "S01E01-10 [1080p]",
                                           "S01E01-10 - Dawn", "S01E01-S01E10", "1x01-10", "1x01-1x10")},
            **{f"S01E01-10{x}": (RANGE, ONE) for x in (
                ".Things.I.Hate", ".5.Weeks", ".000.BC", " (Part 1)", "'s.End", ", Again", "-Sided", ".\u00c9mile", ".EXTENDED.1080p",
                " Pilot")},
            "1x01-10.Things": (RANGE, ONE), "S01E01-02-10.Things": (RANGE, ONE), "S01E01+10.Things": (RANGE, ONE),
            **{f"S01E01{x}": (frozenset(range(1, 6)), ONE) for x in (
                ",05", "_05", " & 05", " - 05", "-05v2", "~E05", " to E05", " to 05", "\u2013E05", "\u201305", " \u2014 05", "-5")},
            # 1.2.1: a number on its own in the title may be one more episode
            **{x: (frozenset({5, 24}), FIVE) for x in self.TITLED}, **{x: (frozenset({1, 2}), ONE) for x in self.ONE_MORE + self.JOINED},
            "S01E01-60": (frozenset(range(1, 61)), ONE), "S01E01-60-E02": (frozenset(range(1, 61)), ONE), "1x01,05": (RANGE, ONE), "1x01 - 05": (RANGE, ONE),
            # four-digit episodes, and a second mark that isn't joined in a known way (recheck N6, N7)
            **{x: (frozenset(range(998, 1011)),) * 2 for x in ("S01E0998-1010", "S01E998-1010", "S01E998-E1010", "1x998-1010")},
            **{x: (frozenset({1000, 1001}),) * 2 for x in ("S01E1000-1001", "1x1000-1001", "S01E1000-1001 [1080p]")},
            "S01E1000-1001.Things": (frozenset({1000, 1001}), frozenset({1000})),
            **{x: (frozenset({e}),) * 2 for e in (998, 1000) for x in (f"S01E{e:04d}", f"S01E{e}-1080p", f"1x{e}")},
            **{x: (FIVE, FIVE) for x in ("S01E05.2019", "S01E05-2019", "S01E05 1280x720", "S01E05v2.1080p", "S01E05 - Episode 5")},
            **{f"S01E01{x}": (frozenset(range(1, 6)), ONE) for x in (
                "v2-E05", "v2-05", "-ep05", " ep05", "x05", " bis E05", "-1080p-E05", "a-05", ".2019.E05", " Dawn 1x05", "-2019-E05")},
            **{x: (frozenset(range(1, 6)), frozenset({1, 5})) for x in (
                "S01E01\u2013S01E05", "S01E01 to S01E05", "S01E01~S01E05", "1x01 to 1x05", "S01E01 Dawn S01E05", "S01E01E05",
                "S01E01v2-S01E05")},
            **{x: (frozenset(range(1, 61)), frozenset({1, 60})) for x in ("S01E01-S01E60", "S01E01-E60")},
            **{x: (frozenset({1, 5}),) * 2 for x in ("S01E01.S01E05", "S01E01+E05", "S01E01 & E05", "S01E01,E05")},
            **{x: (None, frozenset()) for x in ("101", "105", "001", "Dawn", "2019-05-06", "S01", "Season 1", "", "1920x1080",
                                                "x264", "DD5.1x264")}}

    def test_held_only_when_the_other_copy_has_every_episode(self):
        """1.1.10 recheck N5: every name form against every other, both ways round. Wrong here is delete advice for the only
        copy of an episode; a duplicate that goes unnamed costs disk space alone"""
        def name(x):
            return f"Quarry Lane - {x}.mkv"

        def title(x):                                   # what follows the episode, however it is spaced
            return re.findall(r"[^\W_]+|[+&]", re.sub(r"^(?:S01E|1x)\d\d|1080p", "", x))
        numbered = self.ONE_MORE + self.TITLED
        for a, (may, _s) in self.forms().items():
            for b, (_m, sure) in self.forms().items():
                got = T.files_kept_twice([(1, name(a))], [(1, name(b))])
                if a in numbered and b in numbered and title(a) == title(b):    # the same title: the same episodes
                    self.assertEqual(got, [True], a)
                elif may is None or not may <= sure:
                    self.assertEqual(got, [False], (a, b))
                elif may == _s:                                 # a clear name against one that surely has it all
                    self.assertEqual(got, [True], (a, b))

    def test_1x05_is_read_like_s01e05(self):
        for x, want in (("Show - 1x05.mkv", (1, [5])), ("Show - 1x05-06.mkv", (1, [5, 6])), ("Show - 1x05-1x06.mkv", (1, [5, 6])),
                        ("Show - 1x05 1920x1080.x264.mkv", (1, [5])), ("Show 1920x1080.mkv", None), ("Show 5.1x264.mkv", None),
                        ("Show.S01E05.4x10.mkv", (1, [5]))):
            self.assertEqual(T.name_episodes(x), want, x)
        self.assertEqual(T.episodes_in_name("Show.S01E05.4x10.mkv"), [(1, 5)])         # a title's 4x10 beside a real one

    def test_a_range_over_two_seasons_is_not_known(self):
        for e in ("02", "03"):
            self.assertEqual(T.files_kept_twice([(1, f"S01E01-S02E{e}.mkv")], [(1, "S01E01.mkv"), (2, f"S02E{e}.mkv")]), [False])

    def test_three_libraries_say_which_one_holds_everything(self):
        """1.1.10 recheck N8: every file of each is in one of the others, and still a whole copy can't always go"""
        def dup(*libs):
            return T.storage_duplicates({f"sonarr-{k}": {
                "app": "sonarr", "items": [{"id": 1, "title": "Quarry Lane", "year": 2015, "tvdbId": 777}],
                "files": [({"id": 1}, {"id": e, "size": 1e9, "seasonNumber": 1, "relativePath": f"Quarry Lane - S01E{e:02d}.mkv"})
                          for e in eps]} for k, eps in enumerate(libs)})[0][0]
        for libs, full, split in ((((1, 2), (1,), (2,)), [True, None, None], None),
                                  (((1, 2), (1, 3), (2, 3)), [None] * 3, True), (((1, 2), (1, 2)), [True, True], None),
                                  (((1, 2), (2, 3)), [None, None], None), (((1,), (1, 2), (3,)), [None, None], True)):
            d = dup(*libs)
            self.assertEqual(([c.get("all") for c in d["copies"]], d.get("split")), (full, split), libs)

    def test_a_file_whose_episodes_are_not_known_is_never_kept_twice(self):
        self.assertEqual(T.files_kept_twice([(1, "Quarry Lane - 001.mkv"), (4, "x.mkv")], [(1, "S01E09.mkv")]),
                         [False, False])
        self.assertEqual(T.files_kept_twice([(None, "a.mkv")], [(1, "S01E01.mkv")]), [False])
        self.assertEqual(T.files_kept_twice([(1, "S01E01.mkv")], [(None, "a.mkv")]), [False])
        self.assertEqual(T.files_kept_twice([(1, "S01E01.mkv")], []), [False])


class Space(StorageBase):
    def test_by_codec_and_variant(self):
        rc, out, rep = self.audit()
        r = rep["space"]["radarr"]
        self.assertEqual(r["files"], 3)
        self.assertEqual(r["gb"], 25.0)
        self.assertEqual(r["by_codec"], {"x264": 16.0, "x265": 9.0})
        # Hacksaw Ridge sits in profile 2, "1080p · Lossless"
        self.assertEqual(r["by_variant"], {"Standard": 16.0, "Lossless": 9.0})
        self.assertEqual(rep["space"]["sonarr"]["gb"], 4.2)
        self.assertIn("radarr-4k", rep["space"])            # protected libraries are read too
        self.assertIn("by codec:   x264 16.0 GB, x265 9.0 GB", out)

    def test_without_a_storage_block_nothing_is_walked(self):
        del self.model.c["storage"]
        calls = []
        real = os.scandir
        os.scandir = lambda p=".": calls.append(p) or real(p)
        try:
            rc, out, rep = self.audit()
        finally:
            os.scandir = real
        self.assertEqual(rc, 0, out)
        self.assertFalse(rep["fs"]["ran"])
        self.assertIn("no storage block", out)
        self.assertFalse([c for c in calls if str(c).startswith(self.md)])


class FileSystem(StorageBase):
    def setUp(self):
        StorageBase.setUp(self)
        movies = os.path.join(self.md, "media", "movies")
        self.old = time.time() - 40 * DAY
        self.stray = mk(os.path.join(movies, "Stray (1999)", "Stray.1999.1080p.mkv"), 60 * MB, self.old)
        mk(os.path.join(movies, "Small (2000)", "small.mkv"), 10 * MB)                      # under 50 MB
        mk(os.path.join(movies, "Fast Five (2011)", "Sample", "fast.five.sample.mkv"), 80 * MB)   # sample folder
        mk(os.path.join(movies, "Fast Five (2011)", "Extras", "Making Of.mkv"), 80 * MB)        # extras folder
        mk(os.path.join(movies, "Fast Five (2011)", "Fast Five-trailer.mkv"), 80 * MB)          # Plex local trailer
        mk(os.path.join(movies, "Stray (1999)", "Stray.nfo"), 60 * MB)                        # not video
        # the Usenet folders, also under a library root: never walked
        for root in (self.md, movies):
            for sub in ("complete", "incomplete"):
                mk(os.path.join(root, "usenet", sub, "movies", "Big.Download.mkv"), 900 * MB)
        mk(os.path.join(movies, "complete", "Other.mkv"), 900 * MB)

    def test_untracked_and_the_usenet_folders_are_never_walked(self):
        before = tree(self.md)
        listed, stated = [], []
        real_scandir, real_lstat, real_stat = os.scandir, os.lstat, os.stat
        os.scandir = lambda p=".": listed.append(str(p)) or real_scandir(p)
        os.lstat = lambda p, *a, **k: stated.append(str(p)) or real_lstat(p, *a, **k)
        os.stat = lambda p, *a, **k: stated.append(str(p)) or real_stat(p, *a, **k)
        try:
            rc, out, rep = self.audit()
        finally:
            os.scandir, os.lstat, os.stat = real_scandir, real_lstat, real_stat
        self.assertEqual(rc, 1, out)
        un = rep["fs"]["untracked"]
        self.assertEqual([os.path.basename(x["path"]) for x in un], ["Stray.1999.1080p.mkv"])
        self.assertEqual(un[0]["instances"], ["radarr"])
        self.assertEqual(un[0]["age_days"], 40)
        self.assertEqual(un[0]["gb"], 0.06)
        touched = [p for p in listed + stated if "usenet" in p.split(os.sep) or os.sep + "complete" in p
                   or os.sep + "incomplete" in p]
        self.assertEqual(touched, [])
        self.assertTrue(listed)                    # the library was walked
        self.assertEqual(tree(self.md), before)    # nothing deleted, moved, renamed or touched
        self.assertEqual([w for c in self.clients.values() for w in c[0].writes], [])
        self.assertIn("UNTRACKED", out)
        self.assertIn("nothing was deleted, moved or renamed", out)

    def test_a_root_inside_the_usenet_folders_is_refused(self):
        self.radarr.rootfolder = [{"path": "/data/usenet/complete"}]
        self.sonarr.rootfolder = []
        listed = []
        real = os.scandir
        os.scandir = lambda p=".": listed.append(str(p)) or real(p)
        try:
            rc, out, rep = self.audit()
        finally:
            os.scandir = real
        self.assertFalse([p for p in listed if "usenet" in p])
        self.assertIn("inside the Usenet folders: never walked", out)
        self.assertEqual(rep["fs"]["untracked"], [])

    def test_sab_path_map_targets_are_never_walked(self):
        dl = os.path.join(self.md, "downloads")
        mk(os.path.join(dl, "complete", "x.mkv"), 900 * MB)
        self.radarr.rootfolder = [{"path": "/data"}]
        self.sonarr.rootfolder = []
        self.model.c["sab"] = {"url": "http://sab:8080", "api_key_env": "SAB_API_KEY",
                               "path_map": {"/downloads": dl}}
        rc, out, rep = self.audit()
        self.assertFalse([x for x in rep["fs"]["untracked"] if x["path"].startswith(dl)])

    def test_untracked_skipped_when_a_library_is_not_read(self):
        def boom(path):
            raise RuntimeError("HTTP 500")
        self.disney.get = boom
        rc, out, rep = self.audit()
        self.assertEqual(rep["fs"]["untracked"], [])
        self.assertIn("radarr-archive not read", out)

    def test_a_read_only_library_that_is_down_is_not_read_either(self):
        mk(os.path.join(self.md, "media", "movies", "Stray (2001)", "Stray (2001).mkv"), 60 * MB)
        for k in ("unreachable", "unreachable_ro"):
            up = {n: c for n, c in self.clients.items() if n != "radarr-archive"}

            def connect(model, only=None):
                model.unreachable, model.unreachable_ro = [], []
                setattr(model, k, ["radarr-archive"])
                return up
            with mock.patch.object(T, "connect", connect):
                rc, out, rep = self.audit()
            self.assertEqual(rep["fs"]["untracked"], [], k)
            self.assertIn("radarr-archive not read", " ".join(rep["fs"]["notes"]), k)

    def test_wrong_path_map_reports_nothing(self):
        for i in range(12):
            mk(os.path.join(self.md, "media", "movies", f"M{i}", f"m{i}.mkv"), 60 * MB)
        for f in self.radarr.files:
            f["path"] = f["path"].replace("/data/", "/elsewhere/")
        rc, out, rep = self.audit()
        self.assertEqual(rep["fs"]["untracked"], [])
        self.assertIn("storage.path_map is probably wrong", out)

    def test_not_hardlinked(self):
        tor = os.path.join(self.md, "torrents", "movies")
        f = self.radarr.files[0]                             # Fast Five, 2 MB on disk here
        f["sceneName"] = "Fast.Five.2011.1080p.BluRay.x264-LEGACY264"
        lib = os.path.join(self.md, f["path"][len("/data/"):])
        mk(os.path.join(tor, f["sceneName"], f["sceneName"] + ".mkv"), int(f["size"]))
        # Hacksaw Ridge: the torrent copy is a hardlink of the library file: fine
        h = self.radarr.files[1]
        hl = os.path.join(self.md, h["path"][len("/data/"):])
        os.makedirs(os.path.join(tor, "Hacksaw"))
        os.link(hl, os.path.join(tor, "Hacksaw", os.path.basename(hl)))
        # same size, different name: not counted
        mk(os.path.join(tor, "Unrelated.mkv"), 2 * MB)
        self.model.c["storage"]["torrent_roots"] = [os.path.join(self.md, "torrents")]
        rc, out, rep = self.audit()
        nl = rep["fs"]["not_linked"]
        self.assertEqual([x["path"] for x in nl], [lib])
        self.assertEqual(nl[0]["instance"], "radarr")
        self.assertEqual(rep["fs"]["not_linked_count"], 1)
        self.assertEqual(rc, 1)
        self.assertIn("NO HARDLINK", out)

    def test_qbit_path_map_is_the_default_torrent_root(self):
        tor = os.path.join(self.md, "torrents")
        f = self.radarr.files[2]
        mk(os.path.join(tor, os.path.basename(f["path"])), int(f["size"]))
        self.model.c["qbit"] = {"url": "http://qb:8080", "path_map": {"/data": tor}}
        rc, out, rep = self.audit()
        self.assertEqual([os.path.basename(x["torrent"]) for x in rep["fs"]["not_linked"]],
                         [os.path.basename(f["path"])])

    def test_a_torrent_root_holding_the_library_never_matches_a_file_to_itself(self):
        # qBittorrent mounted on the whole share: the library is under the torrent root
        self.model.c["qbit"] = {"url": "http://qb:8080", "path_map": {"/data": self.md}}
        rc, out, rep = self.audit()
        self.assertEqual(rep["fs"]["not_linked"], [], rep["fs"]["not_linked"])

    def test_qbit_torrent_roots_come_before_its_path_map(self):
        tor = os.path.join(self.md, "torrents")
        f = self.radarr.files[2]
        mk(os.path.join(tor, os.path.basename(f["path"])), int(f["size"]))
        self.model.c["qbit"] = {"url": "http://qb:8080", "path_map": {"/data": self.md}, "torrent_roots": [tor]}
        rc, out, rep = self.audit()
        self.assertEqual([os.path.basename(x["torrent"]) for x in rep["fs"]["not_linked"]],
                         [os.path.basename(f["path"])])

    def test_torrent_walk_prunes_complete_and_incomplete(self):
        tor = os.path.join(self.md, "downloads")
        mk(os.path.join(tor, "complete", "x.mkv"), 2 * MB)
        mk(os.path.join(tor, "incomplete", "y.mkv"), 2 * MB)
        self.model.c["storage"]["torrent_roots"] = [tor]
        seen = []
        real = T.os.scandir

        def spy(path):
            seen.append(str(path))
            return real(path)
        T.os.scandir = spy
        try:
            self.audit()
        finally:
            T.os.scandir = real
        self.assertFalse([p for p in seen if os.sep + "complete" in p or os.sep + "incomplete" in p], seen)

    def test_recycle_bin(self):
        rb = os.path.join(self.md, "recycle", "radarr")
        mk(os.path.join(rb, "Old (2001)", "old.mkv"), 3 * MB, time.time() - 30 * DAY, sparse=False)
        mk(os.path.join(rb, "new.mkv"), 1 * MB, sparse=False)
        mk(os.path.join(rb, "usenet", "complete", "nope.mkv"), 900 * MB)
        self.radarr.mm["recycleBin"] = "/data/recycle/radarr"
        self.sonarr.mm["recycleBin"] = "/nowhere/recycle"
        rc, out, rep = self.audit()
        b = rep["fs"]["recycle_bins"]["radarr"]
        self.assertEqual((b["files"], b["gb"], b["oldest_days"]), (2, 0.0, 30))
        self.assertIn("not in storage.path_map", rep["fs"]["recycle_bins"]["sonarr"]["note"])
        self.assertTrue(os.path.exists(os.path.join(rb, "new.mkv")))      # never emptied
        self.assertIn("RECYCLE BIN radarr: 0.0 GB in 2 file(s), oldest 30 d", out)

    def test_a_recycle_bin_inside_a_library_folder_is_not_a_list_of_strays(self):
        """1.2.6 (F8-2): what an app deleted or replaced waits there; it is counted as the bin's, once"""
        rb = os.path.join(self.md, "media", "movies", ".recycle")
        mk(os.path.join(rb, "Gone (2001)", "Gone.2001.1080p.mkv"), 70 * MB)
        stray = mk(os.path.join(self.md, "media", "movies", "Stray (1999)", "Stray.1999.1080p.mkv"), 60 * MB)
        _rc, _out, rep = self.audit()
        self.assertEqual(len(rep["fs"]["untracked"]), 2)                                  # no app calls it a bin yet
        self.radarr.mm["recycleBin"] = "/data/media/movies/.recycle/"
        _rc, _out, rep = self.audit()
        self.assertEqual([r["path"] for r in rep["fs"]["untracked"]], [stray])
        self.assertEqual(rep["fs"]["recycle_bins"]["radarr"]["files"], 1)
        # a bin that is the library folder, or holds it, hides nothing
        for b in ("/data/media/movies", "/data/media"):
            self.radarr.mm["recycleBin"] = b
            _rc, _out, rep = self.audit()
            self.assertEqual(len(rep["fs"]["untracked"]), 2, b)
        # nor one that is another library's folder inside this one's
        self.radarr.rootfolder, self.sonarr.rootfolder = [{"path": "/data/media"}], [{"path": "/data/media/movies"}]
        self.radarr.mm["recycleBin"] = "/data/media/movies"
        _rc, _out, rep = self.audit()
        self.assertIn(stray, [r["path"] for r in rep["fs"]["untracked"]])

    def test_parity_check_skips_every_walk(self):
        T.host_guards = lambda model, sw: [{"guard": "parity", "state": "wait", "detail": "parity check 12%"}]
        listed = []
        real = os.scandir
        os.scandir = lambda p=".": listed.append(str(p)) or real(p)
        try:
            rc, out, rep = self.audit()
        finally:
            os.scandir = real
        self.assertFalse(rep["fs"]["ran"])
        self.assertIn("parity check running", rep["fs"]["skipped"])
        self.assertFalse([p for p in listed if p.startswith(self.md)])
        self.assertEqual(rc, 0, out)
        self.assertIn("parity check running: no folder was walked", out)

    def test_a_parity_guard_that_errors_counts_as_running(self):
        def boom(model, sw):
            raise OSError("ssh failed")
        T.host_guards = boom
        rc, out, rep = self.audit()
        self.assertFalse(rep["fs"]["ran"])

    def test_unreadable_parity_says_unknown_not_running(self):
        T.host_guards = lambda model, sw: [{"guard": "parity", "state": "wait",
                                            "detail": "cannot read parity state (/proc/mdstat): no mdResyncPos line"}]
        rc, out, rep = self.audit()
        self.assertFalse(rep["fs"]["ran"])
        self.assertIn("parity state unknown", rep["fs"]["skipped"])
        self.assertNotIn("parity check running", out)

    def test_skip_guards_turns_a_guard_off(self):
        # a server with no Unraid parity: the owner lists it in sweep.skip_guards, and the walk runs
        self.model.c["connection"] = {"method": "local", "cache_pool": "/nonexistent", "mover_pid": None,
                                      "mdstat": "/nonexistent/mdstat"}
        sw = {"skip_guards": ["parity", "mover"]}
        g = {x["guard"]: x for x in T.host_guards(self.model, sw)}
        self.assertEqual((g["parity"]["state"], g["mover"]["state"]), ("n/a", "n/a"))
        self.assertEqual(g["cache"]["state"], "wait")                  # not listed: still fails closed
        self.model.c["sweep"] = sw
        self.assertEqual(T.storage_parity_running(self.model), "")

    def test_max_files_stops_the_walk(self):
        self.model.c["storage"]["max_files"] = 2
        rc, out, rep = self.audit()
        self.assertEqual(rep["fs"]["files_seen"], 2)
        self.assertIn("max_files", rep["fs"]["stopped"])
        self.assertIn("STOPPED WALKING", out)


class Walker(unittest.TestCase):
    def test_nzbget_folders_are_forbidden_like_sabs(self):
        c = {"sab": {"path_map": {"/complete": "/data/sab/done", "_why": "x"}},
             "nzbget": {"path_map": {"/downloads": "/data/nzbget/completed"}}}
        self.assertEqual(T.usenet_client_dirs(c), ["/data/sab/done", "/data/nzbget/completed"])
        self.assertEqual(T.quarantine_forbid(c), ["/data/sab/done", "/data/nzbget/completed"])
        self.assertTrue(T.usenet_forbidden("/data/nzbget/completed/Movie (2020)/m.mkv", T.usenet_client_dirs(c)))

    def test_usenet_forbidden(self):
        self.assertTrue(T.usenet_forbidden("/mnt/user/data/usenet/complete/x"))
        self.assertTrue(T.usenet_forbidden("/m/Usenet"))
        self.assertTrue(T.usenet_forbidden("/dl/complete/x", ["/dl"]))
        self.assertFalse(T.usenet_forbidden("/dl2/complete/x", ["/dl"]))
        self.assertFalse(T.usenet_forbidden("/mnt/user/data/media/movies/Usenet Story (2020)"))


class Config(unittest.TestCase):
    def setUp(self):
        import tempfile, shutil
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        with open(I.CONFIG) as fh:
            self.base = json.load(fh)

    def load(self, storage):
        c = copy.deepcopy(self.base)
        c["storage"] = storage
        p = os.path.join(self.tmp, "c.json")
        I.wjson(p, c)
        return T.Model(config_path=p, need_overlay=False)

    def test_good_block_loads(self):
        m = self.load({"path_map": {"/data": "/host/media"}, "torrent_roots": ["/host/torrents"],
                       "video_ext": [".mkv", "mp4"], "max_files": 1000, "_why": "comment"})
        self.assertEqual(T._storage_conf(m)["video_ext"], (".mkv", ".mp4"))

    def test_bad_blocks_stop_the_run(self):
        for bad in ({"path_map": {"/a": "/b"}, "max_file": 3}, {}, {"path_map": {}}, {"path_map": {"/a": 1}},
                    {"path_map": {"/a": "/b"}, "torrent_roots": "/t"}, {"path_map": {"/a": "/b"}, "max_files": 0},
                    {"path_map": {"/a": "/b"}, "max_files": True}, {"path_map": {"/a": "/b"}, "video_ext": []},
                    ["/a"]):
            with self.assertRaises(T.Abort, msg=bad):
                self.load(bad)

    def test_main_exits_2_on_a_config_problem(self):
        c = copy.deepcopy(self.base)
        c["storage"] = {"path_map": {"/a": "/b"}, "nope": 1}
        p = os.path.join(self.tmp, "c.json")
        I.wjson(p, c)
        import contextlib
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(T.main(["--config", p, "storage-audit"]), 2)
        self.assertIn("unknown storage key", err.getvalue())

    def test_example_block_is_valid(self):
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json")) as fh:
            ex = json.load(fh)["_storage_example"]
        m = self.load({k: v for k, v in ex.items()})
        self.assertTrue(T._storage_conf(m)["path_map"])


if __name__ == "__main__":
    unittest.main()
