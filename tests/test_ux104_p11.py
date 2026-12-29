"""1.0.4 UX, package P11: title pages and Wanted.

- 1.26: one verdict (title_state) for the hero, the Why card and Diagnostics: not out yet, missing, at target, below
  target, target unreachable (with a Profiles link), held, needs you. A chain where every import scored higher is no
  loop (arrtool.chain_rising, service.upgrade_flags).
- 1.24: "Upgraded" only for the same movie or episode scoring higher; otherwise a new episode or a lower-scoring copy.
- 1.25: a series' ring and words count an episode at its target only when its quality and score both are, or say
  "quality at cutoff" when no score is known. 1.27: no empty Upgrade search table.
- 4.22: an announced film reads "Not out yet: expected <date>", no upgrade facts, no Rescan files, "Why isn't it
  downloaded?". 4.12: unaired episodes have no search menu; "2 of 2 aired · 4 to come".
- 4.17: Keep / Efficient: no button for the choice in effect, a staged one is a "waiting on Changes →" pill, one line on
  what each does. 4.18: Interactive Search names the file you have and its score, tints lower rows, "score" header,
  next steps when nothing is found. 1.F64: "score at import", "score then", "score now".
- 2.12: Renamed / Deleted history rows have no score or Explain, the file name with its path on hover, "Replaced by an
  upgrade" in a neutral tone. 2.13: no codec said twice; subtitles in words, the first 3 then "+N more".
- 3.25: the breadcrumb names the library and links its disk use. 3.F26: Open on To fix carries q and lib.
- Wanted: 4.9 not-out-yet titles folded last with no Search now; 1.F45 folds by title, never splitting a show from its
  episodes; 1.F46 one library in the order of the date shown; 1.F47 "first 100 of N collections" and "… and N more";
  3.F33 a Radarr Collections link."""
import datetime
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
from _bigdemo import big_demo, get, text  # noqa: E402
import test_decisions as D  # noqa: E402


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def ago(days=0, hours=0):
    return (datetime.datetime.now() - datetime.timedelta(days=days, hours=hours)).strftime("%Y-%m-%dT%H:%M:%S")


def day(delta):
    return (datetime.date.today() + datetime.timedelta(days=delta)).isoformat()


def movie(**kw):
    r = {"instance": "radarr", "id": 7, "app": "radarr", "title": "Oak Tree", "year": 2020, "cutoff": "Bluray-1080p",
         "cutoff_score": 5600, "upgrades": True, "files": [{"id": 1, "name": "Oak.Tree.mkv", "score": 3700}],
         "files_total": 1, "status": "released", "history": []}
    r.update(kw)
    return r


def series(eps, **kw):
    r = {"instance": "sonarr", "id": 9, "app": "sonarr", "title": "Elm Row", "cutoff": "WEB 1080p",
         "cutoff_score": 2200, "upgrades": True, "episodes": eps, "files": [], "seasons": [], "history": []}
    r.update(kw)
    return r


def ep(n, has=True, score=None, unmet=False, air=None, season=1):
    return {"id": 100 + n, "season": season, "episode": n, "title": f"Episode {n}", "air": air or day(-30 + n),
            "monitored": True, "has_file": has, "cutoff_unmet": unmet, "score": score}


