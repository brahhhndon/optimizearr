"""Leaving Soon, more rules and reports: skip_watchlisted (Seerr), the per-user rules (Tautulli), efficient_first,
order_by / min_size_gb / the free-space target, a warn_days list, sonarr_status, keep_franchise_watched_days,
plex_promote (its one Plex write gate and undo), leaving-soon --title, and the household notification target.
Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import ls_fakes as F  # noqa: E402
import test_leaving_soon as L  # noqa: E402

NOW, DAY = F.NOW, F.DAY
LIB = {"watched_more_than_days": 365, "never_played_added_more_than_days": 400}


def plex_row(rk, last=None):
    return {"rk": rk, "last": last, "played": bool(last), "added": NOW - 900 * DAY}


class Judge(F.LsBase):
    def judge(self, app, it, lib=None, extra=None, seerr=None, plex=None):
        key = T.ls_key(app, it)
        plex = plex or {key: plex_row("11", last=NOW - 800 * DAY)}
        return T.ls_judge(self.model(), app, app, it, {1: "1080p"}, dict(LIB, **(lib or {})), plex, {}, seerr, NOW,
                          400, extra)


class ConfErrors(unittest.TestCase):
    def errs(self, lib=None, app="radarr", **top):
        lib = dict({"section": "Movies", "watched_more_than_days": 365}, **(lib or {}))
        c = {"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}},
             "seerr": {"url": "http://s"}, "tautulli": {"url": "http://t"},
             "plex": {"url": "http://p", "sections": ["Movies"]},
             "leaving_soon": dict({"enabled": True, "libraries": {app: lib}}, **top)}
        return " ".join(T.ls_feature_conf_errors(c) + T.leaving_soon_conf_errors(c))

    def test_good_shapes(self):
        self.assertEqual(self.errs({"skip_watchlisted": True, "keep_until_requester_watched": True,
                                    "require_all_users_watched": ["Ann", "Bo"], "order_by": "gbh", "min_size_gb": 2,
                                    "free_target_gb": 500, "keep_franchise_watched_days": 90}), "")
        self.assertEqual(self.errs({"sonarr_status": "ended", "require_all_users_watched": "all",
                                    "free_target_percent": 15}, app="sonarr"), "")
        self.assertEqual(self.errs(warn_days=[7, 3, 1], efficient_first={"enabled": True, "second_grace_days": 30},
                                   plex_promote={"home": True, "shared_home": False, "recommended": True}), "")

    def test_bad_shapes(self):
        for lib, want in (({"skip_watchlisted": "yes"}, "skip_watchlisted"), ({"order_by": "random"}, "order_by"),
                          ({"min_size_gb": 0}, "min_size_gb"), ({"free_target_percent": 100}, "free_target_percent"),
                          ({"free_target_gb": 5, "free_target_percent": 5}, "not both"),
                          ({"require_all_users_watched": []}, "require_all_users_watched"),
                          ({"require_all_users_watched": "everyone"}, "require_all_users_watched"),
                          ({"sonarr_status": "ended"}, "for a Sonarr library"),
                          ({"sonarr_status": "paused"}, "sonarr_status is one of"),
                          ({"keep_franchise_watched_days": -1}, "keep_franchise_watched_days")):
            self.assertIn(want, self.errs(lib), lib)
        self.assertIn("for a Radarr library", self.errs({"keep_franchise_watched_days": 30}, app="sonarr"))
        self.assertIn("warn_days", self.errs(warn_days=[7, -1]))
        self.assertIn("warn_days", self.errs(warn_days=[1, 2, 3, 4, 5, 6, 7]))
        self.assertIn("second_grace_days", self.errs(efficient_first={"enabled": True, "second_grace_days": 0}))
        self.assertIn("unknown leaving_soon.efficient_first", self.errs(efficient_first={"on": True}))
        self.assertIn("plex_promote.home", self.errs(plex_promote={"home": "yes"}))
        self.assertIn("unknown leaving_soon.plex_promote", self.errs(plex_promote={"friends": True}))

    def test_sources_the_rules_need(self):
        c = {"instances": {"radarr": {"app": "radarr"}},
             "leaving_soon": {"enabled": True, "libraries": {"radarr": {"skip_watchlisted": True,
                                                                        "require_all_users_watched": "all"}}}}
        e = " ".join(T.ls_feature_conf_errors(c))
        self.assertIn("no seerr block", e)
        self.assertIn("no tautulli block", e)
        # a Jellyfin library reads each user's played state from the server: no Tautulli needed
        c["leaving_soon"]["libraries"]["radarr"]["server"] = "jellyfin"
        self.assertNotIn("tautulli", " ".join(T.ls_feature_conf_errors(c)))

    def test_helpers(self):
        conf = {"grace_days": 14, "warn_days": [1, 7, 3]}
        self.assertEqual(T.ls_grace_secs(conf), 14 * DAY)
        self.assertEqual(T.ls_warn_list(conf), [7 * DAY, 3 * DAY, 1 * DAY])
        self.assertEqual(T.ls_warn_list({"warn_days": 0}), [])
        conf["efficient_first"] = {"enabled": True}
        self.assertEqual(T.ls_grace_secs(conf), 44 * DAY)            # never shorter than grace_days
        self.assertEqual(T.ls_promote_flags({"plex_promote": {"home": True}}), (0, 1, 0))
        self.assertEqual(T.ls_promote_flags({}), (0, 0, 0))


class Rules(Judge):
    def test_watchlist(self):
        it = F.movie(1, "Alpha", 101)
        self.assertTrue(self.judge("radarr", it, extra={"watchlist": set()})[0])
        ok, why, _ = self.judge("radarr", it, {"skip_watchlisted": True}, {"watchlist": {("movie", 101)}})
        self.assertEqual((ok, why), (False, "on a user's watchlist"))
        self.assertTrue(self.judge("radarr", it, {"skip_watchlisted": True}, {"watchlist": {("tv", 101)}})[0])
        # not read, or no TMDB id: kept (fail closed)
        self.assertIn("not read", self.judge("radarr", it, {"skip_watchlisted": True}, {})[1])
        sh = F.series(1, "Show One", 501, {1: (2, True)})
        self.assertIn("no TMDB id", self.judge("sonarr", sh, {"skip_watchlisted": True}, {"watchlist": set()})[1])

    def plays(self, *users):
        k = T._watch_key("movie", "Alpha", 2001)
        return {k: {"last": NOW - 500 * DAY, "users": {T._ls_user_hash(u): NOW - 500 * DAY for u in users}}}

    def test_requester_watched(self):
        it = F.movie(1, "Alpha", 101)
        seerr = {("movie", 101): {"last": NOW - 600 * DAY, "by": {"bob"}}}
        lib = {"keep_until_requester_watched": True}
        ok, why, _ = self.judge("radarr", it, lib, {"plays": self.plays("ann")}, seerr)
        self.assertEqual((ok, why), (False, "its requester hasn't watched it yet"))
        self.assertTrue(self.judge("radarr", it, lib, {"plays": self.plays("Bob")}, seerr)[0])   # case ignored
        self.assertTrue(self.judge("radarr", it, lib, {"plays": {}}, None)[0])        # nobody requested it
        self.assertIn("not read", self.judge("radarr", it, lib, {}, seerr)[1])

    def test_all_users_watched(self):
        it = F.movie(1, "Alpha", 101)
        lib = {"require_all_users_watched": ["Ann", "Bo"]}
        ok, why, _ = self.judge("radarr", it, lib, {"plays": self.plays("ann")})
        self.assertEqual((ok, why), (False, "not yet watched by 1 of 2 user(s)"))
        self.assertTrue(self.judge("radarr", it, lib, {"plays": self.plays("ann", "bo")})[0])
        people = [frozenset({T._ls_user_hash("ann"), T._ls_user_hash("Ann Smith")}),
                  frozenset({T._ls_user_hash("cy")})]
        lib = {"require_all_users_watched": "all"}
        self.assertFalse(self.judge("radarr", it, lib, {"plays": self.plays("Ann Smith"), "people": people})[0])
        self.assertTrue(self.judge("radarr", it, lib, {"plays": self.plays("ann", "cy"), "people": people})[0])
        self.assertIn("no user", self.judge("radarr", it, lib, {"plays": {}, "people": []})[1])

    def test_sonarr_status(self):
        sh = F.series(1, "Show One", 501, {1: (2, True)})
        for st, cur, ok in (("ended", "ended", True), ("ended", "continuing", False), ("ended", None, False),
                            ("continuing", "continuing", True), ("continuing", "ended", False),
                            ("continuing", None, False), ("any", None, True)):
            s = dict(sh, status=cur) if cur else sh
            self.assertEqual(self.judge("sonarr", s, {"sonarr_status": st}, {})[0], ok, (st, cur))

    def test_min_size(self):
        self.assertFalse(self.judge("radarr", F.movie(1, "Alpha", 101, size=1e9), {"min_size_gb": 2}, {})[0])
        self.assertTrue(self.judge("radarr", F.movie(1, "Alpha", 101, size=3e9), {"min_size_gb": 2}, {})[0])
        it = F.movie(1, "Alpha", 101)
        del it["sizeOnDisk"]
        self.assertIn("size unknown", self.judge("radarr", it, {"min_size_gb": 2}, {})[1])

    def test_franchise(self):
        a = dict(F.movie(1, "Alpha", 101), collection={"tmdbId": 9})
        b = dict(F.movie(2, "Bravo", 102), collection={"tmdbId": 9})
        plex = {"tmdb:101": plex_row("11", NOW - 800 * DAY), "tmdb:102": plex_row("12", NOW - 20 * DAY)}
        fr = T.ls_franchise([a, b], plex, {})
        ok, why, _ = self.judge("radarr", a, {"keep_franchise_watched_days": 90}, {"franchise": fr}, plex=plex)
        self.assertFalse(ok)
        self.assertIn("Bravo", why)
        self.assertTrue(self.judge("radarr", a, {"keep_franchise_watched_days": 10}, {"franchise": fr}, plex=plex)[0])

    def test_franchise_on_the_other_servers(self):
        """1.2.8 (deletes-1): the latest play of all servers counts, and one nobody can date counts as now"""
        a = dict(F.movie(1, "Alpha", 101), collection={"tmdbId": 9})
        b = dict(F.movie(2, "Bravo", 102), collection={"tmdbId": 9})
        old = NOW - 800 * DAY

        def judge(own=None, others=None, watch=None, lib=90):
            plex = {"tmdb:101": plex_row("11", old), "tmdb:102": dict(plex_row("12", old), **(own or {}))}
            fr = T.ls_franchise([a, b], plex, watch or {}, False, others)
            return self.judge("radarr", a, {"keep_franchise_watched_days": lib}, {"franchise": fr}, plex=plex)[:2]
        there = lambda **r: {"emby": {"tmdb:102": [{"rk": "e1", "last": old, "played": True}, dict({"rk": "e2", "last": None}, **r)]}}   # noqa: E731
        self.assertTrue(judge(others=there())[0])                                  # an item there that nobody played
        self.assertTrue(judge(others={"emby": {"tmdb:777": [{"rk": "e3", "last": NOW}]}})[0])           # another movie
        self.assertEqual(judge(others=there(last=NOW - 20 * DAY, played=True)),
                         (False, "Bravo, in the same collection, was played 20 d ago (keep_franchise_watched_days 90)"))
        self.assertTrue(judge(others=there(last=NOW - 20 * DAY, played=True), lib=10)[0])
        dark = (False, "when Bravo, in the same collection, was last played isn't known (keep_franchise_watched_days 90)")
        for r in ({"played": True}, {"unread": True}, {"last": old, "undated": True}):
            self.assertEqual(judge(others=there(**r)), dark, r)
        for own in ({"last": None, "played": True}, {"unread": True}):                 # its own server's too
            self.assertEqual(judge(own), dark, own)
        two = {"ambiguous": 2, "last": None, "rows": [plex_row("12", old), plex_row("13", NOW - 5 * DAY)]}
        self.assertIn("was played 5 d ago", judge(two)[1])
        plex = {"plex": {"tmdb:102": [{"rk": "77", "last": None}]}}                    # Tautulli's play of the Plex item
        self.assertIn("was played 3 d ago", judge(others=plex, watch={T._plex_key("77"): {"last": NOW - 3 * DAY}})[1])
        self.assertEqual(S.ls_skip_words(dark[1]), "when another movie of its collection was last played isn't known")

    def test_trace(self):
        tr = []
        self.judge("radarr", F.movie(1, "Alpha", 101), {"min_size_gb": 9}, {"_trace": tr})
        self.assertEqual(tr[-1][:2], ("min_size_gb", False))
        self.assertTrue(all(ok for _, ok, _ in tr[:-1]))


class Readers(unittest.TestCase):
    class Side:
        # broken: Seerr itself fails (HTTP 500). A user whose plex.tv read failed (down, an expired token) has no such
        # error: Seerr catches it and answers 200 with no pages, as for a really empty list, so such a user is one with
        # no list here (server/api/plextv.ts getWatchlist, routes/user, seerr 18a90b4e). no_login: users without a Plex
        # login and without a list: one page of nothing (server/routes/user/index.ts: Seerr 3.5.2 lines 1010-1018,
        # Jellyseerr 2.7.3 lines 846-854, Overseerr 1.35.0 lines 721-729)
        def __init__(self, users, lists, broken=None, no_login=(), unnamed=None):
            self.users, self.lists, self.broken, self.calls = users, lists, broken, []
            self.no_login, self.unnamed = no_login, unnamed or {}        # unnamed: titles Seerr counts but leaves out

        def get(self, path, **q):
            self.calls.append((path, q))
            if path == "/api/v1/user":
                rows = self.users[q["skip"]:q["skip"] + q["take"]]
                pages = max(1, -(-len(self.users) // q["take"]))
                return {"pageInfo": {"page": q["skip"] // q["take"] + 1, "pages": pages}, "results": rows}
            uid = int(path.split("/")[4])
            if uid == self.broken:
                raise RuntimeError("Seerr: HTTP 500")
            pages = self.lists.get(uid, [])
            if uid in self.no_login:
                return {"page": 1, "totalPages": 1, "totalResults": 0, "results": []}
            return {"page": q["page"], "totalPages": len(pages),
                    "totalResults": sum(map(len, pages)) + self.unnamed.get(uid, 0),
                    "results": pages[q["page"] - 1] if pages else []}

    def test_watchlists_all_users_all_pages(self):
        users = [{"id": i} for i in range(1, 61)]
        lists = {3: [[{"tmdbId": 101, "mediaType": "movie"}], [{"tmdbId": 9501, "mediaType": "tv"}]],
                 60: [[{"tmdbId": 7, "mediaType": "movie"}, {"mediaType": "movie"}]]}
        got = T.ls_seerr_watchlists(self.Side(users, lists))
        self.assertEqual(got, {("movie", 101), ("tv", 9501), ("movie", 7)})

    def test_one_unread_watchlist_stops_it(self):
        with self.assertRaises(RuntimeError):
            T.ls_seerr_watchlists(self.Side([{"id": 1}, {"id": 2}], {}, broken=2))

    def test_every_empty_answer_is_an_empty_list(self):
        # user 1 has no Plex login, user 2 has one and nothing on the list, user 3 has a title
        counts, short = {}, set()
        side = self.Side([{"id": 1}, {"id": 2}, {"id": 3}], {3: [[{"tmdbId": 7, "mediaType": "movie"}]]}, no_login=(1,))
        self.assertEqual(T.ls_seerr_watchlists(side, counts=counts, short=short), {("movie", 7)})
        self.assertEqual((counts, short), ({1: 0, 2: 0, 3: 1}, set()))

    def test_a_page_without_the_titles_it_counts_raises(self):
        for d in ({"page": 1, "totalPages": 1, "totalResults": 4}, {"page": 1, "totalPages": 3, "totalResults": 41},
                  {"page": 1, "totalPages": 2, "totalResults": 0}, {"page": 1, "totalPages": 1}, {}):
            side = self.Side([{"id": 1}], {})
            real = side.get
            side.get = lambda path, **q: dict(d, results=[]) if "watchlist" in path else real(path, **q)  # noqa: B023
            with self.assertRaises(RuntimeError, msg=d) as cm:
                T.ls_seerr_watchlists(side)
            self.assertEqual("Seerr counts" in str(cm.exception), bool(d.get("totalResults")), d)

    def test_a_list_that_stops_in_the_middle_raises(self):
        class Cut(self.Side):
            def get(self, path, **q):
                d = super().get(path, **q)
                return {"page": 2, "totalPages": 0, "totalResults": 0, "results": []} if q.get("page") == 2 else d
        lists = {1: [[{"tmdbId": 101, "mediaType": "movie"}], [{"tmdbId": 102, "mediaType": "movie"}]]}
        with self.assertRaises(RuntimeError):
            T.ls_seerr_watchlists(Cut([{"id": 1}], lists))

    def test_a_user_list_cut_short_raises(self):
        for answer in ({"results": []}, {"pageInfo": {"page": 1, "pages": 2}, "results": []},
                       {"pageInfo": {"page": 1, "pages": 1}, "results": []}):
            side = type("S", (), {"get": lambda self, path, **q: answer})()  # noqa: B023
            with self.assertRaises(RuntimeError, msg=answer):
                T.ls_seerr_watchlists(side)

    def test_requests_cut_short_raise(self):
        rows = [{"media": {"tmdbId": 1}, "type": "movie", "createdAt": "2026-01-01T00:00:00Z", "id": i}
                for i in range(100)]

        def seerr(second):
            return type("S", (), {"get": lambda self, path, **q: second if q["skip"] else {
                "pageInfo": {"results": 150}, "results": rows}})()
        for second in ({}, None, {"pageInfo": {"results": 150}}, {"pageInfo": {"results": 150}, "results": []}):
            with self.assertRaises(RuntimeError, msg=second):
                T.ls_seerr_index(seerr(second))

    def test_user_plays_hashed(self):
        rows = [{"user": "Ann", "friendly_name": "Annie", "user_id": 1, "media_type": "movie", "title": "Alpha",
                 "year": 2001, "date": NOW - 5 * DAY, "watched_status": 1},
                {"user": "Bo", "user_id": 2, "media_type": "movie", "title": "Alpha", "year": 2001,
                 "date": NOW - 3 * DAY, "watched_status": 0}]
        with mock.patch.object(T, "_tautulli_rows", lambda *a: iter([rows])):
            plays, people = T.ls_user_plays({}, 30, NOW)
        e = plays[T._watch_key("movie", "Alpha", 2001)]
        self.assertEqual(set(e["users"]), {T._ls_user_hash("ann"), T._ls_user_hash("annie")})   # Bo didn't finish
        self.assertEqual(len(people), 2)
        self.assertNotIn("Ann", json.dumps([list(x) for x in people]) + json.dumps(plays))


class WatchlistMemory(F.LsBase):
    """Seerr answers an unread plex.tv watchlist as an empty one: a list that held titles still counts for 30 days"""
    LISTS = {1: [[{"tmdbId": 101, "mediaType": "movie"}]], 2: [[{"tmdbId": 9501, "mediaType": "tv"}]]}

    def read(self, lists, at=NOW, **kw):
        self.cfg["seerr"] = {"url": "http://seerr.invalid", "api_key_env": "SEERR_API_KEY"}
        self.write_cfg()
        side = Readers.Side([{"id": 1}, {"id": 2}, {"id": 3}], lists, **kw)
        with mock.patch.object(T, "SideClient", lambda *a, **k: side):
            return T.ls_watchlists_known(self.model(), at)

    def test_a_list_that_turns_empty(self):
        wl, note = self.read(self.LISTS)
        self.assertIn(("movie", 101), wl)
        self.assertNotIn(("movie", 102), wl)
        self.assertIn("1 of 3 watchlist(s) are empty", note)
        wl, note = self.read({2: self.LISTS[2]}, NOW + DAY)
        self.assertIn(("movie", 101), wl)                            # user 1's list came back empty
        self.assertIn(("tv", 9501), wl)
        self.assertIn("1 watchlist(s) had titles before and came back empty", note)
        self.assertIn(("movie", 101), self.read({2: self.LISTS[2]}, NOW + 20 * DAY)[0])
        self.assertNotIn(("movie", 101), self.read({2: self.LISTS[2]}, NOW + 32 * DAY)[0])     # really empty

    def test_a_title_taken_off_a_list_that_is_read_leaves_at_once(self):
        self.read(self.LISTS)
        self.assertNotIn(("movie", 101), self.read({1: [[{"tmdbId": 7, "mediaType": "movie"}]], 2: self.LISTS[2]})[0])

    def test_a_title_seerr_counts_but_does_not_name(self):
        # Seerr 3.5 leaves a title out when plex.tv is too slow for it: the list is shorter, its total isn't
        one, two = {"tmdbId": 101, "mediaType": "movie"}, {"tmdbId": 7, "mediaType": "movie"}
        self.read({1: [[one, two]]})
        wl, note = self.read({1: [[two]]}, NOW + DAY, unnamed={1: 1})
        self.assertIn(("movie", 101), wl)
        self.assertIn("without some that Seerr still counts", note)
        self.assertNotIn(("movie", 101), self.read({1: [[two]]}, NOW + 32 * DAY, unnamed={1: 1})[0])
        self.assertNotIn(("movie", 8), self.read({1: [[two]]}, NOW + 33 * DAY, unnamed={1: 1})[0])
        # one that never had a TMDB id: nothing was lost, so nothing is in doubt
        self.assertNotIn("still counts", self.read({1: [[two]]}, NOW + 34 * DAY, unnamed={1: 1})[1])

    def test_the_state_names_no_title_and_no_user(self):
        self.read(self.LISTS)
        with open(os.path.join(self.cfg["state_dir"], T.LS_WATCHLIST_STATE)) as fh:
            d = json.load(fh)
        self.assertEqual(sorted(d), ["at", "titles", "users"])
        for k in list(d["users"]) + d["titles"]:
            self.assertRegex(k, r"^[0-9a-f]{16}\Z")

    def test_the_rule_and_the_page_use_it(self):
        self.read(self.LISTS)
        wl, note = self.read({}, NOW + DAY)
        it = F.movie(1, "Alpha", 101)
        self.assertEqual(T.ls_more_refusal("radarr", it, {"skip_watchlisted": True}, None, {"watchlist": wl}, NOW)[0],
                         "skip_watchlisted")
        ex = T.ls_compute_extra(self.model(), "radarr", None, "radarr", None, None, {},
                                {"skip_watchlisted": True, "keep_tags": []}, NOW)[1]
        self.assertEqual(ex["notes"], [])
        with mock.patch.object(T, "_leaving_soon_inputs", lambda *a: ({}, None)), \
                mock.patch.object(T, "ls_watchlists_known", lambda *a: (wl, note)):
            self.cfg["leaving_soon"]["libraries"]["radarr"]["skip_watchlisted"] = True
            self.write_cfg()
            more = T._ls_more_inputs(self.model(), T.leaving_soon_conf(self.model()), ["radarr"], NOW)
        self.assertEqual((more["watchlist"], more["watchlist_note"]), (wl, note))


class RequestDate(Judge):
    def test_a_request_with_no_date_keeps_the_title(self):
        rq = {("movie", 101): {"last": None, "by": set()}}
        self.assertEqual(self.judge("radarr", F.movie(1, "Alpha", 101), {"not_requested_within_days": 90}, seerr=rq)[1],
                         "requested in Seerr, date unknown")
        self.assertTrue(self.judge("radarr", F.movie(1, "Alpha", 101), seerr=rq)[0])


class Selection(unittest.TestCase):
    def test_order(self):
        rows = [{"title": "a", "sort": 3, "size": 10e9, "hours": 2}, {"title": "b", "sort": 1, "size": 30e9, "hours": 10},
                {"title": "c", "sort": 2, "size": 20e9, "hours": None}]
        o = lambda by: [r["title"] for r in sorted(rows, key=T.ls_order_key(by))]  # noqa: E731
        self.assertEqual(o("activity"), ["b", "c", "a"])
        self.assertEqual(o("size"), ["b", "c", "a"])
        self.assertEqual(o("gbh"), ["a", "b", "c"])            # 5 GB/h, 3 GB/h, then no runtime

    def pick(self, lib, free, cands, entries=None):
        c = {"cands": cands, "extra": {"free_space": free}}
        out, held = T.ls_free_target_pick(lib, c, entries or {}, [dict(v, key=k) for k, v in cands.items()
                                                               if k not in (entries or {})])
        return [r["key"] for r in out], held, c.get("notes", [])

    def test_free_target(self):
        cands = {"a": {"size": 100e9}, "b": {"size": 100e9}, "c": {"size": 100e9}}
        self.assertEqual(self.pick({}, None, cands)[:2], (["a", "b", "c"], 0))
        keys, held, notes = self.pick({"free_target_gb": 350}, (200e9, 1000e9), cands)
        self.assertEqual((keys, held), (["a", "b"], 1))
        keys, held, _ = self.pick({"free_target_percent": 40}, (200e9, 1000e9), cands, {"a": {"status": "in"}})
        self.assertEqual((keys, held), (["b"], 1))             # 200 free + a (in the collection) + b = 400 GB
        keys, held, notes = self.pick({"free_target_gb": 100}, (200e9, 1000e9), cands)
        self.assertEqual((keys, held), ([], 3))
        self.assertIn("reach the target", notes[0])
        keys, held, notes = self.pick({"free_target_gb": 100}, None, cands)
        self.assertEqual((keys, held), ([], 3))
        self.assertIn("unknown", notes[0])

    def test_warn_list(self):
        e = {"status": "in", "deadline": NOW + 5 * DAY}
        warns = T.ls_warn_list({"warn_days": [7, 3, 1]})
        es = {"k": e}
        self.assertEqual(len(T.ls_due_warnings(es, set(), warns, NOW, True)), 1)       # 7 d
        self.assertEqual(len(T.ls_due_warnings(es, set(), warns, NOW, True)), 0)       # said once
        self.assertEqual(len(T.ls_due_warnings(es, set(), warns, NOW + 3 * DAY, True)), 1)   # 3 d
        self.assertEqual(len(T.ls_due_warnings(es, set(), warns, NOW + 4.5 * DAY, True)), 1)  # 1 d
        old = {"k": {"status": "in", "deadline": NOW + 2 * DAY, "warned": True}}         # before the list
        self.assertEqual(len(T.ls_due_warnings(old, set(), warns, NOW, False)), 0)

    def test_the_free_target_counts_only_what_is_still_in(self):
        # a left the collection, so its 100 GB isn't coming: 200 free + b = 300 GB
        c = {"cands": {"a": {"size": 100e9}}, "extra": {"free_space": (200e9, 1000e9)}}
        out, held = T.ls_free_target_pick({"free_target_gb": 300}, c, {"a": {"status": "left"}},
                                          [{"key": "b", "size": 100e9}])
        self.assertEqual(([r["key"] for r in out], held), (["b"], 0))


class PromoteGate(unittest.TestCase):
    P = {"metadataItemId": "901", "promotedToRecommended": 1, "promotedToOwnHome": 0, "promotedToSharedHome": 0}

    def test_exact_shape(self):
        r = T.ls_plex_write_refusal
        self.assertEqual(r("POST", "/hubs/sections/1/manage", self.P, {"901"}), "")
        self.assertIn("not the Leaving Soon", r("POST", "/hubs/sections/1/manage", self.P, {"902"}))
        self.assertIn("only", r("POST", "/hubs/sections/1/manage", dict(self.P, title="x"), {"901"}))
        self.assertIn("0 or 1", r("POST", "/hubs/sections/1/manage", dict(self.P, promotedToOwnHome=2), {"901"}))
        self.assertFalse(any(m == "POST" and rx.match(p) for m, rx in T._LS_WRITES
                             for p in ("/hubs/sections/1/manage/x", "/hubs/sections/a/manage", "/hubs/promote")))
        self.assertFalse(any(m != "POST" and rx is T._LS_PROMOTE_PATH for m, rx in T._LS_WRITES))


class Run(L.Base):
    def setUp(self):
        super().setUp()
        self.hubs = []
        h = self.plex.handle

        def handle(method, path, q, token):
            if method == "POST" and path.startswith("/hubs/sections/"):
                self.hubs.append((path, dict(q)))
                return 200, {}
            return h(method, path, q, token)
        self.plex.handle = handle

    def test_promote_once_and_undo(self):
        self.cfg["leaving_soon"]["plex_promote"] = {"home": True, "recommended": True}
        self.write_cfg()
        rc, out = self.run_ls()
        self.assertIn("no 'Leaving Soon' collection yet", out)
        self.assertEqual(self.hubs, [])                       # a dry run sends nothing
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual([p for p, _ in self.hubs], ["/hubs/sections/1/manage", "/hubs/sections/2/manage"])
        self.assertEqual(self.hubs[0][1], {"metadataItemId": self.hubs[0][1]["metadataItemId"],
                                           "promotedToRecommended": "1", "promotedToOwnHome": "1",
                                           "promotedToSharedHome": "0"})
        self.assertEqual(self.plex.collections[self.hubs[0][1]["metadataItemId"]]["title"], "Leaving Soon")
        self.run_ls(apply=True)
        self.assertEqual(len(self.hubs), 2)                   # unchanged: not sent again
        j = sorted(f for f in os.listdir(os.path.join(self.cfg["state_dir"], "journals")) if f.startswith("leaving-soon-"))
        rc, out = self.run_ls(apply=True, undo=os.path.join(self.cfg["state_dir"], "journals", j[-1]))
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.hubs[-1][1]["promotedToOwnHome"], "0")
        self.assertEqual(self.hubs[-1][1]["promotedToRecommended"], "0")
        n = len(self.hubs)
        self.run_ls(apply=True)
        self.assertEqual(len(self.hubs), n)                   # an undo holds until plex_promote changes
        self.cfg["leaving_soon"]["plex_promote"] = {"home": True}
        self.write_cfg()
        self.run_ls(apply=True)
        self.assertEqual(len(self.hubs), n + 2)                # both libraries, pinned again
        self.no_arr_writes()

    def test_an_unclear_pin_is_looked_up_and_never_sent_blind(self):
        """1.1.8: Plex pins the collection, a proxy answers 504"""
        self.cfg["leaving_soon"]["plex_promote"] = {"home": True}
        self.write_cfg()
        send, pinned, shown = self.plex.handle, {}, {"on": False}

        def handle(method, path, q, token):
            if path.startswith("/hubs/sections/"):
                if method == "GET":
                    hub = pinned.get(path)
                    return (200, {"MediaContainer": {"size": len(hub or []), "Hub": hub or []}}) if shown["on"] else (404, {})
                send(method, path, q, token)
                if shown.get("lost"):
                    return 504, {}
                pinned[path] = [{"identifier": f"custom.collection.{path.split('/')[3]}.{q['metadataItemId']}",
                                 "promotedToRecommended": False, "promotedToOwnHome": True, "promotedToSharedHome": False}]
                return (200, {}) if shown.get("ok") else (504, {})
            return send(method, path, q, token)
        self.plex.handle = handle
        rc, out = self.run_ls(apply=True)
        self.assertIn("no clear answer to pinning", out)
        self.assertEqual(len(self.hubs), 2)
        rc, out = self.run_ls(apply=True)                     # Plex doesn't say: not sent again
        self.assertEqual((rc, len(self.hubs)), (0, 2), out)   # a note: it must not fail every run from now on
        self.assertIn("note: the last pin", out)
        self.assertIn("It is not sent again until leaving_soon.plex_promote changes", out)
        with open(os.path.join(self.cfg["state_dir"], T.LS_PROMOTE_STATE)) as fh:
            before = fh.read()
        self.cfg["leaving_soon"]["plex_promote"] = {}         # turned off meanwhile: a pin that may be there is taken off
        self.write_cfg()
        self.run_ls(apply=True)
        self.assertEqual([q["promotedToOwnHome"] for _, q in self.hubs], ["1", "1", "0", "0"])
        self.cfg["leaving_soon"]["plex_promote"] = {"home": True}      # and back to where it was
        self.write_cfg()
        with open(os.path.join(self.cfg["state_dir"], T.LS_PROMOTE_STATE), "w") as fh:
            fh.write(before)
        del self.hubs[2:]
        shown["on"] = True
        rc, out = self.run_ls(apply=True)                     # it says pinned: done
        self.assertEqual((rc, len(self.hubs)), (0, 2), out)
        self.assertIn("the last run's pin went through", out)
        self.assertNotIn("pinned", self.run_ls(apply=True)[1])
        # a changed setting whose pin was lost on the way: the next run sees that Plex doesn't have it, and sends it
        self.cfg["leaving_soon"]["plex_promote"] = {"recommended": True}
        self.write_cfg()
        shown["lost"] = True
        self.run_ls(apply=True)
        self.assertEqual(len(self.hubs), 4)
        shown.update(lost=False, ok=True)
        rc, out = self.run_ls(apply=True)
        self.assertEqual((rc, len(self.hubs)), (0, 6), out)
        shown.update(lost=True)                               # an undo with no clear answer says so
        j = sorted(f for f in os.listdir(os.path.join(self.cfg["state_dir"], "journals"))
                   if re.match(r"leaving-soon-2.*\.jsonl\Z", f))
        rc, out = self.run_ls(apply=True, undo=os.path.join(self.cfg["state_dir"], "journals", j[-1]))
        self.assertEqual(rc, 1, out)
        self.assertIn("unpinning 'Leaving Soon' in library 1", out)

    def test_efficient_first_deadline(self):
        self.cfg["leaving_soon"]["efficient_first"] = {"enabled": True, "second_grace_days": 20}
        self.write_cfg()
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:101"]
        self.assertEqual(e["deadline"] - e["entered"], 34 * DAY)
        self.assertEqual(e["shrink_at"] - e["entered"], 14 * DAY)
        self.assertIn("stage as Efficient after", out)
        self.no_arr_writes()

    def test_watchlist_through_the_run(self):
        self.cfg["leaving_soon"]["libraries"]["radarr"]["skip_watchlisted"] = True
        self.write_cfg()
        with mock.patch.object(T, "_ls_more_inputs", lambda *a: {"watchlist": {("movie", 101)}}):
            rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        ins = self.state()["instances"]["radarr"]["entries"]
        self.assertNotIn("tmdb:101", ins)
        self.assertIn("tmdb:102", ins)

    def test_title_explains_and_writes_nothing(self):
        rc, out = self.run_ls(title="alpha")
        self.assertEqual(rc, 0, out)
        self.assertIn("PICKED", out)
        self.assertIn("Nothing was written", out)
        rc, out = self.run_ls(title="Charlie")
        self.assertIn("STOP exclude_played_within_days", out)
        self.assertFalse(os.path.exists(os.path.join(self.cfg["state_dir"], T.LEAVING_SOON_STATE)))
        self.assertEqual(self.plex.writes, [])
        rc, out = self.run_ls(title="Zulu")
        self.assertEqual(rc, 1)


class Household(unittest.TestCase):
    def test_only_targets(self):
        self.addCleanup(os.environ.pop, "G4_HOOK", None)
        os.environ["G4_HOOK"] = "http://hook.invalid/x"
        sent = []

        class Svc:
            cfg = {"notify": {"targets": [{"type": "webhook", "url_env": "G4_HOOK"},
                                          {"type": "webhook", "url_env": "G4_HOOK", "only": ["leaving soon"]}]}}

            def _post_target(self, t, url, title, msg, level, key):
                sent.append(("hh" if t.get("only") else "all", key))
        S.Service._ntfy(Svc(), "T", "m", "high", "drift found")
        S.Service._ntfy(Svc(), "T", "m", "household", "leaving soon: new")
        S.Service._ntfy(Svc(), "T", "m", "low", "digest")
        self.assertEqual(sent, [("all", "drift found"), ("hh", "leaving soon: new"), ("all", "digest")])
        self.assertIsNone(S.target_only({}))
        self.assertEqual(S.target_only({"only": ["leaving soon", "drift"]}), ["leaving soon"])

    def test_report_rows_carry_the_shrink(self):
        rep = {"libraries": [{"instance": "radarr", "in": [{"title": "A", "deadline": NOW, "shrink": True,
                                                              "shrink_at": NOW - DAY, "variant": "Efficient"}]}],
               "efficient_first": {"enabled": True}}
        r = S.clean_ls_report(rep)
        row = r["libraries"][0]["in"][0]
        self.assertEqual((row["shrink"], row["variant"]), (True, "Efficient"))
        self.assertTrue(r["efficient_first"])
        self.assertIn("smaller copy", S.ls_shrink_cell(row))


if __name__ == "__main__":
    unittest.main()
