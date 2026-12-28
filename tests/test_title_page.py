"""The /title page (arrtool title-info, a read-only subprocess), title links across the pages, the Tier
ladder, the Profiles view and its staging forms (pending instances.json, refused on protect, the model check), bulk
staging into the pending overlay.json, and the To fix review card. Offline: fake arrs, a fake runner.
Run: python3 -m unittest discover -s tests -v"""
import gzip, json, os, re, subprocess, sys, time, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_ui as U  # noqa: E402

TITLE = {"instance": "radarr", "app": "radarr", "id": 5, "title": "Heat <1995>", "year": 1995, "monitored": True,
         "status": "released", "path": "/movies/Heat (1995)", "size": 9.0e9, "slug": "heat-1995", "tmdbId": 949,
         "tvdbId": None, "imdbId": "tt0113277", "profile": "1080p · Efficient", "variant": "Efficient",
         "cutoff": "Bluray-1080p", "upgrades": True, "mode": "tiered", "protected": False, "seasons": [],
         "files": [{"id": 77, "name": "Heat.1995.1080p.BluRay.x264-GRP.mkv", "relative": "Heat.1995.1080p.BluRay.x264-GRP.mkv",
                    "path": "/movies/Heat (1995)/Heat.1995.1080p.BluRay.x264-GRP.mkv", "scene": "", "season": None,
                    "size": 9.0e9, "quality": "Bluray-1080p", "resolution": "1920x800", "codec": "x264",
                    "video": "x264", "hdr": "", "audio": "DTS 5.1", "audio_langs": ["English"], "subs": ["English"],
                    "group": "GRP", "score": 1800, "formats": ["x264 Tier 1"]}],
         "files_total": 1, "history": [{"date": "2026-12-01T10:00:00Z", "event": "grabbed",
                                        "release": "Heat.1995.1080p.BluRay.x264-GRP", "quality": "Bluray-1080p",
                                        "score": 1800}]}
SERIES = dict(TITLE, instance="sonarr", app="sonarr", id=42, title="Bluey", year=2018, slug="bluey", tmdbId=None,
              tvdbId=353546, profile="1080p", variant="Standard",
              seasons=[{"season": 1, "monitored": True, "files": 2, "episodes": 52, "size": 2e9},
                       {"season": 2, "monitored": False, "files": 0, "episodes": 52, "size": 0}],
              files=[dict(TITLE["files"][0], id=81, name="Bluey.S01E01.x265-Prof.mkv", season=1, codec="x265"),
                     dict(TITLE["files"][0], id=82, name="Bluey.S01E02.x265-Prof.mkv", season=1, codec="x265")],
              files_total=2)
WHY_ONE = {"query": "", "season": None, "errors": [], "unreachable": [], "titles": [
    {"instance": "radarr", "app": "radarr", "id": 5, "title": "Heat <1995>", "year": 1995, "monitored": True,
     "notes": [], "targets": [], "verdict": "not a sweep target: nothing to <upgrade>"}]}


