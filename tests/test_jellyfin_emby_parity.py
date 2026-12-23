"""Jellyfin and Emby with the same Leaving Soon as Plex: an owner with only Jellyfin (or only Emby) sets each library's
server, library and rules on the page, the collection is written through the same fixed-shape gates, the rules that
read labels, playlists, other collections and each user's plays read the server's own (tags, each user's playlists,
BoxSets, each user's played state), and the page says whose plays count. Also the address an arr's own download
client names, suggested on Settings → Integrations and the setup wizard's apps step. Fakes mirror the real APIs
(Jellyfin 10.10: /Items?userId=, /Playlists/{id}/Items; Emby 4.9: the same under /emby, /Users/{id}/Items).
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, io, json, os, sys, unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_media_servers as MS  # noqa: E402

DAY, NOW, UID, UID2 = MS.DAY, MS.NOW, MS.UID, MS.UID2


class FakeMSMore(MS.FakeMS):
    """FakeMS plus each user's playlists (Type Playlist, owned by one user, listed only in that user's view, members
    at /Playlists/{id}/Items?userId=) and an item's Tags, as Jellyfin and Emby answer them"""

    def playlist(self, n, name, uid, members):
        i = MS.hexid(n)
        self.items[i] = {"Id": i, "Name": name, "Type": "Playlist", "_owner": uid, "_members": list(members),
                         "_lib": None}
        return i

    def query(self, q, uid=None):
        d = super().query(q, uid)
        d["Items"] = [x for x in d["Items"] if x.get("Type") != "Playlist" or
                      self.items[x["Id"]].get("_owner") == uid]
        d["TotalRecordCount"] = len(d["Items"])
        return d

    def handle(self, method, path, q, headers, body):
        p = path[len("/emby"):] if self.kind == "emby" and path.startswith("/emby/") else path
        parts = p.strip("/").split("/")
        if method == "GET" and len(parts) == 3 and parts[0] == "Playlists" and parts[2] == "Items" and \
                self.authed(headers):
            self.requests.append(f"{method} {path}")
            pl = self.items.get(parts[1])
            uid = q.get("userId") or q.get("UserId")
            if pl is None or pl["Type"] != "Playlist" or pl["_owner"] != uid:
                return 404, {}
            rows = [self.public(self.items[i], uid) for i in pl["_members"]]
            start, lim = int(q.get("StartIndex", 0)), int(q.get("Limit", 10 ** 6))
            return 200, {"Items": rows[start:start + lim], "TotalRecordCount": len(rows)}
        return super().handle(method, path, q, headers, body)


