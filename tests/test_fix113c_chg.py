"""1.1.3, the third live review's Changes, Ladder and Schedule findings (CHG-1 to CHG-7, CHG-9, CHG-10): an alert is
true, counted once, gives advice that fits the library, and clears itself. Each count that got lower has a real case
beside it that still counts. Made-up names only."""
import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_changes_summary as CS  # noqa: E402
import test_demotions as TD  # noqa: E402
import test_r112_a_cache as A  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

RES = [{"name": "1080", "implementation": "ResolutionSpecification", "required": True, "negate": False,
        "fields": [{"name": "value", "value": 1080}]}]


def fmt(name="Mine 1080", score=300, prof="1080p", specs=RES, **kw):
    return dict({"name": name, "profiles": [[prof, score]], "kept": False, "kind": "other", "conds": [],
                 "specifications": specs}, **kw)


class OneVerdict(RV.Base):
    """CHG-1"""
    def room(self, *fs, lib="radarr"):
        return T.own_format_room(self.model, lib, list(fs))

    def test_an_undecided_format_past_the_room_still_warns_with_the_changes_advice(self):
        r = self.room(fmt())
        v = T.own_room_verdict(r)
        self.assertTrue(v["warn"])
        w = T.own_room_warnings("radarr", r)
        rec, _why = S.fmt_recommend(fmt())
        self.assertTrue(any(T.OWN_CHOICE_WORDS[rec] in x for x in w), w)
        self.assertTrue(any("how many isn't known" in x for x in w), w)
        self.assertEqual(T.own_room_notes("radarr", r), [])
        h = S.own_room_html(r)
        self.assertIn("p-warn", h)
        self.assertIn(S.OWN_ROOM_REC[rec], h)
        self.assertIn("isn&#x27;t known", h)

    def test_a_kept_format_is_a_quiet_note_everywhere(self):
        r = self.room(fmt(kept=True))
        self.assertLess(r["left"], 0)                       # the numbers stay: only the words are calm
        self.assertEqual(T.own_room_warnings("radarr", r), [])
        self.assertIn("your choice, nothing to do", T.own_room_notes("radarr", r)[0])
        h = S.own_room_html(r)
        self.assertNotIn("p-warn", h)
        self.assertNotIn("stop scoring", h.lower().split("<details")[0])
        self.assertIn("You keep Mine 1080 (+300)", h)

    def test_a_kept_one_beside_an_undecided_one_still_warns(self):
        r = self.room(fmt(kept=True), fmt("Other", 200))
        self.assertTrue(T.own_room_verdict(r)["warn"])
        self.assertTrue(any("'Other'" in x and "decide" in x for x in T.own_room_warnings("radarr", r)))

    def test_a_format_for_one_title_is_not_in_the_sum(self):
        r = self.room(fmt("One show", 800, few_titles=True))
        self.assertEqual((r["used"], T.own_room_verdict(r)["warn"]), (0, False))
        self.assertIn("isn&#x27;t counted" if "isn&#x27;t counted" in S.own_room_html(r) else "isn't counted",
                      S.own_room_html(r))
        both = self.room(fmt("One show", 800, few_titles=True), fmt())
        self.assertEqual(both["used"], 300)
        self.assertTrue(T.own_room_verdict(both)["warn"])

    def test_only_a_pattern_that_names_the_librarys_titles_is_for_a_few(self):
        items = [{"title": "Example Harbor"}, {"title": "Other Story"}] + [{"title": f"Tale {i}"} for i in range(30)]

        def few(v, **kw):
            return T.cf_few_titles({"specifications": [dict(T.spec("t", "ReleaseTitleSpecification", v),
                                                            **dict({"required": True}, **kw))]}, items)
        self.assertTrue(few(r"Example[ .]Harbor"))
        self.assertFalse(few(r"Example[ .]Harbor", required=False))      # another condition alone can match
        self.assertFalse(few(r"Example[ .]Harbor", negate=True))
        self.assertFalse(few(r"SOMEGROUP"))                              # names no title: could match any release
        self.assertFalse(few(r"Tale"))                                   # names many

    def test_the_configs_own_formats_past_the_room_still_fail(self):
        self.model.c["instances"]["radarr"]["custom_formats"] = [
            {"name": "Mine A", "score": 900, "specifications": [T.spec("E", "ReleaseTitleSpecification", r"\bEXO\b")]}]
        R = T.Builder(self.model, "radarr").build()
        self.assertTrue(T.tiered_score_invariants(self.model, "radarr", R))

    def test_stop_words(self):
        self.assertIn("186 files fall under", T.own_stop_words({"holds": 186}))
        self.assertIn("1 file falls under", T.own_stop_words({"holds": 1}))
        self.assertIn("no file falls", T.own_stop_words({"holds": 0}))
        self.assertIn("isn't known", T.own_stop_words({"holds": None}))


