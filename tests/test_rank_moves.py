"""Rank moves: only the owner's moves are saved (config/rank-moves.json, group -> rank, plus removals), laid on top of
the shipped data/tiers.json in one place (arrtool.load_tier_data, used by Model, so by every command and the page).
A later release's tier, regex and score fixes still arrive for every group the owner didn't move; the owner's move
wins over a later shipped rank, and the Ranks panel says when that rank changed. An old full copy in /config
(tiers.json, what the page saved before) is read until the owner applies its staged conversion; it is never dropped
silently and is kept in state/config-backups. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apply_page as AP  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402


def shipped():
    with open(S.IMAGE_TIERS, encoding="utf-8") as fh:
        return json.load(fh)


def wjson(path, d):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(d, fh)


class Load(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.moves = os.path.join(self.tmp, "rank-moves.json")
        self.data = os.path.join(self.tmp, "tiers.json")
        wjson(self.data, shipped())

    def doc(self, moves):
        d = T.new_rank_moves()
        sh = shipped()
        for g, t in moves:
            T.set_rank_move(d, sh, g, t)
        wjson(self.moves, d)
        return d

    def test_no_file_is_the_shipped_data(self):
        d, doc, skipped = T.load_tier_data(self.data, self.moves)
        self.assertEqual(d, shipped())
        self.assertIsNone(doc)
        self.assertEqual(skipped, [])

    def test_moves_and_removals_are_laid_on_top(self):
        self.doc([("ZZNEW", "qxr"), ("NTb", "t3"), ("QxR", "none")])
        d, doc, _ = T.load_tier_data(self.data, self.moves)
        self.assertIn("ZZNEW", d["x265_tiers"]["qxr"]["names"])
        self.assertEqual(T.group_position(d, "NTb"), ["x264 list br3"])
        self.assertEqual(T.rank_positions(d, "QxR"), [])                          # taken out of every list
        self.assertEqual(set(doc["moves"]), {"ZZNEW", "NTb", "QxR"})
        self.assertEqual(doc["moves"]["NTb"]["shipped"], T.rank_positions(shipped(), "NTb"))

    def test_a_shipped_fix_still_arrives_for_groups_not_moved(self):
        """the point of the overlay: a later data/tiers.json (a new tier name, regex and score fix) reaches every
        group the owner didn't move, while the owner's move stays"""
        self.doc([("ZZNEW", "qxr")])
        newer = shipped()
        newer["version"] = "2099.01.01"
        newer["scores"]["qxr"] += 1
        newer["regex"]["foreign"] = newer["regex"]["foreign"] + "|\\bNEWFIX\\b"
        newer["x265_tiers"]["taoe"]["names"].append("FIXGRP")                     # a group the release added
        wjson(self.data, newer)
        d, _, _ = T.load_tier_data(self.data, self.moves)
        self.assertEqual(d["version"], "2099.01.01")
        self.assertEqual(d["scores"]["qxr"], newer["scores"]["qxr"])
        self.assertIn("NEWFIX", d["regex"]["foreign"])
        self.assertIn("FIXGRP", d["x265_tiers"]["taoe"]["names"])
        self.assertIn("ZZNEW", d["x265_tiers"]["qxr"]["names"])

    def test_the_owners_move_wins_and_the_panel_says_the_shipped_rank_changed(self):
        self.doc([("NTb", "t3")])
        newer = shipped()
        newer = T.apply_moves(newer, [("NTb", "t2")])                              # a later release ranks it t2
        wjson(self.data, newer)
        d, doc, _ = T.load_tier_data(self.data, self.moves)
        self.assertEqual(T.group_position(d, "NTb"), ["x264 list br3"])
        row, = T.rank_moves_rows(newer, doc)
        self.assertTrue(row["changed"])
        self.assertEqual(row["shipped_now"], ["x264 list br2"])
        self.assertFalse(T.rank_moves_rows(shipped(), doc)[0]["changed"])

    def test_a_rank_this_version_lacks_is_left_out_and_said(self):
        wjson(self.moves, {"schema": 1, "moves": {"ZZNEW": {"to": "gone_tier", "shipped": []}}})
        d, _, skipped = T.load_tier_data(self.data, self.moves)
        self.assertEqual(d, shipped())
        self.assertEqual([s[:2] for s in skipped], [("ZZNEW", "gone_tier")])
        row, = T.rank_moves_rows(shipped(), T.load_rank_moves(self.moves))
        self.assertTrue(row["unused"])

    def test_a_bad_file_stops(self):
        for bad in ([], {"schema": 3, "moves": {}}, {"schema": 1, "moves": []}, {"schema": "2", "moves": {}},
                    {"schema": 1, "moves": {}, "libraries": {"radarr": {"G": {"to": "qxr"}}}},
                    {"schema": 2, "moves": {}, "libraries": {"../x": {"G": {"to": "qxr"}}}},
                    {"schema": 2, "moves": {}, "libraries": {"radarr": {"G": {"to": 5}}}},
                    {"schema": 1, "moves": {"bad group!": {"to": "qxr"}}},
                    {"schema": 1, "moves": {"G": {"to": 5}}},
                    {"schema": 1, "moves": {"G": {"to": "qxr"}, "g": {"to": "t1"}}}):
            wjson(self.moves, bad)
            with self.assertRaises(T.Abort, msg=bad):
                T.load_tier_data(self.data, self.moves)

    def test_back_to_the_shipped_rank_takes_the_entry_out(self):
        doc = self.doc([("QxR", "t1"), ("ZZNEW", "qxr")])
        sh = shipped()
        self.assertEqual(T.rank_target(sh, "QxR"), "qxr")
        T.set_rank_move(doc, sh, "qxr", "qxr")                                    # its shipped rank again
        T.set_rank_move(doc, sh, "ZZNEW", T.RANK_SHIPPED)
        self.assertEqual(dict(doc["moves"]), {})

    def test_model_reads_the_moves_beside_the_config_and_the_sha_covers_them(self):
        cfg = os.path.join(self.tmp, "instances.json")
        shutil.copy(I.CONFIG, cfg)
        m0 = T.Model(config_path=cfg)
        self.assertIsNone(m0.tool_info()["rank_moves"])
        self.doc([("ZZNEW", "qxr")])
        m = T.Model(config_path=cfg)
        self.assertIn("ZZNEW", m.d["x265_tiers"]["qxr"]["names"])
        self.assertEqual(m.tool_info()["rank_moves"], self.moves)
        self.assertNotEqual(m.tool_info()["data_sha"], m0.tool_info()["data_sha"])
        self.assertNotEqual(T.desired_hash(m), T.desired_hash(m0))               # a plan made before is stale
        self.assertNotIn("ZZNEW", T.Model(config_path=cfg, moves_path=False).d["x265_tiers"]["qxr"]["names"])

    def test_generate_exports_the_shipped_ranks_only(self):
        with open(os.path.join(os.path.dirname(HERE), "tools", "generate.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("moves_path=False", src)

    def test_cli_flag(self):
        cfg = os.path.join(self.tmp, "instances.json")
        shutil.copy(I.CONFIG, cfg)
        other = os.path.join(self.tmp, "other-moves.json")
        d = T.set_rank_move(T.new_rank_moves(), shipped(), "ZZCLI", "sev")
        wjson(other, d)
        seen = {}
        real = T.Model.__init__

        def init(self_, *a, **k):
            real(self_, *a, **k)
            seen["d"] = self_.d
            raise T.Abort("stop here")
        with mock.patch.object(T.Model, "__init__", init):
            T.main(["--config", cfg, "--rank-moves", other, "doctor"])
        self.assertIn("ZZCLI", seen["d"]["x265_tiers"]["sev"]["names"])


class FromCopy(unittest.TestCase):
    def test_moves_found_and_what_no_move_makes_is_listed(self):
        sh = shipped()
        old = T.apply_moves(sh, [("NTb", "t3"), ("ZZNEW", "qxr"), ("QxR", "none"), ("FLUX", "lq")])
        web = next(k for k in old["x264_groups"] if k.startswith("radarr_web"))
        old["x264_groups"][web].append("WEBONLY")                                 # not a single move's shape
        old["scores"]["qxr"] += 7                                                 # not a rank: not a move
        moves, other = T.rank_moves_from_copy(old, sh)
        self.assertEqual(dict(moves), {"NTb": "t3", "ZZNEW": "qxr", "QxR": "none", "FLUX": "lq"})
        self.assertEqual([o[0] for o in other], ["WEBONLY"])
        # laid on the shipped data, the moves give the copy's ranks back
        d = T.apply_moves(sh, moves)
        for g in ("NTb", "ZZNEW", "QxR", "FLUX"):
            self.assertEqual(sorted(T.rank_positions(d, g)), sorted(T.rank_positions(old, g)), g)

    def test_same_copy_has_no_moves(self):
        self.assertEqual(T.rank_moves_from_copy(shipped(), shipped()), ([], []))


class ServiceMoves(CH.Base):
    def test_stage_plan_shows_only_moves_and_undo_stages_the_shipped_rank(self):
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        self.assertFalse(os.path.exists(self.svc.tiers_copy))
        # the model check and the plan use the image's tiers plus the staged moves
        data, _ = self.svc.materialize(self.svc.pending_edits())
        self.assertIn("ZZNEW", data["x265_tiers"]["qxr"]["names"])
        shutil.copy(self.svc.pending_files()["rank-moves.json"], self.svc.moves_path)    # Apply's promotion
        self.svc.discard()
        self.assertEqual(self.svc.tiers_source(), "moves")
        self.assertIn("ZZNEW", self.svc.load_model().d["x265_tiers"]["qxr"]["names"])
        html = S.ranks_in_use_html(self.svc.tiers_source(), self.svc.tiers_diff(), None, self.svc.rank_moves_view())
        self.assertIn("ZZNEW", html)
        self.assertIn("tier=shipped#lmove", html)                  # 1.1.2: staged on the Ladder
        self.assertIn("name='tier' value='shipped'", S.ranks_in_use_html(
            "moves", None, None, self.svc.rank_moves_view(), ladder="radarr", short=True))
        self.assertIn("with your rank moves on top", html)
        # Undo: back to this version's rank takes the move out of rank-moves.json
        self.svc.stage({"kind": "move", "group": "zznew", "tier": "shipped"})
        self.assertEqual(self.svc.materialize_moves(self.svc.pending_edits())["moves"], {})
        self.assertIn("back to this version's rank", self.svc.changes_status()["describe"][0])
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "move", "group": "NeverMoved", "tier": "shipped"})

    def test_ranks_panel_says_when_the_shipped_rank_changed(self):
        wjson(self.svc.moves_path, {"schema": 1, "moves": {"NTb": {"to": "t3", "shipped": ["x264 list br9"]}}})
        html = S.ranks_in_use_html(self.svc.tiers_source(), None, None, self.svc.rank_moves_view())
        self.assertIn("this version&#x27;s rank changed since your move", html.replace("&#39;", "&#x27;"))
        self.assertIn("Your move still wins", html)

    def test_a_bad_rank_moves_file_is_said_and_refused(self):
        wjson(self.svc.moves_path, {"schema": 1, "moves": []})
        self.assertIn("can't be read", S.ranks_in_use_html("moves", None, None, self.svc.rank_moves_view()))
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})

    def test_old_pending_tiers_json_is_made_again(self):
        os.makedirs(self.svc.pending_dir)
        wjson(os.path.join(self.svc.pending_dir, "pending.json"),
              {"edits": [{"kind": "move", "group": "ZZNEW", "tier": "qxr"}]})
        wjson(os.path.join(self.svc.pending_dir, "tiers.json"), T.apply_moves(shipped(), [("ZZNEW", "qxr")]))
        self.svc.changes_status()
        self.assertFalse(os.path.exists(os.path.join(self.svc.pending_dir, "tiers.json")))
        self.assertEqual(sorted(self.svc.pending_files()), ["rank-moves.json"])


class Migration(CH.Base):
    def setUp(self):
        super().setUp()
        self.old = T.apply_moves(shipped(), [("NTb", "t3"), ("ZZOWN", "sev")])
        web = next(k for k in self.old["x264_groups"] if k.startswith("radarr_web"))
        self.old["x264_groups"][web].append("WEBONLY")
        wjson(self.svc.tiers_copy, self.old)

    def test_the_old_copy_is_read_until_converted(self):
        self.assertTrue(self.svc.tiers_legacy())
        self.assertEqual(self.svc.data_path, self.svc.tiers_copy)
        self.assertEqual(self.svc.flags()[-2:], ["--data", self.svc.tiers_copy])
        self.assertIn("ZZOWN", self.svc.load_model().d["x265_tiers"]["sev"]["names"])
        cs = self.svc.changes_status()
        self.assertEqual(cs["tiers_source"], "copy in /config")
        cv = cs["conversion"]
        self.assertFalse(cv["staged"])
        self.assertEqual(cv["moves"], 2)
        self.assertEqual([o[0] for o in cv["other"]], ["WEBONLY"])
        html = S.render_changes(cs, self.svc.change_choices())
        self.assertIn("Your rank moves are in an old full copy", html)
        # 1.1.2: the Ladder is the only place a rank change is staged: Changes links to its Stage the conversion
        self.assertNotIn("action='/changes/convert-tiers'", html)
        self.assertIn("<a class=btn href='/ladder#convert'>Stage the conversion on the Ladder →</a>", html)
        self.assertIn("WEBONLY", html)
        self.assertIn("every difference is one of your moves", html)

    def test_stage_the_conversion_lists_each_move(self):
        self.assertEqual(self.svc.stage_conversion(), 2)
        edits = self.svc.pending_edits()
        self.assertEqual(edits[0]["kind"], "convert")
        self.assertEqual({(e["group"], e["tier"]) for e in edits[1:]}, {("NTb", "t3"), ("ZZOWN", "sev")})
        self.assertEqual(sorted(self.svc.pending_files()), ["rank-moves.json"])
        pend = _testenv.load_json(self.svc.pending_files()["rank-moves.json"])
        self.assertEqual(set(pend["moves"]), {"NTb", "ZZOWN"})
        cs = self.svc.changes_status()
        self.assertTrue(any("from your old tiers copy" in d for d in cs["describe"]))
        self.assertTrue(cs["conversion"]["staged"])
        html = S.render_changes(cs, self.svc.change_choices())
        self.assertIn("Converting your old tiers copy", html)
        self.assertNotIn("action='/changes/convert-tiers'", html)
        # still the copy in use until Apply
        self.assertEqual(self.svc.data_path, self.svc.tiers_copy)
        with self.assertRaises(ValueError):
            self.svc.stage_conversion()

    def test_a_move_staged_on_the_old_copy_brings_the_conversion(self):
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        edits = self.svc.pending_edits()
        self.assertEqual(edits[0]["kind"], "convert")
        groups = [e["group"] for e in edits if e["kind"] == "move"]
        self.assertEqual(sorted(groups), ["NTb", "ZZNEW", "ZZOWN"])
        # taking the conversion out needs the owner's own move gone first: never a move left without it
        with self.assertRaises(ValueError):
            self.svc.unstage(0)
        self.svc.unstage(len(edits) - 1)                                          # ZZNEW
        self.svc.unstage(0)                                                       # the conversion and its moves
        self.assertEqual(self.svc.pending_edits(), [])

    def test_a_copy_move_removed_gets_the_shipped_rank(self):
        self.svc.stage_conversion()
        i = next(k for k, e in enumerate(self.svc.pending_edits()) if e.get("group") == "NTb")
        self.svc.unstage(i)
        pend = _testenv.load_json(self.svc.pending_files()["rank-moves.json"])
        self.assertEqual(set(pend["moves"]), {"ZZOWN"})


class MigrationApply(AP.ApplyPage):
    def test_apply_converts_keeps_the_copy_and_shipped_fixes_arrive(self):
        self.start()
        ck = self.set_password()
        old = T.apply_moves(shipped(), [("NTb", "t3"), ("ZZOWN", "sev")])
        old["version"] = "2001.01.01"
        old["scores"]["qxr"] = 1                                                  # an old score: not kept
        wjson(self.svc.tiers_copy, old)
        code, _, h = self.req("POST", "/changes/convert-tiers", self.html(ck), {})
        self.assertEqual(code, 303, h)
        self.assertIn("rank-moves.json", self.svc.pending_files())
        body = self.req("GET", "/changes", ck)[1].decode()
        self.assertIn("A difference can also be a rank an older version shipped", body)
        pid = self.make_plan(stage=False)
        self.assertTrue(self.svc.plan_result["convert"])
        self.assertEqual(self.svc.plan_result["data"], S.IMAGE_TIERS)
        cmd = self.svc.apply_command()
        self.assertIn(f"mv {self.svc.tiers_copy} ", cmd)
        self.apply(ck, pid)
        self.svc.tick()
        ap = self.svc.apply_result
        self.assertEqual((ap["rc"], ap["verify_rc"]), (0, 0), ap)
        self.assertIn("rank-moves.json", ap["promoted"])
        self.assertFalse(os.path.exists(self.svc.tiers_copy))
        kept = os.path.join(self.svc.state_dir, "config-backups", ap["retired"])
        self.assertEqual(_testenv.load_json(kept)["version"], "2001.01.01")       # kept, never dropped
        self.assertNotIn("--data", self.calls[-1][1])                             # verify: the image + the moves
        self.assertEqual(self.svc.data_path, S.IMAGE_TIERS)
        m = self.svc.load_model()
        self.assertIn("ZZOWN", m.d["x265_tiers"]["sev"]["names"])
        self.assertEqual(T.group_position(m.d, "NTb"), ["x264 list br3"])
        self.assertEqual(m.d["scores"]["qxr"], shipped()["scores"]["qxr"])       # the shipped score, not the copy's
        self.assertIsNone(self.svc.changes_status()["conversion"])
        # a later image's fix reaches an unmoved group; the owner's moves stay
        newer = copy.deepcopy(shipped())
        newer["x265_tiers"]["taoe"]["names"].append("FIXGRP")
        newer_path = os.path.join(self.svc.state_dir, "newer-tiers.json")
        wjson(newer_path, newer)
        with mock.patch.object(S, "IMAGE_TIERS", newer_path):
            m = self.svc.load_model()
        self.assertIn("FIXGRP", m.d["x265_tiers"]["taoe"]["names"])
        self.assertIn("ZZOWN", m.d["x265_tiers"]["sev"]["names"])


# MigrationApply borrows ApplyPage's page helpers, not its tests (they run in test_apply_page)
for _n in dir(AP.ApplyPage):
    if _n.startswith("test_"):
        setattr(MigrationApply, _n, None)


if __name__ == "__main__":
    unittest.main()
