"""tools/review_shots.py: the shot list and its manifest (no Chrome: the shooting itself is checked by hand)"""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)

ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import review_shots as R  # noqa: E402
import shot_diff  # noqa: E402


class ShotList(unittest.TestCase):
    def test_names_are_unique_and_say_the_state(self):
        names = [s["file"] for s in R.SHOTS]
        self.assertEqual(len(names), len(set(names)))
        for s in R.SHOTS:
            self.assertRegex(s["file"], r"\A(desk|phone|phone-light|light)-[\w.-]+\.png\Z")
            self.assertEqual(s["file"].endswith(f"--{s['state']}.png"), bool(s["state"]), s["file"])

    def test_every_shot_has_its_fields(self):
        for s in R.SHOTS:
            self.assertEqual(set(s), {"file", "page", "width", "height", "theme", "state", "demo"})
            self.assertTrue(s["page"].startswith("/"))
            self.assertIn(s["theme"], ("dark", "light"))
            self.assertIn(s["state"], R.STATES)
            self.assertIn(s["demo"], R.DEMOS)
            self.assertEqual(s["demo"], R.STATES[s["state"]])

    def test_every_state_is_shot_and_the_list_stays_small(self):
        self.assertEqual({s["state"] for s in R.SHOTS}, set(R.STATES))
        self.assertLessEqual(len(R.SHOTS), 130)       # 1.1.5 added its redesign's pages in both widths and themes

    def test_the_earlier_rounds_names_are_kept(self):
        names = {s["file"] for s in R.SHOTS}
        for n in ("desk-status.png", "desk-fix_tab-suggestions.png", "phone-tiers_organize_lib-radarr.png",
                  "light-settings_tab-general.png", "desk-mismatches--folds-open.png", "desk-status--broken.png",
                  "phone-fix--script-off.png"):
            self.assertIn(n, names)

    def test_pick_and_by_demo(self):
        picked = R.pick(R.SHOTS, ["desk-status*", "*--empty.png"])
        self.assertIn("desk-status--broken.png", [s["file"] for s in picked])
        self.assertTrue(all(s["file"].startswith("desk-status") or s["state"] == "empty" for s in picked))
        groups = R.by_demo(picked)
        self.assertEqual([d for d, _ in groups], [d for d in R.DEMOS if any(s["demo"] == d for s in picked)])
        self.assertEqual(sum(len(g) for _, g in groups), len(picked))
        self.assertEqual(R.pick(R.SHOTS, None), R.SHOTS)


class Manifest(unittest.TestCase):
    def test_the_manifest_lists_the_shots_on_disk_and_shot_diff_reads_it(self):
        with tempfile.TemporaryDirectory() as d:
            for f in ("desk-status.png", "phone-fix--script-off.png"):
                open(os.path.join(d, f), "wb").close()
            have = R.write_manifest(d, R.SHOTS)
            self.assertEqual(sorted(s["file"] for s in have), ["desk-status.png", "phone-fix--script-off.png"])
            with open(os.path.join(d, "shots.json")) as fh:
                self.assertEqual(json.load(fh), {"shots": have})
            self.assertEqual(shot_diff.load_manifest(d), {"desk-status.png": 1440, "phone-fix--script-off.png": 390})

    def test_list_prints_and_shoots_nothing(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(R.main(["--list", "--only", "desk-status*"]), 0)
        self.assertIn("desk-status--broken.png", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
