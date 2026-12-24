"""1.0.4 UX, package P06: Ranks, What if, Dictionarry and Templates advice.

- 4.3: the suggested LQ rank reads "LQ, blocked (never grabbed)" everywhere; its Stage button says "Stage: block this
  group".
- 4.4 / 5.24 / 7.30: a group chip opens What if with the group's current rank picked and marked "(now)"; the same rank
  again says "Nothing would change" with no Stage; the sidebar link's intro shows; the ranks are grouped by the
  libraries whose ladder uses them, with a line on the rows that can't be picked.
- 4.F13: a move into a rank that excludes the group by name (Tigole into QxR) drops it from that exclude list, so its
  files land in that rank and in no second one; laid on from rank-moves.json it does the same. A move that would
  leave an x265 rank with no group (it would then match every x265 release) is refused in words.
- 1.F51 / 1.F76 / 7.F25: every rank a file matches is listed and two stacking are warned about; "and N more not
  listed"; grab dates and the Dictionarry check time in words.
- 3.F21: a ladder entry What if can't take (de[42]) is no chip link; the refusal is in plain words.
- 4.13 / 6.19: Add a change: the decision picker starts blank and says what each decision is now; the score list
  shows each default and the overrides set now; one rank order; Stage move / Stage score / Stage decision.
- 4.15 / 4.16: new release groups leave codec and language tags out, most grabbed first, ranks of the right codec
  only, "leave it unranked"; Tasks links its findings to To fix; Suggested ranks lists grabbed groups first and folds
  the never-grabbed and word-like names without Stage buttons.
- 4.F6 / 7.5+ext: Dictionarry's "take it out of LQ" button says what it stages, each row links What if, and "yours:"
  is in rank names.
- 4.F16 / 4.F17 / 7.F6 / 7.29 / 4.F29: Templates' score range and a one-line refusal; size presets say once why they
  can't be staged, warn on anime presets for other libraries and note Managed's size floor; the .NET fold in plain
  words; the templates job says it downloads from GitHub."""
import copy
import html as _html
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_whatif as WI  # noqa: E402
import test_trash_formats as TF  # noqa: E402
from test_ux_changes_settings import changes_cs  # noqa: E402

def text(h):
    h = re.sub(r"</?(?:p|li|ul|ol|tr|td|th|h2|section|details|summary|div|option|optgroup)\b[^>]*>", " ", str(h))
    return " ".join(_html.unescape(re.sub(r"<[^>]+>", "", h)).split())


def model():
    return T.Model(config_path=C.I.CONFIG, need_overlay=False)


class LqWords(unittest.TestCase):
    """4.3"""
    def test_one_label_and_the_stage_button_says_block(self):
        self.assertEqual(T.SUGGEST_LABELS["lq"], "LQ, blocked (never grabbed)")
        self.assertEqual(S.TIER_LABELS["lq"], "LQ, blocked (never grabbed)")
        self.assertEqual(S.rank_pos_words(["lq_groups"]), "LQ, blocked (never grabbed)")
        self.assertEqual(S.rank_pos_words(["lq_soft"]), "LQ, last resort")
        rows = [{"group": "Kxzbad", "tier": "lq", "source": "TRaSH", "second": None, "grabs": 3, "staged": None}]
        h = S.suggested_ranks_html(rows, ladder="radarr")              # 1.1.2: the Ladder's list stages
        self.assertIn(">Stage: block this group</button>", h)
        self.assertIn("LQ, blocked (never grabbed) (TRaSH)", h)
        self.assertNotIn("low quality", h)
        self.assertEqual(S.DICT_STAGE["dict_banned_ranked"][1], "Stage: block this group")
        self.assertEqual(S.new_group_stage("Kxz", {"suggest": "lq"})["label"], "Stage: block this group")
        r = {"files_at": "2026-12-01T00:00:00+00:00", "instances": {"radarr": {"counts": {"files_down": 2}}}}
        self.assertIn("score lower", S.whatif_lead(r, "Kxz", "lq"))
        self.assertIn("What if Kxz moved to LQ, blocked (never grabbed)",
                      S.render_whatif({"moves": [], "files_at": None, "grabs_at": None, "instances": {},
                                       "notes": []}, ["t1", "lq"], "Kxz", "lq"))


