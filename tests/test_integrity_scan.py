"""Group 3 integrity-scan: decode the start and the end with ffmpeg, harmless stderr lines, per-track data from the
same ffprobe call (the default audio track for import-check, image-only subtitles, Dolby Vision profile), and
following a replacement after Delete & search. Read-only. Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, subprocess, sys, tempfile, shutil, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402

PROBE = {"format": {"duration": "100"}, "streams": [
    {"codec_type": "video", "codec_name": "hevc",
     "side_data_list": [{"side_data_type": "DOVI configuration record", "dv_profile": 5, "el_present_flag": 0,
                         "dv_bl_signal_compatibility_id": 0}]},
    {"codec_type": "audio", "tags": {"language": "jpn"}, "disposition": {"default": 0}},
    {"codec_type": "audio", "tags": {"language": "eng"}, "disposition": {"default": 1}},
    {"codec_type": "subtitle", "codec_name": "hdmv_pgs_subtitle", "tags": {"language": "eng"},
     "disposition": {"default": 0, "forced": 1}}]}


def runner(probe_out=None, probe_err="", head_err="", tail_err="", calls=None):
    def run(args, **kw):
        if calls is not None:
            calls.append(args)
        assert isinstance(args, list) and kw.get("timeout") and "env" in kw
        if args[0].endswith("ffprobe"):
            return subprocess.CompletedProcess(args, 0, json.dumps(probe_out or PROBE), probe_err)
        err = tail_err if "-sseof" in args else head_err
        return subprocess.CompletedProcess(args, 0, "", err)
    return run


class Tracks(unittest.TestCase):
    def test_from_show_streams(self):
        t = T.stream_tracks(PROBE)
        self.assertEqual(t["audio"], [{"lang": "jpn", "default": False}, {"lang": "eng", "default": True}])
        self.assertEqual(t["subs"][0]["image_only"], True)
        self.assertTrue(t["subs"][0]["forced"])
        self.assertEqual(t["dv"], {"profile": 5, "el": False, "bl_compat": 0})
        self.assertEqual(T.default_audio_lang(t), "eng")
        self.assertIsNone(T.default_audio_lang({"audio": [{"lang": "eng", "default": False}]}))

    def test_probe_keeps_tracks(self):
        r = T.ffprobe_file("ffprobe", "/x.mkv", 60, run=runner())
        self.assertTrue(r["ok"])
        self.assertEqual(T.default_audio_lang(r["tracks"]), "eng")

    def test_harmless_lines_are_not_failures(self):
        r = T.ffprobe_file("ffprobe", "/x.mkv", 60, run=runner(probe_err="[hevc @ 0x1] Unknown DOVI RPU type\n"))
        self.assertTrue(r["ok"], r)
        r = T.ffprobe_file("ffprobe", "/x.mkv", 60, run=runner(
            probe_err="Unknown DOVI RPU\n[matroska @ 0x2] Read error at pos. 12345\n"))
        self.assertEqual((r["ok"], r["kind"]), (False, "decode_errors"))
        self.assertIn("Read error", r["error"])


class Decode(unittest.TestCase):
    def test_head_and_tail_argv(self):
        calls = []
        self.assertEqual(T.ffmpeg_decode("ffmpeg", "/x.mkv", 30, 60, runner(calls=calls)), ("", ""))
        head, tail = calls
        self.assertEqual(head[:7], ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file"])
        self.assertEqual(head[-7:], ["-i", "/x.mkv", "-t", "30", "-f", "null", "-"])
        self.assertLess(head.index("-i"), head.index("-t"))
        self.assertLess(tail.index("-sseof"), tail.index("-i"))
        self.assertEqual(tail[tail.index("-sseof") + 1], "-30")
        self.assertEqual(tail[-3:], ["-f", "null", "-"])

    def test_cut_short_end_fails(self):
        k, why = T.ffmpeg_decode("ffmpeg", "/x.mkv", 30, 60, runner(tail_err="[matroska] Truncated packet\n"))
        self.assertEqual(k, "decode_errors")
        self.assertIn("the end fails to decode", why)

    def test_timeout_is_not_corruption(self):
        def slow(args, **kw):
            raise subprocess.TimeoutExpired(args, kw.get("timeout"))
        self.assertEqual(T.ffmpeg_decode("ffmpeg", "/x", 30, 5, slow)[0], "timeout")
        self.assertNotIn("timeout", T.INTEGRITY_FAIL_KINDS)

    def test_config(self):
        self.assertEqual(T.integrity_conf_errors({"integrity_scan": {"decode_seconds": 30}}), [])
        self.assertTrue(T.integrity_conf_errors({"integrity_scan": {"decode_seconds": 9999}}))
        self.assertEqual(T.INTEGRITY_DEFAULTS["decode_seconds"], 0)


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.p = os.path.join(self.tmp, "Movie.mkv")
        with open(self.p, "wb") as fh:
            fh.write(b"x" * 10)
        self.per = {"radarr": {"app": "radarr", "files": [({"id": 1, "title": "Movie"}, {"id": 7, "path": "/m/Movie.mkv"})]}}
        self.pm = {"/m": self.tmp}

    def conf(self, **kw):
        return dict(T.INTEGRITY_DEFAULTS, **kw)

    def test_decode_runs_when_ffmpeg_present(self):
        calls = []
        rep, cache = T.integrity_scan(self.per, self.pm, {}, "ffprobe", self.conf(decode_seconds=20, _ffmpeg="ffmpeg"),
                                      runner(calls=calls))
        self.assertEqual(len(calls), 3)
        self.assertEqual(cache[self.p]["decoded"], 20)
        # cached and decoded: not run again
        calls.clear()
        T.integrity_scan(self.per, self.pm, cache, "ffprobe", self.conf(decode_seconds=20, _ffmpeg="ffmpeg"),
                         runner(calls=calls))
        self.assertEqual(calls, [])

    def test_older_cache_is_decoded_once_turned_on(self):
        rep, cache = T.integrity_scan(self.per, self.pm, {}, "ffprobe", self.conf(), runner())
        calls = []
        T.integrity_scan(self.per, self.pm, cache, "ffprobe", self.conf(decode_seconds=20, _ffmpeg="ffmpeg"),
                         runner(calls=calls))
        self.assertEqual(len(calls), 3)

    def test_no_ffmpeg_says_so(self):
        rep, _ = T.integrity_scan(self.per, self.pm, {}, "ffprobe", self.conf(decode_seconds=20, _ffmpeg=None),
                                  runner())
        self.assertIn("ffmpeg is not installed", " ".join(rep["notes"]))

    def test_tracks_summary(self):
        rep, _ = T.integrity_scan(self.per, self.pm, {}, "ffprobe", self.conf(), runner())
        self.assertEqual(rep["tracks"]["image_subs_only"], 1)
        self.assertEqual(rep["tracks"]["dv_profiles"], {"5": 1})
        self.assertEqual(rep["tracks"]["dv_no_fallback"], [self.p])

    def test_follow_replacement(self):
        # one follow-up mechanism (integrity_followups): a copy that fails the decode sample is cached with its title,
        # Delete & search removes it, and a good replacement closes the follow-up as "ok"
        conf = self.conf(decode_seconds=30, _ffmpeg="ffmpeg")
        bad = runner(tail_err="Error while decoding stream #0:0: Invalid data found when processing input\n")
        rep, cache = T.integrity_scan(self.per, self.pm, {}, "ffprobe", conf, bad, now_ts=1000)
        self.assertEqual(len(rep["failures"]), 1)
        self.assertEqual(cache[self.p]["ref"]["item"], 1)
        os.remove(self.p)
        p2 = os.path.join(self.tmp, "Movie.v2.mkv")
        with open(p2, "wb") as fh:
            fh.write(b"y" * 11)
        per = {"radarr": {"app": "radarr", "files": [({"id": 1, "title": "Movie"}, {"id": 8, "path": "/m/Movie.v2.mkv"})]}}
        idx = {}
        waiting, done = T.integrity_followups(cache, {}, {}, {"radarr"}, {}, 1500)
        self.assertEqual(list(waiting), ["radarr|1|"])
        rep, cache2 = T.integrity_scan(per, self.pm, cache, "ffprobe", conf, runner(), now_ts=2000,
                                       followups=waiting, index=idx)
        waiting2, done2 = T.integrity_followups(cache, cache2, idx, {"radarr"}, waiting, 2000)
        self.assertEqual(waiting2, {})
        self.assertEqual([x["result"] for x in done2], ["ok"])
        self.assertNotIn("_follow", rep)
        self.assertNotIn("replaced_ok", rep)


NO_VIDEO = "Invalid data found when processing input"


class CouldNotCheck(unittest.TestCase):
    """1.3.0: a file that couldn't be checked waits behind the ones never tried; a week goes by without asking for known files"""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.now, self.seen = 10 ** 9, []

    def files(self, n):
        out = []
        for i in range(n):                     # f0 is the newest
            p = os.path.join(self.tmp, f"f{i}.mkv")
            with open(p, "wb") as fh:
                fh.write(b"x" * 10)
            os.utime(p, (self.now - i * 60,) * 2)
            out.append(({"id": i + 1, "title": f"F{i}"}, {"id": i + 1, "path": f"/m/f{i}.mkv", "size": 10,
                                                           "dateAdded": f"2020-01-01T00:{59 - i:02d}:00Z"}))
        return {"radarr": {"app": "radarr", "files": out}}

    def runner(self, bad, err=NO_VIDEO):
        def run(args, **kw):
            name = os.path.basename(args[-1])
            self.seen.append(name)
            if name in bad:
                return subprocess.CompletedProcess(args, 1, "", err)
            return subprocess.CompletedProcess(args, 0, json.dumps(PROBE), "")
        return run

    def night(self, per, cache, state, bad, budget=10, hours=24, err=NO_VIDEO):
        self.now += hours * 3600
        self.seen = []
        return T.integrity_scan(per, {"/m": self.tmp}, cache, "ffprobe", dict(T.INTEGRITY_DEFAULTS, files_per_run=budget),
                                self.runner(bad, err), now_ts=self.now, state=state, index={})

    def test_the_scan_moves_on_past_files_that_cannot_be_opened(self):
        per, bad, state = self.files(30), {f"f{i}.mkv" for i in range(10)}, {}
        rep, cache = self.night(per, {}, state, bad)
        self.assertEqual((rep["scanned"], len(rep["unchecked"]), len(cache)), (10, 10, 0))
        rep, cache = self.night(per, cache, state, bad)
        self.assertEqual((len(cache), len(set(self.seen) & bad)), (9, 1))       # a tenth of the run goes to the old ones
        self.assertEqual(len(rep["unchecked"]), 10)                             # those not tried this time are still named
        rep, cache = self.night(per, cache, state, bad)
        rep, cache = self.night(per, cache, state, bad)
        self.assertEqual((len(cache), rep["left"]), (20, 2))                    # what the others leave goes to them too
        # the longest ago comes first, and a changed file counts as never tried
        with open(os.path.join(self.tmp, "f3.mkv"), "wb") as fh:
            fh.write(b"y" * 20)
        rep, cache = self.night(per, cache, state, bad - {"f3.mkv"}, budget=2)
        self.assertEqual(self.seen[0], "f3.mkv")
        self.assertNotIn(os.path.join(self.tmp, "f3.mkv"), state["tries"])

    def test_two_nights_are_two_nights(self):
        per, bad, state = self.files(1), {"f0.mkv"}, {}
        nights = lambda **kw: self.night(per, {}, state, bad, **kw)[0]["unchecked"][0]["nights"]  # noqa: E731
        self.assertEqual([nights(), nights(hours=1), nights()], [1, 1, 2])
        self.assertEqual(nights(err="Input/output error"), 0)                   # a disk that fails says nothing about the file
        self.assertEqual(nights(err="Permission denied"), 0)
        self.assertEqual(nights(), 1)
        real = open

        def shut(p, *a, **kw):
            if str(p).endswith("f0.mkv"):
                raise PermissionError(13, "no")
            return real(p, *a, **kw)
        with mock.patch("builtins.open", shut):
            self.assertEqual(nights(), 0)                                       # nor does one this app can't read itself
        self.assertNotIn("probe_failed", T.INTEGRITY_FAIL_KINDS)

    def test_known_files_are_asked_for_once_a_week(self):
        per, state, asked, real = self.files(5), {}, [], os.stat

        def stat(p, *a, **kw):
            if str(p).endswith(".mkv"):
                asked.append(os.path.basename(p))
            return real(p, *a, **kw)
        with mock.patch.object(T.os, "stat", stat):
            rep, cache = self.night(per, {}, state, ())
            asked.clear()
            rep, cache = self.night(per, cache, state, ())
            self.assertEqual((asked, len(cache), rep["per_library"]["radarr"]["checked"]), ([], 5, 5))
            per["radarr"]["files"][2][1]["size"] = 11                           # the app has another file there now
            self.night(per, cache, state, ())
            self.assertEqual(asked, ["f2.mkv"])
            asked.clear()
            self.night(per, cache, state, (), hours=24 * 8)
            self.assertEqual(len(asked), 5)

    def test_an_empty_mount_is_still_noticed(self):
        per, state = self.files(4), {}
        rep, cache = self.night(per, {}, state, ("f1.mkv",))
        full = state["full"]["radarr"]
        for i in range(4):
            os.rename(os.path.join(self.tmp, f"f{i}.mkv"), self.tmp + f"-f{i}")
            self.addCleanup(os.remove, self.tmp + f"-f{i}")
        rep, cache2 = self.night(per, cache, state, ())
        self.assertIn("folder not readable", " ".join(rep["notes"]))
        self.assertEqual((cache2, state["full"]["radarr"], len(state["tries"])), (cache, full, 1))


