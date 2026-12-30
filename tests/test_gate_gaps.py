"""Safety lines that a mutation run showed no test would notice if they were removed: the Empty expired boundary, the
Plex write paths, the same-file check before an unlink, the Usenet check on Remove with files, the caps on qBittorrent
skip-files, quarantine moves and the indexer fix, the redaction of media-server and qBittorrent credentials, apply's
journal end to end and execute's own protected-library refusal. Also the page command's output redaction, connect's
version gate, the in-memory arr behaving like the real apps, and the shared test setup (tests/_testenv.py).
Offline. Run: python3 -m unittest discover -s tests -v"""
import contextlib, datetime, errno, glob, io, json, os, re, shutil, sys, tempfile, threading, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_apps_buttons as AB  # noqa: E402
import test_integration as I  # noqa: E402
import test_qbit_writes as QW  # noqa: E402
import test_safe_commands as SC  # noqa: E402


def own_tests_only(cls):
    """run only this class's own tests (its base class's tests run in their own module)"""
    for b in cls.__mro__[1:]:
        for name in dir(b):
            if name.startswith("test") and name not in cls.__dict__:
                setattr(cls, name, None)
    return cls


# ---------------------------------------------------------------------------------------------- the shared setup
class TestEnv(unittest.TestCase):
    def test_every_test_module_imports_the_shared_setup(self):
        missing = []
        for f in sorted(glob.glob(os.path.join(HERE, "test_*.py"))):
            with open(f) as fh:
                if not re.search(r"^import _testenv\b", fh.read(), re.M):
                    missing.append(os.path.basename(f))
        self.assertEqual(missing, [])

    def test_known_secrets_and_environment_are_put_back(self):
        before = set(T._KNOWN_SECRETS)

        class Inner(unittest.TestCase):
            def runTest(self):
                T.add_secret("leftover-secret-from-one-test")
                os.environ["OPTIMIZEARR_TESTENV_PROBE"] = "1"
        Inner().run(unittest.TestResult())
        self.assertEqual(set(T._KNOWN_SECRETS), before)
        self.assertNotIn("OPTIMIZEARR_TESTENV_PROBE", os.environ)
        self.assertIn("leftover-secret-from-one-test", T.redact("x leftover-secret-from-one-test"))

    def test_page_hooks_are_put_back(self):
        keep = S.THEME_FN

        class Inner(unittest.TestCase):
            def runTest(self):
                S.THEME_FN = lambda: "light"
        Inner().run(unittest.TestResult())
        self.assertIs(S.THEME_FN, keep)

    def test_a_late_failed_write_never_reaches_the_next_test(self):
        """1.1.3 (U8-01, U8-02): a page thread of an earlier test logged after its folder was deleted; the row it left
        in the process's list failed later tests (the publish run of 2026-12-22)"""
        gone = tempfile.mkdtemp()
        log = S.RotatingLog(os.path.join(gone, "logs", "service.log"))
        shutil.rmtree(gone)
        seen, start, done = [], threading.Event(), threading.Event()

        def late():
            start.wait(10)
            log.write("slow page\n")
            done.set()
        t = threading.Thread(target=late, daemon=True)
        t.start()

        class Leaves(unittest.TestCase):
            def runTest(self):
                S.note_write("/config/state/x.json", OSError(28, "No space left on device"))
                seen.append(len(S.STATE_WRITE_ERRORS))

        class Next(unittest.TestCase):
            def runTest(self):
                seen.append(len(S.STATE_WRITE_ERRORS))
                start.set()                                   # the late write lands in the middle of this test
                done.wait(10)
                seen.append(len(S.STATE_WRITE_ERRORS))
        Leaves().run(unittest.TestResult())
        Next().run(unittest.TestResult())
        t.join(10)
        self.assertEqual(seen, [1, 0, 0])
        with tempfile.TemporaryDirectory() as d:              # a real failure (the folder is there) still counts
            S.RotatingLog(os.path.join(d, "a.log")).write("x")
            os.mkdir(os.path.join(d, "b.log"))
            S.RotatingLog(os.path.join(d, "b.log")).write("x")
            self.assertEqual(list(S.STATE_WRITE_ERRORS), [os.path.join(d, "b.log")])

    def test_offline_client_fails_at_once_instead_of_retrying(self):
        cli = _testenv.offline_client("http://127.0.0.1:9/api/v3", "k", "radarr", "radarr", False)
        self.assertEqual(cli.retry_waits, [])
        with self.assertRaises(AssertionError):
            cli.get("/system/status")


