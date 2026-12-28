"""1.2.9 (M6-1): what the upgrade search costs is said before it is turned on; the space to keep free has a field on
Schedule, and only a new install starts with 50 GB. Offline."""
import datetime, json, os, re, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402

KEY = "root_free_margin_gb"


class Arr:
    """a library whose one root folder has this much free, with no minimum of its own"""
    def __init__(self, gb):
        self.gb = gb

    def get(self, path, **_kw):
        return {"minimumFreeSpaceWhenImporting": 0} if path == "/config/mediamanagement" else \
            [{"path": "/media", "accessible": True, "freeSpace": self.gb * 1e9}]


class TheDefault(unittest.TestCase):
    def waits(self, sw, gb):
        """whether the root folder check of the search holds it, with this sweep config and this much free"""
        with mock.patch.object(T, "root_free_guard", wraps=T.root_free_guard) as g:
            why = T.sweep_guards(mock.Mock(state_dir=None), {"radarr": (Arr(gb), "radarr", "5")},
                                 dict({"max_queue": 1, "indexer_guard": False, "sab_guard": False, "health_guard": False,
                                       "command_guard": False}, **sw))
        self.assertEqual(g.call_count, 1)
        return "root folder" in str(why)

    def test_an_existing_config_keeps_what_it_has(self):
        for sw, floor in (({}, 10), ({KEY: 10}, 10), ({KEY: 25}, 25)):
            self.assertTrue(self.waits(sw, floor - 1), sw)
            self.assertFalse(self.waits(sw, floor + 1), sw)

    def test_a_new_install_starts_with_50(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "config", "instances.json")
            S.seed_config(p, os.path.join(d, "nope"))
            with open(p, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["sweep"][KEY], 50)
            # and a start on a config that is there writes nothing into it
            with open(p, "w", encoding="utf-8") as fh:
                fh.write('{"sweep": {}}')
            S.seed_config(p, os.path.join(d, "nope"))
            with open(p, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), '{"sweep": {}}')


class TheField(unittest.TestCase):
    def form(self, typed, sw):
        f = {"sw_shown": "1", "sw_quiet": "", "sw_batch": "", "sw_pause_min": "", "sw_max_searches_per_day": ""}
        return S.sweep_pace_form(f if typed is None else dict(f, **{"sw_" + KEY: typed}), {"sweep": sw})

    def test_it_saves_only_what_changed(self):
        self.assertEqual(self.form("80", {KEY: 50}), {KEY: 80})
        self.assertEqual(self.form("80", {}), {KEY: 80})
        self.assertEqual(self.form("50", {KEY: 50}), {})
        self.assertEqual(self.form("", {}), {})
        self.assertEqual(self.form("", {KEY: 50}), {KEY: None})
        self.assertEqual(self.form("", {KEY: 0}), {KEY: None})         # a hand-written 0, cleared: the default again
        self.assertEqual(self.form(None, {KEY: 50}), {})               # a form without the field

    def test_not_below_the_default(self):
        for bad in ("9", "0", "-1", "1.5", "x", "50001", "50\n1"):
            with self.assertRaises(ValueError, msg=bad):
                self.form(bad, {KEY: 50})
        for low in (0, 5, 7.5):                                          # one the config file holds comes back as it is
            self.assertEqual(self.form(str(low), {KEY: low}), {})

    def test_the_row(self):
        h = S.sweep_pace_cell({KEY: 50})
        self.assertRegex(h, r"name=sw_root_free_margin_gb min=10 max=50000 class=pace value='50' placeholder='10 \(default\)'")
        self.assertIn("The search waits while a library&#x27;s disk", h.replace("library's", "library&#x27;s"))
        self.assertIn("name=sw_root_free_margin_gb step=any class=pace value='0'", S.sweep_pace_cell({KEY: 0}))
        self.assertIn("Not used now", S.sweep_pace_cell({"root_free_guard": False}))
        self.assertIn("value='77'", S.sweep_pace_cell({KEY: 50}, typed={"sw_" + KEY: "77"}))
        self.assertTrue(S._SCHED_TYPED_RX.match("sw_" + KEY))

    def test_a_change_elsewhere_makes_an_open_form_stale(self):
        self.assertNotEqual(S.schedule_seen({"sweep": {KEY: 10}}), S.schedule_seen({"sweep": {KEY: 50}}))

    def test_the_saved_message(self):
        self.assertEqual(S.schedule_saved_words({"sweep": {KEY: 10}}, {"sweep": {KEY: 50}}),
                         ["Upgrade search: GB kept free 10 → 50"])