class Readers(MS.Base):
    """the four new readers against the fake server"""

    def setUp(self):
        super().setUp()
        self.ms = FakeMSMore(self.KIND)
        self.srv.close()
        self.srv = MS.FakeMSServer(self.ms)
        self.cfg[self.KIND]["url"] = self.srv.url
        self.write_cfg()
        self.a = self.ms.movie(1, "Alpha", 101, NOW - 900 * DAY, year=1999)
        self.b = self.ms.movie(2, "Bravo", 102, NOW - 900 * DAY, year=2001)
        self.ms.items[self.a]["Tags"] = ["Kids", "x"]
        self.s = self.ms.series(3, "Show", 501)
        self.e = self.ms.episode(4, self.s, 1, 1, NOW - 900 * DAY)
        self.mc = T.MediaServerClient(self.KIND, self.cfg[self.KIND])
        self.mov = {"key": MS.LIB_M, "type": "movie", "title": "Movies"}
        self.tv = {"key": MS.LIB_T, "type": "show", "title": "Shows"}

    def test_tags_are_the_labels(self):
        self.assertEqual(T.ms_ls_tags(self.mc, self.mov, ["kids", "Nope"]), {"kids": {self.a}, "nope": set()})

    def test_playlists_of_every_user_an_episode_counts_for_its_series(self):
        self.ms.playlist(80, "Mine", UID, [self.b])
        self.ms.playlist(81, "Kid's", UID2, [self.e])
        self.assertEqual(T.ms_ls_playlists(self.mc), {self.b, self.s})
        self.assertEqual(self.ms.writes, [])

    def test_too_many_playlists_stop_the_read(self):
        for k in range(3):
            self.ms.playlist(90 + k, f"p{k}", UID, [self.b])
        with mock.patch.object(T, "LS_PLAYLISTS_MAX", 2), self.assertRaises(RuntimeError) as cm:
            T.ms_ls_playlists(self.mc)
        self.assertIn("not all read", str(cm.exception))

    def test_other_collections_leave_its_own_out(self):
        self.ms._n += 1
        own = MS.hexid(self.ms._n)
        self.ms.items[own] = {"Id": own, "Name": "Leaving Soon", "Type": "BoxSet", "_members": [self.b], "_lib": None}
        kid = MS.hexid(self.ms._n + 1)
        self.ms.items[kid] = {"Id": kid, "Name": "Kids", "Type": "BoxSet", "_members": [self.a], "_lib": None}
        self.assertEqual(T.ms_ls_other_collections(self.mc, True, "Leaving Soon"), {self.a: "Kids"})
        self.assertEqual(T.ms_ls_other_collections(self.mc, ["other"], "Leaving Soon"), {})

    def test_each_users_dated_plays_hashed(self):
        self.ms.play(self.a, NOW - 5 * DAY)
        self.ms.play(self.a, NOW - 50 * DAY, uid=UID2)
        self.ms.play(self.e, NOW - 3 * DAY, uid=UID2)
        self.ms.played[(UID, self.b)] = {"Played": True, "PlayCount": 1}        # no date: doesn't count
        self.ms.half(self.b, NOW - 2 * DAY, uid=UID2)                           # nor does one stopped halfway
        plays, people = T.ms_user_plays(self.mc, [self.mov, self.tv], 30, NOW)
        ka = T._watch_key("movie", "Alpha", 1999)
        # a user's last play counts whenever it was (the server keeps no log to cut at a window)
        self.assertEqual(set(plays[ka]["users"]), {T._ls_user_hash("owner"), T._ls_user_hash("kid")})
        self.assertIn(T._watch_key("show", "Show"), plays)
        self.assertNotIn(T._watch_key("movie", "Bravo", 2001), plays)
        self.assertEqual(sorted(people, key=sorted), sorted([frozenset({T._ls_user_hash("owner")}),
                                                             frozenset({T._ls_user_hash("kid")})], key=sorted))
        # "all users" are the ones who played anything in the window
        plays, people = T.ms_user_plays(self.mc, [self.mov], 10, NOW)
        self.assertEqual(people, [frozenset({T._ls_user_hash("owner")})])
        self.assertNotIn("owner", json.dumps({k: v for k, v in plays.items()}))


class EmbyReaders(Readers):
    KIND = "emby"


class OnlyOneServer(MS.LeavingSoonMS):
    """an owner with Jellyfin and no Plex: a library with no "server" uses Jellyfin, and the rules that read
    labels, playlists and each user's plays work there"""

    def setUp(self):
        super().setUp()
        self.ms.__class__ = FakeMSMore
        self.cfg.pop("plex")
        for lib in self.cfg["leaving_soon"]["libraries"].values():
            lib.pop("server", None)
        self.write_cfg()

    def test_default_server_is_the_only_one(self):
        m = self.model()
        conf = T.leaving_soon_conf(m)
        self.assertEqual(conf["default_server"], self.KIND)
        self.assertEqual({T.ls_server(conf, n) for n in conf["libraries"]}, {self.KIND})
        self.assertEqual(T.ls_default_server({"plex": {}, self.KIND: {}}), "plex")
        self.assertEqual(T.ls_default_server({"jellyfin": {}, "emby": {}}), "plex")     # several: each names its own
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.members(), {MS.hexid(11), MS.hexid(12), MS.hexid(51)})
        self.assertEqual(self.plex.writes, [])
        self.assertEqual(self.ms.unknown, [])

    def test_with_two_and_no_plex_the_library_must_name_one(self):
        other = "emby" if self.KIND == "jellyfin" else "jellyfin"
        self.cfg[other] = {"url": "http://127.0.0.1:9", "sections": ["Movies"]}
        self.write_cfg()
        with self.assertRaises(T.Abort) as cm:
            self.model()
        self.assertIn("name each library's server", str(cm.exception))

    def test_tags_playlists_and_per_user_rules(self):
        lib = self.cfg["leaving_soon"]["libraries"]["radarr"]
        lib.update(labels_not_in=["Kids"], skip_in_playlists=True, require_all_users_watched="all")
        self.cfg["leaving_soon"]["libraries"].pop("sonarr")
        self.cfg.pop("tautulli", None)
        self.write_cfg()
        self.assertEqual(T.ls_feature_conf_errors(self.cfg), [])           # no Tautulli needed here
        alpha = MS.hexid(11)
        # the server names it as the arr does (per-user plays are matched by title and year, as Tautulli's are)
        self.ms.items[alpha].update(Name="Alpha", ProductionYear=2001)
        # Alpha: watched by the kid 800 days ago; the owner (active: played Delta 20 days ago) never: not everyone
        self.ms.play(MS.hexid(14), NOW - 20 * DAY, uid=UID)
        rc, out = self.run_ls()
        self.assertEqual(rc, 0, out)
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual(rep["radarr"]["added"], [], out)
        # the owner watched it too (both users are active: the kid played Charlie 10 days ago): it may go in
        self.ms.play(alpha, NOW - 500 * DAY, uid=UID)
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual([x["title"] for x in rep["radarr"]["added"]], ["Alpha"], out)
        # tagged Kids in the server: kept out
        self.ms.items[alpha]["Tags"] = ["Kids"]
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual(rep["radarr"]["added"], [], out)
        # on someone's playlist: kept out
        self.ms.items[alpha]["Tags"] = []
        self.ms.playlist(70, "Later", UID2, [alpha])
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual(rep["radarr"]["added"], [], out)
        self.assertEqual(self.ms.writes, [])                                 # dry runs write nothing
        self.no_arr_writes()

    def test_promote_is_said_plex_only(self):
        self.cfg["leaving_soon"]["plex_promote"] = {"home": True}
        self.write_cfg()
        rc, out = self.run_ls(apply=True)
        self.assertIn("only Plex collections are promoted", out)
        self.assertFalse([w for w in self.ms.writes if "hubs" in w[1]])


