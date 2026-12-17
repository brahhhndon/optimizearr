"""1.0.7: Look for apps also finds the other apps that share Optimizearr's work (a solver, sync tools, other upgrade
searches and queue cleaners, Unpackerr, cross-seed) by their appdata folder and an unauthenticated identifying GET on
their usual port, and says one line on each. Offline: every GET is a fake; made-up addresses only."""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


class M:
    def __init__(self, c):
        self.c = c


def fake_get(answers):
    calls = []

    def get(url):
        calls.append(url)
        if url in answers:
            return answers[url]
        raise OSError("refused")
    get.calls = calls
    return get


HOST = "192.0.2.10"


class Detect(unittest.TestCase):
    def test_finds_by_port_and_folder_and_sends_no_key(self):
        get = fake_get({
            f"http://{HOST}:8191/": (200, {}, json.dumps({"msg": "FlareSolverr is ready!", "version": "3.3.21"})),
            f"http://{HOST}:11011/": (200, {}, "<html><title>Cleanuparr</title></html>"),
            f"http://{HOST}:2468/api/ping": (200, {}, "OK"),
        })
        got = T.detect_helpers(M({"connection": {"host": HOST}}), ["recyclarr", "unpackerr", "plex"], get)
        by = {h["key"]: h for h in got}
        self.assertEqual(set(by), {"solver", "cleanuparr", "cross-seed", "recyclarr", "unpackerr"})
        self.assertEqual((by["solver"]["name"], by["solver"]["found"][0]["version"]), ("FlareSolverr", "3.3.21"))
        self.assertEqual(by["recyclarr"]["found"], [])
        self.assertTrue(all("apikey" not in u.lower() and "@" not in u for u in get.calls))

    def test_own_cache_is_not_a_solver_and_folders_only_without_a_host(self):
        get = fake_get({f"http://{HOST}:8191/health": (200, {}, json.dumps({"msg": "cf-cache is working"})),
                        f"http://{HOST}:8191/": (200, {}, json.dumps({"counters": {}, "hosts": {}}))})
        got = T.detect_helpers(M({"connection": {"host": HOST}}), [], get)
        self.assertEqual([h["key"] for h in got], ["cfcache"])
        nohost = fake_get({})
        got = T.detect_helpers(M({"connection": {}}), ["byparr"], nohost)
        self.assertEqual([(h["key"], h["name"]) for h in got], [("solver", "Byparr")])
        self.assertEqual(nohost.calls, [])


class Words(unittest.TestCase):
    def test_one_line_each_and_the_fights_are_recommendations(self):
        d = {"helpers": [{"key": "solver", "name": "Byparr", "folders": ["byparr"], "found": []},
                         {"key": "profilarr", "name": "Profilarr", "folders": [], "found": [
                             {"address": f"http://{HOST}:6868", "version": None}]},
                         {"key": "huntarr", "name": "Huntarr<x>", "folders": ["huntarr"], "found": []},
                         {"key": "nope", "name": "x", "folders": [], "found": []}]}
        h = S.helpers_html(d)
        self.assertIn("<b>Byparr</b> <span class=mut>(a folder named byparr)</span>", h)
        self.assertIn("Cloudflare cache", h)
        # 1.0.9: a fight is a Recommendation line linking Apps → Recommendations, not amber prose
        self.assertIn("<div class=recnote><b>Recommendation:</b> " + S._e(S.SYNC_FIGHT), h)
        self.assertIn("href='/apps#recommendations'", h)
        self.assertNotIn("class='warn'", h)
        self.assertIn("Run one upgrade search and one queue cleaner", h)
        self.assertIn("Huntarr&lt;x&gt;", h)
        self.assertNotIn("<b>x</b>", h)
        on = S.helpers_html(d, {"cloudflare": {"proxy": True}})
        self.assertIn("The Cloudflare cache is on in front of it", on)
        self.assertEqual(S.helpers_html({}), "")

    def test_detect_bar_shows_them(self):
        v = {"detected": {"at": "2026-12-15T03:00:00", "apps": [], "helpers": [
            {"key": "unpackerr", "name": "Unpackerr", "folders": ["unpackerr"], "found": []}]}, "blocks": {},
             "method": "local", "cloudflare": {}}
        self.assertIn("Other apps on this server", S.render_detect_bar(v))


if __name__ == "__main__":
    unittest.main()
