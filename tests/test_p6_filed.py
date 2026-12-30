"""1.0.7: To fix files some rows as fine on its own, each with its reason, in a "Filed as fine (N)" fold of its
section (shown, never counted, never hidden without a word); the upgrade search rests a looping title for 90 days;
a new group whose grab is named as an AI dub starts on LQ, blocked (still the owner's Stage). Offline; made-up names."""
import json, os, sys, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402


def ep(n, mins, season=6, item=40):
    return {"title": "Made Up Toons", "year": 1995, "season": season, "item_id": item, "file_id": 100 + n,
            "file": f"Made.Up.Toons.S06E{n:02d}.mkv", "problems": [f"runs {mins} min, expected about 21 (cut short, "
                                                                     "or a sample)"]}


class Filed(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def items(self, area):
        return [i for i in self.svc.fix_items() if i["area"] == area]

    def setUp(self):
        super().setUp()
        self.svc = self.service(jobs={})

    def test_a_short_season_is_filed_with_the_runtime_note_and_an_odd_episode_stays(self):
        wj(self.state, "import-check.json", {"instances": {"sonarr": {"rows": [
            ep(1, 2), ep(2, 2), ep(3, 3), ep(4, 2), ep(5, 9)]}}})
        rows = self.items("import")
        filed = [i for i in rows if i.get("filed")]
        self.assertEqual(len(filed), 1)
        self.assertIn("Sonarr's runtime for this series is probably wrong", filed[0]["filed"])
        self.assertTrue(filed[0]["info"])
        live = [i for i in rows if S.fix_row_live(i)]
        self.assertEqual(len(live), 1)                        # the 9-minute one keeps its own row and Replace file…
        self.assertEqual(self.svc.fix_counts().get("import"), 1)
        h = S.render_fix(self.svc.fix_items(), area="import")
        self.assertIn("Filed as fine (1)", h)
        self.assertIn("probably wrong, not the files", h)

    def test_old_sd_low_bitrate_is_filed_unless_a_grabbed_copy_never_came(self):
        """1.3.0 (opt-BEST): by what its searches took (test_searches_since), no longer by a near miss"""
        sd = {"title": "Made Up Ghost", "year": 1994, "season": 1, "item_id": 41, "file_id": 9, "file": "g.avi",
              "problems": ["0.80 Mbit/s overall: small for 480p, maybe too small: play a minute of it"]}
        new = dict(sd, title="Made Up Newer", year=2015, item_id=42, file_id=10)
        hd = dict(sd, title="Made Up HD", item_id=43, file_id=11,
                  problems=["1.20 Mbit/s overall: small for 1080p, maybe too small: play a minute of it"])
        two = dict(sd, title="Made Up Two", item_id=44, file_id=12, problems=sd["problems"] + ["no audio track"])

        def filed(**looked):
            old = dict(sd, looked=dict({"n": 0, "since": None, "last": None, "lost": None, "open": None, "new": False, "held": ""},
                                       **looked)) if looked else sd
            wj(self.state, "import-check.json", {"instances": {"sonarr": {"rows": [old, new, hd, two]}}})
            by = {i["what"]: i for i in self.items("import")}
            for k, v in by.items():
                if "Ghost" not in k:
                    self.assertFalse(v.get("filed"), k)
            return next(v for k, v in by.items() if "Ghost" in k).get("filed")
        self.assertEqual(filed(), "An SD file from before 2008. SD is common for a title that old.")    # a report from before
        self.assertIn("No search for a better copy is noted.", filed(n=0))
        self.assertIn("Sonarr took no better copy in 3 searches for this season since October 12, 2026, the last on November 2, 2026.",
                      filed(n=3, since="2026-10-12T12:00:00Z", last="2026-11-02T12:00:00Z"))
        self.assertIn("leaves this file alone", filed(held="skipped by you until Dec 30"))
        self.assertFalse(filed(n=2, since="2026-10-12T12:00:00Z", lost="2026-10-12T12:00:00Z"))
        # a release that was turned down says nothing of the file: the row stays filed
        wj(self.state, "search-report.json", {"snoozed": [{"key": "sonarr:41:1", "near": [["too small", 2]],
                                                           "next": time.time() + 99}]})
        self.assertTrue(filed(n=0))

    def test_audio_in_the_original_language_is_filed(self):
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [
            {"title": "Made Up Sword", "year": 2001, "item_id": 5, "file_id": 7, "file": "s.mkv", "orig": "Japanese",
             "problems": ["audio is jpn; wanted English"]},
            {"title": "Made Up Dub", "year": 2001, "item_id": 6, "file_id": 8, "file": "d.mkv", "orig": "English",
             "problems": ["audio is fre; wanted English"]},
            {"title": "Made Up Old", "year": 2001, "item_id": 9, "file_id": 10, "file": "o.mkv",
             "problems": ["audio is jpn; wanted English"]}]}}})
        by = {i["what"]: i for i in self.items("language")}
        self.assertIn("original language (Japanese)", by["Made Up Sword (2001)"]["filed"])
        self.assertFalse(by["Made Up Dub (2001)"].get("filed"))
        self.assertFalse(by["Made Up Old (2001)"].get("filed"))          # an older report without "orig": a row
        self.assertEqual(self.svc.fix_counts().get("language"), 2)

    def test_english_not_first_rows_share_one_tip(self):
        rows = [{"title": f"Made Up Night {k}", "year": 1990 + k, "item_id": 20 + k, "file_id": 30 + k,
                 "file": f"n{k}.mkv", "orig": "English",
                 "problems": ["first audio track is hin (hin/eng); players start with it"]} for k in range(3)]
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": rows}}})
        lang = self.items("language")
        live = [i for i in lang if S.fix_row_live(i)]
        self.assertEqual(len(live), 1)
        self.assertIn("3 titles: English is in the file, just not first", live[0]["what"])
        self.assertIn("preferred audio language", live[0]["fix"])
        # 1.0.8 B1: the three are the group row's members (notes, counted by the group row), not filed as fine
        self.assertEqual(sum(1 for i in lang if i.get("grouped") == live[0]["id"] and i.get("info")), 3)
        self.assertEqual(live[0]["members"], [i["id"] for i in lang if i.get("grouped")])
        h = S.render_fix(self.svc.fix_items(), area="language")
        self.assertNotIn("Filed as fine", h)
        self.assertIn("See the 3 titles", h)
        # one title alone keeps its own row (a tip for one is no shorter)
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": rows[:1]}}})
        self.assertEqual([bool(i.get("grouped") or i.get("members")) for i in self.items("language")], [False])

    def test_a_section_with_only_filed_rows_still_shows_them(self):
        wj(self.state, "import-check.json", {"instances": {"sonarr": {"rows": [ep(1, 2), ep(2, 2), ep(3, 2)]}}})
        h = S.render_fix(self.svc.fix_items(), tab="problems")
        self.assertIn("Filed as fine (1)", h)
        self.assertIn("(0 to do)", h)

    def test_a_looping_title_resting_is_filed(self):
        wj(self.state, "upgrades.json", {"instances": {"radarr": {"app": "radarr", "flagged": [
            {"instance": "radarr", "key": "m1", "title": "Made Up Loop", "item": 7, "year": 1999, "season": None,
             "flags": ["score went down"], "imports": 3, "chain": []}]}}})
        self.assertFalse(any(i.get("filed") for i in self.items("loops")))
        wj(self.state, "search-report.json", {"snoozed": [{"key": "radarr:7:", "loop_rest": "2 downgrades or swaps",
                                                           "next": time.time() + 30 * 86400}]})
        rows = self.items("loops")
        self.assertIn("Rested until", rows[0]["filed"])
        self.assertIn("pick a release yourself if you care", rows[0]["filed"].lower())

    def test_an_ai_dub_group_starts_on_lq_blocked(self):
        wj(self.state, "groups-report.json", {"groups": [
            {"group": "KQZ", "grabs": 1, "example": "Made.Up.S01E08.1080p.WEB.MULTi.Ai.x265-KQZ", "instances": ["sonarr"],
             "ai_dub": "Made.Up.S01E08.1080p.WEB.MULTi.Ai.x265-KQZ"},
            {"group": "PLN", "grabs": 1, "example": "Made.Up.S01E09.1080p.WEB.x265-PLN", "instances": ["sonarr"]}],
            "new": ["KQZ", "PLN"]})
        by = {i["what"]: i for i in self.items("newgroups")}
        self.assertIn("AI dub (MULTi.Ai)", by["KQZ"]["detail"])
        self.assertEqual(by["KQZ"]["stage"].get("default"), "lq")
        self.assertEqual(by["KQZ"]["stage"]["label"], S.LQ_STAGE)
        self.assertEqual(by["KQZ"]["stage"]["action"], "/changes/move")   # staging only: the owner's press
        self.assertNotEqual(by["PLN"]["stage"].get("default"), "lq")


