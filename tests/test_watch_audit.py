"""watch-audit: Keep/Efficient and transcoded-4K suggestions from Tautulli watch history. Read-only, offline: Tautulli
is a patched urlopen, the arrs are MemArr fakes from the review fixture.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, re, shutil, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

KEY = "wa-secret-key-123456"
DAY = 86400


class Resp:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.body).encode()


def movie(title, year, days_ago, decision="direct play", watched=1):
    return {"media_type": "movie", "title": title, "year": year, "date": int(time.time() - days_ago * DAY),
            "transcode_decision": decision, "watched_status": watched}


def episode(show, season, ep, days_ago, decision="direct play", watched=1):
    return {"media_type": "episode", "grandparent_title": show, "parent_media_index": season, "media_index": ep,
            "title": f"Episode {ep}", "date": int(time.time() - days_ago * DAY), "transcode_decision": decision,
            "watched_status": watched}


def history():
    rows = [movie("Hacksaw Ridge", 2016, d) for d in (5, 40, 90)]                 # rewatched: Keep
    rows += [movie("Fast Five", 2011, 900)]                                        # watched long ago: Efficient
    rows += [movie("Dune", 2021, 10, "transcode"), movie("Dune", 2021, 20, "copy")]  # 4K, no 1080p copy
    rows += [movie("Fast Five", 2011, 950, "transcode")]                           # 4K too, but radarr has it
    rows += [movie("Direct Only", 2019, 3)]                                        # 4K, played without transcoding
    rows += [movie("Archive Fave", 2001, d) for d in (1, 2, 3, 4)]                 # protected library
    for d in (3, 30, 60, 300):                                                     # Keep profile: not re-suggested
        rows += [episode("Silo", 1, 1, d), episode("Silo", 1, 2, d)]
    for d in (3, 30, 60):                                                          # overlay Keep: not re-suggested
        rows += [episode("Example Keep Show", 1, 1, d), episode("Example Keep Show", 1, 2, d)]
    for d in (5, 50, 100):                                                         # 6 plays over 2 episodes: Keep
        rows += [episode("Loved Show", 1, 1, d), episode("Loved Show", 1, 2, d)]
    rows += [episode("Loved Show", 1, 3, 7, watched=0.5)]                          # a partial play counts for nothing
    rows += [{"media_type": "track", "title": "A Song", "date": int(time.time())}]
    return rows


class Base(RV.Base):
    def setUp(self):
        super().setUp()
        with open(I.CONFIG) as fh:
            conf = json.load(fh)
        conf["tautulli"] = {"url": "http://tautulli:8181", "api_key_env": "TAUTULLI_API_KEY"}
        conf.update(self.extra_conf())
        self.conf_path = os.path.join(self.tmp, "instances.json")
        I.wjson(self.conf_path, conf)
        self.model = T.Model(config_path=self.conf_path, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        # radarr: ids for the 4K match; Hacksaw Ridge's runtime makes it 5.4 GB/h (Lossless, watched: not Efficient)
        for mv, tmdb in zip(self.radarr.items, (51497, 324786, 12345)):
            mv["tmdbId"] = tmdb
        # sonarr: Silo in Keep, Big Show unwatched and large, Loved Show rewatched
        self.add_keep_profile()
        silo = next(s for s in self.sonarr.items if s["title"] == "Silo")
        silo.update(qualityProfileId=3, tvdbId=403245)
        self.sonarr.items += [
            {"id": 4, "title": "Big Show", "year": 2010, "qualityProfileId": 1, "monitored": True, "runtime": 60,
             "tvdbId": 400, "seasons": []},
            {"id": 5, "title": "Loved Show", "year": 2015, "qualityProfileId": 1, "monitored": True, "runtime": 30,
             "tvdbId": 500, "seasons": []}]
        for i, (sid, size, rt) in enumerate(((3, 9e9, "0:50:00"), (3, 9e9, "0:50:00"), (4, 7e9, "1:00:00"),
                                             (4, 7e9, "1:00:00"), (5, 0.5e9, "0:30:00"), (5, 0.5e9, "0:30:00"))):
            self.sonarr.files.append({"id": 300 + i, "seriesId": sid, "seasonNumber": 1, "size": size,
                                      "releaseGroup": "LEGACY264", "mediaInfo": I.mi("x264", "AC3", rt)})
        # the protected archive library: a huge unwatched movie and a rewatched one; neither may be suggested
        self.disney.items = [{"id": 1, "title": "Archive Giant", "year": 1999, "qualityProfileId": 1, "runtime": 120,
                              "tmdbId": 900},
                             {"id": 2, "title": "Archive Fave", "year": 2001, "qualityProfileId": 1, "runtime": 100,
                              "tmdbId": 901}]
        self.disney.files = [{"id": 1, "movieId": 1, "size": 60e9, "mediaInfo": I.mi("x264", "DTS", "2:00:00")},
                             {"id": 2, "movieId": 2, "size": 20e9, "mediaInfo": I.mi("x264", "DTS", "1:40:00")}]
        # the 4K library (protected in the config): only read
        self.uhd = T.MemArr("radarr", [], [{"id": 1, "name": "2160p", "formatItems": []}], [], version="6.4.4", items=[
            {"id": 1, "title": "Dune", "year": 2021, "qualityProfileId": 1, "runtime": 155, "tmdbId": 438631},
            {"id": 2, "title": "Fast Five", "year": 2011, "qualityProfileId": 1, "runtime": 130, "tmdbId": 51497},
            {"id": 3, "title": "Direct Only", "year": 2019, "qualityProfileId": 1, "runtime": 100, "tmdbId": 777}],
            files=[{"id": 1, "movieId": 1, "size": 70e9}, {"id": 2, "movieId": 2, "size": 50e9},
                   {"id": 3, "movieId": 3, "size": 40e9}])
        self.clients["radarr-4k"] = (self.uhd, "radarr", "6.4.4")
        self.urls = []
        self.pages = [{"response": {"result": "success", "data": {"recordsFiltered": 0, "data": history()}}}]

    def extra_conf(self):
        return {}

    def fake_open(self, url, timeout=None):
        self.urls.append(url)
        return Resp(self.pages[0])

    def audit(self, **kw):
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": KEY}), \
                mock.patch.object(T._SIDE_OPENER, "open", self.fake_open):
            rc, out = self.run_cmd(T.cmd_watch_audit, **dict({"show": 25}, **kw))
        rep = None
        p = os.path.join(self.model.state_dir, "watch-audit.json")
        if os.path.exists(p):
            with open(p) as fh:
                rep = json.load(fh)
        return rc, out, rep

    def by_kind(self, rep):
        out = {}
        for r in rep["rows"]:
            out.setdefault(r["kind"], []).append((r["instance"], r["title"]))
        return out


class ByName(Base):
    def test_tautulli_alone_says_that_ideas_go_by_name(self):
        _rc, out, rep = self.audit()
        self.assertTrue(all(r["by_name"] for r in rep["rows"] if r["kind"] == "efficient"))
        self.assertFalse([r for r in rep["rows"] if r["kind"] != "efficient" and r.get("by_name")])
        self.assertIn("connect Plex", rep["by_name"])
        self.assertIn("note: titles are called unwatched by their name only. Tautulli's plays can't be matched", out)

    def test_with_the_ids_nothing_is_said(self):
        ids = {("radarr", 51497): [{"srv": "plex", "rk": "9", "last": None, "played": False, "added": 5.0}]}
        with mock.patch.object(T, "server_plays", lambda _m: {"titles": ids, "servers": ["plex"], "why": "", "names": ""}):
            _rc, out, rep = self.audit()
        self.assertEqual(([r["title"] for r in rep["rows"] if r["kind"] == "efficient"], rep["by_name"]), (["Fast Five"], ""))
        self.assertFalse([r for r in rep["rows"] if r.get("by_name")])
        self.assertNotIn("by their name only", out)


class SmallestFiles(Base):
    def test_no_space_figure_for_a_library_that_ranks_small_files_first(self):
        """1.2.5: its own profile asks for a compact file already, so "GB back as Efficient" would be wrong there"""
        self.model.c["instances"]["radarr"]["score_overrides"] = {"compact": 5200, "qxr": 3200}
        k = self.by_kind(self.audit()[2])
        self.assertEqual(k["efficient"], [("sonarr", "Big Show")])


class Suggestions(Base):
    def test_efficient_keep_and_transcoded_4k(self):
        rc, out, rep = self.audit()
        self.assertEqual(rc, 1, out)
        k = self.by_kind(rep)
        self.assertEqual(k["efficient"], [("radarr", "Fast Five"), ("sonarr", "Big Show")])   # biggest first
        self.assertEqual(sorted(k["keep"]), [("radarr", "Hacksaw Ridge"), ("sonarr", "Loved Show")])
        self.assertEqual(k["transcoded_4k"], [("radarr-4k", "Dune")])
        ff = next(r for r in rep["rows"] if r["title"] == "Fast Five")
        self.assertAlmostEqual(ff["gb_reclaimable"], 14 - (100 / 60) * 1.5, places=1)
        self.assertEqual(ff["last_watched"], time.strftime("%Y-%m-%d", time.gmtime(time.time() - 900 * DAY)))
        self.assertEqual((ff["profile"], ff["tmdbId"], ff["id"], ff["year"]), ("1080p", 51497, 1, 2011))
        self.assertFalse(ff["stageable"])                  # radarr's variants are Lossless only
        big = next(r for r in rep["rows"] if r["title"] == "Big Show")
        self.assertEqual((big["gb"], big["gb_reclaimable"], big["last_watched"], big["plays"]), (14.0, 11.0, None, 0))
        self.assertTrue(big["stageable"])
        self.assertEqual(big["tvdbId"], 400)
        loved = next(r for r in rep["rows"] if r["title"] == "Loved Show")
        self.assertEqual(loved["plays"], 3)                # 6 finished plays over 2 episodes; the partial one is out
        dune = next(r for r in rep["rows"] if r["title"] == "Dune")
        self.assertEqual((dune["transcodes"], dune["gb"], dune["suggest_in"]), (1, 70.0, ["radarr"]))
        for r in rep["rows"]:
            self.assertTrue({"kind", "instance", "app", "id", "title", "year", "tmdbId", "tvdbId", "gb",
                             "gb_reclaimable", "last_watched", "plays", "transcodes", "profile"} <= set(r))
        self.assertEqual(rep["totals"]["gb_reclaimable"], round(11.0 + ff["gb_reclaimable"], 1))
        self.assertIn("WATCH AUDIT: 2 Efficient", out)
        self.assertIn("Big Show (2010)", out)
        # nothing was written anywhere
        for mem in (self.radarr, self.sonarr, self.disney, self.uhd):
            self.assertEqual(mem.writes, [])
        self.assertIn("grouping=1", self.urls[0])

    def test_a_4k_title_with_only_its_sound_converted_is_left_out(self):
        """1.3.0 (F12-5)"""
        rows = [dict(movie("Dune", 2021, d, "transcode"), row_id=100 + d) for d in (1, 2)]
        self.pages[0]["response"]["data"]["data"] = rows
        said, asked = {}, []

        def fake(url, timeout=None):
            if "cmd=get_stream_data" not in url:
                return Resp(self.pages[0])
            i = int(re.search(r"row_id=(\d+)", url).group(1))
            asked.append(i)
            if said.get(i) == "down":
                raise OSError("no route " + KEY)
            return Resp({"response": {"result": "success", "data": {"stream_video_decision": said.get(i, "")}}})
        self.fake_open = fake

        def dune():
            asked.clear()
            _rc, out, rep = self.audit()
            self.assertNotIn(KEY, out)
            self.assertFalse([r for r in rep["rows"] if "tr" in r])
            return [r["picture"] for r in rep["rows"] if r["title"] == "Dune"]
        self.assertEqual(dune(), [None])                                # Tautulli doesn't say: still listed
        said.update({101: "copy", 102: "down"})
        self.assertEqual(dune(), [None])
        said[102] = "direct play"
        self.assertEqual((dune(), asked), ([], [102]))                  # 101's answer was kept
        self.assertEqual((dune(), asked), ([], []))
        os.remove(os.path.join(self.model.state_dir, T.PICTURE_CACHE))
        said[102] = "transcode"
        self.assertEqual(dune(), [True])

    def test_a_title_that_any_keep_entry_names_is_not_suggested(self):
        """1.2.10: Standard first in a hand-edited file, Keep second"""
        self.assertIn(("sonarr", "Big Show"), self.by_kind(self.audit()[2])["efficient"])
        self.model.o.setdefault("instances", {})["sonarr"] = {"variants": {
            "Standard": [{"title": "Big Show", "tvdbId": 400}], "Keep": [{"title": "Big Show"}]}}
        self.assertNotIn(("sonarr", "Big Show"), self.by_kind(self.audit()[2]).get("efficient", []))

    def test_a_file_efficient_would_not_replace_frees_nothing(self):
        """WHO-SMALL-2: Efficient stops at Tier 7's score, so a big file already there stays"""
        prof = next(p for p in self.sonarr.profiles if p["id"] == 1)
        q = {"id": 3, "name": "WEBDL-1080p", "resolution": 1080}
        prof.update(cutoff=3, items=[{"quality": q, "items": [], "allowed": True}])
        big = [f for f in self.sonarr.files if f["seriesId"] == 4]
        for f in big:
            f.update(customFormatScore=3800, customFormats=[], quality={"quality": q})
        self.assertNotIn(("sonarr", "Big Show"), self.by_kind(self.audit()[2]).get("efficient", []))
        # one episode below the stop: only its space counts
        big[0]["customFormatScore"] = 1000
        row = next(r for r in self.audit()[2]["rows"] if r["title"] == "Big Show")
        self.assertEqual((row["gb"], row["gb_reclaimable"]), (14.0, 5.5))
        # a compact encode scores low today and settles on Efficient
        prof["formatItems"] = [{"format": 9, "name": "x265 Tier 8 compact (Edge2020, Vyndros)", "score": 600}]
        big[0].update(customFormatScore=600, customFormats=[{"id": 9, "name": prof["formatItems"][0]["name"]}])
        self.assertNotIn(("sonarr", "Big Show"), self.by_kind(self.audit()[2]).get("efficient", []))

    def test_a_title_added_last_week_is_not_unwatched_for_years(self):
        # no watch history and added 7 days ago is "new", not "not watched in 730 days"
        big = next(s for s in self.sonarr.items if s["title"] == "Big Show")
        big["added"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 7 * DAY))
        _, _, rep = self.audit()
        self.assertNotIn(("sonarr", "Big Show"), self.by_kind(rep).get("efficient", []))
        big["added"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 1000 * DAY))
        _, _, rep = self.audit()
        self.assertIn(("sonarr", "Big Show"), self.by_kind(rep)["efficient"])

    def test_no_unwatched_ideas_while_the_history_is_younger(self):
        # the oldest play is 100 days old: "not watched in 730 days" can't be known
        next(s for s in self.sonarr.items if s["title"] == "Big Show")["added"] = "2015-01-01T00:00:00Z"
        for rows in ([movie("Hacksaw Ridge", 2016, 100)], []):
            shutil.rmtree(self.model.state_dir, ignore_errors=True)
            self.model.c["watch_audit"] = {"variant_rules": [
                {"name": "old", "when": {"unwatched_days": 700}, "stage": "efficient"},
                {"name": "short", "when": {"unwatched_days": 60, "min_gbh": 4}, "stage": "efficient"}]}
            self.pages[0] = {"response": {"result": "success", "data": {"recordsFiltered": 0, "data": rows}}}
            _, out, rep = self.audit()
            self.assertNotIn("efficient", self.by_kind(rep))
            self.assertEqual({r["rule"] for r in rep["rows"] if r["kind"] == "rule"}, {"short"} if rows else set())
            self.assertIn("watch history starts", " ".join(rep["skipped"]))
            self.assertIn("Efficient ideas", out)

    def test_no_efficient_idea_for_a_file_efficient_keeps(self):
        # at Efficient's own upgrade-until score nothing would replace the file
        self.sonarr.profiles = [p for p in self.sonarr.profiles if T.variant_of(p["name"]) != "Efficient"]
        self.sonarr.profiles.append({
            "id": 9, "name": "1080p" + T.SEP + "Efficient", "cutoffFormatScore": 2200, "cutoff": 7, "upgradeAllowed": True,
            "items": [{"quality": {"id": 7, "name": "Bluray-1080p"}, "allowed": True}],
            "formatItems": [{"format": 1, "name": "Good", "score": 2500}, {"format": 2, "name": "Low", "score": 100}]})
        for name, listed in (("Good", False), ("Low", True)):
            for f in self.sonarr.files:
                if f["seriesId"] == 4:
                    f.update(customFormats=[{"id": 1, "name": name}], quality={"quality": {"id": 7}})
            _, _, rep = self.audit()
            self.assertEqual(("sonarr", "Big Show") in self.by_kind(rep)["efficient"], listed, name)

    def test_non_latin_titles_get_their_own_keys(self):
        self.assertNotEqual(T._watch_key("show", "무빙"), T._watch_key("show", "鬼滅の刃"))
        self.assertIsNone(T._watch_key("show", "!!!"))
        self.assertEqual(T._watch_key("show", "The Office"), T._watch_key("show", "office"))

    def test_keep_titles_are_not_suggested_for_keep(self):
        _, _, rep = self.audit()
        titles = {r["title"] for r in rep["rows"] if r["kind"] == "keep"}
        self.assertNotIn("Silo", titles)                   # in the Keep profile
        self.assertNotIn("Example Keep Show", titles)      # in overlay.json's Keep list
        self.assertFalse([r for r in rep["rows"] if r["title"] in ("Silo", "Example Keep Show")])

    def test_protected_instances_are_skipped(self):
        rc, out, rep = self.audit()
        self.assertFalse([r for r in rep["rows"] if r["instance"] == "radarr-archive"])
        self.assertFalse([r for r in rep["rows"] if r["title"] in ("Archive Giant", "Archive Fave")])
        self.assertTrue(any(s.startswith("radarr-archive: protect") for s in rep["skipped"]), rep["skipped"])
        # the protected 4K library gets no Efficient/Keep rows of its own, only the 1080p-copy suggestion
        self.assertEqual({r["kind"] for r in rep["rows"] if r["instance"] == "radarr-4k"}, {"transcoded_4k"})

    def test_1080p_copy_under_another_entry_is_a_copy(self):
        # 1.0.9 item 8: the 1080p library holds Dune's file in the folder "Dune (2021)" under another movie's entry
        # (another TMDb id): that is a 1080p copy, so no "add a 1080p copy" suggestion
        self.uhd.items[0]["path"] = "/movies4k/Dune (2021)"
        self.radarr.items.append({"id": 77, "title": "Dune: The Sister", "year": 2021, "qualityProfileId": 1,
                                  "tmdbId": 99999, "path": "/movies/Dune (2021)"})
        self.radarr.files.append({"id": 777, "movieId": 77, "size": 8e9})
        _, _, rep = self.audit()
        self.assertNotIn(("radarr-4k", "Dune"), self.by_kind(rep).get("transcoded_4k", []))
        # the same entry with no file is no copy: the suggestion stays
        self.radarr.files.pop()
        _, _, rep = self.audit()
        self.assertIn(("radarr-4k", "Dune"), self.by_kind(rep).get("transcoded_4k", []))

    def test_no_1080p_tiered_library_no_4k_rows(self):
        self.clients.pop("radarr")
        _, _, rep = self.audit(only=None)
        self.assertFalse([r for r in rep["rows"] if r["kind"] == "transcoded_4k"])

    def test_nothing_to_suggest_exits_0(self):
        self.pages[0] = {"response": {"result": "success", "data": {"recordsFiltered": 0, "data": [
            movie("Fast Five", 2011, 1), episode("Big Show", 1, 1, 2)]}}}
        self.radarr.items = [m for m in self.radarr.items if m["title"] == "Fast Five"]
        self.sonarr.items = [s for s in self.sonarr.items if s["title"] == "Big Show"]
        self.clients.pop("radarr-4k")
        rc, out, rep = self.audit()
        self.assertEqual(rc, 0, out)
        self.assertEqual(rep["rows"], [])


