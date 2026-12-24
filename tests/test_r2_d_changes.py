"""1.1.2 fix batch R2-D: Changes and Profiles. Status and Changes agree about a config check that failed after the
plan, step 1 is on the first screen (the formats of yours fold after step 3), every press lands where its result is
said, and the smaller fixes of the batch. Run from the tool folder:
    python3 -m unittest tests.test_r2_d_changes"""
import datetime
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_changes_summary as CS  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402


def ago(minutes):
    return (datetime.datetime.now() - datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")


NOTHING_PD = {"libraries": [CS.lib("radarr", changes=0, created=0, adopted=0, updated=0, profiles=0)],
              "deletes": [], "foreign": []}


def out_of_step(**over):
    """the demo's --out-of-step state: an Apply whose own check passed, a plan after it that found nothing, then a
    nightly config check that failed with 213 differences"""
    vj = {"last": ago(10), "rc": 1, "passed": ago(60), "diffs": 213, "running": False, "queued": False,
          "summary": "VERIFY FAILED - the sweep is locked. Why: radarr: live differs from desired (48 change(s))"}
    ap = {"at": ago(60), "rc": 0, "verify_rc": 0, "plan": ago(55), "verify_job": vj}
    pl = {"at": ago(55), "rc": 0, "edits": []}
    cs = changes_cs(plan=pl, apply=ap, plan_details=NOTHING_PD, apply_command="arrtool apply p.json",
                    verify_job=vj)
    cs.update(over)
    return cs


class ChecksAgree(unittest.TestCase):
    """S05-06, S06-07: one reading of plan, Apply and config check for the top line, the strip, step 3, the card"""

    def test_a_later_failed_check_is_never_said_to_pass(self):
        h = S.render_changes(out_of_step(), CHOICES)
        self.assertNotIn("config check passed", h)
        self.assertNotIn("nothing to apply", h)
        self.assertNotIn("Applied and checked", h)
        self.assertIn("The config check found 213 differences after this plan (10 min ago): run plan again.", h)
        strip = h[h.index("<div class=stepstrip>"):h.index("</div>", h.index("<div class=stepstrip>"))]
        self.assertIn("out of date", strip)
        self.assertIn("waits for a plan", strip)
        # Run plan again is the strip's one primary button
        tail = h[h.index("<div class=stepstrip>"):]
        self.assertIn("action='/changes/plan'", tail[:tail.index("</div></div>") + 12])

    def test_the_card_and_the_state_read_the_same_check(self):
        cs = out_of_step()
        self.assertEqual(S.apply_card(cs["apply"]), "")
        self.assertEqual(S.check_state(cs)[0], "warn")
        self.assertEqual(S.plan_freshness(cs, cs["plan"])[0], "stale")
        # the check passed again since: the card is back
        vj = dict(cs["verify_job"], rc=0, passed=ago(5), last=ago(5))
        cs2 = out_of_step(verify_job=vj, apply=dict(cs["apply"], verify_job=vj))
        self.assertIsNone(S.check_state(cs2))
        self.assertIn("Applied and checked", S.apply_card(cs2["apply"]))
        # a check from before the plan says nothing about it
        vj3 = dict(cs["verify_job"], last=ago(58))
        self.assertIsNone(S.check_state(out_of_step(verify_job=vj3, apply=dict(cs["apply"], verify_job=vj3))))
        # while it runs again: not said yet
        self.assertIsNone(S.check_state(out_of_step(verify_job=dict(cs["verify_job"], running=True))))

    def test_the_applys_own_failed_check_keeps_its_own_words(self):
        # review R2-D: the check the Apply ran itself failed (a library didn't answer): plan_freshness's applied line
        # names why, never "run plan again to see what differs"
        vj = {"last": ago(59), "rc": 1, "passed": ago(200), "running": False, "queued": False}
        ap = {"at": ago(60), "rc": 0, "verify_rc": 1, "verify_down": ["radarr"], "plan": ago(65), "verify_job": vj}
        pl = {"at": ago(65), "rc": 0, "edits": []}
        cs = changes_cs(plan=pl, apply=ap, plan_details=NOTHING_PD, apply_command="arrtool apply p.json",
                        verify_job=vj)
        self.assertIsNone(S.check_state(cs))
        fresh = S.plan_freshness(cs, pl)
        self.assertEqual(fresh[0], "applied")
        self.assertIn("couldn't reach radarr", fresh[2])

    def test_a_plan_with_changes_to_apply_keeps_its_apply(self):
        # the check fails until Apply: expected, so the plan stays current and Apply… stays the next step
        cs = out_of_step(plan_details=CS.PD)
        cs["apply"] = dict(cs["apply"], plan=ago(70))          # an Apply of an earlier plan
        self.assertIsNone(S.check_state(cs))
        self.assertIn("Apply will make", S.render_changes(cs, CHOICES))

    def test_no_count_still_says_failed(self):
        cs = out_of_step()
        cs["verify_job"] = dict(cs["verify_job"], diffs=None)
        self.assertIn("failed after this plan", S.check_state(cs)[1])

    def test_the_strip_names_what_to_read_first(self):
        pl = {"at": ago(30), "rc": 0, "edits": []}
        ap = {"at": ago(40), "rc": 1, "summary": "STOP: radarr: PUT /api/v3/customformat/3: HTTP 500"}
        cs = changes_cs(plan=pl, apply=ap, plan_details=CS.PD, apply_command="arrtool apply p.json",
                        lib_health={"binhex-radarr-music": ("unread", "binhex-radarr-music")})
        self.assertEqual(S.strip_read_first(cs, pl), 2)
        h = S.render_changes(cs, CHOICES)
        self.assertIn("ready: review, then Apply… · 2 to read first", h)
        self.assertRegex(h, r"<li class='cur warn' aria-current=step><a href='#apply'>")


class FirstScreen(unittest.TestCase):
    """S01-1, S06-03, S11-12, S10-13: step 1 comes before the formats of yours, which fold after step 3"""

    def test_formats_fold_after_step_three(self):
        h = CS.page()
        summary = h[h.index("id=summary"):h.index("<section id=staged")]
        self.assertNotIn("id=formats", summary)              # the rows are not in the summary any more
        self.assertNotIn("id=own-formats", summary)
        self.assertIn("2 of your own formats (not made by Optimizearr) to keep or stop scoring", summary)
        self.assertIn(">Use all 2 recommendations</button>", summary)
        self.assertLess(h.index("<section id=staged"), h.index("id=fmtsec"))
        self.assertLess(h.index("<section id=apply"), h.index("id=fmtsec"))
        fold = h[h.index("id=fmtsec"):]
        self.assertRegex(fold, r"^id=fmtsec><details class='hfold fmtall'><summary>")     # closed
        self.assertIn("id=formats", fold)
        self.assertIn("<h3 id=own-formats>", fold)
        self.assertNotIn("formats you didn't build", h)

    def test_the_fold_opens_where_its_link_lands(self):
        h = S.render_changes(changes_cs(plan={"at": "2026-12-10T10:00:00", "rc": 0, "edits": []},
                                        plan_details=CS.PD, simulate=CS.SIM, apply_command="a"), CHOICES,
                             at="formats")
        self.assertIn("<details class='hfold fmtall' open>", h)

    def test_own_formats_anchor_is_always_there(self):
        h = S.render_changes(changes_cs(), CHOICES)
        self.assertEqual(h.count("id=own-formats"), 1)
        pd = dict(CS.PD, libraries=[dict(x, own=[]) for x in CS.PD["libraries"]], foreign=[])
        h = S.render_changes(changes_cs(plan={"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}, plan_details=pd,
                                        simulate=CS.SIM, apply_command="a"), CHOICES)
        self.assertEqual(h.count("id=own-formats"), 1)

    def test_one_sentence_about_profiles(self):
        b = S.profiles_plan_note(5, 2, "2026-12-16T10:00:00", {"at": "2026-12-16T11:00:00", "nothing": True})
        self.assertIn("Profiles match your config (checked by the plan", b)
        self.assertEqual(b.count("<p>"), 1)


class Landing(CH.Pages):
    """S02-R2-01, S02-R2-10, S06-06, S06-04: every press lands where its result is said"""

    def html(self):
        return dict(self.origin, Accept="text/html")

    def test_run_plan_lands_at_the_top(self):
        code, _, r = self.req("POST", "/changes/plan", {}, self.html())
        self.assertEqual(code, 303)
        self.assertEqual(r.getheader("Location"), "/changes?at=plan")
        code, _, r = self.req("POST", "/changes/decision", {"key": "require_x264_text", "enabled": "on",
                                                            "then": "plan"}, self.html())
        loc = r.getheader("Location")
        self.assertRegex(loc, r"^/changes\?at=plan&msg=[0-9a-f]{12}\Z")
        body = self.req("GET", loc)[1].decode()
        strip = body[body.index("<div class=stepstrip>"):body.index("<section id=staged")]
        self.assertIn("Staged: Require x264 in the name.", strip)
        self.assertIn("Planning now", strip)

    def test_then_plan_words_follow_the_queue(self):
        self.svc.queue.append("apply")
        _, _, r = self.req("POST", "/changes/decision", {"key": "require_x264_text", "enabled": "on",
                                                         "then": "plan"}, self.html())
        body = self.req("GET", r.getheader("Location"))[1].decode()
        self.assertIn("Apply is running: run plan once it is done.", body)
        self.assertNotIn("Planning now", body)

    def test_the_badge_opens_changes_at_the_top(self):
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "qxr"})
        self.assertEqual(self.svc.changes_badge()[3], "/changes")

    def test_format_choices_queue_the_plan(self):
        import json
        pf = os.path.join(self.svc.state_dir, "p.json")
        with open(pf, "w", encoding="utf-8") as fh:
            json.dump({"instances": {"radarr": {"ops": {"cf_delete": []}, "foreign": [
                {"name": "MP4", "profiles": [["1080p", -500]]}]}}}, fh)
        self.svc.plan_result = {"at": ago(5), "rc": 0, "edits": [], "file": pf}
        self.assertNotIn("plan", self.svc.queue)
        self.svc.fmtkeep_choices = lambda: {"radarr": {"MP4": "foreign"}}
        code, _, r = self.req("POST", S.FMTKEEP_POST, {"instance": "radarr", "all": "1", "choice": "keep"},
                              self.html())
        self.assertEqual(code, 303, r.getheader("Location"))
        self.assertIn("plan", self.svc.queue)


