"""Adversarial tests. Each test is one failure mode: overlay drift, duplicate titles, hand edits between plan and apply,
an API error mid-apply followed by restore, foreign-original queue items, same-group repacks, slightly larger x264,
TV sweep over still-mis-scored x265, rename batches that never advance, corrupt config, and unknown formats.
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import argparse, contextlib, copy, io, json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402

KEEP = "1080p" + T.SEP + "Keep"


def load(path):
    with open(path) as fh:
        return json.load(fh)

EFF = "1080p" + T.SEP + "Efficient"


class Base(unittest.TestCase):
    setUp = I.Integration.setUp
    tearDown = I.Integration.tearDown
    run_cmd = I.Integration.run_cmd

    def sonarr_name(self):
        return "sonarr"

    def radarr_name(self):
        return "radarr"

    def add_keep_profile(self):
        p = copy.deepcopy(self.sonarr.profiles[0])
        p.update(id=3, name=KEEP, upgradeAllowed=False)
        self.sonarr.profiles.append(p)

    def plan(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        path = out.split("plan file: ")[1].split()[0]
        with open(path) as fh:
            return path, json.load(fh), out


class OverlayOnlyAdds(Base):
    """1.1.1: one title staged into a variant list (the page's Keep/Efficient button) must not move every other title
    the arr holds in Keep or Efficient back to Standard"""

    def moves(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        with open(out.split("plan file: ")[1].split()[0]) as fh:
            return json.load(fh)["instances"][self.sonarr_name()]["ops"]["moves"], out

    def test_titles_held_in_the_arr_stay_when_one_title_is_added(self):
        self.add_keep_profile()
        eff_id = next(p["id"] for p in self.sonarr.profiles if p["name"] == EFF)
        extra = [{"id": 100 + i, "title": f"Held Show {i}", "year": 2000 + i, "qualityProfileId": pid,
                  "monitored": True, "runtime": 30} for i, pid in enumerate([3, 3, eff_id, eff_id])]
        self.sonarr.items += extra
        moves, out = self.moves()
        held = {s["id"] for s in extra}
        self.assertFalse([m for m in moves if m["id"] in held], moves)
        self.assertFalse([m for m in moves if m["from"] in (KEEP, EFF) and m["to"] == "1080p"], moves)
        self.assertIn("your Keep and Efficient lists only add titles", out)
        # an added title still moves in
        self.assertTrue(any(m["title"] == "Example Sitcom (1999)" and m["to"] == EFF for m in moves), moves)

    def test_standard_list_is_the_way_out(self):
        silo = next(s for s in self.sonarr.items if s["title"] == "Silo")
        ov = load(self.overlay)
        ov["instances"]["sonarr"]["variants"]["Standard"] = [{"title": "Silo", "year": silo.get("year")}]
        I.wjson(self.overlay, ov)
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        moves, _ = self.moves()
        self.assertTrue(any(m["id"] == silo["id"] and m["to"] == "1080p" for m in moves), moves)


class OverlayFailClosed(Base):
    def test_renamed_live_title_does_not_leave_keep(self):
        # Example Keep Show sits in Keep; Sonarr's metadata refresh renamed it, so the overlay entry no longer resolves
        self.add_keep_profile()
        top = next(s for s in self.sonarr.items if s["title"] == "Example Keep Show")
        top.update(qualityProfileId=3, title="Example Keep Show (UK)")
        _, plan, out = self.plan()
        moves = plan["instances"][self.sonarr_name()]["ops"]["moves"]
        self.assertFalse([m for m in moves if m["id"] == top["id"]], moves)
        self.assertIn("OUTBOUND MOVES SUPPRESSED", out)
        # moves INTO a variant still happen (Example Sitcom -> Efficient)
        self.assertTrue(any(m["title"] == "Example Sitcom (1999)" and m["to"] == EFF for m in moves))

    def test_missing_overlay_block_is_not_a_mass_move(self):
        # overlay file exists but has no block for this instance (e.g. the instance folder was renamed)
        I.wjson(self.overlay, {"schema": 1, "instances": {}})
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        _, plan, out = self.plan()
        moves = plan["instances"][self.sonarr_name()]["ops"]["moves"]
        self.assertFalse([m for m in moves if m["from"] in (KEEP, EFF)], moves)   # Silo stays in Efficient
        self.assertIn("stay in the Keep/Efficient profile Sonarr has them in", out)

    def test_duplicate_titles_resolve_by_year(self):
        self.sonarr.items += [
            {"id": 7, "title": "The Office", "year": 2001, "qualityProfileId": 1, "monitored": True, "runtime": 30},
            {"id": 8, "title": "The Office", "year": 2005, "qualityProfileId": 1, "monitored": True, "runtime": 22}]
        ov = load(self.overlay)
        ov["instances"][self.sonarr_name()]["variants"]["Keep"].append({"title": "The Office", "year": 2005,
                                                                       "tvdbId": None})
        I.wjson(self.overlay, ov)
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        _, plan, _ = self.plan()
        to = {m["id"]: m["to"] for m in plan["instances"][self.sonarr_name()]["ops"]["moves"]}
        self.assertEqual(to.get(8), KEEP)
        self.assertNotIn(7, to)

    def test_ambiguous_title_without_year_is_unresolved_not_guessed(self):
        self.sonarr.items += [
            {"id": 7, "title": "The Office", "year": 2001, "qualityProfileId": 1, "monitored": True, "runtime": 30},
            {"id": 8, "title": "The Office", "year": 2005, "qualityProfileId": 1, "monitored": True, "runtime": 22}]
        ov = load(self.overlay)
        ov["instances"][self.sonarr_name()]["variants"]["Keep"].append({"title": "The Office", "year": 1999,
                                                                       "tvdbId": None})
        I.wjson(self.overlay, ov)
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")
        _, plan, out = self.plan()
        ids = {m["id"] for m in plan["instances"][self.sonarr_name()]["ops"]["moves"]}
        self.assertFalse(ids & {7, 8})
        self.assertIn("overlay titles not found live", out)


    def with_entries(self, **lists):
        I.wjson(self.overlay, {"schema": 1, "instances": {self.sonarr_name(): {"variants": lists}}})
        self.model = T.Model(config_path=I.CONFIG, overlay_path=self.overlay)
        self.model.state_dir = os.path.join(self.tmp, "state")

    def test_an_old_entry_never_takes_another_title_of_the_same_name(self):
        """the library's Silo is from 2023; an entry for another Silo (its year, or an id that is gone) is not it"""
        silo = next(s for s in self.sonarr.items if s["title"] == "Silo")
        silo["tvdbId"] = 5
        for lst in ("Keep", "Standard"):
            for e in ({"title": "Silo", "year": 1989}, {"title": "Silo", "year": 1989, "tvdbId": 77},
                      {"title": "Silo", "year": 2023, "tvdbId": 77}, {"title": "Silo", "tvdbId": 77}):
                with self.subTest(lst=lst, e=e):
                    self.with_entries(**{lst: [e]})
                    _, plan, out = self.plan()
                    moves = plan["instances"][self.sonarr_name()]["ops"]["moves"]
                    self.assertFalse([m for m in moves if m["id"] == silo["id"]], moves)
                    self.assertIn("overlay titles not found live", out)
                    self.run_cmd(T.cmd_overlay_pin, apply=True)
                    kept = load(self.overlay)["instances"][self.sonarr_name()]["variants"][lst][0]
                    self.assertEqual(kept.get("tvdbId"), e.get("tvdbId"))          # overlay-pin finds it the same way

    def test_a_year_one_off_and_no_year_still_find_the_title(self):
        silo = next(s for s in self.sonarr.items if s["title"] == "Silo")
        for e in ({"title": "Silo", "year": 2022}, {"title": "silo"}, {"title": "Silo", "year": 1989, "tvdbId": 5}):
            silo["tvdbId"] = 5
            with self.subTest(e=e):
                self.with_entries(Keep=[e])
                _, plan, _ = self.plan()
                got = [m for m in plan["instances"][self.sonarr_name()]["ops"]["moves"] if m["id"] == silo["id"]]
                self.assertEqual([(m["title"], m["to"]) for m in got], [("Silo (2023)", KEEP)])

    def test_an_entry_nothing_can_be_looked_up_by_is_named(self):
        for bad in (["Silo"], [{"year": 2023}], [{"title": 5}], {"title": "Silo"}):
            with self.subTest(bad=bad):
                self.with_entries(Keep=bad)
                for fn in (T.cmd_plan, T.cmd_overlay_pin):
                    with self.assertRaisesRegex(T.Abort, "overlay.json: sonarr's Keep"):
                        self.run_cmd(fn, apply=False)
        self.with_entries(Keep=[{"tvdbId": 99}])               # an id alone is an entry; this one isn't in the library
        self.assertIn("'tvdbId 99'", self.plan()[2])


class ApplyRobustness(Base):
    def test_moves_skip_titles_moved_by_hand_after_plan(self):
        manual = copy.deepcopy(self.radarr.profiles[0])
        manual.update(id=9, name="Manual")
        for fi in manual["formatItems"]:
            fi["score"] = 0
        self.radarr.profiles.append(manual)
        path, plan, _ = self.plan()
        self.assertTrue(any(m["title"] == "Hacksaw Ridge (2016)" for m in plan["instances"][self.radarr_name()]["ops"]["moves"]))
        next(m for m in self.radarr.items if m["title"] == "Hacksaw Ridge")["qualityProfileId"] = 9   # by hand
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(next(m for m in self.radarr.items if m["title"] == "Hacksaw Ridge")["qualityProfileId"], 9, out)
        self.assertIn("no longer in the profile the plan saw", out)

    def test_http_500_mid_apply_then_restore_returns_to_backup(self):
        # radarr applies fully, then sonarr fails on its first profile write (after a CF update and a profile create)
        def snap(mem):
            return {"cfs": {c["name"]: T.norm(c) for c in mem.cfs},
                    "scores": {p["name"]: {fi["name"]: fi["score"] for fi in p["formatItems"]} for p in mem.profiles},
                    "map": {s["id"]: s["qualityProfileId"] for s in mem.items},
                    "qd": copy.deepcopy(mem.qdefs), "mm": copy.deepcopy(mem.mm)}
        before = {"radarr": snap(self.radarr), "sonarr": snap(self.sonarr)}
        orig_put = self.sonarr.put

        def flaky_put(path, body):
            if path.startswith("/qualityprofile/"):
                raise RuntimeError(f"PUT {path}: HTTP 500 Internal Server Error")
            return orig_put(path, body)
        self.sonarr.put = flaky_put
        path, plan, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 1, out)
        self.assertIn("STOPPED on", out)
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "applied.json")))
        self.assertFalse(os.path.exists(os.path.join(self.model.state_dir, "verified.json")))
        bdir = out.split("restore with: python3 arrtool.py restore ")[1].split()[0]
        self.sonarr.put = orig_put
        with mock.patch.object(T, "restore_instance", side_effect=RuntimeError("HTTP 500")):      # 1.1.9: names the rest
            rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 1)
        self.assertIn("radarr: RESTORE STOPPED: HTTP 500", out)
        self.assertIn(f"{T.APPLY_STOPPED_AT} done: none; part way: radarr; not touched: sonarr", out)
        rc, out = self.run_cmd(T.cmd_restore, dir=bdir, apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        self.assertIn("customformat", load(os.path.join(bdir, "radarr.json")))
        import glob
        self.assertTrue(glob.glob(os.path.join(self.model.state_dir, "pre-restore-*")), "restore snapshots first")
        for n, mem in (("radarr", self.radarr), ("sonarr", self.sonarr)):
            b, a = before[n], snap(mem)
            self.assertEqual(a["cfs"], b["cfs"], n)
            for pn, sc in b["scores"].items():
                self.assertEqual(a["scores"][pn], sc, f"{n} {pn}")
            self.assertEqual(a["map"], b["map"], n)
            self.assertEqual(a["qd"], b["qd"], n)
            self.assertEqual(a["mm"], b["mm"], n)

    def test_a_stop_signal_mid_apply_says_part_way_and_how_to_go_back(self):
        path, _, _ = self.plan()
        put, n = self.radarr.put, []

        def stop(p, body):
            n.append(p)
            if len(n) == 3:
                raise T.Terminated("SIGTERM")
            return put(p, body)
        self.radarr.put = stop
        with self.assertRaises(T.Terminated):
            self.run_cmd(T.cmd_apply, planfile=path)
        bdir = next(d for d in os.listdir(self.model.state_dir) if d.startswith("pre-apply-"))
        with open(os.path.join(self.model.state_dir, bdir, "apply.log")) as fh:
            log = fh.read()
        for words in (log, T.PART_WAY["words"]):               # the log, and what the command ends with
            self.assertIn("part-way", words)
            self.assertIn(f"{bdir} --apply --understood", words)
        self.radarr.put = put

        def stop_delete(p):
            raise T.Terminated("SIGTERM")
        self.radarr.put, self.radarr.delete = lambda p, b: stop_delete(p), stop_delete
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(T.Terminated):
            T.cmd_restore(self.model, type("A", (), {"dir": os.path.join(self.model.state_dir, bdir), "apply": True,
                                                     "understood": True, "only": None})())
        self.assertIn("RESTORE STOPPED", buf.getvalue())
        self.assertIn("part-way through the restore", T.PART_WAY["words"])

    def test_the_process_ends_with_those_words(self):
        # the line the page reads: what the stopped command said of itself, not that all is saved
        def stopped(model, a):
            T.PART_WAY["words"] = "part-way through the apply: plan and apply again"
            raise T.Terminated("SIGTERM")

        def ends(cmd):
            err = io.StringIO()
            with mock.patch.dict(T.PART_WAY, words=""), mock.patch.object(T, "Model", lambda *a, **k: self.model), \
                    mock.patch.object(T, "cmd_plan", cmd), contextlib.redirect_stderr(err):
                self.assertEqual(T.main(["plan"]), 143)
            return err.getvalue()
        self.assertIn("STOP: ended by SIGTERM part-way through the apply: plan and apply again", ends(stopped))
        self.assertIn("(what was done so far is saved)", ends(mock.Mock(side_effect=T.Terminated("SIGTERM"))))

    def test_report_only_refuses_before_anything_is_touched(self):
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        self.assertEqual(self.run_cmd(T.cmd_verify)[0], 0)
        bdir = next(os.path.join(self.model.state_dir, d) for d in os.listdir(self.model.state_dir)
                    if d.startswith("pre-apply-"))
        self.radarr.profiles[0]["cutoffFormatScore"] = 1
        path, _, _ = self.plan()
        before = sorted(os.listdir(self.model.state_dir))
        T.REPORT_ONLY["on"] = True
        for fn, kw in ((T.cmd_apply, {"planfile": path}), (T.cmd_restore, {"dir": bdir, "apply": True,
                                                                           "understood": True})):
            with self.assertRaisesRegex(T.Abort, "BLOCKED"):
                self.run_cmd(fn, **kw)
        self.assertEqual(sorted(os.listdir(self.model.state_dir)), before)      # verified.json kept, no new backup
        self.assertIn("verified.json", before)
        self.assertEqual(self.run_cmd(T.cmd_restore, dir=bdir, apply=False)[0], 0)       # the dry run only reads

    def test_verify_picks_a_title_no_format_looks_for(self):
        self.sonarr.items.insert(0, {"id": 50, "title": "Peacock", "year": 2001, "qualityProfileId": 1,
                                     "monitored": True, "runtime": 30})
        path, _, _ = self.plan()
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)
        self.assertIn("sonarr (test title: Example Keep Show)", out)

    def test_an_empty_plan_says_there_is_nothing_to_apply(self):
        path, _, out = self.plan()
        self.assertIn(" apply " + path, out)
        self.assertEqual(self.run_cmd(T.cmd_apply, planfile=path)[0], 0)
        path, _, out = self.plan()
        self.assertIn("plan file: " + path, out)
        self.assertIn("nothing to apply: every library already matches", out)
        self.assertNotIn("apply with:", out)

    def test_verify_never_tests_with_a_source_word(self):
        """G1-6: "Web of Lies" could be read as a WEB release by the app's own parser"""
        for app, items in (("sonarr", self.sonarr.items), ("radarr", self.radarr.items)):
            R = T.Builder(self.model, app).build()
            for t in ("Web of Lies", "The Web", "Remux", "BluRay Girls", "Blu Ray Nights", "HDTV Stories", "The DVD Club",
                      "Webrip"):
                self.assertIsNone(T.plain_test_title([{"title": t}], R), t)
                self.assertEqual(T.plain_test_title([{"title": t}] + items, R), T.plain_test_title(items, R), t)
            self.assertEqual(T.plain_test_title([{"title": "Charlottes Website"}], R)["title"], "Charlottes Website")
        self.assertEqual(T.language_cases("radarr", [{"title": "Web of Lies", "year": 2001,
                                                      "originalLanguage": {"name": "English"}}]), [])

    def test_injected_protected_instance_in_plan_is_refused(self):
        path, plan, _ = self.plan()
        plan["instances"]["radarr-archive"] = {"fingerprint": T.fingerprint(T.read_live(self.disney, "radarr")),
                                                     "ops": dict(plan["instances"][self.radarr_name()]["ops"],
                                                                 instance="radarr-archive")}
        I.wjson(path, plan)
        # refused before anything is read or written: the libraries listed before it are not applied either
        with self.assertRaisesRegex(T.Abort, "protected instance"):
            self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(self.disney.writes + self.radarr.writes + self.sonarr.writes, [])

    def test_unknown_unscored_format_is_listed_for_delete_scored_one_kept(self):
        # with decisions.delete_unmanaged_formats on, a hand-made format scored 0 everywhere is deleted
        self.model.c.setdefault("decisions", {})["delete_unmanaged_formats"] = {"enabled": True}
        for name, score in (("My unscored CF", 0), ("My scored CF", 77)):
            cid = self.radarr.nid()
            self.radarr.cfs.append({"id": cid, "name": name, "includeCustomFormatWhenRenaming": False,
                                    "specifications": [T.spec("x", "ReleaseTitleSpecification", r"\bzzz\b")]})
            for p in self.radarr.profiles:
                p["formatItems"].append({"format": cid, "name": name, "score": score})
        _, plan, _ = self.plan()
        ops = plan["instances"][self.radarr_name()]["ops"]
        self.assertIn("My unscored CF", {c["name"] for c in ops["cf_delete"]})
        self.assertNotIn("My scored CF", {c["name"] for c in ops["cf_delete"]})
        for p in ops["profile_update"]:
            self.assertFalse([c for c in p["changes"] if c.startswith("My scored CF")])


