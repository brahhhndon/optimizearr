"""1.1.3, the live review's look fixes: a new setup's jobs wait for the wizard and step 3 fills in the preset that is
ticked (B3), the green button follows the plan (B5), Status has one of them (B1), a new group's hint is under its name
(B4), a long library name keeps to its column (A9), the menu's green (B7), Tasks' heading and Storage's table (B9).
Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import copy
import datetime
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_setup_wizard as W  # noqa: E402
import test_ux16_report_settings as UX  # noqa: E402
from _csscheck import css_winner  # noqa: E402
from test_layout_responsive import CHOICES, changes_cs  # noqa: E402
from test_wizard_presets import seeded  # noqa: E402

KEYS = {"RADARR_API_KEY": "k", "SONARR_API_KEY": "k", "SONARR_ANIME_API_KEY": "k"}


def css(name):
    with open(os.path.join(ROOT, "ui", "css", name), encoding="utf-8") as f:
        return f.read()


def pris(h):
    """the page's green buttons: every button or link with the pri class (the page head's own aside)"""
    return re.findall(r"<(?:button|a)\b[^>]*class=(?:'[^']*\bpri\b[^']*'|pri\b)[^>]*>", h)


class JobsWait(W.Page):
    """B3: before the wizard is saved a job that needs a key waits: it never runs, fails or counts"""

    def new(self, cfg=None):
        self.start(cfg or seeded(), password=False)
        self.svc.wizard_store({"draft": dict(S.wizard_draft_from_config(self.svc.cfg), started=True)})
        self.svc.svc["jobs"].setdefault("fleet", {}).update(enabled=True, at="03:00")
        for k in list(os.environ):
            if k.endswith("_API_KEY"):
                p = mock.patch.dict(os.environ)
                p.start()
                self.addCleanup(p.stop)
                del os.environ[k]

    def due(self):
        self.svc.queue[:] = []
        now = self.svc.clock()
        for n in S.JOB_ORDER:
            if self.svc.job_spec(n).get("enabled"):
                self.svc.next[n] = now - datetime.timedelta(minutes=1)
        ran = []
        with mock.patch.object(self.svc, "run_job", lambda n, **k: ran.append(n)), \
                mock.patch.object(self.svc, "_maybe_reload", lambda *a: None):
            self.svc.tick()
        return set(self.svc.queue) | set(ran)

    def test_no_key_waits(self):
        self.new()
        self.assertTrue(self.svc.jobs_wait_setup())
        self.assertFalse(self.due() - S.WAITS_SETUP_FREE)
        self.assertIsNotNone(self.svc.next["fleet"])                   # still planned, not dropped
        with self.assertRaisesRegex(ValueError, "waits for setup"):
            self.svc.run_now("fleet")

    def test_a_failure_from_before_counts_nowhere(self):
        self.new()
        self.svc.jobs["fleet"] = {"rc": 2, "last": "2026-12-22T10:00:00", "summary": "STOP: no key for radarr"}
        j = self.svc.status()["jobs"]["fleet"]
        self.assertTrue(j["waits_setup"])
        self.assertIsNone(j["rc"])
        self.assertEqual(S.job_pill("fleet", j)[0], "presetup")
        self.assertIn("waits for setup", S.job_pill("fleet", j)[1])
        self.assertIn("p-mut", S.job_pill("fleet", j)[1])
        h = self.req("GET", "/system/tasks", self.h)[1].decode()
        self.assertIn("waits for setup", h)
        self.assertNotIn("no key for radarr", h)
        self.assertNotIn("every job that is on worked", h)

    def test_radarr_only_waits_and_starts_after_the_save(self):
        cfg = seeded()
        for n in list(cfg["instances"]):
            if n != "radarr":
                del cfg["instances"][n]
        self.new(cfg)
        self.assertTrue(self.svc.jobs_wait_setup())
        with mock.patch.dict(os.environ, {"RADARR_API_KEY": "k"}):
            self.assertTrue(self.svc.jobs_wait_setup())                # the wizard is under way: its address isn't in
            saved = copy.deepcopy(cfg)
            saved.pop("_seeded_by")                                    # what the wizard's Save does
            self.svc.cfg = saved
            self.assertFalse(self.svc.jobs_wait_setup())
            self.assertIn("fleet", self.due())

    def test_a_setup_that_was_read_before_goes_on(self):
        self.new()
        with mock.patch.dict(os.environ, KEYS):
            cfg = self.svc.cfg
            for i in cfg["instances"].values():
                os.environ[i["api_key_env"]] = "k"
            self.svc.jobs["fleet"] = {"rc": 0}
            self.assertFalse(self.svc.jobs_wait_setup())


class PresetOnNext(W.Page):
    """B3: step 3's Next fills in the ticked preset, says so as its own button does, and picks no library"""
    FORM = {"step": "3", "go": "next", "preset": "small", "files": "small", "originals": "no", "llshown": "1",
            "lossless": "on"}

    def test_next_with_no_library_picked_says_so_once(self):
        cfg = seeded()
        for i in cfg["instances"].values():
            i["mode"] = "protect"
        self.start(cfg)
        c, _, h = self.post(self.FORM)
        self.assertEqual(c, 303)
        self.assertTrue(h["Location"].startswith("/wizard?step=3&msg="), h["Location"])
        body = S.html.unescape(self.req("GET", h["Location"], self.h)[1].decode())
        self.assertIn("Filled in from Best encoders, still small", re.sub(r"<[^>]+>", "", body))
        self.assertIn(S.WIZ_STILL_READ_ONLY, body)
        d = self.state()["draft"]
        self.assertEqual((d["preset"], d["files"]), ("small", "small"))
        self.assertFalse(S.wiz_libs_picked(d, self.svc.cfg))           # nothing turned on
        c, _, h = self.post(self.FORM)                                 # all Read only on purpose: goes on
        self.assertTrue(h["Location"].startswith("/wizard?step=4"), h["Location"])
        c, _, h = self.post(dict(self.FORM, step="4", go="back"))
        self.assertTrue(h["Location"].startswith("/wizard?step=3"), h["Location"])
        self.assertEqual(self.state()["draft"]["preset"], "small")

    def test_next_with_a_library_picked_goes_on_filled_in(self):
        self.start(seeded())
        c, _, h = self.post(dict(self.FORM, **{"mode~radarr": "tiered"}))
        self.assertTrue(h["Location"].startswith("/wizard?step=4&msg="), h["Location"])
        d = self.state()["draft"]
        self.assertEqual((d["preset"], d["libs"]["radarr"]["mode"]), ("small", "tiered"))
        self.assertTrue((self.svc.cfg or {}).get("_seeded_by"))        # only the draft: Review's Save still asks

    def test_a_changed_answer_is_kept(self):
        self.start(seeded())
        self.post(dict(self.FORM, files="keep", **{"mode~radarr": "tiered"}))
        d = self.state()["draft"]
        self.assertEqual(d["files"], "keep")
        self.assertNotEqual(d.get("preset"), "small")