class OnlyEmby(OnlyOneServer):
    KIND = "emby"


class SeerrJellyfinNames(unittest.TestCase):
    def test_requester_matches_the_jellyfin_user_name(self):
        rows = [{"type": "movie", "media": {"tmdbId": 5}, "createdAt": "2026-01-01T00:00:00.000Z",
                 "requestedBy": {"displayName": "Ann B", "jellyfinUsername": "annb"}}]
        with mock.patch.object(T, "_seerr_page", return_value=({"pageInfo": {"results": 1}}, rows)), \
                mock.patch.object(T, "_seerr_last_page", return_value=True):
            idx = T.ls_seerr_index(None)
        self.assertIn("annb", idx[("movie", 5)]["by"])


# ------------------------------------------------------------------------------------------------ the page
CFG = {"instances": {"radarr": {"app": "radarr", "url": "http://r:7878", "api_key_env": "RADARR_API_KEY"},
                     "sonarr": {"app": "sonarr", "url": "http://s:8989", "api_key_env": "SONARR_API_KEY"},
                     "radarr4k": {"app": "radarr", "mode": "protect", "url": "http://r4:7878",
                                  "api_key_env": "RADARR4K_API_KEY"}},
       "jellyfin": {"url": "http://jf:8096", "api_key_env": "JELLYFIN_API_KEY"}}


