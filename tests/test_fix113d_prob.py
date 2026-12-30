"""Fix round of 2026-12-22 (code review SAFE and TOOL): what is a second copy, decided once in arrtool and by default "may
be your only copy"; Quarantine… checks it again right before the move; the low score's own drop and no other; hand-picked
files at their until score; a format for a few titles; empty files; priorities; releases that only wait. Offline, made-up
titles. Run: python3 -m unittest tests.test_fix113d_prob"""
import argparse, json, os, re, shutil, sys, tempfile, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_storage_audit as SA  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY  # noqa: E402

LABEL = "LEGACYREPLACE"
MB = 1000 * 1000


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


# (the title, its year, the kept file, the other file, is it a second copy). A name with "/" is a folder under the title's
MOVIES = [
    # the same film, the same cut
    ("The Harbor", 2001, "The Harbor (2001) [Bluray-1080p][x265]-GRP.mkv", "The.Harbor.2001.1080p.BluRay.x264-MAKER.mkv", True),
    ("The Harbor", 2001, "The Harbor (2001) [Bluray-1080p][x265]-GRP.mkv", "The Harbor (2001).mkv", True),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "the.harbor.2001.720p.web-dl.ddp5.1.h.264-abc.avi", True),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) (1080p BluRay x265 10bit AAC 5.1 Maker) [QxR].mkv", True),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor {tmdb-77}.mkv", True),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001)/The.Harbor.2001.PROPER.1080p.mkv", True),
    ("The Harbor", 2001, "The Harbor (2001) Directors Cut [1080p].mkv", "The.Harbor.2001.Director's.Cut.720p.mkv", True),
    ("Tom & Ann: Café", 2010, "Tom & Ann - Cafe (2010).mkv", "Tom.and.Ann.Cafe.2010.1080p.mkv", True),
    ("2012", 2009, "2012 (2009).mkv", "2012.2009.1080p.mkv", True),
    # another film
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks II.mkv", False),
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks II (1979) [1080p].mkv", False),
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks.2.1080p.BluRay.x264-GRP.mkv", False),
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks (2006).mkv", False),
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks.mkv", False),
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks 1080p.mkv", False),
    ("Rocks", 1976, "Rocks (1976) [1080p].mkv", "Rocks {tmdb-78}.mkv", False),
    ("Dunes", 2021, "Dunes (2021).mkv", "Dunes.Part.Two.2160p.WEB-DL.mkv", False),
    ("Dunes", 2021, "Dunes (2021).mkv", "Dunes.Part.Two.2021.2160p.WEB-DL.mkv", False),
    ("Pay Bob", 2003, "Pay Bob (2003).mkv", "Pay.Bob.Vol.2.2003.mkv", False),
    ("Alien Tide", 1979, "Alien Tide (1979).mkv", "Alien Tides 1979.mkv", False),
    ("It", 2017, "It (2017).mkv", "Split (2017).mkv", False),
    ("It", 2017, "It (2017).mkv", "The.Pitch.2017.1080p.mkv", False),
    ("Up", 2009, "Up (2009).mkv", "Superb.2009.mkv", False),
    ("2012", 2009, "2012 (2009).mkv", "2012.1080p.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "odd name.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (1974)/The Harbor (2001).mkv", False),
    # another cut
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "The Harbor (2001) Director's Cut [1080p].mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "The.Harbor.2001.EXTENDED.1080p.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "The Harbor (2001) {edition-Rogue Cut}.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "The.Harbor.2001.1080p.BluRay.x264-UNRATED.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) Theatrical [720p].mkv", "The.Harbor.2001.Unrated.1080p.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) Uncut [720p].mkv", "The.Harbor.2001.1080p.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "The.Harbor.2001.3D.1080p.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "Director's Cut/The.Harbor.2001.1080p.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) [720p].mkv", "The.Harbor.2001.FRENCH.1080p.mkv", False),
    # an extra or a part
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) Making Of.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) [1080p]-behindthescenes.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) 1080p x265-trailer.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "Featurettes/The Harbor (2001).mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) cd2.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The.Harbor.2001.1080p.BluRay.x264-CD2.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001) cd1.mkv", "The Harbor (2001).mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) Part 2.mkv", False),
    ("The Harbor", 2001, "The Harbor (2001).mkv", "The Harbor (2001) S01E01.mkv", False),
]
E1, E2, E3 = ("Tides - S01E0%d - %s [WEBDL-1080p][x265]-GRP.mkv" % x for x in ((1, "Pilot"), (2, "The Wreck"), (3, "Low Water")))
SHOWS = [
    # the same episode
    ("Tides", 2010, [E1, E2], "Tides - S01E02 - The Wreck.mkv", True),
    ("Tides", 2010, [E1, E2], "Season 1/Tides - S01E02 - The Wreck [SDTV].avi", True),
    ("Tides", 2010, [E1, E2], "Tides Season 1/Tides.S01E02.The.Wreck.720p.HDTV.x264-ABC.mkv", True),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E01.mkv", True),
    ("Tides", 2010, [E1, E2], "tides.2010.s01e01.1080p.web.h264-abc.mkv", True),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E01E02.mkv", True),
    ("Tides", 2010, [E1, E2, E3], "Tides.2010.S01E01-E03.1080p.WEB.mkv", True),
    ("Tides", 2010, [E1, E2, E3], "Tides.2010.S01E01-03.1080p.WEB.mkv", True),
    ("Tides", 2010, ["Tides - S01E01-E02 - Pilot + The Wreck.mkv"], "Tides (2010) - S01E01-02.mkv", True),
    ("Tides", 2010, ["Tides - S00E03 - The Reel.mkv"], "Tides - S00E03 - The Reel.avi", True),
    ("Tides (2003)", 2004, ["Tides (2003) - S01E01 - 33.mkv"], "Tides.2003.S01E01.1080p.mkv", True),
    # episodes no kept file holds
    ("Tides", 2010, [E1, E3], "Tides.2010.S01E01-E03.1080p.WEB.mkv", False),
    ("Tides", 2010, [E1, E3], "Tides (2010) - S01E01-03.mkv", False),
    ("Tides", 2010, [E1, E3], "Tides (2010) - S01E01 - E03.mkv", False),
    ("Tides", 2010, [E1, E3], "Tides (2010) - S01E01E03.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E02E03.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E03-E01.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E01+E02.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E01 & E02.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S02E01.mkv", False),
    ("Tides", 2010, ["Tides - S01E01-E02 - Pilot + The Wreck.mkv"], "Tides (2010) - S01E01.mkv", False),
    # another show, story, part or extra
    ("Tides", 2010, [E1, E2], "Other.Show.1978.S01E01.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides.1978.S01E01.1080p.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides.New.Orleans.S01E02.1080p.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides.S01E01.1080p.WEB.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides - S01E01 - Pilot.mkv", False),              # any show has a "Pilot"
    ("Tides", 2010, [E1, E2], "Tides - S01E02 - Another Story.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E02 - Another Story.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E01.Part2.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - S01E01 Making Of 1080p.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides.2010.S01E01.EXTENDED.1080p.mkv", False),
    ("Tides", 2010, [E1, E2], "Season 2/Tides - S01E02 - The Wreck.mkv", False),
    ("Tides", 2010, [E1, E2], "Extras/Tides - S01E02 - The Wreck.mkv", False),
    ("Tides", 2010, ["Tides - S00E03.mkv"], "Tides (2010) - S00E03.mkv", False),
    ("Tides", 2010, [E1, E2], "S01E01.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) - 1x01.mkv", False),
    ("Tides", 2010, [E1, E2], "Tides (2010) making of.mkv", False),
    ("Tides (2003)", 2004, ["Tides (2003) - S01E04 - The Wreck.mkv"], "Tides - S01E04 - The Wreck.mkv", False),
]


