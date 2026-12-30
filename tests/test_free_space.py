"""Storage's bars and Free up space (1.2.0): arrtool_parts/space.py (the 4K copies nobody played, the steps) and
service_parts/09_space.py (the bars, the page). Offline: fake apps, reports as dicts.
Run: python3 -m unittest discover -s tests -v"""
import copy, datetime, json, os, re, sys, tempfile, time, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_watch_audit as WA  # noqa: E402

DAY, GB = 86400, 10 ** 9
NOW = time.time()


def iso(days_ago):
    return datetime.datetime.fromtimestamp(NOW - days_ago * DAY).isoformat(timespec="seconds")


def utc(days_ago):
    return datetime.datetime.fromtimestamp(NOW - days_ago * DAY, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def words(h):
    return re.sub(r"\s+", " ", S.html.unescape(re.sub(r"<[^>]+>", " ", h)))


class Arr:
    """an app that answers GETs from a dict and has no other method"""
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def get(self, path):
        self.asked.append(path)
        a = self.answers[path]
        if isinstance(a, Exception):
            raise a
        return copy.deepcopy(a)


class Unplayed(unittest.TestCase):
    """uhd_unplayed: a list only a proof gets on"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        insts = {"films": {"app": "radarr"}, "films-4k": {"app": "radarr"}, "shows": {"app": "sonarr"}, "shows-4k": {"app": "sonarr"}}
        self.model = types.SimpleNamespace(state_dir=d.name, c={"instances": insts}, o={}, inst=insts.get)
        self.hd = self.movie(11, 5, "1920x1080", 900)
        self.uhd = self.movie(21, 50, "3840x2160", 900)
        self.hd_eps = [self.ep(100 + n, n, 2) for n in (1, 2, 3)]
        self.uhd_eps = [self.ep(200 + n, n, 20, res="3840x2160") for n in (1, 2)]
        self.stats, self.since = {}, NOW - 1000 * DAY
        item = lambda rk: [{"srv": "plex", "rk": rk, "last": None, "played": False, "added": NOW - 900 * DAY}]     # noqa: E731
        self.plays = {"titles": {("radarr", 77): item("501"), ("sonarr", 88): item("502")}, "servers": ["plex"], "why": "", "names": ""}

    def movie(self, fid, gb, res, age, title="Quarry Lane", **kw):
        return dict({"id": fid, "title": title, "year": 2015, "tmdbId": 77, "hasFile": True, "path": f"/m{fid}/Quarry Lane",
                     "movieFile": {"id": fid, "size": gb * GB, "dateAdded": utc(age), "relativePath": f"q{fid}.mkv",
                                   "quality": {"quality": {"name": "Bluray-2160p" if res[0] == "3" else "Bluray-1080p"}},
                                   "mediaInfo": {"resolution": res, "videoCodec": "x265"}}}, **kw)

    def ep(self, fid, n, gb, res="1920x1080", age=900, name=None):
        return {"id": fid, "size": gb * GB, "dateAdded": utc(age), "seasonNumber": 1,
                "quality": {"quality": {"name": "WEBDL-1080p"}},
                "relativePath": name or f"Season 1/Harbor S01E{n:02d} WEBDL-1080p.mkv", "mediaInfo": {"resolution": res}}

    def run_(self, days=1000, **over):
        show = lambda i, p: {"id": i, "title": "Harbor", "year": 2012, "tvdbId": 88, "path": p, "statistics": {"episodeFileCount": 2}}   # noqa: E731
        held = lambda fs: [{"seasonNumber": 1, "episodeNumber": f["id"] % 10, "episodeFileId": f["id"]} for f in fs]                 # noqa: E731
        ans = {"films": {"/movie": [self.hd]}, "films-4k": {"/movie": [self.uhd]},
               "shows": {"/series": [show(1, "/tv/Harbor")], "/episodefile?seriesId=1": self.hd_eps, "/episode?seriesId=1": held(self.hd_eps)},
               "shows-4k": {"/series": [show(2, "/tv4/Harbor")], "/episodefile?seriesId=2": self.uhd_eps,
                            "/episode?seriesId=2": held(self.uhd_eps)}}
        ans.update(over)
        self.arrs = {n: Arr(a) for n, a in ans.items()}
        clients = {n: (a, self.model.inst(n)["app"], "5") for n, a in self.arrs.items()}
        return T.uhd_unplayed(self.model, clients, self.stats, days, NOW, self.since, plays=self.plays)

    def libs(self, **kw):
        return [t["lib"] for t in self.run_(**kw)["titles"]]

    def play(self, kind, title, year, days_ago):
        self.stats[T._watch_key(kind, title, year)] = {"last": int(NOW - days_ago * DAY), "plays": 1, "transcodes": 0}

    def test_both_are_listed_with_file_ids_sizes_and_the_day_the_history_starts(self):
        r = self.run_()
        m, s = r["titles"]
        self.assertEqual((m["lib"], m["item"], m["hd"], m["hd_item"], m["files"]), ("films-4k", 21, "films", 11, [[21, 50 * GB]]))
        self.assertEqual((s["lib"], s["item"], s["hd"], s["files"]), ("shows-4k", 2, "shows", [[201, 20 * GB], [202, 20 * GB]]))
        self.assertEqual((r["since"], r["why"]), (utc(1000)[:10], ""))
        self.assertEqual(self.run_(days=800)["since"], utc(800)[:10])                # the stats reach back less far
        for line in T.uhd_unplayed_lines(r):
            self.assertNotIn("never", line)

    def test_a_play_of_either_copy_under_any_of_its_names_keeps_the_pair_out(self):
        self.play("movie", "Quarry Lane", 2015, 100)
        self.assertEqual(self.libs(), ["shows-4k"])
        self.play("show", "Harbor", None, 700)
        r = self.run_()
        self.assertEqual((r["titles"], r["kept"]), ([], {"played": 2}))
        self.stats = {}
        self.hd["originalTitle"] = "La Carrière"                                     # the HD copy's app knows this name
        self.uhd["title"] = "The Quarry"
        self.play("movie", "La Carrière", 2015, 100)
        self.assertEqual(self.libs(), ["shows-4k"])
        self.stats, self.hd["alternateTitles"] = {}, [{"title": "Stone Road"}]
        self.play("movie", "Stone Road", 2015, 100)
        self.assertEqual(self.libs(), ["shows-4k"])

    def test_an_old_play_is_named(self):
        self.play("movie", "Quarry Lane", 2015, 800)
        self.assertEqual(self.run_()["titles"][0]["last"], utc(800)[:10])

    def test_a_young_history_gives_no_list_and_asks_nothing(self):
        for self.since in (NOW - 100 * DAY, None):
            r = self.run_()
            self.assertEqual(r["titles"], [])
            self.assertTrue(r["why"])
            self.assertEqual([a.asked for a in self.arrs.values()], [[]] * 4)
        self.model.c["watch_audit"] = {"unwatched_days": 90}
        self.since = NOW - 100 * DAY
        self.assertEqual(self.libs(), ["films-4k", "shows-4k"])

    def test_a_new_file_or_one_without_a_date_keeps_it_out(self):
        self.uhd["movieFile"]["dateAdded"] = utc(30)
        self.uhd_eps[1]["dateAdded"] = None
        self.assertEqual(self.run_()["kept"], {"new": 2})
        self.hd["movieFile"]["dateAdded"] = utc(1)                                   # the HD copy may be new
        self.uhd["movieFile"]["dateAdded"] = utc(900)
        self.assertEqual(self.libs(), ["films-4k"])

    def test_an_episode_the_hd_copy_lacks_or_a_name_nobody_can_read(self):
        self.uhd_eps.append(self.ep(209, 9, 20, res="3840x2160"))
        self.assertEqual(self.run_()["kept"], {"episodes": 1})
        self.uhd_eps[-1] = self.ep(209, 9, 20, res="3840x2160", name="Season 1/Harbor the lost one.mkv")
        self.assertEqual(self.run_()["kept"], {"episodes": 1})
        self.uhd_eps.pop()
        for name in ("Harbor - S01E01 und 02.mkv", "Harbor - S01E01 Pilot + 02 Two.mkv"):     # 1.2.1: may hold one more
            self.uhd_eps[0], was = dict(self.uhd_eps[0], relativePath=f"Season 1/{name}"), self.uhd_eps[0]
            self.assertEqual(self.run_()["kept"], {"episodes": 1}, name)
            self.uhd_eps[0] = was
        self.hd_eps[0]["relativePath"] = "Season 1/Harbor 101.mkv"
        self.assertEqual(self.run_()["kept"], {"episodes": 1})

    def test_one_file_two_libraries_list_and_a_file_without_a_size(self):
        self.uhd["path"] = self.hd["path"]
        self.uhd["movieFile"].update(relativePath=self.hd["movieFile"]["relativePath"], size=self.hd["movieFile"]["size"])
        self.assertEqual(self.run_()["kept"], {"one_file": 1})
        self.uhd["movieFile"]["size"] = 0
        self.assertEqual(self.libs(), ["shows-4k"])

    def test_no_hd_copy_no_row_and_a_library_not_read_is_named(self):
        self.assertEqual(self.libs(films={"/movie": []}), ["shows-4k"])
        r = self.run_(films={"/movie": RuntimeError("down")})
        self.assertEqual(([t["lib"] for t in r["titles"]], r["not_read"]), (["shows-4k"], ["films"]))
        self.model.c["instances"]["more"] = {"app": "sonarr"}                        # in the config, not reached
        self.assertEqual(self.run_()["not_read"], ["more"])
        del self.model.c["instances"]["more"]
        r = self.run_(shows={"/series": [{"id": 1, "title": "Harbor", "tvdbId": 88, "path": "/tv/Harbor"}],
                             "/episodefile?seriesId=1": RuntimeError("down")})
        self.assertEqual(([t["lib"] for t in r["titles"]], r["kept"]), (["films-4k"], {"unread": 1}))

    # ---- the HD copy that stays has to be a good one (review of 1.2.0, 1)
    def hd_is(self, quality="Bluray-1080p", res="1920x1080", **kw):
        self.hd["movieFile"].update({"quality": {"quality": {"name": quality}}, "mediaInfo": {"resolution": res}}, **kw)
        return self.run_()

    def test_a_poor_or_unknown_hd_copy_keeps_the_4k_copy_off_the_list(self):
        for q in ("CAM", "TELESYNC", "TELECINE", "WORKPRINT", "DVDSCR", "REGIONAL", "Unknown", "SDTV", "DVD", "WEBDL-480p", None):
            r = self.hd_is(q)                                                        # whatever its picture measures
            self.assertEqual(([t["lib"] for t in r["titles"]], r["kept"]), (["shows-4k"], {"poor": 1}), q)
        for res in ("720x304", "1024x576", "", None, "x"):                           # whatever its quality is called
            self.assertEqual(self.hd_is(res=res)["kept"], {"poor": 1}, res)
        for name in ("Quarry.Lane.2015.1080p.HDCAM.x264", "Quarry Lane 2015 HDTS 1080p", "Quarry.Lane.2015.DVDScr.1080p"):
            self.assertEqual(self.hd_is(sceneName=name)["kept"], {"poor": 1}, name)
        self.hd["movieFile"].pop("sceneName")
        del self.hd["movieFile"]["quality"]
        self.assertEqual(self.run_()["kept"], {"poor": 1})

    def test_an_hd_copy_that_is_gone_from_the_disk_keeps_the_4k_copy_off_the_list(self):
        """review of 1.2.1: both apps list a file, and only the 4K one is on the disk"""
        top = os.path.join(self.model.state_dir, "media")
        paths = [os.path.join(top, "m11/Quarry Lane/q11.mkv"), os.path.join(top, "m21/Quarry Lane/q21.mkv")] + [
            os.path.join(top, d, "Harbor", e["relativePath"]) for d, eps in (("tv", self.hd_eps), ("tv4", self.uhd_eps)) for e in eps]
        for p, f in zip(paths, [self.hd, self.uhd] + self.hd_eps + self.uhd_eps):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as fh:
                fh.truncate(int((f.get("movieFile") or f)["size"]))
        self.assertEqual([t.get("unchecked") for t in self.run_()["titles"]], [True, True])      # no storage folders set
        self.model.c["storage"] = {"path_map": {"/": top}}
        r = self.run_()
        self.assertEqual(([t.get("unchecked") for t in r["titles"]], r["kept"]), ([None, None], {}))
        os.truncate(paths[0], 1)                                                     # cut short: no copy either
        self.assertEqual(self.run_()["kept"], {"poor": 1})
        os.remove(paths[0])
        self.assertEqual(self.run_()["kept"], {"poor": 1})
        os.remove(paths[3])                                                          # one episode of three
        self.assertEqual((self.libs(), self.run_()["kept"]), ([], {"poor": 2}))

    def test_what_sonarr_says_and_a_damaged_hd_copy_keep_it_off_the_list(self):
        """1.2.8 (101, 124): the names agree, and the 4K file holds one episode more; or the last scan found the HD copy damaged"""
        two = [{"seasonNumber": 1, "episodeNumber": n, "episodeFileId": f} for n, f in ((1, 201), (2, 202), (9, 201))]
        r = self.run_(**{"shows-4k": {"/series": [{"id": 2, "title": "Harbor", "year": 2012, "tvdbId": 88, "path": "/tv4/Harbor",
                                                   "statistics": {"episodeFileCount": 2}}],
                                      "/episodefile?seriesId=2": self.uhd_eps, "/episode?seriesId=2": two}})
        self.assertEqual(([t["lib"] for t in r["titles"]], r["kept"]), (["films-4k"], {"episodes": 1}))
        for f in self.hd_eps + self.uhd_eps:
            f.pop("eps", None)
        top = os.path.join(self.model.state_dir, "media")
        for d, f in (("m11", self.hd), ("m21", self.uhd)):
            p = os.path.join(top, d, "Quarry Lane", f["movieFile"]["relativePath"])
            os.makedirs(os.path.dirname(p))
            with open(p, "w") as fh:
                fh.truncate(int(f["movieFile"]["size"]))
        self.model.c["storage"] = {"path_map": {"/m11": top + "/m11", "/m21": top + "/m21"}}
        self.assertEqual(self.libs(), ["films-4k", "shows-4k"])
        hd = os.path.join(top, "m11", "Quarry Lane", "q11.mkv")
        with open(os.path.join(self.model.state_dir, T.INTEGRITY_CACHE), "w") as fh:
            json.dump({os.path.realpath(hd): {"ok": False, "kind": "decode_errors", "key": f"{5 * GB}:{int(os.stat(hd).st_mtime)}"}}, fh)
        r = self.run_()
        self.assertEqual(([t["lib"] for t in r["titles"]], r["kept"]), (["shows-4k"], {"poor": 1}))

    def test_one_poor_episode_is_enough(self):
        self.hd_eps[2]["mediaInfo"]["resolution"] = "640x360"
        self.assertEqual(self.run_()["kept"], {"poor": 1})

    def test_a_good_hd_copy_is_named_with_its_resolution(self):
        r = self.hd_is("WEBDL-720p", "1280x536")
        self.assertEqual([(t["lib"], t["hd_res"]) for t in r["titles"]], [("films-4k", 720), ("shows-4k", 1080)])
        self.assertIn("the HD copy in films (720p) stays", "".join(T.uhd_unplayed_lines(r)))
        self.assertEqual(len(self.hd_is(sceneName="Scream.Camp.Its.Scrap.2015.1080p.BluRay.x264")["titles"]), 2)

    # ---- only plays that were read and matched count as none (3 and 4)
    def test_a_play_by_the_plex_item_counts_whatever_its_name(self):
        self.stats[T._plex_key("501")] = {"last": int(NOW - 5 * DAY), "plays": 1, "transcodes": 0}
        self.assertEqual(self.run_()["kept"], {"played": 1})
        self.stats[T._plex_key("502")] = {"last": int(NOW - 5 * DAY), "plays": 1, "transcodes": 0}
        self.assertEqual(self.run_()["kept"], {"played": 2})

    def test_the_media_servers_own_last_play_counts(self):
        self.plays["titles"][("radarr", 77)][0].update(last=NOW - 5 * DAY, played=True)
        self.assertEqual(self.run_()["kept"], {"played": 1})

    def test_a_title_whose_plays_are_not_known_is_left_out(self):
        good, key = self.plays["titles"][("radarr", 77)][0], ("radarr", 77)
        for rows in ([], [dict(good, unread=True)], [dict(good, played=True)], [dict(good, last=NOW - 800 * DAY, undated=True)],
                     [dict(good, added=None)], [dict(good, added=NOW - 3 * DAY)], [dict(good, srv="jellyfin")]):
            self.plays["titles"][key] = rows
            r = self.run_()
            self.assertEqual(([t["lib"] for t in r["titles"]], r["kept"]), (["shows-4k"], {"unmatched": 1}), rows)
        self.plays["titles"] = {}
        self.assertEqual(self.run_()["kept"], {"unmatched": 2})

    def test_plays_that_are_not_read_or_only_known_by_name_give_no_list(self):
        for k in ("why", "names"):
            self.plays.update({"why": "", "names": "", k: "some words"})
            r = self.run_()
            self.assertEqual((r["titles"], r["why"], r["young"]), ([], "some words", False))
            self.assertEqual([a.asked for a in self.arrs.values()], [[]] * 4)
        self.plays = None
        self.assertTrue(self.run_()["why"])

    def test_accents_and_the_ampersand_are_the_same_name(self):
        same = lambda a, b: self.assertEqual(T._watch_key("movie", a, 1), T._watch_key("movie", b, 1), (a, b))     # noqa: E731
        same("Quarry & Lane", "Quarry and Lane")
        same("Amélie Road", "Amelie Road")
        same("Ame\u0301lie Road", "Amélie Road")
        same("The Søren", "Soren")
        self.assertNotEqual(T._watch_key("movie", "ガラ", 1), T._watch_key("movie", "カラ", 1))      # another letter, not a mark
        self.assertNotEqual(T._watch_key("movie", "Quarry", 1), T._watch_key("movie", "Quarry Lane", 1))


class Plex:
    """a Plex server that answers the two lists server_plays asks for"""
    whole, down = False, None

    def __init__(self, conf=None):
        pass

    def get(self, path, **kw):
        if self.down:
            raise RuntimeError(self.down)
        return {"Directory": [{"key": "1", "type": "movie", "title": "M"}, {"key": "2", "type": "show", "title": "S"},
                              {"key": "3", "type": "artist"}]}

    MOVIES = [(501, 77), (503, 77), (504, None)]

    def paged(self, path, **kw):
        guid = lambda kind, i: [{"id": f"{kind}://{i}"}] if i else []                # noqa: E731
        if kw["type"] == 1:
            return [{"ratingKey": str(rk), "title": "x", "addedAt": 5, "lastViewedAt": 9, "Guid": guid("tmdb", i)} for rk, i in self.MOVIES]
        return [{"ratingKey": "502", "title": "y", "addedAt": 6, "Guid": guid("tvdb", 88)}]


class ServerPlays(unittest.TestCase):
    """what is known of the plays in each media server that is connected"""
    TAU, PLEX = {"url": "http://tau:1", "api_key_env": "X"}, {"url": "http://plex:1"}

    def ask(self, **c):
        with mock.patch.object(T, "PlexClient", Plex):
            return T.server_plays(types.SimpleNamespace(c=c))

    def test_titles_by_their_ids_and_two_items_of_one_title(self):
        r = self.ask(tautulli=self.TAU, plex=self.PLEX)
        self.assertEqual((r["why"], r["names"], r["servers"], set(r["titles"])), ("", "", ["plex"], {("radarr", 77), ("sonarr", 88)}))
        self.assertEqual([(x["srv"], x["rk"], x["last"]) for x in r["titles"][("radarr", 77)]], [("plex", "501", 9), ("plex", "503", 9)])

    def test_a_server_whose_plays_are_not_read(self):
        jf = {"url": "http://jf:1", "api_key_env": "Y"}
        with mock.patch.object(T.MediaServerClient, "__init__", side_effect=AssertionError("asked")), \
                mock.patch.object(Plex, "get", side_effect=AssertionError("asked")):
            self.assertIn("Plex's plays aren't read", self.ask(plex=self.PLEX, jellyfin=jf)["why"])
            self.assertIn("Emby's plays aren't read", self.ask(plex=self.PLEX, tautulli=self.TAU, emby=dict(jf, watch_history=False))["why"])
            self.assertEqual(self.ask(plex=dict(self.PLEX, watch_history=False), tautulli=self.TAU)["why"],
                             "Plex's plays aren't read: Read watch history is off for it")
        self.assertIn("connect Plex too", self.ask(tautulli=self.TAU)["names"])
        with mock.patch.object(Plex, "down", "HTTP 500"):
            self.assertIn("couldn't be read (HTTP 500)", self.ask(tautulli=self.TAU, plex=self.PLEX)["why"])


def row(lib, item, fid, gb, codec="x265", app="radarr", season=None):
    return {"lib": lib, "app": app, "item": item, "file": fid, "size": gb * GB, "codec": codec, "season": season, "title": f"T{item}"}


class Steps(unittest.TestCase):
    def setUp(self):
        self.files = [row("films", 1, 1, 10, "x264"), row("films", 2, 2, 30, "x264"), row("films", 3, 3, 5),
                      row("films-4k", 1, 1, 60), row("films-4k", 2, 2, 70),
                      row("shows", 7, 71, 4, "x264", "sonarr", 1), row("shows", 7, 72, 6, "x264", "sonarr", 2)]
        self.reps = {
            "files": {"at": iso(2), "files": self.files, "libs": {"films": 3, "films-4k": 2, "shows": 2}},
            "storage": {"at": iso(2), "fs": {"ran": True, "untracked_count": 2, "recycle_bins": {
                "films": {"path": "/bin", "gb": 100.0, "files": 4}, "shows": {"path": "/bin", "gb": 100.0, "files": 4}},
                "untracked": [{"path": "/m/a.mkv", "gb": 8.0, "why": "second", "kept_files": ["/m/b.mkv"]},
                              {"path": "/m/c.mkv", "gb": 9.0, "why": "not-matched"}]}},
            "torrents": {"at": iso(1), "qbit_candidates": {"done_seeding": [
                {"hash": "a", "size": 12 * GB, "files_ok": True}, {"hash": "b", "size": 40 * GB, "files_ok": False}]}},
            "leaving": {"at": iso(0), "libraries": [{"instance": "films", "past_grace": [
                {"id": 1, "ok": True, "size": 10 * GB, "seasons": None}, {"id": 3, "ok": False, "size": 5 * GB}]},
                {"instance": "shows", "past_grace": [{"id": 7, "ok": True, "size": 10 * GB, "seasons": [1]}]}]},
            "watch": {"at": iso(3), "uhd_unplayed": {"why": "", "since": "2024-01-01", "window_days": 730, "kept": {"played": 3},
                "not_read": [], "titles": [
                    {"lib": "films-4k", "item": 1, "hd": "films", "hd_item": 1, "title": "T1", "files": [[1, 60 * GB]]},
                    {"lib": "films-4k", "item": 2, "hd": "films", "hd_item": 2, "title": "T2", "files": [[2, 70 * GB]]}]}},
            "upgrades": {"at": iso(0), "instances": {
                "films": {"x265_swaps": {"days": 30, "files": 20, "old_bytes": 100 * GB, "new_bytes": 40 * GB}},
                "shows": {"x265_swaps": {"days": 30, "files": 19, "old_bytes": 100 * GB, "new_bytes": 40 * GB}}}}}
        self.conf = {"leaving": True, "covers": {"films", "shows"}, "gone": set()}

    def steps(self):
        r = T.space_steps(self.reps, self.conf, NOW)
        self.assertEqual([s["id"] for s in r["steps"]], [i for i in T.SPACE_STEPS if i != "quarantine" or "quarantine" in self.reps])
        self.assertEqual(r["bytes"], sum(s["bytes"] for s in r["steps"]))
        self.assertEqual(r["steps"][-1]["total"], r["bytes"])
        self.assertTrue(all(s["bytes"] == 0 for s in r["steps"] if s["state"] != "ok"))
        return {s["id"]: s for s in r["steps"]}

    def gb(self):
        return {k: round(s["bytes"] / GB, 1) for k, s in self.steps().items()}

    def test_every_file_counts_once_at_its_first_step(self):
        # films 1 is past its date in Leaving Soon and x264: only Leaving Soon has it. Its 4K copy isn't offered: the
        # HD copy wouldn't stay. shows 7: season 1 leaves, season 2 is left for the search (19 swaps: no number)
        self.assertEqual(self.gb(), {"bins": 100.0, "copies": 8.0, "torrents": 12.0, "twice": 0.0, "leaving": 14.0, "uhd": 70.0, "x264": 18.0})
        s = self.steps()
        self.assertEqual([t["item"] for t in s["uhd"]["titles"]], [2])
        self.assertEqual([(v["lib"], v["files"], v["known"], v["bytes"]) for v in s["x264"]["libs"]],
                         [("films", 1, True, 18 * GB), ("shows", 1, False, 0)])
        self.assertEqual((s["leaving"]["titles"], s["leaving"]["held"], s["copies"]["unsure"]), (2, 1, 1))

    def test_a_file_in_three_reports_counts_once(self):
        f = self.files[3]                                                            # films-4k 1: x264 now, leaving and unplayed
        f["codec"] = "x264"
        self.conf["covers"] = {"films-4k"}
        self.reps["upgrades"]["instances"]["films-4k"] = self.reps["upgrades"]["instances"]["films"]
        self.reps["leaving"]["libraries"] = [{"instance": "films-4k", "past_grace": [{"id": 1, "ok": True, "size": 1}]}]
        self.assertEqual(self.gb(), {"bins": 100.0, "copies": 8.0, "torrents": 12.0, "twice": 0.0, "leaving": 60.0, "uhd": 70.0, "x264": 0.0})

    def test_files_the_search_never_takes_are_not_counted(self):
        """1.2.7: Free up space counted every x264 file, the Estimate only those the search takes"""
        self.files += [dict(row("films", 20 + i, 20 + i, 10, "x264"), no_search=w) for i, w in enumerate(["off", "off", "stays"])]
        s = self.steps()["x264"]
        self.assertEqual([(v["lib"], v["files"], v["bytes"]) for v in s["libs"]], [("films", 1, 18 * GB), ("shows", 1, 0)])
        self.assertEqual(s["aside"], {"off": 2, "stays": 1})
        w = words(S.render_storage({"view": "space", "libs": Page.LIBS, "space": T.space_steps(self.reps, self.conf, NOW)}, {"view": "space"}))
        self.assertIn("2 not monitored and 1 whose profile upgrades no further by score", w)

    def test_which_files_the_search_never_takes(self):
        plist = [{"id": 1, "upgradeAllowed": True, "cutoffFormatScore": 100}, {"id": 2, "upgradeAllowed": False}]
        film = lambda sc, prof=1, **kw: T.storage_search_out(                                # noqa: E731
            {"search_ends": T._search_ends(dict({"qualityProfileId": prof, "monitored": True}, **kw), plist)}, {"customFormatScore": sc})
        self.assertEqual([film(99), film(100), film(None), film(0, 2), film(0, 3), film(0, monitored=False)],
                         ["", "stays", "", "stays", "", "off"])
        show = {"search_ends": T._search_ends({"qualityProfileId": 1, "monitored": True, "seasons": [
            {"seasonNumber": 1, "monitored": False}, {"seasonNumber": 2, "monitored": True}]}, plist)}
        self.assertEqual([T.storage_search_out(show, {"seasonNumber": n, "customFormatScore": 0}) for n in (1, 2)], ["off", ""])
        f = {"id": 5, "size": 1, "mediaInfo": {"videoCodec": "x264"}, "customFormatScore": 100}
        it = {"id": 1, "title": "Q", "search_ends": T._search_ends({"qualityProfileId": 1}, plist)}
        self.assertEqual(T.storage_file_row("films", "radarr", it, f)["no_search"], "stays")
        self.assertNotIn("no_search", T.storage_file_row("films", "radarr", it, dict(f, mediaInfo={"videoCodec": "x265"})))
        arr = Arr({"/movie": [{"id": 1, "hasFile": True, "qualityProfileId": 1, "monitored": False}], "/qualityprofile": plist,
                   "/moviefile?movieId=1": [dict(f, movieId=1)], "/rootfolder": [], "/config/mediamanagement": {}})
        _i, files, *_ = T.storage_read(arr, "radarr")
        self.assertEqual([T.storage_search_out(*x) for x in files], ["off"])

    def test_a_file_moved_to_the_quarantine_after_the_report_counts_once(self):
        """1.2.7: a report nearly 8 days old still lists it, and with 7 days of quarantine its time is over too"""
        at = self.reps["storage"]["at"][:10]
        def go(day, b):
            self.reps["quarantine"] = {"folders": [], "unread": [], "expire_days": 7, "was": {"/m/a.mkv": [day, b]}}
            return self.gb()["copies"]
        self.assertEqual(go(at, 8 * GB), 0)
        self.assertEqual(go("2001-01-01", 8 * GB), 8.0)              # an older move: this is another file at the same place
        self.assertEqual(go(at, 3 * GB), 8.0)

    def test_a_hardlinked_torrent_adds_nothing(self):
        self.reps["torrents"]["qbit_candidates"]["done_seeding"].pop(0)
        s = self.steps()["torrents"]
        self.assertEqual((s["bytes"], s["linked"], s["state"]), (0, 1, "empty"))
        self.reps["torrents"]["qbit_candidates"] = {"done_seeding": [], "note": "an app's queue could not be read"}
        self.assertEqual(self.steps()["torrents"]["state"], "unknown")

    def test_under_20_swaps_there_is_no_number(self):
        self.reps["upgrades"]["instances"]["films"]["x265_swaps"]["files"] = 19
        s = self.steps()["x264"]
        self.assertEqual((s["state"], s["bytes"], [v["share"] for v in s["libs"]]), ("unknown", 0, [None, None]))
        self.reps["upgrades"]["instances"]["films"]["x265_swaps"].update(files=20, new_bytes=130 * GB)    # they grew
        self.assertEqual(self.steps()["x264"]["bytes"], 0)

    def test_a_missing_old_or_damaged_report_adds_nothing_and_says_so(self):
        whole = self.gb()
        of = {"storage": ("bins", "copies"), "torrents": ("torrents",), "leaving": ("leaving",), "watch": ("uhd",), "files": ("twice", "x264")}
        for k, ids in of.items():
            keep = self.reps[k]
            for bad, state in ((None, "missing"), (dict(keep, at="soon"), "damaged"), (dict(keep, at=iso(8.1)), "old"),
                               ([1], "missing"), ({"at": iso(1)}, None)):
                self.reps[k] = bad
                s = self.steps()
                for i in ids:
                    self.assertEqual(s[i]["bytes"], 0, (k, bad))
                    if state:
                        self.assertEqual(s[i]["state"], state)
            self.reps[k] = keep
        self.reps["storage"]["at"] = self.reps["watch"]["at"] = iso(7.9)
        self.assertEqual(self.gb(), whole)
        self.assertEqual(T.space_steps({}, {}, NOW)["bytes"], 0)
        self.assertEqual(T.space_steps(None, {}, NOW)["bytes"], 0)

    def test_odd_values_never_stop_it(self):
        self.reps["storage"]["fs"].update(untracked=[7, {"path": 3}, {"path": "/m/a.mkv", "gb": "x", "why": "second", "kept_files": ["b"]}],
                                          recycle_bins=[])
        self.reps["torrents"]["qbit_candidates"] = [1]
        self.reps["leaving"]["libraries"] = [3, {"past_grace": [4, {}]}]
        self.reps["watch"]["uhd_unplayed"]["titles"] = [3, {}, {"files": [1, [2], [2, "x"]]}]
        self.reps["upgrades"]["instances"] = [2]
        self.assertEqual(sum(self.gb().values()), 0)

    def test_a_watch_report_from_before_this_list(self):
        del self.reps["watch"]["uhd_unplayed"]
        s = self.steps()["uhd"]
        self.assertEqual((s["state"], s["bytes"]), ("earlier", 0))
        self.assertIn("has not run since the update", S._space_step_words(s, {}))

    def test_leaving_soon_off_or_only_previewed_is_left_out(self):
        self.conf["leaving"] = False
        self.assertEqual(self.steps()["leaving"]["state"], "off")
        self.conf["leaving"] = True
        self.reps["leaving"]["preview"] = True
        s = self.steps()
        self.assertEqual((s["leaving"]["state"], s["leaving"]["bytes"]), ("off", 0))
        self.assertEqual(s["uhd"]["bytes"], 130 * GB)                                # and it takes nothing from a later step

    def test_what_went_since_the_reports(self):
        self.conf["gone"] = {("films-4k", 2)}
        self.assertEqual(self.gb()["uhd"], 0)
        self.conf["gone"] = {("films", 2)}                                           # the HD copy was deleted: the 4K one stays
        self.assertEqual(self.gb()["uhd"], 0)
        self.conf["gone"] = set()
        self.files[4]["file"] = 99                                                   # replaced: a newer file list shows it
        self.assertEqual(self.gb()["uhd"], 0)
        self.reps["files"]["at"] = iso(4)                                            # an older list can't say so
        self.assertEqual(self.gb()["uhd"], 70.0)

    def test_a_deleted_title_without_a_file_list(self):
        self.reps["files"] = self.reps["leaving"] = None
        self.assertEqual(self.gb()["uhd"], 130.0)
        self.conf["gone"] = {("films", 1), ("films-4k", 2)}                          # one lost its HD copy, one its 4K copy
        self.assertEqual(self.gb()["uhd"], 0)

    def test_without_a_file_list_a_title_still_counts_once(self):
        self.reps["files"] = None
        self.reps["leaving"]["libraries"].append({"instance": "films-4k", "past_grace": [{"id": 2, "ok": True, "size": 70 * GB}]})
        g = self.gb()
        self.assertEqual((g["leaving"], g["uhd"]), (90.0, 0))

    def test_folders_never_checked_and_a_check_cut_short(self):
        self.reps["storage"]["fs"] = {"ran": False, "skipped": "no storage block"}
        s = self.steps()
        self.assertEqual((s["bins"]["state"], s["copies"]["state"]), ("off", "off"))
        self.reps["storage"]["fs"] = {"ran": True, "untracked": [], "recycle_bins": {}}
        self.assertEqual((self.steps()["bins"]["state"], self.steps()["copies"]["state"]), ("unknown", "empty"))
        self.setUp()
        self.reps["storage"]["fs"]["stopped"] = "stopped walking"
        self.assertTrue(self.steps()["bins"]["least"] and self.steps()["copies"]["least"])
        self.reps["storage"]["fs"]["kept_at"] = iso(9)                               # kept from an earlier check: its date counts
        self.assertEqual(self.steps()["bins"]["state"], "old")


class TheJob(WA.Base):
    """watch-audit itself writes the list, and prints it"""
    IDS = ((1, 438631), (2, 51497), (3, 777))

    def extra_conf(self):
        return {"plex": {"url": "http://plex:1"}}

    def setUp(self):
        super().setUp()
        next(f for f in self.radarr.files if f["movieId"] == 1).update(quality={"quality": {"name": "Bluray-1080p"}},
                                                                           mediaInfo={"resolution": "1920x1080", "runTime": "1:40:00"})
        p = mock.patch.multiple(T, PlexClient=Plex)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(Plex, "MOVIES", list(self.IDS))
        p.start()
        self.addCleanup(p.stop)

    def test_an_efficient_idea_needs_plays_that_are_known(self):
        ideas = lambda rep: [r["title"] for r in rep["rows"] if r["kind"] == "efficient"]     # noqa: E731
        _, _, rep = self.audit()
        self.assertEqual(ideas(rep), ["Fast Five"])                                  # Plex has no Big Show under its id
        self.assertIn("sonarr: 1 title(s) left out of the Efficient ideas", " ".join(rep["skipped"]))
        self.pages[0]["response"]["data"]["data"].append(dict(WA.movie("Rapido Cinco", 2014, 5), rating_key=2))
        for f in os.listdir(self.model.state_dir):
            if f.startswith("tautulli"):
                os.remove(os.path.join(self.model.state_dir, f))
        _, _, rep = self.audit()                                                      # played under another name
        self.assertEqual(ideas(rep), [])
        self.assertEqual(rep["uhd_unplayed"]["titles"], [])

    def test_no_idea_when_a_servers_plays_are_not_read(self):
        with mock.patch.object(Plex, "down", "HTTP 500"):
            _, _, rep = self.audit()
        self.assertEqual([r for r in rep["rows"] if r["kind"] == "efficient"], [])
        self.assertIn("Efficient ideas: Plex's libraries couldn't be read", " ".join(rep["skipped"]))
        self.assertIn("couldn't be read", rep["uhd_unplayed"]["why"])

    def test_the_report_has_it_and_the_exit_code_is_as_before(self):
        rc, out, rep = self.audit()
        self.assertEqual((rep["uhd_unplayed"]["titles"], rep["uhd_unplayed"]["kept"]["new"]), ([], 1))     # no date: a doubt
        next(f for f in self.uhd.files if f["movieId"] == 2)["dateAdded"] = utc(1000)
        rc2, out, rep = self.audit()
        # the fake play is 900 days before this test, not before the module was loaded: midnight UTC can lie between them
        self.assertEqual([(t["title"], t["lib"], t["hd"]) for t in rep["uhd_unplayed"]["titles"]], [("Fast Five", "radarr-4k", "radarr")])
        self.assertIn(rep["uhd_unplayed"]["titles"][0]["last"], (utc(900)[:10], utc(900 - (time.time() - NOW) / DAY)[:10]))
        self.assertIn("4K COPIES NOBODY PLAYED: 1 title(s)", out)
        self.assertEqual((rc, rc2), (1, 1))
        self.assertEqual(self.uhd.writes + self.radarr.writes, [])


class TheService(unittest.TestCase):
    def test_a_deleted_episode_file_is_not_a_deleted_series(self):
        libs = {"films": {"app": "radarr", "mode": "tiered"}, "shows": {"app": "sonarr", "mode": "addon"}}
        got = []
        svc = types.SimpleNamespace(libs=lambda: libs, storage_files=lambda: {"at": iso(1)}, report=lambda k: None, cfg={}, state_dir="/none",
                                    deleted_since=lambda at: {("films", 1), ("shows", 2)}, clock=datetime.datetime.now)
        with mock.patch.object(T, "space_steps", lambda *a: got.append(a)):
            S.Service.space_steps(svc)
        reps, conf, _now = got[0]
        self.assertEqual((conf["gone"], conf["covers"], conf["leaving"]), ({("films", 1)}, {"films"}, False))
        self.assertEqual(set(reps), {"storage", "torrents", "watch", "upgrades", "files", "leaving", "quarantine"})
        self.assertIsNone(reps["quarantine"])                                        # none set up: no row

    def test_the_file_list_says_which_libraries_were_read(self):
        with tempfile.TemporaryDirectory() as d:
            T.write_storage_files(types.SimpleNamespace(state_dir=d, c={}), [], {"films": 3})
            self.assertEqual(T.read_storage_files(d)["libs"], {"films": 3})


def kept(lib, item, fid, gb, res="1920x1080", app="radarr", tid=7, score=100, season=None, name="", **kw):
    return dict(row(lib, item, fid, gb, app=app, season=season), res=res, score=score, points="same", path=f"/m/{lib}/T/{name or 'T'}.mkv", year=2001,
                **{"tmdb" if app == "radarr" else "tvdb": tid}, **kw)


class KeptTwice(unittest.TestCase):
    """1.2.6 (F8-1, F8-3): titles kept in two libraries are a way, with Copies' own number; a file linked elsewhere is none"""

    def go(self, files, conf=None, **reps):
        self.sf = {"at": iso(1), "files": files, "libs": {f["lib"]: 1 for f in files}}
        r = T.space_steps(dict({"files": self.sf}, **reps), dict({"covers": set(), "gone": set()}, **(conf or {})), NOW)
        self.assertEqual(r["bytes"], sum(s["bytes"] for s in r["steps"]))
        self.words = words(S.render_storage({"view": "space", "libs": Page.LIBS, "space": r}, {"view": "space"}))
        return {s["id"]: s for s in r["steps"]}

    def twice(self, *files):
        s = self.go(list(files))["twice"]
        groups = [g for g in S.storage_copies(files) if not S.copies_is_4k_pair(g)]
        self.assertEqual(s["bytes"], sum(S.copies_back(g) for g in groups))                 # Copies' own number, always
        self.assertEqual(s["titles"], sum(1 for g in groups if S.copies_same_kind(g)))
        if s["bytes"]:
            self.assertIn(f"about {S.size_text(s['bytes'])}".replace("\xa0", " "), words(S._storage_copies({"files": self.sf, "libs": {}}, {})))
        return round(s["bytes"] / GB, 1), s["n"], s["titles"], s["state"]

    def test_the_same_number_as_copies(self):
        self.assertEqual(self.twice(kept("films", 1, 1, 10), kept("b", 2, 2, 8)), (8.0, 1, 1, "ok"))
        self.assertIn("The same title in two libraries, same resolution 1 title, when only the copy to keep stays. Copies side by side →", self.words)
        self.assertEqual(self.twice(kept("films", 1, 1, 10, score=50), kept("b", 2, 2, 8)), (10.0, 1, 1, "ok"))      # the worse one goes
        self.assertEqual(self.twice(kept("films", 1, 1, 10), kept("b", 2, 2, 9), kept("c", 3, 3, 8)), (17.0, 2, 1, "ok"))
        self.assertEqual(self.twice(kept("films", 1, 1, 10), kept("b", 2, 2, 8, tid=9)), (0, 0, 0, "empty"))
        self.assertIn("No title is kept twice at the same resolution.", self.words)
        self.assertEqual(self.twice(kept("films", 1, 1, 10), kept("b", 2, 2, 8, gone="gone")), (0, 0, 0, "empty"))
        self.assertEqual(self.twice(kept("films", 1, 1, 10, score=None), kept("b", 2, 2, 8)), (8.0, 1, 1, "ok"))
        self.assertIn("For 1 of them Optimizearr can't tell which copy is better, so the smaller number counts.", self.words)

    def test_one_file_in_both_libraries_adds_nothing(self):
        self.assertEqual(self.twice(kept("films", 1, 1, 10, shared=["b"]), kept("b", 2, 2, 10, shared=["films"])), (0, 0, 0, "empty"))

    def test_one_file_in_two_of_three_libraries_counts_once(self):
        ep = lambda lib, i, gb, **kw: kept(lib, i, i, gb, app="sonarr", season=1, name="T - S01E01", **kw)       # noqa: E731
        three = [ep("a", 1, 10, shared=["b"]), ep("b", 2, 10, shared=["a"]), ep("c", 3, 12)]
        self.assertEqual(self.twice(*three), (10.0, 1, 1, "ok"))
        w = words(S.storage_hogs_summary(three, {}))
        self.assertRegex(w, r"22 GB in 2 files ?\. 1 file that another library lists too counts once\.")
        # two files of their own, the same size: both count
        two = [ep("a", 1, 10), ep("b", 2, 10), ep("c", 3, 12)]
        self.assertEqual(self.twice(*two), (20.0, 2, 1, "ok"))
        self.assertIn("32 GB in 3 files", words(S.storage_hogs_summary(two, {})))
        # four libraries, two files in pairs
        four = [ep("a", 1, 10, shared=["b"]), ep("b", 2, 10, shared=["a"]), ep("c", 3, 10, shared=["d"]), ep("d", 4, 10, shared=["c"])]
        self.assertEqual(len(T.files_once(four)), 2)

    def test_a_4k_and_an_hd_copy_are_another_way(self):
        four = kept("films-4k", 1, 1, 60, res="3840x2160")
        self.assertEqual(self.twice(kept("films", 1, 1, 10), four), (0, 0, 0, "empty"))
        self.assertEqual(self.twice(kept("films", 1, 1, 10), kept("b", 2, 2, 8), four), (8.0, 1, 1, "ok"))

    def test_a_series_counts_what_both_hold(self):
        ep = lambda lib, i, n, gb: kept(lib, i, n, gb, app="sonarr", season=1, name=f"T - S01E0{n}")         # noqa: E731
        self.assertEqual(self.twice(ep("shows", 1, 1, 4), ep("shows", 1, 2, 4), ep("b", 2, 2, 3), ep("b", 2, 3, 3)), (3.0, 1, 1, "ok"))

    def test_each_file_is_in_the_first_way_that_has_it(self):
        fs = [kept("films", 1, 1, 10), kept("b", 2, 2, 8), kept("films-4k", 3, 3, 60, res="3840x2160")]
        for f in fs:
            f["codec"] = "x264"
        up = {"at": iso(0), "instances": {n: {"x265_swaps": {"days": 30, "files": 20, "old_bytes": 100, "new_bytes": 40}} for n in ("films", "b")}}
        leaves = lambda *ks: {"at": iso(0), "libraries": [{"instance": n, "past_grace": [{"id": i, "ok": True, "size": GB}]} for n, i in ks]}   # noqa: E731
        t = {"app": "radarr", "lib": "films-4k", "item": 3, "hd": "b", "hd_item": 2, "title": "T", "files": [[3, 60 * GB]]}
        watch = lambda **k: {"at": iso(0), "uhd_unplayed": {"why": "", "since": "2024-01-01", "titles": [dict(t, **k)]}}          # noqa: E731
        conf = {"covers": {"films", "b"}, "leaving": True}
        gb = lambda **k: [round(s["bytes"] / GB, 1) for s in self.go(fs, conf, upgrades=up, **k).values()][-4:]                # noqa: E731
        # twice has b's file; the 4K copy may go because the copy in films stays; the search has what is left
        self.assertEqual(gb(leaving=leaves(), watch=watch()), [8.0, 0, 60.0, 6.0])
        self.assertEqual(gb(leaving=leaves(("b", 2)), watch=watch()), [8.0, 0, 60.0, 6.0])
        self.assertIn("No other title is past its date that may be deleted. 1 title past the date is counted above already.", self.words)
        # both HD copies go: the 4K copy is the only one left
        self.assertEqual(gb(leaving=leaves(("films", 1), ("b", 2)), watch=watch()), [8.0, 10.0, 0, 0])
        self.assertEqual(gb(leaving=leaves(("films", 1)), watch=watch(hd="films", hd_item=1)), [8.0, 10.0, 0, 0])
        # two 4K copies: one goes as a second copy, and isn't counted again as an unplayed one
        fs[1] = kept("4k-b", 2, 2, 50, res="3840x2160")
        self.assertEqual(gb(leaving=leaves(), watch=watch(lib="4k-b", item=2, files=[[2, 50 * GB]], hd="films", hd_item=1)), [50.0, 0, 0, 6.0])
        self.assertIn("The 4K copies nobody played are counted above already.", self.words)

    def test_a_deleted_title_is_no_copy_any_more(self):
        fs = [kept("films", 1, 1, 10), kept("b", 2, 2, 8)]
        self.assertEqual(self.go(fs, {"gone": {("b", 2)}})["twice"]["bytes"], 0)

    def test_an_old_file_that_is_linked_elsewhere_adds_nothing(self):
        two = lambda p, **k: dict({"path": p, "gb": 10.0, "why": "second", "kept_files": ["/m/k.mkv"]}, **k)          # noqa: E731
        st = {"at": iso(1), "fs": {"ran": True, "untracked_count": 1, "untracked": [two("/m/a.mkv", linked=True)]}}
        s = self.go([], storage=st)["copies"]
        self.assertEqual((s["bytes"], s["n"], s["linked"], s["state"]), (0, 0, 1, "empty"))
        self.assertIn("No old file in your library folders is sure to free space. 1 old file is also linked somewhere else", self.words)
        st["fs"].update(untracked=[two("/m/a.mkv", linked=True), two("/m/b.mkv"), two("/m/c.mkv", linked=True)], untracked_count=3)
        s = self.go([], storage=st)["copies"]
        self.assertEqual((s["bytes"], s["n"], s["linked"], s["state"]), (10 * GB, 1, 2, "ok"))
        self.assertIn("2 more old files are also linked somewhere else", self.words)
        self.assertNotIn("proved no second copy", self.words)


class Target(unittest.TestCase):
    def test_what_may_be_typed(self):
        for t, u, n in (("2", "TB", 2e12), ("1.5", "TB", 1.5e12), ("1,5", "GB", 1.5e9), ("500 GB", "TB", 5e11), ("2tb", "GB", 2e12),
                        ("3", "evil", 3e12), ("1,000 GB", "TB", 1e12), ("12,000", "GB", 12e12), ("1,250.5 GB", "TB", 1250.5e9),
                        ("0,500", "TB", 5e11), ("1.000", "TB", 1e12), ("1,000 TB", "GB", 1e15)):
            self.assertEqual(T.space_target(t, u), (int(n), ""))
        self.assertEqual(T.space_target(" "), (None, ""))
        for t in ("-2", "two", "2\n3", "1e9", "0", "0.1 GB", "1001 TB", "1,001 TB", "1,00,000", "<b>", "9999999", "²"):
            n, why = T.space_target(t)
            self.assertIsNone(n, t)
            self.assertTrue(why)


class Page(unittest.TestCase):
    LIBS = {"films": {"app": "radarr", "mode": "tiered"}, "films-4k": {"app": "radarr", "mode": "addon"}, "shows": {"app": "sonarr", "mode": "tiered"}}

    def page(self, q=None, **over):
        st = Steps()
        st.setUp()
        st.reps.update(over)
        d = {"view": "space", "libs": self.LIBS, "space": T.space_steps(st.reps, st.conf, NOW)}
        return S.render_storage(d, dict({"view": "space"}, **(q or {})))

    def body(self, h):
        return h[h.index("Storage views"):h.index("About these numbers")]

    def test_no_form_that_posts_and_every_step_has_its_words(self):
        h = self.body(self.page())
        self.assertEqual(re.findall(r"<form method=(\w+)", h), ["get"])
        self.assertNotIn("formaction", h)
        w = words(h)
        for i, (name, _sure, _job) in S.SPACE_WORDS.items():
            self.assertEqual(name in w, i != "quarantine", name)                     # no quarantine, no row
        self.assertEqual(list(S.SPACE_WORDS), list(T.SPACE_STEPS))
        self.assertIn("Up to 222 GB could come back.", w)
        self.assertIn("no play since 2024-01-01", w)
        self.assertNotIn("never watched", w)

    def test_a_target_met_at_once_later_and_not_at_all(self):
        self.assertIn("The first way reaches 90 GB.", words(self.page({"need": "90", "unit": "GB"})))
        w = words(self.page({"need": "200 GB"}))
        self.assertIn("The first 6 ways together reach 200 GB.", w)
        self.assertEqual(w.count("reaches 200 GB"), 1)
        self.assertIn("The last of them is a guess.", words(self.page({"need": "210 GB"})))
        self.assertIn("Everything here adds up to less: 778 GB short of 1 TB.", words(self.page({"need": "1"})))

    def test_a_bad_target_is_said_and_escaped(self):
        h = self.page({"need": "<i>2</i>", "unit": "<x>"})
        self.assertIn("Type a number, such as 2 or 1.5.", h)
        self.assertNotIn("<i>2", h)
        self.assertNotIn("<x>", h)

    def test_every_state_has_a_sentence(self):
        for over in ({k: None for k in ("files", "storage", "torrents", "leaving", "watch", "upgrades")},
                     {"storage": {"at": iso(1), "fs": {"ran": False}}, "torrents": {"at": iso(1), "qbit_candidates": {"note": "<b>odd"}},
                      "watch": {"at": iso(1), "uhd_unplayed": {"why": "too young", "titles": []}}},
                     {"storage": {"at": iso(1), "fs": {"ran": True}}, "torrents": {"at": iso(1), "qbit_candidates": {"done_seeding": []}},
                      "leaving": {"at": iso(1)}, "watch": {"at": iso(1), "uhd_unplayed": {"titles": []}}, "files": {"at": iso(1), "files": []}},
                     {"storage": {"at": iso(30)}, "watch": {"at": "x"}}):
            h = self.page(**over)
            for name in [v[0] for i, v in S.SPACE_WORDS.items() if i != "quarantine"]:
                cell = h.split(f"<b>{S._e(name)}</b>", 1)[1].split("</td>", 1)[0]
                self.assertGreater(len(words(cell).strip()), 20, name)
            self.assertNotIn("<b>odd", h)
        self.assertIn("can't say yet", words(self.page(watch={"at": iso(1), "uhd_unplayed": {"why": "w", "titles": []}})).lower())

    def test_what_could_not_be_checked_is_said(self):
        u = {"why": "Plex's plays aren't read", "titles": []}
        cell = lambda **o: words(self.page(watch={"at": iso(1), "uhd_unplayed": dict(u, **o)}))       # noqa: E731
        self.assertIn("Can't say yet: Plex's plays aren't read. Integrations →", cell())
        self.assertIn("A shorter time", cell(young=True))
        w = cell(why="", kept={"unmatched": 3, "poor": 2})
        self.assertIn("No 4K copy is sure to have gone unplayed that long", w)
        self.assertIn("left out: 2 where the other copy isn't sure to be a good HD copy, 3 whose plays couldn't be checked", w)
        t = dict(lib="films-4k", item=11, hd="films", hd_item=511, title="T", files=[[11, GB]], hd_res=720)
        self.assertIn("films, 720p", cell(why="", since="2024-01-01", titles=[t]))

    def uhd_page(self, t=None, files=None, **d):
        t = dict(dict(app="radarr", lib="films-4k", item=11, hd="films", hd_item=5, title="T", files=[[91, GB]], hd_res=1080), **(t or {}))
        s = T.space_steps({"watch": {"at": iso(1), "uhd_unplayed": {"why": "", "since": "2024-01-01", "titles": [t]}}},
                          {"covers": set(), "gone": set()}, NOW)
        rows = [kept("films-4k", 11, 91, 60, res="3840x2160")] if files is None else files
        return S.render_storage(dict({"view": "space", "libs": self.LIBS, "space": s, "uhd_files": rows}, **d), {"view": "space"})

    def test_a_4k_movie_has_copies_own_delete_button(self):
        """1.3.0 (M1-2): the list only sent you to Copies, where the title had to be found again"""
        self.enterContext(mock.patch.object(S, "PAGE_AUTH_FN", lambda: True))      # no password: every button is off
        h = self.uhd_page()
        self.assertIn("href='/storage?view=copies&amp;q=T11&amp;show4k=1&amp;open=cp-radarr-7#cp-radarr-7'>Compare →</a>", h)
        forms = re.findall(r"<form [^>]*method=post.*?</form>", h[h.index("id=uhd"):], re.S)
        self.assertEqual(len(forms), 1)
        r = kept("films-4k", 11, 91, 60, res="3840x2160")
        self.assertEqual(forms[0], S.delete_copy_form(r, "/storage?view=space", self.LIBS))
        # the very form of Copies, but for the page it comes back to
        cp = S._storage_copies({"files": {"at": iso(1), "files": [r, kept("films", 5, 92, 10)]}, "libs": self.LIBS}, {"show4k": "1"})
        self.assertIn(S.delete_copy_form(r, "/storage?view=copies&show4k=1", self.LIBS), cp)
        for w in ("name='do' value='delete-file'", "name='after' value='unmonitor'", "name='file' value='91'", "name='fname' value='T.mkv'"):
            self.assertIn(w, forms[0])
        self.assertNotIn("understood", forms[0])                 # the first press only opens the confirm page
        self.assertNotIn("confirmed", forms[0])
        self.assertNotIn("type=checkbox", h[h.index("id=uhd"):h.index("About these numbers")])
        self.assertTrue(S.STORAGE_BACK_RX.match("/storage?view=space"))

    def test_no_button_when_anything_is_unsure(self):
        self.enterContext(mock.patch.object(S, "PAGE_AUTH_FN", lambda: True))      # no password: every button is off
        self.assertIn("method=post", self.uhd_page().split("id=uhd", 1)[1])
        r = lambda **k: kept("films-4k", 11, k.pop("fid", 91), 60, **k)                                      # noqa: E731
        for t, files in (({}, []), ({}, [r(fid=95)]), ({}, [r(), r(fid=92)]), ({}, [r(shared=["films"])]), ({"unchecked": True}, None),
                         ({"lib": "shows", "app": "sonarr"}, [kept("shows", 11, 91, 60, app="sonarr", season=1)])):
            h = self.uhd_page(t, files)
            self.assertNotIn("method=post", h[h.index("id=uhd"):], (t, files))

    def test_an_hd_copy_nobody_could_look_for_is_said(self):
        t = dict(app="radarr", lib="films-4k", item=11, hd="films", hd_item=511, title="T", files=[[11, GB]], hd_res=1080)
        said = "Optimizearr can't check that the HD copies in films are on the disk"
        for v, want in ((True, True), (None, False), ("x", False)):
            w = words(self.page(watch={"at": iso(1), "uhd_unplayed": {"why": "", "since": "2024-01-01", "titles": [dict(t, unchecked=v)]}}, files=None))
            self.assertEqual(said in w, want, v)

    def test_a_damaged_list_never_stops_the_page(self):
        t = dict(app="radarr", lib="films-4k", item=11, hd="films", hd_item=511, title="T", year=2001, last="2020-01-01", hd_res=1080,
                 files=[[11, GB]])
        good = {"why": "", "since": "2024-01-01", "young": False, "window_days": 730, "titles": [t], "kept": {"played": 1},
                "not_read": ["shows"]}
        odd = (None, [], {}, "x", -1, 1.5, True, [None], ["x"], [[1]], [[]], {"a": None}, 10 ** 15)
        whole = lambda u: words(self.page(watch={"at": iso(1), "uhd_unplayed": u}, files=None))       # noqa: E731
        end = whole(good)[-40:]
        for v in odd:
            for k in good:
                self.assertEqual(whole(dict(good, **{k: v}))[-40:], end, (k, v))
            for k in t:
                self.assertEqual(whole(dict(good, titles=[dict(t, **{k: v})]))[-40:], end, (k, v))
            for f in ([v, GB], [11, v], v):
                self.page(watch={"at": iso(1), "uhd_unplayed": dict(good, titles=[dict(t, files=[f])])}, files=None)

    def test_the_list_pages_and_keeps_the_target(self):
        ts = [{"lib": "films-4k", "item": n, "hd": "films", "hd_item": 500 + n, "title": f"<b>T{n}", "files": [[n, GB]]} for n in range(10, 40)]
        w = {"at": iso(1), "uhd_unplayed": {"why": "", "since": "2024-01-01", "titles": ts, "kept": {"played": 4, "episodes": 1}}}
        h = self.page({"need": "2"}, watch=w, files=None)
        self.assertEqual(h.count("no play since 2024-01-01</div>"), 25)
        self.assertIn("need=2&amp;unit=TB&amp;page=2#uhd", h)
        self.assertNotIn("<b>T1", h)
        self.assertIn("left out: 4 played, 1 where the HD copy may lack an episode", h)
        self.assertEqual(self.page({"page": "2"}, watch=w, files=None).count("no play since 2024-01-01</div>"), 5)


class Quarantine(unittest.TestCase):
    """1.2.6, F8-8: what already waits there is one of the ways"""
    TODAY = datetime.date(2026, 6, 30)

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root, self.jdir = os.path.join(os.path.realpath(d.name), "media"), os.path.join(d.name, "journals")
        os.makedirs(self.root)
        os.makedirs(self.jdir)
        self.cfg = {"quarantine": {"enabled": True, "roots": [self.root]}}
        self.stays = {}
        p = mock.patch.object(T, "quarantine_only_copy", lambda path, *_: self.stays.get(os.path.basename(path), ""))
        p.start()
        self.addCleanup(p.stop)

    def put(self, day, name, size, link=False):
        p = os.path.join(self.root, T.QUARANTINE_DIR, day, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.truncate(size)                                                         # sparse: takes no space
        if link:
            os.link(p, os.path.join(self.root, name))

    def ask(self):
        return T.space_quarantine(self.cfg, self.jdir, self.TODAY)

    def step(self):
        st = Steps()
        st.setUp()
        before = st.gb()
        st.reps["quarantine"] = self.ask()
        s = st.steps()                                                               # and the sums still hold
        self.assertEqual({k: v for k, v in st.gb().items() if k != "quarantine"}, before)
        self.w = words(S._space_step_words(s["quarantine"], {}))
        return s["quarantine"]

    def test_where_each_file_was(self):
        self.put("20260501", "Films/old.mkv", 5 * GB)
        link = self.root + "-link"
        os.symlink(self.root, link)
        self.cfg["quarantine"]["roots"] = [link]
        was = self.ask()["was"]
        self.assertEqual(was, {os.path.join(r, "Films/old.mkv"): ["2026-05-01", 5 * GB] for r in (link, self.root)})

    def fill(self):
        self.put("20260501", "old.mkv", 5 * GB)
        self.put("20260502", "only.mkv", 7 * GB)
        self.put("20260503", "linked.mkv", 11 * GB, link=True)
        self.put("20260531", "day30.mkv", 13 * GB)                              # 30 days: not past them yet
        self.put("20260620", "new.mkv", 17 * GB)
        self.put("20260621", "newlink.mkv", 19 * GB, link=True)
        self.stays["only.mkv"] = "it may be your only copy"

    def test_expired_waiting_linked_and_the_only_copy(self):
        self.fill()
        s = self.step()
        self.assertEqual((s["state"], s["bytes"], s["n"], s["least"]), ("ok", 5 * GB, 1, False))
        self.assertEqual((s["wait"], s["wait_bytes"], s["next"], s["linked"], s["stays"]), (2, 30 * GB, 1, 2, 1))
        for x in ("1 file there longer than 30 days. Empty expired… is off, so nothing deletes them.",
                  "2 more files, 30 GB, still wait: the first is due in 1 day.", "2 files there are also linked somewhere else",
                  "1 file past that time may be your only copy, so it adds nothing here."):
            self.assertIn(x, self.w)
        self.cfg["quarantine"]["cleanup_enabled"] = True
        self.step()
        self.assertIn("Empty expired… deletes them for good.", self.w)

    def test_nothing_due_yet(self):
        self.put("20260620", "new.mkv", 17 * GB)
        s = self.step()
        self.assertEqual((s["state"], s["bytes"], s["wait"]), ("empty", 0, 1))
        self.assertIn("No file there that would free space has waited 30 days. 1 file, 17 GB, still waits: the first is due in 21 days.", self.w)

    def test_no_quarantine_has_no_row_and_an_empty_one_says_so(self):
        self.assertEqual(self.step()["state"], "empty")
        self.assertIn("The quarantine is empty.", self.w)
        for cfg in ({}, {"quarantine": {"roots": [self.root]}}, {"quarantine": {"roots": [self.root + "/gone"]}}):
            self.cfg = cfg
            self.assertIsNone(self.ask())
        self.put("20260501", "old.mkv", 5)                                           # off, but files wait there
        self.cfg = {"quarantine": {"roots": [self.root]}}
        self.assertEqual(self.step()["bytes"], 5)

    def test_a_folder_that_cannot_be_read_is_not_nothing(self):
        self.cfg["quarantine"]["roots"] = [self.root + "/gone"]
        self.assertEqual(self.step()["state"], "unknown")
        self.assertIn("Not read:", self.w)
        self.assertNotIn("empty", self.w)
        self.cfg["quarantine"]["roots"] = [self.root, self.root + "2"]
        self.fill()
        s = self.step()
        self.assertEqual((s["state"], s["least"], s["unread"]), ("ok", True, [self.root + "2"]))
        self.cfg["quarantine"] = {"roots": [self.root]}
        with mock.patch.object(T.os, "access", lambda *a: False):
            self.assertEqual(self.ask()["unread"], [self.root])
        with mock.patch.object(T.os, "listdir", side_effect=PermissionError):        # off, but one is there
            self.assertEqual((self.ask() or {}).get("unread"), [self.root])

    def test_the_row_on_the_page(self):
        self.fill()
        st = Steps()
        st.setUp()
        st.reps["quarantine"] = self.ask()
        h = S.render_storage({"view": "space", "libs": Page.LIBS, "space": T.space_steps(st.reps, st.conf, NOW)}, {"view": "space"})
        self.assertIn("<b>Already in the quarantine</b>", h)
        self.assertIn("href='/storage?view=quarantine'>Quarantine →", h)
        self.assertLess(h.index("Already in the Recycle Bins"), h.index("Already in the quarantine"))
        self.assertLess(h.index("Already in the quarantine"), h.index("Old files no app uses"))


class Bars(unittest.TestCase):
    LIBS = {"films": {"app": "radarr", "mode": "tiered"}, "old": {"app": "radarr", "mode": "protect"}, "shows": {"app": "sonarr", "mode": "tiered"},
            "down": {"app": "sonarr", "mode": "tiered"}}

    def setUp(self):
        codecs = ["x265", "x264", "AV1", "?", None, "MPEG2", 5]
        self.files = [dict(row(n, i, i, (i * 7) % 11 + 1, codecs[i % 7]), size=((i * 7) % 11 + 1) * GB + i)
                      for n, c in (("films", 23), ("old", 9), ("shows", 2)) for i in range(1, c)]
        self.files.append(dict(row("films", 90, 90, 1), size=None))
        self.sf = {"at": iso(1), "files": self.files, "libs": {"films": 23, "old": 8, "shows": 1}}

    def test_every_part_is_exactly_what_its_link_lists(self):
        bars = S.space_bars(self.files)
        self.assertEqual([b["lib"] for b in bars], ["films", "old", "shows"])
        for b in bars:
            for p, (size, n) in b["parts"].items():
                rows = S.storage_hog_rows(self.files, {"lib": b["lib"], "show": p}, self.LIBS)[0]
                self.assertEqual((sum(r["size"] for r in rows), len(rows)), (size, n), (b["lib"], p))
            self.assertEqual((sum(v[0] for v in b["parts"].values()), sum(v[1] for v in b["parts"].values())), (b["bytes"], b["files"]))
            every = S.storage_hog_rows(self.files, {"lib": b["lib"]}, self.LIBS)[0]
            self.assertEqual((sum(r["size"] for r in every), len(every)), (b["bytes"], b["files"]))
        other = S.storage_hog_rows(self.files, {"lib": "films", "show": "other"}, self.LIBS)[0]
        self.assertEqual({r["codec"] for r in other}, {"AV1", "?", None, "MPEG2", 5})

    def test_the_older_filters_are_as_they_were(self):
        got = lambda **q: [r["file"] for r in S.storage_hog_rows(self.files, dict(q, lib="films"), self.LIBS)[0]]    # noqa: E731
        self.assertEqual(sorted(got(show="holdouts")), sorted(r["file"] for r in self.files if r["lib"] == "films" and r["codec"] != "x265"))
        self.assertEqual(sorted(got(show="holdouts")), sorted(got(show="x264") + got(show="other")))
        self.assertEqual(got(show="nonsense"), got())

    def test_the_page_links_each_part_and_the_export_follows(self):
        d = {"files": self.sf, "libs": self.LIBS, "ov": {}}
        h = S._storage_hogs(d, {})
        self.assertIn("href='/storage?view=hogs&amp;lib=films&amp;show=x264'", h)
        self.assertIn("(Read only)", h)
        self.assertIn("without a bar: down.", h)
        self.assertIn(" id=bars open>", h)
        self.assertLess(h.index("<section id=files>"), h.index(" id=bars "))        # 1.3.0: the files first
        self.assertIn("<a href='#bars'>Space per library ↓</a>", h)
        h = S._storage_hogs(d, {"lib": "old", "show": "other"})
        self.assertIn("/storage/export?view=hogs&amp;lib=old&amp;show=other", h)
        self.assertNotIn(" id=bars open>", h)                                        # a filtered list starts higher up

    def test_many_libraries_fold_and_one_scale(self):
        files = [row(f"lib-{n:02d}", 1, 1, 0.001 if n == 11 else 100 - n) for n in range(12)]
        h = S.space_bars_html({"at": iso(1), "files": files}, {})
        self.assertIn("8 smaller libraries", h)
        self.assertEqual(h.count("<li>"), 12)
        self.assertEqual(h.count("--w:100.00"), 1)
        self.assertEqual(S.space_bars_html({"files": []}, {}), "")

    def test_a_list_cut_at_its_limit_says_at_least(self):
        most = T.STORAGE_FILES_MAX
        self.addCleanup(setattr, T, "STORAGE_FILES_MAX", most)
        T.STORAGE_FILES_MAX = len(self.files)
        self.assertIn("at least ", S.space_bars_html(self.sf, self.LIBS))


if __name__ == "__main__":
    unittest.main()
