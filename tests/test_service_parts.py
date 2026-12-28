"""1.1.0 file split: service.py's code lives in service_parts/, one file per area, run in a fixed order into
service.py's own namespace (service._load_part). It must stay one module: `import service as S`, `S.X`,
mock.patch("service.X") and pickles reach every part's code as before. Checks:

- the parts on disk are the ones service.py loads, in their file-name order;
- every function and method a part defines looks its names up in the service module itself (so a patch of service.X
  reaches it), is named `service.X`, and its code names its own part file (tracebacks, coverage, inspect);
- the joined module has no name defined nowhere and no unused import of service.py: ruff checks each file alone and
  can't see across them (ruff.toml turns F821 / F401 off for these files only, and F811 for service.py), so this test
  does it, as pyflakes would on the one module (symtable: Python's own scopes);
- service.py holds only its imports, the loader and the _load_part lines: new code goes in a part;
- the image copies the parts and compiles them (each loads from its .pyc, as an import does);
- no test reads service.py alone for the service's source: tests read _testenv.service_source() and friends.
Offline. Run: python3 -m unittest tests.test_service_parts -v"""
import ast, builtins, glob, inspect, os, pickle, re, symtable, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_image_files as IF  # noqa: E402

PARTS_DIR = os.path.join(ROOT, "service_parts")
MODULE_NAMES = {"__name__", "__file__", "__doc__", "__builtins__", "__spec__", "__loader__", "__package__",
                "__cached__"}


def _tables(t):
    yield t
    for c in t.get_children():
        yield from _tables(c)


def undefined_names(src):
    """names the module's code reads that nothing in it binds and that aren't builtins (pyflakes' F821, on scopes as
    Python itself builds them)"""
    top = symtable.symtable(src, "service", "exec")
    bound = {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported()}
    for t in _tables(top):
        # `global X` in a function, then X = ...: binds X in the module too
        bound |= {s.get_name() for s in t.get_symbols() if s.is_declared_global() and s.is_assigned()}
    known = bound | set(dir(builtins)) | MODULE_NAMES
    bad = set()
    for t in _tables(top):
        for s in t.get_symbols():
            if not s.is_referenced() or s.get_name() in known:
                continue
            if t is top or s.is_global():
                bad.add(s.get_name())
    return bad


def unused_imports(stub_src, joined_src):
    """service.py's imports nothing in the joined module uses (pyflakes' F401): `import a` needs a read of a, `import
    a.b` a read of a.b"""
    tree = ast.parse(joined_src)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    attrs = {(n.value.id, n.attr) for n in ast.walk(tree) if isinstance(n, ast.Attribute)
             and isinstance(n.value, ast.Name)}
    bad = []
    for n in ast.parse(stub_src).body:
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.asname:
                    ok = a.asname in names
                elif "." in a.name:
                    head, sub = a.name.split(".")[:2]
                    ok = (head, sub) in attrs
                else:
                    ok = a.name in names
                if not ok:
                    bad.append(a.asname or a.name)
        elif isinstance(n, ast.ImportFrom):
            bad += [a.asname or a.name for a in n.names if (a.asname or a.name) not in names]
    return bad


def _functions():
    """(qualname, function) for every module-level function and every method of a module-level class in service"""
    for k, v in vars(S).items():
        if inspect.isfunction(v) and v.__module__ == S.__name__:
            yield k, inspect.unwrap(v)           # a decorated one: the function under the wrapper
        elif inspect.isclass(v) and v.__module__ == S.__name__:
            for m, f in vars(v).items():
                f = inspect.unwrap(getattr(f, "__func__", f)) if callable(getattr(f, "__func__", f)) else f
                if inspect.isfunction(f) and f.__module__ == S.__name__:     # not a helper borrowed from arrtool
                    yield f"{k}.{m}", f


