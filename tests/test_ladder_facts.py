"""What the Ladder does today, as facts a redraw must keep: what each row is and holds, what ▲ and ▼ stage on every
kind of row, that every place a Move list offers stages, where the lines where upgrades stop are drawn, and an anime or
4K library's own table. Each press is the page's own form, sent as a browser sends it. Offline, made-up
names.
Run: python3 -m unittest tests.test_ladder_facts -v"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402
from ladder_facts import KINDS, Ladder, lacks, read  # noqa: E402

LIBS = ("sonarr", "radarr")


class Served(CH.Base):
    """the page over HTTP, with one rank of the owner's own in each library"""
    req, origin = CH.Pages.req, CH.Pages.origin

    def setUp(self):
        super().setUp()
        c = self.live_cfg()
        for lib in LIBS:
            c["instances"][lib]["custom_tiers"] = [{"name": "Mine", "groups": ["AAAx"], "codec": "x265", "score": 2600}]
        self.write(c)
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def write(self, c):
        with open(self.cpath, "w") as fh:
            json.dump(c, fh)
        self.svc.reload_if_changed()

    def ladder(self, path):
        code, body, _ = self.req("GET", path.split("#")[0])
        self.assertEqual(code, 200, path)
        return Ladder(body.decode())

    def press(self, form, **typed):
        """send a form as a browser does -> the page it lands on; a refusal fails the test"""
        code, _, r = self.req("POST", form.action, form.sends(**typed), dict(self.origin, Accept="text/html"))
        to = r.getheader("Location") or ""
        self.assertEqual((code, "error=" in to), (303, False), (form.action, form.sends(**typed), to))
        return self.ladder(to)

    def staged(self):
        """the staged changes, each as (what, whose, value)"""
        return [(e["kind"], e.get("key"), e["value"]["score"] if e["kind"] == "ctier" else e.get("value"))
                for e in self.svc.pending_edits()]

    def there_and_back(self, lib, key, do):
        """▲ then ▼ (or the other way round) on one row -> (its page before, after the first press, after the second;
        None when the way back isn't offered)"""
        self.svc.discard()
        a = self.ladder("/ladder?lib=" + lib)
        b = self.press(a.row(key).move(do))
        back = b.row(key).move("down" if do == "up" else "up")
        return a, b, self.press(back) if back else None


