"""Leaks and scoping: redaction of X-Plex-Token headers, the qBittorrent SID cookie
and journaled error text; Plex rows on /title only for that title; qBittorrent removals fail closed when a configured
arr is unreachable; the cross-seed hardlink check fails closed on a torrent folder that isn't here; Tautulli is read
past page 1 for a per-season delete; skip-files writes go in chunks of 1000; integrity-scan keeps an unread library's
cache; About's key/value table isn't hidden on a phone; season labels escaped; a bad report size never crashes;
HEAD /wanted?lib= never runs a read; \\Z anchors; Usenet folders compared without case; Templates filters combine,
its toolbar Refresh, and pages reload while their own job runs.
Run: python3 -m unittest discover -s tests -v"""
import argparse, json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_ffprobe_scan as FS  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_ui as U  # noqa: E402
import test_title_page as P3  # noqa: E402


class Redaction(unittest.TestCase):
    def test_headers_and_cookie(self):
        self.assertEqual(T.redact("X-Plex-Token: abcDEF123xyz"), "X-Plex-Token: [redacted]")
        self.assertEqual(T.redact("url?X-Plex-Token=abc123&x=1"), "url?X-Plex-Token=[redacted]&x=1")
        self.assertEqual(T.redact("Cookie: SID=Zx9kQ2+abc; path=/"), "Cookie: SID=[redacted]; path=/")
        self.assertEqual(T.redact("password=ab;cd ef"), "password=[redacted] ef")      # ';' doesn't cut it short
        self.assertEqual(T.redact("guid=123"), "guid=123")

    def test_journal_error_is_redacted(self):
        with tempfile.TemporaryDirectory() as d:
            j = T.Journal(os.path.join(d, "j.jsonl"))
            j.write("radarr", "PUT", "/x", {}, phase="error", error="HTTP 500: apikey=" + "a" * 32 + " X-Plex-Token: s3cr3t")
            with open(j.path) as fh:
                row = json.loads(fh.read())
        self.assertNotIn("a" * 32, row["error"])
        self.assertNotIn("s3cr3t", row["error"])

    def test_handler_errors_go_through_the_redactor(self):
        src = _testenv.service_source()
        handler = src[src.index("\nclass Handler"):]
        self.assertNotIn("str(e)", handler.replace("flash_error(str(e))", ""))
        self.assertNotRegex(handler, r"f\"[^\"]*\{e\}")


class QueueIds(unittest.TestCase):
    def test_unreachable_arr_fails_closed(self):
        class Cli:
            def get(self, path):
                if not path.startswith("/queue"):
                    return [] if path == "/health" else {"startTime": "2020-01-01T00:00:00Z"}
                return {"records": [{"downloadId": "ABC"}], "totalRecords": 1}
        m = argparse.Namespace(c={"instances": {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}})
        cl = {"radarr": (Cli(), "radarr", "6")}
        self.assertEqual(T.arr_queue_ids(cl), {"abc"})                      # without the model: as before
        self.assertIsNone(T.arr_queue_ids(cl, m))                           # Sonarr configured but not reached
        cl["sonarr"] = (Cli(), "sonarr", "4")
        self.assertEqual(T.arr_queue_ids(cl, m), {"abc"})


class Hardlinks(unittest.TestCase):
    def test_missing_root_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            idx, why = T._hardlink_index([d, os.path.join(d, "..", "not-here-xyz")])
            self.assertIsNone(idx)
            self.assertIn("not readable here", why)
            idx, why = T._hardlink_index([d, "/data/usenet/complete"])       # Usenet is never walked, not an error
            self.assertEqual((idx, why), ({}, ""))


class TautulliPaging(unittest.TestCase):
    def test_per_season_reads_past_page_one(self):
        pages = [[{"parent_media_index": 2, "stopped": 2000, "watched_status": 1}] * 3,
                 [{"parent_media_index": 1, "stopped": 1000, "watched_status": 1}],
                 [{"parent_media_index": 1, "stopped": 500, "watched_status": 1}]]
        read = []

        def rows(*a, **k):
            for p in pages:
                read.append(1)
                yield p

        class PC:
            def get(self, path):
                return {"Metadata": [{"index": 1}] if path.endswith("/children") else [{"lastViewedAt": None}]}
        m = argparse.Namespace(c={"tautulli": {"url": "http://t", "api_key_env": "X"}})
        with mock.patch.object(T, "ls_server", lambda conf, n: "plex"), \
                mock.patch.object(T, "ls_client", lambda model, srv: PC()), \
                mock.patch.object(T, "_tautulli_rows", rows):
            got = T.ls_last_played_now(m, {}, "sonarr", "sonarr", "42", [1], 365, 3000)
            self.assertEqual(got, 1000)
            self.assertEqual(len(read), 2)                    # stops at the first page holding a season 1 play
            read.clear()
            self.assertEqual(T.ls_last_played_now(m, {}, "sonarr", "sonarr", "42", None, 365, 3000), 2000)
            self.assertEqual(len(read), 1)