class Verdict(unittest.TestCase):
    """1.26: one table of states, one function"""

    def test_states(self):
        cases = [
            ("not_out", movie(files=[], files_total=0, status="announced", release={"digital": day(140)})),
            ("missing", movie(files=[], files_total=0)),
            ("at_target", movie(files=[{"score": 5600}])),
            ("below", movie()),
            ("unreachable", movie(profile_best=5200, profile_top=5300)),
            ("held", movie(upgrades=False)),
            ("needs_you", movie(), {"fix": [{"area": "loops"}]}),
            ("held", movie(), {"search": [{"list": "snoozed", "key": "radarr:7:"}]}),
            ("at_target", series([ep(1, score=2500), ep(2, score=2200)])),
            ("below", series([ep(1, score=2500), ep(2, score=0)])),
            ("missing", series([ep(1, has=False)])),
            ("no_target", movie(cutoff_score=None)),
        ]
        for c in cases:
            key, res, ctx = c[0], c[1], (c[2] if len(c) > 2 else {})
            with self.subTest(key=key):
                st = S.title_state(res, ctx)
                self.assertEqual(st["key"], key, st)
                self.assertTrue(st["label"])

    def test_unreachable_warns_with_a_profiles_link(self):
        res = movie(profile_best=5200, profile_top=5300)
        h = S.title_verdict_html(res)
        self.assertIn("The most its profile can give a release is 5,300", h)
        self.assertIn("<b class=warn>Needs you:</b>", h)
        self.assertIn("href='/profiles?lib=radarr#lib-radarr'>Profiles</a>", h)
        # a reachable target, or one the file already reaches, gives no such warning
        self.assertNotIn("Profiles", S.title_verdict_html(movie(profile_best=5700, profile_top=6000)))
        # the best rank below the target but bonus formats could reach it: a hint, not "Needs you"
        soft = S.title_verdict_html(movie(profile_best=5200, profile_top=6000))
        self.assertNotIn("Needs you", soft)
        self.assertIn("only with bonus formats", soft)
        self.assertNotIn("Profiles", S.title_verdict_html(movie(files=[{"score": 9000}], profile_top=5300)))

    def test_hero_why_card_and_diagnostics_agree(self):
        res = movie(profile_best=5200, profile_top=5300)
        why = {"titles": [{"instance": "radarr", "id": 7, "title": "Oak Tree", "year": 2020, "file": "Oak.Tree.mkv",
                           "profile_best": 5200, "targets": [], "verdict": "searched lately"}]}
        h = S.render_title(res, {}, why=why)
        card = h[h.index("id=whynot"):h.index("</section>", h.index("id=whynot"))]
        self.assertNotIn("Nothing to do", card)                # the old card said so while the hero said Needs you
        self.assertIn("no release reaches the target", card)
        self.assertIn("Profiles</a>", card)
        self.assertIn("Where it stands: <b>Target can&#x27;t be reached</b>", h)
        # a title To fix names: the same "needs you" in all three places
        h2 = S.render_title(movie(), {"fix": [{"area": "loops", "what": "Oak Tree", "library": "radarr", "id": "x"}]})
        self.assertIn("Needs you:</b> see <a href='#diag'>", h2)
        self.assertIn("Where it stands: <b>Needs you (below its target)</b>", h2)

    def test_rising_chain_is_no_loop(self):
        up = [{"score": 25, "change": "new"}, {"score": 1800, "change": "?"}, {"score": 3700, "change": "same"}]
        self.assertTrue(T.chain_rising(up))
        self.assertFalse(T.chain_rising([{"score": 3700}, {"score": 1800}]))
        self.assertFalse(T.chain_rising([{"score": 25}, {"score": None}, {"score": 3700}]))
        self.assertFalse(T.chain_rising([{"score": 25}]))
        r = {"flags": ["imported 3 times in 30 days"], "chain": up}
        self.assertEqual(S.upgrade_flags(r), [])
        r2 = {"flags": ["imported 3 times in 30 days", "score went down"], "chain": up[::-1]}
        self.assertEqual(S.upgrade_flags(r2), r2["flags"])


class Events(unittest.TestCase):
    """1.24: upgraded only for the same movie or episode, scoring higher"""

    def test_movie(self):
        imp = "downloadFolderImported"
        res = movie(history=[{"date": ago(2), "event": imp, "release": "Oak.Tree.x265-QxR", "score": 3700},
                             {"date": ago(9), "event": imp, "release": "Oak.Tree.x264-NTb", "score": 1800}])
        self.assertIn("Upgraded", S.title_event_words(res))
        self.assertIn("from x264 to x265 (score 1,800 → 3,700)", S.title_event_words(res))
        down = movie(files=[{"id": 1, "name": "Oak.Tree.mkv", "score": 1800}],
                     history=[{"date": ago(2), "event": imp, "release": "Oak.Tree.x264-NTb", "score": 1800},
                              {"date": ago(9), "event": imp, "release": "Oak.Tree.x265-QxR", "score": 3700}])
        self.assertIn("Replaced by a lower-scoring copy", S.title_event_words(down))
        self.assertNotIn("Upgraded", S.title_event_words(down))
        self.assertIn("Added", S.title_event_words(movie(history=[{"date": ago(1), "event": imp, "release": "a"}])))

    def test_series_episodes(self):
        imp = "downloadFolderImported"
        res = series([ep(1)], history=[{"date": ago(1), "event": imp, "release": "Elm.Row.S03E02.x265-SEV"},
                                       {"date": ago(5), "event": imp, "release": "Elm.Row.S03E01.x265-SEV"}])
        self.assertEqual(S.title_event_words(res)[:23], "New episode S03E02 adde")
        same = series([ep(1)], history=[{"date": ago(1), "event": imp, "release": "x", "ep_id": 5, "ep": "S01E04",
                                         "score": 3000},
                                        {"date": ago(5), "event": imp, "release": "y", "ep_id": 5, "score": 900}])
        self.assertTrue(S.title_event_words(same).startswith("S01E04 Upgraded"))


