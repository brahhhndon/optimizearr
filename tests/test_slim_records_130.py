"""1.3.0: a plan and the upgrade search read their long lists without fields nobody looks at. Such a record is never sent back
to an app, a whole read is never shortened, and every answer stays the same. Offline."""
import contextlib, copy, io, json, os, re, sys, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402

EXTRA = {"images": [{"coverType": "poster", "url": "/made-up.jpg"}], "alternateTitles": [{"title": "Another Name"}],
         "overview": "A made-up plot.", "remotePoster": "x", "keywords": ["x"], "website": "x", "youTubeTrailerId": "x",
         "popularity": 1.5, "certification": "PG", "studio": "Made Up Studio"}
MOVIE = {"id": 1, "title": "Quarry Lane", "monitored": True, "qualityProfileId": 1, "path": "/m/Quarry Lane", **EXTRA}


class Opener:
    """answers every GET with one body and keeps what was sent"""

    def __init__(self, body, meet=None):
        self.raw, self.sent, self.meet = json.dumps(body).encode(), [], meet

    def open(self, req, timeout=None):
        if self.meet:
            self.meet.wait(20)
        if req.get_method() != "GET":
            self.sent.append((req.get_method(), json.loads(req.data)))
        r = io.BytesIO(self.raw)
        r.headers, r.status, r.geturl = {"Content-Type": "application/json"}, 200, lambda: "http://made-up/api/v3"
        return contextlib.nullcontext(r)


def client(opener, app="radarr", protect=False, **kw):
    c = T.Client("http://made-up/api/v3", "k" * 32, app, "lib", protect, retry_waits=[], **kw)
    c.opener = opener
    return c


class Reads(unittest.TestCase):
    def test_a_record_says_what_was_left_out_of_it(self):
        raw = json.dumps([MOVIE, {"id": 2, "movieFile": {"id": 5, "studio": "x"}}, {"id": 3}])
        a, b, c = T.slim_loads(raw, T.TITLE_LIST_DROP)
        self.assertEqual({k: v for k, v in a.items() if k != T.SLIM_MARK}, {k: v for k, v in MOVIE.items() if k not in EXTRA})
        self.assertEqual(a[T.SLIM_MARK], ", ".join(sorted(EXTRA)))
        self.assertEqual(b, {"id": 2, "movieFile": {"id": 5, T.SLIM_MARK: "studio"}})
        self.assertEqual(c, {"id": 3})                                # nothing was taken out: a whole record
        for odd in ("{}", "[]", "null", "[1, null]"):
            self.assertEqual(T.slim_loads(odd, T.TITLE_LIST_DROP), json.loads(odd))
        with self.assertRaises(ValueError):
            T.slim_loads("<html>", T.TITLE_LIST_DROP)

    def test_a_whole_read_at_the_same_moment_keeps_every_field(self):
        cli = client(Opener([MOVIE], threading.Barrier(2)))
        got = {}
        ts = [threading.Thread(target=lambda: got.update(slim=cli.get_slim("/movie", T.TITLE_LIST_DROP))),
              threading.Thread(target=lambda: got.update(whole=cli.get("/movie")))]
        for t in ts:
            t.start()
        for t in ts:
            t.join(20)
        self.assertEqual(got["whole"], [MOVIE])
        self.assertNotIn("images", got["slim"][0])

    def test_kept_answers_of_the_two_kinds_are_never_mixed(self):
        once = T._ReadOnce(client(Opener([MOVIE])))
        self.assertNotIn("images", once.get_slim("/movie", T.TITLE_LIST_DROP)[0])
        self.assertEqual(once.get("/movie"), [MOVIE])
        self.assertIs(once.get_slim("/movie", T.TITLE_LIST_DROP), once.get("/movie"))      # the whole one serves as well

    def test_only_radarr_and_sonarr_titles_are_shortened(self):
        for app, slim in (("radarr", True), ("sonarr", True), ("lidarr", False), ("readarr", False), ("whisparr", False)):
            self.assertEqual("images" not in T.title_list(client(Opener([MOVIE]), app), app)[0], slim, app)


