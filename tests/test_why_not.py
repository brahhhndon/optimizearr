"""why-not --title: one title, why the sweep hasn't upgraded or fetched it. Read-only, and the same rules as
sweep_plan (item_targets and plan_skip are shared). Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_adversarial as RV  # noqa: E402

SW = {"skip_keep": True, "skip_specials": True}


class WhyNot(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["sweep"] = dict(SW)
        next(f for f in self.radarr.files if f["movieId"] == 1)["mediaInfo"]["audioCodec"] = "AC3"  # lossy sound: a lossless one waits for its Lossless copy (1.2.7)
        self.writes = []
        for mem in (self.radarr, self.sonarr, self.disney):
            for verb in ("post", "put", "delete"):
                setattr(mem, verb, lambda *a, _v=verb, **k: self.writes.append((_v, a)))

    def tearDown(self):
        self.assertEqual(self.writes, [], "why-not must not write")
        super().tearDown()

    def ask(self, title, season=None, only=None):
        clients = {k: v for k, v in self.clients.items() if not only or k in only}
        return T.why_not(self.model, clients, title, season)

    def one(self, title, **kw):
        r = self.ask(title, **kw)
        self.assertEqual(len(r["titles"]), 1, r["titles"])
        return r["titles"][0]

    # ------------------------------------------------------------ matching
    def test_match_exact_first_then_contains_and_year(self):
        items = [{"title": "Alien", "year": 1979}, {"title": "Aliens", "year": 1986},
                 {"title": "Alien: Romulus", "year": 2024}]
        self.assertEqual([x["title"] for x in T.match_titles(items, "alien")], ["Alien"])
        self.assertEqual([x["title"] for x in T.match_titles(items, "ALIEN (1986)")], ["Aliens"])  # contains, that year
        self.assertEqual([x["title"] for x in T.match_titles(items, "Aliens (1986)")], ["Aliens"])
        self.assertEqual([x["title"] for x in T.match_titles(items, "romulus")], ["Alien: Romulus"])
        self.assertEqual(T.match_titles(items, "  ()  "), [])

    def test_too_many_matches_stops(self):
        old = T.WHY_NOT_MAX
        T.WHY_NOT_MAX = 2
        try:
            with self.assertRaises(T.Abort) as cm:
                self.ask("e")
        finally:
            T.WHY_NOT_MAX = old
        self.assertIn("add the year", str(cm.exception))

    def test_it_says_whether_this_tool_sets_where_upgrades_stop(self):
        """1.2.10: the page links to that score. Not for a profile that never upgrades (a Keep copy), nor in another kind of library"""
        self.assertIs(self.one("Fast Five")["stop_ours"], True)
        for p in self.radarr.profiles:
            p["upgradeAllowed"] = False
        self.assertIs(self.one("Fast Five")["stop_ours"], False)

    def test_no_match(self):
        rc, out = self.run_cmd(T.cmd_why_not, title="Nothing Like This", season=None, json=False)
        self.assertEqual(rc, 1)
        self.assertIn("no movie or series matches", out)

    # ------------------------------------------------------------ verdicts
    def test_x264_movie_is_due(self):
        t = self.one("Fast Five")
        self.assertEqual([x["lane"] for x in t["targets"]], ["x264"])
        self.assertIn("due in the x264 lane", t["verdict"])

    def test_each_search_says_how_it_ended(self):
        """1.2.4 (I4-1): the result row beside the history's own, in the answer and on the command line"""
        ats = [time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - d * 86400)) for d in (30, 20, 10)]
        with open(T.state_path(self.model, "sweep-history.jsonl"), "w") as fh:
            fh.writelines(json.dumps({"at": a, "instance": "radarr", "id": 1, "season": "", "result": "searched",
                                      "release": None}) + "\n" for a in ats)
        with open(T.state_path(self.model, T.RESULTS_FILE), "w") as fh:
            fh.writelines(json.dumps({"at": a, "instance": n, "id": 1, "season": "", "result": r, "release": "Rel-GRP"}) + "\n"
                          for a, n, r in ((ats[1], "radarr", "coming"), (ats[2], "disney", "better"), (ats[1], "radarr", "lost")))
        h = self.one("Fast Five")["targets"][0]["history"]
        old = {"result": "searched", "release": None}
        self.assertEqual(h, [dict(old, at=ats[0]), dict(old, at=ats[1], ended={"result": "lost", "release": "Rel-GRP"}),
                             dict(old, at=ats[2])])
        out = self.run_cmd(T.cmd_why_not, title="Fast Five", season=None, json=False)[1]
        self.assertIn(f"{ats[1][:10]} searched, ended: lost: Rel-GRP\n", out)
        self.assertIn(f"{ats[2][:10]} searched\n", out)

    def test_a_profile_on_its_way_out_is_the_reason(self):
        """1.2.11 (L6-8): the title page and Why not? name the library's delete_profiles, for a movie and for a show"""
        for lib, app, title in (("radarr", self.radarr, "Fast Five"), ("sonarr", self.sonarr, "Example Keep Show")):
            it = next(x for x in app.items if x["title"] == title)
            it["monitored"] = True
            name = next(p["name"] for p in app.profiles if p["id"] == it["qualityProfileId"])
            why = f"its profile '{name}' is in the library's delete_profiles"
            self.assertNotIn(why, json.dumps(self.one(title, only=[lib]), ensure_ascii=False))
            self.model.c["instances"][lib]["delete_profiles"] = [name]
            t = self.one(title, only=[lib])
            self.assertEqual(t["targets"], [], title)
            self.assertIn(why, json.dumps(t, ensure_ascii=False))

    def test_a_missing_title_in_a_profile_on_its_way_out(self):
        """1.2.11 (L6-8): the Missing and Cutoff Unmet part of Why not? has the reason of its own accord"""
        self.radarr.items.append({"id": 9, "title": "Coming Soon", "year": 2020, "qualityProfileId": 1, "monitored": True,
                                  "isAvailable": True})
        self.sonarr.episodes = [{"id": 501, "seriesId": 3, "seasonNumber": 1, "monitored": True, "hasFile": False,
                                 "airDateUtc": "2024-01-01T00:00:00Z"}]
        for lib, app, title in (("radarr", self.radarr, "Coming Soon"), ("sonarr", self.sonarr, "Silo")):
            it = next(x for x in app.items if x["title"] == title)
            name = next(p["name"] for p in app.profiles if p["id"] == it["qualityProfileId"])
            self.assertIn("missing", [x["lane"] for x in self.one(title, only=[lib])["targets"]])
            self.model.c["instances"][lib]["delete_profiles"] = [name]
            self.assertEqual(self.one(title, only=[lib])["targets"], [], title)

    def test_recently_searched_and_snoozed(self):
        T.write_json_atomic(T.state_path(self.model, "sweep-state.json"), {"radarr:1:": time.time() - 86400})
        self.assertIn("searched in the last 30 days", self.one("Fast Five")["verdict"])
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"),
                            {"_data_sha": self.model.tool_info().get("data_sha"),
                             "radarr:1:": {"lane": "x264", "streak": 4, "next": time.time() + 5 * 86400}})
        t = self.one("Fast Five")
        self.assertIn("resting until", t["verdict"])
        self.assertEqual(t["targets"][0]["streak"], 4)

    def test_state_file_is_not_converted_or_moved(self):
        p = T.state_path(self.model, "sweep-state.json")
        T.write_json_atomic(p, ["radarr:1:"])                      # the old shape load_sweep_state would convert
        self.one("Fast Five")
        with open(p) as fh:
            self.assertEqual(fh.read().strip(), '["radarr:1:"]')

    def test_recent_grab_and_queue(self):
        self.radarr.history = [{"eventType": "grabbed", "date": F.utc(), "movieId": 1}]
        self.assertIn("grabbed in the last 3 days", self.one("Fast Five")["verdict"])
        self.radarr.queue = [{"movieId": 1, "title": "Fast.Five.2011.1080p.x265-Group"}]
        self.assertEqual(self.one("Fast Five")["verdict"], "downloading now (in Radarr/Sonarr's queue)")

    def test_x265_under_min_gain_says_so(self):
        R = T.Builder(self.model, "radarr").build()
        tiers = set(R["tier_cf"].values())
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                if fi["name"] in tiers:
                    fi["score"] = max(fi.get("score") or 0, 5200)
        next(f for f in self.radarr.files if f["movieId"] == 2)["customFormatScore"] = 5000
        t = self.one("Hacksaw Ridge")
        self.assertFalse(t["targets"])
        self.assertIn("cf_score_min_gain", t["verdict"])
        next(f for f in self.radarr.files if f["movieId"] == 2)["customFormatScore"] = 600
        self.assertEqual([x["lane"] for x in self.one("Hacksaw Ridge")["targets"]], ["cf_score"])

    def test_keep_and_no_upgrades(self):
        self.add_keep_profile()
        show = next(s for s in self.sonarr.items if s["title"] == "Example Keep Show")
        show["qualityProfileId"] = 3
        self.assertIn("Keep variant", self.one("Example Keep Show")["verdict"])
        self.model.c["sweep"]["skip_keep"] = False
        self.assertIn("upgrades turned off", self.one("Example Keep Show")["verdict"])

    def test_missing_and_not_released(self):
        self.radarr.items.append({"id": 9, "title": "Coming Soon", "year": 2027, "qualityProfileId": 1,
                                  "monitored": True, "isAvailable": False, "minimumAvailability": "released"})
        t = self.one("Coming Soon")
        self.assertFalse(t["targets"])
        self.assertIn("not released yet", t["verdict"])
        self.radarr.items[-1]["isAvailable"] = True
        self.assertEqual([x["lane"] for x in self.one("Coming Soon")["targets"]], ["missing"])

    def test_the_overall_daily_limit_comes_with_each_target(self):
        for cap, want in ((7, 7), (0, None), (None, None)):
            self.model.c["sweep"]["max_searches_per_day"] = cap
            self.assertEqual([x["all_per_day"] for x in self.one("Fast Five")["targets"]], [want])

    def test_lane_off(self):
        self.model.c["sweep"]["lanes"] = {"x264": 0}
        t = self.one("Fast Five")
        self.assertFalse(t["targets"])
        self.assertIn("it would be in the x264 lane, which is off", t["verdict"])

    def test_unmonitored(self):
        next(m for m in self.radarr.items if m["id"] == 1)["monitored"] = False
        self.assertIn("not monitored", self.one("Fast Five")["verdict"])

    def test_protected_library(self):
        self.disney.items = [{"id": 5, "title": "Old Classic", "year": 1950, "qualityProfileId": 1, "monitored": True}]
        t = self.one("Old Classic")
        self.assertIn("protected library", t["verdict"])
        self.assertFalse(t["targets"])

    def test_series_seasons_and_season_filter(self):
        show = next(s for s in self.sonarr.items if s["title"] == "Example Sitcom")
        show["seasons"] = [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": False}]
        for i, sn in ((31, 1), (32, 2)):
            self.sonarr.files.append({"id": i, "seriesId": 2, "seasonNumber": sn, "size": 1e9,
                                      "releaseGroup": "LEGACY264", "mediaInfo": T_mi("x264")})
        t = self.one("Example Sitcom")
        self.assertEqual([(x["lane"], x["season"]) for x in t["targets"]], [("x264", 1)])
        self.assertTrue(any(n.startswith("season 2: not monitored") for n in t["notes"]), t["notes"])
        self.assertEqual(len(t["file"]), 2)
        t = self.one("Example Sitcom", season=2)
        self.assertFalse(t["targets"])
        self.assertIn("season 2: not monitored", t["verdict"])

    def test_sonarr_missing_and_unaired(self):
        self.sonarr.episodes = [
            {"id": 501, "seriesId": 3, "seasonNumber": 1, "monitored": True, "hasFile": False,
             "airDateUtc": "2024-01-01T00:00:00Z"},
            {"id": 502, "seriesId": 3, "seasonNumber": 1, "monitored": True, "hasFile": False,
             "airDateUtc": "2099-01-01T00:00:00Z"},
            {"id": 503, "seriesId": 3, "seasonNumber": 0, "monitored": True, "hasFile": False,
             "airDateUtc": "2024-01-01T00:00:00Z"}]
        t = self.one("Silo")
        miss = [x for x in t["targets"] if x["lane"] == "missing"]
        self.assertEqual([x["season"] for x in miss], [1])
        self.assertTrue(any("not aired yet" in n for n in t["notes"]))
        # 1.3.0 (F9-5): an episode still to come isn't the reason while there is another
        self.model.c["sweep"]["lanes"] = {"missing": 0}
        t = self.one("Silo")
        self.assertIn("not aired yet", t["notes"][-1])
        self.assertTrue(any("it would be in the missing lane, which is off" in n for n in t["notes"]))
        self.assertNotIn("not aired yet", t["verdict"])

    # ------------------------------------------------------------ same rules as the sweep
    def test_upgrade_lanes_match_sweep_plan(self):
        now_ts = time.time()
        meta = {"radarr:3:": {"lane": "x264", "streak": 3, "next": now_ts + 86400}}
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"),
                            dict(meta, _data_sha=self.model.tool_info().get("data_sha")))
        plan = T.sweep_plan(self.model, {k: v for k, v in self.clients.items()}, dict(SW), copy.deepcopy(meta), {},
                            set(), now_ts)
        want = sorted((r["instance"], r["id"], str(r["season"]), r["lane"], r["skip"][:12])
                      for lane in ("x264", "cf_score") for r in plan.get(lane, []))
        got = []
        for title in ("Fast Five", "Hacksaw Ridge", "Barbershop", "Example Keep Show", "Example Sitcom", "Silo"):
            for t in self.ask(title)["titles"]:
                got += [(t["instance"], t["id"], str(x["season"]), x["lane"], x["skip"][:12])
                        for x in t["targets"] if x["lane"] in ("x264", "cf_score")]
        self.assertEqual(sorted(got), want)
        self.assertTrue(want)

    # ------------------------------------------------------------ the printed report
    def test_report_shows_history_near_misses_and_plan_position(self):
        key = "radarr:1:"
        T.write_json_atomic(T.state_path(self.model, "near-misses.json"), {key: {
            "at": "2026-12-01T03:00:00", "reasons": [["Not an upgrade", 2]],
            "top": [{"title": "Fast.Five.2011.1080p.WEB.x265-Group", "score": 4000,
                     "rejections": ["Existing file on disk is of equal or higher preference"]}]}})
        T.log_sweep(self.model, {"instance": "radarr", "app": "radarr", "id": 1, "season": "", "title": "Fast Five",
                                 "lane": "x264", "result": "nothing", "release": None})
        plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW), {}, {})
        T.write_sweep_targets(self.model, plan)
        rc, out = self.run_cmd(T.cmd_why_not, title="fast five", season=None, json=False)
        self.assertEqual(rc, 0, out)
        for s in ("## radarr  Fast Five (2011)", "x264 lane", "nothing", "near misses",
                  "Existing file on disk", "number 2 of 2", "WHY NOT", "only reads"):
            self.assertIn(s, out)


def T_mi(codec):
    return {"videoCodec": codec, "audioCodec": "AC3", "runTime": "0:22:00"}


if __name__ == "__main__":
    unittest.main()
