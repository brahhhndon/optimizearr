"""The Storage page and its extras: the quarantine browser and Empty expired…
(a destructive write: off by default, a danger confirm with a tick box checked by the page and arrtool, capped, every
file re-checked right before its unlink, journaled, never outside a dated quarantine folder, never Usenet), integrity
coverage per library, the space-hogs explorer and copies side by side (read-only; the existing Stage: Prefer smaller and
Delete the file… buttons). Offline, in temp folders. Run: python3 -m unittest discover -s tests -v"""
import argparse, datetime, errno, json, os, re, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_storage_audit as SA  # noqa: E402

TODAY = datetime.date(2026, 12, 8)
QD = ".optimizearr-quarantine"


def touch(p, data="x" * 64):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        fh.write(data)
    return p


def moved(state_dir, *rows):
    """journal the moves that brought files into the quarantine: (the file there, its kept files or None)"""
    p = os.path.join(state_dir, "journals", "actions-20261101.jsonl")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a") as fh:
        for f, kept in rows:
            st = os.lstat(f)
            q = {"batch": "qr20261101000000abcd", "src": "/data/x.mkv", "dst": f, "size": st.st_size, "mtime": int(st.st_mtime)}
            fh.write(json.dumps({"at": "2026-11-01T00:00:00", "phase": "ok",
                                 "quarantine": q if kept is None else dict(q, kept_files=kept)}) + "\n")


class Conf(unittest.TestCase):
    def test_defaults_and_checks(self):
        c = T.quarantine_conf({})
        self.assertFalse(c["cleanup_enabled"])                          # off by default
        self.assertEqual(c["expire_days"], 30)
        self.assertEqual(T.quarantine_conf({"quarantine": {"expire_days": 2}})["expire_days"], 7)   # never under 7
        self.assertFalse(T.quarantine_conf_errors({"quarantine": {"cleanup_enabled": False, "expire_days": 7}}))
        for bad in ({"expire_days": 6}, {"expire_days": 5000}, {"expire_days": True}, {"expire_days": "30"},
                    {"cleanup_enabled": 1}, {"cleanup_enabled": "yes"}):
            self.assertTrue(T.quarantine_conf_errors({"quarantine": bad}), bad)

    def test_it_is_a_danger_action_and_never_a_job(self):
        self.assertIn("quarantine-expire", T.DANGER_ACTIONS)
        self.assertIn("quarantine-expire", T.PREVIEW_ACTIONS)
        self.assertIn("quarantine-expire", S.CLIENT_UNDERSTOOD)
        for lst in (S.RUN_NOW, S.JOB_ARGS, S.WEBHOOK_JOBS, S.JOB_ORDER):
            self.assertNotIn("quarantine-expire", lst)
        self.assertFalse(any("quarantine" in " ".join(a) for a in S.JOB_ARGS.values()))


