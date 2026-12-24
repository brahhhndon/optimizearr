"""Rank moves for one library only (backlog item 15, N13): rank-moves.json schema 2 adds "libraries", each library's
own moves laid on that library's tier data after the moves for every library. A schema-1 file keeps loading and keeps
its meaning; a file with no library move is still written as schema 1 (an older version reads it); a schema this
version doesn't know stops in one plain sentence naming the version that wrote it. Plan, apply and verify build each
library from its own data, so a library move changes only that library's formats, and the ladder's promises hold.
Offline: fake arrs. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy, io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402
import test_rollback_rank_moves as RB  # noqa: E402

LIB = "radarr-disney"            # a Managed (tiered) Radarr in the test config; "radarr" is another


def shipped():
    with open(S.IMAGE_TIERS, encoding="utf-8") as fh:
        return json.load(fh)


def spec_names(R, cf):
    """the release-group names a rank format's group condition lists"""
    return " ".join(str((s.get("fields") or {}).get("value") if isinstance(s.get("fields"), dict) else
                        next((f.get("value") for f in s.get("fields") or [] if f.get("name") == "value"), ""))
                    for s in R["cfs"][cf]["specifications"] if s.get("name") == "Group" and not s.get("negate"))


class Load(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.moves = os.path.join(self.tmp, "rank-moves.json")

    def model(self, doc):
        I.wjson(self.moves, T.rank_moves_to_save(doc))
        return T.Model(config_path=I.CONFIG, overlay_path=os.path.join(self.tmp, "o.json"), moves_path=self.moves)

    def doc(self, moves=(), lib_moves=()):
        d, sh = T.new_rank_moves(), shipped()
        for g, t in moves:
            T.set_rank_move(d, sh, g, t)
        for lib, g, t in lib_moves:
            T.set_rank_move(d, sh, g, t, library=lib)
        return d

    def test_a_library_move_changes_only_that_library(self):
        m = self.model(self.doc(lib_moves=[(LIB, "Edge2020", "qxr")]))
        self.assertIs(m.d_for("radarr"), m.d)                                     # no move of its own
        low = lambda names: {n.lower() for n in names}
        self.assertIn("edge2020", low(m.d["x265_tiers"]["compact"]["names"]))     # every library: shipped rank
        dl = m.d_for(LIB)
        self.assertIn("edge2020", low(dl["x265_tiers"]["qxr"]["names"]))
        self.assertNotIn("edge2020", low(dl["x265_tiers"]["compact"]["names"]))
        Rd, Rr = T.Builder(m, LIB).build(), T.Builder(m, "radarr").build()
        qxr, compact = Rd["tier_cf"]["qxr"], Rd["tier_cf"]["compact"]
        self.assertIn("edge2020", spec_names(Rd, qxr).lower())
        self.assertNotIn("edge2020", spec_names(Rd, compact).lower())
        self.assertIn("edge2020", spec_names(Rr, compact).lower())
        self.assertNotIn("edge2020", spec_names(Rr, qxr).lower())
        # the formats' names and scores are the library's own as before: only the group lists moved
        self.assertEqual(set(Rd["cfs"]), set(T.Builder(self.model(self.doc()), LIB).build()["cfs"]))
        title = "Movie.2020.1080p.BluRay.x265-Edge2020"
        hits = lambda R: T.evaluate(list(R["cfs"].values()), title, "radarr")
        self.assertIn(qxr, hits(Rd))
        self.assertNotIn(compact, hits(Rd))
        self.assertIn(Rr["tier_cf"]["compact"], hits(Rr))
        self.assertEqual(m.library_skipped, {})

    def test_a_library_move_wins_over_a_move_for_every_library(self):
        m = self.model(self.doc(moves=[("Edge2020", "taoe")], lib_moves=[(LIB, "Edge2020", "qxr")]))
        self.assertEqual(T.rank_target(m.d, "Edge2020"), "taoe")
        self.assertEqual(T.rank_target(m.d_for(LIB), "Edge2020"), "qxr")
        self.assertEqual(T.rank_target(m.for_library(LIB).d, "Edge2020"), "qxr")
        self.assertIs(T.library_model(m, "radarr"), m)
        # a library's view is laid on once: its Builder takes the view's data, another library's comes from the model
        view = T.library_model(m, LIB)
        self.assertIs(T.Builder(view, LIB).d, view.d)
        self.assertIs(T.library_model(view, LIB), view)
        self.assertIs(view.d_for("radarr"), m.d)
        self.assertIs(T.library_model(view, "radarr"), m)

    def test_set_rank_move_never_overwrites_the_other_kind(self):
        sh = shipped()
        d = self.doc(moves=[("Edge2020", "taoe")])
        T.set_rank_move(d, sh, "Edge2020", "qxr", library=LIB)
        self.assertEqual(d["schema"], 2)
        self.assertEqual(d["moves"]["Edge2020"]["to"], "taoe")                    # the move for every library stays
        self.assertEqual(d["libraries"][LIB]["Edge2020"]["to"], "qxr")
        T.set_rank_move(d, sh, "Edge2020", "t1")                                  # every library: the library's stays
        self.assertEqual(d["libraries"][LIB]["Edge2020"]["to"], "qxr")
        # back to the rank every library uses takes the library's entry out (and the file is schema 1 again)
        T.set_rank_move(d, sh, "Edge2020", "t1", library=LIB)
        self.assertNotIn("libraries", d)
        self.assertEqual(d["schema"], 1)
        T.set_rank_move(d, sh, "Edge2020", "qxr", library=LIB)
        T.set_rank_move(d, sh, "Edge2020", T.RANK_SHIPPED, library=LIB)
        self.assertNotIn("libraries", d)
        self.assertEqual(d["moves"]["Edge2020"]["to"], "t1")
        with self.assertRaises(T.Abort):
            T.set_rank_move(d, sh, "Edge2020", "qxr", library="../x")

    def test_saved_shape(self):
        s1 = T.rank_moves_to_save(self.doc(moves=[("ZZNEW", "qxr")]))
        self.assertEqual((s1["schema"], s1["written_by"]), (1, T.VERSION))
        self.assertNotIn("libraries", s1)
        s2 = T.rank_moves_to_save(self.doc(lib_moves=[(LIB, "ZZNEW", "qxr")]))
        self.assertEqual(s2["schema"], 2)
        self.assertEqual(list(s2["libraries"]), [LIB])
        # a schema-1 file (as 1.0.7 wrote it) keeps loading and keeps its meaning
        I.wjson(self.moves, {"schema": 1, "moves": {"ZZNEW": {"to": "qxr", "shipped": []}}})
        doc = T.load_rank_moves(self.moves)
        self.assertEqual(doc["moves"]["ZZNEW"]["to"], "qxr")
        self.assertNotIn("libraries", doc)
        self.assertEqual(T.rank_moves_flat(s2), {("ZZNEW", LIB): "qxr"})

    def test_a_newer_schema_stops_in_words_and_names_the_writer(self):
        I.wjson(self.moves, {"schema": 3, "written_by": "1.4.0", "moves": {}})
        with open(self.moves) as fh:
            before = fh.read()
        with self.assertRaises(T.Abort) as cm:
            T.load_rank_moves(self.moves)
        msg = str(cm.exception)
        self.assertIn("written by Optimizearr 1.4.0", msg)
        self.assertIn(f"this version ({T.VERSION}) reads schemas 1 and 2", msg)
        self.assertIn("Roll back", msg)
        self.assertNotIn("Traceback", msg)
        with open(self.moves) as fh:
            self.assertEqual(fh.read(), before)                                   # never rewritten
        I.wjson(self.moves, {"schema": 7, "moves": {}, "written_by": "<b>x"})
        with self.assertRaises(T.Abort) as cm:
            T.load_rank_moves(self.moves)
        self.assertIn("written by a newer Optimizearr", str(cm.exception))
        with self.assertRaises(T.Abort):                                          # the whole tool: a plain STOP
            T.Model(config_path=I.CONFIG, overlay_path=os.path.join(self.tmp, "o.json"), moves_path=self.moves)

    def test_moves_that_cannot_be_laid_on_are_said(self):
        doc = self.doc()
        doc["schema"] = 2
        doc["libraries"] = {LIB: {"Prof": {"to": "qxr", "shipped": ["prof"]},      # would empty the Prof rank
                                  "ZZNEW": {"to": "gone_tier", "shipped": []}},
                            "radarr-archive": {"ZZNEW": {"to": "qxr", "shipped": []}},   # Read only
                            "nope": {"ZZNEW": {"to": "qxr", "shipped": []}}}
        m = self.model(doc)
        why = {lib: {g for g, _, _ in rows} for lib, rows in m.library_skipped.items()}
        self.assertEqual(why, {LIB: {"Prof", "ZZNEW"}, "radarr-archive": {"ZZNEW"}, "nope": {"ZZNEW"}})
        self.assertIn("Prof", m.d_for(LIB)["x265_tiers"]["prof"]["names"])         # left out, not laid on
        self.assertIs(m.d_for("radarr-archive"), m.d)

    def test_desired_hash_follows_the_library_moves(self):
        a = self.model(self.doc())
        b = self.model(self.doc(lib_moves=[(LIB, "Edge2020", "qxr")]))
        self.assertNotEqual(T.desired_parts(a)["data"], T.desired_parts(b)["data"])
        self.assertEqual(T.desired_parts(a)["data"], T.stable_hash(a.d))           # unchanged without library moves

    def test_verify_cases_follow_the_moves(self):
        m = self.model(self.doc(lib_moves=[(LIB, "Edge2020", "qxr")]))
        base = "Plain.Movie.2020"
        cases = T.verify_cases(m, LIB, "radarr", base) + T.regression_cases(m, LIB, "radarr", base)
        out, moved = T.moved_group_cases(m, LIB, "radarr", base, cases)
        self.assertEqual(moved, ["Edge2020"])
        self.assertFalse([c for c in out if "edge2020" in c[0].lower() and "QxR" not in str(c[1])])
        R = T.Builder(m, LIB).build()
        new = [c for c in out if c[0].endswith("x265-Edge2020")]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0][1], {R["tier_cf"]["qxr"]})
        # every case holds on the library's own formats (what the fake arr's parser answers)
        cfs = list(R["cfs"].values())
        for title, must, mustnot in out:
            got = T.evaluate(cfs, title, "radarr")
            self.assertTrue(must <= got and not (got & mustnot), (title, must, mustnot & got))
        # another library: its cases are the shipped ones
        self.assertEqual(T.moved_group_cases(m, "radarr", "radarr", base, cases)[1], [])

    def test_what_if_for_one_library(self):
        m = self.model(self.doc())
        m.state_dir = os.path.join(self.tmp, "state")
        os.makedirs(m.state_dir)
        f = {"title": "Movie", "year": 2020, "season": None, "group": "Edge2020", "size": 4 * 1024 ** 3,
             "res": 1080, "profile": "1080p", "name": "Movie.2020.1080p.BluRay.x265-Edge2020.mkv", "codec": "x265"}
        T.write_snapshot(m, "snapshot-files.json.gz", {LIB: {"files": [f]}, "radarr": {"files": [f]}})
        every = T.what_if(m, [("Edge2020", "qxr")])
        self.assertEqual(set(every["instances"]), {LIB, "radarr"})
        one = T.what_if(m, [("Edge2020", "qxr")], library=LIB)
        self.assertEqual(set(one["instances"]), {LIB})
        row, = one["instances"][LIB]["files"]
        self.assertGreater(row["score_to"], row["score_from"])
        self.assertIn("QxR", row["to"])
        with self.assertRaises(T.Abort):
            T.what_if(m, [("Edge2020", "qxr")], library="radarr-archive")         # Read only: no ranks to move
        # with the move saved for the library, a what-if for every library leaves that library alone
        m2 = self.model(self.doc(lib_moves=[(LIB, "Edge2020", "qxr")]))
        m2.state_dir = m.state_dir
        r = T.what_if(m2, [("Edge2020", "taoe")])
        self.assertEqual(r["instances"][LIB]["files"], [])
        self.assertEqual(len(r["instances"]["radarr"]["files"]), 1)


