"""Search lanes, snooze, preview/probe, near misses, quiet hours, recent-grab and
availability skips, the Prowlarr budget, the /indexerstatus 404 fallback, bonus-only upgrades, the tier-gap invariant,
and the search/load reports. Offline. Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_features as F  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

SW = {"skip_keep": True, "skip_specials": True}


def rel(title, score, approved=True, rejections=()):
    return {"title": title, "customFormatScore": score, "approved": approved, "guid": title, "indexerId": 1,
            "rejections": list(rejections)}


class FakeProwlarr:
    def __init__(self, indexers, day, hour=None, fail=False):
        self.indexers, self.day, self.hour, self.fail = indexers, day, hour or {}, fail
        self.calls = []

    def get(self, path):
        self.calls.append(path)
        if self.fail:
            raise OSError("connection refused")
        if path == "/indexer":
            return self.indexers
        if path.startswith("/indexerstats"):
            start = T._utc(path.split("=", 1)[1])
            hourly = (datetime.datetime.utcnow() - start).total_seconds() < 7200
            return {"indexers": self.hour if hourly else self.day}
        raise KeyError(path)


def pix(i, name, limit=None, unit=0):
    f = [{"name": "baseSettings.queryLimit", "value": limit}, {"name": "baseSettings.limitsUnit", "value": unit}]
    return {"id": i, "name": name, "enable": True, "fields": f}


class FailedGrab(RV.Base):
    """a grab whose download failed, with nothing imported from it, is an empty search"""

    def streak(self, *history):
        """a search of a title with one empty search behind it, and what its result row then says"""
        t = time.time() - 9 * 86400
        iso = lambda s: T.utc_from_ts(t + s).strftime("%Y-%m-%dT%H:%M:%SZ")     # noqa: E731
        cli = T.MemArr("radarr", history=[
            {"id": i, "movieId": 5, "eventType": e, "downloadId": d, "date": iso(60 + i), "sourceTitle": "A.x265-GRP",
             "data": {"releaseSource": "Search"}} for i, (e, d) in enumerate(history, 1)])
        real = cli.get
        cli.get = lambda p: {"id": 7, "name": "MoviesSearch", "status": "completed", "started": iso(1),
                             "ended": iso(120)} if p == "/command/7" else real(p)
        meta = {"radarr:5:": {"lane": "missing", "pending": t, "streak": 1}}
        r = {"instance": "radarr", "id": 5, "season": "", "title": "A", "lane": "missing", "score": None, "cmd": 7}
        os.makedirs(self.model.state_dir, exist_ok=True)
        for f in ("sweep-history.jsonl", T.RESULTS_FILE):
            open(os.path.join(self.model.state_dir, f), "w").close()
        with mock.patch.object(T, "utcnow", lambda: T.utc_from_ts(t)):
            T.log_search(self.model, r, "radarr", "searched")
        T.settle_results(self.model, {"radarr": (cli, "radarr", "6")}, daily=True)
        T.settle_snoozes(self.model, meta, {"snooze_after": 9})
        return meta["radarr:5:"]["streak"]

    def test_failed_and_nothing_came_in(self):
        self.assertEqual(self.streak(("grabbed", "A"), ("downloadFailed", "a")), 2)
        self.assertEqual(self.streak(("grabbed", "A")), 2)                      # 1.1.9: never came in these 9 days
        self.assertEqual(self.streak(("grabbed", "A"), ("downloadFailed", "A"), ("grabbed", "B"),
                                     ("downloadFolderImported", "B")), 0)
        self.assertEqual(self.streak(("grabbed", "A"), ("downloadFailed", "A"), ("downloadFolderImported", "A")), 0)


class Lanes(RV.Base):
    def test_defaults_and_overrides(self):
        self.assertEqual(T.sweep_lanes({}), T.SWEEP_LANES_DEFAULT)
        L = T.sweep_lanes({"lanes": {"missing": 0, "cutoff": 7, "_about": "x"}})
        self.assertEqual((L["missing"], L["cutoff"], L["x264"]), (0, 7, None))
        self.assertNotIn("_about", L)

    def test_every_title_gets_a_turn_before_a_second_one(self):
        t = time.time()
        rows = [{"instance": "radarr", "id": i, "season": "", "lane": "x264", "gbh": i} for i in range(1, 6)]
        state = {"radarr:1:": t - 40 * 86400, "radarr:2:": t - 90 * 86400, "radarr:5:": t - 80 * 86400}
        self.assertEqual([r["id"] for r in T.fair_order(T.rank_lane(rows, "x264"), state)], [3, 4, 2, 5, 1])

    def test_plan_one_lane_per_title_in_lane_order(self):
        self.radarr.wanted_cutoff_records = [{"id": 1, "title": "Fast Five", "qualityProfileId": 1}]
        self.radarr.wanted_missing_records = [
            {"id": 7, "title": "Soon", "isAvailable": False},
            {"id": 8, "title": "Old", "isAvailable": True, "lastSearchTime": "2026-01-01T00:00:00Z"},
            {"id": 9, "title": "Older", "isAvailable": True, "lastSearchTime": "2025-01-01T00:00:00Z"}]
        plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW), {}, {})
        self.assertEqual(list(plan), list(T.UPGRADE_LANES))          # the fix lanes are off (0) by default
        x264 = [r["title"] for r in plan["x264"]]
        self.assertIn("Fast Five", x264)
        self.assertNotIn("Fast Five", [r["title"] for r in plan["cutoff"]])        # deduped into x264
        self.assertEqual([r["title"] for r in plan["missing"]], ["Older", "Old"])  # not released: skipped; oldest first

    def missing(self, *days, **kw):
        """the missing lane's order for movies released so many days ago ("D7": none searched before)"""
        t = time.time()
        self.radarr.wanted_missing_records = [
            dict({"id": 100 + i, "title": f"{chr(65 + i)} D{d}", "isAvailable": True}, **(
                {"digitalRelease": T.utc_from_ts(t - d * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")} if d is not None else {}))
            for i, d in enumerate(days)]
        plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW, lanes=kw.get("lanes") or {}), {},
                            kw.get("state") or {})
        return [r["title"].split()[1] for r in plan["missing"]]

    def test_new_missing_titles_newest_release_first(self):
        """1.3.0 (F6-7): never by letter; once a day the oldest one goes before them"""
        t = time.time()
        just = {T.OLDEST_KEY: t - 3600}
        self.assertEqual(self.missing(400, 9, 30, 2, state=just), ["D2", "D9", "D30", "D400"])
        self.assertEqual(self.missing(400, 9, None, 2, state=just), ["D2", "D9", "D400", "DNone"])
        self.assertEqual(self.missing(9, 30, 400, 2), ["D400", "D2", "D9", "D30"])                 # its place for today
        self.assertEqual(self.missing(9, None, 400, 2), ["DNone", "D2", "D9", "D400"])
        self.assertEqual(self.missing(9, 400, 2, state={T.OLDEST_KEY: t - 21 * 3600})[0], "D400")
        # a share of 1 a day: every second day, or no new release would ever go
        one = {"lanes": {"missing": 1}}
        self.assertEqual(self.missing(9, 400, 2, state={T.OLDEST_KEY: t - 21 * 3600}, **one)[0], "D2")
        self.assertEqual(self.missing(9, 400, 2, state={T.OLDEST_KEY: t - 45 * 3600}, **one)[0], "D400")
        # searched before: those keep their turn, the one searched longest ago first
        self.assertEqual(self.missing(9, 400, 2, state={"radarr:101:": t - 40 * 86400}), ["D9", "D2", "D400"])
        self.assertEqual(self.missing(9, 400, 2, state={T.OLDEST_KEY: t + 9e6})[0], "D400")          # a stamp ahead of now

    def test_lane_at_zero_is_off(self):
        self.radarr.wanted_missing_records = [{"id": 9, "title": "Older", "isAvailable": True}]
        plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW, lanes={"missing": 0}), {}, {})
        self.assertNotIn("missing", plan)

    def test_interleave_round_robin(self):
        plan = {"a": [{"skip": "", "k": 1}, {"skip": "", "k": 2}, {"skip": "x", "k": 3}], "b": [{"skip": "", "k": 4}]}
        self.assertEqual([r["k"] for r in T.interleave(plan)], [1, 4, 2])

    def test_no_upgrade_profile_skipped(self):
        for p in self.radarr.profiles:
            p["upgradeAllowed"] = False
        rows = T.sweep_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW))
        self.assertEqual(rows, [])
        self.radarr.wanted_cutoff_records = [{"id": 1, "title": "Fast Five", "qualityProfileId": 1}]
        self.assertEqual(T.wanted_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW), "cutoff"), [])

    def test_radarr_cf_score_reads_bulk_file_scores(self):
        R = T.Builder(self.model, "radarr").build()
        tiers = set(R["tier_cf"].values())
        for p in self.radarr.profiles:
            for fi in p["formatItems"]:
                if fi["name"] == "x265 Prof":
                    fi["score"] = 5200
        self.assertTrue(any(fi["name"] in tiers for fi in self.radarr.profiles[1]["formatItems"]))
        f = next(f for f in self.radarr.files if f["movieId"] == 2)                # Hacksaw Ridge, x265
        f["customFormatScore"] = 600
        rows = T.sweep_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW))
        cf = [r for r in rows if r["lane"] == "cf_score"]
        self.assertEqual([r["title"] for r in cf], ["Hacksaw Ridge"], rows)
        self.assertEqual(cf[0]["gain"], 4600)
        f["customFormatScore"] = 5000                                              # under cf_score_min_gain
        rows = T.sweep_targets(self.model, {"radarr": self.clients["radarr"]}, dict(SW))
        self.assertFalse([r for r in rows if r["lane"] == "cf_score"])

    def test_sonarr_wanted_grouped_by_season(self):
        self.sonarr.wanted_missing_records = [
            {"id": 101, "seriesId": 2, "seasonNumber": 1, "series": {"title": "Example Sitcom"}},
            {"id": 102, "seriesId": 2, "seasonNumber": 1, "series": {"title": "Example Sitcom"}},
            {"id": 103, "seriesId": 2, "seasonNumber": 0, "series": {"title": "Example Sitcom"}}]
        rows = T.wanted_targets(self.model, {"sonarr": self.clients["sonarr"]}, dict(SW), "missing")
        self.assertEqual([(r["season"], r["episodes"]) for r in rows], [(1, [101, 102])])      # specials skipped
        T.search_target(self.model, self.sonarr, "sonarr", rows[0], {})
        self.assertEqual(self.sonarr.commands[-1], {"name": "EpisodeSearch", "episodeIds": [101, 102]})


