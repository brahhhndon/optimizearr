"""1.1.0, backlog 22A (the owner's call): a suggested Bluray-1080p preferred size (95 MB per minute, data/tiers.json
suggested_quality_sizes) beside the quality sizes on Profiles, a link that opens the existing quality size form
filled in (the owner presses Stage), and the same proposal at first setup. Never set for the owner, never offered
over a preferred size his config already sets, never on a protected or non-Managed library.

Run from the tool folder:  python3 -m unittest tests.test_suggest_size -v"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


def lib(**kw):
    lb = {"instance": "radarr", "app": "radarr", "mode": "tiered", "protected": False, "lang_any": True,
          "live": {"quality": [{"name": "HD", "cutoff": "Bluray-1080p", "upgrades": True, "language": "Any",
                                "allowed": [["Bluray-1080p"]], "min_score": 0, "until_score": 5600, "min_upgrade": 100}],
                   "sizes": [{"quality": "WEBDL-1080p", "min": 5, "preferred": 1999, "max": 2000},
                             {"quality": "Bluray-1080p", "min": 5, "preferred": 1999, "max": 2000}]},
          "want": {}}
    lb.update(kw)
    return lb


class Data(unittest.TestCase):
    def test_the_suggestion_is_in_the_data(self):
        self.assertEqual(S.suggested_preferred(), 95)
        self.assertEqual(S.tiers_data()["suggested_quality_sizes"], {"Bluray-1080p": {"preferred": 95}})


class ProfilesHint(unittest.TestCase):
    def test_hint_beside_the_sizes_with_a_link_to_the_filled_in_form(self):
        h = S.render_profiles({"libraries": [lib()]})
        self.assertIn("<b>Suggested:</b> Bluray-1080p preferred size 95 MB per minute.</p>", h)
        self.assertIn("That is about 11 GB for a 2-hour movie, 4.3 GB for a 45-minute episode.", h)
        self.assertNotIn("GiB", h)                                          # one size unit a line (E31)
        self.assertIn("No score and no upgrade changes.", h)
        self.assertIn("<a href='/profiles?suggest_size=radarr#qs-radarr'>Fill in the form below</a>", h)
        # not filled in until the link is followed
        self.assertIn("<option value='' selected disabled>pick a quality…</option>", h)
        self.assertNotIn("value='95'", h)

    def test_the_link_fills_in_the_existing_form(self):
        h = S.render_profiles({"libraries": [lib(), lib(instance="sonarr", app="sonarr")],
                               "suggest_size": "radarr"})
        form = h[h.index("<form id='qs-radarr'"):]
        form = form[:form.index("</form>")]
        self.assertIn("action='/changes/profile'", form)
        self.assertIn("<input type=hidden name=section value=sizes>", form)
        self.assertIn("<option value='Bluray-1080p' selected>Bluray-1080p (now 5 / 1999 / 2000)</option>", form)
        self.assertIn("<input name=preferred maxlength=8 value='95'>", form)
        self.assertIn("<input name=min inputmode=decimal maxlength=8>", form)
        self.assertIn("<input name=max maxlength=8>", form)
        self.assertIn("Press Stage to stage it.", form)
        # 1.2.10 (X5-1): the iPhone's number pads have no minus and no letters: a score or "none" couldn't be typed
        for name in ("min_score", "until_score", "minimum_score", "preferred", "max"):
            self.assertNotRegex(h, f"<input name={name} [^>]*inputmode")
        self.assertNotRegex(_testenv.service_source(), r"name=(?:value|score|minimum_score|\{fld\}) inputmode")
        self.assertNotIn("confirmed", form)
        # 1.1.2: the other library isn't drawn (one library a page), only its line
        self.assertNotIn("<form id='qs-sonarr'", h)
        other = S.render_profiles({"libraries": [lib(), lib(instance="sonarr", app="sonarr")], "lib": "sonarr"})
        other = other[other.index("<form id='qs-sonarr'"):]
        other = other[:other.index("</form>")]
        self.assertNotIn("value='95'", other)
        self.assertIn("<option value='' selected disabled>", other)

    def test_never_over_a_preferred_the_config_sets(self):
        for kw in ({"want": {"quality_sizes": {"Bluray-1080p": {"preferred": 300}}}},
                   {"staged": {"quality_sizes": {"Bluray-1080p": {"preferred": None}}}}):
            h = S.render_profiles({"libraries": [lib(**kw)], "suggest_size": "radarr"})
            self.assertNotIn("<b>Suggested:</b>", h, kw)
            self.assertNotIn("value='95'", h, kw)
        # a min or max the config sets for it is not a preferred: still offered
        h = S.render_profiles({"libraries": [lib(want={"quality_sizes": {"Bluray-1080p": {"min": 10}}})]})
        self.assertIn("<b>Suggested:</b>", h)

    def test_not_on_protected_addon_or_other_apps(self):
        for kw in ({"protected": True, "mode": "protect"}, {"mode": "addon"}, {"app": "lidarr"}):
            h = S.suggest_size_html(lib(**kw))
            self.assertEqual(h, "", kw)
        h = S.render_profiles({"libraries": [lib(protected=True, mode="protect")], "suggest_size": "radarr"})
        self.assertNotIn("qs-radarr", h)

    def test_not_in_a_smallest_files_library(self):
        """1.3.0 (I2-1): there the smaller file wins, so a size to lean toward is wrong advice"""
        self.assertEqual(S.suggest_size_html(lib(small_files=True)), "")
        for app in ("radarr", "sonarr"):
            block = {"app": app, "mode": "tiered", "large264": False, "score_overrides": dict(S.small_files_scores(app))}
            self.assertEqual(S.wiz_size_suggestion(app, app, "tiered", block), "")
            self.assertNotEqual(S.wiz_size_suggestion(app, app, "tiered", dict(block, score_overrides={})), "")
        with mock.patch.object(S, "wiz_small_libs", lambda d, c: ["radarr"]):              # picked in step 3, not saved yet
            page = S._wiz_profiles({"libs": {n: {"mode": "tiered"} for n in ("radarr", "sonarr")}},
                                   {"cfg": {"instances": {n: {"app": n} for n in ("radarr", "sonarr")}}})
        self.assertNotIn("suggest_size=radarr", page)
        self.assertIn("suggest_size=sonarr", page)

    def test_the_handler_passes_only_the_name(self):
        src = _testenv.service_source()
        self.assertIn('d = dict(d, suggest_size=str(q.get("suggest_size") or "")[:120])', src)
        # an unknown name fills in nothing and is never shown
        h = S.render_profiles({"libraries": [lib()], "suggest_size": "<script>x</script>"})
        self.assertNotIn("<script>x", h)
        self.assertNotIn("value='95'", h)


class FirstSetup(unittest.TestCase):
    def test_proposal_for_a_managed_library(self):
        h = S.wiz_size_suggestion("radarr", "radarr", "tiered", {})
        self.assertIn("Suggested after setup: a preferred size for Bluray-1080p of 95 MB per minute.", h)
        self.assertIn("That is about 11 GB for a 2-hour movie.", h)
        self.assertIn("Nothing is set for you: <a href='/profiles?suggest_size=radarr#qs-radarr'>stage it on "
                      "Profiles</a>", h)

    def test_never_over_an_existing_preferred_and_only_managed(self):
        self.assertEqual(S.wiz_size_suggestion("radarr", "radarr", "tiered",
                                               {"quality_sizes": {"Bluray-1080p": {"preferred": 120}}}), "")
        for mode in ("protect", "addon", "uhd", "anime"):
            self.assertEqual(S.wiz_size_suggestion("radarr", "radarr", mode, {}), "", mode)
        self.assertEqual(S.wiz_size_suggestion("lidarr", "lidarr", "tiered", {}), "")

    def test_the_wizard_writes_no_quality_sizes(self):
        # the proposal is words and a link: the wizard's config never gains quality_sizes from it
        src = _testenv.getsource(S.wiz_size_suggestion)
        self.assertNotIn("quality_sizes\"] =", src)
        self.assertNotIn("<form", src)



class ProfileColumns(unittest.TestCase):
    def test_each_score_column_is_said_with_its_unit(self):
        # E31: Min score, Upgrade until score, Min upgrade step and Quality cutoff in plain words, points as the unit
        h = S.PROFILE_COLUMNS_HELP
        for words in ("Quality cutoff:", "Min score, in points:", "Upgrade until score, in points:",
                      "Min upgrade step, in points:"):
            self.assertIn(words, h)
        self.assertTrue(h.startswith("<details"))                         # folded: the table stays first


if __name__ == "__main__":
    unittest.main()
