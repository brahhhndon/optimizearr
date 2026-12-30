"""1.2.12, five things seen on the page: Changes' notice fills its box; a waiting Run plan shows a time, not the code of
its label; the words of Status' red rows sit in the middle; the counts under Tasks and the folds at the end of its list
stand out. Offline, made-up data. Run: python3 -m unittest tests.test_notices_1212"""
import datetime, html.parser, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import S, big_demo, get, text  # noqa: E402
from _csscheck import _rules, css_winner, sentence  # noqa: E402
from test_demo_hermetic import ESCAPED_MARKUP, LINT_EXTRA, PAGES  # noqa: E402

NOW = datetime.datetime(2026, 12, 21, 12, 0, 0)
SINCE = "2026-12-21T11:58:00"


def declared(selector, prop, media=None):
    """what the served stylesheet sets for prop under exactly this selector (the last rule), or None"""
    got = [d[prop][0] for sels, d, _n in _rules(S.CSS, media) if selector in sels and prop in d]
    return got[-1] if got else None


class Attributes(html.parser.HTMLParser):
    """every attribute value of a page"""
    def __init__(self, page):
        super().__init__()
        self.values = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.values += [v for _k, v in attrs if v]


class TheAnswerFillsItsBox(unittest.TestCase):
    def test_a_sentence_is_not_balanced_like_a_heading(self):
        self.assertEqual(declared("h2", "text-wrap"), "balance")               # what broke it at 60% of a wide box
        self.assertEqual(declared("section.applysum h2.answer", "text-wrap"), "wrap")
        self.assertEqual(css_winner("section.applysum h2.answer", "h2", "text-wrap"), "section.applysum h2.answer")


class RunPlanIsWaiting(unittest.TestCase):
    def notice(self, **wait):
        return S.answer_html(S.plan_wait_words(wait), "run", at=wait.get("since"))

    def test_the_time_is_a_label_and_the_sentence_one_box(self):
        h = self.notice(ahead=0, running="Library audit", since=SINCE)
        self.assertIn("(it started <time title='2026-12-21 11:58'>", h)
        self.assertNotIn("&lt;", h)
        self.assertNotIn(chr(0), h)
        self.assertRegex(h, r"<h2 class='answer run'><span>Run plan is waiting: .*</span></h2>")     # a flex row

    def test_everything_else_is_still_escaped(self):
        h = self.notice(ahead=1, running="<b>x</b><time title='y'>z</time>", since=SINCE)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;&lt;time title=", h)
        self.assertEqual(h.count("<time"), 1)
        self.assertNotIn("<b>", h)
        # a time that can't be read is escaped too
        self.assertIn("(it started &lt;i&gt;)", self.notice(ahead=0, running="Audit", since="<i>"))

    def test_without_a_time_nothing_is_missing(self):
        for wait in ({"ahead": 2, "running": "Audit", "since": None}, {"ahead": 0, "running": None}, {"ahead": 2}):
            h = self.notice(**wait)
            self.assertNotIn("it started", h)
            self.assertNotIn(chr(0), h)


class Waiting(list):
    """a queue nothing is taken from: the demo's own worker would start the plan before the page is read"""
    def pop(self, *_a):
        return None


class NoPageShowsALabelsCode(unittest.TestCase):
    """every page while one job runs and Run plan and more jobs wait: no markup as text, none inside an attribute"""
    def test_pages(self):
        with big_demo() as demo:
            svc = demo.svc
            with svc.lock:
                svc.running, svc.running_at = "audit", datetime.datetime.now()
                svc.queue = Waiting(["fleet", "plan", "drift"])
            st, changes = get(demo.port, "/changes")
            self.assertEqual(st, 200)
            self.assertRegex(text(changes), r"Run plan is waiting: 1 check is ahead of it and Library audit is running now "
                                            r"\(it started just now ?\)")
            bad = []
            for page in dict.fromkeys([p for p in PAGES if p != "/tasks"] + LINT_EXTRA):
                st, body = get(demo.port, page)
                bad += [(page, st)] if st != 200 else []
                bad += [(page, w) for w in ESCAPED_MARKUP if w in body]
                bad += [(page, v[:80]) for v in Attributes(body).values if "<time" in v]
            self.assertEqual(bad, [])


class TheRedRows(unittest.TestCase):
    """the look itself was measured in a browser: 17.6 px over the capitals and 17.5 under them (it was 14.1 and 21.0)"""
    def test_short_words_sit_in_the_middle_of_the_row(self):
        wide = "(min-width:64em)"
        row = "ol.todo>li:has(>.tda>*)>.tdw"
        self.assertEqual(declared(row, "min-height", wide), "28px")            # as high as the row's button
        self.assertEqual(declared(row, "align-content", wide), "center")
        self.assertEqual(declared("ol.todo>li:is(.bad,.warn,.prob):not(.th,.old)>.tdw", "padding-top"), ".1em")


class TasksOnANarrowWindow(unittest.TestCase):
    """761 to 919 px: Next was 12% of the table, less than "turn on →" and its padding (72 + 16 px), so the link ran into
    Actions; on a touch screen Run now (92 + 16 px) ran out of Actions"""
    def test_next_and_actions_hold_what_is_in_them(self):
        self.assertEqual(declared("table.tasks:not(.toff) th:nth-child(5)", "width", "(min-width:47.5625em) and (max-width:57.4375em)"),
                         "92px")
        self.assertEqual(declared("table.tasks:not(.toff) th:nth-child(6)", "width",
                                  "(min-width:47.5625em) and (max-width:57.4375em) and (pointer:coarse)"), "112px")


