"""1.0.8 test review M7: the new sort / filter / paging query parameters over real HTTP, with hostile and odd values.
Every value off the page's fixed lists must give the default view: status 200, no traceback, and the value never
echoed back unescaped. Offline (the service's subprocess runners are stubbed)."""
import os
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_page_routes as PR  # noqa: E402

ROUTES = ("/fix", "/system/tasks", "/apps", "/mismatches", "/queue", "/upgrades", "/storage", "/changes",
          "/leaving-soon", "/indexers", "/activity")
PARAMS = ("sort", "dir", "show", "hide", "seeds", "tab", "library", "lib", "select_all", "page", "sev", "app", "kind")
MARK = "<zq-g3>"
HOSTILE = (
    MARK, "x;drop", ";", "../x", "..%2f..%2fetc", "a" * 5000, "%00", "-1", "0", "99999999999999999999", "1e3",
    "NaN", "\r\nSet-Cookie: a=b", "%0d%0aSet-Cookie:a=b", "'\"><img src=x>", "",
)


class HostileQuery(PR.Base):
    def get(self, path):
        return self.req("GET", path, self.ck)

    def check(self, path):
        code, body, hdr = self.get(path)
        text = body.decode("utf-8", "replace")
        self.assertIn(code, (200, 303, 404), (path[:120], code))
        self.assertNotIn("Traceback", text, path[:120])
        self.assertNotIn(MARK, text, path[:120])                  # escaped, or not echoed at all
        for k, v in hdr.items():
            self.assertNotIn("\n", v, (path[:120], k))
            self.assertNotIn("Set-Cookie: a=b", v, path[:120])
        return code, text

    def test_every_route_every_param_every_hostile_value(self):
        for route in ROUTES:
            code, _ = self.check(route)
            self.assertIn(code, (200, 303), route)                  # the plain route exists and answers
            for p in PARAMS:
                for v in HOSTILE:
                    self.check(f"{route}?{p}={urllib.parse.quote(v, safe='%')}")

    def test_all_params_at_once(self):
        qs = "&".join(f"{p}={urllib.parse.quote(MARK)}" for p in PARAMS)
        for route in ROUTES:
            self.check(f"{route}?{qs}")

    def test_repeated_and_malformed_keys(self):
        for route in ("/fix", "/system/tasks", "/apps"):
            for qs in ("sort=a&sort=b&sort=" + urllib.parse.quote(MARK), "&&&", "=", "sort", "%zz=1", "sort=%zz",
                       "a" * 3000 + "=1"):
                self.check(f"{route}?{qs}")

    def test_unknown_sort_gives_the_default_view(self):
        for route in ("/fix?tab=storage", "/system/tasks", "/apps"):
            base = self.get(route)
            odd = self.get(route + ("&" if "?" in route else "?") + "sort=x;drop&dir=;&show=zzz&page=-4")
            self.assertEqual(base[0], odd[0], route)
            self.assertNotIn("aria-sort='ascending'", odd[1].decode(), route)
            self.assertNotIn("aria-sort=ascending", odd[1].decode(), route)

    def test_valid_sorts_still_work_over_http(self):
        code, body, _ = self.get("/system/tasks?sort=took&dir=desc&show=writers")
        self.assertEqual(code, 200)
        self.assertIn("aria-sort", body.decode())


if __name__ == "__main__":
    unittest.main()
