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
    def setUp(self):
        super().setUp()
        self.svc.page_cache = True      # as the running service has it (main())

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

    def test_unknown_values_give_exactly_the_default_page(self):
        # a value off the page's fixed lists is the same page as no value at all, byte for byte (so it is neither
        # echoed into a link nor changes the order); only the plain-text clock may differ, so it is blanked first
        import re

        def page(path):
            code, body, _ = self.get(path)
            self.assertEqual(code, 200, path)
            return re.sub(r"\d{1,2}:\d{2}(:\d{2})?|\b\d+ (?:s|sec|seconds?|min|minutes?|h|hours?) ago\b", "T",
                          body.decode())
        for route, params in (("/system/tasks", ("sort", "dir", "show")), ("/apps", ("sort", "dir", "sev", "app", "psev")),
                              ("/fix?tab=storage", ("sort", "dir")), ("/fix", ("sort", "dir"))):
            base = page(route)
            for p in params:
                for v in ("x;drop", "SORT", "%3Cb%3E", "a" * 300):
                    sep = "&" if "?" in route else "?"
                    self.assertEqual(page(f"{route}{sep}{p}={v}"), base, (route, p, v[:20]))

    def test_valid_sorts_still_work_over_http(self):
        code, body, _ = self.get("/system/tasks?sort=took&dir=desc&show=writers")
        self.assertEqual(code, 200)
        self.assertIn("aria-sort", body.decode())


if __name__ == "__main__":
    unittest.main()
