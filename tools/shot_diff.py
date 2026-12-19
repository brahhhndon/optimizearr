#!/usr/bin/env python3
"""Compare two folders of screenshots (PNG) by file name, so a review sees what a fix changed on pages nobody looked at.

    python3 tools/shot_diff.py OLD_DIR NEW_DIR
    python3 tools/shot_diff.py OLD_DIR NEW_DIR --list expected.txt   # names (or globs) a fix was meant to change
    python3 tools/shot_diff.py OLD_DIR NEW_DIR --out /tmp/diffs      # a diff PNG per changed shot
    python3 tools/shot_diff.py OLD_DIR NEW_DIR --tol 24 --min-pct 0.01 --jobs 3

Per shot it says: same, changed (the share of pixels that differ by more than --tol in any channel, and the changed
regions, merged into a few boxes with their y positions; content that only moved up or down, say under a taller
heading, is named as a move and left out of the share and the boxes, so the boxes are what really changed), size changed, added or removed. Changed shots come most
changed first. With --list, shots that changed but are not on the list come first, marked "NOT EXPECTED": that is
where a regression a fix caused on another page shows up. Shots on the list that did not change are named too.

Box positions are in CSS pixels when the shots' manifest (shots.json, written by tools/review_shots.py) gives each
shot's width, otherwise in image pixels. With --out, each changed shot gets NAME.diff.png: the new shot washed out
with every changed pixel red, so the change stands out.

Python standard library only: a PNG decoder over zlib for 8-bit RGB and RGBA, not interlaced (what Chrome writes).
One image pair is in memory at a time. A pair whose compressed data is the same is "same" without decoding; rows
that are the same in both files are not decoded more than the rows below them need."""
import argparse, fnmatch, json, os, struct, sys, time, zlib

PNG_SIG = b"\x89PNG\r\n\x1a\n"
TOL = 16            # a channel may differ this much (antialiasing, a font's subpixel shift) without counting
CELL = 8            # changed pixels are gathered on a grid of CELL x CELL image pixels
GAP = 3             # changed cells this many cells apart join one region
MAX_BOXES = 6       # regions are merged (nearest first) down to this many per shot


class PngError(ValueError):
    pass


def read_png(path):
    """(width, height, bytes per pixel, the decompressed filtered data) of an 8-bit RGB/RGBA PNG"""
    with open(path, "rb") as fh:
        b = fh.read()
    if b[:8] != PNG_SIG:
        raise PngError("not a PNG")
    i, idat, head = 8, [], None
    while i + 8 <= len(b):
        n, kind = struct.unpack(">I4s", b[i:i + 8])
        data = b[i + 8:i + 8 + n]
        i += 12 + n
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", data)
        elif kind == b"IDAT":
            idat.append(data)
        elif kind == b"IEND":
            break
    if head is None:
        raise PngError("no IHDR")
    w, h, depth, color, _, _, interlace = head
    if depth != 8 or color not in (2, 6) or interlace:
        raise PngError(f"unsupported PNG (bit depth {depth}, color type {color}, interlace {interlace}): "
                       "only 8-bit RGB or RGBA, not interlaced")
    return w, h, 3 if color == 2 else 4, b"".join(idat)


# --- unfiltering (PNG filter types 0-4) ----------------------------------------------------------------------------
def _masks(n):
    lo = int.from_bytes(b"\x7f" * n, "big")
    return lo, lo ^ int.from_bytes(b"\xff" * n, "big")


def _add(a, b, lo, hi):
    """bytewise a + b mod 256 of two big integers holding the same number of bytes (no carry between bytes)"""
    return ((a & lo) + (b & lo)) ^ ((a ^ b) & hi)


