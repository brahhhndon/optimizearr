"""Round 2, batch C: To fix's counts are one number (a library filter's "of N", the lead, the chips), a Hide in place
writes every count the page shows, the focus goes on after a mouse press, a pre-1.1.2 config stamp never says
"settings changed", the upgrade search names every hold once, a bulk press comes back to its section, Status' Problems
says how old its checks are and Tasks has an Overdue chip. Offline; the demo's made-up libraries and made-up rows."""
import datetime, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get, text  # noqa: E402

ROOT = os.path.dirname(HERE)
PAGES = {}


def src_of(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def js(name):
    with open(os.path.join(ROOT, "ui", "js", "lib", name), encoding="utf-8") as fh:
        return fh.read()


def broken_pages():
    if not PAGES:
        with big_demo(state=None, unraid=False, big=False, broken=True) as d:
            for p in ("/fix", "/fix?lib=radarr"):
                PAGES[p] = get(d.port, p)[1]
            PAGES["counts"] = d.svc.fix_answer_counts("loops", "radarr")
    return PAGES


def tab_n(h, tab, of=False):
    m = re.search(r"<a [^>]*href='/fix\?(?:lib=radarr&amp;)?tab=" + tab + r"'[^>]*>[^<]*<span class=sr> </span>"
                  r"<span class=c>([\d,]+)</span>(?:<span class=mut> of ([\d,]+)</span>)?", h)
    if not m:
        return None
    g = m.group(2 if of else 1)
    return int(g.replace(",", "")) if g else None


def chips(h):
    box = re.search(r"<div class=sidx.*?</div>", h, re.S)
    return [int(n.replace(",", "")) for n in re.findall(r"<b class=c>([\d,]+)</b>", box.group(0))] if box else []


def row(n, area="import", **kw):
    base = {"id": f"{area}:radarr:{n}", "area": area, "library": "radarr", "what": f"Made Up {n}", "fix": "",
            "detail": "", "ignored": False}
    base.update(kw)
    return base


class OneProblemsNumber(unittest.TestCase):
    """S05-01: on --broken with lib=radarr the tab's "of N" is the unfiltered Problems tab, and the lead, the tab and
    the chips are one number"""

    def test_of_total_is_the_unfiltered_tab(self):
        p = broken_pages()
        self.assertEqual(tab_n(p["/fix?lib=radarr"], "problems", of=True), tab_n(p["/fix"], "problems"))

    def test_lead_tab_and_chips_agree(self):
        h = broken_pages()["/fix?lib=radarr"]
        n = tab_n(h, "problems")
        self.assertEqual(sum(chips(h)), n)
        lead = re.search(r"<p class=pans><b>(\d+) things? need", h)
        self.assertIsNotNone(lead)
        self.assertEqual(int(lead.group(1)), n)

    def test_answer_counts_match_the_page(self):
        p = broken_pages()
        c = p["counts"]
        h = p["/fix?lib=radarr"]
        self.assertEqual(c["tabs"]["problems"], tab_n(h, "problems"))
        self.assertEqual(c["all"]["problems"], tab_n(h, "problems", of=True))
        self.assertEqual(c["lead"], f"{tab_n(h, 'problems')} things need you")


class AnswerCounts(unittest.TestCase):
    """S05-02, S02-R2-15, S11-09: a Hide in place gets every count the page shows back, as render_fix draws them"""

    def test_lead_and_of_totals(self):
        items = [row(1), row(2), row(3, library="sonarr", id="import:sonarr:3", what="Other 3")]
        c = S.fix_answer_counts(items, "import", lib="radarr")
        self.assertEqual(c["tabs"]["problems"], 2)
        self.assertEqual(c["all"], {"problems": 3, "suggestions": 0, "storage": 0})
        self.assertEqual(c["lead"], "2 things need you")
        self.assertEqual(c["bsall"], 2)
        h = S.render_fix(items, lib="radarr")
        self.assertIn("<span class=mut> of 3</span>", h)
        self.assertIn("<b>2 things need you</b>", h)
        self.assertIsNone(S.fix_answer_counts(items, "import")["all"])

    def test_nothing_left(self):
        c = S.fix_answer_counts([row(1, ignored=True)], "import")
        self.assertEqual(c["head"], "nothing left here")
        self.assertEqual(c["bsall"], 0)
        self.assertEqual(c["lead"], "")

    def test_suggestions_lead_text(self):
        items = [row(i, area="newgroups") for i in range(3)]
        c = S.fix_answer_counts(items, "newgroups")
        self.assertTrue(c["lead"].startswith("3 suggestions, none of them urgent"), c["lead"])
        self.assertIn("<span class=fxln><b>3 suggestions</b>", S.render_fix(items, tab="suggestions"))

    def test_hidden_group_id_alone(self):
        # a group id hidden without its members (a Hide saved before members were stored): its members leave with
        # it, as a fresh render_fix shows no section for them
        grp = row("g", members=["import:radarr:1", "import:radarr:2"], ignored=True, id="import:radarr:g")
        items = [grp, row(1, grouped="import:radarr:g", info=True), row(2, grouped="import:radarr:g", info=True)]
        c = S.fix_answer_counts(items, "import")
        self.assertEqual(c["head"], "nothing left here")
        self.assertNotIn("id='import'><h2>", S.render_fix(items, area="import"))    # a reload shows no rows
        # before: the members counted as notes ("0 to do, 2 notes") where a reload shows no rows
        self.assertNotIn("note", c["head"])

    def test_page_writes_them_as_text(self):
        src = js("dialog-inplace.mjs")
        body = src[src.index("function writeCounts(raw)"):]
        body = body[:body.index("\n}\n")]
        self.assertNotIn("innerHTML", body)
        for k in ("c.lead", "c.all", "c.bsall", "a.hidden = true"):
            self.assertIn(k, body)
        self.assertIn('writeTabs(c.all, "span.c + span.mut", " of ")', body)


class FocusAtPress(unittest.TestCase):
    """S05-03: whether the focus goes on is read at the press, before quick-forms disables the button"""

    def test_read_before_send(self):
        src = js("dialog-inplace.mjs")
        self.assertIn("focusAtPress(form, submitter)", src)
        # read as send()'s own argument: evaluated at the press, before send() awaits anything
        self.assertIn("void send(form, route, fieldsOf(form, submitter), submitter, sent, focusAtPress(form, submitter))",
                      src)
        fn = src[src.index("function focusAtPress("):]
        fn = fn[:fn.index("\n}\n")]
        self.assertIn("row.contains(submitter)", fn)     # a mouse press on the row's own button counts
        snd = src[src.index("async function send("):]
        snd = snd[:snd.index("\n}\n")]
        self.assertNotIn("document.activeElement", snd)  # never read after the await


class VerifyUnknown(unittest.TestCase):
    """S05-05: a stamp from before 1.1.2 ("unknown") never says "settings changed\""""

    def test_tasks_words(self):
        h = S.verify_changed_html("verify", {"rc": 0, "config_changed": ["unknown"]})
        self.assertNotIn("settings changed", h)
        self.assertIn("an update, the rank data or your settings", h)
        self.assertNotIn("settings changed", S.verify_changed_pill({"config_changed": ["unknown"]}))
        self.assertIn("the settings changed", S.verify_changed_html("verify", {"rc": 0, "config_changed": ["config"]}))

    def test_status_tile(self):
        st = {"jobs": {"verify": {"rc": 0, "last": "2026-12-21T03:30:00"}}, "verify_stale": ["unknown"],
              "verify_at": "2026-12-21T03:30:00", "now": "2026-12-21T10:00:00"}
        self.assertNotIn("settings changed", S.VERIFY_UNKNOWN_WORDS)
        src = src_of("service_parts", "07_help_tasks.py")
        self.assertIn('"something changed since it passed" if not vparts or set(vparts) <= {"unknown"}', src)
        del st


class SweepHolds(unittest.TestCase):
    """S05-04, S10-19: a held search names every hold, the stale config check first and a check that isn't set up
    too; its Now card says when it goes on and the searches of the last 24 h; Stop is not the main button"""

    def st(self, **kw):
        sw = {"enabled": True, "state": "waiting", "reason": "mover: something is running", "targets": 1199,
              "done": 729, "remaining": 470}
        st = {"sweep": sw, "verify_stale": ["config"], "now": "2026-12-21T10:00:00",
              "guards": [{"guard": "parity", "state": "wait", "detail": "cannot read parity state (no path set): "
                                                                         "connection.mdstat is not set"}],
              "jobs": {"verify": {"rc": 0, "enabled": True, "next": "2026-12-22T03:30:00"}}}
        st.update(kw)
        return st

    def test_stale_config_said_first(self):
        sn = S.sweep_now(self.st())
        self.assertTrue(sn["held"])
        self.assertTrue(sn["check_config"])
        self.assertTrue(sn["reasons"][0].startswith("Held until the config check passes"), sn["reasons"])
        self.assertIn("the parity check isn't set up", " ".join(sn["reasons"]))

    def test_blocked_names_an_unset_check(self):
        st = self.st(verify_stale=[])
        st["sweep"] = dict(st["sweep"], blocked="verify failed (VERIFY FAILED: radarr drift)")
        sn = S.sweep_now(st)
        self.assertIn("the parity check isn't set up", " ".join(sn["reasons"]))

    def test_now_card(self):
        h = S.render_sweep_block(self.st(), cap=200)
        t = re.sub(r"<[^>]+>", "", h)
        self.assertIn("Next: after the config check passes", t)
        self.assertIn("searches in the last 24 h", t)
        self.assertIn(" of 200 ", t)
        self.assertIn("729 of 1,199", t)
        self.assertIn("<summary>What Stop does</summary>", h)
        self.assertIn("<button class=small title='A pause", h)

    def test_status_says_it_once(self):
        gaps = [{"guard": "mover", "state": "wait", "detail": "cannot check the mover (no path set)"}]
        h = S.guard_gaps_card(gaps, first="<p>Held: the reasons.</p>")
        self.assertIn("id=swnow", h)
        self.assertIn("<p>Held: the reasons.</p>", h)
        self.assertNotIn("id=swnow", S.guard_gaps_card(gaps))
        # R4-7: another reason comes first: the title doesn't name the second one only
        self.assertIn("waiting for the mover check</h2>", h)
        h = S.guard_gaps_card(gaps, first="<p>Held until x. It is also waiting on: the mover check isn't set up.</p>")
        self.assertIn("<h2>The upgrade search is waiting</h2>", h)


class SearchPage(unittest.TestCase):
    """S01-3, S05-11, S02-R2-11: /search folds its statistic sections, has jump chips, and #sweep is the lead"""

    def test_folds_and_chips(self):
        rep = {"at": "2026-12-21T05:45:00", "lanes": {"upgrade": {"today": 4, "per_day": 10}},
               "caps": {"per_day": 100, "last_24h": 40}, "give_up": [], "snoozed": [],
               "near_miss_reasons": [["too small", 3]]}
        st = {"sweep": {"enabled": True, "state": "running"}, "now": "2026-12-21T10:00:00", "guards": [], "jobs": {}}
        h = S.render_search(rep, st=st)
        self.assertIn("class=sidx", h)
        for sid in ("lanes", "caps", "gave-up", "skipped", "rejected"):
            self.assertRegex(h, r"<section (?:class=fold id=" + sid + "|id=" + sid + " class=fold)><details>")
        self.assertNotIn("<details open><summary><h2>What it searches", h)
        self.assertEqual(len(re.findall(r"id=sweep[ >]", h)), 1)
        self.assertIn("<p class=pans id=sweep>", h)
        self.assertIn("id=sweep-now>", h)


class BulkComesBack(unittest.TestCase):
    """S02-R2-07, S05-14: a bulk press comes back to its section, open; a tab's Hide keeps its order"""

    def test_bulk_at(self):
        self.assertEqual(S.fix_bulk_at("/fix?tab=problems", ["loops:radarr:1"]), "/fix?tab=problems&at=loops")
        self.assertEqual(S.fix_bulk_at("/fix?area=loops", ["loops:radarr:1"]), "/fix?area=loops")
        self.assertEqual(S.fix_bulk_at("/fix?tab=storage", ["loops:radarr:1"]), "/fix?tab=storage")
        self.assertEqual(S.fix_bulk_at("/fix?tab=problems", ["bogus\r\n:1"]), "/fix?tab=problems")
        src = src_of("service_parts", "20_handler.py")
        self.assertIn("svc.act_start(job_f, fix_bulk_at(back, ids), fn)", src)

    def test_hide_keeps_the_tab_sort(self):
        items = [row(1), row(2)]
        h = S.render_fix(items, tab="problems", sort="what")
        self.assertIn("sort=what&amp;row=r-fix-", h)
        self.assertEqual(S.hide_back("/fix?tab=storage&sort=saving"), "/fix?tab=storage&sort=saving")


class OneFilterLine(unittest.TestCase):
    """S05-13: a remembered library pick is one line with one way out"""

    def test_one_line(self):
        items = [row(1), row(2), row(3, library="sonarr", id="import:sonarr:3", what="Other 3")]
        h = S.render_fix(items, lib="radarr", lib_remembered=True)
        self.assertEqual(h.count(">Show every library</a>"), 1)
        self.assertIn("(your last pick). Each tab says how many of all the rows it shows.", h)
        self.assertNotIn("fxfilt", h)
        self.assertIn("fxfilt", S.render_fix(items, lib="radarr"))


class OverdueAndAges(unittest.TestCase):
    """S05-16, S10-08: Status' Problems says how old its checks are; a job past twice its schedule is Overdue"""

    def test_job_overdue(self):
        j = {"enabled": True, "last": "2026-12-05T04:00:00", "every_h": 24.0}
        self.assertTrue(S.job_overdue("audit", j, "2026-12-21T10:00:00"))
        self.assertFalse(S.job_overdue("audit", dict(j, last="2026-12-20T04:00:00"), "2026-12-21T10:00:00"))
        self.assertFalse(S.job_overdue("audit", dict(j, running=True), "2026-12-21T10:00:00"))
        self.assertFalse(S.job_overdue("audit", dict(j, every_h=None), "2026-12-21T10:00:00"))
        self.assertEqual(S.job_every_hours({"at": "04:00"}), 24.0)
        self.assertEqual(S.job_every_hours({"at": "06:00", "weekday": "sun"}), 168.0)
        self.assertEqual(S.job_every_hours({"every_hours": 6}), 6.0)

    def test_problems_header(self):
        st = {"now": "2026-12-21T10:00:00",
              "jobs": {"audit": {"enabled": True, "last": "2026-12-05T04:00:00", "every_h": 24.0}}}
        w = S.problems_age_words(st)
        self.assertNotIn("wrong now", w)
        self.assertIn("things to fix · from checks up to", w)
        self.assertIn("show=missed", w)
        self.assertTrue(S.TASKS_SHOW_RX.match("missed"))
        self.assertTrue(S.TASKS_SHOW_RX.match("overdue"))

    def test_summary_agrees_with_status(self):
        src = src_of("service_parts", "02_service.py")
        self.assertIn('or str(k)[len("job failed: "):] in failing', src)


class BarWords(unittest.TestCase):
    """S05-09, S05-10, S02-R2-13: the bar's count says no bar-wide cap; its height is the page's scroll room"""

    def test_no_cap_in_the_count(self):
        src = js("quick-bulk.mjs")
        self.assertNotIn("cap ${cap}", src)
        self.assertIn('"--oa-bmh"', src)
        self.assertIn("function clearOfBar(form, box)", src)
        with open(os.path.join(ROOT, "ui", "css", "53-r2-c.css"), encoding="utf-8") as fh:
            css = fh.read()
        self.assertIn("var(--oa-bmh,96px)", css)
        self.assertIn("(min-width:47.5625em) and (max-width:64em)", css)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b(?!-)")   # colors only through tokens

    def test_part_of_a_section(self):
        self.assertIn(">Select all 4 on this page</a>",
                      S.hide_form("/fix", "/fix?area=x#x", False, area="x", n=4, part=True))


class LiveTasks(unittest.TestCase):
    """S02-R2-16: Run now's row says queued at once, from the pulse (text only)"""

    def test_mark_rows(self):
        src = js("live-tasks.mjs")
        fn = src[src.index("export function markRows("):]
        fn = fn[:fn.index("\n}\n")]
        self.assertNotIn("innerHTML", fn)
        self.assertIn("setText(pill, word)", fn)
        self.assertIn('route === "/jobs/run"', js("dialog-inplace.mjs"))


if __name__ == "__main__":
    unittest.main()
