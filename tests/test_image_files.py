"""The image ships every file the page and arrtool read at run time (8.1, 8.F1): the demo and the tests run from the
source tree, so a file the Dockerfile leaves out works everywhere but the real container.

- Every path service.py, arrtool.py and cfcache.py build from their own folder (HERE / TOOL_DIR) is inside what the
  Dockerfile copies and .dockerignore lets through, and exists in the repo.
- The setup snippets' example files, the Rank ladder's samples, the font and the icons are among them.
- Nothing under tests/ or docs/ is read at run time: the image has neither.

Limits: the scan sees os.path.join(HERE|TOOL_DIR, ...) calls (and one join nested as the first argument). A join with
a computed part ("config", src[0]) passes when anything under its literal prefix is copied, so it can't tell which
file is meant: those call sites are pinned by test_computed_joins_are_the_known_ones, and the files they read are
listed by hand in test_named_runtime_files_are_in_the_image. A path built some other way (a base kept in its own
variable, string concatenation) is not seen at all. .dockerignore is read as Docker reads it: * and ? stay inside one
path segment, ** spans any number of them."""
import ast
import functools
import fnmatch
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

RUNTIME = ("service.py", "arrtool.py", "cfcache.py")
BASES = ("HERE", "TOOL_DIR")
# a default path the container never uses: its CMD passes --config /config/instances.json
NOT_IN_IMAGE = {"config/instances.json"}


def copied():
    """the repo paths the Dockerfile copies into /app: files, and folders as 'name/'"""
    out = []
    with open(os.path.join(ROOT, "Dockerfile"), encoding="utf-8") as fh:
        for ln in fh:
            parts = ln.split()
            if not parts or parts[0] != "COPY" or any(p.startswith("--from") for p in parts):
                continue
            out += [p for p in parts[1:-1] if not p.startswith("--")]
    return out


def ignore_rules():
    with open(os.path.join(ROOT, ".dockerignore"), encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]


def _seg_match(parts, pats):
    """a path's segments against a pattern's, as Docker's matcher: ** any number of segments, * and ? within one"""
    if not pats:
        return not parts
    if pats[0] == "**":
        return any(_seg_match(parts[k:], pats[1:]) for k in range(len(parts) + 1))
    return bool(parts) and fnmatch.fnmatchcase(parts[0], pats[0]) and _seg_match(parts[1:], pats[1:])


def ignored(path, rules):
    """True when .dockerignore keeps a repo path out of the build context: the last rule that matches the path or
    one of its parent folders decides, as Docker's does"""
    parts = path.rstrip("/").split("/")
    cands = ["/".join(parts[:k]) for k in range(1, len(parts) + 1)]
    out = False
    for r in rules:
        neg = r.startswith("!")
        pat = r[1:] if neg else r
        pat = pat.rstrip("/")
        if any(_seg_match(c.split("/"), pat.split("/")) for c in cands):
            out = not neg
    return out


def in_image(path, srcs=None):
    srcs = copied() if srcs is None else srcs
    for s in srcs:
        if s.endswith("/") and (path + "/").startswith(s):
            return True
        if path == s:
            return True
    return False


@functools.lru_cache(maxsize=None)          # four tests read it; the files don't change while the tests run
def runtime_joins():
    """[(file, line, [literal parts], complete)] for each os.path.join(HERE|TOOL_DIR, ...) in the runtime files:
    the string parts in order (module-level string constants resolved), complete False when a part is computed"""
    out = []
    for f in RUNTIME:
        tree = ast.parse(_testenv.source_text(os.path.join(ROOT, f)))    # service.py: with its parts
        consts = {}
        for n in tree.body:
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and \
                    isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                consts[n.targets[0].id] = n.value.value

        def part(a):
            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                return a.value
            if isinstance(a, ast.Name) and a.id in consts:
                return consts[a.id]
            return None

        for n in ast.walk(tree):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "join"
                    and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "path" and n.args):
                continue
            first, rest = n.args[0], list(n.args[1:])
            # os.path.join(data_dir or os.path.join(TOOL_DIR, "data"), NAME): the inner join's parts first
            if isinstance(first, ast.BoolOp):
                first = first.values[-1]
            if isinstance(first, ast.Call) and getattr(first.func, "attr", "") == "join" and first.args and \
                    isinstance(first.args[0], ast.Name) and first.args[0].id in BASES:
                rest = list(first.args[1:]) + rest
                first = first.args[0]
            if not (isinstance(first, ast.Name) and first.id in BASES):
                continue
            lits, complete = [], True
            for a in rest:
                p = part(a)
                if p is None:
                    complete = False
                    break
                lits.append(p)
            out.append((f, n.lineno, lits, complete))
    return out


