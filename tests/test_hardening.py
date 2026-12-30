"""arrtool.py's safety checks under hostile or odd input: each test is one failure mode.
Offline. Run: python3 -m unittest discover -s tests -v"""
import contextlib, copy, io, json, os, shutil, sqlite3, sys, tarfile, tempfile, time, unittest, urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_features as F  # noqa: E402
import test_qbit_queue as P2  # noqa: E402
import test_quality_reports as P4  # noqa: E402


# ---------------------------------------------------------------- 1. dict-watch reads untrusted SQL and tarballs
class DictWatchHardening(unittest.TestCase):
    def test_attach_and_vacuum_into_write_no_file(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        a, v = os.path.join(d, "a.db"), os.path.join(d, "v.db")
        db = sqlite3.connect(":memory:")
        ops = {"1.sql": f"CREATE TABLE t (x INT);\nATTACH DATABASE '{a}' AS x;\nVACUUM INTO '{v}';\n"
                        "PRAGMA writable_schema = ON;\nINSERT INTO t VALUES (1);\n"}
        bad = T._replay(db, ops)
        self.assertEqual(bad, 3)
        self.assertFalse(os.path.exists(a))
        self.assertFalse(os.path.exists(v))
        self.assertEqual(db.execute("select x from t").fetchall(), [(1,)])    # ordinary statements still run

    def test_schema_version_from_upstream_is_checked(self):
        for ver in ("../../evil", "1.1.0/../x", "a b", "", "x" * 60):
            db = P4.tarball("database-2", {"pcd.json": json.dumps({"dependencies": {
                "https://github.com/Dictionarry-Hub/schema": ver}})})
            urls = []
            with self.assertRaisesRegex(RuntimeError, "won't fetch"):
                T.dict_snapshot(lambda u: urls.append(u) or db)
            self.assertEqual(len(urls), 1, ver)                           # the schema URL was never built

    def test_tarball_member_and_size_caps(self):
        blob = P4.tarball("x", {f"ops/{i}.sql": "" for i in range(30)})
        with mock.patch.object(T, "TAR_MAX_MEMBERS", 10), self.assertRaisesRegex(RuntimeError, "larger than"):
            T._tar_members(blob, "ops")
        blob = P4.tarball("x", {"ops/1.sql": "x" * 5000})
        with mock.patch.object(T, "TAR_MAX_FILE", 1000), self.assertRaisesRegex(RuntimeError, "larger than"):
            T._tar_members(blob, "ops")
        self.assertEqual(len(T._tar_members(P4.tarball("x", {"ops/1.sql": "ok"}), "ops")), 1)

    def test_fetch_url_refuses_a_huge_body(self):
        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch.object(T.urllib.request, "urlopen", lambda req, timeout: R(b"x" * 101)):
            with self.assertRaisesRegex(ValueError, "larger than"):
                T.fetch_url("https://example.invalid/x", limit=100)
            # the body was read whole before; a small one still is
        with mock.patch.object(T.urllib.request, "urlopen", lambda req, timeout: R(b"x" * 100)):
            self.assertEqual(len(T.fetch_url("https://example.invalid/x", limit=100)), 100)


# ---------------------------------------------------------------- 2. torrents leave the client only when known safe
def public_payload_snap(tc, *ts):
    """a read snapshot whose torrents' files exist here (one link each) behind qbit.path_map: nothing shared"""
    root = tempfile.mkdtemp()
    tc.addCleanup(__import__("shutil").rmtree, root, True)
    for t in ts:
        d = os.path.join(root, t["content_path"][len("/data/"):])
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "movie.mkv"), "w") as fh:
            fh.write("x")
    return {"configured": True, "ok": True, "torrents": {t["hash"]: t for t in ts},
            "path_maps": {"qbit": {"/data": root}}}