def snap(state_dir, by_instance):
    os.makedirs(state_dir, exist_ok=True)
    with gzip.open(os.path.join(state_dir, "snapshot-files.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump({"at": "2026-12-06T04:00:00", "instances": {n: {"files": f} for n, f in by_instance.items()}}, fh)


# ------------------------------------------------------------------------------------------- arrtool title-info
class TitleInfo(I.Integration):
    def setUp(self):
        super().setUp()
        self.radarr.history = [{"movieId": 1, "date": "2026-12-01", "eventType": "grabbed",
                                "sourceTitle": "Fast.Five.2011.1080p.BluRay.x265-Prof"},
                               {"movieId": 2, "date": "2026-12-02", "eventType": "grabbed", "sourceTitle": "other"}]
        self.sonarr.history = []

    def run_json(self, **kw):
        rc, out = self.run_cmd(T.cmd_title_info, **kw)
        self.assertEqual(rc, 0, out)
        return json.loads(out.strip().splitlines()[-1])

    def test_a_grab_says_how_it_arrived_and_copies_nothing_else(self):
        """1.1.10: the arr's grab record holds the download address, which can carry a passkey"""
        key = "made0up0passkey0f00d"
        self.radarr.history = [{"movieId": 1, "date": "2026-12-01", "eventType": "grabbed", "sourceTitle": "A.2020.1080p-X",
                                "downloadId": key, "data": {
                                    "releaseSource": "InteractiveSearch", "indexer": "Indexer A", "guid": f"https://x/{key}",
                                    "downloadUrl": f"https://x/dl?passkey={key}", "nzbInfoUrl": f"https://x/{key}",
                                    "publishedDate": key, "downloadClientName": key}},
                               {"movieId": 1, "date": "2026-11-30", "eventType": "grabbed", "sourceTitle": "B.2020.1080p-X",
                                "data": {"releaseSource": "SomethingNew", "indexer": f"https://x/{key}"}},
                               {"movieId": 1, "date": "2026-11-29", "eventType": "downloadFolderImported",
                                "sourceTitle": "B.2020.1080p-X", "data": {"indexer": "Indexer A"}}]
        d = self.run_json(instance="radarr", item=1, why_not=False)
        self.assertNotIn(key, json.dumps(d))
        self.assertEqual([(h.get("source"), h.get("indexer")) for h in d["history"]],
                         [("InteractiveSearch", "Indexer A"), ("SomethingNew", None), (None, None)])
        rows = [S.title_history_row(h, "radarr") for h in d["history"]]
        self.assertIn("Picked by hand, Indexer A", rows[0])
        self.assertNotIn("SomethingNew", rows[1])
        self.assertIn("&lt;b&gt;", S.title_history_row({"event": "grabbed", "indexer": "<b>"}, "radarr"))

    def test_movie_profile_files_history_and_no_write(self):
        before = list(self.radarr.writes)
        d = self.run_json(instance="radarr", item=1, why_not=False)
        self.assertEqual((d["instance"], d["id"], d["title"], d["year"]), ("radarr", 1, "Fast Five", 2011))
        self.assertEqual(d["files"][0]["codec"], "x264")
        self.assertEqual(d["files"][0]["id"], 11)
        self.assertEqual([h["release"] for h in d["history"]], ["Fast.Five.2011.1080p.BluRay.x265-Prof"])
        self.assertNotIn("why_not", d)
        self.assertEqual(self.radarr.writes, before)

    def test_series_seasons_and_why_not_for_exactly_this_title(self):
        d = self.run_json(instance="sonarr", item=1, why_not=True)
        self.assertEqual([s["season"] for s in d["seasons"]], [0, 1])
        self.assertEqual({f["season"] for f in d["files"]}, {1})
        self.assertEqual([t["id"] for t in d["why_not"]["titles"]], [1])
        self.assertEqual(d["why_not"]["titles"][0]["instance"], "sonarr")

    def test_refusals(self):
        for kw in ({"instance": "nope", "item": 1}, {"instance": "radarr", "item": 0},
                   {"instance": "radarr", "item": 999}):
            with self.assertRaises(T.Abort, msg=kw):
                self.run_cmd(T.cmd_title_info, why_not=False, **kw)

    def test_it_never_writes(self):
        seen = {}
        real = T.title_info

        def spy(model, n, cli, app, item, why=False, ver=None):
            seen["block"] = getattr(cli, "write_block", None)
            return real(model, n, cli, app, item, why, ver)
        T.title_info = spy
        try:
            self.run_json(instance="radarr", item=2, why_not=False)
        finally:
            T.title_info = real
        self.assertTrue(seen["block"])
        c = T.Client("http://x/api/v3", "k", "radarr", "radarr", False, retry_waits=[])
        c.write_block = "title-info only reads"
        with self.assertRaises(T.Abort):
            c.post("/command", {"name": "MoviesSearch", "movieIds": [1]})

    def test_parser_knows_it(self):
        with self.assertRaises(SystemExit):
            T.main(["title-info", "--instance", "radarr"])            # --item is required


class ProfilesView(unittest.TestCase):
    def test_quality_delay_and_release_profiles(self):
        arr = T.MemArr("sonarr", [], [{"id": 1, "name": "1080p · Keep", "upgradeAllowed": False, "cutoff": 1001,
                                        "minFormatScore": 0, "cutoffFormatScore": 5000, "minUpgradeFormatScore": 100,
                                        "items": [{"quality": {"id": 3, "name": "WEBDL-1080p"}, "allowed": False},
                                                  {"id": 1001, "name": "WEB 1080p", "allowed": True, "items": [
                                                      {"quality": {"id": 3, "name": "WEBDL-1080p"}},
                                                      {"quality": {"id": 15, "name": "WEBRip-1080p"}}]},
                                                  {"quality": {"id": 7, "name": "Bluray-1080p"}, "allowed": True}]}],
                       [], version="4.0.20")
        arr.tag = [{"id": 4, "label": "anime"}]
        arr.delayprofile = [{"id": 1, "order": 1, "tags": [], "enableUsenet": True, "enableTorrent": True,
                             "preferredProtocol": "usenet", "usenetDelay": 0, "torrentDelay": 60,
                             "bypassIfHighestQuality": True, "bypassIfAboveCustomFormatScore": False,
                             "minimumCustomFormatScore": 0},
                            {"id": 2, "order": 2, "tags": [4], "preferredProtocol": "torrent", "usenetDelay": 5,
                             "torrentDelay": 0}]
        arr.releaseprofile = [{"id": 9, "name": "No upscales", "enabled": True, "required": [],
                               "ignored": ["/upscaled/i"], "indexerId": 0, "tags": [4]}]
        v = T.profiles_view("sonarr", arr)
        q = v["quality"][0]
        self.assertEqual((q["name"], q["cutoff"], q["upgrades"]), ("1080p · Keep", "WEB 1080p", False))
        self.assertEqual(q["allowed"], [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]])
        self.assertEqual(v["delay"][1]["tags"], ["anime"])
        self.assertEqual(v["delay"][0]["torrent_delay"], 60)
        self.assertEqual(v["release"][0]["ignored"], ["/upscaled/i"])
        self.assertEqual(T.profiles_view("radarr", arr)["release"], [])          # Radarr has none


# ------------------------------------------------------------------------------------------- the service side
class Base(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"drift": {"enabled": False}, "verify": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False}})
        self.svc.svc["exec_prefix"] = ""
        self.sd = self.svc.state_dir
        self.ran = []

    def fake(self, out=None, rc=0, err=""):
        def run(args):
            self.ran.append(args)
            res = out(args) if callable(out) else out
            return subprocess.CompletedProcess(args, rc, (json.dumps(res) + "\n") if res is not None else "", err)
        self.svc.explain_runner = run


class TitleLeavingSoon(Base):
    def test_a_preview_puts_no_title_in_leaving_soon(self):
        """1.2.0: a run while Leaving Soon is off lists who would enter; the title's page must not say it is in"""
        rep = {"at": "2026-12-25T02:45:00", "mode": "dry run", "preview": True, "libraries": [
            {"instance": "radarr", "section": "Movies", "added": [{"title": "Alpha", "year": 2001, "id": 5}]}]}
        for preview, want in ((True, 0), (False, 1)):
            with open(os.path.join(self.sd, T.LEAVING_SOON_REPORT), "w") as fh:
                json.dump(dict(rep, preview=preview), fh)
            self.assertEqual(len(self.svc.title_context("radarr", 5, "Alpha", 2001, "radarr")["leaving"]), want)


