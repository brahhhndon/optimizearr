"""The docs' glossary and quoted messages stay true: every word in Help's glossary is in docs/glossary.md (which
tools/gen_docs.py writes), and every message diagnostics.md and install.md quote exists in arrtool.py or service.py.
Run: python3 -m unittest tests.test_docs_glossary -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class Glossary(unittest.TestCase):
    def test_every_help_headword_is_in_the_docs_glossary(self):
        doc = _read("docs", "glossary.md")
        heads = set(re.findall(r"^## (.+)$", doc, re.M))
        for term, _ in S.GLOSSARY:
            self.assertIn(term, heads, f"Help's glossary word {term!r} is missing from docs/glossary.md: "
                                       "run python3 tools/gen_docs.py")

    def test_the_words_the_docs_use_are_defined(self):
        heads = set(re.findall(r"^## (.+)$", _read("docs", "glossary.md"), re.M))
        for term in ("Hardlink", "Remux", "PUID and PGID", "Reverse proxy", "RSS grabs"):
            self.assertIn(term, heads)

    def test_readme_links_the_glossary(self):
        self.assertIn("docs/glossary.md", _read("README.md"))


class QuotedMessages(unittest.TestCase):
    CODE = _testenv.arrtool_source() + _testenv.service_source()
    # the part of a quoted line that is a placeholder, not words the code prints
    HOLE = re.compile(r"\bNAME\b|\bURL\b|\bN\b|\.\.\.|…|\([^)]*\)|\bCMD\b|<[^>]*>")

    def _must_exist(self, text, where):
        chunks = [c.strip(" :`'\"") for c in self.HOLE.split(text)]
        chunk = max(chunks, key=len)
        if chunk.endswith(" at"):      # "… not reachable at URL": the code adds " at {url}" only when it has one
            chunk = chunk[:-3]
        if len(chunk) < 12:
            return
        if chunk not in self.CODE and re.match(r"\w+ guard ", chunk):   # "{guard} guard cannot be…": the name is filled in
            chunk = chunk.split(" ", 1)[1]
        self.assertTrue(chunk in self.CODE, f"{where}: {chunk!r} is quoted in the docs but printed nowhere in the code")

    def test_doctor_lines_in_diagnostics_exist(self):
        doc = _read("docs", "diagnostics.md")
        sect = doc.split("### Common doctor failures", 1)[1].split("\n## ", 1)[0]
        rows = re.findall(r"^\| `([^`|]+)` \|", sect, re.M)
        self.assertGreaterEqual(len(rows), 8)
        for first in rows:
            self._must_exist(first, "diagnostics.md")

    def test_page_messages_in_diagnostics_exist(self):
        doc = _read("docs", "diagnostics.md")
        sect = doc.split("## What the page says, and what to do", 1)[1].split("\n## ", 1)[0]
        quoted = re.findall(r'^\| \*\*"([^"]+)"\*\*', sect, re.M)
        self.assertGreaterEqual(len(quoted), 5)
        for q in quoted:
            self._must_exist(q.replace("Upgrade search: waiting on …", "waiting on"), "diagnostics.md")

    def test_install_quotes_exist(self):
        doc = _read("docs", "install.md")
        for q in re.findall(r'\*\*(?:A `note` line saying )?"([^"]{12,})"', doc):
            self._must_exist(q, "install.md")


if __name__ == "__main__":
    unittest.main()
