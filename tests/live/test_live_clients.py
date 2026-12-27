"""arrtool's read-only torrent readers against real Transmission, Deluge, rTorrent and qBittorrent (tests/live).

Opt in: skipped unless OPTIMIZEARR_LIVE=1. Start the clients first:

    python3 tests/live/harness.py up
    OPTIMIZEARR_LIVE=1 python3 -m unittest discover -s tests/live -v

What each client holds is tests/live/harness.py's SPEC (a single file, a season folder, a private torrent, a
cross-seed pair sharing one payload, a payload hardlinked into a library folder, a dead tracker, an unregistered one
and one whose file was taken away). Nothing here writes to a client: arrtool's readers refuse writes in code, and
the harness alone adds the torrents."""
import hashlib
import os
import socket
import sys
import time
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import harness as H  # noqa: E402

LIVE = os.environ.get("OPTIMIZEARR_LIVE") == "1"
if LIVE:
    import arrtool as T  # noqa: E402
    import test_integration as I  # noqa: E402   (it imports tests/_testenv: a private HOME, no exported keys)

# the versions the compose file pins (docs/download-clients.md names them)
VERSIONS = {"transmission": "4.1.4", "deluge": "2.2.0", "rtorrent": "0.16.28", "qbit": "v5.3.1"}
SEEDING = ("stalledUP", "uploading", "queuedUP")
# what each client makes of a payload deleted under it (stopped and started again; see harness.take_missing_away):
# Transmission and rTorrent notice, Deluge and qBittorrent keep seeding until they next read the file
# (Deluge too once its daemon has restarted: it then reads the file and says Error, missingFiles here)
MISSING_STATE = {"transmission": {"missingFiles"}, "rtorrent": {"missingFiles"}, "deluge": set(SEEDING) | {"missingFiles"},
                 "qbit": set(SEEDING) | {"missingFiles", "error"}}
OK_HOSTS = {"single", "multi", "private", "xseed_a", "xseed_b", "linked"}


def _up(url):
    u = urllib.parse.urlsplit(url)
    try:
        socket.create_connection((u.hostname, u.port), timeout=2).close()
        return True
    except OSError:
        return False


def readers():
    c = H.creds()
    return {"transmission": T.TransmissionClient(H.URLS["transmission"], user=c["LIVE_TR_USER"],
                                                 password=c["LIVE_TR_PASS"]),
            "deluge": T.DelugeClient(H.URLS["deluge"], password=c["LIVE_DELUGE_PASS"]),
            "rtorrent": T.RTorrentClient(H.URLS["rtorrent"], user=c["LIVE_RT_USER"], password=c["LIVE_RT_PASS"]),
            "rtorrent_scgi": T.RTorrentClient(H.URLS["rtorrent_scgi"]),
            "qbit": T.QbitClient(H.URLS["qbit"], user=c["LIVE_QB_USER"], password=c["LIVE_QB_PASS"])}


def setUpModule():
    if not LIVE:
        raise unittest.SkipTest("live client tests: set OPTIMIZEARR_LIVE=1 after `python3 tests/live/harness.py up`")
    try:                        # the running harness is this clone's, and its test passwords are here
        H.check_owner()
        H.creds()
    except SystemExit as e:
        raise AssertionError(str(e)) from None
    down = [k for k, u in H.URLS.items() if not _up(u)]
    if down:
        raise AssertionError(f"not reachable: {down}. Start them: python3 tests/live/harness.py up")


def kind_of(name):
    return "rtorrent" if name.startswith("rtorrent") else name


