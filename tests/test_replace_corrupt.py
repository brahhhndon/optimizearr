"""Replace corrupt file… (integrity-scan's failing file: delete it through the arr, then search) and quarantine moves
carrying subtitle sidecars. Fake arrs, a temp state folder, no network."""
import io, json, os, shutil, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402


class FakeModel:
    def __init__(self, c, state_dir):
        self.c, self.state_dir = c, state_dir

    def inst(self, n):
        return self.c["instances"].get(n)


def fake_client(app, recs):
    c = T.Client("http://arr/api/v3", "k", app, "lib", False, retry_waits=[])
    c.sent = []
    c._send = lambda m, p, d: c.sent.append((m, p, json.loads(d) if d else None)) or \
        (json.loads(json.dumps(recs.get(p))) if m == "GET" else {})
    return c


def args(**kw):
    a = dict(do="replace-corrupt", instance="rad", item=12, season=None, title="CleanTree", file=7, after=None,
             understood=True, preview=False, blocklist=False, guid=None, indexer=None, release=None, queue=None)
    a.update(kw)
    return type("A", (), a)()


class ReplaceCorrupt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.media = os.path.join(self.tmp, "media")
        os.makedirs(os.path.join(self.media, "movies", "CleanTree (2020)"))
        self.lp = os.path.join(self.media, "movies", "CleanTree (2020)", "CleanTree.mkv")
        with open(self.lp, "wb") as fh:
            fh.write(b"x" * 1000)
        self.state = os.path.join(self.tmp, "state")
        self.c = {"instances": {"rad": {"app": "radarr", "mode": "tiered"}, "kr": {"app": "radarr", "mode": "protect"}},
                  "storage": {"path_map": {"/data": self.media}},
                  "integrity_scan": {"replace_corrupt": True}}
        self.model = FakeModel(self.c, self.state)
        self.kr = fake_client("radarr", {"/movie": []})
        self.finding()
        self.recs = {"/moviefile/7": {"id": 7, "movieId": 12, "path": "/data/movies/CleanTree (2020)/CleanTree.mkv",
                                      "relativePath": "CleanTree.mkv", "size": 1000},
                     "/movie/12": {"id": 12, "title": "CleanTree", "path": "/data/movies/CleanTree (2020)"},
                     "/config/mediamanagement": {"recycleBin": "/data/.recycle", "recycleBinCleanupDays": 7}}

    def finding(self, kind="decode_errors", path=None, inst="rad"):
        lp = path or self.lp
        st = os.stat(lp) if os.path.exists(lp) else None
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "integrity-scan.json"), "w") as fh:
            json.dump({"failures": [{"instance": inst, "item": 12, "file": 7, "app": "radarr", "kind": kind,
                                     "error": "Invalid NAL unit size", "path": lp}]}, fh)
        with open(os.path.join(self.state, T.INTEGRITY_CACHE), "w") as fh:
            json.dump({lp: {"ok": False, "kind": kind, "key": f"{st.st_size}:{int(st.st_mtime)}" if st else "0:0"}},
                      fh)

    def run_act(self, cli, **kw):
        out = io.StringIO()
        with mock.patch.object(T, "connect", lambda model, only=None, **k: {
                "rad": (cli, "radarr", "5.0"), **({"kr": (self.kr, "radarr", "5.0")} if self.kr else {})}), \
                mock.patch.object(sys, "stdout", out):
            T.cmd_act(self.model, args(**kw))
        return json.loads(out.getvalue().strip().splitlines()[-1])

    def writes(self, c):
        return [x for x in c.sent if x[0] != "GET"]

    def journal(self):
        d = os.path.join(self.state, "journals")
        rows = []
        for f in os.listdir(d):
            with open(os.path.join(d, f)) as fh:
                rows += [json.loads(x) for x in fh]
        return rows

    def test_deletes_then_searches_and_journals_both_steps(self):
        c = fake_client("radarr", self.recs)
        res = self.run_act(c)
        self.assertTrue(res["ok"], res)
        self.assertEqual(self.writes(c), [("DELETE", "/moviefile/7", None),
                                          ("POST", "/command", {"name": "MoviesSearch", "movieIds": [12]})])
        what = [r.get("what") for r in self.journal()]
        self.assertTrue(any("step 1 of 2 (delete the file)" in str(w) for w in what), what)
        self.assertTrue(any("step 2 of 2 (search)" in str(w) for w in what), what)
        phases = [(r.get("method"), r.get("phase")) for r in self.journal()]
        self.assertIn(("DELETE", "attempt"), phases)
        self.assertIn(("POST", "attempt"), phases)
        self.assertIn("Recycle Bin keeps it", res["message"])

    def test_preview_reads_only(self):
        c = fake_client("radarr", self.recs)
        res = self.run_act(c, preview=True, understood=False)
        self.assertEqual(self.writes(c), [])
        pv = res["preview"]
        self.assertEqual((pv["file"], pv["kind"], pv["cap"], pv["recycle"]),
                         ("CleanTree.mkv", "decode_errors", 1, "/data/.recycle"))

    def refused(self, why, **kw):
        c = fake_client("radarr", self.recs)
        with self.assertRaises(T.Abort) as cm:
            self.run_act(c, **kw)
        self.assertIn(why, str(cm.exception))
        self.assertEqual(self.writes(c), [])

    def test_refusals(self):
        self.refused("tick", understood=False)                                   # the danger confirm's box
        self.refused("protected", instance="kr")
        self.refused("not one the last integrity scan", file=8)                  # not the finding
        self.c["integrity_scan"]["replace_corrupt"] = False
        self.refused("is off")
        self.c["integrity_scan"]["replace_corrupt"] = True
        self.finding(kind="timeout")                                             # "couldn't check" is no finding
        self.refused("not one the last integrity scan")
        self.finding()
        with open(self.lp, "ab") as fh:                                          # changed since the probe
            fh.write(b"more")
        self.refused("changed since the integrity scan")

    def test_it_waits_for_another_delete(self):
        """1.2.6 (S3-6): one lock for every button that deletes a title's file"""
        real, app = T._run_lock, self.c["instances"]["rad"]["app"]
        with real(T.state_path(self.model, "delete-file.lock")) as held, \
                mock.patch.object(T, "_run_lock", lambda p, wait=0: real(p)):
            self.assertTrue(held)
            self.refused("another file is being deleted right now")
            self.assertTrue(self.run_act(fake_client(app, self.recs), preview=True, understood=False)["ok"])     # only a look
        self.assertTrue(self.run_act(fake_client(app, self.recs))["ok"])

    def test_a_file_another_library_lists_or_may_list_is_not_replaced(self):
        self.kr = fake_client("radarr", {"/movie": [{"id": 3, "title": "CleanTree", "path": "/data/movies/CleanTree (2020)",
                                                     "movieFile": dict(self.recs["/moviefile/7"], id=30)}]})
        self.refused("kr lists this same file")
        self.kr = None
        self.refused("kr couldn't be read")

    def test_usenet_file_is_never_replaced(self):
        d = os.path.join(self.media, "usenet", "complete")
        os.makedirs(d)
        lp = os.path.join(d, "CleanTree.mkv")
        with open(lp, "wb") as fh:
            fh.write(b"y" * 10)
        self.finding(path=lp)
        self.recs["/moviefile/7"]["path"] = "/data/usenet/complete/CleanTree.mkv"
        self.refused("Usenet")

    def test_arr_file_must_be_the_probed_one(self):
        self.recs["/moviefile/7"]["path"] = "/data/movies/Other/Other.mkv"
        self.refused("not the one the integrity scan probed")
        self.recs["/moviefile/7"] = {"id": 7, "movieId": 99, "path": "/data/movies/CleanTree (2020)/CleanTree.mkv"}
        self.refused("not this title's")

    def test_gate_allows_the_one_delete_then_the_one_search(self):
        c = fake_client("radarr", self.recs)
        c.safe_actions = True
        with self.assertRaises(T.Abort):
            c.delete("/moviefile/7")                                             # nothing set: refused
        c.replace_corrupt = {"delete": "/moviefile/7", "search": {"name": "MoviesSearch", "movieIds": [12]},
                             "step": 0}
        for bad in ("/moviefile/8", "/movie/12?deleteFiles=true", "/episodefile/7"):
            with self.assertRaises(T.Abort):
                c.delete(bad)
        c.delete("/moviefile/7")
        with self.assertRaises(T.Abort):
            c.delete("/moviefile/7")                                             # once only
        self.assertEqual([x[:2] for x in self.writes(c)], [("DELETE", "/moviefile/7")])


