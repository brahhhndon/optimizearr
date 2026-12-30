"""Shared test setup. Every test module imports it (test_gate_gaps.TestEnv checks that), and importing it makes each test run
in a clean state:

- arrtool's list of known secrets (`_KNOWN_SECRETS`) is put back as it was before the test, so a "never shows the
  key" test can't pass because another test happened to register the same key;
- the service module's page hooks (`PAGE_AUTH_FN`, `THEME_FN`, ...) a Service sets in its constructor are put back,
  so later page renders never call a dead Service's methods;
- arrtool's Report only flag (`REPORT_ONLY`, set when a Model loads a config with report_only on) is put back;
- the service's list of failed saves starts and ends empty, and a late write into a deleted folder is not noted;
- environment variables a test set or removed are put back;
- the state database (statedb.py) is off (`OPTIMIZEARR_STATE_DB=0`) unless a test turns it on, so other tests see
  the files only;
- HOME and the temp folder point into one folder of the run's own (removed when it ends), and API keys and tokens
  exported in the shell (`*_API_KEY`, `*_TOKEN`, ...) are dropped, so no test (or arrtool subprocess it starts) can
  write into the real home, leave temp folders behind or reach a real arr;
- a watchdog prints every thread's stack and ends the run if one test takes longer than WATCHDOG_SECS, so a broken
  gate that lets a test reach the network fails the run instead of hanging it for hours.

- a Service with no password and no token is as if the owner had chosen No login on this network (1.1.5: with no choice
  the page is locked). `first_run(self)` in a test turns that off: the page as a new install shows it.

Helpers: `offline_client()` builds a real arrtool Client that can't send anything (no retries, and a `_send` that
fails the test), and `serve()` runs a test server with a short poll interval, so stopping it doesn't wait 0.5 s.
`service_source()`, `service_files()` and `getsource()` read the service's code across service.py and its parts in
service_parts/ (1.1.0 split); tests/test_service_parts.py checks no test reads service.py alone."""
import datetime
import faulthandler
import json
import os
import sys
import threading
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

WATCHDOG_SECS = 300

_SECRET_ENV = ("_API_KEY", "_APIKEY", "_TOKEN", "_PASSWORD", "_PASS")


def _isolate_env():
    """once per process: a private HOME and temp folder (one folder, removed at exit, so a test's mkdtemp that is
    never cleaned up leaves nothing behind) and no exported keys"""
    # the state database (statedb.py) stays off unless a test turns it on (tests/test_statedb.py does), so every
    # other test sees the files only, as before 1.1.0. OPTIMIZEARR_STATE_DB=1 runs the suite with it on.
    os.environ.setdefault("OPTIMIZEARR_STATE_DB", "0")
    if os.environ.get("_OPTIMIZEARR_TEST_HOME") and os.environ.get("HOME") == os.environ["_OPTIMIZEARR_TEST_HOME"]:
        return
    import atexit
    import shutil
    import tempfile
    root = tempfile.mkdtemp(prefix="optimizearr-test-")
    atexit.register(shutil.rmtree, root, True)
    home, tmp = os.path.join(root, "home"), os.path.join(root, "tmp")
    os.mkdir(home)
    os.mkdir(tmp)
    os.environ["TMPDIR"] = tmp                  # arrtool subprocesses too
    tempfile.tempdir = tmp
    os.environ["HOME"] = home
    os.environ["_OPTIMIZEARR_TEST_HOME"] = home
    for k in list(os.environ):
        if k.upper().endswith(_SECRET_ENV):
            del os.environ[k]


_isolate_env()
POLL_SECS = 0.01


FIRST_RUN = {"on": False}


def _open_by_default(sv):
    """Service.login_choice answers "open" where it would answer None (no login choice), unless first_run is on. Only
    here, in the tests: the product has no switch for it"""
    real = sv.Service.login_choice
    if getattr(real, "_testenv", False):
        return

    def login_choice(self):
        return real(self) or (None if FIRST_RUN["on"] else "open")
    login_choice._testenv = True
    login_choice.__doc__ = real.__doc__
    sv.Service.login_choice = login_choice