EDITS = [{"kind": "move", "group": "CleanTree", "tier": "t1"}]
PL = {"at": "2026-12-10T10:00:00", "rc": 0, "edits": EDITS}
PD = {"libraries": [{"instance": "radarr", "changes": 3, "summary": {}}]}


class GreenFollowsThePlan(unittest.TestCase):
    """B5: staged, planning, waiting for Apply, applying, applied, out of date"""
    AP = {"at": "2026-12-10T10:05:00", "plan": PL["at"], "rc": 0, "verify_rc": 0}

    def step(self, **kw):
        return S.changes_plan_state(changes_cs(**kw))["step"]

    def test_each_state(self):
        ready = dict(edits=EDITS, plan=PL, plan_details=PD, apply_command="arrtool apply p")
        self.assertEqual(self.step(edits=EDITS), "plan")
        self.assertEqual(self.step(edits=EDITS, plan=dict(PL, running=True)), "planning")
        self.assertEqual(self.step(**ready), "apply")
        self.assertEqual(self.step(**dict(ready, apply={"running": True})), "applying")
        self.assertEqual(self.step(**dict(ready, edits=[], apply=self.AP)), "")
        old = dict(ready, plan=dict(PL, stale=True))
        self.assertEqual(self.step(**dict(old, edits=EDITS + [dict(EDITS[0], group="OtherTree")])), "plan")
        self.assertEqual(self.step(**dict(old, edits=[dict(EDITS[0], group="OtherTree")], apply=self.AP)), "plan")

    def test_nothing_green_right_after_an_apply(self):
        for edits in (EDITS, [{"kind": "fmtkeep", "instance": "radarr", "name": "Mine", "keep": True}]):
            cs = changes_cs(plan=dict(PL, edits=edits), plan_details=PD, apply=self.AP, apply_command="arrtool apply p")
            h = S.render_changes(cs, CHOICES)
            self.assertEqual([x for x in pris(h) if "<button" in x], [], edits)
            self.assertNotIn("Plan is out of date", h)

    def test_the_ladders_box(self):
        def box(step, n=0):
            return S.staged_run_plan_html(state={"step": step, "n": n})
        self.assertIn("Run plan", box("plan"))
        self.assertIn("Planning…", box("planning"))
        self.assertNotIn("<button", box("planning") + box("applying") + box("apply", 3))
        # PIC-17 (1.1.5): the plan's count is of changes in the apps, said apart from the staged ones
        self.assertIn("<a class='btn pri' href='/changes'>Review and Apply →</a> <span class=mut>3 changes in the apps</span>",
                      box("apply", 3))


