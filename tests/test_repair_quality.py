"""repair-quality: files the arr holds as Remux that are encodes (Radarr's import trusted the MKV's embedded title).
Detection, the file editor's quality-only gate, dry run, apply, undo, protect mode, the sweep's check and the To fix
area. Offline (MemArr).  Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402
import test_journal_and_clients as JC  # noqa: E402

REMUX = {"id": 30, "name": "Remux-1080p", "source": "bluray", "resolution": 1080, "modifier": "remux"}
REMUX4K = {"id": 31, "name": "Remux-2160p", "source": "bluray", "resolution": 2160, "modifier": "remux"}
BLURAY = {"id": 7, "name": "Bluray-1080p", "source": "bluray", "resolution": 1080, "modifier": "none"}
WEBDL = {"id": 3, "name": "WEBDL-1080p", "source": "webdl", "resolution": 1080, "modifier": "none"}
QDEFS = [{"id": i, "quality": q, "title": q["name"]} for i, q in enumerate((REMUX, REMUX4K, BLURAY, WEBDL), 1)]
REV = {"version": 2, "real": 0, "isRepack": True}
# the owner's case: an edge2020 x265 encode whose embedded title is "...1080p.BluRay.TrueHD.h264.Remux-decibeLs";
# the grab, the release title and the file name all say BluRay, and Radarr imported it as Remux-1080p
ENCODE = {"releaseGroup": "edge2020", "mediaInfo": I.mi("x265", "TrueHD Atmos"),
          "sceneName": "Transformers.2007.1080p.BluRay.x265-edge2020",
          "originalFilePath": "Transformers.2007.1080p.BluRay.x265-edge2020/Transformers.2007.1080p.BluRay.x265-edge2020.mkv",
          "relativePath": "Transformers (2007) [Remux-1080p][x265]-edge2020.mkv"}
REAL = {"releaseGroup": "FraMeSToR", "mediaInfo": I.mi("h264", "DTS-HD MA"),
        "sceneName": "Harbor.Lights.2001.1080p.BluRay.REMUX.AVC.DTS-HD.MA.5.1-FraMeSToR",
        "relativePath": "Harbor Lights (2001) [Remux-1080p][AVC]-FraMeSToR.mkv"}


def q(quality, rev=None):
    return {"quality": dict(quality), "revision": dict(rev or {"version": 1, "real": 0, "isRepack": False})}


class Detection(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG)

    def judge(self, **f):
        return T.remux_mislabel(self.model, dict({"quality": q(REMUX)}, **f))

    def test_the_owners_encode_is_flagged_as_bluray(self):
        hit = self.judge(**ENCODE)
        self.assertEqual(hit["to"], "Bluray-1080p")
        why = " ".join(hit["why"])
        self.assertIn("encoded with x265", why)
        self.assertIn("edge2020 is an x265 encoder (x265 Tier 8 compact)", why)    # the rank's name, not its key (D9)
        self.assertNotIn("(tier ", why)
        self.assertIn("doesn't say Remux", why)

    def test_a_real_remux_is_never_flagged(self):
        self.assertIsNone(self.judge(**REAL))
        # a UHD Remux is untouched HEVC: the arr reads h265, which is not an encode
        self.assertIsNone(T.remux_mislabel(self.model, dict(REAL, quality=q(REMUX4K), mediaInfo=I.mi("h265", "TrueHD"),
                                                            sceneName="Harbor.Lights.2001.2160p.UHD.BluRay.REMUX.HDR."
                                                                      "HEVC.TrueHD.7.1-FraMeSToR")))
        # VC-1 and MPEG-2 Blu-rays too
        for codec in ("VC1", "MPEG2", "AVC"):
            self.assertIsNone(self.judge(**dict(REAL, mediaInfo=I.mi(codec, "DTS-HD MA"))), codec)

    def test_missing_names_alone_never_flag(self):
        # no sceneName and no originalFilePath: nothing is known about the source
        self.assertIsNone(self.judge(releaseGroup="", mediaInfo=I.mi("h264", "DTS")))
        self.assertIsNone(self.judge(releaseGroup="", mediaInfo={}))
        self.assertIsNone(self.judge(releaseGroup=""))
        # a known name that doesn't say Remux, on a file whose codec reads untouched: most likely a short-named Remux
        self.assertIsNone(self.judge(releaseGroup="", mediaInfo=I.mi("h264", "DTS"),
                                     sceneName="Harbor.Lights.2001.1080p.BluRay.DTS-HD.MA-NOGRP"))
        # with no codec read, a name without "Remux" alone isn't enough (an unanalyzed short-named Remux) ...
        self.assertIsNone(self.judge(releaseGroup="", mediaInfo={},
                                     sceneName="Harbor.Lights.2001.1080p.BluRay.DTS-NOGRP"))
        # ... only with an encode group behind it
        hit = self.judge(releaseGroup="CtrlHD", mediaInfo={}, sceneName="Harbor.Lights.2001.1080p.BluRay.DTS-CtrlHD")
        self.assertEqual(hit["to"], "Bluray-1080p")

    def test_only_remux_qualities_are_looked_at(self):
        self.assertIsNone(T.remux_mislabel(self.model, dict(ENCODE, quality=q(BLURAY))))
        self.assertIsNone(T.remux_mislabel(self.model, dict(ENCODE, quality={})))

    def test_the_codec_alone_flags_it_the_group_alone_never(self):
        self.assertTrue(self.judge(releaseGroup="", mediaInfo=I.mi("x265", "AAC")))
        self.assertIsNone(self.judge(releaseGroup="CtrlHD", mediaInfo={}))                # an x264 encode group: no
        # groups that make encodes make Remuxes too: a real one with no names (imported from disk) or no media info
        for grp, codec in (("ZQ", "h264"), ("HiFi", "VC1"), ("decibeL", "AVC"), ("BMF", "MPEG2")):
            self.assertIsNone(self.judge(releaseGroup=grp, mediaInfo=I.mi(codec, "DTS-HD MA")), grp)
        self.assertIsNone(self.judge(releaseGroup="decibeL", mediaInfo={},
                                     sceneName="Harbor.Lights.2001.1080p.BluRay.REMUX.AVC.DTS-HD.MA-decibeL"))
        self.assertIsNone(self.judge(releaseGroup="edge2020", mediaInfo={}))              # an x265 tier, no names
        # an x264 stream named Remux: a few Blu-rays were mastered with x264, so the codec alone doesn't count
        self.assertIsNone(self.judge(releaseGroup="", mediaInfo=I.mi("x264", "DTS"),
                                     sceneName="Harbor.Lights.2001.1080p.BluRay.REMUX.AVC-NOGRP"))

    def test_web_source_becomes_web_quality(self):
        hit = self.judge(**dict(ENCODE, sceneName="Harbor.Lights.2001.1080p.WEB-DL.DDP5.1.x265-edge2020",
                                originalFilePath=None))
        self.assertEqual(hit["to"], "WEBDL-1080p")
        hit = self.judge(**dict(ENCODE, sceneName="Harbor.Lights.2001.1080p.WEBRip.x265-edge2020",
                                originalFilePath=None))
        self.assertEqual(hit["to"], "WEBRip-1080p")
        hit = T.remux_mislabel(self.model, dict(ENCODE, quality=q(REMUX4K),
                                                sceneName="Harbor.Lights.2001.2160p.BluRay.x265-edge2020"))
        self.assertEqual(hit["to"], "Bluray-2160p")
        # "Web" in a title is not a WEB source; a name that says BluRay is Bluray
        for title in ("Charlottes.Web.2006.1080p.BluRay.x265-edge2020", "Spiders.Web.2019.1080p.BluRay.x265-edge2020",
                      "The.Web.of.Lies.2001.1080p.BDRip.x265-edge2020"):
            hit = self.judge(**dict(ENCODE, sceneName=title, originalFilePath=None))
            self.assertEqual(hit["to"], "Bluray-1080p", title)
        for title in ("Harbor.Lights.2001.1080p.AMZN.WEB.H265-edge2020", "Harbor.Lights.2001.1080p.WEB.x265-edge2020"):
            hit = self.judge(**dict(ENCODE, sceneName=title, originalFilePath=None))
            self.assertEqual(hit["to"], "WEBDL-1080p", title)


class EditorGate(unittest.TestCase):
    good = {"movieFileIds": [12], "quality": {"quality": BLURAY, "revision": REV}}

    def test_the_one_shape(self):
        R = T.quality_editor_refusal
        self.assertEqual(R("radarr", "PUT", "/moviefile/editor", self.good), "")
        self.assertEqual(R("sonarr", "PUT", "/episodefile/editor",
                           {"episodeFileIds": [1, 2], "quality": {"quality": BLURAY}}), "")
        bad = [("radarr", "POST", "/moviefile/editor", self.good),
               ("sonarr", "PUT", "/moviefile/editor", self.good),                         # the other app's editor
               ("radarr", "PUT", "/moviefile/editor", dict(self.good, releaseGroup="X")),
               ("radarr", "PUT", "/moviefile/editor", dict(self.good, sceneName="X")),
               ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": [], "quality": self.good["quality"]}),
               ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": list(range(1, 202)),
                                                       "quality": self.good["quality"]}),
               ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": [True], "quality": self.good["quality"]}),
               ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": [1], "quality": {"quality": {"name": "X"}}}),
               ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": [1], "quality": dict(
                   self.good["quality"], extra=1)}),
               ("radarr", "PUT", "/moviefile/editor", {"movieFileIds": [1], "quality": {
                   "quality": BLURAY, "revision": {"version": 1, "password": "x"}}})]
        for b in bad:
            self.assertTrue(R(*b), b)

    def test_client_refuses_another_shape_before_sending(self):
        cli = T.Client("http://fake", "k", "radarr", "radarr", False, retry_waits=[])
        sent = []
        cli._send = lambda m, p, d: sent.append((m, p)) or []
        with self.assertRaises(T.Abort):
            cli.put("/moviefile/editor", dict(self.good, releaseGroup="X"))
        self.assertEqual(sent, [])
        cli.put("/moviefile/editor", self.good)
        self.assertEqual(sent, [("PUT", "/moviefile/editor")])

    def test_protected_takes_it_only_when_opted_in(self):
        cli = T.Client("http://fake", "k", "radarr", "radarr-4k", True, allow_rename=True, retry_waits=[])
        cli._send = lambda m, p, d: []
        with self.assertRaises(T.Abort):
            cli.put("/moviefile/editor", self.good)
        cli.allow_quality_repair = True
        cli.put("/moviefile/editor", self.good)
        ro = T.Client("http://fake", "k", "radarr", "radarr-archive", True, retry_waits=[])
        ro.allow_quality_repair = True                      # read-only (no renames): still refused
        ro._send = lambda m, p, d: []
        with self.assertRaises(T.Abort):
            ro.put("/moviefile/editor", self.good)


class Repair(unittest.TestCase):
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def setUp(self):
        I.Integration.setUp(self)
        self.radarr.qdefs = copy.deepcopy(QDEFS)
        f = self.radarr.files[1]                             # movie 2
        f.update(copy.deepcopy(ENCODE), quality=q(REMUX, REV))
        self.radarr.files.append(dict(copy.deepcopy(REAL), id=14, movieId=3, quality=q(REMUX)))
        self.radarr.files = [x for x in self.radarr.files if x["id"] != 13]

    def file(self, fid, mem=None):
        return next(x for x in (mem or self.radarr).files if x["id"] == fid)

    def test_dry_run_lists_it_and_writes_nothing(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=False, undo=None)
        self.assertEqual(rc, 0, out)
        self.assertIn("Remux-1080p -> Bluray-1080p", out)
        self.assertIn("because the video was encoded with x265", out)
        self.assertIn("1 file(s) to fix (dry run", out)
        self.assertNotIn("Harbor Lights", out)                              # the real Remux
        for mem in (self.radarr, self.sonarr, self.disney):
            self.assertEqual(mem.writes, [])

    def test_apply_sets_the_quality_alone_renames_and_undo_restores(self):
        before = copy.deepcopy(self.file(12))
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        self.assertEqual(rc, 0, out)
        f = self.file(12)
        self.assertEqual(f["quality"]["quality"], BLURAY)
        self.assertEqual(f["quality"]["revision"], REV)                     # revision kept
        for k in ("releaseGroup", "sceneName", "relativePath", "mediaInfo"):
            self.assertEqual(f.get(k), before.get(k), k)                    # nothing else changed
        self.assertEqual(self.file(14)["quality"]["quality"], REMUX)        # the real Remux stays
        self.assertEqual(self.radarr.writes, [("PUT", "/moviefile/editor"), ("POST", "/command")])
        cmd = self.radarr.commands[-1]                                      # only that file is renamed
        self.assertEqual((cmd["name"], cmd.get("movieId"), cmd.get("files")), ("RenameFiles", 2, [12]))
        journal = out.split("journal: ")[1].split()[0]
        with open(journal) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual([r["phase"] for r in rows if r["path"] == "/moviefile/editor"], ["attempt", "ok"])
        ok = [r for r in rows if r["path"] == "/moviefile/editor" and r["phase"] == "ok"][0]
        self.assertEqual(ok["old"]["quality"]["quality"]["name"], "Remux-1080p")
        self.assertEqual(ok["body"]["quality"]["quality"]["name"], "Bluray-1080p")
        self.assertNotIn("mediaInfo", json.dumps(rows))                     # never the record
        # undo: dry run first (writes nothing), then --apply
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=False, undo=journal)
        self.assertIn("Bluray-1080p -> Remux-1080p", out)
        self.assertEqual(len(self.radarr.writes), n)
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.file(12)["quality"], before["quality"])
        self.assertIn("1 file(s) put back and renamed", out)

    def test_undo_leaves_a_file_changed_since(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        self.file(12)["quality"] = q(WEBDL)                                  # upgraded since
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
        self.assertIn("1 left alone (changed since)", out)
        self.assertEqual(self.file(12)["quality"]["quality"], WEBDL)

    def test_undo_counts_a_file_the_journal_holds_twice_once(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        with open(journal) as fh:
            rows = fh.read()
        with open(journal, "a") as fh:               # the same rows again, as a daily sweep-quality journal can hold
            fh.write(rows)
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=False, undo=journal)
        self.assertIn("1 file(s) would be put back", out)
        self.assertEqual(out.count("Bluray-1080p -> Remux-1080p"), 1)
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
        self.assertIn("1 file(s) put back and renamed", out)
        self.assertNotIn("changed since", out)

    def test_the_activity_log_offers_the_right_undo(self):
        for name in ("quality-20261210-101010.jsonl", "sweep-quality-20261210.jsonl"):
            self.assertEqual(S.journal_undo(name, "/s/j/" + name), ["repair-quality", "--undo", "/s/j/" + name])
        self.assertIsNone(S.journal_undo("quality-undo-20261210-101010.jsonl", "/s/j/q"))   # an undo has no undo

    def test_a_file_changed_since_the_dry_run_is_left_alone(self):
        rows = T.mislabeled_remux_files(self.model, "radarr", self.radarr, "radarr")
        self.assertEqual([r["file"] for r in rows], [12])
        self.file(12)["quality"] = q(BLURAY)                                 # fixed by hand meanwhile
        j = T.Journal(os.path.join(self.tmp, "q.jsonl"))
        self.assertEqual(T.repair_quality_write(self.model, "radarr", self.radarr, "radarr", rows, j, lambda s: None), 0)
        self.assertEqual(self.radarr.writes, [])

    def test_protected_libraries_are_never_written(self):
        self.disney.qdefs = copy.deepcopy(QDEFS)
        self.disney.items = [{"id": 9, "title": "Harbor Lights", "year": 2001, "qualityProfileId": 1}]
        self.disney.files = [dict(copy.deepcopy(ENCODE), id=91, movieId=9, quality=q(REMUX))]
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None, only=["radarr-archive"])
        self.assertEqual(rc, 0, out)
        self.assertIn("radarr-archive: 1 file(s)", out)
        self.assertIn("protected (Read only): report only", out)
        self.assertEqual(self.disney.writes, [])
        self.assertEqual(self.file(91, self.disney)["quality"]["quality"], REMUX)
        # and the write itself is refused by the protected client, whatever calls it
        cli = I.Guarded(self.disney, self.model, "radarr-archive")
        with self.assertRaises(T.Abort):
            cli.put("/moviefile/editor", {"movieFileIds": [91], "quality": {"quality": BLURAY}})

    def test_the_sweep_finds_recent_imports_and_fixes_only_when_on(self):
        self.radarr.history = [{"eventType": "downloadFolderImported", "movieId": 2, "date": "2026-12-01T10:00:00Z",
                                "sourceTitle": ENCODE["sceneName"], "data": {}}]
        j = T.Journal(os.path.join(self.tmp, "s.jsonl"))
        lines = []
        k = T.repair_quality_recent(self.model, {"radarr": self.clients["radarr"]}, "2026-11-30T00:00:00Z", False, j,
                                    lines.append)
        self.assertEqual(k, (1, 0))
        self.assertEqual(self.radarr.writes, [])
        self.assertIn("should be Bluray-1080p", "\n".join(lines))
        k = T.repair_quality_recent(self.model, {"radarr": self.clients["radarr"]}, "2026-11-30T00:00:00Z", True, j,
                                    lines.append)
        self.assertEqual(k, (1, 1))
        self.assertEqual(self.file(12)["quality"]["quality"], BLURAY)

    def gate_bodies(self, mem):
        """every editor body sent through mem, each checked against the real gate"""
        bodies, orig = [], mem.put

        def put(p, b):
            if p.endswith("/editor"):
                bodies.append(T.quality_editor_refusal(mem.app, "PUT", p, b))
            return orig(p, b)
        mem.put = put
        return bodies

    def test_every_body_sent_passes_the_real_gate(self):
        bodies = self.gate_bodies(self.radarr)
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
        self.assertEqual(bodies, ["", ""])                                    # the repair and its undo

    def test_a_refused_edit_still_renames_the_files_already_set(self):
        self.file(11).update(copy.deepcopy(ENCODE), quality=q(REMUX))        # a second one (movie 1)
        orig, k = self.radarr.put, {"n": 0}

        def put(p, b):
            if p.endswith("/editor"):
                k["n"] += 1
                if k["n"] == 2:
                    raise RuntimeError("PUT /moviefile/editor: HTTP 500 boom")
            return orig(p, b)
        self.radarr.put = put
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        self.assertEqual(rc, 0, out)
        done = [x["id"] for x in self.radarr.files if x["quality"]["quality"]["name"] == "Bluray-1080p"]
        self.assertEqual(len(done), 1)
        renamed = [c for c in self.radarr.commands if c["name"] == "RenameFiles"]
        self.assertEqual([c["files"] for c in renamed], [done])               # the one set is renamed
        self.assertIn("Radarr/Sonarr refused the quality change", out)
        self.assertIn("1 of 2 file(s) set to their quality and renamed", out)  # the count is the truth

    def test_the_total_leaves_out_report_only_libraries(self):
        real = T.quality_repair_writable
        T.quality_repair_writable = lambda m, n: (False, "protected (Read only): report only")
        try:
            rc, out = self.run_cmd(T.cmd_repair_quality, apply=False, undo=None)
            self.assertIn("0 file(s) to fix (dry run: nothing was sent; add --apply); 1 more in report-only", out)
            rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
            self.assertIn("0 of 0 file(s) set to their quality and renamed; 1 more in report-only libraries", out)
        finally:
            T.quality_repair_writable = real
        self.assertEqual(self.radarr.writes, [])

    def test_undo_counts_report_only_files_apart(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        real = T.quality_repair_writable
        T.quality_repair_writable = lambda m, n: (False, "protected (Read only): report only")
        try:
            rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
        finally:
            T.quality_repair_writable = real
        self.assertIn("0 file(s) put back and renamed; 1 report only", out)
        self.assertEqual(self.file(12)["quality"]["quality"], BLURAY)

    def test_undo_leaves_another_titles_file_alone(self):
        """1.3.0 (C14-2, 171a): Radarr was rebuilt, so number 12 is another movie's file, at the same quality"""
        next(m for m in self.radarr.items if m["id"] == self.file(12)["movieId"])["tmdbId"] = 12345
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        with open(journal) as fh:
            rows = [json.loads(x) for x in fh]
        mv = next(m for m in self.radarr.items if m["id"] == self.file(12)["movieId"])
        put = next(r for r in rows if r["method"] == "PUT" and r["phase"] == "ok")
        self.assertEqual((put["tmdb"], put["title"], put["file_name"]),
                         (mv["tmdbId"], f"{mv['title']} ({mv['year']})", os.path.basename(ENCODE["relativePath"])))
        n, was = len(self.radarr.writes), dict(mv)

        def undo(old_journal, **now_is):
            mv.clear()
            mv.update(was, **now_is)
            if old_journal:                                   # before 1.3.0 a row held the title only
                with open(journal, "w") as fh:
                    fh.writelines(json.dumps({k: v for k, v in r.items() if k not in ("tmdb", "file_name")}) + "\n" for r in rows)
            _rc, said = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
            return said
        for old in (False, True):
            said = undo(old, title="Another Movie", tmdbId=999)
            self.assertIn("left alone: that number is Another Movie", said)
            self.assertIn("0 file(s) put back and renamed; 1 left alone (their number is another title's", said)
        self.assertEqual(undo(True, title="") .count("couldn't be read, so whether"), 1)
        self.file(12)["dateAdded"] = "2099-01-01T00:00:00Z"
        self.assertIn("a file added after this change", undo(True))
        self.assertEqual(len(self.radarr.writes), n)                          # nothing was sent
        self.file(12).pop("dateAdded")
        self.assertIn("1 file(s) put back", undo(True))

    def test_undo_reads_the_file_names_older_searches_wrote(self):
        f, it = {"movieId": 1}, {"title": "It", "year": 2017, "tmdbId": 5}
        cli = type("C", (), {"get": lambda _s, _p: it})()
        for was, same in (("It (2017) [Remux-1080p].mkv", True), ("Italian (2017) [Remux-1080p].mkv", False), ("It (1990).mkv", False)):
            self.assertEqual(T.undo_other_title(cli, "radarr", {"title": was, "at": "2026-12-01T10:00:00"}, f, {}) == "", same, was)
        ep = type("C", (), {"get": lambda _s, _p: {"title": "It", "tvdbId": 5}})()
        for sn, same in ((1, True), (2, False)):              # the same series, another season's file
            self.assertEqual(T.undo_other_title(ep, "sonarr", {"title": "It S01", "tvdb": 5}, {"seriesId": 1, "seasonNumber": sn}, {}) == "",
                             same)

    def test_undo_with_nothing_or_a_gone_file(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        self.radarr.files = [x for x in self.radarr.files if x["id"] != 12]   # deleted since
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal)
        self.assertIn("1 no longer exist", out)
        empty = os.path.join(self.tmp, "empty.jsonl")
        with open(empty, "w") as fh:
            fh.write(json.dumps({"method": "POST", "path": "/command", "phase": "ok"}) + "\n")
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=empty)
        self.assertIn("nothing to undo in this journal", out)

    def test_skips_a_missing_quality_and_a_gone_file(self):
        rows = T.mislabeled_remux_files(self.model, "radarr", self.radarr, "radarr")
        j = T.Journal(os.path.join(self.tmp, "q.jsonl"))
        lines = []
        self.radarr.qdefs = [d for d in self.radarr.qdefs if d["quality"]["name"] != "Bluray-1080p"]
        self.assertEqual(T.repair_quality_write(self.model, "radarr", self.radarr, "radarr", rows, j, lines.append), 0)
        self.assertIn("Radarr/Sonarr has no quality named Bluray-1080p", "\n".join(lines))
        self.radarr.qdefs = copy.deepcopy(QDEFS)
        self.radarr.files = [x for x in self.radarr.files if x["id"] != 12]
        self.assertEqual(T.repair_quality_write(self.model, "radarr", self.radarr, "radarr", rows, j, lines.append), 0)
        self.assertIn("the file is gone since", "\n".join(lines))
        self.assertEqual(self.radarr.writes, [])

    def test_the_sweep_skips_a_replaced_file_and_a_gone_title(self):
        self.radarr.history = [
            {"eventType": "downloadFolderImported", "movieId": 2, "date": "2026-12-01T10:00:00Z",
             "sourceTitle": ENCODE["sceneName"], "data": {"importedPath": "/movies/elsewhere/old.mkv"}},
            {"eventType": "downloadFolderImported", "movieId": 77, "date": "2026-12-01T11:00:00Z",
             "sourceTitle": "Gone.2001.1080p.BluRay.x265-edge2020", "data": {}}]
        self.file(12)["path"] = "/movies/Hacksaw Ridge (2016)/now.mkv"
        lines = []
        rows = T.recent_mislabeled_remux(self.model, "radarr", self.radarr, "radarr", "2026-11-30T00:00:00Z",
                                         lines.append)
        self.assertEqual(rows, [])                                             # replaced since this import

    def test_sonarr_files_are_found_repaired_and_put_back(self):
        srem = {"id": 20, "name": "Bluray-1080p Remux", "source": "blurayRaw", "resolution": 1080}
        sbr = {"id": 7, "name": "Bluray-1080p", "source": "bluray", "resolution": 1080}
        self.sonarr.qdefs = [{"id": 1, "quality": srem, "title": "x"}, {"id": 2, "quality": sbr, "title": "y"}]
        f = self.sonarr.files[0]
        before = q(srem)
        f.update(releaseGroup="edge2020", mediaInfo=I.mi("x265", "AAC"), quality=copy.deepcopy(before),
                 sceneName="Example.Show.S01E01.1080p.BluRay.x265-edge2020")
        bodies = self.gate_bodies(self.sonarr)
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None, only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertEqual(f["quality"]["quality"]["name"], "Bluray-1080p")
        cmd = self.sonarr.commands[-1]
        self.assertEqual((cmd["name"], cmd.get("seriesId"), cmd["files"]), ("RenameFiles", f["seriesId"], [f["id"]]))
        journal = out.split("journal: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=journal, only=None)
        self.assertEqual(f["quality"], before)
        self.assertEqual(bodies, ["", ""])

    def test_undo_labels_leaves_quality_rows_to_repair_quality(self):
        rc, out = self.run_cmd(T.cmd_repair_quality, apply=True, undo=None)
        journal = out.split("journal: ")[1].split()[0]
        n = len(self.radarr.writes)
        rc, out = self.run_cmd(T.cmd_undo_labels, journal=journal, apply=True)
        self.assertEqual(len(self.radarr.writes), n)                          # no editor PUT from undo-labels
        self.assertIn("repair-quality --undo", out)
        self.assertEqual(self.file(12)["quality"]["quality"], BLURAY)

    def test_the_audit_reads_each_file_list_once(self):
        import collections
        cnt = collections.Counter()
        for mem in (self.radarr, self.sonarr):
            g = mem.get

            def get(p, g=g, app=mem.app):
                if p.startswith("/moviefile") or p.startswith("/episodefile"):
                    cnt[(app, p.split("?")[1].split("=")[0] if "?" in p else p)] += 1
                return g(p)
            mem.get = get
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        series = len(self.sonarr.items)
        self.assertEqual(cnt[("sonarr", "seriesId")], series)                 # one /episodefile read per series
        self.assertLessEqual(sum(v for (a, _), v in cnt.items() if a == "radarr"), 2)
        self.assertIn("held as Remux but encoded: 1 file(s)", out)

    def test_audit_reports_it_in_mismatches(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        self.assertIn("held as Remux but encoded: 1 file(s)", out)
        with open(T.state_path(self.model, "mismatches.json")) as fh:
            mm = json.load(fh)["instances"]["radarr"]
        self.assertEqual(mm["remux_mislabeled"], 1)
        r = mm["remux"][0]
        self.assertEqual((r["title"], r["quality"], r["to"], r["file"]), ("Hacksaw Ridge (2016)", "Remux-1080p",
                                                                          "Bluray-1080p", 12))
        self.assertTrue(r["why"])
        self.assertEqual(self.radarr.writes, [])


class InTheSweep(JC.SweepState):
    """the sweep loop itself: it looks for recent imports held as Remux after each batch, writes only with
    sweep.repair_quality: true, journals in sweep-quality-*, and moves _quality_since on"""

    def setUp(self):
        super().setUp()
        self.radarr.qdefs = copy.deepcopy(QDEFS)
        self.radarr.files[1].update(copy.deepcopy(ENCODE), quality=q(REMUX, REV))       # movie 2
        self.radarr.history = [{"eventType": "downloadFolderImported", "movieId": 2,
                                "date": T.datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                                "sourceTitle": ENCODE["sceneName"], "data": {}}]
        self.reapply()

    def reapply(self):
        import test_sweep_and_apply as SA
        SA.SweepLock.applied(self)                                 # the sweep runs only on a verify of this state

    def run_sweep(self):
        from unittest import mock
        with mock.patch.object(T, "search_target", self.fake_search):
            rc, out = self.sweep(only=["radarr"])
        return rc, out

    def editor_puts(self):
        return [w for w in self.radarr.writes if w == ("PUT", "/moviefile/editor")]

    def journals(self):
        import glob
        return glob.glob(os.path.join(self.model.state_dir, "journals", "sweep-quality-*.jsonl"))

    def sweep_state(self):
        with open(os.path.join(self.model.state_dir, "sweep-state.json")) as fh:
            return json.load(fh)

    def run_sweep_writing_nothing(self):
        """the sweep with its writes and commands snapshotted first (setUp's apply wrote some): none may be added,
        and no sweep-quality journal is started"""
        w0, c0 = list(self.radarr.writes), list(self.radarr.commands)
        rc, out = self.run_sweep()
        self.assertEqual(self.radarr.writes, w0)
        self.assertEqual(self.radarr.commands, c0)
        self.assertEqual(self.journals(), [])
        return rc, out

    def test_off_by_default_it_reports_and_writes_nothing(self):
        self.assertNotIn("repair_quality", self.model.c.get("sweep") or {})
        rc, out = self.run_sweep_writing_nothing()
        self.assertIn("1 recent import(s) held as Remux but encoded; sweep.repair_quality is off", out)
        self.assertEqual(self.editor_puts(), [])
        self.assertEqual(self.file12()["quality"]["quality"], REMUX)
        self.assertIn("_quality_since", self.sweep_state())

    def turn(self, value):
        self.model.c["sweep"]["repair_quality"] = value
        self.reapply()

    def test_on_it_sets_the_quality_renames_and_journals(self):
        self.turn(True)
        rc, out = self.run_sweep()
        self.assertIn("their quality was set and they were renamed", out)
        self.assertEqual(self.editor_puts(), [("PUT", "/moviefile/editor")])
        self.assertEqual(self.file12()["quality"]["quality"], BLURAY)
        self.assertTrue(any(c["name"] == "RenameFiles" and c.get("files") == [12] for c in self.radarr.commands))
        js = self.journals()
        self.assertEqual(len(js), 1, js)
        with open(js[0]) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertIn("/moviefile/editor", {r["path"] for r in rows})

    def test_on_but_refused_it_says_none_was_set(self):
        self.turn(True)
        orig = self.radarr.put

        def put(p, b):
            if p.endswith("/editor"):
                raise RuntimeError("PUT /moviefile/editor: HTTP 400 refused")
            return orig(p, b)
        self.radarr.put = put
        rc, out = self.run_sweep()
        self.assertNotIn("their quality was set", out)
        self.assertIn("1 recent import(s) held as Remux but encoded; 0 set to their quality and renamed, 1 left", out)
        self.assertEqual(self.file12()["quality"]["quality"], REMUX)

    def test_on_in_a_report_only_library_it_says_none_was_set(self):
        self.turn(True)
        with mock.patch.object(T, "quality_repair_writable", lambda m, n: (False, "report only")):
            rc, out = self.run_sweep_writing_nothing()
        self.assertNotIn("their quality was set", out)
        self.assertIn("0 set to their quality and renamed, 1 left as they are", out)

    def test_a_truthy_value_that_is_not_true_never_writes(self):
        self.turn(1)
        self.run_sweep_writing_nothing()
        self.assertEqual(self.editor_puts(), [])

    def file12(self):
        return next(x for x in self.radarr.files if x["id"] == 12)


for _k in [k for k in vars(JC.SweepState) if k.startswith("test_")]:
    setattr(InTheSweep, _k, None)              # its own tests run in their own module, not again here


class Config(unittest.TestCase):
    def model_with(self, **top):
        import tempfile
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        sweep = top.pop("sweep", None)
        c.update(top)
        if sweep is not None:
            c.setdefault("sweep", {}).update(sweep)
        d = tempfile.mkdtemp()
        p = os.path.join(d, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p)

    def test_the_lists_and_flag_are_checked(self):
        with self.assertRaises(T.Abort):
            self.model_with(quality_repair={"rename_only_libraries": ["radarr"]})        # managed
        with self.assertRaises(T.Abort):
            self.model_with(quality_repair={"rename_only_libraries": ["radarr-archive"]})  # protect, no rename
        with self.assertRaises(T.Abort):
            self.model_with(quality_repair={"libraries": []})
        with self.assertRaises(T.Abort):
            self.model_with(sweep={"repair_quality": "yes"})
        m = self.model_with(sweep={"repair_quality": True})
        self.assertTrue(m.c["sweep"]["repair_quality"])

    def test_rename_only_library_opt_in(self):
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        c["instances"]["radarr-archive"]["rename"] = True
        import tempfile
        p = os.path.join(tempfile.mkdtemp(), "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        m = T.Model(config_path=p)
        ok, why = T.quality_repair_writable(m, "radarr-archive")
        self.assertFalse(ok)
        self.assertIn("rename_only_libraries", why)
        c["quality_repair"] = {"rename_only_libraries": ["radarr-archive"]}
        with open(p, "w") as fh:
            json.dump(c, fh)
        m = T.Model(config_path=p)
        self.assertEqual(T.quality_repair_writable(m, "radarr-archive"), (True, ""))
        self.assertEqual(T.quality_repair_writable(m, "radarr"), (True, ""))
        self.assertFalse(T.quality_repair_writable(m, "not-listed")[0])

    def test_connect_opts_in_only_the_listed_rename_only_library(self):
        from unittest import mock
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        c["instances"]["radarr-archive"]["rename"] = True
        import tempfile
        p = os.path.join(tempfile.mkdtemp(), "instances.json")

        def opted(listed):
            c["quality_repair"] = {"rename_only_libraries": listed}
            with open(p, "w") as fh:
                json.dump(c, fh)
            m = T.Model(config_path=p)
            st = {"appName": "Radarr", "version": "5.28.0.10274"}
            with mock.patch.object(T, "discover", lambda model: {"radarr-archive": ("http://127.0.0.1:9/api/v3", "k")}), \
                    mock.patch.object(T.Client, "get", lambda self, path, *a, **k: st):
                got = T.connect(m, ["radarr-archive"])
            return got["radarr-archive"][0].allow_quality_repair
        self.assertTrue(opted(["radarr-archive"]))
        self.assertFalse(opted([]))

    def test_sweep_default_is_off_and_known(self):
        self.assertIn("repair_quality", T.KNOWN_SWEEP_KEYS)
        self.assertIn("quality_repair", T.KNOWN_CONFIG_KEYS)
        with open(os.path.join(os.path.dirname(HERE), "config", "instances.example.json")) as fh:
            ex = json.load(fh)
        self.assertNotEqual((ex.get("sweep") or {}).get("repair_quality"), True)


class FixArea(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_rows_on_to_fix_with_the_command(self):
        svc = self.service(jobs={})
        wj(self.state, "mismatches.json", {"instances": {"radarr": {"app": "radarr", "counts": {}, "rows": [],
            "remux_mislabeled": 1, "remux": [{"title": "Harbor Lights (2001)", "item": 2, "file": 12, "season": None,
                                              "name": "Harbor Lights (2001) [Remux-1080p].mkv",
                                              "quality": "Remux-1080p", "to": "Bluray-1080p",
                                              "why": ["the video was encoded with x265 (a Remux is never re-encoded)"]}]}}})
        it = [i for i in svc.fix_items() if i["area"] == "mislabeled-remux"]
        self.assertEqual(len(it), 1)
        it = it[0]
        self.assertEqual(it["library"], "radarr")
        self.assertIn("labeled Remux-1080p; it is an encode, so it should be Bluray-1080p", it["detail"])
        self.assertIn("encoded with x265", " ".join(it["why"]))      # the reason on its own line
        self.assertIn("repair-quality", " ".join(map(str, it["cmd"] if isinstance(it["cmd"], list) else [it["cmd"]])))
        self.assertEqual(it["link"], "/title?lib=radarr&id=2")
        self.assertEqual(S.FIX_TAB_OF["mislabeled-remux"], "problems")
        html = S.render_fix([dict(it, ignored=False)], area="mislabeled-remux")
        self.assertIn("Encodes Radarr/Sonarr holds as Remux", html)


if __name__ == "__main__":
    unittest.main()
