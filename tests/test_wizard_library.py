"""Setup shows the library first (1.2.0, service_parts/08_wizard_library.py): where the wizard opens, and the facts
about the owner's own library it shows before Save. Offline: a real page server on 127.0.0.1, the arrtool runs faked.
Run: python3 -m unittest discover -s tests -v"""
import contextlib, io, json, os, sys, threading, time, unittest
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402


def first_start(**extra):
    """what the first start writes on Unraid: a local connection, two libraries it found, both Read only"""
    return dict({"_seeded_by": "first start", "connection": {"method": "local", "host": "10.0.0.2",
                                                              "appdata": "/mnt/user/appdata"},
                 "ladders": W.fixture()["ladders"],
                 "instances": {"radarr": {"app": "radarr", "mode": "protect", "primary": True},
                               "sonarr": {"app": "sonarr", "mode": "protect"}}}, **extra)


class Base(W.Page):
    def go(self, cfg=None, answers=None, password=True):
        """answers: {library: error or None} of the profiles read; None: the read never comes back in time"""
        self.start(cfg if cfg is not None else first_start(), password)
        self.reads, self.free = [], threading.Event()
        self.addCleanup(self.free.set)

        def run(cmd):
            self.reads.append(cmd)
            if answers is None:
                self.free.wait(20)
            libs = {n: {"app": n, "profiles": [], "error": e} for n, e in (answers or {}).items()}
            return SimpleNamespace(returncode=0, stdout=json.dumps({"libraries": libs}) + "\n", stderr="")
        self.svc.explain_runner = run

    def page(self, url="/wizard"):
        c, body, _ = self.req("GET", url, self.h)
        self.assertEqual(c, 200)
        return body.decode()


class Opens(Base):
    def test_without_a_login_at_step_1(self):
        self.go(answers={"radarr": None, "sonarr": None}, password=False)
        h = self.page()
        self.assertIn("Step 1 of 7", h)
        self.assertIn("name=new", h)
        self.assertEqual(self.reads, [])

    def test_a_first_start_whose_libraries_all_answer_at_step_3(self):
        self.go(answers={"radarr": None, "sonarr": None})
        h = self.page()
        self.assertIn("Step 3 of 7", h)
        self.assertIn("2 libraries found, and all of them answer.", h)
        self.assertIn("href='/wizard?step=2'", h)
        self.assertIn("only Apply on Changes does", h)
        self.assertEqual(len(self.reads), 1)
        self.assertIn("Step 3 of 7", self.page())
        self.assertEqual(len(self.reads), 1)                       # read once, not on every look
        c, _, hd = self.post({"step": "3", "go": "back", "files": "small", "originals": "no"})
        self.assertEqual(hd["Location"], "/wizard?step=2")         # step 2 is still there

    def test_a_library_that_did_not_answer_stops_the_jump(self):
        self.go(answers={"radarr": None, "sonarr": "timed out"})
        self.assertIn("Step 2 of 7", self.page())

    def test_a_library_missing_from_the_answer_stops_it_too(self):
        self.go(answers={"radarr": None})
        self.assertIn("Step 2 of 7", self.page())

    def test_a_slow_answer_never_holds_the_page(self):
        self.go(answers=None)
        with mock.patch.object(S, "WIZ_OPEN_WAIT", 0.2):
            t = time.monotonic()
            h = self.page()
        self.assertLess(time.monotonic() - t, 5)
        self.assertIn("Step 2 of 7", h)

    def at_step_2(self, cfg):
        self.go(cfg, answers={"radarr": None, "sonarr": None})
        h = self.page()
        self.assertIn("Step 2 of 7", h)
        self.assertIn("only Apply on Changes does", h)
        self.assertEqual(self.reads, [])

    def test_typed_addresses_open_at_step_2_and_read_nothing(self):
        self.at_step_2(first_start(connection={"method": "static"}))

    def test_no_server_address_opens_at_step_2(self):
        self.at_step_2(first_start(connection={"method": "local", "appdata": "/x"}))

    def test_a_config_already_saved_opens_at_step_2(self):
        self.at_step_2(W.local())

    def test_a_step_asked_for_and_a_draft_under_way_open_as_before(self):
        self.go(answers={"radarr": None, "sonarr": None})
        h = self.page("/wizard?step=1")
        self.assertIn("Step 1 of 7", h)
        self.assertIn("This page has a password", h)
        self.assertNotIn("only Apply on Changes does", self.page("/wizard?step=3"))
        self.post({"step": "4", "go": "next"})
        self.assertIn("Step 5 of 7", self.page())
        self.assertEqual(self.reads, [])

    def test_staged_changes_are_said_where_it_opens(self):
        self.go(answers={"radarr": None, "sonarr": None})
        with mock.patch.object(self.svc, "pending_edits", return_value=[{"x": 1}]):
            h = self.page()
        self.assertIn("Step 3 of 7", h)
        self.assertIn("name='back' value='/wizard?step=3'", h.replace('"', "'"))


