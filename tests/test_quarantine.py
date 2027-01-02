"""Quarantine: the mover's own refusals (Usenet folders in any case and through
symlinks, outside the media roots, referenced files, folders, symlinks, another file system, a read-only mount), the
move into <root>/.optimizearr-quarantine/<day>/<path>, the journal, Undo, off by default, caps and the page. Offline,
in temp folders. Run: python3 -m unittest discover -s tests -v"""
import argparse, json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def touch(p, data="x" * 64):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        fh.write(data)
    return p


class Refusals(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "data")
        os.makedirs(self.root)

    def why(self, p, refs=frozenset(), roots=None, forbid=()):
        return T.quarantine_refusal(p, roots or [self.root], refs, forbid)[3]

    def test_a_plain_file_may_move(self):
        f = touch(os.path.join(self.root, "movies", "Old (2001)", "old.mkv"))
        root, real, st, why = T.quarantine_refusal(f, [self.root])
        self.assertEqual((root, real, why), (self.root, f, ""))
        self.assertEqual(T.quarantine_dest(root, real, "20261208"),
                         os.path.join(self.root, ".optimizearr-quarantine", "20261208", "movies", "Old (2001)", "old.mkv"))

    def test_usenet_in_any_case(self):
        for sub in ("usenet/complete", "Usenet/Complete", "USENET/incomplete", "usenet/incomplete/tv"):
            f = touch(os.path.join(self.root, sub, "x.mkv"))
            self.assertIn("Usenet", self.why(f), sub)

    def test_usenet_through_a_symlink(self):
        real = touch(os.path.join(self.root, "usenet", "complete", "x.mkv"))
        os.symlink(os.path.join(self.root, "usenet", "complete"), os.path.join(self.root, "innocent"))
        self.assertIn("Usenet", self.why(os.path.join(self.root, "innocent", "x.mkv")))
        os.symlink(real, os.path.join(self.root, "link.mkv"))
        self.assertTrue(self.why(os.path.join(self.root, "link.mkv")))
        # a SABnzbd folder named otherwise (sab.path_map) is refused too
        f = touch(os.path.join(self.root, "downloads", "done", "y.mkv"))
        self.assertIn("Usenet", self.why(f, forbid=[os.path.join(self.root, "downloads")]))

    def test_symlinks_and_symlinked_folders(self):
        f = touch(os.path.join(self.root, "movies", "a.mkv"))
        os.symlink(f, os.path.join(self.root, "movies", "b.mkv"))
        self.assertIn("symlink", self.why(os.path.join(self.root, "movies", "b.mkv")))
        os.symlink(os.path.join(self.root, "movies"), os.path.join(self.root, "films"))
        self.assertIn("symlink", self.why(os.path.join(self.root, "films", "a.mkv")))

    def test_outside_roots_dirs_and_missing(self):
        other = touch(os.path.join(self.tmp, "elsewhere", "x.mkv"))
        self.assertIn("outside the media roots", self.why(other))
        os.makedirs(os.path.join(self.root, "movies", "folder"))
        self.assertIn("not a file", self.why(os.path.join(self.root, "movies", "folder")))
        self.assertIn("not there", self.why(os.path.join(self.root, "movies", "gone.mkv")))
        self.assertIn("absolute", self.why("movies/x.mkv"))
        self.assertTrue(self.why(os.path.join(self.root, "..", "elsewhere", "x.mkv")))
        q = touch(os.path.join(self.root, ".optimizearr-quarantine", "20261201", "x.mkv"))
        self.assertIn("already in the quarantine", self.why(q))

    def test_referenced_files(self):
        f = touch(os.path.join(self.root, "torrents", "Pack", "e01.mkv"))
        self.assertIn("torrent", self.why(f, refs={os.path.join(self.root, "torrents", "Pack")}))
        self.assertIn("still used", self.why(f, refs={f}))

    def test_cross_filesystem_and_read_only(self):
        f = touch(os.path.join(self.root, "movies", "a.mkv"))
        real_stat = os.stat

        def fake_stat(p, *a, **kw):
            st = real_stat(p, *a, **kw)
            if p == self.root:
                return os.stat_result((st.st_mode, st.st_ino, st.st_dev + 1) + tuple(st)[3:])
            return st
        with mock.patch.object(T.os, "stat", fake_stat):
            row = T.quarantine_row(f, [self.root], set(), "20261208")
        self.assertFalse(row["ok"])
        self.assertIn("another file system", row["why"])
        with mock.patch.object(T, "quarantine_writable", lambda r: False):
            row = T.quarantine_row(f, [self.root], set(), "20261208")
        self.assertIn("read-only", row["why"])

    def test_roots(self):
        c = {"storage": {"path_map": {"/data": "/host/media"}},
             "qbit": {"path_map": {"/data/torrents": "/host/media/torrents", "/dl": "/host/cache/usenet"}}}
        self.assertEqual(T.quarantine_roots(c), ["/host/media"])
        self.assertEqual(T.quarantine_roots(dict(c, quarantine={"roots": ["/x", "/x/y"]})), ["/x"])
        self.assertFalse(T.quarantine_conf(c)["enabled"])                     # off by default
        self.assertTrue(T.quarantine_conf_errors({"quarantine": {"enabled": 1}}))
        self.assertTrue(T.quarantine_conf_errors({"quarantine": {"max_per_confirm": 500}}))
        self.assertTrue(T.quarantine_conf_errors({"quarantine": {"roots": ["relative"]}}))