class LibrariesForm(unittest.TestCase):
    def cfg(self, **kw):
        c = copy.deepcopy(CFG)
        c.update(kw)
        return c

    def apply(self, f, cfg):
        m, what = S.config_mutation(dict(f, section="ls_libraries"), cfg)
        new = copy.deepcopy(cfg)
        m(new)
        return new, what

    def test_jellyfin_only_owner_sets_a_library(self):
        cfg = self.cfg()
        new, what = self.apply({"srv~radarr": "jellyfin", "sec~radarr": "Movies", "wm~radarr": "365",
                                "np~radarr": "", "sec~sonarr": ""}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"], {"radarr": {"section": "Movies", "server": "jellyfin",
                                                                       "watched_more_than_days": 365}})
        # written even when it is the default: the default moves when a media server is added or removed
        self.assertEqual(new["jellyfin"]["sections"], ["Movies"])                    # now one it may change
        self.assertIn("radarr → Jellyfin 'Movies'", what)
        self.assertIn("Jellyfin libraries this tool may change: + Movies", what)
        self.assertNotIn("enabled", new["leaving_soon"])                             # never a writer switch
        self.assertEqual(T.leaving_soon_conf_errors(dict(new, leaving_soon=dict(new["leaving_soon"], enabled=True))),
                         [])
        self.assertEqual(S.ls_needs_server(new), "")

    def test_a_second_server_is_a_choice_and_sections_dict_kept(self):
        cfg = self.cfg(emby={"url": "http://em:8096", "sections": {"Films": ["radarr"]}},
                       leaving_soon={"enabled": True, "libraries": {"sonarr": {"section": "Shows", "server": "jellyfin",
                                                                               "watched_more_than_days": 9,
                                                                               "keep_tags": ["keep"]}}})
        new, what = self.apply({"srv~radarr": "emby", "sec~radarr": "Films", "np~radarr": "200"}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"]["radarr"],
                         {"section": "Films", "server": "emby", "never_played_added_more_than_days": 200})
        self.assertEqual(new["emby"]["sections"], {"Films": ["radarr"]})                 # already there: unchanged
        self.assertNotIn("may change", what)
        self.assertTrue(new["leaving_soon"]["enabled"])                                  # untouched
        self.assertEqual(new["leaving_soon"]["libraries"]["sonarr"]["keep_tags"], ["keep"])

    def test_refusals(self):
        cfg = self.cfg(leaving_soon={"libraries": {"radarr": {"section": "Movies", "server": "jellyfin",
                                                              "watched_more_than_days": 9, "keep_tags": ["keep"]}}})
        for f, want in (({"sec~radarr": ""}, "the config file gives it more rules (keep_tags)"),
                        ({"sec~radarr": "Movies", "srv~radarr": "plex", "wm~radarr": "9"}, "pick a media server"),
                        ({"sec~radarr": "Movies", "srv~radarr": "jellyfin", "wm~radarr": "0"}, "from 1 to 3650"),
                        ({"sec~sonarr": "Shows", "srv~sonarr": "jellyfin"}, "give it a rule"),
                        ({"sec~radarr4k": "4K", "wm~radarr4k": "9"}, "no library in the form")):
            with self.assertRaises(ValueError) as cm:
                self.apply(f, cfg)
            self.assertIn(want, str(cm.exception), f)
        cfg["jellyfin"]["sections"] = ["movies"]                     # already listed (any case): nothing to add
        with self.assertRaises(ValueError) as cm:
            self.apply({"sec~radarr": "Movies", "srv~radarr": "jellyfin", "wm~radarr": "9"}, cfg)
        self.assertIn("Nothing to save", str(cm.exception))
        with self.assertRaises(ValueError) as cm:
            self.apply({"sec~radarr": "Movies", "wm~radarr": "9"}, {"instances": CFG["instances"]})
        self.assertIn("add Plex, Jellyfin or Emby", str(cm.exception))

    def test_blank_takes_a_plain_library_out(self):
        cfg = self.cfg(jellyfin=dict(CFG["jellyfin"], sections=["Movies"]),
                       leaving_soon={"libraries": {"radarr": {"section": "Movies", "watched_more_than_days": 9}}})
        new, what = self.apply({"sec~radarr": ""}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"], {})
        self.assertEqual(new["jellyfin"]["sections"], ["Movies"])                        # never taken away here
        self.assertIn("radarr: out of Leaving Soon", what)

    def test_an_unchanged_odd_value_never_blocks_the_other_rows(self):
        cfg = self.cfg(leaving_soon={"libraries": {"radarr": {"section": "Movies", "server": "jellyfin",
                                                              "watched_more_than_days": 30.5,
                                                              "never_played_added_more_than_days": 4000}}})
        self.assertEqual(T.leaving_soon_conf_errors(cfg), [])                       # the model accepts both
        new, what = self.apply({"sec~radarr": "Movies", "srv~radarr": "jellyfin", "wm~radarr": "30.5",
                                "np~radarr": "4000", "sec~sonarr": "Shows", "srv~sonarr": "jellyfin",
                                "wm~sonarr": "90"}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"]["radarr"]["watched_more_than_days"], 30.5)
        self.assertEqual(new["leaving_soon"]["libraries"]["radarr"]["never_played_added_more_than_days"], 4000)
        self.assertEqual(new["leaving_soon"]["libraries"]["sonarr"]["watched_more_than_days"], 90)
        with self.assertRaises(ValueError) as cm:                                    # a changed one is still checked
            self.apply({"sec~radarr": "Movies", "srv~radarr": "jellyfin", "wm~radarr": "31.5"}, cfg)
        self.assertIn("from 1 to 3650", str(cm.exception))
        html = S.ls_libraries_html({"blocks": {"jellyfin": cfg["jellyfin"]}, "ls_libs": S.ls_library_rows(cfg)})
        self.assertIn("name='wm~radarr' step=any value='30.5'", html)               # the browser sends it back
        self.assertIn("name='np~radarr' step=any value='4000'", html)
        self.assertIn("name='wm~sonarr' min=1 max=3650", html)

    def test_lock_paths_and_tab(self):
        form = "<form method=post action='/settings/config'><input type=hidden name=section value=ls_libraries>"
        self.assertIn("leaving_soon.libraries", S.form_config_paths(form))
        self.assertIn("jellyfin.sections", S.form_config_paths(form))
        self.assertEqual(S.SETTINGS_SECTION_TAB["ls_libraries"], "rules")

    def test_card_shows_rows_with_the_only_server_as_default(self):
        cfg = self.cfg()
        v = {"blocks": {"jellyfin": cfg["jellyfin"]}, "ls_libs": S.ls_library_rows(cfg),
             "ms_sections": {"jellyfin": [("Movies", "movie"), ("Shows", "show"), ("Kids Films", "movie")]}}
        html = S.ls_libraries_html(v)
        self.assertIn("name='srv~radarr'", html)
        self.assertIn("Jellyfin (default)", html)
        self.assertNotIn("radarr4k", html)                                           # read only: never offered
        self.assertIn("<option value='Kids Films' label='Jellyfin'>", html)
        self.assertNotIn("<option value='Shows' label='Jellyfin'><option value='Kids", html)
        self.assertIn("Save libraries…", html)
        self.assertIn("Add Plex, Jellyfin or Emby", S.ls_libraries_html({"blocks": {}, "ls_libs": []}))
        rules = S.render_integration_forms(dict(v, rules_on={"leaving_soon": False}), rules=True)
        self.assertIn("id=ls-libraries", rules)
        assert_scripts_ok(self, rules)

    def test_known_sections_from_the_checks(self):
        import tempfile, shutil
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "plex-check.json"), "w") as fh:
            json.dump({"sections": [{"key": "1", "title": "Movies", "type": "movie"}, {"title": "Music",
                                                                                       "type": "artist"}]}, fh)
        with open(os.path.join(d, T.MS_CHECK_REPORT), "w") as fh:
            json.dump({"servers": {"emby": {"sections": [{"title": "TV", "type": "show"}]},
                                   "jellyfin": {"error": "down"}}}, fh)
        self.assertEqual(S.media_known_sections(d), {"plex": [("Movies", "movie")], "emby": [("TV", "show")]})
        self.assertEqual(S.media_known_sections(None), {})