class SeriesRing(unittest.TestCase):
    """1.25 and 4.12"""

    def test_ring_counts_quality_and_score(self):
        res = series([ep(1, score=2500), ep(2, score=0)])
        g = S.title_ladder_gauge(res)
        self.assertIn(">1 of 2</text>", g)
        self.assertIn(">at target</text>", g)
        self.assertIn("1 of 2 episodes are at their target", S.title_verdict_html(res))
        self.assertEqual(S.title_goal_words(res), "upgrade until WEB 1080p · score target 2,200 · 1 of 2 episodes there")
        # no file score known: the quality cutoff alone; the ring says "at target" as the verdict beside it does
        self.assertIn(">at target</text>", S.title_ladder_gauge(series([ep(1), ep(2)])))
        self.assertNotIn("quality at cutoff", S.title_ladder_gauge(series([ep(1), ep(2)])))

    def test_seasons_mark_low_scores_and_unaired(self):
        res = series([ep(1, score=2500), ep(2, score=0)] + [ep(n, has=False, air=day(7 * n)) for n in range(3, 7)],
                     seasons=[{"season": 1, "monitored": True, "files": 2, "episodes": 6}])
        h = S.render_seasons(res, "/title?lib=sonarr&id=9", {"sonarr": {"app": "sonarr", "mode": "tiered"}})
        self.assertIn("2 of 2 aired · 4 to come", h)
        self.assertIn("1 not at target yet", h)
        # an unaired row has no Search menu; the aired ones keep theirs
        for n in range(3, 7):
            row = re.search(rf"<tr id='[^']*'[^>]*><td class=nw>S01E0{n}</td>.*?</tr>", h, re.S).group(0)
            self.assertIn("not aired yet", row)
            self.assertNotIn("Search", row)
        self.assertIn("episode-search", h)
        self.assertIn("2 of 2 episodes", S.render_seasons(series([ep(1), ep(2)], seasons=[{"season": 1}]),
                                                          "/title?lib=sonarr&id=9"))


class TitleHero(unittest.TestCase):
    def test_announced_film(self):
        res = movie(files=[], files_total=0, status="announced", available=False, size=0,
                    release={"cinemas": day(100), "digital": day(140)})
        h = S.render_title(res, {}, ov={"radarr": ["Keep", "Efficient"]})
        exp = S.day_label(day(140))
        self.assertIn(f"Not out yet: expected {S._e(exp)}.", h)
        self.assertNotIn("value='refresh'", h)              # no Rescan files button (the About box names it)
        self.assertNotIn("upgrade until", h)
        self.assertNotIn("Upgraded", h)
        self.assertIn("Why isn&#x27;t it downloaded?", h)
        self.assertNotIn("Keep this copy", h)               # no file: nothing to keep
        self.assertNotIn("Skip in upgrade search", h)
        self.assertIn("Efficient (prefer smaller)", h)

    def test_no_empty_upgrade_search_table(self):
        ctx = {"fix": [{"area": "loops", "what": "Oak Tree", "library": "radarr", "id": "x"}],
               "upgrades": [{"title": "Oak Tree", "flags": ["score went down"]}]}
        h = S.render_title(movie(), ctx)
        d = h[h.index("<h3>Upgrade search</h3>"):]
        self.assertTrue(d.startswith("<h3>Upgrade search</h3><p class=mut>The looping grabs are under To fix above."))
        self.assertNotIn("<h3>Upgrade search</h3><table><tr><th>target</th><th>lane</th><th>state</th></tr></table>", h)

    def test_open_on_to_fix_carries_title_and_library(self):
        u = S.fix_row_href({"area": "loops", "what": "Oak Tree", "library": "radarr", "id": "abc"})
        self.assertIn("q=Oak%20Tree", u)
        self.assertIn("lib=radarr", u)

    def test_keep_efficient_buttons(self):
        back = "/title?lib=radarr&id=7"
        ov = {"radarr": ["Keep", "Efficient"]}
        h = S.overlay_buttons(ov, "radarr", 7, "Oak Tree", 2020, back=back, current={"Keep"})
        self.assertNotIn("Stage: Keep this copy", h)
        self.assertIn("Stage: Efficient (prefer smaller)", h)
        self.assertIn("Efficient: this title prefers smaller files.", h)
        h = S.overlay_buttons(ov, "radarr", 7, "Oak Tree", 2020, back=back, staged=["Efficient"])
        self.assertIn("<a class='pill p-find' href='/changes'>Efficient: waiting on Changes →</a>", h)
        self.assertNotIn("Stage: Efficient", h)
        self.assertIn("Keep this copy: after you Apply it on Changes, this copy is no longer replaced.", h)
        # 1.1.1: a title held in both lists is offered only the way back to Standard
        h = S.overlay_buttons(ov, "radarr", 7, back=back, current={"Keep", "Efficient"})
        self.assertNotIn("Stage: Keep this copy", h)
        self.assertNotIn("Stage: Efficient", h)
        self.assertIn("Standard", h)
        # the title page passes what is in effect (its profile's variant, the overlay list) and what is staged
        h = S.render_title(movie(variant="Keep"), {"overlay": {"live": [], "staged": ["Efficient"]}}, ov=ov)
        self.assertNotIn("Stage: Keep this copy", h)
        self.assertIn("waiting on Changes →", h)

    def test_breadcrumb(self):
        h = S.render_title(movie())
        self.assertIn("<span class=mut>radarr (<a href='/storage?lib=radarr' title='radarr on Storage'>disk use →</a>)"
                      " › Oak Tree (2020)</span>", h)
        self.assertNotIn("Library ›", h)


