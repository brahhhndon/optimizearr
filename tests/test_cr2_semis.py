"""code review 2, tests angle, items 4-6: one split for arrtool's "; " facts (split_top_semis), used by semi_lines,
_semi_sentences (summary_text) and job_result_html, so the three never disagree about one text; and data_counts
leaves out what is not a whole number."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

LANG_LONG = ("radarr: 12 titles (audio is fre; wanted English) need a look; sonarr: 40 titles (audio is ita; wanted "
             "English) need a look; radarr-anime: 3 titles (audio is jpn; wanted English) need a look")


class SplitTopSemis(unittest.TestCase):
    CASES = (
        ("a; b; c", ["a", "b", "c"]),
        ("a (b; c) d; e", ["a (b, c) d", "e"]),
        ("a (b (c; d); e) f; g", ["a (b (c, d), e) f", "g"]),
        # a "(" that never closes (a text cut at 300 characters) is no bracket: the joins after it still split
        ("a (b; c", ["a (b", "c"]),
        ("a (b; c (d; e)", ["a (b", "c (d, e)"]),
        ("a; ", ["a"]),
        ("; a", ["a"]),
        ("; ", []),
        ("", []),
        ("a;b; c", ["a;b", "c"]),                 # only "; " with its space is a join
        ("x -> y; z", ["x -> y", "z"]),
        ("a) b; c", ["a) b", "c"]),               # a ")" with no "(" changes nothing
    )

    def test_table(self):
        for text, want in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(S.split_top_semis(text), want)

    def test_one_helper_for_all_three(self):
        src = _testenv.service_source()
        for fn in ("semi_lines", "_semi_sentences", "job_result_html"):
            body = src[src.index(f"def {fn}("):]
            body = body[:body.index("\ndef ", 1)]
            with self.subTest(fn=fn):
                self.assertIn("split_top_semis(", body)
                self.assertNotIn(r're.split(r";', body)


class SemiLines(unittest.TestCase):
    CASES = (
        ("a; b", "a<br>b"),
        ("a (b; c) d; e", "a (b, c) d<br>e"),
        ("a (b; c", "a (b<br>c"),
        ("a; ", "a"),
        ("; a", "a"),
        ("a <b>; c", "a &lt;b&gt;<br>c"),
        ("score 'x': 600 -> 800; Qualities: a -> b", "score &#x27;x&#x27;: 600 -&gt; 800<br>Qualities: a -&gt; b"),
        (["a", None, "b"], "a<br>b"),
        (None, ""),
    )

    def test_table(self):
        for text, want in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(S.semi_lines(text), want)

    def test_split_before_escaping(self):
        # (Fable) a title with "&" is escaped to "&amp;": the split is on the raw text, so the entity's ";" is never
        # a join and nothing is lost
        self.assertEqual(S.semi_lines("Tom & Jerry; 2 files"), "Tom &amp; Jerry<br>2 files")
        self.assertEqual(S.semi_lines("Tom & Jerry (a; b)"), "Tom &amp; Jerry (a, b)")
        self.assertEqual(S.semi_lines("<x>; 'y'"), "&lt;x&gt;<br>&#x27;y&#x27;")

    def test_callers_pass_raw_text(self):
        # semi_lines escapes each part itself: a caller that escaped first would show "&amp;amp;" (or, split after
        # escaping, lose the ";")
        src = _testenv.service_source()
        calls = re.findall(r"semi_lines\(([^)\n]*)", src)
        self.assertGreaterEqual(len(calls), 5, calls)
        for c in calls:
            with self.subTest(call=c):
                self.assertNotRegex(c, r"^\s*(?:_e|html\.escape|Html)\(")


class SemiSentences(unittest.TestCase):
    CASES = (
        ("one; two", "one. Two"),
        ("2 stalls; 3 files", "2 stalls. 3 files"),
        # the same text, the same bracket rule as semi_lines
        ("a (b; c) d; else", "a (b, c) d. Else"),
        ("a (b; cut", "a (b. Cut"),
        ("a; ", "a"),
        ("; a", "a"),
        # a library's or an app's own name keeps its case, with a colon after it or not
        ("a; radarr kept 5", "a. radarr kept 5"),
        ("a; sonarr: 1 format", "a. sonarr: 1 format"),
        ("a; radarr-4k kept 5", "a. radarr-4k kept 5"),
        ("a; binhex-radarr: 2", "a. binhex-radarr: 2"),
        ("a; x is it", "a. X is it"),
        ("no join here", "no join here"),
    )

    def test_table(self):
        for text, want in self.CASES:
            with self.subTest(text=text):
                self.assertEqual(S._semi_sentences(text), want)

    def test_summary_text_semis_false_keeps_the_joins(self):
        x = "90 entries on 3 libraries; 2 good-tier stalls (audio is fre; wanted English)"
        self.assertEqual(S.summary_text(x, semis=False), x)
        self.assertEqual(S.summary_text(x), "90 entries on 3 libraries. 2 good-tier stalls (audio is fre, wanted English)")


class JobResultBrackets(unittest.TestCase):
    def test_bracketed_semis_stay_in_their_result(self):
        self.assertGreater(len(LANG_LONG), S.JOB_RESULT_SHORT)
        h = S.job_result_html(LANG_LONG)
        items = re.findall(r"<li>(.*?)</li>", h)
        self.assertEqual(items, ["radarr: 12 titles (audio is fre, wanted English) need a look",
                                 "sonarr: 40 titles (audio is ita, wanted English) need a look",
                                 "radarr-anime: 3 titles (audio is jpn, wanted English) need a look"])
        self.assertIn("· 2 more", h)

    def test_short_and_long_paths_agree(self):
        short = S.job_result_html("a (b; c) d; else")
        self.assertIn("a (b, c) d. Else", short)
        # a long text whose only "; " is in brackets is no list: it does not fold as "· N more"
        h = S.job_result_html("x" * 60 + " (audio is fre; wanted English) and some more words here")
        self.assertNotIn("more</span>", h)

    def test_cut_text_still_splits(self):
        h = S.job_result_html("radarr: 12 titles need a look (cut here; sonarr: 40 titles need a look; "
                              "radarr-anime: 3 titles need a look and then some more")
        self.assertEqual(len(re.findall(r"<li>", h)), 3)


class DataCounts(unittest.TestCase):
    def test_only_whole_numbers(self):
        self.assertEqual(S.data_counts(a=2), " data-count-a='2'")
        self.assertEqual(S.data_counts(a="3 "), " data-count-a='3'")
        self.assertEqual(S.data_counts(a=0), " data-count-a='0'")
        for v in (2.7, 2.0, True, False, None, "many", "2.5", "", "-"):
            with self.subTest(v=v):
                self.assertEqual(S.data_counts(a=v), "")


if __name__ == "__main__":
    unittest.main()
