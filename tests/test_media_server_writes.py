"""Media-server writes, their undo and their reads: each test is one failure mode. Offline fakes only.
Run: python3 -m unittest discover -s tests -v"""
import copy, datetime, io, json, os, re, shutil, sys, tempfile, unittest, urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AF  # noqa: E402
import test_leaving_soon as LS  # noqa: E402
import test_ui as U  # noqa: E402
import test_media_servers as MS  # noqa: E402
import test_title_commands as P2  # noqa: E402
import test_settings as ST  # noqa: E402
import test_safe_commands as SCm  # noqa: E402
import test_title_page as P3  # noqa: E402


def journal_rows(d, rows, name="actions-20261207.jsonl"):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "a") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def fake_svc(state_dir, cfg=None):
    svc = type("Svc", (), {})()
    svc.state_dir = state_dir
    svc.cfg = cfg or {}
    svc.clock = lambda: datetime.datetime(2026, 12, 7, 12, 0)
    return svc


class FixUndoRoundTrip(unittest.TestCase):
    """1: every field fix's Undo from fix_recent is accepted by _fix_act_args (mm-* must not send target=1)"""
    def test_every_field_action(self):
        for do, spec in T.FIX_FIELD_ACTIONS.items():
            tmp = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, tmp, True)
            prow = do in T.FIX_PROWLARR_ACTIONS
            inst = "" if prow else "tv"
            before = next(a for a in spec[3] if not T._same_typed(a, spec[2]))
            journal_rows(os.path.join(tmp, "journals"), [{"at": "2026-12-07T10:00:00", "phase": "ok", "what": "w",
                                                          "fix": {"do": do, "instance": inst, "target": 1, "name": "n",
                                                                  "field": spec[1], "before": before,
                                                                  "after": spec[2]}}])
            svc = fake_svc(tmp, {"instances": {"tv": {"app": "sonarr"}}})
            u = S.Service.fix_recent(svc)[0]["undo"]
            self.assertIsInstance(u, dict, do)
            f = {k: v for k, v in u.items() if k != "label"}
            args, _ = S.Service._fix_act_args(svc, f, do)
            self.assertIn(f"--value={S.fix_undo_value(before)}", args, do)
            if do in T.FIX_NO_TARGET_ACTIONS:
                self.assertFalse(any(a.startswith("--target") for a in args), do)
            else:
                self.assertIn("--target=1", args, do)


class FixReadBackFailedNoUndo(unittest.TestCase):
    """8: a fix whose read back failed gets no Undo"""
    def test_no_undo(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        fx = {"do": "indexer-disable", "instance": "", "target": 5, "name": "Slow", "field": "enable",
              "before": True, "after": False}
        journal_rows(os.path.join(tmp, "journals"), [
            {"at": "2026-12-07T10:00:00", "phase": "attempt", "fix": fx},
            {"at": "2026-12-07T10:00:01", "phase": "ok", "fix": fx, "what": "w"},
            {"at": "2026-12-07T10:00:02", "phase": "error", "error": "read back", "fix": fx}])
        out = S.Service.fix_recent(fake_svc(tmp))
        self.assertIsNone(out[0]["undo"])
        self.assertIn("not read back", out[0]["why"])


class UndoValueFromJournal(unittest.TestCase):
    """23: --value (an Undo) only when it is the latest journaled before for that record and action"""
    setUp, run_act, journal = AF.ActFix.setUp, AF.ActFix.run_act, AF.ActFix.journal

    def test_value_must_be_journaled(self):
        self.prowlarr.fail_test = set()                                                # it passes Prowlarr's own test
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-priority", target="5", value="7")               # never journaled
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 25)
        self.run_act(do="indexer-priority", target="5")                                # the button: 25 -> 50
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-priority", target="5", value="7")               # not the old value
        self.run_act(do="indexer-priority", target="5", value="25")                    # the Undo
        self.assertEqual(self.prowlarr.records["/indexer/5"]["priority"], 25)

    def test_mm_undo(self):
        self.run_act(do="mm-propers", instance="rad")
        with self.assertRaises(T.Abort):
            self.run_act(do="mm-propers", instance="rad", value="doNotUpgrade")
        self.run_act(do="mm-propers", instance="rad", value="preferAndUpgrade")
        self.assertEqual(self.rad.records["/config/mediamanagement/1"]["downloadPropersAndRepacks"],
                         "preferAndUpgrade")


class LeavingSoonOwnerItems(LS.Base):
    """2: a candidate the owner already put in the collection is the owner's: never taken out, never unmonitored"""
    def test_owner_added_candidate_is_left_alone(self):
        self.plex.collections["700"] = {"title": "Leaving Soon", "section": "1", "smart": False, "members": ["12"]}
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.plex.members("Leaving Soon", "1"), {"11", "12"})
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:102"]
        self.assertEqual(e["status"], "owner")
        self.assertIn("put there by you", out)
        self.seerr[("movie", 102)] = {"last": LS.NOW - LS.DAY, "by": {"bob"}}      # no longer a candidate
        rc, out = self.run_ls(apply=True)
        self.assertIn("12", self.plex.members("Leaving Soon", "1"), out)             # still the owner's
        self.assertFalse(any(w[0] == "DELETE" for w in self.plex.writes))
        self.plex.collections["700"]["members"].remove("12")                         # the owner takes it out
        self.seerr.pop(("movie", 102))
        self.run_ls(apply=True)
        self.assertNotIn("12", self.plex.members("Leaving Soon", "1"))               # held, not added back