class ReplacePage(unittest.TestCase):
    def test_args_confirm_and_danger(self):
        self.assertIn("replace-corrupt", T.DANGER_ACTIONS)
        self.assertIn("replace-corrupt", S.CONFIRM_ACTS)
        self.assertEqual(S.danger_check("replace-corrupt"), T.REPLACE_CORRUPT_UNDERSTOOD)
        svc = S.Service.__new__(S.Service)
        svc.cfg = {"instances": {"rad": {"app": "radarr", "mode": "tiered"}, "kr": {"app": "radarr", "mode": "protect"}}}
        a, _ = svc.act_args({"do": "replace-corrupt", "instance": "rad", "item": "12", "file": "7", "title": "X"})
        self.assertEqual(a[:4], ["act", "--do=replace-corrupt", "--instance=rad", "--item=12"])
        self.assertIn("--file=7", a)
        with self.assertRaises(ValueError):
            svc.act_args({"do": "replace-corrupt", "instance": "kr", "item": "12", "file": "7"})
        with self.assertRaises(ValueError):
            svc.act_args({"do": "replace-corrupt", "instance": "rad", "item": "12"})

    def test_confirm_text_says_what_goes(self):
        t = S.confirm_flat(S.replace_corrupt_confirm_text({"title": "CleanTree", "instance": "rad"},
                                           {"file": "CleanTree.mkv", "kind": "decode_errors", "recycle": "",
                                            "size": 2e9, "error": "<b>bad</b>"}))
        self.assertIn("gone for good", t)
        self.assertIn("<b>Undo:</b> none", t)
        self.assertIn("&lt;b&gt;bad", t)                                          # escaped
        t = S.confirm_flat(S.replace_corrupt_confirm_text({"title": "CleanTree", "instance": "rad"},
                                           {"file": "x.mkv", "recycle": "/r", "search": "season", "season": 2}))
        self.assertIn("Recycle Bin", t)
        self.assertIn("season 2", t)

    def test_row_button_only_when_on(self):
        base = {"instance": "rad", "item": "12", "title": "X"}
        cfg = {"instances": {"rad": {"app": "radarr", "mode": "tiered"}}}
        self.assertIsNone(S.replace_corrupt_act(cfg, "rad", base, {"file": 7}))
        cfg["integrity_scan"] = {"replace_corrupt": True}
        self.assertEqual(S.replace_corrupt_act(cfg, "rad", base, {"file": 7})["do"], "replace-corrupt")
        cfg["instances"]["rad"]["mode"] = "protect"
        self.assertIsNone(S.replace_corrupt_act(cfg, "rad", base, {"file": 7}))

    def test_config_key(self):
        self.assertEqual(T.integrity_conf_errors({"integrity_scan": {"replace_corrupt": True}}), [])
        self.assertTrue(T.integrity_conf_errors({"integrity_scan": {"replace_corrupt": "yes"}}))


if __name__ == "__main__":
    unittest.main()