class Readers(unittest.TestCase):
    """each reader's torrents/info, trackers and files, against the SPEC the harness loaded"""

    @classmethod
    def setUpClass(cls):
        cls.cl = readers()
        cls.rows = {n: {t["hash"]: t for t in c.get("torrents/info")} for n, c in cls.cl.items()}

    def each(self):
        return [(n, self.cl[n], self.rows[n]) for n in self.cl]

    def test_versions(self):
        for n, cl, _ in self.each():
            with self.subTest(client=n):
                self.assertTrue(str(cl.get("app/version")).startswith(VERSIONS[kind_of(n)]), cl.get("app/version"))

    def test_every_torrent_with_its_fields(self):
        for n, cl, rows in self.each():
            with self.subTest(client=n):
                self.assertEqual(set(rows), {H.info_hash(s) for s in H.SPEC})
                for s in H.SPEC:
                    t = rows[H.info_hash(s)]
                    with self.subTest(torrent=s["key"]):
                        self.assertEqual(t["name"], s["name"])
                        self.assertEqual(t["category"], s["category"])
                        self.assertIs(t["private"], bool(s.get("private")))
                        self.assertEqual(t["save_path"].rstrip("/"), f"{H.CLIENT_ROOT}/{s['dir']}")
                        self.assertEqual(t["content_path"], H.content_path(s))
                        self.assertEqual(t["size"], sum(x for _, x in H.files_of(s)))
                        self.assertIsInstance(t["ratio"], (int, float))
                        self.assertGreaterEqual(t["ratio"], 0)
                        if kind_of(n) == "rtorrent":
                            self.assertIsNone(t["seeding_time"])          # rTorrent keeps no seeding clock
                        if s.get("missing"):
                            self.assertIn(t["state"], MISSING_STATE[kind_of(n)])
                        else:
                            self.assertIn(t["state"], SEEDING)
                            self.assertEqual(t["progress"], 1)
                            self.assertEqual(t.get("amount_left") or 0, 0)

    def test_working_tracker_is_named(self):
        """the row's tracker is the working tracker (a URL, or Deluge's host): torrent-audit, the tracker tags and
        queue_clean.ignore.trackers read its host"""
        for n, cl, rows in self.each():
            with self.subTest(client=n):
                for s in H.SPEC:
                    if s["key"] in OK_HOSTS:
                        self.assertEqual(T._tracker_host(rows[H.info_hash(s)]["tracker"]), "tracker", (s["key"], n))
                if kind_of(n) in ("transmission", "rtorrent"):              # no working tracker: none named
                    for k in ("dead", "unreg"):
                        self.assertEqual(rows[H.info_hash(H.BY_KEY[k])]["tracker"], "", k)

    def test_tracker_status(self):
        for n, cl, rows in self.each():
            with self.subTest(client=n):
                good = [x for x in cl.get("torrents/trackers", hash=H.info_hash(H.BY_KEY["single"]))
                        if not str(x["url"]).startswith("**")]
                self.assertEqual([x["status"] for x in good], [2])
                for k in ("dead", "unreg"):
                    trs = [x for x in cl.get("torrents/trackers", hash=H.info_hash(H.BY_KEY[k]))
                           if not str(x["url"]).startswith("**")]
                    self.assertTrue(trs and all(x["status"] != 2 for x in trs), (k, trs))
                    if kind_of(n) in ("transmission", "rtorrent"):
                        # qBittorrent says 1 (not contacted, updating) while it retries; Deluge 3 ("Announce Sent")
                        self.assertTrue(all(x["status"] in T.QB_TRACKER_NOT_WORKING for x in trs), (k, trs))
                unreg = T.qbit_unregistered(cl, H.info_hash(H.BY_KEY["unreg"]))
                if kind_of(n) == "deluge" and not unreg:
                    # Deluge keeps only the latest tracker status, and libtorrent's retry ("skipping tracker announce
                    # (unreachable)") overwrites the tracker's own reason until the next announce
                    t = cl.call("core.get_torrent_status", H.info_hash(H.BY_KEY["unreg"]), ["tracker_status"])
                    self.assertRegex(t["tracker_status"], r"unreachable|Unregistered")
                    continue
                self.assertRegex(unreg, "Unregistered")
                self.assertEqual(T.qbit_unregistered(cl, H.info_hash(H.BY_KEY["dead"])), "")

    def test_files(self):
        s = H.BY_KEY["multi"]
        for n, cl, _ in self.each():
            with self.subTest(client=n):
                fs = cl.get("torrents/files", hash=H.info_hash(s))
                names = [f["name"] for f in fs]
                # the torrent's folder first, as qBittorrent names them (rTorrent's own f.path is inside the folder)
                self.assertEqual(names, [f"{s['name']}/{rel}" for rel, _ in s["files"]])
                self.assertEqual([f["size"] for f in fs], [x for _, x in s["files"]])
                self.assertTrue(all(f["priority"] != 0 for f in fs))

    def test_writes_are_refused_before_a_request(self):
        for n, cl, _ in self.each():
            with self.subTest(client=n):
                if kind_of(n) == "qbit":
                    continue                       # QbitClient has no call(); its writer is QbitWriter
                for m in ("torrent-remove", "core.remove_torrent", "d.erase", "torrent-set", "web.connect"):
                    with self.assertRaises(PermissionError):
                        cl.call(m)