class Suggestions(Base):
    """one press: the suggested types set, the page's other answers kept, step 4 opened"""

    def setUp(self):
        super().setUp()
        self.go(answers={"radarr": None, "sonarr": None})
        self.page()

    def press(self, **form):
        c, _, h = self.post(dict({"step": "3", "go": "suggest", "files": "small", "originals": "no", "llshown": "1",
                                  "lossless": "on", "mode~radarr": "protect", "mode~sonarr": "protect"}, **form))
        return h["Location"], self.state()["draft"], self.page(h["Location"])

    def test_it_sets_them_and_goes_on(self):
        self.assertIn("Use the suggestions and go on (2)</button>", self.page())
        loc, d, h = self.press()
        self.assertTrue(loc.startswith("/wizard?step=4&msg="), loc)
        self.assertEqual({n: x["mode"] for n, x in d["libs"].items()}, {"radarr": "tiered", "sonarr": "tiered"})
        self.assertIn("Set to the suggestion: radarr Managed, sonarr Managed.", h)

    def test_the_other_answers_stay(self):
        _, d, _ = self.press(originals="yes")
        self.assertEqual(d["originals"], "yes")

    def test_a_preset_picked_with_it_is_filled_in(self):
        loc, d, h = self.press(preset="keep")
        self.assertTrue(loc.startswith("/wizard?step=4&msg="), loc)
        self.assertEqual((d["preset"], d["files"], d["libs"]["radarr"]["mode"]), ("keep", "keep", "tiered"))
        self.assertIn("The rest is filled in from", h)

    def test_next_alone_never_picks_managed(self):
        for _ in range(2):
            self.post({"step": "3", "go": "next", "files": "small", "originals": "no", "mode~radarr": "protect",
                       "mode~sonarr": "protect", "preset": S.WIZ_PRESET_KEYS[0]})
        self.assertEqual({x["mode"] for x in self.state()["draft"]["libs"].values()}, {"protect"})

    def test_nothing_reaches_the_config_before_save(self):
        with open(self.svc.config_path) as fh:
            before = fh.read()
        self.press()
        with open(self.svc.config_path) as fh:
            self.assertEqual(fh.read(), before)


def movie(i, codec="x265", size=2 * 10 ** 9):
    mi = {"mediaInfo": {"videoCodec": codec}} if codec else {}
    return {"id": i, "hasFile": True, "movieFile": dict({"id": i, "size": size}, **mi)}


class Facts(unittest.TestCase):
    """titles, files, size and x265 share, from the list the profiles read asks for anyway"""

    def test_radarr(self):
        items = [movie(1), movie(2), movie(3, "x264"), movie(4), {"id": 5, "hasFile": False}, "junk"]
        self.assertEqual(T.library_facts("radarr", items),
                         {"titles": 5, "files": 4, "size": 8 * 10 ** 9, "x265": 75})

    def test_no_x265_share_when_the_list_seldom_names_the_codec(self):
        f = T.library_facts("radarr", [movie(1)] + [movie(i, None) for i in range(2, 9)])
        self.assertEqual((f["files"], "x265" in f), (8, False))

    def test_sonarr_has_no_codec(self):
        items = [{"statistics": {"episodeFileCount": 10, "sizeOnDisk": 5 * 10 ** 9}}, {"statistics": None}, {},
                 {"statistics": {"episodeFileCount": "x", "sizeOnDisk": True}}]
        self.assertEqual(T.library_facts("sonarr", items), {"titles": 4, "files": 10, "size": 5 * 10 ** 9})

    def test_nothing_at_all(self):
        self.assertEqual(T.library_facts("radarr", None), {"titles": 0, "files": 0, "size": 0})

    def test_the_words(self):
        w = S.wiz_facts({"libraries": {
            "radarr": {"app": "radarr", "facts": {"titles": 240, "files": 228, "size": 18 * 10 ** 11, "x265": 43}},
            "sonarr": {"app": "sonarr", "facts": {"titles": 1, "files": 1, "size": 10 ** 9}},
            "down": {"app": "radarr", "error": "timed out <b>"}, "old": {"app": "radarr", "error": None}}})
        self.assertIn("240 movies · 228 files · 1.80\xa0TB · 43% x265", w["radarr"])
        self.assertIn("1 show · 1 file · 1.0\xa0GB<", w["sonarr"])
        self.assertIn("couldn't be read just now", w["down"])
        self.assertNotIn("<b>", w["down"])
        self.assertNotIn("old", w)
        for junk in (None, {}, {"libraries": None}, {"libraries": {"a": None}}):
            self.assertEqual(S.wiz_facts(junk), {})


