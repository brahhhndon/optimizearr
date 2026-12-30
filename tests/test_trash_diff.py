"""tools/trash_diff.py: what changed in TRaSH Guides since the commit this repository copied from, from a small made-up
checkout. It fetches nothing and writes nothing."""
import copy, io, json, os, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import trash_diff as D  # noqa: E402

TID = {"radarr": "a" * 32, "sonarr": "b" * 32}


def group(name, negate=False):
    return {"name": name, "implementation": "ReleaseGroupSpecification", "negate": negate, "required": False,
            "fields": {"value": f"^({name})$"}}


class Diff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for app in ("radarr", "sonarr"):
            for d in ("cf", "cf-groups", "quality-size", "quality-profiles"):
                os.makedirs(os.path.join(self.tmp, "docs", "json", app, d))
            self.put(app, "conflicts.json", {"custom_formats": []})
            self.tier(app)
        self.data = {
            "packs": {"uhd": {"source": "TRaSH-Guides/Guides@1234567: made up", "formats": [{
                "name": "Tier 01", "kind": "group tier", "score": 1800,
                "trash": {"file": "docs/json/{app}/cf/web-tier-01.json", "trash_id": dict(TID), "score": 1800},
                "specs": [["group", "ONE", "^(ONE)$", False, False]]}]}},
            "x264_groups": {"tier1": ["ONE"]}, "x265_tiers": {}, "lq_groups": ["BAD"], "lq_soft": [], "no_group_names": [],
            "group_aliases": {}}
        self.kept = {"formats": []}
        self.lists = {}
        for name, mod in (("formats", D.V), ("ids", D.I)):
            p = os.path.join(self.tmp, name + ".json")
            self.lists[name] = p
            pt = mock.patch.object(mod, "OUT", p)
            pt.start()
            self.addCleanup(pt.stop)
        self.save_lists()

    def put(self, app, fn, body):
        with open(os.path.join(self.tmp, "docs", "json", app, fn), "w") as fh:
            json.dump(body, fh)

    def tier(self, app, groups=("ONE",), score=1800, **over):
        self.put(app, "cf/web-tier-01.json", dict({"trash_id": TID[app], "name": "Tier 01", "trash_scores": {"default": score},
                                                    "specifications": [group(g) for g in groups]}, **over))

    def save_lists(self):
        with open(self.lists["formats"], "w") as fh:
            json.dump(D.V.build(self.tmp, "1234567" + "0" * 33, "2026-12-08"), fh)
        with open(self.lists["ids"], "w") as fh:
            json.dump(D.I.build(self.tmp, "1234567" + "0" * 33), fh)

    def report(self):
        lines, bad = D.report(self.tmp, self.data, self.kept)
        return "\n".join(lines), bad

    def test_the_same_on_both_sides_is_nothing_to_take_in(self):
        text, bad = self.report()
        self.assertEqual(bad, 0, text)
        self.assertIn("Nothing to take in", text)

    def test_a_new_group_a_new_score_and_a_new_id_are_named(self):
        self.tier("radarr", ("ONE", "NEWGRP"))
        self.tier("sonarr", score=1700, trash_id="c" * 32)
        text, bad = self.report()
        self.assertIn('+ ReleaseGroup {"value": "^(NEWGRP)$"}', text)
        self.assertIn("TRaSH's score 1800 is 1700 now (ours: 1800)", text)
        self.assertIn(f"trash_id {'b' * 32} is {'c' * 32} now", text)
        self.assertIn("data/trash-ids.json: cf/sonarr (python3 tools/vendor_trash_ids.py writes it)", text)
        self.assertIn("radarr web-tier-01.json: NEWGRP", text)          # and for a person to judge for the 1080p lists
        self.assertEqual(bad, 3, text)                                   # the group is a note, never counted

    def test_a_file_trash_took_away_is_named(self):
        os.remove(os.path.join(self.tmp, "docs", "json", "radarr", "cf", "web-tier-01.json"))
        self.save_lists()
        text, bad = self.report()
        self.assertIn("TRaSH has no docs/json/radarr/cf/web-tier-01.json any more", text)
        self.assertEqual(bad, 1)

    def test_kept_on_purpose_isnt_listed_until_trash_changes_it_again_or_it_is_the_same(self):
        self.tier("radarr", ("ONE", "ZigZab"))
        self.save_lists()
        sha = D.pack_rows(self.tmp, self.data)[0][4]
        self.kept["formats"] = [{"pack": "uhd", "format": "Tier 01", "why": "a slip of theirs", "theirs": {"radarr": sha}}]
        text, bad = self.report()
        self.assertEqual(bad, 0, text)
        self.assertIn("uhd, radarr, Tier 01: a slip of theirs", text.split("Kept on purpose")[1])
        self.tier("radarr", ("ONE", "ZigZab", "THIRD"))
        self.save_lists()
        text, bad = self.report()
        self.assertEqual(bad, 1)
        self.assertIn("TRaSH's side changed since", text)
        self.tier("radarr")
        self.save_lists()
        text, bad = self.report()
        self.assertEqual(bad, 1)
        self.assertIn("it doesn't differ any more: take the entry out", text)

    def test_copies_of_different_commits_are_a_fault(self):
        self.data["packs"]["uhd"]["source"] = "TRaSH-Guides/Guides@7654321: made up"
        text, bad = self.report()
        self.assertEqual(bad, 1)
        self.assertIn("the copies name different commits", text)

    def test_a_changed_checkout_is_refused_and_check_sets_the_exit_code(self):
        def git(*a):
            subprocess.run(["git", "-C", self.tmp, "-c", "user.name=x", "-c", "user.email=x@example.invalid",
                            "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        git("init", "-q")
        git("add", "docs")
        git("commit", "-q", "-m", "x")
        real = D._load
        with mock.patch.object(D, "_load", lambda p: copy.deepcopy(self.data) if p.endswith("tiers.json") else self.kept
                               if p == D.KEPT else real(p)), redirect_stdout(io.StringIO()):
            self.assertEqual(D.main([self.tmp, "--check"]), 0)
            self.data["packs"]["uhd"]["formats"][0]["trash"]["score"] = 1
            self.assertEqual((D.main([self.tmp]), D.main([self.tmp, "--check"])), (0, 1))
            self.tier("radarr", ("ONE", "TWO"))
            for main in (lambda: D.main([self.tmp]), lambda: D.I.main([self.tmp])):
                with self.assertRaisesRegex(SystemExit, "has changes under docs/json"):
                    main()


class OurOwn(unittest.TestCase):
    def test_every_entry_kept_on_purpose_names_a_pack_format_and_a_reason(self):
        kept, data = D._load(D.KEPT), D._load(os.path.join(ROOT, "data", "tiers.json"))
        for k in kept["formats"]:
            f = [e for e in data["packs"][k["pack"]]["formats"] if e["name"] == k["format"]]
            self.assertEqual(len(f), 1, k)
            self.assertTrue(k["why"] and set(k["theirs"]) <= {"radarr", "sonarr"}, k)


if __name__ == "__main__":
    unittest.main()
