"""1.0.5 (D105): fields for keys only the config file had. Each new field saves, refuses bad values in words, and
loads through the model check; the writer switches and the protect-mode exceptions are red confirms; keys and the
version gate still have no field. Offline. Run: python3 -m unittest discover -s tests"""
import collections, json, os, re, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("OPTIMIZEARR_ROOT") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")


def _src():
    return _testenv.service_source()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def base(self, protect=()):
        with open(EXAMPLE, encoding="utf-8") as fh:
            c = json.load(fh, object_pairs_hook=collections.OrderedDict)
        c["state_dir"] = os.path.join(self.d, "state")
        for n in protect:
            c["instances"][n]["mode"] = "protect"
        return c

    def loads(self, cfg):
        S.service_config(cfg)
        p = os.path.join(self.d, "c.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        T.Model(config_path=p, overlay_path=os.path.join(self.d, "o.json"), need_overlay=False,
                moves_path=os.path.join(self.d, "m.json"))

    def save(self, f, cfg):
        m, what = S.config_mutation(f, cfg)
        m(cfg)
        self.loads(cfg)
        return what


class JobTimeLimit(Base):
    def sched(self, cfg, **extra):
        f = {"section": "schedule"}
        for n, d in S.service_config(cfg)["jobs"].items():
            if d.get("enabled") is not False:
                f[f"en_{n}"] = "on"
            if "every_hours" in d:
                f[f"kind_{n}"], f[f"every_{n}"] = "every", str(d["every_hours"])
            elif "at" in d:
                f[f"kind_{n}"], f[f"at_{n}"] = "at", d["at"]
        f.update(extra)
        return f

    def test_save_blank_and_refusals(self):
        c = self.base()
        self.save(self.sched(c, **{"to_trash-watch": "90"}), c)
        self.assertEqual(c["service"]["jobs"]["trash-watch"]["timeout_min"], 90)
        self.save(self.sched(c, **{"to_trash-watch": ""}), c)
        self.assertNotIn("timeout_min", (c["service"]["jobs"].get("trash-watch") or {}))
        for bad in ("0", "1441", "abc", "2.5", "-3"):
            with self.subTest(bad), self.assertRaises(S.ScheduleFieldError) as e:
                S.config_mutation(self.sched(c, **{"to_trash-watch": bad}), c)
            self.assertIn("time limit", str(e.exception))

    def test_a_file_value_sent_back_stays(self):
        c = self.base()
        c.setdefault("service", {}).setdefault("jobs", {})["audit"] = {"timeout_min": 2000}
        self.save(self.sched(c, **{"to_audit": "2000"}), c)
        self.assertEqual(c["service"]["jobs"]["audit"]["timeout_min"], 2000)

    def test_field_has_default_placeholder_and_tasks_links_to_it(self):
        h = S.job_limit_field("trash-watch", {})
        self.assertIn("placeholder='30 (default)'", h)
        self.assertIn("name='to_trash-watch'", h)
        fold = S.job_timeout_fold("trash-watch", {"rc": 124})
        self.assertIn("#limit-trash-watch", fold)
        self.assertNotIn("no Settings page has a field", fold)


class ReadOnlyExceptions(Base):
    def form(self, **ticks):
        f = {"section": "ro_exceptions", "roxshown~radarr": "1"}
        f.update({f"rox~{k}~radarr": "on" for k, v in ticks.items() if v})
        return f

    def test_each_list_saves_and_loads(self):
        c = self.base(protect=("radarr",))
        self.save(self.form(rename=1, quality_repair=1, sweep=1, queue_clean=1), c)
        self.assertIs(c["instances"]["radarr"]["rename"], True)
        self.assertEqual(c["quality_repair"]["rename_only_libraries"], ["radarr"])
        self.assertEqual(c["sweep"]["protected_libraries"], ["radarr"])
        self.assertEqual(c["queue_clean"]["protected_libraries"], ["radarr"])
        self.save(self.form(), c)                      # all unticked: every entry goes, no empty block left
        self.assertNotIn("rename", c["instances"]["radarr"])
        self.assertNotIn("quality_repair", c)
        self.assertNotIn("protected_libraries", c["sweep"])

    def test_adding_is_a_danger_confirm_removing_is_not(self):
        c = self.base(protect=("radarr",))
        self.assertEqual(S.ro_exceptions_adding(self.form(sweep=1), c), [("radarr", "sweep")])
        txt = S.ro_exceptions_confirm_text([("radarr", "sweep")], "x")
        self.assertIn("radarr", txt)
        self.assertIn("missing titles", txt)
        c["sweep"]["protected_libraries"] = ["radarr"]
        self.assertEqual(S.ro_exceptions_adding(self.form(), c), [])
        src = _src()
        self.assertIn('if ro_adding and f.get("confirmed") == "1" and f.get("understood") != "1":', src)
        self.assertIn("check=RO_EXCEPTIONS_UNDERSTOOD", src)

    def test_refusals(self):
        c = self.base(protect=("radarr",))
        with self.assertRaises(ValueError):            # the label fix without renames
            S.config_mutation(self.form(quality_repair=1), c)
        with self.assertRaises(ValueError):            # a managed library can't be added
            S.config_mutation({"section": "ro_exceptions", "roxshown~sonarr": "1", "rox~sweep~sonarr": "on"}, c)
        with self.assertRaises(ValueError):            # a field the form never has
            S.config_mutation(dict(self.form(), **{"rox~delete~radarr": "on"}), c)
        with self.assertRaises(S.NothingToSave):
            S.config_mutation(self.form(), c)

    def test_nothing_ticked_by_default_and_names_kept(self):
        c = self.base(protect=("radarr",))
        c["queue_clean"] = {"protected_libraries": ["lidarr"]}
        self.assertEqual(S.ro_exceptions_now(c)["radarr"],
                         {"rename": False, "quality_repair": False, "sweep": False, "queue_clean": False, "_ro": True})
        self.save(self.form(queue_clean=1), c)
        self.assertEqual(c["queue_clean"]["protected_libraries"], ["lidarr", "radarr"])
        h = S.render_ro_exceptions({"ro_exceptions": S.ro_exceptions_now(self.base(protect=("radarr",)))})
        self.assertNotIn(" checked", h)
        self.assertEqual(S.render_ro_exceptions({"ro_exceptions": {}}), "")