class SecondCopy(unittest.TestCase):
    """SAFE-2, TOOL-2, TOOL-3"""
    def test_movies(self):
        for title, year, kept, name, want in MOVIES:
            with self.subTest(name=name, kept=kept):
                d = f"/m/{title} ({year})"
                got = T.second_copy_of(f"{d}/{name}", [f"{d}/{kept}"], True, title, year, {"tmdb": 77}, d)
                self.assertEqual(got, [f"{d}/{kept}"] if want else None)

    def test_episodes(self):
        for title, year, kept, name, want in SHOWS:
            with self.subTest(name=name, kept=kept):
                d = f"/tv/{title}"
                got = T.second_copy_of(f"{d}/{name}", [f"{d}/Season 1/{k}" for k in kept], False, title, year, {}, d)
                self.assertEqual(bool(got), want)

    def test_enough_names_both_ways(self):
        rows = [r[-1] for r in MOVIES + SHOWS]
        self.assertGreaterEqual(len(rows), 40)
        self.assertGreaterEqual(rows.count(True), 15)
        self.assertGreaterEqual(rows.count(False), 25)

    def test_a_range_names_every_kept_file_it_rests_on(self):
        got = T.second_copy_of("/tv/Tides.2010.S01E01-E03.mkv", ["/tv/" + x for x in (E1, E2, E3)], False, "Tides", 2010)
        self.assertEqual(got, ["/tv/" + x for x in (E1, E2, E3)])

    def test_the_apps_own_edition_of_the_kept_file_counts(self):
        k, p = "/m/The Harbor (2001) [720p].mkv", "/m/The.Harbor.2001.1080p.mkv"
        self.assertTrue(T.second_copy_of(p, [k], True, "The Harbor", 2001, cuts={k: ""}))
        self.assertIsNone(T.second_copy_of(p, [k], True, "The Harbor", 2001, cuts={k: "Director's Cut"}))
        self.assertTrue(T.second_copy_of("/m/The.Harbor.2001.Directors.Cut.mkv", [k], True, "The Harbor", 2001,
                                         cuts={k: "Director's Cut"}))

    def test_no_kept_file(self):
        self.assertIsNone(T.second_copy_of("/m/The Harbor (2001).mkv", [], True, "The Harbor", 2001))
        self.assertIsNone(T.second_copy_of("/m/The Harbor (2001).mkv", ["/m/The Harbor (2001).mkv"], True, "The Harbor", 2001))


