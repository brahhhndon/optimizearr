"""1.2.9 (P9-1): before a title pattern runs, matching looks for the plain words it needs. That must never miss a match:
every pattern the tool ships or builds is asked about names made from the pattern itself, with and without the look.
Runs whenever the rank data or TRaSH's formats change. Offline.
Run: python3 -m unittest tests.test_pattern_words -v"""
import json, os, random, re, sys, unittest
from re import _parser                                   # tests only: names are made from the pattern's own parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402

CONFIG = os.path.join(ROOT, "tests", "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")
KINDS = ("ReleaseTitleSpecification", "ReleaseGroupSpecification")
CATEGORY = {"CATEGORY_DIGIT": r"\d", "CATEGORY_NOT_DIGIT": r"\D", "CATEGORY_WORD": r"\w", "CATEGORY_NOT_WORD": r"\W",
            "CATEGORY_SPACE": r"\s", "CATEGORY_NOT_SPACE": r"\S"}
NAMES = 40                                               # made from each pattern


def patterns(x, out):
    """every title and group pattern in a format list, wherever it is"""
    if isinstance(x, dict):
        if x.get("implementation") in KINDS and isinstance(T.sval(x), str):
            out.add(T.sval(x))
        for v in x.values():
            patterns(v, out)
    elif isinstance(x, list):
        for v in x:
            patterns(v, out)
    return out


def all_patterns():
    with open(os.path.join(ROOT, "data", "trash-formats.json"), encoding="utf-8") as fh:
        out = patterns(json.load(fh), set())
    model = T.Model(config_path=CONFIG, overlay_path=OVERLAY)
    for n in ("radarr", "radarr-disney", "sonarr", "sonarr-cartoons"):
        if (model.inst(n) or {}).get("mode") != "tiered":
            continue
        cfs = list(T.Builder(model, n).build()["cfs"].values())
        patterns(cfs, out)
        for _, groups in T.prepare_cfs(cfs):             # and the joined ones
            out |= {v for req, opt in groups for s, v in req + opt if s["implementation"] in KINDS and isinstance(v, str)}
    ok = []
    for v in sorted(out):
        try:
            ok.append((v, re.compile(v, re.I)))
        except re.error:
            pass                                         # Python can't read it: never matched, as before
    return ok


def one_of(items):
    """a character class of the parse, as text"""
    s = "["
    for op, v in items:
        op = str(op)
        s += ("^" if op == "NEGATE" else re.escape(chr(v)) if op == "LITERAL" else
              f"{re.escape(chr(v[0]))}-{re.escape(chr(v[1]))}" if op == "RANGE" else CATEGORY[str(v)])
    return s + "]"


def made(tree, r):
    """a text the parsed pattern probably matches"""
    o = ""
    for op, a in tree:
        op = str(op)
        if op == "LITERAL":
            o += chr(a)
        elif op == "NOT_LITERAL":
            o += "x" if a != ord("x") else "y"
        elif op == "ANY":
            o += r.choice(" .-ab1")
        elif op == "IN":
            rx = re.compile(one_of(a))
            o += r.choice([c for c in map(chr, range(32, 127)) if rx.match(c)] or ["x"])
        elif op == "BRANCH":
            o += made(r.choice(a[1]), r)
        elif op == "SUBPATTERN":
            o += made(a[3], r)
        elif op.endswith("_REPEAT"):
            for _ in range(r.randint(a[0], min(int(a[1]), a[0] + 2))):
                o += made(a[2], r)
        elif op == "ATOMIC_GROUP":
            o += made(a, r)
        elif op == "ASSERT" and (a[0] == -1 or r.random() < .7):
            o += made(a[1], r)
    return o


