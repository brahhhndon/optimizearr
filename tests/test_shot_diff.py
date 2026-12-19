"""tools/shot_diff.py: the stdlib PNG decoder (every filter type, RGB and RGBA), the pixel diff and its boxes, content
that only moved, the expected-changes list putting surprises first, and the diff image."""
import os
import random
import shutil
import struct
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import shot_diff as SD  # noqa: E402


def paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def encode(path, w, h, bpp, rows, filters):
    """a PNG whose row r uses filter filters[r % len(filters)] (the reference filters of the PNG spec)"""
    out, prev = [], bytes(w * bpp)
    for r, row in enumerate(rows):
        f = filters[r % len(filters)]
        enc = bytearray(len(row))
        for i, x in enumerate(row):
            a = row[i - bpp] if i >= bpp else 0
            b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
            pred = (0, a, b, (a + b) // 2, paeth(a, b, c))[f]
            enc[i] = (x - pred) & 255
        out.append(bytes([f]) + bytes(enc))
        prev = row

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(SD.PNG_SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2 if bpp == 3 else 6, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(b"".join(out))) + chunk(b"IEND", b""))


def picture(w, h, bpp, seed=1):
    rnd = random.Random(seed)
    rows = []
    for y in range(h):
        row = bytearray()
        for x in range(w):
            px = [(x * 7 + y * 3) & 255, (y * 5) & 255, rnd.randrange(256)]
            row += bytes(px + ([255] if bpp == 4 else []))
        rows.append(bytes(row))
    return rows


