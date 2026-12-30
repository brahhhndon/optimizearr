"""1.1.3 (the owner's decisions of 2026-12-22): a Managed library in somebody else's setup. A 4K profile nobody picked
is left alone (plan, apply, verify, the page), a picked one says what it costs, one an earlier version scored is not
put back; an unticked profile that is still scored says so. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_changes as CH  # noqa: E402
import test_integration as I  # noqa: E402
import test_setup_wizard as W  # noqa: E402

HDR = "HDR/DV (block)"


def quals(*names):
    return [{"allowed": True, "items": [], "quality": {"id": 50 + i, "name": n, "resolution": T.quality_res(n)}}
            for i, n in enumerate(names)]


def uhd_profile(like, scores, name="Ultra-HD", names=("Bluray-2160p", "WEBDL-2160p"), pid=77):
    p = copy.deepcopy(like)
    p.update(id=pid, name=name, items=quals(*names), minFormatScore=7, cutoffFormatScore=1234)
    for fi in p["formatItems"]:
        fi["score"] = scores.get(fi["name"], 0)
    return p


class Is4kProfile(unittest.TestCase):
    def test_rule(self):
        for name, names, want in (("Ultra-HD", ("Bluray-2160p",), True), ("UHD Bluray + WEB", ("WEBDL-2160p",), True),
                                  ("Best", ("Bluray-2160p", "WEBDL-2160p"), True),
                                  ("4K", ("Bluray-1080p", "Bluray-2160p"), True),          # a lower fallback
                                  ("Any", ("DVD", "Bluray-1080p", "Bluray-2160p"), False),
                                  ("HD-1080p", ("Bluray-1080p",), False),
                                  ("4K later", ("Bluray-1080p",), False),
                                  ("1080p and 4K", ("Bluray-1080p", "Bluray-2160p"), False)):
            self.assertEqual(T.is_4k_profile({"name": name, "items": quals(*names)}), want, name)
            # the Apps check's row says the same
            self.assertEqual(T.is_4k_profile({"name": name, "allowed": [[n, []] for n in names]}), want, name)
        self.assertTrue(T.is_4k_profile({"name": "Ultra-HD"}))
        self.assertFalse(T.is_4k_profile({"name": "HD-1080p"}))
        self.assertFalse(T.is_4k_profile(None))

    def test_left_out_only_when_not_named_in_a_managed_library(self):
        p = {"name": "Ultra-HD", "items": quals("Bluray-2160p")}
        self.assertTrue(T.left_out_4k({"mode": "tiered", "score_profiles": ["HD-1080p"]}, p))
        self.assertTrue(T.left_out_4k({"mode": "tiered"}, p))
        self.assertFalse(T.left_out_4k({"mode": "tiered", "score_profiles": ["Ultra-HD"]}, p))
        self.assertFalse(T.left_out_4k({"mode": "tiered", "score_profiles": ["Ultra-HD"]},
                                       dict(p, name="Ultra-HD" + T.SEP + "Keep")))
        self.assertFalse(T.left_out_4k({"mode": "addon", "pack": "uhd"}, p))


class PlanLeaves4kAlone(RV.Base):
    def setUp(self):
        super().setUp()
        self.fmt = next(fi["name"] for fi in self.radarr.profiles[0]["formatItems"])

    def add(self, scores, **kw):
        self.radarr.profiles.append(uhd_profile(self.radarr.profiles[0], scores, **kw))
        return self.radarr.profiles[-1]

    def ops(self):
        return T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"))[0]

    def test_not_picked_is_left_out_and_said(self):
        self.add({self.fmt: 500})
        ops = self.ops()
        self.assertNotIn("Ultra-HD", [u["name"] for u in ops["profile_update"]])
        said = [n for n in ops["notes"] if "'Ultra-HD' is left alone" in n]
        self.assertEqual(len(said), 1, ops["notes"])
        self.assertIn("would refuse every HDR and Dolby Vision release", said[0])

    def test_unscored_says_nothing(self):
        self.add({})
        self.assertFalse([n for n in self.ops()["notes"] if "Ultra-HD" in n])

    def test_picked_is_scored_with_a_warning(self):
        self.add({self.fmt: 500})
        self.model.c["instances"]["radarr"]["score_profiles"] = ["1080p", "Ultra-HD"]
        ops = self.ops()
        self.assertIn("Ultra-HD", [u["name"] for u in ops["profile_update"]])
        said = [n for n in ops["notes"] if "'Ultra-HD' is a 4K profile and it is picked" in n]
        self.assertEqual(len(said), 1, ops["notes"])
        self.assertTrue(said[0].startswith("!! "))

    def test_apply_leaves_it_and_verify_passes_with_a_warning(self):
        path, _p, _o = self.plan()
        self.run_cmd(T.cmd_apply, planfile=path)                       # the library as the tool leaves it
        base = next(p for p in self.radarr.profiles if p["name"] == "1080p")
        self.assertIn(HDR, [fi["name"] for fi in base["formatItems"]])
        # an earlier version scored the 4K profile too
        self.add({fi["name"]: fi["score"] for fi in base["formatItems"]})
        before = copy.deepcopy(self.radarr.profiles[-1])
        path, _p, out = self.plan()
        self.assertIn("'Ultra-HD' is a 4K profile that this tool scored before", out)
        self.assertIn("nothing is put back", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.radarr.profiles[-1], before)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"warn +radarr: 'Ultra-HD' is a 4K profile that this tool scored before")
        # a file marker score set there by hand: plan and Apply leave the profile alone, so the check does too
        for fi in self.radarr.profiles[-1]["formatItems"]:
            if fi["name"] == T.FILE_MARKER_CF:
                fi["score"] = 7
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)

    def test_config_review_never_asks_to_score_it(self):
        rows = [{"name": "Ultra-HD", "titles": 500, "scored": False, "uhd": True},
                {"name": "Other", "titles": 500, "scored": False}]
        live = {"libraries": {"radarr": {"titles": 1000, "profiles": rows}}}
        got = str(T.config_review({"instances": {"radarr": {"mode": "tiered", "app": "radarr",
                                                              "score_profiles": ["1080p"]}}}, None, live))
        self.assertNotIn("Ultra-HD", got)


LIVE = [{"name": "HD-1080p", "scored": 40}, {"name": "Any", "scored": 3}, {"name": "SD", "scored": 0},
        {"name": "Ultra-HD", "scored": 5, "uhd": True}]


class PageSaysIt(unittest.TestCase):
    def cell(self, sp, mode="tiered", **kw):
        return S.libraries_profiles_cell("films", dict({"mode": mode, "app": "radarr", "score_profiles": sp}, **kw), LIVE)

    def test_unticked_but_scored(self):
        h = self.cell(["HD-1080p"], lang_any=True)
        self.assertEqual(h.count("Not ticked, still scored"), 1)              # Any; not SD, not HD-1080p, not Ultra-HD
        self.assertIn("Apply sets its scores, minimum, cutoff and language.", h)
        self.assertNotIn("language", self.cell(["HD-1080p"]))
        self.assertIn("Not ticked, still scored", self.cell([], mode="addon"))
        self.assertNotIn("minimum", self.cell([], mode="addon"))
        self.assertNotIn("still scored", self.cell([], mode="protect"))

    def test_4k(self):
        self.assertIn("4K, not ticked: left alone", self.cell(["HD-1080p"]))
        self.assertIn("warnline'>This is a 4K profile", self.cell(["HD-1080p", "Ultra-HD"]))
        self.assertNotIn("4K, not ticked", self.cell([], mode="addon"))

    def test_saved_and_confirm_words(self):
        old = {"instances": {"films": {"mode": "tiered", "app": "radarr", "score_profiles": ["Any", "Ultra-HD"],
                                       "features": {"profile_language_any": True}}}}
        new = copy.deepcopy(old)
        new["instances"]["films"]["score_profiles"] = ["HD-1080p"]
        got = S.profile_pick_said(old, new, {"films": LIVE})
        self.assertEqual(len(got), 2, got)
        self.assertIn("films: Any is still scored without a tick", got[0])
        self.assertIn("minimum, cutoff and language", got[0])
        self.assertIn("Ultra-HD is a 4K profile and is left alone from now on", got[1])
        self.assertIn("refuses every HDR", " ".join(S.profile_pick_said(new, old, {"films": LIVE})))
        self.assertEqual(S.profile_pick_said(old, old, {"films": LIVE}), [])

    def test_profiles_page_agrees(self):
        lb = {"mode": "tiered", "score_profiles": ["HD-1080p"], "want": {}}
        row = {"name": "Ultra-HD", "scored": 5, "allowed": [["Bluray-2160p", []]]}
        self.assertFalse(S.profile_tool_sets(lb, row)["scored"])
        self.assertTrue(S.profile_tool_sets(dict(lb, score_profiles=["Ultra-HD"]), row)["scored"])

    def test_wizard_step_4(self):
        rows = T.profile_usage_rows([{"id": 1, "name": "Ultra-HD", "items": quals("Bluray-2160p")},
                                     {"id": 2, "name": "HD-1080p", "items": quals("Bluray-1080p")}],
                                    [{"qualityProfileId": 1}] * 9 + [{"qualityProfileId": 2}])
        self.assertEqual([r.get("uhd") for r in rows], [True, None])
        usage = {"libraries": {"radarr": {"profiles": rows}}}
        cfg = W.fixture()
        cfg["instances"] = {"radarr": {"app": "radarr", "mode": "tiered", "ladder": "standard", "score_profiles": []}}
        h = S._wiz_profiles({}, {"cfg": cfg, "usage": usage})
        self.assertRegex(h, r"value='HD-1080p' checked")               # not the 4K one, though most titles use it
        self.assertNotRegex(h, r"value='Ultra-HD' checked")
        self.assertIn("This profile is for 4K", h)
        self.assertIn("A 4K profile you don't tick is left alone", h)


X265 = [T.spec("x265", "ReleaseTitleSpecification", r"[xh][ ._-]?265|\bHEVC\b", required=True),
        T.spec("Not 2160p", "ResolutionSpecification", 2160, negate=True, required=True)]
AV1 = [T.spec("AV1", "ReleaseTitleSpecification", r"\bAV1\b", required=True)]
ONE = [T.spec("x265", "ReleaseTitleSpecification", r"x265", required=True),
       T.spec("Harbor", "ReleaseGroupSpecification", "^(Harbor)$", required=True)]


class X265Blocked(RV.Base):
    """U4-02: a kept format that cancels the x265 ranks (TRaSH's "x265 (HD)" at -10000)"""
    def add(self, mem, name, specs, score, pid=None):
        cid = max(c["id"] for c in mem.cfs) + 1
        mem.cfs.append({"id": cid, "name": name, "includeCustomFormatWhenRenaming": False, "specifications": specs})
        for p in mem.profiles:
            p["formatItems"].append({"format": cid, "name": name, "score": score if pid in (None, p["id"]) else 0})

    def applied(self):
        path, _p, _o = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)

    def row(self, n, mem, name):
        ops = T.plan_instance(self.model, n, n, T.read_live(mem, n))[0]
        return next(r for r in ops["foreign_scored"] if r["name"] == name), ops

    def test_the_plan_says_it_blocks_every_rank(self):
        for n, mem in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            self.add(mem, "x265 (HD)", copy.deepcopy(X265), -10000)
            self.add(mem, "AV1", copy.deepcopy(AV1), -10000)
            self.add(mem, "Harbor", copy.deepcopy(ONE), -10000)
            r, ops = self.row(n, mem, "x265 (HD)")
            self.assertEqual(r["x265"]["refused"], r["x265"]["of"], r)
            self.assertGreater(r["x265"]["of"], 5)
            said = [x for x in ops["notes"] if "'x265 (HD)'" in x]
            self.assertEqual(len(said), 1, ops["notes"])
            self.assertTrue(said[0].startswith("!! "))
            self.assertIn("grabs no x265 release", said[0])
            self.assertEqual(S.fmt_recommend(r)[0], "zero")
            for other in ("AV1", "Harbor"):                  # another codec, one group's x265: not the ranks' business
                r = self.row(n, mem, other)[0]
                self.assertNotIn("x265", r)
                self.assertEqual(S.fmt_recommend(r)[0], "keep")

    def test_smaller_scores(self):
        self.add(self.radarr, "x265 (HD)", copy.deepcopy(X265), -200)
        self.assertNotIn("x265", self.row("radarr", self.radarr, "x265 (HD)")[0])
        for p in self.radarr.profiles:
            p["formatItems"][-1]["score"] = -4500
        r = self.row("radarr", self.radarr, "x265 (HD)")[0]
        self.assertLess(r["x265"]["refused"], r["x265"]["of"])
        self.assertEqual(S.fmt_recommend(r)[0], "zero")

    def test_verify_warns_and_passes_until_it_scores_0(self):
        self.applied()
        self.add(self.radarr, "x265 (HD)", copy.deepcopy(X265), -10000)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"warn +radarr: your format 'x265 \(HD\)' scores -10000")
        self.model.c["instances"]["radarr"]["zero_formats"] = ["x265 (HD)"]
        self.applied()
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("x265 (HD)", out)

    def test_the_page_never_says_leaving_it_is_safe(self):
        r = dict(self_row(-10000), instance="films")
        pd = {"foreign": [r, dict(self_row(-10000, "AV1", AV1), instance="films")], "libraries": []}
        h = S.fmt_block(pd)[0]
        self.assertIn("Decide x265 (HD):", h)
        self.assertNotIn("Leaving them is safe", h)
        self.assertIn("it stops x265", S.fmt_optional_line(2, 2, pd, {}))
        self.assertIn("it stops x265", S.fmt_pointer(pd))
        staged = {("films", "x265 (HD)"): "zero"}
        self.assertIn("Leaving them is safe", S.fmt_block(pd, staged)[0])
        self.assertIn("leaving them is safe", S.fmt_optional_line(1, 2, pd, staged))


