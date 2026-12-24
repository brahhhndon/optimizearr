"""UI and extras: Find over every library, the episode grid, posters (/img/<lib>/<id>.jpg), Wanted and
the calendar, readable job names and Turn on and run now, rows a button comes back to, phone fixes, contrast, the Apps
check words, Plex now playing, the arr backup check and the smaller word fixes. Offline: fake arrs, a fake runner.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sqlite3, subprocess, sys, unittest, zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_integration as I  # noqa: E402
import test_safe_commands as SC  # noqa: E402
import test_title_page as P3  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
KEY = "0123456789abcdef0123456789abcdef"


def lum(hexc):
    h = hexc.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ------------------------------------------------------------------------------------------------------- arrtool
class ArrtoolExtras(unittest.TestCase):
    setUp, tearDown, run_cmd = I.Integration.setUp, I.Integration.tearDown, I.Integration.run_cmd

    def test_episode_grid_rows(self):
        self.sonarr.episodes = [
            {"id": 101, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 1, "title": "Pilot", "monitored": True,
             "hasFile": True, "episodeFileId": 21, "airDateUtc": "2020-01-01T00:00:00Z"},
            {"id": 102, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 2, "title": "Two", "monitored": True,
             "hasFile": False, "episodeFileId": 0, "airDateUtc": "2020-01-08T00:00:00Z"},
            {"id": "x", "seriesId": 1, "seasonNumber": 1},                            # odd: dropped
            {"id": 201, "seriesId": 2, "seasonNumber": 1, "episodeNumber": 1}]         # another series
        rows = T.title_episodes(self.sonarr, 1, [{"id": 21, "qualityCutoffNotMet": True}])
        self.assertEqual([r["id"] for r in rows], [101, 102])
        self.assertTrue(rows[0]["has_file"] and rows[0]["cutoff_unmet"])
        self.assertFalse(rows[1]["has_file"])
        rc, out = self.run_cmd(T.cmd_title_info, instance="sonarr", item=1, why_not=False)
        self.assertEqual(rc, 0, out)
        res = json.loads(out.strip().splitlines()[-1])
        self.assertEqual([e["episode"] for e in res["episodes"]], [1, 2])
        self.assertIn("poster", res)
        self.assertNotIn(KEY, out)

    def test_poster_cache_only_images(self):
        self.radarr.poster_bytes = lambda item: JPEG
        self.assertTrue(T.cache_poster(self.model, "radarr", self.radarr, 1))
        p = T.poster_path(self.model.state_dir, "radarr", 1)
        with open(p, "rb") as fh:
            self.assertEqual(fh.read(), JPEG)
        self.radarr.poster_bytes = lambda item: b"<html>not an image</html>"
        self.assertFalse(T.cache_poster(self.model, "radarr", self.radarr, 2))
        self.assertFalse(os.path.exists(T.poster_path(self.model.state_dir, "radarr", 2)))
        self.radarr.poster_bytes = lambda item: JPEG + b"\x00" * T.POSTER_MAX
        self.assertFalse(T.cache_poster(self.model, "radarr", self.radarr, 3))
        for lib, item in (("../x", 1), ("radarr", 0), ("radarr", "1"), ("radarr", True), (".hidden", 1)):
            self.assertIsNone(T.poster_path(self.model.state_dir, lib, item), (lib, item))
        self.assertEqual(T.poster_kind(PNG), "image/png")
        self.assertIsNone(T.poster_kind(b"GIF89a"))

    def _snap(self, items, lib="radarr", app="radarr", extra=None):
        data = {lib: {"app": app, "files": [{"item": i, "title": f"T{i}"} for i in items]}}
        data.update(extra or {})
        T.write_snapshot(self.model, "snapshot-files.json.gz", data)

    def test_posters_cover_the_audit_titles_capped_missing_first(self):
        fetched = []
        self.radarr.poster_bytes = lambda item: fetched.append(item) or JPEG
        self._snap([1, 2, 3, 4, 5], extra={"ghost": {"app": "radarr", "files": [{"item": 9, "title": "G"}]},
                                           "lid": {"app": "lidarr", "files": [{"item": 8, "title": "L"}]}})
        with open(T.state_path(self.model, T.LEAVING_SOON_REPORT), "w") as fh:     # Leaving Soon goes first
            json.dump({"libraries": [{"instance": "radarr", "in": [{"id": 4}]}]}, fh)
        rc, out = self.run_cmd(T.cmd_posters, max=2)
        self.assertEqual(rc, 0, out)
        self.assertEqual(fetched, [4, 1])
        self.assertIn("POSTERS: 2 fetched, 0 not available, 0 already fresh, 3 left for the next run, of 5 title(s)",
                      out)                                    # not in the config ("ghost") or not an arr: left out
        fetched.clear()
        rc, out = self.run_cmd(T.cmd_posters, max=None)
        self.assertEqual(fetched, [2, 3, 5])                  # the fresh ones are not fetched again
        self.assertIn("2 already fresh, 0 left", out)
        self.assertEqual(self.radarr.writes if hasattr(self.radarr, "writes") else [], [])
        self.assertNotIn(KEY, out)

    def test_posters_one_library_down_still_fetches_the_rest(self):
        fetched = []
        self.radarr.poster_bytes = lambda item: fetched.append(item) or JPEG
        self._snap([1, 2], extra={"sonarr": {"app": "sonarr", "files": [{"item": 1, "title": "S1"}]}})
        up = T.connect

        def connect(model, only=None, **kw):     # as the real connect does with only=[...]: it dies on a down one
            if only and "sonarr" in only:
                T.die("not found / not reachable: sonarr")
            return up(model, only, **kw)
        T.connect = connect
        rc, out = self.run_cmd(T.cmd_posters, max=10)
        self.assertEqual(rc, 0, out)
        self.assertEqual(sorted(fetched), [1, 2])
        self.assertIn("POSTERS: 2 fetched, 1 not available", out)
        self.assertIn("sonarr: not found / not reachable", out)

    def test_posters_stale_ones_after_missing_and_a_bad_answer_is_not_retried_at_once(self):
        self._snap([1, 2, 3])
        old = T.poster_path(self.model.state_dir, "radarr", 1)
        os.makedirs(os.path.dirname(old), exist_ok=True)
        with open(old, "wb") as fh:
            fh.write(PNG)
        os.utime(old, (1, 1))                                 # long past POSTER_MAX_AGE
        fetched = []
        self.radarr.poster_bytes = lambda item: fetched.append(item) or (b"<html>no</html>" if item == 2 else JPEG)
        rc, out = self.run_cmd(T.cmd_posters, max=10)
        self.assertEqual(fetched, [2, 3, 1])                  # missing first, then the stale one
        self.assertIn("2 fetched, 1 not available", out)
        self.assertFalse(os.path.exists(T.poster_path(self.model.state_dir, "radarr", 2)))   # never stored
        with open(old, "rb") as fh:
            self.assertEqual(fh.read(), JPEG)                 # refreshed
        fetched.clear()
        rc, out = self.run_cmd(T.cmd_posters, max=10)
        self.assertEqual(fetched, [])                         # 2 waits out the max age; 1 and 3 are fresh
        self.assertIn("0 fetched, 1 not available, 2 already fresh", out)

    def test_posters_refresh_is_capped_apart_from_missing(self):
        self._snap([1, 2, 3])
        for i in (1, 2):
            old = T.poster_path(self.model.state_dir, "radarr", i)
            os.makedirs(os.path.dirname(old), exist_ok=True)
            with open(old, "wb") as fh:
                fh.write(PNG)
            os.utime(old, (1, 1))
        fetched = []
        self.radarr.poster_bytes = lambda item: fetched.append(item) or JPEG
        keep = T.POSTER_REFRESH_MAX
        T.POSTER_REFRESH_MAX = 1
        try:
            self.run_cmd(T.cmd_posters, max=10)
        finally:
            T.POSTER_REFRESH_MAX = keep
        self.assertEqual(fetched, [3, 1])                     # the missing one, then one refresh only
        fetched.clear()
        self._snap([1, 2, 3, 4, 5])
        self.run_cmd(T.cmd_posters, max=1)
        self.assertEqual(fetched, [4])                        # the total stays within --max

    def test_posters_stale_fetch_that_fails_keeps_the_old_one_and_waits(self):
        self._snap([1])
        old = T.poster_path(self.model.state_dir, "radarr", 1)
        os.makedirs(os.path.dirname(old), exist_ok=True)
        with open(old, "wb") as fh:
            fh.write(PNG)
        os.utime(old, (1, 1))
        self.radarr.poster_bytes = lambda item: None
        rc, out = self.run_cmd(T.cmd_posters, max=10)
        self.assertIn("0 fetched, 1 not available", out)
        with open(old, "rb") as fh:
            self.assertEqual(fh.read(), PNG)
        rc, out = self.run_cmd(T.cmd_posters, max=10)
        self.assertIn("1 already fresh", out)                 # tried just now: not again until the max age

    def test_posters_max_is_bounded_and_webp_is_an_image(self):
        self._snap(list(range(1, 8)))
        self.radarr.poster_bytes = lambda item: JPEG
        rc, out = self.run_cmd(T.cmd_posters, max=-5)
        self.assertIn("1 fetched", out)                       # at least one, never "all" by a bad number
        self.assertEqual(T.poster_kind(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "image/webp")
        self.assertIsNone(T.poster_kind(b"RIFF\x00\x00\x00\x00WAVEfmt "))

    def test_wanted_json(self):
        self.radarr.wanted_missing_records = [{"id": 2, "title": "Hacksaw Ridge", "year": 2016, "monitored": True,
                                               "digitalRelease": "2017-02-01T00:00:00Z"}]
        self.radarr.wanted_missing = 51
        self.sonarr.wanted_cutoff_records = [{"id": 102, "seriesId": 1, "seasonNumber": 1, "episodeNumber": 2,
                                              "title": "Two", "series": {"title": "Example Keep Show", "year": 2002}}]
        rc, out = self.run_cmd(T.cmd_wanted, instance="radarr", page=1, no_collections=False)
        self.assertEqual(rc, 0, out)
        d = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(d["missing"]["total"], 51)
        self.assertEqual(d["missing"]["rows"][0]["title"], "Hacksaw Ridge")
        self.assertEqual(d["missing"]["rows"][0]["kind"], "digital")
        self.assertIsInstance(d["errors"], list)                 # the fake has no /calendar: an error, not a crash
        rc, out = self.run_cmd(T.cmd_wanted, instance="sonarr", page=1, no_collections=False)
        d = json.loads(out.strip().splitlines()[-1])
        self.assertEqual(d["cutoff"]["rows"][0]["ep_id"], 102)
        self.assertIsNone(d["collections"])
        self.assertEqual(self.radarr.writes if hasattr(self.radarr, "writes") else [], [])

    def test_collection_gaps(self):
        class Cli:
            def get(self, path):
                if path == "/collection":
                    return [{"title": "Fast Saga", "movies": [{"tmdbId": 1, "title": "Fast Five", "year": 2011},
                                                              {"tmdbId": 2, "title": "Fast Six", "year": 2013}]},
                            {"title": "None owned", "movies": [{"tmdbId": 9, "title": "X"}]}]
                return [{"tmdbId": 1}]
        gaps = T.collection_gaps(Cli())
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["missing"][0]["title"], "Fast Six")

    def test_now_playing_without_plex_and_no_user_names(self):
        rc, out = self.run_cmd(T.cmd_now_playing)
        self.assertEqual(json.loads(out)["plex"], False)
        self.model.c["plex"] = {"url": "http://plex.invalid:32400"}

        class PC:
            def __init__(self, conf):
                pass

            def get(self, path):
                return {"Metadata": [
                    {"type": "episode", "grandparentTitle": "Bluey", "title": "Keepy Uppy", "parentIndex": 1,
                     "index": 4, "User": {"id": 7, "title": "alice"}, "Player": {"address": "10.0.0.5"}},
                    {"type": "movie", "title": "Heat", "year": 1995, "User": {"id": 8, "title": "bob"}}]}
        with mock.patch.object(T, "PlexClient", PC):
            rc, out = self.run_cmd(T.cmd_now_playing)
        d = json.loads(out)
        self.assertEqual(d["users"], 2)
        self.assertEqual([s["title"] for s in d["sessions"]], ["Bluey", "Heat"])
        for secret in ("alice", "bob", "10.0.0.5"):
            self.assertNotIn(secret, out)

    def test_backup_check(self):
        root = os.path.join(self.tmp, "appdata")
        good = os.path.join(root, "radarr")
        bad = os.path.join(root, "sonarr")
        for d in (good, bad):
            os.makedirs(os.path.join(d, "Backups", "scheduled"))
            with open(os.path.join(d, "config.xml"), "w") as fh:
                fh.write(f"<Config><ApiKey>{KEY}</ApiKey></Config>")
        db = os.path.join(self.tmp, "radarr.db")
        con = sqlite3.connect(db)
        con.execute("create table t(x)")
        con.commit()
        con.close()
        with zipfile.ZipFile(os.path.join(good, "Backups", "scheduled", "radarr_backup.zip"), "w") as zf:
            zf.write(db, "radarr.db")
            zf.writestr("config.xml", f"<Config><ApiKey>{KEY}</ApiKey></Config>")
        with zipfile.ZipFile(os.path.join(bad, "Backups", "scheduled", "sonarr_backup.zip"), "w") as zf:
            zf.writestr("sonarr.db", b"this is not sqlite" * 100)
        self.model.c["connection"] = {"method": "local", "appdata": root}
        rc, out = self.run_cmd(T.cmd_backup_check)
        self.assertEqual(rc, 1, out)
        with open(T.state_path(self.model, T.BACKUP_CHECK_REPORT)) as fh:
            rep = json.load(fh)
        self.assertTrue(rep["instances"]["radarr"]["ok"])
        self.assertFalse(rep["instances"]["sonarr"]["ok"])
        self.assertNotIn(KEY, out + json.dumps(rep))
        left = [f for f in os.listdir(self.model.state_dir) if f.startswith("backup-check-")]
        self.assertEqual(left, [])                                   # the temp copies are gone
        self.model.c["connection"] = {"method": "static"}
        rc, out = self.run_cmd(T.cmd_backup_check)
        self.assertEqual(rc, 0)
        self.assertIn("not run", out)


# ------------------------------------------------------------------------------------------------- rendering
class Render(unittest.TestCase):
    def setUp(self):
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))

    def test_row_ids_and_fragments(self):
        rid = S.row_id("fix", "drift:radarr:<x>'\"")
        self.assertRegex(rid, r"^r-[A-Za-z0-9_-]+$")
        self.assertTrue(S.ROW_FRAG_RX.match(rid))
        self.assertNotEqual(S.row_id("a b"), S.row_id("a-b"))            # same cleaned text, different hash
        self.assertEqual(S.row_back("/queue#old", rid), f"/queue#{rid}")
        self.assertEqual(S.row_back("/queue", "r-<script>"), "/queue")
        self.assertEqual(S.act_back(f"/queue#{rid}"), f"/queue#{rid}")
        self.assertEqual(S.act_back("/fix?area=dubbed#r-ok-123abc"), "/fix?area=dubbed#r-ok-123abc")
        for bad in ("/queue#<script>", "/queue#r-a b", "/queue#javascript:x", "https://evil/#r-x", "/nope#r-x",
                    "/queue#r-" + "a" * 100, "/queue#i-x", "//evil#r-x"):
            self.assertNotEqual(S.act_back(bad), bad, bad)
        self.assertEqual(S.act_back("/wanted?lib=radarr&page=2"), "/wanted?lib=radarr&page=2")
        self.assertEqual(S.act_back("/wanted?lib=radarr#r-w-1"), "/wanted?lib=radarr#r-w-1")
        self.assertEqual(S.act_back("/wanted?lib=a'b"), "/fix")
        self.assertEqual(S.back_with("/queue#r-q-1", "msg", "x"), "/queue?msg=x#r-q-1")

    def test_fix_rows_return_and_sent_marks(self):
        item = {"id": "dubbed:kr:12", "area": "dubbed", "library": "kr", "what": "Parasite (2019)", "detail": "",
                "fix": "search", "cmd": None, "link": None, "overlay": None, "ignored": False,
                "acts": [{"do": "search", "instance": "kr", "item": "12", "title": "Parasite", "label": "Search"}],
                "ref": ["kr", 12]}
        now = datetime.datetime.now().isoformat(timespec="seconds")
        with mock.patch.object(S, "fix_ref", lambda i: ("kr", 12)):
            h = S.render_fix([item], "dubbed", sent={("kr", 12): {"what": "Search: Parasite", "at": now,
                                                                    "phase": "ok"}})
        rid = S.row_id("fix", item["id"])
        self.assertIn(f"<tr id='{rid}'>", h)
        self.assertIn(f"name=back value='/fix?area=dubbed#{rid}'", h)
        self.assertIn("Search sent", h)

    def test_episode_grid(self):
        eps = [{"id": 101, "season": 1, "episode": 1, "title": "Pilot <b>", "air": "2020-01-01", "monitored": True,
                "has_file": True, "cutoff_unmet": False},
               {"id": 102, "season": 1, "episode": 2, "title": "Two", "air": "2020-01-08", "monitored": True,
                "has_file": False, "cutoff_unmet": False},
               {"id": 103, "season": 1, "episode": 3, "title": "Three", "air": "2020-01-15", "monitored": True,
                "has_file": True, "cutoff_unmet": True},
               {"id": 201, "season": 2, "episode": 1, "title": "Later", "air": "2999-01-01", "monitored": True,
                "has_file": False, "cutoff_unmet": False}]
        h = S.render_title(dict(P3.SERIES, episodes=eps), {}, [], {"sonarr": {"app": "sonarr", "mode": "tiered"}})
        self.assertIn("<section id=seasons class=seasons>", h)                 # one accordion per season
        self.assertIn("Pilot &lt;b&gt;", h)
        self.assertIn("S01E02", h)
        self.assertIn("1 missing", h)
        self.assertIn("1 not at target yet", h)
        # 1.1.2 (R15-4): season 2 has no work, so it is closed: its header only, its rows when it is opened
        # (1.1.5: the map above the seasons names every episode's state, so only the accordion is looked at)
        self.assertNotIn("not aired yet", h[h.index("<section id=seasons"):])
        self.assertIn("not aired yet</span>", S.render_title(dict(P3.SERIES, episodes=eps), {}, [],
                                                       {"sonarr": {"app": "sonarr", "mode": "tiered"}}, season=2))
        self.assertIn("name='episode' value='102'", h)
        self.assertIn("value='episode-releases'", h)
        self.assertRegex(h, r"name=back value='/title\?lib=sonarr&amp;id=42&amp;season=1#r-ep-sonarr-102-[0-9a-f]{6}'")
        # the movie page has no grid, and the title's name is the page heading only (once)
        m = S.render_title(P3.TITLE, {}, [], {"radarr": {"app": "radarr"}})
        self.assertNotIn("class=seasons", m)
        self.assertEqual(m.count("<h2>" + S.mon_icon(True) + "Heat"), 0)

    def test_find_titles_and_cards(self):
        hits = [{"lib": "radarr", "item": 5, "title": "Heat <1995>", "year": 1995, "files": 1, "size": 9e9,
                 "codec": "x264"}]
        h = S.render_find("heat", [], [("Queue", "/queue?q=heat", 2), ("Upgrades", "/upgrades?q=heat", 0)],
                          {"radarr": {}}, (hits, 1))
        self.assertIn("Titles <span class=mut>(1)</span>", h)
        self.assertIn("href='/title?lib=radarr&amp;id=5'", h)
        self.assertIn("Heat &lt;1995&gt;", h)
        self.assertIn("<table class=cards><tr><td data-label='Page'", h)          # "On other pages" as cards
        self.assertIn("<p class=mut>Not replaced with worse and nothing on To fix.</p>", h)       # zero-match pages: one line
        self.assertIn("There is no audit yet", S.render_find("zzz", [], [], {}, ([], 0)))

    def test_poster_img_only_valid(self):
        S.POSTER_FN = lambda lib, item: True
        self.addCleanup(lambda: setattr(S, "POSTER_FN", lambda lib, item: False))
        self.assertIn("src='/img/radarr/5.jpg'", S.poster_img("radarr", 5))
        self.assertIn("alt=''", S.poster_img("radarr", 5))
        for lib, item in (("../x", 5), ("radarr", "5'"), ("radarr", 0), ("a b", 5)):
            self.assertEqual(S.poster_img(lib, item), "", (lib, item))

    def test_job_names_and_turn_on_limits(self):
        for n in S.JOB_ORDER + ["sweep"]:
            self.assertIn(n, S.JOB_BLURB, n)
        h = S.render_jobs({"verify": {"enabled": True}}, None)
        self.assertIn("<b title='job id: verify'>Config check</b>", h)
        for n in ("audit", "fleet", "posters", "backup-check", "plex-check"):
            self.assertTrue(S.turn_on_ok(n), n)
        for n in ("queue-clean", "sweep", "repair-imports", "plex-addedat", "media-addedat", "leaving-soon", "apply",
                  "nope", None, "audit --apply"):
            self.assertFalse(S.turn_on_ok(n), n)
            self.assertEqual(S.turn_on_form(n, "/upgrades"), "")
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "job_on", "job": "queue-clean"}, {})
        mutate, what = S.config_mutation({"section": "job_on", "job": "plex-snapshot"}, {})
        c = {}
        mutate(c)
        self.assertIs(c["service"]["jobs"]["plex-snapshot"]["enabled"], True)       # off by default: on
        mutate, _ = S.config_mutation({"section": "job_on", "job": "audit"}, {})
        c = {"service": {"jobs": {"audit": {"enabled": False, "at": "03:00"}}}}
        mutate(c)
        self.assertEqual(c["service"]["jobs"]["audit"], {"at": "03:00"})            # on by default: the key goes
        S.JOB_INFO_FN = lambda n: {"enabled": False}
        self.addCleanup(lambda: setattr(S, "JOB_INFO_FN", lambda n: None))
        e = S.empty_state("x", "y", "upgrade-report", "/upgrades")
        self.assertIn("Turn on and run now", e)
        self.assertIn("name='section' value='job_on'", e)
        self.assertNotIn("Turn on and run now", S.empty_state("x", "y", "queue-clean", "/queue"))
        S.PAGE_AUTH_FN = lambda: None
        self.assertNotIn("Turn on and run now", S.empty_state("x", "y", "upgrade-report", "/upgrades"))
        self.assertEqual(S.turn_on_back("/upgrades"), "/upgrades")
        self.assertEqual(S.turn_on_back("https://evil/"), "/settings?tab=schedule")

    def test_new_jobs_are_read_only(self):
        for n in ("posters", "backup-check"):
            self.assertIn(n, S.RUN_NOW)
            self.assertNotIn("--apply", S.JOB_ARGS[n])
            self.assertIn(n, T.UI_EXTRA_CMDS)

    def test_check_words(self):
        self.assertEqual(S.check_words("recycle-bin"), "Recycle Bin")
        self.assertEqual(S.check_words("IndexerStatusCheck"), "Indexers failing")
        self.assertEqual(S.check_words("SomeNewThingCheck"), "Some new thing")
        self.assertEqual(S.check_words("odd one"), "odd one")
        self.assertIn("<span title='recycle-bin'>Recycle Bin</span>", S.check_words_html("recycle-bin"))
        h = S._findings_table([{"sev": "danger", "check": "<x>", "msg": "m"}])
        self.assertIn("&lt;x&gt;", h)
        self.assertIn("<th><span class=sr>severity</span></th>", h)

    def test_sort_pills_and_srts(self):
        head = ("<tr>" + S.sort_th("download", "download", "download", "asc", lambda k, d: f"/queue?sort={k}&dir={d}")
                + S.sort_th("library", "library", None, "asc", lambda k, d: f"/queue?sort={k}&dir={d}") + "</tr>")
        h = S.cardify(f"<table>{head}<tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></table>")
        self.assertIn("<div class='qf sortp'><span class=mut>Sort:</span>", h)
        # one row: nothing to sort, so no Sort: row (round 26, QC-6)
        self.assertNotIn("sortp", S.cardify(f"<table>{head}<tr><td>a</td><td>b</td></tr></table>"))
        self.assertIn("aria-current=page>Download <span aria-hidden=true>▲</span></a>", h)
        h = S.cardify("<table><tr><th>item <span class=srts>· sort by x</span></th></tr><tr><td>1</td></tr></table>")
        self.assertIn("data-label='Item'", h)

    def test_now_playing_strip_and_warning(self):
        np = {"plex": True, "users": 2, "sessions": [{"kind": "movie", "title": "Heat <x>", "year": 1995},
                                                     {"kind": "episode", "title": "Bluey", "season": 1, "episode": 4}]}
        h = S.now_playing_html(np)
        self.assertIn("Heat &lt;x&gt; (1995)", h)
        self.assertIn("Bluey S01E04", h)
        self.assertIn("2 people watching", h)
        self.assertEqual(S.now_playing_html(None), "")
        self.assertEqual(S.now_playing_html({"plex": False}), "")
        S.NOW_PLAYING_FN = lambda wait=False: {"plex": True, "sessions": [{"title": "Heat", "year": 1995}]}
        self.addCleanup(lambda: setattr(S, "NOW_PLAYING_FN", lambda wait=False: None))
        body = "<h2>Delete the file?</h2><p>x</p>"
        w = S.with_playing_warning(body, {"do": "delete-file", "title": "Heat (1995)"})
        self.assertIn("Playing on Plex right now", w)
        self.assertTrue(w.index("Playing") > w.index("</h2>"))
        self.assertEqual(S.with_playing_warning(body, {"do": "search", "title": "Heat"}), body)
        self.assertEqual(S.with_playing_warning(body, {"do": "rename", "title": "Other"}), body)

    def test_playing_warning_with_each_buttons_own_title(self):
        # what the buttons send: Copies' delete, a season pack's, an episode's, a series named with its year
        S.NOW_PLAYING_FN = lambda wait=False: {"plex": True, "sessions": [
            {"kind": "movie", "title": "Alpha", "year": 1995},
            {"kind": "episode", "title": "Bravo", "year": 2015, "season": 2, "episode": 1},
            {"kind": "episode", "title": "Charlie (2004)", "season": 1, "episode": 1}]}
        names = {("films", 1): "Alpha (1995)", ("shows", 2): "Bravo (2010)", ("shows", 3): "Charlie (2004) (2004)"}
        was = S.TITLE_NAME_FN
        S.TITLE_NAME_FN = lambda lib, item: names.get((lib, int(item)))
        self.addCleanup(lambda: (setattr(S, "NOW_PLAYING_FN", lambda wait=False: None), setattr(S, "TITLE_NAME_FN", was)))
        body = "<h2>Delete the file?</h2><p>x</p>"
        for lib, item, title in (("films", "1", "Alpha (1995) in films"), ("shows", "2", "Bravo \u00b7 S02E01"),
                                 ("shows", "2", "Bravo S02"), ("shows", "3", "Charlie (2004) \u00b7 S01E01"),
                                 ("gone", "9", "Alpha (1995)")):
            w = S.with_playing_warning(body, {"do": "delete-file", "instance": lib, "item": item, "title": title})
            self.assertIn("Playing on Plex right now", w, title)
        self.assertEqual(S.with_playing_warning(body, {"do": "delete-file", "instance": "films", "item": "7",
                                                       "title": "Delta in films"}), body)
        np = S.NOW_PLAYING_FN()
        self.assertTrue(S.playing_now(np, "Bravo", 2010))        # an episode's session has the episode's own year
        self.assertFalse(S.playing_now(np, "Alpha", 2020))       # another movie of the same name

    def test_wanted_page(self):
        d = {"instance": "radarr", "app": "radarr", "page": 1, "page_size": 50, "at": "2026-12-08T10:00:00",
             "errors": ["calendar: <boom>"],
             "missing": {"total": 120, "rows": [{"item": 2, "title": "Hacksaw <R>", "year": 2016, "date": "2017-02-01",
                                                 "kind": "digital"}]},
             "cutoff": {"total": 0, "rows": []}, "calendar": [],
             "collections": [{"collection": "Fast", "have": 1, "missing": [{"title": "Fast Six", "year": 2013}]}]}
        libs = {"radarr": {"app": "radarr", "mode": "tiered"}}
        h = S.render_wanted(d, "radarr", ["radarr", "sonarr"], libs)
        self.assertIn("Hacksaw &lt;R&gt;", h)
        self.assertNotIn("calendar: &lt;boom&gt;", h)                       # on its own tab
        self.assertIn("calendar: &lt;boom&gt;", S.render_wanted(d, "radarr", ["radarr", "sonarr"], libs, tab="calendar"))
        self.assertIn("value='search'", h)
        self.assertRegex(h, r"name=back value='/wanted\?lib=radarr#r-w-radarr-2-")
        self.assertIn("Page 1 of 3", h)
        self.assertIn("href='/wanted?lib=radarr&amp;tab=gaps'", h)               # the lists are tabs
        h = S.render_wanted(d, "radarr", ["radarr", "sonarr"], libs, tab="gaps")
        self.assertIn("Fast Six (2013)", h)
        self.assertNotIn("Hacksaw", h)
        assert_scripts_ok(self, h)
        h = S.render_wanted(d, "radarr", ["radarr", "sonarr"], libs, tab="cutoff")
        self.assertIn("<a href='/wanted?lib=radarr&amp;tab=cutoff' aria-current=page>Below cutoff", h)
        self.assertEqual(S.act_back("/wanted?lib=radarr&tab=cutoff&page=2"), "/wanted?lib=radarr&tab=cutoff&page=2")
        self.assertEqual(S.act_back("/wanted?all=1"), "/wanted?all=1")
        self.assertEqual(S.act_back("/wanted?lib=radarr&tab=x"), "/fix")
        today = datetime.date.today()
        cal = dict(d, calendar=[{"item": 7, "title": "Soon", "date": today.isoformat()},
                                {"item": 8, "title": "Later", "date": (today + datetime.timedelta(days=3)).isoformat()}])
        h = S.render_wanted(None, None, ["radarr", "sonarr"], libs, every=[("radarr", cal), ("sonarr", "boom <x>")],
                            tab="calendar")
        self.assertIn("<tr class='day today'>", h)                                # grouped by day, today marked
        self.assertLess(h.index("Soon"), h.index("Later"))
        self.assertIn("sonarr didn't answer: <span class=errp>boom &lt;x&gt;</span>", h)
        self.assertIn("All libraries</a>", h)
        h = S.render_wanted(None, None, ["radarr"], libs)
        self.assertIn("Pick a library", h)

    def test_backup_section(self):
        rep = S.clean_backup_check({"at": "2026-12-08T07:40:00", "instances": {
            "radarr": {"backup": "r.zip", "ok": True, "made": "2026-12-07T03:00:00", "age_days": 1.2, "size": 10},
            "sonarr": {"backup": "s.zip", "ok": False, "result": ["database disk image is malformed <x>"],
                       "age_days": 30}}})
        h = S.render_backup_check(rep)
        self.assertIn("reads back fine", h)
        self.assertIn("malformed &lt;x&gt;", h)
        self.assertIn("No backup check yet", S.render_backup_check(None))

    def test_queue_order_and_words(self):
        rep = {"at": "2026-12-08T10:00:00", "rows": [
            {"instance": "radarr", "downloadId": "a", "title": "A", "category": "stalled"},
            {"instance": "radarr", "downloadId": "b", "title": "B", "category": "needs_you"}]}
        h = S.render_queue(rep, "removals are off", ["x"])
        self.assertLess(h.index(">Needs you"), h.index(">Stalled"))
        self.assertIn("That run removed nothing.", h)
        self.assertIn(f"<tr id='{S.row_id('q', 'radarr', 'b')}'>", h)

    def test_search_titles(self):
        S.TITLE_NAME_FN = lambda lib, item: "Heat (1995)" if (lib, item) == ("radarr", 5) else None
        self.addCleanup(lambda: setattr(S, "TITLE_NAME_FN", lambda lib, item: None))
        self.assertEqual(S.search_key_label("radarr:5:"), "Heat (1995)")
        self.assertEqual(S.search_key_label("radarr:9:"), "a title not in the last audit (radarr, id 9)")       # never the raw key
        rep = {"at": "x", "give_up": [{"key": "radarr:5:", "lane": "x265", "streak": 9}], "snoozed": []}
        h = S.render_search(rep, None, {"radarr": {"app": "radarr", "mode": "tiered"}})
        self.assertIn("Heat (1995)", h)
        self.assertNotIn("<code>radarr:5:</code>", h)        # no raw key

    def test_contrast(self):
        # the palette's ratios are checked in test_ink_arc; the primary button is the emerald accent with ink text
        self.assertIn("--pri:var(--accent)", S.CSS)
        self.assertGreaterEqual(contrast("#04130b", "#2ec478"), 4.5)
        h = S.page("Status", "")
        self.assertIn("<a class=skip href='#main'>", h)
        self.assertIn("<main id=main tabindex=-1><div class=toolbar><h1>", h)
        f = S.filter_bar("/queue", {}, {"radarr"}, ["a"])
        for i in ("fq", "flib", "fkind"):
            self.assertIn(f"<label class=sr for={i}>", f)
            self.assertIn(f"id={i}", f)

    def test_words(self):
        self.assertEqual(S.FIX_AREAS["drift"], "Edits in Radarr or Sonarr")
        self.assertEqual(S.FIX_AREAS["usenet"], "Usenet · SABnzbd, NZBGet")
        self.assertEqual(S.FIX_AREAS["requests"], "Requests not in your media server yet")
        words = " ".join(k for k, _ in S.GLOSSARY)
        for w in ("Leaving Soon", "Skip in upgrade search", "Variants", "Cutoff", "Stage", "Read only and Managed", "Cross-seed",
                  "Strike", "Quarantine", "Low quality", "Overlay", "TRaSH", "Mover and parity", "x265 and x264"):
            self.assertIn(w, words)
        help_page = S.render_help()
        for gid in ("cross-seed", "strike", "upgrade-search", "read-only-and-managed"):
            self.assertIn(f"<dt id='{gid}'>", help_page)
        self.assertIn("href='/help#strike'", S.gloss_link("strikes", "strike"))
        self.assertEqual(S.gloss_link("x", "nope"), "x")
        d = {"libraries": [{"instance": "a", "app": "radarr", "mode": "tiered", "live": None},
                           {"instance": "b", "app": "radarr", "mode": "tiered", "live": None}]}
        h = S.render_profiles(d)
        # 1.1.0 review 2: how staging works sits inside each library's "Stage a profile setting" fold. 1.1.2: one
        # library's card a page (the other one is a line under "Other libraries")
        self.assertEqual(h.count("Each form changes one setting"), 1)


# --------------------------------------------------------------------------------------------- service + HTTP
class ServiceExtras(P3.Base):
    def test_find_index_and_title_name(self):
        P3.snap(self.sd, {"radarr": [{"item": 5, "title": "Heat", "year": 1995, "size": 9e9, "codec": "x264"},
                                     {"item": 5, "title": "Heat", "year": 1995, "size": 1e9},
                                     {"item": 6, "title": "Heathers", "year": 1988}],
                          "sonarr": [{"item": 42, "title": "Bluey", "year": 2018}]})
        hits, total = self.svc.find_titles("heat")
        self.assertEqual(total, 2)
        self.assertEqual(hits[0]["title"], "Heat")                 # the exact name first
        self.assertEqual(hits[0]["files"], 2)
        self.assertEqual(self.svc.find_titles("")[1], 0)
        self.assertEqual(self.svc.title_name("radarr", 5), "Heat (1995)")
        self.assertIsNone(self.svc.title_name("radarr", 99))

    def test_wanted_validation_and_cache(self):
        out = {"instance": "radarr", "app": "radarr", "page": 1, "missing": {"total": 0, "rows": []}}
        self.fake(out)
        for lib, p in (("nope", 1), ("radarr", 0), ("radarr", 99999), (None, 1)):
            with self.assertRaises(ValueError):
                self.svc.wanted(lib, p)
        self.assertEqual(self.ran, [])
        self.assertEqual(self.svc.wanted("radarr", 1)["app"], "radarr")
        self.svc.wanted("radarr", 1)
        self.assertEqual(len(self.ran), 1)                         # cached
        self.assertIn("wanted", self.ran[0])
        self.assertIn("--instance=radarr", self.ran[0])
        self.fake(dict(out, instance="sonarr"))
        with self.assertRaises(RuntimeError):
            self.svc.wanted("radarr", 2)

    def test_poster_bytes_strict(self):
        d = os.path.join(self.sd, "posters", "radarr")
        os.makedirs(d)
        with open(os.path.join(d, "5.jpg"), "wb") as fh:
            fh.write(JPEG)
        with open(os.path.join(d, "6.jpg"), "wb") as fh:
            fh.write(b"<svg onload=alert(1)>")
        with open(os.path.join(d, "7.jpg"), "wb") as fh:
            fh.write(JPEG + b"\x00" * T.POSTER_MAX)
        os.symlink(os.path.join(d, "5.jpg"), os.path.join(d, "8.jpg"))
        self.assertEqual(self.svc.poster_bytes("radarr", "5"), (JPEG, "image/jpeg"))
        for lib, item in (("radarr", "6"), ("radarr", "7"), ("radarr", "8"), ("radarr", "9"), ("nope", "5"),
                          ("../radarr", "5"), ("radarr", "05"), ("radarr", "5.jpg")):
            self.assertIsNone(self.svc.poster_bytes(lib, item), (lib, item))
        self.assertTrue(self.svc.poster_exists("radarr", "5"))
        self.assertFalse(self.svc.poster_exists("radarr", "8"))

    def test_now_playing_cached_and_off_without_plex(self):
        self.assertIsNone(self.svc.now_playing(wait=True))
        self.svc.cfg["plex"] = {"url": "http://plex.invalid"}
        calls = []

        def run(args):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps({"plex": True, "sessions": [], "users": 0}), "")
        self.svc.np_runner = run
        self.assertEqual(self.svc.now_playing(wait=True)["plex"], True)
        self.svc.now_playing(wait=True)
        self.assertEqual(len(calls), 1)
        self.assertIn("now-playing", calls[0])

    def test_commands_sent(self):
        j = os.path.join(self.sd, "journals")
        os.makedirs(j, exist_ok=True)
        now = self.svc.clock()
        with open(os.path.join(j, "actions-20261208.jsonl"), "w") as fh:
            for r in ({"at": now.isoformat(), "instance": "radarr", "item": 5, "what": "Search: Heat", "phase": "attempt"},
                      {"at": now.isoformat(), "instance": "radarr", "item": 5, "what": "Search: Heat", "phase": "ok"},
                      {"at": (now - datetime.timedelta(hours=9)).isoformat(), "instance": "radarr", "item": 6,
                       "what": "Search: Old", "phase": "ok"}):
                fh.write(json.dumps(r) + "\n")
        sent = self.svc.commands_sent()
        self.assertIn(("radarr", 5), sent)
        self.assertNotIn(("radarr", 6), sent)


class PosterBoxes(unittest.TestCase):
    def test_list_and_title_posters_and_their_fallback(self):
        with mock.patch.object(S, "POSTER_FN", lambda lib, item: item == 5):
            small = S.poster_box("radarr", 5, "Clean <Tree>")
            big = S.poster_box("radarr", 5, "Clean <Tree>", True)
            none = S.poster_box("radarr", 6, "The Clean Tree")
            bad = S.poster_box("../x", 5, "Clean Tree")
        self.assertIn("src='/img/radarr/5.jpg' alt='' width=32 height=48", small)      # decoration beside the link
        self.assertIn("alt='Poster: Clean &lt;Tree&gt;' width=120 height=180", big)
        self.assertEqual(none, "<span class='pst ph' aria-hidden=true>CT</span>")      # same box, initials
        self.assertNotIn("<img", bad)
        css = S.CSS if hasattr(S, "CSS") else ""
        if css:
            self.assertIn(".tw>.pst{width:32px;height:48px}", css)
            self.assertNotIn("font-size:10px}.tw>.pst", css)


class Http(D.HttpBase):
    set_password = SC.Page.set_password
    fake_runner = SC.Page.fake_runner
    html = P3.Http.html

    def start(self, token=None, **service):
        super().start(token, **service)
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        p = mock.patch.object(S.Handler, "_slow_wrong", staticmethod(lambda *a: None))
        p.start()
        self.addCleanup(p.stop)
        self.fake_runner()

    def test_img_route(self):
        self.start()
        sd = self.svc.state_dir
        d = os.path.join(sd, "posters", "radarr")
        os.makedirs(d)
        with open(os.path.join(d, "5.jpg"), "wb") as fh:
            fh.write(JPEG)
        with open(os.path.join(sd, "secret.jpg"), "wb") as fh:
            fh.write(JPEG)
        code, body, h = self.req("GET", "/img/radarr/5.jpg")
        self.assertEqual(code, 200)
        self.assertEqual(body, JPEG)
        self.assertEqual(h["Content-Type"], "image/jpeg")
        for bad in ("/img/radarr/6.jpg", "/img/nope/5.jpg", "/img/../secret.jpg", "/img/radarr/../../secret.jpg",
                    "/img/radarr/%2e%2e/5.jpg", "/img/radarr/05.jpg", "/img/radarr/5.png", "/img/radarr/5.jpg/x",
                    "/img/radarr/-5.jpg", "/img/", "/img/radarr/5"):
            self.assertEqual(self.req("GET", bad)[0], 404, bad)
        csp = h.get("Content-Security-Policy", "")
        if csp:
            self.assertIn("img-src 'self'", csp)
        with open(os.path.join(d, "7.jpg"), "wb") as fh:
            fh.write(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
        code, body, h = self.req("GET", "/img/radarr/7.jpg")
        self.assertEqual((code, h["Content-Type"]), (200, "image/webp"))

    def no_wanted(self):
        """/wanted starts one arrtool per library; these tests answer for them, so nothing runs or reaches a network"""
        real = self.svc.explain_runner
        self.svc.explain_runner = lambda a: (subprocess.CompletedProcess(a, 2, "", "STOP: no arr in this test\n")
                                             if "wanted" in a else real(a))

    def test_wanted_route_and_nav(self):
        self.start()
        ck = self.set_password()
        self.no_wanted()
        code, body, _ = self.req("GET", "/wanted", ck)
        self.assertEqual(code, 200)
        self.assertIn("tab for its whole list, page by page", body.decode())
        self.assertIn(("/wanted", "Wanted"), S.NAV)
        seen = []

        def run(args):
            seen.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps({
                "instance": "radarr", "app": "radarr", "page": 1, "page_size": 50, "errors": [],
                "missing": {"total": 1, "rows": [{"item": 5, "title": "Heat", "year": 1995}]},
                "cutoff": {"total": 0, "rows": []}, "calendar": [], "collections": []}) + "\n", "")
        self.svc.explain_runner = run
        page = self.req("GET", "/wanted?lib=radarr", ck)[1].decode()
        self.assertIn("Heat (1995)", page)
        self.assertEqual(len(seen), 1)
        self.assertEqual(self.req("GET", "/wanted?lib=../x", ck)[0], 200)
        self.assertEqual(len(seen), 1)                              # an unknown library never runs arrtool
        code, _, h = self.req("POST", "/act", self.html(ck), {"do": "search", "instance": "radarr", "item": "5",
                                                              "back": "/wanted?lib=radarr#r-w-radarr-5-abc123"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/wanted?lib=radarr&msg="), h["Location"])
        self.assertTrue(h["Location"].endswith("#msg"), h["Location"])        # lands on the result
        code, _, h = self.req("POST", "/act", self.html(ck), {"do": "search", "instance": "radarr", "item": "5",
                                                              "back": "/queue#<script>"})
        self.assertNotIn("script", h["Location"])

    def test_turn_on_and_run_now(self):
        self.start()
        ck = self.set_password()
        form = {"section": "job_on", "job": "upgrade-report", "back": "/upgrades"}
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        self.assertEqual(code, 200)                                # the confirm page first
        self.assertIn("Turn on the Upgrade report job", body.decode())
        code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, confirmed="1"))
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/upgrades?msg="), h["Location"])
        self.assertIn("upgrade-report", self.svc.queue + ([self.svc.running] if self.svc.running else []))
        with open(self.svc.config_path) as fh:
            jobs = (json.load(fh).get("service") or {}).get("jobs") or {}
        self.assertNotIn("enabled", jobs.get("upgrade-report") or {})     # on by default: the "off" is taken out
        for job in ("queue-clean", "plex-addedat", "leaving-soon", "repair-imports"):
            code, _, h = self.req("POST", S.CONFIG_POST, self.html(ck), dict(form, job=job, confirmed="1"))
            self.assertEqual(code, 303)
            self.assertIn("error=", h["Location"], job)
        self.assertNotIn("queue-clean", self.svc.queue)

    def test_no_keys_in_pages(self):
        self.start()
        ck = self.set_password()
        P3.snap(self.svc.state_dir, {"radarr": [{"item": 5, "title": "Heat", "year": 1995}]})
        self.no_wanted()
        for path in ("/find?q=heat", "/wanted", "/fleet", "/", "/system/tasks", "/settings?tab=schedule"):
            body = self.req("GET", path, ck)[1].decode()
            self.assertNotIn(KEY, body, path)
            assert_scripts_ok(self, body, path)
            self.assertNotIn("X-Api-Key", body, path)


class PostersFillFast(unittest.TestCase):
    """1.0.5: a big library had to wait weeks at 300 a night, and weekly refreshes ate the nightly share"""

    def test_defaults(self):
        self.assertEqual(T.POSTER_RUN_MAX, 5000)
        self.assertEqual(T.POSTER_REFRESH_MAX, 300)
        self.assertEqual(T.POSTER_MAX_AGE, 30 * 86400)

    def test_schedule_field_and_job_args(self):
        import service as S
        h = S.posters_night_cell({"per_night": 800})
        self.assertIn("name=po_per_night", h)
        self.assertIn("value='800'", h)
        self.assertIn("every poster in two nights", h)
        self.assertTrue(S._poster_night_ok(800))
        for bad in (0, 5001, "800", True, 1.5):
            self.assertFalse(S._poster_night_ok(bad), bad)


if __name__ == "__main__":
    unittest.main()