class OwnPoints(A.Base):
    """CHG-1's count and CHG-2: a format only in the arr adds its points to a file's score, as in the arr"""
    def scored(self, foreign, lib="radarr"):
        m = self.svc.load_model()
        b = T.Builder(m, lib)
        R = b.build()
        Rm, missing = T.own_scored(m, lib, R, foreign)
        return b, Rm, missing, T.ladder_file_matches(m, lib, self.files[lib], built=(b, Rm))

    def test_points_added_ranks_unchanged(self):
        b, R0, _, m0 = self.scored([])
        b, R1, missing, m1 = self.scored([fmt()])
        self.assertEqual(missing, [])
        s0, s1 = T.ladder_file_sums(b, R0, m0), T.ladder_file_sums(b, R1, m1)
        self.assertEqual([x[0] for x in s0], [x[0] for x in s1])                # the same rank for every file
        for f, x, y in zip(self.files["radarr"], s0, s1):
            self.assertEqual(y[1] - x[1], 300 if f["res"] == 1080 and f["profile"] == "1080p" else 0)

    def test_what_cant_be_counted_is_named(self):
        self.assertEqual(self.scored([fmt(specs=None)])[2], [("Mine 1080", "plan")])
        lang = [{"name": "l", "implementation": "LanguageSpecification", "fields": [{"name": "value", "value": 1}]}]
        self.assertEqual(self.scored([fmt(specs=lang)])[2], [("Mine 1080", "conditions")])
        # .NET reads a look-behind of varying length, Python doesn't: such a condition never matches here
        odd = [{"name": "l", "implementation": "ReleaseTitleSpecification",
                "fields": [{"name": "value", "value": r"(?<=^|[ .-])HULU\b"}]}]
        self.assertEqual(self.scored([fmt(specs=odd)])[2], [("Mine 1080", "conditions")])
        self.assertEqual(self.scored([fmt(zeroed=True)])[2], [])

    def test_a_live_format_python_cant_read_is_left_out_by_name(self):
        odd = [{"name": "l", "implementation": "ReleaseTitleSpecification", "negate": False, "required": True,
                "fields": [{"name": "value", "value": r"(?<=^|[ .-])HULU\b"}]}]
        cf = {"id": 1, "name": "HULU", "specifications": odd}
        got = T.own_scored_formats({"cfs": [cf]}, [{"name": "HULU", "profiles": [["1080p", 75]]}])
        self.assertEqual((got["unread"], got["formats"]), (["HULU"], []))

    def test_holds_counts_files_that_drop_under_the_line_and_only_those(self):
        b, R, _, m = self.scored([fmt()])
        stop = T.upgrades_stop_at(b, R, "1080p")
        rows = [({"Mine 1080"}, "1080p", stop + 100), ({"Mine 1080"}, "1080p", stop + 300),
                ({"Mine 1080"}, "1080p", stop - 1), (set(), "1080p", stop)]
        self.assertEqual(T.own_holds_count(b, R, rows), {"Mine 1080": 1})
        self.assertEqual(T.own_holds_count(b, R, rows, {"1080p"}), {"Mine 1080": 0})     # never upgrades
        self.assertIsNone(T.upgrades_stop_at(b, R, "1080p · Keep"))

    def test_the_ladders_line_counts_them_and_says_when_it_cant(self):
        with open(self.svc.config_path, encoding="utf-8") as fh:
            c = json.load(fh)
        c["instances"]["radarr"]["score_profiles"] = ["1080p"]
        with open(self.svc.config_path, "w", encoding="utf-8") as fh:
            json.dump(c, fh)
        with mock.patch.object(self.svc, "_plan_foreign", lambda lib: []):
            before = self.svc.organizer_view("radarr")["cutoffs"]
        big = fmt(score=9000)
        with mock.patch.object(self.svc, "_plan_foreign", lambda lib: [big]), \
                mock.patch.object(self.svc, "_organize_stamp", lambda model, t: ("other plan", t)):
            v = self.svc.organizer_view("radarr")
        self.assertLess(sum(c["below"] for c in v["cutoffs"]), sum(c["below"] for c in before))
        self.assertGreater(sum(c["below"] for c in v["cutoffs"]), 0)                  # the 4K files still count
        self.assertIn("your format Mine 1080", S.own_missing_words(["Mine 1080"]))
        with mock.patch.object(self.svc, "_plan_foreign", lambda lib: [fmt(specs=None)]), \
                mock.patch.object(self.svc, "_organize_stamp", lambda model, t: ("an older plan", t)):
            v = self.svc.organizer_view("radarr")
        self.assertEqual(v["own_missing"], [("Mine 1080", "plan")])
        self.assertEqual([c["below"] for c in v["cutoffs"]], [c["below"] for c in before])

    def test_the_estimate_counts_them(self):
        m = self.svc.load_model()
        T.write_snapshot(m, "snapshot-files.json.gz", {"radarr": {"app": "radarr", "files": self.files["radarr"]}})
        path = os.path.join(self.svc.state_dir, "p.json")

        def est(foreign):
            with open(path, "w") as fh:
                json.dump({"desired_hash": T.desired_hash(m), "instances": {"radarr": {"ops": {
                    "foreign_scored": foreign}}}}, fh)
            return T.day_one_estimate(m, self.svc.state_dir, path, use_cache=False)["instances"]["radarr"]
        a, b = est([]), est([fmt(score=9000)])
        self.assertGreater(a["lanes"]["cf_score"]["files"], 0)
        self.assertLess(b["lanes"]["cf_score"]["files"], a["lanes"]["cf_score"]["files"])
        self.assertIsInstance(b["own_holds"]["Mine 1080"], int)
        old = est([fmt(specs=None)])
        self.assertEqual((old["own_holds"], old["own_missing"]), (None, [["Mine 1080", "plan"]]))

    def test_the_estimate_counts_them_without_a_plan_of_this_config(self):
        """1.1.8 (R3-8): from the audit's own list then; a format it couldn't read is named, and an older audit says so"""
        m = self.svc.load_model()
        path = os.path.join(self.svc.state_dir, "p.json")

        def est(own, hash_="another config", foreign=()):
            T.write_snapshot(m, "snapshot-files.json.gz", {"radarr": dict(
                {"app": "radarr", "files": self.files["radarr"]}, **({"own": own} if own is not None else {}))})
            with open(path, "w") as fh:
                json.dump({"desired_hash": hash_, "instances": {"radarr": {"ops": {"foreign_scored": list(foreign)}}}}, fh)
            got = T.day_one_estimate(m, self.svc.state_dir, path, use_cache=False)
            return got["instances"]["radarr"], [x for x in got["notes"] if "your own formats" in x]
        big = {"formats": [{"name": "Mine 1080", "specifications": RES}], "scores": {"1080p": {"Mine 1080": 9000}},
               "unread": ["Odd one"]}
        want, _ = est(None, T.desired_hash(m), [fmt(score=9000)])
        got, said = est(big)
        bare, old = est(None)
        self.assertEqual(got["lanes"]["cf_score"]["files"], want["lanes"]["cf_score"]["files"])
        self.assertGreater(bare["lanes"]["cf_score"]["files"], got["lanes"]["cf_score"]["files"])
        self.assertEqual((got["own_missing"], said, len(old)), ([["Odd one", "plan"]], [], 1))
        # a plan of this config that names none wins over the audit's list
        self.assertEqual(est(big, T.desired_hash(m))[0]["lanes"], bare["lanes"])