class QueueReview(Base):
    def _movie_queue(self, title, lang, mid=1):
        self.radarr.queue = [{"id": 1, "downloadId": "Q", "title": title, "movieId": mid, "size": 9e9,
                              "movie": {"title": "x", "qualityProfileId": 1, "runtime": 120,
                                        "originalLanguage": {"id": 0, "name": lang}}}]
        return T.queue_review(self.model, self.radarr_name(), self.radarr, "radarr")[0]["why"]

    def test_language_tag_on_foreign_original_is_wanted(self):
        why = self._movie_queue("Parasite.2019.KOR.1080p.BluRay.x264-HiFi", "Korean")
        self.assertFalse([w for w in why if "language" in w], why)

    def test_language_tag_on_english_original_is_flagged(self):
        why = self._movie_queue("Fast.Five.2011.ITA.1080p.BluRay.x264-Grp", "English")
        self.assertTrue([w for w in why if "language" in w], why)

    def test_same_group_repack_of_top_tier_x265_is_kept(self):
        self.sonarr.files = [{"id": 101, "seriesId": 3, "seasonNumber": 1, "size": 1.6e9, "releaseGroup": "Silence",
                              "mediaInfo": I.mi("x265", "EAC3", "0:50:00")}]
        self.sonarr.queue = [
            {"id": 1, "downloadId": "A", "title": "Silo (2023) S01E02 REPACK (1080p BluRay x265 10bit EAC3 5.1 Silence)",
             "seriesId": 3, "size": 1.7e9, "series": {"title": "Silo", "qualityProfileId": 1, "runtime": 50},
             "episode": {"hasFile": True, "episodeFileId": 101}},
            {"id": 2, "downloadId": "B", "title": "Silo (2023) S01E02 (1080p BluRay x265 10bit EAC3 5.1 Ghost)",
             "seriesId": 3, "size": 1.7e9, "series": {"title": "Silo", "qualityProfileId": 1, "runtime": 50},
             "episode": {"hasFile": True, "episodeFileId": 101}}]
        rows = {r["queue_id"]: r["why"] for r in T.queue_review(self.model, self.sonarr_name(), self.sonarr, "sonarr")}
        self.assertEqual(rows[1], [])                                       # Silence's own repack
        self.assertTrue(any("top-tier x265" in w for w in rows[2]))         # a same-tier sidegrade is still flagged

    def test_smallest_files_lets_a_compact_encode_replace_a_bigger_one(self):
        """1.2.5: in a library whose own scores put the compact encodes first, the queue check doesn't call one worse than the
        QxR file it replaces. The shipped order, and a release its scores put lower, are judged as before"""
        self.sonarr.files = [{"id": 101, "seriesId": 3, "seasonNumber": 1, "size": 1.6e9, "releaseGroup": "Silence",
                              "relativePath": "Silo (2023) S01E02 (1080p BluRay x265 10bit EAC3 5.1 Silence).mkv",
                              "mediaInfo": I.mi("x265", "EAC3", "0:50:00")}]
        rec = {"seriesId": 3, "size": 0.7e9, "series": {"title": "Silo", "qualityProfileId": 1, "runtime": 50},
               "episode": {"hasFile": True, "episodeFileId": 101}}
        self.sonarr.queue = [dict(rec, id=k, downloadId=str(k), title=f"Silo.S01E02.1080p.BluRay.x265-{g}")
                             for k, g in enumerate(("Vyndros", "TAoE", "Nobody"))]
        self.sonarr.queue.append(dict(rec, id=3, downloadId="3", title="Silo.S01E02.1080p.AI.Upscale.BluRay.x265-Vyndros"))

        def flagged():
            return [any("top-tier x265" in w for w in r["why"])
                    for r in T.queue_review(self.model, self.sonarr_name(), self.sonarr, "sonarr")]
        self.assertEqual(flagged(), [True] * 4)
        with open(os.path.join(os.path.dirname(HERE), "config", "examples", "smallest-files.json"), encoding="utf-8") as fh:
            ex = json.load(fh)["instances"]["sonarr"]
        self.model.c["instances"]["sonarr"].update({k: ex[k] for k in ("score_overrides", "large264", "thresholds")})
        self.assertEqual(flagged(), [False, True, True, True])       # an AI upscale scores 2,000 less: no better than the file
        self.model.c["instances"]["sonarr"]["thresholds"] = dict(ex["thresholds"], minUpgradeFormatScore=2500)
        self.assertEqual(flagged(), [True] * 4)                      # under the minimum upgrade step nothing replaces it

    def test_a_score_for_a_rank_the_app_does_not_have_saves_no_download(self):
        """1.2.5: MeGusta has no rank in Radarr, so a score of the owner's for it gives a release nothing there"""
        m = self.radarr.items[0]
        self.radarr.files = [{"id": 901, "movieId": m["id"], "size": 5e9, "releaseGroup": "Silence",
                              "relativePath": "Film (2019) (1080p BluRay x265 Silence).mkv", "mediaInfo": I.mi("x265", "EAC3", "1:40:00")}]
        self.radarr.queue = [{"id": 1, "downloadId": "A", "title": "Film.2019.1080p.BluRay.x265-MeGusta", "movieId": m["id"],
                              "size": 1.2e9, "movie": dict(m, movieFile=self.radarr.files[0])}]
        self.model.c["instances"][self.radarr_name()]["score_overrides"] = {"megusta": 4000}
        why = T.queue_review(self.model, self.radarr_name(), self.radarr, "radarr")[0]["why"]
        self.assertTrue(any("top-tier x265" in w for w in why), why)

    def test_larger_x264_is_an_upgrade_same_size_is_not(self):
        self.sonarr.files = [{"id": 102, "seriesId": 1, "seasonNumber": 1, "size": 2.0e9, "releaseGroup": "NTb",
                              "mediaInfo": I.mi("x264", "EAC3", "1:00:00")}]
        def q(size):
            self.sonarr.queue = [{"id": 1, "downloadId": "A", "title": "Example.Keep.Show.S01E01.1080p.WEB.H264-FLUX",
                                  "seriesId": 1, "size": size,
                                  "series": {"title": "Example Keep Show", "qualityProfileId": 1, "runtime": 60},
                                  "episode": {"hasFile": True, "episodeFileId": 102}}]
            return T.queue_review(self.model, self.sonarr_name(), self.sonarr, "sonarr")[0]["why"]
        self.assertEqual([w for w in q(2.3e9) if "x264" in w], [])         # +15 %: an upgrade (your rule)
        self.assertTrue([w for w in q(2.0e9) if "same-size" in w])          # same size: not worth it


