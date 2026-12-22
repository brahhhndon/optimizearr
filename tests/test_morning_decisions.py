"""The owner's morning answers of 2026-12-19 (1.1.0): Setup's Apply is the main button, the header says "held",
To fix's badge reads "+N more", queue cleaning's safety stop is amber, About reads the state folder's free space and
its write check, and a sidebar section's red number counts red badges only. (Scored copies, item 5, are in
test_scored_copies.py.) Offline. Run: python3 -m unittest discover -s tests -v"""
import os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

ROOT = os.path.dirname(HERE)


class SetupApplyIsTheButton(unittest.TestCase):
    def test_apply_leads_discard_beside_it(self):
        h = S.render_setup({"checklist": [], "setup_na": {}, "jobs": {}, "pending_changes": 2})
        line = h[h.index("st-staged"):]
        line = line[:line.index("</div>")]
        # Apply: the main button, a link to Changes' What Apply changes (its own Apply… and confirm page), no POST
        apply_at = line.index("<a class='btn nav' href='/changes#summary'>Apply on Changes →</a>")
        discard_at = line.index("action='/changes/discard'")
        self.assertLess(apply_at, discard_at)
        self.assertNotIn("/changes/apply", line)
        self.assertIn("<button class='small'>Discard staged changes…</button>", line)

    def test_nothing_staged_no_line(self):
        h = S.render_setup({"checklist": [], "setup_na": {}, "jobs": {}, "pending_changes": 0})
        self.assertNotIn("Apply on Changes", h)


class HeaderHeld(unittest.TestCase):
    BODY = "<header class=top><form class=find></form><div class=hl></div></header>"

    def test_held_pill_only_while_held(self):
        h = S.nav_fill(self.BODY, "/", badges={"foot": {"sweep": "held"}})
        self.assertIn("<a class='pill p-warn heldpill' href='/search#sweep' title='The upgrade search is held: Upgrade "
                      "search says why' aria-label='Upgrade search: held'><span class=hpw>Upgrade search: </span>held"
                      "</a><div class=hl>", h)
        for sw in ("running", "off", "error", "stopping", ""):
            self.assertNotIn("heldpill", S.nav_fill(self.BODY, "/", badges={"foot": {"sweep": sw}}), sw)
        self.assertNotIn("heldpill", S.nav_fill(self.BODY, "/", badges={}))
        self.assertEqual(S.held_html("held"), "")

    def test_beside_the_running_pill(self):
        h = S.nav_fill(self.BODY, "/", badges={"foot": {"sweep": "held"}}, running="audit")
        self.assertLess(h.index("runpill"), h.index("heldpill"))

    def test_every_served_page_shows_it_without_script(self):
        # the handler's one nav_fill call passes nav_state's badges, the foot among them, so every page shows the pill
        # server-side (held_html reads badges["foot"]["sweep"])
        import shutil
        sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
        import make as M
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        svc = M.build(tmp)
        held = dict(svc.nav_foot_state(), sweep="held")
        with mock.patch.object(svc, "nav_foot_state", return_value=held):
            srv = M.serve(svc, 0)
            _testenv.serve(srv)
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            import urllib.request
            for path in ("/", "/fix", "/queue", "/changes", "/settings?tab=general", "/system/tasks", "/search"):
                with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}{path}", timeout=60) as r:
                    page = r.read().decode()
                self.assertIn("<a class='pill p-warn heldpill' href='/search#sweep'", page, path)

    def test_css_phone_dot_and_word(self):
        self.assertIn("39-morning.css", S.css_files())
        self.assertIn("header.top a.pill.heldpill .hpw{display:none}", S.CSS)
        # 1.1.2 (R10-4): the held pill's gap rule moved under the same media query
        self.assertIn("@media (min-width:1024px){header.top a.pill.heldpill{display:none}", S.CSS)

    def test_page_script_redraws_it(self):
        with open(os.path.join(ROOT, "ui", "js", "lib", "live-nav.mjs")) as fh:
            js = fh.read()
        self.assertIn('el("a", "pill p-warn heldpill")', js)
        self.assertIn("onPulse(drawHeld)", js)
        self.assertIn('r.t === "Upgrade search: held"', js)
        # the words the script matches are the foot row's own
        self.assertIn({"h": "/search#sweep", "d": "warn", "t": "Upgrade search: held"},
                      S.nav_foot_rows({"sweep": "held"}))


