"""1.0.4 UX, package P19: Ranks and Explain.

- 7.4 (+ext): the Ranks lead says "rank" (no rung), says # is the order and the "Tier N" in a name is only the format's
  name, says the arr replaces a file only for at least the minimum upgrade step more, counts a group on more than one
  rank once (two spellings of one name together) and says plainly where each spelling is.
- 5.17: only the library's own copies (Per-title copies) get a column, each headed by its profile's name; the copies
  it doesn't use fold under the table.
- 1.F53: the Lossless note counts the ranks that score 0 on this library's own ladder.
- 1.F75: the Ranks search filters Suggested ranks too.
- 1.F52: Explain says why Radarr/Sonarr scores a name 0 when the formats match (a name not tied to a title in the
  library); arrtool's explain answer says whether the arr tied it to a title.
- 3.F22: Explain says "no rank matched" and shows its What if link (arrtool's answer has an empty rank for none).
- 5.F11: a movie release pasted into Find is explained in the Radarr libraries only (an episode in Sonarr's), the
  library holding the title first."""
import html
import os
import re
import subprocess
import sys
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h))


ROWS = [{"tier": "sev", "cf": "x265 SEV", "kind": "x265", "groups": ["SEV", "Kira"],
         "scores": {"Standard": 4700, "Efficient": 4700, "Lossless": 4700, "Keep": 4700}},
        {"tier": "taoe", "cf": "x265 Tier 5 (TAoE)", "kind": "x265", "groups": ["TAoE"],
         "scores": {"Standard": 3200, "Efficient": 3200, "Lossless": 0, "Keep": 3200}},
        {"tier": "compact", "cf": "x265 Tier 8 compact", "kind": "x265", "groups": ["Vyndros"],
         "scores": {"Standard": 600, "Efficient": 2200, "Lossless": 0, "Keep": 600}},
        {"tier": "t1", "cf": "x264 Tier 1", "kind": "x264", "groups": ["SEV"],
         "scores": {"Standard": 1800, "Efficient": 1800, "Lossless": 1800, "Keep": 1800}},
        {"tier": "lq_soft", "cf": "LQ groups (last resort)", "kind": "last resort", "groups": ["KIRA"],
         "scores": {"Standard": -100, "Efficient": -100, "Lossless": -100, "Keep": -100}}]


def ladder(own=("Keep",), profiles=("1080p",)):
    return {"library": "radarr", "libraries": ["radarr"], "rows": ROWS, "sole": {},
            "variants": ["Efficient", "Lossless", "Keep"], "own": list(own), "profiles": list(profiles),
            "notes": {"Efficient": "stops upgrading at score 2,200", "Lossless": "2 lower x265 ranks on this ladder "
                      "score 0 (lossless audio wins)", "Keep": "upgrades off: the file it has stays"}}