# ---------------------------------------------------------------- snooze
class Snooze(RV.Base):
    def test_three_empty_searches_then_doubling_and_reset(self):
        meta, t0 = {}, 1_000_000
        k = "radarr:2:"
        sw = {"snooze_after": 3, "snooze_days": 7, "snooze_max_days": 90}
        for i in range(1, 5):
            meta[k] = dict(meta.get(k) or {}, lane="x264", last=t0, pending=t0)
            _testenv.result_row(self.model, k, t0, "nothing", lane="x264")
            T.settle_snoozes(self.model, meta, sw, now_ts=t0 + 7200)
            T.settle_snoozes(self.model, meta, sw, now_ts=t0 + 9000)              # looked at again: counted once
            self.assertEqual(meta[k]["streak"], i)
            nxt, t0 = (meta[k].get("next") or 0) - t0 - 7200, t0 + 86400
        self.assertEqual(round(nxt / 86400), 14)                                 # 3rd: 7 d, 4th: 14 d
        meta[k].update(pending=t0)
        _testenv.result_row(self.model, k, t0, "better", lane="x264")
        T.settle_snoozes(self.model, meta, sw, now_ts=t0 + 7200)
        self.assertEqual((meta[k]["streak"], meta[k]["next"], meta[k]["pending"]), (0, 0, None))

    def test_pending_under_an_hour_waits(self):
        meta = {"radarr:2:": {"pending": 1000}}
        self.assertEqual(T.settle_snoozes(self.model, meta, {}, now_ts=2000), 0)      # no result row yet
        self.assertEqual(meta["radarr:2:"], {"pending": 1000})

    def test_data_change_wakes_everything(self):
        p = T.state_path(self.model, "sweep-meta.json")
        T.write_json_atomic(p, {"_data_sha": "old", "radarr:2:": {"streak": 5, "next": time.time() + 9e5}})
        m = T.load_meta(self.model)
        self.assertEqual((m["radarr:2:"]["streak"], m["radarr:2:"]["next"]), (0, 0))

    def test_snoozed_and_recent_grab_are_skipped(self):
        next(f for f in self.radarr.files if f["movieId"] == 1)["mediaInfo"]["audioCodec"] = "AC3"  # lossy sound: a lossless one waits for its Lossless copy (1.2.7)
        meta = {"radarr:1:": {"next": time.time() + 86400, "streak": 3}}
        plan = T.sweep_plan(self.model, {"radarr": self.clients["radarr"]}, dict(SW), meta, {},
                            recent={("radarr", 3, "")})
        why = {r["title"]: r["skip"] for r in plan["x264"]}
        self.assertIn("resting until", why["Fast Five"])
        self.assertIn("grabbed in the last", why["Barbershop"])

    def test_the_date_a_rest_ends_is_the_later_of_the_two(self):
        """1.3.0 (F6-3): 30 days after its last search at the earliest, also after Stop skipping"""
        t = time.time()
        day = lambda n: f"{datetime.datetime.fromtimestamp(t + n * 86400):%b} {datetime.datetime.fromtimestamp(t + n * 86400).day}"  # noqa: E731
        r = {"instance": "radarr", "app": "radarr", "id": 5, "season": "", "lane": "x264"}
        state = {"radarr:5:": t - 5 * 86400}
        say = lambda m, st=state: T.plan_skip(dict(r), {"radarr:5:": m}, st, None, set(), dict(SW), t)  # noqa: E731
        self.assertIn(f"resting until {day(25)} (", say({"next": t + 7 * 86400, "streak": 3}))
        self.assertIn(f"resting until {day(40)} (", say({"next": t + 40 * 86400, "streak": 3}))
        self.assertIn(f"resting until {day(7)} (", say({"next": t + 7 * 86400, "streak": 3}, {}))
        self.assertIn(f"rested until {day(25)}:", say({"next": t + 7 * 86400, "loop_rest": "x"}))
        mine = say({"next": t + 7 * 86400, "manual": "7"})
        self.assertTrue(mine.startswith(f"skipped by you until {day(7)}"), mine)
        self.assertIn(f"not before {day(25)}", mine)
        self.assertEqual(say({"next": t + 90 * 86400, "manual": "90"}), f"skipped by you until {day(90)}")
        self.assertEqual(say({"next": T.SNOOZE_FOREVER, "manual": "forever"}, {}), "skipped by you, until you press Stop skipping")
        self.assertIn("searched in the last 30 days", say({"next": 0}))         # Stop skipping: still its 30 days

    def test_recent_grabs_from_history(self):
        self.radarr.history = [{"eventType": "grabbed", "date": F.utc(), "movieId": 3}]
        self.assertEqual(T.recent_grabs({"radarr": self.clients["radarr"]}, 3), {("radarr", 3, "")})
        self.assertEqual(T.recent_grabs({"radarr": self.clients["radarr"]}, 0), set())


