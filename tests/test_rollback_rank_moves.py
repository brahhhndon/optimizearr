"""Changing the setup: the rank-moves copies Apply keeps get Roll back…, Roll back's words and warning, managed →
Read only saved at once (in test_safety_confirms_settings), and the writer switches on Integrations / Rules:
qBittorrent's buttons and removing torrents from the client.
Offline: a real page server on 127.0.0.1. Run: python3 -m unittest discover -s tests -v"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_viewer_rollback as VR  # noqa: E402

COPY = "rank-moves-20261201-010203.json"


def moves_doc(group=None, to=None):
    d = T.new_rank_moves()
    if group:
        d["moves"][group] = {"to": to, "shipped": ["t2"]}
    return json.loads(json.dumps(d))


class MovesRollback(VR.Base):
    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()
        self.bdir = os.path.join(self.svc.state_dir, "config-backups")
        os.makedirs(self.bdir, exist_ok=True)
        with open(self.svc.moves_path, "w") as fh:
            json.dump(moves_doc("0bsidian", "sev"), fh)                 # live: the move the last Apply put in
        with open(os.path.join(self.bdir, COPY), "w") as fh:
            json.dump(moves_doc(), fh)                                   # the copy Apply kept: no moves

    def live(self):
        with open(self.svc.moves_path) as fh:
            return json.load(fh)

    def test_listed_beside_the_config_backups(self):
        page = self.req("GET", "/settings?tab=general", self.html(self.ck))[1].decode()
        self.assertIn("Rank moves copies", page)
        self.assertIn(COPY, page)
        self.assertIn(f"action='{S.MOVES_ROLLBACK_POST}'", page)

    def test_confirm_then_roll_back_keeps_the_live_file_and_journals(self):
        code, body, _ = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck), {"backup": COPY})
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("0bsidian: moved to sev → its shipped rank", page)
        self.assertIn("the nightly config check fails and the upgrade search waits", page)
        self.assertIn("name=confirmed value=1", page)
        self.assertEqual(self.live()["moves"], {"0bsidian": {"to": "sev", "shipped": ["t2"]}})   # nothing yet
        self.clock.advance(seconds=5)
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck), {"backup": COPY, "confirmed": "1"})
        self.assertEqual(code, 303)
        self.assertIn("tab=general&msg=", h["Location"])
        self.assertEqual(self.live()["moves"], {})
        kept = [n for n in os.listdir(self.bdir) if S.MOVES_BACKUP_RX.match(n) and n != COPY]
        self.assertEqual(len(kept), 1)
        with open(os.path.join(self.bdir, kept[0])) as fh:
            self.assertIn("0bsidian", json.load(fh)["moves"])                # the replaced file, kept first
        rows, _ = S.journal_rows(self.svc.state_dir, 50)
        phases = [r["phase"] for r in rows if "Roll the rank moves back to " + COPY in str(r.get("what"))]
        self.assertIn("attempt", phases)
        self.assertIn("ok", phases)
        # its undo: the copy it kept is listed and can be rolled back to
        self.assertIn(kept[0], {r["name"] for r in self.svc.moves_backup_rows()})

    def test_refusals(self):
        for bad in ("../instances.json", "rank-moves-x.json", "instances-20261201-010203.json",
                    "rank-moves-20261201-010204.json"):
            code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck), {"backup": bad, "confirmed": "1"})
            self.assertEqual(code, 303)
            self.assertIn("error=", h["Location"])
        with open(os.path.join(self.bdir, "rank-moves-20261201-010205.json"), "w") as fh:
            fh.write('{"schema": 3}')                       # a schema this version doesn't read
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck),
                              {"backup": "rank-moves-20261201-010205.json", "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        self.svc.stage({"kind": "mode", "instance": "radarr", "mode": "protect"})
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(self.ck), {"backup": COPY, "confirmed": "1"})
        self.assertIn("error=", h["Location"])
        self.assertIn("0bsidian", self.live()["moves"])                    # nothing changed
        page = self.req("GET", "/settings?tab=general", self.html(self.ck))[1].decode()
        self.assertNotIn(f"action='{S.MOVES_ROLLBACK_POST}'", page)           # off while staged

    def test_needs_the_owners_login(self):
        code, _, h = self.req("POST", S.MOVES_ROLLBACK_POST, self.html(), {"backup": COPY, "confirmed": "1"})
        self.assertFalse(code == 303 and "msg=" in str(h.get("Location")), (code, h.get("Location")))
        self.assertIn("0bsidian", self.live()["moves"])


class UndoWords(unittest.TestCase):
    def test_restore_note_points_to_the_roll_back(self):
        t = S.restore_config_note(["instances-20261201-010203.json", COPY])
        self.assertIn("your config still asks for this Apply's changes (rank-moves.json, instances.json)", t)
        self.assertIn("Settings → General → Config backups</a> (instances-20261201-010203.json, " + COPY + ")", t)
        self.assertIn("stage the moves back on Changes", t)
        self.assertIn("the nightly config check fails and the upgrade search waits", t)

    def test_rollback_warning_says_modes_take_effect_at_once(self):
        t = S.rollback_change_html(["sonarr-anime: mode: Read only → managed"], True)
        self.assertIn("sonarr-anime: mode: Read only → managed", t)
        self.assertIn("class=bad", t)
        self.assertIn("until you plan and Apply", t)
        self.assertIn("takes effect at once, Read only → managed too", t)


class WriterSwitches(VR.Base):
    def setUp(self):
        super().setUp()
        self.go()
        self.ck = self.set_password()

    def file(self):
        with open(self.svc.config_path) as fh:
            return json.load(fh)

    def post(self, **f):
        form = dict({"section": "writer_switch"}, **f)
        if f.get("understood") == "1":       # the danger confirm page's own form (its single-use token, 1.1.0)
            form = _testenv.with_ctok(self.req, S.CONFIG_POST, self.html(self.ck), form)
        return self.req("POST", S.CONFIG_POST, self.html(self.ck), form)

    def test_qbit_buttons_on_is_a_danger_confirm_the_service_checks(self):
        page = self.req("GET", "/settings?tab=integrations", self.html(self.ck))[1].decode()
        self.assertIn("Turn qBittorrent buttons on…", page)
        code, body, _ = self.post(switch="qbit_writes.enabled", enabled="on")
        page = body.decode()
        self.assertEqual(code, 200)
        self.assertIn("dlg-bad", page)
        self.assertIn("name=understood", page)
        self.assertIn("Remove with files", page)
        code, _, h = self.post(switch="qbit_writes.enabled", enabled="on", confirmed="1")
        self.assertIn("error=", h["Location"])                               # no tick: refused
        self.assertIsNot((self.file().get("qbit_writes") or {}).get("enabled"), True)
        code, _, h = self.post(switch="qbit_writes.enabled", enabled="on", confirmed="1", understood="1")
        self.assertIn("msg=", h["Location"])
        self.assertIs(self.file()["qbit_writes"]["enabled"], True)
        page = self.req("GET", "/settings?tab=integrations", self.html(self.ck))[1].decode()
        self.assertIn("qBittorrent&#x27;s buttons</b> are on", page)
        # off is one plain save: no tick box
        code, body, _ = self.post(switch="qbit_writes.enabled", enabled="off")
        self.assertNotIn("name=understood", body.decode())
        self.post(switch="qbit_writes.enabled", enabled="off", confirmed="1")
        self.assertIs(self.file()["qbit_writes"]["enabled"], False)

    def test_qbit_confirm_names_jobs_that_start_writing(self):
        cfg = {"service": {"jobs": {"qbit-tag": {"enabled": True, "apply": True}}}}
        t = S.writer_switch_confirm_text("qbit_writes.enabled", "on", cfg)
        self.assertIn(S.job_label("qbit-tag")[0], t)
        self.assertNotIn("start writing", S.writer_switch_confirm_text("qbit_writes.enabled", "on", {}))

    def test_remove_from_client_on_is_a_danger_confirm_off_is_plain(self):
        self.svc.save_config(lambda c: c.setdefault("queue_clean", {}).update(remove_from_client=False), "test")
        page = self.req("GET", "/settings?tab=rules", self.html(self.ck))[1].decode()
        self.assertIn("Turn removing from the client on…", page)
        code, body, _ = self.post(switch="queue_clean.remove_from_client", enabled="on")
        page = body.decode()
        self.assertIn("dlg-bad", page)
        self.assertIn("deletes its downloaded files", page)
        self.assertIn("Usenet data is never deleted", page)
        self.assertIn("name=understood", page)
        code, _, h = self.post(switch="queue_clean.remove_from_client", enabled="on", confirmed="1")
        self.assertIn("error=", h["Location"])
        self.assertIs(self.file()["queue_clean"]["remove_from_client"], False)
        code, _, h = self.post(switch="queue_clean.remove_from_client", enabled="on", confirmed="1", understood="1")
        self.assertIn("tab=rules", h["Location"])
        self.assertIs(self.file()["queue_clean"]["remove_from_client"], True)
        code, body, _ = self.post(switch="queue_clean.remove_from_client", enabled="off")
        self.assertNotIn("name=understood", body.decode())
        self.post(switch="queue_clean.remove_from_client", enabled="off", confirmed="1")
        self.assertIs(self.file()["queue_clean"]["remove_from_client"], False)

    def test_blocklisting_slow_torrents_is_on_and_only_on_again_is_a_danger_confirm(self):
        """1.1.9 (backlog 86)"""
        key = "queue_clean.slow_blocklist"
        value = lambda: self.file().get("queue_clean", {}).get("slow_blocklist")         # noqa: E731
        self.assertIn(("queue_clean", "slow_blocklist"), S.WRITER_SWITCH_DEFAULT_ON)
        code, body, _ = self.post(switch=key, enabled="off")
        self.assertIn("no new search starts", body.decode())
        self.assertNotIn("name=understood", body.decode())
        self.post(switch=key, enabled="off", confirmed="1")
        self.assertIs(value(), False)
        self.assertIn("Turn blocklist and search on…", self.req("GET", "/settings?tab=rules", self.html(self.ck))[1].decode())
        code, body, _ = self.post(switch=key, enabled="on")
        page = body.decode()
        for x in ("dlg-bad", "name=understood", "blocklists that release and searches for another", "never blocklisted",
                  "Nothing happens until both"):
            self.assertIn(x, page)
        self.post(switch=key, enabled="on", confirmed="1")
        self.assertIs(value(), False)
        self.post(switch=key, enabled="on", confirmed="1", understood="1")
        self.assertIs(value(), True)
        live = {"queue_clean": {"categories": {"slow": True}}, "service": {"jobs": {"queue-clean": {"enabled": True,
                                                                                                  "apply": True}}}}
        self.assertIn("starts at its next run", S.writer_switch_confirm_text(key, "on", live))
        on = S.writers_turned_on({"queue_clean": {"slow_blocklist": False}}, {"queue_clean": {}})
        self.assertIn(key, [k for k, *_ in on])
        self.assertIn("slow_blocklist", T.IMPORT_NEVER)

    def test_the_card_save_never_sets_it(self):
        self.svc.save_config(lambda c: c.setdefault("queue_clean", {}).update(remove_from_client=False), "test")
        mut, _ = S.integration_mutation({"block": "queue_clean", "strikes": "4", "remove_from_client": "on"},
                                        self.svc.cfg)
        c = json.loads(json.dumps(self.svc.cfg))
        mut(c)
        self.assertIs(c["queue_clean"]["remove_from_client"], False)

    def test_roll_back_counts_unset_as_on(self):
        on = S.writers_turned_on({"queue_clean": {"remove_from_client": False}}, {"queue_clean": {}})
        self.assertIn("queue_clean.remove_from_client", [k for k, *_ in on])
        self.assertEqual(S.writers_turned_on({}, {"queue_clean": {"remove_from_client": True}}), [])

    def test_never_imported(self):
        self.assertIn("remove_from_client", T.IMPORT_NEVER)

    def test_every_page_says_one_place_for_the_qbit_buttons(self):
        src = _testenv.service_source()
        self.assertNotIn("turned on in the config file", src)
        self.assertNotIn("qbit_writes.enabled in the config", src)
        self.assertIn("Settings → Integrations → qBittorrent (Turn qBittorrent buttons on…)", S.QBIT_SWITCH_WHERE)


if __name__ == "__main__":
    unittest.main()
