"""The arr queue as Radarr and Sonarr really serve it: no GET /queue/{id}, unmatched downloads only with the
includeUnknown flags, and a paged list. Every check that asks "is it still queued?" reads all of it, and fails
closed when it can't."""
import contextlib, io, os, sys, time, types, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import test_features as F  # noqa: E402
import test_adversarial as RV  # noqa: E402


def arr(app="radarr", queue=()):
    a = T.MemArr(app)
    a.queue = [dict(r) for r in queue]
    return a


class QueueRecord(unittest.TestCase):
    def test_there_is_no_get_by_id(self):
        a = arr(queue=[F.qrec(9, "Parasite.2019")])
        with self.assertRaises(KeyError):
            a.get("/queue/9")

    def test_read_from_details_by_title(self):
        a = arr(queue=[F.qrec(9, "Parasite.2019", movieId=12), F.qrec(10, "Other", movieId=13)])
        self.assertEqual(T.queue_record(a, 9, "radarr", 12)["title"], "Parasite.2019")
        self.assertIsNone(T.queue_record(a, 9, "radarr", 13))            # another title's record
        self.assertIsNone(T.queue_record(a, 11, "radarr", 12))
        self.assertEqual(T.queue_record(a, 10)["movieId"], 13)            # the whole queue: id only

    def test_sonarr_by_series(self):
        a = arr("sonarr", queue=[dict(F.qrec(4, "Show.S01E01"), seriesId=7, movieId=None)])
        self.assertEqual(T.queue_record(a, 4, "sonarr", 7)["id"], 4)
        self.assertIsNone(T.queue_record(a, 4, "sonarr", 8))