class Moves(unittest.TestCase):
    """4.F13 and the refusal of a move that empties an x265 rank"""
    @classmethod
    def setUpClass(cls):
        cls.m = model()

    def labels(self, mm, title):
        R = T.Builder(mm, "radarr").build()
        hit = T.evaluate(list(R["cfs"].values()), title, "radarr", group=T._parse_ctx(title)["group"])
        return T._ranks(hit, R), T._stacks(hit, R)

    def test_a_group_qxr_excludes_moves_into_qxr_and_scores_there_once(self):
        self.assertIn("Tigole", self.m.d["x265_tiers"]["qxr"]["exclude"])
        d = T.apply_moves(self.m.d, [("Tigole", "qxr")])
        self.assertNotIn("Tigole", d["x265_tiers"]["qxr"]["exclude"])
        self.assertIn("UTR", d["x265_tiers"]["qxr"]["exclude"])              # only the moved group leaves it
        self.assertIn("Tigole", self.m.d["x265_tiers"]["qxr"]["exclude"])     # pure
        new = copy.copy(self.m)
        new.d = d
        for t in ("Film.2010.1080p.BluRay.x265-Tigole", "Film (2010) (1080p BluRay x265 10bit AAC 5.1 Tigole)",
                  "Film (2010) (1080p BluRay x265 10bit AAC 5.1 Tigole) [QxR]"):
            self.assertEqual(self.labels(self.m, t), (["x265 Tier 6 (Tigole, DarQ, LSt, HONE)"], False), t)
            self.assertEqual(self.labels(new, t), (["x265 QxR"], False), t)       # in that rank, in no second one

    def test_rank_moves_file_gives_the_same(self):
        doc = T.new_rank_moves()
        T.set_rank_move(doc, self.m.d, "Tigole", "qxr")
        shipped = T.load_json(self.m.data_path, "tier data")
        laid, skipped = T.apply_rank_moves(shipped, doc)
        self.assertEqual(skipped, [])
        self.assertEqual(laid, T.apply_moves(shipped, [("Tigole", "qxr")]))
        self.assertEqual(T.rank_target(laid, "Tigole"), "qxr")

    def test_emptying_an_x265_rank_is_refused(self):
        why = T.move_refusal(self.m.d, "Sartre", "t1")
        self.assertIn("Sartre is the only group in x265 Sartre", why)
        self.assertIn("match every x265 release", why)
        self.assertIsNone(T.move_refusal(self.m.d, "Tigole", "qxr"))
        self.assertIsNone(T.move_refusal(self.m.d, "Prof", "prof"))         # where it is: nothing empties
        with self.assertRaises(T.Abort):
            T.what_if(self.m, [("Sartre", "t1")], state_dir=self.m.state_dir)
        # laid on from rank-moves.json: left out and said, never a stop
        doc = T.new_rank_moves()
        doc["moves"]["Sartre"] = {"to": "t1", "shipped": ["sartre", "midweb"]}
        laid, skipped = T.apply_rank_moves(T.load_json(self.m.data_path, "tier data"), doc)
        self.assertEqual(laid["x265_tiers"]["sartre"]["names"], ["Sartre"])
        self.assertEqual([(g, t) for g, t, _ in skipped], [("Sartre", "t1")])

    def test_the_cli_checks_moves_one_after_another(self):
        """four moves that each leave Tier 7 a group empty it together: refused at the last, as rank-moves.json is"""
        mid = ["dkore", "GRiMM", "TimeDistortion", "jmux"]
        self.assertEqual(self.m.d["x265_tiers"]["mid"]["names"], mid)
        for g in mid:
            self.assertIsNone(T.move_refusal(self.m.d, g, "none"))
        with self.assertRaises(T.Abort) as cm:
            T.what_if(self.m, [(g, "none") for g in mid], state_dir=self.m.state_dir)
        self.assertIn("jmux is the only group in x265 Tier 7", str(cm.exception))
        self.assertEqual(self.m.d["x265_tiers"]["mid"]["names"], mid)            # the model's data untouched
        doc = T.new_rank_moves()
        for g in mid:
            doc["moves"][g] = {"to": "none", "shipped": ["mid"]}
        laid, skipped = T.apply_rank_moves(T.load_json(self.m.data_path, "tier data"), doc)
        self.assertEqual(laid["x265_tiers"]["mid"]["names"], ["jmux"])
        self.assertEqual([g for g, _, _ in skipped], ["jmux"])

    def test_a_saved_move_left_out_says_so_on_ranks_in_use(self):
        """a move 1.0.3 saved that this version leaves out (Sartre -> LQ) reads 'not used' and why, not as live"""
        doc = T.new_rank_moves()
        doc["moves"]["Sartre"] = {"to": "lq", "shipped": ["sartre", "midweb"]}
        doc["moves"]["Tigole"] = {"to": "qxr", "shipped": ["tigole"]}
        rows = {r["group"]: r for r in T.rank_moves_rows(T.load_json(self.m.data_path, "tier data"), doc)}
        self.assertTrue(rows["Sartre"]["unused"])
        self.assertIn("only group in x265 Sartre", rows["Sartre"]["why"])
        self.assertFalse(rows["Tigole"]["unused"])
        self.assertIsNone(rows["Tigole"]["why"])
        h = _html.unescape(S.ranks_in_use_html("moves", None, moves={"rows": list(rows.values())}))
        sartre = h[h.index("<td>Sartre</td>"):]
        sartre = sartre[:sartre.index("</tr>")]
        self.assertIn("LQ, blocked (never grabbed) (not used)", sartre)
        self.assertIn("not used: Sartre is the only group in x265 Sartre", sartre)
        self.assertIn("The group stays on this version's rank", sartre)
        self.assertIn("Stage: this version's rank", sartre)
        tig = h[h.index("<td>Tigole</td>"):]
        self.assertNotIn("not used", tig[:tig.index("</tr>")])

    def test_every_rank_is_listed_and_a_stack_is_flagged(self):
        R = {"tier_cf": {"sartre": "x265 Sartre", "midweb": "x265 Tier 7 WEB"}}
        self.assertEqual(T._label({"x265 Sartre", "x265 Tier 7 WEB"}, R), "x265 Sartre + x265 Tier 7 WEB")
        self.assertTrue(T._stacks({"x265 Sartre", "x265 Tier 7 WEB"}, R))
        self.assertFalse(T._stacks({"x265 Sartre", "LQ"}, R))
        self.assertEqual(T._label({"Large x264 (other group)"}, R), "Large x264 (other group)")
        self.assertEqual(T._label(set(), R), "(no rank)")