# ---------------------------------------------------------------- preview / probe, near misses
class PreviewProbe(RV.Base):
    def test_preview_writes_nothing_to_the_arr(self):
        rc, out = self.run_cmd(T.cmd_sweep, apply=False, preview=5, probe=None, batch=None, pause=None)
        self.assertEqual(rc, 0, out)
        self.assertIn("== x264:", out)
        self.assertIn("guards now:", out)
        self.assertEqual(self.radarr.commands + self.sonarr.commands, [])
        self.assertEqual(getattr(self.radarr, "release_calls", 0), 0)
        self.assertFalse(os.path.exists(T.state_path(self.model, "sweep-meta.json")))

    def test_probe_never_grabs_and_counts(self):
        self.radarr.releases = [rel("Fast.Five.2011.1080p.BluRay.x265-Tigole", 2700),
                                rel("Fast.Five.2011.1080p.BluRay.x265-Prof", 5200, False,
                                    ["Not an upgrade for existing movie file"])]
        posts = []
        orig = self.radarr.post
        self.radarr.post = lambda path, body: posts.append(path) or orig(path, body)
        rc, out = self.run_cmd(T.cmd_sweep, apply=False, preview=None, probe=1, batch=None, pause=None, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("nothing was grabbed", out)
        self.assertIn("would upgrade", out)
        self.assertEqual(posts, [])
        state = T.load_json(T.state_path(self.model, "sweep-state.json"), "x")
        self.assertEqual(len([k for k in state if not k.startswith("_")]), 1)            # counts like a search
        near = T.load_json(T.state_path(self.model, "near-misses.json"), "x")
        (v,) = near.values()
        self.assertEqual(v["top"][0]["score"], 5200)
        self.assertIn("Not an upgrade", v["reasons"][0][0])

    def test_near_misses_below_min_rank_ignored(self):
        store = {}
        n = T.note_near_misses(store, "k", [rel("Movie.2020.1080p.WEB.x264-NTb", 100, False, ["x"])], self.model, 1)
        self.assertEqual((n, store), ([], {}))

    def test_near_misses_one_reason_and_none_left_over(self):
        """1.3.0 (F5-5)"""
        store = {"other": {"at": "x"}}
        why = "Existing file on disk has a equal or higher Custom Format score: "
        rels = [rel(f"Movie.2020.1080p.WEB.x264-G{i}", i, False, [f"{why}{3000 + i}", f"{why}{i}", "720p is not wanted"]) for i in range(3)]
        T.note_near_misses(store, "k", rels, self.model, 0)
        self.assertEqual(store["k"]["reasons"], [(why + "…", 3), ("720p is not wanted", 3)])
        self.assertEqual(store["k"]["top"][0]["rejections"][0], why + "3002")               # each release keeps its own words
        T.note_near_misses(store, "k", [rel("Movie.2020.1080p.WEB.x264-G", 1, True, [])], self.model, 0)
        self.assertEqual(list(store), ["other"])

    def test_the_kind_of_a_rejection(self):
        for said, kind in (("Score 3,000 is under 3.500.", "Score … is under …."), ("5.2 GB is larger than maximum allowed 4GB", "… GB is larger than maximum allowed …GB"),
                           ("Bluray-1080p x265 v2 isn't wanted", "Bluray-1080p x265 v2 isn't wanted"), ("score of -20", "score of …"),
                           ("Older than 12/24/2026 03:00", "Older than … …"), ("", "")):
            self.assertEqual(T.rejection_kind(said), kind)
            self.assertEqual(T.rejection_kind(kind), kind)


# ---------------------------------------------------------------- quiet hours, budget, guard fallback
class Guards(RV.Base):
    def test_quiet_hours(self):
        at = lambda h, m=0: datetime.datetime(2026, 12, 5, h, m)
        self.assertTrue(T.in_quiet_hours("23:00-07:00", at(2)))
        self.assertTrue(T.in_quiet_hours("23:00-07:00", at(23, 30)))
        self.assertFalse(T.in_quiet_hours("23:00-07:00", at(7)))
        self.assertTrue(T.in_quiet_hours("09:00-17:00", at(12)))
        self.assertFalse(T.in_quiet_hours("bogus", at(12)))
        orig = T.in_quiet_hours
        T.in_quiet_hours = lambda spec, when=None: True
        try:
            self.assertIn("quiet hours", T.sweep_guards(self.model, {}, dict(self.model.c["sweep"],
                                                                              quiet_hours="00:00-23:59")))
        finally:
            T.in_quiet_hours = orig

    def test_prowlarr_budget_stops_at_share(self):
        p = FakeProwlarr([pix(1, "Limited", 100), pix(2, "Free")],
                         [{"indexerId": 1, "numberOfQueries": 70, "numberOfRssQueries": 15},
                          {"indexerId": 2, "numberOfQueries": 900, "numberOfFailedQueries": 300}])
        b = T.prowlarr_budget(p, 0.8)
        self.assertIn("Limited has used 85 of its 100", b["wait"])
        self.assertEqual({i["name"]: i["failed_share"] for i in b["indexers"]}["Free"], 0.33)
        self.assertIsNone(T.prowlarr_budget(p, 0.9)["wait"])

    def test_prowlarr_hourly_limit_uses_last_hour(self):
        p = FakeProwlarr([pix(1, "Hourly", 10, unit=1)], [{"indexerId": 1, "numberOfQueries": 500}],
                         hour=[{"indexerId": 1, "numberOfQueries": 2}])
        b = T.prowlarr_budget(p, 0.8)
        self.assertIsNone(b["wait"])
        self.assertEqual(b["indexers"][0]["unit"], "hour")

    def test_prowlarr_budget_fails_closed(self):
        self.assertIn("not read", T.prowlarr_budget(FakeProwlarr([], [], fail=True))["wait"])

    def test_budget_guard_off_and_non_client(self):
        self.model._pcli = object()
        self.assertIsNone(T.budget_guard(self.model, {}))                  # not a real Prowlarr client
        self.assertIsNone(T.budget_guard(self.model, {"prowlarr_budget": False}))

    def test_indexerstatus_404_falls_back_to_health(self):
        self.radarr.indexers = [{"id": 1, "name": "A", "enableAutomaticSearch": True},
                                {"id": 2, "name": "B", "enableAutomaticSearch": True}]
        orig = self.radarr.get

        def get(path):
            if path == "/indexerstatus":
                raise OSError("HTTP 404 Not Found")
            return orig(path)
        self.radarr.get = get
        self.radarr.health = [{"source": "IndexerStatusCheck", "message": "Indexers unavailable due to failures: A"}]
        self.assertIn("1 of 2 indexers unavailable", T.indexer_guard({"radarr": self.clients["radarr"]}))
        self.radarr.health = []
        self.assertIsNone(T.indexer_guard({"radarr": self.clients["radarr"]}))
        self.radarr.health = [{"source": "IndexerSearchCheck", "message": "All search-capable indexers are "
                                                                         "temporarily unavailable"}]
        self.assertIn("2 of 2", T.indexer_guard({"radarr": self.clients["radarr"]}))

    def test_other_indexerstatus_errors_hold(self):
        self.radarr.indexers = [{"id": 1, "name": "A", "enableAutomaticSearch": True}]
        orig = self.radarr.get
        self.radarr.get = lambda p: (_ for _ in ()).throw(OSError("HTTP 500")) if p == "/indexerstatus" else orig(p)
        self.assertIn("cannot read", T.indexer_guard({"radarr": self.clients["radarr"]}))

    def test_deleted_file_is_refreshed_not_searched(self):
        self.model.c["sweep"]["library_path_map"] = {"/movies": os.path.join(self.tmp, "nowhere")}
        self.applied()
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        for f in self.radarr.files:
            f["path"] = f"/movies/{f['id']}.mkv"
        rc, out = self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1, preview=None,
                               probe=None, only=["radarr"])
        self.assertIn("file gone, refreshed instead", out)
        names = {c["name"] for c in self.radarr.commands}
        self.assertIn("RefreshMovie", names)
        self.assertNotIn("MoviesSearch", names)

    def applied(self):
        from test_sweep_and_apply import SweepLock
        SweepLock.applied(self)

    verified = property(lambda self: os.path.join(self.model.state_dir, "verified.json"))