class QueueRead(unittest.TestCase):
    def test_unmatched_downloads_are_read(self):
        a = arr(queue=[F.qrec(1, "A"), dict(F.qrec(2, "Unmatched.2020"), movieId=None, movie=None)])
        self.assertEqual(len(a.get("/queue?page=1&pageSize=100")["records"]), 1)     # the arr's default
        self.assertEqual({r["id"] for r in T.queue_read(a, "radarr")["records"]}, {1, 2})

    def test_every_page_is_read(self):
        a = arr(queue=[F.qrec(i, f"M{i}", downloadId=f"D{i}") for i in range(1, 2501)])
        q = T.queue_read(a, "radarr")
        self.assertEqual(len(q["records"]), 2500)
        self.assertFalse(T.queue_truncated(q))

    def test_only_a_queue_with_nothing_in_it_is_empty(self):
        """1.2.1 (S10): a 200 with an empty body, null, {} or [] was read as "nothing is queued", and a download another
        library still waited for could go with its files"""
        class Odd:
            def __init__(self, answer):
                self.answer = answer

            def get(self, path):
                return self.answer
        self.assertEqual(T.queue_read(Odd({"totalRecords": 0, "records": []}), "radarr"), {"totalRecords": 0, "records": []})
        for answer in (None, "", {}, [], {"records": []}, {"totalRecords": 0}, {"totalRecords": "0", "records": []},
                       {"totalRecords": 0, "records": None}, {"totalRecords": True, "records": []},
                       {"totalRecords": 3, "records": [{"id": 1}]}):
            cl = {"radarr": (Odd(answer), "radarr", "5.0")}
            with self.subTest(answer=answer):
                self.assertRaises(RuntimeError, T.queue_read, Odd(answer), "radarr")
                self.assertIsNone(T.arr_queue_ids(cl))                    # Remove done seeding asks this
                with mock.patch.object(T, "every_arr_client", lambda m, c, **k: c):
                    self.assertIsNone(T.queue_id_owners(None, cl))        # Remove… and queue cleaning ask this
                self.assertIn("could not be read", T.other_queue_reason({"queue_owners": None}, "a", "x"))
                failed = set()
                T.queued_targets(cl, failed)
                self.assertEqual(failed, {"radarr"})

    def test_a_long_queue_that_moves_is_read_whole(self):
        """Radarr sorts it by time left: a download that moves up between two pages was never read"""
        recs = [{"id": i, "downloadId": f"D{i}"} for i in range(1, 1501)]

        class Moving:
            def __init__(self, change):
                self.change, self.asked = change, 0

            def get(self, path):
                self.asked += 1
                if self.asked > 1:
                    self.change(recs_now)
                q = dict(x.split("=") for x in path.split("?")[1].split("&"))
                page, size = int(q["page"]), int(q["pageSize"])
                return {"totalRecords": len(recs_now), "records": recs_now[(page - 1) * size:page * size]}
        for change in (lambda r: r.append(r.pop(0)), lambda r: r.pop(0), lambda r: r.append(dict(r.pop(0), id=9999)),
                       lambda r: r.extend({"id": 5000 + i, "downloadId": f"N{i}"} for i in range(400))):
            recs_now = list(recs)
            got = T.queue_read(Moving(change), "radarr")
            self.assertEqual({r["id"] for r in got["records"]}, {r["id"] for r in recs_now})
            self.assertFalse(T.queue_truncated(got))

    def test_an_app_that_just_started_or_lost_a_client_is_not_empty(self):
        """1.2.1: the queue is in the app's memory: a correct, empty list until its first refresh, and without the
        downloads of a client that doesn't answer"""
        def ago(s):
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - s))

        def health(source, kind):
            return [{"source": source, "type": kind, "message": "m"}]
        for at, checks, counts in (
                (ago(3600), [], True), (ago(3600), health("DownloadClientSortingCheck", "warning"), True),
                (ago(3600), health("IndexerStatusCheck", "error"), True), (ago(10), [], False), (ago(280), [], False),
                (ago(-3600), [], False), (None, [], False), ("soon", [], False), (ago(3600), None, False),
                (ago(3600), health("DownloadClientCheck", "error"), False),
                (ago(3600), health("DownloadClientStatusCheck", "error"), False),
                (ago(3600), health("DownloadClientStatusCheck", "warning"), False)):    # one of several is down
            a = arr(queue=[])
            real = a.get
            a.get = lambda p, at=at, checks=checks, real=real: {"appName": "Radarr", "startTime": at} \
                if p == "/system/status" else checks if p == "/health" else real(p)
            cl = {"radarr": (a, "radarr", "5.0")}
            with self.subTest(at=at, checks=checks), mock.patch.object(T, "every_arr_client", lambda m, c, **k: c):
                self.assertEqual(T.arr_queue_ids(cl), set() if counts else None)
                self.assertEqual(T.queue_id_owners(None, cl), {} if counts else None)
        self.assertIn("started less than 5 minutes ago", T.other_queue_reason({"queue_owners": None}, "a", "x"))

    def test_an_app_without_a_download_client_has_nothing_to_miss(self):
        """1.2.1: a second Radarr that only holds a library warns "no download client is available" for good"""
        old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
        none = {"source": "DownloadClientCheck", "type": "warning", "message": "No download client is available"}
        down = {"source": "DownloadClientStatusCheck", "type": "warning", "message": "m"}
        for clients, checks, start, why in (
                ([], [none], old, ""), ([{"enable": False}], [none], old, "it has no download client turned on"),
                ([{"enable": False}, {"enable": True}], [none], old, "its download clients were just changed"),
                (None, [none], old, "its list of download clients couldn't be read"),
                ([], [none, down], old, "one of its download clients doesn't answer"),
                ([], [dict(none, type="error")], old, "its health check says that a download client doesn't work"),
                ([], [none], None, "it doesn't say when it started"), ([], None, old, "its health checks couldn't be read")):
            a = arr(queue=[])
            real = a.get
            a.get = lambda p, c=clients, h=checks, s=start, real=real: {"appName": "Radarr", "startTime": s} \
                if p == "/system/status" else h if p == "/health" else c if p == "/downloadclient" else real(p)
            cl, one, two = {"radarr-4k": (a, "radarr", "5.0")}, [], []
            with self.subTest(why=why, clients=clients), mock.patch.object(T, "every_arr_client", lambda m, c, **k: c):
                self.assertEqual(T.arr_queue_ids(cl, why=one), None if why else set())
                self.assertEqual(T.queue_id_owners(None, cl, why=two), None if why else {})
                self.assertEqual((one, two), ([("radarr-4k", why)] if why else [],) * 2)
                said = T.other_queue_reason(T.queue_owners_ctx(None, cl), "a", "x")
                self.assertEqual(said, f"radarr-4k's queue could not be read in full ({why}), so a second library using "
                                       "this torrent can't be ruled out" if why else "")

    def test_the_reason_names_the_app(self):
        """1.2.1: which app, and what is wrong with it, wherever a torrent stays because of it"""
        why = [("sonarr", "one of its download clients doesn't answer")]
        said = "sonarr's queue could not be read in full (one of its download clients doesn't answer)"
        _ok, got, _ = T.qbit_check("qbit-remove-done", {"hash": "A"}, {}, {"tracked": None, "tracked_why": why})
        self.assertTrue(got.startswith(said), got)
        t = {"hash": "a", "name": "n", "category": "x", "progress": 1, "completion_on": 1, "amount_left": 0}
        rows = T.category_moves_plan({"torrents": {"a": t}, "clients": {}, "ok": True},
                                     T.category_moves_conf({"qbit_writes": {"category_moves": {"enabled": True, "rules": [
                                         {"from": "x", "to": "y"}]}}}), None, {"y": {}}, 10**9, tracked_why=why)
        self.assertTrue(rows and rows[0]["why"].startswith(said), rows)
        m = types.SimpleNamespace(c={"instances": {"tv": {"app": "sonarr"}}})
        for ask in (lambda w: T.arr_queue_ids({}, m, why=w),):
            got = []
            self.assertIsNone(ask(got))
            self.assertEqual(got, [("tv", "it can't be reached")])

    def test_a_long_queue_gets_longer_to_answer(self):
        """a slow app that answers 1,000 in 5 s needs 25 s for 5,000 in one answer: over the page's 20 s"""
        for n, start, want in ((10, 20, [20]), (1500, 20, [20, 60]), (5000, 20, [20, 120]), (1500, 300, [300, 300])):
            seen = []

            class Slow:
                timeout = start

                def get(self, path):
                    seen.append(self.timeout)
                    size = int(path.split("pageSize=")[1].split("&")[0])
                    return {"totalRecords": n, "records": [{"id": i} for i in range(min(n, size))]}
            cli = Slow()
            self.assertEqual(len(T.queue_read(cli, "radarr")["records"]), n)
            self.assertEqual((seen, cli.timeout), (want, start))

    def test_the_searchs_own_count_of_the_queue(self):
        """an empty answer from /queue/status is no "0 queued" either: the search waits"""
        for st, held in (({"totalCount": 0}, False), (None, True), ({}, True), ([], True)):
            a = arr(queue=[])
            real = a.get
            a.get = lambda p, st=st, real=real: st if p == "/queue/status" else real(p)
            with mock.patch.multiple(T, sab_guard=lambda *x: None, host_guards=lambda *x: [], budget_guard=lambda *x: None,
                                     cloudflare_guard=lambda *x: None):
                why = T.sweep_guards(types.SimpleNamespace(c={}), {"radarr": (a, "radarr", "5.0")}, {
                    "max_queue": 5, "health_guard": False, "command_guard": False, "root_free_guard": False, "pool_guard": False})
            self.assertEqual("cannot read radarr queue" in str(why), held, (st, why))

    def test_the_page_cap_reads_as_truncated(self):
        a = arr(queue=[F.qrec(i, f"M{i}") for i in range(1, 2501)])
        with mock.patch.object(T, "QUEUE_PAGES_MAX", 2):
            q = T.queue_read(a, "radarr")
            self.assertTrue(T.queue_truncated(q))
            self.assertIsNone(T.arr_queue_ids({"radarr": (a, "radarr", "5.0")}))
            failed = set()
            T.queued_targets({"radarr": (a, "radarr", "5.0")}, failed)
            self.assertEqual(failed, {"radarr"})

    def test_an_unmatched_download_counts_as_tracked(self):
        # qBittorrent's Remove with files asks "is an arr still waiting to import it?": an unmatched download is
        a = arr(queue=[dict(F.qrec(2, "Unmatched.2020", downloadId="ABCDEF"), movieId=None, movie=None)])
        tracked = T.arr_queue_ids({"radarr": (a, "radarr", "5.0")})
        self.assertIn("abcdef", tracked)
        ok, why, _ = T.qbit_check("qbit-remove-done", {"hash": "ABCDEF"}, {}, {"tracked": tracked})
        self.assertFalse(ok)
        self.assertIn("still has it in its queue", why)


