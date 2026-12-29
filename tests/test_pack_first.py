"""1.0.10: sweep.skip_file_only's pack first. On Sonarr, a season in the x264 or cf_score lane with only some of its
files flagged by the last audit is searched for a season pack first (GET /release, then POST /release for the best
approved full-season pack, its own gate and journal), and with none, one EpisodeSearch with only the unflagged
episodes; never a SeasonSearch. Every file flagged: skipped as before. A season it can't map: skipped whole. Offline;
made-up fakes. Run: python3 -m unittest tests.test_pack_first -v"""
import json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402
import test_sweep_batch_checks as SB  # noqa: E402

SW = {"skip_specials": True}
# Example Keep Show (Sonarr series 1), season 1: x264 files 21 (E01) and 22 (E02), plus 23 (E03) added here
EPISODES = [{"id": 101, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 1, "episodeFileId": 21, "monitored": True},
            {"id": 102, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 2, "episodeFileId": 22, "monitored": True},
            {"id": 103, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 3, "episodeFileId": 23, "monitored": True}]
PACK = "Example.Keep.Show.S01.1080p.BluRay.x265-Tigole"


def rel(title, score, full=True, approved=True, guid=None, weight=1, season=1):
    return {"title": title, "customFormatScore": score, "approved": approved, "fullSeason": full,
            "seasonNumber": season, "guid": guid or ("g-" + title), "indexerId": 4, "releaseWeight": weight}