class Walk(SA.StorageBase):
    """the storage check on real files: Rocks II beside Rocks, and a kept "file" that is the same file"""
    def test_the_check(self):
        mv = os.path.join(self.md, "media", "movies", "Fast Five (2011)")
        SA.mk(os.path.join(mv, "Fast Five (2011).mkv"), 90 * MB)
        two = SA.mk(os.path.join(mv, "Fast.Five.2011.720p.mkv"), 60 * MB)
        SA.mk(os.path.join(mv, "Fast.Five.2.1080p.mkv"), 60 * MB)
        os.link(os.path.join(mv, "Fast Five (2011).mkv"), os.path.join(mv, "Fast.Five.2011.same.1080p.mkv"))
        os.link(os.path.join(mv, "Fast Five (2011).mkv"), os.path.join(mv, "Fast.Five.2011.1080p.mkv"))
        _rc, _out, rep = self.audit()
        got = {os.path.basename(r["path"]): r for r in rep["fs"]["untracked"]}
        self.assertEqual({k: v["why"] for k, v in got.items()},
                         {"Fast.Five.2011.720p.mkv": "second", "Fast.Five.2.1080p.mkv": "not-matched",
                          "Fast.Five.2011.same.1080p.mkv": "not-matched", "Fast.Five.2011.1080p.mkv": "not-matched"})
        self.assertEqual([os.path.basename(k) for k in got[os.path.basename(two)]["kept_files"]], ["Fast Five (2011).mkv"])