class FactsServed(Base):
    def test_the_read_makes_no_request_of_its_own(self):
        asked = []

        class Cli:
            def __init__(self, *a, **k):
                pass

            def get(self, path):
                asked.append(path)
                return [{"id": 1, "name": "HD"}] if path == "/qualityprofile" else [dict(movie(1), qualityProfileId=1)]
        out = io.StringIO()
        with mock.patch.object(T, "discover", return_value={"radarr": ("http://127.0.0.1:1", "k")}), \
                mock.patch.object(T, "_status_v3_or_v1", return_value=("http://127.0.0.1:1", {"appName": "Radarr"})), \
                mock.patch.object(T, "Client", Cli), contextlib.redirect_stdout(out):
            T.cmd_profile_usage(SimpleNamespace(c={}, discover_only=None), SimpleNamespace(names="radarr"))
        row = json.loads(out.getvalue().splitlines()[-1])["libraries"]["radarr"]
        self.assertEqual((row["error"], asked), (None, ["/qualityprofile", "/movie"]))
        self.assertEqual(row["facts"], {"titles": 1, "files": 1, "size": 2 * 10 ** 9, "x265": 100})

    def test_step_3_shows_them(self):
        self.go(answers={"radarr": None, "sonarr": None})
        real = self.svc.explain_runner

        def run(cmd):
            r = real(cmd)
            d = json.loads(r.stdout)
            d["libraries"]["radarr"]["facts"] = {"titles": 240, "files": 228, "size": 18 * 10 ** 11, "x265": 43}
            return SimpleNamespace(returncode=0, stdout=json.dumps(d) + "\n", stderr="")
        self.svc.explain_runner = run
        self.assertIn("240 movies · 228 files · 1.80\xa0TB · 43% x265", self.page())

    def test_without_them_step_3_still_shows_and_goes_on(self):
        self.go(answers=None)
        self.assertNotIn("wfacts", self.page("/wizard?step=3"))
        c, _, h = self.post({"step": "3", "go": "next", "files": "small", "originals": "no",
                             "preset": S.WIZ_PRESET_KEYS[0], "mode~radarr": "protect", "mode~sonarr": "protect"})
        self.assertIn("step=", h["Location"])
        self.assertNotIn("error=", h["Location"])


class LibrarySection(Base):
    """the page after Save: files, size and x265 share for every library, Read only ones too"""
    REP = {"space": {"radarr": {"files": 228, "gb": 1800.0, "by_codec": {"x265": 774.0, "x264": 1026.0}},
                     "sonarr": {"files": 1, "gb": 1.0, "by_codec": {}}, "odd": None}}

    def done(self, job=None, rep=None):
        return S.render_wizard_done({"jobs": {"storage-audit": job or {}}}, {}, None, [], [], {"rc": 0},
                                    library=S.wiz_library_section(job, rep))

    def test_every_library_has_its_line(self):
        h = self.done(rep=self.REP).replace("\xa0", " ")
        self.assertIn("<b>radarr</b>: 228 files, 1.80 TB, 43% of the size is x265", h)
        self.assertIn("<b>sonarr</b>: 1 file, 1.0 GB</li>", h)

    def test_being_read_never_hides_what_the_audit_found(self):
        h = self.done({"running": True}, self.REP)
        self.assertIn("are being read", h)
        self.assertIn("What it found", h)
        self.assertNotIn("Reading your libraries", h)
        self.assertNotIn("228 files", h)

    def test_no_report_no_section(self):
        for rep in (None, {}, {"space": None}, {"space": {"a": 1}}):
            self.assertNotIn("wiz-libs", self.done(rep=rep))

    def saved_jobs(self, **extra):
        self.go(first_start(**extra), answers={"radarr": None, "sonarr": None})
        ran = []
        with mock.patch.object(self.svc, "run_now", side_effect=lambda job, every=0: ran.append(job)), \
                mock.patch.object(self.svc, "queue_plan"):
            self.svc.wizard_store(dict(self.svc.wizard_load(), step=7, draft=dict(
                S.wizard_draft_from_config(self.svc.cfg), started=True)))
            with mock.patch.object(S, "wizard_forms", return_value=[]), \
                    mock.patch.object(S, "wizard_notes_no_trackers", return_value=True), \
                    mock.patch.object(self.svc, "ignore_fix"):
                self.svc.wizard_save()
        return ran

    def test_save_starts_the_storage_check(self):
        self.assertEqual(self.saved_jobs()[-1], "storage-audit")          # last: nothing waits for it
        self.assertIn("storage-audit", self.state()["started"])

    def test_a_storage_block_keeps_the_disk_walk_with_its_weekly_run(self):
        ran = self.saved_jobs(storage={"path_map": {}})
        self.assertIn("audit", ran)
        self.assertNotIn("storage-audit", ran)


for _n in [n for n in dir(W.Page) if n.startswith("test_")]:      # W.Page's own tests run in test_setup_wizard
    setattr(Base, _n, None)

if __name__ == "__main__":
    unittest.main()
