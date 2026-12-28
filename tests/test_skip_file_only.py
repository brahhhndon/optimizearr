"""1.0.10: sweep.skip_file_only (off unless set). On, the x264 and cf_score lanes skip a title the last audit found
scored down by a file-only format (file-only-penalty.json, no /parse call); the list's age, a library's 200-row cap
and a missing list are said. Off, nothing is skipped for it. Offline; made-up fakes.
Run: python3 -m unittest tests.test_skip_file_only -v"""
import csv, datetime, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_file_only_penalty as FO  # noqa: E402
import test_integration as I  # noqa: E402
import test_safety_confirms_settings as SC  # noqa: E402

SKIPPED = "skipped by sweep.skip_file_only"


class Sweep(FO.EndToEnd):
    """Fast Five (Radarr movie 1) is an x264 file scored down by an MP4 format a release never lists"""

    def setUp(self):
        super().setUp()
        next(f for f in self.radarr.files if f["movieId"] == 1)["mediaInfo"]["audioCodec"] = "AC3"  # lossy sound: a lossless one waits for its Lossless copy (1.2.7)

    def preview(self):
        rc, out = self.run_cmd(T.cmd_sweep, apply=False, preview=10, probe=None, batch=None, pause=None)
        self.assertEqual(rc, 0, out)
        return out

    def fast_five(self, out):
        return [ln for ln in out.splitlines() if "Fast Five" in ln]

    def targets(self):
        with open(T.state_path(self.model, "sweep-targets.csv"), newline="") as fh:
            return [r for r in csv.DictReader(fh) if r["title"] == "Fast Five"]

    def audit(self):
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)

    def test_off_by_default(self):
        self.audit()
        self.assertNotIn("skip_file_only", json.dumps(self.model.c["sweep"]))
        out = self.preview()
        self.assertNotIn("sweep.skip_file_only", out)
        self.assertEqual([r["skip"] for r in self.targets()], [""])     # searched as before
        self.assertIsNone(T.file_only_skip_list(self.model, self.model.c["sweep"]))

    def test_skipped_when_on_with_the_age_and_the_reason(self):
        self.audit()
        self.model.c["sweep"]["skip_file_only"] = True
        out = self.preview()
        self.assertIn("sweep.skip_file_only: the last audit's file-only list is from ", out)
        self.assertIn("under a day old; 1 title(s) it flags are skipped in the x264 and cf_score lanes", out)
        self.assertNotIn("more than 7 days old", out)
        self.assertIn(f"== {SKIPPED}: 1 title(s)", out)
        self.assertTrue(any("[x264] radarr Fast Five: a search can't fix it: scored down by MP4 (-500)" in ln
                            for ln in self.fast_five(out)), out)
        self.assertIn("(sweep.skip_file_only)", self.targets()[0]["skip"])
        r = T.why_not(self.model, {"radarr": self.clients["radarr"]}, "Fast Five")
        self.assertIn("sweep.skip_file_only", r["titles"][0]["targets"][0]["skip"])
        # it reads the list only: no /parse beyond what audit itself made
        self.model.c["sweep"]["skip_file_only"] = True
        calls = []
        orig = self.radarr.get
        self.radarr.get = lambda p, _o=orig: (calls.append(p), _o(p))[1]
        self.preview()
        self.assertFalse([p for p in calls if p.startswith("/parse")], calls)

    def test_the_skip_lifts_when_it_is_off(self):
        self.audit()
        self.model.c["sweep"]["skip_file_only"] = True
        self.assertIn(SKIPPED, self.preview())
        self.model.c["sweep"]["skip_file_only"] = False
        out = self.preview()
        self.assertNotIn(SKIPPED, out)
        self.assertEqual([r["skip"] for r in self.targets()], [""])

    def test_an_old_list_is_said_plainly(self):
        self.audit()
        p = T.state_path(self.model, T.FILE_ONLY_FILE)
        with open(p) as fh:
            d = json.load(fh)
        d["at"] = (datetime.datetime.now() - datetime.timedelta(days=10)).isoformat(timespec="seconds")
        T.write_json_atomic(p, d)
        self.model.c["sweep"]["skip_file_only"] = True
        out = self.preview()
        self.assertIn("10 days old", out)
        self.assertIn("that list is more than 7 days old: run audit for a fresh one", out)
        self.assertIn(SKIPPED, out)                                     # still used as it is

    def test_no_list_skips_nothing_and_says_so(self):
        self.model.c["sweep"]["skip_file_only"] = True
        out = self.preview()
        self.assertIn("sweep.skip_file_only is on, but there is no file-only list yet", out)
        self.assertIn("nothing is skipped for it, titles are searched as before", out)
        self.assertEqual([r["skip"] for r in self.targets()], [""])
        with open(T.state_path(self.model, T.FILE_ONLY_FILE), "w") as fh:
            fh.write("{not json")
        out = self.preview()
        self.assertIn("can't be read (JSONDecodeError)", out)
        self.assertEqual([r["skip"] for r in self.targets()], [""])


