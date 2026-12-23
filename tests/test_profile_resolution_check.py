"""1.0.8 (backlog 14/51): a read-only check that warns when a quality profile puts several resolutions in one group
(720p and 1080p as one entry), so the arr ranks them the same and the format score alone decides. doctor and verify
warn (never fail, never write) and the Profiles page shows it under the quality profiles table. Offline; made-up
names."""
import copy, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_adversarial as RV  # noqa: E402


def q(i, name, res):
    return {"quality": {"id": i, "name": name, "resolution": res}, "items": [], "allowed": True}


def mixed_items():
    """highest last, as the arr sends them: SDTV alone, then one "WEB" group of 720p and 1080p"""
    return [dict(q(1, "SDTV", 480), allowed=False),
            {"id": 1001, "name": "WEB", "allowed": True, "items": [q(5, "WEBDL-720p", 720), q(3, "WEBDL-1080p", 1080)]},
            {"id": 1002, "name": "Bluray", "allowed": True, "items": [q(7, "Bluray-1080p", 1080),
                                                                      q(30, "Remux-1080p", 1080)]}]


class Unit(unittest.TestCase):
    def test_quality_res(self):
        self.assertEqual(T.quality_res("WEBDL-1080p"), 1080)
        self.assertEqual(T.quality_res("Remux-2160p"), 2160)
        self.assertEqual(T.quality_res("Bluray-576p"), 576)
        self.assertEqual(T.quality_res("SDTV"), 480)
        self.assertEqual(T.quality_res("DVD"), 480)
        self.assertEqual(T.quality_res("Raw-HD"), 0)
        self.assertEqual(T.quality_res("Unknown"), 0)

    def test_mixed_groups(self):
        allowed = [("Bluray", ("Bluray-1080p", "Remux-1080p")), ("WEB", ("WEBDL-720p", "WEBDL-1080p")),
                   ("HDTV-720p", None), ("Any", ("Unknown", "WEBDL-1080p"))]
        self.assertEqual(T.mixed_resolution_groups(allowed), [("WEB", [1080, 720])])
        # the Profiles view's shape (lists), and junk
        self.assertEqual(T.mixed_resolution_groups([["HD", ["HDTV-720p", "Bluray-2160p"]], "x", [1], None]),
                         [("HD", [2160, 720])])
        self.assertEqual(T.mixed_resolution_groups(None), [])

    def test_warnings_from_a_live_profile(self):
        profs = [{"id": 1, "name": "HD", "items": mixed_items()},
                 {"id": 2, "name": "Other", "items": [{"id": 1003, "name": "Mixed", "allowed": False,
                                                       "items": [q(5, "WEBDL-720p", 720), q(3, "WEBDL-1080p", 1080)]}]}]
        ws = T.profile_resolution_warnings("sonarr", profs)
        self.assertEqual(len(ws), 1)                       # a group not allowed is never searched: no warning
        w = ws[0]
        self.assertIn("quality profile 'HD' groups 1080p and 720p together in 'WEB'", w)
        self.assertIn("a 720p release with a higher score is taken over a 1080p one", w)
        self.assertIn("Sonarr → Settings → Profiles → HD", w)
        self.assertIn("never regroups a profile", w)
        self.assertEqual(T.profile_resolution_warnings("sonarr", profs, ["Other"]), [])   # score_profiles only
        # a copy of a named profile is scored too, and so is one already carrying a format score
        copy_ = dict(profs[0], name="HD" + T.SEP + "Efficient")
        self.assertEqual(len(T.profile_resolution_warnings("sonarr", [copy_], ["HD"])), 1)
        scored = dict(profs[0], name="Elsewhere", formatItems=[{"format": 1, "score": 50}])
        self.assertEqual(len(T.profile_resolution_warnings("sonarr", [scored], ["HD"])), 1)
        self.assertNotIn("stage", T.mixed_resolution_words("radarr", "HD", "WEB", [1080, 720], stage=False))


REMUX = [("Remux-1080p", None), ("1080p", ("WEBDL-1080p", "Bluray-1080p")), ("HDTV-720p", None)]