class SweepSafety(Base):
    def test_tv_sweep_skips_seasons_with_misscored_top_tier_x265(self):
        x265_cf = [{"name": "x264 Bluray source"}]                          # what a codec-less name scores today
        self.sonarr.files = [
            {"id": 301, "seriesId": 3, "seasonNumber": 1, "size": 0.9e9, "releaseGroup": "FLUX",
             "mediaInfo": I.mi("x264", "EAC3", "0:50:00")},
            {"id": 302, "seriesId": 3, "seasonNumber": 1, "size": 1.6e9, "releaseGroup": "Silence",
             "customFormats": x265_cf, "mediaInfo": I.mi("x265", "EAC3", "0:50:00")},
            {"id": 303, "seriesId": 2, "seasonNumber": 1, "size": 0.3e9, "releaseGroup": "NTb",
             "mediaInfo": I.mi("x264", "AAC", "0:22:00")}]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rows = T.sweep_targets(self.model, {self.sonarr_name(): (self.sonarr, "sonarr", "4")},
                                   {"skip_keep": True, "skip_specials": True})
        self.assertIn("1 season(s) skipped", out.getvalue())
        self.assertEqual([(r["title"], r["season"]) for r in rows], [("Example Sitcom", 1)])
        # once the x265 file scores in its tier again, the season is a normal target
        self.sonarr.files[1]["customFormats"] = [{"name": "x265 QxR"}]
        rows = T.sweep_targets(self.model, {self.sonarr_name(): (self.sonarr, "sonarr", "4")},
                               {"skip_keep": True, "skip_specials": True})
        self.assertIn(("Silo", 1), [(r["title"], r["season"]) for r in rows])

    def test_mover_guard_does_not_match_itself(self):
        seen = {}
        orig = T.ssh_run
        T.ssh_run = lambda model, cmd: seen.setdefault("cmd", cmd) and \
            "x 1 2 3000000000 10% /pool\nMOVER=0\nmdResyncPos=0\nGUARDS-END\n"
        try:
            # no Prowlarr to find here: discovery itself would fail, and the budget guard then waits (fail closed)
            sw = dict(self.model.c["sweep"], prowlarr_budget=False)
            self.model.c["connection"]["method"] = "ssh-discovery"
            self.assertIsNone(T.sweep_guards(self.model, {}, sw))
        finally:
            T.ssh_run = orig
        self.assertIn("[m]over", seen["cmd"])      # plain 'mover' matches the remote bash -c running this very line


