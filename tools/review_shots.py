#!/usr/bin/env python3
"""The review shots: every page a screenshot review looks at, in the states a review has to see, from the demo.

    python3 tools/review_shots.py                       # into private/planning-1.1.0/review-shots/ (kept ones skipped)
    python3 tools/review_shots.py --out /tmp/shots      # somewhere else
    python3 tools/review_shots.py --force               # shoot again what is there
    python3 tools/review_shots.py --only 'desk-status*' '*--empty'   # just these names (globs, without .png)
    python3 tools/review_shots.py --list                # the shot list, shooting nothing
    python3 tools/review_shots.py --full                # the whole page, not just the first screenful

SHOTS below is the list: each shot's page, width, theme and state. A state is what the page is shown in:

  (none)       the README demo as it is (changes staged on Changes, a few problems)
  folds-open   every closed fold in the page opened (the fixed text folds hide: Mis-scored's "No stored release
               name", About's and Help's folds)
  script-off   the page with Chrome's script execution off: what a reader with JavaScript off sees
  empty        make.py --empty: nothing to fix (the all-clear states)
  broken       make.py --broken: libraries down, failed jobs (Status's Broken now)
  applied      make.py --state applied: just applied, nothing staged
  first-run    the demo with no page password and "No login on this network" chosen (the password boxes)
  locked       the demo with no login chosen yet (the choice page)
  seasons      make.py --seasons: lists that repeat one season, long shows with mixed files
  episodes-open  the same, with each season group's episodes opened
  cross-open   one Ladder row's fold open, one whose move crosses the line where upgrades stop
  level-open   the fold of a Ladder row that several ranks share
  line-open    Move line's fold
  text-125     the browser's text size at 125%

A file's name says its state: desk-mismatches--folds-open.png, desk-status--broken.png, phone-fix--script-off.png
(no state: no suffix, the names the earlier rounds used, so tools/shot_diff.py compares round to round); a
phone shot in the light theme starts phone-light-. Next to the
shots it writes shots.json, the manifest: each shot's file, page, width, height, theme, state and demo
(tools/shot_diff.py reads it to give box positions in CSS pixels).

One demo server and one Chrome at a time (the demos one after another, each shot in the same Chrome), both on
127.0.0.1 only. The demo is docs/screenshots/make.py; nothing here sends anything anywhere else."""
import argparse, base64, fnmatch, json, os, socket, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "private", "planning-1.1.0", "review-shots")

DESK, PHONE = (1440, 1800), (390, 1700)
# the demos, by state: make.py's flags
DEMOS = {"normal": [], "empty": ["--empty", "--state", "applied"], "broken": ["--broken"],
         "applied": ["--state", "applied"], "first-run": [],
         "locked": [], "seasons": ["--seasons"]}
STATES = {"": "normal", "folds-open": "normal", "script-off": "normal", "empty": "empty", "broken": "broken",
          "applied": "applied", "first-run": "first-run", "locked": "locked", "seasons": "seasons",
          "episodes-open": "seasons", "cross-open": "normal", "level-open": "normal", "line-open": "normal",
          "text-125": "normal"}
# the states that open something in the page: a script that returns how many it opened (0 fails the shot)
_OPEN = "(() => {{ const a = document.querySelectorAll({!r}); for (const d of a) d.open = true; return a.length; }})()"
OPENS = {"episodes-open": _OPEN.format("details.wgm"), "cross-open": _OPEN.format("tr#lr-qxr details.lfold"),
         "level-open": _OPEN.format("tr[data-level='3'] details.lfold"),
         "line-open": _OPEN.format("details.lfold:has(> summary[aria-label^='Move line'])")}
FIRST_RUN = ("first-run", "locked")