class Lines(unittest.TestCase):
    def fo(self, **inst):
        d = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "instances": inst}
        import tempfile
        tmp = tempfile.mkdtemp()
        m = FO.FakeModel(state_dir=tmp)
        T.write_json_atomic(os.path.join(tmp, T.FILE_ONLY_FILE), d)
        from unittest import mock
        with mock.patch.object(T, "state_path", lambda model, *p: os.path.join(tmp, *p)):
            return T.file_only_skip_list(m, {"skip_file_only": True})

    def test_a_capped_library_is_named(self):
        rows = [{"item": i, "title": f"T{i}", "season": "", "formats": [["MP4", -500]]}
                for i in range(T.FILE_ONLY_ROWS_MAX)]
        fo = self.fo(lib={"app": "radarr", "count": 260, "rows": rows, "unchecked": 0})
        self.assertEqual(fo["capped"], [("lib", T.FILE_ONLY_ROWS_MAX, 260)])
        text = "\n".join(T.file_only_skip_lines(fo, []))
        self.assertIn(f"lib: the audit found 260 flagged files but the list keeps {T.FILE_ONLY_ROWS_MAX}, so some "
                      "flagged titles may not be skipped", text)

    def test_sonarr_seasons_and_other_lanes(self):
        fo = self.fo(tv={"app": "sonarr", "count": 1, "rows": [{"item": 7, "title": "Show", "season": 2,
                                                                  "formats": [["MP4", -500]]}]})
        hit = {"instance": "tv", "id": 7, "season": 2, "lane": "x264"}
        self.assertIn("sweep.skip_file_only", T.file_only_skip_words(fo, hit))
        self.assertEqual(T.file_only_skip_words(fo, dict(hit, season=3)), "")
        self.assertEqual(T.file_only_skip_words(fo, dict(hit, lane="cutoff")), "")   # only x264 and cf_score
        self.assertIsNone(T.file_only_skip_list(None, {}))
        self.assertEqual(T.file_only_skip_lines(None), [])


def model_with(sweep=None):
    """the integration config with these sweep keys, loaded through arrtool's model check"""
    import tempfile
    with open(I.CONFIG) as fh:
        c = json.load(fh)
    if sweep is not None:
        c.setdefault("sweep", {}).update(sweep)
    p = os.path.join(tempfile.mkdtemp(), "instances.json")
    with open(p, "w") as fh:
        json.dump(c, fh)
    return T.Model(config_path=p)


class Config(unittest.TestCase):
    def test_the_model_check_takes_a_bool_only(self):
        self.assertIn("skip_file_only", T.KNOWN_SWEEP_KEYS)
        for bad in ("yes", 1, "true"):
            with self.assertRaises(T.Abort):
                model_with({"skip_file_only": bad})
        self.assertIs(model_with({"skip_file_only": True}).c["sweep"]["skip_file_only"], True)
        self.assertNotIn("skip_file_only", model_with().c.get("sweep") or {})