class TakenOver(RV.Base):
    """U4-03: a first takeover of a TRaSH library, "delete formats this tool didn't build" off"""
    NAMES = {"HD Bluray Tier 01": 1800, "WEB Tier 01": 1700, "LQ": -10000, "Mine": 5}

    def setUp(self):
        super().setUp()
        mem = self.radarr
        mem.cfs[:] = [{"id": i + 1, "name": n, "includeCustomFormatWhenRenaming": False, "specifications": [
            T.spec(n, "ReleaseGroupSpecification", "^(Harbor)$")]} for i, n in enumerate(self.NAMES)]
        for p in mem.profiles:
            p["formatItems"] = [{"format": c["id"], "name": c["name"], "score": self.NAMES[c["name"]]} for c in mem.cfs]

    def ops(self):
        return T.plan_instance(self.model, "radarr", "radarr", T.read_live(self.radarr, "radarr"),
                               rollout_check=lambda R: (True, ""))[0]

    def round_2(self):
        ops = self.ops()
        if (ops.get("rollout") or {}).get("held"):    # round 1 of the file marker holds the rest back
            for b in ops["cf_create"]:
                self.radarr.cfs.append(dict(b, id=900 + len(self.radarr.cfs)))
                for p in self.radarr.profiles:
                    p["formatItems"].append({"format": self.radarr.cfs[-1]["id"], "name": b["name"], "score": 0})
            ops = self.ops()
        return ops

    def test_the_plan_leaves_each_one_and_sets_it_to_0(self):
        """1.1.10: it renamed 'HD Bluray Tier 01', deleted 'WEB Tier 01' and rewrote 'LQ' before"""
        ops = self.round_2()
        self.assertEqual((ops["own_replaced"], ops["cf_delete"], ops["cf_update"]), ([], [], []))
        self.assertEqual({r["name"]: r["ours"] for r in ops["whose"]["zero"]}, {
            "HD Bluray Tier 01": "x264 Tier 1", "WEB Tier 01": "x264 Tier 1", "LQ": "LQ groups (block)"})
        self.assertTrue({"x264 Tier 1", "LQ groups (block)"} <= {b["name"] for b in ops["cf_create"]})
        d = T.describe(ops)
        self.assertIn("SET TO 0 in", d)
        self.assertRegex(d, r"'LQ' +-10,000 -> 0 +ours: 'LQ groups \(block\)'")
        self.assertIn("Leaving Managed puts your scores back", d)
        self.assertNotIn("YOUR FORMATS THIS PLAN CHANGES", d)
        # keep_formats: it keeps its score, and the plan says that it adds to ours
        self.model.c["instances"]["radarr"]["keep_formats"] = ["LQ", "WEB Tier 01", "HD Bluray Tier 01"]
        ops = self.round_2()
        self.assertEqual((ops["whose"]["zero"], ops["owned"]["was"]), ([], {}))
        self.assertIn("'LQ' keeps its -10,000 as you chose", T.describe(ops))

    def test_an_established_library_lists_nothing(self):
        for _round in (1, 2):
            path, _p, _o = self.plan()
            rc, out = self.run_cmd(T.cmd_apply, planfile=path)
            self.assertEqual(rc, 0, out)
        self.assertEqual(next(c for c in self.radarr.cfs if c["name"] == "LQ")["specifications"][0]["name"], "LQ")
        lq = next(c for c in self.radarr.cfs if c["name"] == "LQ groups (block)")
        lq["specifications"] = lq["specifications"][:1]           # drift on a format that is the tool's
        ops = self.ops()
        self.assertEqual([u["old_name"] for u in ops["cf_update"]], ["LQ groups (block)"])
        self.assertEqual(ops["own_replaced"], [])
        self.assertNotIn("YOUR FORMATS", T.describe(ops))

    def test_deletes_block_names_the_two_ways_on(self):
        plan = {"instances": {"r": {"ops": {"cf_delete": [{"id": 1, "name": "WEB Tier 01", "why": "superseded by 'x'"}]}}},
                "scored_deletes": [{"instance": "r", "id": 1, "scored": ["r 'HD' +1700"]}]}
        d = T.describe_deletes(plan, 1)
        self.assertIn("--confirm-deletes", d)
        self.assertIn("Keep mine separate", d)
        self.assertNotIn("give the format a non-zero score", d)

    def test_the_page(self):
        own = [{"name": "WEB Tier 01", "to": None, "how": "deleted", "why": "superseded by 'x264 Tier 1'", "by": "x264 Tier 1"},
               {"name": "LQ", "to": "LQ", "how": "rewritten", "same": "differs", "diff": ["other groups"]}]
        pd = {"libraries": [{"instance": "films", "own": own}],
              "deletes": [{"instance": "films", "name": "WEB Tier 01", "why": own[0]["why"], "scored": ["films 'HD' +1700"]}]}
        h = S.own_replaced_html(pd)
        self.assertIn("Apply is held:", h)
        self.assertIn("Decide this one: it still has a score", h)
        self.assertIn("Yours: <b>LQ</b> → rewritten", h)
        self.assertEqual(h.count(S.OWN_KEEP + "</button>"), 1)             # none for the rewritten one
        self.assertNotIn("Apply is held:", S.own_replaced_html(pd, {("films", "WEB Tier 01"): "keep"}))
        self.assertNotIn("Decide this one", S.own_replaced_html(dict(pd, deletes=[])))
        words = S.DECISION_WORDS["delete_unmanaged_formats"][1]
        self.assertIn("Off or on", words)