class CutQueue(RV.Base):
    def setUp(self):
        RV.Base.setUp(self)
        self.model.c["queue_clean"] = {"min_hours": 0}
        T.write_json_atomic(T.state_path(self.model, "verified.json"), {
            "desired_hash": T.desired_hash(self.model), "instances": sorted(self.model.c["instances"])})

    run_clean = F.QueueClean.run_clean
    report = F.QueueClean.report

    def test_queue_clean_removes_nothing_from_a_cut_queue(self):
        self.radarr.queue = [F.blocked(i, "Caution: Found executable file with extension: '.exe'")
                             for i in range(1, 6)]
        with mock.patch.object(T, "QUEUE_PAGE", 2), mock.patch.object(T, "QUEUE_PAGES_MAX", 2):
            rc, out = self.run_clean(apply=True)
        self.assertEqual([w for w in self.radarr.writes if w[0] == "DELETE"], [], out)
        self.assertIn("more than this tool reads", out)
        self.assertTrue(all(r.get("held") and not r["act"] for r in self.report()["rows"]))
        rc, out = self.run_clean(apply=True)                                # read in full: removed
        self.assertEqual(len([w for w in self.radarr.writes if w[0] == "DELETE"]), 5, out)

    def test_queue_review_judges_nothing_from_a_cut_queue(self):
        self.radarr.queue = [F.qrec(i, f"M{i}") for i in range(1, 6)]
        with mock.patch.object(T, "QUEUE_PAGE", 2), mock.patch.object(T, "QUEUE_PAGES_MAX", 2), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(T.queue_review(self.model, "radarr", self.radarr, "radarr"), [])
        self.assertIn("nothing judged", out.getvalue())
        self.assertEqual(len(T.queue_review(self.model, "radarr", self.radarr, "radarr")), 5)