class Quarantine(unittest.TestCase):
    """SAFE-3: arrtool's own command takes only a second copy, and looks at the kept file right before the move"""
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "data")
        self.m = T.Model(config_path=I.CONFIG, need_overlay=False)
        self.m.c.update(storage={"path_map": {"/data": self.root}}, quarantine={"enabled": True})
        self.m.c["instances"] = {"radarr": {"app": "radarr", "mode": "tiered"}}
        self.m.state_dir = os.path.join(self.tmp, "state")
        self.d = os.path.join(self.root, "movies", "Rocks (1976)")
        self.kept = self.touch("Rocks (1976) [1080p].mkv")
        self.two = self.touch("Rocks.1976.720p.mkv")
        self.sequel = self.touch("Rocks II.mkv")
        self.edition = ""
        self.report("second", self.two, self.sequel)
        test = self

        class Arr:
            def get(self, path):
                if path.startswith("/moviefile"):
                    return [{"id": 9, "movieId": 1, "edition": test.edition,
                             "path": "/data/movies/Rocks (1976)/Rocks (1976) [1080p].mkv"}]
                if path == "/movie":
                    return [{"id": 1, "title": "Rocks", "year": 1976, "path": "/data/movies/Rocks (1976)", "hasFile": True}]
                return {} if path.startswith("/config") else []
        self.clients = {"radarr": (Arr(), "radarr", "6")}

    def touch(self, name, data="x" * 64):
        p = os.path.join(self.d, name)
        os.makedirs(self.d, exist_ok=True)
        with open(p, "w") as fh:
            fh.write(data)
        return p

    def report(self, why, *paths, **kw):
        kw.setdefault("kept_files", [self.kept])
        I.wjson(T.state_path(self.m, "storage-audit.json"),
                {"fs": {"untracked": [dict({"path": p, "gb": 1.0, "why": why}, **kw) for p in paths]}})

    def act(self, p, preview=False):
        out = []
        T.act_quarantine(self.m, argparse.Namespace(do="quarantine", target=T.quarantine_id(p), preview=preview, understood=True),
                         os.path.join(self.m.state_dir, "journals", "actions-20261222.jsonl"), lambda **r: out.append(r),
                         clients=self.clients, snap={"configured": False}, day="20261222")
        return out[-1]

    def refused(self, p, words):
        r = self.act(p, True)["preview"]["rows"][0]
        self.assertFalse(r["ok"])
        self.assertIn(words, r["why"])
        with self.assertRaises(T.Abort) as e:
            self.act(p)
        self.assertIn(words, str(e.exception))
        self.assertTrue(os.path.exists(p))

    def test_a_second_copy_moves_and_the_confirm_names_the_kept_file(self):
        p = self.act(self.two, True)["preview"]
        self.assertEqual((p["rows"][0]["ok"], p["rows"][0]["kept_files"]), (True, [self.kept]))
        h = re.sub(r"<[^>]+>|\s", "", S.client_confirm_text({"do": "quarantine"}, p))
        self.assertRegex(h, r"Kept:[^:]*Rocks\(1976\)\[1080p\]\.mkv")
        self.assertIn("Moved 1 file", self.act(self.two)["message"])
        self.assertFalse(os.path.exists(self.two))

    def test_what_the_check_called_maybe_only_is_refused(self):
        for why in ("not-matched", "no-title", ""):
            self.report(why, self.two)
            self.refused(self.two, "it may be your only copy")

    def test_the_word_of_an_older_check_is_not_enough(self):
        self.report("second", self.two, kept_files=None)
        self.refused(self.two, "Press Check again")

    def test_a_wrong_second_in_the_report_is_judged_again(self):
        self.refused(self.sequel, "no second copy of it on the disk now")
        self.edition = "Director's Cut"
        self.refused(self.two, "no second copy of it on the disk now")

    def test_the_kept_file_gone_empty_or_a_link(self):
        os.remove(self.kept)
        self.refused(self.two, "no second copy")
        os.symlink(self.two, self.kept)
        self.refused(self.two, "still used")                     # what the app's own path leads to
        os.remove(self.kept)
        os.link(self.two, self.kept)
        self.refused(self.two, "no second copy")
        os.remove(self.kept)
        self.touch(os.path.basename(self.kept), "")
        self.refused(self.two, "no second copy")

    def test_looked_at_once_more_right_before_the_move(self):
        real = T.quarantine_with_sidecars

        def late(change, words):
            def f(*a, **k):
                rows = real(*a, **k)
                self.assertTrue(rows[0]["ok"])
                change()
                return rows
            with mock.patch.object(T, "quarantine_with_sidecars", f):
                m = self.act(self.two)["message"]
            self.assertIn("Moved 0 files", m)
            self.assertIn(words, m)
            self.assertTrue(os.path.exists(self.two))
            if os.path.lexists(self.kept):
                os.remove(self.kept)
            self.touch(os.path.basename(self.kept))
        late(lambda: os.remove(self.kept), "not there any more")
        late(lambda: (os.remove(self.kept), os.symlink(self.two, self.kept)), "is a link")
        late(lambda: (os.remove(self.kept), os.link(self.two, self.kept)), "same file under another name")
        late(lambda: self.touch(os.path.basename(self.kept), ""), "is empty")

    def test_the_storage_checks_word_stands_for_an_orphan_too(self):
        self.report("not-matched", self.two)
        I.wjson(T.state_path(self.m, "torrent-audit.json"), {"orphans": [{"path": self.two, "gb": 1},
                                                                         {"path": self.d + "/../Rocks (1976)/Rocks.1976.720p.mkv"}]})
        self.assertEqual([c["source"] for c in T.quarantine_candidates(self.m).values()], ["storage-audit"])
        self.refused(self.two, "it may be your only copy")

    def test_docs(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "write-gates.md"), encoding="utf-8") as fh:
            d = re.sub(r"\s+", " ", fh.read())
        for w in ("`second_copy_of`", "`quarantine_second`", "`kept_refusal`", "may be your only copy"):
            self.assertIn(w, d)