class OldFilesAgain(unittest.TestCase):
    """1.3.0 (M2-3): once every file was checked, a few of those read longest ago are read again and compared by samples"""
    setUp, files, runner = CouldNotCheck.setUp, CouldNotCheck.files, CouldNotCheck.runner

    def night(self, per, cache, state, bad=(), budget=10, days=1, again=3, **kw):
        self.now += days * 86400
        self.seen = []
        return T.integrity_scan(per, {"/m": self.tmp}, cache, "ffprobe", dict(T.INTEGRITY_DEFAULTS, files_per_run=budget,
                                recheck_per_run=again), self.runner(bad), now_ts=self.now, state=state, index={}, **kw)

    def damage(self, name, data=b"z" * 10):
        p = os.path.join(self.tmp, name)
        st = os.stat(p)
        with open(p, "wb") as fh:
            fh.write(data)
        os.utime(p, (st.st_atime, st.st_mtime))
        return p

    def test_off_by_default_and_only_after_the_first_pass(self):
        self.assertEqual(T.INTEGRITY_DEFAULTS["recheck_per_run"], 0)
        per, state = self.files(12), {}
        rep, cache = self.night(per, {}, state, again=0)
        rep, cache = self.night(per, cache, state, again=0)
        rep, cache = self.night(per, cache, state, again=0, days=30)
        self.assertEqual((self.seen, rep["reread"]), ([], 0))
        self.assertNotIn("fp", next(iter(cache.values())))
        per, state = self.files(12), {}
        rep, cache = self.night(per, {}, state)
        rep, cache = self.night(per, cache, state, days=30, budget=2)       # two files never checked: all of a run of 2
        self.assertEqual((sorted(self.seen), rep["reread"], rep["scanned"]), (["f10.mkv", "f11.mkv"], 0, 2))
        rep, cache = self.night(per, cache, state, budget=2)                # never more than files_per_run
        self.assertEqual((rep["reread"], rep["scanned"], rep["left"], rep["per_library"]["radarr"]["checked"]), (2, 0, 0, 12))
        rep, cache = self.night(per, cache, state)
        self.assertEqual(self.seen, ["f2.mkv", "f3.mkv", "f4.mkv"])         # the longest ago, a week at least
        for _ in range(3):
            rep, cache = self.night(per, cache, state)
        self.assertEqual(rep["reread"], 0)

    def test_other_bytes_with_the_same_size_and_date(self):
        per, state = self.files(2), {}
        rep, cache = self.night(per, {}, state)
        p = self.damage("f1.mkv")
        rep, cache = self.night(per, cache, state, days=8)
        self.assertEqual([(x["path"], x["kind"], x["title"], x["at"]) for x in rep["changed"]], [(p, "changed", "F1", self.now)])
        self.assertEqual((rep["failures"], rep["unchecked"], cache[p]["ok"]), ([], [], True))
        at = self.now
        rep, cache = self.night(per, cache, state)                          # it stays listed in between
        self.assertEqual([x["at"] for x in rep["changed"]], [at])
        self.damage("f1.mkv", b"x" * 10)                                    # it reads as before again
        rep, cache = self.night(per, cache, state, days=8)
        self.assertEqual(rep["changed"], [])

    def test_a_file_that_fails_now_is_a_failure(self):
        per, state = self.files(1), {}
        rep, cache = self.night(per, {}, state)

        def run(args, **kw):
            return subprocess.CompletedProcess(args, 0, json.dumps(PROBE), "[h264] error while decoding MB 1 2")
        self.now += 8 * 86400
        rep, cache = T.integrity_scan(per, {"/m": self.tmp}, cache, "ffprobe", dict(T.INTEGRITY_DEFAULTS, recheck_per_run=1), run,
                                      now_ts=self.now, state=state)
        self.assertEqual([x["kind"] for x in rep["failures"]], ["decode_errors"])
        self.assertEqual(cache[os.path.join(self.tmp, "f0.mkv")]["ref"]["item"], 1)

    def test_one_that_cannot_be_read_now_keeps_its_result_and_makes_room(self):
        per, state = self.files(2), {}
        rep, cache = self.night(per, {}, state)
        rep, cache = self.night(per, cache, state, bad={"f0.mkv"}, again=1, days=8)
        self.assertEqual((self.seen, len(cache), rep["failures"], rep["changed"]), (["f0.mkv"], 2, [], []))
        rep, cache = self.night(per, cache, state, bad={"f0.mkv"}, again=1)
        self.assertEqual(self.seen, ["f1.mkv"])

    def test_another_file_in_its_place_is_not_damage(self):
        per, state = self.files(1), {}
        rep, cache = self.night(per, {}, state)
        p = os.path.join(self.tmp, "f0.mkv")
        real = T.ffprobe_file

        def probe(*a, **kw):                                                # replaced while the run goes on
            with open(p, "wb") as fh:
                fh.write(b"new" * 9)
            return real(*a, **kw)
        with mock.patch.object(T, "ffprobe_file", probe):
            rep, cache = self.night(per, cache, state, days=8)
        self.assertEqual((rep["changed"], cache[p]["key"].split(":")[0]), ([], "27"))

    def test_samples(self):
        p = os.path.join(self.tmp, "big")
        with open(p, "wb") as fh:
            fh.write(bytes(range(256)) * 40000)
        size = os.path.getsize(p)
        was = T.integrity_samples(p, size)
        self.assertEqual(T.integrity_samples(p, size), was)
        for at in (0, size - 1):
            with open(p, "r+b") as fh:
                fh.seek(at)
                b = fh.read(1)
                fh.seek(at)
                fh.write(bytes([b[0] ^ 1]))
            now = T.integrity_samples(p, size)
            self.assertNotEqual(now, was)
            was = now
        self.assertIsNone(T.integrity_samples(p + "-none", 5))