def self_row(score, name="x265 (HD)", specs=X265):
    kind, conds, _more = T.cf_conditions({"specifications": specs}, "radarr")
    return {"name": name, "profiles": [["HD", score]], "kind": kind, "conds": conds}


class PackOnly(CH.Base):
    """U6-04: the rank pages when the only libraries this tool ranks are Managed (anime) or (4K)"""
    def only(self, **inst):
        c = self.live_cfg()
        for n, i in c["instances"].items():
            if isinstance(i, dict) and i.get("mode"):
                i.update(mode="protect")
                i.pop("pack", None)
        for n, up in inst.items():
            c["instances"][n].update(up)
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)

    def pages(self):
        packs = S.pack_ladders(self.svc)
        none = {"library": None, "libraries": [], "edits": []}
        return packs, (S.render_ladder(dict(none, packs=packs)),
                       S.render_styles(dict(none, packs=packs)),
                       S.render_preferences(dict(self.svc.preferences_view(None), packs=packs)))

    def test_anime_says_its_type_and_lists_its_scores(self):
        self.only(sonarr={"mode": "addon", "pack": "anime"})
        packs, pages = self.pages()
        self.assertEqual([(p["library"], p["kind"]) for p in packs], [("sonarr", "anime")])
        rows = {r[0]: r[1] for r in packs[0]["rows"]}
        self.assertEqual(rows["Anime BD Tier 01"], 1400)
        self.assertEqual([r[1] for r in packs[0]["rows"]], sorted(rows.values(), reverse=True))
        for h in pages:
            self.assertNotIn("Make one Managed", h)
            self.assertNotIn("No Managed library yet", h)
            self.assertIn("<b>sonarr</b> is Managed (anime)", h)
            self.assertRegex(h, r">Anime Web Tier 06<.*?>100<")

    def test_4k(self):
        self.only(**{"radarr-4k": {"mode": "addon", "pack": "uhd"}})
        packs, pages = self.pages()
        self.assertEqual([p["library"] for p in packs], ["radarr-4k"])
        for h in pages:
            self.assertNotIn("Make one Managed", h)
            self.assertIn("<b>radarr-4k</b> is Managed (4K)", h)
            self.assertIn("UHD Bluray Tier 01", h)

    def test_none_at_all_still_says_make_one_managed(self):
        self.only()
        packs, pages = self.pages()
        self.assertEqual(packs, [])
        for h in pages:
            self.assertIn("No Managed library yet", h)
            self.assertIn("Make one Managed on", h)