class RanksLead(unittest.TestCase):
    """7.4 (+ext)"""
    def test_one_word_and_true_facts(self):
        lead = S.tiers_lead(ladder(), "radarr", ["Keep"])
        t = text(lead)
        self.assertNotIn("rung", lead)
        self.assertIn("Higher rows win", t)                                 # E32: no "Top = …; # is the order"
        self.assertNotIn("# is the order", t)
        self.assertIn("at least the profile's minimum upgrade step more", t)
        self.assertNotIn("a higher rung appears", t)
        self.assertNotIn("the rank's name says which", t)          # untrue for a group on two x265 ranks
        self.assertIn("Titles on 1080p use the Standard column", t)
        self.assertEqual(t.strip().count(". "), 2)                         # three short sentences: the rest is in the bullets
        notes = " ".join(S.tiers_notes(ladder(), ["Keep"]))
        self.assertIn("“x265 Tier 5 (TAoE)” is the format's name", notes)   # a name on this ladder, not a fixed one
        self.assertIn("Keep for titles on 1080p · Keep", notes)
        self.assertNotIn("is the format's name", " ".join(S.tiers_notes(dict(ladder(), rows=ROWS[:1]), [])))

    def test_one_spelling_of_the_upgrade_step_and_no_repeat(self):
        h = S.render_tiers(ladder())
        self.assertNotIn("min upgrade step", h)
        self.assertEqual(h.count("upgrade step"), 1)
        lead = h[h.index("<p class=pans>"):]
        self.assertLess(len(text(lead[:lead.index("</p>")])), 260)

    def test_two_spellings_are_one_group_said_once(self):
        t = " ".join(S.tiers_notes(ladder(), []))
        self.assertIn("2 groups are on more than one rank (Kira / KIRA, SEV)", t)
        self.assertIn("(for example WEB or disc, x265 or x264)", t)
        self.assertIn("Kira and KIRA are 2 spellings of one name: Kira is on x265 SEV, KIRA is on LQ, last resort.", t)
        self.assertEqual(S.ladder_spellings(ROWS), [[("Kira", "x265 SEV"), ("KIRA", "LQ, last resort")]])

    def test_three_spellings_and_more_names(self):
        rows = [{"tier": "a", "cf": "A", "groups": ["Kira", "Xa", "Ya", "Za"]},
                {"tier": "b", "cf": "B", "groups": ["KIRA", "XA", "YA", "ZA"]},
                {"tier": "c", "cf": "C", "groups": ["kira"]}]
        t = S.tiers_notes({"rows": rows}, [])
        self.assertIn("Kira, KIRA and kira are 3 spellings of one name: Kira is on A, KIRA is on B, kira is on C.", t)
        self.assertEqual(sum("spellings of one name" in x for x in t), 2)
        self.assertIn("… and 2 more names spelled more than one way.", t)

    def test_a_name_is_escaped(self):
        d = dict(ladder(profiles=["<b>x"]))
        lead = S.tiers_lead(d, "<lib>", ["Keep"])
        self.assertNotIn("<b>x", lead)
        self.assertIn("&lt;b&gt;x", lead)
        self.assertIn("&lt;lib&gt;", lead)
        h = S.render_tiers(d)
        self.assertNotIn("<b>x", h)
        self.assertIn("&lt;b&gt;x · Keep", h)


class OwnColumns(unittest.TestCase):
    """5.17 and 1.F53"""
    def test_only_keep_gets_a_column_named_after_its_profile(self):
        h = S.render_tiers(ladder(own=["Keep"]))
        head = h[h.index(">#</th>"):]
        head = head[:head.index("</tr>")]
        # review 8 (7): "1080p · Keep" under Keep shows its base only (the whole name on hover)
        self.assertIn("<th class=num title='1080p · Keep'>Keep <br><span class=mut>1080p</span>", head)
        self.assertIn("Standard <br><span class=mut>1080p</span>", head)
        self.assertNotIn("Efficient", head)
        self.assertNotIn("Lossless", head)
        fold = h[h.index("<details class=hfold><summary>Per-title copies off in radarr"):]
        fold = fold[:fold.index("</details>")]
        self.assertRegex(fold, r"Per-title copies off in [^:<]+: Efficient, Lossless</summary>")  # ranks-3
        self.assertIn("Per-title copies on <a class=nw href='/settings?tab=libraries'>Settings → Libraries</a>", fold)
        self.assertIn("1 rank scores differently:<ul class=alist><li>x265 Tier 8 compact: 2,200</li></ul>", fold)
        self.assertIn("2 ranks score differently:<ul class=alist><li>x265 Tier 5 (TAoE): 0</li><li>x265 Tier 8 compact: "
                      "0</li></ul>", fold)  # Lossless's (one rank a line)
        # the notes above the table are the library's own copies only
        notes = h[h.index("<ul class=mut>"):]
        notes = notes[:notes.index("</ul>")]
        self.assertIn("<b>Keep</b>", notes)
        self.assertNotIn("Efficient", notes)

    def test_a_phone_card_label_keeps_kind_and_profile_apart(self):
        h = S.render_tiers(ladder(own=["Keep"]))
        labels = set(re.findall(r"data-label='([^']*)'", h))
        self.assertIn("Standard 1080p", labels)
        self.assertIn("Keep 1080p", labels)          # review 8 (7): the copy's base profile under its kind
        self.assertFalse([x for x in labels if "Standard1080p" in x or "Keep1080p" in x], labels)

    def test_no_copies_no_columns(self):
        h = S.render_tiers(ladder(own=[], profiles=[]))
        self.assertIn(">Standard</th>", h)
        self.assertNotIn("<ul class=mut><li><b>", h[:h.index("<section class='ladder fold'>")])
        self.assertRegex(h, r"Per-title copies off in [^:<]+: Efficient, Lossless, Keep</summary>")  # ranks-3

    def test_an_old_shape_without_own_keeps_every_column(self):
        d = ladder()
        del d["own"]
        h = S.render_tiers(d)
        self.assertIn(">Efficient <br>", h)
        self.assertNotIn("Per-title copies off in radarr", h)  # ranks-3

    def test_lossless_counts_the_ranks_on_this_ladder(self):
        d = S.tiers_data()
        zero = d["variants"]["Lossless"]["zero_tiers"]
        rows = [{"tier": zero[0]}, {"tier": zero[1]}, {"tier": "t1"}]
        self.assertIn("2 lower x265 ranks on this ladder score 0", S.variant_notes(d, rows)["Lossless"])
        self.assertIn("1 lower x265 rank on this ladder scores 0", S.variant_notes(d, rows[:1])["Lossless"])
        self.assertIn(f"{len(zero)} lower x265 ranks score 0", S.variant_notes(d)["Lossless"])