class Settings(unittest.TestCase):
    """the client settings fleet and torrent-audit read (the harness set them: harness.fill_*)"""

    @classmethod
    def setUpClass(cls):
        cls.cl = readers()

    def test_transmission(self):
        cl = self.cl["transmission"]
        self.assertEqual(cl.share_limits(), {"ratio": 0.5, "minutes": None, "idle_minutes": None, "action": "stop"})
        st = cl.lint_settings()
        self.assertEqual((st["start-added-torrents"], st["seedRatioLimited"], st["seedRatioLimit"]), (True, True, 0.5))
        # incomplete-dir is on in the image, so unfinished names are not flagged; the 0.5 ratio is
        self.assertEqual([f["check"] for f in T.torrent_client_lint("transmission", st)], ["client-share-limit"])

    def test_deluge(self):
        cl = self.cl["deluge"]
        self.assertEqual(cl.share_limits(), {"ratio": 1.5, "minutes": None, "action": "stop"})
        st = cl.lint_settings()
        self.assertEqual(st, {"add_paused": False, "stop_seed_at_ratio": True, "stop_seed_ratio": 1.5,
                              "remove_seed_at_ratio": False, "move_completed": False})
        self.assertEqual(T.torrent_client_lint("deluge", st), [])

    def test_rtorrent_has_no_share_limits(self):
        self.assertIsNone(self.cl["rtorrent"].share_limits())


