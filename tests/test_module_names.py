"""Module-level names are bound once: a second `X = ...` (or def/class X) silently replaces the first everywhere,
as 1.0.9's two _TITLE_YEAR_RX and two WEBHOOK_EVENT_WORDS did. Plus the regressions those two caused. Offline.
service.py and its parts (service_parts/, 1.1.0) are one module, read as one text (_testenv.service_source), so a part
can't rebind a name another part binds. Run: python3 -m unittest tests.test_module_names -v"""
import ast, collections, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

MODULES = ("arrtool.py", "service.py", "cfcache.py", "statedb.py")

# a name bound more than once on purpose. Each later binding must read the name it replaces (it extends the value,
# it doesn't start over), unless it is in REBUILT; a name not listed here may be bound once only
ALLOW = {
    ("service.py", "CSS"): "the page's style sheet is built in steps: the nav icons, the light theme's scopes and the "
                           "bundled font are laid onto the CSS before them",
    ("service.py", "CATCH_UP_JOBS"): "a job added further down (arr-settings) joins the catch-up set where it is "
                                     "defined, as its JOB_ARGS and RUN_NOW lines do",
    ("service.py", "FIX_CHECK_ALL"): "every check per area, then only the areas more than one check fills",
}
# rebuilt from pieces split off the earlier value (CSS = _CSS_BASE + ... after _CSS_BASE, _CSS_LIGHT = CSS.split())
REBUILT = {("service.py", "CSS")}


def module_source(mod):
    """a module's whole source: arrtool's and service's are the .py and its parts (arrtool_parts/, service_parts/), one
    module in several files"""
    return _testenv.source_text(os.path.join(ROOT, mod))


def _names(t):
    if isinstance(t, ast.Name):
        yield t.id
    elif isinstance(t, (ast.Tuple, ast.List)):
        for e in t.elts:
            yield from _names(e)
    elif isinstance(t, ast.Starred):
        yield from _names(t.value)


def module_bindings(source):
    """-> {name: [(line, node)]} for every module-level Assign, AnnAssign, def and class, including those inside a
    module-level if / try (an import fallback or a feature switch rebinds as surely as a plain line)"""
    seen = collections.defaultdict(list)

    def walk(body):
        for n in body:
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    for x in _names(t):
                        seen[x].append((n.lineno, n))
            elif isinstance(n, ast.AnnAssign):
                for x in _names(n.target):
                    seen[x].append((n.lineno, n))
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                seen[n.name].append((n.lineno, n))
            elif isinstance(n, (ast.If, ast.Try)):
                walk(n.body)
                walk(n.orelse)
                for h in getattr(n, "handlers", []):
                    walk(h.body)
                walk(getattr(n, "finalbody", []))
    walk(ast.parse(source).body)
    return seen


def _reads(node, name):
    value = getattr(node, "value", None)
    return value is not None and any(isinstance(x, ast.Name) and x.id == name and isinstance(x.ctx, ast.Load)
                                     for x in ast.walk(value))


class OneBindingPerName(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # each module parsed once for both tests (service.py's source is 5 MB); let go when the class is done
        cls.seen = {mod: module_bindings(module_source(mod)) for mod in MODULES}

    @classmethod
    def tearDownClass(cls):
        del cls.seen

    def test_no_module_level_name_is_bound_twice(self):
        bad = []
        for mod in MODULES:
            seen = self.seen[mod]
            for name, where in seen.items():
                if len(where) < 2:
                    continue
                if (mod, name) not in ALLOW:
                    bad.append(f"{mod}: {name} bound at lines {[ln for ln, _ in where]}")
                    continue
                for ln, node in where[1:]:
                    if (mod, name) not in REBUILT and not _reads(node, name):
                        bad.append(f"{mod}: {name} at line {ln} starts over instead of extending (allowed only to "
                                   "extend)")
        self.assertEqual(bad, [], "give each its own name, or extend the first (and list it in ALLOW with why)")

    def test_the_check_sees_a_rebinding(self):
        src = "A = 1\nB = 2\ndef A():\n    pass\nif B:\n    B = 3\nclass C: pass\nC: int = 4\n"
        seen = module_bindings(src)
        self.assertEqual({k: len(v) for k, v in seen.items()}, {"A": 2, "B": 2, "C": 2})

    def test_every_allowed_name_is_still_bound_twice(self):
        for mod, name in ALLOW:
            self.assertGreater(len(self.seen[mod].get(name, [])), 1, f"{mod}: {name}: drop it")


class TitleYear(unittest.TestCase):
    """1.0.9: the redaction's "Title (Year)" regex replaced title_words' year-at-the-end one, so a title with a
    "(19xx)" anywhere in it lost its year"""

    def test_a_year_inside_the_title_still_gets_the_year(self):
        self.assertEqual(S.title_words("Blade Runner (1982) Final Cut", 2007), "Blade Runner (1982) Final Cut (2007)")
        self.assertEqual(S.title_words("Dune (1984) vs Dune", 2021), "Dune (1984) vs Dune (2021)")

    def test_a_title_ending_in_its_year_is_left(self):
        self.assertEqual(S.title_words("Invasion (2021)", 2021), "Invasion (2021)")
        self.assertEqual(S.title_words("Heat", 1995), "Heat (1995)")

    def test_the_redaction_still_hides_title_year_shapes(self):
        out = S.Scrubber().text("queued Some Film (1999) for a search")
        self.assertNotIn("Some Film", out)
        self.assertIn("[title]", out)


class WebhookWords(unittest.TestCase):
    """1.0.9: the Activity log's sentences replaced the Webhooks table's nouns, so some events showed raw"""

    def test_the_webhooks_table_says_a_noun(self):
        html = S.render_webhooks([{"source": "radarr", "label": "Radarr", "set": True, "created": "",
                                   "last": "2026-12-01T10:00:00Z", "event": "MovieAdded", "count": 1}], True)
        self.assertIn("(title added)", html)
        self.assertNotIn("MovieAdded)", html)

    def test_the_activity_log_says_a_sentence(self):
        ev = S.history_events([], [], [{"at": "2026-12-01T10:00:00", "source": "sonarr", "event": "SeriesAdd",
                                        "ids": {"series": 4}, "queued": []}], [])
        self.assertTrue(any(e["what"].endswith("added a series (series 4)") for e in ev), ev)

    def test_both_name_every_event_either_knows(self):
        self.assertEqual(set(S.WEBHOOK_EVENT_NOUNS), set(S.WEBHOOK_EVENT_ACTIONS))


if __name__ == "__main__":
    unittest.main()
