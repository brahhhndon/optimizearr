"""1.1.1: Efficient would refuse its own file. The Efficient copy scores some formats at -10000 (AI upscale,
extra-language dual audio); a title in Efficient whose file carries one scores far under the minimum on its own file,
and while monitored the arr's RSS replaces it. The audit lists such titles (efficient-refuse.json, only reads); To fix
shows the ones in Efficient, listed or staged for it (and the ones watch history suggests for it, uncounted) with the
existing Stage: Keep this copy; the title page and Changes say so in amber with Stage Keep instead; the plan names
them. Nothing here writes to an app. Offline.
Run: python3 -m unittest tests.test_efficient_refuse -v"""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_radarr_variants as RVar  # noqa: E402

AI = "AI upscale"
DUAL = "Dual audio (extra language)"


class Arrtool(RVar.RadarrVariants):
    """the fixture's Radarr with Keep and Efficient on; Barbershop (3) in Efficient with an AI upscale file"""

    def setUp(self):
        super().setUp()
        self.R = T.Builder(self.model, "radarr").build()
        self.eid = self.add_profile(4, RVar.EFF, cutoffFormatScore=2200)
        self.kid = self.add_profile(3, RVar.KEEP, upgradeAllowed=False)
        orig = self.radarr._scored_file
        self.radarr._scored_file = lambda f: f if "customFormats" in f else orig(f)
        self.compact = self.R["tier_cf"]["compact"]

    def upscale(self, mid, score=2200, formats=(AI,)):
        f = next(f for f in self.radarr.files if f["movieId"] == mid)
        f.update(customFormatScore=score, customFormats=[{"name": n} for n in (self.compact,) + tuple(formats)],
                 releaseGroup="Edge2020", relativePath=f"Movie {mid} (2000) [x265 Edge2020].mkv")
        return f

    def run_it(self):
        cli = self.radarr
        return T.efficient_refusals(self.model, "radarr", cli, "radarr", self.R, cli.get("/movie"),
                                    cli.get("/qualityprofile"))

    def test_refused_formats_come_from_the_scores(self):
        ref = T.efficient_refused_formats(self.model, "radarr", self.R)
        self.assertEqual(set(ref), {AI, DUAL})
        self.assertTrue(all(e <= T.EFFICIENT_REFUSE_AT < b for b, e in ref.values()))
        # no Efficient copy: nothing to refuse
        self.assertEqual(T.efficient_refused_formats(self.model, "radarr", dict(self.R, variants=["Lossless"])), {})

    def test_rows_scores_and_keep_left_out(self):
        self.put_in(RVar.BARB, self.eid)
        self.upscale(RVar.BARB, score=-7800)                     # scored by the live Efficient profile already
        self.put_in(RVar.HACK, self.kid)
        self.upscale(RVar.HACK)                                  # in Keep: settled, never a row
        self.upscale(RVar.FAST)                                  # on Standard: a row, the page decides
        res = self.run_it()
        rows = {r["item"]: r for r in res["rows"]}
        self.assertEqual(set(rows), {RVar.BARB, RVar.FAST})
        self.assertEqual(res["rows"][0]["item"], RVar.BARB)     # in Efficient first
        self.assertEqual(res["in_efficient"], 1)
        b = rows[RVar.BARB]
        self.assertEqual((b["variant"], b["formats"], b["tmdbId"]), ("Efficient", [AI], RVar.TMDB[RVar.BARB]))
        # each format Efficient changes moves from the live profile's score (this copy still scores compact 600)
        base_ai, base_c = self.R["scores"][AI], self.R["scores"][self.compact]
        prof = next(p for p in self.radarr.profiles if p["id"] == self.eid)
        live_ai = next(fi["score"] for fi in prof["formatItems"] if fi["name"] == AI)
        live_c = next(fi["score"] for fi in prof["formatItems"] if fi["name"] == self.compact)
        self.assertEqual(b["efficient"], -7800 + (-10000 - live_ai) + (2200 - live_c))
        self.assertEqual(b["standard"], -7800 + (base_ai - live_ai) + (base_c - live_c))
        f = rows[RVar.FAST]
        self.assertEqual((f["variant"], f["now"]), ("Standard", 2200))
        base = next(p for p in self.radarr.profiles if p["id"] == 1)
        base_ai = next(fi["score"] for fi in base["formatItems"] if fi["name"] == AI)
        base_c = next(fi["score"] for fi in base["formatItems"] if fi["name"] == self.compact)
        self.assertEqual(f["efficient"], 2200 + (-10000 - base_ai) + (2200 - base_c))
        self.assertEqual(self.radarr.writes, [])

    def test_the_audit_writes_it(self):
        self.put_in(RVar.BARB, self.eid)
        self.upscale(RVar.BARB)
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        self.assertIn("Efficient would refuse its own file: 1 title(s)", out)
        with open(os.path.join(self.model.state_dir, T.EFFICIENT_REFUSE_FILE)) as fh:
            d = json.load(fh)
        self.assertEqual([r["item"] for r in d["instances"]["radarr"]["rows"]], [RVar.BARB])
        self.assertNotIn("sonarr", {n for n, v in d["instances"].items() if v.get("rows")})
        self.assertEqual(T.efficient_refuse_rows(self.model, "radarr")[RVar.BARB]["formats"], [AI])

    def test_plan_names_a_move_into_efficient(self):
        os.makedirs(self.model.state_dir, exist_ok=True)
        with open(os.path.join(self.model.state_dir, T.EFFICIENT_REFUSE_FILE), "w") as fh:
            json.dump({"instances": {"radarr": {"app": "radarr", "rows": [
                {"item": RVar.BARB, "title": "Barbershop", "formats": [AI], "now": 2200, "efficient": -7800}]}}}, fh)
        self.set_overlay({"Efficient": [self.entry(RVar.BARB)]})
        _, ops, to, out = self.radarr_plan()
        self.assertEqual(to.get(RVar.BARB), RVar.EFF)            # never blocked
        self.assertIn("EFFICIENT WOULD REFUSE ITS OWN FILE: 1 title(s)", out)
        self.assertIn("'Barbershop (2002)' (AI upscale: 2200 now, -7800 on Efficient)", out)
        self.assertIn("put it in Keep instead", out)
        self.set_overlay({"Keep": [self.entry(RVar.BARB)]})
        _, _, _, out = self.radarr_plan()
        self.assertNotIn("EFFICIENT WOULD REFUSE", out)