class EndToEnd(unittest.TestCase):
    """plan -> apply -> verify on fake arrs with a move for one library: only that library's formats change, the
    ladder's invariants hold in both, and a second plan is empty"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.moves = os.path.join(self.tmp, "rank-moves.json")
        d = T.new_rank_moves()
        T.set_rank_move(d, shipped(), "Edge2020", "qxr", library=LIB)
        I.wjson(self.moves, T.rank_moves_to_save(d))
        self.overlay = os.path.join(self.tmp, "overlay.json")
        I.wjson(self.overlay, {"schema": 1, "instances": {}})
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay, moves_path=self.moves)
        self.model.state_dir = os.path.join(self.tmp, "state")
        movies = [{"id": 1, "title": "Plain Movie", "year": 2020, "qualityProfileId": 1, "monitored": True,
                   "runtime": 100}]
        self.arrs = {}
        for n in ("radarr", LIB):
            cfs, profiles, qdefs = I.old_state(self.model, n, "radarr")
            self.arrs[n] = T.MemArr("radarr", cfs, profiles, qdefs, items=copy.deepcopy(movies), files=[],
                                    version="6.4.4")
        self._connect = T.connect

        def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
            model.unreachable = []
            return {k: (v, "radarr", "6.4.4") for k, v in self.arrs.items() if not only or k in only}
        T.connect = connect
        self.addCleanup(setattr, T, "connect", self._connect)

    def run_cmd(self, fn, **kw):
        # 1.1.1 A1: these tests write no audit snapshot, so every apply would need --confirm-demotions (the
        # check fails closed); the tests of the gate itself (test_demotions.py) pass it explicitly
        if fn is T.cmd_apply:
            kw.setdefault("confirm_demotions", True)
        args = type("A", (), dict({"only": None}, **kw))()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = fn(self.model, args)
        return rc, buf.getvalue()

    def live_groups(self, n, cf):
        """the live format's group condition (the positive one), lower case"""
        specs = next(c for c in self.arrs[n].cfs if c["name"] == cf)["specifications"]
        return json.dumps([s for s in specs if s.get("name") == "Group"]).lower()

    def test_plan_apply_verify(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        plan_file = out.split("plan file: ")[1].split()[0]
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        R = {n: T.Builder(self.model, n).build() for n in self.arrs}
        qxr, compact = R[LIB]["tier_cf"]["qxr"], R[LIB]["tier_cf"]["compact"]
        self.assertIn("edge2020", self.live_groups(LIB, qxr))
        self.assertNotIn("edge2020", self.live_groups(LIB, compact))
        self.assertIn("edge2020", self.live_groups("radarr", compact))
        self.assertNotIn("edge2020", self.live_groups("radarr", qxr))
        for n, mem in self.arrs.items():
            # the ladder's promises (a Large x264 release stays under Tier 6, a block stays a block, ...) hold
            self.assertEqual(T.invariants(self.model, n, R[n], mem.cfs, mem.profiles), [], n)
            self.assertEqual(T.tiered_score_invariants(self.model, n, R[n]), [], n)
            ops, _ = T.plan_instance(self.model, n, "radarr", T.read_live(mem, "radarr"))
            self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        # the fake parser scores an Edge2020 release as QxR in the Disney library only
        t = "Plain.Movie.2020.1080p.BluRay.x265-Edge2020"
        d = {cf["name"] for cf in self.arrs[LIB].get("/parse?title=" + t)["customFormats"]}
        r = {cf["name"] for cf in self.arrs["radarr"].get("/parse?title=" + t)["customFormats"]}
        self.assertIn(qxr, d)
        self.assertNotIn(compact, d)
        self.assertIn(compact, r)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertIn("check the rank you moved them to", out)

    def test_verify_fails_closed_when_a_library_move_cannot_be_laid_on(self):
        rc, out = self.run_cmd(T.cmd_plan)
        plan_file = out.split("plan file: ")[1].split()[0]
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=plan_file)[0], 0)
        doc = T.load_rank_moves(self.moves)
        doc["libraries"][LIB]["ZZNEW"] = {"to": "gone_tier", "shipped": []}      # a rank this version lacks
        I.wjson(self.moves, T.rank_moves_to_save(doc))
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay, moves_path=self.moves)
        self.model.state_dir = os.path.join(self.tmp, "state")
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 1, out)
        self.assertIn(f"{LIB}: your rank move of ZZNEW to gone_tier for this library can't be used", out)
        self.assertIn("VERIFY FAILED", out)