class TitlePlexRows(P3.Base):
    """3: /title shows only Plex rows for this title (library, or title + year + section kind); never name-only"""
    def test_name_only_rows_are_not_this_title(self):
        U.wj(os.path.join(self.sd, "plex-check.json"), {"at": "x", "sections": [
            {"key": "1", "type": "movie", "title": "Movies"}, {"key": "2", "type": "show", "title": "TV"}],
            "missing": [{"instance": "radarr", "title": "Heat", "year": 1995, "path": "/m/h.mkv"},
                        {"instance": "radarr-4k", "title": "Heat", "year": 1995, "path": "/m4/h.mkv"}],
            "unmatched": [{"section": "Movies", "section_key": "1", "title": "Heat", "year": 1986, "rk": "11"},
                          {"section": "TV", "section_key": "2", "title": "Heat", "year": 1995, "rk": "12"},
                          {"section": "Movies", "section_key": "1", "title": "Heat", "rk": "13"},
                          {"section": "Movies", "section_key": "1", "title": "Heat", "year": 1995, "rk": "14"}]})
        ctx = self.svc.title_context("radarr", 5, "Heat", 1995, "radarr")
        self.assertEqual(sorted(str(r.get("rk") or r.get("path")) for r in ctx["plex"]), ["/m/h.mkv", "14"])
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        html = S.render_title(P3.TITLE, ctx, [], P3.TitleRender.LIBS, {})
        self.assertIn("name='rk' value='14'", html)
        for rk in ("11", "12", "13"):
            self.assertNotIn(f"name='rk' value='{rk}'", html)


class TitleMediaServerRows(P3.Base):
    """1.3.0 (M7-1): the title page showed only Plex's rows; Jellyfin's and Emby's by the same rule, each with its Refresh"""
    def test_jellyfin_and_emby_rows(self):
        a, b, c = "a" * 32, "b" * 32, "c" * 32
        rep = {"sections": [{"key": "1", "type": "movie", "title": "Movies"}],
               "missing": [{"instance": "radarr", "title": "Heat", "year": 1995, "path": "/m/h.mkv"},
                           {"instance": "radarr-4k", "title": "Heat", "year": 1995, "path": "/m4/h.mkv"}],
               "watched_lost": [{"section_key": "1", "title": "Heat", "year": 1995, "rk": a},
                                {"section_key": "1", "title": "Heat", "year": 1986, "rk": b}],
               "unmatched": [{"section_key": "1", "title": "Heat", "year": 1995, "rk": c}]}
        U.wj(os.path.join(self.sd, T.MS_CHECK_REPORT), {"servers": {
            "jellyfin": rep, "emby": {"error": "no answer", "last": {"missing": rep["missing"][:1]}}}})
        self.svc.cfg = dict(self.svc.cfg, jellyfin={"url": "http://jf"}, emby={"url": "http://emby"})
        ctx = self.svc.title_context("radarr", 5, "Heat", 1995, "radarr")
        self.assertEqual([r["kind"] for r in ctx["ms"]["jellyfin"]], ["missing", "unmatched", "watched_lost"])
        self.assertEqual([r["path"] for r in ctx["ms"]["emby"]], ["/m/h.mkv"])
        self.assertEqual(ctx["plex"], [])
        S.PAGE_AUTH_FN = lambda: "password"
        self.addCleanup(lambda: setattr(S, "PAGE_AUTH_FN", lambda: None))
        html = S.render_title(P3.TITLE, ctx, [], P3.TitleRender.LIBS, {})
        self.assertIn("<h3>Jellyfin</h3><ul><li>not in Jellyfin: /m/h.mkv</li>", html)
        self.assertIn("<h3>Emby</h3><ul><li>not in Emby: /m/h.mkv</li>", html)
        self.assertIn(f"name='rk' value='{a}'", html)
        for rk in (b, c):                                    # another film's; and a Refresh doesn't match an item
            self.assertNotIn(f"name='rk' value='{rk}'", html)