class RulesCards(Base):
    NEW = ("quarantine", "integrity_scan", "detect_deletions", "fleet", "watch_audit", "sub_audit")

    def test_cards_save_load_and_refuse(self):
        for blk in self.NEW:
            for key, kind, _l, lim in S.INTEGRATION_EDITORS[blk][1]:
                with self.subTest(f"{blk}.{key}"):
                    c = self.base()
                    v = str(lim[1]) if kind == "int" else "on" if kind == "bool" else "English\nFrench"
                    m, _w = S.integration_mutation({"block": blk, key: v}, c)
                    m(c)
                    self.loads(c)
                    if kind == "int":
                        with self.assertRaises(ValueError):
                            S.integration_mutation({"block": blk, key: str(lim[1] + 1)}, self.base())
                        with self.assertRaises(ValueError):
                            S.integration_mutation({"block": blk, key: "x"}, self.base())

    def test_quarantine_wait_keeps_its_minimum(self):
        with self.assertRaises(ValueError):
            S.integration_mutation({"block": "quarantine", "expire_days": "6"}, self.base())

    def test_no_writer_switch_is_a_field(self):
        for blk in self.NEW:
            for key, *_x in S.INTEGRATION_EDITORS[blk][1]:
                self.assertNotIn((blk, key), S.WRITER_SWITCH_KEYS)

    def test_switches_are_red_confirms(self):
        for sw in ("quarantine.cleanup_enabled", "integrity_scan.replace_corrupt"):
            with self.subTest(sw):
                c = self.base()
                self.assertFalse(S.page_switch_on(c, sw))
                card, _lbl, word, tick = S.PAGE_SWITCHES[sw]
                self.assertIn(card, S.RULE_CARDS)
                self.assertTrue(word.endswith("on…") and tick.startswith("I understand"))
                on = S.writer_switch_confirm_text(sw, "on", c)
                self.assertIn("Nothing is deleted by turning this on", on)
                m, _w = S.config_mutation({"section": "writer_switch", "switch": sw, "enabled": "on"}, c)
                m(c)
                self.loads(c)
                self.assertTrue(S.page_switch_on(c, sw))

    def test_cards_render_on_rules_with_default_pill(self):
        h = S.render_integration_forms({"blocks": {}}, rules=True)
        self.assertIn("<h3 class=igrp>Files and checks</h3>", h)
        for blk in self.NEW:
            self.assertIn(f"id='int-{blk}'", h)
        self.assertIn(">Default</span>", h)   # live review (system-21): Default / Custom, was "Defaults"
        self.assertNotIn("id='int-quarantine'", S.render_integration_forms({"blocks": {}}))


class NoSecretFields(unittest.TestCase):
    SECRET = re.compile(r"(password|token|api_?key|secret)\Z", re.I)

    def test_no_card_field_takes_a_secret_or_the_version_gate(self):
        for blk, (_t, fields) in S.INTEGRATION_EDITORS.items():
            for key, kind, *_x in fields:
                self.assertFalse(self.SECRET.search(key) and kind != "env", f"{blk}.{key}")
        src = _src()
        self.assertNotRegex(src, r"name=['\"]?allow_untested")
        self.assertNotIn("allow_untested_arr_versions", " ".join(k for k, *_x in S.RO_EXCEPTIONS))


if __name__ == "__main__":
    unittest.main()
