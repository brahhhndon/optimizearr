"""4K HDR check: a file held as 2160p whose video is 1080p wide is not an SDR 4K file (no "an HDR release likely
exists"): it is said as a mislabeled file, with its own advice."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402


class Model:
    d = {"generated_hdr_groups": []}


def f(w, h, rng=""):
    return {"id": 1, "relativePath": "Four Lions (2010) [Bluray-2160p][x264]-AMIABLE.mkv", "releaseGroup": "AMIABLE",
            "quality": {"quality": {"resolution": 2160}},
            "mediaInfo": {"resolution": f"{w}x{h}", "videoDynamicRangeType": rng}}


class Mislabeled(unittest.TestCase):
    def test_a_1080p_video_labeled_2160p(self):
        it = {"id": 7, "title": "Four Lions", "year": 2010}
        rows, kinds = T.hdr_rows(Model(), [it], [(it, f(1920, 1040))])
        self.assertEqual(rows[0]["problems"], ["labeled 2160p but the video is 1920x1040: not a 4K file (under "
                                               "3000 wide and under 1700 high)"])
        self.assertEqual(sum(kinds.values()), 0)                # not counted as a 4K file
        self.assertIn("Interactive Search", S.hdr_fix(rows[0]["problems"]))

    def test_a_report_from_before_the_spelling_change_still_reads(self):
        # 1.0.9 spells it "labeled"; a report written by 1.0.8 or before still says "labelled"
        old = ["labelled 2160p but the video is 1920x1040: not a 4K file"]
        self.assertEqual(S.hdr_fix(old), S.hdr_fix(["labeled 2160p but the video is 1920x1040: not a 4K file"]))
        self.assertIn("Interactive Search", S.hdr_fix(old))

    def test_a_real_sdr_4k_file_still_is(self):
        it = {"id": 8, "title": "Real", "year": 2010}
        rows, _ = T.hdr_rows(Model(), [it], [(it, f(3840, 1600))])
        self.assertEqual(rows[0]["problems"], ["SDR at 2160p: the file has no HDR"])


class FourKBySize(unittest.TestCase):
    def test_narrow_and_scope_4k_files_are_4k(self):
        for w, h in ((2880, 2160), (2960, 2160), (3840, 1600)):
            it = {"id": 9, "title": "Narrow", "year": 1960}
            rows, kinds = T.hdr_rows(Model(), [it], [(it, f(w, h, "HDR10"))])
            self.assertEqual(rows, [], f"{w}x{h}")
            self.assertEqual(sum(kinds.values()), 1, f"{w}x{h}")          # counted and judged as a 4K file
        it = {"id": 9, "title": "Narrow", "year": 1960}
        held_1080 = dict(f(2880, 2160, "HDR10"), quality={"quality": {"resolution": 1080}})
        self.assertEqual(sum(T.hdr_rows(Model(), [it], [(it, held_1080)])[1].values()), 1)   # still looked at

    def test_small_videos_held_as_2160p_are_the_mislabel_row(self):
        for w, h in ((1920, 1040), (1920, 800)):
            it = {"id": 7, "title": "Four Lions", "year": 2010}
            rows, kinds = T.hdr_rows(Model(), [it], [(it, f(w, h))])
            self.assertIn("not a 4K file", rows[0]["problems"][0])
            self.assertEqual(sum(kinds.values()), 0)


class MislabelRow(C.ServiceBase):
    def test_advice_matches_and_the_row_opens_the_title(self):
        svc = self.service(jobs={})
        os.makedirs(svc.state_dir, exist_ok=True)
        with open(os.path.join(svc.state_dir, S.REPORTS["hdr"]), "w") as fh:
            json.dump({"instances": {"radarr": {"rows": [
                {"title": "Four Lions", "year": 2010, "item_id": 7, "range": "", "group": "AMIABLE",
                 "problems": ["labeled 2160p but the video is 1920x1040: not a 4K file"]}]}}}, fh)
        row = next(i for i in svc.fix_items() if i["area"] == "hdr")
        self.assertIn("may mark them as no upgrade", row["fix"])
        # an older report (no label or frame per file): Set to 1080p… says why it isn't offered, no button
        self.assertIn("Set to 1080p… isn't offered here", row["fix"])
        self.assertNotIn(S.RESLABEL_POST, S.fix_actions(row, {}, {}, "/fix"))
        acts = S.fix_actions(row, {}, {}, "/fix")
        self.assertIn(">Open the title →</a>", acts)
        self.assertIn("/title?lib=radarr&amp;id=7", acts)

    def test_a_season_with_two_sizes_gets_two_ids(self):
        svc = self.service(jobs={})
        os.makedirs(svc.state_dir, exist_ok=True)
        row = {"title": "Show", "season": 1, "item_id": 3, "range": "", "group": "X"}
        with open(os.path.join(svc.state_dir, S.REPORTS["hdr"]), "w") as fh:
            json.dump({"instances": {"sonarr": {"rows": [
                dict(row, problems=["labeled 2160p but the video is 1920x1080: not a 4K file"]),
                dict(row, problems=["labeled 2160p but the video is 1920x1040: not a 4K file"]),
                dict(row, problems=["labeled 2160p but the video is 1920x1040: not a 4K file"])]}}}, fh)
        ids = [i["id"] for i in svc.fix_items() if i["area"] == "hdr"]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(ids[0], "hdr:sonarr:i3|1|")

    def two_of_a_name(self, svc):
        os.makedirs(svc.state_dir, exist_ok=True)
        bad = ["labeled 2160p but the video is 1920x1080: not a 4K file"]
        with open(os.path.join(svc.state_dir, S.REPORTS["hdr"]), "w") as fh:
            json.dump({"instances": {"radarr": {"rows": [
                {"title": "Made Up Ride", "year": y, "item_id": i, "range": "", "group": "X", "problems": bad}
                for y, i in ((1984, 1), (2021, 2))]}}}, fh)
        return [i for i in svc.fix_items() if i["area"] == "hdr"]

    def test_two_movies_of_one_name_are_two_rows(self):
        """1.3.0 (F2-3): they were one row, with the link and the search of the first"""
        rows = self.two_of_a_name(self.service(jobs={}))
        self.assertEqual([r["what"] for r in rows], ["Made Up Ride (1984)", "Made Up Ride (2021)"])
        self.assertEqual([r["link"].split("id=")[1][:1] for r in rows], ["1", "2"])

    def test_a_hide_from_before_covers_both_once(self):
        svc = self.service(jobs={})
        old = "hdr:radarr:Made Up Ride|None|"
        svc.ignored[old] = "forever"
        self.assertEqual([r["ignored"] for r in self.two_of_a_name(svc)], [True, True])
        self.assertNotIn(old, svc.ignored)
        svc.ignore_fix("hdr:radarr:i1|None|", "0")
        self.assertEqual([r["ignored"] for r in self.two_of_a_name(svc)], [False, True])


if __name__ == "__main__":
    unittest.main()
