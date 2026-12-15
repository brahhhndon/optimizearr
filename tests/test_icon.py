"""The app icon: unraid/icon.svg and icon.png served by the status page (favicon, header logo, apple-touch-icon),
also before login, since the login page shows it too.
Offline. Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402


def read(name):
    with open(os.path.join(ROOT, "unraid", name), "rb") as fh:
        return fh.read()


class IconRoutes(D.HttpBase):
    def check(self, path, ctype, body):
        st, got, h = self.req("GET", path)
        self.assertEqual(st, 200, path)
        self.assertEqual(h["Content-Type"], ctype, path)
        self.assertEqual(got, body, path)
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])   # an SVG opened directly runs nothing

    def test_svg_and_png_routes(self):
        self.start()
        svg, png, logo = read("icon.svg"), read("icon.png"), read("logo.svg")
        self.assertTrue(png.startswith(b"\x89PNG"))
        for p in ("/favicon.svg", "/icon.svg"):
            self.check(p, "image/svg+xml; charset=utf-8", svg)
        self.check("/logo.svg", "image/svg+xml; charset=utf-8", logo)
        for p in ("/icon.png", "/apple-touch-icon.png", "/favicon.ico"):
            self.check(p, "image/png", png)

    def test_served_before_login(self):
        self.start(token="t0ken-for-icons", token_for="all")
        self.assertNotEqual(self.req("GET", "/")[0], 200)                  # pages need the login
        self.assertEqual(self.req("GET", "/favicon.svg")[0], 200)          # the login page's icon doesn't
        self.assertEqual(self.req("GET", "/logo.svg")[0], 200)
        self.assertEqual(self.req("GET", "/icon.png")[0], 200)

    def test_sidebar_icons(self):
        self.start()
        for u, _ in S.NAV:
            st, body, h = self.req("GET", f"/ui/{S.nav_icon(u)}.svg")
            self.assertEqual(st, 200, u)
            self.assertTrue(body.startswith(b"<svg"), u)
            self.assertIn("max-age", h["Cache-Control"])                     # static: cached, not re-asked
            # Settings links to its landing tab (/settings?tab=…): its rule matches the prefix
            sel = f"a[href^='{u}']" if u == "/settings" else f"a[href='{u}']"
            self.assertIn(f"nav .links {sel}{{--ic:url(/ui/{S.nav_icon(u)}.svg)}}", S.CSS)
        self.assertEqual(self.req("GET", "/ui/nope.svg")[0], 404)
        self.assertEqual(self.req("GET", "/ui/../secrets.json")[0], 404)

    def test_other_names_are_not_files(self):
        self.assertIsNone(S._icon_bytes("../secrets.json"))
        self.assertIsNone(S._icon_bytes("instances.json"))
        self.start()
        self.assertEqual(self.req("GET", "/unraid/icon.svg")[0], 404)


if __name__ == "__main__":
    unittest.main()