class Commands(unittest.TestCase):
    """the same clients through arrtool's config path (url + *_env variables), the snapshot queue-clean,
    queue-review and torrent-audit share, and the Apps page's download client rows (fleet)"""

    def model(self, kind):
        c = H.creds()
        env = {"transmission": {"user_env": "LIVE_TR_USER", "pass_env": "LIVE_TR_PASS"},
               "deluge": {"pass_env": "LIVE_DELUGE_PASS"},
               "rtorrent": {"user_env": "LIVE_RT_USER", "pass_env": "LIVE_RT_PASS"},
               "qbit": {"user_env": "LIVE_QB_USER", "pass_env": "LIVE_QB_PASS"}}[kind]
        for v in env.values():
            os.environ[v] = c[v]
            self.addCleanup(os.environ.pop, v, None)
        m = T.Model(config_path=I.CONFIG, need_overlay=False)
        m.c[kind] = dict(env, url=H.URLS[kind], path_map={H.CLIENT_ROOT: H.DL},
                         torrent_roots=[os.path.join(H.DL, "torrents")])
        return m

    def test_snapshot_cross_seeds_and_unregistered(self):
        for kind in ("transmission", "deluge", "rtorrent", "qbit"):
            with self.subTest(client=kind):
                snap = T.qbit_snapshot(self.model(kind), {})
                snap["untold"] = list                      # no app is asked here which clients it names
                self.assertTrue(snap["ok"], snap["why"])
                self.assertTrue(str(snap["version"]).startswith(VERSIONS[kind]))
                ts = snap["torrents"]
                self.assertEqual(set(ts), {H.info_hash(s) for s in H.SPEC})
                a, b = H.info_hash(H.BY_KEY["xseed_a"]), H.info_hash(H.BY_KEY["xseed_b"])
                self.assertIn("cross-seeded", T.shared_payload_reason(ts[a], snap))
                self.assertIn("cross-seeded", T.shared_payload_reason(ts[b], snap))
                self.assertEqual(T.shared_payload_reason(ts[H.info_hash(H.BY_KEY["single"])], snap), "")
                # the library hardlink sits outside the torrent folders: not a cross-seed (docs/download-clients.md)
                self.assertEqual(T.shared_payload_reason(ts[H.info_hash(H.BY_KEY["linked"])], snap), "")
                groups = T.cross_seed_groups(snap)["groups"]
                self.assertIn(({a, b}, ["same files"]), [(set(g["hashes"]), sorted(g["how"])) for g in groups])
                errs = {x["hash"]: x for x in T.tracker_errors(snap, None)}
                u = H.info_hash(H.BY_KEY["unreg"])
                if kind != "deluge" or u in errs and errs[u]["kind"] == "unregistered":
                    self.assertEqual(errs[u]["kind"], "unregistered")
                self.assertNotEqual(errs.get(H.info_hash(H.BY_KEY["dead"]), {}).get("kind"), "unregistered")
                rep = T.torrent_audit(snap, {H.CLIENT_ROOT: H.DL}, [os.path.join(H.DL, "torrents", "radarr")],
                                      min_age_days=0)
                nl = {x["name"] for x in rep["not_linked"]}
                self.assertNotIn(H.BY_KEY["linked"]["name"], nl)          # hardlinked into the library
                self.assertEqual(rep["orphans"], [])                       # every payload belongs to a torrent

    def test_apps_page_rows(self):
        for kind in ("transmission", "deluge", "rtorrent", "qbit"):
            with self.subTest(client=kind):
                rows = T.download_clients_status(self.model(kind), {})
                self.assertEqual(len(rows), 1)
                r = rows[0]
                self.assertTrue(r["ok"], r.get("why"))
                self.assertTrue(r["version"].startswith(VERSIONS[kind]))
                self.assertEqual((r["queue"], r["downloading"]),
                                 (len(H.SPEC), 1 if kind == "rtorrent" else 0))   # rTorrent: missing is incomplete
                if kind in ("transmission", "deluge"):
                    self.assertNotIn("lint_error", r)

    def test_torrent_audit_command(self):
        """`arrtool.py torrent-audit` itself (a config with only this client and no arr), and the report JSON it
        writes for the page"""
        import json
        import subprocess
        import tempfile
        for kind in ("transmission", "deluge", "rtorrent", "qbit"):
            with self.subTest(client=kind):
                m = self.model(kind)
                d = tempfile.mkdtemp()
                cfg = {k: v for k, v in m.c.items() if k != "instances"}
                cfg.update(instances={}, state_dir=os.path.join(d, "state"))
                with open(os.path.join(d, "instances.json"), "w") as fh:
                    json.dump(cfg, fh)
                env = {k: v for k, v in os.environ.items() if not k.startswith("_OPTIMIZEARR")}
                r = subprocess.run([sys.executable, os.path.join(ROOT, "arrtool.py"), "--config",
                                    os.path.join(d, "instances.json"), "torrent-audit"], env=env, cwd=d,
                                   capture_output=True, text=True, timeout=120)
                self.assertIn("Nothing was changed", r.stdout, r.stdout + r.stderr)
                with open(os.path.join(d, "state", "torrent-audit.json")) as fh:
                    rep = json.load(fh)
                a, b = H.info_hash(H.BY_KEY["xseed_a"]), H.info_hash(H.BY_KEY["xseed_b"])
                self.assertEqual([sorted(g["hashes"]) for g in rep["cross_seed"]["groups"]], [sorted([a, b])])
                unreg = [x["name"] for x in rep["unregistered"]]
                if kind != "deluge":            # Deluge: see Readers.test_tracker_status
                    self.assertEqual(unreg, [H.BY_KEY["unreg"]["name"]])
                orphans = {x["name"] for x in rep["orphan_torrents"]}
                self.assertNotIn(H.BY_KEY["linked"]["name"], orphans)     # its library hardlink is a link outside
                self.assertNotIn(H.BY_KEY["missing"]["name"], orphans)    # its files can't be read: left out
                self.assertEqual((rep["orphans"], rep["bait"]), ([], []))


