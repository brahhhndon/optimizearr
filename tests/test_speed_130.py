"""1.3.0: slow pages and jobs. Every answer is the one it was, only sooner or with less read. Offline."""
import json, os, sys, threading, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import test_adversarial as RV  # noqa: E402
import test_file_only_penalty as FO  # noqa: E402
from test_side_by_side_129 import Counted  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"made up" * 9


class Meets(Counted):
    """holds the paths `when` names until as many others are asked: in turn, they never are and the read fails"""
    def get(self, path):
        met = self._when(path)
        if met:
            met.wait(20)
        return super().get(path)


def meets(cli, when, seen=None):
    c = Meets(cli, [] if seen is None else seen)
    c.__dict__["_when"] = when
    return c


class TitlePage(RV.Base):
    def ask(self, name, item, when):
        seen = []
        self.clients = {name: (meets(self.clients[name][0], when, seen), *self.clients[name][1:])}
        with mock.patch.object(T, "connect", lambda m, only=None: self.clients):
            rc, out = self.run_cmd(T.cmd_title_info, instance=name, item=item, why_not=False)
        self.assertEqual(rc, 0, out)
        return json.loads(out.strip().splitlines()[-1]), seen

    def test_a_movies_file_and_poster_do_not_wait_for_its_title(self):
        met = threading.Barrier(3)
        self.radarr.poster_bytes = lambda item: met.wait(20) is not None and JPEG
        got, seen = self.ask("radarr", 1, lambda p: met if p.startswith(("/movie/", "/moviefile")) else None)
        self.assertEqual((got["title"], [f["id"] for f in got["files"]], got["poster"]), ("Fast Five", [11], True))
        self.assertIsInstance(got["reads"]["poster"], (int, float))
        self.assertEqual(len(seen), len(set(seen)))

    def test_a_series_files_still_wait_for_how_many_there_are(self):
        got, seen = self.ask("sonarr", 1, lambda p: None)
        self.assertEqual([f["id"] for f in got["files"]], [21, 22])
        self.assertLess(seen.index("/series/1"), seen.index("/episodefile?seriesId=1"))

    def test_an_id_the_app_does_not_have_ends_as_before(self):
        with self.assertRaises(T.Abort) as e:
            self.run_cmd(T.cmd_title_info, instance="radarr", item=999, why_not=False)
        self.assertIn("no movie with id 999", str(e.exception))


class SideBySide(RV.Base):
    def test_explain_asks_every_library_at_once_and_says_the_same(self):
        title = "Movie.2019.1080p.BluRay.x265-Prof"
        answer = {"customFormats": [], "customFormatScore": 0, "parsedMovieInfo": {"releaseGroup": "Prof"}}
        two = {n: self.clients[n] for n in ("radarr", "sonarr")}

        def run(when, names):
            asked = []

            class Parses(Meets):
                def get(self, path):
                    if not path.startswith("/parse"):
                        return super().get(path)
                    met = self._when(path)
                    if met:
                        met.wait(20)
                    asked.append(path)
                    return answer
            clients = {}
            for n, c in two.items():
                clients[n] = (Parses(c[0], []), *c[1:])
                clients[n][0].__dict__["_when"] = when
            with mock.patch.object(T, "connect", lambda *a, **k: clients):
                rc, out = self.run_cmd(T.cmd_explain, title=names, json=True, offline=False, fixtures=False, titles_file=None)
            self.assertEqual((rc, len(asked)), (0, 2 * len(names)))              # each name once for each library
            return json.loads(out.strip().splitlines()[-1])
        met = threading.Barrier(2)
        side = run(lambda p: met, [title])
        with mock.patch.object(T._ReadOnce, "ahead", lambda *a: None):         # in turn, as before
            self.assertEqual(run(lambda p: None, [title]), side)
        self.assertEqual([r["instance"] for r in side["instances"]], ["radarr", "sonarr"])
        self.assertEqual(len(run(lambda p: None, [title, "Other.2020.1080p.WEB-DL.x264-NTb"])["results"]), 2)

    def usage(self, client, names):
        self.model.c["connection"] = {"method": "local"}
        disc = {n: (f"http://{n}/api/v3", "k") for n in names if n != "gone"}
        with mock.patch.object(T, "discover", lambda m: disc), mock.patch.object(T, "Client", client), \
                mock.patch.object(T, "_status_v3_or_v1", lambda b, k, n: (b, {"appName": "Radarr"})):
            rc, out = self.run_cmd(T.cmd_profile_usage, names=",".join(names))
        self.assertEqual(rc, 0)
        return json.loads(out.strip().splitlines()[-1])["libraries"]

    def test_the_setup_wizard_reads_the_libraries_side_by_side(self):
        met, names = threading.Barrier(T.LISTS_AT_ONCE), [f"lib{i}" for i in range(T.LISTS_AT_ONCE * 2)]

        class C:
            def __init__(self, base, key, app, n, *a, **k):
                self.n = n

            def get(self, path):
                if path == "/qualityprofile":
                    return [{"id": 1, "name": "HD-1080p", "formatItems": []}]
                met.wait(20)
                return [{"id": 1, "qualityProfileId": 1}] * (1 + int(self.n[3:]))
        got = self.usage(C, names)
        self.assertEqual(list(got), names)                                     # in the order asked, whoever answered first
        self.assertEqual([r["profiles"][0]["titles"] for r in got.values()], list(range(1, len(names) + 1)))
        self.assertEqual({r["error"] for r in got.values()}, {None})

    def test_one_that_does_not_answer_hides_no_other(self):
        class C:
            def __init__(self, base, key, app, n, *a, **k):
                self.n = n

            def get(self, path):
                if self.n == "lib1":
                    raise RuntimeError("HTTP 500")
                return [{"id": 1, "name": "HD-1080p", "formatItems": [], "qualityProfileId": 1}]
        got = self.usage(C, ["lib0", "lib1", "gone"])
        self.assertEqual((got["lib0"]["error"], got["lib1"]["error"]), (None, "HTTP 500"))
        self.assertIn("not found", got["gone"]["error"])
        self.assertEqual(got["lib1"]["profiles"], [])


