"""arrtool is one module in several files (1.1.0): arrtool.py runs each part in arrtool_parts/, in PARTS order, into
its own namespace. These checks keep it one module:

- every part is listed, loaded, and its functions look their names up in arrtool itself, so `arrtool.X` and
  mock.patch("arrtool.X") reach every call inside the parts (as modules of their own they would not, and a write
  test whose patch missed could send for real);
- every name a part uses is defined in some part, arrtool.py or the builtins, and every import in arrtool.py is used
  (ruff can't see across the files: ruff.toml leaves F821 to this test for the parts, and F401 for arrtool.py);
- the fingerprint (tool_info, a plan's, the verify stamp) changes with any part, and an installed copy whose parts
  don't match PARTS_SHA256 refuses to start; a git checkout works the number out itself;
- the image copies the parts and compiles them, and arrtool loads them from their .pyc without compiling.
Run: python3 -m unittest tests.test_arrtool_parts -v"""
import builtins
import hashlib
import inspect
import os
import re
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
sys.path.insert(0, os.path.join(ROOT, "tools"))
import release  # noqa: E402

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

    def test_the_running_parts_sha_is_the_parts(self):
        self.assertEqual(T.PARTS_SHA, parts_sha())
        with open(T.__file__, encoding="utf-8") as fh:
            self.assertRegex(fh.read(), r'(?m)^PARTS_SHA256 = "[0-9a-f]{64}"$')     # set at release (tools/release.py)


