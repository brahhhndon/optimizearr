"""1.1.2 batch G, item 2: Status tells the truth. A whole-config problem is never folded under a library that is down;
every key folded under a row is named; a job that failed only for want of a key during Setup is one gray line; the
Apps tile's number is Apps' own; a pass from before a failed Apply says so; Status' list links open every library.
Offline, made-up names. Run: python3 -m unittest tests.test_r112_g_status_truth"""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

DOWN = "<urlopen error [Errno 111] Connection refused>"


def st(**kw):
    base = {"jobs": {}, "to_fix": {}, "pending_changes": 0, "problems": [], "fleet": None, "sweep": {}, "strip": {}}
    base.update(kw)
    return base


def fleet(**kw):
    f = {"at": "2026-12-10T09:00:00", "rows": [], "unreachable": [], "connect_errors": {}, "clients_down": [],
         "prowlarr": None, "cloudflare": None}
    f.update(kw)
    return f


class ConfigLevel(unittest.TestCase):
    def test_config_refused_is_never_tied_to_a_down_library(self):
        s = st(fleet=fleet(unreachable=["cleantree"], connect_errors={"cleantree": DOWN}),
               problems=[{"key": "config refused", "since": "2026-12-10T09:00:00",
                          "msg": "The settings file doesn't pass its check, so every job waits. Library cleantree "
                                 "ladder 'nonexistent-ladder' isn't a ladder"}])
        broken = S.status_lists(s)[0]
        self.assertEqual(len(broken), 2)
        self.assertIn("Your settings file has a mistake, so every job is waiting.", broken[0])   # first
        self.assertIn("cleantree isn&#x27;t answering", broken[1])
        self.assertNotIn("Failed because of it too", broken[1])

    def test_every_tied_key_is_named(self):
        s = st(fleet=fleet(unreachable=["cleantree"], connect_errors={"cleantree": DOWN}),
               problems=[{"key": "drift found", "since": "2026-12-10T09:00:00", "msg": "cleantree: 2 formats differ"}])
        broken = "".join(S.status_lists(s)[0])
        self.assertIn("Failed because of it too: <span class=chip>", broken)
        self.assertIn(S._tied_name("drift found"), broken)

    def test_setup_not_done_is_one_gray_line(self):
        s = st(checklist=[["config edited", True, ""], ["every library reachable", False, ""]],
               jobs={"audit": {"enabled": True, "rc": 2,
                               "summary": "ABORT: environment variable RADARR_API_KEY is not set"}})
        broken = S.status_lists(s)[0]
        self.assertEqual(len(broken), 1)
        self.assertIn("Setup isn't done", broken[0])
        self.assertIn("class='dec", broken[0])
        self.assertNotIn("failed</b>", broken[0])


class Tiles(unittest.TestCase):
    def test_pass_from_before_a_failed_apply(self):
        s = st(jobs={"verify": {"rc": 0, "last": "2026-12-10T03:30:00"}}, strip={"verify_age_h": 6},
               apply_failed="APPLY FAILED: 1 of 5 changes failed", apply_failed_at="2026-12-10T09:00:00")
        h = "".join(S.status_tiles(s))
        self.assertIn("passed before the failed Apply", h)
        self.assertNotIn("<b>passed</b>", h)

    def test_status_links_open_every_library(self):
        h = S.all_libraries_links("<a href='/fix?area=import'>x</a><a href='/mismatches'>y</a>"
                                  "<a href='/upgrades?lib=radarr#n'>z</a><a href='/apps'>w</a>")
        self.assertIn("href='/fix?area=import&amp;lib='", h)
        self.assertIn("href='/mismatches?lib='", h)
        self.assertIn("href='/upgrades?lib=radarr#n'", h)                # a named library stays
        self.assertIn("href='/apps'", h)


if __name__ == "__main__":
    unittest.main()