class NeverSentBack(unittest.TestCase):
    """every write that takes a whole record, with a shortened one in each way it could get in"""
    WRITES = [("radarr", p) for p in (
        "/movie/1", "/movie/editor", "/movie", "/moviefile/1", "/moviefile/editor", "/moviefile/bulk", "/collection/1")] + [
        ("sonarr", p) for p in (
            "/series/1", "/series/editor", "/series", "/episode/1", "/episodefile/1", "/episodefile/editor", "/episodefile/bulk",
            "/seasonpass", "/release/push")] + [(app, p) for app in ("radarr", "sonarr") for p in (
                "/qualityprofile/1", "/qualityprofile", "/customformat/1", "/customformat", "/qualitydefinition/update",
                "/releaseprofile/1", "/delayprofile/1", "/indexer/1", "/downloadclient/1", "/notification/1", "/tag",
                "/config/naming/1", "/config/mediamanagement/1", "/command", "/release", "/history/failed/1")]

    def test_every_write_is_refused_and_says_what_is_missing(self):
        slim, = T.slim_loads(json.dumps([MOVIE]), T.TITLE_LIST_DROP)
        ways = {"itself": slim, "changed": dict(slim, monitored=False), "copied": copy.deepcopy(slim),
                "through json": json.loads(json.dumps(slim)), "in a list": [{"id": 9}, slim], "in a field": {"movies": [slim]},
                "a part of it": T.slim_loads('{"id": 1, "movieFile": {"id": 5, "images": []}}', T.TITLE_LIST_DROP)}
        kinds = ({}, {"protect": True}, {"protect": True, "allow_rename": True})
        for app, path in self.WRITES:
            for way, body in ways.items():
                for kind in kinds:
                    for method in ("post", "put"):
                        o, journal = Opener({}), mock.Mock()
                        with self.subTest(app=app, path=path, way=way, kind=kind, method=method):
                            cli = client(o, app, **kind)
                            cli.journal = journal
                            with self.assertRaisesRegex(T.Abort, "was read without .*images.*Nothing was sent"):
                                getattr(cli, method)(path, body)
                            self.assertEqual((o.sent, journal.mock_calls), ([], []))

    def test_the_page_buttons_client_refuses_it_too(self):
        slim, = T.slim_loads(json.dumps([MOVIE]), T.TITLE_LIST_DROP)
        o = Opener({})
        cli = client(o)
        cli.safe_actions = True
        with self.assertRaisesRegex(T.Abort, "was read without"):
            cli.put("/movie/1", slim)
        self.assertEqual(o.sent, [])

    def test_a_fresh_whole_record_is_sent_as_before(self):
        prof = {"id": 1, "name": "HD", "formatItems": [], "items": []}
        o = Opener(prof)
        cli = client(o)
        cli.put("/qualityprofile/1", dict(cli.get("/qualityprofile/1"), name="HD 2"))
        self.assertEqual(o.sent, [("PUT", dict(prof, name="HD 2"))])

    def test_no_code_sends_a_record_from_the_lists(self):
        """who asks for a shortened read: the lists that are only looked at, nobody else"""
        users = sorted({(os.path.basename(f), ln.strip()) for f in _testenv.arrtool_files()
                        for ln in _testenv.read(f).splitlines() if re.search(r"\b(?:title_list|get_slim)\(|drop=PROV_DROP", ln)
                        and not ln.strip().startswith("def ")})
        self.assertEqual([f for f, _ in users], ["file_fixes.py", "planning.py", "sweep.py", "sweep.py"], users)


class Trap(dict):
    """a shortened record: asking for a field that isn't there is a fault in the reader, never "nothing" """

    def _look(self, k):
        if k in T.TITLE_LIST_DROP:
            raise AssertionError(f"a job looks at {k}, which its list doesn't have")

    def get(self, k, d=None):
        self._look(k)
        return super().get(k, d)

    def __getitem__(self, k):
        self._look(k)
        return super().__getitem__(k)

    def __contains__(self, k):
        self._look(k)
        return super().__contains__(k)


class SameAnswers(RV.Base):
    """plan, preview and audit of two Radarrs and a Sonarr, with whole lists and with shortened ones"""

    def setUp(self):
        super().setUp()
        for mem in (self.radarr, self.sonarr, self.disney):
            for it in mem.items:
                it.update(copy.deepcopy(EXTRA))
        self.disney.items = [dict(MOVIE, qualityProfileId=1, runtime=100)]
        self.disney.profiles = copy.deepcopy(self.radarr.profiles)
        self.slim_reads = []

    def shorten(self):
        for n, (mem, *_r) in self.clients.items():
            def get_slim(path, drop, mem=mem, n=n):
                self.slim_reads.append((n, path.split("?")[0]))
                got = T.slim_loads(json.dumps(mem.get(path)), drop)
                return [Trap(x) for x in got] if path in ("/movie", "/series") else got
            mem.get_slim = get_slim

    def go(self):
        out = []
        for fn, kw in ((T.cmd_plan, {}), (T.cmd_sweep, {"apply": False, "preview": 10, "probe": None, "batch": None, "pause": None}),
                       (T.cmd_audit, {})):
            rc, said = self.run_cmd(fn, **kw)
            self.assertEqual(rc, 0, said)
            out.append(re.sub(r"\d{8}-\d{6}|\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d)?", "#", said))
        plan = max(f for f in os.listdir(self.model.state_dir) if re.match(r"plan-.*\.json\Z", f))
        with open(os.path.join(self.model.state_dir, plan)) as fh:
            ops = {n: v["ops"] for n, v in json.load(fh)["instances"].items()}
        files = {}
        for f in ("sweep-targets.csv", "mismatches.json", "library-ids.json", "sweep-provenance.json", "monitor-review.json"):
            p = os.path.join(self.model.state_dir, f)
            files[f] = re.sub(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d)?Z?", "#", _testenv.read(p)) if os.path.exists(p) else None
        return out, ops, files

    def test_the_same_plan_preview_audit_and_state_files(self):
        self.go()                                                     # the first audit is what the next ones compare with
        want = self.go()
        self.assertTrue(want[1]["radarr"]["moves"])
        self.shorten()
        got = self.go()
        for a, b in zip(got, want):
            self.assertEqual(a, b)
        self.assertLessEqual({("radarr", "/movie"), ("sonarr", "/series"), ("radarr-archive", "/movie"),
                              ("radarr", "/history/since")}, set(self.slim_reads))
        self.assertNotIn(T.SLIM_MARK, json.dumps([got[1], got[2]]))

    def test_an_apply_with_shortened_lists_sends_what_it_sent(self):
        self.shorten()
        path, _plan, _out = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        for mem in (self.radarr, self.sonarr):
            self.assertTrue(mem.writes)
            self.assertNotIn(T.SLIM_MARK, repr(mem.writes))
            self.assertTrue(all(it.get("images") for it in mem.items))      # and nothing in the app lost a field


if __name__ == "__main__":
    unittest.main()
