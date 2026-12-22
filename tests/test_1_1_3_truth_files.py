"""1.1.3 (A-01, A-03): a Replaced with worse row whose file is gone, or that the audit has scored since, stops being a
problem once the audit has read that library again, and only then. Offline; made-up titles only."""
import copy, datetime, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_1_1_2_apply_flow as AF  # noqa: E402
import test_b1_fix_rows as B1  # noqa: E402
from test_fixhub import wj  # noqa: E402
from test_ledger_1_1_2 import CONFIG, OVERLAY  # noqa: E402


def at(hours):
    return (datetime.datetime.now().astimezone() + datetime.timedelta(hours=hours)).isoformat(timespec="seconds")


def movie(item=7, title="Made Up Moana", **c):
    return {"title": title, "item": item, "key": item, "season": None, "flags": ["score went down"], "imports": 1,
            "chain": [dict({"date": at(-10), "release": "Made.Up.Moana.2016.1080p.x264-AAA", "score": 1080,
                            "old_score": 1875, "change": "down", "tier": "(no rank)", "old_tier": "x264 Tier 3",
                            "old": "Made.Up.Moana.2016.1080p.BluRay.x264-BBB.mkv", "by": "arr"}, **c)]}


def episode(sn=1, ep=2, item=9, title="Paper Boats"):
    return dict(movie(item, f"{title} S{sn:02d}E{ep:02d}"), season=sn)


def f(item, name, season=None, group="QxR"):
    return {"item": item, "title": "x", "name": name, "file": name + ".mkv", "group": group, "size": 3 * 1024 ** 3,
            "res": 1080, "codec": "x265", "profile": "", "season": season}


OTHER = f(500, "Another.Film.2001.1080p.BluRay.x265-QxR")


class FileGone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)

    def judge(self, app, it, files, read=-1, **inst):
        lib = dict({"app": app, "files": files, "read_at": at(read), "unsure": []}, **inst)
        T.flagged_now_scores(self.model, app, app, [it], {"at": at(0), "instances": {app: lib}})
        return it

    def test_a_removed_movie_file_is_gone(self):
        it = self.judge("radarr", movie(), [OTHER])
        self.assertTrue(it.get("gone_at"))
        self.assertNotIn("now_score", it)

    def test_unknown_stays_a_problem(self):
        # read before the import; no read time of its own; an empty list; the app says it has one
        self.assertNotIn("gone_at", self.judge("radarr", movie(), [OTHER], read=-20))
        self.assertNotIn("gone_at", self.judge("radarr", movie(), [OTHER], read_at=None))
        self.assertNotIn("gone_at", self.judge("radarr", movie(), []))
        self.assertNotIn("gone_at", self.judge("radarr", movie(), [OTHER], unsure=[7]))
        self.assertNotIn("gone_at", self.judge("radarr", movie(), [OTHER], unsure=None))
        self.assertNotIn("gone_at", self.judge("radarr", movie(), [f(7, "Made.Up.Moana.2016.1080p.x264-AAA")]))

    def test_episodes(self):
        def gone(files):
            return bool(self.judge("sonarr", episode(), files).get("gone_at"))
        self.assertTrue(gone([OTHER]))                                                    # no file of the series
        self.assertTrue(gone([f(9, "Paper.Boats.S02E02.1080p.WEB.x265-QxR", 2)]))         # another season's
        self.assertTrue(gone([f(9, "Paper.Boats.S01E01.1080p.WEB.x265-QxR", 1)]))         # its season, other episode
        self.assertFalse(gone([f(9, "Paper.Boats.S01E02.1080p.WEB.x265-QxR", 1)]))        # there
        self.assertFalse(gone([f(9, "Paper Boats - 014 - The Dock", 1)]))                 # a name with no number
        self.assertFalse(gone([f(9, "Paper.Boats.S01E01-E03.1080p.WEB.x265-QxR", 1)]))    # a range
        self.assertFalse(gone([f(9, "Paper.Boats.S01E01-03.1080p.WEB.x265-QxR", 1)]))
        self.assertTrue(gone([f(9, "Paper.Boats.S01E05-1080p.WEB.x265-QxR", 1)]))         # not a range
        self.assertFalse(gone([f(9, "Paper.Boats.S01E01.1080p.WEB.x265-QxR", None)]))     # no known season

    def test_the_app_says_it_has_a_file_the_read_missed(self):
        items = [{"id": 1, "hasFile": True}, {"id": 2, "hasFile": True}, {"id": 3, "hasFile": False}]
        self.assertEqual(T.files_unsure("radarr", items, [{"item": 1}]), [2])
        self.assertEqual(T.files_unsure("sonarr", [{"id": 4, "statistics": {"episodeFileCount": 3}}, {"id": 5}], []), [4])

    def test_the_page_files_it_and_offers_no_button(self):
        it = dict(movie(), gone_at=at(-1))
        self.assertEqual(S.loop_kind(it["flags"], S.loop_chain_pick(it)), "gone")
        self.assertIn("the audit found none in the library", S.loop_filed_words(it))
        row = S.upgrade_need_row("radarr", {"app": "radarr"}, it, S.loop_chain_pick(it), it["flags"], "gone",
                                 {"radarr": {"app": "radarr"}}, "/upgrades")
        self.assertIn("no file", row)
        self.assertNotIn("<form", row)

    def test_scored_low_only_while_importing_is_said_and_still_counts(self):
        it = movie(score=0, grab_score=2200, old_score=1800)
        note = S.loop_import_note(S.loop_chain_pick(it))
        self.assertIn("Open the title to see what the file scores now", note)      # no audit scores this library
        self.assertIn("The next audit scores the file itself", S.loop_import_note(S.loop_chain_pick(
            dict(movie(score=0, grab_score=2200, old_score=1800), managed=True))))
        self.assertIsNone(S.loop_filed_words(it))                    # weak evidence never clears a row
        self.assertEqual(S.loop_import_note(S.loop_chain_pick(movie(score=0, grab_score=900))), "")
        self.assertEqual(S.loop_import_note(S.loop_chain_pick(dict(it, now_score=2200))), "")