class OneGreenOnStatus(W.Page):
    """B1: the first next step is Status' one green button, and says an update's new formats"""

    def st(self, stage=False, **kw):
        self.start(W.local(), password=False)
        if stage:
            self.svc.stage({"kind": "decision", "key": "require_x264_text", "enabled": "on"})
        return dict(self.svc.status(), setup_hidden=True, after_update=None, **kw)

    def render(self, st):
        return S.render(st, self.svc.libs())

    def test_staged_with_an_update(self):
        st = self.st(stage=True)
        st["after_update"] = {"version": "9.9.9<", "plan": True, "old": 2}
        h = self.render(st)
        self.assertIn("<b>Plan and apply</b> the 1 staged change and 9.9.9&lt;'s changes.", h)
        self.assertNotIn("Run plan and Apply so the updated formats", h)
        self.assertIn("Run new and out of date checks (2)", h)          # the card stays for its checks
        self.assertEqual(len(pris(h)), 1, pris(h))
        self.assertIn("/changes#plan", pris(h)[0])
        st["after_update"] = {"version": "9.9.9", "plan": True, "old": 0}
        self.assertNotIn("Updated to", self.render(st))                 # nothing else to do: no card

    def test_an_update_alone(self):
        st = self.st()
        st["after_update"] = {"version": "9.9.9", "plan": True, "old": 2}
        h = self.render(st)
        self.assertEqual(len(pris(h)), 1, pris(h))
        self.assertIn("<a class='btn pri nw' href='/changes'>Changes to apply →</a>", h)
        self.assertIn("Run plan and Apply so the updated formats reach", h)      # 1.1.6 (S3-5): not "new": most change

    def test_a_plan_waiting(self):
        h = self.render(self.st(plan_waiting=4))
        self.assertEqual(len(pris(h)), 1, pris(h))
        self.assertIn("/changes#plan", pris(h)[0])

    def test_setups_step_takes_the_green(self):
        st = self.st(stage=True)
        with mock.patch.dict(S.__dict__, {"setup_next_line": lambda st: "<p class=nextstep><b>Next step:</b> "
                                                                        "<a href='/setup'>Set a password →</a></p>"}):
            st["setup_hidden"] = False
            h = S.needs_you_html(st)
        self.assertEqual(pris(h), [])                                   # its link is the green one (CSS)
        self.assertIn("<li class=th>After that</li>", h)                # never two "Next step" labels
        self.assertIn("section.needs.hero p.nextstep>b+a{", css("86-fix113-look.css"))


class OldListsFold(unittest.TestCase):
    """right after an update nearly every list is from before it: one line, after the next step, never a wall of rows"""
    ROW = "<li class='old'>row<button>Check again</button></li>"

    def test_two_stay_rows(self):
        h = "".join(S.old_lists_html([self.ROW] * 2))
        self.assertNotIn("<details", h)
        self.assertEqual(h.count("Check again"), 2)
        self.assertEqual(S.old_lists_html([]), [])

    def test_more_fold_and_keep_their_buttons(self):
        h = "".join(S.old_lists_html([self.ROW] * 14))
        self.assertIn("<summary>14 lists from the older version", h)
        self.assertEqual(h.count("Check again"), 14)

    def test_its_line_is_centered(self):
        # a min-height taller than the text left the words at the top of the box: even padding instead
        self.assertNotRegex(css("86-fix113-look.css"), r"oldfold>details>summary\{[^}]*min-height")

    def test_the_next_step_comes_first(self):
        jobs = {n: {"rc": 0, "old": True, "summary": "x", "enabled": True, "run_now": True}
                for n in ("import-check", "audit", "upgrade-report", "hdr-audit", "group-audit")}
        st = {"jobs": jobs, "pending_changes": 1,
              "to_fix": {"import": 5, "misscored": 5, "loops": 18, "hdr": 3, "norms": 4}}
        old = S.status_lists(st)[3]["old"]
        self.assertGreater(len(old), S.OLD_ROWS_SHOWN)
        h = S.needs_you_html(st)
        self.assertIn("oldfold", h)
        self.assertLess(h.index("<b>Plan and apply</b>"), h.index("oldfold"))

    def test_the_update_note_folds_a_long_list(self):
        au = {"version": "1.1.3", "old": 9, "old_jobs": [[n, "update"] for n in S.JOB_ORDER[:9]]}
        self.assertIn("<details><summary>The 9 checks ", S.after_update_html(au))
        au = {"version": "1.1.3", "old": 2, "old_jobs": [[n, "update"] for n in S.JOB_ORDER[:2]]}
        self.assertNotIn("<details>", S.after_update_html(au))