class PartsHash(unittest.TestCase):
    """an installed copy (no .git: the image, a downloaded release) refuses to run parts that don't match
    PARTS_SHA256 (code review 1.1.0, arrtool 1); a git checkout works the number out at start. In both the fingerprint
    covers every part. Each case runs a copy of the tool in a child process"""

    def copy_tool(self, sha=None):
        """an installed copy, PARTS_SHA256 set as a release sets it, or to sha; without statedb.py, which only the service reads (1.3.0)"""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        for f in ("arrtool.py", "arrtool_main.py"):
            shutil.copy(os.path.join(ROOT, f), d)
        shutil.copytree(T.PARTS_DIR, os.path.join(d, "arrtool_parts"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        release.set_parts(d)
        if sha is not None:
            tool = os.path.join(d, "arrtool.py")
            src = _testenv.read(tool)
            self.assertIn(f'PARTS_SHA256 = "{T.PARTS_SHA}"', src)
            with open(tool, "w", encoding="utf-8") as fh:
                fh.write(src.replace(f'PARTS_SHA256 = "{T.PARTS_SHA}"', f'PARTS_SHA256 = "{sha}"'))
        return d

    def checkout(self, d):
        """d becomes the top of a git checkout"""
        subprocess.run(["git", "init", "-q", d], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def run_tool(self, d, *argv):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable] + list(argv), cwd=d, env=env, capture_output=True, text=True,
                              timeout=120)

    def edit_part(self, d):
        path = os.path.join(d, "arrtool_parts", "gates.py")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n# edited by hand\n")

    def refuses(self, d):
        """both entry points stop with 3 and say what to do, and an import (the service's) fails -> the last stderr"""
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
        return r.stderr

    def fingerprint(self, d):
        r = self.run_tool(d, "-c", "import arrtool; print(arrtool.tool_sha256(), arrtool.PARTS_SHA)")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split()

    def test_an_installed_copy_with_a_changed_part_refuses_to_run(self):
        d = self.copy_tool()
        self.assertEqual(self.fingerprint(d)[1], T.PARTS_SHA)          # the copy as released runs
        self.edit_part(d)
        # the message names the value the release script sets
        self.assertIn(f'PARTS_SHA256 = "{release.parts_sha(d)}"', self.refuses(d))
        os.remove(os.path.join(d, "arrtool_parts", "gates.py"))        # a part missing: no start either
        self.assertNotEqual(self.run_tool(d, "arrtool_main.py", "--help").returncode, 0)

    def test_an_installed_copy_with_a_wrong_or_empty_number_refuses_to_run(self):
        """the parts are whole; only the number is wrong (a release made without tools/release.py), or unset"""
        for sha in ("0" * 64, ""):
            self.refuses(self.copy_tool(sha))

    def test_a_git_checkout_works_the_number_out(self):
        for sha in (None, "0" * 64, ""):
            d = self.copy_tool(sha)
            self.checkout(d)
            before = self.fingerprint(d)
            self.assertEqual(before[1], T.PARTS_SHA)
            self.edit_part(d)
            self.assertEqual(self.run_tool(d, "arrtool_main.py", "--help").returncode, 0)
            after = self.fingerprint(d)
            self.assertEqual(after[1], release.parts_sha(d))
            self.assertNotEqual(before[0], after[0])     # a plan made before the edit is refused, with no number set
        shutil.rmtree(os.path.join(d, ".git"))           # the same files as an install: refused
        self.refuses(d)

    def test_a_worktree_is_a_checkout(self):
        d, main = self.copy_tool("0" * 64), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, main, True)
        gitdir = os.path.join(main, "worktrees", "x")
        os.makedirs(gitdir)
        with open(os.path.join(d, ".git"), "w") as fh:
            fh.write(f"gitdir: {gitdir}\n")
        self.refuses(d)                                  # it names a folder that is no git folder
        with open(os.path.join(gitdir, "HEAD"), "w") as fh:
            fh.write("ref: refs/heads/x\n")
        self.fingerprint(d)

    def test_only_a_real_git_folder_of_its_own_counts(self):
        """anything short of a checkout's own .git is an install, and refuses"""
        def empty_dir(d):
            os.makedirs(os.path.join(d, ".git"))

        def empty_file(d):
            open(os.path.join(d, ".git"), "w").close()

        def binary_file(d):
            with open(os.path.join(d, ".git"), "wb") as fh:
                fh.write(b"gitdir: \xff\xfe\0")

        def head_only(d):
            empty_dir(d)
            with open(os.path.join(d, ".git", "HEAD"), "w") as fh:
                fh.write("ref: refs/heads/main\n")

        for make in (empty_dir, empty_file, binary_file, head_only):
            d = self.copy_tool("0" * 64)
            make(d)
            self.assertFalse(T.git_checkout(d), make.__name__)
        self.refuses(d)
        top = tempfile.mkdtemp()                         # an install kept inside someone's own repository
        self.addCleanup(shutil.rmtree, top, True)
        self.checkout(top)
        d = os.path.join(top, "app")
        shutil.copytree(self.copy_tool("0" * 64), d)
        self.assertTrue(T.git_checkout(top))
        self.refuses(d)

    def test_any_import_failure_exits_3_with_one_stop_line(self):
        """code review 2 (H2): arrtool_main.py's import failing for any other reason (arrtool.py missing, a part that
        can't be read) is a failed start too: exit 3 and one STOP line last, never Python's exit 1"""
        d = self.copy_tool()
        os.remove(os.path.join(d, "arrtool.py"))
        r = self.run_tool(d, "arrtool_main.py", "--help")
        self.assertEqual(r.returncode, 3, r.stderr)
        last = r.stderr.strip().splitlines()[-1]
        self.assertTrue(last.startswith("STOP: Optimizearr can't start: ModuleNotFoundError"), last)
        self.assertIn("Install the whole release again", last)
        self.assertNotIn("usage", r.stdout.lower())

    def test_a_release_has_one_fingerprint_installed_or_checked_out(self):
        d = self.copy_tool()
        installed = self.fingerprint(d)
        self.assertEqual(installed[0], T.sha256_file(os.path.join(d, "arrtool.py")))    # as every version before
        self.checkout(d)
        self.assertEqual(self.fingerprint(d), installed)
        self.edit_part(d)
        release.set_parts(d)                             # the next release: another number
        self.assertNotEqual(self.fingerprint(d)[0], installed[0])

    def test_the_plan_and_the_verify_stamp_use_the_fingerprint(self):
        """a plan made by other parts is refused, and the upgrade search waits for a new config check, with
        arrtool.py itself unchanged (tool_info, desired_hash, desired_hash_parts)"""
        m = types.SimpleNamespace(d={}, c={}, o={}, rank_moves=None, moves_path=None, data_path=T.TOOL_PATH,
                                  config_path=T.TOOL_PATH, overlay_path=T.TOOL_PATH)
        def seen():
            return T.Model.tool_info(m)["sha"], T.desired_hash(m), T.desired_hash_parts(m)["tool"]
        before = seen()
        plan = {"tool": T.Model.tool_info(m), "desired_hash": T.desired_hash(m)}
        m.tool_info = lambda: T.Model.tool_info(m)
        self.assertEqual(T.plan_stale_part(plan, m), "")
        with mock.patch.object(T, "PARTS_SHA", "0" * 64):
            for a, b in zip(before, seen()):
                self.assertNotEqual(a, b)
            self.assertEqual(T.plan_stale_part(plan, m), "tool")

    def test_the_check_is_in_the_loader(self):
        src = inspect.getsource(T._load_parts)
        self.assertLess(src.index("parts_sha256()"), src.index("exec("))     # hashed before any part runs
        self.assertLess(src.index("raise ImportError"), src.index("exec("))
        self.assertEqual(T.parts_sha256(), T.PARTS_SHA)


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

    def test_what_the_image_holds_starts_only_with_the_number_set(self):
        """the files the Dockerfile copies, in a folder with no .git, as /app is: released, both programs start and the
        page's module loads; with the number not set, or a part of either program broken, the import the Dockerfile's
        build ends with fails"""
        app = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, app, True)
        df = _testenv.read(os.path.join(ROOT, "Dockerfile"))
        for ln in df.splitlines():
            if not ln.startswith("COPY "):
                continue
            *srcs, dst = ln.split()[1:]
            for s in srcs:
                to = os.path.normpath(os.path.join(app, dst))
                if s.endswith("/"):
                    shutil.copytree(os.path.join(ROOT, s), to, ignore=shutil.ignore_patterns("__pycache__"))
                else:
                    os.makedirs(to, exist_ok=True)
                    shutil.copy(os.path.join(ROOT, s), to)
        self.assertFalse(os.path.exists(os.path.join(app, ".git")))
        self.assertIn(".git/", _testenv.read(os.path.join(ROOT, ".dockerignore")).splitlines())
        self.assertIn('PYTHONPATH=/app python3 -c "import service"', df)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

        def start(*argv):
            return subprocess.run([sys.executable] + list(argv), cwd=app, env=env, capture_output=True, text=True,
                                  timeout=120)
        release.set_parts(app)
        for argv in (("-c", "import service"), ("arrtool_main.py", "--help"), ("service.py", "--help")):
            r = start(*argv)
            self.assertEqual(r.returncode, 0, (argv, r.stderr))
        part = os.path.join(app, "service_parts", "21_server.py")
        with open(part, encoding="utf-8") as fh:
            good = fh.read()
        with open(part, "a", encoding="utf-8") as fh:
            fh.write("\nNOT_THERE\n")
        self.assertNotEqual(start("-c", "import service").returncode, 0)
        with open(part, "w", encoding="utf-8") as fh:
            fh.write(good)
        self.assertEqual(start("-c", "import service").returncode, 0)
        with open(os.path.join(app, "arrtool_parts", "gates.py"), "a") as fh:
            fh.write("# changed\n")
        self.assertNotEqual(start("-c", "import arrtool").returncode, 0)
        self.assertNotEqual(start("service.py", "--help").returncode, 0)
        self.assertEqual(start("arrtool_main.py", "--help").returncode, 3)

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