_DESK_PAGES = ["/", "/fix", "/fix?tab=suggestions", "/queue", "/changes", "/wanted", "/upgrades", "/mismatches", "/language",
               "/storage", "/trends", "/ladder?lib=radarr", "/what-if", "/profiles", "/media",
               "/leaving-soon", "/setup", "/wizard?map=1", "/apps", "/indexers", "/system/tasks", "/activity",
               "/settings?tab=general", "/settings?tab=schedule", "/settings?tab=rules", "/system/about", "/search",
               "/help"]
_PHONE_PAGES = ["/", "/fix", "/queue", "/changes", "/upgrades", "/storage", "/trends", "/ladder?lib=radarr",
                "/profiles", "/setup", "/system/tasks", "/settings?tab=general"]
_LIGHT_PAGES = ["/", "/fix", "/changes", "/ladder?lib=radarr", "/profiles", "/trends", "/storage",
                "/settings?tab=general"]
# the states beyond the plain page: (tag, page, state)
_STATE_SHOTS = [
    ("desk", "/mismatches", "folds-open"), ("desk", "/system/about", "folds-open"), ("desk", "/help", "folds-open"),
    ("desk", "/fix", "folds-open"),
    ("phone", "/", "script-off"), ("phone", "/fix", "script-off"), ("desk", "/queue", "script-off"),
    ("desk", "/changes", "script-off"),
    ("desk", "/", "empty"), ("desk", "/fix", "empty"), ("desk", "/queue", "empty"), ("phone", "/", "empty"),
    ("desk", "/", "broken"), ("desk", "/fix", "broken"), ("desk", "/system/tasks", "broken"), ("phone", "/", "broken"),
    ("desk", "/", "applied"), ("desk", "/changes", "applied"),
    # 1.1.5: the choice page, the Ladder's folds and larger text, and lists and a show that repeat a season
    ("desk", "/settings/login-choice", "locked"), ("desk", "/queue", "episodes-open"),
    ("desk", "/upgrades", "seasons"), ("desk", "/title?lib=sonarr&id=190", "seasons"),
    ("desk", "/ladder?lib=radarr", "cross-open"), ("phone", "/ladder?lib=radarr", "level-open"),
    ("desk", "/ladder?lib=radarr", "line-open"), ("desk", "/ladder?lib=radarr", "text-125"),
]
TABLET = (768, 1400)
SIZE = {"desk": DESK, "light": DESK, "phone": PHONE, "phone-light": PHONE, "tablet": TABLET}
THEME = {"desk": "dark", "light": "light", "phone": "dark", "phone-light": "light",
         "tablet": "dark"}


def page_name(path):
    """the page part of a shot's file name: "/" status, "/fix?tab=suggestions" fix_tab-suggestions"""
    return path.strip("/").replace("/", "_").replace("?", "_").replace("=", "-").replace("&", "_") or "status"


def shot(tag, path, state=""):
    w, h = SIZE[tag]
    return {"file": f"{tag}-{page_name(path)}" + (f"--{state}" if state else "") + ".png", "page": path,
            "width": w, "height": h, "theme": THEME[tag], "state": state, "demo": STATES[state]}


# 1.1.5: the pages its redesign changes, in both widths and both themes; the Ladder also for each library, with
# nothing staged (applied) and with the page script off
_REDESIGN_PAGES = ["/ladder?lib=radarr", "/ladder?lib=sonarr", "/ladder?lib=radarr&tab=groups", "/ladder?lib=radarr&tab=own", "/styles/about", "/queue", "/upgrades",
                   "/title?lib=sonarr&id=105", "/settings?tab=login", "/wizard?step=1", "/login?r=1"]
_ALL_TAGS = ("desk", "phone", "light", "phone-light")
_REDESIGN_SHOTS = (
    [(t, p, "") for p in _REDESIGN_PAGES for t in _ALL_TAGS]
    + [(t, f"/ladder?lib={lib}", "") for lib in ("sonarr-anime", "radarr-4k", "sonarr-4k") for t in ("desk", "phone")]
    + [(t, f"/ladder?lib={lib}", "applied") for lib in ("radarr", "sonarr", "sonarr-anime") for t in ("desk", "phone")]
    + [(t, "/ladder?lib=radarr", "script-off") for t in ("desk", "phone")] + [("desk", "/ladder?lib=sonarr", "script-off")]
    + [(t, "/wizard?step=1", "first-run") for t in _ALL_TAGS])


