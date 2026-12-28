"""1.1.2 batch E (R08-5, R08-6, R08-7, F3-09, F4-15): Titles by style. The bulk bar comes after the table;
Select all leaves titles already staged unticked; "hide staged" leaves them out; the buttons say "Move selected to
Keep"; the message names the move and the library; "Nothing can be staged"
sits above the filters. Offline, the made-up titles of tests/test_styles_page.py.
Run: python3 -m unittest tests.test_r112_e_styles -v"""
import json
import os
import re
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import service as S  # noqa: E402
import test_decisions as D  # noqa: E402
import test_overlay_stage as OS_  # noqa: E402
import test_styles_page as SP  # noqa: E402


class Page(SP.Base):
    def test_bar_after_the_table_and_named_buttons(self):
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep"))
        self.assertLess(h.index("styl'>"), h.index("<form id=bulk-styles"))
        self.assertIn(">Move selected to Standard</button>", h)
        self.assertIn(">Move selected to Efficient</button>", h)
        self.assertNotIn("Stage selected:", h)

    def test_select_all_skips_staged_and_hide_staged(self):
        n, _ = self.svc.stage_bulk("Standard", ["sonarr|42"])
        self.assertEqual(n, 1)
        v = self.svc.styles_view("sonarr", "Keep")
        h = S.render_styles(v, select_all=True)
        self.assertNotRegex(h, r"value='sonarr\|42' [^>]* checked>")     # Bluey is staged: left unticked
        self.assertEqual(len(re.findall(r"form=bulk-styles name=sel [^>]* checked>", h)), S.STYLES_PAGE - 1)
        h = S.render_styles(self.svc.styles_view("sonarr", "Keep", hide_staged=True), hide_staged=True)
        self.assertNotIn("Bluey &lt;Kids&gt;", h)
        self.assertIn("1 staged title hidden", h)
        self.assertIn("<option value='hide' selected>hide staged</option>", h)
        back = re.search(r"name=back value='([^']+)'", h).group(1).replace("&amp;", "&")
        self.assertIn("staged=hide", back)
        self.assertTrue(S.STYLES_BACK_RX.match(back), back)

    def test_nothing_can_be_staged_above_the_filters(self):
        del self.cfg["instances"]["sonarr"]["features"]["variants"]
        svc = self.service({"drift": {"enabled": False}})
        h = S.render_styles(svc.styles_view("sonarr", "Keep"))
        self.assertLess(h.index("Nothing can be staged for this library"), h.index("<form class=filters"))


class Http(D.HttpBase):
    def test_message_names_the_move_and_the_library(self):
        self.start()
        OS_.snap(self.svc.state_dir, {"sonarr": SP.files()})
        back = S.page_url(S.STYLES_PATH, lib="sonarr", style="Keep")
        code, _, h = self.req("POST", S.BULK_POST, dict(self.origin, Accept="text/html"),
                              [("back", back), ("variant", "Standard"), ("sel", "sonarr|42")])
        self.assertEqual(code, 303)
        body = self.req("GET", h["Location"])[1].decode()
        self.assertIn("Staged 1 title to move to Standard in sonarr. Plan and Apply on Changes.", body)
        # hide staged keeps working from the address
        body = self.req("GET", S.page_url(S.STYLES_PATH, lib="sonarr", style="Keep", staged="hide"))[1].decode()
        tbl = body[re.search(r"<table class=[^>]*styl\b", body).start():]
        self.assertNotIn("Bluey &lt;Kids&gt;", tbl[:tbl.index("</table>")])     # (the nav's staged badge names it)


if __name__ == "__main__":
    unittest.main()
