"""1.1.2, the owner's decisions 1, 2, 4 and 12 of 2026-12-21: the Ladder is the one rank editor.
- just above / just below a named rank (no tie unless "same level as" is picked), stored as "slot:<rank>" places;
- ▲ and ▼ swap with the rank above or below, never a tie;
- a group move with a preview (a GET that stages nothing), staged as one change by RANK_ORDER_POST's exact shape;
- "In every Managed library": the same place in each Managed library with the ranks, the rest skipped and said;
- /tiers/organize redirects to the Ladder; Styles only reads; docs/write-gates.md's list of approvals names /changes/rank-place.
Everything only stages (the pending files), never an arr. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_ladder_moves -v"""
import json
import os
import re
import sys
import threading
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
import test_ladder_editor as LE  # noqa: E402
import test_page_routes as PR  # noqa: E402
import test_rank_places as RP  # noqa: E402
from ladder_facts import Ladder, lacks, read  # noqa: E402

HTML = {"Accept": "text/html"}


def forms(h, action):
    return re.findall(r"<form\b[^>]*action='" + re.escape(action) + r"'[^>]*>.*?</form>", h, re.S)


def scores(svc, lib="sonarr"):
    m = svc._staged_model(svc.pending_edits()) if svc.pending_edits() else svc.load_model()
    return T.Builder(m, lib).scores()


class SlotPlace(RP.Base):
    """arrtool: "slot:<rank>" takes that rank's default score (data/tiers.json)"""
    def test_a_swap_keeps_the_ladder(self):
        m = self.model(rank_places={"qxr": "slot:sartre", "sartre": "slot:qxr"})
        R = T.Builder(m, "sonarr").build()
        self.assertEqual(R["scores"]["x265 QxR"], 4200)
        self.assertEqual(R["scores"][R["tier_cf"]["sartre"]], 3700)
        self.assertEqual(T.tiered_score_invariants(m, "sonarr", R), [])
        self.assertEqual(self.score(m, "sonarr-kids", "x265 QxR"), 3700)          # that library only

    def test_with_follows_a_slotted_rank(self):
        m = self.model(rank_places={"qxr": "slot:sartre", "sartre": "slot:qxr", "taoe": "with:qxr"})
        self.assertEqual(T.Builder(m, "sonarr").scores()["taoe"], 4200)

    def test_config_check(self):
        d = T.Builder(self.model(), "sonarr").d
        lad = T.Builder(self.model(), "sonarr").ladder()
        self.assertEqual(T.rank_place_errors(d, "sonarr", {"mode": "tiered", "rank_places": {"qxr": "slot:sartre"}},
                                             lad), [])
        for bad in ("slot:qxr", "slot:nope", "slot:"):
            errs = T.rank_place_errors(d, "sonarr", {"mode": "tiered", "rank_places": {"qxr": bad}}, lad)
            self.assertTrue(errs, bad)
        self.assertEqual(T.parse_places(["qxr=slot:sartre"]), [("qxr", "slot:sartre")])


class Reorder(CH.Base):
    def test_just_above_moves_the_ranks_between_and_ties_nothing(self):
        m = self.svc.load_model()
        info = S.ladder_levels(m, "sonarr")
        fin = S.ladder_reorder(info, ["qxr"], "above", "prof")
        self.assertEqual([fin[k] for k in ("qxr", "prof", "sev", "sartre")], [5200, 4700, 4200, 3700])
        x265 = [v for k, v in fin.items() if k in ("qxr", "prof", "sev", "sartre", "taoe", "tigole")]
        self.assertEqual(len(x265), len(set(x265)))                                 # no tie
        self.assertEqual(S.ladder_order_places(info, fin),
                         {"qxr": "slot:prof", "prof": "slot:sev", "sev": "slot:sartre", "sartre": "slot:qxr"})
        fin = S.ladder_reorder(info, ["prof"], "below", "taoe")
        self.assertEqual([fin[k] for k in ("sev", "sartre", "qxr", "taoe", "prof")], [5200, 4700, 4200, 3700, 3200])

    def test_a_shared_level_needs_the_whole_level(self):
        info = S.ladder_levels(self.svc.load_model(), "sonarr")
        with self.assertRaises(ValueError) as e:
            S.ladder_reorder(info, ["mid"], "above", "tigole")
        self.assertIn("shares its level", str(e.exception))                       # a refusal: its exact words
        fin = S.ladder_reorder(info, ["mid", "midweb", "trusted265"], "above", "tigole")
        self.assertEqual({fin[k] for k in ("mid", "midweb", "trusted265")}, {2700})
        self.assertEqual(fin["tigole"], 2200)

    def test_move_list_offers_just_above_below_and_a_tie_only_as_its_own_choice(self):
        opts = S.rank_place_options(self.svc.load_model(), "sonarr", "qxr")
        toks = [t for t, _, _ in opts]
        self.assertLessEqual({"above:prof", "below:taoe", "with:sartre"}, set(toks))
        self.assertFalse({"below:sartre", "above:taoe"} & set(toks))       # it stands there already
        L = Ladder(S.render_ladder(S.ladder_view(self.svc, "sonarr")))
        place = L.row("qxr").move("place")
        # 1.3.0 (F10-6): one list of places, a place with two names (below one rank, above the next) offered once; every
        # score the options have is still there, and the ties are the only group. No choice reads like another
        self.assertLessEqual({"above:prof", "with:sartre"}, set(place.offers()))
        self.assertEqual({s for t, _, s in opts if t in place.offers()}, {s for _, _, s in opts})
        groups = [{o.get("value").split(":")[0] for o in g.all("option")} for g in place.node.all("optgroup")]
        self.assertEqual(groups, [{"with"}])
        words = [w for _, w, _ in place.places["place"]]
        self.assertEqual(len(set(words)), len(words))