def first_run(case):
    """for the rest of this test, a page with no login choice is locked, as in the product"""
    FIRST_RUN["on"] = True
    case.addCleanup(FIRST_RUN.update, on=False)


def _snapshot():
    snap = {"env": dict(os.environ)}
    at = sys.modules.get("arrtool")
    if at is not None and hasattr(at, "_KNOWN_SECRETS"):
        snap["secrets"] = set(at._KNOWN_SECRETS)
    if at is not None and isinstance(getattr(at, "REPORT_ONLY", None), dict):
        snap["report_only"] = dict(at.REPORT_ONLY)      # 1.0.7: a Model loaded with report_only on sets it
    sv = sys.modules.get("service")
    if sv is not None:
        snap["hooks"] = {k: v for k, v in vars(sv).items() if k.endswith("_FN") and k.isupper()}
        if hasattr(sv, "note_write"):
            _own_saves(sv)
        if hasattr(sv, "Service"):
            _open_by_default(sv)
    return snap


def _own_saves(sv):
    """the service's list of saves that failed (STATE_WRITE_ERRORS) is one for the whole process. A page thread of an
    earlier test can write its slow-page line after that test deleted its folder; the row it left made the next
    tests' scheduler alert and About say the state folder can't be saved to (main's run of 2026-12-22). So a failure
    whose folder is gone is not noted, and no test starts with, or leaves, a row"""
    note = sv.note_write
    if not getattr(note, "_testenv", False):
        def note_write(path, err=None):
            if isinstance(err, FileNotFoundError) and not os.path.isdir(os.path.dirname(str(path))):
                return None
            return note(path, err)
        note_write._testenv = True
        sv.note_write = note_write
    with sv.STATE_WRITE_LOCK:
        sv.STATE_WRITE_ERRORS.clear()
        sv.STATE_WRITE_AT.clear()


def _restore(snap):
    if os.environ != snap["env"]:
        tz = os.environ.get("TZ")
        os.environ.clear()
        os.environ.update(snap["env"])
        if tz != os.environ.get("TZ") and hasattr(__import__("time"), "tzset"):
            __import__("time").tzset()           # a test that set TZ: the clock's zone goes back too
    at = sys.modules.get("arrtool")
    if at is not None and isinstance(getattr(at, "_ZONES", None), dict):
        at._ZONES.update(path=None, eras=[], read=0.0)   # a test's zone list never reads into the next test
    at = sys.modules.get("arrtool")
    if at is not None and isinstance(getattr(at, "REPORT_ONLY", None), dict):
        at.REPORT_ONLY.clear()
        at.REPORT_ONLY.update(snap.get("report_only") or {"on": False})
    if at is not None and hasattr(at, "_KNOWN_SECRETS"):
        lock = getattr(at, "_SECRETS_LOCK", None)
        keep = snap.get("secrets", set())
        if lock is not None:
            with lock:
                at._KNOWN_SECRETS.intersection_update(keep)
                at._KNOWN_SECRETS.update(keep)
        else:
            at._KNOWN_SECRETS.intersection_update(keep)
            at._KNOWN_SECRETS.update(keep)
    sv = sys.modules.get("service")
    if sv is not None and hasattr(sv, "note_write"):
        _own_saves(sv)
    if sv is not None and "hooks" in snap:
        for k, v in snap["hooks"].items():
            setattr(sv, k, v)


if not getattr(unittest.TestCase, "_testenv_wrapped", False):
    _orig_run = unittest.TestCase.run

    def _run(self, result=None):
        snap = _snapshot()
        faulthandler.dump_traceback_later(WATCHDOG_SECS, exit=True)
        # apply's quality-size read-back waits a few seconds between tries on a real arr; never in a test (a test
        # of the waits patches _settle_sleep itself)
        at = sys.modules.get("arrtool")
        sleep = getattr(at, "_settle_sleep", None)
        if sleep is not None:
            at._settle_sleep = lambda sec: None
        try:
            return _orig_run(self, result)
        finally:
            faulthandler.cancel_dump_traceback_later()
            if sleep is not None:
                at._settle_sleep = sleep
            _restore(snap)

    unittest.TestCase.run = _run
    unittest.TestCase._testenv_wrapped = True