class TitleTables(unittest.TestCase):
    def test_history_rows(self):
        h = S.title_history_row({"date": ago(1), "event": "movieFileRenamed", "release": "/data/m/Oak Tree/Oak.mkv",
                                 "quality": "Bluray-1080p", "score": 0}, "radarr")
        self.assertIn("title='/data/m/Oak Tree/Oak.mkv'", h)
        self.assertNotIn("Explain", h)
        self.assertNotIn("score-", h)
        self.assertNotIn(">0<", h)
        d = S.title_history_row({"date": ago(1), "event": "movieFileDeleted", "release": "Oak.x264-NTb.mkv",
                                 "reason": "Upgrade"}, "radarr")
        self.assertIn("Replaced by an upgrade", d)
        self.assertIn("class='ev-mut'", d)                    # neutral, not amber
        gone = S.title_history_row({"date": ago(1), "event": "movieFileDeleted", "release": "x.mkv",
                                    "reason": "MissingFromDisk"}, "radarr")
        self.assertIn("Missing from disk", gone)
        self.assertIn("class='ev-warn'", gone)
        imp = S.title_history_row({"date": ago(1), "event": "downloadFolderImported", "release": "Oak.x265-QxR",
                                   "score": 3700}, "radarr")
        self.assertIn("Explain", imp)

    def test_files_cells(self):
        f = {"id": 1, "name": "Oak.mkv", "codec": "x265", "video": "x265", "audio": "EAC3",
             "audio_langs": ["eng", "eng"], "subs": ["eng", "eng", "bul", "cze", "dan", "ger", "gre", "spa", "spa"],
             "score": 3700}
        h = S.title_files_table(movie(), [f], "/title?lib=radarr&id=7", {})
        self.assertEqual(h.count(">x265<"), 1)                # the pill only, not the same word under it
        self.assertIn("English ×2, Bulgarian, Czech, +4 more", h)
        self.assertIn(">score now</th>", h)
        self.assertIn("HEVC Main 10", S.codec_detail("x265", "HEVC Main 10"))
        self.assertEqual(S.codec_detail("x265", "HEVC"), "")
        self.assertEqual(S.codec_detail("x264", "x264"), "")

    def test_scores_are_labeled(self):
        h = S.render_title(movie(history=[{"date": ago(1), "event": "grabbed", "release": "Oak.x265-QxR",
                                           "score": 3700}]))
        self.assertIn(">score then</th>", h)
        self.assertIn(">score now</th>", h)
        rec = S.render_recent_upgrades([{"title": "Oak Tree", "instance": "radarr", "date": ago(1), "score": 3780,
                                         "codec": "x265"}])
        self.assertIn(">score at import</th>", rec)
        self.assertIn("title='score at import'>3,780</b>",
                      S.upgrade_chain_html({"chain": [{"date": ago(1), "score": 3780, "release": "a"}]}, "radarr"))


