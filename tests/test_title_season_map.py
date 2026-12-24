"""1.1.5: a show with two or more seasons has a map on its title page: one row a season, one square an episode. The
facts here: a square says "at target" exactly when the page's own rule does, for every episode; each state is told
apart and said in words; squares and names go to the right places; what the page says when no score is known; and a
1,000-episode show's page stays well under what the service calls a slow page."""
import os
import re
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import M, S, big_demo, get, text  # noqa: E402

DEMO = None
SHOW = 190          # the demo's ten-season show (make.py's SEASON_SHOWS)
BACK = "/title?lib=sonarr&id=190"


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)


def tearDownModule():
    DEMO.close()


def squares(html):
    """{the link's episode row id: (state, season asked for)} of the map in html"""
    m = re.search(r"<section id=epmap.*?</section>", html, re.S).group(0)
    return {rid: (st, int(sn)) for st, sn, rid in re.findall(
        r"<a class=q-(\w+) tabindex=-1 href='[^']*&amp;season=(\d+)#([^']+)'", m)}


def show(**kw):
    return dict(M.season_show_info(SHOW), **kw)


def shape(res, seasons):
    """res with only these seasons, {season: letters} as make.py's SEASON_SHOWS has them"""
    old = M.SEASON_SHOWS[SHOW]
    M.SEASON_SHOWS[SHOW] = old[:3] + (seasons,)
    try:
        return dict(M.season_show_info(SHOW), **res)
    finally:
        M.SEASON_SHOWS[SHOW] = old


