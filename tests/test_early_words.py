"""1.2.11 (128): an early release can be an episode too, so its words name the app of its library. Offline, made-up names.

Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402


class EarlyWords(unittest.TestCase):
    def test_the_app_of_its_library(self):
        libs = {"radarr": {"app": "radarr"}, "sonarr": {"app": "sonarr"}}
        for insts, app in ((["radarr"], "Radarr"), (["sonarr"], "Sonarr"), (["radarr", "sonarr"], "Radarr or Sonarr"), (["gone"], "Radarr or Sonarr")):
            rows = [{"instance": n, "category": "early", "title": "Made Up", "id": i, "act": False, "detail": "x"} for i, n in enumerate(insts)]
            h = S.render_queue({"rows": rows, "settings": {}, "at": "2026-12-20T05:00:00"}, None, "cmd", libs=libs)
            self.assertIn(f"Check the release in {app}. Remove it there if it is a fake.", h)


if __name__ == "__main__":
    unittest.main()