class FixBadgeMore(unittest.TestCase):
    def test_plus_n_more(self):
        h = S.fix_split_html((11, 4))
        self.assertIn("<span class='n warn' title='4 more problems'>+4 more</span>", h)
        self.assertIn("<span class='n warn'>4</span>", S.fix_split_html((0, 4)))      # alone: just the number
        with open(os.path.join(ROOT, "ui", "js", "lib", "live-nav.mjs")) as fh:
            self.assertIn("both ? `+${more} more` : more", fh.read())


class QueueStopAmber(unittest.TestCase):
    def test_row_is_amber(self):
        st = {"problems": [{"key": "queue clean safety stop", "msg": "SAFETY STOP: 14 of 18 downloads would be "
                            "removed, more than the limit of 5 a run. Nothing was removed.", "since": "2026-12-12T10:00"}]}
        row = next(b for b in S.status_lists(st)[0] if "Queue cleaning stopped itself" in b)
        self.assertTrue(row.startswith("<li class='warn'>"), row)
        st = {"problems": [{"key": "disk running out", "msg": "x", "since": "2026-12-12T10:00"}]}
        self.assertTrue(S.status_lists(st)[0][0].startswith("<li class='bad'>"))
        self.assertIn("ol.todo>li.warn{border-left-color:var(--warn)", S.CSS)


class QueueStopCountsAmber(unittest.TestCase):
    """the owner's two answers together: the stop is amber, and a red number counts red items only. A lone queue
    stop is amber in its row, the verdict, the sidebar's To fix pill and the phone's dot; red counts red rows only"""
    STOP = {"key": "queue clean safety stop", "msg": "SAFETY STOP: 14 of 18 downloads would be removed, more than "
            "the limit of 5 a run. Nothing was removed.", "since": "2026-12-12T10:00"}
    RED = {"key": "disk running out", "msg": "x", "since": "2026-12-12T10:00"}

    def test_lone_stop_is_amber_everywhere(self):
        st = {"problems": [self.STOP], "to_fix": {"problem": 1}}
        split = S.status_split(st)
        self.assertEqual(split, (0, 1))
        h = S.needs_you_html(st)
        self.assertIn("<section class='needs hero warn", h)                       # the verdict
        self.assertIn("<em>1</em> problem</span>", h)
        self.assertNotIn("broken now", h)
        self.assertNotIn("<li class='th bad'>", h)                                # no red Broken now header
        # 1.1.2 (decision 6): the amber row keeps its own header and buttons on Status; the verdict counts it
        self.assertIn("<li class='th prob'>Stopped itself, nothing removed <b>1</b>", h)
        self.assertIn("<li class='warn'><span class=tdw><b>Queue cleaning stopped itself</b>", h)    # the row
        pill = S.fix_split_html(split)                                            # the sidebar's pill
        self.assertIn("<span class='n warn'>1</span>", pill)
        self.assertNotIn("n bad", pill)
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": split})["c"], "warn")    # the phone's dot
        self.assertEqual(S.nav_badge_spec("/fix", None, {"fix_split": split})["split"], [0, 1])   # the script's

    def test_red_counts_red_rows_only(self):
        st = {"problems": [self.STOP, self.RED], "to_fix": {"problem": 2}}
        split = S.status_split(st)
        self.assertEqual(split, (1, 1))
        h = S.needs_you_html(st)
        self.assertIn("<section class='needs hero bad", h)
        self.assertIn("<em>1</em> broken now", h)
        self.assertIn("<li class='th bad'>Broken now <b>1</b></li>", h)
        # the amber row leads the Problems, after Broken now's red one
        self.assertLess(h.index("<li class='th bad'>"), h.index("<li class='th prob'>Stopped itself"))
        self.assertLess(h.index("<li class='th prob'>"), h.index("Queue cleaning stopped itself"))
        self.assertEqual(S.menu_fix_spec(None, {"fix_split": split})["n"], 1)

    def test_restored_row_is_amber_too(self):
        st = {"restored_after_apply": {"instance": "radarr", "at": "2026-12-12T10:00"}}
        self.assertEqual(S.status_split(st), (0, 1))
        self.assertIn("<section class='needs hero warn", S.needs_you_html(st))