class Page(CH.Base):
    def moves_file(self):
        with open(self.svc.pending_files()["rank-moves.json"]) as fh:
            return json.load(fh)

    def test_stage_a_library_move(self):
        self.svc.stage({"kind": "move", "group": "Edge2020", "tier": "taoe"})
        edits = self.svc.stage({"kind": "move", "group": "Edge2020", "tier": "qxr", "instance": LIB})
        self.assertEqual(len(edits), 2)                                           # its own change, not a replace
        doc = self.moves_file()
        self.assertEqual(doc["schema"], 2)
        self.assertEqual(doc["moves"]["Edge2020"]["to"], "taoe")
        self.assertEqual(doc["libraries"][LIB]["Edge2020"]["to"], "qxr")
        self.assertEqual(S.describe_edit(edits[-1]), f"{LIB}: move Edge2020 to {S.tier_word('qxr')}, in {LIB} only")
        for bad in ("radarr-archive", "sonarr-4k", "nope"):
            with self.assertRaises(ValueError) as cm:
                self.svc.stage({"kind": "move", "group": "Edge2020", "tier": "qxr", "instance": bad})
            self.assertIn("Managed libraries", str(cm.exception))
        # a move that would empty a rank in that library is refused in words
        with self.assertRaises(ValueError) as cm:
            self.svc.stage({"kind": "move", "group": "Prof", "tier": "qxr", "instance": LIB})
        self.assertIn("only group", str(cm.exception))
        # back to the rank every library uses: needs a move of the library's own
        with self.assertRaises(ValueError):
            self.svc.stage({"kind": "move", "group": "NTb", "tier": T.RANK_SHIPPED, "instance": LIB})
        self.svc.stage({"kind": "move", "group": "Edge2020", "tier": T.RANK_SHIPPED, "instance": LIB})
        self.assertNotIn("libraries", self.moves_file())

    def test_ranks_panel_and_what_if_form(self):
        d = T.new_rank_moves()
        T.set_rank_move(d, shipped(), "Edge2020", "qxr", library=LIB)
        I.wjson(self.svc.moves_path, T.rank_moves_to_save(d))
        mv = self.svc.rank_moves_view()
        self.assertIsNone(mv["error"])
        row, = mv["rows"]
        self.assertEqual((row["group"], row["library"], row["to"]), ("Edge2020", LIB, "qxr"))
        html = S.ranks_in_use_html("moves", [], moves=mv)
        self.assertIn(f"{LIB} only", html)
        self.assertIn("Stage: every library&#x27;s rank", html)
        # 1.1.2: Ranks only reads; the Ladder stages it, the library carried in the link and in the Ladder's form
        self.assertIn(f"tier=shipped&amp;library={LIB}#lmove", html)
        self.assertIn(f"name='library' value='{LIB}'", S.ranks_in_use_html("moves", [], moves=mv, ladder=LIB,
                                                                            short=True))
        form = S.whatif_form(self.svc.whatif_tiers(), "Edge2020", "qxr", libs=self.svc.whatif_libs(), lib=LIB)
        self.assertIn(f"<option value='{LIB}' selected>in {LIB} only</option>", form)
        self.assertIn("in every library", form)
        self.assertEqual(self.svc.whatif_now("Edge2020", LIB), "qxr")
        self.assertEqual(self.svc.whatif_now("Edge2020"), "compact")

    def test_a_newer_file_is_said_not_a_traceback(self):
        I.wjson(self.svc.moves_path, {"schema": 3, "written_by": "1.9.0", "moves": {}})
        mv = self.svc.rank_moves_view()
        self.assertIn("written by Optimizearr 1.9.0", mv["error"])
        with self.assertRaises(ValueError) as cm:
            self.svc.live_moves()
        self.assertIn("written by Optimizearr 1.9.0", str(cm.exception))


