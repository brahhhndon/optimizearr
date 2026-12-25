"""tools/webkit_check.py: what it calls a finding, and that Playwright stays a pinned CI tool that never ships. Offline: no
browser is started. Run: python3 -m unittest tests.test_webkit_check -v"""
import json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import webkit_check as W  # noqa: E402


def read(*path):
    return _testenv.read(os.path.join(ROOT, *path))


class Findings(unittest.TestCase):
    def press(self, **over):
        return W.findings_of({"page": "/ladder", "width": 390, "press": True, "errors": [], "path": "/ladder", "staged": 1,
                              "row": "lr-a", "focus": "lr-a", **over})

    def test_a_good_move_is_no_finding(self):
        self.assertEqual(self.press(), [])

    def test_each_way_a_move_can_go_wrong_is_one(self):
        for over in ({"path": "/changes"}, {"staged": 0}, {"focus": ""}, {"row": None, "focus": None}):
            got = self.press(**over)
            self.assertEqual([(f["rule"], f["allowed"]) for f in got], [("press", False)], over)

    def test_an_error_on_a_page_is_a_finding_even_when_nothing_was_measured(self):
        got = W.findings_of({"page": "/", "width": 390, "errors": ["exception: x", "failed: timeout"]})
        self.assertEqual([(f["rule"], f["page"], f["allowed"]) for f in got], [("error", "/", False)] * 2)
        self.assertEqual([f["rule"] for f in self.press(errors=["failed: no button"])], ["error"])


    def test_line_counts_are_left_to_the_layout_check_and_the_rest_is_judged(self):
        m, f = {"tables": []}, lambda rule: dict(rule=rule, sel="main > p", detail="")
        look = {"page": "/", "width": 390, "errors": [], "status": 200, "shut": m, "open": m,
                "settle": {"ready": "complete", "script": True, "js": False}}
        with mock.patch.object(W.L, "check", lambda m, overlap=True: [f(r) for r in ("tall", "wall", "squeezed", "overflow")]):
            self.assertEqual([x["rule"] for x in W.findings_of(look)], ["module", "overflow"])
            self.assertEqual([x["rule"] for x in W.findings_of(dict(look, status=500))], ["http", "module", "overflow"])


class NeverShips(unittest.TestCase):
    def test_playwright_is_pinned_to_one_version_by_its_lock_file(self):
        pkg = json.loads(read("dev", "webkit", "package.json"))
        self.assertNotIn("dependencies", pkg)
        self.assertEqual(list(pkg["devDependencies"]), ["playwright-core"])
        want = pkg["devDependencies"]["playwright-core"]
        self.assertRegex(want, r"^\d+\.\d+\.\d+$")
        locked = json.loads(read("dev", "webkit", "package-lock.json"))["packages"]
        self.assertEqual({k for k in locked if k}, {"node_modules/playwright-core"})
        self.assertEqual(locked["node_modules/playwright-core"]["version"], want)
        self.assertTrue(locked["node_modules/playwright-core"]["integrity"].startswith("sha512-"))

    def test_the_image_and_the_other_tools_know_nothing_of_it(self):
        self.assertRegex(read(".dockerignore"), r"(?m)^dev/$")
        self.assertRegex(read(".dockerignore"), r"(?m)^tools/$")
        for path in (("Dockerfile",), ("dev", "js", "package.json"), (".github", "workflows", "image.yml")):
            self.assertNotRegex(read(*path), r"(?i)playwright|dev/webkit")

    def test_the_job_only_reads_and_nothing_is_published(self):
        wf = read(".github", "workflows", "webkit.yml")
        self.assertEqual(re.findall(r"(?m)^permissions:\n((?:  .*\n)+)", wf), ["  contents: read\n"])
        self.assertNotIn("secrets.", wf)
        self.assertIn("npm ci --ignore-scripts", wf)
        self.assertNotIn("continue-on-error", wf)


if __name__ == "__main__":
    unittest.main()