class Expire(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "data")
        self.q = os.path.join(self.root, QD)
        self.old = touch(os.path.join(self.q, "20261101", "movies", "Old (2001)", "old.mkv"))
        self.old2 = touch(os.path.join(self.q, "20261101", "movies", "Other", "other.mkv"))
        self.young = touch(os.path.join(self.q, "20261205", "tv", "y.mkv"))
        self.outside = touch(os.path.join(self.root, "movies", "Keep (2020)", "keep.mkv"))
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c.update(storage={"path_map": {"/data": self.root}},
                        quarantine={"cleanup_enabled": True, "max_per_confirm": 2})
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.jpath = os.path.join(self.m.state_dir, "journals", "actions-20261208.jsonl")
        self.out = []
        self.kept = touch(os.path.join(self.root, "movies", "Old (2001)", "Old (2001) [1080p].mkv"))
        moved(self.m.state_dir, (self.old, [self.kept]), (self.old2, [self.kept]))

    def act(self, ids, understood=False):
        args = argparse.Namespace(do="quarantine-expire", target=",".join(ids), preview=False, understood=understood)
        return T.act_quarantine(self.m, args, self.jpath, lambda **r: self.out.append(r))

    def go(self, ids, preview=False, understood=False):
        args = argparse.Namespace(do="quarantine-expire", target=",".join(ids), preview=preview, understood=understood)
        return T.act_quarantine_expire(self.m, args, self.jpath, lambda **r: self.out.append(r), today=TODAY)

    def ids(self, *ps):
        return [T.quarantine_id(p) for p in ps]

    def journal(self):
        with open(self.jpath) as fh:
            return [json.loads(x) for x in fh]

    def test_the_press_never_deletes_one_the_page_left_alone(self):
        """1.2.8 (151): its kept copy was away just for the page. The press sends the page's own list"""
        away = self.kept + ".away"
        moved(self.m.state_dir, (self.old, [self.kept]), (self.old2, [self.kept + ".2"]))
        os.rename(touch(self.kept + ".2"), away)
        ids = self.ids(self.old, self.old2)
        self.go(ids, preview=True)
        pv = self.out[-1]["preview"]
        self.assertEqual([r["ok"] for r in pv["rows"]], [True, False])
        target = S.client_confirm_target({"do": "quarantine-expire", "target": ",".join(ids)}, pv)
        os.rename(away, self.kept + ".2")
        self.go(target.split(","), understood=True)
        self.assertEqual((os.path.exists(self.old), os.path.exists(self.old2)), (False, True))

    def test_inventory(self):
        os.makedirs(os.path.join(self.q, "notadate"))
        os.makedirs(os.path.join(self.q, "20261399"))                          # not a real date
        os.symlink(os.path.join(self.root, "movies"), os.path.join(self.q, "20261001"))   # a symlinked day folder
        inv = T.quarantine_inventory([self.root], (), TODAY, 30)
        self.assertEqual([(f["day"], f["age_days"], f["expired"], f["files"]) for f in inv],
                         [("20261101", 37, True, 2), ("20261205", 3, False, 1)])
        self.assertEqual(inv[0]["bytes"], 128)
        self.assertEqual(sorted(r["rel"] for r in inv[0]["rows"]),
                         ["movies/Old (2001)/old.mkv", "movies/Other/other.mkv"])
        self.assertFalse(any(self.outside == r["path"] for f in inv for r in f["rows"]))
        few = T.quarantine_inventory([self.root], (), TODAY, 30, list_max=1)
        self.assertFalse(few[0]["listed_all"])
        self.assertEqual(few[0]["files"], 2)                                    # counted even when not listed

    def test_refusals(self):
        why = lambda p, **kw: T.quarantine_expire_refusal(p, [self.root], kw.get("forbid", ()), TODAY, 30)[2]  # noqa
        self.assertEqual(why(self.old), "")
        self.assertIn("not past", why(self.young))
        self.assertIn("never deleted", why(self.outside))                       # outside the quarantine
        self.assertIn("never deleted", why(touch(os.path.join(self.q, "loose.mkv"))))        # not in a dated folder
        self.assertIn("never deleted", why(touch(os.path.join(self.q, "2026x101", "a.mkv"))))
        self.assertIn("absolute", why("movies/x.mkv"))
        self.assertIn("never deleted", why(os.path.join(self.q, "20261101", "..", "..", "movies", "Keep (2020)",
                                                        "keep.mkv")))
        os.symlink(self.outside, os.path.join(self.q, "20261101", "link.mkv"))
        self.assertIn("symlink", why(os.path.join(self.q, "20261101", "link.mkv")))
        os.symlink(os.path.join(self.root, "movies"), os.path.join(self.q, "20261101", "dirlink"))
        self.assertIn("symlink", why(os.path.join(self.q, "20261101", "dirlink", "Keep (2020)", "keep.mkv")))
        for sub in ("usenet/complete", "Usenet/Incomplete"):
            self.assertIn("Usenet", why(touch(os.path.join(self.q, "20261101", sub, "u.mkv"))))
        sab = os.path.join(self.root, "sabdl")
        self.assertIn("Usenet", why(touch(os.path.join(sab, QD, "20261101", "s.mkv")), forbid=[sab]))
        os.makedirs(os.path.join(self.q, "20261101", "folder.mkv"))
        self.assertIn("not a file", why(os.path.join(self.q, "20261101", "folder.mkv")))

    def test_off_by_default(self):
        self.m.c["quarantine"].pop("cleanup_enabled")
        with self.assertRaises(T.Abort):
            self.go(self.ids(self.old), understood=True)
        self.m.c["quarantine"]["enabled"] = True                               # the move switch doesn't turn it on
        with self.assertRaises(T.Abort):
            self.go(self.ids(self.old), understood=True)
        self.assertTrue(os.path.exists(self.old))

    def test_no_media_roots_deletes_nothing(self):
        self.m.c.pop("storage")
        self.m.c["quarantine"].pop("roots", None)
        with self.assertRaisesRegex(T.Abort, "no media roots"):
            self.go(self.ids(self.old), understood=True)
        self.assertTrue(os.path.exists(self.old))

    def refuse(self, paths):
        real = T.quarantine_expire_refusal
        return mock.patch.object(T, "quarantine_expire_refusal", lambda p, *a, **k: (
            (None, None, "changed since") if p in paths else real(p, *a, **k)))

    def test_it_waits_for_another_delete(self):
        """1.2.6: else a Replace beside it could take the kept copy right after it was looked for, and both files are gone"""
        real, ids = T._run_lock, self.ids(self.old)
        with real(T.state_path(self.m, "delete-file.lock")) as held, mock.patch.object(T, "_run_lock", lambda p, wait=0: real(p)):
            self.assertTrue(held)
            with self.assertRaisesRegex(T.Abort, "another file is being deleted right now"):
                self.act(ids, understood=True)
            self.assertTrue(os.path.exists(self.old))
            T.act_quarantine(self.m, argparse.Namespace(do="quarantine-expire", target=ids[0], preview=True, understood=False),
                             self.jpath, lambda **r: self.out.append(r))                                  # only a look
        os.unlink(self.kept)                                                    # what the other press deleted meanwhile
        with self.assertRaisesRegex(T.Abort, "none of them may be deleted"):
            self.act(ids, understood=True)
        self.assertTrue(os.path.exists(self.old))

    def test_a_kept_copy_that_failed_the_integrity_scan_is_none(self):
        """1.2.6: the only good copy could go while the scan had already found the kept one damaged"""
        st = os.stat(self.kept)
        key, words = f"{st.st_size}:{int(st.st_mtime)}", "failed the last integrity scan: this may be your only good copy"
        cache = os.path.join(self.m.state_dir, T.INTEGRITY_CACHE)
        for case, row, bad in (("fails", {"ok": False, "kind": "decode_errors", "key": key}, True),
                               ("fails, no length", {"ok": False, "kind": "zero_duration", "key": key}, True),
                               ("changed since: size", {"ok": False, "kind": "decode_errors", "key": f"1:{int(st.st_mtime)}"}, False),
                               ("changed since: time", {"ok": False, "kind": "decode_errors", "key": f"{st.st_size}:1"}, False),
                               ("couldn't check", {"ok": False, "kind": "timeout", "key": key}, False),
                               ("plays", {"ok": True, "key": key}, False),
                               ("no scan", None, False)):
            with self.subTest(case):
                if row:
                    with open(cache, "w") as fh:
                        json.dump({self.kept: row}, fh)
                else:
                    os.unlink(cache)
                self.go(self.ids(self.old), preview=True)
                r = self.out[-1]["preview"]["rows"][0]
                self.assertEqual((r["ok"], words in r["why"]), (not bad, bad))
                inv = T.quarantine_mark_kept(T.quarantine_inventory([self.root], (), TODAY, 30), os.path.dirname(self.jpath))
                self.assertEqual([words in x["stays"] for f in inv if f["expired"] for x in f["rows"]], [bad, bad])
                if bad:
                    with self.assertRaisesRegex(T.Abort, words):
                        self.go(self.ids(self.old), understood=True)
                    self.assertTrue(os.path.exists(self.old))
        self.go(self.ids(self.old), understood=True)
        self.assertFalse(os.path.exists(self.old))

    def test_a_refused_row_is_kept_and_the_others_go(self):
        with self.refuse({self.old2}):
            self.go(self.ids(self.old, self.old2), understood=True)
        self.assertFalse(os.path.exists(self.old))
        self.assertTrue(os.path.exists(self.old2))
        self.assertIn("1 refused", self.out[-1]["message"])

    def test_every_row_refused_deletes_nothing(self):
        with self.refuse({self.old, self.old2}):
            with self.assertRaisesRegex(T.Abort, "none of them may be deleted"):
                self.go(self.ids(self.old, self.old2), understood=True)
        self.assertTrue(os.path.exists(self.old) and os.path.exists(self.old2))
        self.assertFalse(os.path.exists(self.jpath))

    def test_an_unlink_error_is_journaled_and_the_file_kept(self):
        def fail(path, st):
            raise OSError(errno.EACCES, "Permission denied")
        with mock.patch.object(T, "_unlink_checked", fail):
            self.go(self.ids(self.old), understood=True)
        self.assertTrue(os.path.exists(self.old))
        self.assertEqual([r["phase"] for r in self.journal()], ["attempt", "error"])
        self.assertIn("not deleted", self.out[-1]["message"])

    def test_preview_tick_box_delete_journal_and_empty_folders(self):
        self.go(self.ids(self.old), preview=True)
        p = self.out[-1]["preview"]
        self.assertEqual((p["rows"][0]["ok"], p["rows"][0]["day"], p["expire_days"]), (True, "20261101", 30))
        self.assertTrue(os.path.exists(self.old))                              # a preview deletes nothing
        with self.assertRaises(T.Abort):                                       # the danger confirm's tick box
            self.go(self.ids(self.old))
        self.assertTrue(os.path.exists(self.old))
        self.go(self.ids(self.old), understood=True)
        self.assertFalse(os.path.exists(self.old))
        self.assertFalse(os.path.exists(os.path.dirname(self.old)))            # its empty folder went too
        self.assertTrue(os.path.exists(self.old2))                             # the day folder still holds one
        self.assertTrue(os.path.isdir(os.path.join(self.q, "20261101")))
        j = self.journal()
        self.assertEqual([r["phase"] for r in j], ["attempt", "ok"])
        self.assertEqual((j[0]["quarantine_delete"]["path"], j[0]["quarantine_delete"]["size"]), (self.old, 64))
        self.assertIn("Deleted 1 expired file", self.out[-1]["message"])
        self.go(self.ids(self.old2), understood=True)
        self.assertFalse(os.path.exists(os.path.join(self.q, "20261101")))     # the day folder, now empty, went
        self.assertTrue(os.path.isdir(self.q))                                 # never above it
        self.assertTrue(os.path.exists(self.young) and os.path.exists(self.outside))

    def test_only_expired_ids_from_the_quarantine_and_the_cap(self):
        for ids in (self.ids(self.young), self.ids(self.outside), ["0123456789abcdef"], ["/etc/passwd"],
                    [self.old], self.ids(self.old, self.old)):
            with self.assertRaises(T.Abort, msg=ids):
                self.go(ids, understood=True)
        third = touch(os.path.join(self.q, "20261001", "c.mkv"))
        with self.assertRaises(T.Abort):                                       # cap 2
            self.go(self.ids(self.old, self.old2, third), understood=True)
        self.assertTrue(all(os.path.exists(p) for p in (self.old, self.old2, third, self.young, self.outside)))
        self.m.c["quarantine"]["max_per_confirm"] = 500                        # past the hard max: capped at 100
        self.assertEqual(T.quarantine_conf(self.m)["max_per_confirm"], T.QUARANTINE_HARD_MAX)

    def test_each_file_is_checked_again_right_before_its_unlink(self):
        calls = []
        real = T.quarantine_expire_refusal

        def spy(path, *a, **kw):
            calls.append(path)
            return real(path, *a, **kw)
        with mock.patch.object(T, "quarantine_expire_refusal", spy):
            self.go(self.ids(self.old), understood=True)
        self.assertEqual(calls, [self.old, self.old])                          # at the confirm and right before
        # a file swapped after the check is left alone (another inode): _unlink_checked refuses it
        st = os.lstat(self.old2)
        os.remove(self.old2)
        touch(self.old2, "new")
        with self.assertRaises(OSError):
            T._unlink_checked(self.old2, st)
        self.assertTrue(os.path.exists(self.old2))

    def test_a_refusal_at_send_time_is_reported_and_journals_nothing(self):
        real = T.quarantine_expire_refusal
        n = []

        def second_time_refuses(path, *a, **kw):
            n.append(path)
            return real(path, *a, **kw) if len(n) == 1 else (None, None, "a folder on its path is a symlink")
        with mock.patch.object(T, "quarantine_expire_refusal", second_time_refuses):
            self.go(self.ids(self.old), understood=True)
        self.assertTrue(os.path.exists(self.old))
        self.assertIn("not deleted", self.out[-1]["message"])
        self.assertFalse(os.path.exists(self.jpath))

    def test_cmd_act_dispatch(self):
        with self.assertRaises(T.Abort):                                       # through act_quarantine, off switch
            self.m.c["quarantine"]["cleanup_enabled"] = False
            self.act(self.ids(self.old), understood=True)
        self.assertTrue(os.path.exists(self.old))

    def stays(self, words, *kept, path=None):
        """the preview and the press both leave the file, with these words"""
        path = path or self.old
        self.go(self.ids(path), preview=True)
        row = self.out[-1]["preview"]["rows"][0]
        self.assertFalse(row["ok"], row)
        self.assertIn(words, row["why"])
        with self.assertRaisesRegex(T.Abort, "none of them may be deleted"):
            self.go(self.ids(path), understood=True)
        self.assertTrue(os.path.exists(path))

    def test_the_last_copy_is_never_deleted(self):
        body = "x" * 64
        os.remove(self.kept)
        self.stays("is not there any more: this may be your only copy")
        touch(self.kept, "")
        self.stays("is empty")
        os.remove(self.kept)
        touch(self.kept, "x")
        self.stays("far smaller")
        os.remove(self.kept)
        os.symlink(self.old, self.kept)
        self.stays("is a link")
        os.remove(self.kept)
        os.link(self.old, self.kept)
        self.stays("same file")
        os.remove(self.kept)
        touch(self.kept, body)
        self.go(self.ids(self.old), understood=True)                           # whole again: it may go
        self.assertFalse(os.path.exists(self.old))
        self.assertTrue(os.path.exists(self.kept))

    def test_every_kept_file_it_rests_on_must_be_there(self):
        second = touch(os.path.join(self.root, "tv", "S01E02.mkv"))
        moved(self.m.state_dir, (self.old, [self.kept, second]))
        os.remove(second)
        self.stays("S01E02.mkv")

    def test_not_known_is_a_no(self):
        for kept in (None, [], "a.mkv", [3]):                                  # an orphan's move, or one by an older version
            moved(self.m.state_dir, (self.old, kept))
            self.stays("no kept copy of it is on record")
        moved(self.m.state_dir, (self.old, [self.kept]))
        touch(self.old, "another file at that place")
        self.stays("no kept copy of it is on record")
        shutil.rmtree(os.path.join(self.m.state_dir, "journals"))              # by hand, or the journals are gone
        self.stays("no kept copy of it is on record", path=self.old2)

    def test_the_kept_copy_is_looked_at_again_right_before(self):
        real, n = T.quarantine_expire_refusal, []

        def lost_meanwhile(path, *a, **kw):
            n.append(path)
            if len(n) == 2:
                os.remove(self.kept)
            return real(path, *a, **kw)
        with mock.patch.object(T, "quarantine_expire_refusal", lost_meanwhile):
            self.go(self.ids(self.old), understood=True)
        self.assertTrue(os.path.exists(self.old))
        self.assertIn("may be your only copy", self.out[-1]["message"])

    def test_a_file_with_another_link_frees_nothing(self):
        with open(self.old, "wb") as fh:
            fh.truncate(300 * 10 ** 6)
        os.truncate(self.kept, 300 * 10 ** 6)
        moved(self.m.state_dir, (self.old, [self.kept]))
        os.link(self.old, os.path.join(self.tmp, "other-link.mkv"))
        self.go(self.ids(self.old), understood=True)
        self.assertIn("(0.0 GB freed)", self.out[-1]["message"])


