"""Group 3 integrity-scan: decode the start and the end with ffmpeg, harmless stderr lines, per-track data from the
same ffprobe call (the default audio track for import-check, image-only subtitles, Dolby Vision profile), and
following a replacement after Delete & search. Read-only. Offline. Run: python3 -m unittest discover -s tests -v"""
import json, os, subprocess, sys, tempfile, shutil, time, unittest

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
