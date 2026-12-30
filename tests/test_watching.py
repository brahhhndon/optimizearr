"""sweep.wait_while_watching (1.3.0, I5-7; docs/upgrade-search.md): off unless true, the upgrade search and the integrity scan wait
while a movie or an episode plays. It only ever makes them wait. Made-up names."""
import json, os, shutil, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

ON, T0 = {"wait_while_watching": True}, 1_800_000_000


def plex(*rows):
    return {"size": len(rows), "Metadata": [dict({"type": k, "title": "Made Up"}, **({} if s is None else {"Player": {"state": s}}))
                                            for k, s in rows]}


class Watching(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        self.model = types.SimpleNamespace(c={"plex": {"url": "http://plex:1"}, "jellyfin": {"url": "http://jf:1"}}, state_dir=d)
        self.plex, self.jf, self.asked = plex(), [], []
        me = self

        class Client:
            def __init__(self, *a):
                self.kind = "plex" if len(a) == 1 else a[0]
                me.asked.append((self.kind, a[-1].get("timeout")))

            def get(self, path, **kw):
                got = me.plex if self.kind == "plex" else me.jf
                if isinstance(got, Exception):
                    raise got
                return got
        for name in ("PlexClient", "MediaServerClient"):
            p = mock.patch.object(T, name, Client)
            p.start()
            self.addCleanup(p.stop)

    def saved(self):
        return T.read_json_quiet(T.state_path(self.model, T.WATCHING_FILE))

    def test_off_asks_nothing(self):
        self.plex = plex(("movie", "playing"))
        for sw in ({}, {"wait_while_watching": False}, {"wait_while_watching": "yes"}, None):
            self.assertIsNone(T.watching_guard(self.model, sw))
        self.assertEqual((self.asked, self.saved()), ([], None))

    def test_only_what_plays_counts(self):
        self.plex = plex(("movie", "playing"), ("episode", "buffering"), ("movie", "paused"), ("track", "playing"), ("movie", None))
        it = lambda k, paused=False: {"NowPlayingItem": {"Type": k}, "PlayState": {"IsPaused": paused}}         # noqa: E731
        self.jf = [it("Episode"), it("Movie", True), it("Audio"), {"UserId": "x"}]
        self.assertEqual(T.streams_playing(self.model), 3)
        self.assertEqual(self.asked, [("plex", 5), ("jellyfin", 5)])
        self.assertEqual(T.watching_guard(self.model, ON, T0), "3 streams playing (sweep.wait_while_watching)")

    def test_a_server_that_doesnt_answer_holds_nothing(self):
        for bad in (RuntimeError("down"), T.Abort("no token"), OSError("x"), None, "x", {"Metadata": "x"}, {"Metadata": [3]}, 7):
            with self.subTest(bad):
                self.plex = self.jf = bad
                self.assertIsNone(T.watching_guard(self.model, ON, T0))
        self.jf = [{"NowPlayingItem": {"Type": "Movie"}}]                  # the other server is still asked
        self.assertIsNotNone(T.watching_guard(self.model, ON, T0))

    def test_four_hours_at_most(self):
        self.plex = plex(("movie", "playing"))
        look = lambda mins: T.watching_guard(self.model, ON, T0 + mins * 60)                                    # noqa: E731
        self.assertTrue(all(look(m) for m in range(0, 240, 20)))
        self.assertEqual([look(m) for m in (240, 250, 300)], [None] * 3)
        self.plex = plex()
        self.assertIsNone(look(310))
        self.assertEqual(self.saved(), {})
        self.plex = plex(("movie", "playing"))
        self.assertIsNotNone(look(320))                                    # somebody else, later: a new wait
        self.assertIsNotNone(look(320 + 300))                              # not looked at for hours: a new wait
        slow = dict(ON, pause=7200)                                        # the search looks once a batch: every two hours is no gap
        at = [T.watching_guard(self.model, slow, T0 + 2_000_000 + h * 3600) for h in (0, 2, 4, 6, 8)]
        self.assertEqual([bool(x) for x in at], [True, True, False, False, False])
        self.assertIsNotNone(look(-500))                                   # a clock set back is no four hours
        with open(T.state_path(self.model, T.WATCHING_FILE), "w") as fh:
            json.dump({"since": "x", "seen": None}, fh)
        self.assertIsNotNone(look(900))

    def test_the_search_asks_it(self):
        self.plex = plex(("movie", "playing"))
        self.assertIn("1 stream playing", T.sweep_guards(self.model, {}, dict(ON, max_queue=25), {}))

    def test_the_file_check_waits_for_part_of_its_time(self):
        t = [0.0]
        clock, sleep = (lambda: t[0]), (lambda s: t.__setitem__(0, t[0] + s))
        self.model.c["sweep"] = {}
        self.assertIsNone(T.watching_hold(self.model, 600))
        self.model.c["sweep"] = ON
        hold = T.watching_hold(self.model, 600, clock, sleep)
        with mock.patch("builtins.print"), mock.patch.object(T, "watching_guard", lambda m, sw: t[0] < 120 and "1 stream playing"):
            hold()
            self.assertEqual(t[0], 120)
        with mock.patch("builtins.print"), mock.patch.object(T, "watching_guard", lambda m, sw: "1 stream playing"):
            hold()
            self.assertEqual(t[0], 120)                                    # it looks every five minutes only
            t[0] += T.WATCHING_LOOK
            hold()
            self.assertEqual(t[0], 120 + T.WATCHING_LOOK + 480)            # 600 seconds in the whole run
            t[0] += T.WATCHING_LOOK
            hold()
            self.assertEqual(t[0], 120 + 2 * T.WATCHING_LOOK + 480)

    def test_the_scan_calls_it_before_each_file(self):
        d, calls = self.model.state_dir, []
        files = []
        for i in range(3):
            p = os.path.join(d, f"Made Up {i}.mkv")
            with open(p, "w") as fh:
                fh.write("x")
            files.append(({"id": i, "title": "Made Up", "path": d}, {"id": i, "path": p}))
        with mock.patch.object(T, "ffprobe_file", lambda *a: calls.append("file") or {"ok": True, "kind": None, "error": None}):
            rep, _c = T.integrity_scan({"radarr": {"app": "radarr", "files": files}}, {"/": "/"}, {}, "ffprobe",
                                       dict(T.INTEGRITY_DEFAULTS), hold=lambda: calls.append("hold"))
        self.assertEqual((rep["scanned"], calls), (3, ["hold", "file"] * 3))

    def test_the_config(self):
        for ok in (None, True, False):
            T.sweep_extras_check({"sweep": {"wait_while_watching": ok}})
        for bad in (1, 0, "yes", [True]):
            with self.subTest(bad), self.assertRaises(T.Abort):
                T.sweep_extras_check({"sweep": {"wait_while_watching": bad}})
        self.assertIn("wait_while_watching", T.KNOWN_SWEEP_KEYS)


class Page(unittest.TestCase):
    def test_the_wait_in_words(self):
        for n in ("1 stream", "12 streams"):
            why = f"{n} playing (sweep.wait_while_watching)"
            word, said, _d = S.sweep_reason_words("waiting", why)
            self.assertEqual((word, S.guard_of(why)), ("people watching",) * 2)
            self.assertIn(f"({n} playing)", said)
        self.assertIn(word, S.SWEEP_NORMAL_WAITS)
        self.assertIn(word, S.SWEEP_STATE_WORDS)

    def test_the_tick(self):
        K = "wait_while_watching"
        self.assertNotIn("name=sw_wait_while_watching checked", S.sweep_pace_cell({}))
        self.assertIn("name=sw_wait_while_watching checked", S.sweep_pace_cell(ON))
        form = lambda sw, **f: S.sweep_pace_form(f, {"sweep": sw})                                             # noqa: E731
        self.assertEqual(form({}, sw_ww_shown="1", sw_wait_while_watching="on"), ON)
        self.assertEqual(form(ON, sw_ww_shown="1"), {K: None})
        self.assertEqual([form(ON), form({K: False}, sw_ww_shown="1"), form(ON, sw_ww_shown="1", sw_wait_while_watching="on")], [{}] * 3)
        self.assertEqual(S.schedule_saved_words({"sweep": {}}, {"sweep": ON}),
                         ["upgrade search and file check: wait while people are watching on"])
        self.assertEqual(S.schedule_changed_job({"sweep": ON}, {"sweep": {}}), "sweep")
        self.assertIn("sweep." + K, S.form_config_paths("<input type=hidden name=section value=schedule>"))


if __name__ == "__main__":
    unittest.main()
