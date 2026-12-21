"""tools/numbers_table.py: the same count on every page that shows it. Run on the normal and the big demo, every
reading that differs from the first is either a documented exception (with its reason, and a check that the
difference is the designed one) or a disagreement, and the disagreements are exactly the ones still open below.

KNOWN_OPEN lists the disagreements found when the tool was written (2026-12-18), each with the review item that
fixes it. When a fix lands, its entry must go: the test then fails on the entry ("no longer disagrees"), which is the
signal to delete it. A new disagreement fails the test too. Also the readers' pure logic on small HTML snippets."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import numbers_table as NT  # noqa: E402
import service as S  # noqa: E402

# (demo, metric, where): why it is open. Delete an entry when its fix lands (the test says which)
KNOWN_OPEN = {
}


# the metrics the empty demo (nothing to fix) is read for: shown only there
EMPTY_METRICS = {"Run new and out of date checks"}


def setUpModule():
    global ROWS
    ROWS = {v: NT.table(NT.read_demo(v)) for v in NT.DEMOS}


class TestNumbersAgree(unittest.TestCase):
    def test_disagreements_are_the_known_open_ones(self):
        found = {(v, r["metric"], r["where"]) for v, rows in ROWS.items() for r in NT.disagreements(rows)}
        new = found - set(KNOWN_OPEN)
        fixed = set(KNOWN_OPEN) - found
        msg = "\n".join([f"NEW disagreement: {k}" for k in sorted(new)]
                        + [f"no longer disagrees (delete it from KNOWN_OPEN): {k}" for k in sorted(fixed)]
                        + ["", NT.render("normal", ROWS["normal"]), NT.render("big", ROWS["big"])])
        self.assertEqual(found, set(KNOWN_OPEN), msg)

    def test_every_metric_is_read_somewhere(self):
        # a marker a page change dropped reads "not shown" everywhere: the metric would then compare nothing
        for v, rows in ROWS.items():
            by = {}
            for r in rows:
                by.setdefault(r["metric"], []).append(r)
            if v == "empty":
                # review 8 (2): the empty demo is read for the counts only it shows (the empty To fix's button);
                # its lists are empty by design, so the other metrics show in fewer places there
                by = {m: rs for m, rs in by.items() if m in EMPTY_METRICS}
                self.assertEqual(set(by), EMPTY_METRICS)
            for m, rs in by.items():
                if m.startswith(("Staged changes", "Libraries Apply changes", "Profiles whose settings change")) and \
                        v == "big":
                    continue        # the big demo is just applied: nothing staged, nothing to apply
                # code review 2 (8): every reading, not two of them: one dropped marker among six is seen too
                read = [r for r in rs if r["status"] != "context"]
                shown = [r for r in read if r["status"] != "not shown"]
                self.assertGreaterEqual(len(shown), 2, f"{v}: {m} is read in fewer than two places: {rs}")
                self.assertEqual(len(shown), len(read), f"{v}: {m} is not shown in every place it is read: {rs}")

    def test_the_normal_demo_shows_every_reading(self):
        self.assertEqual([r for r in ROWS["normal"] if r["status"] == "not shown"], [])

    def test_no_reader_is_broken(self):
        self.assertEqual([r for v in ROWS for r in ROWS[v] if r["status"] == "BROKEN READER"], [])

    def test_a_broken_reader_fails_loudly(self):
        # a reader that raises (a changed marker, a typo) is its own status and counts as a disagreement, never
        # "not shown"
        def boom(_h):
            raise AttributeError("'NoneType' object has no attribute 'group'")
        fake = [("A count", [NT.R("Page one", "/one", lambda h: 3), NT.R("Page two", "/two", boom)], {})]
        real = NT.metrics
        NT.metrics = lambda pages: fake
        try:
            rows = NT.table({"/one": "<p>", "/two": "<p>"})
        finally:
            NT.metrics = real
        self.assertEqual([r["status"] for r in rows], ["ref", "BROKEN READER"])
        self.assertIn("AttributeError", rows[1]["reason"])
        self.assertEqual(NT.disagreements(rows), [rows[1]])
        self.assertIn("!! ", NT.render("x", rows))

    def test_the_explained_differences_are_the_designed_ones(self):
        explained = {(v, r["metric"], r["where"]) for v, rows in ROWS.items() for r in rows
                     if r["status"] == "explained"}
        self.assertEqual(explained, {
            ("normal", "Downloads that need you", "Queue: headline"),
            ("normal", "Downloads that need you", "Queue: Needs you group"),
            ("big", "Downloads that need you", "Queue: headline"),
            ("big", "Downloads that need you", "Queue: Needs you group"),
            ("big", "Libraries whose profile settings change", "Changes: table rows with Profiles or Other"),
            ("normal", "Profiles whose settings change, sonarr", "Changes: table, Profiles + Other"),
            # review5-crowding: the button leaves out an indexer off in Prowlarr, and its note says so
            ("big", "Suggested indexer priority changes", "Indexers: suggestions in the table"),
            ("empty", "Libraries whose profile settings change", "Changes: table rows with Profiles or Other"),
        })


class TestReaders(unittest.TestCase):
    def test_data_counts_attributes(self):
        self.assertEqual(S.data_counts(needs_you=3, files="1"), " data-count-needs-you='3' data-count-files='1'")
        self.assertEqual(S.data_counts(staged=None, x="many"), "")
        self.assertEqual(S.data_counts(a=2.7, b=True, c="3 "), " data-count-c='3'")

    def test_data_count(self):
        h = "<p class=mut>x</p><p class=pans data-count-needs-you='3' data-count-fake='1'><b>4</b></p>"
        self.assertEqual(NT.data_count(h, r"class=pans", "needs-you"), 3)
        self.assertEqual(NT.data_count(h, r"class=pans", "fake"), 1)
        self.assertIsNone(NT.data_count(h, r"class=pans", "stalled"))
        self.assertIsNone(NT.data_count(h, r"class=nope", "fake"))

    def test_section_count(self):
        h = ("<section id=staged class='step'><h2><span class=stn>1</span>Staged changes <span class=mut>(2)</span>"
             "</h2></section><section class=fold id='queue'><details open><summary><h2>Downloads <span class=mut>"
             "(1,204)</span></h2>")
        self.assertEqual(NT.section_count(h, "staged"), 2)
        self.assertEqual(NT.section_count(h, "queue"), 1204)
        self.assertIsNone(NT.section_count(h, "fake"))

    def test_nav_badge_and_todo(self):
        h = ("<a href='/changes#staged'>Changes to apply <span class='n warn' title='2 changes'><span "
             "aria-hidden=true>2</span></span></a><a href='/fix?area=queue'>Downloads that need you</a> "
             "<b class=tn>4</b>")
        self.assertEqual(NT.nav_badge(h, "/changes#staged"), 2)
        self.assertEqual(NT.nav_badge(h, "/queue"), 0)
        self.assertEqual(NT.todo_count(h, "queue"), 4)

    def test_table_statuses(self):
        # 1.1.2 (decision 6): Status no longer lists the areas; To fix's section is the first reading
        pages = {"/": "", "/fix": "<section class=fold id='queue'><details open><summary><h2>D <span class=mut>(4)"
                 "</span></h2></summary></details></section>",
                 "/queue": "<p class=pans><b data-count-downloads='4' data-count-needs-you='4'></b></p>"}
        rows = [r for r in NT.table(pages) if r["metric"] == "Downloads that need you"]
        st = {r["where"]: r["status"] for r in rows}
        self.assertEqual(st["To fix: section heading"], "ref")
        self.assertEqual(st["Queue: headline"], "same")
        self.assertEqual(st["To fix: section chip"], "not shown")
        pages["/queue"] = "<p class=pans><b data-count-downloads='3' data-count-needs-you='3'></b></p>"
        rows = [r for r in NT.table(pages) if r["metric"] == "Downloads that need you"]
        self.assertEqual({r["where"]: r["status"] for r in rows}["Queue: headline"], "DISAGREES")


if __name__ == "__main__":
    unittest.main()