class PlacesKept(CH.Base):
    def test_every_place_the_ladder_offers_can_be_staged(self):
        """WHO-SMALL-4: Tier 6, Tier 7 and the compact ranks were offered places staging always refused"""
        c = self.live_cfg()
        libs = [n for n, i in c["instances"].items() if i.get("mode") == "tiered"]
        self.assertTrue({"sonarr", "radarr"} <= set(libs))
        for lib in libs:
            v = S.ladder_view(self.svc, lib)
            offered = {(k, t) for k, o in v["rank_opts"].items() for t, _, _ in o if t != "default"}
            self.assertTrue(offered)
            self.assertTrue(("qxr", "above:prof") in offered)                   # the good ones are still there
            for k, t in sorted(offered):
                with self.subTest(lib=lib, rank=k, place=t):
                    self.svc.stage_rank_place(k, lib, "place", place=t)
                    self.svc.discard()
            full = {(k, t) for k in v["rank_opts"] for t, _, _ in S.rank_place_options(self.svc.load_model(), lib, k)}
            left_out = full - offered - {(k, "default") for k in v["rank_opts"]}
            self.assertTrue([x for x in left_out if x[0] == "tigole"], left_out)
            for k, t in sorted(left_out):
                with self.subTest(lib=lib, rank=k, refused=t), self.assertRaises(ValueError):
                    self.svc.stage_rank_place(k, lib, "place", place=t)
                    self.svc.discard()


class TrialBuild(CH.Base):
    def test_the_shared_parts_change_no_build_and_the_ladder_as_it_is_is_built_once(self):
        """the Ladder checks well over a hundred places on a page: each is one build, never two"""
        m = self.svc.load_model()
        for lib in [n for n, i in self.live_cfg()["instances"].items() if i.get("mode") == "tiered"]:
            memo = {}
            for _ in range(2):
                self.assertEqual(S._TrialBuilder(m, lib, memo).build(), S.arrtool.Builder(m, lib).build())
        # 1.3.0 (P8-2): the lists they need are worked out once for all builds, and what one build does to its copy stays its own
        lib, memo, asked = "sonarr", {}, []
        for fn in ("_trusted265_groups", "_utr_encoder_names", "_utr_named"):
            was = getattr(S.arrtool.Builder, fn)
            p = mock.patch.object(S.arrtool.Builder, fn, lambda b, fn=fn, was=was: asked.append(fn) or was(b))
            p.start()
            self.addCleanup(p.stop)
        for _ in range(3):
            b = S._TrialBuilder(m, lib, memo)
            b.build()
            b.trusted265_groups().clear()
            b.utr_encoder_names().clear()
            b.utr_named().clear()
            for x in b.tier_specs(["Prof"]) + b.group_tier_specs("lq", ["PSA"]):
                x["fields"][0]["value"] = x["name"] = "changed"
        self.assertEqual(sorted(asked), ["_trusted265_groups", "_utr_encoder_names", "_utr_named"])
        self.assertEqual(S._TrialBuilder(m, lib, memo).build(), S.arrtool.Builder(m, lib).build())
        opts = {k: S.rank_place_options(m, "sonarr", k) for k in ("qxr", "tigole")}
        S.LADDER_PLACES_OK.clear()
        built, real = [], S.arrtool.Builder.build
        with mock.patch.object(S.arrtool.Builder, "build", lambda b: built.append(1) or real(b)):
            S.ladder_places_kept(m, "sonarr", opts)
        self.assertLessEqual(len(built), sum(len(o) for o in opts.values()) + 1)