class RemuxFirst(unittest.TestCase):
    """WHO-BEGINNER-1: quality comes before score, so a remux ranked above the 1080p group wins over every x265"""

    def prof(self, name="HD-1080p", **kw):
        """Radarr's stock HD-1080p, lowest first"""
        return dict({"id": 1, "name": name, "cutoff": 7, "formatItems": [], "items": [
            q(9, "HDTV-1080p", 1080), {"id": 1002, "name": "WEB 1080p", "allowed": True, "items": [
                q(15, "WEBRip-1080p", 1080), q(3, "WEBDL-1080p", 1080)]},
            q(7, "Bluray-1080p", 1080), q(30, "Remux-1080p", 1080)]}, **kw)

    def test_where_the_remux_stands(self):
        self.assertEqual(T.remux_first(REMUX), "Remux-1080p")
        self.assertEqual(T.remux_first([["Bluray-1080p Remux", None], ["Bluray-1080p", None]]), "Bluray-1080p Remux")
        self.assertEqual(T.remux_first([("HD", ("Remux-1080p", "Bluray-1080p"))]), "")          # the score decides
        self.assertEqual(T.remux_first([("Bluray-1080p", None), ("Remux-1080p", None)]), "")    # below: never preferred
        self.assertEqual(T.remux_first([("Remux-1080p", None)]), "")                            # remuxes only: meant
        self.assertEqual(T.remux_first([("Remux-2160p", None), ("Bluray-1080p", None)]), "")
        self.assertEqual(T.remux_first([None, "x", ()]), "")

    def test_which_profiles(self):
        cfg = {"mode": "tiered", "score_profiles": ["HD-1080p"]}
        p = self.prof()
        T.merge_qualities(p)                                # as Apply leaves it: the remux still above the group
        self.assertEqual(len(T.remux_first_warnings(cfg, "radarr", [p])), 1)
        said = lambda c, *ps: T.remux_first_warnings(c, "radarr", list(ps))
        self.assertEqual(len(said(cfg, self.prof("HD-1080p" + T.SEP + "Efficient"))), 1)
        self.assertEqual(said(cfg, self.prof("HD-1080p" + T.SEP + "Keep"), self.prof("Another")), [])
        self.assertEqual(said(dict(cfg, mode="addon"), p) + said(dict(cfg, mode="ladder"), p), [])
        self.assertEqual(said(dict(cfg, quality_profiles={"HD-1080p": {"qualities": ["Remux-1080p"]}}), p), [])

    def test_the_page_says_it_where_the_plan_does(self):
        lib = ProfilesPage.lib(self, score=["HD"])
        lib["live"]["quality"] = [{"name": "HD", "cutoff": "1080p", "upgrades": True, "allowed": REMUX}]
        self.assertIn("Remuxes win here:", S.render_profiles({"libraries": [lib]}))
        lib["want"] = {"quality_profiles": {"HD": {"qualities": ["Remux-1080p", "Bluray-1080p"]}}}
        self.assertNotIn("Remuxes win here:", S.render_profiles({"libraries": [lib]}))
        lib = ProfilesPage.lib(self, protected=True)
        lib["live"]["quality"] = [{"name": "HD", "cutoff": "1080p", "upgrades": True, "allowed": REMUX}]
        self.assertNotIn("Remuxes win here:", S.render_profiles({"libraries": [lib]}))


class Commands(RV.Base):
    def test_plan_and_verify_say_a_remux_comes_first(self):
        p = self.radarr.profiles[0]
        p["items"] = RemuxFirst.prof(self)["items"]
        p["cutoff"] = 7
        path, _plan, out = self.plan()
        self.assertIn("allows Remux-1080p above the other 1080p qualities", out)
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertIn(f"  warn  radarr: quality profile '{p['name']}' allows Remux-1080p above", out)
        self.assertIn("VERIFY PASSED", out)                 # a warning, never a failure

    def mix(self):
        p = self.sonarr.profiles[0]
        p["items"] = mixed_items()
        self.profile = p["name"]

    def test_verify_warns_and_does_not_fail_for_it(self):
        path, _plan, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)
        self.assertEqual(rc, 0, out)
        rc0, out0 = self.run_cmd(T.cmd_verify)
        self.assertNotIn("groups 1080p and 720p", out0)
        self.mix()
        before = copy.deepcopy(self.sonarr.profiles)
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertIn(f"  warn  sonarr: quality profile '{self.profile}' groups 1080p and 720p together in 'WEB'", out)
        self.assertEqual(self.sonarr.profiles, before)        # read-only
        # the warning is never a failure (the regrouped fake profile differs from the plan, which is its own FAIL)
        self.assertIn("VERIFY PASSED", out0)
        self.assertFalse([ln for ln in out.splitlines() if "FAIL" in ln and "groups 1080p" in ln])
        self.assertNotIn("groups 1080p", out.split("VERIFY")[-1])

    def test_doctor_warns(self):
        self.mix()
        before = copy.deepcopy(self.sonarr.profiles)
        rc, out = self.run_cmd(T.cmd_doctor)
        self.assertIn("WARNING: quality profile", out)
        self.assertIn("groups 1080p and 720p together in 'WEB'", out)
        self.assertEqual(self.sonarr.profiles, before)
        self.assertNotIn("groups 1080p and 720p", out.split("DOCTOR")[-1])     # not a reason for doctor to fail


class ProfilesPage(unittest.TestCase):
    def lib(self, protected=False, score=()):
        live = {"quality": [{"name": "HD", "cutoff": "WEB", "upgrades": True,
                             "allowed": [["Bluray", ["Bluray-1080p"]], ["WEB", ["WEBDL-1080p", "WEBDL-720p"]]]},
                            {"name": "Clean", "cutoff": "WEBDL-1080p", "upgrades": True,
                             "allowed": [["WEBDL-1080p", None], ["HDTV-720p", None]]}],
                "delay": [], "release": [], "sizes": []}
        return {"instance": "made-up-sonarr", "app": "sonarr", "mode": "protect" if protected else "tiered",
                "protected": protected, "score_profiles": list(score), "live": live, "want": {}, "staged": None}

    def test_warning_under_the_table(self):
        h = S.render_profiles({"libraries": [self.lib()]})
        body = h if isinstance(h, str) else h.decode()
        self.assertIn("One rank for several resolutions:", body)
        self.assertIn("groups 1080p and 720p together in &#x27;WEB&#x27;", body)
        self.assertIn("docs/tiers.md#how-resolution-is-ranked", body)
        self.assertIn("stage the allowed qualities", body)
        self.assertEqual(body.count("One rank for several resolutions"), 1)     # "Clean" ranks them apart

    def test_read_only_library_and_score_profiles(self):
        body = S.render_profiles({"libraries": [self.lib(protected=True)]})
        body = body if isinstance(body, str) else body.decode()
        self.assertIn("One rank for several resolutions", body)
        self.assertNotIn("stage the allowed qualities", body)
        body = S.render_profiles({"libraries": [self.lib(score=["Clean"])]})
        body = body if isinstance(body, str) else body.decode()
        self.assertNotIn("One rank for several resolutions", body)


if __name__ == "__main__":
    unittest.main()