# ---------------------------------------------------------------- bonus-only, invariant
class Invariant(RV.Base):
    def test_shipped_tiers_pass(self):
        for n in ("radarr", "sonarr"):
            R = T.Builder(self.model, n).build()
            fails = T.invariants(self.model, n, R, [], [])
            self.assertFalse([f for f in fails if "minUpgradeFormatScore" in f], fails)

    def test_step_over_a_tier_gap_fails(self):
        R = T.Builder(self.model, "radarr").build()
        R["thresholds"] = dict(R["thresholds"], minUpgradeFormatScore=501)
        fails = T.invariants(self.model, "radarr", R, [], [])
        self.assertTrue([f for f in fails if "minUpgradeFormatScore 501 is over the tier gap 500" in f], fails)

    def test_step_equal_to_the_tier_gap_passes(self):
        """1.1.2 (55): the arr upgrades when new - current >= minUpgradeFormatScore, so a one-tier move exactly the
        step apart still upgrades"""
        R = T.Builder(self.model, "radarr").build()
        R["thresholds"] = dict(R["thresholds"], minUpgradeFormatScore=500)
        fails = T.invariants(self.model, "radarr", R, [], [])
        self.assertFalse([f for f in fails if "minUpgradeFormatScore" in f], fails)


class BonusOnly(RV.Base):
    def test_same_group_score_rise_is_bonus_only(self):
        now = F.utc()
        tier = [{"name": "x265 Tier 6 (Tigole, DarQ, LSt, HONE)"}]
        old, new = "Fast.Five.2011.1080p.BluRay.x265-Tigole", "Fast.Five.2011.1080p.BluRay.HDR.x265-Tigole"
        self.radarr.history = [
            {"eventType": "movieFileDeleted", "date": now, "movieId": 1, "sourceTitle": old,
             "data": {"reason": "Upgrade"}, "customFormatScore": 2700, "customFormats": tier},
            {"eventType": "downloadFolderImported", "date": now, "movieId": 1, "sourceTitle": new,
             "customFormatScore": 2900, "customFormats": tier, "data": {}}]
        rows, _ = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        self.assertEqual([(r["change"], r.get("bonus_only")) for r in rows], [("up", True)], rows)
        self.radarr.history[1]["sourceTitle"] = "Fast.Five.2011.1080p.BluRay.x265-DarQ"     # another group
        rows, _ = T.upgrade_ledger(self.model, "radarr", self.radarr, "radarr", 30)
        self.assertFalse(rows[0].get("bonus_only"))