def _unique(shots):
    """a redesign shot the plain lists already have is listed once"""
    return list({s["file"]: s for s in shots}.values())


SHOTS = _unique([shot("desk", p) for p in _DESK_PAGES] + [shot("phone", p) for p in _PHONE_PAGES]
                + [shot("light", p) for p in _LIGHT_PAGES]
                + [shot(t, p, s) for t, p, s in _STATE_SHOTS + _REDESIGN_SHOTS])


def pick(shots, only=None):
    """the shots whose name (with or without .png) matches one of only's globs; all of them when only is empty"""
    if not only:
        return list(shots)
    return [s for s in shots if any(fnmatch.fnmatch(s["file"], g) or fnmatch.fnmatch(s["file"][:-4], g)
                                    for g in only)]


def by_demo(shots):
    """[(demo, [shots])] in DEMOS' order: one demo server at a time"""
    return [(d, [s for s in shots if s["demo"] == d]) for d in DEMOS if any(s["demo"] == d for s in shots)]


def write_manifest(out, shots):
    """shots.json beside the shots: every shot in the list that is on disk, with its page, width, height, theme,
    state and demo (kept from an earlier run too)"""
    have = [dict(s) for s in SHOTS if os.path.exists(os.path.join(out, s["file"]))]
    with open(os.path.join(out, "shots.json"), "w") as fh:
        json.dump({"shots": have}, fh, indent=1)
    return have


# --- shooting ------------------------------------------------------------------------------------------------------
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def start_demo(demo):
    port = free_port()
    cmd = ([os.path.abspath(__file__), "--serve-first-run", str(port), "--login", demo] if demo in FIRST_RUN else
           [os.path.join(ROOT, "docs", "screenshots", "make.py"), str(port)] + DEMOS[demo])
    proc = subprocess.Popen([sys.executable] + cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(600):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2).read()
            return proc, port
        except Exception:  # noqa: BLE001  not up yet
            if proc.poll() is not None:
                break
            time.sleep(0.5)
    proc.terminate()
    raise RuntimeError(f"the {demo} demo did not start")


def serve_first_run(port, login="first-run"):
    """the demo as make.py builds it, but with no page password set yet, until it is terminated. login "first-run":
    No login on this network was chosen; "locked": nothing was chosen, so every address is the choice page"""
    import shutil, signal, tempfile
    sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
    import make                     # noqa: E402
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))     # so the temp folder is removed
    tmp = tempfile.mkdtemp(prefix="optimizearr-demo-")
    try:
        svc = make.build(tmp)
        svc.password_set = lambda: False
        svc.login_choice = lambda: "open" if login == "first-run" else None
        make.serve(svc, port).serve_forever()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


OPEN_JS = ("(() => { let n = 0; for (const d of document.querySelectorAll('main details:not([open])')) "
           "{ d.open = true; n++; } return n; })()")


HEIGHT_JS = "Math.ceil(document.documentElement.scrollHeight)"


