"""Round-2 review, batch 5: the To fix, Queue and Wanted flow. Offline; made-up titles only.
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402
from test_fixhub import wj  # noqa: E402


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


class FixRows(C.ServiceBase):
    state = property(lambda self: self.cfg["state_dir"])

    def test_problem_rows_in_words_with_their_fix(self):
        # TF1: an alert key reads as words, and its row opens the place it is fixed
        svc = self.service(jobs={})
        svc.problems["verify failed"] = {"since": "2026-12-01T00:00:00", "msg": "two formats differ"}
        it = [i for i in svc.fix_items() if i["area"] == "problem"][0]
        self.assertEqual(it["what"], "Config check failed")
        self.assertEqual(it["link"], "/system/logs?job=verify&level=error")
        # no "Open Read"; the log button is on the row, first, as on Status, and the words say so (round 26, D6)
        self.assertIn("Open Its log on the row", it["fix"])
        self.assertNotIn("clears itself", it["fix"])
        self.assertEqual(it.get("run"), "verify")                                          # its own Run again
        html = S.render_fix([dict(it, ignored=False)])
        self.assertIn(">Its log →</a>", html)
        self.assertNotIn("See it on Status", html)

    def test_a_problem_that_sums_up_an_area_is_said_once(self):
        # TF2: "upgrade loops" with loop rows of its own: only the rows
        svc = self.service(jobs={})
        svc.problems["upgrade loops"] = {"since": "2026-12-01T00:00:00", "msg": "1 loop"}
        svc.problems["disk running out"] = {"since": "2026-12-01T00:00:00", "msg": "cache 95%"}
        wj(self.state, "upgrades.json", {"instances": {"radarr": {"app": "radarr", "flagged": [
            {"key": "radarr:4", "item": 4, "title": "Harbor Lights", "year": 2001, "flags": ["looping"]}]}}})
        items = svc.fix_items()
        probs = [i["id"] for i in items if i["area"] == "problem"]
        self.assertIn("problem:-:disk running out", probs)
        self.assertNotIn("problem:-:upgrade loops", probs)
        loop = [i for i in items if i["area"] == "loops"][0]
        steps = " ".join(s[0] + (s[2] if len(s) > 2 else "") for s in loop["steps"])   # 1.0.4: steps on the row
        self.assertIn("Interactive Search", steps)
        self.assertIn("Keep this copy", steps)

    def test_mis_scored_rows_say_the_cause_short_and_open_it(self):
        # TF4, TF44, PH-06: a short title, the long cause as its meaning, Mismatches on that library and cause
        svc = self.service(jobs={})
        wj(self.state, "mismatches.json", {"at": "x", "instances": {"radarr": {"counts": {"scores_as_x264": 3},
                                                                              "rows": []}}})
        it = [i for i in svc.fix_items() if i["area"] == "misscored"][0]
        self.assertEqual(it["what"], "3 files: name lacks x265/HEVC")
        self.assertIn("matches x264 formats", it["means"])
        self.assertEqual(it["link"], "/mismatches?lib=radarr&kind=scores_as_x264")
        # no row names a title Rename… could take, so the row has no Rename… and its advice doesn't name one (D3)
        self.assertNotIn("Rename…", it["fix"])
        self.assertIn("the Naming fix", it["fix"])
        self.assertNotIn("the command", it["fix"])

    def test_hdr_and_size_rows_get_buttons_from_their_ids(self):
        # TF11, TF12: the reports carry the arr's ids, so the rows have a title link and a button
        svc = self.service(jobs={})
        wj(self.state, "hdr-audit.json", {"instances": {"radarr": {"rows": [
            {"title": "Harbor Lights", "year": 2001, "range": "DV", "group": "X", "item_id": 12, "file_id": 34,
             "problems": [S.arrtool.HDR_FLAGS["DV"]]}]}}})
        wj(self.state, "group-audit.json", {"instances": {"radarr": {"rows": [], "size_outliers": [
            {"title": "Quiet Pines", "file": "q.mkv", "gbh": 0.4, "group": "Sev", "median": 1.5, "n": 9, "res": 1080,
             "codec": "x265", "item_id": 21, "file_id": 43}]}}})
        items = {i["area"]: i for i in svc.fix_items()}
        self.assertEqual([a["do"] for a in items["hdr"]["acts"]], ["releases"])
        self.assertEqual(items["hdr"]["link"], "/title?lib=radarr&id=12")
        self.assertEqual(items["size"]["acts"][0]["do"], "delete-file")
        self.assertEqual(items["size"]["acts"][0]["file"], "43")
        html = S.render_fix([dict(items["size"], ignored=False)], area="size")
        # TF7/TF8: a delete is never a row's lone visible button: a way to look comes first
        first = html.index("Open the title")
        self.assertLess(first, html.index("Replace file…</button>"))

    def test_audio_language_rows_have_search_now(self):
        # PH-15: the advice says Search now, so the row has it
        svc = self.service(jobs={})
        wj(self.state, "import-check.json", {"instances": {"radarr": {"rows": [
            {"title": "Harbor Lights", "year": 2001, "item_id": 5, "file_id": 6, "file": "h.mkv",
             "problems": ["audio is tagged ita; the original is English"]}]}}})
        it = [i for i in svc.fix_items() if i["area"] == "language"][0]
        self.assertEqual([a["label"] for a in it["acts"]], ["Search now", "Interactive Search"])

    def test_arr_links_never_go_to_the_arr_home_page(self):
        # TF5: no area opens the arr's "/"
        for a in S.FIX_AREAS:
            self.assertNotEqual(S.FIX_ARR_PATH.get(a), "/", a)
        arrs = {"radarr": {"ui": "http://arr.local:7878", "app": "radarr"}}
        html = S.fix_actions(row("import", arr_path="/"), arrs=arrs)
        self.assertNotIn("Open in Radarr", html)
        html = S.fix_actions(row("seasons", lib="sonarr", arr_path="/series/harbor-lights"),
                             arrs={"sonarr": {"ui": "http://arr.local:8989", "app": "sonarr"}})
        self.assertIn("Open the series in Sonarr ↗", html)                      # TF14

    def test_stage_comes_before_a_link(self):
        # TF10: a row's Stage is its fix: shown, primary; the link to another page is in More
        it = row("lqcand", lib=None, link="/indexers",
                 stage={"action": "/changes/move", "fields": {"group": "Fakers", "tier": "lq"},
                        "label": "Stage as low quality"})
        html = S.fix_actions(it)
        self.assertLess(html.index("Stage as low quality"), html.index("Open Indexers"))
        self.assertIn("class='btn' href='/ladder?group=Fakers&amp;tier=lq#lmove'", html)   # 1.1.2: Ladder

    def test_hide_goes_under_more_even_as_the_only_extra(self):
        # round 26, D1: Hide beside the row's button took about 600 px and squeezed the item column, so it is under
        # More even when it is the only other action. Each Hide button names its row for a screen reader
        hide = S.fix_hide_row("newgroups:-:x", "/fix?area=newgroups", "Fakers")
        html = S.fix_actions(row("newgroups", lib=None), hide=hide)
        self.assertEqual(html.count("class=rmenu"), 1)
        self.assertNotIn("class=ponly", html)
        self.assertNotIn("mrow inl", html)
        self.assertIn("Hide 30 days", html[html.index("class=rmenu"):])
        self.assertIn("aria-label='Hide Fakers for 30 days'", hide)
        self.assertIn("aria-label='Hide Fakers for good'", hide)


class FixPage(unittest.TestCase):
    def test_an_empty_area_says_so(self):
        # TF18: a link to an area with nothing in it lands on a section that says so
        html = S.render_fix([row("import")], area="hdr")
        self.assertIn("<section class=ok id='hdr'><h2>4K HDR</h2><p>Nothing here now.</p>", html)

    def test_unknown_area_is_said(self):
        # TF29
        html = S.render_fix([row("import")], bad_area="bogus")
        self.assertIn("No area called “bogus”", html)

    def test_library_filter_keeps_shared_and_loose_rows(self):
        # TF20: "radarr, radarr-4k" shows under radarr; a row tied to no library stays, and is counted
        items = [row("storage", "Harbor Lights", "radarr, radarr-4k"), row("storage", "Quiet Pines", "sonarr"),
                 row("newgroups", "Fakers", None)]
        self.assertTrue(S.fix_lib_match(items[0], "radarr-4k"))
        self.assertFalse(S.fix_lib_match(items[1], "radarr"))
        self.assertTrue(S.fix_lib_match(items[2], "radarr"))
        html = S.render_fix(items, tab="storage", lib="radarr", libs={"radarr": {}, "sonarr": {}})
        self.assertIn("Harbor Lights", html)
        self.assertNotIn("Quiet Pines", html)

    def test_hidden_rows_are_marked(self):
        # TF23: dimmed, with a pill saying until when; a link back
        items = [row("hdr", ignored=True, ignored_until="Jan 8"), row("hdr", "Quiet Pines")]
        html = S.render_fix(items, area="hdr", show_ignored=True)
        self.assertIn("<tr id=", html)
        self.assertIn("class='ign'>", html)
        self.assertIn("hidden · until Jan 8", html)
        self.assertIn("Hide them again", html)

    def test_area_grid_marks_the_area_and_reads_down(self):
        # TF24
        items = [row(a, f"T{a}") for a in ("queue", "misscored", "import", "language", "loops")]
        html = S.render_fix(items, area="import")
        self.assertIn("href='/fix?area=import' aria-current=true", html)
        self.assertEqual(html.count("<a class='sp"), 6)                 # five areas and Top
        self.assertIn("← all problems", html)

    def test_review_link_from_three_rows_and_honest_words(self):
        # TF25
        two = S.render_fix([row("hdr", "A"), row("hdr", "B")], area="hdr")
        self.assertNotIn("Review one by one", two)
        three = S.render_fix([row("hdr", "A"), row("hdr", "B"), row("hdr", "C")], area="hdr")
        self.assertIn("with Next and Hide", three)
        self.assertNotIn("Skip and Hide", three)

    def test_sort_by_library_only_where_libraries_differ(self):
        # TF27
        same = S.render_fix([row("hdr", "A"), row("hdr", "B")], area="hdr")
        self.assertNotIn(">Library</a>", same)
        mixed = S.render_fix([row("hdr", "A"), row("hdr", "B", "radarr-4k")], area="hdr")
        self.assertIn(">Library</a>", mixed)

    def test_many_sections_open_only_the_first_three(self):
        # TF28
        areas = ("hdr", "group", "size", "newgroups", "trash", "dict")
        html = S.render_fix([row(a, f"T{a}", None) for a in areas], tab="suggestions")
        # 1.0.8 A9: Suggestions opens the sections that wait on a decision, the information lists fold
        self.assertIn("id='newgroups'><details open>", html)
        self.assertIn("id='dict'><details open>", html)
        self.assertIn("id='size'><details>", html)
        self.assertIn("id='hdr'><details>", html)
        # another tab keeps the first three open
        html = S.render_fix([row(a, f"T{a}", None) for a in ("queue", "drift", "health", "misscored", "import")],
                            tab="problems")
        # review 6 (F1-10): in Status' order (PROBLEM_ORDER): health, queue, misscored open, drift and import folded
        self.assertIn("id='health'><details open>", html)
        # 1.1.2 (F1-03): Problems opens its first section only (the page's first screen shows rows, not folds)
        self.assertIn("id='misscored'><details>", html)
        self.assertIn("id='drift'><details>", html)

    def test_tick_box_column_and_quiet_select(self):
        # TF39, TF40: the tick box in its own column; its word only for a screen reader; the kind after the title
        html = S.render_fix([row("storage", kind="stored twice")], tab="storage")
        self.assertIn("<th class=pk><span class=sr>Select</span></th>", html)
        self.assertIn("<span class=sr>Select</span></label>", html)
        # a Storage ideas kind is the blue state pill, not a code-like box (round 26, D13)
        self.assertLess(html.index("<span class=t>"), html.index("<span class='pill p-note'>stored twice</span>"))
        self.assertNotIn("<span class=kind>", html)

    def test_endnote_is_one_line(self):
        # TF34
        html = S.render_fix([row("hdr")], area="hdr")
        self.assertNotIn("Gathered from every job's last report", html)
        self.assertIn("<p class='mut endnote'>", html)

    def test_check_again_shows_checking_now(self):
        # TF30
        old = S.JOB_INFO_FN
        try:
            S.JOB_INFO_FN = lambda n: {"run_now": True, "running": True, "last": "2026-12-01T00:00:00"}
            box = S.fix_howto("hdr", "Search.", "/fix?area=hdr")
            html = S.render_fix([row("hdr", "A", fix="Search."), row("hdr", "B", fix="Search.")], area="hdr")
        finally:
            S.JOB_INFO_FN = old
        # review 2 (13): the check is said in the section's heading row, never in the advice box
        self.assertNotIn("checking now", box)
        self.assertRegex(html, r"<span class='fxsum mut fxsumb'>.*checking now.*</span></summary>")
        self.assertNotIn("Check again", html)


class Review(unittest.TestCase):
    def test_card_has_progress_means_and_every_button(self):
        # TF25: a progress bar, what it means, Hide for 30 days and for good, buttons flat (no More menu)
        it = row("hdr", means="the file has no HDR10 layer", link="/upgrades", new=True)
        html = S.render_fix_review([it, row("hdr", "Quiet Pines")], "hdr")
        self.assertIn("<progress class=rvp value=1 max=2", html)
        self.assertIn("What it means: the file has no HDR10 layer", html)
        self.assertIn(">Hide for good</button>", html)
        self.assertIn("p-find'>new</span>", html)
        self.assertNotIn("class=rmenu", html)

    def test_done_says_how_many_and_goes_back_to_the_area(self):
        # TF26
        html = S.render_fix_review([row("hdr"), row("hdr", "Quiet Pines")], "hdr", 1, done=True)
        self.assertIn("All 2 rows reviewed.", html)
        self.assertIn("href='/fix?area=hdr'", html)
        last = S.render_fix_review([row("hdr"), row("hdr", "Quiet Pines")], "hdr", 1)
        self.assertIn("'>Done</a>", last)
        gone = S.render_fix_review([row("hdr"), row("hdr", "Quiet Pines")], "hdr", 2, after=S.review_row_id(row("hdr", "Quiet Pines")))
        self.assertIn("All 2 rows reviewed.", gone)

    def test_review_all_walks_every_problem(self):
        # PH-13: one route through every problem area, in the tab's order; offered from three problems
        items = [row("loops", "Later"), row("import", "First"), row("hdr", "Not a problem")]
        html = S.render_fix_review(items, "all")
        self.assertIn("1 of 2", html)
        first = min(("loops", "import"), key=S.problem_rank)      # 1.3.0 (F2-7): the page's order, not the order of FIX_TABS
        self.assertIn({"loops": "Later", "import": "First"}[first], html)
        self.assertIn(S._e(S.FIX_AREAS[first]), html)
        page = S.render_fix([row("import", "A"), row("import", "B"), row("loops", "C")])
        self.assertIn("href='/fix/review?area=all'>Review all 3 one by one", page)


LIBS = {"radarr": {"app": "radarr", "mode": "tiered"}, "sonarr": {"app": "sonarr", "mode": "tiered"}}


def qrow(i, cat, **kw):
    return dict({"instance": "radarr", "downloadId": f"D{i}", "queue_id": i, "movieId": i, "title": f"Film {i}",
                 "release": f"Film.{i}.1080p.x265-GRP", "protocol": "torrent", "category": cat, "detail": "why"}, **kw)


class Queue(unittest.TestCase):
    def rep(self, **kw):
        return dict({"at": "2026-12-09T03:00:00", "rows": [qrow(1, "needs_you"), qrow(2, "stalled"),
                                                            qrow(3, "fake", act=True)],
                     "normal": [], "delayed": [], "grab_loops": []}, **kw)

    def test_jump_bar_and_only_what_needs_you_opens(self):
        # QW7, PH-05
        h = S.render_queue(self.rep(), "report only", "cmd", libs=LIBS)
        self.assertIn("<div class=qjump role=navigation", h)
        self.assertIn("href='/queue?open=needs_you#q-needs_you' class='hot'>Needs you <b>1</b>", h)
        self.assertIn("id='q-needs_you'><details open>", h)
        self.assertIn("id='q-fake'><details open>", h)               # a download that would go: open
        self.assertIn("id='q-stalled'><details>", h)                 # the rest: heading and count

    def test_notices_are_one_box(self):
        # QW9
        h = S.render_queue(self.rep(qbit={"configured": True, "ok": False, "why": "connection refused"},
                                    safety_stop=["radarr: 14 of 20"]), "report only", "cmd", libs=LIBS,
                           trackers="Do you use private trackers?")
        self.assertEqual(h.count("class='bad notices'"), 1)
        self.assertEqual(h.count("<li class=n-"), 3)
        self.assertIn("Test qBittorrent", h)

    def test_delay_rows_in_words(self):
        # QW5
        h = S.render_queue(self.rep(delayed=[qrow(4, "delay", status="delay")]), "report only", "cmd", libs=LIBS)
        self.assertIn("pill p-mut'>held by the delay profile</span>", h)

    def test_grab_loops_have_titles_buttons_and_explain(self):
        # QW19, QW65
        loop = {"instance": "radarr", "key": "7", "title": "Harbor Lights", "grabs": 4, "imported": 0,
                "why": [["failed import", 3]], "releases": ["Harbor.Lights.2001.1080p-GRP"]}
        h = S.render_queue(self.rep(grab_loops=[loop], settings={"grab_loop_max": 4}), "report only", "cmd",
                           libs=LIBS)
        self.assertIn("href='/title?lib=radarr&amp;id=7'", h)
        self.assertIn("Interactive Search", h)
        self.assertIn("href='/explain?title=Harbor.Lights.2001.1080p-GRP", h)
        # 1.1.2 live review (core-13): the list is on To fix now
        self.assertIn("<a href='/fix?area=loops'>To fix → Replaced with worse, or back and forth</a>", h)
        self.assertIn("Harbor.<wbr>Lights.<wbr>2001.<wbr>1080p-<wbr>GRP", h)                  # core-3
        self.assertIn("After 4 failed grabs (Queue cleaning rules)", h)
        self.assertNotIn("queue_clean.grab_loop_max", h)

    def test_report_only_kinds_say_what_to_do(self):
        # QW21
        h = S.render_queue(self.rep(qb_only=[{"name": "Quiet Pines", "category": "radarr"}]), "report only", "cmd",
                           libs=LIBS)
        self.assertIn("in no app queue. This check is from before", h)
        self.assertNotIn("Report only.", h)

    def healthy(self, i=5, **kw):
        return dict(qrow(i, None, detail=None, status="downloading", size=14e9, left=13e9, timeleft="05:00:00"), **kw)

    @mock.patch.object(S, "PAGE_AUTH_FN", lambda: True)
    def test_a_download_that_goes_fine_can_be_removed(self):
        """1.2.8 (M1-1): the wrong pick, with the buttons, the confirm and the checks of every other row"""
        rep = self.rep(normal=[self.healthy(), self.healthy(6, protocol="usenet"), self.healthy(7, queue_id=None)])
        h = S.render_queue(rep, "report only", "cmd", libs=LIBS)
        fold = h[h.index("id='q-normal'"):]
        self.assertIn("Queue cleaning leaves them alone", fold)
        one, two, old = re.findall(r"<tr id='r-qn-.*?</tr>", fold, re.S)
        for w in ("Remove…", "Remove and blocklist…", "keep the torrent…", "value='queue-remove'", "open=normal"):
            self.assertIn(w, one)
        plain = next(b for b in re.findall(r"<button[^>]*>[^<]*", one) if b.endswith(">Remove…"))
        self.assertNotRegex(plain, r"class='[^']*\bdel\b")           # nothing wrong with it: Remove… isn't red
        self.assertIn("Remove…", two)
        self.assertNotIn("blocklist", two)                           # Usenet: never blocklisted
        self.assertNotIn("Remove", old)                              # a report from before, or a grouped record
        self.assertNotIn("Remove…</button>", S.render_queue(rep, "report only", "cmd", libs={}).split("id='q-normal'")[1])
        # what the page did is said on the row and in its group
        h = S.render_queue(rep, "report only", "cmd", libs=LIBS, marks={"radarr:5": "removed just now"}, note="gone from it",
                           q={"open": "normal"})
        fold = h[h.index("id='q-normal'"):]
        self.assertIn("removed just now", re.search(r"<tr id='r-qn-.*?</tr>", fold, re.S).group(0))
        self.assertEqual((h.count("gone from it"), "gone from it" in fold), (1, True))

    def test_the_confirm_says_what_goes_on_and_what_has_finished(self):
        """1.2.8: a healthy Usenet download goes on in its client; a torrent may be done since the last check"""
        f = {"do": "queue-remove", "instance": "radarr", "title": "Film 6", "item": "6", "queue": "6"}

        def text(**p):
            return S.confirm_flat(S.act_confirm_text(f, dict({"protocol": "usenet", "downloading": True}, **p)))
        self.assertIn("The download client goes on with it, or has finished by now.</b> Stop it there (SABnzbd or NZBGet)", text())
        self.assertIn("the download client goes on with it", text())
        for p in ({"downloading": False}, {"downloading": False, "unpacking": True}, {"protocol": "torrent"}):
            self.assertNotIn("goes on", text(**p), p)
        done = "It has finished since the last check</b> and waits to be imported."
        plan = {"protocol": "torrent", "from_client": True, "keep": None, "finished": True}
        self.assertIn(done, text(protocol="torrent", plan=plan))
        self.assertNotIn(done, text(protocol="torrent", plan=dict(plan, finished=False)))
        self.assertNotIn(done, text(protocol="torrent", plan=plan, downloading=False))   # it said so already

        class Svc:
            report = staticmethod(lambda k: {"rows": [qrow(8, "stalled", status="downloading")], "normal": [self.healthy(6)]})
        self.assertTrue(S.Service.queue_row_context(Svc(), "radarr", "6")["downloading"])
        self.assertFalse(S.Service.queue_row_context(Svc(), "radarr", "8")["downloading"])

    @mock.patch.object(S, "PAGE_AUTH_FN", lambda: True)
    def test_the_titles_page_says_it_is_on_its_way(self):
        r = self.healthy()
        h = S.title_queue_rows([r], LIBS, {}, "/title")
        for w in ("downloading", "7% of 14.0", "about 5.0 h left", "Remove…", "Remove and blocklist…"):
            self.assertIn(w, h)
        self.assertNotIn("% of", S.title_queue_rows([r], LIBS, {"radarr:5": "removed just now"}, "/title"))
        self.assertIn("1 download on its way", S.title_queue_words([r]))
        self.assertIn("2 downloads on their way", S.title_queue_words([r, r]))
        self.assertIn("1 download stuck", S.title_queue_words([r, qrow(2, "stalled")]))

    def test_footnote_and_setup(self):
        # QW23, QW24, PH-31: the client blocks fold at the end; the footnote names no config key
        h = S.render_queue(self.rep(), "report only", "cmd", libs=LIBS, setup="<pre>block</pre>")
        self.assertIn("<a href='#q-setup'>Set one up ↓</a>", h)
        self.assertGreater(h.index("id='q-setup'"), h.index("id='q-stalled'"))
        self.assertNotIn("queue_clean.keep_in_client_indexers", h)
        self.assertIn("private trackers list</a>", h)
        clean = S.render_queue(self.rep(rows=[], normal=[qrow(5, "normal")]), "report only", "cmd", libs=LIBS)
        self.assertIn("The queue is clean.", clean)                     # QW32
        self.assertIn("1 downloading normally", clean)   # the chip's and heading's words (mobile-8)
        self.assertNotIn("Usenet downloads are only", clean)

    def test_row_buttons_name_their_row(self):
        # QW6
        acts = S.queue_acts(qrow(1, "needs_you"), LIBS)
        self.assertEqual(next(a for a in acts if a["do"] == "import")["aria"], "Import Film 1…")
        self.assertIn("aria-label='Explain: Film.1.1080p.x265-GRP'", S.queue_explain(qrow(1, "x")))

    def test_row_confirm_names_the_title_and_why(self):
        # QW29, QW30, QW31
        f = {"do": "queue-remove", "instance": "radarr", "title": "Harbor Lights", "release": "Harbor.Lights.x264-Q",
             "queue": "9"}
        h = S.confirm_flat(S.act_confirm_text(f, {"protocol": "torrent", "why": "far too small: 212 MB", "private": True}))
        self.assertIn("<h2>Remove Harbor Lights and delete its downloaded files?</h2>", h)
        self.assertIn("<code class=rel>Harbor.<wbr>Lights.<wbr>x264-Q</code>", h)
        self.assertIn("in <b>radarr</b>. <b>On the list because:</b> far too small: 212 MB", h)
        self.assertIn("Its tracker is private", h)
        u = S.confirm_flat(S.act_confirm_text(f, {"protocol": "usenet"}))
        self.assertIn("Wanted → Manual Import", u)


class Wanted(unittest.TestCase):
    def test_calendar_no_search_before_it_airs_and_release_in_words(self):
        # QW38, QW39
        items = [("radarr", "radarr", {"item": 3, "title": "Harbor Lights", "date": "2026-12-20", "kind": "digital"}),
                 ("radarr", "radarr", {"item": 4, "title": "Quiet Pines", "date": "2026-12-09", "kind": "cinemas"})]
        h = S._calendar_html(items, "/wanted", LIBS, today="2026-12-09")
        self.assertIn("Digital release", h)
        self.assertIn("In cinemas", h)
        self.assertIn("not out yet", h)
        self.assertEqual(h.count(">Search now</button>"), 1)            # today's row only

    def test_rows_without_buttons_say_where(self):
        # QW42
        # a series row with no episode to search opens the title's page (its Search buttons), never a dead end
        self.assertIn("href='/title?lib=sonarr&amp;id=3'>Open the title →</a>",
                      S.wanted_acts("sonarr", "sonarr", {"item": 3}, "/wanted", LIBS))
        self.assertIn("search it in Sonarr", S.wanted_acts("sonarr", "sonarr", {"item": 0}, "/wanted", LIBS))

    def test_dates_read_as_words(self):
        # QW44
        self.assertEqual(S.wanted_date("2002-09-20"), "<time title='2002-09-20'>Sep 20 2002</time>")  # the page's one day style
        self.assertEqual(S.wanted_date(""), "-")

    def test_read_again_and_cutoff_words(self):
        # QW37, QW43
        d = {"app": "radarr", "at": "2026-12-09T03:00:00", "missing": {"total": 0, "rows": []},
             "cutoff": {"total": 1, "rows": [{"item": 3, "title": "Harbor Lights", "date": "2001-01-01"}]},
             "calendar": []}
        h = S.render_wanted(d, "radarr", ["radarr", "sonarr"], LIBS, tab="cutoff")
        self.assertRegex(h, r"&amp;fresh=1'[^>]*>(<[^>]+>)*Check again")      # a toolbar link now (ux106 M21)
        self.assertIn("<a href='/search'>upgrade search</a>", h)

    def test_all_libraries_heading_says_how_many_it_shows(self):
        # QW45
        read = {"app": "radarr", "missing": {"total": 2436, "rows": [{"item": i, "title": f"T{i}",
                                                                       "date": "2001-01-01"} for i in range(1, 4)]}}
        h = S.render_wanted(None, None, ["radarr", "sonarr"], LIBS, every=[("radarr", read)])
        self.assertIn("(newest 3 of 2,436)", h)

    def test_forget_ages_one_librarys_reads(self):
        svc = type("Svc", (), {})()
        import threading
        svc.lock = threading.Lock()
        svc.wanted_cache = {("radarr", 1, "newest"): (10 ** 9, "a"), ("sonarr", 1, "newest"): (10 ** 9, "b")}
        S.Service.wanted_forget(svc, "radarr")                       # 1.2.6: old, so it is read again, but kept
        self.assertLess(svc.wanted_cache[("radarr", 1, "newest")][0], S.time.monotonic() - S.WANTED_TTL)
        self.assertEqual(svc.wanted_cache[("radarr", 1, "newest")][1], "a")
        self.assertEqual(svc.wanted_cache[("sonarr", 1, "newest")], (10 ** 9, "b"))


class NewGroups(unittest.TestCase):
    def test_detail_and_suggested_stage(self):
        # TF9
        d = {"group": "Kxz", "grabs": 3, "instances": ["radarr"], "example": "Film.2001.1080p-Kxz",
             "known": ["TRaSH: LQ"], "suggest": "lq"}
        self.assertEqual(S.new_group_detail(d), "3 grabs in radarr · e.g. Film.2001.1080p-Kxz · listed by TRaSH: low quality")
        st = S.new_group_stage("Kxz", d)
        self.assertEqual(st["fields"], {"group": "Kxz", "tier": "lq"})
        self.assertIsNone(S.new_group_stage("bad name", d))
        self.assertIsNone(S.new_group_stage("Kxz", {"suggest": None}))


if __name__ == "__main__":
    unittest.main()