class MSAmbiguousIds(MS.Base):
    """4: a provider key that matches several items is never written (date fix) or picked (Leaving Soon);
    media-check lists the titles that share an id. 27/46: episode identity and the lighter episode query."""
    def setUp(self):
        super().setUp()
        up = MS.NOW - MS.DAY
        self.radarr.items = [{"id": 1, "title": "Alpha", "year": 1999, "tmdbId": 100,
                              "added": MS.iso(MS.NOW - 900 * MS.DAY)}]
        self.radarr.history = [MS.ev("downloadFolderImported", 1, MS.NOW - 400 * MS.DAY)]
        self.upgrade(self.radarr, 1, up)
        self.a = self.ms.movie(11, "Alpha", 100, up + 120)
        self.a2 = self.ms.movie(12, "Alpha (fan edit)", 100, up + 120)

    def test_date_fix_counts_items_without_ids(self):
        """32"""
        x = self.ms.movie(13, "Loose", 0, MS.NOW - MS.DAY)
        self.ms.items[x]["ProviderIds"] = {}
        rc, out = self.run_cmd("media-addedat")
        self.assertIn("1: movie(s) with no tmdb/imdb id in Jellyfin library Movies (never matched", out)

    def test_date_fix_skips_an_ambiguous_id(self):
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertFalse([w for w in self.ms.writes if w[1].startswith("/Items/")], out)
        self.assertIn("ambiguous: 2 items share this id", out)
        with open(os.path.join(self.cfg["state_dir"], "jellyfin-addedat-report.json")) as fh:
            self.assertIn("ambiguous: 2 items share this id", fh.read())

    def test_leaving_soon_section_marks_shared_series(self):
        s1 = self.ms.series(51, "The Traitors (UK)", 428163)
        s2 = self.ms.series(52, "The Traitors (US)", 428163)
        self.ms.series(53, "Other", 7)
        mc = T.MediaServerClient("jellyfin", self.cfg["jellyfin"])
        sec = T.ms_ls_section(mc, {"key": MS.LIB_T, "type": "show"})
        self.assertEqual(sec["tvdb:428163"]["ambiguous"], 2)
        self.assertEqual(sorted(sec["tvdb:428163"]["rks"]), sorted([s1, s2]))
        self.assertEqual(sec["tvdb:7"]["rk"], MS.hexid(53))
        p = {"tvdb:428163": sec["tvdb:428163"]}
        with mock.patch.object(T, "_overlay_variant", lambda *a, **k: None):
            ok, why, _ = T.ls_judge(None, "sonarr", "sonarr", {"tvdbId": 428163, "monitored": True,
                                                              "statistics": {"episodeFileCount": 3}},
                                    {}, {}, p, None, None, MS.NOW, 365)
        self.assertFalse(ok)
        self.assertEqual(why, "ambiguous: 2 items share this id")

    def test_media_check_lists_shared_ids_and_episode_keys(self):
        s1 = self.ms.series(51, "The Traitors (UK)", 428163)
        self.ms.series(52, "The Traitors (US)", 428163)
        e = self.ms.episode(61, s1, 1, 3, MS.NOW - 9 * MS.DAY)
        self.ms.items[e]["ProviderIds"] = {}                               # no episode tvdb id (most Jellyfin)
        self.ms.items[e]["IndexNumberEnd"] = 4                             # a double episode
        mc = T.MediaServerClient("jellyfin", self.cfg["jellyfin"])
        secs, files, items = T.ms_library(mc, {})
        ep = next(x for x in items if x["rk"] == e)
        self.assertEqual(ep["ids"], ["tvdb:428163:1:3", "tvdb:428163:1:4"])
        self.assertEqual({x["id"] for x in mc.shared_ids}, {"tmdb:100", "tvdb:428163"})
        eq = [r for r in self.ms.requests if "IncludeItemTypes=Episode" in r and "StartIndex" in r]
        self.assertTrue(eq and not any("MediaSources" in r for r in eq), eq)
        rc, out = self.run_cmd("media-check")
        self.assertIn("sharing one provider id", out)
        self.assertIn("The Traitors (UK)", out)


class MSDateWrite(MS.Base):
    """5: the item is read with Fields; a read back where another field changed stops the run.
    10: undo writes back the exact DateCreated string (fractional seconds)"""
    def setUp(self):
        super().setUp()
        up = MS.NOW - MS.DAY
        self.radarr.items = [{"id": i, "title": t, "year": 1999, "tmdbId": tm, "added": MS.iso(MS.NOW - 900 * MS.DAY)}
                             for i, t, tm in ((1, "Alpha", 100), (2, "Bravo", 200))]
        self.radarr.history = [MS.ev("downloadFolderImported", i, MS.NOW - 400 * MS.DAY) for i in (1, 2)]
        self.upgrade(self.radarr, 1, up)
        self.upgrade(self.radarr, 2, up + 60)
        self.a = self.ms.movie(11, "Alpha", 100, up + 120)
        self.b = self.ms.movie(21, "Bravo", 200, up + 180)

    def test_fields_and_stop_on_a_cleared_field(self):
        orig = self.ms.handle

        def clears(method, path, q, h, b):
            code, ans = orig(method, path, q, h, b)
            if method == "POST" and path.startswith("/Items/"):
                self.ms.items[path.split("/")[2]]["Genres"] = []           # the server cleared a field
            return code, ans
        self.ms.handle = clears
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(rc, 2, out)
        self.assertIn("Genres changed", out)
        posts = [w for w in self.ms.writes if w[1].startswith("/Items/")]
        self.assertEqual(len(posts), 1, out)                                # stopped: the second is not written
        reads = [r for r in self.ms.requests if r.startswith("GET /Items/")]
        self.assertTrue(reads and all("Fields=" in r and "Settings" in urllib.parse.unquote(r) for r in reads))
        with open(self.journals("jellyfin-addedat-2*.jsonl")[0]) as fh:
            rows = [json.loads(x) for x in fh]
        self.assertEqual(rows[-1]["phase"], "error")
        self.assertEqual(rows[-1]["error"], "read back: Genres changed")

    def test_undo_restores_the_exact_string(self):
        raw = MS.iso(MS.NOW - MS.DAY + 120)[:19] + ".9876543Z"
        self.ms.items[self.a]["DateCreated"] = raw
        self.ms.items[self.b]["DateCreated"] = MS.iso(MS.NOW - 100)
        rc, out = self.run_cmd("media-addedat", apply=True)
        self.assertEqual(rc, 0, out)
        self.assertNotEqual(self.ms.items[self.a]["DateCreated"], raw)
        j = self.journals("jellyfin-addedat-2*.jsonl")[0]
        rc, out = self.run_cmd("media-addedat", undo=j, apply=True)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ms.items[self.a]["DateCreated"], raw)


class DateParsing(unittest.TestCase):
    """11: server dates must have the exact shape; an explicit offset is applied, not ignored"""
    def test_ms_ts(self):
        self.assertEqual(T._ms_ts("2024-01-02T03:04:05.1234567Z"), 1704164645)
        self.assertEqual(T._ms_ts("2024-01-02T03:04:05Z"), 1704164645)
        for bad in ("2024-01-02T03:04:05", "2024-01-02T03:04:05+05:00", "2024-01-02T03:04:05.12345678Z",
                    "2024-01-02T03:04:05Zjunk", "2024-01-02 03:04:05Z", 1704164645):
            self.assertIsNone(T._ms_ts(bad), bad)

    def test_iso_ts_offsets(self):
        self.assertEqual(T._iso_ts("2024-01-02T03:04:05Z"), 1704164645)
        self.assertEqual(T._iso_ts("2024-01-02T03:04:05"), 1704164645)
        self.assertEqual(T._iso_ts("2024-01-02T08:04:05+05:00"), 1704164645)
        self.assertEqual(T._iso_ts("2024-01-01T22:04:05.5-05:00"), 1704164645)
        for bad in ("2024-01-02T03:04:05 junk", "2024-01-02T03:04:05+25:00", "nope", None):
            self.assertIsNone(T._iso_ts(bad), bad)