class PartsAreLoaded(unittest.TestCase):
    def test_the_parts_on_disk_are_the_loaded_ones_in_name_order(self):
        on_disk = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(PARTS_DIR, "*.py")))
        loaded = _testenv.service_parts()
        self.assertTrue(loaded)
        self.assertEqual(loaded, on_disk)                # none left out, none loaded twice, in file-name order
        self.assertEqual(len(set(loaded)), len(loaded))
        for n in loaded:
            self.assertRegex(n, r"^\d\d_[a-z0-9_]+\Z")

    def test_the_joined_source_is_one_valid_module(self):
        src = _testenv.service_source()
        ast.parse(src)
        self.assertNotRegex(src, r'(?m)^_load_part\(')
        self.assertIn("class Service(PushRetry):", src)
        self.assertIn("class Handler(", src)

    def test_no_part_starts_inside_a_statement(self):
        for p in _testenv.service_files()[1:]:
            ast.parse(_testenv.read(p), p)


    def test_service_py_holds_only_the_loader(self):
        tree = ast.parse(_testenv.read(_testenv.SERVICE_PY))
        kinds = []
        for n in tree.body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and n is tree.body[0]:
                continue                                                     # the module docstring
            kinds.append(ast.unparse(n).split("\n")[0] if hasattr(ast, "unparse") else type(n).__name__)
        want = ["if __name__ == '__main__' and sys.version_info < (3, 14):",      # 1.1.5: an old Python, before any part
                "if __name__ == '__main__' and hasattr(signal, 'pthread_sigmask'):",     # 1.1.6: a stop waits for main()
                "HERE = os.path.dirname(os.path.abspath(__file__))", "sys.path.insert(0, HERE)",
                "def _load_part(name):"] + [f"_load_part('{n}')" for n in _testenv.service_parts()] + [
                "if __name__ == '__main__':"]
        if hasattr(ast, "unparse"):
            self.assertEqual(kinds, want)
        else:
            self.assertEqual(len(kinds), len(want))


class OneModule(unittest.TestCase):
    def test_every_function_looks_up_its_names_in_the_service_module(self):
        files = {os.path.realpath(p) for p in _testenv.service_files()}
        seen = set()
        n = 0
        for name, fn in _functions():
            n += 1
            self.assertTrue(fn.__globals__ is vars(S), name)
            self.assertEqual(fn.__module__, "service", name)
            path = os.path.realpath(fn.__code__.co_filename)
            self.assertIn(path, files, name)
            seen.add(path)
        self.assertGreater(n, 1000)
        # every part defines some of them, and names itself in their code (tracebacks name the part's file and line)
        self.assertEqual(seen - {os.path.realpath(_testenv.SERVICE_PY)},
                         {os.path.realpath(p) for p in _testenv.service_files()[1:]})

    def test_a_patch_of_service_x_reaches_part_code(self):
        with mock.patch("service.css_bytes", return_value=(b"", "patched1234")):
            self.assertEqual(S.css_href(), "/ui/site.patched1234.css")
        with mock.patch.object(S, "_e", lambda v: "E!"):
            self.assertEqual(S.Html.__module__, "service")
            self.assertIn("E!", S.error_html(S.ErrorWords("k", "head", "", "", "")))

    def test_classes_pickle_by_their_service_name(self):
        x = pickle.loads(pickle.dumps(S.Html("<b>x</b>")))
        self.assertIs(type(x), S.Html)
        self.assertEqual(x, "<b>x</b>")

    def test_inspect_reads_a_function_from_its_part(self):
        src = inspect.getsource(S.Service.run_apply)
        self.assertTrue(src.lstrip().startswith("def run_apply("))
        self.assertIn("class Service(PushRetry):", _testenv.getsource(S.Service).split("\n")[0])
        self.assertTrue(_testenv.getsource(S.Handler).startswith("class Handler("))

    def test_the_joined_module_defines_every_name_it_reads(self):
        self.assertEqual(undefined_names(_testenv.service_source()), set())

    def test_the_check_sees_an_undefined_name(self):
        self.assertEqual(undefined_names("import os\nA = 1\ndef f():\n    return os, A, B, len\n"), {"B"})
        self.assertEqual(undefined_names("class C:\n    x = D\n"), {"D"})
        self.assertEqual(undefined_names("def f():\n    global G\n    G = 1\ndef g():\n    return G\n"), set())
        self.assertEqual(undefined_names("x = [y for y in range(3)]\nz = q\n"), {"q"})

    def test_every_import_of_service_py_is_used(self):
        self.assertEqual(unused_imports(_testenv.read(_testenv.SERVICE_PY), _testenv.service_source()), [])

    def test_the_check_sees_an_unused_import(self):
        self.assertEqual(unused_imports("import os, re, urllib.parse\n", "import os, re, urllib.parse\nos.sep\n"
                                        "urllib.request.urlopen\n"), ["re", "urllib.parse"])

    def test_ruff_skips_only_these_rules_on_these_files(self):
        # the whole file, read as TOML's simple subset it uses: every key of every table, exactly. A broader skip
        # ("*" = ["F"], an `ignore` or `extend-ignore`, a new table) fails here, so pyflakes can't be turned off for
        # runtime code unnoticed
        self.assertEqual(ruff_conf(_testenv.read(os.path.join(ROOT, "ruff.toml"))), {
            "": {"target-version": "py314"},
            "lint": {"select": ["E9", "F"]},
            "lint.per-file-ignores": {"tests/*": ["F401", "F541", "F841"],
                                      "arrtool_parts/*": ["F821"],
                                      "arrtool.py": ["F401", "F821"],
                                      "service.py": ["F401", "F811", "F821"],
                                      "service_parts/*": ["F821"]}})

    def test_the_ruff_reader_sees_a_new_line(self):
        base = '[lint]\nselect = ["E9", "F"]\n[lint.per-file-ignores]\n"tests/*" = ["F401"]  # why\n'
        self.assertEqual(ruff_conf(base)["lint.per-file-ignores"], {"tests/*": ["F401"]})
        self.assertEqual(ruff_conf(base + '"*" = ["F"]\n')["lint.per-file-ignores"]["*"], ["F"])
        self.assertEqual(ruff_conf(base + "[lint.extra]\nignore = ['F']\n")["lint.extra"], {"ignore": ["F"]})
        with self.assertRaises(ValueError):
            ruff_conf(base + "ignore = [\n  'F',\n]\n")       # a value over several lines: not read, so refused


