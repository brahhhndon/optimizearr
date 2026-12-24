"""1.0.9 item 12: Ranks → Organize. One Managed library's ladder (this tool's ranks, legacy labels and the owner's
own ranks) by score, the cutoff lines from the Apps check, file counts now and with the staged changes, and the
owner's own ranks (custom_tiers): built as "Your rank: NAME" formats, staged through POST /changes/custom-tier (a
confirm page for add, change and remove; journaled; never an arr call). Offline: the test config (made-up names)."""
import glob
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402

TIERS = os.path.join(os.path.dirname(HERE), "data", "tiers.json")
OWN = {"name": "Favorites", "groups": ["ZZTOP", "Foo"], "score": 3450, "codec": "x265"}


def model_with(tmp, tiers=None, inst="radarr", mode=None):
    with open(I.CONFIG) as fh:
        c = json.load(fh)
    if tiers is not None:
        c["instances"][inst]["custom_tiers"] = tiers
    if mode:
        c["instances"][inst]["mode"] = mode
    p = os.path.join(tmp, "instances.json")
    with open(p, "w") as fh:
        json.dump(c, fh)
    return T.Model(data_path=TIERS, config_path=p, moves_path=False)


class Shape(unittest.TestCase):
    def test_good_entry(self):
        self.assertEqual(T.custom_tier_errors([OWN]), [])
        self.assertEqual(T.custom_tier_errors([dict(OWN, codec="any", _why="mine")]), [])

    def test_refusals(self):
        bad = [("must be a list", {"x": 1}), ("name", [dict(OWN, name=" lead")]), ("name", [dict(OWN, name="a" * 41)]),
               ("score", [dict(OWN, score=-1)]), ("score", [dict(OWN, score=10001)]),
               ("score", [dict(OWN, score=True)]), ("codec", [dict(OWN, codec="av1")]),
               ("groups", [dict(OWN, groups=[])]), ("groups", [dict(OWN, groups=["a b"])]),
               ("groups", [dict(OWN, groups=["G%d" % i for i in range(41)])]),
               ("unknown keys", [dict(OWN, extra=1)]), ("named twice", [OWN, dict(OWN, groups=["Other"])]),
               ("in another", [OWN, dict(OWN, name="Second", groups=["foo"])]),
               ("at most", [dict(OWN, name=f"R{i}", groups=[f"G{i}"]) for i in range(13)])]
        for want, cts in bad:
            with self.subTest(want=want):
                self.assertTrue(any(want in e for e in T.custom_tier_errors(cts)), T.custom_tier_errors(cts))

    def test_config_check(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        with self.assertRaisesRegex(T.Abort, r"has ranks of your own \(custom_tiers\).*remove them first \(the Ladder, Your own ranks"):
            model_with(tmp, [OWN], inst="radarr-4k")                   # Read only
        with self.assertRaisesRegex(T.Abort, "custom_tiers: .*score"):
            model_with(tmp, [dict(OWN, score=-5)])
        self.assertIn("custom_tiers", T.KNOWN_INSTANCE_KEYS)
        with open(os.path.join(os.path.dirname(HERE), "config", "schema", "instances.schema.json")) as fh:
            sch = json.load(fh)
        self.assertIn("custom_tiers", json.dumps(sch))


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_built_as_a_rank(self):
        m = model_with(self.tmp, [OWN])
        R = T.Builder(m, "radarr").build()
        cf = "Your rank: Favorites"
        self.assertEqual(R["custom_cf"], [cf])
        self.assertEqual(R["scores"][cf], 3450)
        specs = R["cfs"][cf]["specifications"]
        self.assertEqual(specs[0]["name"], "x265/HEVC")
        self.assertEqual({s["name"] for s in specs[1:]}, {"ZZTOP", "Foo"})
        self.assertTrue(all(s["implementation"] == "ReleaseGroupSpecification" for s in specs[1:]))
        self.assertEqual(T.tiered_score_invariants(m, "radarr", R), [])
        self.assertNotIn(cf, R.get("user_cfs") or [])                   # a rank, never a bonus
        self.assertEqual(T.bonus_stack(R), T.bonus_stack(T.Builder(model_with(self.tmp), "radarr").build()))
        names = T.evaluate(list(R["cfs"].values()), "Movie.2020.1080p.BluRay.x265-ZZTOP.mkv", "radarr", group="ZZTOP")
        self.assertIn(cf, names)
        self.assertEqual(T._label(names, R), cf)
        # x265 only: the same group's x264 release doesn't match
        names = T.evaluate(list(R["cfs"].values()), "Movie.2020.1080p.BluRay.x264-ZZTOP.mkv", "radarr", group="ZZTOP")
        self.assertNotIn(cf, names)
        # other libraries don't have it
        self.assertNotIn(cf, T.Builder(m, "radarr-disney").build()["cfs"])

    def test_codecs(self):
        m = model_with(self.tmp, [dict(OWN, codec="x264"), dict(OWN, name="Any", groups=["Bar"], codec="any")])
        R = T.Builder(m, "radarr").build()
        self.assertEqual(R["cfs"]["Your rank: Favorites"]["specifications"][0]["name"], "Not x265")
        self.assertTrue(R["cfs"]["Your rank: Favorites"]["specifications"][0]["negate"])
        self.assertEqual(R["cfs"]["Your rank: Any"]["specifications"][0]["name"], "Bar")
        # a big x264 from a group in a rank of yours keeps that rank's score, not Large x264 (other group)'s
        names = T.evaluate(list(R["cfs"].values()), "Movie.2020.1080p.BluRay.x264-Bar.mkv", "radarr", group="Bar",
                           size_gib=9)
        self.assertIn("Your rank: Any", names)
        self.assertNotIn("Large x264 (other group)", names)

    def test_a_ranked_group_or_label_stops_the_build(self):
        with self.assertRaisesRegex(T.Abort, "Tigole is still ranked in radarr"):
            T.Builder(model_with(self.tmp, [dict(OWN, groups=["Tigole"])]), "radarr").build()
        with self.assertRaisesRegex(T.Abort, "LEGACY264 is a legacy label"):
            T.Builder(model_with(self.tmp, [dict(OWN, groups=["LEGACY264"])]), "radarr").build()

    def test_a_block_still_blocks(self):
        # a rank of yours at 10000 would lift a -10000 block to the minimum score: the ladder's promise fails
        m = model_with(self.tmp, [dict(OWN, score=10000)])
        fails = T.tiered_score_invariants(m, "radarr", T.Builder(m, "radarr").build())
        self.assertTrue(any("no longer blocks" in f for f in fails), fails)

    def test_a_removed_rank_stops_scoring(self):
        m = model_with(self.tmp)
        b = T.Builder(m, "radarr")
        R = b.build()
        prof = {"name": "HD-1080p", "formatItems": [{"name": "Your rank: Old", "score": 3000},
                                                    {"name": "Someone else's", "score": 50}]}
        sc = T.profile_target(R, prof, b)[0]
        self.assertEqual(sc["Your rank: Old"], 0)
        self.assertNotIn("Someone else's", sc)

    def test_file_scores(self):
        m = model_with(self.tmp, [OWN])
        files = [{"name": "Movie.2020.1080p.BluRay.x265-ZZTOP.mkv", "group": "ZZTOP", "size": 3 * 1024 ** 3,
                  "res": 1080, "profile": "HD-1080p"},
                 {"name": "Old.2001.1080p.BluRay.x264-LEGACY265.mkv", "group": "LEGACY265", "size": 3 * 1024 ** 3,
                  "res": 1080, "profile": "HD-1080p"},
                 {"name": "No.size.mkv", "group": "x"}]
        rows = T.ladder_file_scores(m, "radarr", files)
        self.assertEqual(rows[0][:2], ("Your rank: Favorites", T.Builder(m, "radarr").build()["scores"]
                                       ["Your rank: Favorites"] + rows[0][1] - 3450))
        self.assertEqual(rows[1][0], "Legacy import x265")
        self.assertEqual(len(rows), 2)


class Staging(CH.Base):
    def req(self, **f):
        return self.svc.custom_tier_request(dict({"instance": "radarr"}, **f))

    def journal(self):
        rows = []
        for p in glob.glob(os.path.join(self.svc.state_dir, "journals", "actions-*.jsonl")):
            with open(p) as fh:
                rows += [json.loads(x) for x in fh if x.strip()]
        return rows

    def test_add_stages_the_rank_and_its_moves(self):
        before = self.live_cfg()
        r = self.req(do="add", name="Favorites", groups="ZZTOP, NTb", codec="x265", place="above:qxr")
        self.assertEqual(r["value"], {"name": "Favorites", "groups": ["ZZTOP", "NTb"], "score": 4100,
                                      "codec": "x265"})
        self.assertEqual([g for g, _ in r["moves"]], ["NTb"])             # NTb is ranked: it leaves its rank
        # 1.1.1: upgrades stop at QxR (3,700), so a place above QxR is over the cutoff: never replaced
        self.assertIn("never replaced: it is over the cutoff", r["where"])
        self.assertEqual(self.svc.pending_edits(), [])                    # the request alone stages nothing
        words = self.svc.stage_custom_tier(r)
        self.assertEqual(words, "Add your rank Favorites in radarr")
        ed = self.svc.pending_edits()
        self.assertEqual(ed[0], {"kind": "move", "group": "NTb", "tier": "none", "instance": "radarr"})
        self.assertEqual(ed[1]["kind"], "ctier")
        self.assertEqual(ed[1]["key"], "favorites")
        with open(self.svc.pending_files()["instances.json"]) as fh:
            self.assertEqual(json.load(fh)["instances"]["radarr"]["custom_tiers"], [r["value"]])
        self.assertEqual(self.live_cfg(), before)                         # staged only
        self.assertEqual(self.runner.calls, [])                           # no arr, no arrtool run
        j = [x for x in self.journal() if "Favorites" in json.dumps(x)]
        self.assertEqual([x.get("phase") for x in j], ["attempt", "ok"])
        self.assertIn("your rank Favorites at score 4,100: ZZTOP, NTb, x265 only", S.describe_edit(ed[1]))

    def test_up_down_place_edit_remove(self):
        self.svc.stage_custom_tier(self.req(do="add", name="Fav", groups="ZZTOP", place="above:qxr"))
        up = self.req(do="up", key="Fav")
        self.assertGreater(up["value"]["score"], 4100)
        self.svc.stage_custom_tier(up)
        down = self.req(do="down", key="Fav")
        self.assertEqual(down["value"]["score"], 4100)
        self.svc.stage_custom_tier(self.req(do="place", key="fav", place="below:mid"))
        cts = self.svc._ctier_live("radarr")
        self.assertEqual(cts[0]["score"], 2100)
        self.assertEqual(len([e for e in self.svc.pending_edits() if e["kind"] == "ctier"]), 1)   # one line
        self.svc.stage_custom_tier(self.req(do="edit", key="Fav", name="Fav2", groups="ZZTOP Other", codec="any"))
        cts = self.svc._ctier_live("radarr")
        self.assertEqual([(c["name"], c["groups"], c["score"]) for c in cts], [("Fav2", ["ZZTOP", "Other"], 2100)])
        rm = self.req(do="remove", key="Fav2")
        # review 1.0.9: the remove confirm says plainly that its groups stay on "no rank" (the moves stay)
        h = S.ctier_confirm_text(rm)
        self.assertIn("Its groups stay on “no rank” in radarr:</b> ZZTOP, Other.", h)
        self.assertIn("Removing the rank doesn't move them back", h)
        self.assertIn("What if", h)
        self.svc.stage_custom_tier(rm)
        self.assertEqual(self.svc._ctier_live("radarr"), [])

    def test_refusals(self):
        for inst in ("radarr-4k", "sonarr-4k", "sonarr-cartoons", "nope"):
            with self.assertRaisesRegex(ValueError, "Managed"):
                self.svc.custom_tier_request({"do": "add", "instance": inst, "name": "X", "groups": "ZZ",
                                              "place": "never"})
        with self.assertRaisesRegex(ValueError, "legacy label"):
            self.req(do="add", name="X", groups="LEGACY264", place="never")
        with self.assertRaisesRegex(ValueError, "only group in x265 Prof"):
            self.req(do="add", name="X", groups="Prof", place="never")
        with self.assertRaisesRegex(ValueError, "Place"):
            self.req(do="add", name="X", groups="ZZ")
        with self.assertRaisesRegex(ValueError, "Name"):
            self.req(do="add", name="<b>", groups="ZZ", place="never")
        with self.assertRaisesRegex(ValueError, "Groups"):
            self.req(do="add", name="X", groups="a/b", place="never")
        with self.assertRaisesRegex(ValueError, "no rank of yours"):
            self.req(do="remove", key="X")
        with self.assertRaisesRegex(ValueError, "Place"):
            self.req(do="add", name="X", groups="ZZ", place="default")
        self.svc.stage_custom_tier(self.req(do="add", name="X", groups="ZZ", place="above:prof"))
        with self.assertRaisesRegex(ValueError, "already"):
            self.req(do="add", name="x", groups="YY", place="never")
        with self.assertRaisesRegex(ValueError, "in your rank X"):
            self.req(do="add", name="Y", groups="zz", place="never")
        with self.assertRaisesRegex(ValueError, "top place"):
            self.req(do="up", key="X")                                    # above the top rank already
        with self.assertRaises(ValueError):
            self.svc.custom_tier_request({"do": "zap", "instance": "radarr"})

    def test_a_broken_stage_puts_everything_back(self):
        r = self.req(do="add", name="Fav", groups="ZZTOP NTb", place="never")
        r["value"]["score"] = 10000                    # past what the ladder's promises allow (a block would pass)
        with self.assertRaisesRegex(ValueError, "scoring rule"):
            self.svc.stage_custom_tier(r)
        self.assertEqual(self.svc.pending_edits(), [])                    # the move staged first is gone too
        self.assertEqual([x.get("phase") for x in self.journal() if "Fav" in json.dumps(x)], ["attempt", "error"])

    def test_view(self):
        st = types.SimpleNamespace(state_dir=self.svc.state_dir)
        f = {"title": "Movie", "year": 2020, "season": None, "group": "ZZTOP", "size": 3 * 1024 ** 3, "res": 1080,
             "profile": "1080p", "name": "Movie.2020.1080p.BluRay.x265-ZZTOP.mkv", "codec": "x265"}
        T.write_snapshot(st, "snapshot-files.json.gz", {"radarr": {"files": [f]}})
        v = self.svc.organizer_view("radarr")
        self.assertEqual(v["library"], "radarr")
        self.assertNotIn("radarr-4k", v["libraries"])
        kinds = {r["kind"] for r in v["rows"]}
        self.assertTrue({"rank", "x264", "legacy", "none"} <= kinds)
        none = next(r for r in v["rows"] if r["kind"] == "none")
        self.assertEqual(none["files"], 1)                              # ZZTOP: no list knows it
        self.assertIsNone(none["files_after"])
        scores = [r["score"] for r in v["rows"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        # staged: the new rank shows as new, the file moves onto it
        self.svc.stage_custom_tier(self.req(do="add", name="Fav", groups="ZZTOP", place="above:qxr"))
        v = self.svc.organizer_view("radarr")
        own = next(r for r in v["rows"] if r["kind"] == "own")
        self.assertTrue(own.get("new"))
        self.assertEqual((own["files"], own["files_after"]), (0, 1))
        none = next(r for r in v["rows"] if r["kind"] == "none")
        self.assertEqual((none["files"], none["files_after"]), (1, 0))
        self.assertEqual([o["name"] for o in v["own"]], ["Fav"])
        h = S.render_organizer(v)
        self.assertIn("<b>Fav</b>", h)
        self.assertIn("<span class='pill p-run'>new</span> 4,100", h)
        self.assertIn(f"action='{S.CTIER_POST}'", h)
        self.assertIn("Upgrades stop at", h)
        self.assertIn("staged.</b>", h)
        assert_scripts_ok(self, h)

    def test_cutoff_lines(self):
        fleet = {"instances": {"radarr": {"profiles": {"quality": [
            {"name": "HD-1080p", "until_score": 10000}, {"name": "HD-1080p · Efficient", "until_score": 2200},
            {"name": "Other", "until_score": 5}]}}}}
        R = {"thresholds": {"cutoffFormatScore": 5600}}
        d = _testenv.load_json(TIERS)
        c = S.organizer_cutoffs(fleet, "radarr", {"score_profiles": ["HD-1080p"]}, R, d)
        self.assertEqual([(x["arr"], x["apply"], x["profiles"]) for x in c],
                         [(10000, 5600, ["HD-1080p"]), (2200, 2200, ["HD-1080p · Efficient"])])
        self.assertTrue(c[0]["differs"] and not c[1]["differs"])
        # before the Apps check: the config's own cutoff, said so
        c = S.organizer_cutoffs(None, "radarr", {"score_profiles": ["HD-1080p"]}, R, d)
        self.assertEqual([(x["arr"], x["read"]) for x in c], [(5600, False)])
        self.assertIn("hasn&#x27;t read this profile", S._org_cut_row(dict(c[0], files=0)))

    def test_upgrades_off_today_that_apply_turns_on_keeps_its_line(self):
        # final review 1.0.9 L3: a scored profile with Upgrades Allowed off in the arr today, which the next Apply
        # turns on, still shows where upgrades stop; a Keep copy never does, nor a profile the owner keeps off
        fleet = {"instances": {"radarr": {"profiles": {"quality": [
            {"name": "HD-1080p", "until_score": 5600, "upgrades": False},
            {"name": "HD-1080p · Keep", "until_score": 9000, "upgrades": True}]}}}}
        d = _testenv.load_json(TIERS)
        cfg = {"score_profiles": ["HD-1080p"]}
        R = {"upgrades_on": ["HD-1080p"], "profile_settings": {}, "thresholds": {"cutoffFormatScore": 5600}}
        self.assertTrue(T.plan_turns_upgrades_on(R, "HD-1080p"))
        self.assertEqual([x["profiles"] for x in S.organizer_cutoffs(fleet, "radarr", cfg, R, d)], [["HD-1080p"]])
        # the owner's own upgrade_allowed: Apply leaves it off, so no line
        R2 = dict(R, profile_settings={"HD-1080p": {"upgrade_allowed": False}})
        self.assertEqual(S.organizer_cutoffs(fleet, "radarr", cfg, R2, d), [])
        self.assertIn("Upgrades stop at", S._org_cut_html(S._org_cut_lines(
            S.organizer_cutoffs(fleet, "radarr", cfg, R, d))[0]))

    def test_ghost_cutoff_line(self):
        # a cutoff the next Apply moves: the line where it is now, and a faint one where it will be
        cuts = [{"arr": 10000, "apply": 5600, "read": True, "differs": True, "profiles": ["HD-1080p"]},
                {"arr": 2200, "apply": 2200, "read": True, "differs": False, "profiles": ["E"]}]
        lines = S._org_cut_lines(cuts)
        self.assertEqual([(c["at"], bool(c.get("ghost"))) for c in lines], [(10000, False), (5600, True), (2200, False)])
        g = S._org_cut_html(lines[1])
        self.assertIn("class='cutrow ghost'", g)
        self.assertIn("<b>Upgrades stop at 5,600</b></span> <span class='pill p-warn'>after Apply</span>", g)
        self.assertNotIn("data-cut", g)                                  # the drag preview reads live lines only
        self.assertIn("Radarr/Sonarr has 10,000 today.", g)
        # not read yet: no ghost (the config's own number is the line)
        self.assertEqual(len(S._org_cut_lines([dict(cuts[0], read=False)])), 1)
        self.assertIn("grid-template-areas:'name score' 'kind files' 'act act'", S.CSS)


class Pages(CH.Base):
    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def test_page_and_gate(self):
        # 1.1.2 (the owner's decision 1 of 2026-12-21): Organize is the Ladder; its address sends you there
        code, _, r = self.req("GET", "/tiers/organize?lib=radarr")
        self.assertEqual((code, r.getheader("Location")), (303, "/ladder?lib=radarr"))
        code, body, _ = self.req("GET", "/ladder?lib=radarr&tab=own")
        h = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Your own ranks", h)
        assert_scripts_ok(self, h)
        self.assertIn(S.CTIER_POST, S.CHANGE_POSTS)
        form = {"do": "add", "instance": "radarr", "name": "Fav", "groups": "ZZTOP", "codec": "any",
                "place": "above:qxr"}
        code, body, _ = self.req("POST", S.CTIER_POST, form, dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 200)                                     # the confirm page, nothing staged yet
        c = body.decode()
        self.assertIn("Add your rank Fav in radarr?", c)
        self.assertIn("Stage the new rank", c)
        self.assertIn("name=confirmed value=1", c)
        self.assertEqual(self.svc.pending_edits(), [])
        code, _, r = self.req("POST", S.CTIER_POST, dict(form, confirmed="1"), dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        self.assertRegex(r.getheader("Location"), r"^/ladder\?lib=radarr&row=fav&msg=[0-9a-f]{12}#lr-fav\Z")
        self.assertEqual([e["kind"] for e in self.svc.pending_edits()], ["ctier"])
        ch = self.req("GET", "/changes")[1].decode()
        self.assertIn("radarr: your rank Fav at score 4,100: ZZTOP", ch)    # 1.1.2 (R05-23): no file name tail
        self.assertNotIn("ZZTOP (instances.json)", ch)
        # up stages at once (no confirm); a refusal lands back on the page
        code, _, r = self.req("POST", S.CTIER_POST, {"do": "up", "instance": "radarr", "key": "Fav"},
                              dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        code, _, r = self.req("POST", S.CTIER_POST, {"do": "add", "instance": "radarr-4k", "name": "X",
                                                     "groups": "Y", "place": "never", "confirmed": "1"},
                              dict(self.origin, Accept="text/html"))
        self.assertRegex(r.getheader("Location"), r"^/ladder\?lib=radarr-4k&tab=own&error=")
        # without a browser's Accept, add needs confirmed=1
        self.assertEqual(self.req("POST", S.CTIER_POST, dict(form, name="Other", groups="QQ"), self.origin)[0], 400)

    def test_run_the_audit_comes_back_to_organize(self):
        # final review 1.0.9 L1: Organize's Run the library audit posts back=/tiers/organize?lib=X; it lands there,
        # with the library still picked, not on Tasks (a run refused by the once-a-minute limit too). Anything else past
        # that shape still goes to Tasks.
        # 1.1.2: the address redirects to the Ladder (msg and error kept), so an older form's back still lands well
        for back, want in (("/tiers/organize?lib=radarr", r"^/tiers/organize\?lib=radarr&(?:msg|error)="),
                           ("/tiers/organize", r"^/tiers/organize\?(?:msg|error)="),
                           ("/tiers/organize?lib=radarr&x=1", r"^/system/tasks\?(?:msg|error)="),
                           ("/tiers/organize?lib=a/b", r"^/system/tasks\?(?:msg|error)="),
                           ("//evil.example/tiers/organize", r"^/system/tasks\?(?:msg|error)=")):
            with self.subTest(back=back):
                code, _, r = self.req("POST", "/jobs/run", {"job": "audit", "back": back},
                                      dict(self.origin, Accept="text/html"))
                self.assertEqual(code, 303)
                self.assertRegex(r.getheader("Location"), want)
        self.assertTrue(S.ORGANIZE_BACK_RX.pattern.endswith(r"\Z"))


if __name__ == "__main__":
    unittest.main()