class ProviderIds(unittest.TestCase):
    """29: a later duplicate key (Emby "Imdb" and "IMDB") never replaces the first non-empty value"""
    def test_first_wins(self):
        self.assertEqual(T._pids({"ProviderIds": {"Imdb": "tt1", "IMDB": "tt2", "Tmdb": "", "TMDB": "5",
                                                  "Tvdb": None}}), {"imdb": "tt1", "tmdb": "5"})


class MSUserIdRedacted(MS.Base):
    """30: an error text never carries a user's id"""
    def test_404_text(self):
        mc = T.MediaServerClient("jellyfin", self.cfg["jellyfin"])
        with self.assertRaises(RuntimeError) as cm:
            mc.get(f"/Users/{MS.UID}/Items/{MS.hexid(99)}")
        self.assertNotIn(MS.UID, str(cm.exception))
        self.assertIn("/Users/<user>/Items/", str(cm.exception))
        with self.assertRaises(RuntimeError) as cm:
            mc.item(MS.hexid(99))
        self.assertNotIn(MS.UID, str(cm.exception))


class MSFixHints(MS.Base):
    """31: Jellyfin/Emby To fix rows say what that server has (no trash, Identify) and link the item's own page"""
    def test_hints(self):
        import test_container as CT
        self.radarr.items = [{"id": 1, "title": "Alpha", "year": 1999, "tmdbId": 100}]
        self.radarr.files = [{"id": 11, "movieId": 1, "path": "/data/media/movies/Alpha/Alpha.mkv",
                              "dateAdded": "2020-01-01T00:00:00Z"}]
        self.ms.movie(1, "Alpha", 100, MS.NOW - 300 * MS.DAY)
        self.ms.movie(3, "Old", 300, MS.NOW - 300 * MS.DAY, path="/media/movies/Old/old name.mkv")
        loose = self.ms.movie(4, "Loose", 0, MS.NOW - 300 * MS.DAY, path="/media/movies/L/l.mkv")
        self.ms.items[loose]["ProviderIds"] = {}
        self.run_cmd("media-check")
        svc = S.Service(self.cpath, runner=CT.FakeRunner(None), clock=CT.Clock(), notifier=lambda t, m: None)
        rows = [i for i in svc.fix_items() if i["area"] == "plex"]
        un = next(i for i in rows if "unmatched" in i["detail"])
        self.assertIn("Identify", un["fix"])
        self.assertNotIn("Match", un["fix"])
        self.assertEqual(un["ext"], [("Open in Jellyfin", f"{self.srv.url}/web/#/details?id={loose}")])
        self.assertTrue(all("trash" not in i["fix"] for i in rows), rows)
        html = S.fix_actions(un)
        self.assertIn("target=_blank", html)


class AddedAtUnreachable(unittest.TestCase):
    """43: only an unreachable Radarr/Sonarr that could feed a listed section counts as "could not be read" (a
    Readarr, or a library no section takes, never keeps the job failing)"""
    def count(self, secs, down):
        model = type("M", (), {"unreachable": down, "connect_errors": {"bookshelf": "x"},
                               "inst": lambda self, n: {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"},
                                                        "radarr-4k": {"app": "radarr"}}.get(n)})()
        with mock.patch.object(T, "plex_resolve_sections", lambda pc, conf: (copy.deepcopy(secs), [])):
            _, skipped, _ = T.plex_addedat_plan(model, {}, None, {}, {}, 2, log=lambda *a: None)
        return skipped[T.ADDEDAT_UNREACHABLE]

    def test_count(self):
        named = [{"key": "1", "title": "Movies", "type": "movie", "instances": ["radarr"], "roots": []}]
        self.assertEqual(self.count(named, ["radarr", "sonarr", "radarr-4k", "bookshelf"]), 1)
        by_path = [{"key": "1", "title": "Movies", "type": "movie", "instances": None, "roots": ["/m"]}]
        self.assertEqual(self.count(by_path, ["sonarr", "radarr-4k", "bookshelf"]), 1)      # radarr-4k only
        self.assertEqual(self.count(by_path, ["sonarr", "bookshelf"]), 0)


class DoctorMediaServers(MS.Base):
    """47: doctor reads each Jellyfin/Emby (read-only): reachable, version, sections resolved, user found"""
    def test_doctor(self):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            bad = T.doctor_media_servers(self.model())
        self.assertEqual(bad, [])
        txt = out.getvalue()
        self.assertIn("reachable (Jellyfin 10.10.3)", txt)
        self.assertIn("jellyfin.sections resolved: Movies, Shows", txt)
        self.assertIn("user found", txt)
        self.cfg["jellyfin"]["sections"] = {"Nope": ["radarr"]}
        self.write_cfg()
        with mock.patch.object(sys, "stdout", io.StringIO()):
            bad = T.doctor_media_servers(self.model())
        self.assertTrue(bad and "Nope" in bad[0])
        self.ms.users = []
        with mock.patch.object(sys, "stdout", io.StringIO()):
            self.cfg["jellyfin"]["sections"] = {"Movies": ["radarr"]}
            self.write_cfg()
            bad = T.doctor_media_servers(self.model())
        self.assertTrue(any("administrator" in b for b in bad), bad)
        self.assertEqual(self.ms.writes, [])


