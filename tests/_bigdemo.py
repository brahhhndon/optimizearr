"""The big demo for page tests: `docs/screenshots/make.py --unraid --big` (twelve libraries, four read-only, a
Lidarr, an archived copy, the local connection) built into a temp folder and served on a free port, with no process
and no outside connection allowed while it runs. Build it once per test module:

    from _bigdemo import big_demo, get, text

    def setUpModule():
        global DEMO
        DEMO = big_demo()                 # state="applied" (just applied, nothing staged) or "staged"

    def tearDownModule():
        DEMO.close()

    st, page = get(DEMO.port, "/changes")  # (status, html)
    words = text(page)                     # the page's text, tags taken out

DEMO.svc is the demo's Service, DEMO.spawned and DEMO.dialed list any process or connection something tried (both
stay empty: the demo answers every lookup from memory). close() stops the server and removes the temp folder; when
it closes the last live demo it also takes the patches off and puts back the process's TZ (--unraid runs on UTC),
the service's page hooks (as they were before the first live demo was built) and make.py's variant tables. So demos
may be closed in any order: one closed early never undoes another's state while that one still serves."""
import html as _html
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "screenshots"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import make as M  # noqa: E402
import service as S  # noqa: E402


REAL_CONNECT = socket.socket.connect
LIVE_PORTS = set()          # every demo served now: each one's patch lets the others' pages through
SPAWNED, DIALED = [], []   # what any demo of this process tried to start or dial (both stay empty)
LIVE = []                   # the demos built and not closed yet
ORIGINAL = {}               # the TZ and page hooks from before the first of them: put back when the last one closes
PATCHES = []                # no process, no outside connection: on while any demo is live, one set for all of them


def _connect(sock, addr):
    if not (len(addr) >= 2 and addr[0] == "127.0.0.1" and addr[1] in LIVE_PORTS):
        DIALED.append(addr)
        raise OSError("the demo must not open a connection")
    return REAL_CONNECT(sock, addr)


def _popen(*a, **k):
    SPAWNED.append(a[0] if a else k.get("args"))
    raise OSError("the demo must not start a process")


def _capture():
    """remember the process state a demo changes and put the patches on, once, while no demo is live (patches
    started per demo and stopped first-in first-out would leave one on after the last close)"""
    if not LIVE:
        ORIGINAL.clear()
        ORIGINAL.update(tz=os.environ.get("TZ"),
                        hooks={k: v for k, v in vars(S).items() if k.endswith("_FN") and k.isupper()})
        for p in (mock.patch.object(socket.socket, "connect", _connect),
                  mock.patch.object(subprocess.Popen, "__init__", _popen),
                  mock.patch.object(os, "system", _popen)):
            p.start()
            PATCHES.append(p)


def _restore():
    """take the patches off and put back what _capture took, and make.py's variant tables: only once no demo is
    live"""
    if LIVE or not ORIGINAL:
        return
    while PATCHES:
        PATCHES.pop().stop()
    if ORIGINAL["tz"] is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = ORIGINAL["tz"]
    time.tzset()
    for k, v in ORIGINAL["hooks"].items():
        setattr(S, k, v)
    M.reset_variant()
    ORIGINAL.clear()


class BigDemo:
    """one built and served demo; see the module docstring"""

    def __init__(self, state="applied", unraid=True, big=True, broken=False, jellyfin=False, out_of_step=False,
                 empty=False):
        self.spawned, self.dialed, self.port, self.tmp = SPAWNED, DIALED, None, None
        # the patches go on before the build: building the demo starts nothing and dials nothing either
        _capture()
        LIVE.append(self)
        try:
            self.tmp = tempfile.mkdtemp(prefix="optimizearr-bigdemo-")
            self.svc = M.build(self.tmp, broken=broken, unraid=unraid, big=big, state=state, jellyfin=jellyfin,
                               out_of_step=out_of_step, empty=empty)
            # as main() leaves the running service: To fix, the sidebar and each page's shared numbers are built once
            # per change of state, not once per page (a crawl of the big demo: 1.3 s of CPU, not 7.5). A test that
            # swaps a function under a demo already asked for a page turns it off (DEMO.svc.page_cache = False)
            self.svc.page_cache = True
            self.srv = M.serve(self.svc, 0)
            _testenv.serve(self.srv)
            self.port = self.srv.server_address[1]
            LIVE_PORTS.add(self.port)
            self.stop = threading.Event()
            threading.Thread(target=M.demo_worker, args=(self.svc, self.stop), daemon=True).start()
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        LIVE_PORTS.discard(self.port)
        if getattr(self, "stop", None):
            self.stop.set()
        if getattr(self, "srv", None):
            self.srv.shutdown()
            self.srv.server_close()
            self.srv = None
        if self in LIVE:
            LIVE.remove(self)
        _restore()
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)


def big_demo(state="applied", unraid=True, big=True, broken=False, jellyfin=False, out_of_step=False, empty=False):
    """the big demo, built and served (a BigDemo: .svc, .port, .close(); also a context manager). jellyfin=True adds
    a connected Jellyfin (make.py --jellyfin); out_of_step=True every library out of step (make.py --out-of-step);
    empty=True nothing to fix (make.py --empty)"""
    return BigDemo(state=state, unraid=unraid, big=big, broken=broken, jellyfin=jellyfin, out_of_step=out_of_step,
                   empty=empty)


def get(port, path, data=None):
    """GET (or POST data, same-origin) one page of the demo -> (status, html); never follows a redirect"""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    hd = {"Accept": "text/html"}
    if data is not None:
        hd["Origin"] = f"http://127.0.0.1:{port}"
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=hd,
                               data=None if data is None else urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect).open(r, timeout=120) as x:
            return x.status, x.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def plain_names(page):
    """the page without the <bdi class=libn> a hyphened library name is kept whole in (lib_names_html)"""
    return re.sub(r"<bdi class=libn>([^<]*)</bdi>", r"\1", page or "")


def text(page):
    """a page's text as a person reads it: styles and tags taken out, entities read, spaces squeezed"""
    t = re.sub(r"<(style|script)\b.*?</\1>", " ", plain_names(page), flags=re.S | re.I)
    # a line-break chance and the span that keeps a -GROUP whole are no space to a reader
    t = re.sub(r"<span class=nwg>([^<]*)</span>", r"\1", t.replace("<wbr>", ""))
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()
