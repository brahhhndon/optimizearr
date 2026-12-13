"""Paths added in 1.0.2 that no test called directly: "Keep all of these" on a library with nothing to keep or
formats already kept, zero_formats beside delete_cfs, the Mode select's value, the typed host argument, finding
lists, refusal words, a format choice written into a library's config, the x265 size line, the login probe, and the
Remove… key list and the kept typed card. Offline. Run: python3 -m unittest discover -s tests -v"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_page_routes as PR  # noqa: E402
import test_integration as I  # noqa: E402


class KeepAll(PR.Base):
    def tiered(self):
        return next(n for n, i in self.file()["instances"].items() if i.get("mode") == "tiered")

    def keep_all(self, foreign, kept=()):
        inst = self.tiered()
        self.svc.cfg["instances"][inst]["keep_formats"] = list(kept)
        plan = {"libraries": [], "foreign": [{"instance": inst, "name": n, "profiles": [["HD", 100]]}
                                             for n in foreign]}
        with mock.patch.object(S.Service, "plan_details", lambda s: plan):
            return self.post(S.FMTKEEP_POST, {"instance": inst, "choice": "keep", "all": "1", "confirmed": "1"})

    def staged(self):
        return [e for e in self.svc.pending_edits() if e.get("kind") == "fmtkeep"]

    def test_with_no_foreign_formats_it_says_so_and_stages_nothing(self):
        code, _, h = self.keep_all([])
        self.assertEqual(code, 303)
        self.assertIn("error=", h["Location"])
        self.assertIn("nothing left to keep", self.flash(h))
        self.assertEqual(self.staged(), [])

    def test_a_format_kept_already_is_not_staged_again(self):
        code, _, h = self.keep_all(["Alpha", "Beta"], kept=["Alpha"])
        self.assertIn("msg=", h["Location"])
        self.assertEqual([e["key"] for e in self.staged()], ["Beta"])
        self.assertIn("1 format choice", self.flash(h))

    def test_when_all_are_kept_already_it_says_so(self):
        code, _, h = self.keep_all(["Alpha"], kept=["Alpha"])
        self.assertIn("error=", h["Location"])
        self.assertEqual(self.staged(), [])


class ZeroAndDelete(unittest.TestCase):
    def load(self, **over):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(I.CONFIG) as fh:
            c = json.load(fh)
        name = next(n for n, i in c["instances"].items() if i.get("mode") == "tiered")
        c["instances"][name].update(copy.deepcopy(over))
        p = os.path.join(d, "instances.json")
        with open(p, "w") as fh:
            json.dump(c, fh)
        return T.Model(config_path=p, overlay_path=os.path.join(d, "o.json"), need_overlay=False)

    def test_a_format_in_both_zero_formats_and_delete_cfs_is_refused(self):
        with self.assertRaises(T.Abort) as cm:
            self.load(zero_formats=["Old"], delete_cfs=["Old"])
        self.assertIn("both zero_formats and delete_cfs", str(cm.exception))
        self.load(zero_formats=["Old"], delete_cfs=["Other"])           # different formats are fine

    def test_keep_beside_zero_or_delete_is_still_refused(self):
        for over, words in (({"keep_formats": ["A"], "zero_formats": ["A"]}, "keep_formats and zero_formats"),
                            ({"keep_formats": ["A"], "delete_cfs": ["A"]}, "keep_formats and delete_cfs")):
            with self.assertRaises(T.Abort) as cm:
                self.load(**over)
            self.assertIn(words, str(cm.exception))


class SmallHelpers(unittest.TestCase):
    def test_host_args_passes_only_a_plain_host(self):
        self.assertEqual(S.host_args("192.168.1.20"), ["--host", "192.168.1.20"])
        self.assertEqual(S.host_args("tower.local"), ["--host", "tower.local"])
        for bad in ("", None, 5, "a b", "x;rm", "-h", "--host", "a/b", "http://x", "a" * 300, "bad\n"):
            self.assertEqual(S.host_args(bad), [], repr(bad))

    def test_parse_kind_value(self):
        ladders = {"standard": ["t1"]}
        self.assertEqual(S.parse_kind_value("protect", ladders), ("protect", None, None))
        self.assertEqual(S.parse_kind_value("addon", ladders), ("addon", None, None))
        self.assertEqual(S.parse_kind_value("tiered:standard", ladders), ("tiered", "standard", None))
        self.assertEqual(S.parse_kind_value("addon:uhd", ladders), ("addon", None, "uhd"))
        self.assertEqual(S.parse_kind_value("addon:anime", ladders), ("addon", None, "anime"))
        for bad in ("tiered:nope", "tiered", "addon:other", "", None, "PROTECT"):
            self.assertIsNone(S.parse_kind_value(bad, ladders), repr(bad))

    def test_split_top_commas_keeps_brackets_whole(self):
        self.assertEqual(S.split_top_commas("a (x, y), b"), ["a (x, y)", "b"])
        self.assertEqual(S.split_top_commas("a, b [1, 2], c {k, v}"), ["a", "b [1, 2]", "c {k, v}"])
        self.assertEqual(S.split_top_commas("one"), ["one"])
        self.assertEqual(S.split_top_commas("a,b"), ["a,b"])                  # only ", " splits
        self.assertEqual(S.split_top_commas("a), b"), ["a)", "b"])            # a stray closer doesn't go negative

    def test_finding_msg_html_lists_a_run_of_names_and_escapes(self):
        h = S.finding_msg_html("Indexers unavailable: A (Prowlarr), B (Prowlarr), C <b>, D")
        self.assertIn("Indexers unavailable:<ul class=alist>", h)
        self.assertEqual(h.count("<li>"), 4)
        self.assertIn("C &lt;b&gt;", h)
        self.assertNotIn("<b>", h)
        self.assertEqual(S.finding_msg_html("Short: a, b"), "Short: a, b")      # under the list threshold
        self.assertEqual(S.finding_msg_html("no colon here, a, b, c, d"), "no colon here, a, b, c, d")
        many = "Names: " + ", ".join(f"n{i}" for i in range(35))
        h = S.finding_msg_html(many)
        self.assertEqual(h.count("<li>"), 30)
        self.assertIn("and 5 more", h)
        self.assertEqual(S.finding_msg_html("A: b\nc, d, e, f"), "A: b\nc, d, e, f")   # a multi-line message stays one

    def test_refusal_parts_gives_a_sentence_and_the_exact_error(self):
        plain, exact = S.refusal_parts("  something odd happened  ")
        self.assertTrue(plain)
        self.assertIn("something odd happened", exact + plain)
        for text in ("", None):
            plain, exact = S.refusal_parts(text)
            self.assertIsInstance(plain, str)
        for rx, words in S.REFUSAL_WORDS[:5]:                  # a known refusal gives its words and the exact text
            probe = next((t for t in (rx.pattern.replace("\\", ""),) if rx.search(t)), None)
            if probe:
                self.assertEqual(S.refusal_parts(probe), (words, probe))

    def test_materialize_fmtkeep_moves_a_name_between_the_two_lists(self):
        ic = {"keep_formats": ["A"], "zero_formats": ["B"]}
        S.materialize_fmtkeep(ic, {"key": "B", "choice": "keep"})
        self.assertEqual(ic, {"keep_formats": ["A", "B"]})
        S.materialize_fmtkeep(ic, {"key": "A", "choice": "zero"})
        self.assertEqual(ic, {"keep_formats": ["B"], "zero_formats": ["A"]})
        S.materialize_fmtkeep(ic, {"key": "B", "choice": "later"})
        S.materialize_fmtkeep(ic, {"key": "A", "choice": "later"})
        self.assertEqual(ic, {})                                              # empty lists are dropped
        ic = {"keep_formats": "junk"}                                         # a list of another shape is replaced
        S.materialize_fmtkeep(ic, {"key": "C", "choice": "keep"})
        self.assertEqual(ic, {"keep_formats": ["C"]})

    def test_x265_size_limit_is_the_low_bitrate_line_in_mb_a_minute(self):
        self.assertAlmostEqual(T.x265_size_limit({"lo_gbh": 3}), 50.0)
        self.assertAlmostEqual(T.x265_size_limit({"lo_gbh": "6"}), 100.0)
        d = {"lo_gbh": 3, "size_floor": {"names": ["Bluray-1080p"]}}
        self.assertTrue(T.size_min_refuses_x265(d, "Bluray-1080p", 50.8))
        self.assertFalse(T.size_min_refuses_x265(d, "Bluray-1080p", 50.0))
        self.assertFalse(T.size_min_refuses_x265(d, "HDTV-720p", 90))

    def test_detect_login(self):
        for status, want in ((401, True), (403, True), (200, False), (500, None), (302, None)):
            self.assertIs(T.detect_login(lambda u, s=status: (s, b""), "http://x/api"), want, status)

        def boom(u):
            raise OSError("down")
        self.assertIsNone(T.detect_login(boom, "http://x/api"))


class KeysAndTyped(PR.Base):
    def test_block_keys_going_names_only_keys_the_config_stops_using(self):
        cfg = self.svc.cfg
        cfg["sab"] = {"url": "http://192.168.1.20:8080", "api_key_env": "SAB_TEST_KEY"}
        self.svc.save_key("SAB_TEST_KEY", "k" * 32)
        self.assertEqual(self.svc.block_keys_going("sab", lambda c: c.pop("sab")), ["SAB_TEST_KEY"])
        self.assertEqual(self.svc.block_keys_going("sab", lambda c: c["sab"].update(url="http://x:1")), [])
        self.assertEqual(self.svc.block_keys_going("nzbget", lambda c: c.pop("nzbget", None)), [])
        cfg["sab"]["api_key_env"] = "SAB_OTHER"
        self.assertEqual(self.svc.block_keys_going("sab", lambda c: c.pop("sab")), [])   # no saved key under that name

    def test_keep_typed_keeps_what_was_typed_but_never_a_key_and_is_bounded(self):
        self.assertEqual(self.svc.keep_typed("sab", {}), "")
        k = self.svc.keep_typed("sab", {"url": "http://192.168.1.20:8080"})
        self.assertTrue(k)
        self.assertEqual(self.svc.typed_for(k), {"sab": self.svc.typed[k][1]})
        self.assertNotIn("api_key", json.dumps(self.svc.typed[k][1]).lower().replace("api_key_env", ""))
        self.assertEqual(self.svc.typed_for("nope"), {})
        for i in range(30):
            self.svc.keep_typed("sab", {"url": f"http://h{i}:1"})
        self.assertLessEqual(len(self.svc.typed), 20)


if __name__ == "__main__":
    unittest.main()
