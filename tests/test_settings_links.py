"""Errors and hints say where to fix them: settings_links_html links the Settings places a sentence of ours names
(fixed addresses, once each), and the pages that printed an error or a "Settings → …" with no way there now give
the plain words and a link. Made-up names only. Run from the tool folder: python3 -m unittest discover -s tests -v"""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402


class Helper(unittest.TestCase):
    def test_links_each_place_once_and_escapes(self):
        h = S.settings_links_html("<b> Add it on Settings → Integrations, then Settings → Integrations again.")
        self.assertIsInstance(h, S.Html)
        self.assertTrue(h.startswith("&lt;b&gt; "))
        self.assertEqual(h.count("<a href='/settings?tab=integrations'>Settings → Integrations</a>"), 1)
        self.assertEqual(h.count("Settings → Integrations"), 2)

    def test_longest_place_wins(self):
        h = S.settings_links_html("Pick it on Settings → Rules → Leaving Soon; the connection is on Settings → "
                                  "General → Connection.")
        self.assertIn("<a href='/settings?tab=rules&amp;open=leaving_soon#int-leaving_soon'>Settings → Rules → "
                      "Leaving Soon</a>", h)
        self.assertIn("<a href='/settings?tab=general#connection'>Settings → General → Connection</a>", h)
        self.assertNotIn("<a href='/settings?tab=rules'>", h)

    def test_every_place_is_a_fixed_settings_address(self):
        for k, u in S.SETTINGS_LINK_PLACES:
            self.assertTrue(k.startswith("Settings → "), k)
            self.assertTrue(u.startswith("/settings?tab="), u)

    def test_the_arrs_own_settings_stay_words(self):
        cfg = W.fixture()
        h = S._wiz_libraries(S.wizard_draft_from_config(cfg), W.ctx(cfg, found=None))
        self.assertIn("in the arr: Settings → General → API Key", h)
        self.assertNotIn(">Settings → General</a> → API Key", h)


class LeavingSoon(unittest.TestCase):
    def test_needs_a_server_links_both_places(self):
        h = S.render_leaving_soon({"enabled": True, "grace_days": 14, "needs_server": S.ls_needs_server({})})
        self.assertIn("<a href='/settings?tab=integrations'>Settings → Integrations</a>", h)
        self.assertIn("<a href='/settings?tab=rules&amp;open=leaving_soon#int-leaving_soon'>", h)

    def test_a_failed_write_is_an_error_box(self):
        rep = {"at": "2026-12-07T02:45:00", "mode": "apply", "libraries": [
            {"instance": "radarr", "section": "Movies", "server": "plex", "added": [], "removed": [], "in": [],
             "waiting": [], "failed": ["Glass <Harbor>: not added"], "skipped": {}}]}
        d = {"now": "2026-12-07T09:00:00", "enabled": True, "collection": "Leaving Soon", "grace_days": 14,
             "job": {"enabled": False}, "last_run": S.clean_ls_report(rep), "undo": None}
        h = S.render_leaving_soon(d)
        self.assertIn("<div class='bad errbox'>Failed: <span class=errp>Glass &lt;Harbor&gt;: not added</span>", h)
        self.assertNotIn("FAILED:", h)


class MediaServers(unittest.TestCase):
    def test_plex_folder_note_links_the_card(self):
        d = {"configured": True, "jobs": {}, "plex_check": {"at": "2026-12-07T10:00:00", "counts": {},
                                                             "instances": {"radarr": {"files": 5, "missing": 0,
                                                                                      "in_plex_roots": False}}}}
        h = S.render_plex(d, None)
        self.assertNotIn("path_map?", h)
        self.assertIn("set Folders on <a href='/settings?tab=integrations&amp;open=plex#int-plex'>Plex&#x27;s "
                      "card</a>", h)

    def test_plex_no_report_offers_check_now(self):
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"run_now": True, "enabled": True}):
            h = S.render_plex({"configured": True, "jobs": {}}, None)
        self.assertNotIn("Tasks has Run now", h)
        self.assertIn(">Check now</button>", h)
        self.assertIn("value='plex-check'", h)

    def jf(self, **kw):
        return dict({"configured": True, "server": "jellyfin", "label": "Jellyfin", "jobs": {}}, **kw)

    def test_jellyfin_folder_note_links_the_card(self):
        d = self.jf(check={"at": "2026-12-07T10:00:00", "counts": {}, "watch_read": True,
                           "instances": {"radarr": {"files": 5, "missing": 0, "in_plex_roots": False}}})
        h = S.render_media(d)
        self.assertNotIn("path_map?", h)
        self.assertIn("<a href='/settings?tab=integrations&amp;open=jellyfin#int-jellyfin'>Jellyfin&#x27;s card</a>",
                      h)

    def test_jellyfin_failed_check_says_why_and_checks_again(self):
        failed = {"run_now": True, "enabled": True, "rc": 2, "last": "2026-12-07T10:00:00",
                  "summary": "MEDIA CHECK FAILED: connection refused"}
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: failed if n == "media-check" else None):
            h = S.render_media(self.jf())
        self.assertIn("The last check failed:", h)
        self.assertIn(">Check again</button>", h)
        self.assertNotIn("Tasks has Run now", h)

    def test_jellyfin_no_report_offers_check_now(self):
        with mock.patch.object(S, "JOB_INFO_FN", lambda n: {"run_now": True, "enabled": True}):
            h = S.render_media(self.jf())
        self.assertIn(">Check now</button>", h)
        self.assertIn("value='media-check'", h)


