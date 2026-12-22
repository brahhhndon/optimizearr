"""1.1.2 batch G, item 1: the upgrade search has one state. A held search names every reason in one card (the block
first, then the safety checks it also waits on) and never says "It goes on by itself"; a stale config check says
which part changed (an update or rebuild is never "your settings changed"); the service holds the search instead of
starting it while the check is stale; a stall of more than a day leads with its age. Offline, made-up names.
Run: python3 -m unittest tests.test_r112_g_sweep_state"""
import datetime, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_container as C  # noqa: E402
import test_integration as I  # noqa: E402

REFUSED = "STOP: verify passed for a different tool/data/config. Run plan/apply/verify first."
PARITY = {"guard": "parity", "state": "wait", "detail": "parity check is running"}


def rd(path, raw=False):
    with open(path, encoding="utf-8") as fh:
        return fh.read() if raw or not path.endswith(".json") else json.load(fh)


def st(**kw):
    base = {"jobs": {"verify": {"enabled": True, "rc": 0, "run_now": True}}, "to_fix": {}, "pending_changes": 0,
            "problems": [], "fleet": None, "sweep": {}, "strip": {}, "now": "2026-12-21T00:10:00"}
    base.update(kw)
    return base


def held(**kw):
    return st(sweep={"enabled": True, "state": "error", "reason": REFUSED, "blocked": REFUSED}, guards=[PARITY],
              verify_stale=["tool"], **kw)


class OneState(unittest.TestCase):
    def test_blocked_and_parity_is_one_card_with_both_reasons(self):
        page = S.render(held())
        self.assertIn("Held until the config check passes", page)
        self.assertIn("It is also waiting on: parity check is running.", page)
        self.assertNotIn("goes on by itself", page)
        self.assertEqual(page.count("id=swnow"), 1)
        self.assertIn("Optimizearr was updated or rebuilt", page)
        self.assertNotIn("your settings changed", page.lower().replace("your settings changed at", ""))

    def test_waiting_only_on_a_guard_still_goes_on_by_itself(self):
        page = S.render(st(sweep={"enabled": True, "state": "waiting", "reason": "parity: parity check is running",
                                  "waiting_on": "parity"}, guards=[PARITY]))
        self.assertIn("It goes on by itself", page)

    def test_tile_banner_tasks_and_search_agree(self):
        s = held()
        sn = S.sweep_now(s)
        self.assertEqual(sn["word"], "held")
        self.assertEqual(sn["reasons"][0][:40], "Held until the config check passes: Opti")
        self.assertIn("parity check is running", sn["reasons"][1])
        task = S.render_sweep_task(s)
        self.assertIn("It is also waiting on: parity check is running.", task)
        self.assertIn("Check config now", task)
        block = S.render_sweep_block(s)
        self.assertIn("It is also waiting on: parity check is running.", block)
        self.assertIn("Check config again", block)
        self.assertIn("action='/jobs/run'", block)               # the read-only Run now in place, not a link away
        self.assertNotIn("nothing is wrong", block)

    def test_stall_leads_with_its_age_and_turns_amber(self):
        s = held(recent_searches=[{"at": "2026-12-17T17:22:00", "title": "x", "instance": "radarr",
                                   "result": "searched"}])
        sn = S.sweep_now(s)
        self.assertTrue(sn["stalled"])
        self.assertTrue(sn["lead"].startswith("No upgrade searches for 4 days. Held until"))
        tiles = "".join(S.status_tiles(s))
        self.assertIn("no search for 4 days", tiles)
        self.assertIn("No upgrade searches for 4 days", S.render(s))
        # a search a few hours ago is no stall
        s2 = held(recent_searches=[{"at": "2026-12-20T22:00:00", "title": "x", "instance": "radarr",
                                    "result": "searched"}])
        self.assertFalse(S.sweep_now(s2)["stalled"])

    def test_part_words(self):
        self.assertEqual(S.verify_changed_words(("tool",)),
                         "Optimizearr was updated or rebuilt since the config check passed")
        self.assertEqual(S.verify_changed_words(("data",)), "The rank data changed since the config check passed")
        self.assertEqual(S.verify_changed_words(("data", "moves")),
                         "Your rank moves changed since the config check passed")
        self.assertEqual(S.verify_changed_words(("config",), "2026-12-20T21:40:00"),
                         "Your settings changed at 21:40 since the config check passed")
        self.assertEqual(S.verify_changed_parts({"tool": "a", "data": "b"}, {"tool": "c", "data": "b"}), ("tool",))
        self.assertEqual(S.verify_changed_parts(None, {"tool": "c"}), ("unknown",))

    def test_an_update_with_new_rank_data_is_never_settings_changed(self):
        # an update usually ships tiers.json too: the tool and the data parts both differ
        jobs = {"verify": {"enabled": True, "rc": 0, "run_now": True, "config_changed": ["tool", "data"]}}
        s = st(verify_stale=["tool", "data"], jobs=jobs, strip={"verify_age_h": 2})
        tiles = S.status_tiles(s)
        self.assertIn("Optimizearr updated since it passed", tiles)
        self.assertNotIn("settings changed since it passed", tiles)
        self.assertIn("Optimizearr was updated or rebuilt since", S.verify_changed_html("verify", jobs["verify"]))