class Steps(CH.Base):
    def test_up_swaps_never_ties(self):
        words, was, now = self.svc.stage_rank_place("qxr", "sonarr", "up")
        self.assertEqual((was, now), (3700, 4200))
        s = scores(self.svc)
        self.assertEqual((s["qxr"], s["sartre"]), (4200, 3700))
        self.assertEqual(sorted(e["key"] for e in self.svc.pending_edits()), ["qxr", "sartre"])
        self.assertTrue(all(e["kind"] == "place" for e in self.svc.pending_edits()))
        # and back down: the two places come off again (the live config has none)
        self.svc.stage_rank_place("qxr", "sonarr", "down")
        s = scores(self.svc)
        self.assertEqual((s["qxr"], s["sartre"]), (3700, 4200))

    def test_no_swap_where_it_would_tie_or_break_the_ladder(self):
        v = S.ladder_view(self.svc, "sonarr")
        self.assertEqual(v["steps"]["prof"][0], None)          # the top already
        self.assertIsNotNone(v["steps"]["prof"][1])
        self.assertEqual(v["steps"]["mid"], (None, None))      # shares its level
        self.assertIsNone(v["steps"]["megusta"][0])            # Tier 7 under MeGusta breaks the ladder's checks
        with self.assertRaises(ValueError):
            self.svc.stage_rank_place("megusta", "sonarr", "up")
        self.assertEqual(self.svc.pending_edits(), [])
        L = Ladder(S.render_ladder(v))
        self.assertEqual(L.row("mid").moves(), ["place", "score"])
        self.assertEqual(L.row("prof").moves(), ["down", "place", "score"])
        self.assertEqual(L.row("megusta").moves(), ["place", "score"])
        self.assertEqual({r.key for r in L.rows if r.level == "mid"}, {"mid", "midweb", "trusted265"})

    def test_place_just_above_from_the_move_list(self):
        self.svc.stage_rank_place("taoe", "sonarr", "place", "above:sev")
        s = scores(self.svc)
        self.assertEqual([s[k] for k in ("prof", "taoe", "sev", "sartre", "qxr")], [5200, 4700, 4200, 3700, 3200])


class Group(CH.Base):
    def test_group_move_stages_as_one_change_all_or_none(self):
        before = _testenv.read(self.cpath)
        done = self.svc.stage_rank_order("sonarr", ["taoe", "tigole"], "above:sev")
        self.assertEqual(len(done), 1)
        s = scores(self.svc)
        self.assertEqual([s[k] for k in ("prof", "taoe", "tigole", "sev", "sartre", "qxr")],
                         [5200, 4700, 4200, 3700, 3200, 2700])
        self.assertEqual(_testenv.read(self.cpath), before)                     # only the pending files
        self.assertEqual(set(self.svc.pending_files()), {"instances.json"})
        n = len(self.svc.pending_edits())
        with self.assertRaises(ValueError):
            self.svc.stage_rank_order("sonarr", ["mid"], "above:prof")         # a shared level: refused whole
        self.assertEqual(len(self.svc.pending_edits()), n)

    def test_every_managed_library(self):
        done = self.svc.stage_rank_order("sonarr", ["qxr"], "above:sartre", every=True)
        libs = {e["instance"] for e in self.svc.pending_edits()}
        self.assertEqual(libs, {"sonarr", "sonarr-kids", "radarr", "radarr-disney"})
        said = {w.split(": ", 1)[0]: w.split(": ", 1)[1] for w in done}
        self.assertEqual(set(said) - libs, {"radarr-4k", "sonarr-4k", "sonarr-cartoons", "radarr-archive"})
        self.assertEqual({n for n, w in said.items() if w.startswith("skipped: ")}, set(said) - libs)
        for n in libs:
            self.assertEqual(scores(self.svc, n)["qxr"], 4200, n)

    def test_preview_stages_nothing_and_names_the_libraries(self):
        pv = S.ladder_preview(self.svc, "sonarr", ["qxr"], "above:sartre", every=True)
        self.assertEqual(self.svc.pending_edits(), [])
        self.assertEqual(pv["order"][0][0], "prof")
        self.assertEqual([k for k, *_ in pv["order"]][:4], ["prof", "sev", "qxr", "sartre"])
        names = {n: (c, w) for n, c, w in pv["libs"]}
        self.assertEqual(names["sonarr"][0], 2)
        self.assertEqual([(names[n][0], lacks(names[n][1], "skipped: ", why)) for n, why in
                          (("radarr-4k", "Read only"), ("sonarr-4k", "Language guards only"))], [(0, []), (0, [])])
        L = Ladder(S.render_ladder(dict(S.ladder_view(self.svc, "sonarr"), preview=pv)))
        prev = L.section("lprev")
        f = prev.form(S.RANK_ORDER_POST)
        self.assertEqual(f.sends(), {"instance": "sonarr", "keys": "qxr", "to": "above:sartre", "from": "ladder",
                                     "every": "1"})
        self.assertFalse(f.inplace)                            # a form the owner submits, never script's
        # the new order, the rank that moves marked, then each library: how many ranks move there, or why none does
        self.assertEqual([(n.get("data-key"), int(n.get("data-score")), n.get("data-now"), "data-moved" in n)
                          for n in prev.all(data_key=True)][:4],
                         [("prof", 5200, None, False), ("sev", 4700, None, False), ("qxr", 4200, "3700", True),
                          ("sartre", 3700, "4200", False)])
        self.assertEqual({n.get("data-lib"): n.get("data-ranks") for n in prev.all(data_ranks=True)},
                         {n: str(c) for n, (c, _) in names.items() if c})
        skipped = {n.get("data-lib"): n.text for n in prev.all(data_skip=True)}
        self.assertEqual(set(skipped), {n for n, (c, _) in names.items() if not c})
        self.assertEqual(lacks(skipped["radarr-4k"], "Read only") + lacks(skipped["sonarr-4k"], "Language guards only"),
                         [])