class PerServerFailures(MS.Base):
    """13/44: one server's failure (a missing key, a STOP) never stops the other server; watch-audit keeps the
    sources it could read"""
    def test_addedat_loop_continues(self):
        self.cfg["emby"] = dict(self.cfg["jellyfin"])
        self.write_cfg()
        seen = []

        def one(model, args, kind, conf):
            seen.append(kind)
            if kind == "jellyfin":
                T.die("jellyfin.sections: no library 'Nope'")
            return 0
        with mock.patch.object(T, "_ms_addedat_one", one):
            rc, out = self.run_cmd("media-addedat")
        self.assertEqual(seen, ["jellyfin", "emby"])
        self.assertEqual(rc, 1)
        self.assertIn("JELLYFIN ADDEDAT: stopped", out)

    def test_media_check_and_watch_with_a_missing_key(self):
        emby = MS.FakeMS("emby")
        srv = MS.FakeMSServer(emby)
        self.addCleanup(srv.close)
        emby.movie(1, "Alpha", 100, MS.NOW - MS.DAY, year=1999)
        emby.play(MS.hexid(1), MS.NOW - 3 * MS.DAY)
        self.cfg["emby"] = {"url": srv.url, "sections": {"Movies": ["radarr"]}}
        self.write_cfg()
        with mock.patch.dict(os.environ, {"JELLYFIN_API_KEY": ""}):
            rc, out = self.run_cmd("media-check")
            self.assertEqual(rc, 1)
            self.assertIn("Jellyfin: NOT READ", out)
            self.assertIn("===== Emby", out)
            errors = []
            st = T.all_watch_stats(self.model(), 365, MS.NOW, errors=errors)
            self.assertIn(T._watch_key("movie", "Alpha", 1999), st)
            self.assertEqual([e[0] for e in errors], ["Jellyfin"])


class ConnectOnly(unittest.TestCase):
    """6: connect(only=[n]) probes only n"""
    def test_only_probes_the_named_library(self):
        model = type("M", (), {"c": {"instances": {"a": {"app": "radarr", "mode": "tiered"},
                                                   "b": {"app": "radarr", "mode": "tiered"}}},
                               "inst": lambda self, n: self.c["instances"].get(n),
                               "protected": lambda self, n: False, "rename_ok": lambda self, n: False})()
        probed = []

        def get(self, path, *a, **k):
            probed.append(self.name)
            return {"appName": "Radarr", "version": "5.0"}
        with mock.patch.object(T, "discover", lambda m: {"a": ("http://a/api/v3", "k"), "b": ("http://b/api/v3", "k")}), \
                mock.patch.object(T.Client, "get", get), mock.patch.object(T, "version_gate", lambda *a: (None, [])):
            found = T.connect(model, only=["b"])
        self.assertEqual(list(found), ["b"])
        self.assertEqual(probed, ["b"])


class SweepLock(unittest.TestCase):
    """9: the sweep lock is an flock (the kernel drops it with its process); a live holder refuses, a pid file left
    by a process that is gone is replaced"""
    def test_lock(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        lock = os.path.join(d, "s", "sweep.lock")
        h = T.take_sweep_lock(lock, lambda h: "busy")
        with open(lock) as fh:
            self.assertEqual(fh.read().split()[0], str(os.getpid()))
        with self.assertRaises(T.Abort):                         # held (the flock), even by this same process
            T.take_sweep_lock(lock, lambda h: "busy", wait=0.1)
        h.release()
        self.assertFalse(os.path.exists(lock))
        with open(lock, "w") as fh:
            fh.write("999999999")                                   # no such process: stale
        h = T.take_sweep_lock(lock, lambda h: "busy")
        with open(lock) as fh:
            self.assertEqual(fh.read().split()[0], str(os.getpid()))
        h.release()
        with open(lock, "w") as fh:
            fh.write(str(os.getpid()))                              # a live pid with no flock (an older version)
        with self.assertRaises(T.Abort):
            T.take_sweep_lock(lock, lambda h: "busy", wait=0.1)


class TitleCommandsById(P3.Base):
    """14: /title's "Sent from this page" matches commands by library + the journaled item id, not by a title
    substring; old journal rows (no id) only by the exact title"""
    def test_by_id(self):
        rows = [{"at": "2026-12-07T10:00:0%d" % i, "instance": "radarr", "method": "POST", "path": "/command",
                 "phase": "ok", "what": w, **({"item": it} if it is not None else {})}
                for i, (w, it) in enumerate((("Search: Heat", 5), ("Search: Heat 2", 6), ("Search: Heat", None),
                                             ("Search: Heatwave", None), ("Refresh: Heat", 7)))]
        journal_rows(os.path.join(self.sd, "journals"), rows, "actions-20261207.jsonl")
        ctx = self.svc.title_context("radarr", 5, "Heat", 1995, "radarr")
        self.assertEqual(sorted((r["what"], str(r["item"])) for r in ctx["commands"]),
                         [("Search: Heat", "5"), ("Search: Heat", "None")])

    def test_act_journals_the_item(self):
        import test_safe_commands as SC
        t = SC.Act("test_search_on_a_protected_library_is_sent_and_journaled")
        t.setUp()
        t.run_act({"kr": (SC.client(safe=False), "radarr", "5.0")})
        self.assertEqual({r.get("item") for r in t.journal()}, {12})


class OddData(unittest.TestCase):
    """15: odd report data never 500s the Profiles page; key_item takes plain digits only"""
    def test_profiles_with_odd_entries(self):
        lb = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False, "want": {},
              "live": {"quality": ["junk", None, {"name": "HD", "allowed": [["Bluray-1080p"], [], "x",
                                                                             ["WEB 1080p", ["WEBDL-1080p"]]]}]}}
        html = S.render_profiles({"libraries": [lb]})
        self.assertIn("<span class=nw>Bluray-1080p</span><br><span class=nw>WEB 1080p</span> <span class=mut>(<span "
                      "class=nw>WEBDL-1080p</span>)</span>", html)
        self.assertIn("<option value='HD'", S.profile_forms(lb).replace('"', "'"))

    def test_key_item(self):
        self.assertEqual(S.key_item("radarr:12:"), ("radarr", 12))
        for bad in ("radarr:\u00b2:", "radarr:\u0662:", "radarr:1234567890:", "radarr::"):
            self.assertEqual(S.key_item(bad), (None, None), bad)