class ReadOnlyAudit(RV.Base):
    """the audit of a Read only library reads its titles, profiles and files once for all it says"""

    def setUp(self):
        super().setUp()
        FO.mp4_wrap(self.radarr)
        for n in ("radarr", "sonarr"):
            self.model.c["instances"][n]["mode"] = "protect"
        self.seen = {n: [] for n in self.clients}
        self.broken = set()
        broken = self.broken

        class Breaks(Counted):
            def get(self, path):
                got = super().get(path)
                if (path.split("?")[0], self._seen.count(path)) in broken:
                    raise RuntimeError("HTTP 500")
                return got
        self.clients = {n: (Breaks(c[0], self.seen[n]), *c[1:]) for n, c in self.clients.items()}

    def audit(self):
        for s in self.seen.values():
            s.clear()
        rc, out = self.run_cmd(T.cmd_audit)
        self.assertEqual(rc, 0, out)
        kept = []
        for f in (T.FILE_ONLY_FILE, T.MONITOR_REVIEW_FILE):
            with open(T.state_path(self.model, f)) as fh:
                kept.append(json.load(fh)["instances"])
        lines = [x for x in out.splitlines() if not x.startswith(("report:", "# arrtool audit"))]
        return lines, kept

    def test_each_file_is_read_once(self):
        lines, kept = self.audit()
        for n in ("radarr", "sonarr"):
            files = [p for p in self.seen[n] if p.startswith(("/moviefile", "/episodefile", "/movie", "/series"))]
            self.assertEqual(len(files), len(set(files)), files)
            self.assertEqual(self.seen[n].count("/qualityprofile"), 1)
        self.assertEqual([r["title"] for r in kept[0]["radarr"]["rows"]], ["Fast Five"])
        self.assertIn("radarr", kept[1])
        text = "\n".join(lines)
        self.assertLess(text.index("scored down by a file-only format"), text.index("monitor review"))

    def test_a_failed_read_is_read_again_by_each_check_as_before(self):
        want = self.audit()
        self.broken.update({("/movie", 1), ("/series", 1)})
        self.assertEqual(self.audit(), want)
        self.assertGreater(self.seen["radarr"].count("/movie"), 1)

    def test_files_the_first_check_did_not_get_are_read_by_the_second(self):
        want = self.audit()
        self.broken.add(("/moviefile", 1))
        lines, kept = self.audit()
        self.assertEqual(kept[0], want[1][0])                                 # the file-only rows are all there
        self.assertIn("error", kept[1]["radarr"])
        self.assertIn("monitor review: not checked", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