class Releases(unittest.TestCase):
    """4.18"""

    def test_current_file_tint_and_header(self):
        res = {"releases": [{"title": "Oak.x265-SEV", "score": 4700, "guid": "g1", "indexerId": 1},
                            {"title": "Oak.x264-NTb", "score": 1800, "guid": "g2", "indexerId": 1}], "total": 2,
               "current": {"name": "Oak.mkv", "group": "QxR", "codec": "x265", "quality": "Bluray-1080p",
                           "score": 3700}}
        h = S.render_releases(res, {"instance": "radarr", "item": "7", "title": "Oak Tree", "do": "releases"},
                              "/title?lib=radarr&id=7")
        self.assertIn("Your file now: <b>QxR x265</b>, score <b>3,700</b>", h)
        self.assertEqual(h.count("<tr class=rlow>"), 1)
        self.assertIn("below yours", h)
        self.assertIn(">score</th>", h)
        self.assertNotIn("CF score", h)

    def test_empty_gives_next_steps(self):
        h = S.render_releases({"releases": [], "total": 0}, {"instance": "radarr", "item": "7", "title": "Oak Tree",
                                                             "do": "releases"}, "/title?lib=radarr&id=7")
        self.assertIn("href='/indexers'>Indexers</a>", h)
        # the library and id are known: the title's own Why no upgrade? panel
        self.assertIn("href='/title?lib=radarr&amp;id=7&amp;why=1#whynot'>Why no upgrade?</a>", h)
        self.assertNotIn("Rows scoring lower", h)


class FakeCli:
    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        if path not in self.answers:
            raise RuntimeError(f"HTTP 404 {path}")
        return self.answers[path]


class ArrRead(unittest.TestCase):
    def test_episode_scores(self):
        cli = FakeCli({"/episode?seriesId=9": [{"id": 1, "seasonNumber": 1, "episodeNumber": 1, "episodeFileId": 11,
                                                 "hasFile": True, "monitored": True}]})
        (e,) = T.title_episodes(cli, 9, [{"id": 11, "customFormatScore": -25, "qualityCutoffNotMet": False}])
        self.assertEqual(e["score"], -25)

    def test_release_current(self):
        cli = FakeCli({"/moviefile?movieId=7": [{"id": 1, "relativePath": "Oak.mkv", "releaseGroup": "QxR",
                                                  "customFormatScore": 3700, "mediaInfo": {"videoCodec": "x265"}}]})
        cur = T.release_current(cli, "radarr", 7)
        self.assertEqual((cur["group"], cur["score"]), ("QxR", 3700))
        self.assertIsNone(T.release_current(FakeCli({}), "radarr", 7))          # can't read it: no line, no error
        self.assertIsNone(T.release_current(FakeCli({}), "sonarr", 7, None))

    def test_collection_gaps_count_the_whole_list(self):
        cols = [{"title": f"C{c}", "movies": [{"tmdbId": 1}] + [{"tmdbId": 1000 * c + 100 + k, "title": f"M{k}"}
                                                                 for k in range(25 if c == 0 else 2)]}
                for c in range(T.COLLECTIONS_MAX + 7)]
        cli = FakeCli({"/collection": cols, "/movie": [{"tmdbId": 1}]})
        got = T.collection_gaps(cli)
        self.assertEqual(len(got), T.COLLECTIONS_MAX)
        self.assertEqual(len(T.collection_gaps(cli, every=True)), T.COLLECTIONS_MAX + 7)
        self.assertEqual((got[0]["missing_total"], len(got[0]["missing"])), (25, T.COLLECTION_GAPS_MAX))

    def test_wanted_row_availability(self):
        r = T._wanted_row("radarr", {"id": 1, "title": "A", "isAvailable": False, "inCinemas": "2030-01-01"})
        self.assertIs(r["available"], False)
        self.assertNotIn("available", T._wanted_row("radarr", {"id": 1, "title": "A"}))