class Base(RV.Base):
    def setUp(self):
        super().setUp()
        self.model.c["sweep"] = dict(SW)
        self.sonarr.files.append({"id": 23, "seriesId": 1, "seasonNumber": 1, "size": 1.0e9,
                                  "releaseGroup": "LEGACY264", "relativePath": "Season 1/Example Keep Show - S01E03.mkv",
                                  "mediaInfo": I.mi("x264", "AC3", "1:00:00")})
        self.sonarr.episodes = [dict(e) for e in EPISODES]
        self.flag([21])
        self.on(True)

    def flag(self, file_ids, item=1, season=1, rows=None):
        rows = rows if rows is not None else [{"item": item, "title": "Example Keep Show", "season": season,
                                               "file_id": f, "formats": [["MP4", -500]], "gap": 500}
                                              for f in file_ids]
        os.makedirs(self.model.state_dir, exist_ok=True)
        T.write_json_atomic(T.state_path(self.model, T.FILE_ONLY_FILE), {
            "at": T.now().isoformat(timespec="seconds"),
            "instances": {"sonarr": {"app": "sonarr", "count": len(rows), "rows": rows, "unchecked": 0}}})

    def on(self, value):
        """sweep.skip_file_only in memory and in the config file the re-check reads"""
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        c.setdefault("sweep", {}).update(SW)
        if value is None:
            c["sweep"].pop("skip_file_only", None)
            self.model.c["sweep"].pop("skip_file_only", None)
        else:
            c["sweep"]["skip_file_only"] = value
            self.model.c["sweep"]["skip_file_only"] = value
        p = os.path.join(self.tmp, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        self.model.config_path = p

    def plan(self):
        sw = dict(self.model.c["sweep"])
        return T.sweep_plan(self.model, {"sonarr": self.clients["sonarr"]}, sw, {}, {},
                            file_only=T.file_only_skip_list(self.model, sw))

    def row(self, plan=None):
        plan = plan or self.plan()
        (r,) = [r for rs in plan.values() for r in rs if r["id"] == 1 and r["season"] == 1]
        return r

    def search(self, r, near=None):
        self.sonarr.journal = T.SummaryJournal(os.path.join(self.tmp, "j.jsonl"))
        return T.search_target(self.model, self.clients["sonarr"][0], "sonarr", r, {} if near is None else near)

    def journal(self):
        p = os.path.join(self.tmp, "j.jsonl")
        if not os.path.exists(p):
            return []
        with open(p) as fh:
            return [json.loads(x) for x in fh]


class Plan(Base):
    def test_partial_season_is_pack_first_with_only_unflagged_episodes(self):
        r = self.row()
        self.assertEqual(r["skip"], "")
        self.assertFalse(r.get("file_only_skip"))
        self.assertEqual(r["pack_first"]["episodes"], [102, 103])
        self.assertEqual(r["pack_first"]["numbers"], [2, 3])
        self.assertEqual(r["pack_first"]["flagged"], [21])
        self.assertIn(T.PACK_FIRST_WORDS, T.pack_first_words(r))
        self.assertIn("E02, E03", T.pack_first_words(r))
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 0)         # planning asks no indexer

    def test_every_file_flagged_is_skipped_as_before(self):
        self.flag([21, 22, 23])
        r = self.row()
        self.assertIn("(sweep.skip_file_only)", r["skip"])
        self.assertTrue(r["file_only_skip"])
        self.assertNotIn("pack_first", r)
        self.assertNotIn("whole season", r["skip"])

    def test_unmappable_rows_skip_the_whole_season_with_words(self):
        cases = [([{"item": 1, "season": 1, "formats": [["MP4", -500]]}], "the audit's list doesn't name the flagged file"),
                 ([{"item": 1, "season": 1, "file_id": 99, "formats": [["MP4", -500]]}],
                  "a flagged file is no longer in the season (run audit for a fresh list)")]
        for rows, words in cases:
            self.flag(None, rows=rows)
            r = self.row()
            self.assertIn("the whole season is skipped: " + words, r["skip"])
            self.assertTrue(r["file_only_skip"])
            self.assertNotIn("pack_first", r)
        # episodes that can't be read: skipped whole too
        self.flag([21])
        orig = self.sonarr.get
        self.sonarr.get = lambda p, _o=orig: (_ for _ in ()).throw(OSError("down")) if p.startswith("/episode?") \
            else _o(p)
        r = self.row()
        self.assertIn("the whole season is skipped: its episodes can't be read (OSError)", r["skip"])
        self.sonarr.get = orig
        # an unflagged file with no monitored episode left
        for e in self.sonarr.episodes:
            e["monitored"] = e["id"] == 101
        self.assertIn("none of its unflagged files has a monitored episode", self.row()["skip"])

    def test_off_is_the_old_behavior_exactly(self):
        self.on(None)
        r = self.row()
        self.assertEqual(r["skip"], "")
        self.assertNotIn("pack_first", r)
        self.assertNotIn(("GET", "/episode"), [(m, p.split("?")[0]) for m, p in getattr(self.sonarr, "calls", [])])
        self.search(r)
        self.assertEqual(self.sonarr.commands, [{"name": "SeasonSearch", "seriesId": 1, "seasonNumber": 1}])
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 0)

    def test_radarr_is_unchanged(self):
        r = {"instance": "radarr", "app": "radarr", "id": 1, "season": "", "lane": "x264"}
        fo = {"keys": {("radarr", 1, ""): [{"file_id": 11, "formats": [["MP4", -500]]}]}, "error": ""}
        self.assertIsNone(T.file_only_season_split(fo, r))
        self.assertIn("(sweep.skip_file_only)", T.file_only_apply(fo, r, None))
        self.assertNotIn("pack_first", r)


