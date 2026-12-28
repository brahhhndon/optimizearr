"""Add to Radarr/Sonarr… for storage-audit's untracked title folders: the arr's own lookup of the folder's name, the
owner picks the match, quality profile and monitored; one exact-shape POST /movie or /series that searches nothing,
journaled; refused on protected libraries, under the Usenet folders, outside the library's root folders and for a
title the library has. Offline: the client's gate, the act command against a fake arr, the page's /act route.
Run: python3 -m unittest discover -s tests -v"""
import io, json, os, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def touch(p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(b"x")
    return p


class FakeArr:
    """GET /rootfolder, /movie|/series, /qualityprofile, /<kind>/lookup; POST /movie|/series -> the new record"""

    def __init__(self, app, roots, have=(), lookup=()):
        self.app, self.roots, self.have, self.lookup = app, list(roots), list(have), list(lookup)
        self.sent, self.terms, self.bin = [], [], ""

    def send(self, m, p, d):
        b = json.loads(d) if d else None
        self.sent.append((m, p, b))
        kind = "/movie" if self.app == "radarr" else "/series"
        if m == "GET" and p == "/rootfolder":
            return [{"path": r} for r in self.roots]
        if m == "GET" and p == kind:
            return self.have
        if m == "GET" and p == "/config/mediamanagement":
            return {"recycleBin": self.bin}
        if m == "GET" and p == "/qualityprofile":
            return [{"id": 4, "name": "1080p"}, {"id": 6, "name": "Efficient <x>"}]
        if m == "GET" and p.startswith(kind + "/lookup?"):
            self.terms.append(p)
            return self.lookup
        if m == "POST" and p == kind:
            return dict(b, id=77)
        raise AssertionError((m, p))

    def posts(self):
        return [x for x in self.sent if x[0] != "GET"]


class Model:
    def __init__(self, c, state_dir):
        self.c, self.state_dir = c, state_dir

    def inst(self, n):
        return self.c["instances"].get(n)


def args(**kw):
    a = dict(do="add-title", instance="radarr", item=None, season=None, title=None, target=None, key=None,
             profile=None, monitored=None, preview=False)
    a.update(kw)
    return type("A", (), a)()


FILM = [{"title": "Film", "year": 2019, "tmdbId": 11, "titleSlug": "film-11"},
        {"title": "Film", "year": 2020, "tmdbId": 12, "titleSlug": "film-12", "overview": "<b>a film</b>"}]


class Act(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.lib = os.path.join(self.tmp, "media")
        self.model = Model({"instances": {"radarr": {"app": "radarr", "mode": "tiered"},
                                          "sonarr": {"app": "sonarr", "mode": "tiered"},
                                          "arch": {"app": "radarr", "mode": "protect"}},
                            "storage": {"path_map": {"/data": self.lib}}}, os.path.join(self.tmp, "state"))
        self.film = touch(os.path.join(self.lib, "movies", "Film (2020)", "Film.2020.mkv"))
        self.ep = touch(os.path.join(self.lib, "tv", "Show [tvdbid-81189]", "Season 01", "Show.S01E01.mkv"))
        self.report([(self.film, ["radarr", "arch"]), (self.ep, ["sonarr"])])
        self.radarr = FakeArr("radarr", ["/data/movies"], lookup=FILM)
        self.sonarr = FakeArr("sonarr", ["/data/tv"], lookup=[
            {"title": "Show", "year": 2005, "tvdbId": 81189, "seriesType": "anime",
             "seasons": [{"seasonNumber": 0, "monitored": False, "statistics": {}}, {"seasonNumber": 1}]}])

    def report(self, rows):
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(os.path.join(self.model.state_dir, "storage-audit.json"), "w") as fh:
            json.dump({"fs": {"untracked": [{"path": p, "instances": i, "gb": 2.5} for p, i in rows]}}, fh)

    def fid(self, path):
        return T.quarantine_id(T.title_folder(path))

    def client(self, fake, name, protect=False):
        c = T.Client("http://arr/api/v3", "k", fake.app, name, protect, retry_waits=[])
        c._send = fake.send
        return c

    def run_act(self, version="5.0.0", **kw):
        a = args(**kw)
        ic = self.model.inst(a.instance) or {"app": "radarr", "mode": "tiered"}
        fake = self.sonarr if ic["app"] == "sonarr" else self.radarr
        clients = {a.instance: (self.client(fake, a.instance, ic["mode"] == "protect"),
                                fake.app, version)}
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: clients), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model, a)
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def refused(self, why, **kw):
        with self.assertRaises(T.Abort) as e:
            self.run_act(**kw)
        self.assertIn(why, str(e.exception))
        self.assertEqual(self.radarr.posts() + self.sonarr.posts(), [])

    def journal(self):
        d = os.path.join(self.model.state_dir, "journals")
        rows = []
        for f in os.listdir(d):
            with open(os.path.join(d, f)) as fh:
                rows += [json.loads(x) for x in fh]
        return rows

    def test_a_folder_in_the_usenet_folders_is_refused(self):
        u = touch(os.path.join(self.lib, "usenet", "complete", "Film (2020)", "Film.2020.mkv"))
        self.report([(u, ["radarr"])])
        self.radarr.roots = ["/data"]
        self.refused("Usenet", target=self.fid(u), preview=True)

    def test_a_folder_in_a_recycle_bin_is_refused(self):
        """1.2.6 (F8-2): the bin's own cleanup would delete the file of a title added there"""
        f = touch(os.path.join(self.lib, "movies", ".recycle", "Film (2020)", "Film.2020.mkv"))
        self.report([(f, ["radarr"])])
        kw = {"key": "tmdb:12", "profile": 4, "monitored": "no"}
        self.radarr.bin = "/data/movies/.recycle/"
        self.refused("in a Recycle Bin", target=self.fid(f), preview=True)
        self.refused("in a Recycle Bin", target=self.fid(f), **kw)
        self.radarr.bin = ""                          # another app's bin, from the last storage check
        p = os.path.join(self.model.state_dir, "storage-audit.json")
        with open(p) as fh:
            rep = json.load(fh)
        rep["fs"]["recycle_bins"] = {"arch": {"path": "/data/movies/.recycle"}, "x": {"path": ""}, "y": 3}
        with open(p, "w") as fh:
            json.dump(rep, fh)
        self.refused("in a Recycle Bin", target=self.fid(f), preview=True)
        self.report([(self.film, ["radarr"])])        # a bin beside the folder refuses nothing
        self.radarr.bin = "/data/movies/.recycle"
        self.assertTrue(self.run_act(target=self.fid(self.film), preview=True)["ok"])

    def test_a_folder_the_arr_sees_in_the_usenet_folders_is_refused(self):
        # here it has no "usenet" in its path, but the arr's own path for it does
        d = touch(os.path.join(self.tmp, "dl", "Film (2020)", "Film.2020.mkv"))
        self.model.c["storage"]["path_map"]["/usenet/complete"] = os.path.join(self.tmp, "dl")
        self.report([(d, ["radarr"])])
        self.radarr.roots = ["/usenet/complete"]
        self.refused("Usenet", target=self.fid(d), preview=True)

    def test_only_radarr_and_sonarr_and_only_with_a_path_map(self):
        self.model.c["instances"]["lid"] = {"app": "lidarr", "mode": "tiered"}
        self.refused("only a Radarr or Sonarr", instance="lid", target=self.fid(self.film), preview=True)
        self.model.c.pop("storage")
        self.refused("no storage.path_map", target=self.fid(self.film), preview=True)

    def test_preview_reads_only_and_lists_the_matches(self):
        self.radarr.have = [{"title": "Film", "year": 2019, "tmdbId": 11, "path": "/data/movies/Film (2019)"}]
        r = self.run_act(target=self.fid(self.film), preview=True)["preview"]
        self.assertEqual((r["arr_path"], r["root"], r["term"]), ("/data/movies/Film (2020)", "/data/movies", "Film"))
        self.assertEqual([m["key"] for m in r["matches"]], ["tmdb:12", "tmdb:11"])     # the folder's year first
        self.assertEqual([m["in_library"] for m in r["matches"]], [False, True])
        self.assertEqual([p["id"] for p in r["profiles"]], [4, 6])
        self.assertIn("don't tick Delete files", r["undo"])
        self.assertEqual(self.radarr.posts(), [])
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "journals")))

    def test_add_a_movie_searches_nothing_and_is_journaled(self):
        res = self.run_act(target=self.fid(self.film), key="tmdb:12", profile=4, monitored="no")
        self.assertEqual(res["item"], 77)
        self.assertIn("nothing searched", res["message"])
        [(m, p, b)] = self.radarr.posts()
        self.assertEqual((m, p), ("POST", "/movie"))
        self.assertEqual(b, {"title": "Film", "tmdbId": 12, "year": 2020, "qualityProfileId": 4,
                             "rootFolderPath": "/data/movies", "path": "/data/movies/Film (2020)", "monitored": False,
                             "titleSlug": "film-12", "minimumAvailability": "released",
                             "addOptions": {"searchForMovie": False}})
        self.assertIn("term=tmdb%3A12", self.radarr.terms[-1])           # looked up again by the picked id
        rows = self.journal()
        self.assertEqual([r.get("phase") for r in rows], ["attempt", "ok"])
        self.assertEqual(rows[0]["what"], "Add to radarr: Film (2020)")

    def test_add_a_series_monitored(self):
        self.run_act(instance="sonarr", target=self.fid(self.ep), key="tvdb:81189", profile=6, monitored="yes")
        [(_, p, b)] = self.sonarr.posts()
        self.assertEqual(p, "/series")
        self.assertEqual(b["path"], "/data/tv/Show [tvdbid-81189]")
        self.assertEqual(b["seasons"], [{"seasonNumber": 0, "monitored": False}, {"seasonNumber": 1, "monitored": True}])
        self.assertEqual(b["addOptions"], {"searchForMissingEpisodes": False, "searchForCutoffUnmetEpisodes": False,
                                           "monitor": "all"})
        self.assertEqual((b["seriesType"], b["seasonFolder"], b["monitored"]), ("anime", True, True))
        self.assertNotIn("seasons", self.journal()[0]["body"])
        # the folder's id in its name is what the preview looks up
        self.assertEqual(T._add_title_term("Show [tvdbid-81189]"), ("tvdb:81189", None))
        self.assertEqual(T._add_title_term("The.Film (2020) {edition-x}"), ("The Film", 2020))

    def test_refusals(self):
        good = dict(target=self.fid(self.film), key="tmdb:12", profile=4, monitored="yes")
        self.refused("protected", **dict(good, instance="arch"))
        self.refused("not a library", **dict(good, instance="nope"))
        self.refused("--target", **dict(good, target="../../x"))
        self.refused("not in the last storage-audit", **dict(good, target="0" * 16))
        self.refused("not under one of sonarr", **dict(good, instance="sonarr", key="tvdb:1"))
        self.refused("--key", **dict(good, key="tvdb:12"))
        self.refused("--profile", **dict(good, profile=99))
        self.refused("--monitored", **dict(good, monitored=None))
        self.radarr.have = [{"title": "Film", "tmdbId": 12, "path": "/data/movies/Elsewhere"}]
        self.refused("already has that title", **good)
        self.radarr.have = [{"title": "Other", "tmdbId": 5, "path": "/data/movies/film (2020)"}]
        self.refused("already has Other in that folder", **good)
        self.radarr.have = [{"title": "Other", "tmdbId": 5, "path": "/data/movies"}]
        self.refused("already has Other in that folder", **good)            # a title holding the whole root
        self.radarr.have, self.radarr.roots = [], ["/data/other"]
        self.refused("not inside any of radarr's root folders", **good)
        self.radarr.roots = ["/data/movies"]
        self.refused("Sonarr 3", version="3.0.10", **dict(good, instance="sonarr", target=self.fid(self.ep),
                                                          key="tvdb:81189"))
        self.radarr.lookup = []
        self.refused("lookup does not know", **good)

    def test_usenet_and_missing_folders(self):
        nz = touch(os.path.join(self.lib, "usenet", "complete", "Film (2020)", "f.mkv"))
        gone = os.path.join(self.lib, "movies", "Gone (2001)", "g.mkv")
        self.report([(nz, ["radarr"]), (gone, ["radarr"])])
        good = dict(key="tmdb:12", profile=4, monitored="yes")
        self.refused("Usenet", **dict(good, target=self.fid(nz)))
        self.refused("not there any more", **dict(good, target=self.fid(gone)))
        self.model.c["sab"] = {"path_map": {"/downloads": os.path.join(self.lib, "movies")}}   # a SAB folder by map
        self.report([(self.film, ["radarr"])])
        self.refused("Usenet", **dict(good, target=self.fid(self.film)))


