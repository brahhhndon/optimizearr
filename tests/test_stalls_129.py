"""1.2.9 (132): stalled torrents, per indexer, beside the Minimum Seeders of each library. Offline, made-up names.
Run: python3 -m unittest discover -s tests -v"""
import datetime, json, os, sys, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

KEY = "made-up-key-0123456789"


class Arr:
    def __init__(self, seeders, fail=False):
        self.fail, self.asked = fail, []
        self.ix = [{"id": 1, "name": "Alpha (Prowlarr)", "protocol": "torrent", "fields": [
                       {"name": "apiKey", "value": KEY}, {"name": "minimumSeeders", "value": seeders}]},
                   {"id": 2, "name": "News", "protocol": "usenet", "fields": [{"name": "minimumSeeders", "value": 1}]},
                   {"id": 3, "name": "Beta", "protocol": "torrent", "fields": [{"name": "minimumSeeders", "value": True}]}]

    def get(self, path):
        self.asked.append(path)
        if self.fail:
            raise OSError("refused")
        return self.ix


def row(did, result, removed=None, indexer="Alpha", inst="radarr"):
    return dict({"did": did, "instance": inst, "indexer": indexer, "result": result}, **({"removed": removed} if removed else {}))


ROWS = [row("a", "removed", "stalled"), row("b", "removed", "metadata_stuck"), row("c", "removed", "fake"),
        row("d", "pending"), row("e", "pending"), row("f", "imported"), row("d", "pending", inst="sonarr"),
        row("g", "removed", "stalled", "News")]

def stuck(did, category="stalled", **kw):
    """a row of queue cleaning's report that has had its 3 strikes over 6 hours"""
    return dict({"instance": "radarr", "downloadId": did, "category": category, "strikes": 3, "strikes_need": 3, "hours_need": 6,
                 "first_seen": utc(6.5)}, **kw)