class Search(Base):
    def test_pack_found_is_grabbed_journal_first_with_the_exact_body(self):
        self.sonarr.releases = [rel("Example.Keep.Show.S01E02.1080p.WEB.x265-Tigole", 9000, full=False),
                                rel(PACK, 2700, weight=2), rel("Example.Keep.Show.S01.1080p.WEB.x265-Other", 2700,
                                                               weight=1),
                                rel("Example.Keep.Show.S01.2160p.x265-Better", 5000, approved=False),
                                rel("Example.Keep.Show.S02.1080p.x265-Wrong", 6000, season=2)]
        r = self.row()
        seen = []
        orig = self.sonarr.post
        self.sonarr.post = lambda p, b, _o=orig: (seen.append(len(self.journal())), _o(p, b))[1]
        note, grabbed, pending = self.search(r)
        self.assertEqual(grabbed, "Example.Keep.Show.S01.1080p.WEB.x265-Other")     # ties: the arr's own order
        self.assertFalse(pending)
        self.assertEqual(self.sonarr.release_grabs, [{"guid": "g-" + grabbed, "indexerId": 4}])
        self.assertEqual(self.sonarr.commands, [])                                  # no season or episode search
        self.assertEqual(seen, [1])                                                 # the attempt row came first
        j = self.journal()
        self.assertEqual([x["phase"] for x in j], ["attempt", "ok"])
        self.assertEqual({x["kind"] for x in j}, {"pack-first"})
        b = j[0]["body"]
        self.assertEqual((b["seriesId"], b["season"], b["release"], b["indexerId"], b["score"]), (1, 1, grabbed, 4, 2700))
        self.assertNotIn("g-", json.dumps(j))                                       # never the guid itself
        self.assertEqual(len(b["guid_sha"]), 16)
        self.assertIsNone(getattr(self.sonarr, "pack_grab", None))                  # unbound after the send
        self.assertIn("grabbed season pack", note)

    def test_no_pack_sends_one_episode_search_with_only_unflagged_ids(self):
        self.sonarr.releases = [rel("Example.Keep.Show.S01E02.1080p.x265-Tigole", 2700, full=False),
                                rel(PACK, 2700, approved=False)]
        r = self.row()
        note, grabbed, pending = self.search(r)
        self.assertEqual(self.sonarr.commands, [{"name": "EpisodeSearch", "episodeIds": [102, 103]}])
        self.assertNotIn("SeasonSearch", json.dumps(self.sonarr.commands))
        self.assertEqual(getattr(self.sonarr, "release_grabs", []), [])
        self.assertTrue(pending)
        self.assertIsNone(grabbed)
        self.assertTrue(r["pack_first_episodes_sent"])
        self.assertIn("searched 2 unflagged episode(s)", note)

    def test_one_or_two_unflagged_episodes_still_go_pack_first(self):
        self.flag([21, 22])
        r = self.row()
        self.assertEqual(r["pack_first"]["episodes"], [103])
        self.sonarr.releases = []
        self.search(r)
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 1)
        self.assertEqual(self.sonarr.commands, [{"name": "EpisodeSearch", "episodeIds": [103]}])

    def history(self, **files):
        """the grab history's cache: {file id: the release it was grabbed as}"""
        T.write_json_atomic(T.state_path(self.model, T.PROV_FILE), {"schema": 1, "instances": {"sonarr": {
            "app": "sonarr", "imports": {str(i): [1, 1000 + i, 5, "Search", int(f[1:]), "x", 5, name]
                                         for i, (f, name) in enumerate(files.items())}}}})

    def test_the_pack_its_files_came_from_is_not_grabbed_again(self):
        """1.3.0 (opt-1002): only when each file of the season is on record as exactly that release"""
        other = "Example.Keep.Show.S01.1080p.BluRay.x265-Other"
        for tier in (None, "tigole"):
            self.model.dec["sweep_min_tier"] = tier
            for files, first in ((dict(f21=PACK, f22=PACK.upper(), f23=PACK), False), (dict(f21=PACK, f22=PACK), True),
                                 (dict(f21=PACK, f22=PACK, f23=other), True), (dict(f21=PACK, f22=PACK, f23=None), True), ({}, True),
                                 (dict(f21=PACK, f22=PACK, f99=PACK), True)):
                with self.subTest(tier=tier, files=files):
                    self.history(**files)
                    self.sonarr.releases = [rel(PACK, 2700)]
                    self.assertEqual(self.search(self.row())[1], PACK if first else None)
        self.model.dec["sweep_min_tier"] = None
        self.history(f21=PACK, f22=PACK, f23=PACK)
        self.sonarr.releases, self.sonarr.commands, self.sonarr.release_grabs = [rel(PACK, 2700), rel(other, 2600, weight=2)], [], []
        r = self.row()                                                  # no lower pack, no single episodes
        self.assertEqual(self.search(r), ("pack-first: nothing grabbed, the best season pack is the one its files came from", None, False))
        self.assertEqual((self.sonarr.commands, self.sonarr.release_grabs, r["same"]), ([], [], True))
        self.assertFalse(r.get("pack_first_episodes_sent"))             # so only the look counts against the limits
        self.sonarr.releases.append(rel(other, 2800, guid="up"))        # a higher one is taken as before
        self.assertEqual(self.search(self.row())[1], other)

    def test_sweep_min_tier_picks_the_pack_then_falls_back(self):
        self.model.dec["sweep_min_tier"] = "tigole"
        self.sonarr.releases = [rel("Example.Keep.Show.S01.1080p.WEB.x264-NTb", 9000), rel(PACK, 2700)]
        note, grabbed, _ = self.search(self.row())
        self.assertEqual(grabbed, PACK)                                 # the higher score is under the rank
        self.sonarr.release_grabs = []
        self.sonarr.releases = [rel("Example.Keep.Show.S01.1080p.WEB.x264-NTb", 9000)]
        note, grabbed, pending = self.search(self.row())
        self.assertIsNone(grabbed)
        self.assertTrue(pending)
        self.assertEqual(self.sonarr.release_grabs, [])                 # no pack below the rank is grabbed
        # the owner's call (1.0.10): the unflagged episodes are still searched, not held for a pack
        self.assertEqual(self.sonarr.commands, [{"name": "EpisodeSearch",
                                                 "episodeIds": self.row()["pack_first"]["episodes"]}])
        self.assertIn("no season pack at the minimum rank; searched", note)
        self.assertEqual(T.pack_first_searches(self.model, self.row()), 3)      # the pack, two episodes

    def test_recheck_holds_before_anything_is_sent(self):
        r = self.row()
        self.sonarr.releases = [rel(PACK, 2700)]
        self.on(False)                                   # the owner turned it off on the page meanwhile
        with self.assertRaises(T.PackFirstHeld) as cm:
            self.search(r)
        self.assertIn("sweep.skip_file_only is no longer on", str(cm.exception))
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 0)
        self.on(True)
        self.sonarr.files.append({"id": 24, "seriesId": 1, "seasonNumber": 1, "releaseGroup": "X",
                                  "mediaInfo": I.mi("x265", "AC3")})
        with self.assertRaises(T.PackFirstHeld) as cm:
            self.search(r)
        self.assertIn("the season's files changed since the plan", str(cm.exception))
        self.sonarr.files.pop()
        self.flag([22])
        with self.assertRaises(T.PackFirstHeld) as cm:
            self.search(r)
        self.assertIn("the audit's file-only list changed", str(cm.exception))
        self.assertEqual(getattr(self.sonarr, "release_grabs", []) + self.sonarr.commands, [])

    def test_a_season_unmonitored_since_the_plan_is_not_searched(self):
        r = self.row()
        self.sonarr.episodes[1]["monitored"] = False             # episode 102: the search names only 103
        self.sonarr.releases = []
        self.search(r)
        self.assertEqual(self.sonarr.commands, [{"name": "EpisodeSearch", "episodeIds": [103]}])
        self.sonarr.commands.clear()
        r, asked = self.row(), self.sonarr.release_calls
        show = next(s for s in self.sonarr.items if s["id"] == 1)
        next(s for s in show["seasons"] if s["seasonNumber"] == 1)["monitored"] = False
        with self.assertRaises(T.PackFirstHeld) as cm:
            self.search(r)
        self.assertIn("its season is no longer monitored", str(cm.exception))
        self.assertEqual((self.sonarr.release_calls, self.sonarr.commands), (asked, []))

    def test_recheck_right_before_the_grab(self):
        r = self.row()
        self.sonarr.releases = [rel(PACK, 2700)]
        calls = []

        def recheck():
            calls.append(1)
            return "" if len(calls) == 1 else "sweep.skip_file_only is no longer on"
        note, grabbed, _ = T.search_target(self.model, self.sonarr, "sonarr", r, {}, recheck=recheck)
        self.assertEqual(len(calls), 2)
        self.assertIsNone(grabbed)
        self.assertEqual(getattr(self.sonarr, "release_grabs", []), [])
        self.assertIn("not grabbed (sweep.skip_file_only is no longer on)", note)

    def test_no_journal_no_grab(self):
        r = self.row()
        self.sonarr.releases = [rel(PACK, 2700)]
        self.sonarr.journal = None
        with self.assertRaises(T.Abort):
            T.search_target(self.model, self.clients["sonarr"][0], "sonarr", r, {})
        self.assertEqual(getattr(self.sonarr, "release_grabs", []), [])