class TheCost(C.ServiceBase):
    def notes(self, rows=(), findings=(), mutate=None, **cfg):
        self.cfg["instances"] = {"radarr": dict(self.cfg["instances"]["radarr"], mode="tiered")}
        for k in ("qbit", "transmission", "deluge", "rtorrent"):
            self.cfg.pop(k, None)
        svc = self.service({})
        svc.cfg = dict(svc.cfg, **cfg)
        os.makedirs(os.path.join(svc.state_dir, "history"), exist_ok=True)
        with open(os.path.join(svc.state_dir, "history", f"{self.clock.t:%Y-%m}.jsonl"), "a") as fh:    # only ever added to, as the audit does
            for r in rows:
                fh.write(json.dumps(dict({"at": S.iso(self.clock.t), "instance": "radarr"}, **r)) + "\n")
        with mock.patch.object(svc, "report", lambda k: {"instances": {"radarr": {"findings": list(findings)}}}):
            return " ".join(S.sweep_cost_notes(svc, mutate))

    def test_with_everything_known(self):
        said = self.notes([{"cutoff_unmet": 9, "files": 10, "bytes": 1}, {"cutoff_unmet": 100, "files": 1000, "bytes": 5e12}],
                          [{"check": "recycle-bin", "sev": "warn"}], sweep={"max_searches_per_day": 150, KEY: 50}, qbit={"url": "x"})
        self.assertIn("up to 150 searches a day", said)
        self.assertIn("At the last audit (today) you had 100 files below the wanted quality (about 500\u00a0GB). The sizes are what replacing "
                      "them all would download, by the average size of your files.", said)
        self.assertIn("a torrent still seeds the old file", said)
        self.assertIn("radarr has no Recycle Bin: a replaced file is gone for good.", said)
        self.assertIn("less than 50 GB free", said)

    def test_what_is_not_known_is_left_out(self):
        said = self.notes([{"cutoff_unmet": 100, "files": 1000}], [{"check": "recycle-bin", "sev": "danger"}],
                          sweep={"root_free_guard": False})
        self.assertIn("up to 480 searches a day", said)                    # the pace alone: 5 every 15 minutes
        for w in ("you had", "torrent", "Recycle Bin", "GB free"):
            self.assertNotIn(w, said)

    def test_x264_files_count_apart(self):
        row = {"cutoff_unmet": 100, "files": 1000, "bytes": 5e12, "codec": {"x264": 600, "x265": 400}}
        said = self.notes([row])
        self.assertIn("600 files as x264 (about 3\u00a0TB) and 100 files below the wanted quality (about 500\u00a0GB), "
                      "and a file can be both.", said)
        self.assertIn("At the last audit (today) you had 600 files as x264 (about 3\u00a0TB). The", self.notes([dict(row, cutoff_unmet=0)]))
        said = self.notes([row], sweep={"lanes": {"x264": 0}})                 # a list it doesn't work through
        self.assertNotIn("x264", said)
        self.assertIn("At the last audit (today) you had 100 files below", said)

    def test_the_day_of_the_counts(self):
        """1.2.11 (saved-2): the counts can be two weeks old"""
        row = {"cutoff_unmet": 100, "files": 1000, "bytes": 5e12, "at": S.iso(self.clock.t - datetime.timedelta(days=9))}
        day = S.day_text(self.clock.t - datetime.timedelta(days=9), self.clock.t)
        self.assertRegex(day, r"^[A-Z][a-z]+ \d")
        self.assertIn(f"At the last audit ({day}) you had 100 files below", self.notes([row]))

    def test_a_read_only_library_it_searches_too(self):
        """its size isn't known (no audit), but its missing Recycle Bin is"""
        bin_ = [{"check": "recycle-bin", "sev": "warn"}]
        for prot, want in ((["radarr"], True), ([], False)):
            said = self.notes((), bin_, mutate=lambda c: c["instances"]["radarr"].update(mode="protect"),
                              sweep={"protected_libraries": prot})
            self.assertEqual("radarr has no Recycle Bin" in said, want)

    def test_the_numbers_of_the_same_save_count(self):
        self.assertIn("up to 40 searches", self.notes(mutate=lambda c: c["sweep"].update(max_searches_per_day=40),
                                                      sweep={"max_searches_per_day": 150}))

    def test_the_confirm_says_it(self):
        with open(os.path.join(os.path.dirname(HERE), "service_parts", "20_handler.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertRegex(src, r"any\(k == \"sweep\" for k, _ in writers\):(?s:.{0,500})sweep_cost_notes\(svc, mutate\)")
        h = S.schedule_danger_text([("sweep", "Upgrade search")], ["It sends up to 150 searches a day."])
        self.assertIn("It sends up to 150 searches a day.", re.sub("<[^>]+>", "", h))


if __name__ == "__main__":
    unittest.main()