class ToFix(B1.Base):
    def test_to_fix_counts_only_the_row_with_a_file(self):
        rep = {"at": at(-2), "days": 30, "instances": {"radarr": {"app": "radarr", "flagged": [
            dict(movie(), gone_at=at(-1)), movie(8, "Harbor Lights")]}}}
        svc = self.service(jobs={})
        wj(self.state, "upgrades.json", rep)
        items = [i for i in svc.fix_items() if i["area"] == "loops"]
        gone = next(i for i in items if i["what"].startswith("Made Up Moana"))
        self.assertTrue(gone.get("filed"))
        self.assertFalse(gone.get("acts") or gone.get("overlay"))
        self.assertEqual(svc.fix_counts()["loops"], 1)


class AuditJudgesAgain(AF.AuditMerge):
    test_merge_keeps_the_libraries_it_leaves_out = test_without_merge_only_is_as_before = test_the_cli_has_the_flag = None

    def report(self):
        with open(os.path.join(self.model.state_dir, "upgrades.json")) as fh:
            return {n: v["flagged"] for n, v in json.load(fh)["instances"].items()}

    def test_the_audit_clears_what_it_saw_and_nothing_else(self):
        rep = {"at": at(-2), "instances": {n: {"app": n, "flagged": [movie(990001) if n == "radarr" else
                                                                       dict(episode(), item=990001)]}
                                           for n in ("radarr", "sonarr")}}
        wj(self.model.state_dir, "upgrades.json", rep)
        rc, out = self.run_cmd(T.cmd_audit, only=["radarr"])
        self.assertEqual(rc, 0, out)
        got = self.report()
        self.assertTrue(got["radarr"][0].get("gone_at"), out)
        self.assertEqual(got["sonarr"], rep["instances"]["sonarr"]["flagged"])         # not read: kept as it was
        self.assertEqual(self.snap()["radarr"]["read_at"], got["radarr"][0]["gone_at"])

    def test_a_kept_library_keeps_its_own_time(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        path = os.path.join(self.model.state_dir, "snapshot-files.json.gz")
        old = T.read_snapshot(self.model.state_dir, "snapshot-files.json.gz")
        insts = copy.deepcopy(old["instances"])
        insts["sonarr"].pop("read_at")
        T.write_snapshot(self.model, "snapshot-files.json.gz", insts)
        self.run_cmd(T.cmd_audit, only=["radarr"], merge=True)
        sn = self.snap()["sonarr"]
        self.assertNotIn("read_at", sn)
        self.assertTrue(re.match(r"\d{4}-", sn["kept_at"]))
        self.assertTrue(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