class TitleService(Base):
    def test_validation_before_any_subprocess(self):
        self.fake(TITLE)
        for lib, item in (("nope", "5"), ("radarr", "0"), ("radarr", "-1"), ("radarr", "5;rm"), ("radarr", "abc"),
                          ("radarr", "1234567890"), ("radarr", ""), ("radarr", "05"), (None, "5"), ("radarr", " 5")):
            with self.assertRaises(ValueError, msg=(lib, item)):
                self.svc.title_info(lib, item)
        self.assertEqual(self.ran, [])

    def test_runs_title_info_and_checks_the_answer(self):
        self.fake(TITLE)
        self.assertEqual(self.svc.title_info("radarr", "5")["title"], "Heat <1995>")
        self.assertEqual(self.ran[0][-3:], ["title-info", "--instance=radarr", "--item=5"])
        self.svc.title_info("radarr", "5", why=True)
        self.assertEqual(self.ran[1][-1], "--why-not")
        self.fake(dict(TITLE, id=6))                                    # not the title asked for
        with self.assertRaises(RuntimeError):
            self.svc.title_info("radarr", "5")
        self.fake(None, rc=2, err="\nSTOP: radarr: no movie with id 5\n")
        with self.assertRaises(RuntimeError) as cm:
            self.svc.title_info("radarr", "5")
        self.assertIn("no movie with id 5", str(cm.exception))

    def test_one_lookup_at_a_time(self):
        self.fake(TITLE)
        self.svc.explain_lock.acquire()
        try:
            with self.assertRaises(BlockingIOError):
                self.svc.title_info("radarr", "5")
        finally:
            self.svc.explain_lock.release()

    def test_context_from_the_reports(self):
        U.wj(os.path.join(self.sd, "queue-clean.json"), {"at": "2026-12-06T10:00:00", "rows": [
            {"instance": "radarr", "movieId": 5, "title": "Heat", "release": "Heat.2160p", "category": "stalled",
             "queue_id": 3, "protocol": "torrent"},
            {"instance": "radarr", "movieId": 6, "title": "Other", "release": "x", "category": "stalled"}]})
        U.wj(os.path.join(self.sd, "search-report.json"), {"at": "x", "give_up": [
            {"key": "radarr:5:", "lane": "x264", "streak": 6}, {"key": "radarr:50:", "lane": "x264", "streak": 6}]})
        U.wj(os.path.join(self.sd, "upgrades.json"), {"at": "x", "instances": {"radarr": {"flagged": [
            {"title": "Heat", "item": 5, "flags": ["score went down"]}]}}})
        U.wj(os.path.join(self.sd, "import-check.json"), {"at": "x", "instances": {"radarr": {"rows": [
            {"title": "Heat", "item_id": 5, "file_id": 77, "file": "Heat.mkv", "problems": ["no video track"]}]}}})
        ctx = self.svc.title_context("radarr", 5, "Heat")
        self.assertEqual([r["release"] for r in ctx["queue"]], ["Heat.2160p"])
        self.assertEqual([r["key"] for r in ctx["search"]], ["radarr:5:"])
        self.assertEqual(len(ctx["upgrades"]), 1)
        self.assertEqual({i["area"] for i in ctx["fix"]}, {"import", "loops", "search"})


