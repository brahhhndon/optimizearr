"""1.2.7 (F18-2): the ready recipes for "is everything fine" read the open problems too, not `ok` alone (its meaning stays).
Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)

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


if __name__ == "__main__":
    unittest.main()