class AboutStateFolder(unittest.TestCase):
    def setUp(self):
        # STATE_WRITE_ERRORS is the process's own list of failed saves: an earlier test's thread that wrote into its
        # temporary folder after the folder was gone leaves a row there. These tests read a fresh folder, so they
        # start from an empty list (the service has one state folder; its list is that folder's)
        p = mock.patch.dict(S.STATE_WRITE_ERRORS, {}, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def test_free_space_and_writable(self):
        with tempfile.TemporaryDirectory() as d:
            h = S.state_dir_health(d)
            self.assertIsInstance(h["free"], int)
            self.assertIs(h["writable"], True)
            self.assertIsNone(h["failed"])
            page = S.render_about({}, {"state": d, "state_health": h})
            self.assertIn(f"<tr><th>State folder</th><td>{d} <span class=sfh>· ", page)
            # os.access checks permissions only (root passes it; a full disk isn't seen): the words say just that
            self.assertIn(" free · <span class=ok>permissions allow saving</span></span>", page)
            self.assertNotIn("can be written", page)

    def test_failed_save_is_the_alerts_own_check(self):
        # the "state not writable" alert's check (STATE_WRITE_ERRORS, a save that failed) wins over the permissions
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(S.STATE_WRITE_ERRORS, {os.path.join(d, "state.json"): "[Errno 28] No space left"},
                                 clear=True):
                h = S.state_dir_health(d)
            self.assertIs(h["writable"], True)
            self.assertEqual(h["failed"], "[Errno 28] No space left")
            self.assertIn("<span class=warn>saving failed: [Errno 28] No space left</span>", S.state_health_html(h))
            self.assertEqual(os.listdir(d), [])                           # read-only: nothing written there

    def test_failures_read_unknown(self):
        with mock.patch("shutil.disk_usage", side_effect=OSError("nope")), mock.patch("os.path.isdir", return_value=True), \
                mock.patch("os.access", side_effect=OSError("nope")):
            h = S.state_dir_health("/x")
        self.assertEqual(h, {"free": None, "writable": None, "failed": None})
        self.assertIn("free space unknown · <span class=mut>writable: unknown</span>", S.state_health_html(h))
        self.assertIn("<span class=warn>permissions don't allow saving</span>",
                      S.state_health_html({"free": 5e9, "writable": False}))
        self.assertEqual(S.state_dir_health(""), {"free": None, "writable": None, "failed": None})
        self.assertIs(S.state_dir_health("/no/such/folder/here")["writable"], False)     # a missing folder: no
        self.assertEqual(S.state_health_html(None), "")

    def test_path_is_escaped(self):
        page = S.render_about({}, {"state": "/config/<x>", "state_health": {"free": None, "writable": None}})
        self.assertIn("/config/&lt;x&gt;", page)
        self.assertNotIn("/config/<x>", page)


class SectionBadgeRedOnly(unittest.TestCase):
    def test_red_counts_red_only(self):
        spec = S.nav_group_spec("System", ["/apps", "/indexers", "/system/tasks"],
                                {"/apps": (4, "bad"), "/indexers": (1, "warn"), "/system/tasks": (7, "bad")})
        self.assertEqual((spec["n"], spec["c"]), (11, "bad"))
        self.assertTrue(spec["w"].endswith(". Also: 1 indexer to look at"), spec["w"])

    def test_amber_only(self):
        spec = S.nav_group_spec("System", ["/apps", "/indexers"], {"/apps": (2, "warn"), "/indexers": (1, "warn")})
        self.assertEqual((spec["n"], spec["c"]), (3, "warn"))
        self.assertNotIn("Also", spec["w"])


if __name__ == "__main__":
    unittest.main()
