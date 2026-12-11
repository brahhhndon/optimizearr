"""features.language_guards: the four English-library guards (Foreign dub, the two Dual audio formats, Not original
language) are on unless a library sets it to false. Off, they aren't built, and a copy already in the arr is scored 0,
not deleted. Run from the tool folder:  python3 -m unittest discover -s tests -v"""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_integration as I  # noqa: E402
import test_adversarial as RV  # noqa: E402

GUARDS = set(T.ADDON_LANGUAGE)


class LanguageGuards(RV.Base):
    def guards_off(self, name="radarr"):
        self.model.inst(name).setdefault("features", {})["language_guards"] = False

    def test_on_by_default(self):
        R = T.Builder(self.model, "radarr").build()
        self.assertTrue(GUARDS <= set(R["cfs"]))
        self.assertTrue(all(R["scores"][n] < 0 for n in GUARDS))

    def test_known_feature(self):
        self.assertIn("language_guards", T.KNOWN_FEATURES)

    def test_off_builds_none_and_scores_them_zero(self):
        self.guards_off()
        R = T.Builder(self.model, "radarr").build()
        self.assertFalse(GUARDS & set(R["cfs"]))
        self.assertEqual({n: R["scores"][n] for n in GUARDS}, {n: 0 for n in GUARDS})
        self.assertIn("Audio description", R["cfs"])              # the other guards stay

    def test_turning_off_zeroes_live_copies_and_deletes_nothing(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        live = T.read_live(self.radarr, "radarr")
        self.assertTrue(GUARDS <= {c["name"] for c in live["cfs"]})
        self.guards_off()
        ops, R = T.plan_instance(self.model, "radarr", "radarr", live)
        self.assertFalse(GUARDS & {c["name"] for c in ops["cf_delete"]}, ops["cf_delete"])
        self.assertFalse(GUARDS & {c["name"] for c in ops["cf_create"] + ops["cf_update"]})
        changes = [ch for p in ops["profile_update"] for ch in p["changes"]]
        for n in GUARDS:
            self.assertTrue(any(ch.startswith(f"{n}: ") and ch.endswith("-> 0") for ch in changes), (n, changes))
        cfs2, prof2, qd2 = T.simulate(self.model, "radarr", "radarr", live, ops, R)
        self.assertEqual(T.invariants(self.model, "radarr", R, cfs2, prof2, live.get("qdefs"), qd2, ops), [])
        for p in prof2:
            if any(fi["score"] for fi in p["formatItems"]):
                self.assertFalse([fi for fi in p["formatItems"] if fi["name"] in GUARDS and fi["score"]], p["name"])

    def test_off_then_apply_verify_passes_and_replans_empty(self):
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path, confirm_deletes=True)
        self.assertEqual(rc, 0, out)
        for n in ("radarr", "sonarr"):
            self.guards_off(n)
        path, _, _ = self.plan()
        rc, out = self.run_cmd(T.cmd_apply, planfile=path)        # no --confirm-deletes: nothing scored is deleted
        self.assertEqual(rc, 0, out)
        for n in ("radarr", "sonarr"):
            mem, app, _ = self.clients[n]
            self.assertTrue(GUARDS <= {c["name"] for c in mem.cfs})              # kept in the arr
            ops, _ = T.plan_instance(self.model, n, app, T.read_live(mem, app))
            self.assertEqual(T.count_ops(ops), 0, T.describe(ops))
        rc, out = self.run_cmd(T.cmd_verify)
        self.assertEqual(rc, 0, out)

    def test_addon_off_adds_no_guards(self):
        cfg = {"app": "radarr", "mode": "addon", "url": "http://x", "api_key_env": "X",
               "features": {"language_guards": False}}
        self.model.c["instances"]["radarr-addon-test"] = cfg
        R = T.Builder(self.model, "radarr-addon-test").build()
        self.assertFalse(GUARDS & set(R["cfs"]))
        self.assertEqual({n: R["scores"][n] for n in GUARDS}, {n: 0 for n in GUARDS})
        cfg["features"] = {}
        R = T.Builder(self.model, "radarr-addon-test").build()
        self.assertTrue(GUARDS <= set(R["cfs"]))


    def test_queue_review_follows_the_switches(self):
        title = "Silo.S01E02.1080p.WEB.H264.Rus.Eng-FLUX"
        self.sonarr.files = []
        self.sonarr.queue = [{"id": 1, "downloadId": "A", "title": title, "seriesId": 3, "size": 2.5e9,
                              "series": {"title": "Silo", "qualityProfileId": 1, "runtime": 50,
                                         "originalLanguage": {"name": "English"}},
                              "episode": {"hasFile": False}}]
        why = lambda: T.queue_review(self.model, "sonarr", self.sonarr, "sonarr")[0]["why"]
        self.assertIn("wrong-language tag", why())
        self.guards_off("sonarr")
        self.model.inst("sonarr").setdefault("features", {})["language_blocks"] = False
        self.assertNotIn("wrong-language tag", why())

    def test_config_must_be_a_bool(self):
        c = _testenv.load_json(I.CONFIG)
        c["instances"]["radarr"].setdefault("features", {})["language_guards"] = "no"
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "instances.json")
            with open(p, "w") as fh:
                json.dump(c, fh)
            with self.assertRaisesRegex(T.Abort, "language_guards must be true or false"):
                T.Model(config_path=p, overlay_path=os.path.join(tmp, "none.json"), need_overlay=False)



class SecretsThreadSafe(unittest.TestCase):
    def test_add_while_redacting(self):
        import threading
        stop = threading.Event()
        errors = []

        def adder():
            i = 0
            while not stop.is_set():
                T.add_secret(f"https://ntfy.example/secret-topic-{i % 300:06d}")
                with T._SECRETS_LOCK:
                    T._KNOWN_SECRETS.discard(f"https://ntfy.example/secret-topic-{(i + 150) % 300:06d}")
                i += 1

        t = threading.Thread(target=adder)
        t.start()
        try:
            for _ in range(2000):
                try:
                    T.redact("nothing secret here")
                except RuntimeError as e:
                    errors.append(e)
                    break
        finally:
            stop.set()
            t.join()
            with T._SECRETS_LOCK:
                T._KNOWN_SECRETS.difference_update([x for x in T._KNOWN_SECRETS if "secret-topic-" in x])
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
