"""Regression corpus: labelled names from TRaSH Guides (tests/corpus/trash.json, committed) and, when
fetched locally, Dictionarry (tests/corpus/local/dictionarry.json, gitignored), checked against the matching regex in
data/tiers.json. Intended disagreements are in tests/corpus/allow.json with the reason. Offline.
Refresh: python3 tools/import_corpus.py trash dictionarry"""
import hashlib, json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

CORPUS = os.path.join(HERE, "corpus")


def case_key(c):
    """allow-list key: target and a hash of the name, so the list never copies a name from an unlicensed source"""
    return f"{c['target']}|{hashlib.sha1(c['t'].encode()).hexdigest()[:12]}"


def ours(d, target):
    """target -> the regexes of ours it names (a list: any of them matching is a match)"""
    kind, _, name = target.partition(":")
    if kind == "regex":
        return [d["regex"][name]]
    if kind == "streaming":
        return [rx for nm, rx, _ in d["streaming"] if nm == name]
    if kind == "lq_title":
        return [rx for nm, rx in d["lq_title"] if nm == name]
    if kind == "list":
        return [x[1] for x in d.get(name) or []]
    raise ValueError(target)


def disagreements(path, d, allow):
    with open(path) as fh:
        cases = json.load(fh)["cases"]
    out = []
    for c in cases:
        rxs = ours(d, c["target"])
        if not rxs:
            out.append(f"{c['target']}: no regex of ours by that name")
            continue
        got = any(re.search(rx, c["t"], re.I) for rx in rxs)
        if got != c["match"] and case_key(c) not in allow:
            out.append(f"{case_key(c)} ({c['src']}): expected {'match' if c['match'] else 'no match'}: {c['t']}")
    return cases, out


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = T.Model(config_path=os.path.join(HERE, "fixtures", "instances.test.json"), need_overlay=False).d
        with open(os.path.join(CORPUS, "allow.json")) as fh:
            cls.allow = {k: v for k, v in json.load(fh).items() if not k.startswith("_")}

    def check(self, path):
        cases, bad = disagreements(path, self.d, self.allow)
        self.assertGreater(len(cases), 0)
        self.assertFalse(bad, f"\n{len(bad)} disagreement(s) with {os.path.basename(path)} (fix the regex, or add the "
                              "key to tests/corpus/allow.json with the reason):\n" + "\n".join(bad))

    def test_trash(self):
        self.check(os.path.join(CORPUS, "trash.json"))

    def test_dictionarry(self):
        p = os.path.join(CORPUS, "local", "dictionarry.json")
        if not os.path.exists(p):
            self.skipTest("not fetched: python3 tools/import_corpus.py dictionarry")
        self.check(p)

    def test_allow_list_reasons(self):
        for k, why in self.allow.items():
            self.assertRegex(k, r"^[a-z_]+:.+\|[0-9a-f]{12}$")
            self.assertTrue(isinstance(why, str) and len(why) > 10, k)


class ImportParsers(unittest.TestCase):
    """tools/import_corpus.py parsers, offline (audit 1.2 tools #4)"""
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
        import import_corpus
        cls.I = import_corpus

    def test_yaml_tests_column0_and_indented_lists(self):
        col0 = "name: x\ntests:\n- input: A.B.C\n  expected: true\n- expected: false\n  input: 'It''s'\nother: 1\n"
        ind = "name: x\ntests:\n  - input: A.B.C\n    expected: true\n  - expected: false\n    input: 'It''s'\nother: 1\n"
        want = [("A.B.C", True), ("It's", False)]
        self.assertEqual(self.I.yaml_tests(col0), want)
        self.assertEqual(self.I.yaml_tests(ind), want)

    def test_yaml_comments_escapes_and_folding(self):
        text = ("tests:\n"
                "  - input: Plain.Name # a comment\n"
                "    expected: true # matches\n"
                "  - input: \"Say \\\"hi\\\" \\x41\\u00e9 # not a comment\"\n"
                "    expected: false\n"
                "  - input: \"Long quoted\n"
                "      name\"\n"
                "    expected: True\n"
                "  - input: Long plain\n"
                "      name 2160p\n"
                "    expected: false\n"
                "  # a comment line\n"
                "  - expected: true\n"
                "    input: 'single # kept'\n")
        self.assertEqual(self.I.yaml_tests(text), [
            ("Plain.Name", True), ('Say "hi" Aé # not a comment', False), ("Long quoted name", True),
            ("Long plain name 2160p", False), ("single # kept", True)])

    def test_regex101_fetches_once_and_survives_non_json(self):
        from unittest import mock
        calls = []
        pages = {1: b'{"testString": "v1"}', 2: b'{"testStrings": [{"value": "# MATCH"}, {"value": "a"}]}'}

        def fake_get(url, tries=3):
            calls.append(url)
            return pages.get(int(url.rsplit("/", 1)[1]))
        with mock.patch.object(self.I, "get", fake_get):
            self.assertEqual(self.I.regex101("https://regex101.com/r/AbC123"), "# MATCH\na")
            self.assertEqual(len(calls), 3)                     # versions 1, 2, then the miss at 3: no re-fetch
            pages[2] = b"<html>rate limited</html>"
            self.assertEqual(self.I.regex101("https://regex101.com/r/AbC123"), "v1")
            self.assertIsNone(self.I.regex101("https://regex101.com/r/AbC123/2"))
            pages[1] = b"[1, 2]"
            self.assertIsNone(self.I.regex101("https://regex101.com/r/AbC123/1"))


if __name__ == "__main__":
    unittest.main()