def unfilter_row(ftype, cur, prev, bpp):
    """one row's pixel bytes from its filtered bytes and the previous row's pixel bytes (zeros for the first)"""
    n = len(cur)
    if ftype == 0:
        return bytes(cur)
    if ftype == 2:
        lo, hi = _masks(n)
        return _add(int.from_bytes(cur, "big"), int.from_bytes(prev, "big"), lo, hi).to_bytes(n, "big")
    if ftype == 1:
        # a running sum per channel: log2(width) shifted bytewise adds (each byte adds the one bpp to its left)
        lo, hi = _masks(n)
        x, s = int.from_bytes(cur, "big"), bpp * 8
        while s < n * 8:
            x = _add(x, (x >> s), lo, hi)
            s *= 2
        return x.to_bytes(n, "big")
    out = bytearray(cur)
    if ftype == 3:
        for i in range(bpp):
            out[i] = (out[i] + (prev[i] >> 1)) & 255
        for i in range(bpp, n):
            out[i] = (out[i] + ((out[i - bpp] + prev[i]) >> 1)) & 255
        return bytes(out)
    if ftype == 4:
        for i in range(bpp):
            out[i] = (out[i] + prev[i]) & 255
        # pa = |b - c|, pb = |a - c|, pc = |a + b - 2c|, written out (abs() calls cost a third of the time)
        for i in range(bpp, n):
            a, b, c = out[i - bpp], prev[i], prev[i - bpp]
            pa, pb = b - c, a - c
            pc = pa + pb
            if pa < 0:
                pa = -pa
            if pb < 0:
                pb = -pb
            if pc < 0:
                pc = -pc
            out[i] = (out[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        return bytes(out)
    raise PngError(f"bad filter type {ftype}")


def decode(path):
    """(width, height, bpp, list of rows of pixel bytes): the whole image, for tests and small tools"""
    w, h, bpp, z = read_png(path)
    raw, stride, prev, rows = zlib.decompress(z), w * bpp + 1, bytes(w * bpp), []
    for r in range(h):
        prev = unfilter_row(raw[r * stride], raw[r * stride + 1:(r + 1) * stride], prev, bpp)
        rows.append(prev)
    return w, h, bpp, rows


def write_png(path, w, h, bpp, rows):
    """an 8-bit RGB (bpp 3) or RGBA (bpp 4) PNG from rows of pixel bytes (filter type 0)"""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    head = struct.pack(">IIBBBBB", w, h, 8, 2 if bpp == 3 else 6, 0, 0, 0)
    body = zlib.compress(b"".join(b"\x00" + bytes(r) for r in rows), 6)
    with open(path, "wb") as fh:
        fh.write(PNG_SIG + chunk(b"IHDR", head) + chunk(b"IDAT", body) + chunk(b"IEND", b""))


class _Lazy:
    """one image's rows, decoded only as far back as a row needs: rows after the last row whose filter needs no
    previous row (None or Sub) wait in `pending` until a row below asks for its previous row's pixels"""

    def __init__(self, raw, stride, bpp):
        self.raw, self.stride, self.bpp = raw, stride, bpp
        self.base = bytes(stride - 1)      # pixel bytes of the row before pending[0] (zeros before row 0)
        self.pending = []                  # row numbers not decoded yet, in order

    def filtered(self, r):
        s = r * self.stride
        return self.raw[s], self.raw[s + 1:s + self.stride]

    def push(self, r):
        """row r is next; it is not decoded yet"""
        if self.raw[r * self.stride] in (0, 1):
            self.pending, self.base = [], None     # it needs no previous row: nothing before it is ever needed
        self.pending.append(r)

    def last(self):
        """the pixel bytes of the last pushed row, decoding what waits"""
        prev = self.base
        for r in self.pending:
            f, cur = self.filtered(r)
            prev = unfilter_row(f, cur, prev if prev is not None else bytes(self.stride - 1), self.bpp)
        self.base, self.pending = prev, []
        return prev

    def set_last(self, pixels):
        """the last pushed row is decoded (to these pixel bytes)"""
        self.base, self.pending = pixels, []


def changed_pixels(a, b, bpp, tol):
    """x positions (pixels) in one row where any channel differs by more than tol"""
    xs, n, step = [], len(a), 32 * bpp
    for s in range(0, n, step):
        if a[s:s + step] == b[s:s + step]:
            continue
        for i in range(s, min(n, s + step), bpp):
            if a[i:i + 3] == b[i:i + 3]:
                continue
            d0, d1, d2 = a[i] - b[i], a[i + 1] - b[i + 1], a[i + 2] - b[i + 2]   # color only; alpha not compared
            if d0 > tol or -d0 > tol or d1 > tol or -d1 > tol or d2 > tol or -d2 > tol:
                xs.append(i // bpp)
    return xs


def diff_images(old_path, new_path, tol=TOL, out_path=None):
    """{'status': same|changed|size|error, 'w', 'h', 'pct', 'pixels', 'boxes': [(x0, y0, x1, y1)], 'detail'}"""
    try:
        wa, ha, ba, za = read_png(old_path)
        wb, hb, bb, zb = read_png(new_path)
    except (OSError, PngError, struct.error) as e:
        return {"status": "error", "detail": str(e)}
    if (wa, ha) != (wb, hb):
        return {"status": "size", "detail": f"{wa}x{ha} -> {wb}x{hb}", "w": wb, "h": hb}
    if za == zb and ba == bb:
        return {"status": "same", "w": wa, "h": ha, "pct": 0.0, "pixels": 0, "boxes": []}
    try:
        ra, rb = zlib.decompress(za), zlib.decompress(zb)
    except zlib.error as e:
        return {"status": "error", "detail": f"zlib: {e}"}
    if ba != bb:
        return {"status": "error", "detail": "one is RGB, the other RGBA"}
    w, h, bpp = wa, ha, ba
    stride = w * bpp + 1
    if len(ra) < stride * h or len(rb) < stride * h:
        return {"status": "error", "detail": "image data is short"}
    A, B = _Lazy(ra, stride, bpp), _Lazy(rb, stride, bpp)
    synced, count = True, 0
    row_cells = {}                                 # changed row: (changed pixels, the CELL columns they fall in)
    diff_rows = {} if out_path else None
    for r in range(h):
        s = r * stride
        if synced and ra[s:s + stride] == rb[s:s + stride]:
            A.push(r)                              # same filtered bytes over the same previous row: same pixels
            continue
        if synced:
            B.set_last(A.last())                   # the rows above are the same in both: B's previous row is A's
        A.push(r)
        B.push(r)
        pa = A.last()
        pb = B.last()
        if pa == pb:
            synced = True
            continue
        synced = False
        xs = changed_pixels(pa, pb, bpp, tol)
        if xs:
            count += len(xs)
            row_cells[r] = (len(xs), {x // CELL for x in xs})
            if diff_rows is not None:
                diff_rows[r] = xs
    if out_path and count:
        write_diff(out_path, new_path, w, h, bpp, diff_rows)
    moves, moved = find_moves(ra, rb, stride, h, sorted(row_cells))
    left = {r: v for r, v in row_cells.items() if r not in moved}
    cells = {(cx, r // CELL) for r, (_, cxs) in left.items() for cx in cxs}
    boxes = merge_boxes(cell_boxes(cells), MAX_BOXES)
    boxes = [(x0 * CELL, y0 * CELL, min(w, (x1 + 1) * CELL), min(h, (y1 + 1) * CELL)) for x0, y0, x1, y1 in boxes]
    rest = sum(n for n, _ in left.values())
    return {"status": "changed" if count else "same", "w": w, "h": h, "pixels": count,
            "pct": 100.0 * count / max(1, w * h), "rest_pct": 100.0 * rest / max(1, w * h), "boxes": boxes,
            "moves": moves}


MOVE_MIN_ROWS = 8   # an offset must explain this many rows to count as content that moved
MOVE_MAX = 3        # offsets reported per shot
MOVE_COMMON = 4     # a row that appears more often than this in the old shot (blank background) votes for no offset


def find_moves(ra, rb, stride, h, rows):
    """content that only moved up or down: ([(y0, y1, offset)] runs of new rows, set of those rows). A new row whose
    filtered bytes equal an old row's at y - offset holds the same pixels over the same row above, so it moved;
    the offsets that explain the most changed rows win. Rows are compared by their filtered bytes, so this needs
    no decoding"""
    if not rows:
        return [], set()
    old_at = {}
    for y in range(h):
        old_at.setdefault(ra[y * stride:(y + 1) * stride], []).append(y)
    votes = {}
    new_row = {y: rb[y * stride:(y + 1) * stride] for y in rows}
    for y in rows:
        ys = old_at.get(new_row[y], ())
        if 0 < len(ys) <= MOVE_COMMON:
            for yo in ys:
                if yo != y:
                    votes[y - yo] = votes.get(y - yo, 0) + 1
    offsets = [d for d, n in sorted(votes.items(), key=lambda x: -x[1]) if n >= MOVE_MIN_ROWS][:MOVE_MAX]
    moved, runs = set(), []
    for y in rows:
        for d in offsets:
            if 0 <= y - d < h and ra[(y - d) * stride:(y - d + 1) * stride] == new_row[y]:
                moved.add(y)
                if runs and runs[-1][2] == d and y - runs[-1][1] <= 2 * CELL:
                    runs[-1][1] = y
                else:
                    runs.append([y, y, d])
                break
    runs = [tuple(r) for r in runs if r[1] - r[0] + 1 >= MOVE_MIN_ROWS]
    return runs, moved


def cell_boxes(cells, gap=GAP):
    """bounding boxes (in cells) of groups of changed cells, joining cells up to gap cells apart"""
    boxes, seen = [], set()
    for c in sorted(cells, key=lambda c: (c[1], c[0])):
        if c in seen:
            continue
        stack, x0, y0, x1, y1 = [c], c[0], c[1], c[0], c[1]
        seen.add(c)
        while stack:
            cx, cy = stack.pop()
            x0, y0, x1, y1 = min(x0, cx), min(y0, cy), max(x1, cx), max(y1, cy)
            for dx in range(-gap, gap + 1):
                for dy in range(-gap, gap + 1):
                    n = (cx + dx, cy + dy)
                    if n in cells and n not in seen:
                        seen.add(n)
                        stack.append(n)
        boxes.append((x0, y0, x1, y1))
    return boxes


def merge_boxes(boxes, limit):
    """merge the two nearest boxes (by the gap between them) until at most limit are left; then any that overlap"""
    boxes = list(boxes)

    def gap(a, b):
        return max(0, max(a[0], b[0]) - min(a[2], b[2])) + max(0, max(a[1], b[1]) - min(a[3], b[3]))

    while len(boxes) > limit:
        best = None
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                g = gap(boxes[i], boxes[j])
                if best is None or g < best[0]:
                    best = (g, i, j)
        _, i, j = best
        a, b = boxes[i], boxes[j]
        boxes[j] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
        del boxes[i]
    return sorted(boxes, key=lambda b: (b[1], b[0]))


WASH = bytes(200 + v // 5 for v in range(256))      # the unchanged picture, washed out


def write_diff(out_path, new_path, w, h, bpp, diff_rows):
    """the new shot washed out, changed pixels red"""
    _, _, _, z = read_png(new_path)
    raw, stride, prev, rows = zlib.decompress(z), w * bpp + 1, bytes(w * bpp), []
    red = b"\xff\x00\x00" + (b"\xff" if bpp == 4 else b"")
    for r in range(h):
        prev = unfilter_row(raw[r * stride], raw[r * stride + 1:(r + 1) * stride], prev, bpp)
        row = bytearray(prev.translate(WASH))
        if bpp == 4:
            row[3::4] = b"\xff" * w
        for x in diff_rows.get(r, ()):
            row[x * bpp:(x + 1) * bpp] = red
        rows.append(row)
    write_png(out_path, w, h, bpp, rows)


# --- folders and the report ----------------------------------------------------------------------------------------
def load_list(path):
    """names or globs, one a line ('#' starts a comment)"""
    with open(path) as fh:
        return [ln.split("#", 1)[0].strip() for ln in fh if ln.split("#", 1)[0].strip()]


def expected(name, patterns):
    stem = name[:-4] if name.endswith(".png") else name
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(stem, p) for p in patterns)


def load_manifest(*dirs):
    """{file name: CSS width} from a shots.json manifest in either folder (tools/review_shots.py writes it)"""
    widths = {}
    for d in dirs:
        p = os.path.join(d, "shots.json")
        try:
            with open(p) as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        for s in data.get("shots", []) if isinstance(data, dict) else []:
            if isinstance(s, dict) and s.get("file") and s.get("width"):
                widths[s["file"]] = s["width"]
    return widths


def summarize_moves(runs):
    """[(offset, rows, first y, last y)] per offset, the offset that moved the most rows first"""
    by = {}
    for y0, y1, d in runs:
        n, a, b = by.get(d, (0, y0, y1))
        by[d] = (n + y1 - y0 + 1, min(a, y0), max(b, y1))
    return sorted(((d, n, a, b) for d, (n, a, b) in by.items()), key=lambda x: -x[1])


def fmt_box(b, scale):
    x0, y0, x1, y1 = (round(v / scale) for v in b)
    return f"x {x0}-{x1}, y {y0}-{y1}"


def _one(task):
    """the result for one file name (a top-level function, so a worker process can run it)"""
    n, old_dir, new_dir, out_dir, tol, min_pct = task
    po, pn = os.path.join(old_dir, n), os.path.join(new_dir, n)
    t = time.time()
    if not os.path.exists(po):
        r = {"status": "added"}
    elif not os.path.exists(pn):
        r = {"status": "removed"}
    else:
        r = diff_images(po, pn, tol, os.path.join(out_dir, n[:-4] + ".diff.png") if out_dir else None)
        if r["status"] == "changed" and r["pct"] < min_pct:
            r["status"] = "same"
    r["name"], r["seconds"] = n, time.time() - t
    return r


def compare(old_dir, new_dir, patterns=None, out_dir=None, tol=TOL, min_pct=0.0, log=None, jobs=1):
    """one result dict per file name in either folder (jobs > 1: that many worker processes, one image pair each)"""
    names = sorted({n for d in (old_dir, new_dir) for n in os.listdir(d) if n.lower().endswith(".png")})
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    tasks = [(n, old_dir, new_dir, out_dir, tol, min_pct) for n in names]
    if jobs > 1 and len(tasks) > 1:
        import multiprocessing
        with multiprocessing.Pool(min(jobs, len(tasks))) as pool:
            it = list(pool.imap(_one, tasks))
    else:
        it = map(_one, tasks)
    results = []
    for r in it:
        r["expected"] = expected(r["name"], patterns) if patterns is not None else None
        if log:
            log(f"{r['name']}: {r['status']} ({r['seconds']:.1f}s)")
        results.append(r)
    return results


def report(results, widths=None, listed=False):
    widths = widths or {}
    lines = []

    def line(r, mark=""):
        st, n = r["status"], r["name"]
        if st == "changed":
            scale = r["w"] / widths[n] if widths.get(n) else 1
            unit = "css px" if widths.get(n) else "px"
            boxes = "; ".join(fmt_box(b, scale) for b in r["boxes"]) or "nothing but moves"
            rest = r.get("rest_pct", r["pct"])
            out = f"{mark}{rest:6.2f}%  {n}  [{unit}] {boxes}"
            if r.get("moves"):
                moves = "; ".join(f"{round(d / scale):+d} px ({n} rows between y {round(y0 / scale)} and "
                                  f"{round(y1 / scale)})" for d, n, y0, y1 in summarize_moves(r["moves"]))
                out += f"\n           ({r['pct']:.2f}% before moves) moved: {moves}"
            return out
        return f"{mark}{st:>7}  {n}" + (f"  {r['detail']}" if r.get("detail") else "")

    changed = sorted((r for r in results if r["status"] in ("changed", "size", "error")),
                     key=lambda r: (r["status"] != "size", -r.get("rest_pct", r.get("pct", 100.0))))
    if listed:
        surprise = [r for r in changed if not r["expected"]]
        meant = [r for r in changed if r["expected"]]
        lines.append(f"CHANGED BUT NOT EXPECTED ({len(surprise)}): look here for regressions")
        lines += [line(r, "! ") for r in surprise] or ["  (none)"]
        lines.append(f"\nchanged as expected ({len(meant)}):")
        lines += [line(r, "  ") for r in meant] or ["  (none)"]
        quiet = [r for r in results if r["expected"] and r["status"] == "same"]
        if quiet:
            lines.append(f"\nexpected to change but the same ({len(quiet)}):")
            lines += [f"  {r['name']}" for r in quiet]
    else:
        lines.append(f"changed ({len(changed)}), most changed first:")
        lines += [line(r, "  ") for r in changed] or ["  (none)"]
    for st in ("added", "removed"):
        these = [r for r in results if r["status"] == st]
        if these:
            lines.append(f"\n{st} ({len(these)}):")
            lines += [f"  {r['name']}" for r in these]
    same = sum(1 for r in results if r["status"] == "same")
    lines.append(f"\n{len(results)} shots: {len(changed)} changed, {same} same, "
                 f"{sum(1 for r in results if r['status'] == 'added')} added, "
                 f"{sum(1 for r in results if r['status'] == 'removed')} removed")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", help="the folder of shots before")
    ap.add_argument("new", help="the folder of shots after")
    ap.add_argument("--list", metavar="FILE", help="names or globs expected to change, one a line")
    ap.add_argument("--out", metavar="DIR", help="write NAME.diff.png for each changed shot here")
    ap.add_argument("--tol", type=int, default=TOL, help="per-channel difference that still counts as the same "
                                                         "(default %(default)s)")
    ap.add_argument("--min-pct", type=float, default=0.0,
                    help="count a shot as the same when under this percent of its pixels changed")
    ap.add_argument("--jobs", type=int, default=1, help="compare this many pairs at once, one process each "
                                                        "(about 150-250 MB each; default %(default)s)")
    ap.add_argument("--verbose", action="store_true", help="each shot's time as it is compared")
    a = ap.parse_args(argv)
    for d in (a.old, a.new):
        if not os.path.isdir(d):
            ap.error(f"not a folder: {d}")
    patterns = load_list(a.list) if a.list else None
    log = (lambda s: print(s, file=sys.stderr, flush=True)) if a.verbose else None
    t = time.time()
    results = compare(a.old, a.new, patterns, a.out, a.tol, a.min_pct, log, max(1, a.jobs))
    print(report(results, load_manifest(a.new, a.old), listed=patterns is not None))
    print(f"({time.time() - t:.1f}s)")
    surprise = [r for r in results if r["status"] in ("changed", "size") and patterns is not None
                and not r["expected"]]
    return 1 if surprise else 0


if __name__ == "__main__":
    sys.exit(main())