class Words(unittest.TestCase):
    def test_every_pattern_finds_what_it_found_before(self):
        r, wrong, never, cut = random.Random(8), [], [], 0
        todo = all_patterns()
        self.assertGreater(len(todo), 500)
        for v, rx in todo:
            tree, yes = _parser.parse(v, re.I), 0
            cut += any(words for _, words in T.pattern_parts(v))
            for _ in range(NAMES):
                g = made(tree, r)
                g = r.choice([g, g, g.upper(), g.lower(), g.swapcase()])
                n = r.choice(["{}", "The.Title.2019.1080p.{}", "Show S01E02 {} x265-GRP", "{}.mkv", "a{}b", "[{}]", "x-{}"]).replace("{}", g)
                title, file = (n, None) if r.random() < .7 else ("Plain", n)
                want = bool(rx.search(title) or file and rx.search(file))
                yes += want
                if T._title_hit(v, {"title": title, "filename": file}) != want:
                    wrong.append((v[:120], n[:120], want))
            if not yes:
                never.append(v[:80])
        self.assertEqual(wrong[:3], [])
        self.assertLess(len(never), len(todo) // 20, never[:5])      # the names do reach the patterns
        self.assertGreater(cut, len(todo) // 2)                      # and most patterns do have words to look for

    def test_what_the_reader_gives_up_on(self):
        whole = ((r"(\w)\1x", r"(\w)\1x"), (r"(?i)foo", "(?i)foo"), (r"a(?#note)b", "a(?#note)b"), (r"\x41bc", r"\x41bc"),
                 ("(a", "(a"), ("a{b", "a{b"), ("ab{}*cd", "ab{}*cd"), ("ab{1,2,3}{2}cd", "ab{1,2,3}{2}cd"))
        for v, part in whole:
            self.assertEqual(T.pattern_parts(v), ((part, None),), v)
        # braces that are no repeat are plain text, and what follows them repeats the last one
        for v, name in (("ab{}*cd", "ab{}}cd"), ("ab{1,2,3}{2}cd", "ab{1,2,3}}cd")):
            self.assertTrue(T._title_hit(v, {"title": name}), v)

    def test_words_are_only_what_a_match_must_hold(self):
        for v, want in ((r"\bfoo\b|\bbar\b", ((r"\bfoo\b", ("foo",)), (r"\bbar\b", ("bar",)))),
                        ("abc?", (("abc?", ("ab",)),)), ("ab+c", (("ab+c", ("ab",)),)),
                        ("(?:one|two)x", (("(?:one|two)x", ("one", "two")),)),
                        ("(?:one|t.)x", (("(?:one|t.)x", None),)), ("(?!foo)b.r", (("(?!foo)b.r", None),)),
                        ("(?:foo)?", (("(?:foo)?", None),)), ("(?:foo){0,2}", (("(?:foo){0,2}", None),))):
            self.assertEqual(T.pattern_parts(v), want, v)

    def test_a_letter_python_takes_for_another(self):
        """re.I takes these for i, k and s: a name with one is always searched"""
        for v, name in (("kino", "\u212aino"), ("series", "\u017feries"), ("mini", "m\u0131n\u0130")):
            self.assertTrue(re.search(v, name, re.I))
            self.assertTrue(T._title_hit(v, {"title": name}))

    def test_a_pattern_is_not_run_when_its_words_are_missing(self):
        """the point of it: searches run for one plain name, of all the patterns"""
        ran, real = [], T._rx

        class Seen:
            def __init__(self, v):
                self.v, self.rx = v, real(v)

            def search(self, x):
                ran.append(self.v)
                return self.rx.search(x)
        T._group_hit.cache_clear()
        pats = [v for v, _ in all_patterns()]
        with mock.patch.object(T, "_rx", Seen):
            for v in pats:
                T._title_hit(v, {"title": "Some.Film.2019.1080p"})
        self.assertLess(len(ran), len(pats) // 2)

    def test_a_group_is_asked_once(self):
        ran, real = [], T._rx
        T._group_hit.cache_clear()
        cf = [{"name": "A", "specifications": [{"implementation": "ReleaseGroupSpecification", "negate": False, "required": False,
                                                "fields": [{"name": "value", "value": "^(EXAMPLE)$"}]}]}]
        with mock.patch.object(T, "_rx", lambda v: (ran.append(v), real(v))[1]):
            got = [T.evaluate(cf, f"Film {i} 2019 1080p", "radarr", group="EXAMPLE") for i in range(5)]
        self.assertEqual((got, ran.count("^(EXAMPLE)$")), ([{"A"}] * 5, 1))


if __name__ == "__main__":
    unittest.main()
