"""Changes, made clear for a first-time owner: each format this tool didn't build shows what it matches and a
recommendation (from the plan's kind and conds, or its name in an older plan), Use the recommendations works them out
again on the server, a press stays on its row with the table and its staged state, step 2 no longer repeats the
formats, the library's own formats say how they differ from the tool's, the word "ladder" never shows on Changes, a
plan made by another version is out of date, Plan and Apply look like work while they run, and Apply's size floors
are read back until the arr shows them. Made-up names only. Run: python3 -m unittest discover -s tests -v"""
import copy
import html
import json
import os
import re
import sys
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_integration as I  # noqa: E402
import test_page_routes as PR  # noqa: E402
from test_changes_summary import PD, SIM  # noqa: E402
from test_ux_changes_settings import changes_cs, CHOICES  # noqa: E402

sp = T.spec
PMTP = [sp("PMTP", "ReleaseTitleSpecification", r"\bPMTP\b", required=True),
        sp("Islanders", "ReleaseTitleSpecification", r"\bIslanders\b", required=True)]
HARBOR = [sp("x265", "ReleaseTitleSpecification", r"[xh][ ._-]?265|\bHEVC\b", required=True),
          sp("Harbor", "ReleaseGroupSpecification", "^(Harbor)$", required=True),
          sp("Islanders", "ReleaseTitleSpecification", r"\b(islanders)\b", required=True)]
MP4 = [sp("MP4", "ReleaseTitleSpecification", r"\.mp4$")]
REMUX = [sp("Remux", "QualityModifierSpecification", 5, required=True),
         sp("1080p", "ResolutionSpecification", 1080, required=True)]
RES = [sp("1080", "ResolutionSpecification", 1080)]
GROUPS = [sp("Lumenfall", "ReleaseGroupSpecification", "^(Lumenfall)$"),
          sp("Northlight", "ReleaseGroupSpecification", "^(Northlight)$")]
CODEC = [sp("x265", "ReleaseTitleSpecification", r"[xh][ ._-]?265|\bHEVC\b", required=True),
         sp("Not 2160p", "ResolutionSpecification", 2160, negate=True, required=True)]


def foreign(name, specs, score, n=3, app="sonarr"):
    kind, conds, more = T.cf_conditions({"specifications": specs}, app)
    row = {"name": name, "profiles": [[f"P{i}", score] for i in range(n)], "kind": kind, "conds": conds}
    if more:
        row["more"] = more
    return row


# the owner's six, shaped as his libraries hold them
SIX = [dict(foreign("MP4", MP4, -500, 2, "radarr"), instance="lib-a"),
       dict(foreign("Legacy remux HD-1080p", REMUX, 2150, 1, "radarr"), instance="lib-b"),
       dict(foreign("Remux (block new)", [REMUX[0]], -2000, 1, "radarr"), instance="lib-b"),
       dict(foreign("PMTP - Islanders", PMTP, 2800), instance="lib-c"),
       dict(foreign("x265 (Harbor) - Islanders", HARBOR, 2000), instance="lib-c"),
       dict(foreign("1080", RES, 300, 1), instance="lib-d")]