class HeldDemotions(TD.Demotions):
    """CHG-3: the same count, digest and flag; only what is said about who may replace them"""
    def preview(self, guard="handpicked", **kw):
        row = dict({"instance": TD.RADARR, "id": self.hacksaw["id"], "season": "", "holds": [[guard, "why"]],
                    "files_n": 1, "files_names": [TD.TIGOLE_UTR + ".mkv"]}, **kw)
        with open(T.state_path(self.model, T.SWEEP_PREVIEW_FILE), "w") as fh:
            json.dump({"rows": [row]}, fh)

    def dem(self, **kw):
        self.before_the_data_change()
        self.snapshot()
        plain = self.plan()[1]["demotions"]
        self.preview(**kw)
        _, plan, out = self.plan()
        d = plan["demotions"]
        self.assertEqual((d["total"], d["needed"], d["digest"]), (1, True, plain["digest"]))
        self.assertIn("--confirm-demotions", out.split("apply with:")[1])
        return S.plan_demotions_of(plan), out

    def test_a_handpicked_file_is_named_as_held(self):
        d, out = self.dem()
        h = S.render_demotions(d)
        self.assertIn("The upgrade search leaves it alone:", h)
        self.assertIn("picked by hand", h)
        self.assertIn("RSS has no such guard", h)
        self.assertNotIn("The upgrade search and RSS may", h)
        self.assertIn("the upgrade search leaves them, RSS may still replace", out)

    def test_a_guard_that_depends_on_the_score_or_another_file_holds_nothing(self):
        for kw in ({"guard": "cutoff"}, {"files_names": ["another.mkv"]}, {"id": 99999}, {"allowed": True}):
            with self.subTest(kw=kw):
                self.preview(**kw)
                f = {"item": self.hacksaw["id"], "season": None, "file": TD.TIGOLE_UTR + ".mkv"}
                self.assertIsNone(T.demotion_hold(T.demotion_holds(self.model), TD.RADARR, f))

    def test_a_guard_that_is_off_holds_nothing(self):
        self.preview()
        self.model.c["sweep"] = dict(self.model.c.get("sweep") or {}, respect_handpicked=False)
        self.assertEqual(T.demotion_holds(self.model), {})

    def test_not_held_says_both_may_replace(self):
        d, _ = self.dem(guard="cutoff")
        self.assertIn("The upgrade search and RSS may replace them", S.render_demotions(d))

    def test_a_block_is_named_first(self):
        lab = T._demotion_label({1, 2, 3}, {1: 1800, 2: 60, 3: -10000}, {1: "x264 Tier 3", 2: "Audio", 3: "LQ"})
        self.assertEqual(lab, "LQ, blocked (-10,000)")
        self.assertEqual(S.demotion_rank_words(lab), lab)
        self.assertEqual(S.demotion_rank_words("x265 Tier 6 (AAA, BBB)"), "x265 Tier 6")

    def test_what_if_says_held_and_rss(self):
        def lead(**c):
            return S.whatif_lead({"files_at": "2026-12-01T00:00:00+00:00", "instances": {"radarr": {"counts": c}}},
                                 "Kxz", "lq")
        self.assertIn("The upgrade search leaves them alone", lead(files_down=2, files_down_held=2))
        self.assertIn("RSS may still replace them", lead(files_down=2, files_down_held=2))
        self.assertIn("The upgrade search and RSS may replace them", lead(files_down=2))
        self.assertIn("1 of them alone", lead(files_down=2, files_down_held=1))