def whatif_result(n_files=3, changed=None, stacked=0, grab_date="2026-12-01T10:00:00Z"):
    files = [{"title": f"Film {i}", "year": 2020, "season": None, "group": "Zed", "name": f"Film.{i}.x265-Zed",
              "profile": "HD", "from": "(no rank)", "to": "x265 QxR", "score_from": 0, "score_to": 3700}
             for i in range(n_files)]
    grabs = [{"title": "Grab.2024.x265-Zed", "group": "Zed", "date": grab_date, "from": "(no rank)",
              "to": "x265 QxR", "score_from": 0, "score_to": 3700}]
    return {"moves": [{"group": "Zed", "to": "qxr", "now": ["x264 list extra_t3", "lq_soft"]}],
            "files_at": "2026-12-01T00:00:00+00:00", "grabs_at": "2026-12-01T00:00:00+00:00", "notes": [],
            "instances": {"radarr": {"files": files, "grabs": grabs, "counts": {
                "files_up": n_files, "files_down": 0, "grabs_up": 1, "grabs_down": 0, "files_checked": n_files,
                "grabs_checked": 1, "files_changed": changed if changed is not None else n_files, "grabs_changed": 1,
                "files_stacked": stacked, "grabs_stacked": 0}}}}


class WhatIfRender(unittest.TestCase):
    """1.F51, 1.F76, 7.F25, 7.5+ext, 4.4 (same rank)"""
    def test_more_not_listed_dates_and_rank_names(self):
        h = S.render_whatif(whatif_result(3, changed=910), ["qxr", "t1", "lq", "none"], "Zed", "qxr")
        self.assertIn("The 3 files with the biggest change are listed, and 907 more not listed.", h)
        self.assertNotIn("2026-12-01T10:00:00Z", h)                          # the grab's date in words
        self.assertIn(S.when_text("2026-12-01T10:00:00Z"), _html.unescape(h))
        self.assertIn("Zed is now in: x264 Tier 3, LQ, last resort", _html.unescape(h))
        self.assertNotIn("extra_t3", h)
        self.assertNotIn("lq_soft", h)
        self.assertIn("Stage this move on the Ladder →", h)                 # 1.1.2: staged on the Ladder only

    def test_a_stack_is_warned_and_not_called_good_news(self):
        h = S.render_whatif(whatif_result(2, stacked=2), ["qxr", "t1"], "Zed", "qxr")
        self.assertIn("2 files and grabs would match two ranks at once", h)
        self.assertIn("but some only because they would match two ranks at once", h)
        self.assertNotIn("class='pri'>Stage this move", h)                   # a plain button, not the primary
        h = S.render_whatif(whatif_result(2), ["qxr", "t1"], "Zed", "qxr")
        self.assertNotIn("two ranks at once", h)

    def test_the_rank_it_has_says_nothing_would_change(self):
        r = whatif_result(0)
        r["instances"] = {}
        h = S.render_whatif(r, ["qxr", "t1"], "Zed", "qxr", now="qxr")
        self.assertIn("Nothing would change", h)
        self.assertIn("Zed is already in x265 QxR", h)
        self.assertNotIn("/changes/move", h)
        self.assertIn("x265 QxR · 3,700 (now)", h)

    def test_options_grouped_by_library(self):
        h = S.whatif_options(["prof", "qxr", "megusta", "t1", "t2", "t3", "lq", "none"], "qxr", "qxr",
                             [("radarr, radarr-disney", ["prof", "qxr"]), ("sonarr", ["qxr"])])
        self.assertEqual(h.count("<optgroup"), 4)
        # the shared ranks first, best first, then x264; each ladder's own; LQ and no rank last; each rank once
        self.assertTrue(h.startswith("<optgroup label='Every Managed library'><option value='qxr' selected>"), h)
        self.assertIn("<optgroup label='Only radarr, radarr-disney'><option value='prof'>", h)
        self.assertNotIn("Only sonarr", h)                                       # nothing of its own
        self.assertIn("<optgroup label='No library&#x27;s ladder uses these'><option value='megusta'>", h)
        self.assertTrue(h.endswith("<optgroup label='Blocked or no rank'><option value='lq'>LQ, blocked (never "
                                   "grabbed)</option><option value='none'>no rank (take it out)</option></optgroup>"))
        for t in ("prof", "qxr", "megusta", "t1", "t2", "t3", "lq", "none"):
            self.assertEqual(h.count(f"<option value='{t}'"), 1, t)
        self.assertEqual(h.count(" selected"), 1)
        self.assertEqual(h.count("(now)"), 1)
        self.assertLess(h.index("value='qxr'"), h.index("value='t1'"))
        flat = S.whatif_options(["prof", "t1"], "t1")
        self.assertNotIn("optgroup", flat)
        self.assertIn("<option value='t1' selected>", flat)
        form = S.whatif_form(["prof", "t1"], by_lib=[("radarr", ["prof"])])
        self.assertIn("can't be picked here: it takes its groups from the x264 ranks", _html.unescape(form))


