"""1.2.10: the scores at which upgrades stop have a card of their own near the top of the Ladder; Why not and Explain link to
it where a file has reached its score; the search box finds it; the Staged pill's dot no longer covers its first letter, and
the Staged bar's two halves stand on one line. Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import copy
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_integration as I  # noqa: E402
import test_title_truth as TT  # noqa: E402
from _csscheck import css_has_rule  # noqa: E402
from ladder_facts import Ladder  # noqa: E402
from test_ux104_p11 import ep, movie, series  # noqa: E402
from test_ux104_p19 import ReleaseOverFile  # noqa: E402

HREF = "/ladder?lib=radarr&th=1#lband"
LINK = "<a href='/ladder?lib=radarr&amp;th=1#lband'>See or change where upgrades stop →</a>"


def prof(name, until=3700, **kw):
    return dict({"name": name, "copy": None, "until": until, "min": -1000, "step": 100}, **kw)


def card(profiles, cutoffs=(), **kw):
    return Ladder(S._ladder_band(dict({"library": "radarr", "profiles": profiles, "cutoffs": list(cutoffs)}, **kw)))


def said(L):
    return L.all(role="region")[0].text


class Card(unittest.TestCase):
    def test_one_score_is_one_sentence(self):
        L = card([prof("1080p")])
        self.assertIn("Upgrades stop once a file has 3,700 points, and the quality its profile asks for.", said(L))
        self.assertEqual((L.all("li"), L.shown("lband")), ([], False))
        self.assertIn("In “1080p” and “720p”.", said(card([prof("1080p"), prof("720p")])))

    def test_each_score_is_said_with_its_profiles(self):
        L = card([prof("1080p"), prof("1080p · Lossless", copy="Lossless"), prof("1080p · Efficient", 2200, copy="Efficient"),
                  prof("1080p · Keep", copy="Keep", keep=True, never=True)])
        self.assertEqual([x.text for x in L.all("li")], [
            "3,700 points in “1080p” and “1080p · Lossless”", "2,200 points in “1080p · Efficient”",
            "“1080p · Keep” never upgrades: the file you have stays."])

    def test_no_profile_upgrades(self):
        t = said(card([prof("1080p", never=True), prof("720p", never=True)]))
        self.assertIn("“1080p” and “720p” never upgrade: the file you have stays.", t)
        self.assertNotIn("Upgrades stop once", t)

    def test_a_staged_score_says_today_and_after(self):
        cut = {"arr": 3700, "apply": 4100, "profiles": ["1080p"], "staged": True, "differs": True, "read": True}
        L = card([prof("1080p", 4100, staged=True)], [cut])
        self.assertIn("3,700 points today, 4,100 after the next Apply", said(L))
        self.assertEqual([n.tag for n in L.all(class_="pill p-run lstg")[0].over()][0], "h2")       # in view, not in the fold
        self.assertFalse(L.shown("lband"))
        # today's score was never read: only what the next Apply sets, never as today's. A staged minimum moves no score
        self.assertIn("a file has 4,100 points after the next Apply,", said(card([prof("1080p", 4100, staged=True, until_staged=True)])))
        self.assertIn("a file has 3,700 points, and", said(card([prof("1080p", staged=True, until_staged=False)])))
        self.assertTrue(card([prof("1080p")], th_open=True).shown("lband"))

    def test_the_apps_own_score_staged_is_no_change(self):
        """the config says 4,100, the app was read at 3,700, and 3,700 is staged"""
        for read, words in ((True, "a file has 3,700 points, and"), (False, "a file has 3,700 points after the next Apply, and")):
            cuts = S._ladder_cut_staged(S._ladder_cut_merge([{"arr": 3700 if read else 4100, "apply": 4100, "read": read, "stale": False,
                                                              "differs": read, "profiles": ["1080p"]}], []), [])
            p = [prof("1080p", 3700, staged=True, until_staged=True)]
            self.assertIn(words if read else "4,100 points today (from your config), 3,700 after the next Apply",
                          said(card(p, S._ladder_cut_staged(cuts, p))))

    def test_a_score_nobody_read_is_said_as_the_configs(self):
        line = {"arr": 3700, "apply": 3700, "read": False, "stale": False, "differs": False, "profiles": ["1080p"]}
        ps = [prof("1080p"), prof("720p")]
        self.assertIn("a file has 3,700 points (from your config), and", said(card(ps[:1], [line])))
        self.assertIn("a file has 3,700 points, and", said(card(ps[:1], [dict(line, stale=True)])))              # Apply set it since
        L = card(ps, S._ladder_cut_merge([dict(line, read=True)], ps))                       # one line, one of its profiles read
        self.assertEqual([x.text for x in L.all("li")], ["3,700 points in “1080p”", "3,700 points (from your config) in “720p”"])

    def test_a_viewer_gets_the_table_and_no_word_of_a_change(self):
        h = S._ladder_band({"library": "radarr", "profiles": [prof("1080p")], "cutoffs": [], "viewer": True})
        self.assertNotIn("Change these scores", h)
        self.assertNotIn("<form", h)
        self.assertNotIn("Blank fields", h)
        self.assertIn("upgrades stop at", h)

    def test_it_stands_over_the_table_once_with_the_same_form(self):
        v = {"library": "radarr", "libraries": ["radarr"], "rows": [], "levels": [], "profiles": [prof("1080p")], "cutoffs": []}
        h = S._ladder_tab_html(v)
        self.assertEqual(h.count("id=lband"), 1)
        self.assertLess(h.index("id=lband"), h.index("<div class=ltools>"))
        self.assertLess(h.index("class=lcard"), h.index("id=lband"))
        f = Ladder(h).section("lband").form("/changes/profile")
        self.assertEqual((f.hidden, set(f.typed)), ({"instance": "radarr", "section": "thresholds", "back": "ladder"},
                                                    {"min_score", "until_score", "min_upgrade"}))


class Links(unittest.TestCase):
    def tail(self, res):
        return S.title_state_tail(S.title_state(res, {}), res["instance"])

    def test_a_title_at_its_score(self):
        done = movie(cutoff_score=3700, stop_ours=True)
        self.assertIn("reaches its target (3,700)", TT.words(done))
        self.assertEqual(self.tail(done), "Nothing to do. " + LINK)
        self.assertIn(LINK, S.title_verdict_html(done))
        show = series([ep(1, score=2500)], stop_ours=True)
        self.assertIn("lib=sonarr&amp;th=1#lband", self.tail(show))
        for res in (movie(cutoff_score=3700), movie(cutoff_score=3700, stop_ours=False), movie(stop_ours=True),
                    movie(cutoff_score=3700, stop_ours=True, upgrades=False)):
            self.assertNotIn("#lband", self.tail(res))

    def test_why_not_says_it_once(self):
        t = {"instance": "radarr", "id": 7, "title": "Oak Tree", "monitored": True, "notes": [], "targets": [], "mode": "tiered", "stop_ours": True,
             "verdict": "not a sweep target: nothing to upgrade or fetch under the current rules"}
        self.assertEqual(S.why_not_sentence(t).count(LINK), 1)
        self.assertNotIn("#lband", S.why_not_sentence(dict(t, stop_ours=False)))       # a Keep title, or a profile it doesn't score
        st = S.title_state(movie(cutoff_score=3700, stop_ours=True), {})
        self.assertEqual(S.why_not_sentence(t, state=st, lib="radarr").count(LINK), 1)

    def explain(self, fscore, mode=None, **kw):
        model = T.Model(config_path=I.CONFIG)
        if mode:
            model.c["instances"]["radarr"]["mode"] = mode
        now = T.Builder(model, "radarr").build()
        p = dict(copy.deepcopy(ReleaseOverFile.PROF), name="HD Bluray + WEB", formatItems=[
            {"format": i, "name": n, "score": now["scores"].get(n, 0)} for i, n in enumerate(sorted({*now["cfs"], *now["scores"]}))])
        T.apply_profile(p, *T.profile_target(now, p, T.Builder(model, "radarr")), now)
        p.update(kw)
        q = {"quality": {"id": 7, "name": "Bluray-1080p"}, "revision": {"version": 1}}
        live = {"parsedMovieInfo": {"releaseGroup": "PSA", "quality": q}, "customFormats": [], "customFormatScore": 9000,
                "movie": {"id": 1, "qualityProfileId": 1, "hasFile": True}}
        got = {"/qualityprofile": [p], "/moviefile?movieId=1": [{"id": 70, "quality": q, "customFormatScore": fscore}], "/customformat": []}
        cli = type("Cli", (), {"get": staticmethod(lambda path: live if path.startswith("/parse") else got[path])})()
        name = "A.Film.2020.1080p.BluRay.x265-PSA"
        r = T.explain_title(model, "radarr", cli, "radarr", name)
        return r["file"], S.render_explain({"instances": [r]}, name, None, ["radarr"])

    def test_explain(self):
        f, h = self.explain(8000)
        self.assertIn(f["why"], ("goal", "score goal"))
        self.assertIn("</b> " + LINK, h)
        f, h = self.explain(100)                               # below it: an upgrade, no link
        self.assertIs(f["upgrade"], True)
        self.assertNotIn("#lband", h)
        self.assertNotIn("#lband", self.explain(8000, mode="addon")[1])

    def test_the_search_box(self):
        for q in ("stop upgrading", "upgrades stop", "until", "cutoff", "upgrade until"):
            self.assertIn("/ladder?th=1#lband", [u for _t, u in S.jump_match(q)][:3], q)
        self.assertEqual(S.jump_match("stop")[0][0], "Settings › Pause all changes")


class Facts(unittest.TestCase):
    def ours(self, profile, mode="tiered"):
        model = T.Model(config_path=I.CONFIG)
        model.state_dir = tempfile.mkdtemp()                   # never ~/arrtool-state
        self.addCleanup(shutil.rmtree, model.state_dir, True)
        model.c["instances"]["radarr"]["mode"] = mode
        p = dict({"id": 4, "cutoffFormatScore": 3700, "upgradeAllowed": True}, **profile)
        cli = type("Cli", (), {"get": staticmethod(lambda path: {"id": 1, "title": "Oak Tree", "year": 2020, "qualityProfileId": 4}
                               if path == "/movie/1" else [p] if path.startswith("/qualityprofile") else [])})()
        return T.title_info(model, "radarr", cli, "radarr", 1)["stop_ours"]

    def test_only_a_profile_this_tool_scores(self):
        scored = {"name": "Mine", "formatItems": [{"format": 1, "name": "x265 SEV", "score": 4700}]}
        self.assertIs(self.ours(scored), True)
        self.assertIs(self.ours({"name": "Mine", "formatItems": [{"format": 1, "name": "x265 SEV", "score": 0}]}), False)
        self.assertIs(self.ours(scored, "addon"), False)


class Look(unittest.TestCase):
    def test_a_pill_takes_no_indent_from_a_summary(self):
        self.assertTrue(css_has_rule(".pill:not(.zz)", "text-indent"))

    def test_the_staged_bars_two_halves_are_centered(self):
        rule = re.search(r"\.lstagedp div\.lrun\{([^}]*)\}", S.CSS).group(1)
        self.assertIn("align-items:center", rule)
        self.assertIn("min-height:2rem", rule)
        self.assertIn("details.lsd>summary{display:flex;align-items:center;gap:.5rem;min-height:2rem", S.CSS)

    def test_a_phone_leaves_the_long_words_out(self):
        for step in ("planning", "applying"):
            self.assertIn("<span class=lrx>", S.staged_run_plan_html(state={"step": step}))
        self.assertTrue(css_has_rule(".lstagedp .lrx", "display", media="(max-width:47.5em)"))


if __name__ == "__main__":
    unittest.main()