class OneMove(CH.Base):
    """1.1.3 (Q-01): the ranks one ▲ or ▼ shifts are one line and are unstaged together (Unstage on one half of a swap
    left two ranks tied, one of them lowered)"""

    def scores(self, lib="radarr"):
        e = self.svc.pending_edits()
        s = T.Builder(self.svc._staged_model(e) if e else self.svc.load_model(), lib).scores()
        return {k: v for k, v in s.items() if k in self.svc.load_model().d["x265_tiers"]}

    def test_unstaging_a_swap_puts_both_ranks_back(self):
        live = self.scores()
        for half in (0, 1):
            self.svc.stage_rank_place("sev", "radarr", "up")
            edits = self.svc.pending_edits()
            self.assertEqual((len(edits), S.staged_count(edits)), (2, 1))
            self.assertEqual(S.staged_words(edits), ["radarr: x265 SEV and x265 Prof swap places, in radarr only"])
            self.assertEqual(self.svc.changes_badge()[0], 1)
            self.svc.unstage(half)
            self.assertEqual(self.svc.pending_edits(), [])
            self.assertEqual(self.scores(), live)

    def test_a_move_that_builds_on_another_is_one_line_with_it(self):
        live = self.scores()
        first = self.svc.stage_rank_place("sev", "radarr", "up")[0]
        done = self.svc.stage_rank_place("sartre", "radarr", "up")[0]           # swaps with Prof, now below SEV
        self.assertEqual([S.MOVE_JOINED in w for w in (first, done)], [False, True])
        edits = self.svc.pending_edits()
        self.assertEqual(S.staged_count(edits), 1)
        self.assertEqual(lacks(S.staged_words(edits)[0], "Unstage", 3), [])     # it says how much Unstage takes back
        self.svc.unstage(1)
        self.assertEqual((self.svc.pending_edits(), self.scores()), ([], live))

    def test_a_move_that_joins_one_of_every_library_names_them(self):
        """CODE-8: its Unstage takes the move back in each of them, said once. A move in one library leaves the others'"""
        self.svc.stage_rank_order("radarr", ["sev"], "above:prof", every=True)
        libs = list(dict.fromkeys(e["instance"] for e in self.svc.pending_edits()))
        self.assertGreater(len(libs), 1)
        done = "; ".join(self.svc.stage_rank_order("radarr", ["sartre"], "above:prof", every=True))
        self.assertIn(S.MOVE_JOINED + f", in {S.names_words(libs)}.", done)
        self.assertEqual((done.count(S.MOVE_JOINED), S.staged_count(self.svc.pending_edits())), (1, 1))
        self.svc.discard()
        self.svc.stage_rank_order("radarr", ["sev"], "above:prof", every=True)
        done = self.svc.stage_rank_place("sartre", "radarr", "up")[0]
        self.assertTrue(done.endswith(S.MOVE_JOINED + "."), done)
        edits = self.svc.pending_edits()
        self.svc.unstage(next(i for i, e in enumerate(edits) if e["instance"] == "radarr"))
        self.assertEqual(list(dict.fromkeys(e["instance"] for e in self.svc.pending_edits())), [n for n in libs if n != "radarr"])

    def test_moves_apart_from_each_other_stay_two_lines(self):
        live = self.scores()
        self.svc.stage_rank_place("sev", "radarr", "up")
        self.svc.stage_rank_place("sev", "sonarr", "up")
        edits = self.svc.pending_edits()
        self.assertEqual(S.staged_count(edits), 2)                              # a library each
        i = next(i for i, es in S.staged_rows(edits) if es[0]["instance"] == "radarr")
        self.svc.unstage(i)
        self.assertEqual(self.scores(), live)
        self.assertEqual({e["instance"] for e in self.svc.pending_edits()}, {"sonarr"})

    def test_whatever_was_pressed_unstaging_every_line_leaves_no_new_tie(self):
        import random
        rnd = random.Random(7)
        live, keys = self.scores(), ["prof", "sev", "sartre", "qxr", "taoe"]
        ties = len(live) - len(set(live.values()))
        lines = set()
        for _ in range(12):
            for _ in range(rnd.randint(1, 4)):
                try:
                    self.svc.stage_rank_place(rnd.choice(keys), "radarr", rnd.choice(("up", "down")))
                except ValueError:
                    continue                                                    # at an end, or a swap it never draws
            while self.svc.pending_edits():
                rows = S.staged_rows(self.svc.pending_edits())
                lines.add(len(rows))
                i, es = rnd.choice(rows)
                self.svc.unstage(i)
                now = self.scores()
                self.assertEqual(len(now) - len(set(now.values())), ties, now)
                for e in es:
                    self.assertEqual(now[e["key"]], live[e["key"]])
            self.assertEqual(self.scores(), live)
        self.assertTrue(1 in lines)

    def test_a_rank_of_the_move_placed_by_hand_stays_with_it(self):
        self.svc.stage_rank_place("sev", "radarr", "up")
        self.svc.stage({"kind": "place", "instance": "radarr", "key": "prof", "value": "with:sartre"})
        edits = self.svc.pending_edits()
        self.assertEqual((len(edits), S.staged_count(edits)), (2, 1))
        self.svc.stage({"kind": "place", "instance": "radarr", "key": "prof", "value": None})
        self.assertEqual(S.staged_count(self.svc.pending_edits()), 1)
        # 1.1.8 (X4-4): "its default place" is where the live config has it, so that is no line of its own
        self.assertEqual(lacks(S.staged_words(self.svc.pending_edits())[0], "x265 SEV", "x265 Prof"), [])
        self.svc.unstage(0)
        self.assertEqual(self.svc.pending_edits(), [])

    def test_the_same_moves_staged_again_are_the_same_list(self):
        """the plan made for them still holds (the link is a fingerprint of the places, never a random id)"""
        self.svc.stage_rank_place("sev", "radarr", "up")
        one = self.svc.pending_edits()
        self.svc.unstage(0)
        self.svc.stage_rank_place("sev", "radarr", "up")
        self.assertEqual(self.svc.pending_edits(), one)


