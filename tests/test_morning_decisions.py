"""The owner's morning answers of 2026-12-19 (1.1.0): Setup's Apply is the main button, the header says "held",
To fix's badge reads "+N more", queue cleaning's safety stop is amber, About reads the state folder's free space and
whether it can be written, and a sidebar section's red number counts red badges only. (Scored copies, item 5, are in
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

    def test_css_phone_dot_and_word(self):
        self.assertIn("39-morning.css", S.css_files())
        self.assertIn("header.top a.pill.heldpill .hpw{display:none}", S.CSS)
        self.assertIn("@media (min-width:1024px){header.top a.pill.heldpill{display:none}}", S.CSS)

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


class AboutStateFolder(unittest.TestCase):
    def test_free_space_and_writable(self):
        with tempfile.TemporaryDirectory() as d:
            h = S.state_dir_health(d)
            self.assertIsInstance(h["free"], int)
            self.assertIs(h["writable"], True)
            page = S.render_about({}, {"state": d, "state_health": h})
            self.assertIn(f"<tr><th>State folder</th><td>{d} <span class=sfh>· ", page)
            self.assertIn(" free · <span class=ok>can be written</span></span>", page)

    def test_failures_read_unknown(self):
        with mock.patch("shutil.disk_usage", side_effect=OSError("nope")), mock.patch("os.path.isdir", return_value=True), \
                mock.patch("os.access", side_effect=OSError("nope")):
            h = S.state_dir_health("/x")
        self.assertEqual(h, {"free": None, "writable": None})
        self.assertIn("free space unknown · <span class=mut>writable: unknown</span>", S.state_health_html(h))
        self.assertIn("<span class=warn>can't be written</span>", S.state_health_html({"free": 5e9, "writable": False}))
        self.assertEqual(S.state_dir_health(""), {"free": None, "writable": None})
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
