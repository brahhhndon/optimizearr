"""1.0.8 test review M14: the small helpers that decide a gate or a button, tested on their own with tables: the
relabel-real gate's file list (realow_shown), its button (realow_gate, realow_on_row, realow_no_button), the stored
group it takes (realow_group_ok, both copies), the dub and no-subtitle checks, the arr-history lookup that names the
release a file came from, and the Full width cookie. Offline."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_page_routes as PR  # noqa: E402


class RealowShown(unittest.TestCase):
    GOOD = "radarr:12:dubbed:Edge2020"

    def test_good_rows(self):
        self.assertEqual(S.realow_shown([self.GOOD]), {self.GOOD})
        self.assertEqual(S.realow_shown([self.GOOD, self.GOOD]), {self.GOOD})            # a repeat is one file
        self.assertEqual(S.realow_shown(["radarr-4k:7:no-subtitle:Grp.x+1"]), {"radarr-4k:7:no-subtitle:Grp.x+1"})

    def test_refused_rows(self):
        bad = ["", "radarr:12:dubbed", "radarr:0:dubbed:Edge", "radarr:012:dubbed:Edge", "radarr:12:dubbed:Edge\n",
               "radarr:12:small:Edge", "radarr:12:first-track:Edge", "radarr:12:dubbed:-Edge", "radarr:12:dubbed:",
               "radarr:12:dubbed:" + "a" * 61, "radarr:12:dubbed:Ed ge", "../x:12:dubbed:Edge", "radarr:-1:dubbed:Edge",
               "radarr:12345678901:dubbed:Edge", "radarr:12:DUBBED:Edge", "radarr:1:dubbed:Edge:extra", ":1:dubbed:E",
               "radarr:12:dubbed:Edge;rm", "radarr:١٢:dubbed:Edge"]
        for v in bad:
            with self.assertRaises(ValueError, msg=repr(v)):
                S.realow_shown([v])
            with self.assertRaises(ValueError, msg=repr(v)):
                S.realow_shown([self.GOOD, v])                                           # one bad row refuses all

    def test_none_empty_and_too_many(self):
        for vals in (None, [], (), [None], [""]):
            with self.assertRaises(ValueError, msg=vals):
                S.realow_shown(vals)
        ok = [f"radarr:{i}:dubbed:Edge" for i in range(1, S.REALLOW_MAX + 1)]
        self.assertEqual(len(S.realow_shown(ok)), S.REALLOW_MAX)
        with self.assertRaises(ValueError):
            S.realow_shown(ok + ["radarr:999:dubbed:Edge"])
        with self.assertRaises(ValueError) as cm:
            S.realow_shown([])
        self.assertIn("nothing was changed", str(cm.exception))

    def test_the_page_and_the_tool_use_one_rule(self):
        self.assertIs(S.REALLOW_MAX, T.REALLOW_MAX)
        for v in ("radarr:12:dubbed:Edge2020", "radarr:12:no-subtitle:X", "x:y:dubbed:z"):
            self.assertIsNone(T.REALLOW_FILE_RX.match(v)) if v.startswith("x:") else self.assertTrue(
                T.REALLOW_FILE_RX.match(v), v)
        self.assertEqual(S.realow_shown(["radarr:12:no-subtitle:X"]), {"radarr:12:no-subtitle:X"})
        with self.assertRaises(ValueError):
            S.realow_shown(["x:y:dubbed:z"])


class RealowGroupOk(unittest.TestCase):
    def test_the_page_copy(self):
        for g in ("Edge2020", "ab", "A.b_c+d-e", "x" * 60):
            self.assertTrue(S.realow_group_ok(g) or g.upper() in S.LEGACY_GROUPS, g)
        for g in ("", None, " ", "LEGACY265", "legacy264", "LEGACYREPLACE", "-x", "a b", "a/b", "x" * 61,
                  "a;b", "é"):
            self.assertFalse(S.realow_group_ok(g), repr(g))
        self.assertTrue(S.realow_group_ok("  Edge2020 "))                               # stripped, as the tool does

    def test_the_tool_copy_agrees_on_the_shared_cases(self):
        class M:
            d = {"legacy_labels": {"a": ["x", "LEGACY265"]}}
            c = {}
        m = M()
        for g in ("Edge2020", "LEGACY265", "legacy265", "", None, "a b", "-x"):
            self.assertEqual(T.realow_group_ok(m, g), S.realow_group_ok(g), g)
        self.assertFalse(T.realow_group_ok(m, "LEGACY265"))
        self.assertFalse(T.realow_group_ok(m, "legacy265"))
        self.assertTrue(T.realow_group_ok(m, "Edge2020"))


class RealowButton(unittest.TestCase):
    def test_gate_for_one_and_many_files(self):
        g = S.realow_gate("dubbed:radarr:5", 1)
        self.assertEqual((g["action"], g["fields"], g["after"]), (S.REALLOW_POST, {"id": "dubbed:radarr:5"}, True))
        self.assertEqual(g["label"], S.REALLOW_BUTTON["dubbed"][0])
        self.assertEqual(S.realow_gate("dubbed:radarr:5", 3)["label"], "Let the upgrade search replace these 3 dubs…")
        # a Foreign-language row says "another copy", never "dub"
        s1, s4 = S.realow_gate("subs:radarr:5", 1), S.realow_gate("subs:radarr:5", 4)
        self.assertNotIn("dub", s1["label"].lower())
        self.assertIn("4", s4["label"])
        self.assertNotIn("{", s4["label"])
        for k in (0, 2, 50):                                                            # never a raw placeholder
            self.assertNotIn("{k}", S.realow_gate("x", k)["label"])

    def test_no_button_sentence(self):
        self.assertIn("No Let the upgrade search replace… button here: it is a Read only library.",
                      S.realow_no_button("it is a Read only library"))
        for why in (None, "", 0):
            self.assertIn("this library is not changed here", S.realow_no_button(why))
        self.assertTrue(S.realow_no_button("x").startswith(" "))                       # appended to a fix sentence
        self.assertTrue(S.realow_no_button("x").endswith("."))

    def row(self, **kw):
        return dict({"id": "dubbed:radarr:5", "fix": "Find another copy."}, **kw)

    def test_on_row_with_a_button(self):
        it = self.row()
        S.realow_on_row(it, {"ok": True, "files": [1, 2]}, [1, 2], " MORE")
        self.assertEqual(it["gate"]["label"], "Let the upgrade search replace these 2 dubs…")
        self.assertTrue(it["fix"].endswith(" MORE"))
        self.assertEqual(it["why"][0], S.SUB_CHECK_LINE)

    def test_on_row_without_a_button_says_why_and_never_adds_a_gate(self):
        it = self.row()
        S.realow_on_row(it, {"ok": False, "files": [1], "lib_ok": False, "why": "Read only library"}, [1], " MORE")
        self.assertNotIn("gate", it)
        self.assertNotIn("MORE", it["fix"])
        self.assertIn("Read only library", it["fix"])
        # lib fine but no file can be changed: no button and nothing extra said about the library
        it = self.row()
        S.realow_on_row(it, {"ok": False, "files": [1], "lib_ok": True, "why": "x"}, [1], " MORE")
        self.assertNotIn("gate", it)
        self.assertEqual(it["fix"], "Find another copy.")
        # no files at all: nothing said
        it = self.row()
        S.realow_on_row(it, {"ok": False, "files": [], "lib_ok": False}, [], " MORE")
        self.assertNotIn("gate", it)
        self.assertEqual(it["fix"], "Find another copy.")

    def test_on_row_from_an_old_report_or_no_result(self):
        it = self.row()
        S.realow_on_row(it, {"ok": True, "files": [1]}, None, " MORE")                 # a pre-1.0.8 report: no files
        self.assertNotIn("gate", it)
        self.assertIn(S.SUB_FILES_OLD, it["why"])
        it = self.row()
        S.realow_on_row(it, None, [1], " MORE")
        self.assertNotIn("gate", it)
        self.assertEqual(it["why"], [S.SUB_CHECK_LINE])
        for junk in (None, 5, "x", []):
            S.realow_on_row(junk, {"ok": True, "files": [1]}, [1], " MORE")           # no exception, nothing to change

    def test_on_row_with_a_junk_why_list(self):
        it = self.row(why="a string, not a list")
        S.realow_on_row(it, None, [1], "")
        self.assertEqual(it["why"][0], S.SUB_CHECK_LINE)
        self.assertTrue(all(isinstance(x, str) for x in it["why"]))


class FakeCli:
    def __init__(self, hist):
        self.hist, self.paths = hist, []

    def get(self, path):
        self.paths.append(path)
        if isinstance(self.hist, Exception):
            raise self.hist
        return self.hist


FILE = {"id": 12, "path": "/m/Film (2020)/Film.mkv"}


def imported(did="ABC", movie=1, path=FILE["path"]):
    return {"eventType": "downloadFolderImported", "movieId": movie, "downloadId": did, "data": {"importedPath": path}}


def grabbed(did="abc", title="Film.2020.x265-Edge", proto="torrent", date="2020-01-01"):
    return {"eventType": "grabbed", "downloadId": did, "sourceTitle": title, "date": date, "data": {"protocol": proto}}


class OwnGrabRelease(unittest.TestCase):
    def own(self, hist, **kw):
        return T.own_grab_release(FakeCli(hist), kw.get("app", "radarr"), kw.get("item", 1), kw.get("f", FILE),
                                  kw.get("eps"))

    def test_the_release_is_named(self):
        self.assertEqual(self.own([imported(), grabbed()]), {"release": "Film.2020.x265-Edge", "blocked": False,
                                                              "usenet": False})
        self.assertEqual(self.own({"records": [imported(), grabbed()]})["release"], "Film.2020.x265-Edge")  # paged shape
        self.assertEqual(self.own([imported(), grabbed(date="2020-01-01"), grabbed(title="Newer", date="2021-01-01")])
                         ["release"], "Newer")                                           # the latest grab of that id
        self.assertEqual(len(self.own([imported(), grabbed(title="x" * 400)])["release"]), 300)

    def test_numeric_event_types_and_the_blocklist(self):
        h = [dict(imported(), eventType=3), dict(grabbed(), eventType=1),
             {"eventType": 4, "downloadId": "abc"}]
        self.assertTrue(self.own(h)["blocked"])
        self.assertTrue(self.own([imported(), grabbed(), {"eventType": "downloadFailed", "downloadId": "ABC"}])["blocked"])
        self.assertFalse(self.own([imported(), grabbed(), {"eventType": "downloadFailed", "downloadId": "other"}])["blocked"])

    def test_usenet_is_told_by_protocol_or_id(self):
        self.assertTrue(self.own([imported(), grabbed(proto="usenet")])["usenet"])
        self.assertTrue(self.own([imported(), grabbed(proto="1")])["usenet"])
        self.assertTrue(self.own([imported("SABnzbd_nzo_x"), grabbed("SABnzbd_nzo_x", proto="")])["usenet"])
        self.assertFalse(self.own([imported(), grabbed(proto="torrent")])["usenet"])

    def test_history_that_does_not_say_gives_none(self):
        for hist in (RuntimeError("HTTP 500"), None, [], {}, "junk", [None, 5, "x"], {"records": None},
                     [imported()],                                                    # an import with no grab
                     [grabbed()],                                                     # a grab with no import
                     [imported(did=""), grabbed(did="")],                             # no download id to join on
                     [imported(), grabbed(title="  ")],                               # a grab naming nothing
                     [imported("A"), imported("B", path=FILE["path"]), grabbed("a"), grabbed("b")],   # two ids: unsure
                     [imported(movie=2), grabbed()],                                  # another movie's import
                     [imported(path="/m/other/Other.mkv"), grabbed()]):
            self.assertIsNone(self.own(hist), hist)

    def test_a_file_found_by_name_when_the_path_moved(self):
        f = {"id": 12, "path": "/new/place/Film.mkv"}
        self.assertEqual(self.own([imported(path="/old/place/Film.mkv"), grabbed()], f=f)["release"],
                         "Film.2020.x265-Edge")
        self.assertIsNone(self.own([imported(path="/old/place/Other.mkv"), grabbed()], f=f))
        self.assertIsNone(self.own([imported(), grabbed()], f={"id": 12}))             # a file with no path or name

    def test_sonarr_matches_by_the_files_episodes(self):
        h = [{"eventType": "downloadFolderImported", "episodeId": 70, "downloadId": "ABC",
              "data": {"importedPath": FILE["path"]}}, grabbed()]
        self.assertEqual(self.own(h, app="sonarr", eps=[{"id": 70, "episodeFileId": 12}])["release"],
                         "Film.2020.x265-Edge")
        self.assertIsNone(self.own(h, app="sonarr", eps=[{"id": 70, "episodeFileId": 99}]))
        self.assertIsNone(self.own(h, app="sonarr", eps=None))
        self.assertIsNone(self.own(h, app="sonarr", eps=[None, "x", 5]))

    def test_reads_only_and_asks_the_right_path(self):
        c = FakeCli([])
        T.own_grab_release(c, "radarr", 7, FILE)
        T.own_grab_release(c, "sonarr", 8, FILE)
        self.assertEqual(c.paths, ["/history/movie?movieId=7", "/history/series?seriesId=8"])


class WordedChecks(unittest.TestCase):
    DUB_ITEM = {"originalLanguage": {"name": "English"}}
    FOREIGN = {"originalLanguage": {"name": "Japanese"}}

    @staticmethod
    def f(audio, subs=None):
        mi = {"audioLanguages": audio, "audioCodec": "AAC"}
        if subs:
            mi["subtitles"] = subs
        return {"mediaInfo": mi}

    def test_dub_problem(self):
        self.assertEqual(T.dub_problem(self.f("German"), self.DUB_ITEM, ["English"]),
                         "original English, but the audio is german")
        for f, item, wanted in ((self.f("English"), self.DUB_ITEM, ["English"]),         # audio is wanted
                                (self.f("German"), self.FOREIGN, ["English"]),           # original is not wanted: not a dub
                                (self.f("German"), {}, ["English"]),                    # no original language known
                                (self.f("German"), {"originalLanguage": {"name": "Unknown"}}, ["English"]),
                                (self.f("German"), {"originalLanguage": None}, ["English"]),
                                (self.f("German"), self.DUB_ITEM, []),                  # nothing wanted
                                ({}, self.DUB_ITEM, ["English"]),                       # nothing known about the audio
                                (None, None, [])):
            self.assertIsNone(T.dub_problem(f, item, wanted), (f, item, wanted))
        # subtitles never change it
        self.assertIsNotNone(T.dub_problem(self.f("German", "English"), self.DUB_ITEM, ["English"]))

    def test_nosub_problem(self):
        self.assertEqual(T.nosub_problem(self.f("Japanese"), self.FOREIGN, ["English"]),
                         "original Japanese; audio japanese; no subtitle in English in the file")
        self.assertIn("English/French", T.nosub_problem(self.f("Japanese"), self.FOREIGN, ["English", "French"]))
        for f, item, wanted in ((self.f("Japanese", "English"), self.FOREIGN, ["English"]),   # a subtitle is there
                                (self.f("English"), self.FOREIGN, ["English"]),               # wanted audio is there
                                (self.f("Japanese"), self.DUB_ITEM, ["English"]),             # original is wanted: dub
                                (self.f("Japanese"), {}, ["English"]),
                                (self.f("Japanese"), {"originalLanguage": {"name": "Any"}}, ["English"]),
                                (None, None, ["English"])                                ):
            self.assertIsNone(T.nosub_problem(f, item, wanted), (f, item, wanted))

    def test_the_two_checks_never_both_hold(self):
        for audio in ("German", "Japanese", "English", ""):
            for item in (self.DUB_ITEM, self.FOREIGN, {}):
                f = self.f(audio)
                self.assertFalse(T.dub_problem(f, item, ["English"]) and T.nosub_problem(f, item, ["English"]))


class RealowSidecar(unittest.TestCase):
    def test_no_bazarr_for_the_library_is_false(self):
        class M:
            c = {}
            d = {}
        self.assertIs(T.realow_sidecar(M(), "radarr", "radarr", {"id": 1}, {}, {"english"}, {}), False)

    def test_a_cached_answer_is_used_without_asking_again(self):
        class M:
            c = {"bazarr": {"url": "http://x", "api_key_env": "K", "instances": ["radarr"]}}
            d = {}
        T.REALLOW_BAZARR = None
        cache = {("radarr", 1): ("radarr", {"english"})}
        self.assertTrue(T.realow_sidecar(M(), "radarr", "radarr", {"id": 1}, {}, {"english"}, cache))
        cache = {("radarr", 1): ("radarr", {"french"})}
        self.assertFalse(T.realow_sidecar(M(), "radarr", "radarr", {"id": 1}, {}, {"english"}, cache))


class WidthCookie(unittest.TestCase):
    def test_values(self):
        full = S.width_cookie("full")
        self.assertTrue(full.startswith(f"{S.WIDE_COOKIE}=1;"))
        self.assertIn("Max-Age=31536000", full)
        self.assertIn("SameSite=Strict", full)
        self.assertNotIn("Secure", full)
        self.assertTrue(S.width_cookie("full", https=True).endswith("; Secure"))
        off = S.width_cookie("normal")
        self.assertTrue(off.startswith(f"{S.WIDE_COOKIE}=;"))
        self.assertIn("Max-Age=0", off)
        self.assertTrue(S.width_cookie("normal", True).endswith("; Secure"))

    def test_anything_but_full_clears_it_and_nothing_is_echoed(self):
        for want in ("9999", "-1", "1e3", "\r\nSet-Cookie: x=1", "FULL", "full ", "", None, 1, ["full"], "full\n"):
            c = S.width_cookie(want)
            self.assertIn("Max-Age=0", c, repr(want))
            self.assertNotIn("\n", c)
            self.assertNotIn("\r", c)
            self.assertNotIn("Set-Cookie", c)
            self.assertNotIn("x=1", c)

    def test_the_cookie_is_read_back_exactly(self):
        self.assertTrue(S.cookie_wide("a=b; oa_wide=1; c=d"))
        self.assertTrue(S.cookie_wide("oa_wide=1"))
        for c in ("oa_wide=", "oa_wide=11", "xoa_wide=1", "oa_wide=0", "", None, "oa_wide=1x"):
            self.assertFalse(S.cookie_wide(c), c)

    def test_the_field_marks_the_current_choice(self):
        self.assertIn("<option value=full selected>", S.width_field(True))
        self.assertIn("<option value=normal selected>", S.width_field(False))
        self.assertEqual(S.width_field(True).count(" selected"), 1)
        self.assertEqual(S.width_field(None).count(" selected"), 1)


class WidthRoute(PR.Base):
    def test_post_sets_only_the_two_values(self):
        code, _, h = self.post(S.WIDTH_POST, {"width": "full"})
        self.assertEqual(code, 303)
        self.assertEqual(h["Set-Cookie"], S.width_cookie("full"))
        code, _, h = self.post(S.WIDTH_POST, {"width": "normal"})
        self.assertEqual(h["Set-Cookie"], S.width_cookie("normal"))
        for bad in ("9999", "-1", "1e3", "FULL", "", "full\r\nSet-Cookie: a=b", "%0d%0a"):
            code, body, h = self.post(S.WIDTH_POST, {"width": bad})
            self.assertEqual(code, 400, repr(bad))
            self.assertNotIn("Set-Cookie", h, repr(bad))
        code, _, h = self.post(S.WIDTH_POST, {})
        self.assertEqual(code, 400)

    def test_post_needs_the_same_origin_and_a_login(self):
        code, _, h = self.post(S.WIDTH_POST, {"width": "full"}, headers={})
        self.assertIn(code, (302, 303, 401, 403))
        self.assertNotIn("oa_wide=1", h.get("Set-Cookie", ""))


if __name__ == "__main__":
    unittest.main()
