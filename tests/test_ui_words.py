"""Status page triage and plain words: To fix tabs, folder groups, empty pages with Run now, the grouped sidebar,
readable errors and short commands. Offline.
Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_fixhub as F  # noqa: E402


def item(area, n=0, **kw):
    d = {"id": f"{area}:-:{n}", "area": area, "library": None, "what": f"{area} {n}", "detail": "", "fix": "do it",
         "cmd": None, "link": None, "overlay": None, "ignored": False}
    d.update(kw)
    return d


class Tabs(unittest.TestCase):
    def test_every_area_has_one_tab(self):
        self.assertEqual(set(S.FIX_TAB_OF), set(S.FIX_AREAS))
        self.assertEqual(S.tab_counts({"problem": 1, "drift": 1, "storage": 660, "subs": 3}),
                         {"problems": 2, "suggestions": 3, "storage": 660})

    def test_default_tab_is_problems_and_storage_stays_out(self):
        html = S.render_fix([item("drift"), item("storage", 1), item("storage", 2)])
        self.assertIn("href='/fix?tab=problems' aria-current=page", html)
        self.assertIn("drift 0", html)
        self.assertNotIn("storage 1", html)
        self.assertIn("Storage ideas<span class=sr> </span><span class=c>2</span>", html)

    def test_no_problems_opens_the_first_tab_with_rows(self):
        html = S.render_fix([item("storage", 1)])
        self.assertIn("href='/fix?tab=storage' aria-current=page", html)
        html = S.render_fix([item("storage", 1)], tab="problems")
        self.assertIn("No problems right now", html)

    def test_area_picks_its_tab_and_a_bad_tab_is_ignored(self):
        html = S.render_fix([item("drift"), item("subs")], area="subs")
        self.assertIn("href='/fix?tab=suggestions' aria-current=page", html)
        html = S.render_fix([item("drift")], tab="<x>")
        self.assertNotIn("<x>", html)

    def test_grouped_item_lists_its_files(self):
        files = [f"Season 1/e{i}.mkv (1.0 GB)" for i in range(60)]
        html = S.render_fix([item("storage", 1, files=files)], tab="storage")
        self.assertIn("<summary>60 files</summary>", html)
        self.assertIn("e49.mkv", html)
        self.assertNotIn("e50.mkv", html)
        self.assertIn("and 10 more", html)

    def test_title_folder(self):
        self.assertEqual(S.title_folder("/tv/Pepper Ann/Season 1/a.mkv"), "/tv/Pepper Ann")
        self.assertEqual(S.title_folder("/tv/Show/Specials/a.mkv"), "/tv/Show")
        self.assertEqual(S.title_folder("/movies/Film (2020)/f.mkv"), "/movies/Film (2020)")


class FolderGroups(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_untracked_files_group_by_title_folder(self):
        svc = self.service(jobs={})
        F.wj(self.state, "storage-audit.json", {"fs": {"untracked": [
            {"path": "/tv/Pepper Ann/Season 1/a.mkv", "instances": ["sonarr"], "gb": 1.25},
            {"path": "/tv/Pepper Ann/Season 2/b.mkv", "instances": ["sonarr"], "gb": 2.0},
            {"path": "/movies/x/old.mkv", "instances": ["radarr"], "gb": 3.2}]}})
        st = [i for i in svc.fix_items() if i["area"] == "storage"]
        self.assertEqual(len(st), 2)
        grp = next(i for i in st if len(i["files"]) == 2)
        self.assertEqual(grp["what"], "Pepper Ann")
        self.assertTrue(grp["detail"].startswith("2 files, 3.2 GB · "))
        self.assertEqual((grp["kind"], grp["path"]), ("not in any app", "/tv/Pepper Ann"))
        self.assertIn("untracked-dir:", grp["id"])
        self.assertEqual(grp["files"], ["Season 1/a.mkv (1.25 GB)", "Season 2/b.mkv (2.0 GB)"])
        one = next(i for i in st if len(i["files"]) == 1)
        self.assertEqual((one["what"], one["files"]), ("x", ["old.mkv (3.2 GB)"]))   # reads like a group
        # 1.0.8 N8: one id form (its folder) however many files; the old one-file id carries a Hide over
        self.assertIn(":untracked-dir:", one["id"])
        self.assertEqual(len(one["was"]), 1)
        self.assertIn(":untracked:", one["was"][0])
        svc.ignore_fix(one["was"][0], "forever")                    # hidden under the old id before 1.0.8
        self.assertTrue(next(i for i in svc.fix_items() if i["id"] == one["id"])["ignored"])
        self.assertNotIn(one["was"][0], svc.ignored)
        svc.ignore_fix(grp["id"], "forever")
        self.assertTrue(next(i for i in svc.fix_items() if i["id"] == grp["id"])["ignored"])

    def test_dubs_and_missing_subtitles_are_two_areas_with_their_own_fix(self):
        svc = self.service(jobs={})
        svc.cfg["bazarr"] = [{"name": "bazarr", "url": "http://192.168.1.10:6767", "api_key_env": "BZ",
                              "instances": ["radarr"]}]
        F.wj(self.state, "sub-audit.json", {"instances": {
            "radarr": {"app": "radarr", "bazarr": "bazarr", "missing": [
                {"title": "Dumbo", "year": 1941, "id": 17, "audio": "fre", "files": 1, "seasons": [], "subs": "none",
                 "original": "English", "dub": True, "slug": "dumbo-1941"},
                {"title": "About Family", "year": 2024, "id": 9052, "audio": "Korean", "files": 1, "seasons": [],
                 "subs": "none", "original": "Korean", "dub": False, "slug": "about-family-2024"}]},
            "radarr-docs": {"app": "radarr", "bazarr": None, "missing": [
                {"title": "Honeyland", "year": 2019, "id": 129, "audio": "Turkish", "files": 1, "seasons": [],
                 "subs": "none", "original": "Turkish", "dub": False}]}}})
        it = {i["what"]: i for i in svc.fix_items() if i["area"] in ("subs", "dubbed")}
        self.assertEqual(it["Dumbo (1941)"]["area"], "dubbed")
        self.assertIn("Interactive Search", it["Dumbo (1941)"]["fix"])
        self.assertEqual(it["About Family (2024)"]["ext"],
                         [["Open bazarr", "http://192.168.1.10:6767/movies/9052"]])
        self.assertIn("No Bazarr covers this library", it["Honeyland (2019)"]["fix"])
        arrs = {"radarr": {"ui": "http://192.168.1.10:7878", "app": "radarr"}}
        html = S.render_fix(list(it.values()), tab="suggestions", arrs=arrs)
        self.assertIn("href='http://192.168.1.10:7878/movie/dumbo-1941'", html)
        self.assertIn("Open the movie in Radarr", html)          # the title's own page in the arr says so
        self.assertIn("Dubbed: not in the original language", html)

    def test_empty_page_offers_run_now_and_next_run(self):
        svc = self.service(jobs={"upgrade-report": {"enabled": True, "at": "06:00"}})
        html = S.render_upgrades(None)
        self.assertIn("No upgrade report yet", html)
        self.assertIn("name='job' value='upgrade-report'", html)
        self.assertIn("name='back' value='/upgrades'", html)
        self.assertIn("next run", html)
        self.assertIsNotNone(svc.job_brief("upgrade-report"))
        self.assertIsNone(svc.job_brief("nope"))
        svc = self.service(jobs={})
        self.assertIn("The upgrade report job that fills this page is off", S.render_upgrades(None))
        # queue-clean may remove downloads: never a Run now, even on its empty page
        self.assertNotIn("value='queue-clean'", S.render_queue(None, None, None))

    def test_plex_pages_dim_until_set_up(self):
        svc = self.service(jobs={})
        off = svc.off_pages()
        self.assertIn("/media", off)                                           # Media servers: none set up
        self.assertIn("href='/media' class=off", S.nav_html())


class Words(unittest.TestCase):
    def test_health_check_names(self):
        self.assertIn("definition is missing", S.health_words("IndexerNoDefinitionCheck"))
        self.assertEqual(S.health_words("SomeNewThingCheck"), "Some new thing")
        self.assertEqual(S.health_words("free text"), "free text")
        self.assertIn("title='IndexerNoDefinitionCheck'", S.health_html("IndexerNoDefinitionCheck"))

    def test_errno_in_words(self):
        t = S.friendly_error("[Errno 2] No such file or directory: '/host/cache'")
        self.assertIn("can't see /host/cache", t)
        self.assertNotIn("Errno", t)
        self.assertIn("permission", S.friendly_error("x [Errno 13] Permission denied: '/a'"))
        self.assertEqual(S.friendly_error("fine"), "fine")

    def test_plural(self):
        self.assertEqual(S.plural(1, "warning"), "1 warning")
        self.assertEqual(S.plural(3, "warning"), "3 warnings")
        self.assertEqual(S.plural(0, "search", "searches"), "0 searches")

    def test_short_command(self):
        full = ("docker exec -u 99:100 optimizearr sh -c 'python3 /app/arrtool.py --config /config/instances.json "
                "--overlay /config/overlay.json --data /config/tiers.json plan'")
        self.assertEqual(S.short_cmd(full), "arrtool plan")
        html = S.cmd_block(full)
        self.assertIn("<summary><code>arrtool plan</code>", html)
        self.assertIn("/config/instances.json", html)             # the exact line is still there to paste
        self.assertEqual(S.cmd_block("arrtool.py fleet"), "<code class=cmd>arrtool.py fleet</code>")
        two = ("python3 /x/arrtool.py --config /c/i.json apply /s/plan.json && cp /s/tiers.json /config/tiers.json && "
               "python3 /x/arrtool.py --config /c/i.json verify")
        self.assertEqual(S.short_cmd(two), "arrtool apply plan.json && cp /s/tiers.json /config/tiers.json && arrtool verify")
        # a copy into place keeps where it comes from and goes to: never `cp tiers.json tiers.json`
        self.assertEqual(S.short_cmd("cp /config/state/planned/20261209-1/tiers.json /config/tiers.json"),
                         "cp …/20261209-1/tiers.json /config/tiers.json")

    def test_sidebar_groups_and_help(self):
        nav = S.nav_html("/apps")
        for g in ("Library", "Ranks and profiles", "Media server"):
            self.assertRegex(nav, f"<details class='grp g\\d'><summary class='gp gi-[a-z-]+'>{g}</summary>")
        self.assertIn("<details class='grp g3 cur' open><summary class='gp gi-g-system'>System", nav)
        self.assertIn("href='/apps' aria-current=page>Apps", nav)
        self.assertNotIn("href='/help'", S.hub_tabs("Tasks"))              # Help: the header only
        self.assertIn("href='/system/about'>About", S.hub_tabs("Tasks"))
        self.assertIn("href='/activity'>Activity log", S.nav_html("/apps"))      # its own sidebar link
        self.assertIn("<dt id='upgrade-search'>Upgrade search</dt>", S.render_help())


class SystemPages(C.ServiceBase):
    def test_tasks_logs_about_and_tiles(self):
        svc = self.service(jobs={"verify": {"at": "03:00"}})
        st = svc.status()
        html = S.render(st)
        self.assertIn("<div class=tiles>", html)
        self.assertIn("href='/system/tasks#job-verify'", html)
        self.assertNotIn("action='/what-if'", html)                         # What if has its own page
        tasks = S.render_tasks(st)
        self.assertIn("<tr id='job-verify'", tasks)
        os.makedirs(os.path.join(svc.state_dir, "logs"), exist_ok=True)
        with open(os.path.join(svc.state_dir, "logs", "verify.log"), "w") as fh:
            fh.write("line one\n<b>two</b>\n")
        logs = S.render_logs(svc.state_dir)
        self.assertIn("href='/system/logs?job=verify'", logs)
        one = S.render_logs(svc.state_dir, "verify")
        self.assertIn("&lt;b&gt;two&lt;/b&gt;", one)
        self.assertIn("Nothing logged yet", S.render_logs(svc.state_dir, "audit"))
        self.assertNotIn("../", "".join(S.log_names()))
        about = S.render_about(st, {"config": svc.config_path, "state": svc.state_dir, "python": "3.12"})
        self.assertIn(svc.config_path, about)
        self.assertIn("Optimizearr", about)
        self.assertIn("href='https://buymeacoffee.com/brahhhndon' target=_blank rel='noopener noreferrer'", about)
        self.assertNotIn("github.com/sponsors", about)                   # no Sponsors listing: no link to one
        self.assertIn("https://thanks.dev/u/gh/brahhhndon", about)


class FixAreaPaging(unittest.TestCase):
    def test_area_sorts_and_pages(self):
        items = [item("storage", i, what=f"T{i:03d}", fix=f"fix {i % 2}") for i in range(450)]
        html = S.render_fix(items, area="storage")
        self.assertIn(f"Page 1 of {-(-450 // S.FIX_PAGE)}", html)              # 1.1.2 (F1-03): 25 a page
        self.assertIn("href='/fix?area=storage&amp;page=2' title='Next page'", html)
        self.assertIn("class=grp", html)                                     # by advice: heading rows
        last = -(-450 // S.FIX_PAGE)
        html = S.render_fix(items, area="storage", sort="what", pg=last)
        self.assertIn(f"Page {last} of {last}", html)
        self.assertIn("T449", html)
        self.assertNotIn(">T000<", html)
        self.assertNotIn("class=grp", html)
        self.assertIn("fix 1", html)                                               # each row says its own
        self.assertEqual(html.count("<b>What to do:</b>"), 1)                      # review 5 (C4): said once
        self.assertIn(f"sort=what&amp;page={last - 1}'", html)
        self.assertNotIn("sort=<", S.render_fix(items, area="storage", sort="<x>"))

    def test_history_merges_filters_and_pages(self):
        rows = [{"at": f"2026-12-0{1 + i % 5}T10:00:00", "instance": "radarr", "method": "PUT", "path": "/x",
                 "phase": "ok", "error": ""} for i in range(150)]
        ev = S.history_events(rows, ["pre-apply-20261206-101500"], [{"at": "2026-12-07T09:00:00",
                              "source": "sonarr", "event": "Download", "queued": ["import-check"]}],
                              ["instances-20261207-080000.json"])
        self.assertEqual(ev[0]["kind"], "webhook")
        self.assertEqual(len(ev), 153)
        html = S.render_history(ev)
        self.assertIn("Page 1 of 2", html)
        self.assertIn("Webhooks<span class=sr> </span><span class=c>1</span>", html)
        html = S.render_history(ev, "config")
        self.assertIn("Settings saved", html)
        self.assertIn("#config-backups'>Config backups</a>", html)
        self.assertNotIn("PUT /x", html)
        self.assertIn("Nothing yet", S.render_history([]))

    def test_find(self):
        html = S.render_find("Bluey <x>", [item("subs", 1, what="Bluey <x> (2018)")],
                             [("Queue", "/queue?q=Bluey", 2)])
        self.assertIn("/why-not?title=Bluey%20%3Cx%3E", html)
        self.assertIn("2 matches", html)
        self.assertIn("Bluey &lt;x&gt; (2018)", html)
        self.assertNotIn("<x>", html)
        self.assertIn("Find a page or title", S.render_find("", [], []))
        self.assertIn("action='/find'", S.page("x", ""))


class FixActions(unittest.TestCase):
    def test_row_buttons_open_the_fixing_page_and_the_arr(self):
        arrs = {"sonarr": {"ui": "http://192.168.1.10:8989/", "app": "sonarr"}}
        html = S.render_fix([item("queue", library="sonarr", link="/queue")], arrs=arrs)
        self.assertIn("<a class=btn href='/queue'>See it on Queue →</a>", html)   # this tool's page; the arr's is Open in …
        self.assertIn("href='http://192.168.1.10:8989/activity/queue' target=_blank", html)
        self.assertIn(">Open in Sonarr ↗</a>", html)                         # words, never a bare icon
        self.assertIn("class=rmr", html)
        self.assertIn(">Hide this row:<", html)

    def test_no_arr_button_for_an_unsafe_or_unknown_url(self):
        self.assertNotIn("Open ", S.fix_actions(item("queue", library="x"), arrs={"x": {"ui": "javascript:1"}}))
        self.assertEqual(S.fix_actions(item("queue", library="y")), "")

    def test_check_again_comes_back_to_the_tab(self):
        old = S.JOB_INFO_FN
        S.JOB_INFO_FN = lambda n: {"run_now": True}
        try:
            html = S.render_fix([item("queue")])
        finally:
            S.JOB_INFO_FN = old
        self.assertIn("name='job' value='queue-clean'", html)
        self.assertIn("name='back' value='/fix?tab=problems'", html)
        self.assertIn("/fix?tab=problems", S.FIX_BACKS)
        self.assertIn("Check again", html)

    def test_every_page_has_an_intro_and_short_paths(self):
        self.assertIn("class=intro", S.page("To fix", ""))
        self.assertNotIn("class=intro", S.page("nothing", ""))
        self.assertEqual(S.short_path("/host/media/tv/X"), "media/tv/X")


if __name__ == "__main__":
    unittest.main()