class Profiles(unittest.TestCase):
    """S02-R2-02, S10-01, S10-02"""

    def test_a_stage_that_changes_nothing_says_so(self):
        e = {"section": "quality_profiles", "instance": "radarr", "match": "1080p", "value": {"cutoff": "Bluray-1080p"}}
        w = S.profile_stage_words(e, {"cutoff": "Bluray-1080p"})
        self.assertTrue(w.startswith("Nothing staged: those values are already staged"), w)

    def test_stale_line_is_one_sentence_and_a_button(self):
        w = S.profiles_stale_line(ago(60), ago(51), {"at": ago(46), "nothing": True})
        inner = w[w.index(">") + 1:]
        self.assertTrue(inner.startswith("<span>Read "), inner)
        self.assertIn("found them matching.</span> <form", w)

    def test_no_pill_says_checking(self):
        lb = {"instance": "a", "live": {"quality": []}, "before_apply": True}
        S_diff = S.profile_differs
        try:
            S.profile_differs = lambda lb_: 2
            self.assertEqual(S.profiles_lib_state(lb), ("not re-read since Apply", "p-mut"))
        finally:
            S.profile_differs = S_diff


class Links(unittest.TestCase):
    """S12-O7, S04-R2-10, S06-08, S10-05"""

    def test_staged_score_links_its_ladder_row(self):
        h = S.staged_edit_links({"kind": "score", "instance": "radarr", "key": "compact", "value": 800})
        self.assertEqual(h, f" <a class=small href='/ladder?lib=radarr#{S.ladder_row_id('compact')}'>Ladder →</a>")
        self.assertIn("/ladder?lib=radarr#lr-legacy264'>Ladder →",
                      S.staged_edit_links({"kind": "place", "instance": "radarr", "key": "legacy264", "value": 1}))

    def test_tiers_back_is_one_shape(self):
        for ok in ("/tiers", "/tiers?lib=radarr", "/tiers?lib=sonarr-4k"):
            self.assertTrue(S.TIERS_BACK_RX.match(ok), ok)
        for bad in ("/tiers?lib=a&q=b", "/tiers#x", "//evil", "/tiers?lib=a\n", "/changes"):
            self.assertFalse(S.TIERS_BACK_RX.match(bad), bad)

    def test_whatif_stage_form_is_hidden_in_the_section(self):
        pv = "<section class=wipv data-oa=whatif hidden><form class=whatif></form></section>"
        h = S.whatif_stage_into(pv, "radarr", ["radarr", "sonarr"])
        # 1.1.2: a link to the Ladder's Move a release group (staged there only), its library carried
        self.assertTrue(h.endswith("</p></section>"))
        self.assertIn("<p class=wistage data-oa=wistage hidden><a class=btn "
                      "href='/ladder?lib=radarr&amp;tab=groups&amp;library=radarr#lmove'>", h)
        self.assertNotIn("<form method=post", h)
        self.assertEqual(S.whatif_stage_into("", "radarr", []), "")


