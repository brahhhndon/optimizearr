"""Several qBittorrents (the qbit block as a list): one snapshot over every server, rows keyed by hash with their
client id, the cross-seed check across servers, the wrong-server guard (a torrent stays in its client unless it is in
the qBittorrent the arr's download client points at), the writes going to the server each torrent is in (each extra
server behind its own switch, journaled with its id, Undo back to it), mover-pause's held state, and the page's
Add another / per-server switch. An old config (one qbit object) behaves exactly as before. Offline.
Run: python3 -m unittest discover -s tests"""
import collections, json, os, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("OPTIMIZEARR_ROOT") or os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

EXAMPLE = os.path.join(ROOT, "config", "instances.example.json")
H1, H2, H3 = "a" * 40, "b" * 40, "c" * 40


def two_qbits(a="/dl/one", b="/dl/two", writes=None):
    q2 = {"name": "qbit2", "url": "http://qb2:8081", "user_env": "QBIT2_USER", "pass_env": "QBIT2_PASSWORD",
          "path_map": {"/data": b}}
    if writes is not None:
        q2["writes"] = writes
    return [{"name": "qbit", "url": "http://qb1:8080", "user_env": "QBIT_USER", "pass_env": "QBIT_PASSWORD",
             "path_map": {"/data": a}}, q2]


def tor(h, **kw):
    t = {"hash": h, "name": f"T {h[:4]}", "state": "stalledUP", "progress": 1.0, "category": "radarr",
         "tracker": "https://tracker.example.org/announce", "size": 4e9, "ratio": 2.5, "seeding_time": 3600,
         "save_path": "/data", "content_path": f"/data/T {h[:4]}", "private": False, "added_on": 100, "tags": ""}
    t.update(kw)
    return t


class FakeQb:
    """the QbitClient read surface a snapshot uses, with canned answers"""

    def __init__(self, torrents=(), fail=False, cats=None):
        self.torrents, self.fail, self.cats = list(torrents), fail, cats or {}

    def get(self, path, **params):
        if path not in T.QB_GET_PATHS:
            raise PermissionError(path)
        if self.fail:
            raise T.QbitError("connection refused")
        if path == "torrents/info" and params.get("hashes"):
            return [t for t in self.torrents if t["hash"] == params["hashes"]]
        return {"app/version": "v5.1.0", "transfer/info": {"connection_status": "connected"},
                "torrents/info": self.torrents, "torrents/categories": self.cats,
                "transfer/speedLimitsMode": "0", "app/webapiVersion": "2.11.2"}.get(path, {})

    def preferences(self):
        return {}

    def share_limits(self):
        return {"ratio": None, "minutes": None, "action": "stop"}

    def seed_prefs(self):
        return {}


def model(c, state_dir=None):
    return types.SimpleNamespace(c=c, state_dir=state_dir or tempfile.mkdtemp())


def snap_of(c, qb1, qb2, **kw):
    return T.qbit_snapshot(model(c), {}, readers={"qbit": qb1, "qbit2": qb2}, **kw)