# ---------------------------------------------------------------------------------------------- page command output
class ActOutput(unittest.TestCase):
    def test_act_print_redacts_every_string_and_stays_valid_json(self):
        T.add_secret(AB.APIKEY)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            T.act_print(ok=False, message=f'HTTP 401 {AB.APIKEY} "quoted" \\ token={"q" * 9}',
                        rows=[{AB.APIKEY: "ab" * 16, "n": 3}])
        line = buf.getvalue().strip()
        got = json.loads(line)
        self.assertNotIn(AB.APIKEY, line)
        self.assertNotIn("ab" * 16, line)
        self.assertNotIn("q" * 9, line)
        self.assertIn('"quoted" \\', got["message"])
        self.assertEqual(got["rows"][0]["n"], 3)

    def test_a_release_guid_goes_back_to_the_arr_whole(self):
        """Grab posts the guid back byte for byte: many indexers' guids hold a 32-hex id the key pattern would hide.
        Only an exact known secret (the arr's own key) is taken out of it."""
        T.add_secret(AB.APIKEY)
        guid = "https://indexer.example/details/" + "ab" * 16
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            T.act_print(ok=True, releases=[{"guid": guid, "title": "x " + "cd" * 16},
                                           {"guid": "https://i/" + AB.APIKEY}])
        got = json.loads(buf.getvalue())
        self.assertEqual(got["releases"][0]["guid"], guid)
        self.assertNotIn("cd" * 16, got["releases"][0]["title"])
        self.assertNotIn(AB.APIKEY, got["releases"][1]["guid"])

    def test_cmd_act_prints_through_act_print(self):
        T.add_secret(AB.APIKEY)
        buf = io.StringIO()
        model = AB.FakeModel({"instances": {}}, tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, model.state_dir, True)
        with mock.patch.object(T, "act_fix", lambda m, a, j, out: out(ok=False, message="echo " + AB.APIKEY)), \
                contextlib.redirect_stdout(buf):
            T.cmd_act(model, AB.args(do="indexer-disable", target="5"))
        self.assertNotIn(AB.APIKEY, buf.getvalue())
        self.assertIn("[redacted]", json.loads(buf.getvalue())["message"])

    def test_stop_line_is_redacted(self):
        T.add_secret(AB.APIKEY)
        err = io.StringIO()
        with mock.patch.object(T, "Model", side_effect=T.Abort("bad key " + AB.APIKEY)), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = T.main(["--config", I.CONFIG, "doctor"])
        self.assertEqual(rc, 2)
        self.assertIn("STOP:", err.getvalue())
        self.assertNotIn(AB.APIKEY, err.getvalue())


# ---------------------------------------------------------------------------------------------- connect
class Connect(unittest.TestCase):
    def setUp(self):
        self.model = T.Model(config_path=I.CONFIG, need_overlay=False)

    def connect(self):
        class Fake(T.Client):
            def get(self, p):
                return {"appName": "Radarr", "version": "6.4.4"}
        with mock.patch.object(T, "discover", lambda m: {"radarr": ("http://x/api/v3", "k")}), \
                mock.patch.object(T, "Client", Fake), contextlib.redirect_stdout(io.StringIO()):
            return T.connect(self.model)

    def test_a_real_client_always_gets_its_version_gate(self):
        cli = self.connect()["radarr"][0]
        self.assertIn("write_block", vars(cli))
        self.assertIn("blocked_paths", vars(cli))
        self.assertEqual(cli.version, "6.4.4")

    def test_an_error_setting_the_gate_stops_the_run(self):
        def boom(*a):
            raise AttributeError("version gate broke")
        with mock.patch.object(T, "version_gate", boom):
            with self.assertRaises(AttributeError):
                self.connect()