class Rows(Served):
    """what each row says of itself, and the controls it holds"""

    def check(self, L):
        self.assertTrue(L.rows)
        self.assertEqual(len(set(L.keys())), len(L.rows))
        self.assertEqual([r.id for r in L.rows], [S.ladder_row_id(r.key) for r in L.rows])
        self.assertEqual({r.kind for r in L.rows} - set(KINDS), set())
        self.assertEqual([r.score for r in L.rows], sorted((r.score for r in L.rows), reverse=True))      # best first
        for r in L.rows:
            self.assertEqual(lacks(r.text, r.name), [])
            self.assertNotEqual(r.now, r.score, r.key)          # its score today only when it differs
            typed = r.move("score")
            shown = typed.typed["value"].replace(",", "") if typed else r.text.replace(",", "")
            self.assertEqual(lacks(shown, str(r.score)), [], r.key)                                 # the score it shows
        for lvl in {r.level for r in L.rows if r.level}:
            self.assertEqual(len({r.score for r in L.rows if r.level == lvl}), 1, lvl)               # one score a level

    def test_every_row_says_what_it_is(self):
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            self.check(L)
            self.assertEqual({r.kind for r in L.rows}, set(KINDS), lib)       # this library has a row of every kind
            self.assertEqual((L.staged_keys(), L.library), ([], lib))
        L = self.press(L.row("qxr").move("place"), place="above:sev")
        self.check(L)
        self.assertEqual((L.row("qxr").now, L.row("qxr").score, L.row("qxr").staged), (3700, 4700, True))

    CONTROLS = {"rank": {"up", "down", "place", "score"}, "legacy": {"up", "down", "place", "score"},
                "own": {"up", "down", "place"}, "x264": {"score"}, "large": {"score"}, "none": set(), "lq": set()}

    def test_no_control_is_lost(self):
        """each kind's controls, their routes and exactly the fields they post (script_form_refusal checks the fields)"""
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            got = {k: set() for k in KINDS}
            for r in L.rows:
                got[r.kind] |= set(r.moves())
                self.assertEqual(len(r.forms), len(r.moves()), r.key)         # no form this test doesn't know
                self.assertEqual(r.tick, False if r.level else None, r.key)
                route, back = {"rank": (S.RANK_PLACE_POST, "from"), "legacy": (S.LEGACY_STEP_POST, "back"),
                               "own": (S.CTIER_POST, "back")}.get(r.kind, (None, None))
                shown = str(r.score)
                for do in ("up", "down"):
                    f = r.move(do)
                    if f:
                        self.assertEqual((f.action, f.inplace, f.sends()), (route, True, {
                            "do": do, "instance": lib, "key": r.key, back: "ladder", "shown": shown}))
                f = r.move("place")
                if f:
                    self.assertEqual((f.action, f.inplace), (S.LEGACY_POST if r.kind == "legacy" else route, True))
                    self.assertEqual(f.sends(place="x"), dict(
                        {"instance": lib, "key": r.key, back: "ladder", "place": "x"},
                        **({} if r.kind == "legacy" else {"do": "place"})))
                f = r.move("score")
                if f:
                    self.assertEqual((f.action, f.inplace), ("/changes/score", True))
                    self.assertEqual({k: v for k, v in f.sends(value="1").items() if k != "shown"},
                                     {"instance": lib, "key": r.key, "back": "ladder", "value": "1"})
            self.assertEqual(got, self.CONTROLS, lib)
            self.assertEqual([k for k in L.keys("rank") if not L.row(k).moves()], [])