def utc(hours_ago):
    return (datetime.datetime.fromtimestamp(AT.timestamp(), datetime.timezone.utc)
            - datetime.timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


AT = datetime.datetime(2026, 12, 6, 6, 0)                        # the service's own time, as the report writes it
QUEUE = {"at": "2026-12-06T06:00:00", "removes": True, "qbit": {"configured": True, "ok": True, "connection_status": "connected"},
         "rows": [stuck("D"), stuck("E", "slow"), stuck("F"), "bad"]}


class Count(unittest.TestCase):
    def count(self, queue=QUEUE, **arrs):
        self.arrs = arrs or {"radarr": Arr(1), "sonarr": Arr(5)}
        with mock.patch.object(T, "read_json_quiet", return_value=queue), \
                mock.patch.object(T, "state_path", lambda m, *a: "/none"):
            return T.indexer_stalls(None, {n: (c, "radarr", "5") for n, c in self.arrs.items()}, ROWS)

    def test_the_counts(self):
        got = self.count()
        # d waits in radarr only, e is slow, f came in all the same, c was a fake
        self.assertEqual(got["Alpha"], {"seeders": {"radarr": 1, "sonarr": 5}, "grabs": 7, "removed": 2, "now": 1})

    def test_only_torrent_indexers_and_only_their_name_and_number(self):
        got = self.count()
        self.assertEqual(set(got), {"Alpha", "Beta"})
        self.assertEqual(got["Beta"]["seeders"], {})
        self.assertNotIn(KEY, json.dumps(got))
        self.assertEqual([a.asked for a in self.arrs.values()], [["/indexer"]] * 2)

    def test_a_library_that_does_not_answer_and_no_queue_report(self):
        got = self.count(queue=None, radarr=Arr(1, fail=True), sonarr=Arr(5))
        self.assertEqual((got["Alpha"]["seeders"], got["Alpha"]["now"]), ({"sonarr": 5}, None))

    def now(self, *rows, **report):
        return self.count(queue=dict(QUEUE, rows=list(rows), **report))["Alpha"]["now"]

    def test_only_one_that_had_all_its_strikes_and_hours(self):
        self.assertEqual(self.now(stuck("D"), stuck("E", "metadata_stuck")), 2)
        for r in (stuck("D", strikes=1), stuck("D", strikes=0, held="strikes frozen: qBittorrent is firewalled"),
                  stuck("D", first_seen=utc(5.5)), stuck("D", "low_availability"), stuck("D", first_seen=None),
                  stuck("D", strikes_need=0), stuck("D", strikes=None)):
            self.assertEqual(self.now(r), 0, r)

    def test_one_that_is_held_for_another_reason_still_is_stalled(self):
        for held in ("stays in the queue until it finishes", "quiet hours (23:00-07:00)", "ignored: download client x"):
            self.assertEqual(self.now(stuck("D", held=held)), 1, held)

    def test_one_removed_for_its_availability_was_still_loading(self):
        rows = [row("a", "removed", "low_availability")]
        with mock.patch.object(T, "read_json_quiet", return_value=QUEUE), mock.patch.object(T, "state_path", lambda m, *a: "/none"):
            got = T.indexer_stalls(None, {"radarr": (Arr(1), "radarr", "5")}, rows)
        self.assertEqual(got["Alpha"]["removed"], 0)

    def test_what_it_could_see(self):
        def see(rep, unread=()):
            with mock.patch.object(T, "read_json_quiet", return_value=rep), mock.patch.object(T, "state_path", lambda m, *a: "/none"), \
                    mock.patch.object(T, "libs_not_read", lambda m, also=(): sorted({"away"} | set(also))):
                return T.stalls_from(None, unread)
        self.assertEqual(see(QUEUE, ["radarr"]), {"at": QUEUE["at"], "removes": True, "client": "", "unread": ["away", "radarr"]})
        self.assertEqual(see(None)["at"], None)
        for qb, want in (({"configured": True, "ok": False, "why": "http://10.0.0.1"}, "unread"),
                         ({"configured": True, "ok": True, "connection_status": "firewalled"}, "firewalled"),
                         ({"configured": False}, "")):
            got = see(dict(QUEUE, qbit=qb))
            self.assertEqual(got["client"], want)
            self.assertNotIn("10.0.0.1", str(got))

    def test_a_failed_read_is_named(self):
        got = []
        with mock.patch.object(T, "read_json_quiet", return_value=QUEUE), mock.patch.object(T, "state_path", lambda m, *a: "/none"):
            T.indexer_stalls(None, {"radarr": (Arr(1, fail=True), "radarr", "5"), "sonarr": (Arr(1), "sonarr", "4")}, ROWS, got)
        self.assertEqual(got, ["radarr"])


class Page(unittest.TestCase):
    SEEN = {"at": "2026-12-06T06:00:00", "removes": True, "client": "", "unread": []}

    def html(self, *stalls, **src):
        return S.indexer_stalls_html([dict({"indexer": f"<Ix{i}>"}, **({"stalls": s} if s else {})) for i, s in enumerate(stalls)],
                                     dict(self.SEEN, **src))

    def test_the_worst_first(self):
        h = self.html({"seeders": {"radarr": 1, "sonarr": 1}, "grabs": 10, "removed": 1, "now": 0},
                      {"seeders": {"radarr": 1, "sonarr": 5}, "grabs": 20, "removed": 4, "now": 1}, None)
        self.assertIn("<td>&lt;Ix1&gt;</td><td class=num>20</td><td class=num>5 (25%)</td><td class=num>1</td>"
                      "<td>radarr 1, sonarr 5</td>", h)
        self.assertIn("<td class=num>1 (10%)</td><td class=num>0</td><td>1</td>", h)
        self.assertLess(h.index("Ix1"), h.index("Ix0"))
        self.assertNotIn("Ix2", h)

    def test_nothing_to_show(self):
        self.assertEqual(self.html(None), "")                    # an older report, or Usenet only
        self.assertIn("found no stalled torrent", self.html({"seeders": {}, "grabs": 3, "removed": 0, "now": 0}))

    def test_none_is_said_only_when_it_could_count(self):
        none = {"seeders": {}, "grabs": 3, "removed": 0, "now": 0}
        for src, says in (({"at": None}, "Queue cleaning hasn't run yet"), ({"removes": False}, "Queue cleaning only reports"),
                          ({"client": "unread"}, "The torrent client couldn't be read"), ({"client": "firewalled"}, "(firewalled)"),
                          ({"unread": ["son<arr"]}, "son&lt;arr couldn")):
            h = self.html(none, **src)
            self.assertIn(says.replace("'", "&#x27;") if "'" in says and says not in h else says, h)
            self.assertNotIn("found no stalled torrent", h)
        self.assertIn("<td class=num>-</td>", self.html(dict(none, removed=1, now=None), at=None))
        self.assertIn("Queue cleaning only reports", self.html(dict(none, now=1), removes=False))         # beside the table too

    def test_it_is_on_the_indexers_page(self):
        s = {"seeders": {"radarr": 1}, "grabs": 10, "removed": 1, "now": 0}
        h = S.render_scorecard({"at": "2026-12-01T00:00:00", "days": 30, "grabs": 10, "indexers": [
            {"indexer": "Alpha", "grabs": 10, "stalls": s}], "stalls_from": dict(self.SEEN, removes=False)})
        self.assertIn("id=ix-stalls", h)
        self.assertIn("Queue cleaning only reports", h)


class DamagedReport(unittest.TestCase):
    def test_wrong_typed_values_take_no_page_down(self):
        """an older fault too: one flag, Cloudflare list or group list of another type made Indexers answer 500"""
        ix = {"indexer": "Alpha", "protocol": "torrent", "grabs": 4,
              "stalls": {"removed": 1, "now": 1, "seeders": {"radarr": 1}}}
        for bad in (5, "x", {"a": 1}, [1]):
            rep = {"at": "2026-12-05T10:00:00", "days": 30, "grabs": 4, "indexers": [ix], "groups": bad,
                   "indexer_health": {"rows": [{"name": "Alpha", "flags": bad, "cloudflare": bad}], "cloudflare_unmatched": bad},
                   "lq_candidates": bad, "stalls_from": {"at": "2026-12-05T10:00:00", "client": bad, "removes": bad, "unread": bad}}
            page = S.render_scorecard(rep)
            self.assertIn("Stalled torrents", page if isinstance(page, str) else page.decode())


if __name__ == "__main__":
    unittest.main()
