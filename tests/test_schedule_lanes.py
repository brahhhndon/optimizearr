"""1.0.5: Settings → Schedule's fields for the upgrade search's three fix lanes (sweep.lanes.language / hdr /
badfile, searches a day, blank or 0 = off). Off to on is a writer turned on: the Schedule's red confirm and its tick
box, checked by the service; raising or lowering a lane that is on is an ordinary save. Only those three keys change.
Offline. Run: python3 -m unittest discover -s tests -v"""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_settings_config as TC  # noqa: E402


class LaneForm(unittest.TestCase):
    def test_parse_only_the_changes(self):
        cfg = {"sweep": {"lanes": {"x264": 10, "language": 2}}}
        base = {"ln_shown": "1"}
        self.assertEqual(S.sweep_lanes_form({}, cfg), {})                          # an older form: nothing
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_language="2"), cfg), {})
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_language="2", ln_hdr="3"), cfg), {"hdr": 3})
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_language=""), cfg), {"language": None})
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_language="0"), cfg), {"language": None})
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_language="2", ln_badfile="5000"), cfg), {"badfile": 5000})
        # a lane the config file gives no daily limit (null) keeps it while its field is blank; 0 turns it off
        nolim = {"sweep": {"lanes": {"hdr": None}}}
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_hdr=""), nolim), {})
        self.assertEqual(S.sweep_lanes_form(dict(base, ln_hdr="0"), nolim), {"hdr": None})

    def test_refused(self):
        for bad in ("-1", "5001", "x", "1.5", "99999", "1e3"):
            with self.assertRaises(S.ScheduleFieldError) as cm:
                S.sweep_lanes_form({"ln_shown": "1", "ln_badfile": bad}, {})
            self.assertEqual(cm.exception.job, "sweep")
            self.assertIn("Broken files", str(cm.exception))

    def test_mutation_writes_only_those_keys(self):
        cfg = {"sweep": {"batch": 4, "lanes": {"x264": 10, "cf_score": 3, "_comment": "mine", "badfile": 1}}}
        m, _w = S.config_mutation({"section": "schedule", "ln_shown": "1", "ln_language": "4", "ln_hdr": "",
                                   "ln_badfile": "0"}, cfg)
        work = copy.deepcopy(cfg)
        m(work)
        self.assertEqual(work["sweep"], {"batch": 4, "lanes": {"x264": 10, "cf_score": 3, "_comment": "mine",
                                                                "language": 4}})
        # the last fix lane off and no other lane: the empty lanes object goes
        m, _w = S.config_mutation({"section": "schedule", "ln_shown": "1", "ln_hdr": "0"},
                                  {"sweep": {"lanes": {"hdr": 2}}})
        work = {"sweep": {"lanes": {"hdr": 2}}}
        m(work)
        self.assertNotIn("lanes", work.get("sweep") or {})

    def test_turning_on(self):
        on = {"service": {"jobs": {"sweep": {"enabled": True}}}}
        f = {"ln_shown": "1", "en_sweep": "on", "ln_language": "3", "ln_hdr": "", "ln_badfile": ""}
        self.assertEqual([k for k, _ in S.schedule_turning_on(f, on)], ["sweep.lanes.language"])
        cfg = dict(on, sweep={"lanes": {"language": 3}})
        self.assertEqual(S.schedule_turning_on(dict(f, ln_language="9"), cfg), [])      # raised: no confirm
        self.assertEqual(S.schedule_turning_on(dict(f, ln_language="1"), cfg), [])      # lowered
        self.assertEqual(S.schedule_turning_on(dict(f, ln_language=""), cfg), [])       # off
        lbl = dict(S.schedule_turning_on(dict(f, en_sweep=None, ln_hdr="2"), {}))
        self.assertIn("takes effect when you turn it on", lbl["sweep.lanes.hdr"])
        self.assertIn("4K HDR fix", lbl["sweep.lanes.hdr"])

    def test_render(self):
        sw = {"lanes": {"language": 7, "hdr": 0}}
        h = S.sweep_pace_cell(sw)
        for L in ("language", "hdr", "badfile"):
            self.assertIn(f"name=ln_{L} ", h)
        self.assertIn("name=ln_language min=0 max=5000 class=pace value='7'", h)
        self.assertIn("name=ln_hdr min=0 max=5000 class=pace value=''", h)
        for w in ("Wrong audio language", "4K HDR fix", "Broken files", "never delete", "href='/search#lanes'"):
            self.assertIn(w, h)
        typed = S.sweep_pace_cell(sw, {"ln_language": "x12", "sw_shown": "1"})
        self.assertIn("name=ln_language min=0 max=5000 class=pace value='x12'", typed)

    def test_words_and_roll_back(self):
        self.assertEqual(S.schedule_saved_words({}, {"sweep": {"lanes": {"badfile": 2}}}),
                         ["Broken files searches: 2 a day"])
        self.assertEqual(S.schedule_changed_job({}, {"sweep": {"lanes": {"badfile": 2}}}), "sweep")
        on = S.writers_turned_on({"sweep": {"lanes": {"hdr": 0}}}, {"sweep": {"lanes": {"hdr": 4, "x264": 3}}})
        self.assertEqual([(k, lbl) for k, lbl, _d in on], [("sweep.lanes.hdr", "Upgrade search: 4K HDR fix (4 a day)")])
        self.assertIn("nothing is deleted", on[0][2])
        self.assertEqual(S.writers_turned_on({"sweep": {"lanes": {"hdr": 4}}}, {"sweep": {"lanes": {"hdr": 9}}}), [])
        self.assertEqual(S.config_key_name("sweep.lanes.language"),
                         "Upgrade search: Wrong audio language searches a day")