class StagedMeansStaged(PR.Base):
    """1.1.8 (X4-1 to X4-4, C10-1, C10-3): what the staged list says is what will change, and a tie is never silent"""
    def look(self, lib="sonarr"):
        return {k: v for k, v in scores(self.svc, lib).items() if k in ("prof", "sev", "sartre", "qxr", "taoe")}

    def press(self, path, **f):
        code, _, h = self.post(path, f)
        self.assertEqual(code, 303)
        return self.flash(h)

    def place(self, key, do, lib="sonarr", **f):
        return self.press(S.RANK_PLACE_POST, do=do, instance=lib, key=key, **{"from": "ladder"}, **f)

    def score(self, key, value, lib="sonarr"):
        return self.press("/changes/score", instance=lib, key=key, value=value, back="ladder")

    def unstage(self, i):
        return self.press("/changes/remove", index=i, digest=S.edit_digest(self.svc.pending_edits()[i]), back="ladder", lib="sonarr")

    def test_a_score_cleared_or_unstaged_puts_the_whole_swap_right(self):
        for lib in ("sonarr", "radarr"):
            live = self.look(lib)
            for typed in ("4900", None):
                for back in ("clear", "today", "unstage"):
                    with self.subTest(lib=lib, typed=typed, back=back):
                        self.place("sartre", "up", lib)
                        swapped = self.look(lib)
                        self.assertEqual((swapped["sartre"], swapped["sev"]), (live["sev"], live["sartre"]))
                        if typed:
                            self.score("sartre", typed, lib)
                            self.assertEqual(self.look(lib)["sartre"], int(typed))
                        else:
                            self.place("sartre", "place", lib, place="own")
                        edits = self.svc.pending_edits()
                        self.assertEqual(S.staged_count(edits), 1)              # the score and the swap: one line
                        self.assertEqual(lacks(S.staged_words(edits)[0], "x265 SEV", "x265 Sartre at your own score"), [])
                        if back == "unstage":
                            self.unstage(len(edits) - 1)
                            self.assertEqual((self.look(lib), self.svc.pending_edits()), (live, []))
                            continue
                        if back == "today" and not typed:
                            self.score("sartre", "4900", lib)
                        self.score("sartre", "" if back == "clear" else str(swapped["sartre"]), lib)
                        self.assertEqual(self.look(lib), swapped)
                        self.unstage(0)
                        self.assertEqual((self.look(lib), self.svc.pending_edits()), (live, []))

    def test_a_live_swap_is_back_too(self):
        with open(self.cpath) as fh:
            c = json.load(fh)
        c["instances"]["sonarr"]["rank_places"] = {"sartre": "slot:sev", "sev": "slot:sartre"}
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        live = self.look()
        self.place("sartre", "place", place="own")
        self.assertEqual(S.staged_count(self.svc.pending_edits()), 1)
        self.score("sartre", "")
        self.assertEqual((self.look(), self.svc.pending_edits()), (live, []))

    def test_a_tie_is_said_after_a_press_and_after_an_unstage(self):
        first = self.place("taoe", "place", place="with:sartre")
        self.assertNotIn("same score", first)                                   # a tie picked by its name
        self.unstage(0)
        self.place("sartre", "up")
        said = self.place("sev", "place", place="default")
        self.assertEqual(lacks(said, "Careful: ", "x265 SEV", "x265 Sartre", "same score in sonarr (4,700)"), [])
        h = S.render_ladder(S.ladder_view(self.svc, "sonarr"))
        self.assertEqual(lacks(h, "now have the same score in sonarr (4,700)"), [])   # and over the ladder while it is so

    def test_an_unstage_that_leaves_a_tie_says_so(self):
        self.svc.stage({"kind": "place", "instance": "sonarr", "key": "taoe", "value": "with:sartre"})
        self.svc.stage({"kind": "place", "instance": "sonarr", "key": "qxr", "value": "slot:taoe"})
        said = self.unstage(0)
        s = self.look()
        self.assertEqual(s["taoe"], s["qxr"])
        self.assertEqual(lacks(said, "Unstaged: ", "Careful: ", "x265 QxR", "same score in sonarr (3,200)"), [])

    def test_a_place_that_ties_says_so_in_the_list(self):
        opts = {t: w for t, w, _ in S.rank_place_options(self.svc.load_model(), "sonarr", "sev")}
        self.assertNotIn("default", opts)                                       # it stands there
        self.svc.stage_rank_place("sartre", "sonarr", "up")
        m = self.svc._staged_model(self.svc.pending_edits())
        opts = {t: w for t, w, _ in S.rank_place_options(m, "sonarr", "sev")}
        self.assertEqual(opts["default"], "its default place, same level as x265 Sartre")
        self.svc.stage_rank_place("megusta", "sonarr", "place", "top")
        m = self.svc._staged_model(self.svc.pending_edits())
        self.assertIn("same level as x265 MeGusta", {t: w for t, w, _ in S.rank_place_options(m, "sonarr", "qxr")}["top"])

    def test_what_is_so_already_is_not_staged(self):
        self.svc.stage({"kind": "score", "instance": "radarr", "key": "av1", "value": "-750"})
        one = self.svc.pending_edits()
        self.assertIn("at its default place already", self.place("sev", "place", place="default"))
        self.place("sev", "place", place="with:prof")
        self.place("sev", "place", place="default")
        self.assertEqual(self.svc.pending_edits(), one)
        now = self.look()["prof"]
        self.score("prof", "5300")
        self.assertIn("back to 5,200", self.score("prof", str(now)))
        self.assertEqual(self.svc.pending_edits(), one)
        self.score("legacy264", "2300")
        self.score("legacy264", str(S.legacy_ladder(self.svc.load_model(), "sonarr")["scores"]["legacy264"]))
        self.assertEqual(self.svc.pending_edits(), one)

    def test_checks_at_the_same_moment_read_their_own_files(self):
        """100 good presses and 60 that break a rule, each beside two Ladder loads: with one folder for every check some
        failed, and some of the bad ones were staged"""
        self.svc.stage_rank_place("sartre", "radarr", "up")
        one, stop, odd = self.svc.pending_edits(), threading.Event(), []

        def loads():
            while not stop.is_set():
                try:
                    self.svc._staged_model(one)
                except Exception as e:                                          # noqa: BLE001
                    odd.append(repr(e))
        ts = [threading.Thread(target=loads) for _ in range(2)]
        for t in ts:
            t.start()
        try:
            for n in range(100):
                self.svc._write_pending(one + [{"kind": "score", "instance": "sonarr", "key": "qxr", "value": 3750 - n % 2}])
            for _ in range(60):
                with self.assertRaisesRegex(ValueError, "breaks a scoring rule"):
                    self.svc._write_pending(one + [{"kind": "score", "instance": "sonarr", "key": "qxr", "value": 20000}])
        finally:
            stop.set()
            for t in ts:
                t.join()
        self.assertEqual(odd, [])
        self.assertEqual([n for n in os.listdir(self.svc.pending_dir) if n.startswith(".")], [])

    def test_all_recommended_is_all_or_nothing(self):
        picks = [{"kind": "decision", "key": k, "enabled": True} for k in ("hevc_webdl_untouched", "require_x264_text")]
        real, there, out = self.svc._stage, threading.Event(), []

        def slow(e, single=False):
            got = real(e, single)
            if not there.is_set():
                there.set()
                t.join(0.3)                                                     # a Discard in another tab, right now
            return got
        t = threading.Thread(target=lambda: (there.wait(5), self.svc.discard(), out.append(1)))
        t.start()
        with mock.patch.object(self.svc, "_stage", slow):
            self.svc.stage_all(picks)
        t.join(5)
        self.assertEqual((out, self.svc.pending_edits()), ([1], []))            # all staged, then all discarded
        self.svc.stage(picks[0])
        before = self.svc.pending_edits()
        with self.assertRaises(ValueError):
            self.svc.stage_all([picks[1], {"kind": "decision", "key": "nope"}])
        self.assertEqual(self.svc.pending_edits(), before)