class Apps(unittest.TestCase):
    def test_detect_deletions_error_says_what_to_do(self):
        h = S.render_detect_deletions({"at": "2026-12-07T10:00:00", "instances": {
            "radarr": {"error": "HTTP 401 Unauthorized", "refreshed": [{"title": "X", "id": 1, "why": "gone",
                                                                       "error": "connection refused"}]}}})
        self.assertIn("href='/settings?tab=keys'", h)
        self.assertIn("The exact error: <code>HTTP 401 Unauthorized</code>", h)
        self.assertIn("The exact error: <code>connection refused</code>", h)

    def test_backup_check_note_and_failing_row(self):
        h = S.render_backup_check({"at": "2026-12-07T10:00:00", "note": (
            "needs the appdata folder mounted (connection method local): the backups are read from each arr's "
            "Backups folder there"), "instances": {"radarr": {"backup": "b.zip", "ok": False,
                                                            "result": ["integrity check failed"]}}})
        self.assertIn("<a href='/settings?tab=general#connection'>Settings → General → Connection</a>", h)
        self.assertIn("Make a new backup in the arr (System → Backup), then Check again.", h)


class Indexers(unittest.TestCase):
    def test_not_read_points_at_apps(self):
        h = S.render_prowlarr_sync({"prowlarr": {"sync": [{"arr": "radarr", "state": "not read"}]}})
        self.assertIn("its indexers were not read: see its row on <a href='/apps#unreachable'>Apps</a>", h)

    def test_health_errors_say_what_to_do(self):
        rep = {"indexers": [], "indexer_health": {"error": "connection refused", "status_error": "/indexerstatus not read (x)",
                                  "cloudflare_error": "Cloudflare cache not read: timed out", "rows": []}}
        h = S.render_scorecard(rep)
        self.assertIn("Prowlarr isn&#x27;t answering", h)
        self.assertIn("The exact error: <code>connection refused</code>", h)
        self.assertIn("Cloudflare cache not read: timed out", h)


class EmptyStates(unittest.TestCase):
    def test_no_library_links_settings_and_the_wizard(self):
        for h in (S.render_profiles({"libraries": []}),):
            self.assertIn("Add one on <a href='/settings?tab=libraries'>Settings → Libraries</a>, or run the "
                          "<a href='/wizard'>setup wizard</a>.", h)
        with open(S.__file__, encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("Add one on Settings → Libraries, or run the setup wizard.", src)

    def test_integrity_scan_without_a_folder_map_names_folders(self):
        h = S._storage_integrity({"integrity": {"at": "2026-12-07T10:00:00", "skipped": "no storage.path_map"}}, {})
        self.assertIn("Folders on <a href='/settings?tab=general#folders'>Settings → General</a>", h)
        h = S._storage_integrity({"integrity": {"at": "2026-12-07T10:00:00", "skipped": "ffprobe not installed"}}, {})
        self.assertNotIn("tab=general#folders", h)

    def test_setup_hint_and_wizard_search_line_link(self):
        cfg = W.local()
        h = S._wiz_jobs(S.wizard_draft_from_config(cfg), W.ctx(cfg))
        self.assertIn("in place; <a href='/settings?tab=schedule'>Settings → Schedule</a> has its switch.", h)
        st = {"checklist": [["private trackers", False, "list them on Settings → Rules → Queue cleaning rules, or "
                                                        "answer No"]], "setup_na": {}}
        h = S.render_setup(st)
        self.assertIn("<a href='/settings?tab=rules&amp;open=queue_clean#int-queue_clean'>Settings → Rules → Queue "
                      "cleaning rules</a>", h)


if __name__ == "__main__":
    unittest.main()