class TitleRender(unittest.TestCase):
    LIBS = {"radarr": {"app": "radarr", "mode": "tiered", "rename": False},
            "sonarr": {"app": "sonarr", "mode": "tiered", "rename": False},
            "radarr-4k": {"app": "radarr", "mode": "protect", "rename": False}}

    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_movie_page(self):
        html = S.render_title(TITLE, {}, [("Open in Radarr", "http://radarr:7878/movie/heat-1995")], self.LIBS,
                              {"radarr": ["Keep", "Efficient"]})
        self.assertIn("Heat &lt;1995&gt;", html)
        self.assertNotIn("<1995>", html)
        back = "/title?lib=radarr&amp;id=5"
        self.assertIn(f"name=back value='{back}'", html)
        for do in ("refresh", "search", "releases", "unmonitor", "delete-file", "rename"):
            self.assertIn(f"name='do' value='{do}'", html, do)
        self.assertRegex(html, r"name='fname' value='[^'/]+[.]mkv'")             # 1.2.8: Replace file… names its file
        self.assertIn("class='pill lab c264'>x264</span>", html)                # x264: an amber-edged label
        self.assertIn("class='pill p-ok'>Efficient: smaller files</span>", html)               # the variant badge
        self.assertIn("/explain?title=Heat.1995.1080p.BluRay.x264-GRP.mkv&amp;instance=radarr", html)
        self.assertIn("http://radarr:7878/movie/heat-1995", html)
        self.assertIn("Stage: Keep this copy", html)
        self.assertIn(">Skip in upgrade search:</span>", html)
        self.assertNotIn("Run Why not", html)                                    # the toolbar's Why not asks
        self.assertIn("/title?lib=radarr&amp;id=5&amp;why=1#whynot", html)
        assert_scripts_ok(self, html)

    def test_series_page_has_seasons(self):
        html = S.render_title(SERIES, {}, [], self.LIBS, {})
        self.assertIn("id=seasons", html)
        # 1.1.2 (R15-4): nothing opens by itself, so the newest season is built in full and the other is a link
        self.assertIn("name='season' value='2'", html)
        self.assertNotIn("Interactive Search season 1", html)
        self.assertIn("href='/title?lib=sonarr&amp;id=42&amp;season=1#season-1'", html)
        html = S.render_title(SERIES, {}, [], self.LIBS, {}, season=1)
        self.assertIn("Interactive Search season 1", html)
        self.assertIn("class='pill lab c265'>x265</span>", html)
        self.assertIn("href='#seasons'", html)

    def test_an_episodes_air_date_is_the_local_day(self):
        was = os.environ.get("TZ")
        self.addCleanup(lambda: (os.environ.__setitem__("TZ", was) if was else os.environ.pop("TZ", None), time.tzset()))
        os.environ["TZ"] = "America/New_York"
        time.tzset()
        # 9 pm in New York is the next day in UTC; a date with no time stays the day it names
        for air, day in (("2003-12-15T02:00:00Z", "Dec 14 2003"), ("2003-12-15", "Dec 15 2003")):
            res = dict(SERIES, episodes=[{"id": 101, "season": 1, "episode": 1, "title": "E1", "air": air,
                                          "monitored": True, "has_file": False, "file": None}])
            self.assertIn(f">{day}</time>", S.render_title(res, {}, [], self.LIBS, {}, season=1), air)

    def test_why_not_panel_and_no_buttons_without_password(self):
        html = S.render_title(TITLE, {}, [], self.LIBS, {}, WHY_ONE)
        self.assertIn("nothing to &lt;upgrade&gt;", html)
        self.assertIn("id=whynot", html)
        S.PAGE_AUTH_FN = lambda: None
        html = S.render_title(TITLE, {}, [], self.LIBS, {})
        self.assertNotIn(f"action='{S.ACT_POST}'", html)
        self.assertIn("disabled", html)

    def test_diagnostics(self):
        ctx = {"fix": [{"area": "import", "what": "Heat", "detail": "no video", "fix": "Play it", "id": "x"}],
               "queue": [{"instance": "radarr", "movieId": 5, "release": "Heat.2160p", "category": "stalled",
                          "queue_id": 3, "protocol": "torrent"}],
               "search": [{"key": "radarr:5:", "lane": "x264", "streak": 6, "list": "give_up"}],
               "commands": [{"at": "2026-12-06T10:00", "what": "Search: Heat", "phase": "ok", "error": ""}],
               "leaving": [{"list": "in", "reason": "not watched", "deadline": 1765000000, "due": False}]}
        html = S.render_title(TITLE, ctx, [], self.LIBS, {})
        for s in ("Heat.2160p", "Remove…", "given up after 6 empty searches", "Search: Heat", "in the collection",
                  "Radarr history"):
            self.assertIn(s, html, s)


class Backs(unittest.TestCase):
    def test_title_and_review_backs(self):
        for b in ("/title?lib=radarr&id=5", "/title?lib=radarr-4k&id=123456789", "/title?lib=a%20b&id=1",
                  "/fix/review?area=import&i=0", "/fix/review?area=loops&i=12"):
            self.assertEqual(S.act_back(b), b, b)
        for b in ("/title?lib=radarr&id=0", "/title?lib=radarr&id=5&x=1", "/title?lib=radarr&id=5\r\nSet-Cookie: x",
                  "/title?id=5&lib=radarr", "/title?lib=<x>&id=5", "/fix/review?area=nope&i=0",
                  "/fix/review?area=import&i=x", "//evil/title?lib=a&id=1"):
            self.assertEqual(S.act_back(b), "/fix", b)

    def test_title_href_round_trips(self):
        self.assertEqual(S.act_back(S.title_href("radarr 4k", 7)), "/title?lib=radarr%204k&id=7")


class TitleLinks(unittest.TestCase):
    LIBS = TitleRender.LIBS
    LINK = "href='/title?lib=radarr&amp;id=5'"

    def test_link_only_when_known(self):
        self.assertIn(self.LINK, S.title_link("Heat", "radarr", 5, self.LIBS))
        for lib, item in (("radarr", None), ("radarr", 0), ("nope", 5), ("radarr", True), ("radarr", "5x")):
            self.assertEqual(S.title_link("H<", lib, item, self.LIBS), "H&lt;", (lib, item))
        self.assertEqual(S.title_link("Heat", "radarr", 5, None), "Heat")

    def test_pages_link_titles(self):
        q = S.render_queue({"at": "x", "rows": [{"instance": "radarr", "movieId": 5, "title": "Heat",
                                                  "category": "stalled", "release": "r"}]}, None, "cmd",
                           libs=self.LIBS)
        self.assertIn(self.LINK, q)
        up = {"at": "x", "instances": {"radarr": {"flagged": [{"title": "Heat", "item": 5, "flags": ["x"]}]}}}
        self.assertIn(self.LINK, S.render_upgrades(S.clean_report("upgrades", up), "", {}, self.LIBS))
        ls = {"enabled": True, "collection": "LS", "grace_days": 7, "job": {}, "last_run": {
            "at": "2026-12-06T10:00", "mode": "apply", "libraries": [
                {"instance": "radarr", "section": "Movies", "in": [{"title": "Heat", "year": 1995, "entered": 1,
                                                                    "deadline": 2, "reason": "r", "due": False,
                                                                    "key": "tmdb:949", "id": 5}],
                 "added": [], "removed": [], "waiting": 0, "failed": [], "skipped": {}}]}}
        self.assertIn(self.LINK, S.render_leaving_soon(ls, self.LIBS))
        self.assertIn(self.LINK, S.render_search({"at": "x", "give_up": [{"key": "radarr:5:", "lane": "x264",
                                                                          "streak": 3}]}, {}, self.LIBS))
        mm = {"at": "x", "instances": {"radarr": {"counts": {"scores_as_x264": 1}, "rows": [
            {"cause": "scores_as_x264", "title": "Heat", "item": 5, "name": "n", "group": "g", "tier": "t"}]}}}
        self.assertIn(self.LINK, S.render_mismatches(mm, lambda *a: [], libs=self.LIBS))
        self.assertIn(self.LINK, S.render_why_not({"titles": [dict(WHY_ONE["titles"][0])]}, "Heat", libs=self.LIBS))
        items = [{"id": "import:radarr:77", "area": "import", "library": "radarr", "what": "Heat", "detail": "",
                  "fix": "x", "ignored": False, "acts": [{"do": "refresh", "instance": "radarr", "item": "5",
                                                         "label": "Refresh"}]}]
        # a To fix title link carries its way back (its area and row)
        self.assertIn("href='/title?lib=radarr&amp;id=5&amp;from=fix-import&amp;row=r-fix-",
                      S.render_fix(items, libs=self.LIBS))
        self.assertIn(self.LINK, S.render_find("heat", items, [], self.LIBS))

    def test_fix_ref(self):
        self.assertEqual(S.fix_ref({"acts": [{"do": "import", "instance": "radarr", "download": "x"},
                                             {"do": "queue-remove", "instance": "radarr", "item": "5"}]}),
                         ("radarr", 5))
        self.assertEqual(S.fix_ref({"overlay": {"instance": "sonarr", "item": 42}}), ("sonarr", 42))
        self.assertIsNone(S.fix_ref({"acts": [{"do": "sab-resume"}], "overlay": {"instance": "x", "item": None}}))


