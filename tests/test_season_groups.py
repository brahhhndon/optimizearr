"""1.1.5: Queue and Upgrades show three or more episodes of one season as one row, with every episode's own row, id and
buttons in the fold under it. The facts here: what is grouped and what never is, that a group's count is its
episodes, that no button or form field of an episode changes, that a season's row has no Remove…, and that every
count outside the lists stays what it was."""
import datetime
import json
import os
import re
import sys
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import M, S, big_demo, get, text  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import numbers_table as NT  # noqa: E402

LIBS = {"sonarr": {"app": "sonarr", "ui": "http://h:1"}, "sonarr-b": {"app": "sonarr", "ui": "http://h:2"},
        "radarr": {"app": "radarr", "ui": "http://h:3"}}
AT = "2026-12-20T12:00:00Z"
DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo(state=None, unraid=False, big=False)
    M.make_seasons(DEMO.svc)


def tearDownModule():
    DEMO.close()


def forms(html):
    """every form in html: a sorted list of (its address, its hidden fields, its button's words)"""
    out = []
    for m in re.finditer(r"<form\b[^>]*action='([^']*)'[^>]*>(.*?)</form>", html, re.S):
        fields = tuple(sorted(re.findall(r"<input type=hidden name='?(\w+)'? value='([^']*)'", m.group(2))))
        out.append((m.group(1), fields, text(m.group(2)).strip()))
    return sorted(out)


def element(html, rid, tag):
    """one row or list line by its id, whole (neither holds another of its own kind)"""
    m = re.search(rf"<{tag} [^>]*\bid='{re.escape(rid)}'.*?</{tag}>", html, re.S)
    return m.group(0) if m else None


def group_rows(html, cls):
    """[(the season's row, its fold)] in html"""
    return re.findall(rf"(<tr [^>]*\bclass='[^']*\b{cls}\b[^']*'>.*?</tr>)"
                      r"(<tr [^>]*\bclass=wgx>.*?</ul></details>(?:</div>)?</td></tr>)", html, re.S)


def said(row):
    return int(re.search(r"(\d+) (?:episode|download)s\b", text(row)).group(1))


def qrow(ep, lib="sonarr", series=7, season=2, **kw):
    first = datetime.datetime(2026, 12, 20, 12) - datetime.timedelta(hours=kw.pop("hours", 3))
    r = {"instance": lib, "downloadId": f"{lib}{series}{season}{ep}", "title": "Made Up", "seriesId": series,
         "queue_id": 1000 * season + ep, "release": f"Made.Up.S{season:02d}E{ep:02d}.1080p.WEB-DL.x265-AAA",
         "category": "stalled", "detail": "stalled", "protocol": "torrent", "client": "qBittorrent",
         "waiting": "strike 3/3, 3/6 h", "strikes": 3, "strikes_need": 3, "hours_need": 6,
         "first_seen": first.strftime("%Y-%m-%dT%H:%M:%SZ")}
    r.update(kw)
    return r


def queue_page(rows, **kw):
    rep = {"at": AT, "rows": rows, "settings": {"categories": {"stalled": True}}, "flagged": 0}
    return S.render_queue(rep, "removals are off", "cmd", libs=LIBS, q=kw.pop("q", {}), **kw)


def urow(ep, lib="sonarr", series=9, season=3, flags=("score went down",), old=3700, new=1860, **kw):
    it = {"key": series * 1000 + season * 100 + ep, "item": series, "season": season, "imports": 1,
          "title": f"Made Up S{season:02d}E{ep:02d}", "flags": list(flags),
          "chain": [{"date": "2026-12-18T12:00:00Z", "release": f"Made.Up.S{season:02d}E{ep:02d}.1080p.x264-B", "tier": "x264 Tier 1",
                     "change": "down", "score": new, "by": "arr", "old": f"Made.Up.S{season:02d}E{ep:02d}.x265-A",
                     "old_tier": "x265 MeGusta", "old_score": old}]}
    it.update(kw)
    return lib, it


