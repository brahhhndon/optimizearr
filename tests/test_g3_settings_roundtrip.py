"""1.0.8 test review W6: the Settings cards are tested for their markup and for their handlers, but not together. Here
each card form is read off the served page exactly as a browser would send it, posted back with no edit and the
confirm tick, and the saved config must not change: a field the page draws but the save does not read (or reads
differently) shows up as a change nobody made. Forms that are an action (turn a writer on or off, add or remove a library or a
notification target, Report only) are skipped: they have their own confirm page and tests. Offline."""
import copy
import json
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402
import test_key_variables_and_saves as KV  # noqa: E402
import test_settings_config as SCF  # noqa: E402

TABS = ("libraries", "general", "integrations", "rules", "schedule", "notifications")
# forms that are an action, not a card of fields: they add, remove or flip something by being pressed
SKIP_SECTIONS = ("writer_switch", "instance_remove", "instance_add", "integration_remove", "report_only", "notify_add",
                 "notify_remove")


# the one field that writes down what it shows: Notifications fills "Status page address" from the address the page was
# opened at (its help says "press Save to keep it"). Since 1.0.9 the digest time's default and a blank quiet hours are
# no longer written on an untouched save. Nothing else may be written.
ALLOWED_ADDED = {"notify": {"notify.base_url"}}


def added(before, after, path=""):
    """the paths in `after` that `before` lacks, or None when a value that was there changed or went away"""
    if isinstance(before, dict) and isinstance(after, dict):
        out = set()
        for k in before:
            if k not in after:
                return None
        for k, v in after.items():
            if k not in before:
                out.add(f"{path}{k}")
                continue
            sub = added(before[k], v, f"{path}{k}.")
            if sub is None:
                return None
            out |= sub
        return out
    return set() if before == after else None