class StaleParts(C.ServiceBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service({"sweep": {"enabled": True}, "drift": {"enabled": False},
                                 "audit": {"enabled": False}, "groups-report": {"enabled": False},
                                 "verify": {"at": "03:30"}})
        os.makedirs(self.svc.state_dir, exist_ok=True)
        self.vpath = os.path.join(self.svc.state_dir, "verified.json")
        m = self.svc.load_model()
        self.parts = T.desired_hash_parts(m)
        I.wjson(self.vpath, {"at": "2026-12-04T11:00:00", "desired_hash": T.desired_hash(m), "instances": [],
                             "parts": self.parts})

    def test_settings_part(self):
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        c.setdefault("service", {})["allowed_hosts"] = ["tower.local"]
        I.wjson(self.svc.config_path, c)
        self.assertEqual(self.svc.verify_stale(), ("config",))
        self.assertTrue(self.svc.verify_stale_at(("config",)))

    def test_tool_part_from_the_stamp(self):
        # a stamp from another build: only the tool part differs
        ver = rd(self.vpath)
        ver["desired_hash"] = "0" * 64
        ver["parts"] = dict(self.parts, tool="1" * 64)
        I.wjson(self.vpath, ver)
        self.assertEqual(self.svc.verify_stale(), ("tool",))
        self.assertIsNone(self.svc.verify_stale_at(("tool",)))
        self.assertEqual(self.svc.status()["verify_stale"], ["tool"])

    def test_old_stamp_without_parts(self):
        I.wjson(self.vpath, {"at": "2026-12-04T11:00:00", "desired_hash": "0" * 64})
        self.assertEqual(self.svc.verify_stale(), ("unknown",))

    def test_no_spawn_while_stale_and_a_rebuild_queues_the_check(self):
        ver = rd(self.vpath)
        ver["desired_hash"] = "0" * 64
        ver["parts"] = dict(self.parts, tool="1" * 64)
        I.wjson(self.vpath, ver)
        self.clock.t = datetime.datetime(2026, 12, 4, 12, 0)
        self.svc.tick()
        self.assertEqual(self.runner.spawned, [])                 # never started only to stop on the stale check
        sw = self.svc.status()["sweep"]
        self.assertEqual(sw["state"], "error")
        self.assertTrue(S.SWEEP_CONFIG_CHANGED_RX.match(sw["blocked"]))
        self.assertIn("verify", self.svc.recheck_due)             # an update: the check runs again by itself
        self.clock.advance(minutes=2)
        self.svc.tick()
        self.assertIn("verify", self.runner.calls)

    def test_settings_change_does_not_queue_a_check(self):
        with open(self.svc.config_path) as fh:
            c = json.load(fh)
        c.setdefault("service", {})["allowed_hosts"] = ["tower.local"]
        I.wjson(self.svc.config_path, c)
        self.clock.t = datetime.datetime(2026, 12, 4, 12, 0)
        self.svc.tick()
        self.assertEqual(self.runner.spawned, [])
        self.assertNotIn("verify", self.svc.recheck_due)

    def test_current_check_spawns(self):
        self.clock.t = datetime.datetime(2026, 12, 4, 12, 0)
        self.svc.tick()
        self.assertEqual(len(self.runner.spawned), 1)


class ArrtoolRefusesEarly(unittest.TestCase):
    def test_hash_check_sits_above_the_target_build(self):
        src = rd(os.path.join(os.path.dirname(HERE), "arrtool_parts", "sweep.py"))
        body = src[src.index("def _cmd_sweep("):]
        early = body.index("ver0 = load_json(")
        self.assertLess(early, body.index("plan = sweep_plan("))
        self.assertIn("desired_hash_parts", rd(os.path.join(os.path.dirname(HERE), "arrtool_parts", "commands.py"),
                                                raw=True))


if __name__ == "__main__":
    unittest.main()
