"""1.2.7 (F18-2): the ready recipes for "is everything fine" read the open problems too, not `ok` alone (its meaning stays).
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

DOCS = os.path.join(os.path.dirname(HERE), "docs")


def doc(name):
    with open(os.path.join(DOCS, name), encoding="utf-8") as fh:
        return fh.read()


class Recipes(unittest.TestCase):
    def test_home_assistant(self):
        got = re.search(r"unique_id: optimizearr_problem\n.*?value_template: \"(.*?)\"", doc("dashboards.md"), re.S).group(1)
        self.assertEqual(got, "{{ not value_json.ok or value_json.open_problems | length > 0 }}")

    def test_uptime_kuma_and_prometheus(self):
        d = doc("integrations.md")
        self.assertIn("`ok and $count(open_problems) = 0`", d)
        self.assertIn("expr: optimizearr_open_problems > 0", d)
        self.assertNotIn("Set the query to `ok`", d)


class Known(C.ServiceBase):
    """M4-1: what no check has read yet is null, never 0"""
    KEYS = ("misscored", "cutoff_unmet", "queue_needs_you", "upgrades_7d", "to_fix", "queue_at", "upgrades_at", "audit_at")

    def fill(self, svc, queue=(), up=0, at=None):
        st, now = self.cfg["state_dir"], S.iso(svc.clock())
        for f, d in (("queue-clean.json", {"at": at or now, "rows": list(queue)}),
                     ("upgrades.json", {"at": now, "instances": {"radarr": {"counts_7d": {"up": up}}}})):
            with open(os.path.join(st, f), "w") as fh:
                json.dump(d, fh)
        os.makedirs(os.path.join(st, "history"), exist_ok=True)
        with open(os.path.join(st, "history", f"{now[:7]}.jsonl"), "w") as fh:
            fh.write(json.dumps({"instance": "radarr", "at": now, "files": 5, "codec": {"x265": 5}, "misscored": 0,
                                 "cutoff_unmet": 0, "missing": 0, "free_bytes": 5e12}) + "\n")
        svc.jobs["audit"] = dict(svc.jobs.get("audit") or {}, last=now, rc=0)
        return now

    def test_before_any_check_and_after(self):
        svc = self.service(jobs={})
        s = svc.summary()
        self.assertEqual({k: s[k] for k in self.KEYS}, dict.fromkeys(self.KEYS))
        for name in ("queue_needs_you", "upgrades_7d", "to_fix"):
            self.assertNotRegex(svc.metrics(), rf"(?m)^optimizearr_{name}\b")
        now = self.fill(svc)
        s = svc.summary()
        self.assertEqual({k: s[k] for k in self.KEYS}, dict(zip(self.KEYS, [0] * 5 + [now] * 3)))
        self.assertIn("\noptimizearr_queue_needs_you 0\n", svc.metrics())

    def test_a_report_without_seven_days_is_not_known(self):
        svc = self.service(jobs={})
        now = self.fill(svc)
        with open(os.path.join(self.cfg["state_dir"], "upgrades.json"), "w") as fh:
            json.dump({"at": now, "instances": {"radarr": {"counts": {"up": 5}}}}, fh)
        self.assertIsNone(svc.summary()["upgrades_7d"])

    def test_a_total_names_the_libraries_it_leaves_out(self):
        """1.3.1 (P5): a sum over one of two libraries looked like the sum of both"""
        svc = self.service(jobs={})
        svc.cfg["instances"] = {n: {"app": "radarr", "mode": "tiered", "url": "http://x"} for n in ("radarr", "movies-b")}
        svc.cfg["instances"]["old"] = {"app": "radarr", "mode": "protect", "url": "http://x"}
        now = self.fill(svc, up=3)
        s = svc.summary()
        self.assertEqual({k: v for k, v in s["not_counted"].items() if k != "saved_gb_30d"},
                         dict.fromkeys(("misscored", "cutoff_unmet", "x265_pct", "upgrades_7d"), ["movies-b"]))
        self.assertEqual((s["misscored"], s["upgrades_7d"]), (0, 3))                     # the numbers stay what they were
        with mock.patch.object(svc, "read_verified", lambda: {"at": now}):
            self.assertEqual(svc.summary()["say"], "No open problems. 1 library has no recent score check. 3 upgrades in 7 days, without 1 library "
                                                   "that couldn't be counted.")
        del svc.cfg["instances"]["movies-b"]
        self.assertFalse(set(svc.summary()["not_counted"]) - {"saved_gb_30d"})

    def test_an_older_reading_of_the_upgrades_is_left_out_and_named(self):
        """1.3.1: a library that didn't answer the last upgrade check keeps its older results in the report: other days' numbers"""
        svc = self.service(jobs={})
        svc.cfg["instances"] = {n: {"app": "radarr", "mode": "tiered", "url": "http://x"} for n in ("radarr", "movies-b")}
        now = self.fill(svc)
        one = {"counts_7d": {"up": 3}, "counts": {"up": 9}, "space": {k: {"saved": 5 * 10 ** 9, "sized": 1} for k in ("7", "30")}}
        path = os.path.join(self.cfg["state_dir"], "upgrades.json")

        def report(**libs):
            with open(path, "w") as fh:
                json.dump({"at": now, "days": 30, "instances": libs}, fh)
        old = dict(one, kept_at="2026-11-01T05:00:00", not_read=True)
        report(radarr=one, **{"movies-b": old})
        s, w = svc.summary(), svc.weekly_data()
        self.assertEqual((s["upgrades_7d"], s["saved_gb_30d"]), (3, 5.0))
        self.assertEqual([s["not_counted"][k] for k in ("upgrades_7d", "saved_gb_30d")], [["movies-b"]] * 2)
        self.assertEqual((w["upgrades_7d"]["up"], w["upgrades"]["up"], w["saved_7d"]), (3, 9, 5 * 10 ** 9))
        self.assertIn("3 upgrades in 7 days, without 1 library not read by the last check", w["headline"])
        self.assertEqual(sum("without 1 library not read by the last check" in x for x in w["robots"]), 2, w["robots"])
        tile = S.status_tiles({"strip": svc._safe_summary(), "jobs": {}})
        self.assertIn("without 1 library not read by the last check", tile)
        report(radarr=old, **{"movies-b": old})                                     # none was read: not known, never 0
        s, w = svc.summary(), svc.weekly_data()
        self.assertEqual((s["upgrades_7d"], s["saved_gb_30d"], w["upgrades"], w["saved_7d"]), (None,) * 4)
        self.assertIn("upgrades not known", w["headline"])
        self.assertRegex(S.render_weekly(w), r"Upgrades, 7 days</span><b>not known<")
        report(radarr=one, **{"movies-b": one})
        self.assertEqual((svc.summary()["upgrades_7d"], svc.summary()["not_counted"].get("upgrades_7d")), (6, None))

    def test_searches_today_is_null_when_not_known(self):
        """1.3.1 (P6)"""
        svc = self.service(jobs={})
        self.assertEqual(svc.summary()["searches_today"], 0)
        os.mkdir(os.path.join(self.cfg["state_dir"], "sweep-history.jsonl"))
        self.assertIsNone(svc.summary()["searches_today"])
        self.assertNotIn("\noptimizearr_searches_24h ", svc.metrics())

    def test_say(self):
        """M4-2: problems first, then what needs the owner, then the week; "all fine" only when it knows"""
        svc = self.service(jobs={})
        svc.cfg["instances"] = {"radarr": svc.cfg["instances"]["radarr"]}      # fill() writes numbers for this one only (1.3.1, P5)
        said = lambda: svc.summary()["say"]                                                         # noqa: E731
        self.assertEqual(said(), "No config check has passed yet.")
        with mock.patch.object(svc, "read_verified", lambda: {"at": S.iso(svc.clock())}):
            self.assertEqual(said(), "No problems found, but not every check has run yet.")
            self.fill(svc, up=12)
            self.assertEqual(said(), "All fine. 12 upgrades in 7 days.")
            row = {"instance": "radarr", "downloadId": "abc", "title": "Made Up Movie", "category": "needs_you", "detail": "no match"}
            self.fill(svc, [row, dict(row, downloadId="abd")], up=1)
            self.assertEqual(said(), "No open problems. 2 downloads need you. 1 upgrade in 7 days.")
            self.fill(svc, [row], at="2026-12-01T05:00:00")
            self.assertRegex(said(), r"^No open problems\. The queue was last read on Dec 1\. 0 upgrades in 7 days\.\Z")
            self.fill(svc, up=3)
            now, old = svc.clock(), "2026-12-01T05:00:00"
            s = svc.summary()
            for change, want in (({}, "All fine. 3 upgrades in 7 days."),
                                 ({"to_fix_old": 20}, "No open problems. 20 rows on To fix are from before the update. 3 upgrades in 7 days."),
                                 ({"audit_at": old}, "No open problems. The files were last scored on Dec 1. 3 upgrades in 7 days."),
                                 ({"upgrades_at": old}, "No open problems. 3 upgrades in the 7 days before Dec 1.")):
                with self.subTest(change):
                    self.assertEqual(svc._say(dict(s, **change), now), want)
            self.fill(svc, [row], at=old)
            svc.alert("fleet problems", "Sonarr is not answering")
            self.assertRegex(said(), r"^1 problem: App problems\. ")
            self.assertNotIn("Made Up", said())

    def test_the_docs_say_which_can_be_null(self):
        d = doc("dashboards.md")
        for k in ("misscored", "cutoff_unmet", "queue_needs_you", "upgrades_7d", "to_fix", "searches_today"):
            self.assertIn(f"| `{k}` | number or null |", d)
        for k in ("queue_needs_you", "upgrades_7d", "to_fix", "x265_pct"):
            self.assertIn(f'availability: "{{{{ value_json.{k} is not none }}}}"', d)


if __name__ == "__main__":
    unittest.main()