class RoundTrip(SCF.Base):
    def forms(self, tab):
        body = self.req("GET", f"/settings?tab={tab}", self.ck)[1].decode()
        p = KV.FormFields()
        p.feed(body)
        return body, p.forms

    def test_every_card_saved_untouched_changes_nothing(self):
        self.all_untouched()

    def test_values_only_the_config_file_can_hold_come_back_as_they_are(self):
        """the tool accepts them and the form's own range doesn't: an untouched save is not refused, and the browser
        isn't told to stop it"""
        cfg = self.file()
        cfg["queue_clean"] = {"strikes": {"default": 3, "stalled": 5}, "min_hours": 1.5, "max_removals": 900,
                              "keep_in_client_indexers": ["A, B (Prowlarr)"]}
        cfg["qbit"] = {"url": "http://qb:8080", "timeout": 0.5}
        for k in ("jellyfin", "emby"):
            cfg[k] = {"url": f"http://{k}:8096", "api_key_env": k.upper() + "_API_KEY", "min_age_hours": 0}
        cfg.setdefault("sweep", {}).update(batch=80, pause=30, max_searches_per_day=0)
        jobs = cfg.setdefault("service", {}).setdefault("jobs", {})
        jobs["audit"], jobs["verify"] = {"every_hours": 336}, {"every_hours": 0.1}
        jobs["hygiene-audit"] = {"every_hours": 1.23456789, "timeout_min": 0.5}
        with open(self.svc.config_path, "w") as fh:
            json.dump(cfg, fh)
        with self.svc.lock:
            self.svc._maybe_reload(self.svc.clock(), force=True)
        self.assertIsNone(self.svc.config_error)
        self.all_untouched()
        for tab in ("rules", "schedule", "integrations"):
            for tag in re.findall(r"<input[^>]*type=number[^>]*>", self.forms(tab)[0]):
                v, lo, hi = (re.search(rx, tag) for rx in (r"value='([\d.]+)'", r"min=([\d.]+)", r"max=([\d.]+)"))
                if v:
                    self.assertTrue((not lo or float(v.group(1)) >= float(lo.group(1)))
                                    and (not hi or float(v.group(1)) <= float(hi.group(1))), tag)
        rules = self.forms("rules")[0]
        self.assertNotIn("name='strikes'", rules)
        self.assertIn("default 3, stalled 5", rules)
        # one such row no longer stops another job's change
        code, _, h = self.save(self.schedule_form(**{
            "kind_audit": "every", "unit_audit": "hours", "every_audit": "336", "kind_verify": "every",
            "unit_verify": "minutes", "every_verify": "6", "unit_hygiene-audit": "hours",
            "every_hygiene-audit": "1.23457", "en_drift": None}))
        self.assertEqual(code, 303)
        after = self.file()["service"]["jobs"]
        self.assertEqual((after["audit"], after["verify"], after["drift"]["enabled"]),
                         ({"every_hours": 336}, {"every_hours": 0.1}, False))

    def test_an_indexer_name_with_a_comma_stays_one_name(self):
        name = "A, B (Prowlarr)"
        for typed, ticked in ((name, {}), ("", {"keep_in_client_indexers~0": name})):
            c = {}
            S.integration_mutation(dict(ticked, block="queue_clean", keep_in_client_indexers=typed), {})[0](c)
            self.assertEqual(c["queue_clean"]["keep_in_client_indexers"], [name])
        c = {}
        S.integration_mutation({"block": "sub_audit", "languages": "en, nl"}, {})[0](c)   # languages still part there
        self.assertEqual(c["sub_audit"]["languages"], ["en", "nl"])

    def test_the_slow_rule_needs_a_limit(self):
        """1.3.0 (F3-5): on with no limit it never found one; both limits only the config file had are fields"""
        with self.assertRaisesRegex(ValueError, "Remove: slow needs a limit"):
            S.integration_mutation({"block": "queue_clean", "categories.slow": "on"}, {})
        c = {}
        S.integration_mutation({"block": "queue_clean", "categories.slow": "on", "slow_min_kbps": "100"}, {})[0](c)
        self.assertEqual((c["queue_clean"]["categories"]["slow"], c["queue_clean"]["slow_min_kbps"]), (True, 100))
        with self.assertRaisesRegex(ValueError, "Remove: slow needs a limit"):                 # its only limit taken away
            S.integration_mutation({"block": "queue_clean", "categories.slow": "on", "slow_min_kbps": "0"}, c)
        # a config that already has it on without one still saves its other rules
        S.integration_mutation({"block": "queue_clean", "categories.slow": "on", "strikes": "4"},
                               {"queue_clean": {"categories": {"slow": True}}})[0](c)
        self.assertEqual(c["queue_clean"]["strikes"], 4)
        h = S._integration_card("queue_clean", {"slow_max_hours": 48}, None, None)
        self.assertIn("Slow: under (KB/s) <input name='slow_min_kbps'", h)
        self.assertIn("name='slow_max_hours' value='48'", h)

    def all_untouched(self):
        checked, changed = 0, []
        for tab in TABS:
            n_forms = len(self.forms(tab)[1])
            for i in range(n_forms):
                _, forms = self.forms(tab)                       # drawn again: a save moves the page's stamp
                if i >= len(forms):
                    break
                f = forms[i]
                names = dict(f)
                if "section" not in names or names["section"] in SKIP_SECTIONS:
                    continue
                before = self.file()
                form = [(k, v) for k, v in f if k != "confirmed"] + [("confirmed", "1")]
                code, _, h = self.req("POST", "/settings/config", self.html(self.ck), form)
                after = self.file()
                checked += 1
                extra = added(before, after)
                if after != before and (extra is None or extra != ALLOWED_ADDED.get(names["section"], set())):
                    changed.append((tab, names["section"], extra))
                self.assertIn(code, (200, 303), (tab, names["section"], h))
                if names["section"] not in ("quarantine_on", "integration_add"):       # those two need a first step
                    self.assertNotIn("error=", h.get("Location") or "", (tab, names["section"]))
        self.assertGreater(checked, 10)                          # the tabs really did have cards to post
        self.assertEqual(changed, [], "a card saved with no edit changed the config")


if __name__ == "__main__":
    unittest.main()