class RenameBatches(Base):
    def test_limit_moves_on_to_titles_that_still_need_renaming(self):
        want = T.naming_target(self.model, "sonarr", {})
        self.sonarr.naming = dict({"id": 1}, **want)
        pending = {3}

        def get(path, _orig=self.sonarr.get):
            if path.startswith("/rename"):
                sid = int(path.split("seriesId=")[1])
                return [{"episodeFileId": 900 + sid, "existingPath": "a.mkv", "newPath": "b.mkv"}] if sid in pending else []
            return _orig(path)
        self.sonarr.get = get
        os.makedirs(self.model.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.model.state_dir, "rename-plan.json"), {"order": [
            {"instance": self.sonarr_name(), "id": 1, "title": "Example Keep Show", "monitored": True},
            {"instance": self.sonarr_name(), "id": 2, "title": "Example Sitcom", "monitored": True},
            {"instance": self.sonarr_name(), "id": 3, "title": "Silo", "monitored": True}]})
        T.rename_pilot_record(self.model, self.sonarr_name(), want, {"title": "Example Keep Show", "id": 1})
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=True, limit=10, pause=0,
                               apply=True, understood=True)
        self.assertEqual(rc, 0, out)
        renames = [c for c in self.sonarr.commands if c.get("name") == "RenameFiles"]
        self.assertEqual([c["seriesId"] for c in renames], [3], out)   # the first two were already done

    def _rename_setup(self):
        want = T.naming_target(self.model, "sonarr", {})
        self.sonarr.naming = dict({"id": 1}, **want)

        def get(path, _orig=self.sonarr.get):
            if path.startswith("/rename"):
                sid = int(path.split("seriesId=")[1])
                return [{"episodeFileId": 900 + sid, "existingPath": "a.mkv", "newPath": "b.mkv"}]
            return _orig(path)
        self.sonarr.get = get
        os.makedirs(self.model.state_dir, exist_ok=True)
        I.wjson(os.path.join(self.model.state_dir, "rename-plan.json"), {"order": [
            {"instance": self.sonarr_name(), "id": 1, "title": "Example Keep Show", "monitored": True},
            {"instance": self.sonarr_name(), "id": 3, "title": "Silo", "monitored": True}]})
        return want

    def test_affected_refuses_without_a_pilot_under_this_format(self):
        want = self._rename_setup()
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=True, limit=10, pause=0, apply=True, understood=True)
        self.assertIn("pilot", str(e.exception))
        self.assertFalse([c for c in self.sonarr.commands if c.get("name") == "RenameFiles"])
        # a pilot renamed under another format doesn't count either
        T.rename_pilot_record(self.model, self.sonarr_name(), dict(want, standardEpisodeFormat="other"), {"title": "x"})
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=True, limit=10, pause=0, apply=True, understood=True)
        self.assertIn("changed since the pilot", str(e.exception))
        self.assertFalse([c for c in self.sonarr.commands if c.get("name") == "RenameFiles"])
        # a dry run still previews
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=True, limit=1, pause=0,
                               apply=False)
        self.assertEqual(rc, 0, out)

    def test_batch_needs_the_tick_box_and_a_capped_size(self):
        self._rename_setup()
        for kw in ({"limit": 25}, {"limit": 500, "understood": True}, {"limit": 1, "understood": True}):
            with self.assertRaises(T.Abort) as e, mock.patch.object(T, "connect", side_effect=AssertionError("read")):
                self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=True, pause=0, apply=True,
                             **kw)
            self.assertIn("nothing was renamed", str(e.exception), kw)
        self.assertFalse([c for c in self.sonarr.commands if c.get("name") == "RenameFiles"])
        self.assertEqual(T.rename_batch_refusal(argparse.Namespace(affected=True, apply=True, limit=0)), "")
        self.assertEqual(T.rename_batch_refusal(argparse.Namespace(affected=True, apply=False, limit=500)), "")

    def test_pilot_apply_records_the_format_and_lets_affected_run(self):
        self._rename_setup()
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=False, pilot="Silo", affected=False, limit=0, pause=0,
                               apply=True, only=[self.sonarr_name()])
        self.assertEqual(rc, 0, out)
        with open(os.path.join(self.model.state_dir, T.RENAME_PILOT)) as fh:
            rec = json.load(fh)
        self.assertEqual(rec[self.sonarr_name()]["title"], "Silo")
        rc, out = self.run_cmd(T.cmd_rename_apply, set_format=False, pilot=None, affected=True, limit=10, pause=0,
                               apply=True, understood=True)
        self.assertEqual(rc, 0, out)