class WhatIfPage(C.ServiceBase):
    """4.4, 5.24, 3.F21 and the move refusal, served"""
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}})
        m = T.Model(config_path=self.cpath, overlay_path=os.path.join(self.tmp, "overlay.json"))
        m.state_dir = self.cfg["state_dir"]
        T.write_snapshot(m, "snapshot-files.json.gz", WI.FILES)
        T.write_snapshot(m, "snapshot-grabs.json.gz", WI.GRABS)
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def get(self, path):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", path)
        r = c.getresponse()
        body = r.read().decode("utf-8")
        c.close()
        return r.status, body

    def test_sidebar_link_shows_the_intro(self):
        code, h = self.get("/what-if")
        self.assertEqual(code, 200)
        self.assertIn("Pick a release group and a rank to see which files would score up or down", h)
        self.assertIn("<optgroup label='Every Managed library'>", h)

    def test_a_chip_starts_on_the_current_rank(self):
        code, h = self.get("/what-if?group=Tigole")
        self.assertEqual(code, 200)
        self.assertIn("Tigole is now in: <b>x265 Tier 6 (Tigole, DarQ, LSt, HONE)</b>", h)
        self.assertIn("<option value='tigole' selected>x265 Tier 6 (Tigole, DarQ, LSt, HONE) · 2,700 (now)</option>",
                      h)
        code, h = self.get("/what-if?group=NTb")                             # in two lists: no single rank is now
        self.assertNotIn("(now)", h)
        self.assertIn("Pick a rank for this group", h)
        code, h = self.get("/what-if?group=ZZNEW")                           # in no list: "no rank" is now
        self.assertIn("ZZNEW is now in: <b>no rank</b>", h)
        self.assertIn("<option value='none' selected>", h)

    def test_the_same_rank_offers_no_stage(self):
        code, h = self.get("/what-if?group=Tigole&tier=tigole")
        self.assertEqual(code, 200)
        self.assertIn("Nothing would change", h)
        self.assertNotIn("on the Ladder →</a>", h)
        code, h = self.get("/what-if?group=Tigole&tier=qxr")
        self.assertIn("href='/ladder?group=Tigole&amp;tier=qxr#lmove'", h)     # 1.1.2: staged on the Ladder

    def test_refusals_in_plain_words(self):
        code, h = self.get("/what-if?group=de%5B42%5D&tier=t1")
        self.assertEqual(code, 400)
        self.assertIn("Can&#x27;t show this: What if moves one release group by its name", h)
        self.assertNotIn("group: letters", h)
        code, h = self.get("/what-if?group=Sartre&tier=t1")
        self.assertEqual(code, 400)
        self.assertIn("Sartre is the only group in x265 Sartre", _html.unescape(h))

    def test_a_chip_that_cant_move_says_so_at_once(self):
        """the only group in its rank, or a pattern entry: the refusal on the chip page, before any Show, and the
        form left empty for another group"""
        for path, words in (("/what-if?group=Sartre", "Sartre is the only group in x265 Sartre"),
                            ("/what-if?group=de%5B42%5D", "What if moves one release group by its name")):
            code, h = self.get(path)
            self.assertEqual(code, 200, path)
            u = _html.unescape(h)
            self.assertIn("Can't show this: " + words, u)
            self.assertNotIn("is now in:", u)
            self.assertIn("aria-label='Release group' value=''", h)
        self.assertIn("type a score in x265 Sartre's score box", _html.unescape(self.get("/what-if?group=Sartre")[1]))

    def test_the_ladder_knows_the_groups_alone_in_their_rank(self):
        sole = self.svc.tier_ladder()["sole"]
        self.assertEqual(sole["sartre"], "x265 Sartre")
        for g in ("prof", "megusta", "utr"):
            self.assertIn(g, sole)
        self.assertNotIn("tigole", sole)
        code, h = self.get("/tiers")
        self.assertNotIn("href='/what-if?group=Prof'", h)
        self.assertIn("title='Prof is the only group in x265 Prof", h)
        self.assertIn("href='/what-if?group=Tigole&amp;lib=", h)         # 1.1.2 (S04-R2-10): with its library

    def test_every_managed_rank_is_listed_once(self):
        code, h = self.get("/what-if")
        for t in re.findall(r"<option value='([^']+)'", h):
            self.assertEqual(h.count(f"<option value='{t}'"), 1, t)

    def test_back_to_this_versions_rank_cant_strand_another_move(self):
        """ZZNEW into x265 Sartre lets Sartre move out; taking ZZNEW's move out again would leave Sartre's move
        unused (the rank would be empty): refused in words, nothing staged"""
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": "sartre"})
        self.svc.stage({"kind": "move", "group": "Sartre", "tier": "t1"})
        with self.assertRaisesRegex(ValueError, "your move of Sartre could no longer be used: Sartre is the only "
                                                "group in x265 Sartre.*Nothing was staged"):
            self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": T.RANK_SHIPPED})
        self.assertEqual([(e["group"], e["tier"]) for e in self.svc.pending_edits()],
                         [("ZZNEW", "sartre"), ("Sartre", "t1")])
        self.svc.stage({"kind": "move", "group": "Sartre", "tier": T.RANK_SHIPPED})     # this one strands nothing
        self.svc.stage({"kind": "move", "group": "ZZNEW", "tier": T.RANK_SHIPPED})

    def test_an_lq_candidate_row_says_block(self):
        with open(os.path.join(self.svc.state_dir, S.REPORTS["scorecard"]), "w") as fh:
            json.dump({"at": "2026-12-01T00:00:00+00:00", "lq_candidates": [{"group": "Kxzbad", "why": "3 fakes"}]},
                      fh)
        row, = [i for i in self.svc.fix_items() if i.get("area") == "lqcand"]
        self.assertIn("Stage it as LQ, blocked (it is never grabbed again), or leave it.", json.dumps(row))
        self.assertEqual(row["stage"]["label"], "Stage: block this group")

    def test_stage_refuses_a_move_that_empties_a_rank(self):
        with self.assertRaisesRegex(ValueError, "only group in x265 Sartre.*Nothing was staged"):
            self.svc.stage({"kind": "move", "group": "Sartre", "tier": "t1"})
        self.assertEqual(self.svc.pending_edits(), [])
        self.svc.stage({"kind": "move", "group": "Tigole", "tier": "qxr"})
        self.assertEqual([e["group"] for e in self.svc.pending_edits()], ["Tigole"])