class LadderFromTheService(C.ServiceBase):
    def test_each_library_its_own_copies(self):
        self.cfg["instances"]["sonarr"]["score_profiles"] = ["HD-1080p"]
        svc = self.service({})
        d = svc.tier_ladder("sonarr")
        self.assertEqual(d["own"], ["Efficient", "Keep"])
        self.assertEqual(d["profiles"], ["HD-1080p"])
        h = S.render_tiers(d)
        self.assertIn("HD-1080p · Efficient", h)
        self.assertRegex(h, r"Per-title copies off in [^:<]+: Lossless</summary>")  # ranks-3
        r = svc.tier_ladder("radarr")
        self.assertEqual(r["own"], ["Lossless"])
        on = {x["tier"] for x in r["rows"]}
        n = len([t for t in S.tiers_data()["variants"]["Lossless"]["zero_tiers"] if t in on])
        self.assertIn(f"{n} lower x265 rank", r["notes"]["Lossless"])


class SuggestedSearch(unittest.TestCase):
    """1.F75"""
    SUG = [{"group": "Lumenfall", "tier": "t1", "source": "trash", "grabs": 3},
           {"group": "PixelForge", "tier": "t2", "source": "trash", "grabs": 2}]

    def test_the_search_filters_suggested_ranks(self):
        h = S.suggested_ranks_html(self.SUG, False, "lumen")
        self.assertIn(">Lumenfall</a>", h)
        self.assertNotIn("PixelForge", h)
        self.assertIn("(1 of 2)", h)
        none = S.suggested_ranks_html(self.SUG, False, "<zz>")
        self.assertIn("No suggested group matches “&lt;zz&gt;”", none)
        self.assertNotIn("Lumenfall", none)
        self.assertIn("(2)</span>", S.suggested_ranks_html(self.SUG))

    def test_show_all_keeps_the_library(self):
        many = [{"group": f"Grp{i}", "tier": "t1", "source": "trash", "grabs": 1} for i in range(S.SUGGEST_SHOWN + 2)]
        h = S.suggested_ranks_html(many, False, "grp", "sonarr")
        self.assertIn("href='/tiers?sug=all&amp;q=grp&amp;lib=sonarr#suggested-ranks'", h)
        self.assertIn("href='/tiers?sug=all#suggested-ranks'", S.suggested_ranks_html(many))


class FakeCli:
    def __init__(self, answer):
        self.answer = answer

    def get(self, path):
        return self.answer