class TorrentKeepFailsClosed(unittest.TestCase):
    OK_SNAP = {"configured": True, "ok": True}

    def keep(self, t, snap=None, ctx=None, seed=None):
        return T.torrent_keep_reason("Idx", t, snap if snap is not None else self.OK_SNAP,
                                     ctx if ctx is not None else {"private_indexers": {}, "queue_owners": {}},
                                     lambda: seed or {})

    def test_known_public_and_seeded_may_go(self):
        t = P2.torrent("h", private=False)
        self.assertEqual(self.keep(t, snap=public_payload_snap(self, t)), "")
        # without a path_map a hardlinked cross-seed can't be ruled out: it stays
        self.assertIn("cross-seed", self.keep(t))

    def test_queue_id_owners_reads_every_library_and_fails_closed(self):
        class Q:
            def __init__(self, ids, fail=False):
                self.ids, self.fail = ids, fail

            def get(self, path):
                if self.fail:
                    raise RuntimeError("HTTP 500")
                if not path.startswith("/queue"):
                    return [] if path == "/health" else {"startTime": "2020-01-01T00:00:00Z"}
                return {"totalRecords": len(self.ids), "records": [{"downloadId": i} for i in self.ids]}
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["instances"] = {k: v for k, v in m.c["instances"].items() if k in ("radarr", "sonarr")}
        with mock.patch.object(T, "discover", lambda model: {}), \
                mock.patch.object(T, "connect_lidarr", lambda model, only=None, missed=None, every=False: {}):
            got = T.queue_id_owners(m, {"radarr": (Q(["AB", "CD"]), "radarr", "6"),
                                        "sonarr": (Q(["ab"]), "sonarr", "4")})
            self.assertEqual(got, {"ab": {"radarr", "sonarr"}, "cd": {"radarr"}})
            self.assertIsNone(T.queue_id_owners(m, {"radarr": (Q([]), "radarr", "6"),
                                                    "sonarr": (Q([], fail=True), "sonarr", "4")}))
            self.assertIsNone(T.queue_id_owners(m, {"radarr": (Q([]), "radarr", "6")}))   # sonarr configured, absent
        with mock.patch.object(T, "discover", lambda model: (_ for _ in ()).throw(SystemExit(1))):
            self.assertIsNone(T.queue_id_owners(m, {}))
        self.assertIn("could not be read", self.keep(P2.torrent("h", private=False),
                                                     snap=public_payload_snap(self, P2.torrent("h", private=False)),
                                                     ctx={"private_indexers": {}}))

    def test_unknown_privacy_stays(self):
        self.assertIn("not configured", self.keep(None, snap={"configured": False}))
        self.assertIn("not found in qBittorrent", self.keep(None))
        self.assertEqual(self.keep(P2.torrent("h", private=None)), "private flag unknown")
        self.assertIn("Prowlarr", self.keep(P2.torrent("h"), ctx={}))                 # Prowlarr never read
        self.assertIn("Prowlarr", self.keep(P2.torrent("h"), ctx={"prowlarr_down": True}))

    def test_qbit5_null_private_is_unknown_not_public(self):
        qb = P2.FakeQb([P2.torrent("h1", private=None)])
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["qbit"] = {"url": "http://qb.invalid"}
        snap = T.qbit_snapshot(m, {}, qb)
        self.assertIsNone(snap["torrents"]["h1"]["private"])

    def test_prowlarr_not_found_is_down(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        with mock.patch.object(T, "discover", lambda model: {}):
            self.assertEqual(T.prowlarr_privacy(m), {"prowlarr_down": True})


class QueueReviewKeepsPrivateTorrents(RV.Base):
    def run_review(self, snap, privacy, owners=()):
        owners = {} if owners == () else owners
        row = {"instance": "radarr", "queue_id": 7, "downloadId": "H7", "title": "M", "release": "M.2020-G",
               "episodes": 1, "policy": "Standard", "why": ["same-size or smaller x264"], "protocol": "torrent",
               "indexer": "PT (Prowlarr)"}
        self.radarr.queue = [F.qrec(7, "M.2020-G", downloadId="H7")]
        dels = []
        self.radarr.delete = lambda p: dels.append(p)
        with mock.patch.object(T, "queue_review", lambda model, n, cli, app: [dict(row)] if n == "radarr" else []), \
                mock.patch.object(T, "qbit_snapshot", lambda model, clients, qb=None: snap), \
                mock.patch.object(T, "prowlarr_privacy", lambda model: privacy), \
                mock.patch.object(T, "queue_id_owners", lambda model, clients, **k: owners):
            rc, out = self.run_cmd(T.cmd_queue_review, apply=True)
        self.assertEqual(rc, 0, out)
        return dels, out

    def test_private_torrent_stays_in_the_client(self):
        snap = {"configured": True, "ok": True, "torrents": {"h7": P2.torrent("h7", private=True)}}
        dels, out = self.run_review(snap, {"private_indexers": {}})
        self.assertEqual(len(dels), 1)
        self.assertIn("removeFromClient=false", dels[0])
        self.assertIn("private torrent", out)

    def test_private_indexer_and_unreadable_qbit_stay(self):
        snap = {"configured": True, "ok": True, "torrents": {"h7": P2.torrent("h7", private=False)}}
        dels, _ = self.run_review(snap, {"private_indexers": {"PT (Prowlarr)": "private"}})
        self.assertIn("removeFromClient=false", dels[0])
        dels, _ = self.run_review({"configured": True, "ok": False}, {"private_indexers": {}})
        self.assertIn("removeFromClient=false", dels[0])

    def test_known_public_torrent_goes(self):
        snap = public_payload_snap(self, P2.torrent("h7", private=False))
        dels, _ = self.run_review(snap, {"private_indexers": {}})
        self.assertIn("removeFromClient=true", dels[0])

    def test_public_torrent_another_library_still_queues_stays(self):
        """an HD and a 4K library grabbed the same torrent: removing it from one queue must not delete the other's"""
        snap = public_payload_snap(self, P2.torrent("h7", private=False))
        dels, out = self.run_review(snap, {"private_indexers": {}}, {"h7": {"radarr", "radarr_4k"}})
        self.assertIn("removeFromClient=false", dels[0])
        self.assertIn("also queued in radarr_4k", out)
        dels, out = self.run_review(snap, {"private_indexers": {}}, {"h7": {"radarr"}})
        self.assertIn("removeFromClient=true", dels[0])

    def test_public_torrent_unreadable_other_queue_stays(self):
        snap = public_payload_snap(self, P2.torrent("h7", private=False))
        dels, out = self.run_review(snap, {"private_indexers": {}}, None)
        self.assertIn("removeFromClient=false", dels[0])
        self.assertIn("queue could not be read", out)

    def test_public_torrent_without_a_path_map_stays(self):
        snap = {"configured": True, "ok": True, "torrents": {"h7": P2.torrent("h7", private=False)}}
        dels, out = self.run_review(snap, {"private_indexers": {}})
        self.assertIn("removeFromClient=false", dels[0])
        self.assertIn("cross-seed can't be ruled out", out)


# ---------------------------------------------------------------- 5. ssh command lines
class SshArguments(unittest.TestCase):
    def test_option_end_and_quoted_appdata(self):
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c["connection"] = {"method": "ssh-discovery", "ssh": "-oProxyCommand=evil", "host": "h",
                             "appdata": "/mnt/app data; rm -rf /"}
        seen = []

        def run(argv, **kw):
            seen.append(argv)
            return type("R", (), {"returncode": 0, "stdout": ""})()
        with mock.patch.object(T.subprocess, "run", run):
            T.ssh_run(m, "true")
            T.discover(m)
        for argv in seen:
            self.assertEqual(argv[argv.index("-oProxyCommand=evil") - 1], "--", argv)
        self.assertIn("find '/mnt/app data; rm -rf /' -maxdepth", seen[1][-1])


# ---------------------------------------------------------------- 6. redirects that would carry the key
class RedirectKeepsTheKeyHome(unittest.TestCase):
    def redirect(self, old, new):
        req = T.urllib.request.Request(old, headers={"X-Api-Key": "k"})
        return T._NoWriteRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, new)

    def test_cross_host_and_downgrade_refused(self):
        with self.assertRaisesRegex(urllib.error.HTTPError, "another host"):
            self.redirect("http://arr:7878/api/v3/movie", "http://evil.example/api/v3/movie")
        with self.assertRaisesRegex(urllib.error.HTTPError, "https to http"):
            self.redirect("https://arr/api/v3/movie", "http://arr/api/v3/movie")
        with self.assertRaisesRegex(urllib.error.HTTPError, "non-http"):
            self.redirect("http://arr/api/v3/movie", "file:///etc/passwd")
        self.assertIsNotNone(self.redirect("http://arr:7878/api/v3/movie", "http://arr:7878/radarr/api/v3/movie"))

    def test_another_port_is_another_app(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.redirect("http://nas:7878/api/v3/movie", "http://nas:9999/api/v3/movie")
        e.exception.close()


# ---------------------------------------------------------------- 7. guards that passed when they couldn't tell
class GuardsFailClosed(RV.Base):
    def test_no_scored_profile_fails_invariants(self):
        R = T.Builder(self.model, "radarr").build()
        cfs = list(R["cfs"].values())
        profs = copy.deepcopy(self.radarr.profiles)
        for p in profs:
            for fi in p["formatItems"]:
                fi["score"] = 0
        f = T.invariants(self.model, "radarr", R, cfs, profs)
        self.assertTrue(any("no quality profile carries format scores" in x for x in f), f)

    def test_budget_guard_retries_a_failed_discovery(self):
        if hasattr(self.model, "_pcli"):
            del self.model._pcli
        self.model.c["connection"] = {"method": "ssh-discovery"}
        with mock.patch.object(T, "discover", mock.Mock(side_effect=T.Abort("ssh down"))):
            self.assertIn("Prowlarr not found", T.budget_guard(self.model, {}))
        self.assertFalse(hasattr(self.model, "_pcli"))                   # not cached as "no Prowlarr"
        with mock.patch.object(T, "discover", lambda model: {}):
            self.assertIsNone(T.budget_guard(self.model, {}))            # really no Prowlarr: the guard is off

    def test_indexer_guard_all_unavailable_message(self):
        # the app words message in its own UI language (IndexerStatusCheck.cs GetLocalizedString, Radarr 20851c9c,
        # Sonarr bc54afbd); source and type are the same in each
        class C:
            def get(self, p):
                if p == "/indexer":
                    return [{"id": 1, "name": "A", "enableAutomaticSearch": True},
                            {"id": 2, "name": "B", "enableAutomaticSearch": True}]
                if p == "/indexerstatus":
                    raise RuntimeError("GET /indexerstatus: HTTP 404")
                return [{"source": "IndexerStatusCheck", "type": "error",
                         "message": "All indexers are unavailable due to failures"}]
        self.assertIn("2 of 2", T.indexer_guard({"radarr": (C(), "radarr", "6")}))

    def test_indexer_guard_in_any_app_language(self):
        """C3-3: the source and the type say it, never the words"""
        class C:
            def __init__(self, health, auto=True, inter=True):
                self.health, self.auto, self.inter = health, auto, inter

            def get(self, p):
                if p == "/indexer":
                    return [{"id": i, "name": n, "enableAutomaticSearch": self.auto, "enableInteractiveSearch": self.inter}
                            for i, n in enumerate("ABC", 1)]
                if p == "/indexerstatus":
                    raise RuntimeError("GET /indexerstatus: HTTP 404")
                return [self.health]

        def guard(source, kind, msg, **kw):
            return T.indexer_guard({"radarr": (C({"source": source, "type": kind, "message": msg}, **kw), "radarr", "6")})
        fr, zh = "Tous les indexeurs sont indisponibles en raison d'échecs", "所有搜刮器都因错误不可用"
        for src in ("IndexerStatusCheck", "IndexerLongTermStatusCheck"):
            for msg in (fr, zh):
                self.assertIn("3 of 3", guard(src, "error", msg) or "", (src, msg))
        self.assertIn("3 of 3", guard("IndexerSearchCheck", "warning", "Tous les indexeurs compatibles sont "
                                      "temporairement indisponibles") or "")
        # some of them, by name: one is under the half, two are over it; also after a full-width colon
        self.assertIsNone(guard("IndexerStatusCheck", "warning", "Indexeurs indisponibles en raison d'échecs : A"))
        self.assertIn("2 of 3", guard("IndexerStatusCheck", "warning", "Indexeurs indisponibles : A, B"))
        self.assertIn("2 of 3", guard("IndexerStatusCheck", "warning", "搜刮器因错误不可用：A, B"))
        # "no indexer has interactive search on" is a setting, not an outage
        self.assertIsNone(guard("IndexerSearchCheck", "warning", "Aucun indexeur avec recherche interactive", inter=False))

    def test_cutoff_lane_waits_for_the_naming_fix(self):
        r = {"instance": "sonarr", "id": 1, "season": 1, "lane": "cutoff"}
        self.assertEqual(T.plan_skip(r, {}, {}, None, {"sonarr"}, {}, time.time()), "naming fix not applied")

    def test_a_keep_profile_that_allows_upgrades_is_never_searched(self):
        """1.3.0 (opt-1000): also with skip_keep off, in every lane; one without upgrades is as before"""
        sw = {"skip_keep": False, "own_score_under": {"radarr": 9999}, "lanes": {x: 50 for x in T.LANE_ORDER}}
        cl = {"radarr": self.clients["radarr"]}
        self.radarr.wanted_missing_records = [{"id": 9, "title": "Gone", "isAvailable": True, "qualityProfileId": 1}]
        base, name = self.radarr.profiles[0], self.radarr.profiles[0]["name"]

        def rows():
            with contextlib.redirect_stdout(io.StringIO()):
                return (len(T.sweep_targets(self.model, cl, sw)), len(T.wanted_targets(self.model, cl, sw, "missing")))
        plain = rows()
        self.assertTrue(all(plain), plain)
        base.update(name=f"{name} · Keep", upgradeAllowed=True)
        self.assertEqual(T.variant_of(base["name"]), "Keep")
        self.assertEqual(rows(), (0, 0))
        base.update(upgradeAllowed=False)
        self.assertEqual(rows(), (0, 1))
        for prof, skip, want in ((dict(base, upgradeAllowed=True), False, "Upgrades Allowed on"), (base, False, ""),
                                 (base, True, "sweep.skip_keep"), (dict(base, name=name, upgradeAllowed=True), True, ""),
                                 (None, True, "")):
            got = T.keep_left_alone(prof, {"skip_keep": skip})
            self.assertTrue(want in got and bool(got) == bool(want), got)

    def test_wanted_lanes_skip_keep_and_misscored_series(self):
        self.add_keep_profile()
        self.sonarr.items[0]["qualityProfileId"] = 3                     # Example Keep Show -> Keep profile
        recs = [{"id": 101, "seriesId": 1, "seasonNumber": 1, "series": {"title": "K", "qualityProfileId": 3}},
                {"id": 102, "seriesId": 3, "seasonNumber": 1, "series": {"title": "Silo", "qualityProfileId": 2}},
                {"id": 103, "seriesId": 2, "seasonNumber": 1, "series": {"title": "Sitcom", "qualityProfileId": 1}}]
        self.sonarr.wanted_missing_records = recs
        qxr = "QxR"
        self.sonarr.files.append({"id": 301, "seriesId": 3, "seasonNumber": 1, "size": 1e9, "releaseGroup": qxr,
                                  "customFormats": [], "mediaInfo": I.mi("x265", "AAC", "0:50:00")})
        with mock.patch.object(T, "file_misscored", lambda model, tn, f: (f.get("seriesId") == 3, None, set())), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            rows = T.wanted_targets(self.model, {"sonarr": (self.sonarr, "sonarr", "4")}, {"skip_keep": True},
                                    "missing")
        self.assertIn("1 series skipped", out.getvalue())
        self.assertEqual([r["title"] for r in rows], ["Sitcom"])


# ---------------------------------------------------------------- 8. --only
class OnlyIsHonored(RV.Base):
    def test_apply_refuses_only(self):
        path, _, _ = self.plan()
        with self.assertRaisesRegex(T.Abort, "does not take --only"):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True, only=["radarr"])
        self.assertFalse([w for w in self.radarr.writes + self.sonarr.writes if w[0] != "GET"])

    def test_restore_only_restores_the_named_instance(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            d = T.backup(self.model, {"radarr": self.clients["radarr"], "sonarr": self.clients["sonarr"]}, "t")
        self.radarr.writes.clear()
        self.sonarr.writes.clear()
        rc, out = self.run_cmd(T.cmd_restore, dir=d, apply=True, understood=True, only=["sonarr"])
        self.assertEqual(rc, 0, out)
        self.assertFalse([w for w in self.radarr.writes if w[0] != "GET"])
        self.assertTrue(self.sonarr.writes)
        with self.assertRaisesRegex(T.Abort, "not in this backup"):
            self.run_cmd(T.cmd_restore, dir=d, apply=True, understood=True, only=["nope"])

    def test_queue_clean_only_keeps_other_strikes(self):
        self.model.c["queue_clean"] = {"min_hours": 0}
        T.write_json_atomic(T.state_path(self.model, "queue-strikes.json"),
                            {"sonarr:D9:stalled": {"first": 1, "count": 2, "seen": time.time() - 3600}})
        rc, out = self.run_cmd(T.cmd_queue_clean, apply=False, only=["radarr"])
        self.assertEqual(rc, 0, out)
        with open(T.state_path(self.model, "queue-strikes.json")) as fh:
            self.assertIn("sonarr:D9:stalled", json.load(fh))


# ---------------------------------------------------------------- 9. version_gate before the first write
class VersionGatePreflight(RV.Base):
    def test_blocked_second_instance_stops_apply_before_any_write(self):
        path, plan, _ = self.plan()
        self.assertIn("sonarr", plan["instances"])
        self.sonarr.write_block = "Sonarr 9 is newer than this tool was tested on"
        self.radarr.writes.clear()
        with self.assertRaisesRegex(T.Abort, "BLOCKED before any write"):
            self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertFalse([w for w in self.radarr.writes if w[0] != "GET"])

    def test_planned_blocked_path_stops_apply(self):
        cli = type("C", (), {"write_block": None, "blocked_paths": {"/qualitydefinition/update": "Sonarr 5"}})()
        self.assertEqual(T.write_refusal(cli, T.planned_write_paths({"qdef_update": [{"id": 1}]})), "Sonarr 5")
        self.assertIsNone(T.write_refusal(cli, T.planned_write_paths({"cf_create": [{}]})))

    def test_restore_on_sonarr5_skips_sizes_and_restores_the_rest(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            d = T.backup(self.model, {"sonarr": self.clients["sonarr"]}, "t")
        with open(os.path.join(d, "sonarr.json")) as fh:
            s = json.load(fh)
        self.sonarr.blocked_paths = {"/qualitydefinition/update": "Sonarr 5.0: sizes live in the profiles"}
        real_put = self.sonarr.put

        def put(p, b):
            if p in self.sonarr.blocked_paths:
                raise T.Abort(f"BLOCKED: PUT {p}")
            return real_put(p, b)
        self.sonarr.put = put
        self.sonarr.writes.clear()
        with mock.patch("sys.stdout", buf):
            T.restore_instance(self.sonarr, "sonarr", s, [])
        paths = [p for m, p in self.sonarr.writes if m == "PUT"]
        self.assertTrue(any(p.startswith("/config/naming") for p in paths), paths)
        self.assertTrue(any(p == "/series/editor" for p in paths), paths)
        self.assertIn("size floors not restored", buf.getvalue())


# ---------------------------------------------------------------- audit / relabel edge cases
class AuditRelabelEdges(RV.Base):
    def test_size_guard_check_ignores_x265_and_2160p_legacy_files(self):
        for f in self.radarr.files:
            if f["id"] == 11:                     # the big LEGACY264 file is really 2160p
                f["quality"] = {"quality": {"name": "Bluray-2160p", "resolution": 2160}}
        res, note = T.large264_file_checks(self.model, "radarr", self.radarr, "radarr",
                                           self.radarr.get("/movie"))
        self.assertTrue(note and "no file labeled LEGACY264" in note, (res, note))

    def test_hq_relabel_skips_720p(self):
        self.radarr.items.append({"id": 5, "title": "Heat", "year": 1995, "qualityProfileId": 1, "monitored": True,
                                  "runtime": 170})
        self.radarr.files.append({"id": 15, "movieId": 5, "size": 6.0e9, "releaseGroup": "DON",
                                  "mediaInfo": I.mi("x264", "DTS", "1:20:00"),
                                  "quality": {"quality": {"name": "Bluray-720p", "resolution": 720}}})
        self.assertEqual(T.hq_candidates(self.model, "radarr", self.radarr, "radarr"), [])

    def test_relabel_risk_sees_an_end_anchored_title_condition(self):
        cf = {"name": "Grp E", "specifications": [{"name": "E", "implementation": "ReleaseTitleSpecification",
                                                   "negate": False, "fields": [{"name": "value", "value": "-E$"}]}]}
        self.assertEqual(T.relabel_score_risk([cf], "E", "Wrath", "radarr"), ["Grp E / E"])

    def test_connect_skips_prowlarr_whatever_its_case(self):
        calls = []

        class C:
            def __init__(self, base, *a, **k):
                calls.append(base)

            def get(self, p):
                return {"appName": "Prowlarr"}
        with mock.patch.object(T, "discover", lambda m: {"Prowlarr": ("http://p/api/v3", "k")}), \
                mock.patch.object(T, "Client", C):
            self.assertEqual(self._connect(self.model), {})
        self.assertEqual(calls, [])


# ---------------------------------------------------------------- queue / sweep scale
class QueueScale(RV.Base):
    class Q:
        def __init__(self, total, recs, fail=False):
            self.total, self.recs, self.fail = total, recs, fail

        def get(self, p):
            if self.fail:
                raise RuntimeError("HTTP 500")
            return {"totalRecords": self.total, "records": self.recs}

    def test_pool_guard_holds_on_a_truncated_queue(self):
        recs = [{"id": i, "downloadId": f"D{i}", "sizeleft": 0, "size": 1} for i in range(3)]
        self.assertIsNone(T.pool_guard({"r": (self.Q(3, recs), "radarr", "6")}, {"batch": 1}, 1e15))
        self.assertIn("cannot size", T.pool_guard({"r": (self.Q(50000, recs), "radarr", "6")}, {"batch": 1}, 1e15))
        self.assertIn("cannot read", T.pool_guard({"r": (self.Q(5000, recs), "radarr", "6")}, {"batch": 1}, 1e15))

    def test_failed_reads_never_snooze(self):
        meta = {"r:1:": {"pending": time.time() - 7200, "streak": 2}}
        _testenv.result_row(self.model, "r:1:", time.time() - 7200, "unknown", again=True)      # settle_results' word for it
        T.settle_snoozes(self.model, meta, {"snooze_after": 3})
        self.assertEqual(meta["r:1:"]["streak"], 2)
        self.assertTrue(meta["r:1:"]["pending"])                       # settled on the next run instead


if __name__ == "__main__":
    unittest.main()