class SlotNames(unittest.TestCase):
    """D-02: every place the Ladder offers sorts where its words say"""
    def check(self, L):
        by = {}
        for lv in L["levels"]:
            by[lv["name"]] = lv
        for _t, words, sc in S.organizer_places(L):
            m = re.match(r"between (.+) and (.+)\Z", words)
            if m and m.group(1) in by and m.group(2) in by:
                self.assertGreater(by[m.group(1)]["lo"], sc, words)
                self.assertLess(by[m.group(2)]["hi"], sc, words)
                continue
            m = re.match(r"(just above|just below|level with) (.+?)(: its releases don't replace it)?\Z", words)
            if not m:
                self.assertTrue(words.startswith("at the upgrade until score"), words)
                continue
            lv = by[m.group(2)]
            if m.group(1) == "just above":
                self.assertLess(lv["hi"], sc, words)
            elif m.group(1) == "just below":
                self.assertGreater(lv["lo"], sc, words)
            else:
                self.assertTrue(lv["lo"] <= sc <= lv["hi"], words)
            if m.group(3):
                self.assertLess(lv["hi"] - sc, L["gap"], words)

    def test_the_default_ladders(self):
        m = T.Model(config_path=I.CONFIG)
        for n in ("radarr", "sonarr"):
            self.check(S.legacy_ladder(m, n))
        words = [w for _t, w, _s in S.organizer_places(S.legacy_ladder(m, "radarr"))]
        self.assertIn("just below x264 Tier 3: its releases don't replace it", words)
        self.assertIn("level with x264 Tier 3: its releases don't replace it", words)

    def test_ranks_one_step_apart(self):
        L = {"cutoff": 3700, "gap": 100, "levels": [
            {"keys": [k], "name": n, "hi": s, "lo": s} for k, n, s in (
                ("a", "A", 3400), ("b", "B", 3300), ("c", "C", 3200), ("d", "D", 1000))]}
        self.check(L)
        self.assertIn("level with B: its releases don't replace it", [w for _t, w, _s in S.organizer_places(L)])

    def test_the_staged_line_is_true_for_the_x264_tiers(self):
        d = S.tiers_data()
        self.assertNotIn("just above", S.legacy_place_words(d, "above:t3"))
        self.assertIn("x264 Tier 3 doesn't replace it", S.legacy_place_words(d, "above:t3"))
        self.assertIn("x264 Tier 1 replaces it", S.legacy_place_words(d, "below:t1"))
        self.assertIn("ranks just above", S.legacy_place_words(d, "above:mid"))


if __name__ == "__main__":
    unittest.main()