class PageForms(CH.Pages):
    def test_what_if_and_stage_through_the_forms(self):
        body = self.req("GET", "/what-if")[1].decode()
        self.assertIn("in every library", body)
        self.assertIn(f">in {LIB} only</option>", body)
        assert_scripts_ok(self, body)
        code, body, _ = self.req("GET", f"/what-if?group=Edge2020&tier=qxr&lib={LIB}")
        body = body.decode()
        self.assertEqual(code, 200, body)
        self.assertIn(f"What if Edge2020 moved to {S.tier_word('qxr')} in {LIB} only", body)
        r = {"files_at": "2026-12-01T00:00:00", "grabs_at": None, "instances": {}, "notes": [], "moves": []}
        staged = S.render_whatif(r, self.svc.whatif_tiers(), "Edge2020", "qxr", lib=LIB,
                                 libs=self.svc.whatif_libs())
        self.assertIn(f"tier=qxr&amp;library={LIB}#lmove", staged)          # the Ladder link carries the library
        self.assertEqual(self.req("GET", "/what-if?group=Edge2020&tier=qxr&lib=radarr-archive")[0], 400)
        code, _, r = self.req("POST", "/changes/move", {"group": "Edge2020", "tier": "qxr", "library": LIB},
                              dict(self.origin, Accept="text/html"))
        self.assertEqual(code, 303)
        self.assertIn("at=staged", r.getheader("Location"))
        body = self.req("GET", "/changes")[1].decode()
        self.assertIn(f"move Edge2020 to {S.tier_word('qxr')}, in {LIB} only", body)
        # 1.1.2: Move a group is on the Ladder (Changes links there), with the same library list
        self.assertIn(f">in {LIB} only</option>", self.req("GET", f"/ladder?lib={LIB}&tab=groups")[1].decode())
        st = json.loads(self.req("GET", "/api/changes")[1])
        self.assertEqual(st["edits"], [{"kind": "move", "group": "Edge2020", "tier": "qxr", "instance": LIB}])
        self.assertEqual(self.radarr_writes(), [])