class RankChips(unittest.TestCase):
    """3.F21"""
    def test_a_pattern_entry_is_no_what_if_link(self):
        d = {"library": "radarr", "libraries": ["radarr"], "variants": [], "notes": {},
             "rows": [{"tier": "t3", "cf": "x264 Tier 3", "kind": "x264", "groups": ["de[42]", "NTb"],
                       "scores": {"Standard": 1100}}]}
        h = S.render_tiers(d)
        self.assertIn("<span class='chip' title='Matched by a pattern", h)
        self.assertNotIn("what-if?group=de", h)
        self.assertIn("href='/what-if?group=NTb&amp;lib=radarr'", h)

    def test_the_only_group_in_its_rank_is_no_what_if_link(self):
        d = {"library": "radarr", "libraries": ["radarr"], "variants": [], "notes": {}, "sole": {"sartre": "x265 Sartre"},
             "rows": [{"tier": "sartre", "cf": "x265 Sartre", "kind": "x265", "groups": ["Sartre"],
                       "scores": {"Standard": 4000}}]}
        h = S.render_tiers(d)
        self.assertNotIn("what-if?group=Sartre", h)
        self.assertIn("title='Sartre is the only group in x265 Sartre, so it can&#x27;t be moved", h)


class AddAChange(unittest.TestCase):
    """4.13, 6.19"""
    CH = {"decisions": ["require_x264_text", "hevc_webdl_untouched"], "libraries": {"radarr": ["prof", "t1", "lq"]},
          "tiers": ["prof", "qxr", "t1", "t2", "megusta", "lq", "none"],
          "decision_on": {"require_x264_text": False, "hevc_webdl_untouched": True},
          "overrides": {"radarr": {"lq": -20000}}}

    def test_blank_pickers_current_values_and_named_buttons(self):
        h = S.render_changes(changes_cs(), self.CH)
        dec = h[h.index("id=decision method=post"):]
        dec = dec[:dec.index("</form>")]
        self.assertIn("<option value='' selected disabled>pick a decision…</option>", dec)
        self.assertIn("<option value='' selected disabled>on or off…</option>", dec)
        self.assertIn("(now off)", dec)
        self.assertIn("(now on)", dec)
        self.assertNotIn("<option value=on selected", dec)
        self.assertIn("<b>Move a group</b> <a href='/ladder?tab=groups#lmove'>on the Ladder →</a>", h)   # 1.1.2: staged there
        for b in (">Stage score</button>", ">Stage decision</button>"):
            self.assertIn(b, h)
        sc = h[h.index("action='/changes/score'"):]
        sc = sc[:sc.index("</form>")]
        self.assertIn("<option value='' selected disabled>pick a format…</option>", sc)
        # 1.1.2: a rank's score is set on the Ladder only, so Score override leaves the ranks out
        self.assertNotIn("x265 Prof · 5,200", sc)
        self.assertIn("<option value='lq'", sc)
        # 1.1.2 (R13-F6): each override a row under the form, with Change… and Remove
        self.assertIn("<b>radarr</b>: Low quality groups = -20,000", _html.unescape(h))

    def test_a_named_decision_starts_on_the_other_side(self):
        h = S.render_changes(changes_cs(), self.CH, pick="hevc_webdl_untouched")
        dec = h[h.index("id=decision method=post"):]
        dec = dec[:dec.index("</form>")]
        self.assertIn("<option value='hevc_webdl_untouched' selected>", dec)
        self.assertIn("<option value=off selected>off</option>", dec)

    def test_one_rank_order(self):
        keys = ["prof", "sev", "sartre", "qxr", "taoe", "tigole", "mid", "midweb", "compact", "compact2", "megusta",
                "fallback", "t1", "t2", "t3"]
        picker = re.findall(r"value='([a-z0-9]+)'", S.tier_options(keys))
        ranks = S.score_key_options(keys + ["repack"])
        ranks = ranks[ranks.index("label='Ranks'"):]
        ranks = re.findall(r"value='([a-z0-9]+)'", ranks[:ranks.index("</optgroup>")])
        self.assertEqual(picker, ranks)


class ChoicesServed(C.ServiceBase):
    def test_decision_values_and_overrides(self):
        svc = self.service({"drift": {"enabled": False}})
        ch = svc.change_choices()
        self.assertEqual(set(ch["decision_on"]), set(ch["decisions"]))
        self.assertTrue(all(isinstance(v, bool) for v in ch["decision_on"].values()))
        self.assertIsInstance(ch["overrides"], dict)