def ruff_conf(text):
    """ruff.toml as {table: {key: value}} ("" for the top): one `key = value` a line, the value a JSON-style string
    or list of strings (single quotes allowed), comments dropped. Anything else raises ValueError"""
    import json
    out, table = {"": {}}, ""
    for raw in text.splitlines():
        line = re.sub(r"\s+#[^\"']*\Z", "", raw).strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(r"\[([A-Za-z0-9_.-]+)\]", line)
        if m:
            table = m.group(1)
            out.setdefault(table, {})
            continue
        m = re.fullmatch(r"""("[^"]+"|[A-Za-z0-9_-]+)\s*=\s*(.+)""", line)
        if not m:
            raise ValueError(raw)
        key = m.group(1).strip('"')
        try:
            val = json.loads(m.group(2).replace("'", '"'))
        except ValueError:
            raise ValueError(raw) from None
        if key in out[table]:
            raise ValueError(raw)
        out[table][key] = val
    return out


class InTheImage(unittest.TestCase):
    def test_the_image_copies_and_compiles_the_parts(self):
        df = _testenv.read(os.path.join(ROOT, "Dockerfile"))
        self.assertIn("COPY service_parts/ ./service_parts/", df.splitlines())
        comp = next(ln for ln in df.splitlines() if "py_compile" in ln)
        self.assertIn("/app/service_parts/*.py", comp.split())
        rules, srcs = IF.ignore_rules(), IF.copied()
        for p in _testenv.service_files():
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            self.assertTrue(IF.in_image(rel, srcs), rel)
            self.assertFalse(IF.ignored(rel, rules), rel)


# a test reading service.py alone would see only the loader: these read the service's source some other way
READS_SERVICE_PY = (
    re.compile(r'(?<!source_text\()os\.path\.join\([^()]*"service\.py"\)'),
    re.compile(r'(?:open|read)\(S\.__file__'),
    re.compile(r'inspect\.getsource\(S(?:\.[A-Z]\w*)?\)'),
)


class TestsReadTheJoinedSource(unittest.TestCase):
    def test_no_test_reads_service_py_alone(self):
        bad = []
        for f in sorted(glob.glob(os.path.join(HERE, "*.py"))):
            if os.path.basename(f) in ("_testenv.py", "test_service_parts.py"):
                continue
            for i, ln in enumerate(_testenv.read(f).splitlines(), 1):
                if any(rx.search(ln) for rx in READS_SERVICE_PY):
                    bad.append(f"{os.path.basename(f)}:{i}: {ln.strip()}")
        self.assertEqual(bad, [], "read _testenv.service_source() (or source_text / getsource / service_files)")

    def test_the_scan_sees_each_way(self):
        for ln in ('open(os.path.join(ROOT, "service.py"))', "_testenv.read(S.__file__)", "inspect.getsource(S)",
                   "inspect.getsource(S.Service)", 'read(os.path.join(HERE, "..", "service.py"))'):
            self.assertTrue(any(rx.search(ln) for rx in READS_SERVICE_PY), ln)
        for ln in ("inspect.getsource(S.Service.run_apply)", 'source_text(os.path.join(ROOT, "service.py"))',
                   "inspect.getsource(S.render)", "os.path.abspath(S.__file__)"):
            self.assertFalse(any(rx.search(ln) for rx in READS_SERVICE_PY), ln)


if __name__ == "__main__":
    unittest.main()