# ------------------------------------------------------------------------------------------- the Ladder's ranks
class Tiers(Base):
    def test_ladder_from_the_builder(self):
        d = self.svc.tier_ladder()
        self.assertEqual(d["library"], "radarr")
        self.assertIn("sonarr", d["libraries"])
        self.assertNotIn("radarr-4k", d["libraries"])                    # protected: not a tiered library
        rows = d["rows"]
        std = [r["scores"]["Standard"] for r in rows]
        self.assertEqual(std, sorted(std, reverse=True))
        top = rows[0]
        self.assertEqual(top["cf"], "x265 Prof")
        self.assertIn("Prof", top["groups"])
        model = self.svc.load_model()
        b = T.Builder(model, "radarr")
        R = b.build()
        eff = b.variant_scores(R, "Efficient")[0]
        for r in rows:
            self.assertEqual(r["scores"]["Efficient"], eff.get(r["cf"], R["scores"][r["cf"]]))
        self.assertTrue(any(r["cf"] == "x264 Tier 1" for r in rows))
        self.assertEqual(self.svc.tier_ladder("sonarr")["library"], "sonarr")
        self.assertEqual(self.svc.tier_ladder("<x>")["library"], "radarr")    # unknown: the first tiered one


# ------------------------------------------------------------------------------------------- Profiles
FLEET = {"at": "2026-12-06T04:00:00", "instances": {
    "radarr": {"app": "radarr", "health": [], "findings": [], "profiles": {
        "quality": [{"id": 1, "name": "1080p", "cutoff": "Bluray-1080p", "upgrades": True,
                     "allowed": [["Bluray-1080p", None], ["WEB 1080p", ["WEBDL-1080p", "WEBRip-1080p"]]],
                     "min_score": 0, "until_score": 5000, "min_upgrade": 100, "language": "Original"},
                    {"id": 2, "name": "1080p · Lossless", "cutoff": "Bluray-1080p", "upgrades": True,
                     "allowed": [["Bluray-1080p", None]], "min_score": 0, "until_score": 5000, "min_upgrade": 100}],
        "delay": [{"id": 1, "order": 1, "tags": [], "preferred_protocol": "usenet", "usenet_delay": 0,
                   "torrent_delay": 60, "enable_usenet": True, "enable_torrent": True,
                   "bypass_if_highest_quality": True}],
        "release": []}},
    "sonarr": {"app": "sonarr", "health": [], "findings": [], "profiles": {
        "quality": [{"id": 1, "name": "1080p <tv>", "cutoff": "WEB 1080p", "upgrades": True, "allowed": []}],
        "delay": [], "release": [{"id": 9, "name": "No upscales", "enabled": True, "required": [],
                                  "ignored": ["/upscaled/i"], "tags": []}]}}}}