class NewGroups(unittest.TestCase):
    """4.15 (rendering); the served list is checked on the big demo below"""
    def test_tags_are_not_groups(self):
        for g in ("AC3", "BR", "x265", "HEVC", "GERMAN", "DDP5", "AAC2", "ENG", "DDP5.1", "1080p", "eztv", "EZTVx.to", "TGx"):
            self.assertTrue(T.not_a_group(g), g)
        for g in ("NTb", "FLUX", "PixelForge", "EVO", "Tigole", "OPUS", "PL", "Hybrid", "INTERNAL", "COMPLETE"):
            self.assertFalse(T.not_a_group(g), g)

    def test_no_shipped_group_is_taken_for_a_tag(self):
        d = T.load_json(os.path.join(os.path.dirname(HERE), "data", "tiers.json"), "tier data")
        names = [n for t in d["x265_tiers"].values() for n in t.get("names") or []] + \
            [n for v in d["x264_groups"].values() for n in v] + d["lq_groups"] + d["lq_soft"] + \
            list(d.get("group_aliases") or {})
        self.assertGreater(len(names), 100)
        self.assertEqual([n for n in names if T.not_a_group(n)], [])

    def test_pick_offers_its_codecs_ranks_and_leave_unranked(self):
        st = S.new_group_pick("Kxz", {"example": "Film.2001.1080p.WEB-DL.H.264-Kxz"})
        self.assertEqual(st["pick"], ["t1", "t2", "t3", "lq", "none"])
        self.assertEqual(st["default"], "")
        self.assertEqual(st["blank"], "pick a rank… (or leave the row: no rank, 0 points)")
        st = S.new_group_pick("Kxz", {"example": "Film.2001.1080p.BluRay.x265-Kxz"})
        self.assertNotIn("t1", st["pick"])
        self.assertIn("qxr", st["pick"])
        self.assertIn("none", st["pick"])

    def test_lq_words_beside_the_block_button(self):
        self.assertNotIn("low quality on To fix", S.PAGE_INTRO["Indexers"][1])
        self.assertIn("can be blocked on To fix (Stage: block this group)", S.PAGE_INTRO["Indexers"][1])

    def test_an_old_tasks_summary_counts_what_to_fix_lists(self):
        self.assertEqual(S.summary_text("GROUPS REPORT: 8 new group(s): PixelForge, QuietStorm, x265, HEVC, GERMAN, "
                                        "DDP5, AAC2, Lumenfall"), "3 new groups: PixelForge, QuietStorm, Lumenfall")
        self.assertEqual(S.summary_text("GROUPS REPORT: 2 new group(s): x265, HEVC"), "No new groups")
        self.assertEqual(S.summary_text("GROUPS REPORT: 2 new group(s): OPUS, Kxz"), "2 new groups: OPUS, Kxz")

    def test_tasks_links_the_findings_to_to_fix(self):
        self.assertIn("href='/fix?area=newgroups'>See them on To fix&nbsp;→", S.job_findings_link("groups-report",
                                                                                           "findings"))
        self.assertEqual(S.job_findings_link("groups-report", "ok"), "")


class SuggestedRanks(unittest.TestCase):
    """4.16"""
    def test_grabbed_first_the_rest_folded_without_stage(self):
        rows = [{"group": g, "tier": "t2", "source": "Dictionarry", "second": None, "grabs": n, "staged": None}
                for g, n in (("Ardent", 4), ("ben", 3), ("lt", 0), ("Basalt", 0), ("Kx", 2))]
        h = S.suggested_ranks_html(rows, ladder="radarr")              # 1.1.2: the Ladder's list stages
        main, fold = h.split("<details class=hfold>")
        self.assertIn(">Ardent<", main)
        self.assertEqual(main.count("action='/changes/move'"), 1)
        self.assertIn("4 more groups: never grabbed, or a name that looks like a word (no Stage button)", fold)
        for g in ("ben", "lt", "Basalt", "Kx"):
            self.assertIn(f">{g}</a>", fold)
        self.assertNotIn("/changes/move", fold)
        self.assertIn("never grabbed", fold)
        self.assertTrue(S.noise_group("positive"))
        self.assertFalse(S.noise_group("NTb"))


class Dictionarry(unittest.TestCase):
    """4.F6, 7.5+ext, 7.F25"""
    REP = {"at": "2026-12-01T03:00:00+00:00", "rows": [
        {"kind": "dict_tier_lq", "group": "Zed", "note": "Dictionarry: 1080p Quality Tier 2",
         "ours": ["x264 list br1", "x264 list extra_t3", "lq_soft"]},
        {"kind": "dict_banned_ranked", "group": "Yew", "note": "Banned", "ours": ["qxr"]}]}

    def test_button_says_what_it_stages_and_links_what_if(self):
        h = S.render_dict(self.REP)
        self.assertIn(">Stage: no rank (0 points) on the Ladder →</a>", h)      # 1.1.2: staged on the Ladder
        self.assertIn(">Stage: block this group on the Ladder →</a>", h)
        self.assertIn("href='/what-if?group=Zed&amp;tier=none'>Open What if →</a>", h)
        self.assertIn("href='/what-if?group=Yew&amp;tier=lq'>Open What if →</a>", h)
        self.assertIn("takes the group out of every list, its x264 ranks too", h)
        t = text(h)
        self.assertIn("yours: LQ, last resort", t)               # 1.1.3: the one rank in effect, not every list
        self.assertNotIn("x264 Tier 3", t)
        self.assertIn("yours: x265 QxR", t)
        self.assertNotIn("extra_t3", h)
        self.assertNotIn("2026-12-01T03:00", h)
        self.assertIn(S.when_text("2026-12-01T03:00:00+00:00"), _html.unescape(h))