class HintUnderTheName(unittest.TestCase):
    """B4"""

    def test_hint_is_in_the_item_cell(self):
        r = UX.frow("newgroups", stage={"action": "/changes/move", "fields": {"group": "Kxz"}, "pick": ["t1"],
                                        "hint": "Suggested rank: not enough <to> suggest", "whatif": "/what-if?group=Kxz"})
        self.assertNotIn("stagehint", S.fix_actions(r))
        h = S.render_fix([r], area="newgroups")
        item, acts = re.search(r"<tr id='r-fix-newgroups.*?</td>(<td.*?</td>)<td[^>]* class='act fx'>(.*?)</td>", h,
                               re.S).groups()
        self.assertIn("not enough &lt;to&gt; suggest", item)
        self.assertIn("Open What if →", item)
        self.assertNotIn("Suggested rank", acts)

    def test_joined_lists_touch(self):
        self.assertIn("div.sidx~section.fold:has(>details:not([open])){display:flow-root}", css("86-fix113-look.css"))


class Styles(unittest.TestCase):
    def test_a_long_library_name_wraps_in_its_column(self):             # A9
        self.assertIn("table.applytab td:first-child :is(b,a,div,span:not(.pill)){white-space:normal;",
                      css("86-fix113-look.css"))
        widths = dict(re.findall(r"table\.applytab col\.(c-\w+)\{width:([\d.]+)%\}", css("33-review5-layout.css")))
        self.assertGreaterEqual(float(widths["c-lib"]), 22)
        with open(os.path.join(ROOT, "docs", "screenshots", "make.py"), encoding="utf-8") as f:
            names = re.search(r"BIG_NEW = \{(.*?)\}", f.read(), re.S).group(1)
        self.assertTrue(any(len(n) >= 26 for n in re.findall(r'"([\w-]+)": \("\w+", "tiered"', names)))

    def test_the_menus_green_is_the_menus(self):                        # B7
        c = css("66-nav-bar.css")
        self.assertNotIn("{color:var(--accent)", c)
        self.assertEqual(c.count("{color:var(--sideacc)"), 3)

    def test_a_narrow_bar_with_nothing_ticked(self):                    # B7
        c = css("86-fix113-look.css")
        self.assertIn("form.bulk.stick.bmbar>:not(span.bmx)", c)
        self.assertIn(">span.bmx>:not(span.bsall,button.whole){display:none!important}", c)
        self.assertIn("(hover:none) and (pointer:coarse){form.bulk span.qk-hint{display:none!important}}", c)

    def test_run_checks_now_has_no_band(self):                          # B9
        a, b = "section.runall:not(.dlg):not(.empty)>h2:first-child", "section:not(.dlg):not(.empty)>h2:first-child"
        for prop in ("background", "border", "margin", "padding"):
            self.assertIn(css_winner(a, b, prop), (a, None), prop)
        self.assertIn(a + "{margin:0;padding:0;border:0;background:none}", css("86-fix113-look.css"))


class SpaceHogs(unittest.TestCase):
    """B9: Per page is with the pages, so the filter's button stays on its row; the heading is one word"""

    def page(self, n, q=None):
        f = [{"lib": "radarr", "app": "radarr", "item": i, "file": i, "title": f"Film {i}", "size": 5e9 + i, "hours": 2.0,
              "gbh": 2.5, "codec": "x264", "quality": "Bluray-1080p", "path": f"/m/Film {i}.mkv"} for i in range(n)]
        return S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": f},
                                "libs": {"radarr": {"app": "radarr", "mode": "tiered"}}, "ov": {}}, q or {})

    def test_per_page_links(self):
        h = self.page(60, {"per": "50", "sort": "score", "dir": "asc", "q": "film"})
        form = re.search(r"<form method=get action='/storage'.*?</form>", h, re.S).group(0)
        self.assertNotIn("<select name=per", form)
        self.assertIn("<input type=hidden name=per value='50'>", form)  # Filter keeps the pick
        line = re.search(r"<p class='mut perpg'>.*?</p>", h).group(0)
        self.assertIn("<b aria-current=true>50</b>", line)
        self.assertRegex(line, r"<a href='/storage\?[^']*per=100[^']*sort=score[^']*'>100</a>")
        self.assertIn("q=film", line)
        self.assertNotIn("perpg", self.page(3))
        self.assertNotIn(">Hours</a></th>", h)                          # 1.3.0: the CSV and File details have it
        self.assertNotIn("sort=hours", h)
        self.assertIn(("hours", "hours"), S.HOG_EXPORT_COLS)
        head, row = re.findall(r"<tr.*?</tr>", h[h.index("<table class=hogs"):], re.S)[:2]
        self.assertEqual(len(re.findall("<th", head)), len(re.findall("<td", row)))
        self.assertNotIn("un time (h)", h)


if __name__ == "__main__":
    unittest.main()