class ReaderEdges(unittest.TestCase):
    """the readers' edge cases, each on the live clients; scratch torrents only,
    removed again"""

    def setUp(self):
        self.c = H.creds()

    def deluge(self, timeout=20):
        return T.DelugeClient(H.URLS["deluge"], password=self.c["LIVE_DELUGE_PASS"], timeout=timeout)

    def test_rtorrent_magnet_without_metadata(self):
        """rTorrent holds a magnet as "<HASH>.meta", 1 byte: it read as having metadata, public and stalledDL"""
        h = hashlib.sha1(os.urandom(32)).hexdigest()           # an info hash no client has: it stays a magnet
        rt = H.Rt(self.c).p
        rt.load.start_verbose("", f"magnet:?xt=urn:btih:{h}&dn=Live.Magnet&tr=" +
                              urllib.parse.quote(H.OK_URL, safe=""), f"d.directory.set={H.CLIENT_ROOT}/torrents/scratch")
        meta = os.path.join(H.DL, "torrents", "scratch", h.upper() + ".meta")
        self.addCleanup(lambda: os.path.exists(meta) and os.remove(meta))
        self.addCleanup(rt.d.erase, h.upper())
        for name in ("rtorrent", "rtorrent_scgi"):
            with self.subTest(client=name):
                cl = readers()[name]
                end = time.time() + 30
                while ({t["hash"]: t for t in cl.torrents()}.get(h) or {}).get("state") in (None, "pausedDL") and \
                        time.time() < end:
                    time.sleep(1)                       # listed, then started a moment later
                t = {t["hash"]: t for t in cl.torrents()}[h]
                self.assertEqual((t["state"], t["private"], t["has_metadata"], t["size"]),
                                 ("metaDL", None, False, 0))
                self.assertEqual(cl.get("torrents/files", hash=h), [])

    def test_rtorrent_trackers_on_a_fresh_client(self):
        """d.message came only from an earlier torrents(): before one, the unregistered torrent read as a plain
        tracker error"""
        for name in ("rtorrent", "rtorrent_scgi"):
            with self.subTest(client=name):
                cl = readers()[name]
                self.assertEqual(T.qbit_tracker_state(cl, H.info_hash(H.BY_KEY["unreg"]))[0], "unreg")

    def test_transmission_url_with_its_rpc_base_or_web_ui(self):
        """/transmission and /transmission/web/ (the arrs' URL base, the browser's address) gave HTTP 404 and 405"""
        want = {H.info_hash(s) for s in H.SPEC}
        for suffix in ("/transmission", "/transmission/", "/transmission/web/"):
            with self.subTest(suffix=suffix):
                cl = T.TransmissionClient(H.URLS["transmission"] + suffix, user=self.c["LIVE_TR_USER"],
                                          password=self.c["LIVE_TR_PASS"])
                self.assertLessEqual(want, {t["hash"] for t in cl.torrents()})

    def test_deluge_unreachable_is_never_a_tracker_error(self):
        """Deluge's "skipping tracker announce (unreachable)" is qBittorrent 5's 6, not a tracker error"""
        cl, h = self.deluge(), H.info_hash(H.BY_KEY["unreg"])
        trs = cl.get("torrents/trackers", hash=h)
        if "(unreachable)" in trs[0]["msg"]:
            self.assertEqual(trs[0]["status"], T.QB_TRACKER_UNREACHABLE)
            self.assertEqual(T.qbit_tracker_state(cl, h), ("", "", ""))
        else:
            self.assertNotEqual(trs[0]["status"], T.QB_TRACKER_UNREACHABLE, trs)

    def test_deluge_daemon_lost_and_back(self):
        """the web UI disconnected from its daemon after login: wrong messages, and a 20 s timeout per call"""
        dg = H.Dg(self.c)
        dg.login()
        listed, other = self.deluge(), self.deluge(timeout=4)
        self.assertTrue(listed.torrents())
        self.assertTrue(other.version())
        dg("web.disconnect")
        try:
            with self.assertRaisesRegex(T.TorrentClientError, "lost its daemon"):
                listed.torrents()
            t0 = time.time()
            with self.assertRaisesRegex(T.TorrentClientError, "lost its daemon"):
                listed.version()                                # known lost: at once, no timeout
            self.assertLess(time.time() - t0, 3)
            with self.assertRaisesRegex(T.TorrentClientError, "lost its daemon"):
                other.labels()                                  # its daemon call times out, then says why
            fresh = self.deluge()
            for _ in (0, 1):
                with self.assertRaisesRegex(T.TorrentClientError, "not connected to a daemon"):
                    fresh.torrents()
        finally:
            dg.connect()
        self.assertTrue(listed.torrents())
        self.assertIsInstance(other.labels(), list)


if __name__ == "__main__":
    unittest.main()
