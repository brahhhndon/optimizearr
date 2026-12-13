"""Keep / Efficient advice by what the library is: a 4K library, a Language guards only one, a Managed one without
the variant and one with Keep only each get their own sentence on Storage → Space hogs (the note and the row) and on
To fix (the watch row), and nothing promises a tick box Settings → Libraries doesn't have. Offline.
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_container as C  # noqa: E402

LIBS = {"radarr": {"app": "radarr", "mode": "tiered", "ladder": "standard"},
        "radarr-uhd": {"app": "radarr", "mode": "addon", "pack": "uhd"},
        "sonarr-lg": {"app": "sonarr", "mode": "addon", "uhd": False},
        "sonarr": {"app": "sonarr", "mode": "tiered", "ladder": "tv",
                   "features": {"variants": ["Keep"]}}}
OV = {"sonarr": ["Keep"]}                         # what overlay_choices gives for LIBS


def hog(lib, item):
    return {"lib": lib, "app": LIBS[lib]["app"], "item": item, "title": f"T{item}", "year": 2000, "size": 9e9,
            "hours": 2.0, "codec": "x264", "quality": "Bluray-1080p"}


def libraries_form_html(svc):
    return S.render_config_tab("libraries", S.settings_view(svc), "password")


class Advice(unittest.TestCase):
    def test_each_kind_of_library_gets_its_own_sentence(self):
        self.assertIsNone(S.variant_unavailable("sonarr", "Keep", LIBS, OV))
        uhd = S.variant_unavailable("radarr-uhd", "Efficient", LIBS, OV)
        self.assertIn("is a 4K library: it gets no Efficient or Keep copy", uhd[0])
        self.assertEqual(uhd[1], "")                           # nothing to do: no link
        lg = S.variant_unavailable("sonarr-lg", "Keep", LIBS, OV)
        self.assertIn("sonarr-lg is Language guards only", lg[0])
        self.assertIn("/settings?tab=libraries#lib-sonarr-lg", lg[1])
        man = S.variant_unavailable("radarr", "Efficient", LIBS, OV)
        self.assertIn("Efficient isn't turned on for radarr. Tick Efficient for it on Settings → Libraries", man[0])
        self.assertEqual((man[1], man[2]), ("/settings?tab=libraries#lib-radarr", "Tick Efficient on Settings"))
        # Managed with its own ladder: no tick box for that type, so the config file (its path is on About)
        own = S.variant_unavailable("c", "Keep", {"c": {"app": "sonarr", "mode": "ladder", "tiers": ["x"]}}, {})
        self.assertIn("features → variants", own[0])
        self.assertEqual(own[1], "/system/about")
        # per variant: Keep only is not Efficient
        self.assertIn("Efficient isn't turned on for sonarr", S.variant_unavailable("sonarr", "Efficient", LIBS, OV)[0])
        anime = S.variant_unavailable("a", "Keep", {"a": {"app": "sonarr", "mode": "addon", "pack": "anime"}}, {})
        self.assertIn("a is Managed (anime)", anime[0])

    def test_hog_note_and_rows(self):
        files = [hog("radarr", 1), hog("radarr-uhd", 2), hog("sonarr-lg", 3), hog("sonarr", 4)]
        h = S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": files}, "libs": LIBS, "ov": OV},
                            {"per": "all"})
        self.assertIn("No Stage: Efficient button in radarr</b>: Efficient isn&#x27;t turned on for radarr", h)
        self.assertIn("radarr-uhd is a 4K library", h)
        self.assertIn("sonarr-lg is Language guards only", h)
        # Keep only: the row has its Keep button, and the note says Efficient isn't on
        self.assertIn("Efficient isn&#x27;t turned on for sonarr", h)
        self.assertIn("Stage: Keep this copy", h)
        self.assertIn("href='/settings?tab=libraries#lib-radarr'>Tick Efficient on Settings →</a>", h)
        self.assertNotIn("top of the ladder", h)
        self.assertNotIn("upgrade-until", h)
        self.assertEqual(S.hog_no_action(hog("radarr-uhd", 2), LIBS, OV), "4K library: no Keep or Efficient copy")


class WatchRows(C.ServiceBase):
    def rows(self, svc):
        os.makedirs(svc.state_dir, exist_ok=True)
        with open(os.path.join(svc.state_dir, "watch-audit.json"), "w") as fh:
            json.dump({"rows": [
                {"kind": "efficient", "instance": n, "id": i, "title": f"T{i}", "gb": 30, "gb_reclaimable": 20}
                for i, n in enumerate(LIBS, 1)] + [
                {"kind": "keep", "instance": "sonarr", "id": 9, "title": "Fav", "plays": 5}]}, fh)
        svc.overlay_choices = lambda: OV
        svc.cfg = {"instances": LIBS}
        return {i["library"] + ":" + i["id"].rsplit(":", 2)[-2]: i for i in svc.fix_items() if i["area"] == "watch"}

    def test_watch_rows_and_buttons(self):
        svc = self.service(jobs={})
        by = self.rows(svc)
        r = by["radarr:efficient"]
        self.assertIn("Efficient isn't turned on for radarr", r["fix"])
        acts = S.fix_actions(r, OV, {}, "/fix")
        self.assertIn("href='/settings?tab=libraries#lib-radarr'>Tick Efficient on Settings →</a>", acts)
        r = by["radarr-uhd:efficient"]
        self.assertIn("is a 4K library", r["fix"])
        self.assertNotIn("Tick", S.fix_actions(r, OV, {}, "/fix"))
        r = by["sonarr-lg:efficient"]
        self.assertIn("Language guards only", r["fix"])
        self.assertIn("/settings?tab=libraries#lib-sonarr-lg", S.fix_actions(r, OV, {}, "/fix"))
        # Keep only: the Efficient row gets no Keep button, the Keep row gets it
        acts = S.fix_actions(by["sonarr:efficient"], OV, {}, "/fix")
        self.assertNotIn("Stage: Keep this copy", acts)
        self.assertIn("Tick Efficient on Settings", acts)
        self.assertIn("Stage: Keep this copy", S.fix_actions(by["sonarr:keep"], OV, {}, "/fix"))

    def test_no_tick_promised_unless_the_libraries_form_has_one(self):
        svc = self.service(jobs={})
        by = self.rows(svc)
        files = [hog(n, i) for i, n in enumerate(LIBS, 1)]
        hogs = S._storage_hogs({"files": {"at": "2026-12-01T00:00:00", "files": files}, "libs": LIBS, "ov": OV},
                               {"per": "all"})
        said = {}
        for i in by.values():
            said.setdefault(i["library"], []).append(i["fix"] + S.fix_actions(i, OV, {}, "/fix"))
        for n in LIBS:
            said.setdefault(n, []).append("".join(re.findall(rf"<p class=\w+><b>No Stage: Efficient button in {n}</b>.*?</p>", hogs)))
        # the Libraries form for exactly these libraries: a "Tick X" sentence only where that box is on the row
        svc.cfg = dict(svc.cfg, instances=LIBS)
        form = libraries_form_html(svc)
        for n, texts in said.items():
            row = re.search(rf"<tr id='lib-{re.escape(n)}'>.*?</tr>", form, re.S)
            row = row.group(0) if row else ""
            for v in ("Keep", "Efficient"):
                box = re.search(rf"<input type=checkbox name='vk~{re.escape(n)}~\d' value='{v}'", row)
                for t in texts:
                    if f"Tick {v}" in t:
                        self.assertTrue(box, f"{n}: says Tick {v} but its Libraries row has no {v} box")
        self.assertIn("name='vk~radarr~1' value='Efficient'", form)
        self.assertNotIn("name='vk~radarr-uhd~", form)
        self.assertNotIn("name='vk~sonarr-lg~", form)
        self.assertIn("none on a 4K library", form)


class SaveBoxes(unittest.TestCase):
    def cfg(self):
        return {"ladders": {"standard": []}, "instances": {
            "radarr": {"app": "radarr", "mode": "tiered", "ladder": "standard",
                       "features": {"variants": ["Lossless", "Keep"]}},
            "radarr-4k": {"app": "radarr", "mode": "addon", "pack": "uhd"},
            "ro": {"app": "radarr", "mode": "protect"}}}

    def test_save_keeps_lossless_and_writes_the_ticks(self):
        import copy
        c = self.cfg()
        mutate, what = S.config_mutation({"section": "general", "vkshown~radarr": "1",
                                          "vk~radarr~1": "Efficient"}, c)
        c2 = copy.deepcopy(c)
        mutate(c2)
        self.assertEqual(c2["instances"]["radarr"]["features"]["variants"], ["Lossless", "Efficient"])
        self.assertEqual(what, "the libraries")
        mutate, _ = S.config_mutation({"section": "general", "vkshown~radarr": "1"}, c)
        c3 = copy.deepcopy(c)
        mutate(c3)
        self.assertEqual(c3["instances"]["radarr"]["features"]["variants"], ["Lossless"])
        # same set: the file is left as it is
        mutate, _ = S.config_mutation({"section": "general", "vkshown~radarr": "1", "vk~radarr~0": "Keep"}, c)
        c4 = copy.deepcopy(c)
        mutate(c4)
        self.assertEqual(c4, c)

    def test_refused_for_other_types_and_odd_values(self):
        c = self.cfg()
        for f in ({"section": "general", "vkshown~radarr-4k": "1", "vk~radarr-4k~0": "Keep"},
                  {"section": "general", "vkshown~ro": "1"},
                  {"section": "general", "vkshown~radarr": "1", "vk~radarr~0": "Lossless"}):
            with self.assertRaises(ValueError):
                S.config_mutation(f, c)

    def test_a_type_change_in_the_same_save_decides(self):
        import copy
        c = self.cfg()
        # Managed -> Language guards only, with Efficient ticked: the type wins, features.variants stays as it was
        mutate, _ = S.config_mutation({"section": "general", "mode_radarr": "addon", "vkshown~radarr": "1",
                                       "vk~radarr~1": "Efficient"}, c)
        c2 = copy.deepcopy(c)
        mutate(c2)
        self.assertEqual(c2["instances"]["radarr"]["mode"], "addon")
        self.assertEqual(c2["instances"]["radarr"]["features"]["variants"], ["Lossless", "Keep"])
        # the same to Read only
        mutate, _ = S.config_mutation({"section": "general", "mode_radarr": "protect", "vkshown~radarr": "1",
                                       "vk~radarr~1": "Efficient"}, c)
        c3 = copy.deepcopy(c)
        mutate(c3)
        self.assertEqual(c3["instances"]["radarr"]["features"]["variants"], ["Lossless", "Keep"])
        # staying Managed: the ticks are written as before
        mutate, _ = S.config_mutation({"section": "general", "mode_radarr": "tiered:standard", "vkshown~radarr": "1",
                                       "vk~radarr~1": "Efficient"}, c)
        c4 = copy.deepcopy(c)
        mutate(c4)
        self.assertEqual(c4["instances"]["radarr"]["features"]["variants"], ["Lossless", "Efficient"])

    def test_form_paths_name_the_variants(self):
        html = S.variant_boxes("radarr", {"mode": "tiered", "is_4k": False, "variants": ["Keep"]})
        self.assertIn("checked> Keep", html)
        self.assertIn("instances.radarr.features.variants", S.form_config_paths(
            "<input type=hidden name=section value=general>" + html))


if __name__ == "__main__":
    unittest.main()