# ---------------------------------------------------------------------------------------------- Empty expired…
class ExpireGuards(unittest.TestCase):
    TODAY = datetime.date(2026, 12, 8)

    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)

    def put(self, days_ago):
        day = (self.TODAY - datetime.timedelta(days=days_ago)).strftime("%Y%m%d")
        d = os.path.join(self.root, T.QUARANTINE_DIR, day)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"old-{days_ago}.mkv")
        with open(p, "w") as fh:
            fh.write("x")
        return p

    def test_a_folder_exactly_expire_days_old_is_not_expired_yet(self):
        why = T.quarantine_expire_refusal(self.put(30), [self.root], (), self.TODAY, 30)[2]
        self.assertIn("not past quarantine.expire_days", why)
        self.assertEqual(T.quarantine_expire_refusal(self.put(31), [self.root], (), self.TODAY, 30)[2], "")

    def test_unlink_refuses_a_file_swapped_since_the_check(self):
        p = self.put(40)
        st = os.lstat(p)
        tmp = p + ".new"
        with open(tmp, "w") as fh:
            fh.write("someone else's file")
        os.replace(tmp, p)                                # same name, another inode
        with self.assertRaises(OSError) as cm:
            T._unlink_checked(p, st)
        self.assertEqual(cm.exception.errno, errno.ESTALE)
        self.assertTrue(os.path.exists(p))
        T._unlink_checked(p, os.lstat(p))                 # the file it checked: removed
        self.assertFalse(os.path.exists(p))


# ---------------------------------------------------------------------------------------------- Plex writes
class PlexPut(unittest.TestCase):
    def client(self):
        with mock.patch.dict(os.environ, {T.PLEX_TOKEN_ENV: "plex-token-abcdef123"}):
            c = T.PlexClient({"url": "http://plex:32400"})
        c.sent = []

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b""

        def opened(path, method, params):
            c.sent.append((method, path))
            return R()
        c._open = opened
        return c

    def test_only_the_two_write_shapes_are_sent(self):
        c = self.client()
        for path in ("/library/sections/1/refresh", "/library/metadata/1", "/library/metadata/1/refresh/x",
                     "/library/sections/1/all/x", "/library/metadata/1/refresh?x=1", "/library/sections/x/all"):
            with self.assertRaisesRegex(RuntimeError, "not a write this tool makes"):
                c.put(path)
        self.assertEqual(c.sent, [])
        c.put("/library/metadata/7/refresh")
        edit = {"type": 1, "id": "9", "addedAt.value": 1700000000, "addedAt.locked": 1}
        c.put("/library/sections/2/all", **edit)
        self.assertEqual(c.sent, [("PUT", "/library/metadata/7/refresh"), ("PUT", "/library/sections/2/all")])

    def test_the_parameters_are_the_exact_shape_too(self):
        c = self.client()
        edit = {"type": 1, "id": "9", "addedAt.value": 1700000000, "addedAt.locked": 1}
        bad = [("/library/metadata/7/refresh", {"force": 1}),
               ("/library/sections/2/all", {"type": 1}),                                   # no id
               ("/library/sections/2/all", dict(edit, **{"title.value": "x"})),            # another field
               ("/library/sections/2/all", dict(edit, id="9,10")),                         # many items
               ("/library/sections/2/all", dict(edit, type=18)),                           # a collection
               ("/library/sections/2/all", dict(edit, **{"addedAt.locked": 2})),
               ("/library/sections/2/all", dict(edit, **{"addedAt.value": True}))]
        for path, params in bad:
            with self.assertRaises(RuntimeError, msg=params):
                c.put(path, **params)
        self.assertEqual(c.sent, [])

    def test_collection_writes_go_only_to_the_leaving_soon_collection_one_item_at_a_time(self):
        c = self.client()
        uri = "server://abc-1/com.plexapp.plugins.library/library/metadata/5"
        new = {"uri": uri, "type": 1, "title": "Leaving Soon", "smart": 0, "sectionId": "1"}
        bad = [("POST", "/library/collections", dict(new, smart=1)),
               ("POST", "/library/collections", dict(new, uri=uri + ",6")),
               ("POST", "/library/collections", dict(new, extra="x")),
               ("POST", "/library/collections", dict(new, type=18)),
               ("PUT", "/library/collections/3/items", {"uri": uri}),          # not the Leaving Soon collection
               ("DELETE", "/library/collections/3/items/5", {})]
        for method, path, params in bad:
            with self.assertRaises(RuntimeError, msg=(method, path, params)):
                c.write(method, path, **params)
        self.assertEqual(c.sent, [])
        c._ls_cols.add("3")                         # ls_find_collection found it by the configured name
        for method, path, params in (("PUT", "/library/collections/3/items", {"uri": uri + ",6"}),
                                     ("PUT", "/library/collections/3/items", {"uri": uri, "x": 1}),
                                     ("DELETE", "/library/collections/3/items/5", {"x": 1})):
            with self.assertRaises(RuntimeError, msg=(method, path, params)):
                c.write(method, path, **params)
        self.assertEqual(c.sent, [])
        c.write("POST", "/library/collections", **new)
        c.write("PUT", "/library/collections/3/items", uri=uri)
        c.write("DELETE", "/library/collections/3/items/5")
        self.assertEqual([m for m, _ in c.sent], ["POST", "PUT", "DELETE"])

    def test_a_smart_collection_is_never_written(self):
        c = self.client()
        c.get = lambda path, **p: {"Metadata": [{"title": "Leaving Soon", "ratingKey": "4", "smart": "1"}]}
        col = T.ls_find_collection(c, {"key": "1", "title": "Movies"}, "Leaving Soon")
        self.assertTrue(col["smart"])
        self.assertNotIn("4", c._ls_cols)


