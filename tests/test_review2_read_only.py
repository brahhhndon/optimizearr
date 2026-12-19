"""Round 2 review (words): "Read only" names one thing, a library's mode (like "Report only"). A job, command, page
or key that doesn't write says it only reads; its badge says "Only reads". Offline, the big demo."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
from _bigdemo import big_demo, get, text  # noqa: E402
import service as S  # noqa: E402

PAGES = ["/", "/status", "/fix", "/changes", "/apps", "/indexers", "/system/tasks", "/system/logs", "/storage",
         "/trends", "/leaving-soon", "/upgrades", "/help", "/ranks", "/profiles", "/wanted", "/settings?tab=libraries",
         "/settings?tab=schedule", "/settings?tab=login", "/settings?tab=general", "/settings?tab=integrations",
         "/settings?tab=rules", "/settings?tab=notifications"]
# the page words as a person reads them: tags out, plus the words in titles and labels
ATTR = re.compile(r"""\b(?:title|aria-label|placeholder|data-label|alt|value)=(?:"([^"]*)"|'([^']*)')""")
# "Read only" followed by one of these is a job, a command or a page borrowing the library mode's name
BORROWED = re.compile(r"Read only (?:job|jobs|check|checks|report|reports|command|commands|call|key|page|pages|JSON|"
                      r"client|version|getters|GET|endpoint|viewer)\b|Read only(?:: (?:nothing|Optimizearr never|this tool never)"
                      r"|, apart| until you| except)")


def words(page):
    body = re.sub(r"<(style|script)\b.*?</\1>", " ", page or "", flags=re.S | re.I)
    attrs = " ".join(a or b for a, b in ATTR.findall(body))
    return text(page) + " " + attrs


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = big_demo()
        cls.pages = {}
        for p in PAGES:
            st, html = get(cls.demo.port, p)
            if st == 200:
                cls.pages[p] = words(html)

    @classmethod
    def tearDownClass(cls):
        cls.demo.close()

    def test_the_demo_pages_came_back(self):
        self.assertGreaterEqual(len(self.pages), 12, sorted(self.pages))

    def test_no_reads_only_anywhere(self):
        for p, t in self.pages.items():
            self.assertIsNone(re.search(r"\b[Rr]eads only\b", t), (p, re.search(r".{30}[Rr]eads only.{30}", t)))

    def test_no_lowercase_read_only_or_capital_read_hyphen_only(self):
        for p, t in self.pages.items():
            t = t.replace("Read-only file system", "")       # the operating system's own words
            m = re.search(r".{0,40}(?:\bread only\b|\bRead-only\b|\bRead-Only\b|\bREAD ONLY\b).{0,40}", t)
            self.assertIsNone(m, (p, m and m.group(0)))

    def test_read_only_is_not_borrowed_by_a_job_or_a_command(self):
        for p, t in self.pages.items():
            for m in re.finditer(r".{0,30}Read only.{0,40}", t):
                self.assertIsNone(BORROWED.search(m.group(0)[m.group(0).index("Read only"):]), (p, m.group(0)))

    def test_a_read_only_library_says_exactly_that(self):
        t = self.pages["/settings?tab=libraries"]
        self.assertIn("Read only", t)
        self.assertEqual(S.MODE_WORDS["protect"], "Read only")
        self.assertEqual(S.KIND_WORDS["protect"], "Read only")
        self.assertIn("Read only", self.pages["/changes"])

    def test_tasks_badge_says_only_reads(self):
        t = self.pages["/system/tasks"]
        self.assertIn("Only reads", t)
        self.assertNotIn("Reads only", t)

    def test_the_viewer_login_is_not_called_read_only(self):
        t = self.pages["/settings?tab=login"]
        self.assertIn("Viewer login", t)
        self.assertNotRegex(t, r"(?i)read[- ]only viewer")


class Source(unittest.TestCase):
    def test_the_words_in_code_that_a_person_reads(self):
        import arrtool
        self.assertEqual(S.WHATIF_READ_ONLY, "<p class=mut>It only reads: nothing is changed.</p>")
        self.assertIn("only read", arrtool.HOLYARRS_MSG)
        self.assertNotIn("read-only", arrtool.HOLYARRS_MSG.lower().replace("not supported", ""))

    def test_the_badge_text_comes_from_the_job_description(self):
        self.assertEqual(S.tasks_first_line("Only reads. Compares things."), ("Compares things.", False))



class UnraidTemplate(unittest.TestCase):
    """the Unraid template an owner reads before the page: the same rule. "Read only" only for a library's mode"""

    def test_read_only_names_only_a_library_mode(self):
        with open(os.path.join(os.path.dirname(HERE), "unraid", "optimizearr.xml"), encoding="utf-8") as fh:
            t = fh.read()
        self.assertIn("every library starts Read only", t)               # the one use: the library mode
        for m in re.finditer(r"Read only", t):
            before = t[max(0, m.start() - 40):m.start()]
            self.assertIn("librar", before, t[max(0, m.start() - 40):m.end() + 40])
            self.assertIsNone(BORROWED.search(t[m.start():m.end() + 40]))
        self.assertIsNone(re.search(r"\b[Rr]eads only\b|\bread only\b|\bRead-only\b|\bRead-Only\b|\bREAD ONLY\b", t))
        self.assertIn("For the requests check (only reads).", t)
        self.assertIn("For the subtitle check (only reads).", t)


if __name__ == "__main__":
    unittest.main()
