"""Shared test setup. Every test module imports it (test_gate_gaps.TestEnv checks that), and importing it makes each test run
in a clean state:

- arrtool's list of known secrets (`_KNOWN_SECRETS`) is put back as it was before the test, so a "never shows the
  key" test can't pass because another test happened to register the same key;
- the service module's page hooks (`PAGE_AUTH_FN`, `THEME_FN`, ...) a Service sets in its constructor are put back,
  so later page renders never call a dead Service's methods;
- arrtool's Report only flag (`REPORT_ONLY`, set when a Model loads a config with report_only on) is put back;
- environment variables a test set or removed are put back;
- the state database (statedb.py) is off (`OPTIMIZEARR_STATE_DB=0`) unless a test turns it on, so other tests see
  the files only;
- HOME and the temp folder point into one folder of the run's own (removed when it ends), and API keys and tokens
  exported in the shell (`*_API_KEY`, `*_TOKEN`, ...) are dropped, so no test (or arrtool subprocess it starts) can
  write into the real home, leave temp folders behind or reach a real arr;
- a watchdog prints every thread's stack and ends the run if one test takes longer than WATCHDOG_SECS, so a broken
  gate that lets a test reach the network fails the run instead of hanging it for hours.

Helpers: `offline_client()` builds a real arrtool Client that can't send anything (no retries, and a `_send` that
fails the test), and `serve()` runs a test server with a short poll interval, so stopping it doesn't wait 0.5 s."""
import faulthandler
import os
import sys
import threading
import unittest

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
    return snap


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

    def _send(method, path, data):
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
    return (os.path.join(os.path.dirname(HERE), "arrtool.py"),) + tuple(getattr(arrtool, "PART_FILES", ()))


def arrtool_source():
    """arrtool's whole source as one text (arrtool_files joined, in order): what arrtool.py alone held up to 1.1.0.
    A check that scans arrtool's code (a gate before every write, a message's exact words, a name bound once) scans
    this, never arrtool.py alone"""
    if not ARRTOOL_SOURCE:
        ARRTOOL_SOURCE.append("".join(read(p) for p in arrtool_files()))
    return ARRTOOL_SOURCE[0]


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
