#!/usr/bin/env python3
"""Cut Inter's variable font in two (1.3.0): fonts/font-latin.woff2, which every page needs, and fonts/font-rest.woff2,
which a browser fetches only when a page shows one of its characters (a Greek or Cyrillic title, a rare sign).

The full font is 344 KB and the page shows a few hundred of its 2,852 characters. Together the two files hold every
character of the original. Left out are the optional letter shapes no page asks for (FEATURES is what ui/css uses, and
what a browser turns on by itself).

Run by hand, once, when the font changes. It isn't in the image, and nothing runs it there:

    uvx --with brotli --from fonttools==4.60.1 python tools/split_font.py InterVariable.woff2

The input is InterVariable.woff2 from the Inter release zip NOTICE names. The script refuses another file, writes the
two files, and prints the two unicode-range values for service_parts/05_nav_style_script.py (FONT_RANGES)."""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_SHA256 = "693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3"          # InterVariable.woff2 of Inter 4.1
# letters of the western and central European languages, digits, and the signs the pages themselves use
LATIN = [(0x00, 0x17F), (0x2000, 0x200D), (0x2010, 0x2015), (0x2018, 0x201E), (0x2020, 0x2022), (0x2026, 0x2026),
         (0x202F, 0x2030), (0x2039, 0x203A), (0x2044, 0x2044), (0x20AC, 0x20AC), (0x2122, 0x2122), (0x2190, 0x2199),
         (0x2212, 0x2212), (0x2248, 0x2248), (0x2264, 0x2265), (0x25B2, 0x25B2), (0x25BC, 0x25BC), (0x25CB, 0x25CB),
         (0x25CF, 0x25CF), (0x26A0, 0x26A0), (0x2713, 0x2713), (0x2717, 0x2717)]
FEATURES = ["calt", "ccmp", "locl", "kern", "mark", "mkmk", "tnum", "cv02", "cv03", "cv04", "cv05"]
# two of the rest's ranges this close are written as one, a shorter rule for the same characters. Not among the signs
# (arrows to dingbats): there a page's own ▾ or ▸, which the font hasn't got, would fetch the file for nothing
NEAR, SIGNS = 48, range(0x2180, 0x2C00)


def ranges(codes, near=1):
    out = []
    for c in sorted(codes):
        if out and c - out[-1][1] <= (1 if c in SIGNS else near):
            out[-1][1] = c
        else:
            out.append([c, c])
    return out


def css(rs):
    return ",".join(f"U+{a:X}" if a == b else f"U+{a:X}-{b:X}" for a, b in rs)


def main(path):
    from fontTools import subset
    from fontTools.ttLib import TTFont
    with open(path, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != SOURCE_SHA256:
            sys.exit(f"{path} is not the InterVariable.woff2 this script was written for (its SHA-256 differs)")
    every = set(TTFont(path).getBestCmap())
    latin = {c for c in every if any(a <= c <= b for a, b in LATIN)}
    got = set()
    for name, codes in (("font-latin.woff2", latin), ("font-rest.woff2", every - latin)):
        o = subset.Options(flavor="woff2", layout_features=FEATURES, name_IDs=["*"], notdef_outline=True)
        font = subset.load_font(path, o)
        s = subset.Subsetter(o)
        s.populate(unicodes=codes)
        s.subset(font)
        out = os.path.join(HERE, "fonts", name)
        subset.save_font(font, out, o)
        has = set(TTFont(out).getBestCmap())
        got |= has
        with open(out, "rb") as fh:
            data = fh.read()
        print(f"{name}: {len(has)} characters, {len(data):,} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
        print("  unicode-range:" + css(LATIN if name == "font-latin.woff2" else ranges(codes, NEAR)))
    if got != every:
        sys.exit(f"{len(every - got)} characters are in neither file: nothing may be lost")


if __name__ == "__main__":
    main(sys.argv[1]) if len(sys.argv) == 2 else sys.exit(__doc__)