# ---------------------------------------------------------------------------------------------- credentials redacted
class Redaction(unittest.TestCase):
    def test_media_server_key_is_redacted(self):
        key = "jf-key-not-hex-1234zz"
        for kind in T.MS_KINDS:
            with mock.patch.dict(os.environ, {T.MS_KEY_ENV[kind]: key}):
                T.MediaServerClient(kind, {"url": "http://ms:8096"})
            self.assertNotIn(key, T.redact(f"{kind} answered: {key}"))
            T._KNOWN_SECRETS.discard(key)

    def test_qbittorrent_password_and_session_are_redacted(self):
        qb = QW.qb_client(QW.FakeQbHttp())
        self.assertNotIn(QW.PW, T.redact(f"login with {QW.PW} failed"))
        qb.login()
        self.assertNotIn(QW.SID, T.redact(f"cookie {QW.SID} expired"))


# ---------------------------------------------------------------------------------------------- qBittorrent
@own_tests_only
class QbitGuards(QW.Act):
    def test_usenet_folder_is_refused_before_the_library_check(self):
        for name in ("usenet", "Usenet"):
            d = os.path.join(self.tdir, name)
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "N"), "w") as fh:
                fh.write("x")
            t = QW.tor(QW.H1, save_path=f"/data/torrents/{name}", content_path=f"/data/torrents/{name}/N")
            self.assertEqual(T.qbit_files_ok(t, self.snap(t), None), (False, "its files are in a Usenet folder"))

    def test_skip_files_over_the_cap_sends_nothing(self):
        hs = (QW.H1, QW.H2, QW.H3, QW.H4)
        self.fake.files = {h: [{"index": 0, "name": "M/M.mkv", "size": 4e9, "priority": 1},
                               {"index": 1, "name": "M/M.nfo", "size": 10, "priority": 1}] for h in hs}
        snap = self.snap(*(QW.tor(h, progress=0.4) for h in hs))
        with self.assertRaisesRegex(T.Abort, "more than one confirm takes"):
            self.act("qbit-skip-files", ",".join(hs), snap)                 # max_per_confirm 3
        self.assertEqual(self.fake.posts, [])
        with self.assertRaises(T.Abort):
            T.qbit_targets(",".join(hs), 3)
        self.assertEqual(T.qbit_targets(",".join(hs[:3]), 3), list(hs[:3]))


# ---------------------------------------------------------------------------------------------- Apps fix cap
class FixTargets(unittest.TestCase):
    def test_arrtool_takes_at_most_fix_targets_max(self):
        ids = [str(i) for i in range(1, T.FIX_TARGETS_MAX + 2)]
        with self.assertRaises(T.Abort):
            T.fix_targets(",".join(ids), many=True)
        self.assertEqual(len(T.fix_targets(",".join(ids[:-1]), many=True)), T.FIX_TARGETS_MAX)
        with self.assertRaises(T.Abort):
            T.fix_targets("1,2", many=False)