class Rows(unittest.TestCase):
    def test_file_row_hours_and_fields(self):
        it = {"id": 3, "title": "Film", "year": 2020, "tmdbId": 77, "runtime": 120}
        f = {"id": 9, "size": 9e9, "path": "/data/movies/Film/f.mkv", "customFormatScore": -150,
             "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080}},
             "mediaInfo": {"videoCodec": "x264", "runTime": "1:30:00", "audioCodec": "DTS", "audioChannels": 5.1,
                           "videoDynamicRangeType": "HDR10", "resolution": "1920x1080"}}
        r = T.storage_file_row("radarr", "radarr", it, f)
        self.assertEqual((r["hours"], r["codec"], r["score"], r["tmdb"], r["hdr"], r["audio"], r["res"]),
                         (1.5, "x264", -150, 77, "HDR10", "DTS 5.1", "1920x1080"))
        f2 = dict(f, mediaInfo={})
        self.assertEqual(T.storage_file_row("radarr", "radarr", it, f2)["hours"], 2.0)          # the runtime
        dur = {"/host/movies/Film/f.mkv": 5400.0}
        self.assertEqual(T.storage_file_row("radarr", "radarr", it, f2, dur, {"/data": "/host"})["hours"], 1.5)

    def test_integrity_coverage_per_library(self):
        tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        paths = [touch(os.path.join(tmp, "m", f"{i}.mkv")) for i in range(3)]
        os.utime(paths[2], (1_000_000, 1_000_000))          # the oldest: probed last (new imports go first)
        per = {"a": {"app": "radarr", "files": [({"id": 1}, {"id": 1, "path": "/d/m/0.mkv"}),
                                                ({"id": 2}, {"id": 2, "path": "/d/m/1.mkv"})]},
               "b": {"app": "radarr", "files": [({"id": 3}, {"id": 3, "path": "/d/m/2.mkv"})]}}

        def run(args, **kw):
            return subprocess.CompletedProcess(args, 0, '{"format": {"duration": "60"}}', "")
        rep, cache = T.integrity_scan(per, {"/d": tmp}, {}, "ffprobe", dict(T.INTEGRITY_DEFAULTS, files_per_run=2),
                                      run=run)
        self.assertEqual(rep["per_library"], {"a": {"files": 2, "checked": 2}, "b": {"files": 1, "checked": 0}})
        rep, cache = T.integrity_scan(per, {"/d": tmp}, cache, "ffprobe", dict(T.INTEGRITY_DEFAULTS), run=run)
        self.assertEqual(rep["per_library"]["b"], {"files": 1, "checked": 1})
        self.assertEqual(len(paths), 3)