class Map(unittest.TestCase):
    def test_at_target_is_the_pages_own_rule_for_every_episode(self):
        for res in (show(), show(cutoff_score=None), show(cutoff_score=1000), show(cutoff_score=99999)):
            res["episodes"][3]["cutoff_unmet"] = True
            sq, cut = squares(S.render_season_map(res, BACK)), S.title_cut(res) if S._eps_scored(res) else None
            self.assertEqual(len(sq), len(res["episodes"]))
            for e in res["episodes"]:
                st, sn = sq[S.row_id("ep", "sonarr", e["id"])]
                self.assertEqual(sn, e["season"])
                self.assertEqual(st == "at", S.ep_at_target(e, cut), e)

    def test_every_state_by_its_episode(self):
        res = show()
        res["episodes"].append({"id": 5, "season": 7, "episode": 23, "title": "x", "air": "2020-01-01T00:00:00Z",
                                "monitored": False, "has_file": False})
        sq = squares(S.render_season_map(res, BACK))
        want = {"p": "at", "q": "low", "x": "x264", "m": "miss", "u": "soon"}
        letters = M.SEASON_SHOWS[SHOW][3]
        for e in res["episodes"][:-1]:
            self.assertEqual(sq[S.row_id("ep", "sonarr", e["id"])][0], want[letters[e["season"]][e["episode"] - 1]], e)
        self.assertEqual(sq[S.row_id("ep", "sonarr", 5)][0], "off")

    def test_the_words_say_what_the_squares_show(self):
        html = S.render_season_map(show(), BACK)
        lines = {k: text(v) for k, v in re.findall(r"#season-(\d+)'>.*?<span class='smw[^']*'>(.*?)</span></li>", html)}
        self.assertEqual(set(map(int, lines)), set(M.SEASON_SHOWS[SHOW][3]))
        for sn, words in (("9", ("E15–E20", "x264")), ("7", ("E11–E12", "missing")), ("1", ("all", "x264")),
                          ("10", ("E10–E11", "E12", "missing", "6 to come")), ("5", ("all", "below target")), ("8", ("done",))):
            for w in words:
                self.assertIn(w, lines[sn])
        # the squares are for the eye: a screen reader gets the names and the words
        self.assertEqual(html.count("<span class=sms aria-hidden=true>"), len(lines))

    def test_the_heading_has_the_ring_s_count_and_the_ring_is_gone(self):
        res = show()
        eps = [e for e in res["episodes"] if e["has_file"]]
        at = sum(1 for e in eps if S.ep_at_target(e, S.title_cut(res)))
        html = S.render_season_map(res, BACK)
        miss = sum(st == "miss" for st, _sn in squares(html).values())
        self.assertGreater(miss, 0)
        # PIC-3: of every aired episode, not only those with a file, as the state line over it says
        self.assertIn(f"{at} of {len(eps) + miss} aired at target · {miss} missing",
                      text(re.search(r"<h2>(.*?)</h2>", html).group(1)))
        self.assertIn(f"{at} of {len(eps) + miss} aired episodes there", text(S.title_goal_words(res)))
        self.assertEqual(S.title_ladder_gauge(res), "")
        one = shape({}, {1: "ppx", 0: "p"})                 # one season (and a special): the ring, no map
        self.assertEqual(S.render_season_map(one, BACK), "")
        self.assertIn("3 of 4", S.title_ladder_gauge(one))

    def test_the_ruler_stops_at_the_longest_season(self):
        def ruler(html):
            return re.findall(r"<b[^>]*>(\d+)</b>", html[html.index("class=smr"):].split("</li>")[0])
        self.assertEqual(ruler(S.render_season_map(shape({}, {1: "p" * 11, 2: "p" * 3}), BACK)), ["1", "5", "10"])
        self.assertEqual(ruler(S.render_season_map(shape({}, {1: "p" * 15, 2: "p" * 3}), BACK)), ["1", "5", "10", "15"])

    def test_an_episode_s_score_is_its_file_s_when_it_says_none(self):
        """PIC-2: Sonarr's episodes may have no score of their own: every count on the page goes by the files' scores,
        never "all at target" beside files that are not"""
        res = show()
        want = S.title_ep_counts(res)
        bare = dict(res, episodes=[{k: v for k, v in e.items() if k != "score"} for e in res["episodes"]])
        n = sum(1 for e in res["episodes"] if e["has_file"])
        self.assertLess(want[0], n)
        self.assertEqual(S.title_ep_counts(S.title_scored(bare)), want)
        self.assertEqual(squares(S.render_season_map(S.title_scored(bare), BACK)), squares(S.render_season_map(res, BACK)))
        self.assertIn(f"{want[0]} of {want[1]} aired episodes there", text(S.render_title(bare)))
        # no score anywhere: no count is made up
        none = dict(bare, files=[{k: v for k, v in f.items() if k != "score"} for f in res["files"]])
        self.assertNotRegex(text(S.title_goal_words(S.title_scored(none))), r"\d+ of \d+")

    def test_a_show_with_aired_episodes_missing_never_says_nothing_to_do(self):
        res = show()
        n = sum(st == "miss" for st, _sn in squares(S.render_season_map(res, BACK)).values())
        self.assertGreater(n, 1)
        h = text(S.title_verdict_html(res))
        self.assertIn(f"{n} aired episodes are missing: see Seasons below.", h)
        self.assertNotIn("Nothing to do", h)
        self.assertNotIn("missing: see", S.title_verdict_html(dict(res, monitored=False)))
        for e in res["episodes"]:
            e["has_file"] = e["has_file"] or S.episode_state(e)[0] == "missing"
        self.assertIn("Nothing to do.", text(S.title_verdict_html(res)))

    def test_no_score_known_is_two_states_and_a_line(self):
        res = show()
        for e in res["episodes"]:
            e["score"] = None
        res["episodes"][0]["cutoff_unmet"] = True
        html = S.render_season_map(res, BACK)
        self.assertEqual({st for st, _s in squares(html).values()} - {"miss", "soon"}, {"at", "low"})
        self.assertIn("quality alone", html)
        self.assertNotIn("quality alone", S.render_season_map(show(), BACK))

    def test_upgrades_off_keeps_every_file(self):
        html = S.render_season_map(show(upgrades=False), BACK)
        self.assertEqual({st for st, _s in squares(html).values()}, {"at", "miss", "soon"})
        self.assertIn("Upgrades are off", html)
        self.assertNotIn("at target", html)

    def test_nothing_out_yet_or_a_movie_has_no_map(self):
        res = shape({}, {1: "uu", 2: "uu"})
        for e in res["episodes"]:
            e["air"] = "2999-01-01T00:00:00Z"
        self.assertEqual(S.render_season_map(res, BACK), "")
        self.assertEqual(S.render_season_map({"app": "radarr", "instance": "radarr", "id": 1}, BACK), "")

    def test_a_long_show_folds_its_finished_seasons_only(self):
        res = shape({}, {**{n: "ppp" for n in range(1, 20)}, 4: "pmp", 6: "ppx"})
        html = S.render_season_map(res, BACK)
        top, fold = html.split("<details")
        self.assertEqual(sorted(re.findall(r"#season-(\d+)'", top)), ["4", "6"])
        self.assertEqual(len(re.findall(r"#season-(\d+)'", fold)), 17)
        self.assertEqual(len(squares(html)), 57)

    def test_names_are_escaped(self):
        res = shape({"instance": "a'<b>"}, {1: "p", 2: "p"})
        self.assertNotIn("<b>'", S.render_season_map(res, "/title?lib=a'<b>&id=1"))
        self.assertNotIn("a'<b>", S.render_season_map(res, "/title?lib=a'<b>&id=1"))


class Page(unittest.TestCase):
    def test_each_link_lands_on_its_season_and_episode(self):
        st, page = get(DEMO.port, BACK)
        self.assertEqual(st, 200)
        self.assertLess(page.index("id=epmap"), page.index("id=seasons"))
        sq = squares(page)
        for sn in (9, 2):
            _st, opened = get(DEMO.port, f"{BACK}&season={sn}")
            self.assertRegex(opened, rf"<details class=ssn id='season-{sn}' open")
            for rid in [r for r, (_x, s) in sq.items() if s == sn]:
                self.assertEqual(opened.count(f"id='{rid}'"), 1)

    def test_a_1000_episode_show_is_no_slow_page(self):
        old = M.SEASON_SHOWS[SHOW]
        M.SEASON_SHOWS[SHOW] = old[:3] + ({n: "pppqxpppmp" * 2 + "ppppp" for n in range(1, 41)},)
        try:
            res = M.season_show_info(SHOW)
            self.assertEqual(len(res["episodes"]), 1000)
            t0 = time.process_time()                    # this thread's work, not what else the machine does
            html = S.render_season_map(res, BACK)
            took = time.process_time() - t0
            self.assertEqual(len(squares(html)), 1000)
            self.assertLess(took, S.SLOW_PAGE_SECS / 4)
        finally:
            M.SEASON_SHOWS[SHOW] = old


if __name__ == "__main__":
    unittest.main()
