"""A refused save in words (round 18, package M): the config model check's refusals say "This wasn't saved", name a
library as "library" with the page's type names and keep the tool's exact line; the Changes form and Schedule
refusals use the page's words; a wizard refusal returns the step of the form that raised it"""
import os
import sys
import unittest
import unittest.mock

import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: F401,E402
import service as S  # noqa: E402

REAL = (
    "config: instance radarr mode must be tiered, ladder, addon or protect",
    "config: instance radarr has unknown keys ['foo']",
    "config: unknown fleet key(s) ['bogus']",
    "config: ladder tv names unknown tier 'x266'",
    "config: instance sonarr names unknown ladder tier 'x266' (data/tiers.json cartoon_tiers)",
    "config: instance radarr app must be radarr or sonarr",
    "config: instance kids (mode ladder) needs \"tiers\": a list of ladder tiers (data/tiers.json cartoon_tiers)",
    "service.jobs.verify.at must be HH:MM",
    "service: unknown key(s) ['x']",
    "config: sweep.protected_libraries names ['radarr']: those are managed already, so the sweep is refused",
)


class ConfigRefusalWords(unittest.TestCase):
    def test_ten_real_lines(self):
        for raw in REAL:
            with self.subTest(raw=raw):
                t = S.config_refusal_words(raw)
                self.assertTrue(t.startswith("This wasn't saved"), t)
                plain = t.split("The exact line:")[0]
                self.assertNotIn("instance ", plain)
                self.assertNotIn("tiered, ladder", plain)
                self.assertIn(raw, t)                       # the original line is kept as the detail

    def test_the_pages_type_names_and_library_word(self):
        t = S.config_refusal_words(REAL[0])
        self.assertIn("Library radarr: its type must be Managed, Language guards only or Read only", t)
        self.assertIn("Language guards only library", S.config_refusal_words(
            "config: instance k (mode addon) has no ladder"))

    def test_a_job_is_named_by_label_and_its_page(self):
        t = S.config_refusal_words("service.jobs.verify.at must be HH:MM")
        self.assertIn(S.job_label("verify")[0], t)
        self.assertIn("Settings → Schedule", t)

    def test_the_other_leads(self):
        self.assertTrue(S.config_refusal_words("config: x", "file").startswith(S.CFG_FILE_LEAD))
        self.assertTrue(S.config_refusal_words("config: x", "load").startswith(S.CFG_LOAD_LEAD))

    def test_an_unknown_line_is_kept_whole(self):
        t = S.config_refusal_words("config: something new and odd")
        self.assertIn("Something new and odd.", t)
        self.assertIn("config: something new and odd", t)

    def test_an_os_error_reads_in_words(self):
        t = S.refusal_text(OSError(30, "Read-only file system", "/config/instances.json"))
        self.assertTrue(t.startswith("Not saved: "), t)
        self.assertIn("Read-only file system", t)           # the exact error stays
        self.assertEqual(S.refusal_text(ValueError("plain")), "plain")


class Forms(unittest.TestCase):
    def test_schedule_refusals_name_the_job_by_label(self):
        name = S.job_label("verify")[0]
        for f, word in (({"kind_verify": "at", "at_verify": "9pm"}, "a time like 03:30"),
                        ({"kind_verify": "every", "every_verify": "x"}, "must be a number"),
                        ({"kind_verify": "every", "every_verify": "900"}, "0.25 to 168")):
            with self.assertRaises(ValueError) as cm:
                S.config_mutation(dict(f, section="schedule"), {})
            self.assertTrue(str(cm.exception).startswith(name + ": "), str(cm.exception))
            self.assertIn(word, str(cm.exception))

    def test_a_stale_form_says_to_reload(self):
        with self.assertRaises(ValueError) as cm:
            S.config_mutation({"section": "nothing-like-it"}, {})
        self.assertEqual(str(cm.exception), S.STALE_FORM)

    def test_the_staged_clash_has_a_changes_link(self):
        t = S.flash_text("This wasn't saved: a change waiting on Changes sets the same thing "
                         f"({S.clash_words('instances.radarr.score_overrides')}). Apply or discard it there first.")
        self.assertEqual(t.fix, "changes")
        self.assertIn("radarr's score overrides", t)

    def test_a_wizard_refusal_returns_the_step_of_its_form(self):
        for form, step in (({"section": "integration", "block": "qbit"}, 5), ({"section": "job_on", "job": "x"}, 6),
                           ({"section": "instance_add"}, 2), ({"section": "general", "mode_a": "protect"}, 3),
                           ({"section": "general", "spshown~a": "1"}, 4)):
            self.assertEqual(S.wizard_form_step(form), step)
        # whatever words it holds: a library called reports-4k does not land on the reports step
        e = S.WizErr("reports-4k: no such job or profile", 5)
        self.assertEqual(S.wizard_err_step(e, {}, {}), 5)
        self.assertEqual(S.wizard_err_step("a profile is wrong", {}, {}), 4)     # a bare text still falls back

    def test_wizard_preview_carries_the_step_of_the_form_that_raised(self):
        draft = {"apps": {"qbit": "not an address"}}
        with unittest.mock.patch.object(S, "wizard_forms", lambda d, c: [
                {"section": "integration", "block": "qbit"}]), \
                unittest.mock.patch.object(S, "config_mutation", side_effect=ValueError("profile reports: no")):
            _new, _forms, err = S.wizard_preview(draft, {})
        self.assertEqual(S.wizard_err_step(err, draft, {}), 5)       # its words say profile and reports: it is 5


if __name__ == "__main__":
    unittest.main()