class Arrows(Served):
    """CHG-2: what ▲ and ▼ stage, on every kind of row that has them"""

    def moves(self, kind):
        for lib in LIBS:
            for r in self.ladder("/ladder?lib=" + lib).rows:
                for do in ("up", "down"):
                    if r.kind == kind and r.move(do):
                        yield lib, r.key, do

    def passes_a_row(self, kind, bad=()):
        n = 0
        for lib, key, do in self.moves(kind):
            if (key, do) in bad:
                continue
            with self.subTest(lib=lib, row=key, press=do):
                a, b, _ = self.there_and_back(lib, key, do)
                i, j = a.keys().index(key), b.keys().index(key)
                self.assertTrue(j < i if do == "up" else j > i, f"row {i} -> {j}, {b.row(key).now} -> {b.row(key).score}")
                self.assertTrue(b.row(key).staged)
                n += 1
        self.assertTrue(n)

    def comes_back(self, kind):
        n = 0
        for lib, key, do in self.moves(kind):
            with self.subTest(lib=lib, row=key, press=do):
                a, _, c = self.there_and_back(lib, key, do)
                self.assertIsNotNone(c, "no way back")
                self.assertEqual((c.row(key).score, c.keys(), c.staged_keys()), (a.row(key).score, a.keys(), []))
                n += 1
        self.assertTrue(n)

    def test_an_x265_rank_swaps_with_the_next_level(self):
        for lib in LIBS:
            for do, key, other in (("up", "qxr", "sartre"), ("down", "qxr", "taoe")):
                self.svc.discard()
                a = self.ladder("/ladder?lib=" + lib)
                b = self.press(a.row(key).move(do))
                self.assertEqual(self.staged(), [("place", x, "slot:" + y) for x, y in
                                                 (((key, other), (other, key)) if do == "up" else ((other, key), (key, other)))])
                self.assertEqual((b.row(key).score, b.row(other).score), (a.row(other).score, a.row(key).score))
                self.assertEqual(b.staged_keys(), sorted((key, other)))       # no other row changes
                self.assertEqual(len(b.staged_list), 1)                       # one change, one Unstage

    def test_an_x265_rank_passes_a_row_and_comes_back_to_nothing_staged(self):
        self.passes_a_row("rank")
        for lib, key, do in self.moves("rank"):
            with self.subTest(lib=lib, row=key, press=do):
                a, _, c = self.there_and_back(lib, key, do)
                self.assertEqual((c.keys(), self.staged()), (a.keys(), []))

    def test_your_own_rank_passes_a_row_and_comes_back_to_its_score(self):
        self.passes_a_row("own")
        self.comes_back("own")

    def test_your_own_rank_back_at_its_score_leaves_nothing_staged(self):
        for do in ("up", "down"):
            self.there_and_back("sonarr", "Mine", do)
            self.assertEqual(self.staged(), [], do)

    def test_back_at_its_score_takes_off_its_own_change_only(self):
        """a label's and an own rank's way back drops that one edit: another library's, and another rank's, stay"""
        for lib, other in (("sonarr", "radarr"), ("radarr", "sonarr")):
            for key in ("legacy264", "Mine"):
                with self.subTest(lib=lib, row=key):
                    self.svc.discard()
                    self.press(self.ladder("/ladder?lib=" + other).row(key).move("up"))
                    self.press(self.ladder("/ladder?lib=" + lib).row("qxr").move("up"))
                    keep = [e for e in self.svc.pending_edits()]
                    a = self.press(self.ladder("/ladder?lib=" + lib).row(key).move("up"))
                    self.assertEqual(len(self.svc.pending_edits()), len(keep) + 1)
                    self.press(a.row(key).move("down"))
                    self.assertEqual(self.svc.pending_edits(), keep)

    def test_an_own_rank_changed_in_another_way_stays_staged(self):
        """back at its score, with its groups changed: the change of its groups stays"""
        f = {"do": "edit", "instance": "sonarr", "key": "Mine", "name": "Mine", "groups": "AAAx BBBx", "codec": "x265"}
        self.svc.stage_custom_tier(self.svc.custom_tier_request(f))
        self.press(self.press(self.ladder("/ladder?lib=sonarr").row("Mine").move("up")).row("Mine").move("down"))
        self.assertEqual([e["value"]["groups"] for e in self.svc.pending_edits() if e["kind"] == "ctier"], [["AAAx", "BBBx"]])

    def test_a_score_of_your_own_in_the_config_is_where_a_label_goes_back_to(self):
        c = self.live_cfg()
        c["instances"]["sonarr"]["score_overrides"] = dict(c["instances"]["sonarr"].get("score_overrides") or {}, legacy264=2010)
        self.write(c)
        a, _, back = self.there_and_back("sonarr", "legacy264", "up")
        self.assertEqual((a.row("legacy264").score, back.row("legacy264").score, self.staged()), (2010, 2010, []))

    def test_a_typed_score_that_is_only_staged_is_where_the_presses_go_back_to(self):
        """CODE-3: ▲ then ▼ left a score typed and staged for another, or found no way back"""
        for typed in (600, 4162, 6442):
            for first, back in (("up", "down"), ("down", "up")):
                for times in (1, 2):
                    with self.subTest(typed=typed, press=first, times=times):
                        self.svc.discard()
                        self.svc.stage({"kind": "score", "instance": "sonarr", "key": "legacy264", "value": str(typed)})
                        was = self.svc.pending_edits()
                        L = self.ladder("/ladder?lib=sonarr")
                        if not L.row("legacy264").move(first):
                            continue
                        for do in (first,) * times + (back,) * times:
                            f = L.row("legacy264").move(do)
                            if f is None:
                                self.assertEqual((do, times), (first, 2))          # the end of the ladder
                                break
                            L = self.press(f)
                            if not self.svc.pending_edits():                       # the live score: nothing is staged there
                                self.assertEqual(L.row("legacy264").score, 1990)
                                break
                        else:
                            self.assertEqual(self.svc.pending_edits(), was)

    def test_an_own_rank_at_a_staged_score_goes_back_to_it(self):
        self.svc.stage({"kind": "ctier", "instance": "sonarr", "key": "mine",
                        "value": dict(S.live_custom_tier(self.svc.load_model(), "sonarr", "mine"), score=612)})
        was = self.svc.pending_edits()
        for a, b in (("up", "down"), ("down", "up")):
            self.press(self.press(self.ladder("/ladder?lib=sonarr").row("Mine").move(a)).row("Mine").move(b))
            self.assertEqual(self.svc.pending_edits(), was, a)

    def test_a_press_on_an_old_page_is_refused(self):
        """the page showed another score than the row has now (another tab moved it): nothing more is staged"""
        for key in ("legacy264", "Mine", "qxr"):
            with self.subTest(row=key):
                self.svc.discard()
                f = self.ladder("/ladder?lib=sonarr").row(key).move("up")
                self.press(f)
                was = self.svc.pending_edits()
                code, _, r = self.req("POST", f.action, f.sends(), dict(self.origin, Accept="text/html"))
                self.assertEqual((code, "error=" in r.getheader("Location")), (303, True))
                self.assertEqual(self.svc.pending_edits(), was)

    def test_the_end_of_the_ladder_is_still_refused(self):
        with self.assertRaisesRegex(ValueError, "at the top place already: nothing was staged"):
            self.svc.stage_legacy_step("legacy265", "sonarr", "up")

    def test_what_a_legacy_label_stages(self):
        """the score of the next spot between two rows (1.1.4 took the nearest place, a row passed or not)"""
        got = {}
        for lib in LIBS:
            for _, key, do in [m for m in self.moves("legacy") if m[0] == lib]:
                self.svc.discard()
                a = self.ladder("/ladder?lib=" + lib)
                b = self.press(a.row(key).move(do))
                self.assertEqual(self.staged(), [("score", key, b.row(key).score)])
                self.assertEqual(b.staged_keys(), [key])
                got[lib, key, do] = (a.row(key).score, b.row(key).score)
        self.assertEqual(got, {
            ("sonarr", "legacy265", "down"): (5600, 5100), ("sonarr", "legacy264", "up"): (1990, 2350),
            ("sonarr", "legacy264", "down"): (1990, 1700), ("sonarr", "legacy264lo", "up"): (1050, 2100),
            ("sonarr", "legacy264lo", "down"): (1050, 500),
            ("radarr", "legacy265", "down"): (5600, 5100), ("radarr", "legacy264hq", "up"): (2450, 2600),
            ("radarr", "legacy264hq", "down"): (2450, 2100), ("radarr", "legacy264", "up"): (1990, 2350),
            ("radarr", "legacy264", "down"): (1990, 1700), ("radarr", "legacy264lo", "up"): (1050, 2100),
            ("radarr", "legacy264lo", "down"): (1050, 500)})

    def test_a_legacy_label_passes_a_row(self):
        self.passes_a_row("legacy")

    def test_a_legacy_label_comes_back(self):
        self.comes_back("legacy")
        self.assertEqual(self.staged(), [])