def visible(h):
    """the words a reader sees: no tags, styles, attributes (class names, ids) or config keys in <code>"""
    t = re.sub(r"<style.*?</style>|<code>.*?</code>", " ", h, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


class Conditions(unittest.TestCase):
    def test_kinds_and_short_conditions(self):
        self.assertEqual(T.cf_conditions({"specifications": GROUPS})[:2],
                         ("groups", ["release group Lumenfall", "release group Northlight"]))
        kind, conds, _ = T.cf_conditions({"specifications": HARBOR})
        self.assertEqual(kind, "scoped")
        self.assertEqual(conds[0], "title matches islanders (required)")          # the titles it is tied to first
        self.assertIn("release group Harbor (required)", conds)
        self.assertIn("codec x265 (required)", conds)
        self.assertEqual(T.cf_conditions({"specifications": CODEC})[:2],
                         ("codec", ["codec x265 (required)", "not resolution 2160p (required)"]))
        self.assertEqual(T.cf_conditions({"specifications": MP4})[:2], ("other", ["container mp4"]))
        self.assertEqual(T.cf_conditions({"specifications": RES})[:2], ("other", ["resolution 1080p"]))
        self.assertEqual(T.cf_conditions({"specifications": REMUX}, "radarr")[1],
                         ["quality modifier REMUX (required)", "resolution 1080p (required)"])

    def test_at_most_four_and_values_cut_to_sixty(self):
        many = [sp(f"G{i}", "ReleaseGroupSpecification", f"^(G{i})$") for i in range(7)]
        kind, conds, more = T.cf_conditions({"specifications": many})
        self.assertEqual((len(conds), more), (4, 3))
        long = T.cf_conditions({"specifications": [sp("x", "ReleaseTitleSpecification", "Q" * 200, required=True)]})
        self.assertLessEqual(len(long[1][0]), len("title matches  (required)") + 60)

    def test_the_plan_records_them_for_a_live_format(self):
        p = PlanFormats("test_kinds_in_the_plan")
        p.setUp()
        try:
            p.test_kinds_in_the_plan()
        finally:
            p.tearDown()

    def test_own_formats_say_how_they_differ(self):
        self.assertEqual(T.cf_spec_diff(GROUPS, copy.deepcopy(GROUPS)), ("same", []))
        same, diff = T.cf_spec_diff(GROUPS, GROUPS[:1] + [sp("x", "ReleaseGroupSpecification", "^(Quietbay)$")])
        self.assertEqual(same, "differs")
        self.assertEqual(diff, ["only yours: release group Northlight", "only the ladder's: release group Quietbay"])


class PlanFormats(RV.Base):
    def test_kinds_in_the_plan(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        live = T.read_live(self.radarr, "radarr")
        live["cfs"].append({"id": 9999, "name": "PMTP - Islanders", "specifications": PMTP})
        for p in live["profiles"]:
            if any(fi["score"] for fi in p["formatItems"]):
                p["formatItems"].append({"format": 9999, "name": "PMTP - Islanders", "score": 2800})
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        row = next(f for f in ops["foreign_scored"] if f["name"] == "PMTP - Islanders")
        self.assertEqual(row["kind"], "scoped")
        self.assertIn("title matches Islanders (required)", row["conds"])

    def test_own_replaced_rows_carry_same_and_diff(self):
        live = T.read_live(self.radarr, "radarr")
        ops, _ = T.plan_instance(self.model, "radarr", "radarr", live)
        for o in ops["own_replaced"]:
            if o["how"] == "renamed":
                self.assertIn(o["same"], ("case", "same", "differs"))
                self.assertIsInstance(o["diff"], list)
                self.assertLessEqual(len(o["diff"]), 3)
                if o["same"] == "case":
                    self.assertEqual(o["name"].lower(), o["to"].lower())


class Recommend(unittest.TestCase):
    def test_the_owners_six_are_all_keep(self):
        got = {f["name"]: S.fmt_recommend(f) for f in SIX}
        self.assertEqual({k: v[0] for k, v in got.items()}, dict.fromkeys(got, "keep"))
        self.assertIn("pushes these releases down", got["MP4"][1])
        self.assertIn("pushes these releases down", got["Remux (block new)"][1])
        self.assertIn("only applies to titles matching Islanders", got["PMTP - Islanders"][1])
        self.assertIn("only applies to titles matching islanders", got["x265 (Harbor) - Islanders"][1])
        self.assertIn("something this tool doesn't rank (quality modifier REMUX, resolution 1080p)",
                      got["Legacy remux HD-1080p"][1])
        self.assertIn("resolution 1080p", got["1080"][1])

    def test_stop_only_for_an_unscoped_group_or_codec_format(self):
        self.assertEqual(S.fmt_recommend(foreign("HD Bluray Tier 01", GROUPS, 1700))[0], "zero")
        self.assertIn("ranks release groups", S.fmt_recommend(foreign("HD Bluray Tier 01", GROUPS, 1700))[1])
        self.assertEqual(S.fmt_recommend(foreign("x265 (HD)", CODEC, 500))[0], "zero")
        # 1.1.3 (U4-02, the owner's decision of 2026-12-22): a block on x265 cancels this tool's x265 ranks
        c, why = S.fmt_recommend(foreign("x265 (HD)", CODEC, -10000))
        self.assertEqual(c, "zero")
        self.assertIn("no x265 release is ever grabbed", why)
        self.assertEqual(S.fmt_recommend(foreign("x265 (HD)", CODEC, -200))[0], "keep")       # a nudge stays

    def test_an_old_plan_is_judged_from_the_name_and_says_so(self):
        for name, want in (("x265 (HD)", "zero"), ("IMAX", "keep")):
            c, why = S.fmt_recommend({"name": name, "profiles": [["HD", 50]]})
            self.assertEqual(c, want)
            self.assertIn("judged from its name only", why)
        h = "".join(S.apply_warnings({"foreign": [{"instance": "r", "name": "IMAX", "profiles": [["HD", 50]]}]}, []))
        self.assertIn("Judged from its name only", h)                     # the row's own line says it
        self.assertIn("its conditions aren&#x27;t in this plan", h)


def page(edits=(), pd=None, plan_edits=(), **kw):
    pl = dict({"at": "2026-12-10T10:00:00", "rc": 0, "edits": list(plan_edits)}, **kw.pop("pl", {}))
    edits = list(edits)
    cs = changes_cs(plan=pl, plan_details=pd or SIXPD, simulate=SIM, edits=edits,
                    describe=[S.describe_edit(e) for e in edits],
                    apply_command=None if edits != list(plan_edits) else "arrtool apply plan.json", **kw)
    return S.render_changes(cs, CHOICES, **kw.pop("render", {}))


SIXPD = dict(PD, foreign=SIX)


def keep(inst, name, choice="keep"):
    return {"kind": "fmtkeep", "instance": inst, "key": name, "choice": choice}


class Table(unittest.TestCase):
    def test_rows_show_conditions_and_the_recommended_button_first(self):
        h = page()
        row = h[h.index("id='fmt-lib-c-0'"):]
        row = row[:row.index("</tr>")]
        self.assertIn("title matches Islanders (required)", row)
        # the conditions and the recommendation are in the row's Details fold; the row says what it does in one sentence
        det = row[row.index("<details class=fkdet>"):]
        self.assertIn("title matches Islanders (required)", det)
        self.assertIn("We recommend <b>Keep it scored as it is</b>", det)
        self.assertIn("<span class=fkrec>It only applies to titles matching Islanders and PMTP: your own pick for "
                      "those.</span>", row)
        self.assertLess(row.index("class='small pri rowpri fkrec'"), row.index(">Stop scoring it</button>"))
        # D26 (1.1.0 review): the recommended one says so in its words (a ✓), not by its color alone
        self.assertLess(row.index(">Keep it scored as it is</button><span class=fkrecb>(recommended)</span>"), row.index(">Stop scoring it</button>"))
        self.assertNotIn("value='later'", row)                     # not choosing is the default: no button
        self.assertIn("<b>Stop scoring it</b>: the plan sets it to 0", h)
        self.assertNotIn("Not sure?", h)
        self.assertNotIn("staged in step 1", h)
        self.assertNotIn("Keep all of these", h)
        self.assertIn("<div class=fkprog><p>0 of 6 decided</p>", h)
        self.assertEqual(h.count(">Use all 6 recommendations</button>"), 1)     # the page's one, for every library
        self.assertEqual(h.count("name='all' value='recommended'"), 1)
        self.assertNotIn("name='instance' value='lib-a'><input type=hidden name='all'", h)   # no per-library one

    def test_one_library_has_one_bulk_button(self):
        pd = dict(PD, foreign=[dict(f, instance="lib-a") for f in SIX[:2]])
        self.assertEqual(page(pd=pd).count("name='all' value='recommended'"), 1)

    def test_a_press_keeps_the_table_with_its_staged_state(self):
        e = keep("lib-c", "PMTP - Islanders")
        flash = S.flash_html("Staged for PMTP - Islanders in lib-c: keep it scored as it is.")
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": []}
        cs = changes_cs(plan=pl, plan_details=SIXPD, simulate=SIM, edits=[e], describe=[S.describe_edit(e)])
        h = S.render_changes(cs, CHOICES, note="Staged for PMTP - Islanders in lib-c: keep it scored as it is.",
                             at="fmt-lib-c-0")
        self.assertIn("What Apply changes", h)                   # the summary stays, marked out of date
        self.assertIn("you staged format choices after it", h)
        row = h[h.index("id='fmt-lib-c-0'"):]
        self.assertIn("Staged: keep it scored as it is", row[:row.index("</tr>")])
        self.assertIn("<summary>Change…</summary>", row[:row.index("</tr>")])
        self.assertIn(S.flash_closable(flash), row[:row.index("</tr><tr id='fmt-lib-c-1'")])   # the result under its row
        self.assertIn("<div class=fkprog><p>1 of 6 decided</p>", h)
        self.assertNotIn("<button class=pri>Apply…</button>", h)
        self.assertNotIn("Run plan again</button></form></div><table", h)    # not yet: some are undecided

    def test_all_decided_says_run_plan_once(self):
        edits = [keep(f["instance"], f["name"]) for f in SIX]
        h = page(edits)
        self.assertIn("All 6 decided. Run plan again to see what they change.", h)
        blk = h[h.index("All 6 decided"):]
        self.assertIn("action='/changes/plan'", blk[:blk.index("</div>")])
        self.assertNotIn("of 6 decided</p>", h)

    def test_other_staged_changes_still_show_the_choices(self):
        h = page([{"kind": "move", "group": "X", "tier": "t1"}])
        # the plan is out of date: the answer says so, and the optional choices stay under it
        self.assertIn("<h2 class='answer warn'>Plan is out of date: the staged changes differ from this plan.", h)
        self.assertIn("<h3>Optional: your own formats (not made by Optimizearr)</h3>", h)
        self.assertIn("id='fmt-lib-a-0'", h)
        # 1.1.2 (S01-1): their rows fold after step 3, the line under the answer points there
        self.assertLess(h.index("<section id=apply"), h.index("id='fmt-lib-a-0'"))
        self.assertIn("<div class=optline>", h[:h.index("<section id=staged")])
        self.assertNotIn("What Apply changes</h3>", h)

    def test_plan_step_has_one_line_not_the_table(self):
        h = page()
        step2 = h[h.index("<section id=plan"):h.index("<section id=apply")]
        # 1.1.2 (S01-1): the line is under the answer at the top, the rows fold after step 3: step 2 has neither
        self.assertNotIn("formats (not made by Optimizearr)", step2)
        self.assertIn("6 of your own formats (not made by Optimizearr) to keep or stop scoring ↓",
                      h[:h.index("<section id=staged")])
        self.assertNotIn("⚠", step2)
        self.assertNotIn("turn the other sync tool off", h)
        self.assertNotIn("<th>library</th><th>format</th><th>scores</th>", step2)
        h = page([keep(f["instance"], f["name"]) for f in SIX])
        step2 = h[h.index("<section id=plan"):h.index("<section id=apply")]
        self.assertNotIn("optional choices about formats", step2)

    def test_own_formats_case_same_differs_and_old(self):
        own = [{"name": "x265 Sev", "to": "x265 SEV", "how": "renamed", "same": "case", "diff": []},
               {"name": "Mine", "to": "x265 Tier 7", "how": "renamed", "same": "same", "diff": []},
               {"name": "Other", "to": "x265 Tier 8", "how": "renamed", "same": "differs",
                "diff": ["only yours: release group Quietbay"]},
               {"name": "Old one", "to": "x264 Tier 1", "how": "renamed"},
               {"name": "Gone", "to": None, "how": "deleted", "why": "superseded by 'x264 Tier 2'"}]
        h = S.own_replaced_html({"libraries": [{"instance": "lib-a", "own": own}]})
        rows = h.split("<li id=")
        self.assertIn("Yours: <b>x265 Sev</b> → becomes the tool's <b>x265 SEV</b>", rows[1])
        self.assertIn("Only the name&#x27;s capital letters differ.", rows[1])
        self.assertIn("Recommended: Let the tool take it over (nothing to press).", rows[1])
        self.assertIn("Same conditions", rows[2])
        self.assertIn("Conditions differ. Only yours: release group Quietbay.", rows[3])
        self.assertIn("unless you changed yours on purpose", rows[3])
        self.assertIn("scored twice", rows[3])
        self.assertIn("Renamed to the tool&#x27;s format", rows[4])            # an old plan: today's words
        self.assertIn("The tool&#x27;s x264 Tier 2 replaces it.", rows[5])
        self.assertIn(">Keep mine separate</button>", rows[1])
        self.assertIn("aria-label='Keep mine separate: x265 Sev stays; the tool&#x27;s x265 SEV is added beside it; "
                      "both score'", rows[1])
        self.assertIn("is recommended, and it is what happens if you press nothing.", h)
        self.assertNotIn("Doing nothing is the usual choice", h)
        st = S.own_replaced_html({"libraries": [{"instance": "lib-a", "own": own}]}, {("lib-a", "Mine"): "keep"},
                                 ("own-lib-a-1", "<section class=ok id=msg>done</section>"))
        self.assertIn("<details class=ownfmt open>", st)
        self.assertIn("Staged: keep yours separate", st)
        self.assertIn("<li class=fknote><section class=ok id=msg>done</section></li>", st)


class NoLadderOnChanges(unittest.TestCase):
    def test_changes_never_shows_the_word(self):
        pd = dict(SIXPD, deletes=[{"instance": "lib-a", "name": "Old", "why": "superseded by 'x264 Tier 1'",
                                   "scored": ["HD"]}])
        pd["libraries"] = [dict(pd["libraries"][0], own=[
            {"name": "x265 Sev", "to": "x265 SEV", "how": "renamed", "same": "case", "diff": []},
            {"name": "A", "to": "B", "how": "renamed", "same": "differs", "diff": ["only yours: codec x265"]},
            {"name": "Old", "to": None, "how": "deleted", "why": "superseded by 'x264 Tier 1'"},
            {"name": "Old2", "to": None, "how": "deleted", "why": "cleanup (superseded format)"}])] + pd["libraries"][1:]
        for h in (page(pd=pd), page([keep("lib-a", "MP4")], pd=pd), page([{"kind": "move", "group": "X",
                                                                          "tier": "t1"}], pd=pd),
                  S.render_changes(changes_cs(), CHOICES)):
            # the page's own words: never "ladder" as a word of its own. Since 1.1.2 (the owner's decision 1 of
            # 2026-12-21) the Ladder is the one rank editor, so Changes may name that page, as "the Ladder"
            h = re.sub(r"<nav\b.*?</nav>", " ", h, flags=re.S)
            self.assertNotRegex(visible(h), r"\bladder", re.findall(r".{40}ladder.{20}", visible(h)))
            self.assertNotRegex(" ".join(re.findall(r"aria-label='([^']*)'", h)), r"\bladder")

    def test_the_note_on_ranks_settings_and_setup(self):
        self.assertIn("this tool's ranking of release groups, best first", S.LADDER_NOTE)
        self.assertIn("<a href='/tiers'>Ranks</a>", S.LADDER_NOTE)
        self.assertIn(S.LADDER_NOTE_HERE, S.render_tiers({}))           # on Ranks itself, no "see Ranks" (1.0.6 M26)
        self.assertIn(S.LADDER_NOTE, S.MODE_HELP)                              # Settings → Libraries
        self.assertIn(S.LADDER_NOTE, S.kinds_help(pick=False))                 # the wizard's types
        g = dict(S.GLOSSARY)["Ladder"]
        self.assertIn("ranking of release groups and encoders, best first", g)


class LibrariesTabNote(PR.Base):
    def test_settings_libraries_page_has_the_note(self):
        code, body, _ = self.req("GET", "/settings?tab=libraries", self.html(self.ck))
        self.assertEqual(code, 200)
        self.assertIn(S.LADDER_NOTE, body.decode())


class Bulk(PR.Base):
    def tiered(self):
        return next(n for n, i in self.file()["instances"].items() if i.get("mode") == "tiered")

    def setUp(self):
        super().setUp()
        self.inst = self.tiered()
        self.pd = {"libraries": [], "foreign": [dict(f, instance=self.inst) for f in SIX] + [
            dict(foreign("HD Bluray Tier 01", GROUPS, 1700), instance=self.inst)]}
        p = mock.patch.object(S.Service, "plan_details", lambda s: self.pd)
        p.start()
        self.addCleanup(p.stop)

    def staged(self):
        return {e["key"]: e["choice"] for e in self.svc.pending_edits() if e.get("kind") == "fmtkeep"}

    def test_recommended_is_worked_out_on_the_server(self):
        # a form that names choices or formats of its own is ignored: only the plan's recommendations are staged
        code, _, h = self.post(S.FMTKEEP_POST, {"all": "recommended", "choice": "zero", "name": "MP4"})
        self.assertEqual(code, 303)
        self.assertIn("msg=", h["Location"])
        self.assertTrue(h["Location"].endswith("#formats"))
        want = dict.fromkeys((f["name"] for f in SIX), "keep")
        want["HD Bluray Tier 01"] = "zero"
        self.assertEqual(self.staged(), want)
        self.assertIn("6 kept scored as they are, 1 to stop scoring", self.flash(h))
        code, _, h = self.post(S.FMTKEEP_POST, {"all": "recommended"})          # nothing left: refused, says so
        self.assertIn("error=", h["Location"])
        self.assertIn("nothing left to decide", self.flash(h))

    def test_a_chosen_format_is_left_alone(self):
        self.post(S.FMTKEEP_POST, {"instance": self.inst, "name": "HD Bluray Tier 01", "choice": "keep"})
        self.post(S.FMTKEEP_POST, {"instance": self.inst, "all": "recommended"})
        self.assertEqual(self.staged()["HD Bluray Tier 01"], "keep")

    def test_a_press_lands_on_its_row(self):
        code, _, h = self.post(S.FMTKEEP_POST, {"instance": self.inst, "name": "PMTP - Islanders", "choice": "keep"})
        a = f"fmt-{S.fmt_slug(self.inst)}-3"
        self.assertTrue(h["Location"].endswith("#" + a), h["Location"])
        self.assertIn("at=" + a, h["Location"])
        self.assertIn("PMTP - Islanders", self.flash(h))
        self.assertIn("keep it scored as it is", self.flash(h))


class ToolFingerprint(unittest.TestCase):
    def tool(self, **over):
        t = {"version": "1.0.2", "sha": T.sha256_file(T.TOOL_PATH)[:16], "data": S.IMAGE_TIERS,
             "data_sha": T.sha256_file(S.IMAGE_TIERS)[:16], "data_version": 1, "rank_moves": None}
        t.update(over)
        return t

    def test_same_is_current_and_old_plans_fail_open(self):
        self.assertEqual(S.plan_tool_moved(self.tool()), "")
        self.assertEqual(S.plan_tool_moved(None), "")
        self.assertEqual(S.plan_tool_moved({"version": "1.0.2"}), "")         # no fingerprint: apply still checks

    def test_another_version_is_stale_with_both_versions(self):
        why = S.plan_tool_moved(self.tool(sha="0" * 16))
        self.assertEqual(why, f"Optimizearr was updated (1.0.2 → {T.VERSION}) after this plan was made")
        pl = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": [], "stale": True, "tool_moved": why}
        cs = changes_cs(plan=pl, plan_details=PD, simulate=SIM, apply_command=None)
        self.assertEqual(S.plan_freshness(cs, pl)[2], why + ". Run plan again before you apply.")
        self.assertTrue(S.plan_out_of_date(cs, pl))
        h = S.render_changes(cs, CHOICES)
        self.assertNotIn("<button class=pri>Apply…</button>", h)
        self.assertIn("Optimizearr was updated (1.0.2 → ", h)

    def test_other_rank_data_is_stale(self):
        why = S.plan_tool_moved(self.tool(data_sha="0" * 16))
        self.assertTrue(why.startswith("the rank data changed"), why)

    def test_apply_names_the_part(self):
        words = S.apply_words("STOP: this plan was made with a different tool (1.0.2 -> 1.0.3). Run plan again.")
        self.assertIn("Optimizearr was updated (1.0.2 → 1.0.3) after this plan was made", words)
        self.assertIn("the rank data changed (v1 → v2)", S.apply_words(
            "STOP: this plan was made with a different rank data (v1 -> v2). Run plan again."))
        self.assertIn("the settings changed", S.apply_words(
            "STOP: this plan was made with a different config. Run plan again."))
        self.assertIn("the settings or the Keep / Efficient lists changed", S.apply_words(
            "STOP: this plan was made with a different config or overlay. Run plan again."))


class ApplyNamesThePart(I.Integration):
    def plan_file(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        return out.split("plan file: ")[1].split()[0]

    def edit_plan(self, path, fn):
        with open(path) as fh:
            p = json.load(fh)
        fn(p)
        with open(path, "w") as fh:
            json.dump(p, fh)

    def test_tool_and_rank_data_and_config(self):
        cases = ((lambda p: p["tool"].update(sha="0" * 16, version="1.0.2"),
                  f"different tool (1.0.2 -> {T.VERSION})"),
                 (lambda p: p.update(desired_hash="x") or p["tool"].update(data_sha="0" * 16, data_version=0),
                  "different rank data (v0 -> v"),
                 (lambda p: p.update(desired_hash="x") or p["parts"].update(config="x"), "different config."),
                 (lambda p: p.update(desired_hash="x") or p["parts"].update(overlay="x"), "different overlay."),
                 (lambda p: (p.update(desired_hash="x"), p.pop("parts"), p["tool"].update(config_sha="0" * 16)),
                  "different config."),
                 (lambda p: p.update(desired_hash="x") or p.pop("parts"), "different config or overlay."))
        for fn, want in cases:
            path = self.plan_file()
            self.edit_plan(path, fn)
            with self.assertRaises(T.Abort) as cm:
                self.run_cmd(T.cmd_apply, planfile=path)
            self.assertIn(want, str(cm.exception))
        self.assertEqual(self.radarr.writes, [])


class Running(unittest.TestCase):
    def test_apply_running_is_work_not_a_warning(self):
        h = S.render_apply_state({"running": True, "started": "2026-12-10T10:05:00"})
        self.assertIn("<div class=running role=status>", h)
        self.assertIn("backups → write → check what was written → config check", h)
        self.assertIn("started <time title=", h)
        self.assertNotIn("warn", h)
        self.assertIn("@media (prefers-reduced-motion:reduce){span.spin{animation:none", S.CSS)

    def test_the_page_while_apply_runs(self):
        h = page(apply={"running": True, "started": "2026-12-10T10:05:00"})
        top = h[:h.index("<section id=staged")]
        self.assertIn("Apply is running…", top)
        self.assertIn("<a href='#apply'>See step 3</a>", top)
        self.assertNotIn("marked ⚠: read", top)
        self.assertNotIn("<button class=pri>Apply…</button>", h)
        self.assertNotIn("Apply… is at the top", h)
        step2 = h[h.index("<section id=plan"):h.index("<section id=apply")]
        self.assertNotIn("action='/changes/plan'", step2)
        self.assertIn("Run plan waits for Apply to finish.", step2)

    def test_the_page_while_a_plan_runs(self):
        h = page(pl={"running": True, "started": "2026-12-10T10:05:00"})
        step2 = h[h.index("<section id=plan"):h.index("<section id=apply")]
        self.assertIn("class='step st-run'", step2)
        self.assertNotIn("✓", step2)
        self.assertIn("<div class=running role=status>", step2)
        self.assertNotIn("class=warn", step2[:step2.index("</div></div>")])
        self.assertIn("<details class='old prevplan'><summary class=mut>From the previous plan (", step2)
        self.assertLess(step2.index("From the previous plan"), step2.index("<details class=planlib>"))
        # after a staged change too: the ring is the running one, never the amber out-of-date one
        h = page([{"kind": "move", "group": "X", "tier": "t1"}], pl={"running": True})
        step2 = h[h.index("<section id=plan"):h.index("<section id=apply")]
        self.assertIn("class='step st-run'", step2)
        self.assertNotIn("st-stale", step2)
        self.assertIn("section.st-run .stn{border-color:var(--sky);color:var(--sky)}", S.CSS)

    def test_applied_with_a_check_failed_is_not_a_red_failed(self):
        ap = {"at": "2026-12-10T10:05:00", "by": "page", "rc": 1,
              "summary": "POST-APPLY CHECKS FAILED: lib-a: re-plan after apply still shows 1 change(s) (not "
                         "idempotent); lib-b: re-plan after apply still shows 1 change(s) (not idempotent)"}
        h = S.render_apply_state(ap)
        self.assertIn("<span class='pill p-warn'>applied, check found something</span>", h)
        # 1.0.9 item 17: each thing found on its own line, Run plan again the button with its hint
        self.assertIn("Applied, but a check after it found 2 things:<ul class=sc-sub><li>lib-a", h)
        self.assertIn("Run plan again</button></form> <span class=mut>to see whether they", h)
        self.assertIn("<a href='/backups'>Undo an apply</a>", h)
        self.assertNotIn("class=bad", h)
        self.assertNotIn("--understood", h.split("<details")[0])
        h = S.render_apply_state({"at": "2026-12-10T10:05:00", "by": "page", "rc": 1,
                                  "summary": "STOPPED on lib-a: HTTP 400"})
        self.assertIn("<span class='pill p-bad'>failed</span>", h)
        self.assertEqual(S.summary_of(["--- applying lib-a", "POST-APPLY CHECKS FAILED:", "  - lib-a: x",
                                       "restore with: python3 arrtool.py restore /b --apply --understood"]),
                         "POST-APPLY CHECKS FAILED: - lib-a: x")
        self.assertIn("found 1 thing: lib-a: x.", S.apply_words("POST-APPLY CHECKS FAILED: - lib-a: x"))


class PlanRefusedDuringApply(PR.Base):
    def test_no_plan_while_apply_runs(self):
        self.svc.running = "apply"
        try:
            code, _, h = self.post("/changes/plan", {})
        finally:
            self.svc.running = None
        self.assertIn("error=", h["Location"])
        self.assertIn("Apply is running", self.flash(h))
        self.assertNotIn("plan", self.svc.queue)


class SlowSizes(I.Integration):
    """an arr that serves its cached quality definitions for the first reads after PUT /qualitydefinition/update"""
    def lagging(self, arr, reads):
        get, put = arr.get, arr.put
        state = {"old": None, "left": 0}

        def put_(path, body, *a, **kw):
            if path == "/qualitydefinition/update":
                state["old"], state["left"] = copy.deepcopy(arr.qdefs), reads
            return put(path, body, *a, **kw)

        def get_(path, *a, **kw):
            if path == "/qualitydefinition" and state["left"] > 0:
                state["left"] -= 1
                return copy.deepcopy(state["old"])
            return get(path, *a, **kw)
        arr.get, arr.put = get_, put_

    def apply(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        waits = []
        with mock.patch.object(T, "_settle_sleep", waits.append):
            rc, out = self.run_cmd(T.cmd_apply, planfile=out.split("plan file: ")[1].split()[0])
        return rc, out, waits

    def test_apply_passes_once_the_read_back_catches_up(self):
        self.lagging(self.radarr, 2)
        rc, out, waits = self.apply()
        self.assertEqual(rc, 0, out)
        self.assertEqual(waits, [1, 2])
        self.assertIn("size floors read back after 3 s", out)
        self.assertIn("APPLY OK", out)

    def test_never_catching_up_fails_with_the_clear_words(self):
        self.lagging(self.radarr, 1000)
        rc, out, waits = self.apply()
        self.assertEqual(rc, 1)
        self.assertIn("size floors not visible yet after 15 s", out)
        self.assertIn("POST-APPLY CHECKS FAILED", out)
        self.assertEqual(sum(waits), 30)                  # the write's read-back and the check's: bounded, 15 s each
        self.assertEqual([w for w in self.radarr.writes if "qualitydefinition" in str(w)].__len__(),
                         1)                               # the check never writes again
        words = S.apply_words(S.summary_of(out.splitlines()))
        self.assertTrue(words.startswith("Applied, but a check after it found 1 thing: radarr"), words)


class NothingLeftToApply(unittest.TestCase):
    def st(self, nothing):
        return {"plan_nothing_left": nothing, "jobs": {"verify": {"run_now": True}}}

    def test_setup_offers_the_config_check(self):
        h = S.setup_action("VERIFY PASSED", self.st(True))
        self.assertIn("Nothing left to apply: run the config check to finish this step.", h)
        self.assertIn("name='job' value='verify'", h)
        self.assertIn("name='back' value='/setup'", h)
        h = S.setup_action("VERIFY PASSED", {"plan_nothing_left": True, "jobs": {"verify": {"run_now": True,
                                                                                           "running": True}}})
        self.assertIn("<a href='/system/tasks'>Tasks →</a>", h)
        self.assertEqual(S.setup_action("VERIFY PASSED", self.st(False)),
                         "<a href='/changes'>Review the plan on Changes →</a>")

    def test_changes_step_3_offers_it_too(self):
        pd = dict(PD, libraries=[dict(x, changes=0) for x in PD["libraries"]], foreign=[])
        h = page(pd=pd, verify_needed=True, verify_job={"run_now": True})
        step3 = h[h.index("<section id=apply"):]
        self.assertIn("Nothing left to apply: run the config check", step3)
        self.assertIn("name='job' value='verify'", step3)
        self.assertNotIn("Apply… is at the top", step3)
        h = page(pd=pd, verify_needed=False)
        self.assertNotIn("run the config check", h)

    def test_service_knows_a_plan_with_nothing_left(self):
        svc = S.Service.__new__(S.Service)
        svc.plan_result = {"at": "x", "rc": 0, "edits": [], "file": None}
        svc.pending_edits = lambda: []
        svc.plan_tool_moved = lambda: ""
        svc.plan_details = lambda: {"libraries": [{"instance": "r", "changes": 0}], "deletes": []}
        self.assertTrue(svc.plan_nothing_left())
        svc.plan_details = lambda: {"libraries": [{"instance": "r", "changes": 3}], "deletes": []}
        self.assertFalse(svc.plan_nothing_left())
        svc.pending_edits = lambda: [{"kind": "move"}]
        self.assertFalse(svc.plan_nothing_left())


class X264Step(unittest.TestCase):
    def test_three_states(self):
        clean = S.x264_step_words([], {}, True)
        self.assertTrue(clean.startswith("Your file names already carry the codec (last audit: no x264 file without "
                                         "x264, h264 or AVC in its name), so this is safe to turn on"), clean)
        some = S.x264_step_words([], {"lib-a": 12}, True)
        self.assertIn("12 x264 files with no x264, h264 or AVC in the name (lib-a)", some)
        self.assertIn("rename them on Naming fix first", some)
        none = S.x264_step_words([], {}, False)
        self.assertTrue(none.startswith("Run the audit first to see how many files it affects"), none)
        self.assertTrue(S.x264_step_words(["lib-a"], {}, True).startswith("after the naming fix"))
        st = {"checklist": [["x264 text required", False, none]], "jobs": {"audit": {"run_now": True}}}
        h = S.setup_action("x264 text required", st)
        self.assertIn("name='job' value='audit'", h)
        self.assertIn("require_x264_text", h)
        st = {"checklist": [["x264 text required", False, clean]], "jobs": {"audit": {"run_now": True}}}
        self.assertNotIn("value='audit'", S.setup_action("x264 text required", st))
        self.assertIn("once your file names carry the codec (Setup says whether they do)",
                      S.DECISION_WORDS["require_x264_text"][1])


class FromSetup(unittest.TestCase):
    def test_a_known_decision_gets_one_focused_card(self):
        h = S.render_changes(changes_cs(), CHOICES, pick="require_x264_text")
        step1 = h[h.index("<section id=staged"):h.index("<section id=plan")]
        card = step1[step1.index("<div class=focuscard"):]
        card = card[:card.index("</div>")]
        self.assertIn("From Setup: turn on Require x264 in the name", card)
        self.assertEqual(card.count("<button"), 1)
        self.assertIn(">Stage it</button>", card)
        self.assertIn("name='key' value='require_x264_text'", card)
        self.assertIn("name='enabled' value='on'", card)
        # cr2 H1: Setup's card goes on to Run plan (then=plan), so it stays a form a person submits, never in place
        self.assertEqual(S._hidden_fields(card).get("then"), "plan")
        self.assertNotIn("data-inplace", S.inplace_forms(card + "</div>"))
        self.assertIn("Then Run plan, then Apply… (steps 2 and 3).", card)
        self.assertIn("<details class=hfold><summary>Other changes you can stage</summary>", step1)
        self.assertLess(step1.index("focuscard"), step1.index("Other changes you can stage"))

    def test_an_unknown_decision_is_the_normal_page(self):
        for pick in ("nope", "<b>x</b>", None):
            h = S.render_changes(changes_cs(), CHOICES, pick=pick)
            self.assertNotIn("focuscard", h)
            self.assertIn("<summary>Add a change</summary>", h)
            self.assertNotIn("&lt;b&gt;x", h)

    def test_rows_say_they_stand_alone_and_name_themselves(self):
        h = S.render_changes(changes_cs(), CHOICES)
        self.assertIn("Each row stages one kind of change on its own. Use only the one you need.", h)
        for lab in ("Stage the score override", "Stage the decision"):
            self.assertIn(f"aria-label='{lab}'", h)
        # 1.1.2: a group move is staged only on the Ladder; Changes' row links there
        self.assertNotIn("aria-label='Stage the group move'", h)
        self.assertIn("<p class='frow mvlad'><b>Move a group</b> <a href='/ladder", h)
        self.assertIn(">Stage it on Changes →</a>", S.setup_action("x264 text required", {"jobs": {}}))


class FromSetupPost(PR.Base):
    def test_stage_it_lands_on_step_2(self):
        code, _, h = self.post("/changes/decision", {"key": "require_x264_text", "enabled": "on", "then": "plan"})
        self.assertEqual(code, 303)
        # 1.1.2 (S02-R2-01): it lands at the top, where the strip says the result
        self.assertTrue(h["Location"].startswith("/changes?at=plan&msg="), h["Location"])
        # 1.1.2 (F3-01): the plan runs by itself after a stage press
        self.assertEqual(self.flash(h), "Staged: Require x264 in the name. Planning now (only reads Radarr and "
                                        "Sonarr): Changes reloads when it is done, then Apply…")


class ApplyConfirm(unittest.TestCase):
    NAMES = ["x264 Tier 1", "x264 Tier 2", "x264 Tier 3", "x264 Bluray source", "Large x264 (other group)"]

    def lib(self, n, names=None):
        return {"instance": n, "changes": 5, "updated_names": list(names or self.NAMES),
                "summary": {"created": 0, "adopted": 0, "updated": 5, "deleted": 0, "profiles": 0, "moves": 0,
                            "other": 0}}

    def test_one_staged_decision_leads_and_formats_are_named(self):
        e = {"kind": "decision", "key": "require_x264_text", "enabled": "on"}
        pd = {"libraries": [self.lib(f"lib-{i}") for i in range(7)], "foreign": SIX}
        h = S.apply_confirm_text({"plan": ""}, pd, {}, staged=[e])
        self.assertIn("<h2>Apply Require x264 in the name (35 changes in 7 libraries)?</h2>", h)
        self.assertIn("<b>You staged:</b></p><ul class=alist><li>Turn on: Require x264 in the name</li>", h)
        self.assertLess(h.index("You staged"), h.index("Plan is current"))
        # 1.0.9 item 17: the counts, then the names on a line of their own as chips
        self.assertIn("<b>In each of the 7 libraries</b> (lib-0, lib-1, lib-2, lib-3, lib-4, lib-5, lib-6): 5 formats "
                      "updated<div class=sc-names>Updated: <ul class=sc-chips><li><span class=chip>x264 Tier 1</span>"
                      "</li>", h)
        self.assertIn("<span class=chip>Large x264 (other group)</span>", h)
        self.assertEqual(h.count("<li><b>"), 1)
        self.assertEqual(h.count("<span class=chip>"), 5)
        self.assertNotIn("<table", h)                                       # no foreign-formats table
        self.assertNotIn("class=warn", h)
        self.assertIn("<p class=mut>6 formats you didn&#x27;t build stay as they are (you can decide them on "
                      "Changes).", h.replace("didn't", "didn&#x27;t"))

    def test_different_libraries_keep_their_own_lines_and_long_lists_fold(self):
        many = [f"F{i}" for i in range(9)]
        pd = {"libraries": [self.lib("lib-a"), self.lib("lib-b", many)]}
        h = S.apply_confirm_text({"plan": ""}, pd, {})
        # nothing staged: the counts title; a name's hyphen never breaks (U+2011)
        self.assertIn("<h2>Apply 10 changes to lib\u2011a, lib\u2011b?</h2>", h)
        self.assertIn("<li><b>lib-b</b>: 5 formats updated<div class=sc-names>Updated: <ul class=sc-chips>", h)
        lib_b = h[h.index("<b>lib-b</b>"):]
        self.assertIn("<span class=chip>F5</span></li><li><span class=chip>and 3 more</span>", lib_b)
        self.assertNotIn(">F6<", lib_b)
        self.assertNotIn("You staged", h)


MOVER_UNSET = {"guard": "mover", "state": "wait", "detail": "cannot read the mover: connection.mover_pid is not set"}


class SafetyCheckFix(unittest.TestCase):
    def guards(self, *extra):
        return [{"guard": "cache", "state": "ok", "detail": "12% used"}, MOVER_UNSET,
                {"guard": "parity", "state": "ok", "detail": "no check running"}] + list(extra)

    def test_setup_step_9_names_the_one_open_check(self):
        h = S.setup_action("guards working", {"guards": self.guards()})
        self.assertIn("<a class=btn href='/settings?tab=general#guard-mover'>Fix the mover check →</a>", h)
        self.assertIn("<span class=stacts>", h)
        self.assertIn("<a href='/search#safety'>See them on Upgrade search</a>", h)
        self.assertNotIn("Set them up", h)
        words = S.guard_choices_words("mover")
        self.assertIn("Either: Mount /var/run in the container's template, then pick Check it, reading: "
                      "/host/run/mover.pid; or: Pick This server has none (the search then doesn't pause while the "
                      "mover runs).", words)
        # two open: the general button
        two = self.guards()
        two[0] = dict(MOVER_UNSET, guard="cache", detail="cannot read the cache: connection.cache_path is not set")
        self.assertIn(">Set them up →</a>", S.setup_action("guards working", {"guards": two}))

    def test_upgrade_search_rows_link_to_their_fix(self):
        h = S.render_safety(self.guards(), {})
        row = h[h.index("<tr><td>mover</td>"):]
        row = row[:row.index("</tr>")]
        self.assertIn("href='/settings?tab=general#guard-mover'", row)
        self.assertIn(">Fix it →</a>", row)
        self.assertEqual(h.count("Fix it →"), 1)                  # not on the checks that read fine

    def test_safety_checks_are_their_own_section(self):
        v = {"method": "local", "host_guards": S.host_guard_conf({}),
             "guard_state": {"mover": MOVER_UNSET}}
        h = S.render_host_guards_form(v)
        self.assertTrue(h.startswith("<section id=safety-checks><h2>Safety checks</h2>"), h[:80])
        self.assertTrue(h.endswith("</section>"))
        fs = h[h.index("<fieldset class=hguard id=guard-mover>"):]
        self.assertLess(fs.index("Now:"), fs.index("type=radio"))
        for g in ("cache", "parity"):
            self.assertIn(f"<fieldset class=hguard id=guard-{g}>", h)
        self.assertIn("fieldset.hguard:target{", S.CSS)
        conn = S.render_connection_form(dict(v, method="local"))
        self.assertLess(conn.index("</section>"), conn.index("<section id=safety-checks>"))


class Mounted:
    """container_has / container_readable answered from a set of paths, not the test machine's disk"""
    def __init__(self, *paths):
        self.paths = set(paths)

    def __enter__(self):
        self.old = S.container_has, S.container_readable
        S.container_has = lambda p: p in self.paths
        S.container_readable = lambda p: p in self.paths
        return self

    def __exit__(self, *a):
        S.container_has, S.container_readable = self.old


def guard_view(**kw):
    return dict({"method": "local", "host_guards": S.host_guard_conf({}), "guard_state": {"mover": MOVER_UNSET}}, **kw)


class SafetyCheckValues(unittest.TestCase):
    def fieldset(self, h, g):
        f = h[h.index(f"<fieldset class=hguard id=guard-{g}>"):]
        return f[:f.index("</fieldset>")]

    def test_prefilled_when_its_folder_is_mounted(self):
        with Mounted("/host/run", "/host/cache", "/proc/mdstat"):
            h = S.render_host_guards_form(guard_view())
        mv = self.fieldset(h, "mover")
        self.assertIn("name=p_mover size=28 maxlength=250 value='/host/run/mover.pid'", mv)
        self.assertIn("/host/run is mounted ✓", mv)
        self.assertNotIn("Usual value", mv)
        self.assertIn("> <span>Check it, reading:</span></label>", mv)
        self.assertIn("This server has none (the search won't wait for it)", mv)

    def test_not_mounted_says_the_template_step_and_the_usual_value(self):
        with Mounted("/host/cache"):
            h = S.render_host_guards_form(guard_view())
        mv = self.fieldset(h, "mover")
        self.assertIn("value=''", mv)
        self.assertNotIn("placeholder=", mv)                 # a gray placeholder never stands in for a value
        self.assertIn("Usual value: <code>/host/run/mover.pid</code>", mv)
        self.assertIn("/host/run isn&#x27;t mounted in this container: on Unraid, Docker → optimizearr → Edit → Show "
                      "more settings → Host /var/run → /var/run, Apply. Then come back and Save with "
                      "/host/run/mover.pid", mv.replace("isn't", "isn&#x27;t"))
        self.assertIn("/proc/mdstat isn", self.fieldset(h, "parity"))
        self.assertIn("/host/cache is mounted ✓", self.fieldset(h, "cache"))

    def test_a_check_that_reads_fine_has_no_mount_advice_and_a_waiting_one_is_amber(self):
        # K8: "OK: cache is 41% full" never sits beside "/host/cache isn't mounted"; a check that makes the upgrade
        # search wait is an amber line
        conf = S.host_guard_conf({"connection": {"cache_pool": "/mnt/cache", "mdstat": "/proc/mdstat"}})
        st = {"cache": {"state": "ok", "detail": "cache is 41% full, 1,123 GB free"},
              "parity": {"state": "ok", "detail": "idle"}, "mover": MOVER_UNSET}
        with Mounted():
            h = S.render_host_guards_form(guard_view(host_guards=conf, guard_state=st))
        ca, pa, mv = self.fieldset(h, "cache"), self.fieldset(h, "parity"), self.fieldset(h, "mover")
        self.assertIn("<p class=help>Now: OK: cache is 41% full", ca)
        self.assertNotIn("mounted", ca)
        self.assertNotIn("/proc/mdstat isn", pa)
        self.assertIn("<p class='help warn'>Now: no path set yet, so the upgrade search waits.", mv)
        self.assertIn("/host/run isn&#x27;t mounted", mv)             # its fix stays under it
        self.assertIn("p.help.warn{color:var(--warn)}", S.CSS)

    def test_a_saved_path_is_kept_and_a_skipped_row_isnt_prefilled(self):
        conf = S.host_guard_conf({"connection": {"mover_pid": "/elsewhere/mover.pid"},
                                  "sweep": {"skip_guards": ["cache"]}})
        with Mounted("/host/run", "/host/cache"):
            h = S.render_host_guards_form(guard_view(host_guards=conf))
        self.assertIn("value='/elsewhere/mover.pid'", self.fieldset(h, "mover"))
        self.assertIn("name=p_cache size=28 maxlength=250 value=''", self.fieldset(h, "cache"))


class FoldersHelp(unittest.TestCase):
    ROOTS = ["/data/movies", "/data/tv", "/data/anime"]

    def test_explains_with_an_example(self):
        with Mounted():
            h = S.render_folders_form({"storage": None})
        self.assertIn("Left: the folder as Radarr/Sonarr see it (their Root Folders, e.g. /data).", h)
        self.assertIn("Example: <code>/data = /host/media</code>", h)
        self.assertNotIn("placeholder=", h)                  # a gray example in the box looks filled in
        # E35: a short label; the sentence it was is its help line
        self.assertIn("<label>Folder paths <textarea", h)
        self.assertIn("One line per folder: Radarr/Sonarr&#x27;s path = this container&#x27;s path.", h)

    def test_safety_checks_one_fact_a_line(self):
        h = S.render_host_guards_form({"method": "static"})
        self.assertIn("<li>Static connection: Unraid&#x27;s cache, mover and parity checks don&#x27;t run.</li>", h)
        self.assertIn("still pause searches.</li>", h)
        self.assertNotIn("; ", S.arrtool.STATIC_GUARDS_WORDS)

    def test_connection_says_what_appdata_is(self):
        h = S.render_connection_form({})
        self.assertIn("The appdata folder is where Unraid keeps each container's own settings", h)

    def test_suggestion_when_media_is_mounted(self):
        self.assertEqual(S.folder_suggestion(self.ROOTS), "/data = /host/media")
        self.assertEqual(S.folder_suggestion(["/movies", "/tv"]), "")       # two tops: no single line to offer
        with Mounted("/host/media"):
            h = S.render_folders_form({"storage": None, "arr_roots": self.ROOTS})
            self.assertIn("href='/settings?tab=general&amp;folders_suggest=1#folders'>Use the suggestion: "
                          "/data = /host/media</a>", h)
            self.assertIn("></textarea>", h)                                # nothing filled until asked
            h = S.render_folders_form({"storage": None, "arr_roots": self.ROOTS, "folders_suggest": True})
            self.assertIn(">/data = /host/media</textarea>", h)
            self.assertIn("press Save folders… to keep it", h)
            self.assertIn("<button>Save folders…</button>", h)              # M32 (1.0.6): scoped Save

    def test_no_suggestion_link_when_media_isnt_mounted(self):
        with Mounted():
            h = S.render_folders_form({"storage": None, "arr_roots": self.ROOTS, "folders_suggest": True})
        self.assertNotIn("folders_suggest=1", h)
        self.assertIn("/host/media isn&#x27;t mounted".replace("&#x27;", "'"), h)
        self.assertIn("Media share (read-only)", h)
        self.assertIn("></textarea>", h)

    def test_each_saved_line_is_checked(self):
        with Mounted("/host/media"):
            h = S.render_folders_form({"storage": {"path_map": {"/data": "/host/media", "/other": "/host/x"}}})
        self.assertIn("<code>/data = /host/media</code>: <span class=ok>exists and is readable ✓</span>", h)
        # K8: amber, with the next step, not a red cross
        self.assertIn("<code>/other = /host/x</code>: <span class=warn>this container can't see /host/x. Add it "
                      "to the template (Docker → optimizearr → Edit → Show more settings → Media share (read-only)) or "
                      "fix the right-hand side.</span>", h)
        self.assertNotIn("missing ✗", h)


class FoldersSuggestGet(PR.Base):
    def test_the_suggest_link_is_a_get_that_only_fills_the_box(self):
        code, body, _ = self.req("GET", "/settings?tab=general&folders_suggest=1", self.html(self.ck))
        self.assertEqual(code, 200)
        self.assertIn("<section id=folders>", body.decode())


if __name__ == "__main__":
    unittest.main()