class CorruptConfig(Base):
    def _bad(self, mutate, data=False):
        src = self.model.data_path if data else I.CONFIG
        obj = load(src)
        mutate(obj)
        p = os.path.join(self.tmp, "bad.json")
        I.wjson(p, obj)
        with self.assertRaises(T.Abort):
            if data:
                T.Model(data_path=p, config_path=I.CONFIG, overlay_path=self.overlay)
            else:
                T.Model(config_path=p, overlay_path=self.overlay)

    def test_decision_typo_stops(self):
        self._bad(lambda c: c["decisions"].__setitem__("require_x264_txt", {"enabled": True}))

    def test_unknown_sweep_min_tier_stops(self):
        self._bad(lambda c: c["decisions"].__setitem__("sweep_min_tier", "QxR+"))

    def test_sweep_key_typo_stops(self):
        self._bad(lambda c: c["sweep"].__setitem__("max_que", 5))

    def test_missing_ladders_stops(self):
        self._bad(lambda c: c.pop("ladders"))

    def test_data_without_regex_section_stops_cleanly(self):
        self._bad(lambda d: d.pop("regex"), data=True)

    def test_invalid_json_stops(self):
        p = os.path.join(self.tmp, "broken.json")
        with open(p, "w") as fh:
            fh.write('{"schema": 1, "instances": {')
        with self.assertRaises(T.Abort):
            T.Model(config_path=p, overlay_path=self.overlay)


