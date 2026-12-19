"""Visual review round 26, second check: Status (/), To fix (/fix), Review one by one (/fix/review) and their confirm
pages (items R1 to R16). Offline; made-up titles only.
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
from test_round26_fix import JobInfo, row  # noqa: E402


class TabCounts(unittest.TestCase):
    def test_pill_stays_whole_on_a_phone(self):
        # R1: only the label wraps; the count pill is never split into "23/0"
        self.assertIn("div.tabs .c{margin-left:0;white-space:nowrap;flex:none}", S.CSS)
        self.assertIn(":is(div.tabs,div.hub)>a{gap:2px 5px}", S.CSS)


class BrokenNowAgrees(C.ServiceBase):
    def test_down_libraries_one_row_each_as_on_status(self):
        # R2: a library that is down is one To fix row, as on Status; the Apps check's "not reachable" alert is said
        # under them, so both pages count the same
        svc = self.service(jobs={})
        wj(self.cfg["state_dir"], "fleet.json", {"at": "2026-12-14T08:00:00", "instances": {},
                                                 "unreachable": ["radarr", "sonarr"],
                                                 "connect_errors": {"radarr": "connection refused",
                                                                    "sonarr": "HTTP Error 401: Unauthorized"}})
        svc.problems["fleet problems"] = {"since": "2026-12-01T00:00:00",
                                          "msg": "FLEET: 0 danger, 0 warning, 0 health errors on 0 library(ies); "
                                                 "2 not reachable"}
        items = [i for i in svc.fix_items() if i["area"] == "problem"]
        self.assertEqual([i["id"] for i in items], ["problem:radarr:down:radarr", "problem:sonarr:down:sonarr"])
        self.assertNotIn("App problems", [i["what"] for i in items])
        self.assertTrue(items[0]["what"].startswith("radarr "))
        self.assertTrue(all(i.get("run") == "fleet" and i["fix"].endswith("then press Check apps again.")
                            for i in items))
        self.assertEqual(items[0]["link"], "/settings?tab=libraries#lib-radarr")

    def test_full_disk_goes_to_about_on_both_pages(self):
        # R2: one place on Status and To fix. Review 7 (3): About (it names the State folder), not Storage, which
        # shows the media folders' free space
        ew = S.problem_words("state not writable", "[Errno 28] No space left on device: '/config/state/x.json'")
        self.assertEqual(S.alert_place("state not writable", ew, "/storage", "Storage"), ("/system/about", "About"))
        self.assertEqual(ew.kind, "disk")
        self.assertTrue(ew.fix.startswith("This is the disk your /config folder is on, not your media disk."))
        _, btns = S.problem_html("state not writable", "[Errno 28] No space left on device")
        self.assertIn("href='/system/about'>About →</a>", btns)
        self.assertNotIn("/storage", btns)
        self.assertEqual(S.alert_place("verify failed", ew, "/x", "X"), ("/x", "X"))


class NoReleaseName(unittest.TestCase):
    def test_open_the_title_leads(self):
        # R3: the advice says "Open the title": that is the first button, Open Mis-scored files under More
        it = row("misscored", "1 file: no stored release name", "sonarr", link="/mismatches?lib=sonarr",
                 open_title=["sonarr", 108])
        h = S.fix_actions(it, back="/fix")
        first = h.split("<span class=rmenu>")[0]
        self.assertIn("<a class=btn href='/title?lib=sonarr&amp;id=108'>Open the title →</a>", first)
        self.assertNotIn("Open Mis-scored files", first)
        self.assertIn("Open Mis-scored files", h)


class CheckedLine(unittest.TestCase):
    def test_files_line_carries_the_check(self):
        # review 2 (13): "checked …" and Check again are in the heading row, as in every section; the files line
        # ("2 files in 2 groups") stays a line of its own
        rows = [row("misscored", "1 file: x", nfiles=1, fix="A."), row("misscored", "1 file: y", nfiles=1, fix="B.")]
        with JobInfo():
            html = S.render_fix(rows, area="misscored")
        self.assertIn("<p class=mut data-count-files='2' data-count-groups='2'>2 files in 2 groups", html)
        self.assertRegex(html, r"</h2> <span class='fxsum mut fxsumb'><span class=mut>checked [^\n]*?>Check again"
                               r"</button></span></summary>")
        self.assertNotIn("fxchkl", html)

    def test_heading_carries_the_check_when_there_is_no_line(self):
        # R5: nothing to sit beside: the section's heading row says when it was checked
        rows = [row("queue", "A", fix="One."), row("queue", "B", fix="Two.")]
        old = S.JOB_INFO_FN
        import datetime as _dt
        recent = (_dt.datetime.now() - _dt.timedelta(hours=1)).isoformat(timespec="seconds")
        S.JOB_INFO_FN = lambda n: {"last": recent}     # recent, so the list isn't flagged as old whatever today is
        try:
            html = S.render_fix(rows, area="queue")
        finally:
            S.JOB_INFO_FN = old
        self.assertRegex(html, r"</h2> <span class='fxsum mut'><span class=mut>checked <time[^>]*>[^<]+</time></span></span></summary>")
        self.assertIn("section>details>summary>.fxsum{margin-left:auto;", S.CSS)

    def test_band_has_no_count(self):
        # R9: "What to do:" on every band, never "What to do (3):" on the first only
        rows = [row("hdr", f"T{n}", fix="Same.") for n in range(2)] + [row("hdr", "T9", fix="Other.")]
        with JobInfo():
            html = S.render_fix(rows, area="hdr")
        self.assertNotRegex(html, r"What to do \(\d+\):")


class Verdict(unittest.TestCase):
    def test_side_counts_drop_their_dots_on_a_phone(self):
        # R7: the dot is its own span, hidden on a phone where the counts wrap as a spaced row
        self.assertEqual(S._nw_join(["17 to decide"]), "<span class=nw><span class=vdot>· </span>17 to decide</span>")
        self.assertIn("section.needs.hero .vsub .vdot{display:none}", S.CSS)

    def test_steps_left_stays_whole(self):
        st = {"checklist": [["a", True, ""], ["b", False, ""], ["c", False, ""]]}
        with mock.patch.object(S, "setup_left", lambda st: ["b", "c"]):
            h = S.setup_next_line(st)
        self.assertIn("<span class=nw>2 steps left</span>", h)


class AboutWords(unittest.TestCase):
    def test_intro_names_stage_this_rank(self):
        # R8
        self.assertIn("Unmonitor…, Stage this rank or Stage: block this group)", S.render_fix([row("hdr")]))


class WatchEmpty(unittest.TestCase):
    def test_says_where_the_notes_are(self):
        # R10: an empty watch-history list says its notes are on the other list, with the link
        with JobInfo():
            html = S.render_fix([row("keep", info=True), row("keep", "B", info=True)], area="watch")
        self.assertIn("Nothing to free here. Watch history has 2 notes on often-watched titles to protect: "
                      "<a href='/fix?area=keep'>see them →</a>", html)


class ReviewCardMain(unittest.TestCase):
    def test_first_action_is_solid_in_every_area(self):
        # R11: a plain first button or link turns solid on the card
        it = row("loops", link="/upgrades", acts=[{"do": "releases", "instance": "radarr", "item": "4",
                                                   "title": "T", "label": "Interactive Search"}])
        old = S.PAGE_AUTH_FN
        S.PAGE_AUTH_FN = lambda: True
        try:
            h = S.fix_actions(it, back="/fix/review?area=loops&i=0", flat=True)
            h2 = S.fix_actions(row("storage", link="/title?lib=radarr&id=4"), back="/x", flat=True)
        finally:
            S.PAGE_AUTH_FN = old
        self.assertRegex(h, r"^<form[^>]*>.*?<button class='pri'")
        self.assertTrue(h2.startswith("<a class=btn href='/title?lib=radarr&amp;id=4'>"))   # §9.2: a link stays secondary


class ConfirmLead(unittest.TestCase):
    def test_file_comes_first(self):
        # R12: Replace file… and Delete this copy… name the file before What happens and Undo
        for after in ("search", "unmonitor"):
            t = S.act_confirm_text({"do": "delete-file", "instance": "radarr", "item": "4", "file": "9",
                                    "title": "Harbor Lights", "after": after, "path": "/m/Harbor.mkv"}, {})
            self.assertIn("<p class=dlg-lead>In <b>radarr</b>: <code>/m/Harbor.mkv</code></p>", t)
            page = S.render_confirm("Confirm", t, "/act", {}, "Go", "/fix", **t.slots)
            self.assertLess(page.index("dlg-lead"), page.index("What happens:"))


class TorrentNote(unittest.TestCase):
    def test_sentence_then_its_button(self):
        # R13: the sentence, then the button on its own line; the band's repeat of it goes
        fix = (f"Start them now. Its button is off while qBittorrent's buttons are off: turn them on at "
               f"{S.QBIT_SWITCH_WHERE}, or start them in the torrent client.")
        h, out = S.storage_ideas_head([{"area": "torrents", "fix": fix}], [{"area": "torrents", "fix": fix}])
        self.assertIn("<div class=tbtnoff><p class=warn>", h)
        self.assertIn("<p class=btnrow><a class='btn small'", h)
        self.assertNotIn("each asks first there", h)
        self.assertEqual(out[0]["fix"], "Start them now. Until then, start them in the torrent client.")
        self.assertNotIn("see the note at the top", out[0]["fix"])


class StagePick(unittest.TestCase):
    def test_count_and_one_row(self):
        # R14: "(1 to do, 1 staged)", never "(1, 1 staged)"; the list, Stage this rank and More one row
        self.assertEqual(S.head_n([{"staged": True}, {}]), "1 to do, 1 staged")
        self.assertIn("td.act.fx .acts>form.stagepick{display:contents}", S.CSS)


class ReplaceLabel(C.ServiceBase):
    def test_short_label_and_phone_wait_note(self):
        # R6: the row names the episode, so the button is "Replace file…"; a wait note goes under the words on a
        # phone so More fits beside the button
        self.assertIn("td.act.fx .acts button .wt{display:block;", S.CSS)
        self.assertNotIn("'s file…\" if ep", _testenv.service_source())


class JumpLinks(unittest.TestCase):
    def test_long_name_wraps_in_its_column(self):
        # R16
        # 1.0.6 V12: the label wraps in its column and its count follows the last word
        self.assertIn("ul.arealinks>li{min-width:0;white-space:normal;display:block;padding-right:12px}", S.CSS)
        self.assertIn("ul.arealinks a{overflow-wrap:anywhere;white-space:normal;min-width:0}", S.CSS)


if __name__ == "__main__":
    unittest.main()