class Gate(unittest.TestCase):
    def client(self, app="sonarr", protect=False):
        c = T.Client("http://fake", "k", app, "tv", protect)
        c.sent = []
        c._send = lambda m, p, d: c.sent.append((m, p, json.loads(d) if d else None)) or {}
        return c

    def test_exact_shape_only_while_bound(self):
        body = {"guid": "abc", "indexerId": 3}
        c = self.client()
        c.pack_grab = dict(body)
        c.post("/release", dict(body))
        self.assertEqual(c.sent, [("POST", "/release", body)])
        for m, p, b in (("POST", "/release", {"guid": "other", "indexerId": 3}),
                        ("POST", "/release", dict(body, extra=1)),
                        ("POST", "/command", {"name": "SeasonSearch", "seriesId": 1, "seasonNumber": 1}),
                        ("PUT", "/release", dict(body))):
            with self.assertRaises(T.Abort):
                c._req(m, p, b)
        for bad in ({"guid": "", "indexerId": 3}, {"guid": "abc", "indexerId": "3"},
                    {"guid": "x" * (T.SAFE_GUID_MAX + 1), "indexerId": 3}):
            c.pack_grab = dict(bad)
            with self.assertRaises(T.Abort):
                c.post("/release", dict(bad))
        self.assertEqual(len(c.sent), 1)

    def test_never_on_radarr_a_protected_library_or_the_page(self):
        body = {"guid": "abc", "indexerId": 3}
        for c in (self.client("radarr"), self.client(protect=True)):
            c.pack_grab = dict(body)
            self.assertFalse(c._pack_grab_write("POST", "/release", dict(body)))
            with self.assertRaises(T.Abort):
                c.post("/release", dict(body))
        c = self.client()
        c.safe_actions = True
        c.pack_grab = dict(body)
        self.assertFalse(c._pack_grab_write("POST", "/release", dict(body)))

    def test_the_protected_library_sweep_gate_never_takes_a_grab(self):
        c = self.client(protect=True)
        c.sweep_search = True
        self.assertFalse(c._sweep_search_write("POST", "/release", {"guid": "abc", "indexerId": 3}))

    def test_documented_in_write_gates(self):
        with open(os.path.join(os.path.dirname(HERE), "docs", "write-gates.md")) as fh:
            doc = fh.read()
        for w in ("_pack_grab_write", "sweep_pack_grab", "pack-first", "never a `SeasonSearch`"):
            self.assertIn(w, doc)