class LabelsOwnDrop(unittest.TestCase):
    """SAFE-1"""
    REL, ADDED = "Made.Up.Harbor.2016.1080p.BluRay.x264-CtrlHD", "2026-11-14T10:00:00Z"

    def setUp(self):
        self.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        self.model.state_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.model.state_dir, True)

    def f(self, name, score, group=LABEL):
        return {"id": 5, "relativePath": name, "customFormatScore": score, "customFormats": [], "dateAdded": self.ADDED,
                "size": 9 * 1024 ** 3, "releaseGroup": group, "quality": {"quality": {"resolution": 1080}},
                "mediaInfo": {"videoCodec": "x264", "resolution": "1920x1080"}}

    def cost(self, name):
        return T.label_cost_reader(self.model, "radarr", "radarr")(self.f(name, 0), self.REL, "HD")

    def guards(self, name, score, grabbed):
        rec = {"id": 1, "eventType": "downloadFolderImported", "movieId": 7, "date": self.ADDED, "sourceTitle": self.REL,
               "downloadId": "d1", "data": {"fileId": "5", "customFormatScore": str(grabbed)}}
        ctx = {"sw": {}, "prov": T.provenance_index(T.provenance_update({}, [rec], "radarr", time.time())),
               "compact_names": set(), "label_cost": T.label_cost_reader(self.model, "radarr", "radarr")}
        f = self.f(name, score)
        return dict(T.hold_reasons({}, [f], [f], [f], {"cutoffFormatScore": 9000, "formatItems": []}, "HD", ctx, "radarr", 7))

    def journal(self, old, phase="ok", stamp="20261201-100000", kind="replace-real", fid=5):
        d = os.path.join(self.model.state_dir, "journals")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{kind}-{stamp}.jsonl"), "a") as fh:
            fh.write(json.dumps({"instance": "radarr", "kind": kind, "phase": phase, "file": fid, "method": "PUT",
                                 "body": {"releaseGroup": LABEL}, "old": {"releaseGroup": old}}) + "\n")

    def test_a_drop_the_file_had_before_the_press_still_holds(self):
        good, other = "Made Up Harbor (2016) [Bluray-1080p][x264]-CtrlHD.mkv", "Made Up Harbor (2016) [Bluray-1080p][x264]-YIFY.mkv"
        self.assertGreater(self.cost(good), 500)
        self.assertLess(self.cost(other), 500)                # the release says CtrlHD, the file never was
        self.assertNotIn("drift", self.guards(good, 1965 - self.cost(good), 1965))
        self.assertIn("drift", self.guards(other, 175, 1965))

    def test_the_presss_own_journal_comes_first(self):
        name = "Made Up Harbor (2016) [Bluray-1080p][x264]-CtrlHD.mkv"
        full = self.cost(name)
        self.journal("CtrlHD", kind="replace-label")
        self.journal("CtrlHD", phase="error", stamp="20261203-100000")
        self.assertEqual(self.cost(name), full)
        self.assertEqual(self.cost("Made Up Harbor.mkv"), T.label_cost_reader(self.model, "radarr", "radarr")(
            dict(self.f("Made Up Harbor.mkv", 0), sceneName=self.REL), None, "HD"))
        self.journal("YIFY", stamp="20261202-100000")         # the newest press that worked
        self.assertLess(self.cost(name), full)
        self.assertEqual(T.labels_before(self.model, "radarr"), {5: "YIFY"})
        self.assertEqual(T.labels_before(self.model, "sonarr"), {})

    def test_no_group_known_is_no_cost(self):
        self.assertEqual(self.cost("Made Up Harbor.mkv"), 0)