class PageWords(unittest.TestCase):
    """35-41: what the pages say matches what they can do"""
    def test_footer_and_intros(self):
        html = S.page("Status", "")
        self.assertNotIn("never renames", html)
        self.assertIn("A button ending in … asks first", html)
        self.assertIn("never deletes from your library on its own", html)
        for t in ("Jellyfin / Emby", "Find"):
            self.assertIn(t, S.PAGE_INTRO)
        self.assertIn("class=intro", S.page("Find: heat", ""))
        words = " ".join(" ".join(v) for v in S.PAGE_INTRO.values())
        for stale in ("would be removed", "type the page password", "unmonitor it or change its profile in the arr",
                      "Copy the command a cause shows", "Fix red rows in the arr"):
            self.assertNotIn(stale, words)
        self.assertNotIn("asks for it", S.SETUP_STEPS["page password"][1])

    def test_monitor_words(self):
        txt = S.confirm_flat(S.act_confirm_text({"do": "monitor", "title": "Heat", "instance": "radarr"}))
        self.assertNotIn("will search for it", txt)
        self.assertIn("doesn't search right now", txt)

    def test_search_page_words(self):
        rep = {"at": "2026-12-07T10:00:00", "lanes": {}, "give_up": [],
               "snoozed": [{"key": "radarr:5:", "lane": "x", "next": 1}]}
        html = S.render_search(rep)
        self.assertNotIn("None empty searches", html)
        self.assertIn("the search", html)
        self.assertNotIn("<p class=mut>2026-12-07T10:00:00</p>", html)   # a when_text, not the raw stamp

    def test_same_words_for_the_date_fix(self):
        src = _testenv.service_source()
        self.assertNotIn('"Fix date added', src)
        self.assertIn('"Put the date back…"', src)


def only_new_tests(cls):
    """a subclass of another file's TestCase (for its setUp) that runs only the tests it defines itself"""
    for c in cls.__mro__[1:]:
        for k in vars(c):
            if k.startswith("test") and k not in vars(cls):
                setattr(cls, k, None)
    return cls


@only_new_tests
class LeavingSoonMSSections(MS.LeavingSoonMS):
    """12: each Jellyfin/Emby instance keeps its own library in the report and state (not the first instance's).
    45: the words name the server, not Plex"""
    def test_each_instance_its_own_section(self):
        rc, out = self.run_ls(apply=True)
        self.assertEqual(rc, 0, out)
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual((rep["radarr"]["section"], rep["sonarr"]["section"]), ("Movies", "Shows"))
        st = self.state()["instances"]
        self.assertEqual((st["radarr"]["section"], st["sonarr"]["section"]), (MS.LIB_M, MS.LIB_T))
        self.ms.boxsets()[0]["_members"].remove(MS.hexid(11))
        rc, out = self.run_ls(apply=True)
        e = self.state()["instances"]["radarr"]["entries"]["tmdb:101"]
        self.assertEqual(e["left_why"], "taken out of the collection in Jellyfin")

    def test_no_ids_are_counted(self):
        """32: series/movies without the provider id are counted and named in the output and report"""
        s = self.ms.series(60, "No Ids", 1)
        self.ms.items[s]["ProviderIds"] = {}
        rc, out = self.run_ls()
        self.assertIn("1 series with no tvdb id in Jellyfin (never matched", out)
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertIn("1 series with no tvdb id", rep["sonarr"]["no_ids"])

    def test_played_without_a_date_is_played(self):
        """28: a played item with no LastPlayedDate is not never-played"""
        self.ms.played[(MS.UID, MS.hexid(12))] = {"Played": True, "PlayCount": 1}
        rc, out = self.run_ls()
        rep = {x["instance"]: x for x in self.report()["libraries"]}
        self.assertEqual({x["title"] for x in rep["radarr"]["added"]}, {"Alpha"}, out)
        self.assertIn("played, date unknown", rep["radarr"]["skipped"])


class MSPaging(MS.Base):
    """17: paged reads ask for a stable order and stop on a repeated page"""
    def test_sort_and_stuck_page(self):
        for n in range(1, 8):
            self.ms.movie(n, f"M{n}", 100 + n, MS.NOW - MS.DAY)
        mc = T.MediaServerClient("jellyfin", self.cfg["jellyfin"])
        with mock.patch.object(T, "MS_PAGE", 3):
            self.assertEqual(len(list(mc.items("/Items", ParentId=MS.LIB_M, IncludeItemTypes="Movie"))), 7)
            self.assertTrue(all("SortBy=SortName" in r for r in self.ms.requests if "StartIndex" in r))
            orig = self.ms.query
            self.ms.query = lambda q, uid=None: orig(dict(q, StartIndex=0), uid)    # always the first page
            with self.assertRaises(RuntimeError) as cm:
                list(mc.items("/Items", ParentId=MS.LIB_M, IncludeItemTypes="Movie"))
            self.assertIn("repeats", str(cm.exception))