class Places(Served):
    """WHO-SMALL-4: a Move list offers only places that stage"""

    def every_place(self, kind):
        n = 0
        for lib in LIBS:
            self.svc.discard()
            for r in [r for r in self.ladder("/ladder?lib=" + lib).rows if r.kind == kind]:
                f = r.move("place")
                for place, words, score in (f.places["place"] if f else ()):
                    if place == S.RANK_PLACE_OWN or r.score == score:
                        continue                                # "your own score…" stages nothing; the place it has now
                    with self.subTest(lib=lib, row=r.key, place=place):
                        code, _, res = self.req("POST", f.action, f.sends(place=place), dict(self.origin, Accept="text/html"))
                        self.assertEqual((code, "msg=" in res.getheader("Location")), (303, True), words)
                        self.assertTrue(self.staged())
                        self.svc.discard()
                        n += 1
        self.assertGreater(n, 3)

    def test_every_place_an_x265_rank_is_offered_stages(self):
        self.every_place("rank")

    def test_every_place_a_legacy_label_is_offered_stages(self):
        self.every_place("legacy")

    def test_a_label_over_the_line_is_not_offered_never_replaced(self):
        """it is never replaced already, so that place would stage nothing"""
        L = self.ladder("/ladder?lib=sonarr")
        self.assertNotIn("never", L.row("legacy265").move("place").offers())
        self.assertIn("never", L.row("legacy264").move("place").offers())

    def test_every_place_your_own_rank_is_offered_stages(self):
        self.every_place("own")

    def test_the_score_a_place_says_is_the_score_it_gets(self):
        f = self.ladder("/ladder?lib=sonarr").row("qxr").move("place")
        for place, words, score in f.places["place"]:
            if place in ("above:prof", "with:sartre", "below:taoe"):
                with self.subTest(place=place):
                    self.assertEqual(lacks(words, score), [])
                    self.assertEqual(self.press(f, place=place).row("qxr").score, score)
                    self.svc.discard()