class Page(SC.Base):
    def live(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def test_the_tick_saves_through_the_model_check(self):
        self.go()
        ck = self.set_password()
        tab = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        self.assertIn("name=sw_skip_file_only", tab)
        self.assertIn("name=sw_fo_shown", tab)
        self.assertNotIn("name=sw_skip_file_only checked", tab)                   # off by default
        live = self.live()
        on = S.service_config(live)["jobs"]["sweep"].get("enabled")
        form = {"section": "schedule", "en_sweep": "on" if on else "", "sw_fo_shown": "1",
                "sw_skip_file_only": "on"}
        self.assertEqual(S.sweep_pace_form(form, live), {"skip_file_only": True})
        mut, _ = S.config_mutation(form, live)
        self.svc.save_config(mut, "test")
        self.assertIs(self.live()["sweep"]["skip_file_only"], True)
        tab = self.req("GET", "/settings?tab=schedule", self.html(ck))[1].decode()
        self.assertIn("name=sw_skip_file_only checked", tab)
        # unticked: the key comes out (off, its default); a form without the field changes nothing
        off = dict(form)
        off.pop("sw_skip_file_only")
        self.assertEqual(S.sweep_pace_form(off, self.live()), {"skip_file_only": None})
        self.assertEqual(S.sweep_pace_form({"section": "schedule"}, self.live()), {})
        mut, _ = S.config_mutation(off, self.live())
        self.svc.save_config(mut, "test")
        self.assertNotIn("skip_file_only", self.live()["sweep"])
        # the model check refuses anything but true or false
        with self.assertRaises(ValueError):
            self.svc.save_config(lambda c: c.setdefault("sweep", {}).update(skip_file_only="yes"), "test")
        self.assertNotIn("skip_file_only", self.live()["sweep"])
        self.assertIn("sweep.skip_file_only", S.form_config_paths("<input type=hidden name=section value=schedule>"))

    def test_turning_it_on_or_off_asks_in_amber(self):
        # 1.0.10 (the owner's call): amber, as the other sweep switches that change what the search does
        self.go()
        ck = self.set_password()
        live = self.live()
        on = S.service_config(live)["jobs"]["sweep"].get("enabled")
        form = {"section": "schedule", "en_sweep": "on" if on else "", "sw_fo_shown": "1", "sw_skip_file_only": "on"}
        self.assertEqual(S.schedule_save_tone(form, live), "warn")
        code, body, _ = self.req("POST", S.CONFIG_POST, self.html(ck), form)
        self.assertEqual(code, 200)
        self.assertIn("class='dlg dlg-warn'", body.decode())
        # off again: amber too; a Schedule save that leaves the tick as it is keeps the plain confirm
        self.assertEqual(S.schedule_save_tone({k: v for k, v in form.items() if k != "sw_skip_file_only"},
                                              dict(live, sweep=dict(live.get("sweep") or {}, skip_file_only=True))),
                         "warn")
        self.assertIsNone(S.schedule_save_tone({k: v for k, v in form.items() if k != "sw_skip_file_only"}, live))
        self.assertIsNone(S.schedule_save_tone(dict(form, section="general"), live))

    def test_the_title_page_says_why_and_where(self):
        sk = T.file_only_skip_words({"keys": {("lib", 1, ""): [{"formats": [["MP4", -500]]}]}, "error": ""},
                                    {"instance": "lib", "id": 1, "season": "", "lane": "x264"})
        html = S.why_not_sentence({"targets": [{"lane": "x264", "season": "", "skip": sk}]})
        self.assertIn("a search can&#x27;t fix it: scored down by MP4 (-500)", html.replace("&#39;", "&#x27;"))
        self.assertIn("Skip titles a search can't fix</b> is on", html)
        self.assertIn("/settings?tab=schedule&amp;open=sweep#job-sweep-pace", html)

    def test_saved_words(self):
        self.assertEqual(S.schedule_saved_words({"sweep": {}}, {"sweep": {"skip_file_only": True}}),
                         ["upgrade search: skip titles a search can't fix on"])


if __name__ == "__main__":
    unittest.main()