class Mismatches(unittest.TestCase):
    """S01-6: the first 25 rows of a library, then Show all"""

    def report(self, n):
        rows = [{"title": f"Title {i}", "item": i, "cause": "scores_as_x264", "name": f"T.{i}.mkv", "group": "G"}
                for i in range(n)]
        return {"at": ago(5), "instances": {"radarr": {"rows": rows, "counts": {"scores_as_x264": n}}}}

    def test_first_rows_then_show_all(self):
        h = S.render_mismatches(self.report(60), lambda *a: [], q={})
        self.assertEqual(h.count("Title "), S.MM_SHOWN)
        self.assertIn("The first 25 of 60: <a href='/mismatches?open=radarr&amp;all=radarr#s-", h)
        self.assertEqual(h.count("<div data-part>"), 1)          # rows missing: a heading's sort is the server's
        h = S.render_mismatches(self.report(60), lambda *a: [], q={"all": "radarr"})
        self.assertEqual(h.count("Title "), 60)
        self.assertNotIn("Show all", h)
        self.assertNotIn("data-part", h)


    def test_a_cause_past_the_first_rows_says_how_many_more(self):
        rows = [{"title": f"Title {i}", "item": i, "cause": c, "name": f"T.{i}.mkv", "group": "G"}
                for c in ("scores_as_x264", "no_group") for i in range(30)]
        rep = {"at": ago(5), "instances": {"radarr": {"rows": rows, "counts": {"scores_as_x264": 30, "no_group": 30}}}}
        h = S.render_mismatches(rep, lambda *a: [], q={})
        self.assertEqual(h.count("Title "), S.MM_SHOWN)
        self.assertIn("<p class=mut>30 more: <a href='/mismatches?open=radarr&amp;all=radarr#s-", h)


