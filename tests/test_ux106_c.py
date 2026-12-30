"""1.0.6 UX, package C: Status, To fix and Review one by one.

- H4: a section's bulk bar says "Tick rows first" while none is ticked (CSS swaps it once one is).
- H5: To fix advice names only buttons the row has, and never "the rows above".
- M10: Status' toolbar says "Check for edits" on a phone; the full words stay on a wide screen and in its name.
- M12: every To fix tab has one "Review all N one by one" at its top; its sections have none of their own.
- M13: the review card is as wide as a confirm page, its progress bar has a visible fill, one way back, and it says
  where hidden rows are found again.
- L4: Recent upgrades' size bar says what it shows; "10 more ·" never splits; "Press Apply in Unraid".
- L6: a 4K HDR row names its release group as one ("group NTb").
- R4 / §9.3: a row alone with its advice says it in the row, not under a band of its own; short rename advice.
- R6: To decide's tiles share the row evenly; the Setup banner is not repeated under the hero's Next step line.
Run: python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def row(area, what="Harbor Lights", lib="radarr", **kw):
    return dict({"id": f"{area}:{lib or '-'}:{what}", "area": area, "library": lib, "what": what, "detail": "",
                 "fix": "Do the thing.", "cmd": None, "link": None, "overlay": None, "ignored": False}, **kw)


def status(**kw):
    st = {"jobs": {}, "sweep": {"enabled": True, "state": "running", "reason": "", "searches": [],
                                "stop_requested": False, "waiting_on": None, "waiting_since": None},
          "guards": [], "audit": None, "groups": None, "versions": {"tool": "1.0.0", "data_version": "x"},
          "to_fix": {}, "pending_changes": 0}
    st.update(kw)
    return st


def fix_service(case, reports):
    """a Service (tests/test_container.py's) whose reports are the given ones, for fix_items"""
    from unittest import mock
    import test_container as C
    base = C.ServiceBase("setUp")
    base.setUp()
    case.addCleanup(base.tearDown)
    svc = base.service()
    p = mock.patch.object(svc, "report", lambda name, *a, **k: reports.get(name))
    p.start()
    case.addCleanup(p.stop)
    return svc


class BulkHint(unittest.TestCase):
    def test_hint_while_none_is_ticked(self):
        html = S.render_fix([row("hdr", "A"), row("hdr", "B", "radarr-4k")], area="hdr")
        self.assertIn("<span class='mut tkoff'>Tick rows first. </span>", html)
        self.assertIn("<span class='mut caps'>Per press, at most: 200 to hide</span>", html)   # the cap: its own line
        self.assertIn("section:has(input.bsel:checked) form.bulk span.tkoff{display:none}", S.CSS)
        # the faded buttons stay as they were (decision 7): only the hint is new
        self.assertIn("section.fold:not(:has(input.bsel:checked)) form.bulk.stick button:not(.whole){opacity:.5;", S.CSS)


class AdviceNamesRealButtons(unittest.TestCase):
    def test_queue_clean_advice_names_remove(self):
        # behavior, not source (inspect.getsource reads a stale line cache in the full run): a fake the queue
        # check would remove, while queue cleaning only reports
        svc = fix_service(self, {"queue": {"rows": [{"instance": "radarr", "title": "Harbor Lights", "id": 7,
                                                     "downloadId": "abc", "category": "fake", "act": "remove",
                                                     "detail": "a fake"}]}})
        fix = [i["fix"] for i in svc.fix_items() if i["area"] == "queue"]
        self.assertTrue(fix, "no queue row")
        self.assertIn("Press Remove… to take one out", fix[0])
        self.assertNotIn("Remove and blocklist… takes one", fix[0])

    def test_space_pause_and_signals_words(self):
        import inspect
        src = inspect.getsource(S.Service._torrent_job_fix_items)
        self.assertNotIn("rows above", src)
        self.assertIn("there is no Start button here while", src)
        self.assertIn("(no hardlink)", src)
        # the off sentence still loses its place under Storage ideas' note
        f = ("Pausing for low space starts them again once free space is back above its limit. To start them sooner, "
             "start them in the torrent client: there is no Start button here while qBittorrent's buttons are off "
             f"(turn them on at {S.QBIT_SWITCH_WHERE}).")
        _h, items = S.storage_ideas_head([], [row("torrents", "x", None, fix=f)])
        self.assertIn("(see the note at the top).", items[0]["fix"])
        self.assertNotIn("Start the torrents paused", items[0]["fix"])


class Toolbar(unittest.TestCase):
    def test_check_for_edits_short_on_a_phone(self):
        tb = S.toolbar_links("Status")
        self.assertIn(">Check for edits<span class=tbl> in Radarr or Sonarr</span></span></button>", tb)
        self.assertIn("aria-label='Check for edits in Radarr or Sonarr: run the", tb)
        self.assertIn("@media (max-width:47.5em){.toolbar .tb form.tba>button span.tbl{display:none}}", S.CSS)


class ReviewAll(unittest.TestCase):
    def test_every_tab_has_review_all_and_no_section_links(self):
        rows = [row("hdr", f"T{n}", fix=f"Advice {n}.") for n in range(3)] + [row("newgroups", "G", None)]
        html = S.render_fix(rows, tab="suggestions")
        self.assertIn("href='/fix/review?area=allsuggestions'>Review all 4 one by one</a>", html)
        self.assertNotIn("Review one by one →", html)
        st = [row("storage", f"S{n}") for n in range(3)]
        self.assertIn("href='/fix/review?area=allstorage'>Review all 3 one by one</a>",
                      S.render_fix(st, tab="storage"))
        # an area's own page keeps its section link
        self.assertIn("Review one by one →", S.render_fix(rows, area="hdr"))

    def test_review_card_for_a_tab(self):
        rows = [row("hdr", "A"), row("newgroups", "B", None), row("queue", "C")]
        html = S.render_fix_review(rows, "allsuggestions")
        self.assertIn("Every suggestion <span class=mut>1 of 2</span>", html)
        self.assertIn("href='/fix?tab=suggestions'>← Back to the list</a>", html)
        self.assertEqual(S.act_back("/fix/review?area=allstorage&i=2"), "/fix/review?area=allstorage&i=2")
        self.assertFalse(set(S.FIX_REVIEW_TABS) & set(S.FIX_AREAS))


class ReviewCard(unittest.TestCase):
    def test_width_progress_one_back_and_hidden(self):
        html = S.render_fix_review([row("hdr", "A"), row("hdr", "B")], "hdr")
        self.assertIn("<section class='card rvcard'>", html)
        self.assertEqual(html.count(">← Back to the list</a>"), 1)
        self.assertNotIn("See the whole list", html)
        self.assertIn("Hidden rows are listed under <a href='/fix?area=hdr&amp;ignored=1'>Hidden</a>", html)
        self.assertIn("section.rvcard,p.rvnote{max-width:760px}", S.CSS)
        self.assertIn("progress.rvp::-webkit-progress-value{background:var(--link)", S.CSS)
        self.assertIn("aria-label=Previous>‹<span> Previous</span></a>", S.render_fix_review([row("hdr", "A"), row("hdr", "B")], "hdr", i=1))


class StatusPolish(unittest.TestCase):
    def test_recent_upgrades(self):
        rows = [{"title": f"T{i}", "instance": "radarr", "date": "2026-12-04T08:00:00Z", "codec": "x265",
                 "size_gb": 5.4, "size_delta_gb": -6.4} for i in range(12)]
        h = S.render_recent_upgrades(rows, "2026-12-04T12:00:00", limit=5)
        self.assertIn("<span class=sbart title='6.4\xa0GB smaller than the file it replaced (a full half of the bar is 10 GB or more)'>", h)
        self.assertNotIn("sbar dn' aria-hidden=true title=", h)          # P3: one title, not two
        self.assertIn("<span class=nw>7 more ·</span> <a class=nw href='/upgrades'>", h)
        self.assertIn("#recent td.num+td.nw,#recent th.num+th{padding-left:16px}", S.CSS)

    def test_press_apply_in_unraid(self):
        old = S.zone_is_utc
        S.zone_is_utc = lambda: True
        try:
            self.assertIn("Press Apply in Unraid:", S.zone_card())
        finally:
            S.zone_is_utc = old


class GroupLabel(unittest.TestCase):
    def test_hdr_row_names_the_group(self):
        svc = fix_service(self, {"hdr": {"instances": {"radarr": {"rows": [
            {"title": "Harbor Lights", "year": 2011, "range": "DV", "group": "NTb", "item_id": 5, "file_id": 50,
             "problems": ["Dolby Vision with no HDR10 fallback: wrong colors on players without DV"]},
            {"title": "Night Ferry", "year": 2012, "range": "DV", "group": "", "item_id": 6, "file_id": 60,
             "problems": ["Dolby Vision with no HDR10 fallback: wrong colors on players without DV"]}]}}}})
        det = {i["what"].split(" (")[0]: i["detail"] for i in svc.fix_items() if i["area"] == "hdr"}
        self.assertIn("group NTb", det["Harbor Lights"])
        self.assertIn("no group", det["Night Ferry"])


class OneRowAdvice(unittest.TestCase):
    def test_band_only_over_two_rows(self):
        rows = [row("hdr", "A", fix="Shared advice."), row("hdr", "B", fix="Shared advice."),
                row("hdr", "C", fix="Its own advice."), row("hdr", "D", fix="Shared advice.")]
        html = S.render_fix(rows, area="hdr")
        # G1 S9: once a section has a band, a row alone with its advice gets a band too, without Select all
        self.assertEqual(html.count("<tr class=grp>"), 2)
        # 1.0.8: and its group's select; review 3 (B1): at the band's right, beside its words
        self.assertIn("<b>What to do:</b> Shared advice.</div><a class=bsel-g ", html)
        self.assertIn(">Select these 3</a></div></div></td></tr>", html)
        # review 5 (C4): the label is said once per section, so the band after the first has the advice alone
        self.assertIn("<div class=bgtx>Its own advice.</div></div></div></td></tr>", html)
        self.assertEqual(html.count("<b>What to do:</b>"), 1)
        self.assertNotIn("Select these 1", html)
        self.assertNotIn("<div class=fxone><b>What to do:</b> Its own advice.</div>", html)
        # a section with no band over two rows keeps each row's own advice in the row
        alone = S.render_fix([row("hdr", "A", fix="One."), row("hdr", "B", fix="Two.")], area="hdr")
        self.assertEqual(alone.count("<tr class=grp>"), 0)
        self.assertIn("<div class=fxone><b>What to do:</b> One.</div>", alone)

    def test_rename_advice_is_short(self):
        for k in ("scores_as_x264", "name_lacks_group", "no_release_name"):
            self.assertNotIn("(it shows the new names", S.MISMATCH_CAUSE_FIX[k])
        self.assertIn("Rename… on the row, or the Naming fix for the rest.", S.MISMATCH_CAUSE_FIX["scores_as_x264"])


CL = [["page password", True, ""], ["config edited", True, ""], ["private trackers", False, ""],
      ["sweep enabled", True, ""]]


class StatusHero(unittest.TestCase):
    def test_to_decide_tiles_share_the_row(self):
        # 1.1.2 (decision 6): built by status_lists, no longer shown on Status
        h = "".join(S.status_lists(status(to_fix={"hdr": 2, "storage": 3}))[2])
        self.assertEqual(h.count("<li class='dec tdc'>"), 2)
        one = "".join(S.status_lists(status(to_fix={"hdr": 2}))[2])
        self.assertIn("<li class='dec tdc tdc1'>", one)
        self.assertNotIn("dec tdc", S.needs_you_html(status(to_fix={"hdr": 2, "storage": 3})))
        self.assertIn("ol.todo>li.tdc{grid-column:span 3}", S.CSS)

    def test_setup_said_once_with_hide_in_the_hero(self):
        page = S.render(status(checklist=CL, to_fix={"queue": 1}))
        self.assertNotIn("setup1", page)
        self.assertIn("<div class=nsrow><p class=nextstep><b>Next step:</b>", page)
        self.assertIn(f"action='{S.SETUP_HIDE_POST}'><button class=small title='Hidden", page)
        # with the upgrade search's warning the banner stays for the warning only (1.0.6 V6): the hero's Next step
        # line says the step, the banner never says it a second time
        warn = [["naming fixed", False, ""], ["sweep enabled", True, ""]]
        page = S.render(status(checklist=warn, to_fix={"queue": 1}))
        self.assertIn("<section class='warn setup1 s1extra'>", page)
        self.assertIn("class=nsrow", page)
        self.assertEqual(page.count("Next step:"), 1)
        # hidden: neither
        page = S.render(status(checklist=CL, to_fix={"queue": 1}, setup_hidden=True))
        self.assertNotIn("setup1", page)
        self.assertNotIn("nsrow", page)


if __name__ == "__main__":
    unittest.main()
