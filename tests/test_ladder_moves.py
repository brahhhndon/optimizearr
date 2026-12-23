"""1.1.2, the owner's decisions 1, 2, 4 and 12 of 2026-12-21: the Ladder is the one rank editor.
- just above / just below a named rank (no tie unless "same level as" is picked), stored as "slot:<rank>" places;
- ▲ and ▼ swap with the rank above or below, never a tie;
- a group move with a preview (a GET that stages nothing), staged as one change by RANK_ORDER_POST's exact shape;
- "In every Managed library": the same place in each Managed library with the ranks, the rest skipped and said;
- /tiers/organize redirects to the Ladder; Ranks and Preferences only read; AGENTS.md names /changes/rank-place.
Everything only stages (the pending files), never an arr. Offline: the test config (made-up names).
Run: python3 -m unittest tests.test_ladder_moves -v"""
import json
import os
import re
import sys
import unittest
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
import test_rank_places as RP  # noqa: E402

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
        self.assertIn("shares its level", str(e.exception))
        fin = S.ladder_reorder(info, ["mid", "midweb", "trusted265"], "above", "tigole")
        self.assertEqual({fin[k] for k in ("mid", "midweb", "trusted265")}, {2700})
        self.assertEqual(fin["tigole"], 2200)

    def test_move_list_offers_just_above_below_and_a_tie_only_as_its_own_choice(self):
        opts = S.rank_place_options(self.svc.load_model(), "sonarr", "qxr")
        toks = [t for t, _, _ in opts]
        self.assertIn("above:prof", toks)
        self.assertIn("below:taoe", toks)
        self.assertIn("with:sartre", toks)
        self.assertNotIn("below:sartre", toks)                 # it stands there already
        self.assertNotIn("above:taoe", toks)
        h = S.render_ladder(S.ladder_view(self.svc, "sonarr"))
        row = h.split("id='lr-qxr'", 1)[1].split("</tr>", 1)[0]
        self.assertIn("<optgroup label='Just above'>", row)
        self.assertIn("<optgroup label='Just below'>", row)
        self.assertIn("<optgroup label='Same level as (a tie)'>", row)