class PlanScope(CH.Base):
    """S06-01: a scoped plan only while nothing says another library moved"""

    def good_plan(self):
        managed = [n for n, c in self.svc.cfg["instances"].items() if c.get("mode") != "protect"]
        self.svc.plan_result = {"at": ago(30), "rc": 0, "edits": [], "live_sig": self.svc._live_sig(),
                                "others_clean": [n for n in managed if n != "radarr"]}
        self.svc.plan_tool_moved = lambda: False

    def test_drift_or_a_failed_check_plans_everything(self):
        ed = [{"kind": "score", "instance": "radarr", "key": "av1", "value": -750}]
        self.good_plan()
        self.assertEqual(self.svc.plan_scope(ed), ["radarr"])
        self.svc.jobs["drift"] = {"last": ago(10), "rc": 1}
        self.assertIsNone(self.svc.plan_scope(ed))
        self.svc.jobs["drift"] = {"last": ago(40), "rc": 1}          # before the plan: the plan read it since
        self.assertEqual(self.svc.plan_scope(ed), ["radarr"])
        self.svc.jobs["verify"] = {"last": ago(5), "rc": 1}
        self.assertIsNone(self.svc.plan_scope(ed))

    def test_scoped_plan_names_when_the_others_matched(self):
        pl = {"at": ago(5), "rc": 0, "edits": [], "only": ["radarr"], "full_plan_at": ago(120)}
        h = S.render_changes(changes_cs(plan=pl, plan_details=NOTHING_PD), CHOICES)
        self.assertIn("matched your config at the full plan of <time", h)


class Busy(unittest.TestCase):
    """S02-R2-04, S06-05"""

    def test_a_running_plan_is_flagged_for_the_script(self):
        h = S.render_changes(changes_cs(plan={"queued": True}), CHOICES)
        self.assertIn("<div hidden data-busy='plan'></div>", h)
        self.assertNotIn("data-busy", S.render_changes(changes_cs(), CHOICES))

    def test_no_refresh_on_the_add_form(self):
        self.assertIn("http-equiv=refresh", S.render_changes(changes_cs(plan={"queued": True}), CHOICES).replace(
            '"', "").replace("'", "").lower())
        h = S.render_changes(changes_cs(plan={"queued": True}), CHOICES, at="add")
        self.assertNotIn("http-equiv=refresh", h.replace('"', "").replace("'", "").lower())


if __name__ == "__main__":
    unittest.main()