class StopLines(Served):
    """where the lines where upgrades stop are drawn"""

    def in_place(self, L):
        """each line is under every row that reaches it and over every row that doesn't"""
        for x in L.lines:
            self.assertEqual(x.above, [r.key for r in L.rows if r.score >= x.at], x.at)

    def test_each_line_is_where_its_profiles_stop(self):
        for lib in LIBS:
            L = self.ladder("/ladder?lib=" + lib)
            self.in_place(L)
            stops = {p["until"] for p in L.profiles.values() if not p["never"]}
            self.assertEqual({x.at for x in L.lines}, stops, lib)
            self.assertEqual([x.after for x in L.lines], [False] * len(L.lines))
            for x in L.lines:
                self.assertEqual(lacks(x.text, x.at), [])
                self.assertEqual({L.profiles[p]["until"] for p in x.profiles} - {x.at}, set())

    def until(self, lib, score):
        return self.press(self.ladder("/ladder?lib=" + lib).section("lband").form("/changes/profile"), until_score=score)

    def test_a_staged_until_score_shows_on_its_profile(self):
        for lib in LIBS:
            # Careful names a rank the line passes: QxR in TV, Sartre for movies (from 1.2.10 QxR is under 4,100 already)
            was, to, rank = ("4,100", "4,700", "x265 Sartre (4,200)") if lib.startswith("radarr") else ("3,700", "4,200", "x265 QxR (3,700)")
            L = self.until(lib, to.replace(",", ""))
            self.assertEqual({p["until"] for p in L.profiles.values() if p["staged"] and not p["never"]}, {int(to.replace(",", ""))}, lib)
            self.assertEqual(len(L.staged_list), 1)
            self.assertIn("Careful: In " + lib + " the line where upgrades stop goes up from " + was + " to " + to, L.said[0])
            self.assertIn("over " + rank, L.said[0])
            self.svc.discard()
            if lib.startswith("radarr"):                  # 4,100 to 4,200 passes no rank: nothing to be careful about
                self.assertNotIn("Careful", self.until(lib, "4200").said[0])
                self.svc.discard()

    def test_a_staged_until_score_draws_its_line(self):
        """CHG-3: the lines are built from the live config, so a staged until score draws none: the table keeps the old
        one alone while Profiles and the Careful line say the new one"""
        for lib in LIBS:
            L = self.until(lib, "4200")
            self.in_place(L)
            self.assertEqual([x.at for x in L.lines if x.at == 4200], [4200], lib)
            self.svc.discard()


