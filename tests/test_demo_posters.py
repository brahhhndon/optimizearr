"""The screenshot demo's posters: one original picture (docs/screenshots/demo-posters/, drawn by
tools/make_demo_posters.py) for every title the demo shows, small JPEGs the page's own poster checks accept, and the
demo serves them through the real poster cache and /img/ route."""
import os
import shutil
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "docs", "screenshots"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import make as M  # noqa: E402
import make_demo_posters as P  # noqa: E402
import service as S  # noqa: E402


def jpeg_size(data):
    """(width, height) from a JPEG's first SOF marker"""
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


class DemoPosters(unittest.TestCase):
    def test_every_title_has_a_design_and_a_small_jpeg(self):
        titles = P.demo_titles()
        self.assertEqual(len(titles), len(M.MOVIES) + len(M.SERIES) + len(M.ANIME))
        self.assertEqual(sorted(s for s, _, _ in titles), sorted(P.DESIGNS))
        for s, title, _ in titles:
            with self.subTest(title=title):
                with open(os.path.join(M.POSTERS, s + ".jpg"), "rb") as fh:
                    data = fh.read()
                self.assertEqual(T.poster_kind(data), "image/jpeg")
                self.assertLess(len(data), 80 * 1024)
                self.assertEqual(jpeg_size(data), (300, 450))
        on_disk = sorted(f[:-4] for f in os.listdir(M.POSTERS) if f.endswith(".jpg"))
        self.assertEqual(on_disk, sorted(P.DESIGNS), "a poster file with no demo title, or the other way round")

    def test_designs_build_and_name_no_scene_that_is_missing(self):
        for s, _, year in P.demo_titles():
            page = P.poster_html(s, year)
            self.assertIn("<svg", page)
            self.assertNotIn("http", page.replace("http://www.w3.org/2000/svg", ""))   # nothing to fetch

    def test_demo_serves_them_through_the_poster_cache(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        svc = M.build(tmp)
        got = svc.poster_bytes("radarr", "5")
        with open(os.path.join(M.POSTERS, "blade-runner-2049.jpg"), "rb") as fh:
            self.assertEqual(got, (fh.read(), "image/jpeg"))
        self.assertTrue(svc.poster_bytes("sonarr-anime", "201"))
        self.assertTrue(svc.poster_bytes("radarr-4k", "505"))
        self.assertIn("src='/img/radarr/5.jpg'", S.poster_img("radarr", 5, True, "Blade Runner 2049"))
        for lib, item, _ in {(r["lib"], r["item"], r["title"]) for r in M.ALL_FILES}:
            self.assertTrue(svc.poster_exists(lib, str(item)), (lib, item))


if __name__ == "__main__":
    unittest.main()
