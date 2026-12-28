"""The Naming fix renames the title its confirm showed and no other, and a pilot that renamed nothing is none
(1.2.6, F7-2 and F7-3). It lists only files a rename can help, and counts every title of every library (F7-5, F7-1).
Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_ux104_p07 as P  # noqa: E402

NAME = "Same Name"


class Pilot(RV.Base):
    """two series of one name in one library"""

    def setUp(self):
        super().setUp()
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        for i in (1, 2, 3):
            next(x for x in self.sonarr.items if x["id"] == i)["title"] = NAME if i != 2 else "Other"
        self.plan_order(1, 3)
        self.empty, orig = set(), self.sonarr.get

        def get(path):
            if path.startswith("/rename?"):
                i = int(path.split("seriesId=")[1])
                return [] if i in self.empty else [{"episodeFileId": 900 + i, "existingPath": "a.mkv", "newPath": "b.mkv"}]
            return orig(path)
        self.sonarr.get = get

    def plan_order(self, *ids):
        T.write_json_atomic(T.state_path(self.model, "rename-plan.json"), {"order": [
            {"instance": "sonarr", "id": i, "title": NAME, "monitored": True} for i in ids]})

    def pilot(self, apply=True, **kw):
        a = dict(set_format=False, pilot=NAME, affected=False, every_title=False, limit=0, pause=0, apply=apply,
                 all_instances=False, only=["sonarr"])
        return self.run_cmd(T.cmd_rename_apply, **dict(a, **kw))

    def renamed(self):
        return [c["seriesId"] for c in self.sonarr.commands if c["name"] == "RenameFiles"]

    def recorded(self):
        return (T.read_json_quiet(T.state_path(self.model, T.RENAME_PILOT)) or {}).get("sonarr")

    def test_only_the_id_is_renamed(self):
        rc, out = self.pilot(pilot_id=3)
        self.assertEqual((rc, self.renamed()), (0, [3]), out)
        self.assertEqual(self.recorded()["id"], 3)

    def test_an_id_that_isnt_in_the_plan(self):
        self.plan_order(1)
        self.assertEqual((self.pilot(pilot_id=3)[0], self.renamed()), (0, [3]))

    def test_the_id_must_have_that_name(self):
        for i in (2, 77):
            with self.assertRaises(T.Abort) as e:
                self.pilot(pilot_id=i)
            self.assertIn(f"no title named '{NAME}' with the id {i}", str(e.exception))
        self.assertEqual(self.renamed(), [])

    def test_a_name_that_fits_two_is_refused(self):
        for apply in (True, False):
            with self.assertRaises(T.Abort) as e:
                self.pilot(apply)
            self.assertIn("sonarr has 2 titles named 'Same Name' (ids 1, 3); nothing was renamed", str(e.exception))
        self.plan_order()                                        # neither is in the plan: the library's own list
        with self.assertRaises(T.Abort):
            self.pilot()
        self.assertEqual(self.renamed(), [])
        self.assertIsNone(self.recorded())

    def test_a_pilot_that_renamed_nothing_is_no_pilot(self):
        self.empty = {3}
        rc, out = self.pilot(pilot_id=3)
        self.assertEqual((rc, self.renamed(), self.recorded()), (0, [], None))
        self.assertEqual(out.strip().splitlines()[-1],
                         "Nothing was renamed for Same Name in sonarr, so it is no pilot: pick another title")
        with self.assertRaises(T.Abort) as e:                    # and no batch runs on it
            self.pilot(pilot=None, affected=True, limit=10, understood=True)
        self.assertIn("rename a pilot first", str(e.exception))
        self.assertEqual(self.renamed(), [])

    def test_a_pilot_from_before_stays(self):
        self.pilot(pilot_id=1)
        self.empty = {3}
        self.pilot(pilot_id=3)
        self.assertEqual(self.recorded()["id"], 1)

    def test_the_command_line(self):
        ok = ["rename-apply", "--pilot", NAME, "--pilot-id", "3", "--only", "sonarr"]
        self.assertEqual(T.cli_parser().parse_args(ok).pilot_id, 3)
        for bad in (ok[:-2], ok + ["radarr"], ["rename-apply", "--affected", "--pilot-id", "3", "--only", "sonarr"]):
            with self.assertRaises(SystemExit), open(os.devnull, "w") as null, mock.patch("sys.stderr", null):
                T.main(bad)


class WhatHelps(RV.Base):
    def mis(self, i, path, scene="", group="Silence"):
        return {"instance": "sonarr", "item_id": i, "title": f"T{i}", "monitored": True, "path": path,
                "sceneName": scene, "group": group}

    def test_only_a_name_without_codec_or_group(self):
        good = "Season 1/T [Bluray-1080p][x265]-Silence.mkv"
        for m, helps in ((self.mis(1, good), False), (self.mis(1, "T.1080p.mkv", "T.1080p.BluRay.x265-Silence"), False),
                         (self.mis(1, "T [Bluray-1080p]-Silence.mkv"), True), (self.mis(1, "T [x265].mkv"), True),
                         (self.mis(1, "x265-Silence/T.mkv"), True),             # a folder's name isn't the file's
                         (self.mis(1, good, group="Other"), True), (self.mis(1, ""), True), (self.mis(1, good, group=None), True)):
            self.assertIs(T.rename_helps(m), helps, m)

    def test_a_group_that_counts_only_at_the_end_is_not_carried_elsewhere(self):
        """since 1.2.5 "… x265 10bit SEV AAC).mkv" has no rank, and the rename that puts SEV at the end gives it one"""
        d = T.end_only_groups()[0]
        self.assertGreaterEqual(set(d["risky_names"]), {"SEV", "SAMPA", "Ainz", "LSt", "YELLO", "Ralphy", "Goki", "Ghost"})
        for g in d["risky_names"]:
            for name, helps in ((f"Made Up (2020) (1080p BluRay x265 10bit {g} AAC).mkv", True), (f"[{g}] Made Up [x265 10bit].mkv", True),
                                (f"Made Up (2020) [Bluray-1080p][x265]-{g}.mkv", False), (f"Made.Up.1080p.x265-{g}[TGx].mkv", False)):
                self.assertIs(T.rename_helps(self.mis(1, name, group=g)), helps, name)
                self.assertIs(S.name_has_group_codec({"name": name, "group": g}), not helps, name)
        self.assertFalse(T.rename_helps(self.mis(1, "T [x265]-sev.mkv", group="SEV")))
        self.assertFalse(T.rename_helps(self.mis(1, "T (x265 10bit Tigole AAC).mkv", group="Tigole")))      # counts anywhere

    def test_the_preview_leaves_the_rest_out_and_counts_it(self):
        rows = [self.mis(1, "T [x265]-Silence.mkv"), self.mis(2, "T.mkv"), self.mis(2, "U [x265]-Silence.mkv"),
                self.mis(3, "V.hevc-Silence.mkv")]
        a = dict(only=["sonarr"], all_instances=False)
        with mock.patch.object(T, "misscored_files", lambda *x, **k: list(rows)):
            rc, out = self.run_cmd(T.cmd_rename_plan, **a)
        rp = T.read_json_quiet(T.state_path(self.model, "rename-plan.json"))
        self.assertEqual(([t["id"] for t in rp["order"]], rp["named"]), ([2], {"sonarr": 3}), out)
        self.assertIn("1 mis-scored x265 files a rename can help, in 1 titles", out)
        self.assertIn("3 more already have the codec and the group in their names", out)

    def test_the_page_says_so(self):
        h = S.render_naming(P.naming_st(plan=dict(P.PLAN, named={"sonarr": 340, "radarr": 7})))
        self.assertIn("347 mis-scored files left out", h)
        self.assertNotIn("left out: the name already", S.render_naming(P.naming_st()))
        plan = dict(P.PLAN, order=[], naming={}, libraries=["sonarr"], named={"sonarr": 3})
        h = S.render_naming(P.naming_st(plan=plan, order=[], pending_format={}))
        self.assertIn("The preview found no title that a rename would help.", h)
        self.assertNotIn("After the preview: it lists", h)
        self.assertIn("After the preview: it lists", S.render_naming(P.naming_st(plan=None, order=[], pending_format={})))


class TheListChanged(unittest.TestCase):
    def test_both_checks_hold_on_their_own(self):
        """when it is queued, and again when it starts"""
        svc = mock.Mock(cfg={}, auth_on=lambda: True, naming_state=lambda: P.naming_st(
            format_set=["sonarr", "radarr"], pending_format={}))
        same, other = {"i": 1, "t": "radarr:2"}, {"i": 1, "t": "sonarr:1"}
        self.assertIn("the list of titles changed", S.Service.naming_refusal(svc, "rename-pilot", other))
        self.assertNotIn("the list of titles changed", str(S.Service.naming_refusal(svc, "rename-pilot", same)))
        self.assertIn("--pilot-id=2", S.Service.naming_args(svc, "rename-pilot", same))
        for bad in (other, {"i": 1}):
            with self.assertRaises(ValueError):
                S.Service.naming_args(svc, "rename-pilot", bad)


class EveryLibraryGetsAPilot(unittest.TestCase):
    def test_the_menu_is_cut_for_each_library(self):
        order = [{"instance": n, "id": i, "title": f"{n} {i}", "monitored": True}
                 for n, k in (("sonarr", 320), ("radarr", 80)) for i in range(k)]
        svc = mock.Mock(state_dir="/none", cfg={"instances": {"sonarr": {}, "radarr": {}}})
        plan = dict(P.PLAN, order=order, naming={}, libraries=["radarr", "sonarr"])
        with mock.patch.object(S.arrtool, "read_json_quiet", lambda p: plan if p.endswith("rename-plan.json") else None):
            st = S.Service.naming_state(svc)
        self.assertEqual(st["order_n"], {"sonarr": 320, "radarr": 80})
        self.assertEqual((len(st["order"]), st["order"][300]["title"]), (380, "radarr 0"))
        h = S.render_naming(P.naming_st(plan=plan, order=st["order"], order_n=st["order_n"], pending_format={},
                                        pilot_ok=["sonarr"]))
        self.assertIn("<b>400 titles have files that score wrong</b>", h)
        self.assertIn("400 titles to rename.", h)
        self.assertIn("400 titles in the last preview.", h)
        self.assertIn("The menu holds the first 300 of 320 titles in sonarr.", h)
        self.assertIn("radarr 79", h)
        self.assertNotIn("The menu holds", S.render_naming(P.naming_st(order_n={"sonarr": 1, "radarr": 1})))


if __name__ == "__main__":
    unittest.main()