# the inherited cases run in their own module
for _n in [n for n in dir(TD.Demotions) if n.startswith("test_")]:
    setattr(HeldDemotions, _n, None)


class Space(unittest.TestCase):
    """CHG-4"""
    def test_both_sides_and_the_difference(self):
        w = S.search_space_words([{"lanes": {"x264": CS.lane(100, 9000.0, 5000.0),
                                             "cf_score": CS.lane(50, 3000.0, -2000.0)}}])
        self.assertEqual(w, "about 3.0 TB smaller in all: about 5.0 TB smaller from x264 files, about 2.0 TB larger "
                            "from better releases for the others")
        self.assertIn("size not known", S.search_space_words([{"lanes": {
            "x264": CS.lane(100, 9000.0, 5000.0), "cf_score": CS.lane(50, 3000.0, None)}}]))
        self.assertIn("larger", S.search_space_words([{"lanes": {"cf_score": CS.lane(50, 3000.0, -2000.0)}}]))
        self.assertEqual(S.search_space_words([None, {}]), "")

    def strip(self, **cs):
        return S.apply_strip_html(cs, {"at": "x"}, {"libraries": [CS.lib("binhex-radarr")]}, CS.SIM["instances"], 0)

    def test_it_isnt_the_plans_effect_once_set_up(self):
        h = self.strip(setup_done=["binhex-radarr"], sweep_on=True)
        self.assertIn("with or without this plan", h)
        self.assertNotIn("Afterwards", h)
        self.assertNotIn("once it is on", h)
        self.assertIn("once it is on", self.strip(setup_done=["binhex-radarr"], sweep_on=False))
        self.assertIn("Afterwards", self.strip())                         # a first Apply: that is what starts it