class SectionsField(unittest.TestCase):
    def test_libraries_it_may_change_on_the_card(self):
        cfg = {"jellyfin": {"url": "http://jf:8096", "api_key_env": "JELLYFIN_API_KEY"}}
        m, what = S.integration_mutation({"block": "jellyfin", "sections": "Movies\nKids, Films",
                                          "sections~0": "Shows"}, cfg)
        new = copy.deepcopy(cfg)
        m(new)
        self.assertEqual(new["jellyfin"]["sections"], ["Movies", "Kids, Films", "Shows"])   # a comma stays in a name
        html = S._integration_card("jellyfin", new["jellyfin"], None, None,
                                   known={"jellyfin": [("Movies", "movie"), ("Anime", "show")]})
        self.assertIn("Libraries the date fix may change", html)
        # 1.0.5: every library the server listed is a tick box, the chosen ones ticked; names it can't list are typed
        self.assertIn("name='sections~0' value='Movies' checked>", html)
        self.assertIn("name='sections~1' value='Anime'>", html)
        self.assertIn("Kids, Films\nShows</textarea>", html)
        # the {name: [libraries]} form is the config file's: no field that would flatten it
        html = S._integration_card("emby", {"url": "http://e:8096", "sections": {"TV": ["sonarr"]}}, None, None)
        self.assertNotIn("<textarea name=sections", html)
        self.assertNotIn("<textarea name='sections'", html)
        self.assertIn("Set per library in the config file", html)


