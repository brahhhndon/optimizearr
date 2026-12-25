#!/usr/bin/env python3
"""Open the made-up demo's pages in WebKit, the engine Safari uses, and judge them by the layout check's own rules.

    (cd dev/webkit && npm ci --ignore-scripts && npx --no-install playwright-core install webkit)
    python3 tools/webkit_check.py            # exit 1 on any finding

The layout check (tools/layout_check.py) drives Chrome. This one asks a smaller question in the other engine: does each
main page open, does its script start, does it log no error, is nothing cut or sticking out, and does a move on the
Ladder still work. Playwright is for contributors and CI only: it is in dev/webkit, never in the image.

What it can't show: Playwright builds WebKit from its sources with patches, and GitHub runs it on Linux. It is not Safari
on an iPhone: the phone's fonts, its moving address bar, real touch, text size, VoiceOver, saved passwords and Face ID
stay unchecked."""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout_check as L  # noqa: E402

LOOK = os.path.join(L.ROOT, "dev", "webkit", "look.mjs")
WIDTHS = (390, 1280)
PAGES = ("/", "/fix", "/queue", "/changes", "/ladder", "/profiles", "/upgrades", "/search", "/storage", "/trends",
         "/activity", "/wanted", "/apps", "/indexers", "/explain", "/title?lib=sonarr&id=103", "/system/tasks",
         "/system/logs", "/settings", "/settings?tab=libraries", "/help")

# rules about how much text stands where, by its number of lines. The layout check holds them with Chrome; another engine
# sets the same words a pixel wider or narrower, and a fourth line in a cell is no fault of Safari's
LINES = {"wall", "tall", "squeezed"}


def findings_of(look):
    """[finding] for one look of look.mjs, each with page, width and allowed (the layout check's own list)"""
    found = [dict(rule="error", sel=e[:L.MESSAGE_MAX], detail="WebKit reported this on the page") for e in look["errors"]]
    if look.get("press") and not look["errors"]:
        said = json.dumps({k: look[k] for k in ("path", "staged", "row", "focus")})
        for ok, sel in ((look["path"] == "/ladder", "a move left the Ladder"), (look["staged"], "a move staged nothing"),
                        (look["row"] and look["focus"] == look["row"], "the moved row lost the focus")):
            if not ok:
                found.append(dict(rule="press", sel=sel, detail=said))
    elif "open" in look:
        if look["status"] != 200:
            found.append(dict(rule="http", sel=f"HTTP {look['status']}", detail="the page did not answer 200"))
        found += L.rule_started(look["settle"]) + L.check(look["shut"])
        have = {(f["rule"], f["sel"]) for f in found}
        found += [f for f in L.check(look["open"], overlap=False) if (f["rule"], f["sel"]) not in have]
        found = [f for f in found if f["rule"] not in LINES]
    found = [dict(f, page=look["page"], width=look["width"]) for f in found]
    return [dict(f, allowed=bool(L.allowed(f))) for f in found]


def run(origin, pages, widths):
    ask = {"origin": origin, "pages": list(pages), "widths": list(widths), "measure": L.MEASURE_JS, "settle": L.SETTLE_JS}
    r = subprocess.run(["node", LOOK], input=json.dumps(ask), capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise SystemExit(f"WebKit did not start, or stopped early (how to install it: tools/webkit_check.py):\n{r.stderr[-3000:]}")
    return json.loads(r.stdout)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", metavar="PATH", help="just these pages")
    ap.add_argument("--width", type=int, action="append", help=f"viewport width (repeatable; default {WIDTHS})")
    a = ap.parse_args(argv)
    demo = L.Demo("big")
    try:
        got = run(demo.origin, a.only or PAGES, a.width or WIDTHS)
    finally:
        demo.close()
    found = [f for look in got["looks"] for f in findings_of(look)]
    bad = [f for f in found if not f["allowed"]]
    for f in bad:
        print(f"{f['rule']}  {f['page']} at {f['width']} px  {f['sel']}\n    {f['detail']}")
    print(f"WebKit {got['version']}: {len(got['looks'])} looks, {len(bad)} finding(s), {len(found) - len(bad)} more on the "
          "layout check's list of accepted ones")
    return 1 if bad or not got["looks"] else 0


if __name__ == "__main__":
    sys.exit(main())