def part_files(which):
    """service.py's or arrtool.py's files in load order -> [(name, source)]"""
    main = os.path.join(ROOT, which + ".py")
    with open(main, encoding="utf-8") as fh:
        src = fh.read()
    order = re.findall(r'^_load_part\("([^"]+)"\)', src, re.M) if which == "service" else list(T.PARTS)
    out = [(which + ".py", src)]
    for p in order:
        with open(os.path.join(ROOT, which + "_parts", p + ".py"), encoding="utf-8") as fh:
            out.append((p, fh.read()))
    return out


def names_from_later_parts(files):
    """the names some part uses that only a later part defines (it works because the parts are one namespace)"""
    seen = [global_names(src) for _p, src in files]
    owner = {}
    for i, (defined, _u, imported) in enumerate(seen):
        for n in defined - imported:
            owner.setdefault(n, i)
    return {n for i, (defined, used, _i) in enumerate(seen) for n in used if n not in defined and owner.get(n, -1) > i}


def gate_names_elsewhere():
    """the names gates.py uses, and those these use in turn, that another part defines"""
    uses, owner = {}, {}
    for p, src in part_files("arrtool"):
        tab = symtable.symtable(src, p, "exec")
        for s in tab.get_symbols():
            if (s.is_assigned() or s.is_namespace()) and not s.is_imported():
                owner.setdefault(s.get_name(), p)

        def walk(t, own):
            for s in t.get_symbols():
                if s.is_global() and s.is_referenced():
                    uses.setdefault((p, own), set()).add(s.get_name())
            for c in t.get_children():
                walk(c, own)
        for c in tab.get_children():
            walk(c, c.get_name())
    todo = [k for k in uses if k[0] == "gates"]
    reached = set()
    while todo:
        for n in uses.get(todo.pop(), ()):
            if n in owner and n not in reached:
                reached.add(n)
                todo.append((owner[n], n))
    return {n for n in reached if owner[n] not in ("gates", "arrtool.py")}


class TheMapDoesNotGrow(unittest.TestCase):
    """how tied together the parts are (1.1.8). Lower a number when it falls; never raise one to get a change through:
    put the new name in the part that uses it, or in an earlier one"""
    LATER = {"service": 1156, "arrtool": 363}
    GATE = 5

    def test_names_used_from_a_later_part(self):
        for which, most in self.LATER.items():
            n = len(names_from_later_parts(part_files(which)))
            self.assertLessEqual(n, most, f"{which}: a part uses {n - most} more name(s) that a later part defines")

    def test_what_the_write_gate_reaches_outside_its_file(self):
        out = gate_names_elsewhere()
        self.assertLessEqual(len(out), self.GATE, f"the write gate's names belong in gates.py: {sorted(out)}")

    def test_the_count_sees_a_new_one(self):
        files = [("a", "def f():\n    return later() + own()\ndef own():\n    return 1\n"), ("b", "def later():\n    return 1\n")]
        self.assertEqual(names_from_later_parts(files), {"later"})
        self.assertEqual(names_from_later_parts(files[::-1]), set())


if __name__ == "__main__":
    unittest.main()
