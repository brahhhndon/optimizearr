"""1.1.2, batch H, on the served big demo: every place the jump box names exists on its Settings tab, the jump index
and the icons are cached, and a library page's links keep its ?lib=."""
import json
import os
import re
import sys
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
from _bigdemo import big_demo, get  # noqa: E402

DEMO = None


def setUpModule():
    global DEMO
    DEMO = big_demo()


def tearDownModule():
    DEMO.close()


def _head(path):
    r = urllib.request.Request(f"http://127.0.0.1:{DEMO.port}{path}")
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=60) as x:
        return x.status, dict(x.headers), x.read()


class JumpPlaces(unittest.TestCase):
    def test_every_settings_place_exists_on_its_tab(self):
        pages = {}
        for _t, href, _w in S.JUMP_SETTINGS:
            path, _, frag = href.partition("#")
            tab = re.search(r"tab=(\w+)", path).group(1)
            if tab not in pages:
                st, pages[tab] = get(DEMO.port, f"/settings?tab={tab}")
                self.assertEqual(st, 200, tab)
            self.assertRegex(pages[tab], rf"\bid=['\"]?{re.escape(frag)}\b", href)

    def test_every_schedule_row_the_index_names_exists(self):
        st, page = get(DEMO.port, "/settings?tab=schedule")
        self.assertEqual(st, 200)
        for job, _label in S.jump_index()["j"]:
            self.assertRegex(page, rf"\bid=['\"]?job-{re.escape(job)}\b", job)


class Cache(unittest.TestCase):
    def test_index_by_hash_is_immutable(self):
        data, h = S.jump_bytes()
        st, hd, body = _head(f"/ui/api/jump?v={h}")
        self.assertEqual(st, 200)
        self.assertEqual(hd.get("Cache-Control"), "public, max-age=31536000, immutable")
        self.assertTrue(hd.get("Content-Type", "").startswith("application/json"))
        self.assertEqual(json.loads(body), json.loads(data))
        st, hd, _b = _head("/ui/api/jump")
        self.assertEqual(hd.get("Cache-Control"), S.ICON_CACHE)

    def test_the_settings_names_are_cached_the_same_way(self):
        """1.2.10 (X4-1)"""
        data, h = S.jump_fields_bytes()
        for q, cache in ((f"?v={h}", "public, max-age=31536000, immutable"), ("", S.ICON_CACHE), ("?v=000000000000", S.ICON_CACHE)):
            st, hd, body = _head(S.JUMP_FIELDS_PATH + q)
            self.assertEqual((st, hd.get("Cache-Control")), (200, cache))
            self.assertTrue(hd.get("Content-Type", "").startswith("application/json"))
            self.assertEqual(json.loads(body), json.loads(data))

    def test_icons_are_cached_a_day(self):
        for p in ("/favicon.svg", "/icon.svg", "/logo.svg", "/icon.png", "/apple-touch-icon.png", "/favicon.ico"):
            st, hd, _b = _head(p)
            self.assertEqual(st, 200, p)
            self.assertEqual(hd.get("Cache-Control"), "public, max-age=86400", p)


class KeepLib(unittest.TestCase):
    def test_organize_links_keep_the_library(self):
        st, page = get(DEMO.port, "/ladder?lib=sonarr")              # 1.1.2: Organize is the Ladder
        self.assertEqual(st, 200)
        self.assertIn("href='/what-if?lib=sonarr'", page)
        self.assertIn("href='/styles/about?lib=sonarr'", page)
        st, page = get(DEMO.port, "/queue?lib=sonarr")
        self.assertNotIn("href='/styles/about?lib=sonarr'", page)

    def test_a_bad_lib_is_never_carried(self):
        st, page = get(DEMO.port, "/ladder?lib=%3Cx%3E")
        self.assertNotIn("lib=%3Cx", page)
        self.assertNotIn("lib=<x", page)


if __name__ == "__main__":
    unittest.main()