class LaneSaves(TC.Base):
    def lanes(self):
        return ((self.file().get("sweep") or {}).get("lanes")) or {}

    def test_page_and_saves(self):
        c = self.file()
        c.setdefault("sweep", {})["lanes"] = {"x264": 10, "cutoff": 1}
        with open(self.svc.config_path, "w") as fh:
            json.dump(c, fh)
        self.svc.cfg = c
        body = self.req("GET", "/settings?tab=schedule&open=sweep", self.ck)[1].decode()
        self.assertIn("name=ln_badfile", body)
        form = self.schedule_form(ln_shown="1", ln_language="3", ln_hdr="", ln_badfile="")
        # off -> 3: the red confirm names the lane and what it does
        page = self.save(form, confirmed=False)[1].decode()
        self.assertIn("class='dlg dlg-bad'", page)
        self.assertIn("Wrong audio language", page)
        self.assertIn("nothing is deleted", page)
        self.assertIn("name=understood", page)
        # confirmed without the tick: refused, nothing written
        _c, _b, h = self.save(form)
        self.assertIn("error=", h.get("Location", ""))
        self.assertEqual(self.lanes(), {"x264": 10, "cutoff": 1})
        # with the tick: saved, the other lanes untouched, and the flash names it
        _c, _b, h = self.save(dict(form, understood="1"))
        loc = h.get("Location", "")
        self.assertIn("open=sweep#job-sweep", loc)
        self.assertIn("Saved: Wrong audio language searches: 3 a day", self.req("GET", loc, self.ck)[1].decode())
        self.assertEqual(self.lanes(), {"x264": 10, "cutoff": 1, "language": 3})
        # lowering, and turning off: ordinary saves, no red confirm
        low = dict(form, ln_language="1")
        page = self.save(low, confirmed=False)[1].decode()
        self.assertNotIn("class='dlg dlg-bad'", page)
        self.assertIn("Upgrade search: Wrong audio language searches a day: 3 → 1", page)
        self.save(low)
        self.assertEqual(self.lanes()["language"], 1)
        self.save(dict(form, ln_language="0"))
        self.assertEqual(self.lanes(), {"x264": 10, "cutoff": 1})
        # a wrong value: refused in the Schedule's own way, the field's row named, nothing written
        _c, _b, h = self.save(dict(form, ln_hdr="6000", understood="1"))
        self.assertIn("error=", h.get("Location", ""))
        self.assertEqual(self.lanes(), {"x264": 10, "cutoff": 1})

    def test_a_roll_back_brings_the_holds_back(self):
        """1.2.10: Undo of a Schedule save that took out a hold for HDR or lossless sound"""
        n = S.sweep_first_libraries(self.file())[0]
        both = {"hold_hdr": {n: True}, "hold_lossless": {n: True}}
        got = lambda: {k: v for k, v in (self.file().get("sweep") or {}).items() if k in both}  # noqa: E731
        form = self.schedule_form(hold_shown="1")
        self.save(dict(form, **{f"hold_hdr_{n}": "on", f"hold_lossless_{n}": "on"}))
        self.assertEqual(got(), both)
        self.clock.advance(seconds=5)
        self.save(form)
        self.assertEqual(got(), {})
        keys = [r["key"] for r in self.svc.config_backup_diff(self.svc.last_config_backup)]
        self.assertEqual(keys, [f"sweep.hold_hdr.{n}", f"sweep.hold_lossless.{n}"])
        self.svc.config_rollback(self.svc.last_config_backup)
        self.assertEqual(got(), both)

    def test_confirm_lists_the_change_in_words(self):
        form = self.schedule_form(ln_shown="1", ln_language="", ln_hdr="", ln_badfile="2")
        page = self.save(form, confirmed=False)[1].decode()
        self.assertIn("Upgrade search: Broken files searches a day: off → 2", page)
        self.assertIn("sweep.lanes.badfile", page)              # the raw key in the Details fold


if __name__ == "__main__":
    unittest.main()
