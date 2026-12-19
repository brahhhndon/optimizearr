"""arrtool is one module in several files (1.1.0): arrtool.py runs each part in arrtool_parts/, in PARTS order, into
its own namespace. These checks keep it one module:

- every part is listed, loaded, and its functions look their names up in arrtool itself, so `arrtool.X` and
  mock.patch("arrtool.X") reach every call inside the parts (as modules of their own they would not, and a write
  test whose patch missed could send for real);
- every name a part uses is defined in some part, arrtool.py or the builtins, and every import in arrtool.py is used
  (ruff can't see across the files: ruff.toml leaves F821 to this test for the parts, and F401 for arrtool.py);
- PARTS_SHA256 is the parts' sha, so arrtool.py's own sha (tool_info, a plan's fingerprint) changes with any part;
- the image copies the parts and compiles them, and arrtool loads them from their .pyc without compiling.
Run: python3 -m unittest tests.test_arrtool_parts -v"""
import builtins
import hashlib
import inspect
import os
import subprocess
import symtable
import sys
import tempfile
import shutil
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

MODULE_NAMES = {"__name__", "__doc__", "__file__", "__spec__", "__loader__", "__package__", "__builtins__",
                "__cached__", "__annotations__"}


def parts_sha():
    h = hashlib.sha256()
    for p in T.PART_FILES:
        with open(p, "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()


def global_names(src):
    """-> ({names bound at module level, or by `global` in a function}, {names looked up as globals: scope seen in},
    {names a module-level import binds}) for one module's source"""
    defined, used, imported = set(), {}, set()

    def walk(t):
        top = t.get_type() == "module"
        for s in t.get_symbols():
            n = s.get_name()
            if top:
                if s.is_assigned() or s.is_imported() or s.is_namespace():
                    defined.add(n)
                if s.is_imported():
                    imported.add(n)
                if s.is_referenced():
                    used.setdefault(n, "<module>")
            else:
                if s.is_declared_global() and s.is_assigned():
                    defined.add(n)
                if s.is_referenced() and s.is_global():
                    used.setdefault(n, t.get_name())
        for c in t.get_children():
            walk(c)
    walk(symtable.symtable(src, "arrtool", "exec"))
    return defined, used, imported


def undefined_names(src):
    defined, used, _ = global_names(src)
    known = defined | set(dir(builtins)) | MODULE_NAMES
    return sorted(f"{n} (in {where})" for n, where in used.items() if n not in known)


def functions_of(v):
    """the plain functions a module-level value carries: itself, or a class's methods (static, class and property
    ones unwrapped, and a decorated one's own: contextmanager, lru_cache)"""
    if callable(v) and hasattr(v, "__wrapped__"):
        v = inspect.unwrap(v)
    if isinstance(v, types.FunctionType):
        return [v]
    out = []
    if isinstance(v, type) and v.__module__ == T.__name__:
        for x in vars(v).values():
            if isinstance(x, (staticmethod, classmethod)):
                x = x.__func__
            if callable(x) and hasattr(x, "__wrapped__"):
                x = inspect.unwrap(x)
            if isinstance(x, property):
                out += [f for f in (x.fget, x.fset, x.fdel) if isinstance(f, types.FunctionType)]
            elif isinstance(x, types.FunctionType):
                out.append(x)
    return out


class OneModule(unittest.TestCase):
    def test_every_part_on_disk_is_listed_once_and_loaded_in_order(self):
        on_disk = sorted(f[:-3] for f in os.listdir(T.PARTS_DIR) if f.endswith(".py"))
        self.assertEqual(sorted(T.PARTS), on_disk)
        self.assertEqual(len(set(T.PARTS)), len(T.PARTS))
        self.assertEqual(T.PART_FILES, tuple(os.path.join(T.PARTS_DIR, p + ".py") for p in T.PARTS))
        self.assertEqual(os.path.abspath(T.PARTS_DIR), os.path.join(ROOT, "arrtool_parts"))
        self.assertIn("gates", T.PARTS)        # the write gates, the version gate and protect mode's refusals

    def test_the_gates_are_in_their_own_part(self):
        gates = os.path.join(T.PARTS_DIR, "gates.py")
        for fn in (T.version_gate, T.report_only_gate, T.Client._req, T.Client.__init__, T.journaled_write,
                   T.Journal.write):
            self.assertEqual(os.path.abspath(fn.__code__.co_filename), gates, fn.__qualname__)

    def test_every_function_looks_its_names_up_in_arrtool(self):
        files = set()
        n = 0
        for k, v in list(vars(T).items()):
            if k == "_settle_sleep":           # tests/_testenv.py lays a no-wait lambda on it while a test runs
                continue
            for f in functions_of(v):
                self.assertTrue(f.__globals__ is vars(T), f.__qualname__)
                files.add(os.path.abspath(f.__code__.co_filename))
                n += 1
        self.assertGreater(n, 1500)
        self.assertEqual(files, {os.path.abspath(T.__file__)} | {os.path.abspath(p) for p in T.PART_FILES})

    def test_a_patch_of_arrtool_reaches_a_write_inside_a_part(self):
        # Client._req (gates.py) calls report_only_gate before it journals or sends: a patch of arrtool's name is
        # the one it meets, and the patched gate stops the write before _send
        cli = _testenv.offline_client("http://radarr.test:7878", "testkey-parts", "radarr", "radarr", False)
        with mock.patch("arrtool.report_only_gate", side_effect=T.Abort("the patched gate")) as gate:
            with self.assertRaises(T.Abort) as e:
                cli.put("/customformat/1", {"id": 1})
        self.assertEqual(str(e.exception), "the patched gate")
        gate.assert_called_once()
        # and the other way: a name arrtool.py defines (die), patched, is what a part's function calls
        with mock.patch.dict(T.REPORT_ONLY, {"on": True}), \
                mock.patch.object(T, "die", side_effect=RuntimeError("patched die")):
            with self.assertRaises(RuntimeError):
                T.report_only_gate("PUT /x")

    def test_the_parts_sha_is_current(self):
        sha = parts_sha()
        self.assertEqual(T.PARTS_SHA256, sha, f'a part changed: set PARTS_SHA256 = "{sha}" in arrtool.py')
        with open(T.__file__, encoding="utf-8") as fh:
            self.assertIn(f'\nPARTS_SHA256 = "{sha}"\n', fh.read())    # in arrtool.py's text: its own sha moves


class PartsHash(unittest.TestCase):
    """code review 1.1.0 (arrtool 1): arrtool refuses to run parts that don't match PARTS_SHA256, so arrtool.py's own
    sha (tool_info, a plan's fingerprint, the verify stamp) covers every part. Each case runs a copy of the tool in a
    child process"""

    def copy_tool(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for f in ("arrtool.py", "arrtool_main.py", "statedb.py"):
            shutil.copy(os.path.join(ROOT, f), d)
        shutil.copytree(T.PARTS_DIR, os.path.join(d, "arrtool_parts"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        return d

    def run_tool(self, d, *argv):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable] + list(argv), cwd=d, env=env, capture_output=True, text=True,
                              timeout=120)

    def edit_part(self, d):
        path = os.path.join(d, "arrtool_parts", "gates.py")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n# edited by hand\n")

    def test_a_changed_part_refuses_to_run(self):
        d = self.copy_tool()
        r = self.run_tool(d, "-c", "import arrtool; print(arrtool.VERSION)")
        self.assertEqual(r.returncode, 0, r.stderr)          # the copy as shipped runs
        self.edit_part(d)
        for argv in (("arrtool.py", "--help"), ("arrtool_main.py", "--help")):
            r = self.run_tool(d, *argv)
            # code review 2 (H2): 3, "failed", from both entry points: never 1, which drift and groups-report use
            # for "found something" (the service starts every job through arrtool_main.py)
            self.assertEqual(r.returncode, 3, (argv, r.stderr))
            self.assertIn("Optimizearr can't start: the files in arrtool_parts/ don't match this arrtool.py", r.stderr)
            self.assertNotIn("usage", r.stdout.lower())
            # the owner's sentence is the last line, as STOP: (the page's job summary), the developer's hint above
            last = r.stderr.strip().splitlines()[-1]
            self.assertTrue(last.startswith("STOP: Optimizearr can't start: the files"), last)
            self.assertIn("Install the whole release again", last)
            self.assertNotIn("Developers", last)
        r = self.run_tool(d, "-c", "import arrtool")           # the service imports it: the import fails too
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ImportError: Optimizearr can't start", r.stderr)
        # the message names the value a developer sets after editing a part
        h = hashlib.sha256()
        for p in T.PARTS:
            with open(os.path.join(d, "arrtool_parts", p + ".py"), "rb") as fh:
                h.update(fh.read())
        self.assertIn(f'PARTS_SHA256 = "{h.hexdigest()}"', r.stderr)

    def test_any_import_failure_exits_3_with_one_stop_line(self):
        """code review 2 (H2): arrtool_main.py's import failing for any other reason (statedb missing, a part that
        can't be read) is a failed start too: exit 3 and one STOP line last, never Python's exit 1"""
        d = self.copy_tool()
        os.remove(os.path.join(d, "statedb.py"))
        r = self.run_tool(d, "arrtool_main.py", "--help")
        self.assertEqual(r.returncode, 3, r.stderr)
        last = r.stderr.strip().splitlines()[-1]
        self.assertTrue(last.startswith("STOP: Optimizearr can't start: ModuleNotFoundError"), last)
        self.assertIn("Install the whole release again", last)
        self.assertNotIn("usage", r.stdout.lower())

    def test_the_tool_sha_changes_when_a_part_does(self):
        d = self.copy_tool()
        probe = "import arrtool; print(arrtool.sha256_file(arrtool.TOOL_PATH))"
        before = self.run_tool(d, "-c", probe)
        self.assertEqual(before.returncode, 0, before.stderr)
        self.edit_part(d)
        h = hashlib.sha256()
        for p in T.PARTS:
            with open(os.path.join(d, "arrtool_parts", p + ".py"), "rb") as fh:
                h.update(fh.read())
        tool = os.path.join(d, "arrtool.py")
        with open(tool, encoding="utf-8") as fh:
            src = fh.read()
        with open(tool, "w", encoding="utf-8") as fh:
            fh.write(src.replace(f'PARTS_SHA256 = "{T.PARTS_SHA256}"', f'PARTS_SHA256 = "{h.hexdigest()}"'))
        after = self.run_tool(d, "-c", probe)
        self.assertEqual(after.returncode, 0, after.stderr)      # the constant set: it runs again
        self.assertNotEqual(before.stdout.strip(), after.stdout.strip())

    def test_the_check_is_in_the_loader(self):
        src = inspect.getsource(T._load_parts)
        self.assertLess(src.index("parts_sha256()"), src.index("exec("))     # hashed before any part runs
        self.assertEqual(T.parts_sha256(), T.PARTS_SHA256)


class Names(unittest.TestCase):
    """ruff's F821 (an undefined name) and F401 (an unused import), across all of arrtool's files"""

    def test_every_name_used_is_defined_in_some_part(self):
        self.assertEqual(undefined_names(_testenv.arrtool_source()), [])

    def test_every_import_in_arrtool_py_is_used(self):
        with open(T.__file__, encoding="utf-8") as fh:
            _, _, imported = global_names(fh.read())
        _, used, _ = global_names(_testenv.arrtool_source())
        self.assertGreater(len(imported), 20)
        self.assertEqual(sorted(n for n in imported if n not in used), [])

    def test_the_check_sees_an_undefined_name(self):
        src = ("import os\nX = 1\n\n\ndef f():\n    global G\n    G = 2\n    return X + Y + os.sep + len('')\n\n\n"
               "class C:\n    a = 1\n    b = a + Z\n\n    def m(self):\n        return [W for _ in ()] + [G]\n")
        self.assertEqual([x.split()[0] for x in undefined_names(src)], ["W", "Y", "Z"])
        self.assertEqual(undefined_names("def f():\n    return __file__ + __doc__\n"), [])

    def test_each_part_on_its_own_would_miss_names(self):
        # why the check runs on the joined source: a part alone uses names only the others define
        with open(os.path.join(T.PARTS_DIR, "gates.py"), encoding="utf-8") as fh:
            self.assertIn("die (in report_only_gate)", undefined_names(fh.read()))


class Image(unittest.TestCase):
    def test_the_image_copies_and_compiles_the_parts(self):
        df = _testenv.read(os.path.join(ROOT, "Dockerfile")).splitlines()
        self.assertIn("COPY arrtool_parts/ ./arrtool_parts/", df)
        comp = next(ln for ln in df if "py_compile" in ln)
        self.assertIn("/app/arrtool.py /app/arrtool_parts/*.py", comp)

    def test_the_parts_load_from_their_pyc(self):
        # in a child with its own bytecode cache: once compiled (as the image's build does), importing arrtool
        # compiles no part again; with an empty cache it compiles each part (so the count does see compiles)
        cache = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, cache, True)
        env = dict(os.environ, PYTHONPYCACHEPREFIX=cache, PYTHONDONTWRITEBYTECODE="1")
        probe = ("import builtins, sys\nseen = []\nreal = builtins.compile\n"
                 "def counting(src, path, *a, **k):\n"
                 "    if 'arrtool_parts' in str(path):\n        seen.append(path)\n"
                 "    return real(src, path, *a, **k)\n"
                 "builtins.compile = counting\nsys.path.insert(0, sys.argv[1])\nimport arrtool\n"
                 "print(len(seen), len(arrtool.PARTS))\n")

        def compiles():
            r = subprocess.run([sys.executable, "-c", probe, ROOT], env=env, cwd=ROOT, capture_output=True, text=True,
                               timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            return [int(x) for x in r.stdout.split()]

        n_parts = len(T.PARTS)
        self.assertEqual(compiles(), [n_parts, n_parts])          # nothing cached: each part compiled
        r = subprocess.run([sys.executable, "-m", "py_compile"] + list(T.PART_FILES), env=env, cwd=ROOT,
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(compiles(), [0, n_parts])                # compiled once: loaded from the .pyc


if __name__ == "__main__":
    unittest.main()