class TemplatesWords(unittest.TestCase):
    """4.F17, 7.F6, 7.29, 4.F29"""
    def test_the_templates_job_says_it_downloads(self):
        self.assertIn("from GitHub each run", S.JOB_BLURB["profile-templates"][1])
        self.assertIn("Sends nothing about your library", S.JOB_BLURB["profile-templates"][1])
        h = S.render_templates({"at": "2026-12-01T00:00:00+00:00", "templates": [], "notes": []}, {})
        self.assertIn("downloads TRaSH&#x27;s and Dictionarry&#x27;s lists from GitHub each time it runs", h)

    def test_size_presets_say_why_once(self):
        cat = T.trash_catalog()
        h = S.render_trash_sizes(cat, {"radarr": ["radarr"], "sonarr": ["sonarr"]}, {}, "", "",
                                 {"radarr": {"app": "radarr", "mode": "tiered"},
                                  "sonarr": {"app": "sonarr", "mode": "tiered"}})
        self.assertIn("A Managed library already gets a size floor from this tool", h)
        self.assertNotIn("Some libraries", h)
        self.assertNotIn("::", text(h))
        uhd = h[h.index("ts-radarr-sqp-uhd"):]
        uhd = uhd[:uhd.index("</section>")]
        self.assertIn("can&#x27;t be staged: it is a 4K preset, for 4K libraries only", uhd)
        self.assertEqual(uhd.count("4K preset"), 1)
        self.assertNotIn("may be staged", uhd)
        anime = h[h.index("ts-radarr-anime"):]
        anime = anime[:anime.index("</section>")]
        self.assertIn("Made for anime. radarr is not an anime library", anime)
        self.assertIn("<button class=stg>Stage</button>", anime)
        h = S.render_trash_sizes(cat, {"radarr": [], "sonarr": ["sonarr-anime"]}, {}, "", "",
                                 {"sonarr-anime": {"app": "sonarr", "mode": "addon", "pack": "anime"}})
        anime = h[h.index("ts-sonarr-anime"):]
        self.assertNotIn("Made for anime", anime[:anime.index("</section>")])
        h = S.render_trash_sizes(cat, {"radarr": ["radarr", "radarr-kids"], "sonarr": []}, {}, "", "",
                                 {"radarr": {"app": "radarr", "mode": "tiered"},
                                  "radarr-kids": {"app": "radarr", "mode": "tiered"}})
        anime = h[h.index("ts-radarr-anime"):]
        self.assertIn("Made for anime. radarr, radarr-kids are not anime libraries:", anime[:anime.index("</section>")])

    def test_score_range_words(self):
        self.assertEqual(S.trash_score_range(["radarr"], {"radarr": 155}), "-10,000 to 155")
        self.assertEqual(S.trash_score_range(["a", "b"], {"a": 155, "b": None}),
                         "-10,000 up to 155 in a, 10,000 in b")
        self.assertEqual(S.trash_score_range([], {}), "")
        # no room left: 0 and negatives still stage, so the top shown is 0 and said in words
        self.assertEqual(S.trash_score_range(["a"], {"a": -40}), "-10,000 to 0 (no positive score fits in a now)")
        self.assertEqual(S.trash_score_range(["a", "b"], {"a": -40, "b": 155}),
                         "-10,000 up to 155 in b; no positive score fits in a now")