class Config(unittest.TestCase):
    def test_qbit_may_be_a_list(self):
        self.assertIn("qbit", T.LIST_OK_SECTIONS)
        c = {"qbit": two_qbits()}
        self.assertEqual(T.qbit_conf_errors(c) + T.many_conf_errors(c), [])
        self.assertEqual(T.qbit_ids(c), ["qbit", "qbit2"])
        self.assertEqual(T.torrent_ids(dict(c, deluge={"url": "http://d:8112"})), ["qbit", "qbit2", "deluge"])

    def test_refusals(self):
        bad = [
            [{"url": "http://a:1"}, {"name": "second", "url": "http://b:1"}],        # a name not starting with qbit
            [{"url": "http://a:1"}, {"name": "deluge", "url": "http://b:1"}],        # never another client's kind
            [{"url": "http://a:1"}, {"url": "http://b:1", "writes": "yes"}],         # writes: true or false
            [{"url": "http://a:1", "writes": True}, {"url": "http://b:1"}],          # qbit's switch is qbit_writes
            [{"url": "http://a:1"}, {"path_map": {"/d": "/x"}}],                     # several: each has its url
        ]
        for v in bad:
            c = {"qbit": v}
            self.assertTrue(T.qbit_conf_errors(c) + T.many_conf_errors(c), v)
        self.assertTrue(T.qbit_conf_errors({"qbit": {"url": "http://a:1", "writes": True}}))   # one: no writes key
        self.assertTrue(T.qbit_conf_errors({"qbit": {"url": "http://a:1", "name": "qbit"}}))   # one: no name

    def test_old_config_unchanged(self):
        c = {"qbit": {"url": "http://qb:8080", "path_map": {"/data": "/x"}}}
        self.assertEqual(T.qbit_conf_errors(c), [])
        self.assertEqual(T.block_confs(c, "qbit"), [dict(c["qbit"], name="qbit")])
        self.assertNotIn("name", c["qbit"])
        qw = T.qbit_writes_conf(dict(c, qbit_writes={"enabled": True}))
        self.assertEqual(qw["kinds"], ("qbit",))
        self.assertFalse(qw["many_qbit"])

    def test_each_server_has_its_own_switch(self):
        c = {"qbit": two_qbits(), "qbit_writes": {"enabled": True}}
        self.assertEqual(T.qbit_writes_conf(c)["kinds"], ("qbit",))
        c["qbit"][1]["writes"] = True
        self.assertEqual(T.qbit_writes_conf(c)["kinds"], ("qbit", "qbit2"))
        c["qbit_writes"]["enabled"] = False
        self.assertEqual(T.qbit_writes_conf(c)["kinds"], ("qbit2",))
        self.assertEqual(T.torrent_writes_words(T.qbit_writes_conf(c)), "qBittorrent (qbit2)")

    def test_ids_and_labels(self):
        self.assertEqual(T.id_kind("qbit2"), "qbit")
        self.assertEqual(T.id_kind("deluge"), "deluge")
        self.assertEqual(T.tid({}), "qbit")
        self.assertEqual(T.tid({"client_kind": "deluge"}), "deluge")
        self.assertEqual(T.tid({"client_id": "qbit2"}), "qbit2")
        self.assertEqual(T.client_label("qbit"), "qBittorrent")
        self.assertEqual(T.client_label("qbit", True), "qBittorrent (qbit)")
        self.assertEqual(T.client_label("qbit2"), "qBittorrent (qbit2)")


class Snapshot(unittest.TestCase):
    def test_every_server_is_read(self):
        s = snap_of({"qbit": two_qbits()}, FakeQb([tor(H1)]), FakeQb([tor(H2)]))
        self.assertTrue(s["ok"])
        self.assertTrue(s["many_qbit"])
        self.assertEqual(set(s["clients"]), {"qbit", "qbit2"})
        self.assertNotIn("client_id", s["torrents"][H1])
        self.assertEqual(s["torrents"][H2]["client_id"], "qbit2")
        self.assertNotIn("client_kind", s["torrents"][H2])        # still a qBittorrent row
        self.assertEqual(s["path_maps"], {"qbit": {"/data": "/dl/one"}, "qbit2": {"/data": "/dl/two"}})
        self.assertEqual(T.snap_label(s, "qbit2"), "qBittorrent (qbit2)")

    def test_any_unreadable_server_fails_closed(self):
        for one, two in ((FakeQb(fail=True), FakeQb([tor(H2)])), (FakeQb([tor(H1)]), FakeQb(fail=True))):
            s = snap_of({"qbit": two_qbits()}, one, two)
            self.assertFalse(s["ok"])
            self.assertEqual(s["torrents"], {})
            self.assertIn("qBittorrent (", s["why"])
            # nothing may leave the client while a server can't be read
            self.assertIn("not readable", T.torrent_keep_reason("x", None, s, {}, lambda: {}))

    def test_same_hash_in_two_servers_is_a_cross_seed(self):
        s = snap_of({"qbit": two_qbits()}, FakeQb([tor(H1)]), FakeQb([tor(H1)]))
        t = s["torrents"][H1]
        self.assertEqual(t["also_in"], ["qbit2"])
        self.assertEqual(T.shared_payload_reason(t, s), "cross-seeded: also in qBittorrent (qbit2)")
        self.assertEqual(len(s["copies"][H1]), 1)

    def test_old_config_snapshot_as_before(self):
        s = T.qbit_snapshot(model({"qbit": {"url": "http://qb:8080", "path_map": {"/data": "/x"}}}), {},
                            qb=FakeQb([tor(H1)]))
        self.assertTrue(s["ok"])
        self.assertNotIn("many_qbit", s)
        self.assertEqual(s["label"], "qBittorrent")
        self.assertEqual(s["path_maps"], {"qbit": {"/data": "/x"}})
        self.assertEqual(set(s["torrents"][H1]) & {"client_id", "client_kind", "also_in"}, set())
        bad = T.qbit_snapshot(model({"qbit": {"url": "http://qb:8080"}}), {}, qb=FakeQb(fail=True))
        self.assertEqual(bad["why"], "connection refused")          # the old words, no server name


