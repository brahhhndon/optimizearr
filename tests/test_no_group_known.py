"""1.2.10 (the owner's call, 2026-12-28): NoGroup and NOGRP in a name say that nobody knows the group. Such a file or
release scores like one of any unknown group, in every library and ranking; the groups on the block list stay blocked.
Run from the tool folder:  python3 -m unittest tests.test_no_group_known -v"""
import copy, itertools, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_format_owners as FO  # noqa: E402

CONFIG = os.path.join(HERE, "fixtures", "instances.test.json")
OVERLAY = os.path.join(ROOT, "config", "overlay.example.json")
BLOCK = "LQ groups (block)"
HEADS = {"radarr": ("Copper Lantern (1990)", "Copper.Lantern.1990"), "sonarr": ("Marsh House - S03E07 - Quarry", "Marsh.House.S03E07")}
SMALLEST = os.path.join(ROOT, "config", "examples", "smallest-files.json")
SIZES = (1.2, 2.2, 3.5, 5, 6.5, 7.5, 9.6, 13, 17, 25, 35)
KINDS = [("BluRay", "x264"), ("WEB-DL", "x264"), ("WEBRip", "x264"), ("AMZN.WEB-DL.DDP5.1", "H.264"), ("BluRay", "x265"),
         ("WEB-DL", "x265")]
QUALITY = {"BluRay": "Bluray-1080p", "WEB-DL": "WEBDL-1080p", "WEBRip": "WEBRip-1080p", "AMZN.WEB-DL.DDP5.1": "WEBDL-1080p"}


def model(**changes):
    m = T.Model(config_path=CONFIG, overlay_path=OVERLAY, moves_path=False)
    for n, ch in changes.items():
        m.c["instances"][n].update(ch)
    return m


def smallest():
    with open(SMALLEST) as fh:
        ex = json.load(fh)["instances"]
    return model(**{a: {k: ex[a][k] for k in ("score_overrides", "thresholds", "large264")} for a in ("radarr", "sonarr")})


class Lib:
    def __init__(self, m, app):
        R = T.Builder(m, app).build()
        self.app, self.scores, self.cfs = app, R["scores"], T.prepare_cfs(list(R["cfs"].values()))
        self.step = R["thresholds"]["minUpgradeFormatScore"]

    def got(self, title, gib, filename=None):
        ctx = {"languages": ["English"], "original": "English"}
        return T.evaluate(self.cfs, title, self.app, size_gib=gib, filename=filename, **ctx)

    def score(self, *a, **kw):
        return sum(self.scores.get(n, 0) for n in self.got(*a, **kw))

    def release(self, kind, group, gib):
        return self.score(f"{HEADS[self.app][1]}.1080p.{kind[0]}.{kind[1]}-{group}", gib)

    def file(self, kind, group, gib):
        name = f"{HEADS[self.app][0]} [{QUALITY[kind[0]]}][{kind[1].replace('.', '').lower()}]-{group}"
        return self.score(name, gib, name + ".mkv")