class Page(unittest.TestCase):
    """To fix, the title page and Changes for a Radarr library with Keep and Efficient"""

    def setUp(self):
        import test_container as C
        import service as S
        import test_ui as U
        self.S, self.U = S, U
        self.base = C.ServiceBase("setUp")
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.base.cfg["instances"]["radarr"]["features"]["variants"] = ["Lossless", "Keep", "Efficient"]
        self.svc = self.base.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                      "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        sd = self.svc.state_dir
        os.makedirs(sd, exist_ok=True)
        snap = [{"item": i, "title": t, "year": y, "tmdbId": tm, "name": "x.mkv"}
                for i, t, y, tm in ((5, "Halloweentown", 1998, 16784), (6, "Smart House", 1999, 26229),
                                    (7, "Plain One", 2001, 7007), (8, "Watched Less", 2002, 8008))]
        import gzip
        with gzip.open(os.path.join(sd, "snapshot-files.json.gz"), "wt", encoding="utf-8") as fh:
            json.dump({"at": "2026-12-19T04:00:00", "instances": {"radarr": {"app": "radarr", "files": snap}}}, fh)

        def row(item, title, year, tmdb, variant="Standard", listed=None):
            return {"item": item, "title": title, "year": year, "tmdbId": tmdb, "profile": "1080p", "variant": variant,
                    "listed": listed, "monitored": True, "files": 1, "file": f"{title} <x265>.mkv",
                    "formats": [AI], "now": 2200, "efficient": -7800, "standard": 2200, "seasons": None}
        U.wj(os.path.join(sd, T.EFFICIENT_REFUSE_FILE), {"at": "x", "instances": {"radarr": {
            "app": "radarr", "refused": {AI: [-2000, -10000]}, "count": 4, "in_efficient": 1, "rows": [
                row(5, "Halloweentown", 1998, 16784, variant="Efficient"), row(6, "Smart House", 1999, 26229),
                row(7, "Plain One", 2001, 7007), row(8, "Watched Less", 2002, 8008)]}}})
        U.wj(os.path.join(sd, "watch-audit.json"), {"at": "x", "rows": [
            {"kind": "efficient", "instance": "radarr", "id": 8, "title": "Watched Less", "year": 2002, "gb": 9,
             "gbh": 5, "gb_reclaimable": 6}]})

    def rows(self):
        return {i["what"]: i for i in self.svc.fix_items() if i["area"] == "effrefuse"}

    def test_to_fix_rows_and_their_keep_buttons(self):
        rows = self.rows()
        self.assertEqual(sorted(rows), ["Halloweentown (1998)", "Watched Less (2002)"])
        self.assertIn("It is in Efficient. Its file carries AI upscale, which Efficient refuses: it scores -7,800 "
                      "there, 2,200 on Standard.", rows["Halloweentown (1998)"]["detail"])
        self.assertIn("RSS", rows["Halloweentown (1998)"]["fix"])
        self.assertTrue(rows["Watched Less (2002)"].get("info"))           # suggested: shown, not counted
        self.assertFalse(rows["Halloweentown (1998)"].get("info"))
        # staged for Efficient on Changes: listed too
        self.svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Efficient", "item": "6"})
        rows = self.rows()
        self.assertIn("Smart House (1999)", rows)
        self.assertIn("staged for Efficient", rows["Smart House (1999)"]["detail"])
        # staged for Keep instead: gone (the Stage Keep instead replaces the Efficient edit)
        self.svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Keep", "item": "6"})
        self.assertNotIn("Smart House (1999)", self.rows())
        ov = self.svc.overlay_choices()
        html = self.S.render_fix(self.svc.fix_items(), area="effrefuse", ov=ov)
        self.assertIn("Efficient would refuse its own file", html)
        self.assertIn("Stage: Keep this copy", html)
        self.assertIn("Stage selected: Keep this copy", html)
        self.assertNotIn("Stage selected: Efficient", html)
        self.assertNotIn("Halloweentown <x265>", html)
        self.assertIn("Halloweentown &lt;x265&gt;", html)
        self.assertEqual(self.base.runner.calls, [])

    def test_title_page_and_changes_warn_with_stage_keep_instead(self):
        S = self.S
        r = self.svc.efficient_refusal("radarr", 6)
        self.assertEqual(r["title"], "Smart House")
        self.assertEqual(self.svc.efficient_refusal("radarr", idv=26229)["item"], 6)
        ov = self.svc.overlay_choices()
        res = {"instance": "radarr", "app": "radarr", "id": 6, "title": "Smart House", "year": 1999,
               "monitored": True, "status": "released", "profile": "1080p", "variant": "Standard", "tmdbId": 26229,
               "files": [], "files_total": 1, "size": 1e9}
        html = S.render_title(res, {"effrefuse": r}, [], {"radarr": {"app": "radarr", "mode": "tiered"}}, ov)
        self.assertIn("Before you stage Efficient: Its file carries AI upscale", html)
        self.assertIn("Stage Keep instead", html)
        html = S.render_title(res, {"effrefuse": r, "overlay": {"live": ["Keep"]}}, [],
                              {"radarr": {"app": "radarr", "mode": "tiered"}}, ov)
        self.assertNotIn("Stage Keep instead", html)                         # Keep already in effect
        self.assertEqual(S.effrefuse_title_html(None, ov, "radarr", 6, "x", 1999, "/title?lib=radarr&id=6"), "")
        # Changes: the staged Efficient row says so, and the staging itself went through
        self.svc.stage({"kind": "overlay", "instance": "radarr", "variant": "Efficient", "item": "6"})
        od = self.svc.overlay_diff()
        self.assertEqual(od[0]["to"], "Efficient")
        self.assertEqual(od[0]["effrefuse"]["item"], 6)
        cs = self.svc.changes_status()
        html = S.render_changes(cs, self.svc.change_choices())
        self.assertIn("Stage Keep instead", html)
        self.assertIn("class=warn>Its file carries AI upscale", html)

    def test_the_stage_result_says_so(self):
        srv = self.U.Server(self.svc)
        try:
            code, _ = srv.post("/changes/overlay", {"instance": "radarr", "variant": "Efficient", "item": "6"})
            self.assertEqual(code, 303)
        finally:
            srv.close()
        self.assertEqual(sorted(self.svc.pending_files()), ["overlay.json"])          # staged, never blocked
        self.assertTrue(any("Careful: Its file carries AI upscale" in str(v) for v in self.svc.flash.values()))


if __name__ == "__main__":
    unittest.main()