class ExplainAnswer(unittest.TestCase):
    """1.F52 and 3.F22, arrtool's side"""
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG)

    def test_no_rank_is_an_empty_rank_and_the_arr_tie_is_said(self):
        live = {"parsedMovieInfo": {"releaseGroup": "NOBODY"}, "customFormats": [], "customFormatScore": 0}
        r = T.explain_title(self.model, "radarr", FakeCli(live), "radarr", "Some.Film.2020.1080p.BluRay.x264-NOBODY")
        self.assertEqual(r["expected"]["tier"], "")
        self.assertIs(r["live"]["matched_title"], False)
        live["movie"] = {"id": 1}
        r = T.explain_title(self.model, "radarr", FakeCli(live), "radarr", "Some.Film.2020.1080p.BluRay.x264-NOBODY")
        self.assertIs(r["live"]["matched_title"], True)

    def test_a_ranked_name_keeps_its_rank(self):
        live = {"parsedMovieInfo": {"releaseGroup": "SEV"}, "customFormats": [{"name": "x265 SEV"}],
                "customFormatScore": 0}
        r = T.explain_title(self.model, "radarr", FakeCli(live), "radarr", "Some.Film.2020.1080p.BluRay.x265-SEV")
        self.assertIn("x265 SEV", r["expected"]["tier"])
        self.assertTrue(T.explain_unscored(r))

    def test_unscored_only_when_the_formats_match_and_no_title(self):
        base = {"live": {"formats": ["x265 SEV"], "score": 0, "matched_title": False},
                "expected": {"score": 4700}}
        self.assertTrue(T.explain_unscored(base))
        self.assertFalse(T.explain_unscored(dict(base, live=dict(base["live"], matched_title=True))))
        self.assertFalse(T.explain_unscored(dict(base, live=dict(base["live"], score=4700))))
        self.assertFalse(T.explain_unscored(dict(base, live=dict(base["live"], formats=[]))))
        self.assertFalse(T.explain_unscored(dict(base, expected={"score": 0})))
        self.assertFalse(T.explain_unscored({"live": base["live"]}))         # a library this tool doesn't score


class ExplainOrder(unittest.TestCase):
    """5.F11: arrtool lists the library whose arr tied the name to a title first"""
    def test_the_holding_library_first(self):
        import argparse
        import contextlib
        import io
        import json
        from unittest import mock
        model = T.Model(config_path=I.CONFIG)
        clients = {"radarr": (None, "radarr", "5"), "radarr-disney": (None, "radarr", "5")}

        def fake(model, n, cli, app, title):
            return {"instance": n, "app": app, "live": {"formats": [], "score": 0, "matched_title": n == "radarr-disney"}}
        args = argparse.Namespace(title=["Some.Film.2020.1080p.BluRay.x265-SEV"], titles_file=None, offline=False,
                                  only=None, fixtures=False, json=True)
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None: clients), \
                mock.patch.object(T, "explain_title", fake), contextlib.redirect_stdout(out):
            T.cmd_explain(model, args)
        res = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertEqual([r["instance"] for r in res["instances"]], ["radarr-disney", "radarr"])