class Scores(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.libs = {(w, a): Lib(m, a) for w, m in (("shipped", model()), ("smallest", smallest())) for a in ("radarr", "sonarr")}

    def test_the_owners_file(self):
        lib, name = self.libs["shipped", "radarr"], "Bullet in the Head (1990) [Bluray-1080p][x264]-NOGRP"
        self.assertEqual(lib.score(name, 9.587, name + ".mkv"), 2515)
        self.assertNotIn(BLOCK, lib.got(name, 9.587, name + ".mkv"))

    def test_a_weak_web_release_no_longer_beats_that_file(self):
        lib = self.libs["shipped", "radarr"]
        have = lib.file(("BluRay", "x264"), "NOGRP", 9.6)
        for g in ("RANDOGRP", "NOGRP", "YIFY"):
            self.assertLess(lib.release(("WEB-DL", "x264"), g, 3), have, g)
        self.assertEqual(lib.release(("WEB-DL", "x264"), "NOGRP", 3), 0)

    def test_scores_like_any_unknown_group_everywhere(self):
        for (what, app), lib in self.libs.items():
            for kind, gib, g in itertools.product(KINDS, SIZES, ("NOGRP", "NoGroup", "NOGROUP", "NoGrp")):
                with self.subTest(what=what, app=app, kind=kind, gib=gib, group=g):
                    self.assertEqual(lib.release(kind, g, gib), lib.release(kind, "RANDOGRP", gib))
                    self.assertEqual(lib.file(kind, g, gib), lib.file(kind, "RANDOGRP", gib))

    def test_bad_groups_stay_blocked(self):
        for (what, app), lib in self.libs.items():
            for g in ("Rifftrax", "MgB", "SPiRiT", "UnKn0wn"):
                with self.subTest(what=what, app=app, group=g):
                    self.assertLess(lib.release(("BluRay", "x264"), g, 9.6), -9000)
                    self.assertLess(lib.file(("BluRay", "x264"), g, 9.6), -9000)

    def test_two_files_never_replace_each_other_in_turn(self):
        """a release takes a file's place at the upgrade step; the file it was must not come back over the new one"""
        for (what, app), lib in self.libs.items():
            cases = [(k, s, g) for k in KINDS for s in SIZES for g in ("NOGRP", "RANDOGRP", "DON")]
            rel = {c: lib.release(c[0], c[2], c[1]) for c in cases}
            own = {c: lib.file(c[0], c[2], c[1]) for c in cases}
            for a, b in itertools.product(cases, cases):
                if "NOGRP" in (a[2], b[2]) and rel[b] >= own[a] + lib.step:
                    self.assertLess(rel[a], own[b] + lib.step, (what, app, a, b))


class Watch(unittest.TestCase):
    def watch(self, *groups):
        doc = {"specifications": [{"name": g, "implementation": "ReleaseGroupSpecification", "negate": False,
                                   "fields": {"value": g}} for g in groups]}
        empty = {"specifications": []}
        return T.trash_watch(model(), fetch=lambda url: json.dumps(doc if url.endswith("radarr/cf/lq.json") else empty).encode())

    def test_trash_check_does_not_offer_it_again(self):
        rows, _notes = self.watch("NoGroup", "ZZNEW")
        self.assertEqual([r["group"] for r in rows], ["ZZNEW"])

    def test_it_is_no_group_to_place(self):
        self.assertTrue(T.not_a_group("NOGRP") and T.not_a_group("NoGroup"))

    def test_fakes_under_the_name_suggest_no_block(self):
        rows = [{"group": g, "resolved": 5, "removed_by": {"fake": 4}} for g in ("NOGRP", "NoGroup", "ZZSPAM")]
        self.assertEqual([r["group"] for r in T.lq_candidates(model(), rows)], ["ZZSPAM"])

    def test_an_owner_can_still_block_it(self):
        """moving NoGroup blocks both spellings, moving NOGRP only that one"""
        for moved, blocked in (("NoGroup", {"NOGRP", "NoGroup"}), ("NOGRP", {"NOGRP"})):
            m = model()
            m.d = T.apply_moves(copy.deepcopy(m.d), [(moved, "lq")])
            lib = Lib(m, "radarr")
            self.assertEqual({g for g in ("NOGRP", "NoGroup") if lib.release(("BluRay", "x264"), g, 9.6) < -9000}, blocked)


class NextApply(FO.Case):
    """a library set up before this version, with TRaSH's own LQ (it matches NoGroup) beside ours"""
    def test_the_plan_changes_only_the_lists_and_trashs_lq_stays_at_0(self):
        self.arr({"LQ": -10000, "Mine": 40})
        lq = next(c for c in self.radarr.cfs if c["name"] == "LQ")
        lq["specifications"] = [T.spec("NoGroup", "ReleaseGroupSpecification", "NoGr(ou)?p")]
        new = list(self.model.d["lq_groups"])
        self.model.d["lq_groups"] = new[:4] + ["NoGroup"] + new[4:]
        self.settle()
        self.assertEqual((self.scores()["LQ"], self.scores()[BLOCK]), (0, -10000))
        before = self.scores()
        self.model.d["lq_groups"] = new
        ops = self.ops()
        self.assertEqual((ops["cf_create"], ops["cf_delete"]), ([], []))
        self.assertEqual({u["body"]["name"] for u in ops["cf_update"]},
                         {BLOCK, "Large x264 Bluray source", "Large x264 (other group)", "x264 Bluray (other group, release)",
                          "x264 WEB-DL (other group, release)", "x264 WEBRip (other group, release)"})
        self.settle()
        self.assertEqual(self.scores(), before)
        name = "Copper Lantern (1990) [Bluray-1080p][x264]-NOGRP"
        got = T.evaluate(self.radarr.cfs, name, "radarr", filename=name + ".mkv", size_gib=9.6)
        self.assertIn("LQ", got)
        self.assertEqual(sum(self.scores().get(n, 0) for n in got), 2515)


if __name__ == "__main__":
    unittest.main()
