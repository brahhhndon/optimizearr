"""R2-E (S07-02, S12-R1): "Probably fine" never hides a real downgrade.

A Replaced with worse row is filed as fine only when both sides of the comparison come from this tool's scorer (the
pair scored by the tool, or the replaced copy rescored by the same rules as the file now) and the file on disk now is
another copy than the lower import brought. Radarr/Sonarr's score from the time is never compared with this tool's
score of today's file: such a row stays in to do, with each number labeled by its scorer. Offline; made-up titles."""
import datetime, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY, Cli, ev  # noqa: E402

DOWN = "The.Painted.Atlas.2.1964.1080p.BluRay.x264-CtrlHD"
OLD = "The.Painted.Atlas.2.1964.1080p.BluRay.x265-QxR.mkv"


def row(by="arr", old=3860, new=1895, now=3900, now_file=DOWN + ".mkv", old_now=None):
    """a flagged title shaped like the demo's The Painted Atlas 2: an x265 copy replaced by a lower x264 one"""
    c = {"date": "2026-12-16T10:00:00Z", "release": DOWN, "score": new, "old_score": old, "change": "down",
         "tier": "x264 Tier 1", "old_tier": "x265 QxR", "old": OLD, "by": by}
    if old_now is not None:
        c["old_now_score"] = old_now
    it = {"title": "The Painted Atlas 2", "item": 7, "key": 7, "flags": ["score went down"], "chain": [c]}
    if now is not None:
        it.update(now_score=now, now_file=now_file)
    return it


def kind(it):
    return S.loop_kind(it["flags"], S.loop_chain_pick(it))


class FineNeedsOneScorer(unittest.TestCase):
    def test_the_arrs_old_score_under_the_tools_rescore_of_the_downgraded_file_stays_to_do(self):
        # the S07-02 row: Radarr recorded 3,860 for the x265 copy; this tool now scores the same x264 file 3,900
        it = row()
        self.assertIsNone(S.loop_fine_now(S.loop_chain_pick(it)))
        self.assertEqual(kind(it), "down")
        self.assertIsNone(S.loop_filed_words(it))
        # rescored by the same rules, the replaced x265 copy still scores higher: still a downgrade
        it = row(old_now=4200, now_file="The.Painted.Atlas.2.1964.1080p.BluRay.x264-Other.mkv")
        self.assertEqual(kind(it), "down")
        self.assertIsNone(S.loop_filed_words(it))

    def test_the_file_now_being_the_down_import_itself_is_never_fine(self):
        for nf in (DOWN + ".mkv", DOWN, "/movies/Atlas/" + DOWN.upper() + ".MKV"):
            for it in (row(old_now=3000, now_file=nf), row(by="tool", old=3000, now_file=nf)):
                self.assertIsNone(S.loop_fine_now(S.loop_chain_pick(it)), nf)
                self.assertEqual(kind(it), "down")
        # no release name to tell the copies apart: never fine either
        it = row(by="tool", old=3000, now_file="Other.mkv")
        it["chain"][0]["release"] = ""
        self.assertIsNone(S.loop_fine_now(S.loop_chain_pick(it)))

    def test_by_tool_with_the_file_now_at_or_above_is_fine(self):
        it = row(by="tool", old=3860, now=3900, now_file="The.Painted.Atlas.2.1964.1080p.BluRay.x265-Tigole.mkv")
        self.assertEqual(S.loop_fine_now(S.loop_chain_pick(it)), (3900, 3860))
        self.assertEqual(kind(it), "fine")
        self.assertEqual(S.loop_filed_words(it), "Probably fine: the file on disk scores 3,900, above the 3,860 the "
                                                 "copy it replaced scores (both by this tool's rules today).")
        # a rescored replaced copy counts the same way: one scorer on both sides
        it = row(old_now=3700, now_file="The.Painted.Atlas.2.1964.1080p.BluRay.x265-Tigole.mkv")
        self.assertEqual(S.loop_fine_now(S.loop_chain_pick(it)), (3900, 3700))
        # below it stays to do
        it = row(by="tool", old=3950, now_file="The.Painted.Atlas.2.1964.1080p.BluRay.x265-Tigole.mkv")
        self.assertEqual(kind(it), "down")

    def test_the_old_side_not_rescorable_is_not_fine_and_both_numbers_say_their_scorer(self):
        it = row(now_file="The.Painted.Atlas.2.1964.1080p.BluRay.x265-Tigole.mkv")
        pick = S.loop_chain_pick(it)
        self.assertIsNone(S.loop_fine_now(pick))
        self.assertEqual(kind(it), "down")
        h = S.loop_pair_html(pick)
        self.assertIn("Radarr/Sonarr at the time", h)
        self.assertIn("this tool, today: the file on disk", h)
        self.assertNotIn("+40", h)                       # no change counted across two scorers
        r = S.upgrade_need_row("radarr", {"app": "radarr"}, it, pick, it["flags"], "down", {"radarr": {}}, "")
        self.assertIn("(Radarr/Sonarr at the time)", r)
        self.assertIn("(this tool, today)", r)
        self.assertNotIn("+40", r)
        # with the replaced copy rescored, the change is counted from that score
        it = row(old_now=4200)
        h = S.loop_pair_html(S.loop_chain_pick(it))
        # 1.1.2 live review (core-5): the rescored score is Before's big number, the arr's at the time quiet after it
        self.assertIn("<b class=wnsc>4,200</b> <span class='mut wnat'>by this tool today</span>", h)
        # second pass: one number per side; the arr's score at the time is in the fold, not beside Before
        pair, fold = h.split("<details", 1)
        self.assertNotIn("at the time", pair)
        self.assertIn("at the time (its own record)", fold)
        self.assertIn("−300", h)


