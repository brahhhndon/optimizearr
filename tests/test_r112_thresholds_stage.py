"""1.1.2 (owner decision 3, 2026-12-21): a library's score thresholds (the minimum, the upgrade-until score and the
upgrade step every profile it scores gets: instances.json `thresholds`) are staged from Profiles, and from the Ladder's
profile line, through the usual staging -> plan -> Apply. Checked: the staged file, validation, the protected refusal,
the staged model the plan loads, Unstage, and the plain form posts (no page script). Offline: the test config.
Run: python3 -m unittest tests.test_r112_thresholds_stage -v"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool  # noqa: E402
import service as S  # noqa: E402
import test_changes as CH  # noqa: E402

HTML = {"Accept": "text/html"}


def pending_inst(svc):
    with open(os.path.join(svc.pending_dir, "instances.json")) as fh:
        return json.load(fh)["instances"]


def set_live(svc, inst, **keys):
    with open(svc.config_path) as fh:
        cfg = json.load(fh)
    cfg["instances"][inst].update(keys)
    with open(svc.config_path, "w") as fh:
        json.dump(cfg, fh)
    svc.reload_if_changed()


def form(**kw):
    return dict({"section": "thresholds", "instance": "radarr"}, **kw)


def stage(svc, f):
    e = S.profile_form_edit(f)
    base = svc.profile_entry_staged(f["instance"], e["section"], e["match"])
    svc.stage(S.profile_stage_merge(e, base))
    return e, base


class Staging(CH.Base):
    def test_stage_writes_only_the_pending_thresholds(self):
        before = self.live_cfg()
        e, base = stage(self.svc, form(until_score="4,200", min_upgrade="100", min_score="-900"))
        self.assertEqual(e["value"], {"minFormatScore": -900, "cutoffFormatScore": 4200,
                                      "minUpgradeFormatScore": 100})
        self.assertEqual(pending_inst(self.svc)["radarr"]["thresholds"],
                         {"minFormatScore": -900, "cutoffFormatScore": 4200, "minUpgradeFormatScore": 100})
        self.assertEqual(self.live_cfg(), before)                       # the live config is untouched
        self.assertEqual(self.runner.calls, [])                         # nothing ran, no arr was called
        words = [S.describe_edit(x) for x in self.svc.pending_edits()]
        self.assertIn("radarr: score thresholds in every profile it scores: Min score -900, Upgrade until score "
                      "4,200, Min upgrade step 100 (instances.json)", words)
        # the flash names the change against the default the config leaves out (the step is the default already)
        self.assertEqual(S.profile_stage_words(e, base, self.svc.threshold_defaults("radarr")),
                         "Staged: radarr · score thresholds · Min score -1000 → -900, Upgrade until score 4100 → 4200")

    def test_a_blank_field_keeps_the_staged_one_and_the_config_keeps_other_keys(self):
        set_live(self.svc, "radarr", thresholds={"_comment": "mine", "minFormatScore": -500})
        stage(self.svc, form(until_score="4200"))
        stage(self.svc, form(min_upgrade="100"))
        self.assertEqual(pending_inst(self.svc)["radarr"]["thresholds"],
                         {"_comment": "mine", "minFormatScore": -500, "cutoffFormatScore": 4200,
                          "minUpgradeFormatScore": 100})
        self.assertEqual(sum(1 for x in self.svc.pending_edits() if x.get("section") == "thresholds"), 1)
        # back to the defaults: the three keys go, the comment stays
        stage(self.svc, form(remove="1"))
        self.assertEqual(pending_inst(self.svc)["radarr"]["thresholds"], {"_comment": "mine"})

    def test_validation(self):
        bad = [form(),                                            # sets nothing
               form(until_score="abc"), form(min_upgrade="0"), form(min_upgrade="-5"),
               form(until_score="1.5"), form(min_score="999999999"),
               form(min_score="5000", until_score="4000"),        # the minimum over the until score
               form(min_score="4150"),                            # over the default until score (4100, radarr)
               form(instance="nope", until_score="4000"),
               form(min_upgrade="150")]                           # over a gap the ladder keeps: its own check
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                stage(self.svc, f)
        self.assertEqual(self.svc.pending_files(), {})            # nothing was written
        with self.assertRaises(ValueError) as cm:
            stage(self.svc, form(min_score="5000", until_score="4000"))
        self.assertIn("Min score 5,000 is over the Upgrade until score 4,000", str(cm.exception))
        with self.assertRaises(ValueError) as cm:
            stage(self.svc, form(min_upgrade="150"))
        self.assertIn("breaks a scoring rule", str(cm.exception))
        # the service checks again whatever the form sends (types, keys, range)
        for v in ({"cutoffFormatScore": "4000"}, {"cutoffFormatScore": True}, {"other": 1},
                  {"minUpgradeFormatScore": 0}, {}):
            with self.assertRaises(ValueError, msg=v):
                self.svc.stage({"kind": "profile", "instance": "radarr", "section": "thresholds", "match": "",
                                "value": v})

    def test_never_on_a_protected_library(self):
        with self.assertRaises(ValueError) as cm:
            stage(self.svc, form(instance="radarr-4k", until_score="4000"))
        self.assertIn("Read only", str(cm.exception))
        self.assertEqual(self.svc.pending_files(), {})

    def test_the_plan_reads_the_staged_values(self):
        stage(self.svc, form(min_score="-900", until_score="4200"))
        m = self.svc._staged_model(self.svc.pending_edits())       # what Run plan loads
        b = arrtool.Builder(m, "radarr")
        R = b.build()
        self.assertEqual({k: R["thresholds"][k] for k in S.THRESHOLD_KEYS},
                         {"minFormatScore": -900, "cutoffFormatScore": 4200, "minUpgradeFormatScore": 100})
        _sc, th, _f = arrtool.profile_target(R, {"name": "1080p"}, b)
        self.assertEqual(th["cutoffFormatScore"], 4200)
        _sc, th, _f = arrtool.profile_target(R, {"name": "1080p · Efficient"}, b)
        self.assertEqual(th["cutoffFormatScore"], 2200)            # an Efficient copy keeps its own until score
        self.assertEqual(th["minFormatScore"], -900)

    def test_unstage(self):
        stage(self.svc, form(until_score="4200"))
        self.assertEqual(len(self.svc.pending_edits()), 1)
        self.svc.unstage(0)
        self.assertEqual(self.svc.pending_edits(), [])
        self.assertEqual(self.svc.pending_files(), {})

    def test_the_same_values_stage_nothing(self):
        set_live(self.svc, "radarr", thresholds={"cutoffFormatScore": 4200})
        with self.assertRaises(S.NothingToStage):
            e = S.profile_form_edit(form(until_score="4200"))
            self.svc.stage_one(S.profile_stage_merge(e, self.svc.profile_entry_staged("radarr", "thresholds", "")))


class PageData(CH.Base):
    def test_profiles_shows_now_config_and_staged(self):
        set_live(self.svc, "radarr", thresholds={"cutoffFormatScore": 4000})
        stage(self.svc, form(until_score="4200"))
        d = self.svc.profiles_page()
        lb = next(x for x in d["libraries"] if x["instance"] == "radarr")
        self.assertEqual(lb["th_config"], {"cutoffFormatScore": 4000})
        self.assertEqual(lb["th_staged"], {"cutoffFormatScore": 4200})
        self.assertEqual(lb["th_default"]["cutoffFormatScore"], 4100)
        h = S.render_profiles(dict(d, lib="radarr"))
        blk = h.split("id='lib-radarr-th'")[1].split("<details>")[0]
        self.assertIn(">Upgrade until score<", blk)
        self.assertRegex(blk, r">4,000<.*?staged: 4,200<")
        self.assertIn("default -1,000", blk)                       # the minimum the config leaves out
        # ranks-15 (1.1.2): Profiles only reads them; the one form is the Ladder's
        self.assertNotIn("name=section value=thresholds", blk)
        self.assertNotIn("name=until_score", blk)
        self.assertIn("href='/ladder?lib=radarr&amp;th=1#lband'>Change them on the Ladder →</a>", blk)
        self.assertNotIn("<script", blk)
        # a protected library has no block at all
        p = S.render_profiles(dict(d, lib="radarr-4k"))
        self.assertNotIn("-th'", p)
        self.assertNotIn("name=section value=thresholds", p)

    def test_ladder_fragment(self):
        h = S.threshold_quick_form("sonarr")
        self.assertIn("action='/changes/profile'", h)
        self.assertIn("name=back value=ladder", h)
        self.assertIn("name=instance value='sonarr'", h)
        for fld in ("min_score", "until_score", "min_upgrade"):
            self.assertIn(f"name={fld} ", h)
        self.assertEqual(S.threshold_quick_form(""), "")


class Posts(CH.Base):
    """the plain form posts, as a browser without page script sends them"""

    def setUp(self):
        super().setUp()
        self.srv = S.make_server(self.svc, 0, "127.0.0.1")
        self.port = self.srv.server_address[1]
        _testenv.serve(self.srv)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    req = CH.Pages.req
    origin = CH.Pages.origin

    def post(self, body):
        return self.req("POST", "/changes/profile", body, dict(self.origin, **HTML))

    def test_profiles_post_lands_on_the_block(self):
        code, _, r = self.post(form(min_score="", until_score="4200", min_upgrade=""))
        self.assertEqual(code, 303)
        loc = r.getheader("Location")
        self.assertTrue(loc.startswith("/profiles?lib=radarr&at=th&msg="), loc)
        self.assertTrue(loc.endswith("#lib-radarr-th"), loc)
        self.assertEqual(pending_inst(self.svc)["radarr"]["thresholds"], {"cutoffFormatScore": 4200})
        h = self.req("GET", loc.split("#")[0])[1].decode()
        blk = h.split("id='lib-radarr-th'")[1].split("</form>")[0]
        self.assertIn("Staged: radarr · score thresholds · Upgrade until score 4100 → 4200", blk)

    def said(self, **kw):
        loc = self.post(form(back="ladder", **kw))[2].getheader("Location")
        return str(self.svc.flash[re.search(r"[?&](?:msg|error)=(\w+)", loc).group(1)])

    def test_todays_score_leaves_nothing_staged(self):
        """CODE-5: the default typed into a library with no score of its own said "Nothing staged" and staged a line; so
        did the line moved and moved back"""
        self.assertIn("Nothing staged: those are its values already", self.said(until_score="4100"))
        self.assertEqual(self.svc.pending_edits(), [])
        self.svc.stage({"kind": "decision", "key": sorted(self.svc.change_choices()["decisions"])[0], "enabled": "on"})
        keep = self.svc.pending_edits()
        self.assertEqual(len(keep), 1)
        self.said(until_score="4100")
        self.assertEqual(self.svc.pending_edits(), keep)
        self.assertTrue(self.said(until_score="3000").startswith("Staged: radarr"))
        self.assertEqual(len(self.svc.pending_edits()), 2)
        w = self.said(until_score="4100")
        self.assertTrue(w.startswith("Unstaged: radarr · score thresholds · Upgrade until score 3000 → 4100, as it is now."), w)
        self.assertEqual(self.svc.pending_edits(), keep)
        # another field staged stays; a score of its own in the config is compared with that, not the default
        self.said(until_score="3000", min_score="-900")
        self.said(until_score="4100")
        self.assertEqual(pending_inst(self.svc)["radarr"]["thresholds"], {"minFormatScore": -900})
        self.svc.discard()
        set_live(self.svc, "radarr", thresholds={"cutoffFormatScore": 4000})
        self.said(until_score="4100")
        self.assertEqual(pending_inst(self.svc)["radarr"]["thresholds"], {"cutoffFormatScore": 4100})
        self.said(until_score="4000")
        self.assertEqual(self.svc.pending_edits(), [])

    def test_refusal_lands_on_the_block_and_the_ladder(self):
        code, _, r = self.post(form(instance="radarr-4k", until_score="4200"))
        self.assertEqual(code, 303)
        self.assertIn("/profiles?lib=radarr-4k&at=th&error=", r.getheader("Location"))
        code, _, r = self.post(form(instance="sonarr", min_upgrade="0", back="ladder"))
        self.assertEqual(code, 303)
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr&th=1&error="), r.getheader("Location"))
        self.assertEqual(self.svc.pending_files(), {})

    def test_ladder_post_lands_on_the_ladder(self):
        code, _, r = self.post(form(instance="sonarr", until_score="4000", back="ladder"))
        self.assertEqual(code, 303)
        self.assertTrue(r.getheader("Location").startswith("/ladder?lib=sonarr&th=1&msg="), r.getheader("Location"))
        self.assertEqual(pending_inst(self.svc)["sonarr"]["thresholds"], {"cutoffFormatScore": 4000})


if __name__ == "__main__":
    unittest.main()