class Preview(Base):
    def test_preview_shows_pack_first_and_asks_no_indexer(self):
        rc, out = self.run_cmd(T.cmd_sweep, apply=False, preview=10, probe=None, batch=None, pause=None,
                               only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertIn("== pack first (sweep.skip_file_only): 1 season(s)", out)
        self.assertIn(T.PACK_FIRST_WORDS, out)
        self.assertIn("episode(s) E02, E03 (1 flagged file(s) left out, never a season search)", out)
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 0)
        self.assertEqual(self.sonarr.commands, [])
        self.assertEqual(getattr(self.sonarr, "release_grabs", []), [])

    def test_why_not_says_pack_first(self):
        r = T.why_not(self.model, {"sonarr": self.clients["sonarr"]}, "Example Keep Show")
        (t,) = [x for x in r["titles"][0]["targets"] if x["lane"] == "x264"]
        self.assertEqual(t["skip"], "")
        self.assertIn(T.PACK_FIRST_WORDS, t["pack_first"])


class Loop(SB._Sweep):
    """the run loop with the real search_target: caps count a pack-first season as the interactive search and one for each episode"""
    EPS = [102]

    def hook(self, plan):
        self.sonarr.items[0]["qualityProfileId"] = 1        # one that allows upgrades: looked at again before each search (1.3.0)
        for rs in plan.values():
            for r in rs:
                r["skip"] = "not in this test"
        plan["x264"].append({"instance": "sonarr", "app": "sonarr", "id": 1, "title": "Example Keep Show",
                             "season": 1, "gbh": 2.0, "lane": "x264", "gain": 1, "score": None, "last_search": None,
                             "path": None, "reason": "x264 file", "files": [21, 22], "season_files": [21, 22],
                             "skip": "", "pack_first": {"files": [22], "flagged": [21], "episodes": self.EPS,
                                                        "numbers": [2]}})

    def run_loop(self, releases=(), **sw):
        self.sonarr.releases = list(releases)
        self.sonarr.episodes = [dict(e) for e in EPISODES]
        with mock.patch.object(T, "pack_first_recheck", lambda model, cli, r: ""):
            return self.sweep(search=T.search_target, plan_hook=self.hook, **dict({"skip_keep": False}, **sw))   # a Keep title

    def test_failover_counts_two_searches(self):
        out = self.run_loop()
        self.assertIn("pack-first: no season pack; searched 1 unflagged episode(s)", out)
        self.assertIn({"name": "EpisodeSearch", "episodeIds": [102]}, self.sonarr.commands)
        self.assertNotIn("SeasonSearch", json.dumps(self.sonarr.commands))
        with open(self.st_path) as fh:
            st = json.load(fh)
        keys = [k for k in st if k.startswith("sonarr:")]
        self.assertEqual(len(keys), 2, st)
        self.assertEqual(T.searches_today(st), 2)

    def test_two_episodes_count_three_and_a_grabbed_pack_one(self):
        self.EPS = [102, 103]
        for releases, n in (([], 3), ([rel(PACK, 2700)], 1)):
            self.run_loop(releases)
            with open(self.st_path) as fh:
                self.assertEqual(T.searches_today(json.load(fh)), n, releases)
            os.remove(self.st_path)

    def test_cap_needs_room_for_both(self):
        self.seed_state(1)
        out = self.run_loop(max_searches_per_hour=2)
        self.assertIn("searches in the last hour (limit 2)", out)
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 0)
        self.assertNotIn("EpisodeSearch", json.dumps(self.sonarr.commands))

    def test_a_held_season_is_not_counted(self):
        self.sonarr.releases = []
        with mock.patch.object(T, "pack_first_recheck", lambda model, cli, r: "sweep.skip_file_only is no longer on"):
            out = self.sweep(search=T.search_target, plan_hook=self.hook, skip_keep=False)
        self.assertIn("pack-first held, nothing sent", out)
        st = {}
        if os.path.exists(self.st_path):
            with open(self.st_path) as fh:
                st = json.load(fh)
        self.assertFalse([k for k in st if k.startswith("sonarr:")], st)
        self.assertEqual(getattr(self.sonarr, "release_calls", 0), 0)


if __name__ == "__main__":
    unittest.main()