@only_new_tests
class ActRateStamp(P3.Http):
    """18: a command refused for want of a slot, or one that failed, doesn't hold back the next press"""
    def test_stamp(self):
        self.start()
        self.svc.cfg["instances"] = {"kr": {"app": "radarr", "mode": "protect"}}
        form = {"do": "search", "instance": "kr", "item": "12"}
        taken = 0
        while self.svc.act_slots.acquire(blocking=False):
            taken += 1
        with self.assertRaises(BlockingIOError):
            self.svc.act(dict(form))
        for _ in range(taken):
            self.svc.act_slots.release()
        self.fake_runner(rc=2)
        with self.assertRaises(RuntimeError):
            self.svc.act(dict(form))
        self.fake_runner()
        self.svc.act(dict(form))                                   # not "just sent": the failure cleared it
        self.assertEqual(len(self.ran), 1)
        with self.assertRaises(BlockingIOError):                   # a success still holds it back
            self.svc.act(dict(form))


class RenamePreviewOddRows(unittest.TestCase):
    """19: a non-dict row (or a non-list answer) in the arr's rename preview is skipped, not a crash"""
    def test_odd_rows(self):
        cli = type("C", (), {"get": lambda self, p: ["x", None, {"movieFileId": 7, "movieId": 3, "existingPath": "a",
                                                                  "newPath": "b"}]})()
        self.assertEqual(T.rename_preview(cli, "radarr", 3, None), [{"file": 7, "old": "a", "new": "b"}])
        cli = type("C", (), {"get": lambda self, p: {"message": "error"}})()
        self.assertEqual(T.rename_preview(cli, "radarr", 3, None), [])


class NoDefDeleteNeedsSchema(unittest.TestCase):
    """20: indexer-delete also needs the indexer's own definition gone from Prowlarr's /indexer/schema (the health
    check matches by name, and a same-named indexer may still have one)"""
    setUp, run_act, journal = AF.ActFix.setUp, AF.ActFix.run_act, AF.ActFix.journal

    def test_same_name_with_a_definition_is_kept(self):
        self.prowlarr.records["/indexer/schema"].append({"implementation": "Cardigann", "definitionName": "old"})
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-delete", target="7", understood=True)
        self.prowlarr.records["/indexer/7"].pop("definitionName")
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-delete", target="7", understood=True)
        self.assertEqual(self.prowlarr.sent, [])


class SearchAfterIsNeverTheSeries(unittest.TestCase):
    """21: Unblock + search on a season pack searches that season (or nothing), never the whole series;
    delete-file + search refuses a file with no season"""
    setUp, run_act, journal = P2.Act.setUp, P2.Act.run_act, P2.Act.journal

    def blk(self, eps):
        return {"/blocklist?*": {"records": [{"id": 5, "seriesId": 12, "sourceTitle": "Show.S02.1080p",
                                              "episodeIds": eps, "protocol": "torrent"}]},
                "/episode?seriesId=12": [{"id": 70, "seasonNumber": 2}, {"id": 71, "seasonNumber": 2},
                                         {"id": 80, "seasonNumber": 3}]}

    def test_unblock_season_pack(self):
        tv = P2.client("sonarr", records=self.blk([70, 71]))
        self.run_act({"tv": (tv, "sonarr", "4.0")}, do="unblock", instance="tv", blk=5, after="search")
        self.assertEqual(P2.writes(tv)[-1], ("POST", "/command", {"name": "SeasonSearch", "seriesId": 12,
                                                                  "seasonNumber": 2}))
        for eps in ([70, 80], []):
            tv = P2.client("sonarr", records=self.blk(eps))
            res = self.run_act({"tv": (tv, "sonarr", "4.0")}, do="unblock", instance="tv", blk=5, after="search")
            self.assertEqual(P2.writes(tv), [("DELETE", "/blocklist/5", None)], eps)
            self.assertIn("not searched", res["message"])

    def test_delete_file_needs_a_season(self):
        tv = P2.client("sonarr", records={"/episodefile/7": {"id": 7, "seriesId": 12, "relativePath": "x.mkv"}})
        with self.assertRaises(T.Abort):
            self.run_act({"tv": (tv, "sonarr", "4.0")}, do="delete-file", instance="tv", file=7, after="search")
        self.assertEqual(P2.writes(tv), [])


@only_new_tests
class LogoutEndsSessions(ST.Page):
    """22: the session cookie includes a server-side nonce; /logout rotates it, so a copied cookie stops working"""
    def test_logout_revokes(self):
        self.start()
        ck = self.set_password()
        other = dict(ck)                                                  # the same session in another browser
        self.assertEqual(self.req("POST", "/jobs/run", self.origin | other, {"job": "audit"})[0], 200)
        code, _, h = self.req("POST", "/logout", self.origin | ck)
        self.assertEqual(h["Location"], "/login?out=1")
        self.assertEqual(self.req("POST", "/jobs/run", self.origin | other, {"job": "audit"})[0], 401)
        self.assertIn("Every session ended", self.req("GET", "/login?out=1", {})[1].decode())
        code, _, h = self.req("POST", "/login", self.html(), {"token": ST.PW})
        new = {"Cookie": h["Set-Cookie"].split(";")[0]}
        self.assertNotEqual(new, ck)
        self.assertEqual(self.req("POST", "/jobs/run", self.origin | new, {"job": "audit"})[0], 200)
        with open(self.svc.secrets_path) as fh:
            self.assertRegex(json.load(fh)["session_nonce"], r"^[0-9a-f]{32}$")