class EmptyFiles(unittest.TestCase):
    """SAFE-4, TOOL-6"""
    def bad(self, name, title, size=2 * MB, **kw):
        return T.empty_file(dict({"size": size, "relativePath": name, "mediaInfo": None}, **kw), 110, title)

    def test_the_titles_own_words_are_not_a_clips(self):
        for name, title in (("The Interview (2014) 1080p.mkv", "The Interview"), ("Extras - S01E02 - x.mkv", "Extras"),
                            ("Scenes from a Harbor.mkv", "Scenes from a Harbor"), ("The Big Short (2015).mkv", "The Big Short"),
                            ("Harbor (1995).mkv", "Harbor")):
            self.assertIn("can't be the whole thing", self.bad(name, title), name)
        for name, title in (("The Interview (2014)-trailer.mkv", "The Interview"), ("Harbor - sample.mkv", "Harbor"),
                            ("The Interview.mkv", "Harbor")):
            self.assertIsNone(self.bad(name, title), name)

    def test_a_strm_is_a_link_not_a_video(self):
        self.assertIsNone(self.bad("Harbor (2020) [WEBDL-1080p].strm", "Harbor", 120))
        self.assertIn("0 bytes", self.bad("Harbor (2020).strm", "Harbor", 0))
        self.assertIsNotNone(self.bad("Harbor (2020).mkv", "Harbor", 120))


class FewTitles(unittest.TestCase):
    """TOOL-5"""
    NAMES = ("The French Harbor", "Limited", "Red Tide", "Example Harbor", "Example Harbor: Night Shift", "Final Cut", "Tale",
             "The Real Keepers of Tidewater")

    def few(self, v):
        spec = dict(T.spec("t", "ReleaseTitleSpecification", v), required=True)
        return T.cf_few_titles({"specifications": [spec]}, [{"title": t} for t in self.NAMES])

    def test_a_language_or_a_cut_is_not_a_title(self):
        for v in (r"\b(French|VFF|TRUEFRENCH)\b", r"\bLimited\b", r"\bFinal[ .]Cut\b", r"\bRED\b", r"\bHarbor\b", r"\bNight\b"):
            self.assertFalse(self.few(v), v)

    def test_a_title_still_is(self):
        for v in (r"The[ .]French[ .]Harbor", r"French[ .]Harbor", r"^Example[ .]Harbor", r"\bRed[ .]Tide\b",
                  r"Real[ .]Keepers[ .]of"):
            self.assertTrue(self.few(v), v)


class Priorities(unittest.TestCase):
    """TOOL-7"""
    def test_two_that_differ_never_share_a_number(self):
        def ix(name, n, pct, pri=None):
            return {"indexer": name, "resolved": n, "success": pct, "median_h": 1, "priority": pri, "grabs": n}
        got = T.suggest_priorities([ix("x", 52, 98), ix("a", 2000, 95, 10), ix("b", 2000, 92, 20), ix("c", 500, 40)])
        self.assertEqual(got["x"], got["a"])
        self.assertLess(got["a"], got["b"])
        self.assertLess(got["b"], got["c"])


class Waiting(unittest.TestCase):
    """TOOL-8"""
    def test_a_release_that_only_waits_never_left(self):
        now_ = time.time()
        at = T.utc_from_ts(now_ - 60).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows = [{"instance": "radarr", "downloadId": str(1001 + i)} for i in range(4)] + [
            {"instance": "radarr", "downloadId": "ab" * 20}, {"instance": "radarr", "downloadId": "SABnzbd_nzo_1"}]
        left, gone = T.queue_gone_load({"queued_libs": ["radarr"], "queued": rows,
                                        "gone": {"radarr": {"1009": at, "CD" * 20: at}}}, 7, now_)
        self.assertEqual(left, {"radarr": {"AB" * 20, "SABNZBD_NZO_1"}})
        self.assertEqual(gone, {"radarr": {"CD" * 20: at}})