class Gate(unittest.TestCase):
    BODY = {"title": "Film", "tmdbId": 12, "year": 2020, "qualityProfileId": 4, "rootFolderPath": "/m",
            "path": "/m/Film (2020)", "monitored": True, "minimumAvailability": "released",
            "addOptions": {"searchForMovie": False}}

    def client(self, protect=False, app="radarr"):
        c = SC.client(app, protect=protect)
        return c

    def test_only_the_one_body_act_add_title_built(self):
        c = self.client()
        with self.assertRaises(T.Abort):
            c.post("/movie", self.BODY)                       # add_title not set
        c.add_title = dict(self.BODY)
        with self.assertRaises(T.Abort):
            c.post("/movie", dict(self.BODY, title="Other"))
        with self.assertRaises(T.Abort):
            c.post("/series", self.BODY)
        c.post("/movie", self.BODY)
        self.assertEqual(len(c.sent), 1)
        p = self.client(protect=True)
        p.add_title = dict(self.BODY)
        with self.assertRaises(T.Abort):
            p.post("/movie", self.BODY)                       # never on a protected library
        self.assertEqual(p.sent, [])

    def test_shape(self):
        ok = T.add_title_body_ok
        self.assertTrue(ok("radarr", self.BODY))
        for bad in (dict(self.BODY, addOptions={"searchForMovie": True}),
                    dict(self.BODY, addOptions={"searchForMovie": False, "monitor": "all"}),
                    dict(self.BODY, tags=[1]), dict(self.BODY, monitored="yes"), dict(self.BODY, tmdbId=True),
                    dict(self.BODY, path="/other/Film"), dict(self.BODY, path="/m/../etc"),
                    dict(self.BODY, path="/m/usenet/Film"), dict(self.BODY, minimumAvailability="announced"),
                    {k: v for k, v in self.BODY.items() if k != "path"}):
            self.assertFalse(ok("radarr", bad), bad)
        self.assertFalse(ok("sonarr", self.BODY))
        self.assertFalse(ok("lidarr", self.BODY))

    def test_title_folder_agrees_with_the_page(self):
        for p in ("/tv/Show/Season 1/x.mkv", "/movies/Film (2020)/f.mkv", "/tv/Show/Specials/x.mkv", "/x.mkv"):
            self.assertEqual(T.title_folder(p), S.title_folder(p))