class TemplatesScores(TF.P3.Base):
    """4.F16: the range shown is the range staging takes"""
    pending = TF.Stage.pending
    stage = TF.Stage.stage

    def test_the_highest_that_fits_stages_and_one_more_is_one_line(self):
        top = self.svc.trash_format_headroom("radarr")
        self.assertIsInstance(top, int)
        self.assertGreater(top, 0)
        page = self.svc.trash_templates_page({"show": "formats", "app": "radarr"})
        # radarr's room is the x264 one (1.0.9); radarr-disney (large264 off: no unknown lift) keeps the x265 gap's
        self.assertIn(f"Scores you can use here: -10,000 up to {S.fmt_n(top)} in radarr,", page)
        with self.assertRaises(ValueError) as cm:
            self.stage(format=TF.fid("radarr", "HDR"), score=str(top + 1))
        msg = str(cm.exception)
        self.assertEqual(msg.count("\n"), 0)
        self.assertIn(f"the highest that fits is {S.fmt_n(top)}", msg)
        self.assertEqual(self.svc.pending_files(), {})
        self.stage(format=TF.fid("radarr", "HDR"), score=str(top))
        # re-scoring the same format: its own score is left out of what is left
        self.stage(format=TF.fid("radarr", "HDR"), score=str(top))
        self.assertEqual(self.svc.trash_format_headroom("radarr", fmt="HDR"), top)

    def test_the_x264_room_limits_own_formats(self):
        """1.0.9 (I4): own formats can match an unknown group's x264 release, which must stay under the lowest listed
        x264 release: the range is that room, worked out from the data (about 20 on Radarr), +30 is refused, +10
        stages"""
        m = self.svc.load_model()
        R = T.Builder(m, "radarr").build()
        ceil, low = T.x264_unknown_room(m, "radarr", R)
        room = low - 1 - ceil
        self.assertTrue(10 < room < 30, room)
        self.assertEqual(self.svc.trash_format_headroom("radarr"), room)
        page = self.svc.trash_templates_page({"show": "formats", "app": "radarr"})
        self.assertIn(f"Scores you can use here: -10,000 up to {room} in radarr,", page)
        self.assertIn("under the room an unknown group's x264 release has below the listed x264 groups", page)
        with self.assertRaises(ValueError) as cm:
            self.stage(format=TF.fid("radarr", "HDR"), score="30")
        msg = str(cm.exception)
        self.assertIn(f"score 30 is too high for radarr: the highest that fits is {room}", msg)
        self.assertIn("gap between two x265 ranks and under the room an unknown group's x264 release has below the "
                      "listed x264 groups", msg)
        self.assertEqual(self.svc.pending_files(), {})
        self.stage(format=TF.fid("radarr", "HDR"), score="10")
        self.assertTrue(self.svc.pending_files())
        # the staged +10 counts: what is left for another format is the room less 10
        self.assertEqual(self.svc.trash_format_headroom("radarr"), room - 10)

    def test_a_compressed_ladder_keeps_the_block_limit(self):
        """a rank score override skips the gap rule, not the block rule: the range is the block limit, the top of
        it stages and one more is the one-line refusal"""
        with open(self.svc.config_path) as fh:
            cfg = json.load(fh)
        cfg["instances"]["radarr"]["score_overrides"] = {"qxr": 3690}
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        self.svc.cfg = S.cfg_view(cfg)
        top = self.svc.trash_format_headroom("radarr")
        self.assertIsInstance(top, int)
        self.assertGreater(top, 0)
        self.assertLess(top, 10000)
        page = self.svc.trash_templates_page({"show": "formats", "app": "radarr"})
        self.assertIn(f"Scores you can use here: -10,000 up to {S.fmt_n(top)} in radarr,", page)
        self.assertNotIn("10,000 in radarr", page)
        with self.assertRaises(ValueError) as cm:
            self.stage(format=TF.fid("radarr", "HDR"), score=str(top + 1))
        msg = str(cm.exception)
        self.assertEqual(msg.count("\n"), 0)
        self.assertIn(f"the highest that fits is {S.fmt_n(top)}", msg)
        self.assertNotIn("no longer blocks", msg)
        self.stage(format=TF.fid("radarr", "HDR"), score=str(top))
        page = self.svc.trash_templates_page({"show": "formats", "app": "radarr"})
        self.assertIn("(before what you have staged on Changes)", page)


class BigDemo(unittest.TestCase):
    """the [demo hides it] states on the big demo (built here, not per module: while it serves, no other test
    server may be dialed)"""
    @classmethod
    def setUpClass(cls):
        from _bigdemo import big_demo
        cls.demo = big_demo()

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def test_new_release_groups_leave_tags_out_most_grabbed_first(self):
        from _bigdemo import get
        st, h = get(self.demo.port, "/fix?area=newgroups")
        self.assertEqual(st, 200)
        t = text(h)
        for tag in ("GERMAN", "DDP5", "AAC2", "HEVC"):
            self.assertNotIn(f"{tag} ", t.replace("WEB-DL.", ""))
        self.assertLess(h.index("Lumenfall"), h.index("PixelForge"))           # 9 grabs before 2
        self.assertIn("Pick its rank on the Ladder →", h)                     # 1.1.2: picked on the Ladder

    def test_tasks_counts_the_new_groups_to_fix_lists(self):
        from _bigdemo import get
        st, h = get(self.demo.port, "/system/tasks")
        self.assertEqual(st, 200)
        t = text(h)
        self.assertNotIn("x265, HEVC", t)
        self.assertNotIn("8 new groups", t)

    def test_suggested_ranks_fold_the_never_grabbed(self):
        from _bigdemo import get
        st, h = get(self.demo.port, "/tiers")
        self.assertEqual(st, 200)
        # ranks-19 (1.1.2): Ranks has one line about them, linked to the Ladder's list; Ranks only reads
        self.assertIn("<b>Suggested ranks</b>: 18 release groups your ranks don&#x27;t place, 1 grabbed lately.", h)
        self.assertNotIn("action='/changes/move'", h)
        self.assertNotIn(">Lumenfall</a>", h)
        st, h = get(self.demo.port, "/ladder?lib=radarr&tab=groups")
        self.assertEqual(st, 200)
        sec = h[h.index("id=suggested-ranks"):]
        sec = sec[:sec.index("</section>")]
        main, fold = sec.split("<details class=hfold>")
        self.assertIn(">Lumenfall</a>", main)                                  # the one grabbed lately
        self.assertIn("17 more groups: never grabbed", fold)
        self.assertNotIn("/changes/move", fold)

    def test_what_if_says_more_not_listed_and_now(self):
        from _bigdemo import get
        st, h = get(self.demo.port, "/what-if?group=QxR")
        self.assertIn("(now)", h)
        st, h = get(self.demo.port, "/what-if?group=QxR&tier=qxr")
        self.assertIn("Nothing would change", h)
        st, h = get(self.demo.port, "/what-if?group=QxR&tier=taoe")
        self.assertEqual(st, 200)
        self.assertIn("more not listed", h)


if __name__ == "__main__":
    unittest.main()