class LeavingSoonPage(unittest.TestCase):
    def test_jellyfin_only_page(self):
        cfg = {"jellyfin": {"url": "http://jf"}, "instances": {"radarr": {"app": "radarr"}},
               "leaving_soon": {"libraries": {"radarr": {"section": "Movies", "watched_more_than_days": 9}},
                                "plex_promote": {"home": True}}}
        svc = SimpleNamespace(cfg=cfg)
        d = {"grace_days": 14, "needs_server": S.ls_needs_server(cfg), "ms_kinds": S.ls_ms_kinds(cfg),
             "servers": sorted(set(S.ls_lib_servers(cfg).values())), "promote_plex_only": True}
        self.assertEqual(svc.cfg, cfg)
        html = S.render_leaving_soon(d)
        self.assertIn("in <b>", html.replace("Leaving Soon</b> in Jellyfin", "in <b>"))
        self.assertIn("Leaving Soon</b> in Jellyfin for", html)
        self.assertIn("In Jellyfin, every user&#x27;s own played state counts", html)
        self.assertIn("Pinning the collection to Home (plex_promote) is Plex only", html)
        self.assertNotIn("needs Plex", html)
        self.assertNotIn("Without Tautulli", html)
        self.assertFalse(S.ls_plex_owner_plays_only(cfg))

    def test_job_error_links_the_right_card(self):
        self.assertEqual(S.job_error_app("leaving-soon", "Jellyfin /Items: HTTP 401"), "jellyfin")
        self.assertEqual(S.job_error_app("leaving-soon", "Emby /Users: HTTP 500"), "emby")
        self.assertEqual(S.job_error_app("leaving-soon", "Plex: HTTP 401"), "plex")
        self.assertEqual(S.job_error_app("queue-clean", "Jellyfin"), "qbit")


# ------------------------------------------------------------------------------------------------ suggested addresses
SECRET = "qb-pass-in-the-arr-0f9e"


def dc(impl, host, port, ssl=False):
    return {"implementation": impl, "name": impl, "fields": [
        {"name": "host", "value": host}, {"name": "port", "value": port}, {"name": "useSsl", "value": ssl},
        {"name": "urlBase", "value": ""}, {"name": "username", "value": "admin"},
        {"name": "password", "value": SECRET}, {"name": "category", "value": "radarr"}]}


QB_OK = (200, {}, "v5.0.4")