class DefaultTrack(unittest.TestCase):
    def f(self, langs):
        return {"mediaInfo": {"audioLanguages": langs}}

    def test_default_flag_beats_track_order(self):
        it = {"originalLanguage": {"name": "English"}}
        f = self.f("jpn/eng")
        self.assertIn("first audio track", T.language_problem(f, it) or "")
        self.assertIsNone(T.language_problem(f, it, default_lang="eng"))
        self.assertIn("default audio track is jpn", T.language_problem(self.f("eng/jpn"), it, default_lang="jpn"))

    def test_probed_tracks_lookup(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        m = type("M", (), {})()
        m.c = {"storage": {"path_map": {"/m": "/local"}}}
        m.state_dir = tmp
        T.write_json_atomic(os.path.join(tmp, T.INTEGRITY_CACHE),
                            {"/local/A.mkv": {"key": "123:9", "ok": True, "tracks": {"audio": [{"lang": "eng", "default": True}]}}})
        look = T.probed_tracks(m)
        self.assertEqual(T.default_audio_lang(look({}, {"path": "/m/A.mkv", "size": 123})), "eng")
        self.assertIsNone(look({}, {"path": "/m/A.mkv", "size": 999}))          # replaced since: not used


if __name__ == "__main__":
    unittest.main()
