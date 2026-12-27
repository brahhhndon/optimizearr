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
               problems=[{"key": "drift found", "since": "2026-12-10T09:00:00", "msg": f"cleantree: cannot reach it: {DOWN}"}])
        broken = "".join(S.status_lists(s)[0])
        self.assertIn("Failed because of it too: <span class=chip>", broken)
        self.assertIn(S._tied_name("drift found"), broken)

    def test_a_warning_that_only_names_the_library_keeps_its_row(self):
        """1.2.3 (U8-4): only what failed on reading the library goes under it"""
        rows = [("drift found", "cleantree: 2 formats differ"), ("disk full soon", "cleantree: 12 GB left on /media"),
                ("queue-clean limit", "cleantree: 40 removals wanted, limit 10")]
        s = st(fleet=fleet(unreachable=["cleantree"], connect_errors={"cleantree": DOWN}),
               problems=[{"key": k, "since": "2026-12-10T09:00:00", "msg": m} for k, m in rows],
               jobs={"audit": {"enabled": True, "rc": 2, "summary": "ABORT: cleantree: a rule names no group"}})
        broken = S.status_lists(s)[0]
        self.assertEqual(len(broken), 5, broken)
        self.assertNotIn("Failed because of it too", "".join(broken))

    def test_the_button_promises_only_what_it_runs(self):
        """1.2.3 (U8-2): Check apps again runs the Apps check, the config check and Check for edits, no other job"""
        only = S._also_failing([{"key": "job failed: audit"}])
        self.assertIn("It runs again at its next time.", only)
        self.assertNotIn("Check apps again", only)
        both = S._also_failing([{"key": "job failed: audit"}, {"key": "verify failed"}])
        self.assertIn("Check apps again runs the config check and Check for edits again. Again at the next time: ", both)

    def test_once_it_answers_the_row_is_in_the_past_tense(self):
        jobs = {n: {"enabled": True, "rc": 2, "last": "2026-12-10T08:00:00", "summary": f"ABORT: cleantree: {DOWN}"}
                for n in ("audit", "scorecard")}
        f = fleet(rows=[{"instance": "cleantree", "danger": 0, "warn": 0, "health_errors": []}])
        broken = S.status_lists(st(fleet=f, jobs=jobs))[0]
        self.assertEqual(len(broken), 1, broken)
        self.assertIn("2 checks and jobs failed while cleantree was down", broken[0])
        self.assertIn("cleantree answers again.", broken[0])
        self.assertNotIn("answering", broken[0])
        # one that failed after the Apps check read it is said as it is
        jobs["audit"]["last"] = "2026-12-10T09:30:00"
        broken = "".join(S.status_lists(st(fleet=f, jobs=jobs))[0])
        self.assertIn("1 check or job failed while cleantree was down", broken)
        self.assertIn("isn&#x27;t answering", broken)

    def test_a_job_that_took_too_long_is_not_said_to_be_the_app_down(self):
        """1.2.3: nothing shows that the app was down, so the row keeps its question and never says Nothing to fix"""
        f = fleet(rows=[{"instance": "cleantree", "danger": 0, "warn": 0, "health_errors": []}])
        for why, down in (("GET /movie: timed out", False), ("GET /movie: HTTP 504", False), ("GET /movie: HTTP 503", True),
                          (DOWN, True)):
            with self.subTest(why=why):
                jobs = {"audit": {"enabled": True, "rc": 2, "last": "2026-12-10T03:00:00", "summary": f"cleantree: {why}"}}
                h = "".join(S.status_lists(st(fleet=f, jobs=jobs))[0])
                self.assertEqual(("failed while cleantree was down" in h, "Nothing to fix" in h), (down, down), h)

    def test_only_a_job_with_a_schedule_is_said_to_run_again(self):
        """1.2.3: one that is off or has no time doesn't run again by itself, in every row that says when"""
        name = lambda n: S.job_label(n)[0]  # noqa: E731
        def jobs(**nx):
            return {n: {"enabled": True, "rc": 2, "last": "2026-12-10T08:00:00", "next": t, "summary": f"cleantree: {DOWN}"}
                    for n, t in nx.items()}
        up = fleet(rows=[{"instance": "cleantree", "danger": 0, "warn": 0, "health_errors": []}])
        gone = fleet(unreachable=["cleantree"], connect_errors={"cleantree": DOWN})
        for f in (up, gone):
            with self.subTest(up=f is up):
                h = "".join(S.status_lists(st(fleet=f, jobs=jobs(audit="2026-12-11T03:00:00", scorecard=None)))[0])
                self.assertIn(f"Again at the next time: {S._e(name('audit'))}.", h)
                self.assertIn(f"No schedule, so not again by itself: {S._e(name('scorecard'))}.", h)
                h = "".join(S.status_lists(st(fleet=f, jobs=jobs(scorecard=None)))[0])
                self.assertNotIn("next time", h)
                h = "".join(S.status_lists(st(fleet=f, jobs=jobs(audit="2026-12-11T03:00:00")))[0])
                self.assertIn("It runs again at its next time.", h)
        # two jobs one app's key made fail: the row of the first, the other under it
        msgs = {"plex-check": "Plex could not be read: HTTP 401 Unauthorized",
                "plex-snapshot": "ABORT: Plex: GET /library: HTTP 401 Unauthorized"}
        probs = [{"key": f"job failed: {n}", "since": "2026-12-10T09:00:00", "msg": m} for n, m in msgs.items()]
        for nx, want in ((None, "No schedule, so not again by itself: "), ("2026-12-11T03:00:00", "It runs again at its next time")):
            js = {n: {"enabled": True, "rc": 2, "summary": m, "next": nx} for n, m in msgs.items()}
            h = "".join(S.status_lists(st(problems=probs, jobs=js))[0])
            self.assertIn("Failed because of it too", h)
            self.assertIn(want, h)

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