class ExplainPage(unittest.TestCase):
    """1.F52, 3.F22 and 5.F11, the page's side"""
    def one(self, tier, score=75, matched=False):
        return {"instances": [{"instance": "radarr", "app": "radarr", "parsed_group": "NOBODY",
                               "live": {"formats": ["x264 Bluray source"], "score": score, "matched_title": matched},
                               "expected": {"formats": ["x264 Bluray source"], "score": 75, "tier": tier,
                                            "scores": {"x264 Bluray source": 75}}, "mismatch": []}]}

    def test_no_rank_matched_and_its_what_if_link(self):
        for tier in ("", "(no rank)"):
            h = S.render_explain(self.one(tier, 75, True), "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"])
            self.assertIn("no rank matched", h, tier)
            self.assertIn("href='/what-if?group=NOBODY'>place it in What if →</a>", h, tier)
            self.assertNotIn("scores a name only", h)

    def test_a_ranked_answer_says_its_rank(self):
        h = S.render_explain(self.one("x265 SEV", 4700, True), "A.Film.2020.1080p.BluRay.x265-SEV", None, ["radarr"])
        self.assertIn("<b>x265 SEV</b>", h)
        self.assertNotIn("place it in What if", h)

    def test_zero_from_the_arr_is_explained(self):
        h = S.render_explain(self.one("", 0, False), "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"])
        self.assertIn("Radarr scores a name only for a title that is in the library. This name isn't tied to one of "
                      "the titles in radarr, so it says 0", html.unescape(text(h)))
        self.assertIn("(Radarr says 0: the title isn't in this library)", h[h.index("<p class=verdict>"):])

    def test_the_reason_is_said_once_for_every_library(self):
        res = self.one("", 0, False)
        res["instances"] += [dict(res["instances"][0], instance=n) for n in ("radarr-kids", "radarr-4k")]
        res["instances"].append(dict(res["instances"][0], instance="radarr-uhd",
                                     live=dict(res["instances"][0]["live"], score=75, matched_title=True)))
        h = S.render_explain(res, "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"])
        self.assertEqual(h.count("scores a name only"), 1)
        self.assertIn("the titles in 3 libraries (radarr, radarr-kids, radarr-4k), so they say 0", text(h))
        self.assertEqual(h.count("(Radarr says 0: the title isn't in this library)"), 3)
        self.assertLess(h.index("scores a name only"), h.index("<h2>radarr</h2>"))

    def test_a_library_this_tool_does_not_score_gets_the_score_only(self):
        r = {"live": {"score": 30, "formats": []}}
        v = S.explain_verdict(r)
        self.assertIn("+30", v)
        self.assertNotIn("no rank matched", v)

    def test_the_app_note_links_every_library(self):
        h = S.render_explain(self.one(""), "A.Film.2020.1080p.BluRay.x264-NOBODY", None, ["radarr"], app="radarr")
        self.assertIn("This looks like a movie release, so only the Radarr libraries explain it.", h)
        self.assertIn("href='/explain?title=A.Film.2020.1080p.BluRay.x264-NOBODY'>Explain it in every library</a>",
                      h)
        h = S.render_explain(self.one(""), "Show.S01E02.1080p.WEB.x265-SEV", None, ["sonarr"], app="sonarr")
        self.assertIn("an episode or season release, so only the Sonarr libraries", h)

    def test_which_app_a_release_is(self):
        for t in ("Show.S01E02.1080p.WEB.x265-SEV", "Show.S02.1080p.BluRay.x265-SEV", "Show.1x02.720p.HDTV.x264-GRP",
                  "Daily.Show.2024.01.15.1080p.WEB.h264-GRP", "Show.Season.2.1080p.WEB.x265-GRP",
                  "Show.S01E01E02.1080p-G", "Show.S01E01-E02.1080p.WEB-G", "Show.S01E01-02.1080p.WEB-G",
                  "Show.E05.1080p.WEB.x265-GRP", "Show.Series.1.1of6.720p.x264-G", "Show.2010.S01E01.1080p-G"):
            self.assertEqual(S.release_app(t), "sonarr", t)
        for t in ("Dune.2021.1080p.BluRay.x265-SEV", "Se7en.1995.1080p.BluRay.x264-GRP", "Heat.1995.2160p.WEB-DL-X",
                  "Blade.Runner.2049.2017.1080p.BluRay.x265-G", "A.Film.2019.1080p.BluRay.E-AC3.x265-G"):
            self.assertEqual(S.release_app(t), "radarr", t)
        # unclear: no year and no episode mark (absolute numbering), or a year and a 1x02 a movie can have
        for t in ("One.Piece.1071.1080p.WEB.x265-GRP", "10x10.2018.1080p.BluRay.x264-GRP", "Some.Name.1080p.WEB-G"):
            self.assertIsNone(S.release_app(t), t)
        self.assertEqual(S.explain_href("A.B.1080p", app="radarr"), "/explain?title=A.B.1080p&app=radarr")
        self.assertEqual(S.explain_href("A.B.1080p", "radarr", app="radarr"), "/explain?title=A.B.1080p&instance=radarr")
        self.assertEqual(S.explain_href("A.B.1080p", app="lidarr"), "/explain?title=A.B.1080p")


