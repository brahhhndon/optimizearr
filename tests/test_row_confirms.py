"""The row and torrent confirms (Apps fixes, Force import, torrents, Relabel, Put the date back): every one says what
happens, what stays and the undo in the confirm frame's own slots, in plain words, with a button that names the object.
Offline. Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import arrtool as T  # noqa: E402

H1 = "a" * 40
ROW = {"ok": True, "hash": H1, "name": "Some.Movie.2020", "category": "radarr", "tracker": "t.example", "size": 3e9}
FILES = {"files": [{"file": "/d/a.mkv", "quality": "Bluray-1080p", "size": 3e9, "episodes": "", "blocked": "Sample"}]}
OLD_NAMES = ("mover-pause", "space-pause", "plex-addedat", "media-addedat", "import-as", "deleteFiles")


def heading(text):
    m = re.match(r"\s*<h2>(.*?)</h2>", str(text), re.S)
    return S._html_words(m.group(1)) if m else ""


def act_cases():
    """(form, preview) for every do the act confirm page serves"""
    rows = {"rows": [ROW], "cap": 25, "quarantine": False}
    cases = [({"do": "monitor", "instance": "radarr", "title": "Heat"}, None),
             ({"do": "unmonitor", "instance": "radarr", "title": "Heat"}, None),
             ({"do": "queue-remove", "instance": "radarr", "title": "Heat", "release": "Heat.1995"},
              {"protocol": "torrent"}),
             ({"do": "queue-remove", "instance": "radarr", "title": "Heat"}, {"protocol": "usenet"}),
             ({"do": "queue-keep", "instance": "radarr", "title": "Heat", "release": "Heat.1995"},
              {"protocol": "torrent", "release": "Heat.1995", "client": "qb",
               "sends": "DELETE /queue/9?removeFromClient=false&blocklist=false&skipRedownload=false"
                        "&changeCategory=false"}),
             ({"do": "delete-file", "instance": "radarr", "title": "Heat", "path": "/m/h.mkv", "after": "search"},
              {"recycle": "/bin"}),
             ({"do": "delete-file", "instance": "radarr", "title": "Heat", "path": "/m/h.mkv"}, {"recycle": ""}),
             ({"do": "force-import", "instance": "radarr", "title": "Heat"}, FILES),
             ({"do": "import", "instance": "radarr", "title": "Heat"},
              "IMPORT /d/a.mkv (3.0 GB, x) Heat (1995) -> Heat (1995)"),
             ({"do": "replace-corrupt", "instance": "radarr", "title": "Heat"}, {"file": "a.mkv", "recycle": "/bin"}),
             ({"do": "remove-fake", "instance": "sonarr", "title": "Quiet Pines S02E05"},
              {"fname": "a.mkv", "size": 3e8, "verdict": "certain", "why": "it is small", "recycle": "/bin", "blocks": True}),
             ({"do": "lidarr-edition", "instance": "lidarr", "title": "Quiet Engines"},
              {"new": "the 5-track edition", "old": "the 7-track edition", "files": [{"file": "a.flac", "track": "A", "size": 3000000}]}),
             ({"do": "add-title", "instance": "radarr"}, {"app": "radarr", "arr_path": "/m/x", "root": "/m",
                                                            "files": 2, "gb": 3, "term": "x"}),
             ({"do": "unblock", "instance": "radarr", "title": "Heat"}, {"release": "r", "date": "2026-12-01"}),
             ({"do": "rename", "instance": "radarr", "title": "Heat"}, {"files": [{"old": "a", "new": "b"}]}),
             ({"do": "plex-fix-date", "title": "Heat"}, {"title": "Heat", "section": "1", "upgraded": 1764000000,
                                                          "old": 1764000100, "new": 1700000000, "source": "snapshot"}),
             ({"do": "ms-fix-date", "title": "Heat", "server": "jellyfin"},
              {"title": "Heat", "section": "1", "upgraded": 1764000000, "old": 1764000100, "new": 1700000000}),
             ({"do": "ms-refresh", "title": "Heat", "server": "emby"}, None),
             ({"do": "sweep-allow", "instance": "radarr", "title": "Heat"},
              {"key": "0123456789abcdef-handpicked", "holds": [["handpicked", "its file was picked by hand"]],
               "files": ["Heat (1995).mkv"], "files_n": 1})]
    for do in T.CLIENT_ACTIONS:
        cases.append(({"do": do, "target": H1}, dict(rows, expire_days=30, batch="qb20261210101010abcd")))
    fix = {"indexer-disable": [{"name": "Slow", "setting": "Enabled", "before": True, "after": False}],
           "indexer-priority": [{"name": "Slow", "setting": "Priority", "before": 25, "after": 50}],
           "indexer-reject-blocklisted": [{"name": "Slow", "setting": "Reject", "before": False, "after": True}],
           "prowlarr-app-reject": [{"name": "Radarr", "setting": "Sync Reject", "before": False, "after": True}],
           "delay-protocol": [{"name": "delay profile 1", "setting": "Preferred Protocol", "before": "usenet",
                               "after": "torrent"}],
           "mm-propers": [{"name": "Media management", "setting": "Propers", "before": "preferAndUpgrade",
                           "after": "doNotPrefer"}],
           "mm-episode-title": [{"name": "Media management", "setting": "Episode Title Required", "before": "always",
                                 "after": "bulkSeasonReleases"}],
           "prowlarr-retest": [{"name": "Slow", "setting": "test", "before": "", "after": "tested now"}],
           "arr-retest": [{"name": "Slow", "setting": "test", "before": "", "after": "tested now"}],
           "indexer-suggested": [{"name": "Slow", "setting": "Priority", "before": 25, "after": 10},
                                 {"name": "Fast", "setting": "Priority", "before": 25, "after": 40}],
           "cutoff-score": [{"name": "Any", "setting": "Upgrade Until Custom Format Score", "before": 10000,
                             "after": 2400}],
           "proxy-host": [{"name": "FlareSolverr", "setting": "Host", "before": "http://flaresolverr:8191/",
                           "after": "http://optimizearr:8191/"}],
           "prowlarr-sync": [], "indexer-delete": [{"name": "Old", "setting": "indexer", "before": "x",
                                                    "after": "deleted"}]}
    for do, rs in fix.items():
        title = {"prowlarr-retest": "Test Slow in Prowlarr now?", "arr-retest": "Test every enabled indexer in radarr now?",
                 "prowlarr-sync": "Sync Prowlarr?", "indexer-delete": "Delete Old from Prowlarr?",
                 "indexer-suggested": "Set the suggested priorities in Prowlarr?"}.get(
                     do, "Change Enabled in Prowlarr?")
        target = "20261213101010" if do == "indexer-suggested" else "5"
        cases.append(({"do": do, "instance": "radarr", "target": target}, {"title": title, "rows": rs}))
    return cases


class EveryActConfirm(unittest.TestCase):
    def test_every_do_says_what_happens_and_its_undo(self):
        dos = set()
        for f, p in act_cases():
            t = S.act_confirm_text(f, p)
            dos.add(f["do"])
            with self.subTest(do=f["do"], after=f.get("after")):
                self.assertTrue(getattr(t, "slots", {}).get("does"), "no What happens line")
                self.assertTrue(t.slots.get("undo"), "no Undo line")
                for old in OLD_NAMES:
                    self.assertNotIn(old, S.confirm_flat(t).replace("<code>", "").split("Details")[0])
        # a do that the page can send to the act confirm and that has no case here is a gap in this test
        for do in set(T.CONFIRM_ACTIONS) | set(T.CLIENT_ACTIONS) | {"force-import", "import", "replace-corrupt"}:
            self.assertIn(do, dos, do)

    def test_no_heading_is_the_arrs_field_name_or_a_job_id(self):
        for f, p in act_cases():
            h = heading(S.act_confirm_text(f, p))
            with self.subTest(do=f["do"]):
                self.assertFalse(re.match(r"^Change [A-Z].* in ", h), h)
                for old in ("mover-pause", "space-pause", "plex-addedat"):
                    self.assertNotIn(old, h)

    def test_no_confirm_button_is_one_bare_word(self):
        for f, p in act_cases():
            label = S.act_button_label(f, p)
            with self.subTest(do=f["do"], label=label):
                self.assertGreaterEqual(len(label.split()), 2, label)
        for do, label in {**S.FIX_CONFIRM_LABEL, **S.CLIENT_CONFIRM_LABEL}.items():
            with self.subTest(fallback=do):
                self.assertGreaterEqual(len(label.split()), 2, label)

    def test_buttons_carry_the_object_and_the_count(self):
        rows = {"rows": [dict(ROW, delete_files=True), dict(ROW, hash="b" * 40, delete_files=True)], "quarantine": False}
        self.assertEqual(S.act_button_label({"do": "qbit-remove-done"}, rows), "Remove 2 torrents")
        self.assertEqual(S.act_button_label({"do": "qbit-remove-done-files"}, rows), "Delete 2 torrents and their files")
        self.assertEqual(S.act_button_label({"do": "qbit-remove-done-files"}, dict(rows, quarantine=True)),
                         "Remove 2 torrents, files to quarantine")
        self.assertEqual(S.act_button_label({"do": "qbit-recheck"}, {"rows": [ROW]}), "Recheck 1 torrent")
        self.assertEqual(S.act_button_label({"do": "force-import"}, FILES), "Import 1 file")
        self.assertEqual(S.act_button_label({"do": "rename"}, {"files": [{"old": "a", "new": "b"}] * 3}),
                         "Rename 3 files")
        self.assertEqual(S.act_button_label({"do": "add-title"}, {"app": "sonarr"}), "Add to Sonarr")


class TheSixAppsFixes(unittest.TestCase):
    def parts(self, do, before, after, name="Slow"):
        return S.fix_parts({"do": do, "instance": "radarr"},
                           {"rows": [{"name": name, "setting": "S", "before": before, "after": after}]})

    def test_headings_and_buttons_say_the_effect(self):
        self.assertEqual(self.parts("indexer-disable", True, False), ("Turn off the indexer Slow in Prowlarr?",
                                                                       "Disable it"))
        self.assertEqual(self.parts("indexer-priority", 25, 50), (
            "Set Slow's priority in Prowlarr to 50, the lowest?", "Set priority to 50"))
        self.assertEqual(self.parts("indexer-reject-blocklisted", False, True),
                         ("Have radarr refuse torrents you already blocklisted?", "Turn it on"))
        self.assertEqual(self.parts("delay-protocol", "usenet", "torrent"),
                         ("Have radarr prefer torrents when both are found?", "Prefer torrents"))
        self.assertEqual(self.parts("mm-propers", "preferAndUpgrade", "doNotPrefer"),
                         ("Stop radarr upgrading to Propers and Repacks on its own?", "Set Do not Prefer"))
        self.assertEqual(self.parts("mm-episode-title", "always", "bulkSeasonReleases"),
                         ("Let radarr import season packs before episode titles are known?",
                          "Set Only for Bulk Season Releases"))

    def test_an_undo_reads_as_putting_back(self):
        self.assertEqual(self.parts("indexer-disable", False, True),
                         ("Turn the indexer Slow back on in Prowlarr?", "Turn it back on"))
        h, b = self.parts("indexer-priority", 50, 25)
        self.assertEqual((h, b), ("Put Slow's priority back to 25 in Prowlarr?", "Put it back"))
        self.assertEqual(self.parts("mm-propers", "doNotPrefer", "preferAndUpgrade")[1], "Put it back")

    def test_the_arrs_own_title_and_field_are_in_the_details(self):
        t = S.fix_confirm_text({"do": "indexer-disable", "instance": "", "target": "5"},
                               {"title": "Change Enabled in Prowlarr?",
                                "rows": [{"name": "Slow", "setting": "Enabled", "before": True, "after": False}]})
        self.assertNotIn("Change Enabled", str(t))
        self.assertIn("Change Enabled in Prowlarr?", t.slots["detail"])
        self.assertIn("Apps → <a href='/apps#changed'>Changed from this page</a>", t.slots["undo"])
        self.assertNotIn("Journaled", S.confirm_flat(t))


class TheTorrentTicks(unittest.TestCase):
    def test_remove_with_files_names_the_one_outcome_that_applies(self):
        for do in ("qbit-remove-done-files", "qbit-remove-unreg-files"):
            self.assertIn("deleted for good", S.danger_check(do, False))
            self.assertIn("move to the quarantine", S.danger_check(do, True))
            self.assertNotIn("otherwise", S.danger_check(do, True))
            self.assertEqual(S.danger_check(do), S.CLIENT_UNDERSTOOD[do])      # the server's refusal quotes this one

    def test_the_page_shows_the_tick_for_the_outcome(self):
        for q, word in ((False, "deleted for good"), (True, "move to the quarantine")):
            t = S.act_confirm_text({"do": "qbit-remove-done-files"}, {"rows": [ROW], "quarantine": q})
            page = S.render_confirm("Confirm", t, S.ACT_POST, {}, S.act_button_label(
                {"do": "qbit-remove-done-files"}, {"rows": [ROW], "quarantine": q}), "/fix", danger=True,
                check=S.danger_check("qbit-remove-done-files", q), **t.slots)
            self.assertIn(word, page[page.index("name=understood"):])

    def test_the_pause_resumes_are_named_as_the_page_names_them(self):
        for do, word in (("qbit-mover-resume", "stopped for the Unraid mover"),
                         ("qbit-space-resume", "stopped because the disk was nearly full")):
            self.assertIn(word, heading(S.client_confirm_text({"do": do}, {"rows": [ROW]})))
        self.assertIn("paused for the mover…", S.pause_held_words("MOVER PAUSE RESUME FAILED: x", "mover"))
        self.assertIn("paused for low space…", S.pause_held_words("SPACE PAUSE RESUME FAILED: x", "space"))


class ConfirmsThatUseTheFrameDirectly(unittest.TestCase):
    def test_queue_undo_relabel_and_bulk_rename_carry_the_three_lines(self):
        q = S.render_queue_bulk_confirm({"rows": [{"id": 1, "title": "T", "instance": "r", "protocol": "torrent",
                                                   "from_client": True}]})
        u = S.render_undo_confirm({"rows": [{"title": "T", "change": "c", "from": "a", "to": "b"}],
                                   "journal": "plex-addedat-20261210-101010.jsonl", "label": "Plex dates added"})
        r = S.render_relabel_confirm({"rows": [{"title": "T", "file": "f", "from": "", "to": "G"}], "row": "x",
                                      "library": "radarr", "stored": "", "found": "G"})
        b = S.confirm_flat(S.bulk_rename_confirm_text([(("radarr", 1, None), "T", [{"old": "a", "new": "b"}])], []))
        for name, page in (("queue", q), ("undo", u), ("relabel", r), ("rename", b)):
            with self.subTest(name):
                self.assertIn("What happens:", page)
                self.assertIn("What stays as it is:", page)
                self.assertIn("Undo:", page)
        self.assertIn("Plex dates added", u)
        self.assertIn("(none)", r)
        self.assertNotIn("(nothing)", r)
        self.assertNotIn("labels-….jsonl</code>.", r[:r.index("Details")])           # the command sits in Details
        self.assertIn("Queue cleaning", q)


class JobPillAndLegend(unittest.TestCase):
    def test_the_failed_pill_says_it_in_words_before_the_code(self):
        pill = S.job_pill("audit", {"rc": 2, "fails": 1})[1]
        self.assertIn("The job stopped with an error (exit code 2); its log has the details", pill)
        self.assertIn(">failed<", pill)
        self.assertIn("ran out of time", S.job_pill("audit", {"rc": 124, "fails": 1})[1])


class QueueUsenetNeedsYou(unittest.TestCase):
    def setUp(self):
        self._auth = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True

    def tearDown(self):
        S.PAGE_AUTH_FN = self._auth

    def test_a_usenet_row_without_import_links_the_arr(self):
        libs = {"radarr": {"app": "radarr", "mode": "tiered", "ui": "http://radarr:7878"}}
        r = {"instance": "radarr", "downloadId": "SABnzbd_nzo_1", "queue_id": 4, "movieId": 1, "title": "Film",
             "release": "Film.2020.1080p.x265-GRP", "protocol": "usenet", "category": "needs_you", "detail": "why"}
        cell = S.queue_act_cell(r, libs, None, "q-x")
        self.assertNotIn("value='import'", cell)
        self.assertTrue(cell.startswith("<a class=btn href='http://radarr:7878/activity/queue'"), cell[:120])
        self.assertIn("Open in Radarr ↗", cell)
        # the why moved into the Why cell (1.0.4): the buttons' column keeps only buttons
        self.assertNotIn("No Import… here", cell)
        # round 26: with Open in Radarr ↗ on the row (its hover says where), the group's lead says why; no line
        self.assertEqual(S.queue_noimport_note(r, libs), "")
        self.assertIn("title='Import it there: Activity → Queue → Manual Import (opens in a new tab)'", cell)
        note = S.queue_noimport_note(r, {"radarr": {"app": "radarr", "mode": "tiered"}})   # no address: the line
        self.assertIn(">Import it in Radarr: Activity → Queue → Manual Import.<", note)      # 1.3.0: no button it lacks
        self.assertIn("its Remove Completed setting", note)                  # the hover says why
        self.assertNotIn("known off", note)


if __name__ == "__main__":
    unittest.main()