class Page(SC.Page):
    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.f = touch(os.path.join(self.root, "movies", "Film (2020)", "Film.mkv"))
        self.fid = T.quarantine_id(os.path.dirname(self.f))

    def setup_report(self):
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "protect"},
                                     "radarr": {"app": "radarr", "mode": "tiered"}}
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, "storage-audit.json"), "w") as fh:
            json.dump({"fs": {"untracked": [{"path": self.f, "gb": 2.0, "instances": ["kr", "radarr"],
                                             "why": "no-title"}]}}, fh)

    def test_button_confirm_page_and_the_command(self):
        self.start()
        self.setup_report()
        acts = [a for i in self.svc.fix_items() if i["area"] == "storage" for a in i.get("acts") or []]
        self.assertEqual([(a["do"], a["instance"], a["target"]) for a in acts], [("add-title", "radarr", self.fid)])
        ck = self.set_password()
        ran = []
        prev = {"folder": os.path.dirname(self.f), "arr_path": "/data/movies/Film (2020)", "root": "/data/movies",
                "term": "Film", "files": 1, "gb": 2.0, "app": "radarr", "undo": T.ADD_TITLE_UNDO,
                "matches": [{"key": "tmdb:12", "title": "Film <i>", "year": 2020, "in_library": False},
                            {"key": "tmdb:11", "title": "Had", "year": 2019, "in_library": True}],
                "profiles": [{"id": 4, "name": "1080p"}]}

        def run(args, timeout):
            ran.append(args)
            out = {"ok": True, "preview": prev} if "--preview" in args else {"ok": True, "message": "added"}
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.act_runner = run
        form = {"do": "add-title", "instance": "radarr", "target": self.fid, "title": "Film (2020)",
                "key": "tmdb:1", "profile": "4", "monitored": "yes", "back": "/fix?area=storage"}
        page = self.req("POST", "/act", self.html(ck), form)[1].decode()
        self.assertIn("searches for nothing", page)
        self.assertIn("name=key value='tmdb:12' required", page)
        self.assertNotIn("tmdb:11", page.split("<fieldset")[1])                 # already in the library
        self.assertIn("Film &lt;i&gt;", page)
        self.assertIn("<select name=profile required>", page)
        self.assertNotIn("name='key'", page)                                      # the first form's pick is dropped
        self.assertEqual(ran[-1][-5:], ["act", "--do=add-title", "--instance=radarr", f"--target={self.fid}",
                                        "--preview"])
        n = len(ran)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", key="", profile=""))
        self.assertIn("error=", h["Location"])                                    # no pick: nothing ran
        self.assertEqual(len(ran), n)
        code, _, h = self.req("POST", "/act", self.html(ck), dict(form, confirmed="1", key="tmdb:12"))
        self.assertEqual(ran[-1][-7:], ["act", "--do=add-title", "--instance=radarr", f"--target={self.fid}",
                                        "--key=tmdb:12", "--profile=4", "--monitored=yes"])

    def test_args_refusals(self):
        self.start()
        self.setup_report()
        base = {"do": "add-title", "instance": "radarr", "target": self.fid}
        for bad in (dict(base, instance="kr"), dict(base, target=self.f), dict(base, key="tvdb:1", profile="4",
                                                                                 monitored="yes"),
                    dict(base, key="tmdb:1", profile="x", monitored="yes"), dict(base, key="tmdb:1", profile="4",
                                                                                 monitored="1")):
            with self.assertRaises(ValueError, msg=bad):
                self.svc.act_args(bad)
        with self.assertRaises(ValueError):
            S.add_title_check({"term": "x", "matches": [{"key": "tmdb:1", "in_library": True}], "profiles": [1]})


if __name__ == "__main__":
    unittest.main()