class CrossSeedAcrossServers(unittest.TestCase):
    """a copy in qbit2 (hardlinked, or the same files under another client path) keeps qbit's torrent in the client"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.one, self.two = os.path.join(self.d, "one"), os.path.join(self.d, "two")
        os.makedirs(self.one)
        os.makedirs(self.two)

    def write(self, folder, name, text="x" * 100):
        p = os.path.join(folder, name)
        with open(p, "w") as fh:
            fh.write(text)
        return p

    def test_hardlinked_copy_in_the_other_server_keeps_it(self):
        a = self.write(self.one, "Movie.mkv")
        os.link(a, os.path.join(self.two, "Movie.mkv"))
        c = {"qbit": two_qbits(self.one, self.two)}
        s = snap_of(c, FakeQb([tor(H1, name="Movie.mkv", content_path="/data/Movie.mkv")]),
                    FakeQb([tor(H2, name="Movie.mkv", content_path="/data/Movie.mkv")]))
        why = T.shared_payload_reason(s["torrents"][H1], s)
        self.assertTrue(why.startswith("cross-seeded"), why)
        why2 = T.shared_payload_reason(s["torrents"][H2], s)
        self.assertTrue(why2.startswith("cross-seeded"), why2)

    def test_same_files_under_another_client_path_keep_it(self):
        self.write(self.one, "Show.mkv")
        qbs = two_qbits(self.one, self.one)
        qbs[1]["path_map"] = {"/media": self.one}                 # qbit2 sees the same folder as /media
        s = snap_of({"qbit": qbs}, FakeQb([tor(H1, name="Show.mkv", content_path="/data/Show.mkv")]),
                    FakeQb([tor(H2, name="Show.mkv", save_path="/media", content_path="/media/Show.mkv")]))
        why = T.shared_payload_reason(s["torrents"][H1], s)
        self.assertIn("same files here", why)

    def test_a_lone_payload_may_go(self):
        self.write(self.one, "Lone.mkv")
        self.write(self.two, "Other.mkv")
        s = snap_of({"qbit": two_qbits(self.one, self.two)},
                    FakeQb([tor(H1, name="Lone.mkv", content_path="/data/Lone.mkv")]),
                    FakeQb([tor(H2, name="Other.mkv", content_path="/data/Other.mkv")]))
        with mock.patch.object(T, "every_arr_client", lambda m, c, **k: {}):
            self.assertEqual(T.shared_payload_reason(s["torrents"][H1], s), "")
        # each server's path_map is its own: qbit2's /data is not qbit's
        self.assertEqual(T._xseed_state(s)["local"][H2], os.path.join(self.two, "Other.mkv"))


class FakeArr:
    def __init__(self, dcs):
        self.dcs = dcs

    def get(self, path, **kw):
        return self.dcs if path == "/downloadclient" else []


def arr_dc(name, host, port, cat="radarr"):
    return {"name": name, "implementation": "QBittorrent", "enable": True,
            "fields": [{"name": "host", "value": host}, {"name": "port", "value": port},
                       {"name": "movieCategory", "value": cat}]}


class WrongServerGuard(unittest.TestCase):
    """the torrent must be in the qBittorrent the arr's download client points at; anything else stays in the
    client (only the queue record goes)"""

    def snap(self, dcs, qb1=(), qb2=()):
        clients = {"radarr": (FakeArr(dcs), "radarr", "5.0")}
        return T.qbit_snapshot(model({"qbit": two_qbits()}), clients,
                               readers={"qbit": FakeQb(list(qb1)), "qbit2": FakeQb(list(qb2))})

    def test_arr_clients_matched_by_host_and_port(self):
        s = self.snap([arr_dc("Main", "qb1", 8080), arr_dc("Private", "QB2", "8081"), arr_dc("Odd", "qb9", 1)])
        got = {v["name"]: v.get("server") for v in s["arr_clients"].values()}
        self.assertEqual(got, {"Main": "qbit", "Private": "qbit2", "Odd": None})
        self.assertEqual({v["instance"] for v in s["arr_clients"].values()}, {"radarr"})

    def test_found_in_another_server_stays(self):
        s = self.snap([arr_dc("Main", "qb1", 8080), arr_dc("Private", "qb2", 8081)], qb2=[tor(H1)])
        t = s["torrents"][H1]
        why = T.torrent_keep_reason("idx", t, s, {"private_indexers": {}}, lambda: {}, "radarr", dc_name="Main")
        self.assertIn("is qBittorrent (qbit), but this torrent is in qBittorrent (qbit2)", why)

    def test_unknown_client_stays(self):
        s = self.snap([arr_dc("Main", "qb1", 8080), arr_dc("Odd", "qbittorrent", 8080)], qb1=[tor(H1)])
        t = s["torrents"][H1]
        why = T.torrent_keep_reason("idx", t, s, {"private_indexers": {}}, lambda: {}, "radarr", dc_name="Odd")
        self.assertIn("matches no qbit server's address", why)
        why = T.torrent_keep_reason("idx", t, s, {"private_indexers": {}}, lambda: {}, "radarr", dc_name="Gone")
        self.assertIn("can't be told", why)
        why = T.torrent_keep_reason("idx", t, s, {"private_indexers": {}}, lambda: {}, "radarr", dc_name=None)
        self.assertIn("can't be told", why)

    def test_right_server_goes_on_to_the_other_checks(self):
        s = self.snap([arr_dc("Main", "qb1", 8080), arr_dc("Private", "qb2", 8081)], qb2=[tor(H1)])
        t = s["torrents"][H1]
        self.assertEqual(T.wrong_client_reason(s, t, "radarr", "Private"), "")
        why = T.torrent_keep_reason("idx", t, s, {"private_indexers": {}}, lambda: {}, "radarr", dc_name="Private")
        self.assertNotIn("qbit", why)               # the next guard's words (the payload check), not this one's

    def test_queue_page_remove_keeps_another_servers_torrent(self):
        s = self.snap([arr_dc("Main", "qb1", 8080), arr_dc("Private", "qb2", 8081)], qb2=[tor(H1)])
        with mock.patch.object(T, "qbit_snapshot", return_value=s):
            why = T.act_cross_seed_keep(model({"qbit": two_qbits()}), {}, {"downloadId": H1.upper(),
                                                                           "downloadClient": "Main"}, "radarr")
        self.assertIn("this torrent is in qBittorrent (qbit2)", why)

    def test_one_qbittorrent_has_no_such_guard(self):
        clients = {"radarr": (FakeArr([arr_dc("Main", "elsewhere", 1)]), "radarr", "5.0")}
        s = T.qbit_snapshot(model({"qbit": {"url": "http://qb1:8080"}}), clients, qb=FakeQb([tor(H1)]))
        self.assertEqual(T.wrong_client_reason(s, s["torrents"][H1], "radarr", "Main"), "")
        self.assertNotIn("server", next(iter(s["arr_clients"].values())))


class Journal:
    def __init__(self):
        self.rows = []

    def write(self, *a, **kw):
        self.rows.append((a, kw))


class Writes(unittest.TestCase):
    def test_each_write_goes_to_its_own_server(self):
        made = []

        class W:
            def __init__(self, cl, *a, **kw):
                self.cl, self.sent = cl, []

            def write(self, path, params, summ):
                made.append((self.cl, path))
        qb1, qb2 = FakeQb(), FakeQb()
        snap = {"clients": {"qbit": qb1, "qbit2": qb2}}
        orig = T.QbitWriter
        T.QbitWriter = W
        try:
            tw = T.TorrentWriters(snap, Journal(), 20, ("qbit", "qbit2"))
            tw.write("qbit2", "torrents/addTags", {"hashes": H1, "tags": "x"}, {})
            tw.write("qbit", "torrents/addTags", {"hashes": H2, "tags": "x"}, {})
        finally:
            T.QbitWriter = orig
        self.assertEqual(made, [(qb2, "torrents/addTags"), (qb1, "torrents/addTags")])

    def test_a_server_whose_switch_is_off_is_refused(self):
        tw = T.TorrentWriters({"clients": {"qbit": FakeQb(), "qbit2": FakeQb()}}, Journal(), 20, ("qbit",))
        with self.assertRaises(PermissionError) as e:
            tw.get("qbit2")
        self.assertIn("qBittorrent (qbit2)'s writes are off", str(e.exception))
        tw = T.TorrentWriters({"clients": {"qbit": FakeQb()}}, Journal(), 20, ("qbit", "qbit2"))
        with self.assertRaises(PermissionError):                  # on, but not read: refused too
            tw.get("qbit2")

    def test_the_journal_names_the_server(self):
        self.assertEqual(T.qbit_summary(dict(tor(H1), client_id="qbit2"))["client"], "qbit2")
        self.assertNotIn("client", T.qbit_summary(tor(H1)))     # the qBittorrent named qbit: as before
        self.assertEqual(T.qbit_summary({"hash": H1, "client": "qbit2"})["client"], "qbit2")   # an Undo row
        self.assertEqual(T.qbit_summary(dict(tor(H1), client_kind="deluge"))["client"], "deluge")
        self.assertNotIn("client", T.qbit_summary({"hash": H1, "client": "../x"}))

    def test_check_refuses_another_server_and_a_switch_off(self):
        s = snap_of({"qbit": two_qbits()}, FakeQb([tor(H1)]), FakeQb([tor(H2)]))
        ctx = {"conf": T.qbit_writes_conf({}), "kinds": ("qbit",), "tracked": set()}
        ok, why, _ = T.qbit_check("qbit-recheck", s["torrents"][H2], s, ctx)
        self.assertFalse(ok)
        self.assertIn("qBittorrent (qbit2)'s writes are off", why)
        ctx = dict(ctx, kinds=("qbit", "qbit2"), client="qbit")
        ok, why, _ = T.qbit_check("qbit-recheck", s["torrents"][H2], s, ctx)
        self.assertFalse(ok)
        self.assertIn("not the server this button names", why)
        self.assertTrue(T.qbit_check("qbit-recheck", s["torrents"][H1], s, ctx)[0])

    def test_act_client_argument(self):
        m = model({"qbit": two_qbits()})
        self.assertIsNone(T.act_client_arg(m, types.SimpleNamespace(client=None)))
        self.assertEqual(T.act_client_arg(m, types.SimpleNamespace(client="qbit2")), "qbit2")
        for bad in ("qbit3", "QBIT2", "qbit2\n", "../qbit"):
            with self.assertRaises(T.Abort):
                T.act_client_arg(m, types.SimpleNamespace(client=bad))


class Undo(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.jpath = os.path.join(self.d, "actions-20261214.jsonl")

    def journal(self, client):
        row = {"hash": H1, "name": "T", "do": "qbit-tag-tracker", "batch": "qb20261214000000abcd", "tags": "t.org"}
        if client:
            row["client"] = client
        with open(self.jpath, "w") as fh:
            fh.write(json.dumps({"phase": "ok", "qbit": row}) + "\n")

    def run_undo(self, c, snap):
        out = {}

        def put(**kw):
            out.update(kw)
            return 0
        T._qbit_undo(snap, None, self.jpath, "qb20261214000000abcd", True, put, "qbX", model=model(c),
                     kinds=T.qbit_writes_conf(c)["kinds"])
        return out["preview"]["rows"][0]

    def test_undo_goes_back_to_the_server_it_was_made_in(self):
        c = {"qbit": two_qbits(writes=True), "qbit_writes": {"enabled": True}}
        self.journal("qbit2")
        s = snap_of(c, FakeQb(), FakeQb([tor(H1, tags="t.org")]))
        self.assertTrue(self.run_undo(c, s)["ok"])
        s = snap_of(c, FakeQb([tor(H1, tags="t.org")]), FakeQb())        # in the other server now: refused
        r = self.run_undo(c, s)
        self.assertFalse(r["ok"])
        self.assertIn("not where it was changed", r["why"])

    def test_undo_refused_when_its_server_is_gone(self):
        c = {"qbit": [two_qbits()[0]], "qbit_writes": {"enabled": True}}
        self.journal("qbit2")
        s = T.qbit_snapshot(model(c), {}, readers={"qbit": FakeQb([tor(H1, tags="t.org")])})
        r = self.run_undo(c, s)
        self.assertFalse(r["ok"])
        self.assertIn("qBittorrent (qbit2) is no longer in the config", r["why"])

    def test_old_journal_row_is_the_first_qbittorrent(self):
        c = {"qbit": {"url": "http://qb:8080"}, "qbit_writes": {"enabled": True}}
        self.journal(None)
        s = T.qbit_snapshot(model(c), {}, qb=FakeQb([tor(H1, tags="t.org")]))
        self.assertTrue(self.run_undo(c, s)["ok"])


class PauseState(unittest.TestCase):
    def test_held_rows_by_server(self):
        held = {H1: {"name": "a"}, H2: {"name": "b", "client": "qbit2"}}
        rows = {H1: tor(H1), H2: tor(H2, client_id="qbit2")}
        self.assertIs(T._held_row(rows, held, H1), rows[H1])         # old state without an id reads as "qbit"
        self.assertIs(T._held_row(rows, held, H2), rows[H2])
        self.assertIsNone(T._held_row({H2: tor(H2)}, held, H2))       # in another server now: not this one's
        self.assertEqual(T.pause_clients_words([H1, H2], rows, held), "qBittorrent + qBittorrent (qbit2)")

    def test_a_server_gone_from_the_config_keeps_its_torrents_held(self):
        m = model({"qbit": [two_qbits()[0]]})
        cls, rows, paths, unread = T.mover_pause_qbit(m, kinds=("qbit", "qbit2"),
                                                      readers={"qbit": FakeQb([tor(H1)])})
        self.assertIn("qbit2", unread)
        self.assertIn("no longer in the config", unread["qbit2"])
        self.assertEqual(T.held_unread({H2: {"client": "qbit2"}}, unread), {H2})

    def test_every_server_is_read_and_a_twin_is_never_stopped(self):
        m = model({"qbit": two_qbits()})
        cls, rows, paths, unread = T.mover_pause_qbit(m, kinds=("qbit",), readers={
            "qbit": FakeQb([tor(H1), tor(H3)]), "qbit2": FakeQb([tor(H2), tor(H3)])})
        self.assertEqual(set(cls), {"qbit", "qbit2"})
        self.assertEqual(unread, {})
        self.assertEqual(rows[H2]["client_id"], "qbit2")
        self.assertEqual(rows[H3]["also_in"], ["qbit2"])
        self.assertEqual(T.pause_kinds(m, {H2: {"client": "qbit2"}}), ("qbit2",))

    def test_space_pause_needs_its_path_with_several(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        m = model({"qbit": two_qbits(), "qbit_writes": {"enabled": True, "space_pause": {
            "enabled": True, "pause_below_gb": 10, "resume_above_gb": 20}}}, d)
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            T.space_pause_run(m, False, readers={"qbit": FakeQb([tor(H1, state="downloading", progress=0.1)]),
                                                 "qbit2": FakeQb()})
        self.assertIn("several qBittorrents, each with its own free space", buf.getvalue())
        self.assertNotIn("would stop", buf.getvalue())


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def base(self):
        with open(EXAMPLE, encoding="utf-8") as fh:
            c = json.load(fh, object_pairs_hook=collections.OrderedDict)
        c["state_dir"] = os.path.join(self.d, "state")
        for b in T.LIST_OK_SECTIONS:
            c.pop(b, None)
        return c

    def loads(self, cfg):
        S.service_config(cfg)
        p = os.path.join(self.d, "c.json")
        with open(p, "w") as fh:
            json.dump(cfg, fh)
        return T.Model(config_path=p, overlay_path=os.path.join(self.d, "o.json"), need_overlay=False,
                       moves_path=os.path.join(self.d, "m.json"))

    def save(self, f, cfg):
        mutate, what = S.config_mutation(f, cfg)
        mutate(cfg)
        self.loads(cfg)
        return what


class Page(Base):
    def test_add_another_qbittorrent(self):
        c = self.base()
        c["qbit"] = {"url": "http://qb:8080", "user_env": "QBIT_USER", "pass_env": "QBIT_PASSWORD"}
        what = self.save({"section": "integration_add", "block": "qbit", "url": "http://qb2:8081/"}, c)
        self.assertEqual(c["qbit"][0], {"name": "qbit", "url": "http://qb:8080", "user_env": "QBIT_USER",
                                        "pass_env": "QBIT_PASSWORD"})
        self.assertEqual(c["qbit"][1], {"name": "qbit2", "url": "http://qb2:8081", "user_env": "QBIT2_USER",
                                        "pass_env": "QBIT2_PASSWORD"})
        self.assertNotIn("writes", c["qbit"][1])                 # a new server's buttons start off
        self.assertIn("qbit2", what)
        self.save({"section": "integration_server", "block": "qbit", "server": "qbit2", "url": "http://qb2:9000",
                   "path_map": "/data = /mnt/two"}, c)
        self.assertEqual(c["qbit"][1]["path_map"], {"/data": "/mnt/two"})
        self.save({"section": "integration_server_remove", "block": "qbit", "server": "qbit2"}, c)
        self.assertEqual([x["name"] for x in c["qbit"]], ["qbit"])

    def test_a_qbittorrent_with_no_address_gets_none_added(self):
        c = self.base()
        c["qbit"] = {"user_env": "QBIT_USER"}                     # its address from the arr's download client
        with self.assertRaises(ValueError):
            S.config_mutation({"section": "integration_add", "block": "qbit", "url": "http://qb2:8081"}, c)

    def test_server_switch(self):
        c = self.base()
        c["qbit"] = two_qbits()
        f = {"section": "writer_switch", "switch": S.QBIT_SERVER_SWITCH, "server": "qbit2", "enabled": "on"}
        self.assertEqual(S.switch_spec(f)[0], "qbit")
        self.assertIn("qbit2", S.switch_spec(f)[3])
        self.assertFalse(S.switch_form_on(c, f))
        what = self.save(f, c)
        self.assertTrue(c["qbit"][1]["writes"])
        self.assertNotIn("writes", c["qbit"][0])
        self.assertIn("ON", what)
        self.assertTrue(S.switch_form_on(c, f))
        self.assertEqual(S.form_config_paths(S.render_qbit_server_switch("qbit2", False)), ["qbit"])
        self.save(dict(f, enabled="off"), c)
        self.assertIs(c["qbit"][1]["writes"], False)
        for bad in ({"server": "qbit"}, {"server": "qbit9"}, {"server": "qbit2\n"}, {"server": "../x"}, {}):
            ff = dict(f)
            ff.pop("server")
            ff.update(bad)
            with self.assertRaises(ValueError):
                S.config_mutation(ff, c)
        one = self.base()
        one["qbit"] = {"url": "http://qb:8080"}
        with self.assertRaises(ValueError):                       # one qBittorrent: its switch is qbit_writes
            S.config_mutation(f, one)

    def test_rollback_names_a_server_switch_turned_on(self):
        old = {"qbit": two_qbits()}
        new = {"qbit": two_qbits(writes=True)}
        keys = [k for k, _l, _d in S.writers_turned_on(old, new)]
        self.assertIn("qbit.writes:qbit2", keys)
        self.assertNotIn("qbit.writes:qbit2", [k for k, _l, _d in S.writers_turned_on(new, new)])

    def test_card_rows(self):
        html = S._integration_list_card("qbit", two_qbits(writes=True), [], [], {}, {"qbit_writes.enabled": False})
        self.assertIn("id='int-qbit-qbit2'", html)
        self.assertIn("Add another qBittorrent", html)
        self.assertIn("Remove this server…", html)
        self.assertIn("Turn qBittorrent buttons on…", html)          # the first's: qbit_writes.enabled
        self.assertIn("qBittorrent qbit2's buttons</b> are on", html)  # the second's own
        self.assertIn("name=server value='qbit2'", html.replace('"', "'"))
        one = dict(two_qbits()[0], api_key_env="QBIT_API_KEY")
        html = S._integration_list_card("qbit", [one, two_qbits()[1]], [], [], {}, {})
        self.assertIn("<code>QBIT_API_KEY</code>", html)          # the first's API key variable is named in its row

    def test_a_servers_login_slots_say_where_the_login_is(self):
        for lb in ("qBittorrent user name (server: qbit2)", "qBittorrent password (server: qbit2)"):
            self.assertEqual(S.key_where_words({"kind": "qbit", "label": lb}), S.KEY_LOGIN_WHERE["qbit"])
        self.assertEqual(S.key_where_words({"kind": "qbit", "label": "qBittorrent API key (server: qbit2)"}),
                         S.KEY_QBIT_API_WORDS)

    def test_page_act_client(self):
        svc = types.SimpleNamespace(cfg={"qbit": two_qbits(writes=True), "qbit_writes": {"enabled": True}})
        args, key = S.Service._client_act_args(svc, {"target": H1, "client": "qbit2"}, "qbit-recheck")
        self.assertEqual(args[-1], "--client=qbit2")
        for bad in ("qbit3", "Qbit2", "qbit2\n", "deluge"):
            with self.assertRaises(ValueError):
                S.Service._client_act_args(svc, {"target": H1, "client": bad}, "qbit-recheck")
        svc.cfg["qbit"][1]["writes"] = False
        with self.assertRaises(ValueError):
            S.Service._client_act_args(svc, {"target": H1, "client": "qbit2"}, "qbit-recheck")
        self.assertEqual(S.torrent_act_client([{"client": "qbit2"}, {"client": "qbit2"}], True), {"client": "qbit2"})
        self.assertEqual(S.torrent_act_client([{"client": "qbit2"}, {}], True), {})
        self.assertEqual(S.torrent_act_client([{}], False), {})


if __name__ == "__main__":
    unittest.main()