class _NoNetwork(AssertionError):
    pass


def offline_client(*args, **kw):
    """a real arrtool.Client whose gates run as usual but which can never reach a network: no retry waits, and a
    `_send` that fails the test. A gate that stops refusing then fails at once instead of retrying for hours."""
    import arrtool
    kw.setdefault("retry_waits", [])
    cli = arrtool.Client(*args, **kw)

    def _send(method, path, data, drop=()):
        raise _NoNetwork(f"this test may not send anything, but {method} {path} reached _send")
    cli._send = _send
    return cli


def read(path, encoding="utf-8"):
    """a file's text, the file closed again (an open(...).read() leaves that to the garbage collector)"""
    with open(path, encoding=encoding) as fh:
        return fh.read()


ARRTOOL_SOURCE = []      # filled once: the files don't change while the tests run


def arrtool_files():
    """arrtool's source files in the order arrtool.py runs them: arrtool.py, then each part in arrtool_parts/
    (arrtool.PART_FILES). One module in several files: a test that reads arrtool's source reads all of them"""
    import arrtool
    return (os.path.join(os.path.dirname(HERE), "arrtool.py"),) + tuple(arrtool.PART_FILES)


def arrtool_source():
    """arrtool's whole source as one text (arrtool_files joined, in order): what arrtool.py alone held up to 1.1.0.
    A check that scans arrtool's code (a gate before every write, a message's exact words, a name bound once) scans
    this, never arrtool.py alone"""
    if not ARRTOOL_SOURCE:
        ARRTOOL_SOURCE.append("".join(read(p) for p in arrtool_files()))
    return ARRTOOL_SOURCE[0]
SERVICE_PY = os.path.join(os.path.dirname(HERE), "service.py")
SERVICE_PARTS_DIR = os.path.join(os.path.dirname(HERE), "service_parts")
_PART_LINE = r'^_load_part\("([0-9a-z_]+)"\)\n'
_SOURCE = {}


def service_parts():
    """the part names service.py loads (its _load_part lines), in order"""
    import re
    return re.findall(_PART_LINE, read(SERVICE_PY), re.M)


def service_files():
    """service.py and its part files (1.1.0 split), real paths in load order: for a scan that names file and line"""
    return [SERVICE_PY] + [os.path.join(SERVICE_PARTS_DIR, n + ".py") for n in service_parts()]


def service_source():
    """service.py's code as one text, as it read before the 1.1.0 split: service.py with each _load_part("x") line
    replaced by service_parts/x.py. Tests that read the service's source read this, never service.py alone"""
    import re
    if "text" not in _SOURCE:
        _SOURCE["text"] = re.sub(_PART_LINE, lambda m: read(os.path.join(SERVICE_PARTS_DIR, m.group(1) + ".py")),
                                 read(SERVICE_PY), flags=re.M)
    return _SOURCE["text"]


def source_text(path):
    """a runtime file's code: the joined source for service.py (service_source) and arrtool.py (arrtool_source), else
    the file's text"""
    if os.path.realpath(path) == os.path.realpath(SERVICE_PY):
        return service_source()
    if os.path.realpath(path) == os.path.realpath(arrtool_files()[0]):
        return arrtool_source()
    return read(path)


def getsource(obj):
    """inspect.getsource, also for the service module (its joined source) and its classes: inspect finds a class by its
    module's file, and service.py no longer holds them"""
    import ast
    import inspect
    sv = sys.modules.get("service")
    if sv is not None and obj is sv:
        return service_source()
    if inspect.isclass(obj) and obj.__module__ == "service":
        if "classes" not in _SOURCE:
            src = service_source()
            lines = src.splitlines(keepends=True)
            _SOURCE["classes"] = {
                n.name: "".join(lines[min([n.lineno] + [d.lineno for d in n.decorator_list]) - 1:n.end_lineno])
                for n in ast.parse(src).body if isinstance(n, ast.ClassDef)}
        if obj.__name__ not in _SOURCE["classes"]:
            raise OSError(f"could not find class definition for {obj.__name__}")
        return _SOURCE["classes"][obj.__name__]
    return inspect.getsource(obj)


