"""Draws unraid/icon.png (256 px) matching unraid/icon.svg: dark circular badge,
amber-to-emerald precision gauge with radial ticks, and centered play icon.
Standard library only, so the icon can be rebuilt anywhere: python3 unraid/make_icon.py"""
import math
import os
import struct
import zlib

N, SS = 256, 4                       # size, supersampling per axis
CX, CY = 128.0, 128.0
BADGE_IN_R2 = 115.5 ** 2
BADGE_OUT_R2 = 120.5 ** 2
RIM_COL = (43, 60, 79)               # #2b3c4f
BG_TOP = (19, 26, 34)                # #131a22
BG_BOT = (29, 39, 51)                # #1d2733

DIAL_X, DIAL_Y, DIAL_R = 128.0, 130.0, 80.0
ARC_HALF_W = 8.0
ARC_HALF_W2 = ARC_HALF_W ** 2
TRACK_COL = (38, 52, 69)             # #263445
DOT_X, DOT_Y = 197.3, 90.0
DOT_IN_R2 = 9.5 ** 2
DOT_OUT_R2 = 13.5 ** 2
WHITE = (248, 250, 252)              # #f8fafc
EMERALD = (46, 196, 120)             # #2ec478

# SVG linearGradient (0,1)->(1,0) stops across the active arc bounding box:
# x in [48.0, 208.0], y in [50.0, 181.4]
ARC_X0, ARC_W = 48.0, 160.0
ARC_Y1, ARC_H = 181.4, 131.4


def _lerp(c0, c1, t):
    return (c0[0] + (c1[0] - c0[0]) * t,
            c0[1] + (c1[1] - c0[1]) * t,
            c0[2] + (c1[2] - c0[2]) * t)


def _blend(dst, src, alpha):
    if alpha >= 1.0:
        return src
    inv = 1.0 - alpha
    return (dst[0] * inv + src[0] * alpha,
            dst[1] * inv + src[1] * alpha,
            dst[2] * inv + src[2] * alpha)


def _arc_color(x, y):
    u = (x - ARC_X0) / ARC_W
    v = (ARC_Y1 - y) / ARC_H
    t = max(0.0, min(1.0, 0.5 * (u + v)))
    if t <= 0.48:
        return _lerp((245, 158, 11), (56, 189, 248), t / 0.48)
    return _lerp((56, 189, 248), EMERALD, (t - 0.48) / 0.52)


def _seg_dist2(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    d2 = vx * vx + vy * vy
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / d2))
    dx = px - (ax + t * vx)
    dy = py - (ay + t * vy)
    return dx * dx + dy * dy


def _arc_end_pt(deg):
    rad = math.radians(deg)
    return (DIAL_X + DIAL_R * math.cos(rad), DIAL_Y + DIAL_R * math.sin(rad))


TR_P0 = _arc_end_pt(140.0)
TR_P1 = _arc_end_pt(40.0)
AC_P1 = _arc_end_pt(330.0)


def _in_arc(px, py, end_deg, p0, p1):
    dx, dy = px - DIAL_X, py - DIAL_Y
    r = math.hypot(dx, dy)
    if abs(r - DIAL_R) <= ARC_HALF_W:
        ang = math.degrees(math.atan2(dy, dx)) % 360.0
        rel = (ang - 140.0) % 360.0
        if rel <= (end_deg - 140.0) % 360.0:
            return True
    return ((px - p0[0]) ** 2 + (py - p0[1]) ** 2 <= ARC_HALF_W2 or
            (px - p1[0]) ** 2 + (py - p1[1]) ** 2 <= ARC_HALF_W2)


_TICK_SPECS = [
    (140.0 + i * (260.0 / 6.0), col, op)
    for i, (col, op) in enumerate([
        ((245, 158, 11), 0.72),
        ((148, 163, 184), 0.75),
        ((56, 189, 248), 0.80),
        ((56, 189, 248), 0.90),
        ((52, 211, 153), 1.0),
        ((71, 85, 105), 1.0),
        ((71, 85, 105), 1.0),
    ])
]
TICKS = []
for deg, col, op in _TICK_SPECS:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    TICKS.append((DIAL_X + 57.0 * c, DIAL_Y + 57.0 * s,
                  DIAL_X + 64.0 * c, DIAL_Y + 64.0 * s, col, op))

TRI_A = (109.0, 100.0)
TRI_B = (158.0, 130.0)
TRI_C = (109.0, 160.0)
TRI_STROKE_R2 = 3.5 ** 2


def _in_play(px, py):
    if 105.0 <= px <= 162.0 and 96.0 <= py <= 164.0:
        if px >= 109.0:
            # Point inside triangle A(109,100), B(158,130), C(109,160)
            t = (px - 109.0) / 49.0
            if 0.0 <= t <= 1.0 and abs(py - 130.0) <= 30.0 * (1.0 - t):
                return True
        return (_seg_dist2(px, py, *TRI_A, *TRI_B) <= TRI_STROKE_R2 or
                _seg_dist2(px, py, *TRI_B, *TRI_C) <= TRI_STROKE_R2 or
                _seg_dist2(px, py, *TRI_C, *TRI_A) <= TRI_STROKE_R2)
    return False


def colour(x, y):
    d2 = (x - CX) ** 2 + (y - CY) ** 2
    if d2 > BADGE_OUT_R2:
        return None
    if d2 > BADGE_IN_R2:
        return RIM_COL
    t_bg = max(0.0, min(1.0, (y - 10.0) / 236.0))
    col = _lerp(BG_TOP, BG_BOT, t_bg)

    if _in_arc(x, y, 40.0, TR_P0, TR_P1):
        col = TRACK_COL
    if _in_arc(x, y, 330.0, TR_P0, AC_P1):
        col = _arc_color(x, y)

    dr2 = (x - DIAL_X) ** 2 + (y - DIAL_Y) ** 2
    if 54.5 ** 2 <= dr2 <= 66.5 ** 2:
        for ax, ay, bx, by, tcol, op in TICKS:
            if _seg_dist2(x, y, ax, ay, bx, by) <= 4.0:
                col = _blend(col, tcol, op)
                break

    dd2 = (x - DOT_X) ** 2 + (y - DOT_Y) ** 2
    if dd2 <= DOT_OUT_R2:
        col = EMERALD if dd2 <= DOT_IN_R2 else WHITE

    if _in_play(x, y):
        col = WHITE
    return col


def render():
    rows = []
    for py in range(N):
        row = bytearray([0])
        for px in range(N):
            acc, hit = [0.0, 0.0, 0.0], 0
            for sy in range(SS):
                for sx in range(SS):
                    c = colour(px + (sx + 0.5) / SS, py + (sy + 0.5) / SS)
                    if c:
                        hit += 1
                        acc[0] += c[0]
                        acc[1] += c[1]
                        acc[2] += c[2]
            a = round(255 * hit / (SS * SS))
            if hit:
                row += bytes([round(acc[0] / hit), round(acc[1] / hit), round(acc[2] / hit), a])
            else:
                row += b"\x00\x00\x00\x00"
        rows.append(bytes(row))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) +
            chunk(b"IEND", b""))


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
    with open(out, "wb") as fh:
        fh.write(render())
    print(out)