class AuditWritesTheFileList(SA.StorageBase):
    def test_storage_files(self):
        self.audit()
        d = T.read_storage_files(self.model.state_dir)
        libs = {r["lib"] for r in d["files"]}
        self.assertIn("radarr-4k", libs)                                       # protected libraries are read too
        r4 = next(r for r in d["files"] if r["lib"] == "radarr-4k")
        self.assertEqual((r4["title"], r4["size"], r4["tmdb"], r4["codec"]), ("Fast Five", 40e9, 51497, "x265"))
        self.assertTrue(all(set(r) >= {"lib", "app", "item", "file", "size", "hours", "path"} for r in d["files"]))


def row(lib, app, item, file, title, size, codec="x264", hours=2.0, **kw):
    return dict({"lib": lib, "app": app, "item": item, "file": file, "title": title, "year": 2020, "season": None,
                 "tmdb": kw.pop("tmdb", None), "tvdb": None, "size": size, "hours": hours, "codec": codec,
                 "video": codec, "res": "1920x1080", "hdr": "", "audio": "AC3 6", "score": 10, "points": "same", "quality": "Bluray-1080p",
                 "path": f"/data/{lib}/{title}/{title}.mkv"}, **kw)


class Page(SC.Page):
    def files(self, rows):
        os.makedirs(self.svc.state_dir, exist_ok=True)
        m = argparse.Namespace(state_dir=self.svc.state_dir)
        with mock.patch.object(T, "state_path", lambda model, *p: os.path.join(model.state_dir, *p)):
            T.write_storage_files(m, rows)

    def get(self, url, ck=None):
        code, body, _ = self.req("GET", url, ck)
        self.assertEqual(code, 200, url)
        return body.decode()

    def test_nav_icon_intro_and_empty_states(self):
        self.start()
        self.assertIn(("/storage", "Storage"), S.NAV)
        self.assertIn(S.nav_icon("/storage"), S.UI_ICONS)
        self.assertIn("Storage", S.PAGE_INTRO)
        self.assertIn("Storage", S.PAGE_TOOLS)
        for v, empty in (("hogs", "No file list yet"), ("copies", "No file list yet"),
                         ("integrity", "No integrity scan yet")):
            self.assertIn(empty, self.get(f"/storage?view={v}"), v)       # the empty state, not the intro's "yet"
        self.assertIn("no quarantine", self.get("/storage?view=quarantine").lower())
        self.assertIn("Space hogs", self.get("/storage?view=<script>"))             # an unknown view: the default

    def test_hogs_sorts_filters_and_stage_as_efficient(self):
        self.start()
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "tiered"}, "tv": {"app": "sonarr", "mode": "tiered"}}
        self.files([row("kr", "radarr", 1, 11, "Big", 40e9, hours=2.0), row("kr", "radarr", 2, 12, "Small", 2e9),
                    row("kr", "radarr", 3, 13, "Dense <b>", 30e9, hours=1.0, codec="x265"),
                    row("tv", "sonarr", 4, 14, "Show", 5e9, hours=0)])
        with mock.patch.object(S.Service, "overlay_choices", lambda svc: {"kr": ["Keep", "Efficient"]}):
            page = self.get("/storage")
        self.assertLess(page.index(">Big (2020)<"), page.index("Dense &lt;b&gt;"))       # largest first, escaped
        self.assertLess(page.index("Dense &lt;b&gt;"), page.index(">Small (2020)<"))
        self.assertNotIn("Dense <b>", page)
        self.assertIn(">Stage: Efficient</button>", page)                                 # review 3: short on rows
        # r7 review: what Efficient does is in About this list, not a stray line above the table
        self.assertIn("Stage: Efficient makes a title prefer smaller files", page)
        self.assertNotIn("Efficient: this title prefers smaller files.", page)
        self.assertNotIn("effdoes", page)
        self.assertNotIn("Stage: Keep this copy", page)                                   # Efficient only here
        self.assertIn("href='/title?lib=kr&amp;id=1'", page)
        # 1.2.7: a Smallest files library goes further than Efficient already, so its rows don't offer it
        S.set_small_files(self.svc.cfg, "kr", "smallest")
        self.assertTrue(self.svc.libs()["kr"]["small_files"])
        self.assertNotIn("small_files", self.svc.libs()["tv"])
        with mock.patch.object(S.Service, "overlay_choices", lambda svc: {"kr": ["Keep", "Efficient"], "tv": ["Efficient"]}):
            page = self.get("/storage?view=hogs&lib=kr")
            self.assertNotIn(">Stage: Efficient</button>", page)
            self.assertIn(">Stage: Efficient</button>", self.get("/storage?view=hogs&lib=tv"))
        S.set_small_files(self.svc.cfg, "kr", "best")
        page = self.get("/storage?view=hogs&show=gbh")
        self.assertLess(page.index("Dense"), page.index(">Big (2020)<"))                 # 30 GB/h before 20 GB/h
        self.assertNotIn("Show (2020)", page)                   # no run time: not ranked by GB/h
        page = self.get("/storage?view=hogs&show=holdouts")
        self.assertNotIn("Dense", page)                                           # x265 isn't a holdout
        page = self.get("/storage?view=hogs&lib=tv")
        self.assertNotIn(">Big (2020)<", page)
        page = self.get("/storage?view=hogs&sort=title&dir=asc")
        self.assertLess(page.index(">Big (2020)<"), page.index(">Small (2020)<"))

    def test_one_file_two_libraries_list_has_no_delete_button(self):
        self.start()
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "tiered"}, "b": {"app": "radarr", "mode": "tiered"}}
        self.files([row("kr", "radarr", 1, 11, "Film", 9e9, tmdb=77, shared=["b"]),
                    row("b", "radarr", 5, 51, "Film", 9e9, tmdb=77, shared=["kr"])])
        ck = self.set_password()
        page = self.get("/storage?view=copies", ck)
        self.assertNotIn("value='delete-file'", page)
        self.assertIn("one file listed by two libraries", page)
        self.assertNotIn("not counted as a copy here", page)
        self.files([dict(row("kr", "radarr", 1, 11, "Film", 9e9, tmdb=77), gone="half"), dict(row("b", "radarr", 5, 51, "Film", 8e9, tmdb=77), gone="half")])
        half = self.get("/storage?view=copies", ck)
        self.assertIn("2 files not counted as a copy here", half)
        self.assertIn("set the other&#x27;s under <a href='/settings?tab=general#folders'>Settings → General → Folders</a>", half)
        dup = {"app": "radarr", "id": 77, "title": "Film", "year": 2020, "gb": 9, "one_file": True, "copies": [
            {"instance": "kr", "item": 1, "file": 11, "gb": 9, "path": "/m/Film", "shared": ["b"]},
            {"instance": "b", "item": 5, "file": 51, "gb": 9, "path": "/m/Film", "shared": ["kr"]}]}
        with mock.patch.object(self.svc, "report", lambda k: {"at": "2026-01-01T00:00:00", "duplicates": [dup]}
                               if k == "storage" else None):
            items = []
            self.svc._storage_fix_items(lambda *a, **k: items.append((a, k)) or {"id": a[2]})
        self.assertEqual([k.get("acts") for a, k in items], [[]])

    def test_a_series_that_shares_some_files_is_never_deleted_whole(self):
        def ep(lib, item, n, size, **kw):
            return dict(row(lib, "sonarr", item, item * 10 + n, "Show", size, **kw), season=1, tvdb=5,
                        path=f"/data/{lib}/Show/Show.S01E0{n}.mkv")
        g = {"app": "sonarr", "id": 5, "title": "Show", "year": 2020, "copies": {
            "a": [ep("a", 1, 1, 9e9, shared=["b"]), ep("a", 1, 2, 9e9)],
            "b": [ep("b", 2, 1, 9e9, shared=["a"]), ep("b", 2, 2, 3e9)]}}
        self.assertEqual(S.copies_back(g), 3e9)                      # only the episode that is there twice
        self.assertIn("don't delete the whole copy", S.copies_smaller_words(g))
        self.start()
        self.svc.cfg["instances"] = {"a": {"app": "sonarr", "mode": "tiered"}, "b": {"app": "sonarr", "mode": "tiered"}}
        dup = {"app": "sonarr", "id": 5, "title": "Show", "year": 2020, "gb": 30, "copies": [
            {"instance": "a", "item": 1, "gb": 18, "path": "/m/a/Show", "shared": ["b"]},
            {"instance": "b", "item": 2, "gb": 12, "path": "/m/b/Show", "shared": ["a"], "only": "season 2 (1 file)"}]}
        with mock.patch.object(self.svc, "report", lambda k: {"at": "2026-01-01T00:00:00", "duplicates": [dup]}
                               if k == "storage" else None):
            items = []
            self.svc._storage_fix_items(lambda *a, **k: items.append((a, k)) or {"id": a[2]})
        self.assertIn("deletes the other's too", items[0][0][5])
        self.assertEqual(items[0][1]["acts"], [])

    def test_a_movie_with_a_separate_copy_beside_one_shared_file(self):
        """1.2.1: the row said "Don't delete a whole copy" above a button that deletes the separate one"""
        self.start()
        self.svc.cfg["instances"] = {x: {"app": "radarr", "mode": "tiered"} for x in "abcdef"}
        for groups, want, buttons in ((("ab", "c"), "Two of these list one file. Only the separate copy can be deleted.", "c"),
                                      (("abc", "d"), "Three of these list one file. Only the separate copy can be deleted.", "d"),
                                      (("ab", "c", "d"), "Two of these list one file. Only the separate copies can be deleted.", "cd"),
                                      (("ab", "cd", "e"), "Some of these list one file. Only the separate copy can be deleted.", "e"),
                                      (("abc",), "Nothing to delete: ", "")):
            dup = {"app": "radarr", "id": 77, "title": "Film", "year": 2020, "gb": 9, "one_file": len(groups) == 1, "copies": [
                dict({"instance": x, "item": i, "file": i + 10, "gb": 9, "path": "/m/Film"},
                     **({"shared": [y for y in g if y != x]} if len(g) > 1 else {})) for i, (g, x) in
                enumerate(((g, x) for g in groups for x in g), 1)]}
            with mock.patch.object(self.svc, "report", lambda k, d=dup: {"at": "2026-01-01T00:00:00", "duplicates": [d]}
                                   if k == "storage" else None):
                items = []
                self.svc._storage_fix_items(lambda *a, **k: items.append((a, k)) or {"id": a[2]})
            self.assertTrue(items[0][0][5].startswith(want), (groups, items[0][0][5]))
            self.assertEqual([(a["do"], a["instance"]) for a in items[0][1]["acts"]], [("delete-file", x) for x in buttons], groups)

    def fix_rows(self, dup):
        items = []
        with mock.patch.object(self.svc, "report", lambda k: {"at": "2026-01-01T00:00:00", "duplicates": [dup]} if k == "storage" else None):
            self.svc._storage_fix_items(lambda *a, **k: items.append((a, k)) or {"id": a[2]})
        return items

    def test_two_files_in_four_libraries_are_not_called_one_file(self):
        self.start()
        self.svc.cfg["instances"] = {x: {"app": "radarr", "mode": "tiered"} for x in "abcd"}
        rows = [row(x, "radarr", i, i + 10, "Film", 9e9, tmdb=77, shared=[y]) for i, (x, y) in enumerate(("ab", "ba", "cd", "dc"), 1)]
        self.files(rows)
        self.assertNotIn("one file listed by two libraries", self.get("/storage?view=copies"))
        self.files(rows[:2])
        self.assertIn("one file listed by two libraries", self.get("/storage?view=copies"))

    def test_a_copy_nobody_could_look_for_is_named_and_a_gone_one_is_none(self):
        self.start()
        self.svc.cfg["instances"] = {x: {"app": "sonarr", "mode": "tiered"} for x in "ab"}
        said = "Optimizearr can't check that the files of b are on the disk"

        def pair(**kw):
            return [dict(row(x, "sonarr", i, i + 10, "Show", 9e9, **k), season=1, tvdb=5, path=f"/data/{x}/Show/Show.S01E01.mkv")
                    for i, (x, k) in enumerate((("a", {}), ("b", kw)), 1)]
        for kw, there, warned in (({}, True, False), ({"unchecked": True}, True, True), ({"gone": True}, False, False)):
            self.files(pair(**kw))
            page = self.get("/storage?view=copies")
            self.assertEqual(("title?lib=b" in page, said in page), (there, warned), kw)
        for app, file, unchecked, want in (("sonarr", None, True, True), ("sonarr", None, False, False), ("radarr", 11, True, False)):
            self.svc.cfg["instances"] = {x: {"app": app, "mode": "tiered"} for x in "ab"}
            dup = {"app": app, "id": 5, "title": "Show", "year": 2020, "gb": 18, "copies": [
                {"instance": "a", "item": 1, "file": file, "gb": 9, "path": "/m/a"},
                dict({"instance": "b", "item": 2, "file": file, "gb": 9, "path": "/m/b"}, **({"unchecked": True} if unchecked else {}))]}
            (a, k), = self.fix_rows(dup)
            self.assertEqual(a[5].startswith(said), want, (app, unchecked))       # first: a phone folds the rest; a movie's own Delete says it on its confirm page
            self.assertEqual(any(x["do"] == "delete-file" for x in k["acts"]), app == "radarr")

    def test_every_group_on_to_fix_says_that_a_copy_was_not_looked_for(self):
        """review of 1.2.1: the second group of one library had lost the warning, because the first had said it"""
        self.start()
        self.svc.cfg["instances"] = {x: {"app": "sonarr", "mode": "tiered"} for x in "ab"}
        dups = [{"app": "sonarr", "id": n, "title": f"Show {n}", "year": 2020, "gb": 18, "copies": [
            {"instance": "a", "item": n, "gb": 9, "path": "/m/a"},
            dict({"instance": "b", "item": n, "gb": 9, "path": "/m/b", "unchecked": True}, **({"only": "season 2 (1 file)"} if n > 2 else {}))]}
                for n in (1, 2, 3, 4)]
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "storage-audit.json"), "w") as fh:
            json.dump({"at": "2026-01-01T00:00:00", "duplicates": dups}, fh)
        bands = re.findall(r"<div class=bgtx>.*?</td>", self.get("/fix?area=storage"), re.S)
        self.assertEqual(len(bands), 2)
        for b in bands:
            self.assertIn("check that the files of b are on the disk", b)
        self.assertIn("Keep b: it may have episodes", "".join(bands))

    def test_a_name_that_may_hold_one_more_episode_is_not_kept_twice(self):
        """1.2.1: the smaller copy may be the only one with episode 2"""
        def g(name):
            return {"app": "sonarr", "id": 5, "title": "Show", "year": 2020, "copies": {
                lib: [dict(row(lib, "sonarr", 1, 11, "Show", size), season=1, tvdb=5, path=f"/data/{lib}/Show/{x}.mkv")]
                for lib, size, x in (("a", 9e9, "Show.S01E01"), ("b", 3e9, name))}}
        self.assertEqual(S.copies_back(g("Show.S01E01.1080p")), 3e9)
        for name in ("Show S01E01 und 02", "Show S01E01 Pilot + 02 Two"):
            self.assertEqual((S.copies_back(g(name)), S.copies_same_kind(g(name))), (0, []), name)

    def test_a_deleted_copy_takes_its_pair_off_the_page_at_once(self):
        self.start()
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "tiered"}, "b": {"app": "radarr", "mode": "tiered"}}
        self.files([row("kr", "radarr", 1, 11, "Film", 9e9, tmdb=77), row("b", "radarr", 5, 51, "Film", 8e9, tmdb=77)])
        ck = self.set_password()
        self.assertIn("value='delete-file'", self.get("/storage?view=copies", ck))
        self.svc.recent_fixes = [{"job": "audit", "do": "delete-file", "scope": "kr", "item": "1",
                                  "at": "2999-01-01T00:00:00+00:00"}]
        self.assertEqual(len(self.svc.storage_page("copies")["files"]["files"]), 1)
        self.assertNotIn("value='delete-file'", self.get("/storage?view=copies", ck))

    def test_copies_side_by_side_with_the_existing_delete(self):
        self.start()
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "tiered"}, "kr4k": {"app": "radarr", "mode": "protect"}}
        self.files([row("kr", "radarr", 1, 11, "Film", 9e9, tmdb=77),
                    row("kr4k", "radarr", 5, 51, "Film", 40e9, codec="x265", tmdb=77, hdr="DV HDR10", res="3840x2160"),
                    row("other", "radarr", 6, 61, "Film", 1e9, tmdb=77),
                    row("kr", "radarr", 2, 12, "Alone", 3e9, tmdb=78)])
        ck = self.set_password()
        page = self.get("/storage?view=copies", ck)
        # three libraries, two of them HD: a real duplicate at the same resolution, shown by default (only the smaller
        # HD copy counts, not the HD copy beside the 4K one)
        self.assertIn("<b>1 title kept twice at the same resolution</b>", page)
        self.assertIn("The other copy: 1.0\xa0GB back", page)
        self.assertNotIn("of an HD and a 4K copy", page)
        self.assertNotIn("Alone", page)
        self.assertIn("DV HDR10", page)
        self.assertIn("3840x2160", page)
        self.assertEqual(page.count("value='delete-file'"), 2)                     # not for a library outside config
        self.assertEqual(len(re.findall(r"name='fname' value='[^'/]+[.]mkv'", page)), 2)      # 1.2.8: each names its file
        self.assertIn("name='do' value='delete-file'", page)
        self.assertIn("name='after' value='unmonitor'", page)
        # one HD and one 4K library: a pair, hidden by default (1.0.4): no headline, no Delete this copy…, one link
        self.files([row("kr", "radarr", 1, 11, "Film", 9e9, tmdb=77),
                    row("kr4k", "radarr", 5, 51, "Film", 40e9, codec="x265", tmdb=77, hdr="DV HDR10", res="3840x2160"),
                    row("kr", "radarr", 2, 12, "Alone", 3e9, tmdb=78)])
        page = self.get("/storage?view=copies", ck)
        self.assertIn("No title is kept twice at the same resolution", page)
        self.assertIn("Show the 1 pair of an HD and a 4K copy", page)
        self.assertNotIn("value='delete-file'", page)
        page = self.get("/storage?view=copies&show4k=1", ck)
        self.assertIn("HD + 4K: kept on purpose in both", page)
        self.assertEqual(page.count("value='delete-file'"), 2)
        self.assertIn("name=back value='/storage?view=copies&amp;show4k=1'", page)
        self.assertEqual(S.act_back("/storage?view=copies&lib=kr"), "/storage?view=copies&lib=kr")
        self.assertEqual(S.act_back("/storage?view=copies\n"), "/fix")
        self.assertEqual(S.act_back("/storage?view=x"), "/fix")
        self.assertIn("HD + 4K: kept on purpose in both", self.get("/storage?view=copies&lib=kr4k&show4k=1", ck))
        self.files([row("kr", "radarr", 2, 12, "Alone", 3e9, tmdb=78)])
        self.assertIn("No title has files in two libraries", self.get("/storage?view=copies", ck))

    def test_integrity_coverage(self):
        self.start()
        os.makedirs(self.svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.svc.state_dir, "integrity-scan.json"),
                {"at": "2026-12-08T02:15:00", "files": 4, "scanned": 1, "cached": 2, "left": 1, "failures": [],
                 "unchecked": [], "per_library": {"kr": {"files": 3, "checked": 3}, "tv": {"files": 1, "checked": 0}}})
        page = self.get("/storage?view=integrity")
        self.assertIn("100%", page)
        self.assertIn("0%", page)
        self.assertIn("75%", page)                                                 # 3 of 4 overall
        I.wjson(os.path.join(self.svc.state_dir, "integrity-scan.json"),
                {"at": "2026-12-08T02:15:00", "files": 4, "scanned": 1, "cached": 1, "left": 2, "failures": []})
        self.assertIn("2 of 4 library files checked", self.get("/storage?view=integrity"))

    def quarantine_root(self, conf):
        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        old = touch(os.path.join(root, QD, "20200101", "movies", "a.mkv"))
        young = touch(os.path.join(root, QD, "20991231", "movies", "b.mkv"))
        self.svc.cfg["quarantine"] = dict(conf, roots=[root])
        moved(self.svc.state_dir, (old, [touch(os.path.join(root, "movies", "kept.mkv"))]))
        return root, old, young

    def test_the_page_never_puts_a_possible_last_copy_in_the_press(self):
        self.start()
        root, old, _young = self.quarantine_root({"cleanup_enabled": True, "max_per_confirm": 1})
        lone = touch(os.path.join(root, QD, "20190101", "movies", "lone.mkv"))     # older: it would come first
        ck = self.set_password()
        page = self.get("/storage?view=quarantine", ck)
        self.assertIn(f"value='{T.quarantine_id(old)}'", page)
        self.assertIn("Empty expired… (1 file)", page)
        self.assertNotIn(T.quarantine_id(lone), page)
        self.assertIn("1 expired file Empty expired… leaves: each may be your only copy", page)
        self.assertIn("no kept copy of it is on record", page)
        os.remove(os.path.join(root, "movies", "kept.mkv"))
        page = self.get("/storage?view=quarantine", ck)
        self.assertNotIn("quarantine-expire", page)                            # nothing it may delete: no button
        self.assertIn("2 expired files Empty expired… leaves", page)

    def expire_page(self, cap, limit=3, **files):
        """the page with `limit` files listed at most. files: {name: (root, day, has a kept copy)} -> (page, {name: id})"""
        if not getattr(self, "ck", None):
            self.start()
            self.ck = self.set_password()
        roots, ids, tmp = {}, {}, os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        for n, (r, day, kept) in files.items():
            root = roots.setdefault(r, os.path.join(tmp, r))
            f = touch(os.path.join(root, QD, day, "movies", f"{n}.mkv"))
            ids[n] = T.quarantine_id(f)
            moved(self.svc.state_dir, (f, [touch(os.path.join(root, "movies", f"{n} kept.mkv"))] if kept else None))
        self.svc.cfg["quarantine"] = {"cleanup_enabled": True, "max_per_confirm": cap, "roots": sorted(roots.values())}
        with mock.patch.object(T, "QUARANTINE_LIST_MAX", limit):
            return self.get("/storage?view=quarantine", self.ck), ids

    def pressed(self, page):
        got = re.search(r"value='quarantine-expire'>.*?name='?target'? value='([^']*)'", page, re.S)
        return got.group(1).split(",") if got else []

    def test_files_past_the_list_are_in_the_press(self):
        """1.2.11 (117): the oldest that may go is found however many before it must stay"""
        page, ids = self.expire_page(1, a=("m", "20200101", False), b=("m", "20200101", False), c=("m", "20200102", False),
                                     d=("m", "20200103", False), e=("m", "20200104", True), f=("m", "20200105", True))
        self.assertEqual(self.pressed(page), [ids["e"]])
        self.assertIn("<b>At least 1 expired file</b>", page)                      # f wasn't looked at
        self.assertIn("This press takes the oldest 1. Press again for the rest.", page)
        self.assertIn("At least 4 expired files Empty expired… leaves", page)
        self.assertIn("… and 1 more", page)
        self.assertIn("c.mkv", page)
        self.assertNotIn("d.mkv", page)                                             # still only the first ones are listed
        self.assertEqual(page.count("not listed (only the first 3 are)"), 3)       # d's, e's and f's folder
        self.assertNotIn(">empty<", page)

    def test_files_that_stay_are_counted_also_when_none_of_them_is_listed(self):
        page, ids = self.expire_page(5, a=("m", "20200101", True), b=("m", "20200102", True), c=("m", "20200103", True),
                                     d=("m", "20200104", False))
        self.assertEqual(self.pressed(page), [ids["a"], ids["b"], ids["c"]])
        self.assertIn("1 expired file Empty expired… leaves", page)
        self.assertIn("Not listed here: only the oldest 3 files are.", page)
        self.assertNotIn("d.mkv", page)

    def test_one_folder_of_young_files_hides_no_expired_one_of_another(self):
        page, ids = self.expire_page(5, a=("a", "20991231", True), b=("a", "20991231", True), c=("a", "20991231", True),
                                     d=("b", "20200101", True))
        self.assertEqual(self.pressed(page), [ids["d"]])
        self.assertIn("<b>1 expired file</b>", page)

    def test_a_press_takes_the_oldest_of_every_folder(self):
        page, ids = self.expire_page(2, limit=1, a=("a", "20200103", True), b=("a", "20200104", True), c=("b", "20200101", True),
                                     d=("b", "20200102", False), e=("b", "20200105", True))
        self.assertEqual(self.pressed(page), [ids["c"], ids["a"]])                 # the oldest two that may go, d left alone
        self.assertIn("<b>At least 2 expired files</b>", page)
        for cap in (3, 9):
            page, ids = self.expire_page(cap, limit=1, a=("a", "20200103", True), c=("b", "20200101", True),
                                         d=("b", "20200102", False))
            self.assertEqual(self.pressed(page), [ids["c"], ids["a"]])
            self.assertIn("<b>2 expired files</b>", page)                          # every one was looked at: the exact number
            self.assertNotIn("At least", page)

    def test_quarantine_view_and_empty_expired_confirm(self):
        self.start()
        root, old, young = self.quarantine_root({})
        page = self.get("/storage?view=quarantine")
        self.assertIn("2020-01-01", page)
        self.assertIn("expired", page)
        self.assertIn("movies/a.mkv", page)
        self.assertIn("<details>", page)                                         # the files are folded
        self.assertNotIn("quarantine-expire", page)                              # off: no button
        self.assertIn("open=quarantine#int-quarantine'>Settings → Rules → Quarantine rules</a>", page)   # its switch
        self.svc.cfg["quarantine"]["cleanup_enabled"] = True
        ck = self.set_password()
        page = self.get("/storage?view=quarantine", ck)
        self.assertIn("value='quarantine-expire'", page)
        self.assertIn(f"value='{T.quarantine_id(old)}'", page)                    # only the expired file
        self.assertNotIn(T.quarantine_id(young), page)
        ran = []

        def run(args, timeout):
            ran.append(args)
            out = {"ok": True, "preview": {"do": "quarantine-expire", "expire_days": 30, "rows": [
                {"id": T.quarantine_id(old), "path": old, "day": "20200101", "age_days": 2533, "size": 64, "links": 1,
                 "ok": True, "why": ""}]}} if "--preview" in args else {"ok": True, "message": "Deleted 1 expired file"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run
        form = {"do": "quarantine-expire", "target": T.quarantine_id(old), "back": "/storage?view=quarantine"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("can&#x27;t be undone", page.replace("can't", "can&#x27;t"))
        self.assertIn("dlg-bad", page)                                             # the red danger confirm
        self.assertIn("name=understood value=1 required", page)
        self.assertIn(S._e(T.QUARANTINE_EXPIRE_UNDERSTOOD), page)
        self.assertEqual(ran[-1][-4:], ["act", "--do=quarantine-expire", f"--target={T.quarantine_id(old)}",
                                        "--preview"])
        n = len(ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))          # no tick: refused
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(ran), n)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", understood="1"))
        self.assertTrue(h["Location"].startswith("/storage?view=quarantine&msg="))
        self.assertEqual(ran[-1][-4:], ["act", "--do=quarantine-expire", f"--target={T.quarantine_id(old)}",
                                        "--understood"])
        for bad in ({"do": "quarantine-expire", "target": old}, {"do": "quarantine-expire", "target": ""},
                    {"do": "quarantine-expire", "target": ",".join(["0123456789abcdef"] * 2)},
                    {"do": "quarantine-expire", "target": ",".join(f"{i:016x}" for i in range(21))}):
            with self.assertRaises(ValueError, msg=bad):
                self.svc.act_args(bad)
        self.svc.cfg["quarantine"]["cleanup_enabled"] = False
        with self.assertRaises(ValueError):
            self.svc.act_args(form)
        self.assertTrue(os.path.exists(old) and os.path.exists(young))            # the page itself deletes nothing

    def test_fix_storage_tab_links_here(self):
        self.start()
        self.assertIn("href='/storage?view=quarantine'", self.get("/fix?tab=storage"))


if __name__ == "__main__":
    unittest.main()