class Gate(unittest.TestCase):
    OK = {"instance": "sonarr", "keys": "qxr,taoe", "to": "above:prof", "from": "ladder"}

    def test_exact_shape(self):
        self.assertEqual(S.rank_order_refusal(self.OK), "")
        self.assertEqual(S.rank_order_refusal(dict(self.OK, every="1")), "")
        for bad in (dict(self.OK, every="2"), dict(self.OK, confirmed="1"), dict(self.OK, **{"from": "organize"}),
                    dict(self.OK, keys="QXR"), dict(self.OK, keys=",".join(["qxr"] * 13)), dict(self.OK, to="top"),
                    dict(self.OK, to="above:prof\n"), dict(self.OK, instance="a b"),
                    {k: v for k, v in self.OK.items() if k != "from"}):
            self.assertTrue(S.rank_order_refusal(bad), bad)
        self.assertEqual(S.rank_order_refusal(dict(self.OK, keys="qxr", to="top")), "")

    def test_script_may_send_rank_place_but_never_the_group_move(self):
        self.assertEqual([p in S.JS_POSTS for p in (S.RANK_PLACE_POST, S.RANK_ORDER_POST)], [True, False])
        self.assertTrue(S.RANK_ORDER_POST in S.CHANGE_POSTS)
        with open(os.path.join(ROOT, "ui", "js", "lib", "net.mjs")) as fh:
            self.assertNotIn(S.RANK_ORDER_POST, fh.read())

    def test_the_approval_list_names_the_rank_place_exception(self):
        with open(os.path.join(ROOT, "AGENTS.md")) as fh:
            agents = fh.read()
        para = agents.split("- **Page script (1.1.0):**", 1)[1].split("\n\n", 1)[0]
        self.assertIn("SEARCH_NOW_POST", para)
        self.assertIn("`/changes/rank-order` stays a form the owner submits after its preview, never in `JS_POSTS`", para)
        with open(os.path.join(ROOT, "docs", "write-gates.md")) as fh:
            gates = fh.read()
        self.assertIn("`POST /changes/rank-order`", gates)
        # 1.3.0 (I10-6): the approval itself is in the one list, not in AGENTS.md too
        self.assertRegex(gates, r"(?m)^\| `/changes/rank-place` \| [^|]*`RANK_PLACE_POST`[^|]*\| Staged \| 2026-12-21 \|$")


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

    def post(self, path, body):
        return self.req("POST", path, body, dict(self.origin, **HTML))

    def page(self, path):
        code, body, _ = self.req("GET", path)
        self.assertEqual(code, 200, path)
        return Ladder(body.decode())

    def test_one_row_one_unstage(self):
        """1.1.3 (Q-01): on the Ladder and on Changes, with the digest check kept"""
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "sartre", "value": 4210})
        self.svc.stage_rank_place("sev", "radarr", "up")
        L = self.page("/ladder?lib=radarr")
        self.assertEqual([(lib, lacks(w, *names)) for (lib, w, _), names in
                          zip(L.staged_list, (("x265 SEV", "x265 Prof"), ("x265 Sartre", "4210")))
                          if len(L.staged_list) == 2], [("radarr", []), ("sonarr", [])])
        got = [f.hidden for f in self.page("/changes").forms_to("/changes/remove")]
        self.assertEqual(sorted(f["index"] for f in got), ["0", "1"])
        self.assertEqual({f["index"]: f["digest"] for f in got},
                         {f.hidden["index"]: f.hidden["digest"] for _, _, f in L.staged_list})
        i, dg = "1", next(f["digest"] for f in got if f["index"] == "1")
        js = dict(self.origin, **LE.JS)
        self.svc.stage_rank_place("sartre", "radarr", "up")            # another tab builds on it: the row changed
        a = json.loads(self.req("POST", "/changes/remove", {"index": i, "digest": dg}, js)[1])
        self.assertIn("staged list changed", a["error"])               # a refusal: its exact words
        self.assertEqual(len(self.svc.pending_edits()), 4)
        row = [e for e in self.svc.pending_edits() if e["kind"] == "place"][0]
        a = json.loads(self.req("POST", "/changes/remove", {"index": "1", "digest": S.edit_digest(row)}, js)[1])
        self.assertTrue(a["ok"], a)
        self.assertEqual((a["unstaged"], sorted(a["with"]), a["staged"]), (1, [2, 3], 1))
        self.assertEqual([e["kind"] for e in self.svc.pending_edits()], ["score"])

    def test_organize_redirects_to_the_ladder(self):
        code, _, r = self.req("GET", "/tiers/organize?lib=radarr")
        self.assertEqual(code, 303)
        self.assertEqual(r.getheader("Location"), "/ladder?lib=radarr")
        code, _, r = self.req("GET", "/tiers/organize?lib=%3Cb%3E&open=Mine")
        self.assertEqual(r.getheader("Location"), "/ladder?open=Mine#own-mine")
        code, _, r = self.req("GET", "/tiers/organize")
        self.assertEqual(r.getheader("Location"), "/ladder")

    def test_styles_reads_only(self):
        P = self.page("/styles/about?lib=sonarr")
        self.assertEqual({f.action for f in P.main.forms if f.method == "post"} & {
            S.LEGACY_POST, S.RANK_PLACE_POST, S.LEGACY_STEP_POST, S.CTIER_POST, "/changes/score", S.RANK_ORDER_POST},
            set())
        self.assertTrue("/ladder?lib=sonarr" in P.section("ladder").hrefs)
        self.assertTrue(P.has("lists"))                        # its own settings stay: the lists, the guards
        self.assertEqual([x for x in P.hrefs if x.startswith("/tiers/organize")], [])

    def test_sidebar_and_page(self):
        self.assertEqual(dict(S.NAV_MORE)["Ranks and profiles"][0], ("/ladder", "Ladder"))
        L = self.page("/ladder?lib=sonarr")
        self.assertFalse(L.has("lprev"))                       # no preview until one is asked for
        self.assertEqual([f.hidden["do"] for f in self.page("/ladder?lib=sonarr&tab=own").section("own").forms], ["add"])
        group = next(f for f in L.main.forms if f.node.get("id") == "lgroup")
        self.assertEqual((group.method, group.action, group.hidden), ("get", "/ladder", {"lib": "sonarr"}))
        self.assertEqual(set(group.ticks["k"]), {r.key for r in L.rows if r.level})       # each movable rank has a tick
        self.assertEqual({r.tick for r in L.rows if r.level}, {False})
        # a row's place in every library is a preview: a GET of the same form
        for r in L.rows:
            every = [b for f in r.forms for b in f.buttons if b.get("name") == "every"]
            self.assertEqual(len(every), 1 if r.kind == "rank" and r.level else 0, r.key)
            self.assertEqual({(b.get("formaction"), b.get("formmethod"), b.get("value")) for b in every},
                             {("/ladder", "get", "1")} if every else set())
        self.assertEqual([x for x in L.hrefs if x.startswith("/tiers/organize")], [])

    def test_no_script_group_move(self):
        L = self.page("/ladder?lib=sonarr&k=taoe&k=tigole&to=above%3Asev")
        self.assertEqual(self.svc.pending_edits(), [])         # the preview stages nothing
        self.assertEqual([r.key for r in L.rows if r.tick], ["taoe", "tigole"])            # still ticked
        prev = L.section("lprev")
        self.assertEqual([n.get("data-key") for n in prev.all(data_moved=True)], ["taoe", "tigole"])
        fields = prev.form(S.RANK_ORDER_POST).sends()
        code, _, r = self.post(S.RANK_ORDER_POST, fields)
        self.assertEqual(code, 303)
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr&row=taoe&msg="), r.getheader("Location"))
        s = scores(self.svc)
        self.assertEqual([s[k] for k in ("taoe", "tigole", "sev")], [4700, 4200, 3700])
        # a form outside the shape stages nothing
        n = len(self.svc.pending_edits())
        code, _, _ = self.post(S.RANK_ORDER_POST, dict(fields, extra="1"))
        self.assertEqual(len(self.svc.pending_edits()), n)

    def test_every_library_button_previews_first(self):
        # a row's Every library… sends its Move form's fields as a GET
        body = self.page("/ladder?lib=sonarr").row("qxr").move("place").sends(place="above:sartre", every="1")
        self.assertEqual(body, {"instance": "sonarr", "key": "qxr", "from": "ladder", "do": "place",
                                "place": "above:sartre", "every": "1"})
        prev = self.page("/ladder?" + urllib.parse.urlencode(body)).section("lprev")
        self.assertEqual(self.svc.pending_edits(), [])
        self.assertEqual({n.get("data-lib") for n in prev.all(data_ranks=True)},
                         {"sonarr", "sonarr-kids", "radarr", "radarr-disney"})
        self.assertEqual({n.get("data-lib") for n in prev.all(data_skip=True)}, {"radarr-4k", "sonarr-4k", "sonarr-cartoons",
                                                                             "radarr-archive"})
        self.assertEqual(prev.form(S.RANK_ORDER_POST).sends(), {"instance": "sonarr", "keys": "qxr", "to": "above:sartre",
                                                                "from": "ladder", "every": "1"})