# ---------------------------------------------------------------- reports
class Reports(RV.Base):
    def test_search_report_give_up_list(self):
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"), {
            "_data_sha": self.model.tool_info()["data_sha"],
            "radarr:1:": {"lane": "x264", "streak": 6, "next": time.time() + 86400, "last": time.time()},
            "radarr:2:": {"lane": "cf_score", "streak": 1, "next": 0, "last": time.time() - 2 * 86400}})
        T.write_json_atomic(T.state_path(self.model, "near-misses.json"), {
            "radarr:1:": {"reasons": [["Not an upgrade", 3]], "top": []}})
        self.model._pcli = None
        rc, out = self.run_cmd(T.cmd_search_report)
        self.assertEqual(rc, 0, out)
        self.assertIn("GIVE UP? radarr:1: [x264] 6 empty searches; rejected for: Not an upgrade", out)
        self.assertIn("SEARCH REPORT: 1 snoozed, 1 to give up on", out)
        # a copy that was no better may have come in between: never "in a row", never "brought nothing in"
        self.assertIn("(searched 5+ times, nothing better came in)", out)
        self.assertNotIn("in a row", out)
        rep = T.load_json(T.state_path(self.model, "search-report.json"), "x")
        self.assertEqual(rep["lanes"]["x264"]["today"], 1)
        self.assertEqual(rep["lanes"]["cf_score"]["today"], 0)

    def test_a_held_seasons_missing_episodes_are_listed_under_the_season(self):
        t = time.time()
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"), {
            "_data_sha": self.model.tool_info()["data_sha"],
            "sonarr:1:1": {"lane": "x264", "streak": 5, "next": t + 86400, "manual": "30"},
            "sonarr:1:1:missing": {"lane": "missing", "streak": 6, "next": t + 9 * 86400},
            "sonarr:1:2:missing": {"lane": "missing", "streak": 1, "next": t + 86400}})
        self.model._pcli = None
        rc, out = self.run_cmd(T.cmd_search_report)
        self.assertEqual(rc, 0, out)
        rep = T.load_json(T.state_path(self.model, "search-report.json"), "x")
        self.assertEqual([(r["key"], r["manual"]) for r in rep["snoozed"]], [("sonarr:1:1", True), ("sonarr:1:2", False)])
        self.assertEqual(rep["give_up"], [])                                 # 1.1.9: skipped by you, so it is decided

    def test_the_skipped_table_and_stop_skipping_name_the_later_date(self):
        """1.3.0 (F6-3): a title is searched recheck_days after its last search at the earliest, also after Stop skipping"""
        t = time.time()
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, recheck_days=30)
        rows = {"radarr:1:": (t - 86400, t + 2 * 86400), "radarr:2:": (t - 29 * 86400, t + 9 * 86400)}
        T.write_json_atomic(T.state_path(self.model, "sweep-meta.json"), dict({
            "_data_sha": self.model.tool_info()["data_sha"]},
            **{k: {"lane": "x264", "streak": 2, "next": n, "last": last} for k, (last, n) in rows.items()}))
        T.write_json_atomic(T.state_path(self.model, "sweep-state.json"), {k: last for k, (last, _n) in rows.items()})
        self.model._pcli = None
        rc, out = self.run_cmd(T.cmd_search_report)
        self.assertEqual(rc, 0, out)
        rep = T.load_json(T.state_path(self.model, "search-report.json"), "x")
        by = {r["key"]: r for r in rep["snoozed"]}
        self.assertAlmostEqual(by["radarr:1:"]["turn"], t + 29 * 86400, delta=5)
        self.assertNotIn("turn", by["radarr:2:"])                            # its rest ends later than the 30 days
        words = T.sweep_snooze(self.model, "radarr", "radarr", 1, None, None, "Example Movie", os.path.join(self.model.state_dir, "j.jsonl"))
        day = datetime.datetime.fromtimestamp(t + 29 * 86400)
        self.assertIn(f"it may pick it again from {day:%b} {day.day} on, 30 days after its last search", words)

    def test_load_report_flags_idle_library(self):
        self.radarr.config_indexer = {"rssSyncInterval": 60}
        self.radarr.indexers = [{"id": 1, "name": "A", "enableRss": True}, {"id": 2, "name": "B", "enableRss": True}]
        self.radarr.history = []
        rc, out = self.run_cmd(T.cmd_load_report, only=["radarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("~48 calls/day", out)
        self.assertIn("idle: set Settings", out)
        rep = T.load_json(T.state_path(self.model, "load-report.json"), "x")
        self.assertTrue(rep["instances"]["radarr"]["idle"])


class GiveUp(RV.Base):
    """1.1.9 (P2-2): "Searched again and again" follows what the owner did about the title"""
    def setUp(self):
        super().setUp()
        self.model._pcli = None
        self.meta = {"_data_sha": self.model.tool_info()["data_sha"], "radarr:3:": {
            "lane": "cutoff", "last": time.time() - 86400, "streak": 6, "next": 0}}

    def listed(self):
        T.save_meta(self.model, self.meta)
        rc, out = self.run_cmd(T.cmd_search_report)
        self.assertEqual(rc, 0, out)
        self.meta = T.load_meta(self.model)
        self.rep = T.load_json(T.state_path(self.model, "search-report.json"), "x")
        self.assertEqual(self.rep["give_up_count"], len(self.rep["give_up"]))
        return [(r["key"], r["streak"]) for r in self.rep["give_up"]]

    def movie(self):
        return next(m for m in self.radarr.items if m["id"] == 3)

    def test_unmonitored_or_gone(self):
        self.assertEqual(self.listed(), [("radarr:3:", 6)])
        self.movie()["monitored"] = False
        self.assertEqual(self.listed(), [])
        self.movie()["monitored"] = True
        self.assertEqual(self.listed(), [("radarr:3:", 6)])
        self.radarr.items.remove(self.movie())
        self.assertEqual(self.listed(), [])

    def test_skipped_by_the_owner(self):
        self.meta["radarr:3:"].update(next=time.time() + 30 * 86400, manual="30")
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.rep["snoozed_count"], 1)

    def test_a_season_of_a_skipped_series_or_unmonitored(self):
        show = self.sonarr.items[0]
        key = f"sonarr:{show['id']}:1"
        self.meta = {"_data_sha": self.meta["_data_sha"], key: {"lane": "cutoff", "streak": 7, "next": 0}}
        self.assertEqual(self.listed(), [(key, 7)])
        self.meta[f"sonarr:{show['id']}:*"] = {"manual": "30", "next": time.time() + 86400}
        self.assertEqual(self.listed(), [])
        self.meta.pop(f"sonarr:{show['id']}:*")
        show["seasons"] = [{"seasonNumber": 1, "monitored": False}, {"seasonNumber": 2, "monitored": True}]
        self.assertEqual(self.listed(), [])

    def test_another_profile_starts_the_count_again(self):
        self.assertEqual(self.listed(), [("radarr:3:", 6)])
        self.movie()["qualityProfileId"] = 77
        self.assertEqual(self.listed(), [])
        self.assertEqual(self.listed(), [])                                  # and stays so
        self.meta["radarr:3:"]["streak"] = 12                                # six more, all under the new profile
        self.assertEqual(self.listed(), [("radarr:3:", 6)])

    def test_an_app_that_does_not_answer_keeps_the_title(self):
        self.movie()["monitored"] = False
        for bad in (RuntimeError("Connection refused"), []):
            with self.subTest(bad), mock.patch.object(self.radarr, "get", side_effect=[bad] * 9 if bad == [] else bad):
                self.assertEqual(self.listed(), [("radarr:3:", 6)])
        with mock.patch.object(T, "connect", side_effect=T.Abort("no app")):
            self.assertEqual(self.listed(), [("radarr:3:", 6)])


    def test_one_library_down_or_removed_keeps_the_filter_for_the_rest(self):
        """1.1.9 (R2-2): with the real connect, which ends when one of the libraries asked for can't be read"""
        show = self.sonarr.items[0]
        self.movie()["monitored"] = show["monitored"] = False
        fakes = {"radarr": self.radarr, "sonarr": self.sonarr}
        down = {"sonarr"}

        class Cli:
            def __init__(self, base, key, app, name, *a, **k):
                self.name = name

            def get(self, path):
                if self.name in down:
                    raise RuntimeError("Connection refused")
                return {"appName": self.name, "version": "6.4.4"} if path == "/system/status" else fakes[self.name].get(path)
        found = {n: ("http://127.0.0.1:1/api/v3", "k") for n in fakes}
        there = f"sonarr:{show['id']}:"
        for k in (there, "gone-lib:4:"):
            self.meta[k] = {"lane": "cutoff", "streak": 7, "next": 0}
        with mock.patch.object(T, "connect", self._connect), mock.patch.object(T, "Client", Cli), \
                mock.patch.object(T, "discover", lambda model: dict(found)):
            self.assertEqual(self.listed(), [(there, 7)])                    # it is down: its own title alone stays
            down.clear()
            self.assertEqual(self.listed(), [])


class SearchPage(unittest.TestCase):
    def test_a_cut_list_counts_the_whole(self):
        rep = S.clean_report("search", {"at": "x", "give_up": [{"key": f"r:{k}:", "lane": "x264", "streak": 6}
                                                               for k in range(1, 251)], "give_up_count": 2500,
                                        "snoozed": [{"key": f"r:{k}:", "next": 9e9} for k in range(1, 311)]})
        page = S.render_search(rep)
        for want in ("gave up on <span class=mut>(2,500)", "Showing the first 200 of 2,500", "<span class=mut>(310)",
                     "Showing the first 300 of 310"):
            self.assertIn(want, page)

    def test_render_and_sanitize(self):
        rep = S.clean_report("search", {
            "at": "x", "lanes": {"x264": {"per_day": None, "today": 4}, "missing": {"per_day": 0, "today": 0}},
            "snoozed": [{"key": "r:1:"}], "give_up": [{"key": "<b>r:1:</b>", "lane": "x264", "streak": 6,
                                                       "near": [["Not an upgrade", 2]]}, "junk"],
            "near_miss_reasons": [["720p is not wanted", 9], "junk"],
            "budget": {"wait": "Limited has used 85 of its 100 queries per day",
                       "indexers": [{"name": "Limited", "used": 85, "limit": 100, "unit": "day", "failed_share": 0.3}]}})
        page = S.render_search(rep)
        for want in ("no daily limit", "off", "Titles the search gave up on <span class=mut>(1)", "Not an upgrade", "720p is not wanted",
                     "The upgrade search waits", "30%"):
            self.assertIn(want, page)
        self.assertNotIn("<b>r:1:</b>", page)
        self.assertIn("No search report yet", S.render_search(None))
        self.assertEqual(S.clean_report("search", {"lanes": "x", "budget": 3})["lanes"], {})


if __name__ == "__main__":
    unittest.main()