class ReviewFixes(unittest.TestCase):
    """the review of P11: Seasons and the hero count the same episodes; every state says something true"""

    def test_seasons_use_the_target_in_every_season(self):
        eps = [ep(1, score=100), ep(2, score=2500), dict(ep(1, score=100, season=2), id=201),
               dict(ep(2, score=100, season=2), id=202)]
        res = series(eps, cutoff_score=2000, seasons=[
            {"season": 1, "monitored": True, "files": 2, "episodes": 2},
            {"season": 2, "monitored": True, "files": 2, "episodes": 2}])
        self.assertIn("1 of 4 episodes are at their target", S.title_verdict_html(res))
        h = S.render_seasons(res, "/title?lib=sonarr&id=9")
        got = [int(x) for x in re.findall(r"<b class=warn>(\d+) not at target yet</b>", h)]
        self.assertEqual(sorted(got), [1, 2])                  # both seasons, not only the first drawn
        self.assertEqual(sum(got), 3)                          # the hero's 3 not at target
        # 1.1.2 (R15-4): a closed season is its header only; its rows come when it's opened (&season=N)
        self.assertEqual(h.count("class=eps-cut"), 2)
        self.assertEqual(S.render_seasons(res, "/title?lib=sonarr&id=9", season=1).count("class=eps-cut"), 3)

    def test_in_cinemas_is_not_announced(self):
        res = movie(files=[], files_total=0, status="inCinemas", available=False, release={"cinemas": "2020-01-01"})
        st = S.title_state(res)
        self.assertEqual(st["key"], "not_out")
        w = " ".join(st["words"])
        self.assertIn("in cinemas since Jan 1 2020, no home release date yet", w)
        self.assertNotIn("announced", w)
        st = S.title_state(movie(files=[], files_total=0, status="announced", available=False))
        self.assertIn("Radarr lists it as announced, with no release date", st["words"][0])
        st = S.title_state(movie(files=[], files_total=0, status="released", available=False))
        self.assertIn("doesn't count it as available", st["words"][0])

    def test_every_state_has_words(self):
        cases = [
            ("missing", movie(files=[], files_total=0, monitored=False), "isn't monitored: nothing looks for it"),
            ("missing", movie(files=[], files_total=0), "Radarr and the upgrade search look for it"),
            ("missing", series([ep(1, has=False, air=day(20))]), "No episode has aired yet."),
            ("missing", series([ep(1, has=False)], monitored=False), "isn't monitored: nothing looks for them"),
            ("missing", series([ep(1, has=False)], upgrades=False), "Sonarr and the upgrade search look for them"),
            ("unknown", movie(files=[{"score": None}]), "Its file's score isn't known yet (target 5,600)."),
            ("no_target", movie(cutoff_score=None), "no upgrade-until score"),
            ("unknown", series([]), "Sonarr didn't list its episodes"),
        ]
        for key, res, words in cases:
            with self.subTest(words=words):
                st = S.title_state(res)
                self.assertEqual(st["base"], key, st)
                self.assertIn(words, " ".join(st["words"]))
                hero = S.title_verdict_html(res)
                self.assertNotIn("tverdict'> ", hero)          # never a blank answer before "Nothing to do."
        self.assertEqual(S.title_state(series([ep(1, has=False, air=day(20))]))["label"], "Not aired yet")
        # a series with no file and upgrades off: missing, not held
        self.assertNotIn("Held", S.title_state(series([ep(1, has=False)], upgrades=False))["label"])

    def test_target_above_the_best_rank_on_a_built_profile(self):
        import test_setup_wizard as W
        model = T.Model(config_path=W.FIXTURE, need_overlay=False)
        R = T.Builder(model, "radarr").build()
        prof = {"formatItems": [{"format": i, "name": k, "score": v} for i, (k, v) in enumerate(R["scores"].items())],
                "cutoffFormatScore": 5600}
        best, top = T.title_profile_best(model, "radarr", prof)
        self.assertLess(best, 5600)                            # the best rank is below the target...
        self.assertGreater(top, 5600)                          # ...but bonus formats could in theory reach it
        res = movie(profile_best=best, profile_top=top)
        st = S.title_state(res)
        self.assertEqual(st["key"], "below")
        h = S.title_verdict_html(res)
        self.assertIn(f"Its best-ranked group scores {best:,} here, below the target of 5,600: a release reaches it "
                      "only with bonus formats.", h)
        self.assertIn("Check the target on <a href='/profiles?lib=radarr#lib-radarr'>Profiles</a>.", h)
        self.assertNotIn("Nothing to do", h)
        # the target within the best rank: no such line
        self.assertNotIn("bonus formats", S.title_verdict_html(movie(profile_best=5700, profile_top=top)))

    def test_ledger_rising_chain_is_not_imported_n_times(self):
        def ev(kind, date, title, score, reason=None):
            r = {"id": hash((kind, date)) & 0xffff, "eventType": kind, "movieId": 1, "date": date,
                 "sourceTitle": title, "customFormatScore": score, "customFormats": [],
                 "movie": {"id": 1, "title": "Oak Tree"}}
            if reason:
                r["data"] = {"reason": reason}
            return r
        d = (datetime.datetime.utcnow() - datetime.timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:")
        hist = [ev("downloadFolderImported", d + "00Z", "Oak.Tree.x264-AAA", 100),
                # the arr's record of the replaced file carries the new score: "same", though the chain climbs
                ev("movieFileDeleted", d + "01Z", "Oak.Tree.x264-AAA.mkv", 200, "Upgrade"),
                ev("downloadFolderImported", d + "02Z", "Oak.Tree.x265-BBB", 200),
                ev("movieFileDeleted", d + "03Z", "Oak.Tree.x265-BBB.mkv", 300, "Upgrade"),
                ev("downloadFolderImported", d + "04Z", "Oak.Tree.x265-CCC", 300)]

        class Cli:
            def get(self, path):
                t = re.search(r"eventType=(\w+)", path).group(1)
                return [h for h in hist if h["eventType"] == t]
        import test_setup_wizard as W
        model = T.Model(config_path=W.FIXTURE, need_overlay=False)
        rows, items = T.upgrade_ledger(model, "radarr", Cli(), "radarr", 30)
        self.assertEqual([r["score"] for r in rows], [100, 200, 300])
        self.assertIn("same", [r["change"] for r in rows])
        self.assertFalse(any("imported 3 times" in f for it in items for f in it["flags"]), items)


LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


class Wanted(unittest.TestCase):
    def test_not_out_yet_folds_last_with_no_search(self):
        rows = [{"item": 1, "title": "Later", "date": day(400), "kind": "digital"},
                {"item": 2, "title": "Out", "date": day(-40), "kind": "digital"},
                {"item": 3, "title": "Flagged", "date": day(-3), "available": False}]
        d = {"app": "radarr", "page": 1, "page_size": 50, "missing": {"total": 3, "rows": rows},
             "cutoff": {"total": 0, "rows": []}, "calendar": [], "collections": []}
        h = S.render_wanted(d, "radarr", ["radarr"], LIBS)
        self.assertIn("Not out yet (2)", h)
        before, after = h.split("Not out yet (2)")
        self.assertIn(">Out</a>", before)
        self.assertNotIn(">Later</a>", before)
        self.assertIn(">Later</a>", after)
        self.assertIn(">Flagged</a>", after)
        self.assertNotIn("Search now", after)
        self.assertIn("Search now", before)
        self.assertIn("Titles not out yet are listed last, without Search now.", h)
        self.assertNotIn("Monitored and released", h)

    def test_one_library_in_the_order_of_the_date_shown(self):
        rows = [{"item": i, "title": f"T{i}", "date": dt} for i, dt in
                enumerate(["2026-03-11", "2026-03-03", "2026-04-01", "2026-01-28"], 1)]
        d = {"app": "radarr", "page": 1, "page_size": 50, "missing": {"total": 4, "rows": rows},
             "cutoff": {"total": 0, "rows": []}, "calendar": [], "collections": []}
        h = S.render_wanted(d, "radarr", ["radarr"], LIBS)
        got = re.findall(r"<time title='([\d-]+)'>", h)
        self.assertEqual(got, sorted(got, reverse=True))
        old = S.render_wanted(d, "radarr", ["radarr"], LIBS, sort="oldest")
        got = re.findall(r"<time title='([\d-]+)'>", old)
        self.assertEqual(got, sorted(got))

    def test_folds_by_title_never_between_a_show_and_its_episodes(self):
        items = []
        for s in range(30):
            for e in range(1, 4):
                items.append(("sonarr", "sonarr", {"item": 100 + s, "title": f"Show {s}", "season": 1, "episode": e,
                                                   "ep_id": 1000 * s + e, "date": day(-s - 1)}))
        h = S._wanted_rows_html(items, "/wanted?all=1", LIBS, True)
        self.assertIn("Show 10 more titles", h)
        shown = h[:h.index("<tbody class=more>")]
        self.assertEqual(shown.count("class=grp"), S.FOLD_ROWS)
        # every heading in the shown part has its three episodes in the shown part
        self.assertEqual(shown.count("class=wsub"), 3 * S.FOLD_ROWS)
        self.assertIn("<!--nofold-->", h)                     # the page's row-count fold leaves it alone
        page = S.auto_fold("<section id=missing><h2>Missing</h2>" + h + "</section>")
        self.assertEqual(page.count("class=moret"), 1)

    def test_collection_gaps_cap_and_link(self):
        cols = [{"collection": "Alpha", "have": 1, "missing": [{"title": f"M{k}", "year": 2000 + k}
                                                             for k in range(20)], "missing_total": 25}]
        d = {"app": "radarr", "page": 1, "page_size": 50, "missing": {"total": 0, "rows": []},
             "cutoff": {"total": 0, "rows": []}, "calendar": [], "collections": cols * 100,
             "collections_total": 130}
        h = S.render_wanted(d, "radarr", ["radarr"], LIBS, tab="gaps", ui={"radarr": "http://radarr.local:7878/"})
        self.assertIn("(first 100 of 130 collections)", h)
        self.assertIn("M19 (2019) … and 5 more", h)
        self.assertIn("<a href='http://radarr.local:7878/collections' target=_blank rel=noopener>Radarr "
                      "(Collections) ↗</a>", h)
        self.assertIn("<span class=c>130</span>", h)
        plain = S.render_wanted(dict(d, collections=cols, collections_total=1), "radarr", ["radarr"], LIBS, tab="gaps")
        self.assertIn("(1 collection)", plain)
        self.assertIn("Add one in Radarr (Collections) if", plain)     # no address known: no link


class WantedPages(unittest.TestCase):
    def test_a_page_of_titles_not_out_yet_points_on(self):
        rows = [{"item": i, "title": f"Later {i}", "date": day(100 + i), "kind": "digital"} for i in range(3)]
        d = {"app": "radarr", "page": 1, "page_size": 3, "missing": {"total": 9, "rows": rows},
             "cutoff": {"total": 0, "rows": []}, "calendar": [], "collections": []}
        h = S.render_wanted(d, "radarr", ["radarr"], LIBS)
        self.assertIn("Nothing on this page is out yet. Released titles are on the", h)
        self.assertIn(">next pages</a>", h)
        self.assertIn(">Oldest first</a>", h)
        self.assertNotIn("Nothing here is out yet.", h)
        # the last page: nothing further to point at
        last = S.render_wanted(dict(d, page=3), "radarr", ["radarr"], LIBS)
        self.assertIn("Nothing here is out yet.", last)
        self.assertNotIn("next pages", last)
        # already oldest first: only the next pages
        old = S.render_wanted(d, "radarr", ["radarr"], LIBS, sort="oldest")
        self.assertIn(">next pages</a>.", old)
        self.assertNotIn("choose <a", old)


class FixRowsRising(D.HttpBase):
    def test_older_report_flag_on_a_rising_chain_is_no_loops_row(self):
        self.start()
        lib = next(n for n, v in self.svc.libs().items() if v.get("app") == "radarr")
        chain = [{"score": 100, "change": "new"}, {"score": 200, "change": "?"}, {"score": 300, "change": "same"}]
        os.makedirs(self.svc.state_dir, exist_ok=True)
        with open(os.path.join(self.svc.state_dir, S.REPORTS["upgrades"]), "w") as fh:
            json.dump({"at": "2026-12-10T10:00:00", "instances": {lib: {"app": "radarr", "flagged": [
                {"key": "25", "item": 25, "title": "Oak Tree", "flags": ["imported 3 times in 30 days"],
                 "chain": chain},
                {"key": "26", "item": 26, "title": "Elm Tree", "flags": ["imported 3 times in 30 days"],
                 "chain": chain[::-1]}]}}}, fh)
        loops = [r for r in self.svc.fix_items() if r["area"] == "loops"]
        self.assertEqual([r["what"] for r in loops if "Oak Tree" in r["what"]], [])
        self.assertTrue(any("Elm Tree" in r["what"] for r in loops), loops)


class BigDemo(unittest.TestCase):
    """[demo hides it] states, on the big demo's own pages"""

    def test_unreachable_target(self):
        st, h = get(DEMO.port, "/title?lib=radarr&id=3000")
        self.assertEqual(st, 200)
        w = text(h)
        self.assertIn("The most its profile can give a release is 5,700", w)
        self.assertIn("Where it stands: Target can't be reached", w)
        self.assertIn("Upgraded", w)                          # a rising chain: each import scored higher

    def test_announced(self):
        _testenv.fix_clock(self, S, lambda: datetime.datetime(2026, 12, 22, 12))          # another year than the release's
        st, h = get(DEMO.port, "/title?lib=radarr&id=2990")
        w = text(h)
        self.assertIn("Not out yet: expected May 4 2027", w)
        self.assertNotIn("value='refresh'", h)
        self.assertIn("Why isn't it downloaded?", w)

    def test_history_and_subtitles(self):
        st, h = get(DEMO.port, "/title?lib=radarr&id=3002")
        w = text(h)
        self.assertIn("Replaced by an upgrade", w)
        self.assertIn("+9 more", w)
        self.assertIn("score then", w)

    def test_series_counts_scores(self):
        st, h = get(DEMO.port, "/title?lib=sonarr&id=3000")
        w = text(h)
        self.assertIn("26 of 27 episodes are at their target", w)
        self.assertNotIn("27 of 27 episodes are at their target", w)
        st, h = get(DEMO.port, "/title?lib=sonarr&id=3009")
        self.assertIn("2 of 2 aired · 4 to come", text(h))

    def test_wanted(self):
        st, h = get(DEMO.port, "/wanted?lib=radarr")
        self.assertIn("Not out yet (3)", text(h))
        st, h = get(DEMO.port, "/wanted?lib=radarr&tab=gaps")
        self.assertIn("first 100 of 130 collections", text(h))
        self.assertIn("… and 5 more", text(h))
        st, h = get(DEMO.port, "/wanted?all=1")
        self.assertIn("more titles", text(h))


if __name__ == "__main__":
    unittest.main()