class TestShotDiff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.a, self.b = os.path.join(self.tmp, "a"), os.path.join(self.tmp, "b")
        os.mkdir(self.a)
        os.mkdir(self.b)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_decodes_every_filter_rgb_and_rgba(self):
        for bpp in (3, 4):
            rows = picture(23, 11, bpp)
            p = os.path.join(self.tmp, f"f{bpp}.png")
            encode(p, 23, 11, bpp, rows, [0, 1, 2, 3, 4, 4, 2, 1])
            w, h, b, got = SD.decode(p)
            self.assertEqual((w, h, b), (23, 11, bpp))
            self.assertEqual(got, rows)

    def test_refuses_what_it_cannot_read(self):
        p = os.path.join(self.tmp, "x.png")
        with open(p, "wb") as fh:
            fh.write(b"not a png")
        self.assertRaises(SD.PngError, SD.read_png, p)

    def _pair(self, name, old, new, w, h, bpp=3, fo=(4, 2, 1), fn=(2, 4, 3, 1)):
        encode(os.path.join(self.a, name), w, h, bpp, old, list(fo))
        encode(os.path.join(self.b, name), w, h, bpp, new, list(fn))

    def test_same_changed_and_boxes(self):
        rows = picture(64, 80, 3)
        self._pair("same.png", rows, rows, 64, 80)
        new = [bytearray(r) for r in rows]
        for y in range(40, 50):                  # a 10x10 patch at x 20..29
            for x in range(20, 30):
                new[y][x * 3:x * 3 + 3] = b"\x00\x00\x00" if rows[y][x * 3] > 128 else b"\xff\xff\xff"
        self._pair("patch.png", rows, [bytes(r) for r in new], 64, 80)
        same = SD.diff_images(os.path.join(self.a, "same.png"), os.path.join(self.b, "same.png"))
        self.assertEqual(same["status"], "same")   # filtered differently, the same pixels
        r = SD.diff_images(os.path.join(self.a, "patch.png"), os.path.join(self.b, "patch.png"))
        self.assertEqual(r["status"], "changed")
        self.assertTrue(0 < r["pixels"] <= 100)
        self.assertEqual(len(r["boxes"]), 1)
        x0, y0, x1, y1 = r["boxes"][0]
        self.assertTrue(x0 <= 20 and x1 >= 30 and y0 <= 40 and y1 >= 50, r["boxes"])
        self.assertTrue(x1 - x0 <= 32 and y1 - y0 <= 32, r["boxes"])

    def test_tolerance(self):
        rows = picture(16, 16, 3)
        new = [bytes((v + 3) & 255 if i % 3 == 0 and v < 250 else v for i, v in enumerate(r)) for r in rows]
        self._pair("tol.png", rows, new, 16, 16)
        self.assertEqual(SD.diff_images(os.path.join(self.a, "tol.png"), os.path.join(self.b, "tol.png"))["status"],
                         "same")
        self.assertEqual(SD.diff_images(os.path.join(self.a, "tol.png"), os.path.join(self.b, "tol.png"),
                                        tol=1)["status"], "changed")

    def test_moved_content_is_named_not_counted(self):
        w, h = 40, 120
        rows = picture(w, h, 3, seed=3)
        blank = bytes(w * 3)
        # 12 new rows at y 30: everything below moves down by 12 (the bottom 12 fall off)
        new = rows[:30] + [blank] * 12 + rows[30:h - 12]
        self._pair("moved.png", rows, new, w, h, fo=(4,), fn=(4,))
        r = SD.diff_images(os.path.join(self.a, "moved.png"), os.path.join(self.b, "moved.png"))
        self.assertEqual(r["status"], "changed")
        self.assertTrue(r["moves"], r)
        self.assertEqual(SD.summarize_moves(r["moves"])[0][0], 12)
        self.assertLess(r["rest_pct"], r["pct"] / 3, r)
        for b in r["boxes"]:                      # what is left is the inserted band, not the moved rows
            self.assertLessEqual(b[1], 44)

    def test_folders_list_and_report(self):
        rows = picture(20, 20, 3)
        other = picture(20, 20, 3, seed=9)
        self._pair("fixed.png", rows, other, 20, 20)
        self._pair("elsewhere.png", rows, other, 20, 20)
        self._pair("quiet.png", rows, rows, 20, 20)
        encode(os.path.join(self.a, "gone.png"), 20, 20, 3, rows, [0])
        encode(os.path.join(self.b, "new.png"), 20, 20, 3, rows, [0])
        encode(os.path.join(self.b, "big.png"), 20, 21, 3, rows + rows[:1], [0])
        encode(os.path.join(self.a, "big.png"), 20, 20, 3, rows, [0])
        res = SD.compare(self.a, self.b, ["fixed", "quiet*"])
        st = {r["name"]: r["status"] for r in res}
        self.assertEqual(st, {"fixed.png": "changed", "elsewhere.png": "changed", "quiet.png": "same",
                              "gone.png": "removed", "new.png": "added", "big.png": "size"})
        text = SD.report(res, listed=True)
        surprise, rest = text.split("changed as expected", 1)
        self.assertIn("elsewhere.png", surprise)
        self.assertIn("big.png", surprise)
        self.assertNotIn("fixed.png", surprise)
        self.assertIn("fixed.png", rest)
        self.assertIn("expected to change but the same (1):\n  quiet.png", text)
        self.assertEqual(_testenv.quiet(SD.main, [self.a, self.b]), 0)
        lst = os.path.join(self.tmp, "list.txt")
        with open(lst, "w") as fh:
            fh.write("# what the fix meant to change\nfixed.png\nquiet*\n")
        self.assertEqual(_testenv.quiet(SD.main, [self.a, self.b, "--list", lst]), 1)      # elsewhere and big were not expected

    def test_jobs_give_the_same_answer(self):
        rows, other = picture(20, 20, 3), picture(20, 20, 3, seed=5)
        for n in ("a.png", "b.png", "c.png"):
            self._pair(n, rows, other if n != "b.png" else rows, 20, 20)
        one = [(r["name"], r["status"], r.get("pixels")) for r in SD.compare(self.a, self.b)]
        two = [(r["name"], r["status"], r.get("pixels")) for r in SD.compare(self.a, self.b, jobs=2)]
        self.assertEqual(one, two)

    def test_diff_image(self):
        rows = picture(30, 30, 4)
        new = [bytearray(r) for r in rows]
        new[10][5 * 4:6 * 4] = b"\x00\x00\x00\xff" if rows[10][20] > 100 else b"\xff\xff\xff\xff"
        self._pair("d.png", rows, [bytes(r) for r in new], 30, 30, bpp=4)
        out = os.path.join(self.tmp, "out")
        res = SD.compare(self.a, self.b, out_dir=out)
        self.assertEqual(res[0]["status"], "changed")
        w, h, bpp, got = SD.decode(os.path.join(out, "d.diff.png"))
        self.assertEqual((w, h, bpp), (30, 30, 4))
        self.assertEqual(got[10][5 * 4:6 * 4], b"\xff\x00\x00\xff")
        self.assertGreaterEqual(min(got[0][0:3]), 200)        # the rest washed out

    def test_manifest_widths_give_css_pixels(self):
        with open(os.path.join(self.b, "shots.json"), "w") as fh:
            fh.write('{"shots": [{"file": "p.png", "width": 10}]}')
        self.assertEqual(SD.load_manifest(self.b), {"p.png": 10})
        r = {"name": "p.png", "status": "changed", "w": 20, "pct": 1.0, "rest_pct": 1.0,
             "boxes": [(0, 40, 20, 60)], "moves": []}
        self.assertIn("[css px] x 0-10, y 20-30", SD.report([r], {"p.png": 10}))


if __name__ == "__main__":
    unittest.main()