class Privacy(Base):
    def test_cache_holds_hashed_keys_only(self):
        self.audit()
        p = os.path.join(self.model.state_dir, "tautulli-watch-stats.json")
        with open(p) as fh:
            text = fh.read()
        cache = json.loads(text)
        self.assertTrue(cache["stats"])
        for k, v in cache["stats"].items():
            self.assertRegex(k, r"^[0-9a-f]{16}$")
            self.assertEqual(set(v), {"last", "plays", "transcodes"})
        for t in ("Hacksaw", "Silo", "Loved", "Dune", "Episode", "Song", KEY):
            self.assertNotIn(t, text)
        # a second run inside the 6 h window reads the cache: no second Tautulli call
        n = len(self.urls)
        self.audit()
        self.assertEqual(len(self.urls), n)
        # every cache file in the state folder: no titles from the history
        for root, _, files in os.walk(self.model.state_dir):
            for f in files:
                if f.startswith("tautulli"):
                    with open(os.path.join(root, f)) as fh:
                        self.assertNotIn("Archive Fave", fh.read())

    def test_key_never_in_output(self):
        rc, out, rep = self.audit()
        self.assertNotIn(KEY, out)
        self.assertNotIn(KEY, json.dumps(rep))
        self.assertIn("apikey=" + KEY, self.urls[0])           # it is only sent to Tautulli
        os.remove(os.path.join(self.model.state_dir, "tautulli-watch-stats.json"))
        self.pages[0] = {"response": {"result": "error", "message": f"Invalid apikey {KEY}", "data": {}}}
        os.remove(os.path.join(self.model.state_dir, "watch-audit.json"))
        rc, out, rep = self.audit()
        self.assertEqual(rc, 2, out)
        self.assertIn("Invalid apikey", out)
        self.assertNotIn(KEY, out)
        self.assertIsNone(rep)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "tautulli-watch-stats.json")))

    def test_missing_key_variable(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(T._SIDE_OPENER, "open", self.fake_open):
            rc, out = self.run_cmd(T.cmd_watch_audit, show=25)
        self.assertEqual(rc, 2)
        self.assertIn("TAUTULLI_API_KEY", out)
        self.assertEqual(self.urls, [])


class NoTautulli(RV.Base):
    def test_says_what_to_configure(self):
        rc, out = self.run_cmd(T.cmd_watch_audit, show=25)
        self.assertEqual(rc, 0)                                     # not set up: nothing to do (the job stays green)
        self.assertIn("tautulli block", out)
        self.assertIn("TAUTULLI_API_KEY", out)


class Settings(Base):
    def extra_conf(self):
        return {"watch_audit": {"rewatch_plays": 2, "min_gbh": 6, "_why": "notes are fine"}}

    def test_overrides_are_used(self):
        _, _, rep = self.audit()
        k = self.by_kind(rep)
        self.assertEqual(k["efficient"], [("radarr", "Fast Five"), ("sonarr", "Big Show")])  # 7 and 8.4 GB/h > 6
        self.assertEqual(rep["settings"]["rewatch_plays"], 2)
        self.assertEqual(rep["settings"]["unwatched_days"], 730)

    def test_bad_blocks_stop_the_run(self):
        with open(self.conf_path) as fh:
            base = json.load(fh)
        for bad in ({"unwatched": 10}, {"min_gbh": "4"}, {"rewatch_plays": True}, {"efficient_gbh": 0}, [1]):
            c = copy.deepcopy(base)
            c["watch_audit"] = bad
            p = os.path.join(self.tmp, "bad.json")
            I.wjson(p, c)
            with self.assertRaises(T.Abort, msg=bad) as cm:
                T.Model(config_path=p, overlay_path=self.overlay)
            self.assertIn("watch_audit", str(cm.exception))


class Stats(unittest.TestCase):
    def test_counts(self):
        rows = [episode("Show", 1, 1, 1, "transcode"), episode("Show", 1, 1, 2, "copy"),
                episode("Show", 1, 2, 3, "Direct Play"), episode("Show", 1, 3, 4, watched=0),
                movie("Film", 2000, 1), movie("Film", 2000, 2, watched=0.5),
                dict(movie("Old Row", 1990, 5), watched_status=None, percent_complete=90),
                dict(movie("Short", 1991, 5), watched_status=None, percent_complete=10)]
        page = {"response": {"result": "success", "data": {"recordsFiltered": len(rows), "data": rows}}}
        seen = []

        def fake(url, timeout=None):
            seen.append(url)
            return Resp(page)
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": KEY}), \
                mock.patch.object(T._SIDE_OPENER, "open", fake):
            st = T.tautulli_watch_stats({"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY"}, 730)
            old = T.tautulli_history({"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY"})
        show = st[T._watch_key("show", "Show")]
        self.assertEqual((show["plays"], show["transcodes"]), (1, 1))       # 3 finished plays / 2 episodes
        film = st[T._watch_key("movie", "Film", 2000)]
        self.assertEqual((film["plays"], film["transcodes"]), (1, 0))
        self.assertEqual(st[T._watch_key("movie", "Old Row", 1990)]["plays"], 1)
        self.assertEqual(st[T._watch_key("movie", "Short", 1991)]["plays"], 0)
        self.assertIn("grouping=1", seen[0])
        self.assertNotIn("grouping", seen[1])                              # the sweep's read is unchanged
        self.assertEqual(set(old), set(st))
        self.assertTrue(all(re.match(r"^[0-9a-f]{16}$", k) for k in st))


class Partial(unittest.TestCase):
    """what Tautulli leaves out is never "no plays\""""
    CONF = {"url": "http://t:8181", "api_key_env": "TAUTULLI_API_KEY"}

    def read(self, *pages):
        self.urls, left = [], list(pages)

        def fake(url, timeout=None):
            self.urls.append(url)
            return Resp({"response": {"result": "success", "data": left.pop(0)}})
        with mock.patch.dict(os.environ, {"TAUTULLI_API_KEY": KEY}), mock.patch.object(T._SIDE_OPENER, "open", fake):
            return T.tautulli_watch_stats(self.CONF, 730)

    def test_archived_users_and_libraries_are_asked_for(self):
        # Tautulli 2.19 answers without them unless include_archived=1
        self.read({"recordsFiltered": 1, "data": [movie("Film", 2000, 1)]})
        self.assertTrue(all("include_archived=1" in u for u in self.urls))

    def test_an_answer_without_its_list_raises(self):
        for d in ({}, {"recordsFiltered": 0}, {"data": None}, {"recordsFiltered": 5, "data": {}}):
            with self.assertRaises(RuntimeError, msg=d):
                self.read(d)

    def test_a_history_that_stops_short_raises(self):
        page = [movie("Film", 2000, 1)] * 1000
        with self.assertRaises(RuntimeError):
            self.read({"recordsFiltered": 1500, "data": page}, {"recordsFiltered": 1500, "data": []})

    def test_every_page_is_read_when_the_total_is_missing_or_the_pages_are_short(self):
        self.read({"data": [movie("Film", 2000, 1)] * 1000}, {"data": [movie("Late", 2001, 1)]})
        self.assertEqual(len(self.urls), 2)
        st = self.read({"recordsFiltered": 2, "data": [movie("Film", 2000, 1)]},
                       {"recordsFiltered": 2, "data": [movie("Late", 2001, 1)]})
        self.assertIn(T._watch_key("movie", "Late", 2001), st)


class ShowYear(unittest.TestCase):
    def test_sonarr_year_in_title_still_matches(self):
        # live: Sonarr "Show (2018)", Plex/Tautulli "Show": the show read as never watched
        st = {T._watch_key("show", "Show"): {"last": 5, "plays": 1, "transcodes": 0}}
        self.assertEqual(T._watch_lookup(st, "sonarr", "Show (2018)", 2018)["last"], 5)
        exact = {T._watch_key("show", "Doctor Who (2005)"): {"last": 9, "plays": 1, "transcodes": 0},
                 T._watch_key("show", "Doctor Who"): {"last": 1, "plays": 1, "transcodes": 0}}
        self.assertEqual(T._watch_lookup(exact, "sonarr", "Doctor Who (2005)", 2005)["last"], 9)   # exact first
        rows = T.watch_order([{"app": "sonarr", "title": "Show (2018)"}, {"app": "sonarr", "title": "Other"}],
                             {T._watch_key("show", "Show"): time.time()})
        self.assertEqual(rows[0]["title"], "Show (2018)")


if __name__ == "__main__":
    unittest.main()