class Suggest(unittest.TestCase):
    def model(self, method="local", host="10.0.0.2", url="http://10.0.0.2:7878"):
        con = {"method": method, "host": host} if host else {"method": method}
        return SimpleNamespace(c={"connection": con, "instances": {
            "radarr": {"app": "radarr", "url": url, "api_key_env": "RADARR_API_KEY"}}})

    def cands(self, m, rows):
        return T.detect_arr_candidates(m, read=lambda n, p: rows if p == "/downloadclient" else [])

    def test_container_name_tried_both_ways_and_never_a_login(self):
        c = self.cands(self.model(), [dc("QBittorrent", "qbittorrent", 8080)])
        self.assertEqual([(b, u) for b, u, *_ in c], [("qbit", "http://10.0.0.2:8080"), ("qbit", "http://qbittorrent:8080")])
        self.assertEqual(c[0][3], {"src": "downloadclient", "arr_says": "http://qbittorrent:8080"})
        self.assertNotIn(SECRET, json.dumps(c))
        self.assertNotIn("admin", json.dumps(c))

    def test_only_the_translated_one_answers(self):
        m = self.model()
        c = self.cands(m, [dc("QBittorrent", "qbittorrent", 8080)])
        get = lambda u: QB_OK if u == "http://10.0.0.2:8080/api/v2/app/version" else (_ for _ in ()).throw(OSError())  # noqa: E731
        with mock.patch.dict(T.DETECT_PROBES, {"qbit": [("/api/v2/app/version", lambda s, h, b: (s == 200, b))]}):
            rows = {r["block"]: r for r in T.detect_apps(m, folders=[], get=get, candidates=c)}
        x = rows["qbit"]["found"][0]
        self.assertEqual(x["address"], "http://10.0.0.2:8080")
        self.assertEqual(x["arr_says"], "http://qbittorrent:8080")
        self.assertEqual(x["src"], "downloadclient")
        html = S.suggested_html(x)
        self.assertIn("Suggested from Radarr's download client", html)
        self.assertIn("Radarr names it <code>http://qbittorrent:8080</code>, which doesn't answer from here", html)

    def test_both_answer_the_arrs_own_address_is_shown(self):
        m = self.model()

        def get(u):
            if u in ("http://10.0.0.2:8080/api/v2/app/version", "http://qbittorrent:8080/api/v2/app/version"):
                return QB_OK
            raise OSError("refused")
        c = self.cands(m, [dc("QBittorrent", "qbittorrent", 8080)])
        with mock.patch.dict(T.DETECT_PROBES, {"qbit": [("/api/v2/app/version", lambda s, h, b: (s == 200, b))]}):
            rows = {r["block"]: r for r in T.detect_apps(m, folders=[], get=get, candidates=c)}
        found = rows["qbit"]["found"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["address"], "http://qbittorrent:8080")
        self.assertEqual(found[0]["also"], "http://10.0.0.2:8080")
        self.assertNotIn("doesn't answer", S.suggested_html(found[0]))

    def test_static_translates_through_the_arrs_own_host(self):
        m = self.model(method="static", host=None, url="http://192.168.1.10:7878")
        c = self.cands(m, [dc("QBittorrent", "localhost", 8080), dc("Transmission", "10.0.0.9", 9091)])
        self.assertEqual([u for _b, u, *_ in c], ["http://192.168.1.10:8080", "http://localhost:8080",
                                                  "http://10.0.0.9:9091"])
        # the arr itself named by a container name: nothing to translate through, the address as named only
        m = self.model(method="static", host=None, url="http://radarr:7878")
        self.assertEqual([u for _b, u, *_ in self.cands(m, [dc("QBittorrent", "qbittorrent", 8080)])],
                         ["http://qbittorrent:8080"])

    def test_static_command_asks_only_what_the_arrs_name(self):
        m = SimpleNamespace(c={"connection": {"method": "static"}, "instances": {"radarr": {"app": "radarr"}}})
        seen = {}

        def fake(model, folders=None, **kw):
            seen["folders"] = folders
            return [{"block": "qbit", "found": [{"address": "http://q:8080", "via": "radarr"}]},
                    {"block": "sab", "found": []}]
        buf = io.StringIO()
        with mock.patch.object(T, "detect_apps", side_effect=fake), redirect_stdout(buf):
            T.cmd_detect_apps(m, None)
        out = json.loads(buf.getvalue())
        self.assertFalse(out["available"])
        self.assertTrue(out["suggest_only"])
        self.assertEqual(seen["folders"], [])
        self.assertEqual([a["block"] for a in out["apps"]], ["qbit"])

    def test_static_reads_each_arr_whose_key_is_set(self):
        m = SimpleNamespace(c={"connection": {"method": "static"}, "instances": {
            "radarr": {"app": "radarr", "url": "http://10.0.0.5:7878", "api_key_env": "RADARR_API_KEY"},
            "sonarr": {"app": "sonarr", "url": "http://10.0.0.5:8989", "api_key_env": "SONARR_API_KEY"}}})
        got = []

        class C:
            def __init__(self, url, key, *a, **k):
                got.append((url, key))

            def get(self, path):
                return [dc("QBittorrent", "qbit", 8080)] if path == "/downloadclient" else []
        with mock.patch.dict(os.environ, {"RADARR_API_KEY": "k1"}, clear=False), \
                mock.patch.object(T, "Client", C), mock.patch.object(T, "discover",
                                                                     side_effect=AssertionError("discover")):
            os.environ.pop("SONARR_API_KEY", None)
            c = T.detect_arr_candidates(m)
        self.assertEqual(set(got), {("http://10.0.0.5:7878/api/v3", "k1")})     # sonarr's key isn't set: not read
        self.assertEqual([u for _b, u, *_ in c], ["http://10.0.0.5:8080", "http://qbit:8080"])

    def test_card_and_wizard_label_it(self):
        row = {"block": "qbit", "found": [{"address": "http://10.0.0.2:8080", "version": "v5.0.4", "via": "radarr",
                                           "src": "downloadclient", "arr_says": "http://qbittorrent:8080"}]}
        card = S._integration_card("qbit", None, row, None)
        self.assertIn("Suggested from Radarr's download client", card)
        self.assertIn("Use this address", card)
        cfg = {"connection": {"method": "static"}, "instances": {"radarr": {"app": "radarr", "url": "http://r:7878"}}}
        cell = S.wiz_app_cell("qbit", row, None, cfg, {"draft": {}}, False, {"apps": [row]})
        self.assertIn("Use http://10.0.0.2:8080", cell)
        self.assertIn("Suggested from Radarr's download client", cell)
        # static: an address found only by a port probe isn't offered (nothing was looked around)
        plain = {"block": "qbit", "found": [{"address": "http://10.0.0.2:8080", "version": "v5"}]}
        self.assertNotIn("Use http://10.0.0.2:8080", S.wiz_app_cell("qbit", plain, None, cfg, {"draft": {}}, False,
                                                                    {"apps": [plain]}))

    def test_static_settings_bar_offers_the_suggestion(self):
        bar = S.render_detect_bar({"static": True})
        self.assertIn("Suggest from Radarr and Sonarr", bar)
        self.assertIn("detect=1", bar)
        bar = S.render_detect_bar({"static": True, "detected": {"at": "2026-12-12T10:00:00", "apps": [
            {"block": "qbit", "found": [{"address": "http://q:8080"}]}]}})
        self.assertIn("1 suggestion", bar)
        self.assertIn("detect=fresh", bar)


