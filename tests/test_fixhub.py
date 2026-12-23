"""The To fix hub: one list of everything that needs the owner, from every report. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, http.client, json, os, sys, unittest, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402


def wj(state, name, data):
    os.makedirs(state, exist_ok=True)
    with open(os.path.join(state, name), "w") as fh:
        json.dump(data, fh)


class Hub(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def reports(self, extra_lang=False):
        st = self.state
        wj(st, "import-check.json", {"instances": {"radarr": {"rows": [
            {"title": "Film", "year": 2001, "file_id": 7, "file": "Film.mkv",
             "problems": ["first audio track is Italian (ita/eng); players start with it"] + (["no audio track"] if extra_lang else [])}]}}})
        wj(st, "hdr-audit.json", {"instances": {"radarr4k": {"rows": [
            {"title": "Bond", "year": 1999, "range": "DV", "group": "X", "problems": [S.arrtool.HDR_FLAGS["DV"]]},
            {"title": "Show", "season": 1, "range": "SDR", "group": "", "problems": ["SDR at 2160p: x"]},
            {"title": "Show", "season": 1, "range": "SDR", "group": "", "problems": ["SDR at 2160p: x"]}]}}})
        wj(st, "group-audit.json", {"instances": {"sonarr": {"rows": [
            {"title": "A", "file": "a.mkv", "stored": "10bit-HDS", "found": "HDS", "fix": "relabel-groups (group_relabel)"},
            {"title": "B", "file": "b.mkv", "stored": "10bit-HDS", "found": "HDS", "fix": "relabel-groups (group_relabel)"}],
            "size_outliers": [{"title": "C", "file": "c.mkv", "gbh": 0.4, "group": "Sev", "median": 1.5, "n": 9,
                               "res": 1080, "codec": "x265"}]}}})
        wj(st, "queue-clean.json", {"rows": [{"instance": "radarr", "downloadId": "abc", "title": "Q",
                                              "category": "needs_you", "detail": "no match"}]})
        wj(st, "dict-watch.json", {"rows": [{"group": "Flights", "kind": "dict_banned_ranked", "note": "bans"}]})
        wj(st, "trash-watch.json", {"rows": [{"group": "SoLaR", "kind": "tier_mismatch", "note": "TRaSH tier 2"},
                                             {"group": "Old", "kind": "conflict", "ack": True}]})
        wj(st, "search-report.json", {"give_up": [{"key": "radarr:5", "streak": 6, "near": [["too small", 3]]}]})

    def test_items_from_every_report(self):
        svc = self.service(jobs={})
        self.reports()
        items = svc.fix_items()
        by = {}
        for i in items:
            by.setdefault(i["area"], []).append(i)
        self.assertEqual(set(by), {"language", "hdr", "group", "size", "queue", "dict", "trash", "search"})
        self.assertEqual(len(by["hdr"]), 2)                              # two episodes, one row
        self.assertIn("2 files", by["hdr"][1]["what"])
        self.assertIn("HDR10 base layer", by["hdr"][0]["fix"])
        self.assertIn("relabel-groups", by["group"][0]["cmd"])
        self.assertIn("2 files", by["group"][0]["what"])
        self.assertEqual([i["what"] for i in by["trash"]], ["SoLaR"])     # acknowledged ones stay out
        self.assertEqual(len({i["id"] for i in items}), len(items))
        page = S.render_fix(items)
        self.assertIn("Audio language", page)
        self.assertIn(">Hide this row:<", page)
        self.assertEqual(svc.fix_counts(items)["hdr"], 1)            # 1.1.3: the plain SDR season is a note
        self.assertTrue(svc.summary()["to_fix"] >= 8)
        self.assertIn('optimizearr_to_fix{area="hdr"} 1', svc.metrics())

    def test_broken_and_language_split(self):
        svc = self.service(jobs={})
        self.reports(extra_lang=True)
        areas = sorted(i["area"] for i in svc.fix_items() if i["library"] == "radarr" and i["area"] not in ("queue", "search"))
        self.assertEqual(areas, ["import", "language"])

    def test_ignore_and_problems_cannot_be_ignored(self):
        svc = self.service(jobs={})
        self.reports()
        hid = next(i["id"] for i in svc.fix_items() if i["area"] == "dict")
        svc.ignore_fix(hid, "30")
        self.assertNotIn("dict", svc.fix_counts())
        svc.ignore_fix(hid, "0")
        self.assertIn("dict", svc.fix_counts())
        svc.ignore_fix(hid, "forever")
        self.clock.advance(hours=24 * 400)
        self.assertNotIn("dict", svc.fix_counts())
        with self.assertRaises(ValueError):
            svc.ignore_fix("problem:-:verify failed", "30")
        again = self.service(jobs={})                                     # survives a restart
        self.assertEqual(again.ignored.get(hid), "forever")

    def test_scan_baseline_then_alerts_only_new(self):
        svc = self.service(jobs={})
        self.reports()
        got = []
        svc.notifier = lambda t, m, level=None, key=None: got.append((t, m, level))
        self.assertTrue(svc.fix_scan("hdr-audit"))                        # baseline: new rows, but no alert
        self.assertEqual(got, [])
        self.assertEqual(svc.fix_scan("hdr-audit"), [])
        wj(self.state, "hdr-audit.json", {"instances": {"radarr4k": {"rows": [
            {"title": "New Film", "year": 2020, "range": "DV", "group": "Y", "problems": [S.arrtool.HDR_FLAGS["DV"]]}]}}})
        new = svc.fix_scan("hdr-audit")
        self.assertEqual([i["what"] for i in new], ["New Film (2020)"])
        self.assertEqual(got[-1][2], "low")
        self.assertIn("4K HDR: 1", got[-1][1])
        self.assertTrue(any(i.get("new") for i in svc.fix_items()) is False)  # seen now

    def test_job_run_triggers_scan(self):
        svc = self.service(jobs={})
        self.reports()
        svc.fix_seen = {"ids": ["x"]}
        svc.run_job("import-check")
        self.assertTrue(any(i.startswith("language:") for i in svc.fix_seen["ids"]))

    def test_weekday_schedule(self):
        sun = {"at": "06:00", "weekday": "sun"}
        fri = datetime.datetime(2026, 12, 4, 12, 0)
        self.assertEqual(S.next_run(sun, fri), datetime.datetime(2026, 12, 6, 6, 0))
        self.assertEqual(S.next_run(sun, datetime.datetime(2026, 12, 6, 6, 0)), datetime.datetime(2026, 12, 13, 6, 0))
        with self.assertRaises(ValueError):
            S.service_config({"service": {"jobs": {"hdr-audit": {"weekday": "someday", "at": "06:00"}}}})
        self.assertEqual(S.service_config({})["jobs"]["hdr-audit"]["weekday"], "sun")
        self.assertNotIn("weekday", S.service_config(
            {"service": {"jobs": {"hdr-audit": {"every_hours": 24}}}})["jobs"]["hdr-audit"])

    def test_http_page_and_ignore_post(self):
        svc = self.service({"drift": {"enabled": False}})
        self.reports()
        srv = S.make_server(svc, 0, "127.0.0.1")
        _testenv.serve(srv)
        port = srv.server_address[1]
        host = f"127.0.0.1:{port}"

        def req(method, path, body=None, headers=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, data
        try:
            code, body = req("GET", "/fix?area=hdr")
            self.assertEqual(code, 200)
            self.assertIn(b"4K HDR", body)
            self.assertNotIn(b"Audio language <span", body)
            code, body = req("GET", "/api/fix")
            self.assertEqual(json.loads(body)["counts"]["dict"], 1)
            hid = next(i["id"] for i in svc.fix_items() if i["area"] == "dict")
            form = urllib.parse.urlencode({"id": hid, "days": "30"})
            hdr = {"Content-Type": "application/x-www-form-urlencoded", "Host": host}
            code, _ = req("POST", "/fix/ignore", form, hdr)                # no Origin: refused
            self.assertEqual(code, 403)
            code, _ = req("POST", "/fix/ignore", form, dict(hdr, Origin=f"http://{host}"))
            self.assertEqual(code, 303)
            self.assertIn(hid, svc.ignored)
            code, _ = req("POST", "/fix/ignore", urllib.parse.urlencode({"id": hid, "days": "999"}),
                          dict(hdr, Origin=f"http://{host}"))
            self.assertEqual(code, 400)
            code, body = req("GET", "/")
            # 1.1.2 (decision 6): Status' verdict links to To fix (its areas are To fix's own now)
            self.assertRegex(body, rb"<a class=vlk href='/fix\?tab=(problems|suggestions|storage)")
        finally:
            srv.shutdown()
            srv.server_close()


class SideAudits(Hub):
    """sub-audit, requests-audit and usenet-audit on the To fix page and in the weekly report"""

    def side_reports(self):
        st = self.state
        wj(st, "sub-audit.json", {"instances": {"radarr": {"missing": [
            {"title": "Parasite", "year": 2019, "id": 21, "audio": "kor", "files": 1, "seasons": [], "subs": "none"}]},
            "sonarr": {"missing": [{"title": "<b>Show</b>", "year": 2020, "id": 3, "audio": "jpn", "files": 4,
                                    "seasons": [1, 2], "subs": "none"}]}},
            "bazarr": {"bazarr": {"health": ["Sonarr: cannot connect"],
                                  "providers": [{"name": "opensubtitlescom", "status": "Throttled", "retry": "1h"}]},
                       "bazarr-anime": {"error": "environment variable BAZARR_ANIME_KEY is not set"}}})
        wj(st, "requests-audit.json", {"requests": [
            {"id": 7, "title": "Wanted Film", "year": 2026, "instances": ["radarr"], "blocker": "radarr: due",
             "created": "2026-12-01", "requested_by": "Sam"},
            {"id": 8, "title": "Pending", "instances": [], "blocker": "waiting for approval in Seerr"}]})
        wj(st, "usenet-audit.json", {"findings": [{"kind": "paused", "text": "SABnzbd is paused (2.0 GB free)"},
                                                  {"kind": "not_imported", "text": "completed 9 h ago: A [tv]"}]})

    def test_rows_counts_links_and_escaping(self):
        svc = self.service(jobs={})
        self.side_reports()
        items = svc.fix_items()
        by = {}
        for i in items:
            by.setdefault(i["area"], []).append(i)
        self.assertEqual(len(by["subs"]), 5)               # 2 titles, 1 health, 1 provider, 1 unread Bazarr
        self.assertEqual(len(by["requests"]), 2)
        self.assertEqual(len(by["usenet"]), 2)
        req = next(i for i in by["requests"] if "Wanted Film" in i["what"])
        self.assertEqual(req["link"], "/why-not?title=Wanted%20Film")
        self.assertIsNone(next(i for i in by["requests"] if "Pending" in i["what"])["link"])
        self.assertIn("Resume SABnzbd", next(i for i in by["usenet"] if i["what"] == "Paused")["fix"])
        self.assertEqual(len({i["id"] for i in items}), len(items))
        page = S.render_fix(items, tab="suggestions")
        self.assertIn("no subtitle in your language", page)
        self.assertNotIn("<b>Show</b>", page)
        self.assertIn("&lt;b&gt;Show&lt;/b&gt; (2020) (S1, S2)", page)   # each season named (1.0.4, 4.F24)

    def test_odd_report_shapes_do_not_break_the_page(self):
        svc = self.service(jobs={})
        wj(self.state, "sub-audit.json", {"instances": {"radarr": {"missing": "x"}, "s": [1]}, "bazarr": [1]})
        wj(self.state, "requests-audit.json", {"requests": {"a": 1}})
        wj(self.state, "usenet-audit.json", {"findings": [1, None, "x"]})
        self.assertEqual([i for i in svc.fix_items() if i["area"] in ("subs", "requests", "usenet")], [])

    def test_weekly_lines(self):
        svc = self.service(jobs={})
        self.side_reports()
        robots = " | ".join(svc.weekly_data()["robots"])
        # this older report has no Bazarr for a library, so nothing looked beside the videos: To fix counts none either
        for s in ("files with no subtitle in your language: 0", "open Seerr requests not in your media server yet: 2",
                  "Usenet download client findings: 2"):
            self.assertIn(s, robots)
        p = os.path.join(self.state, "sub-audit.json")
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        for v in d["instances"].values():
            for r in v["missing"]:
                r["side_unchecked"] = 0
        wj(self.state, "sub-audit.json", d)
        self.assertIn("files with no subtitle in your language: 5",
                      " | ".join(self.service(jobs={}).weekly_data()["robots"]))

    def test_jobs_are_read_only_and_listed(self):
        for j in ("sub-audit", "requests-audit", "usenet-audit"):
            self.assertIn(j, S.RUN_NOW)
            self.assertIn(j, S.JOB_ORDER)
            self.assertNotIn("--apply", S.JOB_ARGS[j])
            self.assertIn(j, S.FIX_SOURCES)


class StorageWatch(Hub):
    def test_a_series_copy_with_its_own_seasons_is_not_said_to_be_spare(self):
        svc = self.service(jobs={})

        def row(*only):
            wj(self.state, "storage-audit.json", {"duplicates": [
                {"app": "sonarr", "id": 7, "title": "Quarry Lane", "year": 2015, "copies": [
                    dict({"instance": n, "gb": 9.0, "item": 1}, **({"only": o} if o else {}))
                    for n, o in zip(("sonarr", "sonarr-b"), only)]}]})
            return next(i for i in svc.fix_items() if i["area"] == "storage")
        i = row("season 1 (8 files)", "season 4 (2 files)")
        self.assertIn("only sonarr-b has season 4 (2 files)", i["detail"])
        self.assertIn("Don't delete a whole copy", i["fix"])
        self.assertIn("Keep sonarr-b:", row(None, "season 4 (2 files)")["fix"])
        self.assertIn("Keep one copy", row(None, None)["fix"])

    def test_storage_and_watch_rows(self):
        svc = self.service(jobs={})
        wj(self.state, "storage-audit.json", {"duplicates": [
            {"app": "radarr", "id": 603, "title": "The Matrix", "year": 1999,
             "copies": [{"instance": "radarr", "gb": 9.1}, {"instance": "radarr-disney", "gb": 8.7}]}],
            "fs": {"untracked": [{"path": "/movies/x/old.mkv", "instances": ["radarr"], "gb": 3.2}],
                   "not_linked": [{"instance": "sonarr", "path": "/tv/a.mkv", "gb": 1.5}],
                   "untracked_count": 1, "not_linked_count": 1}})
        wj(self.state, "watch-audit.json", {"totals": {"efficient": 1, "keep": 1, "gb_reclaimable": 20.5},
                                            "rows": [
            {"kind": "efficient", "instance": "radarr", "id": 2, "title": "Big Film", "year": 2010, "gb": 30.0,
             "gb_reclaimable": 20.5, "last_watched": None},
            {"kind": "keep", "instance": "sonarr", "id": 9, "title": "Fav Show", "plays": 5, "last_watched": "2026-11-01"},
            {"kind": "transcoded_4k", "instance": "radarr4k", "id": 4, "title": "UHD", "transcodes": 3,
             "suggest_in": "radarr"},
            {"kind": "odd", "title": "x"}]})
        items = svc.fix_items()
        st = [i for i in items if i["area"] == "storage"]
        wa = [i for i in items if i["area"] in ("watch", "keep")]       # Keep ideas have their own area (1.0.4)
        self.assertEqual(len(st), 3)
        self.assertIn("radarr-disney (8.7 GB)", next(i for i in st if "Matrix" in i["what"])["detail"])
        self.assertEqual(len(wa), 3)
        eff = next(i for i in wa if "Big Film" in i["what"])
        self.assertEqual(eff["overlay"], {"instance": "radarr", "item": 2, "title": "Big Film", "year": 2010,
                                          "only": "Efficient"})
        self.assertIsNone(next(i for i in wa if i["what"] == "UHD")["overlay"])
        robots = " | ".join(svc.weekly_data()["robots"])
        self.assertIn("storage: 1 duplicate, 1 untracked file, 1 not hardlinked", robots)
        self.assertIn("watch history: 1 for Efficient (about 20.5 GB), 1 for Keep", robots)
        for j in ("storage-audit", "watch-audit"):
            self.assertIn(j, S.RUN_NOW)
            self.assertNotIn("--apply", S.JOB_ARGS[j])

    def test_keep_row_says_what_to_set_up_when_the_library_has_no_keep_profile(self):
        svc = self.service(jobs={})
        wj(self.state, "watch-audit.json", {"rows": [
            {"kind": "keep", "instance": "sonarr", "id": 9, "title": "Fav Show", "plays": 5,
             "last_watched": "2026-11-01"}]})
        svc.overlay_choices = lambda: {}                       # no library takes Keep yet
        svc.cfg = {"instances": {"sonarr": {"app": "sonarr", "mode": "tiered"}}}
        # 1.0.4 (4.11): a library with no Keep gets one line for all its Keep ideas, shown and not counted
        row = next(i for i in svc.fix_items() if i["area"] == "keep")
        self.assertIn("Tick Keep for sonarr on Settings → Libraries", row["fix"])
        self.assertTrue(row["info"])
        acts = S.fix_actions(row, {}, None, "/fix")
        self.assertIn("href='/settings?tab=libraries#lib-sonarr'>Tick Keep on Settings →</a>", acts)
        svc.cfg = {"instances": {"sonarr": {"app": "sonarr", "mode": "protect"}}}
        row = next(i for i in svc.fix_items() if i["area"] == "keep")
        self.assertIn("is Read only", row["fix"])
        self.assertNotIn("setup_variant", row)

    def test_plex_page_marks_renames(self):
        rep = S.clean_addedat_report({"rows": [{"title": "A", "source": "snapshot", "change": "renamed"},
                                               {"title": "B", "source": "snapshot"}]})
        self.assertEqual([r["change"] for r in rep["rows"]], ["renamed", None])
