"""1.1.3: a replaced file is judged by the release it came from, not by a file name that lost its encoder.

"(... Tigole) [QxR]" renamed to "...-QxR.mkv" read as x265 QxR (3,860), so the copy that really beat it (3,360 over
2,870) was listed as "Replaced with worse". The report now looks that release up in the title's history before it
believes a drop. It can only clear a false drop, never make one up. Offline; made-up titles."""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY, Cli, ev  # noqa: E402

REL = "Oak Tree (2020) (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]"
FILE = "/movies/Oak Tree (2020)/Oak Tree (2020) [Bluray-1080p][x265]-QxR.mkv"
NEW = "Oak Tree 2020 1080p BluRay x265-YAWNTiC"
LONG_AGO = -60 * 24 * 40                 # minutes: before the report's 30 days


class HistCli(Cli):
    """also answers one title's own history (None: it can't be read)"""
    def __init__(self, hist, own):
        super().__init__(hist, [{"id": 4, "minUpgradeFormatScore": 1}])
        self.own = own

    def get(self, path):
        if path.startswith("/history/movie?"):
            self.paths.append(path)
            if self.own is None:
                raise RuntimeError("no answer")
            return self.own
        return super().get(path)

    def own_reads(self):
        return [p for p in self.paths if p.startswith("/history/movie?")]


def sized(e, n):
    e.setdefault("data", {})["size"] = str(n)
    return e


class OldRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def window(self, new=3360, old=3860, file=FILE, arr=True):
        return [sized(ev("movieFileDeleted", 10, file, old if arr else None, "Upgrade"), 5_887_000_000),
                sized(ev("downloadFolderImported", 10, NEW, new if arr else None), 7_008_000_000)]

    def origin(self, score=2870, size=5_887_000_000, title=REL, arr=True):
        return sized(ev("downloadFolderImported", LONG_AGO, title, score if arr else None), size)

    def run_it(self, win, own, inst="radarr"):
        cli = HistCli(win, own)
        rows, items = T.upgrade_ledger(self.model, inst, cli, "radarr", 30)
        return rows[-1], items, cli

    def test_a_real_upgrade_is_no_longer_called_worse(self):
        win = self.window()
        r, items, cli = self.run_it(win, win + [self.origin()])
        self.assertEqual((r["old_score"], r["score"], r["change"]), (2870, 3360, "up"))
        self.assertEqual(r["old_release"], REL)
        self.assertEqual(items, [])
        self.assertEqual(len(cli.own_reads()), 1)

    def test_scored_by_this_tool_when_the_arr_kept_no_score(self):
        win = self.window(arr=False)
        r, items, _ = self.run_it(win, win + [self.origin(arr=False)])
        self.assertEqual((r["by"], r["change"], items), ("tool", "up", []))
        self.assertIn("Tier 6", r["old_tier"])

    def test_a_real_drop_stays_and_shows_the_release(self):
        win = self.window(new=1895)
        r, items, _ = self.run_it(win, win + [self.origin()])
        self.assertEqual((r["old_score"], r["change"]), (2870, "down"))
        self.assertEqual(items[0]["flags"], ["score went down"])
        self.assertEqual(items[0]["chain"][-1]["old_release"], REL)
        h = S.loop_scores_fold(S.loop_chain_pick(items[0]))
        self.assertIn("Before is scored by the release that file came from: Oak Tree (2020)", h)

    def test_a_higher_release_score_never_makes_the_drop_bigger(self):
        win = self.window()
        r, items, _ = self.run_it(win, win + [self.origin(score=4860)])
        self.assertEqual(r["old_score"], 3860)
        self.assertNotIn("old_release", r)
        self.assertEqual(len(items), 1)

    def test_when_the_history_cant_say_the_row_stays_and_says_so(self):
        win = self.window()
        other = ev("movieFileDeleted", LONG_AGO + 60, "Oak Tree.mkv", None, "Manual")
        for own in (None, win, win + [self.origin(size=9_000_000_000)], win + [self.origin(), other]):
            r, items, _ = self.run_it(win, own)
            self.assertEqual((r["old_score"], r["change"]), (3860, "down"))
            self.assertTrue(r["old_by_name"])
            self.assertIn("by its file name only", S.loop_scores_fold(S.loop_chain_pick(items[0])))

    def test_the_rescore_beside_the_file_now_uses_the_release_too(self):
        win = self.window(new=1895)
        _, items, _ = self.run_it(win, win + [self.origin()])
        gib = 1024 ** 3
        f = {"item": 1, "title": "Oak Tree", "name": NEW, "file": NEW + ".mkv", "group": "YAWNTiC", "size": 7 * gib,
             "res": 1080, "codec": "x265", "profile": ""}
        T.flagged_now_scores(self.model, "radarr", "radarr", items, {
            "at": "2099-01-01T00:00:00", "instances": {"radarr": {"app": "radarr", "files": [f]}}})
        name = os.path.basename(FILE)
        by_name = T.ladder_file_scores(self.model, "radarr", [dict(f, name=name[:-4], file=name, group="QxR")])[0][1]
        self.assertLess(items[0]["chain"][-1]["old_now_score"], by_name)

    def test_no_read_for_an_upgrade_or_a_label_the_tool_set(self):
        r, _, cli = self.run_it(self.window(new=4860), None)
        self.assertEqual((r["change"], cli.own_reads()), ("up", []))
        r, _, cli = self.run_it(self.window(file=re.sub("QxR", "LEGACY265", FILE)), None)
        self.assertEqual((r["change"], cli.own_reads()), ("down", []))
        self.assertNotIn("old_by_name", r)

    def test_the_earlier_import_in_the_window_needs_no_read(self):
        win = self.window()
        first = sized(ev("downloadFolderImported", 1, REL, 2870), 5_887_000_000)
        r, items, cli = self.run_it([first] + win, None)
        self.assertEqual((r["old_score"], r["change"], items, cli.own_reads()), (2870, "up", [], []))

    def test_sonarr_asks_for_the_episodes_own_history(self):
        # a series' newest rows are soon other episodes': the release behind this file is only found by its episode
        def ep(e, eid=71):
            e.pop("movie"), e.pop("movieId")
            return dict(e, seriesId=7, episodeId=eid, series={"id": 7, "title": "Oak Show", "qualityProfileId": 4},
                        episode={"id": eid, "seasonNumber": 1, "episodeNumber": 1})
        old, new = "Oak Show S01E01 (1080p BluRay x265 HEVC 10bit AAC 5.1 Tigole) [QxR]", "Oak.Show.S01E01.1080p.x265-YAWNTiC"
        win = [ep(sized(ev("episodeFileDeleted", 10, "/tv/Oak Show/Oak Show - S01E01 [Bluray-1080p][x265]-QxR.mkv", 3860,
                           "Upgrade"), 5_887_000_000)),
               ep(sized(ev("downloadFolderImported", 10, new, 3360), 7_008_000_000))]
        own = win + [ep(sized(ev("downloadFolderImported", LONG_AGO, old, 2870), 5_887_000_000))]

        class SonarrCli(HistCli):
            def get(self, path):
                if path.startswith("/history?"):
                    self.paths.append(path)
                    return {"records": own if "episodeId=71" in path else []}
                if path.startswith("/history/series?"):
                    return [ep(ev("downloadFolderImported", -5, "Oak.Show.S01E02.1080p.x265-A", 1), 72)]
                return super().get(path)
        rows, items = T.upgrade_ledger(self.model, "sonarr", SonarrCli(win, None), "sonarr", 30)
        self.assertEqual((rows[-1]["old_score"], rows[-1]["change"], items), (2870, "up", []))

    def test_reads_are_capped(self):
        win = [x for i in range(5) for x in (
            ev("movieFileDeleted", 10, FILE, 3860, "Upgrade", mid=i + 1, id=2 * i + 1),
            ev("downloadFolderImported", 10, NEW, 3360, mid=i + 1, id=2 * i + 2))]
        with mock.patch.dict(T.upgrade_ledger.__globals__, {"ORIGIN_READS_MAX": 2}):
            _, items, cli = self.run_it(win, [])
        self.assertEqual((len(items), len(cli.own_reads())), (5, 2))


if __name__ == "__main__":
    unittest.main()
