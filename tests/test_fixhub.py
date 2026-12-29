"""The To fix hub: one list of everything that needs the owner, from every report. Offline.
Run: python3 -m unittest discover -s tests -v"""
import datetime, http.client, json, os, sys, unittest, urllib.parse
from unittest import mock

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
        self.assertTrue(any("6 searches brought nothing better in: too small" in str(v) for v in by["search"][0].values()))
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
        # new for two days (no longer only until the next scan), in the weekly report for seven, then not
        marks = lambda k: [i["what"] for i in svc.fix_items() if i.get(k)]    # noqa: E731
        for days, new, week in ((0, 1, 1), (1, 1, 1), (2, 0, 1), (5, 0, 0)):
            self.clock.advance(days=days)
            svc.fix_scan("hdr-audit")
            self.assertEqual((marks("new"), marks("new_week")), (["New Film (2020)"] * new, ["New Film (2020)"] * week))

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
            "bazarr": {"bazarr": {"health": ["Sonarr: cannot connect", "Security: Host name checking disabled"],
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
        svc.cfg["instances"].update({n: {"app": "sonarr"} for n in ("sonarr", "sonarr-b")})

        def row(*only):
            wj(self.state, "storage-audit.json", {"duplicates": [
                {"app": "sonarr", "id": 7, "title": "Quarry Lane", "year": 2015, "copies": [
                    dict({"instance": n, "gb": 9.0, "item": 1}, **({"only": o} if o else {}))
                    for n, o in zip(("sonarr", "sonarr-b"), only)]}]})
            return next(i for i in svc.fix_items() if i["area"] == "storage")
        i = row("season 1 (8 files)", "season 4 (2 files)")
        self.assertIn("sonarr-b may be the only one with season 4 (2 files)", i["detail"])
        self.assertIn("Don't delete a whole copy", i["fix"])
        self.assertIn("named here may be in one library only", i["fix"])
        self.assertEqual(i.get("acts") or [], [])                                         # nor Unmonitor for one of them
        i = row(None, "season 4 (2 files)")
        self.assertIn("Keep sonarr-b: it may have episodes the other doesn't", i["fix"])
        self.assertEqual([a["instance"] for a in i["acts"]], ["sonarr"])                 # no Unmonitor for the copy to keep
        self.assertIn("Keep one copy", row(None, None)["fix"])

    def test_keep_one_copy_of_three_only_when_one_holds_everything(self):
        svc = self.service(jobs={})
        svc.cfg["instances"].update({f"sonarr-{k}": {"app": "sonarr"} for k in range(3)})

        def fix(copies, **kw):
            wj(self.state, "storage-audit.json", {"duplicates": [dict({
                "app": "sonarr", "id": 7, "title": "Quarry Lane", "year": 2015, "copies": [
                    dict({"instance": f"sonarr-{k}", "gb": gb, "item": 1}, **c) for k, (gb, c) in enumerate(copies)]}, **kw)]})
            row = next(i for i in svc.fix_items() if i["area"] == "storage")
            libs[:] = [a["instance"] for a in row.get("acts") or []]
            return row["fix"]
        libs = []
        whole = {"all": True}
        self.assertIn("Keep sonarr-1: it has every episode the others have", fix([(9.0, {}), (4.0, whole), (3.0, {})]))
        self.assertEqual(libs, ["sonarr-0", "sonarr-2"])                                  # no Unmonitor for the copy to keep
        self.assertIn("Keep sonarr-2: it has every", fix([(3.0, {}), (4.0, whole), (9.0, whole)]))
        only = {"only": "season 4 (2 files)"}
        # none has everything, an older report that doesn't say, two shown of three, and one with episodes of its own
        for f in (fix([(9.0, {})] * 3, split=True), fix([(9.0, {})] * 3), fix([(9.0, {})] * 2, split=True),
                  fix([(9.0, only), (9.0, {}), (9.0, {})])):
            self.assertIn("Don't delete a whole copy: no library is known to have every episode", f)
            self.assertNotIn("Keep ", f)
        for c, kw in (([(9.0, {})] * 3, {"split": True}), ([(9.0, {})] * 3, {}), ([(9.0, only), (9.0, {}), (9.0, {})], {}),
                      # one file that two libraries list, beside a third copy: also when one has every episode
                      ([(9.0, {"shared": ["sonarr-1"]}), (9.0, {"shared": ["sonarr-0"]}), (9.0, {})], {}),
                      ([(9.0, {"shared": ["sonarr-1"], **whole}), (9.0, {"shared": ["sonarr-0"]}), (4.0, {})], {})):
            self.assertIn("Don't delete a whole copy", fix(c, **kw))
            self.assertEqual(libs, [], c)                                                 # no Unmonitor for any copy
        self.assertIn("Keep one copy", fix([(9.0, whole), (9.0, whole)]))
        self.assertEqual(libs, ["sonarr-0", "sonarr-1"])                                  # either may go: both keep it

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
        self.assertIn("watch history suggests keeping 1 title and shrinking 1 (about 20.5 GB)", robots)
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


class RowsOverTime(C.ServiceBase):
    """what counts as new, what alerts, and what a Hide holds on to, from one scan to the next"""
    state = property(lambda self: self.cfg["state_dir"])

    def hdr(self, *titles):
        wj(self.state, "hdr-audit.json", {"instances": {"radarr4k": {"rows": [
            {"title": t, "year": 2020, "range": "DV", "group": "Y", "problems": [S.arrtool.HDR_FLAGS["DV"]]}
            for t in titles]}}})

    def listen(self, svc):
        got = []
        svc.notifier = lambda t, m, level=None, key=None: got.append((key, m))
        return got

    def test_first_finding_after_clean_scans_alerts(self):
        svc = self.service(jobs={})
        got = self.listen(svc)
        for _ in range(3):
            svc.fix_scan("hdr-audit")
        self.hdr("Film A")
        svc.fix_scan("hdr-audit")
        self.assertEqual([k for k, _ in got], ["new to fix: hdr-audit"])

    def test_each_check_has_its_own_baseline_again_after_an_update(self):
        svc = self.service(jobs={})
        got = self.listen(svc)
        wj(self.state, "fleet.json", {"instances": {"radarr": {"health": [
            {"type": "error", "source": "IndexerStatusCheck", "message": "x"}]}}})
        svc.fix_scan("import-check")                                      # another check's scan is no baseline for this one
        self.hdr("Film A")
        svc.fix_scan("hdr-audit")
        self.assertEqual((got, [i for i in svc.fix_items() if i["new"]]), ([], []))
        self.hdr("Film A", "Film B")
        with mock.patch.object(S, "RESULTS_REV", "another build"):
            svc.fix_scan("import-check")
            svc.fix_scan("hdr-audit")
            self.assertEqual((got, [i for i in svc.fix_items() if i["new"]]), ([], []))
            self.hdr("Film A", "Film B", "Film C")
            svc.fix_scan("hdr-audit")
        self.assertIn("Film C", got[0][1])

    def test_what_the_daily_limit_holds_back_goes_to_the_digest_once_with_its_count(self):
        svc = self.service(jobs={})
        got = self.listen(svc)
        svc.fix_scan("hdr-audit")
        for n in range(1, 4):                                             # three findings, five hours apart
            self.hdr(*"ABC"[:n])
            svc.fix_scan("hdr-audit")
            svc.fix_scan("hdr-audit")
            self.clock.advance(hours=5)
        self.assertEqual(len(got), 1)
        self.assertEqual([d["news"]["by"] for d in svc.digest], [{"4K HDR": 2}])
        svc.send_digest(self.clock())
        self.assertIn("4K HDR: 2. First: B (2020); C (2020)", got[1][1])
        self.assertEqual(svc.digest, [])

    def test_two_problems_of_one_kind_hide_apart(self):
        svc = self.service(jobs={})

        def fleet(findings=(), lost=None, health=()):
            wj(self.state, "fleet.json", {"instances": {"radarr": {"health": list(health), "file_loss": lost or {},
               "findings": [dict({"sev": "danger", "fix": ""}, check=c, msg=m) for c, m in findings]}}})

        def rows():
            return [i for i in svc.fix_items() if i["area"] == "health"]
        for kw in ({"findings": [("root-folder", "root folder /data/a is not accessible"),
                                 ("root-folder", "root folder /data/b is not accessible")]},
                   {"health": [{"type": "error", "source": "RemotePathMappingCheck", "message": m} for m in "xy"]}):
            fleet(**kw)
            self.assertEqual(len({i["id"] for i in rows()}), 2)
            svc.ignore_fix(rows()[0]["id"], "forever")
            self.assertEqual([i["ignored"] for i in rows()], [True, False])
        lost = lambda n, at: fleet([("file-loss", f"{n} file(s) deleted")], {"newest_missing": at})   # noqa: E731
        lost(25, "2026-12-01T10:00:00Z")
        svc.ignore_fix(rows()[0]["id"], "forever")
        lost(24, "2026-12-01T10:00:00Z")                                   # the same loss, read a day later
        self.assertTrue(rows()[0]["ignored"])
        lost(4000, "2026-12-09T10:00:00Z")
        self.assertFalse(rows()[0]["ignored"])

    def test_a_group_reads_as_staged_only_when_every_library_gets_it(self):
        svc = self.service(jobs={})
        wj(self.state, "groups-report.json", {"groups": [{"group": "NEWG", "grabs": 2}], "new": ["NEWG"]})
        wj(self.state, "scorecard.json", {"lq_candidates": [{"group": "FAKEG", "why": "3 fakes"}]})

        def staged(edits):
            with mock.patch.object(svc, "pending_edits", lambda: edits):
                return {i["what"]: bool(i.get("staged")) and "stage" not in i for i in svc.fix_items()
                        if i["area"] in ("newgroups", "lqcand")}
        move = {"kind": "move", "tier": "lq"}
        self.assertEqual(staged([dict(move, group="NEWG", instance="radarr")]), {"NEWG": False, "FAKEG": False})
        self.assertEqual(staged([dict(move, group="NEWG"), dict(move, group="FAKEG")]), {"NEWG": True, "FAKEG": True})

    def test_an_unregistered_torrent_keeps_its_hide_when_its_category_changes(self):
        svc = self.service(jobs={})
        h = "a" * 40

        def row(cat):
            wj(self.state, "torrent-audit.json", {"qbit_candidates": {"unregistered": [
                {"hash": h, "name": "Rel", "category": cat, "message": "unregistered"}]}})
            return next(i for i in svc.fix_items() if h in i["id"])
        row("radarr")
        svc.ignored[f"torrents:radarr:unreg:{h}"] = "forever"               # a Hide from before this version
        for cat in ("radarr", "radarr-done"):
            r = row(cat)
            self.assertEqual((r["ignored"], r["library"]), (True, None))