def capture(chrome, make, port, s, out, tries=3, full=False):
    """one shot in the Chrome given (tools/layout_check.py's), as make.py's shoot_driven takes it, plus the state"""
    w, h = s["width"], s["height"]
    urllib.request.urlopen(f"http://127.0.0.1:{port}/__theme?t={s['theme']}", timeout=10).read()
    chrome.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "mobile": w < make.PHONE_MAX,
                                                       "deviceScaleFactor": 2 if w <= 1200 else 1}, session=True)
    chrome.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]},
                session=True)
    chrome.call("Emulation.setFocusEmulationEnabled", {"enabled": True}, session=True)
    off = s["state"] == "script-off"
    chrome.script(not off)
    try:
        if s["state"] == "text-125":
            chrome.call("Page.setFontSizes", {"fontSizes": {"standard": 20}}, session=True)
        status, err = chrome.load(f"http://127.0.0.1:{port}{s['page']}")
        if err or status != 200:
            raise RuntimeError(f"{s['page']}: {err or status}")
        if not off:
            st = chrome.settle(20)
            if st.get("script") and not st.get("js"):
                raise RuntimeError(f"{s['page']}: the page script did not start")
        chrome.evaluate("document.documentElement.style.scrollbarGutter = 'auto'")
        chrome.evaluate(make.READY_JS)
        if s["state"] == "folds-open":
            chrome.evaluate(OPEN_JS)
            time.sleep(0.3)
        if s["state"] in OPENS:
            if not chrome.evaluate(OPENS[s["state"]]):
                raise RuntimeError(f"{s['page']}: nothing to open for {s['state']}")
            time.sleep(0.3)
        sizes, data = [], b""
        if full:
            # a viewport as tall as the page, so the phone's bottom bar and the sidebar sit where they belong and not
            # across the middle of the picture
            h = max(h, int(chrome.evaluate(HEIGHT_JS)))
            chrome.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "mobile": w < make.PHONE_MAX,
                                                               "deviceScaleFactor": 2 if w <= 1200 else 1},
                        session=True)
            time.sleep(0.4)
        clip = {"x": 0, "y": 0, "width": w, "height": h, "scale": 1}
        for _ in range(tries):
            data = base64.b64decode(chrome.call("Page.captureScreenshot", {"format": "png", "clip": clip},
                                                session=True)["data"])
            sizes.append(len(data))
            if len(sizes) >= 2 and make.steady(sizes):
                break
            time.sleep(0.4)
        with open(out, "wb") as fh:
            fh.write(data)
    finally:
        chrome.script(True)
        if s["state"] == "text-125":
            chrome.call("Page.setFontSizes", {"fontSizes": {"standard": 16}}, session=True)


def shoot(shots, out, force=False, log=print, full=False):
    sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
    sys.path.insert(0, HERE)
    import layout_check as L
    import make                     # noqa: E402  the screenshots' Chrome path, READY_JS, steady
    os.makedirs(out, exist_ok=True)
    todo = [s for s in shots if force or not os.path.exists(os.path.join(out, s["file"]))]
    for demo, group in by_demo(todo):
        proc, port = start_demo(demo)
        chrome = L.Chrome(make.CHROME)
        try:
            for s in group:
                capture(chrome, make, port, s, os.path.join(out, s["file"]), full=full)
                log(s["file"])
        finally:
            chrome.close()
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
    return todo


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=OUT, help="where the shots go (default %(default)s)")
    ap.add_argument("--force", action="store_true", help="shoot again the shots already there")
    ap.add_argument("--only", nargs="+", metavar="NAME", help="just these shots (file names or globs)")
    ap.add_argument("--list", action="store_true", help="print the shot list and shoot nothing")
    ap.add_argument("--full", action="store_true", help="each shot is the whole page, however tall")
    ap.add_argument("--serve-first-run", type=int, metavar="PORT", help=argparse.SUPPRESS)
    ap.add_argument("--login", choices=FIRST_RUN, default="first-run", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.serve_first_run:
        serve_first_run(a.serve_first_run, a.login)
        return 0
    shots = pick(SHOTS, a.only)
    if a.list:
        for s in shots:
            print(f"{s['file']:<48} {s['page']:<28} {s['width']}px {s['theme']:<5} {s['state'] or '-'} ({s['demo']})")
        print(f"{len(shots)} shots")
        return 0
    if not shots:
        ap.error("no shot matches --only")
    shoot(shots, a.out, a.force, full=a.full)
    write_manifest(a.out, shots)
    return 0


if __name__ == "__main__":
    sys.exit(main())
