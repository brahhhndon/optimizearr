"""Group 3 seeding: ratio AND time for listed trackers (hit-and-run rules), a seed goal from the indexer's seed
settings when qBittorrent sets none, and torrent-audit's seed value report. Read-only; the Remove buttons are
unchanged. Offline. Run: python3 -m unittest discover -s tests -v"""
import os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

H = "a" * 40


def tor(**kw):
    t = {"hash": H, "progress": 1, "ratio": 2.0, "seeding_time": 3600, "tracker": "https://tracker.hnr.example/a",
         "private": True, "ratio_limit": 1.0, "seeding_time_limit": 72 * 60}
    t.update(kw)
    return t


class AndMode(unittest.TestCase):
    def test_or_by_default(self):
        self.assertEqual(T.qbit_seed_done(tor(), None), "")                # ratio met, time not: done (as before)

    def test_and_for_listed_host(self):
        conf = {"seed_goal_and": ["hnr.example"]}
        self.assertIn("ratio 2.00 of 1", T.qbit_seed_done(tor(), None, conf))
        self.assertEqual(T.qbit_seed_done(tor(seeding_time=73 * 3600), None, conf), "")

    def test_and_for_private(self):
        conf = {"seed_goal_and": ["private"]}
        self.assertTrue(T.seed_goal_and(tor(), conf))
        self.assertFalse(T.seed_goal_and(tor(private=False), conf))
        self.assertFalse(T.seed_goal_and(tor(private=None), conf))

    def test_and_with_one_goal_is_never_done(self):
        conf = {"seed_goal_and": ["hnr.example"]}
        why = T.qbit_seed_done(tor(seeding_time_limit=-1, seeding_time=10 ** 7), None, conf)
        self.assertIn("only one is set", why)

    def test_host_match_is_by_domain(self):
        conf = {"seed_goal_and": ["example"]}
        self.assertTrue(T.seed_goal_and(tor(), conf))
        self.assertFalse(T.seed_goal_and(tor(tracker="https://notexample.org/a"), conf))

    def test_config_checked(self):
        self.assertTrue(T.qbit_writes_conf_errors({"qbit_writes": {"seed_goal_and": "private"}}))
        self.assertTrue(T.qbit_writes_conf_errors({"qbit_writes": {"seed_goal_and": ["bad host!"]}}))
        self.assertEqual(T.qbit_writes_conf_errors({"qbit_writes": {"seed_goal_and": ["private", "t.example"]}}), [])


class AllLimits(unittest.TestCase):
    """qBittorrent 5.3: a torrent, its category or the app can say every limit that is set must be met"""
    GLOB = {"ratio": None, "minutes": None, "inactive": None, "share_limits_mode": "MatchAny",
            "categories": {"tv": {"share_limits_mode": "MatchAll", "ratio_limit": 3.0}, "tv/kids": {}, "films": {}}}

    def done(self, glob=None, **kw):
        return T.qbit_seed_done(tor(**kw), self.GLOB if glob is None else glob) == ""

    def test_mode_of_the_torrent_its_category_then_the_app(self):
        self.assertTrue(self.done(share_limits_mode="MatchAny"))
        self.assertFalse(self.done(share_limits_mode="MatchAll"))
        self.assertTrue(self.done(share_limits_mode="MatchAll", seeding_time=73 * 3600))
        self.assertFalse(self.done(share_limits_mode="Default", category="tv"))
        self.assertFalse(self.done(share_limits_mode="Default", category="tv/kids"))          # its parent's
        self.assertTrue(self.done(share_limits_mode="Default", category="films"))
        self.assertFalse(self.done(dict(self.GLOB, share_limits_mode="MatchAll"), share_limits_mode="Default"))

    def test_only_limits_that_are_set_count_the_inactive_one_too(self):
        kw = dict(share_limits_mode="MatchAll", seeding_time_limit=-1)
        self.assertTrue(self.done(**kw))
        self.assertFalse(self.done(inactive_seeding_time_limit=60, last_activity=time.time() - 60, **kw))
        self.assertTrue(self.done(inactive_seeding_time_limit=60, last_activity=time.time() - 7200, **kw))
        self.assertFalse(self.done(inactive_seeding_time_limit=60, **kw))                     # can't be told

    def test_unreadable_is_not_done(self):
        self.assertFalse(self.done({}, share_limits_mode="Default"))
        self.assertFalse(self.done(dict(self.GLOB, categories=None), share_limits_mode="Default", category="films"))
        self.assertFalse(self.done(share_limits_mode="SomethingNew"))

    def test_a_category_can_set_the_limit_itself(self):
        t = tor(ratio_limit=-2, seeding_time_limit=-2, category="tv/kids", share_limits_mode="MatchAny")
        self.assertEqual(T.qbit_share_goal(t, self.GLOB), (3.0, None))
        self.assertIs(T.qb_has_seed_limit(t, self.GLOB), True)
        self.assertIs(T.qb_has_seed_limit(dict(t, category="films"), self.GLOB), False)
        self.assertIsNone(T.qb_has_seed_limit(t, {"categories": None}))

    def test_client_reads_the_mode_and_categories_only_on_5_3(self):
        class Qb(T.QbitClient):
            def _get_json(self, path, *a, **kw):
                asked.append(path)
                return prefs if path == "app/preferences" else {"tv": {"share_limits_mode": "MatchAll"}}
        prefs, asked = {"max_ratio_enabled": True, "max_ratio": 1.5}, []
        self.assertEqual(Qb("http://qb.example").share_limits(), {"ratio": 1.5, "minutes": None, "action": "stop"})
        self.assertEqual(asked, ["app/preferences"])
        prefs["share_limits_mode"] = "MatchAny"
        g = Qb("http://qb.example").share_limits()
        self.assertEqual((g["share_limits_mode"], g["categories"]["tv"]["share_limits_mode"]), ("MatchAny", "MatchAll"))
        self.assertIn("categories", Qb("http://qb.example").seed_prefs())