class Packs(Served):
    """an anime or 4K library has no ladder: its own formats and scores, to read"""

    def test_a_pack_library_shows_its_own_table(self):
        c = self.live_cfg()
        for name, app, pack in (("made-up-anime", "sonarr", "anime"), ("made-up-uhd", "radarr", "uhd")):
            c["instances"][name] = {"url": "http://made-up:1", "api_key_env": "MADE_UP_API_KEY", "app": app, "mode": "addon",
                                    "pack": pack, "score_profiles": ["HD"]}
        self.write(c)
        packs = {p["library"]: p for p in S.pack_ladders(self.svc)}
        for lib in ("made-up-anime", "made-up-uhd"):
            with self.subTest(lib=lib):
                L = self.ladder("/ladder?lib=" + lib)
                self.assertEqual((L.tables, L.rows, L.lines, [f for f in L.main.forms if f.method == "post"]),
                                 ([], [], [], []))
                self.assertEqual(lacks(L.main.text, lib, "Read only"), [])
                self.assertTrue(packs[lib]["rows"])
                got = [(n.text, n.up.text) for n in L.main.walk() if n.up and n.text != n.up.text and
                       n.text in {k for k, _, _ in packs[lib]["rows"]} and not n.links]
                self.assertEqual([k for k, _ in got], [k for k, _, _ in packs[lib]["rows"]])      # best first, each once
                self.assertEqual([k for (k, row), (_, s, kind) in zip(got, packs[lib]["rows"]) if lacks(row, s, kind)], [])
                other = next(p for p in packs if p != lib)
                self.assertEqual(lacks(L.main.text, other + ": what"), [other + ": what"])           # its own alone


class TheReader(unittest.TestCase):
    """ladder_facts itself: what it reads, and that it reads no class, tag or order of cells"""
    PAGE = ("<main><{t} data-oa=ladder><{r} class={c} id=lr-a data-key='a&amp;b' data-kind=rank data-name=A data-score=5 "
            "data-now='4' data-staged=''>{cells}</{r}><{r} data-cut=3 data-profiles='X | Y'><{d}>stop</{d}></{r}>"
            "<{r} id=lr-c data-key=c data-kind=lq data-name=C data-score=-1><{d}>C</{d}></{r}></{t}></main>")
    CELLS = ["<{d}>A</{d}>", "<{d}><form method=post action='/p' data-inplace><input type=hidden name=do value=up>"
             "<button>▲</button></form></{d}>", "<{d}><form method=post action='/q'><select name=place><option value='' "
             "selected disabled>pick</option><option value='top' data-score=9>top</option></select></form></{d}>"]

    def facts(self, c, t, r, d, cells):
        L = Ladder(self.PAGE.format(c=c, t=t, r=r, d=d, cells="".join(cells).format(d=d)))
        a = L.rows[0]
        return (L.keys(), a.kind, a.score, a.now, a.staged, a.moves(), a.move("up").sends(), a.move("place").offers(),
                a.move("place").sends(place="top"), [(x.at, x.profiles, x.above) for x in L.lines])

    def test_facts_only(self):
        want = (["a&b", "c"], "rank", 5, 4, True, ["up", "place"], {"do": "up"}, ["top"], {"place": "top"},
                [(3, ["X", "Y"], ["a&b"])])
        self.assertEqual(self.facts("x", "table", "tr", "td", self.CELLS), want)
        self.assertEqual(self.facts("other", "ol", "li", "div", self.CELLS[::-1]), want)

    def test_it_says_what_is_missing(self):
        L = Ladder(self.PAGE.format(c="x", t="table", r="tr", d="td", cells=""))
        for bad in (lambda: L.row("zz"), lambda: L.section("zz"), lambda: read("<p>").form("/x")):
            self.assertRaises(AssertionError, bad)
        self.assertEqual(lacks("sonarr: 3,700", "sonarr", 3700, 42), ["42"])


if __name__ == "__main__":
    unittest.main()