class SkipFilesChunks(QW.Act):
    def test_over_1000_files(self):
        self.fake.files = {QW.H1: [{"index": 0, "name": "M/M.mkv", "size": 4e9, "priority": 1}] +
                           [{"index": i, "name": f"M/x{i}.nfo", "size": 10, "priority": 1} for i in range(1, 1502)]}
        snap = self.snap(QW.tor(QW.H1, progress=0.4))
        self.act("qbit-skip-files", QW.H1, snap)
        prio = [p[1] for p in self.fake.posts if p[0] == "torrents/filePrio"]
        self.assertEqual([len(p["id"].split("|")) for p in prio], [1000, 501])
        self.act("qbit-undo", self.out[-1]["batch"], snap)
        back = [p[1] for p in self.fake.posts if p[0] == "torrents/filePrio"][2:]
        self.assertEqual(sorted(len(p["id"].split("|")) for p in back), [501, 1000])
        self.assertTrue(all(p["priority"] == "1" for p in back))
        self.assertTrue(T.qbit_write_refusal("torrents/filePrio", {"hash": QW.H1, "id": "|".join(["1"] * 1001),
                                                                   "priority": "0"}, 50))


class IntegrityCache(FS.Scan):
    def test_unread_library_keeps_its_cache(self):
        self.install()
        self.scan()
        cp = os.path.join(self.model.state_dir, T.INTEGRITY_CACHE)
        with open(cp) as fh:
            before = json.load(fh)
        real = T.storage_read

        def flaky(cli, app):
            if app == "sonarr":
                raise RuntimeError("down")
            return real(cli, app)
        with mock.patch.object(T, "storage_read", flaky):
            self.scan()
        with open(cp) as fh:
            after = json.load(fh)
        self.assertTrue(set(before) <= set(after), set(before) - set(after))


class TitleContextPlex(P3.Base):
    def test_library_rows_need_this_title(self):
        U.wj(os.path.join(self.sd, "plex-check.json"), {"at": "x", "sections": [], "missing": [
            {"instance": "radarr", "title": "Heat", "year": 1995, "path": "/m/h.mkv"},
            {"instance": "radarr", "title": "Alien", "year": 1979, "path": "/m/a.mkv"},
            {"instance": "radarr", "item": 7, "title": "Heat", "path": "/m/other.mkv"}]})
        ctx = self.svc.title_context("radarr", 5, "Heat", 1995, "radarr")
        self.assertEqual([r["path"] for r in ctx["plex"]], ["/m/h.mkv"])


class Pages(unittest.TestCase):
    def test_about_rows_stay_on_a_phone(self):
        html = S.cardify("<table><tr><th>arrtool</th><td>3.1</td></tr><tr><th>Python</th><td>3.12</td></tr></table>")
        self.assertNotIn("class=cards", html)
        self.assertIn("class=cards", S.cardify("<table><tr><th>a</th><th>b</th></tr><tr><td>1</td><td>2</td></tr>"
                                               "</table>"))

    def test_num_and_season_label(self):
        self.assertEqual([S._num(x) for x in ("12.5", None, "x", True, float("nan"), 3)], [12.5, 0, 0, 0, 0, 3])
        res = dict(P3.SERIES, files=[dict(P3.SERIES["files"][0], season="<b>", size="big")])
        html = S.render_title(res, {}, [], P3.TitleRender.LIBS, {})
        self.assertNotIn("Season <b>", html)

    def test_templates_filters_combine_and_refresh(self):
        rep = {"at": "2026-12-08T05:40:00", "notes": [], "templates": [
            {"id": "trash:radarr:x", "source": "TRaSH", "app": "radarr", "name": "X", "value": {"qualities": ["A"],
             "cutoff": "A", "upgrade_allowed": True}}]}
        html = S.render_templates(rep, {}, {"app": "radarr"})
        self.assertIn("href='/templates?source=TRaSH&app=radarr'", html.replace("&amp;", "&"))
        self.assertIn("action='/jobs/run'", html)                           # the toolbar's Refresh
        self.assertIn("value='profile-templates'", html)

    def test_page_reloads_while_its_job_runs(self):
        old = S.JOB_INFO_FN
        self.addCleanup(lambda: setattr(S, "JOB_INFO_FN", old))
        S.JOB_INFO_FN = lambda n: {"running": n == "fleet"}
        self.assertIn("http-equiv=refresh content=15", S.page("Apps", "<p>x</p>"))
        S.JOB_INFO_FN = lambda n: {}
        self.assertNotIn("http-equiv=refresh", S.page("Apps", "<p>x</p>"))

    def test_theme_color_follows_the_theme(self):
        old = S.THEME_FN
        self.addCleanup(lambda: setattr(S, "THEME_FN", old))
        S.THEME_FN = lambda: "light"
        self.assertIn("content='#10171f'", S.page("About", ""))


class Anchors(unittest.TestCase):
    def test_trailing_newline_refused(self):
        self.assertIsNone(S._HHMM.match("04:00\n"))
        self.assertIsNone(S.TEMPLATE_ID_RX.match("trash:radarr:x\n"))
        self.assertIsNone(T.TRASH_QP_FILE_RX.match("a.json\n"))
        self.assertFalse(any(rx.match("/api/v1/request/5\n") for rx in T.SEERR_CLEAR_SHAPES))

    def test_usenet_folders_any_case(self):
        self.assertTrue(T.usenet_forbidden("/Data/SAB/Complete/x.mkv", ["/data/sab"]))
        self.assertFalse(T.usenet_forbidden("/data/sabnzbd-other/x", ["/data/sab"]))


class HeadWanted(P3.Http):
    def test_head_never_reads(self):
        self.start()
        ck = self.set_password()
        self.assertEqual(self.req("HEAD", "/wanted?lib=radarr", ck)[0], 405)


if __name__ == "__main__":
    unittest.main()