class ExplainApp(C.ServiceBase):
    """5.F11: the service asks arrtool for one app's libraries, nothing else changes"""
    def test_app_goes_to_arrtool(self):
        svc = self.service({})
        ran = []

        def run(args):
            ran.append(args)
            return subprocess.CompletedProcess(args, 0, '{"title": "x", "instances": []}\n', "")
        svc.explain_runner = run
        svc.explain("Dune.2021.1080p.BluRay.x265-SEV", None, "radarr")
        self.assertEqual(ran[-1][-2:], ["--app", "radarr"])
        svc.explain("Dune.2021.1080p.BluRay.x265-SEV", "radarr", "sonarr")
        self.assertEqual(ran[-1][-2:], ["--only", "radarr"])                 # a library picked wins
        with self.assertRaises(ValueError):
            svc.explain("Dune.2021.1080p.BluRay.x265-SEV", None, "lidarr")
        self.assertEqual(len(ran), 2)

    def test_bench_respects_app(self):
        model = T.Model(config_path=I.CONFIG)
        model.cli_app = "sonarr"
        res = T.bench_titles(model, ["Dune.2021.1080p.BluRay.x265-SEV"])
        self.assertTrue(res[0]["instances"])
        self.assertEqual({r["app"] for r in res[0]["instances"]}, {"sonarr"})


class FindRedirect(D.HttpBase):
    """5.F11, the handler: Find narrows to one app only when the config has both, and Explain ignores another app="""
    def location(self, q):
        code, _b, h = self.req("GET", "/find?q=" + urllib.parse.quote(q))
        self.assertEqual(code, 303)
        return h["Location"]

    def test_both_apps_narrow_a_clear_name_only(self):
        self.start()
        self.assertTrue(self.location("Dune.2021.1080p.BluRay.x265-SEV").endswith("&app=radarr"))
        self.assertTrue(self.location("Show.S01E01E02.1080p.WEB.x265-SEV").endswith("&app=sonarr"))
        self.assertNotIn("app=", self.location("One.Piece.1071.1080p.WEB.x265-SEV"))     # unclear: every library

    def test_one_app_config_never_narrows(self):
        self.cfg["instances"] = {n: c for n, c in self.cfg["instances"].items() if c.get("app") == "radarr"}
        self.assertTrue(self.cfg["instances"])
        self.start()
        for q in ("Dune.2021.1080p.BluRay.x265-SEV", "Show.S01E02.1080p.WEB.x265-SEV"):
            self.assertNotIn("app=", self.location(q), q)

    def test_explain_ignores_another_app(self):
        self.start()
        ran = []

        def run(args):
            ran.append(args)
            return subprocess.CompletedProcess(args, 0, '{"title": "x", "instances": []}\n', "")
        self.svc.explain_runner = run
        code, body, _h = self.req("GET", "/explain?title=Dune.2021.1080p.BluRay.x265-SEV&app=bogus")
        self.assertEqual(code, 200)
        self.assertTrue(ran)
        self.assertNotIn("--app", ran[-1])
        self.assertNotIn("bogus", body.decode())
        self.req("GET", "/explain?title=Dune.2021.1080p.BluRay.x265-SEV&app=radarr")
        self.assertEqual(ran[-1][-2:], ["--app", "radarr"])