def upgrades_page(items):
    insts = {}
    for lib, it in items:
        insts.setdefault(lib, {"app": LIBS[lib]["app"], "flagged": [], "counts": {}, "imports": 9})["flagged"].append(it)
    return S.render_upgrades({"at": AT, "days": 30, "instances": insts}, libs=LIBS, q={})


class Case(unittest.TestCase):
    def setUp(self):
        for n, v in (("PAGE_AUTH_FN", lambda: True),):
            p = unittest.mock.patch.object(S, n, v)
            p.start()
            self.addCleanup(p.stop)


class Queue(Case):
    def test_three_are_one_row_and_two_are_not(self):
        self.assertEqual(len(group_rows(queue_page([qrow(1), qrow(2)]), "qgrp")), 0)
        g = group_rows(queue_page([qrow(1), qrow(2), qrow(3)]), "qgrp")
        self.assertEqual([said(row) for row, _f in g], [3])

    def test_never_across_libraries_seasons_series_or_states(self):
        two = lambda **kw: [qrow(1, **kw), qrow(2, **kw)]                       # noqa: E731
        for other in ({"lib": "sonarr-b"}, {"season": 3}, {"series": 8}, {"act": True, "waiting": ""},
                      {"held": "seeding", "waiting": ""}, {"error": "no answer", "act": True}):
            html = queue_page(two() + [qrow(5, **other), qrow(6, **other)])
            self.assertEqual(group_rows(html, "qgrp"), [], other)
            html = queue_page(two() + [qrow(3)] + [qrow(k, **other) for k in (5, 6, 7)])
            self.assertEqual([said(r) for r, _f in group_rows(html, "qgrp")], [3, 3], other)

    def test_a_movie_or_an_unknown_season_is_never_grouped(self):
        rows = [qrow(k, lib="radarr", series=None, movieId=4, release="Made.Up.2020.x265-A") for k in (1, 2, 3)]
        rows += [qrow(k, series=5, release="Made.Up.Special") for k in (4, 5, 6)]
        rows += [qrow(k, series=6, release=f"Made.Up.{x}.x265-A") for k, x in ((7, "S01-S03"), (8, "S01-03"), (9, "S01.S02"))]
        self.assertEqual(group_rows(queue_page(rows), "qgrp"), [])

    def test_a_season_pack_is_of_its_season(self):
        for rel, sn in (("Made.Up.S02.1080p.x265-A", 2), ("Made Up S02 1080p", 2), ("Made.Up.S02E04.x265-A", 2),
                        ("Made.Up.S02-1080p", 2), ("Made.Up.S01-S03.x265", None), ("Made.Up.S01-03.x265", None),
                        ("Made.Up.2020.x265", None)):
            self.assertEqual(S.queue_season({"release": rel}), sn, rel)

    def test_each_episode_keeps_its_id_and_its_forms(self):
        rows = [qrow(k) for k in range(1, 6)]
        html = queue_page(rows)
        for r in rows:
            rid = S.queue_row_id(r)
            alone = element(queue_page([r]), rid, "tr")
            line = element(html, rid, "li")
            self.assertTrue(alone and forms(alone))
            self.assertEqual(forms(line), forms(alone))
        self.assertEqual(len(re.findall(r"\bid='", html)), len(set(re.findall(r"\bid='([^']+)'", html))))

    def test_every_button_that_removes_names_its_episode(self):
        """1.1.8 (C11-1): 11 downloads of one season had 33 buttons with 3 names"""
        for kw in ({}, {"act": True, "waiting": ""}, {"category": "needs_you", "waiting": ""}):
            (_row, fold), = group_rows(queue_page([qrow(k, **kw) for k in (1, 2, 3)]), "qgrp")
            said = re.findall(r"<(?:button|input)\b[^>]* aria-label='((?:Remove|Import|More actions)[^']*)'", fold)
            self.assertTrue(said)
            self.assertEqual(len(said), len(set(said)), said)
            self.assertTrue(all(re.search(r" S\d\dE\d\d\b", x) for x in said), said)

    def test_the_season_row_has_no_button_that_removes(self):
        for kw in ({}, {"act": True, "waiting": ""}, {"error": "x"}, {"category": "needs_you", "waiting": ""}):
            (row, fold), = group_rows(queue_page([qrow(k, **kw) for k in (1, 2, 3)]), "qgrp")
            self.assertEqual(forms(row), [])
            self.assertEqual(fold.count("<li "), 3)

    def test_the_season_row_has_its_rows_state_color(self):
        for kw, cls in (({}, "p-find"), ({"act": True, "waiting": ""}, "p-bad"), ({"error": "x"}, "p-bad"),
                        ({"category": "needs_you", "waiting": "", "strikes": 0}, "p-warn")):
            html = queue_page([qrow(k, **kw) for k in (1, 2, 3)])
            (row, fold), = group_rows(html, "qgrp")
            self.assertIn(cls, row, kw)
            if kw and cls == "p-bad":                       # 1.3.0: a row that only waits says it in words, without a pill
                self.assertIn(cls, fold, kw)

    def test_state_is_one_line_and_kept_is_said_once(self):
        rows = [qrow(k, hours=h, keep_in_client="its tracker is private") for k, h in ((1, 4), (2, 4), (3, 2))]
        html = queue_page(rows)
        (row, fold), = group_rows(html, "qgrp")
        self.assertRegex(text(row), r"2 to 4 h")
        self.assertEqual(html.count("its tracker is private"), 1)
        self.assertNotIn("its tracker is private", fold)
        self.assertIn("after 2 more h", text(fold))
        rows[0]["keep_in_client"] = "another torrent shares its files"         # two reasons: each row says its own
        (row, fold), = group_rows(queue_page(rows), "qgrp")
        self.assertIn("its tracker is private", fold)
        self.assertIn("another torrent shares its files", fold)

    def test_when_a_season_goes_agrees_with_each_row(self):
        now = datetime.datetime(2026, 12, 20, 12)
        for hours, strikes in ((3, 3), (5.5, 3), (7, 3), (2, 1), (8, 1)):
            r = qrow(1, hours=hours, strikes=strikes)
            one, all_ = S.strike_when(r, None, AT), S.strikes_left_words([r, r, r], True, AT)
            left = max(0, -int(-(6 - hours) // 1))
            self.assertEqual("strike" in one, "strike" in all_, (one, all_))
            self.assertEqual(bool(left), " h" in all_, (one, all_, now))
            if left > 1:
                self.assertIn(f"{left} more h", one)
                self.assertIn(f"{left} h", all_)
        # CODE-4: one is due on the next run, the others later: never the last one's time as the time of all
        due, late = qrow(1, hours=7, strikes=3), qrow(2, hours=1, strikes=3)
        self.assertEqual(S.strikes_left_words([due, late, late], True, AT), "Removed from the next run on, the last in about 5 h")
        self.assertEqual(S.strikes_left_words([qrow(1, hours=7, strikes=1), late], True, AT),
                         "Removed in up to about 5 h (some need up to 2 more strikes too)")
        self.assertTrue(S.strikes_left_words([qrow(1)], False, AT).startswith("Would be removed"))
        self.assertEqual(S.strikes_left_words([qrow(1, waiting="12 min of 24 h", strikes_need=None)], True, AT), "")

    def test_no_removal_time_while_removals_are_paused(self):
        """1.1.6 (S2-2): the season's row, a download's own row, Recent strikes and Strikes promise nothing then"""
        rows = [qrow(1), qrow(2), qrow(3), qrow(4, act=True, waiting=None)]
        rep = {"at": AT, "rows": rows, "applied": True, "settings": {"categories": {"stalled": True}}, "flagged": 1}
        hold = "removals paused: the last config check failed. Why: made up"
        page_, strikes = (S.render_queue(rep, hold, "cmd", libs=LIBS, q={}), S.render_queue_strikes(rep, hold, LIBS))
        for h in (page_, strikes):
            self.assertIn("ot removed while removals are paused", text(h))
            self.assertNotRegex(text(h), r"(?i)removed in about|will be removed|more h\b|leaves Sonarr")
            self.assertIn("Why: made up", text(h))
        # R4-4: paused is amber, as the box above says it; red comes back with the removals
        self.assertIn("<span class='pill p-find'>removals paused</span>", page_)
        self.assertNotIn("pill p-bad", page_)
        self.assertIn("<span class='pill p-bad'>will be removed</span>", S.render_queue(rep, None, "cmd", libs=LIBS, q={}))
        self.assertIn("Removed in about", text(S.render_queue(rep, None, "cmd", libs=LIBS, q={})))
        self.assertIn("on the next run", S.strike_when(rows[3], None, AT))

    def test_a_read_only_library_is_never_given_a_time(self):
        rows = [qrow(k, report_only=True, keep_in_client="private torrent") for k in range(1, 4)]
        rep = {"at": AT, "rows": rows, "settings": {"categories": {"stalled": True}}}
        for hold in (None, "removals are off", "removals paused: made up"):
            h = text(S.render_queue(rep, hold, "cmd", libs=LIBS, q={}))
            self.assertIn("only reports", h)
            self.assertNotRegex(h, r"(?i)removed in about|leaves? Sonarr's queue|Once its strikes run out")
            one = text(S.render_queue(dict(rep, rows=rows[:1]), hold, "cmd", libs=LIBS, q={}))
            self.assertIn("a Read only library: queue cleaning only reports here", one)
            st = text(S.render_queue_strikes(rep, hold, LIBS))
            self.assertIn("never: it is in a Read only library", st)
            self.assertNotRegex(st, r"more h\b|on the next run|stays in the client")

    def test_an_idle_wait_is_said_in_place_of_a_time(self):
        r = qrow(1, hours=7, waiting="needs 7 days without activity (now 0.3)", idle_days=0.3, idle_need=7)
        self.assertEqual(S.strikes_left_words([r, r, r], True, AT), "Removed only after 7 days without activity")
        self.assertEqual(S.strike_when(r, None, AT), "after 7 days without activity (now 0.3)")
        r["strikes"] = 1
        self.assertEqual(S.strikes_left_words([r, r, r], True, AT),
                         "Removed only after 7 days without activity and up to 2 more strikes")

    def test_more_than_the_safety_stop_takes_is_not_promised(self):
        rep = {"at": AT, "rows": [qrow(k) for k in range(1, 5)], "settings": {"categories": {"stalled": True}, "max_removals": 3}}
        (row, _f), = group_rows(S.render_queue(rep, None, "cmd", libs=LIBS, q={}), "qgrp")
        self.assertIn("safety stop", text(row))
        self.assertNotIn("Removed", text(row))

    def test_an_episode_is_counted_once(self):
        rel = lambda x, g: f"Made.Up.S02{x}.1080p.x265-{g}"                                  # noqa: E731
        for rels, words in (([rel("E05", g) for g in "ABCDEF"], "6 downloads · S02E05"),
                            ([rel("E01E02", "A"), rel("E03E04", "A"), rel("E05", "A")], "3 downloads · S02E01–E05"),
                            ([rel(f"E0{k}", "A") for k in (1, 2, 3)], "3 episodes · S02E01–E03")):
            rows = [qrow(k, release=x) for k, x in enumerate(rels, 1)]
            (row, fold), = group_rows(queue_page(rows), "qgrp")
            self.assertIn(words, text(row))
            self.assertIn(" ".join(words.split()[:2]), text(fold))
            self.assertIn(words, text(S.title_queue_rows(rows, LIBS, {}, "/title")))

    def test_strikes_says_what_stays_in_the_client(self):
        def cell(r, **sets):
            return text(S.render_queue_strikes({"at": AT, "rows": [r], "settings": sets}, None, LIBS))
        stays = "the torrent stays in the client"
        self.assertIn(f"{stays} (private torrent)", cell(qrow(1, keep_in_client="private torrent")))
        self.assertIn(stays, cell(qrow(1, keep_in_client="private torrent", removed=True)))
        self.assertIn(f"{stays} (removing torrents from the client is off)", cell(qrow(1), remove_from_client=False))
        self.assertIn(stays, cell(qrow(1, indexer="Priv"), keep_in_client_indexers=["Priv"]))
        self.assertIn("its files stay in the download client", cell(qrow(1, protocol="usenet")))
        self.assertNotIn("Only leaves the queue", cell(qrow(1, indexer="Pub"), keep_in_client_indexers=["Priv"]))

    def test_lidarrs_own_protocol_name_reads_as_torrent(self):
        rep = S.clean_report("queue", {"rows": [{"category": "stalled", "protocol": "torrentdownloadprotocol"},
                                                {"category": "stalled", "protocol": "usenetdownloadprotocol"}],
                                       "normal": [{"protocol": "torrentdownloadprotocol"}]})
        self.assertEqual([r["protocol"] for r in rep["rows"] + rep["normal"]], ["torrent", "usenet", "torrent"])
        self.assertTrue(rep["rows"][0]["keep_in_client"])            # its removal only leaves the queue (arrtool)

    def test_a_slow_download_is_searched_again_unless_that_is_off(self):
        rep = {"at": AT, "rows": [qrow(1, category="slow")], "settings": {"categories": {"slow": True, "stalled": True}}}
        no = "not blocklisted, and no new search starts"
        self.assertNotIn(no, text(S.render_queue(rep, None, "cmd", libs=LIBS, q={})))
        self.assertIn("searched again", text(S.render_queue(rep, None, "cmd", libs=LIBS, q={})))
        rep["settings"]["slow_blocklist"] = False
        self.assertIn(no, text(S.render_queue(rep, None, "cmd", libs=LIBS, q={})))
        rep["rows"] = [qrow(1)]
        rep["removals"] = {"days": 7, "removed": 87, "searched": 55, "brought": 0, "unknown": 5}
        h = text(S.render_queue(rep, None, "cmd", libs=LIBS, q={}))
        self.assertIn("and searched again", h)
        self.assertIn("removed 87 downloads. For 55 of them Radarr or Sonarr was asked to search again: 0 have a new file "
                      "since, and 5 can't be told.", h)

    def test_a_torrent_in_error_has_its_own_group(self):
        h = queue_page([qrow(1, category="client_error", waiting="", strikes=0, strikes_need=0)])
        self.assertIn("id=q-client_error", h.replace("'", ""))
        self.assertIn("1 torrent in error", text(h))
        self.assertIn("Torrent in error", text(h))
        self.assertNotIn("Client error", text(h))
        self.assertIn("never removed", text(h))

    def test_a_long_state_may_wrap(self):
        """R4-2: it lay under the row's buttons at 1280"""
        h = queue_page([qrow(1, category="slow", held="ignored: tracker made.up.example")])
        self.assertIn("Stays for now: ignored by tracker made.up.example", h)         # 1.3.0: a sentence, no pill
        self.assertNotIn("pw'>strike", queue_page([qrow(1, waiting="strike 2 of 3")]))

    def test_recent_strikes_has_one_line_a_season(self):
        log = lambda n, at: [[1766200000 + at, "stalled", n]]  # noqa: E731
        rows = [qrow(k, strikes=2 + k % 2, strike_log=log(2, k)) for k in range(1, 7)] + [
            qrow(1, series=8, title="Another", strike_log=log(3, 0)), qrow(2, series=8, title="Another", strike_log=log(3, 1)),
            qrow(9, strikes=3, category="slow", strike_log=log(3, 2))]
        card = re.search(r"<section id=q-strikes.*?</section>", S.render_strike_recent({"at": AT, "rows": rows}, None), re.S).group(0)
        lines = [text(x) for x in re.findall(r"<tr>(.*?)</tr>", card, re.S)[1:]]
        self.assertEqual(len(lines), 4, lines)                     # the season, its slow one, and two of another show
        one, = [x for x in lines if "6 downloads" in x]
        self.assertRegex(one, r"Made Up S02.*2 to 3 \(limit 3\)")
        self.assertIn("View all 9 downloads with strikes", text(card))

    def test_wanted_says_a_season_search_may_bring_a_pack_as_upgrades_does(self):
        # 1.3.0 (F5-4): more seasons than buttons: the newest three, the specials last, the rest on the title's page
        h = S._wanted_group_head("sonarr", [{"title": "Made Up", "item": 7, "season": n, "episode": 1} for n in (0, 1, 2, 3, 4)],
                                 "/wanted?lib=sonarr", LIBS)
        self.assertEqual(re.findall(r">Search season (\d+)<", h), ["4", "3", "2"])
        self.assertIn(f"href='{S._e(S.title_href('sonarr', 7))}'>2 more seasons →</a>", h)
        h = S._wanted_group_head("sonarr", [{"title": "Made Up", "item": 7, "season": n, "episode": 1} for n in (0, 1)],
                                 "/wanted?lib=sonarr", LIBS)
        self.assertEqual(re.findall(r">Search season (\d+)<", h), ["1", "0"])
        self.assertNotIn("more season", h)
        h = S._wanted_group_head("sonarr", [{"title": "Made Up", "item": 7, "season": 2, "episode": k} for k in (1, 2)],
                                 "/wanted", LIBS)
        self.assertIn("Search season 2", h)
        self.assertIn(S.SEASON_SEARCH_HINT, h)

    def test_the_section_still_counts_downloads(self):
        html = queue_page([qrow(k) for k in range(1, 6)])
        self.assertEqual(NT.section_count(html, "q-stalled"), 5)


class Upgrades(Case):
    def test_three_are_one_row_and_two_are_not(self):
        self.assertEqual(group_rows(upgrades_page([urow(1), urow(2)]), "ugrp"), [])
        g = group_rows(upgrades_page([urow(1), urow(2), urow(3)]), "ugrp")
        self.assertEqual([said(row) for row, _f in g], [3])
        self.assertEqual(g[0][1].count("<li "), 3)

    def test_never_across_libraries_seasons_or_series(self):
        for other in ({"lib": "sonarr-b"}, {"season": 4}, {"series": 8}):
            html = upgrades_page([urow(1), urow(2), urow(5, **other), urow(6, **other)])
            self.assertEqual(group_rows(html, "ugrp"), [], other)

    def test_before_and_now_are_one_pair_or_a_range(self):
        (row, _f), = group_rows(upgrades_page([urow(1), urow(2), urow(3)]), "ugrp")
        for x in ("x265 MeGusta", "3,700", "x264 Tier 1", "1,860", "−1,840"):
            self.assertIn(x, text(row))
        (row, _f), = group_rows(upgrades_page([urow(1), urow(2, old=3900), urow(3, new=1700)]), "ugrp")
        for x in ("3,700–3,900", "1,700–1,860", "−1,840 to −2,040"):
            self.assertIn(x, text(row))

    def test_an_episode_with_no_file_is_not_in_the_now_range(self):
        def gone(ep, **kw):
            lib, it = urow(ep, **kw)
            it["gone_at"] = "2026-12-19T12:00:00Z"
            return lib, it
        (row, _f), = group_rows(upgrades_page([gone(k) for k in (1, 2, 3)]), "ugrp")
        self.assertIn("Now no file", text(row))
        self.assertNotIn("1,860", text(row))
        self.assertNotIn("sdel", row)
        (row, _f), = group_rows(upgrades_page([urow(1), urow(2, new=1700), gone(3, new=90)]), "ugrp")
        self.assertIn("1,700–1,860", text(row))
        self.assertIn("−1,840 to −2,000", text(row))

    def test_each_episode_keeps_its_id_and_its_forms(self):
        items = [urow(k) for k in (1, 2, 3, 4)]
        html = upgrades_page(items)
        for lib, it in items:
            rid = S.row_id("u", lib, it["item"], it["title"])
            alone = element(upgrades_page([(lib, it)]), rid, "tr")
            line = element(html, rid, "li")
            self.assertTrue(forms(alone))
            self.assertEqual(forms(line), forms(alone))

    def test_the_season_search_is_wanteds(self):
        (row, _f), = group_rows(upgrades_page([urow(1), urow(2), urow(3)]), "ugrp")
        wanted = S._wanted_rows_html([("sonarr", "sonarr", {"item": 9, "title": "Made Up", "season": 3, "episode": k,
                                                            "ep_id": k, "date": "2020-01-01"}) for k in (1, 2, 3)],
                                     "/wanted", LIBS)
        head = re.search(r"<tr [^>]*\bclass=grp>.*?</tr>", wanted, re.S).group(0)
        strip = lambda fs: [(a, tuple(x for x in f if x[0] != "back"), w) for a, f, w in fs]      # noqa: E731
        self.assertEqual(strip(forms(row)), strip(forms(head)))
        self.assertEqual(len(forms(row)), 1)
        self.assertIn("season pack", re.search(r"<button[^>]*title='([^']*)'", row).group(1))

    def test_a_season_going_back_and_forth_gets_no_plain_search(self):
        loop = ("imported 3 times in 30 days",)
        for flags in ((loop, loop, loop), (("score went down",), ("score went down",), loop)):
            items = [urow(k, flags=f) for k, f in enumerate(flags, 1)]
            (row, _f), = group_rows(upgrades_page(items), "ugrp")
            self.assertEqual([dict(f)["do"] for _a, f, _w in forms(row)], ["releases"])

    def test_the_season_row_has_its_worst_rows_mark(self):
        items = [urow(1, flags=("imported 3 times in 30 days",)), urow(2, flags=("imported 3 times in 30 days",)), urow(3)]
        (row, fold), = group_rows(upgrades_page(items), "ugrp")
        self.assertIn("f-bad", row)
        self.assertEqual(sorted(re.findall(r"<li [^>]*\bf-(\w+)'", fold)), ["bad", "warn", "warn"])


class WholePages(unittest.TestCase):
    """the demo's Queue and Upgrades with a long season on each, and the counts other pages say"""
    def test_the_lists_hold_every_row_once(self):
        _st, q = get(DEMO.port, "/queue")
        with open(os.path.join(DEMO.svc.state_dir, "queue-clean.json")) as fh:
            rows = json.load(fh)["rows"]
        for r in rows:
            self.assertEqual(q.count(f"id='{S.queue_row_id(r)}'"), 1, r["release"])
        self.assertEqual([said(r) for r, _f in group_rows(q, "qgrp")], [M.SEASON_STALLED[2]])
        _st, u = get(DEMO.port, "/upgrades")
        (row, fold), = group_rows(u, "ugrp")
        self.assertEqual((said(row), fold.count("<li ")), (M.SEASON_WORSE[2],) * 2)

    def test_the_same_counts_with_and_without_groups(self):
        pages = ("/", "/queue", "/upgrades", "/fix", "/fix?area=loops", "/system/strikes")
        counts = lambda: [re.findall(r"data-count-[\w-]+='\d+'|<b class=tn>[\d,]+</b>|<span class=mut>\([\d,]+\)</span>",   # noqa: E731
                                     get(DEMO.port, p)[1]) for p in pages]
        now = counts()
        with unittest.mock.patch.object(S, "SEASON_GROUP_MIN", 10 ** 6):
            self.assertEqual(group_rows(get(DEMO.port, "/queue")[1], "qgrp"), [])
            self.assertEqual(counts(), now)

    def test_to_fix_is_unchanged(self):
        page = lambda: re.sub(r"\d+ (?:sec|min) ago", "", get(DEMO.port, "/fix?area=loops")[1])      # noqa: E731
        now = page()
        with unittest.mock.patch.object(S, "SEASON_GROUP_MIN", 10 ** 6):
            self.assertEqual(page(), now)


if __name__ == "__main__":
    unittest.main()
