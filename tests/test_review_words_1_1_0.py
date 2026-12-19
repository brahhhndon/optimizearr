"""1.1.0 screenshot review, words (E36): LQ said in full where a newcomer meets it, Storage's two number columns name
their unit, Indexers say what RSS and "backed off" are, and "Read only" as a status word has a capital R.
Run: python3 -m unittest tests.test_review_words_1_1_0 -v"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402

SRC = _testenv.service_source()


class SmallerWords(unittest.TestCase):
    def test_lq_is_said_in_full_on_new_groups(self):
        self.assertIn("LQ means low quality, and a blocked group is never ", SRC)

    def test_storage_columns_name_their_unit(self):
        self.assertIn('sort_th("run time (h)", "hours"', SRC)
        self.assertIn('sort_th("GB per hour", "gbh"', SRC)

    def test_rss_and_backed_off_explained(self):
        h = S.render_load_report(None, job={"enabled": False})
        self.assertIn("RSS is the list of new releases each indexer publishes.", h)
        self.assertIn("switches an indexer off for a while after failures", S.IX_SAME_WORDS["till"]("-"))

    def test_read_only_as_a_status_word(self):
        self.assertEqual(S.restore_button("b", "radarr4k", protected=("radarr4k",)),
                         "<span class=mut>Read only</span>")

    def test_to_fix_links_this_tools_queue_in_its_own_words(self):
        self.assertEqual(S.FIX_GO["/queue"], "See it on Queue")


if __name__ == "__main__":
    unittest.main()