class Profiles(Base):
    def pending_cfg(self):
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            return json.load(fh)

    def test_view(self):
        U.wj(os.path.join(self.sd, "fleet.json"), FLEET)
        d = self.svc.profiles_page()
        libs = {x["instance"]: x for x in d["libraries"]}
        self.assertTrue(libs["radarr-4k"]["protected"])
        self.assertEqual(libs["radarr"]["live"]["quality"][0]["cutoff"], "Bluray-1080p")
        html = S.render_profiles(d)
        self.assertIn("WEB 1080p</span> <span class=mut>(<span class=nw>WEBDL-1080p</span> + "
                      "<span class=nw>WEBRip-1080p</span>)</span>", html)
        self.assertIn("action='/changes/profile'", html)
        son = S.render_profiles(dict(d, lib="sonarr"))          # 1.1.2: one library at a time (?lib=)
        self.assertIn("1080p &lt;tv&gt;", son)
        self.assertIn("No upscales", son)
        html += S.render_profiles(dict(d, lib="radarr-4k"))
        sec = html.split("id='lib-radarr-4k'")[1].split("</section>")[0]
        self.assertNotIn("action='/changes/profile'", sec)                  # protected: read-only
        self.assertIn("Not read yet", sec)
        rad = html.split("id='lib-radarr'")[1].split("</section>")[0]
        self.assertNotIn("name=section value=release", rad)                 # Radarr has no release profiles
        self.assertNotIn("name=language", rad)                              # Managed sets it to Any
        self.assertIn("Set by Optimizearr to Any in the scored profiles", rad)

    def test_stage_quality_delay_release_and_describe(self):
        self.svc.stage(S.profile_form_edit({"section": "quality", "instance": "radarr", "profile": "1080p",
                                            "cutoff": "WEB 1080p", "upgrade_allowed": "on",
                                            "qualities": "WEB 1080p: WEBDL-1080p, WEBRip-1080p\nBluray-1080p"}))
        self.svc.stage(S.profile_form_edit({"section": "delay", "instance": "radarr", "tags": "",
                                            "torrent_delay": "60", "preferred_protocol": "usenet"}))
        self.svc.stage(S.profile_form_edit({"section": "release", "instance": "sonarr", "name": "No upscales",
                                            "enabled": "on", "ignored": "/upscaled/i"}))
        cfg = self.pending_cfg()["instances"]
        self.assertEqual(cfg["radarr"]["quality_profiles"]["1080p"],
                         {"cutoff": "WEB 1080p", "upgrade_allowed": True,
                          "qualities": [{"name": "WEB 1080p", "qualities": ["WEBDL-1080p", "WEBRip-1080p"]},
                                        "Bluray-1080p"]})
        self.assertEqual(cfg["radarr"]["delay_profiles"], [{"preferred_protocol": "usenet", "torrent_delay": 60,
                                                            "tags": []}])
        self.assertEqual(cfg["sonarr"]["release_profiles"], [{"enabled": True, "ignored": ["/upscaled/i"],
                                                              "name": "No upscales"}])
        with open(self.svc.config_path) as fh:
            self.assertNotIn("quality_profiles", json.load(fh)["instances"]["radarr"])    # live config untouched
        words = [S.describe_edit(e) for e in self.svc.pending_edits()]
        self.assertTrue(any("quality profile 1080p" in w for w in words), words)
        self.assertTrue(any("default (no tags)" in w for w in words), words)
        # the same entry again replaces it; Stop managing takes it out of the config again
        self.svc.stage(S.profile_form_edit({"section": "delay", "instance": "radarr", "tags": "", "remove": "1"}))
        self.assertNotIn("delay_profiles", self.pending_cfg()["instances"]["radarr"])
        self.assertEqual(sum(1 for e in self.svc.pending_edits() if e.get("section") == "delay_profiles"), 1)

    def test_refused_on_protect_and_by_the_model_check(self):
        with self.assertRaises(ValueError) as cm:
            self.svc.stage(S.profile_form_edit({"section": "quality", "instance": "radarr-4k", "profile": "2160p",
                                                "upgrade_allowed": "off"}))
        self.assertIn("Read only", str(cm.exception))
        bad = [{"section": "release", "instance": "radarr", "name": "x", "enabled": "on"},          # Sonarr only
               {"section": "quality", "instance": "radarr", "profile": "1080p", "cutoff": "Remux-1080p",
                "qualities": "Bluray-1080p"},                                     # cutoff not an allowed entry
               {"section": "quality", "instance": "radarr", "profile": "1080p · Keep", "upgrade_allowed": "on"},
               {"section": "quality", "instance": "sonarr", "profile": "1080p", "language": "Any"},  # Sonarr 4+
               {"section": "delay", "instance": "radarr", "tags": "a;b", "torrent_delay": "1"},
               {"section": "delay", "instance": "radarr", "tags": "", "enable_usenet": "off",
                "enable_torrent": "off"},
               {"section": "delay", "instance": "radarr", "tags": "", "torrent_delay": "-5"},
               {"section": "quality", "instance": "radarr", "profile": "1080p"},     # sets nothing
               {"section": "quality", "instance": "nope", "profile": "1080p", "upgrade_allowed": "on"},
               {"section": "other", "instance": "radarr"}]
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                self.svc.stage(S.profile_form_edit(f))
        self.assertEqual(self.svc.pending_files(), {})                    # nothing was written


