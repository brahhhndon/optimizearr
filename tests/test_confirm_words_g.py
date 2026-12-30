"""Round 18, package G: Settings, switches and plan confirms say what happens, what stays and the undo in plain words.
Offline. Run: python3 -m unittest discover -s tests -v"""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401
import service as S  # noqa: E402

PLAN = {"libraries": [{"instance": "radarr", "changes": 2}]}
CFG = {"instances": {"radarr": {"mode": "tiered"}}}
STATE = {"order": [{"instance": "radarr", "title": "Heat"}], "pilot_ok": ["radarr"], "pending_format": {}}
JOBS = [("sweep", "Upgrade search"), ("queue-clean", "Queue cleaning")]


def texts():
    on = [("sweep", "Upgrade search", S.SCHEDULE_WRITER_DOES["sweep"])]
    out = {}
    for sw in ("qbit_writes.enabled", "transmission.writes", "deluge.writes", "rtorrent.writes",
               "queue_clean.remove_from_client"):
        for want in ("on", "off"):
            out[f"switch {sw} {want}"] = S.writer_switch_confirm_text(sw, want, {})
    for want in ("on", "off"):
        out[f"quarantine {want}"] = S.quarantine_confirm_text(want, {"roots": ["/m"], "max_per_confirm": 25})
        out[f"ls {want}"] = S.ls_delete_confirm_text(want)
    out["schedule"] = S.schedule_danger_text(JOBS)
    out["rollback"] = S.rollback_confirm("instances-x.json", 2, ["a: b"], True)
    out["moves"] = S.moves_rollback_confirm("rank-moves-x.json", ["g: 1 → 2"])
    out["lists"] = S.lists_rollback_confirm("overlay-x.json", [{"title": "Heat", "year": 1995, "instance": "radarr", "now": "Keep",
                                                                "then": None}], 1, ["radarr: Alien left"])
    out["rollback danger"] = S.rollback_danger_text("instances-x.json", 2, on, ["a: b"], False)
    for act in ("token-create", "token-rotate", "token-remove", "password-set", "password-remove"):
        out["viewer " + act] = S.viewer_confirm(act, {})[0]
    out["mute"] = S.mute_confirm("job failed: audit", "7")
    out["host guards"] = S.host_guards_confirm_text(["cache"], "the safety checks")
    for k, m in (("rename-format", {}), ("rename-pilot", {"i": 0, "files": []}), ("rename-batch", {"limit": 25})):
        out["naming " + k] = S.naming_confirm_text(k, STATE, m)
    out["apply"] = S.apply_confirm_text({"plan": ""}, PLAN, CFG)
    out["wizard"] = S.wizard_confirm_body({}, {})
    out["discard"] = S.discard_confirm_text(["a change"])
    return out


def outside_detail(html):
    """the text a newcomer reads: no <small>, <code> or Details fold"""
    html = re.sub(r"<details.*?</details>", "", html, flags=re.S)
    return re.sub(r"<(small|code)>.*?</\1>", "", html, flags=re.S)


class PlanConfirmWords(unittest.TestCase):
    def test_each_says_what_happens_and_the_undo(self):
        for name, h in texts().items():
            with self.subTest(name):
                self.assertIn("<b>Undo:</b>", h)
                if "viewer token-remove" in name or "password-remove" in name or "webhook" in name:
                    continue
                self.assertTrue("<b>What happens:</b>" in h or name.startswith(("naming", "wizard", "apply")), name)

    def test_no_jargon_in_the_main_text(self):
        for name, h in texts().items():
            body = outside_detail(h)
            for w in ("get 401", "get 404", "atomic", "model check"):
                self.assertNotIn(w, body, name)
            self.assertIsNone(re.search(r"\b(?:sweep|service|leaving_soon|queue_clean|qbit_writes)\.[a-z_.]+", body),
                              name)

    def test_queue_cleaning_switch_heading_and_button_agree(self):
        self.assertIn("Keep removed torrents in the client?",
                      S.writer_switch_confirm_text("queue_clean.remove_from_client", "off", {}))
        self.assertEqual(S.writer_switch_off_label("queue_clean.remove_from_client"), "Keep them in the client")
        self.assertEqual(S.writer_switch_off_label("deluge.writes"), "Turn Deluge's buttons off")

    def test_the_batch_names_what_can_go_wrong_and_the_tick_the_missing_undo(self):
        h = S.naming_confirm_text("rename-batch", STATE, {"limit": 25})
        self.assertIn("What can go wrong", h)
        self.assertIn("<summary>Details</summary>", h)
        self.assertIn("no undo button", S.BATCH_UNDERSTOOD)

    def test_the_schedule_names_what_stays(self):
        h = S.schedule_danger_text(JOBS)
        self.assertIn("Read only libraries are not searched", h)
        self.assertIn("Everything not listed stays as it is", h)


if __name__ == "__main__":
    unittest.main()
