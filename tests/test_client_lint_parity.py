"""Wave 2 F: the Transmission and Deluge settings lint, Jellyfin/Emby plays in the sweep's watch order, the Lidarr
integrity-scan, bulk Hide and bulk Rename on the page, ?select_all=1, and --exclude / --app. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _scripts import assert_scripts_ok  # noqa: E402  the page script contract (1.1.0)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_fixhub as H  # noqa: E402


class ClientLint(unittest.TestCase):
    def test_transmission(self):
        F = T.torrent_client_lint("transmission", {"start-added-torrents": False, "rename-partial-files": False,
                                                   "incomplete-dir-enabled": False, "seedRatioLimited": True,
                                                   "seedRatioLimit": 0.5})
        self.assertEqual([f["check"] for f in F], ["client-paused-add", "client-partial-names", "client-share-limit"])
        self.assertEqual(F[0]["sev"], "warn")
        ok = T.torrent_client_lint("transmission", {"start-added-torrents": True, "rename-partial-files": False,
                                                    "incomplete-dir-enabled": True, "seedRatioLimited": False})
        self.assertEqual(ok, [])

    def test_deluge(self):
        F = T.torrent_client_lint("deluge", {"add_paused": True, "stop_seed_at_ratio": True, "stop_seed_ratio": 2.0,
                                             "remove_seed_at_ratio": True, "move_completed": True})
        self.assertEqual([f["check"] for f in F], ["client-paused-add", "client-share-limit", "client-move-completed"])
        self.assertEqual(T.torrent_client_lint("deluge", {"add_paused": False, "stop_seed_at_ratio": True,
                                                          "remove_seed_at_ratio": False}), [])

    def test_nothing_read_nothing_said(self):
        self.assertEqual(T.torrent_client_lint("transmission", {}), [])
        self.assertEqual(T.torrent_client_lint("deluge", None), [])

    def test_reads_only(self):
        tr = T.TransmissionClient.__new__(T.TransmissionClient)
        seen = []
        tr.call = lambda m, **kw: seen.append((m, kw)) or {"start-added-torrents": True, "secret": "x"}
        self.assertEqual(tr.lint_settings(), {"start-added-torrents": True})
        self.assertEqual(seen[0][0], "session-get")
        self.assertIn("session-get", T.TransmissionClient.READ_METHODS)
        dl = T.DelugeClient.__new__(T.DelugeClient)
        got = []
        dl.call = lambda m, *a: got.append(m) or {"add_paused": False}
        self.assertEqual(dl.lint_settings(), {"add_paused": False})
        self.assertEqual(got, ["core.get_config_values"])
        self.assertIn("core.get_config_values", T.DelugeClient.READ_METHODS)

    def test_apps_page_shows_findings(self):
        rep = {"download_clients": [{"client": "Transmission", "ok": True, "connection": "ok", "findings": [
            T.finding("warn", "client-paused-add", "adds <paused>", "untick it")]}]}
        html = S.render_fleet(S.clean_report("fleet", rep))
        self.assertIn("Adds &lt;paused&gt;", html)
        self.assertIn("Fix: Untick it", html)


class WatchMerge(unittest.TestCase):
    def model(self, c):
        return types.SimpleNamespace(c=c)

    def test_jellyfin_alone_and_merged_latest_wins(self):
        st = {"k1": {"last": 100, "plays": 1}, "k2": {"last": 0, "plays": 0}}
        with mock.patch.object(T, "ms_watch_sources", return_value=["jellyfin"]), \
                mock.patch.object(T, "ms_watch_stats_cached", return_value=st):
            self.assertEqual(T.watch_data(self.model({"jellyfin": {}}), 1000), {"k1": 100})
            with mock.patch.object(T, "_tautulli_watch_last", return_value={"k1": 50, "k3": 70}):
                self.assertEqual(T.watch_data(self.model({"tautulli": {"url": "http://t"}, "jellyfin": {}}), 1000),
                                 {"k1": 100, "k3": 70})

    def test_unreadable_server_is_left_out(self):
        def boom(*a):
            raise RuntimeError("down")
        with mock.patch.object(T, "ms_watch_sources", return_value=["emby"]), \
                mock.patch.object(T, "ms_watch_stats_cached", side_effect=boom):
            self.assertIsNone(T.watch_data(self.model({"emby": {}}), 1000))

    def test_no_source(self):
        with mock.patch.object(T, "ms_watch_sources", return_value=[]):
            self.assertIsNone(T.watch_data(self.model({}), 1000))


class LidarrIntegrity(unittest.TestCase):
    def test_files_gets_only(self):
        calls = []

        class Cli:
            def get(self, path):
                calls.append(path)
                if path == "/artist":
                    return [{"id": 1, "artistName": "A", "statistics": {"trackFileCount": 2}},
                            {"id": 2, "artistName": "Empty", "statistics": {"trackFileCount": 0}}, {"id": True}]
                return [{"id": 9, "path": "/music/A/01.flac", "size": 5}, {"id": 10, "path": ""}]
        out = T.lidarr_files(Cli())
        self.assertEqual(calls, ["/artist", "/trackfile?artistId=1"])
        self.assertEqual([(i["title"], f["path"]) for i, f in out], [("A", "/music/A/01.flac")])
        self.assertFalse(hasattr(Cli, "put") or hasattr(Cli, "delete"))

    def test_config(self):
        self.assertFalse(T.INTEGRITY_DEFAULTS["lidarr"])
        self.assertEqual(T.integrity_conf_errors({"integrity_scan": {"lidarr": True}}), [])
        self.assertIn("integrity_scan.lidarr must be true or false",
                      T.integrity_conf_errors({"integrity_scan": {"lidarr": "yes"}}))


class LibFilter(unittest.TestCase):
    def model(self):
        m = types.SimpleNamespace(c={"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}})
        m.inst = lambda n: m.c["instances"].get(n)
        return m

    def test_exclude_and_app(self):
        m = self.model()
        T.lib_filter(m, types.SimpleNamespace(exclude=["radarr"], only=None, app=None))
        self.assertTrue(T.lib_skipped(m, "radarr"))
        self.assertFalse(T.lib_skipped(m, "sonarr"))
        T.lib_filter(m, types.SimpleNamespace(exclude=None, only=None, app="sonarr"))
        self.assertTrue(T.lib_skipped(m, "radarr"))
        self.assertFalse(T.lib_skipped(m, "sonarr"))
        self.assertTrue(T.lib_skipped(m, "other", "radarr"))       # the live app decides an unlisted library

    def test_only_and_exclude_overlap_refused(self):
        with self.assertRaises(T.Abort):
            T.lib_filter(self.model(), types.SimpleNamespace(exclude=["radarr"], only=["radarr"], app=None))

    def test_flags_on_every_only_command(self):
        with mock.patch.object(T, "Model", side_effect=RuntimeError("stop")):
            for flags in (["--exclude", "radarr"], ["--app", "sonarr"]):
                with self.assertRaises((RuntimeError, SystemExit)):
                    T.main(["audit"] + flags)
        with self.assertRaises(SystemExit):
            T.main(["audit", "--app", "lidarr"])


class PageBulk(H.Hub):
    def test_bulk_hide(self):
        svc = self.service(jobs={})
        self.reports()
        ids = [i["id"] for i in svc.fix_items() if i["area"] in ("dict", "trash")]
        self.assertTrue(ids)
        self.assertEqual(svc.ignore_fix_bulk(ids + ids, "30"), len(ids))
        self.assertTrue(all(svc.ignored.get(i) for i in ids))
        with self.assertRaises(ValueError):
            svc.ignore_fix_bulk(["problem:-:verify failed"], "30")
        with self.assertRaises(ValueError):
            svc.ignore_fix_bulk([f"dict:{n}" for n in range(S.BULK_HIDE_MAX + 1)], "30")
        with self.assertRaises(ValueError):
            svc.ignore_fix_bulk([], "30")

    def test_select_all_ticks_every_box(self):
        svc = self.service(jobs={})
        self.reports()
        page = S.render_fix(svc.fix_items(), tab="suggestions")
        self.assertIn(f"action='{S.BULK_HIDE_POST}'", page)
        self.assertIn("Select all in this section", page)
        self.assertFalse(any(" checked" in b.split(">")[0] for b in page.split("<input type=checkbox form=bh-")[1:]))
        on = S.render_fix(svc.fix_items(), tab="suggestions", select_all=True)
        self.assertIn("Clear the ticks", on)
        assert_scripts_ok(self, on)
        boxes = [x for x in on.split("<input type=checkbox form=bh-")[1:]]
        self.assertTrue(boxes and all(" checked" in b.split(">")[0] for b in boxes))
        # Select all is per section: ?select_all=<area> ticks only that section's rows
        areas = sorted(set(re.findall(r"type=checkbox form=bh-([a-z0-9_-]+)", page)))
        self.assertGreaterEqual(len(areas), 2)
        one = S.render_fix(svc.fix_items(), tab="suggestions", select_all=areas[0])
        for a in areas:
            bx = one.split(f"<input type=checkbox form=bh-{a} ")[1:]
            self.assertTrue(bx and all((" checked" in b.split(">")[0]) == (a == areas[0]) for b in bx), a)

    def test_lidarr_failure_gets_no_button(self):
        svc = self.service(jobs={})
        H.wj(self.state, "integrity-scan.json", {"failures": [
            {"instance": "lidarr", "app": "lidarr", "item": 1, "file": 9, "path": "/music/A/01.flac",
             "kind": sorted(S.arrtool.INTEGRITY_FAIL_KINDS)[0], "error": "x"},
            {"instance": "lidarr", "app": "lidarr", "item": 1, "file": 10, "path": "/music/A/02.flac",
             "kind": "timeout", "error": "y"}]})
        rows = [i for i in svc.fix_items() if i["area"] == "decode"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(any("Lidarr is only read here" in r["fix"] for r in rows))
        self.assertFalse(any(r.get("acts") for r in rows))


class BulkRename(unittest.TestCase):
    def test_pick_round_trip(self):
        self.assertEqual(S.parse_rename_pick(S.rename_pick(("sonarr", 5, 2), [7, 8])), ("sonarr", "5", "2", "7,8"))
        self.assertEqual(S.parse_rename_pick("radarr|5|"), ("radarr", "5", "", ""))
        key = S.arrtool.rename_key([{"file": 7, "new": "a"}])
        self.assertEqual(S.parse_rename_pick(S.rename_pick(("sonarr", 5, 2), [7], key)), ("sonarr", "5", "2", "7", key))
        for bad in ("radarr|0|", "radarr|5|\n", "../x|5|", "radarr|5||", "radarr|5|1|a"):
            with self.assertRaises(ValueError):
                S.parse_rename_pick(bad)

    def test_checkbox_only_where_rename_allowed(self):
        libs = {"radarr": {"app": "radarr", "mode": "manage"}, "prot": {"app": "radarr", "mode": "protect"}}
        x = {"item": 5, "title": "Film"}
        self.assertIn("form=brename", S.rename_btn("radarr", x, libs, set()))
        self.assertEqual(S.rename_btn("prot", x, libs, set()), "")
        self.assertIn(" checked", S.rename_btn("radarr", x, libs, set(), True))

    def svc(self):
        sv = S.Service.__new__(S.Service)
        sv._rename_title = lambda n, i, s: f"T{i}"
        return sv

    def test_preview_runs_each_single_rename_check(self):
        sv = self.svc()

        def args(f):
            if f["instance"] == "prot":
                raise ValueError("prot is protected without \"rename\": true")
            return [], ()
        sv.act_args = args
        sv.act_preview = lambda f: ({"files": [{"file": 3, "old": "a", "new": "b"}]} if f["item"] == "1"
                                    else {"files": []}, 0)
        done, refused = sv.bulk_rename_preview([("radarr", "1", ""), ("radarr", "2", ""), ("prot", "3", "")])
        self.assertEqual([k for k, _, _ in done], [("radarr", "1", "")])
        self.assertEqual(len(refused), 2)
        html = S.confirm_flat(S.bulk_rename_confirm_text(done, refused))
        self.assertIn("<td class='mut rnow'>a</td><td>b</td>", html)
        self.assertIn("<b>Undo:</b> none by button", html)

    def test_confirmed_sends_one_single_rename_each(self):
        sv = self.svc()
        sent = []

        def act(f):
            sent.append(f)
            if f["item"] == "2":
                raise BlockingIOError("wait")
            return {"ok": True}
        sv.act = act
        msg = sv.bulk_rename([("radarr", "1", "", "3", "k" * 16), ("radarr", "2", "", "4"), ("radarr", "9", "", "")],
                             understood=True)
        self.assertEqual([f["key"] for f in sent], ["k" * 16, ""])
        self.assertEqual([f["files"] for f in sent], ["3", "4"])
        self.assertTrue(all(f["do"] == "rename" for f in sent))
        self.assertIn("Renamed 1 title", msg)
        self.assertIn("Not renamed (2)", msg)

    def test_cap(self):
        self.assertLessEqual(S.BULK_RENAME_MAX, 10)


if __name__ == "__main__":
    unittest.main()