class ImageFiles(unittest.TestCase):
    def test_every_copied_source_exists_and_gets_through_dockerignore(self):
        rules = ignore_rules()
        srcs = copied()
        self.assertTrue(srcs)
        for s in srcs:
            self.assertTrue(os.path.exists(os.path.join(ROOT, s)), s)
            self.assertFalse(ignored(s, rules), f"{s} is copied but .dockerignore leaves it out")

    def test_dockerignore_reader_agrees_with_the_rules(self):
        rules = ignore_rules()
        self.assertTrue(ignored("tests/fixtures.json", rules))
        self.assertTrue(ignored("docs/status-page.md", rules))
        self.assertTrue(ignored("config/instances.json", rules))
        self.assertTrue(ignored("config/examples/extra-libraries.json", rules))
        self.assertFalse(ignored("config/examples/media-servers.json", rules))
        self.assertFalse(ignored("data/tier-samples.json", rules))

    def test_dockerignore_star_stays_in_one_segment(self):
        self.assertTrue(ignored("config/a.json", ["config/*.json"]))
        self.assertFalse(ignored("config/examples/a.json", ["config/*.json"]))
        self.assertTrue(ignored("config/examples/a.json", ["config/**/*.json"]))
        self.assertTrue(ignored("a/b/c.pyc", ["**/*.pyc"]))
        self.assertTrue(ignored("c.pyc", ["**/*.pyc"]))
        self.assertFalse(ignored("config/examples/a.json", ["config/**/*.json", "!config/examples/a.json"]))

    def test_computed_joins_are_the_known_ones(self):
        # a join with a computed part is checked only by its literal prefix: each one is pinned here, and the files
        # it reads are named in test_named_runtime_files_are_in_the_image. A new one fails this test: name its files
        # there, then add it here
        import collections
        got = collections.Counter((f, "/".join(lits)) for f, _line, lits, complete in runtime_joins() if not complete)
        self.assertEqual(got, collections.Counter({("service.py", "config"): 1,      # setup_snippet: SETUP_SNIPPETS
                                                   ("service.py", "unraid"): 1,      # _icon_bytes: the three icons
                                                   ("service.py", "service_parts"): 1}))   # _load_part: the parts

    def test_every_path_read_at_run_time_is_in_the_image(self):
        joins = runtime_joins()
        self.assertGreater(len(joins), 8, "the scan found the runtime paths")
        srcs = copied()
        missing = []
        for f, line, lits, complete in joins:
            if not lits:
                continue
            path = "/".join(lits)
            if path in NOT_IN_IMAGE:
                continue
            if complete:
                if not in_image(path, srcs):
                    missing.append(f"{f}:{line} {path}")
            elif not any(s.startswith(path + "/") or in_image(path, srcs) for s in srcs):
                missing.append(f"{f}:{line} {path}/…")
        self.assertEqual(missing, [], "read at run time but not copied into the image")

    def test_the_image_ships_no_dev_tools(self):
        # tools/ holds contributor scripts (generate.py, vendor_js.py fetches npm tarballs, layout_check.py drives
        # Chrome): run from a clone, never read at run time, so the image leaves them out
        self.assertFalse([s for s in copied() if s.split("/")[0] in ("tools", "dev", "tests", "docs")])
        rules = ignore_rules()
        for p in ("tools/generate.py", "tools/vendor_js.py", "tools/layout_check.py", "tools/import_corpus.py",
                  "tools/make_demo_posters.py"):
            self.assertTrue(ignored(p, rules), p)
        self.assertEqual([f"{f}:{line}" for f, line, lits, _ in runtime_joins() if lits and lits[0] == "tools"], [])
        for f in RUNTIME + ("arrtool_main.py", "statedb.py"):
            src = _testenv.source_text(os.path.join(ROOT, f))
            self.assertNotRegex(src, r"(?m)^\s*(?:import tools\b|from tools\b)", f)

    def test_nothing_reads_tests_or_docs_at_run_time(self):
        bad = [f"{f}:{line} {'/'.join(lits)}" for f, line, lits, _ in runtime_joins()
               if lits and lits[0] in ("tests", "docs", "private", "deploy")]
        self.assertEqual(bad, [])

    def test_named_runtime_files_are_in_the_image(self):
        rel = lambda p: os.path.relpath(p, S.HERE).replace(os.sep, "/")  # noqa: E731
        want = [rel(S.SAMPLES_PATH), rel(S.IMAGE_TIERS), rel(S.FONT_FILE), rel(S.FONT_REST_FILE)]
        # the stylesheet's parts (service.load_css)
        want += [rel(os.path.join(S.CSS_DIR, n)) for n in S.css_files()]
        want += [rel(os.path.join(S.CSS_DIR, "light", n)) for n in os.listdir(os.path.join(S.CSS_DIR, "light"))]
        want += ["config/" + v[0] for v in S.SETUP_SNIPPETS.values()]
        want += ["unraid/" + n for n in ("icon.svg", "icon.png", "logo.svg")]
        want += [rel(p) for p in _testenv.service_files()]          # service.py and its parts (1.1.0 split)
        import arrtool as T
        want += ["data/" + n for n in (T.MALWARE_PATTERNS_FILE, T.TRASH_FORMATS_FILE, T.TRASH_IDS)]
        srcs = copied()
        for p in want:
            self.assertTrue(in_image(p, srcs), p)
        for p in want:
            if p not in (rel(S.FONT_FILE), rel(S.FONT_REST_FILE)):                  # the font is optional (a reviewed commit adds it)
                self.assertTrue(os.path.exists(os.path.join(ROOT, p)), p)

    def test_setup_snippets_render_from_the_image_files(self):
        # each Integrations snippet reads a shipped example: none comes back empty
        for kind in S.SETUP_SNIPPETS:
            self.assertTrue(S.setup_snippet(kind), kind)


if __name__ == "__main__":
    unittest.main()