class MediaServerChangesNeverMoveLibraries(unittest.TestCase):
    """adding or removing Plex, Jellyfin or Emby on Integrations: a Leaving Soon library with no "server" of its own
    gets the server it uses now written by the same save, and the confirm words name it"""

    def base(self, **kw):
        c = copy.deepcopy(CFG)
        c["jellyfin"]["sections"] = ["Movies"]
        c["leaving_soon"] = {"enabled": True, "libraries": {"radarr": {"section": "Movies",
                                                                       "watched_more_than_days": 9}}}
        c.update(kw)
        return c

    def run_(self, f, cfg):
        m, what = S.config_mutation(f, cfg)
        new = copy.deepcopy(cfg)
        m(new)
        return new, what

    def test_adding_plex_keeps_a_jellyfin_library_on_jellyfin(self):
        cfg = self.base()
        new, what = self.run_({"section": "integration", "block": "plex", "url": "http://plex:32400"}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"]["radarr"]["server"], "jellyfin")
        self.assertIn("Leaving Soon: radarr stays on Jellyfin", what)
        self.assertEqual(T.leaving_soon_conf_errors(new), [])

    def test_emby_can_be_added_beside_jellyfin_with_leaving_soon_on(self):
        cfg = self.base()
        # before: the default would flip to Plex and the model check refused the save
        new, what = self.run_({"section": "integration", "block": "emby", "url": "http://emby:8096"}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"]["radarr"]["server"], "jellyfin")
        self.assertEqual(T.leaving_soon_conf_errors(new), [])
        self.assertIn("radarr stays on Jellyfin", what)

    def test_removing_plex_names_the_libraries_that_stop_and_never_moves_one(self):
        cfg = self.base(plex={"url": "http://plex:32400", "sections": ["Movies"]})
        cfg["leaving_soon"]["enabled"] = False
        cfg["leaving_soon"]["libraries"]["sonarr"] = {"section": "Shows", "server": "jellyfin",
                                                      "watched_more_than_days": 9}
        new, what = self.run_({"section": "integration_remove", "block": "plex"}, cfg)
        self.assertEqual(new["leaving_soon"]["libraries"]["radarr"]["server"], "plex")     # not moved to Jellyfin
        self.assertIn("Leaving Soon libraries on Plex stop: radarr", what)
        self.assertNotIn("sonarr", what)
        self.assertNotIn("stays on", what)

    def test_a_save_that_moves_nothing_says_nothing(self):
        cfg = self.base()
        cfg["leaving_soon"]["libraries"]["radarr"]["server"] = "jellyfin"
        new, what = self.run_({"section": "integration", "block": "plex", "url": "http://plex:32400"}, cfg)
        self.assertNotIn("Leaving Soon", what)
        _, what = self.run_({"section": "integration", "block": "seerr", "url": "http://s:5055"}, cfg)
        self.assertNotIn("Leaving Soon", what)

    def test_holds_follow_the_server_as_it_resolves(self):
        lib = {"section": "Movies", "watched_more_than_days": 9}
        conf = {"libraries": {"radarr": lib}, "collection": "Leaving Soon", "default_server": "plex"}
        old = T.leaving_soon_rules_hash(conf, "radarr")
        self.assertEqual(T.leaving_soon_rules_hash(dict(conf, libraries={"radarr": dict(lib, server="plex")}),
                                                   "radarr"), old)          # writing the server down: no change
        jf = dict(conf, default_server="jellyfin")
        self.assertNotEqual(T.leaving_soon_rules_hash(jf, "radarr"), old)   # moved to another server: afresh
        self.assertEqual(T.leaving_soon_rules_hash(dict(jf, libraries={"radarr": dict(lib, server="jellyfin")}),
                                                   "radarr"), T.leaving_soon_rules_hash(jf, "radarr"))


if __name__ == "__main__":
    unittest.main()