def load_json(path):
    import json
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def quiet(fn, *args, **kw):
    """call fn with its stdout captured (a helper that prints "backup written to ..." on its own)"""
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kw)


def serve(srv):
    """start a test server on a daemon thread with a short poll interval; returns the thread"""
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": POLL_SECS}, daemon=True)
    t.start()
    return t


def ctok(body):
    """the single-use token a big confirm page carries (1.1.0, decision 2), from its HTML (bytes or text); "" when
    the page has none. A test that sends a big confirm takes it from the confirm page, as a browser does"""
    import re
    text = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
    m = re.search(r"<input type=hidden name='ctok' value='([A-Za-z0-9_-]{32})'>", text)
    return m.group(1) if m else ""


def with_ctok(req, path, headers, form, typed=()):
    """form, plus the token of the confirm page the same form (without confirmed, the danger tick and boxes typed on
    the confirm page) gets: what a person's press on that page sends. req is an HttpBase-style req(method, path,
    headers, form). A page with no token (a one-step confirm, or a refusal) adds nothing"""
    first = {k: v for k, v in form.items() if k not in ("confirmed", "understood", "ctok") and k not in typed}
    tok = ctok(req("POST", path, dict(headers or {}, Accept="text/html"), first)[1])
    return dict(form, ctok=tok) if tok else dict(form)


class _SameKind(type):
    def __instancecheck__(cls, x):
        return isinstance(x, cls.__mro__[1])


def fix_clock(case, sv, clock):
    """until this test ends, the service module sv reads "now", "today" and the zone's name from clock(), not from the
    machine: a test with fixed dates would fail once they are too old for a window, or in another year"""
    class Moment(datetime.datetime, metaclass=_SameKind):
        @classmethod
        def now(cls, tz=None):
            return clock().astimezone(tz) if tz else clock()

        today = now

    class Day(datetime.date, metaclass=_SameKind):
        @classmethod
        def today(cls):
            return clock().date()

    def strftime(fmt, t=None):
        return time.strftime(fmt, time.localtime(clock().timestamp()) if t is None else t)
    for name, module, own in (("datetime", datetime, {"datetime": Moment, "date": Day}),
                              ("time", time, {"time": lambda: clock().timestamp(), "strftime": strftime})):
        fixed = mock.patch.object(sv, name, types.SimpleNamespace(**dict(vars(module), **own)))
        fixed.start()
        case.addCleanup(fixed.stop)


def new_history(state_dir):
    """empty state/history for a test that writes it afresh: the files, and the state database's copy of them (the
    app only ever appends, so the database rightly keeps the rows of a file whose size didn't shrink)"""
    import shutil
    import statedb
    shutil.rmtree(os.path.join(state_dir, "history"), ignore_errors=True)
    os.makedirs(os.path.join(state_dir, "history"))
    store = statedb.get(state_dir)
    if store:
        with store.tx() as c:
            for table in ("lines", "files"):
                c.execute(f"DELETE FROM {table} WHERE file LIKE 'history/%'")


def result_row(model, key, sent, result, **more):
    """what a search sent at `sent` ended with, as arrtool.settle_results writes it, for settle_snoozes"""
    import arrtool as T
    inst, i, sn = key.split(":")[:3]
    os.makedirs(model.state_dir, exist_ok=True)
    T.append_line(T.state_path(model, T.RESULTS_FILE), json.dumps(dict(
        {"at": T.utc_from_ts(sent).strftime("%Y-%m-%dT%H:%M:%SZ"), "instance": inst, "id": int(i),
         "season": int(sn) if sn else "", "result": result}, **more)) + "\n")