class MonitorGateOneChange(unittest.TestCase):
    """25: a monitor PUT changes the title's flag or one season's, never several seasons or both"""
    def test_one_change(self):
        series = {"id": 9, "title": "S", "monitored": True,
                  "seasons": [{"seasonNumber": n, "monitored": True} for n in (1, 2, 3)]}
        c = SCm.Confirmed.arr(self, "sonarr", {"/series/9": series})
        c.monitor_target = "/series/9"
        two = copy.deepcopy(series)
        two["seasons"][0]["monitored"] = two["seasons"][1]["monitored"] = False
        both = copy.deepcopy(series)
        both["monitored"] = False
        both["seasons"][2]["monitored"] = False
        for bad in (two, both):
            with self.assertRaises(T.Abort):
                c.put("/series/9", bad)
        one = copy.deepcopy(series)
        one["seasons"][1]["monitored"] = False
        c.put("/series/9", one)
        c.put("/series/9", dict(copy.deepcopy(series), monitored=False))
        self.assertEqual(len([x for x in c.sent if x[0] == "PUT"]), 2)


@only_new_tests
class FormLimits(P3.Http):
    """16: /changes/profile takes two full release-profile textareas; 26: /act takes a Grab's longest guid"""
    def test_profile_limit(self):
        self.start()
        ck = self.set_password()
        terms = "\n".join(["/\\b(x265|HEVC)\\b/"] * 180)[:3000]
        body = urllib.parse.urlencode({"section": "release", "instance": "sonarr", "name": "Big", "enabled": "on",
                                       "required": terms, "ignored": terms, "indexer": "", "tags": ""})
        self.assertGreater(len(body), 8192)
        code, _, h = self.raw_post("/changes/profile", body, ck)
        self.assertEqual(code, 303)
        self.assertNotIn("request too large", self.flashed(h["Location"]))
        code, _, h = self.raw_post("/changes/profile", "required=" + "x" * (S.PROFILE_FORM_MAX + 10), ck)
        self.assertIn("request too large", self.flashed(h["Location"]))

    def test_act_limit(self):
        self.start()
        ck = self.set_password()
        body = urllib.parse.urlencode({"do": "grab", "instance": "radarr", "item": "5", "indexer": "2",
                                       "guid": "https://indexer.example/?" + "é&" * 600, "release": "R",
                                       "back": "/fix"})
        self.assertGreater(len(body), 4096)
        code, page, _ = self.raw_post(S.ACT_POST, body, ck)
        self.assertNotIn(b"request too large", page)
        code, page, _ = self.raw_post(S.ACT_POST, "guid=" + "x" * (S.ACT_FORM_MAX + 10), ck)
        self.assertEqual(code, 400)
        self.assertIn(b"request too large", page)


class LeavingSoonCollectionWrite(unittest.TestCase):
    """ms_ls_write: only a collection membership write, only one the client allows, journaled attempt then a result"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.journal = T.Journal(os.path.join(self.tmp, "j.jsonl"))
        os.environ["CLEANTREE_JF_KEY"] = "0123456789abcdef0123456789abcdef"     # put back by _testenv
        self.mc = T.MediaServerClient("jellyfin", {"url": "http://jf.invalid:8096", "api_key_env": "CLEANTREE_JF_KEY"})
        self.mc.collection_ids = {"c1"}
        self.mc.collection_name = "Leaving Soon"
        self.sent = []
        self.mc.write = lambda *a, **k: self.sent.append(a) or {}          # nothing ever reaches a network

    def rows(self):
        if not os.path.exists(self.journal.path):
            return []
        with open(self.journal.path) as fh:
            return [json.loads(x) for x in fh]

    def test_other_shapes_are_refused_before_the_journal(self):
        for method, path, params in (("DELETE", "/Items/5", {}), ("POST", "/Items/5", {}),
                                     ("POST", "/Collections/c2/Items", {"Ids": "5"}),       # not our collection
                                     ("POST", "/Collections/c1/Items", {"Ids": "5,6"}),     # two items
                                     ("GET", "/Collections/c1/Items", {"Ids": "5"})):
            with self.assertRaises(T.Abort, msg=(method, path, params)):
                T.ms_ls_write(self.mc, self.journal, method, path, params)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.sent, [])

    def test_the_one_allowed_write_is_journaled_ok(self):
        self.assertEqual(T.ms_ls_write(self.mc, self.journal, "POST", "/Collections/c1/Items", {"Ids": "5"}),
                         (True, {}))
        self.assertEqual([r["phase"] for r in self.rows()], ["attempt", "ok"])
        self.assertEqual(len(self.sent), 1)

    def test_no_answer_is_journaled_unknown(self):
        def boom(*a, **k):
            raise T.PlexUnsure("timed out")
        self.mc.write = boom
        self.assertEqual(T.ms_ls_write(self.mc, self.journal, "POST", "/Collections/c1/Items", {"Ids": "5"}),
                         (None, None))
        self.assertEqual([r["phase"] for r in self.rows()], ["attempt", "unknown"])

    def test_a_refusal_is_journaled_error(self):
        def boom(*a, **k):
            raise RuntimeError("HTTP 400")
        self.mc.write = boom
        self.assertEqual(T.ms_ls_write(self.mc, self.journal, "DELETE", "/Collections/c1/Items", {"Ids": "5"}),
                         (False, None))
        self.assertEqual([r["phase"] for r in self.rows()], ["attempt", "error"])


if __name__ == "__main__":
    unittest.main()