class SeedTargets(unittest.TestCase):
    snap = {"configured": True, "ok": True}
    ctx = {"private_indexers": {}}
    done = {"private": False, "progress": 1, "ratio": 0.1, "seeding_time": 60}

    def test_unreadable_indexers_keep_a_finished_torrent(self):
        class Down:
            def get(self, path):
                raise RuntimeError("HTTP 500")
        self.assertIsNone(T._seed_targets(Down()))
        why = T.torrent_keep_reason("Pub", self.done, self.snap, self.ctx, T.seed_targets_once(Down()))
        self.assertIn("seed target is unknown", why)

    def test_read_once_and_the_same_answer_every_time(self):
        calls = []

        class Up:
            def get(self, path):
                calls.append(path)
                return [{"name": "Pub", "fields": [{"name": "seedCriteria.seedRatio", "value": 1.0}]}]
        get = T.seed_targets_once(Up())
        self.assertEqual(get(), {"Pub": (1.0, None)})
        self.assertEqual(get(), {"Pub": (1.0, None)})        # a dict both times, not a list the second time
        self.assertEqual(calls, ["/indexer"])
        for _ in range(3):                                    # several finished torrents in one run
            self.assertEqual(T.torrent_keep_reason("Pub", self.done, self.snap, self.ctx, get),
                             "below the indexer's seed target")

    def test_a_name_no_indexer_has_isnt_one_without_a_goal(self):
        """1.2.11 (H3-2): the queue keeps the name of the grab"""
        class Up:
            def __init__(self, *ixs):
                self.ixs = list(ixs) if ixs != (None,) else None

            def get(self, path):
                return self.ixs
        goal, none = {"name": "Pub", "fields": [{"name": "seedCriteria.seedRatio", "value": 1.0}]}, {"name": "Plain", "fields": []}
        why = lambda name, *ixs: T.torrent_keep_reason(name, self.done, self.snap, self.ctx, T.seed_targets_once(Up(*ixs)))  # noqa: E731
        self.assertIn("no indexer called that now", why("Old", goal, none))
        self.assertIn("no indexer called that now", why("Old"))                         # none left at all
        for name in ("Plain", "", None):                                        # known, or no name: as before
            self.assertNotIn("seed target", why(name, goal, none))
        self.assertIn("not readable", why("Plain", None))                       # an answer that is no list
        get = T.seed_targets_once(Up(goal, none))
        self.assertEqual((get(), get.names), ({"Pub": (1.0, None)}, {"Pub", "Plain"}))    # the goals alone, as other callers read them


