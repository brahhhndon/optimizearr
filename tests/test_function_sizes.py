"""1.3.0 (I7-6): no function grows past 300 lines, and the ones that already have don't grow any further. A ceiling is only
ever lowered: put new code in a function of its own. Offline. Run: python3 -m unittest tests.test_function_sizes -v"""
import ast
import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOST = 300
# the functions that were longer when this test was made, and their lines then
CEILING = {
    "20_handler.py Handler._get": 1092,
    "02_service.py Service._fix_items_build": 899,
    "06_status_fix.py _render_fix": 692,
    "20_handler.py Handler._settings_post": 677,
    "14_settings.py _render_config_tab": 561,
    "sweep.py _cmd_sweep": 545,
    "18_settings_libraries.py config_mutation": 536,
    "09_changes.py render_queue": 526,
    "20_handler.py Handler._change_post": 506,
    "09_changes.py render_changes": 458,
    "planning.py plan_instance": 448,
    "cli.py cli_parser": 441,
    "queue_clean.py queue_clean": 438,
    "20_handler.py Handler._post": 382,
    "formats.py Builder.build": 353,
    "model.py Model._validate": 347,
    "20_handler.py Handler._wizard_post": 340,
    "18_settings_libraries.py render_fleet": 338,
    "17_media_servers.py _integration_card": 336,
    "12_title_ranks_profiles.py render_title": 336,
    "side_apps.py cmd_act_send": 307,
}


def functions():
    """{"file.py name" (a method as Class.name, a function in a function as outer.inner): its lines}"""
    out = {}
    for p in sorted(glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "*_parts", "*.py"))):
        def walk(node, pre, p=p):
            for c in ast.iter_child_nodes(node):
                name = pre
                if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = pre + c.name + "."
                    if not isinstance(c, ast.ClassDef):
                        key = f"{os.path.basename(p)} {pre}{c.name}"
                        out[key] = max(out.get(key, 0), c.end_lineno - c.lineno + 1)
                walk(c, name)
        with open(p, encoding="utf-8") as fh:
            walk(ast.parse(fh.read()), "")
    return out


class FunctionSizes(unittest.TestCase):
    def test_none_grows(self):
        have = functions()
        self.assertGreater(len(have), 5000)
        self.assertEqual({k: f"{n} lines, at most {CEILING.get(k, MOST)}" for k, n in have.items() if n > CEILING.get(k, MOST)}, {})

    def test_every_ceiling_is_still_needed(self):
        have = functions()
        self.assertEqual([k for k in CEILING if have.get(k, 0) <= MOST], [], "short enough now, or gone: take its line out")


if __name__ == "__main__":
    unittest.main()