class BigDemo(unittest.TestCase):
    """the [demo hides it] states on the big demo"""
    @classmethod
    def setUpClass(cls):
        from _bigdemo import big_demo
        cls.demo = big_demo()

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def location(self, path):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        op = urllib.request.build_opener(NoRedirect)
        try:
            op.open(f"http://127.0.0.1:{self.demo.port}{path}", timeout=30)
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Location")
        return 200, None

    def test_ranks_shows_only_the_library_copies(self):
        from _bigdemo import get
        # review 6 (F1-9): the demo's radarr has an Efficient copy now (Keep, Lossless, Efficient); sonarr has Keep
        # and Efficient, not Lossless: its ladder has no Lossless column and folds Lossless under the table
        st, h = get(self.demo.port, "/tiers?lib=sonarr")
        self.assertEqual(st, 200)
        head = h[h.index(">#</th>"):]
        head = head[:head.index("</tr>")]
        self.assertNotIn(">Lossless <br>", head)                              # 5.17
        # review 8 (7): the copy's whole name on hover, its base profile under the kind
        self.assertIn("title='1080p · Keep'>Keep <br><span class=mut>1080p</span>", head)
        self.assertIn("title='1080p · Efficient'>Efficient <br><span class=mut>1080p</span>", head)
        self.assertRegex(h, r"Per-title copies off in [^:<]+: Lossless</summary>")  # ranks-3
        st, h = get(self.demo.port, "/tiers")
        self.assertEqual(st, 200)
        t = text(h)
        self.assertIn("Kira / KIRA", t)                                      # 7.4+ext
        self.assertIn("Kira and KIRA are 2 spellings of one name", t)
        self.assertNotIn("rung", t)
        m = re.search(r"Lossless</b>: (\d+) lower x265 ranks on this ladder score 0", h)  # 1.F53
        self.assertTrue(m)
        zero = set(S.tiers_data()["variants"]["Lossless"]["zero_tiers"])
        on = [r for r in self.demo.svc.tier_ladder("radarr")["rows"] if r["tier"] in zero]
        self.assertEqual(int(m.group(1)), len(on))

    def test_ranks_search_filters_suggested(self):
        from _bigdemo import get
        st, h = get(self.demo.port, "/tiers?q=Lumen")
        self.assertEqual(st, 200)
        # ranks-19 (1.1.2): Ranks' one line counts the suggested groups the search matches (the list is the Ladder's)
        sec = h[h.index("id=suggested-ranks"):]
        sec = sec[:sec.index("</p>")]
        self.assertIn("1 of 18 match “Lumen”", sec)                          # 1.F75
        self.assertNotIn("PixelForge", sec)

    def test_find_sends_a_movie_release_to_radarr_libraries(self):
        import make as M
        where = {}
        for lib, _i, t in M.DEMO_TITLES:
            where.setdefault(t, set()).add(lib)
        # a movie the main Radarr library doesn't hold but another Radarr library does
        movie = next(t for t, libs in sorted(where.items()) if "radarr" not in libs and "radarr-kids" in libs)
        rel = ".".join(re.findall(r"[A-Za-z0-9]+", movie)) + ".2019.1080p.BluRay.x265-SEV"
        st, loc = self.location(f"/find?q={urllib.request.quote(rel)}")
        self.assertEqual(st, 303)
        self.assertTrue(loc.endswith("&app=radarr"), loc)                    # 5.F11
        from _bigdemo import get, plain_names
        st, h = get(self.demo.port, loc)
        self.assertEqual(st, 200)
        h = plain_names(h)
        heads = re.findall(r"<section><h2>([^<]+)</h2><p class=verdict>", h)
        self.assertTrue(heads)
        self.assertTrue(all(x.startswith("radarr") for x in heads), heads)
        held = [x in where[movie] for x in heads]
        self.assertTrue(held[0], heads)                                      # the libraries holding the title first
        self.assertEqual(held, sorted(held, reverse=True), heads)
        self.assertIn("radarr", heads)
        self.assertIn("This looks like a movie release", h)
        # 1.F52: the other Radarr libraries don't hold it and say 0, with the reason
        self.assertIn("scores a name only for a title that is in the library", h)
        st, loc = self.location("/find?q=Some.Show.S01E02.1080p.WEB.x265-SEV")
        self.assertTrue(loc.endswith("&app=sonarr"), loc)


if __name__ == "__main__":
    unittest.main()
