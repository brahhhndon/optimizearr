"""1.2.7 (F18-2): the ready recipes for "is everything fine" read the open problems too, not `ok` alone (its meaning stays).
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest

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

    def test_the_docs_say_which_can_be_null(self):
        d = doc("dashboards.md")
        for k in ("misscored", "cutoff_unmet", "queue_needs_you", "upgrades_7d", "to_fix"):
            self.assertIn(f"| `{k}` | number or null |", d)
        for k in ("queue_needs_you", "upgrades_7d", "to_fix", "x265_pct"):
            self.assertIn(f'availability: "{{{{ value_json.{k} is not none }}}}"', d)


if __name__ == "__main__":
    unittest.main()
