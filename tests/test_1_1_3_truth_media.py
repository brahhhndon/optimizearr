"""1.1.3 J-02: a file the media server plays and no app has is an old name only when it is gone from the disk. Offline;
made-up titles and folders only."""
import os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_decisions import FakePlex  # noqa: E402
from test_fixhub import wj  # noqa: E402


class Sonarr:
    def get(self, p):
        return {"/rootfolder": [{"path": "/data/tv"}],
                "/series": [{"id": 3, "title": "Harbor", "year": 2001, "path": "/data/tv/Harbor"}],
                "/episodefile?seriesId=3": [{"path": "/data/tv/Harbor/Harbor - S01E01 - New.mkv"}]}[p]


def ep(show, path, rk):
    return {"ratingKey": rk, "grandparentTitle": show, "title": "e", "parentIndex": 1, "index": rk,
            "guid": "plex://e", "Media": [{"Part": [{"file": path}]}]}


class Check(unittest.TestCase):
    ON_DISK = ("Harbor/Harbor - S01E01 - New.mkv", "Harbor/Harbor.2001.S01E01.old copy.mkv", "Harbor/Specials/S00E09.mkv",
               "Cartoon Hour/S01E01.mkv", "Cartoon Hour/S01E02.mkv")

    def check(self, sc=True, make=ON_DISK):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for n in make:
            p = os.path.join(tmp, "tv", n)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").close()
        m = type("M", (), {})()
        m.c = {"storage": {"path_map": {"/data": tmp}}} if sc else {}
        m.state_dir = tmp
        plex = FakePlex([])
        plex.episodes = [ep("Harbor" if n.startswith("Harbor") else "Cartoon Hour", "/data/tv/" + n, k)
                         for k, n in enumerate(self.ON_DISK + ("Harbor/Harbor - S01E02 - Renamed.mkv",))]
        real = plex.get
        plex.get = lambda p, **kw: {"Directory": [dict(d, Location=[{"path": "/data/tv"}]) for d in real(p)["Directory"]
                                                  if d["type"] == "show"]}
        return T.plex_check(m, {"sonarr": (Sonarr(), "sonarr", "4")}, plex, {}, [])[0]

    def test_there_or_gone(self):
        rep = self.check()
        self.assertEqual([(r["path"].rsplit("/", 1)[1], r["on_disk"]) for r in rep["stale"]],
                         [("Harbor - S01E02 - Renamed.mkv", False)])
        self.assertEqual(rep["counts"]["unmanaged"], 4)
        self.assertEqual({(r["title"], r["why"]): (r["count"], r["id"]) for r in rep["unmanaged"]},
                         {("Harbor", "second"): (1, 3), ("Harbor", "not-matched"): (1, 3),
                          ("Cartoon Hour", "no-title"): (2, None)})

    def test_a_folder_that_cant_be_read_says_nothing(self):
        for rep in (self.check(sc=False), self.check(make=())):       # no folder setting; a share that isn't mounted
            self.assertEqual(({r["on_disk"] for r in rep["stale"]}, len(rep["stale"]), rep["unmanaged"]), ({None}, 5, []))


class Page(C.ServiceBase):
    def items(self):
        svc = self.service(jobs={})
        row = {"section": "TV", "section_key": "2", "title": "Harbor", "episode": "S01E02", "year": 2001, "rk": "7"}
        wj(svc.state_dir, "plex-check.json", {"at": "x", "counts": {}, "sections": [], "stale": [
            dict(row, path="/data/tv/a.mkv", on_disk=False), dict(row, path="/data/tv/b.mkv", on_disk=None),
            dict(row, path="/data/tv/c.mkv")], "unmanaged": [
            {"section": "TV", "section_key": "2", "title": "Cartoon Hour", "year": 1999, "why": "no-title",
             "instance": None, "id": None, "count": 61, "files": ["/data/tv/Cartoon Hour/S01E01.mkv"]}]})
        return svc.fix_items()

    def test_each_row_says_what_is_known(self):
        its = self.items()
        gone, *unsure = [i for i in its if i["area"] == "plex"]
        self.assertIn("The files are gone", gone["fix"])
        self.assertEqual(len(unsure), 2)
        for i in unsure:                             # not looked at, and a report from an older version
            self.assertIn("Which one was not checked", i["fix"])

    def test_a_file_that_is_there_is_a_storage_row_without_a_refresh(self):
        it, = [i for i in self.items() if i["area"] == "unmanaged"]
        self.assertEqual((it["what"], S.FIX_TAB_OF["unmanaged"], it.get("acts") or []), ("Cartoon Hour (1999)", "storage", []))
        self.assertIn("61 files: no Radarr/Sonarr title has this folder", it["detail"])
        self.assertNotIn("rename", it["fix"].replace("renamed", ""))
        self.assertIn("but in no Radarr or Sonarr", S.render_fix([it], tab="storage"))


if __name__ == "__main__":
    unittest.main()