JOBS = {"fleet": {"enabled": True, "last": SINCE, "rc": 1, "summary": "error: boom", "duration": 3},
        "audit": {"enabled": True, "last": SINCE, "rc": 0, "summary": "ok", "duration": 12, "running": True},
        "drift": {"enabled": True, "last": SINCE, "rc": 0, "summary": "ok", "queued": True},
        "verify": {"enabled": True, "last": SINCE, "rc": 0, "summary": "VERIFY PASSED", "duration": 9},
        "backup": {"enabled": False}}


class TheCountsUnderTasks(unittest.TestCase):
    def page(self, **q):
        return S.render_jobs(JOBS, NOW, log_links=True, view=S.tasks_view(q))

    def test_each_number_stands_out_with_its_state_in_words(self):
        h = self.page()
        self.assertIn("data-count-on='4'><b class=tcn>4</b> jobs on</p>", h)
        for tone, n, word in (("bad", 1, "failing"), ("run", 1, "running"), ("run", 1, "queued"), ("ok", 1, "OK")):
            self.assertIn(f"<li><b class='tcn t-{tone}'>{n}</b> <span><b>{word}</b>", h)
            self.assertRegex(S.CSS, rf"b\.tcn\.t-{tone}\{{color:var\(--\w+\)\}}")
        self.assertIn(f"<b>failing</b>: {S.job_label('fleet')[0]}. <a href='/system/tasks?show=failed'>Show it</a>", h)

    def test_the_color_of_every_state(self):
        colors = {"failed": "bad", "running": "run", "queued": "run", "setup": "warn", "findings": "warn", "held": "warn",
                  "ok": "ok", "old": "warn"}                                       # the others have none
        for kind in [x[0] for x in S.TASKS_TALLY] + ["old"]:
            tone = f" t-{colors[kind]}" if kind in colors else ""
            self.assertIn(f"<b class='tcn{tone}'>3</b>", S.tally_line_html(kind, 3, "word"), kind)

    def test_the_ok_number_is_green_only_when_every_one_of_them_is(self):
        for summary, tone in (("VERIFY PASSED", " t-ok"), ("VERIFY PASSED (empty, not searched yet: sonarr-kids)", "")):
            j = {"enabled": True, "last": SINCE, "rc": 0, "summary": summary}
            kind, pill = S.job_pill("verify", j)
            self.assertEqual((kind, "p-warn" in pill), ("ok", not tone), summary)
            self.assertIn(f"<b class='tcn{tone}'>1</b> <span><b>OK</b>", S.render_jobs({"verify": j}, NOW, log_links=True))
        # right after an update: it passed, and its row says in amber that Optimizearr changed since
        j = {"enabled": True, "last": SINCE, "rc": 0, "summary": "VERIFY PASSED", "config_changed": ["tool"]}
        h = S.render_jobs({"verify": j}, NOW, log_links=True)
        self.assertIn("p-find", h)
        self.assertIn("<b class='tcn'>1</b> <span><b>OK</b>", h)

    def test_out_of_date_is_a_count_of_its_own(self):
        """such a job can be in a line above too, so the line says what it counts from"""
        jobs = dict(JOBS, audit=dict(JOBS["audit"], running=False, ood="update"))
        h = sentence(S.render_jobs(jobs, NOW, log_links=True, old_n=1))
        self.assertIn(f"<p class='mut tood'>1 out of date, of the 4 jobs on: {S.job_label('audit')[0]}.</p>", h)
        self.assertIn("the lines can add up to more than the jobs on", h)

    def test_a_long_state_keeps_its_first_word_bold(self):
        on = [(0, 0, "audit", {}, "counted", ""), (0, 1, "fleet", {}, "counted", "")]
        line = S.tasks_tally_lines(on, {"counted": 2})[0]
        self.assertIn("<b class='tcn'>2</b> <span><b>done</b>, their results counted on another page: ", line)
        self.assertTrue(sentence(line).startswith("2 done, their results counted on another page: "))

    def test_they_are_not_links_like_the_filters_under_them(self):
        tally = re.search(r"<div class='sc jtally'>.*?</div>", self.page(), re.S).group(0)
        self.assertNotRegex(tally, r"class='?(?:pill|chip|qf)")
        self.assertNotRegex(tally, r"<a [^>]*>\s*<b class='?tcn")

    def test_the_folds_at_the_end_have_the_same_numbers_and_room_above(self):
        h = self.page()
        self.assertIn("<details class=trest id=tasks-rest><summary><b class=tcn>", h)
        self.assertRegex(h, r"</table><details class=trest [^>]*>")              # the rule below matches where it stands
        self.assertRegex(h, r"</table></details><details class=toffs><summary><b class=tcn>1</b> job off</summary>")
        self.assertEqual(sentence(S.jobs_off_html(22, 3)), "22 jobs off, 3 waiting for an app")
        for fold in ("details.trest", "details.toffs"):                         # the look every fold has
            self.assertTrue([1 for sels, d, _n in _rules(S.CSS) for x in sels if fold in x and "text-indent" in d], fold)
            self.assertTrue([1 for sels, d, _n in _rules(S.CSS) for x in sels if fold in x and x.endswith(":hover")], fold)
        first = "#jobs table.tasks+:is(details.trest,details.toffs)"
        self.assertEqual(declared(first, "margin-top"), "18px")
        self.assertEqual(declared(first, "border-top"), "1px solid var(--line)")
        self.assertEqual(declared("#jobs :is(details.trest,details.toffs)>summary", "padding-left", "(min-width:47.5625em)"), "27px")


if __name__ == "__main__":
    unittest.main()
