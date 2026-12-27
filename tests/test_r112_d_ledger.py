"""1.1.2 batch D, item 2: Replaced with worse is judged on today's file, and says who scored what.

R04-3 / R06-4: the ledger's "by" (the arr's own record, or this tool's rules) is carried to the row and worded by it,
never "today's" for the arr's import scores. F3-05: the file on disk now, scored from the audit's file snapshot (no
arr call), files a row as fine when it scores at least the copy it replaced, and To fix leaves it out of "to do".
R04-7: a track tagged "any" names no language. Offline; made-up titles only."""
import datetime, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_fix_rows as B1  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY, Cli, chain, ev  # noqa: E402

LIBS = {"radarr": {"app": "radarr"}}


class LedgerSaysWhoScored(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def test_by_arr_is_worded_as_the_arrs_record(self):
        h = chain(1875, 1080)
        h[-1]["downloadId"] = "ABC"
        h.append(ev("grabbed", 9, "Oak.Tree.2020.1080p.x265-G1", 70, downloadId="ABC"))
        _, items = T.upgrade_ledger(self.model, "radarr", Cli(h, [{"id": 4, "minUpgradeFormatScore": 1}]),
                                    "radarr", 30)
        self.assertEqual(len(items), 1)
        pick = S.loop_chain_pick(items[0])
        self.assertEqual(pick["by"], "arr")
        html = S.loop_pair_html(pick)
        self.assertIn("scored the release 70 at the grab and the file 1,080 at import (its own record)", html)
        self.assertNotIn("today&#x27;s", html)
        self.assertIn("<span class=wnl>Before</span>", html)
        self.assertIn("<span class=wnl>Now</span>", html)

    def test_by_tool_is_worded_as_todays_rules(self):
        h = [ev("movieFileDeleted", 9, "Oak.Tree.2020.1080p.BluRay.x265-QxR.mkv", None, "Upgrade"),
             ev("downloadFolderImported", 10, "Oak.Tree.2020.720p.HDTV.x264-LOL")]
        _, items = T.upgrade_ledger(self.model, "radarr", Cli(h, [{"id": 4, "minUpgradeFormatScore": 1}]),
                                    "radarr", 30)
        self.assertEqual(len(items), 1)
        pick = S.loop_chain_pick(items[0])
        self.assertEqual(pick["by"], "tool")
        self.assertIn("by today&#x27;s rules, as the file it became", S.loop_pair_html(pick))

    def test_the_file_now_is_scored_from_the_snapshot_and_only_a_newer_one(self):
        h = chain(1875, 1080)
        _, items = T.upgrade_ledger(self.model, "radarr", Cli(h, [{"id": 4, "minUpgradeFormatScore": 1}]),
                                    "radarr", 30)
        f = {"item": 1, "title": "Oak Tree", "name": "Oak.Tree.2020.1080p.BluRay.x265-QxR",
             "file": "Oak.Tree.2020.1080p.BluRay.x265-QxR.mkv", "group": "QxR", "size": 6 * 1024 ** 3,
             "res": 1080, "codec": "x265", "profile": ""}
        now = datetime.datetime.now().isoformat(timespec="seconds")
        snap = {"at": now, "instances": {"radarr": {"app": "radarr", "files": [f]}}}
        T.flagged_now_scores(self.model, "radarr", "radarr", items, snap)
        want = T.ladder_file_scores(self.model, "radarr", [f])[0][1]
        self.assertEqual(items[0]["now_score"], want)
        self.assertEqual(items[0]["now_file"], "Oak.Tree.2020.1080p.BluRay.x265-QxR.mkv")
        # a snapshot from before the newest import holds the copy before it: no now score
        fresh = [dict(it, chain=[dict(c) for c in it["chain"]]) for it in items]
        for it in fresh:
            it.pop("now_score", None)
        old = {"at": "2020-01-01T00:00:00", "instances": snap["instances"]}
        T.flagged_now_scores(self.model, "radarr", "radarr", fresh, old)
        self.assertNotIn("now_score", fresh[0])
        # a Read only library is never scored
        ro = [dict(items[0])]
        ro[0].pop("now_score")
        T.flagged_now_scores(self.model, "radarr-4k", "radarr", ro, {"at": now, "instances": {
            "radarr-4k": {"files": [f]}}})
        self.assertNotIn("now_score", ro[0])

    def test_an_episode_is_matched_by_its_number(self):
        self.assertTrue(T._file_holds_episode("Show.S03E11E12.1080p-X.mkv", 3, 12))
        self.assertTrue(T._file_holds_episode("Show S03E11-E12.mkv", 3, 11))
        self.assertFalse(T._file_holds_episode("Show.S03E11.mkv", 3, 1))
        self.assertFalse(T._file_holds_episode("Show.S13E11.mkv", 3, 11))

    def test_every_multi_episode_style_holds_its_middle_episode(self):
        """1.1.10: a range (S03E01-03) was read as its first episode, so a flagged episode 2 counted as gone"""
        for x in ("S03E01-02-03", "S03E01.S03E02.S03E03", "S03E01E02E03", "S03E01-E02-E03", "S03E01-03", "S03E01-E03"):
            self.assertTrue(all(T._file_holds_episode(f"Show - {x} - A 1080p.mkv", 3, e) for e in (1, 2, 3)), x)
            f = {"season": 3, "name": f"Show - {x} - A 1080p.mkv"}
            inst = {"read_at": "2026-12-01", "files": [f], "unsure": []}
            gone = [T.file_gone(inst, "sonarr", {"item": 5, "title": f"Show S03E0{e}"}, [f]) for e in (1, 2, 3, 4)]
            self.assertEqual(gone[:3], [False] * 3, x)

    def test_a_file_that_may_hold_the_episode_is_not_gone(self):
        """1.2.1: "S03E01 und 02" was read as episode 1 alone, so a warning about episode 2 went away"""
        for x, want in (("S03E01 und 02", [False, False, True]), ("S03E01 1080p + 02", [False, False, True]),
                        ("S03E01 - Chapter 9", [False, True, True]), ("S03E01", [False, True, True])):
            f = {"season": 3, "name": f"Show - {x}.mkv"}
            inst = {"read_at": "2026-12-01", "files": [f], "unsure": []}
            self.assertEqual([T.file_gone(inst, "sonarr", {"item": 5, "title": f"Show S03E0{e}"}, [f]) for e in (1, 2, 3)], want, x)


def flagged(now=None, old=1875, new=1080, old_now=None):
    it = {"title": "Made Up Moana", "item": 7, "key": 7, "flags": ["score went down"],
          "chain": [{"date": "2026-12-16T10:00:00Z", "release": "Made.Up.Moana.x264-AAA", "score": new,
                     "old_score": old, "change": "down", "tier": "(no rank)", "old_tier": "x264 Tier 3",
                     "old": "Made.Up.Moana.mkv", "by": "arr"}]}
    if now is not None:
        it.update(now_score=now, now_file="Made.Up.Moana.x265-QxR.mkv")
    if old_now is not None:
        it["chain"][0]["old_now_score"] = old_now      # R2-E (S07-02): the replaced copy by this tool's rules
    return it


class FileNowHigher(B1.Base):
    def report(self, *items):
        wj(self.state, S.REPORTS["upgrades"], {"at": "2026-12-16T12:00:00", "days": 30, "instances": {
            "radarr": {"app": "radarr", "flagged": list(items)}}})

    def test_the_kind_verdict_and_pair(self):
        pick = S.loop_chain_pick(flagged(2530, old_now=1875))
        self.assertEqual(S.loop_kind(["score went down"], pick), "fine")
        self.assertEqual(S.loop_verdict(["score went down"], pick),
                         "Probably fine: the file on disk scores 2,530, above the 1,875 the copy it replaced scores "
                         "(both by this tool&#x27;s rules today)")
        h = S.loop_pair_html(pick)
        # one labeled pair: the replaced copy's score, then the file's score now; one source for the old score
        self.assertIn("<b class=wnsc>1,875</b>", h)
        self.assertIn("<b class=wnsc>2,530</b>", h)
        self.assertIn("the file on disk", h)
        self.assertIn("+655", h)
        self.assertNotIn("1,865", h)
        # at or above only: a file still under the copy it replaced stays "down" (1.1.3: unless by less than the profile's
        # own upgrade step)
        self.assertEqual(S.loop_kind(["score went down"], S.loop_chain_pick(flagged(1700, old_now=1875))), "down")
        self.assertEqual(S.loop_kind(["score went down"], S.loop_chain_pick(flagged(1800, old_now=1875))), "small")
        self.assertEqual(S.loop_kind(["score went down"], S.loop_chain_pick(flagged(1875, old_now=1875))), "fine")
        # R2-E (S07-02): Radarr/Sonarr's score from the time alone is never compared with this tool's
        self.assertEqual(S.loop_kind(["score went down"], S.loop_chain_pick(flagged(2530))), "down")
        self.assertEqual(S.loop_kind(["score went down"], S.loop_chain_pick(flagged())), "down")

    def test_to_fix_files_it_as_fine_and_leaves_it_out_of_to_do(self):
        svc = self.service(jobs={})
        self.report(flagged(2530, old_now=1875), dict(flagged(), title="Made Up Other", item=8, key=8))
        rows = [i for i in svc.fix_items() if i["area"] == "loops"]
        fine = next(i for i in rows if i["what"].startswith("Made Up Moana"))
        self.assertEqual(fine.get("filed"), "Probably fine: the file on disk scores 2,530, above the 1,875 the copy it "
                                            "replaced scores (both by this tool's rules today).")
        self.assertTrue(fine.get("info"))
        t = svc.fix_area_tally(("loops",))["loops"]
        self.assertEqual(t["todo"], 1)
        self.assertEqual(t["filed"], 1)
        # Upgrades leads with To fix's number, then the filed one, then the report's count
        h = S.render_upgrades(svc.report("upgrades"), libs=LIBS, loops=t)
        self.assertIn("<p class=ulead><b>1</b> to do · 1 filed as fine · 2 in the report</p>", h)


class AnyIsNoLanguage(unittest.TestCase):
    def test_any_in_any_case(self):
        for c in ("any", "ANY", " Any ", "und", "UND"):
            self.assertIn(c, T.UNKNOWN_LANG, c)
        self.assertNotIn("eng", T.UNKNOWN_LANG)
        f = {"mediaInfo": {"audioLanguages": "ANY"}}
        self.assertIsNone(T.language_problem(f, {"originalLanguage": {"name": "English"}}))


if __name__ == "__main__":
    unittest.main()