class Addresses(unittest.TestCase):
    def test_api_path_added_once(self):
        for url in ("http://radarr:7878", "http://radarr:7878/", "http://radarr:7878/api/v3",
                    "http://radarr:7878/api/v3/", "http://radarr:7878/API/V3"):
            self.assertEqual(T.api_base(url), "http://radarr:7878/api/v3", url)
        self.assertEqual(T.api_base("http://h/radarr/api/v3"), "http://h/radarr/api/v3")

    def test_ipv6_hosts_in_brackets(self):
        self.assertEqual(T.url_host("fd00::10"), "[fd00::10]")
        self.assertEqual(T.url_host("[fd00::10]"), "[fd00::10]")
        self.assertEqual(T.url_host("192.168.1.10"), "192.168.1.10")
        self.assertEqual(T.url_host("tower.lan"), "tower.lan")


class EmptyAnswers(unittest.TestCase):
    """1.2.1: a check that decides on a removal, a search or a write stops when an app answers with nothing (an empty body,
    null, {} or another shape). Only a real empty list means that there is nothing"""
    ODD = (None, {}, "", {"message": "x"}, ["x"], [None])

    def app(self, **recs):
        """an app that answers these pages; /health is health, and so on"""
        pages = {"/" + k.replace("__", "/"): v for k, v in recs.items()}
        return types.SimpleNamespace(get=lambda p: pages[p.split("?")[0]])

    def each(self, check, page, empty_is_fine=True, **rest):
        """check(app) for each odd answer of the page -> asserts that it gives a reason, and none for []"""
        for bad in self.ODD:
            with self.subTest(page=page, answer=bad):
                self.assertTrue(check(self.app(**dict(rest, **{page: bad}))))
        if empty_is_fine:
            self.assertFalse(check(self.app(**dict(rest, **{page: []}))))

    def test_the_upgrade_searchs_guards_wait(self):
        lib = lambda a: {"radarr": (a, "radarr", "5")}               # noqa: E731
        self.each(lambda a: T.health_guard(lib(a)), "health")
        self.each(lambda a: T.command_guard(lib(a)), "command")
        mm = {"minimumFreeSpaceWhenImporting": 100}
        self.each(lambda a: T.root_free_guard(lib(a)), "rootfolder", config__mediamanagement=mm)
        for bad in (None, {}, [], ""):
            with self.subTest(settings=bad):
                self.assertIn("cannot read radarr root folders", T.root_free_guard(lib(self.app(
                    rootfolder=[{"path": "/m", "freeSpace": 9e12}], config__mediamanagement=bad))))

    def test_the_upgrade_search_waits_without_a_whole_indexer_list(self):
        lib = lambda a: {"radarr": (a, "radarr", "5")}               # noqa: E731
        one = [{"id": 1, "name": "A", "enableAutomaticSearch": True}]
        self.each(lambda a: T.indexer_guard(lib(a)), "indexer", indexerstatus=[])
        self.each(lambda a: T.indexer_guard(lib(a)), "indexerstatus", indexer=one)

        def no_status(a):                                            # Radarr 6: 404, the health checks say it instead
            def get(p):
                if p == "/indexerstatus":
                    raise RuntimeError("HTTP 404")
                return a.get(p)
            return types.SimpleNamespace(get=get)
        self.each(lambda a: T.indexer_guard(lib(no_status(a))), "health", indexer=one)
        self.assertEqual(T.indexer_guard(lib(self.app(indexer={}))),
                         "cannot read radarr indexers (its answer to /indexer isn't a list)")

    def test_queue_cleaning_pauses_its_removals(self):
        self.each(T.dl_unhealthy, "health")

    def test_the_usenet_clients_answer_must_say_whether_it_is_paused(self):
        side = lambda d: lambda c: types.SimpleNamespace(get=lambda *a, **k: d)           # noqa: E731
        m = types.SimpleNamespace(c={"sab": {"url": "http://s"}})
        self.assertIsNone(T.sab_guard(m, {}, side({"queue": {"paused": False}})))
        for bad in (None, {}, {"queue": {}}, {"queue": None}, {"queue": []}):
            with self.subTest(sab=bad):
                self.assertIn("can't be read", T.sab_guard(m, {}, side(bad)))
        m = types.SimpleNamespace(c={"nzbget": {"url": "http://n"}})
        ng = lambda st: lambda c: types.SimpleNamespace(call=lambda x: st)                # noqa: E731
        self.assertIsNone(T.sab_guard(m, {}, make_nzbget=ng({"DownloadPaused": False})))
        for bad in (None, {}, [], ""):
            with self.subTest(nzbget=bad):
                self.assertIn("can't be read", T.sab_guard(m, {}, make_nzbget=ng(bad)))

    def test_the_library_check_before_files_are_deleted(self):
        """Remove with files, Tag obsolete and the quarantine: a library that reads as empty would own no file"""
        m = types.SimpleNamespace(c={"instances": {}, "storage": {"path_map": {"/m": "/here"}}})
        one = {"movie": [{"id": 1, "hasFile": True, "path": "/m/a"}], "moviefile": [{"id": 2, "movieId": 1, "path": "/m/a/a.mkv"}],
               "rootfolder": [{"path": "/m"}], "qualityprofile": [], "config__mediamanagement": {}}
        tv = {"series": [{"id": 1, "path": "/m/s"}], "episodefile": [{"id": 2, "path": "/m/s/e.mkv"}],
              "rootfolder": [{"path": "/m"}], "qualityprofile": [], "config__mediamanagement": {}}

        def why(app, full=True):
            return lambda a: T.qbit_library_guard(m, {"lib": (a, app, "5")}, {}, full)["why"]
        self.assertEqual((why("radarr")(self.app(**one)), why("sonarr")(self.app(**tv))), ("", ""))
        self.each(why("radarr"), "movie", **{k: v for k, v in one.items() if k != "movie"})
        self.each(why("radarr"), "moviefile", **{k: v for k, v in one.items() if k != "moviefile"})
        self.each(why("sonarr"), "episodefile", **{k: v for k, v in tv.items() if k != "episodefile"})
        two = {"a": (self.app(**one), "radarr", "5")}                # another library's root folder is known
        for app, full in (("radarr", True), ("radarr", False), ("lidarr", True)):
            for bad in self.ODD:
                b = self.app(**dict(one, rootfolder=bad))
                with self.subTest(app=app, full=full, roots=bad):
                    self.assertIn("b could not be read", T.qbit_library_guard(m, dict(two, b=(b, app, "5")), {}, full)["why"])

    def test_an_indexer_is_deleted_only_when_prowlarrs_definitions_were_read(self):
        ix = {"id": 7, "name": "Old", "definitionName": "old"}
        health = [{"source": "IndexerNoDefinitionCheck", "type": "warning",
                   "message": "Indexers have no definition and will not work: Old. Please remove"}]
        ask = lambda a: T._nodef_delete_ok(a, 7)[1]                  # noqa: E731
        self.assertEqual(ask(self.app(indexer=[ix], health=health, indexer__schema=[{"definitionName": "x"}])), "")
        self.each(ask, "indexer__schema", empty_is_fine=False, indexer=[ix], health=health)
        self.assertIn("came back empty", ask(self.app(indexer=[ix], health=health, indexer__schema=[])))


if __name__ == "__main__":
    unittest.main()