class ReportRescoresTheReplacedCopy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def test_flagged_now_scores_sets_old_now_score_with_the_same_rules(self):
        gib = 1024 ** 3
        h = [ev("movieFileDeleted", 9, OLD, 3860, "Upgrade"),
             ev("downloadFolderImported", 10, DOWN, 1895)]
        h[0]["data"]["size"] = str(9 * gib)
        h[1]["data"] = {"size": str(12 * gib)}
        _, items = T.upgrade_ledger(self.model, "radarr", Cli(h, [{"id": 4, "minUpgradeFormatScore": 1}]),
                                    "radarr", 30)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["chain"][-1].get("old_size"), 9 * gib)
        f = {"item": 1, "title": "Oak Tree", "name": DOWN, "file": DOWN + ".mkv", "group": "CtrlHD",
             "size": 12 * gib, "res": 1080, "codec": "x264", "profile": ""}
        snap = {"at": datetime.datetime.now().isoformat(timespec="seconds"),
                "instances": {"radarr": {"app": "radarr", "files": [f]}}}
        T.flagged_now_scores(self.model, "radarr", "radarr", items, snap)
        c = items[0]["chain"][-1]
        old_file = {"item": 1, "title": "Oak Tree", "name": OLD[:-4], "file": OLD, "group": "QxR",
                    "size": 9 * gib, "res": 1080, "codec": "x265", "profile": ""}
        self.assertEqual(c["old_now_score"], T.ladder_file_scores(self.model, "radarr", [old_file])[0][1])
        self.assertEqual(items[0]["now_score"], T.ladder_file_scores(self.model, "radarr", [f])[0][1])
        # the file now is the down import itself: never fine, whatever the scores say
        pick = S.loop_chain_pick(items[0])
        self.assertEqual(pick["old_now_score"], c["old_now_score"])
        self.assertIsNone(S.loop_fine_now(pick))


class ToFixKeepsItInToDo(B1.Base):
    def test_to_fix_counts_the_arr_scored_row_as_to_do(self):
        svc = self.service(jobs={})
        wj(self.state, S.REPORTS["upgrades"], {"at": "2026-12-16T12:00:00", "days": 30, "instances": {
            "radarr": {"app": "radarr", "flagged": [row()]}}})
        rows = [i for i in svc.fix_items() if i["area"] == "loops"]
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0].get("filed"))
        t = svc.fix_area_tally(("loops",))["loops"]
        self.assertEqual((t["todo"], t.get("filed", 0)), (1, 0))


if __name__ == "__main__":
    unittest.main()