class Fallback(unittest.TestCase):
    def test_used_only_without_a_goal(self):
        fb = {H: (1.0, None, "PrivIdx (Prowlarr)")}
        t = tor(ratio_limit=-1, seeding_time_limit=-1, ratio=0.5)
        self.assertIn("never done", T.qbit_seed_done(t, None))
        why = T.qbit_seed_done(t, None, None, fb)
        self.assertIn("seed settings of indexer PrivIdx", why)
        self.assertEqual(T.qbit_seed_done(dict(t, ratio=1.2), None, None, fb), "")
        # qBittorrent's own goal wins
        self.assertIn("ratio 0.50 of 2", T.qbit_seed_done(dict(t, ratio_limit=2.0), None, None, fb))

    def test_seed_fallback_from_history(self):
        class Cli:
            def get(self, path):
                if path == "/indexer":
                    return [{"name": "PrivIdx (Prowlarr)", "fields": [
                        {"name": "seedCriteria.seedRatio", "value": 1.5},
                        {"name": "seedCriteria.seedTime", "value": 4320}]},
                            {"name": "Pub", "fields": []}]
                if path.startswith("/history/since"):
                    return [{"downloadId": H.upper(), "data": {"indexer": "PrivIdx (Prowlarr)"}},
                            {"downloadId": "B" * 40, "data": {"indexer": "Pub"}}]
                raise AssertionError(path)
        got = T.seed_fallback({"radarr": (Cli(), "radarr", "6")})
        self.assertEqual(got, {H: (1.5, 4320, "PrivIdx (Prowlarr)"), "b" * 40: (None, None, "Pub")})
        self.assertIn("never done", T.qbit_seed_done(tor(hash="b" * 40, ratio_limit=-1, seeding_time_limit=-1), None, None, got))

    def test_an_indexer_without_a_goal_says_so_and_hides_no_other(self):
        """1.3.0: read and none set is not the same as not read, or an indexer the arr has no more"""
        class Cli:
            def __init__(self, fields, name="Ix"):
                self.fields, self.name = fields, name

            def get(self, path):
                if path == "/indexer":
                    return [{"name": self.name, "fields": self.fields}]
                return [{"downloadId": H.upper(), "data": {"indexer": "Ix"}}]
        none, goal = Cli([]), Cli([{"name": "seedCriteria.seedTime", "value": 60}])
        self.assertEqual(T.seed_fallback({"a": (none, "radarr", "6")}), {H: (None, None, "Ix")})
        self.assertEqual(T.seed_fallback({"a": (Cli([], "Renamed"), "radarr", "6")}), {})
        for two in ((none, goal), (goal, none)):
            self.assertEqual(T.seed_fallback({"a": (two[0], "radarr", "6"), "b": (two[1], "radarr", "6")}), {H: (None, 60, "Ix")})

    def test_a_season_pack_needs_sonarrs_own_goal_for_packs(self):
        # Sonarr 4+: seedCriteria.seasonPackSeedTime (v5 also a ratio) beside the normal goal
        class Cli:
            def get(self, path):
                if path == "/indexer":
                    return [{"name": "PT", "fields": [
                        {"name": "seedCriteria.seedRatio", "value": 1.0}, {"name": "seedCriteria.seedTime", "value": 60},
                        {"name": "seedCriteria.seasonPackSeedTime", "value": 7200}]}]
                return [{"downloadId": H.upper(), "sourceTitle": "Show.S01.1080p.WEB.x265-GRP", "data": {"indexer": "PT"}},
                        {"downloadId": "B" * 40, "sourceTitle": "Show.S01E02.1080p.WEB.x265-GRP", "data": {"indexer": "PT"}}]
        got = T.seed_fallback({"sonarr": (Cli(), "sonarr", "4")})
        self.assertEqual(got, {H: (1.0, 7200, "PT"), "b" * 40: (1.0, 60, "PT")})
        # queue cleaning: 2 hours seeded is enough for the episode, not for the pack
        snap, get = {"configured": True, "ok": True}, T.seed_targets_once(Cli())
        t = {"private": False, "progress": 1, "ratio": 2.0, "seeding_time": 7200}
        for name, kept in (("Show.S01.1080p.WEB.x265-GRP", True), ("Show.S01E02.1080p.WEB.x265-GRP", False),
                           ("Show.2026-01-31.1080p.WEB.x265-GRP", False), ("renamed by hand", True)):
            why = T.torrent_keep_reason("PT", dict(t, name=name), snap, {"private_indexers": {}}, get)
            self.assertEqual(why == "below the indexer's seed target", kept, name)

    def test_unreadable_adds_nothing(self):
        class Bad:
            def get(self, path):
                raise OSError("down")
        self.assertEqual(T.seed_fallback({"radarr": (Bad(), "radarr", "6")}), {})