class RollBackAcrossTheSchemaChange(RB.MovesRollback):
    """roll back works across schema 1 <-> 2: the live file holds a library move (schema 2) and the kept copy is a
    schema-1 file from before; rolling back puts the copy back whole, keeps the schema-2 file, and rolling forward
    to that kept file brings the library move back"""

    def test_roll_back_and_forward(self):
        d = T.new_rank_moves()
        T.set_rank_move(d, shipped(), "Edge2020", "qxr", library=LIB)
        I.wjson(self.svc.moves_path, T.rank_moves_to_save(d))
        words = self.svc.moves_rollback_words(RB.COPY)
        self.assertIn(f"Edge2020 in {LIB}: moved to qxr → its shipped rank", words)
        self.clock.advance(seconds=5)
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck), {"backup": RB.COPY, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertNotIn("error=", h["Location"])
        self.assertEqual(self.live(), RB.moves_doc())                              # the schema-1 copy, whole
        kept = sorted(n for n in os.listdir(self.bdir) if S.MOVES_BACKUP_RX.match(n) and n != RB.COPY)
        two = []
        for n in kept:
            with open(os.path.join(self.bdir, n)) as fh:
                if json.load(fh).get("schema") == 2:
                    two.append(n)
        self.assertEqual(len(two), 1)
        self.clock.advance(seconds=5)
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck), {"backup": two[0], "confirmed": "1"})
        self.assertNotIn("error=", h["Location"])
        self.assertEqual(self.live()["libraries"][LIB]["Edge2020"]["to"], "qxr")
        # a copy written by a newer version is refused in words, nothing changed
        with open(os.path.join(self.bdir, "rank-moves-20261201-010209.json"), "w") as fh:
            json.dump({"schema": 3, "written_by": "1.9.0", "moves": {}}, fh)
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck),
                              {"backup": "rank-moves-20261201-010209.json", "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.live()["libraries"][LIB]["Edge2020"]["to"], "qxr")


if __name__ == "__main__":
    unittest.main()