class Arrtool(unittest.TestCase):
    def test_ai_dub_markers(self):
        for t, want in (("A.S01E08.1080p.WEB.MULTi.Ai.x265-KQZ", "MULTi.Ai"), ("A.2020.AI.Dubbed.1080p", "AI.Dubbed"),
                        ("A.2020.1080p.AI.x265-X", "AI"), ("A.2020.AI-DUB.1080p", "AI-DUB")):
            self.assertEqual(T.ai_dub_marker(t), want, t)
        for t in ("Ai.no.Kusabi.1992.DVD", "Movie.2020.1080p.x264-AIR", "Mail.2020", "A.I.Rising.2018.1080p"):
            self.assertEqual(T.ai_dub_marker(t), "", t)

    def test_loop_events(self):
        down = {"change": "down", "release": "A.2020.1080p-AAA"}
        self.assertEqual(T.loop_events([{"change": "new", "release": "A.2020-AAA"}, {"change": "up", "release":
                                         "A.2020-BBB"}, {"change": "same", "release": "A.2020-AAA"}]), 1)   # a swap
        self.assertEqual(T.loop_events([{"change": "up", "release": "A-AAA"}, down, down]), 2)
        self.assertEqual(T.loop_events([{"change": "up", "release": "A-AAA"}, {"change": "up", "release": "A-BBB"}]),
                         0)

    def test_rest_looping_uses_the_sweep_skip_and_stop_skipping_holds(self):
        import tempfile, types
        d = tempfile.mkdtemp()
        model = types.SimpleNamespace(state_dir=d)
        orig = T.state_path
        T.state_path = lambda m, *p: os.path.join(d, *p)
        self.addCleanup(setattr, T, "state_path", orig)
        last = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 86400))
        chain = [{"change": "new", "release": "A-AAA", "date": "2026-01-01T00:00:00Z"},
                 {"change": "down", "release": "A-BBB", "date": "2026-01-02T00:00:00Z"},
                 {"change": "down", "release": "A-CCC", "date": last}]
        with open(os.path.join(d, "upgrades.json"), "w") as fh:
            json.dump({"instances": {"radarr": {"flagged": [{"item": 7, "season": None, "chain": chain}],
                                                "app": "radarr"},
                                     "sonarr": {"flagged": [{"item": 8, "season": 2, "chain": chain[:2]}]}}}, fh)
        meta = {"radarr:9:": {"manual": "30", "next": 1}}
        now = time.time()
        self.assertEqual(T.rest_looping(model, meta, now), ["radarr:7:"])
        m = meta["radarr:7:"]
        self.assertGreater(m["next"], now + 88 * 86400)
        self.assertIn("2 downgrades or swaps", m["loop_rest"])
        self.assertIn("pick a release yourself", T.plan_skip(
            {"instance": "radarr", "id": 7, "season": "", "lane": "cutoff"}, meta, {}, None, set(), {}, now))
        # Stop skipping (next 0, loop_rest gone) holds: the same loop never puts it back to sleep
        m.update(next=0)
        m.pop("loop_rest")
        self.assertEqual(T.rest_looping(model, meta, now), [])
        # the owner's own Skip stands
        meta2 = {"radarr:7:": {"manual": "7", "next": 5}}
        self.assertEqual(T.rest_looping(model, meta2, now), [])
        self.assertEqual(meta2["radarr:7:"]["next"], 5)


if __name__ == "__main__":
    unittest.main()