class Move(unittest.TestCase):
    """act_quarantine end to end: candidates from the reports, the move, the journal, Undo"""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "data")
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c.update(storage={"path_map": {"/data": self.root}},
                        quarantine={"enabled": True, "max_per_confirm": 2})
        self.m.c["instances"] = {"radarr": {"app": "radarr", "mode": "tiered"}}
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.jpath = os.path.join(self.m.state_dir, "journals", "actions-20261208.jsonl")
        self.stray = touch(os.path.join(self.root, "movies", "Old (2001)", "Old.2001.mkv"))
        self.kept = touch(os.path.join(self.root, "movies", "New (2020)", "New.2020.mkv"))
        self.usenet = touch(os.path.join(self.root, "usenet", "complete", "u.mkv"))
        old = self.old = touch(os.path.join(self.root, "movies", "Old (2001)", "Old (2001) [1080p].mkv"))       # the stray is its second copy
        rep = {"fs": {"untracked": [{"path": p, "gb": 1.0, "why": "second", "kept_files": [old]}
                                    for p in (self.stray, self.kept, self.usenet)]}}
        I.wjson(T.state_path(self.m, "storage-audit.json"), rep)
        self.out = []

        class Arr:
            def get(_, path):
                if path.startswith("/movie?") or path == "/movie":
                    return [{"id": 1, "title": "New", "path": "/data/movies/New (2020)", "hasFile": True},
                            {"id": 2, "title": "Old", "year": 2001, "path": "/data/movies/Old (2001)", "hasFile": True}]
                if path.startswith("/moviefile"):
                    return [{"id": 9, "movieId": 1, "path": "/data/movies/New (2020)/New.2020.mkv"},
                            {"id": 8, "movieId": 2, "path": "/data/movies/Old (2001)/Old (2001) [1080p].mkv"}]
                if path.startswith("/config/mediamanagement"):
                    return {}
                return []
        self.clients = {"radarr": (Arr(), "radarr", "6")}
        self.snap = {"configured": False}

    def act(self, do, target, **kw):
        args = argparse.Namespace(do=do, target=target, preview=kw.pop("preview", False),
                                  understood=kw.pop("understood", False), subs=kw.pop("subs", None))
        return T.act_quarantine(self.m, args, self.jpath, lambda **r: self.out.append(r), clients=self.clients,
                                snap=kw.pop("snap", self.snap), day="20261208")

    def ids(self, *ps):
        return ",".join(T.quarantine_id(p) for p in ps)

    def test_off_by_default(self):
        self.m.c.pop("quarantine")
        with self.assertRaises(T.Abort):
            self.act("quarantine", self.ids(self.stray), understood=True)
        self.assertTrue(os.path.exists(self.stray))

    def test_move_journal_and_undo(self):
        self.act("quarantine", self.ids(self.stray, self.kept), preview=True)
        rows = self.out[-1]["preview"]["rows"]
        self.assertTrue(rows[0]["ok"])
        self.assertFalse(rows[1]["ok"])                            # the arr still lists it
        self.assertIn("still used", rows[1]["why"])
        f = {"do": "quarantine", "target": self.ids(self.stray, self.kept)}               # 1.2.8 (151)
        self.assertEqual(S.client_confirm_target(f, self.out[-1]["preview"]), self.ids(self.stray))
        self.assertTrue(os.path.exists(self.stray))                # a preview moves nothing
        with self.assertRaises(T.Abort):                           # the danger confirm's tick box
            self.act("quarantine", self.ids(self.stray))
        self.act("quarantine", self.ids(self.stray, self.kept), understood=True)
        dst = os.path.join(self.root, ".optimizearr-quarantine", "20261208", "movies", "Old (2001)", "Old.2001.mkv")
        self.assertFalse(os.path.exists(self.stray))
        self.assertTrue(os.path.isfile(dst))
        self.assertTrue(os.path.exists(self.kept))
        with open(self.jpath) as fh:
            j = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in j], ["attempt", "ok"])
        q = j[1]["quarantine"]
        self.assertEqual((q["src"], q["dst"], q["size"]), (self.stray, dst, 64))
        self.assertIsInstance(q["mtime"], int)
        self.assertEqual([r["quarantine"]["kept_files"] for r in j], [[self.old]] * 2)   # Empty expired… looks at it again
        batch = self.out[-1]["batch"]
        # Undo refuses while something is at the old place, then moves it back exactly
        touch(self.stray, "new")
        self.act("quarantine-undo", batch, preview=True)
        self.assertIn("old place", self.out[-1]["preview"]["rows"][0]["why"])
        os.remove(self.stray)
        self.act("quarantine-undo", batch)
        self.assertTrue(os.path.isfile(self.stray))
        self.assertFalse(os.path.exists(dst))
        with self.assertRaises(T.Abort):
            self.act("quarantine-undo", batch)                         # once

    def test_move_back_says_which_files_stayed(self):
        """1.2.10 (J2-5): a file that fails the check at the press was in neither count, and none moved read as done"""
        self.act("quarantine", self.ids(self.stray), understood=True)
        batch = self.out[-1]["batch"]
        touch(self.stray, "new")
        self.act("quarantine-undo", batch)
        self.assertIs(self.out[-1]["ok"], False)
        self.assertIn("Nothing was moved back from the quarantine; not moved: " + os.path.basename(self.stray) + ": a file is at",
                      self.out[-1]["message"])

    CLIENT = {"configured": True, "ok": True, "path_maps": {}, "torrents": {}}

    def test_an_orphan_needs_every_torrent_client(self):
        """1.2.10 (J1-2): a client that isn't set up here may have it. A second copy in the library has nothing to do with that"""
        lone = touch(os.path.join(self.root, "torrents", "Rare.1999.mkv"))
        I.wjson(T.state_path(self.m, "torrent-audit.json"), {"orphans": [{"path": lone, "gb": 1}]})
        named = "Radarr also sends torrents to Deluge, which isn't set up here"
        for snap, why in (({"configured": False}, "no torrent client is set up here"), (dict(self.CLIENT, untold=lambda: [named]), named),
                          (dict(self.CLIENT, untold=lambda: None), "couldn't be read")):
            self.act("quarantine", self.ids(lone, self.stray), preview=True, snap=snap)
            a, b = self.out[-1]["preview"]["rows"]
            self.assertEqual((a["ok"], b["ok"]), (False, True))
            self.assertIn(why, a["why"])
            self.assertIn("a torrent that uses it can't be ruled out", a["why"])
        self.act("quarantine", self.ids(lone), preview=True, snap=dict(self.CLIENT, untold=lambda: []))
        self.assertTrue(self.out[-1]["preview"]["rows"][0]["ok"])

    def test_a_deluge_torrent_with_a_name_set_by_hand(self):
        """1.2.10 (H6-3): its path is built from that name; the files are where Deluge's own list says"""
        lone = touch(os.path.join(self.root, "torrents", "Rare.1999.mkv"))
        I.wjson(T.state_path(self.m, "torrent-audit.json"), {"orphans": [{"path": lone, "gb": 1}]})
        row = {"hash": "h", "name": "My own name", "save_path": "/data/torrents", "client_kind": "deluge"}

        def snap(lists, **kw):
            return dict(self.CLIENT, path_maps={"deluge": {"/data": self.root}}, torrents={"h": dict(row, **kw)},
                        clients={"deluge": type("De", (), {"all_files": staticmethod(lists)})()})
        self.act("quarantine", self.ids(lone), preview=True, snap=snap(lambda: {"h": ("/data/torrents", [("Rare.1999.mkv", 64, 1)])}))
        self.assertIn("torrent", self.out[-1]["preview"]["rows"][0]["why"])
        self.assertFalse(self.out[-1]["preview"]["rows"][0]["ok"])
        self.act("quarantine", self.ids(lone), preview=True, snap=snap(lambda: {"h": ("/data/torrents", [("Other.mkv", 64, 1)])}))
        self.assertTrue(self.out[-1]["preview"]["rows"][0]["ok"])
        self.act("quarantine", self.ids(lone), preview=True, snap=snap(lambda: {}, has_metadata=False))      # a magnet link: no files yet
        self.assertTrue(self.out[-1]["preview"]["rows"][0]["ok"])

        def down():
            raise T.TorrentClientError("timed out")
        for lists in (down, lambda: {}, lambda: {"h": ("/elsewhere", [("Rare.1999.mkv", 64, 1)])}, lambda: {"h": ("/data/torrents", [(None, 1, 1)])}):
            with self.assertRaisesRegex(T.Abort, "Deluge.*a file it uses can't be ruled out: nothing was moved"):
                self.act("quarantine", self.ids(lone), understood=True, snap=snap(lists))
        self.assertTrue(os.path.exists(lone))

    def test_the_torrent_check_goes_by_deluges_own_lists_too(self):
        """1.2.10 (K1): a torrent renamed by hand in Deluge: its files and their folders are not left behind"""
        d = os.path.join(self.root, "torrents")
        for p in ("Rare.1999.mkv", "Pack/a.mkv", "Left.mkv"):
            touch(os.path.join(d, p))
        row = {"hash": "h", "name": "My own name", "save_path": "/data/torrents", "client_kind": "deluge"}
        magnet = dict(row, hash="m", has_metadata=False)

        def audit(lists):
            snap = dict(self.CLIENT, arr_clients={}, torrents={"h": row, "m": magnet},
                        clients={"deluge": type("De", (), {"all_files": staticmethod(lists)})()})
            return T.torrent_audit(snap, {"/data": self.root}, [d], min_age_days=0, max_orphan_share=1, check_links=False)
        rep = audit(lambda: {"h": ("/data/torrents", [("Rare.1999.mkv", 64, 1), ("Pack/a.mkv", 64, 1)])})
        self.assertEqual(([os.path.basename(o["path"]) for o in rep["orphans"]], rep.get("orphans_untold")), (["Left.mkv"], None))
        rep = audit(lambda: {"h": ("/elsewhere", [("x.mkv", 64, 1)])})                   # not in these folders: as before
        self.assertEqual(len(rep["orphans"]), 3)

        def down():
            raise T.TorrentClientError("timed out")
        for lists, why, which in ((down, "file lists couldn't be read", ""), (lambda: {}, "no file list for My own name", "My own name")):
            rep = audit(lists)
            self.assertEqual(rep["orphans"], [])
            self.assertIn(why, rep["orphans_untold"])
            self.assertEqual(rep["orphans_untold_torrent"], which)

    def test_a_file_only_the_torrent_check_lists_says_that_no_other_copy_is_known(self):
        """1.2.6 (S3-3): nothing looked for another copy of an orphan in a torrent folder"""
        lone = touch(os.path.join(self.root, "torrents", "Rare.1999.mkv"))
        touch(os.path.join(self.root, "torrents", "Rare.1999.srt"))
        I.wjson(T.state_path(self.m, "torrent-audit.json"), {"orphans": [{"path": p, "gb": 1} for p in (lone, self.kept)]})
        self.snap = self.CLIENT
        self.act("quarantine", self.ids(lone, self.stray), preview=True)
        pv = self.out[-1]["preview"]
        self.assertEqual([(r["ok"], r.get("no_kept")) for r in pv["rows"]], [(True, True), (True, None), (True, None)])
        h = S.client_confirm_text({"do": "quarantine"}, pv)
        self.assertLess(h.index("No other copy is known"), h.index("Kept: "))
        self.assertEqual(h.count("No other copy is known: this may be your only copy"), 1)
        self.assertLess(h.index("Rare"), h.index("No other copy is known"))
        self.act("quarantine", self.ids(lone), understood=True)                       # the move itself stays as it was
        self.assertFalse(os.path.exists(lone))

    def test_subtitle_sidecars_go_with_their_video_and_come_back_with_undo(self):
        d = os.path.dirname(self.stray)
        subs = [touch(os.path.join(d, n)) for n in ("Old.2001.srt", "Old.2001.en.srt", "Old.2001.en.forced.ass")]
        other = touch(os.path.join(d, "Older.2001.srt"))              # another name: not this video's
        notsub = touch(os.path.join(d, "Old.2001.nfo"))               # not a subtitle
        self.act("quarantine", self.ids(self.stray), preview=True)
        rows = self.out[-1]["preview"]["rows"]
        self.assertEqual(sorted(r["src"] for r in rows if r.get("sidecar_of")), sorted(subs))
        self.assertTrue(all(r["ok"] for r in rows))
        self.act("quarantine", self.ids(self.stray), understood=True)
        self.assertIn("3 subtitles among them", self.out[-1]["message"])
        qd = os.path.join(self.root, ".optimizearr-quarantine", "20261208", "movies", "Old (2001)")
        for p in subs:
            self.assertFalse(os.path.exists(p))
            self.assertTrue(os.path.isfile(os.path.join(qd, os.path.basename(p))))
        with open(self.jpath) as fh:                                  # a subtitle rests on its video's kept copy
            self.assertEqual({str(json.loads(x)["quarantine"].get("kept_files")) for x in fh}, {str([self.old])})
        self.assertTrue(os.path.exists(other) and os.path.exists(notsub))
        self.act("quarantine-undo", self.out[-1]["batch"])
        for p in subs + [self.stray]:
            self.assertTrue(os.path.isfile(p), p)

    def test_only_the_subtitles_the_confirm_said_go_along(self):
        """1.2.8 (removes-2): they were looked up again at the press, whatever the page said of them"""
        base = os.path.splitext(self.stray)[0]
        goes, used = touch(base + ".en.srt"), touch(base + ".fr.srt")
        real = T.quarantine_references
        with mock.patch.object(T, "quarantine_references", lambda *a: ({*real(*a)[0], used}, "")):
            self.act("quarantine", self.ids(self.stray), preview=True)
        p = self.out[-1]["preview"]
        self.assertEqual([r["ok"] for r in p["rows"]], [True, True, False])                     # one is shown as left alone
        self.assertEqual(S.client_confirm_text({"do": "quarantine"}, p).count("goes with it"), 1)       # only of the one that does
        said = S.client_confirm_keep({"do": "quarantine"}, p)
        self.assertEqual(said, "s" + T.quarantine_id(goes)[:T.QUARANTINE_SUB_ID])
        late = touch(base + ".nl.srt")                                                          # and one comes after the page
        for bad in ("", "x", said + "0", said + ",", self.ids(goes)):
            with self.assertRaises(T.Abort):
                self.act("quarantine", self.ids(self.stray), understood=True, subs=bad)
        self.act("quarantine", self.ids(self.stray), understood=True, subs=said)
        self.assertEqual([os.path.exists(x) for x in (self.stray, goes, used, late)], [False, False, True, True])
        self.assertIn("2 refused", self.out[-1]["message"])

    def test_a_confirm_that_lists_no_subtitle_moves_none(self):
        base = os.path.splitext(self.stray)[0]
        self.act("quarantine", self.ids(self.stray), preview=True)
        said = S.client_confirm_keep({"do": "quarantine"}, self.out[-1]["preview"])
        self.assertEqual(said, "s")
        late = touch(base + ".srt")
        self.act("quarantine", self.ids(self.stray), understood=True, subs=said)
        self.assertEqual((os.path.exists(self.stray), os.path.exists(late)), (False, True))

    def test_one_confirm_takes_so_many_subtitles(self):
        base = os.path.splitext(self.stray)[0]
        for i in range(3):
            touch(f"{base}.{i}.srt")
        with mock.patch.object(T, "QUARANTINE_SUBS_MAX", 2):
            self.act("quarantine", self.ids(self.stray), preview=True)
        rows = self.out[-1]["preview"]["rows"]
        self.assertEqual([r["ok"] for r in rows], [True, True, True, False])
        self.assertIn("at most", rows[3]["why"])
        self.assertLess(3 * 100 * 19 // 3 + T.QUARANTINE_SUBS_MAX * T.QUARANTINE_SUB_ID + 500, S.ACT_FORM_MAX)        # 100 ids and these

    def test_the_kept_copys_subtitles_stay_with_it(self):
        d = os.path.dirname(self.stray)
        mine = touch(os.path.join(d, "Old.2001.en.srt"))
        touch(os.path.join(d, "Old.2001.1080p.BluRay.x265-GRP.mkv"))
        touch(os.path.join(d, "Old.2001.1080p.BluRay.x265-GRP.en.srt"))
        touch(os.path.join(d, "Old.2001.1080p.BluRay.x265-GRP.srt"))
        self.assertEqual(T.quarantine_sidecars(self.stray), [mine])

    def test_subtitles_of_two_videos_with_one_name_stay(self):
        """1.2.8 (H1-3): the copy that stays has the same name but for its ending"""
        base = os.path.splitext(self.stray)[0]
        touch(base + ".en.srt")
        self.assertEqual(len(T.quarantine_sidecars(self.stray)), 1)
        touch(base + (".mp4" if not self.stray.endswith(".mp4") else ".mkv"))
        self.assertEqual(T.quarantine_sidecars(self.stray), [])

    def test_a_sidecar_an_arr_uses_stays(self):
        d = os.path.dirname(self.stray)
        sub = touch(os.path.join(d, "Old.2001.en.srt"))
        rows = T.quarantine_with_sidecars([{"src": self.stray, "ok": True}], [self.root], {sub}, "20261208")
        self.assertFalse(rows[1]["ok"])
        self.assertIn("still used", rows[1]["why"])
        # a video that may not move takes none along
        self.assertEqual(len(T.quarantine_with_sidecars([{"src": self.stray, "ok": False}], [self.root], set(),
                                                        "20261208")), 1)

    def test_undo_never_moves_back_into_a_symlinked_usenet_folder(self):
        # since the quarantine, the old folder became SABnzbd's download folder, which the config names by a link
        self.act("quarantine", self.ids(self.stray), understood=True)
        batch = self.out[-1]["batch"]
        link = os.path.join(self.tmp, "sab-downloads")
        os.symlink(os.path.dirname(self.stray), link)
        self.m.c["sab"] = {"path_map": {"/downloads": link}}
        self.act("quarantine-undo", batch, preview=True)
        self.assertFalse(self.out[-1]["preview"]["rows"][0]["ok"])
        self.assertIn("outside the media roots", self.out[-1]["preview"]["rows"][0]["why"])
        self.assertFalse(os.path.exists(self.stray))

    def test_usenet_never_moves_even_from_a_report(self):
        with self.assertRaises(T.Abort):
            self.act("quarantine", self.ids(self.usenet), understood=True)
        self.assertTrue(os.path.exists(self.usenet))

    def test_ids_must_come_from_the_reports_and_caps(self):
        with self.assertRaises(T.Abort):
            self.act("quarantine", "0123456789abcdef", understood=True)
        with self.assertRaises(T.Abort):
            self.act("quarantine", "/etc/passwd", understood=True)
        with self.assertRaises(T.Abort):
            self.act("quarantine", self.ids(self.stray, self.kept, self.usenet), understood=True)    # cap 2

    def test_fails_closed_when_an_arr_or_torrents_cant_be_read(self):
        ok = self.clients
        self.clients = {}                                           # the configured radarr was not reached
        with self.assertRaises(T.Abort):
            self.act("quarantine", self.ids(self.stray), understood=True)
        self.clients = ok
        with self.assertRaises(T.Abort):                            # the torrent client not readable
            self.act("quarantine", self.ids(self.stray), understood=True,
                     snap={"configured": True, "ok": False, "why": "down"})
        self.m.c.pop("storage")                                     # the arrs' paths can't be mapped
        with self.assertRaises(T.Abort):
            self.act("quarantine", self.ids(self.stray), understood=True)
        self.assertTrue(os.path.exists(self.stray))

    def test_torrent_payload_is_referenced(self):
        snap = {"configured": True, "ok": True, "path_maps": {"qbit": {"/data": os.path.join(self.root, "movies")}},
                "torrents": {"h": {"hash": "h", "name": "Old (2001)", "save_path": "/data",
                                   "content_path": "/data/Old (2001)"}}}
        self.act("quarantine", self.ids(self.stray), preview=True, snap=snap)
        self.assertIn("torrent", self.out[-1]["preview"]["rows"][0]["why"])

    def test_a_library_that_was_not_read_stops_the_move(self):
        self.m.c["instances"]["radarr-4k"] = {"app": "radarr", "mode": "protect"}
        with self.assertRaisesRegex(T.Abort, "radarr-4k could not be read"):
            self.act("quarantine", self.ids(self.stray), understood=True)
        self.assertTrue(os.path.exists(self.stray))

    def test_a_torrents_part_file_counts_as_in_use(self):
        t = {"hash": "a" * 40, "name": "X", "content_path": "/data/torrents/X.mkv", "save_path": "/data/torrents"}
        here = os.path.join(self.root, "torrents", "X.mkv")
        with mock.patch.object(T, "torrent_rows_all", lambda s: [("a" * 40, t)]), \
                mock.patch.object(T, "_local_payload", lambda t, pm: here):
            refs, why = T.quarantine_references(self.m, self.clients, {"configured": True, "ok": True})
        self.assertIn(here + ".!qB", refs or (), why)
        self.assertIn(here + ".part", refs or (), why)              # Transmission's ending

    def test_deluges_own_file_list_counts(self):
        """1.2.8 (H6-3): a name set by hand in Deluge names no file here"""
        rel = os.path.relpath(self.stray, self.root)
        row = {"hash": "h", "name": "My own name", "save_path": "/data", "content_path": "/data/My own name", "client_kind": "deluge"}
        ok = {"h": ("/data", [(rel, 5, 1)])}

        def down():
            raise T.TorrentClientError("timed out")
        for lists, said in ((lambda: ok, "still used by a torrent"), (lambda: {"h": ("/else", [(rel, 5, 1)])}, "no path here"),
                            (lambda: {}, "no path here"), (down, "file lists couldn't be read")):
            snap = {"configured": True, "ok": True, "path_maps": {"deluge": {"/data": self.root}}, "torrents": {"h": row},
                    "clients": {"deluge": mock.Mock(all_files=lists)}}
            with mock.patch.object(T, "_snap_client", lambda s, t: s["clients"]["deluge"]):
                refs, why = T.quarantine_references(self.m, self.clients, snap)
            if said.startswith("still"):
                self.assertIn(said, T.quarantine_refusal(self.stray, [self.root], refs)[3])
            else:
                self.assertIsNone(refs)
                self.assertIn(said, why)
        row["has_metadata"] = False                                  # a magnet link: no files yet
        with mock.patch.object(T, "_snap_client", lambda s, t: mock.Mock(all_files=lambda: {})):
            self.assertIsNotNone(T.quarantine_references(self.m, self.clients, snap)[0])


    def test_transmissions_folder_for_unfinished_torrents_counts(self):
        """1.3.2 (opt-150): a file there is in use, and not known is refused"""
        folder, name = os.path.split(self.stray)
        row = {"hash": "h", "name": name, "save_path": "/data/done", "content_path": f"/data/done/{name}", "progress": 0.5,
               "client_kind": "transmission"}
        here = "/data/" + os.path.relpath(folder, self.root)

        def down():
            raise T.TorrentClientError("timed out")
        for at, progress, said in ((lambda: here, 0.5, "still used by a torrent"), (lambda: "/else", 0.5, "outside the path_map"),
                                   (down, 0.5, "where it keeps unfinished torrents"), (lambda: "/else", 1, ""), (lambda: "", 0.5, "")):
            snap = {"configured": True, "ok": True, "path_maps": {"transmission": {"/data": self.root}},
                    "torrents": {"h": dict(row, progress=progress)}, "clients": {"transmission": mock.Mock(unfinished_folder=at)}}
            refs, why = T.quarantine_references(self.m, self.clients, snap)
            if said.startswith("still"):
                self.assertIn(said, T.quarantine_refusal(self.stray, [self.root], refs)[3])
            elif said:
                self.assertIsNone(refs)
                self.assertIn(said, why)
            else:
                self.assertNotIn(self.stray, refs, why)


class Page(SC.Page):
    def test_untracked_rows_get_the_button_and_confirm_has_the_tick_box(self):
        self.start()
        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        f = touch(os.path.join(root, "movies", "Old", "old.mkv"))
        os.makedirs(self.svc.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.svc.state_dir, "storage-audit.json"),
                {"fs": {"untracked": [{"path": f, "gb": 2.0, "instances": ["kr"], "age_days": 9,
                                       "why": "second", "kept": "new.mkv", "kept_files": ["/k"]}]}})
        items = [i for i in self.svc.fix_items() if i["area"] == "storage"]
        self.assertFalse(any(i.get("acts") for i in items))             # off: no button
        self.svc.cfg["quarantine"] = {"enabled": True, "roots": [root]}
        items = [i for i in self.svc.fix_items() if i["area"] == "storage"]
        acts = [a for i in items for a in i.get("acts") or []]
        self.assertEqual(acts[0]["do"], "quarantine")
        self.assertEqual(acts[0]["target"], T.quarantine_id(f))
        ck = self.set_password()
        ran = []

        def run(args, timeout):
            ran.append(args)
            out = {"ok": True, "preview": {"rows": [{"id": T.quarantine_id(f), "src": f, "dst": "/q/old.mkv", "size": 64, "ok": True},
                                                        {"src": f + ".srt", "sidecar_of": f, "ok": True, "sub": "0123456789"},
                                                        {"src": f + ".x", "sidecar_of": f, "ok": False, "sub": "9876543210"}]}} \
                if "--preview" in args else {"ok": True, "message": "moved"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run
        form = {"do": "quarantine", "target": T.quarantine_id(f), "back": "/fix?area=storage"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("leave the library folders", page)
        self.assertIn("name=understood value=1 required", page)
        n = len(ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1"))
        self.assertIn("error=", h["Location"])
        self.assertEqual(len(ran), n)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", understood="1"))
        self.assertIn("error=", h["Location"])                       # 1.2.8: a page that doesn't say which subtitles go along
        self.assertIn("doesn't say which subtitles", str(list(self.svc.flash.values())[-1]))
        self.assertEqual(len(ran), n)
        self.assertIn("name='keep' value='s0123456789'", page)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", understood="1", keep="s0123456789"))
        self.assertEqual(ran[-1][-5:], ["act", "--do=quarantine", f"--target={T.quarantine_id(f)}", "--subs=s0123456789", "--understood"])
        # a path is never accepted as a target
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "quarantine", "target": f})

    def test_read_only_mount_row(self):
        self.start()
        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        self.svc.cfg["quarantine"] = {"enabled": True, "roots": [root]}
        with mock.patch.object(T, "quarantine_writable", lambda r: False):
            items = {i["id"]: i for i in self.svc.fix_items()}
        row = items["storage:-:quarantine-mount"]
        self.assertIn("Access Mode → Read/Write", row["fix"])
        self.assertIn(root, row["fix"])                                   # names the read-only mount itself

    def test_template_stays_read_only(self):
        with open(os.path.join(os.path.dirname(HERE), "unraid", "optimizearr.xml")) as fh:
            xml = fh.read()
        line = next(x for x in xml.splitlines() if 'Target="/host/media"' in x)
        self.assertIn('Mode="ro"', line)
        self.assertIn("Read/Write", line)


if __name__ == "__main__":
    unittest.main()