class PlacesKept(CH.Base):
    def test_every_place_the_ladder_offers_can_be_staged(self):
        """WHO-SMALL-4: Tier 6, Tier 7 and the compact ranks were offered places staging always refused"""
        c = self.live_cfg()
        libs = [n for n, i in c["instances"].items() if i.get("mode") == "tiered"]
        self.assertIn("sonarr", libs)
        for lib in libs:
            v = S.ladder_view(self.svc, lib)
            offered = {(k, t) for k, o in v["rank_opts"].items() for t, _, _ in o if t != "default"}
            self.assertTrue(offered)
            self.assertIn(("qxr", "above:prof"), offered)                       # the good ones are still there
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
        h = S.render_ladder(v)
        row = h.split("id='lr-mid'", 1)[1].split("</tr>", 1)[0]
        self.assertNotIn("value='up'", row)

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
        text = " ".join(done)
        for skipped in ("radarr-4k", "sonarr-4k", "sonarr-cartoons"):
            self.assertIn(skipped, text)
        self.assertIn("skipped", text)
        for n in libs:
            self.assertEqual(scores(self.svc, n)["qxr"], 4200, n)

    def test_preview_stages_nothing_and_names_the_libraries(self):
        pv = S.ladder_preview(self.svc, "sonarr", ["qxr"], "above:sartre", every=True)
        self.assertEqual(self.svc.pending_edits(), [])
        self.assertEqual(pv["order"][0][0], "prof")
        self.assertEqual([k for k, *_ in pv["order"]][:4], ["prof", "sev", "qxr", "sartre"])
        names = {n: (c, w) for n, c, w in pv["libs"]}
        self.assertEqual(names["sonarr"][0], 2)
        self.assertIn("Read only", names["radarr-4k"][1])
        self.assertIn("Language guards only", names["sonarr-4k"][1])
        h = S.render_ladder(dict(S.ladder_view(self.svc, "sonarr"), preview=pv))
        prev = h.split("id=lprev", 1)[1].split("</section>", 1)[0]
        f = forms(prev, S.RANK_ORDER_POST)
        self.assertEqual(len(f), 1)
        for fld in ("name='instance' value='sonarr'", "name='keys' value='qxr'", "name='to' value='above:sartre'",
                    "name='from' value='ladder'", "name='every' value='1'"):
            self.assertIn(fld, f[0])
        self.assertNotIn("data-inplace", f[0])                 # a form the owner submits, never script's
        self.assertIn("Skipped:", prev)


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
        self.assertNotIn(S.MOVE_JOINED, first)
        done = self.svc.stage_rank_place("sartre", "radarr", "up")[0]           # swaps with Prof, now below SEV
        self.assertIn(S.MOVE_JOINED, done)
        edits = self.svc.pending_edits()
        self.assertEqual(S.staged_count(edits), 1)
        self.assertIn("Unstage takes back all 3", S.staged_words(edits)[0])
        self.svc.unstage(1)
        self.assertEqual((self.svc.pending_edits(), self.scores()), ([], live))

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
        self.assertIn(1, lines)

    def test_a_rank_of_the_move_placed_by_hand_stays_with_it(self):
        self.svc.stage_rank_place("sev", "radarr", "up")
        self.svc.stage({"kind": "place", "instance": "radarr", "key": "prof", "value": "with:sartre"})
        edits = self.svc.pending_edits()
        self.assertEqual((len(edits), S.staged_count(edits)), (2, 1))
        self.svc.stage({"kind": "place", "instance": "radarr", "key": "prof", "value": None})
        self.assertEqual(S.staged_count(self.svc.pending_edits()), 1)
        self.assertIn("x265 Prof back to its default place", S.staged_words(self.svc.pending_edits())[0])
        self.svc.unstage(0)
        self.assertEqual(self.svc.pending_edits(), [])

    def test_the_same_moves_staged_again_are_the_same_list(self):
        """the plan made for them still holds (the link is a fingerprint of the places, never a random id)"""
        self.svc.stage_rank_place("sev", "radarr", "up")
        one = self.svc.pending_edits()
        self.svc.unstage(0)
        self.svc.stage_rank_place("sev", "radarr", "up")
        self.assertEqual(self.svc.pending_edits(), one)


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
        self.assertIn(S.RANK_PLACE_POST, S.JS_POSTS)
        self.assertNotIn(S.RANK_ORDER_POST, S.JS_POSTS)
        self.assertIn(S.RANK_ORDER_POST, S.CHANGE_POSTS)
        with open(os.path.join(ROOT, "ui", "js", "lib", "net.mjs")) as fh:
            self.assertNotIn(S.RANK_ORDER_POST, fh.read())

    def test_agents_md_names_the_rank_place_exception(self):
        with open(os.path.join(ROOT, "AGENTS.md")) as fh:
            agents = fh.read()
        para = agents.split("- **Page script (1.1.0):**", 1)[1].split("\n\n", 1)[0]
        self.assertIn("SEARCH_NOW_POST", para)
        self.assertRegex(para, r"Approved by the owner on 2026-12-21, staging only: the Ladder's `/changes/rank-place`")
        with open(os.path.join(ROOT, "docs", "write-gates.md")) as fh:
            gates = fh.read()
        self.assertIn("`POST /changes/rank-order`", gates)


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

    def test_one_row_one_unstage(self):
        """1.1.3 (Q-01): on the Ladder and on Changes, with the digest check kept"""
        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "sartre", "value": 4210})
        self.svc.stage_rank_place("sev", "radarr", "up")
        for path in ("/ladder?lib=radarr", "/changes"):
            h = self.req("GET", path)[1].decode()
            self.assertEqual(h.count("action='/changes/remove'"), 2, path)
            self.assertIn("x265 SEV and x265 Prof swap places", h)
        i, dg = re.search(r"name='index' value='(1)'><input type=hidden name='digest' value='([0-9a-f]{12})'", h).groups()
        js = dict(self.origin, **LE.JS)
        self.svc.stage_rank_place("sartre", "radarr", "up")            # another tab builds on it: the row changed
        a = json.loads(self.req("POST", "/changes/remove", {"index": i, "digest": dg}, js)[1])
        self.assertIn("staged list changed", a["error"])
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

    def test_ranks_reads_only(self):
        h = self.req("GET", "/tiers?lib=sonarr")[1].decode()
        posts = set(re.findall(r"<form[^>]*method=post[^>]*action='([^']+)'", h))
        for route in (S.LEGACY_POST, S.RANK_PLACE_POST, S.LEGACY_STEP_POST, S.CTIER_POST, "/changes/score",
                      S.RANK_ORDER_POST):
            self.assertNotIn(route, posts)
        self.assertIn("<a href='/ladder?lib=sonarr'>Edit on the Ladder →</a>", h)   # ranks-16: one link, this library
        self.assertNotIn("/tiers/organize", h)

    def test_preferences_has_no_ordering_controls(self):
        h = self.req("GET", "/preferences?lib=sonarr")[1].decode()
        self.assertFalse(forms(h, S.RANK_PLACE_POST))
        self.assertIn("Edit on Ladder →", h)
        self.assertIn("id=lists", h)                           # its own settings stay: the lists, the guards
        self.assertNotIn("/tiers/organize", h)

    def test_sidebar_and_page(self):
        self.assertEqual(dict(S.NAV_MORE)["Ranks and profiles"][0], ("/ladder", "Ladder"))
        h = self.req("GET", "/ladder?lib=sonarr")[1].decode()
        self.assertNotIn("preview</span>", h)
        self.assertIn("<h2>Your own ranks</h2>", h)            # Organize's, here now
        self.assertIn("id=lgroup", h)
        self.assertIn("form=lgroup", h)
        self.assertIn("Every library…", h)
        self.assertNotIn("/tiers/organize", h)

    def test_no_script_group_move(self):
        code, body, _ = self.req("GET", "/ladder?lib=sonarr&k=taoe&k=tigole&to=above%3Asev")
        h = body.decode()
        self.assertEqual(code, 200)
        self.assertEqual(self.svc.pending_edits(), [])         # the preview stages nothing
        self.assertIn("Preview: sonarr after this move", h)
        self.assertIn("name='k' value='taoe' form=lgroup aria-label='Tick", h.replace("name=k", "name='k'"))
        f = forms(h.split("id=lprev", 1)[1], S.RANK_ORDER_POST)[0]
        fields = dict(re.findall(r"name='([^']+)' value='([^']*)'", f))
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
        code, body, _ = self.req("GET", "/ladder?instance=sonarr&key=qxr&from=ladder&do=place&place=above%3Asartre"
                                        "&every=1")
        h = body.decode()
        self.assertEqual(code, 200)
        self.assertEqual(self.svc.pending_edits(), [])
        prev = h.split("id=lprev", 1)[1].split("</section>", 1)[0]
        self.assertIn("<li>sonarr: ", prev)
        self.assertIn("<li><bdi class=libn>sonarr-4k</bdi>: Language guards only", prev)
        self.assertIn("<li><bdi class=libn>radarr-4k</bdi>: Read only", prev)
        self.assertIn("name='every' value='1'", prev)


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
        self.assertNotIn("data-inplace", h)


if __name__ == "__main__":
    unittest.main()