class DictionaryWordGroups(unittest.TestCase):
    def test_pirates_in_a_title_is_not_the_pirates_group(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        app_name = [n for n, c in m.c["instances"].items() if c.get("app") == "sonarr" and c.get("mode") == "tiered"
                    and "midweb" in m.c["ladders"][c["ladder"]]][0]
        cfs = list(T.Builder(m, app_name).build()["cfs"].values())
        tiers = lambda t: sorted(h for h in T.evaluate(cfs, t, "sonarr") if h.startswith("x265 ") and "Bluray" not in h)
        self.assertEqual(tiers("Our Flag Means Death - S01E02 - Pirates [WEBDL-1080p][x265]-Ghost.mkv"), ["x265 QxR"])
        self.assertEqual(tiers("One Piece (2023) - S01E01 - The Pirates Are Coming [WEBDL-1080p][h265]-Silence.mkv"),
                         ["x265 QxR"])
        self.assertEqual(tiers("Show.S01E01.1080p.MAX.WEB-DL.DDP5.1.H.265-PiRaTeS"), ["x265 Tier 7 WEB (PiRaTeS, Sartre)"])
        self.assertEqual(tiers("Show - S01E01 - Pilot [WEBDL-1080p][h265]-PiRaTeS.mkv"), ["x265 Tier 7 WEB (PiRaTeS, Sartre)"])


class SweepGate(Base):
    def test_partial_verify_does_not_unlock_other_libraries(self):
        path, plan, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_verify, only=[self.radarr_name()])
        self.assertEqual(rc, 0, out)
        self.sonarr.files.append({"id": 401, "seriesId": 2, "seasonNumber": 1, "size": 0.3e9, "releaseGroup": "NTb",
                                  "mediaInfo": I.mi("x264", "AAC", "0:22:00")})
        self.sonarr.naming = dict({"id": 1}, **T.naming_target(self.model, "sonarr", {}))
        with self.assertRaises(T.Abort) as cm:
            self.run_cmd(T.cmd_sweep, apply=True, batch=None, pause=None, max_batches=1)
        self.assertIn("verify did not cover", str(cm.exception))
        self.assertFalse([c for c in self.sonarr.commands if c.get("name") == "SeasonSearch"])


if __name__ == "__main__":
    unittest.main()
