#!/usr/bin/env python3
"""Original poster art for the screenshot demo (docs/screenshots/make.py).

The demo's titles are real films and shows, but their posters here are not: every image is drawn by this script from
shapes, gradients and type (no studio, TMDB or fan artwork, no logos, no likenesses, no official title treatments),
so the public README can show a poster cache that looks like an owner's. Nothing is fetched from the network.

Each poster is an SVG scene plus HTML type, rendered to a 300x450 JPEG by headless Chrome (the same Chrome make.py
--shoot uses). The scenes are seeded by title, so a re-run draws the same pictures.

    python3 tools/make_demo_posters.py                 # every poster into docs/screenshots/demo-posters/
    python3 tools/make_demo_posters.py --only dune     # just these slugs
    python3 tools/make_demo_posters.py --html /tmp/p   # write the HTML sources only (to look at in a browser)
"""
import argparse
import html
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "screenshots", "demo-posters")
sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
W, H = 300, 450
CHROME = (os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
          or shutil.which("chromium-browser") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# display faces: macOS names first, then what Linux and Windows usually have
FONTS = {
    "geo": "Futura, 'Century Gothic', 'URW Gothic', sans-serif",
    "cond": "'Avenir Next Condensed', 'DIN Condensed', 'Arial Narrow', 'Liberation Sans Narrow', sans-serif",
    "din": "'DIN Condensed', 'DIN Alternate', 'Arial Narrow', sans-serif",
    "didot": "Didot, 'Bodoni 72', 'Bodoni Moda', 'Playfair Display', serif",
    "bodoni": "'Bodoni 72', Didot, 'Bodoni Moda', serif",
    "gill": "'Gill Sans', 'Gill Sans MT', Lato, sans-serif",
    "optima": "Optima, Candara, 'URW Classico', sans-serif",
    "copper": "Copperplate, 'Copperplate Gothic', 'Cinzel', serif",
    "bask": "Baskerville, 'Libre Baskerville', Georgia, serif",
    "rock": "Rockwell, 'Roboto Slab', 'Courier New', serif",
    "helv": "'Helvetica Neue', Helvetica, Arial, sans-serif",
    "type": "'American Typewriter', 'Courier Prime', 'Courier New', monospace",
    "impact": "Impact, 'Haettenschweiler', 'Arial Black', sans-serif",
    "hoefler": "'Hoefler Text', Garamond, 'EB Garamond', serif",
    "mono": "Menlo, 'DejaVu Sans Mono', Consolas, monospace",
    "marker": "'Marker Felt', 'Chalkboard SE', 'Comic Neue', sans-serif",
    "avenir": "'Avenir Next', Avenir, 'Nunito Sans', sans-serif",
}


# ------------------------------------------------------------------------------------------------ drawing helpers
def f(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def lin(gid, stops, x2=0, y2=1):
    s = "".join(f"<stop offset='{f(o)}' stop-color='{c}'{'' if a == 1 else f' stop-opacity={chr(39)}{f(a)}{chr(39)}'}/>"
                for o, c, a in [(st + (1,))[:3] for st in stops])
    return f"<linearGradient id='{gid}' x1='0' y1='0' x2='{f(x2)}' y2='{f(y2)}'>{s}</linearGradient>"


def rad(gid, stops, cx=0.5, cy=0.5, r=0.5):
    s = "".join(f"<stop offset='{f(o)}' stop-color='{c}' stop-opacity='{f(a)}'/>"
                for o, c, a in [(st + (1,))[:3] for st in stops])
    return f"<radialGradient id='{gid}' cx='{f(cx)}' cy='{f(cy)}' r='{f(r)}'>{s}</radialGradient>"


def sky(top, bottom, mid=None, gid="sky"):
    stops = [(0, top), (0.55, mid), (1, bottom)] if mid else [(0, top), (1, bottom)]
    return f"<defs>{lin(gid, stops)}</defs><rect width='{W}' height='{H}' fill='url(#{gid})'/>"


def glow(cx, cy, r, color, a=0.8, gid=None):
    gid = gid or f"g{int(cx)}{int(cy)}{int(r)}"
    return (f"<defs>{rad(gid, [(0, color, a), (0.35, color, a * 0.45), (1, color, 0)])}</defs>"
            f"<circle cx='{f(cx)}' cy='{f(cy)}' r='{f(r)}' fill='url(#{gid})'/>")


def ridge(rnd, y, amp, rough, color, step=6, base=H, smooth=False):
    """a mountain or dune line across the poster at height y, filled down to base"""
    pts, h = [], y
    for x in range(0, W + step, step):
        h += rnd.uniform(-rough, rough)
        h = max(y - amp, min(y + amp, h))
        pts.append((x, h))
    if smooth:
        d = f"M0,{f(pts[0][1])} " + " ".join(f"L{f(x)},{f(yy)}" for x, yy in pts[1:])
    else:
        d = "M0," + f(pts[0][1]) + " " + " ".join(f"L{x},{f(yy)}" for x, yy in pts)
    return f"<path d='{d} L{W},{base} L0,{base} Z' fill='{color}'/>"


def dune(rnd, y, amp, color, waves=2.0, phase=None):
    phase = rnd.uniform(0, 6.28) if phase is None else phase
    pts = [(x, y + amp * math.sin(phase + waves * math.pi * x / W) + amp * 0.3 * math.sin(phase * 2 + 5 * x / W))
           for x in range(0, W + 10, 10)]
    d = "M0," + f(pts[0][1]) + " " + " ".join(f"L{x},{f(yy)}" for x, yy in pts)
    return f"<path d='{d} L{W},{H} L0,{H} Z' fill='{color}'/>"


def figure(x, y, s, color, coat=False):
    """a small standing silhouette, feet at (x, y), s tall"""
    hw = s * 0.13
    body = (f"<path d='M{f(x - hw)},{f(y - s * 0.78)} L{f(x + hw)},{f(y - s * 0.78)} "
            f"L{f(x + hw * (1.6 if coat else 1.1))},{f(y - s * 0.32)} L{f(x + hw * 0.6)},{f(y)} "
            f"L{f(x + hw * 0.15)},{f(y)} L{f(x)},{f(y - s * 0.3)} L{f(x - hw * 0.15)},{f(y)} L{f(x - hw * 0.6)},{f(y)} "
            f"L{f(x - hw * (1.6 if coat else 1.1))},{f(y - s * 0.32)} Z' fill='{color}'/>")
    return body + f"<circle cx='{f(x)}' cy='{f(y - s * 0.88)}' r='{f(s * 0.1)}' fill='{color}'/>"


def stars(rnd, n, ymax=H, color="#fff"):
    return "".join(f"<circle cx='{f(rnd.uniform(0, W))}' cy='{f(rnd.uniform(0, ymax))}' r='{f(rnd.uniform(0.3, 1.1))}' "
                   f"fill='{color}' opacity='{f(rnd.uniform(0.2, 0.9))}'/>" for _ in range(n))


def buildings(rnd, base, hmin, hmax, color, windows=None, wmin=12, wmax=34, spires=0.0, lit=0.25):
    out, x = [], -4
    while x < W:
        w = rnd.uniform(wmin, wmax)
        h = rnd.uniform(hmin, hmax)
        out.append(f"<rect x='{f(x)}' y='{f(base - h)}' width='{f(w + 0.6)}' height='{f(h + 1)}' fill='{color}'/>")
        if rnd.random() < spires:
            out.append(f"<rect x='{f(x + w / 2 - 1)}' y='{f(base - h - 18)}' width='2' height='18' fill='{color}'/>")
        if windows:
            for wy in range(int(base - h + 5), int(base - 3), 6):
                for wx in range(int(x + 3), int(x + w - 3), 5):
                    if rnd.random() < lit:
                        out.append(f"<rect x='{wx}' y='{wy}' width='2.2' height='3' fill='{windows}' "
                                   f"opacity='{f(rnd.uniform(0.35, 1))}'/>")
        x += w
    return "".join(out)


def rain(rnd, n, color="#cfe3ff", a=0.35, slant=-4, ymax=H):
    return "".join(f"<line x1='{f(x)}' y1='{f(y)}' x2='{f(x + slant)}' y2='{f(y + ln)}' stroke='{color}' "
                   f"stroke-width='0.7' opacity='{f(a * rnd.uniform(0.4, 1))}'/>"
                   for x, y, ln in ((rnd.uniform(0, W + 20), rnd.uniform(-20, ymax), rnd.uniform(8, 22))
                                    for _ in range(n)))


def fog(y, h, color, a):
    return (f"<defs>{lin(f'fog{int(y)}', [(0, color, 0), (0.5, color, a), (1, color, 0)])}</defs>"
            f"<rect x='0' y='{f(y)}' width='{W}' height='{f(h)}' fill='url(#fog{int(y)})'/>")


# ------------------------------------------------------------------------------------------------ scenes
# each takes (rnd, p) with p the title's palette dict and returns SVG markup for the 300x450 picture

def s_skyline(rnd, p):
    out = [sky(p["sky"][0], p["sky"][1], p["sky"][2] if len(p["sky"]) > 2 else None)]
    if p.get("moon"):
        mx, my, mr = p["moon"]
        out.append(glow(mx, my, mr * 3.2, p["accent"], 0.55))
        out.append(f"<circle cx='{mx}' cy='{my}' r='{mr}' fill='{p['accent']}'/>")
    if p.get("fire"):
        out.append(glow(150, 330, 230, p["fire"], 0.75, "fire"))
    base = p.get("base", 360)
    out.append(buildings(rnd, base + 6, 60, 210, p["far"], spires=0.25))
    out.append(fog(base - 120, 160, p["sky"][-1], 0.35))
    out.append(buildings(rnd, base + 18, 30, 150, p["near"], windows=p.get("windows"), lit=p.get("lit", 0.2),
                         wmin=16, wmax=42, spires=0.15))
    out.append(f"<rect x='0' y='{base + 18}' width='{W}' height='{H}' fill='{p['ground']}'/>")
    if p.get("reflect"):
        for i in range(14):
            y = base + 24 + i * 5
            out.append(f"<rect x='{f(rnd.uniform(0, 240))}' y='{y}' width='{f(rnd.uniform(20, 90))}' height='1.4' "
                       f"fill='{p['reflect']}' opacity='{f(0.5 - i * 0.03)}'/>")
    if p.get("car"):
        y = base + 46
        out.append(glow(140, y, 60, p["car"], 0.5, "carglow"))
        out.append(f"<rect x='104' y='{y - 12}' width='72' height='14' rx='5' fill='#07060a'/>"
                   f"<path d='M118,{y - 12} L128,{y - 22} L156,{y - 22} L166,{y - 12} Z' fill='#07060a'/>"
                   f"<rect x='106' y='{y - 8}' width='12' height='3' fill='{p['car']}'/>"
                   f"<rect x='162' y='{y - 8}' width='12' height='3' fill='{p['car']}'/>")
    if p.get("figure"):
        fx, fy, fs = p["figure"]
        if p.get("backlight"):                       # a street light behind, so the figure reads against the night
            out.append(glow(fx, fy - fs * 0.6, fs * 1.4, p["backlight"], 0.85, "back"))
            out.append(f"<ellipse cx='{fx}' cy='{fy + 2}' rx='{f(fs * 0.9)}' ry='{f(fs * 0.08)}' fill='{p['backlight']}' "
                       "opacity='0.35'/>")
        out.append(figure(fx, fy, fs, p.get("figcolor", "#050505"), coat=True))
    if p.get("rain"):
        out.append(rain(rnd, p["rain"], p.get("rain_color", "#cfe3ff"), 0.3))
    return "".join(out)


def s_desert(rnd, p):
    out = [sky(*p["sky"])]
    sx, sy, sr = p.get("sun", (150, 200, 70))
    out.append(glow(sx, sy, sr * 2.6, p["sun_color"], 0.6, "sunglow"))
    out.append(f"<circle cx='{sx}' cy='{sy}' r='{sr}' fill='{p['sun_color']}'/>")
    if p.get("bands"):
        for i in range(6):
            out.append(f"<rect x='0' y='{f(sy + sr * 0.15 + i * sr * 0.16)}' width='{W}' height='{f(2 + i * 1.3)}' "
                       f"fill='{p['sky'][1]}'/>")
    for i, c in enumerate(p["layers"]):
        y = p.get("horizon", 250) + i * p.get("gap", 45)
        out.append(dune(rnd, y, p.get("amp", 14) + i * 4, c, waves=rnd.uniform(1.2, 2.6)))
    if p.get("road"):
        hz = p.get("horizon", 250) + 20
        out.append(f"<path d='M148,{hz} L152,{hz} L250,{H} L50,{H} Z' fill='{p['road']}'/>")
        for i in range(9):
            t = (i / 9) ** 1.8
            y0, y1 = hz + t * (H - hz), hz + ((i + 0.5) / 9) ** 1.8 * (H - hz)
            out.append(f"<path d='M{f(150 - 0.5 - t * 3)},{f(y0)} L{f(150 + 0.5 + t * 3)},{f(y0)} "
                       f"L{f(150 + 3.5 * (y1 - hz) / (H - hz))},{f(y1)} L{f(150 - 3.5 * (y1 - hz) / (H - hz))},{f(y1)} Z' "
                       f"fill='{p.get('lines', '#e8d27a')}' opacity='0.85'/>")
    if p.get("dust"):
        dx, dy = p["dust"]
        for i in range(26):
            out.append(f"<circle cx='{f(dx + rnd.uniform(-10, 90) - i * 3)}' cy='{f(dy - rnd.uniform(0, 40))}' "
                       f"r='{f(rnd.uniform(8, 26))}' fill='{p.get('dust_color', '#c9844a')}' opacity='0.35'/>")
        out.append(f"<rect x='{dx - 40}' y='{dy - 12}' width='46' height='13' fill='#1a0f08'/>"
                   f"<rect x='{dx - 30}' y='{dy - 21}' width='22' height='10' fill='#1a0f08'/>")
    if p.get("fence"):
        fy = p["fence"]
        for x in range(-4, W + 6, 7):
            out.append(f"<rect x='{x}' y='{fy - 46}' width='3' height='50' fill='{p['fence_color']}'/>")
        out.append(f"<rect x='0' y='{fy - 46}' width='{W}' height='3' fill='{p['fence_color']}'/>")
    if p.get("cactus"):
        for cx, ch in p["cactus"]:
            c = p["layers"][-1] if p.get("cactus_color") is None else p["cactus_color"]
            out.append(f"<rect x='{cx - 4}' y='{H - 110 - ch}' width='8' height='{ch + 20}' rx='4' fill='{c}'/>"
                       f"<path d='M{cx - 4},{H - 70 - ch * 0.5} h-10 v-{f(ch * 0.4)}' stroke='{c}' stroke-width='6' "
                       f"fill='none' stroke-linecap='round'/>"
                       f"<path d='M{cx + 4},{H - 80 - ch * 0.6} h9 v-{f(ch * 0.3)}' stroke='{c}' stroke-width='6' "
                       f"fill='none' stroke-linecap='round'/>")
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#120a05"), coat=p.get("coat", False)))
        if p.get("shadow"):
            fx, fy, fs = p["figure"]
            out.append(f"<path d='M{fx},{fy} L{fx + fs * 2.2},{fy + 6} L{fx + fs * 2.2},{fy + 9} Z' "
                       f"fill='#000' opacity='0.35'/>")
    if p.get("rv"):
        x, y = p["rv"]
        out.append(f"<rect x='{x}' y='{y - 20}' width='40' height='20' rx='2' fill='{p['rv_color']}'/>"
                   f"<rect x='{x + 30}' y='{y - 14}' width='14' height='14' fill='{p['rv_color']}'/>"
                   f"<rect x='{x + 4}' y='{y - 16}' width='8' height='6' fill='#ffd98a' opacity='0.8'/>")
    return "".join(out)


def s_space(rnd, p):
    out = [sky(*p["sky"]), stars(rnd, p.get("stars", 160))]
    if p.get("nebula"):
        for cx, cy, r, c in p["nebula"]:
            out.append(glow(cx, cy, r, c, 0.35))
    if p.get("planet"):
        px, py, pr = p["planet"]
        out.append(f"<defs>{rad('pl', [(0, p['planet_light']), (0.7, p['planet_dark']), (1, '#000000')], 0.35, 0.3, 0.75)}"
                   f"</defs><circle cx='{px}' cy='{py}' r='{pr}' fill='url(#pl)'/>")
        if p.get("ring"):
            out.append(f"<ellipse cx='{px}' cy='{py}' rx='{f(pr * 1.8)}' ry='{f(pr * 0.32)}' fill='none' "
                       f"stroke='{p['ring']}' stroke-width='5' opacity='0.75' transform='rotate(-14 {px} {py})'/>")
        if p.get("atmo"):
            out.append(f"<circle cx='{px}' cy='{py}' r='{pr + 3}' fill='none' stroke='{p['atmo']}' stroke-width='4' "
                       f"opacity='0.7'/>")
    if p.get("eclipse"):
        ex, ey, er = p["eclipse"]
        out.append(glow(ex, ey, er * 3, p["accent"], 0.9, "ecl"))
        out.append(f"<ellipse cx='{ex}' cy='{ey}' rx='{er * 2.2}' ry='{f(er * 0.35)}' fill='none' stroke='{p['accent']}' "
                   f"stroke-width='7' opacity='0.85'/>")
        out.append(f"<circle cx='{ex}' cy='{ey}' r='{er}' fill='#000'/>")
        out.append(f"<path d='M{ex - er * 2.2},{ey} A{er * 2.2},{f(er * 0.35)} 0 0 0 {ex + er * 2.2},{ey}' fill='none' "
                   f"stroke='{p['accent']}' stroke-width='7' opacity='0.95'/>")
        out.append(f"<circle cx='{ex}' cy='{ey}' r='{er + 2}' fill='none' stroke='#fff6dc' stroke-width='1.5'/>")
    if p.get("belt"):
        for _ in range(60):
            x, y = rnd.uniform(-10, W + 10), rnd.uniform(250, 450)
            r = rnd.uniform(1, 9) * (y - 200) / 250
            out.append(f"<ellipse cx='{f(x)}' cy='{f(y)}' rx='{f(r * 1.3)}' ry='{f(r)}' fill='{p['belt']}' "
                       f"transform='rotate({f(rnd.uniform(0, 90))} {f(x)} {f(y)})'/>")
    if p.get("limb"):
        out.append(f"<defs>{lin('limb', [(0, p['limb'][0]), (1, p['limb'][1])])}</defs>"
                   f"<circle cx='150' cy='{H + 260}' r='420' fill='url(#limb)'/>"
                   f"<circle cx='150' cy='{H + 260}' r='422' fill='none' stroke='#9fd7ff' stroke-width='3' "
                   "opacity='0.8'/>")
    if p.get("ship"):
        x, y = p["ship"]
        out.append(f"<path d='M{x},{y} l26,-6 l6,3 l-6,3 Z' fill='#d8dde6'/>"
                   f"<rect x='{x - 6}' y='{y - 3}' width='6' height='3' fill='{p.get('accent', '#ff8a3d')}'/>")
    if p.get("astronaut"):
        x, y = p["astronaut"]
        out.append(f"<g transform='rotate(-28 {x} {y})'><rect x='{x - 6}' y='{y - 8}' width='12' height='16' rx='4' "
                   f"fill='#eef1f4'/><circle cx='{x}' cy='{y - 13}' r='6' fill='#eef1f4'/>"
                   f"<circle cx='{x}' cy='{y - 13}' r='3.5' fill='#c98a2c'/>"
                   f"<rect x='{x - 12}' y='{y - 6}' width='6' height='3' fill='#eef1f4'/>"
                   f"<rect x='{x + 6}' y='{y - 7}' width='6' height='3' fill='#eef1f4'/>"
                   f"<rect x='{x - 5}' y='{y + 8}' width='4' height='8' fill='#eef1f4'/>"
                   f"<rect x='{x + 1}' y='{y + 8}' width='4' height='8' fill='#eef1f4'/></g>"
                   f"<path d='M{x + 4},{y + 10} C{x + 40},{y + 60} {x - 70},{y + 40} {x - 120},{y + 130}' "
                   f"stroke='#eef1f4' stroke-width='0.8' fill='none' opacity='0.6'/>")
    if p.get("blocks"):
        for (x, y, w, h, c, a) in p["blocks"]:
            out.append(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' fill='{c}' opacity='{a}'/>")
    if p.get("water"):
        out.append(f"<rect x='0' y='{p['water']}' width='{W}' height='{H}' fill='{p['water_color']}'/>")
        for i in range(10):
            y = p["water"] + 6 + i * 8
            out.append(f"<rect x='{f(rnd.uniform(0, 200))}' y='{y}' width='{f(rnd.uniform(40, 120))}' height='1.2' "
                       f"fill='{p['accent']}' opacity='{f(0.45 - i * 0.035)}'/>")
        if p.get("wave"):
            out.append(f"<path d='M0,{p['water'] - 2} C60,{p['water'] - 4} 130,{p['water'] - 70} 175,{p['water'] - 150} "
                       f"C205,{p['water'] - 80} 250,{p['water'] - 8} 300,{p['water'] - 2} Z' fill='{p['water_color']}'/>")
        if p.get("figure"):
            out.append(figure(*p["figure"], "#0a0d12"))
    return "".join(out)


def s_haze(rnd, p):
    out = [sky(*p["sky"])]
    if p.get("sun"):
        out.append(glow(*p["sun"], p["accent"], 0.7, "hsun"))
    for shape in p.get("shapes", []):
        kind = shape[0]
        if kind == "shell":
            _, cx, cy, rx, ry, c, a = shape
            out.append(f"<ellipse cx='{cx}' cy='{cy}' rx='{rx}' ry='{ry}' fill='{c}' opacity='{a}' "
                       f"transform='rotate(-8 {cx} {cy})'/>")
        elif kind == "block":
            _, x, y, w, h, c, a = shape
            out.append(f"<rect x='{x}' y='{y}' width='{w}' height='{h}' fill='{c}' opacity='{a}'/>")
        elif kind == "pyramid":
            _, cx, base, w, h, c, a = shape
            out.append(f"<path d='M{cx - w / 2},{base} L{cx - w / 2 + w * 0.18},{base - h} L{cx + w / 2 - w * 0.18},"
                       f"{base - h} L{cx + w / 2},{base} Z' fill='{c}' opacity='{a}'/>")
        elif kind == "fog":
            _, y, h, c, a = shape
            out.append(fog(y, h, c, a))
    out.append(f"<rect x='0' y='{p['ground_y']}' width='{W}' height='{H}' fill='{p['ground']}'/>")
    if p.get("grass"):
        for _ in range(220):
            x = rnd.uniform(0, W)
            y = rnd.uniform(p["ground_y"], H)
            out.append(f"<line x1='{f(x)}' y1='{f(y)}' x2='{f(x + rnd.uniform(-2, 2))}' y2='{f(y - rnd.uniform(3, 9))}' "
                       f"stroke='{p['grass']}' stroke-width='0.8' opacity='0.6'/>")
    if p.get("lines"):
        for i in range(p["lines"][0]):
            y = p["lines"][1] + i * 9
            out.append(f"<rect x='0' y='{y}' width='{W}' height='1.2' fill='{p['accent']}' opacity='{f(0.5 - i * 0.04)}'/>")
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#0c0705"), coat=p.get("coat", True)))
    return "".join(out)


def s_corridor(rnd, p):
    """one-point perspective: walls, floor and ceiling meeting at a far door"""
    vx, vy, dw, dh = p.get("vp", (150, 210, 34, 56))
    x0, y0, x1, y1 = vx - dw / 2, vy - dh / 2, vx + dw / 2, vy + dh / 2
    out = [f"<rect width='{W}' height='{H}' fill='{p['wall']}'/>",
           f"<path d='M0,0 L{W},0 L{x1},{y0} L{x0},{y0} Z' fill='{p['ceiling']}'/>",
           f"<path d='M0,{H} L{W},{H} L{x1},{y1} L{x0},{y1} Z' fill='{p['floor']}'/>",
           f"<path d='M0,0 L{x0},{y0} L{x0},{y1} L0,{H} Z' fill='{p['left']}'/>",
           f"<path d='M{W},0 L{x1},{y0} L{x1},{y1} L{W},{H} Z' fill='{p['right']}'/>"]
    for i in range(1, p.get("ribs", 7)):
        t = (i / p.get("ribs", 7)) ** 1.6
        lx, ly0, ly1 = x0 * t, y0 * t, H - (H - y1) * t
        rx = W - (W - x1) * t
        out.append(f"<rect x='{f(lx)}' y='{f(ly0)}' width='{f(rx - lx)}' height='{f(ly1 - ly0)}' fill='none' "
                   f"stroke='{p['rib']}' stroke-width='{f(0.6 + 2.4 * (1 - t))}'/>")
        if p.get("lights"):                       # a strip light across the ceiling at each frame
            out.append(f"<rect x='{f(lx + (rx - lx) * 0.4)}' y='{f(ly0 + 2)}' width='{f((rx - lx) * 0.2)}' "
                       f"height='{f(1 + 3 * (1 - t))}' fill='{p['lights']}' opacity='0.9'/>")
    out.append(f"<rect x='{x0}' y='{y0}' width='{dw}' height='{dh}' fill='{p['door']}'/>")
    out.append(glow(vx, vy, p.get("door_glow", 90), p["door"], 0.6, "door"))
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#111")))
    if p.get("mist"):
        out.append(fog(vy - 40, 160, p["mist"], 0.45))
    return "".join(out)


def s_glyphs(rnd, p):
    out = [sky(*p["sky"])]
    chars = p.get("chars", "0123456789ABCDEFXZ")
    for col in range(0, W, p.get("col", 13)):
        y = rnd.uniform(-200, 200)
        n = rnd.randint(8, 30)
        for k in range(n):
            a = (k + 1) / n
            c = p["head"] if k == n - 1 else p["glyph"]
            out.append(f"<text x='{col}' y='{f(y + k * 14)}' font-family=\"{FONTS['mono']}\" font-size='12' "
                       f"fill='{c}' opacity='{f(a * 0.9)}'>{html.escape(rnd.choice(chars))}</text>")
    if p.get("figure"):
        out.append(glow(p["figure"][0], p["figure"][1] - 40, 90, p["glyph"], 0.35, "fg"))
        out.append(figure(*p["figure"], "#020502", coat=True))
    return "".join(out)


def s_spiral(rnd, p):
    out = [sky(*p["sky"])]
    cx, cy = p.get("center", (150, 200))
    n = p.get("n", 26)
    for i in range(n):
        s = 520 * (0.88 ** i)
        c = p["colors"][i % len(p["colors"])]
        out.append(f"<rect x='{f(cx - s / 2)}' y='{f(cy - s / 2)}' width='{f(s)}' height='{f(s)}' fill='{c}' "
                   f"transform='rotate({f(i * p.get('turn', 9))} {cx} {cy})'/>")
        if p.get("windows") and s > 60:
            for k in range(6):
                out.append(f"<rect x='{f(cx - s / 2 + 6 + k * s / 7)}' y='{f(cy - s / 2 + 4)}' width='3' height='4' "
                           f"fill='{p['windows']}' opacity='0.5' transform='rotate({f(i * p.get('turn', 9))} {cx} {cy})'/>")
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#0b0b0b")))
    return "".join(out)


def s_rings(rnd, p):
    out = [sky(*p["sky"])]
    cx, cy = p.get("center", (150, 190))
    for i, r in enumerate(range(p.get("rmax", 260), 8, -p.get("dr", 16))):
        out.append(f"<circle cx='{cx}' cy='{cy}' r='{r}' fill='none' stroke='{p['colors'][i % len(p['colors'])]}' "
                   f"stroke-width='{p.get('sw', 6)}' opacity='{f(0.25 + 0.7 * (1 - r / 260))}'/>")
    out.append(glow(cx, cy, p.get("core", 60), p["accent"], 0.9, "core"))
    if p.get("trees"):
        out.append(trees(rnd, p["trees"], p.get("treecolor", "#05080a")))
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#030303"), coat=True))
    return "".join(out)


def trees(rnd, base, color, n=26, hmin=120, hmax=330):
    out = []
    for _ in range(n):
        x = rnd.uniform(-10, W + 10)
        h = rnd.uniform(hmin, hmax)
        w = rnd.uniform(2.5, 7)
        out.append(f"<rect x='{f(x)}' y='{f(base - h)}' width='{f(w)}' height='{f(h + 30)}' fill='{color}'/>")
        for _ in range(3):
            by = rnd.uniform(base - h, base - h * 0.4)
            out.append(f"<line x1='{f(x + w / 2)}' y1='{f(by)}' x2='{f(x + rnd.uniform(-22, 22))}' "
                       f"y2='{f(by - rnd.uniform(6, 20))}' stroke='{color}' stroke-width='1.4'/>")
    out.append(f"<rect x='0' y='{base}' width='{W}' height='{H - base}' fill='{color}'/>")
    return "".join(out)


def pines(rnd, base, color, n=18, hmin=40, hmax=110):
    out = []
    for _ in range(n):
        x, h = rnd.uniform(-10, W + 10), rnd.uniform(hmin, hmax)
        out.append(f"<path d='M{f(x)},{f(base - h)} L{f(x + h * 0.22)},{f(base)} L{f(x - h * 0.22)},{f(base)} Z' "
                   f"fill='{color}'/>")
    return "".join(out)


def s_forest(rnd, p):
    out = [sky(*p["sky"])]
    if p.get("light"):
        out.append(glow(*p["light"], p["accent"], 0.8, "flight"))
    for i, c in enumerate(p["layers"]):
        out.append(trees(rnd, p.get("base", 400) + i * 8, c, n=14 + i * 6, hmin=200 - i * 30, hmax=400))
    if p.get("rain"):
        out.append(rain(rnd, p["rain"], p.get("rain_color", "#c9d6e0"), 0.4))
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#050505"), coat=True))
    if p.get("fog"):
        out.append(fog(p["fog"], 140, p["sky"][-1], 0.5))
    return "".join(out)


def s_mountains(rnd, p):
    out = [sky(*p["sky"])]
    if p.get("sun"):
        sx, sy, sr = p["sun"]
        out.append(glow(sx, sy, sr * 3, p["accent"], 0.55, "msun"))
        out.append(f"<circle cx='{sx}' cy='{sy}' r='{sr}' fill='{p['accent']}'/>")
    for i, c in enumerate(p["layers"]):
        out.append(ridge(rnd, p.get("top", 210) + i * p.get("gap", 42), 30 + i * 6, p.get("rough", 7), c))
        if p.get("mist") and i < len(p["layers"]) - 1:
            out.append(fog(p.get("top", 210) + i * p.get("gap", 42) + 10, 60, p["mist"], 0.4))
    if p.get("pines"):
        out.append(pines(rnd, H - 40, p["pines"], n=22, hmin=50, hmax=130))
        out.append(f"<rect x='0' y='{H - 42}' width='{W}' height='50' fill='{p['pines']}'/>")
    if p.get("flowers"):
        for _ in range(140):
            x, y = rnd.uniform(0, W), rnd.uniform(H - 90, H)
            out.append(f"<circle cx='{f(x)}' cy='{f(y)}' r='{f(rnd.uniform(0.8, 2.4))}' "
                       f"fill='{rnd.choice(p['flowers'])}' opacity='{f(rnd.uniform(0.6, 1))}'/>")
    if p.get("lanterns"):
        for _ in range(p["lanterns"]):
            x, y = rnd.uniform(10, W - 10), rnd.uniform(240, 380)
            out.append(glow(x, y, 9, p.get("lantern", "#ffb347"), 0.9))
            out.append(f"<rect x='{f(x - 1.6)}' y='{f(y - 2.4)}' width='3.2' height='4.8' rx='1' "
                       f"fill='{p.get('lantern', '#ffb347')}'/>")
    if p.get("birds"):
        for _ in range(p["birds"]):
            x, y, s = rnd.uniform(40, 260), rnd.uniform(60, 200), rnd.uniform(3, 7)
            out.append(f"<path d='M{f(x - s)},{f(y - s * 0.4)} Q{f(x - s / 2)},{f(y - s * 0.7)} {f(x)},{f(y)} "
                       f"Q{f(x + s / 2)},{f(y - s * 0.7)} {f(x + s)},{f(y - s * 0.4)}' stroke='{p.get('bird', '#111')}' "
                       "stroke-width='1.2' fill='none'/>")
    if p.get("ship"):
        x, y = p["ship"]
        out.append(f"<path d='M{x - 14},{y} L{x + 14},{y} L{x},{y - 9} Z' fill='#0b0b0d'/>"
                   f"<rect x='{x - 3}' y='{y}' width='6' height='2' fill='{p['accent']}'/>")
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#0d0d0d"), coat=p.get("coat", True)))
    return "".join(out)


def s_rays(rnd, p):
    out = [sky(*p["sky"])]
    cx, cy = p.get("center", (150, 250))
    n = p.get("rays", 28)
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = a0 + math.pi / n
        out.append(f"<path d='M{cx},{cy} L{f(cx + 700 * math.cos(a0))},{f(cy + 700 * math.sin(a0))} "
                   f"L{f(cx + 700 * math.cos(a1))},{f(cy + 700 * math.sin(a1))} Z' fill='{p['ray']}' "
                   f"opacity='{p.get('ray_a', 0.25)}'/>")
    out.append(glow(cx, cy, p.get("core", 110), p["accent"], 0.95, "rcore"))
    if p.get("arches"):
        y = p["arches"]
        out.append(f"<rect x='0' y='{y}' width='{W}' height='{H - y}' fill='{p['stone']}'/>")
        for row, (ah, aw) in enumerate(((60, 30), (44, 22))):
            ry = y + 12 + row * (ah + 14)
            for x in range(4 + row * 6, W, aw + 9):
                out.append(f"<path d='M{x},{ry + ah} L{x},{ry + aw / 2} A{aw / 2},{aw / 2} 0 0 1 {x + aw},{ry + aw / 2} "
                           f"L{x + aw},{ry + ah} Z' fill='{p['arch']}'/>")
    if p.get("ground"):
        out.append(f"<rect x='0' y='{p['ground'][0]}' width='{W}' height='{H}' fill='{p['ground'][1]}'/>")
    if p.get("figure"):
        out.append(figure(*p["figure"], p.get("figcolor", "#0d0805"), coat=True))
    return "".join(out)


def s_jet(rnd, p):
    out = [sky(*p["sky"])]
    out.append(glow(70, 320, 220, p["accent"], 0.55, "jsun"))
    out.append("<path d='M-20,440 C80,380 160,300 230,172' stroke='#ffffff' stroke-width='5' fill='none' opacity='0.55'/>"
               "<path d='M-20,450 C82,388 162,308 236,178' stroke='#ffffff' stroke-width='2' fill='none' opacity='0.3'/>")
    x, y = 238, 160
    out.append(f"<g transform='rotate(-58 {x} {y})'><path d='M{x - 22},{y} L{x + 22},{y - 2} L{x + 26},{y} "
               f"L{x + 22},{y + 2} Z' fill='{p['jet']}'/><path d='M{x + 2},{y} L{x - 8},{y - 16} L{x - 2},{y - 16} "
               f"L{x + 10},{y} L{x - 2},{y + 16} L{x - 8},{y + 16} Z' fill='{p['jet']}'/>"
               f"<path d='M{x - 18},{y} L{x - 24},{y - 7} L{x - 20},{y - 7} L{x - 12},{y} Z' fill='{p['jet']}'/></g>")
    out.append(ridge(rnd, 390, 18, 5, p["land"]))
    return "".join(out)


def s_facade(rnd, p):
    out = [sky(*p["sky"])]
    bx, by, bw, bh = 40, 192, 220, 152
    out.append(f"<rect x='0' y='{by + bh - 4}' width='{W}' height='{H}' fill='{p['ground']}'/>")
    out.append(pines(rnd, by + bh, p["pines"], n=16, hmin=50, hmax=100))
    out.append(f"<rect x='{bx}' y='{by}' width='{bw}' height='{bh}' fill='{p['wall']}'/>")
    out.append(f"<rect x='{bx + 70}' y='{by - 34}' width='80' height='40' fill='{p['wall']}'/>"
               f"<path d='M{bx + 64},{by - 34} L{bx + 110},{by - 54} L{bx + 156},{by - 34} Z' fill='{p['roof']}'/>"
               f"<rect x='{bx - 6}' y='{by - 6}' width='{bw + 12}' height='10' fill='{p['roof']}'/>")
    for row in range(4):
        for col in range(9):
            if row == 3 and 3 <= col <= 5:
                continue
            x, y = bx + 12 + col * 23, by + 32 + row * 28
            out.append(f"<rect x='{x}' y='{y}' width='12' height='18' rx='6' fill='{p['window']}'/>")
    for col in range(3):
        out.append(f"<rect x='{bx + 82 + col * 20}' y='{by - 26}' width='10' height='14' rx='5' fill='{p['window']}'/>")
    out.append(f"<rect x='{bx + 92}' y='{by + bh - 40}' width='36' height='40' fill='{p['door']}'/>"
               f"<path d='M{bx + 92},{by + bh} L{bx + 128},{by + bh} L{bx + 150},{H} L{bx + 70},{H} Z' fill='{p['carpet']}'/>")
    out.append(f"<rect x='{bx + 60}' y='{by + 10}' width='100' height='12' fill='{p['sign']}'/>")
    return "".join(out)


def s_manor(rnd, p):
    out = [sky(*p["sky"])]
    mx, my, mr = p["moon"]
    out.append(glow(mx, my, mr * 3, p["accent"], 0.5, "mmoon"))
    out.append(f"<circle cx='{mx}' cy='{my}' r='{mr}' fill='{p['accent']}'/>")
    out.append(ridge(rnd, 330, 10, 3, p["hill"]))
    c = p["house"]
    out.append(f"<rect x='60' y='240' width='180' height='100' fill='{c}'/>"
               f"<path d='M50,242 L150,190 L250,242 Z' fill='{c}'/>"
               f"<rect x='70' y='200' width='34' height='60' fill='{c}'/><path d='M64,202 L87,160 L110,202 Z' fill='{c}'/>"
               f"<rect x='196' y='196' width='34' height='60' fill='{c}'/><path d='M190,198 L213,150 L236,198 Z' fill='{c}'/>"
               f"<rect x='140' y='160' width='8' height='30' fill='{c}'/>")
    for x, y in ((78, 214), (204, 210), (90, 270), (120, 270), (170, 270), (200, 270), (145, 220), (110, 300),
                 (180, 300)):
        on = rnd.random() < 0.6
        out.append(f"<rect x='{x}' y='{y}' width='10' height='14' fill='{p['window'] if on else '#141010'}'/>")
    for _ in range(60):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        out.append(f"<ellipse cx='{f(x)}' cy='{f(y)}' rx='{f(rnd.uniform(2, 4.5))}' ry='{f(rnd.uniform(1, 2))}' "
                   f"fill='{rnd.choice(p['leaves'])}' opacity='{f(rnd.uniform(0.5, 0.95))}' "
                   f"transform='rotate({f(rnd.uniform(0, 180))} {f(x)} {f(y)})'/>")
    return "".join(out)


def s_stage(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['bg']}'/>"]
    for i in range(14):                                   # curtain folds
        x = i * 22 - 4
        out.append(f"<defs>{lin(f'cf{i}', [(0, p['curtain'][0]), (0.5, p['curtain'][1]), (1, p['curtain'][0])], 1, 0)}"
                   f"</defs><rect x='{x}' y='0' width='23' height='{H}' fill='url(#cf{i})' opacity='0.9'/>")
    out.append(f"<defs>{lin('beam', [(0, '#fff8e0', 0.55), (1, '#fff8e0', 0.05)])}</defs>"
               f"<path d='M135,0 L165,0 L230,{H - 70} L70,{H - 70} Z' fill='url(#beam)'/>")
    out.append(f"<ellipse cx='150' cy='{H - 70}' rx='95' ry='16' fill='#fff2cc' opacity='0.35'/>"
               f"<rect x='0' y='{H - 70}' width='{W}' height='70' fill='{p['floor']}'/>")
    if p.get("hat"):
        out.append(f"<rect x='126' y='{H - 128}' width='48' height='50' fill='#0b0b0b'/>"
                   f"<ellipse cx='150' cy='{H - 78}' rx='40' ry='7' fill='#0b0b0b'/>"
                   f"<rect x='126' y='{H - 94}' width='48' height='7' fill='{p['accent']}'/>")
        for _ in range(16):
            x, y = 150 + rnd.uniform(-60, 60), H - 150 - rnd.uniform(0, 160)
            out.append(f"<circle cx='{f(x)}' cy='{f(y)}' r='{f(rnd.uniform(0.8, 2))}' fill='#fff6d0' opacity='0.8'/>")
    if p.get("cymbal"):
        out.append(f"<line x1='150' y1='{H - 70}' x2='150' y2='{H - 190}' stroke='#c9c2ae' stroke-width='3'/>"
                   f"<ellipse cx='150' cy='{H - 192}' rx='62' ry='9' fill='{p['accent']}'/>"
                   f"<ellipse cx='150' cy='{H - 194}' rx='62' ry='6' fill='#fff0b3' opacity='0.4'/>"
                   f"<line x1='60' y1='{H - 260}' x2='120' y2='{H - 210}' stroke='#e8d9b5' stroke-width='3'/>")
        for i in range(5):
            out.append(f"<circle cx='{f(70 + i * 5)}' cy='{f(H - 268 - i * 8)}' r='{1.5 + i * 0.4}' fill='{p['blood']}' "
                       "opacity='0.85'/>")
    return "".join(out)


def s_stairs(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['top']}'/>"]
    out.append(f"<rect x='0' y='0' width='{W}' height='120' fill='{p['sky']}'/>")
    steps = 12
    for i in range(steps):
        y = 120 + i * 28
        x = 300 - (i + 1) * 30
        out.append(f"<rect x='{x}' y='{y}' width='{W}' height='28' fill='{p['step'][i % 2]}'/>")
    out.append(f"<path d='M0,{H} L0,300 L300,{H} Z' fill='{p['under']}' opacity='0.85'/>")
    out.append(f"<rect x='18' y='48' width='110' height='62' fill='{p['window']}' opacity='0.9'/>"
               f"<rect x='18' y='48' width='110' height='62' fill='none' stroke='{p['under']}' stroke-width='4'/>"
               f"<line x1='73' y1='48' x2='73' y2='110' stroke='{p['under']}' stroke-width='2'/>")
    out.append(figure(206, 176, 30, "#0e0e0e"))
    out.append(f"<rect x='60' y='{H - 40}' width='44' height='2' fill='{p['under']}'/>")
    return "".join(out)


def s_network(rnd, p):
    out = [sky(*p["sky"])]
    pts = [(rnd.uniform(10, W - 10), rnd.uniform(20, H - 140)) for _ in range(46)]
    for i, (x, y) in enumerate(pts):
        for j in range(i + 1, len(pts)):
            x2, y2 = pts[j]
            if (x - x2) ** 2 + (y - y2) ** 2 < 70 ** 2:
                out.append(f"<line x1='{f(x)}' y1='{f(y)}' x2='{f(x2)}' y2='{f(y2)}' stroke='{p['line']}' "
                           "stroke-width='0.7' opacity='0.55'/>")
    for x, y in pts:
        out.append(f"<circle cx='{f(x)}' cy='{f(y)}' r='{f(rnd.uniform(1.5, 4))}' fill='{p['node']}'/>")
    out.append(glow(150, 170, 70, p["node"], 0.6, "nglow"))
    out.append(f"<circle cx='150' cy='170' r='9' fill='{p['node']}'/>")
    return "".join(out)


def s_cipher(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['paper']}'/>"]
    sym = "ΔΘΛΞΠΣΦΨΩ+○◑▲▽◇⊕⊗∴KZRSVJ"
    for row in range(16):
        for col in range(14):
            ch = rnd.choice(sym)
            out.append(f"<text x='{12 + col * 20.5}' y='{58 + row * 22}' font-family=\"{FONTS['type']}\" "
                       f"font-size='15' fill='{p['ink']}' opacity='{f(rnd.uniform(0.45, 0.85))}'>{html.escape(ch)}</text>")
    out.append(f"<circle cx='150' cy='170' r='70' fill='none' stroke='{p['accent']}' stroke-width='5' opacity='0.85'/>"
               f"<line x1='150' y1='86' x2='150' y2='254' stroke='{p['accent']}' stroke-width='5' opacity='0.85'/>"
               f"<line x1='66' y1='170' x2='234' y2='170' stroke='{p['accent']}' stroke-width='5' opacity='0.85'/>")
    out.append(f"<defs>{lin('pfade', [(0, p['paper'], 0), (1, '#1a1410', 0.95)])}</defs>"
               f"<rect x='0' y='240' width='{W}' height='{H - 240}' fill='url(#pfade)'/>")
    return "".join(out)


def s_tower(rnd, p):
    out = [sky(*p["sky"])]
    out.append(glow(*p["glow"], p["accent"], 0.9, "tglow"))
    if p.get("burst"):
        cx, cy = p["glow"][:2]
        for r in (40, 70, 105):
            out.append(f"<circle cx='{cx}' cy='{cy}' r='{r}' fill='none' stroke='{p['burst']}' stroke-width='2' "
                       f"opacity='{f(0.9 - r / 160)}'/>")
        for _ in range(90):
            a, d = rnd.uniform(0, 6.28), rnd.uniform(10, 140)
            out.append(f"<circle cx='{f(cx + d * math.cos(a))}' cy='{f(cy + d * math.sin(a) * 0.8)}' "
                       f"r='{f(rnd.uniform(0.5, 2.2))}' fill='{p['burst']}' opacity='{f(rnd.uniform(0.3, 0.95))}'/>")
    for (x, w, h) in p.get("towers", []):
        base = p["base"]
        out.append(f"<path d='M{x - w / 2},{base} C{x - w * 0.28},{base - h * 0.6} {x - w * 0.28},{base - h * 0.75} "
                   f"{x - w * 0.36},{base - h} L{x + w * 0.36},{base - h} C{x + w * 0.28},{base - h * 0.75} "
                   f"{x + w * 0.28},{base - h * 0.6} {x + w / 2},{base} Z' fill='{p['dark']}'/>")
    if p.get("lattice"):
        x, base, h = p["lattice"]
        out.append(f"<path d='M{x - 22},{base} L{x - 4},{base - h} L{x + 4},{base - h} L{x + 22},{base}' "
                   f"stroke='{p['dark']}' stroke-width='3' fill='none'/>")
        for k in range(8):
            t = k / 8
            out.append(f"<line x1='{f(x - 22 + 18 * t)}' y1='{f(base - h * t)}' x2='{f(x + 22 - 18 * t)}' "
                       f"y2='{f(base - h * (t + 0.125))}' stroke='{p['dark']}' stroke-width='1.4'/>"
                       f"<line x1='{f(x + 22 - 18 * t)}' y1='{f(base - h * t)}' x2='{f(x - 22 + 18 * t)}' "
                       f"y2='{f(base - h * (t + 0.125))}' stroke='{p['dark']}' stroke-width='1.4'/>")
        out.append(f"<rect x='{x - 8}' y='{base - h - 12}' width='16' height='12' fill='{p['dark']}'/>")
    out.append(f"<rect x='0' y='{p['base']}' width='{W}' height='{H}' fill='{p['dark']}'/>")
    if p.get("particles"):
        for _ in range(p["particles"]):
            out.append(f"<circle cx='{f(rnd.uniform(0, W))}' cy='{f(rnd.uniform(0, p['base']))}' "
                       f"r='{f(rnd.uniform(0.4, 1.6))}' fill='{p['accent']}' opacity='{f(rnd.uniform(0.2, 0.8))}'/>")
    if p.get("figure"):
        out.append(figure(*p["figure"], p["dark"], coat=True))
    return "".join(out)


def s_beach(rnd, p):
    out = [sky(*p["sky"])]
    out.append(glow(220, 200, 160, p["accent"], 0.45, "bsun"))
    out.append(f"<rect x='0' y='250' width='{W}' height='60' fill='{p['sea']}'/>")
    for i in range(6):
        out.append(f"<rect x='{f(rnd.uniform(0, 200))}' y='{256 + i * 9}' width='{f(rnd.uniform(40, 120))}' "
                   f"height='1.4' fill='#ffffff' opacity='0.35'/>")
    out.append(dune(rnd, 300, 6, p["sand"], 1.2))
    for i in range(6):                                  # the same soldier, again and again, fading
        x = 60 + i * 34
        s = 70 - i * 6
        out.append(f"<g opacity='{f(1 - i * 0.15)}'>{figure(x, 400 - i * 14, s, p['fig'])}"
                   f"<rect x='{f(x - s * 0.28)}' y='{f(400 - i * 14 - s * 0.72)}' width='{f(s * 0.56)}' "
                   f"height='{f(s * 0.3)}' rx='3' fill='{p['fig']}'/></g>")
    out.append(f"<line x1='0' y1='190' x2='{W}' y2='150' stroke='{p['accent']}' stroke-width='1' opacity='0.5'/>")
    return "".join(out)


def s_tiles(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['tile']}'/>"]
    for row in range(0, H, 16):
        off = 0 if (row // 16) % 2 == 0 else -16
        for x in range(off, W, 32):
            out.append(f"<rect x='{x + 1}' y='{row + 1}' width='30' height='14' rx='1.5' fill='{p['tile_hi']}' "
                       f"opacity='{f(rnd.uniform(0.86, 1))}'/>")
    out.append(f"<defs>{lin('tfade', [(0, '#000', 0.05), (1, '#000', 0.6)])}</defs>"
               f"<rect width='{W}' height='{H}' fill='url(#tfade)'/>")
    out.append(f"<rect x='0' y='112' width='{W}' height='6' fill='#9aa3a8'/>")          # the ticket rail
    for i, (x, y, rot) in enumerate(((50, 112, -4), (120, 112, 3), (192, 112, -2))):
        out.append(f"<g transform='rotate({rot} {x + 30} {y})'><rect x='{x}' y='{y}' width='54' height='86' "
                   f"fill='#fbf8ef'/>" + "".join(f"<rect x='{x + 6}' y='{y + 12 + k * 9}' width='{f(rnd.uniform(20, 42))}' "
                                                f"height='2.5' fill='#333'/>" for k in range(7))
                   + f"<rect x='{x + 22}' y='{y - 6}' width='10' height='10' rx='5' fill='{p['accent']}'/></g>")
    out.append("<ellipse cx='150' cy='300' rx='92' ry='30' fill='#e9ecef'/>"
               "<ellipse cx='150' cy='296' rx='72' ry='20' fill='#ffffff'/>"
               "<path d='M80,250 L230,236 L232,242 L84,258 Z' fill='#c9ced4'/>"
               "<rect x='224' y='232' width='44' height='12' rx='3' fill='#1b1b1b' transform='rotate(-5 224 232)'/>")
    return "".join(out)


def s_pitch(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['grass'][0]}'/>"]
    for i in range(0, H, 40):
        out.append(f"<rect x='0' y='{i}' width='{W}' height='20' fill='{p['grass'][1]}'/>")
    ln = "fill='none' stroke='#f4f7f2' stroke-width='3' opacity='0.85'"
    out.append(f"<rect x='18' y='18' width='264' height='414' {ln}/><line x1='18' y1='225' x2='282' y2='225' "
               f"stroke='#f4f7f2' stroke-width='3' opacity='0.85'/><circle cx='150' cy='225' r='48' {ln}/>"
               f"<rect x='80' y='18' width='140' height='56' {ln}/><rect x='80' y='376' width='140' height='56' {ln}/>")
    out.append("<circle cx='150' cy='225' r='13' fill='#fafafa'/><path d='M150,216 l6,5 l-2,7 h-8 l-2,-7 Z' "
               "fill='#1d1d1d'/>")
    out.append("<ellipse cx='156' cy='240' rx='14' ry='4' fill='#000' opacity='0.25'/>")
    out.append(f"<rect x='0' y='0' width='{W}' height='{H}' fill='{p['tint']}' opacity='0.15'/>")
    return "".join(out)


def s_alchemy(rnd, p):
    out = [sky(*p["sky"])]
    cx, cy = 150, 190
    st = f"fill='none' stroke='{p['line']}' stroke-width='2.2'"
    out.append(glow(cx, cy, 170, p["accent"], 0.5, "aglow"))
    out.append(f"<circle cx='{cx}' cy='{cy}' r='118' {st}/><circle cx='{cx}' cy='{cy}' r='104' {st}/>"
               f"<circle cx='{cx}' cy='{cy}' r='40' {st}/>")
    for k, n in ((0, 3), (1, 4)):
        pts = [(cx + 104 * math.cos(-math.pi / 2 + 2 * math.pi * i / n + k * math.pi / 4),
                cy + 104 * math.sin(-math.pi / 2 + 2 * math.pi * i / n + k * math.pi / 4)) for i in range(n)]
        out.append(f"<path d='M{' L'.join(f'{f(x)},{f(y)}' for x, y in pts)} Z' {st}/>")
    for i in range(12):
        a = 2 * math.pi * i / 12
        out.append(f"<circle cx='{f(cx + 111 * math.cos(a))}' cy='{f(cy + 111 * math.sin(a))}' r='3' "
                   f"fill='{p['line']}'/>")
    for _ in range(50):
        a, d = rnd.uniform(0, 6.28), rnd.uniform(120, 200)
        out.append(f"<circle cx='{f(cx + d * math.cos(a))}' cy='{f(cy + d * math.sin(a))}' r='{f(rnd.uniform(0.6, 2))}' "
                   f"fill='{p['accent']}' opacity='{f(rnd.uniform(0.3, 0.9))}'/>")
    return "".join(out)


def s_pop(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['bg']}'/>"]
    for i in range(-6, 20):
        out.append(f"<rect x='{i * 30}' y='-50' width='14' height='600' fill='{p['stripe']}' opacity='0.55' "
                   f"transform='rotate(20 150 225)'/>")
    for (x, y, r, c) in p["dots"]:
        out.append(f"<circle cx='{x}' cy='{y}' r='{r}' fill='{c}'/>")
    if p.get("keyhole"):
        x, y = p["keyhole"]
        out.append(f"<circle cx='{x}' cy='{y}' r='26' fill='{p['ink']}'/><path d='M{x - 14},{y + 10} L{x + 14},{y + 10} "
                   f"L{x + 22},{y + 70} L{x - 22},{y + 70} Z' fill='{p['ink']}'/>")
    if p.get("notes"):
        for _ in range(9):
            x, y = rnd.uniform(20, 280), rnd.uniform(40, 300)
            out.append(f"<circle cx='{f(x)}' cy='{f(y)}' r='5' fill='{p['ink']}'/><rect x='{f(x + 3.6)}' y='{f(y - 22)}' "
                       f"width='2' height='22' fill='{p['ink']}'/>")
    if p.get("ship"):
        x, y = p["ship"]
        out.append(f"<path d='M{x - 30},{y + 6} L{x + 30},{y - 4} L{x + 36},{y} L{x - 26},{y + 12} Z' fill='{p['ink']}'/>"
                   f"<path d='M{x - 6},{y + 2} L{x - 20},{y - 18} L{x - 10},{y - 18} L{x + 8},{y} Z' fill='{p['ink']}'/>")
    return "".join(out)


def s_overgrown(rnd, p):
    out = [sky(*p["sky"])]
    out.append(glow(210, 120, 130, p["accent"], 0.5, "osun"))
    out.append(buildings(rnd, 380, 120, 300, p["far"], wmin=26, wmax=52, spires=0.1))
    for _ in range(140):                                    # leaves over the towers
        x, y = rnd.uniform(0, W), rnd.uniform(160, 400)
        out.append(f"<circle cx='{f(x)}' cy='{f(y)}' r='{f(rnd.uniform(3, 11))}' fill='{rnd.choice(p['green'])}' "
                   f"opacity='{f(rnd.uniform(0.55, 0.95))}'/>")
    out.append(fog(250, 140, p["sky"][-1], 0.45))
    out.append(f"<rect x='0' y='380' width='{W}' height='{H}' fill='{p['ground']}'/>")
    for _ in range(80):
        x = rnd.uniform(0, W)
        out.append(f"<line x1='{f(x)}' y1='{H}' x2='{f(x + rnd.uniform(-6, 6))}' y2='{f(380 - rnd.uniform(0, 30))}' "
                   f"stroke='{rnd.choice(p['green'])}' stroke-width='1.2'/>")
    out.append(figure(118, 418, 46, "#0a0d08"))
    out.append(figure(146, 418, 32, "#0a0d08"))
    return "".join(out)


def s_rooftops(rnd, p):
    out = [sky(*p["sky"])]
    out.append(glow(90, 150, 120, p["accent"], 0.4, "rlamp"))
    x = -6
    while x < W:
        w, h = rnd.uniform(30, 60), rnd.uniform(70, 150)
        base = 330
        out.append(f"<path d='M{f(x)},{base} L{f(x)},{f(base - h)} L{f(x + w / 2)},{f(base - h - 26)} "
                   f"L{f(x + w)},{f(base - h)} L{f(x + w)},{base} Z' fill='{p['roof']}'/>")
        for c in range(rnd.randint(1, 3)):
            cx = x + rnd.uniform(4, w - 10)
            out.append(f"<rect x='{f(cx)}' y='{f(base - h - 20)}' width='7' height='22' fill='{p['roof']}'/>"
                       f"<rect x='{f(cx + 1)}' y='{f(base - h - 26)}' width='2' height='6' fill='{p['roof']}'/>"
                       f"<rect x='{f(cx + 4)}' y='{f(base - h - 25)}' width='2' height='5' fill='{p['roof']}'/>")
        if rnd.random() < 0.6:
            out.append(f"<rect x='{f(x + w / 2 - 4)}' y='{f(base - h + 20)}' width='8' height='11' fill='{p['window']}' "
                       "opacity='0.8'/>")
        x += w
    out.append(f"<rect x='0' y='328' width='{W}' height='{H}' fill='{p['roof']}'/>")
    out.append(rain(rnd, 260, "#d5dde6", 0.35, -3))
    out.append(figure(214, 330, 44, "#06070a", coat=True))
    return "".join(out)


def s_snow(rnd, p):
    out = [sky(*p["sky"])]
    out.append(f"<rect x='0' y='240' width='{W}' height='{H}' fill='{p['snow']}'/>")
    out.append(f"<line x1='0' y1='240' x2='{W}' y2='240' stroke='{p['line']}' stroke-width='0.8' opacity='0.6'/>")
    for x in range(-10, W + 20, 34):                         # a fence running to the horizon
        out.append(f"<rect x='{x}' y='300' width='3' height='26' fill='{p['ink']}' opacity='0.7'/>")
    out.append(f"<rect x='0' y='306' width='{W}' height='1.2' fill='{p['ink']}' opacity='0.6'/>")
    tx, ty = p["tree"]
    out.append(f"<rect x='{tx - 2}' y='{ty - 70}' width='4' height='70' fill='{p['ink']}'/>")
    for _ in range(14):
        by = ty - rnd.uniform(30, 70)
        out.append(f"<line x1='{tx}' y1='{f(by)}' x2='{f(tx + rnd.uniform(-34, 34))}' y2='{f(by - rnd.uniform(8, 30))}' "
                   f"stroke='{p['ink']}' stroke-width='1.3'/>")
    out.append(f"<rect x='{p['car'][0]}' y='{p['car'][1]}' width='20' height='7' rx='2' fill='{p['accent']}'/>"
               f"<path d='M{p['car'][0] + 2},{p['car'][1] + 9} l-26,40' stroke='{p['accent']}' stroke-width='1.4' "
               "stroke-dasharray='2 4' opacity='0.8'/>")
    for _ in range(200):
        out.append(f"<circle cx='{f(rnd.uniform(0, W))}' cy='{f(rnd.uniform(0, H))}' r='{f(rnd.uniform(0.5, 1.8))}' "
                   f"fill='#ffffff' opacity='{f(rnd.uniform(0.4, 0.95))}'/>")
    return "".join(out)


def s_jungle(rnd, p):
    out = [sky(*p["sky"])]
    out.append(glow(150, 190, 160, p["accent"], 0.45, "jglow"))
    for i, c in enumerate(p["layers"]):
        out.append(ridge(rnd, 220 + i * 46, 36, 9, c))
        out.append(fog(214 + i * 46, 70, p["mist"], 0.45))
    for _ in range(9):                                     # palm crowns on the near ridge
        x, y = rnd.uniform(0, W), rnd.uniform(330, 380)
        out.append(f"<line x1='{f(x)}' y1='{H}' x2='{f(x + rnd.uniform(-8, 8))}' y2='{f(y)}' stroke='{p['near']}' "
                   "stroke-width='3'/>")
        for k in range(7):
            a = -math.pi + k * math.pi / 6
            out.append(f"<path d='M{f(x)},{f(y)} Q{f(x + 16 * math.cos(a))},{f(y - 10 + 10 * math.sin(a))} "
                       f"{f(x + 30 * math.cos(a))},{f(y + 6 + 14 * math.sin(a) * 0.4)}' stroke='{p['near']}' "
                       "stroke-width='3' fill='none'/>")
    out.append(f"<rect x='0' y='{H - 30}' width='{W}' height='30' fill='{p['near']}'/>")
    for _ in range(5):                                     # a flight of something large, far off
        x, y, s = rnd.uniform(60, 250), rnd.uniform(90, 170), rnd.uniform(6, 12)
        out.append(f"<path d='M{f(x - s * 1.8)},{f(y)} L{f(x)},{f(y - s * 0.3)} L{f(x + s * 1.8)},{f(y)} "
                   f"L{f(x)},{f(y + s * 0.35)} Z' fill='{p['near']}' opacity='0.8'/>")
    return "".join(out)


def s_glassroom(rnd, p):
    out = [f"<rect width='{W}' height='{H}' fill='{p['bg']}'/>"]
    out.append(f"<path d='M0,340 L{W},340 L{W},{H} L0,{H} Z' fill='{p['floor']}'/>")
    out.append(pines(rnd, 330, p["forest"], n=30, hmin=60, hmax=160))
    for x in range(0, W + 1, 60):
        out.append(f"<rect x='{x - 2}' y='0' width='4' height='340' fill='{p['frame']}'/>")
    out.append(f"<rect x='0' y='0' width='{W}' height='{H}' fill='{p['glass']}' opacity='0.18'/>")
    out.append(glow(150, 220, 130, p["accent"], 0.6, "gglow"))
    out.append(f"<rect x='128' y='130' width='44' height='190' rx='20' fill='none' stroke='{p['accent']}' "
               "stroke-width='2.5'/>")
    for k in range(7):
        out.append(f"<line x1='131' y1='{150 + k * 24}' x2='169' y2='{150 + k * 24}' stroke='{p['accent']}' "
                   "stroke-width='1' opacity='0.7'/>")
    out.append(f"<circle cx='150' cy='112' r='15' fill='none' stroke='{p['accent']}' stroke-width='2.5'/>")
    return "".join(out)


SCENES = {k[2:]: v for k, v in dict(globals()).items() if k.startswith("s_") and callable(v)}


# ------------------------------------------------------------------------------------------------ the titles
# slug: (scene, palette and scene options, type: (lines, font, weight, colour, spacing, place), tagline)
# place: "top" or "bottom"; a line starting with "~" is set small (a subtitle). Taglines are written for this demo.
DESIGNS = {
    "heat": ("skyline", dict(sky=("#0b1730", "#3b5d8f", "#1d3560"), far="#16243e", near="#070b14", ground="#05070c",
                             windows="#ffd27a", lit=0.32, reflect="#ffd27a", moon=(236, 176, 14), accent="#dfe8f5"),
             (["HEAT"], "cond", 800, "#f2f5fa", 0.34, "top"), "Two professionals. One city that never sleeps."),
    "the-matrix": ("glyphs", dict(sky=("#000300", "#021204"), glyph="#22c55e", head="#d7ffe0",
                                  chars="01アイウエオカキクケコサシスセソ7Z", figure=(150, 420, 120)),
                   (["THE MATRIX"], "mono", 700, "#cfffd9", 0.18, "top"), "What if the world is a program?"),
    "inception": ("spiral", dict(sky=("#1c2430", "#576474"), colors=("#2e3946", "#3e4b5b", "#505f71", "#6b7a8c"),
                                 windows="#f3d9a4", turn=11, figure=(150, 420, 46), figcolor="#0d1117"),
                  (["INCEPTION"], "din", 700, "#f4f1ea", 0.28, "top"), "The deepest place is the mind."),
    "interstellar": ("space", dict(sky=("#03040a", "#0d1424"), eclipse=(150, 190, 44), accent="#ffc979",
                                   water=330, water_color="#1a2a44", figure=(78, 352, 22), stars=200),
                     (["INTERSTELLAR"], "geo", 500, "#f3efe6", 0.3, "bottom"), "Home is a distance, not a place."),
    "blade-runner-2049": ("haze", dict(sky=("#2a0d06", "#f08a2c", "#a63b10"), accent="#ffb25c", sun=(150, 220, 200),
                                       shapes=[("pyramid", 150, 330, 230, 170, "#5a1f09", 0.75),
                                               ("block", 22, 210, 40, 120, "#6d2a0d", 0.55),
                                               ("block", 238, 190, 46, 140, "#6d2a0d", 0.55),
                                               ("fog", 220, 160, "#f6a24f", 0.55)],
                                       ground_y=330, ground="#2b0f06", figure=(150, 400, 58), coat=True,
                                       lines=(6, 345)),
                          (["BLADE RUNNER", "2049"], "geo", 500, "#fff3e4", 0.32, "top"),
                          "Thirty years on, the rain has turned to dust."),
    "mad-max-fury-road": ("desert", dict(sky=("#ff7a1a", "#ffd26a"), sun_color="#fff0c2", sun=(80, 170, 40),
                                         layers=("#e08a3c", "#c66a24", "#9a4a17"), horizon=260, road="#5a2c12",
                                         dust=(200, 300), dust_color="#d1844b", lines="#ffd07a",
                                         tagcolor="#fff0dc"),
                          (["MAD MAX", "~FURY ROAD"], "impact", 400, "#1d0b03", 0.06, "top"),
                          "The road takes everything."),
    "the-dark-knight": ("skyline", dict(sky=("#05070a", "#3a1a08", "#10131a"), fire="#ff6a1a", far="#141820",
                                        near="#050608", ground="#030405", windows="#ffb15a", lit=0.12,
                                        figure=(150, 384, 70), figcolor="#020203"),
                        (["THE DARK", "KNIGHT"], "copper", 700, "#e9edf2", 0.22, "top"),
                        "A city gets the hero it can stand."),
    "arrival": ("haze", dict(sky=("#9aa7ad", "#d8dcd6"), accent="#ffffff",
                             shapes=[("fog", 120, 120, "#eef0ec", 0.6), ("shell", 150, 210, 46, 118, "#2c3236", 0.88),
                                     ("fog", 260, 80, "#e9ece8", 0.7)],
                             ground_y=330, ground="#5f6d5a", grass="#2f3a2c", figure=(120, 380, 30), coat=False,
                             figcolor="#2a2f2b", tagcolor="#f4f6f2"),
                (["ARRIVAL"], "helv", 300, "#1d2226", 0.5, "top"), "Every word is a door."),
    "dune": ("desert", dict(sky=("#c9772f", "#f1c27d"), sun_color="#fff1cf", sun=(210, 150, 36),
                            layers=("#e2a45e", "#cf8a45", "#b26c30", "#8f5222"), horizon=250, gap=42, amp=18,
                            figure=(110, 330, 26), figcolor="#3b1f0b", shadow=True,
                            tagcolor="#fff1dc"),
             (["DUNE"], "optima", 400, "#2b1606", 0.6, "top"), "The desert keeps the future."),
    "parasite": ("stairs", dict(top="#d9d2c2", sky="#9fb7a8", step=("#bfb5a2", "#a99f8c"), under="#2c2a26",
                                window="#cfe2d4"),
                 (["PARASITE"], "helv", 800, "#1b1a17", 0.08, "bottom"), "Everyone has a plan."),
    "whiplash": ("stage", dict(bg="#090606", curtain=("#120707", "#2a0b0b"), floor="#0d0909", accent="#d9a933",
                               cymbal=True, blood="#c4161c"),
                 (["WHIPLASH"], "impact", 400, "#f3c64a", 0.06, "top"), "Practice until the sticks break."),
    "gladiator": ("rays", dict(sky=("#3a1606", "#d98a3a"), ray="#ffcf8a", ray_a=0.18, accent="#ffe0a8",
                               center=(150, 230), arches=300, stone="#5a2c12", arch="#2a1206",
                               figure=(150, 300, 70), figcolor="#140804"),
                  (["GLADIATOR"], "copper", 700, "#fbe6c4", 0.22, "top"), "One arena. One name."),
    "jurassic-park": ("jungle", dict(sky=("#ffb36b", "#f7e2a8"), accent="#fff2c9",
                                     layers=("#5f7c56", "#3e5a3b", "#25392a"), mist="#f3e6c2", near="#0f1a12"),
                      (["JURASSIC", "PARK"], "rock", 800, "#fff4dc", 0.1, "top"), "An island that remembers."),
    "alien": ("corridor", dict(wall="#0a0f0b", ceiling="#0d140f", floor="#050806", left="#0c120e", right="#0f1611",
                               rib="#2c4232", door="#9cff9c", door_glow=140, vp=(150, 230, 30, 46),
                               mist="#1b3a22"),
              (["ALIEN"], "helv", 300, "#e6ffe9", 1.0, "top"), "The crew woke up too early."),
    "the-prestige": ("stage", dict(bg="#0a0606", curtain=("#2a0608", "#6e0f16"), floor="#120909", accent="#b51c24",
                                   hat=True),
                     (["THE PRESTIGE"], "didot", 400, "#f4e9d6", 0.2, "top"), "Every trick has a price."),
    "sicario": ("desert", dict(sky=("#1b1426", "#c4643a", "#6b2f3a"), sun_color="#ffb070", sun=(150, 268, 30),
                               layers=("#3a2230", "#24151d"), horizon=290, gap=50, amp=6, fence=350,
                               fence_color="#0e0a0d"),
                (["SICARIO"], "helv", 300, "#f3e3da", 0.6, "top"), "The border is a line someone drew."),
    "drive": ("skyline", dict(sky=("#13061e", "#ff4fa3", "#3a0f4a"), far="#2a0f38", near="#0b0510", ground="#07030b",
                              windows="#ff9bd2", lit=0.15, reflect="#ff6fb7", car="#ff2a4d", base=330),
              (["DRIVE"], "marker", 400, "#ff5fae", 0.06, "top"), "Night shift, no questions."),
    "oppenheimer": ("tower", dict(sky=("#090502", "#4a1b06"), glow=(150, 210, 190), accent="#ff9a2e",
                                  burst="#ffd27a", base=380, dark="#070403", lattice=(150, 380, 120)),
                    (["OPPENHEIMER"], "bask", 400, "#f8e7cf", 0.16, "top"), "A flash, then a new century."),
    "top-gun-maverick": ("jet", dict(sky=("#e86a1c", "#ffd77a"), accent="#fff1c4", jet="#1c1410", land="#5a2a10", tagcolor="#fff1dc"),
                         (["TOP GUN", "~MAVERICK"], "impact", 400, "#2a1206", 0.08, "top"),
                         "Higher, faster, one more time."),
    "knives-out": ("manor", dict(sky=("#1b1022", "#55304a"), moon=(220, 80, 22), accent="#f8e7c4", hill="#120a12",
                                 house="#0d080d", window="#ffd06a", leaves=("#c4561e", "#e39a2d", "#8a2c16")),
                   (["KNIVES OUT"], "bodoni", 700, "#f6e6c8", 0.14, "bottom"), "Everyone had a reason."),
    "the-social-network": ("network", dict(sky=("#0b1a33", "#1f4d8c"), line="#8fb8ff", node="#e6f0ff"),
                           (["THE SOCIAL", "NETWORK"], "helv", 300, "#f2f6ff", 0.18, "bottom"),
                           "It started in a dorm room."),
    "zodiac": ("cipher", dict(paper="#d9cfb8", ink="#2b241c", accent="#a3241c",
                         tagcolor="#2b241c"),
               (["ZODIAC"], "type", 700, "#f3ead6", 0.5, "bottom"), "The letters kept coming."),
    "no-country-for-old-men": ("desert", dict(sky=("#6e8fa6", "#e9d3a3"), sun_color="#fff4d6", sun=(240, 300, 14),
                                              layers=("#b99a6a", "#9a7a4e", "#6d5434"), horizon=300, gap=40, amp=4,
                                              figure=(92, 382, 44), figcolor="#1e140a", shadow=True),
                               (["NO COUNTRY", "~FOR OLD MEN"], "hoefler", 600, "#1b130a", 0.14, "top"),
                               "There is no clean way out."),
    "gravity": ("space", dict(sky=("#000000", "#070b14"), limb=("#2a6fb8", "#0b2340"), astronaut=(178, 180),
                              stars=140),
                (["GRAVITY"], "helv", 200, "#eef4fa", 0.7, "top"), "Four hundred miles up, alone."),
    "edge-of-tomorrow": ("beach", dict(sky=("#3d4450", "#b9a687"), accent="#ffd59a", sea="#4b5b63", sand="#8a7457",
                                       fig="#1a1c1f"),
                         (["EDGE OF", "TOMORROW"], "din", 700, "#f3eee6", 0.14, "top"), "One day, over and over."),
    "ex-machina": ("glassroom", dict(bg="#0f1414", floor="#1a1f1f", forest="#0b1a13", frame="#06090a",
                                     glass="#7fd3e0", accent="#a6f0ff"),
                   (["EX MACHINA"], "avenir", 200, "#e8fbff", 0.5, "top"), "It wants to see the forest."),
    "prisoners": ("forest", dict(sky=("#4c555c", "#9aa3a6"), layers=("#3a4146", "#20262a", "#0c1013"), rain=420,
                                 figure=(150, 416, 60), fog=280, accent="#e6ece9"),
                  (["PRISONERS"], "bask", 400, "#eef0ee", 0.4, "top"), "Every lead runs colder."),
    "john-wick": ("skyline", dict(sky=("#05070d", "#1a2c4e", "#0c1426"), far="#0f1a2c", near="#04060b",
                                  ground="#030408", windows="#7fb2ff", lit=0.18, reflect="#4d7cff",
                                  figure=(150, 400, 80), figcolor="#010102",
                                  backlight="#8fb4ff", rain=260),
                  (["JOHN WICK"], "din", 700, "#e7eefc", 0.26, "top"), "They took the wrong thing."),
    "spirited-away": ("mountains", dict(sky=("#1d2b55", "#e9a3a1", "#7a5b8c"), accent="#ffe1c2",
                                        layers=("#6b5a86", "#4b3e66", "#2c2543"), mist="#e9b5b0", lanterns=22,
                                        lantern="#ffb347", top=200),
                      (["SPIRITED", "AWAY"], "hoefler", 500, "#fff3e6", 0.16, "top"),
                      "Remember your name."),
    "the-grand-budapest-hotel": ("facade", dict(sky=("#f7c9cf", "#f3a9b6"), ground="#6d3358", pines="#7f6aa0",
                                                wall="#f08aa2", roof="#a03a6a", window="#7b2a52", door="#5a1f3d",
                                                carpet="#c0244a", sign="#fde7a6", tagcolor="#fff1f4"),
                                 (["THE GRAND", "BUDAPEST", "HOTEL"], "gill", 600, "#5a1f3d", 0.14, "top"),
                                 "A lobby boy, a painting, a century."),
    # series
    "breaking-bad": ("desert", dict(sky=("#3b6b2a", "#d8e48a"), sun_color="#fbffd2", sun=(226, 206, 26),
                                    layers=("#c9b27a", "#a58d58", "#7a663c"), horizon=280, amp=8,
                                    rv=(130, 322), rv_color="#efe6cc", tagcolor="#fbf7e6"),
                     (["BREAKING", "BAD"], "helv", 800, "#0f2a10", 0.04, "top"), "A teacher learns a new trade."),
    "the-expanse": ("space", dict(sky=("#02030a", "#10182c"), planet=(250, 120, 70), planet_light="#f0c48a",
                                  planet_dark="#6a3a1c", ring="#e8c39a", belt="#6e655c", ship=(70, 230),
                                  accent="#4dc6ff", nebula=[(60, 90, 120, "#3a5bd9")]),
                    (["THE EXPANSE"], "geo", 500, "#e9f2ff", 0.3, "bottom"), "Beyond the belt, there are no rules."),
    "severance": ("corridor", dict(wall="#e8ece9", ceiling="#f6f8f6", floor="#2e6b4f", left="#dfe5e1",
                                   right="#d6ddd8", rib="#b8c4bd", lights="#ffffff", door="#1d3c4f",
                                   door_glow=50, vp=(150, 200, 30, 54), figure=(150, 300, 40), figcolor="#1b2a33",
                                   tagcolor="#1b2a33"),
                  (["SEVERANCE"], "helv", 300, "#f4f8f6", 0.5, "bottom"), "Leave your other self at the door."),
    "the-bear": ("tiles", dict(tile="#7f8f96", tile_hi="#e4ece9", accent="#d33a2c",
                           tagcolor="#1d262b"),
                 (["THE BEAR"], "cond", 800, "#ffffff", 0.14, "bottom"), "Every night is service."),
    "better-call-saul": ("desert", dict(sky=("#0f3a5c", "#ffb24d", "#d9632a"), sun_color="#fff2c9", sun=(150, 270, 46),
                                        layers=("#7a3a1a", "#4b220f"), horizon=300, gap=48, amp=6,
                                        cactus=[(60, 80), (250, 50)], cactus_color="#1f0e06", bands=True),
                         (["BETTER", "CALL SAUL"], "rock", 700, "#fff3dc", 0.08, "top"), "Every case has an angle."),
    "chernobyl": ("tower", dict(sky=("#0a1312", "#2b4a41"), glow=(150, 260, 220), accent="#7dffcf",
                                towers=[(92, 110, 170), (214, 90, 140)], base=350, dark="#070b0a", particles=140,
                                figure=(150, 400, 40)),
                  (["CHERNOBYL"], "helv", 300, "#e8fff6", 0.5, "top"), "The air itself was the enemy."),
    "dark": ("rings", dict(sky=("#05080a", "#1a2a2c"), colors=("#e9f4ef", "#9fb8b0"), accent="#f6fffb", rmax=230, dr=14,
                           sw=1.6, center=(150, 210), core=40, trees=420, treecolor="#030607",
                           figure=(150, 420, 44)),
             (["DARK"], "helv", 200, "#f2fbf7", 1.0, "top"), "The past is not finished."),
    "fargo": ("snow", dict(sky=("#c9d1d6", "#eef1f2"), snow="#f4f6f7", line="#7d8a92", ink="#2b2f33",
                           tree=(208, 300), car=(70, 270), accent="#b3202a"),
              (["FARGO"], "bask", 700, "#2b2f33", 0.3, "bottom"), "Nice day for it, until it wasn't."),
    "andor": ("mountains", dict(sky=("#1a0a08", "#c9451f", "#6a1c10"), accent="#ff7a3a",
                                layers=("#5a2216", "#3a170c", "#1c0a06"), top=230, gap=50, rough=11,
                                ship=(200, 140), figure=(84, 420, 52)),
              (["ANDOR"], "din", 700, "#ffe6d8", 0.5, "top"), "Rebellions are built from small things."),
    "the-last-of-us": ("overgrown", dict(sky=("#cfd8c2", "#f3e6c7"), accent="#fff3d0", far="#7d8a7a",
                                         green=("#4f7a3a", "#6e9a4a", "#3a5a2a", "#8bb35a"), ground="#2d3d22",
                                         tagcolor="#f4f7ea"),
                       (["THE LAST", "OF US"], "cond", 700, "#1f2a18", 0.2, "top"), "The world grew back without us."),
    "ted-lasso": ("pitch", dict(grass=("#3f8f3a", "#367f33"), tint="#ffe48a"),
                  (["TED LASSO"], "marker", 400, "#fff8d6", 0.04, "top"), "Football is life, apparently."),
    "slow-horses": ("rooftops", dict(sky=("#2a3038", "#6d747c"), accent="#ffcf7a", roof="#13171c", window="#ffd27a"),
                    (["SLOW HORSES"], "bask", 700, "#f3efe6", 0.14, "top"), "Failure is a department."),
    # anime
    "frieren-beyond-journey-s-end": ("mountains", dict(sky=("#7fb7d9", "#eaf5f2"), accent="#ffffff",
                                                       layers=("#a9c9d6", "#7fa7b4", "#5d8f86", "#3f6f5e"), top=230,
                                                       gap=34, mist="#f2fbfa", birds=6, bird="#3a5a6a",
                                                       flowers=("#ffffff", "#d8e8ff", "#c9b6ff", "#fff1a8"),
                                                       tagcolor="#ffffff",
                                                       figure=(150, 372, 40), figcolor="#2b3b45", coat=True),
                                     (["FRIEREN", "~BEYOND JOURNEY'S END"], "hoefler", 600, "#20313a", 0.14, "top"),
                                     "A thousand years, and one walk home."),
    "cowboy-bebop": ("pop", dict(bg="#e8b53a", stripe="#d4462b", ink="#141414",
                                 dots=[(220, 120, 62, "#1f3b73"), (80, 330, 30, "#f4ead2")], ship=(150, 240), notes=True),
                     (["COWBOY", "BEBOP"], "impact", 400, "#141414", 0.08, "bottom"), "Bounty hunting is a jazz standard."),
    "fullmetal-alchemist-brotherhood": ("alchemy", dict(sky=("#1a0d08", "#5a1d0f"), line="#ffcf7a", accent="#ff7a2a"),
                                        (["FULLMETAL", "ALCHEMIST", "~BROTHERHOOD"], "copper", 700, "#ffe6bf", 0.12,
                                         "bottom"),
                                        "Every gift has its weight."),
    "spy-x-family": ("pop", dict(bg="#f6d9e0", stripe="#ffffff", ink="#1d2a4a",
                                 dots=[(70, 90, 40, "#7ed0c4"), (240, 300, 54, "#ffcf5a"), (60, 330, 18, "#e5476b")],
                                 keyhole=(160, 150)),
                     (["SPY × FAMILY"], "avenir", 800, "#1d2a4a", 0.06, "bottom"), "A family made of secrets."),
}


# ------------------------------------------------------------------------------------------------ the page
PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:300px;height:450px;overflow:hidden;background:#000}
.p{position:relative;width:300px;height:450px;overflow:hidden}
.p svg{position:absolute;inset:0}
.t{position:absolute;left:18px;right:18px;text-align:center;color:%(color)s;font-family:%(font)s;
   font-weight:%(weight)s;text-transform:uppercase;line-height:.95;text-shadow:%(shadow)s}
.t.top{top:%(top)spx}.t.bottom{bottom:%(bottom)spx}
.fit{display:block;white-space:nowrap;letter-spacing:%(spacing)sem;margin:0 auto}
.sub{display:block;white-space:nowrap;font-size:13px;letter-spacing:.32em;margin-top:6px;font-weight:600}
.tag{position:absolute;left:20px;right:20px;text-align:center;font:500 10.5px/1.35 %(tagfont)s;letter-spacing:.14em;
     text-transform:uppercase;color:%(color)s;opacity:.88;text-shadow:%(shadow)s}
.yr{position:absolute;left:0;right:0;bottom:12px;text-align:center;font:600 9px %(tagfont)s;letter-spacing:.42em;
    color:%(color)s;opacity:.75;text-shadow:%(shadow)s}
</style></head><body><div class="p">%(svg)s%(text)s</div>
<script>
for (const el of document.querySelectorAll('.fit')) {
  let s = +el.dataset.max; el.style.fontSize = s + 'px';
  const room = el.parentNode.clientWidth;
  while (el.scrollWidth > room && s > 9) { s -= 1; el.style.fontSize = s + 'px'; }
}
for (const el of document.querySelectorAll('.sub')) {
  let s = 13; const room = el.parentNode.clientWidth;
  while (el.scrollWidth > room && s > 7) { s -= 0.5; el.style.fontSize = s + 'px'; }
}
</script></body></html>"""


def luminance(hexc):
    r, g, b = (int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def shadow_for(color):
    return "0 1px 3px rgba(0,0,0,.6)" if luminance(color) > 0.5 else "0 1px 2px rgba(255,255,255,.35)"


def poster_html(key, year):
    scene, p, (lines, font, weight, color, spacing, place), tagline = DESIGNS[key]
    rnd = random.Random(key)
    art = SCENES[scene](rnd, p)
    light_text = luminance(color) > 0.5
    scrim_c = "#000000" if light_text else "#ffffff"
    scrim_a = 0.55 if light_text else 0.35
    if place == "top":
        scrim = lin("scrim", [(0, scrim_c, scrim_a), (0.38, scrim_c, 0)])
    else:
        scrim = lin("scrim", [(0.55, scrim_c, 0), (1, scrim_c, scrim_a)])
    foot = p.get("tagcolor", color) if place == "top" else p.get("yrcolor", color)
    if luminance(foot) > 0.5:                       # light words at the foot: darken the foot a little
        scrim += lin("foot", [(0.72, "#000000", 0), (1, "#000000", 0.45)])
    else:
        scrim += lin("foot", [(0, "#000000", 0), (1, "#000000", 0)])
    seed = sum(map(ord, key)) % 97
    defs = (f"<defs>{scrim}{rad('vig', [(0.55, '#000', 0), (1, '#000', 0.55)], 0.5, 0.5, 0.75)}"
            f"<filter id='grain' x='0' y='0' width='100%' height='100%'><feTurbulence type='fractalNoise' "
            f"baseFrequency='0.85' numOctaves='2' seed='{seed}' stitchTiles='stitch'/>"
            "<feColorMatrix type='saturate' values='0'/></filter></defs>")
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>{art}{defs}"
           f"<rect width='{W}' height='{H}' fill='url(#scrim)'/><rect width='{W}' height='{H}' fill='url(#foot)'/>"
           f"<rect width='{W}' height='{H}' fill='url(#vig)'/>"
           f"<rect width='{W}' height='{H}' filter='url(#grain)' opacity='0.09' style='mix-blend-mode:overlay'/>"
           f"<rect x='0.5' y='0.5' width='{W - 1}' height='{H - 1}' fill='none' stroke='#000' stroke-opacity='.25'/>"
           "</svg>")
    big = [ln for ln in lines if not ln.startswith("~")]
    longest = max(len(ln) for ln in big)
    size = max(26, min(78, int(300 / max(longest, 3) * 1.25)))
    parts = []
    for ln in lines:
        if ln.startswith("~"):
            parts.append(f"<span class='sub'>{html.escape(ln[1:])}</span>")
        else:
            parts.append(f"<span class='fit' data-max='{size}'>{html.escape(ln)}</span>")
    tc, yc = p.get("tagcolor", color), p.get("yrcolor", p.get("tagcolor", color) if place == "top" else color)
    tag = (f"<div class='tag' style='{'bottom:30px' if place == 'top' else 'top:22px'};color:{tc};"
           f"text-shadow:{shadow_for(tc)}'>{html.escape(tagline)}</div>")
    text = (f"<div class='t {place}'>{''.join(parts)}</div>{tag}"
            f"<div class='yr' style='color:{yc};text-shadow:{shadow_for(yc)}'>{year}</div>")
    return PAGE % {"color": color, "font": FONTS[font], "weight": weight, "shadow": shadow_for(color), "spacing": spacing,
                   "top": 30, "bottom": 46, "tagfont": FONTS["helv"], "svg": svg, "text": text}


def demo_titles():
    """(slug, title, year) of every movie and series the demo shows, from make.py's catalogue"""
    import make as M  # noqa: E402  the demo's own lists, so a title added there needs a poster here
    return [(M.poster_slug(t[1]), t[1], t[2]) for t in M.MOVIES + M.SERIES + M.ANIME]


def render(html_path, out_path):
    subprocess.run([CHROME, "--headless=new", "--use-mock-keychain", "--password-store=basic", "--disable-gpu", "--hide-scrollbars", "--window-size=300,450",
                    "--force-device-scale-factor=1", "--virtual-time-budget=3000",
                    f"--screenshot={out_path}", "file://" + html_path], check=True, capture_output=True, timeout=120)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", help="just these slugs")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--html", metavar="DIR", help="write the HTML sources here and stop")
    a = ap.parse_args()
    titles = demo_titles()
    missing = [s for s, _, _ in titles if s not in DESIGNS]
    if missing:
        sys.exit("no design for: " + ", ".join(missing))
    os.makedirs(a.out, exist_ok=True)
    tmp = a.html or tempfile.mkdtemp(prefix="demo-posters-")
    os.makedirs(tmp, exist_ok=True)
    try:
        for s, title, year in titles:
            if a.only and s not in a.only:
                continue
            hp = os.path.join(tmp, f"{s}.html")
            with open(hp, "w", encoding="utf-8") as fh:
                fh.write(poster_html(s, year))
            if a.html:
                continue
            out = os.path.abspath(os.path.join(a.out, f"{s}.jpg"))
            render(hp, out)
            print(f"{s}.jpg: {os.path.getsize(out) // 1024} KB", flush=True)
    finally:
        if not a.html:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