@own_tests_only
class FixTargetsAct(AB.ActFix):
    def test_act_refuses_one_over_the_cap(self):
        ids = ",".join(str(i) for i in range(1, T.FIX_TARGETS_MAX + 2))
        with self.assertRaises(T.Abort):
            self.run_act(do="indexer-reject-blocklisted", instance="rad", target=ids)
        self.assertEqual(self.rad.sent, [])


# ---------------------------------------------------------------------------------------------- the page's caps
@own_tests_only
class PageCaps(SC.Page):
    def test_quarantine_move_cap(self):
        self.start()
        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        self.svc.cfg["quarantine"] = {"enabled": True, "roots": [root], "max_per_confirm": 2}
        ids = [f"{i:016x}" for i in range(1, 4)]
        with self.assertRaises(ValueError):
            self.svc.act_args({"do": "quarantine", "target": ",".join(ids)})
        args, _ = self.svc.act_args({"do": "quarantine", "target": ",".join(ids[:2])})
        self.assertEqual(args[-1], "--target=" + ",".join(ids[:2]))

    def test_indexer_fix_cap(self):
        self.start()
        ids = [str(i) for i in range(1, T.FIX_TARGETS_MAX + 2)]
        form = {"do": "indexer-reject-blocklisted", "instance": "kr"}
        with self.assertRaises(ValueError):
            self.svc.act_args(dict(form, target=",".join(ids)))
        args, _ = self.svc.act_args(dict(form, target=",".join(ids[:-1])))
        self.assertIn("--target=" + ",".join(ids[:-1]), args)


# ---------------------------------------------------------------------------------------------- apply end to end
class MemClient(T.Client):
    """the real Client (gates, journal) in front of a MemArr, the way a live arr sits behind it"""

    def __init__(self, mem, name, protect=False):
        super().__init__("http://mem.invalid/api/v3", "k", mem.app, name, protect, retry_waits=[])
        self.mem = mem
        self.version = mem.version

    def _send(self, method, path, data, drop=()):
        body = json.loads(data) if data else None
        out = {"GET": lambda: self.mem.get(path), "POST": lambda: self.mem.post(path, body),
               "PUT": lambda: self.mem.put(path, body), "DELETE": lambda: self.mem.delete(path)}[method]()
        return json.loads(json.dumps(out))                 # what comes back over the wire


@own_tests_only
class ApplyJournal(I.Integration):
    def setUp(self):
        super().setUp()
        real = {k: v for k, v in self.clients.items() if not self.model.protected(k)}

        def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
            model.unreachable = []
            return {k: (MemClient(v[0], k),) + tuple(v[1:]) for k, v in real.items() if not only or k in only}
        T.connect = connect

    def test_every_planned_write_is_journaled_attempt_then_ok(self):
        rc, out = self.run_cmd(T.cmd_plan)
        self.assertEqual(rc, 0, out)
        plan_file = out.split("plan file: ")[1].split()[0]
        before = {k: len(v[0].writes) for k, v in self.clients.items()}
        rc, out = self.run_cmd(T.cmd_apply, planfile=plan_file)
        self.assertEqual(rc, 0, out)
        self.assertIn("APPLY OK", out)
        journals = glob.glob(os.path.join(self.model.state_dir, "**", "journal.jsonl"), recursive=True)
        self.assertEqual(len(journals), 1, journals)
        with open(journals[0]) as fh:
            rows = [json.loads(x) for x in fh if x.strip()]
        sent = sum(len(v[0].writes) - before[k] for k, v in self.clients.items())
        self.assertGreater(sent, 0)
        self.assertEqual([r["phase"] for r in rows], ["attempt", "ok"] * sent)
        for a, b in zip(rows[::2], rows[1::2]):
            self.assertEqual((a["method"], a["path"]), (b["method"], b["path"]))
        self.assertEqual({r["instance"] for r in rows}, {"radarr", "sonarr"})

    def test_execute_refuses_a_protected_instance_itself(self):
        cli = MemClient(self.disney, "radarr-archive", protect=False)     # even a client that would write
        with self.assertRaisesRegex(T.Abort, "protected instance radarr-archive"):
            T.execute(self.model, cli, {"instance": "radarr-archive"}, None, lambda s: None)
        self.assertEqual(self.disney.writes, [])