class Settled(unittest.TestCase):
    """CHG-5"""
    def page(self, pd=CS.PD, **kw):
        cs = changes_cs(plan={"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}, plan_details=pd, simulate=CS.SIM,
                        apply_command="arrtool apply plan.json")
        return S.render_changes(dict(cs, **kw), CHOICES)

    def test_the_name_note_is_for_a_library_never_applied(self):
        self.assertIn("Its name suggests", self.page())
        self.assertIn("Its name suggests", self.page(setup_done=["binhex-radarr"]))        # another one is done
        h = self.page(setup_done=["binhex-radarr", "binhex-radarr-music"])
        self.assertNotIn("Its name suggests", h)
        self.assertNotIn("marked ⚠", h)

    def test_the_count_is_the_marks_above_it(self):
        dmo = {"needed": True, "checked": True, "total": 1, "digest": "d", "unchecked": [], "instances": {
            "binhex-radarr": {"demoted": 1, "causes": {"group moved": {"count": 1, "examples": []}}}}}
        dels = [{"instance": "binhex-radarr", "name": "Old", "why": "replaced", "scored": []}]
        for extra, n in (({}, 1), ({"demotions": dmo}, 2), ({"demotions": dmo, "deletes": dels}, 3)):
            with self.subTest(n=n):
                h = self.page(dict(CS.PD, **extra))
                m = re.search(r"<b>(\d+) things? above (?:is|are) marked ⚠", h)
                self.assertEqual(int(m.group(1)), n)
                self.assertEqual(h[h.index("id=summary"):m.start()].count("⚠"), n)


class RepairImports(unittest.TestCase):
    """CHG-6"""
    def schedule(self, sweep, repair=True):
        h = S.render_settings([], True, tab="schedule", view={"jobs": {
            "sweep": {"enabled": sweep}, "repair-imports": {"enabled": repair, "every_hours": 1},
            "verify": {"enabled": True, "every_hours": 6}}, "sweep": {}})
        return h, re.search(r"<b>(\d+) of (\d+) jobs on</b>", h).groups()

    def test_schedule_counts_it_as_tasks_does(self):
        h, n = self.schedule(True)
        self.assertEqual(n, ("1", "2"))
        self.assertIn(S._e(S.REPAIR_IMPORTS_WAITS_WORDS), h)
        self.assertRegex(h, r"name='en_repair-imports' checked")                 # his saved switch stays as it is
        h, n = self.schedule(False)
        self.assertEqual(n, ("2", "2"))                                          # by itself: counted again
        self.assertNotIn(S._e(S.REPAIR_IMPORTS_WAITS_WORDS), h)

    def test_tasks_say_who_does_it(self):
        svc = mock.MagicMock(jobs={}, next={}, queue=[], running=None, run_now_at={})
        for on, cfg, want in ((True, {}, "does"), (True, {"repair_imports": False}, "waits"), (False, {}, None)):
            svc.cfg = {"sweep": cfg}
            svc.sweep_job_on = lambda on=on: on
            svc.job_spec = lambda n: {"enabled": False}
            self.assertEqual(S.Service._job_view(svc, "repair-imports").get("by_sweep"), want)
        self.assertEqual(S.REPAIRS_BY_SWEEP["does"], "done by the upgrade search")


class Archived(RV.Base):
    """CHG-7"""
    def test_an_archived_copy_is_named_not_checked(self):
        root = os.path.join(self.tmp, "appdata")
        for d in ("radarr", "_archive-radarr-old"):
            os.makedirs(os.path.join(root, d, "Backups"))
            with open(os.path.join(root, d, "config.xml"), "w") as fh:
                fh.write("<Config></Config>")
        self.model.c["connection"] = {"method": "local", "appdata": root}
        _rc, out = self.run_cmd(T.cmd_backup_check)
        with open(T.state_path(self.model, T.BACKUP_CHECK_REPORT)) as fh:
            rep = json.load(fh)
        self.assertEqual((rep["archived"], list(rep["instances"])), (["_archive-radarr-old"], ["radarr"]))
        self.assertIn("an archived copy, not checked", out)

    def test_an_old_report_with_one_among_its_rows(self):
        row = {"backup": "b.zip", "ok": True, "made": "2025-10-01T19:13:12", "size": 5, "age_days": 453, "result": []}
        rep = {"at": "2026-12-14T03:00:00", "instances": {"_archive-radarr-old": row}}
        c = S.clean_backup_check(rep)
        self.assertEqual((c["archived"], c["instances"]), (["_archive-radarr-old"], {}))
        c = S.clean_backup_check({"at": rep["at"], "instances": {"radarr": row}})          # a real old one stays
        self.assertEqual((c["archived"], list(c["instances"])), ([], ["radarr"]))


class Ladder(unittest.TestCase):
    """CHG-9, CHG-10"""
    def preset(self, files):
        return S._ladder_preset({"library": "radarr", "files": files, "preset": {
            "at": "x265 Tier 9", "rows": [("radarr", "legacy_import", 1990, 2350)],
            "cfs": {"legacy_import": "Legacy x264"}}})

    def test_no_legacy_file_nothing_to_stage(self):
        h = self.preset({"total": 50, "labels": {"x265 QxR": 50}})
        self.assertIn("No legacy files here", h)
        self.assertNotIn("<button", h)

    def test_offered_with_a_file_or_when_not_counted(self):
        for f in ({"total": 50, "labels": {"Legacy x264": 1}}, None, {"total": 50, "labels": {}, "now_counting": True},
                  {"total": 50, "labels": {}, "count_error": "x"}):
            self.assertIn("<button", self.preset(f), f)

    def test_the_until_score_is_not_config_only(self):
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "24_ladder_editor.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("set in the config file for", src)
        self.assertIn("action='/changes/profile'", S._ladder_band({"library": "radarr", "profiles": [
            {"name": "HD", "until": 3700, "min": 0, "step": 100}], "cutoffs": []}))         # staged on the page itself


if __name__ == "__main__":
    unittest.main()