class SeedValue(unittest.TestCase):
    def test_low_earners_listed(self):
        now = time.time()
        ts = {
            "1" * 40: {"name": "idle", "progress": 1, "size": 10e9, "uploaded": 0.1e9, "last_activity": now - 60 * 86400,
                       "completion_on": now - 300 * 86400, "tracker": "udp://x.example:1"},
            "2" * 40: {"name": "busy", "progress": 1, "size": 10e9, "uploaded": 50e9, "last_activity": now - 3600,
                       "completion_on": now - 30 * 86400},
            "3" * 40: {"name": "partial", "progress": 0.5, "size": 10e9, "uploaded": 0},
            "4" * 40: {"name": "other client", "progress": 1, "size": 1e9, "uploaded": 0, "client_kind": "deluge"},
        }
        sv = T.seed_value({"torrents": ts}, now)
        self.assertEqual(sv["finished"], 2)
        self.assertEqual(sv["idle"], 1)
        self.assertEqual([r["name"] for r in sv["low"]], ["idle"])
        self.assertEqual(sv["low"][0]["tracker"], "x.example")

    def test_the_last_seed_is_said_and_comes_last(self):
        """1.3.0 (M3-4): 0 and 250 other seeds gave the same row"""
        now = time.time()
        ts = {str(i) * 40: {"name": n, "progress": 1, "size": 10e9, "uploaded": up, "last_activity": now - 60 * 86400,
                            "completion_on": now - 300 * 86400, **({} if seeds == "absent" else {"num_complete": seeds})}
              for i, (n, up, seeds) in enumerate((("alone", 0, 0), ("only me", 0, 1), ("many", 4e9, 1250), ("unknown", 1e9, -1),
                                                  ("odd", 2e9, True), ("old", 3e9, "absent")))}
        low = T.seed_value({"torrents": ts}, now)["low"]
        self.assertEqual([r["name"] for r in low], ["unknown", "odd", "old", "many", "alone", "only me"])
        self.assertEqual([T.seeds_words(r) for r in low], ["", "", "", "1,250 seeds in the swarm"] + ["no other seed seen"] * 2)
        self.assertIn("num_complete", T.QB_TORRENT_KEYS)
        self.assertEqual(T.seeds_words({}), "")                                  # a report from before 1.3.0

    def test_missing_numbers_skipped(self):
        sv = T.seed_value({"torrents": {"1" * 40: {"progress": 1, "size": None, "uploaded": 5}}})
        self.assertEqual(sv["finished"], 0)


if __name__ == "__main__":
    unittest.main()