# ---------------------------------------------------------------------------------------------- the in-memory arr
class MemArrLikeTheApps(unittest.TestCase):
    def mem(self):
        m = T.MemArr("radarr", cfs=[{"id": 1, "name": "A", "specifications": []}],
                     profiles=[{"id": 1, "name": "P", "formatItems": [{"format": 1, "name": "A", "score": 5}]}])
        return m

    def test_a_profile_must_list_every_format_once(self):
        m = self.mem()
        bad = [[], [{"format": 1, "score": 0}, {"format": 1, "score": 0}],
               [{"format": 1, "score": 0}, {"format": 9, "score": 0}]]
        for items in bad:
            with self.assertRaisesRegex(RuntimeError, "HTTP 400 All Custom Formats"):
                m.put("/qualityprofile/1", {"id": 1, "name": "P", "formatItems": items})
            with self.assertRaisesRegex(RuntimeError, "HTTP 400 All Custom Formats"):
                m.post("/qualityprofile", {"name": "Q", "formatItems": items})
        m.put("/qualityprofile/1", {"id": 1, "name": "P", "formatItems": [{"format": 1, "score": 9}]})

    def test_format_names_are_unique(self):
        m = self.mem()
        one = [T.spec("x", "ReleaseTitleSpecification", "x")]
        with self.assertRaisesRegex(RuntimeError, "HTTP 400 Must be unique"):
            m.post("/customformat", {"name": "A", "specifications": one})
        b = m.post("/customformat", {"name": "B", "specifications": one})
        with self.assertRaisesRegex(RuntimeError, "HTTP 400 Must be unique"):
            m.put(f"/customformat/{b['id']}", dict(b, name="A"))
        m.put(f"/customformat/{b['id']}", dict(b, name="B2"))

    def test_format_conditions_are_checked_like_the_apps(self):
        m = self.mem()
        for specs, why in (([], "must not be empty"),
                           ([T.spec("", "ReleaseTitleSpecification", "x")], "needs a name"),
                           ([T.size_spec("Size", 10, 5)], "greater than 'Min'"),
                           ([T.size_spec("Size", 10, 10)], "greater than 'Min'")):
            with self.assertRaisesRegex(RuntimeError, why):
                m.post("/customformat", {"name": "N", "specifications": specs})
        m.post("/customformat", {"name": "N", "specifications": [T.size_spec("Size", 5, 10)]})

    def test_delay_profile_tags_like_the_apps(self):
        m = self.mem()
        m.delayprofile = [{"id": 1, "order": 2147483647, "enableUsenet": True, "enableTorrent": True, "tags": []}]
        with self.assertRaisesRegex(RuntimeError, "default delay profile"):
            m.put("/delayprofile/1", dict(m.delayprofile[0], tags=[3]))
        b = m.post("/delayprofile", {"enableUsenet": True, "enableTorrent": False, "tags": [3]})
        with self.assertRaisesRegex(RuntimeError, "needs a tag"):
            m.put(f"/delayprofile/{b['id']}", dict(b, tags=[]))

    def test_history_is_filtered_and_paged_like_the_apps(self):
        m = self.mem()
        m.history = [{"id": i, "eventType": "grabbed" if i % 2 else "downloadFailed", "downloadId": f"D{i % 3}",
                      "movieId": 1} for i in range(30)]
        self.assertEqual(len(m.get("/history")["records"]), 10)                          # the arr's page size
        self.assertEqual(m.get("/history?pageSize=100")["totalRecords"], 30)
        got = m.get("/history?pageSize=100&downloadId=D1&eventType=1")["records"]
        self.assertTrue(got)
        self.assertTrue(all(r["downloadId"] == "D1" and r["eventType"] == "grabbed" for r in got))
        self.assertEqual(m.get("/history?pageSize=100&downloadId=NOPE")["records"], [])

    def test_a_missing_id_is_a_404_like_the_client_raises(self):
        m = self.mem()
        for path in ("/qualityprofile/99", "/movie/99", "/moviefile/99", "/episode/99"):
            with self.assertRaisesRegex(RuntimeError, r"GET .*: HTTP 404"):
                m.get(path)
        for path in ("/qualityprofile/99", "/customformat/99", "/moviefile/99"):
            with self.assertRaisesRegex(RuntimeError, r"PUT .*: HTTP 404"):
                m.put(path, {"id": 99, "name": "Z", "formatItems": [{"format": 1}]})


if __name__ == "__main__":
    unittest.main()
