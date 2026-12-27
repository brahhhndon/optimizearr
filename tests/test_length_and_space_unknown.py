"""What isn't known is said, and nothing is done on a guess (1.2.6 review, F3-3 and F19-2): a small download of a title
with no length on record is only reported, and a space pause that can't tell the free space says so and isn't set up.
Offline.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, io, json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_features as F  # noqa: E402
import test_dl_writes as DW  # noqa: E402
import test_queue_slow_rules as QS  # noqa: E402

MB = 1048576


class Model:
    d = {"size_floor": {"min": 20}}
    c = {}


def small(size=200 * MB, **item):
    return F.qrec(1, "Short.2020.1080p.WEB-DL.x264-GRP", size=size, movie=dict({"title": "Short"}, **item))


class LengthUnknown(unittest.TestCase):
    def cat(self, rs, app="radarr"):
        return T.classify_download(Model, app, rs, T.QUEUE_CLEAN_DEFAULTS)

    def test_a_guess_is_never_said_as_a_fact(self):
        for item in ({"runtime": 0}, {}, {"runtime": None}, {"runtime": "x"}, {"runtime": True}):
            with self.subTest(item=item):
                self.assertEqual(self.cat([small(**item)]), ("fake", "200 MB, little for a film, but length unknown"))
        ep = dict(F.qrec(1, "Show.S01E01.1080p.WEB-DL.x264-GRP", size=90 * MB, movie=None), series={"title": "Show"})
        self.assertEqual(self.cat([ep], "sonarr"), ("fake", "90 MB, little for an episode, but length unknown"))
        self.assertEqual(self.cat([ep, dict(ep, id=2)], "sonarr"), ("fake", "90 MB, little for 2 episodes, but length unknown"))

    def test_a_known_length_as_before(self):
        self.assertEqual(self.cat([small(runtime=100)]), ("fake", "200 MB for 1 x 100 min (2.0 MB/min)"))
        self.assertEqual(self.cat([small(runtime=9)]), (None, ""))
        self.assertEqual(self.cat([small(size=8e9)]), (None, ""))


def borrowed(test, case):
    """another file's set-up case, cleaned up with this test"""
    test.addCleanup(case.doCleanups)
    test.addCleanup(case.tearDown)
    case.setUp()
    return case


class LengthUnknownStays(unittest.TestCase):
    """the whole queue-clean job, with removing on"""

    def setUp(self):
        self.w = borrowed(self, QS.WholeRuns())

    def rows_after(self, runs, **movie):
        self.w.rec.update(size=200 * MB, sizeleft=100 * MB, movie=dict({"title": "Short"}, **movie))
        self.w.go(runs)
        return T.read_json_quiet(T.state_path(self.w.model, "queue-clean.json"))["rows"]

    def test_never_removed_and_no_strike(self):
        rows = self.rows_after(30, runtime=0)
        self.assertEqual(self.w.gone, [])
        self.assertEqual([(r["category"], r["act"], r["strikes"]) for r in rows], [("fake", False, 0)])
        self.assertIn("doesn't know how long it is", rows[0]["held"])
        self.assertIn("length unknown", rows[0]["detail"])

    def test_a_known_length_is_still_removed(self):
        self.rows_after(30, runtime=100)
        self.assertEqual(len(self.w.gone), 1)


class SpaceUnknown(unittest.TestCase):
    ON = {"enabled": True, "pause_below_gb": 50, "resume_above_gb": 100}
    QB = {"url": "http://qb.example:8080"}

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def conf(self, path=None, **blocks):
        return dict(blocks, qbit_writes={"enabled": True, "space_pause": dict(self.ON, **({"path": path} if path else {}))})

    def cases(self):
        tr = {"url": "http://tr.example:9091", "writes": True}
        two = [dict(self.QB, name="qbit"), {"url": "http://qb2.example:8080", "name": "qbit2"}]
        return (("one qBittorrent", self.conf(qbit=self.QB), ""),
                ("Transmission alone", self.conf(transmission=tr), "only qBittorrent reports its free space here"),
                ("Transmission with a path", self.conf(self.tmp, transmission=tr), ""),
                ("a path that isn't here", self.conf(self.tmp + "/no", qbit=self.QB), "can't be read here"),
                ("two qBittorrents", self.conf(qbit=two), "several qBittorrents"),
                ("two with a path", self.conf(self.tmp, qbit=two), ""))

    def test_set_up_only_when_it_can_tell(self):
        for label, c, why in self.cases():
            with self.subTest(label=label):
                got = T.space_pause_blind(c)
                self.assertIn(why, got) if why else self.assertEqual(got, "")
                self.assertEqual(S.writer_setup_state(c)["space-pause"], not why)
                parts = S.writer_setup_parts(c)["space-pause"]
                self.assertEqual([ok for ok, _ in parts], [True, True, not why])
                self.assertIn("It needs all of these", S.writer_not_set_up_html("space-pause", parts))
                if why:
                    self.assertIn("It can't tell how much space is free, so it stops nothing", parts[2][1])

    def test_off_says_only_that(self):
        c = self.conf(qbit=self.QB)
        c["qbit_writes"]["space_pause"]["enabled"] = False
        parts = S.writer_setup_parts(c)["space-pause"]
        self.assertEqual([ok for ok, _ in parts], [True, False])
        self.assertIn("It needs both of these", S.writer_not_set_up_html("space-pause", parts))

    def test_the_confirm_says_it_before_the_press(self):
        for label, c, why in self.cases():
            with self.subTest(label=label):
                h = S.torrent_job_switch_confirm_text("qbit_writes.space_pause.enabled", "on", c)
                self.assertEqual("<p class=bad>It can't tell how much space is free" in h, bool(why))


class SpaceUnknownRun(unittest.TestCase):
    """Deluge alone, no path"""

    def setUp(self):
        self.p = borrowed(self, DW.Pause())

    def run_(self, apply=True, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = T.space_pause_run(self.p.m, apply, readers=self.p.readers, **kw)
        with open(T.state_path(self.p.m, T.SPACE_PAUSE_STATE)) as fh:
            return rc, out.getvalue().splitlines(), json.load(fh)["last"]

    def test_the_result_line_and_the_saved_status_say_it(self):
        rc, lines, last = self.run_()
        self.assertEqual((rc, self.p.de.writes), (0, []))
        self.assertTrue(lines[-1].startswith("SPACE PAUSE: can't tell how much space is free, so nothing is stopped however full "
                                             "the disk gets: only qBittorrent reports its free space here"), lines)
        self.assertEqual(last["message"], lines[-1])
        self.assertIsNone(last["free_gb"])
        self.assertNotIn("nothing to do", " ".join(lines))

    def test_room_known_as_before(self):
        self.assertIn("nothing to do", self.run_(free=(500.0, "/d"))[1][-1])


if __name__ == "__main__":
    unittest.main()
