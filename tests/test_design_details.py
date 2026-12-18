"""Fixes after the owner looked at the new look on the real page (2026-12-10)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402


class DesignFixes(unittest.TestCase):
    def test_availability_reads_like_the_client(self):
        self.assertEqual(S.availability_text(49.98699951171875), "49.99")
        self.assertEqual(S.availability_text(2), "2.00")
        self.assertEqual(S.availability_text(None), "None")
        self.assertEqual(S.availability_text("n/a"), "n/a")

    def test_about_chip_has_no_bright_left_edge(self):
        css = S.css_bytes()[0].decode()
        self.assertIn("border-left-color:color-mix(in srgb,var(--sky) 22%,transparent)", css)

    def test_queue_library_column_wraps_and_has_room(self):
        css = S.css_bytes()[0].decode()
        self.assertIn("col.qc-lib{width:10%}", css)
        # the actions get a fixed column wide enough for Import… Remove… More ⓘ on one line; Why takes the rest
        self.assertIn("col.qc-act{width:290px}", css)
        self.assertIn("table:has(>colgroup.qcols) td:is(:nth-child(2),:nth-child(3),:nth-child(4))", css)
        self.assertIn("td:nth-child(2){overflow-wrap:anywhere;white-space:normal}", css)
        self.assertNotIn("col.qc-why{width", css)

    def test_fixed_column_tables_wrap_long_names(self):
        css = S.css_bytes()[0].decode()
        self.assertIn(":is(.ftab table,table.sbs) td,:is(.ftab table,table.sbs) td.lib{white-space:normal;"
                      "overflow-wrap:anywhere}", css)

    def test_queue_rules_named_where_they_live(self):
        import inspect
        src = _testenv.getsource(S)
        self.assertNotIn("Settings → Integrations → Queue cleaning rules", src)


if __name__ == "__main__":
    unittest.main()
