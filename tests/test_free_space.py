"""Storage's bars and Free up space (1.2.0): arrtool_parts/space.py (the 4K copies nobody played, the steps) and
service_parts/09_space.py (the bars, the page). Offline: fake apps, reports as dicts.
Run: python3 -m unittest discover -s tests -v"""
import copy, datetime, os, re, sys, tempfile, time, types, unittest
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

    def movie(self, fid, gb, res, age, title="Quarry Lane", **kw):
        return dict({"id": fid, "title": title, "year": 2015, "tmdbId": 77, "hasFile": True, "path": f"/m{fid}/Quarry Lane",
                     "movieFile": {"id": fid, "size": gb * GB, "dateAdded": utc(age), "relativePath": f"q{fid}.mkv",
                                   "mediaInfo": {"resolution": res, "videoCodec": "x265"}}}, **kw)

    def ep(self, fid, n, gb, res="1920x1080", age=900, name=None):
        return {"id": fid, "size": gb * GB, "dateAdded": utc(age), "seasonNumber": 1,
                "relativePath": name or f"Season 1/Harbor S01E{n:02d} WEBDL-1080p.mkv", "mediaInfo": {"resolution": res}}

    def run_(self, days=1000, **over):
        show = lambda i, p: {"id": i, "title": "Harbor", "year": 2012, "tvdbId": 88, "path": p, "statistics": {"episodeFileCount": 2}}   # noqa: E731
        ans = {"films": {"/movie": [self.hd]}, "films-4k": {"/movie": [self.uhd]},
               "shows": {"/series": [show(1, "/tv/Harbor")], "/episodefile?seriesId=1": self.hd_eps},
               "shows-4k": {"/series": [show(2, "/tv4/Harbor")], "/episodefile?seriesId=2": self.uhd_eps}}
        ans.update(over)
        self.arrs = {n: Arr(a) for n, a in ans.items()}
        clients = {n: (a, self.model.inst(n)["app"], "5") for n, a in self.arrs.items()}
        return T.uhd_unplayed(self.model, clients, self.stats, days, NOW, self.since)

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
        self.assertEqual([s["id"] for s in r["steps"]], list(T.SPACE_STEPS))
        self.assertEqual(r["bytes"], sum(s["bytes"] for s in r["steps"]))
        self.assertEqual(r["steps"][-1]["total"], r["bytes"])
        self.assertTrue(all(s["bytes"] == 0 for s in r["steps"] if s["state"] != "ok"))
        return {s["id"]: s for s in r["steps"]}

    def gb(self):
        return {k: round(s["bytes"] / GB, 1) for k, s in self.steps().items()}

    def test_every_file_counts_once_at_its_first_step(self):
        # films 1 is past its date in Leaving Soon and x264: only Leaving Soon has it. Its 4K copy isn't offered: the
        # HD copy wouldn't stay. shows 7: season 1 leaves, season 2 is left for the search (19 swaps: no number)
        self.assertEqual(self.gb(), {"bins": 100.0, "copies": 8.0, "torrents": 12.0, "leaving": 14.0, "uhd": 70.0, "x264": 18.0})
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
        self.assertEqual(self.gb(), {"bins": 100.0, "copies": 8.0, "torrents": 12.0, "leaving": 60.0, "uhd": 70.0, "x264": 0.0})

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
        of = {"storage": ("bins", "copies"), "torrents": ("torrents",), "leaving": ("leaving",), "watch": ("uhd",), "files": ("x264",)}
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

    def test_the_report_has_it_and_the_exit_code_is_as_before(self):
        rc, out, rep = self.audit()
        self.assertEqual((rep["uhd_unplayed"]["titles"], rep["uhd_unplayed"]["kept"]["new"]), ([], 1))     # no date: a doubt
        next(f for f in self.uhd.files if f["movieId"] == 2)["dateAdded"] = utc(1000)
        rc2, out, rep = self.audit()
        self.assertEqual([(t["title"], t["lib"], t["hd"], t["last"]) for t in rep["uhd_unplayed"]["titles"]],
                         [("Fast Five", "radarr-4k", "radarr", utc(900)[:10])])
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
        self.assertEqual(set(reps), {"storage", "torrents", "watch", "upgrades", "files", "leaving"})

    def test_the_file_list_says_which_libraries_were_read(self):
        with tempfile.TemporaryDirectory() as d:
            T.write_storage_files(types.SimpleNamespace(state_dir=d, c={}), [], {"films": 3})
            self.assertEqual(T.read_storage_files(d)["libs"], {"films": 3})


class Target(unittest.TestCase):
    def test_what_may_be_typed(self):
        for t, u, n in (("2", "TB", 2e12), ("1.5", "TB", 1.5e12), ("1,5", "GB", 1.5e9), ("500 GB", "TB", 5e11), ("2tb", "GB", 2e12),
                        ("3", "evil", 3e12)):
            self.assertEqual(T.space_target(t, u), (int(n), ""))
        self.assertEqual(T.space_target(" "), (None, ""))
        for t in ("-2", "two", "2\n3", "1e9", "0", "0.1 GB", "1001 TB", "<b>", "9999999", "²"):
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
        for name, _sure, _job in S.SPACE_WORDS.values():
            self.assertIn(name, w)
        self.assertEqual(list(S.SPACE_WORDS), list(T.SPACE_STEPS))
        self.assertIn("Up to 222 GB could come back.", w)
        self.assertIn("no play since 2024-01-01", w)
        self.assertNotIn("never watched", w)

    def test_a_target_met_at_once_later_and_not_at_all(self):
        self.assertIn("The first way reaches 90 GB.", words(self.page({"need": "90", "unit": "GB"})))
        w = words(self.page({"need": "200 GB"}))
        self.assertIn("The first 5 ways together reach 200 GB.", w)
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
            for name, _s, _j in S.SPACE_WORDS.values():
                cell = h.split(f"<b>{S._e(name)}</b>", 1)[1].split("</td>", 1)[0]
                self.assertGreater(len(words(cell).strip()), 20, name)
            self.assertNotIn("<b>odd", h)
        self.assertIn("can't say yet", words(self.page(watch={"at": iso(1), "uhd_unplayed": {"why": "w", "titles": []}})).lower())

    def test_the_list_pages_and_keeps_the_target(self):
        ts = [{"lib": "films-4k", "item": n, "hd": "films", "hd_item": 500 + n, "title": f"<b>T{n}", "files": [[n, GB]]} for n in range(10, 40)]
        w = {"at": iso(1), "uhd_unplayed": {"why": "", "since": "2024-01-01", "titles": ts, "kept": {"played": 4, "episodes": 1}}}
        h = self.page({"need": "2"}, watch=w, files=None)
        self.assertEqual(h.count("no play since 2024-01-01</div>"), 25)
        self.assertIn("need=2&amp;unit=TB&amp;page=2#uhd", h)
        self.assertNotIn("<b>T1", h)
        self.assertIn("left out: 4 played, 1 where the HD copy may lack an episode", h)
        self.assertEqual(self.page({"page": "2"}, watch=w, files=None).count("no play since 2024-01-01</div>"), 5)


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