class PickedAtUntil(unittest.TestCase):
    """TOOL-4: a hand-picked file at its until score, which the search's plan never looks at"""
    ADDED = "2026-11-14T10:00:00Z"

    def setUp(self):
        self.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
        self.model.state_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.model.state_dir, True)
        I.wjson(T.state_path(self.model, T.SWEEP_PREVIEW_FILE), {"rows": [
            {"instance": "radarr", "id": 7, "season": "", "holds": [["until", "at its until score"]]},
            {"instance": "radarr", "id": 9, "season": "", "holds": []}]})

    def prov(self, source=None):
        rec = {"id": 1, "eventType": "downloadFolderImported", "movieId": 7, "date": self.ADDED, "sourceTitle": "x",
               "data": {"fileId": "5", "customFormatScore": "5600"}}
        grab = dict(rec, id=2, eventType="grabbed", data={"customFormatScore": "5600", "releaseSource": source or ""})
        recs = [rec] if source is None else [dict(rec, downloadId="d"), dict(grab, downloadId="d")]
        c = dict(T.provenance_update({}, recs, "radarr", time.time()), app="radarr", read_to="2026-12-01T00:00:00Z")
        I.wjson(T.state_path(self.model, T.PROV_FILE), {"schema": 1, "instances": {"radarr": c}})

    def ask(self, **kw):
        h = T.demotion_holds(self.model)
        f = dict({"item": 7, "season": None, "file": "x.mkv", "fid": 5, "added": self.ADDED}, **kw)
        return T.demotion_hold(h, "radarr", f), T.demotion_unread(h, "radarr", f)

    def test_the_stored_history_says_it(self):
        self.prov()                                              # a manual import
        self.assertEqual(self.ask(), ("handpicked", False))
        self.prov("InteractiveSearch")
        self.assertEqual(self.ask(), ("handpicked", False))
        self.prov("Rss")
        self.assertEqual(self.ask(), (None, False))              # known, and not held: still counted as one to lose

    def test_not_known_is_said(self):
        self.assertEqual(self.ask(), (None, True))               # no history
        self.prov()
        self.assertEqual(self.ask(added=None), (None, True))     # an audit from before 1.1.3
        self.assertEqual(self.ask(fid=6, added="2026-12-02T00:00:00Z"), (None, True))     # came after that read
        self.assertEqual(self.ask(item=9, added=None), (None, False))    # the search's plan looked at that one
        self.model.c["sweep"] = {"respect_handpicked": False}
        self.assertEqual(self.ask(), (None, False))

    def test_the_audit_keeps_what_it_needs(self):
        r = T.snapshot_file({"id": 7, "title": "x"}, {"id": 5, "dateAdded": self.ADDED, "relativePath": "x.mkv"}, {})
        self.assertEqual((r["fid"], r["added"]), (5, self.ADDED))

    def test_the_page_and_the_plan_say_it(self):
        dem = {"total": 3, "needed": True, "unchecked": [], "checked": True, "snapshot_at": "2026-12-20", "instances": {
            "radarr": {"demoted": 3, "files_checked": 9, "causes": {}, "held": {"handpicked": 1}, "held_unread": 2}}}
        self.assertIn("2 of them: not known whether they were picked by hand", T.describe_demotions(dem))
        self.assertIn("Whether 2 files of these were picked by hand isn't known", text(S.demotions_follow_html(dem)))
        dem["instances"]["radarr"].pop("held_unread")
        self.assertNotIn("isn't known", S.demotions_follow_html(dem))
        w = S.whatif_lead({"files_at": "x", "instances": {"radarr": {"counts": {"files_down": 3, "files_down_unread": 2}}}},
                          "Kxz", "lq")
        self.assertIn("Some may be picked by hand, and the search leaves those alone: the next audit and search preview will tell.", w)
        w = S.whatif_lead({"files_at": "x", "instances": {"radarr": {"counts": {"files_down": 1, "files_down_unread": 1}}}}, "Kxz", "lq")
        self.assertIn("It may be picked by hand, and the search leaves it alone", w)
        w = S.whatif_lead({"files_at": "x", "instances": {"radarr": {"counts": {"files_down": 1109, "files_up": 2400}}}}, "Kxz", "lq")
        self.assertIn("2,400 score higher, 1,109 lower", w)


class OneName(unittest.TestCase):
    """TOOL-1: the parts share one namespace, so a name defined in two of them is the later one everywhere"""
    def test_no_top_level_name_in_two_parts(self):
        seen, twice = {}, []
        d = os.path.join(os.path.dirname(HERE), "arrtool_parts")
        for p in sorted(x for x in os.listdir(d) if x.endswith(".py")):
            with open(os.path.join(d, p), encoding="utf-8") as fh:
                names = set(re.findall(r"^(?:def |class )?([A-Za-z_]\w*)(?=\(|:| = )", fh.read(), re.M))
            for n in names - {"else", "try", "finally"}:
                if n in seen:
                    twice.append((n, seen[n], p))
                seen[n] = p
        self.assertEqual(twice, [])

    def test_a_range_file_still_holds_its_middle_episodes(self):
        self.assertTrue(T._EP_RANGE_RX.search("Tides - S01E01-E05 - x.mkv"))


if __name__ == "__main__":
    unittest.main()