# ------------------------------------------------------------------------------------------- bulk staging
class Bulk(Base):
    def setUp(self):
        super().setUp()
        snap(self.sd, {"sonarr": [{"item": 42, "title": "Bluey", "year": 2018, "tvdbId": 353546},
                                  {"item": 43, "title": "Silo", "year": 2023, "tvdbId": 403245}] +
                       [{"item": 100 + k, "title": f"Show {k}", "year": 2000, "tvdbId": 9000 + k} for k in range(60)]})

    def pending_overlay(self):
        with open(os.path.join(self.svc.pending_dir, "overlay.json")) as fh:
            return json.load(fh)

    def test_stages_several_with_their_own_ids(self):
        n, skipped = self.svc.stage_bulk("Keep", ["sonarr|42", "sonarr|43", "sonarr|42", "sonarr|999"])
        self.assertEqual(n, 2)
        self.assertEqual(len(skipped), 1)                                  # 999: not in the last audit
        keep = self.pending_overlay()["instances"]["sonarr"]["variants"]["Keep"]
        self.assertEqual({(e["title"], e["tvdbId"]) for e in keep if e.get("tvdbId")},
                         {("Bluey", 353546), ("Silo", 403245)})
        with open(self.svc.overlay_path) as fh:
            self.assertNotIn("Bluey", fh.read())                           # live overlay untouched

    def test_refusals(self):
        with self.assertRaises(ValueError):
            self.svc.stage_bulk("Keep", [])
        with self.assertRaises(ValueError) as cm:
            self.svc.stage_bulk("Keep", [f"sonarr|{100 + k}" for k in range(S.BULK_MAX + 1)])
        self.assertIn(f"at most {S.BULK_MAX}", str(cm.exception))
        for bad in (["sonarr|0"], ["sonarr:42"], ["sonarr|42|1"], ["son\narr|42"]):
            with self.assertRaises(ValueError, msg=bad):
                self.svc.stage_bulk("Keep", bad)
        with self.assertRaises(ValueError):
            self.svc.stage_bulk("Lossless", ["sonarr|42"])
        with self.assertRaises(ValueError) as cm:
            self.svc.stage_bulk("Keep", ["radarr-4k|1", "radarr|5"])         # protected / no Keep variant
        self.assertIn("nothing staged", str(cm.exception))
        self.assertEqual(self.svc.pending_files(), {})
        n, _ = self.svc.stage_bulk("Keep", [f"sonarr|{100 + k}" for k in range(S.BULK_MAX)])
        self.assertEqual(n, S.BULK_MAX)

    def test_tick_boxes_on_the_pages(self):
        ov = {"sonarr": ["Keep", "Efficient"]}
        self.assertEqual(S.bulk_cb("bulk", ov, "radarr", 5), "")
        self.assertEqual(S.bulk_cb("bulk", ov, "sonarr", None), "")
        self.assertIn("value='sonarr|42'", S.bulk_cb("bulk", ov, "sonarr", 42))
        up = {"at": "x", "instances": {"sonarr": {"flagged": [{"title": "Bluey S01E02", "item": 42, "flags": ["x"]}]}}}
        html = S.render_upgrades(S.clean_report("upgrades", up), "", ov, {"sonarr": {"app": "sonarr"}})
        self.assertNotIn(f"action='{S.BULK_POST}'", html)                 # Upgrades: no Stage; To fix stages them
        items = [{"id": "watch:sonarr:keep:42", "area": "watch", "library": "sonarr", "what": "Bluey", "detail": "",
                  "fix": "x", "ignored": False, "overlay": {"instance": "sonarr", "item": 42, "title": "Bluey"}}]
        html = S.render_fix(items, ov=ov, tab="storage")
        # one tick box per row, in its section's own bar: Hide and Stage selected both send the To fix id
        self.assertIn("form=bh-watch name=id value='watch:sonarr:keep:42'", html)
        self.assertEqual(html.count("type=checkbox form=bh-watch"), 1)
        self.assertIn(f"formaction='{S.BULK_POST}' name=variant value='Keep'", html)
        self.assertIn("value='/fix?tab=storage'", html)
        self.assertNotIn("formaction", S.render_fix(items, ov={}, tab="storage"))