class Script(unittest.TestCase):
    def test_every_library_button_is_never_sent_in_place(self):
        with open(os.path.join(ROOT, "ui", "js", "lib", "ladder-edit.mjs")) as fh:
            src = fh.read()
        self.assertIn('by?.hasAttribute("formaction")', src)
        self.assertIn("above:${lvlBelow}", src)                # a drop picks just above / below by name

    def test_unstage_in_place_on_the_ladder(self):
        # 1.1.2 (decision 5): the Ladder's Unstage goes through dialog-inplace.mjs's unstageInPlace (its digest checked
        # on the server); the page marks it for no other script, and without script it is the same form
        with open(os.path.join(ROOT, "ui", "js", "lib", "ladder-edit.mjs")) as fh:
            src = fh.read()
        self.assertIn('import { UNSTAGE, unstageInPlace } from "./dialog-inplace.mjs";', src)
        self.assertIn('form.closest(".lstagedp")', src)
        import service as S
        S.PAGE_PREFS.lib = None
        h = S.inplace_forms("<aside class=lstagedp><ul><li>x " + S.post_form(
            S.UNSTAGE_POST, {"index": "0", "digest": "0" * 12, "back": "ladder", "lib": "sonarr"}, "Unstage", "small")
            + "</li></ul></aside>")
        self.assertFalse(read(h).form(S.UNSTAGE_POST).inplace)


if __name__ == "__main__":
    unittest.main()