class Http(D.HttpBase):
    set_password = SC.Page.set_password
    fake_runner = SC.Page.fake_runner

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.fake_runner()

    def html(self, extra=None):
        return dict(self.origin, Accept="text/html", **(extra or {}))

    def test_title_page(self):
        self.start()
        ck = self.set_password()
        seen = []

        def run(args):
            seen.append(args)
            out = dict(TITLE, why_not=WHY_ONE) if "--why-not" in args else TITLE
            return subprocess.CompletedProcess(args, 0, json.dumps(out) + "\n", "")
        self.svc.explain_runner = run
        code, body, _ = self.req("GET", "/title?lib=radarr&id=5", ck)
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("Heat &lt;1995&gt;", page)
        self.assertIn("name=back value='/title?lib=radarr&amp;id=5'", page)
        self.assertNotIn("nothing to &lt;upgrade&gt;", page)
        page = self.req("GET", "/title?lib=radarr&id=5&why=1", ck)[1].decode()
        self.assertIn("nothing to &lt;upgrade&gt;", page)
        self.assertEqual(seen[-1][-1], "--why-not")
        n = len(seen)
        for bad in ("/title?lib=nope&id=5", "/title?lib=radarr&id=x", "/title?lib=radarr", "/title"):
            self.assertEqual(self.req("GET", bad, ck)[0], 400, bad)
        self.assertEqual(self.req("HEAD", "/title?lib=radarr&id=5", ck)[0], 405)
        self.assertEqual(len(seen), n)
        # a button on the page comes back to it
        code, _, h = self.req("POST", "/act", self.html(ck), {"do": "search", "instance": "radarr", "item": "5",
                                                              "back": "/title?lib=radarr&id=5"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/title?lib=radarr&id=5&msg="), h["Location"])

    def test_title_page_failure_says_why(self):
        self.start()
        ck = self.set_password()
        self.svc.explain_runner = lambda args: subprocess.CompletedProcess(
            args, 2, "", "\nSTOP: radarr: no movie with id 5\n")
        code, body, _ = self.req("GET", "/title?lib=radarr&id=5", ck)
        self.assertEqual(code, 404)                    # 1.1.2 (R01-9): the arr answered, the title is gone
        self.assertIn("no movie with id 5", body.decode())
        self.assertIn("is no longer in radarr", body.decode())
        self.assertNotIn("URL Base", body.decode())

    def test_tiers_profiles_and_what_if_group(self):
        self.start()
        page = self.req("GET", "/ladder?q=prof")[1].decode()
        self.assertIn("class='chip on'", page)
        self.assertIn("<title>Groups · Ladder", page)
        page = self.req("GET", "/what-if?group=Prof")[1].decode()
        self.assertIn("value='Prof'", page)
        self.assertEqual(self.req("GET", "/profiles")[0], 200)
        self.assertIn("href='/profiles'", self.req("GET", "/")[1].decode())          # in the sidebar

    def test_profile_post(self):
        self.start()
        ck = self.set_password()
        code, _, h = self.req("POST", "/changes/profile", self.html(ck),
                              {"section": "delay", "instance": "radarr", "tags": "", "torrent_delay": "30"})
        self.assertEqual(code, 303)
        # 1.1.2 (S02-R2-02): it lands on the compare block, where the result is said
        self.assertTrue(h["Location"].startswith("/profiles?lib=radarr&at=cmp&msg="), h["Location"])
        self.assertTrue(h["Location"].endswith("#lib-radarr-cmp"), h["Location"])
        self.assertIn("instances.json", self.svc.pending_files())
        code, _, h = self.req("POST", "/changes/profile", self.html(ck),
                              {"section": "delay", "instance": "radarr-4k", "tags": "", "torrent_delay": "30"})
        self.assertTrue(h["Location"].startswith("/profiles?lib=radarr-4k&at=form&error="), h["Location"])
        self.assertEqual(self.req("POST", "/changes/profile", {"Accept": "text/html"},
                                  {"section": "delay", "instance": "radarr"})[0], 403)      # cross-origin
        before = self.svc.pending_files()
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            staged = fh.read()
        with open(self.svc.config_path) as fh:
            live = fh.read()
        code, _, h = self.req("POST", "/changes/profile", self.html(),
                              {"section": "delay", "instance": "radarr", "tags": "", "torrent_delay": "5"})
        self.assertNotIn("/profiles?msg=", h.get("Location", ""))           # not logged in
        self.assertEqual(self.svc.pending_files(), before)
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            self.assertEqual(fh.read(), staged)                             # the staged file is unchanged
        with open(self.svc.config_path) as fh:
            self.assertEqual(fh.read(), live)

    def test_bulk_post(self):
        self.start()
        ck = self.set_password()
        snap(self.svc.state_dir, {"sonarr": [{"item": 42, "title": "Bluey", "year": 2018, "tvdbId": 353546},
                                             {"item": 43, "title": "Silo", "year": 2023, "tvdbId": 403245}]})
        body = urllib.parse.urlencode([("variant", "Keep"), ("back", "/leaving-soon"), ("sel", "sonarr|42"),
                                       ("sel", "sonarr|43")] + [("pad", "x" * 5000)])        # over 4096 bytes
        code, _, h = self.raw_post(S.BULK_POST, body, ck)
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/leaving-soon?msg="), h["Location"])
        with open(os.path.join(self.svc.pending_dir, "overlay.json")) as fh:
            keep = json.load(fh)["instances"]["sonarr"]["variants"]["Keep"]
        self.assertTrue({353546, 403245} <= {e.get("tvdbId") for e in keep})
        code, _, h = self.raw_post(S.BULK_POST, urllib.parse.urlencode(
            [("variant", "Keep"), ("back", "https://evil/"), ("sel", "sonarr|42")]), ck)
        self.assertTrue(h["Location"].startswith("/changes?"), h["Location"])
        code, _, h = self.raw_post(S.BULK_POST, "sel=" + "x" * (S.BULK_FORM_MAX + 10), ck)
        self.assertEqual(code, 303)                                        # refused: too large (a flash error)
        self.assertIn("error=", h["Location"])
        self.assertIn("request too large", self.flashed(h["Location"]))
        code, _, h = self.req("POST", "/changes/score", self.html(ck), {"instance": "radarr", "key": "x" * 5000})
        self.assertEqual(code, 303)                                        # others keep 4096
        self.assertIn("request too large", self.flashed(h["Location"]))

    def flashed(self, location):
        """the message a redirect's ?error=<id> (or ?msg=<id>) shows"""
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
        fid = (q.get("error") or q.get("msg") or [""])[0]
        return str(self.svc.flash.get(fid, ""))

    def raw_post(self, path, body, ck):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", path, body=body, headers=dict(self.html(ck), **{
            "Content-Type": "application/x-www-form-urlencoded"}))
        r = c.getresponse()
        out = (r.status, r.read(), dict(r.getheaders()))
        c.close()
        return out

    def test_adversarial(self):
        self.start()
        ck = self.set_password()
        U.wj(os.path.join(self.svc.state_dir, "import-check.json"), {"at": "x", "instances": {"radarr": {"rows": [
            {"title": "Heat", "item_id": 5, "file_id": 77, "file": "Heat.mkv", "problems": ["no video track"]},
            {"title": "Alien", "item_id": 6, "file_id": 78, "file": "Alien.mkv", "problems": ["no video track"]}]}}})
        page = self.req("GET", "/fix/review?area=import&i=0", ck)[1].decode()
        self.assertIn("1 of 2", page)
        self.assertIn("Replace file…", page)
        self.assertIn("href='/fix/review?area=import&amp;i=1&amp;after=", page)
        self.assertRegex(page, r"name=back value='/fix/review\?area=import&amp;i=0&amp;row=[0-9a-f]{12}'")    # 1.2.8: which card
        self.assertIn("href='/title?lib=radarr&amp;id=", page)
        # two rows: no "Review one by one" link (it starts at three); the card route works all the same
        self.assertNotIn("Review one by one", self.req("GET", "/fix?area=import", ck)[1].decode())
        self.assertEqual(self.req("GET", "/fix/review?area=nope", ck)[0], 400)
        last = self.req("GET", "/fix/review?area=import&i=99", ck)[1].decode()
        self.assertIn("2 of 2", last)
        iid = re.search(r"name='id' value='([^']+)'", page).group(1)
        code, _, h = self.req("POST", "/fix/ignore", self.html(ck), {"id": iid, "days": "30", "review": "import",
                                                                     "i": "0"})
        self.assertEqual(code, 303)
        self.assertRegex(h["Location"], r"^/fix/review\?area=import&i=0&msg=[0-9a-f]{12}\Z")
        page = self.req("GET", "/fix/review?area=import&i=0", ck)[1].decode()
        self.assertIn("1 of 1", page)
        code, _, h = self.req("POST", "/fix/ignore", self.html(ck), {"id": iid, "days": "0", "review": "import",
                                                                     "i": "0\r\nX: y"})
        self.assertRegex(h["Location"], r"^/fix\?tab=problems&msg=[0-9a-f]{12}&at=import#msg\Z")   # its area, a banner there


if __name__ == "__main__":
    unittest.main()
